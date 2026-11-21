import React from 'react';
import { bgcLinkProps, viewLinkProps } from '../../../utils/openBgc';
import type { GenomeAnnotationPanel, GenomeBgcAnnotationView } from '../../../utils/genomeBgcAnnotation';
import { DashboardSection } from '../DashboardSection';
import type { PanelItem } from '../Panel';
import { Columns } from '../charts/Columns';
import { HeatTable } from '../charts/HeatTable';
import { RankedBars } from '../charts/RankedBars';
import { Scatter } from '../charts/Scatter';
import { StackedBars } from '../charts/StackedBars';
import { CHART_LINK } from '../charts/chartLink';
import { BgcAnnotationBody, bgcAnnotationItem } from '../sections/BgcAnnotationSection';
import { panelRule } from '../sections/PanelRule';
import { ClassLink } from './ClassLink';

/** The body of a panel only the genome has; the panels a Starship shares are drawn by `BgcAnnotationBody`. */
const Body: React.FC<{ panel: GenomeAnnotationPanel }> = ({ panel }) => {
  switch (panel.kind) {
    case 'columns':
      return (
        <Columns
          name="Genes of each cluster by role"
          items={panel.items.map((item) => ({ key: item.key, title: item.title, parts: item.parts, band: item.band, href: bgcLinkProps(item.clusterId, 'annotate').href }))}
          tones={panel.tones}
          words={panel.words}
          bandKeys={panel.bands.map((band) => ({ label: band.classWord, tone: band.tone }))}
        />
      );
    case 'labels':
      return (
        <RankedBars
          name="Clusters by curated label"
          rows={panel.rows.map((row) => {
            const words = (
              <>
                {row.label !== '' && <span className="mr-1.5 font-mono">{row.label}</span>}
                {row.words}
              </>
            );
            return {
              key: row.key,
              label:
                row.filter === null ? (
                  words
                ) : (
                  <a {...viewLinkProps('clusters', { label: row.filter.label })} className={CHART_LINK}>
                    {words}
                  </a>
                ),
              count: row.count,
              tone: row.tone,
            };
          })}
        />
      );
    case 'closeness':
      return (
        <Scatter
          name="Clusters by the share of the reference's genes matched and the mean identity of the matched genes"
          points={panel.points.map((point) => ({ key: point.key, x: point.x, y: point.y, tone: point.tone, edge: 'var(--dv-edge)', href: bgcLinkProps(point.clusterId, 'synteny').href, words: point.words }))}
          xTitle="reference genes matched, %"
          yTitle="mean identity, %"
          keys={panel.keys.map((key) => ({ label: (<><span className="font-mono">{key.label}</span> {key.words}</>), tone: key.tone }))}
        />
      );
    case 'classes':
      return <RankedBars name="Genes by protein class; the bar takes the colour of the role the class gives" rows={panel.rows.map((row) => ({ key: row.key, label: row.label, count: row.count, tone: row.tone }))} />;
    case 'heat':
      return (
        <HeatTable
          caption="Genes of the clusters by class and role; a cell is shaded by its share of the row"
          rows={panel.rows.map((row) => ({ key: row.key, label: <ClassLink classWord={row.classWord} />, values: row.values }))}
          cols={panel.cols}
        />
      );
    case 'stacked':
      return <StackedBars name="Precursor and tailoring enzymes by enzyme class" rows={panel.rows} tones={panel.tones} words={panel.words} />;
    default:
      return <BgcAnnotationBody panel={panel} />;
  }
};

const GENOME_ONLY: ReadonlySet<string> = new Set(['columns', 'labels', 'closeness', 'classes', 'heat', 'stacked']);

function item(panel: GenomeAnnotationPanel): PanelItem {
  if (!GENOME_ONLY.has(panel.kind)) return bgcAnnotationItem(panel as Parameters<typeof bgcAnnotationItem>[0]);
  return { key: panel.key, title: panel.title, unit: panel.unit === '' ? undefined : panel.unit, rule: panelRule(panel.rule), span: panel.span, body: <Body panel={panel} /> };
}

/**
 * Section 4 of the GENOME dashboard, BGC Annotation (T804; the function `bgc_annotation` (genome branch) of `docs/redesign/tools/build_sections.py`): what the genes of the clusters are, over every cluster.
 * Heading figures: the clusters with a curated match (S1, S2), related (S3) and weak (S4), the scaffold biosynthesis genes, the tailoring enzymes and the families of regulators and of transporters.
 * Panels, in the user's order: role composition of every cluster; curated label; how close to a curated cluster; protein class; gene roles by class; core enzymes; catalytic checks of the cores;
 * the integrity check of each kind; precursor and tailoring enzymes; CAZymes; P450; MEROPS; regulator families; transporter families; the virulence axis; the self-resistance summary, only while the release gate of the track is
 * open. A panel is drawn only when the result has records for it, and a chart that names a cluster is a link to it. `null` for a result with no gene summary of any cluster.
 */
export const GenomeBgcAnnotationSection: React.FC<{ view: GenomeBgcAnnotationView | null }> = ({ view }) => {
  if (view === null || view.panels.length === 0) return null;
  const { figures } = view;
  return (
    <DashboardSection
      section="bgc-annotation"
      figures={[
        { value: figures.curated, label: 'curated matches (S1, S2)' },
        { value: figures.related, label: 'related (S3)' },
        { value: figures.weak, label: 'weak (S4)' },
        { value: figures.scaffold, label: 'scaffold biosynthesis genes' },
        { value: figures.tailoring, label: 'tailoring enzymes' },
        { value: figures.regulatorFamilies, label: 'regulator families' },
        { value: figures.transporterFamilies, label: 'transporter families' },
      ]}
      panels={view.panels.map(item)}
    />
  );
};
