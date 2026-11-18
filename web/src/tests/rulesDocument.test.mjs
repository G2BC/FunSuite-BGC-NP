import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as reader from '../utils/markdownDocument.ts';
import * as route from '../utils/rulesRoute.ts';
import * as around from '../utils/rulesDocument.ts';

// T772a: the rules page. `docs/features_and_rules.md` of the version the server runs is shown at `#/rules`; a page cites a rule by its id with `<RuleLink id="CS-15" />`.
// This file checks the pieces that need no browser:
//   1. the reader (`utils/markdownDocument.ts`) over the REAL document: every rule id, heading, table and contents link of the file is in the tree, and no mark of
//      the Markdown is left in a text;
//   2. the reader over HOSTILE input: raw HTML stays text, a `javascript:` / `data:` / relative address loses its link and keeps its words, nothing throws;
//   3. the address (`utils/rulesRoute.ts`) and what the page says around the document (`utils/rulesDocument.ts`);
//   4. every `<RuleLink id="...">` of the app names a rule the document defines (and a hard-coded `#/rules?rule=` address does too);
//   5. mutants: each rule of the reader and of the address is changed in a copy of the module, and the battery must notice.
// The rendered page is `rulesPageRender.test.mjs`'s.

const here = path.dirname(fileURLToPath(import.meta.url));
const src = path.resolve(here, '..');
const repo = path.resolve(src, '..', '..');
const DOCUMENT = fs.readFileSync(path.join(repo, 'docs', 'features_and_rules.md'), 'utf-8');

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'rules-document-'));
after(() => fs.rmSync(tmp, { recursive: true, force: true }));
let counter = 0;
/** A mutant: `file` of utils/ with every `[from, to]` replaced once (each anchor must be there), loaded as a module of its own. */
async function mutant(file, ...pairs) {
  let source = fs.readFileSync(path.join(src, 'utils', file), 'utf-8');
  for (const [from, to] of pairs) {
    assert.ok(source.includes(from), `mutation anchor missing in ${file}: ${from}`);
    source = source.replace(from, to);
  }
  const copy = path.join(tmp, `m${counter++}-${file}`);
  fs.writeFileSync(copy, source);
  return import(pathToFileURL(copy).href);
}

// ---- the document, read independently of the reader -------------------------------------------------------------------------------------------------------

