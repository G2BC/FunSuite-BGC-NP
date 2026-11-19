// T78, T83: the web shows what a single-genome starfish run produces (candidate captains, their
// families, the nearest-captain distance heuristic) and nothing element-shaped or Starship-linked.
// Static source scans, like the other suites: nothing is rendered here.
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
// T193: the badge says which facts the heuristic uses. Both texts live in utils/captainOrientation.ts and every view prints one
// through captainBadge(): "distance and orientation" where the report records the orientation, "distance only" where it does not.
const HEURISTIC_BADGE = 'FunSuite heuristic: distance and orientation';
const HEURISTIC_BADGE_DISTANCE_ONLY = 'FunSuite heuristic: distance only';
const ORIENTATION_HELPER = 'utils/captainOrientation.ts';

// T629: the BGC page's tab is `StarshipMachineryTab.tsx` (read through `utils/starshipMachinery.ts`); `MobilomeDeepDive.tsx` keeps the shared words and the one empty-state component
// that the dashboard still renders (T630).
const DEEP_DIVE = 'components/inspector/MobilomeDeepDive.tsx';
const STARSHIP_TAB = 'components/inspector/StarshipMachineryTab.tsx';
const STARSHIP_READER = 'utils/starshipMachinery.ts';
const TRACK_CANVAS = 'components/visualizer/GenomicTrackCanvas.tsx';
// T808 retired the whole-sample page that drew the Mobilome radar; the genome dashboard's candidate captains are `utils/genomeBgcPrediction.ts` (read below)
const MOBILOME_VIEWS = [STARSHIP_TAB, TRACK_CANVAS];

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
const TYPES_FILE = path.join('types', 'bgc.ts');
const consumers = sourceFiles(webSrcDir).filter((f) => rel(f) !== TYPES_FILE);

