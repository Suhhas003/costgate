"""Price a project and simulate a 30-day month. Pure functions: no files, no network."""

from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_CEILING, Decimal
from typing import NamedTuple

from .config import Config, Endpoint
from .errors import CostGateError
from .parsers import Parsed, Resource, _list, parse_compose, parse_terraform
from .pricing import PriceBook

DAYS = Decimal(30)
HOURS = Decimal(730)
MILLION = Decimal(1_000_000)
STORM_START = Decimal(9)
FREE_EGRESS_GB = Decimal(100)
SCENARIOS = ("steady", "launch_spike", "retry_storm")
SHUTDOWN_WARNING_DAYS = 90
SETTINGS = (
    "avg_input_tokens",
    "avg_output_tokens",
    "calls_per_request",
    "response_cache_hit_ratio",
    "prompt_cache_read_ratio",
    "prompt_cache_write_ratio",
)


class Segment(NamedTuple):
    days: Decimal
    traffic: Decimal
    retry: Decimal
    bypass_cache: bool = False


@dataclass
class LlmItem:
    endpoint: Endpoint
    requests: Decimal
    input_price: Decimal  # blended, per token
    input_price_uncached: Decimal
    output_price: Decimal

    def cost(self, seg: Segment) -> tuple[Decimal, Decimal]:
        e = self.endpoint
        hit = Decimal(0) if seg.bypass_cache else e.response_cache_hit_ratio
        calls = self.requests * seg.traffic * seg.days * e.calls_per_request * (1 - hit) * seg.retry
        price = self.input_price_uncached if seg.bypass_cache else self.input_price
        return calls * e.avg_input_tokens * price / MILLION, calls * e.avg_output_tokens * self.output_price / MILLION


@dataclass
class InfraItem:
    id: str
    detail: str
    monthly: Decimal  # one instance
    count: int = 1
    scaling: tuple[int, int] | None = None

    def cost(self, seg: Segment) -> Decimal:
        count = self.count
        if self.scaling:
            want = int((self.count * seg.traffic).to_integral_value(ROUND_CEILING))
            count = max(self.scaling[0], min(self.scaling[1], want))
        return self.monthly * count * seg.days / DAYS


@dataclass
class Priced:
    config: Config
    region: str
    llm: list[LlmItem] = field(default_factory=list)
    infra: list[InfraItem] = field(default_factory=list)
    unpriced: list[dict] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    resources: list[Resource] = field(default_factory=list)


def segments(config: Config, name: str) -> list[Segment]:
    s = config.scenarios
    retry = s.steady.retry_multiplier
    if name == "steady":
        return [Segment(DAYS, Decimal(1), retry)]
    if name == "launch_spike":
        peak = s.launch_spike.peak_days
        return [
            Segment(peak, s.launch_spike.peak_multiplier, retry),
            Segment(DAYS - peak, s.launch_spike.sustained_multiplier, retry),
        ]
    storm = s.retry_storm.duration_hours / 24
    before = min(STORM_START, DAYS - storm)
    return [
        Segment(before, Decimal(1), retry),
        Segment(storm, Decimal(1), s.retry_storm.retry_multiplier, True),
        Segment(DAYS - before - storm, Decimal(1), retry),
    ]


def total(priced: Priced, segs: list[Segment]) -> Decimal:
    return sum((sum(i.cost(s)) for i in priced.llm for s in segs), Decimal(0)) + sum(
        (i.cost(s) for i in priced.infra for s in segs), Decimal(0)
    )


def price(
    config: Config,
    book: PriceBook,
    today: date,
    terraform: str | None = None,
    compose: str | None = None,
) -> Priced:
    parsed: list[Parsed] = []
    region = config.region
    if terraform is not None:
        plan = parse_terraform(terraform)
        parsed.append(plan)
        region = plan.region or region
    if compose is not None:
        parsed.append(parse_compose(compose, config.compose_mapping))
    out = Priced(config, region)
    if region != config.region:
        out.assumptions.append(f"Using region {region} from the Terraform plan.")
    for p in parsed:
        out.unpriced += p.unpriced
        out.assumptions += p.assumptions
        out.resources += p.resources
    for e in config.llm_endpoints:
        _price_endpoint(out, e, book, today)
    for r in out.resources:
        _price_resource(out, r, book)
    _price_egress(out, book)
    known = {r.address for r in out.resources} | {"internet"}
    for name in list(config.usage) + list(config.scaling):
        if name not in known:
            out.warnings.append(f"'{name}' has usage or scaling settings but matches no resource.")
    out.warnings += book.stale(today, region if out.resources else None, bool(config.llm_endpoints))
    return out


