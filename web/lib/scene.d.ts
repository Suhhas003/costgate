export function startScene(
  canvas: HTMLCanvasElement,
  state: { stop: boolean; pct: number },
): { paint(): void; stop(): void };
