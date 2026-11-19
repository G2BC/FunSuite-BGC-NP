import React from 'react';
import { Dna } from 'lucide-react';
import type { ConsolidatedBGC, GeneFeature } from '../../types/bgc';
import { useBgcData } from '../../context/BgcDataContext';
import { ORIENTATION_CAVEAT, captainLabel, type CaptainWords } from '../../utils/captainOrientation';
import { starshipMachineryLine, starshipMachineryView, type CaptainRowView } from '../../utils/starshipMachinery';
import { CaptainOrientationChip } from '../common/CaptainOrientationChip';

/**
 * The Starship Machinery tab of the BGC page (T629, board decision 73: data first), a GENOME's view (T808: a Starship's cluster has none, its machinery is on its dashboard). Every starfish captain on the
 * cluster's contig (family, bit score, E-value, span), with the distance, side and orientation to this BGC that the report records for each of them (T632; a report written before it records the nearest
 * one's only), as a table and no prose. A cluster with no captain data says one line, and a starfish that was asked for and left no output keeps its line. All values are read by
 * `utils/starshipMachinery.ts`; nothing is computed here.
 */

const CARD = 'rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-dark-900 p-4 sm:p-5 space-y-3 shadow-sm';
const HEAD_ROW = 'border-b border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-400 font-semibold uppercase tracking-wider text-caption';
const MONO = 'font-mono whitespace-nowrap';

const Section: React.FC<{ id: string; icon?: React.ReactNode; title: string; count?: number; children: React.ReactNode }> = ({ id, icon, title, count, children }) => (
  <section aria-labelledby={id} className={CARD}>
    <h3 id={id} className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm font-semibold text-slate-900 dark:text-slate-100">
      {icon}
      <span>{title}</span>
      {count !== undefined && (
        <span className="px-2 py-0.5 rounded-full text-caption font-semibold bg-slate-100 dark:bg-dark-800 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-slate-600">
          {count}
        </span>
      )}
    </h3>
    {children}
  </section>
);

/** The BGC's distance, side and orientation to one captain: the producer's record of that captain (T632), nothing computed here. */
const ProximityCell: React.FC<{ row: CaptainRowView; words: CaptainWords; bgc: ConsolidatedBGC; onSelectGene?: (gene: GeneFeature) => void }> = ({ row, words, bgc, onSelectGene }) => {
  if (row.proximity === null) return null;
  const { orientation, distance, side, badge } = row.proximity;
  const firstGene = orientation.firstGeneId ? bgc.genes.find((gene) => gene.locus_tag === orientation.firstGeneId) : undefined;
  return (
    <div data-testid="captain-proximity" className="space-y-1">
      <CaptainOrientationChip orientation={orientation} />
      <div className="font-mono text-caption text-slate-800 dark:text-slate-200">
        {distance}, {side}
      </div>
      {row.isNearest && (
        <div data-testid="captain-is-nearest" className="text-caption font-semibold text-slate-800 dark:text-slate-200">
          Nearest {words.singular} within the threshold
        </div>
      )}
      {/* the cautious reading of the highlight is this badge's tooltip (T629: no paragraph); a report that records no orientation has none to read */}
      <div data-testid="captain-badge" title={orientation.state !== 'not_recorded' ? ORIENTATION_CAVEAT : undefined} className="text-caption text-slate-600 dark:text-slate-400">
        {badge}
      </div>
      {orientation.firstGeneId !== null && (
        <div className="text-caption text-slate-700 dark:text-slate-300">
          First gene{' '}
          {firstGene && onSelectGene ? (
            <button
              type="button"
              onClick={() => onSelectGene(firstGene)}
              title="Open this gene on the BGC Annotate tab"
              className="inline-flex items-center min-h-6 px-1 -mx-1 rounded-sm font-mono font-bold underline underline-offset-2 text-cyan-800 hover:text-cyan-950 dark:text-cyan-300 dark:hover:text-cyan-200 cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
            >
              {orientation.firstGeneId}
            </button>
          ) : (
            <span className="font-mono font-bold">{orientation.firstGeneId}</span>
          )}
        </div>
      )}
    </div>
  );
};

export const StarshipMachineryTab: React.FC<{ bgc: ConsolidatedBGC; onSelectGene?: (gene: GeneFeature) => void }> = ({ bgc, onSelectGene }) => {
  const { report } = useBgcData();
  const view = starshipMachineryView(report, bgc);
  const line = starshipMachineryLine(view);
  const showProximity = view.captains.some((row) => row.proximity !== null);
  const showScores = view.captains.some((row) => row.bitscore !== null || row.evalue !== null);

  return (
    <div className="space-y-6" data-testid="starship-machinery-tab">
      {view.captains.length > 0 && (
        <Section id="starship-captains-heading" icon={<Dna className="w-4 h-4 text-purple-700 dark:text-purple-300" aria-hidden="true" />} title="Captains" count={view.captains.length}>
          <div role="region" aria-label={`${view.words.Plural} on ${view.scaffold} (scrolls sideways on a narrow screen)`} tabIndex={0} className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-1 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none">
            <table className="w-full min-w-[40rem] text-xs text-left">
              <caption className="sr-only">{captainLabel(view.words)} records on {view.scaffold}</caption>
              <thead>
                <tr className={HEAD_ROW}>
                  <th scope="col" className="py-2 pr-4">Gene</th>
                  <th scope="col" className="py-2 pr-4">Span</th>
                  <th scope="col" className="py-2 pr-4">Family</th>
                  {showScores && <th scope="col" className="py-2 pr-4">Bit score</th>}
                  {showScores && <th scope="col" className="py-2 pr-4">E-value</th>}
                  {showProximity && <th scope="col" className="py-2">To this BGC</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80 align-top text-slate-800 dark:text-slate-200">
                {view.captains.map((row) => (
                  <tr key={row.geneId} data-testid="starship-captain-row">
                    <td className="py-2 pr-4">
                      <span className="font-mono font-semibold">{row.geneId}</span>
                      <div className="text-caption text-slate-600 dark:text-slate-400">{row.origin}</div>
                    </td>
                    <td className={`py-2 pr-4 ${MONO}`}>{row.span}</td>
                    <td className="py-2 pr-4 font-mono [overflow-wrap:anywhere]">{row.family}</td>
                    {showScores && <td className={`py-2 pr-4 ${MONO}`}>{row.bitscore}</td>}
                    {showScores && <td className={`py-2 pr-4 ${MONO}`}>{row.evalue}</td>}
                    {showProximity && (
                      <td className="py-2">
                        <ProximityCell row={row} words={view.words} bgc={bgc} onSelectGene={onSelectGene} />
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
      )}

      {line !== null && (
        <p data-testid="starship-machinery-line" className="text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
          {line}
        </p>
      )}
    </div>
  );
};
