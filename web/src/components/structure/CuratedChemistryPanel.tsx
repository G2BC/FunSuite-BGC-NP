import React, { useState } from 'react';
import { BookMarked } from 'lucide-react';
import { CURATED_TAB_LABEL, NAMED_ONLY_WORDS, PREDICTED_TAB_LABEL, referenceLink, type CuratedChemistryView, type CuratedCompoundCard } from '../../utils/curatedChemistry';
import { OBSERVED_LABEL } from '../../utils/curatedProfile';
import { NO_EVIDENCE_WORDS } from '../../utils/structureOfRecord';
import { CuratedMatchBlock } from '../annotation/BgcAnnotationCard';
import { CuratedDrawing } from './CuratedDrawing';

/**
 * The curated chemistry of a cluster (T606, board decision 68, decision 56's wording): the curated match (its label and why, both databases' accounts, the metrics and the
 * missing genes), the compound set (one card per compound: structure as text with its source, formula, conflicts, MIBiG's classes, the classification and property steps' answers,
 * MIBiG's curated bioactivities as observations) and, when the structure of record is curated, the switch between the curated compounds (shown first) and the predicted
 * chemistry, which stays visible for review under "Predicted (superseded)". Every fact is read by `utils/curatedChemistry.ts` (T125); a curated structure is shown as its SMILES
 * text with its origin and PIKAChU's drawing (T618, `CuratedDrawing`: an image element, never injected markup) and the evidence methods that establish it. Drawn only for a cluster whose dataset records a curated match or a structure of record.
 */
