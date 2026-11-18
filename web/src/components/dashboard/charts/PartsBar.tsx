import React from 'react';
import { formatCount, partsWords } from '../../../utils/chartGeometry';

/** The parts of one bar, by key: a count each. A part of 0 has no segment. */
export type Parts = Readonly<Record<string, number>>;

/** The total of the parts a bar holds. */
export const sumParts = (parts: Parts): number => Object.values(parts).reduce((sum, n) => sum + (n > 0 ? n : 0), 0);

/**
 * One horizontal bar split into parts, on the scale of `top` (the largest total of the chart, so every bar of one chart shares one scale). The parts are drawn in the order of `tones`; a
 * part that `tones` does not name is not drawn, and a count of 0 has no segment. The bar is one image with its numbers as its name, and each segment has its own outline and tooltip.
 */
export const PartsBar: React.FC<{ parts: Parts; tones: Readonly<Record<string, string>>; words: Readonly<Record<string, string>>; top: number; heightClass?: string }> = ({
  parts,
  tones,
  words,
  top,
  heightClass = 'h-3.5',
}) => {
  const present = Object.keys(tones).filter((k) => (parts[k] ?? 0) > 0);
  const said = partsWords(present.map((k) => ({ label: words[k] ?? k, count: parts[k] })));
  return (
    <span role="img" aria-label={said} className={`flex gap-0.5 ${heightClass}`}>
      {present.map((k) => (
        <i
          key={k}
          className="dv-edge block min-w-[3px] rounded-sm"
          style={{ width: `${(parts[k] / top) * 100}%`, background: tones[k] }}
          title={`${words[k] ?? k}: ${formatCount(parts[k])}`}
        />
      ))}
    </span>
  );
};
