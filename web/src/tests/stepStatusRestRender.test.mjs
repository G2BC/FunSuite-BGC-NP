// T768 and T808: the REST line of a step's status panel, RENDERED (Vite's `ssrLoadModule` and `react-dom/server`, as `resultStates.test.mjs` does). The rest of what this file pinned (T768: the three whole-sample step
// pages over the real, cut-down records of SSB001884.1 and Af293: the molecule gallery, the funnel, the table of properties of each compound) went with those pages (T808): the `Compounds` view and
// the Chemistry columns of the `Clusters` view draw the same compounds (`compoundsPage.test.mjs`, `clustersView.test.mjs`).
import { after, before, describe, it } from 'node:test';
import assert from 'node:assert';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { createServer } from 'vite';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { fullText, parseHtml } from './htmlReader.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const textOf = (html) => fullText(parseHtml(html));

let vite;
let load;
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
      return `export const useBgcData = () => globalThis.__bgcTestContext;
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

const render = async (file, name, props, context) => {
  const mod = await load(file);
  globalThis.__bgcTestContext = context;
  return renderToStaticMarkup(React.createElement(mod[name], props));
};

describe('the REST line of the Bioactivity & Properties status (T768)', () => {
  it('the Deep-PK line of the review is one short plain line: "online service", all answers hashed, the server header in the tooltip alone', async () => {
    // the record of the review's page (3 answers, 3 with a response hash, Server header nginx/1.31.0)
    const status = {
      level: 'complete',
      method: 'funsuite-heuristic:step-status',
      unit: 'bgc',
      summary: 'Answered every eligible item: Deep-PK.',
      tools: [
        {
          tool: 'deeppk', label: 'Deep-PK', state: 'answered', required: false, supporting: false, eligible: 3, answered: 3, missing: 0, reasons: [], note: null, caveat: null,
          rest: { reproducible: false, service: 'Deep-PK', answers: 3, answers_with_hash: 3, service_versions: [], server_headers: ['nginx/1.31.0'], sources: ['https://deeppk.ai'], note: 'REST service: the answer depends on the server\'s data at the time of the request.' },
        },
      ],
    };
    const html = await render('components/common/StepStatusNote.tsx', 'StepStatusPanel', { report: { metadata: { step_status: { bioactivity_properties: status } } }, step: 'bioactivity-properties' }, null);
    assert.strictEqual(textOf(html), 'Deep-PK: online service, not reproducible (3 answers, all with a response hash)');
    assert.doesNotMatch(textOf(html), /REST|Server header|nginx/);
    assert.match(html, /title="REST service: the answer depends on the server&#x27;s data at the time of the request\. Server header: nginx\/1\.31\.0\."/);
  });
});
