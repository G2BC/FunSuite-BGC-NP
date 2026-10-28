import React, { useEffect, useRef, useState } from 'react';
import { Sparkles, Dna, Info, ChevronDown, ChevronRight, Activity } from 'lucide-react';
import { ADomainFeature } from '../../types/bgc';
import {
  FIRST_DRAWABLE_NO_REASON,
  FIRST_DRAWABLE_REASON_LABEL,
  FirstDrawableNotes,
  noteFor,
} from '../../utils/firstDrawableCall';
import { NO_CALL, hasCall, noCallReasons } from '../../utils/domainCalls';
import { DRAWN_NONE_DRAWABLE, DRAWN_NOT_DRAWN, IMPLAUSIBLE_WORDS, type DomainSelectionView, domainSelection, tableSelection } from '../../utils/substrateSelection';

// Both selection props are required (T175): the page owns the one selected domain and shares it with the assembly ribbon, so a
// caller that forgets them fails the type check instead of drawing rows that look clickable and do nothing.
interface CatalyticDomainTableProps {
  domains: ADomainFeature[];
  /** The selected domain's id (the page's one selection, shared with `AssemblyRibbon`), or null. */
  selectedDomainId: string | null;
  onSelectDomain: (domain: ADomainFeature) => void;
  /**
   * The A domains whose module of the structure took the first call RAIChU can draw and not the tool's top call, which is the call
   * this table lists (`firstDrawableCalls`, T239; an empty map for a record that has none). Required, like `noEngine`.
   */
  firstDrawable: FirstDrawableNotes;
}

// T453: the cells of an A domain whose record carries the substrate selection (`utils/substrateSelection.ts` is the one reader of it).
const ImplausibleMarker: React.FC = () => (
  <span
    title={IMPLAUSIBLE_WORDS}
    className="ml-1.5 px-1.5 py-0.5 rounded border border-amber-700 dark:border-amber-500 bg-amber-50 dark:bg-amber-950/30 font-sans text-caption font-semibold text-amber-900 dark:text-amber-200"
  >
    Review: not met in fungi
    <span className="sr-only"> ({IMPLAUSIBLE_WORDS})</span>
  </span>
);

const CalledCell: React.FC<{ view: DomainSelectionView; reasons: string[] }> = ({ view, reasons }) =>
  view.called === null ? (
    <span className="font-sans text-xs font-semibold text-slate-700 dark:text-slate-300" title={reasons.join('; ') || undefined}>
      {NO_CALL}
      {reasons.length > 0 && <span className="sr-only">: {reasons.join('; ')}</span>}
    </span>
  ) : (
    <>
      {view.called.substrate}{' '}
      <span className="ml-1 font-sans text-caption font-medium text-slate-600 dark:text-slate-400">{view.called.tool}</span>
      {view.called.implausible && <ImplausibleMarker />}
    </>
  );

const DrawnCell: React.FC<{ view: DomainSelectionView | null }> = ({ view }) => {
  if (view === null) {
    return (
      <span className="text-slate-600 dark:text-slate-400">
        <span aria-hidden="true">&mdash;</span>
        <span className="sr-only">no drawn substrate is recorded for this domain</span>
      </span>
    );
  }
  if (view.drawn !== null) {
    return (
      <>
        {view.drawn.substrate}{' '}
        <span className="ml-1 font-sans text-caption font-medium text-slate-600 dark:text-slate-400">{view.drawn.tool}</span>
        {view.drawn.implausible && !view.called?.implausible && <ImplausibleMarker />}
      </>
    );
  }
  return (
    <span className="font-sans text-xs font-semibold text-slate-700 dark:text-slate-300">
      {view.drawnRule === DRAWN_NOT_DRAWN ? 'Not drawn' : view.drawnRule === DRAWN_NONE_DRAWABLE ? 'Wildcard (no drawable call)' : 'Nothing drawn'}
    </span>
  );
};

const ScoreCell: React.FC<{ view: DomainSelectionView }> = ({ view }) => {
  const score = view.called?.score;
  if (!score) return null;
  // the number and, under it, what it is: a column of "0.915 vote fraction" rows is wider than the card at 1280 px
  return (
    <span className="inline-flex flex-col leading-tight" title={score.meaning ?? undefined}>
      <span className="font-mono text-xs font-bold text-slate-700 dark:text-slate-300">{score.number ?? score.text}</span>
      {score.number !== null && score.label !== null && (
        <span className="font-sans text-caption font-medium text-slate-600 dark:text-slate-400">{score.label}</span>
      )}
      {score.meaning !== null && <span className="sr-only">: {score.meaning}</span>}
    </span>
  );
};

