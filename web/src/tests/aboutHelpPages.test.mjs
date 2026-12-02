// The About FunSuite-BGC-NP page and the How to Use page, RENDERED (Vite's own `ssrLoadModule` and `react-dom/server`, as `resistanceRender.test.mjs` does), and what a person reads on them.
//
// What it pins: (1) neither page shows a card, task or board-decision number, in any section of the How to Use page (each section is rendered open, one at a time), in the
// glossary or in the text that reaches a page through a helper (`annotationRecord`, `evidenceTier`, `hostContext`, `structureRoute`), and none of their tooltips, labels or
// alt texts does; (2) the About page has a row for every step of the catalogue, every row that has a reference links its DOI, and a row that has none says so; (3) the How to
// Use page describes the launcher, "Open a results folder" (a path on this machine, one sample or many, remembered until removed, a sample that cannot be loaded says why, only
// on a loopback address), the Progress page, the address, the bar and the view menu, the two dashboards, the other views of a sample, the seven views of a cluster, the exports and
// the keyboard, and names no page the app no longer has; the numbers it states are the code's. The mutants change the rendered text.
import { after, before, describe, it } from 'node:test';
import assert from 'node:assert';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { createServer } from 'vite';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { fullText, parseHtml } from './htmlReader.mjs';
import { STEPS } from '../utils/steps.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');

const FORBIDDEN = [
  [/\bT\d{2,4}[a-z]?\b/, 'a card or task number'],
  [/\bcards?\b/i, 'the word card'],
  [/\bboard decisions?\b/i, 'a board decision'],
  [/\bdecisions? \d+/i, 'a numbered decision'],
];
const SECTIONS = ['run', 'open', 'progress', 'place', 'dashboards', 'pages', 'bgc', 'exports', 'keyboard'];
/** Pages and parts of the app that no longer exist: the How to Use page names them only where it says where they went (the section on the address, the bar and the view menu). */
const RETIRED = [/BGC Explorer/, /BGC Visualizer/, /Discovery page/, /\bstep pages?\b/i, /\btab strip\b/i, /\bseven tabs\b/i, /\bInspect\b/, /\bthe Explorer\b/, /navigation tabs?/i];