def _price_endpoint(out: Priced, e: Endpoint, book: PriceBook, today: date) -> None:
    p = book.models.get((e.provider, e.model))
    if p is None:
        out.unpriced.append({"name": e.name, "reason": f"no price for {e.provider}/{e.model}"})
        return
    if p.max_input_tokens and e.avg_input_tokens > p.max_input_tokens:
        out.unpriced.append({"name": e.name, "reason": f"{e.model} charges more above {p.max_input_tokens:,} input tokens"})
        return
    if p.shutdown_date:
        left = (p.shutdown_date - today).days
        swap = f" Consider {p.replacement}." if p.replacement else ""
        if left < 0:
            out.warnings.append(f"{e.name}: {e.model} was shut down on {p.shutdown_date}.{swap}")
        elif left <= SHUTDOWN_WARNING_DAYS:
            out.warnings.append(f"{e.name}: {e.model} shuts down on {p.shutdown_date}.{swap}")
    read, write = e.prompt_cache_read_ratio, e.prompt_cache_write_ratio
    if read and p.cached_input is None or write and p.cache_write is None:
        out.assumptions.append(f"{e.name}: {e.model} has no listed cache price, so the input price is used.")
    blended = (
        (1 - read - write) * p.input
        + read * (p.input if p.cached_input is None else p.cached_input)
        + write * (p.input if p.cache_write is None else p.cache_write)
    )
    out.llm.append(LlmItem(e, out.config.traffic.requests_per_day, blended, p.input, p.output))


def _num(value) -> Decimal | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = Decimal(str(value))
    except ArithmeticError:
        return None
    return number if number.is_finite() and 0 <= number < Decimal("1e9") else None


def _price_resource(out: Priced, r: Resource, book: PriceBook) -> None:
    def rate(key: str) -> Decimal:
        value = book.aws_price(out.region, key)
        if value is None:
            raise LookupError(f"no {out.region} price for {key.replace(':', ' ')}")
        return value

    usage = out.config.usage.get(r.address)
    scaling = out.config.scaling.get(r.address)
    try:
        item = _resource_item(out, r, rate, usage)
    except LookupError as e:
        out.unpriced.append({"name": r.address, "reason": str(e.args[0])})
        return
    if scaling:
        if r.type in ("aws_instance", "compose_service"):
            item.scaling = (scaling.min, scaling.max)
        else:
            out.warnings.append(f"{r.address}: scaling applies only to instances and was ignored.")
    out.infra.append(item)


