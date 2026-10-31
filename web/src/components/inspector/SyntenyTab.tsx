import React, { useRef, useMemo, useState } from 'react';
import { ExternalLink, Award } from 'lucide-react';
import { ConsolidatedBGC } from '../../types/bgc';
import { ExportButton } from '../common/ExportButton';
import { INK_LIGHT, readableTextColor } from '../../utils/colorScales';
import { geneRole, roleLegend } from '../../utils/geneColour';
import { mibigHitScore, mibigHitScoreLabel } from '../../utils/mibigScore';
import { strandSign } from '../../utils/geneStrand';
import { funbgcsEntryOf } from '../../utils/funbgcs';
import { KNOWN_CLUSTER_NOTE, bgcKnownCluster, knownCluster, knownClusterHit } from '../../utils/knownCluster';
import {
  POSITION_BASIS_WORDS,
  isOrderOnlyBasis,
  SYNTENY_REFERENCES,
  arrowPoints,
  identityLabel,
  mibigCollinearity,
  mibigPairs,
  noPairsWords,
  pickReference,
  referenceBoxLabel,
  referenceDescription,
  referenceLabel,
  referencePlaceWords,
  referencePosition,
  referenceTicks,
  referenceView,
  referenceX,
  syntenyCaption,
  syntenyExportSubtitle,
  syntenyLadder,
  type SyntenyReferenceKind,
} from '../../utils/syntenyPairs';
import { useBgcFunbgcsMatches } from '../../utils/useBgcFunbgcsMatches';
import { FunbgcsEntryCard } from '../common/FunbgcsEntry';
import { MibigEntrySyntenyHeader } from './MibigEntryParts';
import { useBgcData } from '../../context/BgcDataContext';
import { CollinearityLine, FunbgcsRowsNote, FunbgcsSyntenyHeader, FunbgcsUnmatchedGenes, SyntenySourceSwitch } from './SyntenySourceParts';
import { NO_REASON_RECORDED, mibigSearchContext, miningToolState } from '../../utils/toolStates';
import { KnownClusterChip, KnownClusterNote, MibigAnalogueNote } from '../common/KnownClusterCell';

// The reference gene boxes are one fixed violet: their label takes the ink that reads on it (both themes).
const REFERENCE_FILL = '#8b5cf6';
const REFERENCE_INK = readableTextColor(REFERENCE_FILL);

// Figure geometry, in SVG user units (one unit is one CSS pixel: the figure is never scaled down, so its
// 12.33px text stays 12.33px; a narrow screen scrolls it). JetBrains Mono advances 0.6em per character.
const FONT_SIZE = 12.33;
const CHAR_W = 7.4;
const ROW_H = 30;
const BOX_H = 22;
const ARROW_W = 9;
const MIN_FIG_W = 640;
const ORDER_X = 36;
const QUERY_X = 46;
const FIRST_ROW_Y = 54;
// Only when the report records every reference position (T164): the lane that stands for the span of the matched
// reference genes, with its ruler above the rows. A gene narrower than MIN_GENE_W is drawn that wide so it can be
// seen; its start is never moved.
const LANE_W = 340;
const LANE_GAP = 6;
const SCALE_CONNECTOR_W = 84;
const TICK_GAP = 70;
const MIN_GENE_W = 3;
const RULER_LABEL_Y = 40;
const AXIS_Y = 48;
const SCALE_FIRST_ROW_Y = 76;

const fmtPosition = (n: number) => n.toLocaleString('en-US');
const longest = (items: string[]) => items.reduce((m, s) => Math.max(m, s.length), 0);
const boxWidth = (chars: number, extra: number) => Math.max(96, Math.min(300, Math.ceil(chars * CHAR_W) + extra));

