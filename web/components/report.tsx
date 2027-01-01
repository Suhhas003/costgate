"use client";

import { Area, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { num, signed, usd } from "@/lib/format";
import type { Change, Report, Scenario } from "@/lib/types";
import { Panel } from "./ui";

const LINES: [Scenario, string, string, string][] = [
  ["steady", "Steady", "#5eead4", ""],
  ["launch_spike", "Launch spike", "#f472b6", "9 5"],
  ["retry_storm", "Retry storm", "#fbbf24", "2 5"],
];
const COLORS = ["#a78bfa", "#5eead4", "#f472b6", "#fbbf24", "#7c8cf8", "#c3f36b", "#fb923c"];

type Tip = { active?: boolean; label?: number | string; payload?: readonly { payload?: Record<string, number> }[] };
function DayTip({ active, label, payload }: Tip) {
  const row = payload?.[0]?.payload;
  if (!active || !row) return null;
  return (
    <div className="tip">
      <b>Day {label}</b>
      {LINES.map(([k, name, color]) => (
        <div key={k}>
          <span style={{ color }}>{name}</span>
          <span className="num">{usd(row[k])}</span>
        </div>
      ))}
    </div>
  );
}

export function MonthChart({ report, subs }: { report: Report; subs?: [string, string, string] }) {
  const rows = report.daily.steady.map((_, i) => ({
    day: i + 1,
    steady: Number(report.daily.steady[i]),
    launch_spike: Number(report.daily.launch_spike[i]),
    retry_storm: Number(report.daily.retry_storm[i]),
  }));
  rows.unshift({ day: 0, steady: 0, launch_spike: 0, retry_storm: 0 });
  const notes = subs ?? ["Normal traffic", "10x for 3 days, then 2.5x", `${num(report.scenarios.retry_storm.hours)} h of retries from day 10`];
  return (
    <Panel title="How the month could go" sub="Running total by day. Hover to inspect a day.">
      <div className="chart" role="img" aria-label={`Month-end totals: ${LINES.map(([k, n]) => `${n} ${usd(report.scenarios[k].usd)}`).join(", ")}`}>
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={rows} margin={{ top: 8, right: 24, bottom: 0, left: 0 }} accessibilityLayer={false}>
            <CartesianGrid vertical={false} stroke="#ffffff14" />
            <XAxis dataKey="day" type="number" domain={[0, 30]} ticks={[1, 10, 20, 30]} tickFormatter={(d) => `Day ${d}`} tickLine={false} axisLine={false} tick={{ fill: "#a9a9c4" }} />
            <YAxis width={62} tickCount={5} tickFormatter={(v) => `$${num(v)}`} tickLine={false} axisLine={false} tick={{ fill: "#a9a9c4" }} />
            <Tooltip content={<DayTip />} cursor={{ stroke: "#fff6" }} isAnimationActive={false} />
            <Area dataKey="launch_spike" stroke="none" fill="#f472b6" fillOpacity={0.08} isAnimationActive={false} activeDot={false} />
            {[LINES[1], LINES[2], LINES[0]].map(([k, , color, dash]) => (
              <Line key={k} dataKey={k} stroke={color} strokeWidth={2.5} strokeDasharray={dash} dot={false} isAnimationActive={false} />
            ))}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <div className="scen">
        {LINES.map(([k, name, color, dash], i) => (
          <div key={k}>
            <svg viewBox="0 0 26 6" className="inline" aria-hidden="true">
              <path d="M0 3H26" stroke={color} strokeWidth="3" strokeDasharray={dash} />
            </svg>
            {name}
            <span className="num">{usd(report.scenarios[k].usd)}</span>
            <span className="muted">{notes[i]}</span>
          </div>
        ))}
      </div>
    </Panel>
  );
}

/** Two straight comparisons on one chart, such as cost against revenue. */
export function PairChart(props: {
  rows: Record<string, number>[];
  x: string;
  lines: [key: string, name: string, color: string, dash?: string][];
  xLabel: (v: number) => string;
  summary: string;
}) {
  const last = props.rows[props.rows.length - 1][props.x];
  return (
    <>
      <div className="chart" role="img" aria-label={props.summary}>
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={props.rows} margin={{ top: 8, right: 36, bottom: 0, left: 0 }} accessibilityLayer={false}>
            <CartesianGrid vertical={false} stroke="#ffffff14" />
            <XAxis dataKey={props.x} type="number" domain={[0, last]} tickCount={5} tickFormatter={(v) => num(v)} tickLine={false} axisLine={false} tick={{ fill: "#a9a9c4" }} />
            <YAxis width={72} tickCount={5} tickFormatter={(v) => `$${num(v)}`} tickLine={false} axisLine={false} tick={{ fill: "#a9a9c4" }} />
            <Tooltip
              cursor={{ stroke: "#fff6" }}
              isAnimationActive={false}
              content={({ active, payload }) => {
                const row = payload?.[0]?.payload as Record<string, number> | undefined;
                return active && row ? (
                  <div className="tip">
                    <b>{props.xLabel(row[props.x])}</b>
                    {props.lines.map(([k, name, color]) => (
                      <div key={k}>
                        <span style={{ color }}>{name}</span>
                        <span className="num">{usd(row[k])}</span>
                      </div>
                    ))}
                  </div>
                ) : null;
              }}
            />
            {props.lines.map(([k, , color, dash]) => (
              <Line key={k} dataKey={k} stroke={color} strokeWidth={2.5} strokeDasharray={dash} dot={false} isAnimationActive={false} />
            ))}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <div className="legend">
        {props.lines.map(([k, name, color, dash]) => (
          <span key={k}>
            <svg viewBox="0 0 26 6" aria-hidden="true">
              <path d="M0 3H26" stroke={color} strokeWidth="3" strokeDasharray={dash} />
            </svg>
            {name}
          </span>
        ))}
      </div>
    </>
  );
}

const flat = (r: Report | null) =>
  (r?.items ?? []).flatMap((i) =>
    i.parts.length ? i.parts.map((p) => ({ name: `${i.id}, ${p.label}`, usd: Number(p.usd) })) : [{ name: i.id, usd: Number(i.steady_usd) }],
  );

export function Breakdown({ before, after, perDay }: { before?: Report | null; after: Report; perDay?: number }) {
  const items = flat(after).filter((i) => i.usd > 0);
  const old = new Map(flat(before ?? null).map((i) => [i.name, i.usd]));
  const total = Number(after.scenarios.steady.usd);
  const top = items.reduce((a, i) => (i.usd > a.usd ? i : a), { name: "nothing yet", usd: 0 });
  const was = (name: string, now: number) => {
    if (!before) return "";
    const v = old.get(name);
    return v === undefined ? "new" : Math.abs(v - now) < 0.005 ? "" : `was ${usd(v)}`;
  };
  return (
    <Panel title="Where the money goes" sub={`Biggest item: ${top.name}.`}>
      <div className="stack" aria-hidden="true">
        {items.map((i, n) => (
          <i key={i.name} style={{ flex: i.usd, background: COLORS[n % COLORS.length] }} />
        ))}
      </div>
      {items.map((i, n) => (
        <div className="li" key={i.name}>
          <i style={{ background: COLORS[n % COLORS.length] }} />
          <span>
            {i.name}
            <span className="muted block">{was(i.name, i.usd)}</span>
          </span>
          <span className="num">{usd(i.usd)}</span>
          <small className="num">{Math.round((i.usd / total) * 100)}%</small>
        </div>
      ))}
      <div className="unit">
        {perDay ? (
          <div>
            <span className="muted">Per 1,000 requests</span>
            <span className="num">{usd((total / (perDay * 30)) * 1000)}</span>
          </div>
        ) : null}
        <div>
          <span className="muted">Per year at this rate</span>
          <span className="num">{usd(total * 12)}</span>
        </div>
      </div>
    </Panel>
  );
}

export function Changes({ change }: { change: Change }) {
  return (
    <Panel title="What changed" sub={change.changes.length ? undefined : "Nothing that affects cost."}>
      {change.changes.map((c) => (
        <div className="fix" key={c.id} style={{ gridTemplateColumns: "minmax(0,1fr) auto" }}>
          <div>
            <b>{c.id}</b>
            <span className="muted">
              {[
                c.status !== "changed" ? `${c.status}: ${c.after ?? c.before}` : c.before !== c.after ? `${c.before} → ${c.after}` : "",
                ...(c.fields ?? []).map((f) => `${f.name.replaceAll("_", " ")} ${num(f.before)} → ${num(f.after)}`),
              ]
                .filter(Boolean)
                .join(", ")}
            </span>
          </div>
          <span className="num" style={{ color: Number(c.delta_usd) > 0 ? "var(--red)" : undefined }}>
            {signed(c.delta_usd)}
          </span>
        </div>
      ))}
    </Panel>
  );
}

export function Notes({ report }: { report: Report }) {
  const groups: [string, string[]][] = [
    ["Warnings", report.warnings],
    ["Not priced", report.unpriced.map((u) => `${u.name}: ${u.reason}`)],
    ["Assumptions", report.assumptions],
  ];
  const shown = groups.filter(([, rows]) => rows.length);
  return (
    <Panel title="Good to know" sub={shown.length ? undefined : "Everything in this project was priced."}>
      {shown.map(([name, rows]) => (
        <div key={name} className="mt">
          <b className={name === "Warnings" ? "text-(--amber)" : ""}>{name}</b>
          <ul className="plainlist">
            {rows.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
        </div>
      ))}
    </Panel>
  );
}
