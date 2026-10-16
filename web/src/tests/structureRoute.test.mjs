import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as route from '../utils/structureRoute.ts';

// T231: `utils/structureRoute.ts` is the one place the pages learn the route of a Step 2 record, its plain words, whether it holds a
// structure, whether Step 2 ran no engine for it, and why. This file checks it three ways:
//   1. against its sources of truth: the words, the short reasons and the reason codes are mirrors of `structure_routing.py`, the
//      meanings and the words of the design table are `docs/step_02_structure_routing.md`, so none of them can drift unseen;
//   2. against real records: the reason that decided the route of eight Step 2 records of the author's host (the demo NC_007199.1
//      and GCF_000585535.1) is the one Python's `deciding_reason` gives, entry for entry (a live run over all 116 BGCs agreed 116 of
//      116; the fixture keeps the cases that tell the rules apart: a flag listed first, a mixed locus, a gate-6 flag, a core-level
//      reason);
//   3. against mutants: every rule is changed in a copy of the module, and the battery must notice.

const here = path.dirname(fileURLToPath(import.meta.url));
const webDir = path.resolve(here, '..', '..');
const repoRoot = path.resolve(webDir, '..');
const read = (...parts) => fs.readFileSync(path.join(repoRoot, ...parts), 'utf-8');
const pythonRouting = read('src', 'funsuite_bgc_np', 'structure_routing.py');
const designDoc = read('docs', 'step_02_structure_routing.md');
const FIXTURE = JSON.parse(fs.readFileSync(path.join(here, 'structureRoute.records.json'), 'utf-8'));

const ROUTES = ['A_ASSEMBLE', 'A_PARTIAL', 'B_HOMOLOGY', 'B_CLASS', 'REVIEW', 'SKIP'];

/** The body of a Python top-level `NAME[: type] = { ... }` or `( ... )` / `frozenset({ ... })`. */
function pythonBlock(name) {
  const start = pythonRouting.search(new RegExp(`^${name}\\b[^\\n]*=`, 'm'));
  assert.ok(start >= 0, `structure_routing.py has no ${name}`);
  const open = pythonRouting.indexOf('{', start);
  let depth = 0;
  for (let i = open; i < pythonRouting.length; i++) {
    if (pythonRouting[i] === '{') depth++;
    if (pythonRouting[i] === '}' && --depth === 0) return pythonRouting.slice(open + 1, i);
  }
  throw new Error(`${name} is not closed`);
}

/** `NAME = "value"` assignments of structure_routing.py (the reason codes and the routes, whose names are their values). */
function pythonStrings() {
  const strings = new Map(ROUTES.map((r) => [r, r]));
  for (const m of pythonRouting.matchAll(/^([A-Z][A-Z_0-9]*) = "([^"\n]*)"/gm)) strings.set(m[1], m[2]);
  return strings;
}

/** A markdown table row's cells, `**` and backticks removed. */
const cells = (line) => line.split('|').slice(1, -1).map((c) => c.trim().replaceAll('**', ''));

function designTable(heading) {
  const at = designDoc.indexOf(heading);
  assert.ok(at >= 0, `the design has no "${heading}"`);
  const lines = designDoc.slice(at).split('\n').slice(1);
  const first = lines.findIndex((l) => l.startsWith('|'));
  assert.ok(first >= 0, `"${heading}" has no table`);
  const rows = [];
  for (const line of lines.slice(first)) {
    if (!line.startsWith('|')) break;
    rows.push(line);
  }
  return rows.slice(2).map(cells); // the header and its rule are not rows
}

