"""The costgate.yaml schema."""

from decimal import Decimal
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .errors import CostGateError

Ratio = Annotated[Decimal, Field(ge=0, le=1)]
Amount = Annotated[Decimal, Field(ge=0, le=Decimal("1e12"))]
Name = Annotated[str, Field(min_length=1, max_length=120)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Policy(Strict):
    threshold_pct: Amount = Decimal(15)
    min_delta_usd: Amount = Decimal(5)
    mode: Literal["fail", "warn"] = "fail"


class Traffic(Strict):
    requests_per_day: Amount = Decimal(0)


class Endpoint(Strict):
    name: Name
    provider: Name
    model: Name
    avg_input_tokens: Amount
    avg_output_tokens: Amount
    calls_per_request: Amount = Decimal(1)
    response_cache_hit_ratio: Ratio = Decimal(0)
    prompt_cache_read_ratio: Ratio = Decimal(0)
    prompt_cache_write_ratio: Ratio = Decimal(0)

    @model_validator(mode="after")
    def _cache_ratios(self):
        if self.prompt_cache_read_ratio + self.prompt_cache_write_ratio > 1:
            raise ValueError("prompt_cache_read_ratio and prompt_cache_write_ratio cannot add up to more than 1")
        return self


class Steady(Strict):
    retry_multiplier: Annotated[Decimal, Field(ge=1, le=100)] = Decimal("1.05")


class LaunchSpike(Strict):
    peak_multiplier: Annotated[Decimal, Field(ge=1, le=10000)] = Decimal(10)
    peak_days: Annotated[Decimal, Field(ge=0, le=30)] = Decimal(3)
    sustained_multiplier: Annotated[Decimal, Field(ge=0, le=10000)] = Decimal("2.5")


class RetryStorm(Strict):
    duration_hours: Annotated[Decimal, Field(gt=0, le=720)] = Decimal(24)
    retry_multiplier: Annotated[Decimal, Field(ge=1, le=100)] = Decimal("3.5")


class Scenarios(Strict):
    steady: Steady = Steady()
    launch_spike: LaunchSpike = LaunchSpike()
    retry_storm: RetryStorm = RetryStorm()


class Sources(Strict):
    """Extra files to read, relative to costgate.yaml."""

    terraform: str | None = None
    compose: str | None = None


class Usage(Strict):
    """What a config file cannot say about one resource."""

    monthly_data_gb: Amount | None = None
    average_lcu: Amount | None = None


class ComposeMapping(Strict):
    aws_instance_type: Name
    count: Annotated[int, Field(ge=0, le=10000)] | None = None


class Scaling(Strict):
    min: Annotated[int, Field(ge=0, le=10000)]
    max: Annotated[int, Field(ge=0, le=10000)]

    @model_validator(mode="after")
    def _order(self):
        if self.min > self.max:
            raise ValueError("min cannot be larger than max")
        return self


class Config(Strict):
    version: Literal[1]
    project: Name
    region: Name = "us-east-1"
    policy: Policy = Policy()
    traffic: Traffic = Traffic()
    llm_endpoints: Annotated[list[Endpoint], Field(max_length=200)] = []
    scenarios: Scenarios = Scenarios()
    sources: Sources = Sources()
    usage: dict[str, Usage] = {}
    compose_mapping: dict[str, ComposeMapping] = {}
    scaling: dict[str, Scaling] = {}
    apply_free_tier: bool = False

    @model_validator(mode="after")
    def _unique_endpoints(self):
        names = [e.name for e in self.llm_endpoints]
        if len(names) != len(set(names)):
            raise ValueError("llm_endpoints names must be unique")
        return self


class _Loader(yaml.SafeLoader):
    """SafeLoader without aliases, which can expand a small file into a huge one."""

    def compose_node(self, parent, index):
        if self.check_event(yaml.AliasEvent):
            raise CostGateError("YAML aliases (*name) are not supported.")
        return super().compose_node(parent, index)


def load_yaml(text: str, label: str, allow_aliases: bool = False):
    if len(text) > 2_000_000:
        raise CostGateError(f"{label} is larger than 2 MB.")
    try:
        return yaml.load(text, Loader=yaml.SafeLoader if allow_aliases else _Loader)  # noqa: S506
    except (yaml.YAMLError, RecursionError) as e:
        mark = getattr(e, "problem_mark", None)
        where = f" at line {mark.line + 1}" if mark else ""
        raise CostGateError(f"{label} is not valid YAML{where}: {getattr(e, 'problem', None) or 'cannot be read'}") from e


def parse_config(text: str, label: str = "costgate.yaml") -> Config:
    data = load_yaml(text, label)
    if not isinstance(data, dict):
        raise CostGateError(f"{label} must contain settings such as 'version: 1' and 'project: my-app'.")
    return build_config(data, label)


def build_config(data: dict, label: str = "costgate.yaml") -> Config:
    return validate(Config, data, label)


def validate[T: Strict](schema: type[T], data: dict, label: str) -> T:
    """Check settings against a schema, and explain any mistakes in plain words."""
    try:
        return schema.model_validate(data)
    except ValidationError as e:
        lines = []
        for err in e.errors()[:10]:
            where = ".".join(str(p) for p in err["loc"]) or "file"
            msg = "is not a known setting" if err["type"] == "extra_forbidden" else err["msg"]
            lines.append(f"  {where}: {msg}")
        raise CostGateError(f"{label} {'have' if label.endswith('s') else 'has'} problems:\n" + "\n".join(lines)) from e
