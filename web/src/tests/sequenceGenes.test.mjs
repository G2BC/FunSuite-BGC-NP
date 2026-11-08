// T639 and T640 (the user's requirement of 2026-11-01: every gene of a Gene Prediction sequence shown on the BGC Mining and the BGC Annotate pages): the readers
// `utils/sequenceGenes.ts` (the sequence's genes for BGC Mining's page and the count line of BGC Annotate's), `stepZeroGenes` / `corefinderLabels` of `utils/annotationRecord.ts` (the
// join of the genes of the BGCs and the genes outside them, with CoreFinder's label) and `utils/sequenceTrack.ts` (the geometry of the whole-sequence track), without a browser.
// The records are REAL: `sequenceGenes.records.json` is the merged dataset of the reference Starship SSB000756.1 (62,273 bp, 35 genes, one f-BGM call on g00090 as BGC_001, CoreFinder over the
// 35 CDS, made 2026-11-01 by the T632 code), each gene cut down to the fields the readers use, with the three components of `starshipComponents.records.json` (the same sequence).
// DERIVED from it, by editing the record, and said so where used: a whole-sequence BGC (the tree of SSB000034.1 no longer exists), a report that predates `genes_outside_bgcs`, a genome, a
// shortfall (a gene with no summary, a gene with no label, a kept count that differs). SYNTHETIC: a 400-gene sequence of 697,938 bp (the largest curated Starship) for the long track.
import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as sg from '../utils/sequenceGenes.ts';
import * as st from '../utils/sequenceTrack.ts';
import { OUTSIDE_GENES_NOT_RECORDED, corefinderCell, corefinderHeading, corefinderLabels, stepZeroGenes } from '../utils/annotationRecord.ts';
import { svgTextMetrics } from '../utils/svgText.ts';
import { WHOLE_SEQUENCE_TAG } from '../utils/wholeSequence.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
import { R, clone, report, syntheticSequence, wholeSequenceReport } from './sequenceGenesFixtures.mjs';

const rowOf = (view, suffix) => view.rows.find((row) => row.locusTag.endsWith(suffix));

