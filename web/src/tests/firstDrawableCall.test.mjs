import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as fdc from '../utils/firstDrawableCall.ts';

// T239: `utils/firstDrawableCall.ts` is the one place the pages learn that a module of the structure took the first call RAIChU can draw and
// not the tool's top call (`metadata.first_drawable_calls`, Chemical Structure guide 4.11, decision D19). This file checks it three ways:
//   1. against the real record: the entry the Chemical Structure step wrote for the demo's BGC_008 (module 2 drawn with Stachelhaus-NN's Ala, antiSMASH's 4clBza
//      set aside), word for word, and against the producer that writes it (its keys), the model (the method label) and the guide (the two
//      fixed sentences), so none of them can drift unseen;
//   2. against hand-written records: an absent field, a field that is not a list, entries that are not what the Chemical Structure step writes, a domain listed
//      twice, a missing rank, reason or method label, a ribbon whose monomer is not the call the record says was drawn;
//   3. against mutants: every rule is changed in a copy of the module, and the battery must notice.

const here = path.dirname(fileURLToPath(import.meta.url));
const webDir = path.resolve(here, '..', '..');
const repoRoot = path.resolve(webDir, '..');
const read = (...parts) => fs.readFileSync(path.join(repoRoot, ...parts), 'utf-8');
const producer = read('src', 'funsuite_bgc_np', 'chemical_structure.py');
const models = read('src', 'funsuite_bgc_np', 'consolidation', 'models.py');
const guide = read('docs', 'step_02_structure_prediction.md');
const types = read('web', 'src', 'types', 'bgc.ts');

/** The entry the Chemical Structure step wrote for BGC_008 of the demo `NC_007199.1` (`metadata.first_drawable_calls[0]`), as recorded. */
const REAL_ENTRY = {
  domain_id: 'nrpspksdomains_AFUA_6G12080_AMP-binding.1',
  locus_tag: 'AFUA_6G12080',
  top_call: { substrate: '4clBza', tool: 'antiSMASH_NRPSPredictor', method: null, confidence: 1.0 },
  used_call: { substrate: 'Ala', tool: 'Stachelhaus-NN', method: 'funsuite-heuristic:stachelhaus-nn', rank: 2 },
  method: 'funsuite-heuristic:first-drawable-call',
  reason:
    'the top call 4clBza (antiSMASH_NRPSPredictor) is a substrate RAIChU has no name for and would be drawn as a wildcard atom; ' +
    'the headline assembly uses the first call RAIChU can draw, Ala (Stachelhaus-NN, rank 2); the top call stays an alternative',
};

const record = (calls) => ({ metadata: { first_drawable_calls: calls } });
const entry = (over = {}) => ({ ...REAL_ENTRY, ...over });

