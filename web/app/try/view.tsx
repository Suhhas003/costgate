"use client";

import { useEffect, useRef, useState } from "react";
import { Breakdown, MonthChart, Notes } from "@/components/report";
import { CopyButton, Panel, Tabs, Top } from "@/components/ui";
import { call, warm } from "@/lib/engine";
import { usd } from "@/lib/format";
import { aws, site } from "@/lib/site";
import type { Report } from "@/lib/types";

const TABS = { "costgate.yaml": "costgate", "Terraform plan": "terraform", "Docker Compose": "compose" } as const;
type Tab = keyof typeof TABS;
const HINTS: Record<Tab, string> = {
  "costgate.yaml": "Paste your costgate.yaml here. Optional if you only want to price infrastructure.",
  "Terraform plan": "Paste the output of:\nterraform plan -out plan.tfplan\nterraform show -json plan.tfplan",
  "Docker Compose": "Paste your docker-compose.yml here.",
};
type Need = { id: string; field: "monthly_data_gb" | "average_lcu"; label: string };
type Out = { report: Report; needs: Need[]; services: string[]; uses_infra: boolean; uses_llm: boolean; requests_per_day: string; yaml: string };
const NO_FILES = { costgate: "", terraform: "", compose: "" };
type Form = { region?: string; requests_per_day?: string; usage: Record<string, Record<string, string>>; compose_mapping: Record<string, string> };
const NO_FORM: Form = { usage: {}, compose_mapping: {} };