describe('BGC Mining lists every gene of the Gene Prediction sequence, from the record (T639)', () => {
  const view = sg.sequenceGenesView(report());

  it('reads all 35 genes of SSB000756.1 in coordinate order: one in BGC_001, 34 outside every BGC', () => {
    assert.strictEqual(view.state, 'genes');
    assert.strictEqual(view.heading, 'The sequence: 35 genes (1 in BGCs, 34 outside every BGC)');
    assert.deepStrictEqual(view.counts, { total: 35, inBgcs: 1, inWhole: 0, outside: 34 });
    assert.strictEqual(view.sequenceId, 'SSB000756.1');
    assert.strictEqual(view.length, 62_273);
    assert.strictEqual(view.rows.length, 35);
    assert.deepStrictEqual(view.rows.map((row) => row.start), [...view.rows.map((row) => row.start)].sort((a, b) => a - b), 'coordinate order');
    const inBgc = view.rows.filter((row) => row.bgcIds.length > 0);
    assert.deepStrictEqual(inBgc.map((row) => [row.locusTag, row.bgcIds]), [['SSB000756.1_g00090', ['BGC_001_SSB000756.1']]]);
    assert.strictEqual(view.rows.filter((row) => row.bgcIds.length === 0).length, 34);
    assert.strictEqual(view.noBgcDetected, null, 'a detector called BGC_001');
  });

  it('names the BGC Mining detector of the gene in the BGC and none for the others', () => {
    assert.deepStrictEqual(rowOf(view, 'g00090').detectors, ['f-BGM']);
    assert.ok(view.rows.filter((row) => row.bgcIds.length === 0).every((row) => row.detectors.length === 0));
  });

  it('carries CoreFinder\'s label on all 35 genes, the gene of the BGC included, and the scope of its run once, in the heading (T772b)', () => {
    assert.ok(view.rows.every((row) => row.corefinder !== null && !/scope|sequence/.test(row.corefinder)));
    assert.strictEqual(view.corefinderHeading, 'CoreFinder (whole sequence)');
    assert.strictEqual(rowOf(view, 'g00090').corefinder, 'other');
    assert.strictEqual(rowOf(view, 'g00100').corefinder, 'biosynthetic-additional');
  });

  it('marks the two captains with their state and the myb component, and nothing else', () => {
    const marked = view.rows.filter((row) => row.marks.length > 0);
    assert.deepStrictEqual(
      marked.map((row) => [row.locusTag.replace('SSB000756.1_', ''), row.marks.map((mark) => [mark.kind, mark.text, mark.state?.word])]),
      [
        ['g00010', [['captain', 'Captain prometheusFam', 'Intact']]],
        ['g00210', [['captain', 'Captain prometheusFam', 'Disrupted']]],
        ['g00350', [['component', 'myb component', 'Intact']]],
      ],
    );
  });

  it('draws the BGC as a band over the sequence and counts the BGC that no detector called apart', () => {
    assert.deepStrictEqual(view.bands, [{ id: 'BGC_001_SSB000756.1', start: 19_996, end: 20_978, whole: false, label: 'BGC_001_SSB000756.1' }]);
  });

  it('says a captain-family gene when starfish called none and the Pfam entry hit it, and uses the dataset\'s word', () => {
    const r = report((x) => {
      x.starfish_captains = [];
      x.starship_captain_candidates = [x.starship_captain_candidates[0]];
      x.starship_components = null;
    });
    const v = sg.sequenceGenesView(r);
    assert.deepStrictEqual(rowOf(v, 'g00010').marks, [{ kind: 'family_domain', text: 'Captain-family domain DUF3435', state: null }]);
    assert.strictEqual(v.captainWords.singular, 'captain', 'a Starship sequence has captains, not candidate captains');
  });

  it('is a whole-sequence BGC, never a detection: all 35 genes under the dashed band, no detector, "No BGC detected" (DERIVED from the real record)', () => {
    const v = sg.sequenceGenesView(wholeSequenceReport());
    assert.strictEqual(v.state, 'genes');
    assert.strictEqual(v.heading, 'The sequence: 35 genes (35 in the whole-sequence BGC, which no detector called)');
    assert.deepStrictEqual(v.counts, { total: 35, inBgcs: 0, inWhole: 35, outside: 0 });
    assert.strictEqual(v.noBgcDetected, 'No BGC detected: 0 of 35 genes in a detected BGC');
    assert.deepStrictEqual(v.bands, [{ id: 'BGC_001_SSB000756.1', start: 1, end: 62_273, whole: true, label: WHOLE_SEQUENCE_TAG }]);
    assert.ok(v.rows.every((row) => row.wholeSequenceOnly && row.detectors.length === 0 && row.bgcIds.length === 1));
  });

  it('says "No BGC detected" when the sequence has no BGC at all (DERIVED: the whole-sequence rule did not apply)', () => {
    const v = sg.sequenceGenesView(
      report((r) => {
        r.genes_outside_bgcs.push(...r.bgcs[0].genes.map((g) => ({ ...g, scaffold: 'SSB000756.1' })));
        r.bgcs = [];
      }),
    );
    assert.strictEqual(v.state, 'genes');
    assert.strictEqual(v.heading, 'The sequence: 35 genes (35 outside every BGC)');
    assert.strictEqual(v.noBgcDetected, 'No BGC detected: 0 of 35 genes in a detected BGC');
    assert.deepStrictEqual(v.bands, []);
  });

  it('says "No BGC detected" when a lone f-BGM call was set aside as evidence (T641): the whole-sequence BGC is all the dataset has, though tool_runs still counts the call (DERIVED)', () => {
    const r = wholeSequenceReport();
    r.metadata.tool_runs = { 'f-BGM': { status: 'ran', predictions: 1 } };
    r.metadata.fbgm_evidence_only = {
      method: 'funsuite-heuristic:fbgm-step0-evidence-only',
      rule_version: '1',
      enabled: true,
      records: [{ tool_name: 'f-BGM', original_id: 'BGC_1', scaffold: 'SSB000756.1', start: 19_996, end: 20_978, genes: ['SSB000756.1_g00090'], putative_core_enzyme: [] }],
    };
    const v = sg.sequenceGenesView(r);
    assert.strictEqual(v.noBgcDetected, 'No BGC detected: 0 of 35 genes in a detected BGC');
    assert.strictEqual(v.heading, 'The sequence: 35 genes (35 in the whole-sequence BGC, which no detector called)');
  });

  it('keeps the existing words for a Gene Prediction report that predates the genes outside the BGCs, and lists none (DERIVED)', () => {
    const v = sg.sequenceGenesView(report((r) => delete r.genes_outside_bgcs));
    assert.deepStrictEqual(v, { state: 'not_recorded', note: OUTSIDE_GENES_NOT_RECORDED });
  });

  it('draws nothing new for a genome (DERIVED: no input from Gene Prediction)', () => {
    const genome = report((r) => {
      delete r.metadata.input_from_step;
      delete r.genes_outside_bgcs;
    });
    assert.deepStrictEqual(sg.sequenceGenesView(genome), { state: 'not_applicable' });
    assert.strictEqual(sg.geneCountView(genome), null);
    assert.deepStrictEqual(sg.sequenceGenesView(null), { state: 'not_applicable' });
    assert.strictEqual(corefinderLabels(genome.metadata, false), null, 'a genome\'s table shows no CoreFinder line');
  });

  it('falls back to the gene\'s own origins for the detectors in a report that records no detector support, annotators left out (DERIVED)', () => {
    const r = report((x) => {
      const gene = x.bgcs[0].genes[0];
      delete gene.detector_support;
      gene.origins = [{ tool_name: 'antiSMASH' }, { tool_name: 'CoreFinder' }, { tool_name: 'BiG-SCAPE' }];
    });
    assert.deepStrictEqual(rowOf(sg.sequenceGenesView(r), 'g00090').detectors, ['antiSMASH']);
  });

  it('words a gene a window of a long sequence labelled with the scope "window", the run-level word staying "sequence" (T637)', () => {
    const r = report((x) => {
      x.genes_outside_bgcs[0].annotations.corefinder_window = 2;
      x.genes_outside_bgcs[1].annotations.corefinder_window = 0; // not a window index: the run's word
    });
    const v = sg.sequenceGenesView(r);
    assert.strictEqual(r.metadata.corefinder.scope, 'sequence');
    // T772b: a row prints the label alone, and `window` only for a gene a window labelled; the run's scope is the column heading, said once
    assert.strictEqual(rowOf(v, 'g00010').corefinder, 'other (window)');
    assert.strictEqual(rowOf(v, 'g00020').corefinder, 'other');
    assert.strictEqual(v.corefinderHeading, 'CoreFinder (whole sequence)');
    assert.strictEqual(corefinderCell(r.genes_outside_bgcs[0], corefinderLabels(r.metadata, true)), 'other (window)');
    assert.strictEqual(corefinderCell(r.genes_outside_bgcs[2], corefinderLabels(r.metadata, true)), 'other');
    assert.strictEqual(corefinderHeading(corefinderLabels({ corefinder: { scope: 'recorded-word' } }, true)), 'CoreFinder (recorded-word scope)');
    assert.strictEqual(corefinderHeading(corefinderLabels({}, true)), 'CoreFinder');
    assert.strictEqual(corefinderCell({ annotations: {} }, corefinderLabels(r.metadata, true)), null);
  });
});

