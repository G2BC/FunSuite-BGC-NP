import test from 'node:test';
import assert from 'node:assert/strict';
import { FINAL_DIR, FINAL_NOT_SERVED, FINAL_ROLE_WORDS, finalFailed, finalFromResponse, finalHasGenbank } from '../utils/finalOutputFiles.ts';

// The roles `final_output.ROLES` writes (T620, T628 added `starship_components`): each has words, so no listed file is shown with an invented meaning. The list is read from
// the producer's own table, never retyped.
import { readFileSync } from 'node:fs';
const finalOutputPy = readFileSync(new URL('../../../src/funsuite_bgc_np/final_output.py', import.meta.url), 'utf-8');
const rolesBlock = finalOutputPy.slice(finalOutputPy.indexOf('\nROLES = {'), finalOutputPy.indexOf('\n}\n', finalOutputPy.indexOf('\nROLES = {')));
const SERVER_ROLES = [...rolesBlock.matchAll(/^ {4}"(\w+)":/gm)].map((m) => m[1]);

test('every role the server writes has its words, and no role is worded that the server does not write', () => {
  assert.ok(SERVER_ROLES.length >= 11 && SERVER_ROLES.includes('starship_components'), `read ${SERVER_ROLES.join(', ')} from final_output.py`);
  for (const role of SERVER_ROLES) assert.ok(FINAL_ROLE_WORDS[role]?.label && FINAL_ROLE_WORDS[role]?.meaning, role);
  assert.deepEqual(Object.keys(FINAL_ROLE_WORDS).sort(), [...SERVER_ROLES].sort());
});

