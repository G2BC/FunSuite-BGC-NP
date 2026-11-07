import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as sm from '../utils/starshipMachinery.ts';
import * as se from '../utils/starshipElement.ts';
import { scenarios } from './miningScenarios.mjs';

// T629 (board decision 73, "focus on data"): the Starship Machinery tab of the BGC page reads the dataset through `utils/starshipMachinery.ts` (captains, components, captain-family genes,
// the one line a tab with nothing to list says) and the curated Starbase element through `utils/starshipElement.ts` (the final output's starship summary). Checked four ways, as
// `starshipComponents.test.mjs` checks the reader the tab builds on:
//   1. against REAL records: `starshipMachinery.records.json` holds the two starfish captains, the two Pfam captain-family genes, the Gene Prediction summary's scalar fields and the one BGC
//      of the 62 kb Starship SSB000756.1 as the pipeline wrote them, the three components being those of `starshipComponents.records.json`; the genome case is the real consolidation of
//      NC_007199.1 (`miningStates.scenarios.json`, whose BGC_007 has a nearest candidate captain; consolidated before T632, so it records the nearest captain only, and the list
//      T632 writes for it is in `starshipMachinery.records.json` `nc_007199_captains`, made by the T632 code from the scenario's own captains and genes);
//   2. against the real columns of the final output's `<sample>.starship_summary.tsv` (the header `starship.SUMMARY_COLUMNS` writes);
//   3. against DERIVED cases (a state the record does not hold, an element with no row, a header only);
//   4. against mutants of the two modules: every rule is changed in a copy and the battery must notice.

const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(here, '..', '..', '..');
const R = JSON.parse(fs.readFileSync(path.join(here, 'starshipMachinery.records.json'), 'utf-8'));
const COMPONENTS = JSON.parse(fs.readFileSync(path.join(here, 'starshipComponents.records.json'), 'utf-8'));
const clone = (value) => JSON.parse(JSON.stringify(value));

const starshipReport = (over = {}) => ({
  sample_id: R.sample_id,
  organism: R.organism,
  taxonomy: [],
  tools_detected: [],
  bgcs: [clone(R.bgc)],
  starfish_captains: clone(R.starfish_captains),
  starship_captain_candidates: clone(R.starship_captain_candidates),
  starship_components: clone(COMPONENTS),
  metadata: { input_from_step: 'gene_prediction', gene_prediction: clone(R.gene_prediction) },
  ...over,
});
const starshipView = (over) => sm.starshipMachineryView(starshipReport(over), R.bgc);
// the genome BGCs as T632 writes them (the real scenario BGC + `mobilome.captains` from the T632 code) and as the scenario holds them (a report written before T632)
const withCaptains = (bgc) => ({ ...clone(bgc), mobilome: { ...clone(bgc.mobilome), captains: clone(R.nc_007199_captains[bgc.consolidated_id]) } });
const genomeBgc = (id) => scenarios.full.bgcs.find((b) => b.consolidated_id === id);

// the real header and one real row of `<sample>.starship_summary.tsv` (SSB000756.1, written by `funsuite export`; the long cells of captain details are cut: the reader does not use them)
const SUMMARY_HEADER = 'sample\telement_length_bp\tstarbase_accession\tstarship_id\tcaptain_id\tfamily\tnavis\thaplotype\tcuration_status\tevidence\tsource_dataset\thost_assembly\tstarbase_release\tboundary_rows\tboundary_row_matching_record\tdirect_repeats\tterminal_inverted_repeats\tgenes_kept\tgenes_rejected\tgenes_unsupported\tcaptain_candidates\tcaptain_candidate_details\tcaptain_agrees_with_curated_id\tmobile_element_like_pfam_loci\tbgc_count\tbgc_ids\tbgc_classes\tstep_status';
const SUMMARY_ROW = 'SSB000756.1\t62273\tSSB000756.1\tA-fum-AFUG-100413-0667_s00255\tA-fum-AFUG-100413-0667_s00255\tnot recorded\tnot recorded\tnot recorded\tauto_created\tstarfish\tgluck_thaler_2025\tnot recorded\t0.4.0-pre\t0\t\t\t\t35\t44\t44\tSSB000756.1_g00010;SSB000756.1_g00210\tdetails\tnot_comparable\t1\t1\tBGC_001_SSB000756.1\tTerpene\tcomplete';

