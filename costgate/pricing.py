"""Versioned price files. Nothing here touches the network."""

import hashlib
import json
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from importlib import resources

STALE_DAYS = 45


@dataclass(frozen=True)
class ModelPrice:
    provider: str
    model: str
    input: Decimal
    cached_input: Decimal | None
    cache_write: Decimal | None
    output: Decimal
    max_input_tokens: int | None
    shutdown_date: date | None
    replacement: str | None
    source_url: str
    checked_date: date


@dataclass
class PriceBook:
    models: dict[tuple[str, str], ModelPrice]
    aws: dict[str, dict]
    version: str
    raw: dict[str, dict] = field(repr=False, default_factory=dict)

    @classmethod
    def from_files(cls, files: dict[str, str]) -> "PriceBook":
        models, aws, raw = {}, {}, {}
        digest = hashlib.sha256()
        newest = date.min
        for name in sorted(files):
            doc = json.loads(files[name], parse_float=Decimal)
            digest.update(json.dumps(doc, sort_keys=True, default=str).encode())
            raw[name] = doc
            newest = max(newest, date.fromisoformat(doc["checked_date"]))
            if doc["kind"] == "llm":
                for row in doc["models"]:
                    price = ModelPrice(
                        provider=row["provider"],
                        model=row["model"],
                        input=Decimal(row["input"]),
                        cached_input=_dec(row.get("cached_input")),
                        cache_write=_dec(row.get("cache_write")),
                        output=Decimal(row["output"]),
                        max_input_tokens=row.get("max_input_tokens"),
                        shutdown_date=_date(row.get("shutdown_date")),
                        replacement=row.get("replacement"),
                        source_url=row["source_url"],
                        checked_date=date.fromisoformat(doc["checked_date"]),
                    )
                    models[(price.provider, price.model)] = price
            else:
                aws[doc["region"]] = doc
        return cls(models, aws, f"{newest.isoformat()}-{digest.hexdigest()[:8]}", raw)

    @classmethod
    def bundled(cls) -> "PriceBook":
        folder = resources.files("costgate") / "prices"
        return cls.from_files({p.name: p.read_text("utf-8") for p in folder.iterdir() if p.name.endswith(".json")})

    def aws_price(self, region: str, key: str) -> Decimal | None:
        value = self.aws.get(region, {}).get("prices", {}).get(key)
        return None if value is None else Decimal(value)

    def stale(self, today: date, region: str | None, uses_llm: bool) -> list[str]:
        out = []
        for name, doc in self.raw.items():
            used = uses_llm if doc["kind"] == "llm" else doc["region"] == region
            age = (today - date.fromisoformat(doc["checked_date"])).days
            if used and age > STALE_DAYS:
                out.append(f"Prices in {name} were last checked {age} days ago.")
        return out


def _dec(value):
    return None if value is None else Decimal(value)


def _date(value):
    return None if value is None else date.fromisoformat(value)
