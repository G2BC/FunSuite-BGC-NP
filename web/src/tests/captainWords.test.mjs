// T634 (board decision 74, the user's decision of 2026-11-01): a starfish YR call is a CAPTAIN on a Starship sequence (Gene Prediction's output) and a CANDIDATE CAPTAIN on a whole genome.
// `utils/captainOrientation.ts` `captainWords(report)` is the ONE place the web decides which, from the dataset's record of its input and nothing else, and mirrors
// `src/funsuite_bgc_np/captain_words.py` (which words BGC Annotate's class label and the reconciliation's sentences). Checked three ways:
//   1. the helper against the Python module and the class map it mirrors (the label of the class, `label_step_0`);
//   2. the words every view takes from it, over the real records the other tests use (the genome `miningStates.scenarios.json` and `annotationRecord.records.json`,
//      the Starship sequence `starshipMachinery.records.json`), the Starship case derived by the one field that tells the input;
//   3. a source scan: the views that name a captain hold no literal of the other word, and the helper's own two forms are the only place they are spelt.
import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import * as cw from '../utils/captainOrientation.ts';
import * as ts from '../utils/toolStates.ts';
import * as ar from '../utils/annotationRecord.ts';
import { scenarios } from './miningScenarios.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(here, '..', '..', '..');
const read = (...parts) => fs.readFileSync(path.join(repoRoot, ...parts), 'utf-8');
const clone = (value) => JSON.parse(JSON.stringify(value));
const ANNOTATION = JSON.parse(fs.readFileSync(path.join(here, 'annotationRecord.records.json'), 'utf-8'));

const STARSHIP = { metadata: { input_from_step: 'gene_prediction' } };
const GENOME = { metadata: {} };

