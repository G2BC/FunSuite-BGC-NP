import React from 'react';
import { CheckCircle2, CircleSlash, Globe, ServerCrash, TriangleAlert } from 'lucide-react';
import {
  type CurationView,
  type FactLine,
  type HostView,
  type PredictorRow,
  type RejectionsView,
  type StepZeroRecorded,
} from '../../utils/genePrediction';

/**
 * The sections of the Gene Prediction page (T553), each drawn from the view `utils/genePrediction.ts` makes of the dataset's summary: nothing is read from the
 * dataset here and every sentence that claims a result is the view's. A section with nothing to list says so in a sentence of its own (its view's
 * `none` / `not_recorded` / `not_asked` note), never an empty table or list (T429, decision 52).
 */

const SECTION =
  'rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 shadow-sm p-4 sm:p-6 space-y-3';

const Note: React.FC<{ children: React.ReactNode; testId?: string; tone?: 'plain' | 'attention' }> = ({ children, testId, tone = 'plain' }) => (
  <p
    data-testid={testId}
    className={`rounded-xl border p-3 text-xs [overflow-wrap:anywhere] ${
      tone === 'attention'
        ? 'bg-amber-50 dark:bg-amber-950/30 border-amber-700 dark:border-amber-500 text-amber-950 dark:text-amber-100'
        : 'bg-slate-50 dark:bg-dark-950/60 border-slate-300 dark:border-slate-700 text-slate-800 dark:text-slate-200'
    }`}
  >
    {children}
  </p>
);

/** A definition list of labelled facts. */
export const Facts: React.FC<{ lines: FactLine[]; testId?: string }> = ({ lines, testId }) => (
  <dl data-testid={testId} className="grid grid-cols-1 sm:grid-cols-[minmax(0,13rem)_minmax(0,1fr)] gap-x-4 gap-y-1.5 text-xs">
    {lines.map((line) => (
      <React.Fragment key={line.label}>
        <dt className="font-semibold text-slate-700 dark:text-slate-300">{line.label}</dt>
        <dd className="text-slate-900 dark:text-slate-100 font-mono [overflow-wrap:anywhere]">{line.value}</dd>
      </React.Fragment>
    ))}
  </dl>
);

/** The provenance banner: did BGC Mining read this output? */
export const ReadByBgcMining: React.FC<{ read: boolean | null; note: string }> = ({ read, note }) => (
  <Note testId="step-zero-read-by-bgc-mining" tone={read === true ? 'plain' : 'attention'}>
    <span className="inline-flex items-start gap-2">
      {read === true ? (
        <CheckCircle2 className="w-4 h-4 shrink-0 mt-px text-emerald-700 dark:text-emerald-400" aria-hidden="true" />
      ) : (
        <TriangleAlert className="w-4 h-4 shrink-0 mt-px text-amber-800 dark:text-amber-300" aria-hidden="true" />
      )}
      <span>{note}</span>
    </span>
  </Note>
);