export const CatalyticDomainTable: React.FC<CatalyticDomainTableProps> = ({
  domains,
  selectedDomainId,
  onSelectDomain,
  firstDrawable,
}) => {
  const [expandedDomainId, setExpandedDomainId] = useState<string | null>(null);

  // A module of the ribbon above picked a domain: bring its row into view (the row is where the specificity is written). The
  // browser scrolls only as far as the row needs, below the sticky header (T170) and clear of the bottom edge (T173). Not at
  // mount: coming back to this tab with a selection kept must not move the page.
  const rowRefs = useRef(new Map<string, HTMLTableRowElement>());
  const shownSelection = useRef(selectedDomainId);
  useEffect(() => {
    if (shownSelection.current === selectedDomainId) return;
    shownSelection.current = selectedDomainId;
    if (selectedDomainId) rowRefs.current.get(selectedDomainId)?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  }, [selectedDomainId]);

  // No domain, no table (T430, decision 52): a frame with a sentence in it is not drawn. Why there is none (a route that runs no
  // structure engine and keeps no A-domain call, a record with no A or AT domain) is a row of the tab's list of tools that gave nothing.
  if (!domains || domains.length === 0) return null;

  const toggleExpand = (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    setExpandedDomainId(expandedDomainId === id ? null : id);
  };

  // T239: a row with a note under it explains why the structure does not use the call listed on it. The note is as wide as the
  // scroller's visible part (`100cqw` of the scroller, which becomes a size container only then), not as wide as the table, so at
  // 390 and 320 px, where the table scrolls sideways, its words wrap inside the window instead of running past its edge.
  // T453: a report written since the substrate selection says, per A domain, which substrate was called and which was drawn: the table then
  // says "Called", shows the drawn substrate beside it once a structure was assembled, and types every score (a constant, a rank, a vote
  // fraction are never one column of percentages). An older report, and an AT domain, read exactly as before.
  const selection = tableSelection(domains);
  const columns = 7 + (selection.drawnColumn ? 1 : 0);
  const views = new Map(domains.map((dom) => [dom.domain_id, domainSelection(dom)] as const));
  const noteOf = (domainId: string) => views.get(domainId)?.note ?? noteFor(firstDrawable, domainId);
  const noted = domains.some((dom) => noteOf(dom.domain_id) !== null);

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 shadow-sm overflow-hidden">
      <div className="p-4 border-b border-slate-100 dark:border-slate-800 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Activity className="w-4 h-4 text-purple-600 dark:text-purple-400" />
          <h4 className="text-sm font-bold text-slate-800 dark:text-slate-100">
            Catalytic Specificity & Domain Harvest (antiSMASH & Stachelhaus-NN)
          </h4>
          <span className="px-2 py-0.5 rounded-full text-xs font-semibold bg-purple-50 dark:bg-purple-950/60 text-purple-700 dark:text-purple-300 border border-purple-200 dark:border-purple-800">
            {domains.length} {domains.length === 1 ? 'Domain' : 'Domains'}
          </span>
        </div>
        <span className="text-xs text-slate-600 dark:text-slate-400">
          ESM-2 transformer specificities & 10-residue Stachelhaus codes
        </span>
      </div>

      <div className={noted ? 'overflow-x-auto [container-type:inline-size]' : 'overflow-x-auto'}>
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-slate-200 dark:border-slate-800 bg-slate-50/80 dark:bg-dark-950/60 text-slate-600 dark:text-slate-400 font-semibold uppercase tracking-wider text-caption">
              <th scope="col" className="py-3 pl-4">Type</th>
              <th scope="col" className="py-3">Locus & Domain ID</th>
              <th scope="col" className="py-3">{selection.selected ? 'Called Substrate' : 'Predicted Substrate'}</th>
              {selection.drawnColumn && <th scope="col" className="py-3">Drawn Substrate</th>}
              <th scope="col" className="py-3">{selection.selected ? 'Score' : 'Confidence'}</th>
              <th scope="col" className="py-3">Signature Code</th>
              <th scope="col" className="py-3">Engine</th>
              <th scope="col" className="py-3 pr-4 text-right">Alternatives</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
            {domains.map((dom) => {
              const isSelected = dom.domain_id === selectedDomainId;
              const isExpanded = dom.domain_id === expandedDomainId;
              const conf = dom.confidence !== null && dom.confidence !== undefined
                ? dom.confidence > 1 ? 1 : dom.confidence
                : null;
              const alts = dom.alternative_substrates || [];
              const view = views.get(dom.domain_id) ?? null;
              const note = noteOf(dom.domain_id);
              const calledSubstrate = view?.called?.substrate ?? dom.predicted_substrate;

              return (
                <React.Fragment key={dom.domain_id}>
                  <tr
                    ref={(node) => {
                      if (node) rowRefs.current.set(dom.domain_id, node);
                      else rowRefs.current.delete(dom.domain_id);
                    }}
                    role="row"
                    tabIndex={0}
                    aria-label={`Domain ${dom.domain_id}, ${view ? (view.called ? `called substrate ${view.called.substrate}` : 'no substrate called') : hasCall(dom) ? `predicted substrate ${dom.predicted_substrate}` : 'no substrate called'}${note ? `. ${note.summary}` : ''}`}
                    aria-current={isSelected ? 'true' : undefined}
                    onClick={() => onSelectDomain(dom)}
                    onKeyDown={(e) => {
                      // A key pressed on the row's own "Alts" button is that button's: selecting here would cancel its Enter.
                      if (e.target !== e.currentTarget) return;
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        onSelectDomain(dom);
                      }
                    }}
                    className={`hover:bg-slate-50/90 dark:hover:bg-dark-800/60 transition-colors cursor-pointer focus-visible:-outline-offset-2 ${
                      isSelected ? 'bg-cyan-50/60 dark:bg-cyan-950/40 font-semibold' : ''
                    }`}
                  >
                    {/* Domain Type Badge. The selected row's cue (T175) is the 4 px bar down this cell's left edge: an inset
                        shadow, so it moves nothing, in cyan-700 (5.36:1 on white) / dark cyan-500 (6.87:1 on dark-800) like
                        the ribbon module's border. The row's faint cyan tint and weight are not enough alone (1.05:1). */}
                    <td
                      className={`py-3 pl-4 whitespace-nowrap ${
                        isSelected ? 'shadow-[inset_4px_0_0_0_theme(colors.cyan.700)] dark:shadow-[inset_4px_0_0_0_theme(colors.cyan.500)]' : ''
                      }`}
                    >
                      <span
                        className={`px-2 py-0.5 rounded text-xs font-bold ${
                          dom.domain_type === 'A'
                            ? 'bg-purple-100 dark:bg-purple-950/80 text-purple-700 dark:text-purple-300 border border-purple-200 dark:border-purple-800'
                            : 'bg-blue-100 dark:bg-blue-950/80 text-blue-700 dark:text-blue-300 border border-blue-200 dark:border-blue-800'
                        }`}
                      >
                        {dom.domain_type}
                      </span>
                    </td>

                    {/* Locus & Domain ID */}
                    <td className="py-3 whitespace-nowrap">
                      <div className="font-mono text-cyan-700 dark:text-cyan-300 font-bold">
                        {dom.locus_tag}
                      </div>
                      <div className="text-caption text-slate-600 dark:text-slate-400 font-mono truncate max-w-xs">
                        {dom.domain_id}
                      </div>
                    </td>

                    {/* Predicted Substrate */}
                    <td className={`py-3 whitespace-nowrap font-mono font-bold text-slate-800 dark:text-slate-100${selection.selected ? ' pr-4' : ''}`}>
                      {view ? (
                        <CalledCell view={view} reasons={noCallReasons(dom)} />
                      ) : hasCall(dom) ? (
                        calledSubstrate
                      ) : (
                        <span className="font-sans text-xs font-semibold text-slate-700 dark:text-slate-300" title={noCallReasons(dom).join('; ') || undefined}>
                          {NO_CALL}
                          {noCallReasons(dom).length > 0 && <span className="sr-only">: {noCallReasons(dom).join('; ')}</span>}
                        </span>
                      )}
                    </td>

                    {/* The substrate RAIChU drew for the module (T453); only while the table holds an assembled record */}
                    {selection.drawnColumn && (
                      <td className="py-3 pr-4 whitespace-nowrap font-mono font-bold text-slate-800 dark:text-slate-100">
                        <DrawnCell view={view} />
                      </td>
                    )}

                    {/* Confidence Progress Bar (an older report) or the typed score (T453) */}
                    <td className={`py-3 whitespace-nowrap${selection.selected ? ' pr-4' : ''}`}>
                      {view?.called?.score.typed ? (
                        <ScoreCell view={view} />
                      ) : conf !== null ? (
                        <div className="flex items-center gap-2">
                          <div className="w-16 h-2 rounded-full bg-slate-100 dark:bg-dark-800 overflow-hidden">
                            <div
                              className="h-full rounded-full bg-gradient-to-r from-cyan-500 to-emerald-500"
                              style={{ width: `${Math.round(conf * 100)}%` }}
                            />
                          </div>
                          <span className="text-xs font-bold text-slate-700 dark:text-slate-300 font-mono">
                            {(conf * 100).toFixed(0)}%
                          </span>
                        </div>
                      ) : (
                        <span className="text-slate-600 dark:text-slate-400">
                          <span aria-hidden="true">&mdash;</span>
                          <span className="sr-only">no confidence recorded</span>
                        </span>
                      )}
                    </td>

                    {/* Signature Code */}
                    <td className="py-3 whitespace-nowrap">
                      {dom.signature_code ? (
                        <code className="px-1.5 py-0.5 rounded bg-slate-100 dark:bg-dark-950 font-mono text-xs text-amber-700 dark:text-amber-400 border border-slate-200 dark:border-slate-800">
                          {dom.signature_code}
                        </code>
                      ) : (
                        <span className="text-slate-600 dark:text-slate-400 text-caption">
                          <span aria-hidden="true">&mdash;</span>
                          <span className="sr-only">no signature code recorded</span>
                        </span>
                      )}
                    </td>

                    {/* Tool */}
                    <td className="py-3 whitespace-nowrap text-slate-600 dark:text-slate-300 font-medium">
                      {dom.tool}
                    </td>

                    {/* Alternatives Toggle */}
                    <td className="py-3 pr-4 text-right whitespace-nowrap">
                      {alts.length > 0 ? (
                        <button
                          type="button"
                          aria-expanded={isExpanded}
                          aria-label={`${alts.length} Alts: toggle the alternative substrates for ${dom.domain_id}`}
                          onClick={(e) => toggleExpand(dom.domain_id, e)}
                          className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-caption font-semibold bg-slate-100 dark:bg-dark-800 hover:bg-slate-200 dark:hover:bg-dark-700 text-slate-700 dark:text-slate-300 border border-slate-200 dark:border-slate-700 transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
                        >
                          <span>{alts.length} Alts</span>
                          {isExpanded ? <ChevronDown className="w-3 h-3" /> : <ChevronRight className="w-3 h-3" />}
                        </button>
                      ) : (
                        <span className="text-slate-500 dark:text-slate-400 text-caption">—</span>
                      )}
                    </td>
                  </tr>

                  {/* T239: the structure does not use this row's top call. Always shown (it explains the row, it is not a detail
                      to open), in the record's words: the rule, the two calls and the Chemical Structure step's own reason. */}
                  {note && (
                    <tr data-testid="first-drawable-note">
                      <td colSpan={columns} className="p-0">
                        <div className="w-[100cqw] px-4 py-2">
                          <div
                            role="note"
                            className="flex items-start gap-2 rounded-xl border border-amber-700 dark:border-amber-500 bg-amber-50 dark:bg-amber-950/30 px-3 py-2"
                          >
                            <Info className="w-4 h-4 mt-0.5 shrink-0 text-amber-800 dark:text-amber-300" aria-hidden="true" />
                            <div className="min-w-0 space-y-1 text-xs leading-relaxed text-amber-900 dark:text-amber-200 [overflow-wrap:anywhere]">
                              {note.rule && <p className="font-semibold">{note.rule}</p>}
                              <p>{note.summary}.</p>
                              <p>
                                {note.reason === null ? (
                                  FIRST_DRAWABLE_NO_REASON
                                ) : (
                                  <>
                                    <span className="font-semibold">{FIRST_DRAWABLE_REASON_LABEL}</span>
                                    {note.reason}
                                  </>
                                )}
                              </p>
                            </div>
                          </div>
                        </div>
                      </td>
                    </tr>
                  )}

                  {/* Expanded Alternatives Row */}
                  {isExpanded && alts.length > 0 && (
                    <tr className="bg-slate-50/60 dark:bg-dark-950/80">
                      <td colSpan={columns} className="p-3 pl-8">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="text-caption font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                            Ranked Alternative Substrates:
                          </span>
                          {alts.map((alt, aidx) => (
                            <span
                              key={aidx}
                              className="px-2 py-0.5 rounded-md bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800 font-mono text-caption text-slate-700 dark:text-slate-300 flex items-center gap-1 shadow-sm"
                            >
                              <span className="font-semibold">{alt.substrate}</span>
                              {(alt.confidence !== undefined || alt.probability !== undefined) && (
                                <span className="text-cyan-700 dark:text-cyan-400 font-bold">
                                  ({(((alt.confidence ?? alt.probability ?? 0) > 1 ? 1 : (alt.confidence ?? alt.probability ?? 0)) * 100).toFixed(0)}%)
                                </span>
                              )}
                            </span>
                          ))}
                        </div>
                      </td>
                    </tr>
                  )}
                </React.Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
};

