"""Run the gate inside GitHub Actions, comparing two commits without checking either out."""

import fnmatch
import json
import os
import re
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

from .comment import MARKER, code, comment, plain, section
from .config import Policy
from .engine import diff, scan
from .errors import CostGateError
from .fix import find_fix
from .loader import git, git_reader, load_project
from .pricing import PriceBook


def find_configs(commits: list[str], patterns: list[str]) -> list[str]:
    files = set()
    for commit in commits:
        files |= set(git("ls-tree", "-r", "-z", "--name-only", "--full-tree", commit).split("\0"))
    return sorted(f for f in files if any(fnmatch.fnmatch(f, p) for p in patterns))


def compare(base: str | None, head: str, patterns: list[str]) -> dict:
    """Scan every matching config in both commits with the same prices."""
    book, today = PriceBook.bundled(), datetime.now(UTC).date()
    read_head, read_base = git_reader(head), git_reader(base) if base else (lambda _: None)
    results, errors = [], []
    for path in find_configs([c for c in (base, head) if c], patterns):
        if read_head(path) is None:
            continue
        try:
            new = load_project(read_head, path)
            after = scan(new.config, book, today, new.terraform, new.compose)
        except CostGateError as e:
            errors.append((path, str(e)))
            continue
        before, policy, note = None, new.config.policy, None
        if read_base(path) is not None:
            try:
                old = load_project(read_base, path)
                before = scan(old.config, book, today, old.terraform, old.compose)
                # A pull request must not be able to loosen the limit it is judged by.
                if old.config.policy != policy:
                    note = "This pull request edits the cost policy. The current policy was used for this check."
                    policy = old.config.policy
            except CostGateError:
                note = "The current version could not be read, so this is treated as a new project."
                policy = Policy()
        change = diff(before, after, policy)
        way_out = find_fix(new.inputs(), before, after, policy, book, today)
        touched = bool(change["changes"] or change["newly_unpriced"] or note or before is None)
        results.append(
            {"path": path, "before": before, "after": after, "change": change, "note": note, "touched": touched, "fix": way_out}
        )
    return {"results": results, "errors": errors, "price_version": book.version}


def render(outcome: dict) -> str:
    parts = [section(r["after"], r["change"], r["note"], r["fix"]) for r in outcome["results"] if r["touched"]]
    for path, message in outcome["errors"]:
        parts.append(f"#### {code(path)}: ERROR\n\n{plain(message)}\n")
    return comment(parts, outcome["price_version"])


def failed(outcome: dict) -> bool:
    return bool(outcome["errors"]) or any(r["change"]["gate"] == "failed" for r in outcome["results"])


def record(r: dict, head: str, base: str | None, branch: str, pr: int | None, title: str) -> dict:
    a, c = r["after"], r["change"]
    return {
        "schema_version": 1,
        "project": a["project"],
        "title": title[:200],
        "git_sha": head,
        "base_sha": base,
        "branch": branch[:200],
        "pr_number": pr,
        "created_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "price_version": a["price_version"],
        "steady_usd": a["scenarios"]["steady"]["usd"],
        "spike_usd": a["scenarios"]["launch_spike"]["usd"],
        "storm_usd": a["scenarios"]["retry_storm"]["usd"],
        "delta_usd": c["delta_usd"],
        "delta_pct": c["delta_pct"],
        "gate_result": c["gate"],
        "top_bottleneck": a["top_item"],
        "change": c,
        "report": a,
    }


def write_records(outcome: dict, folder: Path, **meta) -> int:
    count = 0
    for r in outcome["results"]:
        if not r["touched"]:
            continue
        data = record(r, **meta)
        slug = re.sub(r"[^a-z0-9-]+", "-", data["project"].lower()).strip("-")[:60] or "project"
        target = folder / "scans" / slug
        target.mkdir(parents=True, exist_ok=True)
        stamp = data["created_at"].replace(":", "").replace("-", "")
        (target / f"{stamp}-{meta['head'][:10]}.json").write_text(json.dumps(data, indent=1), "utf-8")
        count += 1
    return count


def post_comment(repo: str, pr: int, body: str, token: str, always: bool) -> str:
    api = f"{os.environ.get('GITHUB_API_URL', 'https://api.github.com')}/repos/{repo}"

    def call(method, url, data=None):
        request = urllib.request.Request(
            url,
            method=method,
            data=None if data is None else json.dumps(data).encode(),
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "Content-Type": "application/json",
                "User-Agent": "costgate",
            },
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)

    try:
        existing, page = None, 1
        while existing is None:
            batch = call("GET", f"{api}/issues/{pr}/comments?per_page=100&page={page}")
            mine = (c for c in batch if c["body"].startswith(MARKER) and c["user"]["type"] == "Bot")
            existing = next(mine, None)
            if len(batch) < 100:
                break
            page += 1
        if existing:
            call("PATCH", f"{api}/issues/comments/{existing['id']}", {"body": body})
            return "updated"
        if not always:
            return "skipped"
        call("POST", f"{api}/issues/{pr}/comments", {"body": body})
        return "created"
    except urllib.error.HTTPError as e:
        if e.code in (403, 404):  # forks get a read-only token
            return "no permission to comment, see the job summary"
        raise CostGateError(f"GitHub refused the comment: HTTP {e.code}") from e
    except urllib.error.URLError as e:
        raise CostGateError(f"Could not reach GitHub: {e.reason}") from e
