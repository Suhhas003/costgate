import json
from datetime import date
from decimal import Decimal as D

import pytest
from conftest import TODAY

from costgate.config import Policy, build_config
from costgate.engine import diff, scan


def run(data, book, **kw):
    return scan(build_config(data), book, TODAY, **kw)


def usd(report, name):
    return D(report["scenarios"][name]["usd"])


def plan(*resources, region="us-east-1"):
    rows = [{"address": f"{t}.{n}", "mode": "managed", "type": t, "values": v} for t, n, v in resources]
    return json.dumps(
        {
            "planned_values": {"root_module": {"resources": rows}},
            "configuration": {"provider_config": {"aws": {"expressions": {"region": {"constant_value": region}}}}},
        }
    )


INFRA = {"version": 1, "project": "infra"}


@pytest.mark.parametrize(
    ("tokens", "steady", "spike", "storm"),
    [(1200, "203.765625", "662.238281", "227.160938"), (1800, "239.203125", "777.410156", "266.667188")],
)
def test_reference_figures(rag, book, tokens, steady, spike, storm):
    r = run(rag(tokens), book)
    assert usd(r, "steady") == D(steady)
    assert usd(r, "launch_spike") == D(spike)
    assert usd(r, "retry_storm") == D(storm)


def test_reference_delta_and_storm_rate(rag, book):
    base, head = run(rag(), book), run(rag(1800), book)
    d = diff(base, head, Policy())
    assert (d["delta_usd"], d["delta_pct"], d["gate"]) == ("35.437500", "17.39", "failed")
    assert round(D(d["over_usd"]), 2) == D("4.87")
    storm = head["scenarios"]["retry_storm"]
    assert round(D(storm["extra_usd"]), 2) == D("27.46")
    assert round(D(storm["usd_per_hour"]), 2) == D("1.48")
    assert round(D(storm["normal_usd_per_hour"]), 2) == D("0.33")


def test_reference_savings(rag, book):
    full = usd(run(rag(1800), book), "steady")
    assert round(full - usd(run(rag(1800, response_cache_hit_ratio=0.55), book), "steady"), 2) == D("95.68")
    assert round(full - usd(run(rag(1800, prompt_cache_read_ratio=0.5), book), "steady"), 2) == D("47.84")


def test_cache_writes_cost_more_than_plain_input(rag, book):
    assert usd(run(rag(prompt_cache_write_ratio=1), book), "steady") > usd(run(rag(), book), "steady")


def test_calls_per_request_scales_cost(rag, book):
    assert usd(run(rag(calls_per_request=3), book), "steady") == 3 * usd(run(rag(), book), "steady")


@pytest.mark.parametrize("hours", [1, 36, 72, 720])
def test_daily_totals_end_at_the_monthly_total(rag, book, hours):
    data = rag() | {"scenarios": {"retry_storm": {"duration_hours": hours}, "launch_spike": {"peak_days": 2.5}}}
    r = run(data, book)
    for name, days in r["daily"].items():
        assert len(days) == 30
        assert abs(D(days[-1]) - usd(r, name)) < D("0.00001")


def test_suggested_savings_are_real(rag, book):
    r = run(rag(1800), book)
    assert r["suggestions"]
    for s in r["suggestions"]:
        change = {k: float(v) for k, v in s["change"].items()}
        after = usd(
            run(
                rag(1800, **{"response_cache_hit_ratio": 0.25} | change)
                if "avg_input_tokens" not in change
                else rag(change["avg_input_tokens"]),
                book,
            ),
            "steady",
        )
        assert abs(usd(r, "steady") - after - D(s["savings_usd"])) < D("0.00001")


def test_gate_needs_both_limits(rag, book):
    base, head = run(rag(), book), run(rag(1800), book)
    assert diff(base, head, Policy(threshold_pct=20))["gate"] == "passed"
    assert diff(base, head, Policy(min_delta_usd=50))["gate"] == "passed"
    assert diff(base, head, Policy(mode="warn"))["gate"] == "warned"
    assert diff(head, base, Policy())["gate"] == "passed"


def test_new_project_is_judged_on_dollars_only(rag, book):
    d = diff(None, run(rag(), book), Policy())
    assert d["delta_pct"] is None and d["gate"] == "failed"
    assert diff(None, run(rag(), book), Policy(min_delta_usd=500))["gate"] == "passed"


def test_unknown_model_is_unpriced_not_free(rag, book):
    r = run(rag(model="mystery-9"), book)
    assert r["unpriced"] == [{"name": "chat_answer", "reason": "no price for openai/mystery-9"}]


