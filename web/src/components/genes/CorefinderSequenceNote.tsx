import React from 'react';
import type { CorefinderSequenceView } from '../../utils/annotationRecord';

/**
 * What CoreFinder did on the Gene Prediction sequence, in the dataset's own words, drawn only where it did not do its job (T614, T803; decision 73: a failure is one line, a run that went well says
 * nothing): CoreFinder always runs with Gene Prediction and labels every protein, and a sequence it skipped (more CDS than its cap with no window) or failed on is the amber line with the recorded
 * reason. `utils/annotationRecord.ts` reads the record (through `outsideBgcGenes`, the one reader); a dataset with no record, or a run that completed, draws nothing here.
 */
export const CorefinderSequenceNote: React.FC<{ view: CorefinderSequenceView }> = ({ view }) => {
  if (view.state !== 'skipped' && view.state !== 'failed') return null;
  return (
    <p className="text-xs text-amber-900 dark:text-amber-200 [overflow-wrap:anywhere]" data-testid="outside-genes-corefinder">
      <span className="font-semibold">{view.state === 'skipped' ? 'CoreFinder was not run on the sequence: ' : 'CoreFinder failed on the sequence: '}</span>
      {view.reason}
    </p>
  );
};
