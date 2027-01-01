"""The user guide must match the code: same settings, defaults, models and working examples."""

import re
from decimal import Decimal
from pathlib import Path

import pytest

from costgate.cli import TEMPLATE
from costgate.config import Config, Endpoint, Policy, load_yaml, parse_config
from costgate.engine import diff
from costgate.pricing import PriceBook

ROOT = Path(__file__).parents[1]
GUIDE = (ROOT / "docs/user-guide.md").read_text("utf-8")
ROWS = [[c.strip() for c in line.strip("|").split(" | ")] for line in GUIDE.splitlines() if line.startswith("| `")]


def paths(model, prefix=""):
    """Every setting in a schema as a dotted path, with its default."""
    for name, f in model.model_fields.items():
        if hasattr(f.annotation, "model_fields"):
            yield from paths(f.annotation, f"{prefix}{name}.")
        else:
            yield prefix + name, f


def test_every_setting_is_documented_with_its_default():
    rows = {name: r for r in ROWS if len(r) == 3 for name in re.findall(r"`([^`]+)`", r[0])}
    rows |= {r[0].strip("`"): r for r in ROWS if r[0].startswith("`scenarios.")}
    fields = [*paths(Config), *paths(Endpoint)]
    for name, f in fields:
        if name in ("llm_endpoints", "usage", "compose_mapping", "scaling"):
            assert name in GUIDE
            continue
        shown = rows[name][1].strip("`")
        if f.is_required():
            assert shown == "required", name
        elif f.default is None:
            assert shown == "none", name
        else:
            default = f.default
            same = Decimal(shown) == default if isinstance(default, Decimal) else shown == str(default).lower()
            assert same, name


def test_models_match_the_price_book():
    listed = {(r[0].strip("`"), m) for r in ROWS if len(r) == 2 for m in re.findall(r"`([^`]+)`", r[1])}
    for key in PriceBook.bundled().models:
        assert key in listed
    vendors = {p for p, _ in PriceBook.bundled().models}
    assert {k for k in listed if k[0] in vendors} == set(PriceBook.bundled().models)


def test_yaml_examples_are_valid():
    blocks = [load_yaml(b, "guide") for b in re.findall(r"```yaml\n(.*?)```", GUIDE, re.S)]
    settings = [b for b in blocks if "jobs" not in b]
    assert len(settings) >= 5
    for b in settings:
        Config.model_validate({"version": 1, "project": "x", **b})
    assert parse_config(TEMPLATE.format(name='"x"')).policy == Policy()


@pytest.mark.parametrize(("old", "new", "gate"), [(10, 14, "passed"), (200, 220, "passed"), (200, 240, "failed")])
def test_limit_examples(old, new, gate):
    def report(usd):
        return {"price_version": "x", "scenarios": {"steady": {"usd": str(usd)}}, "items": [], "unpriced": []}

    assert diff(report(old), report(new), Policy())["gate"] == gate


def test_links_work():
    def slug(heading):
        return re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")

    anchors = {slug(h) for h in re.findall(r"^#+ (.+)$", GUIDE, re.M)}
    for link in re.findall(r"\]\(([^)]+)\)", GUIDE):
        if link.startswith("#"):
            assert link[1:] in anchors, link
        elif not link.startswith("http"):
            assert (ROOT / "docs" / link).exists(), link
