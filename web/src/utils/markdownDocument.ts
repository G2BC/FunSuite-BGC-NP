/**
 * A small reader of the Markdown subset `docs/features_and_rules.md` is written in (T772a).
 *
 * The rules page shows the document of the version the server runs. The document is text from a file of the checkout, so it is read as
 * DATA: this module turns it into a tree of plain objects and `components/rules/RulesDocumentView.tsx` builds React elements from the
 * tree. Nothing here makes HTML, and nothing in the tree can become markup: a raw `<script>` in the text is a text node, and a link
 * is kept only when its address is a web address (`http` or `https`) or a heading of the document itself (`javascript:`, `data:`, a
 * relative file and an unknown anchor lose their link and keep their words).
 *
 * The subset: headings (`#` to `######`), paragraphs, bold (`**`), italics (`*`), code spans and fenced code blocks, bullet and numbered
 * lists (nested, tight or loose), tables with a header row, thematic breaks and links `[label](address)`. Anything else is text.
 *
 * A paragraph that starts `**<ID> Title.**` defines the rule `<ID>` (`GP-1`, `BA-12`, `CS-15`: `RULE_DEFINITION`); a mention of a defined
 * id in running text becomes a `ruleRef`, so the document's own cross-references are links. Every heading has a GitHub-style slug
 * (`slugify`, duplicates numbered), which the document's contents list links to.
 *
 * Pure: nothing is imported, so `rulesDocument.test.mjs` runs it without a browser.
 */

export type Inline =
  | { kind: 'text'; text: string }
  | { kind: 'code'; text: string }
  | { kind: 'strong'; children: Inline[] }
  | { kind: 'em'; children: Inline[] }
  /** A web address (`http` or `https`), as the URL parser normalises it. */
  | { kind: 'link'; url: string; children: Inline[] }
  /** A heading of this document, by slug. */
  | { kind: 'section'; slug: string; children: Inline[] }
  /** A mention of a rule this document defines. */
  | { kind: 'ruleRef'; id: string };

export interface ListItem {
  /** The item's own text (its first paragraph). */
  text: Inline[];
  /** What follows it in the item: nested lists and further paragraphs. */
  blocks: Block[];
}

export type Alignment = 'left' | 'right' | 'center' | null;

export type Block =
  | { kind: 'heading'; level: number; slug: string; children: Inline[] }
  /** `ruleId` is set when the paragraph defines a rule. */
  | { kind: 'paragraph'; children: Inline[]; ruleId: string | null }
  | { kind: 'list'; ordered: boolean; items: ListItem[] }
  | { kind: 'table'; header: Inline[][]; align: Alignment[]; rows: Inline[][][] }
  | { kind: 'code'; text: string; info: string }
  | { kind: 'break' };

export interface HeadingEntry {
  level: number;
  slug: string;
  text: string;
}

export interface MarkdownDocument {
  blocks: Block[];
  /** The ids of the rules the document defines, in order. */
  ruleIds: string[];
  headings: HeadingEntry[];
}

/** A paragraph that starts `**ID ` (one to three capital letters, a hyphen, a number, a space) defines the rule ID. */
export const RULE_DEFINITION = /^\*\*([A-Z]{1,3}-\d+)[ .]/;

/** Anything that looks like a rule id in running text; it is a reference only when the document defines it. */
const RULE_MENTION = /\b[A-Z]{1,3}-\d+\b/g;

const ASCII_PUNCTUATION = '!"#$%&\'()*+,-./:;<=>?@[\\]^_`{|}~';

/** The GitHub-style slug of a heading's text: lower case, everything but letters, numbers, spaces, hyphens and underscores removed, spaces to hyphens. */
export function slugify(text: string): string {
  return text
    .toLowerCase()
    .replace(/[^\p{L}\p{N} _-]/gu, '')
    .replace(/ /g, '-');
}

/** The words of inline nodes with the marks taken off (a link keeps its label; a code span its text). */
export function plainText(nodes: readonly Inline[]): string {
  return nodes
    .map((node) => {
      switch (node.kind) {
        case 'text':
        case 'code':
          return node.text;
        case 'ruleRef':
          return node.id;
        default:
          return plainText(node.children);
      }
    })
    .join('');
}

// ---------------------------------------------------------------------------------------------------------------------
// Inline
// ---------------------------------------------------------------------------------------------------------------------

