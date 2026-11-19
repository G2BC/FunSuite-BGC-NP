import React from 'react';
import { formatCount } from '../../../utils/chartGeometry';
import { CURATION_WORDS } from '../../../utils/genePrediction';
import type { GeneSupportRow, GeneSupportView, SupportGridColumn } from '../../../utils/genePrediction';
import { ALIGNMENT_STEPS, CURATION_TONES, geneSupportWords, supportModel } from '../../../utils/supportFigure';
import type { SupportRow } from '../../../utils/supportFigure';
import { ChartKeys } from '../charts/ChartKeys';
import { ChartScroller } from '../charts/ChartScroller';

type Recorded = Extract<GeneSupportView, { state: 'recorded' }>;

/** The tone of a cell of the figure: a mark drawn on the card, outlined so it holds 3:1 in either theme. */
const CELL = 'min-w-0 flex-1 basis-0 rounded-sm';
/** A cell with nothing in it is the card's own ground, outlined by a light line: it is background, not an object. */
const EMPTY = 'bg-slate-100 shadow-[inset_0_0_0_1px_var(--dv-line)] dark:bg-dark-800';
const ALIGNMENT_VAR: Readonly<Record<number, string>> = { 1: 'var(--dv-aln-1)', 2: 'var(--dv-aln-2)', 3: 'var(--dv-aln-3)' };

const COLUMN_WORDS: Readonly<Record<SupportGridColumn, string>> = { none: 'None', some: '1 or more', not_recorded: 'Not recorded' };

/** The three figures above the matrix: the genes of each verdict. A figure of 0 is not drawn for "not assessed" (the verdict a report that records every count never gives). */
const Stats: React.FC<{ view: Recorded }> = ({ view }) => (
  <ul className="m-0 mb-2 flex list-none flex-wrap gap-x-2.5 gap-y-1.5 p-0 text-xs text-slate-600 dark:text-slate-400">
    <li title="One predictor proposed the model, and no intact protein alignment and no host-genome model supports it" className="inline-flex items-baseline gap-1.5 rounded-md border border-slate-300 border-l-[5px] border-l-rose-600 py-px pl-2 pr-3 dark:border-slate-700 dark:border-l-rose-400">
      <b className="text-sm font-semibold text-slate-900 dark:text-slate-100">{formatCount(view.weak)}</b> weak
    </li>
    <li title="An intact protein alignment, two or more predictors or a host-genome model; or a model no predictor proposed" className="inline-flex items-baseline gap-1.5 rounded-md border border-slate-300 border-l-[5px] border-l-[var(--dv-bar)] py-px pl-2 pr-3 dark:border-slate-700">
      <b className="text-sm font-semibold text-slate-900 dark:text-slate-100">{formatCount(view.notWeak)}</b> not weak
    </li>
    {view.notAssessed > 0 && (
      <li title="The report records no alignment count for the gene: not assessed, never weak" className="inline-flex items-baseline gap-1.5 rounded-md border border-slate-300 border-l-[5px] border-l-slate-500 py-px pl-2 pr-3 dark:border-slate-700 dark:border-l-slate-400">
        <b className="text-sm font-semibold text-slate-900 dark:text-slate-100">{formatCount(view.notAssessed)}</b> not assessed
      </li>
    )}
  </ul>
);

