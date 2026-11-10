import React, { useCallback, useEffect, useState } from 'react';
import {
  Copy,
  Check,
  Download,
  Maximize2,
  Minimize2,
  Atom,
  Eye,
  GitBranch,
  FileCode,
} from 'lucide-react';
import { TierAStructurePrediction } from '../../types/bgc';
import { BypassedNotice } from '../common/BypassedNotice';
import { PartialStructureNotice } from '../common/PartialStructure';
import { StructureRouteBadge } from '../common/StructureRoute';
import { RuleLink } from '../common/RuleLink';
import { ChemicalStructureProblemsNotice } from '../common/ChemicalStructureProblems';
import { bypassNote } from '../../utils/bypassReason';
import { recordedRoute } from '../../utils/structureRoute';
import { chemicalStructureProblems } from '../../utils/chemicalStructureProblems';
import {
  cyclizationCell,
  diagramMissingReason,
  monomersCell,
  synthesisEngineCell,
  type CellText,
} from '../../utils/chemicalStructureRecord';
import { PARTIAL_STRUCTURE_CONSEQUENCE, partialStructure, structureScope } from '../../utils/structureCompleteness';
import { StructureScopeChip } from '../common/StructureScopeChip';
import { naturalSize, structureImageSrc } from '../../utils/structureSvg';
import { useModalDialog } from '../../utils/useModalDialog';

interface ChemicalStructureViewerProps {
  prediction?: TierAStructurePrediction | null;
  bgcId: string;
}

// A recorded token such as `ripp_hunter_raichu` may break after an underscore (a `<wbr>`, which adds no text) instead of
// in the middle of a word in a narrow cell.
const breakAfterUnderscores = (text: string) => {
  const parts = text.split('_');
  return parts.flatMap((part, i) => (i < parts.length - 1 ? [part, '_', <wbr key={i} />] : [part]));
};

// One tile's value (T203, T430): what the record holds, in the value's own style. A tile exists only for a value (decision 52): what a tool
// gave the cluster, and why it gave nothing, is said once by the tab's list of tools (`ToolStatesList`). `capitalize` is for RAIChU's
// one-word cyclisation types only.
const CellValue: React.FC<{ cell: CellText; capitalize?: boolean }> = ({ cell, capitalize = false }) => (
  <>
    <div
      className={`text-slate-800 dark:text-slate-100 font-bold text-sm mt-0.5 break-words ${capitalize ? 'capitalize' : ''}`}
    >
      {breakAfterUnderscores(cell.text)}
    </div>
    {cell.detail && <div className="text-caption text-slate-600 dark:text-slate-400 mt-0.5 break-words">{cell.detail}</div>}
  </>
);

// The Fullscreen state is a native modal <dialog> (T219, board review of 2026-11-04; the completion dialog's recipe, T415): showModal() puts it in the top
// layer and makes the page behind it inert, so Tab and the track's keys cannot reach what it covers; `useModalDialog` moves the focus to its heading, wraps Tab,
// closes on Escape and hands the focus back to the Fullscreen button. The dialog's name is the id below (one dialog of this kind is open at a time).
const STRUCTURE_FULLSCREEN_TITLE_ID = 'structure-fullscreen-title';

const TILE = 'p-2.5 rounded-xl bg-slate-50 dark:bg-dark-950/60 border border-slate-200/60 dark:border-slate-800/60';