def _resource_item(out: Priced, r: Resource, rate, usage) -> InfraItem:
    v = r.values
    if r.type == "compose_service":
        kind = v["instance_type"]
        return InfraItem(r.address, f"{kind} x {v['count']}", rate(f"ec2:{kind}") * HOURS, v["count"])
    if r.type == "aws_instance":
        kind = v.get("instance_type")
        if not kind:
            raise LookupError("instance_type is not known until apply")
        if v.get("tenancy") not in (None, "default"):
            raise LookupError("dedicated tenancy is not supported")
        monthly = rate(f"ec2:{kind}") * HOURS
        disks = [d for k in ("root_block_device", "ebs_block_device") for d in _list(v.get(k)) if isinstance(d, dict)]
        gb = Decimal(0)
        for d in disks:
            size = _num(d.get("volume_size"))
            if size is None:
                out.assumptions.append(f"{r.address}: a disk has no size in the plan, so it is not included.")
                continue
            monthly += size * rate(f"ebs:{d.get('volume_type') or 'gp2'}")
            gb += size
        if not disks:
            out.assumptions.append(f"{r.address}: no disk size in the plan, so its disk is not included.")
        out.assumptions.append(f"{r.address}: priced as on-demand Linux.")
        return InfraItem(r.address, kind + (f", {gb} GB disk" if gb else ""), monthly)
    if r.type == "aws_db_instance":
        kind, engine = v.get("instance_class"), str(v.get("engine") or "").lower()
        if not kind:
            raise LookupError("instance_class is not known until apply")
        if engine not in ("postgres", "mysql", "mariadb"):
            raise LookupError(f"database engine '{engine or 'unknown'}' is not supported yet")
        zone = "multi" if v.get("multi_az") else "single"
        monthly = rate(f"rds:{engine}:{kind}:{zone}") * HOURS
        size, disk = _num(v.get("allocated_storage")), v.get("storage_type") or "gp2"
        if size is None:
            out.assumptions.append(f"{r.address}: storage size is not in the plan, so it is not included.")
        else:
            monthly += size * rate(f"rds-storage:{disk}:{zone}")
        label = f"{kind} {engine}" + (f", {size} GB {disk}" if size is not None else "")
        return InfraItem(r.address, label + (", multi-AZ" if zone == "multi" else ""), monthly)
    if r.type == "aws_ebs_volume":
        size, disk = _num(v.get("size")), v.get("type") or "gp2"
        if size is None:
            raise LookupError("volume size is not known until apply")
        if disk in ("io1", "io2"):
            raise LookupError(f"{disk} volumes with provisioned IOPS are not supported yet")
        iops = _num(v.get("iops"))
        if disk == "gp3" and iops and iops > 3000:
            out.assumptions.append(f"{r.address}: extra gp3 IOPS above 3,000 are not included.")
        return InfraItem(r.address, f"{size} GB {disk}", size * rate(f"ebs:{disk}"))
    if r.type == "aws_nat_gateway":
        gb = usage.monthly_data_gb if usage and usage.monthly_data_gb is not None else None
        if gb is None:
            out.assumptions.append(f"{r.address}: no monthly_data_gb in usage, so data processing is not included.")
        return InfraItem(r.address, f"{gb or 0} GB processed", rate("nat:hour") * HOURS + (gb or 0) * rate("nat:gb"))
    kind = v.get("load_balancer_type") or "application"
    short = {"application": "alb", "network": "nlb"}.get(kind)
    if short is None:
        raise LookupError(f"{kind} load balancers are not supported yet")
    lcu = usage.average_lcu if usage and usage.average_lcu is not None else None
    if lcu is None:
        out.assumptions.append(f"{r.address}: no average_lcu in usage, so capacity units are not included.")
    hourly = rate(f"{short}:hour") + (lcu or 0) * rate(f"{short}:lcu")
    return InfraItem(r.address, f"{kind}, {lcu or 0} capacity units", hourly * HOURS)


def _price_egress(out: Priced, book: PriceBook) -> None:
    usage = out.config.usage.get("internet")
    if usage is None or usage.monthly_data_gb is None:
        if out.infra:
            out.assumptions.append("No usage.internet.monthly_data_gb is set, so internet traffic is not included.")
        return
    rate = book.aws_price(out.region, "egress:gb")
    if rate is None:
        out.unpriced.append({"name": "internet", "reason": f"no {out.region} price for data transfer"})
        return
    free = FREE_EGRESS_GB if out.config.apply_free_tier else Decimal(0)
    gb = max(Decimal(0), usage.monthly_data_gb - free)
    out.infra.append(InfraItem("internet", f"{usage.monthly_data_gb} GB out", gb * rate))


def money(value: Decimal) -> str:
    return str(value.quantize(Decimal("0.000001")))


def _items(priced: Priced) -> list[dict]:
    seg = segments(priced.config, "steady")
    out = []
    for i in priced.llm:
        cost_in = sum((i.cost(s)[0] for s in seg), Decimal(0))
        cost_out = sum((i.cost(s)[1] for s in seg), Decimal(0))
        out.append(
            {
                "id": i.endpoint.name,
                "kind": "llm",
                "detail": i.endpoint.model,
                "settings": {k: f"{getattr(i.endpoint, k).normalize():f}" for k in SETTINGS},
                "steady_usd": money(cost_in + cost_out),
                "parts": [
                    {"label": "input tokens", "usd": money(cost_in)},
                    {"label": "output tokens", "usd": money(cost_out)},
                ],
            }
        )
    for i in priced.infra:
        cost = sum((i.cost(s) for s in seg), Decimal(0))
        out.append({"id": i.id, "kind": "infra", "detail": i.detail, "settings": {}, "steady_usd": money(cost), "parts": []})
    return sorted(out, key=lambda x: -Decimal(x["steady_usd"]))


def _daily(priced: Priced, name: str) -> list[str]:
    """Running total at the end of each of the 30 days."""
    segs, out, running = list(segments(priced.config, name)), [], Decimal(0)
    for _ in range(30):
        need, today = Decimal(1), []
        while need > 0 and segs:
            head = segs[0]
            take = min(need, head.days)
            if take > 0:
                today.append(head._replace(days=take))
            need -= take
            if take == head.days:
                segs.pop(0)
            else:
                segs[0] = head._replace(days=head.days - take)
        running += total(priced, today)
        out.append(money(running))
    return out


