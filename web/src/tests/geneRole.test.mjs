import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as geneColour from '../utils/geneColour.ts';
import * as colours from '../utils/colorScales.ts';
import * as record from '../utils/annotationRecord.ts';

// T371 (decision 42, C353: "different sources can identify role: for example: transcription factor gliZ must stay as Regulator.
// TCDB + deeptmhmm2 hits are transporters. and so on."; decisions 34 and 38 stand: the input's `product` and `gene` are never read
// for a role). The role the gene table, the gene panel, the MIBiG Synteny tab and the track show is `utils/geneColour.ts` `geneRole`:
// BGC Annotate's reconciled role where BGC Annotate has a summary of the gene (its reconciliation already weighs the TF annotator, TCDB
// with DeepTMHMM2's segments under P7, the references, the BGC Mining tools' gene kinds and core calls ...), else the BGC Mining tools'
// role (`getGeneRoleColor`). This file checks it three ways:
//   1. against real records (`geneRole.records.json`: genes of Af293 chromosome 6, NC_007199.1, every default annotator, and of
//      chromosome 5, NC_007198.1, every default annotator, with their BGC summaries as the server merges them), each gene against a
//      hand-written table of what the pipeline's evidence says (the user's examples first) and against the summary reconciliation
//      itself wrote for it;
//   2. against what is not in a record: no summary, a run with no annotator, a gene the summary does not list, a role the palette does
//      not hold, and the input's identity labels, which never change a role;
//   3. against mutants: each rule changed in a copy of the module, and the battery must notice.

const here = path.dirname(fileURLToPath(import.meta.url));
const FIXTURE = JSON.parse(fs.readFileSync(path.join(here, 'geneRole.records.json'), 'utf-8'));
const NO_ANNOTATOR_BGC = JSON.parse(fs.readFileSync(path.join(here, 'annotationRecord.records.json'), 'utf-8')).no_annotator_bgc;
const clone = (value) => JSON.parse(JSON.stringify(value));
const sampleOf = (id) => {
  const sample = FIXTURE.samples.find((s) => s.sample_id === id);
  assert.ok(sample, `the fixture holds ${id}`);
  return sample;
};
/** Every gene of the fixture with its BGC (a fresh copy each time). */
const allGenes = () =>
  FIXTURE.samples.flatMap((sample) => sample.bgcs.flatMap((bgc) => bgc.genes.map((gene) => ({ sample: sample.sample_id, bgc: clone(bgc), gene: clone(gene) }))));
const find = (sample, tag) => {
  for (const bgc of sampleOf(sample).bgcs) {
    const gene = bgc.genes.find((g) => g.locus_tag === tag);
    if (gene) return { bgc: clone(bgc), gene: clone(gene) };
  }
  assert.fail(`the fixture's ${sample} holds ${tag}`);
};

