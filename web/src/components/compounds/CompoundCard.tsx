import React, { useId } from 'react';
import { Breakable } from '../common/Breakable';
import { CompoundMark } from '../common/CompoundMark';
import { StructureScopeChip } from '../common/StructureScopeChip';
import { ClassSwatch } from '../explorer/ClusterTableParts';
import { LipinskiChip, QedChip } from '../discovery/CuratedPropertyRows';
import { Drawing } from '../dashboard/sections/ChemicalStructuresSection';
import type { CompoundEntry } from '../../utils/compoundsView';
import type { CompoundMarkSpec } from '../../utils/compoundMarks';
import { STEREO_FREE_CLASS_TEXT } from '../../utils/classyfireMatch';
import { bgcLinkProps } from '../../utils/openBgc';

/** The sentence under a drawing the pipeline made none of: the producer's own words, or one fixed word where it recorded none. */
const NO_DRAWING = 'no drawing recorded';

/** One level of a hierarchy per line, as the tool answered it; a tool that gave this compound no label has no line (nothing empty is drawn). */
const ClassLine: React.FC<{ tool: string; levels: string[]; stereoFree?: boolean }> = ({ tool, levels, stereoFree = false }) => {
  if (levels.length === 0) return null;
  return (
    <p className="m-0 [overflow-wrap:anywhere]" data-testid={`compound-${tool === 'ClassyFire' ? 'classyfire' : 'npclassifier'}`}>
      <span className="text-caption text-slate-600 dark:text-slate-400">{tool} </span>
      {levels.join(' / ')}
      {stereoFree && (
        <span title={STEREO_FREE_CLASS_TEXT} className="ml-0.5 align-super text-caption font-bold text-amber-800 dark:text-amber-300">
          †<span className="sr-only">: {STEREO_FREE_CLASS_TEXT}</span>
        </span>
      )}
    </p>
  );
};

const Labelled: React.FC<{ label: string; children: React.ReactNode }> = ({ label, children }) => (
  <span className="inline-flex items-center gap-1">
    <span className="text-caption text-slate-600 dark:text-slate-400">{label}</span>
    {children}
  </span>
);

/**
 * One compound of the `Compounds` view (T807; `utils/compoundsView.ts` decides every word and number, this draws it). The card is the dashboard's, with the cluster the compound comes from and its
 * classes and properties: the pipeline's drawing as an image (`structureImageSrc`, never markup), the compound's mark and name, its formula and mass (a predicted scaffold: its monomers), the cluster
 * (a link, the card's one control, to the cluster's Chemical Structure view) with its class, what the structure is (a curated structure of record by its basis, a predicted structure as the Core scaffold,
 * and Partial where a wildcard atom stands for an unassigned module), where it came from, the classes each classifier answered, the properties a tool computed and the structure route. A line a record
 * has no value for is not drawn: a property is never a dash and never 0. The top border is the compound's mark colour, the one it has on the dashboard.
 */
