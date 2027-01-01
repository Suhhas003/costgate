import json
from datetime import date

import pytest

from costgate.pricing import PriceBook

TODAY = date(2027, 1, 1)


@pytest.fixture
def book():
    """Fixed prices, so a price update never breaks these tests."""
    src = "https://example.com"
    llm = {
        "schema": 1, "kind": "llm", "checked_date": "2027-01-01",
        "models": [
            {"provider": "openai", "model": "gpt-6-luna", "input": "0.10", "cached_input": "0.01",
             "cache_write": "0.125", "output": "0.50", "max_input_tokens": 272000, "source_url": src},
            {"provider": "openai", "model": "gpt-4o-mini", "input": "0.15", "cached_input": "0.075", "output": "0.60",
             "shutdown_date": "2027-01-14", "replacement": "gpt-6-luna", "source_url": src},
        ],
    }  # fmt: skip
    aws = {
        "schema": 1, "kind": "aws", "region": "us-east-1", "checked_date": "2027-01-01", "sources": [src],
        "prices": {
            "ec2:t3.medium": "0.04", "ec2:t4g.medium": "0.03", "ebs:gp2": "0.10", "ebs:gp3": "0.08",
            "nat:hour": "0.045", "nat:gb": "0.045", "alb:hour": "0.02", "alb:lcu": "0.008",
            "rds:postgres:db.t4g.medium:single": "0.065", "rds:postgres:db.t4g.medium:multi": "0.13",
            "rds-storage:gp3:single": "0.115", "rds-storage:gp3:multi": "0.23", "egress:gb": "0.09",
        },
    }  # fmt: skip
    return PriceBook.from_files({"llm.json": json.dumps(llm), "aws.json": json.dumps(aws)})


@pytest.fixture
def rag():
    """The worked example from section 7 of the spec."""

    def make(tokens=1200, **endpoint):
        return {
            "version": 1,
            "project": "acme-rag-api",
            "traffic": {"requests_per_day": 25000},
            "llm_endpoints": [
                {
                    "name": "chat_answer",
                    "provider": "openai",
                    "model": "gpt-6-luna",
                    "avg_input_tokens": tokens,
                    "avg_output_tokens": 450,
                    "response_cache_hit_ratio": 0.25,
                    **endpoint,
                }
            ],
        }

    return make