describe('the words for a starfish YR call follow the dataset\'s input (T634)', () => {
  it('is captain for a Starship sequence and candidate captain for anything else', () => {
    assert.strictEqual(cw.captainWords(STARSHIP), cw.CAPTAIN_WORDS);
    assert.deepStrictEqual(
      [cw.CAPTAIN_WORDS.starship, cw.CAPTAIN_WORDS.singular, cw.CAPTAIN_WORDS.plural, cw.CAPTAIN_WORDS.Singular, cw.CAPTAIN_WORDS.Plural],
      [true, 'captain', 'captains', 'Captain', 'Captains'],
    );
    for (const report of [GENOME, {}, null, undefined, { metadata: null }, { metadata: { input_from_step: null } }, { metadata: { input_from_step: 'bgc_mining' } }]) {
      assert.strictEqual(cw.captainWords(report), cw.CANDIDATE_CAPTAIN_WORDS, JSON.stringify(report));
    }
    assert.deepStrictEqual(
      [cw.CANDIDATE_CAPTAIN_WORDS.starship, cw.CANDIDATE_CAPTAIN_WORDS.singular, cw.CANDIDATE_CAPTAIN_WORDS.plural, cw.CANDIDATE_CAPTAIN_WORDS.Singular, cw.CANDIDATE_CAPTAIN_WORDS.Plural],
      [false, 'candidate captain', 'candidate captains', 'Candidate captain', 'Candidate captains'],
    );
  });

  it('is decided by the record of the input alone: the presence of Gene Prediction records on a genome\'s dataset does not make it a Starship sequence', () => {
    for (const metadata of [{ gene_prediction: { input_length_bp: 62273 } }, { starfish_from_step: 'gene_prediction' }, { parameters: { gene_prediction: { requested: true } } }]) {
      assert.strictEqual(cw.captainWords({ metadata, starship_components: [{ family: 'tyr' }], starfish_captains: [{ gene_origin: 'existing' }] }), cw.CANDIDATE_CAPTAIN_WORDS, JSON.stringify(metadata));
    }
  });

  it('equals the Python module that words BGC Annotate (captain_words.py) and the class map label it mirrors', () => {
    const python = read('src', 'funsuite_bgc_np', 'captain_words.py');
    assert.match(python, /STEP_0_INPUT = "gene_prediction"/);
    assert.match(python, /CAPTAIN = CaptainWords\("captain", "captains"\)/);
    assert.match(python, /CANDIDATE_CAPTAIN = CaptainWords\("candidate captain", "candidate captains"\)/);
    const classMap = read('src', 'funsuite_bgc_np', 'resources', 'annotation_class_map.yaml');
    const block = classMap.slice(classMap.indexOf('  - id: starship_captain'), classMap.indexOf('  - id: starship_family_component'));
    assert.strictEqual(block.match(/^    label: (.+)$/m)[1].trim(), ar.CLASS_LABELS.starship_captain, 'the genome label');
    assert.strictEqual(block.match(/^    label_step_0: (.+)$/m)[1].trim(), ar.STARSHIP_CAPTAIN_STEP_0_LABEL, 'the label on a Starship sequence');
    assert.strictEqual(ar.STARSHIP_CAPTAIN_CLASS, 'starship_captain');
    // only the one word differs
    assert.strictEqual(ar.CLASS_LABELS.starship_captain.replace('candidate Starship', 'Starship'), ar.STARSHIP_CAPTAIN_STEP_0_LABEL);
    // `label_step_0` came with class map 1.9.0 (T634): a later version keeps it, so the pin is a floor, not an exact version
    const [major, minor] = classMap.match(/^version: "(\d+)\.(\d+)\.\d+"/m).slice(1).map(Number);
    assert.ok(major > 1 || (major === 1 && minor >= 9), `class map ${major}.${minor} is older than 1.9`);
  });

  it('counts and labels in the dataset\'s words', () => {
    assert.deepStrictEqual([cw.captainCount(1, cw.CAPTAIN_WORDS), cw.captainCount(3, cw.CAPTAIN_WORDS)], ['1 captain', '3 captains']);
    assert.deepStrictEqual([cw.captainCount(1, cw.CANDIDATE_CAPTAIN_WORDS), cw.captainCount(0, cw.CANDIDATE_CAPTAIN_WORDS)], ['1 candidate captain', '0 candidate captains']);
    assert.strictEqual(cw.captainLabel(cw.CAPTAIN_WORDS), 'Captain (starfish Gene Finder)');
    assert.strictEqual(cw.captainLabel(cw.CANDIDATE_CAPTAIN_WORDS), 'Candidate captain (starfish Gene Finder)');
    const deepDive = read('web', 'src', 'components', 'inspector', 'MobilomeDeepDive.tsx');
    assert.ok(deepDive.includes(`export const CAPTAIN_LABEL = '${cw.captainLabel(cw.CANDIDATE_CAPTAIN_WORDS)}';`), 'the constant the dashboard still reads is the genome form of captainLabel');
  });
});

