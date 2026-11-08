// T771: the record block of the Synteny tab is built from views the readers give; this test runs `utils/syntenyRecord.ts` over the real record of
// BGC_001_SSB001884.1 (a Starship of the curated batch: a KnownClusterBlast hit and FunBGCeX's entry that BGC Annotate matched as S1 to MIBiG BGC0002173
// and FunBGCs FBGC00466; `syntenyRecord.records.json`, trimmed: its pairs, collinearity and curated match are as the server served them) and over derived cases.
import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { curatedMatch, bgcAnnotation, inlineFunbgcsMatches, inlineMibigEntryMatches, mibigAnalogue } from '../utils/annotationRecord.ts';
import { funbgcsEntryOf } from '../utils/funbgcs.ts';
import { knownCluster } from '../utils/knownCluster.ts';
import { mibigCollinearity, syntenyPlaces } from '../utils/syntenyPairs.ts';
import { curatedSourceOf, funbgcexRecord, funbgcsRecord, mibigEntryRecord, mibigHitRecord } from '../utils/syntenyRecord.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const fixture = JSON.parse(fs.readFileSync(path.join(here, 'syntenyRecord.records.json'), 'utf-8'));
const docs = fs.readFileSync(path.resolve(here, '..', '..', '..', 'docs', 'features_and_rules.md'), 'utf-8');

const CONTEXT = { search: 'completed', reason: null, release: '5.0rc1 (pre-release)' };
const bgcOf = (mutate) => {
  const bgc = structuredClone(fixture.bgc);
  bgc.annotation.context_rows = structuredClone(fixture.context_rows);
  if (mutate) mutate(bgc);
  return bgc;
};
const ids = (view) => view.rows.map((row) => row.id);
const value = (view, id) => view.rows.find((row) => row.id === id)?.value;
const figure = { places: syntenyPlaces({ mode: 'scale', basis: 'kcb_data', positioned: 4, recorded: 4 }), basis: 'kcb_data' };

const hitRecord = (bgc, extra = {}) => {
  const known = knownCluster(bgc, CONTEXT);
  const analogue = mibigAnalogue(bgc);
  return mibigHitRecord({
    accession: bgc.mibig_top_hit.accession,
    known,
    releaseWords: 'MIBiG 5.0rc1 (pre-release)',
    similarity: { value: 100, label: 'KnownClusterBlast similarity' },
    curated: curatedMatch(bgc),
    isAnalogue: analogue?.state === 'chosen' && analogue.analogue.source === 'knownclusterblast',
    collinearityState: mibigCollinearity(bgc.mibig_top_hit),
    figure,
    ...extra,
  });
};