// What the pipeline's evidence says about each gene, written by hand from the evidence tables of the two runs (TF annotator rows,
// TCDB rows with DeepTMHMM2's helix count, the references) and docs/bgc_annotate.md §23.10; the last column is what the BGC Mining
// tools record in these reports (`is_core`, `function`), which the views showed before T371.
//   [sample, locus tag, role shown, level, BGC Mining tools' role, why]
const ORACLE = [
  // the user's example: the gliotoxin regulator, a Zn2Cys6 TF matching its known regulator Q4WMK0 at identity 1.0
  ['NC_007199.1', 'AFUA_6G09630', 'Regulation', 'E1', 'Unknown', 'gliZ: TF annotator (IPR001138) and its known regulator'],
  ['NC_007199.1', 'AFUA_6G03430', 'Regulation', 'E1', 'Unknown', 'fsqA: Zn2Cys6 TF, characterized reference'],
  ['NC_007199.1', 'AFUA_6G12150', 'Regulation', 'E3', 'Unknown', 'atfD: bZIP DBD (IPR004827)'],
  ['NC_007199.1', 'AFUA_6G00400', 'Regulation', 'E3', 'Unknown', 'Fungal-specific TF DBD PF11951'],
  ['NC_007199.1', 'AFUA_6G08540', 'Regulation', 'E3', 'Unknown', 'Zn2Cys6 TF'],
  // a fungal TF middle-homology region alone (cd12148, PANTHER Zn2Cys6-related), no DNA-binding domain: P12 gives no regulation
  ['NC_007199.1', 'AFUA_6G11930', 'Unknown, conserved', 'E3', 'Unknown', 'MHR only, no DBD (P12)'],
  // the user's second example: a TCDB family with DeepTMHMM2 helices is a transporter
  ['NC_007199.1', 'AFUA_6G03470', 'Transport', 'E1', 'Transport / Efflux', 'fsqE: TC 3.A.1.201, 12 helices'],
  ['NC_007199.1', 'AFUA_6G09710', 'Transport', 'E1', 'Transport / Efflux', 'gliA: TC 2.A.1.3, 14 helices'],
  ['NC_007199.1', 'AFUA_6G12040', 'Transport', 'E1', 'Transport / Efflux', 'fmqE: TC 2.A.1, 12 helices'],
  ['NC_007199.1', 'AFUA_6G00470', 'Transport', 'E3', 'Unknown', 'zrfD: TC 2.A.5, 9 helices'],
  ['NC_007199.1', 'AFUA_6G00412', 'Transport', 'E3', 'Additional / Tailoring', 'amino acid permease: TC 2.A.3, 10 helices'],
  ['NC_007199.1', 'AFUA_6G06730', 'Transport', 'E3', 'Unknown', 'TC 2.A.1, 12 helices (T358 makes its gene kind transport too)'],
  ['NC_007199.1', 'AFUA_6G06740', 'Transport', 'E3', 'Unknown', 'Ca ATPase: TC 3.A.3.2, 10 helices'],
  ['NC_007199.1', 'AFUA_6G08480', 'Transport', 'E3', 'Unknown', 'aquaporin: TC 1.A.8, 6 helices'],
  ['NC_007199.1', 'AFUA_6G09550', 'Transport', 'E3', 'Unknown', 'RTA1: TC 9.A.26.1, 7 helices'],
  ['NC_007199.1', 'AFUA_6G11920', 'Transport', 'E3', 'Unknown', 'TC 2.A.1, 12 helices'],
  ['NC_007199.1', 'AFUA_6G13800', 'Transport', 'E3', 'Unknown', 'Pth11: TC 9.B.313, 7 helices'],
  // a TCDB family on a protein with no membrane segment counts as no transport (P7 at the family level, T342)
  ['NC_007199.1', 'AFUA_6G08620', 'Unknown, conserved', 'E3', 'Unknown', 'GRASP: TC 9.A.48, no helix'],
  ['NC_007199.1', 'AFUA_6G09760', 'Tailoring', 'E1', 'Additional / Tailoring', 'P450: TC 2.A.57, no helix'],
  ['NC_007199.1', 'AFUA_6G13920', 'Other enzymatic', 'E3', 'Additional / Tailoring', 'pyr1: TC 4.C.1, no helix'],
  // the other genes T353 moved to Unknown, and where the BGC Mining tools say one thing and reconciliation another
  ['NC_007199.1', 'AFUA_6G09720', 'Tailoring', 'E3', 'Unknown', 'gliN: SAM-dependent methyltransferase'],
  ['NC_007199.1', 'AFUA_6G13970', 'Tailoring', 'E3', 'Unknown', 'pyr5: FAD monooxygenase'],
  ['NC_007199.1', 'AFUA_6G09600', 'Other enzymatic', 'E3', 'Additional / Tailoring', 'zinc metallopeptidase'],
  ['NC_007199.1', 'AFUA_6G09660', 'Scaffold biosynthesis', 'E3', 'Core Biosynthetic', 'gliP: NRPS'],
  ['NC_007199.1', 'AFUA_6G12050', 'Tailoring', 'E3', 'Core Biosynthetic', 'fmqC: MIBiG tailoring, P1 and P10 conflicts'],
  ['NC_007199.1', 'AFUA_6G08590', 'Unknown, conserved', 'E3', 'Regulator / TF', 'a kinase antiSMASH calls regulatory: P12 needs a TF'],
  ['NC_007199.1', 'AFUA_6G03580', 'Unknown, conserved', 'E3', 'Transport / Efflux', 'two ABC ATPase domains, no membrane domain, no TC row'],
  ['NC_007199.1', 'AFUA_6G09470', 'Transposable-element-derived', 'E3', 'Unknown', 'TE domains'],
  ['NC_007199.1', 'AFUA_6G00380', 'Unknown', 'E5', 'Unknown', 'no informative row'],
  // chromosome 5: the nine transcription factors T353 moved to Unknown are regulators, the MFS transporters transporters
  ['NC_007198.1', 'AFUA_5G02655', 'Regulation', 'E1', 'Unknown', 'xanC: bZIP DBD (IPR004827), characterized reference'],
  ['NC_007198.1', 'AFUA_5G00135', 'Regulation', 'E1', 'Unknown', 'Zn2Cys6 TF'],
  ['NC_007198.1', 'AFUA_5G01662', 'Regulation', 'E3', 'Unknown', 'the fungal TF middle homology region PF04082 alone counts (the PI\'s list)'],
  ['NC_007198.1', 'AFUA_5G12760', 'Unknown, conserved', 'E3', 'Unknown', 'CCCH zinc finger: a conditional TF domain, never regulation alone (P12)'],
  ['NC_007198.1', 'AFUA_5G00160', 'Transport', 'E3', 'Unknown', 'TC 2.A.1, 11 helices'],
  ['NC_007198.1', 'AFUA_5G14540', 'Transport', 'E3', 'Unknown', 'sugar porter: TC 2.A.1.1, 12 helices'],
  ['NC_007198.1', 'AFUA_5G01540', 'Transport', 'E1', 'Transport / Efflux', 'TC 2.A.1.3, 14 helices'],
  ['NC_007198.1', 'AFUA_5G10250', 'Transport', 'E3', 'Unknown', 'LITAF-like: TC 9.B.230.1, 2 helices'],
  ['NC_007198.1', 'AFUA_5G02410', 'Unknown, conserved', 'E3', 'Unknown', 'eIF4A helicase: TC 3.A.18.1, no helix (P7)'],
  ['NC_007198.1', 'AFUA_5G04130', 'Unknown, conserved', 'E3', 'Regulator / TF', 'a kinase antiSMASH calls regulatory, TC 1.I.1 with no helix'],
  ['NC_007198.1', 'AFUA_5G02760', 'Unknown, conserved', 'E3', 'Unknown', 'TC class 8 (an accessory factor) gives no role, 7 helices'],
  ['NC_007198.1', 'AFUA_5G12820', 'Other enzymatic', 'E3', 'Unknown', 'a membrane protease: TC 9.B.391 and the peptidase class'],
  ['NC_007198.1', 'AFUA_5G02490', 'Tailoring', 'E3', 'Additional / Tailoring', 'zinc-binding alcohol dehydrogenase'],
];