export const ChemicalStructureViewer: React.FC<ChemicalStructureViewerProps> = ({
  prediction,
  bgcId,
}) => {
  const [copied, setCopied] = useState(false);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [activeTab, setActiveTab] = useState<'product' | 'pathway'>('product');
  const [selectedIsomerIdx, setSelectedIsomerIdx] = useState<number>(0);
  const closeFullscreen = useCallback(() => setIsFullscreen(false), []);
  const modal = useModalDialog(isFullscreen, closeFullscreen);
  const hasRecord = Boolean(prediction);
  // The Fullscreen dialog belongs to the cluster it was opened for: a hash change to another BGC (the browser's Back button) while it is open closes it, so a
  // dialog that is not in the page can never leave the state true with the button dead.
  useEffect(() => {
    setIsFullscreen(false);
  }, [bgcId, hasRecord]);

  // A BGC with no Chemical Structure record has no card (T430, decision 52): the tab says the step wrote none, in its list of tools.
  if (!prediction) return null;

  const smiles = prediction.predicted_structure_smiles || '';
  const cyclicSmiles = prediction.predicted_structure_cyclic_smiles || [];
  const allIsomers = [smiles, ...cyclicSmiles].filter(Boolean);
  const currentSmiles = allIsomers[selectedIsomerIdx] || smiles;
  const svgContent = prediction.raichu_product_svg_content || prediction.raichu_svg || undefined;
  // T188: why a cluster the Chemical Structure step ran no structure engine for has no structure, from what the Chemical Structure step recorded (route, class,
  // `metadata.reason`) and the Chemical Structure guide's reason for the classes it explains; null for every other record.
  const bypass = bypassNote(prediction);
  // T113: a SMILES with a wildcard atom is a fragment; it is drawn as RAIChU wrote it, never scored.
  const partial = partialStructure(prediction);
  // T430: the canvas, the SMILES bar and the toolbar exist only when there is a structure to draw; the tiles only for a value.
  const hasCanvas = Boolean(svgContent) || Boolean(smiles);
  const monomers = monomersCell(prediction);
  const cyclization = cyclizationCell(prediction);
  const engine = synthesisEngineCell(prediction);
  // T769: the BGC-MAP score is the scorecard's alone (one view of it, with its training-set caveat, rule CS-12), not a tile beside the structure as well
  const hasTiles = monomers !== null || cyclization !== null || engine !== null;
  // T115: what the Chemical Structure step could not read, parse or draw for this BGC, with the reason it recorded.
  const problems = chemicalStructureProblems(prediction);

  const handleCopySmiles = () => {
    if (!currentSmiles) return;
    navigator.clipboard.writeText(currentSmiles);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleDownloadSvg = () => {
    if (!svgContent) return;
    const blob = new Blob([svgContent], { type: 'image/svg+xml' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${bgcId}_structure.svg`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  const openFullscreen = (event: React.MouseEvent<HTMLButtonElement>) => {
    // Safari and Firefox on macOS do not focus a clicked button: take the focus first, so that closing the dialog hands it back to this button (T219).
    event.currentTarget.focus({ preventScroll: true });
    setIsFullscreen(true);
  };

  // The title row with the actions. The page's card and the Fullscreen dialog draw the same row (T219): the card's button opens the dialog, the dialog's closes it.
  const header = (inDialog: boolean) => (
    <div className="flex shrink-0 flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-slate-100 dark:border-slate-800">
      <div className="flex items-center gap-2.5">
        <div className="p-2 rounded-xl bg-cyan-50 dark:bg-cyan-950/50 border border-cyan-200 dark:border-cyan-800 text-cyan-700 dark:text-cyan-400">
          <Atom className="w-5 h-5" />
        </div>
        <div>
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            {inDialog ? (
              <h2
                id={STRUCTURE_FULLSCREEN_TITLE_ID}
                ref={modal.titleRef}
                tabIndex={-1}
                className="text-base font-bold text-slate-800 dark:text-slate-100 rounded-md focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
              >
                Predicted 2D Chemical Structure
              </h2>
            ) : (
              <h3 className="text-base font-bold text-slate-800 dark:text-slate-100">
                Predicted 2D Chemical Structure
              </h3>
            )}
            {/* T231: the structure route in the interface's plain words; a report written before the routing keeps the status it stored */}
            <StructureRouteBadge prediction={prediction} variant="badge" />
            {/* T772b: the rule that makes the route decide which engines run (CS-5), beside the route it governs; not in the Fullscreen dialog, which holds no link out of it */}
            {!inDialog && recordedRoute(prediction) !== null && (
              <span className="text-xs">
                <RuleLink id="CS-5" />
              </span>
            )}
            {/* T454: what the structure is (a core scaffold: no tailoring is modelled); nothing for a record without a scope */}
            <StructureScopeChip view={structureScope(prediction, 'structure')} />
          </div>
          {/* T630 (board decision 73): the route's word is the badge above and the recorded reason is said once (the note below for a cluster with no
              structure engine, the routing panel's "Decided by" for the others); no subtitle, no method sentence. T769: no sentence on a mixed locus or on a report written before
              the routing either (the route table shows each core's route; rule CS-4 holds the roll-up). */}
        </div>
      </div>

      {/* Toolbar */}
      <div className="flex items-center gap-2 self-end sm:self-auto">
        {svgContent && (
          <button
            type="button"
            onClick={handleDownloadSvg}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-dark-800 hover:bg-slate-100 dark:hover:bg-dark-750 text-slate-700 dark:text-slate-200 text-xs font-medium transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
            title="Download Lossless Vector SVG"
            aria-label="Download Lossless Vector SVG"
          >
            <Download className="w-3.5 h-3.5" />
            <span>SVG</span>
          </button>
        )}

        {inDialog ? (
          <button
            type="button"
            onClick={closeFullscreen}
            className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-dark-800 hover:bg-slate-100 dark:hover:bg-dark-750 text-slate-700 dark:text-slate-200 text-xs font-medium transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
            title="Exit Fullscreen"
            aria-label="Exit Fullscreen"
          >
            <Minimize2 className="w-4 h-4" />
          </button>
        ) : (
          hasCanvas && (
            <button
              type="button"
              onClick={openFullscreen}
              aria-haspopup="dialog"
              className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-dark-800 hover:bg-slate-100 dark:hover:bg-dark-750 text-slate-700 dark:text-slate-200 text-xs font-medium transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
              title="Fullscreen"
              aria-label="Fullscreen"
            >
              <Maximize2 className="w-4 h-4" />
            </button>
          )
        )}
      </div>
    </div>
  );

  // The notices, the drawing, the isomers, the SMILES bar and the tiles: the card and the Fullscreen dialog show the same body.
  const body = (
    <>
      {bypass && (
        <div className="pt-4">
          <BypassedNotice note={bypass} />
        </div>
      )}

      {partial && (
        <div className="pt-4">
          <PartialStructureNotice completeness={partial} consequence={PARTIAL_STRUCTURE_CONSEQUENCE.chemicalStructure} />
        </div>
      )}

      {problems.length > 0 && (
        <div className="pt-4">
          <ChemicalStructureProblemsNotice problems={problems} />
        </div>
      )}

      {/* Main Structure Canvas Area: drawn only when there is a drawing or a SMILES (T430) */}
      {hasCanvas && <div className="py-6 flex flex-col items-center justify-center">
        {svgContent ? (
          <div className="relative w-full max-w-md flex items-center justify-center p-4 rounded-xl bg-slate-50/70 dark:bg-dark-950/60 border border-slate-100 dark:border-slate-800/80">
            {/* T246: the drawing is an image, never markup injected into the page, so nothing in the file can run script; named by the card's heading */}
            <div className="w-full h-full flex items-center justify-center">
              <img
                src={structureImageSrc(svgContent)}
                alt={`Predicted 2D chemical structure of ${bgcId}`}
                draggable={false}
                style={naturalSize(svgContent) ?? undefined}
                className="block max-w-full object-contain dark:filter dark:invert dark:hue-rotate-180"
              />
            </div>
          </div>
        ) : smiles ? (
          /* Visual SMILES Structure Card when pre-rendered SVG is not available */
          <div className="w-full max-w-lg p-6 rounded-2xl bg-gradient-to-br from-slate-50 to-cyan-50/30 dark:from-dark-950 dark:to-cyan-950/20 border border-slate-200 dark:border-slate-800 text-center">
            <Atom className="w-16 h-16 text-cyan-700/80 dark:text-cyan-400 mx-auto mb-3" />
            <div className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400 mb-1">
              Synthesized SMILES Representation
            </div>
            <code className="text-xs sm:text-sm font-mono text-cyan-700 dark:text-cyan-300 bg-white dark:bg-dark-900 px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-800 block break-all font-bold">
              {currentSmiles}
            </code>
            {prediction.predicted_monomer_sequence.length > 0 && (
              <div className="text-xs text-slate-600 dark:text-slate-400 mt-2">
                Monomer sequence: {prediction.predicted_monomer_sequence.join(' — ')}
              </div>
            )}
            {/* The structure is here, its drawing is not: say why, in the record's words (T430) */}
            <div className="text-xs text-slate-600 dark:text-slate-400 mt-2 break-words [overflow-wrap:anywhere]" data-testid="diagram-missing">
              No diagram: {diagramMissingReason(prediction)}
            </div>
          </div>
        ) : null}
      </div>}

      {/* Isomer & Candidate Selector (if cyclic isomers exist) */}
      {allIsomers.length > 1 && (
        <div className="flex items-center gap-2 mb-4 p-2.5 rounded-xl bg-slate-50 dark:bg-dark-950/70 border border-slate-200 dark:border-slate-800 text-xs">
          <GitBranch className="w-4 h-4 text-cyan-600 dark:text-cyan-500 shrink-0" />
          <span className="font-semibold text-slate-700 dark:text-slate-300">
            Synthesized Isomers ({allIsomers.length}):
          </span>
          <div className="flex items-center gap-1.5 flex-wrap">
            {allIsomers.map((_, idx) => (
              <button
                type="button"
                key={idx}
                onClick={() => setSelectedIsomerIdx(idx)}
                className={`px-2.5 py-1 rounded-md text-xs font-medium transition-all cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900 ${
                  selectedIsomerIdx === idx
                    ? 'bg-cyan-600 dark:bg-cyan-500 text-slate-950 font-bold shadow-sm'
                    : 'bg-white dark:bg-dark-800 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-dark-700 border border-slate-200 dark:border-slate-700'
                }`}
              >
                {idx === 0 ? 'Primary Product' : `Cyclic Candidate #${idx}`}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* SMILES Viewer & Copy Bar */}
      {currentSmiles && (
        <div className="mt-2 p-3 rounded-xl bg-slate-50 dark:bg-dark-950 border border-slate-200 dark:border-slate-800 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2 overflow-hidden">
            <span className="text-xs font-bold font-mono uppercase text-slate-500 dark:text-slate-400 shrink-0">
              SMILES:
            </span>
            <span
              className="text-xs font-mono text-slate-700 dark:text-slate-200 truncate select-all"
              title={currentSmiles}
            >
              {currentSmiles}
            </span>
          </div>

          <button
            type="button"
            onClick={handleCopySmiles}
            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 text-xs font-bold transition-all shadow-sm shrink-0 cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900"
          >
            {copied ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
            <span>{copied ? 'Copied!' : 'Copy'}</span>
          </button>
        </div>
      )}

      {/* Synthesis Metadata Grid: a tile for each value the record holds, none for a tool that gave nothing (T430) */}
      {hasTiles && (
        <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 mt-4 pt-4 border-t border-slate-100 dark:border-slate-800 text-xs">
          {monomers && (
            <div className={TILE}>
              <div className="text-slate-500 dark:text-slate-400 font-medium">Monomers</div>
              <CellValue cell={monomers} />
            </div>
          )}

          {cyclization && (
            <div className={TILE}>
              <div className="text-slate-500 dark:text-slate-400 font-medium">Cyclization</div>
              <CellValue cell={cyclization} capitalize />
            </div>
          )}

          {engine && (
            <div className={TILE}>
              <div className="text-slate-500 dark:text-slate-400 font-medium">Synthesis Engine</div>
              <CellValue cell={engine} />
            </div>
          )}
        </div>
      )}
    </>
  );

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 shadow-sm transition-all duration-300 p-6">
      {header(false)}
      {body}

      {/* The Fullscreen state: a native modal <dialog> (T219). It sits inside the card, so no parent's spacing reaches it (it is in the top layer anyway).
          Its header does not scroll, so Exit stays in view in a short window; the one scroller is the labelled region below it, inside a padded column
          so that its focus ring and the rings of the controls in it are not cut. */}
      {isFullscreen && (
        <dialog
          ref={modal.dialogRef}
          aria-labelledby={STRUCTURE_FULLSCREEN_TITLE_ID}
          aria-modal="true"
          onCancel={modal.onCancel}
          onKeyDown={modal.onKeyDown}
          className="m-auto h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] max-h-none max-w-none p-0 rounded-2xl bg-white dark:bg-dark-950 text-slate-900 dark:text-white border-2 border-cyan-700 dark:border-cyan-500 shadow-2xl open:flex open:flex-col backdrop:bg-black/70 backdrop:backdrop-blur-sm"
        >
          <div className="flex min-h-0 flex-1 flex-col gap-4 p-6 sm:p-8">
            {header(true)}
            <div
              role="region"
              aria-label="Predicted structure (scrolls when long)"
              tabIndex={0}
              className="min-h-0 flex-1 overflow-y-auto p-2 rounded-xl focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
            >
              {body}
            </div>
          </div>
        </dialog>
      )}
    </div>
  );
};
