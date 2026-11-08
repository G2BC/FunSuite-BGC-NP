import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as route from '../utils/structureRoute.ts';

// T231: `utils/structureRoute.ts` is the one place the pages learn the route of a Chemical Structure record, its plain words, whether it holds a
// structure, whether the Chemical Structure step ran no engine for it, and why. This file checks it three ways:
//   1. against its sources of truth: the words, the short reasons and the reason codes are mirrors of `structure_routing.py`, the
//      meanings and the words of the design table are `docs/chemical_structure_routing.md`, so none of them can drift unseen;
//   2. against real records: the reason that decided the route of eight Chemical Structure records of the author's host (the demo NC_007199.1
//      and GCF_000585535.1) is the one Python's `deciding_reason` gives, entry for entry (a live run over all 116 BGCs agreed 116 of
//      116; the fixture keeps the cases that tell the rules apart: a flag listed first, a mixed locus, a gate-6 flag, a core-level
//      reason);
//   3. against mutants: every rule is changed in a copy of the module, and the battery must notice.

const here = path.dirname(fileURLToPath(import.meta.url));
const webDir = path.resolve(here, '..', '..');
const repoRoot = path.resolve(webDir, '..');
const read = (...parts) => fs.readFileSync(path.join(repoRoot, ...parts), 'utf-8');
const pythonRouting = read('src', 'funsuite_bgc_np', 'structure_routing.py');
const designDoc = read('docs', 'chemical_structure_routing.md');
const FIXTURE = JSON.parse(fs.readFileSync(path.join(here, 'structureRoute.records.json'), 'utf-8'));
// T236: eleven real Chemical Structure records (the demo NC_007199.1, Rickiella_edulis and GCF_000585535.1 of the author's host), trimmed to the
// fields the Chemical Structure tab reads: the cores with their routes and reasons, the A domains with their predictors' calls, the analog
// hit and antiSMASH's hint. `NC_007199.1/BGC_007` is a mixed locus, `Rickiella_edulis/BGC_007` a fused PKS-NRPS, `/BGC_027` holds a
// siderophore component with no route, `GCF_000585535.1/BGC_052` two tools that count different modules.
const EVIDENCE = JSON.parse(fs.readFileSync(path.join(here, 'structureRoute.evidence.json'), 'utf-8'));

