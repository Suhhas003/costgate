import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from costgate import web
from costgate.cli import app

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def call(**request):
    return json.loads(web.run(json.dumps(request)))


def files(name):
    folder = EXAMPLES / name
    read = lambda f: (folder / f).read_text("utf-8") if (folder / f).exists() else ""  # noqa: E731
    return {"costgate": read("costgate.yaml"), "terraform": read("plan.json"), "compose": read("docker-compose.yml")}


@pytest.mark.parametrize("name", ["acme-rag-api", "support-agent", "insight-worker"])
def test_try_it_matches_the_cli(name):
    site = call(op="try", files=files(name))["result"]["report"]
    cli = json.loads(CliRunner().invoke(app, ["scan", str(EXAMPLES / name), "--json"]).output)
    assert site == cli


def test_form_fills_in_missing_usage():
    terraform = files("support-agent")["terraform"]
    first = call(op="try", files={"terraform": terraform})["result"]
    assert [n["id"] for n in first["needs"]] == ["aws_nat_gateway.main"]
    usage = {"aws_nat_gateway.main": {"monthly_data_gb": 100}, "internet": {"monthly_data_gb": 10}}
    second = call(op="try", files={"terraform": terraform}, form={"usage": usage})["result"]["report"]
    gain = float(second["scenarios"]["steady"]["usd"]) - float(first["report"]["scenarios"]["steady"]["usd"])
    assert gain == pytest.approx(100 * 0.056 + 10 * 0.1093)


def test_compose_services_can_be_mapped():
    compose = files("insight-worker")["compose"]
    first = call(op="try", files={"compose": compose})["result"]
    assert first["services"] == ["redis", "worker"] and first["report"]["items"] == []
    form = {"compose_mapping": {"redis": "t3.medium", "worker": "t4g.small"}}
    second = call(op="try", files={"compose": compose}, form=form)["result"]
    assert second["services"] == ["redis", "worker"] and len(second["report"]["items"]) == 2


@pytest.mark.parametrize(
    "bad", [{"costgate": "hello"}, {"costgate": "version: 2\nproject: a"}, {"terraform": "nope"}, {"compose": "a: 1"}]
)
def test_mistakes_come_back_as_messages(bad):
    reply = call(op="try", files=bad)
    assert not reply["ok"] and reply["error"]


def test_every_suggestion_saves_what_it_says():
    f = files("support-agent")
    import yaml

    config = yaml.safe_load(f["costgate"])
    plan = json.loads(f["terraform"])
    plan["planned_values"]["root_module"]["resources"][1]["values"]["multi_az"] = True
    base = {"config": config, "terraform": json.dumps(plan), "compose": None}
    found = web.scan_inputs(base)
    assert {"draft_reply", "aws_instance.api", "aws_db_instance.main"} <= {s["item"] for s in found["suggestions"]}
    for s in found["suggestions"]:
        head = call(op="apply", inputs=base, item=s["item"], change=s["change"])["result"]
        result = call(op="compare", base=base, head=head)["result"]
        # multi-AZ also halves storage, which the suggestion leaves out
        assert -float(result["change"]["delta_usd"]) >= float(s["savings_usd"]) - 0.00001, s["title"]


def test_regate():
    base = {"config": {"version": 1, "project": "a"}, "terraform": None, "compose": None}
    scan = web.scan_inputs(base)
    reply = call(op="regate", policy={"threshold_pct": 1}, scans=[{"before": scan, "after": scan}])
    assert reply["result"]["changes"][0]["gate"] == "passed"