describe('The route words are the producer\'s and the design\'s (T231)', () => {
  it('mirrors ROUTE_WORDS and NO_STRUCTURE_WHY of structure_routing.py, entry for entry', () => {
    for (const [name, mirror] of [['ROUTE_WORDS', route.ROUTE_WORDS], ['NO_STRUCTURE_WHY', route.NO_STRUCTURE_WHY]]) {
      const entries = [...pythonBlock(name).matchAll(/^\s*([A-Z_]+):\s*"([^"]*)",/gm)].map((m) => [m[1], m[2]]);
      assert.deepStrictEqual(entries.map(([k]) => k), ROUTES, `${name} lists the six routes in the design's order`);
      assert.deepStrictEqual(Object.fromEntries(entries), { ...mirror }, `${name} of the page equals the producer's`);
    }
    assert.deepStrictEqual([...route.STRUCTURE_ROUTES], ROUTES);
    assert.match(read('src', 'funsuite_bgc_np', 'routing_mapping.py'), /ROUTES = \("A_ASSEMBLE", "A_PARTIAL", "B_HOMOLOGY", "B_CLASS", "REVIEW", "SKIP"\)/);
  });

  it('mirrors the reason codes that only record a fact, and the codes the rule reads', () => {
    const strings = pythonStrings();
    const names = [...pythonBlock('INFORMATIONAL_CODES').matchAll(/^\s*([A-Z_]+),/gm)].map((m) => m[1]);
    assert.ok(names.length >= 7, 'the producer lists its informational codes');
    const codes = names.map((n) => strings.get(n));
    assert.ok(codes.every(Boolean), 'every informational code resolves to a string');
    assert.deepStrictEqual([...route.INFORMATIONAL_CODES].sort(), [...codes].sort());
    // the three codes `explaining_reasons` and `explains_route` name besides
    assert.strictEqual(strings.get('CLASS_ROUTE'), 'class_route');
    assert.strictEqual(strings.get('EXCLUDED_FROM_ROLL_UP'), 'excluded_from_roll_up');
    assert.strictEqual(strings.get('CLASS_VOTE_CONFLICT'), 'class_vote_conflict');
    const source = fs.readFileSync(path.join(here, '..', 'utils', 'structureRoute.ts'), 'utf-8');
    for (const literal of ["'class_route'", "'excluded_from_roll_up'", "'class_vote_conflict'"]) assert.ok(source.includes(literal), literal);
  });

  it('keeps the two old words of the derived alias as the producer spells them', () => {
    assert.match(pythonRouting, /TIER_A, TIER_BYPASSED = "Tier A", "Bypassed"/);
    assert.strictEqual(route.routeLabel({ tractability_tier: 'Tier A' }), 'Tier A');
    assert.strictEqual(route.routeLabel({ tractability_tier: 'Bypassed' }), 'Bypassed');
  });

  it('says what each route means in the words of the design table 3.1, and the words of table 3.3', () => {
    const meanings = designTable('### 3.1 The six routes');
    assert.deepStrictEqual(meanings.map((c) => c[0].replaceAll('`', '')), ROUTES);
    for (const [code, word, meaning] of meanings.map((c) => [c[0].replaceAll('`', ''), c[1], c[2]])) {
      assert.strictEqual(route.ROUTE_WORDS[code], word, `${code}: the word of table 3.1`);
      assert.strictEqual(route.ROUTE_MEANINGS[code], meaning.replaceAll('`', ''), `${code}: the meaning of table 3.1`);
    }
    const shown = designTable('### 3.3 What the person sees');
    assert.deepStrictEqual(shown.map((c) => c[1]), ROUTES.map((r) => route.ROUTE_WORDS[r]), 'table 3.3 words');
  });

  it('prints no code value and says "Tier" for no route', () => {
    for (const text of [...Object.values(route.ROUTE_WORDS), ...Object.values(route.ROUTE_MEANINGS), ...Object.values(route.GROUP_WORDS)]) {
      assert.doesNotMatch(text, /\b(?:A_ASSEMBLE|A_PARTIAL|B_HOMOLOGY|B_CLASS)\b/, text);
    }
    for (const text of Object.values(route.ROUTE_WORDS)) assert.doesNotMatch(text, /Tier/, text);
    assert.strictEqual(new Set(Object.values(route.ROUTE_WORDS)).size, 6, 'six distinct words');
  });
});

const REC = (extra) => ({ bgc_id: 'B', consensus_class: 'NRPS', status: 'x', a_domains: [], predicted_monomer_sequence: [], ...extra });
const reason = (code, message, extra = {}) => ({ code, gate: null, core: null, message, ...extra });
const core = (structure_route, route_reasons) => ({ locus_tag: 'g', canonical_class: 'X', structure_route, route_reasons });

