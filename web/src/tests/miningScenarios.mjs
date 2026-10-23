// T431: the real BGC Mining datasets of `miningStates.scenarios.json` (see `miningStates.test.mjs` for how they were made) as the pages load them,
// shared by the state tests and the render tests. A module, not a test, so `node --test src/tests/*.test.mjs` does not run it alone.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const fixture = JSON.parse(fs.readFileSync(path.join(here, 'miningStates.scenarios.json'), 'utf-8'));

/** The web jobs: a dataset of the consolidation plus the parameters the runner wrote for the job. */
export const WEB_BASE = { webjob: 'twotools', webjob_notfound: 'twotools', webjob_nomibig_noparams: 'nomibig' };

export const scenarios = { ...fixture.scenarios };
for (const [name, base] of Object.entries(WEB_BASE)) {
  const report = structuredClone(fixture.scenarios[base]);
  report.metadata.parameters = fixture.job_parameters[name];
  // a job whose report predates T431 holds no record of the search or of BiG-SCAPE: only its parameters say what was asked
  if (name === 'webjob_nomibig_noparams') {
    delete report.metadata.mibig_blast;
    delete report.metadata.bigscape;
  }
  scenarios[name] = report;
}
