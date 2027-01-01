"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { day } from "@/lib/format";
import { REPO, llm } from "@/lib/site";
import { Logo } from "./ui";

const PAGES = [
  ["/", "Dashboard"],
  ["/simulator", "Simulator"],
  ["/agents", "Runaway agent"],
  ["/users", "Cost per user"],
  ["/savings", "Ways to save"],
  ["/scans", "Scan history"],
  ["/policy", "Policy"],
  ["/prices", "Price book"],
  ["/try", "Try it yourself"],
];

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname().replace(/\/$/, "") || "/";
  return (
    <div className="app">
      <a className="skip" href="#main">
        Skip to content
      </a>
      <aside>
        <Link href="/" className="brand" aria-label="CostGate dashboard">
          <Logo />
          <span>
            Cost<em>Gate</em>
          </span>
        </Link>
        <nav aria-label="Pages">
          {PAGES.map(([href, label]) => {
            const on = href === "/" ? path === "/" : path.startsWith(href);
            return (
              <Link key={href} href={href} className={on ? "on" : ""} aria-current={on ? "page" : undefined}>
                {label}
              </Link>
            );
          })}
        </nav>
        <div className="foot">
          Sample projects, real prices. Checked {day(llm.checked_date)}. An estimate, not a bill.
          <a href={REPO}>Source on GitHub</a>
        </div>
      </aside>
      <main id="main">{children}</main>
    </div>
  );
}
