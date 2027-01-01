"use client";

import { usd } from "@/lib/format";
import type { Fix } from "@/lib/types";
import { useStore } from "@/lib/store";
import { CopyButton, Panel } from "./ui";

/** The same lines CostGate puts in its pull request comment. */
export function FixPanel({ fix, className }: { fix: Fix; className?: string }) {
  const { applyAll } = useStore();
  const kinds: Record<string, string> = { "+": "add", "-": "del", "#": "file" };
  return (
    <Panel
      className={className}
      title={fix.passes ? "Quickest way under the limit" : "Closest fix found"}
      sub={
        fix.passes
          ? `Brings the cost to ${usd(fix.usd)} a month, which passes.`
          : `Brings the cost to ${usd(fix.usd)} a month, still ${usd(fix.over_usd)} over the limit.`
      }
      side={
        <div className="row">
          <CopyButton text={fix.diff} />
          <button className="btn main" onClick={() => applyAll(fix)}>
            Apply fix
          </button>
        </div>
      }
    >
      <pre className="diff" tabIndex={0} aria-label="Lines to change">
        {fix.diff.split("\n").map((line, i) => (
          <span key={i} className={`block ${kinds[line[0]]}`}>
            {line}
          </span>
        ))}
      </pre>
      <p className="muted mt">CostGate adds this to the pull request comment too. Make the same change in your app first: these lines only describe it.</p>
    </Panel>
  );
}
