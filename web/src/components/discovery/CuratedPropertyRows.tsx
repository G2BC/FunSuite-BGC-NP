import React from 'react';
import { ArrowUpRight } from 'lucide-react';
import type { ConsolidatedBGC } from '../../types/bgc';
import { hasAnyProperty, type CompoundPropertiesRow } from '../../utils/curatedProfile';
import { NO_REASON_RECORDED, bioactivityToolState } from '../../utils/toolStates';
import { topBioactivityScore } from '../../utils/bioactivityScores';
import { BgcAnnotateCell } from '../annotation/BgcAnnotateCell';
import { ToolStateCell } from '../common/ToolStateNote';

/** The QED value as the page has always shown it: a green chip from 0.50 (the funnel's drug-like threshold), a grey one under it. */
export const QedChip: React.FC<{ qed: number }> = ({ qed }) => (
  <span
    className={`px-1.5 py-0.5 rounded-md text-caption font-bold ${
      qed >= 0.5
        ? 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-800 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800'
        : 'bg-slate-100 dark:bg-dark-800 text-slate-700 dark:text-slate-400'
    }`}
  >
    {qed.toFixed(2)}
  </span>
);

/** The number of Lipinski violations: green for none, amber for one or more. */
export const LipinskiChip: React.FC<{ violations: number }> = ({ violations }) => (
  <span
    className={`px-1.5 py-0.5 rounded-md text-caption font-bold whitespace-nowrap ${
      violations === 0
        ? 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-800 dark:text-emerald-300'
        : 'bg-amber-50 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300'
    }`}
  >
    {violations} {violations === 1 ? 'Violation' : 'Violations'}
  </span>
);

interface CuratedPropertyRowsProps {
  bgc: ConsolidatedBGC;
  compounds: CompoundPropertiesRow[];
  /** The page draws the "Top Predicted Bioactivity" column. */
  scoresAnswered: boolean;
  /** The page draws BGC Annotate's column. */
  showAnnotate: boolean;
  onInspectBgc: (id: string) => void;
}

/**
 * The rows of a cluster whose structure of record is curated, in the Bioactivity & Properties page's table (T768, the review of 2026-11-08): one row for each curated compound with
 * its mass, logP, TPSA, QED and Lipinski count, the producer's numbers (`utils/curatedProfile.ts` `curatedPropertyRows`). The cluster's own columns hold no value for such a
 * cluster by design, so the table drew "Not asked" under a cluster whose compounds were profiled. The cluster's id, class, annotation and button span its compounds; a compound
 * with no value says which tool gave none and why, in one cell.
 */
export const CuratedPropertyRows: React.FC<CuratedPropertyRowsProps> = ({ bgc, compounds, scoresAnswered, showAnnotate, onInspectBgc }) => {
  const span = compounds.length;
  const topBio = topBioactivityScore(bgc.bioactivity_properties);
  return (
    <>
      {compounds.map((compound, index) => {
        const first = index === 0;
        // the two tools whose numbers are the columns (Deep-PK's answer is not one of them), each with the reason the record gives
        const reasons = compound.missing
          .filter((m) => m.tool !== 'Deep-PK')
          .map((m) => `${m.tool}: ${m.why ?? NO_REASON_RECORDED}`)
          .join('; ');
        return (
          <tr key={`${bgc.consolidated_id}|${compound.key}`} data-testid="curated-property-row" className="hover:bg-slate-50/80 dark:hover:bg-dark-800/40 transition-colors">
            {first && (
              <td rowSpan={span} className="py-2.5 px-3 align-top font-mono font-bold text-cyan-700 dark:text-cyan-400">
                {bgc.consolidated_id}
              </td>
            )}
            {first && (
              <td rowSpan={span} className="py-2.5 px-3 align-top">
                <span className="px-2 py-0.5 rounded-md text-caption font-semibold bg-slate-100 dark:bg-dark-800 text-slate-800 dark:text-slate-200">{bgc.consensus_class}</span>
              </td>
            )}
            <th scope="row" className="py-2.5 px-3 min-w-[11rem] text-left font-semibold text-slate-900 dark:text-slate-100 [overflow-wrap:anywhere]">
              {compound.name}
            </th>
            {hasAnyProperty(compound) ? (
              <>
                <td className="py-2.5 px-3 font-mono text-slate-800 dark:text-slate-200">{compound.molecularWeight !== null ? compound.molecularWeight.toFixed(1) : '—'}</td>
                <td className="py-2.5 px-3 font-mono text-slate-800 dark:text-slate-200">{compound.logp !== null ? compound.logp.toFixed(2) : '—'}</td>
                <td className="py-2.5 px-3 font-mono text-slate-800 dark:text-slate-200">{compound.tpsa !== null ? compound.tpsa.toFixed(1) : '—'}</td>
                <td className="py-2.5 px-3 font-mono">{compound.qed !== null ? <QedChip qed={compound.qed} /> : '—'}</td>
                <td className="py-2.5 px-3">{compound.lipinskiViolations !== null ? <LipinskiChip violations={compound.lipinskiViolations} /> : '—'}</td>
              </>
            ) : (
              <td colSpan={5} className="py-2.5 px-3 text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
                {reasons}
              </td>
            )}
            {first && scoresAnswered && (
              <td rowSpan={span} className="py-2.5 px-3 align-top">
                {topBio ? (
                  <span className="font-semibold text-slate-900 dark:text-slate-200">
                    {topBio.short} <span className="font-mono text-caption text-cyan-700 dark:text-cyan-400 font-bold">({(topBio.val * 100).toFixed(0)}%)</span>
                  </span>
                ) : (
                  <ToolStateCell step="bioactivity_properties" state={bioactivityToolState(bgc.bioactivity_properties, 'bioactivity_scores')} />
                )}
              </td>
            )}
            {first && showAnnotate && (
              <td rowSpan={span} className="py-2.5 px-3 align-top">
                <BgcAnnotateCell bgc={bgc} />
              </td>
            )}
            {first && (
              <td rowSpan={span} className="py-2.5 px-3 align-top text-right">
                <button
                  type="button"
                  onClick={() => onInspectBgc(bgc.consolidated_id)}
                  aria-label={`Inspect ${bgc.consolidated_id}`}
                  className="inline-flex items-center gap-1 text-caption font-bold text-cyan-700 dark:text-cyan-400 hover:underline cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none rounded px-1"
                >
                  <span>Inspect</span>
                  <ArrowUpRight className="w-3 h-3" aria-hidden="true" />
                </button>
              </td>
            )}
          </tr>
        );
      })}
    </>
  );
};
