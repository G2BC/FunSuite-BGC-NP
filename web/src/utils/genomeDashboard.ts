/**
 * What the GENOME dashboard draws, read from the dataset (T804; `docs/redesign/proposal.md` sections 6.3, 6.17 and 6.18, the function `genome_page` of `docs/redesign/tools/build_sections.py`): the head and the sections
 * Gene Annotation, BGC Prediction and BGC Annotation. The three chemistry sections (Chemical Structures, Chemical Classification, Bioactivities) are card T805.
 *
 * This file joins the genome's readers into one view model, `GenomeDashboardView`: the head and the figures of the Starship page (`utils/starshipDashboard.ts`), the genes of the clusters
 * (`utils/dashboardGenes.ts` `readGenomeGenes`: every annotated gene of a genome is a gene of a cluster), the GO terms by class of cluster (`utils/goTerms.ts`), and the sections' own models
 * (`utils/genomeBgcPrediction.ts`, `utils/clusterAtlas.ts`, `utils/genomeBgcAnnotation.ts`). `components/dashboard/genome/` draws the model and reads no record. The web computes no statistic: every figure
 * is a count of records or a value the producer wrote, a value the dataset does not hold is `null` (nothing is drawn for it, never a 0), and a block an older result lacks (the GO terms, the family names, the
 * virulence axis) is left out: the page draws what the result has, and a result with none of the new blocks draws without those panels and without an error.
 *
 * Pure: no rendering and no fetch, so `genomeDashboard.test.mjs` runs it without a browser over the real records of the approved page.
 */
import type { ConsolidatedSampleReport } from '../types/bgc';
import { atlasView } from './clusterAtlas.ts';
import type { AtlasView } from './clusterAtlas.ts';
import { geneAnnotationFigures, readGenomeGenes, topologyTable } from './dashboardGenes.ts';
import type { DashboardGene, GeneAnnotationFigures, TopologyTable } from './dashboardGenes.ts';
import type { SectionId } from './dashboardSections.ts';
import { genomeBgcAnnotationView } from './genomeBgcAnnotation.ts';
import type { GenomeBgcAnnotationView } from './genomeBgcAnnotation.ts';
import { genomeBgcPredictionView } from './genomeBgcPrediction.ts';
import type { GenomeBgcPredictionView } from './genomeBgcPrediction.ts';
import { goEnrichmentView } from './goTerms.ts';
import type { GoEnrichmentView } from './goTerms.ts';
import { sampleKind } from './sampleKind.ts';
import { annotatorCoverage, headView } from './starshipDashboard.ts';
import type { CoverageRow, HeadView } from './starshipDashboard.ts';

/** The GO terms over-represented in the clusters of each class, with the unit line of the panel. */
export type GenomeGo = GoEnrichmentView & { unit: string };

const n0 = (n: number): string => n.toLocaleString('en-US');

/** The unit line of the GO panel: what the circles count and which test the pipeline made (the web computes none). */
function goUnit(go: GoEnrichmentView): string {
  return (
    `terms over-represented among the genes of the clusters of a class, against the genes of all clusters; ${n0(go.annotated)} of ${n0(go.genes)} genes carry a term${go.sources.length > 0 ? ` (${go.sources.join(', ')})` : ''}; ` +
    `Fisher's exact test, adjusted p below ${go.alpha} (Benjamini and Hochberg); the four most significant of each class, one for each line of descent`
  );
}

export interface GenomeGeneAnnotationView {
  genes: readonly DashboardGene[];
  figures: GeneAnnotationFigures;
  topology: TopologyTable | null;
  /** The GO terms over-represented in the clusters of each class; `null` for a result with no GO block, or one with no class that has a term. */
  go: GenomeGo | null;
  coverage: CoverageRow[];
}

export interface GenomeDashboardView {
  head: HeadView;
  geneAnnotation: GenomeGeneAnnotationView | null;
  bgcPrediction: GenomeBgcPredictionView | null;
  /** The gene map of every cluster: only for a genome of 40 clusters or fewer. */
  atlas: AtlasView | null;
  bgcAnnotation: GenomeBgcAnnotationView | null;
}

/** Whether the dataset is a whole genome: the page is drawn for one (a Starship has its own dashboard). */
export const isGenomeDataset = (report: { metadata?: unknown } | null | undefined): boolean => sampleKind(report) === 'genome';

/** The sections this view draws, in the order of the analysis (the navigation lists these and no other). */
export function genomeSectionsDrawn(view: GenomeDashboardView): SectionId[] {
  const sections: SectionId[] = [];
  if (view.geneAnnotation !== null) sections.push('gene-annotation');
  if (view.bgcPrediction !== null) sections.push('bgc-prediction');
  if (view.bgcAnnotation !== null && view.bgcAnnotation.panels.length > 0) sections.push('bgc-annotation');
  return sections;
}

/** The whole genome dashboard of the dataset. */
export function genomeDashboardView(report: ConsolidatedSampleReport): GenomeDashboardView {
  const read = readGenomeGenes(report);
  const go = goEnrichmentView(report.metadata);
  const genes = read.state === 'genes' ? read.genes : [];
  const bgcPrediction = genomeBgcPredictionView(report);
  const clusters = bgcPrediction === null ? [] : bgcPrediction.clusters;
  return {
    head: headView(report, null),
    geneAnnotation: genes.some((gene) => gene.summarised)
      ? { genes, figures: geneAnnotationFigures(genes), topology: topologyTable(genes), go: go === null ? null : { ...go, unit: goUnit(go) }, coverage: annotatorCoverage(report.metadata) }
      : null,
    bgcPrediction,
    atlas: bgcPrediction !== null && bgcPrediction.atlas ? atlasView(clusters, genes) : null,
    bgcAnnotation: genomeBgcAnnotationView({ metadata: report.metadata, clusters, genes }),
  };
}
