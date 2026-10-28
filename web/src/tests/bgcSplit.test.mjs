import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as split from '../utils/bgcSplit.ts';

// T443 part (c): a BGC the consolidation cut out of a larger consensus BGC says so on the BGC page and in the Explorer, in the producer's words.
// `utils/bgcSplit.ts` is the one reader of `split_from`, `anchors` and `split_rule_version`; this file runs it over the REAL records of the
// Af293 re-consolidation (`bgcSplit.records.json`: BGC_050b holds the fumagillin anchors, BGC_050c the pseurotin one) and over mutants of the module.

const here = path.dirname(fileURLToPath(import.meta.url));
const source = fs.readFileSync(path.join(here, '..', 'utils', 'bgcSplit.ts'), 'utf-8');
const records = JSON.parse(fs.readFileSync(path.join(here, 'bgcSplit.records.json'), 'utf-8'));
const VERSION = '1:d2:hchemical_hybrid+interleaved:p-';

/** What is wrong with a copy of the module (the real one, or a mutant): empty when nothing is. */
function findings(mod) {
  const found = [];
  const check = (what, actual, expected) => {
    if (JSON.stringify(actual) !== JSON.stringify(expected)) found.push(`${what}: ${JSON.stringify(actual)}, expected ${JSON.stringify(expected)}`);
  };
  const two = mod.splitView(records.split_two_anchors);
  check('a part with two anchors: from', two?.from, 'BGC_050_NC_007201.1');
  check('a part with two anchors: tag', two?.tag, 'Split from BGC_050_NC_007201.1');
  check('a part with two anchors: anchors', two?.anchors, ['AFUA_8G00370', 'AFUA_8G00520']);
  check('a part with two anchors: version', two?.ruleVersion, VERSION);
  check(
    'a part with two anchors: sentence',
    two?.rest,
    `The consolidation found more than one independent core anchor in BGC_050_NC_007201.1 and cut it between them: this is one part. Its anchor genes: AFUA_8G00370, AFUA_8G00520. Split rule ${VERSION}.`,
  );
  const one = mod.splitView(records.split_one_anchor);
  check('a part with one anchor says "gene"', /Its anchor gene: AFUA_8G00540\./.test(one?.rest ?? ''), true);
  check('a whole BGC with anchors draws nothing', mod.splitView(records.whole_with_anchors), null);
  check('a whole BGC without anchors draws nothing', mod.splitView(records.whole_without_anchors), null);
  check('a report written before the rule draws nothing', mod.splitView(records.older_report), null);
  check('an empty split_from draws nothing', mod.splitView({ ...records.split_two_anchors, split_from: '  ' }), null);
  check('a null split_from draws nothing', mod.splitView({ ...records.split_two_anchors, split_from: null }), null);
  const bare = mod.splitView({ ...records.split_two_anchors, anchors: null, split_rule_version: null });
  check('a part whose anchors and version are not recorded says only what was cut', bare?.rest, 'The consolidation found more than one independent core anchor in BGC_050_NC_007201.1 and cut it between them: this is one part.');
  check('the row label of a part', mod.splitLabel(records.split_two_anchors), ', split from BGC_050_NC_007201.1');
  check('the row label of a whole BGC', mod.splitLabel(records.whole_with_anchors), '');
  return found;
}

describe('A BGC cut out of a larger consensus BGC says what it was cut from, and a whole BGC says nothing (T443 c)', () => {
  it('reads the real records as the producer wrote them', () => {
    assert.deepStrictEqual(findings(split), []);
  });

  it('is the only reader of the split fields and holds no state', () => {
    assert.doesNotMatch(source, /\bfetch\b|localStorage|document\.|window\./);
    assert.match(source, /export function splitView\(bgc: ConsolidatedBGC\): SplitView \| null/);
  });
});

describe('The battery can fail: mutated copies of utils/bgcSplit.ts disagree with it (T443 c)', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-bgcsplit-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/bgcSplit.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const MUTANTS = [
    ['a whole BGC draws a tag', "if (from === '') return null;", "if (from === 'never') return null;"],
    ['the id is not trimmed', "bgc.split_from.trim() : ''", "bgc.split_from : ''"],
    ['the tag says something else', '`Split from ${from}`', '`Part of ${from}`'],
    ['the anchors are left out', 'if (anchors.length > 0) parts.push', 'if (anchors.length > 99) parts.push'],
    ['one anchor is a plural', "anchors.length === 1 ? 'gene' : 'genes'", "'genes'"],
    ['the anchors are read as ids of the BGC', 'anchors = (bgc.anchors ?? []).map((anchor) => anchor.locus_tag)', 'anchors = (bgc.anchors ?? []).map((anchor) => anchor.basis)'],
    ['an empty version is said', "bgc.split_rule_version !== '' ? bgc.split_rule_version : null", 'bgc.split_rule_version'],
    ['the rule version is left out', 'if (ruleVersion !== null) parts.push', 'if (ruleVersion === 1) parts.push'],
    ['the label is said for a whole BGC', "return view === null ? '' : `, split from ${view.from}`;", 'return `, split from ${view?.from}`;'],
    ['the sentence names the part not the whole', 'independent core anchor in ${from} and cut it', 'independent core anchor in ${bgc.consolidated_id} and cut it'],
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
