import json
from decimal import Decimal as D

import pytest
from conftest import TODAY

from costgate import fix, web
from costgate.agent import simulate
from costgate.comment import fix_lines, section
from costgate.config import Policy
from costgate.errors import CostGateError
from costgate.users import profit

AGENT = {"provider": "openai", "model": "gpt-6-luna", "start_tokens": 1000, "tool_tokens": 400, "output_tokens": 100}


def by_hand(steps, start=1000, growth=500, cap=100_000, out=100, price_in=D("0.10"), price_out=D("0.50")):
    """Add up every step one by one."""
    sent = sum(min(cap, start + growth * i) for i in range(steps))
    return (sent * price_in + steps * out * price_out) / 1_000_000


@pytest.mark.parametrize("cap", [500, 1000, 1400, 3000, 100_000])
@pytest.mark.parametrize("steps", [1, 2, 7, 600])
def test_agent_matches_adding_up_each_step(book, cap, steps):
    r = simulate(AGENT | {"context_tokens": cap, "steps": 1, "stuck_minutes": steps, "steps_per_minute": 1}, book)
    assert D(r["stuck_run_usd"]) == pytest.approx(by_hand(steps, cap=cap), abs=D("0.000001"))


def test_agent_month_by_hand(book):
    r = simulate(AGENT | {"steps": 10, "runs_per_day": 100, "stuck_ratio": "0.02", "max_steps": 20}, book)
    normal, stuck, limited = by_hand(10), by_hand(600), by_hand(20)
    near = {"abs": D("0.00001")}
    assert D(r["endless_month_usd"]) == pytest.approx(2940 * normal + 60 * stuck, **near)
    assert D(r["limited_month_usd"]) == pytest.approx(2940 * normal + 60 * limited, **near)
    assert D(r["saved_month_usd"]) == pytest.approx(60 * (stuck - limited), **near)
    assert (r["limited_steps"], r["limited_by"], r["stuck_runs_per_month"]) == (20, "steps", "60.0")


def test_agent_budget_stops_at_the_first_step_that_reaches_it(book):
    r = simulate(AGENT | {"max_run_usd": "0.05", "steps": 5}, book)
    assert r["limited_by"] == "budget"
    assert by_hand(r["limited_steps"]) >= D("0.05") > by_hand(r["limited_steps"] - 1)


def test_agent_without_a_limit_saves_nothing(book):
    r = simulate(AGENT, book)
    assert D(r["saved_month_usd"]) == 0 and r["limited_by"] is None


def test_agent_warns_when_normal_runs_are_cut(book):
    r = simulate(AGENT | {"steps": 12, "max_steps": 8}, book)
    assert r["cuts_normal_runs"] and "normal runs" in r["notes"][0]


@pytest.mark.parametrize("bad", [{"steps": 0}, {"model": "nope"}, {"stuck_ratio": 2}, {"oops": 1}])
def test_agent_mistakes_are_explained(book, bad):
    with pytest.raises(CostGateError):
        simulate(AGENT | bad, book)


BUSINESS = {"users": 5000, "requests_per_user": 5, "price_usd": 10, "paying_ratio": "0.05", "fee_ratio": "0.03"}


def project(rag, **kw):
    return {"config": rag(**kw), "terraform": None, "compose": None}


def test_profit_by_hand(rag, book):
    # 5,000 users x 5 requests is the spec's 25,000 a day, which costs $203.765625
    r = profit(BUSINESS | {"other_usd": 100}, project(rag), book, TODAY)
    assert D(r["cost_usd"]) == D("303.765625")
    assert D(r["revenue_usd"]) == D("2425")  # 250 paying x $10, less 3%
    assert D(r["profit_usd"]) == D("2121.234375")
    each = D("203.765625") / 5000
    assert r["break_even_users"] == 226  # 100 / (0.485 - 0.04075...) = 225.1
    assert 226 * (D("0.485") - each) >= 100 > 225 * (D("0.485") - each)


def test_heaviest_use_is_where_profit_reaches_zero(rag, book):
    r = profit(BUSINESS, project(rag), book, TODAY)
    most = D(r["most_requests_per_user"])
    at = lambda n: D(profit(BUSINESS | {"requests_per_user": str(n)}, project(rag), book, TODAY)["profit_usd"])  # noqa: E731
    assert at(most) >= 0 > at(most + D("0.1"))


def test_break_even_price(rag, book):
    price = profit(BUSINESS, project(rag), book, TODAY)["break_even_price_usd"]
    r = profit(BUSINESS | {"price_usd": price}, project(rag), book, TODAY)
    assert abs(D(r["profit_usd"])) < D("0.01")


