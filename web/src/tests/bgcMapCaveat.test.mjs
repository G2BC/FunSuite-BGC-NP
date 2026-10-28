// T455 (the user's decision of 2026-10-28): the web words the BGC-MAP training-set caveat in ONE place, `utils/bgcMapCaveat.ts`, and it is the same
// sentence as the Python constant the CLI help, the run log and the docs quote (`bgc_mac_map.BGC_MAP_TRAINING_CAVEAT`). The Python file is read as
// text (its string literals concatenated), so a copy that drifts fails here, and the mutants prove the comparison can fail.
import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { BGC_MAP_TRAINING_CAVEAT } from '../utils/bgcMapCaveat.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const repo = path.resolve(here, '..', '..', '..');
const python = fs.readFileSync(path.join(repo, 'src', 'funsuite_bgc_np', 'bgc_mac_map.py'), 'utf-8');

/** The value of `NAME: str = ( "..." "..." )` in a Python source: its adjacent string literals, joined. */
function pythonString(source, name) {
  const match = new RegExp(`^${name}: str = \\(\\n((?:[ \\t]+"(?:[^"\\\\\\n]|\\\\.)*"\\n)+)\\)`, 'm').exec(source);
  assert.ok(match, `${name} is not a parenthesised string constant of bgc_mac_map.py`);
  return [...match[1].matchAll(/"((?:[^"\\\n]|\\.)*)"/g)].map((m) => JSON.parse(`"${m[1]}"`)).join('');
}

describe('the BGC-MAP training-set caveat is one sentence in Python and in the web (T455)', () => {
  it('is the Python constant, word for word', () => {
    assert.strictEqual(BGC_MAP_TRAINING_CAVEAT, pythonString(python, 'BGC_MAP_TRAINING_CAVEAT'));
  });

  it('states what the user asked for and nothing more: MIBiG 4.0, Af293, in-distribution, not measured', () => {
    for (const phrase of ['BGC-MAP is trained on MIBiG 4.0', 'contains Aspergillus fumigatus Af293', 'in-distribution', 'its correctness has not been measured']) {
      assert.ok(BGC_MAP_TRAINING_CAVEAT.includes(phrase), phrase);
    }
    assert.ok(!/BGC-MAC/i.test(BGC_MAP_TRAINING_CAVEAT), 'it is about BGC-MAP only: the web shows nothing of BGC-MAC');
  });

  it('can fail: a changed word on either side is caught', () => {
    const drifted = python.replace('which contains Aspergillus fumigatus Af293', 'which contains Aspergillus fumigatus');
    assert.notStrictEqual(BGC_MAP_TRAINING_CAVEAT, pythonString(drifted, 'BGC_MAP_TRAINING_CAVEAT'));
    assert.throws(() => pythonString(python.replace('BGC_MAP_TRAINING_CAVEAT: str = (', 'BGC_MAP_TRAINING_CAVEAT = ('), 'BGC_MAP_TRAINING_CAVEAT'));
    // the measured correctness of BGC-MAC is a different constant, with its own numbers, and is not the web's
    const note = pythonString(python, 'BGC_MAC_CORRECTNESS_NOTE');
    assert.ok(note.includes('6 times') && note.includes('27 of 53') && note.includes('1 of 5') && note.includes('MIBiG 4.0'));
    assert.notStrictEqual(note, pythonString(python, 'BGC_MAP_TRAINING_CAVEAT'));
  });
});
