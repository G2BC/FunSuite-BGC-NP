import React from 'react';
import type { FinalView } from '../../../utils/finalOutputFiles';
import type { GenomeDashboardView } from '../../../utils/genomeDashboard';
import { genomeSectionsDrawn } from '../../../utils/genomeDashboard';
import { SectionNav } from '../DashboardSection';
import { GenomeBgcAnnotationSection } from './GenomeBgcAnnotationSection';
import { GenomeBgcPredictionSection } from './GenomeBgcPredictionSection';
import { GenomeGeneAnnotationSection } from './GenomeGeneAnnotationSection';
import { GenomeHead } from './GenomeHead';

/**
 * The genome dashboard of a dataset (T804, the first half of the page the approved mock-ups `f1` and `f5` draw): the head, the numbered chips of its sections and the sections Gene Annotation, BGC
 * Prediction and BGC Annotation. It takes a view model and the final output's listing and reads no record (`utils/genomeDashboard.ts` read them), so a test renders it without the app's context. A part the
 * dataset has no records for is not drawn: a result written before the GO terms, the family names or the virulence axis draws the rest. `after` is a slot beyond the three sections, where the three
 * chemistry sections of the page go (card T805).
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
    {after}
  </div>
);
