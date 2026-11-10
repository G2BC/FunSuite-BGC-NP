import React, { useState } from 'react';
import { BookMarked } from 'lucide-react';
import { CURATED_TAB_LABEL, NAMED_ONLY_WORDS, PREDICTED_TAB_LABEL, referenceLink, type CuratedChemistryView, type CuratedCompoundCard } from '../../utils/curatedChemistry';
import { OBSERVED_LABEL } from '../../utils/curatedProfile';
import type { StructureOfRecordView } from '../../utils/structureOfRecord';
import { RuleLink } from '../common/RuleLink';
import { CuratedDrawing } from './CuratedDrawing';

/**
 * The curated chemistry of a cluster (T606, board decision 68, decision 56's wording): when the structure of record is curated, the one heading that says so ("Structure of record:
 * Curated compound set of the same cluster (S1)", with the entries of the match), the curated A-domain substrates, the switch between the curated compounds (shown first) and the
 * predicted chemistry, which stays visible for review under "Predicted (superseded)", and one card per compound (name and formula, PIKAChU's drawing, the SMILES, the origin of the
 * structure, a conflict, the evidence for the structure where the source records one and MIBiG's curated bioactivities as observations).
 * **Each curated value is drawn in one place (T627):** the compounds' classes are the Chemical Classification tab's and their predicted properties the Bioactivity & Properties
 * tab's. **T769 (board review of 2026-11-08): the structure of record is said once**; the curated match (its label, both databases' accounts) is the BGC Annotate tab's and the
 * synteny tab's, so it is not drawn here again, and no sentence explains the basis, the benchmark or a structure source (rules CJ-1, CJ-2, BA-34 and BA-36 hold them). Every fact
 * is read by `utils/curatedChemistry.ts` (T125); a curated structure is shown as its SMILES text with its origin and PIKAChU's drawing (T618, `CuratedDrawing`: an image element,
 * never injected markup). Drawn only for a cluster whose structure of record is curated; any other cluster's tab is the predicted chemistry.
 */

const References: React.FC<{ references: string[] }> = ({ references }) => (
  <>
    {references.map((reference, index) => {
      const link = referenceLink(reference);
      return (
        <React.Fragment key={reference}>
          {index > 0 ? ', ' : ''}
          {link.href ? (
            <a
              href={link.href}
              target="_blank"
              rel="noopener noreferrer"
              className="font-mono underline text-cyan-800 dark:text-cyan-300 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none rounded-sm"
            >
              {link.text}
            </a>
          ) : (
            <span className="font-mono">{link.text}</span>
          )}
        </React.Fragment>
      );
    })}
  </>
);