describe('starfish single-genome scope in the web (T78)', () => {
  it('draws no element-level empty state in any mobilome view', () => {
    // T629 and T630 (board decision 73: data first): no view draws the element-level "Not computed. starfish delimits Starship elements ..." paragraph any more,
    // not the BGC page's tab and the track (T629) and not the dashboard's panel or the GCF network's legend (T630); the sentence and its component are gone
    const holders = consumers.filter((f) => fs.readFileSync(f, 'utf-8').includes(EMPTY_STATE)).map(rel);
    assert.deepStrictEqual(holders, [], 'the sentence is in no source file');
    for (const view of consumers) {
      assert.doesNotMatch(withoutComments(fs.readFileSync(view, 'utf-8')), /<ElementNotComputed\b|SINGLE_GENOME_NOT_COMPUTED/, `${rel(view)} draws no "not computed" paragraph`);
    }
  });

  // T127: the five element fields MobilomeContext carried are gone from the type too (a report written
  // before T127 still holds them as constants, which nothing reads), so the scan covers bgc.ts as well.
  it('never declares or reads element-shaped or TypeScript-only mobilome fields, the type declarations included', () => {
    const forbidden =
      /\b(tir_boundaries|dr_sequence|element_id|tsd_sequence|hgt_confidence|cargo_genes|is_starship_linked|captain_gene|distance_to_bgc)\b/;
    const hits = [];
    for (const file of [...consumers, path.join(webSrcDir, TYPES_FILE)]) {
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
    assert.ok(read(STARSHIP_READER).includes("export const NO_FAMILY_HIT = 'no family hit';"), 'the words of a captain with no profile hit are the reader\'s since T629');
    assert.ok(deepDive.includes("export { NO_FAMILY_HIT, captainsOnContig } from '../../utils/starshipMachinery';"));
    for (const view of MOBILOME_VIEWS) {
      const code = read(view);
      assert.ok(code.includes('CAPTAIN_LABEL') || code.includes('captainLabel('), `${view} must label captains with CAPTAIN_LABEL (or captainLabel(words), the dataset's word for them: T634)`);
      assert.ok(
        code.includes('starfish_captains') || code.includes('captainsOnContig(') || code.includes('starshipMachineryView('),
        `${view} must show starfish_captains`
      );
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
    assert.ok(readers.map(rel).includes(STARSHIP_READER), 'the BGC inspector\'s Starship Machinery tab must show nearest_captain (through its reader)');
    // T193: the badge text is chosen by captainBadge() (utils/captainOrientation.ts), so a view that reads nearest_captain must call it:
    // a view that read the record and printed no badge, or its own, would drop the "FunSuite heuristic" from what it shows.
    for (const file of readers) {
      assert.ok(
        withoutComments(fs.readFileSync(file, 'utf-8')).includes('captainBadge('),
        `${rel(file)} reads nearest_captain without printing captainBadge(): ${HEURISTIC_BADGE} / ${HEURISTIC_BADGE_DISTANCE_ONLY}`
      );
    }
    // The track canvas passes nearest_captain to CaptainTrack, which prints the badge text through captainBadge().
    assert.ok(read(TRACK_CANVAS).includes('captainBadge('));
  });

  it('keeps both badge texts in the orientation helper alone: no view spells one out', () => {
    const helper = read(ORIENTATION_HELPER);
    assert.ok(helper.includes(`export const HEURISTIC_BADGE_WITH_ORIENTATION = '${HEURISTIC_BADGE}';`));
    assert.ok(helper.includes(`export const HEURISTIC_BADGE_DISTANCE_ONLY = '${HEURISTIC_BADGE_DISTANCE_ONLY}';`));
    const spelled = consumers
      .filter((f) => rel(f) !== ORIENTATION_HELPER)
      .filter((f) => {
        const code = fs.readFileSync(f, 'utf-8');
        return code.includes(HEURISTIC_BADGE) || code.includes(HEURISTIC_BADGE_DISTANCE_ONLY);
      })
      .map(rel);
    assert.deepStrictEqual(spelled, [], 'a view that spells a badge out would keep saying "distance only" beside an orientation (or the reverse)');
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
    // The page names no file (T122): the starfish card is the server's, and its artifact is the
    // tool's output directory, where the run manifest sits.
    assert.doesNotMatch(progress, /outputArtifact: '/);

    for (const page of ['pages/AboutPage.tsx', 'pages/HelpPage.tsx']) {
      assert.doesNotMatch(read(page), /starfish[^.]*not (yet )?wrapped|until its upstream wrapper lands/i, page);
    }
  });
});

describe('retired Starship-linked consumers (T83)', () => {
  const NETWORK = 'components/network/GcfNetworkGraph.tsx';

  it('names no Starship link, Starship-associated count, Starship cargo, mobilization or HGT in any view', () => {
    const claim = /Starship-linked|Starship-Associated|Starship Cargo|mobili[sz]ed|\bHGT\b/i;
    const hits = [];
    for (const file of consumers) {
      for (const line of withoutComments(fs.readFileSync(file, 'utf-8')).split('\n')) {
        const m = line.match(claim);
        if (m) hits.push(`${rel(file)}: "${m[0]}" in ${line.trim().slice(0, 100)}`);
      }
    }
    assert.deepStrictEqual(hits, []);
  });

  it('counts candidate captains on the genome dashboard in the dataset\'s word, never a share of BGCs', () => {
    const code = withoutComments(read('utils/genomeBgcPrediction.ts'));
    assert.match(code, /const captains = report\.starfish_captains \?\? \[\];/, 'the panel counts report.starfish_captains');
    assert.match(code, /title: `\$\{captainWords\(report\)\.Plural\} \(\$\{n0\(captains\.length\)\}\)`/, 'the title is the dataset\'s word for a captain and the count');
    assert.doesNotMatch(code.slice(code.indexOf('title: `${captainWords(report).Plural}'), code.indexOf('rows: captains.map')), /%/, 'the title shows no percentage of BGCs');
  });

  it('has no Starship badge and no nearest-captain column in the Explorer\'s table, and the cell of the retired top hits is gone', () => {
    assert.ok(!fs.existsSync(path.join(webSrcDir, 'components/common/StarshipBadge.tsx')), 'StarshipBadge.tsx must be gone');
    assert.ok(!fs.existsSync(path.join(webSrcDir, 'components/common/NearestCaptainCell.tsx')), 'the nearest-captain cell went with the top hits of the retired whole-sample page (T808)');
    // T772b: the BGC Explorer's table has no captain column any more (the Starship Machinery tab shows it)
    const code = read('components/explorer/BgcDataGrid.tsx');
    assert.doesNotMatch(code, /NearestCaptainCell|Nearest|StarshipBadge|Starship Mobilome/);
  });

  it('drops the Starship filter from the explorer', () => {
    const hits = consumers
      .filter((f) => /starshipFilter|setStarshipFilter|Non-Starship|Linked Only/.test(fs.readFileSync(f, 'utf-8')))
      .map(rel);
    assert.deepStrictEqual(hits, []);
  });

  it('draws no Starship overlay in the GCF network and no element empty state either (T630)', () => {
    const code = withoutComments(read(NETWORK));
    assert.doesNotMatch(code, /starshipOverlay|viewMode|'starship'|transposon/i);
    assert.doesNotMatch(code, /<ElementNotComputed\b/);
  });

  it('drops the Starship tab highlight in the visualizer, and the organism panel with its Starship counter (T796: the sample picker says the organism, nothing counts Starships)', () => {
    assert.doesNotMatch(read('pages/VisualizerPage.tsx'), /isStarshipLinked/);
    assert.ok(!fs.existsSync(path.join(webSrcDir, 'components', 'common', 'OrganismPanel.tsx')), 'the organism panel is gone');
    for (const rel of ['components/layout/Navbar.tsx', 'components/layout/SamplePicker.tsx', 'components/layout/ClusterPicker.tsx', 'components/layout/Picker.tsx', 'utils/contextBar.ts']) {
      assert.doesNotMatch(read(rel), /starship_count|starshipCount|isStarshipLinked/, `${rel} counts no Starship`);
    }
  });
});
