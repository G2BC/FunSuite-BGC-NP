import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as frc from '../utils/funbgcexRippCall.ts';

// T372 (decision 42): `utils/funbgcexRippCall.ts` is the one place the RiPP card learns what FunBGCeX itself called the precursor of a RiPP
// cluster whose hunter had no antiSMASH region (`funbgcex_ripp_calls`, Chemical Structure guide 4.7 and 4.8). This file checks it three ways:
//   1. against the real record: the call the Chemical Structure step wrote for BGC_002 of the demo `NC_007199.1` (FunBGCeX's BGC2:
//      AFUA_6G00690, its repeat x3, the UstYa neighbour AFUA_6G00680), line for line, and against the model (the keys it reads are the
//      ones `models.py` declares) and the guide (it quotes the block's sentences), so none of them drifts unseen;
//   2. against hand-written records: an absent field, an empty list, entries that are not what the Chemical Structure step writes, null
//      values with and without the record's reason, an identity that JSON carries without FunBGCeX's decimal;
//   3. against mutants: each rule is changed in a copy of the module, and the battery must notice.

const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(here, '..', '..', '..');
const read = (...parts) => fs.readFileSync(path.join(repoRoot, ...parts), 'utf-8');
const models = read('src', 'funsuite_bgc_np', 'consolidation', 'models.py');
const guide = read('docs', 'chemical_structure.md');
const types = read('web', 'src', 'types', 'bgc.ts');

/** The call the Chemical Structure step wrote for BGC_002 of `NC_007199.1` (`funbgcex_ripp_calls[0]`), as recorded (JSON: 30.0 reads as 30). */
const REAL_CALL = {
  funbgcex_bgc: 'BGC2',
  precursors: [
    { locus_tag: 'AFUA_6G00690', length: 213, repeated_sequence: 'DEEPSPTTTCTETETPTPANYGDYGDYGNYGQYGDYGHYKR', repeat_count: 3, not_recorded: {} },
  ],
  usty_homologues: [
    {
      locus_tag: 'AFUA_6G00680',
      funbgcex_pfam: ['UstYa'],
      homologue: { name: 'DUF3328 protein ApgYe', accession: 'FBGC00813', identity: 30 },
      not_recorded: {},
    },
  ],
  not_recorded: {},
  source_file: 'NC_007199.1_analysis.csv',
  method: 'upstream:funbgcex@1.0.1',
};

