/**
 * What the MIBiG search did for ONE BGC (T444, board decision 77): `ConsolidatedBGC.mibig_search` tells "searched, no hit" from "not searched", and
 * `utils/toolStates.ts` `mibigBgcSearch` is the one reader of it; `utils/knownCluster.ts` words a BGC with no hit from it. The records are made by the
 * REAL producer (`mibig_blast.annotate_raw_bgcs_with_mibig` with DIAMOND replaced by an empty answer, then `merger.rollup_mibig_search`): see
 * `mibigBgcSearch.records.json`. The last blocks mutate the two modules and require the checks to notice.
 */
import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import { bgcKnownCluster, knownCluster, knownClusterCounts } from '../utils/knownCluster.ts';
import { NO_REASON_RECORDED, mibigBgcSearch } from '../utils/toolStates.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const records = JSON.parse(fs.readFileSync(path.join(here, 'mibigBgcSearch.records.json'), 'utf-8'));

const RAN = { search: 'completed', reason: null, release: '4.0' };
const SKIPPED = { search: 'skipped', reason: 'the MIBiG search was skipped on request (--skip-mibig-blast)', release: null };
const UNRECORDED = { search: 'unrecorded', reason: 'The report records neither a MIBiG search nor whether one was asked for.', release: null };
const UNTRANSLATABLE =
  'no protein to search: 1 CDS without a derivable translation (first: ONLY, no /translation and none can be derived: internal stop codon)';
const NO_CDS = 'no protein to search: neither its region GenBank nor the assembly holds a CDS inside its span';
/** The reason as the page words it (`knownCluster.ts` `sentence`): a capital and one full stop. */
const AS_SENTENCE = (reason) => `${reason.charAt(0).toUpperCase()}${reason.slice(1)}.`;

describe('the reader of a BGC\'s MIBiG search status (T444)', () => {
  it('reads the four states of the real records', () => {
    assert.deepStrictEqual(mibigBgcSearch(records.searched), { state: 'searched' });
    assert.deepStrictEqual(mibigBgcSearch(records.skipped_parser_hit), { state: 'skipped_parser_hit' });
    assert.deepStrictEqual(mibigBgcSearch(records.not_searched_untranslatable), { state: 'not_searched', reason: UNTRANSLATABLE });
    assert.deepStrictEqual(mibigBgcSearch(records.not_searched_no_cds), { state: 'not_searched', reason: NO_CDS });
  });

  it('the records are what the producer wrote: the status of the BGC rolls up its predictions, each with its counts', () => {
    const untranslatable = records.not_searched_untranslatable.mibig_search;
    assert.deepStrictEqual([untranslatable.status, untranslatable.method], ['no_query_proteins', 'funsuite-heuristic:mibig-search-status']);
    const [prediction] = untranslatable.predictions;
    assert.deepStrictEqual([prediction.tool_name, prediction.query_proteins, prediction.dropped_no_translation], ['funbgcex', 0, 1]);
    assert.deepStrictEqual(prediction.untranslatable_cds, [{ cds: 'ONLY', source: 'assembly', reason: 'no /translation and none can be derived: internal stop codon' }]);
    assert.strictEqual(records.searched.mibig_search.predictions[0].query_proteins, 2);
    assert.strictEqual(records.skipped_parser_hit.mibig_search.predictions[0].parser_hit_accession, 'BGC0000361.5');
  });

  it('records nothing it was not given: an older report, a skipped search, an unknown word and a reason that is missing', () => {
    assert.deepStrictEqual(mibigBgcSearch({}), { state: 'not_recorded' });
    assert.deepStrictEqual(mibigBgcSearch({ mibig_search: null }), { state: 'not_recorded' });
    assert.deepStrictEqual(mibigBgcSearch({ mibig_search: { status: 'a_status_of_a_later_version', predictions: [] } }), { state: 'not_recorded' });
    // a record that says nothing was sent but gives no reason says so; it does not invent one
    assert.deepStrictEqual(mibigBgcSearch({ mibig_search: { status: 'no_query_proteins', reason: '  ', predictions: [] } }), { state: 'not_searched', reason: NO_REASON_RECORDED });
    assert.deepStrictEqual(mibigBgcSearch({ mibig_search: { status: 'no_query_proteins', predictions: [] } }), { state: 'not_searched', reason: NO_REASON_RECORDED });
  });
});

