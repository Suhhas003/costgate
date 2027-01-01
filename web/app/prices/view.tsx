"use client";

import { useState } from "react";
import { Panel, Tabs, Top } from "@/components/ui";
import { day, num, usd } from "@/lib/format";
import { REPO, aws, llm } from "@/lib/site";

const UNITS: Record<string, string> = { ec2: "hour", rds: "hour", ebs: "GB-month", "rds-storage": "GB-month", egress: "GB", nat: "", alb: "", nlb: "" };
const NAMES: Record<string, string> = {
  ec2: "EC2 server",
  rds: "RDS database",
  ebs: "EBS disk",
  "rds-storage": "RDS storage",
  egress: "Internet traffic out",
  nat: "NAT gateway",
  alb: "Application load balancer",
  nlb: "Network load balancer",
};
const unitOf = (key: string) => UNITS[key.split(":")[0]] || key.split(":")[1];
const rate = (v: string | null | undefined) => (v ? `$${Number(v).toFixed(3)}` : "–");
const LIMIT = 40;

export default function Prices() {
  const [region, setRegion] = useState(aws[0].region);
  const [query, setQuery] = useState("");
  const book = aws.find((b) => b.region === region)!;
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const found = Object.entries(book.prices).filter(([k]) => {
    const text = `${k} ${NAMES[k.split(":")[0]] ?? ""}`.toLowerCase();
    return words.every((w) => text.includes(w));
  });
  return (
    <>
      <Top title="Price book" sub={`Official list prices, checked ${day(llm.checked_date)}. They live in the repository, so every change is reviewed.`} />
      <Panel title="LLM models" sub="Standard rates per 1 million tokens. Each name links to the provider's page.">
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Model</th>
                <th className="r">Input</th>
                <th className="r">Cached input</th>
                <th className="r">Output</th>
                <th style={{ paddingLeft: 28 }}>Status</th>
              </tr>
            </thead>
            <tbody>
              {llm.models.map((m) => (
                <tr key={m.provider + m.model}>
                  <td>
                    <a href={m.source_url}>{m.model}</a> <span className="muted">{m.provider}</span>
                  </td>
                  <td className="r num">{rate(m.input)}</td>
                  <td className="r num">{rate(m.cached_input)}</td>
                  <td className="r num">{rate(m.output)}</td>
                  <td style={{ paddingLeft: 28 }} className={m.shutdown_date ? "warn" : "muted"}>
                    {m.shutdown_date
                      ? `Shuts down ${day(m.shutdown_date)}${m.replacement ? `, use ${m.replacement}` : ""}`
                      : m.max_input_tokens
                        ? `Priced up to ${num(m.max_input_tokens)} tokens`
                        : "Current"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
      <Panel
        className="mt"
        title="AWS"
        sub="On-demand rates from AWS's public price files."
        side={<Tabs label="Region" options={aws.map((b) => b.region)} value={region} onPick={setRegion} />}
      >
        <input className="search mt" type="search" placeholder="Search, for example t3.medium or postgres" aria-label="Search AWS prices" value={query} onChange={(e) => setQuery(e.target.value)} />
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Item</th>
                <th className="hm">Type</th>
                <th className="r">Price</th>
                <th className="r">Running all month</th>
              </tr>
            </thead>
            <tbody>
              {found.slice(0, LIMIT).map(([k, v]) => (
                <tr key={k}>
                  <td className="num">{k.split(":").slice(1).join(" ")}</td>
                  <td className="hm muted">{NAMES[k.split(":")[0]]}</td>
                  <td className="r num">
                    ${v} <span className="muted">/ {unitOf(k)}</span>
                  </td>
                  <td className="r num">{unitOf(k) === "hour" ? usd(Number(v) * 730) : ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="muted mt" role="status">
          {found.length > LIMIT ? `Showing ${LIMIT} of ${num(found.length)}. Search to narrow it down.` : found.length ? `${found.length} prices.` : "No prices match that search."}{" "}
          <a href={`${REPO}/tree/main/costgate/prices`}>See the files</a>
        </p>
      </Panel>
    </>
  );
}
