import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import { BASIS_WORDS, CURATED_DRAWING_NOT_EMBEDDED, STRUCTURE_SOURCE_NOTES, curatedDrawingName, curatedDrawingTitle, structureOfRecordView } from '../utils/structureOfRecord.ts';

// T602: `utils/structureOfRecord.ts` is the one place the pages learn what the structure of a cluster IS (the join of Chemical Structure and BGC Annotate,
// board decision 68 D-C1 and D-C2). Hand-written records, the contract's list of bases, the one-reader rule and mutants of the module.

const here = path.dirname(fileURLToPath(import.meta.url));
const webDir = path.resolve(here, '..', '..');
const repoRoot = path.resolve(webDir, '..');
const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
const source = fs.readFileSync(path.join(webDir, 'src', 'utils', 'structureOfRecord.ts'), 'utf-8');

const CURATED = {
  basis: 'curated',
  reason: 'The best curated match is S1 (same_cluster): the structure of record is the curated compound set; the prediction is kept as a benchmark.',
  record_id: 'BGC0003307+FBGC00058',
  label: 'S1',
  claim: 'curated_compound_set',
  compound_names: ['gliotoxin'],
  compound_keys: ['gliotoxin'],
  structure_origins: ['curated:mibig:BGC0003307'],
  method: 'funsuite-heuristic:structure-of-record',
};
const STRUCTURE = {
  key: 'gliotoxin',
  name: 'gliotoxin',
  smiles: 'CN1C(=O)[C@]23CC4=CC=C[C@H](O)[C@@H]4N2C(=O)[C@@]1(CO)SS3',
  formula: 'C13H14N2O4S2',
  structure_source: 'mibig',
  structure_origin: 'curated:mibig:BGC0003307',
  record_id: 'BGC0003307+FBGC00058',
  label: 'S1',
  claim: 'curated_compound_set',
};
const record = (extra = {}) => ({ bgc_id: 'B', structure_of_record: CURATED, curated_structures: [STRUCTURE], superseded_by_curated: true, predicted_structure_smiles: 'CCN', ...extra });

