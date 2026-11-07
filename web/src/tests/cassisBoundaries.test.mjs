import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as cb from '../utils/cassisBoundaries.ts';

// T318: `utils/cassisBoundaries.ts` is the one reader of `ConsolidatedBGC.cassis_boundary_evidence` and of the metadata that says which
// prediction FunSuite kept (`boundary_selection` of the `CASSIS` and `icsbgc` tool predictions). This file checks it three ways:
//   1. against REAL records, cut from T369's `full` consolidations of Aspergillus fumigatus Af293 (`cassisBoundaries.records.json`): chromosome 5
//      BGC_009 (42 predictions of one anchor, antiSMASH kept one), BGC_004 (the xanthocillin anchor: both implementations, an icsBGC locus
//      from antiSMASH's CASSIS, predictions set aside by each), chromosome 6 BGC_007 (the same borders, different borders, one implementation)
//      and BGC_003 (a dropped best prediction), GCF_000585535.1 BGC_007 (four cassis.pl clusters of one anchor) and a BGC with no list;
//      every oracle below was read off the raw records, not off the module's output;
//   2. against hand-written records: an absent or malformed list, an unrecorded status, a join that does not fit, an entry outside the
//      BGC's span, numbers as strings, an implementation neither of the two;
//   3. against mutants: every rule is changed in a copy of the module, and the battery must notice. The data dictionary (2.A), the model, the
//      producers and the TypeScript interface are read too, so the sentences and the keys the module relies on cannot drift unseen.

const here = path.dirname(fileURLToPath(import.meta.url));
const webDir = path.resolve(here, '..', '..');
const repoRoot = path.resolve(webDir, '..');
const read = (...parts) => fs.readFileSync(path.join(repoRoot, ...parts), 'utf-8');
const dictionary = read('docs', 'data_dictionary.md');
const models = read('src', 'funsuite_bgc_np', 'consolidation', 'models.py');
const cassisParser = read('src', 'funsuite_bgc_np', 'consolidation', 'parsers', 'cassis.py');
const icsbgcParser = read('src', 'funsuite_bgc_np', 'consolidation', 'parsers', 'icsbgc.py');
const types = read('web', 'src', 'types', 'bgc.ts');
const FIXTURE = JSON.parse(fs.readFileSync(path.join(here, 'cassisBoundaries.records.json'), 'utf-8'));
const bgc = (name) => FIXTURE.bgcs[name];
const clone = (value) => JSON.parse(JSON.stringify(value));

/** A hand-written antiSMASH entry (the shape of `parsers/antismash.py`), overridable. */
const antismash = (over = {}) => ({
  anchor: 'AFUA_1G00100',
  start: 1000,
  end: 5000,
  first_gene: 'AFUA_1G00090',
  last_gene: 'AFUA_1G00120',
  method: 'upstream:antismash-cassis@8.0.4',
  source_tool: 'antiSMASH_8',
  source_id: 'region001',
  in_antismash_region: true,
  metadata: { genes: 4, subregion_number: '1', note: 'best prediction (most abundant) for anchor gene AFUA_1G00100', motif_score: '1.2e+01' },
  ...over,
});
const cassisPl = (over = {}) => ({
  anchor: 'AFUA_1G00100',
  start: 1000,
  end: 5000,
  first_gene: 'AFUA_1G00090',
  last_gene: 'AFUA_1G00120',
  method: 'upstream:cassis@aacb854',
  source_tool: 'CASSIS',
  source_id: 'AFUA_1G00100:AFUA_1G00090_to_AFUA_1G00120',
  in_antismash_region: null,
  metadata: { result_dir: 'AFUA_1G00090_to_AFUA_1G00120', motif_scores: { '+0_-3': 0.36 }, motif_score_type: 'MEME motif E-value (lower is better)' },
  ...over,
});
const casssisTool = (selection, id = 'AFUA_1G00100:AFUA_1G00090_to_AFUA_1G00120') => ({
  tool_name: 'CASSIS',
  original_id: id,
  raw_class: '',
  start: 1000,
  end: 5000,
  method: 'upstream:cassis@aacb854',
  metadata: { boundary_selection: selection },
});
const SELECTION = {
  method: 'funsuite-heuristic:most-genes',
  kept: 'AFUA_1G00090_to_AFUA_1G00120',
  kept_rank: 1,
  kept_genes: 4,
  candidates: [{ result_dir: 'AFUA_1G00090_to_AFUA_1G00120', first_gene: 'AFUA_1G00090', last_gene: 'AFUA_1G00120', start: 1000, end: 5000, genes: 4, abundance: [3, 2] }],
};
const icsTool = (over = {}) => ({
  tool_name: 'icsbgc',
  original_id: 'ics_cluster_01',
  raw_class: 'Isocyanide',
  start: 1000,
  end: 5000,
  method: 'upstream:antismash-cassis@8.0.4',
  metadata: {
    boundary_method: 'upstream:antismash-cassis@8.0.4',
    boundary_start_gene: 'AFUA_1G00090',
    boundary_end_gene: 'AFUA_1G00120',
    boundary_selection: 'funsuite-heuristic:most-genes',
    boundary_rank: 2,
    co_anchor_locus_tags: [],
    core_genes: ['AFUA_1G00100'],
    ...over,
  },
});
const synthetic = (entries, predictions = [], span = [1000, 5000]) => ({
  consolidated_id: 'BGC_001_x',
  max_start: span[0],
  max_end: span[1],
  tool_predictions: predictions,
  cassis_boundary_evidence: entries,
});

const SENTENCE_BORDERS_DIFFER = 'The two implementations do not name the same border genes. Both are listed as recorded; this list does not rank them.';
const DROPPED = 'Not kept by antiSMASH: its containment filter dropped it, because it lies wholly inside a larger prediction for the same anchor.';

