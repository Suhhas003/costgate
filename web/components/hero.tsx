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

export function Hero(props: { change: Change; title: string; words: [string, string]; note: string; small?: boolean; children?: React.ReactNode }) {
  const { change } = props;
  const stop = change.gate !== "passed";
  const d = Number(change.delta_usd);
  const canvas = useRef<HTMLCanvasElement>(null);
  const state = useRef({ stop, pct: 0 });
  const scene = useRef<ReturnType<typeof startScene>>(undefined);

  useEffect(() => {
    scene.current = startScene(canvas.current!, state.current);
    return () => scene.current?.stop();
  }, []);
  useEffect(() => {
    state.current.stop = stop;
    state.current.pct = Number(change.delta_pct ?? 0);
    scene.current?.paint();
  }, [stop, change.delta_pct]);

  const headline = stop
    ? `${usd(change.over_usd)} over the limit`
    : d <= -0.005
      ? `Saves ${usd(-d)} a month`
      : d < 0.005
        ? "No change in cost"
        : "Inside the limit";
  const Title = props.small ? "h2" : "h1";
  return (
    <section className={props.small ? "hero small" : "hero"} data-gate={change.gate}>
      <div className="stage">
        <canvas ref={canvas} role="img" aria-label={`Requests streaming toward a gate, which is ${stop ? "sealed" : "open"}.`} />
        <div className="copy">
          <div className="state">{stop ? (change.gate === "warned" ? "Over the limit, warning only" : props.words[0]) : props.words[1]}</div>
          <Title className="headline">{headline}</Title>
          <p aria-live="polite" aria-atomic="true">
            {props.title}: {usd(change.base_usd ?? 0)} a month on main, {usd(change.head_usd)} {props.note}.
          </p>
          <div className="big">
            <Counter value={Number(change.head_usd)} />
            <span className="num">{pct(change.delta_pct)}</span>
          </div>
        </div>
      </div>
      {props.children}
    </section>
  );
}
