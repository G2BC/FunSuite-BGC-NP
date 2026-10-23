import React from 'react';
import { Scissors, ShieldCheck, Cpu, Dna } from 'lucide-react';
import { TierAStructurePrediction } from '../../types/bgc';
import { rippCardShown } from '../../utils/chemicalStructureRecord';
import { funbgcexRippCalls } from '../../utils/funbgcexRippCall';
import { FunbgcexRippCallBlock } from './FunbgcexRippCallBlock';

interface RippPrecursorViewerProps {
  prediction: TierAStructurePrediction;
}

export const RippPrecursorViewer: React.FC<RippPrecursorViewerProps> = ({ prediction }) => {
  // T244: whether the record is a RiPP one is the record's (the route planned the precursor hunter; an older report's own rule),
  // read by the route helper: never the status text a person reads. T430: and it has a candidate or a FunBGCeX call to show.
  if (!rippCardShown(prediction)) return null;
  const details = prediction.raichu_details || {};

  const fullPrecursor = String(details.full_precursor || '');
  const corePeptide = String(details.core_peptide || '');
  const machinery = Array.isArray(details.machinery) ? details.machinery : [];
  // T22: family and cleavage are unbenchmarked FunSuite regex hypotheses. When the
  // hunter produced none, say so instead of substituting a generic label.
  const rippFamily = details.ripp_family_hypothesis
    ? String(details.ripp_family_hypothesis)
    : null;
  const cleavageHypothesis = details.cleavage_hypothesis
    ? String(details.cleavage_hypothesis)
    : null;
  const hunterMethod = details.ripp_hunter_method
    ? String(details.ripp_hunter_method)
    : null;
  // T372: where the hunter had no antiSMASH region, FunBGCeX's own precursor call, as FunBGCeX wrote it (read by the helper only).
  const funbgcexCall = funbgcexRippCalls(prediction);
  const funbgcexHeadingId = `funbgcex-ripp-call-${prediction.bgc_id.replace(/[^A-Za-z0-9_-]/g, '-')}`;

  // A card with nothing in it is not drawn (T430, decision 52, `rippCardShown` above): it needs a core-peptide candidate the hunter recorded
  // or a FunBGCeX call. A hunter that was skipped, could not read its GenBank or found no candidate is a row of the tab's list of tools that
  // gave nothing, with the reason the Chemical Structure step recorded (`utils/toolStates.ts`).
  const hasCandidate = fullPrecursor !== '' || corePeptide !== '';

  // The record says whether a structure came out of the candidate; the card never claims a product that was not rendered.
  const productNote = prediction.predicted_structure_smiles
    ? 'The rendered product is the linear core peptide: no macrocyclisation is inferred.'
    : 'No structure is assembled from the core peptide candidate: it is reported as a hypothesis only.';

  // Highlight core peptide within the full precursor sequence
  const coreIdx = fullPrecursor && corePeptide ? fullPrecursor.indexOf(corePeptide) : -1;
  const leaderSeq = coreIdx > 0 ? fullPrecursor.slice(0, coreIdx) : '';
  const followerSeq =
    coreIdx >= 0 ? fullPrecursor.slice(coreIdx + corePeptide.length) : fullPrecursor;

  return (
    <div className="rounded-2xl border border-emerald-200 dark:border-emerald-800/60 bg-emerald-50/30 dark:bg-emerald-950/20 p-5 shadow-sm">
      {/* T205: the title, the family and the cleavage hypothesis wrap onto further rows when they do not fit
          (the family and the cleavage are recorded text: they break anywhere), so a 320 px page never widens. */}
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1.5 mb-3">
        <div className="flex min-w-0 max-w-full flex-wrap items-center gap-x-2 gap-y-1.5">
          <div className="flex items-center gap-2">
            <Scissors className="w-4 h-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
            <h4 className="text-sm font-bold text-slate-800 dark:text-slate-100 [overflow-wrap:anywhere]">
              {hasCandidate ? 'Fungal RiPP Precursor & Cleavage Hypothesis' : 'Fungal RiPP Precursor'}
            </h4>
          </div>
          {/* The hunter ran and produced a candidate: a family or cleavage it did not determine is its finding, said as such (T22) */}
          {hasCandidate && (
            <span className="max-w-full px-2 py-0.5 rounded-xl text-xs font-semibold bg-emerald-100 dark:bg-emerald-900/60 text-emerald-800 dark:text-emerald-300 border border-emerald-300 dark:border-emerald-700 [overflow-wrap:anywhere]">
              {rippFamily ? `${rippFamily} (hypothesis)` : 'Family not determined'}
            </span>
          )}
        </div>
        {hasCandidate && (
          <span className="min-w-0 max-w-full text-xs text-slate-600 dark:text-slate-400 font-mono [overflow-wrap:anywhere]">
            Cleavage hypothesis: {cleavageHypothesis ?? 'not determined'}
          </span>
        )}
      </div>

      {hasCandidate && (
        <>
          <p className="text-caption text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]">
            Family and leader/core boundary come from FunSuite regular-expression rules over the
            cluster annotation, not from a published RiPP predictor, and are unbenchmarked
            hypotheses{hunterMethod ? ` (${hunterMethod})` : ''}.
          </p>
          {/* T233: the Chemical Structure step no longer assembles the candidate (decision D11); a report written before it holds the linear peptide RAIChU drew. */}
          <p className="text-caption text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]">{productNote}</p>
        </>
      )}

      {/* Precursor Sequence Visualizer */}
      {fullPrecursor ? (
        <div className="mt-3 p-4 rounded-xl bg-white dark:bg-dark-950 border border-slate-200 dark:border-slate-800">
          <div className="text-caption uppercase tracking-wider text-slate-500 dark:text-slate-400 font-bold mb-1.5 flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
            <span>Precursor smORF Sequence ({fullPrecursor.length} aa)</span>
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <span className="flex items-center gap-1">
                <span className="w-2 h-2 rounded-full bg-slate-400" /> Leader
              </span>
              <span className="flex items-center gap-1">
                <span className="w-2 h-2 rounded-full bg-emerald-500" /> Core Peptide
              </span>
            </div>
          </div>

          <div className="font-mono text-xs sm:text-sm tracking-wider break-all leading-relaxed p-2 rounded-lg bg-slate-50 dark:bg-dark-900 border border-slate-100 dark:border-slate-800">
            {coreIdx >= 0 ? (
              <>
                <span className="text-slate-500 dark:text-slate-400">{leaderSeq}</span>
                <span className="px-1 py-0.5 rounded bg-emerald-100 dark:bg-emerald-900/80 text-emerald-800 dark:text-emerald-200 font-bold border border-emerald-300 dark:border-emerald-700 shadow-sm">
                  {corePeptide}
                </span>
                <span className="text-slate-500 dark:text-slate-400">{followerSeq}</span>
              </>
            ) : (
              <span className="text-slate-700 dark:text-slate-300 font-bold">{fullPrecursor}</span>
            )}
          </div>
        </div>
      ) : corePeptide ? (
        <div className="mt-2 p-3 rounded-xl bg-white dark:bg-dark-950 border border-slate-200 dark:border-slate-800 text-xs">
          <span className="font-semibold text-slate-700 dark:text-slate-300">
            Hypothesised core:{' '}
          </span>
          <span className="font-mono font-bold text-emerald-700 dark:text-emerald-400 [overflow-wrap:anywhere]">
            {corePeptide}
          </span>
        </div>
      ) : null}

      <FunbgcexRippCallBlock view={funbgcexCall} headingId={funbgcexHeadingId} />

      {/* Detected Machinery Enzymes */}
      {machinery.length > 0 && (
        <div className="mt-3 flex items-center gap-2 flex-wrap text-xs">
          <span className="font-semibold text-slate-600 dark:text-slate-400 flex items-center gap-1">
            <Cpu className="w-3.5 h-3.5" /> Tailoring machinery keywords:
          </span>
          {machinery.map((m, idx) => (
            <span
              key={idx}
              className="max-w-full px-2 py-0.5 rounded-md bg-white dark:bg-dark-900 border border-emerald-200 dark:border-emerald-800 text-emerald-700 dark:text-emerald-300 font-mono font-medium [overflow-wrap:anywhere]"
            >
              {m}
            </span>
          ))}
        </div>
      )}
    </div>
  );
};