describe('the Starship Machinery view of a Gene Prediction sequence, from the real records of SSB000756.1 (T629)', () => {
  it('lists every starfish captain of the contig in coordinate order with its family, scores, span and the state and coverage of its YR component', () => {
    const view = starshipView();
    assert.strictEqual(view.sequence, true);
    assert.strictEqual(view.length, '62,273 bp');
    assert.deepStrictEqual(
      view.captains.map((row) => [row.geneId, row.span, row.family, row.bitscore, row.evalue, row.coverage, row.state?.key, row.isNearest]),
      [
        ['SSB000756.1_g00010', '622–3,185 (+)', 'prometheusFam', '566.2', '3.9e-174', '100%', 'intact', false],
        ['SSB000756.1_g00210', '35,581–36,430 (+)', 'prometheusFam', '280.3', '2.6e-87', '56%', 'disrupted', false],
      ],
    );
    assert.strictEqual(view.contigCount, 2);
    assert.strictEqual(view.reportCount, 2);
    assert.deepStrictEqual(view.captains.map((row) => row.origin), ['input gene model', 'input gene model']);
  });

  it('keeps the three components of the record and the two Pfam captain-family genes, each as the producer wrote them', () => {
    const view = starshipView();
    assert.deepStrictEqual(view.components.map((row) => [row.id, row.family, row.state]), [['SC001', 'tyr', 'intact'], ['SC002', 'tyr', 'disrupted'], ['SC003', 'myb', 'intact']]);
    assert.deepStrictEqual(
      view.familyGenes.map((row) => [row.geneId, row.span, row.entry, row.coverage, row.source]),
      [
        ['SSB000756.1_g00010', '502–3,197 (+)', 'DUF3435 (PF11917.14)', '100 %', 'Pfam entry'],
        ['SSB000756.1_g00210', '35,536–36,466 (+)', 'DUF3435 (PF11917.14)', '50 %', 'Pfam entry'],
      ],
    );
    assert.strictEqual(sm.starshipMachineryLine(view), null, 'a tab with rows says no line');
  });

  it('gives EVERY captain its distance, side and orientation to the BGC although none is within the threshold of the BGC (T632, board decision 74)', () => {
    assert.strictEqual(R.bgc.mobilome.nearest_captain, null, 'no captain is within the 1,000 bp default: the record has no nearest captain');
    const rows = starshipView().captains;
    assert.deepStrictEqual(
      rows.map((row) => [row.geneId, row.proximity.distance, row.proximity.side, row.proximity.orientation.state, row.proximity.badge, row.isNearest]),
      [
        ['SSB000756.1_g00010', '16,810 bp', '3′ of captain', 'same', 'FunSuite heuristic: distance and orientation', false],
        ['SSB000756.1_g00210', '14,602 bp', '5′ of captain', 'same', 'FunSuite heuristic: distance and orientation', false],
      ],
    );
    assert.deepStrictEqual(rows.map((row) => row.proximity.orientation.firstGeneId), ['SSB000756.1_g00090', 'SSB000756.1_g00090']);
  });

  it('reads the record of each captain, joined by its gene and never by order', () => {
    const report = starshipReport();
    report.bgcs[0].mobilome.captains.reverse();
    const rows = sm.starshipMachineryView(report, report.bgcs[0]).captains;
    assert.deepStrictEqual(rows.map((row) => [row.geneId, row.proximity.distance]), [['SSB000756.1_g00010', '16,810 bp'], ['SSB000756.1_g00210', '14,602 bp']]);
  });

  it('marks as nearest only the captain the producer recorded as `nearest_captain`, whatever the list holds', () => {
    const report = starshipReport();
    const bgc = clone(R.bgc);
    bgc.mobilome.nearest_captain = clone(bgc.mobilome.captains[1]);
    const rows = sm.starshipMachineryView(report, bgc).captains;
    assert.deepStrictEqual(rows.map((row) => row.isNearest), [false, true]);
    assert.ok(rows.every((row) => row.proximity !== null), 'the other captain keeps its distance');
  });

  it('leaves the cell of a captain empty when the list holds no record of it, and computes none', () => {
    const bgc = clone(R.bgc);
    bgc.mobilome.captains = bgc.mobilome.captains.slice(0, 1);
    assert.deepStrictEqual(sm.starshipMachineryView(starshipReport(), bgc).captains.map((row) => row.proximity?.distance ?? null), ['16,810 bp', null]);
  });

  it('shows a report written before T632 as before: the nearest captain\'s record on its own row, none on the others, "not recorded" and not inferred', () => {
    const before = R.bgc_before_t632;
    assert.strictEqual(before.mobilome.captains, undefined);
    assert.deepStrictEqual(sm.starshipMachineryView(starshipReport(), before).captains.map((row) => row.proximity), [null, null]);
    for (const absent of [undefined, null]) {
      const bgc = { ...clone(before), mobilome: { nearest_captain: clone(R.bgc.mobilome.captains[0]), captains: absent } };
      const rows = sm.starshipMachineryView(starshipReport(), bgc).captains;
      assert.deepStrictEqual(rows.map((row) => [row.geneId, row.proximity?.distance ?? null, row.isNearest]), [['SSB000756.1_g00010', '16,810 bp', true], ['SSB000756.1_g00210', null, false]]);
    }
    const emptyList = { ...clone(before), mobilome: { nearest_captain: null, captains: [] } };
    assert.deepStrictEqual(sm.starshipMachineryView(starshipReport(), emptyList).captains.map((row) => row.proximity), [null, null], 'a recorded empty list gives no distance either');
  });

  it('gives a report written before T632 the nearest captain\'s distance, side and badge on its own row and on no other (the producer recorded one)', () => {
    const genome = scenarios.full;
    const bgc = genomeBgc('BGC_007_NC_007199.1');
    assert.strictEqual(bgc.mobilome.captains, undefined, 'the scenario was consolidated before T632');
    const nearest = bgc.mobilome.nearest_captain;
    const view = sm.starshipMachineryView(genome, bgc);
    assert.strictEqual(view.sequence, false);
    assert.strictEqual(view.length, null);
    assert.deepStrictEqual([view.components, view.familyGenes], [[], []], 'a genome has neither components nor captain-family genes');
    assert.deepStrictEqual(view.captains.map((row) => row.geneId), ['AFUA_6G09300', 'AFUA_6G10150', 'tyr1'], 'every captain of the contig, in coordinate order');
    const withNearest = view.captains.filter((row) => row.proximity !== null);
    assert.deepStrictEqual(withNearest.map((row) => row.geneId), [nearest.gene_id]);
    assert.strictEqual(withNearest[0].isNearest, true);
    assert.strictEqual(withNearest[0].proximity.distance, '92,071 bp');
    assert.strictEqual(withNearest[0].proximity.side, '3′ of captain');
    assert.strictEqual(withNearest[0].proximity.badge, 'FunSuite heuristic: distance and orientation');
    assert.strictEqual(withNearest[0].proximity.orientation.state, 'opposite');
    for (const row of view.captains) assert.deepStrictEqual([row.state, row.coverage], [null, null], 'a genome has no YR component to join');
    assert.strictEqual(view.captains.find((row) => row.geneId === 'tyr1').origin, 'starfish gene');
  });

  it('draws a BGC with no nearest captain with every captain of its contig and none marked (a report written before T632 records no distance for any)', () => {
    const genome = scenarios.full;
    const view = sm.starshipMachineryView(genome, genomeBgc('BGC_001_NC_007199.1'));
    assert.strictEqual(view.captains.length, 3);
    assert.ok(view.captains.every((row) => row.proximity === null && !row.isNearest));
  });

  it('gives every captain of a genome contig its distance, side and orientation once the report records them (T632), the nearest one\'s unchanged', () => {
    const genome = scenarios.full;
    const bgc7 = withCaptains(genomeBgc('BGC_007_NC_007199.1'));
    const rows = sm.starshipMachineryView(genome, bgc7).captains;
    assert.deepStrictEqual(
      rows.map((row) => [row.geneId, row.proximity.distance, row.proximity.side, row.proximity.orientation.state, row.isNearest]),
      [
        ['AFUA_6G09300', '92,071 bp', '3′ of captain', 'opposite', true],
        ['AFUA_6G10150', '101,891 bp', '5′ of captain', rows[1].proximity.orientation.state, false],
        ['tyr1', rows[2].proximity.distance, '5′ of captain', rows[2].proximity.orientation.state, false],
      ],
    );
    assert.strictEqual(rows[0].proximity.proximity.first_gene_id, bgc7.mobilome.nearest_captain.first_gene_id, 'the nearest captain\'s record is the list\'s record of it');
    // a BGC whose captains are all far away has none nearest and still a distance for each
    const far = sm.starshipMachineryView(genome, withCaptains(genomeBgc('BGC_001_NC_007199.1'))).captains;
    assert.deepStrictEqual(far.map((row) => [row.isNearest, row.proximity.distance]), [[false, '2,081,225 bp'], [false, '2,378,235 bp'], [false, '2,752,042 bp']]);
  });

  it('says a captain with no family hit by the one phrase and shows no score the record does not hold', () => {
    const report = starshipReport();
    report.starfish_captains[1] = { ...report.starfish_captains[1], captain_family: null, family_bitscore: null, family_evalue: null };
    const row = sm.starshipMachineryView(report, R.bgc).captains[1];
    assert.strictEqual(row.family, sm.NO_FAMILY_HIT);
    assert.deepStrictEqual([row.bitscore, row.evalue], [null, null]);
  });

  it('takes the captains of the BGC\'s own contig only', () => {
    const report = starshipReport();
    report.starfish_captains.push({ ...clone(R.starfish_captains[0]), gene_id: 'other_g1', contig: 'other_contig' });
    const view = sm.starshipMachineryView(report, R.bgc);
    assert.deepStrictEqual(view.captains.map((row) => row.geneId), ['SSB000756.1_g00010', 'SSB000756.1_g00210']);
    assert.strictEqual(view.contigCount, 2);
    assert.strictEqual(view.reportCount, 3);
  });

  it('joins a captain to its YR component by the gene, never by order', () => {
    const report = starshipReport();
    report.starship_components = [clone(COMPONENTS[1]), clone(COMPONENTS[0]), clone(COMPONENTS[2])];
    const rows = sm.starshipMachineryView(report, R.bgc).captains;
    assert.deepStrictEqual(rows.map((row) => row.state?.key), ['intact', 'disrupted']);
    report.starship_components = [clone(COMPONENTS[2])];
    assert.deepStrictEqual(sm.starshipMachineryView(report, R.bgc).captains.map((row) => row.state), [null, null], 'a MYB component is no captain');
  });
});

