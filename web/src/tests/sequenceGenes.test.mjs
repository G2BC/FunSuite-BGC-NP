// T639 and T640 (the user's requirement of 2026-11-01: every gene of a Gene Prediction sequence shown on the BGC Mining and the BGC Annotate pages): the readers
// `utils/sequenceGenes.ts` (the sequence's genes for BGC Mining's page and the count line of BGC Annotate's), `stepZeroGenes` of `utils/annotationRecord.ts` (the
// join of the genes of the BGCs and the genes outside them) without a browser (the geometry of the whole-sequence track was retired with its page, T808).
// The records are REAL: `sequenceGenes.records.json` is the merged dataset of the reference Starship SSB000756.1 (62,273 bp, 35 genes, one f-BGM call on g00090 as BGC_001, made 2026-11-01 by the T632
// code; the keys T823 removed are removed from it, and the CoreFinder label of the genes outside the BGC, which CoreFinder no longer gives; `_source` says so), each gene cut down to the fields the readers use,
// with the three components of `starshipComponents.records.json` (the same sequence). DERIVED from it, by editing the record, and said so where used: a Starship no detector called a cluster on (no BGC, every gene outside),
// a report that predates `genes_outside_bgcs`, a genome, a shortfall (a gene with no summary, a kept count that differs). SYNTHETIC: a 400-gene sequence of 697,938 bp (the largest curated Starship) for the long track.
import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as sg from '../utils/sequenceGenes.ts';
import { OUTSIDE_GENES_NOT_RECORDED, geneCorefinderLabel, stepZeroGenes } from '../utils/annotationRecord.ts';
import { svgTextMetrics } from '../utils/svgText.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
import { R, clone, noBgcReport, report, syntheticSequence } from './sequenceGenesFixtures.mjs';

const rowOf = (view, suffix) => view.rows.find((row) => row.locusTag.endsWith(suffix));

