// T203: what the Chemical Structure tab of the BGC page says about each value of a prediction record (utils/chemicalStructureRecord), checked as a pure rule
// without a browser. The oracle is a table of records written down by hand, record by record ("what does the record hold, and so what may
// the cell say"), not a second copy of the functions; it is run over every shape of record the Chemical Structure step writes (a Bypassed one, a collinear
// Tier A one, the partial records of the structure route (T233: an NRPS-like one, a RiPP one with only candidates), a RiPP one of an
// older report with a structure) and the shapes an older or hand-written report has, and then, to prove the oracle
// can fail, over mutated copies of the module (each mutant must disagree with the table somewhere).
// T244 (the user's decision of 2026-10-19: reword by route): a record that carries a route which runs no structure engine is worded
// in the route's word ("Not run: Class only"), a record of an older report keeps the "bypassed" words it always had; the second table
// writes every sentence of `noEngineWords()` down by hand, route by route.
// T430 (decision 52: "do not show empty frontend components"): a cell exists only for a value the record holds (`null` otherwise: no tile with
// "Not recorded", "Not run: Class only" or "0 units" in it), the Synthesis Engine is read from the record whatever the route, and the words of
// a record that ran no structure engine shrink to the subtitle and the one sentence the tab's list of tools gives for all of them; a record
// whose route could not be computed says that, with the producer's own reason.
import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import { isBypassed } from '../utils/bypassReason.ts';
import * as record from '../utils/chemicalStructureRecord.ts';

const REASON = 'Class does not follow collinear assembly-line logic';
const base = { bgc_id: 'B', a_domains: [], predicted_monomer_sequence: [] };

// The records the Chemical Structure step writes (`chemical_structure.py`, `predict_bgc`), as they sit in a report.
const BYPASSED = { ...base, consensus_class: 'Terpene', tractability_tier: 'Bypassed', status: 'Bypassed - Non-tractable assembly line', metadata: { reason: REASON } };
const NRPS = {
  ...base,
  consensus_class: 'NRPS',
  tractability_tier: 'Tier A',
  status: 'Eligible - Processed',
  predicted_monomer_sequence: ['Pro'],
  predicted_structure_smiles: 'O=C[C@@H]1CCCN1',
  method: 'upstream:raichu@1.0.2',
  raichu_details: { source_mode: 'antismash_region', cyclisation_type: 'oxidative', raichu_version: '1.0.2' },
  metadata: { tools_executed: ['Stachelhaus-NN', 'RAIChU'], engine: 'ensemble', total_domains_detected: 1 },
};
// A RiPP record of a report written before T233: RAIChU assembled the hunter's linear peptide (the page still words it as recorded).
const RIPP = {
  ...base,
  consensus_class: 'RiPP',
  tractability_tier: 'Tier A',
  status: 'Eligible - RiPP Precursor Assembly',
  predicted_monomer_sequence: ['A', 'G', 'K'],
  predicted_structure_smiles: 'NCC(=O)N',
  method: 'upstream:raichu@1.0.2',
  raichu_details: { source_mode: 'fungal_ripp_hunter', is_cyclic: false, raichu_version: '1.0.2', core_peptide: 'AGK' },
  metadata: { engine: 'ripp_hunter_raichu', ripp_hunter_method: 'funsuite-heuristic:ripp-hunter' },
};
// The demo's BGC_002: the region file was not found, so the hunter did not run and RAIChU was never asked.
// T233 (decision D11): the RiPP record of the structure route: A_PARTIAL, Tier A by the alias, the hunter's candidates, no structure.
const RIPP_CANDIDATES = {
  ...base,
  consensus_class: 'RiPP',
  tractability_tier: 'Tier A',
  status: 'Eligible - RiPP Precursor Assembly',
  structure_route: 'A_PARTIAL',
  structure_source: 'none',
  raichu_details: { source_mode: 'fungal_ripp_hunter', core_peptide: 'AGK', full_precursor: 'MSDINAGK', ripp_hunter_method: 'funsuite-heuristic:ripp-hunter' },
  metadata: { engine: 'ripp_hunter', ripp_hunter_method: 'funsuite-heuristic:ripp-hunter', total_monomers_predicted: 0, raichu_smiles: null },
};
// T233 (decision D12): an NRPS-like core: A_PARTIAL, Tier A by the alias, the substrate of its A domain, no monomers, no SMILES, no RAIChU.
const NRPS_LIKE = {
  ...base,
  consensus_class: 'NRPS',
  tractability_tier: 'Tier A',
  status: 'Eligible - Processed',
  structure_route: 'A_PARTIAL',
  structure_source: 'none',
  a_domains: [{ domain_id: 'L1_A1', locus_tag: 'L1', domain_type: 'A', predicted_substrate: 'Pro', metadata: { low_confidence: true } }],
  raichu_details: {},
  metadata: { tools_executed: ['Stachelhaus-NN'], engine: 'ensemble', total_domains_detected: 1, total_monomers_predicted: 0, raichu_smiles: null },
};
// T233: the record of a locus whose route runs no engine: the alias is Bypassed, the reason is the route's own words.
const BYPASSED_ROUTED = {
  ...base,
  consensus_class: 'Terpene',
  tractability_tier: 'Bypassed',
  status: 'Bypassed - Non-tractable assembly line',
  structure_route: 'B_CLASS',
  structure_source: 'none',
  cores: [{ locus_tag: 'T1', domain_architecture: [{ source: 'antiSMASH', name: 'AMP-binding' }] }],
  analog_hit: [{ source: 'mibig_knownclusterblast', accession: 'BGC0000001.1' }],
  metadata: { reason: 'antiSMASH terpene -> TERPENE_SYNTHASE: B_CLASS' },
};
const RIPP_NOT_RUN = {
  ...base,
  consensus_class: 'RiPP',
  tractability_tier: 'Tier A',
  status: 'Eligible - RiPP Precursor Assembly',
  raichu_details: {},
  metadata: { engine: 'ensemble', ripp_hunter_method: 'not_computed' },
};
const OLD_REPORT = { ...base, consensus_class: 'NRPS', tractability_tier: 'Tier A', status: 'Eligible - Processed' };
// T244: the records of the four routes that run no structure engine, as the Chemical Structure step writes them (the alias Bypassed, the route, its reason).
const routedNoEngine = (structure_route, extra = {}) => ({ ...BYPASSED_ROUTED, structure_route, ...extra });
// Rickiella_edulis BGC_007: a fused PKS-NRPS (Homology analog) keeps the A-domain call of its NRPS module and names the predictors (T237).
const FUSED_MODULE = routedNoEngine('B_HOMOLOGY', {
  consensus_class: 'Hybrid PKS-NRPS',
  a_domains: [{ domain_id: 'RICKED_000925_A1', locus_tag: 'RICKED_000925', domain_type: 'A', predicted_substrate: 'Pro', metadata: { low_confidence: true } }],
  metadata: { reason: 'FunBGCeX PKS-NRPS -> PKS_NRPS_FUSED: B_HOMOLOGY', tools_executed: ['Stachelhaus-NN'], engine: 'ensemble', total_domains_detected: 1 },
});
const routedCells = (word) => [`No structure: the ${word} route runs no structure engine.`, null, null, null];
const cell = (text, detail = null) => ({ text, detail });
const merged = (over) => ({ ...NRPS, ...over });

