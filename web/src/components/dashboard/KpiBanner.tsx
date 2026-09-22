import React from 'react';
import { Layers, CheckCircle2, Sparkles, Compass } from 'lucide-react';
import { useBgcData } from '../../context/BgcDataContext';
import { OrganismPanel } from '../common/OrganismPanel';
import { mibigHitScore } from '../../utils/mibigScore';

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

  // Multi-Tool Agreement Index: >= 3 tools
  const highAgreementCount = bgcs.filter((b) => {
    const uniqueTools = new Set((b.tool_predictions || []).map((t) => t.tool_name)).size;
    return uniqueTools >= 3;
  }).length;
  const agreementIndex = totalBgcs > 0 ? ((highAgreementCount / totalBgcs) * 100).toFixed(1) : '0.0';

  // Starship-associated BGCs
  const starshipCount = bgcs.filter((b) => b.mobilome && b.mobilome.is_starship_linked).length;
  const starshipPct = totalBgcs > 0 ? ((starshipCount / totalBgcs) * 100).toFixed(1) : '0.0';

  // Novelty rate: MIBiG hit score <= 15% or no MIBiG match
  const novelCount = bgcs.filter(
    (b) => !b.mibig_top_hit || (mibigHitScore(b.mibig_top_hit) ?? 0) <= 15
  ).length;
  const noveltyRate = totalBgcs > 0 ? ((novelCount / totalBgcs) * 100).toFixed(1) : '0.0';
  const gcfCount = new Set(
    bgcs.map((b) => b.gcf_id).filter((id) => id && id !== 'Singleton')
  ).size;

  const cards = [
    {
      label: 'Consolidated BGCs',
      value: totalBgcs.toLocaleString(),
      subvalue: `Avg size: ${avgSizeKb} kb · ${uniqueScaffolds} scaffold${uniqueScaffolds !== 1 ? 's' : ''}`,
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
      label: 'Starship-Associated',
      value: starshipCount.toLocaleString(),
      subvalue: `${starshipPct}% mobilized / HGT cargo`,
      icon: Sparkles,
      color: 'from-amber-500/20 via-purple-500/20 to-amber-500/20',
      border: 'border-amber-500/40',
      text: 'text-amber-700 dark:text-amber-300',
      highlight: true,
    },
    {
      label: 'GCF Clusters & Novelty',
      value: `${noveltyRate}% Novel`,
      subvalue: `${gcfCount} BiG-SCAPE GCFs identified`,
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
              className={`relative overflow-hidden rounded-2xl border bg-white/95 dark:bg-dark-900/80 p-5 shadow-sm dark:shadow-lg backdrop-blur-xs transition-all hover:shadow-md dark:hover:bg-dark-850 ${
                card.border
              } ${card.highlight ? 'shadow-[0_0_20px_rgba(245,158,11,0.15)] ring-1 ring-amber-500/20' : ''}`}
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