describe('the record of a KnownClusterBlast hit (T771)', () => {
  it('is the hit\'s data and nothing else: accession and page, label, compounds, organism, release, the match\'s numbers, collinearity, curated label', () => {
    const view = hitRecord(bgcOf());
    assert.strictEqual(view.source, 'mibig');
    assert.strictEqual(view.heading, 'MIBiG record');
    assert.strictEqual(view.accession, 'BGC0002173.2');
    assert.strictEqual(view.link.href, 'https://mibig.secondarymetabolites.org/repository/BGC0002173.2');
    assert.deepStrictEqual({ status: view.status.status, word: view.status.word }, { status: 'curated_match', word: 'Curated match' });
    assert.deepStrictEqual(ids(view), ['compounds', 'organism', 'taxon-relation', 'release', 'genes-matched', 'bgc-genes-paired', 'core-gene', 'mean-identity', 'backbone', 'similarity', 'places', 'collinearity', 'curated-label', 'analogue']);
    assert.strictEqual(value(view, 'compounds'), 'fumihopaside A/compound 3/21-β-H-hopane-3beta, 22-diol');
    assert.strictEqual(value(view, 'organism'), 'Aspergillus fumigatus A1163');
    assert.strictEqual(value(view, 'taxon-relation'), 'same species');
    assert.strictEqual(value(view, 'release'), 'MIBiG 5.0rc1 (pre-release) · active', 'the curated record\'s account of the entry: its release and status');
    assert.strictEqual(value(view, 'genes-matched'), '4 of 4 genes of the reference (100 % one-to-one)');
    assert.strictEqual(value(view, 'bgc-genes-paired'), '4 of 6 in the core extent · 4 of 19 in the BGC');
    assert.strictEqual(value(view, 'core-gene'), 'paired');
    assert.strictEqual(value(view, 'mean-identity'), '99 %', "the curated record's account: the matched genes' mean identity");
    assert.strictEqual(value(view, 'backbone'), 'a gene the BGC Mining tools call core is matched (the reference records no backbone gene), identity 99 % at the lowest');
    assert.strictEqual(value(view, 'similarity'), '100 %');
    assert.strictEqual(value(view, 'places'), "positions in the reference cluster's own frame");
    assert.strictEqual(value(view, 'collinearity'), '|τ| 1.00 · 1 collinear block of 4 pairs · 0 inversions · 0 BGC genes inside the matched span with no pair');
    assert.strictEqual(value(view, 'curated-label'), 'S1 same cluster');
    assert.strictEqual(value(view, 'analogue'), 'analogue for this cluster');
  });

  it('names a rule only by its id, and each id is a rule of the documentation', () => {
    const view = hitRecord(bgcOf());
    const named = Object.fromEntries(view.rows.filter((row) => row.rule !== undefined).map((row) => [row.id, row.rule]));
    assert.deepStrictEqual(named, { 'bgc-genes-paired': 'BM-11', collinearity: 'BA-30', 'curated-label': 'BA-31' });
    for (const rule of new Set(Object.values(named))) assert.match(rule, /^[A-Z]{1,3}-\d+$/);
    for (const rule of new Set(Object.values(named))) assert.ok(docs.includes(`**${rule} `), `${rule} is a rule of docs/features_and_rules.md`);
    assert.ok(view.rows.every((row) => row.value.length < 160 && !/\. [A-Z]/.test(row.value)), 'a value is data, never a paragraph');
  });

  it('shows a hit that may not name the BGC by its accession as evidence: no compound, no similarity, the checks it did not meet', () => {
    const bgc = bgcOf((b) => {
      Object.assign(b.mibig_top_hit, { label_eligible: false, known_cluster: 'weak_similarity', label_reason: 'weak_small_reference', label_failed: ['one_to_one_similarity_below_floor'] });
    });
    const view = hitRecord(bgc);
    assert.strictEqual(view.status.status, 'weak_similarity');
    assert.strictEqual(value(view, 'compounds'), undefined);
    assert.strictEqual(value(view, 'similarity'), undefined);
    assert.strictEqual(value(view, 'checks-not-met'), "too small a share of the reference's genes is matched one-to-one");
    assert.strictEqual(view.rows.find((row) => row.id === 'checks-not-met').rule, 'BM-11');
  });

  it('leaves out a row the record does not hold and says nothing in its place', () => {
    const bgc = bgcOf((b) => {
      b.annotation.curated_match_lookup = { state: 'not_searched', reason: 'x' };
      delete b.mibig_top_hit.collinearity;
    });
    const view = hitRecord(bgc, { isAnalogue: false });
    for (const id of ['organism', 'taxon-relation', 'curated-label', 'collinearity', 'analogue']) assert.ok(!ids(view).includes(id), id);
    assert.strictEqual(value(view, 'release'), 'MIBiG 5.0rc1 (pre-release)', 'the report\'s own release, with no status the curated record did not give');
  });
});