const ROUTES = ['A_ASSEMBLE', 'A_PARTIAL', 'B_HOMOLOGY', 'B_CLASS', 'REVIEW', 'SKIP'];
// T245: the real drawing the Chemical Structure step wrote for the demo's BGC_009 (`chemical_structure/hints/BGC_009_NC_007199.1_hint_1.svg`, PIKAChU 1.1.6
// `svg_from_smiles('C([*])C(-O)')`), as the server embeds it in `hint_smiles[].svg_content`.
const REAL_HINT_SVG = "<svg width=\"68\" height=\"98\" viewBox=\"8 1 76 99\" xmlns=\"http://www.w3.org/2000/svg\"><g id=\"unlabeled\">\n<g id=\"atom_C_0\">\n<line x1=\"38.0\" y1=\"56.0\" x2=\"42.0\" y2=\"62.5\" stroke-width=\"1\" stroke=\"black\"/>\n<line x1=\"38.0\" y1=\"56.0\" x2=\"41.5\" y2=\"49.5\" stroke-width=\"1\" stroke=\"black\"/>\n</g>\n<g id=\"atom_*_1\">\n<line x1=\"44.0\" y1=\"65.75\" x2=\"42.0\" y2=\"62.5\" stroke-width=\"1\" stroke=\"black\"/>\n<g id=\"atom_*_1_text\">\n<text x=\"46\" y=\"69\" text-anchor=\"middle\" font-family=\"verdana\" fill=\"black\" font-size=\"8\"><tspan y=\"69\" dy=\"0.35em\">*</tspan></text>\n</g>\n</g>\n<g id=\"atom_C_2\">\n<line x1=\"45.0\" y1=\"43.0\" x2=\"41.5\" y2=\"49.5\" stroke-width=\"1\" stroke=\"black\"/>\n<line x1=\"45.0\" y1=\"43.0\" x2=\"41.5\" y2=\"37.0\" stroke-width=\"1\" stroke=\"black\"/>\n</g>\n<g id=\"atom_O_3\">\n<line x1=\"39.75\" y1=\"34.0\" x2=\"41.5\" y2=\"37.0\" stroke-width=\"1\" stroke=\"black\"/>\n<g id=\"atom_O_3_text\">\n<text x=\"38\" y=\"31\" text-anchor=\"middle\" font-family=\"verdana\" fill=\"black\" font-size=\"8\"><tspan y=\"31\" dy=\"0.35em\">O</tspan></text>\n<text x=\"32.0\" y=\"31.0\" text-anchor=\"middle\" font-family=\"verdana\" fill=\"black\" font-size=\"8\"><tspan y=\"31.0\" dy=\"0.35em\">H</tspan></text>\n</g>\n</g>\n</g>\n</svg>";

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

  // T244: the route of a record no structure engine ran for, in its word; none for an engine route, an older report or no record
  for (const r of ROUTES) {
    eq(`noEngineRoute ${r}`, mod.noEngineRoute(REC({ structure_route: r, tractability_tier: 'Tier A' })), ['A_ASSEMBLE', 'A_PARTIAL'].includes(r) ? null : { word: mod.ROUTE_WORDS[r], keepsModuleCalls: r === 'B_HOMOLOGY' });
  }
  eq('noEngineRoute words', ['B_HOMOLOGY', 'B_CLASS', 'REVIEW', 'SKIP'].map((r) => mod.noEngineRoute(REC({ structure_route: r }))), [
    { word: 'Homology analog', keepsModuleCalls: true },
    { word: 'Class only', keepsModuleCalls: false },
    { word: 'Needs review', keepsModuleCalls: false },
    { word: 'Skipped', keepsModuleCalls: false },
  ]);
  eq('noEngineRoute old Bypassed', mod.noEngineRoute(REC({ tractability_tier: 'Bypassed' })), null);
  eq('noEngineRoute unknown route', mod.noEngineRoute(REC({ structure_route: 'A_FOO', tractability_tier: 'Bypassed' })), null);
  eq('noEngineRoute stale alias', mod.noEngineRoute(REC({ structure_route: 'A_PARTIAL', tractability_tier: 'Bypassed' })), null);
  eq('noEngineRoute none', [mod.noEngineRoute(null), mod.noEngineRoute(undefined)], [null, null]);

  // T244: a RiPP record is told by what the producer writes for it (`_partial_record`: `metadata.ripp_hunter_method` exactly when the route
  // planned the hunter), never by the status text a person reads; an older report keeps the card's own rule
  const rippRouted = (extra) => REC({ structure_route: 'A_PARTIAL', tractability_tier: 'Tier A', status: 'Eligible - RiPP Precursor Assembly', consensus_class: 'RiPP', ...extra });
  eq('isRippRecord hunter did not run (the four samples)', mod.isRippRecord(rippRouted({ metadata: { engine: 'ensemble', ripp_hunter_method: 'not_computed' } })), true);
  eq('isRippRecord hunter ran', mod.isRippRecord(rippRouted({ metadata: { engine: 'ripp_hunter', ripp_hunter_method: 'funsuite-heuristic:ripp-hunter (unbenchmarked)' } })), true);
  eq('isRippRecord no status, another class', mod.isRippRecord(rippRouted({ status: undefined, consensus_class: 'Other', metadata: { ripp_hunter_method: 'not_computed' } })), true);
  eq('isRippRecord NRPS-like Partial', mod.isRippRecord(REC({ structure_route: 'A_PARTIAL', status: 'Eligible - Processed', metadata: { engine: 'ensemble', tools_executed: ['Stachelhaus-NN'] } })), false);
  eq('isRippRecord status and class alone', mod.isRippRecord(rippRouted({ metadata: {} })), false);
  eq('isRippRecord family alone', mod.isRippRecord(rippRouted({ raichu_details: { ripp_family_hypothesis: 'MSDIN' } })), false);
  eq('isRippRecord blank method', mod.isRippRecord(rippRouted({ metadata: { ripp_hunter_method: '  ' } })), false);
  for (const r of ROUTES.filter((x) => x !== 'A_PARTIAL')) {
    eq(`isRippRecord RiPP class on ${r}`, mod.isRippRecord(rippRouted({ structure_route: r, raichu_details: { ripp_family_hypothesis: 'MSDIN' }, metadata: { ripp_hunter_method: 'not_computed' } })), false);
  }
  eq('isRippRecord old status', mod.isRippRecord(REC({ tractability_tier: 'Tier A', status: 'Eligible - RiPP Precursor Assembly' })), true);
  eq('isRippRecord old class', mod.isRippRecord(REC({ tractability_tier: 'Tier A', status: 'Eligible - Processed', consensus_class: 'fungal RiPP' })), true);
  eq('isRippRecord old family', mod.isRippRecord(REC({ tractability_tier: 'Tier A', raichu_details: { ripp_family_hypothesis: 'MSDIN' } })), true);
  eq('isRippRecord old NRPS', mod.isRippRecord(REC({ tractability_tier: 'Tier A', status: 'Eligible - Processed' })), false);
  eq('isRippRecord old unknown route value', mod.isRippRecord(REC({ structure_route: 'A_FOO', status: 'Eligible - RiPP Precursor Assembly' })), true);
  eq('isRippRecord none', [mod.isRippRecord(null), mod.isRippRecord(undefined)], [false, false]);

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

  // what the Chemical Structure tab says under the badge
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
  eq('groups ids', g.groups.map((x) => x.id), [...ROUTES, 'LEGACY_TIER_A', 'LEGACY_BYPASSED', 'NOT_RECORDED', 'NO_CHEMICAL_STRUCTURE_RECORD']);
  eq('groups counts', g.groups.map((x) => x.count), [1, 1, 1, 1, 1, 2, 1, 1, 1, 2]);
  eq('groups sum is the total', g.groups.reduce((n, x) => n + x.count, 0), g.total);
  eq('groups unrouted', [g.unrouted, g.noRecord, g.anyRouted, g.total], [3, 2, true, 12]);
  eq('groups words', g.groups.slice(0, 6).map((x) => x.word), ROUTES.map((r) => mod.ROUTE_WORDS[r]));
  g = mod.routeGroups([bgc(REC({ tractability_tier: 'Tier A' })), bgc(REC({ tractability_tier: 'Bypassed' })), bgc(REC({ tractability_tier: 'Bypassed' }))]);
  eq('older report: only its old words', g.groups.map((x) => [x.id, x.count]), [['LEGACY_TIER_A', 1], ['LEGACY_BYPASSED', 2]]);
  eq('older report flags', [g.anyRouted, g.unrouted], [false, 3]);
  g = mod.routeGroups([bgc(null), bgc(undefined)]);
  eq('no Chemical Structure record at all', g.groups.map((x) => [x.id, x.count]), [['NO_CHEMICAL_STRUCTURE_RECORD', 2]]);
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
  eq('no record matches its group', mod.matchesRouteFilter(bgc(null), 'route:NO_CHEMICAL_STRUCTURE_RECORD'), true);
  eq('an older Tier A matches its old group', mod.matchesRouteFilter(bgc(REC({ tractability_tier: 'Tier A' })), 'route:LEGACY_TIER_A'), true);
  eq('empty note, none', mod.routeFilterEmptyNote('route:SKIP', 0), 'No cluster of this dataset is Skipped.');
  eq('empty note, none, another route', mod.routeFilterEmptyNote('route:B_CLASS', 0), 'No cluster of this dataset is Class only.');
  // a route that chooses clusters says nothing about structures (T768): the gallery lists each cluster (curated compounds, prediction, or a row with the reason)
  eq('empty note, one', mod.routeFilterEmptyNote('route:A_PARTIAL', 1), null);
  eq('empty note, many', mod.routeFilterEmptyNote('route:B_CLASS', 4), null);
  eq('empty note, needs review names no table', mod.routeFilterEmptyNote('route:REVIEW', 10), null);
  eq('empty note, an old word has none', mod.routeFilterEmptyNote('route:LEGACY_TIER_A', 0), null);
  eq('empty note, no route filter', mod.routeFilterEmptyNote('druglike', 3), null);

  // the notes of an older report
  eq('note one', mod.routesNotRecordedNote(1).startsWith('1 cluster has no structure route recorded: '), true);
  eq('note many', mod.routesNotRecordedNote(2).startsWith('2 clusters have no structure route recorded: '), true);

  // --- T236: the cores, the reasons, the analog hit and antiSMASH's hint ---------------------------------------------------
  const ev = (key) => EVIDENCE[key];
  const withRoute = (extra) => REC({ structure_route: 'B_CLASS', ...extra });
  const summary = (view) => (view === null ? null : view.state === 'rows' ? view.rows : view.state);

  // nothing for a record with no route (an older report renders as T231 left it), no record, or no cores
  eq('evidence: no record', [mod.coreEvidence(null), mod.coreEvidence(undefined), mod.locusReasons(null), mod.analogHits(null), mod.hintSmiles(null)], [null, null, null, null, null]);
  const old = REC({ tractability_tier: 'Tier A', cores: [{ locus_tag: 'g' }], analog_hit: [{ accession: 'X' }], hint_smiles: [{ smiles: 'C' }] });
  eq('evidence: older report', [mod.coreEvidence(old), mod.locusReasons(old), mod.analogHits(old), mod.hintSmiles(old), mod.assembledCoresWithoutStructure(old)], [null, null, null, null, []]);
  eq('cores absent is not "no core"', summary(mod.coreEvidence(withRoute({}))), 'not_recorded');
  eq('cores null is not "no core"', summary(mod.coreEvidence(withRoute({ cores: null }))), 'not_recorded');
  eq('cores [] is no core', summary(mod.coreEvidence(withRoute({ cores: [] }))), 'none');
  eq('cores junk entries are not cores', summary(mod.coreEvidence(withRoute({ cores: [null, 3, 'x', ['y']] }))), 'none');

  // the demo's mixed locus: three cores, two Assembled and a terpene synthase, the route of each in its own word
  const demo7 = mod.coreEvidence(ev('NC_007199.1/BGC_007')).rows;
  eq('BGC_007 locus tags', demo7.map((c) => c.locusTag), ['AFUA_6G09610', 'AFUA_6G09660', 'AFUA_6G09770']);
  eq('BGC_007 routes', demo7.map((c) => c.word), ['Assembled', 'Assembled', 'Class only']);
  eq('BGC_007 classes as recorded', demo7.map((c) => c.canonicalClass), ['NRPS_MODULAR', 'NRPS_MODULAR', 'TERPENE_SYNTHASE']);
  eq('BGC_007 A-T modules', demo7.map((c) => [c.antismashModules, c.funbgcexModules, c.agreement]), [[1, 1, 'agree'], [2, 2, 'agree'], [0, null, 'one_source']]);
  eq('BGC_007 integrity', demo7.map((c) => [c.integrity.flag, c.integrity.word, c.integrity.checks.length]), [['not_assessed', 'Not assessed', 0], ['not_assessed', 'Not assessed', 1], ['not_assessed', 'Not assessed', 0]]);
  eq('BGC_007 integrity findings are antiSMASH\'s own', demo7[1].integrity.checks[0], { domainId: 'nrpspksdomains_AFUA_6G09660_ACP.1', domain: 'ACP', findings: ['non-beta-branching ACP', 'found active site serine: True'] });
  eq('BGC_007 deciding reasons', demo7.map((c) => c.deciding.message), ['antiSMASH NRPS, FunBGCeX NRPS -> NRPS_MODULAR: A_ASSEMBLE', 'antiSMASH NRPS, FunBGCeX NRPS, f-BGM NRPS -> NRPS_MODULAR: A_ASSEMBLE', 'antiSMASH terpene, FunBGCeX chimeric TS -> TERPENE_SYNTHASE: B_CLASS']);
  eq('BGC_007 the flags stay in the core\'s list', demo7[0].reasons.map((r) => r.code), ['integrity_not_assessed', 'iterative_risk_unknown', 'tailoring_not_modelled', 'class_route']);
  eq('BGC_007 iterative risk', demo7.map((c) => c.iterativeRisk), ['unknown', 'unknown', null]);
  eq('BGC_007 sources', demo7[1].sources, [{ tool: 'antiSMASH', label: 'NRPS', originalId: 'region004' }, { tool: 'FunBGCeX', label: 'NRPS', originalId: 'BGC8' }, { tool: 'f-BGM', label: 'NRPS', originalId: 'BGC_1' }]);
  eq('BGC_007 one route each, no left-out core', [demo7.map((c) => c.alsoRoutes), demo7.map((c) => c.leftOut)], [[[], [], []], [false, false, false]]);
  // the locus: the deciding reason first, every reason in the recorded order, and the Assembled cores that get no structure
  const locus7 = mod.locusReasons(ev('NC_007199.1/BGC_007'));
  eq('BGC_007 locus deciding', locus7.deciding.message, 'antiSMASH terpene, FunBGCeX chimeric TS -> TERPENE_SYNTHASE: B_CLASS');
  eq('BGC_007 locus reasons in the recorded order', locus7.all.map((r) => r.code), ['integrity_not_assessed', 'iterative_risk_unknown', 'tailoring_not_modelled', 'class_route', 'class_route', 'class_route']);
  eq('BGC_007 isSameReason marks the deciding one', locus7.all.map((r) => mod.isSameReason(r, locus7.deciding)), [false, false, false, false, false, true]);
  eq('BGC_007 two Assembled cores get no structure', mod.assembledCoresWithoutStructure(ev('NC_007199.1/BGC_007')), ['AFUA_6G09610', 'AFUA_6G09660']);
  eq('BGC_008 is Assembled: nothing to explain', mod.assembledCoresWithoutStructure(ev('NC_007199.1/BGC_008')), []);
  eq('BGC_009 has no Assembled core', mod.assembledCoresWithoutStructure(ev('NC_007199.1/BGC_009')), []);
  eq('an Assembled core of a cluster that holds a structure says nothing', mod.assembledCoresWithoutStructure({ ...ev('NC_007199.1/BGC_007'), predicted_structure_smiles: 'CC(=O)N' }), []);
  eq('an Assembled cluster whose assembly gave no SMILES says nothing about its cores', mod.assembledCoresWithoutStructure({ ...ev('NC_007199.1/BGC_008'), predicted_structure_smiles: null }), []);
  eq('the Assembled-core sentence', mod.assembledNoStructureNote(['a', 'b']), 'No structure is predicted for the Assembled cores a, b: structure assembly runs only when the whole cluster is Assembled.');
  eq('the Assembled-core sentence, one core', mod.assembledNoStructureNote(['a']), 'No structure is predicted for the Assembled core a: structure assembly runs only when the whole cluster is Assembled.');
  // an Assembled locus with its A domains: every predictor's call, in the recorded order
  const demo8 = mod.coreEvidence(ev('NC_007199.1/BGC_008')).rows;
  eq('BGC_008 cores', demo8.map((c) => [c.locusTag, c.word, c.agreement]), [['AFUA_6G12050', 'Assembled', 'agree'], ['AFUA_6G12080', 'Assembled', 'agree']]);
  eq('BGC_008 calls belong to the core that owns the domain', demo8.map((c) => c.domains.map((d) => d.domainId)), [['nrpspksdomains_AFUA_6G12050_AMP-binding.1'], ['nrpspksdomains_AFUA_6G12080_AMP-binding.1', 'nrpspksdomains_AFUA_6G12080_AMP-binding.2', 'nrpspksdomains_AFUA_6G12080_AMP-binding.3']]);
  eq('BGC_008 predictor calls as recorded', demo8[1].domains[0], { domainId: 'nrpspksdomains_AFUA_6G12080_AMP-binding.1', domainType: 'A', headline: '4clBza', headlineTool: 'antiSMASH_NRPSPredictor', calls: [{ tool: 'antiSMASH_NRPSPredictor', substrate: '4clBza', confidence: 1, rank: 1 }, { tool: 'Stachelhaus-NN', substrate: 'Ala', confidence: 0.6, rank: 2 }], selection: [] });  // T453: a record written before the selection has none
  // a Partial core keeps the substrate call; a PKS core keeps its KS subtype and its failed integrity; a tailoring core is left out
  eq('GCF BGC_010 Partial core and its call', mod.coreEvidence(ev('GCF_000585535.1/BGC_010')).rows.map((c) => [c.word, c.domains[0].calls]), [['Partial', [{ tool: 'Stachelhaus-NN', substrate: 'Ile', confidence: 0.4, rank: 1 }]]]);
  const demo9 = mod.coreEvidence(ev('NC_007199.1/BGC_009')).rows;
  eq('BGC_009 KS subtype and integrity of the HR-PKS', [demo9[0].ksSubtype, demo9[0].integrity.flag, demo9[0].integrity.word, demo9[0].integrity.checks.length > 0], ['Iterative-KS', 'failed', 'Failed', true]);
  eq('BGC_009 only a PKS has a KS subtype', demo9.map((c) => c.ksSubtype), ['Iterative-KS', null, null]);
  eq('BGC_009 the tailoring core is left out and says only that', [demo9[2].word, demo9[2].leftOut, demo9[2].deciding.code], ['Needs review', true, 'excluded_from_roll_up']);
  const gcf14 = mod.coreEvidence(ev('GCF_000585535.1/BGC_014')).rows;
  eq('GCF BGC_014 a protein with two classes lists both', gcf14[1].alsoRoutes, ['Protein: Class only (INDOLE_DMATS)', 'Protein: Needs review (PT_TAILORING)']);
  // a fused PKS-NRPS: the protein route and the route of its NRPS module
  const fused = mod.coreEvidence(ev('Rickiella_edulis/BGC_007')).rows[0];
  eq('fused core', [fused.word, fused.canonicalClass, fused.alsoRoutes, fused.deciding.message], ['Homology analog', 'PKS_NRPS_FUSED', ['Protein: Homology analog (PKS_NRPS_FUSED)', 'NRPS module: Partial (PKS_NRPS_FUSED)'], 'antiSMASH NRPS, antiSMASH T1PKS, FunBGCeX PKS-NRPS -> PKS_NRPS_FUSED: B_HOMOLOGY']);
  eq('fused core\'s NRPS module A domain', fused.domains.map((d) => d.calls.map((c) => [c.tool, c.substrate, c.rank])), [[['antiSMASH_NRPSPredictor', 'Pro', 1], ['Stachelhaus-NN', 'Ala', 2]]]);
  // a siderophore component takes no route; its neighbour is an iterative NRPS by label
  const rick27 = mod.coreEvidence(ev('Rickiella_edulis/BGC_027')).rows;
  eq('a component takes no route', [rick27[1].route, rick27[1].word, rick27[1].canonicalClass, rick27[1].deciding.code], [null, 'No route', null, 'metallophore_component']);
  eq('iterative signature of the NRPS core', [rick27[0].word, rick27[0].iterativeRisk, rick27[0].deciding.code], ['Homology analog', 'signature', 'iterative_nrps_signature:label:NRP-metallophore']);
  // two tools that count different modules, and one that counted none
  eq('GCF BGC_052 the counts disagree', mod.coreEvidence(ev('GCF_000585535.1/BGC_052')).rows.map((c) => [c.antismashModules, c.funbgcexModules, c.agreement]), [[1, 2, 'disagree']]);
  const gcf54 = mod.coreEvidence(ev('GCF_000585535.1/BGC_054')).rows[0];
  eq('GCF BGC_054 one tool counted; a tool disagreement is a flag, the class route decides', [gcf54.agreement, gcf54.antismashModules, gcf54.funbgcexModules, gcf54.deciding.code, gcf54.reasons.map((r) => r.code)], ['one_source', null, 1, 'class_route', ['tool_disagreement', 'class_route']]);
  eq('GCF BGC_054 a domain no predictor called', mod.coreEvidence(ev('GCF_000585535.1/BGC_054')).rows[0].domains.map((d) => [d.headline, d.calls]), [[null, []]]);

  // hand-written core records: every field is read defensively and nothing is invented for a missing one
  const lone = mod.coreEvidence(withRoute({ cores: [{ structure_route: 'B_CLASS' }] })).rows[0];
  eq('a bare core', [lone.locusTag, lone.canonicalClass, lone.word, lone.agreement, lone.ksSubtype, lone.integrity, lone.deciding, lone.reasons, lone.sources, lone.alsoRoutes, lone.leftOut, lone.iterativeRisk, lone.domains], [null, null, 'Class only', 'none', null, { flag: null, word: 'Not recorded', checks: [] }, null, [], [], [], false, null, []]);
  eq('an unknown route value is no route', mod.coreEvidence(withRoute({ cores: [{ locus_tag: 'g', structure_route: 'A_FOO' }] })).rows[0].word, 'No route');
  eq('an unknown integrity flag is not worded', mod.coreEvidence(withRoute({ cores: [{ locus_tag: 'g', integrity: { flag: 'weird', checks: [] } }] })).rows[0].integrity.word, 'Not recorded');
  eq('an object\'s own property names are not flags', ['toString', 'constructor', '__proto__'].map((flag) => mod.coreEvidence(withRoute({ cores: [{ locus_tag: 'g', integrity: { flag } }] })).rows[0].integrity.word), ['Not recorded', 'Not recorded', 'Not recorded']);
  eq('integrity words', ['passed', 'failed', 'not_assessed'].map((flag) => mod.coreEvidence(withRoute({ cores: [{ locus_tag: 'g', integrity: { flag } }] })).rows[0].integrity.word), ['Passed', 'Failed', 'Not assessed']);
  const counts = (antismash, funbgcex, agree) => mod.coreEvidence(withRoute({ cores: [{ locus_tag: 'g', module_counts: { antismash, funbgcex, agree } }] })).rows[0];
  eq('agreement words come from the producer\'s flag', [counts(2, 2, true).agreement, counts(1, 2, false).agreement, counts(2, null, null).agreement, counts(null, 3, null).agreement, counts(null, null, null).agreement, counts(0, 0, null).agreement], ['agree', 'disagree', 'one_source', 'one_source', 'none', 'none']);
  eq('a count is a whole number', [counts(-1, 1.5, null), counts('2', NaN, null)].map((c) => [c.antismashModules, c.funbgcexModules]), [[null, null], [null, null]]);
  eq('a contribution list of one is not repeated', mod.coreEvidence(withRoute({ cores: [{ locus_tag: 'g', contributions: [{ canonical_class: 'X', structure_route: 'B_CLASS', part: 'protein' }] }] })).rows[0].alsoRoutes, []);
  eq('a reason of another core is not this core\'s', mod.coreEvidence(withRoute({ cores: [{ locus_tag: 'g', structure_route: 'B_CLASS', route_reasons: [reason('integrity_not_assessed', 'f'), reason('class_route', 'x -> X: B_CLASS')] }] })).rows[0].deciding.message, 'x -> X: B_CLASS');
  eq('a core whose reasons are all flags is decided by the first listed', mod.coreEvidence(withRoute({ cores: [{ locus_tag: 'g', structure_route: 'B_CLASS', route_reasons: [reason('integrity_not_assessed', 'f')] }] })).rows[0].deciding.code, 'integrity_not_assessed');
  eq('the domains of another core are not this core\'s', mod.coreEvidence(withRoute({ cores: [{ locus_tag: 'g' }], a_domains: [{ domain_id: 'd', locus_tag: 'other', predictor_calls: [{ tool: 't', substrate: 's', rank: 1 }] }] })).rows[0].domains, []);
  // T765: how a call was joined to its domain when not by its residues is read as recorded, only on the call that records it
  eq('a call joined by the single-A-domain rule says how, as recorded', mod.coreEvidence(withRoute({ cores: [{ locus_tag: 'g' }], a_domains: [{ domain_id: 'd', locus_tag: 'g', domain_type: 'A', predictor_calls: [{ tool: 'PARAS', substrate: 'proline', confidence: 0.7, rank: 1, score_type: 'vote_fraction', join_method: 'funsuite-heuristic:paras-single-a-domain-join' }, { tool: 'Stachelhaus-NN', substrate: 'Ala', confidence: 0.6, rank: 2, join_method: '' }] }] })).rows[0].domains[0].calls.map((c) => [c.tool, c.joinMethod]), [['PARAS', 'funsuite-heuristic:paras-single-a-domain-join'], ['Stachelhaus-NN', undefined]]);
  eq('a call of the usual join has no join method', 'joinMethod' in mod.coreEvidence(withRoute({ cores: [{ locus_tag: 'g' }], a_domains: [{ domain_id: 'd', locus_tag: 'g', domain_type: 'A', predictor_calls: [{ tool: 'PARAS', substrate: 'proline', rank: 1 }] }] })).rows[0].domains[0].calls[0], false);
  eq('a call with no tool or substrate is not a call; no confidence is invented', mod.coreEvidence(withRoute({ cores: [{ locus_tag: 'g' }], a_domains: [{ domain_id: 'd', locus_tag: 'g', domain_type: 'A', predictor_calls: [{ tool: 't', substrate: '', rank: 1 }, { tool: '', substrate: 's', rank: 1 }, { tool: 'MASPR', substrate: 'Ala', confidence: null, rank: 2 }] }] })).rows[0].domains[0].calls, [{ tool: 'MASPR', substrate: 'Ala', confidence: null, rank: 2 }]);
  eq('no reason recorded for the locus', mod.locusReasons(withRoute({ route_reasons: [] })), { deciding: null, all: [] });

  // the analog hit: names only, the source's own number, absent and empty told apart
  eq('analog absent', summary(mod.analogHits(withRoute({}))), 'not_recorded');
  eq('analog null', summary(mod.analogHits(withRoute({ analog_hit: null }))), 'not_recorded');
  eq('analog empty', summary(mod.analogHits(withRoute({ analog_hit: [] }))), 'none');
  eq('analog junk', summary(mod.analogHits(withRoute({ analog_hit: [null, 'x'] }))), 'none');
  const analog = (key) => mod.analogHits(ev(key)).hits;
  eq('analog MIBiG', analog('NC_007199.1/BGC_007'), [{ source: 'MIBiG KnownClusterBlast', accession: 'BGC0002162.3', name: 'sesterfisherol/sesterfisheric acid/compound 6/compound 7a/compound 5/compound 8', clusterType: 'terpene', similarity: '100%', basis: 'KnownClusterBlast cluster similarity' }]);
  eq('analog FunBGCs', analog('NC_007199.1/BGC_005'), [{ source: 'FunBGCeX Similar BGC (FunBGCs database)', accession: 'FBGC00814', name: analog('NC_007199.1/BGC_005')[0].name, clusterType: null, similarity: '5.1', basis: 'FunBGCeX similarity score' }]);
  eq('analog both sources, the MIBiG one first, each with its own number', analog('GCF_000585535.1/BGC_052').map((h) => [h.source, h.accession, h.similarity, h.basis]), [['MIBiG KnownClusterBlast', 'BGC0002710.2', '25%', 'KnownClusterBlast cluster similarity'], ['FunBGCeX Similar BGC (FunBGCs database)', 'FBGC00374', '52.5', 'FunBGCeX similarity score']]);
  eq('analog: no structure field is read', Object.keys(analog('NC_007199.1/BGC_007')[0]).sort(), ['accession', 'basis', 'clusterType', 'name', 'similarity', 'source']);
  const oddHit = mod.analogHits(withRoute({ analog_hit: [{ source: 'another_tool', accession: 'X1', name: '', similarity: 7, similarity_basis: 'its_own_number' }, { source: 'mibig_knownclusterblast', accession: 'Y2', name: 'n', similarity: 7 }, { accession: 'Z3', similarity: null, similarity_basis: 'knownclusterblast_cluster_similarity' }] })).hits;
  eq('an unknown source and basis are passed on; a number with no basis says so; no number invents none', oddHit.map((h) => [h.source, h.name, h.similarity, h.basis]), [['another_tool', null, '7', 'its_own_number'], ['MIBiG KnownClusterBlast', 'n', '7', 'basis not recorded'], ['Source not recorded', null, null, null]]);

  // antiSMASH's hint: text, grouped by structure, flagged as a fragment where it is one, never a prediction
  eq('hint absent', summary(mod.hintSmiles(withRoute({}))), 'not_recorded');
  eq('hint empty', summary(mod.hintSmiles(withRoute({ hint_smiles: [] }))), 'none');
  eq('hint with no SMILES is no hint', summary(mod.hintSmiles(withRoute({ hint_smiles: [{ smiles: '' }, { smiles: '  ' }, {}, null] }))), 'none');
  const hints = (key) => mod.hintSmiles(ev(key)).groups;
  const h7 = hints('NC_007199.1/BGC_007');
  eq('hint BGC_007: two candidate clusters with one structure are one group', [h7.length, h7[0].candidateClusters, h7[0].completeness, h7[0].wildcardAtoms], [1, [4, 5], 'whole', 0]);
  eq('hint BGC_007 as recorded', [h7[0].smiles, h7[0].polymer, h7[0].region, h7[0].ordering, h7[0].dockingUsed, h7[0].method], ['NC(Cc1ccccc1)C(=O)NC(CO)C(=O)NC(CC1=CNc2c1cccc2)C(=O)O', '(Phe - Ser) + (D-Trp)', 'region004', ['AFUA_6G09660', 'AFUA_6G09610'], false, 'upstream:antiSMASH@8.0.4']);
  eq('hint BGC_007 withheld from the six consumers once, with one reason', [h7[0].withheldFrom, h7[0].withheldReasons.length], [['BGC-MAP', 'NP-Classifier', 'ClassyFire', 'PIKAChU mass', 'ADMET-AI', 'Deep-PK'], 1]);
  eq('hint BGC_007 the reason is the producer\'s', h7[0].withheldReasons[0].startsWith("hint_smiles is antiSMASH's own structure for an assumed collinear module order"), true);
  const h8 = hints('NC_007199.1/BGC_008')[0];
  eq('hint BGC_008 is a fragment, flagged by the producer\'s check', [h8.smiles, h8.completeness, h8.wildcardAtoms, h8.completenessReason.startsWith('incomplete structure: the SMILES has 1 wildcard atom')], ['NC(C)C(=O)NC([*])C(=O)NC(CC1=CNc2c1cccc2)C(=O)NC(C)C(=O)O', 'fragment', 1, true]);
  eq('hint is never the predicted structure', mod.hasStructure(ev('NC_007199.1/BGC_008')), true);
  eq('hint distinct structures are distinct groups', hints('GCF_000585535.1/BGC_014').map((g) => g.candidateClusters), [[1, 2]]);
  const oddHints = mod.hintSmiles(withRoute({ hint_smiles: [
    { smiles: 'C', candidate_cluster: 1, structure_completeness: { status: 'partial', wildcard_atoms: 2, reason: 'r' } },
    { smiles: 'C', candidate_cluster: 2, structure_completeness: { status: 'partial', wildcard_atoms: 2, reason: 'r' } },
    { smiles: 'C', candidate_cluster: 3 },
    { smiles: 'CC', candidate_cluster: 1, withheld: { bgc_map: 'a', somebody_new: 'a' } },
    { smiles: 'CC', candidate_cluster: 'x', docking_used: 'yes', ordering: ['g', '', 3], structure_completeness: { status: 'complete', wildcard_atoms: 0, reason: 'ignored' } },
  ] })).groups;
  eq('hint grouping keeps what tells entries apart', oddHints.map((g) => [g.smiles, g.candidateClusters, g.completeness]), [['C', [1, 2], 'fragment'], ['C', [3], 'unchecked'], ['CC', [1], 'unchecked'], ['CC', [], 'whole']]);
  eq('hint: structures that differ only in the SMILES are two groups', mod.hintSmiles(withRoute({ hint_smiles: [{ smiles: 'C', candidate_cluster: 1 }, { smiles: 'CC', candidate_cluster: 2 }] })).groups.map((g) => [g.smiles, g.candidateClusters]), [['C', [1]], ['CC', [2]]]);
  eq('hint: a record with no check is not guessed from the SMILES', mod.hintSmiles(withRoute({ hint_smiles: [{ smiles: 'C([*])C', candidate_cluster: 1 }] })).groups[0].completeness, 'unchecked');
  eq('hint: a fragment\'s reason only for a fragment', [oddHints[0].completenessReason, oddHints[3].completenessReason], ['r', null]);
  eq('hint: unknown consumer keys are passed on; one reason is said once', [oddHints[2].withheldFrom, oddHints[2].withheldReasons], [['BGC-MAP', 'somebody_new'], ['a']]);
  eq('hint: odd values are not read', [oddHints[3].dockingUsed, oddHints[3].ordering], [null, ['g']]);

  // T245: PIKAChU's drawing, made by the Chemical Structure step and embedded by the server; a report written before it reads exactly as it did
  const drawingOf = (view) => view.groups.map((g) => g.drawing);
  const h7view = mod.hintSmiles(ev('NC_007199.1/BGC_007'));
  eq('drawing: a real record of a report before T245 records none', [drawingOf(h7view), h7view.drawingsRecorded], [[{ state: 'not_recorded' }], false]);
  const drawnHint = {
    smiles: 'C([*])C(-O)', candidate_cluster: 8, region: 'region006', structure_completeness: { status: 'partial', wildcard_atoms: 1, reason: 'r' },
    svg: 'chemical_structure/hints/BGC_009_NC_007199.1_hint_1.svg', svg_method: 'upstream:pikachu-chem@1.1.6', svg_content: REAL_HINT_SVG,
  };
  const drawn = mod.hintSmiles(withRoute({ hint_smiles: [drawnHint] }));
  eq('drawing: drawn as the server embedded it', [drawingOf(drawn), drawn.drawingsRecorded], [
    [{ state: 'drawn', file: 'chemical_structure/hints/BGC_009_NC_007199.1_hint_1.svg', markup: REAL_HINT_SVG, drawnBy: 'upstream:pikachu-chem@1.1.6' }], true,
  ]);
  eq('drawing: no method recorded is no method', drawingOf(mod.hintSmiles(withRoute({ hint_smiles: [{ ...drawnHint, svg_method: null }] })))[0].drawnBy, null);
  eq('drawing: the Chemical Structure step recorded none', [drawingOf(mod.hintSmiles(withRoute({ hint_smiles: [{ ...drawnHint, svg: null, svg_method: null, svg_content: undefined }] }))), mod.hintSmiles(withRoute({ hint_smiles: [{ ...drawnHint, svg: null }] })).drawingsRecorded], [[{ state: 'none', reason: null }], true]);
  eq('drawing: a blank path is none', drawingOf(mod.hintSmiles(withRoute({ hint_smiles: [{ ...drawnHint, svg: '  ' }] }))), [{ state: 'none', reason: null }]);
  eq('drawing: recorded and not embedded', drawingOf(mod.hintSmiles(withRoute({ hint_smiles: [{ ...drawnHint, svg_content: undefined }] }))), [{ state: 'not_found', file: drawnHint.svg }]);
  eq('drawing: embedded text that is not an SVG is not drawn', drawingOf(mod.hintSmiles(withRoute({ hint_smiles: [{ ...drawnHint, svg_content: '<html><svg/></html>' }] }))), [{ state: 'not_found', file: drawnHint.svg }]);
  eq('drawing: an embedded drawing with no recorded path is none', drawingOf(mod.hintSmiles(withRoute({ hint_smiles: [{ ...drawnHint, svg: null }] }))), [{ state: 'none', reason: null }]);
  // T430: a hint PIKAChU could not draw carries the warning that says so, as the producer wrote it (`_draw_hints`), and nothing else
  const whyNot = 'the hint_smiles C([*])C(-O) of region006 was not drawn (PIKAChU could not draw it: svg_from_smiles raised); its svg is null and the Step 2 tab shows it as text';
  const noDrawing = { ...drawnHint, svg: null, svg_method: null, svg_content: undefined };
  eq('drawing: the warning of the SMILES is the reason', drawingOf(mod.hintSmiles(withRoute({ hint_smiles: [noDrawing], metadata: { chemical_structure_warnings: [{ stage: 'routing-evidence', message: whyNot }] } }))), [{ state: 'none', reason: whyNot }]);
  eq('drawing: the warning of another SMILES is not', drawingOf(mod.hintSmiles(withRoute({ hint_smiles: [noDrawing], metadata: { chemical_structure_warnings: [{ stage: 'routing-evidence', message: whyNot.replace('C([*])C(-O)', 'CCO') }] } }))), [{ state: 'none', reason: null }]);
  eq('drawing: the sample\'s PIKAChU-unavailable entry is the reason of every hint', drawingOf(mod.hintSmiles(withRoute({ hint_smiles: [noDrawing], metadata: { chemical_structure_warnings: [{ stage: 'routing-evidence', message: 'no hint_smiles could be drawn: PIKAChU is not installed' }] } }))), [{ state: 'none', reason: 'no hint_smiles could be drawn: PIKAChU is not installed' }]);
  eq('drawing: a warning of another stage is not', drawingOf(mod.hintSmiles(withRoute({ hint_smiles: [noDrawing], metadata: { chemical_structure_warnings: [{ stage: 'raichu-svg', message: whyNot }] } }))), [{ state: 'none', reason: null }]);
  eq('drawing: the none sentence prints the reason, or says the record gives none', [mod.hintDrawingNone(whyNot), mod.hintDrawingNone(null)], [`Not drawn: ${whyNot} The SMILES is shown as text.`, 'Not drawn: The record gives no reason. The SMILES is shown as text.']);

  // T430: a record with no route AND a `routing` warning is a failed routing, not a report written before the routing
  const failedRoute = REC({ tractability_tier: 'Bypassed', structure_route: null, metadata: { reason: 'The structure route could not be computed, so no engine ran for this cluster', chemical_structure_warnings: [{ stage: 'routing', bgc_id: 'B', message: 'the structure route of B was not computed (RuntimeError: boom); no engine ran for it' }] } });
  const olderReport = REC({ tractability_tier: 'Bypassed', structure_route: null, metadata: { reason: 'Class does not follow collinear assembly-line logic' } });
  eq('routing failed: only a record with no route and a routing warning', [mod.routingFailed(failedRoute), mod.routingFailed(olderReport), mod.routingFailed(REC({ structure_route: 'B_CLASS', metadata: failedRoute.metadata })), mod.routingFailed(null)], [true, false, false, false]);
  eq('routing failed: its own word and group, not the old Bypassed', [mod.routeLabel(failedRoute), mod.routeGroupOf({ structure_prediction: failedRoute }), mod.routeLabel(olderReport), mod.routeGroupOf({ structure_prediction: olderReport })], ['Routing failed', 'ROUTING_FAILED', 'Bypassed', 'LEGACY_BYPASSED']);
  const failedGroups = mod.routeGroups([{ structure_prediction: failedRoute }, { structure_prediction: failedRoute }, { structure_prediction: withRoute({}) }]);
  eq('routing failed: a group of its own, after the six routes, and not counted as an older report', [failedGroups.groups.filter((g) => g.count > 0).map((g) => [g.id, g.count]), failedGroups.unrouted], [[['B_CLASS', 1], ['ROUTING_FAILED', 2]], 0]);
  eq('routing failed: the explanation is not "route not recorded"', [mod.routeExplanation(failedRoute).notRecordedNote, mod.routeExplanation(olderReport).notRecordedNote], [null, mod.ROUTE_NOT_RECORDED_NOTE]);
  eq('a route holds no structure, in the producer\'s words', [mod.routeHoldsNoStructure('B_CLASS'), mod.routeHoldsNoStructure('A_PARTIAL'), mod.routeHoldsNoStructure('REVIEW')], [
    'The Class only route holds no structure (class recorded, no structure).', 'The Partial route holds no structure (building blocks only, no SMILES).', 'The Needs review route holds no structure.',
  ]);
  const mixed = mod.hintSmiles(withRoute({ hint_smiles: [drawnHint, { ...drawnHint, candidate_cluster: 9 }, { ...drawnHint, candidate_cluster: 10, svg: null, svg_content: undefined }] }));
  eq('drawing: entries that share a drawing are one group, one without it is another', mixed.groups.map((g) => [g.candidateClusters, g.drawing.state]), [[[8, 9], 'drawn'], [[10], 'none']]);
  const named = (extra) => mod.hintDrawingName({ ...drawn.groups[0], ...extra });
  eq('drawing name: a fragment', named({}), `${mod.HINT_TITLE}. Drawn by PIKAChU from the SMILES C([*])C(-O); a fragment: 1 wildcard atom, drawn as *.`);
  eq('drawing name: atoms', named({ wildcardAtoms: 4 }).endsWith('; a fragment: 4 wildcard atoms, drawn as *.'), true);
  eq('drawing name: a fragment with no count', named({ wildcardAtoms: null }).endsWith('; a fragment: its wildcard atoms are drawn as *.'), true);
  eq('drawing name: whole and unchecked say no fragment', [named({ completeness: 'whole' }), named({ completeness: 'unchecked' })], [
    `${mod.HINT_TITLE}. Drawn by PIKAChU from the SMILES C([*])C(-O).`, `${mod.HINT_TITLE}. Drawn by PIKAChU from the SMILES C([*])C(-O).`,
  ]);
  eq('drawing: the not-found sentence names the file', mod.hintDrawingNotFound('chemical_structure/hints/x.svg'), 'The drawing the Chemical Structure step recorded (chemical_structure/hints/x.svg) is not beside the report, so the SMILES is shown as text.');
  return fail;
}

