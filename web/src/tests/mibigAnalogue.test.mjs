/**
 * BGC Annotate's MIBiG analogue in the MIBiG cells (T524; the analogue itself is T480, the verdict on the consolidation's top hit T503).
 *
 * `utils/annotationRecord.ts` `mibigAnalogue()` is the ONE reader of `annotation.mibig_analogue`; `utils/knownCluster.ts` `bgcKnownCluster()` joins
 * it to the verdict on the top hit. This file checks them three ways: against REAL records (`mibigAnalogue.records.json`, built by
 * `tests/fixtures/mibig_label/build_analogue_records.py` from the datasets the server served for two Af293 trees, KnownClusterBlast on MIBiG 4.0 and
 * on MIBiG 5.0rc1, both with BGC Annotate's own analogue), against derived records (what no real tree holds: a summary from before the analogue, a
 * run with no annotator, an analogue the run did not assess), and against mutants of the two modules.
 */
import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import { MIBIG_ANALOGUE_SOURCES, MIBIG_ANALOGUE_SOURCE_WORDS, analogueReleaseWords, bgcAnnotation, mibigAnalogue, mibigReleaseWords } from '../utils/annotationRecord.ts';
import { bgcKnownCluster, curatedMatchSources, knownCluster, knownClusterCounts } from '../utils/knownCluster.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const records = JSON.parse(fs.readFileSync(path.join(here, 'mibigAnalogue.records.json'), 'utf-8'));
// T598: four BGCs of the NC_007199.1 run re-derived on its branch, whose analogue reads the entries of FunBGCs (tests/fixtures/funbgcs_entry/build_web_records.py)
const funbgcsRecords = JSON.parse(fs.readFileSync(path.join(here, 'funbgcsAnalogue.records.json'), 'utf-8')).records;
const clone = (value) => JSON.parse(JSON.stringify(value));
const R4 = { search: 'completed', reason: null, release: '4.0' };
const R5 = { search: 'completed', reason: null, release: '5.0rc1 (pre-release)' };
const SKIPPED = { search: 'skipped', reason: 'skipped (--skip-mibig-blast)', release: null };
const bgc = (name) => clone(records[name]);
const fb = (name) => clone(funbgcsRecords[name]);
const withoutAnalogue = (name) => {
  const b = bgc(name);
  delete b.annotation.mibig_analogue;
  return b;
};
const withoutSummary = (name) => {
  const b = bgc(name);
  delete b.annotation;
  return b;
};
const noNovelty = (text) => assert.doesNotMatch(text.replace(/not evidence of novelty/g, ''), /\bnovel/i, text);

