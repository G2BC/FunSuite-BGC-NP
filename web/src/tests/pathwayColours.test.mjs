// T773 (the user's agreement of 2026-11-10): the chemical-space scatter colours a point by the NP-Classifier pathway its record holds, and its legend lists the colours the plot draws.
// `utils/pathwayColours.ts` is the one place: the table of NP-Classifier's seven pathways, the colour of a record with several pathways and of one with none, the legend of a set of
// points and the words of the hover card. Read here without a browser, over the REAL pathways of the records kept for the other tests, and then with mutants of its source.
//
// The names: NP-Classifier's own pathway list is the `Pathway` object of `Classifier/dict/index_v1.json` of mwang87/NP-Classifier at the commit the package pins (78e52f1, MIT), seven names in
// the plural. A unit test must not read `third_party/`, so the seven are written here with that origin; they are also the pathways of every real record below (NP-Classifier answers
// no other name), and `src/funsuite_bgc_np/npclassifier.py` joins a multi-pathway answer with "; " (`NPClassifierResult.join`), which is what the real record "Alkaloids; Amino acids
// and Peptides" of BGC_015_NC_007196.1 (A. fumigatus Af293) shows.
//
// The colours: the point's fill is one hex in both themes, so each must hold 3:1 (SC 1.4.11) against the scatter card's surface in the light theme and in the dark theme. The card is
// `bg-white/95 dark:bg-dark-900/90` over the page (`bg-slate-50 dark:bg-dark-950`); the test computes the ratio on the card as composited and on each surface under it. The pairs are
// separated by the OKLab distance the data-viz skill's validator uses (Delta E x100; normal vision and the Machado et al. 2009 protan/deutan simulation at severity 1): the first four
// pathways, those of nearly every fungal BGC, hold the validator's all-pairs gates (normal vision >= 15, colour-blind >= 8); the rest are held to the floors below, and the hover card, the
// accessible name and the legend carry the name whatever the colour.
import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as colours from '../utils/pathwayColours.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const webSrc = path.join(here, '..');

/** NP-Classifier's `Pathway` list (index_v1.json, mwang87/NP-Classifier 78e52f1), in the order the file gives it. */
const NP_CLASSIFIER_PATHWAY_LIST = ['Alkaloids', 'Amino acids and Peptides', 'Carbohydrates', 'Fatty acids', 'Polyketides', 'Shikimates and Phenylpropanoids', 'Terpenoids'];

// ------------------------------------------------------------------------------------------------------------------------------
// Colour arithmetic: WCAG contrast and the validator's OKLab Delta E (x100), unsimulated and under protan / deutan
// ------------------------------------------------------------------------------------------------------------------------------
const toLinear = (c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
const linOf = (hex) => [1, 3, 5].map((i) => toLinear(parseInt(hex.slice(i, i + 2), 16) / 255));
const luminance = ([r, g, b]) => 0.2126 * r + 0.7152 * g + 0.0722 * b;
const ratio = (a, b) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};
const compose = (top, alpha, under) => top.map((v, i) => v * alpha + under[i] * (1 - alpha));
const oklab = ([r, g, b]) => {
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  return [0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s, 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s];
};
const MACHADO = {
  protan: [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]],
  deutan: [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.01182, 0.04294, 0.968881]],
};
const simulate = (lin, kind) => MACHADO[kind].map((row) => Math.max(0, Math.min(1, row[0] * lin[0] + row[1] * lin[1] + row[2] * lin[2])));
const deltaE = (a, b, kind) => {
  const x = oklab(kind ? simulate(linOf(a), kind) : linOf(a));
  const y = oklab(kind ? simulate(linOf(b), kind) : linOf(b));
  return 100 * Math.hypot(x[0] - y[0], x[1] - y[1], x[2] - y[2]);
};

