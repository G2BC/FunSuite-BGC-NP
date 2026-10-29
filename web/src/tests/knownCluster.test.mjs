/**
 * What a BGC's MIBiG hit says (T503, board decisions 56 and 61): `utils/knownCluster.ts` is the one reader of the consolidation's verdict
 * (`label_eligible`, `known_cluster`, the coverage counts). The records are REAL: Af293's BGCs as this branch's consolidation wrote them
 * (`knownCluster.records.json`, built by a script that runs the real `consolidation.mibig_label` on the real hits), a hit of a report written
 * before the label rule (the same hit minus the keys the rule adds) and a hit the rule could not assess (the real rule run on a BGC whose
 * report records no core extent). Nothing here is rendered by the app. The words are mirrors, checked against `consolidation/mibig_label.py`;
 * the last block mutates the module and requires the checks to notice.
 */
import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import {
  CHECK_WORDS,
  CHECK_WORDS_CORE,
  KNOWN_CLUSTER_NOTE,
  KNOWN_CLUSTER_WORDS,
  RECORDED_STATUSES,
  coverageWords,
  knownCluster,
  knownClusterCounts,
  knownClusterHit,
  knownClusterWording,
} from '../utils/knownCluster.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(here, '..', '..', '..');
const records = JSON.parse(fs.readFileSync(path.join(here, 'knownCluster.records.json'), 'utf-8'));
const labelPy = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'mibig_label.py'), 'utf-8');

const RAN = { search: 'completed', reason: null, release: '4.0' };
const SKIPPED = { search: 'skipped', reason: 'the MIBiG search was skipped on request (--skip-mibig-blast)', release: '4.0' };
const UNRECORDED = { search: 'unrecorded', reason: 'The report records neither a MIBiG search nor whether one was asked for, so a BGC with no hit is not known to have been searched.', release: null };

