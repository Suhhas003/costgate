"use client";

import { useEffect, useState } from "react";
import { Stage } from "@/components/hero";
import { PairChart } from "@/components/report";
import { Panel, Select, Slider, Top, Working } from "@/components/ui";
import { useCalc } from "@/lib/calc";
import { warm } from "@/lib/engine";
import { num, usd } from "@/lib/format";
import { llm, site } from "@/lib/site";
import type { AgentResult, AgentSettings } from "@/lib/types";

const first = site.agent;
const FIRST = { key: JSON.stringify({ agent: first.settings }), result: first.result };
const DEFAULT_STEPS = 25;
const DEFAULT_BUDGET = 1;
const percent = (v: number) => `${v}%`;
const time = (m: number) => (m < 60 ? `${m} min` : `${m / 60} h`);

export default function Agents() {
  const [a, setA] = useState<AgentSettings>(first.settings);
  const { result: r, busy, error } = useCalc<AgentResult>("agent", { agent: a }, FIRST);
  useEffect(() => void warm(), []);
  const set = (change: Partial<AgentSettings>) => setA((s) => ({ ...s, ...change }));

  const limited = r.limited_by !== null;
  const saved = Number(r.saved_month_usd);
  const extra = Number(r.endless_month_usd) - Number(r.all_normal_month_usd);
  const times = Math.round(Number(r.stuck_run_usd) / Math.max(1e-9, Number(r.normal_run_usd)));
  const where = r.limited_by === "budget" ? `its budget at step ${num(r.limited_steps)}` : `step ${num(r.limited_steps)}`;
  return (
    <>
      <Top title="Runaway agent" sub="An AI agent gets stuck repeating itself. See what it costs before anyone notices.">
        <button className="btn" disabled={a === first.settings} onClick={() => setA(first.settings)}>
          Reset
        </button>
      </Top>
      <div className="sim">
        <section className="panel side" aria-label="Settings">
          <h2>
            <i style={{ background: "var(--lime)" }} />
            Your limits
          </h2>
          <label className="pick">
            <input type="checkbox" checked={a.max_steps !== null} onChange={(e) => set({ max_steps: e.target.checked ? DEFAULT_STEPS : null })} />
            Stop after a number of steps
          </label>
          {a.max_steps !== null && <Slider label="Most steps" value={a.max_steps} min={5} max={100} step={1} show={num} onChange={(v) => set({ max_steps: v })} />}
          <label className="pick">
            <input type="checkbox" checked={a.max_run_usd !== null} onChange={(e) => set({ max_run_usd: e.target.checked ? DEFAULT_BUDGET : null })} />
            Stop at a spending limit
          </label>
          {a.max_run_usd !== null && (
            <Slider label="Most per run" value={a.max_run_usd} min={0.05} max={5} step={0.05} show={(v) => usd(v)} onChange={(v) => set({ max_run_usd: v })} />
          )}
          <h2>
            <i style={{ background: "var(--red)" }} />
            When it gets stuck
          </h2>
          <Slider label="Runs that get stuck" value={Math.round(a.stuck_ratio * 1000) / 10} min={0} max={10} step={0.5} show={percent} onChange={(v) => set({ stuck_ratio: v / 100 })} />
          <Slider label="Until someone notices" value={a.stuck_minutes} min={30} max={720} step={30} show={time} onChange={(v) => set({ stuck_minutes: v })} />
          <Slider label="Steps per minute" value={a.steps_per_minute} min={1} max={30} step={1} show={num} onChange={(v) => set({ steps_per_minute: v })} />
          <h2>
            <i style={{ background: "var(--cyan)" }} />
            Your agent
          </h2>
          <Select
            label="Model"
            value={`${a.provider}/${a.model}`}
            options={llm.models.map((m) => [`${m.provider}/${m.model}`, m.model])}
            onChange={(v) => {
              const [provider, model] = v.split("/");
              set({ provider, model });
            }}
          />
          <Slider label="Runs per day" value={a.runs_per_day} min={10} max={5000} step={10} show={num} onChange={(v) => set({ runs_per_day: v })} />
          <Slider label="Steps in a normal run" value={a.steps} min={1} max={60} step={1} show={num} onChange={(v) => set({ steps: v })} />
          <Slider label="Starting tokens" value={a.start_tokens} min={500} max={30000} step={500} show={num} onChange={(v) => set({ start_tokens: v })} />
          <Slider label="Tokens per tool result" value={a.tool_tokens} min={0} max={10000} step={100} show={num} onChange={(v) => set({ tool_tokens: v })} />
          <Slider
            label="Prompt cache reads"
            value={Math.round(a.prompt_cache_read_ratio * 100)}
            min={0}
            max={90}
            step={5}
            show={percent}
            onChange={(v) => set({ prompt_cache_read_ratio: v / 100 })}
          />
        </section>
        <div className="out min-w-0">
          <Stage
            small
            tone={limited ? (r.cuts_normal_runs ? "warned" : "passed") : "failed"}
            stop={limited}
            stopIsGood
            size={limited ? 0 : 45}
            labels={["Stuck agent", "No limit", "Limit on", "Your bill"]}
            state={limited ? "Limit on" : "No limit"}
            headline={limited ? `Saves ${usd(saved, 0)} a month` : `Wastes ${usd(extra, 0)} a month`}
            text={
              limited
                ? `A stuck run stops at ${where}. Without a limit it would reach ${num(r.stuck_steps)} steps and cost ${usd(r.stuck_run_usd)}.`
                : `One stuck run goes on for ${num(r.stuck_steps)} steps. It costs as much as ${num(times)} normal runs.`
            }
            value={Number(limited ? r.limited_run_usd : r.stuck_run_usd)}
            aside="per stuck run"
          />
          <Working busy={busy} error={error} />
          <div className="two">
            <Panel title="One stuck run" sub="Cost so far at each step. Hover to inspect.">
              <PairChart
                x="step"
                rows={r.curve.map((p) => ({ step: p.step, endless: Number(p.endless), limited: Number(p.limited) }))}
                lines={[
                  ["endless", "No limit", "#fb7185"],
                  ...(limited ? ([["limited", "With your limit", "#c3f36b", "9 5"]] as [string, string, string, string][]) : []),
                ]}
                xLabel={(v) => `Step ${num(v)}`}
                summary={`Without a limit a stuck run costs ${usd(r.stuck_run_usd)}. With your limit it costs ${usd(r.limited_run_usd)}.`}
              />
            </Panel>
            <Panel title="Your monthly bill" sub={`About ${Number(r.stuck_runs_per_month).toLocaleString("en-US")} runs would get stuck.`}>
              <div className="mt">
                {[
                  ["If nothing got stuck", r.all_normal_month_usd],
                  ["With stuck runs, no limit", r.endless_month_usd],
                  ["With stuck runs, your limit", r.limited_month_usd],
                ].map(([name, v]) => (
                  <div className="li" key={name}>
                    <span>{name}</span>
                    <span className="num">{usd(v)}</span>
                  </div>
                ))}
              </div>
              <div className="unit">
                <div>
                  <span className="muted">One normal run</span>
                  <span className="num">{usd(r.normal_run_usd, Number(r.normal_run_usd) < 0.1 ? 4 : 2)}</span>
                </div>
                <div>
                  <span className="muted">One stuck run</span>
                  <span className="num">{usd(r.stuck_run_usd)}</span>
                </div>
              </div>
            </Panel>
          </div>
          <Panel className="mt" title="Why it grows so fast">
            <p className="muted">
              An agent sends the whole conversation again on every step, so each step costs more than the last. This page assumes older messages are dropped above{" "}
              {num(100000)} tokens, or sooner if the model charges more for long input. A spending limit is checked after each step, so the last step can go slightly over.
            </p>
            {r.notes.map((n) => (
              <p key={n} className="warn mt">
                {n}
              </p>
            ))}
          </Panel>
        </div>
      </div>
    </>
  );
}
