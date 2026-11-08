// T772a: the rules page, RENDERED (Vite's own `ssrLoadModule` and `react-dom/server`, as `aboutHelpPages.test.mjs` does) over the REAL document `docs/features_and_rules.md`
// read by the real reader, and over a hostile one. What it pins: (1) the document is drawn whole: one title, an element with an id for every rule and every heading, a
// scroll region with a name for every table, every link a web address with `rel="noopener noreferrer"` or a rule / section the page has; (2) an address that names a rule
// or a section marks that element and no other (`aria-current="location"` and the 4 px bar at 3:1), one that names something the document lacks gets one line and marks
// nothing; (3) raw HTML in the text is text: no script, image, frame or `javascript:` address exists in the output; (4) the loading and failed states, with the
// server's own sentence; (5) `RuleLink`, and the About and How to Use pages that link to the page. The reader's own logic is `rulesDocument.test.mjs`'s.
import { after, before, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { createServer } from 'vite';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { emptyComponents, fullText, parseHtml } from './htmlReader.mjs';
import { parseDocument } from '../utils/markdownDocument.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const repo = path.resolve(webRoot, '..');
const DOCUMENT_TEXT = fs.readFileSync(path.join(repo, 'docs', 'features_and_rules.md'), 'utf-8');
const doc = parseDocument(DOCUMENT_TEXT);
const SOURCE = { version: '0.2.0', commit: '6f857f15a1b2c3d4e5f60718293a4b5c6d7e8f90', dirty: false };
const SOURCE_LINE = 'FunSuite-BGC-NP 0.2.0, commit 6f857f15a1b2';

const all = (node, test) => {
  const found = [];
  const go = (n) => {
    if (n.tag !== '#text' && test(n)) found.push(n);
    (n.children ?? []).forEach(go);
  };
  go(node);
  return found;
};
const classesOf = (node) => (node.attrs.class ?? '').split(/\s+/).filter(Boolean);

describe('The rules page, rendered', () => {
  let vite;
  let load;
  const render = async (file, name, props = {}) => {
    const mod = await load(file);
    return renderToStaticMarkup(React.createElement(mod[name], props));
  };
  const page = (view, target = null) => render('pages/RulesPage.tsx', 'RulesPageBody', { view, target });
  const ready = (document = doc) => ({ status: 'ready', document, source: SOURCE });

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
    vite = await createServer({
      root: webRoot,
      configFile: false,
      plugins: [stub],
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
    await vite?.close();
  });

  it('draws the whole document: one title with the code it belongs to, an element for every rule and heading, no empty component', async () => {
    const html = await page(ready());
    const root = parseHtml(html);
    const h1 = all(root, (n) => n.tag === 'h1');
    assert.strictEqual(h1.length, 1, 'one h1');
    assert.strictEqual(fullText(h1[0]), doc.headings[0].text);
    const article = all(root, (n) => n.tag === 'article')[0];
    const after = article.children.map((c) => c.tag);
    assert.strictEqual(after[after.indexOf('h1') + 1], 'p');
    assert.strictEqual(fullText(article.children[after.indexOf('h1') + 1]), SOURCE_LINE, 'the version and commit of the document sit under its title');
    for (const id of doc.ruleIds) {
      const p = all(root, (n) => n.attrs.id === `rule-${id}`);
      assert.strictEqual(p.length, 1, `rule ${id}`);
      assert.strictEqual(p[0].tag, 'p');
      assert.strictEqual(p[0].attrs.tabindex, '-1');
      assert.ok(fullText(p[0]).startsWith(`${id} `), `${id} starts its paragraph`);
      assert.strictEqual(p[0].attrs['aria-current'], undefined);
    }
    for (const heading of doc.headings) {
      const el = all(root, (n) => n.attrs.id === `rules-doc-${heading.slug}`);
      assert.strictEqual(el.length, 1, `heading ${heading.slug}`);
      assert.strictEqual(el[0].tag, `h${heading.level}`);
    }
    const ids = all(root, (n) => n.attrs.id !== undefined).map((n) => n.attrs.id);
    assert.strictEqual(new Set(ids).size, ids.length, 'every id on the page is unique');
    assert.strictEqual(all(root, (n) => n.attrs['aria-current'] !== undefined).length, 0, 'nothing is marked without a target');
    assert.strictEqual(all(root, (n) => n.attrs.role === 'status').length, 0);
    assert.deepStrictEqual(emptyComponents(html), []);
    assert.ok(!/ style="/.test(html), 'no inline style');
  });

  it('draws every link as a web address, a rule or a heading of the page, and nothing else', async () => {
    const root = parseHtml(await page(ready()));
    const ids = new Set(all(root, (n) => n.attrs.id !== undefined).map((n) => n.attrs.id));
    const links = all(root, (n) => n.tag === 'a');
    assert.ok(links.length > 100, 'the document cross-references its rules and sections');
    let rules = 0;
    let sections = 0;
    for (const a of links) {
      const href = a.attrs.href;
      if (href.startsWith('#/rules?rule=')) {
        rules++;
        assert.ok(ids.has(`rule-${decodeURIComponent(href.slice('#/rules?rule='.length))}`), `${href} names a rule on the page`);
      } else if (href.startsWith('#/rules?section=')) {
        sections++;
        assert.ok(ids.has(`rules-doc-${decodeURIComponent(href.slice('#/rules?section='.length))}`), `${href} names a heading on the page`);
      } else {
        assert.match(href, /^https?:\/\//);
        assert.strictEqual(a.attrs.target, '_blank');
        assert.deepStrictEqual(a.attrs.rel.split(' ').sort(), ['noopener', 'noreferrer']);
      }
      assert.ok(classesOf(a).includes('focus-visible:ring-2') && classesOf(a).includes('dark:focus-visible:ring-cyan-400'), `${href} has the keyboard ring pair`);
    }
    assert.ok(rules >= 20 && sections === 16, `${rules} rule links and ${sections} contents links`);
  });

  it('puts every table in a named, focusable scroll region with column headers, and the diagram in one too', async () => {
    const root = parseHtml(await page(ready()));
    const tables = all(root, (n) => n.tag === 'table');
    assert.strictEqual(tables.length, 16);
    const regions = all(root, (n) => n.attrs.role === 'region');
    assert.strictEqual(regions.length, 17, 'sixteen tables and one preformatted block');
    for (const region of regions) {
      assert.strictEqual(region.attrs.tabindex, '0');
      assert.ok(region.attrs['aria-label'] && region.attrs['aria-label'].length > 3);
      assert.ok(classesOf(region).includes('overflow-x-auto') && classesOf(region).includes('focus-visible:ring-2') && classesOf(region).includes('focus-visible:ring-inset'));
    }
    const names = regions.map((r) => r.attrs['aria-label']);
    assert.ok(names.includes('Table: Input, What it is, Where the rule is') && names.includes('Preformatted text'));
    for (const th of all(root, (n) => n.tag === 'th')) assert.strictEqual(th.attrs.scope, 'col');
    for (const table of tables) assert.ok(all(table, (n) => n.tag === 'td').length >= 2);
    const pre = all(root, (n) => n.tag === 'pre')[0];
    assert.ok(fullText(pre).includes('Chemical Classification') && fullText(pre).includes('└'));
  });

  it('marks the rule an address names and no other, below an unmarked page', async () => {
    const root = parseHtml(await page(ready(), { kind: 'rule', id: 'CS-15' }));
    const marked = all(root, (n) => n.attrs['aria-current'] !== undefined);
    assert.deepStrictEqual(marked.map((n) => [n.tag, n.attrs.id, n.attrs['aria-current']]), [['p', 'rule-CS-15', 'location']]);
    assert.ok(classesOf(marked[0]).includes('border-cyan-700') && classesOf(marked[0]).includes('dark:border-cyan-500') && classesOf(marked[0]).includes('border-l-4'));
    const unmarked = all(root, (n) => n.attrs.id === 'rule-CS-14')[0];
    assert.ok(classesOf(unmarked).includes('border-transparent') && classesOf(unmarked).includes('border-l-4'), 'the bar keeps its room, so nothing moves when the target changes');
    assert.strictEqual(all(root, (n) => n.attrs.role === 'status').length, 0);
  });

  it('marks the heading an address names', async () => {
    const root = parseHtml(await page(ready(), { kind: 'section', slug: '42-bgc-annotate' }));
    const marked = all(root, (n) => n.attrs['aria-current'] !== undefined);
    assert.deepStrictEqual(marked.map((n) => [n.tag, n.attrs.id]), [['h3', 'rules-doc-42-bgc-annotate']]);
  });

  it('says in one line that the document lacks a rule or section an address names, and marks nothing', async () => {
    for (const [target, line] of [
      [{ kind: 'rule', id: 'ZZ-99' }, 'Rule "ZZ-99" is not in this document.'],
      [{ kind: 'section', slug: 'no-such-section' }, 'Section "no-such-section" is not in this document.'],
      [{ kind: 'rule', id: '<script>alert(1)</script>' }, 'Rule "<script>alert(1)</script>" is not in this document.'],
    ]) {
      const html = await page(ready(), target);
      const root = parseHtml(html);
      const status = all(root, (n) => n.attrs.role === 'status');
      assert.deepStrictEqual(status.map((n) => fullText(n)), [line]);
      assert.strictEqual(all(root, (n) => n.attrs['aria-current'] !== undefined).length, 0);
      assert.ok(!html.includes('<script>'), 'the id is text');
    }
  });

  it('keeps raw HTML and refused addresses as text: no script, image, frame or javascript: address is drawn', async () => {
    const hostile = parseDocument(
      [
        '# <script>alert(1)</script>',
        '',
        '**X-1 A rule <img src=x onerror=alert(1)>.** [bad](javascript:alert(1)) [data](data:text/html;base64,PHNjcmlwdD4=) [file](../README.md) [ok](https://example.org/a)',
        '',
        '| <b>h</b> | b |',
        '| - | - |',
        '| <iframe srcdoc="x"></iframe> | `<script>` |',
        '',
        '- <svg onload=alert(1)>',
        '',
        '```html',
        '<script>alert(1)</script>',
        '```',
        '',
      ].join('\n'),
    );
    const html = await page(ready(hostile), { kind: 'rule', id: 'X-1' });
    const root = parseHtml(html);
    assert.strictEqual(all(root, (n) => ['script', 'img', 'iframe', 'svg', 'object', 'embed', 'b'].includes(n.tag)).length, 0, 'no element is made from the text');
    assert.ok(!/<script|<img|<iframe|<svg|onerror=|href="javascript/i.test(html.replace(/&lt;[^]*?&gt;/g, '')), 'what is left of the markup after the escaped text is taken out holds none of them');
    assert.ok(html.includes('&lt;script&gt;alert(1)&lt;/script&gt;'), 'the text is there, escaped');
    const hrefs = all(root, (n) => n.tag === 'a').map((a) => a.attrs.href);
    assert.deepStrictEqual(hrefs, ['https://example.org/a']);
    const web = all(root, (n) => n.tag === 'a')[0];
    assert.strictEqual(web.attrs.target, '_blank');
    assert.deepStrictEqual(web.attrs.rel.split(' ').sort(), ['noopener', 'noreferrer'], 'a link that leaves the app cannot reach back into it');
    assert.ok(fullText(root).includes('bad') && fullText(root).includes('data') && fullText(root).includes('file'), 'the words of a refused link stay');
  });

  it('draws the loading state and the failed state with a title and, for the failure, the sentence the server gave', async () => {
    const loading = parseHtml(await page({ status: 'loading' }));
    assert.strictEqual(all(loading, (n) => n.tag === 'h1').length, 1);
    assert.deepStrictEqual(all(loading, (n) => n.attrs.role === 'status').map((n) => fullText(n)), ['Loading the document…']);
    const sentence = 'The features and rules document (docs/features_and_rules.md) is not part of this installation: this copy of FunSuite-BGC-NP has no docs directory. Read it in the project repository.';
    const server = fs.readFileSync(path.join(repo, 'src', 'funsuite_bgc_np', 'server', 'rules_document.py'), 'utf-8');
    assert.ok(server.includes('is not part of this installation'), 'the sentence the page shows is the server\'s');
    const failed = parseHtml(await page({ status: 'failed', message: sentence }));
    assert.strictEqual(all(failed, (n) => n.tag === 'h1').length, 1);
    assert.deepStrictEqual(all(failed, (n) => n.attrs.role === 'alert').map((n) => fullText(n)), [sentence]);
    assert.strictEqual(all(failed, (n) => n.tag === 'article').length, 0, 'no document is drawn');
  });

  it('draws RuleLink as "Rule <id>", a link to the rules page at that rule', async () => {
    const html = await render('components/common/RuleLink.tsx', 'RuleLink', { id: 'CS-15' });
    const a = all(parseHtml(html), (n) => n.tag === 'a');
    assert.strictEqual(a.length, 1);
    assert.strictEqual(a[0].attrs.href, '#/rules?rule=CS-15');
    assert.strictEqual(fullText(a[0]), 'Rule CS-15');
    assert.strictEqual(a[0].attrs.target, undefined, 'it stays in the app');
    for (const c of ['text-cyan-700', 'dark:text-cyan-400', 'underline', 'focus-visible:ring-2', 'focus-visible:ring-cyan-700', 'dark:focus-visible:ring-cyan-400']) assert.ok(classesOf(a[0]).includes(c), c);
  });

  it('is linked from the About page and the How to Use page, to the page and nothing else', async () => {
    for (const [file, name] of [['pages/AboutPage.tsx', 'AboutPage'], ['pages/HelpPage.tsx', 'HelpPage']]) {
      const root = parseHtml(await render(file, name));
      const links = all(root, (n) => n.tag === 'a' && n.attrs.href === '#/rules');
      assert.strictEqual(links.length, 1, `${name} links the rules page once`);
      assert.strictEqual(fullText(links[0]), 'Features and Rules');
    }
  });
});
