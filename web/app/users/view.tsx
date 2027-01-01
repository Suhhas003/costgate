"use client";

import { useEffect, useMemo, useState } from "react";
import { Stage } from "@/components/hero";
import { PairChart } from "@/components/report";
import { Panel, ProjectPicker, Slider, Top, Working } from "@/components/ui";
import { useCalc } from "@/lib/calc";
import { warm } from "@/lib/engine";
import { num, usd } from "@/lib/format";
import { site } from "@/lib/site";
import { useStore } from "@/lib/store";
import type { Business, Profit } from "@/lib/types";

const SIZES = [10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000, 50000, 100000, 200000, 500000, 1000000];
const percent = (v: number) => `${v}%`;
/** Small amounts need more decimals to mean anything. */
const small = (v: string) => usd(v, Number(v) !== 0 && Math.abs(Number(v)) < 0.1 ? 4 : 2);

export default function Users() {
  const { cur } = useStore();
  return <Calculator key={cur} />;
}

function Calculator() {
  const { cur, scan, head } = useStore();
  const project = site.projects[cur];
  const [b, setB] = useState<Business>(project.business);
  const first = useMemo(() => ({ key: JSON.stringify({ business: project.business, inputs: scan.head }), result: project.profit }), [project, scan]);
  const { result: r, busy, error } = useCalc<Profit>("users", { business: b, inputs: head }, first);
  useEffect(() => void warm(), []);
  const set = (change: Partial<Business>) => setB((s) => ({ ...s, ...change }));

  const profit = Number(r.profit_usd);
  const loss = profit < 0;
  const paying = Math.round(b.users * b.paying_ratio);
  return (
    <>
      <Top title="Cost per user" sub="Find out if each user makes you money, and when they start to lose it.">
        <ProjectPicker />
        <button className="btn" disabled={b === project.business} onClick={() => setB(project.business)}>
          Reset
        </button>
      </Top>
      <div className="sim">
        <section className="panel side" aria-label="Settings">
          <h2>
            <i style={{ background: "var(--cyan)" }} />
            Your users
          </h2>
          <Slider
            label="Users"
            value={Math.max(0, SIZES.indexOf(b.users))}
            min={0}
            max={SIZES.length - 1}
            step={1}
            show={(i) => num(SIZES[i])}
            onChange={(i) => set({ users: SIZES[i] })}
          />
          <Slider label="Requests each, per day" value={b.requests_per_user} min={1} max={200} step={1} show={num} onChange={(v) => set({ requests_per_user: v })} />
          <h2>
            <i style={{ background: "var(--violet)" }} />
            Your price
          </h2>
          <Slider label="Monthly price" value={b.price_usd} min={0} max={100} step={1} show={(v) => `$${v}`} onChange={(v) => set({ price_usd: v })} />
          <Slider label="Users who pay" value={Math.round(b.paying_ratio * 100)} min={1} max={100} step={1} show={percent} onChange={(v) => set({ paying_ratio: v / 100 })} />
          <Slider label="Payment fees" value={Math.round(b.fee_ratio * 100)} min={0} max={30} step={1} show={percent} onChange={(v) => set({ fee_ratio: v / 100 })} />
          <Slider label="Other monthly costs" value={b.other_usd} min={0} max={5000} step={50} show={(v) => `$${num(v)}`} onChange={(v) => set({ other_usd: v })} />
          <p className="muted mt">The app itself comes from the Simulator, so changes you make there count here too.</p>
        </section>
        <div className="out min-w-0">
          <Stage
            small
            tone={loss ? "failed" : "passed"}
            stop={loss}
            size={loss ? 30 : 0}
            labels={["Your users", "Making money", "Losing money", "Profit"]}
            state={loss ? "Losing money" : "Making money"}
            headline={`${usd(Math.abs(profit), 0)} ${loss ? "lost" : "profit"} a month`}
            text={`${num(b.users)} users cost ${usd(r.cost_usd)} to serve. ${num(paying)} of them pay, which brings in ${usd(r.revenue_usd)} after fees.`}
            value={Number(r.cost_per_user_usd)}
            aside="cost per user a month"
          />
          <Working busy={busy} error={error} />
          <Panel className="mt" title="Where you start losing money">
            <div className="facts">
              <div>
                <span className="muted">Heaviest average use</span>
                <span className="num">{r.most_requests_per_user === null ? "None" : num(r.most_requests_per_user)}</span>
                <span className="muted">
                  {r.most_requests_per_user === null ? "You lose money at any level of use" : `requests a day each. You are at ${num(b.requests_per_user)}`}
                </span>
              </div>
              <div>
                <span className="muted">Lowest price</span>
                <span className="num">{r.break_even_price_usd === null ? "None" : usd(r.break_even_price_usd)}</span>
                <span className="muted">a month to cover costs. You charge ${b.price_usd}</span>
              </div>
              <div>
                <span className="muted">Users to break even</span>
                <span className="num">{r.break_even_users === null ? "Never" : num(r.break_even_users)}</span>
                <span className="muted">{r.break_even_users === null ? "Each new user adds to the loss" : "at this price and use"}</span>
              </div>
              <div>
                <span className="muted">Margin</span>
                <span className="num">{r.margin_pct === null ? "None" : `${num(r.margin_pct)}%`}</span>
                <span className="muted">{r.margin_pct === null ? "There is no income yet" : "of income left after costs"}</span>
              </div>
            </div>
          </Panel>
          <div className="two">
            <Panel title="As you grow" sub="Monthly cost against income. Hover to inspect.">
              <PairChart
                x="users"
                rows={r.curve.map((p) => ({ users: p.users, cost: Number(p.cost), revenue: Number(p.revenue) }))}
                lines={[
                  ["revenue", "Income", "#c3f36b"],
                  ["cost", "Cost", "#f472b6", "9 5"],
                ]}
                xLabel={(v) => `${num(v)} users`}
                summary={`At ${num(b.users)} users, cost is ${usd(r.cost_usd)} and income is ${usd(r.revenue_usd)}.`}
              />
            </Panel>
            <Panel title="One average user" sub="Per month.">
              <div className="mt">
                {[
                  ["Brings in", small(r.revenue_per_user_usd)],
                  ["LLM cost", small(r.llm_per_user_usd)],
                  ["Share of fixed costs", small(String(Number(r.fixed_usd) / b.users))],
                  ["Leaves you", small(String(profit / b.users))],
                ].map(([name, v]) => (
                  <div className="li" key={name}>
                    <span>{name}</span>
                    <span className="num">{v}</span>
                  </div>
                ))}
              </div>
              <p className="muted mt">
                Servers and databases are kept at their current size. A much bigger app would need larger ones, so check the Simulator as you grow.
              </p>
              {r.unpriced.length > 0 && <p className="warn mt">Not included: {r.unpriced.map((u) => u.name).join(", ")}.</p>}
            </Panel>
          </div>
        </div>
      </div>
    </>
  );
}
