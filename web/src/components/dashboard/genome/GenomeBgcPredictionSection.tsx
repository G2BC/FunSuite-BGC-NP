import React from 'react';
import { RuleLink } from '../../common/RuleLink';
import type { GenomeBgcPredictionView } from '../../../utils/genomeBgcPrediction';
import { classTone } from '../../../utils/genomeBgcPrediction';
import type { AtlasView } from '../../../utils/clusterAtlas';
import { bgcLinkProps } from '../../../utils/openBgc';
import { ClusterAtlas } from '../ClusterAtlas';
import { DashboardSection } from '../DashboardSection';
import type { PanelItem } from '../Panel';
import { Barcode } from '../charts/Barcode';
import { Donut } from '../charts/Donut';
import { Scatter } from '../charts/Scatter';
import { StackedBars } from '../charts/StackedBars';
import { Upset } from '../charts/Upset';
import { DETECTOR_TONES } from '../starship/BgcPredictionSection';
import { CaptainsTable } from './CaptainsTable';
import { ClassLink } from './ClassLink';

/** The tiers, strongest first, in the section's own tone and lighter mixes of it, so a tier is a length and a legend entry and never a colour alone. */
const TIER_STEPS: readonly string[] = ['var(--dv-bar)', 'color-mix(in srgb, var(--dv-bar) 40%, var(--dv-surface))', 'color-mix(in srgb, var(--dv-bar) 18%, var(--dv-surface))', 'var(--dv-tone-3)'];

/**
 * Section 3 of the GENOME dashboard, BGC Prediction (T804; the function `bgc_prediction` (genome branch) of `docs/redesign/tools/build_sections.py`): what the detectors called, over every cluster. Heading figures:
 * the clusters, those with two or more detector types, at a contig edge, the megabases in clusters and the clusters with a captain within the recorded distance. Panels: clusters by class (each class a link to
 * the list of the clusters of that class), detector agreement, cluster size (each point a link to its cluster), evidence tier by class, every cluster column by column and the candidate captains; then,
 * for a genome of 40 clusters or fewer, the gene map of every cluster. A panel is drawn only when the result has records for it.
 */
export const GenomeBgcPredictionSection: React.FC<{ view: GenomeBgcPredictionView | null; atlas: AtlasView | null }> = ({ view, atlas }) => {
  if (view === null) return null;
  const { figures, captains } = view;
  const panels: (PanelItem | false)[] = [
    {
      title: 'Clusters by class',
      unit: 'clusters',
      span: 3,
      body: (
        <Donut
          name="Clusters by class"
          parts={view.classes.map((row) => ({
            key: row.classWord,
            label: <ClassLink classWord={row.classWord} />,
            plain: row.classWord,
            count: row.count,
            tone: classTone(row.classWord),
          }))}
          centre={figures.clusters.toLocaleString('en-US')}
          centreLabel="clusters"
        />
      ),
    },
    view.upset !== null && {
      title: 'Detector agreement',
      unit: 'clusters called by each combination of detectors',
      span: 4,
      body: <Upset name="Clusters by the detectors that called them" combos={view.upset.combos.map((combo) => ({ key: combo.key, members: combo.detectors, count: combo.clusters }))} members={view.upset.detectors.map((detector) => ({ name: detector.name, count: detector.clusters }))} />,
    },
    {
      title: 'Cluster size',
      unit: 'one point for each cluster',
      span: 5,
      body: (
        <Scatter
          name="Clusters by length and number of genes"
          points={view.size.map((point) => ({ key: point.key, x: point.x, y: point.y, tone: classTone(point.classWord), edge: 'var(--dv-edge)', hollow: point.hollow, href: bgcLinkProps(point.clusterId).href, words: point.words }))}
          xTitle="length, kb"
          yTitle="genes"
          keys={view.classes.map((row) => ({ label: row.classWord, tone: classTone(row.classWord) }))}
          legend={
            <ul aria-label="Key: the evidence tier of a point" className="m-0 mt-1 flex list-none flex-wrap gap-x-3.5 gap-y-0.5 p-0 text-caption text-slate-600 dark:text-slate-400">
              <li className="inline-flex items-center gap-1.5">
                <i aria-hidden="true" className="inline-block h-2.5 w-2.5 rounded-full border-[1.5px] border-slate-700 bg-slate-500 dark:border-slate-200 dark:bg-slate-400" />
                <span className="font-mono">{view.filledTier}</span>
              </li>
              {view.size.some((point) => point.hollow) && (
                <li className="inline-flex items-center gap-1.5">
                  <i aria-hidden="true" className="inline-block h-2.5 w-2.5 rounded-full border-[2.5px] border-slate-500 bg-white dark:border-slate-400 dark:bg-dark-900" />
                  <span>other tiers</span>
                </li>
              )}
            </ul>
          }
        />
      ),
    },
    view.tiers !== null && {
      title: 'Evidence tier by class',
      unit: 'clusters',
      rule: <RuleLink id="BM-9" />,
      span: captains !== null ? 3 : 4,
      body: (
        <StackedBars
          name="Clusters by evidence tier, for each class"
          rows={view.tiers.rows.map((row) => ({ key: row.classWord, label: <ClassLink classWord={row.classWord} />, parts: row.tiers }))}
          tones={Object.fromEntries(view.tiers.tiers.map((tier, i) => [tier, TIER_STEPS[Math.min(i, TIER_STEPS.length - 1)]]))}
          words={Object.fromEntries(view.tiers.tiers.map((tier) => [tier, tier]))}
        />
      ),
    },
    view.barcode !== null && {
      title: 'Every cluster, column by column',
      unit: 'class, detectors and core share of each cluster',
      span: captains !== null ? 5 : 8,
      body: (
        <Barcode
          name="Each cluster as a column: its class, the detectors that called it, and the share of its genes in the core extent"
          columns={view.barcode.columns.map((column) => ({ key: column.clusterId, words: column.words, band: classTone(column.classWord), called: column.detectors, share: column.coreShare }))}
          detectors={view.barcode.detectors.map((name) => ({ name, tone: DETECTOR_TONES[name] ?? 'var(--dv-tone-3)' }))}
          classKeys={view.classes.map((row) => ({ label: row.classWord, tone: classTone(row.classWord) }))}
        />
      ),
    },
    captains !== null && { title: captains.title, unit: 'starfish calls, with the nearest cluster on the contig', rule: <RuleLink id="BM-14" />, span: 4, body: <CaptainsTable view={captains} /> },
    atlas !== null && { title: 'Gene map of every cluster', unit: 'one map for each cluster, at one scale; a map is a link to its cluster', span: 12, body: <ClusterAtlas view={atlas} /> },
  ];
  return (
    <DashboardSection
      section="bgc-prediction"
      figures={[
        { value: figures.clusters, label: 'clusters' },
        { value: figures.multiEvidence, label: 'with two or more detector types' },
        { value: figures.atContigEdge, label: 'at a contig edge' },
        { value: figures.megabases, label: 'in clusters' },
        { value: figures.withCaptain, label: figures.reachWords === null ? '' : `with a captain within ${figures.reachWords}` },
      ]}
      panels={panels}
    />
  );
};
