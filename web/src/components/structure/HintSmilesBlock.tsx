import React from 'react';
import { FlaskConical } from 'lucide-react';
import type { TierAStructurePrediction } from '../../types/bgc';
import {
  hintDrawingNone,
  HINT_DRAWING_REGION,
  HINT_TITLE,
  HINT_WILDCARD_KEY,
  hintDrawingName,
  hintDrawingNotFound,
  hintSmiles,
  type HintDrawingView,
  type HintGroupView,
} from '../../utils/structureRoute';
import { drawingBox, structureImageSrc } from '../../utils/structureSvg';
import { RuleLink } from '../common/RuleLink';

/**
 * PIKAChU's drawing of one hint (T245), as the Chemical Structure step made it and the server embedded it: the block's title right above it, the drawing
 * at its own size with its smallest text at the 12.33 px floor (`drawingBox`) in a labelled scroll region (T154: a figure wider than a
 * phone's card scrolls, it is never shrunk), an image named as antiSMASH's hint, not a prediction, inverted in the dark theme as the
 * structure canvas inverts RAIChU's drawing. It is an `<img>` (T246), never markup injected into the page: nothing in the file can run
 * script, load a resource or take the focus (its atom links are inert there, T173). The browser draws nothing of its own.
 */
const HintDrawing: React.FC<{ group: HintGroupView; drawing: Extract<HintDrawingView, { state: 'drawn' }> }> = ({ group, drawing }) => {
  const { markup } = drawing;
  const box = drawingBox(markup);
  return (
    <figure className="m-0 space-y-1.5" data-testid="hint-drawing">
      <div
        role="region"
        aria-label={HINT_DRAWING_REGION}
        tabIndex={0}
        className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-dark-900 p-2 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
      >
        <img
          src={structureImageSrc(markup)}
          alt={hintDrawingName(group)}
          data-testid="hint-drawing-image"
          draggable={false}
          style={box ? { width: box.width, height: box.height } : undefined}
          className="block max-w-none dark:filter dark:invert dark:hue-rotate-180"
        />
      </div>
      {group.completeness === 'fragment' && (
        <p className="text-xs text-amber-900 dark:text-amber-200 break-words" data-testid="hint-drawing-wildcard">
          {HINT_WILDCARD_KEY}
        </p>
      )}
    </figure>
  );
};

/**
 * antiSMASH's own core structure of the BGC's region (T236, decision D15): a hint, labelled as one. It chains the substrate of every
 * module once, in the gene order antiSMASH found, so it assumes a collinear assembly line; FunSuite did not predict it, no scorer
 * or service was run on it, and it is NEVER drawn on the structure canvas or in place of the prediction (the canvas is `RAIChU`'s,
 * for an Assembled cluster only). The SMILES is shown as text, as the report holds it, and a wildcard atom (`[*]`, a module no
 * predictor called) is flagged as the fragment it is (T113). Since T245 the Chemical Structure step draws each hint with PIKAChU and the report records
 * the drawing, which this block alone shows (`HintDrawing`), under the same title; a report written before it holds none, and the
 * block then reads exactly as it did (text only). Nothing is shown for a record without a route (an older report).
 */
