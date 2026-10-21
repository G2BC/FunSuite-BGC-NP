import React from 'react';
import { Scissors, ShieldCheck, Cpu, Dna } from 'lucide-react';
import { TierAStructurePrediction } from '../../types/bgc';
import { isRippRecord } from '../../utils/structureRoute';
import { funbgcexRippCalls } from '../../utils/funbgcexRippCall';
import { FunbgcexRippCallBlock } from './FunbgcexRippCallBlock';

interface RippPrecursorViewerProps {
  prediction: TierAStructurePrediction;
}

export const RippPrecursorViewer: React.FC<RippPrecursorViewerProps> = ({ prediction }) => {
  // T244: whether the record is a RiPP one is the record's (the route planned the precursor hunter; an older report's own rule),
  // read by the route helper: never the status text a person reads.
  if (!isRippRecord(prediction)) return null;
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
  // T115: a region GenBank the search could not read is not "no motif": the search did not run.
  const searchError = details.source_mode === 'none' && details.error ? String(details.error) : null;
  const hunterMethod = details.ripp_hunter_method
    ? String(details.ripp_hunter_method)
    : null;
  // T233: a record whose hunter did not run (no region GenBank, `--skip-ripp`) says so; it is not "no motif supported a boundary".
  const hunterDidNotRun = prediction.metadata?.ripp_hunter_method === 'not_computed';
  // T372: where the hunter had no antiSMASH region, FunBGCeX's own precursor call, as FunBGCeX wrote it (read by the helper only).
  const funbgcexCall = funbgcexRippCalls(prediction);
  const funbgcexHeadingId = `funbgcex-ripp-call-${prediction.bgc_id.replace(/[^A-Za-z0-9_-]/g, '-')}`;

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
            <h4 className="text-sm font-bold text-slate-800 dark:text-slate-100">
              Fungal RiPP Precursor & Cleavage Hypothesis
            </h4>
          </div>
          <span className="max-w-full px-2 py-0.5 rounded-xl text-xs font-semibold bg-emerald-100 dark:bg-emerald-900/60 text-emerald-800 dark:text-emerald-300 border border-emerald-300 dark:border-emerald-700 [overflow-wrap:anywhere]">
            {rippFamily ? `${rippFamily} (hypothesis)` : 'Family not determined'}
          </span>
        </div>
        <span className="min-w-0 max-w-full text-xs text-slate-600 dark:text-slate-400 font-mono [overflow-wrap:anywhere]">
          Cleavage hypothesis: {cleavageHypothesis ?? 'not determined'}
        </span>
      </div>

      <p className="text-caption text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]">
        Family and leader/core boundary come from FunSuite regular-expression rules over the
        cluster annotation, not from a published RiPP predictor, and are unbenchmarked
        hypotheses{hunterMethod ? ` (${hunterMethod})` : ''}.
      </p>
      {/* T233: the Chemical Structure step no longer assembles the candidate (decision D11); a report written before it holds the linear peptide RAIChU drew. */}
      <p className="text-caption text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]">{productNote}</p>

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
      ) : (
        <div className="mt-2 p-3 rounded-xl bg-white dark:bg-dark-950 border border-slate-200 dark:border-slate-800 text-xs">
          <span className="font-semibold text-slate-700 dark:text-slate-300">
            Hypothesised core:{' '}
          </span>
          {corePeptide ? (
            <span className="font-mono font-bold text-emerald-700 dark:text-emerald-400 [overflow-wrap:anywhere]">
              {corePeptide}
            </span>
          ) : (
            <span className="text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]">
              {searchError
                ? `The precursor search did not run: ${searchError}`
                : hunterDidNotRun
                  ? 'The RiPP precursor hunter did not run for this cluster.'
                  : 'No motif supported a leader/core boundary for this cluster.'}
            </span>
          )}
        </div>
      )}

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