describe('The real records the tests read (T524)', () => {
  it('come from two Af293 trees of 61 BGCs, each with BGC Annotate\'s analogue', () => {
    for (const release of ['4.0', '5.0rc1']) {
      assert.strictEqual(records.counts[release].bgcs, 61);
      assert.deepStrictEqual(records.counts[release].analogue_status, { chosen: 20, none_eligible: 41, not_assessed: 0 });
    }
    // the reference set of KnownClusterBlast is the one thing that differs: 15 chosen from it on 4.0 and 5 from the fungal entries; 16 and 4 on 5.0rc1
    assert.deepStrictEqual(records.counts['4.0'].chosen_by_source, { knownclusterblast: 15, reference_homology: 5 });
    assert.deepStrictEqual(records.counts['5.0rc1'].chosen_by_source, { knownclusterblast: 16, reference_homology: 4 });
  });

  it('keep the two sources the helper words equal to the ones the model names', () => {
    const models = fs.readFileSync(path.join(here, '..', '..', '..', 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const named = [...models.match(/MIBIG_ANALOGUE_SOURCES = \(([^)]*)\)/)[1].matchAll(/"(\w+)"/g)].map((m) => m[1]);
    assert.deepStrictEqual([...MIBIG_ANALOGUE_SOURCES], named);
    for (const source of named) assert.ok(MIBIG_ANALOGUE_SOURCE_WORDS[source].long && MIBIG_ANALOGUE_SOURCE_WORDS[source].short && MIBIG_ANALOGUE_SOURCE_WORDS[source].plain);
  });
});

describe('mibigAnalogue() reads the analogue BGC Annotate recorded (T524)', () => {
  it('the gliotoxin BGC on MIBiG 4.0: the fungal 5.0rc1 entry of Af293\'s own cluster, a pre-release, with its alternatives', () => {
    const view = mibigAnalogue(bgc('gliotoxin_4'));
    assert.strictEqual(view.state, 'chosen');
    const a = view.analogue;
    assert.deepStrictEqual([a.accession, a.source, a.releaseWords, a.preRelease, a.oneToOne, a.referenceGenes, a.matchedGenes], ['BGC0003307', 'reference_homology', 'MIBiG 5.0rc1 (pre-release)', true, 100, 12, 12]);
    assert.strictEqual(a.sameStrainOrSpecies, true);
    assert.strictEqual(a.sourceShort, 'Fungal MIBiG entries (reference_homology)');
    assert.strictEqual(view.alternatives.length, 5);
    assert.match(view.note, /^BGC Annotate names Gliotoxin \(Aspergillus fumigatus Af293\) \(BGC0003307\): 12 of the reference's 12 genes matched one-to-one \(100 %\); BGC Annotate's similarity to the fungal MIBiG entries \(reference_homology\), MIBiG 5\.0rc1 \(pre-release\)\./);
    assert.match(view.note, /The entry is of the same strain or species as this genome\./);
    assert.match(view.note, /5 other references also qualify\./);
    assert.match(view.note, /This is similarity of gene content, not an identification of the cluster\.$/);
    noNovelty(view.note);
  });

  it('a KnownClusterBlast analogue says its own release: 4.0 on one tree, 5.0rc1 (pre-release) on the other', () => {
    const four = mibigAnalogue(bgc('kcb_chosen_4')).analogue;
    assert.deepStrictEqual([four.source, four.releaseWords, four.preRelease, four.sourceShort, four.sameStrainOrSpecies], ['knownclusterblast', 'MIBiG 4.0', false, 'KnownClusterBlast', null]);
    const five = mibigAnalogue(bgc('gliotoxin_5')).analogue;
    assert.deepStrictEqual([five.accession, five.source, five.releaseWords, five.preRelease], ['BGC0003307.1', 'knownclusterblast', 'MIBiG 5.0rc1 (pre-release)', true]);
    assert.strictEqual(mibigAnalogue(bgc('gliotoxin_5')).alternatives[0].source, 'reference_homology');
  });

  it('a BGC with no eligible reference says how many were judged and how many matched too few genes', () => {
    const weak = mibigAnalogue(bgc('weak_4'));
    assert.deepStrictEqual([weak.state, weak.judged, weak.belowFloor], ['none_eligible', 3, 26]);
    assert.strictEqual(weak.note, "BGC Annotate judged 3 MIBiG references from KnownClusterBlast and the fungal MIBiG entries against this cluster's genes, and none may name it (reference size, matched core gene, query coverage, one-to-one similarity). 26 more entries matched too few of the cluster's genes to be judged.");
    const one = mibigAnalogue(bgc('no_hit_4'));
    assert.match(one.note, /^BGC Annotate judged 1 MIBiG reference from /);
    noNovelty(weak.note);
  });

  it('says nothing of an analogue where the dataset holds no BGC Annotate summary, or one of a run with no annotator', () => {
    assert.strictEqual(mibigAnalogue(withoutSummary('gliotoxin_4')), null);
    const none = bgc('gliotoxin_4');
    none.annotation.tools_run = [];
    assert.strictEqual(mibigAnalogue(none), null);
    assert.strictEqual(mibigAnalogue(null), null);
    assert.strictEqual(mibigAnalogue(undefined), null);
  });

  it('a summary written before the analogue is "not recorded", never "no analogue"; an analogue the run did not assess says so', () => {
    const before = mibigAnalogue(withoutAnalogue('gliotoxin_4'));
    assert.strictEqual(before.state, 'not_recorded');
    assert.match(before.note, /written before BGC Annotate recorded one\): nothing is said of it\.$/);
    const nullOne = bgc('gliotoxin_4');
    nullOne.annotation.mibig_analogue = null;
    assert.strictEqual(mibigAnalogue(nullOne).state, 'not_recorded');
    const unassessed = bgc('weak_4');
    unassessed.annotation.mibig_analogue = { ...unassessed.annotation.mibig_analogue, status: 'not_assessed', sources: { knownclusterblast: false, reference_homology: false }, judged: { knownclusterblast: 0, reference_homology: 0 }, eligible: { knownclusterblast: 0, reference_homology: 0 }, judged_below_floor: null, known_cluster: null };
    const view = mibigAnalogue(unassessed);
    assert.strictEqual(view.state, 'not_assessed');
    assert.match(view.note, /assessed no MIBiG analogue for this cluster: neither KnownClusterBlast nor the similarity to the fungal MIBiG entries ran/);
    const broken = bgc('gliotoxin_4');
    broken.annotation.mibig_analogue.analogue = null; // a "chosen" analogue with no hit is a record that cannot be read: not recorded, never invented
    assert.strictEqual(mibigAnalogue(broken).state, 'not_recorded');
  });

  it('prints a source and a release the helper does not know as recorded, and adds "pre-release" only where the record says it in the status alone', () => {
    const unknown = bgc('gliotoxin_4');
    unknown.annotation.mibig_analogue.analogue.source = 'future_source';
    unknown.annotation.mibig_analogue.analogue.release = '6.0';
    unknown.annotation.mibig_analogue.analogue.release_status = 'final';
    const a = mibigAnalogue(unknown).analogue;
    assert.deepStrictEqual([a.sourceLong, a.sourceShort, a.releaseWords, a.preRelease], ['future_source', 'future_source', 'MIBiG 6.0', false]);
    assert.strictEqual(mibigReleaseWords('5.0rc1', 'pre-release'), 'MIBiG 5.0rc1 (pre-release)');
    assert.strictEqual(mibigReleaseWords('5.0rc1 (pre-release)', 'pre-release'), 'MIBiG 5.0rc1 (pre-release)');
    assert.strictEqual(mibigReleaseWords('4.0', 'final'), 'MIBiG 4.0');
    assert.strictEqual(mibigReleaseWords(null, null), 'MIBiG (release not recorded)');
  });

  it('is the summary view the BGC Annotate tab draws', () => {
    const view = bgcAnnotation(bgc('gliotoxin_4'));
    assert.strictEqual(view.state, 'annotated');
    assert.strictEqual(view.summary.mibigAnalogue.state, 'chosen');
    assert.strictEqual(bgcAnnotation(withoutAnalogue('gliotoxin_4')).summary.mibigAnalogue.state, 'not_recorded');
  });
});