describe('a BGC with no hit is told "no reference match" only when the search covered it (T444)', () => {
  it('is no reference match for a BGC that was searched and gave no hit, as before', () => {
    const view = knownCluster(records.searched, RAN);
    assert.deepStrictEqual([view.status, view.cause], ['no_reference_match', null]);
    assert.match(view.wording, /^No qualifying match in MIBiG 4\.0 or FunBGCs\. Absence of a match is not evidence of novelty/);
  });

  it('is not assessed for a BGC the search had no protein to send for, with the producer\'s reason, and never a novelty claim', () => {
    for (const [name, reason] of [['not_searched_untranslatable', UNTRANSLATABLE], ['not_searched_no_cds', NO_CDS]]) {
      const view = knownCluster(records[name], RAN);
      assert.deepStrictEqual([view.status, view.word, view.cause], ['not_assessed', 'Not assessed', 'Not searched: no protein to send'], name);
      assert.strictEqual(view.wording, `The MIBiG search did not cover this BGC. ${AS_SENTENCE(reason)} A BGC with no hit is not a BGC with no match.`);
      assert.deepStrictEqual([view.hit, view.accession, view.mayName], [null, null, false]);
      assert.doesNotMatch(view.wording.replace(/evidence of novelty/g, ''), /novel/i);
      assert.doesNotMatch(view.wording, /No qualifying match/);
    }
  });

  it('puts the not-searched BGC before a FunBGCs entry: "No MIBiG hit" would be a claim nobody checked', () => {
    const entry = { entry_id: 'FBGC00253', accession: 'FBGC00253', name: 'tenuazonic acid', similarity: 12.8, method: 'upstream:funbgcex@1.0.1' };
    const searched = knownCluster({ ...records.searched, funbgcs_similar_bgc: entry }, RAN);
    assert.strictEqual(searched.status, 'funbgcs_entry_only');
    assert.strictEqual(knownCluster({ ...records.not_searched_no_cds, funbgcs_similar_bgc: entry }, RAN).status, 'not_assessed');
  });

  it('changes nothing for a search that was skipped or is not recorded, nor for a BGC that has a hit', () => {
    // the report-level words win: with no search the per-BGC record (which a skipped search does not write) is not consulted
    assert.deepStrictEqual([knownCluster(records.not_searched_no_cds, SKIPPED).cause, knownCluster(records.not_searched_no_cds, UNRECORDED).cause], ['MIBiG search skipped', 'no MIBiG search recorded']);
    // a BGC whose own tool kept its ranking carries the hit, not this record
    const withHit = { ...records.skipped_parser_hit, mibig_top_hit: { accession: 'BGC0000361.5', description: 'x', label_eligible: true, known_cluster: 'curated_match' } };
    assert.strictEqual(knownCluster(withHit, RAN).status, 'curated_match');
    // a hit that exists is the answer even if a record says nothing was sent for one of the predictions
    const odd = { ...records.not_searched_no_cds, mibig_top_hit: withHit.mibig_top_hit };
    assert.strictEqual(knownCluster(odd, RAN).status, 'curated_match');
    // the same BGC as a report written before T444 holds it
    const { mibig_search: _dropped, ...older } = records.not_searched_no_cds;
    assert.strictEqual(knownCluster(older, RAN).status, 'no_reference_match');
  });

  it('is the status of the BGC for the dashboard\'s counts and the cells (bgcKnownCluster)', () => {
    const view = bgcKnownCluster(records.not_searched_untranslatable, RAN);
    assert.deepStrictEqual([view.status, view.named, view.hit.cause], ['not_assessed', null, 'Not searched: no protein to send']);
    const counts = knownClusterCounts([records.searched, records.not_searched_untranslatable, records.not_searched_no_cds, records.skipped_parser_hit], RAN);
    assert.deepStrictEqual(counts, { curated_match: 0, weak_similarity: 0, no_reference_match: 2, funbgcs_entry_only: 0, not_assessed: 2, not_recorded: 0 });
  });
});

