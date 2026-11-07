/**
 * BGC Annotate's curated match in the web (T600): S1 `same_cluster` to S4 `weak`, the consolidated record of a locus with both databases' accounts, and `known_cluster` following the label.
 *
 * `utils/annotationRecord.ts` `curatedMatch()` is the ONE reader of `annotation.curated_match` and `annotation.curated_match_lookup`; `utils/knownCluster.ts` `bgcKnownCluster()` makes the
 * BGC's status follow the label where the lookup happened. This file checks them against REAL records (`curatedMatch.records.json`, built by
 * `tests/fixtures/curated_match/build_web_records.py` from a copy of the NC_007199.1 tree of Af293 chromosome 6 whose BGC Annotate run was re-derived on the T600 branch from its cached rows,
 * no search and no tool), against records DERIVED from them (a lookup that did not happen, a summary written before the card, a run with no annotator), against the producer's own words
 * (`models.py`, `bgc_annotate/curated_match.py`: every flag and check the producer can write has words here) and against mutants of the two modules.
 */
import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import { ANNOTATORS, BGC_LEVEL_ANNOTATORS, CURATED_CHECK_WORDS, CURATED_FLAG_WORDS, CURATED_LABEL_WORDS, CURATED_MATCH_NOT_RECORDED, bgcAnnotation, curatedMatch } from '../utils/annotationRecord.ts';
import { bgcKnownCluster } from '../utils/knownCluster.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const repo = path.resolve(here, '..', '..', '..');
const records = JSON.parse(fs.readFileSync(path.join(here, 'curatedMatch.records.json'), 'utf-8')).records;
const clone = (value) => JSON.parse(JSON.stringify(value));
const R5 = { search: 'completed', reason: null, release: '5.0rc1 (pre-release)' };
const bgc = (name) => clone(records[name]);
const models = fs.readFileSync(path.join(repo, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
const producer = fs.readFileSync(path.join(repo, 'src', 'funsuite_bgc_np', 'bgc_annotate', 'curated_match.py'), 'utf-8');

describe('The curated match is read from real records and worded as recorded (T600)', () => {
  it('a locus both databases hold is ONE record, S1 from both, with each database\'s account', () => {
    const view = curatedMatch(bgc('gliotoxin_both_sources_s1'));
    assert.strictEqual(view.state, 'matched');
    assert.strictEqual(view.label, 'S1');
    assert.strictEqual(view.knownCluster, 'curated_match');
    const best = view.best;
    assert.deepStrictEqual([best.recordId, best.mibig, best.funbgcs, best.label, best.deciderSource], ['BGC0003307+FBGC00058', 'BGC0003307', 'FBGC00058', 'S1', 'mibig']);
    assert.strictEqual(best.labelSourceWords, 'both databases give it');
    assert.deepStrictEqual(best.sources.map((s) => [s.source, s.accession, s.label, s.decides]), [['mibig', 'BGC0003307', 'S1', true], ['funbgcs', 'FBGC00058', 'S1', true]]);
    assert.ok(best.sources[0].matchWords.startsWith('12 of 12 reference genes matched one-to-one (100 %), mean identity 99 %'));
    assert.match(best.sources[0].taxonWords, /same strain/);
    assert.match(best.sources[1].taxonWords, /same species/);
    assert.strictEqual(best.sources[0].missingWords, null);
    assert.deepStrictEqual(best.compounds.map((c) => c.name), ['gliotoxin']);
    assert.deepStrictEqual(best.flags.map((f) => f.id), ['non_independent', 'retired_entry_corroborates']);
    assert.strictEqual(best.sameStrainOrSpecies, true);
    assert.deepStrictEqual(view.countsByLabel.map((c) => [c.label, c.count]), [['S1', 1], ['S2', 0], ['S3', 7], ['S4', 20]]);
    assert.ok(view.note.includes('not an identification of the cluster'));
    assert.ok(!/novel/i.test(view.note));
  });

  it('the order of the pairs is said where the database has positions, and said not to be there where it has none', () => {
    const both = curatedMatch(bgc('gliotoxin_both_sources_s1')).best.sources;
    assert.match(both[0].orderWords, /gene order kept: \|Kendall tau\| 1\.00 in 1 block/); // KnownClusterBlast's pairs of BGC0003307
    assert.match(both[1].orderWords, /gene order kept: \|Kendall tau\| 1\.00/);
    const terpene = curatedMatch(bgc('terpene_part_s3')).best.sources;
    assert.match(terpene[0].orderWords, /no gene order available for this source/); // a MIBiG entry with no KnownClusterBlast hit
    assert.match(terpene[1].orderWords, /no gene order judged \(/); // two positioned pairs: below the three the order metrics need
  });

  it('a locus only FunBGCs holds is S1 from FunBGCs alone, and the MIBiG hit that is no curated match stays weak beside it', () => {
    const view = curatedMatch(bgc('fumisoquin_funbgcs_only_s1'));
    assert.strictEqual(view.label, 'S1');
    assert.deepStrictEqual([view.best.mibig, view.best.funbgcs, view.best.labelSourceWords, view.best.deciderSource], [null, 'FBGC00189', 'FunBGCs gives it', 'funbgcs']);
    assert.match(view.best.releaseWords, /^FunBGCs 2026-10-02\+654b43f$/);
    assert.deepStrictEqual(view.others.map((o) => [o.recordId, o.label]), [['BGC0001621+FBGC00190', 'S4']]); // imizoquin, the KnownClusterBlast hit that may not name the BGC
  });

  it('the terpene part of the gliotoxin locus is S3 terpestacin and not gliotoxin, with the checks it missed', () => {
    const view = curatedMatch(bgc('terpene_part_s3'));
    assert.strictEqual(view.label, 'S3');
    assert.strictEqual(view.knownCluster, 'weak_similarity');
    assert.strictEqual(view.best.mibig, 'BGC0002245');
    for (const id of [view.best.recordId, ...view.others.map((o) => o.recordId)]) assert.ok(!id.includes('BGC0003307') && !id.includes('FBGC00058'), id);
    const mibig = view.best.sources[0];
    assert.strictEqual(mibig.label, 'S3');
    assert.ok(mibig.whyNotBetter.includes(CURATED_CHECK_WORDS.reference_coverage));
    assert.ok(mibig.whyNotBetter.includes(CURATED_CHECK_WORDS.taxon_relation));
    assert.deepStrictEqual(mibig.missing.map((g) => g.role), ['unknown', 'unknown']);
    assert.strictEqual(mibig.missingWords, '2 unknown');
  });

  it('a BGC no entry paired two genes of was searched: no record, and never a claim of novelty', () => {
    const view = curatedMatch(bgc('no_entry_pairs_two_genes'));
    assert.strictEqual(view.state, 'no_record');
    assert.ok(['weak_similarity', 'no_reference_match'].includes(view.knownCluster));
    assert.match(view.note, /none paired two of them/);
    assert.match(view.note, /not a novelty claim/);
  });

  it('the BGC Annotate view of the summary carries it', () => {
    const view = bgcAnnotation(bgc('gliotoxin_both_sources_s1'));
    assert.strictEqual(view.state, 'annotated');
    assert.strictEqual(view.summary.curatedMatch.state, 'matched');
  });
});

describe('What is not there is said, never filled in (T600)', () => {
  it('a lookup that did not happen says why and is never "no match"', () => {
    const b = bgc('gliotoxin_both_sources_s1');
    b.annotation.curated_match_lookup = { ...b.annotation.curated_match_lookup, state: 'not_searched', reason: 'reference_homology made no MIBiG or FunBGCs entry rows in this run' };
    b.annotation.curated_match = null;
    const view = curatedMatch(b);
    assert.strictEqual(view.state, 'not_searched');
    assert.match(view.note, /did not look for curated matches for this cluster: reference_homology made no MIBiG or FunBGCs entry rows/);
    assert.doesNotMatch(view.note, /no reference match|novel/i);
    const status = bgcKnownCluster(b, R5);
    assert.notStrictEqual(status.status, 'no_reference_match'); // the status falls back to what the consolidation says, never to a statement the lookup did not make
  });

  it('a summary written before the card says nothing of curated matches', () => {
    const b = bgc('gliotoxin_both_sources_s1');
    delete b.annotation.curated_match;
    delete b.annotation.curated_match_lookup;
    assert.deepStrictEqual(curatedMatch(b), { state: 'not_recorded', note: CURATED_MATCH_NOT_RECORDED });
    assert.strictEqual(bgcAnnotation(b).summary.curatedMatch.state, 'not_recorded');
    const analogue = bgcKnownCluster(b, R5);
    assert.strictEqual(analogue.status, 'curated_match'); // the analogue of T480 and T598 names it, as before the card
  });

  it('a run with no annotator, or no summary, has no curated match to read', () => {
    const none = bgc('gliotoxin_both_sources_s1');
    none.annotation.tools_run = [];
    assert.strictEqual(curatedMatch(none), null);
    assert.strictEqual(curatedMatch({ annotation: null }), null);
    assert.strictEqual(curatedMatch(undefined), null);
  });

  it('a lookup that searched but whose record is missing is not recorded, not an empty match', () => {
    const b = bgc('gliotoxin_both_sources_s1');
    b.annotation.curated_match = null;
    assert.strictEqual(curatedMatch(b).state, 'not_recorded');
  });
});

describe('known_cluster follows the label (T600, T503)', () => {
  it('S1 is a curated match named by the record, with the source, the release and the share of the reference', () => {
    const status = bgcKnownCluster(bgc('gliotoxin_both_sources_s1'), R5);
    assert.strictEqual(status.status, 'curated_match');
    assert.deepStrictEqual([status.named.via, status.named.accession, status.named.sourceShort, status.named.sourceId, status.named.releaseWords, status.named.oneToOne, status.named.sameStrainOrSpecies], ['bgc_annotate', 'BGC0003307', 'S1 same cluster', 'reference_homology', 'MIBiG 5.0rc1 (pre-release)', 100, true]);
    assert.strictEqual(status.named.name, 'gliotoxin');
    // the analogue of T480 and T598 and the consolidation's top hit stay beside it, unchanged
    assert.strictEqual(status.analogue.state, 'chosen');
    assert.ok(status.hit.hit !== null);
  });

  it('FunBGCs alone names a BGC as FunBGCs, never as MIBiG or KnownClusterBlast', () => {
    const status = bgcKnownCluster(bgc('fumisoquin_funbgcs_only_s1'), R5);
    assert.strictEqual(status.status, 'curated_match');
    assert.deepStrictEqual([status.named.sourceId, status.named.accession, status.named.releaseWords], ['funbgcs_entry', 'FBGC00189', 'FunBGCs 2026-10-02+654b43f']);
  });

  it('S3 is weak similarity and names nothing', () => {
    const status = bgcKnownCluster(bgc('terpene_part_s3'), R5);
    assert.strictEqual(status.status, 'weak_similarity');
    assert.strictEqual(status.named, null);
    assert.match(status.wording, /related partial/);
  });

  it('every label maps to the status the producer writes, whatever the consolidation says', () => {
    for (const [label, known, want] of [['S1', 'curated_match', 'curated_match'], ['S2', 'curated_match', 'curated_match'], ['S3', 'weak_similarity', 'weak_similarity'], ['S4', 'weak_similarity', 'weak_similarity']]) {
      const b = bgc('terpene_part_s3');
      b.annotation.curated_match.label = label;
      b.annotation.curated_match.label_name = CURATED_LABEL_WORDS[label].name;
      b.annotation.curated_match.best.label = label;
      b.annotation.curated_match.best.label_name = CURATED_LABEL_WORDS[label].name;
      b.annotation.curated_match.known_cluster = known;
      assert.strictEqual(bgcKnownCluster(b, R5).status, want, label);
    }
  });
});

describe('A supercluster FunBGCs entry is worded by what the decision did to it (T750)', () => {
  const entry = (supercluster) => {
    const b = bgc('gliotoxin_both_sources_s1');
    b.annotation.curated_match.best.source_records[1].supercluster = supercluster;
    return curatedMatch(b).best.sources[1].supercluster;
  };
  const base = { reason: 'crosswalk_overlaps_several_mibig_entries', mibig_entries: ['BGC0001037', 'BGC0001067'], max_label: 'S3', sub_span_orders: [1, 15] };

  it('a part says which MIBiG entry it was cut along and that no cap applies', () => {
    const words = entry({ ...base, max_label: null, split: { state: 'part', mibig_entry: 'BGC0001067', mibig_entries: base.mibig_entries, pairs: 14 } });
    assert.strictEqual(words, 'a part of a supercluster: the genes of FBGC00058 that pair with BGC0001067 (the crosswalk puts the entry at the locus of BGC0001037 and BGC0001067); judged as a reference of its own, with no cap');
    assert.ok(!/at most S3/.test(words));
  });

  it('a remainder and an entry that could not be cut say the producer\'s reason and the cap', () => {
    const remainder = entry({ ...base, split: { state: 'remainder', reason: '4 genes of the entry are paired in this cluster and none of its MIBiG entries pairs them', pairs: 4 } });
    assert.strictEqual(remainder, 'a supercluster: 4 genes of the entry are paired in this cluster and none of its MIBiG entries pairs them; judged on the genes this cluster matches, at most S3');
    const named = entry({ reason: 'name_joins_several_compounds', max_label: 'S3', split: { state: 'not_split', reason: 'no MIBiG entry covers a compound of this entry' } });
    assert.strictEqual(named, 'a supercluster: its name joins several compounds; judged on the genes this cluster matches, at most S3 (no MIBiG entry covers a compound of this entry)');
    const crosswalk = entry({ ...base, split: { state: 'not_split', reason: 'none of the MIBiG entries pairs a gene of this cluster' } });
    assert.ok(crosswalk.startsWith('a supercluster: the crosswalk puts it at the locus of BGC0001037 and BGC0001067; judged on the genes this cluster matches, at most S3 (none of'));
  });

  it('a record written before T750 has no split and keeps the words it had', () => {
    assert.strictEqual(entry(base), 'a supercluster: the crosswalk puts it at the locus of BGC0001037 and BGC0001067; judged on the genes this cluster matches, at most S3');
    assert.strictEqual(entry({ reason: 'name_joins_several_compounds', max_label: 'S3' }), 'a supercluster: its name joins several compounds; judged on the genes this cluster matches, at most S3');
  });
});

describe('The words are the producer\'s (T600)', () => {
  it('the labels and their names are models.py\'s', () => {
    const names = Object.fromEntries([...models.match(/CURATED_MATCH_LABEL_NAMES = \{([^}]*)\}/)[1].matchAll(/"(S\d)": "(\w+)"/g)].map((m) => [m[1], m[2]]));
    assert.deepStrictEqual(Object.fromEntries(Object.entries(CURATED_LABEL_WORDS).map(([label, w]) => [label, w.name])), names);
  });

  it('every flag the producer can write has words here, and every flag with words is one the producer writes', () => {
    const written = [...producer.matchAll(/flags\.append\("(\w+)"\)/g)].map((m) => m[1]);
    assert.ok(written.length >= 8, 'the producer\'s flags were found');
    assert.deepStrictEqual([...new Set(written)].sort(), Object.keys(CURATED_FLAG_WORDS).sort());
  });

  it('every check a label can fail on has words here', () => {
    const labelOf = producer.slice(producer.indexOf('def label_of('), producer.indexOf('# Judging one source'));
    const written = [...new Set([...labelOf.matchAll(/\.append\("(\w+)"\)/g)].map((m) => m[1]))];
    assert.ok(written.length >= 9, 'the producer\'s checks were found');
    for (const check of written) assert.ok(check in CURATED_CHECK_WORDS, `${check} has words`);
    for (const word of ['backbone_identity_and_reference_coverage']) assert.ok(labelOf.includes(word));
  });

  it('curated_match is an annotator of the vocabulary that writes BGC-level rows, after the two it reads', () => {
    const vocab = fs.readFileSync(path.join(repo, 'src', 'funsuite_bgc_np', 'annotation_vocab.yaml'), 'utf-8');
    assert.ok(ANNOTATORS.includes('curated_match') && BGC_LEVEL_ANNOTATORS.includes('curated_match'));
    assert.ok(ANNOTATORS.indexOf('curated_match') > ANNOTATORS.indexOf('reference_homology') && ANNOTATORS.indexOf('curated_match') > ANNOTATORS.indexOf('context_ingest'));
    assert.match(vocab, /\n  curated_match:\n    scope: \[bgc\]/);
    assert.match(vocab, /\nversion: "1\.(2[1-9]|[3-9]\d)\.\d+"/); // 1.21.0 (T600) or later (T621: 1.22.0)
  });
});

describe('The reader can fail: mutated copies of utils/annotationRecord.ts and utils/knownCluster.ts disagree with the checks (T600)', () => {
  const utils = path.join(here, '..', 'utils');
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-curated-'));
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
    const a = await import(pathToFileURL(path.join(dir, 'annotationRecord.ts')).href);
    const k = await import(pathToFileURL(path.join(dir, 'knownCluster.ts')).href);
    return { ...a, ...k };
  };
  const checks = (m) => {
    const wrong = [];
    const expect = (label, got, want) => {
      if (JSON.stringify(got) !== JSON.stringify(want)) wrong.push(`${label}: ${JSON.stringify(got)} instead of ${JSON.stringify(want)}`);
    };
    const gl = m.curatedMatch(bgc('gliotoxin_both_sources_s1'));
    expect('the label', [gl.state, gl.label, gl.knownCluster], ['matched', 'S1', 'curated_match']);
    expect('the deciding source of a tie is MIBiG, listed first', gl.best.deciderSource, 'mibig');
    expect('both labels', gl.best.labelSourceWords, 'both databases give it');
    expect('the notes of a record are worded', gl.best.flags.map((f) => f.words.length > 20), [true, true]);
    expect('the counts', gl.countsByLabel.map((c) => c.count), [1, 0, 7, 20]);
    const fb = m.curatedMatch(bgc('fumisoquin_funbgcs_only_s1'));
    expect('FunBGCs decides alone', [fb.best.deciderSource, fb.best.releaseWords], ['funbgcs', 'FunBGCs 2026-10-02+654b43f']);
    const t = m.curatedMatch(bgc('terpene_part_s3'));
    expect('what S3 missed', t.best.sources[0].whyNotBetter.length > 0, true);
    expect('what S4 missed is read against S3', t.best.sources[1].whyNotBetter, [m.CURATED_CHECK_WORDS.backbone_identity_and_reference_coverage]);
    const none = m.curatedMatch(bgc('no_entry_pairs_two_genes'));
    expect('no record', none.state, 'no_record');
    for (const known of ['no_reference_match', 'weak_similarity']) {
      const b = bgc('no_entry_pairs_two_genes');
      b.annotation.curated_match.known_cluster = known;
      expect(`no record, ${known}`, m.curatedMatch(b).knownCluster, known);
    }
    const retired = bgc('gliotoxin_both_sources_s1');
    Object.assign(retired.annotation.curated_match.best.source_records[0], { decides: false, entry_status: 'retired', not_deciding_reason: 'retired' });
    expect('a retired first source does not decide', m.curatedMatch(retired).best.deciderSource, 'funbgcs');
    for (const [source, words] of [['mibig', 'MIBiG gives it'], ['funbgcs', 'FunBGCs gives it'], ['none', 'no entry of this locus decides (retired or pending entries never decide)']]) {
      const b = bgc('gliotoxin_both_sources_s1');
      b.annotation.curated_match.best.label_source = source;
      expect(`label source ${source}`, m.curatedMatch(b).best.labelSourceWords, words);
    }
    const ns = bgc('gliotoxin_both_sources_s1');
    ns.annotation.curated_match_lookup = { ...ns.annotation.curated_match_lookup, state: 'not_searched', reason: 'REASON' };
    ns.annotation.curated_match = null;
    expect('not searched', [m.curatedMatch(ns).state, m.curatedMatch(ns).reason], ['not_searched', 'REASON']);
    const old = bgc('gliotoxin_both_sources_s1');
    delete old.annotation.curated_match_lookup;
    delete old.annotation.curated_match;
    expect('before the card', m.curatedMatch(old).state, 'not_recorded');
    const s1 = m.bgcKnownCluster(bgc('gliotoxin_both_sources_s1'), R5);
    expect('S1 is a curated match named by the record', [s1.status, s1.named.sourceShort, s1.named.oneToOne], ['curated_match', 'S1 same cluster', 100]);
    expect('FunBGCs names as FunBGCs', m.bgcKnownCluster(bgc('fumisoquin_funbgcs_only_s1'), R5).named.sourceId, 'funbgcs_entry');
    const s3 = m.bgcKnownCluster(bgc('terpene_part_s3'), R5);
    expect('S3 is weak and names nothing', [s3.status, s3.named], ['weak_similarity', null]);
    const weakAsMatch = bgc('terpene_part_s3');
    weakAsMatch.annotation.curated_match.known_cluster = 'weak_similarity';
    expect('the status is the producer\'s, not a guess from the label alone', m.bgcKnownCluster(weakAsMatch, R5).status, 'weak_similarity');
    const nsStatus = m.bgcKnownCluster(ns, R5);
    expect('a lookup that did not happen is no statement', nsStatus.status !== 'no_reference_match' && nsStatus.wording.length > 0, true);
    return wrong;
  };
  it('is clean when unmutated', async () => {
    assert.deepStrictEqual(checks(await load('knownCluster.ts', 'export const KNOWN_CLUSTER_NOTE', 'export const KNOWN_CLUSTER_NOTE')), []);
  });
  const MUTANTS = [
    ['a lookup that did not happen is read as searched', 'annotationRecord.ts', "if (lookup.state !== 'searched') {", 'if (false) {'],
    ['a summary with no lookup is "not searched"', 'annotationRecord.ts', "if (!isObject(lookup)) return { state: 'not_recorded', note: CURATED_MATCH_NOT_RECORDED };", "if (!isObject(lookup)) return { state: 'not_searched', reason: 'x', note: 'x' };"],
    ['the recorded reason is replaced', 'annotationRecord.ts', "const reason = text(lookup.reason) ?? 'The record gives no reason.';", "const reason = 'x';"],
    ['a BGC with no record always says no_reference_match', 'annotationRecord.ts', "knownCluster: known === 'curated_match' ? null : known,", "knownCluster: 'no_reference_match',"],
    ['the notes of a record are dropped', 'annotationRecord.ts', 'const flags = strings(raw.flags).map((id) => ({ id, words: CURATED_FLAG_WORDS[id] ?? id }));', 'const flags: { id: string; words: string }[] = [];'],
    ['the check a source missed is read against the first label', 'annotationRecord.ts', "const next = label === 'S4' ? 'S3' : CURATED_LABELS[CURATED_LABELS.indexOf(label) - 1];", 'const next = CURATED_LABELS[0];'],
    ['the deciding source is always the first', 'annotationRecord.ts', "const decider = (sourceLabel === 'funbgcs' ? sources.find((v) => v.source === 'funbgcs') : sources.find((v) => v.decides)) ?? null;", 'const decider = sources[0] ?? null;'],
    ['a record with no recorded label source says both agree', 'annotationRecord.ts', "sourceLabel === 'both'\n      ? 'both databases give it'", "sourceLabel !== 'zz'\n      ? 'both databases give it'"],
    ['the counts by label are not read', 'annotationRecord.ts', 'countsByLabel: CURATED_LABELS.map((l) => ({ label: l, count: count(byLabel[l]) ?? 0 })),', 'countsByLabel: CURATED_LABELS.map((l) => ({ label: l, count: 0 })),'],
    ['the label does not make the status follow', 'knownCluster.ts', "if ((curated?.state === 'matched' || curated?.state === 'no_record') && curated.knownCluster !== null) {", 'if (false) {'],
    ['every label is a curated match', 'knownCluster.ts', 'const status: KnownClusterStatus = curated.knownCluster;', "const status: KnownClusterStatus = 'curated_match';"],
    ['FunBGCs is named as MIBiG', 'knownCluster.ts', "sourceId: best.deciderSource === 'funbgcs' ? 'funbgcs_entry' : 'reference_homology',", "sourceId: 'reference_homology',"],
    ['the share of the reference is dropped from the naming', 'knownCluster.ts', 'oneToOne: best.coverage === null ? null : Math.round(best.coverage * 100),', 'oneToOne: null,'],
    ['a weak match names the BGC', 'knownCluster.ts', "status === 'curated_match'\n        ? {\n            via: 'bgc_annotate',", "status !== 'zz'\n        ? {\n            via: 'bgc_annotate',"],
  ];
  for (const [name, file, from, to] of MUTANTS) {
    it(`fails when ${name}`, async () => {
      let wrong;
      try {
        wrong = checks(await load(file, from, to));
      } catch (error) {
        wrong = [`threw: ${error.message}`]; // a mutant the checks cannot even read is a mutant they notice
      }
      assert.notDeepStrictEqual(wrong, [], 'the checks must disagree with this mutant');
    });
  }
});
