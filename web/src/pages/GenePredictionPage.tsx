import React, { useMemo } from 'react';
import { Dna } from 'lucide-react';
import { useBgcData } from '../context/BgcDataContext';
import { OrganismPanel } from '../components/common/OrganismPanel';
import { NoDatasetScreen } from '../components/common/NoDatasetScreen';
import { StepStatusPanel } from '../components/common/StepStatusNote';
import { GenePredictionFilesCard } from '../components/genePrediction/GenePredictionFilesCard';
import { StarshipComponentsSection } from '../components/genePrediction/StarshipComponentsSection';
import {
  CurationSection,
  HostSection,
  PredictorsTable,
  ReadByBgcMining,
  RejectionsSection,
  RunFacts,
  STEP_ZERO_SECTION_CLASS,
} from '../components/genePrediction/StepZeroSections';
import { stepZeroView } from '../utils/genePrediction';
import { NOT_RECORDED_REASON_PREFIX } from '../utils/starshipComponents';
import { useGenePredictionFiles } from '../utils/useGenePredictionFiles';
import { GENE_PREDICTION, stepLabel, stepTitle } from '../utils/steps';

/**
 * The Gene Prediction page, `#/gene-prediction` (T553, board decision 65): what opt-in Gene Prediction decided for the sequence of the loaded dataset - the
 * status level the step recorded, the strategy and the tools that ran with their versions, the genes kept, the candidate models the gate rejected
 * by rule, the Starship components of starfish's six gene families with the state of each, the host genome found and what the run did with the network, the curation and the files. It shows only what the dataset holds
 * (`utils/genePrediction.ts`, the one reader): a dataset with no Gene Prediction record says why in the words of the job's own request, and lists nothing. The
 * page does not need a BGC: a Starship may have none, and Gene Prediction still ran. The files are the server's listing.
 */
export const GenePredictionPage: React.FC<{ navigate: (route: string) => void }> = ({ navigate }) => {
  const { report, servedSampleId } = useBgcData();
  // every hook runs before the early return below (a reload renders once without the dataset and again with it, error #310, T83)
  const view = useMemo(() => stepZeroView(report), [report]);
  const { files, retry } = useGenePredictionFiles(servedSampleId, view.state === 'recorded');

  if (!report.sample_id) {
    return <NoDatasetScreen navigate={navigate} icon={Dna} to={`see what ${stepTitle(GENE_PREDICTION)} predicted for the sequence`} />;
  }

  return (
    <div className="space-y-6" data-testid="gene-prediction-page">
      <OrganismPanel />

      <section aria-labelledby="gene-prediction-page-heading" className={`${STEP_ZERO_SECTION_CLASS} sm:space-y-4`}>
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <Dna className="w-5 h-5 shrink-0 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
            <h2 id="gene-prediction-page-heading" className="text-lg font-bold text-slate-900 dark:text-white tracking-tight">
              {stepLabel(GENE_PREDICTION)}
            </h2>
          </div>
        </div>

        <StepStatusPanel report={report} step={GENE_PREDICTION} />

        {view.state === 'absent' ? (
          <p
            data-testid="step-zero-absent"
            className="rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-dark-950/60 p-4 text-xs text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]"
          >
            {view.note}
          </p>
        ) : (
          <div className="space-y-5">
            <ReadByBgcMining read={view.readByBgcMining} note={view.readNote} />
            <RunFacts view={view} />

            <section aria-labelledby="step-zero-tools-heading" className="space-y-2">
              <h3 id="step-zero-tools-heading" className="text-sm font-bold text-slate-900 dark:text-white">Tools of the strategy</h3>
              <PredictorsTable rows={view.predictors} />
            </section>

            {/* T630 (board decision 73): a section is drawn for data only; a record with none of it says nothing, and no note explains the step */}
            {view.rejections.state === 'rows' && (
              <section aria-labelledby="step-zero-rejections-heading" className="space-y-2">
                <h3 id="step-zero-rejections-heading" className="text-sm font-bold text-slate-900 dark:text-white">Candidate models the gate rejected</h3>
                <RejectionsSection view={view.rejections} />
              </section>
            )}

            {/* the components section is data; a list the step could not read (its recorded error) is the one line of a failure (T630) */}
            {(view.components.state === 'rows' || view.components.note.startsWith(NOT_RECORDED_REASON_PREFIX)) && (
              <section aria-labelledby="step-zero-components-heading" className="space-y-2">
                <h3 id="step-zero-components-heading" className="text-sm font-bold text-slate-900 dark:text-white">Starship components</h3>
                <StarshipComponentsSection view={view.components} />
              </section>
            )}

            {view.host.state === 'recorded' && (
              <section aria-labelledby="step-zero-host-heading" className="space-y-2">
                <h3 id="step-zero-host-heading" className="text-sm font-bold text-slate-900 dark:text-white">Host-genome gene models</h3>
                <HostSection view={view.host} />
              </section>
            )}

            {view.curation.state === 'lines' && (
              <section aria-labelledby="step-zero-curation-heading" className="space-y-2">
                <h3 id="step-zero-curation-heading" className="text-sm font-bold text-slate-900 dark:text-white">Curation of the predictions</h3>
                <CurationSection view={view.curation} />
              </section>
            )}
          </div>
        )}
      </section>

      {view.state === 'recorded' && <GenePredictionFilesCard sampleId={servedSampleId} view={files} onRetry={retry} />}
    </div>
  );
};
