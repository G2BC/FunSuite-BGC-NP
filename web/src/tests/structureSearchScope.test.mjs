import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import * as scope from '../utils/structureSearchScope.ts';

// T287 split (b): `utils/structureSearchScope.ts` holds the two values of the structure search's scope that the launcher offers. The values, their order and the default are
// the Python annotator's (`defaults.py` `TOOL_DEFAULTS["structure_search"]` `scopes` and `scope`, which `bgc_annotate/structure_search.py` reads as `SCOPES` and `DEFAULT_SCOPE`), and the server refuses any other string, so this file reads the Python source and
// compares; the launcher's words are checked against the rules document (BA-44).

const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(here, '..', '..', '..');
const python = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'defaults.py'), 'utf-8');
const rules = fs.readFileSync(path.join(repoRoot, 'docs', 'features_and_rules.md'), 'utf-8');

describe('the scope of the structure search', () => {
  it('has the values, the order and the default of the Python annotator', () => {
    const scopes = /"structure_search": \{[^}]*"scopes": \[([^\]]*)\]/.exec(python);
    const fallback = /"structure_search": \{[^}]*"scope": "([^"]+)"/.exec(python);
    assert.ok(scopes && fallback, 'the scope and the scopes are in TOOL_DEFAULTS["structure_search"]');
    assert.deepStrictEqual(
      scopes[1].split(',').map((s) => s.trim().replace(/"/g, '')).filter(Boolean),
      [...scope.STRUCTURE_SEARCH_SCOPES],
    );
    assert.strictEqual(fallback[1], scope.DEFAULT_STRUCTURE_SEARCH_SCOPE);
    assert.strictEqual(scope.STRUCTURE_SEARCH_SCOPES[0], scope.DEFAULT_STRUCTURE_SEARCH_SCOPE);
  });

  it('words each value, and the words state the rule (BA-44)', () => {
    assert.deepStrictEqual(Object.keys(scope.STRUCTURE_SEARCH_SCOPE_WORDS), [...scope.STRUCTURE_SEARCH_SCOPES]);
    assert.ok(scope.STRUCTURE_SEARCH_SCOPE_WORDS.all.includes('100 residues'));
    assert.ok(rules.includes('structure_search.min_protein_length = 100'), 'the rules document states the 100-residue floor the label quotes');
    assert.ok(scope.STRUCTURE_SEARCH_SCOPE_WORDS.dark.includes('InterProScan'));
    assert.ok(/BA-44[^\n]*`scope dark`[^\n]*InterProScan/.test(rules), 'the rules document states the dark scope');
  });

  it('fails when the Python values move (mutants)', () => {
    const mutated = python.replace('"scopes": ["all", "dark"]', '"scopes": ["dark", "all"]');
    const found = /"structure_search": \{[^}]*"scopes": \[([^\]]*)\]/.exec(mutated);
    assert.notDeepStrictEqual(found[1].split(',').map((s) => s.trim().replace(/"/g, '')).filter(Boolean), [...scope.STRUCTURE_SEARCH_SCOPES]);
  });
});