/** The text a person reads, and the words of the attributes a screen reader or a tooltip reads. */
const readable = (html) => {
  const attributes = [...html.matchAll(/ (?:title|aria-label|alt|placeholder)="([^"]*)"/g)].map((m) => m[1]).join(' ');
  return `${fullText(parseHtml(html)).replace(/\s+/g, ' ')} ${attributes}`.replace(/&#x27;/g, "'").replace(/&quot;/g, '"').replace(/&amp;/g, '&');
};
/** What is wrong with a piece of readable text: empty when it names no card, task or decision. */
const numberFindings = (label, text) => FORBIDDEN.flatMap(([pattern, what]) => (pattern.test(text) ? [`${label} shows ${what} ("${pattern.exec(text)[0]}")`] : []));

describe('The About FunSuite-BGC-NP and How to Use pages, rendered', () => {
  let vite;
  let load;
  const render = async (file, name, props = {}) => {
    const mod = await load(file);
    return renderToStaticMarkup(React.createElement(mod[name], props));
  };
  /** The How to Use page with `section` open: a build of the page whose first open section is `section`, otherwise the page as it is. */
  const help = (section) => {
    globalThis.__helpSection = section;
    return render('pages/HelpPage.tsx', 'HelpPage');
  };

  before(async () => {
    const stub = {
      name: 'bgc-context-stub',
      enforce: 'pre',
      resolveId(source) {
        if (/\/context\/BgcDataContext$/.test(source)) return '\0bgc-context-stub';
        return null;
      },
      load(id) {
        if (id !== '\0bgc-context-stub') return null;
        return `export const useBgcData = () => ({});
export const EMPTY_REPORT = {};
export const BgcDataProvider = ({ children }) => children;`;
      },
    };
    // The page opens its first section by itself; the test opens each in turn by changing what the page starts from (the page is otherwise as written).
    const openSection = {
      name: 'help-open-section',
      enforce: 'pre',
      transform(code, id) {
        if (!/\/pages\/HelpPage\.tsx$/.test(id)) return null;
        const from = "useState<string>('run')";
        if (!code.includes(from)) throw new Error('the How to Use page no longer starts from its first section');
        return { code: code.replace(from, 'useState<string>(globalThis.__helpSection ?? \'run\')'), map: null };
      },
    };
    vite = await createServer({
      root: webRoot,
      configFile: false,
      plugins: [stub, openSection],
      appType: 'custom',
      logLevel: 'silent',
      server: { middlewareMode: true, hmr: false, watch: null },
      optimizeDeps: { noDiscovery: true },
      esbuild: { jsx: 'automatic' },
      css: { postcss: { plugins: [] } },
    });
    load = (file) => vite.ssrLoadModule(`/src/${file}`);
  });
  after(async () => {
    delete globalThis.__helpSection;
    await vite?.close();
  });

  it('shows no card, task or decision number on the About page', async () => {
    const html = await render('pages/AboutPage.tsx', 'AboutPage');
    assert.deepStrictEqual(numberFindings('the About page', readable(html)), []);
  });

  it('shows no card, task or decision number in any section of the How to Use page, nor in its glossary', async () => {
    for (const section of SECTIONS) {
      const html = await help(section);
      assert.ok(html.includes('aria-expanded="true"'), `the ${section} section is open`);
      assert.deepStrictEqual(numberFindings(`the How to Use page, section ${section},`, readable(html)), []);
    }
  });

  it('is not defeated: a number in the rendered text is caught (the scan itself)', () => {
    for (const [text, what] of [
      ['Predicts the genes (T549).', 'a card or task number'],
      ['Open a card to see it.', 'the word card'],
      ['as the board decision says', 'a board decision'],
      ['kept by decision 73', 'a numbered decision'],
    ]) {
      const found = numberFindings('x', text);
      assert.ok(found.length === 1 && found[0].includes(what), `${JSON.stringify(text)} gives ${what}: ${JSON.stringify(found)}`);
    }
    assert.deepStrictEqual(numberFindings('x', 'A plain sentence about Steps 1 to 5 and T cells.'), []);
    // an attribute is read too
    assert.ok(numberFindings('x', readable('<button title="Card T123">ok</button>')).length >= 2);
  });

  it('is not defeated: a retired page named in a section is caught (the scan itself)', () => {
    for (const text of ['Open it in the BGC Explorer.', 'the BGC Visualizer opens', 'on the Discovery page', 'the Chemical Structure step page', 'the tab strip scrolls', 'a cluster has seven tabs', 'Inspect opens the cluster', 'in the Explorer, from the id', 'the navigation tabs']) {
      assert.ok(RETIRED.some((pattern) => pattern.test(text)), `${JSON.stringify(text)} names a retired page`);
    }
    assert.ok(!RETIRED.some((pattern) => pattern.test('Clusters, Compounds and Genes are views of a sample; a cluster has seven views.')));
  });

  it('names the page About FunSuite-BGC-NP and lists a row for every step of the catalogue, each reference as a DOI link', async () => {
    const html = await render('pages/AboutPage.tsx', 'AboutPage');
    const page = fullText(parseHtml(html)).replace(/\s+/g, ' ');
    assert.match(html, /<h1[^>]*>About FunSuite-BGC-NP<\/h1>/);
    assert.doesNotMatch(page, /About Pipeline|Pipeline Architecture/);
    // a card for every step, with the catalogue's badge and title
    for (const step of STEPS) {
      assert.ok(html.includes(`data-testid="about-step-${step.id}"`), `a card for ${step.id}`);
      assert.ok(page.includes(`Step ${step.order} ${step.title}`), `the badge and the title of ${step.title}`);
    }
    // the encyclopedia: a row for every step, and each reference is a DOI link or says it has none
    const rows = [...html.matchAll(/<tr class="hover:[^"]*">([\s\S]*?)<\/tr>/g)].map((m) => m[1]);
    assert.ok(rows.length >= 60, `the encyclopedia lists the tools (${rows.length})`);
    for (const step of STEPS) assert.ok(rows.some((row) => row.includes(`>Step ${step.order}<`)), `a tool of ${step.title}`);
    for (const row of rows) {
      const links = row.match(/href="https:\/\/doi\.org\/[^"]+"/g) ?? [];
      assert.ok(links.length === 1 || /FunSuite code; no upstream publication/.test(row), `a reference or the statement that there is none: ${row.slice(0, 120)}`);
      assert.match(row, />(wrapped|heuristic|not integrated)</);
    }
    // the tools Gene Prediction added, with their versions
    for (const [name, version] of [['geneML', '1.3.2'], ['Tiberius', 'v2.0.9'], ['Vipsania', '1.1.0'], ['ANNEVO', 'v2.3.2'], ['MetaEuk', '7-bba0d80'], ['miniprot', '0.18'], ['TSEBRA', '1.1.2.5']]) {
      const row = rows.find((r) => r.includes(`>${name}</div>`));
      assert.ok(row, `${name} is listed`);
      assert.ok(row.includes(`>${version}</div>`), `${name} shows its version ${version}`);
    }
    // a licence that limits use is on the row
    for (const name of ['ANNEVO', 'SignalP 6 (tool id signalp6)', 'ConTP 1.0.0 (annotator contp)', 'KofamScan (annotator kofamscan)']) {
      const row = rows.find((r) => r.includes(`>${name}</div>`));
      assert.ok(row && /data-testid="tool-licence-limit"/.test(row), `${name} shows the licence that limits its use`);
    }
    // the page never shows BGC-MAC (the web retired it) and never spells the placeholder product
    assert.doesNotMatch(page, /BGC-MAC/);
    assert.doesNotMatch(page, /hypothetical protein/);
  });

  it('draws the six step panels in one pattern: the chip, one subtitle, one paragraph, the Tools line and the Outputs line, every tool highlighted in its step\'s colour (T764)', async () => {
    const { STEP_TONES } = await load('utils/stepColors.ts');
    const html = await render('pages/AboutPage.tsx', 'AboutPage');
    const root = parseHtml(html);
    const panels = [];
    const find = (node, visit) => {
      visit(node);
      for (const child of node.children ?? []) find(child, visit);
    };
    find(root, (n) => {
      if (/^about-step-/.test(n.attrs?.['data-testid'] ?? '') && !/^about-step-(kind|tools|outputs)$/.test(n.attrs['data-testid'])) panels.push(n);
    });
    assert.deepStrictEqual(panels.map((p) => p.attrs['data-testid']), STEPS.map((s) => `about-step-${s.id}`), 'a panel for every step, in the catalogue\'s order');
    const lengths = [];
    for (const [index, panel] of panels.entries()) {
      const step = STEPS[index];
      const classes = panel.attrs.class.split(/\s+/);
      assert.ok(classes.includes('h-full') && classes.includes('flex-col'), `${step.id}: the panel fills its row`);
      const kinds = [];
      const tools = [];
      const outputs = [];
      const strongs = [];
      const paragraphs = [];
      find(panel, (n) => {
        if (n.attrs?.['data-testid'] === 'about-step-kind') kinds.push(fullText(n));
        if (n.attrs?.['data-testid'] === 'about-step-tools') tools.push(n);
        if (n.attrs?.['data-testid'] === 'about-step-outputs') outputs.push(fullText(n));
        if (n.tag === 'strong') strongs.push(n);
      });
      // the body: the paragraphs that are direct text of the panel (the subtitle is the first <p> after the title)
      const body = panel.children.find((c) => c.tag === 'div' && /leading-relaxed/.test(c.attrs.class ?? ''));
      for (const c of body.children) if (c.tag === 'p') paragraphs.push(c);
      assert.deepStrictEqual(kinds, [step.id === 'gene-prediction' ? 'Opt-in' : 'Default'], `${step.id}: one chip, Opt-in for Gene Prediction and Default for the others`);
      assert.strictEqual(paragraphs.length, 1, `${step.id}: one paragraph`);
      assert.strictEqual(tools.length, 1, `${step.id}: one Tools line`);
      assert.strictEqual(outputs.length, 1, `${step.id}: one Outputs line`);
      assert.match(outputs[0], /^[A-Z][^()]*[a-z] \([A-Za-z0-9]+\)$/, `${step.id}: outputs in words, then the file type`);
      // every name of the Tools line and every tool of the paragraph is a <strong> in the colour of the step
      const toolStrongs = tools[0].children.filter((c) => c.tag === 'strong');
      assert.ok(toolStrongs.length >= 3, `${step.id}: the Tools line names its tools`);
      for (const strong of [...toolStrongs, ...strongs]) {
        assert.strictEqual(strong.attrs.class, STEP_TONES[step.id].strong, `${step.id}: ${fullText(strong)} is highlighted in the colour of its step`);
      }
      const lineText = fullText(tools[0]).replace(/\s+/g, ' ').replace(/ ([,.;])/g, '$1');
      assert.strictEqual(lineText.replace(/ \(opt-in\)/g, '').split(', ').length, toolStrongs.length, `${step.id}: every entry of the Tools line is highlighted`);
      const subtitle = fullText(panel.children.find((c) => c.tag === 'div' && c.children.some((x) => x.tag === 'p'))).replace(/\s+/g, ' ');
      lengths.push(fullText(paragraphs[0]).replace(/\s+/g, ' ').length + lineText.length + outputs[0].length + subtitle.length);
    }
    const sorted = [...lengths].sort((a, b) => a - b);
    const median = (sorted[2] + sorted[3]) / 2;
    for (const length of lengths) assert.ok(Math.abs(length - median) <= 0.15 * median + 20, `the six panels are of one size (${lengths.join(', ')})`);
    // the tools that opt in say so, and BGC Annotate is indigo, not grey
    const text = fullText(root).replace(/\s+/g, ' ');
    const tidy = text.replace(/ ([,.;])/g, '$1');
    assert.match(tidy, /EVidenceModeler \(opt-in\), minimap2 \(opt-in\), starfish/);
    assert.match(tidy, /CUPP \(opt-in\)/);
    assert.ok(STEP_TONES['bgc-annotate'].strong.includes('indigo') && !/slate/.test(STEP_TONES['bgc-annotate'].strong));
    // no leftovers of the older panels
    assert.doesNotMatch(text, /Structure Routing:|Classification of the Predicted Structure|Bioactivity: Not Yet Predicted|Not Yet Predicted/);
    assert.doesNotMatch(text, /\bnot yet\b|coming soon|will be (added|built|integrated)|under construction|\bplanned\b/i, 'the page promises nothing it does not do');
  });

  it("names the seven sections of a dashboard from the catalogue, each with its number, its title and what it shows, and the three ways to run the analysis", async () => {
    const { DASHBOARD_SECTIONS, sectionTone } = await load('utils/dashboardSections.ts');
    const html = await render('pages/AboutPage.tsx', 'AboutPage');
    const root = parseHtml(html);
    const cards = [];
    const find = (node, visit) => {
      visit(node);
      for (const child of node.children ?? []) find(child, visit);
    };
    find(root, (n) => {
      if (/^about-section-/.test(n.attrs?.['data-testid'] ?? '')) cards.push(n);
    });
    assert.deepStrictEqual(
      cards.map((c) => c.attrs['data-testid']),
      DASHBOARD_SECTIONS.map((s) => `about-section-${s.id}`),
      'a card for every section of a dashboard, in the order of the analysis',
    );
    const takes = new Set();
    for (const [index, card] of cards.entries()) {
      const section = DASHBOARD_SECTIONS[index];
      const badges = [];
      const headings = [];
      const paragraphs = [];
      find(card, (n) => {
        if (/\bdv-badge\b/.test(n.attrs?.class ?? '')) badges.push(fullText(n).trim());
        if (n.tag === 'h3') headings.push(fullText(n).trim());
        if (n.tag === 'p') paragraphs.push(fullText(n).replace(/\s+/g, ' ').trim());
      });
      assert.deepStrictEqual(badges, [String(section.number)], `${section.id}: its number is in the badge every dashboard uses`);
      assert.deepStrictEqual(headings, [section.title], `${section.id}: the catalogue's title, spelled nowhere else`);
      assert.strictEqual(paragraphs.length, 1, `${section.id}: one sentence of what it shows`);
      assert.ok(paragraphs[0].length >= 80, `${section.id}: the sentence says what the section holds`);
      assert.ok(!takes.has(paragraphs[0]), `${section.id}: its own sentence, not a neighbour's`);
      takes.add(paragraphs[0]);
      // the card carries the section's own two colours, as a dashboard section does: no hue is spelled on the page
      const tone = sectionTone(section.id);
      const style = card.attrs.style ?? '';
      assert.ok(style.includes(`--dv-sec:${tone.fill}`) || style.includes(`--dv-sec: ${tone.fill}`), `${section.id}: the badge's fill is the section's`);
      assert.ok(style.includes(`--dv-bar:${tone.bar}`) || style.includes(`--dv-bar: ${tone.bar}`), `${section.id}: the bar tone is the section's`);
    }
    const text = fullText(root).replace(/\s+/g, ' ');
    // the seven are named as sections of a page, with the one step that answers two of them
    assert.match(text, /seven numbered sections/);
    assert.match(text, /A section with nothing to show is not drawn/);
    // the three ways to run the same analysis
    for (const piece of ['command line', 'Snakemake workflow', 'bioactivities, pharmacokinetics and ADMET']) {
      assert.ok(text.includes(piece), `the page says the analysis runs from the ${piece}`);
    }
    // Starship mode: what it takes and what it changes
    for (const piece of ['1,192,580 bp', 'Starbase', 'never a Starship call', 'intact, disrupted, truncated or remnant', 'BiG-SCAPE is never run', 'No cluster is a complete result']) {
      assert.ok(text.includes(piece), `the Starship section states ${piece}`);
    }
    assert.doesNotMatch(text, /whole genome is accepted|a Starship is a cluster/);
  });

  it('describes the launcher, the results folder, the Progress page, the result pages, the tabs of a cluster, the exports and the keyboard', async () => {
    const run = fullText(parseHtml(await help('run'))).replace(/\s+/g, ' ');
    for (const piece of ['.gbk', '.gbff', 'FASTA with its GFF3', 'Gene Prediction', 'antiSMASH is mandatory', 'CASSIS needs the anchor gene IDs', 'DeepTMHMM2', 'HIT-EC', 'ConTP', 'PARAS', 'CHAMOIS', 'Deep-PK', 'never inferred', 'No thresholds', 'funsuite setup', 'pre-flight']) {
      assert.ok(run.includes(piece), `the launcher section mentions ${piece}`);
    }
    const open = fullText(parseHtml(await help('open'))).replace(/\s+/g, ' ');
    for (const piece of ['Open a results folder', 'path of a folder on this machine', 'One sample or many', 'Starship and whole-genome results alike', 'only inside that sample', 'Remembered until removed', 'Remove', 'missing', 'cannot be loaded says why', 'is not loaded', 'loopback', '--host 0.0.0.0']) {
      assert.ok(open.includes(piece), `the results-folder section mentions ${piece}`);
    }
    const progress = fullText(parseHtml(await help('progress'))).replace(/\s+/g, ' ');
    for (const piece of ['Cancel Job', 'Autoscroll', 'View Results', 'Download .zip', 'complete, degraded or failed']) assert.ok(progress.includes(piece), `the Progress section mentions ${piece}`);
    const place = fullText(parseHtml(await help('place'))).replace(/\s+/g, ' ');
    for (const piece of ['#/s/<sample>/<cluster or all>/<view>', 'all for the whole sample', 'Back and Forward', 'The bar', 'Whole genome', 'Whole Starship', 'sample picker', 'cluster picker', 'The view menu', 'More', 'Dashboard and Clusters', 'Compounds (only when some cluster holds a structure to draw)', 'GCF Network (only when the report holds gene cluster families)', 'Dashboard and Genes', 'Starship Machinery', 'MIBiG & FunBGCs Synteny', 'opens the dashboard with one line that says why', 'Addresses of earlier versions', 'Pages with no sample']) {
      assert.ok(place.includes(piece), `the section on the address, the bar and the view menu mentions ${piece}`);
    }
    const dashboards = fullText(parseHtml(await help('dashboards'))).replace(/\s+/g, ' ');
    for (const piece of ['numbered sections', 'chips', 'summarizes and does not list', 'only when the result has records for it', 'never drawn as a zero', 'Files', "A genome's sections, 2 to 7", 'Gene Annotation', 'BGC Prediction', 'BGC Annotation', 'Chemical Structures', 'Chemical Classification', 'Bioactivities, Pharmacokinetics and ADMET', 'map of the element', 'sections 4 to 7', 'one mark', 'dashed break', 'logarithmic', 'grades as supported', 'release gate', 'absence of a match is not evidence of novelty']) {
      assert.ok(dashboards.includes(piece), `the section on the dashboards mentions ${piece}`);
    }
    const pages = fullText(parseHtml(await help('pages'))).replace(/\s+/g, ' ');
    for (const piece of ['Clusters (a genome)', 'fifty rows a page', 'Overview', 'Annotation', 'Chemistry', 'Compounds (a genome)', 'chemical-space plot', 'Genes (a Starship)', 'a hundred a page', 'GCF Network', 'Gene Prediction']) assert.ok(pages.includes(piece), `the other views section mentions ${piece}`);
    const bgc = fullText(parseHtml(await help('bgc'))).replace(/\s+/g, ' ');
    for (const piece of ['seven views', 'Step 1: BGC Mining', 'Step 2: BGC Annotate', 'Step 3: Chemical Structure', 'Step 4: Chemical Classification', 'Step 5: Bioactivity & Properties', 'Starship Machinery', 'MIBiG & FunBGCs Synteny', 'Structure Routes:', 'online service, not reproducible']) {
      assert.ok(bgc.includes(piece), `the cluster section mentions ${piece}`);
    }
    const exports = fullText(parseHtml(await help('exports'))).replace(/\s+/g, ' ');
    for (const piece of ['300 DPI', 'h_final_output/', 'funsuite export', 'manifest', 'Files', 'Clusters', 'Genes']) assert.ok(exports.includes(piece), `the exports section mentions ${piece}`);
    const keys = fullText(parseHtml(await help('keyboard'))).replace(/\s+/g, ' ');
    for (const piece of ['Escape', 'Tab', 'sun / moon', '320 px', 'More', 'picker', 'section chip']) assert.ok(keys.includes(piece), `the keyboard section mentions ${piece}`);
  });

  it('names no page the app no longer has, except where it says where those pages went', async () => {
    for (const section of SECTIONS.filter((id) => id !== 'place')) {
      const text = fullText(parseHtml(await help(section))).replace(/\s+/g, ' ');
      for (const pattern of RETIRED) assert.doesNotMatch(text, pattern, `the ${section} section names a page the app no longer has (${pattern})`);
    }
    const place = fullText(parseHtml(await help('place'))).replace(/\s+/g, ' ');
    assert.match(place, /The old pages \(the BGC Explorer, one page for each step, the Discovery page, a cluster's tabs\) are views now/);
    const about = fullText(parseHtml(await render('pages/AboutPage.tsx', 'AboutPage'))).replace(/\s+/g, ' ');
    for (const pattern of [/BGC Explorer/, /BGC Visualizer/, /\bstep page\b/i, /Annotate page/]) assert.doesNotMatch(about, pattern, `the About page names a page the app no longer has (${pattern})`);
  });

  it('states the numbers the code holds: the rows of a page of clusters, the genes of a page of the Genes view and the clusters of a gene map', async () => {
    const { CLUSTER_PAGE_SIZE } = await load('utils/clusterTable.ts');
    const { GENES_PAGE_SIZE } = await load('utils/starshipGenes.ts');
    const { ATLAS_MAX_CLUSTERS } = await load('utils/genomeBgcPrediction.ts');
    const words = new Map([[50, 'fifty'], [100, 'a hundred']]);
    const pages = fullText(parseHtml(await help('pages'))).replace(/\s+/g, ' ');
    assert.ok(pages.includes(`${words.get(CLUSTER_PAGE_SIZE)} rows a page`), `the Clusters view has ${CLUSTER_PAGE_SIZE} rows a page`);
    assert.ok(pages.includes(`${words.get(GENES_PAGE_SIZE)} a page`), `the Genes view has ${GENES_PAGE_SIZE} genes a page`);
    const dashboards = fullText(parseHtml(await help('dashboards'))).replace(/\s+/g, ' ');
    assert.ok(dashboards.includes(`up to ${ATLAS_MAX_CLUSTERS} clusters`), `the gene map of every cluster is drawn up to ${ATLAS_MAX_CLUSTERS} clusters`);
  });

  it('draws the glossary from the helpers: tiers, levels, curated match, routes and host contexts', async () => {
    const html = await help('run');
    const glossary = (id) => {
      const at = html.indexOf(`data-testid="${id}"`);
      assert.ok(at >= 0, `the glossary entry ${id}`);
      return fullText(parseHtml(html.slice(html.lastIndexOf('<div', at), html.indexOf('</dl>', at) + 5))).replace(/\s+/g, ' ');
    };
    assert.match(glossary('help-evidence-tiers'), /multi_evidence[\s\S]*single_evidence[\s\S]*anchor_only/);
    assert.match(glossary('help-evidence-levels'), /E1 Characterized reference[\s\S]*E5 Nothing informative/);
    assert.match(glossary('help-curated-labels'), /S1 · Same cluster[\s\S]*S2 · Orthologous cluster[\s\S]*S3 · Related, partial[\s\S]*S4 · Weak/);
    assert.match(glossary('help-structure-routes'), /Assembled[\s\S]*Partial[\s\S]*Homology analog[\s\S]*Class only[\s\S]*Needs review[\s\S]*Skipped/);
    assert.match(glossary('help-host-context'), /unknown Not declared \(default\)[\s\S]*plant Plant host[\s\S]*animal Animal host \(humans included\)[\s\S]*both Both plant and animal hosts/);
  });
});