describe('the sentences that name a captain, in both words (T634)', () => {
  it('says why a BGC has no nearest captain with the dataset\'s noun', () => {
    for (const [words, noun] of [[cw.CAPTAIN_WORDS, 'captain'], [cw.CANDIDATE_CAPTAIN_WORDS, 'candidate captain']]) {
      assert.strictEqual(cw.captainNoneWithin(1000, 0, 'S1', words).text, `No ${noun} on contig S1.`);
      assert.strictEqual(cw.captainNoneWithin(1000, 2, 'S1', words).text, `No ${noun} within 1,000 bp of this BGC (2 ${noun}s on contig S1, all farther).`);
      assert.strictEqual(cw.captainNoneWithin(null, 1, 'S1', words).text, `No ${noun} within the run's distance threshold of this BGC (1 ${noun} on contig S1).`);
    }
    // the default is the genome's: a caller that does not know the input says what it always said
    assert.strictEqual(cw.captainNoneWithin(1000, 0, 'S1').text, 'No candidate captain on contig S1.');
  });

  it('words the state of starfish for a report in the dataset\'s noun, and the genome constants are the genome form of the same function', () => {
    for (const state of Object.keys(ts.STARFISH_RUN_STATE_TEXT)) {
      assert.strictEqual(ts.starfishRunStateText(state, cw.CANDIDATE_CAPTAIN_WORDS), ts.STARFISH_RUN_STATE_TEXT[state], state);
    }
    for (const state of Object.keys(ts.STARFISH_CELL_WORDS)) {
      assert.strictEqual(ts.starfishCellWord(state, cw.CANDIDATE_CAPTAIN_WORDS), ts.STARFISH_CELL_WORDS[state], state);
    }
    assert.strictEqual(ts.starfishRunStateText('no_captains', cw.CAPTAIN_WORDS), 'starfish found no captain in this sequence.');
    assert.strictEqual(ts.starfishRunStateText('not_recorded', cw.CAPTAIN_WORDS), 'starfish ran, but this report was consolidated before FunSuite recorded captains. Re-run consolidation to show them.');
    assert.strictEqual(ts.starfishCellWord('no_captains', cw.CAPTAIN_WORDS), 'No captain');
    assert.strictEqual(ts.starfishCellWord('not_recorded', cw.CAPTAIN_WORDS), 'Captains not recorded');
    for (const state of ['not_requested', 'not_found', 'not_in_report']) {
      assert.strictEqual(ts.starfishRunStateText(state, cw.CAPTAIN_WORDS), ts.starfishRunStateText(state, cw.CANDIDATE_CAPTAIN_WORDS), `${state} names no captain`);
    }
  });

  it('words the starfish row of the mining states by the input of the real dataset', () => {
    const genome = scenarios.full;
    const row = (report) => ts.miningStates(report).find((s) => s.tool === 'starfish');
    assert.strictEqual(row(genome).produced, '3 candidate captains');
    const sequence = { ...clone(genome), metadata: { ...clone(genome.metadata), input_from_step: 'gene_prediction' } };
    assert.strictEqual(row(sequence).produced, '3 captains');
    const none = { ...clone(sequence), starfish_captains: [] };
    assert.strictEqual(row(none).produced, 'no captain');
    assert.strictEqual(row({ ...clone(genome), starfish_captains: [] }).produced, 'no candidate captain');
  });
});

describe('the class of a gene starfish\'s YR search called (T634)', () => {
  const geneOfCaptain = (words) => {
    const bgc = clone(ANNOTATION.bgcs.find((b) => b.consolidated_id === 'BGC_001_NC_007199.1'));
    const gene = bgc.genes.find((g) => g.annotation);
    gene.annotation = { ...gene.annotation, protein_class: 'starship_captain', role: 'starship_machinery' };
    return ar.geneAnnotation(gene, bgc, words);
  };

  it('is the class map\'s label_step_0 on a Starship sequence and the genome label otherwise (the real record, its class field set: no real tree holds one outside a Starship)', () => {
    assert.strictEqual(geneOfCaptain(cw.CAPTAIN_WORDS).gene.classWord, 'Starship captain (tyrosine recombinase)');
    assert.strictEqual(geneOfCaptain(cw.CANDIDATE_CAPTAIN_WORDS).gene.classWord, 'candidate Starship captain (tyrosine recombinase)');
    assert.strictEqual(geneOfCaptain(undefined).gene.classWord, 'candidate Starship captain (tyrosine recombinase)', 'a caller that shows no class words gets the genome\'s');
    assert.strictEqual(geneOfCaptain(cw.CAPTAIN_WORDS).gene.classId, 'starship_captain');
  });

  it('leaves every other class as it is, whatever the input', () => {
    for (const id of Object.keys(ar.CLASS_LABELS).filter((key) => key !== 'starship_captain')) {
      assert.strictEqual(ar.classWordFor(id, cw.CAPTAIN_WORDS), ar.classWord(id), id);
      assert.strictEqual(ar.classWordFor(id, cw.CANDIDATE_CAPTAIN_WORDS), ar.classWord(id), id);
    }
    assert.strictEqual(ar.classWordFor('a_class_this_build_does_not_know', cw.CAPTAIN_WORDS), 'a_class_this_build_does_not_know');
  });
});