/** The findings of the battery on module `m` (an empty list when every check holds). */
function battery(m) {
  const found = [];
  const check = (ok, message) => {
    if (!ok) found.push(message);
  };
  const role = (gene, bgc) => {
    try {
      return m.geneRole(gene, bgc);
    } catch (error) {
      return { label: `throws ${error.message}` };
    }
  };

  // 1. the hand-written table: the role shown, its source and level, and the BGC Mining tools' role when BGC Annotate gives none
  for (const [sample, tag, label, level, mining, why] of ORACLE) {
    const { bgc, gene } = find(sample, tag);
    const shown = role(gene, bgc);
    check(shown.label === label, `${tag} (${why}): shown ${shown.label}, not ${label}`);
    check(shown.source === 'annotate' && shown.sourceWords === 'BGC Annotate', `${tag}: its source is ${shown.source} / ${shown.sourceWords}, not BGC Annotate`);
    check(shown.level === level, `${tag}: level ${shown.level}, not ${level}`);
    check(shown.named === `${label} (BGC Annotate)`, `${tag}: named ${shown.named}`);
    check(shown.noAnnotation === null, `${tag}: a role BGC Annotate gave has no reason for its absence`);
    check(shown.hideTag === (label === 'Unknown' || label === 'Unknown, conserved'), `${tag}: hideTag ${shown.hideTag}`);
    // with no BGC Annotate summary in the dataset, the BGC Mining tools' role, said so
    const none = role(gene, { ...bgc, annotation: null });
    check(none.label === mining, `${tag} with no summary: ${none.label}, not the BGC Mining tools' ${mining}`);
    check(none.source === 'mining' && none.sourceWords === 'BGC Mining tools' && none.named === `${mining} (BGC Mining tools)`, `${tag} with no summary: source ${none.source} / ${none.named}`);
    check(none.level === null && none.noAnnotation === 'not_in_dataset', `${tag} with no summary: level ${none.level}, reason ${none.noAnnotation}`);
    // a summary of a run with no annotator gives no role either
    const noRun = role(gene, { ...bgc, annotation: { ...bgc.annotation, tools_run: [] } });
    check(noRun.label === mining && noRun.noAnnotation === 'no_annotator', `${tag} in a run with no annotator: ${noRun.label} / ${noRun.noAnnotation}`);
    // a gene the BGC's summary does not list (a report written for another BGC Mining result)
    const unlisted = role({ ...gene, annotation: null }, bgc);
    check(unlisted.label === mining && unlisted.noAnnotation === 'not_in_summary', `${tag} not in the summary: ${unlisted.label} / ${unlisted.noAnnotation}`);
    // the track's other mode: the BGC Mining tools alone, whatever BGC Annotate says
    const alone = m.geneColour(gene, bgc, 'mining');
    check(alone.label === mining && alone.source === 'mining', `${tag} coloured by the BGC Mining tools only: ${alone.label} / ${alone.source}`);
    const asShown = m.geneColour(gene, bgc, 'role');
    check(asShown.label === label && asShown.bg === shown.bg && asShown.named === shown.named, `${tag} coloured by its role: ${asShown.label}`);
  }

  // 2. every gene of the two runs: the role shown is the one reconciliation wrote, in its words, which its own summary starts with
  for (const { sample, bgc, gene } of allGenes()) {
    const shown = role(gene, bgc);
    const words = record.roleWord(gene.annotation.role);
    check(shown.label === words, `${sample} ${gene.locus_tag}: ${shown.label}, not ${words}`);
    check(gene.annotation.summary.startsWith(`${words} (${gene.annotation.level})`), `${sample} ${gene.locus_tag}: the summary says ${gene.annotation.summary.slice(0, 30)}`);
    const fill = colours.ANNOTATION_ROLE_COLORS[gene.annotation.role];
    check(shown.bg === fill.bg && shown.border === fill.border && shown.text === fill.text, `${sample} ${gene.locus_tag}: not the fill of ${gene.annotation.role}`);
    // the input's identity labels never change it (decisions 34 and 38), shown or not shown by BGC Annotate
    for (const label of ['transcription factor gliZ', 'MFS transporter', 'cytochrome P450', 'zinc finger', 'polyketide synthase', 'TF', 'ABC']) {
      const relabelled = { ...gene, product: label, gene_name: label };
      check(JSON.stringify(role(relabelled, bgc)) === JSON.stringify(shown), `${sample} ${gene.locus_tag} named "${label}": its role changes`);
      check(JSON.stringify(role(relabelled, { ...bgc, annotation: null })) === JSON.stringify(role(gene, { ...bgc, annotation: null })), `${sample} ${gene.locus_tag} named "${label}" with no summary: its role changes`);
    }
    check(colours.contrastRatio(shown.text, shown.bg) >= 4.5, `${sample} ${gene.locus_tag}: its ink reads under 4.5:1`);
  }

  // 3. a role the palette does not hold (a newer vocabulary, a prototype name) is shown in its own words on the neutral fill
  {
    const { bgc, gene } = find('NC_007199.1', 'AFUA_6G09630');
    for (const odd of ['constructor', 'toString', '__proto__', 'membrane_protein']) {
      const shown = role({ ...gene, annotation: { ...gene.annotation, role: odd } }, bgc);
      check(shown.label === odd && shown.bg === colours.ANNOTATION_ROLE_FALLBACK.bg && typeof shown.text === 'string', `a role "${odd}": ${shown.label} on ${shown.bg}`);
    }
  }

  // 4. the modes of the track and the words of the sources
  {
    const { bgc } = find('NC_007199.1', 'AFUA_6G09630');
    check(JSON.stringify(m.colourModes(bgc)) === '["role","mining"]', `a BGC with a summary offers ${JSON.stringify(m.colourModes(bgc))}`);
    check(JSON.stringify(m.colourModes({ annotation: null })) === '["role"]', 'a BGC with no summary offers the role shown only');
    check(JSON.stringify(m.colourModes(clone(NO_ANNOTATOR_BGC))) === '["role"]', 'a BGC of a run with no annotator offers the role shown only');
    check(m.defaultColourMode(bgc) === 'role', 'the track starts on the role shown');
    check(JSON.stringify(m.COLOUR_MODE_WORDS) === JSON.stringify({ role: 'Role', mining: 'BGC Mining tools only' }), `the modes are worded ${JSON.stringify(m.COLOUR_MODE_WORDS)}`);
    check(JSON.stringify(m.ROLE_SOURCE_WORDS) === JSON.stringify({ annotate: 'BGC Annotate', mining: 'BGC Mining tools' }), `the sources are worded ${JSON.stringify(m.ROLE_SOURCE_WORDS)}`);
    // the real run with no annotator: every gene's role is the BGC Mining tools'
    const noRun = clone(NO_ANNOTATOR_BGC);
    for (const gene of noRun.genes) {
      const shown = role({ ...gene, function: 'regulatory', is_core: false }, noRun);
      check(shown.label === 'Regulator / TF' && shown.noAnnotation === 'no_annotator', `${gene.locus_tag} of a run with no annotator: ${shown.label} / ${shown.noAnnotation}`);
    }
  }

  // 5. the legend: one entry per role and source, BGC Annotate's in the vocabulary's order, then the BGC Mining tools'
  {
    const gli = sampleOf('NC_007199.1').bgcs.find((b) => b.consolidated_id === 'BGC_007_NC_007199.1');
    const bgc = clone(gli);
    const pick = (...tags) => tags.map((tag) => bgc.genes.find((g) => g.locus_tag === tag));
    const legend = (genes) => m.roleLegend(genes, bgc).map((entry) => entry.label);
    const expected = ['Scaffold biosynthesis (BGC Annotate)', 'Tailoring (BGC Annotate)', 'Transport (BGC Annotate)', 'Regulation (BGC Annotate)', 'Other enzymatic (BGC Annotate)', 'Transposable-element-derived (BGC Annotate)', 'Unknown (BGC Annotate)'];
    check(JSON.stringify(legend(bgc.genes)) === JSON.stringify(expected), `the legend of the gliotoxin cluster's genes is ${JSON.stringify(legend(bgc.genes))}`);
    const [gliZ, gliN, gliA] = pick('AFUA_6G09630', 'AFUA_6G09720', 'AFUA_6G09710');
    check(JSON.stringify(legend([gliZ, gliN, gliA, gliZ])) === JSON.stringify(['Tailoring (BGC Annotate)', 'Transport (BGC Annotate)', 'Regulation (BGC Annotate)']), `three genes, one twice: ${JSON.stringify(legend([gliZ, gliN, gliA, gliZ]))}`);
    const unlisted = { ...gliZ, annotation: null };
    check(JSON.stringify(legend([unlisted, gliN])) === JSON.stringify(['Tailoring (BGC Annotate)', 'Unknown (BGC Mining tools)']), `a gene the summary does not list: ${JSON.stringify(legend([unlisted, gliN]))}`);
    // the same words from the two sources are two entries: BGC Annotate's "Unknown" (no informative row) is not the tools' "Unknown"
    const [unknown] = pick('AFUA_6G09530');
    check(JSON.stringify(legend([unlisted, unknown])) === JSON.stringify(['Unknown (BGC Annotate)', 'Unknown (BGC Mining tools)']), `Unknown from both sources: ${JSON.stringify(legend([unlisted, unknown]))}`);
    const fills = m.roleLegend([gliZ, unlisted], bgc).map((entry) => entry.color);
    check(JSON.stringify(fills) === JSON.stringify([colours.ANNOTATION_ROLE_COLORS.regulation.bg, colours.ROLE_COLORS.other.bg]), `the legend's fills are ${JSON.stringify(fills)}`);
    const mining = m.roleLegend(
      ['other', 'regulatory', 'transport', 'biosynthetic-additional'].map((kind, i) => ({ locus_tag: `g${i}`, function: kind, is_core: kind === 'biosynthetic', annotation: null })),
      { annotation: null },
    );
    check(JSON.stringify(mining.map((e) => e.label)) === JSON.stringify(['Additional / Tailoring (BGC Mining tools)', 'Transport / Efflux (BGC Mining tools)', 'Regulator / TF (BGC Mining tools)', 'Unknown (BGC Mining tools)']), `the BGC Mining tools' legend is ${JSON.stringify(mining.map((e) => e.label))}`);
    check(JSON.stringify(m.MINING_LEGEND_ROLES) === JSON.stringify(['core', 'tailoring', 'transport', 'regulator', 'other']), 'the BGC Mining tools only legend lists the five roles it always did');
  }
  return found;
}

