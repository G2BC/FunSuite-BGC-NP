import React from 'react';
import type { FinalView } from '../../../utils/finalOutputFiles';
import type { GenomeDashboardView } from '../../../utils/genomeDashboard';
import { genomeSectionsDrawn } from '../../../utils/genomeDashboard';
import { SectionNav } from '../DashboardSection';
import { BIOACTIVITIES_EMPTY, BioactivitiesSection } from '../sections/BioactivitiesSection';
import { CHEMICAL_STRUCTURES_EMPTY, ChemicalStructuresSection } from '../sections/ChemicalStructuresSection';
import { GenomeBgcAnnotationSection } from './GenomeBgcAnnotationSection';
import { GenomeBgcPredictionSection } from './GenomeBgcPredictionSection';
import { GenomeChemicalClassificationSection } from './GenomeChemicalClassificationSection';
import { GenomeGeneAnnotationSection } from './GenomeGeneAnnotationSection';
import { GenomeHead } from './GenomeHead';

/**
 * The genome dashboard of a dataset (the page the approved mock-ups `f1` and `f5` draw; T804, T805): the head, the numbered chips of its sections and the sections Gene Annotation, BGC
 * Prediction, BGC Annotation, Chemical Structures, Chemical Classification and Bioactivities. It takes a view model and the final output's listing and reads no record (`utils/genomeDashboard.ts` read them), so a test renders it without the app's context. A part the
 * dataset has no records for is not drawn: a result written before the GO terms, the family names or the virulence axis draws the rest, and a genome with no structure, class or profile of any cluster
 * has no section 5 to 7. `after` is a slot beyond the last section.
 */
export const GenomeDashboard: React.FC<{ view: GenomeDashboardView; sampleId: string | null; files: FinalView; after?: React.ReactNode }> = ({ view, sampleId, files, after }) => (
  <div className="space-y-0 pb-8" data-testid="genome-dashboard">
    <GenomeHead head={view.head} sampleId={sampleId} files={files} />
    <div className="mt-3">
      <SectionNav sections={genomeSectionsDrawn(view)} />
    </div>
    <GenomeGeneAnnotationSection view={view.geneAnnotation} />
    <GenomeBgcPredictionSection view={view.bgcPrediction} atlas={view.atlas} />
    <GenomeBgcAnnotationSection view={view.bgcAnnotation} />
    <ChemicalStructuresSection view={view.chemicalStructures} empty={CHEMICAL_STRUCTURES_EMPTY} />
    <GenomeChemicalClassificationSection view={view.chemicalClassification} />
    <BioactivitiesSection view={view.bioactivities} empty={BIOACTIVITIES_EMPTY} />
    {after}
  </div>
);