export const SyntenyTab: React.FC<{ bgc: ConsolidatedBGC; initialReference?: SyntenyReferenceKind }> = ({ bgc, initialReference }) => {
  const svgRef = useRef<SVGSVGElement>(null);
  const { report, servedSampleId } = useBgcData();
  // The MIBiG hit only: FunBGCeX's FunBGCs entry is a different reference and is shown apart (T134).
  const hit = knownClusterHit(bgc);
  // What the rule says of that hit (T503): a hit that may not name the BGC is shown as evidence, by its accession, never by its compound
  const known = knownCluster(bgc, mibigSearchContext(report));
  // BGC Annotate's analogue (T524): the figure below is this hit's, so the BGC's own answer is said beside it
  const bgcKnown = bgcKnownCluster(bgc, mibigSearchContext(report));
  const funbgcs = funbgcsEntryOf(bgc);
  const hitScore = mibigHitScore(hit);
  const hitScoreLabel = mibigHitScoreLabel(hit);

  // The second reference (T599): the entries of FunBGCs BGC Annotate matched to this BGC (`funbgcs_entry_similarity`, T598). They are BGC-level rows,
  // fetched like the BGC Annotate tab's (`useBgcFunbgcsMatches`); the figure compares the BGC with one reference at a time.
  // The fungal MIBiG 5.0rc1 entries (`mibig_entry_similarity`, T480) come with the same request (T615).
  const { matches: funbgcsRows, mibigEntries: mibigEntryRows, retry: retryFunbgcsRows } = useBgcFunbgcsMatches(bgc, servedSampleId);
  const entries = funbgcsRows.state === 'matches' ? funbgcsRows.matches : [];
  const mibigEntries = mibigEntryRows.state === 'matches' ? mibigEntryRows.matches : [];
  const [picked, setPicked] = useState<{ bgcId: string; source: SyntenyReferenceKind | null; entry: string | null } | null>(
    initialReference ? { bgcId: bgc.consolidated_id, source: initialReference, entry: null } : null,
  );
  const mine = picked !== null && picked.bgcId === bgc.consolidated_id ? picked : null;
  const hasMibig = hit !== null;
  const hasFunbgcs = entries.length > 0;
  const hasMibigEntry = mibigEntries.length > 0;
  const reference = pickReference(mine?.source ?? null, hasMibig, hasFunbgcs, hasMibigEntry);
  const match = reference === 'funbgcs' ? entries.find((entry) => entry.accession === mine?.entry) ?? entries[0] ?? null : null;
  // a MIBiG 5.0rc1 entry: the one chosen, else BGC Annotate's analogue where it is such an entry, else the best row (the rows are best first)
  const entryMatch =
    reference === 'mibig_entry'
      ? mibigEntries.find((entry) => entry.accession === mine?.entry) ?? mibigEntries.find((entry) => entry.isAnalogue) ?? mibigEntries[0] ?? null
      : null;
  const sources: SyntenyReferenceKind[] = [...(hasMibig ? (['mibig'] as const) : []), ...(hasMibigEntry ? (['mibig_entry'] as const) : []), ...(hasFunbgcs ? (['funbgcs'] as const) : [])];

  // The pairs of the reference drawn, each tied to its query gene by locus tag only (T159): a pair whose query gene is not in this BGC is `unplaced`,
  // never matched to another gene. A KnownClusterBlast hit's pairs are read as pairs of the one schema (`mibigPairs`), a FunBGCs entry's are its row's.
  const pairs = useMemo(
    () =>
      reference === 'funbgcs'
        ? match !== null && match.pairs.state === 'pairs'
          ? match.pairs.pairs
          : []
        : reference === 'mibig_entry'
          ? entryMatch !== null && entryMatch.pairs.state === 'pairs'
            ? entryMatch.pairs.pairs
            : []
          : mibigPairs(hit),
    [reference, match, entryMatch, hit],
  );
  const ladder = useMemo(() => syntenyLadder(bgc.genes, pairs), [bgc.genes, pairs]);
  // How the reference side is drawn (T164): to scale only when the report records a complete position for every
  // pair, else the ladder of T159, whatever the reason (an older report, an order-only FunBGCs entry, or a hit with only some positions).
  const view = useMemo(() => referenceView(pairs, ladder.placed), [pairs, ladder]);

  // What the dataset says about the search that has no hit to show (T431): it ran, was skipped, or the report cannot say. The card never
  // asserts a DIAMOND search the record does not show.
  const search = miningToolState(report, 'mibig_blast');
  const skipped = search.kind === 'skipped';
  const noHitSentence = skipped
    ? `The MIBiG search was not made, so this locus was not compared with any MIBiG reference cluster: ${search.reason ?? NO_REASON_RECORDED}`
    : search.kind === 'ran'
    ? `No MIBiG reference cluster is recorded as a hit for this locus.${search.reason ? ` The search: ${search.reason.replace(/[.\s]*$/, '')}.` : ''} ${KNOWN_CLUSTER_NOTE}`
    : `The report records no MIBiG hit for this locus. ${search.reason ?? NO_REASON_RECORDED}`;

  if (reference === null) {
    return (
      <div className="space-y-4">
        <div
          data-testid="synteny-no-hit"
          data-search-state={search.kind}
          className="py-12 text-center text-slate-600 dark:text-slate-400 bg-slate-50 dark:bg-dark-950/40 rounded-2xl border border-slate-200 dark:border-slate-800 p-6"
        >
          <Award className="w-8 h-8 text-cyan-700 dark:text-cyan-500 mx-auto mb-2 opacity-80" />
          <h4 className="text-sm font-semibold text-slate-800 dark:text-slate-200">
            {skipped ? 'MIBiG Search Skipped' : 'No MIBiG Homolog Recorded'}
          </h4>
          <p className="text-xs text-slate-600 dark:text-slate-400 mt-1 max-w-md mx-auto [overflow-wrap:anywhere]">
            {noHitSentence}
          </p>
        </div>
        <MibigAnalogueNote known={bgcKnown} />
        <FunbgcsRowsNote view={funbgcsRows} onRetry={retryFunbgcsRows} />
        {funbgcs && <FunbgcsEntryCard view={funbgcs} />}
      </div>
    );
  }

  // The reference the figure compares the BGC with (`reference` is not null here; a FunBGCs entry exists when it is `funbgcs`, a MIBiG hit when it is `mibig`)
  const accession = reference === 'funbgcs' ? (match?.accession ?? '') : reference === 'mibig_entry' ? (entryMatch?.accession ?? '') : (hit?.accession ?? '');
  const referenceName = SYNTENY_REFERENCES[reference].name;
  const frameShort = SYNTENY_REFERENCES[reference].frameShort;

  // Synteny Visualization Dimensions: the pairs, one row each, in the reference's own order (KnownClusterBlast's scoring order, or the order of the BGC's genes
  // for a FunBGCs entry). The query gene is at its real coordinates and strand. The reference gene is drawn at the position the report records for it on a lane
  // of its own scale (`view.mode === 'scale'`), or, when the report records no complete position for every
  // pair, not at all: the pair's row then holds the reference locus tag in one fixed column (the T159 ladder).
  const { placed, unplaced } = ladder;
  const toScale = view.mode === 'scale';
  const totalPairs = placed.length + unplaced.length;
  const coordinateTexts = placed.map(({ gene: g }) => `${fmtPosition(g.start)}-${fmtPosition(g.end)} (${strandSign(g.strand)})`);
  const queryW = boxWidth(longest(placed.map(({ gene: g }) => g.locus_tag)), ARROW_W + 21);
  const refW = boxWidth(longest(placed.map(({ pair }) => referenceBoxLabel(pair))), 16);
  const coordW = Math.ceil(longest(coordinateTexts) * CHAR_W);
  const queryHeading = `Query: ${bgc.consolidated_id} (${bgc.consensus_class})`;
  const refHeading = `Reference: ${accession}`;
  const scaleHeading = view.mode === 'scale' ? `${refHeading} (${fmtPosition(view.scale.lo)}-${fmtPosition(view.scale.hi)} bp)` : refHeading;
  const coordX = QUERY_X + queryW + 10;
  const lineX1 = coordX + coordW + 8;
  // the lane starts after the connector, and never under the query heading (a long BGC id or class)
  const laneX = Math.max(lineX1 + SCALE_CONNECTOR_W + LANE_GAP, QUERY_X + Math.ceil(queryHeading.length * CHAR_W) + 24);
  const tagX = laneX + LANE_W + 12;
  const tagW = Math.ceil(longest(placed.map(({ pair }) => referenceLabel(pair))) * CHAR_W);
  const ladderW = Math.max(
    MIN_FIG_W,
    QUERY_X + queryW + 10 + coordW + 100 + refW + 16,
    QUERY_X + Math.ceil(queryHeading.length * CHAR_W) + 24 + Math.ceil(refHeading.length * CHAR_W) + 16,
  );
  const scaleW = Math.max(
    MIN_FIG_W,
    tagX + tagW + 16,
    laneX + Math.ceil(scaleHeading.length * CHAR_W) + 16,
  );
  const figW = toScale ? scaleW : ladderW;
  const firstRowY = toScale ? SCALE_FIRST_ROW_Y : FIRST_ROW_Y;
  const figH = firstRowY + (placed.length - 1) * ROW_H + BOX_H / 2 + 14;
  const refX = figW - 16 - refW;
  const lineX2 = toScale ? laneX - LANE_GAP : refX - 6;
  const ticks = view.mode === 'scale' ? referenceTicks(view.scale, LANE_W, TICK_GAP) : [];
  // T371: a query gene is filled with the role the gene table shows (utils/geneColour `geneRole`: BGC Annotate's where it has a
  // summary of the gene, else the BGC Mining tools'), and the role and its source are said in words: in each pair's name and the
  // figure's, and in the legend under the figure (and in the export's)
  const queryRoles = roleLegend(
    placed.map(({ gene: g }) => g),
    bgc,
  );
  const positionText = (pair: (typeof placed)[number]['pair']) => {
    const position = referencePosition(pair);
    return position ? `${fmtPosition(position.start)}-${fmtPosition(position.end)} (${strandSign(position.strand)})` : null;
  };
  const pairWord = placed.length === 1 ? 'pair' : 'pairs';
  const pairKind = reference === 'mibig' ? 'scored' : 'matched';
  const scoredWord = `${pairKind} gene`;
  const orderWords = reference === 'mibig' ? 'KnownClusterBlast scoring order' : "the order of the BGC's genes";
  const figureLabel =
    view.mode === 'scale'
      ? `${referenceName} synteny, ${placed.length} ${scoredWord} ${pairWord} between ${bgc.consolidated_id} and ${accession} ` +
        `in ${orderWords}. The reference genes are drawn at their recorded positions on a scale of their own, ` +
        `${fmtPosition(view.scale.lo)} to ${fmtPosition(view.scale.hi)} bases of ${reference === 'mibig' ? 'the reference cluster' : frameShort}, only the matched genes; ` +
        `the query genes keep their own coordinates, on another scale: ` +
        placed
          .map(({ pair, gene: g }) => `${pair.source_locus}, ${geneRole(g, bgc).named}, to ${pair.target_locus} at ${identityLabel(pair.identity)}, reference gene at ${positionText(pair)}`)
          .join('; ')
      : `${referenceName} synteny ladder, ${placed.length} ${scoredWord} ${pairWord} between ${bgc.consolidated_id} and ${accession} ` +
        `in ${orderWords}, ${isOrderOnlyBasis(view.basis) ? 'gene order only, ' : ''}not to scale: ` +
        placed.map(({ pair, gene: g }) => `${pair.source_locus}, ${geneRole(g, bgc).named}, to ${pair.target_locus} at ${identityLabel(pair.identity)}`).join('; ');
  const frameWords = reference === 'mibig' ? "the reference cluster's own frame" : frameShort;
  // the similarity the export's subtitle states: KnownClusterBlast's for the hit; the one-to-one percent a FunBGCs row records for an entry
  const oneToOne = reference === 'mibig_entry' ? entryMatch?.oneToOne : match?.oneToOne;
  const similarityWords =
    reference === 'mibig' ? `${hitScoreLabel}: ${hitScore ?? 'n/a'}%` : `One-to-one similarity: ${oneToOne != null ? `${oneToOne}%` : 'n/a'}`;
  const exportButton =
    placed.length > 0 ? (
      <ExportButton
        targetRef={svgRef}
        filename={`${bgc.consolidated_id}_synteny${reference !== 'mibig' ? `_${accession}` : ''}`}
        size="sm"
        title={
          reference === 'mibig'
            ? `MIBiG Synteny: ${bgc.consolidated_id} vs ${accession} (${known.word}${known.compound ? `: ${known.compound}` : ''})`
            : reference === 'mibig_entry'
              ? `MIBiG Entry Synteny: ${bgc.consolidated_id} vs ${accession}${entryMatch?.compounds ? ` (${entryMatch.compounds})` : ''}`
              : `FunBGCs Synteny: ${bgc.consolidated_id} vs ${accession}${match?.metabolite ? ` (${match.metabolite})` : ''}`
        }
        subtitle={syntenyExportSubtitle(reference, toScale ? 'scale' : 'ladder', view.basis, similarityWords)}
        metadata="FunSuite-BGC-Map Synteny"
        legend={[
          ...queryRoles.map((entry) => ({ ...entry, label: `Query gene: ${entry.label}` })),
          {
            label: toScale
              ? `${referenceName} reference gene (matched only, at its recorded position)`
              : `${referenceName} reference gene (${reference === 'mibig' ? 'locus tag only' : isOrderOnlyBasis(view.basis) ? 'its place in the entry only' : 'name only'})`,
            color: REFERENCE_FILL,
          },
          { label: `${reference === 'mibig' ? 'Scored' : 'Matched'} pair (DIAMOND identity)`, color: '#0e7490', shape: 'line' },
        ]}
      />
    ) : null;
  const collinearity = reference === 'mibig' ? mibigCollinearity(hit) : reference === 'mibig_entry' ? (entryMatch?.collinearityState ?? null) : (match?.collinearityState ?? null);

  return (
    <div className="space-y-4">
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/80 dark:bg-dark-900/80 p-5 shadow-lg backdrop-blur-sm space-y-4">
      {sources.length > 1 && (
        <SyntenySourceSwitch
          active={reference}
          available={sources}
          onChange={(source) => setPicked({ bgcId: bgc.consolidated_id, source, entry: mine?.entry ?? null })}
        />
      )}

      {reference === 'mibig_entry' && entryMatch !== null && (
        <>
          <MibigEntrySyntenyHeader
            match={entryMatch}
            matches={mibigEntries}
            onSelect={(entry) => setPicked({ bgcId: bgc.consolidated_id, source: 'mibig_entry', entry })}
            exportButton={exportButton}
          />
          {collinearity !== null && <CollinearityLine state={collinearity} />}
        </>
      )}

      {reference === 'funbgcs' && match !== null && (
        <>
          <FunbgcsSyntenyHeader
            match={match}
            matches={entries}
            onSelect={(entry) => setPicked({ bgcId: bgc.consolidated_id, source: 'funbgcs', entry })}
            exportButton={exportButton}
          />
          {collinearity !== null && <CollinearityLine state={collinearity} />}
        </>
      )}

      {reference === 'mibig' && hit !== null && (
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
              <div className="flex min-w-0 items-center gap-2">
                <Award className="w-4 h-4 shrink-0 text-cyan-600 dark:text-cyan-400" />
                <h4 className="min-w-0 break-words text-sm font-semibold text-slate-800 dark:text-slate-200">
                  MIBiG Synteny: {known.compound ?? hit.accession}
                </h4>
              </div>
              <KnownClusterChip view={known} />
              {/* a similarity pill only for a hit that may name the BGC: KnownClusterBlast's "100 %" of a weak hit would draw it as a good one (it stays in the export's subtitle) */}
              {hitScore !== null && known.mayName && (
                <span className="px-2 py-0.5 rounded-full bg-cyan-500/10 dark:bg-cyan-500/15 text-cyan-700 dark:text-cyan-300 border border-cyan-500/30 font-mono text-xs font-bold">
                  {hitScore}% {hitScoreLabel}
                </span>
              )}
              {hit.matched_genes_count !== undefined && (
                <span className="text-xs text-slate-500 dark:text-slate-400 font-mono">
                  ({hit.matched_genes_count}/{hit.total_query_genes ?? bgc.genes.length} query genes, {hit.matched_mibig_count ?? hit.matched_genes_count}/{hit.total_mibig_genes ?? '?'} MIBiG)
                </span>
              )}
            </div>
            {known.mayName && <p className="break-words text-xs text-slate-600 dark:text-slate-400 mt-0.5">{hit.description}</p>}
            <div className="mt-1.5">
              <KnownClusterNote view={known} />
              <MibigAnalogueNote known={bgcKnown} />
            </div>
            {collinearity !== null && (
              <div className="mt-1.5">
                <CollinearityLine state={collinearity} />
              </div>
            )}
          </div>

          <div className="flex shrink-0 items-center gap-2">
            <a
              href={`https://mibig.secondarymetabolites.org/repository/${hit.accession}`}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 whitespace-nowrap text-xs text-cyan-700 dark:text-cyan-400 hover:text-cyan-900 dark:hover:text-cyan-300 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 rounded"
            >
              <span>MIBiG Entry</span>
              <ExternalLink className="w-3.5 h-3.5" />
            </a>
            {exportButton}
          </div>
        </div>
      )}

      {totalPairs === 0 && (
        <div className="rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-dark-950/40 p-4 text-slate-600 dark:text-slate-400">
          <h5 className="text-sm font-semibold text-slate-800 dark:text-slate-200">No Gene Pairs Recorded</h5>
          <p className="text-xs mt-1 max-w-2xl">
            {reference === 'mibig_entry' && entryMatch !== null
              ? noPairsWords(entryMatch.pairs, accession)
              : reference === 'mibig' || match === null
                ? `This report holds no scored query/reference gene pairs for ${accession}, so there is nothing to draw. The hit itself is recorded: ${hitScoreLabel} ${hitScore !== null ? `${hitScore}%` : 'n/a'}.`
                : noPairsWords(match.pairs, accession)}
          </p>
        </div>
      )}

      {/* One row per pair, in the reference's own order (scoring order, or the order of the BGC's genes): the ladder, or the reference lane to scale (T164) */}
      {placed.length > 0 && (
        <div
          role="region"
          aria-label={`${referenceName} synteny gene pairs (scrolls sideways on a narrow screen)`}
          tabIndex={0}
          className="overflow-x-auto bg-slate-50 dark:bg-dark-950 rounded-xl border border-slate-200 dark:border-slate-800 p-2 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
        >
          <svg
            ref={svgRef}
            width={figW}
            height={figH}
            viewBox={`0 0 ${figW} ${figH}`}
            className="min-w-full select-none font-sans"
            role="img"
            aria-label={figureLabel}
          >
            {/* Column headings: the query BGC on the left, the reference (MIBiG or a FunBGCs entry) on the right */}
            <text x={QUERY_X} y={20}
              fontSize={FONT_SIZE} fontWeight="700"
              fontFamily="'JetBrains Mono', Menlo, monospace"
              className="fill-slate-800 dark:fill-slate-100"
            >
              {queryHeading}
            </text>
            <text x={toScale ? laneX : figW - 16} y={20} textAnchor={toScale ? 'start' : 'end'}
              fontSize={FONT_SIZE} fontWeight="700"
              fontFamily="'JetBrains Mono', Menlo, monospace"
              className="fill-purple-700 dark:fill-purple-300"
            >
              {toScale ? scaleHeading : refHeading}
            </text>

            {/* The ruler of the reference lane: the matched genes' span, positions in the reference's own frame */}
            {view.mode === 'scale' && (
              <g aria-hidden="true">
                {ticks.map((tick) => (
                  <g key={tick.position}>
                    <line
                      x1={laneX + tick.x} y1={AXIS_Y} x2={laneX + tick.x} y2={figH - 6} strokeWidth={1}
                      className="stroke-slate-300 dark:stroke-slate-700"
                    />
                    <text
                      x={laneX + tick.x} y={RULER_LABEL_Y} textAnchor="middle"
                      fontSize={FONT_SIZE}
                      fontFamily="'JetBrains Mono', Menlo, monospace"
                      className="fill-slate-700 dark:fill-slate-300"
                    >
                      {fmtPosition(tick.position)}
                    </text>
                  </g>
                ))}
                <line x1={laneX} y1={AXIS_Y} x2={laneX + LANE_W} y2={AXIS_Y} strokeWidth={1} className="stroke-slate-500 dark:stroke-slate-400" />
              </g>
            )}

            {placed.map(({ order, pair, gene: g }, i) => {
              const cy = firstRowY + i * ROW_H;
              // The recorded position of the reference gene, in the lane's own scale: null in the ladder.
              const position = view.mode === 'scale' ? referencePosition(pair) : null;
              const lane = position && view.mode === 'scale' ? referenceX(position, view.scale, LANE_W) : null;
              const top = cy - BOX_H / 2;
              const role = geneRole(g, bgc);
              const ink = role.text;
              // The query gene is an arrow in its own strand's direction (a plain box when the strand is unknown).
              const x2 = QUERY_X + queryW;
              const bodyX1 = g.strand === -1 ? QUERY_X + ARROW_W : QUERY_X;
              const bodyX2 = g.strand === 1 ? x2 - ARROW_W : x2;
              const queryShape =
                g.strand === 1
                  ? `${QUERY_X},${top} ${bodyX2},${top} ${x2},${cy} ${bodyX2},${top + BOX_H} ${QUERY_X},${top + BOX_H}`
                  : g.strand === -1
                    ? `${bodyX1},${top} ${x2},${top} ${x2},${top + BOX_H} ${bodyX1},${top + BOX_H} ${QUERY_X},${cy}`
                    : `${QUERY_X},${top} ${x2},${top} ${x2},${top + BOX_H} ${QUERY_X},${top + BOX_H}`;
              const queryAvail = bodyX2 - bodyX1 - 8;
              const queryCompress = g.locus_tag.length * CHAR_W > queryAvail;
              const refAvail = refW - 8;
              const refCompress = referenceBoxLabel(pair).length * CHAR_W > refAvail;
              const idLabel = identityLabel(pair.identity);

              return (
                <g key={order}>
                  <title>{`Pair ${order}: ${g.locus_tag} (${fmtPosition(g.start)}-${fmtPosition(g.end)}, strand ${strandSign(g.strand)}), ${role.named}, matches ${referenceDescription(pair)} of ${referenceName} ${accession} at ${idLabel} identity; ${referencePlaceWords(pair, position ? positionText(pair) : null, frameWords)}`}</title>
                  <text
                    x={ORDER_X} y={cy} textAnchor="end" dominantBaseline="central"
                    fontSize={FONT_SIZE}
                    fontFamily="'JetBrains Mono', Menlo, monospace"
                    className="fill-slate-600 dark:fill-slate-400"
                  >
                    {order}
                  </text>
                  <polygon points={queryShape} fill={role.bg} stroke={role.border} strokeWidth={1} />
                  <text
                    x={(bodyX1 + bodyX2) / 2}
                    y={cy + 0.5}
                    textAnchor="middle"
                    dominantBaseline="central"
                    fontSize={FONT_SIZE}
                    fontFamily="'JetBrains Mono', Menlo, monospace"
                    fontWeight="700"
                    fill={ink}
                    className={ink === INK_LIGHT ? 'pointer-events-none drop-shadow-[0_1px_2px_rgba(0,0,0,0.8)]' : 'pointer-events-none'}
                    textLength={queryCompress ? queryAvail : undefined}
                    lengthAdjust="spacingAndGlyphs"
                  >
                    {g.locus_tag}
                  </text>
                  <text
                    x={coordX} y={cy} dominantBaseline="central"
                    fontSize={FONT_SIZE}
                    fontFamily="'JetBrains Mono', Menlo, monospace"
                    className="fill-slate-700 dark:fill-slate-300"
                  >
                    {coordinateTexts[i]}
                  </text>
                  <line x1={lineX1} y1={cy} x2={lineX2} y2={cy} strokeWidth={2} className="stroke-cyan-700 dark:stroke-cyan-400" />
                  <text
                    x={(lineX1 + lineX2) / 2} y={cy - 5} textAnchor="middle"
                    fontSize={FONT_SIZE} fontWeight="700"
                    className="fill-cyan-700 dark:fill-cyan-400"
                    fontFamily="'JetBrains Mono', Menlo, monospace"
                  >
                    {idLabel}
                  </text>
                  {position && lane ? (
                    <>
                      <line x1={lineX2} y1={cy} x2={laneX + lane.x1} y2={cy} strokeWidth={1} strokeDasharray="2 3" className="stroke-cyan-700 dark:stroke-cyan-400" />
                      <polygon
                        points={arrowPoints(laneX + lane.x1, laneX + Math.max(lane.x2, lane.x1 + MIN_GENE_W), top, top + BOX_H, position.strand, ARROW_W)}
                        fill={REFERENCE_FILL}
                        stroke="#c084fc"
                        strokeWidth={1}
                      />
                      <text
                        x={tagX} y={cy} dominantBaseline="central"
                        fontSize={FONT_SIZE} fontWeight="700"
                        fontFamily="'JetBrains Mono', Menlo, monospace"
                        className="fill-purple-700 dark:fill-purple-300"
                      >
                        {referenceLabel(pair)}
                      </text>
                    </>
                  ) : (
                    <>
                      <rect
                        x={refX}
                        y={top}
                        width={refW}
                        height={BOX_H}
                        rx={3}
                        fill={REFERENCE_FILL}
                        stroke="#c084fc"
                        strokeWidth={1}
                      />
                      <text
                        x={refX + refW / 2}
                        y={cy + 0.5}
                        textAnchor="middle"
                        dominantBaseline="central"
                        fontSize={FONT_SIZE}
                        fontFamily="'JetBrains Mono', Menlo, monospace"
                        fontWeight="700"
                        fill={REFERENCE_INK}
                        className={REFERENCE_INK === INK_LIGHT ? 'pointer-events-none drop-shadow-[0_1px_2px_rgba(0,0,0,0.8)]' : 'pointer-events-none'}
                        textLength={refCompress ? refAvail : undefined}
                        lengthAdjust="spacingAndGlyphs"
                      >
                        {referenceBoxLabel(pair)}
                      </text>
                    </>
                  )}
                </g>
              );
            })}
          </svg>
        </div>
      )}

      {/* T371: what the query genes' fills say, in words, on the page as in the export (the colour is never the only cue) */}
      {placed.length > 0 && (
        <ul aria-label="Query gene roles" data-testid="synteny-role-legend" className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
          {queryRoles.map((entry) => (
            <li key={entry.label} className="flex items-center gap-1.5">
              <span className="w-3.5 h-3.5 rounded-sm" style={{ backgroundColor: entry.color }} aria-hidden="true" />
              <span className="text-slate-700 dark:text-slate-300 font-medium">Query gene: {entry.label}</span>
            </li>
          ))}
        </ul>
      )}

      {placed.length > 0 && (
        <p data-testid="synteny-caption" data-basis={view.basis ?? 'mixed'} className="text-xs text-slate-600 dark:text-slate-400 max-w-3xl">
          {syntenyCaption({ reference, mode: view.mode, basis: view.basis, totalPairs, positioned: view.positioned, recorded: view.recorded })}
        </p>
      )}
      {reference === 'funbgcs' && match !== null && match.pairs.state === 'pairs' && match.pairs.skipped > 0 && (
        <p className="text-xs text-slate-600 dark:text-slate-400 max-w-3xl">
          {match.pairs.skipped} recorded {match.pairs.skipped === 1 ? 'entry is' : 'entries are'} not a pair of the schema this page reads, so {match.pairs.skipped === 1 ? 'it is' : 'they are'} not drawn.
        </p>
      )}
      {reference === 'mibig_entry' && entryMatch !== null && entryMatch.pairs.state === 'pairs' && entryMatch.pairs.skipped > 0 && (
        <p className="text-xs text-slate-600 dark:text-slate-400 max-w-3xl">
          {entryMatch.pairs.skipped} recorded {entryMatch.pairs.skipped === 1 ? 'entry is' : 'entries are'} not a pair of the schema this page reads, so {entryMatch.pairs.skipped === 1 ? 'it is' : 'they are'} not drawn.
        </p>
      )}
      {reference === 'funbgcs' && match !== null && <FunbgcsUnmatchedGenes match={match} />}

      {unplaced.length > 0 && (
        <div className="rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-dark-950/40 p-4 text-slate-600 dark:text-slate-400">
          <h5 className="text-sm font-semibold text-slate-800 dark:text-slate-200">Query Gene Not in This BGC ({unplaced.length})</h5>
          <p className="text-xs mt-1 max-w-3xl">
            {placed.length === 0
              ? `No pair can be drawn: the query gene of ${totalPairs === 1 ? `the ${pairKind} pair is` : `each of the ${totalPairs} ${pairKind} pairs is`} not among this BGC's ${bgc.genes.length} genes.`
              : `${unplaced.length} of the ${totalPairs} ${pairKind} pairs ${unplaced.length === 1 ? 'names a query gene that is' : 'name query genes that are'} not among this BGC's ${bgc.genes.length} genes. ${unplaced.length === 1 ? 'It is' : 'They are'} not drawn against any other gene.`}
            {' '}Listed as the report records them (the number is the pair&apos;s place in the report&apos;s list):
          </p>
          <ul className="mt-2 space-y-0.5 text-xs font-mono text-slate-700 dark:text-slate-300">
            {unplaced.map(({ order, pair }) => (
              <li key={order}>
                {order}. {pair.source_locus} → {referenceDescription(pair)}, {identityLabel(pair.identity)} identity
                {toScale && `, reference gene at ${positionText(pair)}`}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
    {reference === 'mibig' && <FunbgcsRowsNote view={funbgcsRows} onRetry={retryFunbgcsRows} />}
    {hit === null && (
      <p data-testid="synteny-no-hit-note" className="text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
        No MIBiG hit is recorded for this locus, so the figure is a curated entry's alone. {noHitSentence}
      </p>
    )}
    {funbgcs && <FunbgcsEntryCard view={funbgcs} />}
    </div>
  );
};