// record, subtitle, monomers, cyclization, engine: what each may say. A cell that holds a value is `recorded`; the others say why not.
const TABLE = [
  ['a Bypassed record', BYPASSED, 'No structure: the Chemical Structure step bypassed this cluster.', null, null, null],
  // T233: a routed Bypassed record holds the evidence harvest, an analog hit and a hint, so the words never say "no engine ran";
  // T244: they say the route's word and that the route runs no structure engine
  ['a Class only record of the structure route', BYPASSED_ROUTED, ...routedCells('Class only')],
  ['a Homology analog record', routedNoEngine('B_HOMOLOGY'), ...routedCells('Homology analog')],
  ['a Needs review record', routedNoEngine('REVIEW'), ...routedCells('Needs review')],
  ['a Skipped record', routedNoEngine('SKIP', { cores: [] }), ...routedCells('Skipped')],
  // the predictors ran on the fused module's A domain, the structure engine did not: the engine cell says the route, not the predictors
  ['a Homology analog record with the A-domain call of a fused PKS-NRPS module', FUSED_MODULE, 'No structure: the Homology analog route runs no structure engine.', null, null, cell('Stachelhaus-NN', 'engine: ensemble')],
  // the route decides, not a stale alias (T231)
  ['a Class only record whose alias reads Tier A', routedNoEngine('B_CLASS', { tractability_tier: 'Tier A' }), ...routedCells('Class only')],
  ['a Partial record whose alias reads Bypassed', { ...NRPS_LIKE, tractability_tier: 'Bypassed' }, 'No structure was recorded for this cluster.', null, null, cell('Stachelhaus-NN', 'engine: ensemble')],
  // a route value that is not one of the six is no route: the record keeps the words of its alias, as an older report does
  ['a record with an unknown route value', routedNoEngine('A_FOO'), 'No structure: the Chemical Structure step bypassed this cluster.', null, null, null],
  // an A_PARTIAL record is Tier A by the alias: no structure, no monomers, and no RAIChU: it claims neither an engine nor an assembly
  ['an NRPS-like record of the structure route (A_PARTIAL)', NRPS_LIKE, 'No structure was recorded for this cluster.', null, null, cell('Stachelhaus-NN', 'engine: ensemble')],
  ['a RiPP record of the structure route (candidates only)', RIPP_CANDIDATES, 'No structure was recorded for this cluster.', null, null, cell('ripp_hunter')],
  ['a collinear Tier A record', NRPS, 'Structure assembled by RAIChU 1.0.2.', cell('1 unit'), cell('oxidative'), cell('Stachelhaus-NN + RAIChU', 'engine: ensemble')],
  ['a RiPP record of an older report, with a structure', RIPP, 'Structure assembled by RAIChU 1.0.2.', cell('3 units'), cell('Linear', 'RiPP core peptide: no macrocyclisation is applied'), cell('ripp_hunter_raichu')],
  ['a RiPP record whose hunter did not run', RIPP_NOT_RUN, 'No structure was recorded for this cluster.', null, null, cell('ensemble', 'the RiPP hunter did not run')],
  ['a Tier A record of an older report', OLD_REPORT, 'No structure was recorded for this cluster.', null, null, null],
  ['a Tier A record with no monomer list', { ...OLD_REPORT, predicted_monomer_sequence: undefined }, 'No structure was recorded for this cluster.', null, null, null],
  ['a structure with no producer named', merged({ method: null }), 'Structure as the Chemical Structure step recorded it; the report names no producer for it.', cell('1 unit'), cell('oxidative'), cell('Stachelhaus-NN + RAIChU', 'engine: ensemble')],
  ['a structure whose method is not_computed', merged({ method: 'not_computed' }), 'Structure as the Chemical Structure step recorded it; the report names no producer for it.', cell('1 unit'), cell('oxidative'), cell('Stachelhaus-NN + RAIChU', 'engine: ensemble')],
  ['a structure of another upstream tool', merged({ method: 'upstream:other@2.1' }), 'Structure assembled by other 2.1.', cell('1 unit'), cell('oxidative'), cell('Stachelhaus-NN + RAIChU', 'engine: ensemble')],
  ['a structure of a FunSuite heuristic', merged({ method: 'funsuite-heuristic:x' }), 'Structure assembled by funsuite-heuristic:x.', cell('1 unit'), cell('oxidative'), cell('Stachelhaus-NN + RAIChU', 'engine: ensemble')],
  ['a blank SMILES', merged({ predicted_structure_smiles: '   ' }), 'No structure was recorded for this cluster.', cell('1 unit'), cell('oxidative'), cell('Stachelhaus-NN + RAIChU', 'engine: ensemble')],
  ['tools but no engine', merged({ metadata: { tools_executed: ['Stachelhaus-NN'] } }), 'Structure assembled by RAIChU 1.0.2.', cell('1 unit'), cell('oxidative'), cell('Stachelhaus-NN')],
  ['an engine but no tools', merged({ metadata: { engine: 'maspr' } }), 'Structure assembled by RAIChU 1.0.2.', cell('1 unit'), cell('oxidative'), cell('maspr')],
  ['tools with entries that are no names', merged({ metadata: { tools_executed: ['RAIChU', '', '  ', 7, null], engine: 'raichu' } }), 'Structure assembled by RAIChU 1.0.2.', cell('1 unit'), cell('oxidative'), cell('RAIChU', 'engine: raichu')],
  ['an empty tool list and an engine', merged({ metadata: { tools_executed: [], engine: 'antismash' } }), 'Structure assembled by RAIChU 1.0.2.', cell('1 unit'), cell('oxidative'), cell('antismash')],
  ['a tool list that is a string', merged({ metadata: { tools_executed: 'RAIChU' } }), 'Structure assembled by RAIChU 1.0.2.', cell('1 unit'), cell('oxidative'), null],
  ['a blank engine', merged({ metadata: { engine: '  ' } }), 'Structure assembled by RAIChU 1.0.2.', cell('1 unit'), cell('oxidative'), null],
  ['two monomers and no cyclisation type', merged({ predicted_monomer_sequence: ['A', 'B'], raichu_details: {} }), 'Structure assembled by RAIChU 1.0.2.', cell('2 units'), null, cell('Stachelhaus-NN + RAIChU', 'engine: ensemble')],
  ['cyclic candidates but no type', merged({ predicted_structure_cyclic_smiles: ['C1CC1'], raichu_details: {} }), 'Structure assembled by RAIChU 1.0.2.', cell('1 unit'), null, cell('Stachelhaus-NN + RAIChU', 'engine: ensemble')],
  ['a cyclisation type that is no text', merged({ raichu_details: { cyclisation_type: 7 } }), 'Structure assembled by RAIChU 1.0.2.', cell('1 unit'), null, cell('Stachelhaus-NN + RAIChU', 'engine: ensemble')],
  ['a null cyclisation type', merged({ raichu_details: { cyclisation_type: null } }), 'Structure assembled by RAIChU 1.0.2.', cell('1 unit'), null, cell('Stachelhaus-NN + RAIChU', 'engine: ensemble')],
  ['a RiPP record with no structure', { ...RIPP, predicted_structure_smiles: null, method: null }, 'No structure was recorded for this cluster.', cell('3 units'), null, cell('ripp_hunter_raichu')],
  ['a RiPP record that does not say is_cyclic', { ...RIPP, raichu_details: { source_mode: 'fungal_ripp_hunter' } }, 'Structure assembled by RAIChU 1.0.2.', cell('3 units'), null, cell('ripp_hunter_raichu')],
  ['a RiPP record that says is_cyclic', { ...RIPP, raichu_details: { source_mode: 'fungal_ripp_hunter', is_cyclic: true } }, 'Structure assembled by RAIChU 1.0.2.', cell('3 units'), null, cell('ripp_hunter_raichu')],
  ['is_cyclic of another branch', merged({ raichu_details: { source_mode: 'antismash_region', is_cyclic: false } }), 'Structure assembled by RAIChU 1.0.2.', cell('1 unit'), null, cell('Stachelhaus-NN + RAIChU', 'engine: ensemble')],
  // A Bypassed record says the cause whatever else it carries: nothing ran, so nothing it holds is a result.
  ['a Bypassed record that carries an engine and a type', { ...BYPASSED, metadata: { reason: REASON, engine: 'ensemble', tools_executed: ['RAIChU'] }, raichu_details: { cyclisation_type: 'oxidative' }, predicted_monomer_sequence: ['Pro'] }, 'No structure: the Chemical Structure step bypassed this cluster.', cell('1 unit'), cell('oxidative'), cell('RAIChU', 'engine: ensemble')],
  ['a Bypassed record without metadata', { ...BYPASSED, metadata: undefined }, 'No structure: the Chemical Structure step bypassed this cluster.', null, null, null],
];

