import React, { useState } from 'react';
import { Atom, Copy, Check, ArrowUpRight, Info } from 'lucide-react';
import { ConsolidatedBGC } from '../../types/bgc';
import { topBioactivityScore } from '../../utils/bioactivityScores';
import { BgcMapCaveat } from '../common/BgcMapCaveat';
import { ToolStateCell } from '../common/ToolStateNote';
import { StereoFreeClassCaption } from '../common/StereoFreeClassCaption';
import { showsStereoFreeClass } from '../../utils/classyfireMatch';
import { diagramMissingReason } from '../../utils/chemicalStructureRecord';
import { bgcStructureScope, isPartialStructure } from '../../utils/structureCompleteness';
import { StructureScopeChip } from '../common/StructureScopeChip';
import { naturalSize, structureImageSrc } from '../../utils/structureSvg';
import { structureOfRecordView } from '../../utils/structureOfRecord';
import { structureToolState } from '../../utils/toolStates';
import { galleryEntries, type GalleryEntry } from '../../utils/structureGallery';
import { CuratedClusterCard } from './CuratedClusterCard';
import { ClustersWithoutStructure } from './ClustersWithoutStructure';
import { bgcLinkProps, clickedControl } from '../../utils/openBgc';

interface MoleculeGalleryProps {
  bgcs: ConsolidatedBGC[];
  onInspectBgc: (id: string) => void;
  /** T231: when a structure-route filter is on and chooses no cluster, why (from `routeFilterEmptyNote`). */
  emptyReason?: string | null;
  /** T768: something was chosen (a route, or all clusters): the clusters that hold no structure are listed beside the ones that do (`listsClustersWithoutStructure`). */
  listWithoutStructure?: boolean;
}