describe('BGC Annotate\'s step page reconciles the counts and lists every gene in one table (T640)', () => {
  it('joins the gene of the BGC and the 34 outside it into 35 rows in coordinate order, each with its BGC or none', () => {
    const all = stepZeroGenes(report(), true);
    assert.strictEqual(all.state, 'genes');
    assert.strictEqual(all.genes.length, 35);
    assert.deepStrictEqual(all.genes.map((row) => row.gene.start), [...all.genes.map((row) => row.gene.start)].sort((a, b) => a - b));
    assert.strictEqual(all.inBgcs, 1);
    assert.strictEqual(all.outside, 34);
    assert.strictEqual(all.labelled, 35);
    assert.strictEqual(all.annotated, 35);
    const placement = all.scope.placement;
    assert.deepStrictEqual(placement.bgcIds('SSB000756.1_g00090'), ['BGC_001_SSB000756.1']);
    assert.deepStrictEqual(placement.bgcIds('SSB000756.1_g00010'), []);
  });

  it('asks a gene\'s rows under its own BGC, or under the key of the genes outside every BGC, with one stable scope object for each key', () => {
    const { scope } = stepZeroGenes(report(), true);
    assert.strictEqual(scope.placement.evidenceScope('SSB000756.1_g00090').consolidated_id, 'BGC_001_SSB000756.1');
    assert.strictEqual(scope.placement.evidenceScope('SSB000756.1_g00010').consolidated_id, 'outside-bgcs');
    assert.strictEqual(scope.placement.evidenceScope('SSB000756.1_g00020'), scope.placement.evidenceScope('SSB000756.1_g00010'), 'the evidence hook compares scopes by identity');
  });

  it('reads the summaries as the union of the genes\' own (every gene is searched by the annotators its summary lists)', () => {
    const { scope } = stepZeroGenes(report(), true);
    assert.strictEqual(scope.annotation.locus_tags.length, 35);
    assert.ok(scope.annotation.tools_run.includes('reference_homology') || scope.annotation.tools_run.includes('merops'));
  });

  it('counts 35 / 35 / 35 on the real record: "Gene Prediction kept 35 genes; BGC Annotate annotated 35 (1 in BGCs, 34 outside every BGC); CoreFinder labelled 35."', () => {
    const view = sg.geneCountView(report());
    assert.strictEqual(view.line, 'Gene Prediction kept 35 genes; BGC Annotate annotated 35 (1 in BGCs, 34 outside every BGC); CoreFinder labelled 35.');
    assert.deepStrictEqual(view.warnings, []);
  });

  it('words the whole-sequence BGC as a unit of analysis in the count line (DERIVED)', () => {
    assert.strictEqual(sg.geneCountView(wholeSequenceReport()).line, 'Gene Prediction kept 35 genes; BGC Annotate annotated 35 (35 in the whole-sequence BGC, which no detector called); CoreFinder labelled 35.');
  });

  it('names the locus tags of a shortfall: a gene with no summary, a gene with no label (DERIVED)', () => {
    const r = report((x) => {
      delete x.genes_outside_bgcs[0].annotation;
      delete x.genes_outside_bgcs[1].annotations.corefinder_function;
      delete x.genes_outside_bgcs[2].annotations.corefinder_function;
    });
    const view = sg.geneCountView(r);
    assert.strictEqual(view.line, 'Gene Prediction kept 35 genes; BGC Annotate annotated 34 (1 in BGCs, 33 outside every BGC); CoreFinder labelled 33.');
    assert.deepStrictEqual(view.warnings, [
      `BGC Annotate has no summary of 1 gene: ${r.genes_outside_bgcs[0].locus_tag}.`,
      `CoreFinder gave no label to 2 genes: ${r.genes_outside_bgcs[1].locus_tag}, ${r.genes_outside_bgcs[2].locus_tag}.`,
    ]);
  });

  it('says a gene Gene Prediction kept that the dataset does not list, with the two counts (DERIVED: 36 kept)', () => {
    const r = report((x) => {
      x.metadata.gene_prediction.gene_count = 36;
    });
    assert.deepStrictEqual(sg.geneCountView(r).warnings, ['Gene Prediction kept 36 genes and this dataset lists 35.']);
  });

  it('does not name every gene when CoreFinder skipped the sequence: its own line says why (DERIVED)', () => {
    const r = report((x) => {
      x.metadata.corefinder = { status: 'skipped', scope: 'sequence', reason: 'CoreFinder was not run on sequence S: it has 130 CDS, above the 127-CDS cap', sequences: [] };
      for (const gene of [...x.genes_outside_bgcs, ...x.bgcs[0].genes]) delete gene.annotations.corefinder_function;
    });
    const view = sg.geneCountView(r);
    assert.match(view.line, /CoreFinder labelled 0\.$/);
    assert.deepStrictEqual(view.warnings, []);
  });

  it('caps the names of a long shortfall at ten and counts the rest (DERIVED)', () => {
    const r = report((x) => {
      for (const gene of x.genes_outside_bgcs.slice(0, 15)) delete gene.annotation;
    });
    const [warning] = sg.geneCountView(r).warnings;
    assert.match(warning, /^BGC Annotate has no summary of 15 genes: .* and 5 more\.$/);
    assert.strictEqual(warning.split(', ').length, 10);
  });
});