/** Everything the battery expects of a copy of the module; returns the list of what it got wrong (empty for the real one). */
function battery(mod) {
  const wrong = [];
  const check = (name, fn) => {
    try {
      fn();
    } catch (error) {
      wrong.push(`${name}: ${error.message.split('\n')[0]}`);
    }
  };
  const notes = (calls) => [...mod.firstDrawableCalls(record(calls)).values()];

  check('the real entry becomes the note of its domain', () => {
    const map = mod.firstDrawableCalls(record([REAL_ENTRY]));
    assert.deepStrictEqual([...map.keys()], [REAL_ENTRY.domain_id]);
    assert.deepStrictEqual(map.get(REAL_ENTRY.domain_id), {
      domainId: REAL_ENTRY.domain_id,
      locusTag: 'AFUA_6G12080',
      used: { substrate: 'Ala', tool: 'Stachelhaus-NN', rank: 2 },
      top: { substrate: '4clBza', tool: 'antiSMASH_NRPSPredictor' },
      rule: 'FunSuite heuristic: first drawable call',
      reason: REAL_ENTRY.reason,
      summary: 'Drawn with Ala (Stachelhaus-NN, rank 2), not the top call 4clBza (antiSMASH_NRPSPredictor)',
    });
  });

  check('the reason is the record\'s, unchanged', () => {
    assert.strictEqual(notes([REAL_ENTRY])[0].reason, REAL_ENTRY.reason);
    const odd = 'Odd  CASE; with the two tools: 4clBza (A_B) -> Ala  .';
    assert.strictEqual(notes([entry({ reason: odd })])[0].reason, odd);
  });

  check('a record without the field gives no note (it renders as before)', () => {
    for (const prediction of [undefined, null, {}, { metadata: null }, { metadata: {} }, { metadata: { first_drawable_calls: [] } }]) {
      assert.strictEqual(mod.firstDrawableCalls(prediction).size, 0);
    }
  });

  check('a field that is not a list gives no note and does not throw', () => {
    for (const value of [{}, 'x', 3, true, { 0: REAL_ENTRY }, null]) assert.strictEqual(mod.firstDrawableCalls(record(value)).size, 0);
  });

  check('an entry that is not what the Chemical Structure step writes is dropped, its neighbours kept', () => {
    const bad = [
      null, 'x', 3, [], {},
      entry({ domain_id: undefined }), entry({ domain_id: '' }), entry({ domain_id: '  ' }), entry({ domain_id: 5 }),
      entry({ top_call: undefined }), entry({ top_call: null }), entry({ top_call: 'x' }), entry({ top_call: { substrate: '4clBza' } }),
      entry({ top_call: { tool: 'antiSMASH' } }), entry({ top_call: { substrate: '', tool: 'antiSMASH' } }),
      entry({ used_call: undefined }), entry({ used_call: { substrate: 'Ala' } }), entry({ used_call: { tool: 'Stachelhaus-NN' } }),
      entry({ used_call: { substrate: ' ', tool: 'Stachelhaus-NN' } }),
    ];
    const good = entry({ domain_id: 'dom-good' });
    const got = notes([...bad, good, ...bad]);
    assert.deepStrictEqual(got.map((n) => n.domainId), ['dom-good']);
  });

  check('an entry whose two calls are one substrate is dropped (it would say "not the top call Ala" of Ala)', () => {
    assert.strictEqual(notes([entry({ used_call: { ...REAL_ENTRY.used_call, substrate: '4clBza' } })]).length, 0);
    assert.strictEqual(notes([entry({ used_call: { ...REAL_ENTRY.used_call, substrate: ' 4clBza ' } })]).length, 0);
  });

  check('a domain listed twice has the first entry', () => {
    const got = notes([REAL_ENTRY, entry({ used_call: { ...REAL_ENTRY.used_call, substrate: 'Gly' } })]);
    assert.strictEqual(got.length, 1);
    assert.strictEqual(got[0].used.substrate, 'Ala');
  });

  check('the notes keep the recorded order, a prototype name is an ordinary domain id', () => {
    const got = mod.firstDrawableCalls(record([entry({ domain_id: 'b' }), entry({ domain_id: '__proto__' }), entry({ domain_id: 'a' }), entry({ domain_id: 'constructor' })]));
    assert.deepStrictEqual([...got.keys()], ['b', '__proto__', 'a', 'constructor']);
    assert.strictEqual(mod.noteFor(got, '__proto__').domainId, '__proto__');
    assert.strictEqual(mod.noteFor(got, 'toString'), null);
  });

  check('the rank is a whole number from 1 or it is not said', () => {
    const rank = (value) => notes([entry({ used_call: { ...REAL_ENTRY.used_call, rank: value } })])[0];
    assert.strictEqual(rank(3).used.rank, 3);
    assert.strictEqual(rank(3).summary, 'Drawn with Ala (Stachelhaus-NN, rank 3), not the top call 4clBza (antiSMASH_NRPSPredictor)');
    for (const bad of [undefined, null, 0, -1, 1.5, '2', NaN]) {
      assert.strictEqual(rank(bad).used.rank, null, String(bad));
      assert.strictEqual(rank(bad).summary, 'Drawn with Ala (Stachelhaus-NN), not the top call 4clBza (antiSMASH_NRPSPredictor)');
    }
    assert.strictEqual(rank(1).used.rank, 1);
  });

  check('a missing or blank reason is null, never a reason of the page\'s own', () => {
    for (const reason of [undefined, null, '', '   ', 4]) assert.strictEqual(notes([entry({ reason })])[0].reason, null);
  });

  check('a missing locus tag is null', () => {
    assert.strictEqual(notes([entry({ locus_tag: undefined })])[0].locusTag, null);
    assert.strictEqual(notes([entry({ locus_tag: '' })])[0].locusTag, null);
  });

  check('the method label is put in words mechanically, another kind of label is printed as recorded', () => {
    assert.strictEqual(mod.ruleWords('funsuite-heuristic:first-drawable-call'), 'FunSuite heuristic: first drawable call');
    assert.strictEqual(mod.ruleWords('funsuite-heuristic:wildcard-atom'), 'FunSuite heuristic: wildcard atom');
    assert.strictEqual(mod.ruleWords('funsuite-heuristic:'), 'FunSuite heuristic');
    assert.strictEqual(mod.ruleWords('upstream:raichu@1.0.2'), 'upstream:raichu@1.0.2');
    assert.strictEqual(mod.ruleWords('not_computed'), 'not_computed');
    for (const none of [undefined, null, '', ' ', 3, {}]) assert.strictEqual(mod.ruleWords(none), null);
    assert.strictEqual(notes([entry({ method: undefined })])[0].rule, null);
    assert.strictEqual(notes([entry({ method: 'upstream:x@1' })])[0].rule, 'upstream:x@1');
  });

  check('whitespace around a recorded string is not kept, the strings inside are', () => {
    const n = notes([entry({ domain_id: ' dom ', top_call: { substrate: ' 4clBza ', tool: ' antiSMASH_NRPSPredictor ' }, used_call: { substrate: ' Ala ', tool: ' Stachelhaus-NN ', rank: 2 } })])[0];
    assert.strictEqual(n.domainId, 'dom');
    assert.strictEqual(n.summary, 'Drawn with Ala (Stachelhaus-NN, rank 2), not the top call 4clBza (antiSMASH_NRPSPredictor)');
  });

  check('a long unbroken token is passed on whole', () => {
    const token = 'X'.repeat(400);
    const n = notes([entry({ top_call: { substrate: token, tool: token }, used_call: { substrate: token + 'Y', tool: token, rank: 2 }, reason: token })])[0];
    assert.ok(n.summary.includes(token) && n.reason === token);
  });

  check('a note is found for its domain, and for a ribbon module only while the monomer is the call drawn', () => {
    const map = mod.firstDrawableCalls(record([REAL_ENTRY]));
    const id = REAL_ENTRY.domain_id;
    assert.strictEqual(mod.noteFor(map, id).used.substrate, 'Ala');
    assert.strictEqual(mod.noteFor(map, id, 'Ala').domainId, id);
    assert.strictEqual(mod.noteFor(map, id, ' Ala ').domainId, id);
    assert.strictEqual(mod.noteFor(map, id, 'Trp'), null);
    assert.strictEqual(mod.noteFor(map, id, '4clBza'), null);
    assert.strictEqual(mod.noteFor(map, id, ''), null);
    assert.strictEqual(mod.noteFor(map, 'another-domain'), null);
    assert.strictEqual(mod.noteFor(map, 'another-domain', 'Ala'), null);
  });

  check('the accessible name carries the rule and then the sentence', () => {
    const map = mod.firstDrawableCalls(record([REAL_ENTRY]));
    assert.strictEqual(mod.noteName(map.get(REAL_ENTRY.domain_id)), 'FunSuite heuristic: first drawable call. Drawn with Ala (Stachelhaus-NN, rank 2), not the top call 4clBza (antiSMASH_NRPSPredictor)');
    const bare = mod.firstDrawableCalls(record([entry({ method: undefined })])).get(REAL_ENTRY.domain_id);
    assert.strictEqual(mod.noteName(bare), 'Drawn with Ala (Stachelhaus-NN, rank 2), not the top call 4clBza (antiSMASH_NRPSPredictor)');
  });

  check('the two fixed sentences', () => {
    assert.strictEqual(mod.FIRST_DRAWABLE_REASON_LABEL, 'Reason recorded by the Chemical Structure step: ');
    assert.strictEqual(mod.FIRST_DRAWABLE_NO_REASON, 'The Chemical Structure step recorded no reason for this choice.');
  });

  return wrong;
}

