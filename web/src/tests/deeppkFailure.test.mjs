import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

// T433 (board decision 53): a Deep-PK failure (service unreachable, an HTTP error that persists, a job past its deadline, an answer
// of an unknown shape) is recorded per BGC and does not stop Bioactivity & Properties. The launcher told the person the opposite
// ("If the service cannot be reached the job fails at that step"); this file keeps what it says equal to what the server does,
// reading both sources, and runs the check over mutated copies so that the check is known to notice.

const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(here, '..', '..', '..');
const read = (...parts) => fs.readFileSync(path.join(repoRoot, ...parts), 'utf-8');
const squash = (text) => text.replace(/\s+/g, ' ');

const home = read('web', 'src', 'pages', 'HomePage.tsx');
const runner = read('src', 'funsuite_bgc_np', 'server', 'pipeline_runner.py');
const step = read('src', 'funsuite_bgc_np', 'bioactivity_properties.py');

/** The launcher's note under the ticked Deep-PK box. */
function tickedNote(source) {
  const flat = squash(source);
  const start = flat.indexOf('The Bioactivity &amp; Properties step will send');
  assert.ok(start >= 0, 'the ticked Deep-PK note is in HomePage.tsx');
  return flat.slice(start, flat.indexOf('</p>', start));
}

/** Problems of a launcher source: what the note promises must not be that the job fails. */
function launcherProblems(source) {
  const note = tickedNote(source);
  const problems = [];
  if (/job fails/i.test(note)) problems.push('the note still says the job fails');
  // T772b: the note says what leaves the server and where, and nothing of what happens when the service fails (the card says it, `utils/stepStatus.ts`)
  if (!/will send this sample&apos;s unique predicted SMILES to the Deep-PK server/.test(note)) problems.push('the note does not say what is sent and where');
  return problems;
}

/** Problems of the server sources against that promise. */
function serverProblems(runnerSource, stepSource) {
  const problems = [];
  if (/except\s+DeepPKError/.test(runnerSource)) problems.push('the runner catches DeepPKError: it would stop the step');
  if (/import[^\n]*DeepPKError/.test(runnerSource)) problems.push('the runner imports DeepPKError');
  if (!/predict_many\(deeppk_smiles, record_service_errors=True\)/.test(stepSource)) problems.push('the step does not ask Deep-PK to record its failure');
  if (!/deeppk_meta\["error"\] = client\.service_error/.test(stepSource)) problems.push('the step does not record metadata.deeppk.error');
  const status = runnerSource.slice(runnerSource.indexOf('def _report_deeppk_status'), runnerSource.indexOf('def _report_chamois_status'));
  if (!/error = str\(info\.get\("error"\) or ""\)\.strip\(\)/.test(status) || !/"deeppk",\s*"failed"/.test(status)) {
    problems.push('the Deep-PK card is not set failed from metadata.deeppk.error');
  }
  return problems;
}

describe('a Deep-PK failure does not stop Bioactivity & Properties (T433)', () => {
  it('the launcher says the card fails and the step still reports ADMET-AI and PIKAChU', () => {
    assert.deepStrictEqual(launcherProblems(home), []);
  });

  it('the server records the failure and the card says it, with the job going on', () => {
    assert.deepStrictEqual(serverProblems(runner, step), []);
  });

  it('notices the old launcher sentence', () => {
    const old = home.replace(
      /which deletes stored data 7 days after the results are ready\./,
      'which deletes stored data 7 days after the results are ready. If the service cannot be reached the job fails at that step.',
    );
    assert.notStrictEqual(old, home, 'the mutation applied');
    assert.ok(launcherProblems(old).some((p) => p.includes('the job fails')));
    const silent = home.replace('will send this sample&apos;s unique predicted SMILES', 'will send this sample');
    assert.notStrictEqual(silent, home, 'the mutation applied');
    assert.ok(launcherProblems(silent).length >= 1);
  });

  it('notices a runner that catches the error again, or a step that raises it', () => {
    const catches = runner.replace('    report4 = predictor4.process_sample(', '    try:\n        pass\n    except DeepPKError:\n        raise\n    report4 = predictor4.process_sample(');
    assert.notStrictEqual(catches, runner);
    assert.ok(serverProblems(catches, step).some((p) => p.includes('catches DeepPKError')));
    const raises = step.replace(', record_service_errors=True', '');
    assert.notStrictEqual(raises, step);
    assert.ok(serverProblems(runner, raises).some((p) => p.includes('record its failure')));
    const silent = runner.replace('"deeppk",\n            "failed",', '"deeppk",\n            "completed",');
    assert.notStrictEqual(silent, runner);
    assert.ok(serverProblems(silent, step).some((p) => p.includes('not set failed')));
  });
});
