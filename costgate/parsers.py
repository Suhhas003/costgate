"""Turn Terraform plans and Compose files into resources.

Only an allowlist of fields is read, because plans can contain secrets.
"""

import json
import re
from dataclasses import dataclass, field

from .config import load_yaml
from .errors import CostGateError

SUPPORTED = ("aws_instance", "aws_db_instance", "aws_ebs_volume", "aws_nat_gateway", "aws_lb", "aws_alb")
FIELDS = {
    "aws_instance": ("instance_type", "tenancy", "root_block_device", "ebs_block_device", "availability_zone"),
    "aws_db_instance": ("instance_class", "engine", "multi_az", "allocated_storage", "storage_type"),
    "aws_ebs_volume": ("size", "type", "iops", "availability_zone"),
    "aws_nat_gateway": ("connectivity_type",),
    "aws_lb": ("load_balancer_type",),
}
FREE = re.compile(
    r"^(aws_(iam_|security_group|subnet$|route|vpc$|internet_gateway|db_subnet_group|db_parameter_group|key_pair"
    r"|lb_listener|lb_target_group|launch_template|volume_attachment|network_acl|default_)|random_|null_|local_|tls_|terraform_data)"
)


@dataclass
class Resource:
    address: str
    type: str
    values: dict = field(default_factory=dict)


@dataclass
class Parsed:
    resources: list[Resource] = field(default_factory=list)
    region: str | None = None
    unpriced: list[dict] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)


def _dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def _list(value) -> list:
    return value if isinstance(value, list) else []


def parse_terraform(text: str) -> Parsed:
    if len(text) > 50_000_000:
        raise CostGateError("The Terraform plan is larger than 50 MB.")
    try:
        plan = json.loads(text)
    except (ValueError, RecursionError) as e:
        raise CostGateError("The Terraform plan is not JSON. Create it with: terraform show -json plan.tfplan > plan.json") from e
    if not isinstance(plan, dict):
        raise CostGateError("The Terraform plan JSON has an unexpected shape.")
    root = _dict(_dict(plan.get("planned_values") or plan.get("values")).get("root_module"))
    if not root:
        raise CostGateError(
            "No planned resources found. Use the output of 'terraform show -json', not the state file or .tf files."
        )
    out = Parsed(region=_plan_region(plan))
    stack = [root]
    while stack:
        module = stack.pop()
        for raw in map(_dict, _list(module.get("resources"))):
            if raw.get("mode", "managed") != "managed":
                continue
            kind, address = str(raw.get("type")), str(raw.get("address"))[:200]
            if kind in SUPPORTED:
                kind = "aws_lb" if kind == "aws_alb" else kind
                values = _dict(raw.get("values"))
                out.resources.append(Resource(address, kind, {k: values[k] for k in FIELDS[kind] if k in values}))
            elif not FREE.match(kind):
                out.unpriced.append({"name": address, "reason": f"{kind} is not supported yet"})
        stack.extend(map(_dict, _list(module.get("child_modules"))))
    out.resources.sort(key=lambda r: r.address)
    out.unpriced.sort(key=lambda r: r["name"])
    return out


def _plan_region(plan: dict) -> str | None:
    provider = _dict(_dict(_dict(plan.get("configuration")).get("provider_config")).get("aws"))
    region = _dict(_dict(provider.get("expressions")).get("region"))
    if isinstance(region.get("constant_value"), str):
        return region["constant_value"]
    for ref in map(str, _list(region.get("references"))):
        if ref.startswith("var."):
            value = _dict(_dict(plan.get("variables")).get(ref[4:])).get("value")
            if isinstance(value, str) and re.fullmatch(r"[a-z]{2}(-[a-z]+)+-\d", value):
                return value
    return None


def parse_compose(text: str, mapping: dict) -> Parsed:
    data = load_yaml(text, "The Compose file", allow_aliases=True)
    services = data.get("services") if isinstance(data, dict) else None
    if not isinstance(services, dict):
        raise CostGateError("The Compose file has no 'services' section.")
    out = Parsed()
    for name in sorted(services, key=str):
        service = services[name] if isinstance(services[name], dict) else {}
        target = mapping.get(str(name))
        if target is None:
            out.unpriced.append({"name": str(name)[:200], "reason": "Compose service with no entry in compose_mapping"})
            continue
        count = target.count
        if count is None:
            deploy = service.get("deploy") if isinstance(service.get("deploy"), dict) else {}
            count = deploy.get("replicas", service.get("scale", 1))
            count = count if isinstance(count, int) and not isinstance(count, bool) and 0 <= count <= 10000 else 1
        out.resources.append(Resource(str(name), "compose_service", {"instance_type": target.aws_instance_type, "count": count}))
    for name in mapping:
        if name not in services:
            out.assumptions.append(f"compose_mapping lists '{name}', which is not in the Compose file.")
    return out
