"""The website's entry point. It runs in the browser through Pyodide, and natively in tests.

One function takes JSON and returns JSON, so the site holds no copy of the cost maths.
"""

import copy
import json
from datetime import date

import yaml

from .comment import comment, section
from .config import Policy, build_config, load_yaml
from .engine import diff, report
from .engine import price as price_project
from .errors import CostGateError
from .pricing import PriceBook

_book: PriceBook | None = None


def book() -> PriceBook:
    global _book
    _book = _book or PriceBook.bundled()
    return _book


def scan_inputs(inputs: dict) -> dict:
    """inputs: {"config": {...}, "terraform": "...", "compose": "..."}"""
    config = {k: v for k, v in inputs["config"].items() if k != "sources"}
    priced = price_project(
        build_config(config), book(), date.today(), inputs.get("terraform") or None, inputs.get("compose") or None
    )
    return report(priced, book())


def _plain(value):
    """Turn an exact decimal string back into the number a person would type."""
    if not isinstance(value, str):
        return value
    if value in ("True", "False"):
        return value == "True"
    try:
        number = float(value)
    except ValueError:
        return value
    return int(number) if number.is_integer() else number


def apply_change(inputs: dict, item: str, change: dict) -> dict:
    """Return a copy of the inputs with one suggestion applied."""
    out = copy.deepcopy(inputs)
    change = {k: _plain(v) for k, v in change.items()}
    for e in out["config"].get("llm_endpoints", []):
        if e["name"] == item:
            e.update(change)
            return out
    if item in out["config"].get("compose_mapping", {}):
        out["config"]["compose_mapping"][item]["aws_instance_type"] = change["instance_type"]
        return out
    plan = json.loads(out.get("terraform") or "{}")
    modules = [plan.get("planned_values", {}).get("root_module", {})]
    while modules:
        m = modules.pop()
        for r in m.get("resources", []):
            if r.get("address") == item:
                r["values"].update(change)
                out["terraform"] = json.dumps(plan)
                return out
        modules += m.get("child_modules", [])
    raise CostGateError(f"{item} was not found.")


def compare(request: dict) -> dict:
    """Price a change against its base."""
    head = request["head"]
    before, after = scan_inputs(request["base"]), scan_inputs(head)
    change = diff(before, after, build_config(head["config"]).policy)
    return {
        "before": before,
        "after": after,
        "change": change,
        "yaml": yaml.safe_dump(head["config"], sort_keys=False, allow_unicode=True),
        "comment": comment([section(after, change)], book().version),
    }


def apply(request: dict) -> dict:
    return apply_change(request["inputs"], request["item"], request["change"])


def regate(request: dict) -> dict:
    """Judge saved scans by another policy."""
    policy = Policy.model_validate(request["policy"])
    return {"changes": [diff(s["before"], s["after"], policy) for s in request["scans"]]}


def models(request: dict) -> dict:
    """The same workload on every model in the price book."""
    rows = []
    for (provider, model), p in book().models.items():
        inputs = copy.deepcopy(request["inputs"])
        for e in inputs["config"].get("llm_endpoints", []):
            e.update(provider=provider, model=model)
        result = scan_inputs(inputs)
        cost = sum(float(i["steady_usd"]) for i in result["items"] if i["kind"] == "llm")
        priced = not any("context" in u["reason"] or "input tokens" in u["reason"] for u in result["unpriced"])
        rows.append(
            {"provider": provider, "model": model, "usd": cost if priced else None, "shutdown": str(p.shutdown_date or "")}
        )
    return {"rows": sorted(rows, key=lambda r: (r["usd"] is None, r["usd"]))}


def try_files(request: dict) -> dict:
    """Price files a visitor pasted. Missing usage comes from the form."""
    form, files = request.get("form", {}), request["files"]
    if files.get("costgate"):
        config = load_yaml(files["costgate"], "costgate.yaml")
        if not isinstance(config, dict):
            raise CostGateError("costgate.yaml must contain settings such as 'version: 1' and 'project: my-app'.")
    else:
        config = {"version": 1, "project": "my-project"}
    build_config({k: v for k, v in config.items() if k != "sources"})  # explain mistakes before merging the form
    if form.get("region"):
        config["region"] = form["region"]
    if form.get("requests_per_day") is not None:
        config["traffic"] = {"requests_per_day": form["requests_per_day"]}
    usage = config.setdefault("usage", {}) or {}
    config["usage"] = usage
    for name, values in (form.get("usage") or {}).items():
        usage[name] = {**(usage.get(name) or {}), **values}
    mapping = config.setdefault("compose_mapping", {}) or {}
    config["compose_mapping"] = mapping
    for name, kind in (form.get("compose_mapping") or {}).items():
        mapping[name] = {"aws_instance_type": kind}
    inputs = {"config": config, "terraform": files.get("terraform"), "compose": files.get("compose")}
    result = scan_inputs(inputs)
    needs = []
    for i in result["items"]:
        if i["id"].split(".")[-2:-1] == ["aws_nat_gateway"]:
            needs.append({"id": i["id"], "field": "monthly_data_gb", "label": "GB a month through the NAT gateway"})
        elif i["id"].split(".")[-2:-1] in (["aws_lb"], ["aws_alb"]):
            needs.append({"id": i["id"], "field": "average_lcu", "label": "Average capacity units"})
    services = [u["name"] for u in result["unpriced"] if u["reason"].startswith("Compose service")] + list(mapping)
    uses_infra = bool(files.get("terraform") or files.get("compose"))
    text = yaml.safe_dump({k: v for k, v in config.items() if v not in ({}, None)}, sort_keys=False, allow_unicode=True)
    return {
        "report": result,
        "needs": needs,
        "services": sorted(set(services)) if files.get("compose") else [],
        "uses_infra": uses_infra,
        "uses_llm": bool(config.get("llm_endpoints")),
        "requests_per_day": str((config.get("traffic") or {}).get("requests_per_day", "")),
        "yaml": text,
    }


OPS = {"compare": compare, "apply": apply, "regate": regate, "models": models, "try": try_files}


def run(request: str) -> str:
    data = json.loads(request)
    try:
        return json.dumps({"ok": True, "result": OPS[data["op"]](data)})
    except CostGateError as e:
        return json.dumps({"ok": False, "error": str(e)})
