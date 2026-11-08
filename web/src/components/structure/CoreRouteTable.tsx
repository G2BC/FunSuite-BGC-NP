import React, { useState } from 'react';
import { ChevronDown, ChevronRight, Layers } from 'lucide-react';
import type { RouteReason, TierAStructurePrediction } from '../../types/bgc';
import { RuleLink } from '../common/RuleLink';
import { routeTone } from '../common/StructureRoute';
import { isBypassed } from '../../utils/bypassReason';
import {
  AGREEMENT_WORDS,
  NO_REASON_RECORDED,
  coreEvidence,
  isSameReason,
  locusReasons,
  type CoreView,
} from '../../utils/structureRoute';
import { IMPLAUSIBLE_WORDS, scoreTypeWords } from '../../utils/substrateSelection';

/**
 * The cores of a cluster and the route of each (T236, `docs/chemical_structure_routing.md` 3.3 and 7.2): what the Chemical Structure step found in each
 * core protein and why it routed the cluster as it did. Every word of a core, a reason and a label is what the Chemical Structure step recorded
 * (`utils/structureRoute.ts` is the one reader of the record, T231; nothing here is worded from a class, a status or a SMILES, and
 * a reason is never made up). An older report has no route and gets nothing from this component: its tab is the one T231 left.
 */

const INTEGRITY_TONES: Readonly<Record<string, string>> = {
  passed: 'text-emerald-800 dark:text-emerald-300',
  failed: 'text-rose-800 dark:text-rose-300',
};
const integrityTone = (flag: string | null): string =>
  (flag !== null && INTEGRITY_TONES[flag]) || 'text-slate-700 dark:text-slate-300';

const CHIP =
  'inline-block max-w-full border font-semibold px-2 py-0.5 rounded-xl text-caption break-words [overflow-wrap:anywhere]';

/** One reason as the Chemical Structure step recorded it: the code, the gate and the core it is about, and the sentence, unchanged. */
export const ReasonLine: React.FC<{ reason: RouteReason; marked?: boolean }> = ({ reason, marked = false }) => (
  <span className="min-w-0 break-words [overflow-wrap:anywhere]" data-testid="route-reason">
    <code className="font-mono text-caption font-semibold text-slate-800 dark:text-slate-200">{reason.code}</code>
    {(reason.gate || reason.core) && (
      <span className="text-caption text-slate-600 dark:text-slate-400">
        {' '}
        ({[reason.gate ? `gate ${reason.gate}` : null, reason.core ? `core ${reason.core}` : null].filter(Boolean).join(', ')})
      </span>
    )}
    {marked && <span className="text-caption font-semibold text-cyan-800 dark:text-cyan-300"> (decided the route)</span>}
    <span className="block text-xs text-slate-700 dark:text-slate-300">{reason.message}</span>
  </span>
);

const ReasonList: React.FC<{ reasons: RouteReason[]; deciding: RouteReason | null; id?: string; label: string }> = ({
  reasons,
  deciding,
  id,
  label,
}) => (
  <ol id={id} aria-label={label} className="space-y-2 list-none">
    {reasons.map((reason, index) => (
      <li key={index} className="flex gap-2">
        <span className="shrink-0 w-5 text-right text-caption font-mono text-slate-600 dark:text-slate-400" aria-hidden="true">
          {index + 1}.
        </span>
        <ReasonLine reason={reason} marked={isSameReason(reason, deciding)} />
      </li>
    ))}
  </ol>
);

const ToggleButton: React.FC<{
  open: boolean;
  controls: string;
  onToggle: () => void;
  children: React.ReactNode;
  ariaLabel?: string;
}> = ({ open, controls, onToggle, children, ariaLabel }) => (
  <button
    type="button"
    aria-expanded={open}
    aria-controls={controls}
    aria-label={ariaLabel}
    onClick={onToggle}
    className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-caption font-semibold bg-slate-100 dark:bg-dark-800 hover:bg-slate-200 dark:hover:bg-dark-700 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-slate-600 transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
  >
    <span>{children}</span>
    {open ? <ChevronDown className="w-3 h-3" aria-hidden="true" /> : <ChevronRight className="w-3 h-3" aria-hidden="true" />}
  </button>
);

