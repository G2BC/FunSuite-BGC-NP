import React, { useMemo } from 'react';
import { GenomeDashboard } from '../components/dashboard/genome/GenomeDashboard';
import { useBgcData } from '../context/BgcDataContext';
import { genomeDashboardView } from '../utils/genomeDashboard';
import { useFinalOutputFiles } from '../utils/useFinalOutputFiles';

/**
 * The page a whole genome opens on, `#/s/<sample>/all/dashboard` (T804; `docs/redesign/proposal.md` section 6.3): the head, Gene Annotation, BGC Prediction and BGC Annotation over every cluster of the genome.
 * It draws the records of the genome shown. The dataset comes from the app's context; the Files menu's listing comes from the server (`useFinalOutputFiles`): until it is read the head is drawn without the
 * menu and the rest of the page does not wait.
 */
export const GenomeDashboardPage: React.FC = () => {
  const { report, servedSampleId } = useBgcData();
  const final = useFinalOutputFiles(servedSampleId);
  const view = useMemo(() => genomeDashboardView(report), [report]);
  return <GenomeDashboard view={view} sampleId={servedSampleId} files={final.files} />;
};
