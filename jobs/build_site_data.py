"""Build the website's sample data and the engine bundle, using the real engine."""

import copy
import hashlib
import json
import zipfile
from pathlib import Path

import yaml

from costgate import fix, web
from costgate.pricing import PriceBook

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "web" / "public"
DB = "aws_db_instance.main"

# Sample pull requests, newest first: title, number, days ago, settings before, settings after.
PROJECTS = {
    "acme-rag-api": [
        ("Expand system prompt", 12, 0, {"avg_input_tokens": 1200}, {"avg_input_tokens": 1800}),
        ("Trim retrieved context", 11, 2, {"avg_input_tokens": 1500}, {"avg_input_tokens": 1200}),
        (
            "Cache repeated questions", 9, 6,
            {"avg_input_tokens": 1500, "response_cache_hit_ratio": 0.1}, {"avg_input_tokens": 1500},
        ),
        (
            "Add longer chat history", 7, 9,
            {"avg_input_tokens": 900, "response_cache_hit_ratio": 0.1},
            {"avg_input_tokens": 1500, "response_cache_hit_ratio": 0.1},
        ),
    ],
    "support-agent": [
        ("Upgrade the database", 31, 1, {}, {DB: {"instance_class": "db.r6g.large"}}),
        ("Shorten reply template", 29, 3, {"avg_output_tokens": 420}, {}),
        ("Attach customer history", 26, 8, {"avg_input_tokens": 1000, "avg_output_tokens": 420}, {"avg_output_tokens": 420}),
    ],
    "insight-worker": [
        ("Move to gpt-6-luna", 18, 1, {"model": "gpt-4o-mini"}, {"model": "gpt-6-luna"}),
        (
            "Summarise full documents", 16, 5,
            {"model": "gpt-4o-mini", "avg_input_tokens": 1800}, {"model": "gpt-4o-mini"},
        ),
    ],
}  # fmt: skip


# What the two calculators show before a visitor changes anything. Made-up numbers, real prices.
AGENT = {
    "provider": "openai",
    "model": "gpt-6.1-terra",
    "start_tokens": 4000,
    "tool_tokens": 1500,
    "output_tokens": 300,
    "prompt_cache_read_ratio": 0,
    "steps": 12,
    "runs_per_day": 200,
    "stuck_ratio": 0.01,
    "stuck_minutes": 60,
    "steps_per_minute": 10,
    "max_steps": 25,
    "max_run_usd": None,
}
BUSINESS = {
    "acme-rag-api": {"users": 5000, "requests_per_user": 5, "price_usd": 9, "paying_ratio": 0.05},
    "support-agent": {"users": 500, "requests_per_user": 12, "price_usd": 2, "paying_ratio": 0.6},
    "insight-worker": {"users": 500, "requests_per_user": 8, "price_usd": 15, "paying_ratio": 0.1},
}


def inputs_for(folder: Path) -> dict:
    config = yaml.safe_load((folder / "costgate.yaml").read_text("utf-8"))
    sources = config.pop("sources", {})
    files = {k: (folder / v).read_text("utf-8") for k, v in sources.items()}
    return {"config": config, "terraform": files.get("terraform"), "compose": files.get("compose")}


def patched(inputs: dict, patch: dict) -> dict:
    out = copy.deepcopy(inputs)
    endpoint = out["config"]["llm_endpoints"][0]["name"]
    for address, change in patch.items():
        if "." in address:
            out = fix.apply_change(out, address, change)
    plain = {k: v for k, v in patch.items() if "." not in k}
    return fix.apply_change(out, endpoint, plain) if plain else out


def main() -> None:
    projects = []
    for name, history in PROJECTS.items():
        inputs = inputs_for(ROOT / "examples" / name)
        scans = []
        for title, number, days_ago, old, new in history:
            base, head = patched(inputs, old), patched(inputs, new)
            result = web.compare({"base": base, "head": head})
            meta = {"id": f"{name}-{number}", "title": title, "number": number, "days_ago": days_ago}
            scans.append({**meta, "base": base, "head": head, **result})
        head = scans[0]["head"]
        business = {**BUSINESS[name], "fee_ratio": 0.03, "other_usd": 0}
        projects.append(
            {
                "name": name,
                "scans": scans,
                "models": web.models({"inputs": head})["rows"],
                "business": business,
                "profit": web.run_users({"business": business, "inputs": head}),
            }
        )
    book = PriceBook.bundled()
    examples = {}
    for name in PROJECTS:
        folder = ROOT / "examples" / name
        examples[name] = {
            "costgate": (folder / "costgate.yaml").read_text("utf-8"),
            "terraform": (folder / "plan.json").read_text("utf-8") if (folder / "plan.json").exists() else "",
            "compose": (folder / "docker-compose.yml").read_text("utf-8") if (folder / "docker-compose.yml").exists() else "",
        }
    for folder in ("data", "engine"):
        (PUBLIC / folder).mkdir(parents=True, exist_ok=True)
    bundle = PUBLIC / "engine" / "costgate.zip"
    digest = hashlib.sha256()
    with zipfile.ZipFile(bundle, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted((ROOT / "costgate").rglob("*")):
            if path.suffix in (".py", ".json") and path.name not in ("cli.py", "ci.py", "loader.py"):
                digest.update(path.read_bytes())
                z.write(path, path.relative_to(ROOT).as_posix())
    data = {
        "projects": projects,
        "examples": examples,
        "prices": book.raw,
        "price_version": book.version,
        "agent": {"settings": AGENT, "result": web.run_agent({"agent": AGENT})},
        "engine_id": digest.hexdigest()[:12],
    }
    (PUBLIC / "data" / "site.json").write_text(json.dumps(data), "utf-8")
    print(f"{sum(len(p['scans']) for p in projects)} sample scans, prices {book.version}")


if __name__ == "__main__":
    main()