describe('The words of a record no structure engine ran for, and the RiPP record, rest on what the producer writes (T244)', () => {
  const producer = read('src', 'funsuite_bgc_np', 'chemical_structure.py');
  const method = (name) => producer.match(new RegExp(`    def ${name}\\([\\s\\S]*?\\n(?=    def )`))?.[0] ?? '';

  it('gives the record of the four routes that run no structure engine to _bypassed_record, and the fused module\'s calls to Homology analog alone', () => {
    assert.match(method('_bypassed_record'), /whose locus route holds no structure engine \(``B_HOMOLOGY``, ``B_CLASS``, ``REVIEW``, ``SKIP``\)/);
    assert.match(method('_predict_routed'), /if plan\.assemble:[\s\S]*?elif plan\.route == A_PARTIAL:[\s\S]*?else:[\s\S]*?prediction = self\._bypassed_record\(/);
    const moduleLoci = pythonRouting.match(/def nrps_module_loci\([\s\S]*?\n(?=def )/)?.[0] ?? '';
    assert.match(moduleLoci, /if locus_route != B_HOMOLOGY:\s*return \(\)/);
    // the two routes that run an engine are the two the helper leaves out
    assert.deepStrictEqual(ROUTES.filter((r) => route.noEngineRoute({ ...REC({}), structure_route: r }) === null), ['A_ASSEMBLE', 'A_PARTIAL']);
  });

  it('tells a RiPP record by metadata.ripp_hunter_method, which the producer writes exactly when an A_PARTIAL route planned the hunter', () => {
    // the plan: the hunter is planned on the A_PARTIAL path only
    const plan = pythonRouting.match(/def plan_engines\([\s\S]*?\n(?=def )/)?.[0] ?? '';
    assert.ok(plan.indexOf('if route != A_PARTIAL:\n        return EnginePlan(route)') > 0 && plan.indexOf('if route != A_PARTIAL:') < plan.indexOf('ripp=any('), 'plan_engines plans the RiPP hunter on the A_PARTIAL path only');
    // the key: written by _partial_record under `if plan.ripp:` (the method, or not_computed when the hunter did not run), by no other builder
    const partial = method('_partial_record');
    assert.match(partial, /if plan\.ripp:\n\s+from \.ripp import RIPP_HUNTER_METHOD\n\n\s+metadata\["ripp_hunter_method"\] = RIPP_HUNTER_METHOD if ripp_ran else METHOD_NOT_COMPUTED/);
    for (const name of ['_bypassed_record', '_assembled_record']) assert.doesNotMatch(method(name), /metadata\["ripp_hunter_method"\]|"ripp_hunter_method":/, name);
    assert.strictEqual((producer.match(/metadata\["ripp_hunter_method"\] =/g) ?? []).length, 1, 'one place writes the key on a record\'s metadata');
    // the status is display text only, which is why the helper reads it for an older report alone
    assert.match(producer, /``status`` is display text only/);
  });
});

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

describe('The words of the Chemical Structure tab\'s evidence blocks are the producer\'s and the design\'s (T236)', () => {
  const models = read('src', 'funsuite_bgc_np', 'consolidation', 'models.py');
  const completenessPy = read('src', 'funsuite_bgc_np', 'structure_completeness.py');
  const evidencePy = read('src', 'funsuite_bgc_np', 'routing_evidence.py');
  const guide = read('docs', 'chemical_structure.md');
  const literalOf = (source, re, what) => {
    const m = source.match(re);
    assert.ok(m, `the producer no longer has ${what}`);
    return [...m[1].matchAll(/"([^"]*)"/g)].map((x) => x[1]);
  };
  const constant = (source, name) => {
    const m = source.match(new RegExp(`^${name} = "([^"]*)"`, 'm'));
    assert.ok(m, `the producer has no ${name}`);
    return m[1];
  };

  it('names the analog sources and the number each one is as models.py spells them, and no other', () => {
    assert.deepStrictEqual(Object.keys(route.ANALOG_SOURCE_WORDS), [constant(models, 'ANALOG_SOURCE_MIBIG'), constant(models, 'ANALOG_SOURCE_FUNBGCS')]);
    assert.deepStrictEqual(Object.keys(route.ANALOG_BASIS_WORDS), [constant(models, 'SIMILARITY_BASIS_KCB'), constant(models, 'SIMILARITY_BASIS_FUNBGCEX')]);
    // the % belongs to the KnownClusterBlast number only (dictionary 7.S: an integer percent); the page reads it by that basis
    const source = fs.readFileSync(path.join(here, '..', 'utils', 'structureRoute.ts'), 'utf-8');
    assert.ok(source.includes(`basis === '${constant(models, 'SIMILARITY_BASIS_KCB')}' ? '%' : ''`));
  });

  it('words the consumers a hint is withheld from in the producer\'s order', () => {
    const names = [...evidencePy.match(/HINT_WITHHELD_CONSUMERS = \(([^)]*)\)/)[1].matchAll(/CONSUMER_[A-Z_]+/g)].map((m) => m[0]);
    assert.strictEqual(names.length, 6);
    assert.deepStrictEqual(Object.keys(route.WITHHELD_CONSUMER_WORDS), names.map((name) => constant(completenessPy, name)));
    assert.deepStrictEqual(Object.values(route.WITHHELD_CONSUMER_WORDS), ['BGC-MAP', 'NP-Classifier', 'ClassyFire', 'PIKAChU mass', 'ADMET-AI', 'Deep-PK']);
    // the producer's real hint, on disk in the fixture, withholds exactly these
    const real = EVIDENCE['NC_007199.1/BGC_007'].hint_smiles[0];
    assert.deepStrictEqual(Object.keys(real.withheld), Object.keys(route.WITHHELD_CONSUMER_WORDS));
  });

  it('words the integrity flags and the parts of a protein the model allows', () => {
    assert.deepStrictEqual(Object.keys(route.INTEGRITY_WORDS), literalOf(models, /flag: Literal\[([^\]]*)\]/, 'CoreIntegrity.flag'));
    assert.deepStrictEqual(Object.keys(route.CONTRIBUTION_PARTS), literalOf(models, /part: Literal\[([^\]]*)\] = "protein"/, 'RouteContribution.part'));
    for (const text of [...Object.values(route.INTEGRITY_WORDS), ...Object.values(route.CONTRIBUTION_PARTS), route.NO_ROUTE_WORD]) assert.doesNotMatch(text, /Tier|_/, text);
  });

  it('keeps the reason code of a core left out of the roll-up as the producer spells it', () => {
    const source = fs.readFileSync(path.join(here, '..', 'utils', 'structureRoute.ts'), 'utf-8');
    assert.strictEqual(constant(pythonRouting, 'EXCLUDED_FROM_ROLL_UP'), 'excluded_from_roll_up');
    assert.ok(source.includes("reason.code === 'excluded_from_roll_up'"));
  });

  it('rests the Assembled-core sentence on the design\'s rule (3.2, reading note 3)', () => {
    const plain = designDoc.replaceAll('**', '').replaceAll('`', '');
    assert.ok(plain.includes('RAIChU runs only when the locus route is A_ASSEMBLE'), 'the design says when RAIChU runs');
    assert.ok(plain.includes('the cluster\'s predicted_structure_smiles is never the structure of one core of a mixed locus'));
  });

  it('prints the fixed sentences the guide quotes, word for word, and says "no structure" for the analog hit (D4)', () => {
    for (const text of [route.HINT_TITLE, route.HINT_MEANING, route.HINT_NOT_DRAWN, route.HINT_DRAWN, route.HINT_WILDCARD_KEY, route.HINT_DRAWING_REGION, route.hintDrawingNotFound('<file>'), route.ANALOG_NO_STRUCTURE, route.CORES_NONE, route.CORES_NOT_RECORDED, route.NO_REASON_RECORDED, route.assembledNoStructureNote(['<locus tag>'])]) {
      assert.ok(guide.includes(text), `the Chemical Structure guide does not quote: ${text}`);
    }
    assert.match(route.HINT_TITLE, /^antiSMASH's core structure, assuming collinear assembly: not a prediction$/);
    assert.match(route.ANALOG_NO_STRUCTURE, /^No structure is recorded for it/);
    for (const text of [route.HINT_TITLE, route.HINT_MEANING, route.CORES_NONE]) assert.doesNotMatch(text, /Tier\b|A_ASSEMBLE|B_CLASS/, text);
  });
});

describe('The battery can fail: mutated copies of utils/structureRoute.ts disagree with it (T231)', () => {
  const source = fs.readFileSync(path.join(here, '..', 'utils', 'structureRoute.ts'), 'utf-8');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-structureroute-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  // the module imports ./chemicalStructureProblems.ts (T430: the routing warning); the real helper sits beside each mutant
  fs.copyFileSync(path.join(here, '..', 'utils', 'chemicalStructureProblems.ts'), path.join(dir, 'chemicalStructureProblems.ts'));
  // T453: the module reads each A domain's substrate selection through ./substrateSelection.ts (which reads ./firstDrawableCall.ts's ruleWords)
  fs.copyFileSync(path.join(here, '..', 'utils', 'substrateSelection.ts'), path.join(dir, 'substrateSelection.ts'));
  fs.copyFileSync(path.join(here, '..', 'utils', 'firstDrawableCall.ts'), path.join(dir, 'firstDrawableCall.ts'));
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
    ['an older Tier A holds no structure', "prediction.tractability_tier === LEGACY_TIER_A;\n}\n\n/**\n * Did the Chemical Structure step run no", "false;\n}\n\n/**\n * Did the Chemical Structure step run no"],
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
    ['an older report gets no note', "notRecordedNote: routingFailed(prediction) ? null : ROUTE_NOT_RECORDED_NOTE, noStructureWhy: null };", "notRecordedNote: null, noStructureWhy: null };"],
    ['a failed routing is an older report', "notRecordedNote: routingFailed(prediction) ? null : ROUTE_NOT_RECORDED_NOTE", "notRecordedNote: ROUTE_NOT_RECORDED_NOTE"],
    ['a failed routing is not told from an older report', "if (routingFailed(prediction)) return ROUTING_FAILED_WORD;", ""],
    ['a failed routing is in no group', "if (routingFailed(prediction)) return 'ROUTING_FAILED';", ""],
    ['any record with no route is a failed routing', "return !!prediction && recordedRoute(prediction) === null && routingFailureReason(prediction) !== null;", "return !!prediction && recordedRoute(prediction) === null;"],
    ['a routing warning of a routed record fails the routing', "return !!prediction && recordedRoute(prediction) === null && routingFailureReason(prediction) !== null;", "return !!prediction && routingFailureReason(prediction) !== null;"],
    ['a hint drawing reason is never read', "group.drawing = { state: 'none', reason: messages.length > 0 ? messages.join('; ') : null };", "group.drawing = { state: 'none', reason: null };"],
    ['a hint takes any warning for its drawing', "message.includes(`hint_smiles ${group.smiles} `) || message.startsWith('no hint_smiles could be drawn')", 'true'],
    ['the six words are listed for an older report', "...(anyRouted ? STRUCTURE_ROUTES : []),", "...STRUCTURE_ROUTES,"],
    ['zeros are left out', "...(anyRouted ? STRUCTURE_ROUTES : []),", "...STRUCTURE_ROUTES.filter((route) => (tally.get(route) ?? 0) > 0),"],
    ['a record with no Chemical Structure record is routed', "if (!prediction) return 'NO_CHEMICAL_STRUCTURE_RECORD';", "if (!prediction) return 'SKIP';"],
    ['an older Tier A is Bypassed', "if (prediction.tractability_tier === LEGACY_TIER_A) return 'LEGACY_TIER_A';", "if (prediction.tractability_tier === LEGACY_TIER_A) return 'LEGACY_BYPASSED';"],
    ['an unrouted record is counted routed', "const unrouted = LEGACY_GROUPS.reduce((sum, id) => sum + (tally.get(id) ?? 0), 0);", 'const unrouted = 0;'],
    ['a prototype key is a filter', "Object.prototype.hasOwnProperty.call(GROUP_WORDS, id)", '(id in GROUP_WORDS)'],
    ['a filter matches anything', "return group !== null && routeGroupOf(bgc) === group;", "return group === null || routeGroupOf(bgc) === group;"],
    ['an old word has an empty note', "const route = asRoute(routeFilterGroup(stage));\n  if (route === null || count > 0) return null;", "const route = asRoute(routeFilterGroup(stage)) ?? 'SKIP';"],
    ['a route that chooses clusters says a note of its own (T768)', "if (route === null || count > 0) return null;", "if (route === null) return null;"],
    ['Needs review points to a table', "return route === 'REVIEW' ? null : NO_STRUCTURE_WHY[route];", "return NO_STRUCTURE_WHY[route];"],
    ['the note says the wrong route', "`No cluster of this dataset is ${ROUTE_WORDS[route]}.`", "`No cluster of this dataset is ${ROUTE_WORDS.SKIP}.`"],
    // --- T236 ---
    ['a record with no route gets evidence', "export function coreEvidence(prediction?: TierAStructurePrediction | null): CoreEvidenceView | null {\n  if (!prediction || recordedRoute(prediction) === null) return null;", "export function coreEvidence(prediction?: TierAStructurePrediction | null): CoreEvidenceView | null {\n  if (!prediction) return null;"],
    ['absent cores read as no core', "if (!Array.isArray(raw)) return { state: 'not_recorded' };\n  const rows = raw.filter(isObject)", "if (!Array.isArray(raw)) return { state: 'none' };\n  const rows = raw.filter(isObject)"],
    ['no core is an empty table', "return rows.length === 0 ? { state: 'none' } : { state: 'rows', rows };", "return { state: 'rows', rows };"],
    ['absent analog hit reads as none', "const raw: unknown = prediction.analog_hit;\n  if (!Array.isArray(raw)) return { state: 'not_recorded' };", "const raw: unknown = prediction.analog_hit;\n  if (!Array.isArray(raw)) return { state: 'none' };"],
    ['absent hint reads as none', "const raw: unknown = prediction.hint_smiles;\n  if (!Array.isArray(raw)) return { state: 'not_recorded' };", "const raw: unknown = prediction.hint_smiles;\n  if (!Array.isArray(raw)) return { state: 'none' };"],
    ['a core takes the route of the cluster', "const route = asRoute(raw.structure_route);\n  const reasons = asReasons(raw.route_reasons);", "const route = recordedRoute(prediction);\n  const reasons = asReasons(raw.route_reasons);"],
    ['the producer\'s agreement flag is ignored', "if (agree === true) return 'agree';", "if (antismash === funbgcex) return 'agree';"],
    ['one tool counting is no count', "return (antismash === null) !== (funbgcex === null) ? 'one_source' : 'none';", "return 'none';"],
    ['an unknown integrity flag is worded', "word: flag !== null && Object.prototype.hasOwnProperty.call(INTEGRITY_WORDS, flag) ? INTEGRITY_WORDS[flag] : 'Not recorded',", "word: flag !== null ? (INTEGRITY_WORDS[flag] ?? 'Passed') : 'Not recorded',"],
    ['a core is decided by its first listed reason', "return reasons.find((reason) => explainsRoute(reason, route)) ?? reasons[0];", "return reasons[0];"],
    ['a core with no route has no deciding reason', "if (route === null) return reasons[0];", "if (route === null) return null;"],
    ['a protein with one route lists it as a contribution', "contributions.length > 1", "contributions.length > 0"],
    ['a contribution\'s part is printed as the code', "`${CONTRIBUTION_PARTS[c.part] ?? c.part}:", "`${c.part}:"],
    ['a left-out core is not told', "leftOut: reasons.some((reason) => reason.code === 'excluded_from_roll_up'),", "leftOut: false,"],
    ['a core with no route is worded Skipped', "word: route === null ? NO_ROUTE_WORD : ROUTE_WORDS[route],", "word: route === null ? ROUTE_WORDS.SKIP : ROUTE_WORDS[route],"],
    ['the calls of every domain are the core\'s', ".filter((domain) => domain.locus_tag === locusTag)", ".filter(() => true)"],
    ['a missing confidence is zero', "confidence: finiteNumber(call.confidence),", "confidence: finiteNumber(call.confidence) ?? 0,"],
    ['an incomplete call is kept', ".filter((call) => call.tool !== '' && call.substrate !== ''),", ".filter(() => true),"],
    ['an Assembled cluster is told its core has no structure', "route === null || route === 'A_ASSEMBLE' || nonEmptyString", "route === null || nonEmptyString"],
    ['a stored SMILES does not stop the Assembled-core sentence', "route === 'A_ASSEMBLE' || nonEmptyString(prediction.predicted_structure_smiles) !== null) return [];", "route === 'A_ASSEMBLE') return [];"],
    ['every core is an Assembled core', ".filter((core) => asRoute(core.structure_route) === 'A_ASSEMBLE')", ".filter(() => true)"],
    ['the Assembled-core sentence is always plural', "locusTags.length === 1 ? 'core' : 'cores'", "'cores'"],
    ['a FunBGCs score is a percent', "basis === 'knownclusterblast_cluster_similarity' ? '%' : ''", "'%'"],
    ['a missing similarity is zero', "const similarity = finiteNumber(hit.similarity);", "const similarity = finiteNumber(hit.similarity) ?? 0;"],
    ['an unknown source is called MIBiG', "(ANALOG_SOURCE_WORDS[source] ?? source)", "(ANALOG_SOURCE_WORDS[source] ?? 'MIBiG KnownClusterBlast')"],
    ['a number with no basis is silent', "basis === null ? 'basis not recorded' :", "basis === null ? null :"],
    ['a hint with no SMILES is a hint', "if (smiles === null) return null;", "if (smiles === null && false) return null;"],
    ['hints that repeat one structure are listed twice', "if (known) known.candidateClusters.push(...group.candidateClusters);", "if (false) known.candidateClusters.push(...group.candidateClusters);"],
    ['hints are grouped whatever their structure', "    group.smiles,\n    group.polymer,", "    group.polymer,"],
    ['a hint is a fragment when its SMILES has a star', "completeness: status === 'partial' ? 'fragment' :", "completeness: status === 'partial' || smiles.includes('*') ? 'fragment' :"],
    ['a fragment is whole', "completeness: status === 'partial' ? 'fragment' : status === 'complete' ? 'whole' : 'unchecked',", "completeness: status === 'partial' ? 'whole' : status === 'complete' ? 'fragment' : 'unchecked',"],
    ['a whole hint carries a fragment reason', "completenessReason: status === 'partial' ? nonEmptyString(completeness.reason) : null,", "completenessReason: nonEmptyString(completeness.reason),"],
    ['the same withheld reason is said once per consumer', "withheldReasons: [...new Set(consumers.map((consumer) => nonEmptyString(withheld[consumer])).filter((r): r is string => r !== null))],", "withheldReasons: consumers.map((consumer) => nonEmptyString(withheld[consumer])).filter((r): r is string => r !== null),"],
    ['the withheld consumers are the keys', "consumers.map((consumer) => WITHHELD_CONSUMER_WORDS[consumer] ?? consumer)", "consumers"],
    // --- T245 ---
    ['a report before T245 is said to record drawings', "if (!Object.prototype.hasOwnProperty.call(hint, 'svg')) return { state: 'not_recorded' };", "if (!Object.prototype.hasOwnProperty.call(hint, 'svg') && false) return { state: 'not_recorded' };"],
    ['a null drawing reads as not recorded', "if (file === null) return { state: 'none', reason: null };", "if (file === null) return { state: 'not_recorded' };"],
    ['a recorded file is drawn without its markup', "if (markup === null || !/^\\s*<svg[\\s>]/.test(markup)) return { state: 'not_found', file };", "if (markup === null) return { state: 'not_found', file };"],
    ['any markup is drawn', "if (markup === null || !/^\\s*<svg[\\s>]/.test(markup)) return { state: 'not_found', file };", "if (false) return { state: 'not_found', file };"],
    ['the drawer is guessed', "drawnBy: nonEmptyString(hint.svg_method) };", "drawnBy: nonEmptyString(hint.svg_method) ?? 'upstream:pikachu-chem@1.1.6' };"],
    ['the drawing is left out of the grouping', "    group.method,\n    group.drawing,\n", "    group.method,\n"],
    ['a drawn report is said to be text', "drawingsRecorded: groups.some((group) => group.drawing.state !== 'not_recorded') };", "drawingsRecorded: false };"],
    ['an older report is said to be drawn', "drawingsRecorded: groups.some((group) => group.drawing.state !== 'not_recorded') };", "drawingsRecorded: true };"],
    ['the drawing\'s name drops "not a prediction"', "return `${HINT_TITLE}. Drawn by PIKAChU from the SMILES ${group.smiles}${fragment}.`;", "return `Drawn by PIKAChU from the SMILES ${group.smiles}${fragment}.`;"],
    ['a fragment\'s drawing is named whole', "group.completeness === 'fragment'\n      ? group.wildcardAtoms", "group.completeness === 'whole'\n      ? group.wildcardAtoms"],
    ['one wildcard atom is plural', "group.wildcardAtoms === 1 ? 'atom' : 'atoms'}, drawn as *`", "'atoms'}, drawn as *`"],
    ['the cluster\'s deciding reason is the first listed', "return { deciding: decidingReason(prediction), all: asReasons(prediction.route_reasons) };", "return { deciding: asReasons(prediction.route_reasons)[0] ?? null, all: asReasons(prediction.route_reasons) };"],
    ['the cluster\'s reasons are reordered', "all: asReasons(prediction.route_reasons) };", "all: asReasons(prediction.route_reasons).reverse() };"],
    ['every reason is the deciding one', "a !== null && b !== null && reasonKey(a) === reasonKey(b)", "a !== null && b !== null"],
    ['a KS subtype is guessed', "ksSubtype: nonEmptyString(raw.ks_subtype),", "ksSubtype: nonEmptyString(raw.ks_subtype) ?? 'Iterative-KS',"],
    ['zero modules is no count', "Number.isInteger(value) && value >= 0 ? value : null", "Number.isInteger(value) && value > 0 ? value : null"],
    ['a mapped key is read from the prototype', "Object.prototype.hasOwnProperty.call(INTEGRITY_WORDS, flag)", "(flag in INTEGRITY_WORDS)"],
    // --- T244 ---
    ['a route that runs an engine is worded as one that runs none', "if (route === null || !isBypassedRecord(prediction)) return null;\n  return { word:", "if (route === null) return null;\n  return { word:"],
    ['an older report is given a route word', "if (route === null || !isBypassedRecord(prediction)) return null;\n  return { word:", "if (!isBypassedRecord(prediction)) return null;\n  return { word:"],
    ['the route code is printed', "return { word: ROUTE_WORDS[route], keepsModuleCalls:", "return { word: route, keepsModuleCalls:"],
    ['every route keeps the fused module\'s calls', "keepsModuleCalls: route === 'B_HOMOLOGY' }", "keepsModuleCalls: true }"],
    ['no route keeps the fused module\'s calls', "keepsModuleCalls: route === 'B_HOMOLOGY' }", "keepsModuleCalls: false }"],
    ['a routed RiPP is told by its status text', "if (route !== null) return route === 'A_PARTIAL' && nonEmptyString(prediction.metadata?.ripp_hunter_method) !== null;", "if (route !== null && false) return false;"],
    ['any route runs the hunter', "return route === 'A_PARTIAL' && nonEmptyString(prediction.metadata?.ripp_hunter_method) !== null;", "return nonEmptyString(prediction.metadata?.ripp_hunter_method) !== null;"],
    ['a blank hunter method counts', "nonEmptyString(prediction.metadata?.ripp_hunter_method) !== null;", "prediction.metadata?.ripp_hunter_method !== undefined;"],
    ['the hunter method is not read', "nonEmptyString(prediction.metadata?.ripp_hunter_method) !== null;", "false;"],
    ['an older report\'s family is not read', "    prediction.raichu_details?.ripp_family_hypothesis ||\n", ''],
    ['an older report\'s status is not read', "      prediction.status?.includes('RiPP') ||\n", ''],
    ['an older report\'s class is not read', "      prediction.consensus_class?.toLowerCase().includes('ripp'),", "      false,"],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`fails when ${name}`, async () => {
      const mutant = await load(from, to);
      let noticed;
      try {
        noticed = battery(mutant).length > 0;
      } catch {
        noticed = true; // a mutant that breaks the battery's own reads (a null where a reason was expected) is noticed too
      }
      assert.ok(noticed, `the battery did not notice: ${name}`);
    });
  }
});