describe('The role shown for a gene combines the pipeline\'s evidence: BGC Annotate\'s where it has a summary, else the BGC Mining tools\' (T371)', () => {
  it('the fixture is real: the runs of every default annotator on NC_007199.1 and NC_007198.1, the summaries as reconciliation wrote them', () => {
    assert.deepStrictEqual(FIXTURE.samples.map((s) => s.sample_id), ['NC_007199.1', 'NC_007198.1']);
    for (const sample of FIXTURE.samples) {
      assert.ok(['interproscan_ingest', 'localization', 'tcdb', 'transcription_factors', 'reference_homology'].every((a) => sample.annotators.includes(a)), `${sample.sample_id} ran the annotators the user's examples need`);
      assert.match(sample.reconciliation_version, /^[0-9a-f]{64}-[0-9a-f]{64}-\d+\.\d+\.\d+$/);
      for (const bgc of sample.bgcs) for (const gene of bgc.genes) assert.ok(bgc.annotation.locus_tags.includes(gene.locus_tag), `${gene.locus_tag} is in its BGC's summary`);
    }
  });

  it('passes its battery: the hand-written table, every gene of the two runs, what is not in a record, the modes and the legend', () => {
    assert.deepStrictEqual(battery(geneColour), []);
  });

  it('shows gliZ as a regulator and the TCDB + DeepTMHMM2 transporters as transporters, from BGC Annotate (the user\'s examples)', () => {
    const { bgc, gene } = find('NC_007199.1', 'AFUA_6G09630');
    assert.strictEqual(gene.gene_name, 'gliZ');
    assert.deepStrictEqual(
      (({ label, source, sourceWords, level, named }) => ({ label, source, sourceWords, level, named }))(geneColour.geneRole(gene, bgc)),
      { label: 'Regulation', source: 'annotate', sourceWords: 'BGC Annotate', level: 'E1', named: 'Regulation (BGC Annotate)' },
    );
    // the BGC Mining tools record no kind for it: that is what the views showed before
    assert.strictEqual(colours.getGeneRoleColor(gene).label, 'Unknown');
  });
});

