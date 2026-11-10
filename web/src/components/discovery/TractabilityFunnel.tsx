import React from 'react';
import { Zap } from 'lucide-react';
import { ConsolidatedBGC } from '../../types/bgc';
import { isHighBioactivity } from '../../utils/bioactivityScores';
import { countPartialStructures } from '../../utils/structureCompleteness';
import { anyQed, drugLikeCount } from '../../utils/chemicalSpace';
import { curatedStructureCount, structureCount } from '../../utils/structureGallery';
import { summarizeStep, type ToolSummary } from '../../utils/toolStates';
import { StageToolState } from '../common/ToolStateNote';
import {
  ROUTE_MEANINGS,
  asRoute,
  routeFilterId,
  routeGroups,
  type RouteGroupId,
} from '../../utils/structureRoute';
import { RouteNotRecordedNote } from '../common/StructureRoute';
import { BGC_MINING, BIOACTIVITY_PROPERTIES, CHEMICAL_STRUCTURE, stepBadge } from '../../utils/steps';

// The colour of a route's count (a hint; the word is always written). Each pair holds 4.5:1 on the chip (slate-50 / dark-950).
const GROUP_COUNT_TEXT: Readonly<Record<RouteGroupId, string>> = {
  ROUTING_FAILED: 'text-rose-800 dark:text-rose-300',
  A_ASSEMBLE: 'text-emerald-700 dark:text-emerald-400',
  A_PARTIAL: 'text-teal-700 dark:text-teal-400',
  B_HOMOLOGY: 'text-indigo-700 dark:text-indigo-400',
  B_CLASS: 'text-purple-700 dark:text-purple-400',
  REVIEW: 'text-amber-700 dark:text-amber-400',
  SKIP: 'text-slate-700 dark:text-slate-300',
  LEGACY_TIER_A: 'text-slate-700 dark:text-slate-300',
  LEGACY_BYPASSED: 'text-slate-700 dark:text-slate-300',
  NOT_RECORDED: 'text-slate-700 dark:text-slate-300',
  NO_CHEMICAL_STRUCTURE_RECORD: 'text-slate-700 dark:text-slate-300',
};

interface TractabilityFunnelProps {
  bgcs: ConsolidatedBGC[];
  activeStage: string | null;
  onSelectStage: (stage: string | null) => void;
}

