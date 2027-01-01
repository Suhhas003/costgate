"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Hero } from "@/components/hero";
import { Breakdown, Changes, MonthChart, Notes } from "@/components/report";
import { CommentButton, Top } from "@/components/ui";
import { ago, day } from "@/lib/format";
import { DATA, REPO, site } from "@/lib/site";
import type { Change, Report } from "@/lib/types";

type Shown = { title: string; project: string; number: number | null; when: string; change: Change; before: Report | null; after: Report; comment?: string; real: boolean };

// Only ever load records from the costgate-data branch.
const SAFE = /^scans\/[a-z0-9-]+\/[A-Za-z0-9-]+\.json$/;

export default function ReportPage() {
  const params = useSearchParams();
  const id = params.get("id");
  const path = params.get("path");
  const [live, setLive] = useState<Shown | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!path || !SAFE.test(path)) return;
    fetch(DATA + path)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error())))
      .then((d) =>
        setLive({ title: d.title, project: d.project, number: d.pr_number, when: day(d.created_at), change: d.change, before: null, after: d.report, real: true }),
      )
      .catch(() => setFailed(true));
  }, [path]);

  const sample = site.projects.flatMap((p) => p.scans).find((s) => s.id === id);
  const shown: Shown | null = sample ? { ...sample, project: sample.after.project, when: ago(sample.days_ago), real: false } : live;
  if (!shown) {
    const loading = path && SAFE.test(path) && !failed;
    return (
      <>
        <Top title="Scan report" sub={loading ? "Loading the report…" : "This report could not be found."} />
        <Link href="/scans">Back to scan history</Link>
      </>
    );
  }
  return (
    <>
      <Top title={shown.title} sub={`${shown.project}${shown.number ? ` #${shown.number}` : ""}, ${shown.when}`}>
        <Link href="/scans">All scans</Link>
        {shown.real && shown.number && <a href={`${REPO}/pull/${shown.number}`}>Open on GitHub</a>}
        {shown.comment && <CommentButton text={shown.comment} />}
      </Top>
      <Hero small change={shown.change} title={shown.title} words={["Blocked", "Passed"]} note="with this change" />
      <div className="two">
        <MonthChart report={shown.after} />
        <Breakdown before={shown.before} after={shown.after} />
      </div>
      <div className="two">
        <Changes change={shown.change} />
        <Notes report={shown.after} />
      </div>
    </>
  );
}