export default function TryIt() {
  const [tab, setTab] = useState<Tab>("costgate.yaml");
  const [files, setFiles] = useState(NO_FILES);
  const [form, setForm] = useState<Form>(NO_FORM);
  const [out, setOut] = useState<Out | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [over, setOver] = useState(false);
  const turn = useRef(0);
  useEffect(() => void warm(), []);

  const run = async (f = files, g = form) => {
    const mine = ++turn.current;
    setBusy(true);
    setError("");
    try {
      const usage = Object.fromEntries(
        Object.entries(g.usage)
          .map(([id, v]) => [id, Object.fromEntries(Object.entries(v).filter(([, x]) => x !== ""))] as const)
          .filter(([, v]) => Object.keys(v).length),
      );
      const mapping = Object.fromEntries(Object.entries(g.compose_mapping).filter(([, v]) => v));
      const clean = { region: g.region || undefined, requests_per_day: g.requests_per_day || undefined, usage, compose_mapping: mapping };
      const r = await call<Out>("try", { files: f, form: clean });
      if (mine === turn.current) setOut(r);
    } catch (e) {
      if (mine === turn.current) {
        setError((e as Error).message);
        setOut(null);
      }
    }
    if (mine === turn.current) setBusy(false);
  };
  const example = (name: string) => {
    const f = site.examples[name];
    setFiles(f);
    setForm(NO_FORM);
    run(f, NO_FORM);
  };
  const clear = () => {
    turn.current++;
    setFiles(NO_FILES);
    setForm(NO_FORM);
    setOut(null);
    setError("");
    setBusy(false);
  };
  const open = async (file?: File) => {
    if (!file) return;
    if (file.size > 5_000_000) return setError("That file is larger than 5 MB.");
    const buf = new Uint8Array(await file.arrayBuffer());
    // PowerShell's > writes UTF-16.
    const text = new TextDecoder(buf[0] === 0xff && buf[1] === 0xfe ? "utf-16le" : "utf-8").decode(buf);
    const key = file.name.endsWith(".json") ? "terraform" : /^\s*services:/m.test(text) ? "compose" : "costgate";
    setFiles((f) => ({ ...f, [key]: text }));
    setTab((Object.keys(TABS) as Tab[]).find((t) => TABS[t] === key)!);
  };
  const empty = !Object.values(files).some((f) => f.trim());
  const setUsage = (id: string, field: string, v: string) => setForm((g) => ({ ...g, usage: { ...g.usage, [id]: { ...g.usage[id], [field]: v } } }));
  const number = (label: string, value: string, set: (v: string) => void, hint = "0") => (
    <label className="field" key={label}>
      {label}
      <input type="number" min="0" inputMode="decimal" placeholder={hint} value={value} onChange={(e) => set(e.target.value)} />
    </label>
  );
  return (
    <>
      <Top title="Try it yourself" sub="Your files stay in this browser tab. Nothing is uploaded or saved." />
      <div className="two" style={{ marginTop: 0 }}>
        <Panel
          title="Your files"
          sub="Paste, drop or choose any of the three."
          side={
            <label className="btn cursor-pointer focus-within:outline-2">
              Choose a file
              <input
                type="file"
                className="sr-only"
                accept=".json,.yaml,.yml"
                onChange={(e) => {
                  open(e.target.files?.[0]);
                  e.target.value = "";
                }}
              />
            </label>
          }
        >
          <div className="mt">
            <Tabs label="File" options={Object.keys(TABS)} value={tab} onPick={(v) => setTab(v as Tab)} />
          </div>
          <div
            className={`field mt ${over ? "drop" : ""}`}
            onDragOver={(e) => (e.preventDefault(), setOver(true))}
            onDragLeave={() => setOver(false)}
            onDrop={(e) => {
              e.preventDefault();
              setOver(false);
              open(e.dataTransfer.files[0]);
            }}
          >
            <textarea
              aria-label={tab}
              spellCheck={false}
              placeholder={HINTS[tab]}
              value={files[TABS[tab]]}
              onChange={(e) => setFiles((f) => ({ ...f, [TABS[tab]]: e.target.value }))}
            />
          </div>
          <div className="row mt">
            <button className="btn main" disabled={empty || busy} onClick={() => run()}>
              {busy ? "Calculating…" : "Estimate cost"}
            </button>
            <button className="btn" disabled={empty && !out} onClick={clear}>
              Clear
            </button>
          </div>
          {error && (
            <p className="note bad mt" role="alert">
              {error}
            </p>
          )}
        </Panel>
        <div>
          <Panel title={out ? "Estimated cost" : "No files to hand?"} sub={out ? undefined : "Load one of these to see how it works."}>
            {out ? (
              <>
                <div className="total mt">{usd(out.report.scenarios.steady.usd)}</div>
                <p className="muted">
                  a month for {out.report.project} in {out.report.region}. One retry storm would add {usd(out.report.scenarios.retry_storm.extra_usd)}.
                </p>
              </>
            ) : null}
            <div className="row mt">
              {Object.keys(site.examples).map((n) => (
                <button key={n} className="btn" disabled={busy} onClick={() => example(n)}>
                  {n}
                </button>
              ))}
            </div>
          </Panel>
          {out && (
            <Panel title="Fill in the gaps" sub="Files cannot say how much you will use. Add what you know." className="mt">
              <form
                className="mt grid gap-3"
                onSubmit={(e) => {
                  e.preventDefault();
                  run();
                }}
              >
                <label className="field">
                  Region
                  <select value={form.region ?? out.report.region} onChange={(e) => setForm((g) => ({ ...g, region: e.target.value }))}>
                    {[...new Set([out.report.region, ...aws.map((b) => b.region)])].map((r) => (
                      <option key={r}>{r}</option>
                    ))}
                  </select>
                </label>
                {out.uses_llm && number("Requests per day", form.requests_per_day ?? out.requests_per_day, (v) => setForm((g) => ({ ...g, requests_per_day: v })))}
                {out.uses_infra && number("GB a month out to the internet", form.usage.internet?.monthly_data_gb ?? "", (v) => setUsage("internet", "monthly_data_gb", v), "From your file, or 0")}
                {out.needs.map((n) =>
                  number(`${n.label} (${n.id})`, form.usage[n.id]?.[n.field] ?? "", (v) => setUsage(n.id, n.field, v), "From your file, or 0"),
                )}
                {out.services.map((s) => (
                  <label className="field" key={s}>
                    Server type for {s}
                    <input
                      placeholder="For example t3.medium"
                      value={form.compose_mapping[s] ?? ""}
                      onChange={(e) => setForm((g) => ({ ...g, compose_mapping: { ...g.compose_mapping, [s]: e.target.value.trim() } }))}
                    />
                  </label>
                ))}
                <button className="btn" disabled={busy}>
                  Update estimate
                </button>
              </form>
            </Panel>
          )}
        </div>
      </div>
      {out && (
        <>
          <div className="two">
            <MonthChart report={out.report} subs={["Normal traffic", "A busy launch month", `${Number(out.report.scenarios.retry_storm.hours)} h of retries from day 10`]} />
            <Breakdown after={out.report} perDay={out.uses_llm ? Number(out.requests_per_day) : undefined} />
          </div>
          <div className="two">
            <Panel title="Your costgate.yaml" sub="Save this in your project to use the command line or the pull request gate." side={<CopyButton text={out.yaml} />}>
              <pre tabIndex={0} aria-label="Generated costgate.yaml" className="max-h-96">
                {out.yaml}
              </pre>
            </Panel>
            <Notes report={out.report} />
          </div>
        </>
      )}
    </>
  );
}