/** The lines of the document outside its fenced blocks. */
function proseLines(text) {
  const lines = [];
  let fenced = false;
  for (const line of text.split('\n')) {
    if (/^\s*```/.test(line)) fenced = !fenced;
    else if (!fenced) lines.push(line);
  }
  return lines;
}
const RAW_RULE_IDS = [...DOCUMENT.matchAll(/^\*\*([A-Z]{1,3}-\d+) /gm)].map((m) => m[1]);
const RAW_HEADINGS = proseLines(DOCUMENT).filter((line) => /^#{1,6} /.test(line));
const RAW_TABLES = proseLines(DOCUMENT).filter((line) => /^\|[ :|-]+\|$/.test(line) && line.includes('-')).length;
const RAW_CONTENT_LINKS = [...DOCUMENT.matchAll(/\]\(#([^)]+)\)/g)].map((m) => m[1]);

const walk = (blocks, visit) => {
  for (const block of blocks) {
    visit(block);
    if (block.kind === 'list') for (const item of block.items) walk(item.blocks, visit);
  }
};
const inlinesOf = (doc) => {
  const found = [];
  const take = (nodes) => {
    for (const node of nodes) {
      found.push(node);
      if (node.children) take(node.children);
    }
  };
  walk(doc.blocks, (block) => {
    if (block.kind === 'heading' || block.kind === 'paragraph') take(block.children);
    if (block.kind === 'list') for (const item of block.items) take(item.text);
    if (block.kind === 'table') {
      block.header.forEach(take);
      block.rows.forEach((row) => row.forEach(take));
    }
  });
  return found;
};

/** Checks of a copy of the reader (the real one, or a mutant): the list of what is wrong, empty when nothing is. */
function readerFindings(mod) {
  const found = [];
  // `actual` may be a function: a mutant that breaks the tree makes it throw, which is a finding like any other
  const check = (what, actual, expected) => {
    try {
      const value = typeof actual === 'function' ? actual() : actual;
      if (JSON.stringify(value) !== JSON.stringify(expected)) found.push(`${what}: ${JSON.stringify(value)}, expected ${JSON.stringify(expected)}`);
    } catch (error) {
      found.push(`${what}: threw ${error.message}`);
    }
  };
  const parse = (text) => mod.parseDocument(text);
  const only = (text) => parse(text).blocks[0];
  const kinds = (text) => inlinesOf(parse(text)).map((n) => n.kind);

  // headings: GitHub's slug, duplicates numbered, the ampersand and the dot gone
  check('a slug', parse('# 4.8 Bioactivity & Properties').headings[0].slug, '48-bioactivity--properties');
  check('a slug with a dash and a parenthesis', parse('# FunSuite-BGC-NP — Features (opt-in)').headings[0].slug, 'funsuite-bgc-np--features-opt-in');
  check('duplicate slugs', parse('# A\n\n## A\n\n### A').headings.map((h) => h.slug), ['a', 'a-1', 'a-2']);
  check('heading levels', parse('# A\n## B\n###### C').headings.map((h) => h.level), [1, 2, 6]);
  // rules: the id, and the mention of one in running text
  const rules = parse('**X-1 First.** Text.\n\n**X-2 Second.** See X-1 and X-2, and Y-9.\n');
  check('rule ids', rules.ruleIds, ['X-1', 'X-2']);
  check('a rule paragraph', rules.blocks.map((b) => b.ruleId), ['X-1', 'X-2']);
  check('a reference to another rule, none to itself or to an undefined id', inlinesOf(rules).filter((n) => n.kind === 'ruleRef').map((n) => n.id), ['X-1']);
  check('a paragraph that is not a rule', only('**Note.** X-1 text').ruleId, null);
  // inline marks
  check('bold, italics, code', kinds('a **b** *c* `d`'), ['text', 'strong', 'text', 'text', 'em', 'text', 'text', 'code']);
  check('code keeps its marks', inlinesOf(parse('`**not bold** and [x](y)`')).map((n) => [n.kind, n.text]), [['code', '**not bold** and [x](y)']]);
  check('two stars around spaces are text', kinds('2 * 3 * 4'), ['text']);
  check('an unclosed bold is text', inlinesOf(parse('a **b')).map((n) => n.text).join(''), 'a **b');
  check('an escape', inlinesOf(parse('a \\* b')).map((n) => n.text).join(''), 'a * b');
  check('bold with a code span that holds stars', inlinesOf(parse('**a `**` b**')).map((n) => n.kind), ['strong', 'text', 'code', 'text']);
  // links
  const link = (md) => inlinesOf(parse(md)).filter((n) => n.kind === 'link' || n.kind === 'section');
  check('a web link', link('[x](https://example.org/a?b=c)').map((n) => [n.kind, n.url]), [['link', 'https://example.org/a?b=c']]);
  check('a link to a heading', link('# T\n\n[x](#t)').map((n) => [n.kind, n.slug]), [['section', 't']]);
  for (const bad of [
    '[x](javascript:alert(1))',
    '[x](JaVaScRiPt:alert(1))',
    '[x](  javascript:alert(1))',
    '[x](data:text/html,<script>alert(1)</script>)',
    '[x](vbscript:msgbox)',
    '[x](file:///etc/passwd)',
    '[x](//evil.example/a)',
    '[x](../README.md)',
    '[x](gene_prediction.md)',
    '[x](#no-such-heading)',
    '[x](https://exa mple.org)',
    '[x](https://example.org/a\u0001b)',
  ]) {
    check(`no link for ${bad}`, link(bad).length, 0);
  }
  check('a link whose address is refused keeps its words', inlinesOf(parse('[the words](javascript:alert(1))')).map((n) => n.text).join(''), 'the words');
  check('a link inside a link label is text', link('[a [b](https://example.org/b)](https://example.org/a)').length, 1);
  // raw markup stays text
  check('raw html is text', inlinesOf(parse('<script>alert(1)</script> <img src=x onerror=alert(1)>')).map((n) => [n.kind, n.text]), [['text', '<script>alert(1)</script> <img src=x onerror=alert(1)>']]);
  check('raw html in a table cell is text', parse('| a |\n| - |\n| <b onclick=x>y</b> |').blocks[0].rows[0][0].map((n) => [n.kind, n.text]), [['text', '<b onclick=x>y</b>']]);
  // blocks
  const table = parse('| a | b |\n| :- | -: |\n| 1 | `x \\| y` |\n| 2 |\n').blocks[0];
  check('a table', [table.kind, table.header.length, table.align, table.rows.length, table.rows.map((r) => r.length)], ['table', 2, ['left', 'right'], 2, [2, 2]]);
  check('an escaped pipe stays in its cell', table.rows[0][1].map((n) => n.text), ['x | y']);
  const code = parse('```text\n  a **b**\n```\n\nafter').blocks;
  check('a fenced block keeps its text', [code[0].kind, code[0].text, code[0].info, code[1].kind], ['code', '  a **b**', 'text', 'paragraph']);
  const lists = parse('1. one\n2. two\n   - nested\n   - nested two\n3. three\n\n- a\n- b\n').blocks;
  check('lists', () => lists.map((b) => [b.kind, b.ordered, b.items.length]), [['list', true, 3], ['list', false, 2]]);
  check('a nested list', () => [lists[0].items[1].blocks.length, lists[0].items[1].blocks[0].kind, lists[0].items[1].blocks[0].items.length], [1, 'list', 2]);
  check('a paragraph continues over lines', only('one\ntwo\nthree').children.map((n) => n.text), ['one two three']);
  check('a rule line is a break', parse('a\n\n---\n\nb').blocks.map((b) => b.kind), ['paragraph', 'break', 'paragraph']);
  check('nothing throws on junk', parse('|\n|||\n```\n[[[\n**\n*\n`\n\\').blocks.length > 0, true);
  return found;
}

describe('The reader of the rules document (utils/markdownDocument.ts)', () => {
  const doc = reader.parseDocument(DOCUMENT);

  it('passes its own battery', () => {
    assert.deepStrictEqual(readerFindings(reader), []);
  });

  it('finds every rule the file defines, once, in order', () => {
    assert.ok(RAW_RULE_IDS.length >= 100, 'the document defines its rules with `**ID Title.**` paragraphs');
    assert.deepStrictEqual(doc.ruleIds, RAW_RULE_IDS);
    assert.strictEqual(new Set(doc.ruleIds).size, doc.ruleIds.length, 'a rule id is defined once');
    const paragraphs = [];
    walk(doc.blocks, (block) => block.kind === 'paragraph' && block.ruleId !== null && paragraphs.push(block));
    assert.deepStrictEqual(paragraphs.map((p) => p.ruleId), RAW_RULE_IDS);
    for (const p of paragraphs) {
      assert.strictEqual(p.children[0].kind, 'strong', `${p.ruleId} starts with its bold title`);
      assert.ok(reader.plainText(p.children[0].children).startsWith(p.ruleId), `${p.ruleId} is the first word of its title`);
    }
    // the prefixes the document explains under "How to read a rule" all have rules
    for (const prefix of ['GP', 'BM', 'BA', 'VX', 'RS', 'CS', 'CJ', 'CC', 'BP', 'X', 'WB', 'N']) {
      assert.ok(doc.ruleIds.some((id) => id.startsWith(`${prefix}-`)), `rules ${prefix}-`);
    }
    for (const id of ['GP-1', 'BA-12', 'CS-15', 'CC-10', 'WB-2', 'X-7', 'N-1']) assert.ok(doc.ruleIds.includes(id), id);
  });

  it('finds every heading with its slug, and every slug is the one GitHub makes and is unique', () => {
    assert.strictEqual(doc.headings.length, RAW_HEADINGS.length);
    assert.deepStrictEqual(doc.headings.map((h) => h.level), RAW_HEADINGS.map((line) => /^#+/.exec(line)[0].length));
    assert.strictEqual(new Set(doc.headings.map((h) => h.slug)).size, doc.headings.length);
    for (const h of doc.headings) assert.match(h.slug, /^[\p{L}\p{N}_-]+$/u, `the slug of "${h.text}"`);
    assert.strictEqual(doc.headings.find((h) => h.text === '4.8 Bioactivity & Properties').slug, '48-bioactivity--properties');
    assert.strictEqual(doc.headings[0].level, 1, 'the first heading is the title');
    assert.strictEqual(doc.headings.filter((h) => h.level === 1).length, 1, 'one title');
  });

  it('turns every contents link into a link to a heading of the document, and none into anything else', () => {
    assert.ok(RAW_CONTENT_LINKS.length >= 10, 'the document has a contents list');
    const slugs = new Set(doc.headings.map((h) => h.slug));
    for (const slug of RAW_CONTENT_LINKS) assert.ok(slugs.has(slug), `the contents link #${slug} names a heading`);
    const sections = inlinesOf(doc).filter((n) => n.kind === 'section');
    assert.deepStrictEqual(sections.map((n) => n.slug).sort(), [...RAW_CONTENT_LINKS].sort());
  });

  it('keeps no link but a web address, a heading and a rule: the files other documents are named in lose their link and keep their words', () => {
    const links = inlinesOf(doc).filter((n) => n.kind === 'link');
    for (const l of links) assert.match(l.url, /^https?:\/\//);
    const relative = [...DOCUMENT.matchAll(/\[([^\]]+)\]\((?!#|https?:)([^)]+)\)/g)];
    assert.ok(relative.length > 10, 'the document names other files of the repository');
    assert.strictEqual(links.length, [...DOCUMENT.matchAll(/\]\(https?:\/\//g)].length);
    const all = JSON.stringify(doc);
    assert.ok(!all.includes('"url":"gene_prediction.md"') && !all.includes('"url":"../README.md"'));
  });

  it('reads every table whole: the header, the same number of cells in every row, one table for each separator row of the file', () => {
    const tables = [];
    walk(doc.blocks, (block) => block.kind === 'table' && tables.push(block));
    assert.strictEqual(tables.length, RAW_TABLES);
    for (const t of tables) {
      assert.ok(t.header.length >= 2 && t.rows.length >= 1);
      for (const row of t.rows) assert.strictEqual(row.length, t.header.length);
    }
    const inputs = tables.find((t) => reader.plainText(t.header[0]) === 'Input');
    assert.deepStrictEqual(inputs.header.map((c) => reader.plainText(c)), ['Input', 'What it is', 'Where the rule is']);
  });

  it('keeps the diagram, the nested contents list and the numbered list of the web section', () => {
    const code = [];
    walk(doc.blocks, (block) => block.kind === 'code' && code.push(block));
    assert.strictEqual(code.length, 1);
    assert.ok(code[0].text.includes('Chemical Classification') && code[0].text.includes('└'), 'the box-drawing characters are kept');
    const contents = doc.blocks.find((b) => b.kind === 'list' && b.ordered);
    assert.strictEqual(contents.items.length, 7);
    assert.strictEqual(contents.items[3].blocks[0].items.length, 9, 'section 4 lists its nine subsections');
    const numbered = [];
    walk(doc.blocks, (block) => block.kind === 'list' && block.ordered && block.items.length === 7 && numbered.push(block));
    assert.strictEqual(numbered.length, 2, 'the contents and the seven statements of the opened folders');
  });

  it('leaves no Markdown mark in any text: no bold, no code span, no link syntax, no escape', () => {
    const left = inlinesOf(doc).filter((n) => n.kind === 'text' && /\*\*|`|\]\(|\\[*_`\[\]]/.test(n.text));
    assert.deepStrictEqual(left.map((n) => n.text.slice(0, 80)), []);
  });

  it('makes the mentions of other rules links, and the document\'s own sentence about them reads whole', () => {
    const n1 = doc.blocks.find((b) => b.kind === 'paragraph' && b.ruleId === 'N-1');
    const refs = n1.children.filter((n) => n.kind === 'ruleRef').map((n) => n.id);
    assert.deepStrictEqual(refs, ['BM-11', 'BA-31', 'BA-37']);
    for (const ref of inlinesOf(doc).filter((n) => n.kind === 'ruleRef')) assert.ok(doc.ruleIds.includes(ref.id), `${ref.id} is defined`);
    assert.ok(reader.plainText(n1.children).startsWith('N-1 Similarity is not identification.'));
  });

  it('reads the whole document in well under a second', () => {
    const t0 = performance.now();
    for (let i = 0; i < 3; i++) reader.parseDocument(DOCUMENT);
    assert.ok((performance.now() - t0) / 3 < 1000);
  });
});

describe('The reader over hostile input', () => {
  const hostile = [
    '# <script>alert(1)</script>',
    '',
    '<img src=x onerror=alert(1)> <iframe srcdoc="x"></iframe>',
    '',
    '[click](javascript:alert(document.cookie)) [d](data:text/html;base64,PHNjcmlwdD4=) [ok](https://example.org/path "title")',
    '',
    '| <b>h</b> | b |',
    '| - | - |',
    '| <a href="javascript:x">c</a> | `<script>` |',
    '',
    '- <svg onload=alert(1)>',
    '',
    '```html',
    '<script>alert(1)</script>',
    '```',
    '',
  ].join('\n');
  const doc = reader.parseDocument(hostile);

  it('keeps every piece of raw HTML as text, and makes no element of it', () => {
    const nodes = inlinesOf(doc);
    assert.deepStrictEqual([...new Set(nodes.map((n) => n.kind))].sort(), ['code', 'link', 'text']);
    assert.ok(nodes.some((n) => n.kind === 'text' && n.text.includes('<img src=x onerror=alert(1)>')));
    assert.ok(nodes.some((n) => n.kind === 'text' && n.text.includes('<svg onload=alert(1)>')));
    assert.strictEqual(doc.blocks.find((b) => b.kind === 'code').text, '<script>alert(1)</script>');
  });

  it('links only the web address', () => {
    const links = inlinesOf(doc).filter((n) => n.kind === 'link');
    assert.deepStrictEqual(links.map((l) => l.url), ['https://example.org/path']);
  });

  it('never throws, whatever the text', () => {
    for (const text of ['', '\u0000', '[', ']', '[](', '[]()', '[x](', '`'.repeat(5), '*'.repeat(1001), '[['.repeat(2000), '| a |\n|', '1. '.repeat(500), '- '.repeat(500) + 'x', '\r\n\r\n', '# '.repeat(100)]) {
      assert.doesNotThrow(() => reader.parseDocument(text), JSON.stringify(text.slice(0, 20)));
    }
    assert.strictEqual(reader.parseDocument('').blocks.length, 0);
  });

  it('answers one paragraph of plain text when the text cannot be read, never an exception', async () => {
    const broken = await mutant('markdownDocument.ts', ["const lines = source.replace(/\\r\\n?/g, '\\n')", "const lines = (() => { throw new RangeError('stack'); })() ?? source.replace(/\\r\\n?/g, '\\n')"]);
    const out = broken.parseDocument('# Title\n\ntext');
    assert.deepStrictEqual(out.blocks.map((b) => b.kind), ['paragraph']);
    assert.strictEqual(out.blocks[0].children[0].text, '# Title\n\ntext');
  });
});

describe('The address of the rules page (utils/rulesRoute.ts)', () => {
  const routeFindings = (mod) => {
    const found = [];
    const check = (what, actual, expected) => {
      if (JSON.stringify(actual) !== JSON.stringify(expected)) found.push(`${what}: ${JSON.stringify(actual)}, expected ${JSON.stringify(expected)}`);
    };
    check('the route', mod.RULES_ROUTE, '#/rules');
    check('a rule route', mod.ruleRoute('CS-15'), '#/rules?rule=CS-15');
    check('a section route', mod.sectionRoute('42-bgc-annotate'), '#/rules?section=42-bgc-annotate');
    check('no target', mod.rulesRouteFor(null), '#/rules');
    check('the page alone', mod.parseRulesRoute('#/rules'), { target: null });
    check('the page with an empty query', mod.parseRulesRoute('#/rules?'), { target: null });
    check('a rule', mod.parseRulesRoute('#/rules?rule=CS-15'), { target: { kind: 'rule', id: 'CS-15' } });
    check('a section', mod.parseRulesRoute('#/rules?section=42-bgc-annotate'), { target: { kind: 'section', slug: '42-bgc-annotate' } });
    check('the rule wins', mod.parseRulesRoute('#/rules?section=a&rule=X-1'), { target: { kind: 'rule', id: 'X-1' } });
    check('an empty rule is none', mod.parseRulesRoute('#/rules?rule='), { target: null });
    check('an unknown parameter is none', mod.parseRulesRoute('#/rules?x=1'), { target: null });
    check('a percent-encoded value', mod.parseRulesRoute('#/rules?rule=%47P-1'), { target: { kind: 'rule', id: 'GP-1' } });
    for (const other of ['#/rulesx', '#/rules/x', '#/rule', '#/', '#/help', '', '#/rules#', 'rules']) check(`${other} is no rules route`, mod.parseRulesRoute(other), null);
    check('anchor of a rule', mod.anchorIdOf({ kind: 'rule', id: 'GP-1' }), 'rule-GP-1');
    check('anchor of a section', mod.anchorIdOf({ kind: 'section', slug: 'contents' }), 'rules-doc-contents');
    check('an echo is cut', mod.echoOf('x'.repeat(100)).length, 61);
    check('a short echo is whole', mod.echoOf('GP-1'), 'GP-1');
    check('the id pattern', ['GP-1', 'X-7', 'BA-12'].every((id) => mod.RULE_ID_PATTERN.test(id)) && !['gp-1', 'GPXX-1', 'X-', '1-X'].some((id) => mod.RULE_ID_PATTERN.test(id)), true);
    return found;
  };

  it('names the page, a rule and a section, and nothing else', () => {
    assert.deepStrictEqual(routeFindings(route), []);
  });

  it('is the route App.tsx draws, before any dataset has loaded', () => {
    const app = fs.readFileSync(path.join(src, 'App.tsx'), 'utf-8');
    const at = app.indexOf('parseRulesRoute(currentRoute)');
    assert.ok(at > 0 && at < app.indexOf('switch (place.stage)'), 'the page needs no dataset, so it is matched before the loading and error screens');
    assert.match(app, /parseRulesRoute\(currentRoute\) !== null\) \{\s*return <RulesPage route=\{currentRoute\} \/>;/);
  });

  it('every anchor id the view writes is the one the address scrolls to', () => {
    const view = fs.readFileSync(path.join(src, 'components', 'rules', 'RulesDocumentView.tsx'), 'utf-8');
    assert.ok(view.includes('id={`${RULE_ANCHOR_PREFIX}${block.ruleId}`}') && view.includes('id={`${SECTION_ANCHOR_PREFIX}${block.slug}`}'));
    assert.ok(view.includes('anchorIdOf(target)'));
  });
});

describe('What the page says around the document (utils/rulesDocument.ts)', () => {
  const doc = reader.parseDocument(DOCUMENT);
  const headers = (map) => ({ get: (name) => map[name] ?? null });

  it('words the code the document belongs to, from what the server sent', () => {
    const source = around.rulesDocumentSource(headers({ 'X-FunSuite-Version': '0.2.0', 'X-FunSuite-Commit': '6f857f15a1b2c3d4e5f60718293a4b5c6d7e8f90', 'X-FunSuite-Dirty': 'false' }));
    assert.deepStrictEqual(source, { version: '0.2.0', commit: '6f857f15a1b2c3d4e5f60718293a4b5c6d7e8f90', dirty: false });
    assert.strictEqual(around.sourceWords(source), 'FunSuite-BGC-NP 0.2.0, commit 6f857f15a1b2');
    assert.strictEqual(around.sourceWords({ ...source, dirty: true }), 'FunSuite-BGC-NP 0.2.0, commit 6f857f15a1b2 (uncommitted changes)');
    assert.strictEqual(around.sourceWords({ version: '0.2.0', commit: 'not_available', dirty: null }), 'FunSuite-BGC-NP 0.2.0');
    assert.strictEqual(around.sourceWords({ version: null, commit: null, dirty: null }), null);
    assert.strictEqual(around.sourceWords(null), null);
    assert.deepStrictEqual(around.rulesDocumentSource(headers({})), { version: null, commit: null, dirty: null });
    assert.strictEqual(around.rulesDocumentSource(headers({ 'X-FunSuite-Dirty': 'not_available' })).dirty, null);
  });

  it('says one line for an address that names a rule or section the document does not have, and nothing for one it has', () => {
    assert.strictEqual(around.targetProblem(doc, null), null);
    assert.strictEqual(around.targetProblem(doc, { kind: 'rule', id: 'CS-15' }), null);
    assert.strictEqual(around.targetProblem(doc, { kind: 'section', slug: 'contents' }), null);
    assert.strictEqual(around.targetProblem(doc, { kind: 'rule', id: 'ZZ-99' }), 'Rule "ZZ-99" is not in this document.');
    assert.strictEqual(around.targetProblem(doc, { kind: 'section', slug: 'nowhere' }), 'Section "nowhere" is not in this document.');
    assert.ok(around.targetProblem(doc, { kind: 'rule', id: 'x'.repeat(500) }).length < 100, 'a long address is cut, not printed whole');
  });
});

/** The .ts and .tsx files of the running app (not its tests). */
function appSources() {
  const out = [];
  const visit = (dir) => {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        if (entry.name !== 'tests') visit(full);
      } else if (/\.tsx?$/.test(entry.name)) out.push(full);
    }
  };
  visit(src);
  return out;
}

/** What is wrong with the rule ids a set of sources cite: every `<RuleLink id="...">` is a string in the source naming a rule the document defines. */
function ruleLinkFindings(sources, ruleIds) {
  const found = [];
  const defined = new Set(ruleIds);
  for (const [file, text] of Object.entries(sources)) {
    for (const match of text.matchAll(/<RuleLink\b([^>]*)\/?>/g)) {
      const literal = /\bid="([^"]*)"/.exec(match[1]);
      if (literal === null) found.push(`${file}: a RuleLink whose id is not a string written in the source (${match[0].slice(0, 60)})`);
      else if (!defined.has(literal[1])) found.push(`${file}: <RuleLink id="${literal[1]}"> names a rule the document does not define`);
    }
    for (const match of text.matchAll(/#\/rules\?rule=([A-Z]{1,3}-\d+)/g)) {
      if (!defined.has(match[1])) found.push(`${file}: the address ${match[0]} names a rule the document does not define`);
    }
    // T772b: a rule is never named as plain text in a string or a JSX text ("rule BM-11"): it is a RuleLink (comments may name one)
    const code = text.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '').replace(/\s\/\/.*$/gm, '');
    for (const match of code.matchAll(/\b[Rr]ules?\s+(?:GP|BM|BA|VX|RS|CS|CJ|CC|BP|WB|X|N)-\d+\b/g)) found.push(`${file}: the rule id is plain text, not a RuleLink (${match[0]})`);
  }
  return found;
}

describe('Every rule a page cites is a rule the document defines', () => {
  const ids = reader.parseDocument(DOCUMENT).ruleIds;
  const sources = Object.fromEntries(appSources().map((file) => [path.relative(src, file), fs.readFileSync(file, 'utf-8')]));

  it('names only defined rules in the app', () => {
    assert.deepStrictEqual(ruleLinkFindings(sources, ids), []);
  });

  it('has the component that makes the link, once', () => {
    const link = fs.readFileSync(path.join(src, 'components', 'common', 'RuleLink.tsx'), 'utf-8');
    assert.match(link, /export const RuleLink: React\.FC<\{ id: string \}>/);
    assert.ok(link.includes('href={ruleRoute(id)}') && link.includes('Rule {id}'));
  });

  it('is not defeated: an id the document lacks, a dynamic id and a typed address are caught (the scan itself)', () => {
    const base = { 'pages/A.tsx': '<p><RuleLink id="CS-15" /> and <RuleLink id="GP-1"/></p>' };
    assert.deepStrictEqual(ruleLinkFindings(base, ids), []);
    const caught = (extra) => ruleLinkFindings({ ...base, 'pages/B.tsx': extra }, ids);
    assert.ok(caught('<RuleLink id="ZZ-99" />').some((f) => f.includes('ZZ-99')));
    assert.ok(caught('<RuleLink id="CS-9999" />').some((f) => f.includes('CS-9999')));
    assert.ok(caught('<RuleLink id={ruleId} />').some((f) => f.includes('not a string')));
    assert.ok(caught('<RuleLink />').some((f) => f.includes('not a string')));
    assert.ok(caught('<a href="#/rules?rule=BA-9999">x</a>').some((f) => f.includes('BA-9999')));
    assert.deepStrictEqual(caught('<a href="#/rules?rule=BA-12">x</a>'), []);
    assert.ok(caught("const w = 'rule BM-11';").some((f) => f.includes('plain text')));
    assert.ok(caught('<span>Rule CS-15</span>').some((f) => f.includes('plain text')));
    assert.deepStrictEqual(caught('// rule BM-11 holds it\n/* rules BA-31 to BA-37 */ const w = 1;'), [], 'a comment may name a rule');
  });
});

describe('Mutants of the reader and of the address', () => {
  const MUTANTS = [
    ['a link to any scheme', [['!/^https?:\\/\\//i.test(candidate) || /[\\s\\u0000-\\u001f\\u007f]/.test(candidate)', '/[\\s]/.test(candidate)'], ["parsed.protocol === 'http:' || parsed.protocol === 'https:' ? parsed.href : null", 'parsed.href']]],
    ['a link address with a control character', [['|| /[\\s\\u0000-\\u001f\\u007f]/.test(candidate)', '']]],
    ["a link to any heading, known or not", [["address.startsWith('#') && ctx.slugs.has(address.slice(1))", "address.startsWith('#')"]]],
    ['a link address with a space', [['(\\S+)(?:\\s+(?:"[^"]*"|\'[^\']*\'))?$/.exec', '([^)]+)$/.exec']]],
    ['a slug that keeps the ampersand', [[".replace(/[^\\p{L}\\p{N} _-]/gu, '')", ".replace(/[^\\p{L}\\p{N} _&-]/gu, '')"]]],
    ['duplicate slugs not numbered', [['const slug = count === 0 ? base : `${base}-${count}`;', 'const slug = base;']]],
    ['a rule that needs a letter after its id', [['/^\\*\\*([A-Z]{1,3}-\\d+)[ .]/', '/^\\*\\*([A-Z]{1,3}-\\d+)[ .]X/']]],
    ['a rule referring to itself', [['id === ctx.selfId', 'false']]],
    ['every id a reference', [['!ctx.ruleIds.has(id) ||', '']]],
    ['code spans not read', [["if (ch === '`') {\n      let run = 0;\n      while (src[i + run] === '`') run++;\n      const close = closingBackticks(src, i + run, run);\n      if (close === -1) {", "if (ch === '\\u0001') {\n      let run = 0;\n      while (src[i + run] === '`') run++;\n      const close = closingBackticks(src, i + run, run);\n      if (close === -1) {"]]],
    ['escapes not read', [["if (ch === '\\\\' && i + 1 < src.length && ASCII_PUNCTUATION.includes(src[i + 1])) {", "if (ch === '\\u0001') {"]]],
    ['emphasis around spaces', [['!/^\\s/.test(inner) && !/\\s$/.test(inner)', 'true']]],
    ['table rows not padded', [["rows.push(Array.from({ length: header.length }, (_, c) => cells[c] ?? ''));", 'rows.push(cells);']]],
    ['pipes not escapable', [["if (body[i] === '\\\\' && body[i + 1] === '|') {", "if (body[i] === '\\u0001') {"]]],
    ['a list that stops at its first item', [['if (!goesOn) break;', 'break;']]],
    ['nested lists flattened', [['if (indentOf(line) >= offset) {', 'if (indentOf(line) >= 1000) {']]],
    ['fences not read', [['const fence = FENCE.exec(line);', 'const fence = null as RegExpExecArray | null;']]],
    ['the characters of raw HTML dropped', [["    text += ch;\n    i++;\n  }\n  flush();\n  return out;", "    text += ch === '<' ? '' : ch;\n    i++;\n  }\n  flush();\n  return out;"]]],
  ];
  for (const [what, pairs] of MUTANTS) {
    it(`notices ${what}`, async () => {
      const mod = await mutant('markdownDocument.ts', ...pairs);
      assert.notDeepStrictEqual(readerFindings(mod), [], `the battery missed: ${what}`);
    });
  }

  const ROUTE_MUTANTS = [
    ['the rule parameter ignored', [["const rule = params.get('rule');", 'const rule = null as string | null;']]],
    ['the section parameter ignored', [["const section = params.get('section');", 'const section = null as string | null;']]],
    ['a prefix match', [["if (route !== RULES_ROUTE && !route.startsWith(`${RULES_ROUTE}?`)) return null;", 'if (!route.startsWith(RULES_ROUTE)) return null;']]],
    ['an unencoded id', [['return `${RULES_ROUTE}?rule=${encodeURIComponent(id)}`;', 'return `${RULES_ROUTE}?rule=${id}`;']]],
    ['no cut of a long echo', [['return chars.length > TARGET_ECHO_MAX ?', 'return chars.length > 1e9 ?']]],
    ['a rule anchor under the section prefix', [['`${RULE_ANCHOR_PREFIX}${target.id}`', '`${SECTION_ANCHOR_PREFIX}${target.id}`']]],
  ];
  for (const [what, pairs] of ROUTE_MUTANTS) {
    it(`notices, in the address, ${what}`, async () => {
      const mod = await mutant('rulesRoute.ts', ...pairs);
      const found = [];
      const t = (name, actual, expected) => JSON.stringify(actual) !== JSON.stringify(expected) && found.push(name);
      t('rule', mod.parseRulesRoute('#/rules?rule=CS-15'), { target: { kind: 'rule', id: 'CS-15' } });
      t('section', mod.parseRulesRoute('#/rules?section=contents'), { target: { kind: 'section', slug: 'contents' } });
      t('prefix', mod.parseRulesRoute('#/rulesx'), null);
      t('encoded', mod.ruleRoute('A B'), '#/rules?rule=A%20B');
      t('echo', mod.echoOf('x'.repeat(100)).length, 61);
      t('anchor', mod.anchorIdOf({ kind: 'rule', id: 'GP-1' }), 'rule-GP-1');
      assert.notDeepStrictEqual(found, [], `the battery missed: ${what}`);
    });
  }
});
