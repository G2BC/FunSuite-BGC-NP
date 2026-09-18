import React from 'react';
import { useBgcData } from '../../context/BgcDataContext';

/**
 * OrganismPanel — compact taxonomy/species header bar.
 * Displays organism name, strain, NCBI tax ID, taxonomic lineage,
 * and a quick BGC + Starship counter.
 *
 * Renders nothing when no organism is known (i.e. no dataset loaded).
 */
export const OrganismPanel: React.FC = () => {
  const { report } = useBgcData();
  const bgcs = report.bgcs || [];

  const species =
    report.organism ||
    report.species ||
    (report.metadata?.organism as string) ||
    (report.metadata?.species as string) ||
    null;

  if (!species) return null;

  const strain =
    report.strain ||
    (report.metadata?.strain as string) ||
    null;

  const taxonomy: string[] =
    (report.taxonomy && report.taxonomy.length > 0 ? report.taxonomy : null) ||
    (report.metadata?.taxonomy as string[]) ||
    [];

  const totalBgcs = bgcs.length;
  const uniqueScaffolds = Array.from(new Set(bgcs.map((b) => b.scaffold))).length;
  const starshipCount = bgcs.filter((b) => b.mobilome && b.mobilome.is_starship_linked).length;

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/80 px-5 py-4 shadow-sm flex flex-col sm:flex-row sm:items-center gap-4">
      {/* Species, strain & taxonomy lineage */}
      <div className="flex-1 min-w-0 space-y-1">
        <div className="flex items-baseline gap-2 flex-wrap">
          <span className="text-base font-bold italic text-slate-900 dark:text-white tracking-tight">
            {species}
          </span>
          {strain && (
            <span className="text-sm text-slate-600 dark:text-slate-400 font-mono">{strain}</span>
          )}
          {report.tax_id && (
            <span className="text-caption font-mono px-2 py-0.5 rounded bg-cyan-100 text-cyan-800 border border-cyan-300 dark:bg-cyan-950/50 dark:text-cyan-400 dark:border-cyan-800/60 font-semibold">
              NCBI:{report.tax_id}
            </span>
          )}
        </div>
        {taxonomy.length > 0 && (
          <div
            className="text-caption font-mono text-slate-600 dark:text-slate-400 leading-relaxed flex flex-wrap items-center gap-x-1.5 gap-y-0.5"
            title={taxonomy.join(' > ')}
          >
            {taxonomy.map((rank, idx) => (
              <React.Fragment key={idx}>
                <span>{rank}</span>
                {idx < taxonomy.length - 1 && (
                  <span className="text-slate-500 dark:text-slate-400 font-sans select-none">›</span>
                )}
              </React.Fragment>
            ))}
          </div>
        )}
      </div>

      {/* Quick counters */}
      <div className="flex items-center gap-4 shrink-0">
        <div className="text-center">
          <div className="text-xl font-black font-mono text-cyan-700 dark:text-cyan-400">{totalBgcs}</div>
          <div className="text-caption text-slate-600 dark:text-slate-400 font-medium">BGCs</div>
          <div className="text-caption text-slate-600 dark:text-slate-400 font-mono">{uniqueScaffolds} scaffolds</div>
        </div>
        {starshipCount > 0 && (
          <div className="text-center">
            <div className="text-xl font-black font-mono text-amber-700 dark:text-amber-300">{starshipCount}</div>
            <div className="text-caption text-slate-600 dark:text-slate-400 font-medium">Starship</div>
            <div className="text-caption text-slate-600 dark:text-slate-400 font-mono">linked BGCs</div>
          </div>
        )}
      </div>
    </div>
  );
};