describe('BGC Mining lists every gene of the Gene Prediction sequence, from the record (T639)', () => {
  const view = sg.sequenceGenesView(report());

  it('reads all 35 genes of SSB000756.1 in coordinate order: one in BGC_001, 34 outside every BGC', () => {
    assert.strictEqual(view.state, 'genes');
    assert.strictEqual(view.rows.length, 35);
    assert.deepStrictEqual(view.rows.map((row) => row.start), [...view.rows.map((row) => row.start)].sort((a, b) => a - b), 'coordinate order');
    const inBgc = view.rows.filter((row) => row.bgcIds.length > 0);
    assert.deepStrictEqual(inBgc.map((row) => [row.locusTag, row.bgcIds]), [['SSB000756.1_g00090', ['BGC_001_SSB000756.1']]]);
    assert.strictEqual(view.rows.filter((row) => row.bgcIds.length === 0).length, 34);
  });

  it('names the BGC Mining detector of the gene in the BGC and none for the others', () => {
    assert.deepStrictEqual(rowOf(view, 'g00090').detectors, ['f-BGM']);
    assert.ok(view.rows.filter((row) => row.bgcIds.length === 0).every((row) => row.detectors.length === 0));
  });

  it('carries CoreFinder\'s label on the gene of the BGC alone: it reads the cluster GenBank of a BGC a detector called, so a gene outside every BGC has none (T823)', () => {
    assert.strictEqual(rowOf(view, 'g00090').corefinder, 'other');
    assert.ok(view.rows.filter((row) => row.bgcIds.length === 0).every((row) => row.corefinder === null));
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

  it('says a captain-family gene when starfish called none and the Pfam entry hit it, and uses the dataset\'s word', () => {
    const r = report((x) => {
      x.starfish_captains = [];
      x.starship_captain_candidates = [x.starship_captain_candidates[0]];
      x.starship_components = null;
    });
    const v = sg.sequenceGenesView(r);
    assert.deepStrictEqual(rowOf(v, 'g00010').marks, [{ kind: 'family_domain', text: 'Captain-family domain DUF3435', state: null }]);
    assert.ok(!rowOf(v, 'g00010').marks[0].text.startsWith('Candidate'), 'a Starship sequence has captains, not candidate captains');
  });

  it('lists the 35 genes of a Starship no detector called a cluster on, each in no BGC and with no detector (DERIVED from the real record)', () => {
    const v = sg.sequenceGenesView(noBgcReport());
    assert.strictEqual(v.state, 'genes');
    assert.strictEqual(v.rows.length, 35);
    assert.ok(v.rows.every((row) => row.detectors.length === 0 && row.bgcIds.length === 0));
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
  });

  it('falls back to the gene\'s own origins for the detectors in a report that records no detector support, annotators left out (DERIVED)', () => {
    const r = report((x) => {
      const gene = x.bgcs[0].genes[0];
      delete gene.detector_support;
      gene.origins = [{ tool_name: 'antiSMASH' }, { tool_name: 'CoreFinder' }, { tool_name: 'BiG-SCAPE' }];
    });
    assert.deepStrictEqual(rowOf(sg.sequenceGenesView(r), 'g00090').detectors, ['antiSMASH']);
  });

  it('reads the label CoreFinder recorded on a gene, and none where it recorded none', () => {
    assert.strictEqual(geneCorefinderLabel(R.bgcs[0].genes[0]), 'other');
    assert.strictEqual(geneCorefinderLabel(R.genes_outside_bgcs[0]), null);
    assert.strictEqual(geneCorefinderLabel({ annotations: {} }), null);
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

  it('counts 35 / 35 on the real record: "Gene Prediction kept 35 genes; BGC Annotate annotated 35 (1 in BGCs, 34 outside every BGC)."', () => {
    const view = sg.geneCountView(report());
    assert.strictEqual(view.line, 'Gene Prediction kept 35 genes; BGC Annotate annotated 35 (1 in BGCs, 34 outside every BGC).');
    assert.deepStrictEqual(view.warnings, []);
  });

  it('says every gene is outside every BGC in the count line of a Starship no detector called a cluster on (DERIVED)', () => {
    assert.strictEqual(sg.geneCountView(noBgcReport()).line, 'Gene Prediction kept 35 genes; BGC Annotate annotated 35 (35 outside every BGC).');
  });

  it('names the locus tags of a shortfall: a gene with no summary (DERIVED)', () => {
    const r = report((x) => {
      delete x.genes_outside_bgcs[0].annotation;
    });
    const view = sg.geneCountView(r);
    assert.strictEqual(view.line, 'Gene Prediction kept 35 genes; BGC Annotate annotated 34 (1 in BGCs, 33 outside every BGC).');
    assert.deepStrictEqual(view.warnings, [`BGC Annotate has no summary of 1 gene: ${r.genes_outside_bgcs[0].locus_tag}.`]);
  });

  it('says a gene Gene Prediction kept that the dataset does not list, with the two counts (DERIVED: 36 kept)', () => {
    const r = report((x) => {
      x.metadata.gene_prediction.gene_count = 36;
    });
    assert.deepStrictEqual(sg.geneCountView(r).warnings, ['Gene Prediction kept 36 genes and this dataset lists 35.']);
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

// T808 retired the whole-sequence track (the page that drew it, `components/dashboard/SequenceTrack.tsx`, and its geometry, `utils/sequenceTrack.ts`): the Starship dashboard's element map is its replacement
describe('the reader keeps a long sequence usable (T639; SYNTHETIC: 400 genes over 697,938 bp)', () => {
  const view = sg.sequenceGenesView(syntheticSequence());

  it('lists 400 genes, 10 of them in the one BGC, each once and in coordinate order', () => {
    assert.strictEqual(view.rows.length, 400);
    assert.strictEqual(view.rows.filter((row) => row.bgcIds.length > 0).length, 10);
    const starts = view.rows.map((row) => row.start);
    assert.deepStrictEqual(starts, [...starts].sort((a, b) => a - b));
    assert.strictEqual(new Set(view.rows.map((row) => row.locusTag)).size, 400);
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
      m.sequenceGenesView(noBgcReport()),
      m.sequenceGenesView(report((r) => delete r.genes_outside_bgcs)),
      m.geneCountView(report()),
      m.geneCountView(noBgcReport()),
      m.geneCountView(report((r) => { delete r.genes_outside_bgcs[0].annotation; })),
      m.geneCountView(report((r) => { r.metadata.gene_prediction.gene_count = 36; })),
      // a report with no detector support: the gene's own origins name the detectors, annotators left out
      m.sequenceGenesView(report((r) => { const g = r.bgcs[0].genes[0]; delete g.detector_support; g.origins = [{ tool_name: 'antiSMASH' }, { tool_name: 'CoreFinder' }]; })).rows.map((row) => row.detectors),
      // a detector's support left on a gene no BGC lists (DERIVED): the gene lies in no cluster, so it has no detector
      m.sequenceGenesView(report((r) => { r.genes_outside_bgcs[0].detector_support = clone(R.bgcs[0].genes[0].detector_support); })).rows.map((row) => row.detectors),
      // a long shortfall
      m.geneCountView(report((r) => { for (const g of r.genes_outside_bgcs.slice(0, 15)) delete g.annotation; })),
    ]);
  const real = outputs(sg);

  const READER = [
    ['a detector is read from the annotators too', ".filter((name) => !isAnnotatorTool(name))", ''],
    ['the detectors of a gene in no BGC are listed', 'detectors: bgcIds.length > 0 ? detectorsOf(gene) : [],', 'detectors: detectorsOf(gene),'],
    ['a gene in no BGC is counted as in one', 'inBgcs: genes.filter((gene) => gene.bgcIds.length > 0).length,', 'inBgcs: genes.length,'],
    ['the captain is worded as a candidate', 'text: captain.captain_family ? `${words.Singular} ${captain.captain_family}` : `${words.Singular}, no family hit`,', 'text: captain.captain_family ? `Candidate captain ${captain.captain_family}` : `Candidate captain, no family hit`,'],
    ['the YR component is not joined to the captain', "row.family === 'tyr' && row.gene === captain.gene_id", 'false'],
    ['the kept count is not compared', 'if (kept !== null && kept !== total)', 'if (false)'],
    ['the names of a shortfall are not capped', 'tags.length <= NAMED_TAGS_MAX ?', 'true ?'],
    ['the line forgets the genes outside every BGC', "if (counts.outside > 0) parts.push(`${counts.outside.toLocaleString('en-US')} outside every BGC`);", ''],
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
    ['a gene with no summary counts as annotated', 'const summarised = genes.filter((row) => isObject(row.gene.annotation));', 'const summarised = genes;'],
    ['the evidence of a gene outside every BGC is asked under a BGC', "const key = bgcIdsOf.get(locusTag)?.[0] ?? OUTSIDE_BGCS_ID;", "const key = bgcIdsOf.get(locusTag)?.[0] ?? 'x';"],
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
        const v = m.stepZeroGenes(report((r) => { delete r.genes_outside_bgcs[0].annotation; }), true);
        return [v.annotated, v.withoutSummary];
      }),
    ]);
  };
  const recordReal = recordOutputs({ stepZeroGenes });
  for (const [name, from, to] of RECORD) {
    it(`notices in the join: ${name}`, async () => {
      const mutant = await loadMutant('annotationRecord.ts', from, to);
      assert.notStrictEqual(recordOutputs(mutant), recordReal, `the battery did not notice: ${name}`);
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
