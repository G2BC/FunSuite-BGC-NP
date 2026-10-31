import React from 'react';
import { CheckCircle2, CircleDashed, Scissors, TriangleAlert } from 'lucide-react';
import type { CaptainCallsView, ComponentRow, LegendLine, StarshipComponentsView } from '../../utils/starshipComponents';

/**
 * The "Starship components" section of the Gene Prediction page (T628, board decision 72): one row for each locus of starfish's six gene families with the gene
 * on it, the profiles that hit it, the share of the family profile its protein covers, starfish's captain call for a YR locus and the state of the gene
 * (intact, disrupted, truncated or remnant) with the producer's own reasons. Everything printed is the view `utils/starshipComponents.ts` makes of the summary's
 * components: nothing is read from the dataset here, no state is decided here, and a section with nothing to list says so in one sentence of its own (its
 * view's `not_recorded` / `none` note), never an empty table or list (T429, decision 52). Starfish calls every YR locus a captain and none is "the" captain.
 */

const NOTE_CLASS =
  'rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-dark-950/60 p-3 text-xs text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]';

const SCROLLER =
  'overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-1 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none';

const RING =
  'focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none';

/** A state is a word first (never colour alone); the icon is decorative and the tone has its dark pair. */
const STATE_TONE: Readonly<Record<string, string>> = {
  intact: 'border-emerald-700 dark:border-emerald-500 bg-emerald-50 dark:bg-emerald-950/30 text-emerald-900 dark:text-emerald-200',
  disrupted: 'border-rose-700 dark:border-rose-400 bg-rose-50 dark:bg-rose-950/30 text-rose-900 dark:text-rose-200',
  truncated: 'border-amber-700 dark:border-amber-500 bg-amber-50 dark:bg-amber-950/30 text-amber-950 dark:text-amber-100',
  remnant: 'border-dashed border-slate-500 dark:border-slate-400 bg-slate-50 dark:bg-dark-950/60 text-slate-900 dark:text-slate-100',
};
const OTHER_TONE = 'border-slate-500 dark:border-slate-400 bg-slate-50 dark:bg-dark-950/60 text-slate-900 dark:text-slate-100';

const STATE_ICON: Readonly<Record<string, React.ElementType>> = { intact: CheckCircle2, disrupted: TriangleAlert, truncated: Scissors, remnant: CircleDashed };

/** The state of one component: its word in a chip (a `rounded-xl` box, so a wrapped word is not an oval). */
export const ComponentStateChip: React.FC<{ state: string; word: string }> = ({ state, word }) => {
  const Icon = STATE_ICON[state];
  return (
    <span
      data-testid="starship-component-state"
      data-state={state}
      className={`inline-flex items-start gap-1.5 rounded-xl border px-2 py-0.5 text-caption font-semibold [overflow-wrap:anywhere] ${STATE_TONE[state] ?? OTHER_TONE}`}
    >
      {Icon && <Icon className="w-3.5 h-3.5 shrink-0 mt-px" aria-hidden="true" />}
      <span>{word}</span>
    </span>
  );
};

const Legend: React.FC<{ lines: LegendLine[] }> = ({ lines }) => (
  <dl data-testid="starship-components-legend" className="grid grid-cols-1 sm:grid-cols-[minmax(0,13rem)_minmax(0,1fr)] gap-x-4 gap-y-1.5 text-xs">
    {lines.map((line) => (
      <React.Fragment key={line.state}>
        <dt>
          <ComponentStateChip state={line.state} word={line.word} />
        </dt>
        <dd className="text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">{line.meaning}</dd>
      </React.Fragment>
    ))}
  </dl>
);

/** Starfish's captain calls: every YR locus it called, none chosen as the captain; or why there is none to list. */
export const CaptainCalls: React.FC<{ view: CaptainCallsView }> = ({ view }) => {
  if (view.state === 'none') return <p data-testid="starship-captain-calls-none" className={NOTE_CLASS}>{view.note}</p>;
  return (
    <div className="space-y-1.5" data-testid="starship-captain-calls">
      <p className="text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">{view.note}</p>
      <ul className="list-disc pl-5 space-y-1 text-xs text-slate-800 dark:text-slate-200">
        {view.calls.map((call) => (
          <li key={call.id} className="[overflow-wrap:anywhere]">
            <span className="font-mono font-semibold text-slate-900 dark:text-slate-100">{call.gene}</span> ({call.place}): captain family{' '}
            <span className="font-mono font-semibold text-slate-900 dark:text-slate-100">{call.family}</span>
            {call.score !== null && <>, {call.score}</>}; state: <span className="font-semibold">{call.stateWord}</span>
          </li>
        ))}
      </ul>
    </div>
  );
};

