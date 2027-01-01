export type Endpoint = {
  name: string;
  provider: string;
  model: string;
  avg_input_tokens: number;
  avg_output_tokens: number;
  calls_per_request?: number;
  response_cache_hit_ratio?: number;
  prompt_cache_read_ratio?: number;
  prompt_cache_write_ratio?: number;
};
export type Policy = { threshold_pct: number; min_delta_usd: number; mode: "fail" | "warn" };
export type Config = {
  version: number;
  project: string;
  region?: string;
  policy?: Partial<Policy>;
  traffic?: { requests_per_day: number };
  llm_endpoints?: Endpoint[];
  scenarios?: Record<string, Record<string, number>>;
  [key: string]: unknown;
};
export type Inputs = { config: Config; terraform: string | null; compose: string | null };
export type Item = {
  id: string;
  kind: "llm" | "infra";
  detail: string;
  steady_usd: string;
  parts: { label: string; usd: string }[];
};
export type Scenario = "steady" | "launch_spike" | "retry_storm";
export type Suggestion = {
  item: string;
  title: string;
  why: string;
  savings_usd: string;
  change: Record<string, string>;
};
export type Report = {
  project: string;
  region: string;
  price_version: string;
  scenarios: {
    steady: { usd: string };
    launch_spike: { usd: string };
    retry_storm: { usd: string; extra_usd: string; hours: string; usd_per_hour: string; normal_usd_per_hour: string };
  };
  daily: Record<Scenario, string[]>;
  items: Item[];
  top_item: string | null;
  suggestions: Suggestion[];
  unpriced: { name: string; reason: string }[];
  assumptions: string[];
  warnings: string[];
};
export type Change = {
  base_usd: string | null;
  head_usd: string;
  delta_usd: string;
  delta_pct: string | null;
  limit_usd: string;
  over_usd: string;
  threshold_pct: string;
  min_delta_usd: string;
  gate: "passed" | "failed" | "warned";
  changes: {
    id: string;
    status: string;
    before: string | null;
    after: string | null;
    fields?: { name: string; before: string; after: string }[]; // missing in the oldest records
    delta_usd: string;
  }[];
};
export type Fix = {
  steps: { item: string; title: string; why: string; file: string; lines: { key: string; before: unknown; after: unknown }[] }[];
  usd: string;
  over_usd: string;
  passes: boolean;
  diff: string;
};
export type Result = { before: Report | null; after: Report; change: Change; yaml: string; comment: string; fix: Fix | null };
export type AgentSettings = {
  provider: string;
  model: string;
  start_tokens: number;
  tool_tokens: number;
  output_tokens: number;
  prompt_cache_read_ratio: number;
  steps: number;
  runs_per_day: number;
  stuck_ratio: number;
  stuck_minutes: number;
  steps_per_minute: number;
  max_steps: number | null;
  max_run_usd: number | null;
};
export type AgentResult = {
  normal_run_usd: string;
  stuck_run_usd: string;
  limited_run_usd: string;
  stuck_steps: number;
  limited_steps: number;
  limited_by: "steps" | "budget" | null;
  cuts_normal_runs: boolean;
  stuck_runs_per_month: string;
  all_normal_month_usd: string;
  endless_month_usd: string;
  limited_month_usd: string;
  saved_month_usd: string;
  curve: { step: number; endless: string; limited: string }[];
  notes: string[];
};
export type Business = {
  users: number;
  requests_per_user: number;
  price_usd: number;
  paying_ratio: number;
  fee_ratio: number;
  other_usd: number;
};
export type Profit = {
  requests_per_day: string;
  cost_usd: string;
  fixed_usd: string;
  llm_usd: string;
  revenue_usd: string;
  profit_usd: string;
  profit_year_usd: string;
  cost_per_user_usd: string;
  llm_per_user_usd: string;
  revenue_per_user_usd: string;
  margin_pct: string | null;
  break_even_users: number | null;
  break_even_price_usd: string | null;
  most_requests_per_user: string | null;
  curve: { users: number; cost: string; revenue: string }[];
  unpriced: { name: string; reason: string }[];
};
export type Scan = Result & { id: string; title: string; number: number; days_ago: number; base: Inputs; head: Inputs };
export type ModelRow = { provider: string; model: string; usd: number | null; shutdown: string };
export type LlmPrice = {
  provider: string;
  model: string;
  input: string;
  cached_input?: string | null;
  cache_write?: string | null;
  output: string;
  max_input_tokens?: number | null;
  shutdown_date?: string | null;
  replacement?: string | null;
  source_url: string;
};
export type Project = { name: string; scans: Scan[]; models: ModelRow[]; business: Business; profit: Profit };
export type LiveRow = {
  path: string;
  project: string;
  title: string;
  git_sha: string;
  pr_number: number | null;
  created_at: string;
  steady_usd: string;
  delta_usd: string;
  delta_pct: string | null;
  gate_result: Change["gate"];
};
