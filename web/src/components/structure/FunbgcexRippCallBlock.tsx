import React from 'react';
import {
  FUNBGCEX_RIPP_MEANING,
  FUNBGCEX_RIPP_TITLE,
  type FunbgcexField,
  type FunbgcexProteinView,
  type FunbgcexRippView,
} from '../../utils/funbgcexRippCall';

/**
 * FunBGCeX's own RiPP precursor call (T372, decision 42), inside the RiPP card of a cluster whose precursor hunter had no antiSMASH
 * region to read: the protein FunBGCeX called `RiPP PP`, the repeat and the count it wrote, and the UstY homologues of its cluster.
 * Every line comes from `utils/funbgcexRippCall.ts` (the one reader of the record's fields) and is FunBGCeX's value or the record's
 * reason for its absence; the block says what the call is and is not, and draws no core peptide, family or cleavage of its own.
 * Each label sits above its value (the card is a narrow column at every width: a label column beside values that break anywhere
 * squeezed the values to one character at 1280 px) and recorded text breaks anywhere, so the card fits 320 px (T205).
 */

const FieldRows: React.FC<{ fields: FunbgcexField[] }> = ({ fields }) => (
  <dl className="grid grid-cols-1 gap-y-0.5 text-xs [overflow-wrap:anywhere]">
    {fields.map((f) => (
      <React.Fragment key={f.label}>
        <dt className="mt-1.5 first:mt-0 font-semibold text-slate-700 dark:text-slate-300">{f.label}</dt>
        <dd
          className={
            f.sequence
              ? 'font-mono tracking-wider break-all text-emerald-800 dark:text-emerald-200'
              : f.recorded
                ? 'font-mono text-slate-800 dark:text-slate-200'
                : 'text-slate-600 dark:text-slate-400'
          }
        >
          {f.value}
        </dd>
      </React.Fragment>
    ))}
  </dl>
);

const ProteinList: React.FC<{ proteins: FunbgcexProteinView[]; testId: string }> = ({ proteins, testId }) => (
  <ul className="space-y-2" data-testid={testId}>
    {proteins.map((protein) => (
      <li key={protein.locusTag} className="p-2 rounded-lg bg-slate-50 dark:bg-dark-900 border border-slate-200 dark:border-slate-800">
        <FieldRows fields={protein.fields} />
      </li>
    ))}
  </ul>
);

export const FunbgcexRippCallBlock: React.FC<{ view: FunbgcexRippView; headingId: string }> = ({ view, headingId }) => {
  // Nothing to show, nothing drawn (T430, decision 52): "FunBGCeX called no RiPP precursor" in a frame is not drawn. The tab's list says the
  // RiPP hunter did not run, and `NothingRecordedLine` that the record holds no FunBGCeX call.
  if (view.state !== 'calls') return null;
  return (
    <section
      aria-labelledby={headingId}
      data-testid="funbgcex-ripp-call"
      className="mt-3 p-4 rounded-xl bg-white dark:bg-dark-950 border border-slate-200 dark:border-slate-800 space-y-2 [overflow-wrap:anywhere]"
    >
      <h5 id={headingId} className="text-xs font-bold text-slate-800 dark:text-slate-100">
        {FUNBGCEX_RIPP_TITLE}
      </h5>
      <p className="text-caption text-slate-600 dark:text-slate-400">{FUNBGCEX_RIPP_MEANING}</p>
      {view.calls.map((call) => (
        <div key={call.provenance} className="space-y-2">
          <p className="text-caption font-mono text-slate-600 dark:text-slate-400">{call.provenance}</p>
          <ProteinList proteins={call.precursors} testId="funbgcex-ripp-precursors" />
          {call.ustyNote !== null ? (
            <p className="text-xs text-slate-600 dark:text-slate-400">{call.ustyNote}</p>
          ) : (
            <ProteinList proteins={call.usty} testId="funbgcex-usty-homologues" />
          )}
        </div>
      ))}
    </section>
  );
};