describe('the whole-sequence track keeps a long sequence usable (T639; SYNTHETIC: 400 genes over 697,938 bp)', () => {
  const view = sg.sequenceGenesView(syntheticSequence());
  const metrics = svgTextMetrics(1);
  const boxes = (geometry) => geometry.ruler.ticks.map((tick) => tick.box).filter((box) => box !== null);

  it('lists 400 genes, 10 of them in the one BGC, and draws a shape for each at every zoom', () => {
    assert.strictEqual(view.counts.total, 400);
    for (const zoom of [1, 8, 32]) {
      const geometry = st.sequenceTrackLayout(view, 1000 * zoom, metrics);
      assert.strictEqual(geometry.genes.length, 400);
      assert.ok(geometry.genes.every((gene) => Number.isFinite(gene.x1) && gene.x1 >= 0 && gene.x2 > gene.x1 && gene.x2 <= geometry.width + st.BOX_MIN_PX), `every gene lies inside the canvas at x${zoom}`);
      assert.ok(geometry.genes.every((gene) => /^M [-\d. ]+( L [-\d. ]+)+ Z$/.test(gene.path)));
    }
  });

  it('draws a gene narrower than an arrow head as a plain box and a wide one as an arrow in its direction', () => {
    const narrow = st.sequenceTrackLayout(view, 1000, metrics).genes;
    assert.ok(narrow.every((gene) => gene.x2 - gene.x1 < st.ARROW_MIN_PX));
    assert.ok(narrow.every((gene) => (gene.path.match(/ L /g) ?? []).length === 3), 'four corners: a box');
    const wide = st.sequenceTrackLayout(view, 32_000, metrics).genes;
    assert.ok(wide.every((gene) => gene.x2 - gene.x1 >= st.ARROW_MIN_PX));
    assert.ok(wide.every((gene) => (gene.path.match(/ L /g) ?? []).length === 4), 'five corners: an arrow');
  });

  it('keeps the ruler\'s labels apart and distinct at every zoom, and leaves out what does not fit', () => {
    for (const zoom of [1, 4, 32]) {
      const ruler = st.sequenceTrackLayout(view, 1000 * zoom, metrics).ruler;
      const placed = ruler.ticks.filter((tick) => tick.box !== null);
      assert.ok(placed.length >= 2, `a ruler at x${zoom} has labels`);
      assert.strictEqual(new Set(placed.map((tick) => tick.label)).size, placed.length, 'no two labels read the same');
      const sorted = boxes(st.sequenceTrackLayout(view, 1000 * zoom, metrics)).sort((a, b) => a.x1 - b.x1);
      for (let i = 1; i < sorted.length; i += 1) assert.ok(sorted[i].x1 >= sorted[i - 1].x2, 'no label over another');
    }
  });

  it('labels both captains under their marks without covering one another, at every zoom', () => {
    for (const zoom of [1, 32]) {
      const marks = st.sequenceTrackLayout(view, 1000 * zoom, metrics).marks;
      assert.strictEqual(marks.length, 2);
      const labels = marks.map((mark) => mark.label).filter((label) => label !== null).sort((a, b) => a.x1 - b.x1);
      assert.ok(labels.length >= 1);
      for (let i = 1; i < labels.length; i += 1) assert.ok(labels[i].x1 >= labels[i - 1].x2, 'no label over another');
    }
  });

  it('steps the zoom through the levels a box can hold and never makes a drawing wider than 40,000 px', () => {
    assert.deepStrictEqual(st.zoomLevels(1000), [1, 2, 4, 8, 16, 32]);
    assert.deepStrictEqual(st.zoomLevels(1500), [1, 2, 4, 8, 16]);
    assert.deepStrictEqual(st.zoomLevels(320), [1, 2, 4, 8, 16, 32]);
    assert.strictEqual(st.canvasWidthAt(1000.7, 1), 1000, 'rounded down: the box does not scroll at rest');
    assert.strictEqual(st.canvasWidthAt(1000.7, 4), 4000);
    assert.strictEqual(st.canvasWidthAt(null, 1), 980);
    assert.strictEqual(st.canvasWidthAt(100, 1), st.MIN_CANVAS_PX);
    for (const width of [320, 390, 1000, 1280, 1600]) for (const level of st.zoomLevels(width)) assert.ok(st.canvasWidthAt(width, level) <= st.MAX_CANVAS_PX);
  });

  it('pages the table by 50: a sequence of 400 genes is eight pages and the real Starship is one', () => {
    assert.strictEqual(Math.ceil(view.rows.length / 50), 8);
    assert.strictEqual(Math.ceil(sg.sequenceGenesView(report()).rows.length / 50), 1);
  });
});

describe('the whole-sequence track of the real Starship', () => {
  const view = sg.sequenceGenesView(report());
  const geometry = st.sequenceTrackLayout(view, 1000, svgTextMetrics(1));

  it('draws 35 genes in three groups, the BGC as a band with its words beside it and the three marks labelled', () => {
    assert.strictEqual(geometry.genes.length, 35);
    assert.deepStrictEqual(
      [...new Set(geometry.genes.map((gene) => gene.group))].sort(),
      ['bgc', 'outside'],
    );
    assert.strictEqual(geometry.genes.filter((gene) => gene.group === 'bgc').length, 1);
    assert.strictEqual(geometry.bands.length, 1);
    assert.ok(geometry.bands[0].text !== null, 'a 983 bp band is 16 px wide: its id goes beside it');
    assert.strictEqual(geometry.bands[0].text.anchor, 'start');
    assert.deepStrictEqual(geometry.marks.map((mark) => mark.kind), ['captain', 'captain', 'component']);
    assert.ok(geometry.marks.every((mark) => mark.label !== null));
  });

  it('puts a whole-sequence band over the whole axis and words it, not the id', () => {
    const whole = sg.sequenceGenesView(wholeSequenceReport());
    const g = st.sequenceTrackLayout(whole, 1000, svgTextMetrics(1));
    assert.strictEqual(g.bands[0].x1, 0);
    assert.ok(Math.abs(g.bands[0].x2 - 1000) < 1e-9);
    assert.strictEqual(g.bands[0].text.value, WHOLE_SEQUENCE_TAG);
    assert.ok(g.genes.every((gene) => gene.group === 'whole'));
  });

  it('is a plain figure: no band, no mark row when the sequence has none', () => {
    const none = sg.sequenceGenesView(report((r) => {
      r.genes_outside_bgcs.push(...r.bgcs[0].genes.map((g) => ({ ...g, scaffold: 'SSB000756.1' })));
      r.bgcs = [];
      r.starfish_captains = [];
      r.starship_captain_candidates = [];
      r.starship_components = null;
    }));
    const g = st.sequenceTrackLayout(none, 1000, svgTextMetrics(1));
    assert.strictEqual(g.bandsY, null);
    assert.strictEqual(g.marksY, null);
    assert.strictEqual(g.genesY, st.RULER_HEIGHT);
    assert.ok(g.height < geometry.height);
  });
});