// T244, T430: every sentence of `noEngineWords()`, route by route, written down by hand (none is built from a template here).
const ENGINE = (word) => `The ${word} route runs no structure engine.`;
const SUBTITLE = (word) => `No structure: the ${word} route runs no structure engine.`;
const words = (word) => ({ route: word, subtitle: SUBTITLE(word), engines: ENGINE(word) });
const CLASS_ONLY_WORDS = words('Class only');
const HOMOLOGY_WORDS = words('Homology analog');
const REVIEW_WORDS = words('Needs review');
const SKIP_WORDS = words('Skipped');
// What the tab said before T244, for a record of an older report: unchanged, word for word.
const OLD_WORDS = {
  route: null,
  subtitle: 'No structure: the Chemical Structure step bypassed this cluster.',
  engines: 'The Chemical Structure step bypassed this cluster.',
};
// T430: a record whose route could not be computed (no route and a `routing` warning): not an older report, and the producer's own reason
const FAILED_REASON = 'The structure route could not be computed, so no engine ran for this cluster';
const ROUTE_FAILED = {
  ...BYPASSED_ROUTED,
  structure_route: null,
  metadata: {
    reason: FAILED_REASON,
    chemical_structure_warnings: [{ stage: 'routing', bgc_id: 'B', message: 'the structure route of B was not computed (RuntimeError: boom); no engine ran for it' }],
  },
};
const ROUTE_FAILED_WORDS = { route: 'Routing failed', subtitle: `No structure: ${FAILED_REASON}.`, engines: `${FAILED_REASON}.` };
const WORDS_TABLE = [
  ['a Class only record', BYPASSED_ROUTED, CLASS_ONLY_WORDS],
  ['a Class only record whose alias reads Tier A', routedNoEngine('B_CLASS', { tractability_tier: 'Tier A' }), CLASS_ONLY_WORDS],
  ['a Homology analog record', routedNoEngine('B_HOMOLOGY'), HOMOLOGY_WORDS],
  ['a Homology analog record with a fused module\'s A-domain call', FUSED_MODULE, HOMOLOGY_WORDS],
  ['a Needs review record', routedNoEngine('REVIEW'), REVIEW_WORDS],
  ['a Skipped record', routedNoEngine('SKIP'), SKIP_WORDS],
  ['a record whose route could not be computed', ROUTE_FAILED, ROUTE_FAILED_WORDS],
  ['a record whose route could not be computed, with another reason of its own', { ...ROUTE_FAILED, metadata: { ...ROUTE_FAILED.metadata, reason: 'The structure route could not be computed: boom.' } }, { route: 'Routing failed', subtitle: 'No structure: The structure route could not be computed: boom.', engines: 'The structure route could not be computed: boom.' }],
  ['a record whose route could not be computed and whose reason is blank', { ...ROUTE_FAILED, metadata: { ...ROUTE_FAILED.metadata, reason: '  ' } }, ROUTE_FAILED_WORDS],
  ['a Bypassed record of an older report', BYPASSED, OLD_WORDS],
  ['a Bypassed record without metadata', { ...BYPASSED, metadata: undefined }, OLD_WORDS],
  ['a Bypassed record with a reason and no routing warning (an older report is not a failed routing)', { ...ROUTE_FAILED, metadata: { reason: FAILED_REASON } }, OLD_WORDS],
  ['a record with an unknown route value', routedNoEngine('A_FOO'), OLD_WORDS],
  ['a record with a lower-case route value', routedNoEngine('b_class'), OLD_WORDS],
  ['an Assembled record', { ...NRPS, structure_route: 'A_ASSEMBLE' }, null],
  ['an Assembled record whose alias reads Bypassed', { ...NRPS, structure_route: 'A_ASSEMBLE', tractability_tier: 'Bypassed' }, null],
  ['an NRPS-like Partial record', NRPS_LIKE, null],
  ['a RiPP Partial record', RIPP_CANDIDATES, null],
  ['a Tier A record of an older report', OLD_REPORT, null],
  ['a record whose alias is neither old word', { ...OLD_REPORT, tractability_tier: 'bypassed' }, null],
  ['no record', null, null],
  ['an undefined record', undefined, null],
];

