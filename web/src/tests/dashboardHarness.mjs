// T800: the render harness of the dashboard's parts. A part is loaded through Vite's own pipeline (`ssrLoadModule`), drawn to HTML with `react-dom/server` and read back for what a person
// would see: the same method as `resultStates.test.mjs`, `contextBarRender.test.mjs` and the others, but nothing is stood in for (a part reads no context). It is a module, not a test, so
// `node --test src/tests/*.test.mjs` does not run it alone. `emptyDashboardParts` is the scan that fails an empty component of a dashboard: a section with only its heading, a panel with no body,
// a chart with nothing in it, a part with no name, and the placeholders a bug leaves in a drawing (NaN, undefined, a bar of no width).
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { createServer } from 'vite';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { emptyComponents, fullText, parseHtml } from './htmlReader.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');

/** A running Vite server and `render(file, name, props)`: the HTML of `<name {...props} />` from `src/<file>`. Close it when the tests are done. */
export async function startHarness() {
  const vite = await createServer({
    root: webRoot,
    configFile: false,
    appType: 'custom',
    logLevel: 'silent',
    server: { middlewareMode: true, hmr: false, watch: null },
    optimizeDeps: { noDiscovery: true },
    esbuild: { jsx: 'automatic' },
    css: { postcss: { plugins: [] } },
  });
  const load = (file) => vite.ssrLoadModule(`/src/${file}`);
  return {
    load,
    render: async (file, name, props) => renderToStaticMarkup(React.createElement((await load(file))[name], props)),
    element: async (file, name, props, children) => React.createElement((await load(file))[name], props, children),
    markup: (element) => renderToStaticMarkup(element),
    close: () => vite.close(),
  };
}

const classes = (node) => (node.attrs?.class ?? '').split(/\s+/).filter(Boolean);
const walk = (node, visit) => {
  visit(node);
  for (const child of node.children ?? []) walk(child, visit);
};
const elementsOf = (node) => (node.children ?? []).filter((c) => c.tag !== '#text');
const hasText = (node) => fullText(node).trim() !== '';

/** The numbers and words a bug leaves in a drawing: NaN, undefined, null, Infinity, [object Object]. */
const PLACEHOLDER = /\b(?:NaN|undefined|null|Infinity)\b|\[object Object\]/;

/**
 * What is an empty component in the HTML of a dashboard part (empty = `[]`):
 *  - a `<section>` that has a heading and nothing after it (a panel with no body, a dashboard section with no figure, no panel and no line);
 *  - the generic findings of `htmlReader.emptyComponents` (an empty list or table body, a table with only its header, a replaced sentence);
 *  - an element with `role="img"` or `role="group"` that has no accessible name; a `<table>` with no `<caption>`;
 *  - a bar or a segment with no size (`width:0%`, `height:0%`, `flex:0 0 0`), which a part of 0 would leave;
 *  - NaN, undefined, null, Infinity or [object Object] in a text or an attribute.
 */
export function emptyDashboardParts(html) {
  const found = [...emptyComponents(html)];
  const root = parseHtml(html);
  walk(root, (n) => {
    if (n.tag === '#text' || n.tag === '#root') return;
    if (n.tag === 'section') {
      const body = elementsOf(n).filter((c) => c.tag !== 'header');
      const header = elementsOf(n).find((c) => c.tag === 'header');
      const figures = header !== undefined && elementsOf(header).some((c) => c.tag === 'ul');
      if (header !== undefined && !figures && !body.some((c) => hasText(c) || c.children.length > 0)) found.push(`a section with only its heading (${fullText(n).slice(0, 40)})`);
    }
    if ((n.attrs?.role === 'img' || n.attrs?.role === 'group') && (n.attrs['aria-label'] ?? '').trim() === '' && n.attrs['aria-labelledby'] === undefined) found.push(`a ${n.attrs.role} with no name (<${n.tag}>)`);
    if (n.tag === 'table' && !elementsOf(n).some((c) => c.tag === 'caption')) found.push('a table with no caption');
    const style = n.attrs?.style ?? '';
    if (/(?:^|;)\s*(?:width|height)\s*:\s*0(?:\.0+)?%/.test(style) || /(?:^|;)\s*flex\s*:\s*0(?:\.0+)?\s+0\s+0/.test(style)) found.push(`a bar of no size (<${n.tag} style="${style.slice(0, 60)}">)`);
    if (PLACEHOLDER.test(style) || classes(n).some((c) => PLACEHOLDER.test(c))) found.push(`a placeholder in a style or a class (<${n.tag} style="${style.slice(0, 60)}">)`);
    for (const [name, value] of Object.entries(n.attrs ?? {})) if (name !== 'style' && name !== 'class' && PLACEHOLDER.test(value)) found.push(`a placeholder in ${name}="${value.slice(0, 60)}"`);
    const text = (n.children ?? []).filter((c) => c.tag === '#text').map((c) => c.text).join('');
    if (PLACEHOLDER.test(text)) found.push(`a placeholder in a text (${text.trim().slice(0, 40)})`);
  });
  return found;
}

/** The characters React escapes in a text and in an attribute, as a person reads them. */
export const decode = (text) => String(text).replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#x27;/g, "'").replace(/&amp;/g, '&');

/** Every text and every name (aria-label, title, alt) of the HTML: what a person or a screen reader can read back from a drawing, in one string. */
export function readableOf(html) {
  const out = [];
  walk(parseHtml(html), (n) => {
    if (n.tag === '#text') out.push(n.text);
    for (const name of ['aria-label', 'title', 'alt']) if (n.attrs?.[name]) out.push(decode(n.attrs[name]));
  });
  return out.join(' ');
}

/** The elements of the HTML that match: `find(html, (n) => n.tag === 'a')`. */
export function find(html, test) {
  const found = [];
  walk(parseHtml(html), (n) => {
    if (n.tag !== '#text' && n.tag !== '#root' && test(n)) found.push(n);
  });
  return found;
}

export { classes, fullText, parseHtml };