def test_long_context_is_unpriced(rag, book):
    assert "272,000" in run(rag(300000), book)["unpriced"][0]["reason"]


def test_shutdown_warning(rag, book):
    data = build_config(rag(model="gpt-4o-mini"))
    assert "shuts down on 2027-01-14" in scan(data, book, TODAY)["warnings"][0]
    assert "was shut down" in scan(data, book, date(2027, 1, 20))["warnings"][0]


def test_stale_prices_warn(rag, book):
    assert any("59 days ago" in w for w in scan(build_config(rag()), book, date(2027, 3, 1))["warnings"])


def test_terraform_costs(book):
    tf = plan(
        ("aws_instance", "web", {"instance_type": "t3.medium", "root_block_device": [{"volume_size": 20, "volume_type": "gp3"}]}),
        ("aws_db_instance", "db", {"instance_class": "db.t4g.medium", "engine": "postgres", "multi_az": True,
                                   "allocated_storage": 100, "storage_type": "gp3"}),
        ("aws_ebs_volume", "data", {"size": 100, "type": "gp2"}),
        ("aws_nat_gateway", "nat", {}),
        ("aws_lb", "lb", {"load_balancer_type": "application"}),
    )  # fmt: skip
    usage = {"aws_nat_gateway.nat": {"monthly_data_gb": 200}, "aws_lb.lb": {"average_lcu": 2}, "internet": {}}
    usage["internet"] = {"monthly_data_gb": 150}
    r = run(INFRA | {"usage": usage}, book, terraform=tf)
    cost = {i["id"]: D(i["steady_usd"]) for i in r["items"]}
    assert cost == {
        "aws_instance.web": D("30.8"),  # 0.04 * 730 + 20 * 0.08
        "aws_db_instance.db": D("117.9"),  # 0.13 * 730 + 100 * 0.23
        "aws_ebs_volume.data": D("10"),
        "aws_nat_gateway.nat": D("41.85"),  # 0.045 * 730 + 200 * 0.045
        "aws_lb.lb": D("26.28"),  # (0.02 + 2 * 0.008) * 730
        "internet": D("13.5"),
    }
    assert r["unpriced"] == []
    free = run(INFRA | {"usage": usage, "apply_free_tier": True}, book, terraform=tf)
    assert {i["id"]: D(i["steady_usd"]) for i in free["items"]}["internet"] == D("4.5")


def test_unsupported_and_unknown_resources_are_listed(book):
    tf = plan(
        ("aws_lambda_function", "fn", {}),
        ("aws_instance", "big", {"instance_type": "x99.huge"}),
        ("aws_instance", "later", {}),
        ("aws_security_group", "sg", {}),
    )
    names = {u["name"] for u in run(INFRA, book, terraform=tf)["unpriced"]}
    assert names == {"aws_lambda_function.fn", "aws_instance.big", "aws_instance.later"}


def test_region_comes_from_the_plan(book):
    r = run(INFRA, book, terraform=plan(("aws_ebs_volume", "d", {"size": 1}), region="eu-west-1"))
    assert r["region"] == "eu-west-1" and r["unpriced"]


def test_plan_secrets_never_reach_the_report(book):
    tf = plan(("aws_db_instance", "db", {"instance_class": "db.t4g.medium", "engine": "postgres", "password": "hunter2"}),
              ("aws_secret_thing", "s", {"secret_string": "hunter2"}))  # fmt: skip
    assert "hunter2" not in json.dumps(run(INFRA, book, terraform=tf))


def test_scaling_only_moves_spike_cost(book):
    tf = plan(("aws_instance", "web", {"instance_type": "t3.medium"}))
    fixed = run(INFRA, book, terraform=tf)
    scaled = run(INFRA | {"scaling": {"aws_instance.web": {"min": 1, "max": 4}}}, book, terraform=tf)
    assert usd(fixed, "launch_spike") == usd(fixed, "steady") == usd(scaled, "steady")
    # 10x is capped at 4 for 3 days; 2.5x rounds up to 3 for 27 days
    assert usd(scaled, "launch_spike") == D("29.2") * (4 * 3 + 3 * 27) / 30


def test_compose_mapping_and_replicas(book):
    compose = "x-base: &b\n  image: app\nservices:\n"
    compose += "  web:\n    <<: *b\n    deploy:\n      replicas: 3\n  cache:\n    image: redis\n"
    r = run(INFRA | {"compose_mapping": {"web": {"aws_instance_type": "t3.medium"}}}, book, compose=compose)
    assert D(r["items"][0]["steady_usd"]) == D("87.6")
    assert [u["name"] for u in r["unpriced"]] == ["cache"]