const config = fs.readFileSync(path.join(webSrc, '..', 'tailwind.config.js'), 'utf-8');
const darkToken = (n) => {
  const m = new RegExp(`${n}: '(#[0-9a-fA-F]{6})'`).exec(config);
  assert.ok(m, `dark-${n} in tailwind.config.js`);
  return m[1].toLowerCase();
};
const SLATE_50 = '#f8fafc'; // Tailwind's slate-50, the page behind the card in the light theme (`bg-slate-50`, App.tsx)
const SURFACES = (() => {
  const light = { white: linOf('#ffffff'), 'slate-50': linOf(SLATE_50) };
  const dark = { 'dark-950': linOf(darkToken(950)), 'dark-900': linOf(darkToken(900)) };
  // the card as the browser composites it: `bg-white/95` over the page, `dark:bg-dark-900/90` over the page
  light.card = compose(linOf('#ffffff'), 0.95, light['slate-50']);
  dark.card = compose(dark['dark-900'], 0.9, dark['dark-950']);
  return { light, dark };
})();

/** What the table must satisfy, as a list of what is wrong (empty = fine); run on the real module and on every mutant. */
function colourProblems(m) {
  const wrong = [];
  const entries = [...m.NP_CLASSIFIER_PATHWAYS.map((p) => [p.name, p.colour]), ['Several pathways', m.SEVERAL_PATHWAYS.colour], ['No NP-Classifier pathway', m.NO_PATHWAY.colour]];
  const hexes = entries.map(([, hex]) => hex);
  if (!hexes.every((h) => /^#[0-9a-f]{6}$/.test(h))) wrong.push('a colour is not a lower-case #rrggbb hex');
  if (new Set(hexes).size !== hexes.length) wrong.push('two entries share a colour');
  for (const [name, hex] of entries) {
    for (const [theme, surfaces] of Object.entries(SURFACES)) {
      for (const [surface, rgb] of Object.entries(surfaces)) {
        const r = ratio(linOf(hex), rgb);
        if (r < 3) wrong.push(`${name} ${hex} holds ${r.toFixed(2)}:1 on the ${theme} ${surface} (3:1 needed)`);
      }
    }
  }
  const pairs = (list) => list.flatMap((a, i) => list.slice(i + 1).map((b) => [a, b]));
  const worst = (list, kind) => Math.min(...pairs(list).map(([a, b]) => deltaE(a, b, kind)));
  const firstFour = hexes.slice(0, 4);
  if (worst(firstFour) < 15) wrong.push(`the first four are ${worst(firstFour).toFixed(1)} apart for normal vision (the validator's all-pairs floor is 15)`);
  for (const kind of ['protan', 'deutan']) if (worst(firstFour, kind) < 8) wrong.push(`the first four are ${worst(firstFour, kind).toFixed(1)} apart under ${kind} (target 8)`);
  if (worst(hexes) < 10) wrong.push(`two of the nine colours are ${worst(hexes).toFixed(1)} apart for normal vision (floor 10)`);
  for (const kind of ['protan', 'deutan']) if (worst(hexes, kind) < 5) wrong.push(`two of the nine colours are ${worst(hexes, kind).toFixed(1)} apart under ${kind} (floor 5)`);
  // the neutral colour is a grey: the chroma the validator calls "reads as gray" (OKLCH C under 0.10), and no other entry is
  const chroma = (hex) => Math.hypot(...oklab(linOf(hex)).slice(1));
  if (chroma(m.NO_PATHWAY.colour) >= 0.1) wrong.push('the neutral colour is not neutral');
  for (const [name, hex] of entries.slice(0, -1)) if (chroma(hex) < 0.1) wrong.push(`${name} reads as grey (chroma ${chroma(hex).toFixed(2)})`);
  return wrong;
}

/** The names the table holds against NP-Classifier's list. */
function nameProblems(m) {
  const wrong = [];
  const names = m.NP_CLASSIFIER_PATHWAYS.map((p) => p.name);
  if ([...names].sort().join('|') !== [...NP_CLASSIFIER_PATHWAY_LIST].sort().join('|')) wrong.push(`the table names ${names.join(', ')}; NP-Classifier's pathways are ${NP_CLASSIFIER_PATHWAY_LIST.join(', ')}`);
  return wrong;
}

// ------------------------------------------------------------------------------------------------------------------------------
// Real pathways: every `npclassifier_pathway` of the records kept for the other tests (cut-down real trees of SSB001884.1, A. fumigatus Af293 and others)
// ------------------------------------------------------------------------------------------------------------------------------
function recordedPathways() {
  const found = new Map();
  const visit = (value, file) => {
    if (Array.isArray(value)) return value.forEach((v) => visit(v, file));
    if (value && typeof value === 'object') {
      for (const [k, v] of Object.entries(value)) {
        if (k === 'npclassifier_pathway' && typeof v === 'string' && v.trim() !== '') found.set(v, (found.get(v) ?? new Set()).add(file));
        else visit(v, file);
      }
    }
  };
  for (const file of fs.readdirSync(here).filter((n) => n.endsWith('.json'))) visit(JSON.parse(fs.readFileSync(path.join(here, file), 'utf-8')), file);
  return found;
}

describe('the table is NP-Classifier\'s seven pathways, each with a colour that reads on the card in both themes (T773)', () => {
  it('names the seven pathways NP-Classifier writes, in the plural, and nothing else', () => {
    assert.deepStrictEqual(nameProblems(colours), []);
    assert.strictEqual(colours.NP_CLASSIFIER_PATHWAYS.length, 7);
  });

  it('every pathway a real record holds is a name of the table, or several of them joined by the producer\'s separator', () => {
    const real = recordedPathways();
    assert.ok(real.size >= 5, `the real records hold several pathways: ${[...real.keys()].join(' | ')}`);
    const known = new Set(NP_CLASSIFIER_PATHWAY_LIST);
    for (const [recordedValue, files] of real) {
      for (const part of recordedValue.split('; ')) assert.ok(known.has(part), `${part} (${[...files].join(', ')}) is not an NP-Classifier pathway`);
    }
    // the producer\'s own joined scalar: a real record with two pathways (BGC_015_NC_007196.1 of Af293), the case the helper must take as ONE colour
    assert.ok(real.has('Alkaloids; Amino acids and Peptides'), 'a real record with several pathways');
    assert.ok([...real.keys()].some((v) => !v.includes(';')), 'and real records with one');
  });

  it('colours: nine distinct colours, each at 3:1 or more on the card and under it in both themes; the first four hold the validator\'s all-pairs gates', () => {
    assert.deepStrictEqual(colourProblems(colours), []);
  });

  it('prints the measured ratios for the record (run with --test-reporter=spec to read them)', () => {
    const entries = [...colours.NP_CLASSIFIER_PATHWAYS.map((p) => [p.name, p.colour]), ['Several pathways', colours.SEVERAL_PATHWAYS.colour], ['No NP-Classifier pathway', colours.NO_PATHWAY.colour]];
    const rows = entries.map(([name, hex]) => {
      const light = Math.min(...Object.values(SURFACES.light).map((s) => ratio(linOf(hex), s)));
      const dark = Math.min(...Object.values(SURFACES.dark).map((s) => ratio(linOf(hex), s)));
      return { name, hex, light: +light.toFixed(2), dark: +dark.toFixed(2) };
    });
    assert.ok(rows.every((r) => r.light >= 3 && r.dark >= 3), JSON.stringify(rows));
    if (process.env.PATHWAY_COLOURS_VERBOSE) console.log(JSON.stringify(rows, null, 1));
  });
});

describe('a pathway field becomes one colour and one legend name (T773)', () => {
  const view = colours.pathwayView;

  it('one known pathway takes its table colour and its own name', () => {
    const v = view('Terpenoids');
    assert.deepStrictEqual([v.kind, v.names, v.label, v.known], ['single', ['Terpenoids'], 'Terpenoids', true]);
    assert.strictEqual(v.colour, colours.NP_CLASSIFIER_PATHWAYS.find((p) => p.name === 'Terpenoids').colour);
  });

  it('several pathways, as the producer joins them, are ONE colour and are all kept for the hover card', () => {
    const v = view('Alkaloids; Amino acids and Peptides');
    assert.deepStrictEqual([v.kind, v.names, v.label, v.colour], ['several', ['Alkaloids', 'Amino acids and Peptides'], 'Several pathways', colours.SEVERAL_PATHWAYS.colour]);
    assert.notStrictEqual(v.colour, view('Alkaloids').colour);
    assert.notStrictEqual(v.colour, view('Amino acids and Peptides').colour);
    assert.strictEqual(view('Polyketides; Terpenoids').colour, v.colour, 'any two pathways: the same one colour');
  });

  it('no pathway (absent, null, empty, blank, separators only) is the neutral colour, named "No NP-Classifier pathway"; it is never the consensus class and never "Other"', () => {
    for (const none of [null, undefined, '', '   ', ' ; ']) {
      const v = view(none);
      assert.deepStrictEqual([v.kind, v.names, v.label, v.colour, v.known], ['none', [], 'No NP-Classifier pathway', colours.NO_PATHWAY.colour, false], JSON.stringify(none));
    }
    assert.strictEqual(colours.NO_PATHWAY.label, 'No NP-Classifier pathway');
    assert.ok(!colours.NP_CLASSIFIER_PATHWAYS.some((p) => /other/i.test(p.name)));
  });

  it('a name the table does not know is printed as recorded and drawn neutral, never matched to the nearest pathway', () => {
    for (const unknown of ['Quinones', 'Terpenoid', 'terpenoids', 'Polyketide']) {
      const v = view(unknown);
      assert.deepStrictEqual([v.kind, v.names, v.label, v.colour, v.known], ['single', [unknown], unknown, colours.NO_PATHWAY.colour, false], unknown);
    }
  });

  it('surrounding blanks and a trailing separator are not part of a name', () => {
    assert.strictEqual(view('  Terpenoids ').label, 'Terpenoids');
    assert.strictEqual(view('Terpenoids;').kind, 'single');
    assert.strictEqual(view('Terpenoids; ').label, 'Terpenoids');
  });

  it('the hover card\'s line is the recorded pathway, the recorded pathways, or "none recorded"', () => {
    assert.strictEqual(colours.pathwayLine(view('Terpenoids')), 'Pathway: Terpenoids');
    assert.strictEqual(colours.pathwayLine(view('Alkaloids; Amino acids and Peptides')), 'Pathways: Alkaloids; Amino acids and Peptides');
    assert.strictEqual(colours.pathwayLine(view(null)), 'Pathway: none recorded');
    assert.strictEqual(colours.pathwayLine(view('Quinones')), 'Pathway: Quinones');
  });
});

describe('the legend names the colours the plot draws and no other (T773)', () => {
  const views = (...fields) => fields.map((f) => colours.pathwayView(f));
  const labels = (list) => list.map((e) => e.label);

  it('lists only the keys some point has, once each, in the table\'s fixed order, whatever the order of the points', () => {
    // the pathways of the real records of SSB001884.1 (three compounds of Terpenoids), Af293 BGC_015 (two pathways) and BGC_045
    const legend = colours.pathwayLegend(views('Terpenoids', 'Terpenoids', 'Terpenoids', 'Alkaloids; Amino acids and Peptides', 'Amino acids and Peptides'));
    assert.deepStrictEqual(labels(legend), ['Amino acids and Peptides', 'Terpenoids', 'Several pathways']);
    assert.deepStrictEqual(labels(colours.pathwayLegend(views('Amino acids and Peptides', 'Alkaloids; Amino acids and Peptides', 'Terpenoids'))), labels(legend));
    for (const entry of legend) assert.ok(/^#[0-9a-f]{6}$/.test(entry.colour));
    assert.ok(!labels(legend).includes('Polyketides'), 'a pathway no point has is not listed');
  });

  it('each entry\'s colour is the colour its points are drawn in', () => {
    const points = views('Polyketides', 'Fatty acids', 'Alkaloids; Terpenoids', 'Quinones', null);
    const legend = colours.pathwayLegend(points);
    for (const point of points) assert.strictEqual(legend.find((e) => e.label === point.label)?.colour, point.colour, point.label);
  });

  it('puts the several-pathways entry after the table\'s, a name the table does not know after that, and the "No NP-Classifier pathway" entry last', () => {
    const legend = colours.pathwayLegend(views(null, 'Quinones', 'Alkaloids; Terpenoids', 'Carbohydrates', 'Lipids', 'Polyketides', 'Quinones'));
    assert.deepStrictEqual(labels(legend), ['Polyketides', 'Carbohydrates', 'Several pathways', 'Quinones', 'Lipids', 'No NP-Classifier pathway']);
    assert.strictEqual(legend.at(-1).colour, colours.NO_PATHWAY.colour);
  });

  it('has no neutral entry when every point has a pathway, and nothing at all for no point', () => {
    assert.ok(!labels(colours.pathwayLegend(views('Polyketides', 'Terpenoids'))).includes('No NP-Classifier pathway'));
    assert.deepStrictEqual(colours.pathwayLegend([]), []);
  });

  it('is not cut to four entries: all nine keys are listed when all nine are drawn', () => {
    const all = [...NP_CLASSIFIER_PATHWAY_LIST, 'Alkaloids; Terpenoids', null];
    assert.strictEqual(colours.pathwayLegend(views(...all)).length, 9);
  });
});

describe('mutants of utils/pathwayColours.ts are noticed', () => {
  const utils = path.join(webSrc, 'utils');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'pathway-colours-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const source = fs.readFileSync(path.join(utils, 'pathwayColours.ts'), 'utf-8');
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from}`);
    const file = path.join(dir, `pathway-mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const checks = (m) => {
    const wrong = [...nameProblems(m), ...colourProblems(m)];
    const v = (f) => m.pathwayView(f);
    const labels = (list) => list.map((e) => e.label);
    if (v('Terpenoids').colour !== m.NP_CLASSIFIER_PATHWAYS.find((p) => p.name === 'Terpenoids').colour) wrong.push('a known pathway takes its colour');
    if (v('Alkaloids; Amino acids and Peptides').kind !== 'several' || v('Alkaloids; Amino acids and Peptides').colour !== m.SEVERAL_PATHWAYS.colour) wrong.push('several pathways are one colour');
    if (v('Alkaloids; Amino acids and Peptides').names.length !== 2) wrong.push('the pathways are split on the producer\'s separator');
    if (v('Terpenoids;').kind !== 'single' || v(' ; ').kind !== 'none') wrong.push('an empty part is no pathway');
    if (v(null).kind !== 'none' || v(null).label !== 'No NP-Classifier pathway' || v(null).colour !== m.NO_PATHWAY.colour) wrong.push('no pathway is the neutral entry');
    const unknown = v('Quinones');
    if (unknown.label !== 'Quinones' || unknown.colour !== m.NO_PATHWAY.colour || unknown.known !== false) wrong.push('an unknown name is printed as recorded and drawn neutral');
    if (v('Terpenoid').colour !== m.NO_PATHWAY.colour || v('terpenoids').known !== false) wrong.push('a near name is not matched');
    const legend = m.pathwayLegend([v('Terpenoids'), v('Terpenoids'), v('Alkaloids; Terpenoids'), v('Amino acids and Peptides')]);
    if (labels(legend).join('|') !== 'Amino acids and Peptides|Terpenoids|Several pathways') wrong.push('the legend lists the drawn keys once, in the fixed order');
    const full = m.pathwayLegend([v(null), v('Quinones'), v('Alkaloids; Terpenoids'), v('Polyketides'), v('Quinones')]);
    if (labels(full).join('|') !== 'Polyketides|Several pathways|Quinones|No NP-Classifier pathway') wrong.push('several, then unknown names, then the neutral entry last');
    if (m.pathwayLegend([v('Polyketides')]).length !== 1) wrong.push('the neutral entry is listed only when drawn');
    if (m.pathwayLegend([]).length !== 0) wrong.push('an empty plot has an empty legend');
    if (m.pathwayLegend(NP_CLASSIFIER_PATHWAY_LIST.concat(['Alkaloids; Terpenoids', null]).map((f) => v(f))).length !== 9) wrong.push('the legend is not cut');
    if (m.pathwayLine(v('Alkaloids; Terpenoids')) !== 'Pathways: Alkaloids; Terpenoids') wrong.push('the hover card lists several pathways');
    if (m.pathwayLine(v('Terpenoids')) !== 'Pathway: Terpenoids') wrong.push('the hover card words one pathway');
    if (m.pathwayLine(v(null)) !== 'Pathway: none recorded') wrong.push('the hover card words none');
    return wrong;
  };
  const MUTANTS = [
    ['the legend lists every table entry', 'if (drawn.has(name)) entries.push', 'entries.push'],
    ['the legend leaves the several-pathways entry out', 'if (drawn.has(SEVERAL_PATHWAYS.label)) entries.push', 'if (false) entries.push'],
    ['the neutral entry is always listed', 'if (drawn.has(NO_PATHWAY.label)) entries.push', 'entries.push'],
    ['the legend leaves the unknown names out', 'for (const name of unknown) entries.push', 'for (const name of []) entries.push'],
    ['the legend lists an unknown name once for each point', 'if (view.kind === \'single\' && !view.known && !unknown.includes(view.label)) unknown.push', 'if (view.kind === \'single\' && !view.known) unknown.push'],
    ['the legend is cut to four entries', 'return entries;', 'return entries.slice(0, 4);'],
    ['an unknown name is drawn in the first pathway\'s colour', 'colour: colour ?? NO_PATHWAY.colour', 'colour: colour ?? NP_CLASSIFIER_PATHWAYS[0].colour'],
    ['an unknown name is listed as no pathway', 'return { kind: \'single\', names, label: names[0],', 'return { kind: \'single\', names, label: NO_PATHWAY.label,'],
    ['several pathways take the first one\'s colour', 'if (names.length > 1) return', 'if (names.length > 99) return'],
    ['the separator is not the producer\'s', "export const PATHWAY_SEPARATOR = ';';", "export const PATHWAY_SEPARATOR = '|';"],
    ['an empty part is a pathway', ".filter((n) => n !== '')", ''],
    ['a matching name is case-insensitive', 'COLOUR_OF.get(names[0])', 'COLOUR_OF.get(NP_CLASSIFIER_PATHWAYS.find((p) => p.name.toLowerCase() === names[0].toLowerCase())?.name ?? names[0])'],
    ['the hover card calls several pathways one', "view.kind === 'several' ? 'Pathways' : 'Pathway'", "'Pathway'"],
    ['the hover card says "Other" for none', "export const PATHWAY_NOT_RECORDED = 'none recorded';", "export const PATHWAY_NOT_RECORDED = 'Other';"],
    ['the hover card joins the pathways with a comma', "view.names.join('; ')", "view.names.join(', ')"],
    ['a pathway is misspelled in the singular', "name: 'Terpenoids'", "name: 'Terpenoid'"],
    ['two pathways share a colour', "{ name: 'Terpenoids', colour: '#19966e' }", "{ name: 'Terpenoids', colour: '#0d69f2' }"],
    ['a colour is too light for the card', "{ name: 'Carbohydrates', colour: '#cb6c6d' }", "{ name: 'Carbohydrates', colour: '#ffd54f' }"],
    ['a colour is too dark for the dark card', "{ name: 'Fatty acids', colour: '#9a76d4' }", "{ name: 'Fatty acids', colour: '#2b1b5e' }"],
    ['the several-pathways colour is the neutral one', "colour: '#8b8318' }", "colour: '#64748b' }"],
    ['the neutral colour is not a grey', "colour: '#64748b' } as const;\n\n/** How the hover", "colour: '#e11d48' } as const;\n\n/** How the hover"],
    ['the first two are close for a colour-blind reader', "{ name: 'Polyketides', colour: '#0d69f2' }", "{ name: 'Polyketides', colour: '#d4318c' }"],
  ];
  it('is clean when unmutated', async () => {
    assert.deepStrictEqual(checks(await load('export const PATHWAY_SEPARATOR', 'export const PATHWAY_SEPARATOR')), []);
  });
  for (const [name, from, to] of MUTANTS) {
    it(`fails when ${name}`, async () => {
      let wrong;
      try {
        wrong = checks(await load(from, to));
      } catch {
        wrong = ['the mutant does not run'];
      }
      assert.ok(wrong.length > 0, `no check noticed: ${name}`);
    });
  }
});