const record = (calls) => ({ bgc_id: 'BGC_002_NC_007199.1', funbgcex_ripp_calls: calls });
const line = (label, value, recorded = true, sequence = false) => ({ label, value, recorded, sequence });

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
  const L = mod.FUNBGCEX_LABELS;

  check('the real call becomes the lines of the card, value for value', () => {
    assert.deepStrictEqual(mod.funbgcexRippCalls(record([REAL_CALL])), {
      state: 'calls',
      calls: [
        {
          provenance: 'FunBGCeX cluster BGC2, read from NC_007199.1_analysis.csv: upstream:funbgcex@1.0.1',
          precursors: [
            {
              locusTag: 'AFUA_6G00690',
              fields: [
                line(L.precursor, 'AFUA_6G00690'),
                line(L.length, '213 aa'),
                line(L.repeat, 'DEEPSPTTTCTETETPTPANYGDYGDYGNYGQYGDYGHYKR', true, true),
                line(L.count, '3'),
              ],
            },
          ],
          usty: [
            {
              locusTag: 'AFUA_6G00680',
              fields: [
                line(L.usty, 'AFUA_6G00680'),
                line(L.profiles, 'UstYa'),
                line(L.homologue, 'DUF3328 protein ApgYe'),
                line(L.homologueId, 'FBGC00813'),
                line(L.identity, '30.0 %'),
              ],
            },
          ],
          ustyNote: null,
        },
      ],
    });
  });

  check('a record without the field shows nothing new; an empty list says so', () => {
    for (const prediction of [null, undefined, {}, { funbgcex_ripp_calls: null }, { funbgcex_ripp_calls: 'x' }, { funbgcex_ripp_calls: {} }]) {
      assert.deepStrictEqual(mod.funbgcexRippCalls(prediction), { state: 'not_recorded' });
    }
    assert.deepStrictEqual(mod.funbgcexRippCalls(record([])), { state: 'none', text: mod.FUNBGCEX_RIPP_NONE });
  });

  check('an entry that is not what the Chemical Structure step writes is dropped', () => {
    const bad = [
      null,
      'BGC2',
      { ...REAL_CALL, funbgcex_bgc: '' },
      { ...REAL_CALL, precursors: [] },
      { ...REAL_CALL, precursors: [{ ...REAL_CALL.precursors[0], locus_tag: ' ' }] },
      { ...REAL_CALL, precursors: 'AFUA_6G00690' },
    ];
    for (const call of bad) assert.deepStrictEqual(mod.funbgcexRippCalls(record([call])), { state: 'not_recorded' }, JSON.stringify(call));
    const kept = mod.funbgcexRippCalls(record([null, REAL_CALL]));
    assert.strictEqual(kept.state, 'calls');
    assert.strictEqual(kept.calls.length, 1);
    const noUstyTag = mod.funbgcexRippCalls(record([{ ...REAL_CALL, usty_homologues: [{ ...REAL_CALL.usty_homologues[0], locus_tag: null }] }]));
    assert.deepStrictEqual(noUstyTag.calls[0].usty, []);
    assert.strictEqual(noUstyTag.calls[0].ustyNote, mod.FUNBGCEX_USTY_NONE);
  });

  check('a null value prints the record reason, never a default', () => {
    const precursor = {
      locus_tag: ' P1 ',  // trimmed, as every string
      length: null,
      repeated_sequence: null,
      repeat_count: null,
      not_recorded: { length: "x_analysis.csv has no 'length' column", repeated_sequence: "FunBGCeX wrote 'none' in 'repeated_sequence'" },
    };
    const view = mod.funbgcexRippCalls(record([{ ...REAL_CALL, precursors: [precursor] }]));
    assert.deepStrictEqual(view.calls[0].precursors[0].fields, [
      line(L.precursor, 'P1'),
      line(L.length, "Not recorded: x_analysis.csv has no 'length' column", false),
      line(L.repeat, "Not recorded: FunBGCeX wrote 'none' in 'repeated_sequence'", false),
      line(L.count, 'Not recorded', false),
    ]);
  });

  check('a homologue FunBGCeX did not find is one line with the reason; its missing parts say theirs', () => {
    const none = { locus_tag: 'U1', funbgcex_pfam: ['PhomB'], homologue: null, not_recorded: { homologue: "FunBGCeX wrote 'none' in 'known_homologue full name'" } };
    const partial = {
      locus_tag: 'U2',
      funbgcex_pfam: ['VicYx', 'UstYa'],
      homologue: { name: 'DUF3328 protein VicYb', accession: null, identity: null },
      not_recorded: { 'homologue.accession': "FunBGCeX wrote 'none' in 'known_homologue FBGC or FPROT ID'" },
    };
    const view = mod.funbgcexRippCalls(record([{ ...REAL_CALL, usty_homologues: [none, partial] }]));
    assert.deepStrictEqual(view.calls[0].usty, [
      { locusTag: 'U1', fields: [line(L.usty, 'U1'), line(L.profiles, 'PhomB'), line(L.homologue, "Not recorded: FunBGCeX wrote 'none' in 'known_homologue full name'", false)] },
      {
        locusTag: 'U2',
        fields: [
          line(L.usty, 'U2'),
          line(L.profiles, 'VicYx, UstYa'),  // FunBGCeX's order, never sorted
          line(L.homologue, 'DUF3328 protein VicYb'),
          line(L.homologueId, "Not recorded: FunBGCeX wrote 'none' in 'known_homologue FBGC or FPROT ID'", false),
          line(L.identity, 'Not recorded', false),
        ],
      },
    ]);
  });

  check('a cluster with no UstY homologue says why: the record reason, else the fixed sentence', () => {
    const noColumn = { ...REAL_CALL, usty_homologues: [], not_recorded: { usty_homologues: "x has no 'Pfam' column, so FunBGCeX's UstY homologues cannot be read" } };
    assert.strictEqual(mod.funbgcexRippCalls(record([noColumn])).calls[0].ustyNote, "Not recorded: x has no 'Pfam' column, so FunBGCeX's UstY homologues cannot be read");
    assert.strictEqual(mod.funbgcexRippCalls(record([{ ...REAL_CALL, usty_homologues: [] }])).calls[0].ustyNote, mod.FUNBGCEX_USTY_NONE);
  });

  check("the identity keeps FunBGCeX's one decimal and is never rounded", () => {
    assert.strictEqual(mod.identityText(30), '30.0 %');
    assert.strictEqual(mod.identityText(27.3), '27.3 %');
    assert.strictEqual(mod.identityText(0), '0.0 %');
    assert.strictEqual(mod.identityText(33.25), '33.25 %');
  });

  check('the provenance names the cluster, the file and the method as recorded', () => {
    const view = mod.funbgcexRippCalls(record([{ ...REAL_CALL, source_file: '', method: '' }]));
    assert.strictEqual(view.calls[0].provenance, 'FunBGCeX cluster BGC2: no method recorded');
    const two = mod.funbgcexRippCalls(record([REAL_CALL, { ...REAL_CALL, funbgcex_bgc: 'BGC7', method: 'upstream:funbgcex@1.0.2' }]));
    assert.deepStrictEqual(two.calls.map((c) => c.provenance), [
      'FunBGCeX cluster BGC2, read from NC_007199.1_analysis.csv: upstream:funbgcex@1.0.1',
      'FunBGCeX cluster BGC7, read from NC_007199.1_analysis.csv: upstream:funbgcex@1.0.2',
    ]);
  });

  check('the fixed sentences', () => {
    assert.strictEqual(mod.FUNBGCEX_RIPP_TITLE, "FunBGCeX's own RiPP precursor call");
    assert.strictEqual(mod.FUNBGCEX_RIPP_NONE, 'FunBGCeX called no RiPP precursor in the clusters of this BGC.');
    assert.strictEqual(mod.FUNBGCEX_USTY_NONE, 'FunBGCeX names no UstY homologue in this cluster.');
    assert.ok(mod.FUNBGCEX_RIPP_MEANING.includes('FunBGCeX names no core peptide, family or cleavage position, and FunSuite computes none from them.'));
  });

  return wrong;
}

