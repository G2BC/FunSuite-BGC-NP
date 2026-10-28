import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as sel from '../utils/substrateSelection.ts';

// T453 (board decision 56): `utils/substrateSelection.ts` is the one place the pages learn which substrate an A domain was CALLED, which was
// DRAWN, why, and what each call's number is (`score_type`). This file checks it three ways:
//   1. against REAL records: the A domains of the Af293 run (GCF_000002655.1) the Chemical Structure step wrote on this branch, default run, PARAS on
//      (`substrateSelection.records.json`: FmqA anthranilic acid called and Ala drawn, BGC_035's alanine against antiSMASH's Pro, antiSMASH's undrawable
//      Aad, a dHpg the reference does not meet in fungi, and the A domain of a Partial record where nothing is drawn);
//   2. against hand-written records: a report written before T453, an AT domain, a basis that is not what the step writes, the typed score words;
//   3. against mutants: every rule is changed in a copy of the module, and the battery must notice.

const here = path.dirname(fileURLToPath(import.meta.url));
const webDir = path.resolve(here, '..', '..');
const repoRoot = path.resolve(webDir, '..');
const records = JSON.parse(fs.readFileSync(path.join(here, 'substrateSelection.records.json'), 'utf-8')).domains;
const byId = (suffix) => records.find((r) => r.domain_id.endsWith(suffix));
const guide = fs.readFileSync(path.join(repoRoot, 'docs', 'chemical_structure.md'), 'utf-8');
const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');

