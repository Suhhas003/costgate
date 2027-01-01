export function startScene(
  canvas: HTMLCanvasElement,
  // labels: source, open gate, sealed gate, destination
  state: { stop: boolean; pct: number; labels: string[]; stopIsGood?: boolean },
): { paint(): void; stop(): void };
