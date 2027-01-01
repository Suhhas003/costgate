"use client";

import { num } from "@/lib/format";
import { aws, llm } from "@/lib/site";
import { useStore } from "@/lib/store";
import type { Endpoint } from "@/lib/types";
import { Select, Slider } from "./ui";

const percent = (v: number) => `${v}%`;
const DB_SIZES = ["db.t4g.medium", "db.t4g.large", "db.m6g.large", "db.r6g.large"];

type Key = "avg_input_tokens" | "avg_output_tokens" | "response_cache_hit_ratio" | "prompt_cache_read_ratio";
const SLIDERS: Record<Key, [string, number, number, number]> = {
  avg_input_tokens: ["Input tokens per call", 200, 4000, 50],
  avg_output_tokens: ["Output tokens per call", 50, 2000, 10],
  response_cache_hit_ratio: ["Response cache hits", 0, 90, 1],
  prompt_cache_read_ratio: ["Prompt cache reads", 0, 90, 1],
};

export function EndpointSlider({ k }: { k: Key }) {
  const { head, edit } = useStore();
  const [label, min, max, step] = SLIDERS[k];
  const ratio = k.endsWith("ratio");
  const value = head.config.llm_endpoints![0][k] ?? 0;
  return (
    <Slider
      label={label}
      value={ratio ? Math.round(value * 100) : value}
      min={min}
      max={max}
      step={step}
      show={ratio ? percent : num}
      onChange={(v) => edit((c) => void (c.llm_endpoints![0][k] = ratio ? v / 100 : v))}
    />
  );
}

export function ModelSelect() {
  const { head, edit } = useStore();
  const e = head.config.llm_endpoints![0];
  return (
    <Select
      label="Model"
      value={`${e.provider}/${e.model}`}
      options={llm.models.map((m) => [`${m.provider}/${m.model}`, m.model])}
      onChange={(v) =>
        edit((c) => {
          const [provider, model] = v.split("/");
          Object.assign(c.llm_endpoints![0] as Endpoint, { provider, model });
        })
      }
    />
  );
}

export function DatabaseSelect() {
  const { head, setTerraform } = useStore();
  if (!head.terraform) return null;
  const plan = JSON.parse(head.terraform);
  const db = plan.planned_values.root_module.resources.find((r: { type: string }) => r.type === "aws_db_instance");
  if (!db) return null;
  const prices = aws.find((b) => b.region === head.config.region)?.prices ?? {};
  const sizes = DB_SIZES.filter((s) => prices[`rds:${db.values.engine}:${s}:single`]);
  return (
    <Select
      label="Database size"
      value={db.values.instance_class}
      options={sizes.map((s) => [s, s])}
      onChange={(v) => {
        db.values.instance_class = v;
        setTerraform(JSON.stringify(plan));
      }}
    />
  );
}