/** One row of the matrix: its name, then one cell for each kept gene, the weakest at the left. */
const Row: React.FC<{ row: SupportRow; said: readonly string[] }> = ({ row, said }) => {
  if (row.kind === 'gap') return <span className="col-span-full h-[3px]" aria-hidden="true" />;
  const name = (
    <span className="overflow-hidden text-ellipsis whitespace-nowrap text-caption text-slate-600 dark:text-slate-400 max-[699px]:whitespace-normal max-[699px]:leading-[1.15]" title={row.name}>
      {row.name}
    </span>
  );
  const frame = 'flex h-[13px] min-w-0 items-stretch gap-px';
  switch (row.kind) {
    case 'verdict':
      return (
        <>
          {name}
          <div className="flex h-[22px] min-w-0 items-end gap-px">
            {row.cells.map((cell, i) => (
              <i
                key={i}
                title={said[i]}
                className={`${CELL} ${cell === 'weak' ? 'h-full bg-rose-600 dark:bg-rose-400' : cell === 'na' ? 'dv-hatch-na h-full' : 'h-[5px]'}`}
                style={cell === 'ok' ? { background: 'color-mix(in srgb, var(--dv-bar) 45%, var(--dv-surface))' } : undefined}
              />
            ))}
          </div>
        </>
      );
    case 'steps':
      return (
        <>
          {name}
          <div className="flex h-9 min-w-0 items-end gap-px border-b border-slate-500 dark:border-slate-400">
            {row.cells.map((cell, i) =>
              cell === null ? (
                <i key={i} title={said[i]} className={`${CELL} dv-hatch-na h-full`} />
              ) : (
                <i key={i} title={said[i]} className={`${CELL} rounded-b-none ${cell.zero ? 'h-0.5 bg-slate-500 dark:bg-slate-400' : ''}`} style={cell.zero ? undefined : { height: `${cell.height}%`, background: 'var(--dv-bar)' }} />
              ),
            )}
          </div>
        </>
      );
    case 'dots':
      return (
        <>
          {name}
          <div className={frame}>
            {row.cells.map((on, i) => (
              <i key={i} className={`${CELL} ${on ? 'dv-edge' : EMPTY}`} style={on ? { background: 'var(--dv-bar)' } : undefined} />
            ))}
          </div>
        </>
      );
    case 'alignments':
      return (
        <>
          {name}
          <div className={frame}>
            {row.cells.map((cell, i) => (
              <i key={i} className={`${CELL} ${cell === 'na' ? 'dv-hatch-na' : cell === null ? EMPTY : 'dv-edge'}`} style={typeof cell === 'number' ? { background: ALIGNMENT_VAR[cell] } : undefined} />
            ))}
          </div>
        </>
      );
    case 'marks':
      return (
        <>
          {name}
          <div className={frame}>
            {row.cells.map((tone, i) => (
              <i key={i} className={`${CELL} ${tone === null ? EMPTY : 'dv-edge'}`} style={tone === null ? undefined : { background: tone }} />
            ))}
          </div>
        </>
      );
  }
};