describe('the views that name a captain hold no literal of the other word (T634 source scan)', () => {
  const strip = (code) => code.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '');
  // views that take the dataset's words (`captainWords(report)`): no "candidate captain" typed in them
  const VIEWS = [
    'utils/starshipMachinery.ts',
    'components/inspector/StarshipMachineryTab.tsx',
    'components/visualizer/GenomicTrackCanvas.tsx',
    'components/common/NearestCaptainCell.tsx',
    // T630 (board decision 73) took the dashboard and the Explorer to the same words: the tile, the chart, the two column heads, the Explorer's note and starfish's statement
    'components/dashboard/KpiBanner.tsx',
    'components/dashboard/MobilomeRadar.tsx',
    'components/dashboard/TopHitsTable.tsx',
    'components/common/MiningToolStates.tsx',
  ];
  it('holds no "candidate captain" literal, and asks the one helper', () => {
    for (const rel of VIEWS) {
      const code = strip(read('web', 'src', rel));
      assert.doesNotMatch(code, /candidate captain/i, `${rel} spells the genome's noun itself: take it from captainWords(report)`);
      assert.match(code, /captainWords\(|\bwords\b|view\.words/, `${rel} takes its words from the helper`);
    }
  });

  it('spells the two forms in the one helper (and the genome constants of toolStates and MobilomeDeepDive that the Dashboard still reads)', () => {
    const helper = strip(read('web', 'src', 'utils', 'captainOrientation.ts'));
    assert.match(helper, /singular: 'captain'/);
    assert.match(helper, /singular: 'candidate captain'/);
    assert.match(helper, /readsStepZeroOutput\(report\) \? CAPTAIN_WORDS : CANDIDATE_CAPTAIN_WORDS/);
    assert.doesNotMatch(helper, /input_from_step/, 'the one reader of the record is genePrediction.ts');
  });

  it('takes the words of the Dashboard and the Explorer from the one helper, the genome constants staying for the views that do not know the input (T630)', () => {
    const kpi = strip(read('web', 'src', 'components', 'dashboard', 'KpiBanner.tsx'));
    assert.match(kpi, /label: captainLabel\(captainWords\(report\)\)/);
    assert.match(kpi, /starfishRunStateText\(captainRunState as Exclude<typeof captainRunState, 'captains'>, captainWords\(report\)\)/);
    assert.doesNotMatch(kpi, /\bCAPTAIN_LABEL\b|STARFISH_RUN_STATE_TEXT/);
    const radar = strip(read('web', 'src', 'components', 'dashboard', 'MobilomeRadar.tsx'));
    assert.match(radar, /const words = captainWords\(report\);/);
    assert.match(radar, /\{words\.Plural\} by family/);
    assert.match(radar, /captainCount\(count, words\)/);
    assert.doesNotMatch(radar, /\bCAPTAIN_LABEL\b/);
    // T772b: the Explorer's table has no captain column any more (the Starship Machinery tab and the dashboard's top hits show it)
    assert.match(strip(read('web', 'src', 'components', 'dashboard', 'TopHitsTable.tsx')), /Nearest \{captainWords\(report\)\.singular\}<\/th>/);
    assert.doesNotMatch(strip(read('web', 'src', 'components', 'explorer', 'BgcDataGrid.tsx')), /captain/i, 'the Explorer draws no captain column');
    const mining = strip(read('web', 'src', 'components', 'common', 'MiningToolStates.tsx'));
    assert.match(mining, /starfishRunStateText\(state, captainWords\(report\)\)/);
    assert.doesNotMatch(mining, /STARFISH_RUN_STATE_TEXT/);
    // the launcher's starfish card follows the box that decides the input
    const home = strip(read('web', 'src', 'pages', 'HomePage.tsx'));
    assert.match(home, /const starfishWords = genePrediction \? CAPTAIN_WORDS : CANDIDATE_CAPTAIN_WORDS;/);
    assert.match(home, /\$\{starfishWords\.Plural\} \(Optional\)/);
    assert.doesNotMatch(home.slice(home.indexOf('const STEP_OVERVIEW'), home.indexOf('interface BgcMiningToolDef')), /candidate captain/i, 'the overview card names no candidate captain');
  });
});