export const MoleculeGallery: React.FC<MoleculeGalleryProps> = ({ bgcs, onInspectBgc, emptyReason = null, listWithoutStructure = false }) => {
  const [copiedId, setCopiedId] = useState<string | null>(null);

  // T768: a cluster is its curated compounds (the structure of record), Chemical Structure's prediction, or no structure (`utils/structureGallery.ts`)
  const entries = galleryEntries(bgcs);
  const drawn = entries.filter((entry): entry is Exclude<GalleryEntry, { kind: 'none' }> => entry.kind !== 'none');
  // how many 2D structures the library holds: each predicted cluster has one, a curated cluster as many as it has compounds with a structure
  const structureTotal = drawn.reduce((total, entry) => total + (entry.kind === 'curated' ? entry.record.structures.length : 1), 0);
  const withoutStructure = listWithoutStructure ? entries.flatMap((entry) => (entry.kind === 'none' ? [entry] : [])) : [];
  // the clusters that have a predicted structure of their own (the scopes, the count of the cards drawn below)
  const moleculeBgcs = entries.flatMap((entry) => (entry.kind === 'predicted' ? [entry.bgc] : []));

  // The scopes the clusters record, one view each (T454): a gallery of one report holds one, an older report none
  const scopes = moleculeBgcs
    .map((b) => bgcStructureScope(b, 'structures'))
    .filter((view, index, all): view is NonNullable<typeof view> => view !== null && all.findIndex((other) => other?.scope === view.scope) === index);

  const handleCopy = (id: string, smiles: string, e: React.MouseEvent) => {
    e.stopPropagation();
    navigator.clipboard.writeText(smiles);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1800);
  };

  // No structure to draw, no gallery (T430, decision 52): a card with an animated icon and a sentence is not drawn. When a filter chose the
  // clusters, one plain statement says why none holds a structure (the route's own words, `routeFilterEmptyNote`); the page's
  // `ToolStatesPanel` says what RAIChU did over the whole sample and why.
  if (drawn.length === 0 && withoutStructure.length === 0) {
    return (
      <p
        role="note"
        data-testid="gallery-empty-reason"
        className="flex items-start gap-2 text-xs leading-relaxed text-slate-700 dark:text-slate-300"
      >
        <Info className="w-4 h-4 mt-0.5 shrink-0 text-slate-600 dark:text-slate-400" aria-hidden="true" />
        <span className="min-w-0 [overflow-wrap:anywhere]">
          {emptyReason ?? 'No cluster is chosen by the filter.'}
        </span>
      </p>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <Atom className="w-4 h-4 text-cyan-600 dark:text-cyan-400" aria-hidden="true" />
          <h4 className="text-sm font-bold text-slate-900 dark:text-slate-100">
            {drawn.length > 0 ? 'Natural Product Chemical Library & 2D Scaffolds' : 'Clusters without a structure'}
          </h4>
          {drawn.length > 0 && (
            <span className="px-2 py-0.5 rounded-full text-xs font-semibold bg-cyan-100 dark:bg-cyan-950/60 text-cyan-800 dark:text-cyan-300 border border-cyan-300 dark:border-cyan-800">
              {structureTotal} {structureTotal === 1 ? 'Structure' : 'Structures'}
            </span>
          )}
          {drawn.length > 0 && withoutStructure.length > 0 && (
            <span data-testid="gallery-without-structure-count" className="px-2 py-0.5 rounded-full text-xs font-semibold bg-slate-100 dark:bg-dark-800 text-slate-800 dark:text-slate-200 border border-slate-400 dark:border-slate-600">
              {withoutStructure.length} without a structure
            </span>
          )}
          {/* T454: what the structures are (core scaffolds: no tailoring is modelled), once for the gallery, one chip for each scope its clusters record */}
          {scopes.map((view) => (
            <StructureScopeChip key={view.scope} view={view} />
          ))}
        </div>
      </div>

      {/* the user's decision of 2026-10-28 (T455): a BGC-MAP tile is never shown without what is known of its correctness; said once for the gallery */}
      {moleculeBgcs.some((b) => b.structure_prediction?.bgc_map_match_score != null) && <BgcMapCaveat />}

      {/* Grid of Molecule Cards: a cluster of a curated structure of record is its curated compounds (T768), the others Chemical Structure's prediction */}
      {drawn.length > 0 && (
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
        {drawn.map((entry) => {
          if (entry.kind === 'curated') return <CuratedClusterCard key={entry.bgc.consolidated_id} entry={entry} />;
          const b = entry.bgc;
          const sp = b.structure_prediction!;
          const bp = b.bioactivity_properties;
          const cc = b.chemical_classification;
          const smiles = sp.predicted_structure_smiles || '';
          const svgContent = sp.raichu_product_svg_content || sp.raichu_svg || undefined;
          const qed = bp?.qed;
          const mapScore = sp.bgc_map_match_score;
          const hasMapScore = mapScore !== null && mapScore !== undefined;
          const mapState = structureToolState(sp, 'bgc_map');
          const isCopied = copiedId === b.consolidated_id;
          const topBio = topBioactivityScore(bp);
          // T113: a structure with a wildcard atom is a fragment; it is drawn, never scored.
          const partial = isPartialStructure(sp);
          const hasQed = qed !== null && qed !== undefined;
          // the tiles of a tool that gave this cluster nothing are not drawn (the funnel above and the tool states say why); only BGC-MAP's
          // keeps its place with its state word, because the page's statement for the Chemical Structure tools is on this page
          const metrics = [hasMapScore || mapState !== null, hasQed, topBio !== null].filter(Boolean).length;

          return (
            // a click anywhere on the card opens the cluster; the keyboard and the middle button have the cluster's id, a real link (T794)
            <div
              key={b.consolidated_id}
              onClick={(e) => {
                if (!clickedControl(e)) onInspectBgc(b.consolidated_id);
              }}
              className="group rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 hover:border-cyan-400 dark:hover:border-cyan-600 hover:shadow-lg transition-all p-5 flex flex-col justify-between cursor-pointer relative overflow-hidden"
            >
              {/* Card Header: BGC ID, Class Badge, Inspect Arrow */}
              <div>
                <div className="flex items-center justify-between gap-2 mb-3">
                  <div>
                    <a
                      {...bgcLinkProps(b.consolidated_id)}
                      aria-label={`Inspect molecule for cluster ${b.consolidated_id}`}
                      className="font-mono text-xs font-bold text-cyan-700 dark:text-cyan-300 group-hover:underline block w-fit rounded-sm focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                    >
                      {b.consolidated_id}
                    </a>
                    <span className="text-caption font-medium text-slate-600 dark:text-slate-400">
                      {b.scaffold}
                    </span>
                  </div>

                  <div className="flex items-center gap-1.5">
                    {/* T602: the structure of record of this cluster is curated; the structure drawn is the Chemical Structure step's prediction, kept as a benchmark */}
                    {structureOfRecordView(sp)?.superseded && (
                      <span
                        className="px-2 py-0.5 rounded-md bg-cyan-50 dark:bg-cyan-950/60 border border-cyan-700 dark:border-cyan-500 text-caption font-bold text-cyan-900 dark:text-cyan-200"
                        data-testid="gallery-benchmark-badge"
                      >
                        Benchmark prediction
                      </span>
                    )}
                    {partial && (
                      <span
                        className="px-2 py-0.5 rounded-md bg-amber-50 dark:bg-amber-950/60 border border-amber-300 dark:border-amber-800 text-caption font-bold text-amber-800 dark:text-amber-300"
                        title="Partial structure: a wildcard atom stands for an unassigned module"
                      >
                        Partial
                      </span>
                    )}
                    <span className="px-2 py-0.5 rounded-md bg-slate-100 dark:bg-dark-800 border border-slate-200 dark:border-slate-700 text-caption font-bold text-slate-800 dark:text-slate-300">
                      {b.consensus_class}
                    </span>
                    <div className="p-1 rounded-md text-slate-500 dark:text-slate-400 group-hover:text-cyan-700 dark:group-hover:text-cyan-400 group-hover:bg-cyan-50 dark:group-hover:bg-cyan-950/50 transition-colors">
                      <ArrowUpRight className="w-4 h-4" aria-hidden="true" />
                    </div>
                  </div>
                </div>

                {/* 2D Chemical Drawing Area */}
                <div className="relative w-full rounded-xl bg-slate-50/80 dark:bg-dark-950/60 border border-slate-100 dark:border-slate-800/80 p-3 flex items-center justify-center overflow-hidden mb-3">
                  {svgContent ? (
                    /* T246: an image, never injected markup; it says nothing the card's own name does not (the card is the button) */
                    <div className="w-full h-full flex items-center justify-center">
                      <img
                        src={structureImageSrc(svgContent)}
                        alt=""
                        draggable={false}
                        style={naturalSize(svgContent) ?? undefined}
                        className="block max-w-full object-contain dark:filter dark:invert dark:hue-rotate-180"
                      />
                    </div>
                  ) : (
                    <div className="text-center p-2">
                      <Atom className="w-10 h-10 text-cyan-700/80 dark:text-cyan-500/60 mx-auto mb-2" aria-hidden="true" />
                      <code className="text-caption font-mono text-cyan-700 dark:text-cyan-300 block truncate max-w-full font-bold">
                        {smiles}
                      </code>
                      {/* the structure is here, its drawing is not: say why, in the record's words (T430) */}
                      <span className="mt-1 block text-caption text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]" data-testid="gallery-diagram-missing">
                        No diagram: {diagramMissingReason(sp)}
                      </span>
                    </div>
                  )}

                  {/* Copy SMILES Floating Button */}
                  <button
                    type="button"
                    onClick={(e) => handleCopy(b.consolidated_id, smiles, e)}
                    className="absolute bottom-2 right-2 p-1.5 rounded-lg bg-white/90 dark:bg-dark-900/90 border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-300 hover:text-cyan-700 dark:hover:text-cyan-400 hover:border-cyan-400 shadow-sm text-caption font-semibold flex items-center gap-1 transition-all cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                    title="Copy SMILES"
                    aria-label={`Copy SMILES for ${b.consolidated_id}`}
                  >
                    {isCopied ? <Check className="w-3 h-3 text-emerald-600 dark:text-emerald-500" aria-hidden="true" /> : <Copy className="w-3 h-3" aria-hidden="true" />}
                    <span>{isCopied ? 'Copied' : 'SMILES'}</span>
                  </button>
                </div>

                {/* Chemotaxonomy summary: the class a tool recorded; no invented label for a cluster that has none (T430) */}
                {(cc?.npclassifier_class || cc?.classyfire_class || cc?.scaffold_family || partial) && (
                  <div className="text-xs font-semibold text-slate-800 dark:text-slate-200 truncate mb-2">
                    {cc?.npclassifier_class || cc?.classyfire_class || cc?.scaffold_family || 'Partial structure (not classified)'}
                  </div>
                )}
                {/* T462: the class printed is ClassyFire's and the service answered the compound without its stereochemistry */}
                {showsStereoFreeClass(cc) && <StereoFreeClassCaption />}
              </div>

              {/* Bottom Metrics Bar: a tile for each value; BGC-MAP's tile names its state when it has no score (T430) */}
              {metrics > 0 && (
                <div className={`pt-3 border-t border-slate-100 dark:border-slate-800 grid ${metrics === 1 ? 'grid-cols-1' : metrics === 2 ? 'grid-cols-2' : 'grid-cols-3'} gap-2 text-caption`}>
                  {/* BGC-MAP */}
                  {(hasMapScore || mapState !== null) && (
                    <div className="p-1.5 rounded-lg bg-slate-50 dark:bg-dark-950/60 border border-slate-200/50 dark:border-slate-800/50">
                      <span className="text-caption text-slate-600 dark:text-slate-400 block font-medium">BGC-MAP</span>
                      <span className="font-mono font-bold text-cyan-700 dark:text-cyan-400">
                        {hasMapScore ? (
                          `${(mapScore * 100).toFixed(0)}%`
                        ) : (
                          <ToolStateCell state={mapState!} step="chemical_structure" />
                        )}
                      </span>
                    </div>
                  )}

                  {/* QED */}
                  {hasQed && (
                    <div className="p-1.5 rounded-lg bg-slate-50 dark:bg-dark-950/60 border border-slate-200/50 dark:border-slate-800/50">
                      <span className="text-caption text-slate-600 dark:text-slate-400 block font-medium">QED Score</span>
                      <span className="font-mono font-bold text-slate-900 dark:text-slate-100">{qed.toFixed(2)}</span>
                    </div>
                  )}

                  {/* Top Bioactivity */}
                  {topBio && (
                    <div className="p-1.5 rounded-lg bg-slate-50 dark:bg-dark-950/60 border border-slate-200/50 dark:border-slate-800/50">
                      <span className="text-caption text-slate-600 dark:text-slate-400 block font-medium truncate">Top Bio</span>
                      <span className="font-semibold text-emerald-700 dark:text-emerald-400 truncate block" title={topBio.label}>
                        {topBio.short} {(topBio.val * 100).toFixed(0)}%
                      </span>
                    </div>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>
      )}

      {/* the clusters a chosen route holds that have no structure: one compact row each, with the route's word and reason (T768) */}
      <ClustersWithoutStructure entries={withoutStructure} />
    </div>
  );
};
