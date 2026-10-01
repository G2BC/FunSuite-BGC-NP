import React from 'react';
import { Dna, Info, Ruler } from 'lucide-react';
import { ConsolidatedBGC, ConsolidatedSampleReport, StarfishCaptain } from '../../types/bgc';
import { useBgcData } from '../../context/BgcDataContext';

// starfish runs on one genome here (T30, decision 7): it reports candidate captains, never
// Starship elements. These exports keep the wording identical in every mobilome view (T78).

/** The one empty state for element boundaries, DR/TIR, target sites, cargo, naves and haplotypes. */
export const SINGLE_GENOME_NOT_COMPUTED =
  'Not computed. starfish delimits Starship elements by finding the same site empty in another genome; FunSuite analyses one genome.';

/** Label of a `starfish_captains` record wherever it is shown. */
export const CAPTAIN_LABEL = 'Candidate captain (starfish Gene Finder)';

/** Shown for a captain whose `captain_family` is null (no YRsuperfams profile hit). */
export const NO_FAMILY_HIT = 'no family hit';

export type StarfishRunState = 'not_run' | 'not_recorded' | 'no_captains' | 'captains';

/** Whether starfish ran for this report and whether it found candidate captains. */
export function starfishRunState(report: ConsolidatedSampleReport): StarfishRunState {
  const ran = (report.tools_detected ?? []).some((tool) => tool.toLowerCase() === 'starfish');
  if (report.starfish_captains === undefined) return ran ? 'not_recorded' : 'not_run';
  if (report.starfish_captains.length > 0) return 'captains';
  return ran ? 'no_captains' : 'not_run';
}

export const STARFISH_RUN_STATE_TEXT: Record<Exclude<StarfishRunState, 'captains'>, string> = {
  not_run: 'starfish was not run for this sample.',
  not_recorded:
    'starfish ran, but this report was consolidated before FunSuite recorded candidate captains. Re-run consolidation to show them.',
  no_captains: 'starfish found no candidate captain in this genome.',
};

/** Candidate captains on one contig, in coordinate order. */
export function captainsOnContig(report: ConsolidatedSampleReport, contig: string): StarfishCaptain[] {
  return (report.starfish_captains ?? [])
    .filter((captain) => captain.contig === contig)
    .sort((a, b) => a.start - b.start || a.end - b.end);
}

export const ElementNotComputed: React.FC<{ what: string; compact?: boolean }> = ({ what, compact = false }) => (
  <div
    role="note"
    className={`flex items-start gap-3 rounded-xl border border-dashed border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-dark-950/40 ${
      compact ? 'px-3 py-2' : 'p-4'
    }`}
  >
    <Info className="w-4 h-4 mt-0.5 shrink-0 text-slate-600 dark:text-slate-400" aria-hidden="true" />
    <p className="text-xs leading-relaxed text-slate-700 dark:text-slate-300">
      <span className="font-semibold text-slate-900 dark:text-slate-100">{what}: </span>
      {SINGLE_GENOME_NOT_COMPUTED}
    </p>
  </div>
);

const SIDE_TEXT = {
  '3prime': 'on its 3′ side',
  '5prime': 'on its 5′ side',
  overlaps: 'overlapping this BGC',
} as const;

const formatStrand = (strand: number) => (strand === 1 ? '+' : '−');

const CaptainFamily: React.FC<{ captain: StarfishCaptain }> = ({ captain }) =>
  captain.captain_family ? (
    <span className="font-mono font-semibold text-slate-900 dark:text-slate-100">
      {captain.captain_family}
      {captain.family_evalue != null && (
        <span className="ml-1.5 font-normal text-slate-600 dark:text-slate-400">
          E = {captain.family_evalue.toExponential(1)}
        </span>
      )}
    </span>
  ) : (
    <span className="italic text-slate-600 dark:text-slate-400">{NO_FAMILY_HIT}</span>
  );

