import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { isStarship, sampleKind } from '../utils/sampleKind.ts';
import { captainWords } from '../utils/captainOrientation.ts';
import { readsStepZeroOutput } from '../utils/genePrediction.ts';

// T795: `utils/sampleKind.ts` is the ONE reader of the kind of a sample (`metadata.input_from_step`). A genome is what BGC Mining read from the input file itself; a Starship is what it
// read from Gene Prediction's output. `utils/genePrediction.ts` (`readsStepZeroOutput`) and `utils/captainOrientation.ts` (`captainWords`) ask it; no other file reads the record.

const here = path.dirname(fileURLToPath(import.meta.url));
const src = path.resolve(here, '..');
const read = (...parts) => fs.readFileSync(path.join(src, ...parts), 'utf-8');

// the real records: SSB000756.1 is a Starship of Gene Prediction (T632's tree), Af293's consolidation a genome
const STARSHIP = JSON.parse(read('tests', 'sequenceGenes.records.json'));
const GENOME = { metadata: { captain_max_distance_bp: 1000, tool_runs: {} }, bgcs: [] };

describe('The kind of a sample is read in one place (T795)', () => {
  it('is a Starship when BGC Mining read Gene Prediction\'s output, and a genome otherwise', () => {
    assert.strictEqual(sampleKind(STARSHIP), 'starship');
    assert.strictEqual(isStarship(STARSHIP), true);
    assert.strictEqual(sampleKind(GENOME), 'genome');
    assert.strictEqual(isStarship(GENOME), false);
  });

  it('never reads "not recorded" as a Starship', () => {
    for (const report of [null, undefined, {}, { metadata: null }, { metadata: [] }, { metadata: 'gene_prediction' }, { metadata: {} }, { metadata: { input_from_step: null } }, { metadata: { input_from_step: '' } }, { metadata: { input_from_step: 'bgc_mining' } }, { metadata: { input_from_step: 'Gene_Prediction' } }, { metadata: { input_from_step: ['gene_prediction'] } }]) {
      assert.strictEqual(sampleKind(report), 'genome', JSON.stringify(report));
    }
  });

  it('a Gene Prediction record with another input is still a genome (the kind is the input\'s, not the presence of a summary)', () => {
    const report = { metadata: { gene_prediction: { strategy: 'combined' }, input_from_step: 'bgc_mining' } };
    assert.strictEqual(sampleKind(report), 'genome');
  });

  it('is what the two views that ask it ask: the captain words and the Gene Prediction reading of BGC Annotate follow it', () => {
    for (const report of [STARSHIP, GENOME, null, { metadata: { input_from_step: 'gene_prediction' } }]) {
      assert.strictEqual(readsStepZeroOutput(report), isStarship(report));
      assert.strictEqual(captainWords(report).starship, isStarship(report));
      assert.strictEqual(captainWords(report).singular, isStarship(report) ? 'captain' : 'candidate captain');
    }
  });

  it('is the only file that reads the record: no other source names metadata.input_from_step', () => {
    const offenders = [];
    const walk = (dir) => {
      for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) {
          if (entry.name !== 'tests') walk(full);
        } else if (/\.(ts|tsx)$/.test(entry.name)) {
          const code = fs.readFileSync(full, 'utf-8').replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '');
          const rel = path.relative(src, full);
          if (/input_from_step/.test(code) && rel !== path.join('utils', 'sampleKind.ts') && rel !== path.join('types', 'bgc.ts')) offenders.push(rel);
        }
      }
    };
    walk(src);
    assert.deepStrictEqual(offenders, []);
  });

  it('is asked by name from genePrediction.ts and captainOrientation.ts', () => {
    assert.match(read('utils', 'genePrediction.ts'), /import \{ isStarship \} from '\.\/sampleKind\.ts';/);
    assert.match(read('utils', 'genePrediction.ts'), /export const readsStepZeroOutput = \(report: \{ metadata\?: unknown \} \| null \| undefined\): boolean => isStarship\(report\);/);
    assert.match(read('utils', 'captainOrientation.ts'), /import \{ isStarship \} from '\.\/sampleKind\.ts';/);
    assert.match(read('utils', 'captainOrientation.ts'), /\(isStarship\(report\) \? CAPTAIN_WORDS : CANDIDATE_CAPTAIN_WORDS\)/);
  });
});