def test_losing_on_every_user_never_breaks_even(rag, book):
    r = profit(BUSINESS | {"price_usd": "0.5"}, project(rag), book, TODAY)
    assert r["break_even_users"] is None and D(r["profit_usd"]) < 0


def test_free_product_and_zero_use(rag, book):
    r = profit({"users": 10, "requests_per_user": 0}, project(rag), book, TODAY)
    assert r["margin_pct"] is None and r["most_requests_per_user"] is None and D(r["cost_usd"]) == 0


def scans(rag, book, **kw):
    return fix.scan_inputs(project(rag), book, TODAY), fix.scan_inputs(project(rag, **kw), book, TODAY)


def test_fix_brings_the_change_under_the_limit(rag, book):
    before, after = scans(rag, book, tokens=1800)
    f = fix.find_fix(project(rag, tokens=1800), before, after, Policy(), book, TODAY)
    assert f["passes"] and len(f["steps"]) == 1
    line = f["steps"][0]["lines"][0]
    fixed = fix.scan_inputs(project(rag, tokens=1800, **{line["key"]: line["after"]}), book, TODAY)
    assert fixed["scenarios"]["steady"]["usd"] == f["usd"]
    assert f"- {line['key']}: {line['before']}" in fix_lines(f) and f"+ {line['key']}: {line['after']}" in fix_lines(f)


def test_fix_admits_when_it_is_not_enough(rag, book):
    before, after = scans(rag, book, tokens=60000)
    f = fix.find_fix(project(rag, tokens=60000), before, after, Policy(), book, TODAY)
    assert not f["passes"] and D(f["over_usd"]) > 0
    keys = [(s["item"], x["key"]) for s in f["steps"] for x in s["lines"]]
    assert len(keys) == len(set(keys))
    assert fix_lines(f).count("# costgate.yaml, chat_answer") == 1


def test_no_fix_when_it_passes(rag, book):
    before, after = scans(rag, book)
    assert fix.find_fix(project(rag), before, after, Policy(), book, TODAY) is None


def test_fix_never_turns_off_failover(book):
    def inputs(multi):
        values = {
            "instance_class": "db.t4g.medium",
            "engine": "postgres",
            "multi_az": multi,
            "allocated_storage": 20,
            "storage_type": "gp3",
        }
        db = {"address": "aws_db_instance.db", "mode": "managed", "type": "aws_db_instance", "values": values}
        plan = json.dumps({"planned_values": {"root_module": {"resources": [db]}}})
        return {"config": {"version": 1, "project": "a"}, "terraform": plan, "compose": None}

    before, after = (fix.scan_inputs(inputs(m), book, TODAY) for m in (False, True))
    assert after["suggestions"]
    assert fix.find_fix(inputs(True), before, after, Policy(), book, TODAY) is None


def test_fix_cannot_break_out_of_its_code_block(rag, book):
    name = "x\n```\n# hi @someone"
    before, after = (fix.scan_inputs(project(rag, tokens=t, name=name), book, TODAY) for t in (1200, 1800))
    f = fix.find_fix(project(rag, tokens=1800, name=name), before, after, Policy(), book, TODAY)
    from costgate.engine import diff

    text = section(after, diff(before, after, Policy()), fix=f)
    assert text.count("```") == 2 and "\n# hi" not in text


def test_site_calls():
    config = {"version": 1, "project": "a"}
    reply = json.loads(web.run(json.dumps({"op": "users", "business": {"users": 3}, "inputs": {"config": config}})))
    assert reply["ok"]
    reply = json.loads(web.run(json.dumps({"op": "agent", "agent": {"provider": "x", "model": "y"}})))
    assert reply == {"ok": False, "error": "There is no price for x/y."}


@pytest.mark.parametrize("name", ["acme-rag-api", "support-agent", "insight-worker"])
def test_user_cost_equals_the_normal_scan(name):
    """Servers must be counted once, not once per user."""
    from test_web import files

    f = files(name)
    config = web.load_yaml(f["costgate"], "costgate.yaml")
    daily = int(config["traffic"]["requests_per_day"])
    inputs = {"config": config, "terraform": f["terraform"], "compose": f["compose"]}
    r = web.run_users({"business": {"users": daily // 4, "requests_per_user": 4}, "inputs": inputs})
    assert abs(D(r["cost_usd"]) - D(web.scan_inputs(inputs)["scenarios"]["steady"]["usd"])) < D("0.00001")