describe('the status of a BGC against the MIBiG reference clusters (T503)', () => {
  it('is a curated match for a hit the rule lets name the BGC, with its compound, its accession and the numbers it rested on', () => {
    const view = knownCluster(records.curated, RAN);
    assert.deepStrictEqual([view.status, view.word, view.mayName], ['curated_match', 'Curated match', true]);
    assert.strictEqual(view.accession, 'BGC0000355.5');
    assert.strictEqual(view.compound, 'fumiquinazoline A/fumiquinazoline C/fumiquinazoline D');
    assert.deepStrictEqual(view.failed, []);
    assert.strictEqual(view.reason, null);
    assert.deepStrictEqual(view.score, { value: 100, label: 'One-to-one similarity' });
    // both counts are recorded, the floor was read on the core extent: 5 of its 5 genes, where the envelope holds 27
    assert.deepStrictEqual([view.basis.basis, view.basis.genesPaired, view.basis.genesJudged], ['core', 5, 5]);
    assert.deepStrictEqual([view.basis.envelope, view.basis.core], [{ paired: 5, genes: 27 }, { paired: 5, genes: 5 }]);
    assert.strictEqual(
      coverageWords(view.basis),
      "5 of the reference's 5 genes matched one-to-one; 5 of the 5 genes of the BGC's core extent paired (over all 27 genes of the BGC: 5); a core gene was among the paired genes.",
    );
    assert.strictEqual(view.wording, "A MIBiG 4.0 reference matches this BGC's genes (one-to-one, with a core gene and enough of the genes of the BGC's core extent).");
  });

  it('is a curated match on the core extent for the part of a split BGC the envelope would have vetoed', () => {
    const view = knownCluster(records.curated_core_only, RAN);
    assert.strictEqual(view.status, 'curated_match');
    assert.ok(view.basis.core.genes < view.basis.envelope.genes, 'the core extent is the smaller denominator');
    assert.ok(view.basis.envelope.paired / view.basis.envelope.genes < 0.2 && view.basis.core.paired / view.basis.core.genes >= 0.2, 'the envelope would fail the 0.20 floor, the core passes');
  });

  it('is a curated match for a hit exactly on the one-to-one floor (borderline), as the rule counts it', () => {
    const view = knownCluster(records.borderline, RAN);
    assert.deepStrictEqual([view.status, view.mayName, view.hit.label_eligible], ['curated_match', true, 'borderline']);
  });

  it('is weak similarity for a hit that may not name the BGC: its accession as evidence, never its compound, and why', () => {
    const view = knownCluster(records.weak_small_reference, RAN);
    assert.deepStrictEqual([view.status, view.word, view.mayName], ['weak_similarity', 'Weak similarity', false]);
    assert.strictEqual(view.accession, 'BGC0002162.3');
    assert.strictEqual(view.compound, null, 'a hit that names nothing gives no compound');
    assert.deepStrictEqual(view.failed, ['the reference cluster has too few genes']);
    assert.strictEqual(view.reason, 'weak_small_reference: the reference cluster has too few genes (reference_below_min_genes)');
    assert.match(view.wording, /^The best MIBiG 4\.0 hit is weak similarity: it does not meet the rule that lets a hit name this BGC/);
    assert.match(view.wording, /so it is kept as evidence and names nothing\. Absence of a match is not evidence of novelty/);
    // the three checks of a hit that fails them all
    const three = knownCluster(records.weak_three_checks, RAN);
    assert.strictEqual(three.status, 'weak_similarity');
    assert.deepStrictEqual(three.failed.length, three.hit.label_failed.length);
    assert.ok(three.failed.includes("the paired genes are too small a share of the genes of the BGC's core extent"), 'a hit judged on the core extent says so');
    const onEnvelope = knownCluster({ mibig_top_hit: { accession: 'x', label_eligible: false, label_failed: ['query_coverage_below_min'], query_coverage_basis: 'envelope' } }, RAN);
    assert.deepStrictEqual(onEnvelope.failed, ["the paired genes are too small a share of the BGC's genes"]);
    assert.ok(three.hit.label_failed.length >= 2);
    assert.strictEqual(knownCluster(records.weak_below_floor, RAN).reason, 'below_one_to_one_floor: too small a share of the reference\'s genes is matched one-to-one (one_to_one_similarity_below_floor)');
  });

  it('is "no reference match" for a BGC with no hit only when the report records that the search ran, and never novel', () => {
    const view = knownCluster(records.no_hit, RAN);
    assert.deepStrictEqual([view.status, view.word, view.hit, view.accession, view.mayName], ['no_reference_match', 'No reference match', null, null, false]);
    assert.strictEqual(view.wording, `No qualifying match in MIBiG 4.0 or FunBGCs. ${KNOWN_CLUSTER_NOTE}`);
    assert.strictEqual(view.cause, null);
    const skipped = knownCluster(records.no_hit, SKIPPED);
    assert.deepStrictEqual([skipped.status, skipped.cause], ['not_assessed', 'MIBiG search skipped']);
    assert.match(skipped.wording, /^The MIBiG search was skipped: the MIBiG search was skipped on request \(--skip-mibig-blast\)\. A BGC with no hit is not a BGC with no match\.$/);
    const unrecorded = knownCluster(records.no_hit, UNRECORDED);
    assert.deepStrictEqual([unrecorded.status, unrecorded.cause, unrecorded.wording], ['not_assessed', 'no MIBiG search recorded', UNRECORDED.reason]);
    for (const context of [RAN, SKIPPED, UNRECORDED]) assert.doesNotMatch(knownCluster(records.no_hit, context).wording.replace(/evidence of novelty/g, ''), /novel/i);
  });

  it('is "FunBGCs entry only" for a BGC whose only reference is FunBGCeX\'s entry: the rule does not judge that database', () => {
    const view = knownCluster(records.funbgcs_only, RAN);
    assert.deepStrictEqual([view.status, view.word], ['funbgcs_entry_only', 'FunBGCs entry only']);
    assert.match(view.wording, /which this rule does not judge: no known_cluster status is given\.$/);
    // an old report stored that entry in mibig_top_hit: still a FunBGCs entry, never a MIBiG hit, never "no reference match"
    const old = { mibig_top_hit: { accession: 'FBGC00253', description: 'tenuazonic acid', similarity: 12.8, method: 'upstream:funbgcex@1.0.1' } };
    assert.strictEqual(knownCluster(old, RAN).status, 'funbgcs_entry_only');
    assert.strictEqual(knownClusterHit(old), null);
    // with the search skipped nothing is said about it
    assert.strictEqual(knownCluster(records.funbgcs_only, SKIPPED).status, 'not_assessed');
  });

  it('records no verdict for a hit of a report written before the label rule, and infers none from its score', () => {
    const view = knownCluster(records.before_t479, RAN);
    assert.deepStrictEqual([view.status, view.word, view.mayName, view.compound], ['not_recorded', 'Not recorded', false, null]);
    assert.strictEqual(view.accession, 'BGC0000355.5');
    assert.match(view.detail, /written before the label rule\): nothing is inferred\./);
    assert.strictEqual(view.score.label, 'KnownClusterBlast similarity', 'the legacy score, with its own name');
    assert.strictEqual(view.reason, null);
  });

  it('is not assessed for a hit the rule could not assess, with the detail it recorded', () => {
    const hit = records.not_assessable.mibig_top_hit;
    assert.deepStrictEqual([hit.label_eligible, hit.label_reason], [null, 'not_assessable']);
    const view = knownCluster(records.not_assessable, RAN);
    assert.deepStrictEqual([view.status, view.mayName, view.compound], ['not_assessed', false, null]);
    assert.match(view.detail, /^not recorded: .*core extent/);
    assert.match(view.wording, /^The rule could not assess this hit: not recorded: /);
  });

  it('counts the statuses of a dataset, one per BGC', () => {
    const bgcs = Object.entries(records).filter(([key]) => !['source', 'mibig_blast'].includes(key)).map(([, record]) => record);
    const counts = knownClusterCounts(bgcs, RAN);
    assert.strictEqual(Object.values(counts).reduce((a, b) => a + b, 0), bgcs.length);
    assert.deepStrictEqual(
      counts,
      { curated_match: 3, weak_similarity: 3, no_reference_match: 1, funbgcs_entry_only: 1, not_assessed: 1, not_recorded: 1 },
    );
    assert.deepStrictEqual([...RECORDED_STATUSES], ['curated_match', 'weak_similarity', 'no_reference_match']);
  });

  it('uses the known_cluster a hit records, and the verdict of label_eligible when it records none', () => {
    const hit = { accession: 'BGC0000001.5', description: 'x', similarity: 90 };
    assert.strictEqual(knownCluster({ mibig_top_hit: { ...hit, label_eligible: true } }, RAN).status, 'curated_match');
    assert.strictEqual(knownCluster({ mibig_top_hit: { ...hit, label_eligible: 'borderline' } }, RAN).status, 'curated_match');
    assert.strictEqual(knownCluster({ mibig_top_hit: { ...hit, label_eligible: false } }, RAN).status, 'weak_similarity');
    assert.strictEqual(knownCluster({ mibig_top_hit: { ...hit, known_cluster: 'weak_similarity', label_eligible: false } }, RAN).status, 'weak_similarity');
    assert.strictEqual(knownCluster({ mibig_top_hit: { ...hit, label_eligible: null } }, RAN).status, 'not_recorded');
    assert.strictEqual(knownCluster({ mibig_top_hit: { ...hit, label_eligible: 'maybe' } }, RAN).status, 'not_recorded');
    assert.strictEqual(knownCluster({ mibig_top_hit: undefined }, RAN).status, 'no_reference_match');
  });

  it('makes a curated hit without a compound name still name its accession, and shows no score it does not hold', () => {
    const view = knownCluster({ mibig_top_hit: { accession: 'BGC0000001.5', description: 'a product', label_eligible: true } }, RAN);
    assert.deepStrictEqual([view.compound, view.score], ['a product', null]);
  });
});

