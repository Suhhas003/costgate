import raw from "@/public/data/site.json";
import type { AgentResult, AgentSettings, LlmPrice, Project } from "./types";

type AwsBook = { kind: "aws"; region: string; checked_date: string; sources: string[]; prices: Record<string, string> };
type LlmBook = { kind: "llm"; checked_date: string; models: LlmPrice[] };
type Site = {
  projects: Project[];
  examples: Record<string, { costgate: string; terraform: string; compose: string }>;
  prices: Record<string, AwsBook | LlmBook>;
  price_version: string;
  agent: { settings: AgentSettings; result: AgentResult };
  engine_id: string;
};

// Built by jobs/build_site_data.py with the same engine the browser runs.
export const site = raw as unknown as Site;
const books = Object.values(site.prices);
export const llm = books.find((b) => b.kind === "llm") as LlmBook;
export const aws = books.filter((b) => b.kind === "aws") as AwsBook[];
export const REPO = "https://github.com/Suhhas003/costgate";
export const DATA = "https://raw.githubusercontent.com/Suhhas003/costgate/costgate-data/";