/** What the helper must say, from a hand-written table and the real records; [] when it does. */
function battery(mod) {
  const fail = [];
  const eq = (name, got, want) => {
    if (JSON.stringify(got) !== JSON.stringify(want)) fail.push(`${name}: got ${JSON.stringify(got)}, want ${JSON.stringify(want)}`);
  };

  // the route of a record, and nothing inferred from anything else
  for (const r of ROUTES) eq(`recordedRoute ${r}`, mod.recordedRoute(REC({ structure_route: r })), r);
  for (const odd of [undefined, null, '', 'A_FOO', 'a_assemble', 3, {}, ['A_PARTIAL']]) eq(`recordedRoute ${JSON.stringify(odd)}`, mod.recordedRoute(REC({ structure_route: odd, tractability_tier: 'Tier A' })), null);
  eq('recordedRoute null', mod.recordedRoute(null), null);
  eq('recordedRoute undefined', mod.recordedRoute(undefined), null);

  // the label: the word, or the old word, or "not recorded"
  for (const r of ROUTES) eq(`routeLabel ${r}`, mod.routeLabel(REC({ structure_route: r, tractability_tier: 'Whatever' })), mod.ROUTE_WORDS[r]);
  eq('routeLabel old A', mod.routeLabel(REC({ tractability_tier: 'Tier A' })), 'Tier A');
  eq('routeLabel old B', mod.routeLabel(REC({ tractability_tier: 'Bypassed' })), 'Bypassed');
  eq('routeLabel odd tier', mod.routeLabel(REC({ tractability_tier: 'tier a' })), 'Route not recorded');
  eq('routeLabel none', mod.routeLabel(null), null);

  // a structure: Assembled with a SMILES; an older report reads its alias; a blank SMILES is none; Partial holds none
  const smiles = 'CC(=O)N';
  for (const r of ROUTES) {
    eq(`hasStructure ${r}`, mod.hasStructure(REC({ structure_route: r, tractability_tier: 'Tier A', predicted_structure_smiles: smiles })), r === 'A_ASSEMBLE');
    eq(`hasStructure ${r} no smiles`, mod.hasStructure(REC({ structure_route: r })), false);
  }
  eq('hasStructure old Tier A', mod.hasStructure(REC({ tractability_tier: 'Tier A', predicted_structure_smiles: smiles })), true);
  eq('hasStructure old Bypassed', mod.hasStructure(REC({ tractability_tier: 'Bypassed', predicted_structure_smiles: smiles })), false);
  eq('hasStructure blank', mod.hasStructure(REC({ structure_route: 'A_ASSEMBLE', predicted_structure_smiles: '  ' })), false);
  eq('hasStructure null smiles', mod.hasStructure(REC({ structure_route: 'A_ASSEMBLE', predicted_structure_smiles: null })), false);
  eq('hasStructure none', mod.hasStructure(null), false);
  // a stale alias cannot make a Class only record an assembled one
  eq('hasStructure alias disagrees', mod.hasStructure(REC({ structure_route: 'B_CLASS', tractability_tier: 'Tier A', predicted_structure_smiles: smiles })), false);

  // bypassed: no engine ran: the route decides, the alias only without a route, no record is not bypassed
  for (const r of ROUTES) eq(`isBypassedRecord ${r}`, mod.isBypassedRecord(REC({ structure_route: r, tractability_tier: 'Tier A' })), !['A_ASSEMBLE', 'A_PARTIAL'].includes(r));
  eq('isBypassedRecord old Bypassed', mod.isBypassedRecord(REC({ tractability_tier: 'Bypassed' })), true);
  eq('isBypassedRecord old Tier A', mod.isBypassedRecord(REC({ tractability_tier: 'Tier A' })), false);
  for (const odd of ['bypassed', '', 'Eligible - Processed']) eq(`isBypassedRecord odd ${odd}`, mod.isBypassedRecord(REC({ tractability_tier: odd })), false);
  eq('isBypassedRecord none', mod.isBypassedRecord(undefined), false);

  // the reason that decided the route, against Python's `deciding_reason` on the real records
  for (const [key, { record, deciding }] of Object.entries(FIXTURE)) eq(`decidingReason ${key}`, mod.decidingReason(record), deciding);
  eq('decidingReason without a route', mod.decidingReason(REC({ route_reasons: [reason('class_route', 'x: A_PARTIAL')] })), null);
  eq('decidingReason without a reason', mod.decidingReason(REC({ structure_route: 'SKIP', route_reasons: [] })), null);
  eq('decidingReason junk list', mod.decidingReason(REC({ structure_route: 'SKIP', route_reasons: [null, 3, { code: 1 }] })), null);
  // the first reason that explains the route, not the first listed
  const flag = reason('integrity_not_assessed', 'flag');
  const decided = reason('class_route', 'antiSMASH NRPS -> NRPS_MODULAR: A_ASSEMBLE');
  eq('flag listed first', mod.decidingReason(REC({ structure_route: 'A_ASSEMBLE', route_reasons: [flag, decided] })), decided);
  // a class_route line that names another route is that core's, not the locus's
  const other = reason('class_route', 'FunBGCeX NRPS-like -> NRPS_LIKE: A_PARTIAL');
  eq('class_route of another route', mod.decidingReason(REC({ structure_route: 'B_CLASS', route_reasons: [other, reason('class_route', 'terpene -> TERPENE_SYNTHASE: B_CLASS')] })).message, 'terpene -> TERPENE_SYNTHASE: B_CLASS');
  // nothing explains the route: the first listed reason
  eq('nothing explains', mod.decidingReason(REC({ structure_route: 'REVIEW', route_reasons: [flag] })), flag);
  // gate 6: a conflict no core lists is a flag; a conflict a core lists explains the assembly line's REVIEW
  const conflict = reason('class_vote_conflict', 'the tools\' classes disagree');
  const bacterial = reason('bacterial_type_profile', 'a bacterial-type profile');
  eq('locus-level conflict is a flag', mod.decidingReason(REC({ structure_route: 'REVIEW', route_reasons: [conflict, bacterial] })), bacterial);
  eq('core-level conflict explains', mod.decidingReason(REC({ structure_route: 'REVIEW', route_reasons: [flag, conflict], cores: [core('REVIEW', [conflict])] })), conflict);
  // a core's reasons count only when its route is the locus route and it was not left out of the roll-up
  const coreReason = reason('module_count_below_min', 'one A-T module', { core: 'g1' });
  eq('core of the locus route', mod.decidingReason(REC({ structure_route: 'REVIEW', route_reasons: [flag, coreReason], cores: [core('REVIEW', [coreReason])] })), coreReason);
  const terpene = reason('class_route', 'terpene -> TERPENE_SYNTHASE: B_CLASS');
  eq('core of another route', mod.decidingReason(REC({ structure_route: 'B_CLASS', route_reasons: [flag, coreReason, terpene], cores: [core('REVIEW', [coreReason]), core('B_CLASS', [terpene])] })), terpene);
  const left = reason('class_route', 'tailoring -> PT_TAILORING: B_CLASS');
  const excluded = reason('excluded_from_roll_up', 'left out');
  eq('excluded core', mod.decidingReason(REC({ structure_route: 'B_CLASS', route_reasons: [left, excluded, terpene], cores: [core('B_CLASS', [left, excluded]), core('B_CLASS', [terpene])] })), terpene);
  eq('cores null', mod.decidingReason(REC({ structure_route: 'B_CLASS', route_reasons: [flag, terpene], cores: null })), terpene);

  // what the Step 2 tab says under the badge
  const bypassed = REC({ structure_route: 'B_CLASS', mixed_locus: false, route_reasons: [decided, flag] });
  eq('explanation bypassed', mod.routeExplanation(bypassed), { reason: null, mixed: false, notRecordedNote: null, noStructureWhy: mod.NO_STRUCTURE_WHY.B_CLASS });
  const partial = REC({ structure_route: 'A_PARTIAL', route_reasons: [flag, other] });
  eq('explanation needs review: the reason is printed, no table is named', mod.routeExplanation(REC({ structure_route: 'REVIEW', route_reasons: [reason('lone_tailoring_prenyltransferase', 'FunBGCeX PT (UbiA) -> PT_TAILORING: REVIEW')] })), { reason: null, mixed: false, notRecordedNote: null, noStructureWhy: null });
  eq('noStructureReason', ROUTES.map((r) => mod.noStructureReason(r)), [mod.NO_STRUCTURE_WHY.A_ASSEMBLE, mod.NO_STRUCTURE_WHY.A_PARTIAL, mod.NO_STRUCTURE_WHY.B_HOMOLOGY, mod.NO_STRUCTURE_WHY.B_CLASS, null, mod.NO_STRUCTURE_WHY.SKIP]);
  eq('explanation partial', mod.routeExplanation(partial), { reason: other.message, mixed: false, notRecordedNote: null, noStructureWhy: mod.NO_STRUCTURE_WHY.A_PARTIAL });
  const assembled = REC({ structure_route: 'A_ASSEMBLE', mixed_locus: true, route_reasons: [flag, decided], predicted_structure_smiles: smiles });
  eq('explanation assembled', mod.routeExplanation(assembled), { reason: decided.message, mixed: true, notRecordedNote: null, noStructureWhy: null });
  eq('explanation old report', mod.routeExplanation(REC({ tractability_tier: 'Tier A' })), { reason: null, mixed: false, notRecordedNote: mod.ROUTE_NOT_RECORDED_NOTE, noStructureWhy: null });
  eq('explanation none', mod.routeExplanation(null), null);
  eq('mixed is true only when recorded true', mod.routeExplanation(REC({ structure_route: 'A_PARTIAL', mixed_locus: 'yes' })).mixed, false);

  // groups: the six in the design's order when any record is routed, the old words only when none is, no record counted apart
  const bgc = (p) => ({ structure_prediction: p });
  const routed = ROUTES.map((r) => bgc(REC({ structure_route: r })));
  let g = mod.routeGroups([...routed, bgc(REC({ structure_route: 'SKIP' })), bgc(REC({ tractability_tier: 'Tier A' })), bgc(REC({ tractability_tier: 'Bypassed' })), bgc(REC({ tractability_tier: '?' })), bgc(null), { structure_prediction: undefined }]);
  eq('groups ids', g.groups.map((x) => x.id), [...ROUTES, 'LEGACY_TIER_A', 'LEGACY_BYPASSED', 'NOT_RECORDED', 'NO_STEP2_RECORD']);
  eq('groups counts', g.groups.map((x) => x.count), [1, 1, 1, 1, 1, 2, 1, 1, 1, 2]);
  eq('groups sum is the total', g.groups.reduce((n, x) => n + x.count, 0), g.total);
  eq('groups unrouted', [g.unrouted, g.noRecord, g.anyRouted, g.total], [3, 2, true, 12]);
  eq('groups words', g.groups.slice(0, 6).map((x) => x.word), ROUTES.map((r) => mod.ROUTE_WORDS[r]));
  g = mod.routeGroups([bgc(REC({ tractability_tier: 'Tier A' })), bgc(REC({ tractability_tier: 'Bypassed' })), bgc(REC({ tractability_tier: 'Bypassed' }))]);
  eq('older report: only its old words', g.groups.map((x) => [x.id, x.count]), [['LEGACY_TIER_A', 1], ['LEGACY_BYPASSED', 2]]);
  eq('older report flags', [g.anyRouted, g.unrouted], [false, 3]);
  g = mod.routeGroups([bgc(null), bgc(undefined)]);
  eq('no Step 2 record at all', g.groups.map((x) => [x.id, x.count]), [['NO_STEP2_RECORD', 2]]);
  eq('empty dataset', mod.routeGroups([]).groups, []);
  g = mod.routeGroups(routed.slice(0, 1));
  eq('zeros are listed', g.groups.map((x) => x.count), [1, 0, 0, 0, 0, 0]);

  // the funnel's filter
  eq('filter id', mod.routeFilterId('A_PARTIAL'), 'route:A_PARTIAL');
  eq('filter group', mod.routeFilterGroup('route:LEGACY_TIER_A'), 'LEGACY_TIER_A');
  for (const odd of [null, '', 'smiles', 'tier_a', 'route:', 'route:A_FOO', 'route:toString', 'route:__proto__']) eq(`filter group ${odd}`, mod.routeFilterGroup(odd), null);
  eq('matches', mod.matchesRouteFilter(bgc(REC({ structure_route: 'REVIEW' })), 'route:REVIEW'), true);
  eq('does not match another', mod.matchesRouteFilter(bgc(REC({ structure_route: 'REVIEW' })), 'route:SKIP'), false);
  eq('no filter matches nothing', mod.matchesRouteFilter(bgc(REC({ structure_route: 'REVIEW' })), 'all'), false);
  eq('no record matches its group', mod.matchesRouteFilter(bgc(null), 'route:NO_STEP2_RECORD'), true);
  eq('an older Tier A matches its old group', mod.matchesRouteFilter(bgc(REC({ tractability_tier: 'Tier A' })), 'route:LEGACY_TIER_A'), true);
  eq('empty note, none', mod.routeFilterEmptyNote('route:SKIP', 0), 'No cluster of this dataset is Skipped.');
  eq('empty note, one', mod.routeFilterEmptyNote('route:A_PARTIAL', 1), '1 cluster is Partial and holds no structure (building blocks only, no SMILES).');
  eq('empty note, many', mod.routeFilterEmptyNote('route:B_CLASS', 4), '4 clusters are Class only and hold no structure (class recorded, no structure).');
  eq('empty note, needs review names no table', mod.routeFilterEmptyNote('route:REVIEW', 10), '10 clusters are Needs review and hold no structure.');
  eq('empty note, an old word has none', mod.routeFilterEmptyNote('route:LEGACY_TIER_A', 3), null);
  eq('empty note, no route filter', mod.routeFilterEmptyNote('druglike', 3), null);

  // the notes of an older report
  eq('note one', mod.routesNotRecordedNote(1).startsWith('1 cluster has no structure route recorded: '), true);
  eq('note many', mod.routesNotRecordedNote(2).startsWith('2 clusters have no structure route recorded: '), true);
  return fail;
}