test("the Starship roles say what the server's table says (T628)", () => {
  assert.match(FINAL_ROLE_WORDS.starship_components.meaning, /six gene families/);
  assert.match(FINAL_ROLE_WORDS.starship_components.meaning, /intact, disrupted, truncated or remnant/);
  assert.match(FINAL_ROLE_WORDS.starship_summary.meaning, /every starfish captain call with its family and state/);
  assert.match(FINAL_ROLE_WORDS.starship_summary.meaning, /none is chosen as the captain/);
  assert.match(finalOutputPy, /"starship_components": "one row per Starship component: a locus of one of starfish's six gene families/);
});

test('a listing becomes rows with the server sizes; an entry the server does not write is left out', () => {
  const view = finalFromResponse({
    sample: 'S', dir: 'h_final_output',
    files: [
      { name: 'S.gbk', role: 'gbk', size_bytes: 2048, sha256: 'x' },
      { name: 'S.json', role: 'json', size_bytes: 12 },
      { name: 'odd.bin', role: 'unknown-role', size_bytes: 1 },
      { role: 'gff3', size_bytes: 1 },
      { name: 'neg', role: 'gff3', size_bytes: -1 },
      'not an object',
    ],
  });
  assert.equal(view.state, 'listed');
  assert.equal(view.dir, FINAL_DIR);
  assert.deepEqual(view.files.map((f) => [f.name, f.size]), [['S.gbk', '2.0 KiB'], ['S.json', '12 bytes'], ['odd.bin', '1 byte']]);
  assert.equal(view.files[2].meaning, ''); // an unknown role is shown by its name, with no invented meaning
});

test('a refusal and an empty or malformed answer are errors in the server words, never a silent empty list', () => {
  assert.equal(finalFailed('Sample has no final output: run `funsuite export S`').state, 'error');
  assert.match(finalFailed('Sample has no final output: run `funsuite export S`').note, /funsuite export S/);
  assert.equal(finalFromResponse({ files: [] }).state, 'error');
  assert.equal(finalFromResponse(null).state, 'error');
  assert.match(FINAL_NOT_SERVED, /h_final_output\//);
});

// ---- rendered (T621): the real listing (`list_files`, the server's own) of a real `funsuite export` of the Starship SSB000756.1 (`finalOutput.listing.json`, T628: it holds the components table), through the real components
import { after, before, describe, it as spec } from 'node:test';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createServer } from 'vite';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { emptyComponents, fullText, parseHtml } from './htmlReader.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const listing = JSON.parse(fs.readFileSync(path.join(here, 'finalOutput.listing.json'), 'utf-8'));
let vite;
let load;
// T808 retired the Final output card with the whole-sample page that drew it: the dashboards' `Files` menu (`components/dashboard/FilesMenu.tsx`, T801) offers the same files, drawn open here
const render = async (view, sampleId = 'SSB000756.1') => {
  const mod = await load('components/dashboard/FilesMenu.tsx');
  return renderToStaticMarkup(React.createElement(mod.FilesMenu, { sampleId, view, initiallyOpen: true }));
};

describe('the final output as the dashboards\' Files menu (T621, T801)', () => {
  before(async () => {
    vite = await createServer({
      root: path.resolve(here, '..', '..'), configFile: false, plugins: [], appType: 'custom', logLevel: 'silent',
      server: { middlewareMode: true, hmr: false, watch: null }, optimizeDeps: { noDiscovery: true }, esbuild: { jsx: 'automatic' }, css: { postcss: { plugins: [] } },
    });
    load = (file) => vite.ssrLoadModule(`/src/${file}`);
  });
  after(async () => { await vite.close(); });

  spec('offers each listed file as a plain download link with its size, and nothing else', async () => {
    const view = finalFromResponse(listing);
    assert.equal(view.state, 'listed');
    const html = await render(view);
    assert.deepEqual(emptyComponents(html), []);
    const links = [...html.matchAll(/<a href="([^"]+)" download/g)].map((m) => m[1]);
    // the menu lists the files in the order of the roles (`FINAL_ROLE_WORDS`), so the links are compared as a set
    assert.deepEqual([...links].sort(), listing.files.map((f) => `/api/results/final-output?sample=SSB000756.1&amp;file=${encodeURIComponent(f.name)}`).sort());
    assert.ok(fullText(parseHtml(html)).includes('Whole sequence (GenBank)'));
    assert.ok(fullText(parseHtml(html)).includes('Starship components (TSV)'), 'the real listing of a Starship sequence holds the components table (T628)');
    assert.ok(listing.files.some((f) => f.role === 'starship_components' && /\.starship_components\.tsv$/.test(f.name)));
    assert.ok(!/<button(?![^>]*type=)/.test(html));
  });

  spec('names each file by its label alone, with what it holds as a tooltip, and says no paragraph about the folder (T630, board decision 73)', async () => {
    const view = finalFromResponse(listing);
    const html = await render(view);
    const text = fullText(parseHtml(html));
    assert.ok(!text.includes('The deliverables of the sample are in'), 'no introduction');
    for (const file of view.files) {
      assert.ok(text.includes(file.label), `${file.name} is named by its label`);
      assert.ok(!file.meaning || !text.includes(file.meaning), `the meaning of ${file.name} is not a line of the page`);
      if (file.meaning) assert.ok(html.includes(`title="${file.meaning.replace(/&/g, '&amp;').replace(/'/g, '&#x27;').replace(/"/g, '&quot;')}"`), `the meaning of ${file.name} is its label's tooltip`);
    }
    assert.deepEqual(emptyComponents(html), []);
  });

  spec("offers one cluster's GenBank files in ONE strip: the annotated file BGC Annotate wrote and the cluster cut on request, each only when a listing holds it (T623, T769)", async () => {
    const mod = await load('components/common/AnnotationExports.tsx');
    const { exportsFromResponse } = await load('utils/annotationExports.ts');
    const exportsOf = (genbank) => exportsFromResponse({ dir: 'bgc_annotate/exports', archive: 'exports.zip', files: [{ name: 'fungi_bgc_annotated.tsv', size_bytes: 10, kind: 'bgc_table' }], genbank });
    const annotatedListing = exportsOf([{ name: 'clusters/BGC_001_SSB000756.1.gbk', size_bytes: 83557, bgc_id: 'BGC_001_SSB000756.1' }]);
    const strip = (annotated, final, sampleId = 'SSB000756.1') => renderToStaticMarkup(React.createElement(mod.ClusterGenbankDownloads, { sampleId, bgcId: 'BGC_001_SSB000756.1', annotated, final }));
    const final = finalFromResponse(listing);
    assert.ok(finalHasGenbank(final));
    const both = strip(annotatedListing, final);
    assert.deepEqual(emptyComponents(both), []);
    assert.equal(both.split('data-testid="cluster-genbank-downloads"').length - 1, 1, 'one strip, not two cards');
    const hrefs = [...both.matchAll(/<a href="([^"]+)" download/g)].map((m) => m[1]);
    assert.equal(hrefs.length, 2);
    assert.ok(hrefs.some((h) => h.includes('final-output?sample=SSB000756.1&amp;bgc=BGC_001_SSB000756.1')));
    assert.ok(fullText(parseHtml(both)).includes('cut on request') && fullText(parseHtml(both)).includes('GenBank of this cluster'));
    // no listing holds a file: nothing is drawn, and no sentence says so (decision 73: a missing listing is no failed tool; the step page's card says why)
    const noGbk = finalFromResponse({ ...listing, files: listing.files.filter((f) => f.role !== 'gbk') });
    assert.ok(!finalHasGenbank(noGbk));
    assert.equal(strip(exportsOf([{ name: 'clusters/BGC_009_SSB000756.1.gbk', size_bytes: 1, bgc_id: 'BGC_009_SSB000756.1' }]), noGbk), '');
    assert.equal(strip(annotatedListing, finalFailed("Sample 'S' has no final output")).split('<a href').length - 1, 1, 'the annotated file alone');
    assert.equal(strip(annotatedListing, final, null), '', 'a dataset opened from a file draws no download');
    assert.ok(!finalHasGenbank(finalFailed('x')));
  });

  spec('draws no control for a download it cannot offer: the refusal in the server words, a dataset opened from a file, a listing the page has not got yet (T801)', async () => {
    const refused = await render(finalFailed("Sample 'S' has no final output (h_final_output/manifest.tsv): run `funsuite export S`"));
    assert.equal(refused, '', 'no menu, and no empty component');
    const fromFile = await render(finalFromResponse(listing), null);
    assert.equal(fromFile, '');
  });
});