function wordDisagreements(fns) {
  const found = [];
  for (const [name, prediction, expected] of WORDS_TABLE) {
    try {
      assert.deepStrictEqual(fns.noEngineWords(prediction), expected, name);
    } catch {
      found.push(`words: ${name}`);
    }
  }
  return found;
}

// T430: the RiPP card is drawn for a candidate or a FunBGCeX call, and for nothing else
const RIPP_ROUTED = (details = {}, extra = {}) => ({ ...RIPP_CANDIDATES, raichu_details: details, ...extra });
// the call the producer wrote for the demo's BGC_002 (see funbgcexRippCall.test.mjs), trimmed
const FUNBGCEX_CALL = { funbgcex_bgc: 'BGC2', precursors: [{ locus_tag: 'AFUA_6G00690', length: 213, repeated_sequence: 'DEEPSPTTTCTETETPTPANYGDYGDYGNYGQYGDYGHYKR', repeat_count: 3, not_recorded: {} }], usty_homologues: [], not_recorded: {} };
const RIPP_TABLE = [
  ['a hunter candidate', RIPP_CANDIDATES, true],
  ['a core peptide alone', RIPP_ROUTED({ source_mode: 'fungal_ripp_hunter', core_peptide: 'AGK' }), true],
  ['a precursor alone', RIPP_ROUTED({ source_mode: 'fungal_ripp_hunter', full_precursor: 'MSDINAGK' }), true],
  ['a blank candidate', RIPP_ROUTED({ source_mode: 'fungal_ripp_hunter', core_peptide: '  ', full_precursor: '' }), false],
  ['a hunter that did not run', RIPP_NOT_RUN, false],
  ['a hunter that did not run (routed)', RIPP_ROUTED({}, { metadata: { engine: 'ensemble', ripp_hunter_method: 'not_computed' } }), false],
  ['a hunter that could not read its GenBank', RIPP_ROUTED({ source_mode: 'none', error: 'cannot read' }), false],
  ['a hunter that ran and found nothing', RIPP_ROUTED({ source_mode: 'fungal_ripp_hunter' }, { metadata: { ripp_hunter_method: 'funsuite-heuristic:ripp-hunter' } }), false],
  ['a FunBGCeX call and no candidate', RIPP_ROUTED({}, { metadata: { engine: 'ensemble', ripp_hunter_method: 'not_computed' }, funbgcex_ripp_calls: [FUNBGCEX_CALL] }), true],
  ['no FunBGCeX call (an empty list) and no candidate', RIPP_ROUTED({}, { metadata: { engine: 'ensemble', ripp_hunter_method: 'not_computed' }, funbgcex_ripp_calls: [] }), false],
  ['an NRPS-like record', NRPS_LIKE, false],
  ['a collinear record', NRPS, false],
  ['a collinear record that carries a core peptide', { ...NRPS, structure_route: 'A_ASSEMBLE', raichu_details: { core_peptide: 'AGK', full_precursor: 'MSDINAGK' } }, false],
  ['no record', null, false],
];