const FMQA = byId('AFUA_6G12080_AMP-binding.1');
const BGC035_ALA = byId('AFUA_5G12730_AMP-binding.6');
const BGC035_AAD = byId('AFUA_5G12730_AMP-binding.4');
const DHPG = byId('AFUA_3G15270_AMP-binding.2');
const PARTIAL = records.find((r) => r.selection_basis.drawn_rule === 'not_drawn');
const OLD = { domain_id: 'D', locus_tag: 'L', domain_type: 'A', tool: 'antiSMASH_NRPSPredictor', predicted_substrate: 'Pro', confidence: 1 };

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

  check('FmqA is called anthranilic acid (PARAS, 0.915 vote fraction) and drawn with Ala, and the note says both', () => {
    const view = mod.domainSelection(FMQA);
    assert.deepStrictEqual([view.called.substrate, view.called.tool, view.called.score.text], ['anthranilic acid', 'PARAS', '0.915 vote fraction']);
    assert.deepStrictEqual([view.drawn.substrate, view.drawn.tool, view.drawn.score.text], ['Ala', 'Stachelhaus-NN', '0.6 match rank']);
    assert.strictEqual(view.differs, true);
    assert.strictEqual(view.note.summary, 'Called anthranilic acid (PARAS, 0.915 vote fraction); drawn Ala (Stachelhaus-NN, 0.6 match rank)');
    assert.strictEqual(view.note.reason, FMQA.selection_basis.reason, 'the reason is the record\'s, unchanged');
    assert.strictEqual(view.note.rule, 'FunSuite heuristic: substrate selection');
  });

  check('a called substrate that is drawn has no note', () => {
    const view = mod.domainSelection(BGC035_ALA);
    assert.strictEqual(view.differs, false);
    assert.strictEqual(view.note, null);
    assert.strictEqual(view.called.substrate, 'alanine');
    assert.strictEqual(view.drawn.substrate, 'alanine');
    assert.strictEqual(view.calledRule, 'paras_vote_fraction_at_or_above_floor');
    assert.strictEqual(view.floor, 0.6);
  });

  check('an undrawable antiSMASH call (Aad) says what was drawn instead, with a constant that is no score', () => {
    const view = mod.domainSelection(BGC035_AAD);
    assert.strictEqual(view.called.score.text, 'no score');
    assert.strictEqual(view.called.score.number, null);
    assert.strictEqual(view.differs, true);
    assert.strictEqual(view.note.summary, 'Called Aad (antiSMASH_NRPSPredictor); drawn Ser (Stachelhaus-NN, 0.6 match rank)');
  });

  check('a substrate the reference does not meet in fungi is marked, in words, and changes nothing else', () => {
    const view = mod.domainSelection(DHPG);
    assert.strictEqual(view.implausible, true);
    assert.strictEqual(view.called.implausible, true);
    assert.match(view.note.summary, /dHpg: not met in fungi in the reference table \(a review marker, not a veto\)$/);
    assert.strictEqual(view.drawn.substrate, 'Pro');
    assert.strictEqual(mod.domainSelection(FMQA).implausible, false, 'anthranilic acid is named by no reference entry: no marker');
  });

  check('a record that holds no structure has no drawn substrate and says only what was called', () => {
    const view = mod.domainSelection(PARTIAL);
    assert.strictEqual(view.assembled, false);
    assert.strictEqual(view.drawn, null);
    assert.strictEqual(view.differs, false);
    assert.strictEqual(view.note, null);
    assert.strictEqual(mod.selectionSummary(view.called, view.drawn, view.assembled), 'Called Gly (Stachelhaus-NN, 0.4 match rank)');
  });

  check('a report written before T453, and an AT domain, have no view', () => {
    assert.strictEqual(mod.domainSelection(OLD), null);
    assert.strictEqual(mod.domainSelection(null), null);
    assert.strictEqual(mod.domainSelection({ ...OLD, selection_basis: { called_rule: 'x' } }), null, 'a basis without both rules is not what the step writes');
    assert.strictEqual(mod.domainSelection({ ...OLD, selection_basis: 'predictor_order' }), null);
    assert.deepStrictEqual(mod.tableSelection([OLD, { ...OLD, domain_type: 'AT' }]), { selected: false, drawnColumn: false });
  });

  check('the table says Called, and shows its Drawn column only while a structure was assembled', () => {
    assert.deepStrictEqual(mod.tableSelection([PARTIAL]), { selected: true, drawnColumn: false });
    assert.deepStrictEqual(mod.tableSelection([PARTIAL, FMQA]), { selected: true, drawnColumn: true });
    assert.deepStrictEqual(mod.tableSelection([OLD, FMQA]), { selected: true, drawnColumn: true });
  });

  check('every score is worded by its type, and no two types share a word', () => {
    assert.deepStrictEqual(
      ['none', 'match_rank', 'vote_fraction', 'interaction_probability'].map((t) => mod.scoreWords(0.5, t).text),
      ['no score', '0.5 match rank', '0.5 vote fraction', '0.5 interaction probability'],
    );
    assert.strictEqual(mod.scoreWords(1, 'none').number, null, 'antiSMASH\'s 1.0 is no number');
    assert.deepStrictEqual(mod.scoreWords(0.9151234, 'vote_fraction').number, '0.915');
    assert.strictEqual(mod.scoreWords(0.5, 'a_new_type').text, '0.5 a new type');
    assert.strictEqual(mod.scoreWords(null, 'vote_fraction').text, 'no vote fraction');
    assert.deepStrictEqual(mod.scoreWords(1, null), { number: '1', type: null, text: '1', label: null, meaning: null, typed: false }, 'an older call stays untyped');
    assert.strictEqual(mod.scoreWords(0.5, 'vote_fraction').label, 'vote fraction');
    assert.strictEqual(mod.scoreWords(1, 'none').label, null);
    assert.strictEqual(mod.scoreWords(undefined, undefined).text, 'no confidence recorded');
    assert.strictEqual(mod.scoreTypeWords('vote_fraction'), `vote_fraction: ${mod.SCORE_TYPE_WORDS.vote_fraction}`);
    assert.strictEqual(mod.scoreTypeWords('other'), 'other');
  });

  check('the ribbon prints a score and a note only beside the substrate it was drawn with', () => {
    const view = mod.domainSelection(FMQA);
    assert.strictEqual(mod.ribbonScore(view, 'Ala').text, '0.6 match rank');
    assert.strictEqual(mod.ribbonScore(view, 'anthranilic acid'), null, 'the called substrate is not the printed monomer');
    assert.strictEqual(mod.ribbonScore(mod.domainSelection(BGC035_AAD), 'Ser').text, '0.6 match rank');
    assert.strictEqual(mod.ribbonScore(mod.domainSelection(DHPG), 'Pro').text, '0.7 match rank');
    assert.strictEqual(mod.selectionNoteFor(view, 'Ala').summary, view.note.summary);
    assert.strictEqual(mod.selectionNoteFor(view, 'Gly'), null);
    assert.strictEqual(mod.selectionNoteFor(null, 'Ala'), null);
    assert.strictEqual(mod.ribbonScore(null, 'Ala'), null);
    assert.strictEqual(mod.ribbonScore(mod.domainSelection(BGC035_AAD).called && { ...mod.domainSelection(BGC035_AAD), drawn: null, called: mod.domainSelection(BGC035_AAD).called }, 'Aad'), null, 'a constant gives no number');
  });

  check('the core table\'s lines are the summary and then the reason as recorded', () => {
    assert.deepStrictEqual(mod.selectionLines(mod.domainSelection(FMQA)), [
      'Called anthranilic acid (PARAS, 0.915 vote fraction); drawn Ala (Stachelhaus-NN, 0.6 match rank)',
      FMQA.selection_basis.reason,
    ]);
    assert.deepStrictEqual(mod.selectionLines(null), []);
  });

  check('a domain no call of which can be drawn says so, and a basis that gives no reason or floor gives none', () => {
    const wildcard = {
      substrate_called: { substrate: '4clBza', tool: 'antiSMASH_NRPSPredictor', score_type: 'none', rank: 1 },
      substrate_drawn: null,
      selection_basis: { called_rule: 'predictor_order', drawn_rule: 'no_drawable_call', order: ['antiSMASH_NRPSPredictor'], version: '1', reason: '', warnings: [], method: 'funsuite-heuristic:substrate-selection' },
    };
    const view = mod.domainSelection(wildcard);
    assert.strictEqual(view.differs, true);
    assert.strictEqual(view.floor, null, 'no floor is recorded: none is invented');
    assert.strictEqual(view.reason, null, 'no reason is recorded: none is invented');
    assert.strictEqual(view.note.reason, null);
    assert.strictEqual(view.note.summary, 'Called 4clBza (antiSMASH_NRPSPredictor); no call RAIChU can draw at this module');
    assert.strictEqual(mod.domainSelection({ ...wildcard, substrate_called: null, selection_basis: { ...wildcard.selection_basis, called_rule: 'no_call' } }).note, null);
  });

  check('a call or a substrate with no tool or no name is not a choice', () => {
    const noTool = { ...FMQA, substrate_called: { substrate: 'x', tool: '  ' } };
    assert.strictEqual(mod.domainSelection(noTool).called, null);
    const noName = { ...FMQA, substrate_drawn: { substrate: ' ', tool: 'PARAS' } };
    assert.strictEqual(mod.domainSelection(noName).drawn, null);
  });

  return wrong;
}

