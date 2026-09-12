export function formatBp(bp: number): string {
  if (bp >= 1_000_000) {
    return `${(bp / 1_000_000).toFixed(2)} Mb`;
  }
  if (bp >= 1_000) {
    return `${(bp / 1_000).toFixed(1)} kb`;
  }
  return `${bp.toLocaleString()} bp`;
}

export function formatCoords(start: number, end: number): string {
  const len = Math.abs(end - start + 1);
  return `${start.toLocaleString()} – ${end.toLocaleString()} bp (${formatBp(len)})`;
}

export interface Tick {
  pos: number;
  label: string;
}

export function calculateTicks(start: number, end: number, targetCount: number = 8): Tick[] {
  const span = Math.max(1, end - start);
  const roughStep = span / targetCount;
  
  // Choose nice step magnitude (1kb, 2kb, 5kb, 10kb, 20kb, 50kb, 100kb...)
  const power = Math.pow(10, Math.floor(Math.log10(roughStep)));
  let step = power;
  const ratio = roughStep / power;
  if (ratio >= 5) {
    step = power * 5;
  } else if (ratio >= 2) {
    step = power * 2;
  }

  const firstTick = Math.ceil(start / step) * step;
  const ticks: Tick[] = [];

  for (let p = firstTick; p <= end; p += step) {
    ticks.push({
      pos: p,
      label: formatBp(p),
    });
  }

  return ticks;
}