function rippDisagreements(fns) {
  const found = [];
  for (const [name, prediction, shown] of RIPP_TABLE) {
    try {
      assert.strictEqual(fns.rippCardShown(prediction), shown, name);
    } catch {
      found.push(`ripp card: ${name}`);
    }
  }
  return found;
}

function disagreements(fns) {
  const found = [...wordDisagreements(fns), ...rippDisagreements(fns)];
  for (const [name, prediction, subtitle, monomers, cyclization, engine] of TABLE) {
    try {
      const got = {
        subtitle: fns.structureSubtitle(prediction),
        monomers: fns.monomersCell(prediction),
        cyclization: fns.cyclizationCell(prediction),
        engine: fns.synthesisEngineCell(prediction),
      };
      assert.deepStrictEqual(got, { subtitle, monomers, cyclization, engine }, name);
    } catch {   // a function that throws on a record disagrees with the table too
      found.push(name);
    }
  }
  return found;
}

describe('The Chemical Structure tab words each value from the prediction record, never from a constant (T203, T430)', () => {
  it('says, record by record, only what the record holds', () => {
    assert.deepStrictEqual(disagreements(record), []);
  });

  it('says the route of a record no structure engine ran for, and keeps an older report\'s words (T244)', () => {
    assert.deepStrictEqual(wordDisagreements(record), []);
    // the older report's words are the module's constants of T203, one object
    assert.deepStrictEqual({ ...record.BYPASSED_WORDS }, OLD_WORDS);
    // a routed record never says "bypassed", "Tractability Gate" or claims that no engine ran at all (the predictors may have run)
    for (const [, prediction, expected] of WORDS_TABLE) {
      if (!expected || expected.route === null) continue;
      for (const text of Object.values(record.noEngineWords(prediction)).filter((t) => typeof t === 'string')) {
        assert.doesNotMatch(text, /bypass|Tractability Gate|did not search|did not look|predictors ran/i, text);
      }
    }
    for (const [name, prediction, expected] of WORDS_TABLE) {
      if (!expected) continue;
      assert.strictEqual(record.structureSubtitle(prediction), expected.subtitle, name); // the same words drive the subtitle (one source)
    }
  });

  it('gives a value a cell and a record without one none: no tile says "Not recorded", "Not run" or "0 units" (decision 52)', () => {
    for (const prediction of [OLD_REPORT, { ...OLD_REPORT, metadata: {}, raichu_details: {} }, RIPP_NOT_RUN, BYPASSED_ROUTED, NRPS_LIKE, ROUTE_FAILED]) {
      assert.strictEqual(record.cyclizationCell(prediction), null);
      assert.strictEqual(record.monomersCell(prediction), null, 'an empty list is not a finding');
    }
    assert.strictEqual(record.synthesisEngineCell(OLD_REPORT), null);
    assert.strictEqual(record.synthesisEngineCell({ ...OLD_REPORT, metadata: {} }), null);
    assert.strictEqual(record.monomersCell({ ...OLD_REPORT, predicted_monomer_sequence: undefined }), null);
    // the Synthesis Engine is the record's own, whatever the route: a Homology analog record that kept a fused module's calls names its predictors
    assert.deepStrictEqual(record.synthesisEngineCell(FUSED_MODULE), cell('Stachelhaus-NN', 'engine: ensemble'));
    assert.doesNotMatch(record.structureSubtitle(OLD_REPORT), /RAIChU|ensemble|[Ss]tereochemically/, 'a producer nobody recorded');
  });

  it('names the producer of the structure only as the record names it', () => {
    assert.strictEqual(record.structureSubtitle(NRPS), 'Structure assembled by RAIChU 1.0.2.');
    assert.strictEqual(record.structureSubtitle(merged({ method: 'upstream:raichu@9.9.9' })), 'Structure assembled by RAIChU 9.9.9.');
    assert.doesNotMatch(record.structureSubtitle(BYPASSED), /RAIChU/, 'RAIChU never ran for a Bypassed cluster');
    assert.doesNotMatch(record.structureSubtitle(merged({ method: null })), /RAIChU/);
  });

  it('says why a diagram is missing as the record does, else that it gives no reason', () => {
    assert.strictEqual(record.diagramMissingReason(NRPS), 'The record gives no reason.');
    assert.strictEqual(record.diagramMissingReason({ ...NRPS, raichu_details: { svg_error: 'RAIChU could not draw it: boom' } }), 'RAIChU could not draw it: boom');
    assert.strictEqual(record.diagramMissingReason({ ...NRPS, raichu_details: { svg_error: '   ' } }), 'The record gives no reason.');
  });

  it('keeps a Bypassed cluster apart from a Tier A cluster whose lists are empty', () => {
    // The one definition: the tier, not an empty list, not the status text, not the class.
    assert.strictEqual(isBypassed(BYPASSED), true);
    for (const prediction of [null, undefined, OLD_REPORT, RIPP_NOT_RUN, { ...OLD_REPORT, a_domains: [], predicted_monomer_sequence: [] }, { ...BYPASSED, tractability_tier: 'bypassed' }, { ...BYPASSED, tractability_tier: '' }, { ...NRPS, status: 'Bypassed - Non-tractable assembly line' }, { ...NRPS, consensus_class: 'Terpene' }]) {
      assert.strictEqual(isBypassed(prediction), false, JSON.stringify(prediction)?.slice(0, 80));
    }
    // T233: a routed record's cores carry a domain architecture and its route an analog hit, and a mixed locus read its A-domain calls (gate G5)
    // without keeping them: "no engine ran", "did not search" and "before the predictors ran" are no longer true
    for (const text of [record.BYPASSED_SUBTITLE, record.BYPASSED_ENGINES, record.structureSubtitle(BYPASSED_ROUTED)]) {
      assert.doesNotMatch(text, /no engine ran|did not search|did not look|before any prediction|predictors ran|Tractability Gate/, text);
    }
    assert.strictEqual(record.BYPASSED_SUBTITLE, OLD_WORDS.subtitle);
    assert.strictEqual(record.BYPASSED_ENGINES, OLD_WORDS.engines);
  });

  it('draws the RiPP card for a candidate or a FunBGCeX call and for nothing else', () => {
    assert.deepStrictEqual(rippDisagreements(record), []);
  });

  it('rests the routing-failed words on the producer\'s own reason', () => {
    const producer = fs.readFileSync(path.join(path.dirname(fileURLToPath(import.meta.url)), '..', '..', '..', 'src', 'funsuite_bgc_np', 'chemical_structure.py'), 'utf-8');
    assert.ok(producer.includes(`REASON_ROUTE_FAILED = "${record.ROUTING_FAILED_REASON}"`), 'the page\'s fallback sentence is the producer\'s REASON_ROUTE_FAILED');
    assert.match(producer, /"routing",\s*\n\s*f"the structure route of \{bgc\.consolidated_id\} was not computed/, 'the producer writes the `routing` warning the page tells a failed routing by');
  });

  it('is pure: types, the one definition of "bypassed", the route\'s word and the two pure readers are the only imports', () => {
    const source = fs.readFileSync(path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'utils', 'chemicalStructureRecord.ts'), 'utf-8');
    const imports = source.split('\n').filter((line) => /^import\b/.test(line));
    assert.deepStrictEqual(imports, [
      "import type { TierAStructurePrediction } from '../types/bgc';",
      "import { isBypassed } from './bypassReason.ts';",
      "import { funbgcexRippCalls } from './funbgcexRippCall.ts';",
      "import { ROUTING_FAILED_WORD, isRippRecord, noEngineRoute, routingFailed } from './structureRoute.ts';",
    ]);
    assert.doesNotMatch(source, /structure_route|\bB_(?:CLASS|HOMOLOGY)\b|'REVIEW'|'SKIP'/, 'the route is read in one place, utils/structureRoute.ts');
    assert.doesNotMatch(source, /tractability_tier/, 'the tier is read in one place, utils/structureRoute.ts');
  });
});