describe('bgcKnownCluster() joins the top hit and the analogue: what the cell says (T524)', () => {
  it('the gliotoxin BGC on 4.0: the top hit is weak, the analogue names the BGC, and the cell says so and keeps the hit as evidence', () => {
    const b = bgc('gliotoxin_4');
    const hit = knownCluster(b, R4); // T503's verdict on the top hit is unchanged
    assert.deepStrictEqual([hit.status, hit.mayName, hit.compound, hit.accession], ['weak_similarity', false, null, 'BGC0002272.2']);
    const view = bgcKnownCluster(b, R4);
    assert.deepStrictEqual([view.status, view.word], ['curated_match', 'Curated match']);
    assert.deepStrictEqual(
      [view.named.via, view.named.accession, view.named.name, view.named.sourceShort, view.named.releaseWords, view.named.oneToOne, view.named.sameStrainOrSpecies],
      ['bgc_annotate', 'BGC0003307', 'Gliotoxin (Aspergillus fumigatus Af293)', 'Fungal MIBiG entries (reference_homology)', 'MIBiG 5.0rc1 (pre-release)', 100, true],
    );
    assert.deepStrictEqual(view.otherHit, { accession: 'BGC0002272.2', word: 'Weak similarity', mayName: false });
    assert.match(view.wording, /^BGC Annotate names Gliotoxin /);
    assert.match(view.wording, /The consolidation's top KnownClusterBlast hit, BGC0002272\.2, is weak similarity: it may not name this BGC and is kept as evidence\.$/);
    assert.strictEqual(view.hit.status, 'weak_similarity', 'the hit view is the one the synteny tab draws');
    noNovelty(view.wording);
  });

  it('a BGC with no KnownClusterBlast hit that BGC Annotate names by a fungal entry is a curated match, no longer "FunBGCs entry only"', () => {
    const b = bgc('entry_no_hit_4');
    assert.strictEqual(b.mibig_top_hit, null);
    assert.strictEqual(knownCluster(b, R4).status, 'funbgcs_entry_only');
    const view = bgcKnownCluster(b, R4);
    assert.deepStrictEqual([view.status, view.named.accession, view.named.sourceShort, view.otherHit], ['curated_match', 'BGC0003354', 'Fungal MIBiG entries (reference_homology)', null]);
    // and a search that was skipped does not hide it: the entries are BGC Annotate's own search
    assert.strictEqual(bgcKnownCluster(b, SKIPPED).status, 'curated_match');
  });

  it('a top hit that may name the BGC and an analogue that is another reference: the analogue names the BGC, the hit is listed with its own status', () => {
    const view = bgcKnownCluster(bgc('entry_over_hit_4'), R4);
    assert.deepStrictEqual([view.status, view.named.accession, view.named.oneToOne], ['curated_match', 'BGC0001144', 100]);
    assert.deepStrictEqual(view.otherHit, { accession: 'BGC0002646.3', word: 'Curated match', mayName: true });
    assert.strictEqual(knownCluster(bgc('entry_over_hit_4'), R4).status, 'curated_match');
    const five = bgcKnownCluster(bgc('entry_over_hit_5'), R5);
    assert.deepStrictEqual([five.named.accession, five.named.releaseWords, five.otherHit.accession], ['BGC0001699', 'MIBiG 5.0rc1 (pre-release)', 'BGC0003248.1']);
  });

  it('an analogue that is the top hit under another spelling of its accession is not listed twice; a KnownClusterBlast naming says its release', () => {
    const view = bgcKnownCluster(bgc('kcb_chosen_4'), R4);
    assert.deepStrictEqual([view.status, view.named.accession, view.named.sourceShort, view.named.releaseWords, view.otherHit], ['curated_match', 'BGC0000355.5', 'KnownClusterBlast', 'MIBiG 4.0', null]);
    const five = bgcKnownCluster(bgc('gliotoxin_5'), R5);
    assert.deepStrictEqual([five.named.accession, five.named.sourceShort, five.named.releaseWords, five.otherHit], ['BGC0003307.1', 'KnownClusterBlast', 'MIBiG 5.0rc1 (pre-release)', null]);
    // the same entry under another version suffix is one reference
    const swapped = bgc('kcb_chosen_4');
    swapped.mibig_top_hit.accession = 'BGC0000355.9';
    assert.strictEqual(bgcKnownCluster(swapped, R4).otherHit, null);
  });

  it('an analogue that is none_eligible or not_assessed changes no status and is added to the wording', () => {
    const weak = bgcKnownCluster(bgc('weak_4'), R4);
    assert.deepStrictEqual([weak.status, weak.named, weak.otherHit], ['weak_similarity', null, null]);
    assert.strictEqual(weak.status, knownCluster(bgc('weak_4'), R4).status);
    assert.match(weak.wording, /names nothing\. Absence of a match is not evidence of novelty: .* BGC Annotate judged 3 MIBiG references from KnownClusterBlast and the fungal MIBiG entries/);
    const none = bgc('no_hit_4');
    none.funbgcs_similar_bgc = null;
    const view = bgcKnownCluster(none, R4);
    assert.strictEqual(view.status, 'no_reference_match');
    assert.match(view.wording, /^No qualifying match in MIBiG 4\.0 or FunBGCs\. Absence of a match is not evidence of novelty/);
    assert.match(view.wording, /BGC Annotate judged 1 MIBiG reference from /);
    const unassessed = bgc('weak_4');
    unassessed.annotation.mibig_analogue = { ...unassessed.annotation.mibig_analogue, status: 'not_assessed', sources: { knownclusterblast: false, reference_homology: false } };
    assert.match(bgcKnownCluster(unassessed, R4).wording, /BGC Annotate assessed no MIBiG analogue/);
    noNovelty(view.wording);
  });

  it('a dataset with no analogue renders as T503 had it: no summary, a summary from before the analogue, a run with no annotator', () => {
    for (const name of ['gliotoxin_4', 'entry_no_hit_4', 'entry_over_hit_4', 'kcb_chosen_4', 'weak_4', 'no_hit_4']) {
      for (const made of [withoutSummary(name), withoutAnalogue(name)]) {
        const view = bgcKnownCluster(made, R4);
        const hit = knownCluster(made, R4);
        assert.deepStrictEqual([view.status, view.word, view.otherHit], [hit.status, hit.word, null], name);
        assert.strictEqual(view.wording, hit.wording, name);
        assert.strictEqual(view.analogue === null || view.analogue.state === 'not_recorded', true, name);
      }
    }
    const noAnnotator = bgc('gliotoxin_4');
    noAnnotator.annotation.tools_run = [];
    assert.strictEqual(bgcKnownCluster(noAnnotator, R4).status, 'weak_similarity');
  });

  it('a curated match of the consolidation alone is named by KnownClusterBlast, with the release the hit records', () => {
    const view = bgcKnownCluster(withoutSummary('kcb_chosen_4'), R4);
    assert.deepStrictEqual([view.status, view.named.via, view.named.accession, view.named.sourceShort, view.named.releaseWords, view.named.name], ['curated_match', 'consolidation', 'BGC0000355.5', 'KnownClusterBlast', 'MIBiG 4.0', 'fumiquinazoline A/fumiquinazoline C/fumiquinazoline D']);
    const five = bgcKnownCluster(withoutSummary('gliotoxin_5'), R5);
    assert.strictEqual(five.named.releaseWords, 'MIBiG 5.0rc1 (pre-release)');
    assert.strictEqual(bgcKnownCluster(withoutSummary('weak_4'), R4).named, null);
  });

  it('counts the BGCs by what they say: a chosen analogue is a curated match', () => {
    const names = ['gliotoxin_4', 'entry_no_hit_4', 'entry_over_hit_4', 'kcb_chosen_4', 'weak_4', 'no_hit_4'];
    const withIt = knownClusterCounts(names.map(bgc), R4);
    const without = knownClusterCounts(names.map(withoutSummary), R4);
    assert.deepStrictEqual(without, { curated_match: 2, weak_similarity: 2, no_reference_match: 0, funbgcs_entry_only: 2, not_assessed: 0, not_recorded: 0 });
    assert.deepStrictEqual(withIt, { curated_match: 4, weak_similarity: 1, no_reference_match: 0, funbgcs_entry_only: 1, not_assessed: 0, not_recorded: 0 });
  });
});

describe('An entry of FunBGCs as the analogue (T598): the source and the release are FunBGCs\', never KnownClusterBlast\'s or MIBiG\'s', () => {
  it('the three sources the helper words are the three the model names, each in its own words', () => {
    assert.deepStrictEqual([...MIBIG_ANALOGUE_SOURCES], ['knownclusterblast', 'reference_homology', 'funbgcs_entry']);
    assert.deepStrictEqual(MIBIG_ANALOGUE_SOURCE_WORDS.funbgcs_entry, { long: "BGC Annotate's similarity to the FunBGCs entries (reference_homology)", short: 'FunBGCs entries (reference_homology)', plain: 'the FunBGCs entries' });
    for (const source of MIBIG_ANALOGUE_SOURCES) for (const words of Object.values(MIBIG_ANALOGUE_SOURCE_WORDS[source])) assert.ok(words.length > 0);
  });

  it('the fumisoquin BGC of Af293 is named by FBGC00189: 7 of its 7 genes, the entry of the genome\'s own record, at FunBGCs\' own release', () => {
    const view = mibigAnalogue(fb('fumisoquin_funbgcs'));
    assert.strictEqual(view.state, 'chosen');
    const a = view.analogue;
    assert.deepStrictEqual(
      [a.accession, a.source, a.sourceShort, a.releaseWords, a.preRelease, a.oneToOne, a.referenceGenes, a.matchedGenes, a.onFloor, a.sameStrainOrSpecies],
      ['FBGC00189', 'funbgcs_entry', 'FunBGCs entries (reference_homology)', 'FunBGCs 2026-10-02+654b43f', false, 100, 7, 7, false, true]
    );
    assert.match(view.note, /^BGC Annotate names fumisoquin C \(Aspergillus fumigatus Af293\) \(FBGC00189\): 7 of the reference's 7 genes matched one-to-one \(100 %\); BGC Annotate's similarity to the FunBGCs entries \(reference_homology\), FunBGCs 2026-10-02\+654b43f\./);
    assert.match(view.note, /The entry is of the same strain or species as this genome\./);
    assert.match(view.note, /This is similarity of gene content, not an identification of the cluster\.$/);
    assert.doesNotMatch(view.note, /MIBiG|KnownClusterBlast/);
    noNovelty(view.note);
  });

  it('makes the BGC a curated match named by the entry, with KnownClusterBlast\'s weak top hit kept beside it as evidence', () => {
    const known = bgcKnownCluster(fb('fumisoquin_funbgcs'), R5);
    assert.deepStrictEqual([known.status, known.word], ['curated_match', 'Curated match']);
    assert.deepStrictEqual(
      [known.named.via, known.named.sourceId, known.named.accession, known.named.sourceShort, known.named.releaseWords, known.named.oneToOne, known.named.name],
      ['bgc_annotate', 'funbgcs_entry', 'FBGC00189', 'FunBGCs entries (reference_homology)', 'FunBGCs 2026-10-02+654b43f', 100, 'fumisoquin C (Aspergillus fumigatus Af293)']
    );
    assert.deepStrictEqual(known.otherHit, { accession: 'BGC0001621.4', word: 'Weak similarity', mayName: false });
    assert.match(known.wording, /The consolidation's top KnownClusterBlast hit, BGC0001621\.4, is weak similarity: it may not name this BGC and is kept as evidence\./);
    noNovelty(known.wording);
  });

  it('a BGC that KnownClusterBlast names keeps that source; the FunBGCs entry that also qualifies is an alternative in its own words', () => {
    const view = mibigAnalogue(fb('gliotoxin_kcb_with_funbgcs_alternatives'));
    assert.strictEqual(view.analogue.source, 'knownclusterblast');
    const entry = view.alternatives.find((a) => a.source === 'funbgcs_entry');
    assert.deepStrictEqual([entry.accession, entry.sourceShort, entry.releaseWords, entry.oneToOne, entry.referenceGenes], ['FBGC00058', 'FunBGCs entries (reference_homology)', 'FunBGCs 2026-10-02+654b43f', 100, 12]);
    assert.match(entry.words, /; BGC Annotate's similarity to the FunBGCs entries \(reference_homology\), FunBGCs 2026-10-02\+654b43f\.$/);
  });

  it('counts the curated matches by the source that names them', () => {
    const names = ['fumisoquin_funbgcs', 'gliotoxin_kcb_with_funbgcs_alternatives', 'terpene_part_mibig_with_funbgcs_judged', 'weak_three_sources'];
    assert.deepStrictEqual(curatedMatchSources(names.map(fb), R5), { funbgcs_entry: 1, knownclusterblast: 1, reference_homology: 1 });
    assert.deepStrictEqual(curatedMatchSources(names.map((name) => { const b = fb(name); delete b.annotation; return b; }), R5), { knownclusterblast: 1 }); // the consolidation alone: only the hit that may name a BGC
    assert.deepStrictEqual(curatedMatchSources([], R5), {});
  });

  it('says "curated references" and names the three sources when none may name the BGC, and the entries below the floor of both searches', () => {
    const view = mibigAnalogue(fb('weak_three_sources'));
    assert.strictEqual(view.state, 'none_eligible');
    assert.deepStrictEqual([view.judged, view.belowFloor], [0, 55]);
    assert.match(view.note, /^BGC Annotate judged 0 curated references from KnownClusterBlast, the fungal MIBiG entries and the FunBGCs entries against this cluster's genes, and none may name it/);
    assert.match(view.note, /55 more entries matched too few of the cluster's genes to be judged\.$/);
    noNovelty(view.note);
    // the two-source record of a summary written before T598 keeps its words: it says nothing of FunBGCs
    const before = bgc('weak_4');
    assert.match(mibigAnalogue(before).note, /^BGC Annotate judged 3 MIBiG references from KnownClusterBlast and the fungal MIBiG entries against/);
    assert.strictEqual(Object.keys(before.annotation.mibig_analogue.sources).length, 2);
  });

  it('a summary that names FunBGCs and assessed nothing says none of the three sources ran; an older one says what it said', () => {
    const none = fb('weak_three_sources');
    none.annotation.mibig_analogue = { ...none.annotation.mibig_analogue, status: 'not_assessed', sources: { knownclusterblast: false, reference_homology: false, funbgcs_entry: false }, judged: { knownclusterblast: 0, reference_homology: 0, funbgcs_entry: 0 }, eligible: { knownclusterblast: 0, reference_homology: 0, funbgcs_entry: 0 }, judged_below_floor: null, known_cluster: null };
    assert.strictEqual(mibigAnalogue(none).note, 'BGC Annotate assessed no curated analogue for this cluster: none of KnownClusterBlast, the similarity to the fungal MIBiG entries and the similarity to the FunBGCs entries ran in its run.');
  });

  it('words a release by its source: FunBGCs\' snapshot is not a MIBiG release, and a MIBiG release is unchanged', () => {
    assert.strictEqual(analogueReleaseWords('funbgcs_entry', '2026-10-02+654b43f', 'final'), 'FunBGCs 2026-10-02+654b43f');
    assert.strictEqual(analogueReleaseWords('funbgcs_entry', '2026-10-02+654b43f', 'pre-release'), 'FunBGCs 2026-10-02+654b43f (pre-release)');
    assert.strictEqual(analogueReleaseWords('funbgcs_entry', null, null), 'FunBGCs (release not recorded)');
    for (const source of ['knownclusterblast', 'reference_homology', 'future_source', null]) {
      assert.strictEqual(analogueReleaseWords(source, '5.0rc1 (pre-release)', 'pre-release'), mibigReleaseWords('5.0rc1 (pre-release)', 'pre-release'));
    }
  });
});

describe('The readers can fail: mutated copies of utils/annotationRecord.ts and utils/knownCluster.ts disagree with the checks (T524)', () => {
  const utils = path.join(here, '..', 'utils');
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-analogue-'));
  after(() => fs.rmSync(root, { recursive: true, force: true }));
  const files = new Set();
  const pending = ['knownCluster.ts'];
  while (pending.length > 0) {
    const file = pending.pop();
    if (files.has(file)) continue;
    files.add(file);
    for (const m of fs.readFileSync(path.join(utils, file), 'utf-8').matchAll(/from '\.\/([\w-]+\.ts)'/g)) pending.push(m[1]);
  }
  let n = 0;
  const load = async (file, from, to) => {
    const dir = path.join(root, `m${n++}`);
    fs.mkdirSync(dir);
    for (const f of files) fs.copyFileSync(path.join(utils, f), path.join(dir, f));
    const source = fs.readFileSync(path.join(utils, file), 'utf-8');
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/${file} no longer has this shape)`);
    fs.writeFileSync(path.join(dir, file), source.replace(from, to));
    return import(pathToFileURL(path.join(dir, 'knownCluster.ts')).href);
  };
  const checks = (m) => {
    const wrong = [];
    const expect = (label, got, want) => {
      if (JSON.stringify(got) !== JSON.stringify(want)) wrong.push(`${label}: ${JSON.stringify(got)} instead of ${JSON.stringify(want)}`);
    };
    const gl = m.bgcKnownCluster(bgc('gliotoxin_4'), R4);
    expect('a chosen analogue makes the BGC a curated match', gl.status, 'curated_match');
    expect('it is named by the entry', [gl.named.via, gl.named.accession, gl.named.sourceShort, gl.named.releaseWords], ['bgc_annotate', 'BGC0003307', 'Fungal MIBiG entries (reference_homology)', 'MIBiG 5.0rc1 (pre-release)']);
    expect('the same strain or species is kept', gl.named.sameStrainOrSpecies, true);
    expect('the weak top hit stays beside it as evidence', gl.otherHit, { accession: 'BGC0002272.2', word: 'Weak similarity', mayName: false });
    expect('the wording says the hit may not name the BGC', gl.wording.includes('it may not name this BGC and is kept as evidence'), true);
    expect('an analogue with 5 alternatives says so', gl.wording.includes('5 other references also qualify'), true);
    expect('a KnownClusterBlast analogue says its release', m.bgcKnownCluster(bgc('kcb_chosen_4'), R4).named.releaseWords, 'MIBiG 4.0');
    expect('the same reference is not the other hit', m.bgcKnownCluster(bgc('kcb_chosen_4'), R4).otherHit, null);
    expect('a version suffix does not make two references', (() => { const b = bgc('kcb_chosen_4'); b.mibig_top_hit.accession = 'BGC0000355.9'; return m.bgcKnownCluster(b, R4).otherHit; })(), null);
    expect('a skipped search does not hide the analogue', m.bgcKnownCluster(bgc('entry_no_hit_4'), SKIPPED).status, 'curated_match');
    expect('a none_eligible analogue changes no status', m.bgcKnownCluster(bgc('weak_4'), R4).status, 'weak_similarity');
    expect('a none_eligible analogue is said', m.bgcKnownCluster(bgc('weak_4'), R4).wording.includes('BGC Annotate judged 3 MIBiG references from KnownClusterBlast and the fungal MIBiG entries'), true);
    expect('no summary, no analogue words', m.bgcKnownCluster(withoutSummary('weak_4'), R4).wording, m.knownCluster(withoutSummary('weak_4'), R4).wording);
    expect('a consolidation naming says the release of the hit, not the report\'s', m.bgcKnownCluster(withoutSummary('kcb_chosen_4'), R5).named.releaseWords, 'MIBiG 4.0');
    expect('the counts read the BGC level', m.knownClusterCounts([bgc('gliotoxin_4'), bgc('weak_4')], R4).curated_match, 1);
    const view = m.bgcKnownCluster(bgc('gliotoxin_5'), R5);
    expect('the 5.0rc1 KnownClusterBlast release', view.named.releaseWords, 'MIBiG 5.0rc1 (pre-release)');
    return wrong;
  };
  it('is clean when unmutated', async () => {
    assert.deepStrictEqual(checks(await load('knownCluster.ts', 'export const KNOWN_CLUSTER_NOTE', 'export const KNOWN_CLUSTER_NOTE')), []);
  });
  const MUTANTS = [
    ['a chosen analogue does not make the BGC a curated match', 'knownCluster.ts', "if (analogue?.state === 'chosen') {", "if (false) {"],
    ['an analogue that is none_eligible makes the BGC a curated match', 'knownCluster.ts', "if (analogue?.state === 'chosen') {", "if (analogue !== null) {"],
    ['the top hit is not kept beside the analogue', 'knownCluster.ts', "bareAccession(hit.accession) !== bareAccession(chosen.accession)\n        ? { accession: hit.accession, word: hit.word, mayName: hit.mayName }\n        : null;", "false\n        ? { accession: hit.accession, word: hit.word, mayName: hit.mayName }\n        : null;"],
    ['two spellings of one accession are two references', 'knownCluster.ts', 'bareAccession(hit.accession) !== bareAccession(chosen.accession)', 'hit.accession !== chosen.accession'],
    ['the hit is not said to be unable to name the BGC', 'knownCluster.ts', "${other.mayName ? '' : ': it may not name this BGC and is kept as evidence'}", "${''}"],
    ['the analogue that is none_eligible is not said', 'knownCluster.ts', "analogue.state === 'none_eligible' || analogue.state === 'not_assessed'", "analogue.state === 'not_assessed'"],
    ['the counts read the top hit alone', 'knownCluster.ts', 'counts[bgcKnownCluster(bgc, context).status] += 1;', 'counts[knownCluster(bgc, context).status] += 1;'],
    ['the release of a consolidation naming is the search\'s, not the hit\'s', 'knownCluster.ts', 'mibigReleaseWords(hit.hit?.data_version ?? context.release ?? null, null)', 'mibigReleaseWords(context.release ?? null, null)'],
    ['a naming forgets the entry is of the same strain', 'knownCluster.ts', 'sameStrainOrSpecies: chosen.sameStrainOrSpecies,', 'sameStrainOrSpecies: null,'],
    ['the source of the naming is always KnownClusterBlast', 'knownCluster.ts', 'sourceShort: chosen.sourceShort,\n        sourceLong: chosen.sourceLong,', 'sourceShort: MIBIG_ANALOGUE_SOURCE_WORDS.knownclusterblast.short,\n        sourceLong: chosen.sourceLong,'],
    ['a pre-release is not said where the record says it in the status alone', 'annotationRecord.ts', "releaseStatus === 'pre-release' && !/pre-release/i.test(release) ? `MIBiG ${release} (pre-release)` : `MIBiG ${release}`", '`MIBiG ${release}`'],
    ['the release a source records is dropped', 'annotationRecord.ts', "const releaseWords = analogueReleaseWords(source, release, status);", "const releaseWords = 'MIBiG 4.0';"],
    ['the same strain or species is not read', 'annotationRecord.ts', "sameStrainOrSpecies: typeof raw.non_independent === 'boolean' ? raw.non_independent : null,", 'sameStrainOrSpecies: null,'],
    ['the alternatives are dropped', 'annotationRecord.ts', "const alternatives = (Array.isArray(raw.alternatives) ? raw.alternatives : [])", "const alternatives = ([] as unknown[])"],
    ['a summary of a run with no annotator has an analogue', 'annotationRecord.ts', 'if (!isObject(summary) || strings(summary.tools_run).length === 0) return null;', 'if (!isObject(summary)) return null;'],
    ['a summary from before the analogue is "not assessed"', 'annotationRecord.ts', "if (!isObject(raw)) return { state: 'not_recorded', note: MIBIG_ANALOGUE_NOT_RECORDED };", "if (!isObject(raw)) return { state: 'not_assessed', note: MIBIG_ANALOGUE_NOT_ASSESSED };"],
    ['the entries below the floor are not counted', 'annotationRecord.ts', "      ? Object.values(raw.judged_below_floor).reduce<number>((sum, n) => sum + (count(n) ?? 0), 0)\n      : null;", '      ? 0\n      : null;'],
    ['a source the helper does not know is called KnownClusterBlast', 'annotationRecord.ts', ': { long: source, short: source, plain: source };', ": { long: 'KnownClusterBlast', short: 'KnownClusterBlast', plain: 'KnownClusterBlast' };"],
    ['the one-to-one share is not read', 'annotationRecord.ts', "const oneToOne = count(raw.similarity_one_to_one);", 'const oneToOne = null as number | null;'],
    ['a FunBGCs release is worded as a MIBiG release (T598)', 'annotationRecord.ts', "if (source !== 'funbgcs_entry') return mibigReleaseWords(release, releaseStatus);", 'return mibigReleaseWords(release, releaseStatus);'],
    ['the FunBGCs source is worded as KnownClusterBlast (T598)', 'annotationRecord.ts', "short: 'FunBGCs entries (reference_homology)',", "short: 'KnownClusterBlast',"],
    ['the source that names a BGC is not kept (T598)', 'knownCluster.ts', 'sourceId: chosen.source,', "sourceId: 'knownclusterblast',"],
    ['a summary that names FunBGCs is worded as a MIBiG one (T598)', 'annotationRecord.ts', "const kind = namesFunbgcs(raw) ? 'curated' : 'MIBiG';", "const kind = 'MIBiG';"],
    ['the three sources that ran are listed as two (T598)', 'annotationRecord.ts', "from ${joinWords(ran)}", "from ${ran.join(' and ')}"],
  ];
  const detect = (m) => {
    try {
      return detectChecks(m);
    } catch (error) {
      return [`threw: ${error.message}`]; // a mutant the checks cannot even read is a mutant they notice
    }
  };
  const detectChecks = (m) => {
    const wrong = checks(m);
    const probe = m.bgcKnownCluster(bgc('gliotoxin_4'), R4).analogue;
    const view = (name) => m.bgcKnownCluster(bgc(name), R4);
    const entries = [];
    entries.push(['alternatives', probe.alternatives?.length ?? null, 5]);
    entries.push(['none_eligible below floor', view('weak_4').wording.includes('26 more entries matched too few'), true]);
    entries.push(['a summary of a run with no annotator is no analogue', (() => { const b = bgc('gliotoxin_4'); b.annotation.tools_run = []; return m.bgcKnownCluster(b, R4).status; })(), 'weak_similarity']);
    entries.push(['a summary before the analogue', (() => { const v = m.bgcKnownCluster(withoutAnalogue('gliotoxin_4'), R4).analogue; return v && v.state; })(), 'not_recorded']);
    entries.push(['pre-release by status alone', (() => { const b = bgc('gliotoxin_4'); b.annotation.mibig_analogue.analogue.release = '5.0rc1'; b.annotation.mibig_analogue.analogue.release_status = 'pre-release'; return m.bgcKnownCluster(b, R4).named.releaseWords; })(), 'MIBiG 5.0rc1 (pre-release)']);
    entries.push(['unknown source is as recorded', (() => { const b = bgc('gliotoxin_4'); b.annotation.mibig_analogue.analogue.source = 'future_source'; return m.bgcKnownCluster(b, R4).named.sourceShort; })(), 'future_source']);
    entries.push(['the share is read', m.bgcKnownCluster(bgc('gliotoxin_4'), R4).named.oneToOne, 100]);
    const funbgcs = m.bgcKnownCluster(fb('fumisoquin_funbgcs'), R5).named;
    entries.push(['a FunBGCs release is its own', funbgcs.releaseWords, 'FunBGCs 2026-10-02+654b43f']);
    entries.push(['a FunBGCs source is its own', [funbgcs.sourceShort, funbgcs.sourceId], ['FunBGCs entries (reference_homology)', 'funbgcs_entry']]);
    entries.push(['a summary that names FunBGCs says curated references', m.bgcKnownCluster(fb('weak_three_sources'), R5).wording.includes('judged 0 curated references from KnownClusterBlast, the fungal MIBiG entries and the FunBGCs entries'), true]);
    for (const [label, got, want] of entries) if (JSON.stringify(got) !== JSON.stringify(want)) wrong.push(`${label}: ${JSON.stringify(got)} instead of ${JSON.stringify(want)}`);
    return wrong;
  };
  it('is clean when unmutated, on every check', async () => {
    assert.deepStrictEqual(detect(await load('knownCluster.ts', 'export const KNOWN_CLUSTER_NOTE', 'export const KNOWN_CLUSTER_NOTE')), []);
  });
  for (const [name, file, from, to] of MUTANTS) {
    it(`fails when ${name}`, async () => {
      assert.notDeepStrictEqual(detect(await load(file, from, to)), [], 'the checks must disagree with this mutant');
    });
  }
});
