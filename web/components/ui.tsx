"use client";

import { useEffect, useId, useRef, useState } from "react";
import { useStore } from "@/lib/store";
import { site } from "@/lib/site";
import type { Change } from "@/lib/types";

export function Logo() {
  return (
    <svg viewBox="0 0 436 452" fill="#fff" aria-hidden="true">
      <path d="M87 56A181.2 181.2 0 0 1 349 56L296 90A119.4 119.4 0 0 0 140 90Z" />
      <path d="M0 96A27 27 0 0 1 41 73L60 86V434L42 446A27 27 0 0 1 0 425Z" />
      <path d="M436 96A27 27 0 0 0 395 73L376 86V434L394 446A27 27 0 0 0 436 425Z" />
      <path d="M101 111L161 150V370L101 409Z" />
      <path d="M335 111L275 150V370L335 409Z" />
    </svg>
  );
}

export function Top({ title, sub, children }: { title: string; sub: string; children?: React.ReactNode }) {
  return (
    <div className="top">
      <div>
        <h1 className="pt">{title}</h1>
        <p className="sub">{sub}</p>
      </div>
      <div className="row items-center">{children}</div>
    </div>
  );
}

export function Panel(props: { title?: string; sub?: string; side?: React.ReactNode; className?: string; children?: React.ReactNode }) {
  return (
    <section className={`panel ${props.className ?? ""}`}>
      {props.title && (
        <div className="head">
          <div>
            <h2>{props.title}</h2>
            {props.sub && <div className="muted">{props.sub}</div>}
          </div>
          {props.side}
        </div>
      )}
      {props.children}
    </section>
  );
}

export function Tabs(props: { label: string; options: string[]; value: string; onPick: (v: string) => void }) {
  return (
    <div className="proj" role="group" aria-label={props.label}>
      {props.options.map((o) => (
        <button key={o} aria-pressed={o === props.value} onClick={() => props.onPick(o)}>
          {o}
        </button>
      ))}
    </div>
  );
}

export function ProjectPicker() {
  const { cur, pick, result } = useStore();
  return (
    <div className="proj" role="group" aria-label="Sample project">
      {site.projects.map((p, i) => {
        const gate = i === cur ? result.change.gate : p.scans[0].change.gate;
        return (
          <button key={p.name} aria-pressed={i === cur} onClick={() => pick(i)}>
            <i style={{ background: gate === "passed" ? "var(--lime)" : gate === "failed" ? "var(--red)" : "var(--amber)" }} />
            {p.name}
          </button>
        );
      })}
    </div>
  );
}

export function Status() {
  const { busy, error, edited } = useStore();
  return <Working busy={edited && busy} error={edited ? error : ""} />;
}

export function Working({ busy, error }: { busy: boolean; error: string }) {
  return (
    <div role="status">
      {error && <p className="note bad mt">{error}</p>}
      {busy && <p className="working">Calculating… the first change takes a few seconds while the engine loads.</p>}
    </div>
  );
}

export function Slider(props: {
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  show: (v: number) => string;
  onChange: (v: number) => void;
}) {
  const id = useId();
  return (
    <div className="ctl">
      <div>
        <label htmlFor={id}>{props.label}</label>
        <output htmlFor={id}>{props.show(props.value)}</output>
      </div>
      <input
        id={id}
        type="range"
        min={Math.min(props.min, props.value)}
        max={Math.max(props.max, props.value)}
        step={props.step}
        value={props.value}
        aria-valuetext={props.show(props.value)}
        onChange={(e) => props.onChange(Number(e.target.value))}
      />
    </div>
  );
}

export function Select(props: { label: string; value: string; options: [string, string][]; onChange: (v: string) => void }) {
  const id = useId();
  return (
    <div className="ctl">
      <div>
        <label htmlFor={id}>{props.label}</label>
      </div>
      <select id={id} value={props.value} onChange={(e) => props.onChange(e.target.value)}>
        {props.options.map(([value, text]) => (
          <option key={value} value={value}>
            {text}
          </option>
        ))}
      </select>
    </div>
  );
}

export function GateTag({ gate }: { gate: Change["gate"] }) {
  return <span className={`tag ${gate === "passed" ? "yes" : "no"}`}>{{ passed: "Passed", failed: "Blocked", warned: "Warning" }[gate]}</span>;
}

export function CopyButton({ text, label = "Copy" }: { text: string; label?: string }) {
  const { toast } = useStore();
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      toast("Copied");
    } catch {
      toast("Your browser blocked copying. Select the text instead.");
    }
  };
  return (
    <button className="btn" onClick={copy}>
      {label}
    </button>
  );
}

export function CommentButton({ text, title = "Pull request comment" }: { text: string; title?: string }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (open) ref.current?.showModal();
  }, [open]);
  return (
    <>
      <button className="btn main" onClick={() => setOpen(true)}>
        View PR comment
      </button>
      {open && (
        <dialog
          ref={ref}
          className="m-auto"
          aria-label={title}
          onClose={() => setOpen(false)}
          onClick={(e) => e.target === ref.current && ref.current?.close()}
        >
          <div className="head">
            <h2>{title}</h2>
            <div className="row">
              <CopyButton text={text} />
              <button className="btn" onClick={() => ref.current?.close()}>
                Close
              </button>
            </div>
          </div>
          <pre tabIndex={0}>{text.replace("<!-- costgate -->\n", "")}</pre>
        </dialog>
      )}
    </>
  );
}
