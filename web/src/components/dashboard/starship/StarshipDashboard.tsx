import React from 'react';
import type { FinalView } from '../../../utils/finalOutputFiles';
import type { SectionId } from '../../../utils/dashboardSections';
import type { StarshipDashboardView } from '../../../utils/starshipDashboard';
import { SectionNav } from '../DashboardSection';
import { ElementMap } from '../ElementMap';
import { BgcAnnotationSection, bgcAnnotationItem } from '../sections/BgcAnnotationSection';
import { BioactivitiesSection } from '../sections/BioactivitiesSection';
import { ChemicalClassificationSection } from '../sections/ChemicalClassificationSection';
import { ChemicalStructuresSection } from '../sections/ChemicalStructuresSection';
import { BgcPredictionSection } from './BgcPredictionSection';
import { ElementRecord } from './ElementRecord';
import { GeneAnnotationSection } from './GeneAnnotationSection';
import { GenePredictionSection } from './GenePredictionSection';
import { StarshipHead } from './StarshipHead';

/** The sections of the dashboard this view draws, in the order of the analysis (the navigation lists these and no other). */
export function sectionsDrawn(view: StarshipDashboardView): SectionId[] {
  const sections: SectionId[] = [];
  if (view.genePrediction !== null) sections.push('gene-prediction');
  if (view.geneAnnotation !== null) sections.push('gene-annotation');
  if (view.bgcPrediction.clusters.length > 0 || view.bgcPrediction.noneRecorded) sections.push('bgc-prediction');
  if (view.bgcAnnotation !== null && view.bgcAnnotation.panels.length > 0) sections.push('bgc-annotation');
  if (view.chemicalStructures !== null && view.chemicalStructures.panels.length > 0) sections.push('chemical-structures');
  if (view.chemicalClassification !== null && view.chemicalClassification.panels.length > 0) sections.push('chemical-classification');
  if (view.bioactivities !== null && view.bioactivities.panels.length > 0) sections.push('bioactivities');
  return sections;
}

/**
 * The Starship dashboard of a dataset (T801, the first half of the page the approved mock-ups `f2`, `f3` and `f4` draw): the head, the numbered chips of its sections, the element map, the sections Gene
 * Prediction, Gene Annotation and BGC Prediction, and the element record. It takes a view model and the final output's listing and reads no record (`utils/starshipDashboard.ts` read them), so a
 * test renders it without the app's context. A part the dataset has no records for is not drawn; a result written before the gene-model support, the GO terms or the family names draws the
 * rest. Sections 4 to 7 (BGC Annotation, Chemical Structures, Chemical Classification and Bioactivities, T802) need a detected cluster and are drawn only for one; `after` is a slot beyond them and `extraAnnotationPanels` the panels a caller adds to Gene Annotation.
 */
export const StarshipDashboard: React.FC<{
  view: StarshipDashboardView;
  sampleId: string | null;
  files: FinalView;
  after?: React.ReactNode;
  extraAnnotationPanels?: React.ComponentProps<typeof GeneAnnotationSection>['extra'];
}> = ({ view, sampleId, files, after, extraAnnotationPanels }) => (
  <div className="space-y-0 pb-8" data-testid="starship-dashboard">
    <StarshipHead head={view.head} sampleId={sampleId} files={files} />
    <div className="mt-3">
      <SectionNav sections={sectionsDrawn(view)} />
    </div>
    {view.map !== null && (
      <div className="mt-3">
        <ElementMap figure={view.map} />
      </div>
    )}
    <GenePredictionSection view={view.genePrediction} />
    <GeneAnnotationSection view={view.geneAnnotation} extra={[...view.geneFamilies.map(bgcAnnotationItem), ...(extraAnnotationPanels ?? [])]} />
    <BgcPredictionSection view={view.bgcPrediction} />
    <BgcAnnotationSection view={view.bgcAnnotation} />
    <ChemicalStructuresSection view={view.chemicalStructures} />
    <ChemicalClassificationSection view={view.chemicalClassification} />
    <BioactivitiesSection view={view.bioactivities} />
    {after}
    <ElementRecord rows={view.elementRecord} />
  </div>
);
