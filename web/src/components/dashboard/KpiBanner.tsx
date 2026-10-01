import React from 'react';
import { Layers, CheckCircle2, Dna, Compass } from 'lucide-react';
import { useBgcData } from '../../context/BgcDataContext';
import { OrganismPanel } from '../common/OrganismPanel';
import { isNovelCandidate } from '../../utils/novelty';
import { evidenceBasis } from '../../utils/boundaryProvenance';
import { bigscapeCutoff, readBigscapeMetadata } from '../../utils/bigscapeNetwork';
import {
  CAPTAIN_LABEL,
  NO_FAMILY_HIT,
  STARFISH_RUN_STATE_TEXT,
  starfishRunState,
} from '../inspector/MobilomeDeepDive';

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

  // Multi-Tool Agreement Index: >= 3 tools
  const highAgreementCount = bgcs.filter((b) => {
    const uniqueTools = new Set((b.tool_predictions || []).map((t) => t.tool_name)).size;
    return uniqueTools >= 3;
  }).length;
  const agreementIndex = totalBgcs > 0 ? ((highAgreementCount / totalBgcs) * 100).toFixed(1) : '0.0';

  // starfish candidate captains in the genome (T83). A single-genome run delimits no element, so
  // the tile counts captains, not BGCs.
  const captainRunState = starfishRunState(report);
  const captains = report.starfish_captains ?? [];
  const captainFamilyCount = new Set(captains.map((c) => c.captain_family).filter(Boolean)).size;
  const captainsWithoutFamily = captains.filter((c) => !c.captain_family).length;
  const captainSummary = [
    `${captainFamilyCount} captain famil${captainFamilyCount === 1 ? 'y' : 'ies'}`,
    ...(captainsWithoutFamily > 0 ? [`${captainsWithoutFamily} with ${NO_FAMILY_HIT}`] : []),
  ].join(' · ');

  // Novelty rate: the one definition of utils/novelty (no MIBiG hit, no threshold)
  const novelCount = bgcs.filter(isNovelCandidate).length;
  const noveltyRate = totalBgcs > 0 ? ((novelCount / totalBgcs) * 100).toFixed(1) : '0.0';
  // Singletons carry gcf_id null.
  const gcfCount = new Set(bgcs.map((b) => b.gcf_id).filter((id) => id != null)).size;
  const bigscape = readBigscapeMetadata(report);
  const cutoff = bigscapeCutoff(bigscape);
  const gcfSummary =
    bigscape?.status === 'skipped'
      ? 'BiG-SCAPE skipped'
      : bigscape === null && gcfCount === 0
      ? 'BiG-SCAPE not run'
      : `${gcfCount} BiG-SCAPE GCF${gcfCount === 1 ? '' : 's'}${cutoff !== null ? ` (cutoff ${cutoff})` : ''}`;

  const cards = [
    {
      label: 'Consolidated BGCs',
      value: totalBgcs.toLocaleString(),
      subvalue: `Avg size: ${avgSizeKb} kb${anchorOnlyNote} · ${uniqueScaffolds} scaffold${uniqueScaffolds !== 1 ? 's' : ''}`,
      icon: Layers,
      color: 'from-cyan-500/20 to-blue-500/20',
      border: 'border-cyan-500/30',
      text: 'text-cyan-700 dark:text-cyan-400',
    },
    {
      label: 'Multi-Tool Agreement',
      value: `${agreementIndex}%`,
      subvalue: `${highAgreementCount} BGCs backed by ≥3 tools`,
      icon: CheckCircle2,
      color: 'from-emerald-500/20 to-teal-500/20',
      border: 'border-emerald-500/30',
      text: 'text-emerald-700 dark:text-emerald-400',
    },
    {
      label: CAPTAIN_LABEL,
      value:
        captainRunState === 'captains'
          ? captains.length.toLocaleString()
          : captainRunState === 'no_captains'
          ? '0'
          : '—',
      subvalue: captainRunState === 'captains' ? captainSummary : STARFISH_RUN_STATE_TEXT[captainRunState],
      icon: Dna,
      color: 'from-amber-500/20 to-orange-500/20',
      border: 'border-amber-500/30',
      text: 'text-amber-700 dark:text-amber-300',
    },
    {
      label: 'GCF Clusters & Novelty',
      value: `${noveltyRate}% Novel`,
      subvalue: `${novelCount} with no MIBiG hit · ${gcfSummary}`,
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
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {cards.map((card, i) => {
          const Icon = card.icon;
          return (
            <div
              key={i}
              className={`relative overflow-hidden rounded-2xl border bg-white/95 dark:bg-dark-900/80 p-5 shadow-sm dark:shadow-lg backdrop-blur-xs transition-all hover:shadow-md dark:hover:bg-dark-850 ${card.border}`}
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
