// T768 (the user's review of 2026-11-08, "Chemical Structure ... filter is not working. No cluster chosen by the filter holds a structure"):
// what the Chemical Structure page's gallery draws for each cluster, and what its route filter lists. `utils/structureGallery.ts` is the one place that
// decides, from the record alone: the curated compounds of a structure of record that is curated, Chemical Structure's prediction, or no structure with the
// route's word and the producer's short reason. The records are REAL, cut down (see `structureGallery.records.json`: SSB001884.1's BGC_001, an S1 match whose
// prediction is a "Class only" route with no SMILES, and one cluster of each route of Af293); the derived cases are made from them and say so. Mutants of the
// module close the file.
import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as gallery from '../utils/structureGallery.ts';
import * as route from '../utils/structureRoute.ts';
import * as sor from '../utils/structureOfRecord.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const fixture = JSON.parse(fs.readFileSync(path.join(here, 'structureGallery.records.json'), 'utf-8'));
const clone = (value) => JSON.parse(JSON.stringify(value));
const ssb = () => clone(fixture.ssb001884);
const af = (routeName) => clone(fixture.af293.find((b) => b.structure_prediction.structure_route === routeName));
const ROUTES = ['A_ASSEMBLE', 'A_PARTIAL', 'B_HOMOLOGY', 'B_CLASS', 'REVIEW', 'SKIP'];

