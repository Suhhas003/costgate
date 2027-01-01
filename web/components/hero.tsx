"use client";

import { useEffect, useRef } from "react";
import { pct, usd } from "@/lib/format";
import { startScene } from "@/lib/scene";
import type { Change } from "@/lib/types";

/** The count-up keeps the real number in the page for screen readers. */
function Counter({ value }: { value: number }) {
  const ref = useRef<HTMLSpanElement>(null);
  const shown = useRef(value);
  useEffect(() => {
    const from = shown.current;
    const start = performance.now();
    let raf = 0;
    const step = (t: number) => {
      const q = Math.max(0, Math.min(1, (t - start) / 300));
      shown.current = from + (value - from) * (1 - (1 - q) ** 3);
      if (ref.current) ref.current.textContent = usd(shown.current);
      if (q < 1) raf = requestAnimationFrame(step);
    };
    if (document.hidden || matchMedia("(prefers-reduced-motion:reduce)").matches) {
      shown.current = value;
      if (ref.current) ref.current.textContent = usd(value);
    } else raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [value]);
  return <span className="num" ref={ref} suppressHydrationWarning>{usd(shown.current)}</span>;
}

const LABELS = ["This change", "Gate open", "Gate sealed", "Production"];

/** The 3D gate with a headline beside it. */
export function Stage(props: {
  tone: Change["gate"];
  stop: boolean;
  stopIsGood?: boolean;
  /** Percent change, which sets the size of the sphere. */
  size: number;
  labels?: string[];
  state: string;
  headline: string;
  text: string;
  value: number;
  aside: string;
  small?: boolean;
  children?: React.ReactNode;
}) {
  const { stop, size, stopIsGood, labels = LABELS } = props;
  const canvas = useRef<HTMLCanvasElement>(null);
  const state = useRef({ stop, pct: 0, labels, stopIsGood });
  const scene = useRef<ReturnType<typeof startScene>>(undefined);

  useEffect(() => {
    scene.current = startScene(canvas.current!, state.current);
    return () => scene.current?.stop();
  }, []);
  useEffect(() => {
    state.current.stop = stop;
    state.current.pct = size;
    scene.current?.paint();
  }, [stop, size]);

  const Title = props.small ? "h2" : "h1";
  return (
    <section className={props.small ? "hero small" : "hero"} data-gate={props.tone}>
      <div className="stage">
        <canvas ref={canvas} role="img" aria-label={`Requests streaming toward a gate. ${labels[stop ? 2 : 1]}.`} />
        <div className="copy">
          <div className="state">{props.state}</div>
          <Title className="headline">{props.headline}</Title>
          <p aria-live="polite" aria-atomic="true">
            {props.text}
          </p>
          <div className="big">
            <Counter value={props.value} />
            <span className={/\d/.test(props.aside) ? "num" : ""}>{props.aside}</span>
          </div>
        </div>
      </div>
      {props.children}
    </section>
  );
}

export function Hero(props: { change: Change; title: string; words: [string, string]; note: string; small?: boolean; children?: React.ReactNode }) {
  const { change } = props;
  const stop = change.gate !== "passed";
  const d = Number(change.delta_usd);
  const headline = stop
    ? `${usd(change.over_usd)} over the limit`
    : d <= -0.005
      ? `Saves ${usd(-d)} a month`
      : d < 0.005
        ? "No change in cost"
        : "Inside the limit";
  return (
    <Stage
      small={props.small}
      tone={change.gate}
      stop={stop}
      size={Number(change.delta_pct ?? 0)}
      state={stop ? (change.gate === "warned" ? "Over the limit, warning only" : props.words[0]) : props.words[1]}
      headline={headline}
      text={`${props.title}: ${usd(change.base_usd ?? 0)} a month on main, ${usd(change.head_usd)} ${props.note}.`}
      value={Number(change.head_usd)}
      aside={pct(change.delta_pct)}
    >
      {props.children}
    </Stage>
  );
}
