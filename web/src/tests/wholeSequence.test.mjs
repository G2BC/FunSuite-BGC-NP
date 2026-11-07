import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as whole from '../utils/wholeSequence.ts';

// T589 (the user's rule of 2026-10-30): a Gene Prediction Starship that no BGC Mining tool called is analysed as ONE BGC spanning the whole sequence,
// and every view says it is a FunSuite rule's unit of analysis and never a detection. `utils/wholeSequence.ts` is the one reader of
// `whole_sequence` and `metadata.whole_starship_bgc`; this file runs it over the REAL records of SSB000029.1 (`wholeSequence.records.json`:
// 77,903 bp, 27 genes, antiSMASH and f-BGM called nothing, consolidated by the real code) and over mutants of the module.

const here = path.dirname(fileURLToPath(import.meta.url));
const source = fs.readFileSync(path.join(here, '..', 'utils', 'wholeSequence.ts'), 'utf-8');
const records = JSON.parse(fs.readFileSync(path.join(here, 'wholeSequence.records.json'), 'utf-8'));
const REASON =
  'No BGC Mining tool called a BGC on this sequence from Gene Prediction (asked: antismash, fbgm, funbgcex), so the whole sequence is analysed as one BGC (a FunSuite rule, not a detection).';

/** What is wrong with a copy of the module (the real one, or a mutant): empty when nothing is. */
function findings(mod) {
  const found = [];
  const check = (what, actual, expected) => {
    if (JSON.stringify(actual) !== JSON.stringify(expected)) found.push(`${what}: ${JSON.stringify(actual)}, expected ${JSON.stringify(expected)}`);
  };
  const view = mod.wholeSequenceView(records.whole);
  check('the badge words', view?.tag, 'Whole sequence, no detector called it');
  check('the note heading', view?.heading, 'Whole-sequence BGC, not a detection.');
  check('the reason is the producer\'s', view?.reason, REASON);
  check(
    'the note',
    view?.rest,
    `${REASON} It spans the whole sequence (1-77,903 bp) with 27 genes from Gene Prediction; it has no tool prediction, no detector support and no core. Rule funsuite-heuristic:whole-starship-bgc, version 1.`,
  );
  check('the rule version', view?.ruleVersion, '1');
  check('the tools asked', view?.detectorsAsked, ['antismash', 'fbgm', 'funbgcex']);
  check('a detected BGC draws nothing', mod.wholeSequenceView(records.detected), null);
  check('a null record draws nothing', mod.wholeSequenceView({ ...records.whole, whole_sequence: null }), null);
  check('a report written before T589 draws nothing', mod.wholeSequenceView((({ whole_sequence, ...rest }) => rest)(records.whole)), null);
  check('a record with no reason keeps the rest of the sentence', mod.wholeSequenceView({ ...records.whole, whole_sequence: { ...records.whole.whole_sequence, reason: ' ' } })?.rest.startsWith('It spans'), true);
  check('one gene is singular', /with 1 gene from Gene Prediction;/.test(mod.wholeSequenceView({ ...records.whole, whole_sequence: { ...records.whole.whole_sequence, gene_count: 1 } })?.rest ?? ''), true);
  check('the row label', mod.wholeSequenceLabel(records.whole), ', whole sequence, no detector called it');
  check('the row label of a detected BGC', mod.wholeSequenceLabel(records.detected), '');
  check('the track subtitle', mod.wholeSequenceSubtitle(records.whole), 'Whole sequence, no detector called it');
  check('the track subtitle of a detected BGC', mod.wholeSequenceSubtitle(records.detected), null);
  check('the count', mod.wholeSequenceCount([records.whole, records.detected, records.detected]), 1);
  check('the tile note of one', mod.wholeSequenceTileNote([records.whole]), ' · 1 whole sequence, not a detection');
  check('the tile note of two', mod.wholeSequenceTileNote([records.whole, records.whole]), ' · 2 whole sequences, not a detection');
  check('the tile note of none', mod.wholeSequenceTileNote([records.detected]), '');
  check(
    'the dashboard sentence for the one BGC',
    mod.wholeSequenceNote([records.whole]),
    'The one BGC is the whole Gene Prediction sequence: no BGC Mining tool called a BGC, so it is analysed as one BGC by a FunSuite rule. It is not a detection.',
  );
  check(
    'the dashboard sentence among detected BGCs',
    mod.wholeSequenceNote([records.whole, records.detected]),
    '1 of the 2 BGCs is the whole Gene Prediction sequence analysed as one BGC by a FunSuite rule: no BGC Mining tool called it. Not a detection.',
  );
  check('no dashboard sentence for detected BGCs', mod.wholeSequenceNote([records.detected]), null);
  // the report's rule record
  check('an applied rule says nothing here (the BGC says it)', mod.wholeSequenceRuleNote({ whole_starship_bgc: records.rule_applied }), null);
  check(
    'a rule that did not apply says why',
    mod.wholeSequenceRuleNote({ whole_starship_bgc: records.rule_not_applied }),
    "This Gene Prediction input has no whole-sequence BGC (rule funsuite-heuristic:whole-starship-bgc, version 1): the rule is switched off (TOOL_DEFAULTS['whole_starship_bgc']['enabled'] is false).",
  );
  check('a report with no rule record says nothing', mod.wholeSequenceRuleNote({}), null);
  check('no metadata says nothing', mod.wholeSequenceRuleNote(undefined), null);
  check('a null rule record says nothing', mod.wholeSequenceRuleNote({ whole_starship_bgc: null }), null);
  check(
    'the rule\'s reason is trimmed',
    mod.wholeSequenceRuleNote({ whole_starship_bgc: { ...records.rule_not_applied, reason: '  switched off  ' } })?.endsWith('): switched off.'),
    true,
  );
  check(
    'a record with no reason says so',
    mod.wholeSequenceRuleNote({ whole_starship_bgc: { ...records.rule_not_applied, reason: '' } })?.endsWith('the record gives no reason.'),
    true,
  );
  return found;
}