const Profiles: React.FC<{ row: ComponentRow }> = ({ row }) => {
  if (row.profiles.length === 0) return <div className="text-slate-700 dark:text-slate-300">The record lists no profile.</div>;
  return (
    <ul className="space-y-1">
      {row.profiles.map((profile, index) => (
        <li key={`${profile.source}-${profile.name}-${index}`} className="[overflow-wrap:anywhere]">
          <span className="font-mono font-semibold text-slate-900 dark:text-slate-100">{profile.name}</span>
          {profile.accession && <span className="font-mono text-slate-700 dark:text-slate-300"> ({profile.accession})</span>}
          <div className="text-caption text-slate-700 dark:text-slate-300">
            {profile.source}
            {profile.domains && `, ${profile.domains}`}: {profile.score}, {profile.evalue}
          </div>
        </li>
      ))}
    </ul>
  );
};

const Coverage: React.FC<{ row: ComponentRow }> = ({ row }) =>
  row.coverage.state === 'value' ? (
    <div className="[overflow-wrap:anywhere]">
      <span className="font-mono font-semibold text-slate-900 dark:text-slate-100">{row.coverage.percent}</span> of {row.coverage.profile}
      <div className="text-caption text-slate-700 dark:text-slate-300">{row.coverage.floor}</div>
    </div>
  ) : (
    <div className="text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">{row.coverage.note}</div>
  );

const Captain: React.FC<{ row: ComponentRow }> = ({ row }) => {
  if (row.captain === null) return <div className="text-slate-700 dark:text-slate-300">Not a YR family: no captain call.</div>;
  return (
    <div className="[overflow-wrap:anywhere]">
      <span className="font-semibold text-slate-900 dark:text-slate-100">{row.captain.words}</span>
      {row.captain.family !== null && (
        <div className="text-caption text-slate-800 dark:text-slate-200">
          captain family <span className="font-mono font-semibold">{row.captain.family}</span>
          {row.captain.score !== null && <>, {row.captain.score}</>}
        </div>
      )}
    </div>
  );
};

/** Why the state is what it is: the report's own reasons, the called lesions and, when the run made no lesion calls, that. */
const WhyCell: React.FC<{ row: ComponentRow }> = ({ row }) => (
  <div className="space-y-1.5">
    {row.noReason && <p className="text-caption text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">{row.noReason}</p>}
    {row.lesionsNote && <p className="text-caption text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">{row.lesionsNote}</p>}
    {row.lesions.length > 0 && (
      <ul className="list-disc pl-4 space-y-0.5 text-caption text-slate-800 dark:text-slate-200" data-testid="starship-component-lesions">
        {row.lesions.map((lesion, index) => (
          <li key={`${lesion.call}-${lesion.signal}-${lesion.site}-${index}`} className="[overflow-wrap:anywhere]">
            {lesion.call && <span className="font-mono font-semibold">{lesion.call}: </span>}
            {lesion.signal} at <span className="font-mono">{lesion.site}</span>, {lesion.where} ({lesion.alignments})
          </li>
        ))}
      </ul>
    )}
    {row.reasons.length > 0 &&
      (row.lesions.length > 1 ? (
        <details className="text-caption text-slate-800 dark:text-slate-200">
          <summary className={`cursor-pointer font-semibold rounded px-0.5 ${RING}`}>The report&apos;s reasons ({row.reasons.length})</summary>
          <ul className="list-disc pl-4 mt-1 space-y-0.5" data-testid="starship-component-reasons">
            {row.reasons.map((reason, index) => (
              <li key={index} className="[overflow-wrap:anywhere]">
                {reason}
              </li>
            ))}
          </ul>
        </details>
      ) : (
        <ul className="list-disc pl-4 space-y-0.5 text-caption text-slate-800 dark:text-slate-200" data-testid="starship-component-reasons">
          {row.reasons.map((reason, index) => (
            <li key={index} className="[overflow-wrap:anywhere]">
              {reason}
            </li>
          ))}
        </ul>
      ))}
  </div>
);

