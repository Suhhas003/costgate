"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { GateTag, Panel, ProjectPicker, Tabs, Top } from "@/components/ui";
import { ago, day, pct, usd } from "@/lib/format";
import { DATA, REPO, site } from "@/lib/site";
import { useStore } from "@/lib/store";
import type { Change, LiveRow } from "@/lib/types";

type Row = { href: string; title: string; number: number | null; when: string; cost: number; pct: string | null; gate: Change["gate"]; project: string };
const SAMPLE = "Sample projects";
const LIVE = "Live from GitHub";

export default function Scans() {
  const { cur } = useStore();
  const [source, setSource] = useState(SAMPLE);
  const [filter, setFilter] = useState("All");
  const [live, setLive] = useState<LiveRow[] | null>(null);
  const [error, setError] = useState("");

  const load = () => {
    setError("");
    fetch(`${DATA}index.json`)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error())))
      .then((d) => setLive(d.scans))
      .catch(() => setError("The live scans could not be loaded."));
  };
  useEffect(() => {
    if (source === LIVE && !live) load();
  }, [source, live]);

  const rows: Row[] =
    source === SAMPLE
      ? site.projects[cur].scans.map((s) => ({
          href: `/scans/report?id=${s.id}`,
          title: s.title,
          number: s.number,
          when: ago(s.days_ago),
          cost: Number(s.change.head_usd),
          pct: s.change.delta_pct,
          gate: s.change.gate,
          project: "",
        }))
      : (live ?? []).map((s) => ({
          href: `/scans/report?path=${encodeURIComponent(s.path)}`,
          title: s.title,
          number: s.pr_number,
          when: day(s.created_at),
          cost: Number(s.steady_usd),
          pct: s.delta_pct,
          gate: s.gate_result,
          project: s.project,
        }));
  const shown = rows.filter((r) => filter === "All" || (filter === "Passed") === (r.gate === "passed"));
  const max = Math.max(1, ...shown.map((r) => r.cost));
  const bars = shown.slice(0, 12).reverse();
  return (
    <>
      <Top title="Scan history" sub={source === SAMPLE ? "Every pull request and what it would have cost." : "Saved by CostGate running on its own repository."}>
        <Tabs label="Source" options={[SAMPLE, LIVE]} value={source} onPick={setSource} />
      </Top>
      <Panel>
        <div className="head">
          {source === SAMPLE ? <ProjectPicker /> : <a href={`${REPO}/tree/costgate-data`}>See the raw records</a>}
          <Tabs label="Filter scans" options={["All", "Blocked", "Passed"]} value={filter} onPick={setFilter} />
        </div>
        {error ? (
          <p className="note bad mt" role="alert">
            {error}{" "}
            <button className="btn" onClick={load}>
              Try again
            </button>
          </p>
        ) : source === LIVE && !live ? (
          <p className="muted mt">Loading scans…</p>
        ) : !shown.length ? (
          <p className="muted mt">No scans match this filter.</p>
        ) : (
          <>
            <div className="trend">
              {bars.map((r) => (
                <Link key={r.href} href={r.href} className={`trendbar ${r.gate === "passed" ? "yes" : "no"}`} aria-label={`${r.title}, ${usd(r.cost)}`}>
                  <span className="num">{usd(r.cost, 0)}</span>
                  <i style={{ height: Math.round((r.cost / max) * 112) }} />
                </Link>
              ))}
            </div>
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    <th>Change</th>
                    <th className="hm">When</th>
                    <th className="r">Monthly</th>
                    <th className="r">Change</th>
                    <th className="r">Result</th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((r) => (
                    <tr key={r.href}>
                      <td>
                        <Link href={r.href}>{r.title}</Link> <span className="muted">{r.number ? `#${r.number}` : ""}</span>
                        {r.project && <div className="muted">{r.project}</div>}
                      </td>
                      <td className="hm muted">{r.when}</td>
                      <td className="r num">{usd(r.cost)}</td>
                      <td className="r num">{pct(r.pct)}</td>
                      <td className="r">
                        <GateTag gate={r.gate} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </Panel>
    </>
  );
}
