import React from 'react';
import { formatCount, partsWords } from '../../../utils/chartGeometry';
import { ChartKeys } from './ChartKeys';

export interface WholePart {
  readonly key: string;
  readonly label: string;
  readonly count: number;
  readonly tone: string;
}

/**
 * ONE whole split into parts: a single bar and, under it, each part with its number. For a summary that says how a set divides (the candidate genes by role, by copies of their marker), where
 * a list of the members would be a table of records and the dashboard keeps a chart. A part of 0 is not a part.
 */
export const WholeBar: React.FC<{ name: string; parts: readonly WholePart[] }> = ({ name, parts }) => {
  const shown = parts.filter((part) => part.count > 0);
  if (shown.length === 0) return null;
  return (
    <div>
      <div role="img" aria-label={`${name}: ${partsWords(shown)}`} className="mt-0.5 flex h-3.5 gap-0.5">
        {shown.map((part) => (
          <i key={part.key} className="dv-edge block min-w-[3px] rounded-sm" style={{ flex: `${part.count} 0 0`, background: part.tone }} title={`${part.label}: ${formatCount(part.count)}`} />
        ))}
      </div>
      <ChartKeys keys={shown.map((part) => ({ label: part.label, tone: part.tone, count: part.count }))} label={`Key: ${name}`} className="!mt-1" />
    </div>
  );
};
