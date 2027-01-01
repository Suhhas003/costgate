"""List saved scan records in index.json, newest first, for the website."""

import json
import sys
from pathlib import Path

KEEP = (
    "project", "title", "git_sha", "branch", "pr_number", "created_at", "price_version",
    "steady_usd", "delta_usd", "delta_pct", "gate_result", "top_bottleneck",
)  # fmt: skip


def build(root: Path) -> list[dict]:
    rows = []
    for path in (root / "scans").glob("*/*.json"):
        data = json.loads(path.read_text("utf-8"))
        rows.append({"path": path.relative_to(root).as_posix(), **{k: data.get(k) for k in KEEP}})
    return sorted(rows, key=lambda r: (r["created_at"], r["path"]), reverse=True)[:500]


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    scans = build(folder)
    (folder / "index.json").write_text(json.dumps({"schema_version": 1, "scans": scans}, indent=1) + "\n", "utf-8")
    print(f"{len(scans)} scans")