export const TractabilityFunnel: React.FC<TractabilityFunnelProps> = ({
  bgcs,
  activeStage,
  onSelectStage,
}) => {
  const total = bgcs.length;
  // T231: the clusters by the route the Chemical Structure step gave them (counted from their records), or by the old word of a report written before
  // the routing; the funnel below narrows to the clusters that hold a structure.
  const routes = routeGroups(bgcs);
  // T772b: a cluster whose structure of record is curated counts as one that holds a structure, as the gallery draws it (`utils/structureGallery.ts`)
  const smilesCount = structureCount(bgcs);
  const curatedStructures = curatedStructureCount(bgcs);
  // T113: a structure with a wildcard atom counts as synthesized but is never scored or profiled;
  // the stage says how many of its structures are such fragments (they are not counted as zero drug-likeness).
  const partialCount = countPartialStructures(bgcs);
  // T772b: a cluster whose structure of record is curated counts through its curated compounds (once, however many qualify)
  const drugLike = drugLikeCount(bgcs);
  const bioactiveCount = bgcs.filter((b) => isHighBioactivity(b.bioactivity_properties)).length;
  // T430 (decision 52): a stage whose tool gave the sample nothing is not a count of 0 ("0 of 9" for a RAIChU that was skipped, an ADMET-AI that
  // failed): it says the tool's state over the sample and the reasons the records recorded (`StageToolState`, `utils/toolStates.ts`).
  const structureTools = summarizeStep(bgcs, 'chemical_structure');
  const bioactivityTools = summarizeStep(bgcs, 'bioactivity_properties');
  const toolOf = (summaries: ToolSummary[], tool: string): ToolSummary | undefined => summaries.find((summary) => summary.tool === tool);
  const raichu = toolOf(structureTools, 'raichu');
  const admet = toolOf(bioactivityTools, 'admet_ai');
  const scores = toolOf(bioactivityTools, 'bioactivity_scores');
  const qedComputed = anyQed(bgcs);
  const scoresComputed = scores !== undefined && scores.counts.answered > 0;

  // Each funnel stage carries the badge of the pipeline step that produces what it counts (the catalogue's, T253).
  const allStages = [
    {
      id: 'all',
      step: BGC_MINING,
      name: 'Consolidated BGCs',
      count: total,
      desc: 'BGC Mining consensus',
      color: 'from-blue-500 to-cyan-500',
      textColor: 'text-cyan-700 dark:text-cyan-400',
      bgLight: 'bg-blue-50 dark:bg-blue-950/40',
      border: 'border-blue-200 dark:border-blue-800',
    },
    {
      id: 'smiles',
      step: CHEMICAL_STRUCTURE,
      name: 'Synthesized Structures',
      count: smilesCount,
      desc: 'RAIChU 2D chemical scaffolds',
      toolState: smilesCount === 0 ? raichu : undefined,
      via: curatedStructures > 0 ? `${curatedStructures} through curated compounds` : undefined,
      note: partialCount > 0 ? `${partialCount} partial (wildcard atom): kept, not scored` : undefined,
      color: 'from-teal-500 to-emerald-500',
      textColor: 'text-emerald-700 dark:text-emerald-400',
      bgLight: 'bg-emerald-50 dark:bg-emerald-950/40',
      border: 'border-emerald-200 dark:border-emerald-800',
    },
    {
      id: 'druglike',
      step: BIOACTIVITY_PROPERTIES,
      name: 'Drug-Like Scaffolds',
      count: drugLike.clusters,
      desc: 'QED ≥ 0.50',
      toolState: qedComputed ? undefined : admet,
      via: drugLike.viaCompounds > 0 ? `${drugLike.viaCompounds} through curated compounds` : undefined,
      color: 'from-emerald-500 to-amber-500',
      textColor: 'text-amber-700 dark:text-amber-400',
      bgLight: 'bg-amber-50 dark:bg-amber-950/40',
      border: 'border-amber-200 dark:border-amber-800',
    },
    {
      id: 'bioactive',
      step: BIOACTIVITY_PROPERTIES,
      name: 'High Bioactivity Hits',
      count: bioactiveCount,
      desc: 'Propensity score ≥ 0.60',
      toolState: scoresComputed ? undefined : scores,
      color: 'from-amber-500 to-purple-500',
      textColor: 'text-purple-700 dark:text-purple-400',
      bgLight: 'bg-purple-50 dark:bg-purple-950/40',
      border: 'border-purple-200 dark:border-purple-800',
    },
  ];

  // T630 (board decision 73): a stage whose tool gave the sample nothing is drawn only when that tool FAILED (its name, the word and the recorded reason); a tool that was
  // skipped, not asked for or not computed leaves no stage, so the funnel is the stages that have a count
  const stages = allStages.filter((st) => !st.toolState || st.toolState.overall === 'failed');
  const stageColumns = ['sm:grid-cols-1', 'sm:grid-cols-1', 'sm:grid-cols-2', 'sm:grid-cols-3', 'sm:grid-cols-4'][stages.length];

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 p-5 shadow-sm">
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-2">
          <Zap className="w-4 h-4 text-cyan-600 dark:text-cyan-400" aria-hidden="true" />
          <h4 className="text-sm font-bold text-slate-900 dark:text-slate-100">
            Structure Routes &amp; Discovery Funnel
          </h4>
        </div>
        {activeStage && (
          <button
            type="button"
            onClick={() => onSelectStage(null)}
            className="text-caption font-semibold text-cyan-700 dark:text-cyan-400 hover:underline cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none rounded px-1"
          >
            Reset Filter
          </button>
        )}
      </div>

      <div className={`grid grid-cols-1 ${stageColumns} gap-3`}>
        {stages.map((st, idx) => {
          // T162: the selected stage's cue is its ring (cyan-700 / dark cyan-500). That is also the focus ring's colour, so the
          // selected branch moves the focus ring out behind a 2 px gap: a focused selected stage still differs from a resting one.
          const isSelected = activeStage === st.id;
          const pctOfTotal = total > 0 ? ((st.count / total) * 100).toFixed(0) : '0';

          if (st.toolState) {
            return (
              <div
                key={st.id}
                className="p-3.5 rounded-xl border border-dashed border-slate-300 dark:border-slate-700 bg-slate-50/70 dark:bg-dark-950/60 flex flex-col justify-between"
              >
                <div>
                  <div className="text-caption text-slate-600 dark:text-slate-400 font-bold uppercase tracking-wider mb-1">
                    {stepBadge(st.step)}
                  </div>
                  <div className="text-sm font-bold text-slate-900 dark:text-slate-100">{st.name}</div>
                  <div className="text-caption text-slate-600 dark:text-slate-400 mt-0.5 line-clamp-1">
                    {st.desc}
                  </div>
                </div>
                <div className="mt-3">
                  <StageToolState summary={st.toolState} />
                </div>
              </div>
            );
          }

          return (
            <div
              key={st.id}
              role="button"
              tabIndex={0}
              aria-label={`Filter by ${st.name}: ${st.count} ${st.count === 1 ? 'cluster' : 'clusters'} (${pctOfTotal}%)`}
              onClick={() => onSelectStage(isSelected ? null : st.id)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  onSelectStage(isSelected ? null : st.id);
                }
              }}
              className={`p-3.5 rounded-xl border transition-all cursor-pointer relative flex flex-col justify-between focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none ${
                isSelected
                  ? `${st.bgLight} ${st.border} ring-2 ring-cyan-700 dark:ring-cyan-500 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900 shadow-md`
                  : 'bg-slate-50/70 dark:bg-dark-950/60 border-slate-200/70 dark:border-slate-800/70 hover:border-slate-300 dark:hover:border-slate-700'
              }`}
            >
              <div>
                <div className="flex items-center justify-between text-caption text-slate-600 dark:text-slate-400 font-bold uppercase tracking-wider mb-1">
                  <span>{stepBadge(st.step)}</span>
                  <span className="font-mono">{pctOfTotal}%</span>
                </div>
                <div className="text-sm font-bold text-slate-900 dark:text-slate-100">
                  {st.name}
                </div>
                <div className="text-caption text-slate-600 dark:text-slate-400 mt-0.5 line-clamp-1">
                  {st.desc}
                </div>
                {st.via && (
                  <div className="text-caption font-semibold text-slate-700 dark:text-slate-300 mt-0.5" data-testid="funnel-compound-note">
                    {st.via}
                  </div>
                )}
                {st.note && (
                  <div className="text-caption font-semibold text-amber-800 dark:text-amber-300 mt-0.5" data-testid="funnel-partial-note">
                    {st.note}
                  </div>
                )}
              </div>

              <div className="mt-3 flex items-baseline justify-between border-t border-slate-200/50 dark:border-slate-800/50 pt-2">
                <span className={`text-xl font-black font-mono ${st.textColor}`}>
                  {st.count}
                </span>
                <span className="text-caption font-semibold text-slate-600 dark:text-slate-400">
                  {idx === 0 ? 'Total' : `of ${total}`}
                </span>
              </div>
            </div>
          );
        })}
      </div>

      {/* T231: the structure route of every cluster, in the interface's plain words. The funnel above narrows; the routes
          PARTITION the clusters, so they are a row of their own (their counts add up to the total). Each is a filter of the
          gallery below, like the stages. A report written before the routing shows its old two words and says so once. */}
      <section aria-labelledby="route-strip-heading" className="mt-4 pt-4 border-t border-slate-200 dark:border-slate-800" data-testid="route-strip">
        <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
          <h5 id="route-strip-heading" className="text-xs font-bold text-slate-900 dark:text-slate-100">
            {stepBadge(CHEMICAL_STRUCTURE)} &middot; Structure route of each cluster
          </h5>
          <span className="text-caption font-semibold text-slate-600 dark:text-slate-400">
            {total} {total === 1 ? 'cluster' : 'clusters'}
          </span>
        </div>

        {routes.groups.length === 1 && routes.groups[0].id === 'NO_CHEMICAL_STRUCTURE_RECORD' ? (
          <p className="mt-2 text-xs text-slate-700 dark:text-slate-300 leading-relaxed" data-testid="route-strip-empty">
            No cluster has a Chemical Structure record.
          </p>
        ) : (
          <div className="mt-2 grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2">
            {/* a route no cluster took is not a button with a 0 in it (T430): there is nothing to filter to; the one chosen stays, so it can be left */}
            {routes.groups.filter((group) => group.count > 0 || routeFilterId(group.id) === activeStage).map((group) => {
              const stageId = routeFilterId(group.id);
              const isSelected = activeStage === stageId;
              const route = asRoute(group.id);
              const pct = total > 0 ? ((group.count / total) * 100).toFixed(0) : '0';
              return (
                <button
                  type="button"
                  key={group.id}
                  aria-pressed={isSelected}
                  aria-label={`Filter by ${group.word}: ${group.count} ${group.count === 1 ? 'cluster' : 'clusters'} (${pct}%)`}
                  title={route ? ROUTE_MEANINGS[route] : undefined}
                  onClick={() => onSelectStage(isSelected ? null : stageId)}
                  className={`p-3 rounded-xl border text-left transition-all cursor-pointer flex flex-col justify-between gap-1 min-w-0 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none ${
                    isSelected
                      ? 'bg-cyan-50 dark:bg-cyan-950/40 border-cyan-700 dark:border-cyan-500 ring-2 ring-cyan-700 dark:ring-cyan-500 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900 shadow-md'
                      : 'bg-slate-50/70 dark:bg-dark-950/60 border-slate-200/70 dark:border-slate-800/70 hover:border-slate-300 dark:hover:border-slate-700'
                  }`}
                >
                  <span className="text-xs font-bold text-slate-900 dark:text-slate-100 break-words">{group.word}</span>
                  <span className="flex items-baseline justify-between gap-2">
                    <span className={`text-xl font-black font-mono ${GROUP_COUNT_TEXT[group.id]}`}>{group.count}</span>
                    <span className="text-caption font-semibold font-mono text-slate-600 dark:text-slate-400">{pct}%</span>
                  </span>
                </button>
              );
            })}
          </div>
        )}
        <div className="mt-2">
          <RouteNotRecordedNote unrouted={routes.unrouted} />
        </div>
      </section>
    </div>
  );
};
