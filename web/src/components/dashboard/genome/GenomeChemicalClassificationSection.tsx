import React from 'react';
import type { ChemicalClassificationPanel, ChemicalClassificationView } from '../../../utils/chemicalClassificationDashboard';
import { bgcLinkProps } from '../../../utils/openBgc';
import { DashboardSection } from '../DashboardSection';
import type { PanelItem } from '../Panel';
import { ClusterMatrix } from '../charts/ClusterMatrix';
import { Donut } from '../charts/Donut';
import { HeatTable } from '../charts/HeatTable';
import { CHEMICAL_CLASSIFICATION_EMPTY, chemicalClassificationBody, chemicalClassificationItem } from '../sections/ChemicalClassificationSection';
import { ClassLink } from './ClassLink';

/** The body of a panel only the genome has; the panels a Starship shares are drawn by `chemicalClassificationBody`. */
function body(panel: ChemicalClassificationPanel): React.ReactNode {
  switch (panel.kind) {
    case 'ruleclass':
      return (
        <Donut
          name="Clusters by rule-based class"
          parts={panel.rows.map((row) => ({ key: row.key, label: row.label, plain: row.label, count: row.count, tone: row.tone }))}
          centre={panel.total.toLocaleString('en-US')}
          centreLabel="clusters"
        />
      );
    case 'agreement':
      return <HeatTable caption="Clusters by consensus class and rule-based class" rows={panel.rows.map((row) => ({ key: row.key, label: <ClassLink classWord={row.classWord} />, values: row.values }))} cols={panel.cols} stretch />;
    case 'chamoistable':
      return (
        <ClusterMatrix
          caption="ChemOnt classes CHAMOIS gives each cluster at probability 0.9 or more"
          columns={panel.columns.map((col) => ({ key: col.key, id: col.shortId, href: bgcLinkProps(col.clusterId, 'classification').href, title: col.classWord, band: col.tone }))}
          rows={panel.rows.map((row) => ({ key: row.key, name: row.name, count: row.clusters, cells: row.cells }))}
          floor={panel.floor}
          banded={panel.banded}
          bandKeys={panel.banded ? panel.bands.map((band) => ({ label: band.classWord, tone: band.tone })) : []}
        />
      );
    default:
      return chemicalClassificationBody(panel);
  }
}

const item = (panel: ChemicalClassificationPanel): PanelItem => chemicalClassificationItem(panel, body(panel));

/**
 * Section 6 of the GENOME dashboard, Chemical Classification (T805; the function `chemical_classification` (genome branch) of `docs/redesign/tools/build_sections.py`): the NP-Classifier and ClassyFire
 * hierarchies of every structure of record, ClassyFire's substituents and alternative parents, the clusters by the rule-based class, the consensus class against it and the CHAMOIS classes of every
 * cluster as one table. A panel is drawn only when the result has records for it, and a chart that names a cluster is a link to it; a genome with clusters and no class says so in one line.
 */
export const GenomeChemicalClassificationSection: React.FC<{ view: ChemicalClassificationView | null }> = ({ view }) => {
  if (view === null) return null;
  return <DashboardSection section="chemical-classification" figures={view.figures} panels={view.panels.map(item)} empty={CHEMICAL_CLASSIFICATION_EMPTY} />;
};
