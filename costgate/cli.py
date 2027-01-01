"""Command line: costgate init, scan, diff and ci."""

import json
import os
import sys
from datetime import date
from pathlib import Path
from typing import Annotated

import typer

from . import __version__
from . import ci as ci_mod
from .comment import comment, fix_lines, pct, section, usd
from .engine import diff as diff_scans
from .engine import scan as run_scan
from .errors import CostGateError
from .fix import find_fix
from .loader import disk_reader, git, load_project
from .pricing import PriceBook

app = typer.Typer(add_completion=False, no_args_is_help=True, help="See what a change will cost before you merge it.")

TEMPLATE = """\
version: 1
project: {name}
region: us-east-1            # ap-south-1 or us-east-1

policy:
  threshold_pct: 15          # fail when the monthly cost rises by more than this
  min_delta_usd: 5           # ignore smaller changes
  mode: fail                 # fail or warn

traffic:
  requests_per_day: 10000

llm_endpoints:
  - name: chat_answer
    provider: openai
    model: gpt-6-luna
    avg_input_tokens: 1200
    avg_output_tokens: 400
    response_cache_hit_ratio: 0.2

# Add infrastructure by pointing at files next to this one:
# sources:
#   terraform: plan.json     # terraform show -json plan.tfplan > plan.json
#   compose: docker-compose.yml
"""


def _fail(message: str) -> None:
    typer.secho(f"Error: {message}", fg="red", err=True)
    raise typer.Exit(2)


def _load(path: Path):
    path = path / "costgate.yaml" if path.is_dir() else path
    return load_project(disk_reader(path.parent), path.name)


def _scan(path: Path, book: PriceBook):
    p = _load(path)
    return p, run_scan(p.config, book, date.today(), p.terraform, p.compose)


def _print_scan(r: dict) -> None:
    s = r["scenarios"]
    typer.secho(f"{r['project']} ({r['region']})", bold=True)
    for i in r["items"]:
        typer.echo(f"  {i['id'][:38]:<38}  {i['detail'][:34]:<34}  {usd(i['steady_usd']):>12}")
    if not r["items"]:
        typer.echo("  Nothing to price yet.")
    typer.echo("")
    for label, key in (("Steady month", "steady"), ("Launch spike month", "launch_spike"), ("Retry storm month", "retry_storm")):
        typer.echo(f"  {label:<74}  {usd(s[key]['usd']):>12}")
    storm = s["retry_storm"]
    typer.echo(f"  One storm adds {usd(storm['extra_usd'])}, at {usd(storm['usd_per_hour'])} an hour.")
    if r["suggestions"]:
        typer.echo("\nWays to save, per month:")
        for x in r["suggestions"][:3]:
            typer.echo(f"  {x['item'][:28]:<28}  {x['title'][:44]:<44}  {usd(x['savings_usd']):>12}")
    for title, rows in (
        ("Not priced", [f"{u['name']}: {u['reason']}" for u in r["unpriced"]]),
        ("Warnings", r["warnings"]),
        ("Assumptions", r["assumptions"]),
    ):
        if rows:
            typer.echo(f"\n{title}:")
            for row in rows:
                typer.echo(f"  - {row}")
    typer.echo(f"\nPrices {r['price_version']}. An estimate, not a bill.")


@app.callback(invoke_without_command=True)
def main(version: Annotated[bool, typer.Option("--version", help="Show the version.")] = False) -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    if version:
        typer.echo(__version__)
        raise typer.Exit()


@app.command()
def init(folder: Annotated[Path, typer.Argument(help="Where to create costgate.yaml.")] = Path(".")) -> None:
    """Create a starter costgate.yaml."""
    target = folder / "costgate.yaml"
    if target.exists():
        _fail(f"{target} already exists.")
    folder.mkdir(parents=True, exist_ok=True)
    name = "".join(c if c.isalnum() or c in "-_" else "-" for c in folder.resolve().name) or "my-app"
    target.write_text(TEMPLATE.format(name=json.dumps(name)), "utf-8")
    typer.echo(f"Created {target}. Edit it, then run: costgate scan")


@app.command()
def scan(
    path: Annotated[Path, typer.Argument(help="costgate.yaml, or its folder.")] = Path("."),
    as_json: Annotated[bool, typer.Option("--json", help="Print JSON.")] = False,
) -> None:
    """Estimate the monthly cost of a project."""
    try:
        _, result = _scan(path, PriceBook.bundled())
    except CostGateError as e:
        _fail(str(e))
    typer.echo(json.dumps(result, indent=2)) if as_json else _print_scan(result)