/** The summary of the run: the facts, the gene count in words, the flags of the genes and what was set aside. */
export const RunFacts: React.FC<{ view: StepZeroRecorded }> = ({ view }) => (
  <div className="space-y-3">
    <p data-testid="step-zero-gene-count" className={`text-sm font-bold ${view.noGene ? 'text-amber-900 dark:text-amber-200' : 'text-slate-900 dark:text-white'} [overflow-wrap:anywhere]`}>
      {view.geneWords}
    </p>
    <Facts lines={view.facts} testId="step-zero-facts" />
    {view.geneFlags.length > 0 && (
      <ul className="list-disc pl-5 text-xs text-slate-800 dark:text-slate-200 space-y-0.5" data-testid="step-zero-gene-flags">
        {view.geneFlags.map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
    )}
    {view.setAside.length > 0 && (
      <ul className="list-disc pl-5 text-xs text-slate-800 dark:text-slate-200 space-y-0.5" data-testid="step-zero-set-aside">
        {view.setAside.map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
    )}
  </div>
);

const SCROLLER =
  'overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-1 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none';

/** The tools of the strategy: how each fared, the version it ran, the models it proposed and the kept genes that came from it or that it supports (T766). */
export const PredictorsTable: React.FC<{ rows: PredictorRow[] }> = ({ rows }) => {
  if (rows.length === 0) return <Note testId="step-zero-predictors-empty">The report records no tool run.</Note>;
  return (
    <div role="region" aria-label="The tools of the strategy: role, state, version, models proposed, genes kept and method (scrolls on a narrow screen)" tabIndex={0} className={SCROLLER}>
      <table className="w-full min-w-[52rem] text-left text-xs border-collapse" data-testid="step-zero-predictors">
        <caption className="sr-only">
          The tools of the strategy, how each fared in this run, the version it ran, the gene models it proposed before the gate, how many of the kept genes resulted from it
          (a predictor: the genes it proposed, a gene can be proposed by several; the consensus: the genes of its consensus; the projection: the projected genes; the host-genome
          models: the genes that came from a host model and the genes a host model supports; miniprot: the genes an intact protein alignment supports) and its method
        </caption>
        <thead>
          <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-400 font-semibold uppercase tracking-wider text-caption">
            <th scope="col" className="py-2 pr-3">Tool</th>
            <th scope="col" className="py-2 pr-3">Role</th>
            <th scope="col" className="py-2 pr-3">State</th>
            <th scope="col" className="py-2 pr-3">Version</th>
            <th scope="col" className="py-2 pr-3">Models proposed</th>
            <th scope="col" className="py-2 pr-3">Genes kept</th>
            <th scope="col" className="py-2">Method</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 align-top">
          {rows.map((row) => (
            <tr key={row.tool}>
              <th scope="row" className="py-2 pr-3 text-left font-semibold text-slate-900 dark:text-slate-100 [overflow-wrap:anywhere]" title={row.note ?? undefined}>
                {/* T630 (board decision 73): the run's settings and counts of the tool are its tooltip; the columns are the data */}
                {row.label}
              </th>
              <td className="py-2 pr-3 text-slate-800 dark:text-slate-200">{row.role}</td>
              <td className={`py-2 pr-3 font-semibold ${row.stateKey === 'failed' ? 'text-rose-800 dark:text-rose-300' : 'text-slate-900 dark:text-slate-100'}`}>{row.state}</td>
              <td className="py-2 pr-3 font-mono text-slate-800 dark:text-slate-200">{row.version}</td>
              <td className="py-2 pr-3 font-mono text-slate-800 dark:text-slate-200">{row.genesCalled}</td>
              <td className="py-2 pr-3 font-mono text-slate-800 dark:text-slate-200" data-testid="step-zero-genes-kept">
                {row.genesKept}
              </td>
              <td className="py-2 font-mono text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">{row.method}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};

/** The gate's rejections by rule; nothing when there are none. */
export const RejectionsSection: React.FC<{ view: RejectionsView }> = ({ view }) => {
  // T630 (board decision 73): no sentence about the list; the table is the data, and nothing is said when no model was rejected
  if (view.state !== 'rows') return null;
  return (
    <div className="space-y-2">
      <div role="region" aria-label="Rejected candidate models by gate rule (scrolls on a narrow screen)" tabIndex={0} className={SCROLLER}>
        <table className="w-full min-w-[44rem] text-left text-xs border-collapse" data-testid="step-zero-rejections">
          <caption className="sr-only">Candidate gene models the intact-model gate rejected, by rule, with the sentence the report gives the first of them</caption>
          <thead>
            <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-400 font-semibold uppercase tracking-wider text-caption">
              <th scope="col" className="py-2 pr-3">Gate rule</th>
              <th scope="col" className="py-2 pr-3">Models</th>
              <th scope="col" className="py-2">The report&apos;s words for the first one</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 align-top">
            {view.rows.map((row) => (
              <tr key={row.rule}>
                <th scope="row" className="py-2 pr-3 text-left font-mono font-semibold text-slate-900 dark:text-slate-100 min-w-[16rem]">{row.rule}</th>
                <td className="py-2 pr-3 font-mono text-slate-900 dark:text-slate-100">{row.count}</td>
                <td className="py-2 text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">{row.reason ?? 'The report gives no sentence.'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};

/** The host-genome models: the host found, its annotation, the placement and the counts; or why there is no host model. */
export const HostSection: React.FC<{ view: HostView }> = ({ view }) => {
  // T630 (board decision 73): a run with no host-model record says nothing; a recorded one says its word, the reason when it failed, the facts and the requests made
  if (view.state !== 'recorded') return null;
  const used = view.status === 'used';
  const problem = view.status === 'unavailable' || view.status === 'placement_failed';
  return (
    <div className="space-y-3" data-testid="step-zero-host" data-status={view.status}>
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        {used ? (
          <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-700 dark:text-emerald-400" aria-hidden="true" />
        ) : problem ? (
          <ServerCrash className="w-4 h-4 shrink-0 text-rose-700 dark:text-rose-400" aria-hidden="true" />
        ) : (
          <CircleSlash className="w-4 h-4 shrink-0 text-slate-600 dark:text-slate-400" aria-hidden="true" />
        )}
        <span className="text-sm font-bold text-slate-900 dark:text-white">{view.statusWord}</span>
      </div>
      {/* T630: the reason a host-model run failed is the status block's line (the step is degraded then); it is not said twice */}
      {view.reason && !problem && (
        <p className="text-xs text-slate-900 dark:text-slate-100 [overflow-wrap:anywhere]" data-testid="step-zero-host-reason">
          {view.reason}
        </p>
      )}
      {view.lines.length > 0 && <Facts lines={view.lines} testId="step-zero-host-facts" />}
      {view.defects.length > 0 && (
        <div className="space-y-1" data-testid="step-zero-host-defects">
          <p className="text-xs font-semibold text-slate-800 dark:text-slate-200">Host models that failed the gate, by reason</p>
          <ul className="list-disc pl-5 text-xs text-slate-800 dark:text-slate-200 space-y-0.5">
            {view.defects.map((defect) => (
              <li key={defect.reason}>
                <span className="font-mono">{defect.reason}</span>: {defect.count}
              </li>
            ))}
          </ul>
        </div>
      )}
      <p className="flex items-start gap-2 text-xs text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]" data-testid="step-zero-network">
        <Globe className="w-3.5 h-3.5 shrink-0 mt-px text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
        <span>{view.network}</span>
      </p>
    </div>
  );
};

/** What the curation of the predictions did, by kind, or why there is nothing to list. */
export const CurationSection: React.FC<{ view: CurationView }> = ({ view }) => {
  if (view.state !== 'lines') return null;
  return (
    <ul className="list-disc pl-5 text-xs text-slate-800 dark:text-slate-200 space-y-0.5" data-testid="step-zero-curation">
      {view.lines.map((line) => (
        <li key={line.kind}>
          {line.words}: <span className="font-mono font-semibold">{line.count}</span>
        </li>
      ))}
    </ul>
  );
};

export { SECTION as STEP_ZERO_SECTION_CLASS };