interface InlineContext {
  /** Rule ids that are references; empty while headings are read. */
  ruleIds: ReadonlySet<string>;
  /** Slugs a `#slug` link may name. */
  slugs: ReadonlySet<string>;
  /** The id a rule's own paragraph defines: not a reference to itself. */
  selfId: string | null;
  /** Inside a link's label: no further link. */
  inLink: boolean;
}

/** The index of the closing run of `length` backticks for the run that opens at `from`, or -1. */
function closingBackticks(src: string, from: number, length: number): number {
  let i = from;
  while (i < src.length) {
    if (src[i] !== '`') {
      i++;
      continue;
    }
    let run = 0;
    while (src[i + run] === '`') run++;
    if (run === length) return i;
    i += run;
  }
  return -1;
}

/** The index of the next `delimiter` at or after `from` that closes an emphasis, skipping escapes and code spans; -1 when there is none. */
function findClose(src: string, from: number, delimiter: '*' | '**'): number {
  let i = from;
  while (i < src.length) {
    const ch = src[i];
    if (ch === '\\' && i + 1 < src.length) {
      i += 2;
    } else if (ch === '`') {
      let run = 0;
      while (src[i + run] === '`') run++;
      const close = closingBackticks(src, i + run, run);
      i = close === -1 ? i + run : close + run;
    } else if (delimiter === '**' && src.startsWith('**', i)) {
      return i;
    } else if (delimiter === '*' && ch === '*') {
      if (src.startsWith('**', i)) i += 2; // a strong inside the italics
      else return i;
    } else {
      i++;
    }
  }
  return -1;
}

/** The index of the `]` that closes the `[` at `open`, skipping escapes and code spans; -1 when there is none. */
function findCloseBracket(src: string, open: number): number {
  let depth = 0;
  let i = open;
  while (i < src.length) {
    const ch = src[i];
    if (ch === '\\' && i + 1 < src.length) {
      i += 2;
    } else if (ch === '`') {
      let run = 0;
      while (src[i + run] === '`') run++;
      const close = closingBackticks(src, i + run, run);
      i = close === -1 ? i + run : close + run;
    } else if (ch === '[') {
      depth++;
      i++;
    } else if (ch === ']') {
      depth--;
      if (depth === 0) return i;
      i++;
    } else {
      i++;
    }
  }
  return -1;
}

/** The index of the `)` that closes the `(` that opens just before `from`, counting nested parentheses (`javascript:alert(1)` is one address); -1 when there is none. */
function findCloseParen(src: string, from: number): number {
  let depth = 1;
  for (let i = from; i < src.length; i++) {
    if (src[i] === '\\') i++;
    else if (src[i] === '(') depth++;
    else if (src[i] === ')' && --depth === 0) return i;
  }
  return -1;
}

