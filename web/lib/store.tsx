"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { call } from "./engine";
import { site } from "./site";
import type { Config, Fix, Inputs, Policy, Result, Scan, Suggestion } from "./types";

export const DEFAULT_POLICY: Policy = { threshold_pct: 15, min_delta_usd: 5, mode: "fail" };
type Saved = { cur: number; heads: Record<string, Inputs>; policy: Policy };
const EMPTY: Saved = { cur: 0, heads: {}, policy: DEFAULT_POLICY };
const KEY = `costgate-${site.engine_id}`;

type Store = {
  cur: number;
  pick: (i: number) => void;
  scan: Scan;
  head: Inputs;
  policy: Policy;
  setPolicy: (p: Partial<Policy>) => void;
  edit: (fn: (c: Config) => void) => void;
  setTerraform: (text: string) => void;
  apply: (s: Suggestion) => Promise<void>;
  applyAll: (f: Fix) => Promise<void>;
  reset: () => void;
  edited: boolean;
  result: Result;
  busy: boolean;
  error: string;
  toast: (text: string) => void;
};
const Ctx = createContext<Store | null>(null);
export const useStore = () => useContext(Ctx)!;

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

export function Provider({ children }: { children: React.ReactNode }) {
  const [saved, setSaved] = useState<Saved>(EMPTY);
  const [live, setLive] = useState<{ key: string; result: Result } | null>(null);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const loaded = useRef(false);

  useEffect(() => {
    try {
      const text = sessionStorage.getItem(KEY);
      if (text) setSaved(JSON.parse(text));
    } catch {
      // Storage can be blocked. Settings then last until the page closes.
    }
    loaded.current = true;
  }, []);
  useEffect(() => {
    if (!loaded.current || saved === EMPTY) return;
    try {
      sessionStorage.setItem(KEY, JSON.stringify(saved));
    } catch {}
  }, [saved]);

  const { cur, heads, policy } = saved;
  const { name, scans } = site.projects[cur];
  const scan = scans[0];
  const head = heads[name] ?? scan.head;
  const edited = !same(head, scan.head) || !same(policy, DEFAULT_POLICY);

  // Traffic is not part of the change, so it applies to both sides.
  const request = useMemo(
    () => ({
      base: { ...scan.base, config: { ...scan.base.config, traffic: head.config.traffic } },
      head: { ...head, config: { ...head.config, policy } },
    }),
    [scan, head, policy],
  );
  const key = useMemo(() => JSON.stringify(request), [request]);

  // One calculation at a time. Newer settings replace any that are still waiting.
  const wanted = useRef("");
  const running = useRef(false);
  useEffect(() => {
    wanted.current = edited ? key : "";
    setError("");
    if (!edited || running.current) return;
    (async () => {
      running.current = true;
      let done = "";
      while (wanted.current && wanted.current !== done) {
        done = wanted.current;
        try {
          const result = await call<Result>("compare", JSON.parse(done));
          setLive({ key: done, result });
          if (wanted.current === done) setError("");
        } catch (e) {
          if (wanted.current === done) setError((e as Error).message);
        }
      }
      running.current = false;
    })();
  }, [key, edited]);

  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const toast = useCallback((text: string) => {
    setNote(text);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setNote(""), 2400);
  }, []);

  const setHead = (next: Inputs) => setSaved((s) => ({ ...s, heads: { ...s.heads, [name]: next } }));
  const fits = live?.result.after.project === scan.after.project;
  const store: Store = {
    cur,
    scan,
    head,
    policy,
    edited,
    error,
    toast,
    pick: (i) => setSaved((s) => ({ ...s, cur: i })),
    setPolicy: (p) => setSaved((s) => ({ ...s, policy: { ...s.policy, ...p } })),
    edit: (fn) => {
      const next = structuredClone(head);
      fn(next.config);
      setHead(next);
    },
    setTerraform: (terraform) => setHead({ ...head, terraform }),
    apply: async (s) => {
      try {
        setHead(await call<Inputs>("apply", { inputs: head, item: s.item, change: s.change }));
        toast(`Applied: ${s.title}`);
      } catch (e) {
        toast((e as Error).message);
      }
    },
    applyAll: async (f) => {
      try {
        let next = head;
        for (const s of f.steps) {
          const change = Object.fromEntries(s.lines.map((l) => [l.key === "aws_instance_type" ? "instance_type" : l.key, l.after]));
          next = await call<Inputs>("apply", { inputs: next, item: s.item, change });
        }
        setHead(next);
        toast(f.passes ? "Applied. The gate opens" : "Applied");
      } catch (e) {
        toast((e as Error).message);
      }
    },
    reset: () => {
      setSaved((s) => {
        const { [name]: _, ...rest } = s.heads;
        return { ...s, heads: rest, policy: DEFAULT_POLICY };
      });
      toast("Back to the change as submitted");
    },
    result: edited && live && fits ? live.result : scan,
    busy: edited && live?.key !== key && !error,
  };
  return (
    <Ctx value={store}>
      {children}
      <div className={note ? "toast show" : "toast"} role="status">
        {note}
      </div>
    </Ctx>
  );
}