describe('the structure of record (T602)', () => {
  it('says nothing for a record with no join: nothing is inferred', () => {
    assert.strictEqual(structureOfRecordView(null), null);
    assert.strictEqual(structureOfRecordView(undefined), null);
    assert.strictEqual(structureOfRecordView({ bgc_id: 'B', predicted_structure_smiles: 'CCN' }), null);
    assert.strictEqual(structureOfRecordView({ bgc_id: 'B', structure_of_record: null }), null);
  });

  it('words a curated basis with the join\'s own reason, the compounds and the origin of each structure', () => {
    const view = structureOfRecordView(record());
    assert.strictEqual(view.basis, 'curated');
    assert.strictEqual(view.basisWords, BASIS_WORDS.curated);
    assert.strictEqual(view.reason, CURATED.reason, 'the reason is the join\'s, unchanged');
    assert.strictEqual(view.superseded, true);
    assert.deepStrictEqual(view.compoundNames, ['gliotoxin']);
    assert.deepStrictEqual(view.structures, [{ key: 'gliotoxin', name: 'gliotoxin', smiles: STRUCTURE.smiles, formula: 'C13H14N2O4S2', mass: null, origin: 'curated:mibig:BGC0003307', structureSource: 'mibig', conflict: false, stereoDiscrepancy: false, sources: [], curatedClasses: [], bioactivities: [], evidence: [], drawing: { state: 'not_recorded' } }]);
    // T769: the page says no sentence about the benchmark: the view carries the flag, the switch says "superseded"
  });

  it('reads the drawing and the evidence methods of a curated structure as recorded (T618)', () => {
    const views = (extra) => structureOfRecordView(record({ curated_structures: [{ ...STRUCTURE, ...extra }] })).structures[0];
    assert.deepStrictEqual(views({ svg: 'chemical_structure/curated_structures/a.svg', svg_method: 'upstream:pikachu-chem@1.1.6', svg_content: '<svg><line/></svg>' }).drawing, { state: 'drawn', markup: '<svg><line/></svg>', method: 'upstream:pikachu-chem@1.1.6' });
    assert.deepStrictEqual(views({ svg: 'chemical_structure/curated_structures/a.svg' }).drawing, { state: 'not_embedded', file: 'chemical_structure/curated_structures/a.svg' });
    assert.deepStrictEqual(views({ svg: null, svg_error: 'the SMILES has a wildcard atom' }).drawing, { state: 'not_drawn', reason: 'the SMILES has a wildcard atom' });
    assert.deepStrictEqual(views({ svg_content: '   ' }).drawing, { state: 'not_recorded' }, 'a blank file is no drawing');
    assert.strictEqual(CURATED_DRAWING_NOT_EMBEDDED('a.svg'), 'No drawing: the server did not find a.svg in this results tree.');
    assert.deepStrictEqual(Object.keys(STRUCTURE_SOURCE_NOTES), ['mibig_retired', 'pubchem_name'], 'only a source a reader must be warned about has a note');
    assert.match(curatedDrawingName('gliotoxin', 'CCO'), /gliotoxin.*CCO/);
    assert.strictEqual(curatedDrawingTitle('upstream:pikachu-chem@1.1.6'), 'Drawn by PIKAChU (upstream:pikachu-chem@1.1.6)');
    assert.strictEqual(curatedDrawingTitle(null), 'Drawn by PIKAChU');
    const evidence = [{ method: 'NMR', details: '1H and 13C', references: ['doi:10.1/x'] }, { method: null, details: null }];
    assert.deepStrictEqual(views({ evidence }).evidence, [{ method: 'NMR', details: '1H and 13C', references: ['doi:10.1/x'] }, { method: null, details: null, references: [] }]);
    assert.deepStrictEqual(views({}).evidence, [], 'none recorded stays empty, never an invented method');
  });

  it('does not call a prediction superseded unless the record says so and the basis is curated', () => {
    assert.strictEqual(structureOfRecordView(record({ superseded_by_curated: false })).superseded, false);
    assert.strictEqual(structureOfRecordView(record({ superseded_by_curated: null })).superseded, false);
    const predicted = structureOfRecordView(record({ structure_of_record: { basis: 'predicted', reason: 'no curated match', method: CURATED.method }, curated_structures: [], superseded_by_curated: true }));
    assert.strictEqual(predicted.superseded, false, 'a predicted basis supersedes nothing, whatever the flag');
    assert.deepStrictEqual(predicted.structures, []);
    assert.strictEqual(structureOfRecordView(record({ structure_of_record: { ...CURATED, basis: 'curated_analogue' } })).basisWords, BASIS_WORDS.curated_analogue);
  });

  it('drops a basis the contract does not list and a record with no reason', () => {
    assert.strictEqual(structureOfRecordView(record({ structure_of_record: { ...CURATED, basis: 'invented' } })), null);
    assert.strictEqual(structureOfRecordView(record({ structure_of_record: { ...CURATED, reason: '' } })), null);
  });

  it('lists the curated substrates and the architecture sentence as recorded, and flags a structure another source contradicts', () => {
    const view = structureOfRecordView(
      record({
        curated_structures: [{ ...STRUCTURE, structure_conflict: true }],
        curated_substrate_calls: [
          {
            domain_id: 'd1', locus_tag: 'G1', module: '2', substrate: 'tryptophan', entry: 'BGC9000001', tool: 'curated:mibig', score_type: 'curated', rank: 1,
            substrates: [{ name: 'tryptophan' }, { name: 'alanine' }], method: 'funsuite-heuristic:curated-module-substrates',
          },
        ],
        curated_architecture: { entry: 'BGC9000001', matched: true, reason: 'The 1 curated A domain(s) are the predicted A domains in number and gene order.', curated_a_domains: 1, predicted_a_domains: 1, method: 'funsuite-heuristic:curated-module-architecture' },
      }),
    );
    assert.strictEqual(view.structures[0].conflict, true);
    assert.deepStrictEqual(view.substrates, [{ domainId: 'd1', locusTag: 'G1', module: '2', substrate: 'tryptophan', alternatives: ['alanine'], entry: 'BGC9000001' }]);
    assert.deepStrictEqual(view.architecture, { matched: true, reason: 'The 1 curated A domain(s) are the predicted A domains in number and gene order.' });
  });

  it('has the bases of the model, one for one', () => {
    const bases = /STRUCTURE_OF_RECORD_BASES = \(([^)]*)\)/.exec(models)[1].split(',').map((x) => x.trim().replace(/"/g, '')).filter(Boolean);
    assert.deepStrictEqual(Object.keys(BASIS_WORDS).sort(), [...bases].sort());
  });

  // mutants of the module: each rule is changed in a copy and the battery above must notice it
  it('notices a mutant of each rule', async () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'sor-mutants-'));
    try {
      const mutants = [
        ['a basis that is not listed is drawn', "!BASES.includes(record.basis) || ", ''],
        ['a record with no reason is drawn', ' || !record.reason', ''],
        ['superseded is inferred from the basis alone', "curated && prediction.superseded_by_curated === true", 'curated'],
        ['a predicted basis lists curated structures', "structures: curated ? (prediction.curated_structures ?? []).map(structureView) : []", 'structures: (prediction.curated_structures ?? []).map(structureView)'],
        ['the origin is not carried', 'origin: structure.structure_origin', "origin: ''"],
        ['the conflict is dropped', 'conflict: structure.structure_conflict === true', 'conflict: false'],
        ['an embedded drawing is ignored', "if (typeof structure.svg_content === 'string' && structure.svg_content.trim())", 'if (false)'],
        ['a recorded reason is dropped', 'if (structure.svg_error) return', 'if (false) return'],
        ['the evidence is not carried', 'evidence: (structure.evidence ?? []).map', 'evidence: [].map'],
      ];
      for (const [label, from, to] of mutants) {
        assert.ok(source.includes(from), `the mutant "${label}" must match the module`);
        const file = path.join(dir, `m${mutants.indexOf(mutants.find((m) => m[0] === label))}.ts`);
        fs.writeFileSync(file, source.replace(from, to));
        const mutated = await import(pathToFileURL(file).href);
        const outcomes = [
          () => assert.strictEqual(mutated.structureOfRecordView(record({ structure_of_record: { ...CURATED, basis: 'invented' } })), null),
          () => assert.strictEqual(mutated.structureOfRecordView(record({ structure_of_record: { ...CURATED, reason: '' } })), null),
          () => assert.strictEqual(mutated.structureOfRecordView(record({ superseded_by_curated: false })).superseded, false),
          () => assert.deepStrictEqual(mutated.structureOfRecordView(record({ structure_of_record: { basis: 'predicted', reason: 'r', method: CURATED.method }, superseded_by_curated: true })).structures, []),
          () => assert.strictEqual(mutated.structureOfRecordView(record()).structures[0].origin, 'curated:mibig:BGC0003307'),
          () => assert.strictEqual(mutated.structureOfRecordView(record({ curated_structures: [{ ...STRUCTURE, structure_conflict: true }] })).structures[0].conflict, true),
          () => assert.strictEqual(mutated.structureOfRecordView(record({ curated_structures: [{ ...STRUCTURE, svg_content: '<svg/>' }] })).structures[0].drawing.state, 'drawn'),
          () => assert.strictEqual(mutated.structureOfRecordView(record({ curated_structures: [{ ...STRUCTURE, svg_error: 'why' }] })).structures[0].drawing.state, 'not_drawn'),
          () => assert.strictEqual(mutated.structureOfRecordView(record({ curated_structures: [{ ...STRUCTURE, evidence: [{ method: 'NMR' }] }] })).structures[0].evidence.length, 1),
        ];
        assert.throws(() => outcomes.forEach((check) => check()), `the battery must notice: ${label}`);
      }
    } finally {
      fs.rmSync(dir, { recursive: true, force: true });
    }
  });
});