/** The cluster's own reasons: the one that decided the route first, and every recorded reason behind a button. */
const LocusReasons: React.FC<{ prediction: TierAStructurePrediction; decidingInTable: boolean }> = ({ prediction, decidingInTable }) => {
  const [open, setOpen] = useState(false);
  const reasons = locusReasons(prediction);
  if (!reasons) return null;
  const listId = 'locus-route-reasons';
  // T630: a cluster with no structure engine says its recorded reason ONCE, in the note under the card's title; "Decided by" is for the others
  // T769: the reason that decided the route is said once: by the note for a cluster with no engine, else by the table's reason column (the row that decided it is marked), else here
  const reasonSaidAbove = isBypassed(prediction) || decidingInTable;
  return (
    <div data-testid="locus-route-reasons" className="space-y-2">
      {!reasonSaidAbove && (
        <div className="flex items-start gap-2 text-xs">
          <span className="shrink-0 font-semibold text-slate-800 dark:text-slate-200">Decided by:</span>
          {reasons.deciding ? (
            <ReasonLine reason={reasons.deciding} />
          ) : (
            <span className="text-slate-700 dark:text-slate-300" data-testid="no-reason-recorded">
              {NO_REASON_RECORDED}
            </span>
          )}
        </div>
      )}
      {reasons.all.length > 1 && (
        <div className="space-y-2">
          <ToggleButton open={open} controls={listId} onToggle={() => setOpen(!open)}>
            All {reasons.all.length} recorded reasons
          </ToggleButton>
          {open && (
            <div id={listId} className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-dark-950/60 p-3">
              <ReasonList reasons={reasons.all} deciding={reasons.deciding} label="Every reason the Chemical Structure step recorded for this cluster" />
            </div>
          )}
        </div>
      )}
    </div>
  );
};

const ModuleCounts: React.FC<{ core: CoreView }> = ({ core }) => {
  const count = (value: number | null) =>
    value === null ? <span>not counted</span> : <span className="font-mono font-semibold">{value}</span>;
  return (
    <>
      <div className="text-xs text-slate-800 dark:text-slate-200">
        antiSMASH {count(core.antismashModules)}
        <span aria-hidden="true"> · </span>
        <span className="sr-only">, </span>
        FunBGCeX {count(core.funbgcexModules)}
      </div>
      <div className="text-caption text-slate-600 dark:text-slate-400">{AGREEMENT_WORDS[core.agreement]}</div>
    </>
  );
};