describe("FunBGCeX's own RiPP precursor call is read from the record in one place and printed as recorded (T372)", () => {
  it('passes its own battery (the real BGC_002 call, hand-written records, the edge cases)', () => {
    assert.deepStrictEqual(battery(frc), []);
  });

  it('reads the keys the model declares, and the types declare the same', () => {
    const fieldsOf = (source, start, end) => [...source.slice(source.indexOf(start), source.indexOf(end, source.indexOf(start))).matchAll(/\n {4}([a-z_]+):/g)].map((m) => m[1]);
    const helper = fs.readFileSync(path.join(here, '..', 'utils', 'funbgcexRippCall.ts'), 'utf-8');
    const reads = new Set([...helper.matchAll(/\b(?:entry|call|homologue|reasons)\??\.([a-z_]+)\b/g)].map((m) => m[1]));
    const declared = new Set([
      ...fieldsOf(models, 'class FunbgcexHomologue(', '\nclass '),
      ...fieldsOf(models, 'class FunbgcexRippPrecursor(', '\nclass '),
      ...fieldsOf(models, 'class FunbgcexUstyHomologue(', '\nclass '),
      ...fieldsOf(models, 'class FunbgcexRippCall(', '\nclass '),
    ]);
    for (const key of reads) assert.ok(declared.has(key) || key === 'usty_homologues', `the helper reads ${key}, which models.py does not declare`);
    for (const key of ['funbgcex_bgc', 'precursors', 'usty_homologues', 'source_file', 'method', 'locus_tag', 'length', 'repeated_sequence', 'repeat_count', 'funbgcex_pfam', 'homologue', 'name', 'accession', 'identity']) {
      assert.ok(declared.has(key), `models.py declares ${key}`);
      assert.ok(new RegExp(`\\n {2}${key}\\??:`).test(types), `bgc.ts declares ${key}`);
    }
    assert.ok(helper.includes('prediction?.funbgcex_ripp_calls'));
    // what the producer writes for a missing value is the reason the card prints
    const parser = read('src', 'funsuite_bgc_np', 'consolidation', 'parsers', 'funbgcex.py');
    for (const key of ['"homologue.accession"', '"homologue.identity"', 'key="homologue"', '"usty_homologues"']) assert.ok(parser.includes(key), `the reader writes not_recorded[${key}]`);
    for (const key of ["'homologue.accession'", "'homologue.identity'", "'homologue'", "'repeated_sequence'", "'repeat_count'", "'length'", "'funbgcex_pfam'"]) assert.ok(helper.includes(key), `the helper reads not_recorded[${key}]`);
  });

  it("is quoted by the Chemical Structure guide: the block's title and sentences, and the real BGC_002 call", () => {
    for (const text of [frc.FUNBGCEX_RIPP_TITLE, frc.FUNBGCEX_RIPP_MEANING, frc.FUNBGCEX_RIPP_NONE, frc.FUNBGCEX_USTY_NONE]) {
      assert.ok(guide.includes(text), `the guide must quote: ${text}`);
    }
    const view = frc.funbgcexRippCalls(record([REAL_CALL]));
    assert.ok(guide.includes(view.calls[0].provenance), 'the guide must show the provenance line of BGC_002');
  });
});