describe('The battery can fail: mutated copies of utils/geneColour.ts disagree with it (T371)', () => {
  const source = fs.readFileSync(path.join(here, '..', 'utils', 'geneColour.ts'), 'utf-8');
  const imports = {
    "from './annotationRecord.ts'": `from '${pathToFileURL(path.join(here, '..', 'utils', 'annotationRecord.ts')).href}'`,
    "from './colorScales.ts'": `from '${pathToFileURL(path.join(here, '..', 'utils', 'colorScales.ts')).href}'`,
  };
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-gene-role-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/geneColour.ts no longer has this shape)`);
    let code = source.replace(from, to);
    for (const [relative, absolute] of Object.entries(imports)) code = code.replace(relative, absolute);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, code);
    return import(pathToFileURL(file).href);
  };

  const MUTANTS = [
    ['the BGC Mining tools\' role is shown even where BGC Annotate gives one (the views before T371)', "  if (view.state !== 'annotated') return miningRole(gene, view.state);\n", '  return miningRole(gene, null);\n'],
    ['the BGC Mining tools win where BGC Annotate says unknown (a second weighing of the evidence)', '  const role = view.gene.role;\n', "  const role = view.gene.role;\n  if ((role === 'unknown' || role === 'unknown_conserved') && getGeneRoleColor(gene).label !== ROLE_COLORS.other.label) return miningRole(gene, null);\n"],
    ['a core call of the BGC Mining tools wins', '  const view = geneAnnotation(gene, bgc);\n', '  const view = geneAnnotation(gene, bgc);\n  if (gene.is_core) return miningRole(gene, null);\n'],
    ['the product is read for a role', '  const view = geneAnnotation(gene, bgc);\n', "  const view = geneAnnotation(gene, bgc);\n  if (((gene as { product?: string }).product ?? '').toLowerCase().includes('transcription')) return { ...miningRole({ function: 'regulatory', is_core: false }, null) };\n"],
    ['the sources are worded the other way round', "  annotate: 'BGC Annotate',\n  mining: 'BGC Mining tools',", "  annotate: 'BGC Mining tools',\n  mining: 'BGC Annotate',"],
    ['BGC Annotate\'s level is dropped', '    level: view.gene.level || null,', '    level: null,'],
    ['a gene BGC Annotate gives no role is Unknown, whatever the BGC Mining tools say', "  if (view.state !== 'annotated') return miningRole(gene, view.state);", "  if (view.state !== 'annotated') return { ...miningRole({ function: 'other', is_core: false }, view.state) };"],
    ['why BGC Annotate gives none is lost', "  if (view.state !== 'annotated') return miningRole(gene, view.state);", "  if (view.state !== 'annotated') return miningRole(gene, 'not_in_dataset');"],
    ['a role is looked up through the prototype', 'Object.prototype.hasOwnProperty.call(ANNOTATION_ROLE_COLORS, role) ? ANNOTATION_ROLE_COLORS[role] : ANNOTATION_ROLE_FALLBACK', '(ANNOTATION_ROLE_COLORS[role] ?? ANNOTATION_ROLE_FALLBACK)'],
    ['the track\'s BGC Mining tools mode shows the combined role', "  const role = mode === 'mining' ? miningRole(gene, null) : geneRole(gene, bgc);", '  const role = geneRole(gene, bgc);'],
    ['the combined mode shows the BGC Mining tools\' role', "  const role = mode === 'mining' ? miningRole(gene, null) : geneRole(gene, bgc);", '  const role = miningRole(gene, null);'],
    ['an unknown, conserved gene carries a tag', "new Set(['unknown', 'unknown_conserved'])", "new Set(['unknown'])"],
    ['the BGC Mining tools only mode is offered with no summary', "  return hasAnnotatorSummary(bgc) ? ['role', 'mining'] : ['role'];", "  return ['role', 'mining'];"],
    ['the legend names no source', '    .map((role) => ({ label: role.named, color: role.bg }));', '    .map((role) => ({ label: role.label, color: role.bg }));'],
    ['the legend is in the order of the alphabet', '    .sort((a, b) => rank(a) - rank(b) || a.named.localeCompare(b.named))', '    .sort((a, b) => a.named.localeCompare(b.named))'],
    ['the legend keeps one entry per role whatever its source', '    if (!shown.has(role.named)) shown.set(role.named, role);', '    if (!shown.has(role.label)) shown.set(role.label, role);'],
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
