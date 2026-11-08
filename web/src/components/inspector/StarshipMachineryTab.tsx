import React from 'react';
import { Dna, Rocket } from 'lucide-react';
import type { ConsolidatedBGC, GeneFeature } from '../../types/bgc';
import { useBgcData } from '../../context/BgcDataContext';
import { ORIENTATION_CAVEAT, captainLabel, type CaptainWords } from '../../utils/captainOrientation';
import { starshipMachineryLine, starshipMachineryView, type CaptainRowView } from '../../utils/starshipMachinery';
import { useFinalOutputFiles } from '../../utils/useFinalOutputFiles';
import { useStarshipElement } from '../../utils/useStarshipElement';
import { CaptainOrientationChip } from '../common/CaptainOrientationChip';
import { ComponentStateChip } from '../genePrediction/StarshipComponentsSection';

/**
 * The Starship Machinery tab of the BGC page (T629, board decision 73: data first). Everything the dataset holds of the Starship machinery of the cluster's
 * sequence, as tables and no prose:
 *
 * - for a Gene Prediction sequence, the element (its length and, from the curated Starbase record, accession, StarshipID, family, navis, haplotype and the
 *   repeats placed on it, as recorded);
 * - every starfish captain on the contig (family, bit score, E-value, span, and for a sequence the state and profile coverage of its YR component), with the
 *   distance, side and orientation to this BGC that the report records for each of them (T632; a report written before it records the nearest one's only);
 * - the Starship components (a locus of one of starfish's six gene families: family, gene, state, coverage and the lesions called);
 * - the genes a Pfam captain-family entry hits.
 *
 * A section with no row is not drawn and no sentence explains a method or a state (the states' meanings are in the Gene Prediction page's documentation); a
 * cluster with no captain data says one line, and a starfish that was asked for and left no output keeps its line. All values are read by
 * `utils/starshipMachinery.ts` and `utils/starshipElement.ts`; nothing is computed here.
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
  const { report, servedSampleId } = useBgcData();
  const view = starshipMachineryView(report, bgc);
  const finalOutput = useFinalOutputFiles(view.sequence ? servedSampleId : null);
  const elements = useStarshipElement(view.sequence ? servedSampleId : null, finalOutput.files);
  const line = starshipMachineryLine(view);
  const showProximity = view.captains.some((row) => row.proximity !== null);
  const showState = view.captains.some((row) => row.state !== null);
  const showCoverage = view.captains.some((row) => row.coverage !== null);
  const showScores = view.captains.some((row) => row.bitscore !== null || row.evalue !== null);
  const elementRows = elements.length > 0 ? elements : view.length !== null ? [{ sample: '', fields: [{ column: 'element_length_bp', label: 'Length', value: view.length }] }] : [];

  return (
    <div className="space-y-6" data-testid="starship-machinery-tab">
      {elementRows.length > 0 && (
        <Section id="starship-element-heading" icon={<Rocket className="w-4 h-4 text-purple-700 dark:text-purple-300" aria-hidden="true" />} title="Starship element">
          {elementRows.map((row, index) => (
            <dl key={`${row.sample}-${index}`} className="grid grid-cols-1 sm:grid-cols-[max-content_1fr] gap-x-4 gap-y-1.5 text-xs text-slate-900 dark:text-slate-100">
              {row.fields.map((field) => (
                <React.Fragment key={field.column}>
                  <dt className="font-semibold text-slate-700 dark:text-slate-300">{field.label}</dt>
                  <dd className="font-mono [overflow-wrap:anywhere]">{field.value}</dd>
                </React.Fragment>
              ))}
            </dl>
          ))}
        </Section>
      )}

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
                  {showCoverage && <th scope="col" className="py-2 pr-4">Profile coverage</th>}
                  {showState && <th scope="col" className="py-2 pr-4">State</th>}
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
                    {showCoverage && <td className={`py-2 pr-4 ${MONO}`}>{row.coverage}</td>}
                    {showState && <td className="py-2 pr-4">{row.state && <ComponentStateChip state={row.state.key} word={row.state.word} />}</td>}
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

      {view.components.length > 0 && (
        <Section id="starship-components-heading" title="Components" count={view.components.length}>
          <div role="region" aria-label="Starship components (scrolls sideways on a narrow screen)" tabIndex={0} className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-1 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none">
            <table className="w-full min-w-[44rem] text-xs text-left">
              <caption className="sr-only">Starship components: one locus of each of starfish&apos;s six gene families, with the state of the gene on it</caption>
              <thead>
                <tr className={HEAD_ROW}>
                  <th scope="col" className="py-2 pr-4">Family</th>
                  <th scope="col" className="py-2 pr-4">Gene</th>
                  <th scope="col" className="py-2 pr-4">Locus</th>
                  <th scope="col" className="py-2 pr-4">State</th>
                  <th scope="col" className="py-2 pr-4">Coverage</th>
                  <th scope="col" className="py-2">Lesions called</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80 align-top text-slate-800 dark:text-slate-200">
                {view.components.map((row) => (
                  <tr key={row.id} data-testid="starship-component-row" data-family={row.family}>
                    <td className="py-2 pr-4 [overflow-wrap:anywhere]">{row.familyWord}</td>
                    <td className="py-2 pr-4 font-mono [overflow-wrap:anywhere]">{row.geneWords}</td>
                    <td className={`py-2 pr-4 ${MONO}`}>{row.locus.replace(/^locus /, '')}</td>
                    <td className="py-2 pr-4 space-y-1">
                      <ComponentStateChip state={row.state} word={row.stateWord} />
                      {/* T772b: the producer's reasons for a state are drawn only where the Coverage and Lesions columns do not already say it (a disrupted gene's called lesion is a Lesions row, a truncated one's coverage is the Coverage cell) */}
                      {row.state !== 'intact' && row.reasons.length > 0 && row.lesions.length === 0 && row.coverage.state !== 'value' && (
                        <ul className="space-y-0.5 list-none text-caption text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
                          {row.reasons.map((reason) => (
                            <li key={reason}>{reason}</li>
                          ))}
                        </ul>
                      )}
                    </td>
                    <td className="py-2 pr-4 font-mono">{row.coverage.state === 'value' ? row.coverage.percent : ''}</td>
                    <td className="py-2">
                      {row.lesions.length > 0 && (
                        <ul className="space-y-0.5 list-none [overflow-wrap:anywhere]">
                          {row.lesions.map((lesion, index) => (
                            <li key={`${lesion.site}-${index}`} data-testid="starship-component-lesion">
                              <span className="font-semibold">{lesion.signal}</span> <span className="font-mono">{lesion.site}</span>, {lesion.where}
                            </li>
                          ))}
                        </ul>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
      )}

      {view.familyGenes.length > 0 && (
        <Section id="starship-family-genes-heading" title="Captain-family genes (Pfam)" count={view.familyGenes.length}>
          <div role="region" aria-label="Genes a Pfam captain-family entry hits (scrolls sideways on a narrow screen)" tabIndex={0} className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-1 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none">
            <table className="w-full min-w-[32rem] text-xs text-left">
              <caption className="sr-only">Genes that a Pfam captain-family entry hits</caption>
              <thead>
                <tr className={HEAD_ROW}>
                  <th scope="col" className="py-2 pr-4">Gene</th>
                  <th scope="col" className="py-2 pr-4">Span</th>
                  <th scope="col" className="py-2 pr-4">Pfam entry</th>
                  <th scope="col" className="py-2 pr-4">Domain coverage</th>
                  <th scope="col" className="py-2">Source</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80 align-top text-slate-800 dark:text-slate-200">
                {view.familyGenes.map((row) => (
                  <tr key={row.geneId} data-testid="starship-family-gene-row">
                    <td className="py-2 pr-4 font-mono font-semibold [overflow-wrap:anywhere]">{row.geneId}</td>
                    <td className={`py-2 pr-4 ${MONO}`}>{row.span}</td>
                    <td className="py-2 pr-4 font-mono [overflow-wrap:anywhere]">{row.entry}</td>
                    <td className={`py-2 pr-4 ${MONO}`}>{row.coverage}</td>
                    <td className="py-2">{row.source}</td>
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