describe('the battery can fail: mutated copies of the readers disagree with it (T639, T640)', () => {
  const utils = path.join(here, '..', 'utils');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-sequence-genes-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const abs = (name) => pathToFileURL(path.join(utils, name)).href;
  let n = 0;
  const loadMutant = async (file, from, to) => {
    const source = fs.readFileSync(path.join(utils, file), 'utf-8');
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/${file} no longer has this shape)`);
    // the copy sits in a temporary directory: its siblings are named by absolute address
    const body = source.replace(from, to).replace(/from '(\.\/[A-Za-z]+\.ts)'/g, (_, rel) => `from '${abs(rel.slice(2))}'`);
    const out = path.join(dir, `mutant-${n++}-${file.replace(/\.ts$/, '')}.ts`);
    fs.writeFileSync(out, body);
    return import(pathToFileURL(out).href);
  };
  const outputs = (m) =>
    JSON.stringify([
      m.sequenceGenesView(report()),
      m.sequenceGenesView(wholeSequenceReport()),
      m.sequenceGenesView(report((r) => delete r.genes_outside_bgcs)),
      m.geneCountView(report()),
      m.geneCountView(wholeSequenceReport()),
      m.geneCountView(report((r) => { delete r.genes_outside_bgcs[0].annotation; delete r.genes_outside_bgcs[1].annotations.corefinder_function; })),
      m.geneCountView(report((r) => { r.metadata.gene_prediction.gene_count = 36; })),
      // a report with no detector support: the gene's own origins name the detectors, annotators left out
      m.sequenceGenesView(report((r) => { const g = r.bgcs[0].genes[0]; delete g.detector_support; g.origins = [{ tool_name: 'antiSMASH' }, { tool_name: 'CoreFinder' }]; })).rows.map((row) => row.detectors),
      // a detector's support left on a gene of the whole-sequence BGC
      m.sequenceGenesView(report((r) => { const w = wholeSequenceReport(); r.bgcs = w.bgcs; r.genes_outside_bgcs = []; r.bgcs[0].genes[r.bgcs[0].genes.findIndex((g) => g.locus_tag.endsWith('g00090'))].detector_support = clone(R.bgcs[0].genes[0].detector_support); })).rows.map((row) => row.detectors),
      // CoreFinder skipped the sequence: no label, one line of its own, no shortfall named
      m.geneCountView(report((r) => { r.metadata.corefinder = { status: 'skipped', scope: 'sequence', reason: 'cap', sequences: [] }; for (const g of [...r.genes_outside_bgcs, ...r.bgcs[0].genes]) delete g.annotations.corefinder_function; })),
      // a long shortfall
      m.geneCountView(report((r) => { for (const g of r.genes_outside_bgcs.slice(0, 15)) delete g.annotation; })),
    ]);
  const real = outputs(sg);

  const READER = [
    ['a detector is read from the annotators too', ".filter((name) => !isAnnotatorTool(name))", ''],
    ['the detectors of a whole-sequence BGC are listed', 'detectors: detected.length > 0 ? detectorsOf(gene) : [],', 'detectors: detectorsOf(gene),'],
    ['the whole-sequence BGC is counted as detected', 'inBgcs: genes.filter((gene) => gene.bgcIds.length > 0 && !wholeOnly(gene.bgcIds)).length,', 'inBgcs: genes.filter((gene) => gene.bgcIds.length > 0).length,'],
    ['"No BGC detected" is said for a detected BGC', 'detected === 0 ?', 'detected >= 0 ?'],
    ['the whole-sequence band keeps the BGC id', 'label: wholeIds.has(bgc.consolidated_id) ? WHOLE_SEQUENCE_TAG : bgc.consolidated_id,', 'label: bgc.consolidated_id,'],
    ['the captain is worded as a candidate', 'text: captain.captain_family ? `${words.Singular} ${captain.captain_family}` : `${words.Singular}, no family hit`,', 'text: captain.captain_family ? `Candidate captain ${captain.captain_family}` : `Candidate captain, no family hit`,'],
    ['the YR component is not joined to the captain', "row.family === 'tyr' && row.gene === captain.gene_id", 'false'],
    ['the length is the farthest gene, not the sequence', 'length: summary?.input_length_bp ?? farthest,', 'length: farthest,'],
    ['the kept count is not compared', 'if (kept !== null && kept !== total)', 'if (false)'],
    ['a label shortfall is said when CoreFinder skipped the sequence', "if (all.corefinder.state === 'ran' && all.withoutLabel.length > 0) {", 'if (all.withoutLabel.length > 0) {'],
    ['the names of a shortfall are not capped', 'tags.length <= NAMED_TAGS_MAX ?', 'true ?'],
    ['the line forgets the whole-sequence BGC', "if (counts.inWhole > 0) parts.push(`${counts.inWhole.toLocaleString('en-US')} in the whole-sequence BGC, which no detector called`);", ''],
  ];
  for (const [name, from, to] of READER) {
    it(`notices: ${name}`, async () => {
      const mutant = await loadMutant('sequenceGenes.ts', from, to);
      assert.notStrictEqual(outputs(mutant), real, `the battery did not notice: ${name}`);
    });
  }

  const RECORD = [
    ['a gene of a BGC is also listed outside it', 'if (!byTag.has(gene.locus_tag))', 'if (true)'],
    ['the genes are not in coordinate order', 'a.scaffold.localeCompare(b.scaffold) || a.gene.start - b.gene.start || a.gene.end - b.gene.end || a.gene.locus_tag.localeCompare(b.gene.locus_tag)', '0'],
    ['a gene in two BGCs keeps one id', 'else if (!known.bgcIds.includes(bgc.consolidated_id)) known.bgcIds.push(bgc.consolidated_id);', ''],
    ['a gene with no label counts as labelled', 'const withLabel = genes.filter((row) => geneCorefinderLabel(row.gene) !== null);', 'const withLabel = genes;'],
    ['a gene with no summary counts as annotated', 'const summarised = genes.filter((row) => isObject(row.gene.annotation));', 'const summarised = genes;'],
    ['the scope word is typed', 'return isObject(record) ? text(record.scope) : null;', "return 'sequence';"],
    ['a gene a window labelled is worded with the run\'s scope', "return typeof window === 'number' && Number.isFinite(window) && window >= 1 ? 'window' : labels.scope;", 'return labels.scope;'],
    ['any number is a window index', 'window >= 1 ?', 'window >= 0 ?'],
    ['the evidence of a gene outside every BGC is asked under a BGC', "const key = bgcIdsOf.get(locusTag)?.[0] ?? OUTSIDE_BGCS_ID;", "const key = bgcIdsOf.get(locusTag)?.[0] ?? 'x';"],
    ['a genome gets the CoreFinder line', 'return fromGenePrediction ? { scope: corefinderScopeWord(metadata) } : null;', 'return { scope: corefinderScopeWord(metadata) };'],
    ['the heading has no scope', "return scope === 'sequence' ? 'CoreFinder (whole sequence)' : `CoreFinder (${scope} scope)`;", "return 'CoreFinder';"],
    ['a window gene is worded as the run', "geneCorefinderScope(gene, labels) === 'window' && labels.scope !== 'window' ? `${label} (window)` : label", 'label'],
  ];
  const recordOutputs = (m) => {
    const noGenes = report((r) => delete r.genes_outside_bgcs);
    const twice = report((r) => r.bgcs.push({ ...clone(r.bgcs[0]), consolidated_id: 'BGC_002_SSB000756.1' }));
    const all = m.stepZeroGenes(report(), true);
    const guarded = (f) => {
      try {
        return f();
      } catch (error) {
        return `threw ${error.message}`;
      }
    };
    return JSON.stringify([
      { ...all, scope: { ...all.scope, placement: undefined }, evidence: [all.scope.placement.evidenceScope('SSB000756.1_g00010').consolidated_id, all.scope.placement.evidenceScope('SSB000756.1_g00090').consolidated_id] },
      m.stepZeroGenes(noGenes, true),
      m.stepZeroGenes(twice, true).genes.map((row) => row.bgcIds),
      // the same gene in a BGC and in the list outside: it is in the BGC
      m.stepZeroGenes(report((r) => r.genes_outside_bgcs.push({ ...clone(r.bgcs[0].genes[0]), scaffold: 'SSB000756.1' })), true).genes.map((row) => row.bgcIds),
      guarded(() => {
        const v = m.stepZeroGenes(report((r) => { delete r.genes_outside_bgcs[0].annotation; delete r.genes_outside_bgcs[1].annotations.corefinder_function; }), true);
        return [v.annotated, v.labelled, v.withoutSummary, v.withoutLabel];
      }),
      m.corefinderCell({ annotations: { corefinder_function: 'other', corefinder_window: 2 } }, m.corefinderLabels(report().metadata, true)),
      m.corefinderCell({ annotations: { corefinder_function: 'other', corefinder_window: 0 } }, m.corefinderLabels(report().metadata, true)),
      m.corefinderHeading(m.corefinderLabels(report().metadata, true)),
      m.corefinderLabels({ corefinder: { scope: 'recorded-word' } }, true),
      m.corefinderLabels(report().metadata, false),
      m.corefinderLabels(report().metadata, true),
      m.corefinderCell(report().genes_outside_bgcs[0], m.corefinderLabels(report().metadata, true)),
    ]);
  };
  const recordReal = recordOutputs({ stepZeroGenes, corefinderLabels, corefinderCell, corefinderHeading });
  for (const [name, from, to] of RECORD) {
    it(`notices in the join: ${name}`, async () => {
      const mutant = await loadMutant('annotationRecord.ts', from, to);
      assert.notStrictEqual(recordOutputs(mutant), recordReal, `the battery did not notice: ${name}`);
    });
  }

  const TRACK = [
    ['a narrow gene is an arrow', 'if (x2 - x1 >= ARROW_MIN_PX) return geneArrowShape(x1, x2, y, height, strand).path;', 'return geneArrowShape(x1, x2, y, height, strand).path;'],
    ['the genes are not placed on the sequence\'s length', '(zeroBased / length) * canvasWidth', 'zeroBased * 0.01'],
    ['a whole-sequence gene is drawn as a detected one', "row.wholeSequenceOnly ? 'whole' : 'bgc'", "'bgc'"],
    ['a gene outside every BGC is drawn as one in a BGC', "row.bgcIds.length === 0 ? 'outside'", "false ? 'outside'"],
    ['the marks are not labelled', 'label: labels[index],', 'label: null,'],
    ['the zoom is not capped', 'Math.max(MIN_CANVAS_PX, Math.floor(viewWidth)) * level <= MAX_CANVAS_PX', 'true'],
  ];
  const trackOutputs = (m) => {
    const real = sg.sequenceGenesView(report());
    const long = sg.sequenceGenesView(syntheticSequence());
    const whole = sg.sequenceGenesView(wholeSequenceReport());
    return JSON.stringify([m.sequenceTrackLayout(real, 1000, svgTextMetrics(1)), m.sequenceTrackLayout(long, 1000, svgTextMetrics(1)), m.sequenceTrackLayout(long, 32_000, svgTextMetrics(1)), m.sequenceTrackLayout(whole, 1000, svgTextMetrics(1)), m.zoomLevels(1000), m.zoomLevels(1500)]);
  };
  const trackReal = trackOutputs(st);
  for (const [name, from, to] of TRACK) {
    it(`notices in the track: ${name}`, async () => {
      const mutant = await loadMutant('sequenceTrack.ts', from, to);
      assert.notStrictEqual(trackOutputs(mutant), trackReal, `the battery did not notice: ${name}`);
    });
  }
});

// T467 (board decision 84, option B): the detector support of ONE gene, for the evidence drawer's line. REAL records: g00090 of the Starship (f-BGM, `learned`) and the NC_007199.1
// consolidation of `bigscapeReference.records.json` (26 genes with a vector: 9 with two types of antiSMASH, 8 FunBGCeX, 8 antiSMASH alone, 1 that no detector predicted).
describe('The detector support of a gene is read in one place, by type, in the glossary\'s order (T467)', () => {
  const GENOME = JSON.parse(fs.readFileSync(path.join(here, 'bigscapeReference.records.json'), 'utf-8'));
  const genomeGenes = GENOME.bgcs.flatMap((bgc) => bgc.genes.filter((gene) => gene.detector_support));
  const display = { antiSMASH_8: 'antiSMASH', 'f-BGM': 'f-BGM', FunBGCeX: 'FunBGCeX' };
  const CODES = ['rule_hmm', 'curated_homology', 'learned', 'promoter', 'anchor'];

  it('names f-BGM\'s `learned` for the real gene of the Starship, with the Help glossary entry of the code', () => {
    const gene = R.bgcs[0].genes.find((g) => g.locus_tag.endsWith('g00090'));
    assert.deepStrictEqual(sg.geneDetectorSupport(gene), { types: [{ code: 'learned', glossary: 'Detector type: f-BGM (a learned model).', tools: ['f-BGM'] }], unclassified: [] });
  });

  it('gives every one of the 26 real genes of NC_007199.1 its recorded types in the glossary\'s order and the tools of each, and nothing for the one no detector predicted', () => {
    assert.strictEqual(genomeGenes.length, 26);
    let none = 0;
    for (const gene of genomeGenes) {
      const view = sg.geneDetectorSupport(gene);
      const support = gene.detector_support;
      if (support.detectors.length === 0) {
        none += 1;
        assert.strictEqual(view, null, gene.locus_tag);
        continue;
      }
      assert.deepStrictEqual(view.types.map((t) => t.code), [...support.support_types].sort((a, b) => CODES.indexOf(a) - CODES.indexOf(b)), gene.locus_tag);
      for (const type of view.types) {
        assert.deepStrictEqual(type.tools, [...new Set(support.detectors.filter((d) => d.detector_type === type.code).map((d) => display[d.tool_name]))], `${gene.locus_tag} ${type.code}`);
        assert.strictEqual(type.glossary, `Detector type: ${{ rule_hmm: 'antiSMASH (profile-HMM rules)', curated_homology: 'FunBGCeX (homology to curated fungal clusters)', learned: 'f-BGM (a learned model)', promoter: 'CASSIS (shared promoter motifs; counted with antiSMASH for a tier)', anchor: 'icsbgc (one anchor gene)' }[type.code]}.`);
      }
      assert.deepStrictEqual(view.unclassified, []);
    }
    assert.strictEqual(none, 1);
    const two = genomeGenes.find((g) => g.detector_support.support_types.length === 2);
    assert.deepStrictEqual(sg.geneDetectorSupport(two).types.map((t) => [t.code, t.tools]), [['rule_hmm', ['antiSMASH']], ['promoter', ['antiSMASH']]], 'CASSIS windows of antiSMASH are antiSMASH\'s, the type is the glossary\'s `promoter`');
  });

  it('draws nothing for a gene with no recorded support or no detector (DERIVED: the field removed or emptied)', () => {
    const gene = clone(R.bgcs[0].genes[0]);
    delete gene.detector_support;
    assert.strictEqual(sg.geneDetectorSupport(gene), null);
    gene.detector_support = null;
    assert.strictEqual(sg.geneDetectorSupport(gene), null);
    gene.detector_support = { method: 'funsuite-heuristic:gene-detector-support', support_types: [], tier_types: [], detectors: [], in_core: false, core_basis: [] };
    assert.strictEqual(sg.geneDetectorSupport(gene), null);
    assert.strictEqual(sg.geneDetectorSupport({}), null);
  });

  it('lists an unclassified detector by name and a code it does not know as recorded, after the known codes (DERIVED)', () => {
    const gene = clone(R.bgcs[0].genes[0]);
    gene.detector_support.support_types = ['future_type', 'learned'];
    gene.detector_support.detectors.push({ tool_name: 'future_tool', detector_type: 'future_type', prediction_ids: [], membership: ['listed'] }, { tool_name: 'icsbgc', detector_type: null, prediction_ids: [], membership: ['span'] }, { tool_name: 'icsbgc', detector_type: null, prediction_ids: [], membership: ['span'] });
    assert.deepStrictEqual(sg.geneDetectorSupport(gene), {
      types: [{ code: 'learned', glossary: 'Detector type: f-BGM (a learned model).', tools: ['f-BGM'] }, { code: 'future_type', glossary: null, tools: ['future_tool'] }],
      unclassified: ['ICSBGC'],
    });
  });

  it('is the only place a component or a view reads `detector_support`: no other source of the app does', () => {
    const readers = [];
    const walk = (dir) => {
      for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) {
          if (entry.name !== 'tests') walk(full);
        } else if (/\.tsx?$/.test(entry.name) && /\.detector_support\b/.test(fs.readFileSync(full, 'utf-8').replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, ''))) readers.push(path.relative(path.join(here, '..'), full));
      }
    };
    walk(path.join(here, '..'));
    assert.deepStrictEqual(readers, ['utils/sequenceGenes.ts']);
  });
});

describe('The battery can fail: mutated copies of the detector reader disagree with it (T467)', () => {
  const utils = path.join(here, '..', 'utils');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-detector-support-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const abs = (name) => pathToFileURL(path.join(utils, name)).href;
  let n = 0;
  const loadMutant = async (from, to) => {
    const source = fs.readFileSync(path.join(utils, 'sequenceGenes.ts'), 'utf-8');
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/sequenceGenes.ts no longer has this shape)`);
    const body = source.replace(from, to).replace(/from '(\.\/[A-Za-z]+\.ts)'/g, (_, rel) => `from '${abs(rel.slice(2))}'`);
    const out = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(out, body);
    return import(pathToFileURL(out).href);
  };
  const GENOME = JSON.parse(fs.readFileSync(path.join(here, 'bigscapeReference.records.json'), 'utf-8'));
  const genes = GENOME.bgcs.flatMap((bgc) => bgc.genes.filter((gene) => gene.detector_support));
  const edited = clone(R.bgcs[0].genes[0]);
  edited.detector_support.support_types = ['future_type', 'learned'];
  edited.detector_support.detectors.push(
    { tool_name: 'future_tool', detector_type: 'future_type', prediction_ids: [], membership: [] },
    { tool_name: 'icsbgc', detector_type: null, prediction_ids: [], membership: [] },
    { tool_name: 'f-BGM', detector_type: 'learned', prediction_ids: ['BGC_2'], membership: ['span'] }, // the same tool twice for one type
    { tool_name: 'icsbgc', detector_type: 'anchor', prediction_ids: [], membership: [] }, // a type that `support_types` does not list
  );
  const absent = clone(R.bgcs[0].genes[0]);
  delete absent.detector_support;
  const outputs = (m) => JSON.stringify([...genes.map((g) => m.geneDetectorSupport(g)), m.geneDetectorSupport(R.bgcs[0].genes[0]), m.geneDetectorSupport(edited), m.geneDetectorSupport(absent)]);
  const real = outputs(sg);
  const MUTANTS = [
    ['a gene with no detector gets an empty line', '|| support.detectors.length === 0) return null;', ') return null;'],
    ['a gene with no recorded support throws or draws', 'if (support === undefined || support === null ||', 'if (false ||'],
    ['the types are not in the glossary\'s order', '.sort((a, b) => rank(a) - rank(b) || a.localeCompare(b))', '.sort((a, b) => a.localeCompare(b))'],
    ['an unknown code comes first', 'return at < 0 ? DETECTOR_TYPE_ORDER.length : at;', 'return at;'],
    ['the glossary entry is lost', 'glossary: DETECTOR_TYPE_ORDER.includes(code) ? detectorTypeGlossary(code as DetectorType) : null,', 'glossary: null,'],
    ['an unknown code gets a glossary entry', 'glossary: DETECTOR_TYPE_ORDER.includes(code) ? detectorTypeGlossary(code as DetectorType) : null,', 'glossary: detectorTypeGlossary(code as DetectorType),'],
    ['the tool is not named as the Gene Prediction table names it', 'tools: [...new Set(detectors.filter((detector) => detector.detector_type === code).map((detector) => formatToolDisplayName(detector.tool_name)))],', 'tools: [...new Set(detectors.filter((detector) => detector.detector_type === code).map((detector) => detector.tool_name))],'],
    ['a tool is listed twice for a type', 'tools: [...new Set(detectors.filter((detector) => detector.detector_type === code).map((detector) => formatToolDisplayName(detector.tool_name)))],', 'tools: detectors.filter((detector) => detector.detector_type === code).map((detector) => formatToolDisplayName(detector.tool_name)),'],
    ['every tool is under every type', 'detectors.filter((detector) => detector.detector_type === code)', 'detectors'],
    ['an unclassified tool is dropped', 'const unclassified = [...new Set(detectors.filter((detector) => !detector.detector_type)', 'const unclassified = [...new Set(detectors.filter((detector) => false)'],
    ['the types of the detectors are not read', ', ...detectors.flatMap((detector) => (detector.detector_type ? [detector.detector_type] : []))', ''],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`notices: ${name}`, async () => {
      const mutant = await loadMutant(from, to);
      let noticed;
      try {
        noticed = outputs(mutant) !== real;
      } catch {
        noticed = true; // a mutant that breaks the reads is noticed too
      }
      assert.ok(noticed, `the battery did not notice: ${name}`);
    });
  }
});
