import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from costgate import ci
from costgate.cli import app
from costgate.comment import section
from costgate.config import Policy, build_config, parse_config
from costgate.engine import diff, scan
from costgate.errors import CostGateError
from costgate.loader import disk_reader, git, load_project
from costgate.pricing import PriceBook

ROOT = Path(__file__).resolve().parent.parent
cli = CliRunner()


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("", "must contain settings"),
        ("version: 1\nproject: [", "not valid YAML at line 2"),
        ("version: 1", "project: Field required"),
        ("version: 1\nproject: a\ntrafic: {}", "trafic: is not a known setting"),
        ("version: 1\nproject: a\ntraffic: {requests_per_day: -1}", "traffic.requests_per_day"),
        ("version: 1\nproject: a\ntraffic: {requests_per_day: .nan}", "traffic.requests_per_day"),
        ("version: 1\nproject: &a x\nregion: *a", "aliases"),
    ],
)
def test_bad_config_explains_itself(text, expected):
    with pytest.raises(CostGateError, match=expected.replace(".", r"\.")):
        parse_config(text)


@pytest.mark.parametrize("name", ["../secret.json", "/etc/passwd", "C:/x.json", "a/../../x"])
def test_sources_stay_inside_the_project(tmp_path, name):
    (tmp_path / "costgate.yaml").write_text(f"version: 1\nproject: a\nsources: {{terraform: '{name}'}}")
    with pytest.raises(CostGateError, match="must be inside"):
        load_project(disk_reader(tmp_path), "costgate.yaml")


@pytest.mark.parametrize("text", ["not json", "[]", "{}", '{"planned_values": 3}', '{"planned_values": {"root_module": []}}'])
def test_bad_plan(text, book):
    from conftest import TODAY

    with pytest.raises(CostGateError):
        scan(build_config({"version": 1, "project": "a"}), book, TODAY, terraform=text)


@pytest.mark.parametrize("folder", sorted(p.name for p in (ROOT / "examples").iterdir() if p.is_dir()))
def test_examples_scan(folder):
    result = cli.invoke(app, ["scan", str(ROOT / "examples" / folder), "--json"])
    assert result.exit_code == 0, result.output
    assert float(json.loads(result.output)["scenarios"]["steady"]["usd"]) > 0
    assert cli.invoke(app, ["scan", str(ROOT / "examples" / folder)]).exit_code == 0


def test_init_then_scan(tmp_path):
    assert cli.invoke(app, ["init", str(tmp_path)]).exit_code == 0
    assert cli.invoke(app, ["init", str(tmp_path)]).exit_code == 2
    assert cli.invoke(app, ["scan", str(tmp_path)]).exit_code == 0


def test_bundled_prices_are_complete():
    book = PriceBook.bundled()
    assert {"ap-south-1", "us-east-1"} <= book.aws.keys()
    for p in book.models.values():
        assert p.output >= p.input > 0 and p.source_url.startswith("https://")


def test_comment_escapes_names(rag, book):
    from conftest import TODAY

    data = rag(name="x` @someone <img src=x> | [a](http://evil)")
    data["project"] = "p`\n# big"
    after = scan(build_config(data), book, TODAY)
    text = section(after, diff(None, after, Policy()))
    assert "<img" not in text and "\n# big" not in text and "x` @someone" not in text


@pytest.fixture
def repo(tmp_path, monkeypatch, rag):
    monkeypatch.chdir(tmp_path)
    for k in ("GITHUB_EVENT_PATH", "GITHUB_TOKEN", "GITHUB_STEP_SUMMARY"):
        monkeypatch.delenv(k, raising=False)
    git("init", "-q")
    git("config", "user.name", "t")
    git("config", "user.email", "t@example.com")

    def commit(data, name="costgate.yaml"):
        Path(name).write_text(data if isinstance(data, str) else json.dumps(data))
        git("add", "-A")
        git("commit", "-qm", "c")
        return git("rev-parse", "HEAD").strip()

    return commit


def test_ci_blocks_and_records(repo, rag, tmp_path):
    base, head = repo(rag()), repo(rag(1800))
    args = ["ci", "--base", base, "--head", head, "--records", "out"]
    result = cli.invoke(app, args)
    assert result.exit_code == 1 and "+17.4%" in result.output
    (saved,) = Path("out/scans/acme-rag-api").glob("*.json")
    data = json.loads(saved.read_text())
    assert data["gate_result"] == "failed" and data["git_sha"] == head
    assert cli.invoke(app, [*args, "--no-gate"]).exit_code == 0


def test_ci_uses_the_current_policy(repo, rag):
    base = repo(rag())
    head = repo(rag(1800) | {"policy": {"threshold_pct": 900}})
    outcome = ci.compare(base, head, ["costgate.yaml"])
    assert ci.failed(outcome) and "edits the cost policy" in ci.render(outcome)


def test_ci_reports_broken_config(repo, rag):
    outcome = ci.compare(repo(rag()), repo("version: 1\nproject: a\noops: 1"), ["*.yaml"])
    assert ci.failed(outcome) and "oops" in ci.render(outcome)


def test_ci_ignores_unrelated_changes(repo, rag):
    outcome = ci.compare(repo(rag()), repo("hello", "notes.txt"), ["costgate.yaml"])
    assert not ci.failed(outcome) and "No cost change" in ci.render(outcome)


def test_ci_survives_a_force_push(repo, rag, monkeypatch):
    repo(rag())
    repo(rag(1800))
    Path("event.json").write_text(json.dumps({"before": "a" * 40, "forced": True}))
    monkeypatch.setenv("GITHUB_EVENT_PATH", "event.json")
    result = cli.invoke(app, ["ci", "--no-gate"])
    assert result.exit_code == 0 and "+17.4%" in result.output