describe('The battery can fail: mutated copies of utils/funbgcexRippCall.ts disagree with it (T372)', () => {
  const source = fs.readFileSync(path.join(here, '..', 'utils', 'funbgcexRippCall.ts'), 'utf-8');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-funbgcexripp-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/funbgcexRippCall.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const MUTANTS = [
    ['an absent field reads as an empty list', "if (!Array.isArray(recorded)) return { state: 'not_recorded' };", "if (!Array.isArray(recorded)) return { state: 'none', text: FUNBGCEX_RIPP_NONE };"],
    ['an empty list shows nothing', "if (recorded.length === 0) return { state: 'none', text: FUNBGCEX_RIPP_NONE };", ''],
    ['a call with no precursor is kept', 'if (cluster === null || precursors.length === 0) return null;', 'if (cluster === null) return null;'],
    ['a call with no cluster is kept', 'if (cluster === null || precursors.length === 0) return null;', 'if (precursors.length === 0) return null;'],
    ['a precursor with no locus tag is kept', "if (entry === null || locusTag === null) return null;\n  const reasons = asObject(entry.not_recorded);\n  const length", "if (entry === null) return null;\n  const reasons = asObject(entry.not_recorded);\n  const length"],
    ['a null value gets a default', 'return value === null\n    ? { label, value: notRecorded(reasons, key), recorded: false, sequence: false }', "return value === null\n    ? { label, value: 'none', recorded: false, sequence: false }"],
    ['the reason is dropped', 'return why ? `${FUNBGCEX_NOT_RECORDED}: ${why}` : FUNBGCEX_NOT_RECORDED;', 'return FUNBGCEX_NOT_RECORDED;'],
    ['the reason is reworded', 'return why ? `${FUNBGCEX_NOT_RECORDED}: ${why}` : FUNBGCEX_NOT_RECORDED;', 'return why ? `${FUNBGCEX_NOT_RECORDED}: ${why.toLowerCase()}` : FUNBGCEX_NOT_RECORDED;'],
    ['the identity is rounded to a whole number', '`${identity.toFixed(1)} %`', '`${Math.round(identity)} %`'],
    ['the identity loses the decimal FunBGCeX wrote', '`${identity.toFixed(1)} %`', '`${identity} %`'],
    ['the length has no unit', '`${length} aa`', 'String(length)'],
    ['the repeat is not a sequence', "'repeated_sequence', true),", "'repeated_sequence'),"],
    ['the repeat is trimmed of its KexB site', "field(FUNBGCEX_LABELS.repeat, nonEmptyString(entry.repeated_sequence),", "field(FUNBGCEX_LABELS.repeat, nonEmptyString(entry.repeated_sequence)?.replace(/(KR|KK|RK|RR)$/, '') ?? null,"],
    ['the count is computed from the sequence', "count !== null ? String(count) : null", "count !== null ? String(count) : String((nonEmptyString(entry.repeated_sequence) ?? '').length)"],
    ['the profiles are reordered', "profiles.length > 0 ? profiles.join(', ') : null", "profiles.length > 0 ? [...profiles].sort().join(', ') : null"],
    ['a missing homologue gets no reason', "if (homologue === null || name === null) return [field(FUNBGCEX_LABELS.homologue, null, reasons, 'homologue')];", 'if (homologue === null || name === null) return [];'],
    ['the homologue id is invented', "nonEmptyString(homologue.accession), reasons, 'homologue.accession'", "nonEmptyString(homologue.accession) ?? 'FBGC00000', reasons, 'homologue.accession'"],
    ['no UstY homologue reads as none found when the record says why', "nonEmptyString(reasons?.usty_homologues) ? notRecorded(reasons, 'usty_homologues') : FUNBGCEX_USTY_NONE", 'FUNBGCEX_USTY_NONE'],
    ['the provenance drops the method', '`FunBGCeX cluster ${cluster}${where}: ${method ?? \'no method recorded\'}`', '`FunBGCeX cluster ${cluster}${where}`'],
    ['the provenance invents a method', "${method ?? 'no method recorded'}", "${method ?? 'upstream:funbgcex@1.0.1'}"],
    ['strings are not trimmed', "typeof value === 'string' && value.trim() !== '' ? value.trim() : null", "typeof value === 'string' && value.trim() !== '' ? value : null"],
    ['the scope sentence stops saying FunSuite computes nothing', 'FunBGCeX names no core peptide, family or cleavage position, and FunSuite computes none from them.', 'FunBGCeX names no core peptide.'],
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
