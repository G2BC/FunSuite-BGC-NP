// T78: the web shows what a single-genome starfish run produces (candidate captains, their
// families, the nearest-captain distance heuristic) and nothing element-shaped. Static source
// scans, like the other suites: nothing is rendered here.
import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const webDir = path.resolve(__dirname, '..', '..');
const webSrcDir = path.resolve(webDir, 'src');
const repoRoot = path.resolve(webDir, '..');

const EMPTY_STATE =
  'Not computed. starfish delimits Starship elements by finding the same site empty in another genome; FunSuite analyses one genome.';
const CAPTAIN_LABEL = 'Candidate captain (starfish Gene Finder)';
const HEURISTIC_BADGE = 'FunSuite heuristic: distance only';

const DEEP_DIVE = 'components/inspector/MobilomeDeepDive.tsx';
const TRACK_CANVAS = 'components/visualizer/GenomicTrackCanvas.tsx';
const DASHBOARD_PANEL = 'components/dashboard/MobilomeRadar.tsx';
const MOBILOME_VIEWS = [DEEP_DIVE, TRACK_CANVAS, DASHBOARD_PANEL];

function sourceFiles(dir) {
  const out = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      if (entry.name !== 'tests') out.push(...sourceFiles(full));
    } else if (/\.(tsx?|mjs)$/.test(entry.name)) {
      out.push(full);
    }
  }
  return out;
}

const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
const rel = (file) => path.relative(webSrcDir, file);
const withoutComments = (code) =>
  code.replace(/\{\/\*[\s\S]*?\*\/\}/g, '').replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '');

// Every consumer of the data contract: the type declarations are the only exception.
const consumers = sourceFiles(webSrcDir).filter((f) => rel(f) !== path.join('types', 'bgc.ts'));

describe('starfish single-genome scope in the web (T78)', () => {
  it('shows one element-level empty state, defined in MobilomeDeepDive.tsx and reused by every mobilome view', () => {
    assert.ok(read(DEEP_DIVE).includes(EMPTY_STATE), `${DEEP_DIVE} must carry the single-genome empty-state sentence`);
    const holders = consumers.filter((f) => fs.readFileSync(f, 'utf-8').includes(EMPTY_STATE)).map(rel);
    assert.deepStrictEqual(holders, [DEEP_DIVE], 'the sentence must live in one file; other views render <ElementNotComputed>');
    for (const view of MOBILOME_VIEWS) {
      assert.match(read(view), /<ElementNotComputed\b/, `${view} must render the single-genome empty state`);
    }
  });

  it('never reads element-shaped or TypeScript-only mobilome fields outside the type declarations', () => {
    const forbidden = /\b(tir_boundaries|dr_sequence|element_id|tsd_sequence|hgt_confidence|cargo_genes)\b/;
    const hits = [];
    for (const file of consumers) {
      fs.readFileSync(file, 'utf-8')
        .split('\n')
        .forEach((line, i) => {
          const m = line.match(forbidden);
          if (m) hits.push(`${rel(file)}:${i + 1} reads ${m[1]}`);
        });
    }
    assert.deepStrictEqual(hits, []);
  });

  it('labels captain records as candidate captains in every mobilome view, never as Starships', () => {
    const deepDive = read(DEEP_DIVE);
    assert.ok(deepDive.includes(`export const CAPTAIN_LABEL = '${CAPTAIN_LABEL}';`));
    assert.doesNotMatch(CAPTAIN_LABEL, /starship|element|transposon/i);
    assert.ok(deepDive.includes("export const NO_FAMILY_HIT = 'no family hit';"));
    for (const view of MOBILOME_VIEWS) {
      const code = read(view);
      assert.ok(code.includes('CAPTAIN_LABEL'), `${view} must label captains with CAPTAIN_LABEL`);
      assert.ok(code.includes('starfish_captains') || code.includes('captainsOnContig('), `${view} must show starfish_captains`);
    }
  });

  it('draws and says nothing element-shaped in the mobilome views', () => {
    for (const view of MOBILOME_VIEWS) {
      const code = withoutComments(read(view));
      assert.ok(!code.includes('is_starship_linked'), `${view} must not read is_starship_linked`);
      assert.doesNotMatch(code, /Starship-linked|Starship Mobilome Cargo|Mobilized|transposon|HGT|5'-TIR|3'-TIR/i, `${view}`);
    }
  });

  it('puts the heuristic badge next to every nearest_captain read', () => {
    const readers = consumers.filter((f) => fs.readFileSync(f, 'utf-8').includes('nearest_captain'));
    assert.ok(readers.map(rel).includes(DEEP_DIVE), 'the BGC inspector must show nearest_captain');
    for (const file of readers) {
      const lines = fs.readFileSync(file, 'utf-8').split('\n');
      lines.forEach((line, i) => {
        if (!line.includes('nearest_captain')) return;
        const window = lines.slice(Math.max(0, i - 30), i + 30).join('\n');
        const badgeNearby = window.includes(HEURISTIC_BADGE) || window.includes('<CaptainTrack');
        assert.ok(badgeNearby, `${rel(file)}:${i + 1} reads nearest_captain without "${HEURISTIC_BADGE}" within 30 lines`);
      });
    }
    // The track canvas passes nearest_captain to CaptainTrack, which prints the badge text.
    assert.ok(read(TRACK_CANVAS).includes(HEURISTIC_BADGE));
  });

  it('makes starfish selectable in the launcher with a one-genome description', () => {
    const home = read('pages/HomePage.tsx');
    const start = home.indexOf("id: 'starfish'");
    assert.ok(start >= 0, 'HomePage must list starfish');
    const block = home.slice(start, home.indexOf('},', start));
    assert.match(block, /one genome/, 'the starfish description must say it analyses one genome');
    assert.match(block, /Element boundaries need other genomes and are not computed\./);
    assert.doesNotMatch(block, /disabled:\s*true/, 'starfish must be selectable');
  });

  it('drops the "starfish is not wrapped" texts handed over by T30', () => {
    const jobManager = fs.readFileSync(path.join(repoRoot, 'src/funsuite_bgc_np/server/job_manager.py'), 'utf-8');
    const entry = jobManager.split('\n').find((l) => l.includes('"id": "starfish"'));
    assert.ok(entry, 'job_manager.py must list starfish');
    assert.doesNotMatch(entry, /disabled|pending/i);

    const progress = read('pages/ProgressPage.tsx');
    assert.doesNotMatch(progress, /Starfish (are|is) disabled/i);
    const manifest = fs
      .readFileSync(path.join(repoRoot, 'src/funsuite_bgc_np/starfish.py'), 'utf-8')
      .match(/^STARFISH_MANIFEST = "([^"]+)"/m);
    assert.ok(manifest, 'starfish.py must define STARFISH_MANIFEST');
    assert.ok(progress.includes(`outputArtifact: 'starfish/${manifest[1]}'`), 'the progress card must name the run manifest');

    for (const page of ['pages/AboutPipelinePage.tsx', 'pages/HelpPage.tsx']) {
      assert.doesNotMatch(read(page), /starfish[^.]*not (yet )?wrapped|until its upstream wrapper lands/i, page);
    }
  });
});