def _scenarios(priced: Priced) -> dict:
    steady = total(priced, segments(priced.config, "steady"))
    storm_segs = segments(priced.config, "retry_storm")
    storm = total(priced, storm_segs)
    hours = storm_segs[1].days * 24
    return {
        "steady": {"usd": money(steady)},
        "launch_spike": {"usd": money(total(priced, segments(priced.config, "launch_spike")))},
        "retry_storm": {
            "usd": money(storm),
            "extra_usd": money(storm - steady),
            "hours": str(hours),
            "usd_per_hour": money(total(priced, [storm_segs[1]]) / hours),
            "normal_usd_per_hour": money(steady / (DAYS * 24)),
        },
    }


def _suggestions(priced: Priced, book: PriceBook) -> list[dict]:
    base = total(priced, segments(priced.config, "steady"))
    out = []

    def try_endpoint(e: Endpoint, title: str, why: str, **change) -> None:
        new = e.model_copy(update=change)
        config = priced.config.model_copy(
            update={"llm_endpoints": [new if x.name == e.name else x for x in priced.config.llm_endpoints]}
        )
        trial = Priced(config, priced.region, infra=priced.infra)
        for x in config.llm_endpoints:
            _price_endpoint(trial, x, book, date.min)
        add(e.name, title, why, base - total(trial, segments(config, "steady")), change)

    def add(item: str, title: str, why: str, saving: Decimal, change: dict) -> None:
        if saving >= Decimal("0.50"):
            pct = saving / base * 100
            out.append(
                {
                    "item": item,
                    "title": title,
                    "why": why,
                    "savings_usd": money(saving),
                    "savings_pct": str(pct.quantize(Decimal("0.1"))),
                    "change": {k: str(v) for k, v in change.items()},
                }
            )

    priced_names = {i.endpoint.name for i in priced.llm}
    for e in priced.config.llm_endpoints:
        if e.name not in priced_names:
            continue
        p = book.models[(e.provider, e.model)]
        if p.replacement and (e.provider, p.replacement) in book.models:
            try_endpoint(e, f"Move to {p.replacement}", f"{e.model} shuts down on {p.shutdown_date}.", model=p.replacement)
        if e.response_cache_hit_ratio < Decimal("0.8"):
            hit = min(Decimal("0.9"), e.response_cache_hit_ratio + Decimal("0.15"))
            try_endpoint(
                e,
                f"Raise response cache hits to {hit * 100:.0f}%",
                "Repeated questions skip the model entirely.",
                response_cache_hit_ratio=hit,
            )
        if p.cached_input is not None and e.prompt_cache_read_ratio < Decimal("0.5") and not e.prompt_cache_write_ratio:
            try_endpoint(
                e,
                "Serve half the input from the prompt cache",
                "Before any cache-write charges.",
                prompt_cache_read_ratio=Decimal("0.5"),
            )
        shorter = (e.avg_input_tokens * Decimal("0.75") / 50).to_integral_value() * 50
        if shorter >= 100:
            try_endpoint(
                e,
                f"Trim input to {shorter:,.0f} tokens",
                "Shorten the prompt or retrieve less context.",
                avg_input_tokens=shorter,
            )
    for r in priced.resources:
        _suggest_infra(priced, r, book, add)
    return sorted(out, key=lambda s: -Decimal(s["savings_usd"]))


ARM = {"t3": "t4g", "m5": "m6g", "m6i": "m7g", "c5": "c6g", "c6i": "c7g", "r5": "r6g", "r6i": "r7g"}


