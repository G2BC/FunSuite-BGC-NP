import React from 'react';
import { Layers, CheckCircle2, Dna, Compass } from 'lucide-react';
import { useBgcData } from '../../context/BgcDataContext';
import { OrganismPanel } from '../common/OrganismPanel';
import { KNOWN_CLUSTER_WORDS, curatedMatchSources, knownClusterCounts } from '../../utils/knownCluster';
import { evidenceBasis } from '../../utils/boundaryProvenance';
import { detectorToolNames } from '../../utils/detectorTools';
import { wholeSequenceTileNote } from '../../utils/wholeSequence';
import { bigscapeCutoff, readBigscapeMetadata, referenceRunSummary, singleGenomeRun } from '../../utils/bigscapeNetwork';
import {
  starfishRunStateText,
  mibigSearchContext,
  miningToolState,
  starfishRan,
  starfishRunState,
} from '../../utils/toolStates';
import { NO_FAMILY_HIT } from '../inspector/MobilomeDeepDive';
import { captainLabel, captainWords } from '../../utils/captainOrientation';

export const KpiBanner: React.FC = () => {
  const { report } = useBgcData();
  const bgcs = report.bgcs || [];

  const uniqueScaffolds = Array.from(new Set(bgcs.map((b) => b.scaffold))).length;

  // Total BGCs and average size
  const totalBgcs = bgcs.length;
  const avgSizeKb =
    totalBgcs > 0
      ? (bgcs.reduce((acc, b) => acc + Math.abs(b.max_end - b.max_start + 1), 0) / totalBgcs / 1000).toFixed(1)
      : '0.0';
  // A BGC whose every tool recorded only an anchor gene has that gene as its "size" (T125): say so
  // beside the average instead of letting it pass for the length of a cluster.
  const anchorOnlyBgcs = bgcs.filter((b) => evidenceBasis(b.tool_predictions).allAnchorOnly).length;
  const anchorOnlyNote =
    anchorOnlyBgcs > 0 ? ` (${anchorOnlyBgcs} BGC${anchorOnlyBgcs === 1 ? ' is' : 's are'} an anchor gene only)` : '';

  // Multi-Tool Agreement Index: >= 3 tools. The tools that gave a prediction are named, so a run of one or two tools does not read as
  // a low agreement (T431; T630: the sentence "three cannot be reached" is gone, the names say it).
  const highAgreementCount = bgcs.filter((b) => {
    return detectorToolNames(b).length >= 3;
  }).length;
  const agreementIndex = totalBgcs > 0 ? ((highAgreementCount / totalBgcs) * 100).toFixed(1) : '0.0';
  const predictingTools = [...new Set(bgcs.flatMap((b) => detectorToolNames(b)))];
  const agreementTools =
    predictingTools.length === 0
      ? ''
      : ` · ${predictingTools.length} tool${predictingTools.length === 1 ? '' : 's'} gave predictions (${predictingTools.join(', ')})`;

  // starfish YR calls (T83): a captain on a Starship sequence, a candidate captain on a whole genome (T634, board decision 74: `captainWords(report)`). A single-genome run delimits no element, so
  // the tile counts captains, not BGCs.
  const captainRunState = starfishRunState(report);
  const captains = report.starfish_captains ?? [];
  const captainFamilyCount = new Set(captains.map((c) => c.captain_family).filter(Boolean)).size;
  const captainsWithoutFamily = captains.filter((c) => !c.captain_family).length;
  const captainSummary = [
    `${captainFamilyCount} captain famil${captainFamilyCount === 1 ? 'y' : 'ies'}`,
    ...(captainsWithoutFamily > 0 ? [`${captainsWithoutFamily} with ${NO_FAMILY_HIT}`] : []),
  ].join(' · ');

  // Known-cluster statuses (T503, board decision 56): curated match, weak similarity, no reference match, from the one reader
  // utils/knownCluster. There is no novelty rate: a BGC with no hit is told "no reference match" only when the report records that the
  // MIBiG search ran, and "absence of a match is not evidence of novelty".
  const knownCounts = knownClusterCounts(bgcs, mibigSearchContext(report));
  // the count is drawn only when the dataset holds a recorded status for some BGC: "0 curated" of a report that records none would read as a finding
  const statusRecorded = knownCounts.curated_match + knownCounts.weak_similarity + knownCounts.no_reference_match > 0;
  // since T598 a curated match can be named by an entry of FunBGCs, a collection of its own: the tile says how many (the label is "Curated", not "MIBiG")
  const namedByFunbgcs = curatedMatchSources(bgcs, mibigSearchContext(report)).funbgcs_entry ?? 0;
  const statusParts = [
    ...(namedByFunbgcs > 0 ? [`${namedByFunbgcs} named by a FunBGCs entry`] : []),
    ...(['weak_similarity', 'no_reference_match', 'funbgcs_entry_only', 'not_assessed', 'not_recorded'] as const)
      .filter((status) => knownCounts[status] > 0)
      .map((status) => `${KNOWN_CLUSTER_WORDS[status]}: ${knownCounts[status]}`),
  ];
  // Singletons carry gcf_id null.
  const gcfCount = new Set(bgcs.map((b) => b.gcf_id).filter((id) => id != null)).size;
  const bigscape = miningToolState(report, 'bigscape');
  const cutoff = bigscapeCutoff(readBigscapeMetadata(report));
  const bigscapeRecord = readBigscapeMetadata(report);
  // One genome (T451): BiG-SCAPE's families are not GCFs, so the tile counts the BGCs that share a family with a MIBiG entry instead. T630 (board decision 73): the
  // words that explain a skip or a missing record are gone (the reason is the Explorer column's tooltip); the tile says what was counted.
  const gcfSummary: string | null = singleGenomeRun(bigscapeRecord)
    ? (referenceRunSummary(bigscapeRecord) ?? 'BiG-SCAPE ran on one genome')
    : bigscape.kind === 'ran'
      ? `${gcfCount} BiG-SCAPE GCF${gcfCount === 1 ? '' : 's'}${cutoff !== null ? ` (cutoff ${cutoff})` : ''}`
      : bigscape.kind === 'skipped'
        ? 'BiG-SCAPE skipped'
        : null;

  const cards = [
    {
      label: 'Consolidated BGCs',
      value: totalBgcs.toLocaleString(),
      subvalue: `Avg size: ${avgSizeKb} kb${anchorOnlyNote} · ${uniqueScaffolds} scaffold${uniqueScaffolds !== 1 ? 's' : ''}${wholeSequenceTileNote(bgcs)}`,
      icon: Layers,
      color: 'from-cyan-500/20 to-blue-500/20',
      border: 'border-cyan-500/30',
      text: 'text-cyan-700 dark:text-cyan-400',
    },
    {
      label: 'Multi-Tool Agreement',
      value: `${agreementIndex}%`,
      subvalue: `${highAgreementCount} BGCs backed by ≥3 tools${agreementTools}`,
      icon: CheckCircle2,
      color: 'from-emerald-500/20 to-teal-500/20',
      border: 'border-emerald-500/30',
      text: 'text-emerald-700 dark:text-emerald-400',
    },
    // The captain tile is drawn when starfish ran. A run that did not ask for it (or a report that cannot say) gets no tile: the
    // Dashboard's statement of the mining tools names it (T431, decision 52).
    ...(starfishRan(captainRunState)
      ? [
          {
            label: captainLabel(captainWords(report)),
            value: captainRunState === 'captains' ? captains.length.toLocaleString() : captainRunState === 'no_captains' ? '0' : '—',
            subvalue: captainRunState === 'captains' ? captainSummary : starfishRunStateText(captainRunState as Exclude<typeof captainRunState, 'captains'>, captainWords(report)),
            icon: Dna,
            color: 'from-amber-500/20 to-orange-500/20',
            border: 'border-amber-500/30',
            text: 'text-amber-700 dark:text-amber-300',
          },
        ]
      : []),
    {
      label: 'Curated Matches & GCFs',
      value: statusRecorded ? `${knownCounts.curated_match} of ${totalBgcs} curated` : '—',
      subvalue: [...statusParts, ...(gcfSummary === null ? [] : [gcfSummary])].join(' · '),
      icon: Compass,
      color: 'from-purple-500/20 to-pink-500/20',
      border: 'border-purple-500/30',
      text: 'text-purple-700 dark:text-purple-400',
    },
  ];

  return (
    <div className="space-y-4">
      {/* Shared organism/taxonomy panel */}
      <OrganismPanel />

      {/* KPI Cards */}
      <div className={`grid grid-cols-1 sm:grid-cols-2 ${cards.length === 4 ? 'lg:grid-cols-4' : 'lg:grid-cols-3'} gap-4`}>
        {cards.map((card, i) => {
          const Icon = card.icon;
          return (
            <div
              key={i}
              className={`relative overflow-hidden rounded-2xl border bg-white/95 dark:bg-dark-900/80 p-5 shadow-sm dark:shadow-lg backdrop-blur-sm transition-all hover:shadow-md dark:hover:bg-dark-850 ${card.border}`}
            >
              <div className="flex items-center justify-between mb-3">
                <span className="text-xs font-semibold uppercase tracking-wider text-slate-600 dark:text-slate-400">
                  {card.label}
                </span>
                <div
                  className={`w-9 h-9 rounded-xl bg-gradient-to-br ${card.color} flex items-center justify-center border border-slate-200 dark:border-white/10`}
                >
                  <Icon className={`w-4 h-4 ${card.text}`} aria-hidden="true" />
                </div>
              </div>
              <div className="flex items-baseline gap-2">
                <span className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white font-mono">
                  {card.value}
                </span>
              </div>
              <div className="text-xs text-slate-600 dark:text-slate-400 mt-1 font-medium">{card.subvalue}</div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