describe('substrateSelection.ts: the called and drawn substrate of an A domain, from the record alone (T453)', () => {
  it('passes its battery on the real module', () => {
    assert.deepStrictEqual(battery(sel), []);
  });

  it('is read from real records: the Af293 run holds each of the cases the battery names', () => {
    assert.ok(FMQA && BGC035_ALA && BGC035_AAD && DHPG && PARTIAL, 'the fixture holds the cases');
    assert.strictEqual(FMQA.substrate_called.score_type, 'vote_fraction');
    assert.strictEqual(FMQA.substrate_called.raichu_substrate, null, 'RAIChU cannot draw an acid at the second module (measured: AssertionError)');
    assert.strictEqual(FMQA.selection_basis.method, 'funsuite-heuristic:substrate-selection');
    assert.ok(records.every((r) => r.predictor_calls.every((c) => typeof c.score_type === 'string')), 'every call of a real record carries a score_type');
  });

  it('words the score types and the plausibility marker as the guide quotes them', () => {
    for (const words of [...Object.values(sel.SCORE_TYPE_WORDS), sel.IMPLAUSIBLE_WORDS]) assert.ok(guide.includes(words), `the guide must quote: ${words}`);
    const section = guide.slice(guide.indexOf('### 4.3c'));
    for (const type of ['none', 'match_rank', 'vote_fraction', 'interaction_probability']) assert.ok(section.includes(`\`${type}\``), `§4.3c names ${type}`);
  });

  it('knows the rule codes and the warning code the producer writes', () => {
    assert.match(models, /DRAWN_RULE_NOT_DRAWN = "not_drawn"/);
    assert.match(models, /DRAWN_RULE_NONE_DRAWABLE = "no_drawable_call"/);
    assert.match(models, /SELECTION_WARNING_DRAWN_DIFFERS = "drawn_differs_from_called"/);
    assert.strictEqual(sel.DRAWN_NOT_DRAWN, 'not_drawn');
    assert.strictEqual(sel.DRAWN_NONE_DRAWABLE, 'no_drawable_call');
  });
});