describe('the one line a Starship Machinery tab with nothing to list says (T629)', () => {
  const lineOf = (name) => {
    const report = scenarios[name];
    return sm.starshipMachineryLine(sm.starshipMachineryView(report, report.bgcs[0]));
  };
  it('says that starfish was asked for and left no output (a failed tool keeps its line)', () => {
    assert.strictEqual(lineOf('webjob_notfound'), 'starfish was asked for, and the report holds no output of it.');
  });
  it('says one plain line for a report that holds nothing of starfish, whether the job did not ask for it or the report records no run', () => {
    assert.strictEqual(lineOf('minimal'), 'No Starship machinery recorded for this cluster.');
    assert.strictEqual(lineOf('webjob'), 'No Starship machinery recorded for this cluster.');
  });
  it('words no state of a tool that was not asked for: "not requested", "not installed" and "not computed" are not on this tab', () => {
    for (const name of ['minimal', 'webjob', 'webjob_notfound', 'twotools']) {
      const line = lineOf(name);
      assert.ok(!/not requested|not installed|not computed|was not asked/i.test(line), `${name}: ${line}`);
    }
  });
  it('says no candidate captain on the contig when starfish ran and the report lists captains elsewhere', () => {
    const report = clone(scenarios.full);
    const bgc = report.bgcs[0];
    for (const captain of report.starfish_captains) captain.contig = 'elsewhere';
    const line = sm.starshipMachineryLine(sm.starshipMachineryView(report, bgc));
    assert.strictEqual(line, `No candidate captain on ${bgc.scaffold}.`);
  });
  it('says captain, not candidate captain, on a Starship sequence (T634, board decision 74): the line follows the input and nothing else', () => {
    const sequence = starshipReport({ starship_captain_candidates: [], starship_components: [] });
    for (const captain of sequence.starfish_captains) captain.contig = 'elsewhere';
    assert.strictEqual(sm.starshipMachineryLine(sm.starshipMachineryView(sequence, R.bgc)), `No captain on ${R.bgc.scaffold}.`);
    const none = starshipReport({ starfish_captains: [], starship_captain_candidates: [], starship_components: [], tools_detected: ['starfish'] });
    assert.strictEqual(sm.starshipMachineryLine(sm.starshipMachineryView(none, R.bgc)), 'starfish found no captain.');
    // the same records read as a genome (no `input_from_step`) say candidate captain, and a dataset with Gene Prediction records alone (components, a summary) is still a genome
    const genome = { ...clone(none), metadata: { gene_prediction: clone(R.gene_prediction) } };
    assert.strictEqual(sm.starshipMachineryLine(sm.starshipMachineryView(genome, R.bgc)), 'starfish found no candidate captain.');
  });
});

