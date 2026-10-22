import React, { useId, useMemo, useState } from 'react';
import { ChevronDown, ChevronRight, Ruler } from 'lucide-react';
import type { ConsolidatedBGC, GeneFeature } from '../../types/bgc';
import {
  ANTISMASH_WORDS,
  CASSIS_PL_WORDS,
  cassisBoundaries,
  type AnchorGroupView,
  type CassisEntryView,
  type CassisImplementation,
} from '../../utils/cassisBoundaries';

/**
 * A BGC's CASSIS boundary evidence (T318, the user's choice of 2026-10-22): a collapsible card between the track card and the tab strip,
 * drawn only when the BGC has the list (`ConsolidatedBGC.cassis_boundary_evidence`). It starts collapsed with its one-line counts; open,
 * it shows each anchor gene's kept predictions with a span strip on the BGC's common axis, antiSMASH's own CASSIS as a solid bar and
 * `cassis.pl` as a dashed outline, each also told in words, and the predictions a record set aside behind a disclosure per anchor.
 *
 * Every word is the record's, or one of the fixed sentences `utils/cassisBoundaries.ts` pins to the data dictionary (that module is the
 * one reader of the list: nothing here reads a record field, T125). The two implementations record different numbers, so a detail sits
 * under its own caption and there is no shared score column. Boundary evidence only: the card adds no tool to the tier and moves no
 * border.
 */

const CHIP_BASE = 'inline-block max-w-full rounded-xl border-2 px-2 py-0.5 text-caption font-semibold';
/** The chip and the bar of each implementation: solid for antiSMASH's own CASSIS, dashed for cassis.pl (the words say it too). */
const CHIP: Readonly<Record<CassisImplementation, string>> = {
  antismash: `${CHIP_BASE} border-solid border-cyan-700 dark:border-cyan-400 bg-cyan-50 dark:bg-cyan-950/40 text-cyan-900 dark:text-cyan-200`,
  cassis_pl: `${CHIP_BASE} border-dashed border-rose-700 dark:border-rose-400 bg-rose-50 dark:bg-rose-950/40 text-rose-900 dark:text-rose-200`,
  other: `${CHIP_BASE} border-solid border-slate-500 dark:border-slate-400 bg-slate-50 dark:bg-dark-950/60 text-slate-800 dark:text-slate-200`,
};
const BAR_BASE = 'absolute inset-y-0 min-w-[8px] rounded-sm';
const BAR: Readonly<Record<CassisImplementation, string>> = {
  antismash: `${BAR_BASE} bg-cyan-700 dark:bg-cyan-400`,
  cassis_pl: `${BAR_BASE} border-2 border-dashed border-rose-700 dark:border-rose-400`,
  other: `${BAR_BASE} bg-slate-600 dark:bg-slate-300`,
};
const TRACK = 'relative h-4 w-full overflow-hidden rounded border border-slate-500 dark:border-slate-400 bg-slate-100 dark:bg-dark-950';

/** The strip of one prediction on the common axis: HTML, percent widths; `role="img"` named by the same numbers in words. */
const Strip: React.FC<{ entry: CassisEntryView }> = ({ entry }) => (
  <div role="img" aria-label={entry.stripLabel} data-testid="cassis-strip" className={TRACK}>
    <span
      aria-hidden="true"
      className={BAR[entry.implementation]}
      style={{ left: `${entry.strip.leftPct}%`, width: `${entry.strip.widthPct}%` }}
    />
  </div>
);

/** The span, its length kept on one line so it never breaks inside its parentheses. */
const Span: React.FC<{ entry: CassisEntryView }> = ({ entry }) => (
  <span className="[overflow-wrap:anywhere]">
    {entry.rangeWords} <span className="whitespace-nowrap">({entry.lengthWords})</span>
  </span>
);

const ImplementationChip: React.FC<{ entry: CassisEntryView }> = ({ entry }) => (
  <span className={`${CHIP[entry.implementation]} [overflow-wrap:anywhere]`} data-testid="cassis-implementation">
    {entry.implementationWords}
  </span>
);