describe('the curated record\'s account of the selected database, moved here from the Step 2 card (T771, the orchestrator\'s addition)', () => {
  const mibigAccount = (b) => b.annotation.curated_match.best.source_records.find((r) => r.source === 'mibig');

  it('lists the missing reference genes with their roles, six at most, and says how many more', () => {
    const bgc = bgcOf((b) => {
      const record = mibigAccount(b);
      record.missing_genes = Array.from({ length: 8 }, (_, i) => ({ reference: `G${i}`, name: i === 0 ? 'gliA' : null, role: i < 5 ? 'tailoring' : 'transport', searchable: true }));
      record.missing_by_role = { tailoring: 5, transport: 3 };
    });
    const view = hitRecord(bgc);
    assert.strictEqual(value(view, 'missing-genes'), '5 tailoring, 3 transport (gliA [tailoring]; G1 [tailoring]; G2 [tailoring]; G3 [tailoring]; G4 [tailoring]; G5 [transport]; 2 more)');
    assert.ok(ids(view).indexOf('missing-genes') > ids(view).indexOf('backbone') && ids(view).indexOf('missing-genes') < ids(view).indexOf('similarity'));
  });

  it('draws no missing-genes row for a source that misses none, and a gene order only where the match\'s own collinearity is not recorded', () => {
    const bgc = bgcOf();
    assert.ok(!ids(hitRecord(bgc)).includes('missing-genes'));
    assert.ok(!ids(hitRecord(bgc)).includes('gene-order'), 'the collinearity row says the order');
    const without = hitRecord(bgc, { collinearityState: null });
    assert.ok(!ids(without).includes('collinearity'));
    assert.strictEqual(value(without, 'gene-order'), 'gene order kept: |Kendall tau| 1.00 in 1 block');
    const unmeasured = hitRecord(bgcOf((b) => { mibigAccount(b).collinearity = { reason: 'fewer than three positioned pairs', kendall_tau_abs: null }; }), { collinearityState: null });
    assert.ok(!ids(unmeasured).includes('gene-order'), 'an order that was not measured is not said');
  });

  it('says a source that does not decide, and a source with no account has no account rows', () => {
    const bgc = bgcOf((b) => { mibigAccount(b).decides = false; });
    assert.strictEqual(value(hitRecord(bgc), 'curated-label'), 'S1 same cluster (does not decide)');
    const bare = hitRecord(bgcOf((b) => { b.annotation.curated_match_lookup = { state: 'not_searched', reason: 'x' }; }));
    for (const id of ['mean-identity', 'backbone', 'missing-genes', 'gene-order']) assert.ok(!ids(bare).includes(id), id);
  });
});