export const CompoundCard: React.FC<{ entry: CompoundEntry; mark: CompoundMarkSpec }> = ({ entry, mark }) => {
  const nameId = useId();
  const link = bgcLinkProps(entry.clusterId, 'structure');
  const hasProperties = entry.qed !== null || entry.logp !== null || entry.tpsa !== null || entry.lipinski !== null;
  const hasChips = (entry.kind === 'curated' && entry.basis !== null) || entry.scope !== null || entry.partial;
  return (
    <li className="min-w-0">
      <article
        aria-labelledby={nameId}
        data-testid="compound-card"
        data-kind={entry.kind}
        className="flex h-full flex-col gap-1.5 rounded-lg border border-slate-200 border-t-[3px] bg-white p-2 text-xs text-slate-900 dark:border-slate-800 dark:bg-dark-900 dark:text-slate-100"
        style={{ borderTopColor: mark.tone }}
      >
        <div className="flex h-[170px] items-center justify-center">
          {entry.drawing !== null ? <Drawing markup={entry.drawing} alt={entry.alt} /> : <span className="text-caption text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]">{entry.drawingNote ?? NO_DRAWING}</span>}
        </div>

        <h4 id={nameId} className="m-0 inline-flex items-start gap-1.5 text-sm font-semibold [overflow-wrap:anywhere]">
          <span className="mt-1 flex-none">
            <CompoundMark spec={mark} />
          </span>
          {entry.name}
        </h4>
        {entry.facts !== '' && <p className="m-0 font-mono text-caption text-slate-600 dark:text-slate-400">{entry.facts}</p>}

        <p className="m-0 flex flex-wrap items-center gap-x-2 gap-y-0.5">
          <a
            href={link.href}
            onClick={link.onClick}
            aria-label={`Open cluster ${entry.clusterId}, its Chemical Structure view`}
            className="inline-flex min-h-6 items-center rounded-sm font-mono font-semibold text-cyan-700 dark:text-cyan-300 underline-offset-2 hover:underline [overflow-wrap:anywhere] focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
          >
            <span>
              <Breakable text={entry.clusterId} />
            </span>
          </a>
          <ClassSwatch word={entry.classWord} />
        </p>

        {hasChips && (
          <p className="m-0 flex flex-wrap items-center gap-x-1.5 gap-y-1">
            {entry.kind === 'curated' && entry.basis !== null && (
              <span className="inline-flex max-w-full items-center rounded-md border border-cyan-700 bg-cyan-50 px-2 py-0.5 text-caption font-bold text-cyan-900 dark:border-cyan-500 dark:bg-cyan-950/60 dark:text-cyan-200" data-testid="compound-basis">
                {entry.basis}
              </span>
            )}
            <StructureScopeChip view={entry.scope} />
            {entry.partial && (
              <span
                className="inline-flex items-center rounded-md border border-amber-300 bg-amber-50 px-2 py-0.5 text-caption font-bold text-amber-800 dark:border-amber-800 dark:bg-amber-950/60 dark:text-amber-300"
                title="Partial structure: a wildcard atom stands for an unassigned module"
                data-testid="compound-partial"
              >
                Partial
              </span>
            )}
          </p>
        )}
        <p className="m-0 text-caption text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]">{entry.source}</p>

        {(entry.npclassifier.length > 0 || entry.classyfire.length > 0) && (
          <div className="space-y-0.5" data-testid="compound-classes">
            <ClassLine tool="NP-Classifier" levels={entry.npclassifier} />
            <ClassLine tool="ClassyFire" levels={entry.classyfire} stereoFree={entry.stereoFree} />
          </div>
        )}

        {(hasProperties || entry.topBioactivity !== null) && (
          <p className="m-0 flex flex-wrap items-center gap-x-2.5 gap-y-1" data-testid="compound-properties">
            {entry.qed !== null && (
              <Labelled label="QED">
                <QedChip qed={entry.qed} />
              </Labelled>
            )}
            {entry.logp !== null && (
              <Labelled label="LogP">
                <span className="font-mono">{entry.logp.toFixed(2)}</span>
              </Labelled>
            )}
            {entry.tpsa !== null && (
              <Labelled label="TPSA">
                <span className="font-mono">{entry.tpsa.toFixed(1)} Å²</span>
              </Labelled>
            )}
            {entry.lipinski !== null && <LipinskiChip violations={entry.lipinski} />}
            {entry.topBioactivity !== null && (
              <Labelled label="Top bioactivity">
                <span className="font-semibold">
                  {entry.topBioactivity.short} <span className="font-mono text-caption font-bold text-cyan-700 dark:text-cyan-400">({(entry.topBioactivity.val * 100).toFixed(0)}%)</span>
                </span>
              </Labelled>
            )}
          </p>
        )}

        <p className="m-0 mt-auto text-caption text-slate-600 dark:text-slate-400">
          Structure route <span className="font-medium text-slate-900 dark:text-slate-100">{entry.routeWord}</span>
        </p>
      </article>
    </li>
  );
};