/** The same genes counted on the two axes of the rule: predictors agreeing (rows) against intact protein alignments (columns). The weak genes are the red cell. */
const Grid: React.FC<{ view: Recorded }> = ({ view }) => {
  const { columns, rows, largestCell } = view.grid;
  return (
    <div className="max-w-full min-[1100px]:max-w-none">
      <table className="w-full table-fixed border-separate border-spacing-0.5 text-caption">
        <caption className="pb-1.5 text-left text-caption leading-[1.35] text-slate-600 dark:text-slate-400">Kept genes by predictors agreeing (rows) and by intact protein alignments (columns)</caption>
        <thead>
          <tr>
            <td className="w-[22px]" />
            {columns.map((column) => (
              <th key={column} scope="col" className="pb-[3px] text-center align-bottom text-caption font-medium leading-tight text-slate-900 dark:text-slate-100">
                {COLUMN_WORDS[column]}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.predictorsAgreeing ?? 'n/r'}>
              <th scope="row" className="w-[22px] pr-1.5 text-right font-mono text-caption font-medium text-slate-600 dark:text-slate-400">
                {row.predictorsAgreeing === null ? 'n/r' : row.predictorsAgreeing}
              </th>
              {row.cells.map((cell, i) => {
                if (cell.genes === 0) return <td key={columns[i]} className="h-6" />;
                const rest = cell.genes - cell.weak;
                const title = `${row.predictorsAgreeing === null ? 'predictor count not recorded' : `${row.predictorsAgreeing} predictor${row.predictorsAgreeing === 1 ? '' : 's'} agreeing`}, intact protein alignments ${COLUMN_WORDS[columns[i]].toLowerCase()}: ${cell.genes} gene${cell.genes === 1 ? '' : 's'}${cell.weak > 0 ? `, ${cell.weak} of them weak` : ''}`;
                const tone = cell.weak > 0 ? 'bg-rose-700 text-white dark:bg-rose-300 dark:text-slate-950 font-bold' : cell.genes / largestCell > 0.55 ? 'dv-heat-3' : 'dv-heat-1';
                return (
                  <td key={columns[i]} title={title} className={`dv-edge h-6 rounded-[3px] text-center font-mono font-medium leading-6 ${tone}`}>
                    {cell.weak > 0 && rest > 0 ? (
                      <>
                        {cell.weak}
                        <span className="font-normal" title="not weak: a host-genome model backs the gene">
                          {' '}
                          + {rest}
                        </span>
                      </>
                    ) : (
                      cell.genes
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};

/**
 * How each kept gene model is supported (T801; the function `support_figure` of `docs/redesign/tools/build_sections.py`, rule GP-18; T790's `gene_support`): the three figures, one column for each
 * gene with the weakest at the left, and the same genes counted on the two axes of the rule beside it. The producer's facts and verdict are drawn as they are (`utils/supportFigure.ts` decides
 * the rows); a count the report does not record is a hatched cell, never an empty one. The matrix is one image named by its figures, and the grid is a real table, so every count is text.
 */
export const SupportFigure: React.FC<{ view: Recorded; hostUsed: boolean }> = ({ view, hostUsed }) => {
  const model = supportModel(view, hostUsed);
  const labelOf = new Map(view.predictors.map((p) => [p.tool, p.label]));
  const said = view.genes.map((gene: GeneSupportRow) => geneSupportWords(gene, labelOf, CURATION_WORDS));
  const name = `${view.total} kept genes, the weakest at the left, one column for each gene: ${view.weak} weak, ${view.notWeak} not weak${view.notAssessed > 0 ? `, ${view.notAssessed} not assessed` : ''}`;
  const keys = [
    {
      group: 'Gene model',
      items: [{ label: 'weak', tone: '#e11d48' }, ...(model.anyNotAssessed ? [{ label: 'not assessed', tone: 'repeating-linear-gradient(135deg, var(--dv-tone-2) 0 2px, var(--dv-surface) 2px 5px)' }] : [])],
    },
    {
      group: 'Intact protein alignments',
      items: [
        ...ALIGNMENT_STEPS.filter((s) => model.shades.includes(s.step)).map((s) => ({ label: s.words, tone: ALIGNMENT_VAR[s.step] })),
        ...(model.anyNotRecorded ? [{ label: 'count not recorded', tone: 'repeating-linear-gradient(135deg, var(--dv-tone-2) 0 2px, var(--dv-surface) 2px 5px)' }] : []),
      ],
    },
    { group: 'Curation', items: model.curations.map((kind) => ({ label: CURATION_WORDS[kind] ?? kind, tone: CURATION_TONES[kind] })) },
  ].filter((entry) => entry.items.length > 0);
  return (
    <div>
      <Stats view={view} />
      <div className="grid items-start gap-x-[22px] gap-y-2.5 min-[1100px]:grid-cols-[minmax(0,1fr)_218px]">
        <ChartScroller label="How the kept gene models are supported">
          <div role="img" aria-label={name} className="grid grid-cols-[128px_minmax(0,1fr)] items-center gap-x-2.5 gap-y-0.5 min-[700px]:grid-cols-[206px_minmax(0,1fr)]">
            {model.rows.map((row, i) => (
              <Row key={i} row={row} said={said} />
            ))}
          </div>
        </ChartScroller>
        <Grid view={view} />
      </div>
      {keys.map((entry) => (
        <div key={entry.group} className="mt-2 flex flex-wrap items-baseline gap-x-3.5 text-caption text-slate-600 dark:text-slate-400">
          <b className="font-semibold text-slate-900 dark:text-slate-100">{entry.group}</b>
          <ChartKeys keys={entry.items} label={`Key: ${entry.group}`} className="!mt-0" />
        </div>
      ))}
    </div>
  );
};
