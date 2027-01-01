"""The pull request comment. Every name from a config file is treated as untrusted text."""

import re
from decimal import Decimal

MARKER = "<!-- costgate -->"


def usd(value, sign: bool = False) -> str:
    v = Decimal(value)
    prefix = "-" if v < 0 and round(v, 2) else "+" if sign else ""
    return f"{prefix}${abs(v):,.2f}"


def pct(value) -> str:
    return "new cost" if value is None else f"{Decimal(value):+.1f}%"


def code(text) -> str:
    clean = re.sub(r"[`|<>\r\n\x00-\x1f]", " ", str(text)).strip()[:120]
    return f"`{clean or '?'}`"


def plain(text) -> str:
    return re.sub(r"([\\`*_{}\[\]<>|@#~])", r"\\\1", re.sub(r"[\r\n\x00-\x1f]", " ", str(text)))[:300].replace("\\@", "&#64;")


def section(head: dict, change: dict, policy_note: str | None = None) -> str:
    s, storm = head["scenarios"], head["scenarios"]["retry_storm"]
    label = {"passed": "PASSED", "failed": "FAILED", "warned": "WARNING"}[change["gate"]]
    before = usd(change["base_usd"]) if change["base_usd"] else "$0.00 (new project)"
    lines = [
        f"#### {code(head['project'])}: {label}",
        "",
        "| | Per month |",
        "| :--- | ---: |",
        f"| Before | {before} |",
        f"| After | **{usd(change['head_usd'])}** |",
        f"| Change | **{usd(change['delta_usd'], True)}** ({pct(change['delta_pct'])}) |",
        f"| Launch spike month | {usd(s['launch_spike']['usd'])} |",
        f"| Retry storm, {Decimal(storm['hours']):g} h | {usd(storm['extra_usd'], True)} "
        f"({usd(storm['usd_per_hour'])}/h, normally {usd(storm['normal_usd_per_hour'])}/h) |",
        "",
    ]
    if change["gate"] != "passed":
        lines += [
            f"Over the limit by **{usd(change['over_usd'])}** a month. The policy allows "
            f"{Decimal(change['threshold_pct']):g}%, ignoring changes up to {usd(change['min_delta_usd'])}.",
            "",
        ]
    if change["changes"]:
        lines.append("**What changed**")
        for c in change["changes"][:8]:
            detail = ""
            if c["status"] == "changed" and c["before"] != c["after"]:
                detail = f": {code(c['before'])} → {code(c['after'])}"
            elif c["status"] != "changed":
                detail = f" ({c['status']})"
            for f in c["fields"]:
                detail += f", {f['name'].replace('_', ' ')} {Decimal(f['before']):,} → {Decimal(f['after']):,}"
            lines.append(f"- {code(c['id'])}{detail}: {usd(c['delta_usd'], True)}")
        lines.append("")
    if change["gate"] != "passed" and head["suggestions"]:
        lines.append("**Ways to save**")
        for x in head["suggestions"][:3]:
            lines.append(f"- {plain(x['title'])} for {code(x['item'])}: {usd(x['savings_usd'])}/month")
        lines.append("")
    for w in head["warnings"]:
        lines.append(f"> **Warning:** {plain(w)}")
    if policy_note:
        lines.append(f"> **Note:** {policy_note}")
    notes = [f"- Not priced: {code(u['name'])}, {plain(u['reason'])}" for u in head["unpriced"][:20]]
    notes += [f"- {plain(a)}" for a in head["assumptions"][:20]]
    missing = len(head["unpriced"])
    title = f"Assumptions and {missing} unpriced item{'s' * (missing != 1)}" if missing else "Assumptions"
    lines += ["", f"<details><summary>{title}</summary>", "", *(notes or ["- None"]), "", "</details>", ""]
    return "\n".join(lines)


def comment(sections: list[str], price_version: str) -> str:
    body = "\n".join(sections) or "No cost change in this pull request.\n"
    foot = f"<sub>Estimate from list prices checked {price_version[:10]}. Not a bill.</sub>"
    return f"{MARKER}\n### CostGate pre-flight report\n\n{body}\n{foot}\n"