describe('The route helper answers every question the pages ask, from the record alone (T231)', () => {
  it('passes its battery on the real module', () => {
    assert.deepStrictEqual(battery(route), []);
  });

  it('reads the reason that decided the route of real records the way Python does', () => {
    const entries = Object.entries(FIXTURE);
    assert.ok(entries.length >= 8);
    for (const [key, { record, deciding }] of entries) {
      assert.deepStrictEqual(route.decidingReason(record), deciding, key);
    }
    // the fixture holds the cases that make "the first listed" wrong: a flag first (demo BGC_008 and BGC_007), a gate-6 flag first
    const firstListed = entries.filter(([, { record, deciding }]) => record.route_reasons[0].code !== deciding.code).map(([key]) => key);
    for (const key of ['NC_007199.1/BGC_007', 'NC_007199.1/BGC_008', 'GCF_000585535.1/BGC_017']) {
      assert.ok(firstListed.includes(key), `the fixture keeps ${key}, where the first listed reason is a flag (${firstListed})`);
    }
  });

  it('puts the record of the demo in the groups the approved figures give (BGC_008 Assembled, 003 Partial, 007 Class only, 005 Needs review)', () => {
    const word = (key) => route.routeLabel(FIXTURE[key].record);
    assert.strictEqual(word('NC_007199.1/BGC_008'), 'Assembled');
    assert.strictEqual(word('NC_007199.1/BGC_007'), 'Class only');
    assert.strictEqual(word('NC_007199.1/BGC_005'), 'Needs review');
    assert.strictEqual(word('GCF_000585535.1/BGC_025'), 'Partial');
    assert.strictEqual(word('GCF_000585535.1/BGC_019'), 'Homology analog');
    assert.strictEqual(word('GCF_000585535.1/BGC_007'), 'Skipped');
  });
});