/** The address of a link as the page may use it: a web address, or null. */
export function webAddress(raw: string): string | null {
  const candidate = raw.trim();
  if (!/^https?:\/\//i.test(candidate) || /[\s\u0000-\u001f\u007f]/.test(candidate)) return null;
  try {
    const parsed = new URL(candidate);
    return parsed.protocol === 'http:' || parsed.protocol === 'https:' ? parsed.href : null;
  } catch {
    return null;
  }
}

/** Plain text as nodes: the mentions of defined rule ids become references. */
function textNodes(text: string, ctx: InlineContext, into: Inline[]): void {
  let last = 0;
  for (const match of text.matchAll(RULE_MENTION)) {
    const id = match[0];
    if (!ctx.ruleIds.has(id) || id === ctx.selfId) continue;
    const at = match.index ?? 0;
    if (at > last) into.push({ kind: 'text', text: text.slice(last, at) });
    into.push({ kind: 'ruleRef', id });
    last = at + id.length;
  }
  if (last < text.length) into.push({ kind: 'text', text: text.slice(last) });
}

function parseInline(src: string, ctx: InlineContext): Inline[] {
  const out: Inline[] = [];
  let text = '';
  const flush = () => {
    if (text !== '') {
      textNodes(text, ctx, out);
      text = '';
    }
  };
  let i = 0;
  while (i < src.length) {
    const ch = src[i];
    if (ch === '\\' && i + 1 < src.length && ASCII_PUNCTUATION.includes(src[i + 1])) {
      text += src[i + 1];
      i += 2;
      continue;
    }
    if (ch === '`') {
      let run = 0;
      while (src[i + run] === '`') run++;
      const close = closingBackticks(src, i + run, run);
      if (close === -1) {
        text += '`'.repeat(run);
        i += run;
        continue;
      }
      let code = src.slice(i + run, close).replace(/\n/g, ' ');
      if (code.length > 2 && code.startsWith(' ') && code.endsWith(' ') && code.trim() !== '') code = code.slice(1, -1);
      flush();
      out.push({ kind: 'code', text: code });
      i = close + run;
      continue;
    }
    if (ch === '*') {
      const strong = src.startsWith('**', i);
      const open = strong ? 2 : 1;
      const close = findClose(src, i + open, strong ? '**' : '*');
      const inner = close === -1 ? '' : src.slice(i + open, close);
      // an emphasis has words right inside both of its marks: `2 * 3 * 4` is not italics
      const wellFormed = close !== -1 && inner !== '' && !/^\s/.test(inner) && !/\s$/.test(inner);
      if (wellFormed) {
        flush();
        out.push({ kind: strong ? 'strong' : 'em', children: parseInline(inner, ctx) });
        i = close + open;
      } else {
        text += '*'.repeat(open);
        i += open;
      }
      continue;
    }
    if (ch === '[' && !ctx.inLink) {
      const closeLabel = findCloseBracket(src, i);
      if (closeLabel !== -1 && src[closeLabel + 1] === '(') {
        const closeAddress = findCloseParen(src, closeLabel + 2);
        // an address is one word, with an optional quoted title after it; anything else is not a link and stays text
        const parts = closeAddress === -1 ? null : /^(\S+)(?:\s+(?:"[^"]*"|'[^']*'))?$/.exec(src.slice(closeLabel + 2, closeAddress).trim());
        if (parts !== null) {
          const address = parts[1];
          const label = parseInline(src.slice(i + 1, closeLabel), { ...ctx, inLink: true });
          const web = webAddress(address);
          flush();
          if (web !== null) out.push({ kind: 'link', url: web, children: label });
          else if (address.startsWith('#') && ctx.slugs.has(address.slice(1))) out.push({ kind: 'section', slug: address.slice(1), children: label });
          else out.push(...label); // a relative file, an unknown anchor, javascript:, data: ...: the words stay, the link does not
          i = closeAddress + 1;
          continue;
        }
      }
    }
    text += ch;
    i++;
  }
  flush();
  return out;
}

// ---------------------------------------------------------------------------------------------------------------------
// Blocks
// ---------------------------------------------------------------------------------------------------------------------

type RawBlock =
  | { kind: 'heading'; level: number; raw: string }
  | { kind: 'paragraph'; raw: string }
  | { kind: 'list'; ordered: boolean; items: { blocks: RawBlock[] }[] }
  | { kind: 'table'; header: string[]; align: Alignment[]; rows: string[][] }
  | { kind: 'code'; text: string; info: string }
  | { kind: 'break' };

const FENCE = /^ {0,3}(`{3,}|~{3,})\s*([^`]*)$/;
const HEADING = /^ {0,3}(#{1,6})[ \t]+(.*?)[ \t]*$/;
const THEMATIC_BREAK = /^ {0,3}([-*_])([ \t]*\1){2,}[ \t]*$/;
const MARKER = /^( *)([-*+]|\d{1,9}[.)])( {1,4}|$)(.*)$/;
const TABLE_SEPARATOR = /^[ \t]*\|?[ \t]*:?-+:?[ \t]*(\|[ \t]*:?-+:?[ \t]*)*\|?[ \t]*$/;

/** What kind of list a marker starts: a bullet is its character, a number its delimiter (`.` or `)`); a marker of another kind starts another list. */
const listKindOf = (marker: string): string => (/^\d/.test(marker) ? `n${marker.slice(-1)}` : marker);

const indentOf = (line: string): number => line.length - line.trimStart().length;
const isBlank = (line: string): boolean => line.trim() === '';

/** Does `line` close the fenced block opened with `mark` (a run of at least as many of the same character, and nothing else)? */
function closesFence(line: string, mark: string): boolean {
  const text = line.trim();
  return text.length >= mark.length && [...text].every((ch) => ch === mark[0]);
}

/** The cells of a table row, split on pipes that are not escaped. */
function splitRow(line: string): string[] {
  let body = line.trim();
  if (body.startsWith('|')) body = body.slice(1);
  if (body.endsWith('|') && !body.endsWith('\\|')) body = body.slice(0, -1);
  const cells: string[] = [];
  let cell = '';
  for (let i = 0; i < body.length; i++) {
    if (body[i] === '\\' && body[i + 1] === '|') {
      cell += '|';
      i++;
    } else if (body[i] === '|') {
      cells.push(cell.trim());
      cell = '';
    } else {
      cell += body[i];
    }
  }
  cells.push(cell.trim());
  return cells;
}

function alignmentOf(cell: string): Alignment {
  const left = cell.startsWith(':');
  const right = cell.endsWith(':');
  if (left && right) return 'center';
  if (right) return 'right';
  return left ? 'left' : null;
}

/** Does a table start at `lines[i]`: a row with a pipe and, right under it, a separator row with as many cells? */
function startsTable(lines: readonly string[], i: number): boolean {
  if (i + 1 >= lines.length || !lines[i].includes('|') || !TABLE_SEPARATOR.test(lines[i + 1]) || !lines[i + 1].includes('-')) return false;
  return splitRow(lines[i]).length === splitRow(lines[i + 1]).length;
}

/** Does the line at `i` start a block of its own (so it ends a paragraph)? */
function startsBlock(lines: readonly string[], i: number): boolean {
  const line = lines[i];
  if (FENCE.test(line) || HEADING.test(line) || THEMATIC_BREAK.test(line) || startsTable(lines, i)) return true;
  const marker = MARKER.exec(line);
  if (marker === null || marker[4].trim() === '') return false;
  // as in CommonMark, only a numbered list that starts at 1 may interrupt a paragraph
  return !/^\d/.test(marker[2]) || /^1[.)]$/.test(marker[2]);
}

