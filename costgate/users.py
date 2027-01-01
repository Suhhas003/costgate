"""Cost and profit per user for a project, in a steady month."""

from dataclasses import replace
from datetime import date
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from typing import Annotated

from pydantic import Field

from .config import Amount, Ratio, Strict, build_config, validate
from .engine import money, price, segments, total
from .pricing import PriceBook

CURVE_POINTS = 40


class Business(Strict):
    users: Annotated[int, Field(ge=1, le=1_000_000_000)]
    requests_per_user: Amount = Decimal(5)  # a day
    price_usd: Amount = Decimal(0)  # a month, for each paying user
    paying_ratio: Ratio = Decimal(1)
    fee_ratio: Ratio = Decimal(0)  # kept by the payment provider
    other_usd: Amount = Decimal(0)  # anything CostGate does not price


def profit(data: dict, inputs: dict, book: PriceBook, today: date) -> dict:
    b = validate(Business, data, "The business settings")
    config = build_config({k: v for k, v in inputs["config"].items() if k != "sources"})
    priced = price(config, book, today, inputs.get("terraform") or None, inputs.get("compose") or None)

    def bill(requests: Decimal) -> Decimal:
        llm = [replace(i, requests=requests) for i in priced.llm]
        return total(replace(priced, llm=llm), segments(config, "steady"))

    # Servers and databases stay the same size here. Only LLM usage grows with users.
    servers = bill(Decimal(0))
    fixed = servers + b.other_usd
    each = bill(b.requests_per_user) - servers
    earned = b.price_usd * b.paying_ratio * (1 - b.fee_ratio)
    cost = fixed + each * b.users
    revenue = earned * b.users
    margin = earned - each
    break_even = None
    if margin > 0:
        break_even = max(1, int((fixed / margin).to_integral_value(ROUND_CEILING)))
    # How heavy the average user can get before the month makes a loss.
    spare = earned - fixed / b.users
    most_requests = None
    if each > 0 and spare >= 0:
        most_requests = (spare / (each / b.requests_per_user)).quantize(Decimal("0.1"), ROUND_FLOOR)
    share = b.paying_ratio * (1 - b.fee_ratio)
    top = b.users * 2 if break_even is None else max(b.users * 2, min(break_even * 2, b.users * 20))
    points = sorted({top * i // CURVE_POINTS for i in range(CURVE_POINTS + 1)} | {b.users})
    return {
        "project": config.project,
        "requests_per_day": str(b.requests_per_user * b.users),
        "cost_usd": money(cost),
        "fixed_usd": money(fixed),
        "llm_usd": money(each * b.users),
        "revenue_usd": money(revenue),
        "profit_usd": money(revenue - cost),
        "profit_year_usd": money((revenue - cost) * 12),
        "cost_per_user_usd": money(cost / b.users),
        "llm_per_user_usd": money(each),
        "revenue_per_user_usd": money(earned),
        "margin_pct": None if revenue == 0 else str(((revenue - cost) / revenue * 100).quantize(Decimal("0.1"))),
        "break_even_users": break_even,
        "break_even_price_usd": None if share == 0 else money(cost / b.users / share),
        "most_requests_per_user": None if most_requests is None else str(most_requests),
        "curve": [{"users": n, "cost": money(fixed + each * n), "revenue": money(earned * n)} for n in points],
        "unpriced": priced.unpriced,
    }
