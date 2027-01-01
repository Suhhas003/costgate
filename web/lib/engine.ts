import { site } from "./site";

type Reply = { ok: true; result: unknown } | { ok: false; error: string };
const LOAD_ERROR = "The calculator could not load. Check your connection and try again.";

let worker: Worker | null = null;
let next = 0;
const waiting = new Map<number, (r: Reply) => void>();

function stop() {
  worker?.terminate();
  worker = null;
  for (const resolve of waiting.values()) resolve({ ok: false, error: LOAD_ERROR });
  waiting.clear();
}

/** Start downloading the engine. Safe to call more than once. */
export function warm(): Worker {
  if (worker) return worker;
  worker = new Worker(`${process.env.NEXT_PUBLIC_BASE}/worker.js?v=${site.engine_id}`, { type: "module" });
  worker.onmessage = ({ data }) => {
    if (data.failed) return stop();
    if (data.id === undefined) return;
    waiting.get(data.id)?.(JSON.parse(data.reply));
    waiting.delete(data.id);
  };
  worker.onerror = stop;
  return worker;
}

export async function call<T>(op: string, args: object): Promise<T> {
  const id = next++;
  const reply = await new Promise<Reply>((resolve) => {
    waiting.set(id, resolve);
    warm().postMessage({ id, request: JSON.stringify({ op, ...args }) });
  });
  if (!reply.ok) throw new Error(reply.error);
  return reply.result as T;
}
