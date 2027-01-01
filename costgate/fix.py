"""Find the fewest changes that bring a project back under its limit."""

import copy
import json
from datetime import date

from .config import Policy, build_config
from .engine import diff, scan
from .errors import CostGateError
from .pricing import PriceBook

MAX_STEPS = 4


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


def _edit(inputs: dict, item: str, change: dict) -> tuple[dict, str, list[dict]]:
    """Apply one suggestion to a copy. Also return the file it belongs in and the lines that change."""
    out = copy.deepcopy(inputs)
    change = {k: _plain(v) for k, v in change.items()}

    def update(target: dict, new: dict) -> list[dict]:
        lines = [{"key": k, "before": _plain(target.get(k)), "after": v} for k, v in new.items()]
        target.update(new)
        return lines

    for e in out["config"].get("llm_endpoints", []):
        if e["name"] == item:
            return out, "costgate.yaml", update(e, change)
    if item in out["config"].get("compose_mapping", {}):
        mapping = out["config"]["compose_mapping"][item]
        return out, "costgate.yaml", update(mapping, {"aws_instance_type": change["instance_type"]})
    plan = json.loads(out.get("terraform") or "{}")
    modules = [plan.get("planned_values", {}).get("root_module", {})]
    while modules:
        m = modules.pop()
        for r in m.get("resources", []):
            if r.get("address") == item:
                lines = update(r["values"], change)
                out["terraform"] = json.dumps(plan)
                return out, "Terraform", lines
        modules += m.get("child_modules", [])
    raise CostGateError(f"{item} was not found.")


def apply_change(inputs: dict, item: str, change: dict) -> dict:
    """Return a copy of the inputs with one suggestion applied."""
    return _edit(inputs, item, change)[0]


def scan_inputs(inputs: dict, book: PriceBook, today: date) -> dict:
    """inputs: {"config": {...}, "terraform": "...", "compose": "..."}"""
    config = {k: v for k, v in inputs["config"].items() if k != "sources"}
    return scan(build_config(config), book, today, inputs.get("terraform") or None, inputs.get("compose") or None)


def find_fix(inputs: dict, before: dict | None, after: dict, policy: Policy, book: PriceBook, today: date) -> dict | None:
    """Apply the biggest savings one at a time until the gate passes. None when it already does."""
    change = diff(before, after, policy)
    if change["gate"] == "passed":
        return None
    steps, used = [], set()
    while change["gate"] != "passed" and len(steps) < MAX_STEPS:
        # Each setting moves once. Giving up failover to save money is a human decision, so it is left out.
        options = [
            s for s in after["suggestions"] if "multi_az" not in s["change"] and not {(s["item"], k) for k in s["change"]} & used
        ]
        if not options:
            break
        best = options[0]
        used |= {(best["item"], k) for k in best["change"]}
        inputs, file, lines = _edit(inputs, best["item"], best["change"])
        after = scan_inputs(inputs, book, today)
        change = diff(before, after, policy)
        steps.append({"item": best["item"], "title": best["title"], "why": best["why"], "file": file, "lines": lines})
    if not steps:
        return None
    return {"steps": steps, "usd": change["head_usd"], "over_usd": change["over_usd"], "passes": change["gate"] == "passed"}
