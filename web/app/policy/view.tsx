"use client";

import { useEffect, useMemo, useState } from "react";
import { CopyButton, GateTag, Panel, Slider, Tabs, Top } from "@/components/ui";
import { call, warm } from "@/lib/engine";
import { pct, signed } from "@/lib/format";
import { site } from "@/lib/site";
import { DEFAULT_POLICY, useStore } from "@/lib/store";
import type { Change } from "@/lib/types";

const scans = site.projects.flatMap((p) => p.scans.map((s) => ({ ...s, project: p.name })));
const original = scans.map((s) => s.change);

export default function PolicyPage() {
  const { policy, setPolicy } = useStore();
  const [changes, setChanges] = useState<Change[]>(original);
  const [error, setError] = useState("");
  const standard = JSON.stringify(policy) === JSON.stringify(DEFAULT_POLICY);
  useEffect(() => void warm(), []);
  useEffect(() => {
    if (standard) return setChanges(original);
    let live = true;
    const wait = setTimeout(
      () =>
        call<{ changes: Change[] }>("regate", { policy, scans: scans.map(({ before, after }) => ({ before, after })) }).then(
          (r) => live && (setChanges(r.changes), setError("")),
          (e: Error) => live && setError(e.message),
        ),
      80,
    );
    return () => {
      live = false;
      clearTimeout(wait);
    };
  }, [policy, standard]);

  const stopped = changes.filter((c) => c.gate !== "passed").length;
  const yaml = useMemo(
    () => `policy:\n  threshold_pct: ${policy.threshold_pct}\n  min_delta_usd: ${policy.min_delta_usd}\n  mode: ${policy.mode}\n`,
    [policy],
  );
  return (
    <>
      <Top title="Policy" sub="Decide how much a pull request may add to the bill.">
        <button className="btn" disabled={standard} onClick={() => setPolicy(DEFAULT_POLICY)}>
          Reset
        </button>
      </Top>
      <div className="two" style={{ marginTop: 0 }}>
        <Panel
          title="What this policy would have done"
          sub={`${stopped} of ${scans.length} sample pull requests would have been ${policy.mode === "fail" ? "blocked" : "flagged"}.`}
        >
          {error && <p className="note bad">{error}</p>}
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>Pull request</th>
                  <th className="r">Change</th>
                  <th className="r hm">Percent</th>
                  <th className="r">Result</th>
                </tr>
              </thead>
              <tbody>
                {scans.map((s, i) => (
                  <tr key={s.id} className={changes[i].gate !== original[i].gate ? "hit" : ""}>
                    <td>
                      <b>{s.title}</b>
                      <div className="muted">{s.project}</div>
                    </td>
                    <td className="r num">{signed(s.change.delta_usd)}</td>
                    <td className="r num hm">{pct(s.change.delta_pct)}</td>
                    <td className="r">
                      <GateTag gate={changes[i].gate} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
        <div>
          <Panel title="Your limits" sub="A pull request is stopped only when it passes both." className="plain">
            <div className="mt">
              <Slider label="Largest increase allowed" value={policy.threshold_pct} min={0} max={50} step={1} show={(v) => `${v}%`} onChange={(v) => setPolicy({ threshold_pct: v })} />
              <Slider label="Ignore changes up to" value={policy.min_delta_usd} min={0} max={100} step={1} show={(v) => `$${v}`} onChange={(v) => setPolicy({ min_delta_usd: v })} />
            </div>
            <div className="mt">
              <Tabs
                label="When over the limit"
                options={["Block the merge", "Only warn"]}
                value={policy.mode === "fail" ? "Block the merge" : "Only warn"}
                onPick={(v) => setPolicy({ mode: v === "Only warn" ? "warn" : "fail" })}
              />
            </div>
          </Panel>
          <Panel title="Use it" sub="Paste this into costgate.yaml." className="mt" side={<CopyButton text={yaml} />}>
            <pre>{yaml}</pre>
            <p className="muted mt">A pull request that edits this section is still judged by the limits already on main, so it cannot loosen its own gate.</p>
          </Panel>
        </div>
      </div>
    </>
  );
}