const Section: React.FC<{ title: string; children: React.ReactNode }> = ({ title, children }) => (
  <div className="space-y-1.5">
    <h5 className="text-xs font-bold text-slate-800 dark:text-slate-100">{title}</h5>
    {children}
  </div>
);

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
  const { structure, classes, profile } = card;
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
        <span className="font-semibold">Structure:</span> <code className="font-mono break-all">{structure.smiles}</code>
      </p>
      <p>
        <span className="font-semibold">Source:</span> {structure.origin}: {card.sourceWords}.
      </p>
      {card.sourceWarning && (
        <p data-testid="curated-source-warning" className="rounded-md border border-amber-700 dark:border-amber-500 bg-amber-50 dark:bg-amber-950/30 px-2 py-1 text-amber-900 dark:text-amber-200">
          {structure.structureSource === 'mibig_retired'
            ? 'This structure comes from a retired MIBiG entry: it corroborates the compound and is not a deciding structure.'
            : 'This structure was resolved from the compound name, not read from a curated structure file.'}
        </p>
      )}
      {structure.conflict && <p>Another source records a different structure for this compound; it is shown, never resolved silently.</p>}
      {structure.stereoDiscrepancy && <p>The sources differ in stereochemistry only.</p>}
      <div data-testid="curated-evidence">
        <p className="font-semibold">Evidence for the structure:</p>
        {structure.evidence.length === 0 ? (
          <p>{NO_EVIDENCE_WORDS}</p>
        ) : (
          <ul className="list-disc pl-5">
            {structure.evidence.map((item, index) => (
              <li key={`${item.method ?? ''}-${index}`}>
                {item.method ?? 'Method not stated'}
                {item.details ? `: ${item.details}` : ''}
                {item.references.length > 0 ? (
                  <>
                    {' '}
                    (<References references={item.references} />)
                  </>
                ) : (
                  ', no reference recorded'
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
      {structure.sources.length > 0 && <p>Named by: {structure.sources.join(', ')}.</p>}
      {structure.curatedClasses.length > 0 && (
        <p>
          <span className="font-semibold">MIBiG class:</span> {structure.curatedClasses.join('; ')}
        </p>
      )}
      {classes && (classes.npclassifier.label || classes.classyfire.label) && (
        <p>
          <span className="font-semibold">Classified:</span>{' '}
          {[classes.npclassifier.label ? `NP-Classifier ${classes.npclassifier.label}` : null, classes.classyfire.label ? `ClassyFire ${classes.classyfire.label}` : null].filter(Boolean).join('; ')}
        </p>
      )}
      {profile && profile.predicted.length > 0 && (
        <p>
          <span className="font-semibold">Predicted properties:</span> {profile.predicted.map((p) => `${p.label} ${p.value}`).join(', ')}.
        </p>
      )}
      {card.observations.length > 0 && (
        <div>
          <p className="font-semibold">Curated bioactivities ({OBSERVED_LABEL}):</p>
          <ul className="list-disc pl-5">
            {card.observations.map((o) => (
              <li key={o.name}>
                {o.name}: {o.state}
                {o.references.length > 0 ? (
                  <>
                    {' '}
                    (<References references={o.references} />)
                  </>
                ) : (
                  ', no reference recorded'
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
      {profile && profile.comparison.contradicts !== null && <p>{profile.comparison.words}</p>}
    </li>
  );
};

const MODES: ReadonlyArray<{ id: 'curated' | 'predicted'; label: string }> = [
  { id: 'curated', label: CURATED_TAB_LABEL },
  { id: 'predicted', label: PREDICTED_TAB_LABEL },
];

/** `initialMode` is the first thing shown (the page never passes it: the curated compounds come first; the render tests start on the other pane). */
export const CuratedChemistryPanel: React.FC<{ view: CuratedChemistryView | null; predicted: React.ReactNode; initialMode?: 'curated' | 'predicted' }> = ({ view, predicted, initialMode = 'curated' }) => {
  const [mode, setMode] = useState<'curated' | 'predicted'>(initialMode);
  if (!view) return <>{predicted}</>;
  const showCurated = view.hasCurated && mode === 'curated';
  return (
    <>
      <section
        aria-labelledby="curated-chemistry-heading"
        data-testid="curated-chemistry-panel"
        className="rounded-2xl border border-cyan-700 dark:border-cyan-500 bg-cyan-50/60 dark:bg-cyan-950/20 p-4 space-y-3"
      >
        <div className="flex items-center gap-2">
          <BookMarked className="w-4 h-4 shrink-0 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
          <h4 id="curated-chemistry-heading" className="text-sm font-bold text-slate-900 dark:text-slate-100">
            Curated chemistry
          </h4>
        </div>
        {view.headline && (
          <p data-testid="curated-headline" data-label={view.headline.label} className="text-sm font-semibold text-slate-900 dark:text-slate-100 [overflow-wrap:anywhere]">
            {view.headline.words}
          </p>
        )}
        {view.match && view.match.state !== 'not_recorded' && (
          <Section title="Curated match">
            <CuratedMatchBlock view={view.match} />
          </Section>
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
          </div>
        )}
        {showCurated && (
          <Section title={`Compound set of the cluster (${view.compounds.length})`}>
            {view.classSet.length > 0 && (
              <p className="text-xs text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
                Class set: {view.classSet.map((c) => `${c.vocabulary.replace(/_/g, ' ')} ${c.labels.join('; ')}`).join(' | ')}
                {view.disagreement.length > 0 ? `. The compounds do not agree in ${view.disagreement.join(', ').replace(/_/g, ' ')}.` : ''}
              </p>
            )}
            <ul className="grid grid-cols-1 lg:grid-cols-2 gap-3 list-none" aria-label="Curated compounds">
              {view.compounds.map((card) => (
                <CompoundCard key={card.structure.key} card={card} />
              ))}
            </ul>
            {view.namedOnly.length > 0 && (
              <p data-testid="curated-named-only" className="text-xs text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
                {NAMED_ONLY_WORDS} {view.namedOnly.join(', ')}.
              </p>
            )}
          </Section>
        )}
      </section>
      {(!view.hasCurated || mode === 'predicted') && <div data-testid="predicted-chemistry">{predicted}</div>}
    </>
  );
};
