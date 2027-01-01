"use client";

import Link from "next/link";
import { DatabaseSelect, EndpointSlider, ModelSelect } from "@/components/controls";
import { Hero } from "@/components/hero";
import { Breakdown, MonthChart } from "@/components/report";
import { CommentButton, GateTag, Panel, ProjectPicker, Status } from "@/components/ui";
import { ago, pct, usd } from "@/lib/format";
import { REPO, site } from "@/lib/site";
import { useStore } from "@/lib/store";

export default function Dashboard() {
  const { cur, scan, head, result, reset, edited, apply } = useStore();
  return (
    <>
      <div className="top">
        <ProjectPicker />
        <div className="row">
          <button className="btn" onClick={reset} disabled={!edited}>
            Reset
          </button>
          <CommentButton text={result.comment} />
        </div>
      </div>
      <Hero change={result.change} title={scan.title} words={["Merge blocked", "Clear to merge"]} note={edited ? "with your settings" : "with this change"}>
        <div className="deck">
          <EndpointSlider k="response_cache_hit_ratio" />
          <EndpointSlider k="prompt_cache_read_ratio" />
          <EndpointSlider k="avg_input_tokens" />
          <ModelSelect />
          <DatabaseSelect />
        </div>
      </Hero>
      <Status />
      <div className="two">
        <MonthChart report={result.after} />
        <Breakdown before={result.before} after={result.after} perDay={head.config.traffic?.requests_per_day} />
      </div>
      <div className="two">
        <Panel title="Ways to save" sub="Apply one and watch the gate react." side={<Link href="/savings">See all</Link>}>
          {result.after.suggestions.slice(0, 3).map((s) => (
            <div className="fix" key={s.item + s.title}>
              <div>
                <b>{s.title}</b>
                <span className="muted">{s.item}</span>
              </div>
              <span className="num">{usd(s.savings_usd)}/mo</span>
              <button className="btn" onClick={() => apply(s)} aria-label={`Apply: ${s.title}`}>
                Apply
              </button>
            </div>
          ))}
          {!result.after.suggestions.length && <p className="muted mt">Nothing left worth changing at these settings.</p>}
        </Panel>
        <Panel title="Recent scans" side={<Link href="/scans">See all</Link>}>
          {site.projects[cur].scans.slice(0, 3).map((s) => (
            <div className="li" key={s.id}>
              <div>
                <Link href={`/scans/report?id=${s.id}`}>{s.title}</Link>
                <div className="muted">
                  {ago(s.days_ago)}, {pct(s.change.delta_pct)}
                </div>
              </div>
              <span className="ml-auto">
                <GateTag gate={s.change.gate} />
              </span>
            </div>
          ))}
          <p className="muted mt">
            These are samples. <a href={`${REPO}/pull/1`}>See a real pull request CostGate blocked</a>.
          </p>
        </Panel>
      </div>
    </>
  );
}