describe('The readers can fail: mutated copies of utils/toolStates.ts and utils/knownCluster.ts disagree with the checks (T444)', () => {
  const utils = path.join(here, '..', 'utils');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-mibigsearch-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const pending = ['knownCluster.ts', 'toolStates.ts'];
  const copied = new Set();
  while (pending.length > 0) {
    const file = pending.pop();
    if (copied.has(file)) continue;
    copied.add(file);
    fs.copyFileSync(path.join(utils, file), path.join(dir, file));
    for (const m of fs.readFileSync(path.join(utils, file), 'utf-8').matchAll(/from '\.\/([\w-]+\.ts)'/g)) pending.push(m[1]);
  }
  const sources = { 'knownCluster.ts': fs.readFileSync(path.join(utils, 'knownCluster.ts'), 'utf-8'), 'toolStates.ts': fs.readFileSync(path.join(utils, 'toolStates.ts'), 'utf-8') };
  let n = 0;
  // `file` is the module to mutate; a mutated toolStates is loaded by a copy of knownCluster that imports it
  const load = async (file, from, to) => {
    assert.ok(sources[file].includes(from), `mutation anchor missing: ${from} (utils/${file} no longer has this shape)`);
    const id = n++;
    const states = file === 'toolStates.ts' ? `toolStates-mutant-${id}.ts` : 'toolStates.ts';
    if (file === 'toolStates.ts') fs.writeFileSync(path.join(dir, states), sources[file].replace(from, to));
    const known = file === 'knownCluster.ts' ? sources[file].replace(from, to) : sources['knownCluster.ts'];
    const out = path.join(dir, `knownCluster-mutant-${id}.ts`);
    fs.writeFileSync(out, known.replace("from './toolStates.ts'", `from './${states}'`));
    const [knownModule, statesModule] = await Promise.all([import(pathToFileURL(out).href), import(pathToFileURL(path.join(dir, states)).href)]);
    return { ...knownModule, mibigBgcSearch: statesModule.mibigBgcSearch };
  };
  const checks = (m) => {
    const wrong = [];
    const expect = (label, got, want) => {
      if (JSON.stringify(got) !== JSON.stringify(want)) wrong.push(`${label}: ${JSON.stringify(got)} instead of ${JSON.stringify(want)}`);
    };
    expect('searched', m.mibigBgcSearch(records.searched), { state: 'searched' });
    expect('parser hit', m.mibigBgcSearch(records.skipped_parser_hit), { state: 'skipped_parser_hit' });
    expect('not searched', m.mibigBgcSearch(records.not_searched_no_cds), { state: 'not_searched', reason: NO_CDS });
    expect('not recorded', m.mibigBgcSearch({}), { state: 'not_recorded' });
    expect('an unknown word', m.mibigBgcSearch({ mibig_search: { status: 'later', predictions: [] } }), { state: 'not_recorded' });
    expect('no reason', m.mibigBgcSearch({ mibig_search: { status: 'no_query_proteins', predictions: [] } }).reason, NO_REASON_RECORDED);
    expect('searched, no hit', m.knownCluster(records.searched, RAN).status, 'no_reference_match');
    expect('not searched', m.knownCluster(records.not_searched_no_cds, RAN).status, 'not_assessed');
    expect('the cause', m.knownCluster(records.not_searched_no_cds, RAN).cause, 'Not searched: no protein to send');
    expect('the reason is in the words', m.knownCluster(records.not_searched_untranslatable, RAN).wording.includes(AS_SENTENCE(UNTRANSLATABLE)), true);
    expect('no novelty', /novel/i.test(m.knownCluster(records.not_searched_no_cds, RAN).wording.replace(/evidence of novelty/g, '')), false);
    expect('before a FunBGCs entry', m.knownCluster({ ...records.not_searched_no_cds, funbgcs_similar_bgc: { entry_id: 'FBGC00253', accession: 'FBGC00253', name: 'x', similarity: 1, method: 'upstream:funbgcex@1.0.1' } }, RAN).status, 'not_assessed');
    expect('skipped search', m.knownCluster(records.not_searched_no_cds, SKIPPED).cause, 'MIBiG search skipped');
    expect('unrecorded search', m.knownCluster(records.not_searched_no_cds, UNRECORDED).cause, 'no MIBiG search recorded');
    expect('a hit wins', m.knownCluster({ ...records.not_searched_no_cds, mibig_top_hit: { accession: 'a', description: 'b', label_eligible: true, known_cluster: 'curated_match' } }, RAN).status, 'curated_match');
    expect('older report', m.knownCluster({ mibig_top_hit: null }, RAN).status, 'no_reference_match');
    expect('the BGC level', m.bgcKnownCluster(records.not_searched_no_cds, RAN).status, 'not_assessed');
    expect('the counts', Object.values(m.knownClusterCounts([records.searched, records.not_searched_no_cds], RAN)).join(','), '0,0,1,0,1,0');
    return wrong;
  };
  it('is clean when unmutated', async () => {
    assert.deepStrictEqual(checks(await load('knownCluster.ts', 'export const KNOWN_CLUSTER_NOTE', 'export const KNOWN_CLUSTER_NOTE')), []);
  });
  const MUTANTS = [
    ['knownCluster.ts', 'the not-searched BGC is told "no reference match"', "if (searched.state === 'not_searched') {", "if (searched.state === 'never') {"],
    ['knownCluster.ts', 'a skipped search is read as a completed one', "if (context.search === 'completed') {", 'if (true) {'],
    ['knownCluster.ts', 'the check moves after the FunBGCs entry', "  const funbgcs = funbgcsEntryOf(bgc);\n  if (context.search === 'completed') {", "  const funbgcs = funbgcsEntryOf(bgc);\n  if (funbgcs === null && context.search === 'completed') {"],
    ['knownCluster.ts', 'the cause is dropped', "cause: 'Not searched: no protein to send',", 'cause: null,'],
    ['knownCluster.ts', 'the reason is dropped from the words', '${sentence(searched.reason)} A BGC', 'A BGC'],
    ['knownCluster.ts', 'the status is a match', "        status: 'not_assessed',\n        word: KNOWN_CLUSTER_WORDS.not_assessed,\n        wording: `The MIBiG search did not cover", "        status: 'no_reference_match',\n        word: KNOWN_CLUSTER_WORDS.no_reference_match,\n        wording: `The MIBiG search did not cover"],
    ['knownCluster.ts', 'the BGC level forgets the record', "bgc: Pick<ConsolidatedBGC, 'mibig_top_hit' | 'funbgcs_similar_bgc' | 'mibig_search' | 'annotation'>,\n  context: MibigSearchContext\n): BgcKnownClusterView {\n  const view = bgcKnownClusterBeforeTheLabel(bgc, context);", "bgc: Pick<ConsolidatedBGC, 'mibig_top_hit' | 'funbgcs_similar_bgc' | 'mibig_search' | 'annotation'>,\n  context: MibigSearchContext\n): BgcKnownClusterView {\n  const view = bgcKnownClusterBeforeTheLabel({ ...bgc, mibig_search: null }, context);"],
    ['toolStates.ts', 'a searched BGC reads as not recorded', "if (record?.status === 'searched') return { state: 'searched' };", ''],
    ['toolStates.ts', 'a parser hit reads as not searched', "if (record?.status === 'skipped_parser_hit') return { state: 'skipped_parser_hit' };", "if (record?.status === 'skipped_parser_hit') return { state: 'not_searched', reason: 'x' };"],
    ['toolStates.ts', 'a record with no reason invents one', "reason: trimmed(record.reason) ?? NO_REASON_RECORDED };\n  return { state: 'not_recorded' };", "reason: trimmed(record.reason) ?? 'no protein' };\n  return { state: 'not_recorded' };"],
    ['toolStates.ts', 'the reason is dropped', "reason: trimmed(record.reason) ?? NO_REASON_RECORDED };\n  return { state: 'not_recorded' };", "reason: NO_REASON_RECORDED };\n  return { state: 'not_recorded' };"],
    ['toolStates.ts', 'an unknown status is read as not searched', "  return { state: 'not_recorded' };\n}\n\n/** What a cluster with no GCF id", "  return record ? { state: 'not_searched', reason: NO_REASON_RECORDED } : { state: 'not_recorded' };\n}\n\n/** What a cluster with no GCF id"],
    ['toolStates.ts', 'an absent record is read as searched', "  return { state: 'not_recorded' };\n}\n\n/** What a cluster with no GCF id", "  return { state: 'searched' };\n}\n\n/** What a cluster with no GCF id"],
  ];
  for (const [file, name, from, to] of MUTANTS) {
    it(`fails when ${name}`, async () => {
      assert.notDeepStrictEqual(checks(await load(file, from, to)), [], 'the checks must disagree with this mutant');
    });
  }
});
