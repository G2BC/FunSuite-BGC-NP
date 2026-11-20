import React from 'react';
import { RuleLink } from '../../common/RuleLink';
import type { GenePredictionView } from '../../../utils/starshipDashboard';
import { DashboardSection } from '../DashboardSection';
import type { PanelItem } from '../Panel';
import { MachineryTable } from './MachineryTable';
import { SupportFigure } from './SupportFigure';
import { ToolBars } from './ToolBars';

/**
 * Section 1 of the Starship dashboard, Gene Prediction (T801; the function `gene_prediction` of `docs/redesign/tools/build_sections.py`): how the genes of the element were made and how far to trust
 * them. Heading figures: the genes kept, the share of the element under a gene (a base under two genes counted once), the genes an intact protein alignment supports, the weak gene models and
 * the Starship machinery components that are intact. Panels: every source of a kept gene and the final gene set (the predictors, the evidence of MetaEuk, miniprot, starfish and the Pfam scan, the stages that combine them, T815), starfish's six families by state
 * (rule GP-12) and the support of every kept gene model (rule GP-18). A figure with no value and a panel with no records are not drawn; a result written before T790 has no support list and
 * draws the other two.
 */
export const GenePredictionSection: React.FC<{ view: GenePredictionView | null }> = ({ view }) => {
  if (view === null) return null;
  const { figures, support, bars, machinery } = view;
  const panels: PanelItem[] = [];
  if (bars !== null) panels.push({ title: 'Gene models, evidence and the final gene set', unit: 'by tool and by the stage that decided each kept gene', span: 12, body: <ToolBars view={bars} /> });
  if (machinery !== null) {
    panels.push({
      title: 'Starship machinery',
      unit: "starfish's gene families; one mark is one locus",
      rule: <RuleLink id="GP-12" />,
      span: 5,
      body: <MachineryTable view={machinery} />,
    });
  }
  if (support.state === 'recorded') {
    panels.push({
      title: 'How the kept gene models are supported',
      unit: `${support.total.toLocaleString('en-US')} kept genes, the weakest at the left; a column is a gene`,
      rule: <RuleLink id="GP-18" />,
      span: 12,
      body: <SupportFigure view={support} hostUsed={view.summary.host_models?.status === 'used'} />,
    });
  }
  return (
    <DashboardSection
      section="gene-prediction"
      figures={[
        { value: figures.genesKept, label: 'genes kept' },
        { value: figures.underGene === null ? null : `${Math.round(figures.underGene * 100)}%`, label: 'of the element under a gene' },
        { value: figures.withAlignment, label: 'with an intact protein alignment' },
        { value: figures.weak, label: 'weak gene models' },
        { value: figures.machinery, label: 'Starship machinery components intact' },
      ]}
      panels={panels}
    />
  );
};