describe('the record of a FunBGCs entry and of a MIBiG entry (T771)', () => {
  it('a FunBGCs entry: its compound, organism, release, genes, where they are, collinearity, FunBGCeX\'s own score and the curated label', () => {
    const bgc = bgcOf();
    const match = inlineFunbgcsMatches(bgc).matches[0];
    const view = funbgcsRecord({ match, curated: curatedMatch(bgc), funbgcex: funbgcsEntryOf(bgc), collinearityState: match.collinearityState, figure: { places: syntenyPlaces({ mode: 'scale', basis: 'genbank', positioned: 4, recorded: 4 }), basis: 'genbank' } });
    assert.strictEqual(view.heading, 'FunBGCs record');
    assert.strictEqual(view.accession, 'FBGC00466');
    assert.strictEqual(view.link.href, 'http://staffweb1.cityu.edu.hk/ymatsuda/funbgcs/funbgcs/FBGC00466.html');
    assert.strictEqual(view.status.status, 'curated_match');
    assert.match(view.status.title, /Curated match: this entry may name the cluster/);
    assert.deepStrictEqual(ids(view), ['compounds', 'organism', 'taxon-relation', 'release', 'genes-matched', 'mean-identity', 'backbone', 'places', 'collinearity', 'funbgcex-score', 'curated-label']);
    assert.strictEqual(value(view, 'compounds'), 'fumihopaside A');
    assert.strictEqual(value(view, 'release'), 'FunBGCs 2026-10-02+654b43f · active');
    assert.strictEqual(value(view, 'genes-matched'), '4 of 4 genes of the entry (100 % one-to-one)');
    assert.strictEqual(value(view, 'places'), "positions in the entry's own GenBank record");
    assert.strictEqual(value(view, 'funbgcex-score'), '99.7');
    assert.strictEqual(view.rows.find((row) => row.id === 'funbgcex-score').title, 'upstream:funbgcex@1.0.1', 'the method that wrote the score is its tooltip');
    assert.strictEqual(view.placesBasis, 'genbank');
  });

  it('draws FunBGCeX\'s score only for the entry that is its call', () => {
    const bgc = bgcOf((b) => { b.funbgcs_similar_bgc.accession = 'FBGC00001'; });
    const match = inlineFunbgcsMatches(bgc).matches[0];
    const view = funbgcsRecord({ match, curated: curatedMatch(bgc), funbgcex: funbgcsEntryOf(bgc), collinearityState: null, figure });
    assert.ok(!ids(view).includes('funbgcex-score'));
    assert.ok(!ids(view).includes('collinearity'));
  });

  it('a weak entry says so by the rule\'s word and keeps the sentence for the tooltip', () => {
    const bgc = bgcOf((b) => { for (const row of Object.values(b.annotation.context_rows)) if (row.feature_type === 'funbgcs_entry_similarity') row.qualifiers.label_eligible = false; });
    const match = inlineFunbgcsMatches(bgc).matches[0];
    const view = funbgcsRecord({ match, curated: null, funbgcex: null, collinearityState: null, figure });
    assert.deepStrictEqual({ status: view.status.status, word: view.status.word }, { status: 'weak_similarity', word: 'Weak similarity' });
    assert.match(view.status.title, /may not name the cluster \(evidence only\)/);
    assert.ok(!ids(view).includes('curated-label'), 'no curated record: no label row');
  });

  it('a MIBiG 5.0rc1 entry: compounds as MIBiG names them, the curated record\'s account of the entry, no FunBGCeX row', () => {
    const bgc = bgcOf();
    const match = inlineMibigEntryMatches(bgc).matches[0];
    const view = mibigEntryRecord({ match, curated: curatedMatch(bgc), collinearityState: match.collinearityState, figure });
    assert.strictEqual(view.heading, 'MIBiG entry record');
    assert.strictEqual(view.accession, 'BGC0002173');
    assert.strictEqual(view.link.href, 'https://mibig.secondarymetabolites.org/repository/BGC0002173');
    assert.strictEqual(value(view, 'compounds'), 'fumihopaside A; compound 3; 21-β-H-hopane-3beta, 22-diol');
    assert.strictEqual(value(view, 'release'), 'MIBiG 5.0rc1 (pre-release) · active');
    assert.strictEqual(value(view, 'curated-label'), 'S1 same cluster');
    assert.ok(!ids(view).includes('funbgcex-score'));
  });
});

describe('FunBGCeX\'s own call where BGC Annotate holds no row for it (T771)', () => {
  it('is a record of the entry, its compound and its score, with no label and no figure rows', () => {
    const view = funbgcexRecord(funbgcsEntryOf(bgcOf()));
    assert.strictEqual(view.heading, 'FunBGCs record');
    assert.strictEqual(view.accession, 'FBGC00466');
    assert.strictEqual(view.status, null);
    assert.deepStrictEqual(view.rows.map((row) => [row.id, row.value]), [['compounds', 'fumihopaside A'], ['funbgcex-score', '99.7']]);
  });

  it('draws no row for a score or a compound the call does not give, never 0', () => {
    const view = funbgcexRecord(funbgcsEntryOf(bgcOf((b) => { b.funbgcs_similar_bgc.similarity = null; b.funbgcs_similar_bgc.description = ''; })));
    assert.deepStrictEqual(view.rows, []);
  });
});

describe('the curated record\'s account of one database (T771)', () => {
  it('is found by the accession without its version, in the database that says it, and nowhere else', () => {
    const curated = curatedMatch(bgcOf());
    assert.strictEqual(curatedSourceOf(curated, 'mibig', 'BGC0002173.2').accession, 'BGC0002173');
    assert.strictEqual(curatedSourceOf(curated, 'funbgcs', 'FBGC00466').source, 'funbgcs');
    assert.strictEqual(curatedSourceOf(curated, 'funbgcs', 'BGC0002173'), null, 'a MIBiG accession is not a FunBGCs one');
    assert.strictEqual(curatedSourceOf(curated, 'mibig', 'BGC0000001'), null);
    assert.strictEqual(curatedSourceOf(null, 'mibig', 'BGC0002173'), null);
    assert.strictEqual(bgcAnnotation(bgcOf()).state, 'annotated');
  });
});