/** Everything the battery expects of a copy of the module; returns the list of what it got wrong (empty for the real one). */
function battery(mod) {
  const wrong = [];
  const check = (name, fn) => {
    try {
      fn();
    } catch (error) {
      wrong.push(`${name}: ${error.message.split('\n')[0]}`);
    }
  };
  const view = (record) => mod.cassisBoundaries(record);
  const group = (v, anchor) => v.groups.find((g) => g.anchor === anchor);

  // ---------------------------------------------------------------------------------------------
  // Real records
  // ---------------------------------------------------------------------------------------------
  check('chr5 BGC_009: 42 predictions of one anchor, one kept by antiSMASH, 41 set aside behind one disclosure', () => {
    const v = view(bgc('chr5_BGC_009'));
    assert.strictEqual(v.summary, '42 predictions for 1 anchor gene (antiSMASH 42)');
    assert.deepStrictEqual([v.total, v.antismash, v.cassisPl, v.other, v.anchors, v.unreadable], [42, 42, 0, 0, 1, 0]);
    assert.strictEqual(v.groups.length, 1);
    const g = v.groups[0];
    assert.strictEqual(g.anchor, 'AFUA_5G15060');
    assert.strictEqual(g.shown.length, 1);
    assert.strictEqual(g.setAside.length, 41);
    assert.strictEqual(g.setAsideWords, '41 other predictions for AFUA_5G15060');
    assert.strictEqual(g.setAsideBreakdown, 'antiSMASH dropped 41');
    assert.strictEqual(g.countsWords, '1 prediction shown, 41 set aside');
    assert.strictEqual(g.borders, null);
    const kept = g.shown[0];
    assert.strictEqual(kept.implementationWords, "antiSMASH's own CASSIS");
    assert.strictEqual(kept.method, 'upstream:antismash-cassis@8.0.4');
    assert.strictEqual(kept.spanWords, '3,845,841-3,944,487 (98.6 kb)');
    assert.deepStrictEqual([kept.firstGene, kept.lastGene, kept.genes, kept.genesWords], ['AFUA_5G14870', 'AFUA_5G15150', 26, '26']);
    assert.deepStrictEqual(kept.statuses, ['Kept by antiSMASH as subregion 9 of region009.']);
    assert.strictEqual(kept.note, 'alternative prediction (21) for anchor gene AFUA_5G15060');
    assert.deepStrictEqual(kept.strip, { leftPct: 0, widthPct: 100 });
    for (const aside of g.setAside) {
      assert.strictEqual(aside.shown, false);
      assert.strictEqual(aside.setAsideBy, 'antismash');
      assert.deepStrictEqual(aside.statuses, [DROPPED]);
    }
    // the best prediction antiSMASH calls "most abundant" (4 genes, 3,886,790-3,900,558) is one of the set-aside ones, with its note as written
    const best = g.setAside.find((e) => e.note === 'best prediction (most abundant) for anchor gene AFUA_5G15060');
    assert.ok(best, 'the best prediction is listed, set aside');
    assert.strictEqual(best.spanWords, '3,886,790-3,900,558 (13.8 kb)');
    assert.strictEqual(best.genes, 4);
    // every entry of the record is in the view once
    assert.deepStrictEqual([...g.shown, ...g.setAside].map((e) => e.id).sort(), bgc('chr5_BGC_009').cassis_boundary_evidence.map((_, i) => `e${i}`).sort());
    assert.strictEqual(v.axis.words, '3,845,841-3,944,487 (98.6 kb)');
    assert.strictEqual(v.axis.widened, false);
    assert.strictEqual(v.axis.note, null);
  });

  check('chr5 BGC_004: both implementations on the xanthocillin anchor, an icsBGC locus from antiSMASH, each side with one set aside', () => {
    const v = view(bgc('chr5_BGC_004'));
    assert.strictEqual(v.summary, '4 predictions for 1 anchor gene (antiSMASH 2, cassis.pl 2)');
    const g = group(v, 'AFUA_5G02660');
    assert.deepStrictEqual(g.shown.map((e) => [e.implementation, e.rangeWords, e.genes, e.firstGene, e.lastGene]), [
      ['antismash', '685,654-700,845', 8, 'AFUA_5G02610', 'AFUA_5G02670'],
      ['cassis_pl', '685,654-705,415', 9, 'AFUA_5G02610', 'AFUA_5G02690'],
    ]);
    assert.deepStrictEqual(g.shown[0].statuses, [
      'Kept by antiSMASH as subregion 4 of region004.',
      "Kept by FunSuite as the icsBGC locus of this anchor (FunSuite heuristic: most genes; rank 2 in antiSMASH's order).",
    ]);
    assert.deepStrictEqual(g.shown[1].statuses, ["Kept by FunSuite as this anchor's CASSIS prediction (FunSuite heuristic: most genes; rank 2 in cassis.pl's order)."]);
    assert.deepStrictEqual([g.shown[0].keptByAntismash, g.shown[0].keptByFunsuite, g.shown[1].keptByAntismash, g.shown[1].keptByFunsuite], [true, true, false, true]);
    assert.strictEqual(g.borders, SENTENCE_BORDERS_DIFFER);
    assert.strictEqual(g.setAsideWords, '2 other predictions for AFUA_5G02660');
    assert.strictEqual(g.setAsideBreakdown, 'antiSMASH dropped 1; 1 cassis.pl cluster not kept by FunSuite');
    const [asmDropped, plNotKept] = g.setAside;
    assert.deepStrictEqual([asmDropped.implementation, asmDropped.rangeWords, asmDropped.genes, asmDropped.setAsideBy], ['antismash', '696,501-700,845', 2, 'antismash']);
    assert.deepStrictEqual(asmDropped.statuses, [DROPPED]);
    assert.deepStrictEqual([plNotKept.implementation, plNotKept.rangeWords, plNotKept.genes, plNotKept.setAsideBy], ['cassis_pl', '696,501-700,845', 2, 'funsuite']);
    assert.deepStrictEqual(plNotKept.statuses, [
      "Not kept as this anchor's CASSIS prediction: FunSuite kept AFUA_5G02610_to_AFUA_5G02690 (9 genes; this one has 2) under its rule, FunSuite heuristic: most genes. Boundary evidence only.",
    ]);
    // the details sit under each implementation's own caption: antiSMASH's motif score is the sum of two border motifs' E-values, cassis.pl's is one per motif
    const asmDetails = Object.fromEntries(g.shown[0].details.map((d) => [d.caption, d.value]));
    assert.strictEqual(asmDetails["motif_score (the sum of the two border motifs' MEME E-values, lower is better)"], '8.6e-01');
    assert.strictEqual(asmDetails.abundance, '46');
    assert.strictEqual(asmDetails['location (antiSMASH, 0-based and end-exclusive)'], '[<685653:>700845](+)');
    assert.strictEqual(asmDetails.subregion_number, '4');
    const plDetails = Object.fromEntries(g.shown[1].details.map((d) => [d.caption, d.value]));
    assert.strictEqual(plDetails['motif_scores (MEME motif E-value (lower is better))'], '+0_-3: 0.36; +2_-5: 680');
    assert.strictEqual(plDetails.upstream_border_motif, '+0_-3');
    assert.strictEqual(plDetails.downstream_border_motif, '+2_-5');
    assert.strictEqual(plDetails.result_dir, 'AFUA_5G02610_to_AFUA_5G02690');
    assert.ok(Object.keys(plDetails).some((k) => k.startsWith('abundance (upstream / downstream')), 'cassis.pl abundance comes from its tool prediction');
    assert.strictEqual(plDetails[Object.keys(plDetails).find((k) => k.startsWith('abundance (upstream / downstream'))], '19 / 19');
    assert.ok(!Object.keys(plDetails).some((k) => /^score\b/i.test(k)), 'no shared score column');
    assert.strictEqual(g.shown[1].note, null);
  });

  check('chr6 BGC_007: the same borders for one anchor, different borders for another, one implementation for the third', () => {
    const v = view(bgc('chr6_BGC_007'));
    assert.strictEqual(v.summary, '5 predictions for 3 anchor genes (antiSMASH 3, cassis.pl 2)');
    assert.deepStrictEqual(v.groups.map((g) => g.anchor), ['AFUA_6G09610', 'AFUA_6G09660', 'AFUA_6G09770']);
    assert.strictEqual(group(v, 'AFUA_6G09610').borders, 'Both implementations name the same border genes: AFUA_6G09420 and AFUA_6G09670.');
    const disagree = group(v, 'AFUA_6G09660');
    assert.strictEqual(disagree.borders, SENTENCE_BORDERS_DIFFER);
    assert.deepStrictEqual(disagree.shown.map((e) => [e.implementation, e.spanWords, e.firstGene, e.lastGene, e.genes]), [
      ['antismash', '2,327,495-2,367,679 (40.2 kb)', 'AFUA_6G09560', 'AFUA_6G09710', 16],
      ['cassis_pl', '2,346,513-2,406,212 (59.7 kb)', 'AFUA_6G09630', 'AFUA_6G09785', 17],
    ]);
    assert.strictEqual(group(v, 'AFUA_6G09770').borders, null);
    assert.strictEqual(group(v, 'AFUA_6G09770').setAsideWords, null);
    assert.strictEqual(group(v, 'AFUA_6G09770').setAsideBreakdown, null);
    assert.strictEqual(v.groups.every((g) => g.setAside.length === 0), true);
    // the strips share the BGC's span as their axis (2,273,973-2,410,042, 136,070 bp)
    assert.strictEqual(v.axis.words, '2,273,973-2,410,042 (136.1 kb)');
    const strip = disagree.shown[1].strip;
    assert.ok(Math.abs(strip.leftPct - ((2346513 - 2273973) / 136070) * 100) < 0.001, `left ${strip.leftPct}`);
    assert.ok(Math.abs(strip.widthPct - (59700 / 136070) * 100) < 0.001, `width ${strip.widthPct}`);
    // the two implementations are told apart by words and by method, and the chip words come from the method alone
    assert.deepStrictEqual(disagree.shown.map((e) => [e.implementationWords, e.method]), [["antiSMASH's own CASSIS", 'upstream:antismash-cassis@8.0.4'], ['cassis.pl, standalone', 'upstream:cassis@aacb854']]);
    assert.ok(disagree.shown[0].stripLabel.startsWith("antiSMASH's own CASSIS, anchor AFUA_6G09660: 2,327,495-2,367,679 (40.2 kb)"), disagree.shown[0].stripLabel);
  });

  check('chr6 BGC_003: antiSMASH dropped its best prediction, cassis.pl did not keep its one-gene cluster', () => {
    const g = group(view(bgc('chr6_BGC_003')), 'AFUA_6G03480');
    assert.deepStrictEqual(g.shown.map((e) => [e.implementation, e.rangeWords, e.genes]), [['antismash', '748,327-761,190', 4], ['cassis_pl', '743,393-761,190', 5]]);
    assert.deepStrictEqual(g.setAside.map((e) => [e.implementation, e.rangeWords, e.genes]), [['antismash', '748,327-753,617', 1], ['cassis_pl', '748,327-753,617', 1]]);
    assert.strictEqual(g.setAside[0].note, 'best prediction (most abundant) for anchor gene AFUA_6G03480');
    assert.strictEqual(g.setAsideBreakdown, 'antiSMASH dropped 1; 1 cassis.pl cluster not kept by FunSuite');
    assert.match(g.setAside[1].statuses[0], /^Not kept as this anchor's CASSIS prediction: FunSuite kept AFUA_6G03470_to_AFUA_6G03510 \(5 genes; this one has 1\) under its rule/);
    // an icsBGC locus is not part of this BGC: no entry is claimed as one
    assert.strictEqual(g.shown.some((e) => e.statuses.some((s) => s.includes('icsBGC'))), false);
  });

  check('GCF BGC_007: four cassis.pl clusters of one anchor, the one with the most genes kept, three set aside with their counts', () => {
    const v = view(bgc('gcf_BGC_007'));
    assert.strictEqual(v.summary, '4 predictions for 1 anchor gene (cassis.pl 4)');
    const g = v.groups[0];
    assert.strictEqual(g.anchor, 'A1O5_01018');
    assert.deepStrictEqual(g.shown.map((e) => [e.rangeWords, e.genes]), [['2,897,629-2,927,504', 13]]);
    assert.deepStrictEqual(g.shown[0].statuses, ["Kept by FunSuite as this anchor's CASSIS prediction (FunSuite heuristic: most genes; rank 3 in cassis.pl's order)."]);
    assert.deepStrictEqual(g.setAside.map((e) => [e.rangeWords, e.genes]), [['2,897,629-2,921,051', 11], ['2,913,657-2,921,051', 3], ['2,913,657-2,927,504', 5]]);
    assert.strictEqual(g.setAsideBreakdown, '3 cassis.pl clusters not kept by FunSuite');
    assert.strictEqual(g.borders, null, 'one implementation: nothing to say about two');
    assert.strictEqual(g.setAside[0].statuses[0], "Not kept as this anchor's CASSIS prediction: FunSuite kept A1O5_01008_to_A1O5_01020 (13 genes; this one has 11) under its rule, FunSuite heuristic: most genes. Boundary evidence only.");
  });

  check('a BGC with no list is not drawn', () => {
    assert.strictEqual(view(bgc('chr6_BGC_002_no_list')), null);
  });

  check('every kept or set-aside entry is a record of the list, none is invented, and the view does not change its input', () => {
    for (const name of ['chr5_BGC_009', 'chr5_BGC_004', 'chr6_BGC_007', 'chr6_BGC_003', 'gcf_BGC_007']) {
      const record = clone(bgc(name));
      const before = JSON.stringify(record);
      const v = view(record);
      assert.strictEqual(JSON.stringify(record), before, `${name}: the input changed`);
      assert.deepStrictEqual(JSON.parse(JSON.stringify(view(record))), JSON.parse(JSON.stringify(v)), `${name}: not deterministic`);
      const entries = v.groups.flatMap((g) => [...g.shown, ...g.setAside]);
      assert.strictEqual(entries.length, record.cassis_boundary_evidence.length, name);
      for (const entry of entries) {
        const source = record.cassis_boundary_evidence[Number(entry.id.slice(1))];
        assert.deepStrictEqual([entry.anchor, entry.start, entry.end, entry.firstGene, entry.lastGene, entry.method], [source.anchor, source.start, source.end, source.first_gene, source.last_gene, source.method]);
      }
    }
  });

  // ---------------------------------------------------------------------------------------------
  // Hand-written records
  // ---------------------------------------------------------------------------------------------
  check('a BGC without the list, or with one that is not a list, is not drawn', () => {
    for (const record of [undefined, null, {}, { ...synthetic([]) }, { ...synthetic([]), cassis_boundary_evidence: null }, { ...synthetic([]), cassis_boundary_evidence: 'x' }, { ...synthetic([]), cassis_boundary_evidence: {} }, synthetic([null, 3, 'x', {}])]) {
      assert.strictEqual(view(record), null);
    }
  });

  check('a record of the list that is not a prediction is left out and counted', () => {
    const v = view(synthetic([antismash(), { anchor: 'X' }, null, antismash({ end: 10, start: 20 }), antismash({ anchor: '' }), antismash({ first_gene: '' }), antismash({ last_gene: undefined }), antismash({ start: 0, end: 5 }), antismash({ method: undefined })]));
    assert.strictEqual(v.total, 1);
    assert.strictEqual(v.unreadable, 8);
    assert.strictEqual(v.unreadableWords, '8 records of this list are not a readable prediction and are not shown.');
    assert.strictEqual(view(synthetic([antismash(), null])).unreadableWords, '1 record of this list is not a readable prediction and is not shown.');
    assert.strictEqual(view(synthetic([antismash()])).unreadableWords, null);
  });

  check('antiSMASH: kept, dropped and not recorded are three different sentences; numbers written as strings are read', () => {
    const v = view(synthetic([antismash(), antismash({ start: 1200, end: 2000, in_antismash_region: false, metadata: { genes: '2' } }), antismash({ start: 1100, end: 4000, in_antismash_region: undefined, metadata: {} })]));
    const g = v.groups[0];
    const by = (start) => [...g.shown, ...g.setAside].find((e) => e.start === start);
    assert.deepStrictEqual(by(1000).statuses, ['Kept by antiSMASH as subregion 1 of region001.']);
    assert.deepStrictEqual(by(1200).statuses, [DROPPED]);
    assert.strictEqual(by(1200).genes, 2);
    assert.deepStrictEqual(by(1100).statuses, ['Whether antiSMASH kept it is not recorded.']);
    assert.strictEqual(by(1100).genesWords, 'not recorded');
    assert.strictEqual(by(1100).shown, true, 'an entry nobody set aside is shown');
    assert.strictEqual(by(1200).shown, false);
    assert.deepStrictEqual(g.shown.map((e) => e.start), [1000, 1100]);
    // a zero the tool wrote is a value
    const zero = view(synthetic([antismash({ metadata: { genes: 0, abundance: 0, abundance_left: 0 } })])).groups[0].shown[0];
    assert.deepStrictEqual(zero.details.filter((d) => d.caption.startsWith('abundance')).map((d) => [d.caption, d.value]), [['abundance', '0'], ['abundance_left', '0']]);
    assert.strictEqual(zero.genes, 0);
    assert.strictEqual(zero.genesWords, '0');
    // a kept prediction with no subregion number is not given one
    assert.deepStrictEqual(view(synthetic([antismash({ metadata: {} })])).groups[0].shown[0].statuses, ['Kept by antiSMASH in region001.']);
  });

  check('cassis.pl: kept, not kept, and "not recorded" when no CASSIS tool prediction says', () => {
    const other = cassisPl({ start: 1500, end: 2500, first_gene: 'AFUA_1G00095', last_gene: 'AFUA_1G00110', metadata: { result_dir: 'AFUA_1G00095_to_AFUA_1G00110' } });
    const selection = { ...SELECTION, candidates: [...SELECTION.candidates, { result_dir: 'AFUA_1G00095_to_AFUA_1G00110', first_gene: 'AFUA_1G00095', last_gene: 'AFUA_1G00110', start: 1500, end: 2500, genes: 2, abundance: [1, 1] }] };
    const g = view(synthetic([cassisPl(), other], [casssisTool(selection)])).groups[0];
    assert.deepStrictEqual(g.shown.map((e) => e.start), [1000]);
    assert.deepStrictEqual(g.setAside.map((e) => e.start), [1500]);
    assert.strictEqual(g.shown[0].statuses[0], "Kept by FunSuite as this anchor's CASSIS prediction (FunSuite heuristic: most genes; rank 1 in cassis.pl's order).");
    assert.strictEqual(g.setAside[0].statuses[0], "Not kept as this anchor's CASSIS prediction: FunSuite kept AFUA_1G00090_to_AFUA_1G00120 (4 genes; this one has 2) under its rule, FunSuite heuristic: most genes. Boundary evidence only.");
    // no CASSIS tool prediction for the entry's source_id (an older report, or a prediction the BGC does not hold): shown, and it says nothing is recorded
    const bare = view(synthetic([cassisPl()])).groups[0].shown[0];
    assert.deepStrictEqual(bare.statuses, ['Whether FunSuite kept it is not recorded.']);
    assert.strictEqual(bare.genes, null);
    assert.strictEqual(bare.shown, true);
    // a tool prediction of another anchor does not speak for this one
    assert.deepStrictEqual(view(synthetic([cassisPl()], [casssisTool(SELECTION, 'AFUA_9G00001:other')])).groups[0].shown[0].statuses, ['Whether FunSuite kept it is not recorded.']);
    // a tool prediction with no selection recorded says nothing either
    assert.deepStrictEqual(view(synthetic([cassisPl()], [{ ...casssisTool(SELECTION), metadata: {} }])).groups[0].shown[0].statuses, ['Whether FunSuite kept it is not recorded.']);
  });

  check('cassis.pl: the kept cluster is the one named by its result dir (the border gene may be cut), the first selection of an id stands, a selection with no rule has none', () => {
    const cut = cassisPl({ first_gene: 'AFUA_1G00091', metadata: { result_dir: 'AFUA_1G00090_to_AFUA_1G00120' } });
    assert.strictEqual(view(synthetic([cut], [casssisTool(SELECTION)])).groups[0].shown[0].keptByFunsuite, true);
    const twoSelections = view(synthetic([cassisPl()], [casssisTool(SELECTION), casssisTool({ ...SELECTION, kept: 'AFUA_1G00001_to_AFUA_1G00002' })])).groups[0];
    assert.strictEqual(twoSelections.shown[0].keptByFunsuite, true);
    const noRule = view(synthetic([cassisPl()], [casssisTool({ ...SELECTION, method: undefined })])).groups[0].shown[0];
    assert.strictEqual(noRule.statuses[0], "Kept by FunSuite as this anchor's CASSIS prediction (rank 1 in cassis.pl's order).");
    const noRuleNoCandidate = view(synthetic([cassisPl()], [casssisTool({ ...SELECTION, method: undefined, candidates: [] })])).groups[0].shown[0];
    assert.strictEqual(noRuleNoCandidate.statuses[0], "Kept by FunSuite as this anchor's CASSIS prediction.");
  });

  check('cassis.pl: the rank is said only where the prediction\'s own kept_rank agrees; a count that does not fit the span is not used', () => {
    const wrongRank = view(synthetic([cassisPl()], [casssisTool({ ...SELECTION, kept_rank: 3 })])).groups[0].shown[0];
    assert.strictEqual(wrongRank.statuses[0], "Kept by FunSuite as this anchor's CASSIS prediction (FunSuite heuristic: most genes).");
    const wrongSpan = view(synthetic([cassisPl({ end: 6000 })], [casssisTool(SELECTION)])).groups[0].shown[0];
    assert.strictEqual(wrongSpan.genes, null);
    assert.strictEqual(wrongSpan.statuses[0], "Kept by FunSuite as this anchor's CASSIS prediction (FunSuite heuristic: most genes).");
  });

  check('an icsBGC locus keeps the antiSMASH entry whose anchor, method and border genes it has, and only when exactly one fits', () => {
    const entry = antismash();
    const rank = (v) => v.groups[0].shown.find((e) => e.implementation === 'antismash').statuses;
    assert.deepStrictEqual(rank(view(synthetic([entry], [icsTool()]))), ['Kept by antiSMASH as subregion 1 of region001.', "Kept by FunSuite as the icsBGC locus of this anchor (FunSuite heuristic: most genes; rank 2 in antiSMASH's order)."]);
    // an entry antiSMASH dropped but FunSuite kept is shown
    const dropped = view(synthetic([antismash({ in_antismash_region: false })], [icsTool()])).groups[0];
    assert.strictEqual(dropped.shown.length, 1);
    assert.strictEqual(dropped.shown[0].setAsideBy, null);
    assert.deepStrictEqual(dropped.shown[0].statuses, [DROPPED, "Kept by FunSuite as the icsBGC locus of this anchor (FunSuite heuristic: most genes; rank 2 in antiSMASH's order)."]);
    // two entries of the anchor fit: nothing is claimed
    const twice = view(synthetic([entry, antismash({ start: 1001, metadata: { genes: 3 } })], [icsTool()])).groups[0];
    assert.strictEqual(twice.shown.some((e) => e.keptByFunsuite), false);
    // another method, another border gene, another anchor, a co-anchor of the locus, no recorded rule: nothing is claimed
    for (const tool of [
      icsTool({ boundary_method: 'upstream:cassis@aacb854' }),
      icsTool({ boundary_start_gene: 'AFUA_1G00091' }),
      icsTool({ boundary_end_gene: 'AFUA_1G00121' }),
      icsTool({ core_genes: ['AFUA_9G00001'] }),
      icsTool({ core_genes: ['AFUA_1G00100', 'AFUA_9G00001'], co_anchor_locus_tags: ['AFUA_1G00100'] }),
      icsTool({ core_genes: ['AFUA_9G00001', 'AFUA_1G00100'], co_anchor_locus_tags: ['AFUA_1G00100'] }),
      icsTool({ boundary_selection: null }),
      icsTool({ core_genes: [] }),
    ]) {
      assert.strictEqual(view(synthetic([entry], [tool])).groups[0].shown[0].keptByFunsuite, false);
    }
    // an icsBGC locus that cassis.pl delimited is not claimed for a cassis.pl entry with the same anchor and borders
    const plLocus = icsTool({ boundary_method: 'upstream:cassis@aacb854', boundary_selection: 'funsuite-heuristic:most-genes' });
    const plEntry = view(synthetic([cassisPl()], [{ ...plLocus, method: 'upstream:cassis@aacb854' }])).groups[0].shown[0];
    assert.strictEqual(plEntry.statuses.some((status) => status.includes('icsBGC')), false);
    // a rank that is not a positive integer is not said
    assert.strictEqual(view(synthetic([entry], [icsTool({ boundary_rank: 0 })])).groups[0].shown[0].statuses[1], 'Kept by FunSuite as the icsBGC locus of this anchor (FunSuite heuristic: most genes).');
  });

  check('the border sentence: different, the same (as a fact), more than one pair, and nothing for one implementation', () => {
    const a = { implementation: 'antismash', firstGene: 'A', lastGene: 'B' };
    const c = { implementation: 'cassis_pl', firstGene: 'A', lastGene: 'B' };
    assert.strictEqual(mod.bordersSentence([a, c]), 'Both implementations name the same border genes: A and B.');
    assert.strictEqual(mod.bordersSentence([a, { ...c, lastGene: 'C' }]), SENTENCE_BORDERS_DIFFER);
    assert.strictEqual(mod.bordersSentence([a, { ...c, firstGene: 'Z' }]), SENTENCE_BORDERS_DIFFER);
    assert.strictEqual(mod.bordersSentence([a, c, { ...a, lastGene: 'C' }]), SENTENCE_BORDERS_DIFFER, 'a pair only one side names is a difference');
    assert.strictEqual(mod.bordersSentence([a, { ...a, lastGene: 'C' }, c, { ...c, lastGene: 'C' }]), 'Both implementations name the same border genes.');
    assert.strictEqual(mod.bordersSentence([a, c, { ...c, lastGene: 'C' }]), SENTENCE_BORDERS_DIFFER, 'a pair only cassis.pl names is a difference too');
    assert.strictEqual(mod.bordersSentence([a]), null);
    assert.strictEqual(mod.bordersSentence([c, { ...c, lastGene: 'Q' }]), null);
    assert.strictEqual(mod.bordersSentence([]), null);
    assert.strictEqual(mod.bordersSentence([a, { implementation: 'other', firstGene: 'A', lastGene: 'B' }]), null);
  });

  check('the border sentence reads the shown entries only, not the ones set aside', () => {
    const asideCluster = cassisPl({ start: 1500, end: 2500, last_gene: 'AFUA_1G00110', metadata: { result_dir: 'AFUA_1G00090_to_AFUA_1G00110' } });
    const selection = { ...SELECTION, candidates: [...SELECTION.candidates, { result_dir: 'AFUA_1G00090_to_AFUA_1G00110', start: 1500, end: 2500, genes: 2, abundance: [1, 1] }] };
    const g = view(synthetic([antismash(), cassisPl(), asideCluster], [casssisTool(selection)])).groups[0];
    assert.strictEqual(g.setAside.length, 1);
    assert.strictEqual(g.borders, 'Both implementations name the same border genes: AFUA_1G00090 and AFUA_1G00120.');
  });

  check('the axis is the BGC\'s span, widened (never clipped) to hold an entry outside it, and says so', () => {
    const inside = view(synthetic([antismash({ start: 2000, end: 3000 })], [], [1000, 5000]));
    assert.deepStrictEqual([inside.axis.start, inside.axis.end, inside.axis.widened, inside.axis.note], [1000, 5000, false, null]);
    assert.deepStrictEqual(inside.groups[0].shown[0].strip, { leftPct: 24.994, widthPct: 25.019 });
    const wide = view(synthetic([antismash({ start: 500, end: 6000 })], [], [1000, 5000]));
    assert.deepStrictEqual([wide.axis.start, wide.axis.end, wide.axis.widened], [500, 6000, true]);
    assert.strictEqual(wide.axis.note, "The axis is wider than the BGC's span, 1,000-5,000 (4.0 kb), to hold a prediction outside it.");
    assert.deepStrictEqual(wide.groups[0].shown[0].strip, { leftPct: 0, widthPct: 100 });
    // a bar never leaves the axis
    for (const e of wide.groups[0].shown) assert.ok(e.strip.leftPct >= 0 && e.strip.leftPct + e.strip.widthPct <= 100.001);
    // a BGC with no usable span: the axis is the predictions'
    const none = view({ ...synthetic([antismash({ start: 10, end: 19 })]), max_start: null, max_end: null });
    assert.deepStrictEqual([none.axis.start, none.axis.end, none.axis.widened, none.axis.bgcWords], [10, 19, false, '']);
  });

  check('a method that is neither implementation is printed as recorded and never called either', () => {
    const e = view(synthetic([antismash({ method: 'upstream:other-tool@1.0' })])).groups[0].shown[0];
    assert.deepStrictEqual([e.implementation, e.implementationWords], ['other', 'upstream:other-tool@1.0']);
    assert.deepStrictEqual(e.statuses, ['Which implementation made it, and whether it was kept, is not recorded.']);
    assert.strictEqual(mod.implementationOf('funsuite-heuristic:x'), 'other');
    assert.strictEqual(mod.implementationOf('upstream:antismash-cassis@8.0.4'), 'antismash');
    assert.strictEqual(mod.implementationOf('upstream:cassis@aacb854'), 'cassis_pl');
    assert.strictEqual(mod.implementationOf('upstream:antismash@8.0.4'), 'other');
    assert.strictEqual(mod.implementationOf('upstream:cassis-extra@1'), 'other');
    assert.strictEqual(mod.implementationOf('upstream:antismash-cassis-extra@1'), 'other');
    assert.strictEqual(mod.implementationOf('vendored:antismash-cassis@8.0.4'), 'other');
    assert.strictEqual(mod.implementationOf('vendored:cassis@aacb854'), 'other');
    assert.strictEqual(view(synthetic([antismash({ method: 'upstream:other-tool@1.0' })])).summary, '1 prediction for 1 anchor gene (other 1)');
  });

  check('groups follow the order of the list; within an anchor antiSMASH comes before cassis.pl', () => {
    const v = view(synthetic([cassisPl({ anchor: 'B', start: 1000 }), antismash({ anchor: 'B', start: 1100 }), antismash({ anchor: 'A', start: 1200 })]));
    assert.deepStrictEqual(v.groups.map((g) => g.anchor), ['B', 'A']);
    assert.deepStrictEqual(v.groups[0].shown.map((e) => e.implementation), ['antismash', 'cassis_pl']);
  });

  check('words: grouping of a position, a span, a plural', () => {
    assert.strictEqual(mod.groupedPosition(5), '5');
    assert.strictEqual(mod.groupedPosition(1000), '1,000');
    assert.strictEqual(mod.groupedPosition(1234567), '1,234,567');
    assert.strictEqual(mod.spanWords(1, 500), '1-500 (500 bp)');
    assert.strictEqual(mod.spanWords(1, 1000), '1-1,000 (1.0 kb)');
    assert.strictEqual(mod.rangeWords(2327495, 2367679), '2,327,495-2,367,679');
    assert.strictEqual(view(synthetic([antismash()])).summary, '1 prediction for 1 anchor gene (antiSMASH 1)');
    assert.strictEqual(view(synthetic([antismash(), antismash({ anchor: 'Z' })])).summary, '2 predictions for 2 anchor genes (antiSMASH 2)');
    assert.strictEqual(view(synthetic([antismash(), antismash({ start: 1100 })])).groups[0].setAsideWords, null);
    assert.strictEqual(view(synthetic([antismash({ in_antismash_region: false })])).groups[0].setAsideWords, '1 other prediction for AFUA_1G00100');
  });

  check('the fixed sentences', () => {
    assert.strictEqual(mod.CASSIS_BOUNDARY_SENTENCES.intro, 'Boundary evidence from BGC Mining. This list adds no tool to the consensus tier and moves no border of the BGC.');
    assert.strictEqual(mod.CASSIS_BOUNDARY_SENTENCES.droppedByAntismash, DROPPED);
    assert.strictEqual(mod.CASSIS_BOUNDARY_SENTENCES.bordersDiffer, SENTENCE_BORDERS_DIFFER);
    assert.strictEqual(mod.CASSIS_BOUNDARY_SENTENCES.antismashKeptNotRecorded, 'Whether antiSMASH kept it is not recorded.');
    assert.strictEqual(mod.CASSIS_BOUNDARY_SENTENCES.funsuiteKeptNotRecorded, 'Whether FunSuite kept it is not recorded.');
    assert.strictEqual(mod.CASSIS_BOUNDARY_SENTENCES.evidenceOnly, 'Boundary evidence only.');
    assert.strictEqual(mod.ANTISMASH_WORDS, "antiSMASH's own CASSIS");
    assert.strictEqual(mod.CASSIS_PL_WORDS, 'cassis.pl, standalone');
    assert.strictEqual(view(synthetic([antismash()])).intro, mod.CASSIS_BOUNDARY_SENTENCES.intro);
  });

  // ---------------------------------------------------------------------------------------------
  // The name of the island Track 1 draws (T418)
  // ---------------------------------------------------------------------------------------------
  check('T418 real records: the island is named by the cassis.pl entry whose span it is, never by antiSMASH\'s entry of the same span', () => {
    // chr6 BGC_007: `cassis_boundaries` is [2273973, 2361541], and antiSMASH's own CASSIS has the same span for the same anchor
    assert.deepStrictEqual(bgc('chr6_BGC_007').cassis_boundaries, [2273973, 2361541]);
    assert.strictEqual(
      mod.cassisIslandName(bgc('chr6_BGC_007')),
      'CASSIS island: a prediction of cassis.pl, standalone, anchor gene AFUA_6G09610, method upstream:cassis@aacb854, 2,273,973-2,361,541 (87.6 kb)',
    );
    // chr5 BGC_004: the xanthocillin anchor, antiSMASH 685654-700845 and cassis.pl 685654-705415 (the box) and 696501-700845
    assert.strictEqual(
      mod.cassisIslandName(bgc('chr5_BGC_004')),
      'CASSIS island: a prediction of cassis.pl, standalone, anchor gene AFUA_5G02660, method upstream:cassis@aacb854, 685,654-705,415 (19.8 kb)',
    );
    assert.strictEqual(
      mod.cassisIslandName(bgc('chr6_BGC_003')),
      'CASSIS island: a prediction of cassis.pl, standalone, anchor gene AFUA_6G03480, method upstream:cassis@aacb854, 743,393-761,190 (17.8 kb)',
    );
    // GCF_000585535.1 BGC_007: four cassis.pl clusters of one anchor share a start or an end with the box; only 2897629-2927504 is it
    assert.strictEqual(
      mod.cassisIslandName(bgc('gcf_BGC_007')),
      'CASSIS island: a prediction of cassis.pl, standalone, anchor gene A1O5_01018, method upstream:cassis@aacb854, 2,897,629-2,927,504 (29.9 kb)',
    );
  });

  check('T418: no box, no name', () => {
    assert.strictEqual(bgc('chr5_BGC_009').cassis_boundaries, null);
    assert.strictEqual(mod.cassisIslandName(bgc('chr5_BGC_009')), null);
    assert.strictEqual(mod.cassisIslandName(bgc('chr6_BGC_002_no_list')), null);
    assert.strictEqual(mod.cassisIslandName(null), null);
    assert.strictEqual(mod.cassisIslandName(undefined), null);
    assert.strictEqual(mod.cassisIslandName({}), null);
    assert.strictEqual(mod.cassisIslandName({ cassis_boundaries: [1000] }), null);
    assert.strictEqual(mod.cassisIslandName({ cassis_boundaries: [5000, 1000] }), null);
    assert.strictEqual(mod.cassisIslandName({ cassis_boundaries: [0, 1000] }), null);
    assert.strictEqual(mod.cassisIslandName({ cassis_boundaries: 'x' }), null);
  });

  check('T418: two cassis.pl predictions with the box\'s span are both named; one with another span is not', () => {
    const two = synthetic([cassisPl({ anchor: 'B', source_id: 'B:x' }), cassisPl({ anchor: 'A' }), cassisPl({ anchor: 'C', end: 4000 }), antismash({ anchor: 'D' })]);
    two.cassis_boundaries = [1000, 5000];
    assert.strictEqual(
      mod.cassisIslandName(two),
      'CASSIS island: 2 predictions of cassis.pl, standalone have this span, 1,000-5,000 (4.0 kb): anchor gene A, method upstream:cassis@aacb854; anchor gene B, method upstream:cassis@aacb854'.replace('A, method upstream:cassis@aacb854; anchor gene B', 'B, method upstream:cassis@aacb854; anchor gene A'),
    );
    const one = synthetic([cassisPl({ anchor: 'C', end: 4000 }), antismash({ anchor: 'D' })]);
    one.cassis_boundaries = [1000, 5000];
    assert.strictEqual(mod.cassisIslandName(one), 'CASSIS island: a prediction of cassis.pl, standalone, 1,000-5,000 (4.0 kb)');
  });

  check('T418: a report with no list (or an unreadable one) names the span and the implementation the dictionary gives, and nothing else', () => {
    const words = 'CASSIS island: a prediction of cassis.pl, standalone, 1,000-5,000 (4.0 kb)';
    for (const list of [undefined, null, [], 'x', {}, [{ anchor: 'A' }]]) {
      assert.strictEqual(mod.cassisIslandName({ cassis_boundaries: [1000, 5000], cassis_boundary_evidence: list }), words);
    }
    // a method that is neither implementation is not cassis.pl's
    const other = synthetic([cassisPl({ method: 'upstream:other-tool@1.0' })]);
    other.cassis_boundaries = [1000, 5000];
    assert.strictEqual(mod.cassisIslandName(other), words);
    assert.strictEqual(mod.CASSIS_ISLAND_WORDS, 'CASSIS island');
  });

  return wrong;
}

describe('A BGC\'s CASSIS boundary evidence is read in one place and worded from the record (T318)', () => {
  it('passes its own battery (real records of three samples, hand-written records, the edge cases)', () => {
    assert.deepStrictEqual(battery(cb), []);
  });

  it('reads the keys the producers write: the model, the two parsers, the types and the dictionary say the same', () => {
    const helper = fs.readFileSync(path.join(here, '..', 'utils', 'cassisBoundaries.ts'), 'utf-8');
    // the record's fields: the Pydantic model, the TypeScript interface and the helper's reads agree
    const modelBlock = models.slice(models.indexOf('class CassisBoundaryEvidence('), models.indexOf('class ConsolidatedBGC('));
    for (const field of ['anchor', 'start', 'end', 'first_gene', 'last_gene', 'method', 'source_tool', 'source_id', 'in_antismash_region', 'metadata']) {
      assert.ok(modelBlock.includes(`\n    ${field}: `), `models.py: CassisBoundaryEvidence.${field}`);
    }
    const interfaceBlock = types.slice(types.indexOf('export interface CassisBoundaryEvidence {'), types.indexOf('/**\n * A MIBiG reference-cluster hit'));
    for (const field of ['anchor', 'start', 'end', 'first_gene', 'last_gene', 'method', 'source_tool', 'source_id', 'in_antismash_region', 'metadata']) {
      assert.ok(new RegExp(`\\n {2}${field}\\??:`).test(interfaceBlock), `bgc.ts: CassisBoundaryEvidence.${field}`);
    }
    const entryReads = [...helper.matchAll(/\braw\.([a-z_]+)\b/g)].map((m) => m[1]);
    assert.deepStrictEqual([...new Set(entryReads)].sort(), ['anchor', 'end', 'first_gene', 'in_antismash_region', 'last_gene', 'metadata', 'method', 'source_id', 'start']);
    // antiSMASH's qualifiers, as the dictionary lists them for `metadata`
    for (const key of ['genes', 'note', 'subregion_number', 'location', 'abundance', 'abundance_left', 'abundance_right', 'motif_left', 'motif_right', 'motif_score', 'motif_score_left', 'motif_score_right', 'promoter_left', 'promoter_right', 'promoters', 'contig_edge']) {
      assert.ok(dictionary.includes(`\`${key}\``), `the dictionary lists the antiSMASH qualifier ${key}`);
      assert.ok(helper.includes(`'${key}'`) || helper.includes(`metadata.${key}`), `the helper reads ${key}`);
    }
    // cassis.pl's keys, in the dictionary and in the parser
    for (const key of ['result_dir', 'upstream_border_motif', 'downstream_border_motif', 'motif_scores', 'motif_score_type', 'promoter_count', 'first_promoter', 'last_promoter']) {
      assert.ok(dictionary.includes(`\`${key}\``), `the dictionary lists the cassis.pl key ${key}`);
      assert.ok(cassisParser.includes(`"${key}"`), `parsers/cassis.py writes ${key}`);
      assert.ok(helper.includes(`metadata.${key}`), `the helper reads ${key}`);
    }
    // the selection the CASSIS tool prediction records (T369)
    for (const key of ['method', 'kept', 'kept_rank', 'kept_genes', 'candidates', 'result_dir', 'first_gene', 'last_gene', 'start', 'end', 'genes', 'abundance']) {
      assert.ok(cassisParser.includes(`"${key}"`), `parsers/cassis.py writes boundary_selection.${key}`);
    }
    for (const key of ['kept', 'kept_rank', 'kept_genes', 'candidates', 'result_dir', 'start', 'end', 'genes', 'abundance']) {
      assert.ok(new RegExp(`\\b(?:selection|candidate)\\?*\\.${key}\\b`).test(helper), `the helper reads boundary_selection.${key}`);
    }
    // the icsbgc locus
    for (const key of ['boundary_method', 'boundary_start_gene', 'boundary_end_gene', 'boundary_selection', 'boundary_rank', 'co_anchor_locus_tags']) {
      assert.ok(icsbgcParser.includes(`"${key}"`), `parsers/icsbgc.py writes ${key}`);
      assert.ok(helper.includes(`md.${key}`), `the helper reads ${key}`);
    }
    // the locus's genes: `RawBGC.core_genes` (the anchor first, then its co-anchors) becomes `metadata.core_genes` of the tool prediction
    assert.ok(icsbgcParser.includes('core_genes = [str(anchor), *co_anchors] if anchor else co_anchors') && icsbgcParser.includes('core_genes=core_genes,'));
    assert.ok(read('src', 'funsuite_bgc_np', 'consolidation', 'parsers', 'base.py').includes('meta["core_genes"] = self.core_genes'));
    assert.ok(helper.includes('md.core_genes'));
    // the tool names the join looks for
    assert.ok(models.includes('Literal["antiSMASH_8", "CASSIS"]'));
    assert.ok(helper.includes("const ICS_TOOL = 'icsbgc';") && helper.includes("const CASSIS_TOOL = 'CASSIS';"));
    assert.ok(cassisParser.includes('MOST_GENES_SELECTION') && models.includes('ANTISMASH_CASSIS_TOOL = "antismash-cassis"') && models.includes('CASSIS_PL_TOOL = "cassis"'));
  });

  it('is quoted by the data dictionary (2.A): the sentences\' own claims, the rule\'s label and the two methods', () => {
    const section = dictionary.slice(dictionary.indexOf('### A. Sub-Entity: `CassisBoundaryEvidence`'), dictionary.indexOf('## 3. Sub-Entity: `GeneFeature`'));
    assert.ok(section.length > 3000, 'the section is found');
    // "adds no tool to the tier and moves no border": the dictionary's field description of the list
    assert.ok(dictionary.includes('Boundary evidence only: it adds no tool to `metadata.tools` or the tier and moves neither `max_start` nor `max_end`'));
    assert.match(cb.CASSIS_BOUNDARY_SENTENCES.intro, /adds no tool to the consensus tier and moves no border/);
    // "its containment filter dropped it ... a prediction lying wholly inside a larger one for the same anchor"
    assert.ok(section.includes('its containment filter dropped it'), 'the in_antismash_region row');
    assert.ok(section.includes('a prediction lying wholly inside a larger one for the same anchor'), 'the filter');
    assert.match(cb.CASSIS_BOUNDARY_SENTENCES.droppedByAntismash, /containment filter dropped it, because it lies wholly inside a larger prediction for the same anchor/);
    // the clusters cassis.pl reported that are not the anchor's CASSIS prediction are "boundary evidence only", kept by "the most genes"
    assert.ok(section.includes('boundary evidence only'));
    assert.ok(section.includes('funsuite-heuristic:most-genes'));
    assert.strictEqual(cb.CASSIS_BOUNDARY_SENTENCES.evidenceOnly.toLowerCase(), 'boundary evidence only.');
    assert.ok(section.includes('the one with the most genes'));
    // "the list chooses nothing: where the two implementations ... delimit the same anchor, every one is listed"
    assert.ok(section.includes('The list chooses nothing'));
    assert.match(cb.CASSIS_BOUNDARY_SENTENCES.bordersDiffer, /does not rank them/);
    // the motif score of antiSMASH is the sum of the two border motifs' E-values; cassis.pl's is one per motif
    assert.ok(dictionary.includes("the sum of the two border motifs' MEME E-values"));
    assert.ok(section.includes('motif_scores'));
    // the two methods the words are mechanical from
    assert.ok(section.includes('`upstream:antismash-cassis@<antiSMASH version>`') && section.includes('`upstream:cassis@<clone commit>`'));
  });
});

describe('The battery can fail: mutated copies of utils/cassisBoundaries.ts disagree with it (T318)', () => {
  const source = fs.readFileSync(path.join(here, '..', 'utils', 'cassisBoundaries.ts'), 'utf-8');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-cassis-boundaries-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  // The module imports three siblings at run time: a copy in another directory reaches them by file URL.
  const siblings = (code) => code.replace(/from '\.\/([A-Za-z]+\.ts)'/g, (_all, file) => `from '${pathToFileURL(path.join(here, '..', 'utils', file)).href}'`);
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/cassisBoundaries.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, siblings(source.replace(from, to)));
    return import(pathToFileURL(file).href);
  };
  const MUTANTS = [
    // the list
    ['a list that is not a list is read', '!Array.isArray(recorded)) return null;', 'recorded == null) return null;'],
    ['an empty list is drawn', 'if (entries.length === 0) return null;', ''],
    ['an entry with no anchor is kept', 'if (anchor === null || method === null || start === null || end === null || end < start) return null;', 'if (method === null || start === null || end === null || end < start) return null;'],
    ['an entry that ends before it starts is kept', '|| end < start) return null;\n  if (firstGene', ') return null;\n  if (firstGene'],
    ['an entry with no border gene is kept', 'if (firstGene === null || lastGene === null) return null;', ''],
    ['a position of 0 is a position', 'n !== null && Number.isInteger(n) && n >= 1', 'n !== null && Number.isInteger(n) && n >= 0'],
    ['unreadable entries are not counted', 'const unreadable = recorded.length - entries.length;', 'const unreadable = 0;'],
    // the implementation
    ['antiSMASH is told by its prefix', "if (tool === 'antismash-cassis') return 'antismash';", "if (tool.startsWith('antismash')) return 'antismash';"],
    ['cassis.pl is told by its prefix', "if (tool === 'cassis') return 'cassis_pl';", "if (tool.startsWith('cassis')) return 'cassis_pl';"],
    ['a label that is not upstream is an implementation', "if (!method.startsWith('upstream:')) return 'other';", ''],
    ['the words of the two are swapped', "antismash: () => ANTISMASH_WORDS,\n  cassis_pl: () => CASSIS_PL_WORDS,", "antismash: () => CASSIS_PL_WORDS,\n  cassis_pl: () => ANTISMASH_WORDS,"],
    ['a method of another kind is worded', 'other: (method) => method,', "other: () => 'cassis.pl, standalone',"],
    // which entries are shown
    ['an entry antiSMASH dropped is shown', "shown = false;\n        setAsideBy = 'antismash';", "setAsideBy = 'antismash';"],
    ['an entry antiSMASH did not record is set aside', "statuses.push(CASSIS_BOUNDARY_SENTENCES.antismashKeptNotRecorded);", "shown = false;\n        statuses.push(CASSIS_BOUNDARY_SENTENCES.antismashKeptNotRecorded);"],
    ['an entry FunSuite kept after antiSMASH dropped it stays set aside', '        keptByFunsuite = true;\n        shown = true;\n        setAsideBy = null;', '        keptByFunsuite = true;'],
    ['a cassis.pl cluster that is not the kept one is shown', "shown = false;\n        setAsideBy = 'funsuite';", "setAsideBy = 'funsuite';"],
    ['a cassis.pl cluster with no selection is set aside', "statuses.push(CASSIS_BOUNDARY_SENTENCES.funsuiteKeptNotRecorded);", "shown = false;\n        statuses.push(CASSIS_BOUNDARY_SENTENCES.funsuiteKeptNotRecorded);"],
    ['the kept cluster is found by the span and not the result dir', 'selection.kept === resultDir', 'selection.kept === `${entry.firstGene}_to_${entry.lastGene}`'],
    ['the selection of another prediction is used', 'selections.get(entry.sourceId) ?? null', '[...selections.values()][0] ?? null'],
    ['only the first selection of an id counts (the last does)', '!selections.has(prediction.original_id)', 'true'],
    ['a candidate is found by the result dir alone', '(c.start === null || c.start === entry.start) && (c.end === null || c.end === entry.end)', 'true'],
    ['the gene count of a cluster is invented', 'genes = candidate?.genes ?? null;', 'genes = candidate?.genes ?? 0;'],
    ['the rank is the position in the span order', 'rank: index + 1 }];', 'rank: index }];'],
    ['a rank that disagrees with kept_rank is said', 'selection.keptRank === candidate.rank)', 'true)'],
    // the icsBGC join
    ['the locus is joined to a co-anchor', '.filter((gene) => !coAnchors.has(gene));', ';'],
    ['the locus is joined by the border genes alone', 'entry.anchor === locus.anchor &&\n        ', ''],
    ['the locus is joined whatever its method', 'entry.method === locus.method &&\n        ', ''],
    ['the locus is joined by the first border gene alone', '        entry.firstGene === locus.startGene &&\n        entry.lastGene === locus.endGene,', '        entry.firstGene === locus.startGene,'],
    ['the locus is joined when two entries fit', 'if (fits.length === 1 && !icsKept.has(fits[0].index))', 'if (fits.length >= 1 && !icsKept.has(fits[0].index))'],
    ['a locus with no recorded rule is joined', 'if (rule === null || startGene === null || endGene === null) continue;', 'if (startGene === null || endGene === null) continue;'],
    ['a rank of 0 is said', 'Number.isInteger(rank) && rank >= 1 ? rank : null', 'Number.isInteger(rank) && rank >= 0 ? rank : null'],
    ['the rank of the locus is antiSMASH\'s ordinal one-off', 'const rank = locus.rank === null ? \'\' : `; rank ${locus.rank} in antiSMASH\'s order`;', 'const rank = locus.rank === null ? \'\' : `; rank ${locus.rank + 1} in antiSMASH\'s order`;'],
    // numbers and words
    ['a numeric string is not a number', "typeof value === 'string' && value.trim() !== '' && Number.isFinite(Number(value))", 'false'],
    ['a position is grouped by four', '(?=(\\d{3})+(?!\\d))', '(?=(\\d{4})+(?!\\d))'],
    ['the span says bp for kb', 'formatBp(lengthOf(start, end))', 'formatBp(end - start)'],
    ['the length is end minus start', 'const lengthOf = (start: number, end: number): number => end - start + 1;', 'const lengthOf = (start: number, end: number): number => end - start;'],
    ['the subregion number is dropped', 'subregion === null ? `Kept by antiSMASH in ${entry.sourceId}.` : `Kept by antiSMASH as subregion ${subregion} of ${entry.sourceId}.`', '`Kept by antiSMASH in ${entry.sourceId}.`'],
    ['the dropped sentence is reworded', "'Not kept by antiSMASH: its containment filter dropped it, because it lies wholly inside a larger prediction for the same anchor.'", "'Not kept by antiSMASH.'"],
    ['the intro is reworded', 'This list adds no tool to the consensus tier and moves no border of the BGC.', 'This list adds a tool to the consensus tier.'],
    ['the rule is invented', 'rule: ruleWords(selection.method),', "rule: ruleWords(selection.method) ?? 'FunSuite heuristic: most genes',"],
    ['the set-aside words say predictions for one', "setAside.length === 0 ? null : `${plural(setAside.length, 'other prediction', 'other predictions')} for ${anchor}`", "setAside.length === 0 ? null : `${setAside.length} other predictions for ${anchor}`"],
    ['the breakdown counts antiSMASH twice', "antismashDropped > 0 ? `antiSMASH dropped ${antismashDropped}` : null,", "antismashDropped > 0 ? `antiSMASH dropped ${antismashDropped + clustersNotKept}` : null,"],
    ['the summary leaves the implementations out', "`${plural(views.length, 'prediction', 'predictions')} for ${plural(groups.length, 'anchor gene', 'anchor genes')} (${parts.join(', ')})`", "`${plural(views.length, 'prediction', 'predictions')} for ${plural(groups.length, 'anchor gene', 'anchor genes')}`"],
    ['the summary counts predictions as anchors', "plural(groups.length, 'anchor gene', 'anchor genes')", "plural(views.length, 'anchor gene', 'anchor genes')"],
    // the borders
    ['two different border pairs are said to be the same', 'if (!same) return CASSIS_BOUNDARY_SENTENCES.bordersDiffer;', 'if (false) return CASSIS_BOUNDARY_SENTENCES.bordersDiffer;'],
    ['a pair only one implementation names is overlooked', 'antismash.size === cassisPl.size && [...antismash].every((pair) => cassisPl.has(pair))', '[...antismash].every((pair) => cassisPl.has(pair))'],
    ['one implementation gets a sentence', 'if (antismash.size === 0 || cassisPl.size === 0) return null;', 'if (antismash.size === 0 && cassisPl.size === 0) return null;'],
    ['the border sentence uses the dropped entries too', 'bordersSentence(shownEntries)', 'bordersSentence(list)'],
    // the axis and the strips
    ['the axis is the predictions\' span only', 'const axisStart = hasBgcSpan ? Math.min(bgcStart, lowest) : lowest;', 'const axisStart = lowest;'],
    ['the axis is clipped to the BGC', 'const axisEnd = hasBgcSpan ? Math.max(bgcEnd, highest) : highest;', 'const axisEnd = hasBgcSpan ? bgcEnd : highest;'],
    ['the axis is never said to be widened', 'const widened = hasBgcSpan && (axisStart !== bgcStart || axisEnd !== bgcEnd);', 'const widened = false;'],
    ['the strip starts at the BGC\'s start of the axis wrongly', 'leftPct: roundPct(((entry.start - axisStart) / axisLength) * 100),', 'leftPct: roundPct(((entry.start - axisStart + 1) / axisLength) * 100),'],
    ['the strip width is end minus start', 'widthPct: roundPct((lengthOf(entry.start, entry.end) / axisLength) * 100),', 'widthPct: roundPct(((entry.end - entry.start) / axisLength) * 100),'],
    // the order
    ['cassis.pl comes before antiSMASH', "const ORDER: Record<CassisImplementation, number> = { antismash: 0, cassis_pl: 1, other: 2 };", "const ORDER: Record<CassisImplementation, number> = { antismash: 1, cassis_pl: 0, other: 2 };"],
    ['the groups are sorted by anchor', 'const groups = [...byAnchor.entries()].map(', 'const groups = [...byAnchor.entries()].sort((a, b) => b[0].localeCompare(a[0])).map('],
    // the island's name (T418)
    ['the island is named by an entry of any implementation', "entry.implementation === 'cassis_pl' && entry.start === start", 'entry.start === start'],
    ['the island is named by the start alone', 'entry.start === start && entry.end === end);', 'entry.start === start);'],
    ['the island is named by the end alone', "entry.implementation === 'cassis_pl' && entry.start === start && entry.end === end);", "entry.implementation === 'cassis_pl' && entry.end === end);"],
    ['the island is named in antiSMASH\'s words', '${CASSIS_ISLAND_WORDS}: a prediction of ${CASSIS_PL_WORDS}, anchor gene', '${CASSIS_ISLAND_WORDS}: a prediction of ${ANTISMASH_WORDS}, anchor gene'],
    ['the island is named without its method', ', method ${drawn[0].method}, ${words}`', ', ${words}`'],
    ['the island is named without its anchor gene', 'anchor gene ${drawn[0].anchor}, method', 'method'],
    ['the island span is the end minus the start', 'const words = spanWords(start, end);', 'const words = spanWords(start, end - 1);'],
    ['the island with no list is named for an anchor it invents', 'if (drawn.length === 0) return `${CASSIS_ISLAND_WORDS}: a prediction of ${CASSIS_PL_WORDS}, ${words}`;', 'if (drawn.length === 0) return `${CASSIS_ISLAND_WORDS}: a prediction of ${CASSIS_PL_WORDS}, anchor gene ?, ${words}`;'],
    ['the island with no list gets no name', 'if (drawn.length === 0) return `${CASSIS_ISLAND_WORDS}: a prediction of ${CASSIS_PL_WORDS}, ${words}`;', 'if (drawn.length === 0) return null;'],
    ['the island names only the first of two predictions', 'if (drawn.length === 1) {', 'if (drawn.length >= 1) {'],
    ['the island names two predictions as one', 'const each = drawn.map((entry) =>', 'const each = drawn.slice(0, 1).map((entry) =>'],
    ['a BGC with no span is given a name', 'if (!Array.isArray(span) || span.length !== 2) return null;', ''],
    ['a span of nothing is read', 'if (start === null || end === null || end < start) return null;', 'if (start === null || end === null) return null;'],
    // details
    ['antiSMASH\'s motif score is captioned as one E-value', "motif_score (the sum of the two border motifs' MEME E-values, lower is better)", 'motif_score (a MEME E-value)'],
    ['cassis.pl\'s motif scores lose their caption', "const type = textOf(metadata.motif_score_type) ?? 'motif_scores';", "const type = 'MEME E-value';"],
    ['the note is lost', 'note = textOf(metadata.note);', 'note = null;'],
    ['a zero is not a value', "if (typeof value === 'number' && Number.isFinite(value)) return String(value);", "if (typeof value === 'number' && Number.isFinite(value) && value !== 0) return String(value);"],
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
