import React, { useMemo } from 'react';
import { StarshipDashboard } from '../components/dashboard/starship/StarshipDashboard';
import { useBgcData } from '../context/BgcDataContext';
import { starshipDashboardView } from '../utils/starshipDashboard';
import { useFinalOutputFiles } from '../utils/useFinalOutputFiles';
import { useStarshipElement } from '../utils/useStarshipElement';

/**
 * The page a Starship opens on, `#/s/<sample>/all/dashboard` (T801; `docs/redesign/proposal.md` section 6.4): the whole element, its Gene Prediction, its Gene Annotation and the clusters a detector called.
 * It draws the records of the Starship shown and nothing of the other samples of its folder. The dataset comes from the app's context; the head's Starbase fields and the element record come from the
 * final output's Starship summary, which the page asks the server for once its listing names it (`useStarshipElement`): until it is read, or when it cannot be, the head and the record are drawn without
 * them and the rest of the page does not wait.
 */
export const StarshipDashboardPage: React.FC = () => {
  const { report, servedSampleId } = useBgcData();
  const final = useFinalOutputFiles(servedSampleId);
  const element = useStarshipElement(servedSampleId, final.files)[0]?.record ?? null;
  const view = useMemo(() => starshipDashboardView(report, element), [report, element]);
  return <StarshipDashboard view={view} sampleId={servedSampleId} files={final.files} />;
};
