"use client";

import { useEffect } from "react";
import { DatabaseSelect, EndpointSlider, ModelSelect } from "@/components/controls";
import { Hero } from "@/components/hero";
import { Breakdown, MonthChart } from "@/components/report";
import { ProjectPicker, Slider, Status, Top } from "@/components/ui";
import { warm } from "@/lib/engine";
import { num } from "@/lib/format";
import { useStore } from "@/lib/store";

const times = (v: number) => `${v}x`;
const DEFAULTS = { peak_multiplier: 10, peak_days: 3, retry_multiplier: 3.5, duration_hours: 24 };
type Knob = keyof typeof DEFAULTS;

export default function Simulator() {
  const { scan, head, result, edit, reset, edited } = useStore();
  useEffect(() => void warm(), []);
  const rpd = head.config.traffic?.requests_per_day ?? 0;

  const group = (k: Knob) => (k.startsWith("peak") ? "launch_spike" : "retry_storm");
  const read = (k: Knob) => head.config.scenarios?.[group(k)]?.[k] ?? DEFAULTS[k];
  const knob = (k: Knob, label: string, min: number, max: number, step: number, show: (v: number) => string) => (
    <Slider
      label={label}
      value={read(k)}
      min={min}
      max={max}
      step={step}
      show={show}
      onChange={(v) =>
        edit((c) => {
          c.scenarios = { ...c.scenarios, [group(k)]: { ...c.scenarios?.[group(k)], [k]: v } };
        })
      }
    />
  );
  const days = read("peak_days");
  return (
    <>
      <Top title="Simulator" sub="Change anything and see what the month would cost.">
        <ProjectPicker />
        <button className="btn" onClick={reset} disabled={!edited}>
          Reset
        </button>
      </Top>
      <div className="sim">
        <section className="panel side" aria-label="Settings">
          <h2>
            <i style={{ background: "var(--cyan)" }} />
            Your app
          </h2>
          <Slider
            label="Requests per day"
            value={rpd}
            min={500}
            max={100000}
            step={500}
            show={num}
            onChange={(v) => edit((c) => void (c.traffic = { requests_per_day: v }))}
          />
          <EndpointSlider k="avg_input_tokens" />
          <EndpointSlider k="avg_output_tokens" />
          <EndpointSlider k="response_cache_hit_ratio" />
          <EndpointSlider k="prompt_cache_read_ratio" />
          <ModelSelect />
          <DatabaseSelect />
          <h2>
            <i style={{ background: "var(--pink)" }} />
            Launch spike
          </h2>
          {knob("peak_multiplier", "Peak traffic", 2, 30, 1, times)}
          {knob("peak_days", "Peak lasts", 1, 14, 1, (v) => `${v} ${v === 1 ? "day" : "days"}`)}
          <h2>
            <i style={{ background: "var(--amber)" }} />
            Retry storm
          </h2>
          {knob("retry_multiplier", "Attempts per call", 1.5, 10, 0.5, times)}
          {knob("duration_hours", "Storm lasts", 1, 72, 1, (v) => `${v} h`)}
        </section>
        <div className="out min-w-0">
          <Hero small change={result.change} title={scan.title} words={["Would be blocked", "Would pass"]} note="here" />
          <Status />
          <div className="two">
            <MonthChart
              report={result.after}
              subs={[
                "Normal traffic",
                `${read("peak_multiplier")}x for ${days} ${days === 1 ? "day" : "days"}, then 2.5x`,
                `${read("duration_hours")} h of retries from day 10`,
              ]}
            />
            <Breakdown before={result.before} after={result.after} perDay={rpd} />
          </div>
        </div>
      </div>
    </>
  );
}