describe('the words are the producer\'s (T503; consolidation/mibig_label.py)', () => {
  it('quotes KNOWN_CLUSTER_NOTE and the three sentences of known_cluster_wording', () => {
    const python = labelPy.replace(/"\s*\n\s*f?"/g, '').replace(/\s+/g, ' ');
    const text = (s) => s.replace(/\s+/g, ' ');
    assert.ok(python.includes(KNOWN_CLUSTER_NOTE), 'KNOWN_CLUSTER_NOTE is the producer\'s sentence');
    assert.ok(python.includes('Absence of a match is not evidence of novelty'));
    for (const piece of [
      'No qualifying match in {mibig} or {funbgcs}.',
      'The best {mibig} hit is weak similarity: it does not meet the rule that lets a hit name this BGC (reference ',
      'size, matched core gene, query coverage, one-to-one similarity), so it is kept as evidence and names nothing.',
      "A {mibig} reference matches this BGC's genes (one-to-one, with a core gene and enough of the genes of the BGC's core extent).",
    ]) assert.ok(text(python).includes(text(piece)), `mibig_label.py must say: ${piece}`);
    assert.ok(python.includes('f"MIBiG {data_version}" if data_version else "MIBiG (release not recorded)"'));
    assert.strictEqual(knownClusterWording('curated_match', '4.0'), "A MIBiG 4.0 reference matches this BGC's genes (one-to-one, with a core gene and enough of the genes of the BGC's core extent).");
    assert.match(knownClusterWording('no_reference_match', null), /^No qualifying match in MIBiG \(release not recorded\) or FunBGCs\./);
  });

  it('words each check a hit can fail as CHECK_WORDS does, and names the statuses as the producer does', () => {
    const block = labelPy.slice(labelPy.indexOf('CHECK_WORDS = {'), labelPy.indexOf('#: The wording of a check that depends on the basis'));
    const python = Object.fromEntries([...block.matchAll(/(CHECK_\w+): "([^"]+)"/g)].map(([, name, words]) => [name, words]));
    const codes = Object.fromEntries([...labelPy.matchAll(/^(CHECK_\w+) = "(\w+)"$/gm)].map(([, name, code]) => [name, code]));
    assert.strictEqual(Object.keys(python).length, 4);
    for (const [name, words] of Object.entries(python)) assert.strictEqual(CHECK_WORDS[codes[name]], words, `${codes[name]} is worded as the producer words it`);
    assert.deepStrictEqual(Object.keys(CHECK_WORDS).sort(), Object.values(codes).sort());
    for (const status of RECORDED_STATUSES) assert.ok(labelPy.includes(`"${status}"`), `${status} is a producer's status`);
    assert.deepStrictEqual(Object.keys(KNOWN_CLUSTER_WORDS), ['curated_match', 'weak_similarity', 'no_reference_match', 'funbgcs_entry_only', 'not_assessed', 'not_recorded']);
  });

  it('says the same refusal as label_refusal() for a hit that may not name the BGC', () => {
    // label_refusal: f"{reason}: " + "; ".join(f"{CHECK_WORDS.get(check, check)} ({check})" ...)
    assert.match(labelPy, /return f"\{reason\}: \{checks\}" if checks else reason/);
    assert.match(labelPy, /f"\{check_words\(check, hit\.get\('query_coverage_basis'\)\)\} \(\{check\}\)" for check in failed/);
    assert.match(labelPy, /CHECK_WORDS_CORE = \{CHECK_QUERY_COVERAGE: "the paired genes are too small a share of the genes of the BGC's core extent"\}/);
    assert.strictEqual(CHECK_WORDS_CORE.query_coverage_below_min, "the paired genes are too small a share of the genes of the BGC's core extent");
    const view = knownCluster({ mibig_top_hit: { accession: 'x', label_eligible: false, label_reason: 'weak_small_reference', label_failed: ['core_gene_not_hit', 'unknown_check'] } }, RAN);
    assert.strictEqual(view.reason, 'weak_small_reference: no core gene of the BGC is among the paired genes (core_gene_not_hit); unknown_check (unknown_check)');
    assert.deepStrictEqual(view.failed, ['no core gene of the BGC is among the paired genes', 'unknown_check']);
    assert.strictEqual(knownCluster({ mibig_top_hit: { accession: 'x', label_eligible: false } }, RAN).reason, 'weak_small_reference');
  });
});

describe('The reader can fail: mutated copies of utils/knownCluster.ts disagree with the checks (T503)', () => {
  const utils = path.join(here, '..', 'utils');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-knowncluster-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const pending = ['knownCluster.ts'];
  const copied = new Set();
  while (pending.length > 0) {
    const file = pending.pop();
    if (copied.has(file)) continue;
    copied.add(file);
    fs.copyFileSync(path.join(utils, file), path.join(dir, file));
    for (const m of fs.readFileSync(path.join(utils, file), 'utf-8').matchAll(/from '\.\/([\w-]+\.ts)'/g)) pending.push(m[1]);
  }
  const source = fs.readFileSync(path.join(utils, 'knownCluster.ts'), 'utf-8');
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/knownCluster.ts no longer has this shape)`);
    const file = path.join(dir, `known-mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  // what the unmutated module answers, written down above; a mutant must disagree with at least one of these
  const checks = (m) => {
    const wrong = [];
    const expect = (label, got, want) => {
      if (JSON.stringify(got) !== JSON.stringify(want)) wrong.push(`${label}: ${JSON.stringify(got)} instead of ${JSON.stringify(want)}`);
    };
    const view = (name, context = RAN) => m.knownCluster(records[name], context);
    expect('a curated hit', view('curated').status, 'curated_match');
    expect('a borderline hit', view('borderline').status, 'curated_match');
    expect('a borderline verdict alone', m.knownCluster({ mibig_top_hit: { accession: 'a', description: 'b', label_eligible: 'borderline' } }, RAN).status, 'curated_match');
    expect('the note is said where there is no match', view('no_hit').wording.includes('Absence of a match is not evidence of novelty'), true);
    expect('a weak hit names nothing in its wording', view('weak_small_reference').wording.includes('so it is kept as evidence and names nothing.'), true);
    expect('a weak hit', view('weak_small_reference').status, 'weak_similarity');
    expect('a hit that names nothing gives no compound', view('weak_small_reference').compound, null);
    expect('a curated hit gives its compound', view('curated').compound, 'fumiquinazoline A/fumiquinazoline C/fumiquinazoline D');
    expect('a weak hit keeps its accession as evidence', view('weak_small_reference').accession, 'BGC0002162.3');
    expect('the checks a weak hit failed', view('weak_small_reference').failed, ['the reference cluster has too few genes']);
    expect('a failed coverage check names the core extent', view('weak_three_checks').failed.includes("the paired genes are too small a share of the genes of the BGC's core extent"), true);
    expect('the reason a weak hit recorded', view('weak_small_reference').reason, 'weak_small_reference: the reference cluster has too few genes (reference_below_min_genes)');
    expect('a hit that may name the BGC has no reason', view('curated').reason, null);
    expect('the basis the floor was read on', [view('curated').basis.basis, view('curated').basis.genesJudged], ['core', 5]);
    expect('the envelope\'s count is kept beside the core\'s', view('curated').basis.envelope, { paired: 5, genes: 27 });
    expect('no hit, the search ran', view('no_hit').status, 'no_reference_match');
    expect('no hit, the search skipped', view('no_hit', SKIPPED).status, 'not_assessed');
    expect('no hit, the search not recorded', view('no_hit', UNRECORDED).status, 'not_assessed');
    expect('the cause of a skipped search', view('no_hit', SKIPPED).cause, 'MIBiG search skipped');
    expect('a FunBGCs entry only', view('funbgcs_only').status, 'funbgcs_entry_only');
    expect('a FunBGCs entry only, search skipped', view('funbgcs_only', SKIPPED).status, 'not_assessed');
    expect('a hit with no verdict', view('before_t479').status, 'not_recorded');
    expect('a hit the rule could not assess', view('not_assessable').status, 'not_assessed');
    expect('the wording of a weak hit', view('weak_small_reference').wording.startsWith('The best MIBiG 4.0 hit is weak similarity'), true);
    expect('the release of a report with none', m.knownCluster({ mibig_top_hit: null }, { search: 'completed', reason: null, release: null }).wording.startsWith('No qualifying match in MIBiG (release not recorded)'), true);
    expect('a FunBGCs-shaped hit of an old report is no MIBiG hit', m.knownCluster({ mibig_top_hit: { accession: 'FBGC00253', description: 'x' } }, RAN).status, 'funbgcs_entry_only');
    expect('the counts', Object.values(m.knownClusterCounts([records.curated, records.weak_small_reference, records.no_hit], RAN)).join(','), '1,1,1,0,0,0');
    expect('the coverage words', m.coverageWords(view('curated').basis).includes('over all 27 genes of the BGC: 5'), true);
    expect('label_eligible false is weak, whatever the score', m.knownCluster({ mibig_top_hit: { accession: 'a', description: 'b', similarity: 100, label_eligible: false } }, RAN).status, 'weak_similarity');
    return wrong;
  };
  it('is clean when unmutated', async () => {
    assert.deepStrictEqual(checks(await load('export const KNOWN_CLUSTER_NOTE', 'export const KNOWN_CLUSTER_NOTE')), []);
  });
  const MUTANTS = [
    ['a weak hit names its compound', "compound: mayName ? (hit.compound || hit.description || null) : null,", "compound: hit.compound || hit.description || null,"],
    ['a hit that records no verdict is curated', "verdict === 'allows' ? 'curated_match' : verdict === 'refuses' ? 'weak_similarity' : verdict === 'unassessed' ? 'not_assessed' : 'not_recorded'", "verdict === 'refuses' ? 'weak_similarity' : verdict === 'unassessed' ? 'not_assessed' : 'curated_match'"],
    ['a borderline hit is weak', "if (hit.label_eligible === true || hit.label_eligible === 'borderline') return 'allows';", "if (hit.label_eligible === true) return 'allows';"],
    ['an ineligible hit is curated', "if (hit.label_eligible === false) return 'refuses';", "if (hit.label_eligible === false) return 'allows';"],
    ['a hit the rule could not assess is not recorded', "if (hit.label_eligible === null && hit.label_reason === 'not_assessable') return 'unassessed';", "if (hit.label_eligible === null && hit.label_reason === 'not_assessable') return 'unrecorded';"],
    ['a BGC with no hit is told "no reference match" whatever the search did', "if (context.search === 'skipped') {", "if (context.search === 'never') {"],
    ['a report that records no search is told "no reference match"', "if (context.search === 'unrecorded') {", "if (context.search === 'never') {"],
    ['a FunBGCs entry stands for "no reference match"', "if (funbgcs !== null) {\n    return {", "if (funbgcs === null && false) {\n    return {"],
    ['the cause of a skipped search is dropped', "cause: 'MIBiG search skipped',", "cause: null,"],
    ['the envelope is judged as the basis', "const judged = basis === 'core' ? core : envelope;", "const judged = envelope;"],
    ['the core count replaces the envelope\'s', "const envelope = { paired: count(hit.query_genes_hit), genes: count(hit.query_genes_in_bgc) };", "const envelope = { paired: count(hit.query_genes_hit_in_core), genes: count(hit.query_genes_in_core) };"],
    ['a failed check is not worded', "const failedWords = (hit: MibigHit): string[] => (hit.label_failed ?? []).map((check) => checkWords(check, hit.query_coverage_basis));", "const failedWords = (hit: MibigHit): string[] => [];"],
    ['a hit judged on the core extent is worded as one judged on the envelope', "(basis === 'core' ? CHECK_WORDS_CORE[check] : undefined) ?? CHECK_WORDS[check] ?? check", "CHECK_WORDS[check] ?? check"],
    ['the rule\'s reason is dropped', "  if (hit.label_eligible !== false) return null;\n  const reason", "  return null;\n  const reason"],
    ['a FunBGCs-shaped hit counts as a MIBiG hit', "export const knownClusterHit = (bgc: Pick<ConsolidatedBGC, 'mibig_top_hit'>): MibigHit | null => mibigHitOf(bgc);", "export const knownClusterHit = (bgc: Pick<ConsolidatedBGC, 'mibig_top_hit'>): MibigHit | null => bgc.mibig_top_hit ?? null;"],
    ['the weak wording claims a name', "so it is kept as evidence and names nothing.", "so it names this BGC."],
    ['the note that denies novelty is dropped', "'Absence of a match is not evidence of novelty: the reference sets hold only the clusters curated so far, and KnownClusterBlast compares gene content, not chemistry.'", "''"],
    ['the release is not named', "const mibigName = (release: string | null): string => (release ? `MIBiG ${release}` : 'MIBiG (release not recorded)');", "const mibigName = (release: string | null): string => 'MIBiG';"],
    ['the counts skip a status', "for (const bgc of bgcs) counts[bgcKnownCluster(bgc, context).status] += 1;", "for (const bgc of bgcs) if (bgcKnownCluster(bgc, context).status !== 'weak_similarity') counts[bgcKnownCluster(bgc, context).status] += 1;"],
    ['the coverage hides the envelope', "basis.basis === 'core' && basis.envelope.genes !== null && basis.envelope.paired !== null", "false"],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`fails when ${name}`, async () => {
      assert.notDeepStrictEqual(checks(await load(from, to)), [], 'the checks must disagree with this mutant');
    });
  }
});
