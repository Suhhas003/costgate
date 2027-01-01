"""What an AI agent costs when it gets stuck in a loop, with and without a limit.

An agent sends its whole conversation again on every step, so each step costs more than the one before.
"""

from decimal import Decimal
from typing import Annotated

from pydantic import Field

from .config import Name, Ratio, Strict, validate
from .engine import DAYS, MILLION, money
from .errors import CostGateError
from .pricing import PriceBook

Tokens = Annotated[int, Field(ge=0, le=10_000_000)]
CURVE_POINTS = 60


class Agent(Strict):
    provider: Name
    model: Name
    start_tokens: Tokens = 4000  # instructions, tools and the question
    tool_tokens: Tokens = 1500  # added to the conversation by each tool result
    output_tokens: Tokens = 300  # written by the model on each step
    context_tokens: Annotated[int, Field(ge=1, le=10_000_000)] = 100_000  # older messages are dropped above this
    prompt_cache_read_ratio: Ratio = Decimal(0)
    steps: Annotated[int, Field(ge=1, le=10_000)] = 12  # a normal run
    runs_per_day: Annotated[Decimal, Field(ge=0, le=Decimal("1e9"))] = Decimal(200)
    stuck_ratio: Ratio = Decimal("0.01")
    stuck_minutes: Annotated[int, Field(ge=1, le=43_200)] = 60  # until someone notices
    steps_per_minute: Annotated[int, Field(ge=1, le=1000)] = 10
    max_steps: Annotated[int, Field(ge=1, le=100_000)] | None = None
    max_run_usd: Annotated[Decimal, Field(gt=0, le=Decimal("1e9"))] | None = None


def simulate(data: dict, book: PriceBook) -> dict:
    a = validate(Agent, data, "The agent settings")
    p = book.models.get((a.provider, a.model))
    if p is None:
        raise CostGateError(f"There is no price for {a.provider}/{a.model}.")
    notes = []
    cap = a.context_tokens
    if p.max_input_tokens and cap > p.max_input_tokens:
        cap = p.max_input_tokens
        notes.append(f"{a.model} costs more above {cap:,} input tokens, so the conversation is kept to that size.")
    if a.prompt_cache_read_ratio and p.cached_input is None:
        notes.append(f"{a.model} has no listed cache price, so the input price is used.")
    cached = p.input if p.cached_input is None else p.cached_input
    input_price = (1 - a.prompt_cache_read_ratio) * p.input + a.prompt_cache_read_ratio * cached
    growth = a.tool_tokens + a.output_tokens

    def cost(steps: int) -> Decimal:
        """Cost of a whole run. The conversation grows each step until it reaches the cap."""
        if a.start_tokens >= cap:
            growing = 0
        elif growth == 0:
            growing = steps
        else:
            growing = min(steps, (cap - a.start_tokens) // growth + 1)
        sent = growing * a.start_tokens + growth * growing * (growing - 1) // 2 + (steps - growing) * cap
        return (sent * input_price + steps * a.output_tokens * p.output) / MILLION

    endless = max(a.steps, a.stuck_minutes * a.steps_per_minute)
    stop, reason = endless, None
    if a.max_steps is not None and a.max_steps < stop:
        stop, reason = a.max_steps, "steps"
    if a.max_run_usd is not None and cost(stop) > a.max_run_usd:
        # Spending is only known after a step, so the step that reaches the budget is the last one.
        low, high = 1, stop
        while low < high:
            middle = (low + high) // 2
            low, high = (low, middle) if cost(middle) >= a.max_run_usd else (middle + 1, high)
        if low < stop:
            stop, reason = low, "budget"
    if stop < a.steps:
        notes.append(f"This limit also cuts off normal runs, which need {a.steps} steps.")

    runs = a.runs_per_day * DAYS
    stuck = runs * a.stuck_ratio
    normal_month = (runs - stuck) * cost(a.steps)
    limited_month = (runs - stuck) * cost(min(a.steps, stop)) + stuck * cost(stop)
    endless_month = normal_month + stuck * cost(endless)
    points = sorted({0, a.steps, stop, endless} | {endless * i // CURVE_POINTS for i in range(CURVE_POINTS + 1)})
    return {
        "normal_run_usd": money(cost(a.steps)),
        "stuck_run_usd": money(cost(endless)),
        "limited_run_usd": money(cost(stop)),
        "stuck_steps": endless,
        "limited_steps": stop,
        "limited_by": reason,
        "cuts_normal_runs": stop < a.steps,
        "stuck_runs_per_month": str(stuck.quantize(Decimal("0.1"))),
        "all_normal_month_usd": money(runs * cost(a.steps)),
        "endless_month_usd": money(endless_month),
        "limited_month_usd": money(limited_month),
        "saved_month_usd": money(endless_month - limited_month),
        "curve": [{"step": n, "endless": money(cost(n)), "limited": money(cost(min(n, stop)))} for n in points],
        "notes": notes,
    }
