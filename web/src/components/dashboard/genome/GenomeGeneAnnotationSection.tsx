import React from 'react';
import { RuleLink } from '../../common/RuleLink';
import type { GenomeGeneAnnotationView } from '../../../utils/genomeDashboard';
import { classTone } from '../../../utils/genomeBgcPrediction';
import { DashboardSection } from '../DashboardSection';
import type { PanelItem } from '../Panel';
import { CrossTable } from '../charts/CrossTable';
import { GoEnrichment } from '../charts/GoEnrichment';
import { bgcAnnotationItem } from '../sections/BgcAnnotationSection';
import { FigureLine } from '../sections/SectionParts';
import { coveragePanel, flagsPanel, geneAnnotationFigureList, levelPanel, localizationPanel, namingPanel, rolePanel } from '../starship/GeneAnnotationSection';

/** The genes by secretion class and by the number of membrane helices (rule BA-25), with the genes the GPI proxy reads as anchored in a line under the table. */
function topologyPanel(view: GenomeGeneAnnotationView): PanelItem | false {
  const table = view.topology;
  if (table === null) return false;
  return {
    title: 'Transmembrane and secreted proteins',
    unit: 'genes; a column is the number of membrane helices, a row the secretion class; shading is the share of the row',
    rule: <RuleLink id="BA-25" />,
    span: 4,
    body: (
      <div>
        <CrossTable
          caption="Genes by secretion class and by the number of transmembrane helices"
          corner={
            <>
              Secretion class <span className="block text-right font-normal">membrane helices</span>
            </>
          }
          rows={table.rows.map((row) => ({ key: row.key, label: row.label }))}
          cols={table.cols.map((col) => ({ key: col.key, label: col.label }))}
          values={table.values}
        />
        {table.anchored > 0 && <div className="mt-2"><FigureLine items={[{ value: table.anchored.toLocaleString('en-US'), label: 'with a GPI anchor by the proxy' }]} /></div>}
      </div>
    ),
  };
}

/**
 * Section 2 of the GENOME dashboard, Gene Annotation (T804; the function `gene_annotation` (genome branch) of `docs/redesign/tools/build_sections.py`): what the genes of the clusters are. Heading figures: the
 * genes, those with an assigned role, at level E1 or E2, with a product name, with an EC number, the transporters and the regulation genes. Panels, in this order: role, evidence level by role, where a product
 * name comes from, review flags, localization, transmembrane and secreted proteins (one table of the genes by secretion class and number of membrane helices), where the secreted proteins would go inside a PLANT cell (T831: LOCALIZER's prediction, beside the fungal cell's localization above it), the GO terms over-represented in the clusters of
 * each class and the annotator coverage. The protein classes and the families of the genes are in BGC Annotation: every annotated gene of a genome is a gene of a cluster. A panel is drawn only when the
 * result has records for it: a result with no GO block draws no GO panel.
 */
export const GenomeGeneAnnotationSection: React.FC<{ view: GenomeGeneAnnotationView | null }> = ({ view }) => {
  if (view === null) return null;
  const { genes, figures, go, coverage, hostLocalization } = view;
  const panels: (PanelItem | false)[] = [
    rolePanel(genes),
    levelPanel(genes),
    namingPanel(genes),
    flagsPanel(genes),
    localizationPanel(genes),
    topologyPanel(view),
    // T831: where the secreted proteins would go inside a PLANT cell, beside the fungal cell's localization above it
    hostLocalization !== null && bgcAnnotationItem(hostLocalization),
    go !== null && { title: 'GO term enrichment by cluster class', unit: go.unit, rule: <RuleLink id="BA-23" />, span: 12, body: <GoEnrichment view={go} classTone={classTone} /> },
    coveragePanel(coverage),
  ];
  return <DashboardSection section="gene-annotation" figures={geneAnnotationFigureList(figures)} panels={panels} />;
};