function parseList(lines: readonly string[], start: number): { block: RawBlock; next: number } {
  const first = MARKER.exec(lines[start]) as RegExpExecArray;
  const baseIndent = first[1].length;
  const ordered = /^\d/.test(first[2]);
  const items: { blocks: RawBlock[] }[] = [];
  let i = start;
  let previousOffset = Number.POSITIVE_INFINITY;
  while (i < lines.length) {
    const marker = MARKER.exec(lines[i]);
    if (marker === null || marker[1].length < baseIndent || marker[1].length >= previousOffset || listKindOf(marker[2]) !== listKindOf(first[2])) break;
    const spaces = marker[3].length >= 1 && marker[4] !== '' ? marker[3].length : 1;
    const offset = marker[1].length + marker[2].length + spaces;
    const content: string[] = [marker[4]];
    let j = i + 1;
    while (j < lines.length) {
      const line = lines[j];
      if (isBlank(line)) {
        let k = j + 1;
        while (k < lines.length && isBlank(lines[k])) k++;
        if (k < lines.length && indentOf(lines[k]) >= offset) {
          for (; j < k; j++) content.push('');
          continue;
        }
        break;
      }
      if (indentOf(line) >= offset) {
        content.push(line.slice(offset));
        j++;
      } else if (!isBlank(content[content.length - 1]) && !startsBlock(lines, j) && MARKER.exec(line) === null) {
        content.push(line.trim()); // a paragraph line that continues the item without the indent
        j++;
      } else {
        break;
      }
    }
    items.push({ blocks: parseBlocks(content) });
    previousOffset = offset;
    // after blank lines, the list goes on only with another item of its level
    let k = j;
    while (k < lines.length && isBlank(lines[k])) k++;
    const next = k < lines.length ? MARKER.exec(lines[k]) : null;
    const goesOn = next !== null && next[1].length >= baseIndent && next[1].length < offset && listKindOf(next[2]) === listKindOf(first[2]);
    i = goesOn ? k : j;
    if (!goesOn) break;
  }
  return { block: { kind: 'list', ordered, items }, next: i };
}