describe('The battery can fail: mutated copies of utils/substrateSelection.ts disagree with it (T453)', () => {
  const source = fs.readFileSync(path.join(here, '..', 'utils', 'substrateSelection.ts'), 'utf-8');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-substrateselection-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  // the module imports ./firstDrawableCall.ts (the rule's words)
  fs.copyFileSync(path.join(here, '..', 'utils', 'firstDrawableCall.ts'), path.join(dir, 'firstDrawableCall.ts'));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/substrateSelection.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const MUTANTS = [
    ['an older report gets a view', "if (basis === null) return null;", 'if (basis === null) return { called: null, drawn: null, assembled: false, differs: false, implausible: false, calledRule: "", drawnRule: "", floor: null, version: null, reason: null, note: null };'],
    ['a basis with one rule is a basis', 'if (calledRule === null || drawnRule === null) return null;', 'if (calledRule === null && drawnRule === null) return null;'],
    ['a constant is a number', "if (type === 'none') return { number: null, type, text: 'no score', label: null, meaning: SCORE_TYPE_WORDS.none, typed: true };", ''],
    ['a vote fraction is a percentage', 'text: number === null ? `no ${label}` : `${number} ${label}`,', 'text: number === null ? `no ${label}` : `${Math.round(Number(number) * 100)}%`,'],
    ['the type words are underscores', "const label = type.replace(/_/g, ' ');", 'const label = type;'],
    ['an untyped call is typed', "if (type === null) return { number, type: null, text: number ?? 'no confidence recorded', label: null, meaning: null, typed: false };", "if (type === null) return { number, type: 'none', text: 'no score', label: null, meaning: null, typed: true };"],
    ['a number keeps all its digits', 'String(Math.round(value * 1000) / 1000)', 'String(value)'],
    ['the drawn column is always there', 'drawnColumn: views.some((view) => view !== null && view.assembled)', 'drawnColumn: views.some((view) => view !== null)'],
    ['a record with no structure is assembled', "const assembled = basis.drawn_rule !== DRAWN_NOT_DRAWN;", 'const assembled = true;'],
    ['a different drawn substrate is not a difference', "warnings.includes(WARNING_DIFFERS) || basis.drawn_rule === DRAWN_NONE_DRAWABLE", 'false'],
    ['a record with no drawable call is no difference', "warnings.includes(WARNING_DIFFERS) || basis.drawn_rule === DRAWN_NONE_DRAWABLE", 'warnings.includes(WARNING_DIFFERS)'],
    ['the marker is read from the drawn call alone', 'const implausible = (called?.implausible ?? false) || (drawn?.implausible ?? false);', 'const implausible = drawn?.implausible ?? false;'],
    ['the marker is a veto word', "export const IMPLAUSIBLE_WORDS = 'not met in fungi in the reference table (a review marker, not a veto)';", "export const IMPLAUSIBLE_WORDS = 'implausible in fungi (rejected)';"],
    ['a marker that is not true is a marker', 'implausible: value.implausible_for_taxon === true,', 'implausible: value.implausible_for_taxon != null,'],
    ['the reason is reworded', 'const reason = nonEmptyString(basis.reason);', 'const reason = nonEmptyString(basis.reason)?.toLowerCase() ?? null;'],
    ['the reason is invented', 'const reason = nonEmptyString(basis.reason);', "const reason = nonEmptyString(basis.reason) ?? 'The top call could not be drawn.';"],
    ['the summary swaps the two calls', "const head = `Called ${name(called)}`;", "const head = `Called ${name(drawn ?? called)}`;"],
    ['the summary leaves the tool out', "`${choice.substrate} (${choice.tool}${choice.score.typed && choice.score.number !== null ? `, ${choice.score.text}` : ''})`", '`${choice.substrate}`'],
    ['a constant is printed in the summary', "choice.score.typed && choice.score.number !== null ? `, ${choice.score.text}` : ''", "choice.score.typed ? `, ${choice.score.text}` : ''"],
    ['the ribbon prints a score beside the called substrate', 'const choice = view.drawn ?? view.called;\n  if (choice === null || choice.substrate !== monomer', 'const choice = view.called;\n  if (choice === null || choice.substrate !== monomer'],
    ['the ribbon prints a score beside any monomer', 'choice.substrate !== monomer || choice.score.number === null', 'choice.score.number === null'],
    ['the ribbon note is printed beside any monomer', 'return printed === monomer ? view.note : null;', 'return view.note;'],
    ['the ribbon note ignores the drawn substrate', 'const printed = (view.drawn ?? view.called)?.substrate;', 'const printed = view.called?.substrate;'],
    ['a drawn column needs no assembled record', 'return { selected: views.some((view) => view !== null), drawnColumn', 'return { selected: views.length > 0, drawnColumn'],
    ['the core lines drop the reason', '...(view.reason !== null ? [view.reason] : [])', ''],
    ['a call with no tool is a choice', 'if (substrate === null || tool === null) return null;', 'if (substrate === null) return null;'],
    ['the floor is invented', 'floor: finiteNumber(basis.floor),', 'floor: finiteNumber(basis.floor) ?? 0.6,'],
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