describe('the Starship element of the final output\'s starship summary (T629)', () => {
  it('reads the real columns of SSB000756.1: the length with its unit, the accession and the StarshipID, and nothing the record leaves "not recorded"', () => {
    const rows = se.elementRows(`${SUMMARY_HEADER}\n${SUMMARY_ROW}\n`);
    assert.strictEqual(rows.length, 1);
    assert.strictEqual(rows[0].sample, 'SSB000756.1');
    assert.deepStrictEqual(
      rows[0].fields.map((field) => [field.column, field.label, field.value]),
      [
        ['element_length_bp', 'Length', '62,273 bp'],
        ['starbase_accession', 'Starbase accession', 'SSB000756.1'],
        ['starship_id', 'StarshipID', 'A-fum-AFUG-100413-0667_s00255'],
      ],
    );
  });

  it('shows the family, navis, haplotype and the repeats where the record holds them, in the order of the tab', () => {
    const header = SUMMARY_HEADER.split('\t');
    const cells = SUMMARY_ROW.split('\t');
    const set = (column, value) => {
      cells[header.indexOf(column)] = value;
    };
    set('family', 'Hephaestus');
    set('navis', 'Prometheus');
    set('haplotype', 'III');
    set('direct_repeats', 'DR 1-8;DR 62266-62273');
    set('terminal_inverted_repeats', 'TIR 1-30;TIR 62244-62273');
    const rows = se.elementRows(`${SUMMARY_HEADER}\n${cells.join('\t')}\n`);
    assert.deepStrictEqual(
      rows[0].fields.map((field) => field.label),
      ['Length', 'Starbase accession', 'StarshipID', 'Family', 'Navis', 'Haplotype', 'Direct repeats (DR)', 'Terminal inverted repeats (TIR)'],
    );
    assert.strictEqual(rows[0].fields.find((field) => field.column === 'direct_repeats').value, 'DR 1-8;DR 62266-62273');
  });

  it('draws no block for a text with no row, only a header, or none of the tab\'s columns', () => {
    assert.deepStrictEqual(se.elementRows(''), []);
    assert.deepStrictEqual(se.elementRows(`${SUMMARY_HEADER}\n`), []);
    assert.deepStrictEqual(se.elementRows('sample\tgenes_kept\nSSB000756.1\t35\n'), []);
    const allNotRecorded = SUMMARY_ROW.split('\t').map((cell, index) => (index === 0 ? cell : 'not recorded')).join('\t');
    assert.deepStrictEqual(se.elementRows(`${SUMMARY_HEADER}\n${allNotRecorded}\n`), []);
  });

  it('keeps a length that is not a whole number as the file writes it and accepts Windows line ends', () => {
    const header = 'sample\telement_length_bp\tstarbase_accession';
    assert.strictEqual(se.elementRows(`${header}\r\nS1\t62273.5\tS1\r\n`)[0].fields[0].value, '62273.5 bp');
    assert.strictEqual(se.elementRows(`${header}\r\nS1\tunknown\tS1\r\n`)[0].fields[0].value, 'unknown bp');
  });

  it('reads the columns `starship.SUMMARY_COLUMNS` writes, in the header the real file has', () => {
    assert.strictEqual(se.NOT_RECORDED_CELL, 'not recorded', 'the cell the real SSB000756.1 row holds for the family, navis and haplotype');
    const producer = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'starship.py'), 'utf-8');
    const columns = producer.slice(producer.indexOf('SUMMARY_COLUMNS'), producer.indexOf(')', producer.indexOf('SUMMARY_COLUMNS')));
    for (const { column } of se.ELEMENT_COLUMNS) assert.ok(columns.includes(`"${column}"`), `starship.SUMMARY_COLUMNS has ${column}`);
    const header = SUMMARY_HEADER.split('\t');
    for (const { column } of se.ELEMENT_COLUMNS) assert.ok(header.includes(column), `the real header has ${column}`);
  });
});