const CompoundCard: React.FC<{ card: CuratedCompoundCard }> = ({ card }) => {
  const { structure } = card;
  return (
    <li
      data-testid="curated-compound-card"
      data-structure-source={structure.structureSource}
      className="rounded-xl border border-slate-300 dark:border-slate-600 bg-white dark:bg-dark-900 p-3 space-y-1.5 text-xs text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]"
    >
      <p className="font-semibold text-slate-900 dark:text-slate-100">
        {structure.name}
        {structure.formula ? <span className="font-normal"> ({structure.formula})</span> : null}
      </p>
      <CuratedDrawing structure={structure} />
      <p>
        <span className="font-semibold">SMILES:</span> <code className="font-mono break-all">{structure.smiles}</code>
      </p>
      <p>
        <span className="font-semibold">Source:</span> <span className="font-mono">{structure.origin}</span>
        {card.alsoNamedBy.length > 0 ? <span>; also named by {card.alsoNamedBy.join(', ')}</span> : null}
      </p>
      {card.sourceNote && (
        <p data-testid="curated-source-warning" className="rounded-md border border-amber-700 dark:border-amber-500 bg-amber-50 dark:bg-amber-950/30 px-2 py-1 text-amber-900 dark:text-amber-200">
          {card.sourceNote}
        </p>
      )}
      {structure.conflict && <p>Another source records a different structure.</p>}
      {structure.stereoDiscrepancy && <p>The sources differ in stereochemistry only.</p>}
      {structure.evidence.length > 0 && (
        <div data-testid="curated-evidence">
          <p className="font-semibold">Evidence for the structure:</p>
          <ul className="list-disc pl-5">
            {structure.evidence.map((item, index) => (
              <li key={`${item.method ?? ''}-${index}`}>
                {item.method ?? 'Method not stated'}
                {item.details ? `: ${item.details}` : ''}
                {item.references.length > 0 && (
                  <>
                    {' '}
                    (<References references={item.references} />)
                  </>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
      {card.observations.length > 0 && (
        <div>
          <p className="font-semibold">Curated bioactivities ({OBSERVED_LABEL}):</p>
          <ul className="list-disc pl-5">
            {card.observations.map((o) => (
              <li key={o.name}>
                {o.name}: {o.state}
                {o.references.length > 0 && (
                  <>
                    {' '}
                    (<References references={o.references} />)
                  </>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </li>
  );
};

const MODES: ReadonlyArray<{ id: 'curated' | 'predicted'; label: string }> = [
  { id: 'curated', label: CURATED_TAB_LABEL },
  { id: 'predicted', label: PREDICTED_TAB_LABEL },
];

/**
 * `initialMode` is the first thing shown (the page never passes it: the curated compounds come first; the render tests start on the other pane). `record` is the join's structure of
 * record (`structureOfRecordView`), whose basis words are the heading and whose curated A-domain substrates are listed under it.
 */
export const CuratedChemistryPanel: React.FC<{
  view: CuratedChemistryView | null;
  record: StructureOfRecordView | null;
  predicted: React.ReactNode;
  initialMode?: 'curated' | 'predicted';
}> = ({ view, record, predicted, initialMode = 'curated' }) => {
  const [mode, setMode] = useState<'curated' | 'predicted'>(initialMode);
  // a cluster whose structure of record is not curated has no panel: the predicted chemistry is the tab
  if (!view || !view.curatedBasis || !record) return <>{predicted}</>;
  const showCurated = view.hasCurated && mode === 'curated';
  return (
    <>
      <section
        aria-labelledby="curated-chemistry-heading"
        data-testid="curated-chemistry-panel"
        className="rounded-2xl border border-cyan-700 dark:border-cyan-500 bg-cyan-50/60 dark:bg-cyan-950/20 p-4 space-y-3"
      >
        <div className="space-y-1">
          <div className="flex items-start gap-2">
            <BookMarked className="w-4 h-4 mt-0.5 shrink-0 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
            <h4 id="curated-chemistry-heading" data-testid="structure-of-record" className="min-w-0 text-sm font-bold text-slate-900 dark:text-slate-100 [overflow-wrap:anywhere]">
              Structure of record: {record.basisWords}
            </h4>
            <span className="shrink-0 text-xs">
              <RuleLink id="CJ-1" />
            </span>
          </div>
          {view.entries.length > 0 && (
            <p data-testid="curated-entries" className="pl-6 font-mono text-xs text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
              {view.entries.join(' · ')}
            </p>
          )}
        </div>
        {record.substrates.length > 0 && (
          <ul className="space-y-1 pl-6 text-xs text-slate-800 dark:text-slate-200" aria-label="Curated A-domain substrates">
            {record.substrates.map((call) => (
              <li key={call.domainId} className="[overflow-wrap:anywhere]">
                <span className="font-mono">{call.locusTag}</span> {call.domainId}: {call.substrate}
                {call.alternatives.length > 0 ? ` (also listed: ${call.alternatives.join(', ')})` : ''}, curated by {call.entry}
                {call.module ? `, module ${call.module}` : ''}
              </li>
            ))}
          </ul>
        )}
        {view.hasCurated && (
          <div role="group" aria-label="Chemistry shown" data-testid="curated-chemistry-switch" className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold text-slate-700 dark:text-slate-300">Show</span>
            {MODES.map(({ id, label }) => {
              const isSelected = mode === id;
              return (
                <button
                  key={id}
                  type="button"
                  aria-pressed={isSelected}
                  onClick={() => setMode(id)}
                  className={`min-h-6 px-3 py-1 rounded-xl border text-xs font-semibold text-slate-900 dark:text-slate-100 transition-colors focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none ${
                    isSelected
                      ? 'bg-cyan-50 dark:bg-cyan-950/40 border-cyan-700 dark:border-cyan-500 ring-2 ring-cyan-700 dark:ring-cyan-500 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900'
                      : 'bg-white dark:bg-dark-900 border-slate-500 dark:border-slate-500 hover:border-slate-700 dark:hover:border-slate-300'
                  }`}
                >
                  {label}
                  {id === 'curated' ? ` (${view.compounds.length})` : ''}
                </button>
              );
            })}
            <span className="text-xs">
              <RuleLink id="CJ-2" />
            </span>
          </div>
        )}
        {showCurated && (
          <>
            <ul className="grid grid-cols-1 lg:grid-cols-2 gap-3 list-none" aria-label="Curated compounds">
              {view.compounds.map((card) => (
                <CompoundCard key={card.structure.key} card={card} />
              ))}
            </ul>
            {view.namedOnly.length > 0 && (
              <p data-testid="curated-named-only" className="text-xs text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
                {NAMED_ONLY_WORDS} {view.namedOnly.join(', ')}
              </p>
            )}
            {/* T772b: what the match stores of its entries (the compounds above, with their structure source, bioactivities and evidence) is rule BA-36 */}
            <p className="text-xs" data-testid="curated-compounds-rule">
              <RuleLink id="BA-36" />
            </p>
          </>
        )}
      </section>
      {(!view.hasCurated || mode === 'predicted') && <div data-testid="predicted-chemistry">{predicted}</div>}
    </>
  );
};