export const HintSmilesBlock: React.FC<{ prediction?: TierAStructurePrediction | null }> = ({ prediction }) => {
  const view = hintSmiles(prediction);
  // No hint, no block (T430, decision 52): a card with "No antiSMASH core structure is recorded" in it is not drawn, and the tab says nothing instead (T629).
  if (!view || view.state !== 'hints') return null;
  return (
    <section
      aria-labelledby="hint-smiles-heading"
      data-testid="hint-smiles"
      className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 shadow-sm p-4 sm:p-6 space-y-3"
    >
      <div className="flex items-start gap-2">
        <FlaskConical className="w-4 h-4 mt-0.5 shrink-0 text-purple-700 dark:text-purple-400" aria-hidden="true" />
        <h4 id="hint-smiles-heading" className="min-w-0 text-sm font-bold text-slate-800 dark:text-slate-100 break-words">
          {HINT_TITLE}
        </h4>
        <span className="shrink-0 text-xs">
          <RuleLink id="CS-9" />
        </span>
      </div>

      <>
          <ul className="list-none space-y-3">
            {view.groups.map((group, index) => (
              <li
                key={index}
                data-testid="hint-smiles-entry"
                className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-dark-950/60 p-3 space-y-2"
              >
                {group.completeness === 'fragment' && (
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      data-testid="hint-fragment"
                      className="inline-block max-w-full border border-amber-700 dark:border-amber-500 bg-amber-50 dark:bg-amber-950/30 text-amber-900 dark:text-amber-200 font-semibold px-2 py-0.5 rounded-xl text-caption"
                    >
                      Fragment
                      {group.wildcardAtoms !== null &&
                        `: ${group.wildcardAtoms} wildcard ${group.wildcardAtoms === 1 ? 'atom' : 'atoms'}`}
                    </span>
                  </div>
                )}

                {group.drawing.state === 'drawn' && <HintDrawing group={group} drawing={group.drawing} />}
                {group.drawing.state === 'none' && (
                  <p className="text-xs italic text-slate-700 dark:text-slate-300 break-words" data-testid="hint-drawing-none">
                    {hintDrawingNone(group.drawing.reason)}
                  </p>
                )}
                {group.drawing.state === 'not_found' && (
                  <p className="text-xs italic text-slate-700 dark:text-slate-300 break-words [overflow-wrap:anywhere]" data-testid="hint-drawing-not-found">
                    {hintDrawingNotFound(group.drawing.file)}
                  </p>
                )}

                <code
                  data-testid="hint-smiles-text"
                  className="block rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-dark-900 px-3 py-2 font-mono text-xs font-bold text-slate-800 dark:text-slate-100 break-all select-all"
                >
                  {group.smiles}
                </code>
                {group.completenessReason && (
                  <p className="text-xs text-amber-900 dark:text-amber-200 break-words [overflow-wrap:anywhere]">
                    {group.completenessReason}.
                  </p>
                )}

                <dl className="grid grid-cols-1 sm:grid-cols-[auto_1fr] gap-x-4 gap-y-0.5 text-xs">
                  {group.polymer && (
                    <>
                      <dt className="text-slate-600 dark:text-slate-400">Polymer</dt>
                      <dd className="min-w-0 font-mono text-slate-800 dark:text-slate-200 break-words [overflow-wrap:anywhere]">{group.polymer}</dd>
                    </>
                  )}
                  {group.region && (
                    <>
                      <dt className="text-slate-600 dark:text-slate-400">Region</dt>
                      <dd className="min-w-0 font-mono text-slate-800 dark:text-slate-200 break-all">
                        {group.region}
                        {group.candidateClusters.length > 0 &&
                          `, candidate ${group.candidateClusters.length === 1 ? 'cluster' : 'clusters'} ${group.candidateClusters.join(', ')}`}
                      </dd>
                    </>
                  )}
                  {group.ordering.length > 0 && (
                    <>
                      <dt className="text-slate-600 dark:text-slate-400">Gene order assumed</dt>
                      <dd className="min-w-0 font-mono text-slate-800 dark:text-slate-200 break-words [overflow-wrap:anywhere]">
                        {group.ordering.join(' → ')}
                      </dd>
                    </>
                  )}
                  {group.dockingUsed !== null && (
                    <>
                      <dt className="text-slate-600 dark:text-slate-400">Docking domains used</dt>
                      <dd className="text-slate-800 dark:text-slate-200">{group.dockingUsed ? 'Yes' : 'No'}</dd>
                    </>
                  )}
                </dl>

                {(group.method || (group.drawing.state === 'drawn' && group.drawing.drawnBy)) && (
                  <p className="text-caption text-slate-600 dark:text-slate-400 break-words" data-testid="hint-smiles-provenance">
                    {group.method && <span className="font-mono">{group.method}</span>}
                    {group.method && group.drawing.state === 'drawn' && group.drawing.drawnBy ? ' · ' : ''}
                    {group.drawing.state === 'drawn' && group.drawing.drawnBy && <span className="font-mono" data-testid="hint-drawing-method">{group.drawing.drawnBy}</span>}
                  </p>
                )}
              </li>
            ))}
          </ul>
      </>
    </section>
  );
};