describe('The first drawable call is read from the record in one place and worded from it (T239)', () => {
  it('passes its own battery (the real BGC_008 entry, hand-written records, the edge cases)', () => {
    assert.deepStrictEqual(battery(fdc), []);
  });

  it('reads the keys the Chemical Structure step writes: the producer, the model, the types and the dictionary say the same', () => {
    const writer = producer.slice(producer.indexOf('def _first_drawable_calls('), producer.indexOf('def _monomer_sequence('));
    for (const key of ['domain_id', 'locus_tag', 'top_call', 'used_call', 'method', 'reason']) assert.ok(writer.includes(`"${key}":`), `The Chemical Structure step must write first_drawable_calls[].${key}`);
    for (const key of ['substrate', 'tool', 'method', 'rank']) assert.ok(writer.includes(`"${key}":`), `The Chemical Structure step must write used_call.${key}`);
    // the helper's reads are those keys and no others
    const helper = fs.readFileSync(path.join(here, '..', 'utils', 'firstDrawableCall.ts'), 'utf-8');
    const reads = [...helper.matchAll(/\b(?:raw|call)\.([a-z_]+)\b/g)].map((m) => m[1]);
    assert.deepStrictEqual([...new Set(reads)].sort(), ['domain_id', 'locus_tag', 'method', 'rank', 'reason', 'substrate', 'tool', 'top_call', 'used_call']);
    assert.ok(helper.includes('prediction?.metadata?.first_drawable_calls'));
    // the method label the rule is put in words from
    assert.ok(models.includes('FIRST_DRAWABLE_CALL_METHOD = heuristic_method("first-drawable-call")'));
    assert.strictEqual(fdc.ruleWords('funsuite-heuristic:first-drawable-call'), 'FunSuite heuristic: first drawable call');
    // the reason's own words: the sentence the producer writes is the one the real entry carries (the page prints it unchanged)
    for (const part of ['is a substrate RAIChU has no name for and would be ', 'drawn as a wildcard atom; the headline assembly uses the first call RAIChU can draw, ', 'the top call stays an alternative']) {
      assert.ok(producer.includes(part), `the producer no longer words the reason as the real record does: ${part}`);
      assert.ok(REAL_ENTRY.reason.includes(part.replace(/ $/, '')), part);
    }
    // the record's own rank sits in the reason as "rank N", the word the summary uses
    assert.ok(producer.includes('{chosen.substrate} ({chosen.tool}, rank {chosen.rank})'));
    // the TypeScript interface of the entry is the one the helper reads
    const noteFields = [...types.slice(types.indexOf('export interface FirstDrawableCall {'), types.indexOf('// What the Chemical Structure step did about the A domains whose predictors disagree')).matchAll(/\n {2}([a-z_]+)\??:/g)].map((m) => m[1]);
    assert.deepStrictEqual(noteFields.sort(), ['domain_id', 'locus_tag', 'method', 'reason', 'top_call', 'used_call']);
  });

  it('is quoted by the Chemical Structure guide: the words of the sentences, the rule\'s label and the example of the real record', () => {
    assert.ok(guide.includes(fdc.FIRST_DRAWABLE_REASON_LABEL.trim()), 'the guide must quote the reason label');
    assert.ok(guide.includes(fdc.FIRST_DRAWABLE_NO_REASON), 'the guide must quote the no-reason sentence');
    const note = fdc.firstDrawableCalls(record([REAL_ENTRY])).get(REAL_ENTRY.domain_id);
    assert.ok(guide.includes(note.summary), 'the guide must show the sentence the page says for BGC_008');
    assert.ok(guide.includes(note.rule), 'the guide must show the rule\'s label');
  });
});