export const MobilomeDeepDive: React.FC<{ bgc: ConsolidatedBGC }> = ({ bgc }) => {
  const { report } = useBgcData();
  const runState = starfishRunState(report);
  const contigCaptains = captainsOnContig(report, bgc.scaffold);
  const genomeCaptainCount = report.starfish_captains?.length ?? 0;

  // Distance and side come from consolidation (funsuite-heuristic:captain-proximity, T77).
  const nearest = bgc.mobilome?.nearest_captain ?? null;
  const nearestSummary = nearest ? (
    <div className="flex flex-wrap items-center gap-2">
      <p className="text-sm text-slate-900 dark:text-slate-100">
        Nearest candidate captain:{' '}
        <span className="font-mono font-bold">{nearest.gene_id}</span> (
        <span className={nearest.captain_family ? 'font-mono' : 'italic'}>
          {nearest.captain_family ?? NO_FAMILY_HIT}
        </span>
        ), <span className="font-mono">{nearest.distance_bp.toLocaleString()} bp</span>, {SIDE_TEXT[nearest.bgc_side]}
      </p>
      <span
        className="px-2 py-0.5 rounded-full border text-caption font-semibold bg-amber-50 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300 border-amber-600 dark:border-amber-500"
        title={`method: ${nearest.method}`}
      >
        FunSuite heuristic: distance only
      </span>
    </div>
  ) : (
    <p className="text-sm text-slate-700 dark:text-slate-300">
      {runState === 'captains'
        ? `No candidate captain on contig ${bgc.scaffold}.`
        : STARFISH_RUN_STATE_TEXT[runState]}
    </p>
  );

  return (
    <div className="space-y-6">
      <section
        aria-labelledby="nearest-captain-heading"
        className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-dark-900 p-5 space-y-2 shadow-sm"
      >
        <h3
          id="nearest-captain-heading"
          className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-slate-100"
        >
          <Ruler className="w-4 h-4 text-purple-700 dark:text-purple-300" aria-hidden="true" />
          Nearest candidate captain
        </h3>
        {nearestSummary}
        {nearest && (
          <p className="text-xs text-slate-600 dark:text-slate-400 max-w-3xl">
            FunSuite measures the gap between this BGC ({bgc.scaffold}:{bgc.max_start.toLocaleString()}–
            {bgc.max_end.toLocaleString()}) and the captain gene, on the captain&apos;s strand. The side says where the
            BGC lies relative to the captain; the distance is not an element extent.
          </p>
        )}
      </section>

      <section
        aria-labelledby="contig-captains-heading"
        className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-dark-900 p-5 space-y-3 shadow-sm"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3
            id="contig-captains-heading"
            className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-slate-100"
          >
            <Dna className="w-4 h-4 text-purple-700 dark:text-purple-300" aria-hidden="true" />
            {CAPTAIN_LABEL}
          </h3>
          {runState === 'captains' && (
            <span className="text-xs text-slate-600 dark:text-slate-400">
              {contigCaptains.length} on contig <span className="font-mono">{bgc.scaffold}</span> ·{' '}
              {genomeCaptainCount} in this genome
            </span>
          )}
        </div>

        {runState !== 'captains' ? (
          <p className="text-xs text-slate-600 dark:text-slate-400">{STARFISH_RUN_STATE_TEXT[runState]}</p>
        ) : contigCaptains.length === 0 ? (
          <p className="text-xs text-slate-600 dark:text-slate-400">
            No candidate captain on contig <span className="font-mono">{bgc.scaffold}</span>.
          </p>
        ) : (
          <div
            role="region"
            aria-label={`Candidate captains on contig ${bgc.scaffold} (scrolls sideways on a narrow screen)`}
            tabIndex={0}
            className="overflow-x-auto focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
          >
            <table className="w-full text-xs text-left">
              <caption className="sr-only">
                {CAPTAIN_LABEL} records on contig {bgc.scaffold}
              </caption>
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-700 dark:text-slate-300">
                  <th scope="col" className="py-2 pr-4 font-semibold">Gene</th>
                  <th scope="col" className="py-2 pr-4 font-semibold">Coordinates (1-based)</th>
                  <th scope="col" className="py-2 pr-4 font-semibold">Strand</th>
                  <th scope="col" className="py-2 pr-4 font-semibold">sketch neighbourhood</th>
                  <th scope="col" className="py-2 font-semibold">Captain family</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                {contigCaptains.map((captain) => (
                  <tr key={captain.gene_id} className="text-slate-800 dark:text-slate-200 align-top">
                    <td className="py-2 pr-4">
                      <span className="font-mono font-semibold">{captain.gene_id}</span>
                      {nearest?.gene_id === captain.gene_id && (
                        <span className="ml-2 px-1.5 py-0.5 rounded border text-caption font-semibold bg-purple-50 dark:bg-purple-950/60 text-purple-800 dark:text-purple-300 border-purple-500">
                          nearest
                        </span>
                      )}
                      <div className="text-caption text-slate-600 dark:text-slate-400">
                        {captain.gene_origin === 'predicted' ? 'metaeuk gene' : 'input gene model'}
                      </div>
                    </td>
                    <td className="py-2 pr-4 font-mono whitespace-nowrap">
                      {captain.start.toLocaleString()}–{captain.end.toLocaleString()}
                    </td>
                    <td className="py-2 pr-4 font-mono">{formatStrand(captain.strand)}</td>
                    <td className="py-2 pr-4 font-mono whitespace-nowrap">
                      {captain.neighbourhood_id}
                      <div className="text-caption text-slate-600 dark:text-slate-400">
                        {captain.neighbourhood_start.toLocaleString()}–{captain.neighbourhood_end.toLocaleString()}
                      </div>
                    </td>
                    <td className="py-2">
                      <CaptainFamily captain={captain} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="text-caption text-slate-600 dark:text-slate-400">
          Captain family: best <span className="font-mono">YRsuperfams.p1-512.hmm</span> profile hit, verbatim from
          starfish; {NO_FAMILY_HIT} when no profile scores E ≤ 0.001.
        </p>
      </section>

      <section aria-labelledby="element-context-heading" className="space-y-2">
        <h3 id="element-context-heading" className="text-sm font-semibold text-slate-900 dark:text-slate-100">
          Starship element context
        </h3>
        <ElementNotComputed what="Element boundaries, DR/TIR, target site, cargo, navis and haplotype" />
      </section>
    </div>
  );
};
