// T444: the cell that says what the MIBiG search found for a BGC, RENDERED (Vite's own `ssrLoadModule` and `react-dom/server`, as `resistanceRender.test.mjs` does) over the records the real
// search wrote (`mibigBgcSearch.records.json`). What it pins (board decision 73, "focus on data"): a BGC the search covered and gave no hit says "No reference match"; a BGC the search had no protein
// to send for says "Not assessed" with one short line (`Not searched: no protein to send`) and the producer's reason as the chip's tooltip, never "No reference match" and never a novelty claim;
// a report written before T444 keeps its old words; and no component is drawn empty.
import { after, before, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { createServer } from 'vite';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { emptyComponents, fullText, parseHtml } from './htmlReader.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const records = JSON.parse(fs.readFileSync(path.join(here, 'mibigBgcSearch.records.json'), 'utf-8'));
const clone = (value) => JSON.parse(JSON.stringify(value));
const decode = (value) => value.replace(/&#x27;/g, "'").replace(/&amp;/g, '&').replace(/&quot;/g, '"');

const REPORT_RAN = { metadata: { mibig_blast: { status: 'completed', method: 'upstream:antismash-kcb-algorithm@8.0.4', summary: 'MIBiG search: 0 BGC(s) ranked', outcome: 'diamond_returned_no_rows' } }, bgcs: [] };
const REPORT_SKIPPED = { metadata: { mibig_blast: { status: 'skipped', reason: 'the MIBiG search was skipped on request (--skip-mibig-blast)' } }, bgcs: [] };

describe('the MIBiG cell tells "searched, no hit" from "not searched" (T444)', () => {
  let vite;
  const cell = async (record, report = REPORT_RAN) => {
    const mod = await vite.ssrLoadModule('/src/components/common/KnownClusterCell.tsx');
    return renderToStaticMarkup(React.createElement(mod.KnownClusterCell, { bgc: clone(record), report }));
  };
  before(async () => {
    vite = await createServer({
      root: webRoot,
      configFile: false,
      appType: 'custom',
      logLevel: 'silent',
      server: { middlewareMode: true, hmr: false, watch: null },
      optimizeDeps: { noDiscovery: true },
      esbuild: { jsx: 'automatic' },
      css: { postcss: { plugins: [] } },
    });
  });
  after(async () => {
    await vite?.close();
  });
  const text = (html) => fullText(parseHtml(html)).replace(/\s+/g, ' ');

  it('a BGC the search covered and gave no hit is "No reference match", as before', async () => {
    const html = await cell(records.searched);
    assert.match(html, /data-status="no_reference_match"/);
    assert.strictEqual(text(html).trim(), 'No reference match');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('a BGC the search had no protein to send for is "Not assessed" with one short line, and the reason is the chip\'s tooltip', async () => {
    for (const [name, reason] of [
      ['not_searched_untranslatable', 'no protein to search: 1 CDS without a derivable translation (first: ONLY, no /translation and none can be derived: internal stop codon)'],
      ['not_searched_no_cds', 'no protein to search: neither its region GenBank nor the assembly holds a CDS inside its span'],
    ]) {
      const html = await cell(records[name]);
      assert.match(html, /data-status="not_assessed"/, name);
      assert.strictEqual(text(html).trim(), 'Not assessed Not searched: no protein to send', name);
      const title = decode(html.match(/<span data-testid="known-cluster-chip"[^>]* title="([^"]*)"/)[1]);
      assert.ok(title.includes(`${reason.charAt(0).toUpperCase()}${reason.slice(1)}.`), `${name}: the tooltip carries the producer's reason`);
      assert.ok(!/No reference match|No qualifying match/.test(html), name);
      assert.ok(!/novel/i.test(html.replace(/evidence of novelty/g, '')), name);
      assert.deepStrictEqual(emptyComponents(html), [], name);
    }
  });

  it('keeps the words of a report written before T444 and of a search that was skipped', async () => {
    const { mibig_search: _dropped, ...older } = records.not_searched_no_cds;
    assert.match(await cell(older), /data-status="no_reference_match"/, 'no per-BGC record: nothing is inferred');
    const skipped = await cell(records.not_searched_no_cds, REPORT_SKIPPED);
    assert.match(skipped, /data-status="not_assessed"/);
    assert.strictEqual(text(skipped).trim(), 'Not assessed MIBiG search skipped');
  });
});