describe('A BGC that is the whole Gene Prediction sequence says it is no detection, and a detected BGC says nothing (T589)', () => {
  it('reads the real records as the producer wrote them', () => {
    assert.deepStrictEqual(findings(whole), []);
  });

  it('is the only reader of the record and holds no state', () => {
    assert.doesNotMatch(source, /\bfetch\b|localStorage|document\.|window\./);
    assert.match(source, /export function wholeSequenceView\(bgc: ConsolidatedBGC\): WholeSequenceView \| null/);
  });

  it('the real record is what the producer promises: no tool prediction, no detector support, an empty core, class Other, tier Low', () => {
    const bgc = records.whole;
    assert.strictEqual(bgc.method, 'funsuite-heuristic:whole-starship-bgc');
    assert.deepStrictEqual(bgc.tool_predictions, []);
    assert.strictEqual(bgc.whole_sequence.detector_predictions, 0);
    assert.strictEqual(bgc.core.status, 'empty');
    assert.strictEqual(bgc.consensus_class, 'Other');
    assert.strictEqual(bgc.consensus_tier, 'Low');
    assert.strictEqual(bgc.max_start, 1);
    assert.strictEqual(bgc.whole_sequence.start, bgc.max_start);
    assert.strictEqual(bgc.whole_sequence.end, bgc.max_end);
    for (const gene of bgc.genes) assert.deepStrictEqual(gene.detector_support.detectors, []);
  });
});

describe('The battery can fail: mutated copies of utils/wholeSequence.ts disagree with it (T589)', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-wholeseq-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/wholeSequence.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const MUTANTS = [
    ['a detected BGC draws a badge', "if (record === undefined || record === null) return null;", "if (record === undefined) return null;"],
    ['the badge calls it a detection', "'Whole sequence, no detector called it'", "'Whole sequence, detected'"],
    ['the heading says detected', "'Whole-sequence BGC, not a detection.'", "'Whole-sequence BGC.'"],
    ['the reason is not trimmed', "record.reason.trim() : ''", "record.reason : ''"],
    ['the reason is left out', 'if (reason !== \'\') parts.push(reason);', 'if (reason === 1) parts.push(reason);'],
    ['the span is not said', "`It spans the whole sequence (${record.start.toLocaleString()}-${record.end.toLocaleString()} bp)", "`It spans the sequence (${record.start}-${record.end} bp)"],
    ['one gene is plural', "record.gene_count === 1 ? '' : 's'", "'s'"],
    ['it claims a core', 'it has no tool prediction, no detector support and no core.', 'it has no tool prediction and no detector support.'],
    ['the rule version is left out', "if (ruleVersion !== '') parts.push", "if (ruleVersion === 1) parts.push"],
    ['the row label is said for a detected BGC', "return wholeSequenceView(bgc) === null ? '' : `, ${WHOLE_SEQUENCE_TAG.toLowerCase()}`;", 'return `, ${WHOLE_SEQUENCE_TAG.toLowerCase()}`;'],
    ['the subtitle is said for a detected BGC', 'return wholeSequenceView(bgc) === null ? null : WHOLE_SEQUENCE_TAG;', 'return WHOLE_SEQUENCE_TAG;'],
    ['the count counts every BGC', 'bgcs.filter((bgc) => wholeSequenceView(bgc) !== null).length', 'bgcs.length'],
    ['the tile note is said for none', "return count === 0 ? '' :", "return count === -1 ? '' :"],
    ['the tile note is not plural', "whole sequence${count === 1 ? '' : 's'}, not a detection", 'whole sequence, not a detection'],
    ['the dashboard sentence is said for none', 'if (count === 0) return null;', 'if (count === -1) return null;'],
    ['the dashboard calls it a detection', 'It is not a detection.', 'It is a detection.'],
    ['an applied rule is worded as a failure', 'record.applied) return null', 'false) return null'],
    ['a missing rule record is worded', 'record === undefined || record === null || record.applied', 'record === undefined || record.applied'],
    ["the rule's reason is not trimmed", "record.reason.trim() : '';\n  return `This Gene Prediction", "record.reason : '';\n  return `This Gene Prediction"],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`notices: ${name}`, async () => {
      const mod = await load(from, to);
      let found;
      try {
        found = findings(mod);
      } catch (error) {
        found = [`the checks stopped: ${error.message}`];
      }
      assert.ok(found.length > 0, `the mutant "${name}" passed every check`);
    });
  }
});
