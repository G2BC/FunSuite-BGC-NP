import React from 'react';
import { Tag, Compass, GitMerge } from 'lucide-react';
import { ChemicalClassification } from '../../types/bgc';
import { ClassyFireMatchNote } from '../common/ClassyFireMatchNote';
import { StructureScopeChip } from '../common/StructureScopeChip';
import { structureScope } from '../../utils/structureCompleteness';

interface ChemotaxonomyTreeProps {
  classification?: ChemicalClassification | null;
  consensusClass: string;
}

interface Level {
  label: string;
  val?: string | null;
  id?: string | null;
}

const LevelRow: React.FC<{ label: string; children: React.ReactNode }> = ({ label, children }) => (
  <div className="flex flex-col gap-1 sm:flex-row sm:items-start sm:gap-2.5">
    <div className="sm:w-20 sm:shrink-0 text-caption font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 sm:pt-0.5">
      {label}:
    </div>
    {children}
  </div>
);

/**
 * The ChemOnt (ClassyFire) and NPClassifier labels of one BGC's predicted structure. A tree with no label is never drawn (T429): the card
 * appears only for a service that answered, and for a cluster where neither did it is `null`, so the tab says which tool gave nothing and
 * why (`ClassificationTab`, `utils/toolStates.ts`) instead of a frame with nothing in it.
 */
export const ChemotaxonomyTree: React.FC<ChemotaxonomyTreeProps> = ({ classification }) => {
  if (!classification) return null;

  // ChemOnt identifiers travel with every label in metadata.classyfire (written by the Chemical Classification step from
  // the ClassyFire answer); they are shown next to the label when present, never invented.
  type ChemOntNode = { name?: string | null; chemont_id?: string | null };
  const classyfireMeta = (classification.metadata as unknown as { classyfire?: Record<string, unknown> } | undefined)
    ?.classyfire;
  const chemontId = (level: string): string | null => {
    const node = classyfireMeta?.[level] as ChemOntNode | null | undefined;
    return node && typeof node.chemont_id === 'string' ? node.chemont_id : null;
  };
  const classyLevels: Level[] = [
    { label: 'Kingdom', val: classification.classyfire_kingdom, id: chemontId('kingdom') },
    { label: 'Superclass', val: classification.classyfire_superclass, id: chemontId('superclass') },
    { label: 'Class', val: classification.classyfire_class, id: chemontId('class') },
    { label: 'Subclass', val: classification.classyfire_subclass, id: chemontId('subclass') },
  ].filter((lvl) => lvl.val);

  const npLevels: Level[] = [
    { label: 'Pathway', val: classification.npclassifier_pathway },
    { label: 'Superclass', val: classification.npclassifier_superclass },
    { label: 'Class', val: classification.npclassifier_class },
  ].filter((lvl) => lvl.val);

  if (classyLevels.length === 0 && npLevels.length === 0) return null;

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 p-6 shadow-sm space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between pb-4 border-b border-slate-100 dark:border-slate-800">
        <div className="flex items-center gap-2.5">
          <div className="p-2 rounded-xl bg-blue-50 dark:bg-blue-950/50 border border-blue-200 dark:border-blue-800 text-blue-600 dark:text-blue-400">
            <Compass className="w-5 h-5" />
          </div>
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <h3 className="text-base font-bold text-slate-800 dark:text-slate-100">
              Hierarchical Natural Product Chemotaxonomy
            </h3>
            {/* T454: the classes are of the predicted core scaffold, not of the final metabolite */}
            <StructureScopeChip view={structureScope(classification, 'classes')} />
          </div>
        </div>

        {/* Confidence Badge */}
        {classification.confidence !== undefined && classification.confidence !== null && (
          <span className="px-3 py-1 rounded-full text-xs font-bold bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800">
            Confidence: {(classification.confidence * 100).toFixed(0)}%
          </span>
        )}
      </div>

      {/* The taxonomies of the services that answered; a service that gave no label is listed by the tab, with its reason. */}
      <div className={`grid grid-cols-1 gap-6 ${classyLevels.length > 0 && npLevels.length > 0 ? 'md:grid-cols-2' : ''}`}>
        {classyLevels.length > 0 && (
          <div className="p-5 rounded-xl bg-slate-50/70 dark:bg-dark-950/60 border border-slate-200/80 dark:border-slate-800/80">
            <div className="flex items-center gap-2 mb-3">
              <Tag className="w-4 h-4 text-blue-600 dark:text-blue-400" />
              <h4 className="text-sm font-bold text-slate-800 dark:text-slate-100">
                ClassyFire Taxonomy
              </h4>
              <span className="text-caption font-mono text-slate-600 dark:text-slate-400 ml-auto">ChemOnt, rule-based</span>
            </div>

            {/* T462: how the answer was matched to the structure; a class of the compound without stereochemistry says so */}
            <ClassyFireMatchNote classification={classification} />

            <div className="space-y-2.5">
              {classyLevels.map((lvl) => (
                <LevelRow key={lvl.label} label={lvl.label}>
                  {/* T165: below `sm` the level name sits above its chip, and `min-w-0` lets the chip shrink below its
                      longest word with the two spans wrapping, so a long class name beside its `CHEMONTID:0000002`
                      identifier cannot push the page wider than a phone (435 px at 390 and at 320). */}
                  <div className="px-2.5 py-1 rounded-lg bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800 text-xs font-semibold text-slate-800 dark:text-slate-200 shadow-sm min-w-0 flex-1 flex flex-wrap items-center justify-between gap-x-2 gap-y-0.5">
                    <span className="min-w-0 break-words [overflow-wrap:anywhere]">{lvl.val}</span>
                    {lvl.id && (
                      <span className="min-w-0 text-caption font-mono font-normal text-slate-600 dark:text-slate-400 break-words [overflow-wrap:anywhere]">{lvl.id}</span>
                    )}
                  </div>
                </LevelRow>
              ))}
            </div>
          </div>
        )}

        {npLevels.length > 0 && (
          <div className="p-5 rounded-xl bg-slate-50/70 dark:bg-dark-950/60 border border-slate-200/80 dark:border-slate-800/80">
            <div className="flex items-center gap-2 mb-3">
              <GitMerge className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
              <h4 className="text-sm font-bold text-slate-800 dark:text-slate-100">
                NPClassifier Ontology
              </h4>
              <span className="text-caption font-mono text-slate-500 dark:text-slate-400 ml-auto">Deep Learning</span>
            </div>

            <div className="space-y-2.5">
              {npLevels.map((lvl) => (
                <LevelRow key={lvl.label} label={lvl.label}>
                  <div className="px-2.5 py-1 rounded-lg bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800 text-xs font-semibold text-emerald-700 dark:text-emerald-300 shadow-sm min-w-0 flex-1 break-words [overflow-wrap:anywhere]">
                    {lvl.val}
                  </div>
                </LevelRow>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
