import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as sc from '../utils/starshipComponents.ts';
import * as gp from '../utils/genePrediction.ts';
import { percentOfSequence } from '../utils/annotationRecord.ts';

// T628 (board decision 72, the user's decisions D1 to D7 of 2026-10-31): `utils/starshipComponents.ts` is the ONE reader of the Starship components of a Gene Prediction
// summary. This file checks it four ways, as `genePrediction.test.mjs` checks the page's other reader:
//   1. against the producer: the six families' words are the labels of `starfish_families.py`, the states, captain calls, lesion places and signals are the literals of
//      `models.py`, and each state's meaning says what the data dictionary's rule (§14.AJ) says;
//   2. against REAL records: `starshipComponents.records.json` holds three components of the 62 kb Starship SSB000756.1 as Gene Prediction wrote them (a YR gene that is
//      intact, a YR gene that is disrupted by a called lesion inside its intron, and a MYB gene);
//   3. against hand-written cases marked DERIVED (no real record holds them): a remnant, a truncated gene, a captain with no family hit, a run with no lesion calls, the
//      five other families, a report that records none, an empty list and a list that breaks the contract;
//   4. against mutants: every rule is changed in a copy of the module and the battery must notice.

const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(here, '..', '..', '..');
const read = (...parts) => fs.readFileSync(path.join(repoRoot, ...parts), 'utf-8');
const models = read('src', 'funsuite_bgc_np', 'consolidation', 'models.py');
const families = read('src', 'funsuite_bgc_np', 'gene_prediction', 'starfish_families.py');
const dictionary = read('docs', 'data_dictionary.md');
const REAL = JSON.parse(fs.readFileSync(path.join(here, 'starshipComponents.records.json'), 'utf-8'));

const pyWords = (name) => {
  const match = models.match(new RegExp(`\\n${name} = Literal\\[([^\\]]*)\\]`));
  assert.ok(match, `models.py must define ${name}`);
  return [...match[1].matchAll(/"([^"]+)"/g)].map((m) => m[1]);
};
const clone = (value) => JSON.parse(JSON.stringify(value));
const record = (index) => clone(REAL[index]);
/** A DERIVED component built from the real MYB one: only the fields the case is about are changed. */
const derived = (changes) => ({ ...clone(REAL[2]), ...changes });