describe('The oracle can fail: mutated copies of utils/chemicalStructureRecord.ts disagree with it (T203, T430)', () => {
  const utils = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'utils');
  const source = fs.readFileSync(path.join(utils, 'chemicalStructureRecord.ts'), 'utf-8');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-step2record-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  // The module imports ./bypassReason.ts (which imports ./structureRoute.ts), the two pure readers and the type-only types: put the real helpers beside each mutant.
  fs.copyFileSync(path.join(utils, 'bypassReason.ts'), path.join(dir, 'bypassReason.ts'));
  fs.copyFileSync(path.join(utils, 'structureRoute.ts'), path.join(dir, 'structureRoute.ts'));
  fs.copyFileSync(path.join(utils, 'chemicalStructureProblems.ts'), path.join(dir, 'chemicalStructureProblems.ts'));
  fs.copyFileSync(path.join(utils, 'funbgcexRippCall.ts'), path.join(dir, 'funbgcexRippCall.ts'));
  // T453: structureRoute.ts reads the substrate selection of each A domain through ./substrateSelection.ts (which reads ./firstDrawableCall.ts's ruleWords)
  fs.copyFileSync(path.join(utils, 'substrateSelection.ts'), path.join(dir, 'substrateSelection.ts'));
  fs.copyFileSync(path.join(utils, 'firstDrawableCall.ts'), path.join(dir, 'firstDrawableCall.ts'));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/chemicalStructureRecord.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };

  const MUTANTS = [
    ['the subtitle claims RAIChU for a Bypassed cluster', "if (noEngine) return noEngine.subtitle;", "if (noEngine) return 'Structure assembled by RAIChU.';"],
    ['the subtitle is the old constant', "'Structure as the Chemical Structure step recorded it; the report names no producer for it.'", "'Stereochemically resolved structure synthesized by RAIChU ensemble'"],
    ['the subtitle ignores a missing structure', "if (!nonEmptyString(prediction.predicted_structure_smiles)) return 'No structure was recorded for this cluster.';", ''],
    ['not_computed is a producer', "if (!label || label === 'not_computed') return null;", 'if (!label) return null;'],
    ['the version is dropped', '`${upstream[1].toLowerCase() === \'raichu\' ? \'RAIChU\' : upstream[1]} ${upstream[2]}`', "upstream[1].toLowerCase() === 'raichu' ? 'RAIChU' : upstream[1]"],
    ['an empty list is "0 units"', "if (!Array.isArray(monomers) || monomers.length === 0) return null;", 'if (!Array.isArray(monomers)) return null;'],
    ['a missing list is a cell', "if (!Array.isArray(monomers) || monomers.length === 0) return null;", "if (!Array.isArray(monomers)) return null;\n  if (monomers.length === 0) return value('0 units');\n  if (false) return null;"],
    ['one monomer is "1 units"', "monomers.length === 1 ? 'unit' : 'units'", "'units'"],
    ['no type means "Linear"', "  return null;\n}\n\n/**\n * \"Synthesis Engine\"", "  return value('Linear');\n}\n\n/**\n * \"Synthesis Engine\""],
    ['a RiPP is linear without a structure', "    details?.is_cyclic === false &&\n    nonEmptyString(prediction.predicted_structure_smiles)\n", "    details?.is_cyclic === false\n"],
    ['a RiPP is linear whatever it says', "    details?.is_cyclic === false &&\n", ''],
    ['any branch is linear', "nonEmptyString(details?.source_mode) === 'fungal_ripp_hunter' &&\n", ''],
    ['the engine is the old constant', "  return null;\n}\n\n/** The words of an older report's bypassed cluster's subtitle", "  return value('RAIChU + Stachelhaus-NN');\n}\n\n/** The words of an older report's bypassed cluster's subtitle"],
    ['a record with neither is "ensemble"', "  return null;\n}\n\n/** The words of an older report's bypassed cluster's subtitle", "  return value('ensemble');\n}\n\n/** The words of an older report's bypassed cluster's subtitle"],
    ['the route contradicts the engine', "const metadata = prediction.metadata;\n  const tools: unknown", "if (isBypassed(prediction)) return null;\n  const metadata = prediction.metadata;\n  const tools: unknown"],
    ['the tools are not read', "if (executed.length > 0) return value(executed.join(' + '), engine ? `engine: ${engine}` : null);", ''],
    ['the tools are joined with a comma', "executed.join(' + ')", "executed.join(', ')"],
    ['an entry that is no name is kept', ".filter((tool): tool is string => tool !== null)", ''],
    ['the engine caption is dropped', "engine ? `engine: ${engine}` : null", 'null'],
    ['the hunter is always said not to run', "hunterDidNotRun ? 'the RiPP hunter did not run' : null", "'the RiPP hunter did not run'"],
    ['the hunter is never said not to run', "hunterDidNotRun ? 'the RiPP hunter did not run' : null", 'null'],
    // T244: the words of a record no structure engine ran for
    ['a Partial record is worded as one no engine ran for', 'if (!prediction || !isBypassed(prediction)) return null;', 'if (!prediction) return null;'],
    ['an older report is worded by a route it does not carry', 'if (route === null) return BYPASSED_WORDS;', "if (route === null) return { ...BYPASSED_WORDS, route: 'Class only' };"],
    ['a routed record keeps the old words', 'const route = noEngineRoute(prediction);', 'const route = null;'],
    ['a routed record says "bypassed" in its subtitle', 'subtitle: `No structure: ${engine}.`,', 'subtitle: BYPASSED_WORDS.subtitle,'],
    ['a routed record says "bypassed" for its engines', 'engines: `${engine.charAt(0).toUpperCase()}${engine.slice(1)}.`,', 'engines: BYPASSED_WORDS.engines,'],
    ['the engines sentence is lower case', 'engines: `${engine.charAt(0).toUpperCase()}${engine.slice(1)}.`,', 'engines: `${engine}.`,'],
    ['the route sentence claims no engine at all ran', "`the ${word} route runs no structure engine`", "`no engine ran for the ${word} route`"],
    ['the route word is dropped', 'route: word,', 'route: null,'],
    // T430: a failed routing
    ['a failed routing is worded as an older report', 'if (routingFailed(prediction)) {', 'if (false) {'],
    ['a failed routing ignores the producer\'s reason', "(nonEmptyString(prediction.metadata?.reason) ?? ROUTING_FAILED_REASON)", "ROUTING_FAILED_REASON"],
    ['a failed routing without a reason says nothing', "(nonEmptyString(prediction.metadata?.reason) ?? ROUTING_FAILED_REASON)", "nonEmptyString(prediction.metadata?.reason)"],
    ['a failed routing has the route\'s word of a route', "return { route: ROUTING_FAILED_WORD,", "return { route: null,"],
    // T430: the RiPP card
    ['the RiPP card is drawn for any RiPP record', "  return nonEmptyString(details.full_precursor) !== null || nonEmptyString(details.core_peptide) !== null || funbgcexRippCalls(prediction).state === 'calls';", '  return true;'],
    ['the RiPP card needs a precursor, not a core peptide', "nonEmptyString(details.full_precursor) !== null || nonEmptyString(details.core_peptide) !== null", "nonEmptyString(details.full_precursor) !== null"],
    ['the RiPP card ignores FunBGCeX', " || funbgcexRippCalls(prediction).state === 'calls'", ''],
    ['the RiPP card is drawn for an empty FunBGCeX list', "funbgcexRippCalls(prediction).state === 'calls'", "funbgcexRippCalls(prediction).state !== 'not_recorded'"],
    ['the RiPP card is drawn for any record', "if (!prediction || !isRippRecord(prediction)) return false;", "if (!prediction) return false;"],
    ['a missing diagram has a reason of the page\'s own', "return recorded ?? 'The record gives no reason.';", "return recorded ?? 'RAIChU could not draw it.';"],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`fails when ${name}`, async () => {
      const mutant = await load(from, to);
      assert.ok(disagreements(mutant).length > 0 || diagramNotice(mutant, name), `the oracle did not notice: ${name}`);
    });
  }
  // the one mutant the table cannot see is the diagram's fallback sentence: it has its own check
  const diagramNotice = (mutant, name) => name.includes('diagram') && mutant.diagramMissingReason(NRPS) !== 'The record gives no reason.';
});
