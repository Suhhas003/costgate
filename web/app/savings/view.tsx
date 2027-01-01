"use client";

import { useEffect, useState } from "react";
import { FixPanel } from "@/components/fix";
import { CopyButton, Panel, ProjectPicker, Status, Top } from "@/components/ui";
import { call } from "@/lib/engine";
import { signed, usd } from "@/lib/format";
import { site } from "@/lib/site";
import { useStore } from "@/lib/store";
import type { ModelRow } from "@/lib/types";

export default function Savings() {
  const { cur, scan, head, result, apply, reset, edited, edit } = useStore();
  const [rows, setRows] = useState<ModelRow[]>(site.projects[cur].models);
  const original = JSON.stringify(head) === JSON.stringify(scan.head);

  useEffect(() => {
    if (original) return setRows(site.projects[cur].models);
    let live = true;
    const wait = setTimeout(
      () =>
        call<{ rows: ModelRow[] }>("models", { inputs: head }).then(
          (r) => live && setRows(r.rows),
          () => {},
        ),
      250,
    );
    return () => {
      live = false;
      clearTimeout(wait);
    };
  }, [cur, head, original]);

  const now = Number(result.change.head_usd);
  const start = Number(scan.change.head_usd);
  const saved = start - now;
  const list = result.after.suggestions;
  const used = head.config.llm_endpoints![0];
  const max = Math.max(...rows.map((r) => r.usd ?? 0));
  return (
    <>
      <Top title="Ways to save" sub="Every saving is calculated from your current settings, never guessed.">
        <ProjectPicker />
        <button className="btn" onClick={reset} disabled={!edited}>
          Reset
        </button>
      </Top>
      {result.fix && <FixPanel fix={result.fix} className="mb-4" />}
      <div className="two" style={{ marginTop: 0 }}>
        <Panel title="Suggestions" sub="Savings overlap, so the list is worked out again after each one.">
          <div className="mt">
            {list.map((s) => (
              <div className="fix" key={s.item + s.title}>
                <div>
                  <b>{s.title}</b>
                  <span className="muted">
                    {s.item}. {s.why}
                  </span>
                </div>
                <span className="num">{usd(s.savings_usd)}/mo</span>
                <button className="btn" onClick={() => apply(s)} aria-label={`Apply: ${s.title}`}>
                  Apply
                </button>
              </div>
            ))}
            {!list.length && <p className="muted">Nothing left worth changing at these settings.</p>}
          </div>
          <Status />
        </Panel>
        <Panel title="Your plan" sub={scan.title}>
          <div className="total mt">{usd(now)}</div>
          <p className="muted">
            a month.{" "}
            {Math.abs(saved) < 0.005
              ? "Apply a suggestion to start saving."
              : saved > 0
                ? `That saves ${usd(saved)} a month, or ${usd(saved * 12)} a year.`
                : `That is ${usd(-saved)} more than the change as submitted.`}
          </p>
          <div className="row mt">
            <CopyButton text={result.yaml} label="Copy costgate.yaml" />
          </div>
          <pre tabIndex={0} aria-label="costgate.yaml with your changes" className="max-h-72">
            {result.yaml}
          </pre>
        </Panel>
      </div>
      <Panel className="mt" title="The same work on every model" sub="LLM cost per month only. Price says nothing about answer quality, so test before you switch.">
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Model</th>
                <th className="hm w-2/5">Compared</th>
                <th className="r">Per month</th>
                <th className="r">Against now</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => {
                const mine = r.model === used.model && r.provider === used.provider;
                const current = rows.find((x) => x.model === used.model && x.provider === used.provider)?.usd ?? 0;
                return (
                  <tr key={r.provider + r.model}>
                    <td>
                      <b>{r.model}</b> <span className="muted">{r.provider}</span>
                      {r.shutdown && <div className="warn">Shuts down {r.shutdown}</div>}
                    </td>
                    <td className="hm">
                      <div className="bar" style={{ width: `${((r.usd ?? 0) / max) * 100}%`, opacity: mine ? 1 : 0.5 }} />
                    </td>
                    <td className="r num">{r.usd === null ? "Input too long" : usd(r.usd)}</td>
                    <td className="r num">{mine || r.usd === null ? "" : signed(r.usd - current)}</td>
                    <td className="r">
                      {mine ? (
                        <span className="tag yes">In use</span>
                      ) : (
                        <button
                          className="btn"
                          aria-label={`Use ${r.model}`}
                          onClick={() => edit((c) => void Object.assign(c.llm_endpoints![0], { provider: r.provider, model: r.model }))}
                        >
                          Use
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Panel>
    </>
  );
}
