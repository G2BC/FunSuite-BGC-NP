import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { ANNOTATOR_TOOL_KEYS, detectorToolNames, evidenceToolNames, isAnnotatorTool, toolKey } from '../utils/detectorTools.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const MODELS_PY = path.resolve(here, '../../../src/funsuite_bgc_np/consolidation/models.py');

/** The annotator keys `consolidation/models.py` names once (T447), read from the source. */
export function annotatorKeysOfModels(source) {
  const match = /ANNOTATOR_TOOL_KEYS\s*:\s*frozenset\[str\]\s*=\s*frozenset\(\{([^}]*)\}\)/.exec(source);
  if (!match) return null;
  return [...match[1].matchAll(/["']([^"']+)["']/g)].map((m) => m[1]).sort();
}

const bgc = (...names) => ({ tool_predictions: names.map((tool_name) => ({ tool_name })) });

describe('the web counts detecting tools only (T461)', () => {
  it('detectorToolsMatch: the web annotator set equals ANNOTATOR_TOOL_KEYS of consolidation/models.py', () => {
    const keys = annotatorKeysOfModels(fs.readFileSync(MODELS_PY, 'utf-8'));
    assert.ok(keys && keys.length > 0, 'ANNOTATOR_TOOL_KEYS was not found in models.py');
    assert.deepStrictEqual([...ANNOTATOR_TOOL_KEYS].sort(), keys);
    assert.deepStrictEqual(annotatorKeysOfModels('ANNOTATOR_TOOL_KEYS: frozenset[str] = frozenset({"corefinder"})'), ['corefinder'], 'the reader itself');
  });

  it('normalises a name as models.py tool_key does', () => {
    assert.strictEqual(toolKey('BiG-SCAPE'), 'bigscape');
    assert.strictEqual(toolKey('MIBiG blast'), 'mibigblast');
    for (const name of ['CoreFinder', 'corefinder', 'BiG-SCAPE', 'MIBiG', 'mibig_blast']) assert.ok(isAnnotatorTool(name), name);
    for (const name of ['antiSMASH', 'antismash_8', 'f-BGM', 'FunBGCeX', 'SMIPS', 'CASSIS', 'ICSBGC', 'starfish']) assert.ok(!isAnnotatorTool(name), name);
  });

  it('counts antiSMASH + f-BGM + a CoreFinder annotation as two detectors and keeps three evidence rows', () => {
    const b = bgc('antiSMASH', 'f-BGM', 'CoreFinder');
    assert.deepStrictEqual(detectorToolNames(b), ['antiSMASH', 'f-BGM']);
    assert.deepStrictEqual(evidenceToolNames(b), ['antiSMASH', 'f-BGM', 'CoreFinder']);
  });

  it('collapses repeated and variant names and tolerates a BGC with no evidence', () => {
    assert.deepStrictEqual(detectorToolNames(bgc('antiSMASH', 'antismash_8', 'BiG-SCAPE', 'MIBiG')), ['antiSMASH']);
    assert.deepStrictEqual(detectorToolNames({}), []);
    assert.deepStrictEqual(evidenceToolNames({ tool_predictions: undefined }), []);
    assert.deepStrictEqual(detectorToolNames(bgc('CoreFinder')), []);
  });
});