describe('what the gallery holds for each cluster (T768)', () => {
  it('the review\'s cluster: a Class only route with no SMILES, and a curated structure of record, is a cluster with a structure', () => {
    const bgc = ssb();
    // the cause of the review: the route filter chose it and the gallery drew only clusters whose own prediction held a SMILES
    assert.strictEqual(route.routeGroupOf(bgc), 'B_CLASS');
    assert.ok(!bgc.structure_prediction.predicted_structure_smiles, 'the prediction holds no SMILES, by design of the route');
    assert.strictEqual(route.matchesRouteFilter(bgc, 'route:B_CLASS'), true);
    const entry = gallery.galleryEntry(bgc);
    assert.strictEqual(entry.kind, 'curated');
    assert.deepStrictEqual(entry.record.structures.map((s) => s.name), ['21-β-H-hopane-3beta, 22-diol', 'compound 3', 'fumihopaside A']);
    assert.strictEqual(entry.record.basis, 'curated');
    assert.strictEqual(gallery.structureCount([bgc]), 1);
  });

  it('a cluster of the Assembled route is its prediction; every other route, with no curated structure, is a row with the route\'s word and the producer\'s reason', () => {
    const entries = Object.fromEntries(ROUTES.map((r) => [r, gallery.galleryEntry(af(r))]));
    assert.strictEqual(entries.A_ASSEMBLE.kind, 'predicted');
    const none = (r) => [entries[r].kind, entries[r].word, entries[r].why];
    assert.deepStrictEqual(none('A_PARTIAL'), ['none', 'Partial', 'building blocks only, no SMILES']);
    assert.deepStrictEqual(none('B_HOMOLOGY'), ['none', 'Homology analog', 'iterative or hybrid core, no assembly']);
    assert.deepStrictEqual(none('B_CLASS'), ['none', 'Class only', 'class recorded, no structure']);
    assert.deepStrictEqual(none('SKIP'), ['none', 'Skipped', 'no scaffold-forming core enzyme']);
    // Needs review points at a table in the producer's short reason: the row gives the record's own deciding reason
    const review = af('REVIEW');
    assert.strictEqual(gallery.galleryEntry(review).word, 'Needs review');
    assert.strictEqual(gallery.galleryEntry(review).why, route.decidingReason(review.structure_prediction).message);
    assert.ok(gallery.galleryEntry(review).why.length > 0);
    assert.strictEqual(gallery.structureCount(ROUTES.map(af)), 1, 'only the Assembled cluster holds a structure');
  });

  it('the six clusters are partitioned by the route filter and every one is listed by its own button (the counts add up)', () => {
    const bgcs = ROUTES.map(af);
    const groups = route.routeGroups(bgcs);
    assert.deepStrictEqual(groups.groups.map((g) => [g.id, g.count]), ROUTES.map((r) => [r, 1]));
    for (const g of groups.groups) {
      const chosen = bgcs.filter((b) => route.matchesRouteFilter(b, route.routeFilterId(g.id)));
      assert.strictEqual(chosen.length, g.count, `${g.word}: the button's count is the number of clusters it chooses`);
      assert.strictEqual(gallery.galleryEntries(chosen).length, g.count, `${g.word}: the gallery lists each of them`);
    }
  });

  it('a curated structure of record wins over a superseded prediction, which is a benchmark and is not drawn', () => {
    const bgc = ssb();
    bgc.structure_prediction.predicted_structure_smiles = 'CCO';
    bgc.structure_prediction.superseded_by_curated = true;
    assert.strictEqual(gallery.galleryEntry(bgc).kind, 'curated');
  });

  it('an analogue (S2) is a curated entry too; its badge says so', () => {
    const bgc = ssb();
    bgc.structure_prediction.structure_of_record.basis = 'curated_analogue';
    const entry = gallery.galleryEntry(bgc);
    assert.strictEqual(entry.kind, 'curated');
    assert.strictEqual(gallery.CURATED_BADGE_WORDS[entry.record.basis], 'Curated analogue (S2)');
    assert.strictEqual(gallery.CURATED_BADGE_WORDS.curated, 'Curated (S1)');
  });

  it('a curated basis whose compounds have no structure draws nothing curated: the prediction, else a row', () => {
    const withPrediction = ssb();
    withPrediction.structure_prediction.curated_structures = [];
    withPrediction.structure_prediction.predicted_structure_smiles = 'CCO';
    assert.strictEqual(gallery.galleryEntry(withPrediction).kind, 'predicted');
    const none = ssb();
    none.structure_prediction.curated_structures = [];
    assert.deepStrictEqual([gallery.galleryEntry(none).kind, gallery.galleryEntry(none).word], ['none', 'Class only']);
  });

  it('a record that is not curated ignores curated structures it carries (nothing inferred), a blank SMILES is no structure, and a cluster with no record says so', () => {
    const notCurated = ssb();
    notCurated.structure_prediction.structure_of_record.basis = 'predicted';
    assert.strictEqual(gallery.galleryEntry(notCurated).kind, 'none');
    const blank = af('A_ASSEMBLE');
    blank.structure_prediction.predicted_structure_smiles = '   ';
    assert.strictEqual(gallery.galleryEntry(blank).kind, 'none');
    const noRecord = { consolidated_id: 'B', consensus_class: 'NRPS', structure_prediction: null };
    assert.deepStrictEqual(gallery.galleryEntry(noRecord), { kind: 'none', bgc: noRecord, word: 'No Chemical Structure record', why: null });
  });

  it('the gallery lists the clusters without a structure only when something was chosen', () => {
    assert.strictEqual(gallery.listsClustersWithoutStructure(null), false);
    for (const stage of ['all', 'smiles', 'route:B_CLASS']) assert.strictEqual(gallery.listsClustersWithoutStructure(stage), true, stage);
  });

  it('says why a compound has no drawing in the join\'s words, or the one fixed sentence, and nothing for a join made before drawings', () => {
    const [first, second, third] = gallery.galleryEntry(ssb()).record.structures;
    assert.strictEqual(first.drawing.state, 'drawn');
    assert.strictEqual(second.drawing.state, 'not_recorded');
    assert.strictEqual(third.drawing.state, 'not_embedded');
    // T769: a join made before curated structures were drawn records nothing and says nothing (the tile keeps the SMILES text)
    assert.strictEqual(gallery.drawingMissingWords(second.drawing), null);
    assert.strictEqual(gallery.drawingMissingWords(third.drawing), sor.CURATED_DRAWING_NOT_EMBEDDED(third.drawing.file));
    assert.strictEqual(gallery.drawingMissingWords({ state: 'not_drawn', reason: 'a wildcard atom is a fragment' }), 'No drawing: a wildcard atom is a fragment.');
  });
});

