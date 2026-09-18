import React from 'react';
import { Sparkles, Dna, Compass, ShieldCheck } from 'lucide-react';
import { ConsolidatedBGC } from '../../types/bgc';
import { formatCoords } from '../../utils/coordinateMath';

export const MobilomeDeepDive: React.FC<{ bgc: ConsolidatedBGC }> = ({ bgc }) => {
  const mob = bgc.mobilome;

  if (!mob || !mob.is_starship_linked) {
    return (
      <div className="py-12 text-center text-slate-500 dark:text-slate-400 bg-slate-50 dark:bg-dark-950/40 rounded-2xl border border-slate-200 dark:border-slate-800 p-6">
        <Sparkles className="w-8 h-8 text-slate-500 dark:text-slate-400 mx-auto mb-2 opacity-60" aria-hidden="true" />
        <h4 className="text-sm font-semibold text-slate-700 dark:text-slate-300">
          No Direct Starship Mobilome Association
        </h4>
        <p className="text-xs text-slate-600 dark:text-slate-400 mt-1 max-w-md mx-auto">
          This biosynthetic gene cluster was not detected inside or within 50 kb of a Starfish giant transposon element. It likely resides in the stable core chromosomal compartment.
        </p>
      </div>
    );
  }

  const hgtDisplay = mob.hgt_confidence != null ? `${Math.round(mob.hgt_confidence * 100)}%` : 'N/A';

  return (
    <div className="space-y-6">
      {/* Top Banner Card */}
      <div className="rounded-2xl border border-amber-500/40 bg-gradient-to-r from-amber-500/10 via-purple-500/10 to-amber-500/10 p-6 shadow-sm dark:shadow-xl relative overflow-hidden">
        <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 mb-1 flex-wrap">
              <span className="px-2.5 py-0.5 rounded-full bg-amber-500/20 text-amber-800 dark:text-amber-300 border border-amber-500/40 text-xs font-bold uppercase tracking-wider flex items-center gap-1">
                <Sparkles className="w-3 h-3 text-amber-500 dark:text-amber-400" />
                Active Mobilome Element
              </span>
              <span className="text-xs font-mono text-purple-700 dark:text-purple-300 font-semibold">
                Transposon: {mob.element_id || 'Starship'}
              </span>
            </div>
            <h3 className="text-lg font-bold text-slate-900 dark:text-white tracking-tight">
              Mobilized Secondary Metabolism Cargo (Horizontal Gene Transfer)
            </h3>
            <p className="text-xs text-slate-600 dark:text-slate-300 mt-1 max-w-2xl">
              starfish identified this BGC within or adjacent to a giant fungal Starship mobile element. Starships are known drivers of fungal chemical diversity, capable of cross-species mobilizing entire mega-synthetase clusters.
            </p>
          </div>

          <div className="flex items-center gap-4 bg-white/90 dark:bg-dark-900/90 border border-amber-500/30 rounded-xl p-3 shadow-xs">
            <div className="text-center">
              <div className="text-xs uppercase font-semibold text-slate-500 dark:text-slate-400">HGT Confidence</div>
              <div className="text-xl font-bold font-mono text-amber-600 dark:text-amber-400">{hgtDisplay}</div>
            </div>
            <div className="w-px h-8 bg-slate-300 dark:bg-slate-700" />
            <div className="text-center">
              <div className="text-xs uppercase font-semibold text-slate-500 dark:text-slate-400">BGC Distance</div>
              <div className="text-xl font-bold font-mono text-cyan-600 dark:text-cyan-400">
                {mob.distance_to_bgc === 0 ? 'Inside (0 bp)' : `${mob.distance_to_bgc.toLocaleString()} bp`}
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Grid of Key Features */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs sm:text-sm">
        {/* Card 1: Captain Gene */}
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-dark-900/90 p-4 space-y-2 shadow-xs">
          <div className="flex items-center gap-2 text-purple-600 dark:text-purple-400 font-semibold text-xs sm:text-sm">
            <Dna className="w-4 h-4" />
            <span>Captain Gene Identity</span>
          </div>
          <div className="text-sm font-bold font-mono text-slate-900 dark:text-slate-100">
            {mob.captain_gene || 'Unannotated'}
          </div>
          <p className="text-xs text-slate-600 dark:text-slate-400">
            Family: <span className="text-slate-800 dark:text-slate-200 font-mono font-semibold">{mob.captain_family || 'Unclassified'}</span>
          </p>
          <div className="text-xs text-slate-600 dark:text-slate-400">
            Catalyzes site-specific excision, circularization, and integration into genomic target sites.
          </div>
        </div>

        {/* Card 2: TIR Repeats & TSD */}
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-dark-900/90 p-4 space-y-2 shadow-xs">
          <div className="flex items-center gap-2 text-amber-600 dark:text-amber-400 font-semibold text-xs sm:text-sm">
            <Compass className="w-4 h-4" />
            <span>Flanking Repeats & Target Site</span>
          </div>
          <div>
            <span className="text-slate-600 dark:text-slate-400">TSD Motif: </span>
            <span className="font-mono text-amber-700 dark:text-amber-300 font-bold bg-slate-100 dark:bg-dark-950 px-2 py-0.5 rounded border border-slate-300 dark:border-slate-800">
              {mob.tsd_sequence || 'N/A'}
            </span>
          </div>
          {mob.tir_boundaries && (
            <div className="text-xs text-slate-700 dark:text-slate-300 font-mono">
              <span className="text-slate-600 dark:text-slate-400 font-sans">TIR Boundaries: </span>
              {formatCoords(mob.tir_boundaries[0], mob.tir_boundaries[1])}
            </div>
          )}
          <div className="text-xs text-slate-600 dark:text-slate-400">
            Flanking Terminal Inverted Repeats delimiting the autonomous mobilization boundary.
          </div>
        </div>

        {/* Card 3: Mobilized Cargo Genes */}
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-dark-900/90 p-4 space-y-2 shadow-xs">
          <div className="flex items-center gap-2 text-emerald-600 dark:text-emerald-400 font-semibold text-xs sm:text-sm">
            <ShieldCheck className="w-4 h-4" />
            <span>Cargo Gene Composition</span>
          </div>
          <div className="text-slate-700 dark:text-slate-300">
            Total Cluster Genes: <span className="font-bold text-slate-900 dark:text-white">{bgc.genes.length} CDS</span>
          </div>
          <div className="text-xs text-slate-600 dark:text-slate-400">
            Core Synthetases inside element:{' '}
            <span className="text-cyan-700 dark:text-cyan-300 font-medium">
              {bgc.genes.filter((g) => g.is_core).map((g) => g.gene_name || g.locus_tag).join(', ') || 'Detected'}
            </span>
          </div>
          <div className="text-xs text-slate-600 dark:text-slate-400">
            Predicted horizontal transfer unit conferring secondary metabolite fitness advantage.
          </div>
        </div>
      </div>
    </div>
  );
};