def _suggest_infra(priced: Priced, r: Resource, book: PriceBook, add) -> None:
    v = r.values

    def rate(key):
        return book.aws_price(priced.region, key)

    if r.type in ("aws_instance", "compose_service") and v.get("instance_type"):
        family, _, size = str(v["instance_type"]).partition(".")
        new = f"{ARM.get(family)}.{size}"
        old, cheaper = rate(f"ec2:{v['instance_type']}"), rate(f"ec2:{new}")
        if family in ARM and old and cheaper:
            saving = (old - cheaper) * HOURS * v.get("count", 1)
            add(r.address, f"Move to {new}", "Same size on ARM. Your software must support ARM.", saving, {"instance_type": new})
    if r.type == "aws_db_instance" and v.get("instance_class") and v.get("engine") in ("postgres", "mysql", "mariadb"):
        _, family, size = (str(v["instance_class"]).split(".") + ["", ""])[:3]
        zone = "multi" if v.get("multi_az") else "single"
        new = f"db.{ARM.get(family)}.{size}"
        old, cheaper = rate(f"rds:{v['engine']}:{v['instance_class']}:{zone}"), rate(f"rds:{v['engine']}:{new}:{zone}")
        if family in ARM and old and cheaper:
            add(r.address, f"Move to {new}", "Same size on ARM.", (old - cheaper) * HOURS, {"instance_class": new})
        if v.get("multi_az"):
            single = rate(f"rds:{v['engine']}:{v['instance_class']}:single")
            if old and single:
                why = "Only if this is not production: you lose automatic failover."
                add(r.address, "Turn off multi-AZ", why, (old - single) * HOURS, {"multi_az": False})
    if r.type == "aws_ebs_volume" and (v.get("type") or "gp2") == "gp2" and _num(v.get("size")):
        old, cheaper = rate("ebs:gp2"), rate("ebs:gp3")
        if old and cheaper:
            add(r.address, "Move from gp2 to gp3", "Cheaper per GB.", (old - cheaper) * _num(v["size"]), {"type": "gp3"})


def scan(
    config: Config,
    book: PriceBook,
    today: date,
    terraform: str | None = None,
    compose: str | None = None,
) -> dict:
    """Price one version of a project."""
    return report(price(config, book, today, terraform, compose), book)


def report(priced: Priced, book: PriceBook) -> dict:
    items = _items(priced)
    return {
        "schema_version": 1,
        "project": priced.config.project,
        "region": priced.region,
        "price_version": book.version,
        "scenarios": _scenarios(priced),
        "daily": {name: _daily(priced, name) for name in SCENARIOS},
        "items": items,
        "top_item": items[0]["id"] if items else None,
        "suggestions": _suggestions(priced, book),
        "unpriced": priced.unpriced,
        "assumptions": priced.assumptions,
        "warnings": priced.warnings,
    }


def diff(base: dict | None, head: dict, policy) -> dict:
    """Compare two scans made with the same prices, and decide whether the gate passes."""
    if base and base["price_version"] != head["price_version"]:
        raise CostGateError("Both versions must be scanned with the same prices.")
    old = Decimal(base["scenarios"]["steady"]["usd"]) if base else Decimal(0)
    new = Decimal(head["scenarios"]["steady"]["usd"])
    delta = new - old
    pct = None if old == 0 else delta / old * 100
    limit = max(old * (1 + policy.threshold_pct / 100), old + policy.min_delta_usd)
    over = delta > policy.min_delta_usd and (pct is None or pct > policy.threshold_pct)
    before = {i["id"]: i for i in (base or {}).get("items", [])}
    after = {i["id"]: i for i in head["items"]}
    changes = []
    for key in before.keys() | after.keys():
        a, b = before.get(key), after.get(key)
        d = Decimal(b["steady_usd"] if b else 0) - Decimal(a["steady_usd"] if a else 0)
        fields = [
            {"name": k, "before": a["settings"][k], "after": b["settings"][k]}
            for k in (SETTINGS if a and b and a["settings"] and b["settings"] else ())
            if a["settings"][k] != b["settings"][k]
        ]
        if d or fields or (a or {}).get("detail") != (b or {}).get("detail"):
            changes.append(
                {
                    "id": key,
                    "status": "added" if a is None else "removed" if b is None else "changed",
                    "before": a and a["detail"],
                    "after": b and b["detail"],
                    "fields": fields,
                    "delta_usd": money(d),
                }
            )
    changes.sort(key=lambda c: (-abs(Decimal(c["delta_usd"])), c["id"]))
    known = {u["name"] for u in (base or {}).get("unpriced", [])}
    return {
        "base_usd": money(old) if base else None,
        "head_usd": money(new),
        "delta_usd": money(delta),
        "delta_pct": None if pct is None else str(pct.quantize(Decimal("0.01"))),
        "limit_usd": money(limit),
        "over_usd": money(max(Decimal(0), new - limit)) if over else "0.000000",
        "threshold_pct": str(policy.threshold_pct),
        "min_delta_usd": str(policy.min_delta_usd),
        "gate": "passed" if not over else "failed" if policy.mode == "fail" else "warned",
        "changes": changes,
        "newly_unpriced": [u for u in head["unpriced"] if u["name"] not in known],
    }