const CoreDetails: React.FC<{ core: CoreView; id: string }> = ({ core, id }) => (
  <div id={id} data-testid="core-details" className="space-y-3 text-xs text-slate-700 dark:text-slate-300">
    <div>
      <h5 className="text-caption font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">Nominated by</h5>
      {core.sources.length === 0 ? (
        <p>No tool label is recorded for this core.</p>
      ) : (
        <ul className="list-none space-y-0.5">
          {core.sources.map((source, index) => (
            <li key={index} className="break-words [overflow-wrap:anywhere]">
              <span className="font-semibold">{source.tool}</span>: <span className="font-mono">{source.label}</span>
              {source.originalId && <span className="text-slate-600 dark:text-slate-400"> ({source.originalId})</span>}
            </li>
          ))}
        </ul>
      )}
    </div>

    <div>
      <h5 className="text-caption font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">Reasons of this core</h5>
      {core.reasons.length === 0 ? (
        <p>{NO_REASON_RECORDED}</p>
      ) : (
        <ReasonList reasons={core.reasons} deciding={core.deciding} label="Every reason the Chemical Structure step recorded for this core" />
      )}
      {core.iterativeRisk && (
        <p className="mt-1">
          Iterative risk (gate G3): <span className="font-mono font-semibold">{core.iterativeRisk}</span>
        </p>
      )}
    </div>

    <div>
      <h5 className="text-caption font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">
        Catalytic integrity: {core.integrity.word}
      </h5>
      {core.integrity.checks.length === 0 ? (
        <p>No active-site check is recorded for this core.</p>
      ) : (
        <ul className="list-none space-y-0.5">
          {core.integrity.checks.map((check, index) => (
            <li key={index} className="break-words [overflow-wrap:anywhere]">
              <span className="font-mono">{check.domain ?? check.domainId ?? 'domain'}</span>:{' '}
              {check.findings.length > 0 ? check.findings.join('; ') : 'no finding recorded'}
            </li>
          ))}
        </ul>
      )}
    </div>

    {core.domains.length > 0 && (
      <div data-testid="core-domain-calls">
        <h5 className="text-caption font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">
          Substrate calls of its domains
        </h5>
        <ul className="list-none space-y-1.5">
          {core.domains.map((domain, index) => (
            <li key={index} className="break-words [overflow-wrap:anywhere]">
              <span className="font-mono">{domain.domainId ?? 'domain'}</span>
              {domain.domainType && <span className="text-slate-600 dark:text-slate-400"> ({domain.domainType})</span>}
              {domain.calls.length === 0 ? (
                <span>: no predictor called it</span>
              ) : (
                <ul className="list-none ml-3 space-y-0.5">
                  {domain.calls.map((call, callIndex) => (
                    <li key={callIndex}>
                      <span className="font-mono text-slate-600 dark:text-slate-400">{call.rank ?? '?'}.</span>{' '}
                      <span className="font-semibold">{call.tool}</span>: <span className="font-mono">{call.substrate}</span>
                      {call.confidence !== null && (
                        <span className="text-slate-600 dark:text-slate-400">
                          {' '}
                          (confidence {call.confidence}, as the predictor gave it{call.scoreKind ? `; score kind ${call.scoreKind}` : ''}
                          {call.scoreType ? `; score type ${scoreTypeWords(call.scoreType)}` : ''})
                        </span>
                      )}
                      {call.confidence === null && call.scoreType && (
                        <span className="text-slate-600 dark:text-slate-400"> (no number; score type {scoreTypeWords(call.scoreType)})</span>
                      )}
                      {call.implausible && (
                        <span className="text-amber-900 dark:text-amber-200"> [{IMPLAUSIBLE_WORDS}]</span>
                      )}
                      {call.joinMethod && (
                        <span className="text-slate-600 dark:text-slate-400 font-mono"> [joined by {call.joinMethod}]</span>
                      )}
                      {call.alternatives && (
                        <span className="block ml-4 text-slate-600 dark:text-slate-400">
                          then:{' '}
                          {call.alternatives
                            .map((alt) => `${alt.substrate}${alt.confidence !== null ? ` ${alt.confidence}` : ''}`)
                            .join(', ')}
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
              )}
              {domain.selection.length > 0 && (
                <ul className="list-none ml-3 mt-0.5 space-y-0.5" data-testid="core-domain-selection">
                  {domain.selection.map((line, lineIndex) => (
                    <li key={lineIndex} className={lineIndex === 0 ? 'font-semibold' : 'text-slate-600 dark:text-slate-400'}>
                      {line}
                    </li>
                  ))}
                </ul>
              )}
            </li>
          ))}
        </ul>
      </div>
    )}
  </div>
);

export const CoreRouteTable: React.FC<{ prediction?: TierAStructurePrediction | null }> = ({ prediction }) => {
  const [open, setOpen] = useState<ReadonlySet<number>>(new Set());
  const evidence = coreEvidence(prediction);
  // T630 (decision 73): no core, no table: what the record holds none of is not announced (the card's note carries the reason of a cluster with no core)
  if (!prediction || !evidence || evidence.state !== 'rows') return null;
  const toggle = (index: number) =>
    setOpen((previous) => {
      const next = new Set(previous);
      if (next.has(index)) next.delete(index);
      else next.add(index);
      return next;
    });
  // T769: a column no core has a value for is not drawn (a "none recorded" KS subtype and "Not assessed" integrity in every row repeated nothing), and a core's own reason is a column only when
  // it is not the reason that decided the cluster's route, which "Decided by" already says (rules CS-3 and CS-4 hold what a gate or a roll-up is)
  const showKs = evidence.rows.some((core) => core.ksSubtype !== null);
  const showIntegrity = evidence.rows.some((core) => core.integrity.flag === 'passed' || core.integrity.flag === 'failed' || core.integrity.checks.length > 0);
  const showModules = evidence.rows.some((core) => core.antismashModules !== null || core.funbgcexModules !== null);
  const locusDeciding = locusReasons(prediction)?.deciding ?? null;
  const showReason = evidence.rows.length > 1 || evidence.rows.some((core) => !isSameReason(core.deciding, locusDeciding));
  // the reason that decided the route is said once: on the row of the table that holds it (marked), else by "Decided by" above the table
  const decidingInTable = showReason && evidence.rows.some((core) => isSameReason(core.deciding, locusDeciding));

  return (
    <section
      aria-labelledby="core-routes-heading"
      data-testid="core-route-table"
      className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 shadow-sm p-4 sm:p-6 space-y-4"
    >
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <Layers className="w-4 h-4 shrink-0 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
        <h4 id="core-routes-heading" className="text-sm font-bold text-slate-800 dark:text-slate-100">
          Core enzymes and the route of each
        </h4>
        <span className="text-xs">
          <RuleLink id="CS-4" />
        </span>
        <span className="px-2 py-0.5 rounded-full text-caption font-semibold bg-slate-100 dark:bg-dark-800 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-slate-600">
          {evidence.rows.length} {evidence.rows.length === 1 ? 'core' : 'cores'}
        </span>
      </div>

      <LocusReasons prediction={prediction} decidingInTable={decidingInTable} />

      <div
        role="region"
        aria-label="Core enzymes of this cluster (scrolls sideways on a narrow screen)"
        tabIndex={0}
        className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-1 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
      >
        <table className="w-full min-w-[30rem] text-left text-xs border-collapse">
          <caption className="sr-only">Core enzymes of this cluster with the route the Chemical Structure step gave each one</caption>
          <thead>
            <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-400 font-semibold uppercase tracking-wider text-caption">
              <th scope="col" className="py-2 pr-3">Core</th>
              <th scope="col" className="py-2 pr-3">Route</th>
              {showModules && <th scope="col" className="py-2 pr-3">A-T modules</th>}
              {showKs && <th scope="col" className="py-2 pr-3">KS subtype</th>}
              {showIntegrity && <th scope="col" className="py-2 pr-3">Integrity</th>}
              {showReason && <th scope="col" className="py-2">Reason</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
            {evidence.rows.map((core, index) => {
              const isOpen = open.has(index);
              const detailsId = `core-details-${index}`;
              const name = core.locusTag ?? 'No locus tag recorded';
              return (
                <React.Fragment key={index}>
                  <tr className="align-top">
                    <th scope="row" className="py-2.5 pr-3 text-left font-normal min-w-[10.5rem]">
                      <div className="font-mono font-bold text-cyan-800 dark:text-cyan-300 break-all">{name}</div>
                      <div className="font-mono text-caption text-slate-600 dark:text-slate-400 break-all">
                        {core.canonicalClass ?? 'No class recorded'}
                      </div>
                      {/* in the first column, so the button is on screen when the table is scrolled to its left edge on a phone */}
                      <div className="mt-1.5">
                        <ToggleButton
                          open={isOpen}
                          controls={detailsId}
                          onToggle={() => toggle(index)}
                          ariaLabel={`Details of ${name}: toggle the labels, reasons, integrity checks and substrate calls`}
                        >
                          Details
                        </ToggleButton>
                      </div>
                    </th>
                    <td className="py-2.5 pr-3 min-w-[8.5rem]">
                      <span className={`${CHIP} whitespace-nowrap ${routeTone(core.route)}`} data-testid="core-route">
                        {core.word}
                      </span>
                      {core.alsoRoutes.map((contribution, cIndex) => (
                        <div key={cIndex} className="mt-1 text-caption text-slate-700 dark:text-slate-300 break-words">
                          {contribution}
                        </div>
                      ))}
                      {core.leftOut && (
                        <div className="mt-1 text-caption text-slate-700 dark:text-slate-300" data-testid="core-left-out">
                          Not counted in the cluster&apos;s route
                        </div>
                      )}
                    </td>
                    {showModules && (
                      <td className="py-2.5 pr-3 min-w-[9.5rem]">
                        <ModuleCounts core={core} />
                      </td>
                    )}
                    {showKs && <td className="py-2.5 pr-3 font-mono text-slate-800 dark:text-slate-200 break-all">{core.ksSubtype}</td>}
                    {showIntegrity && <td className={`py-2.5 pr-3 font-semibold ${integrityTone(core.integrity.flag)}`}>{core.integrity.word}</td>}
                    {showReason && (
                      <td className="py-2.5 min-w-[16rem]">{core.deciding && <ReasonLine reason={core.deciding} marked={isSameReason(core.deciding, locusDeciding)} />}</td>
                    )}
                  </tr>
                </React.Fragment>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* A core's details open below the table, not inside its scroll region: on a phone a row that spans the table is as wide as the
          table, and its text would run past the screen. */}
      {evidence.rows.map(
        (core, index) =>
          open.has(index) && (
            <div
              key={index}
              className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-dark-950/60 p-3 space-y-2"
            >
              <h5 className="text-xs font-bold text-slate-800 dark:text-slate-100 break-all">
                Details of <span className="font-mono">{core.locusTag ?? 'No locus tag recorded'}</span>
              </h5>
              <CoreDetails core={core} id={`core-details-${index}`} />
            </div>
          ),
      )}
    </section>
  );
};