const Toggle: React.FC<{
  open: boolean;
  controls: string;
  onToggle: () => void;
  children: React.ReactNode;
  ariaLabel?: string;
  testId?: string;
}> = ({ open, controls, onToggle, children, ariaLabel, testId }) => (
  <button
    type="button"
    aria-expanded={open}
    aria-controls={controls}
    aria-label={ariaLabel}
    data-testid={testId}
    onClick={onToggle}
    className="inline-flex min-h-6 items-center gap-1 px-2 py-0.5 rounded text-caption font-semibold bg-slate-100 dark:bg-dark-800 hover:bg-slate-200 dark:hover:bg-dark-700 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-slate-600 transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
  >
    <span className="[overflow-wrap:anywhere]">{children}</span>
    {open ? <ChevronDown className="w-3 h-3" aria-hidden="true" /> : <ChevronRight className="w-3 h-3" aria-hidden="true" />}
  </button>
);

/** What the tool wrote beyond the span, each value under the caption of the record's own key or the dictionary's words. */
const EntryDetails: React.FC<{ entry: CassisEntryView; id: string }> = ({ entry, id }) => {
  const rows = [
    ...(entry.note !== null ? [{ caption: 'note (as antiSMASH wrote it)', value: entry.note }] : []),
    ...entry.details,
  ];
  return (
    <div id={id} data-testid="cassis-entry-details" className="space-y-1 text-xs text-slate-700 dark:text-slate-300">
      {rows.length === 0 ? (
        <p>No further value is recorded for this prediction.</p>
      ) : (
        <dl className="grid gap-x-4 gap-y-1.5 sm:grid-cols-2">
          {rows.map((row) => (
            <div key={row.caption} className="min-w-0">
              <dt className="font-semibold text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">{row.caption}</dt>
              <dd className="font-mono text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">{row.value}</dd>
            </div>
          ))}
        </dl>
      )}
    </div>
  );
};

const StatusList: React.FC<{ statuses: string[] }> = ({ statuses }) => (
  <ul className="list-none space-y-0.5 text-xs text-slate-700 dark:text-slate-300" data-testid="cassis-status">
    {statuses.map((status) => (
      <li key={status} className="[overflow-wrap:anywhere]">
        {status}
      </li>
    ))}
  </ul>
);

const detailsName = (entry: CassisEntryView) =>
  `Details of the ${entry.implementationWords} prediction for ${entry.anchor}, ${entry.spanWords}: toggle its note and what the tool recorded`;

/** One kept prediction: implementation, strip, span, borders, genes, what happened to it, and its details behind a button. */
const EntryBlock: React.FC<{ entry: CassisEntryView; idPrefix: string }> = ({ entry, idPrefix }) => {
  const [open, setOpen] = useState(false);
  const detailsId = `${idPrefix}-${entry.id}`;
  return (
    <article
      data-testid="cassis-entry"
      className="rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-dark-950/60 p-3 space-y-2"
    >
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <ImplementationChip entry={entry} />
        <code className="min-w-0 font-mono text-caption text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]">{entry.method}</code>
      </div>
      <Strip entry={entry} />
      <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-0.5 text-xs">
        <dt className="font-semibold text-slate-700 dark:text-slate-300">Span</dt>
        <dd className="font-mono text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
          <Span entry={entry} />
        </dd>
        <dt className="font-semibold text-slate-700 dark:text-slate-300">Border genes</dt>
        <dd className="font-mono text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
          {entry.firstGene} .. {entry.lastGene}
        </dd>
        <dt className="font-semibold text-slate-700 dark:text-slate-300">Genes</dt>
        <dd className="font-mono text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">{entry.genesWords}</dd>
      </dl>
      <StatusList statuses={entry.statuses} />
      <Toggle open={open} controls={detailsId} onToggle={() => setOpen(!open)} ariaLabel={detailsName(entry)}>
        Details
      </Toggle>
      {open && <EntryDetails entry={entry} id={detailsId} />}
    </article>
  );
};