function parseBlocks(lines: readonly string[]): RawBlock[] {
  const blocks: RawBlock[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (isBlank(line)) {
      i++;
      continue;
    }
    const fence = FENCE.exec(line);
    if (fence !== null) {
      const mark = fence[1];
      const body: string[] = [];
      let j = i + 1;
      while (j < lines.length && !closesFence(lines[j], mark)) {
        body.push(lines[j]);
        j++;
      }
      blocks.push({ kind: 'code', text: body.join('\n'), info: fence[2].trim() });
      i = j + 1;
      continue;
    }
    const heading = HEADING.exec(line);
    if (heading !== null) {
      blocks.push({ kind: 'heading', level: heading[1].length, raw: heading[2].replace(/[ \t]+#+$/, '') });
      i++;
      continue;
    }
    if (THEMATIC_BREAK.test(line)) {
      blocks.push({ kind: 'break' });
      i++;
      continue;
    }
    if (startsTable(lines, i)) {
      const header = splitRow(line);
      const align = splitRow(lines[i + 1]).map(alignmentOf);
      const rows: string[][] = [];
      let j = i + 2;
      while (j < lines.length && !isBlank(lines[j]) && lines[j].includes('|')) {
        const cells = splitRow(lines[j]);
        rows.push(Array.from({ length: header.length }, (_, c) => cells[c] ?? ''));
        j++;
      }
      blocks.push({ kind: 'table', header, align, rows });
      i = j;
      continue;
    }
    const marker = MARKER.exec(line);
    if (marker !== null && marker[4].trim() !== '') {
      const { block, next } = parseList(lines, i);
      blocks.push(block);
      i = next;
      continue;
    }
    const paragraph: string[] = [line.trim()];
    let j = i + 1;
    while (j < lines.length && !isBlank(lines[j]) && !startsBlock(lines, j)) {
      paragraph.push(lines[j].trim());
      j++;
    }
    blocks.push({ kind: 'paragraph', raw: paragraph.join(' ') });
    i = j;
  }
  return blocks;
}

// ---------------------------------------------------------------------------------------------------------------------
// The document
// ---------------------------------------------------------------------------------------------------------------------

const NO_REFERENCES: InlineContext = { ruleIds: new Set(), slugs: new Set(), selfId: null, inLink: false };

function eachRaw(blocks: readonly RawBlock[], visit: (block: RawBlock) => void): void {
  for (const block of blocks) {
    visit(block);
    if (block.kind === 'list') for (const item of block.items) eachRaw(item.blocks, visit);
  }
}

/** Read `source` (the text of the document) into its tree. Never throws: text the subset does not know is text, and a text so deeply nested that reading it fails is one paragraph. */
export function parseDocument(source: string): MarkdownDocument {
  try {
    return readDocument(source);
  } catch {
    return { blocks: [{ kind: 'paragraph', children: [{ kind: 'text', text: source }], ruleId: null }], ruleIds: [], headings: [] };
  }
}

function readDocument(source: string): MarkdownDocument {
  const lines = source.replace(/\r\n?/g, '\n').replace(/\t/g, '    ').split('\n');
  const raw = parseBlocks(lines);

  // first pass: the slug of every heading (duplicates numbered, as GitHub does) and the id of every rule defined
  const headings: HeadingEntry[] = [];
  const slugs = new Set<string>();
  const slugOf = new Map<RawBlock, string>();
  const seen = new Map<string, number>();
  const ruleIds: string[] = [];
  eachRaw(raw, (block) => {
    if (block.kind === 'heading') {
      const text = plainText(parseInline(block.raw, NO_REFERENCES));
      const base = slugify(text);
      const count = seen.get(base) ?? 0;
      seen.set(base, count + 1);
      const slug = count === 0 ? base : `${base}-${count}`;
      slugs.add(slug);
      slugOf.set(block, slug);
      headings.push({ level: block.level, slug, text });
    } else if (block.kind === 'paragraph') {
      const id = RULE_DEFINITION.exec(block.raw)?.[1];
      if (id !== undefined && !ruleIds.includes(id)) ruleIds.push(id);
    }
  });

  // second pass: the inline nodes, now that the references can be told
  const context: InlineContext = { ruleIds: new Set(ruleIds), slugs, selfId: null, inLink: false };
  const build = (block: RawBlock): Block => {
    switch (block.kind) {
      case 'heading':
        return { kind: 'heading', level: block.level, slug: slugOf.get(block) as string, children: parseInline(block.raw, context) };
      case 'paragraph': {
        const id = RULE_DEFINITION.exec(block.raw)?.[1] ?? null;
        return { kind: 'paragraph', children: parseInline(block.raw, { ...context, selfId: id }), ruleId: id };
      }
      case 'list':
        return {
          kind: 'list',
          ordered: block.ordered,
          items: block.items.map((item) => {
            const built = item.blocks.map(build);
            const head = built[0];
            if (head !== undefined && head.kind === 'paragraph') return { text: head.children, blocks: built.slice(1) };
            return { text: [], blocks: built };
          }),
        };
      case 'table':
        return {
          kind: 'table',
          header: block.header.map((cell) => parseInline(cell, context)),
          align: block.align,
          rows: block.rows.map((row) => row.map((cell) => parseInline(cell, context))),
        };
      default:
        return block;
    }
  };
  return { blocks: raw.map(build), ruleIds, headings };
}