const ComponentsTable: React.FC<{ rows: ComponentRow[] }> = ({ rows }) => (
  <div
    role="region"
    aria-label="Starship components of the sequence: family, gene, profiles, domain coverage, captain call and state (scrolls on a narrow screen)"
    tabIndex={0}
    className={SCROLLER}
  >
    <table className="w-full min-w-[60rem] text-left text-xs border-collapse" data-testid="starship-components-table">
      <caption className="sr-only">
        The Starship components of this sequence: each locus of one of starfish&apos;s six gene families with its gene, the profiles that hit it, the share of the family profile the
        gene&apos;s protein covers, starfish&apos;s captain call for a YR locus and the state of the gene
      </caption>
      <thead>
        <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-400 font-semibold uppercase tracking-wider text-caption">
          <th scope="col" className="py-2 pr-3">Component, family and state</th>
          <th scope="col" className="py-2 pr-3">Gene and place</th>
          <th scope="col" className="py-2 pr-3">Profiles</th>
          <th scope="col" className="py-2 pr-3">Family profile covered</th>
          <th scope="col" className="py-2 pr-3">Captain call</th>
          <th scope="col" className="py-2">Why this state</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 align-top">
        {rows.map((row) => (
          <tr key={row.id} data-testid="starship-component-row" data-family={row.family}>
            <th scope="row" className="py-2 pr-3 text-left font-normal min-w-[11rem] [overflow-wrap:anywhere]">
              <span className="font-mono font-semibold text-slate-900 dark:text-slate-100">{row.id}</span>
              <div className="text-slate-800 dark:text-slate-200">{row.familyWord}</div>
              <div className="mt-1">
                <ComponentStateChip state={row.state} word={row.stateWord} />
              </div>
            </th>
            <td className="py-2 pr-3 min-w-[12rem] [overflow-wrap:anywhere]">
              <span className={`font-mono ${row.gene === null ? 'text-slate-800 dark:text-slate-200' : 'font-semibold text-slate-900 dark:text-slate-100'}`}>{row.geneWords}</span>
              <div className="text-caption text-slate-700 dark:text-slate-300">{row.locus}</div>
              {row.genePlace && <div className="text-caption text-slate-700 dark:text-slate-300">{row.genePlace}</div>}
            </td>
            <td className="py-2 pr-3 min-w-[13rem] text-slate-800 dark:text-slate-200">
              <Profiles row={row} />
            </td>
            <td className="py-2 pr-3 min-w-[9rem] text-slate-800 dark:text-slate-200">
              <Coverage row={row} />
            </td>
            <td className="py-2 pr-3 min-w-[10rem] text-slate-800 dark:text-slate-200">
              <Captain row={row} />
            </td>
            <td className="py-2 min-w-[18rem]">
              <WhyCell row={row} />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  </div>
);

/** The whole section: the states line, the captain calls, the table and the legend of the four states. */
export const StarshipComponentsSection: React.FC<{ view: StarshipComponentsView }> = ({ view }) => {
  if (view.state !== 'rows') {
    return (
      <p data-testid={view.state === 'none' ? 'starship-components-none' : 'starship-components-not-recorded'} className={NOTE_CLASS}>
        {view.note}
      </p>
    );
  }
  return (
    <div className="space-y-4" data-testid="starship-components">
      <p className="text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">{view.intro}</p>

      <div className="space-y-1" data-testid="starship-components-summary">
        <p className="text-sm font-bold text-slate-900 dark:text-white">{view.total}</p>
        <ul className="list-disc pl-5 text-xs text-slate-800 dark:text-slate-200 space-y-0.5">
          {view.byFamily.map((family) => (
            <li key={family.family} className="[overflow-wrap:anywhere]">
              {family.familyWord}: <span className="font-mono font-semibold">{family.parts}</span>
            </li>
          ))}
        </ul>
        {view.noLocus && <p className="text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">{view.noLocus}</p>}
        {view.skipped && (
          <p role="alert" className="text-xs text-amber-900 dark:text-amber-200 [overflow-wrap:anywhere]">
            {view.skipped}
          </p>
        )}
      </div>

      <div className="space-y-1.5">
        <h4 className="text-xs font-bold text-slate-900 dark:text-white">Starfish captain calls</h4>
        <CaptainCalls view={view.captains} />
      </div>

      <ComponentsTable rows={view.rows} />

      <div className="space-y-1.5">
        <h4 className="text-xs font-bold text-slate-900 dark:text-white">What the states mean</h4>
        <Legend lines={view.legend} />
        <p className="text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]" data-testid="starship-components-name-note">
          {view.nameNote}
        </p>
      </div>
    </div>
  );
};