describe('the battery can fail: mutated copies of the two readers disagree with it (T629)', () => {
  const utils = path.join(here, '..', 'utils');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-starship-machinery-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const abs = (name) => pathToFileURL(path.join(utils, name)).href;
  let n = 0;
  const loadMutant = async (file, from, to) => {
    const source = fs.readFileSync(path.join(utils, file), 'utf-8');
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/${file} no longer has this shape)`);
    let body = source.replace(from, to);
    // the copy sits in a temporary directory: its siblings are named by absolute address
    body = body.replace(/from '(\.\/[A-Za-z]+\.ts)'/g, (_, rel) => `from '${abs(rel.slice(2))}'`);
    const out = path.join(dir, `mutant-${n++}-${file.replace(/\.ts$/, '')}.ts`);
    fs.writeFileSync(out, body);
    return import(pathToFileURL(out).href);
  };

  const MACHINERY = [
    ['captains of another contig are listed', '.filter((captain) => captain.contig === contig)', '.filter(() => true)'],
    ['captains are not in coordinate order', '.sort((a, b) => a.start - b.start || a.end - b.end);', '.sort(() => 0);'],
    ['a captain is joined to a component by position', "row.family === 'tyr' && row.gene === captain.gene_id", "row.family === 'tyr'"],
    ['a MYB component is joined to a captain', "row.family === 'tyr' && row.gene === captain.gene_id", 'row.gene === captain.gene_id'],
    ['every captain carries the nearest record', 'proximities.get(captain.gene_id) ?? null', 'proximities.values().next().value ?? null'],
    ['the list of every captain is ignored', 'if (Array.isArray(listed)) {', 'if (false) {'],
    ['the list is read by position', 'records.set(proximity.gene_id,', 'records.set(String(records.size),'],
    ['a recorded empty list falls back to the nearest captain', 'if (Array.isArray(listed)) {', 'if (Array.isArray(listed) && listed.length > 0) {'],
    ['a report with no list keeps no nearest record', 'if (nearest) records.set(nearest.gene_id, proximityView(nearest));', ''],
    ['every captain is marked nearest', 'isNearest: nearestId !== null && nearestId === captain.gene_id,', 'isNearest: true,'],
    ['no captain is marked nearest', 'isNearest: nearestId !== null && nearestId === captain.gene_id,', 'isNearest: false,'],
    ['a gene starfish predicted is an input gene model', "captain.gene_origin === 'predicted' ? 'starfish gene' : 'input gene model'", "'input gene model'"],
    ['a captain with no family hit shows nothing', 'captain.captain_family ?? NO_FAMILY_HIT', "captain.captain_family ?? ''"],
    ['a missing score is shown as zero', "typeof captain.family_bitscore === 'number' ? String(captain.family_bitscore) : null", "String(captain.family_bitscore ?? 0)"],
    ['a coverage is shown whatever its state', "component !== null && component.coverage.state === 'value' ? component.coverage.percent : null", "component !== null ? 'n/a' : null"],
    ['a genome shows a sequence length', 'length: sequence && summary !== null ?', 'length: summary !== null ?'],
    ['the Pfam entry loses its accession', 'profile === null ? (accession ?? \'\') : accession === null ? profile : `${profile} (${accession})`', "profile ?? ''"],
    ['the Pfam source is the raw word', 'SOURCE_WORDS[candidate.source] ?? candidate.source', 'candidate.source'],
    ['a coverage is rounded down', 'Math.round(fraction * 100)', 'Math.floor(fraction * 100)'],
    ['a starfish that left no output has no line', "if (view.starfish === 'not_found') return 'starfish was asked for, and the report holds no output of it.';", ''],
    ['a tab with rows says a line', 'if (view.captains.length > 0 || view.components.length > 0 || view.familyGenes.length > 0) return null;', 'if (false) return null;'],
    ['the line says the tool was not asked for', "if (view.starfish === 'no_captains') return `starfish found no ${view.words.singular}.`;", "if (view.starfish === 'no_captains') return 'starfish was not asked for.';"],
    ['the line ignores the input and says candidate captain', '`No ${view.words.singular} on ${view.scaffold}.`', '`No candidate captain on ${view.scaffold}.`'],
    ['the words ignore the input', 'words: captainWords(report),', 'words: { singular: "candidate captain", plural: "candidate captains", Singular: "Candidate captain", Plural: "Candidate captains", starship: false },'],
  ];
  for (const [name, from, to] of MACHINERY) {
    it(`notices: ${name}`, async () => {
      const mutant = await loadMutant('starshipMachinery.ts', from, to);
      const outputs = (m) => {
        const real = m.starshipMachineryView(starshipReport(), R.bgc);
        const genome = scenarios.full;
        const gv = m.starshipMachineryView(genome, genome.bgcs.find((b) => b.consolidated_id === 'BGC_007_NC_007199.1'));
        const lines = ['minimal', 'webjob_notfound'].map((key) => m.starshipMachineryLine(m.starshipMachineryView(scenarios[key], scenarios[key].bgcs[0])));
        const other = starshipReport();
        other.starfish_captains.push({ ...clone(R.starfish_captains[0]), gene_id: 'zzz', contig: 'other_contig' });
        const missing = starshipReport();
        missing.starfish_captains[1] = { ...missing.starfish_captains[1], captain_family: null, family_bitscore: null, family_evalue: null };
        const reordered = starshipReport();
        reordered.starfish_captains.reverse();
        reordered.starship_components = [clone(COMPONENTS[1]), clone(COMPONENTS[0]), clone(COMPONENTS[2])];
        const empty = starshipReport({ starfish_captains: [], starship_captain_candidates: [], starship_components: [] });
        // DERIVED: a MYB component on a captain's gene is no captain's component; a summary the dataset holds without Gene Prediction's input is no sequence; a coverage at .5051
        const myb = starshipReport({ starship_components: [{ ...clone(COMPONENTS[2]), locus_tag: R.starfish_captains[0].gene_id }] });
        const noStep0 = starshipReport({ metadata: { gene_prediction: clone(R.gene_prediction) } });
        const rounded = starshipReport();
        rounded.starship_captain_candidates[1].domain_coverage = 0.5051;
        const ranEmpty = { ...clone(scenarios.full), starfish_captains: [] };
        // T632: a genome BGC with the list, the same BGC with a recorded EMPTY list (the nearest captain's record stays alone), one with no nearest captain
        const listed = withCaptains(genomeBgc('BGC_007_NC_007199.1'));
        const emptyList = { ...clone(listed), mobilome: { ...clone(listed.mobilome), captains: [] } };
        return JSON.stringify([
          m.starshipMachineryView(genome, listed).captains,
          m.starshipMachineryView(genome, emptyList).captains,
          m.starshipMachineryView(genome, withCaptains(genomeBgc('BGC_001_NC_007199.1'))).captains,
          real,
          gv,
          lines,
          m.starshipMachineryView(other, R.bgc),
          m.starshipMachineryView(missing, R.bgc).captains[1],
          m.starshipMachineryView(reordered, R.bgc),
          m.starshipMachineryView(genome, genome.bgcs[0]).length,
          m.starshipMachineryLine(real),
          m.starshipMachineryLine(m.starshipMachineryView(empty, R.bgc)),
          m.starshipMachineryLine(m.starshipMachineryView({ ...genome, starfish_captains: genome.starfish_captains.map((c) => ({ ...c, contig: 'elsewhere' })) }, genome.bgcs[0])),
          // T634: the same two lines on a Starship sequence say captain
          m.starshipMachineryLine(m.starshipMachineryView(starshipReport({ starship_captain_candidates: [], starship_components: [], starfish_captains: R.starfish_captains.map((c) => ({ ...clone(c), contig: 'elsewhere' })) }), R.bgc)),
          m.starshipMachineryLine(m.starshipMachineryView(starshipReport({ starship_captain_candidates: [], starship_components: [], starfish_captains: [], tools_detected: ['starfish'] }), R.bgc)),
          m.starshipMachineryView(myb, R.bgc).captains,
          m.starshipMachineryView(noStep0, R.bgc).length,
          m.starshipMachineryView(rounded, R.bgc).familyGenes,
          m.starshipMachineryLine(m.starshipMachineryView(ranEmpty, ranEmpty.bgcs[0])),
        ]);
      };
      assert.notStrictEqual(outputs(mutant), outputs(sm), `the battery did not notice: ${name}`);
    });
  }

  const ELEMENT = [
    ['a not-recorded cell is shown', "return text === '' || text === NOT_RECORDED_CELL ? null : text;", "return text === '' ? null : text;"],
    ['an empty cell is shown', "return text === '' || text === NOT_RECORDED_CELL ? null : text;", "return text === NOT_RECORDED_CELL ? null : text;"],
    ['the length has no thousands separator', "n.toLocaleString('en-US')", 'String(n)'],
    ['the unit is dropped', "Number.isFinite(n) && Number.isInteger(n) ? `${n.toLocaleString('en-US')} ${unit}` : `${value} ${unit}`", 'value'],
    ['the repeats come before the family', "{ column: 'family', label: 'Family' },", "{ column: 'direct_repeats', label: 'Direct repeats (DR)' },\n  { column: 'family', label: 'Family' },"],
    ['a row with no field is kept', '.filter((row) => row.fields.length > 0);', ''],
    ['Windows line ends break the header', "const lines = tsv.split(/\\r?\\n/).filter((line) => line !== '');", "const lines = tsv.split('\\n').filter((line) => line !== '');"],
  ];
  for (const [name, from, to] of ELEMENT) {
    it(`notices: ${name}`, async () => {
      const mutant = await loadMutant('starshipElement.ts', from, to);
      const header = 'sample\telement_length_bp\tstarbase_accession\tfamily\tdirect_repeats';
      const inputs = [
        `${SUMMARY_HEADER}\n${SUMMARY_ROW}\n`,
        `${header}\r\nS1\t62273\tS1\tHephaestus\tDR 1-8\r\n`,
        `${SUMMARY_HEADER}\n`,
        `${header}\nS1\tnot recorded\t\tnot recorded\t\n`,
        `${header}\nS1\t62273.5\tS1\t\t\n`,
      ];
      const outputs = (m) => JSON.stringify(inputs.map((text) => m.elementRows(text)));
      assert.notStrictEqual(outputs(mutant), outputs(se), `the battery did not notice: ${name}`);
    });
  }
});