@app.command()
def diff(
    base: Annotated[Path, typer.Argument(help="The current version.")],
    head: Annotated[Path, typer.Argument(help="The changed version.")],
    as_json: Annotated[bool, typer.Option("--json", help="Print JSON.")] = False,
    as_markdown: Annotated[bool, typer.Option("--markdown", help="Print the pull request comment.")] = False,
) -> None:
    """Compare two versions. Exits with 1 when the gate fails."""
    try:
        book = PriceBook.bundled()
        old, before = _scan(base, book)
        new, after = _scan(head, book)
        change = diff_scans(before, after, old.config.policy)
        way_out = find_fix(new.inputs(), before, after, old.config.policy, book, date.today())
    except CostGateError as e:
        _fail(str(e))
    if as_json:
        typer.echo(json.dumps({"before": before, "after": after, "change": change, "fix": way_out}, indent=2))
    elif as_markdown:
        typer.echo(comment([section(after, change, fix=way_out)], book.version))
    else:
        typer.echo(f"{usd(change['base_usd'])} -> {usd(change['head_usd'])} a month, ", nl=False)
        typer.echo(f"{usd(change['delta_usd'], True)} ({pct(change['delta_pct'])})")
        for c in change["changes"]:
            typer.echo(f"  {c['id'][:50]:<50}  {usd(c['delta_usd'], True):>12}")
        ok = change["gate"] == "passed"
        over = "" if ok else f", {usd(change['over_usd'])} over the limit"
        typer.secho(f"Gate {change['gate']}{over}", fg="green" if ok else "red", bold=True)
        if way_out:
            result = "passes" if way_out["passes"] else f"still {usd(way_out['over_usd'])} over"
            typer.echo(f"\nTo fix it ({usd(way_out['usd'])} a month, {result}):\n{fix_lines(way_out)}")
    if change["gate"] == "failed":
        raise typer.Exit(1)


@app.command()
def ci(
    config: Annotated[str, typer.Option(help="Config paths or patterns, separated by spaces or lines.")] = "costgate.yaml",
    base: Annotated[str | None, typer.Option(help="Base commit. Default: from the GitHub event.")] = None,
    head: Annotated[str | None, typer.Option(help="Head commit. Default: from the GitHub event.")] = None,
    post: Annotated[bool, typer.Option("--comment/--no-comment", help="Comment on the pull request.")] = True,
    records: Annotated[Path | None, typer.Option(help="Write scan records here.")] = None,
    gate: Annotated[bool, typer.Option("--gate/--no-gate", help="Exit with 1 when the gate fails.")] = True,
) -> None:
    """Check a pull request inside GitHub Actions."""
    try:
        event_path = os.environ.get("GITHUB_EVENT_PATH")
        event = json.loads(Path(event_path).read_text("utf-8")) if event_path else {}
        pull = event.get("pull_request") or {}
        head = head or (pull.get("head") or {}).get("sha") or git("rev-parse", "HEAD").strip()
        base = base or (pull.get("base") or {}).get("sha") or event.get("before")
        if base and not base.strip("0"):  # a new branch has no previous commit
            base = None
        for name, value in (("base", base), ("head", head)):
            if value and not all(c in "0123456789abcdef" for c in value.lower()):
                _fail(f"--{name} must be a commit hash.")
        if event.get("forced"):  # the old tip is gone after a force-push, so use the previous commit
            base = next(iter(git("rev-list", "--first-parent", "--max-count=2", head).split()[1:]), None)
        if base:
            base = git("merge-base", base, head).strip()
        outcome = ci_mod.compare(base, head, config.split())
        if not outcome["results"] and not outcome["errors"]:
            _fail(f"No config matches '{config}'.")
        body = ci_mod.render(outcome)
        typer.echo(body)
        if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(summary, "a", encoding="utf-8") as f:
                f.write(body)
        token, repo = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
        if post and pull and token and repo:
            touched = bool(outcome["errors"]) or any(r["touched"] for r in outcome["results"])
            typer.echo("Comment: " + ci_mod.post_comment(repo, pull["number"], body, token, touched))
        if records:
            branch = (pull.get("head") or {}).get("ref") or os.environ.get("GITHUB_REF_NAME", "")
            title = pull.get("title") or git("log", "-1", "--format=%s", head).strip()
            meta = {"head": head, "base": base, "branch": branch, "pr": pull.get("number"), "title": title}
            typer.echo(f"Records: {ci_mod.write_records(outcome, records, **meta)}")
    except CostGateError as e:
        _fail(str(e))
    if gate and ci_mod.failed(outcome):
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