/** Everything the battery expects of a copy of the module; returns the list of what it got wrong (empty for the real one). */
function battery(mod) {
  const wrong = [];
  const check = (name, fn) => {
    try {
      fn();
    } catch (error) {
      wrong.push(`${name}: ${String(error.message).split('\n')[0]}`);
    }
  };
  const view = (components, error = null) => mod.starshipComponentsView(components, error);

  check('the six families and their words are starfish_families.py\'s', () => {
    const labels = {};
    for (const m of families.matchAll(/StarfishFamily\((YR_FAMILY|"(\w+)"), "([^"]+)"/g)) labels[m[2] ?? 'tyr'] = m[3];
    assert.deepStrictEqual(Object.entries(mod.FAMILY_WORDS), Object.entries(labels));
    assert.deepStrictEqual(Object.keys(mod.FAMILY_WORDS), pyWords('StarfishFamilyKey'));
  });

  check('the states, in the rule\'s order, with their words and meanings', () => {
    const states = pyWords('StarshipComponentState');
    assert.deepStrictEqual([...mod.STATE_ORDER], states);
    assert.deepStrictEqual(Object.keys(mod.STATE_WORDS), states);
    assert.deepStrictEqual(Object.keys(mod.STATE_MEANINGS), states);
    assert.ok(/STARSHIP_COMPONENT_STATES: tuple\[str, \.\.\.\] = \("intact", "disrupted", "truncated", "remnant"\)/.test(models));
    assert.deepStrictEqual(mod.STATE_ORDER.map((s) => mod.STATE_WORDS[s]), ['Intact', 'Disrupted', 'Truncated', 'Remnant (no gene model)']);
  });

  check('each meaning says what the data dictionary\'s rule says (§14.AJ, D3)', () => {
    const rule = dictionary.slice(dictionary.indexOf('### AJ. `StarshipComponent` (T628)'), dictionary.indexOf('### AK.'));
    assert.ok(rule.length > 500, 'the dictionary has section AJ');
    for (const phrase of [
      '`remnant` (family domain hits and no kept gene',
      '`disrupted` (a *called* lesion',
      "lies in the gene's CDS, in one of its introns or at its terminal stop",
      '`truncated` (the protein covers less of the family HMM',
      '`intact`',
      'at least two organisms',
    ]) {
      assert.ok(rule.includes(phrase), `the dictionary says: ${phrase}`);
    }
    const m = mod.STATE_MEANINGS;
    assert.ok(/called lesion/.test(m.disrupted) && /frameshift or an in-frame stop/.test(m.disrupted) && /at least two organisms/.test(m.disrupted));
    assert.ok(/coding sequence/.test(m.disrupted) && /introns/.test(m.disrupted) && /terminal stop codon/.test(m.disrupted));
    assert.ok(/no called lesion/.test(m.intact) && /coding sequence/.test(m.intact) && /introns/.test(m.intact) && /terminal stop codon/.test(m.intact));
    assert.ok(/less of the family profile than the coverage floor/.test(m.truncated));
    assert.ok(/no gene model was kept/.test(m.remnant));
  });

  check('the captain calls, lesion places, signals and profile sources are the producer\'s', () => {
    assert.deepStrictEqual(Object.keys(mod.CAPTAIN_CALL_WORDS), pyWords('StarshipCaptainCall').filter((w) => w !== 'not_applicable'));
    assert.deepStrictEqual(Object.keys(mod.LESION_WHERE_WORDS), pyWords('LesionWhere'));
    const signals = models.match(/class StarshipComponentLesion[\s\S]*?signal: Literal\[([^\]]*)\]/);
    assert.ok(signals);
    assert.deepStrictEqual(Object.keys(mod.LESION_SIGNAL_WORDS), [...signals[1].matchAll(/"([^"]+)"/g)].map((m) => m[1]));
    const sources = models.match(/class StarshipComponentProfile[\s\S]*?source: Literal\[([^\]]*)\]/);
    assert.ok(sources);
    assert.deepStrictEqual(Object.keys(mod.PROFILE_SOURCE_WORDS), [...sources[1].matchAll(/"([^"]+)"/g)].map((m) => m[1]));
  });

  check('a state is recorded in the record and never in the name (D5), said once as a sentence', () => {
    assert.ok(/never carries/.test(mod.NAME_NOTE));
    assert.ok(dictionary.includes('the name never carries the state'));
    assert.ok(mod.CAPTAINS_NOT_CHOSEN.includes('none of them is chosen as the captain'));
  });

  check('a percentage is rounded as the producer\'s sentences round it', () => {
    for (const value of [0, 0.004, 0.125, 0.375, 0.4949, 0.5, 0.5611, 0.9565, 0.995, 1]) {
      const r = view([derived({ domain_coverage: value, coverage_floor: value })]).rows[0].coverage;
      assert.strictEqual(r.percent, `${percentOfSequence(value)}%`, String(value));
      assert.strictEqual(r.floor, `floor ${percentOfSequence(value)}%`, String(value));
    }
  });

  check('the real records: three rows, the producer\'s words and numbers', () => {
    const v = view(REAL);
    assert.strictEqual(v.state, 'rows');
    assert.strictEqual(v.total, '3 components.');
    assert.deepStrictEqual(v.rows.map((r) => [r.id, r.family, r.gene, r.state]), [
      ['SC001', 'tyr', 'SSB000756.1_g00010', 'intact'],
      ['SC002', 'tyr', 'SSB000756.1_g00210', 'disrupted'],
      ['SC003', 'myb', 'SSB000756.1_g00350', 'intact'],
    ]);
    assert.deepStrictEqual(v.byFamily.map((f) => [f.family, f.parts]), [['tyr', '1 intact, 1 disrupted'], ['myb', '1 intact']]);
    assert.strictEqual(v.noLocus, 'No locus recorded for: DUF3723; ferric reductase (FRE); NLR (NACHT, HET); patatin-like phospholipase (PLP).');
    assert.strictEqual(v.skipped, null);
    const [a, b, c] = v.rows;
    assert.strictEqual(a.familyWord, 'tyrosine recombinase (YR, Starship captain)');
    assert.strictEqual(a.locus, 'locus 622–3,185 (+ strand)');
    assert.strictEqual(a.genePlace, 'gene 502–3,197');
    assert.deepStrictEqual(a.profiles.map((p) => [p.source, p.name, p.accession, p.score, p.evalue, p.domains]), [
      ['starfish profile', 'prometheusFam', null, 'bit score 566.2', 'E-value 5.9e-174', null],
      ['Pfam entry', 'DUF3435', 'PF11917.14', 'bit score 186.5', 'E-value 5.68e-56', '3 domains'],
    ]);
    assert.deepStrictEqual(a.coverage, { state: 'value', percent: '100%', profile: 'DUF3435', floor: 'floor 50%' });
    assert.deepStrictEqual(a.captain, { call: 'called', words: 'Captain called by starfish', family: 'prometheusFam', score: 'bit score 589.2, E-value 4.2e-181' });
    assert.strictEqual(a.stateWord, 'Intact');
    assert.deepStrictEqual(a.reasons, REAL[0].state_reasons, 'the reasons are the producer\'s sentences, verbatim');
    assert.deepStrictEqual(a.lesions, []);
    assert.strictEqual(a.lesionsNote, null);
    assert.strictEqual(b.stateWord, 'Disrupted');
    assert.strictEqual(b.genePlace, 'gene 35,536–36,466');
    assert.deepStrictEqual(b.coverage, { state: 'value', percent: '56%', profile: 'clade1', floor: 'floor 50%' });
    assert.deepStrictEqual(b.reasons, REAL[1].state_reasons);
    assert.deepStrictEqual(b.lesions.map((l) => [l.call, l.signal, l.site, l.where, l.alignments]), [
      ['LC027', 'frameshift', '36,071–36,072', 'inside the intron 36,048–36,197', 'flagged by 1 protein alignment'],
      ['LC027', 'in-frame stop', '36,086–36,088', 'inside the intron 36,048–36,197', 'flagged by 12 protein alignments'],
      ['LC027', 'frameshift', '36,109', 'inside the intron 36,048–36,197', 'flagged by 1 protein alignment'],
      ['LC027', 'in-frame stop', '36,173–36,175', 'inside the intron 36,048–36,197', 'flagged by 1 protein alignment'],
    ]);
    assert.strictEqual(b.captain.family, 'prometheusFam');
    assert.strictEqual(c.familyWord, 'Myb DNA-binding');
    assert.strictEqual(c.locus, 'locus 59,759–61,069 (- strand)');
    assert.strictEqual(c.captain, null, 'a gene of another family has no captain call');
    assert.deepStrictEqual(c.coverage, { state: 'value', percent: '96%', profile: 'Myb_DNA-binding', floor: 'floor 50%' });
    assert.deepStrictEqual(c.profiles.map((p) => [p.source, p.name, p.accession, p.domains]), [['starfish profile', 'Myb_DNA-binding', null, null]]);
  });

  check('starfish calls every YR locus a captain and none is chosen as the captain (D4)', () => {
    const v = view(REAL);
    assert.strictEqual(v.captains.state, 'calls');
    assert.strictEqual(v.captains.note, mod.CAPTAINS_NOT_CHOSEN);
    assert.deepStrictEqual(v.captains.calls.map((c) => [c.id, c.gene, c.family, c.score, c.stateWord]), [
      ['SC001', 'SSB000756.1_g00010', 'prometheusFam', 'bit score 589.2, E-value 4.2e-181', 'Intact'],
      ['SC002', 'SSB000756.1_g00210', 'prometheusFam', 'bit score 254.7, E-value 1.5e-79', 'Disrupted'],
    ]);
    assert.ok(!/primary|best captain|the captain is/i.test(JSON.stringify(v.captains)), 'no captain is the main one');
    assert.strictEqual(v.captains.calls[1].place, 'locus 35,575–36,439 (+ strand), gene 35,536–36,466');
  });

  check('DERIVED: a remnant has no gene, no coverage and may still carry a captain call with no family hit', () => {
    const r = view([derived({ family: 'tyr', locus_tag: null, gene_start: null, gene_end: null, domain_coverage: null, coverage_profile: null, state: 'remnant', captain_call: 'called', captain_family: null, captain_bitscore: null, captain_evalue: null, state_reasons: ['family domain hits and no kept gene'], lesions: [], lesions_assessed: false })]).rows[0];
    assert.strictEqual(r.gene, null);
    assert.strictEqual(r.geneWords, 'No gene model (remnant)');
    assert.strictEqual(r.genePlace, null);
    assert.deepStrictEqual(r.coverage, { state: 'none', note: 'No gene, so no protein to measure.' });
    assert.deepStrictEqual(r.captain, { call: 'called', words: 'Captain called by starfish', family: 'no family hit', score: null });
    assert.strictEqual(r.stateWord, 'Remnant (no gene model)');
    assert.strictEqual(r.lesionsNote, null, 'no gene, so no lesion call to wait for');
    // a gene-less record whose state is not "remnant" breaks the contract: it is worded as recorded, not as a remnant
    assert.strictEqual(view([derived({ locus_tag: null, state: 'intact' })]).rows[0].geneWords, 'No gene model recorded');
  });

  check('DERIVED: a truncated gene, and a gene whose protein has no included domain of the family', () => {
    const t = view([derived({ state: 'truncated', domain_coverage: 0.3, state_reasons: ['covers 30%'] })]).rows[0];
    assert.strictEqual(t.stateWord, 'Truncated');
    assert.strictEqual(t.coverage.percent, '30%');
    assert.strictEqual(t.stateMeaning, mod.STATE_MEANINGS.truncated);
    const none = view([derived({ domain_coverage: null, coverage_profile: null })]).rows[0];
    assert.deepStrictEqual(none.coverage, { state: 'none', note: 'The protein has no included domain of the family profile.' });
  });

  check('DERIVED: a YR locus with only a Pfam domain is no captain call; starfish may not have answered', () => {
    const pfam = view([derived({ family: 'tyr', captain_call: 'not_called' })]);
    assert.strictEqual(pfam.rows[0].captain.words, 'Not a captain call: a Pfam captain-family domain only (starfish called none here)');
    assert.strictEqual(pfam.captains.state, 'none');
    assert.ok(/Pfam captain-family domain, not a captain call/.test(pfam.captains.note));
    const unanswered = view([derived({ family: 'tyr', captain_call: 'starfish_not_run' })]);
    assert.strictEqual(unanswered.captains.state, 'none');
    assert.ok(/starfish did not answer for this sequence/.test(unanswered.captains.note));
    assert.strictEqual(view([derived({})]).captains.state, 'none', 'a sequence with no YR locus has no captain');
    assert.ok(/No tyrosine recombinase \(YR\) locus/.test(view([derived({})]).captains.note));
  });

  check('DERIVED: a state with neither a reason nor a lesion says so, in place of a blank', () => {
    const none = view([derived({ state_reasons: [], lesions: [] })]).rows[0];
    assert.strictEqual(none.noReason, 'The report records no reason for this state.');
    assert.strictEqual(view(REAL).rows[0].noReason, null);
    assert.strictEqual(view(REAL).rows[1].noReason, null);
    // lesions without a sentence are a reason of their own: listed, not "no reason"
    const lesion = { call: 'LC001', signal: 'internal_stop', start: 10, end: 12, where: 'cds', intron_start: null, intron_end: null, alignments: 3 };
    assert.strictEqual(view([derived({ state: 'disrupted', state_reasons: [], lesions: [lesion] })]).rows[0].noReason, null);
  });

  check('DERIVED: no lesion calls (the protein evidence did not answer) is said for a gene, never for a remnant', () => {
    const r = view([derived({ lesions_assessed: false })]).rows[0];
    assert.strictEqual(r.lesionsNote, mod.LESIONS_NOT_ASSESSED);
    assert.strictEqual(view([derived({ lesions_assessed: true })]).rows[0].lesionsNote, null);
  });

  check('DERIVED: each of the five other families has its words and no captain call', () => {
    for (const family of ['duf3723', 'fre', 'myb', 'nlr', 'plp']) {
      const r = view([derived({ family })]).rows[0];
      assert.strictEqual(r.familyWord, mod.FAMILY_WORDS[family], family);
      assert.strictEqual(r.captain, null, family);
    }
  });

  check('DERIVED: a lesion in the coding sequence, at the terminal stop and in an intron whose span is not recorded', () => {
    const lesions = [
      { call: 'LC001', signal: 'internal_stop', start: 10, end: 12, where: 'cds', intron_start: null, intron_end: null, alignments: 3 },
      { call: null, signal: 'frameshift', start: 99, end: 99, where: 'terminal_stop', intron_start: null, intron_end: null, alignments: 1 },
      { call: 'LC002', signal: 'frameshift', start: 20, end: 21, where: 'intron', intron_start: null, intron_end: null, alignments: 2 },
    ];
    const r = view([derived({ state: 'disrupted', lesions })]).rows[0];
    assert.deepStrictEqual(r.lesions.map((l) => [l.call, l.signal, l.site, l.where]), [
      ['LC001', 'in-frame stop', '10–12', 'in the coding sequence'],
      [null, 'frameshift', '99', 'at the terminal stop codon'],
      ['LC002', 'frameshift', '20–21', 'inside an intron (span not recorded)'],
    ]);
  });

  check('DERIVED: nothing recorded is not none: null and absent say why, an error is said verbatim, an empty list is a result', () => {
    for (const absent of [null, undefined]) {
      const v = view(absent);
      assert.deepStrictEqual(v, { state: 'not_recorded', note: mod.NOT_RECORDED_NOTE });
    }
    const failed = view(null, 'starfish gave no answer: its toolkit is not installed');
    assert.strictEqual(failed.state, 'not_recorded');
    assert.strictEqual(failed.note, `${mod.NOT_RECORDED_REASON_PREFIX}starfish gave no answer: its toolkit is not installed`);
    assert.strictEqual(view(null, '   ').note, mod.NOT_RECORDED_NOTE, 'a blank reason is no reason');
    assert.deepStrictEqual(view([]), { state: 'none', note: mod.NONE_NOTE });
    assert.notStrictEqual(view([]).note, view(null).note);
    assert.deepStrictEqual(view({ not: 'a list' }), { state: 'not_recorded', note: mod.NOT_A_LIST_NOTE });
  });

  check('DERIVED: an entry that breaks the contract is counted and not shown; every entry broken is not recorded', () => {
    const v = view([...REAL, { component_id: 'SC9' }, 'text', null, { ...clone(REAL[0]), start: 0 }]);
    assert.strictEqual(v.state, 'rows');
    assert.strictEqual(v.rows.length, 3);
    assert.strictEqual(v.skipped, '4 entries of the list do not follow the contract and are not shown.');
    assert.strictEqual(view([...REAL, 7]).skipped, '1 entry of the list does not follow the contract and is not shown.');
    const all = view([{ component_id: 'SC9' }, 'text']);
    assert.strictEqual(all.state, 'not_recorded');
    assert.ok(all.note.startsWith('2 entries of the report'), all.note);
  });

  check('DERIVED: a family, state, call or lesion word the page does not know is printed as recorded, never mapped to another', () => {
    const r = view([derived({ family: 'future', state: 'future_state', state_reasons: ['x'], captain_call: 'future_call' })]).rows[0];
    assert.strictEqual(r.familyWord, 'future');
    assert.strictEqual(r.stateWord, 'future_state');
    assert.strictEqual(r.stateMeaning, '');
    const yr = view([derived({ family: 'tyr', captain_call: 'future_call' })]).rows[0];
    assert.strictEqual(yr.captain.words, 'Recorded as future_call');
    const noCall = clone(REAL[0]);
    delete noCall.captain_call;
    assert.strictEqual(view([noCall]).rows[0].captain.call, 'not_recorded');
  });

  check('DERIVED: a strand that is not 1 or -1 is "strand not recorded", never forward; an E-value is as recorded', () => {
    assert.strictEqual(view([derived({ strand: 0 })]).rows[0].locus, 'locus 59,759–61,069 (strand not recorded)');
    assert.strictEqual(view([derived({ strand: 1 })]).rows[0].locus, 'locus 59,759–61,069 (+ strand)');
    assert.deepStrictEqual(['5.9e-174', '1.5e-7', '0.0123', '0'], [5.9e-174, 1.5e-7, 0.0123, 0].map(mod.evalueWords));
    const noScore = derived({ profiles: [{ source: 'pfam', name: 'X', accession: null, bitscore: null, evalue: null, hits: 1, method: 'm' }] }).profiles;
    const p = view([derived({ profiles: noScore })]).rows[0].profiles[0];
    assert.deepStrictEqual([p.score, p.evalue, p.domains], ['no score recorded', 'no E-value recorded', '1 domain']);
    assert.deepStrictEqual(view([derived({ profiles: [] })]).rows[0].profiles, []);
  });

  check('the page reads it through the Gene Prediction reader: a summary with components, one without, one with an error', () => {
    const summary = {
      strategy: 'combined',
      policy_version: '1.18.0',
      max_sequence_bp_used: 1192580,
      input_record_id: 'SSB000756.1',
      input_length_bp: 62273,
      gene_count: 3,
      predictors: [],
      flags: [],
      status_level: 'complete',
    };
    const withRows = gp.stepZeroView({ metadata: { gene_prediction: { ...summary, starship_components: REAL } } });
    assert.strictEqual(withRows.components.state, 'rows');
    assert.strictEqual(withRows.components.rows.length, 3);
    assert.strictEqual(gp.stepZeroView({ metadata: { gene_prediction: summary } }).components.note, mod.NOT_RECORDED_NOTE);
    const errored = gp.stepZeroView({ metadata: { gene_prediction: { ...summary, starship_components: null, starship_components_error: 'no answer' } } });
    assert.strictEqual(errored.components.note, `${mod.NOT_RECORDED_REASON_PREFIX}no answer`);
    assert.strictEqual(gp.stepZeroView({ metadata: { gene_prediction: { ...summary, starship_components: [] } } }).components.state, 'none');
  });

  return wrong;
}

describe('the Starship components reader: one place, the producer\'s words, the real records (T628)', () => {
  it('holds on the real module', () => {
    assert.deepStrictEqual(battery(sc), []);
  });

  it('is built from real records: three components of SSB000756.1 with their called lesion inside an intron', () => {
    assert.strictEqual(REAL.length, 3);
    assert.deepStrictEqual(REAL.map((r) => [r.family, r.state, r.locus_tag]), [
      ['tyr', 'intact', 'SSB000756.1_g00010'],
      ['tyr', 'disrupted', 'SSB000756.1_g00210'],
      ['myb', 'intact', 'SSB000756.1_g00350'],
    ]);
    assert.ok(REAL[1].lesions.every((l) => l.call === 'LC027' && l.where === 'intron' && l.intron_start === 36048 && l.intron_end === 36197));
    assert.ok(!JSON.stringify(REAL).includes('/private/') && !JSON.stringify(REAL).includes('/Users/'), 'no path of this machine');
  });

  it('keeps the reasons the producer wrote, character for character (nothing is reworded)', () => {
    const v = sc.starshipComponentsView(REAL, null);
    v.rows.forEach((row, i) => assert.deepStrictEqual(row.reasons, REAL[i].state_reasons));
  });

  it('words nothing as "candidate" or "primary" and no state as a name (D4, D5)', () => {
    const everything = JSON.stringify(sc.starshipComponentsView(REAL, null));
    assert.ok(!/candidate/i.test(everything) && !/primary/i.test(everything));
    for (const word of Object.values(sc.STATE_WORDS)) assert.ok(!/Starship (captain|FRE|MYB)/.test(word), 'a state is no part of a gene name');
  });
});

describe('The battery can fail: mutated copies of utils/starshipComponents.ts disagree with it (T628)', () => {
  const source = fs.readFileSync(path.join(here, '..', 'utils', 'starshipComponents.ts'), 'utf-8');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-starship-components-'));
  const abs = (name) => pathToFileURL(path.join(here, '..', 'utils', name)).href;
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/starshipComponents.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    // the copy sits in a temporary directory: its two siblings are named by absolute address
    fs.writeFileSync(file, source.replace(from, to).replace("from './annotationRecord.ts'", `from '${abs('annotationRecord.ts')}'`).replace("from './geneStrand.ts'", `from '${abs('geneStrand.ts')}'`));
    return import(pathToFileURL(file).href);
  };
  const MUTANTS = [
    ['a family gets another word', "  duf3723: 'DUF3723',", "  duf3723: 'DUF 3723',"],
    ['the YR family loses its captain words', "  tyr: 'tyrosine recombinase (YR, Starship captain)',", "  tyr: 'tyrosine recombinase (YR)',"],
    ['the states are in another order', "export const STATE_ORDER: readonly StarshipComponentState[] = ['intact', 'disrupted', 'truncated', 'remnant'];", "export const STATE_ORDER: readonly StarshipComponentState[] = ['intact', 'truncated', 'disrupted', 'remnant'];"],
    ['a remnant is worded as a gene', "  remnant: 'Remnant (no gene model)',", "  remnant: 'Remnant',"],
    ['disrupted forgets the introns', "lies in the gene's coding sequence, in one of its introns or at its terminal stop codon.\",", "lies in the gene's coding sequence.\","],
    ['truncated forgets the floor', "less of the family profile than the coverage floor.", "less of the family profile."],
    ['the name note says the name carries the state', "the gene's product name never carries it, so a disrupted or truncated gene keeps the name of its family.", "the gene's product name says it."],
    ['a captain is one of the captains, chosen', "none of them is chosen as the captain.", "the best of them is the captain."],
    ['a Pfam-only YR domain is a captain call', "  not_called: 'Not a captain call: a Pfam captain-family domain only (starfish called none here)',", "  not_called: 'Captain called by starfish',"],
    ['a lesion in the CDS is worded as an intron one', "  cds: 'in the coding sequence',", "  cds: 'inside an intron',"],
    ['a stop codon lesion is worded as a frameshift', "internal_stop: 'in-frame stop'", "internal_stop: 'frameshift'"],
    ['an absent list is "none"', "  if (components === undefined || components === null) {", "  if (components === undefined) {"],
    ['an empty list is "not recorded"', "  if (components.length === 0) return { state: 'none', note: NONE_NOTE };", "  if (components.length === 0) return { state: 'not_recorded', note: NOT_RECORDED_NOTE };"],
    ['the producer\'s error is dropped', "note: reason === null ? NOT_RECORDED_NOTE : `${NOT_RECORDED_REASON_PREFIX}${reason}`", "note: NOT_RECORDED_NOTE"],
    ['an entry that breaks the contract is silently dropped', "skipped: skipped === 0 ? null :", "skipped: null, _x: skipped === 0 ? null :"],
    ['a state the page does not know is mapped to intact', "stateWord: known === null ? state : STATE_WORDS[known],", "stateWord: known === null ? STATE_WORDS.intact : STATE_WORDS[known],"],
    ['a family the page does not know is mapped to another', "familyWord: own(FAMILY_WORDS, family) ?? family,\n    gene,", "familyWord: own(FAMILY_WORDS, family) ?? FAMILY_WORDS.tyr,\n    gene,"],
    ['a strand not recorded is forward', "const strand = typeof raw.strand === 'number' ? raw.strand : null;", "const strand = typeof raw.strand === 'number' && raw.strand === -1 ? raw.strand : 1;"],
    ['a gene with no tag is a remnant whatever its state', "gene ?? (state === 'remnant' ? NO_GENE_REMNANT : NO_GENE_RECORDED)", "gene ?? NO_GENE_REMNANT"],
    ['a remnant gets a lesion note', "lesionsNote: !assessed && gene !== null ? LESIONS_NOT_ASSESSED : null,", "lesionsNote: !assessed ? LESIONS_NOT_ASSESSED : null,"],
    ['a run with lesion calls says it had none', "lesionsNote: !assessed && gene !== null ? LESIONS_NOT_ASSESSED : null,", "lesionsNote: null,"],
    ['the five other families get a captain call', "  if (family !== 'tyr') return null;", "  if (false) return null;"],
    ['a captain with no family hit shows no family', "family: text(raw.captain_family) ?? NO_FAMILY_HIT, score }", "family: text(raw.captain_family), score }"],
    ['a captain with no score shows one', "const score = bit === null && evalue === null ? null :", "const score = bit === null && evalue === null ? 'bit score 0' :"],
    ['a missing coverage is zero', "const coverage = fraction(raw.domain_coverage);\n  if (coverage === null) {", "const coverage = fraction(raw.domain_coverage) ?? 0;\n  if (false) {"],
    ['a coverage is rounded up at the half', "percent: `${percentOfSequence(coverage)}%`,", "percent: `${Math.round(coverage * 100 + 0.0001)}%`,"],
    ['the floor is not shown', "floor: floor === null ? 'floor not recorded' : `floor ${percentOfSequence(floor)}%`,", "floor: '',"],
    ['a state with no reason is left blank', "noReason: reasons.length === 0 && lesions.length === 0 ? NO_REASON_RECORDED : null,", "noReason: null,"],
    ['a state with a reason is said to have none', "noReason: reasons.length === 0 && lesions.length === 0 ? NO_REASON_RECORDED : null,", "noReason: reasons.length === 0 ? NO_REASON_RECORDED : null,"],
    ['the reasons are reworded', "const reasons = (Array.isArray(raw.state_reasons) ? raw.state_reasons : []).map(text).filter((reason): reason is string => reason !== null);", "const reasons = (Array.isArray(raw.state_reasons) ? raw.state_reasons : []).map(text).filter((reason): reason is string => reason !== null).map((reason) => reason.toUpperCase());"],
    ['an intron lesion forgets the intron', "where: where === 'intron' ? (introns ?? `${LESION_WHERE_WORDS.intron} (span not recorded)`) : (own(LESION_WHERE_WORDS, where) ?? where),", "where: own(LESION_WHERE_WORDS, where) ?? where,"],
    ['the captain list includes every YR locus', "    .filter((r) => r.captain?.call === 'called')", "    .filter((r) => r.captain !== null)"],
    ['a sequence with no YR locus says starfish called none there', "if (yr.length === 0) return { state: 'none', note: 'No tyrosine recombinase (YR) locus was found on this sequence, so starfish called no captain.' };", ''],
    ['the families with no locus are not named', "noLocus: noLocus.length === 0 ? null : `No locus recorded for: ${noLocus.join('; ')}.`,", "noLocus: null,"],
    ['the counts are not by family', ".filter((family) => rows.some((r) => r.family === family))\n      .map((family) => ({ family, familyWord: own(FAMILY_WORDS, family) ?? family, parts: stateParts(rows.filter((r) => r.family === family)) })),", ".filter((family) => rows.some((r) => r.family === family))\n      .map((family) => ({ family, familyWord: own(FAMILY_WORDS, family) ?? family, parts: stateParts(rows) })),"],
    ['a profile loses its source', "source: own(PROFILE_SOURCE_WORDS, source) ?? source,", "source: '',"],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`notices: ${name}`, async () => {
      const mod = await load(from, to);
      let found;
      try {
        found = battery(mod);
      } catch (error) {
        found = [`the checks stopped: ${error.message}`];
      }
      assert.ok(found.length > 0, `the mutant "${name}" passed every check`);
    });
  }
});
