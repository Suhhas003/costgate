import { useEffect, useRef, useState } from "react";
import { call } from "./engine";

/** Run an engine calculation as settings change, keeping the last good result on screen meanwhile. */
export function useCalc<T>(op: string, args: object, first: { key: string; result: T }) {
  const key = JSON.stringify(args);
  const [state, setState] = useState({ key: first.key, result: first.result, error: "" });
  const latest = useRef(key);
  latest.current = key;
  const start = first.key === key;
  useEffect(() => {
    if (start) return;
    const wait = setTimeout(() => {
      call<T>(op, JSON.parse(key)).then(
        (result) => latest.current === key && setState({ key, result, error: "" }),
        (e: Error) => latest.current === key && setState((s) => ({ ...s, key, error: e.message })),
      );
    }, 40);
    return () => clearTimeout(wait);
  }, [op, key, start]);
  if (start) return { result: first.result, busy: false, error: "" };
  return { result: state.result, busy: state.key !== key, error: state.key === key ? state.error : "" };
}