/** The predictions a record set aside for one anchor: a table in a labelled scroll region; each row's details open below it. */
const SetAsideTable: React.FC<{ group: AnchorGroupView; idPrefix: string }> = ({ group, idPrefix }) => {
  const [openRows, setOpenRows] = useState<ReadonlySet<string>>(new Set());
  const toggle = (id: string) =>
    setOpenRows((previous) => {
      const next = new Set(previous);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  return (
    <>
      <div
        role="region"
        aria-label={`Other predictions for ${group.anchor}: implementation, span, border genes, gene count, strip and what happened to each (scrolls on a narrow screen)`}
        tabIndex={0}
        className="max-h-96 overflow-auto rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-1 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
      >
        <table className="w-full min-w-[66rem] text-left text-xs border-collapse" data-testid="cassis-set-aside-table">
          <caption className="sr-only [overflow-wrap:anywhere]">
            {group.setAsideWords}: the implementation that made each, its span, its border genes, its gene count, a strip on the common axis and what happened to it
          </caption>
          <thead>
            <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-400 font-semibold uppercase tracking-wider text-caption">
              <th scope="col" className="py-2 pr-3">Prediction</th>
              <th scope="col" className="py-2 pr-3">Span</th>
              <th scope="col" className="py-2 pr-3">Border genes</th>
              <th scope="col" className="py-2 pr-3 whitespace-nowrap">Genes</th>
              <th scope="col" className="py-2 pr-3">On the axis</th>
              <th scope="col" className="py-2">What happened to it</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
            {group.setAside.map((entry) => {
              const detailsId = `${idPrefix}-${entry.id}`;
              return (
                <tr key={entry.id} className="align-top" data-testid="cassis-set-aside-row">
                  <th scope="row" className="py-2.5 pr-3 text-left font-normal min-w-[18rem]">
                    {/* the button is in the first column, so it is on screen when the table is scrolled to its left edge on a phone */}
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                      <ImplementationChip entry={entry} />
                      <Toggle open={openRows.has(entry.id)} controls={detailsId} onToggle={() => toggle(entry.id)} ariaLabel={detailsName(entry)}>
                        Details
                      </Toggle>
                    </div>
                    <div className="mt-1 font-mono text-caption text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]">{entry.method}</div>
                  </th>
                  <td className="py-2.5 pr-3 min-w-[11rem] font-mono text-slate-800 dark:text-slate-200">
                    <Span entry={entry} />
                  </td>
                  <td className="py-2.5 pr-3 min-w-[8.5rem] font-mono text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
                    {entry.firstGene} .. {entry.lastGene}
                  </td>
                  <td className="py-2.5 pr-3 min-w-[4rem] whitespace-nowrap font-mono text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">{entry.genesWords}</td>
                  <td className="py-2.5 pr-3 min-w-[11rem]">
                    <Strip entry={entry} />
                  </td>
                  <td className="py-2.5 min-w-[16rem]">
                    <StatusList statuses={entry.statuses} />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {/* A row's details open below the table, not inside its scroll region: a row that spans a table that scrolls sideways is as wide as the table. */}
      {group.setAside.map(
        (entry) =>
          openRows.has(entry.id) && (
            <div
              key={entry.id}
              className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-dark-950/60 p-3 space-y-2"
            >
              <h5 className="text-xs font-bold text-slate-800 dark:text-slate-100 [overflow-wrap:anywhere]">
                Details of the {entry.implementationWords} prediction <span className="font-mono">{entry.spanWords}</span>
              </h5>
              <EntryDetails entry={entry} id={`${idPrefix}-${entry.id}`} />
            </div>
          ),
      )}
    </>
  );
};

/** One anchor gene: its kept predictions, what the two implementations say about its borders, and the predictions set aside. */
const AnchorGroup: React.FC<{ group: AnchorGroupView; gene: GeneFeature | undefined; onSelectGene?: (gene: GeneFeature) => void; idPrefix: string }> = ({
  group,
  gene,
  onSelectGene,
  idPrefix,
}) => {
  const [open, setOpen] = useState(false);
  const headingId = `${idPrefix}-heading`;
  const tableId = `${idPrefix}-aside`;
  return (
    <section
      aria-labelledby={headingId}
      data-testid="cassis-anchor"
      className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-dark-900 p-3 sm:p-4 space-y-3"
    >
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <h4 id={headingId} className="min-w-0 text-xs font-bold text-slate-800 dark:text-slate-100 [overflow-wrap:anywhere]">
          Anchor gene{' '}
          {gene && onSelectGene ? (
            <button
              type="button"
              onClick={() => onSelectGene(gene)}
              title="Open this gene in the gene panel"
              className="inline-flex items-center min-h-6 px-1 -mx-1 rounded-sm font-mono font-bold underline underline-offset-2 text-cyan-800 hover:text-cyan-950 dark:text-cyan-300 dark:hover:text-cyan-200 cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
            >
              {group.anchor}
            </button>
          ) : (
            <span className="font-mono">{group.anchor}</span>
          )}
        </h4>
        <span className="text-caption text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]">{group.countsWords}</span>
      </div>

      {group.shown.length > 0 && (
        <ul className="list-none space-y-3">
          {group.shown.map((entry) => (
            <li key={entry.id}>
              <EntryBlock entry={entry} idPrefix={idPrefix} />
            </li>
          ))}
        </ul>
      )}

      {group.borders !== null && (
        <p role="note" data-testid="cassis-borders" className="text-xs font-semibold text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
          {group.borders}
        </p>
      )}

      {group.setAsideWords !== null && (
        <div className="space-y-2 [overflow-wrap:anywhere]">
          <Toggle open={open} controls={tableId} onToggle={() => setOpen(!open)} testId="cassis-set-aside-toggle">
            {group.setAsideWords}
          </Toggle>
          {group.setAsideBreakdown !== null && (
            <p className="text-caption text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]">{group.setAsideBreakdown}</p>
          )}
          {open && (
            <div id={tableId} className="space-y-2">
              <SetAsideTable group={group} idPrefix={`${idPrefix}-d`} />
            </div>
          )}
        </div>
      )}
    </section>
  );
};

interface CassisBoundariesCardProps {
  bgc: ConsolidatedBGC;
  /** Opens a gene of the BGC in the page's gene panel (the page's own gene selection, the one a click on the track makes). */
  onSelectGene?: (gene: GeneFeature) => void;
}

export const CassisBoundariesCard: React.FC<CassisBoundariesCardProps> = ({ bgc, onSelectGene }) => {
  const view = useMemo(() => cassisBoundaries(bgc), [bgc]);
  const [open, setOpen] = useState(false);
  const uid = useId();
  if (view === null) return null;
  const headingId = `${uid}-heading`;
  const bodyId = `${uid}-body`;

  return (
    <section
      aria-labelledby={headingId}
      data-testid="cassis-boundaries-card"
      className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 shadow-sm [overflow-wrap:anywhere]"
    >
      <h3 id={headingId} className="text-sm">
        <button
          type="button"
          aria-expanded={open}
          aria-controls={bodyId}
          onClick={() => setOpen(!open)}
          data-testid="cassis-boundaries-toggle"
          className="flex w-full items-start gap-2 rounded-2xl px-4 py-3 sm:px-6 text-left cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
        >
          {open ? (
            <ChevronDown className="mt-0.5 w-4 h-4 shrink-0 text-slate-700 dark:text-slate-300" aria-hidden="true" />
          ) : (
            <ChevronRight className="mt-0.5 w-4 h-4 shrink-0 text-slate-700 dark:text-slate-300" aria-hidden="true" />
          )}
          <Ruler className="mt-0.5 w-4 h-4 shrink-0 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
          <span className="min-w-0 [overflow-wrap:anywhere]">
            <span className="font-bold text-slate-800 dark:text-slate-100">CASSIS boundaries</span>
            <span className="font-medium text-slate-700 dark:text-slate-300">: {view.summary}</span>
          </span>
        </button>
      </h3>

      {open && (
        <div id={bodyId} className="space-y-4 border-t border-slate-200 dark:border-slate-800 px-4 py-4 sm:px-6">
          <div className="space-y-2 text-xs text-slate-700 dark:text-slate-300">
            <p data-testid="cassis-intro" className="[overflow-wrap:anywhere]">
              {view.intro}
            </p>
            <p className="[overflow-wrap:anywhere]">
              <span className="font-semibold">Axis of the strips:</span> <span className="font-mono">{view.axis.words}</span>, left to right.
              {view.axis.note !== null && <> {view.axis.note}</>}
            </p>
            <ul className="flex flex-wrap items-center gap-x-4 gap-y-1 list-none" aria-label="Legend of the strips">
              {view.antismash > 0 && (
                <li className="flex items-center gap-2">
                  <span aria-hidden="true" className="inline-block h-3 w-8 shrink-0 rounded-sm bg-cyan-700 dark:bg-cyan-400" />
                  <span>Solid bar: {ANTISMASH_WORDS}</span>
                </li>
              )}
              {view.cassisPl > 0 && (
                <li className="flex items-center gap-2">
                  <span aria-hidden="true" className="inline-block h-3 w-8 shrink-0 rounded-sm border-2 border-dashed border-rose-700 dark:border-rose-400" />
                  <span>Dashed outline: {CASSIS_PL_WORDS}</span>
                </li>
              )}
            </ul>
            {view.unreadableWords !== null && <p className="[overflow-wrap:anywhere]">{view.unreadableWords}</p>}
          </div>

          <div className="space-y-3">
            {view.groups.map((group, index) => (
              <AnchorGroup
                key={group.anchor}
                group={group}
                gene={bgc.genes.find((candidate) => candidate.locus_tag === group.anchor)}
                onSelectGene={onSelectGene}
                idPrefix={`${uid}-a${index}`}
              />
            ))}
          </div>
        </div>
      )}
    </section>
  );
};