describe('The battery can fail: mutated copies of utils/structureGallery.ts disagree with it (T768)', () => {
  const utils = path.join(here, '..', 'utils');
  const source = fs.readFileSync(path.join(utils, 'structureGallery.ts'), 'utf-8').replace(/from '\.\/(\w+)\.ts'/g, (_m, name) => `from '${pathToFileURL(path.join(utils, `${name}.ts`)).href}'`);
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-structuregallery-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/structureGallery.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  /** Every answer the tests above ask of the module, as one list: a mutant must change it. */
  const battery = (mod) => {
    const out = [];
    const bgc = ssb();
    out.push(mod.galleryEntry(bgc).kind, mod.structureCount([bgc]));
    const ranged = ROUTES.map(af);
    out.push(...ranged.map((b) => { const e = mod.galleryEntry(b); return [e.kind, e.word, e.why]; }));
    out.push(mod.structureCount(ranged));
    const withSmiles = ssb();
    withSmiles.structure_prediction.predicted_structure_smiles = 'CCO';
    out.push(mod.galleryEntry(withSmiles).kind);
    const empty = ssb();
    empty.structure_prediction.curated_structures = [];
    out.push(mod.galleryEntry(empty).kind);
    const blank = af('A_ASSEMBLE');
    blank.structure_prediction.predicted_structure_smiles = '   ';
    out.push(mod.galleryEntry(blank).kind);
    out.push(mod.listsClustersWithoutStructure(null), mod.listsClustersWithoutStructure('all'));
    out.push(mod.drawingMissingWords({ state: 'not_drawn', reason: 'r' }), mod.drawingMissingWords({ state: 'not_recorded' }), mod.drawingMissingWords({ state: 'not_embedded', file: 'f.svg' }));
    out.push(mod.CURATED_BADGE_WORDS);
    return JSON.stringify(out);
  };
  const MUTANTS = [
    ['a curated record with no compound is drawn', 'record.structures.length > 0', 'true'],
    ['a curated record is never drawn', "(record.basis === 'curated' || record.basis === 'curated_analogue') && record.structures.length > 0", 'false'],
    ['a blank SMILES is a structure', "prediction.predicted_structure_smiles.trim() !== ''", 'true'],
    ['the prediction wins over the curated structures', "const record = structureOfRecordView(bgc.structure_prediction);\n  if (record !== null", "const record = structureOfRecordView(bgc.structure_prediction);\n  if (bgc.structure_prediction?.predicted_structure_smiles) return { kind: 'predicted', bgc };\n  if (record !== null"],
    ['a cluster with no structure has the wrong word', 'word: GROUP_WORDS[group]', "word: 'Skipped'"],
    ['Needs review gives no reason', '(noStructureReason(route) ?? decidingReason(prediction)?.message ?? null)', 'noStructureReason(route)'],
    ['a route with no reason of its own invents one', '(noStructureReason(route) ?? decidingReason(prediction)?.message ?? null)', "(noStructureReason(route) ?? 'no structure')"],
    ['the count includes the clusters without a structure', "galleryEntry(bgc).kind === 'none' ? 0 : 1", '1'],
    ['the count leaves the curated clusters out', "galleryEntry(bgc).kind === 'none' ? 0 : 1", "galleryEntry(bgc).kind === 'predicted' ? 1 : 0"],
    ['nothing chosen lists the clusters without a structure', 'return activeStage !== null;', 'return true;'],
    ['a chosen route lists no cluster without a structure', 'return activeStage !== null;', 'return false;'],
    ['an analogue is badged as the compound set', "curated_analogue: 'Curated analogue (S2)'", "curated_analogue: 'Curated (S1)'"],
    ['a drawing not found says nothing of the file', 'CURATED_DRAWING_NOT_EMBEDDED(drawing.file)', "'No drawing.'"],
    ['a join made before drawings says a sentence', 'CURATED_DRAWING_NOT_EMBEDDED(drawing.file) : null', "CURATED_DRAWING_NOT_EMBEDDED(drawing.file) : 'No drawing is recorded.'"],
    ['a drawing the join could not make says nothing of why', 'No drawing: ${drawing.reason}.', 'No drawing.'],
  ];
  it('passes its battery on the real module', async () => {
    assert.ok(battery(gallery).length > 100);
  });
  for (const [name, from, to] of MUTANTS) {
    it(`fails when ${name}`, async () => {
      const mutant = await load(from, to);
      assert.notStrictEqual(battery(mutant), battery(gallery), `the battery did not notice: ${name}`);
    });
  }
});