describe('The battery can fail: mutated copies of utils/structureRoute.ts disagree with it (T231)', () => {
  const source = fs.readFileSync(path.join(here, '..', 'utils', 'structureRoute.ts'), 'utf-8');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-structureroute-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/structureRoute.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const MUTANTS = [
    ['an unknown route string is a route', "(STRUCTURE_ROUTES as readonly string[]).includes(route)", 'true'],
    ['a route is read from the alias', "return prediction ? asRoute(prediction.structure_route) : null;", "return prediction ? asRoute(prediction.structure_route) ?? (prediction.tractability_tier === 'Tier A' ? 'A_PARTIAL' : null) : null;"],
    ['an odd tier is worded Tier A', "return 'Route not recorded';", "return 'Tier A';"],
    ['a blank SMILES is a structure', "if (!prediction || nonEmptyString(prediction.predicted_structure_smiles) === null) return false;", 'if (!prediction) return false;'],
    ['Partial holds a structure', "route !== null ? route === 'A_ASSEMBLE' : prediction.tractability_tier === LEGACY_TIER_A", "route !== null ? route === 'A_ASSEMBLE' || route === 'A_PARTIAL' : prediction.tractability_tier === LEGACY_TIER_A"],
    ['an older Tier A holds no structure', "prediction.tractability_tier === LEGACY_TIER_A;\n}\n\n/**\n * Did Step 2 run no", "false;\n}\n\n/**\n * Did Step 2 run no"],
    ['the alias beats the route', "return route !== null ? route !== 'A_ASSEMBLE' && route !== 'A_PARTIAL' : prediction.tractability_tier === LEGACY_BYPASSED;", "return prediction.tractability_tier === LEGACY_BYPASSED;"],
    ['Partial is bypassed', "route !== 'A_ASSEMBLE' && route !== 'A_PARTIAL'", "route !== 'A_ASSEMBLE'"],
    ['a record with no record is bypassed', "export function isBypassedRecord(prediction?: TierAStructurePrediction | null): boolean {\n  if (!prediction) return false;", "export function isBypassedRecord(prediction?: TierAStructurePrediction | null): boolean {\n  if (!prediction) return true;"],
    ['a flag explains a route', "return !INFORMATIONAL_CODES.has(reason.code) && (", "return (true) && ("],
    ['integrity_not_assessed is not a flag', "  'integrity_not_assessed',\n", ''],
    ['tool_disagreement is not a flag', "  'tool_disagreement',\n", ''],
    ['any class_route line explains any route', "(reason.code !== 'class_route' || reason.message.endsWith(`: ${route}`))", "(true)"],
    ['a locus-level conflict explains the route', "r.code !== 'class_vote_conflict' && explainsRoute(r, route)", "explainsRoute(r, route)"],
    ['a core listed twice is not told apart', "!onCores.has(reasonKey(r)) && ", ''],
    ['every core counts', "if (core.route === route && !excluded)", 'if (!excluded)'],
    ['an excluded core counts', "if (core.route === route && !excluded)", 'if (core.route === route)'],
    ['the first listed reason is the deciding one', "return explaining.length > 0 ? explaining[0] : reasons[0];", "return reasons[0];"],
    ['nothing explains: no reason', "return explaining.length > 0 ? explaining[0] : reasons[0];", "return explaining.length > 0 ? explaining[0] : null;"],
    ['a route is guessed for an older report', "if (!prediction || route === null) return null;\n  const reasons", "if (!prediction) return null;\n  const reasons"],
    ['the reason of a bypassed record is said twice', "reason: isBypassedRecord(prediction) ? null : ", "reason: "],
    ['a mixed locus is any value', "mixed: prediction.mixed_locus === true,", "mixed: !!prediction.mixed_locus,"],
    ['an assembled record says why it has no structure', "noStructureWhy: hasStructure(prediction) ? null : noStructureReason(route),", "noStructureWhy: noStructureReason(route),"],
    ['an older report gets no note', "if (route === null) return { reason: null, mixed: false, notRecordedNote: ROUTE_NOT_RECORDED_NOTE, noStructureWhy: null };", "if (route === null) return { reason: null, mixed: false, notRecordedNote: null, noStructureWhy: null };"],
    ['the six words are listed for an older report', "...(anyRouted ? STRUCTURE_ROUTES : []),", "...STRUCTURE_ROUTES,"],
    ['zeros are left out', "...(anyRouted ? STRUCTURE_ROUTES : []),", "...STRUCTURE_ROUTES.filter((route) => (tally.get(route) ?? 0) > 0),"],
    ['a record with no Step 2 record is routed', "if (!prediction) return 'NO_STEP2_RECORD';", "if (!prediction) return 'SKIP';"],
    ['an older Tier A is Bypassed', "if (prediction.tractability_tier === LEGACY_TIER_A) return 'LEGACY_TIER_A';", "if (prediction.tractability_tier === LEGACY_TIER_A) return 'LEGACY_BYPASSED';"],
    ['an unrouted record is counted routed', "const unrouted = LEGACY_GROUPS.reduce((sum, id) => sum + (tally.get(id) ?? 0), 0);", 'const unrouted = 0;'],
    ['a prototype key is a filter', "Object.prototype.hasOwnProperty.call(GROUP_WORDS, id)", '(id in GROUP_WORDS)'],
    ['a filter matches anything', "return group !== null && routeGroupOf(bgc) === group;", "return group === null || routeGroupOf(bgc) === group;"],
    ['an old word has an empty note', "const route = asRoute(routeFilterGroup(stage));\n  if (route === null) return null;", "const route = asRoute(routeFilterGroup(stage)) ?? 'SKIP';"],
    ['a singular cluster is plural', "count === 1 ? '1 cluster is' : `${count} clusters are`", "`${count} clusters are`"],
    ['Needs review points to a table', "return route === 'REVIEW' ? null : NO_STRUCTURE_WHY[route];", "return NO_STRUCTURE_WHY[route];"],
    ['the note says the wrong route', "`${subject} ${ROUTE_WORDS[route]} and", "`${subject} ${ROUTE_WORDS.SKIP} and"],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`fails when ${name}`, async () => {
      const mutant = await load(from, to);
      assert.ok(battery(mutant).length > 0, `the battery did not notice: ${name}`);
    });
  }
});
