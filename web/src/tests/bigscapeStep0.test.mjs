// T616 (the user's instruction of 2026-10-31: "when execute step 0, always skip big-scape"): with Gene Prediction BGC Mining never runs BiG-SCAPE, and the web
// says so in the words the producer recorded, with no component of its own. `bigscapeStep0.records.json` holds the two records the code writes (a Python test,
// `tests/test_step0_skips_bigscape.py`, keeps it equal to what the real consolidation of a Gene Prediction input and `job_parameters` write now): the dataset's
// `metadata.bigscape` (`skipped` and the reason that names the rule) and the web job's `metadata.parameters.bgc_mining.bigscape`.
import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { BIGSCAPE_WITH_STEP_0_NOTE, COREFINDER_WITH_STEP_0_NOTE } from '../utils/genePredictionLauncher.ts';
import { NO_REASON_RECORDED, miningToolState, noGcfWords } from '../utils/toolStates.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(here, '..', '..', '..');
const records = JSON.parse(fs.readFileSync(path.join(here, 'bigscapeStep0.records.json'), 'utf-8'));
const etl = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'etl.py'), 'utf-8');

/** A dataset as the server serves it: the records only (the views read `metadata`, and a report with no BGC is a report). */
const dataset = (metadata) => ({ sample_id: 'S', bgcs: [], tools_detected: [], metadata });

describe('A Gene Prediction input records BiG-SCAPE as skipped, and the web words the recorded reason unchanged (T616)', () => {
  const reason = records.metadata_bigscape.reason;

  it('reads the producer\'s record: skipped, with the reason that names the rule', () => {
    assert.strictEqual(records.metadata_bigscape.status, 'skipped');
    assert.match(reason, /on a Gene Prediction input/);
    assert.match(reason, /always skips/);
    const state = miningToolState(dataset({ bigscape: records.metadata_bigscape }), 'bigscape');
    assert.strictEqual(state.kind, 'skipped');
    assert.strictEqual(state.reason, reason, 'the reason is the record\'s, never retyped');
    assert.notStrictEqual(state.reason, NO_REASON_RECORDED);
  });

  it('says it on the GCF Network page and in the Explorer\'s cells through the same state', () => {
    const words = noGcfWords(dataset({ bigscape: records.metadata_bigscape }));
    assert.deepStrictEqual(words, { word: 'BiG-SCAPE skipped', title: `BiG-SCAPE skipped: ${reason}`, ran: false });
  });

  it('keeps a job\'s parameters readable when the report holds no BiG-SCAPE record (an older report of a Gene Prediction job)', () => {
    const parameters = { bgc_mining: { bigscape: records.parameters_bigscape } };
    assert.deepStrictEqual(records.parameters_bigscape, { run: false, skipped_with_step_0: true, reason });
    const state = miningToolState(dataset({ parameters }), 'bigscape');
    assert.strictEqual(state.kind, 'skipped');
    assert.match(state.reason, /bgc_mining\.bigscape\.run is false/);
  });

  it('keeps the other recorded states as they were', () => {
    const ran = miningToolState(dataset({ bigscape: { status: 'completed', method: 'upstream:big-scape@2.0.3', cutoff: 0.3, gcf_count: 2, gcf_reported: true } }), 'bigscape');
    assert.strictEqual(ran.kind, 'ran');
    const onRequest = miningToolState(dataset({ bigscape: { status: 'skipped', reason: 'BiG-SCAPE was skipped on request (--skip-bigscape)' } }), 'bigscape');
    assert.strictEqual(onRequest.kind, 'skipped');
    assert.strictEqual(onRequest.reason, 'BiG-SCAPE was skipped on request (--skip-bigscape)');
  });
});

describe('The launcher says BiG-SCAPE is not run with Gene Prediction (T616)', () => {
  it('names the step by its function, says BiG-SCAPE is skipped and always so, and is the mirror of CoreFinder\'s note', () => {
    assert.match(BIGSCAPE_WITH_STEP_0_NOTE, /^Not run with Gene Prediction:/);
    assert.match(BIGSCAPE_WITH_STEP_0_NOTE, /BiG-SCAPE/);
    assert.match(BIGSCAPE_WITH_STEP_0_NOTE, /always skips/);
    assert.ok(!/Step \d/.test(BIGSCAPE_WITH_STEP_0_NOTE), 'a step is named by its function in the web');
    assert.ok(COREFINDER_WITH_STEP_0_NOTE.startsWith('Always on with Gene Prediction:'), 'the other note of the launcher is the rule it mirrors');
  });

  it('says what the producer\'s reason says (the words are one rule in two places)', () => {
    const python = /^BIGSCAPE_STEP_0_REASON = "(.*)"$/m.exec(etl);
    assert.ok(python, 'etl.py names the reason');
    assert.match(python[1], /always skips it/);
    assert.match(python[1], /on a Gene Prediction input/);
    assert.match(BIGSCAPE_WITH_STEP_0_NOTE, /always skips BiG-SCAPE/);
  });
});
