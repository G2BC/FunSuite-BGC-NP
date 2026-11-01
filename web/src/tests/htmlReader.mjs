// T429: a tiny reader of the HTML React renders (well-formed: elements, attributes, text) and the detector of an EMPTY COMPONENT (decision 52).
// Shared by the render tests (`resultStates.test.mjs`); it is a module, not a test, so `node --test src/tests/*.test.mjs` does not run it alone.

// ------------------------------------------------------------------------------------------------------------------------------
// A tiny reader of React's well-formed HTML: elements with their attributes and children, text nodes.
// ------------------------------------------------------------------------------------------------------------------------------
const VOID = new Set(['area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr']);

export function parseHtml(html) {
  const root = { tag: '#root', attrs: {}, children: [] };
  const stack = [root];
  const re = /<!--[\s\S]*?-->|<\/([a-zA-Z][\w:-]*)\s*>|<([a-zA-Z][\w:-]*)((?:\s+[^\s=>/]+(?:="[^"]*")?)*)\s*(\/?)>|([^<]+)/g;
  let m;
  while ((m = re.exec(html)) !== null) {
    if (m[0].startsWith('<!--')) continue;
    const top = stack[stack.length - 1];
    if (m[1]) {
      if (stack.length > 1) stack.pop();
    } else if (m[2]) {
      const attrs = {};
      for (const a of (m[3] || '').matchAll(/([^\s=>/]+)(?:="([^"]*)")?/g)) attrs[a[1]] = a[2] ?? '';
      const node = { tag: m[2].toLowerCase(), attrs, children: [] };
      top.children.push(node);
      if (!m[4] && !VOID.has(node.tag)) stack.push(node);
    } else if (m[5] !== undefined) {
      const text = m[5].replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#x27;/g, "'");
      top.children.push({ tag: '#text', text });
    }
  }
  return root;
}

const classes = (node) => (node.attrs?.class ?? '').split(/\s+/).filter(Boolean);
const elements = (node) => (node.children ?? []).filter((c) => c.tag !== '#text');
const walk = (node, visit) => {
  visit(node);
  for (const child of node.children ?? []) walk(child, visit);
};
/** The text a person reads under `node`: not an icon, not `sr-only` text, not what a heading or a button says (those are chrome, not content). */
const contentText = (node, { skipChrome = true } = {}) => {
  let out = [];
  const go = (n) => {
    if (n.tag === '#text') {
      out.push(n.text);
      return;
    }
    if (n.tag === 'svg' || classes(n).includes('sr-only')) return;
    if (skipChrome && (/^h[1-6]$/.test(n.tag) || n.tag === 'button' || n.tag === 'caption')) return;
    n.children.forEach(go);
  };
  go(node);
  return out.map((t) => t.trim()).filter(Boolean);
};
export const fullText = (node) => contentText(node, { skipChrome: false }).join(' ');

const PLACEHOLDER = /^(?:[—–-]|N\/A|n\/a|Not computed|None|0|\d+ Clusters)$/;
const isCard = (n) => ['div', 'section'].includes(n.tag) && classes(n).includes('rounded-2xl') && classes(n).some((c) => c.startsWith('border'));

/**
 * What a person would call an empty component in the rendered HTML (decision 52): an empty list, table body, select or chip row, a table
 * with only its header, a card with only its title, a card whose only content is a placeholder ("—", "N/A", "0 Clusters", "Not computed"),
 * and the sentences of the components this card replaced. Returns one finding per empty component, with what it is.
 */
export function emptyComponents(html) {
  const found = [];
  walk(parseHtml(html), (n) => {
    if (n.tag === '#text' || n.tag === '#root') return;
    if (['tbody', 'ul', 'ol', 'dl', 'select'].includes(n.tag) && elements(n).length === 0) found.push(`empty <${n.tag}>`);
    if (n.tag === 'table') {
      const bodies = elements(n).filter((c) => c.tag === 'tbody');
      const rows = bodies.flatMap((b) => elements(b).filter((r) => r.tag === 'tr'));
      const directRows = elements(n).filter((c) => c.tag === 'tr');
      if (rows.length + directRows.length === 0) found.push('a table with only its header');
    }
    if (classes(n).includes('flex-wrap') && n.children.length === 0) found.push('an empty row of chips');
    if (isCard(n)) {
      let hasDisclosure = false; // a disclosure card holds its content behind the summary (a closed <details> is not empty)
      let hasFigure = false; // a chart is a figure the component draws only for data (T630: the class chart has no subtitle any more, and its legend is made of buttons)
      walk(n, (d) => {
        if (d.tag === 'details') hasDisclosure = true;
        if (d.tag === 'svg' && d.attrs?.role === 'img') hasFigure = true;
      });
      if (hasDisclosure || hasFigure) return;
      const content = contentText(n);
      if (content.length === 0) found.push(`a card with only its title (${fullText(n).slice(0, 50)})`);
      else if (content.every((t) => PLACEHOLDER.test(t))) found.push(`a card whose only content is a placeholder (${content.join(' | ')})`);
    }
  });
  const text = fullText(parseHtml(html));
  for (const legacy of [
    /No BGC-MAC attention predictions recorded/,
    /probabilities not computed for this cluster/,
    /No ClassyFire classification: the BGC has no predicted SMILES/,
    /No NPClassifier ontology: the BGC has no predicted SMILES/,
    /No Chemical Classification Available/,
    /Ideal: [^.]*N\/A/,
    /\bN\/A\b/,
  ]) {
    if (legacy.test(text)) found.push(`the empty-state sentence of a replaced component (${legacy.source})`);
  }
  return found;
}