describe('The battery can fail: mutated copies of utils/firstDrawableCall.ts disagree with it (T239)', () => {
  const source = fs.readFileSync(path.join(here, '..', 'utils', 'firstDrawableCall.ts'), 'utf-8');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-firstdrawable-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/firstDrawableCall.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const MUTANTS = [
    ['a field that is not a list is iterated', 'if (!Array.isArray(recorded)) return notes;', 'if (recorded == null) return notes;'],
    ['an entry with no domain id is kept', 'if (domainId === null || top === null || used === null) continue;', 'if (top === null || used === null) continue;'],
    ['an entry with no top call is kept', 'if (domainId === null || top === null || used === null) continue;', 'if (domainId === null || used === null) continue;'],
    ['an entry with no used call is kept', 'if (domainId === null || top === null || used === null) continue;', 'if (domainId === null || top === null) continue;'],
    ['a call with no tool is a call', 'if (substrate === null || tool === null) return null;', 'if (substrate === null) return null;'],
    ['a call with no substrate is a call', 'if (substrate === null || tool === null) return null;', 'if (tool === null) return null;'],
    ['two calls of one substrate make a note', 'if (top.substrate === used.substrate) continue;', ''],
    ['a domain listed twice has the last entry', 'if (notes.has(domainId)) continue;', ''],
    ['rank 0 is a rank', 'call.rank >= 1', 'call.rank >= 0'],
    ['a fractional rank is a rank', 'Number.isInteger(call.rank) && ', ''],
    ['a numeric string is a rank', "typeof call.rank === 'number' && Number.isInteger(call.rank) && call.rank >= 1 ? call.rank : null", 'Number(call.rank) >= 1 ? Number(call.rank) : null'],
    ['the summary says instead of', ', not the top call ${top.substrate}', ', instead of the top call ${top.substrate}'],
    ['the summary leaves the tools out', '(${used.tool}${rank}), not the top call ${top.substrate} (${top.tool})', '${rank}, not the top call ${top.substrate}'],
    ['the summary swaps the two calls', 'Drawn with ${used.substrate} (${used.tool}${rank}), not the top call ${top.substrate} (${top.tool})', 'Drawn with ${top.substrate} (${top.tool}${rank}), not the top call ${used.substrate} (${used.tool})'],
    ['a rank is said as a place', '`, rank ${used.rank}`', '`, call ${used.rank}`'],
    ['the reason is invented when the record has none', 'reason: nonEmptyString(raw.reason),', "reason: nonEmptyString(raw.reason) ?? 'The top call is not drawable',"],
    ['the reason is reworded', 'reason: nonEmptyString(raw.reason),', 'reason: nonEmptyString(raw.reason)?.toLowerCase() ?? null,'],
    ['strings are not trimmed', 'typeof value === \'string\' && value.trim() !== \'\' ? value.trim() : null', "typeof value === 'string' && value.trim() !== '' ? value : null"],
    ['a blank string is a value', "value.trim() !== '' ? value.trim() : null", 'value.trim() !== "" || true ? value.trim() : null'],
    ['a method label of another kind is rewritten', "if (!label.startsWith(HEURISTIC_PREFIX)) return label;", ''],
    ['the rule keeps its hyphens', ".replace(/-/g, ' ')", ''],
    ['the rule is invented', "const label = nonEmptyString(method);\n  if (label === null) return null;", "const label = nonEmptyString(method) ?? 'funsuite-heuristic:first-drawable-call';\n  if (label === null) return null;"],
    ['an empty heuristic name reads as a name', "return name === '' ? 'FunSuite heuristic' : `FunSuite heuristic: ${name}`;", 'return `FunSuite heuristic: ${name}`;'],
    ['the ribbon pairing guard is gone', "if (drawn !== undefined && drawn.trim() !== note.used.substrate) return null;", ''],
    ['the ribbon pairing guard is a prefix test', "drawn.trim() !== note.used.substrate", '!note.used.substrate.startsWith(drawn.trim())'],
    ['the ribbon pairing guard ignores the monomer', "drawn !== undefined && drawn.trim() !== note.used.substrate", 'false'],
    ['a note is found by another domain', "const note = notes.get(domainId) ?? null;", "const note = notes.get(domainId) ?? [...notes.values()][0] ?? null;"],
    ['the name leaves the rule out', 'return note.rule === null ? note.summary : `${note.rule}. ${note.summary}`;', 'return note.summary;'],
    ['the name puts the sentence first', '`${note.rule}. ${note.summary}`', '`${note.summary}. ${note.rule}`'],
    ['the reason label changes', "'Reason recorded by the Chemical Structure step: '", "'Reason: '"],
    ['the no-reason sentence changes', "'The Chemical Structure step recorded no reason for this choice.'", "'No reason.'"],
    ['the locus tag is invented', 'locusTag: nonEmptyString(raw.locus_tag),', "locusTag: nonEmptyString(raw.locus_tag) ?? 'unknown',"],
    ['a stray key is added to the map', 'const notes = new Map<string, FirstDrawableNote>();', 'const notes = new Map<string, FirstDrawableNote>(); notes.set("toString", null as never);'],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`fails when ${name}`, async () => {
      const mutant = await load(from, to);
      let noticed;
      try {
        noticed = battery(mutant).length > 0;
      } catch {
        noticed = true; // a mutant that breaks the battery's own reads is noticed too
      }
      assert.ok(noticed, `the battery did not notice: ${name}`);
    });
  }
});
