import React from 'react';
import { Tag, Compass, GitMerge, Award, Info } from 'lucide-react';
import { ChemicalClassification } from '../../types/bgc';
import { PartialStructureNotice } from '../common/PartialStructure';
import { PARTIAL_STRUCTURE_CONSEQUENCE, partialStructure, withheldReason } from '../../utils/structureCompleteness';
import { serviceReason } from '../../utils/serviceReasons';

interface ChemotaxonomyTreeProps {
  classification?: ChemicalClassification | null;
  consensusClass: string;
}

export const ChemotaxonomyTree: React.FC<ChemotaxonomyTreeProps> = ({
  classification,
  consensusClass,
}) => {
  if (!classification) {
    return (
      <div className="p-8 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-dark-900/80 text-center shadow-sm">
        <Compass className="w-12 h-12 text-slate-500 dark:text-slate-400 mx-auto mb-3 animate-pulse" aria-hidden="true" />
        <h4 className="text-sm font-semibold text-slate-700 dark:text-slate-300">
          No Chemical Classification Available
        </h4>
        <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 max-w-md mx-auto">
          The Chemical Classification step has not run for this BGC, so no NPClassifier or ClassyFire answer is available.
        </p>
      </div>
    );
  }

  // ChemOnt identifiers travel with every label in metadata.classyfire (written by the Chemical Classification step from
  // the ClassyFire answer); they are shown next to the label when present, never invented.
  type ChemOntNode = { name?: string | null; chemont_id?: string | null };
  const classyfireMeta = (classification.metadata as unknown as { classyfire?: Record<string, unknown> } | undefined)
    ?.classyfire;
  const chemontId = (level: string): string | null => {
    const node = classyfireMeta?.[level] as ChemOntNode | null | undefined;
    return node && typeof node.chemont_id === 'string' ? node.chemont_id : null;
  };
  const classyLevels = [
    { label: 'Kingdom', val: classification.classyfire_kingdom, id: chemontId('kingdom') },
    { label: 'Superclass', val: classification.classyfire_superclass, id: chemontId('superclass') },
    { label: 'Class', val: classification.classyfire_class, id: chemontId('class') },
    { label: 'Subclass', val: classification.classyfire_subclass, id: chemontId('subclass') },
  ].filter((lvl) => lvl.val);

  // The Chemical Classification step copies the MIBiG hit's KnownClusterBlast `cluster_type` verbatim (T106): a biosynthetic
  // class (`PKS`, `NRPS:Type I`, `terpene`), not a ChemOnt or NPClassifier class. When it is null,
  // `metadata.mibig_chemical_class_reason` says why (no hit, a FunBGCeX hit that carries no class,
  // or a BGC Mining report the Chemical Classification step could not read); reports older than T106 have no reason.
  const mibigReason =
    typeof classification.metadata?.mibig_chemical_class_reason === 'string'
      ? classification.metadata.mibig_chemical_class_reason
      : null;

  const npLevels = [
    { label: 'Pathway', val: classification.npclassifier_pathway },
    { label: 'Superclass', val: classification.npclassifier_superclass },
    { label: 'Class', val: classification.npclassifier_class },
  ].filter((lvl) => lvl.val);

  // T113: a partial structure (a wildcard atom) is sent to neither service; each records why.
  const partial = partialStructure(classification);
  const classyfireWithheld = withheldReason(classification, 'classyfire');
  const npclassifierWithheld = withheldReason(classification, 'npclassifier');
  // T141: why the service gave no answer for this BGC (its failure message, a skipped run, no SMILES),
  // recorded by the Chemical Classification step in `metadata.classyfire_error` / `.npclassifier_error`. A report older than T141
  // has none, and the generic sentence below stays.
  const classyfireReason = serviceReason(classification, 'classyfire');
  const npclassifierReason = serviceReason(classification, 'npclassifier');

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 p-6 shadow-sm space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between pb-4 border-b border-slate-100 dark:border-slate-800">
        <div className="flex items-center gap-2.5">
          <div className="p-2 rounded-xl bg-blue-50 dark:bg-blue-950/50 border border-blue-200 dark:border-blue-800 text-blue-600 dark:text-blue-400">
            <Compass className="w-5 h-5" />
          </div>
          <div>
            <h3 className="text-base font-bold text-slate-800 dark:text-slate-100">
              Hierarchical Natural Product Chemotaxonomy
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
              NPClassifier (upstream, run locally) and ClassyFire ChemOnt (REST) ontologies of the predicted SMILES
            </p>
          </div>
        </div>

        {/* Confidence Badge */}
        {classification.confidence !== undefined && classification.confidence !== null && (
          <span className="px-3 py-1 rounded-full text-xs font-bold bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800">
            Confidence: {(classification.confidence * 100).toFixed(0)}%
          </span>
        )}
      </div>

      {partial && <PartialStructureNotice completeness={partial} consequence={PARTIAL_STRUCTURE_CONSEQUENCE.chemicalClassification} />}

      {/* Row 1: Dual Taxonomies */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {/* ClassyFire Taxonomy Card */}
        <div className="p-5 rounded-xl bg-slate-50/70 dark:bg-dark-950/60 border border-slate-200/80 dark:border-slate-800/80">
          <div className="flex items-center gap-2 mb-3">
            <Tag className="w-4 h-4 text-blue-600 dark:text-blue-400" />
            <h4 className="text-sm font-bold text-slate-800 dark:text-slate-100">
              ClassyFire Taxonomy
            </h4>
            <span className="text-caption font-mono text-slate-600 dark:text-slate-400 ml-auto">ChemOnt, rule-based</span>
          </div>

          <div className="space-y-2.5">
            {classyLevels.length > 0 ? (
              classyLevels.map((lvl, idx) => (
                <div key={idx} className="flex flex-col gap-1 sm:flex-row sm:items-start sm:gap-2.5">
                  <div className="sm:w-20 sm:shrink-0 text-caption font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 sm:pt-0.5">
                    {lvl.label}:
                  </div>
                  {/* T165: below `sm` the level name sits above its chip, and `min-w-0` lets the chip shrink below its
                      longest word with the two spans wrapping, so a long class name beside its `CHEMONTID:0000002`
                      identifier cannot push the page wider than a phone (435 px at 390 and at 320). */}
                  <div className="px-2.5 py-1 rounded-lg bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800 text-xs font-semibold text-slate-800 dark:text-slate-200 shadow-sm min-w-0 flex-1 flex flex-wrap items-center justify-between gap-x-2 gap-y-0.5">
                    <span className="min-w-0 break-words [overflow-wrap:anywhere]">{lvl.val}</span>
                    {lvl.id && (
                      <span className="min-w-0 text-caption font-mono font-normal text-slate-600 dark:text-slate-400 break-words [overflow-wrap:anywhere]">{lvl.id}</span>
                    )}
                  </div>
                </div>
              ))
            ) : classyfireWithheld ? (
              <div className="text-xs text-slate-700 dark:text-slate-300 break-words" data-testid="classyfire-withheld">
                <span className="font-semibold">ClassyFire was not asked: </span>
                {classyfireWithheld}.
              </div>
            ) : classyfireReason ? (
              <div className="text-xs text-slate-700 dark:text-slate-300 break-words [overflow-wrap:anywhere]" data-testid="classyfire-error">
                <span className="font-semibold">No ClassyFire classification for this BGC: </span>
                {classyfireReason.message}{' '}
                {classyfireReason.httpStatus !== null && (
                  <span className="ml-1.5 text-caption font-mono text-slate-600 dark:text-slate-400">(HTTP {classyfireReason.httpStatus})</span>
                )}
              </div>
            ) : (
              <div className="text-xs text-slate-600 dark:text-slate-400 italic">
                No ClassyFire classification: the BGC has no predicted SMILES, the service was skipped, or it holds no entity for this structure.
              </div>
            )}
          </div>
        </div>

        {/* NPClassifier Natural Product Ontology */}
        <div className="p-5 rounded-xl bg-slate-50/70 dark:bg-dark-950/60 border border-slate-200/80 dark:border-slate-800/80">
          <div className="flex items-center gap-2 mb-3">
            <GitMerge className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
            <h4 className="text-sm font-bold text-slate-800 dark:text-slate-100">
              NPClassifier Ontology
            </h4>
            <span className="text-caption font-mono text-slate-500 dark:text-slate-400 ml-auto">Deep Learning</span>
          </div>

          <div className="space-y-2.5">
            {npLevels.length > 0 ? (
              npLevels.map((lvl, idx) => (
                <div key={idx} className="flex flex-col gap-1 sm:flex-row sm:items-start sm:gap-2.5">
                  <div className="sm:w-20 sm:shrink-0 text-caption font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 sm:pt-0.5">
                    {lvl.label}:
                  </div>
                  <div className="px-2.5 py-1 rounded-lg bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800 text-xs font-semibold text-emerald-700 dark:text-emerald-300 shadow-sm min-w-0 flex-1 break-words [overflow-wrap:anywhere]">
                    {lvl.val}
                  </div>
                </div>
              ))
            ) : npclassifierWithheld ? (
              <div className="text-xs text-slate-700 dark:text-slate-300 break-words" data-testid="npclassifier-withheld">
                <span className="font-semibold">NPClassifier was not asked: </span>
                {npclassifierWithheld}.
              </div>
            ) : npclassifierReason ? (
              <div className="text-xs text-slate-700 dark:text-slate-300 break-words [overflow-wrap:anywhere]" data-testid="npclassifier-error">
                <span className="font-semibold">No NPClassifier ontology for this BGC: </span>
                {npclassifierReason.message}{' '}
                {npclassifierReason.httpStatus !== null && (
                  <span className="ml-1.5 text-caption font-mono text-slate-600 dark:text-slate-400">(HTTP {npclassifierReason.httpStatus})</span>
                )}
              </div>
            ) : (
              <div className="text-xs text-slate-600 dark:text-slate-400 italic">No NPClassifier ontology: the BGC has no predicted SMILES, NP-Classifier was skipped, or it failed on this SMILES.</div>
            )}
          </div>
        </div>
      </div>

      {/* Row 2: Scaffold Topology & MIBiG Mapping */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2">
        <div className="p-4 rounded-xl bg-slate-50 dark:bg-dark-950/40 border border-slate-200 dark:border-slate-800">
          <div className="text-caption uppercase tracking-wider text-slate-500 dark:text-slate-400 font-bold mb-1">
            Structural Scaffold Topology
          </div>
          <div className="text-sm font-bold text-slate-800 dark:text-slate-100 font-mono">
            {classification.scaffold_family || 'Not computed'}
          </div>
        </div>

        <div className="p-4 rounded-xl bg-slate-50 dark:bg-dark-950/40 border border-slate-200 dark:border-slate-800">
          <div className="text-caption uppercase tracking-wider text-slate-500 dark:text-slate-400 font-bold mb-1">
            MIBiG Biosynthetic Class (KnownClusterBlast)
          </div>
          {classification.mibig_chemical_class ? (
            <div className="text-sm font-bold text-cyan-700 dark:text-cyan-400 font-mono">
              {classification.mibig_chemical_class}
            </div>
          ) : (
            <div className="text-xs italic text-slate-600 dark:text-slate-400 break-words">
              {mibigReason ?? 'No class recorded for this BGC.'}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

