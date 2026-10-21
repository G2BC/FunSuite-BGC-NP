import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath, pathToFileURL } from 'node:url';

// Pure helper of the running app, loaded through Node's TypeScript type stripping (types-only imports).
import {
  ANCHOR_ONLY_TEXT,
  boundaryProvenance,
  boundarySentence,
  evidenceBasis,
} from '../utils/boundaryProvenance.ts';
import { GRAPH_NAVIGATION_KEYS, nextNodeId } from '../utils/graphNavigation.ts';
import { NO_SCORE_TEXT, TOOL_SCORE_MEANING, toolScoreView } from '../utils/toolScores.ts';
import {
  deepPkInterpretation,
  deepPkState,
  deepPkStateCounts,
  groupDeepPkEndpoints,
} from '../utils/deeppk.ts';
import { briefAvailability, briefReason, SEE_SERVER_WARNING } from '../utils/availabilityReasons.ts';
import {
  chamoisClassesByProbability,
  chamoisState,
  chamoisStateCounts,
} from '../utils/chamois.ts';
import { chemicalStructureProblems, CHEMICAL_STRUCTURE_STAGE_LABELS } from '../utils/chemicalStructureProblems.ts';
import { bypassNote, isBypassed, iterativePksEvidence, DOCUMENTED_BYPASS_REASONS, NO_STRUCTURE_PREDICTED, normalizeGateClass } from '../utils/bypassReason.ts';
import {
  BGC_MAP_BYPASSED,
  BYPASSED_NOT_PREDICTED,
  BYPASSED_NOT_RUN,
  BYPASSED_WORDS,
  DOMAINS_EMPTY,
  DOMAINS_EMPTY_BYPASSED,
  NOT_RECORDED,
  RIBBON_EMPTY,
  RIBBON_EMPTY_BYPASSED,
  cyclizationCell,
  monomersCell,
  noEngineWords,
  structureSubtitle,
  synthesisEngineCell,
} from '../utils/chemicalStructureRecord.ts';
import {
  artifactLabel,
  cardContext,
  cardDetail,
  cardStatusLabel,
  finishedStages,
  followedStage,
  sampleResultsDir,
  shortToolName,
  sideBySideNote,
  STAGE_NOT_RUN,
  STAGE_NOT_RUN_SUMMARY,
  stageRuns,
  stageState,
  stageSummary,
} from '../utils/progressCards.ts';
import { STEPS as WEB_STEPS, stageColumns } from '../utils/steps.ts';
import {
  bgcPartialStructure,
  countPartialStructures,
  isPartialStructure,
  partialStructure,
  withheldReason,
} from '../utils/structureCompleteness.ts';
import { sampleDisplayFields, withServedSample } from '../utils/sampleKey.ts';
import { coreEvidence } from '../utils/structureRoute.ts';
import {
  ACTIVE_EDGE_PX,
  ACTIVE_STROKE_PX,
  FOCUS_RING_COLOUR_PX,
  FOCUS_RING_GAP_PX,
  FOCUS_RING_HALF_WIDTH_PX,
  FOCUS_RING_KEYLINE_PX,
  FOCUS_RING_NEUTRAL_PX,
  FOCUS_RING_STROKES,
  SELECTED_GENE_STROKE_PX,
  ringOffsetPx,
  ringReachPx,
} from '../utils/selectedStroke.ts';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const webDir = path.resolve(__dirname, '..', '..');
const webSrcDir = path.resolve(webDir, 'src');

// Helper to recursively collect all files with specified extensions
function getAllFiles(dir, extensions) {
  let results = [];
  if (!fs.existsSync(dir)) return results;
  const entries = fs.readdirSync(dir, { withFileTypes: true });
  for (const entry of entries) {
    const fullPath = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      if (entry.name !== 'node_modules' && entry.name !== 'dist' && entry.name !== '.git') {
        results = results.concat(getAllFiles(fullPath, extensions));
      }
    } else if (extensions.some((ext) => entry.name.endsWith(ext))) {
      results.push(fullPath);
    }
  }
  return results;
}

// Robust JSX tag parser that handles quotes, nested braces, and multi-line attributes
function findOpeningTags(code, tagName) {
  const regex = new RegExp('<' + tagName + '(?=[\\s>/])', 'g');
  let match;
  const tags = [];
  while ((match = regex.exec(code)) !== null) {
    const startIndex = match.index;
    let i = startIndex + tagName.length + 1;
    let depth = 0;
    let inQuote = null;
    while (i < code.length) {
      const char = code[i];
      const prev = code[i - 1];
      if (inQuote) {
        if (char === inQuote && prev !== '\\') {
          inQuote = null;
        }
      } else {
        if (char === '"' || char === "'" || char === '`') {
          inQuote = char;
        } else if (char === '{') {
          depth++;
        } else if (char === '}') {
          depth--;
        } else if (char === '>' && depth === 0) {
          tags.push({
            fullTag: code.slice(startIndex, i + 1),
            attributes: code.slice(startIndex + tagName.length + 1, i),
            index: startIndex,
          });
          break;
        }
      }
      i++;
    }
  }
  return tags;
}

describe('Frontend Guidelines & WCAG 2.2 AA Compliance Suite', () => {
  const tsxFiles = getAllFiles(webSrcDir, ['.tsx']);

  it('should ensure all <button> elements have an explicit type attribute (WCAG 2.2 / O3 World)', () => {
    const violations = [];

    for (const file of tsxFiles) {
      const content = fs.readFileSync(file, 'utf-8');
      const buttons = findOpeningTags(content, 'button');

      for (const btn of buttons) {
        const hasType = /\btype\s*=\s*(?:["'](?:button|submit|reset)["']|\{)/.test(btn.attributes);
        if (!hasType) {
          violations.push({
            file: path.relative(webDir, file),
            tag: btn.fullTag.replace(/\s+/g, ' ').slice(0, 100),
          });
        }
      }
    }

    assert.strictEqual(
      violations.length,
      0,
      `Found ${violations.length} <button> tags missing explicit type="button|submit|reset":\n` +
        JSON.stringify(violations, null, 2)
    );
  });

  it('should ensure all tabular <th> elements declare a scope attribute (WCAG 2.2 / O3 World)', () => {
    const violations = [];

    for (const file of tsxFiles) {
      const content = fs.readFileSync(file, 'utf-8');
      const ths = findOpeningTags(content, 'th');

      for (const th of ths) {
        const hasScope = /\bscope\s*=\s*(?:["'](?:col|row|colgroup|rowgroup)["']|\{)/.test(th.attributes);
        if (!hasScope) {
          violations.push({
            file: path.relative(webDir, file),
            tag: th.fullTag.replace(/\s+/g, ' ').slice(0, 100),
          });
        }
      }
    }

    assert.strictEqual(
      violations.length,
      0,
      `Found ${violations.length} <th> elements missing scope="col|row":\n` +
        JSON.stringify(violations, null, 2)
    );
  });

  it('should ensure all form controls have programmatic accessible labels (WCAG 2.2 AA)', () => {
    const violations = [];

    for (const file of tsxFiles) {
      const content = fs.readFileSync(file, 'utf-8');

      for (const tag of ['input', 'select', 'textarea']) {
        const elements = findOpeningTags(content, tag);

        for (const el of elements) {
          if (/\btype\s*=\s*["']hidden["']/.test(el.attributes)) continue;

          const hasAriaLabel = /\baria-label\s*=/.test(el.attributes);
          const hasAriaLabelledBy = /\baria-labelledby\s*=/.test(el.attributes);

          const idMatch = el.attributes.match(/\bid\s*=\s*["']([^"']+)["']/);
          let hasAssociatedLabel = false;
          if (idMatch) {
            const id = idMatch[1];
            if (content.includes(`htmlFor="${id}"`) || content.includes(`htmlFor='${id}'`)) {
              hasAssociatedLabel = true;
            }
          }

          const before = content.slice(0, el.index);
          const lastLabelOpen = before.lastIndexOf('<label');
          const lastLabelClose = before.lastIndexOf('</label>');
          const wrappedInLabel = lastLabelOpen > lastLabelClose;

          if (!hasAriaLabel && !hasAriaLabelledBy && !hasAssociatedLabel && !wrappedInLabel) {
            violations.push({
              file: path.relative(webDir, file),
              control: tag,
              tag: el.fullTag.replace(/\s+/g, ' ').slice(0, 100),
            });
          }
        }
      }
    }

    assert.strictEqual(
      violations.length,
      0,
      `Found ${violations.length} form controls missing programmatic labels:\n` +
        JSON.stringify(violations, null, 2)
    );
  });

  it('should ensure all interactive buttons have clear keyboard focus indicators (WCAG 2.2 AA)', () => {
    const violations = [];

    for (const file of tsxFiles) {
      const content = fs.readFileSync(file, 'utf-8');
      const buttons = findOpeningTags(content, 'button');

      for (const btn of buttons) {
        const hasFocusIndicator =
          btn.attributes.includes('focus-visible:') ||
          btn.attributes.includes('focus:') ||
          btn.attributes.includes('focus-within:');
        
        if (!hasFocusIndicator) {
          violations.push({
            file: path.relative(webDir, file),
            tag: btn.fullTag.replace(/\s+/g, ' ').slice(0, 100),
          });
        }
      }
    }

    assert.strictEqual(
      violations.length,
      0,
      `Found ${violations.length} buttons without explicit focus indicator:\n` +
        JSON.stringify(violations, null, 2)
    );
  });

  it('should enforce dual-theme parity and prevent bare low-contrast text classes (WCAG 2.2 AA)', () => {
    const violations = [];

    for (const file of tsxFiles) {
      const content = fs.readFileSync(file, 'utf-8');
      const lines = content.split('\n');
      // The dedicated dark terminal console of ProgressPage runs from its marker comment to the end of the
      // file (it is found by marker, not by line number: a banner above it must not move the exemption).
      const consoleStart = file.endsWith('ProgressPage.tsx')
        ? lines.findIndex((l) => l.includes('LIVE STREAMING TERMINAL CONSOLE'))
        : -1;

      lines.forEach((line, lineNo) => {
        // Exclude dedicated dark code/terminal streaming console in ProgressPage
        if (consoleStart >= 0 && lineNo >= consoleStart) return;

        // Check for isolated text-slate-400 / text-gray-400 on light mode without dark: or hover: or aria-hidden
        const regex = /(?<!dark:|hover:|focus:|group-hover:|peer-focus:)text-(?:slate|gray|zinc)-400\b/g;
        let match;
        while ((match = regex.exec(line)) !== null) {
          if (!line.includes('aria-hidden="true"')) {
            violations.push({
              file: path.relative(webDir, file),
              line: lineNo + 1,
              code: line.trim(),
            });
          }
        }
      });
    }

    assert.strictEqual(
      violations.length,
      0,
      `Found ${violations.length} instances of low-contrast text classes on light mode:\n` +
        JSON.stringify(violations, null, 2)
    );
  });

  it('should give every chart drawn as <svg role="img"> an accessible name (WCAG 2.2 AA 1.1.1)', () => {
    const violations = [];

    for (const file of tsxFiles) {
      const content = fs.readFileSync(file, 'utf-8');
      for (const svg of findOpeningTags(content, 'svg')) {
        if (!/\brole\s*=\s*["']img["']/.test(svg.attributes)) continue;
        if (!/\baria-label(?:ledby)?\s*=/.test(svg.attributes)) {
          violations.push({
            file: path.relative(webDir, file),
            tag: svg.fullTag.replace(/\s+/g, ' ').slice(0, 100),
          });
        }
      }
    }

    assert.strictEqual(
      violations.length,
      0,
      `Found ${violations.length} <svg role="img"> charts without aria-label or aria-labelledby:\n` +
        JSON.stringify(violations, null, 2)
    );
  });

  it('should verify semantic HTML landmarks and keyboard skip link in root application (O3 World)', () => {
    const indexPath = path.resolve(webDir, 'index.html');
    assert.ok(fs.existsSync(indexPath), `index.html must exist at ${indexPath}`);
    const indexHtml = fs.readFileSync(indexPath, 'utf-8');
    assert.ok(indexHtml.includes('<html lang="en"'), 'index.html must specify lang="en"');

    const appPath = path.resolve(webSrcDir, 'App.tsx');
    assert.ok(fs.existsSync(appPath), `App.tsx must exist at ${appPath}`);
    const appContent = fs.readFileSync(appPath, 'utf-8');

    // Skip to main content link
    assert.ok(
      appContent.includes('href="#main-content"') && appContent.includes('skip-link'),
      'App.tsx must provide a skip-to-content link targeting #main-content'
    );

    // Semantic landmark <main id="main-content">
    assert.ok(
      appContent.includes('<main id="main-content"'),
      'App.tsx must define a <main id="main-content"> landmark'
    );

    // Header and navigation
    const navbarPath = path.resolve(webSrcDir, 'components/layout/Navbar.tsx');
    assert.ok(fs.existsSync(navbarPath), `Navbar.tsx must exist at ${navbarPath}`);
    const navbarContent = fs.readFileSync(navbarPath, 'utf-8');
    assert.ok(navbarContent.includes('<header'), 'Navbar must contain a <header> landmark');
    assert.ok(navbarContent.includes('<nav'), 'Navbar must contain a <nav> landmark');

    // Footer landmark
    const footerPath = path.resolve(webSrcDir, 'components/layout/Footer.tsx');
    assert.ok(fs.existsSync(footerPath), `Footer.tsx must exist at ${footerPath}`);
    const footerContent = fs.readFileSync(footerPath, 'utf-8');
    assert.ok(footerContent.includes('<footer'), 'Footer must contain a <footer> landmark');
  });

  it('should call every React hook before any early return in a component (Rules of Hooks)', () => {
    // A component that returns early (no dataset yet) above a hook calls fewer hooks on a cold load
    // than once the data arrives, and React throws error #310: reloads of #/bgcs/<id> and
    // #/gcf-network went blank this way (T83). Scans top-level component bodies (2-space indent).
    const violations = [];

    for (const file of tsxFiles) {
      const lines = fs.readFileSync(file, 'utf-8').split('\n');
      let inComponent = false;
      let earlyReturn = -1;

      lines.forEach((line, i) => {
        if (/^(export )?(const|function) [A-Z]\w*/.test(line)) {
          inComponent = true;
          earlyReturn = -1;
        } else if (/^\};?\s*$/.test(line)) {
          inComponent = false;
        }
        if (!inComponent) return;

        if (earlyReturn < 0 && /^  if \(/.test(line)) {
          let returns = /\breturn\b/.test(line);
          for (let j = i + 1; !returns && j < lines.length && !/^  \}/.test(lines[j]); j++) {
            returns = /^    return\b/.test(lines[j]);
          }
          if (returns) earlyReturn = i;
        }

        if (earlyReturn >= 0 && /^  (const .*= )?use[A-Z]\w*\s*[<(]/.test(line)) {
          violations.push({
            file: path.relative(webDir, file),
            line: i + 1,
            earlyReturnLine: earlyReturn + 1,
            code: line.trim().slice(0, 100),
          });
        }
      });
    }

    assert.strictEqual(
      violations.length,
      0,
      `Found ${violations.length} hooks called after an early return:\n` + JSON.stringify(violations, null, 2)
    );
  });

  it('should ensure no mock data files or mock fallbacks are present in the frontend', () => {
    const mockDataFile = path.resolve(webSrcDir, 'data/mockBgcData.ts');
    assert.strictEqual(
      fs.existsSync(mockDataFile),
      false,
      'web/src/data/mockBgcData.ts must not exist; no mock data should be bundled with frontend'
    );

    const allTsxAndTs = getAllFiles(webSrcDir, ['.tsx', '.ts']);
    const mockReferences = [];

    for (const file of allTsxAndTs) {
      const relPath = path.relative(webDir, file);
      // Skip test files themselves
      if (relPath.includes('tests/')) continue;

      const content = fs.readFileSync(file, 'utf-8');
      if (content.includes('MOCK_') || content.includes('mockBgcData') || content.includes('FAM_MOCK')) {
        mockReferences.push({ file: relPath, reason: 'contains mock variable or import' });
      }

      // Check specific known synthetic fallbacks
      if (relPath.includes('SyntenyTab.tsx') && (content.includes("'ref_01'") || content.includes('"ref_01"'))) {
        mockReferences.push({ file: relPath, reason: 'contains synthetic ref_01 fallback' });
      }
      if (relPath.includes('MobilomeDeepDive.tsx') && (content.includes("5'-TACTG-3'") || content.includes('|| 0.88'))) {
        mockReferences.push({ file: relPath, reason: 'contains synthetic mobilome fallbacks' });
      }
      if (relPath.includes('KpiBanner.tsx') && content.includes('Math.round(totalBgcs * 0.7)')) {
        mockReferences.push({ file: relPath, reason: 'contains synthetic heuristic GCF fallback' });
      }
      // T22: the RiPP viewer must not substitute a generic family/cleavage label when the
      // unbenchmarked precursor hunter produced none, and must not read the retracted keys.
      if (relPath.includes('RippPrecursorViewer.tsx')) {
        for (const placeholder of [
          "'Ribosomal Peptide (RiPP)'",
          "'Enzymatic Proteolysis'",
          "'Identified via tailoring machinery'",
        ]) {
          if (content.includes(placeholder)) {
            mockReferences.push({
              file: relPath,
              reason: `contains synthetic RiPP placeholder ${placeholder}`,
            });
          }
        }
        for (const retracted of ['ripp_family;', 'details.ripp_family ', 'cleavage_type']) {
          if (content.includes(retracted)) {
            mockReferences.push({
              file: relPath,
              reason: `reads retracted un-hedged RiPP key (${retracted.trim()})`,
            });
          }
        }
      }
    }

    // No result dataset may ship inside the static bundle: Vite copies web/public/ verbatim into dist/.
    const publicDataDir = path.resolve(webDir, 'public/data');
    if (fs.existsSync(publicDataDir)) {
      for (const entry of fs.readdirSync(publicDataDir)) {
        if (entry.endsWith('.json')) {
          mockReferences.push({
            file: path.relative(webDir, path.join(publicDataDir, entry)),
            reason: 'bundled result dataset under web/public/data (must come from /api/results?sample=<id>)',
          });
        }
      }
    }

    // The data context loads exactly one URL per sample: no static /data/*.json and no bare /api/results
    // ("latest run") fallbacks that could present results the user did not ask for.
    const contextPath = path.resolve(webSrcDir, 'context/BgcDataContext.tsx');
    const contextContent = fs.readFileSync(contextPath, 'utf-8');
    if (/[`'"]\.?\/data\//.test(contextContent)) {
      mockReferences.push({ file: 'src/context/BgcDataContext.tsx', reason: 'references a bundled /data/*.json fallback path' });
    }
    if (/[`'"]\/api\/results[`'"]/.test(contextContent)) {
      mockReferences.push({ file: 'src/context/BgcDataContext.tsx', reason: 'fetches /api/results without an explicit sample (latest-run fallback)' });
    }

    assert.strictEqual(
      mockReferences.length,
      0,
      `Found ${mockReferences.length} references to mock data in frontend:\n` +
        JSON.stringify(mockReferences, null, 2)
    );
  });

  it('should render the Bioactivity & Properties step not_computed values as empty states, never as numeric fallbacks (T67)', () => {
    // The five bioactivity scores are null since T11 (`metadata.provenance.bioactivity_scores`:
    // not_computed) and QED / Lipinski are null whenever ADMET-AI did not profile the SMILES (T40).
    // A numeric fallback on one of them drew a zero radar, a 0.00 QED ring or "0 Violations" from a
    // null. `bgc_map_match_score` falls under the same `_score` pattern.
    const numericFallback = /(?:_score|\bqed|\blipinski_violations)\s*(?:\?\?|\|\|)\s*-?\d/;
    const violations = [];

    for (const file of getAllFiles(webSrcDir, ['.tsx', '.ts'])) {
      const relPath = path.relative(webDir, file);
      if (relPath.includes('tests/')) continue;
      fs.readFileSync(file, 'utf-8')
        .split('\n')
        .forEach((line, idx) => {
          if (numericFallback.test(line)) {
            violations.push({ file: relPath, line: idx + 1, code: line.trim().slice(0, 100) });
          }
        });
    }

    assert.strictEqual(
      violations.length,
      0,
      `Found ${violations.length} numeric fallbacks on nullable Bioactivity & Properties values:\n` + JSON.stringify(violations, null, 2)
    );

    // Every Bioactivity & Properties consumer shows the shared empty state where a value is not computed.
    for (const consumer of [
      'components/bioactivity/BioactivityRadar.tsx',
      'components/bioactivity/LipinskiAuditCard.tsx',
      'components/discovery/GenomeBioactivityRadar.tsx',
      'components/discovery/MoleculeGallery.tsx',
      'components/discovery/TractabilityFunnel.tsx',
      'components/discovery/ChemicalSpaceScatter.tsx',
      'components/explorer/BgcDataGrid.tsx',
      'pages/DiscoveryPage.tsx',
    ]) {
      assert.match(
        fs.readFileSync(path.join(webSrcDir, consumer), 'utf-8'),
        /<BioactivityNotComputed\b/,
        `${consumer} must render <BioactivityNotComputed> for a not_computed Bioactivity & Properties value`
      );
    }
  });

  it('should ensure no sub-11px font sizes or unmapped legacy tokens exist in frontend components (Typography Scale)', () => {
    const allTsxAndTs = getAllFiles(webSrcDir, ['.tsx', '.ts']);
    const violations = [];
    const sub11Pattern = /\b(text-(?:2xs|3xs)|text-\[\s*(?:[0-9]|10)px\s*\])\b/;
    const minFontPattern = /\bminFontSize\s*=\s*([0-9.]+)/;

    for (const file of allTsxAndTs) {
      const relPath = path.relative(webDir, file);
      if (relPath.includes('tests/')) continue;

      const content = fs.readFileSync(file, 'utf-8');
      const lines = content.split('\n');

      lines.forEach((line, idx) => {
        const subMatch = line.match(sub11Pattern);
        if (subMatch) {
          violations.push({
            file: relPath,
            line: idx + 1,
            token: subMatch[1],
            reason: 'sub-11px or unmapped legacy font token used',
            snippet: line.trim().slice(0, 80),
          });
        }
        const minMatch = line.match(minFontPattern);
        if (minMatch && parseFloat(minMatch[1]) < 11.0) {
          violations.push({
            file: relPath,
            line: idx + 1,
            token: minMatch[0],
            reason: 'dynamic font size calculation shrinks below 11px floor',
            snippet: line.trim().slice(0, 80),
          });
        }
      });
    }

    assert.strictEqual(
      violations.length,
      0,
      `Found ${violations.length} typography scale violations in frontend:\n` +
        JSON.stringify(violations, null, 2)
    );
  });
});

describe('removed Pfam-window classifier', () => {
  it('offers no toucan / funsuite-pfamwin tool card, colour or label in any view', () => {
    const hits = [];
    for (const file of getAllFiles(webSrcDir, ['.tsx', '.ts'])) {
      fs.readFileSync(file, 'utf-8')
        .split('\n')
        .forEach((line, i) => {
          const m = line.match(/toucan|pfamwin|pfam-window/i);
          if (m) hits.push(`${path.relative(webSrcDir, file)}:${i + 1}: "${m[0]}"`);
        });
    }
    assert.deepStrictEqual(hits, []);
  });
});

describe('CASSIS in the launcher (T70); SMIPS and InterProScan left BGC Mining (T316, decision 41)', () => {
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
  const toolBlock = (source, id) => {
    const start = source.indexOf(`id: '${id}'`);
    assert.ok(start >= 0, `launcher must list ${id}`);
    return source.slice(start, source.indexOf('}', start));
  };

  it('offers CASSIS as a card gated by the server check, never hard-disabled, and no SMIPS or InterProScan card', () => {
    const home = read('pages/HomePage.tsx');
    const block = toolBlock(home, 'cassis');
    assert.match(block, /gated:\s*true/, 'cassis must be gated by the server pre-flight');
    assert.doesNotMatch(block, /disabled:\s*true/, 'cassis must be selectable when the server is ready');
    for (const id of ['smips', 'interproscan']) {
      assert.ok(!home.includes(`id: '${id}'`), `${id} is no BGC Mining engine any more (decision 41)`);
    }
    assert.match(home, /fetchLauncherToolAvailability\(/, 'the cards must read /api/tools/availability');
    // The About page keeps one reference entry for the paper both tools come from.
    for (const rel of ['pages/HomePage.tsx', 'pages/ProgressPage.tsx']) {
      assert.doesNotMatch(read(rel), /CASSIS & SMIPS/, `${rel} keeps the combined locked card`);
    }
    for (const rel of ['pages/HomePage.tsx', 'pages/ProgressPage.tsx', 'pages/AboutPipelinePage.tsx']) {
      assert.doesNotMatch(read(rel), /run from the CLI only/, `${rel} keeps the old CLI-only text`);
    }
  });

  it('never sends a tool location or a server path to the pipeline start, nor a SMIPS input', () => {
    const forbidden = /\b(smips_interproscan|interproscan_tsv|interproscan_dir|anchors_file|meme_bin_dir|icsbgc_meme_bin_dir|meme_dir|smips_input)\b/;
    for (const rel of ['pages/HomePage.tsx', 'services/api.ts']) {
      assert.doesNotMatch(read(rel), forbidden, `${rel} must name inputs by kind only`);
    }
    const api = read('services/api.ts');
    assert.match(api, /cassis_anchor_source\?: CassisAnchorSource/);
    assert.match(api, /export type CassisAnchorSource = 'ids';/);
    assert.doesNotMatch(api, /\/api\/upload\/interproscan-tsv/, 'SMIPS reads no uploaded TSV in a web job any more');
  });

  it('blocks the launch until CASSIS has its anchor gene IDs, and sends them as IDs', () => {
    const home = read('pages/HomePage.tsx');
    assert.match(home, /disabled=\{isLaunching \|\| anchorToolsBlocker !== null\}/);
    assert.match(home, /if \(!stagedInfo \|\| anchorToolsBlocker\) return;/);
    assert.match(home, /if \(isSelected\('cassis'\) && cassisAnchorIds\.length === 0\) \{/);
    assert.match(home, /options\.cassis_anchor_source = 'ids';\n\s*options\.cassis_anchors = cassisAnchorIds;/);
    assert.doesNotMatch(home, /cassisAnchorSource|smipsInput|tsvUpload/);
  });

  it('tracks CASSIS in the progress telemetry, and no SMIPS or InterProScan mining card', () => {
    // The progress page keeps no list of its own (T122): its cards are the server's.
    const jobManager = fs.readFileSync(path.resolve(webDir, '..', 'src/funsuite_bgc_np/server/job_manager.py'), 'utf-8');
    assert.ok(jobManager.split('\n').some((l) => l.includes('"id": "cassis"')), 'job_manager.py must list cassis');
    for (const id of ['smips', 'interproscan']) {
      assert.ok(!jobManager.split('\n').some((l) => l.includes(`"id": "${id}"`)), `job_manager.py must not list ${id} (decision 41)`);
    }
    assert.doesNotMatch(read('pages/ProgressPage.tsx'), /id: 'smips'|id: 'cassis'/);
  });
});

// The results tree's names live in `step_reports.py` (T252): the runner's constants point at them.
function stepReportsSource() {
  return fs.readFileSync(path.join(webDir, '..', 'src/funsuite_bgc_np/step_reports.py'), 'utf-8');
}

describe('The Chemical Classification and Bioactivity & Properties artifacts carry the output-contract file names (T84, T122)', () => {
  const repoRoot = path.resolve(webDir, '..');
  const runner = fs.readFileSync(path.join(repoRoot, 'src/funsuite_bgc_np/server/pipeline_runner.py'), 'utf-8');

  it('hands the cards the files funsuite chemical-classification, funsuite bioactivity-properties and Snakemake write', () => {
    // The page names no file (T122): the runner gives each finished card the path it really wrote.
    assert.match(runner, /CHEMICAL_CLASSIFICATION_JSON = CHEMICAL_CLASSIFICATION_REPORT\n/);
    assert.match(stepReportsSource(), /CHEMICAL_CLASSIFICATION_DIR = Path\("chemical_classification"\)\n/);
    assert.match(stepReportsSource(), /CHEMICAL_CLASSIFICATION_REPORT = CHEMICAL_CLASSIFICATION_DIR \/ "chemical_classification\.json"\n/);
    assert.match(runner, /BIOACTIVITY_PROPERTIES_JSON = BIOACTIVITY_PROPERTIES_REPORT\n/);
    assert.match(stepReportsSource(), /BIOACTIVITY_PROPERTIES_DIR = Path\("bioactivity_properties"\)\n/);
    assert.match(stepReportsSource(), /BIOACTIVITY_PROPERTIES_REPORT = BIOACTIVITY_PROPERTIES_DIR \/ "bioactivity_properties\.json"\n/);
    assert.match(runner, /f"\{mac_count\} BGC-MAC attention scored", str\(chemical_classification_out\)/);
    assert.match(runner, /_report_npclassifier_status\(job_manager, job_id, report3\.metadata, chemical_classification_out\)/);
    assert.match(runner, /_report_classyfire_status\(job_manager, job_id, report3\.metadata, chemical_classification_out\)/);
    assert.match(runner, /_report_admet_ai_status\(job_manager, job_id, report4\.metadata, bioactivity_properties_out\)/);
    assert.match(runner, /\n\s+str\(bioactivity_properties_out\),\n\s+\)\n\s+_report_admet_ai_status/, 'the PIKAChU card names the Bioactivity & Properties report');
  });

  it('keeps none of the names web runs wrote before T84', () => {
    const hits = [];
    for (const file of getAllFiles(webSrcDir, ['.tsx', '.ts'])) {
      const m = fs.readFileSync(file, 'utf-8').match(/step3_chemical_classifications|step4_bioactivity_properties|step4_bioactivity\.tsv/);
      if (m) hits.push(`${path.relative(webSrcDir, file)}: "${m[0]}"`);
    }
    assert.deepStrictEqual(hits, []);
  });
});

describe('GCF network draws real BiG-SCAPE distances; one novelty definition (T64)', () => {
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
  const network = read('components/network/GcfNetworkGraph.tsx');
  const sources = getAllFiles(webSrcDir, ['.tsx', '.ts']).filter(
    (file) => !path.relative(webSrcDir, file).startsWith('tests')
  );

  it('builds edges only from metadata.bigscape, never a synthetic chain', () => {
    assert.match(network, /collapseBgcEdges\(bigscape\?\.edges\)/);
    assert.match(network, /readBigscapeMetadata\(report\)/);
    assert.doesNotMatch(network, /\bweight\s*:/, 'no constant edge weights');
    assert.doesNotMatch(network, /edgesList\.push\(\{\s*source:\s*members\[/, 'no member-to-member chain');
  });

  it('labels the cutoff from the run with BiG-SCAPE\'s < rule, never a hard-coded value', () => {
    assert.match(network, /distance < \$\{cutoff\}/);
    assert.match(network, /cutoff !== null/, 'no cutoff label without a recorded cutoff');
    assert.doesNotMatch(network, /0\.30|≤|&le;|Pfam domain similarity/);
  });

  it('checks singletons with gcf_id == null, never a "Singleton" sentinel', () => {
    const hits = sources.filter((file) => /['"]Singleton['"]/.test(fs.readFileSync(file, 'utf-8')));
    assert.deepStrictEqual(hits.map((f) => path.relative(webSrcDir, f)), []);
  });

  it('counts and labels novelty only through utils/novelty', () => {
    for (const consumer of [
      'components/dashboard/KpiBanner.tsx',
      'components/dashboard/TopHitsTable.tsx',
      'components/explorer/BgcDataGrid.tsx',
      'components/network/GcfNetworkGraph.tsx',
    ]) {
      const code = read(consumer);
      assert.match(code, /from '\.\.\/\.\.\/utils\/novelty'/, `${consumer} must import utils/novelty`);
      assert.doesNotMatch(code, /<=\s*15\b|similarity_to_mibig|\{bgc\.mibig_top_hit \?|!b\.mibig_top_hit/, `${consumer} has its own novelty rule`);
    }
    const labelled = sources.filter((file) => fs.readFileSync(file, 'utf-8').includes("'Novel candidate'"));
    assert.deepStrictEqual(labelled.map((f) => path.relative(webSrcDir, f)), ['utils/novelty.ts']);
  });

  it('shows a missing hit score as missing, never as 0%', () => {
    for (const consumer of ['components/dashboard/TopHitsTable.tsx', 'components/explorer/BgcDataGrid.tsx']) {
      const code = read(consumer);
      assert.doesNotMatch(code, /mibigHitScore\([^)]*\)\s*\?\?\s*0/, `${consumer} turns a missing score into 0`);
      assert.match(code, /score not reported/);
    }
    assert.doesNotMatch(network, /mibigHitScore\([^)]*\)\s*\?\?\s*0/);
  });
});

describe('the Stachelhaus-NN matcher has its own stage id (T68)', () => {
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
  const jobManager = fs.readFileSync(
    path.resolve(webDir, '..', 'src/funsuite_bgc_np/server/job_manager.py'),
    'utf-8'
  );
  const progress = read('pages/ProgressPage.tsx');

  it('names the matcher card stachelhaus_nn in the job manager and the progress telemetry', () => {
    const entry = jobManager.split('\n').find((l) => l.includes('"id": "stachelhaus_nn"'));
    assert.ok(entry, 'job_manager.py must list the stachelhaus_nn stage');
    assert.match(entry, /"name": "Stachelhaus-NN \(A-domain code matcher, FunSuite heuristic\)"/);
    // The page has no list of its own (T122): the card is the server's.
    assert.doesNotMatch(progress, /id: 'stachelhaus_nn'/);
  });

  it('keeps no stage called maspr: that id names only the upstream MASPR wrapper', () => {
    assert.doesNotMatch(jobManager, /"id": "maspr"/);
    assert.doesNotMatch(progress, /id: 'maspr'/);
    // The A-domain table lists each domain's producer; MASPR is only one of them: no component or page names it "MASPR & Harvester".
    for (const file of getAllFiles(webSrcDir, ['.tsx', '.ts'])) {
      assert.doesNotMatch(fs.readFileSync(file, 'utf-8'), /MASPR & Harvester/, `${path.relative(webSrcDir, file)} calls the A-domain table "MASPR & Harvester"`);
    }
  });
});

describe('icsBGC anchor-scan-only toggle and truthful boundaries (T71)', () => {
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
  const home = read('pages/HomePage.tsx');
  const progress = read('pages/ProgressPage.tsx');
  const matrix = read('components/inspector/ToolConsensusMatrix.tsx');
  const jobManager = fs.readFileSync(
    path.resolve(webDir, '..', 'src/funsuite_bgc_np/server/job_manager.py'),
    'utf-8'
  );

  it('offers the toggle as a labelled, focusable checkbox that is off by default', () => {
    assert.match(home, /const \[icsbgcAnchorScanOnly, setIcsbgcAnchorScanOnly\] = useState<boolean>\(false\)/);
    const toggle = findOpeningTags(home, 'input').find((t) => t.attributes.includes('id="icsbgc-anchor-scan-only"'));
    assert.ok(toggle, 'the launcher must render the icsBGC anchor-scan-only checkbox');
    assert.match(toggle.attributes, /type="checkbox"/);
    assert.match(toggle.attributes, /checked=\{icsbgcAnchorScanOnly\}/);
    assert.match(toggle.attributes, /focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400/);
    assert.match(toggle.attributes, /aria-describedby="icsbgc-mode-status"/);
    assert.match(home, /<label htmlFor="icsbgc-anchor-scan-only"/);
    assert.match(home, /id="icsbgc-mode-status"/);
    // Defaults puts cassis.pl boundaries back.
    assert.match(home, /setSelectedTools\(DEFAULT_SELECTED_TOOLS\);\n\s*setIcsbgcAnchorScanOnly\(false\);/);
  });

  it('sends the toggle as a boolean only with icsBGC, never a MEME location', () => {
    assert.match(home, /if \(isSelected\('icsbgc'\)\) options\.icsbgc_skip_cassis = icsbgcAnchorScanOnly;/);
    assert.match(read('services/api.ts'), /icsbgc_skip_cassis\?: boolean;/);
    for (const rel of ['pages/HomePage.tsx', 'services/api.ts']) {
      assert.doesNotMatch(read(rel), /meme_?(bin_?)?dir|meme_path/i, `${rel} must never name a MEME location`);
    }
  });

  it('blocks the launch when the asked-for mode is not ready on the server', () => {
    assert.match(home, /!icsbgcAnchorScanOnly && !availability\.icsbgc\.delimit_ready/);
    assert.match(home, /icsbgcAnchorScanOnly && !availability\.icsbgc\.anchor_scan_ready/);
    const api = read('services/api.ts');
    for (const field of ['delimit_ready', 'delimit_errors', 'anchor_scan_ready', 'anchor_scan_errors']) {
      assert.match(api, new RegExp(`${field}: `), `LauncherToolAvailability.icsbgc must carry ${field}`);
    }
  });

  it('names the icsBGC stage for both modes and its real summary file', () => {
    const name = 'icsBGC (PF05141 anchors; cassis.pl borders or anchor scan only)';
    const entry = jobManager.split('\n').find((l) => l.includes('"id": "icsbgc"'));
    assert.ok(entry && entry.includes(`"name": "${name}"`), 'job_manager.py must name both modes');
    assert.doesNotMatch(progress + jobManager, /icsbgc_predictions\.tsv|anchor scan \+ cassis\.pl borders/);
    // The card shows the server's whole line (loci per boundary_method), not a truncated one, and
    // the summary file the runner counted from (T122: the page names no file of its own).
    assert.match(progress, /font-mono leading-relaxed break-words[\s\S]{0,400}\{cardDetail\(tool, cardContext\)\}/);
    assert.match(progress, /<span className="font-bold">Output:<\/span> \{output\}/);
  });

  it('shows every evidence row with its boundary provenance in the consensus table', () => {
    assert.match(matrix, /import \{ boundaryProvenance \} from '\.\.\/\.\.\/utils\/boundaryProvenance';/);
    assert.match(matrix, /<th scope="col" className="pb-3">Boundaries<\/th>/);
    assert.match(matrix, /boundary\.kind === 'not_computed'/);
    assert.match(matrix, /Span is the anchor gene alone, not a delimited cluster\./);
  });

  it('never reads an anchor-only span as delimited', () => {
    const anchorOnly = boundaryProvenance({
      method: 'upstream:pyhmmer-PF05141@0.12.3',
      metadata: { boundary_method: 'not_computed', boundary_note: 'CASSIS boundary calling skipped (--skip-cassis)' },
    });
    assert.deepStrictEqual(anchorOnly, {
      kind: 'not_computed',
      method: 'not_computed',
      note: 'CASSIS boundary calling skipped (--skip-cassis)',
    });
    const delimited = boundaryProvenance({
      method: 'upstream:cassis@aacb854',
      metadata: { boundary_method: 'upstream:cassis@aacb854', boundary_note: null },
    });
    assert.deepStrictEqual(delimited, { kind: 'delimited', method: 'upstream:cassis@aacb854', note: null });
    // Nothing recorded about boundaries: the tool's own span, labelled with its method (or none).
    assert.deepStrictEqual(boundaryProvenance({ method: 'upstream:antismash@8.0.4', metadata: {} }), {
      kind: 'tool_span',
      method: 'upstream:antismash@8.0.4',
      note: null,
    });
    assert.deepStrictEqual(boundaryProvenance({}), { kind: 'tool_span', method: null, note: null });
    assert.strictEqual(boundaryProvenance({ metadata: { boundary_method: '  ' } }).kind, 'tool_span');
  });
});

describe('AGPL-3.0 source offer in the footer (T65)', () => {
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');

  it('links the source code from the footer, with the address the server reports', () => {
    const footer = read('components/layout/Footer.tsx');
    assert.match(footer, /<footer\b/, 'the offer lives in the <footer> landmark');
    assert.match(footer, /fetchServerInfo\(/, 'the address, version and licence come from GET /api/health');
    const link = findOpeningTags(footer, 'a').find((tag) => tag.attributes.includes('href={info.source_url}'));
    assert.ok(link, 'the footer must link info.source_url');
    assert.match(link.attributes, /rel="noopener noreferrer"/, 'an external link opened in a new tab needs rel');
    assert.match(footer, /Source code/, 'the link text names what it offers');
    // Users see the address `funsuite view --source-url` was given, never a copy baked into the bundle.
    assert.doesNotMatch(footer, /https?:\/\//, 'the footer must not hard-code an address');
  });

  it('gives the link a keyboard focus ring, a 24px target and a colour pair for both themes (WCAG 2.2 AA)', () => {
    const footer = read('components/layout/Footer.tsx');
    const link = findOpeningTags(footer, 'a').find((tag) => tag.attributes.includes('href={info.source_url}'));
    assert.ok(link);
    assert.match(link.attributes, /focus-visible:ring-2/, 'visible keyboard focus indicator');
    assert.match(link.attributes, /dark:focus-visible:ring-/, 'a focus ring for dark mode too');
    assert.match(link.attributes, /\bmin-h-6\b/, 'target of at least 24px');
    assert.match(link.attributes, /\btext-cyan-800\b/, 'light-mode link colour (6.9:1 on slate-50)');
    assert.match(link.attributes, /\bdark:text-cyan-300\b/, 'dark-mode link colour (13.8:1 on dark-950)');
    assert.match(link.attributes, /\bunderline\b/, 'a link is not told apart from text by colour alone');
    assert.doesNotMatch(footer, /text-\[\d/, 'font sizes come from the design tokens');
  });

  it('accepts only an http(s) source address from the server, since it becomes an href', () => {
    const api = read('services/api.ts');
    const start = api.indexOf('export async function fetchServerInfo');
    assert.ok(start >= 0, 'api.ts must export fetchServerInfo');
    const body = api.slice(start, api.indexOf('\n}\n', start));
    assert.match(body, /\/api\/health/);
    assert.match(body, /\^https\?:/, 'the address must start with http:// or https://');
    assert.match(body, /return null/, 'an unreachable server shows no offer rather than an invented one');
  });
});

describe('the launcher sizes its CPU slider from the server (T100)', () => {
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');

  it('reads the CPU count from GET /api/health and accepts only a positive whole number', () => {
    const api = read('services/api.ts');
    const start = api.indexOf('export async function fetchServerCpus');
    assert.ok(start >= 0, 'api.ts must export fetchServerCpus');
    const body = api.slice(start, api.indexOf('\n}\n', start));
    assert.match(body, /\/api\/health/);
    assert.match(body, /Number\.isInteger\(data\.cpus\)/, 'only a whole number sizes the slider');
    assert.match(body, /data\.cpus >= 1/, 'never 0 or a negative count');
    assert.match(body, /return null/, 'an unreachable server gives no count rather than an invented one');
  });

  it('has no thread number of its own: the maximum and the default are the server count', () => {
    const home = read('pages/HomePage.tsx');
    assert.match(home, /fetchServerCpus\(/, 'the launcher asks the server for its CPU count');
    assert.doesNotMatch(home, /useState<number>\(8\)/, 'no fixed default of 8 threads');
    const slider = findOpeningTags(home, 'input').find((tag) => tag.attributes.includes('id="cpu-threads-slider"'));
    assert.ok(slider, 'the CPU slider must exist');
    assert.match(slider.attributes, /max=\{serverCpus \?\? 1\}/, 'the maximum is the server CPU count, not a literal');
    assert.doesNotMatch(slider.attributes, /max=\{\d+\}/, 'no fixed maximum such as 32');
    assert.match(slider.attributes, /disabled=\{serverCpus === null\}/, 'no slider range is invented without a count');
    assert.match(slider.attributes, /aria-label="Parallel CPU Threads"/, 'the slider keeps its accessible name');
    assert.match(slider.attributes, /focus-visible:ring-2/, 'and its keyboard focus ring');
  });

  it('names no thread count in the request when the server reported none', () => {
    const home = read('pages/HomePage.tsx');
    assert.match(home, /if \(cpus !== null\) options\.cpus = cpus;/, 'cpus is sent only when known: the server default is every CPU');
    assert.doesNotMatch(home, /cpus:\s*cpus,/, 'the request never carries a stale fixed count');
  });
});

describe('Deep-PK is opt-in everywhere: launcher box, stage card and Bioactivity & Properties views (T95)', () => {
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
  const repoRoot = path.resolve(webDir, '..');
  const home = read('pages/HomePage.tsx');
  const progress = read('pages/ProgressPage.tsx');
  const api = read('services/api.ts');
  const card = read('components/bioactivity/DeepPkProfileCard.tsx');
  const jobManager = fs.readFileSync(path.join(repoRoot, 'src/funsuite_bgc_np/server/job_manager.py'), 'utf-8');
  const runner = fs.readFileSync(path.join(repoRoot, 'src/funsuite_bgc_np/server/pipeline_runner.py'), 'utf-8');

  it('offers the box as a labelled, focusable checkbox that is unticked by default (WCAG 2.2 AA)', () => {
    assert.match(home, /const \[deeppk, setDeeppk\] = useState<boolean>\(false\)/);
    const box = findOpeningTags(home, 'input').find((t) => t.attributes.includes('id="deeppk-opt-in"'));
    assert.ok(box, 'the launcher must render the Deep-PK checkbox');
    assert.match(box.attributes, /type="checkbox"/);
    assert.match(box.attributes, /checked=\{deeppk\}/);
    assert.match(box.attributes, /onChange=\{\(e\) => setDeeppk\(e\.target\.checked\)\}/);
    assert.match(box.attributes, /focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400/);
    assert.match(box.attributes, /aria-describedby="deeppk-status"/);
    assert.match(home, /<label htmlFor="deeppk-opt-in" className="flex items-start gap-2 min-h-6 py-0\.5 /, 'the label is the click target: at least 24px tall (WCAG 2.5.8)');
    // The label carries the privacy statement: what it sends and where.
    assert.match(
      home,
      /Predict pharmacokinetics\/toxicity with Deep-PK \(sends predicted structures to an external server\)/
    );
    assert.match(home, /id="deeppk-status" role="status"/);
    assert.match(home, /<section\s+aria-labelledby="deeppk-option-heading"/);
  });

  it('untick it on Defaults and on a replaced genome, and send it only when ticked, as a boolean', () => {
    assert.match(home, /setSelectedTools\(DEFAULT_SELECTED_TOOLS\);\n\s*setIcsbgcAnchorScanOnly\(false\);\n\s*setDeeppk\(false\);/);
    assert.match(home, /setStagedInfo\(null\);\n\s*setDeeppk\(false\);/);
    assert.match(home, /if \(deeppk\) options\.deeppk = true;/);
    assert.match(api, /deeppk\?: boolean;/);
    // Select All picks mining engines only: it must never tick the external service.
    assert.doesNotMatch(home, /setDeeppk\(true\)/);
    // The launcher never names an endpoint, a cache folder or a location for Deep-PK.
    for (const rel of ['pages/HomePage.tsx', 'services/api.ts']) {
      assert.doesNotMatch(read(rel), /deeppk_(endpoint|cache|dir|url)|deeppk-endpoint/i, `${rel} must not send Deep-PK settings`);
    }
  });

  it('shows the readiness from the server and blocks the launch when the ticked box would fail its pre-flight', () => {
    assert.match(api, /deeppk: \{ ready: boolean; errors: string\[\] \};/);
    assert.match(home, /deeppk && availability && !availability\.deeppk\.ready/);
    for (const text of [
      'availability.deeppk.ready',
      'availability.deeppk.errors[0]',
      'checked offline; the service is contacted only if you tick this box',
    ]) {
      assert.ok(home.includes(text), `the launcher status must mention ${text}`);
    }
    // Dual-theme colour pairs on the status lines.
    const section = home.slice(home.indexOf('id="deeppk-option-heading"'), home.indexOf('FunSuite Consensus & BiG-SCAPE'));
    for (const pair of [
      /text-emerald-800 dark:text-emerald-300/,
      /text-rose-700 dark:text-rose-300/,
      /text-amber-800 dark:text-amber-300/,
      /text-slate-700 dark:text-slate-300/,
    ]) {
      assert.match(section, pair);
    }
  });

  it('gives Deep-PK a stage card whose artifact is a file the runner really writes', () => {
    const entry = jobManager.split('\n').find((l) => l.includes('"id": "deeppk"'));
    assert.ok(entry && /"stage": _BIOACTIVITY\b/.test(entry), 'job_manager.py must have a Bioactivity & Properties deeppk card');
    // The page lists no card of its own (T122): the card is the server's, and the file it names is
    // what the runner writes and hands to the card, never an invented name.
    assert.doesNotMatch(progress, /id: 'deeppk'/);
    assert.match(runner, /BIOACTIVITY_PROPERTIES_JSON = BIOACTIVITY_PROPERTIES_REPORT\n/);
    assert.match(stepReportsSource(), /BIOACTIVITY_PROPERTIES_DIR = Path\("bioactivity_properties"\)\n/);
    assert.match(stepReportsSource(), /BIOACTIVITY_PROPERTIES_REPORT = BIOACTIVITY_PROPERTIES_DIR \/ "bioactivity_properties\.json"\n/);
    assert.match(runner, /_report_deeppk_status\(job_manager, job_id, report4\.metadata, bioactivity_properties_out\)/);
    assert.doesNotMatch(progress + jobManager, /deeppk_results\.json|deeppk_predictions|deeppk\/</);
  });

  it('shows a failed card loudly, in both themes, and announces it', () => {
    assert.match(progress, /tool\.status === 'failed'\s*\?\s*'bg-rose-50 dark:bg-rose-950\/30 border-rose-400 dark:border-rose-700'/);
    assert.match(progress, /bg-rose-100 text-rose-900 border border-rose-400 dark:bg-rose-950 dark:text-rose-300 dark:border-rose-700/);
    assert.match(progress, /role=\{tool\.status === 'failed' \? 'alert' : undefined\}/);
    assert.match(progress, /text-rose-800 dark:text-rose-300/);
  });

  it('tells "not requested", "failed", "no structure" and "unknown" apart, never a zero', () => {
    const smiles = 'CC(=O)Oc1ccccc1C(=O)O';
    const profile = { method: 'upstream:deep-pk@2026-09-29', endpoints: [], job_id: 'j' };
    assert.strictEqual(deepPkState(null), null);
    assert.strictEqual(deepPkState(undefined), null);
    assert.strictEqual(
      deepPkState({ bgc_id: 'B', predicted_structure_smiles: smiles, metadata: { deeppk_requested: false } }).kind,
      'not_requested'
    );
    // Not requested wins over "no structure": the run never asked, whatever the record holds.
    assert.strictEqual(deepPkState({ bgc_id: 'B', metadata: { deeppk_requested: false } }).kind, 'not_requested');
    assert.deepStrictEqual(
      deepPkState({
        bgc_id: 'B',
        predicted_structure_smiles: smiles,
        metadata: { deeppk_requested: true, deeppk_error: ' No valid molecules were provided ' },
      }),
      { kind: 'failed', error: 'No valid molecules were provided' }
    );
    assert.strictEqual(deepPkState({ bgc_id: 'B', metadata: { deeppk_requested: true } }).kind, 'no_smiles');
    assert.strictEqual(
      deepPkState({ bgc_id: 'B', predicted_structure_smiles: smiles, metadata: { deeppk_requested: true } }).kind,
      'no_answer'
    );
    // A report older than T95 records nothing about the request.
    assert.strictEqual(deepPkState({ bgc_id: 'B', predicted_structure_smiles: smiles, metadata: {} }).kind, 'unknown');
    assert.strictEqual(deepPkState({ bgc_id: 'B', metadata: {} }).kind, 'no_smiles');
    assert.strictEqual(deepPkState({ bgc_id: 'B', deeppk: profile, metadata: {} }).kind, 'available');
    // An answer wins over everything else that is recorded.
    assert.strictEqual(
      deepPkState({ bgc_id: 'B', deeppk: profile, metadata: { deeppk_requested: false, deeppk_error: 'x' } }).kind,
      'available'
    );
    const counts = deepPkStateCounts([
      { bgc_id: 'A', metadata: { deeppk_requested: false } },
      { bgc_id: 'B', metadata: { deeppk_requested: false } },
      { bgc_id: 'C', deeppk: profile },
      null,
    ]);
    assert.deepStrictEqual(counts, {
      available: 1,
      withheld: 0,
      failed: 0,
      not_requested: 2,
      no_smiles: 0,
      no_answer: 0,
      unknown: 0,
    });
    // T113: a partial structure was never sent, and that is not a service failure.
    const reason = 'incomplete structure: the SMILES has 1 wildcard atom(s) (`*`), so it is a fragment and not a whole compound';
    assert.deepStrictEqual(
      deepPkState({
        bgc_id: 'B',
        predicted_structure_smiles: 'OC(=O)C[*]',
        metadata: { deeppk_requested: true, withheld: { deeppk: reason } },
      }),
      { kind: 'withheld', reason }
    );
    assert.strictEqual(deepPkStateCounts([{ bgc_id: 'B', metadata: { withheld: { deeppk: reason } } }]).withheld, 1);
  });

  it('groups the 73 endpoints of a real Deep-PK answer by its own categories and cleans its interpretations', () => {
    // A recorded live answer for aspirin (tests/fixtures/deeppk/README.md): fixtures live in tests only.
    const raw = JSON.parse(
      fs.readFileSync(path.join(repoRoot, 'tests/fixtures/deeppk/poll_done_aspirin.json'), 'utf-8')
    );
    const record = (typeof raw === 'string' ? JSON.parse(raw) : raw)['0'];
    const byKey = new Map();
    for (const [key, value] of Object.entries(record)) {
      const m = key.match(/^\[([^/\]]+)\/([^\]]+)\] (Predictions|Probability|Interpretation)$/);
      if (!m) continue;
      const id = `${m[1]}/${m[2]}`;
      const entry = byKey.get(id) ?? { category: m[1], name: m[2] };
      entry[m[3]] = value;
      byKey.set(id, entry);
    }
    const endpoints = [...byKey.values()].map((e) => ({
      category: e.category,
      name: e.name,
      task: typeof e.Probability === 'number' ? 'classification' : 'regression',
      prediction: e.Predictions,
      probability: typeof e.Probability === 'number' ? e.Probability : null,
      interpretation: e.Interpretation ?? null,
    }));
    assert.strictEqual(endpoints.length, 73);
    const groups = groupDeepPkEndpoints([...endpoints].reverse());
    assert.deepStrictEqual(
      groups.map((g) => [g.category, g.endpoints.length]),
      [
        ['Absorption', 8],
        ['Distribution', 5],
        ['Metabolism', 13],
        ['Excretion', 3],
        ['Toxicity', 35],
        ['General Properties', 9],
      ]
    );
    // A category the service adds later is kept, after the known ones.
    const extra = groupDeepPkEndpoints([{ category: 'Novel', name: 'x', task: 'regression', prediction: 1 }, ...endpoints]);
    assert.strictEqual(extra[extra.length - 1].category, 'Novel');

    for (const e of endpoints) {
      const text = deepPkInterpretation(e.interpretation);
      assert.ok(text === null || !/<br|&nbsp;/i.test(text), `${e.name}: HTML must not reach the page`);
    }
    // Real values, verbatim: the interpretation with HTML line breaks, and the string "None".
    assert.strictEqual(
      deepPkInterpretation('MTRD <= 0.477: Low<br/>&nbsp;&nbsp;<br/>&nbsp;&nbsp;MTRD > 0.477: High'),
      'MTRD <= 0.477: Low MTRD > 0.477: High'
    );
    assert.strictEqual(deepPkInterpretation('None'), null);
    assert.strictEqual(deepPkInterpretation(null), null);
    assert.strictEqual(deepPkInterpretation('Safe  (High Confidence)'), 'Safe (High Confidence)');
    // A regression endpoint has no probability; the table shows no value for it (the card renders a dash).
    const caco = endpoints.find((e) => e.name === 'Caco-2 (logPaap)');
    assert.strictEqual(caco.task, 'regression');
    assert.strictEqual(caco.probability, null);
  });

  it('renders the Deep-PK card as an accessible, dual-theme table, with an empty state per case', () => {
    for (const th of findOpeningTags(card, 'th')) {
      assert.match(th.attributes, /scope="(col|row)"/, `<th> without scope: ${th.fullTag}`);
    }
    assert.match(card, /<caption className="sr-only">/);
    // The scrolling table region can be reached from the keyboard, with a visible focus ring.
    const region = findOpeningTags(card, 'div').find((t) => t.attributes.includes('role="region"'));
    assert.ok(region, 'the table wrapper must be a labelled region');
    assert.match(region.attributes, /tabIndex=\{0\}/);
    assert.match(region.attributes, /aria-label=/);
    assert.match(region.attributes, /focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400/);
    // Same-named properties keep both producers' labels: the block is its own card, apart from ADMET-AI's.
    assert.match(card, /kept apart from the ADMET-AI values/);
    // Truthful empty states, named after what happened, in both themes.
    for (const text of [
      'Deep-PK was not requested for this sample.',
      'Nothing was sent to the Deep-PK server',
      'Requested, but Deep-PK did not predict this structure',
      'has no predicted structure (SMILES)',
      'Requested, but no answer was recorded',
      'does not record whether Deep-PK was requested',
      'DEEPPK_HOW_TO_ENABLE',
      'DEEPPK_PRIVACY_STATEMENT',
    ]) {
      assert.ok(card.includes(text), `the card must say: ${text}`);
    }
    assert.match(card, /border-dashed border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-dark-950\/40/);
    assert.match(card, /border-rose-300 dark:border-rose-800 bg-rose-50 dark:bg-rose-950\/30/);
    assert.match(card, /role="alert"/);
    assert.match(card, /role="note"/);
    // No value is invented: predictions and probabilities print as returned, never rounded or defaulted.
    assert.match(card, /String\(endpoint\.prediction\)/);
    assert.match(card, /String\(endpoint\.probability\)/);
    assert.doesNotMatch(card, /\?\?\s*-?\d|\|\|\s*-?\d|toFixed|Math\.round/);
    const util = read('utils/deeppk.ts');
    assert.match(util, /the University of Queensland[\s\S]*7 days/);
    assert.match(util, /set deeppk\.enabled: true in config\/config\.yaml/);
    assert.match(util, /funsuite bioactivity-properties --deeppk/);
  });

  it('puts the card in the BGC page and the one-line summary above the Bioactivity & Properties table', () => {
    assert.match(read('pages/VisualizerPage.tsx'), /<DeepPkProfileCard bioactivity=\{[^}]+\} \/>/, 'the BGC page must render the Deep-PK card');
    const discovery = read('pages/DiscoveryPage.tsx');
    assert.match(discovery, /<DeepPkSampleSummary records=\{bgcs\.map\(\(b\) => b\.bioactivity_properties\)\} \/>/);
    // The summary says "not requested" when nothing was asked, never "0 profiled".
    assert.match(card, /not requested for this sample, so nothing was sent/);
  });

  it('reads the request flag the Python side writes and documents, in all three places', () => {
    const bioactivityProperties = fs.readFileSync(path.join(repoRoot, 'src/funsuite_bgc_np/bioactivity_properties.py'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs/data_dictionary.md'), 'utf-8');
    assert.match(bioactivityProperties, /"deeppk_requested": deeppk_requested/);
    assert.match(read('utils/deeppk.ts'), /bp\.metadata\?\.deeppk_requested/);
    assert.match(dictionary, /`deeppk_requested`/);
    assert.match(dictionary, /opt-in/);
    assert.match(dictionary, /`metadata\.deeppk\.enabled` is `false`/);
  });

  it('describes Deep-PK on the About page with its citation and the opt-in privacy statement', () => {
    const about = read('pages/AboutPipelinePage.tsx');
    const start = about.indexOf("name: 'Deep-PK'");
    assert.ok(start > 0, 'the About page must list Deep-PK');
    const block = about.slice(start, about.indexOf('},', start));
    assert.match(block, /doi: '10\.1093\/nar\/gkae254'/);
    assert.match(block, /Myung, de Sá & Ascher \(2024\)/);
    assert.match(block, /Off unless you ask for it/);
    assert.match(block, /University of Queensland/);
    assert.match(block, /7 days/);
    assert.doesNotMatch(about, /not in the web runner yet|but not in the web runner/);
  });
});

describe('CHAMOIS is opt-in everywhere: launcher box, stage card and Chemical Classification views (T101)', () => {
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
  const repoRoot = path.resolve(webDir, '..');
  const home = read('pages/HomePage.tsx');
  const progress = read('pages/ProgressPage.tsx');
  const api = read('services/api.ts');
  const card = read('components/classification/ChamoisClassesCard.tsx');
  const util = read('utils/chamois.ts');
  const jobManager = fs.readFileSync(path.join(repoRoot, 'src/funsuite_bgc_np/server/job_manager.py'), 'utf-8');
  const runner = fs.readFileSync(path.join(repoRoot, 'src/funsuite_bgc_np/server/pipeline_runner.py'), 'utf-8');

  it('offers the box as a labelled, focusable checkbox that is unticked by default (WCAG 2.2 AA)', () => {
    assert.match(home, /const \[chamois, setChamois\] = useState<boolean>\(false\)/);
    const box = findOpeningTags(home, 'input').find((t) => t.attributes.includes('id="chamois-opt-in"'));
    assert.ok(box, 'the launcher must render the CHAMOIS checkbox');
    assert.match(box.attributes, /type="checkbox"/);
    assert.match(box.attributes, /checked=\{chamois\}/);
    assert.match(box.attributes, /onChange=\{\(e\) => setChamois\(e\.target\.checked\)\}/);
    assert.match(box.attributes, /focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400/);
    assert.match(box.attributes, /aria-describedby="chamois-status"/);
    assert.match(home, /<label htmlFor="chamois-opt-in" className="flex items-start gap-2 min-h-6 py-0\.5 /, 'the label is the click target: at least 24px tall (WCAG 2.5.8)');
    // The label says what it does and that nothing leaves the machine.
    assert.match(
      home,
      /Predict ChemOnt classes from the BGC sequence with CHAMOIS \(runs locally, sends nothing anywhere\)/
    );
    assert.match(home, /id="chamois-status" role="status"/);
    assert.match(home, /<section\s+aria-labelledby="chamois-option-heading"/);
  });

  it('unticks it on Defaults and on a replaced genome, and sends it only when ticked, as a boolean', () => {
    // T243: the PARAS box is reset in the same two places, after CHAMOIS's
    assert.match(home, /setDeeppk\(false\);\n\s*setChamois\(false\);\n\s*(?:setParas\(false\);\n\s*)?\}\}/);
    assert.strictEqual((home.match(/setChamois\(false\)/g) || []).length, 2);
    assert.match(home, /if \(chamois\) options\.chamois = true;/);
    assert.match(api, /chamois\?: boolean;/);
    // Select All picks mining engines only: it must never tick the box.
    assert.doesNotMatch(home, /setChamois\(true\)/);
    // The launcher never names a binary, an environment or a path for CHAMOIS.
    for (const rel of ['pages/HomePage.tsx', 'services/api.ts']) {
      assert.doesNotMatch(read(rel), /chamois_(env|dir|path|binary)|FUNSUITE_CHAMOIS/i, `${rel} must not send CHAMOIS locations`);
    }
  });

  it('shows the readiness from the server and blocks the launch when the ticked box would fail its pre-flight', () => {
    assert.match(api, /chamois: \{ ready: boolean; errors: string\[\] \};/);
    assert.match(home, /chamois && availability && !availability\.chamois\.ready/);
    for (const text of [
      'availability.chamois.ready',
      'availability.chamois.errors[0]',
      'the chamois command, its packages and its bundled model were checked locally',
    ]) {
      assert.ok(home.includes(text), `the launcher status must mention ${text}`);
    }
    const section = home.slice(home.indexOf('id="chamois-option-heading"'), home.indexOf('id="deeppk-option-heading"'));
    for (const pair of [
      /text-emerald-800 dark:text-emerald-300/,
      /text-rose-700 dark:text-rose-300/,
      /text-slate-700 dark:text-slate-300/,
      /text-slate-600 dark:text-slate-400/,
    ]) {
      assert.match(section, pair);
    }
  });

  it('gives CHAMOIS a stage card whose artifact is a file the runner really writes', () => {
    const entry = jobManager.split('\n').find((l) => l.includes('"id": "chamois"'));
    assert.ok(entry && /"stage": _CLASSIFICATION\b/.test(entry), 'job_manager.py must have a Chemical Classification chamois card');
    assert.doesNotMatch(progress, /id: 'chamois'/, 'the page lists no card of its own (T122)');
    assert.match(runner, /CHEMICAL_CLASSIFICATION_JSON = CHEMICAL_CLASSIFICATION_REPORT\n/);
    assert.match(stepReportsSource(), /CHEMICAL_CLASSIFICATION_DIR = Path\("chemical_classification"\)\n/);
    assert.match(stepReportsSource(), /CHEMICAL_CLASSIFICATION_REPORT = CHEMICAL_CLASSIFICATION_DIR \/ "chemical_classification\.json"\n/);
    assert.match(runner, /_report_chamois_status\(job_manager, job_id, report3\.metadata, chemical_classification_out\)/);
    assert.doesNotMatch(progress + jobManager, /chamois_results\.json|chamois_predictions\.tsv/);
    // The completion text names an opt-in tool only when its card completed.
    assert.match(progress, /t\.id in OPTIONAL_TOOL_LABELS && t\.status === 'completed'/);
  });

  it('tells "not requested", "requested, no prediction", "no answer" and "unknown" apart, never a zero', () => {
    const block = { method: 'upstream:chamois@0.2.2', probability_threshold: 0.5, classes: [] };
    assert.strictEqual(chamoisState(null), null);
    assert.strictEqual(chamoisState(undefined), null);
    assert.strictEqual(chamoisState({ bgc_id: 'B', metadata: { chamois_requested: false } }).kind, 'not_requested');
    assert.deepStrictEqual(
      chamoisState({
        bgc_id: 'B',
        metadata: {
          chamois_requested: true,
          chamois_error: ' no region GenBank file located by its coordinates: no antiSMASH region file of scaffold X ',
        },
      }),
      { kind: 'failed', error: 'no region GenBank file located by its coordinates: no antiSMASH region file of scaffold X' }
    );
    assert.strictEqual(chamoisState({ bgc_id: 'B', metadata: { chamois_requested: true } }).kind, 'no_answer');
    // A report older than T101 records nothing about the request.
    assert.strictEqual(chamoisState({ bgc_id: 'B', metadata: {} }).kind, 'unknown');
    assert.strictEqual(chamoisState({ bgc_id: 'B' }).kind, 'unknown');
    // A prediction wins over everything else that is recorded; an empty class list is still an answer.
    assert.strictEqual(chamoisState({ bgc_id: 'B', chamois: block, metadata: { chamois_requested: true } }).kind, 'available');
    assert.strictEqual(chamoisState({ bgc_id: 'B', chamois: block, metadata: {} }).kind, 'available');
    // A recorded error is never hidden behind "not requested".
    assert.strictEqual(
      chamoisState({ bgc_id: 'B', metadata: { chamois_requested: false, chamois_error: 'x' } }).kind,
      'failed'
    );
    assert.deepStrictEqual(
      chamoisStateCounts([
        { bgc_id: 'A', metadata: { chamois_requested: false } },
        { bgc_id: 'B', metadata: { chamois_requested: false } },
        { bgc_id: 'C', chamois: block },
        { bgc_id: 'D', metadata: { chamois_requested: true, chamois_error: 'e' } },
        null,
      ]),
      { available: 1, failed: 1, not_requested: 2, no_answer: 0, unknown: 0 }
    );
  });

  it('lists the classes of a real CHAMOIS run, most probable first, with every value untouched', () => {
    // The committed upstream run on the gliotoxin region (tests/fixtures/chamois/README.md): fixtures live in tests only.
    const results = JSON.parse(fs.readFileSync(path.join(repoRoot, 'tests/fixtures/chamois/chamois_results.json'), 'utf-8'));
    const prediction = results.results[0];
    assert.strictEqual(prediction.method, 'upstream:chamois@0.2.2');
    assert.ok(prediction.classes.length > 1);
    const sorted = chamoisClassesByProbability(prediction);
    assert.strictEqual(sorted.length, prediction.classes.length);
    for (let i = 1; i < sorted.length; i++) {
      assert.ok(sorted[i - 1].probability >= sorted[i].probability, 'probabilities must not increase down the table');
    }
    // Sorting reorders, never rewrites: the same objects, all above upstream's own call.
    for (const klass of sorted) {
      assert.ok(prediction.classes.includes(klass));
      assert.ok(klass.probability > prediction.probability_threshold && klass.probability <= 1);
      assert.match(klass.chemont_id, /^CHEMONTID:\d{7}$/);
    }
    // The input is not mutated by the sort.
    assert.deepStrictEqual(prediction.classes.map((k) => k.chemont_id).sort(), sorted.map((k) => k.chemont_id).sort());
  });

  it('renders the CHAMOIS card as an accessible, dual-theme table, with an empty state per case', () => {
    for (const th of findOpeningTags(card, 'th')) {
      assert.match(th.attributes, /scope="(col|row)"/, `<th> without scope: ${th.fullTag}`);
    }
    assert.match(card, /<caption className="sr-only">/);
    const region = findOpeningTags(card, 'div').find((t) => t.attributes.includes('role="region"'));
    assert.ok(region, 'the table wrapper must be a labelled region');
    assert.match(region.attributes, /tabIndex=\{0\}/);
    assert.match(region.attributes, /aria-label=/);
    assert.match(region.attributes, /focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400/);
    // Kept apart from ClassyFire's labels: a different input (the genes, not the SMILES).
    assert.match(card, /independent of ClassyFire&apos;s\s+labels above/);
    assert.match(card, /CHAMOIS: ChemOnt classes from the BGC genes \(local, optional\)/);
    for (const text of [
      'CHAMOIS was not requested for this sample.',
      'Requested, but CHAMOIS gave no prediction for this BGC',
      'Requested, but no answer was recorded',
      'does not record whether CHAMOIS was requested',
      'CHAMOIS ran and called no class for this region',
      'CHAMOIS_HOW_TO_ENABLE',
      'CHAMOIS_LOCAL_STATEMENT',
      'CHAMOIS_CITATION',
    ]) {
      assert.ok(card.includes(text), `the card must say: ${text}`);
    }
    assert.match(card, /border-dashed border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-dark-950\/40/);
    assert.match(card, /border-rose-300 dark:border-rose-800 bg-rose-50 dark:bg-rose-950\/30/);
    assert.match(card, /role="alert"/);
    assert.match(card, /role="note"/);
    // The probability bar is decorative and hidden from assistive tech; the number is the content.
    assert.match(card, /aria-hidden="true"\s+className="hidden sm:block h-2 w-24/);
    // No value is invented: the probability is CHAMOIS' own (3 decimals shown), the count and ic come from the block.
    assert.match(card, /klass\.probability\.toFixed\(3\)/);
    assert.doesNotMatch(card, /\?\?\s*-?\d|\|\|\s*-?\d/);
    assert.match(util, /Larralde & Zeller \(2025\) bioRxiv, doi:10\.1101\/2025\.03\.13\.642868/);
    assert.match(util, /nothing is sent to any external service/);
    assert.match(util, /set chemical_classification\.chamois\.enabled: true in config\/config\.yaml/);
    // T250: that sentence names a config key of 40 characters with no space; the two notes that print it let it
    // break anywhere, or it pushes a 320 px page sideways (measured: 338 and 334 px wide without it).
    for (const note of [
      /<div className="min-w-0 space-y-1 text-xs leading-relaxed text-slate-700 dark:text-slate-300 \[overflow-wrap:anywhere\]">/,
      /<p className="min-w-0 text-xs leading-relaxed text-slate-700 dark:text-slate-300 \[overflow-wrap:anywhere\]">\s*<span className="font-semibold text-slate-900 dark:text-slate-100">CHAMOIS \(local, optional\): <\/span>/,
    ]) {
      assert.match(card, note);
    }
    assert.equal((card.match(/\{CHAMOIS_HOW_TO_ENABLE\}|\$\{CHAMOIS_HOW_TO_ENABLE\}/g) || []).length, 2, 'the two notes above are the only places that print it');
    assert.match(util, /funsuite chemical-classification --chamois/);
  });

  it('puts the card in the BGC page and the one-line summary above the Chemical Classification table', () => {
    assert.match(read('pages/VisualizerPage.tsx'), /<ChamoisClassesCard classification=\{[^}]+\} \/>/, 'the BGC page must render the CHAMOIS card');
    // In the visualizer it sits in the Chemical Classification tab, after (never inside) the ClassyFire tree.
    const visualizer = read('pages/VisualizerPage.tsx');
    const tab = visualizer.slice(visualizer.indexOf("shownTab === 'classification'"));
    assert.ok(tab.indexOf('<ChemotaxonomyTree') < tab.indexOf('<ChamoisClassesCard'));
    const discovery = read('pages/DiscoveryPage.tsx');
    assert.match(discovery, /<ChamoisSampleSummary records=\{bgcs\.map\(\(b\) => b\.chemical_classification\)\} \/>/);
    // The summary says "not requested" when nothing was asked, never "0 predicted".
    assert.match(card, /not requested for this sample, so no ChemOnt classes were predicted from the BGC genes/);
  });

  it('reads the request flags the Python side writes and documents, in all three places', () => {
    const chemicalClassification = fs.readFileSync(path.join(repoRoot, 'src/funsuite_bgc_np/chemical_classification.py'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs/data_dictionary.md'), 'utf-8');
    const models = fs.readFileSync(path.join(repoRoot, 'src/funsuite_bgc_np/consolidation/models.py'), 'utf-8');
    const types = read('types/bgc.ts');
    assert.match(chemicalClassification, /"chamois_requested": chamois_requested/);
    assert.match(chemicalClassification, /meta\["chamois_error"\] = chamois_error/);
    assert.match(chemicalClassification, /"chamois_skipped": not chamois/);
    assert.match(util, /cc\.metadata\?\.chamois_requested/);
    assert.match(util, /cc\.metadata\?\.chamois_error/);
    for (const key of ['chamois_requested', 'chamois_error', 'chamois_reason', 'chamois_skipped']) {
      assert.ok(dictionary.includes('`' + key + '`'), `the data dictionary must document ${key}`);
    }
    assert.match(dictionary, /CHAMOIS is opt-in/);
    assert.match(models, /metadata\["chamois_requested"\]/);
    assert.match(types, /`metadata\.chamois_requested`/);
    // The view reads the block and these two keys, nothing else of the record's metadata.
    assert.deepStrictEqual([...new Set([...util.matchAll(/cc\.metadata\?\.(\w+)/g)].map((m) => m[1]))].sort(), [
      'chamois_error',
      'chamois_requested',
    ]);
  });

  it('describes CHAMOIS on the About page with its citation and the local, opt-in statement', () => {
    const about = read('pages/AboutPipelinePage.tsx');
    const start = about.indexOf("name: 'CHAMOIS'");
    assert.ok(start > 0, 'the About page must list CHAMOIS');
    const block = about.slice(start, about.indexOf('},\n    {', start));
    assert.match(block, /doi: '10\.1101\/2025\.03\.13\.642868'/);
    assert.match(block, /Larralde & Zeller \(2025\)/);
    assert.match(block, /Off unless you ask for it/);
    assert.match(block, /nothing is sent anywhere/);
    assert.match(block, /GPL-3\.0-or-later/);
  });
});

describe('PARAS is opt-in everywhere: launcher box, stage card and the call as recorded (T243)', () => {
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
  const repoRoot = path.resolve(webDir, '..');
  const sources = {
    home: read('pages/HomePage.tsx'),
    api: read('services/api.ts'),
    progress: read('pages/ProgressPage.tsx'),
    about: read('pages/AboutPipelinePage.tsx'),
    table: read('components/structure/CoreRouteTable.tsx'),
    route: read('utils/structureRoute.ts'),
    jobManager: fs.readFileSync(path.join(repoRoot, 'src/funsuite_bgc_np/server/job_manager.py'), 'utf-8'),
    runner: fs.readFileSync(path.join(repoRoot, 'src/funsuite_bgc_np/server/pipeline_runner.py'), 'utf-8'),
  };
  const RING = 'focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none';

  /** Every rule of the PARAS launcher box, its card and its call, as problems found in `src` (empty when all hold). */
  const scan = (src) => {
    const found = [];
    const { home, api, progress, about, table, route, jobManager, runner } = src;
    // the box: a labelled, focusable checkbox, unticked by default, with its status, inside its own titled section
    if (!/const \[paras, setParas\] = useState<boolean>\(false\)/.test(home)) found.push('unticked by default');
    const box = findOpeningTags(home, 'input').find((t) => t.attributes.includes('id="paras-opt-in"'));
    if (!box) found.push('the launcher renders the PARAS checkbox');
    else {
      if (!/type="checkbox"/.test(box.attributes) || !/checked=\{paras\}/.test(box.attributes)) found.push('a checkbox bound to paras');
      if (!/onChange=\{\(e\) => setParas\(e\.target\.checked\)\}/.test(box.attributes)) found.push('a checkbox bound to paras');
      if (!box.attributes.includes(RING)) found.push('the focus ring pair');
      if (!/accent-cyan-700 dark:accent-cyan-500/.test(box.attributes)) found.push('the checked state at 3:1 in both themes');
      if (!/w-4 h-4 shrink-0/.test(box.attributes)) found.push('the box keeps its 16px beside a long label');
      if (!/aria-describedby="paras-status"/.test(box.attributes)) found.push('described by its status');
    }
    if (!/<label htmlFor="paras-opt-in" className="flex items-start gap-2 min-h-6 py-0\.5 text-xs text-slate-800 dark:text-slate-200 /.test(home)) found.push('the label is the 24px click target, its text paired in both themes');
    if (!home.includes('Add PARAS substrate calls for the A domains (runs locally, sends nothing anywhere)')) found.push('the label says what it does and that nothing leaves the machine');
    if (!/id="paras-status" role="status" className="pl-6 space-y-1 text-caption /.test(home)) found.push('the status is announced and no smaller than 12.33px');
    if (!/<section\s+aria-labelledby="paras-option-heading"/.test(home) || !/<h4 id="paras-option-heading" className="text-xs font-bold text-slate-900 dark:text-white">/.test(home)) found.push('its own titled section');
    const start = home.indexOf('id="paras-option-heading"');
    const section = start < 0 ? '' : home.slice(start, home.indexOf('id="chamois-option-heading"'));
    for (const pair of ['text-emerald-800 dark:text-emerald-300', 'text-rose-700 dark:text-rose-300', 'text-slate-700 dark:text-slate-300', 'text-slate-600 dark:text-slate-400']) {
      if (!section.includes(pair)) found.push(`the status colours are paired: ${pair}`);
    }
    if (/text-\[(?:[0-9]|1[01])px\]|text-slate-[45]00(?! dark)/.test(section.replace(/dark:text-slate-[45]00/g, ''))) found.push('no text under 12.33px and no bare slate-400/500');
    // the web asks the standard model only: the all-substrates model is never offered
    if (/paras-all-substrates|all-substrates|parasect/i.test(section)) found.push('the launcher offers no other model');
    if (!/CHEMICAL_STRUCTURE_PARAS_MODEL = PARAS_DEFAULT_MODEL/.test(runner) || !/\["--paras", "--paras-model", CHEMICAL_STRUCTURE_PARAS_MODEL\] if paras else \[\]/.test(runner)) found.push('the web job asks the standard model only');
    // reset with the other opt-in boxes, sent only when ticked, as a boolean, and never a location or a model
    if ((home.match(/setParas\(false\)/g) || []).length !== 2) found.push('unticked on Defaults and on a replaced genome');
    if (/setParas\(true\)/.test(home)) found.push('nothing ticks it but the user');
    if (!/if \(paras\) options\.paras = true;/.test(home) || !/paras\?: boolean;/.test(api)) found.push('sent only when ticked, as a boolean');
    if (/paras_(?:env|dir|model|path)|FUNSUITE_PARAS/i.test(home + api)) found.push('no PARAS location or model from the client');
    // readiness from the server, and a ticked box that would fail its pre-flight blocks the launch
    if (!/paras: \{ ready: boolean; errors: string\[\] \};/.test(api)) found.push('the server says whether PARAS can run');
    if (!/paras && availability && !availability\.paras\.ready/.test(home) || !home.includes("run 'funsuite setup --tools paras' on the server")) found.push('a ticked box that cannot run blocks the launch, naming the setup command');
    // the stage card: opt-in, the Chemical Structure step, filled from the report the runner really wrote; the page keeps no list of its own
    const entry = jobManager.split('\n').find((l) => l.includes('"id": "paras"'));
    if (!entry || !/"stage": _STRUCTURE\b/.test(entry) || !/"optIn": True/.test(entry)) found.push('a Chemical Structure opt-in card in job_manager.py');
    if (!/_report_paras_status\(job_manager, job_id, report, report_json\)/.test(runner)) found.push('the card is filled from the Chemical Structure report');
    if (/id: 'paras'/.test(progress) || !/paras: 'PARAS A-domain substrate calls'/.test(progress)) found.push('the completion text names it from the card, no list of its own');
    // the About page names the opt-in and the rank
    if (!about.includes("name: 'PARAS / PARASECT (tool id: paras)'") || !about.includes('Opt-in:')) found.push('the About page says it is opt-in');
    // the call as recorded: the score kind and the alternatives only when the producer wrote them, the numbers unchanged
    if (!route.includes('...(scoreKind !== null ? { scoreKind } : {})') || !route.includes('...(alternatives.length > 0 ? { alternatives } : {})')) found.push('a call of the other predictors reads as before');
    if (!table.includes('as the predictor gave it{call.scoreKind ? `; score kind ${call.scoreKind}` : \'\'}')) found.push('the score kind is printed as recorded');
    if (!table.includes('{call.alternatives && (') || !/`\$\{alt\.substrate\}\$\{alt\.confidence !== null \? ` \$\{alt\.confidence\}` : ''\}`/.test(table)) found.push('the alternatives are printed as recorded');
    return found;
  };

  it('holds on the real sources', () => {
    assert.deepStrictEqual(scan(sources), []);
  });

  it('fails each rule on a mutated source', () => {
    const mutated = (key, from, to) => {
      assert.ok(sources[key].includes(from), `the mutation target is in ${key}: ${from.slice(0, 60)}`);
      return { ...sources, [key]: sources[key].replace(from, to) };
    };
    const some = (src, words) => {
      const found = scan(src);
      assert.ok(found.some((f) => f.includes(words)), `expected a finding with "${words}", got ${JSON.stringify(found)}`);
    };
    some(mutated('home', 'const [paras, setParas] = useState<boolean>(false)', 'const [paras, setParas] = useState<boolean>(true)'), 'unticked by default');
    some(mutated('home', 'id="paras-opt-in"\n', 'id="paras-box"\n'), 'renders the PARAS checkbox');
    some(mutated('home', `onChange={(e) => setParas(e.target.checked)}\n                      aria-describedby="paras-status"\n                      className="mt-0.5 w-4 h-4 shrink-0 rounded border-slate-400 dark:border-slate-600 accent-cyan-700 dark:accent-cyan-500 ${RING}"`, `onChange={(e) => setParas(e.target.checked)}\n                      aria-describedby="paras-status"\n                      className="mt-0.5 w-4 h-4 shrink-0 rounded border-slate-400 dark:border-slate-600 accent-cyan-700 dark:accent-cyan-500"`), 'focus ring pair');
    some(mutated('home', 'aria-describedby="paras-status"', 'aria-describedby="x"'), 'described by its status');
    some(mutated('home', 'w-4 h-4 shrink-0 rounded', 'w-4 h-4 rounded'), 'keeps its 16px');
    some(mutated('home', '<label htmlFor="paras-opt-in" className="flex items-start gap-2 min-h-6 py-0.5', '<label htmlFor="paras-opt-in" className="flex items-start gap-2 py-0.5'), '24px click target');
    some(mutated('home', 'Add PARAS substrate calls for the A domains (runs locally, sends nothing anywhere)', 'Add PARAS substrate calls'), 'nothing leaves the machine');
    some(mutated('home', 'id="paras-status" role="status" className="pl-6 space-y-1 text-caption ', 'id="paras-status" role="status" className="pl-6 space-y-1 text-[10px] '), '12.33px');
    some(mutated('home', 'Checking whether PARAS can run on this server…</p>', 'Checking whether PARAS can run on this server…</p><p className="text-slate-400">x</p>'), 'bare slate-400/500');
    some(mutated('home', '<span>Add PARAS substrate calls', '<select aria-label="model"><option>paras-all-substrates</option></select><span>Add PARAS substrate calls'), 'offers no other model');
    some(mutated('runner', 'CHEMICAL_STRUCTURE_PARAS_MODEL = PARAS_DEFAULT_MODEL', 'CHEMICAL_STRUCTURE_PARAS_MODEL = "paras-all-substrates"'), 'standard model only');
    some(mutated('home', '                    setChamois(false);\n                    setParas(false);', '                    setChamois(false);'), 'replaced genome');
    some(mutated('home', 'if (paras) options.paras = true;', 'options.paras = paras;'), 'only when ticked');
    some(mutated('api', '  paras?: boolean;\n', '  paras?: boolean;\n  paras_model?: string;\n'), 'no PARAS location or model');
    some(mutated('home', 'paras && availability && !availability.paras.ready', 'false'), 'blocks the launch');
    some(mutated('jobManager', '"stage": _STRUCTURE, "optIn": True},\n', '"stage": _STRUCTURE},\n'), 'opt-in card');
    some(mutated('runner', '_report_paras_status(job_manager, job_id, report, report_json)', 'pass'), 'filled from the Chemical Structure report');
    some(mutated('progress', "  paras: 'PARAS A-domain substrate calls',\n", ''), 'completion text');
    some(mutated('route', '...(scoreKind !== null ? { scoreKind } : {})', 'scoreKind'), 'reads as before');
    some(mutated('table', 'as the predictor gave it{call.scoreKind ? `; score kind ${call.scoreKind}` : \'\'}', 'as the predictor gave it'), 'score kind is printed');
    some(mutated('table', '{call.alternatives && (', '{false && ('), 'alternatives are printed');
  });

  it('reads a PARAS call as recorded and every other call exactly as before', () => {
    const record = {
      bgc_id: 'B',
      structure_route: 'A_ASSEMBLE',
      cores: [{ locus_tag: 'g', structure_route: 'A_ASSEMBLE' }],
      a_domains: [
        {
          domain_id: 'd',
          locus_tag: 'g',
          domain_type: 'A',
          predicted_substrate: 'Pro',
          tool: 'antiSMASH_NRPSPredictor',
          predictor_calls: [
            { tool: 'antiSMASH_NRPSPredictor', substrate: 'Pro', confidence: 1, rank: 1 },
            {
              tool: 'PARAS',
              substrate: 'proline',
              confidence: 0.13849168639822956,
              rank: 2,
              score_kind: 'vote_fraction',
              alternatives: [{ substrate: 'leucine', confidence: 0.12, rank: 2 }],
            },
          ],
        },
      ],
    };
    const calls = coreEvidence(record).rows[0].domains[0].calls;
    assert.deepStrictEqual(calls[0], { tool: 'antiSMASH_NRPSPredictor', substrate: 'Pro', confidence: 1, rank: 1 });
    assert.deepStrictEqual(calls[1], {
      tool: 'PARAS',
      substrate: 'proline',
      confidence: 0.13849168639822956,
      rank: 2,
      scoreKind: 'vote_fraction',
      alternatives: [{ substrate: 'leucine', confidence: 0.12, rank: 2 }],
    });
  });
});

describe('the MIBiG class is the hit\'s biosynthetic cluster_type, with the reason when null (T106)', () => {
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
  const repoRoot = path.resolve(webDir, '..');
  const tree = read('components/classification/ChemotaxonomyTree.tsx');
  const discovery = read('pages/DiscoveryPage.tsx');
  const chemicalClassification = fs.readFileSync(path.join(repoRoot, 'src/funsuite_bgc_np/chemical_classification.py'), 'utf-8');
  const dictionary = fs.readFileSync(path.join(repoRoot, 'docs/data_dictionary.md'), 'utf-8');
  const models = fs.readFileSync(path.join(repoRoot, 'src/funsuite_bgc_np/consolidation/models.py'), 'utf-8');

  it('labels the value a biosynthetic class, never a ChemOnt or "secondary metabolite" category', () => {
    assert.match(tree, /MIBiG Biosynthetic Class \(KnownClusterBlast\)/);
    assert.match(discovery, /MIBiG-hit Biosynthetic Class/);
    assert.doesNotMatch(tree, /MIBiG Secondary Metabolite Category/);
  });

  it('shows the recorded reason instead of claiming "No MIBiG hit" for a hit without a class', () => {
    assert.match(tree, /classification\.metadata\?\.mibig_chemical_class_reason/);
    assert.doesNotMatch(tree, /No MIBiG hit/);
    // No made-up value stands in for a missing class.
    assert.match(tree, /\{mibigReason \?\? 'No class recorded for this BGC\.'\}/);
  });

  it('reads the reason key the Python side writes, and documents it in the dictionary', () => {
    assert.match(chemicalClassification, /meta\["mibig_chemical_class_reason"\] = mibig_class_reason/);
    assert.ok(dictionary.includes('`mibig_chemical_class_reason`'), 'the data dictionary must document the reason key');
    assert.match(dictionary, /biosynthetic class, not a ChemOnt or NPClassifier class/);
    assert.match(models, /mibig_chemical_class: str \| None = None {2}# .*cluster_type/);
  });
});

describe('the launcher says why the server lacks the variables funsuite setup stored (fix-e2e-web)', () => {
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
  const home = read('pages/HomePage.tsx');
  const api = read('services/api.ts');

  it('reads env_warning from GET /api/health and never invents one', () => {
    const start = api.indexOf('export async function fetchServerEnvWarning');
    assert.ok(start >= 0, 'api.ts must export fetchServerEnvWarning');
    const body = api.slice(start, api.indexOf('\n}\n', start));
    assert.match(body, /\/api\/health/);
    assert.match(body, /typeof data\.env_warning === 'string'/, 'only the server text is shown');
    assert.match(body, /return null/, 'an unreachable server or no warning shows nothing');
  });

  it('shows the server text in an alert banner with a light and a dark colour pair', () => {
    assert.match(home, /fetchServerEnvWarning\(/);
    const banner = home.slice(home.indexOf('{envWarning && ('), home.indexOf('{!stagedInfo ? ('));
    assert.match(banner, /role="alert"/);
    assert.match(banner, /\{envWarning\}/, 'the text comes from the server, not from the page');
    assert.match(banner, /bg-amber-50[^"]*dark:bg-amber-950\/40/, 'a light background with its dark counterpart');
    assert.match(banner, /text-amber-950[^"]*dark:text-amber-200/, 'text meeting 4.5:1 in both themes');
    assert.match(banner, /break-words/, 'the long variable list must not widen the card');
    assert.doesNotMatch(banner, /text-slate-[45]00(?!\s|")/);
  });
});

describe('tool cards keep their own first sentence when the banner explains the server (fix-e2e-web)', () => {
  const long =
    "Perl modules required by cassis.pl are missing: Bio::SeqIO, Roman. They are installed when workflow/envs/cassis.yaml is created; nothing is installed at run time. FUNSUITE_CASSIS_ENV is stored in this conda environment (/e/funsuite-bgc-np) but this process does not have it: run 'conda deactivate && conda activate funsuite-bgc-np'.";
  const availability = {
    cassis: { ready: false, errors: [long, 'second'] },
    bgc_annotate: { ready: false, errors: [long] },
    icsbgc: { delimit_ready: false, delimit_errors: [long], anchor_scan_ready: true, anchor_scan_errors: [] },
    deeppk: { ready: true, errors: [] },
    chamois: { ready: false, errors: [long] },
    paras: { ready: false, errors: [long] },
  };

  it('cuts every error to its first sentence and points at the banner', () => {
    const brief = briefReason(long);
    assert.strictEqual(
      brief,
      `Perl modules required by cassis.pl are missing: Bio::SeqIO, Roman. ${SEE_SERVER_WARNING}`,
    );
    assert.doesNotMatch(brief, /conda deactivate/, 'the remedy is stated once, in the banner');
    const out = briefAvailability(availability, 'the server warning');
    assert.deepStrictEqual(out.cassis.errors, [brief, briefReason('second')]);
    assert.deepStrictEqual(out.bgc_annotate.errors, [brief]);
    assert.deepStrictEqual(out.icsbgc.delimit_errors, [brief]);
    assert.deepStrictEqual(out.chamois.errors, [brief]);
    assert.deepStrictEqual(out.paras.errors, [brief]);
    assert.deepStrictEqual(out.deeppk.errors, [], 'a ready tool has no error to shorten');
    assert.strictEqual(out.cassis.ready, false, 'readiness is never changed, only the wording');
  });

  it('changes nothing without a server warning, so a real problem keeps its full text', () => {
    assert.strictEqual(briefAvailability(availability, null), availability);
    assert.strictEqual(briefAvailability(availability, ''), availability);
    assert.strictEqual(briefAvailability(null, 'w'), null);
  });

  it('is what the launcher reads its availability through', () => {
    const home = fs.readFileSync(path.join(webSrcDir, 'pages/HomePage.tsx'), 'utf-8');
    assert.match(home, /briefAvailability\(serverAvailability, envWarning\)/);
  });
});

describe('a loaded dataset with no BGC is not "no dataset", and no evidence row shows an empty pill (fix-e2e-tools, T140)', () => {
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
  const dashboard = read('pages/DashboardPage.tsx');
  const matrix = read('components/inspector/ToolConsensusMatrix.tsx');
  const notice = read('components/common/NoBgcNotice.tsx');

  // The five views that list, draw or score BGCs, each with the screen it shows for "no dataset".
  const PAGES = [
    ['pages/DashboardPage.tsx', 'No Consolidated Dataset Loaded'],
    ['pages/ExplorerPage.tsx', 'No Consolidated Dataset Loaded'],
    ['pages/DiscoveryPage.tsx', 'No Consolidated Dataset Loaded'],
    ['pages/VisualizerPage.tsx', 'No biosynthetic gene cluster selected'],
    ['components/network/GcfNetworkGraph.tsx', 'No Consolidated Dataset Loaded'],
  ];

  it('tells a loaded zero-BGC dataset from the empty context, and keeps the captains panel visible', () => {
    // A starfish-only run (or a small slice) has a sample id, no BGC and real candidate captains.
    const zero = dashboard.indexOf('bgcs.length === 0 && report.sample_id');
    const none = dashboard.indexOf('No Consolidated Dataset Loaded');
    assert.ok(zero > 0, 'the dashboard must branch on a loaded dataset that has no BGC');
    assert.ok(zero < none, 'the loaded-dataset branch must come before the "no dataset" screen');
    const branch = dashboard.slice(zero, none);
    assert.match(branch, /<MobilomeRadar \/>/);
    assert.match(branch, /<NoBgcNotice navigate=\{navigate\}/);
  });

  it('shows the same notice on all five pages, before their "no dataset" screen, and keeps that screen for no dataset (T140)', () => {
    for (const [rel, noDataset] of PAGES) {
      const code = read(rel);
      const zero = code.indexOf('bgcs.length === 0 && report.sample_id');
      const none = code.indexOf(noDataset);
      assert.ok(zero > 0, `${rel} must branch on a loaded dataset that has no BGC`);
      assert.ok(none > 0, `${rel} must keep its screen for no dataset: ${noDataset}`);
      assert.ok(zero < none, `${rel}: the zero-BGC branch must come before the "${noDataset}" screen`);
      assert.match(code.slice(zero, none), /<NoBgcNotice\b/, `${rel} must show NoBgcNotice for a zero-BGC dataset`);
      assert.match(code, /import \{ NoBgcNotice \} from '[^']*common\/NoBgcNotice'/);
    }
    // Each page says what it has nothing to show.
    for (const [rel] of PAGES) {
      assert.match(read(rel), /nothingTo="[^"]+"/, `${rel} must say what it has nothing to show`);
    }
  });

  it('keeps the navigation to every page for a loaded dataset that has no BGC, not only for one that has', () => {
    const navbar = read('components/layout/Navbar.tsx');
    assert.match(
      navbar,
      /const hasActiveRun = \(Array\.isArray\(report\.bgcs\) && report\.bgcs\.length > 0\) \|\| !!report\.sample_id;/
    );
  });

  it('draws the notice as a labelled, dual-theme section from what the report records, with a real button', () => {
    assert.match(notice, /aria-labelledby="zero-bgc-heading"/);
    assert.match(notice, /id="zero-bgc-heading"/);
    assert.match(notice, /No consolidated BGCs in \{report\.sample_id\}/);
    assert.match(notice, /report\.tools_detected/);
    assert.match(notice, /Tools that reported:/);
    assert.match(notice, /type="button"/);
    assert.match(notice, /focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400/);
    assert.match(notice, /aria-hidden="true"/, 'the icon is decorative');
    // Dual theme: every light colour class has a dark counterpart.
    assert.match(notice, /bg-white dark:bg-dark-900/);
    assert.match(notice, /border-slate-200 dark:border-slate-800/);
    // The button's own border is a control boundary: at least 3:1 on both surfaces (slate-500 is 4.8:1 on white).
    assert.match(notice, /border border-slate-500 dark:border-slate-500 bg-white dark:bg-dark-900/);
    assert.match(notice, /text-slate-700 dark:text-slate-300/);
    assert.match(notice, /text-cyan-700 dark:text-cyan-300/);
    assert.doesNotMatch(notice, /text-slate-[45]00(?! dark)/);
    assert.doesNotMatch(notice, /text-cyan-[456]00(?! dark)/);
    assert.doesNotMatch(notice, /text-\[(?:[0-9]|10)px\]/);
    // No invented number or placeholder: it counts nothing and falls back to nothing.
    assert.doesNotMatch(notice, /\|\|\s*\d|\?\?\s*\d|Math\.|MOCK_|\.length\s*[*+/-]/);
  });

  it('never renders an empty class pill for a tool that reports no class (CASSIS)', () => {
    assert.match(matrix, /\{p\.raw_class \? \(/);
    assert.match(matrix, />Not reported<\/span>/);
    assert.match(matrix, /text-caption italic text-slate-600 dark:text-slate-400/);
  });
});

describe('the launcher asks the server about its installation when the page opens, not after an upload (T140)', () => {
  const home = fs.readFileSync(path.join(webSrcDir, 'pages', 'HomePage.tsx'), 'utf-8');
  // The effect (from `useEffect(` to its dependency list) that holds a call.
  const effectAround = (code, call) => {
    const at = code.indexOf(call);
    assert.ok(at >= 0, `HomePage must call ${call}`);
    const start = code.lastIndexOf('useEffect(', at);
    const deps = code.indexOf('\n  }, [', at);
    assert.ok(start >= 0 && deps > at, `${call} must sit inside a useEffect`);
    return { body: code.slice(start, deps), deps: code.slice(deps, code.indexOf(']', deps) + 1) };
  };

  it('requests /api/tools/availability in an effect that is not gated by the staged genome', () => {
    const effect = effectAround(home, 'fetchLauncherToolAvailability()');
    assert.doesNotMatch(effect.body, /isConfiguring|stagedInfo/, 'the request must not wait for an upload');
    assert.doesNotMatch(effect.body, /if \(!is\w+\) return/);
    assert.match(effect.deps, /\[availabilityAttempt\]/, 'it runs on mount and when a failed check is retried');
    assert.equal(
      home.split('fetchLauncherToolAvailability()').length - 1,
      1,
      'one request site: the cards, the BGC Annotate status and the error text all come from it'
    );
  });

  it('keeps the answer for the life of the page: staging a genome does not clear it or ask again', () => {
    const effect = effectAround(home, 'fetchLauncherToolAvailability()');
    assert.doesNotMatch(effect.body, /setAvailability\(null\)/, 'a staged genome must not blank an answer already received');
    // Only a check that FAILED is asked again when a genome is staged.
    const retry = effectAround(home, 'setAvailabilityAttempt((n) => n + 1)');
    assert.match(retry.body, /isConfiguring && availabilityError !== null/);
    assert.match(retry.deps, /\[isConfiguring\]/);
  });

  it('keeps the error text of a failed check and the answer as the server gave it', () => {
    assert.match(home, /Could not check this server's tool installation\./);
    assert.match(home, /if \(!cancelled\) setAvailability\(result\);/);
    assert.match(home, /Checking this server's installation…/, 'the card still says so while the request is in flight');
  });
});

describe('FunBGCeX\'s FunBGCs entry is shown as such, never as a MIBiG hit (T134)', () => {
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
  const sources = getAllFiles(webSrcDir, ['.tsx', '.ts']).filter(
    (file) => !path.relative(webSrcDir, file).startsWith('tests')
  );
  const rel = (file) => path.relative(webSrcDir, file);
  const card = read('components/common/FunbgcsEntry.tsx');
  const synteny = read('components/inspector/SyntenyTab.tsx');

  it('reads mibig_top_hit only through utils/funbgcs (mibigHitOf), never as a raw field of a view', () => {
    const offenders = sources
      .filter((file) => !['utils/funbgcs.ts', 'utils/novelty.ts', 'types/bgc.ts'].includes(rel(file)))
      // The card's own sentence about old reports names the field in a string, not a read of it.
      .filter((file) => /\.mibig_top_hit\b/.test(fs.readFileSync(file, 'utf-8')))
      .map(rel);
    assert.deepStrictEqual(offenders, [], 'views read the MIBiG hit through knownClusterHit / mibigHitOf');
  });

  it('never links a FunBGCs id to MIBiG, and builds the FunBGCs link in one place', () => {
    const mibigLinks = sources.filter((file) => fs.readFileSync(file, 'utf-8').includes('mibig.secondarymetabolites.org'));
    assert.deepStrictEqual(mibigLinks.map(rel), ['components/inspector/SyntenyTab.tsx']);
    // The MIBiG link takes its accession from the MIBiG hit (knownClusterHit), which excludes FunBGCs ids.
    assert.match(synteny, /const hit = knownClusterHit\(bgc\);/);
    assert.match(synteny, /repository\/\$\{hit\.accession\}/);
    const funbgcsLinks = sources.filter((file) => fs.readFileSync(file, 'utf-8').includes('staffweb1.cityu.edu.hk'));
    assert.deepStrictEqual(funbgcsLinks.map(rel), ['utils/funbgcs.ts']);
    assert.match(card, /funbgcsEntryUrl\(entry\.accession\)/);
  });

  it('shows the entry apart from the MIBiG hit in the Synteny tab, also when there is no MIBiG hit', () => {
    assert.match(synteny, /const funbgcs = funbgcsEntryOf\(bgc\);/);
    assert.strictEqual((synteny.match(/<FunbgcsEntryCard view=\{funbgcs\} \/>/g) ?? []).length, 2, 'once per branch');
    const empty = synteny.slice(synteny.indexOf('if (!hit) {'), synteny.indexOf('// Synteny Visualization Dimensions'));
    assert.match(empty, /No MIBiG Homolog Recorded/);
    assert.match(empty, /<FunbgcsEntryCard view=\{funbgcs\} \/>/);
  });

  it('labels the entry a FunBGCs entry that is not a MIBiG hit, with its provenance and score', () => {
    assert.match(card, /FunBGCeX Similar BGC \(FunBGCs database\)/);
    assert.match(card, /\{FUNBGCS_ENTRY_LABEL\}, not a MIBiG hit/);
    assert.match(card, /FunBGCeX similarity score/);
    assert.match(card, /entry\.method \?\? 'not declared'/);
    assert.match(card, /'not reported'/, 'a missing score or metabolite is said to be missing, never 0');
    assert.match(card, /fromMibigField &&/, 'an old report says where its entry was stored');
  });

  it('keeps the entry\'s link and tags accessible in light and dark mode', () => {
    const anchors = findOpeningTags(card, 'a').map((tag) => tag.fullTag);
    assert.strictEqual(anchors.length, 1, 'the entry has one link, to its FunBGCs page');
    for (const anchor of anchors) {
      assert.match(anchor, /rel="noreferrer"/);
      assert.match(anchor, /target="_blank"/);
      assert.match(anchor, /focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400/);
      assert.match(anchor, /aria-label=/);
      assert.match(anchor, /text-cyan-700 dark:text-cyan-300/);
    }
    assert.match(card, /<section\s+aria-labelledby=\{headingId\}/);
    assert.match(card, /<dl /);
    assert.doesNotMatch(card, /(?<!dark:)text-slate-[45]00/, 'no bare low-contrast text on the light theme');
    assert.doesNotMatch(card, /text-\[\d+px\]/);
    // Every light background/border class has its dark counterpart on the same element string.
    for (const tag of card.match(/className="[^"]*"/g) ?? []) {
      if (/\b(?:bg-white|bg-slate-\d+|border-slate-\d+)\b/.test(tag)) {
        assert.match(tag, /dark:/, `no dark counterpart in ${tag}`);
      }
    }
  });

  it('shows the entry beside "Novel candidate" in the tables and the network panel', () => {
    for (const consumer of ['components/dashboard/TopHitsTable.tsx', 'components/explorer/BgcDataGrid.tsx']) {
      const code = read(consumer);
      assert.match(code, /funbgcsEntryOf\(bgc\)/, `${consumer} reads the entry through funbgcsEntryOf`);
      assert.match(code, /\{funbgcs && <FunbgcsEntryChip view=\{funbgcs\} \/>\}/, `${consumer} shows the entry`);
    }
    const network = read('components/network/GcfNetworkGraph.tsx');
    assert.match(network, /funbgcs: funbgcsEntryOf\(b\)/);
    assert.match(network, /FunBGCs entry:/);
    assert.match(network, />MIBiG hit:</, 'the network row is labelled a MIBiG hit');
    assert.match(read('context/BgcDataContext.tsx'), /mibigHitScore\(knownClusterHit\(b\)\)/, 'the score filter reads MIBiG hits only');
    assert.match(read('pages/VisualizerPage.tsx'), /highlight: knownClusterHit\(currentBgc\) !== null/);
  });

  it('states the novelty rule without the FunBGCs entry, once', () => {
    const novelty = read('utils/novelty.ts');
    assert.match(novelty, /export const NOVELTY_RULE =\s*'No MIBiG reference-cluster hit \(mibig_top_hit is empty\); a FunBGCs entry does not count/);
    assert.match(read('components/dashboard/KpiBanner.tsx'), /with no MIBiG hit/);
  });
});

describe('The MIBiG synteny tab draws only the pairs and positions the report records (T159, T164)', () => {
  const synteny = fs.readFileSync(path.join(webSrcDir, 'components/inspector/SyntenyTab.tsx'), 'utf-8');
  const helper = fs.readFileSync(path.join(webSrcDir, 'utils/syntenyPairs.ts'), 'utf-8');
  const stripComments = (code) =>
    code.replace(/\{\/\*[\s\S]*?\*\/\}/g, '').replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '');
  const body = stripComments(synteny) + '\n' + stripComments(helper);

  it('has no index-parity offset, no positional gene fallback and no reference position derived from a query gene', () => {
    assert.doesNotMatch(body, /%\s*2\b/, 'an offset that depends on the parity of an index is an invented coordinate');
    assert.doesNotMatch(body, /\bgenes\[[^\]]*\]/, 'a pair is never paired with the idx-th gene of the BGC');
    assert.doesNotMatch(body, /\|\|\s*bgc\.genes/, 'no `|| bgc.genes...` fallback for a pair whose query gene is missing');
    assert.doesNotMatch(body, /\bscaleX\b|\brx[12]\b|\bqx[12]\b/, 'the names of the retired invented reference x and query x');
    assert.doesNotMatch(synteny + helper, /simulated|invented|placeholder/i);
    // the ladder (a report with no complete reference position): one reference column, the same x on every row,
    // not a function of the pair or of its query gene
    const refX = synteny.match(/const refX = ([^;]+);/);
    assert.ok(refX, 'the reference column has one x');
    assert.doesNotMatch(refX[1], /pair|gene|\bg\b|start|end|order|\bi\b/);
    assert.strictEqual((synteny.match(/x=\{refX\}/g) ?? []).length, 1, 'the ladder box takes its x from the column');
  });

  // T164 replaces the T159 rule "no reference x is derived from the data" by "the only reference x derived from the data
  // is a function of the recorded target_start / target_end".
  it('takes the x of a reference gene only from its recorded target_start / target_end (T164)', () => {
    const fnBody = (code, name) => {
      const start = code.indexOf(`export const ${name} = `);
      assert.ok(start >= 0, `${name} is exported by utils/syntenyPairs`);
      const next = code.indexOf('\nexport ', start + 1);
      return stripComments(next >= 0 ? code.slice(start, next) : code.slice(start));
    };
    // the one place a position is read from a pair: the three recorded fields, nothing derived or defaulted
    const position = fnBody(helper, 'referencePosition');
    assert.match(position, /const \{ target_start: start, target_end: end, target_strand: strand \} = pair;/);
    assert.doesNotMatch(position, /\bgene\b|source_locus|target_locus|identity|order|index/, 'a position is read from the three fields of the pair alone');
    assert.doesNotMatch(position, /\?\?|\b(?:start|end|strand)\s*\|\|\s*[-\d]/, 'no default for a missing position, start or strand');
    // the one place an x is computed: a function of that position and of the scale, of nothing else
    const x = fnBody(helper, 'referenceX');
    assert.match(x, /position\.start - scale\.lo/);
    assert.match(x, /position\.end - scale\.lo \+ 1/);
    assert.doesNotMatch(x, /\bpair\b|\bgene\b|\border\b|\bindex\b|\bidx\b|\bi\b|identity|locus|%\s*2\b|Math\.random/);
    // the scale is the span of the drawn genes' recorded positions
    const view = fnBody(helper, 'referenceView');
    assert.match(view, /referencePosition\(pair\)/);
    assert.match(view, /lo = Math\.min\(lo, position\.start\)/);
    assert.match(view, /hi = Math\.max\(hi, position\.end\)/);
    assert.doesNotMatch(view, /\bgene\b|\.start\b(?!\))[\s\S]*\bgene\b/);
    // the component draws a reference arrow from that and from nothing else
    const code = stripComments(synteny);
    assert.strictEqual((code.match(/referenceX\(/g) ?? []).length, 1, 'one call computes a reference x');
    assert.match(code, /const position = view\.mode === 'scale' \? referencePosition\(pair\) : null;/);
    assert.match(code, /referenceX\(position, view\.scale, LANE_W\)/);
    assert.match(code, /view = useMemo\(\(\) => referenceView\(hit\?\.synteny_genes, ladder\.placed\), \[hit, ladder\]\);/);
    const arrows = [...code.matchAll(/arrowPoints\(([^;]*?)\)\}/g)].map((m) => m[1]);
    assert.strictEqual(arrows.length, 1, 'one reference arrow');
    assert.match(arrows[0], /^laneX \+ lane\.x1, laneX \+ Math\.max\(lane\.x2, lane\.x1 \+ MIN_GENE_W\), top, top \+ BOX_H, position\.strand, ARROW_W$/);
    // the lane's width and the narrowest drawn gene are constants
    assert.match(code, /const LANE_W = \d+;/);
    assert.match(code, /const MIN_GENE_W = \d+;/);
    // the strand of a reference arrow is the recorded one: not the query gene's, not a default
    assert.doesNotMatch(code, /position\.strand\s*(\?\?|\|\|)/);
    assert.doesNotMatch(code, /lane\.x[12]\s*[+-]\s*(?!MIN_GENE_W)\d/, 'no constant offset on a reference x');
  });

  it('draws to scale only when the report records every position, and says so in words (T164)', () => {
    const code = stripComments(synteny);
    // scale or ladder is the helper's decision: all pairs positioned, else the whole hit keeps the ladder
    assert.match(code, /const toScale = view\.mode === 'scale';/);
    assert.match(helper, /positioned !== all\.length/);
    assert.match(synteny, /The reference genes are drawn at the positions recorded for them, in bases of the reference cluster itself/);
    assert.match(synteny, /on a scale of their own: only the reference genes that matched a query gene are drawn, not the rest of the reference cluster/);
    assert.match(synteny, /not coordinates of the MIBiG record/);
    assert.match(synteny, /a different scale, so distances cannot be compared between the two sides/);
    assert.match(synteny, /reference positions are recorded for only \$\{view\.positioned\} of the \$\{view\.recorded\} pairs, so no reference gene is placed/);
    assert.match(synteny, /reference genes at recorded positions, own scale, matched genes only; query scale differs/, 'the export subtitle');
    // the export sheet is as wide as the figure: a subtitle longer than the old ladder's (126 characters with its prefix) is cut off
    const subtitle = synteny.match(/subtitle=\{[\s\S]*?toScale\s*\?\s*`([^`]*)`\s*:\s*`([^`]*)`/);
    assert.ok(subtitle, 'both export subtitles are template literals');
    for (const text of subtitle.slice(1)) assert.ok(`KnownClusterBlast similarity: 100% • ${text.replace(/^\$\{[^}]*\}: \$\{[^}]*\}% • /, '')}`.length <= 130, `the export subtitle fits the sheet: ${text}`);
    assert.match(synteny, /The reference genes are drawn at their recorded positions on a scale of their own/, 'the figure label');
    // the ruler is decoration for the figure's own label: hidden from the accessibility tree, text at the floor size
    const ruler = findOpeningTags(synteny, 'g').find((t) => t.attributes.includes('aria-hidden="true"'));
    assert.ok(ruler, 'the ruler group is aria-hidden');
  });

  it('ties a pair to its query gene through utils/syntenyPairs, by locus tag only', () => {
    const imported = synteny.match(/import \{([^}]*)\} from '\.\.\/\.\.\/utils\/syntenyPairs';/);
    assert.ok(imported, 'the tab imports its pair helpers from utils/syntenyPairs');
    for (const name of ['identityLabel', 'syntenyLadder', 'referencePosition', 'referenceView', 'referenceX']) {
      assert.ok(imported[1].split(',').map((n) => n.trim()).includes(name), `${name} is imported from utils/syntenyPairs`);
    }
    assert.match(synteny, /syntenyLadder\(bgc\.genes, hit\?\.synteny_genes\)/);
    assert.match(helper, /byLocusTag\.get\(pair\.source_locus\)/);
    assert.match(helper, /else ladder\.unplaced\.push\(\{ order, pair \}\)/);
    assert.doesNotMatch(helper, /\.find\(|\.at\(|\bgenes\[/, 'the helper never looks a gene up by position or by anything but its locus tag');
  });

  it('says in words what is drawn, what is not recorded and which pairs have no query gene here', () => {
    assert.match(synteny, /reference positions are not recorded/);
    assert.match(synteny, /not to scale/);
    assert.match(synteny, /listed in scoring order \(the numbers\)/);
    assert.match(synteny, /Query Gene Not in This BGC/);
    assert.match(synteny, /not drawn against any other gene/);
    assert.match(synteny, /No pair can be drawn: the query gene of/);
    assert.match(synteny, /No Gene Pairs Recorded/);
    assert.match(synteny, /reference positions not recorded: pairs in KnownClusterBlast scoring order, not to scale/, 'the export subtitle');
  });

  it('keeps the figure at its own size in a labelled, keyboard-reachable scroll region, with its text at 12.33px', () => {
    const region = findOpeningTags(synteny, 'div').find((t) => t.attributes.includes('role="region"'));
    assert.ok(region, 'the figure sits in a labelled region');
    assert.match(region.attributes, /aria-label="[^"]*scrolls sideways on a narrow screen\)"/);
    assert.match(region.attributes, /tabIndex=\{0\}/);
    assert.match(region.attributes, /overflow-x-auto/);
    assert.match(region.attributes, /focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none/);
    const svg = findOpeningTags(synteny, 'svg')[0];
    assert.match(svg.attributes, /width=\{figW\}/, 'never `width="100%"`: a scaled-down figure would draw its text under 12.33px');
    assert.doesNotMatch(svg.attributes, /width="100%"/);
    assert.match(svg.attributes, /role="img"/);
    assert.match(svg.attributes, /aria-label=\{figureLabel\}/);
    assert.match(synteny, /const FONT_SIZE = 12\.33;/);
    for (const text of findOpeningTags(synteny, 'text')) {
      assert.match(text.attributes, /fontSize=\{FONT_SIZE\}/, `an SVG <text> without the 12.33px size: ${text.fullTag.slice(0, 60)}`);
    }
  });

  it('has no zoom control left: nothing in the ladder is on a scale to zoom', () => {
    assert.doesNotMatch(synteny, /zoom/i);
  });
});

describe('a SMILES with a wildcard atom is a partial structure: flagged, kept, never scored (T113)', () => {
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
  const reason = 'incomplete structure: the SMILES has 1 wildcard atom(s) (`*`), so it is a fragment and not a whole compound';
  const partialFlag = {
    status: 'partial',
    wildcard_atoms: 1,
    reason,
    unassigned_modules: [1],
    toolkit: 'pikachu-chem@1.1.6',
    method: 'funsuite-heuristic:wildcard-atom',
  };
  const wholeFlag = { ...partialFlag, status: 'complete', wildcard_atoms: 0, reason: null, unassigned_modules: [] };

  it('reads the flag and the reasons only from what the report recorded, never from the SMILES', () => {
    assert.strictEqual(partialStructure(null), null);
    assert.strictEqual(partialStructure({}), null);
    assert.strictEqual(partialStructure({ structure_completeness: wholeFlag }), null);
    assert.strictEqual(partialStructure({ structure_completeness: partialFlag }), partialFlag);
    assert.ok(isPartialStructure({ structure_completeness: partialFlag }));
    // A wildcard SMILES without the flag (a report older than T113) is NOT guessed partial here: the
    // browser has no chemistry toolkit, and the values of an older report are shown as written.
    assert.strictEqual(isPartialStructure({ predicted_structure_smiles: 'OC(=O)C[*]' }), false);
    assert.strictEqual(withheldReason({ predicted_structure_smiles: 'OC(=O)C[*]', metadata: {} }, 'bgc_map'), null);
    // Each consumer's own recorded reason, trimmed; nothing for a consumer that recorded none.
    const record = { metadata: { withheld: { bgc_map: ` ${reason} `, classyfire: '', deeppk: 7 } } };
    assert.strictEqual(withheldReason(record, 'bgc_map'), reason);
    assert.strictEqual(withheldReason(record, 'classyfire'), null);
    assert.strictEqual(withheldReason(record, 'deeppk'), null);
    assert.strictEqual(withheldReason(record, 'npclassifier'), null);
    assert.strictEqual(withheldReason({ metadata: { withheld: 'x' } }, 'bgc_map'), null);
    assert.strictEqual(withheldReason(undefined, 'bgc_map'), null);
  });

  it('counts the BGCs with a partial structure from any of their three records, never as zero values', () => {
    const bgcs = [
      { consolidated_id: 'A', structure_prediction: { structure_completeness: partialFlag } },
      { consolidated_id: 'B', chemical_classification: { structure_completeness: partialFlag } },
      { consolidated_id: 'C', bioactivity_properties: { structure_completeness: partialFlag } },
      { consolidated_id: 'D', structure_prediction: { structure_completeness: wholeFlag } },
      { consolidated_id: 'E' },
    ];
    assert.strictEqual(countPartialStructures(bgcs), 3);
    assert.strictEqual(bgcPartialStructure(bgcs[3]), null);
    assert.strictEqual(bgcPartialStructure(bgcs[4]), null);
    assert.strictEqual(countPartialStructures([]), 0);
  });

  it('keeps the flag typed as the Python model declares it, and renders no synthetic value for it', () => {
    const types = read('types/bgc.ts');
    assert.match(types, /export interface StructureCompleteness \{/);
    assert.match(types, /status: 'complete' \| 'partial';/);
    for (const entity of ['TierAStructurePrediction', 'ChemicalClassification', 'BioactivityProperties']) {
      const body = types.slice(types.indexOf(`export interface ${entity} {`));
      assert.match(body.slice(0, body.indexOf('\n}')), /structure_completeness\?: StructureCompleteness \| null;/, entity);
    }
    const util = read('utils/structureCompleteness.ts');
    assert.doesNotMatch(util, /includes\('\*'\)|indexOf\('\*'\)|\/\\\*\//, 'the flag is never derived from the SMILES string');
  });

  it('draws the fragment with a dual-theme notice, and says "Not scored" instead of a BGC-MAP number', () => {
    const notice = read('components/common/PartialStructure.tsx');
    // A note, not an alert: nothing failed. Amber pair for both themes; the flag's own provenance is shown.
    assert.match(notice, /role="note"/);
    assert.match(notice, /border-amber-300 dark:border-amber-800 bg-amber-50 dark:bg-amber-950\/30/);
    assert.match(notice, /text-amber-900 dark:text-amber-200/);
    assert.match(notice, /Flag set by FunSuite, not by RAIChU/);
    assert.match(notice, /completeness\.method/);
    // The withheld value keeps its reason for screen readers and the tooltip.
    assert.match(notice, /title=\{`\$\{label\}: \$\{reason\}`\}/);
    assert.match(notice, /<span className="sr-only">: \{reason\}<\/span>/);
    assert.doesNotMatch(notice, /<button/);

    const viewer = read('components/structure/ChemicalStructureViewer.tsx');
    assert.match(viewer, /<PartialStructureNotice completeness=\{partial\} consequence=\{PARTIAL_STRUCTURE_CONSEQUENCE\.chemicalStructure\} \/>/);
    assert.match(viewer, /<WithheldValue reason=\{mapWithheld\} label="Not scored" \/>/);
    const scorecard = read('components/structure/BgcMapScorecard.tsx');
    assert.match(scorecard, /BGC-MAP was not run on this structure: \{withheldReason\}/);
    assert.match(scorecard, /'Not Scored'/);
    assert.match(read('pages/VisualizerPage.tsx'), /withheldReason=\{withheldReason\([^)]*'bgc_map'\)\}/, 'the BGC page must hand the scorecard the reason');
  });

  it('names why ClassyFire and NPClassifier were not asked, instead of the generic empty text', () => {
    const tree = read('components/classification/ChemotaxonomyTree.tsx');
    assert.match(tree, /withheldReason\(classification, 'classyfire'\)/);
    assert.match(tree, /withheldReason\(classification, 'npclassifier'\)/);
    assert.match(tree, /ClassyFire was not asked: /);
    assert.match(tree, /NPClassifier was not asked: /);
    assert.match(tree, /PARTIAL_STRUCTURE_CONSEQUENCE\.chemicalClassification/);
    // The generic empty states are still there for every other cause.
    assert.match(tree, /No ClassyFire classification: the BGC has no predicted SMILES/);
    assert.match(tree, /No NPClassifier ontology: the BGC has no predicted SMILES/);
  });

  it('replaces the Bioactivity & Properties values of a fragment with their reason, never a zero or an "N/A"', () => {
    const metrics = read('components/bioactivity/PhysicochemicalMetrics.tsx');
    assert.match(metrics, /partialStructure\(bioactivity\)/);
    assert.match(metrics, /<PartialStructureNotice completeness=\{partial\} consequence=\{PARTIAL_STRUCTURE_CONSEQUENCE\.bioactivityProperties\} \/>/);
    assert.match(metrics, /withheldReason\(bioactivity, 'molecular_weight'\)/);
    const lipinski = read('components/bioactivity/LipinskiAuditCard.tsx');
    assert.match(lipinski, /withheldReason\(bioactivity, 'admet_ai'\)/);
    const deeppk = read('components/bioactivity/DeepPkProfileCard.tsx');
    assert.match(deeppk, /state\.kind === 'withheld'/);
    assert.match(deeppk, /Not sent to Deep-PK: /);
    assert.match(deeppk, /Nothing about this structure left the machine/);
    // T230: a route that predicts no structure withholds Deep-PK too, so the summary cannot call every withheld record partial.
    assert.match(deeppk, /not sent \(a partial structure with a wildcard atom, or a route that predicts no structure\)/);
    assert.doesNotMatch(deeppk, /partial structure\(s\) \(a wildcard atom\) not sent/);
    const discovery = read('pages/DiscoveryPage.tsx');
    for (const consumer of ['molecular_weight', 'admet_ai']) {
      assert.match(discovery, new RegExp(`withheldReason\\(bp, '${consumer}'\\)`), `the Bioactivity & Properties table must read ${consumer}`);
    }
    assert.match(discovery, /<WithheldValue reason=\{mwWithheld\} \/>/);
    assert.match(discovery, /<WithheldValue reason=\{admetWithheld\} \/>/);
    assert.match(discovery, /Their cells read "Withheld", never 0\./);
    const grid = read('components/explorer/BgcDataGrid.tsx');
    assert.match(grid, /withheldReason\(bgc\.structure_prediction, 'bgc_map'\)/);
    assert.match(grid, /withheldReason\(bgc\.bioactivity_properties, 'admet_ai'\)/);
    assert.match(grid, /Partial model/);
  });

  it('counts a fragment in no aggregate as a zero: the summaries and the scatter say how many are left out', () => {
    const discovery = read('pages/DiscoveryPage.tsx');
    for (const step of ['chemicalStructure', 'chemicalClassification']) {
      assert.match(discovery, new RegExp(`PARTIAL_STRUCTURE_CONSEQUENCE\\.${step}`));
    }
    assert.match(discovery, /countPartialStructures\(bgcs\)/);
    const summary = read('components/common/PartialStructure.tsx');
    assert.match(summary, /if \(partial === 0\) return null;/);
    const scatter = read('components/discovery/ChemicalSpaceScatter.tsx');
    assert.match(scatter, /not plotted: a fragment with a wildcard atom has no/);
    assert.match(scatter, /withheld, not zero/);
    const funnel = read('components/discovery/TractabilityFunnel.tsx');
    assert.match(funnel, /partial \(wildcard atom\): kept, not scored/);
    const gallery = read('components/discovery/MoleculeGallery.tsx');
    assert.match(gallery, /Partial structure \(not classified\)/);
    assert.match(gallery, /<WithheldValue reason=\{mapWithheld\} label="Not scored" \/>/);
  });

  it('documents the flag where the tool cards and the help text say what is sent to a service', () => {
    const about = read('pages/AboutPipelinePage.tsx');
    assert.match(about, /A partial structure \(a SMILES with a wildcard atom for an unassigned module\) is never classified: the fields stay null/);
    assert.match(about, /A partial structure \(a wildcard atom\) is never sent, even when Deep-PK is requested/);
    assert.match(read('pages/HelpPage.tsx'), /is shown as a partial fragment and is not scored, classified or sent to any service/);
  });
});


describe('The Chemical Structure step says what it could not read, parse or draw for a BGC instead of hiding it (T115)', () => {
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');

  it('lists the recorded warnings, then the raichu_details reasons no warning already says', () => {
    assert.deepStrictEqual(chemicalStructureProblems(null), []);
    assert.deepStrictEqual(chemicalStructureProblems({ metadata: {}, raichu_details: {} }), []);
    // New report: each warning once, labelled; the details that repeat a warning are not listed twice.
    const recorded = {
      metadata: {
        chemical_structure_warnings: [
          { stage: 'antismash-json', bgc_id: 'B', file: 'x.json', message: 'antiSMASH JSON x.json could not be read (JSONDecodeError: cut)' },
          { stage: 'raichu-svg', bgc_id: 'B', message: 'product SVG: ValueError: no coordinates; the SMILES is kept' },
          { stage: 'not-a-known-stage', message: 'kept as written' },
          { stage: 'raichu-svg', message: '   ' },
          null,
        ],
      },
      raichu_details: { svg_error: 'product SVG: ValueError: no coordinates', error: 'no collinear module could be assembled' },
    };
    const problems = chemicalStructureProblems(recorded);
    assert.deepStrictEqual(
      problems.map((p) => [p.stage, p.label, p.file]),
      [
        ['antismash-json', 'antiSMASH JSON', 'x.json'],
        ['raichu-svg', 'RAIChU diagram', null],
        ['not-a-known-stage', 'not-a-known-stage', null],
        ['raichu-structure', 'RAIChU structure', null],
      ]
    );
    assert.strictEqual(problems[3].message, 'no collinear module could be assembled');
    // Older report: only the details exist, and they are still shown as written.
    const older = chemicalStructureProblems({ raichu_details: { region_parse_error: 'ValueError: cut', error: 'RuntimeError: boom' } });
    assert.deepStrictEqual(older.map((p) => [p.stage, p.message]), [
      ['raichu-region', 'ValueError: cut'],
      ['raichu-structure', 'RuntimeError: boom'],
    ]);
    // Nothing is invented for a clean BGC, and every label is a word, not the raw stage.
    assert.deepStrictEqual(chemicalStructureProblems({ raichu_details: { source_mode: 'antismash_region', error: null, svg_error: '' } }), []);
    for (const [stage, label] of Object.entries(CHEMICAL_STRUCTURE_STAGE_LABELS)) assert.notStrictEqual(label, stage);
  });

  it('draws a dual-theme note above the structure and says the RiPP search did not run when it did not', () => {
    const notice = read('components/common/ChemicalStructureProblems.tsx');
    assert.match(notice, /if \(problems.length === 0\) return null;/);
    assert.match(notice, /role="note"/);
    assert.match(notice, /border-amber-300 dark:border-amber-800 bg-amber-50 dark:bg-amber-950\/30/);
    assert.match(notice, /text-amber-900 dark:text-amber-200/);
    assert.doesNotMatch(notice, /<button/);
    const viewer = read('components/structure/ChemicalStructureViewer.tsx');
    assert.match(viewer, /const problems = chemicalStructureProblems\(prediction\);/);
    assert.match(viewer, /<ChemicalStructureProblemsNotice problems=\{problems\} \/>/);
    const ripp = read('components/structure/RippPrecursorViewer.tsx');
    assert.match(ripp, /details\.source_mode === 'none' && details\.error/);
    assert.match(ripp, /The precursor search did not run: /);
    // The generic empty text stays for the real "no motif" outcome.
    assert.match(ripp, /No motif supported a leader\/core boundary for this cluster\./);
  });
});

describe('A job that finished with problems, or failed, says so; an unreadable sample is listed as such (T116)', () => {
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
  const repoRoot = path.resolve(webDir, '..');
  const serverDir = path.join(repoRoot, 'src', 'funsuite_bgc_np', 'server');
  const progress = read('pages/ProgressPage.tsx');
  const api = read('services/api.ts');
  const context = read('context/BgcDataContext.tsx');
  const jobManager = fs.readFileSync(path.join(serverDir, 'job_manager.py'), 'utf-8');
  const app = fs.readFileSync(path.join(serverDir, 'app.py'), 'utf-8');

  it('types the job state exactly as Job.to_dict sends it, warnings included', () => {
    const body = jobManager.slice(jobManager.indexOf('def to_dict'), jobManager.indexOf('class JobManager'));
    const sent = [...body.matchAll(/^ {12}"([a-z_]+)":/gm)].map((m) => m[1]);
    assert.ok(sent.includes('warnings') && sent.includes('error_message'), 'Job.to_dict must send warnings and error_message');
    const iface = api.slice(api.indexOf('export interface JobState'), api.indexOf('export interface PipelineStatusResult'));
    const typed = [...iface.matchAll(/^ {2}([a-z_]+): /gm)].map((m) => m[1]);
    // `duration` is sent under that name; every other key is typed under its own.
    assert.deepStrictEqual([...typed].sort(), [...sent].sort(), 'JobState must declare the keys Job.to_dict sends');
    assert.match(iface, /warnings: string\[\];/);
  });

  it('never shows a job with warnings as a clean success', () => {
    assert.match(progress, /const jobWarnings = activeJob\?\.warnings \?\? \[\];/);
    assert.match(progress, /const hasWarnings = jobWarnings\.length > 0;/);
    // The clean wording exists only on the branch where there is no warning.
    for (const clean of ['All Steps of This Job Completed Successfully!', 'Execution Finished Successfully!']) {
      const at = progress.indexOf(clean);
      assert.ok(at > 0, `the clean wording "${clean}" must remain for a clean run`);
      assert.match(progress.slice(Math.max(0, at - 260), at), /hasWarnings[\s\S]*\?[\s\S]*:\s*'$/, `"${clean}" must sit on the no-warning branch of a hasWarnings conditional`);
    }
    assert.match(progress, /All Steps of This Job Ran, With \$\{warningCount\}/);
    assert.match(progress, /Execution Finished With \$\{warningCount\}/);
    assert.match(progress, /<JobWarningList warnings=\{jobWarnings\} \/>/);
    // The warnings are listed where they are read, in both themes.
    const list = progress.slice(progress.indexOf('const JobWarningList'), progress.indexOf('export const ProgressPage'));
    assert.match(list, /text-amber-900 dark:text-amber-200/);
    assert.match(list, /\[overflow-wrap:anywhere\]/, 'a warning names a file path: it must wrap at 390px instead of widening the page');
    assert.match(list, /<li key=\{warning\}>/);
    // The status pill keeps the job's status and adds the count beside it.
    assert.match(progress, /jobStatus === 'completed' && hasWarnings/);
  });

  it('shows why a job failed above the fold, as an alert', () => {
    const at = progress.indexOf("jobStatus === 'failed' && activeJob?.error_message");
    assert.ok(at > 0, 'ProgressPage must show the failure reason');
    const banner = progress.slice(at, at + 1400);
    assert.match(banner, /role="alert"/);
    assert.match(banner, /bg-rose-50 dark:bg-rose-950\/40 border-2 border-rose-400 dark:border-rose-500\/50/);
    assert.match(banner, /text-rose-900 dark:text-rose-200/);
    assert.match(banner, /\{activeJob\.error_message\}/);
    assert.match(banner, /whitespace-pre-wrap break-words \[overflow-wrap:anywhere\] max-h-48 overflow-y-auto/, 'a long reason (a path has no space to break at) wraps and scrolls, at 390px too');
  });

  it('colours WARNING lines of the log amber before the error rule can take them', () => {
    const consoleAt = progress.indexOf('LIVE STREAMING TERMINAL CONSOLE');
    const log = progress.slice(consoleAt);
    const warn = log.indexOf("line.includes('WARNING')");
    const err = log.indexOf("line.includes('ERROR')");
    assert.ok(warn > 0 && err > warn, 'the WARNING rule must come first: a warning may quote an "error"');
    assert.match(log, /text-amber-300/);
  });

  it('lists an unreadable sample as unreadable, with the reason, in every list of samples', () => {
    assert.match(app, /"unreadable": error is not None,/);
    assert.match(app, /"error": error,/);
    assert.match(api, /unreadable\?: boolean;/);
    assert.match(context, /export interface AvailableSample \{/);
    assert.match(context, /unreadable\?: boolean;/);
    assert.match(context, /\.\.\.\(s\.unreadable \? \{ unreadable: true, error: s\.error \|\| /);
    const lists = [
      'pages/HomePage.tsx',
      'pages/DashboardPage.tsx',
      'pages/DiscoveryPage.tsx',
      'pages/ExplorerPage.tsx',
      'components/network/GcfNetworkGraph.tsx',
    ];
    for (const rel of lists) {
      const src = read(rel);
      assert.ok(src.includes('availableSamples.map('), `${rel} lists the samples`);
      assert.match(src, /s\.unreadable/, `${rel} must mark an unreadable sample`);
      assert.match(src, /text-rose-800 dark:text-rose-300/, `${rel} must pair the unreadable colours for both themes`);
    }
    // Home keeps the sample openable (the error screen then shows the server's full reason) and says what it does.
    const home = read('pages/HomePage.tsx');
    assert.match(home, /cannot be read: \$\{s\.error\}\. Open it to see the reason\./);
    assert.match(home, /s\.unreadable \? 'Details →' : 'Load →'/);
  });

  it('shows the words of the server when a sample cannot be loaded, not only an HTTP status', () => {
    assert.match(api, /export async function responseErrorMessage\(res: Response\): Promise<string \| null>/);
    assert.match(context, /const reason = await responseErrorMessage\(res\);/);
    // The words of the server name a file path: the error screen wraps them at 390px instead of widening the page.
    assert.match(read('App.tsx'), /<p className="text-xs text-slate-600 dark:text-slate-400 break-words \[overflow-wrap:anywhere\]">\{error\}<\/p>/);
    assert.match(context, /throw new Error\(reason \?\? `The server returned HTTP \$\{res\.status\} while loading sample/);
    // The server answers 500 with {error, status} for a dataset it cannot read or merge, never a 404; 409 with the one
    // message of a tree written before the five-step renumbering (T252), which the page shows in the same words.
    assert.match(app, /except SampleResultsError as err:\s+self\.send_error_json\(str\(err\), status=err\.status\)/);
    assert.match(app, /def __init__\(self, message: str, status: int = HTTPStatus\.INTERNAL_SERVER_ERROR\) -> None:/);
    assert.match(app, /except PreFiveStepTreeDataset as err:[\s\S]{0,300}status=HTTPStatus\.CONFLICT/);
  });
});

describe('The progress page shows the server\'s cards, artifacts and times; the open sample is keyed by its directory (T122)', () => {
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
  const repoRoot = path.resolve(webDir, '..');
  const serverDir = path.join(repoRoot, 'src', 'funsuite_bgc_np', 'server');
  const progress = read('pages/ProgressPage.tsx');
  const api = read('services/api.ts');
  const context = read('context/BgcDataContext.tsx');
  const jobManager = fs.readFileSync(path.join(serverDir, 'job_manager.py'), 'utf-8');
  const app = fs.readFileSync(path.join(serverDir, 'app.py'), 'utf-8');
  const runnerSource = fs.readFileSync(path.join(serverDir, 'pipeline_runner.py'), 'utf-8');
  // The code without its comments: a comment may quote what the code must no longer do.
  const withoutComments = (code) => code.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '');

  it('stores the results directory the server answered for as the key of the open sample, never the report\'s sample_id', () => {
    const body = withoutComments(
      context.slice(context.indexOf('const loadSampleById'), context.indexOf('// Restore active sample on mount'))
    );
    assert.ok(body.length > 400, 'loadSampleById must be found');
    assert.doesNotMatch(body, /sample_id/, 'loadSampleById must not read the report\'s sample_id: it is a display field');
    assert.match(body, /setActiveSampleName\(targetId\);/);
    assert.match(body, /sessionStorage\.setItem\('funsuite_active_sample', targetId\);/);
    assert.match(body, /sessionStorage\.setItem\('funsuite_active_sample_name', targetId\);/);
    assert.match(body, /withServedSample\(prev, targetId, loadedData\)/);
    // A reload asks the server for the stored key again, silently (a 404 then really means the directory is gone).
    assert.match(context, /loadSampleById\(savedSample, \{ silent: true \}\)/);
    // The other places that store a key store a directory name too: the job's sample name is the results directory.
    assert.match(read('pages/HomePage.tsx'), /sessionStorage\.setItem\('funsuite_active_sample', res\.sample_name\);/);
    assert.match(progress, /sessionStorage\.setItem\('funsuite_active_sample', job\.sample_name\);/);
  });

  it('keys the sample list by the directory name and lists a renamed directory under it', () => {
    const report = {
      sample_id: 'GCF_000002655.1', // what the pipeline wrote inside a copy kept in results/renamed_copy/
      species: 'Aspergillus fumigatus',
      strain: 'Af293',
      bgcs: [],
    };
    const listed = withServedSample([], 'renamed_copy', report);
    assert.deepStrictEqual(listed, [
      { id: 'renamed_copy', name: 'renamed_copy', organism: 'Aspergillus fumigatus', strain: 'Af293', isReal: true },
    ]);
    // Opening it again keeps one entry, clears a stale unreadable mark, and never adds the sample_id as a key.
    const stale = [{ id: 'renamed_copy', name: 'renamed_copy', organism: '', strain: '', isReal: true, unreadable: true, error: 'x' }];
    const reopened = withServedSample(stale, 'renamed_copy', report);
    assert.deepStrictEqual(reopened.map((s) => s.id), ['renamed_copy']);
    assert.strictEqual(reopened[0].unreadable, undefined);
    assert.ok(!listed.some((s) => s.id === report.sample_id));
    // A sample the list did not have goes first, the rest keep their order.
    const other = { id: 'other', name: 'other', organism: '', strain: '', isReal: true };
    assert.deepStrictEqual(withServedSample([other], 'renamed_copy', report).map((s) => s.id), ['renamed_copy', 'other']);
    // The organism falls back to the metadata, then to nothing.
    assert.strictEqual(sampleDisplayFields({ sample_id: 'x', bgcs: [], metadata: { organism: 'A. niger' } }).organism, 'A. niger');
    assert.deepStrictEqual(sampleDisplayFields({ sample_id: 'x', bgcs: [] }), { organism: '', strain: '' });
  });

  it('keeps no list of tools or output files in the page: the cards are the server\'s', () => {
    assert.doesNotMatch(progress, /DEFAULT_TOOLS/);
    assert.doesNotMatch(progress, /outputArtifact:\s*'/, 'no output file name is written in the page');
    assert.doesNotMatch(progress, /\bid: '(antismash|fbgm|funbgcex|bigscape|corefinder|tractability|ripp|raichu|bgcmap|bgcmac|pikachu|admet_ai)'/);
    assert.match(progress, /getPipelineCatalogue\(\)/);
    assert.match(progress, /\(catalogue\?\.tools \?\? \[\]\)\.map\(\(tool\) => \(\{ \.\.\.tool, status: 'pending' as const \}\)\)/);
    assert.match(api, /\$\{BASE_URL\}\/api\/pipeline\/tools/);
    assert.match(app, /if path == "\/api\/pipeline\/tools":[\s\S]{0,400}pipeline_catalogue\(\)/);
    // The cards the old list lacked, and the server's name for the RiPP card, are in the server's list.
    for (const id of ['npclassifier', 'classyfire', 'chamois', 'deeppk']) {
      assert.ok(jobManager.split('\n').some((l) => l.includes(`"id": "${id}"`)), `job_manager.py must list ${id}`);
    }
    assert.ok(jobManager.includes('"name": "Fungal RiPP Hunter (FunSuite heuristic)"'));
    assert.doesNotMatch(progress, /Fungal RiPP Precursor Hunter/);
  });

  it('names no output file that no code writes', () => {
    // The names the idle list used to show for files nothing in src/ or workflow/ writes (T122 card, checked by grep).
    const invented = [
      'fbgm_predictions.json',
      'funbgcex_clusters.json',
      'Network_Annotations_Full.tsv',
      'corefinder_tokens.tsv',
      'tractability_audit.json',
      'ripp_precursors.json',
      'bgc_map_rankings.tsv',
    ];
    const sources = [
      ...getAllFiles(webSrcDir, ['.tsx', '.ts']).filter((file) => !path.relative(webSrcDir, file).startsWith('tests')),
      path.join(serverDir, 'job_manager.py'),
      path.join(serverDir, 'pipeline_runner.py'),
    ];
    const hits = [];
    for (const file of sources) {
      const code = fs.readFileSync(file, 'utf-8');
      for (const name of invented) if (code.includes(name)) hits.push(`${path.relative(repoRoot, file)}: ${name}`);
    }
    assert.deepStrictEqual(hits, []);
    // The artifact a finished card shows is what the runner handed it: a report, a tool directory or a file it found.
    assert.match(runnerSource, /str\(report_json\),\n\s+\)\n/);
    assert.match(runnerSource, /str\(svg_dir\) if svgs and svg_dir\.is_dir\(\) else str\(report_json\)/);
  });

  it('words a card by its state: "Running", "Waiting for an earlier stage", "Not run yet", never "Awaiting stage execution trigger."', () => {
    for (const rel of getAllFiles(webSrcDir, ['.tsx', '.ts']).filter((f) => !path.relative(webSrcDir, f).startsWith('tests'))) {
      assert.doesNotMatch(withoutComments(fs.readFileSync(rel, 'utf-8')), /Awaiting stage execution trigger/);
    }
    // T253: a card waits while a stage its own stage starts after has not finished (the catalogue's `after`), not while a
    // number is smaller: BGC Annotate and Chemical Structure both wait for BGC Mining only.
    const stages = WEB_STEPS.map((step) => ({ id: step.id, order: step.order, badge: `Step ${step.order}`, title: step.title, after: [...step.after], alsoRuns: [] }));
    const card = (status, extra = {}) => ({ id: 'x', name: 'X', stage: 'chemical-classification', status, ...extra });
    const jobAt = (running, finished, status = 'running') => ({
      status,
      running_stages: running,
      stage_durations: Object.fromEntries([...finished, ...(status === 'running' ? [] : running)].map((stage) => [stage, '1s'])),
    });
    const running = cardContext(jobAt(['chemical-classification'], ['bgc-mining', 'chemical-structure']), 'running', stages);
    assert.strictEqual(cardDetail(card('running'), running), 'Running');
    assert.strictEqual(cardDetail(card('running', { logSnippet: '  Running X...  ' }), running), 'Running X...');
    assert.strictEqual(cardDetail(card('completed'), running), 'Finished');
    assert.strictEqual(cardDetail(card('bypassed'), running), 'Did not run');
    assert.match(cardDetail(card('failed'), running), /^Failed: the reason is in the log below$/);
    // T305: a card whose subprocess a cancel terminated is `stopped`: the server's own line says why, else the page says so.
    const cancelled = cardContext(jobAt(['chemical-structure'], ['bgc-mining'], 'cancelled'), 'cancelled', stages);
    assert.strictEqual(cardDetail(card('stopped', { logSnippet: 'Stopped: the job was cancelled' }), cancelled), 'Stopped: the job was cancelled');
    assert.strictEqual(cardDetail(card('stopped'), cancelled), 'Stopped when the job ended');
    assert.strictEqual(cardStatusLabel(card('stopped'), cancelled), 'stopped');
    // A pending card says what it waits for.
    assert.strictEqual(cardDetail(card('pending', { stage: 'bioactivity-properties' }), running), 'Waiting for an earlier stage');
    assert.strictEqual(cardDetail(card('pending', { stage: 'chemical-classification' }), running), 'Waiting for an earlier tool of this stage');
    // A Chemical Structure card waits for BGC Mining only, never for BGC Annotate, the stage beside it.
    const mining = cardContext(jobAt(['bgc-mining'], []), 'running', stages);
    assert.strictEqual(cardDetail(card('pending', { stage: 'chemical-structure' }), mining), 'Waiting for an earlier stage');
    const beside = cardContext(jobAt(['bgc-annotate'], ['bgc-mining']), 'running', stages);
    assert.strictEqual(cardDetail(card('pending', { stage: 'chemical-structure' }), beside), 'Waiting for an earlier tool of this stage');
    // ...and a card of a job that ended before it was reached says so; with no job at all it is "not run yet".
    const failed = cardContext(jobAt(['chemical-structure'], ['bgc-mining'], 'failed'), 'failed', stages);
    assert.strictEqual(cardDetail(card('pending', { stage: 'bioactivity-properties' }), failed), 'Did not run: the job ended before this card');
    const none = cardContext(null, 'idle', stages);
    assert.strictEqual(cardDetail(card('pending'), none), 'Not run yet');
    assert.strictEqual(cardStatusLabel(card('pending'), none), 'not run yet');
    assert.strictEqual(cardStatusLabel(card('pending'), running), 'pending');
    assert.strictEqual(cardStatusLabel(card('completed'), running), 'completed');
    // The page words every card through these functions.
    assert.match(progress, /\{cardDetail\(tool, cardContext\)\}/);
    assert.match(progress, /\{cardStatusLabel\(tool, cardContext\)\}/);
    assert.match(progress, /const cardContext = contextOfCards\(activeJob, jobStatus, stages\);/);
  });

  it('describes a stage by what the job runs, from the server\'s list', () => {
    const tools = [
      { id: 'bgcmac', name: 'BGC-MAC (Biosynthetic Ensemble)', stage: 'chemical-classification', status: 'pending' },
      { id: 'npclassifier', name: 'NPClassifier (upstream, local)', stage: 'chemical-classification', status: 'pending' },
      { id: 'classyfire', name: 'ClassyFire (ChemOnt REST service)', stage: 'chemical-classification', status: 'pending' },
      { id: 'chamois', name: 'CHAMOIS (ChemOnt classes from the BGC genes, local; optional)', stage: 'chemical-classification', status: 'pending', optIn: true },
      { id: 'pikachu', name: 'PIKAChU (molecular weight from SMILES)', stage: 'bioactivity-properties', status: 'pending' },
    ];
    const classification = { id: 'chemical-classification', order: 4, title: 'Chemical Classification', badge: 'Step 4', after: ['chemical-structure'], alsoRuns: ['MIBiG-hit class', 'FunSuite rule class'] };
    // Before a job: every card, the opt-in one marked.
    assert.strictEqual(
      stageSummary(classification, tools),
      'BGC-MAC, NPClassifier, ClassyFire, CHAMOIS (opt-in), MIBiG-hit class, FunSuite rule class'
    );
    // A job that did not ask for CHAMOIS has it bypassed: the stage no longer claims to run it.
    const bypassed = tools.map((t) => (t.id === 'chamois' ? { ...t, status: 'bypassed' } : t));
    assert.strictEqual(stageSummary(classification, bypassed), 'BGC-MAC, NPClassifier, ClassyFire, MIBiG-hit class, FunSuite rule class');
    // T168: the MIBiG DIAMOND search is a card of the server's list (BGC Mining's `alsoRuns` is empty), so the
    // stage names it once, from the cards, and the page keeps no card or tool name of its own for it.
    const miningStage = { id: 'bgc-mining', order: 1, title: 'BGC Mining', badge: 'Step 1', after: [], alsoRuns: [] };
    const mining = [
      { id: 'antismash', name: 'antiSMASH 8.0', stage: 'bgc-mining', status: 'completed' },
      { id: 'mibig_blast', name: 'MIBiG DIAMOND search (KnownClusterBlast scoring)', stage: 'bgc-mining', status: 'running' },
      { id: 'bigscape', name: 'BiG-SCAPE 2.0 (GCF Networks)', stage: 'bgc-mining', status: 'pending' },
    ];
    assert.strictEqual(stageSummary(miningStage, mining), 'antiSMASH 8.0, MIBiG DIAMOND search, BiG-SCAPE 2.0');
    // A skipped search is bypassed from the start: the stage no longer claims to run it.
    const skipped = mining.map((t) => (t.id === 'mibig_blast' ? { ...t, status: 'bypassed' } : t));
    assert.strictEqual(stageSummary(miningStage, skipped), 'antiSMASH 8.0, BiG-SCAPE 2.0');
    // T253: a stage with no card and nothing it runs without one (BGC Annotate was one until its runner joined the job, T266)
    // is one a web job does not run, and says so; it is never "waiting" or "finished".
    const annotate = { id: 'bgc-annotate', order: 2, title: 'BGC Annotate', badge: 'Step 2', after: ['bgc-mining'], alsoRuns: [] };
    assert.strictEqual(stageRuns(annotate, [...tools, ...mining]), false);
    assert.strictEqual(stageSummary(annotate, [...tools, ...mining]), STAGE_NOT_RUN_SUMMARY);
    assert.match(STAGE_NOT_RUN, /^Not run: /);
    assert.strictEqual(stageState(annotate, { status: 'completed', running_stages: [], stage_durations: { 'bgc-mining': '1s' } }, mining), 'not-run');
    // T266: BGC Annotate's runner has a card in every job, so the stage runs, runs beside Chemical Structure and lists its
    // runner; the server's list gives every stage a card, so no stage of a web job is "not run" any more.
    const runner = { id: 'bgc_annotate', name: 'Annotation runner (FunSuite: scope, per-protein cache, evidence tables)', stage: 'bgc-annotate', status: 'running' };
    assert.strictEqual(stageRuns(annotate, [...tools, ...mining, runner]), true);
    assert.strictEqual(stageSummary(annotate, [runner]), 'Annotation runner');
    const both = { status: 'running', running_stages: ['bgc-annotate', 'chemical-structure'], stage_durations: { 'bgc-mining': '1s' } };
    assert.strictEqual(stageState(annotate, both, [runner]), 'running');
    const jobManager = fs.readFileSync(path.resolve(webDir, '..', 'src', 'funsuite_bgc_np', 'server', 'job_manager.py'), 'utf-8');
    const cardStages = new Set([...jobManager.matchAll(/"stage": (_[A-Z]+)\}/g)].map((m) => m[1]));
    const stageConstants = [...jobManager.matchAll(/^(_[A-Z]+) = stage_of\(/gm)].map((m) => m[1]);
    assert.deepStrictEqual(stageConstants, ['_MINING', '_ANNOTATE', '_STRUCTURE', '_CLASSIFICATION', '_BIOACTIVITY']);
    for (const stage of stageConstants) assert.ok(cardStages.has(stage), `job_manager.py lists a card for ${stage}: a web job runs every stage`);
    assert.match(jobManager, /\{"id": "bgc_annotate", "name": "Annotation runner \(FunSuite: scope, per-protein cache, evidence tables\)", "stage": _ANNOTATE\}/);
    assert.doesNotMatch(progress, /mibig_blast|MIBiG DIAMOND/, 'the page keeps no card or tool name of its own (T122, T168)');
    assert.strictEqual(shortToolName('f-BGM (Deep Learning)'), 'f-BGM');
    assert.strictEqual(shortToolName('antiSMASH 8.0'), 'antiSMASH 8.0');
    assert.match(progress, /\{stageSummary\(s, cards\)\}/);
    assert.match(progress, /\{STAGE_NOT_RUN\}/);
    assert.doesNotMatch(progress, /BGC-MAC Multi-Attention Ensemble/);
  });

  it('shows a card\'s output relative to the sample\'s results directory, and a stage\'s time once, in its header', () => {
    const dir = sampleResultsDir('/data/results/', 'NC_007199.1');
    assert.strictEqual(dir, '/data/results/NC_007199.1');
    // A results root that is the sample's own directory (`funsuite view <results>/<sample>`).
    assert.strictEqual(sampleResultsDir('/data/results/NC_007199.1', 'NC_007199.1'), '/data/results/NC_007199.1');
    assert.strictEqual(sampleResultsDir('', 'S'), null);
    assert.strictEqual(artifactLabel('/data/results/NC_007199.1/chemical_structure/chemical_structure.json', dir), 'chemical_structure/chemical_structure.json');
    assert.strictEqual(artifactLabel('/elsewhere/x.json', dir), '/elsewhere/x.json');
    assert.strictEqual(artifactLabel('', dir), null);
    assert.strictEqual(artifactLabel(undefined, dir), null);
    // The path is wrapped at 390px and its colours are paired for both themes.
    assert.match(progress, /text-slate-700 dark:text-slate-300 break-words \[overflow-wrap:anywhere\]">\s*<span className="font-bold">Output:<\/span> \{output\}/);
    // The stage time sits in the matrix header and under each finished stage's button; a card shows its own time only.
    assert.match(api, /stage_durations: Partial<Record<StepId, string>>;/);
    assert.match(progress, /stage time \$\{stageTime\(shownStage\.id\)\}/);
    assert.match(progress, /Stage time \{took\}/);
    assert.match(progress, /\{tool\.duration && \(/);
  });

  it('marks a stopped stage, not a spinner, and the stages the job is really in, two at once when they run side by side (T253)', () => {
    // The icon follows the job's stages and status (`stageState`), not the stage being viewed.
    assert.match(progress, /const state = stageState\(s, activeJob, cards\);/);
    assert.match(progress, /const isPassed = state === 'finished';/);
    assert.match(progress, /const isRunning = state === 'running';/);
    assert.match(progress, /const isStopped = state === 'stopped';/);
    assert.match(progress, /isStopped \? \(\s*<AlertCircle className="w-4 h-4 text-rose-700 dark:text-rose-400"/);
    assert.match(progress, /aria-pressed=\{isViewed\}/);
    const stages = WEB_STEPS.map((step) => ({ id: step.id, order: step.order, badge: `Step ${step.order}`, title: step.title, after: [...step.after], alsoRuns: [] }));
    const cards = stages.map((stage) => ({ id: `c-${stage.id}`, name: 'C', stage: stage.id, status: 'pending' }));
    const job = (status, running, finished) => ({ status, running_stages: running, stage_durations: Object.fromEntries([...finished, ...(status === 'running' ? [] : running)].map((x) => [x, '2s'])) });
    // Two stages running at once: both spin; the stages after them wait.
    const both = job('running', ['bgc-annotate', 'chemical-structure'], ['bgc-mining']);
    assert.deepStrictEqual(stages.map((stage) => stageState(stage, both, cards)), ['finished', 'running', 'running', 'waiting', 'waiting']);
    // A failed job: the stage it stopped in is stopped, keeps its time, and is not finished.
    const failed = job('failed', ['chemical-structure'], ['bgc-mining']);
    assert.deepStrictEqual(stages.map((stage) => stageState(stage, failed, cards)), ['finished', 'waiting', 'stopped', 'waiting', 'waiting']);
    assert.deepStrictEqual(finishedStages(failed), ['bgc-mining']);
    // A completed job: every stage that ran finished.
    const done = job('completed', [], stages.map((stage) => stage.id));
    assert.deepStrictEqual(stages.map((stage) => stageState(stage, done, cards)), ['finished', 'finished', 'finished', 'finished', 'finished']);
    // The view follows the first running stage in the catalogue's order, else the last stage the job reached.
    assert.strictEqual(followedStage(both, stages), 'bgc-annotate');
    assert.strictEqual(followedStage(failed, stages), 'chemical-structure');
    assert.strictEqual(followedStage(done, stages), 'bioactivity-properties');
    assert.strictEqual(followedStage(null, stages), 'bgc-mining');
    // The stages that start together are one column, under the sentence that says so, from the catalogue's `after`.
    assert.deepStrictEqual(stageColumns(stages).map((column) => column.map((stage) => stage.id)), [
      ['bgc-mining'],
      ['bgc-annotate', 'chemical-structure'],
      ['chemical-classification'],
      ['bioactivity-properties'],
    ]);
    assert.strictEqual(sideBySideNote(stageColumns(stages)[1], stages), 'Both start after BGC Mining and run side by side.');
    assert.strictEqual(sideBySideNote(stageColumns(stages)[0], stages), null);
    assert.match(progress, /\{stageColumns\(stages\)\.map\(\(column\) => \{/);
    assert.match(progress, /role="group"\s+aria-labelledby=\{noteId\}/);
  });

  it('polls the job once per interval: the effect does not depend on the app\'s navigate, and the view keeps the stage the reader picked', () => {
    // `navigate` is recreated on every render of the app; a dependency on it restarted the poll, and
    // every restart of a finished job loaded the sample again: thousands of /api/results requests.
    assert.match(progress, /const navigateRef = useRef\(navigate\);\s*navigateRef\.current = navigate;/);
    assert.match(progress, /navigateRef\.current\('#\/'\);/);
    assert.match(progress, /\}, \[activeJobId, loadSampleById\]\);/);
    assert.doesNotMatch(progress, /\}, \[activeJobId, loadSampleById, navigate\]\);/);
    // The view follows the job to its next stage and is otherwise left where the reader put it.
    assert.match(progress, /const followed = followedStage\(activeJob, stages\);/);
    assert.match(progress, /if \(followed !== lastFollowedStageRef\.current\) \{\s*lastFollowedStageRef\.current = followed;\s*setViewedStage\(followed\);/);
    assert.match(progress, /\}, \[followed\]\);/);
  });

  it('says so when the server has no record of the job this tab remembers, instead of showing it as running', () => {
    assert.match(progress, /setUnknownJob\(true\);\s*setJobStatus\('idle'\);\s*setProgressPercent\(0\);/);
    assert.match(progress, /sessionStorage\.removeItem\(key\)/);
    const at = progress.indexOf('{unknownJob && (');
    assert.ok(at > 0, 'ProgressPage must render the unknown-job notice');
    const notice = progress.slice(at, at + 2600);
    assert.match(notice, /role="status"/);
    assert.match(notice, /The server has no record of this job/);
    assert.match(notice, /bg-amber-50 dark:bg-amber-950\/40 border-2 border-amber-500 dark:border-amber-500\/50/);
    assert.match(notice, /text-amber-900 dark:text-amber-200/);
    assert.match(notice, /text-slate-700 dark:text-slate-300/);
    assert.match(notice, /type="button"/);
    // The server unreachable or the list unreadable are said, as alerts, never a blank page or an invented list.
    assert.match(progress, /role=\{catalogueError \? 'alert' : 'status'\}/);
    assert.match(progress, /The list of pipeline stages could not be read from the server: \$\{catalogueError\}/);
    assert.match(progress, /The server did not answer, so the state of the job is not known\./);
  });
});

describe('Genome upload: the accepted extensions are one table, the server\'s (T123)', () => {
  const repoDir = path.resolve(webDir, '..');
  const home = fs.readFileSync(path.join(webSrcDir, 'pages', 'HomePage.tsx'), 'utf-8');
  const serverApp = fs.readFileSync(path.join(repoDir, 'src', 'funsuite_bgc_np', 'server', 'app.py'), 'utf-8');

  // `kind -> [extensions]` of the server's BGC_MINING_EXTENSION_GROUPS tuple of pairs
  const serverGroups = () => {
    const block = serverApp.match(/BGC_MINING_EXTENSION_GROUPS = \(\n([\s\S]*?)\n\)\n/);
    assert.ok(block, 'server/app.py must define BGC_MINING_EXTENSION_GROUPS');
    const groups = {};
    for (const [, kind, list] of block[1].matchAll(/\("([A-Za-z]+)", \(([^)]*)\)\)/g)) {
      groups[kind.toLowerCase()] = [...list.matchAll(/"(\.[a-z0-9.]+)"/g)].map((m) => m[1]);
    }
    return groups;
  };
  // the same table in HomePage.tsx
  const pageGroups = () => {
    const block = home.match(/const BGC_MINING_EXTENSION_GROUPS = \{\n([\s\S]*?)\n\};/);
    assert.ok(block, 'HomePage.tsx must define BGC_MINING_EXTENSION_GROUPS');
    const groups = {};
    for (const [, kind, list] of block[1].matchAll(/(\w+): \[([^\]]*)\]/g)) {
      groups[kind] = [...list.matchAll(/'(\.[a-z0-9.]+)'/g)].map((m) => m[1]);
    }
    return groups;
  };

  it('lists, by kind, the same extensions as the server\'s allow-list', () => {
    const server = serverGroups();
    assert.deepStrictEqual(Object.keys(server), ['genbank', 'fasta', 'gff', 'archive']);
    assert.deepStrictEqual(pageGroups(), server);
    assert.ok(server.genbank.includes('.gb') && server.genbank.includes('.genbank') && server.archive.includes('.tgz'));
  });

  it('builds the picker filter, the check and the refusal text from that table, not from typed lists', () => {
    assert.match(home, /accept=\{ALLOWED_BGC_MINING_EXTENSIONS\.join\(','\)\}/);
    assert.match(home, /ALLOWED_BGC_MINING_EXTENSIONS\.some\(\(ext\) => lower\.endsWith\(ext\)\)/);
    assert.match(home, /GenBank \(\$\{g\.genbank\.join\(', '\)\}\)/);
    assert.match(home, /FASTA \(\$\{g\.fasta\.join\(', '\)\}\) with optional GFF \(\$\{g\.gff\.join\(', '\)\}\)/);
    assert.match(home, /compressed archive \(\$\{g\.archive\.join\(', '\)\}\)/);
    assert.match(home, /setUploadError\(bgcMiningRejectionMessage\(file\.name\)\)/);
    // No extension is typed again outside the table (an `accept=".gbk,..."` or a message listing them).
    const withoutTable = home.replace(/const BGC_MINING_EXTENSION_GROUPS = \{[\s\S]*?\n\};/, '');
    assert.doesNotMatch(withoutTable, /accept="[^"]*\.gbk/);
    assert.doesNotMatch(withoutTable, /\(\.gbk, \.gbff\)/);
  });
});

describe('Pages fit a 390 px and a 320 px viewport: nothing out of sight widens the page (T124)', () => {
  const read = (...parts) => fs.readFileSync(path.join(webSrcDir, ...parts), 'utf-8');
  const css = read('index.css');
  const navbar = read('components', 'layout', 'Navbar.tsx');
  const topHits = read('components', 'dashboard', 'TopHitsTable.tsx');
  const overlap = read('components', 'dashboard', 'ToolOverlapMatrix.tsx');
  const radar = read('components', 'dashboard', 'MobilomeRadar.tsx');
  const track = read('components', 'visualizer', 'GenomicTrackCanvas.tsx');

  // The quoted strings of a source file: the class lists the app writes in className="..." and `...`.
  const classStrings = (code) => [...code.matchAll(/"([^"\n]*)"|'([^'\n]*)'|`([^`]*)`/g)].map((m) => m[1] ?? m[2] ?? m[3]);
  const SCROLL = /(?:^|\s)overflow-(?:x-|y-)?(?:auto|scroll)(?=\s|$)/;

  it('positions every scroll container, so text hidden with sr-only scrolls with its table instead of widening the page', () => {
    // Measured at 390 px: a `sr-only` span (position: absolute) in a table cell of an unpositioned `overflow-x-auto`
    // wrapper escaped the wrapper's clip and set the page's scroll width (630 px dashboard, 751 px Bioactivity & Properties page, 1021 px explorer).
    const block = css.match(/@layer components \{([\s\S]*?)\n\}/);
    assert.ok(block, 'index.css must keep the components-layer rule that positions scroll containers');
    for (const cls of ['overflow-auto', 'overflow-x-auto', 'overflow-y-auto', 'overflow-scroll', 'overflow-x-scroll', 'overflow-y-scroll']) {
      assert.ok(block[1].includes(`.${cls}`), `.${cls} must be positioned`);
    }
    assert.match(block[1], /position:\s*relative/);
    // In the components layer, so a `fixed` / `absolute` / `sticky` utility on the same element still wins.
    assert.doesNotMatch(block[1], /!important/);
  });

  it('never opts a scroll container out of that rule with `static`', () => {
    const offenders = [];
    for (const file of getAllFiles(webSrcDir, ['.tsx'])) {
      for (const cls of classStrings(fs.readFileSync(file, 'utf-8'))) {
        if (SCROLL.test(cls) && /(?:^|\s)static(?=\s|$)/.test(cls)) offenders.push(`${path.relative(webSrcDir, file)}: ${cls}`);
      }
    }
    assert.deepStrictEqual(offenders, []);
  });

  it('keeps wide dashboard figures and tables in their own scroll region, reachable and named for the keyboard', () => {
    for (const [name, code, label] of [
      ['TopHitsTable', topHits, /aria-label="High-priority candidate clusters/],
      ['ToolOverlapMatrix', overlap, /aria-label="Multi-tool consensus overlap matrix/],
      ['MobilomeRadar', radar, /aria-label="Candidate captains by family chart/],
    ]) {
      const region = code.match(/<div\s+(?:ref=\{wrapRef\}\s+)?role="region"[\s\S]*?>/);
      assert.ok(region, `${name}: the scroll wrapper must be a labelled region`);
      assert.match(region[0], label, name);
      assert.match(region[0], /tabIndex=\{0\}/, `${name}: a scroller with no focusable content needs tabIndex=0`);
      assert.match(region[0], /\boverflow-x-auto\b/, name);
      assert.match(region[0], /focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none/, name);
      assert.doesNotMatch(region[0], /overflow-x-hidden/, `${name}: scroll, never clip`);
    }
  });

  it('never hides sideways overflow on the page itself', () => {
    assert.doesNotMatch(css, /(?:html|body)[^{}]*\{[^}]*overflow-x:\s*(?:hidden|clip)/);
    for (const file of ['App.tsx', path.join('components', 'layout', 'Navbar.tsx')]) {
      assert.doesNotMatch(read(file), /overflow-x-hidden|overflow-hidden/, file);
    }
    const index = fs.readFileSync(path.join(webDir, 'index.html'), 'utf-8');
    assert.doesNotMatch(index, /overflow-x-(?:hidden|clip)/);
  });

  it('shows the running-job pill as its icon below 1024 px, with the same name and tooltip, so the header fits', () => {
    // With the words ("Executing Steps →", 182 px) beside the brand the header was 435 px wide at 390 and at 320 px, and
    // 766 px wide from 640 to 757 px (the About / How to use buttons are there from 640 px, and a 768 px window with a scrollbar was still 4 px short): `lg` (1024 px) is the first width with room.
    const pill = navbar.match(/<button[^>]*\n\s*type="button"\n\s*onClick=\{\(\) => navigate\('#\/progress'\)\}[\s\S]*?<\/button>/);
    assert.ok(pill, 'the Executing pill must stay in the navbar');
    assert.match(pill[0], /aria-label="Executing Steps: the pipeline is running, open the live progress"/);
    assert.match(pill[0], /title="Pipeline is currently executing/);
    assert.match(pill[0], /<span className="hidden lg:inline">\s*Executing Steps <span aria-hidden="true">&rarr;<\/span>\s*<\/span>/);
    assert.match(pill[0], /<Activity [^>]*aria-hidden="true"/);
    // Icon (14) + 12 px padding each side + border stays above the 24 px target floor.
    assert.match(pill[0], /\bpx-3 py-1\.5\b/);
    assert.match(pill[0], /focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400/);
  });

  it('lets legends and keyboard hints wrap instead of forcing one line', () => {
    // 320 px: the overlap matrix legend + "Top 3 of 3 patterns" chip (357 px) and the visualizer's shortcut chips (357 px).
    assert.match(overlap, /flex flex-wrap items-center justify-between gap-x-4 gap-y-2 text-xs/);
    assert.match(overlap, /<div className="flex flex-wrap items-center gap-x-4 gap-y-1">/);
    assert.match(track, /<div className="flex flex-wrap items-center gap-2 text-xs[^"]*font-mono">\s*<span>Shortcuts:<\/span>/);
    // The BGC id + class pill and the coordinates line of the visualizer header: an unbreakable id no longer pushes the pill out of its card.
    assert.match(track, /<div className="flex flex-wrap items-center gap-x-2\.5 gap-y-1">\s*<span className="font-mono[^"]*\[overflow-wrap:anywhere\]">\s*\{bgc\.consolidated_id\}/);
    assert.match(track, /mt-1 font-mono \[overflow-wrap:anywhere\]">\s*\{bgc\.scaffold\}/);
  });

  it('keeps the text floor and the dual-theme classes on everything this card touched', () => {
    for (const [name, code] of [['ToolOverlapMatrix', overlap], ['GenomicTrackCanvas', track]]) {
      assert.doesNotMatch(code, /text-\[(?:[0-9]|10)px\]/, name);
    }
    assert.match(overlap, /text-slate-600 dark:text-slate-400/);
  });
});

describe('A compact header on a phone, accessible names that hold the visible words, scroll regions reachable by keyboard (T154)', () => {
  const read = (...parts) => fs.readFileSync(path.join(webSrcDir, ...parts), 'utf-8');
  const navbar = read('components', 'layout', 'Navbar.tsx');
  const RING = 'focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none';
  const tsxFiles = getAllFiles(webSrcDir, ['.tsx']);

  // ---- the header --------------------------------------------------------------------------------------------

  it('is two compact rows below 768 px (brand + utilities, then the tabs) and the same header as before from 768 px', () => {
    // Measured in headless Chrome before the change (mobile emulation, no job): 252.8 px at 320, 199.2 at 360-390, 165.6 at
    // 430-500, 145.6 at 600, 269.6 at 640 and 248 at 700 (the brand wrapped to four lines beside the two text buttons).
    // After: 110 px from 320 to 767 px. Every compaction is a class that `md:` (768 px) turns back into the old value.
    assert.match(navbar, /py-1\.5 md:py-3 flex items-center justify-between gap-2 md:gap-4/, 'brand row: 6 px, 12 px from md');
    assert.match(navbar, /px-4 sm:px-6 lg:px-8 py-1 md:py-2">\s*<nav aria-label="Main Pipeline Navigation"/, 'tab row: 4 px, 8 px from md');
    assert.match(navbar, /gap-2 sm:gap-2\.5 md:gap-3\.5 cursor-pointer group text-left/, 'logo to title gap');
    assert.match(navbar, /w-9 h-9 md:w-12 md:h-12 rounded-xl md:rounded-2xl bg-gradient-to-tr/, 'logo tile: 36 px, 48 px from md');
    assert.match(navbar, /<Dna className="w-5 h-5 md:w-7 md:h-7 text-white animate-spin-slow"/);
    assert.match(navbar, /text-base min-\[360px\]:text-lg sm:text-xl md:text-3xl font-extrabold/, 'title: 17.33 px at 320, 3xl from md');
    assert.match(navbar, /<p className="hidden md:block text-sm font-medium/, 'the two-line tagline only from md (the footer repeats it)');
    assert.match(navbar, /<span className="hidden sm:inline text-caption font-mono font-bold/, 'the version badge from sm');
    // Nothing that the old header drew at 768 px and wider changed: the old values are all still there behind `md:`.
    for (const cls of ['md:py-3', 'md:gap-4', 'md:gap-3.5', 'md:w-12', 'md:h-12', 'md:rounded-2xl', 'md:w-7', 'md:h-7', 'md:text-3xl', 'md:block', 'md:py-2']) {
      assert.ok(navbar.includes(cls), `${cls} must restore the desktop value`);
    }
    assert.doesNotMatch(navbar, /text-2xl|py-2\.5 sm:py-3|w-11 h-11/, 'the phone-only sizes of the old header are gone');
  });

  it('keeps every text at or above the 12px floor and every control at or above 24 px', () => {
    assert.doesNotMatch(navbar, /text-\[(?:[0-9]|10|11)px\]/);
    assert.match(navbar, /min-w-\[36px\] min-h-\[36px\]/, 'the theme toggle keeps its 36 px target');
    // The title steps through the design tokens (`base` 17.33, `lg` 19.33, `xl` 21.33 px, `3xl` 31.33 px), never an arbitrary size.
    assert.doesNotMatch(navbar, /text-\[\d/);
    // Tabs: 12 px text (`text-nav`, the navigation floor) + 6 px padding above and below.
    assert.match(navbar, /px-3 py-1\.5 rounded-lg text-nav font-bold/);
  });

  it('is sticky only while the viewport leaves room for it, and scrolls away in a short window', () => {
    // A phone held sideways is 375-430 px high: a sticky header of 110-177 px there takes 26-47 % of the screen.
    const header = navbar.match(/<header (?:ref=\{headerRef\} )?className="([^"]*)"/);
    assert.ok(header, 'the navbar keeps its <header> landmark');
    assert.match(header[1], /(?:^|\s)sticky(?:\s|$)/);
    assert.match(header[1], /\[@media\(max-height:500px\)\]:static/);
    assert.match(header[1], /\btop-0\b/);
  });

  it('keeps About Pipeline and How to Use reachable on a phone: the last two tabs below md, buttons of the first row from md', () => {
    // Below 640 px the two text buttons were `hidden` and nothing else linked the pages: no phone could open them.
    assert.match(navbar, /const infoItems = \[\s*\{ id: 'about', label: 'About Pipeline', icon: BookOpen, path: '#\/pipeline' \},\s*\{ id: 'help', label: 'How to Use', icon: HelpCircle, path: '#\/help' \},\s*\];/);
    assert.match(navbar, /\{infoItems\.map\(\(item\) => renderNavButton\(item, 'md:hidden'\)\)\}/);
    assert.match(navbar, /\$\{extraClass\}/, 'the strip button takes the md:hidden class');
    const rowOne = [...navbar.matchAll(/onClick=\{\(\) => navigate\('(#\/pipeline|#\/help)'\)\}\s*className=\{`([^`]*)`/g)];
    assert.strictEqual(rowOne.length, 2, 'both first-row buttons');
    for (const [, , classes] of rowOne) assert.match(classes, /^hidden md:flex /, 'text buttons from 768 px, as before');
    assert.match(navbar, /w-px h-5 bg-slate-200 dark:bg-slate-700 hidden md:block mx-1/);
    // Every strip button is a real button with a type, the active page marked.
    assert.match(navbar, /aria-current=\{isActive \? 'page' : undefined\}/);
  });

  it('names the running-job pill with the words it shows', () => {
    const pill = navbar.match(/<button[^>]*\n\s*type="button"\n\s*onClick=\{\(\) => navigate\('#\/progress'\)\}[\s\S]*?<\/button>/);
    assert.ok(pill);
    const label = pill[0].match(/aria-label="([^"]*)"/)[1];
    const visible = pill[0].match(/<span className="hidden lg:inline">\s*([A-Za-z ]+?)\s*<span aria-hidden/)[1];
    assert.strictEqual(visible, 'Executing Steps');
    assert.ok(label.startsWith(visible), `the name "${label}" must start with the visible words "${visible}" (WCAG 2.2 SC 2.5.3)`);
    // Below lg only the icon shows: the same name, and the tooltip keeps its longer sentence.
    assert.match(pill[0], /<Activity [^>]*aria-hidden="true"/);
    assert.match(pill[0], /title="Pipeline is currently executing — click to view live telemetry"/);
  });

  // ---- Label in Name (WCAG 2.2 SC 2.5.3) for every button and link -----------------------------------------------

  // The end of an opening tag whose attributes may hold quotes and braces.
  const elementBody = (code, tag, found) => {
    const from = found.index + found.fullTag.length;
    const close = code.indexOf(`</${tag}>`, from);
    return close < 0 ? '' : code.slice(from, close);
  };
  const norm = (text) => text.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
  const ENTITIES = { '&rarr;': '', '&amp;': '&', '&bull;': '', '&middot;': '', '&nbsp;': ' ', '&times;': '' };
  // The first run of literal words an element shows (a badge or tagline after the name is not its label): the text
  // outside tags and braces, with the content of aria-hidden / sr-only spans left out.
  const visibleLabel = (body) => {
    let text = body.replace(/<span[^>]*(?:sr-only|aria-hidden="true")[^>]*>[^<]*<\/span>/g, ' ');
    for (let pass = 0; pass < 6; pass++) text = text.replace(/\{[^{}]*\}/g, ' ');
    text = text.replace(/<[^>]*>/g, '\u0000').replace(/&[a-z]+;/g, (e) => ENTITIES[e] ?? ' ');
    const first = text.split('\u0000').map((part) => norm(part)).find((part) => /[a-z]{2}/.test(part));
    return first ?? '';
  };

  it('gives every button and link with an aria-label a name that contains the words it shows (SC 2.5.3 Label in Name)', () => {
    const violations = [];
    let checked = 0;
    for (const file of tsxFiles) {
      const code = fs.readFileSync(file, 'utf-8');
      for (const tag of ['button', 'a']) {
        for (const found of findOpeningTags(code, tag)) {
          if (found.fullTag.endsWith('/>')) continue;
          const literal = found.attributes.match(/aria-label="([^"]*)"/);
          const template = found.attributes.match(/aria-label=\{`([^`]*)`\}/);
          if (!literal && !template) continue;
          const visible = visibleLabel(elementBody(code, tag, found));
          if (!visible) continue; // an icon-only control: the name is all it has
          checked += 1;
          const name = norm((literal ? literal[1] : template[1].replace(/\$\{[^}]*\}/g, ' ')));
          if (!name.includes(visible)) {
            violations.push(`${path.relative(webSrcDir, file)}: aria-label "${literal ? literal[1] : template[1]}" does not contain the visible "${visible}"`);
          }
        }
      }
    }
    assert.ok(checked >= 10, `the scan must find the named controls with a visible label (found ${checked})`);
    assert.deepStrictEqual(violations, []);
  });

  // ---- scroll regions -----------------------------------------------------------------------------------------

  const SCROLLER = /(?:^|[\s"'`{])overflow-(?:x-|y-)?(?:auto|scroll)(?=[\s"'`}]|$)/;
  const TAGS = ['div', 'nav', 'ul', 'ol', 'p', 'section', 'pre', 'table', 'main', 'aside', 'dl'];
  // A control a keyboard reaches inside a scroller. `renderNavButton(` is the navbar's own button factory.
  const FOCUSABLE = /<button\b|<a\s[^>]*href|<input\b|<select\b|<textarea\b|<summary\b|tabIndex=\{0\}|tabIndex="0"|role="button"|renderNavButton\(/;
  const subtree = (code, tag, found) => {
    const re = new RegExp(`<(/?)${tag}(?=[\\s>/])`, 'g');
    re.lastIndex = found.index + found.fullTag.length;
    let depth = 1;
    let m;
    while ((m = re.exec(code))) {
      if (m[1]) {
        depth -= 1;
        if (depth === 0) return code.slice(found.index + found.fullTag.length, m.index);
      } else {
        const open = findOpeningTags(code.slice(m.index), tag)[0];
        if (open && !open.fullTag.endsWith('/>')) depth += 1;
      }
    }
    return code.slice(found.index + found.fullTag.length);
  };
  // A scroller whose child is `{renderPlot(frame, 'live')}` holds what that inner render function of the same file draws (the scatter, T202:
  // its `<svg>` is drawn by one function for the live figure and the export's reference instance): the scan reads the function's source
  // too, as `scanStrips` follows the navbar's `renderNavButton`.
  const withRenderedParts = (code, body) => {
    let text = body;
    for (const call of body.matchAll(/\{(render[A-Z]\w*)\(/g)) {
      const start = code.indexOf(`  const ${call[1]} = (`);
      if (start < 0) continue;
      const end = code.indexOf('\n  };\n', start);
      text += code.slice(start, end < 0 ? undefined : end);
    }
    return text;
  };
  const scrollers = () => {
    const found = [];
    for (const file of tsxFiles) {
      const code = fs.readFileSync(file, 'utf-8');
      for (const tag of TAGS) {
        for (const el of findOpeningTags(code, tag)) {
          if (!SCROLLER.test(el.attributes)) continue;
          found.push({
            file: path.relative(webSrcDir, file),
            line: code.slice(0, el.index).split('\n').length,
            tag,
            attributes: el.attributes,
            body: withRenderedParts(code, subtree(code, tag, el)),
          });
        }
      }
    }
    return found;
  };
  // The ring pair of T143, or, where the box has a scrollbar of its own that would hide an inset ring on that side (the Progress
  // terminal), the global outline moved inside the box with `focus-visible:-outline-offset-2` (T161: it paints over the scrollbar,
  // draws in the panel's `focus-on-dark` colour and is the one indicator, so it comes with no ring and no `outline-none`).
  const hasClass = (attributes, cls) => new RegExp(`(?:^|[\\s"'\`])${cls.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?=[\\s"'\`]|$)`).test(attributes);
  const hasInsideOutline = (attributes) => hasClass(attributes, 'focus-visible:-outline-offset-2') && !/focus(?:-visible)?:(?:ring-|outline-none)/.test(attributes);
  const hasRing = (attributes) => attributes.includes(RING) || hasInsideOutline(attributes);
  const isNamedStop = (attributes) =>
    /\baria-label(?:ledby)?=/.test(attributes) && /\btabIndex=\{0\}/.test(attributes) && hasRing(attributes);

  it('makes every scroll container either a named, focusable region or the holder of a control the keyboard reaches', () => {
    // Chrome 130+ and Firefox focus a scroller that has no focusable child on their own; Safari does not, so a table or
    // a log that scrolls and holds no control must be a tab stop with a name (WCAG 2.1.1, 4.1.2) like the three dashboard
    // scrollers of T124. A scroller that holds a control already scrolls when that control takes focus.
    const all = scrollers();
    assert.ok(all.length >= 25, `the scan must find the app's scroll containers (found ${all.length})`);
    const violations = [];
    for (const s of all) {
      if (isNamedStop(s.attributes) || FOCUSABLE.test(s.body)) continue;
      violations.push(`${s.file}:${s.line} <${s.tag}> scrolls and holds no control: give it role="region", an aria-label, tabIndex={0} and the ring`);
    }
    assert.deepStrictEqual(violations, []);
  });

  it('keeps a region only where it has a name, and the ring pair, and never a region with no name', () => {
    for (const s of scrollers()) {
      if (/role="region"/.test(s.attributes)) {
        assert.match(s.attributes, /aria-label=/, `${s.file}:${s.line} a region needs a name`);
        assert.match(s.attributes, /tabIndex=\{0\}/, `${s.file}:${s.line} a scrolling region is a tab stop`);
        assert.ok(hasRing(s.attributes), `${s.file}:${s.line} the region draws the ring pair of T143 with the outline class of T155 (or the outline moved inside, T161)`);
        assert.doesNotMatch(s.attributes, /overflow-x-hidden|overflow-hidden/, `${s.file}:${s.line} scroll, never clip`);
      }
    }
  });

  it('names the scroll regions that hold a table, a log or a list with no control of its own', () => {
    // Each of these showed a scrollbar in headless Chrome at 390 px (or scrolled vertically) and holds nothing a Tab reaches.
    const MUST_BE_NAMED = [
      ['components/inspector/ToolConsensusMatrix.tsx', /aria-label=\{`Tool predictions that contributed to the consensus of \$\{bgc\.consolidated_id\}/],
      ['components/inspector/MobilomeDeepDive.tsx', /aria-label=\{`Candidate captains on contig \$\{bgc\.scaffold\}/],
      ['components/network/GcfNetworkGraph.tsx', /aria-label=\{`BiG-SCAPE distances of \$\{selectedNode\.id\}, closest first/],
      ['pages/ProgressPage.tsx', /aria-label="Live pipeline execution logs \(scrolls\)"/],
      ['pages/ProgressPage.tsx', /aria-label="Error message of the failed job \(scrolls when long\)"/],
      ['pages/AboutPipelinePage.tsx', /aria-label="Tool encyclopedia: integration status and references/],
      ['pages/DiscoveryPage.tsx', /aria-label="Chemical classification of each predicted structure/],
      ['pages/DiscoveryPage.tsx', /aria-label="Bioactivity properties of each predicted structure/],
    ];
    const all = scrollers();
    for (const [file, label] of MUST_BE_NAMED) {
      const hit = all.find((s) => s.file === path.normalize(file) && label.test(s.attributes));
      assert.ok(hit, `${file}: a named scroll region matching ${label}`);
      assert.ok(isNamedStop(hit.attributes), `${file}:${hit.line} named, tabIndex={0}, ring pair`);
    }
    // The two that sit directly in an `overflow-hidden` panel draw the indicator inside, or the panel would clip it, and both draw
    // it with the outline moved inside, never an inset ring: the box-shadow of a ring is painted under the box's own content and
    // under its scrollbar, the outline over both (the log's scrollbar covered the right side of an inset ring, T161: 1.0:1; the
    // encyclopedia's table head, a filled row, covered the TOP and the head's width of both sides of it, T173: 1.0:1 on a 5 175 px
    // tall region whose top edge is on screen at 320, 390 and 1280 px).
    const encyclopedia = all.find((s) => s.file === path.normalize('pages/AboutPipelinePage.tsx') && /Tool encyclopedia/.test(s.attributes));
    assert.ok(hasInsideOutline(encyclopedia.attributes), 'pages/AboutPipelinePage.tsx: the encyclopedia draws the global outline inside its box (a ring is hidden by the table head)');
    assert.doesNotMatch(encyclopedia.attributes, /focus-visible:ring/);
    // The log terminal is dark in both themes: the panel is `focus-on-dark` (the outline takes the dark colour, and the
    // scrollbar the dark track) and the log keeps no ring of its own.
    const log = all.find((s) => /Live pipeline execution logs/.test(s.attributes));
    assert.ok(hasInsideOutline(log.attributes), 'pages/ProgressPage.tsx: the log draws the global outline inside its box');
    assert.doesNotMatch(log.attributes, /focus-visible:ring/);
    const progress = fs.readFileSync(path.join(webSrcDir, 'pages/ProgressPage.tsx'), 'utf-8');
    assert.match(progress.slice(progress.indexOf('LIVE STREAMING TERMINAL CONSOLE')), /<div className="focus-on-dark /, 'the console panel is focus-on-dark');
  });

  it('keeps every other scroll container one that holds a control (the tabs, the lists of buttons, the rows)', () => {
    // These scroll and are reached through the controls inside them: the tab strips, the run list, the legend, the
    // explorer / gene / domain tables whose rows are tab stops, the ribbon modules, the scatter points.
    const HOLDERS = [
      'components/layout/Navbar.tsx',
      'pages/VisualizerPage.tsx',
      'pages/HomePage.tsx',
      'components/dashboard/ClassDistribution.tsx',
      'components/explorer/BgcDataGrid.tsx',
      'components/inspector/GeneFeatureTable.tsx',
      'components/structure/CatalyticDomainTable.tsx',
      'components/structure/AssemblyRibbon.tsx',
      'components/discovery/ChemicalSpaceScatter.tsx',
      'components/structure/ChemicalStructureViewer.tsx',
    ];
    const all = scrollers();
    for (const file of HOLDERS) {
      const mine = all.filter((s) => s.file === path.normalize(file));
      assert.ok(mine.length > 0, `${file} must still hold a scroll container`);
      for (const s of mine) assert.match(s.body, FOCUSABLE, `${file}:${s.line} scrolls: it must hold a control`);
    }
  });
});

describe('A focused control is never left under the sticky header (T170, WCAG 2.2 SC 2.4.11 Focus Not Obscured)', () => {
  const read = (...parts) => fs.readFileSync(path.join(webSrcDir, ...parts), 'utf-8');
  const css = read('index.css');
  const code = css.replace(/\/\*[\s\S]*?\*\//g, '');
  const navbar = read('components', 'layout', 'Navbar.tsx');
  const tsxFiles = getAllFiles(webSrcDir, ['.tsx']);
  const px = (value, unit) => Number(value) * (unit === 'rem' ? 16 : 1);

  it('scrolls a focused control to just below the header: scroll-padding-top is the header height plus a gap that clears the focus ring', () => {
    // Without it the browser scrolls a control that takes the focus into view "nearest": Shift+Tab up a page left it at the top
    // edge of the viewport, behind the sticky header (14 of 60 stops on a BGC page, 11 on the explorer, at 390 px).
    const rule = code.match(/(?:^|\n)html\s*\{\s*scroll-padding-top:\s*calc\(var\(--header-height,\s*0px\)\s*\+\s*([\d.]+)(rem|px)\);\s*(?:scroll-padding-bottom:\s*[^;]+;\s*)?\}/);
    assert.ok(rule, 'index.css must declare html { scroll-padding-top: calc(var(--header-height, 0px) + <gap>) } (T173 adds the bottom value to the same rule)');
    // The ring the keyboard focus draws reaches this far outside the box: the global outline (2 px + a 2 px offset), also
    // the 2 px `ring-2` + 2 px `ring-offset-2` of a filled control.
    const outline = code.match(/:focus-visible\s*\{\s*outline:\s*(\d+)px solid var\(--focus-ring\);\s*outline-offset:\s*(\d+)px;/);
    assert.ok(outline, 'the global focus outline is the reference for the ring');
    const reach = Number(outline[1]) + Number(outline[2]);
    assert.ok(px(rule[1], rule[2]) > reach, `the gap (${px(rule[1], rule[2])} px) must be larger than the ${reach} px the ring reaches, or the ring sits under the header`);
  });

  it('takes the header height from the header itself: a ResizeObserver on its border box, removed on unmount', () => {
    // The height is 110 px below 768 px, 155-177 px from it and 22-34 px more with the running-job pill: measured, never typed.
    const hook = read('utils', 'useHeightVariable.ts');
    assert.match(hook, /export function useHeightVariable\(/);
    assert.match(hook, /useLayoutEffect\(/, 'the first paint already has the height');
    assert.match(hook, /const owner = target \? target\.current : document\.documentElement;/, 'the root unless a scroller is given');
    assert.match(hook, /owner\.style\.setProperty\(name, `\$\{measured\.getBoundingClientRect\(\)\.height\}px`\)/);
    assert.match(hook, /new ResizeObserver\(publish\)/);
    assert.match(hook, /observer\.observe\(measured, \{ box: 'border-box' \}\)/, 'the 1 px border is part of the bar');
    assert.match(hook, /observer\.disconnect\(\);\s*owner\.style\.removeProperty\(name\);/);
    assert.match(navbar, /import \{ useHeightVariable \} from '\.\.\/\.\.\/utils\/useHeightVariable';/);
    assert.match(navbar, /const headerRef = React\.useRef<HTMLElement>\(null\);/);
    assert.match(navbar, /useHeightVariable\(headerRef, '--header-height'\);/);
    assert.match(navbar, /<header ref=\{headerRef\} className="/);
    // One writer, one reader: nothing else spells the variable.
    for (const file of tsxFiles) {
      if (file.endsWith(path.join('components', 'layout', 'Navbar.tsx'))) continue;
      assert.ok(!fs.readFileSync(file, 'utf-8').includes('--header-height'), `${path.relative(webSrcDir, file)} must not set or read the header height`);
    }
  });

  it('takes no padding where the header is not sticky (a short window) and uses the header\'s own query for it', () => {
    const header = navbar.match(/<header ref=\{headerRef\} className="([^"]*)"/);
    assert.ok(header, 'the navbar keeps its <header> landmark');
    const sticky = header[1].match(/\[@media\(max-height:(\d+)px\)\]:static/);
    assert.ok(sticky, 'the header scrolls away in a short window');
    const short = code.match(/@media\s*\(max-height:\s*(\d+)px\)\s*\{\s*html\s*\{\s*scroll-padding-top:\s*0;\s*\}\s*\}/);
    assert.ok(short, 'index.css must zero the padding in the same short window');
    assert.strictEqual(short[1], sticky[1], 'the two queries must be the same height: a static header covers nothing once scrolled');
  });

  it('does not scroll the page when a control of the header itself takes the keyboard focus', () => {
    // With the padding on, Chrome scrolls the page up to bring a header tab "below the header" (64 px per tab, up to the top):
    // the header is always on screen, so the padding is off while one of its controls has the keyboard focus.
    assert.match(code, /html:has\(header :focus-visible\)\s*\{\s*scroll-padding-top:\s*0;\s*\}/);
  });

  it('is not overridden: no other scroll padding on the root, no overflow on the root that would move the scroller', () => {
    const declared = [...code.matchAll(/([^{}]+)\{[^{}]*\bscroll-padding(?:-[a-z]+)?\s*:/g)].map((m) => m[1].replace(/\s+/g, ' ').trim());
    assert.deepStrictEqual(declared, ['html', 'html:has(header :focus-visible)', 'html'], 'the three rules above (the last one inside the short-window query) are the only scroll padding of the stylesheet');
    assert.doesNotMatch(code, /(?:^|\n)(?:html|body|#root)\s*\{[^}]*\boverflow(?:-y)?\s*:\s*(?:auto|scroll|hidden)/, 'the root must stay the scroller: the padding is set on it');
    assert.doesNotMatch(read('App.tsx'), /scroll-p[a-z]*-|scrollPadding/);
    const index = fs.readFileSync(path.join(webDir, 'index.html'), 'utf-8');
    assert.doesNotMatch(index, /scroll-padding|overflow-y:\s*(?:auto|scroll|hidden)/);
  });

  it('gives the gene table\'s sticky header row the same room inside its own scroller', () => {
    // The row (64 px high) sticks to the top of the table's scroller: Shift+Tab up the table left the focused row or link behind it
    // (4 of 26 stops wholly hidden, 5 more partly, at every width).
    const table = read('components', 'inspector', 'GeneFeatureTable.tsx');
    assert.match(table, /import \{ useHeightVariable \} from '\.\.\/\.\.\/utils\/useHeightVariable';/);
    assert.match(table, /const scrollerRef = useRef<HTMLDivElement>\(null\);\s*const theadRef = useRef<HTMLTableSectionElement>\(null\);\s*useHeightVariable\(theadRef, '--thead-height', scrollerRef\);/);
    const scroller = table.match(/<div ref=\{scrollerRef\} className="([^"]*)">/);
    assert.ok(scroller, 'the table\'s scroller carries the ref');
    assert.match(scroller[1], /\boverflow-y-auto\b/);
    const gap = scroller[1].match(/scroll-pt-\[calc\(var\(--thead-height,0px\)_\+_([\d.]+)rem\)\]/);
    assert.ok(gap, 'the scroller\'s scroll-padding-top is the measured height of the header row plus a gap');
    assert.ok(Number(gap[1]) * 16 > 4, 'the gap must clear the 4 px ring');
    assert.match(table, /<thead ref=\{theadRef\} className="sticky top-0 /);
  });

  it('knows every bar that sticks or floats over the page, so a new one is given room too', () => {
    // A second sticky or fixed bar would hide a focused control the same way. The ones that exist: the header and the gene
    // table's header row (inside its own scroller), each given room above, and three overlays that take the whole screen (the
    // export menu's click-catcher, the structure viewer's full-screen mode and the job-finished dialog).
    const KNOWN = new Map([
      [path.join('components', 'layout', 'Navbar.tsx'), 'sticky=1'],
      [path.join('components', 'inspector', 'GeneFeatureTable.tsx'), 'sticky=1'],
      [path.join('components', 'common', 'ExportButton.tsx'), 'fixed=1'],
      [path.join('components', 'structure', 'ChemicalStructureViewer.tsx'), 'fixed=1'],
      [path.join('pages', 'ProgressPage.tsx'), 'fixed=1'],
    ]);
    const found = new Map();
    for (const file of tsxFiles) {
      const source = fs.readFileSync(file, 'utf-8');
      let sticky = 0;
      let fixed = 0;
      for (const m of source.matchAll(/className=(?:"([^"]*)"|\{`([^`]*)`\})/g)) {
        const classes = m[1] ?? m[2];
        sticky += (classes.match(/(?<![\w:-])sticky(?![\w-])/g) ?? []).length;
        fixed += (classes.match(/(?<![\w:-])fixed(?![\w-])/g) ?? []).length;
      }
      if (sticky || fixed) found.set(path.relative(webSrcDir, file), [sticky && `sticky=${sticky}`, fixed && `fixed=${fixed}`].filter(Boolean).join(' '));
    }
    assert.deepStrictEqual([...found].sort(), [...KNOWN].sort(), 'a new sticky/fixed element: give a focused control room below it (scroll-padding-top on its scroller) and list it here');
  });
});

describe('The focus indicator has room at the bottom edge of the viewport and in the Progress terminal header (T173)', () => {
  const read = (...parts) => fs.readFileSync(path.join(webSrcDir, ...parts), 'utf-8');
  const code = read('index.css').replace(/\/\*[\s\S]*?\*\//g, '');
  const progress = read('pages', 'ProgressPage.tsx');
  const tokens = (classes) => classes.split(/\s+/).filter(Boolean);
  const px = (value, unit) => Number(value) * (unit === 'rem' ? 16 : 1);

  it('keeps the bottom edge of the viewport clear of the ring: scroll-padding-bottom in the root rule, larger than the ring plus a scrollbar, never turned off', () => {
    // Chrome stops scrolling a focused element as soon as its box touches the edge of the viewport, so the 4 px of its ring on that
    // side were beyond the screen (on the demo sample, 18 to 28 of about 1 500 Tab / Shift+Tab stops per width: a card, a button or a
    // field flush with the bottom). And it aligns a scroll region WITHOUT its horizontal scrollbar: with only 0.5rem a region that
    // scrolls sideways (the tables at 390 and 320 px) stopped 8 - 6 = 2 px above the edge, the cyan part of its ring off screen.
    const rule = code.match(/(?:^|\n)html\s*\{\s*scroll-padding-top:\s*calc\([^;]*\);\s*scroll-padding-bottom:\s*calc\(([\d.]+)rem \+ (\d+)px\);\s*\}/);
    assert.ok(rule, 'index.css must declare scroll-padding-bottom: calc(<gap>rem + <scrollbar>px) in the same html rule as scroll-padding-top');
    const outline = code.match(/:focus-visible\s*\{\s*outline:\s*(\d+)px solid var\(--focus-ring\);\s*outline-offset:\s*(\d+)px;/);
    assert.ok(outline, 'the global focus outline is the reference for the ring');
    const reach = Number(outline[1]) + Number(outline[2]);
    assert.ok(Number(rule[1]) * 16 > reach, `the gap (${Number(rule[1]) * 16} px) must be larger than the ${reach} px the ring reaches, or the ring is cut by the screen edge`);
    // The scrollbar term is the height the stylesheet gives every horizontal scrollbar: one number in two places.
    const scrollbar = code.match(/::-webkit-scrollbar\s*\{\s*width:\s*(\d+)px;\s*height:\s*(\d+)px;\s*\}/);
    assert.ok(scrollbar, 'index.css sizes the scrollbar of every scroller');
    assert.strictEqual(Number(rule[2]), Number(scrollbar[2]), 'the padding adds the height of the scroller\'s own horizontal scrollbar');
    // No override: the header's :has() rule and the short-window query zero the TOP only (nothing is below the page to clear).
    assert.strictEqual((code.match(/scroll-padding-bottom/g) ?? []).length, 1, 'scroll-padding-bottom is declared once, on the root');
  });

  it('lets the terminal header wrap under its title, keeps the Autoscroll label on one line and the buttons inside the panel', () => {
    // At 320 px the row did not wrap or shrink: `Autoscroll: ON` wrapped to two lines (99 x 45 px) and overlapped the 24 px copy button,
    // and both ended 3.3 and 0.3 px beyond the panel's `overflow-hidden` edge, which cut the right side of their ring.
    const at = progress.indexOf('{/* LIVE STREAMING TERMINAL CONSOLE */}');
    assert.ok(at >= 0, 'the terminal console stays in ProgressPage');
    const head = progress.slice(at).match(/<div className="(bg-slate-900 [^"]*)">\s*<div className="([^"]*)">\s*<Terminal className="([^"]*)"/);
    assert.ok(head, 'the terminal header row: a title block with the Terminal icon');
    for (const token of ['flex', 'flex-wrap', 'items-center', 'justify-between']) assert.ok(tokens(head[1]).includes(token), `terminal header: ${token}`);
    assert.ok(tokens(head[1]).some((t) => /^gap-x-/.test(t)) && tokens(head[1]).some((t) => /^gap-y-/.test(t)), 'a wrapped row names its column and row gaps');
    assert.ok(!tokens(head[1]).includes('shrink-0'), 'the wrapping row itself is never shrink-0 (T171)');
    assert.ok(tokens(head[2]).includes('min-w-0'), 'the title block shrinks to the line instead of pushing the buttons out: min-w-0');
    assert.ok(tokens(head[3]).includes('shrink-0'), 'the icon keeps its 16 px when the title wraps');
    const auto = progress.slice(at).match(/onClick=\{\(\) => setAutoScroll\(!autoScroll\)\}\s*className=\{`([^`]*)`/);
    assert.ok(auto, 'the Autoscroll toggle');
    assert.ok(tokens(auto[1]).includes('whitespace-nowrap'), 'the label never wraps to a second line (it was 99 x 45 px at 320 px)');
    const copy = progress.slice(at).match(/onClick=\{handleCopyLogs\}\s*className="([^"]*)"/);
    assert.ok(copy, 'the copy button');
    assert.ok(tokens(copy[1]).includes('p-1') && !tokens(copy[1]).some((t) => /^(?:w|h|size)-[0-4]$/.test(t)), 'the copy button stays 24 x 24 px (a 14 px icon, 4 px padding, 1 px border)');
  });

  it('draws the focus ring of a scatter point in a layer after every point, so a neighbour drawn later never covers it', () => {
    // An SVG paints in document order, and the outline of a point is painted with it: on the demo sample the ring of BGC_003 read
    // 1.7:1 (light) and 2.4:1 (dark) at the corner another point of its family covered. The ring is a two-tone SvgFocusRing in a
    // layer of its own, last in the <svg>, set by the point's own focus (only a keyboard focus), and the box outline is off.
    const scatter = fs.readFileSync(path.join(webSrcDir, 'components', 'discovery', 'ChemicalSpaceScatter.tsx'), 'utf-8');
    const ring = fs.readFileSync(path.join(webSrcDir, 'components', 'common', 'SvgFocusRing.tsx'), 'utf-8');
    const point = findOpeningTags(scatter, 'circle').find((c) => /role="button"/.test(c.attributes));
    assert.ok(point, 'a scatter point is a <circle role="button">');
    assert.match(point.attributes, /className="svg-own-focus-ring /, 'one indicator: the box outline of the point is off');
    assert.match(point.attributes, /onFocus=\{\(e\) =>\s*setFocusRing\(e\.currentTarget\.matches\(':focus-visible'\) \? \{ cx, cy, r: r \* FOCUS_SCALE \+ 5 \} : null\)\s*\}/, 'a keyboard focus only (a click focuses the point too)');
    assert.match(point.attributes, /onBlur=\{\(\) => setFocusRing\(null\)\}/);
    // the ring clears the point at its grown size: the scale of the class and the constant are one number
    const scale = scatter.match(/const FOCUS_SCALE = ([\d.]+);/);
    assert.ok(scale, 'FOCUS_SCALE');
    assert.ok(point.attributes.includes(`focus-visible:scale-[${scale[1]}]`) && point.attributes.includes(`hover:scale-[${scale[1]}]`), 'FOCUS_SCALE is the scale of the class');
    // the layer comes after the map of the points and before the end of the <svg>
    const points = scatter.indexOf('validPoints.map((b)');
    const layer = scatter.indexOf('<SvgFocusRing visible cx={focusRing.cx} cy={focusRing.cy} r={focusRing.r} />');
    assert.ok(points >= 0 && layer > points && layer < scatter.indexOf('</svg>'), 'the ring is drawn after every point');
    assert.match(scatter, /\{live && focusRing && <SvgFocusRing visible /, 'the reference instance of the export (T202) draws no ring: it is a keyboard state of the page');
    // the ring component draws that layer without waiting for a `group` focus, and stays the two-tone ring everywhere else
    assert.match(ring, /visible \? 'pointer-events-none' : 'pointer-events-none opacity-0 group-focus-visible:opacity-100'/);
    assert.match(ring, /visible = false/);
  });

});

describe('A structure drawing is an image, never markup injected into the page: nothing in the file can run script (T246)', () => {
  // The structure canvas, the molecule gallery and the hint block show SVG files of the results tree that the server embeds in the report
  // (`raichu_product_svg_content`, `hint_smiles[].svg_content`). Injected as markup (`dangerouslySetInnerHTML` until T246) a planted file ran
  // script in the page of the unauthenticated local server: measured in headless Chrome 155 on a scratch tree, `<image onerror>`,
  // `<animate onbegin>`, a `<foreignObject>` with an `<img onerror>` or an `<iframe srcdoc>`, and `onclick` / `onmouseover` on a shape all
  // ran at the three sites, its `<image href>` was fetched and its `<style>` restyled the page. Shown by `<img src={structureImageSrc(...)}>`
  // the same files ran, fetched and restyled nothing (an SVG image document runs no script). This scan keeps it so: no HTML sink anywhere in
  // the running app, a `data:image/svg+xml` URL built in `utils/structureSvg.ts` only, and each of the three drawings one <img> whose `src`
  // is that helper's, with a name (`alt`), no drag and the dark theme's inversion as a filter on the image itself.
  const SITES = {
    viewer: path.join('components', 'structure', 'ChemicalStructureViewer.tsx'),
    gallery: path.join('components', 'discovery', 'MoleculeGallery.tsx'),
    hint: path.join('components', 'structure', 'HintSmilesBlock.tsx'),
  };
  const HELPER = path.join('utils', 'structureSvg.ts');
  // Every way to turn a string into live DOM (or a document of the page's origin) that the app could reach for.
  const SINKS = [
    ['dangerouslySetInnerHTML', /\bdangerouslySetInnerHTML\b/],
    ['innerHTML', /\.innerHTML\b/],
    ['outerHTML', /\.outerHTML\b/],
    ['insertAdjacentHTML', /\binsertAdjacentHTML\b/],
    ['createContextualFragment', /\bcreateContextualFragment\b/],
    ['document.write', /\bdocument\.write(?:ln)?\b/],
    ['DOMParser', /\bDOMParser\b/],
    ['srcDoc', /\bsrcDoc\b|\bsrcdoc\b/],
    ['<iframe>', /<iframe\b/],
    ['<object>', /<object\b/],
    ['<embed>', /<embed\b/],
  ];
  const strip = (code) => code.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:])\/\/.*$/gm, '$1');
  const DARK_INVERSION = ['dark:filter', 'dark:invert', 'dark:hue-rotate-180'];

  function sources() {
    const files = {};
    for (const file of getAllFiles(webSrcDir, ['.ts', '.tsx'])) {
      const rel = path.relative(webSrcDir, file);
      if (rel.startsWith(`tests${path.sep}`)) continue;
      files[rel] = fs.readFileSync(file, 'utf-8');
    }
    return files;
  }

  function findings(files) {
    const found = [];
    let images = 0;
    for (const [rel, source] of Object.entries(files)) {
      const code = strip(source);
      for (const [name, sink] of SINKS) if (sink.test(code)) found.push(`${rel}: ${name} turns a string into the page's own DOM (an attribute of a structure drawing would run)`);
      if (rel !== HELPER && /data:image\/svg\+xml/.test(code)) found.push(`${rel}: a data:image/svg+xml URL built outside utils/structureSvg.ts (structureImageSrc encodes the whole markup)`);
      // every call of the helper is the `src` of an <img>, and every such <img> is named, not draggable and inverted in the dark theme
      for (const call of code.matchAll(/structureImageSrc\(/g)) {
        if (rel === HELPER) continue;
        if (/import\s*\{[^}]*$/.test(code.slice(0, call.index))) continue;
        const before = code.slice(Math.max(0, call.index - 40), call.index);
        if (!/<img\s+src=\{$/.test(before)) found.push(`${rel}: structureImageSrc( is used for something other than the src of an <img>`);
      }
      for (const tag of findOpeningTags(code, 'img')) {
        const src = tag.attributes.match(/^\s+src=\{structureImageSrc\((\w+)\)\}/);
        if (!src) {
          found.push(`${rel}: an <img> whose src is not structureImageSrc(<markup>) as its first attribute`);
          continue;
        }
        images += 1;
        if (!/\salt=(?:""|\{[^}]+\}|\{`[^`]+`\})/.test(tag.attributes)) found.push(`${rel}: the drawing's <img> has no alt (its accessible name, or "" inside a control that names it)`);
        if (!/\sdraggable=\{false\}/.test(tag.attributes)) found.push(`${rel}: the drawing's <img> is draggable (the injected <svg> was not)`);
        const classes = (tag.attributes.match(/\sclassName="([^"]*)"/) ?? [, ''])[1].split(/\s+/);
        if (!DARK_INVERSION.every((c) => classes.includes(c))) found.push(`${rel}: the drawing's <img> is not inverted in the dark theme (${DARK_INVERSION.join(' ')})`);
        if (classes.some((c) => /\[&[_>]svg\]/.test(c))) found.push(`${rel}: a class aims at an inline <svg> that the image does not have`);
      }
    }
    for (const [site, rel] of Object.entries(SITES)) {
      const code = strip(files[rel] ?? '');
      const drawn = findOpeningTags(code, 'img').filter((t) => /^\s+src=\{structureImageSrc\(\w+\)\}/.test(t.attributes)).length;
      if (drawn !== 1) found.push(`${site}: ${drawn} drawings shown through structureImageSrc (one <img> expected)`);
      if (!/import \{ [^}]*\bstructureImageSrc\b[^}]* \} from '\.\.\/\.\.\/utils\/structureSvg';/.test(code)) found.push(`${site}: structureImageSrc is not imported from utils/structureSvg`);
      if (/withoutAtomLinks/.test(code)) found.push(`${site}: withoutAtomLinks is gone with the injected copy it rewrote`);
    }
    if (images !== 3) found.push(`${images} structure images in the app: the structure canvas, the molecule gallery and the hint block are the three`);
    return found;
  }

  it('shows the three drawings as images through structureImageSrc, and has no HTML sink anywhere in the running app', () => {
    assert.deepStrictEqual(findings(sources()), []);
  });

  it('runs its scan over mutated sources (the scan itself)', () => {
    const base = sources();
    const mutated = (rel, from, to) => {
      assert.ok(base[rel].includes(from), `mutation anchor missing in ${rel}: ${from} (the source no longer has this shape)`);
      return findings({ ...base, [rel]: base[rel].replace(from, to) });
    };
    const some = (found, text) => assert.ok(found.some((f) => f.includes(text)), `expected a finding about "${text}", got ${JSON.stringify(found)}`);
    const VIEWER_IMG = '<img\n                src={structureImageSrc(svgContent)}';
    const GALLERY_IMG = '<img\n                        src={structureImageSrc(svgContent)}';
    const HINT_IMG = '<img\n          src={structureImageSrc(markup)}';
    // the old injection back, in each site
    some(mutated(SITES.hint, HINT_IMG, '<div dangerouslySetInnerHTML={{ __html: markup }} /><img\n          src={structureImageSrc(markup)}'), 'dangerouslySetInnerHTML');
    some(mutated(SITES.viewer, VIEWER_IMG, '<div dangerouslySetInnerHTML={{ __html: svgContent }} />'), 'dangerouslySetInnerHTML');
    some(mutated(SITES.viewer, VIEWER_IMG, '<div dangerouslySetInnerHTML={{ __html: svgContent }} />'), 'viewer: 0 drawings');
    some(mutated(SITES.gallery, GALLERY_IMG, '<div ref={(el) => { if (el) el.innerHTML = svgContent; }} /><img\n                        src={structureImageSrc(svgContent)}'), 'innerHTML');
    some(mutated(SITES.gallery, GALLERY_IMG, '<div ref={(el) => el?.insertAdjacentHTML(\'beforeend\', svgContent)} /><img\n                        src={structureImageSrc(svgContent)}'), 'insertAdjacentHTML');
    some(mutated(SITES.viewer, VIEWER_IMG, '<div ref={(el) => el?.append(document.createRange().createContextualFragment(svgContent))} /><img\n                src={structureImageSrc(svgContent)}'), 'createContextualFragment');
    some(mutated(SITES.hint, HINT_IMG, '<div ref={(el) => el?.append(new DOMParser().parseFromString(markup, \'image/svg+xml\').documentElement)} /><img\n          src={structureImageSrc(markup)}'), 'DOMParser');
    // a document of its own that runs script: <iframe srcDoc>, <object>, <embed>
    some(mutated(SITES.hint, HINT_IMG, '<iframe title="drawing" srcDoc={markup} /><img\n          src={structureImageSrc(markup)}'), 'srcDoc');
    some(mutated(SITES.viewer, VIEWER_IMG, '<object\n                data={structureImageSrc(svgContent)}'), '<object>');
    some(mutated(SITES.viewer, VIEWER_IMG, '<object\n                data={structureImageSrc(svgContent)}'), 'other than the src of an <img>');
    some(mutated(SITES.gallery, GALLERY_IMG, '<embed\n                        src={structureImageSrc(svgContent)}'), '<embed>');
    // the right element with the wrong URL
    some(mutated(SITES.gallery, 'src={structureImageSrc(svgContent)}', 'src={`data:image/svg+xml,${svgContent}`}'), 'built outside utils/structureSvg.ts');
    some(mutated(SITES.gallery, 'src={structureImageSrc(svgContent)}', 'src={`data:image/svg+xml,${svgContent}`}'), 'gallery: 0 drawings');
    some(mutated(SITES.viewer, 'src={structureImageSrc(svgContent)}', "src={URL.createObjectURL(new Blob([svgContent], { type: 'image/svg+xml' }))}"), 'not structureImageSrc');
    some(mutated(SITES.hint, 'src={structureImageSrc(markup)}', 'src={structureImageSrc(markup) + \'#x\'}'), 'not structureImageSrc');
    // the helper used for anything else
    some(mutated(SITES.viewer, 'const handleCopySmiles = () => {', 'const openDrawing = () => window.open(structureImageSrc(svgContent ?? \'\'));\n  const handleCopySmiles = () => {'), 'other than the src of an <img>');
    // a second image, or none
    some(mutated(SITES.hint, HINT_IMG, '<img src={structureImageSrc(markup)} alt="" draggable={false} className="dark:filter dark:invert dark:hue-rotate-180" />' + HINT_IMG), 'hint: 2 drawings');
    some(mutated(SITES.hint, HINT_IMG, '<img src={structureImageSrc(markup)} alt="" draggable={false} className="dark:filter dark:invert dark:hue-rotate-180" />' + HINT_IMG), '4 structure images');
    // the image's own attributes
    some(mutated(SITES.viewer, 'alt={`Predicted 2D chemical structure of ${bgcId}`}', ''), 'has no alt');
    some(mutated(SITES.gallery, '                        alt=""\n', ''), 'has no alt');
    some(mutated(SITES.hint, 'alt={hintDrawingName(group)}', 'aria-label={hintDrawingName(group)}'), 'has no alt');
    some(mutated(SITES.hint, 'draggable={false}', ''), 'draggable');
    some(mutated(SITES.gallery, 'object-contain dark:filter dark:invert dark:hue-rotate-180', 'object-contain'), 'not inverted in the dark theme');
    some(mutated(SITES.viewer, 'object-contain dark:filter dark:invert dark:hue-rotate-180', 'object-contain dark:[&_svg]:filter dark:[&_svg]:invert dark:[&_svg]:hue-rotate-180'), 'not inverted in the dark theme');
    some(mutated(SITES.viewer, 'object-contain dark:filter dark:invert dark:hue-rotate-180', 'object-contain dark:filter dark:invert dark:hue-rotate-180 dark:[&_svg]:invert'), 'aims at an inline <svg>');
    // the import, and the helper of the injected copy
    some(mutated(SITES.gallery, "import { naturalSize, structureImageSrc } from '../../utils/structureSvg';", "import { naturalSize } from '../../utils/structureSvg';\nimport { structureImageSrc } from './elsewhere';"), 'not imported from utils/structureSvg');
    some(mutated(SITES.hint, "import { drawingBox, structureImageSrc } from '../../utils/structureSvg';", "import { drawingBox, structureImageSrc, withoutAtomLinks } from '../../utils/structureSvg';"), 'withoutAtomLinks is gone');
    // any other file of the running app
    some(findings({ ...base, [path.join('utils', 'newHelper.ts')]: 'export const put = (el: HTMLElement, s: string) => { el.outerHTML = s; };' }), 'outerHTML');
    some(findings({ ...base, [path.join('utils', 'newHelper.ts')]: 'export const put = (s: string) => document.write(s);' }), 'document.write');
    // a comment that names a sink is not a sink
    assert.deepStrictEqual(findings({ ...base, [path.join('utils', 'newHelper.ts')]: '// never dangerouslySetInnerHTML or .innerHTML here\n/* nor <iframe srcDoc> */\nexport const x = 1;' }), []);
  });
});

describe('The skip link moves the focus to <main> and keeps the hash route (T179, WCAG 2.2 SC 2.4.1 Bypass Blocks)', () => {
  // The app routes by `location.hash`. A plain `<a href="#main-content">` sets the hash to "#main-content", no route matches it
  // and renderRoute() falls through to the launcher: the person who asked to skip the navigation was taken to the Home page.
  const app = fs.readFileSync(path.join(webSrcDir, 'App.tsx'), 'utf-8');
  const FALLBACK = '// Fallback: Home Page\n    return <HomePage navigate={navigate} />;\n  };';

  function skipLinkFindings(source) {
    const found = [];
    const link = source.match(/<a\b[^>]*\bclassName="skip-link"[^>]*>/);
    if (!link) return ['no skip link: keyboard users cannot bypass the header'];
    if (!/\bhref="#main-content"/.test(link[0])) found.push('the skip link must keep href="#main-content" (the id of the <main> landmark)');
    if (!/<main id="main-content" tabIndex=\{-1\}/.test(source)) found.push('<main id="main-content" tabIndex={-1}> is the skip link target and must be focusable by a script');
    const handlerName = link[0].match(/\bonClick=\{(\w+)\}/)?.[1];
    if (!handlerName) {
      found.push('the skip link has no onClick: the browser sets location.hash to "#main-content" and the app shows the launcher');
    } else {
      const definition = source.match(new RegExp(`const ${handlerName} = \\([^)]*\\)[^=]*=> \\{([\\s\\S]*?)\\n  \\};`));
      const body = definition?.[1] ?? '';
      if (!definition) found.push(`the click handler ${handlerName} is not defined as "const ${handlerName} = (event) => { ... };"`);
      else {
        if (!/\bevent\.preventDefault\(\)/.test(body)) found.push('the handler must call event.preventDefault() so the hash is not touched');
        if (!/document\.getElementById\('main-content'\)\?\.focus\(/.test(body)) found.push("the handler must focus document.getElementById('main-content')");
        if (/\blocation\b|\bhash\b|\bnavigate\(|\bsetCurrentRoute\(/.test(body)) found.push('the handler must not change the route');
      }
    }
    // The route table has no entry for the skip target, and its Home fallback (a typo in the URL shows the launcher) stays as it was.
    if (/currentRoute\b[^;\n]*main-content/.test(source)) found.push('a route for "main-content": the skip link target is an id, not a page');
    if (!source.includes(FALLBACK)) found.push('renderRoute() must still end with the Home page fallback');
    return found;
  }

  it("keeps the current route and focuses <main> when the skip link is activated: preventDefault + focus of #main-content, the route table and the Home fallback untouched", () => {
    assert.deepStrictEqual(skipLinkFindings(app), []);
  });

  it('flags a skip link that would change the route again (the scan itself)', () => {
    const mutated = (from, to) => {
      assert.ok(app.includes(from), `mutation anchor missing: ${from} (App.tsx no longer has this shape: the test above says why)`);
      return skipLinkFindings(app.replace(from, to));
    };
    const only = (findings, text) => assert.ok(findings.length === 1 && findings[0].includes(text), `expected one finding about "${text}", got ${JSON.stringify(findings)}`);
    only(mutated(' onClick={skipToMain}', ''), 'has no onClick');
    only(mutated('    event.preventDefault();\n', ''), 'event.preventDefault()');
    only(mutated("document.getElementById('main-content')?.focus();", "document.getElementById('main-content');"), 'must focus');
    only(mutated('?.focus();', "?.focus();\n    window.location.hash = '#/';"), 'must not change the route');
    only(mutated('href="#main-content"', 'href="#/bgcs"'), 'must keep href');
    only(mutated('<main id="main-content" tabIndex={-1}', '<main id="main-content"'), 'focusable by a script');
    only(mutated('return <HomePage navigate={navigate} />;\n  };', 'return null;\n  };'), 'Home page fallback');
    only(mutated("if (currentRoute === '#/help') {", "if (currentRoute === '#main-content') {"), 'a route for "main-content"');
    only(skipLinkFindings('<div />'), 'no skip link');
  });
});

describe('A gene that takes the keyboard focus outside the track\'s view is brought into it; close captain markers keep their labels apart (T184)', () => {
  // WCAG 2.2 SC 2.4.7 / 2.4.11. Tracks 1 and 2 are cut at the canvas edge (T178), so the arrow of a gene the view has left is
  // drawn nowhere: Left / Right / Home / End (T125) and Tab can put the focus on it. The pure rules are in utils/trackLayout.ts
  // (`revealGene`, `placeCaptainLabels`; web/src/tests/trackLayout.test.mjs holds their oracles); this scan pins how the canvas uses them.
  const track = fs.readFileSync(path.join(webSrcDir, 'components', 'visualizer', 'GenomicTrackCanvas.tsx'), 'utf-8');

  function panFindings(source) {
    const found = [];
    const imported = source.match(/import \{([^}]*)\} from '\.\.\/\.\.\/utils\/trackLayout';/)?.[1] ?? '';
    for (const name of ['revealGeneInCanvas', 'placeCaptainLabels']) if (!imported.includes(name)) found.push(`${name} is not imported from utils/trackLayout`);
    if (/\bkeepTextInCanvas\b/.test(source)) found.push('the captain labels no longer use keepTextInCanvas on their own: placeCaptainLabels checks the whole row');
    for (const [name, value] of [['REVEAL_MARGIN_PX', 24], ['REVEAL_REACH_PX', 10], ['CAPTAIN_LABEL_EDGE_KEEP', 60]]) {
      if (!new RegExp(`const ${name} = ${value};`).test(source)) found.push(`const ${name} = ${value}; is missing or changed`);
    }
    const start = source.indexOf('const handleGeneFocus = useCallback(');
    const body = start < 0 ? '' : source.slice(start, source.indexOf('// The gene that holds the keyboard focus, when one does', start));
    if (!body) found.push('handleGeneFocus is not a useCallback followed by keyboardFocusedGene');
    if (!/const view = viewportRef\.current;/.test(body)) found.push('handleGeneFocus must read the current view from viewportRef (it is a stable callback)');
    if (!/element\.matches\(':focus-visible'\) \? revealGeneInCanvas\(view, gene, canvasWidth, revealRoomFor\(gene\)\) : null/.test(body)) {
      found.push("only a keyboard focus (element.matches(':focus-visible')) pans the view, by revealGeneInCanvas with the room revealRoomFor gives the gene (the ring of the selected gene widens it, T181)");
    }
    // The room, in canvas px: the one place the numbers of T184 and the selected gene's ring (T181) are read.
    const room = source.slice(source.indexOf('const revealRoomFor = useCallback('), source.indexOf('const handleGeneFocus = useCallback('));
    if (!/const ringPx =\s*gene\.locus_tag === selectionRef\.current\.locusTag \? ringReachPx\(SELECTED_GENE_STROKE_PX, ARROW_TIP_MITRE\) : FOCUS_RING_HALF_WIDTH_PX;\s*const ringUnits = ringPx \/ selectionRef\.current\.pxPerUnit;/.test(room)) {
      found.push('the reach of a gene\'s ring in canvas px is its CSS px over the figure\'s scale: ringReachPx(SELECTED_GENE_STROKE_PX) for the selected gene (T181), the ring\'s half width FOCUS_RING_HALF_WIDTH_PX for any other, which sits on its arrow\'s edge (T200)');
    }
    if (!/return \{ marginPx: Math\.max\(REVEAL_MARGIN_PX, ringUnits \+ 1\), reachPx: Math\.max\(REVEAL_REACH_PX, ringUnits\) \};/.test(room)) {
      found.push('revealRoomFor returns the margin REVEAL_MARGIN_PX and the reach REVEAL_REACH_PX, each grown to what the selected gene\'s ring needs');
    }
    if (!/selectionRef\.current = \{ locusTag: selectedGene\?\.locus_tag, pxPerUnit \};/.test(source)) found.push('selectionRef must follow the selection and the scale');
    if (!/if \(next\) \{\s*popoverAfterPanRef\.current = \{ element, gene \};\s*setViewport\(next\);\s*\} else \{\s*placePopover\(element\);\s*\}/.test(body)) {
      found.push('a pan sets the view and leaves the popover to the layout effect; no pan places it at once');
    }
    if (!/viewportRef\.current = viewport;/.test(source)) found.push('viewportRef must follow the view state');
    if (!/useLayoutEffect\(\(\) => \{\s*const pending = popoverAfterPanRef\.current;\s*if \(!pending\) return;\s*popoverAfterPanRef\.current = null;\s*if \(hoveredGene\?\.locus_tag !== pending\.gene\.locus_tag\) return;\s*const toClient = svgRef\.current\?\.getScreenCTM\(\);\s*const centre = \(bpToX\(pending\.gene\.start\) \+ bpToX\(pending\.gene\.end\)\) \/ 2;\s*placePopover\(pending\.element, toClient \? toClient\.a \* centre \+ toClient\.e : undefined\);\s*\}, \[viewport, bpToX, placePopover, hoveredGene\]\);/.test(source)) {
      found.push('the popover is placed after the pan in a layout effect on the view, from the gene\'s new x in the canvas (an arrow\'s d is in a 150 ms transition, so its rectangle still reads the old place), when it is that gene\'s popover (T185)');
    }
    const code = source.replace(/^\s*\/\/.*$/gm, '');
    if ((code.match(/\brevealGeneInCanvas\(/g) ?? []).length !== 1 || /\brevealGene\(/.test(code)) {
      found.push('revealGeneInCanvas is called in one place, the keyboard focus handler (the zoom keys go through zoomKeepingGene, T185): a hover or a click never moves the view');
    }
    // The mouse paths of a gene arrow only select and hover.
    const arrow = source.slice(source.indexOf('const GeneArrow'), source.indexOf('GeneArrow.displayName'));
    if (/setViewport|revealGene/.test(arrow)) found.push('a gene arrow does not move the view');
    // The captain labels: one placement for the row, drawn from its boxes; the marker names itself in full without its label.
    const captains = source.slice(source.indexOf('const CaptainTrack'), source.indexOf('CaptainTrack.displayName'));
    if (!/const labelBoxes = placeCaptainLabels\(\s*drawn\.map\(\(d\) => \(\{ x1: d\.x1, x2: d\.x1 \+ d\.w, width: d\.labelText\.length \* metrics\.charWidth \}\)\),\s*\{ canvasWidth, margin: CANVAS_TEXT_MARGIN, edgeKeep: CAPTAIN_LABEL_EDGE_KEEP \}\s*\);/.test(captains)) {
      found.push('the captain labels come from one placeCaptainLabels call over every marker in view, the track\'s character advance (metrics.charWidth, 8 at scale 1), 4 px from the edges, 60 px edge keep');
    }
    if (!/const labelBox = labelBoxes\[i\];/.test(captains)) found.push('each label is drawn from its own box');
    if (!/<g key=\{captain\.gene_id\} role="img" aria-label=\{description\}>/.test(captains)) found.push('a captain marker is a role="img" with the aria-label that names it, so a marker left without its label still says the words');
    if (!/<title>\{description\}<\/title>/.test(captains)) found.push('the marker keeps the same words as its tooltip');
    return found;
  }

  it('pans the view to a gene the keyboard focuses outside it, never for a hover or a click, and places the popover after the pan', () => {
    assert.deepStrictEqual(panFindings(track), []);
  });

  it('flags a canvas that stops panning, pans for the mouse, or places the popover before the pan (the scan itself)', () => {
    const mutated = (from, to) => {
      assert.ok(track.includes(from), `mutation anchor missing: ${from} (GenomicTrackCanvas.tsx no longer has this shape: the test above says why)`);
      return panFindings(track.replace(from, to));
    };
    const only = (findings, text) => assert.ok(findings.length === 1 && findings[0].includes(text), `expected one finding about "${text}", got ${JSON.stringify(findings)}`);
    const reveal = 'revealGeneInCanvas(view, gene, canvasWidth, revealRoomFor(gene))';
    only(mutated(`element.matches(':focus-visible') ? ${reveal} : null`, reveal), "only a keyboard focus");
    only(mutated(reveal, 'revealGeneInCanvas(view, gene, canvasWidth, { marginPx: 0, reachPx: 0 })'), 'only a keyboard focus');
    only(mutated('marginPx: Math.max(REVEAL_MARGIN_PX, ringUnits + 1)', 'marginPx: REVEAL_MARGIN_PX'), 'revealRoomFor returns');
    only(mutated('const ringUnits = ringPx / selectionRef.current.pxPerUnit;', 'const ringUnits = ringPx;'), 'reach of a gene');
    only(mutated(': FOCUS_RING_HALF_WIDTH_PX;', ': 0;'), 'reach of a gene');
    only(mutated('ringReachPx(SELECTED_GENE_STROKE_PX, ARROW_TIP_MITRE) : FOCUS_RING_HALF_WIDTH_PX', 'FOCUS_RING_HALF_WIDTH_PX : FOCUS_RING_HALF_WIDTH_PX'), 'reach of a gene');
    only(mutated('selectionRef.current = { locusTag: selectedGene?.locus_tag, pxPerUnit };', ''), 'selectionRef');
    only(mutated('        setViewport(next);\n', ''), 'a pan sets the view');
    only(mutated('const REVEAL_MARGIN_PX = 24;', 'const REVEAL_MARGIN_PX = 0;'), 'REVEAL_MARGIN_PX');
    only(mutated('viewportRef.current = viewport;', ''), 'viewportRef must follow');
    only(mutated('    placePopover(pending.element, toClient ? toClient.a * centre + toClient.e : undefined);\n', ''), 'layout effect');
    only(mutated('placePopover(pending.element, toClient ? toClient.a * centre + toClient.e : undefined);', 'placePopover(pending.element);'), 'layout effect');
    only(mutated('const view = viewportRef.current;', 'const view = { start: 0, end: 1 };'), 'viewportRef');
    only(mutated('onMouseEnter={() => onHover(gene)}', 'onMouseEnter={() => { onHover(gene); setViewport({ start: 0, end: 1 }); }}'), 'does not move the view');
    only(mutated('const labelBox = labelBoxes[i];', 'const labelBox = null;'), 'its own box');
    only(mutated('<g key={captain.gene_id} role="img" aria-label={description}>', '<g key={captain.gene_id}>'), 'role="img"');
    only(mutated('const labelBoxes = placeCaptainLabels(', 'const labelBoxes = placeCaptainLabelsOld('), 'placeCaptainLabels call');
    only(mutated('  revealGeneInCanvas,\n', ''), 'revealGeneInCanvas is not imported');
  });
});

describe('The zoom keys keep a keyboard-focused gene in the track\'s view (T185)', () => {
  // WCAG 2.2 SC 2.4.7 / 2.4.11. `+` / `=` / `-` / `_` zoom about the midpoint of the view, which carries a gene that is off the midpoint toward an
  // end of the view, where the clip path of Tracks 1 and 2 (T178) draws nothing: with a gene focused, the focus was on an arrow that was not
  // drawn (30 of 54 states of the demo sample's nine BGCs, measured on the T184 build). The pure rule is utils/trackLayout `zoomKeepingGene`
  // (web/src/tests/trackLayout.test.mjs holds its oracle); this scan pins how the canvas uses it.
  const track = fs.readFileSync(path.join(webSrcDir, 'components', 'visualizer', 'GenomicTrackCanvas.tsx'), 'utf-8');

  function zoomFindings(source) {
    const found = [];
    const imported = source.match(/import \{([^}]*)\} from '\.\.\/\.\.\/utils\/trackLayout';/)?.[1] ?? '';
    for (const name of ['zoomKeepingGene', 'zoomView']) if (!imported.includes(name)) found.push(`${name} is not imported from utils/trackLayout`);
    const code = source.replace(/^\s*\/\/.*$/gm, '');
    if (!/const ZOOM_MIN_SPAN_BP = 1500;/.test(source)) found.push('const ZOOM_MIN_SPAN_BP = 1500; is missing or changed (the span limits of the zoom do not change)');
    const start = source.indexOf('const handleZoom = useCallback(');
    const body = start < 0 ? '' : source.slice(start, source.indexOf('const handleResetZoom', start));
    if (!body) found.push('handleZoom is not a useCallback followed by handleResetZoom');
    if (!/const limits: ZoomLimits = \{ minSpan: ZOOM_MIN_SPAN_BP, maxSpan: clusterSpan \* 4 \};/.test(body)) found.push('handleZoom keeps the span limits: ZOOM_MIN_SPAN_BP at least and four times the cluster at most');
    if (!/const focused = keyboardFocusedGene\(\);/.test(body)) found.push('handleZoom asks which gene holds the keyboard focus');
    if (!/if \(!focused\) \{\s*setViewport\(zoomView\(viewport, factor, limits\)\);\s*return;\s*\}/.test(body)) found.push('with no gene focused handleZoom zooms about the midpoint, as zoomView does, and nothing else');
    if (!/popoverAfterPanRef\.current = focused;\s*setViewport\(zoomKeepingGene\(viewport, factor, limits, focused\.gene, canvasWidth, revealRoomFor\(focused\.gene\)\)\);/.test(body)) {
      found.push('with a gene focused handleZoom keeps it in view with zoomKeepingGene and the room revealRoomFor gives (the same as the focus handler\'s) and leaves its popover to the layout effect');
    }
    if (!/\[viewport, clusterSpan, canvasWidth, keyboardFocusedGene, revealRoomFor\]\s*\);/.test(body)) found.push('handleZoom depends on the view, the cluster, the canvas, keyboardFocusedGene and revealRoomFor');
    // The zoom's arithmetic lives in one place (zoomView); the numbers of the room live in revealRoomFor.
    if (/Math\.round\(mid - /.test(code) || /viewSpan \* factor/.test(code) || /Math\.max\(1500/.test(code)) found.push('the zoom arithmetic is utils/trackLayout zoomView, not a second copy in the canvas');
    if ((code.match(/\bREVEAL_MARGIN_PX\b/g) ?? []).length !== 2 || (code.match(/\bREVEAL_REACH_PX\b/g) ?? []).length !== 2) {
      found.push('REVEAL_MARGIN_PX and REVEAL_REACH_PX are read once each, by revealRoomFor: the focus handler and the zoom keys share it');
    }
    const focusedGene = source.slice(source.indexOf('const keyboardFocusedGene = useCallback('), source.indexOf('// Reset viewport when BGC'));
    if (!/const active = document\.activeElement;\s*if \(!\(active instanceof SVGGElement\) \|\| !active\.matches\(':focus-visible'\)\) return null;\s*const gene = geneOrder\.find\(\(g\) => geneRefs\.current\.get\(g\.locus_tag\) === active\);\s*return gene \? \{ element: active, gene \} : null;\s*\}, \[geneOrder\]\);/.test(focusedGene)) {
      found.push("keyboardFocusedGene is the track's own gene arrow that is document.activeElement and matches :focus-visible, so a mouse focus never moves the view");
    }
    // The keys and the buttons all go through handleZoom, with the factors they always had.
    // (T189: which key is which action is utils/trackKeys; what each action does is still handleZoom with these factors.)
    if (!/if \(action === 'zoomIn'\) \{\s*handleZoom\(0\.75\);\s*\} else if \(action === 'zoomOut'\) \{\s*handleZoom\(1\.33\);/.test(source)) found.push('the zoom-in action zooms by 0.75 and the zoom-out action by 1.33, through handleZoom');
    if ((code.match(/onClick=\{\(\) => handleZoom\((0\.75|1\.33)\)\}/g) ?? []).length !== 2) found.push('the two zoom buttons call handleZoom(0.75) and handleZoom(1.33)');
    return found;
  }

  it('zooms with the focused gene kept in view, by the one rule the focus handler uses, and as before with none focused', () => {
    assert.deepStrictEqual(zoomFindings(track), []);
  });

  it('flags a canvas whose zoom keys forget the focused gene, copy the numbers of the room, widen the mouse path or change the zoom (the scan itself)', () => {
    const mutated = (from, to) => {
      assert.ok(track.includes(from), `mutation anchor missing: ${from} (GenomicTrackCanvas.tsx no longer has this shape: the test above says why)`);
      return zoomFindings(track.replace(from, to));
    };
    const only = (findings, text) => assert.ok(findings.length === 1 && findings[0].includes(text), `expected one finding about "${text}", got ${JSON.stringify(findings)}`);
    const keep = 'setViewport(zoomKeepingGene(viewport, factor, limits, focused.gene, canvasWidth, revealRoomFor(focused.gene)));';
    only(mutated(keep, 'setViewport(zoomView(viewport, factor, limits));'), 'zoomKeepingGene');
    only(mutated('revealRoomFor(focused.gene)', '{ marginPx: 24, reachPx: 10 }'), 'zoomKeepingGene');
    only(mutated('      popoverAfterPanRef.current = focused;\n', ''), 'zoomKeepingGene');
    only(mutated('const focused = keyboardFocusedGene();', 'const focused = null;'), 'which gene holds');
    only(mutated("setViewport(zoomView(viewport, factor, limits));\n        return;", 'setViewport({ start: viewport.start, end: viewport.end });\n        return;'), 'zoomView');
    only(mutated('minSpan: ZOOM_MIN_SPAN_BP, maxSpan: clusterSpan * 4', 'minSpan: 1000, maxSpan: clusterSpan * 4'), 'span limits');
    only(mutated('minSpan: ZOOM_MIN_SPAN_BP, maxSpan: clusterSpan * 4', 'minSpan: ZOOM_MIN_SPAN_BP, maxSpan: clusterSpan * 8'), 'span limits');
    only(mutated('const ZOOM_MIN_SPAN_BP = 1500;', 'const ZOOM_MIN_SPAN_BP = 1000;'), 'ZOOM_MIN_SPAN_BP');
    only(mutated(" || !active.matches(':focus-visible')", ''), 'keyboardFocusedGene');
    only(mutated('geneRefs.current.get(g.locus_tag) === active', 'true'), 'keyboardFocusedGene');
    only(mutated('const gene = geneOrder.find', 'const gene = bgc.genes.find'), 'keyboardFocusedGene');
    only(mutated('marginPx: Math.max(REVEAL_MARGIN_PX, ringUnits + 1), reachPx: Math.max(REVEAL_REACH_PX, ringUnits)', 'marginPx: Math.max(REVEAL_MARGIN_PX, ringUnits + 1), reachPx: Math.max(REVEAL_REACH_PX, ringUnits) + REVEAL_REACH_PX'), 'read once each');
    only(mutated('handleZoom(0.75);\n      } else if', 'handleZoom(0.5);\n      } else if'), 'through handleZoom');
    only(mutated('onClick={() => handleZoom(1.33)}', 'onClick={() => undefined}'), 'zoom buttons');
    only(mutated('[viewport, clusterSpan, canvasWidth, keyboardFocusedGene, revealRoomFor]', '[viewport, clusterSpan]'), 'depends on');
    only(mutated('  zoomKeepingGene,\n', ''), 'zoomKeepingGene is not imported');
    only(zoomFindings(track.replace('const newStart', 'x') + '\n const mid = 1; Math.round(mid - newSpan / 2);'), 'second copy');
  });
});

describe("The genomic track's key handler is scoped to the track's card and leaves Space, Enter and the browser's own shortcuts alone (T189, T206)", () => {
  // WCAG 2.2 SC 2.1.1 (Keyboard) and SC 2.1.4 (Character Key Shortcuts). The track keeps ONE window keydown listener, but it decides
  // nothing about a key itself: utils/trackKeys `trackKeyAction` does (web/src/tests/trackKeys.test.mjs holds its oracle and its
  // mutants). Before T189 the listener read every key anywhere on the BGC page: Space reset the track instead of activating the
  // focused button (an inspector tab did not select; Enter did), and Ctrl / Cmd + `=` (the browser's page zoom) zoomed the track.
  // Until T206 it also acted with nothing focused, which SC 2.1.4 does not allow (a character key is active only while its component
  // has the focus), and a click on the canvas did not leave the focus on the body as T189 assumed: the nearest focusable ancestor
  // of the canvas was <main tabIndex={-1}> (the skip link's target, T179), outside the card, where the keys did nothing. The card
  // now takes the focus itself (`tabIndex={-1}`, no indicator: it is no control). This scan pins how the canvas calls the rule.
  const read = (...parts) => fs.readFileSync(path.join(webSrcDir, ...parts), 'utf-8');
  const track = read('components', 'visualizer', 'GenomicTrackCanvas.tsx');
  const TRACK_FILE = path.join('components', 'visualizer', 'GenomicTrackCanvas.tsx');
  const KEY_LISTENER = /\b(?:window|document)\.addEventListener\(\s*['"`](?:keydown|keyup|keypress)['"`]/g;

  function handlerFindings(source) {
    const found = [];
    const imported = source.match(/import \{([^}]*)\} from '\.\.\/\.\.\/utils\/trackKeys';/)?.[1] ?? '';
    for (const name of ['keyTargetOf', 'trackKeyAction']) if (!imported.includes(name)) found.push(`${name} is not imported from utils/trackKeys`);
    const code = source.replace(/^\s*\/\/.*$/gm, '');
    if ((code.match(KEY_LISTENER) ?? []).length !== 1 || (code.match(/window\.addEventListener\('keydown', handleKeyDown\);/g) ?? []).length !== 1) {
      found.push("the track keeps exactly one window key listener, window.addEventListener('keydown', handleKeyDown)");
    }
    if ((code.match(/window\.removeEventListener\('keydown', handleKeyDown\);/g) ?? []).length !== 1) found.push('the listener is removed on unmount');
    const start = code.indexOf('const handleKeyDown = (e: KeyboardEvent) => {');
    const end = code.indexOf("window.addEventListener('keydown', handleKeyDown);");
    const body = start < 0 || end < start ? '' : code.slice(start, end);
    if (!body) {
      found.push('the window key handler is `const handleKeyDown = (e: KeyboardEvent) => {` followed by the listener');
      return found;
    }
    const call = body.match(/const action = trackKeyAction\(\{([\s\S]*?)\}\);/)?.[1] ?? '';
    if (!call) {
      found.push('the handler asks `const action = trackKeyAction({ ... })` what the key means and nothing else decides');
      return found;
    }
    for (const part of ['key: e.key,', 'ctrlKey: e.ctrlKey,', 'metaKey: e.metaKey,', 'altKey: e.altKey,', 'isComposing: e.isComposing,', 'defaultPrevented: e.defaultPrevented,']) {
      if (!call.includes(part)) found.push(`the call passes \`${part}\` (Ctrl, Meta and Alt keys are the browser's, an input method's and an already handled key are left)`);
    }
    if (!call.includes('target: keyTargetOf(e.target, containerRef.current),')) found.push("the call passes `target: keyTargetOf(e.target, containerRef.current)`: the shortcuts are scoped to the track's card (SC 2.1.4)");
    // Nothing but the call reads the key: no second `e.key`, no `e.code` / `e.keyCode` / `e.which`, no key literal.
    if ((body.match(/\be\.(?:key|code|keyCode|which|charCode)\b/g) ?? []).length !== 1) found.push('the handler reads the event\'s key in one place only: `key: e.key` inside the trackKeyAction call');
    if (/e\.target instanceof|\.matches\(|\.closest\(|tagName|isContentEditable/.test(body.replace(call, ''))) found.push('where a key was pressed is utils/trackKeys keyTargetOf, not a second check in the handler');
    if (/preventDefault|stopPropagation|stopImmediatePropagation/.test(body)) found.push('the handler never prevents the default of a key (Space scrolls, a control activates) nor stops its propagation');
    const dispatch = body.slice(body.indexOf(call) + call.length);
    if (!/if \(action === 'zoomIn'\) \{\s*handleZoom\(0\.75\);\s*\} else if \(action === 'zoomOut'\) \{\s*handleZoom\(1\.33\);\s*\} else if \(action === 'reset'\) \{\s*handleResetZoom\(\);\s*\} else if \(action === 'prev'\) \{\s*onPrevBgc\?\.\(\);\s*\} else if \(action === 'next'\) \{\s*onNextBgc\?\.\(\);\s*\}/.test(dispatch)) {
      found.push('each action does one thing: zoomIn handleZoom(0.75), zoomOut handleZoom(1.33), reset handleResetZoom(), prev onPrevBgc, next onNextBgc');
    }
    const cardTag = code.match(/<div\s+ref=\{containerRef\}[^>]*>/)?.[0] ?? '';
    if (!cardTag) found.push('the track\'s card carries `ref={containerRef}`, the scope the handler asks about');
    else {
      // T206: a click on the canvas (no focusable element) focuses the nearest focusable ancestor; that must be the card.
      if (!/\btabIndex=\{-1\}/.test(cardTag)) found.push('the card takes the focus when it is clicked and is no tab stop: `tabIndex={-1}` (else a click on the canvas focuses <main>, outside the card, and the keys do nothing)');
      if (!/className="[^"]*(?:^|\s)focus:outline-none(?:\s|")/.test(cardTag)) found.push('the card draws no focus indicator of its own: `focus:outline-none` (it is no control, nothing to operate: the <main> precedent, T155)');
      if (/\bfocus(?:-visible)?:ring-/.test(cardTag)) found.push('the card draws no ring: it takes the focus from a click and operates nothing');
    }
    // The words: Space is no longer how the track resets.
    if (!/title="Reset Zoom \(0\)"/.test(code)) found.push('the reset button says `Reset Zoom (0)`: the key that resets is 0');
    if (/Reset Zoom \(Space\)|Space Reset|Space reset/.test(code)) found.push('no text says Space resets the track');
    if (!/\n\s*0 Reset\n/.test(code)) found.push('the shortcut chip says `0 Reset`');
    if (!/<span>Active only while the focus is in this track: click it or Tab in\.<\/span>/.test(code)) found.push('the shortcut line says where the shortcuts act: only while the focus is in the track (T206)');
    if (/Active with focus here|or on the page|on the page itself|nothing (?:is )?focused/i.test(code.replace(/\{\/\*[\s\S]*?\*\/\}/g, ''))) found.push('no text says the shortcuts act with nothing focused or on the page: they do not (SC 2.1.4)');
    return found;
  }

  // Every global key listener of the app: the track's is the only one, so every other component keeps its keys on its own elements.
  function listenerFindings(sources) {
    const found = [];
    for (const [rel, text] of sources) {
      const code = text.replace(/^\s*\/\/.*$/gm, '');
      const count = (code.match(KEY_LISTENER) ?? []).length;
      if (count > 0 && rel !== TRACK_FILE) found.push(`${rel} registers a window / document key listener: a page-wide key must go through utils/trackKeys (SC 2.1.4) or live on its own element`);
    }
    return found;
  }
  const appSources = () => getAllFiles(webSrcDir, ['.ts', '.tsx']).map((file) => [path.relative(webSrcDir, file), fs.readFileSync(file, 'utf-8')]);

  it('asks utils/trackKeys what a key means, passes the modifiers and the card, and does nothing else with the key', () => {
    assert.deepStrictEqual(handlerFindings(track), []);
  });

  it('is the only component of the app with a window or document key listener', () => {
    const sources = appSources();
    assert.ok(sources.length > 60, 'the scan must see the whole app');
    assert.deepStrictEqual(listenerFindings(sources), []);
    // The one listener belongs to the track.
    const holders = sources.filter(([, text]) => (text.replace(/^\s*\/\/.*$/gm, '').match(KEY_LISTENER) ?? []).length > 0).map(([rel]) => rel);
    assert.deepStrictEqual(holders, [TRACK_FILE]);
  });

  it('keeps the gene arrow\'s own keys: it stops Left / Right / Home / End and Enter / Space from reaching the window', () => {
    // The window handler reads Left / Right as previous / next BGC; a focused gene moves along the cluster with them instead (T125),
    // and `+ - 0` are left to reach the handler, which keeps the gene in view (T185).
    assert.match(track, /const GENE_KEYS = \['ArrowLeft', 'ArrowRight', 'Home', 'End'\];/);
    assert.match(track, /if \(e\.key === 'Enter' \|\| e\.key === ' '\) \{\s*e\.preventDefault\(\);\s*e\.stopPropagation\(\);\s*onSelect\(gene\);/);
  });

  it('flags a handler that reads a bare key, ignores a modifier, loses the card scope, prevents a default or says Space resets (the scan itself)', () => {
    const mutated = (from, to) => {
      assert.ok(track.includes(from), `mutation anchor missing: ${from} (GenomicTrackCanvas.tsx no longer has this shape: the test above says why)`);
      return handlerFindings(track.replace(from, to));
    };
    const only = (findings, text) => assert.ok(findings.length === 1 && findings[0].includes(text), `expected one finding about "${text}", got ${JSON.stringify(findings)}`);
    only(mutated('ctrlKey: e.ctrlKey,', 'ctrlKey: false,'), 'ctrlKey: e.ctrlKey');
    only(mutated('metaKey: e.metaKey,', 'metaKey: false,'), 'metaKey: e.metaKey');
    only(mutated('altKey: e.altKey,', ''), 'altKey: e.altKey');
    only(mutated('isComposing: e.isComposing,', ''), 'isComposing');
    only(mutated('defaultPrevented: e.defaultPrevented,', ''), 'defaultPrevented');
    only(mutated('target: keyTargetOf(e.target, containerRef.current),', 'target: keyTargetOf(e.target, null),'), 'keyTargetOf(e.target, containerRef.current)');
    only(mutated('target: keyTargetOf(e.target, containerRef.current),', "target: { inTrackCard: true, tag: '', role: null, editable: false },"), 'keyTargetOf(e.target, containerRef.current)');
    only(mutated('const action = trackKeyAction({', 'const action = trackKeyActionOld({'), 'trackKeyAction({ ... })');
    only(mutated("import { keyTargetOf, trackKeyAction } from '../../utils/trackKeys';", "import { trackKeyAction } from '../../utils/trackKeys';"), 'keyTargetOf is not imported');
    only(mutated("      if (action === 'zoomIn') {", "      if (e.key === ' ') {\n        handleResetZoom();\n      } else if (action === 'zoomIn') {"), 'one place only');
    only(mutated("      if (action === 'zoomIn') {", "      e.preventDefault();\n      if (action === 'zoomIn') {"), 'never prevents the default');
    only(mutated("      if (action === 'zoomIn') {", "      e.stopPropagation();\n      if (action === 'zoomIn') {"), 'never prevents the default');
    only(mutated("      if (action === 'zoomIn') {", "      if (e.target instanceof HTMLInputElement) return;\n      if (action === 'zoomIn') {"), 'keyTargetOf, not a second check');
    only(mutated('onNextBgc?.();', 'onPrevBgc?.();'), 'each action does one thing');
    only(mutated("} else if (action === 'reset') {\n        handleResetZoom();", "} else if (action === 'reset') {\n        handleZoom(0.5);"), 'each action does one thing');
    only(mutated('title="Reset Zoom (0)"', 'title="Reset Zoom"'), 'Reset Zoom (0)');
    // The old title names Space AND lacks the 0: both findings.
    const spaceTitle = mutated('title="Reset Zoom (0)"', 'title="Reset Zoom (Space)"');
    assert.ok(spaceTitle.length === 2 && spaceTitle[0].startsWith('the reset button says') && spaceTitle[1].startsWith('no text says Space resets'), JSON.stringify(spaceTitle));
    only(mutated('            0 Reset\n', '            Reset\n'), '0 Reset');
    const spaceChip = mutated('            0 Reset\n', '            Space Reset\n');
    assert.ok(spaceChip.length === 2 && spaceChip[0].startsWith('no text says Space resets') && spaceChip[1].includes('0 Reset'), JSON.stringify(spaceChip));
    only(mutated('<span>Active only while the focus is in this track: click it or Tab in.</span>', ''), 'where the shortcuts act');
    // The T189 sentence is both missing the new one and a statement that is no longer true.
    const oldLine = mutated('<span>Active only while the focus is in this track: click it or Tab in.</span>', '<span>Active with focus here or on the page.</span>');
    assert.ok(oldLine.length === 2 && oldLine[0].includes('where the shortcuts act') && oldLine[1].includes('with nothing focused or on the page'), JSON.stringify(oldLine));
    // T206: the card takes the focus by itself and shows nothing for it.
    only(mutated('      tabIndex={-1}\n      className="rounded-2xl', '      className="rounded-2xl'), 'tabIndex={-1}');
    only(mutated('      tabIndex={-1}\n      className="rounded-2xl', '      tabIndex={0}\n      className="rounded-2xl'), 'tabIndex={-1}');
    only(mutated(' select-none focus:outline-none"', ' select-none"'), 'focus:outline-none');
    only(mutated(' select-none focus:outline-none"', ' select-none focus-visible:outline-none"'), 'focus:outline-none');
    only(mutated(' select-none focus:outline-none"', ' select-none focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700"'), 'draws no ring');
    only(mutated('ref={containerRef}', 'ref={cardRef}'), 'ref={containerRef}');
    only(mutated("window.addEventListener('keydown', handleKeyDown);", "window.addEventListener('keydown', handleKeyDown);\n    window.addEventListener('keyup', () => undefined);"), 'exactly one window key listener');
    only(mutated("window.removeEventListener('keydown', handleKeyDown);", ''), 'removed on unmount');
    // A second page-wide listener elsewhere in the app.
    const sources = appSources();
    assert.deepStrictEqual(listenerFindings(sources), []);
    const other = sources.findIndex(([rel]) => rel === path.join('components', 'network', 'GcfNetworkGraph.tsx'));
    assert.ok(other >= 0);
    for (const spelling of ["window.addEventListener('keydown', onKey);", 'document.addEventListener("keyup", onKey);', 'window.addEventListener(`keypress`, onKey);']) {
      const copy = sources.map((entry, i) => (i === other ? [entry[0], `${entry[1]}\n${spelling}\n`] : entry));
      const findings = listenerFindings(copy);
      assert.ok(findings.length === 1 && findings[0].includes('GcfNetworkGraph.tsx registers a window / document key listener'), `${spelling}: ${JSON.stringify(findings)}`);
    }
  });
});

describe('Anchor-only evidence, tool scores and the GCF network are labelled and operable truthfully (T125)', () => {
  const read = (...parts) => fs.readFileSync(path.join(webSrcDir, ...parts), 'utf-8');
  const track = read('components', 'visualizer', 'GenomicTrackCanvas.tsx');
  const matrix = read('components', 'inspector', 'ToolConsensusMatrix.tsx');
  const badge = read('components', 'common', 'ConsensusBadge.tsx');
  const note = read('components', 'common', 'AnchorOnlyNote.tsx');
  const ring = read('components', 'common', 'SvgFocusRing.tsx');
  const grid = read('components', 'explorer', 'BgcDataGrid.tsx');
  const topHits = read('components', 'dashboard', 'TopHitsTable.tsx');
  const network = read('components', 'network', 'GcfNetworkGraph.tsx');
  const css = read('index.css');
  const tsxFiles = getAllFiles(webSrcDir, ['.tsx']);

  // ---- (30) every drawn click target is keyboard-operable ------------------------------------------------

  it('gives every SVG shape with an onClick a role, a tab stop, a key handler and a name', () => {
    // A <g onClick> is invisible to the keyboard and to a screen reader unless it says what it is. The one
    // exception is a shape that is decorative because a real button does the same: the donut arcs of the class
    // chart, whose legend buttons call the same onSelectClass.
    const DECORATIVE = new Set([path.join('components', 'dashboard', 'ClassDistribution.tsx')]);
    const violations = [];
    let checked = 0;
    for (const file of tsxFiles) {
      const content = fs.readFileSync(file, 'utf-8');
      const rel = path.relative(webSrcDir, file);
      for (const tag of ['g', 'circle', 'rect', 'path', 'polygon', 'polyline', 'ellipse', 'line', 'text', 'image', 'use']) {
        for (const el of findOpeningTags(content, tag)) {
          if (!/\bonClick\s*=/.test(el.attributes)) continue;
          checked += 1;
          const hidden = /\baria-hidden\s*=\s*["']true["']/.test(el.attributes);
          const operable =
            /\brole\s*=\s*["']button["']/.test(el.attributes) &&
            /\btabIndex\s*=/.test(el.attributes) &&
            /\bonKeyDown\s*=/.test(el.attributes) &&
            /\baria-label\s*=/.test(el.attributes);
          if (operable || (hidden && DECORATIVE.has(rel))) continue;
          violations.push({ file: rel, tag: el.fullTag.replace(/\s+/g, ' ').slice(0, 110) });
        }
      }
    }
    assert.ok(checked >= 4, `the scan must find the SVG click targets (found ${checked})`);
    assert.deepStrictEqual(violations, []);
  });

  it('makes each GCF node a roving-tabindex button with a name, a hit target and a focus ring', () => {
    const node = findOpeningTags(network, 'g').find((g) => /role="button"/.test(g.attributes));
    assert.ok(node, 'a GCF node must be a <g role="button">');
    assert.match(node.attributes, /tabIndex=\{node\.id === tabStopId \? 0 : -1\}/, 'one tab stop (roving tabindex)');
    assert.match(node.attributes, /aria-label=\{`\$\{node\.id\}, \$\{node\.cluster_class\}, \$\{node\.gcf_id\}/, 'named by BGC id, class and GCF');
    assert.match(node.attributes, /aria-expanded=\{isSelected\}/);
    assert.match(node.attributes, /aria-controls=\{isSelected \? 'gcf-node-details' : undefined\}/);
    assert.match(node.attributes, /onKeyDown=\{\(e\) => handleNodeKeyDown\(e, node\)\}/);
    assert.match(node.attributes, /onFocus=/);
    assert.match(node.attributes, /onBlur=/);
    assert.match(node.attributes, /className="cursor-pointer svg-own-focus-ring"/, 'no `group`: the ring is a layer after the nodes (T199), not inside the node');
    // The invisible hit circle: 24 CSS px across at any zoom (12.5 px radius divided by the measured scale).
    assert.match(network, /const hitRadius = Math\.min\(48, Math\.max\(r \+ 2, 12\.5 \/ pxPerUnit\)\)/);
    assert.match(network, /<circle cx=\{node\.x\} cy=\{node\.y\} r=\{hitRadius\} fill="transparent" \/>/);
    assert.match(network, /const pxPerUnit = useSvgPxPerUnit\(svgRef, \[hasDrawing, isLoading, zoomLevel\]\);/, 'the pixel scale is measured (utils/useSvgPxPerUnit), not assumed');
    assert.match(read('utils', 'useSvgPxPerUnit.ts'), /getScreenCTM\(\)\?\.a/);
    assert.match(read('utils', 'useSvgPxPerUnit.ts'), /new ResizeObserver\(measure\)/);
    assert.match(network, /\{live && ringNode && <SvgFocusRing visible cx=\{ringNode\.x\} cy=\{ringNode\.y\} r=\{ringRadiusOf\(ringNode\)\} \/>\}/, 'the ring of the focused node is one layer, after the nodes (T199), and the reference instance of the export draws none (T202)');
    // A focused node shows what a hovered one shows.
    assert.match(network, /focusedNode\?\.id === node\.id/);
    assert.match(network, /focusedNode\?\.gcf_id/);
  });

  it('handles Enter, Space, Escape, the arrows, Home and End on a node, and returns the focus on close', () => {
    const handler = network.slice(network.indexOf('const handleNodeKeyDown'), network.indexOf('const baseWidth'));
    assert.match(handler, /e\.key === 'Enter' \|\| e\.key === ' '/);
    assert.match(handler, /e\.key === 'Escape'/);
    assert.match(handler, /GRAPH_NAVIGATION_KEYS\.includes\(e\.key\)/);
    assert.match(handler, /nextNodeId\(filteredNodes, node\.id, e\.key\)/);
    assert.match(handler, /e\.preventDefault\(\)/);
    for (const key of ['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'Home', 'End']) {
      assert.ok(GRAPH_NAVIGATION_KEYS.includes(key), `${key} must move between nodes`);
    }
    // The panel is a named region that takes Escape and hands the focus back to what opened it.
    const drawer = findOpeningTags(network, 'div').find((d) => /id="gcf-node-details"/.test(d.attributes));
    assert.ok(drawer, 'the details panel must carry the id the nodes point to');
    assert.match(drawer.attributes, /role="region"/);
    assert.match(drawer.attributes, /aria-label=\{`Details of \$\{selectedNode\.id\}`\}/);
    assert.match(drawer.attributes, /tabIndex=\{-1\}/);
    assert.match(drawer.attributes, /e\.key === 'Escape'[\s\S]*closeDetails\(true\)/);
    assert.match(network, /openerRef\.current = opener;/);
    assert.match(network, /if \(restoreFocus\) target\?\.focus\(\);/);
    const close = findOpeningTags(network, 'button').find((b) => /aria-label="Close details"/.test(b.attributes));
    assert.match(close.attributes, /onClick=\{\(\) => closeDetails\(true\)\}/);
  });

  it('keeps the family circles decorative and offers the nodes as a list, so no pointer is needed', () => {
    const familyCircle = findOpeningTags(network, 'circle').find((c) => /setHoveredGcfId\(cluster\.gcf_id\)/.test(c.attributes));
    assert.ok(familyCircle, 'the family circle must exist');
    assert.match(familyCircle.attributes, /aria-hidden="true"/);
    assert.match(network, /<details\s+open=\{listOpen\}/);
    assert.match(network, /<summary className="[^"]*focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400/);
    const listButton = findOpeningTags(network, 'button').find((b) => /show details/.test(b.attributes));
    assert.ok(listButton, 'every node must be reachable as a button in the list');
    assert.match(listButton.attributes, /type="button"/);
    assert.match(listButton.attributes, /openDetails\(node, e\.currentTarget, true\)/);
    assert.match(network, /nodeFamilies\.map\(\(\[gcfId, members\]\)/);
    // The keyboard help the svg is described by.
    assert.match(network, /id="gcf-network-keyboard-help"/);
    const svg = findOpeningTags(network, 'svg')[0];
    assert.match(svg.attributes, /role="group"/);
    assert.match(svg.attributes, /aria-label=\{`GCF network:/);
    assert.match(svg.attributes, /aria-describedby="gcf-network-keyboard-help"/);
  });

  /**
   * What the ring component and its stroke table must look like (T200): the three strokes painted in order, keyline under neutral under focus, from
   * `FOCUS_RING_STROKES` (utils/selectedStroke), one shape per stroke whichever geometry the caller gives (a path or a circle), every width in CSS px
   * at any zoom, every tone a class with its `dark:` pair. `strokes` is the source of utils/selectedStroke.ts.
   */
  function ringStrokeFindings(component, strokes) {
    const found = [];
    if (!/import \{ FOCUS_RING_STROKES \} from '\.\.\/\.\.\/utils\/selectedStroke';/.test(component)) found.push('the component imports FOCUS_RING_STROKES from utils/selectedStroke');
    if (!/FOCUS_RING_STROKES\.map\(\(\{ width, className \}\) =>/.test(component)) found.push('the component paints every entry of FOCUS_RING_STROKES, in the table\'s order (the first is the bottom stroke)');
    if (!/<path key=\{className\} d=\{d\} \{\.\.\.common\} strokeWidth=\{width\} className=\{className\} \/>/.test(component)) found.push('a path ring draws each stroke with its table width and class');
    if (!/<circle key=\{className\} cx=\{cx\} cy=\{cy\} r=\{r\} \{\.\.\.common\} strokeWidth=\{width\} className=\{className\} \/>/.test(component)) found.push('a circle ring draws each stroke with its table width and class');
    if (/className="stroke-|strokeWidth=\{\d|\bstroke="/.test(component)) found.push('no tone or width is spelled in the component: FOCUS_RING_STROKES has them (a hex or a typed width has no dark: pair, no single source)');
    if (!/vectorEffect: 'non-scaling-stroke' as const/.test(component)) found.push('the strokes keep their width in CSS px at any zoom (vector-effect: non-scaling-stroke)');
    if (!/fill: 'none'/.test(component) || !/strokeLinejoin: 'round' as const/.test(component)) found.push('the strokes are unfilled with round joins');
    const table = /export const FOCUS_RING_STROKES = \[([\s\S]*?)\] as const;/.exec(strokes)?.[1] ?? '';
    const rows = [...table.matchAll(/\{ name: '(\w+)', width: ([^,]+), className: '([^']+)' \}/g)].map((m) => ({ name: m[1], width: m[2].trim(), className: m[3] }));
    const expected = [
      { name: 'keyline', width: 'FOCUS_RING_NEUTRAL_PX + 2 * FOCUS_RING_KEYLINE_PX', className: 'stroke-white dark:stroke-dark-950' },
      { name: 'neutral', width: 'FOCUS_RING_NEUTRAL_PX', className: 'stroke-slate-900 dark:stroke-white' },
      { name: 'focus', width: 'FOCUS_RING_COLOUR_PX', className: 'stroke-focus dark:stroke-focus-dark' },
    ];
    if (JSON.stringify(rows) !== JSON.stringify(expected)) {
      found.push(`FOCUS_RING_STROKES is the keyline (canvas colour, ${expected[0].width}), then the neutral stroke, then the focus stroke, widths from the constants and a dark: pair each; read ${JSON.stringify(rows)}`);
    }
    return found;
  }

  it('draws the SVG focus ring in three strokes for both themes, only while :focus-visible, with no box outline on top (T125, T200)', () => {
    assert.match(ring, /group-focus-visible:opacity-100/);
    // The keyline, the neutral stroke and the focus stroke, in this order, each a path and a circle alike, from one table.
    assert.deepStrictEqual(ringStrokeFindings(ring, read('utils', 'selectedStroke.ts')), []);
    assert.match(ring, /aria-hidden="true"/);
    assert.match(css, /\.svg-own-focus-ring:focus-visible\s*\{\s*outline:\s*none;\s*\}/);
    // A focusable SVG shape whose ring something drawn after it can cover draws it in a layer after every shape, `visible`, and its
    // <g> is no `group` (the box outline is off: the layer ring is the one indicator): a gene arrow, which a neighbour abuts (T186),
    // and a GCF node, which a later node's active-family glow and the labels cover (T199).
    assert.match(network, /className="cursor-pointer svg-own-focus-ring"/, 'GcfNetworkGraph');
    assert.match(network, /<SvgFocusRing visible /, 'GcfNetworkGraph');
    assert.match(track, /className="cursor-pointer svg-own-focus-ring"/, 'GenomicTrackCanvas');
    assert.match(track, /<SvgFocusRing visible d=\{ringPath\} \/>/, 'GenomicTrackCanvas');
  });

  it('fails a ring without its keyline, with the strokes out of order, a typed width, a tone with no dark: pair, or a width that scales with the figure (the scan itself, T200)', () => {
    const strokes = read('utils', 'selectedStroke.ts');
    const mutatedTable = (from, to) => {
      assert.ok(strokes.includes(from), `mutation anchor missing: ${from}`);
      return ringStrokeFindings(ring, strokes.replace(from, to));
    };
    const mutatedRing = (from, to) => {
      assert.ok(ring.includes(from), `mutation anchor missing: ${from}`);
      return ringStrokeFindings(ring.replace(from, to), strokes);
    };
    const only = (findings, text) => assert.ok(findings.some((f) => f.includes(text)), `expected a finding about "${text}", got ${JSON.stringify(findings)}`);
    const keyline = "  { name: 'keyline', width: FOCUS_RING_NEUTRAL_PX + 2 * FOCUS_RING_KEYLINE_PX, className: 'stroke-white dark:stroke-dark-950' },\n";
    const neutral = "  { name: 'neutral', width: FOCUS_RING_NEUTRAL_PX, className: 'stroke-slate-900 dark:stroke-white' },\n";
    only(mutatedTable(keyline, ''), 'FOCUS_RING_STROKES is the keyline');
    only(mutatedTable(keyline + neutral, neutral + keyline), 'FOCUS_RING_STROKES is the keyline');
    only(mutatedTable('width: FOCUS_RING_NEUTRAL_PX + 2 * FOCUS_RING_KEYLINE_PX', 'width: 9'), 'FOCUS_RING_STROKES is the keyline');
    only(mutatedTable("className: 'stroke-white dark:stroke-dark-950'", "className: 'stroke-white'"), 'FOCUS_RING_STROKES is the keyline');
    only(mutatedTable("className: 'stroke-white dark:stroke-dark-950'", "className: 'stroke-white dark:stroke-dark-900'"), 'FOCUS_RING_STROKES is the keyline');
    only(mutatedTable("className: 'stroke-slate-900 dark:stroke-white'", "className: 'stroke-slate-900 dark:stroke-slate-100'"), 'FOCUS_RING_STROKES is the keyline');
    only(mutatedTable("className: 'stroke-focus dark:stroke-focus-dark'", "className: 'stroke-cyan-500 dark:stroke-cyan-500'"), 'FOCUS_RING_STROKES is the keyline');
    only(mutatedTable('{ name: \'focus\', width: FOCUS_RING_COLOUR_PX,', '{ name: \'focus\', width: 2.5,'), 'FOCUS_RING_STROKES is the keyline');
    only(mutatedRing("vectorEffect: 'non-scaling-stroke' as const", "vectorEffect: undefined as undefined"), 'CSS px at any zoom');
    only(mutatedRing('strokeWidth={width} className={className} />\n        ) : (', 'strokeWidth={5} className={className} />\n        ) : ('), 'no tone or width is spelled');
    only(mutatedRing('FOCUS_RING_STROKES.map(({ width, className }) =>', 'FOCUS_RING_STROKES.slice(1).map(({ width, className }) =>'), 'paints every entry');
    only(mutatedRing("import { FOCUS_RING_STROKES } from", "import { FOCUS_RING_COLOUR_PX as FOCUS_RING_STROKES } from"), 'imports FOCUS_RING_STROKES');
    only(mutatedRing('<circle key={className}', '<circle'), 'a circle ring draws each stroke');
  });

  it('moves between nodes with the arrows without wrapping, and Home / End go to the ends', () => {
    // Verification-only coordinates (never rendered): a plus-shaped layout and one far node.
    const nodes = [
      { id: 'centre', x: 100, y: 100 },
      { id: 'east', x: 160, y: 104 },
      { id: 'west', x: 40, y: 98 },
      { id: 'north', x: 102, y: 40 },
      { id: 'south', x: 98, y: 165 },
      { id: 'far-east', x: 400, y: 100 },
    ];
    assert.strictEqual(nextNodeId(nodes, 'centre', 'ArrowRight'), 'east');
    assert.strictEqual(nextNodeId(nodes, 'east', 'ArrowRight'), 'far-east');
    assert.strictEqual(nextNodeId(nodes, 'far-east', 'ArrowRight'), null, 'no wrap-around');
    assert.strictEqual(nextNodeId(nodes, 'centre', 'ArrowLeft'), 'west');
    assert.strictEqual(nextNodeId(nodes, 'centre', 'ArrowUp'), 'north');
    assert.strictEqual(nextNodeId(nodes, 'centre', 'ArrowDown'), 'south');
    assert.strictEqual(nextNodeId(nodes, 'west', 'ArrowLeft'), null);
    // Nothing in the cone: the nearest node on that side, a sideways offset counting double.
    const sparse = [
      { id: 'a', x: 0, y: 0 },
      { id: 'b', x: 10, y: 100 },
      { id: 'c', x: 90, y: 60 },
    ];
    assert.strictEqual(nextNodeId(sparse, 'a', 'ArrowRight'), 'c');
    assert.strictEqual(nextNodeId(nodes, 'centre', 'Home'), null, 'Home on the first node stays');
    assert.strictEqual(nextNodeId(nodes, 'east', 'Home'), 'centre');
    assert.strictEqual(nextNodeId(nodes, 'east', 'End'), 'far-east');
    assert.strictEqual(nextNodeId(nodes, 'far-east', 'End'), null);
    assert.strictEqual(nextNodeId(nodes, 'gone', 'ArrowRight'), 'centre', 'an unknown node falls back to the first');
    assert.strictEqual(nextNodeId(nodes, 'centre', 'Tab'), null, 'only the movement keys are handled');
    assert.strictEqual(nextNodeId([], 'centre', 'ArrowRight'), null);
  });

  it('makes each gene arrow of the visualizer a roving-tabindex button that keeps Left / Right for itself', () => {
    const arrow = findOpeningTags(track, 'g').find((g) => /role="button"/.test(g.attributes));
    assert.ok(arrow, 'a gene arrow must be a <g role="button">');
    assert.match(arrow.attributes, /tabIndex=\{tabIndex\}/);
    assert.match(arrow.attributes, /aria-label=\{label\}/);
    assert.match(arrow.attributes, /onFocus=\{\(e\) => onFocusGene\(gene, e\.currentTarget\)\}/);
    assert.match(arrow.attributes, /onBlur=\{\(\) => onBlurGene\(gene\)\}/);
    assert.match(arrow.attributes, /onKeyDown=\{\(e\) => \{\s*onKeyGene\(gene, e\.currentTarget\);/, 'a key on a mouse-focused gene turns its ring on (T186)');
    // The window handler reads Left / Right as "previous / next BGC" (Space is no track key since T189): a focused
    // gene must stop those keys from reaching it.
    assert.match(arrow.attributes, /GENE_KEYS\.includes\(e\.key\)[\s\S]*e\.stopPropagation\(\)[\s\S]*onNavigate\(gene, e\.key\)/);
    assert.match(arrow.attributes, /e\.key === 'Enter' \|\| e\.key === ' '[\s\S]*e\.stopPropagation\(\)[\s\S]*onSelect\(gene\)/);
    assert.match(track, /tabIndex=\{gene\.locus_tag === tabStopTag \? 0 : -1\}/);
    assert.match(track, /On a gene: ← \/ → move, Enter select/);
  });

  // ---- (29a) anchor-only spans are drawn and worded as what they are -----------------------------------

  it('words an evidence span by what its producer recorded, and an anchor-only one always the same way', () => {
    assert.strictEqual(ANCHOR_ONLY_TEXT, 'anchor gene only: no cluster boundary computed');
    const anchor = boundaryProvenance({ method: 'upstream:pyhmmer-PF05141@0.12.3', metadata: { boundary_method: 'not_computed' } });
    assert.strictEqual(boundarySentence(anchor, 'ICSBGC'), ANCHOR_ONLY_TEXT);
    const delimited = boundaryProvenance({ method: 'upstream:cassis@aacb854', metadata: { boundary_method: 'upstream:cassis@aacb854' } });
    assert.strictEqual(boundarySentence(delimited, 'ICSBGC'), 'cluster span, borders computed by upstream:cassis@aacb854');
    const own = boundaryProvenance({ method: 'upstream:antismash@8.0.4', metadata: {} });
    assert.strictEqual(boundarySentence(own, 'antiSMASH'), "antiSMASH's own predicted span (upstream:antismash@8.0.4)");
    assert.strictEqual(boundarySentence(boundaryProvenance({}), 'FunBGCeX'), "FunBGCeX's own predicted span (method not recorded)");
    // Nothing worded as a cluster for an anchor-only span.
    assert.doesNotMatch(boundarySentence(anchor, 'SMIPS'), /cluster span|borders computed/);
  });

  it('draws an anchor-only span as a dashed marker with a diamond and a text alternative, never as a filled bar', () => {
    const body = track.slice(track.indexOf('const ToolEvidenceTrack'), track.indexOf("ToolEvidenceTrack.displayName"));
    assert.match(body, /const provenance = boundaryProvenance\(p\);/);
    assert.match(body, /const anchorOnly = provenance\.kind === 'not_computed';/);
    assert.match(body, /boundarySentence\(provenance, toolName\)/);
    // Both marks carry role="img", an aria-label and a <title>, the same sentence.
    assert.strictEqual((body.match(/role="img" aria-label=\{description\}/g) ?? []).length, 2);
    assert.strictEqual((body.match(/<title>\{description\}<\/title>/g) ?? []).length, 2);
    const anchorBranch = body.slice(body.indexOf('if (anchorOnly) {'), body.indexOf('// The class text:'));
    assert.match(anchorBranch, /strokeDasharray="4 3"/);
    assert.match(anchorBranch, /fillOpacity=\{0\.3\}/);
    assert.match(anchorBranch, /className="stroke-slate-700 dark:stroke-slate-300"/);
    assert.match(anchorBranch, /className="fill-slate-700 dark:fill-slate-300"/);
    assert.match(anchorBranch, /\{ANCHOR_LABEL\}/);
    assert.doesNotMatch(anchorBranch, /fillOpacity=\{0\.85\}|stroke="#ffffff"/, 'the anchor marker must not look like a cluster bar');
    assert.match(track, /const ANCHOR_LABEL = 'anchor gene only';/);
    // The old in-bar "(score)" next to a class, with no caption, is gone.
    assert.doesNotMatch(body, /p\.score \?/);
    assert.doesNotMatch(body, /toFixed\(2\)/);
    assert.match(body, /score\.recorded \? `\$\{score\.label\}: \$\{score\.value\}` : null/);
  });

  it('puts the same sentence in the track legend, the export legend and the header of an all-anchor-only BGC', () => {
    assert.match(track, /Track 3 dashed marker: \{ANCHOR_ONLY_TEXT\}/);
    assert.match(track, /Dashed Track 3 marker: \$\{ANCHOR_ONLY_TEXT\}/);
    assert.match(track, /Track 3 filled bar: the span the tool reported/);
    assert.match(track, /hasAnchorOnlyEvidence && \(/);
    assert.match(track, /<AnchorOnlyNote predictions=\{bgc\.tool_predictions\} \/>/);
    assert.match(track, /Track 3: Individual Tool Evidence/);
    assert.doesNotMatch(track, /Boundary Comparison/, 'the track no longer calls every row a boundary');
    // Dual-theme dashed swatch.
    assert.match(track, /border-slate-700 dark:border-slate-300/);
  });

  it('places the anchor-only labels with utils/trackLabels, so none is drawn through another mark of the row (T158)', () => {
    // Positions in, boxes out (web/src/tests/trackLabels.test.mjs checks the rule); the component only feeds it the marks
    // as drawn and draws each label from its box, at the side it names, or not at all.
    const body = track.slice(track.indexOf('const ToolEvidenceTrack'), track.indexOf('ToolEvidenceTrack.displayName'));
    assert.match(track, /import \{ placeAnchorLabels \} from '\.\.\/\.\.\/utils\/trackLabels';/);
    assert.match(body, /const placed = placeAnchorLabels\(inView, \{/);
    // Every mark of the row that is in view is an obstacle, at the width it is drawn at (T169: the part of it in the
    // data area); only an anchor-only one asks for a label.
    assert.match(body, /const x2 = x1 \+ Math\.max\(anchorOnly \? 10 : 4, bpToX\(p\.end\) - x1\);/);
    assert.match(body, /labelled: mark\.anchorOnly/);
    assert.match(body, /minX: TOOL_NAME_X \+ toolName\.length \* metrics\.charWidth \+ TOOL_NAME_CLEARANCE/);
    assert.match(body, /maxX: canvasWidth/);
    assert.match(body, /width: anchorLabelWidth/);
    assert.match(body, /<text\s+x=\{TOOL_NAME_X\}/, 'the tool name is drawn where the placement thinks it ends');
    // The label is drawn only when it has a box, from that box.
    const label = body.match(/\{labelBox && \([\s\S]*?<\/text>\s*\)\}/);
    assert.ok(label, 'the label is drawn only when the placement gave it a box');
    assert.match(label[0], /x=\{labelBox\.side === 'right' \? labelBox\.x1 : labelBox\.x2\}/);
    assert.match(label[0], /textAnchor=\{labelBox\.side === 'right' \? 'start' : 'end'\}/);
    assert.match(label[0], /fontSize=\{metrics\.fontSize\}\s+className="fill-slate-700 dark:fill-slate-300 font-mono pointer-events-none"/);
    assert.match(label[0], /\{ANCHOR_LABEL\}/);
    assert.doesNotMatch(track, /labelRight/, 'the right-or-left guess that ignored the other marks is gone');
    // The label's width is characters times the monospace advance of the `--fs-xs` face (0.6 em of 13.33 px = 8 px at scale 1): the track's
    // texts are sized by svgTextMetrics(pxPerUnit, TRACK_TEXT_PX), and TRACK_TEXT_PX is that token (T197; it was a constant 8, MONO_CHAR_WIDTH).
    assert.match(track, /const TRACK_TEXT_PX = 12 \+ 4 \/ 3;/);
    assert.match(body, /const anchorLabelWidth = ANCHOR_LABEL\.length \* metrics\.charWidth;/);
    assert.doesNotMatch(track, /MONO_CHAR_WIDTH/, 'no character width of 8 typed in the track: the metrics of its measured scale are the one place (T197)');
    assert.match(css, /--fs-xs:\s+calc\(12px \+ 1pt\);/, 'a different text-xs size needs a different TRACK_TEXT_PX');
    assert.match(read('..', 'tailwind.config.js'), /'xs': \['var\(--fs-xs, 13\.33px\)'/);
    // The export serializes the live SVG, so a label that is not drawn on screen is not in the figure either.
    assert.match(track, /<ExportButton\s+targetRef=\{svgRef\}/);
  });

  it('keeps the tool names, the text on a bar and the CASSIS island clear of every other shape, with utils/trackLayout (T169)', () => {
    // Positions in, boxes out (web/src/tests/trackLayout.test.mjs checks the rules); the component only feeds them.
    const body = track.slice(track.indexOf('const ToolEvidenceTrack'), track.indexOf('ToolEvidenceTrack.displayName'));
    const imported = track.match(/import \{([^}]*)\} from '\.\.\/\.\.\/utils\/trackLayout';/);
    assert.ok(imported, 'the canvas imports its placement rules from utils/trackLayout');
    for (const name of ['islandGeometry', 'leftBufferBp', 'placeBarText', 'placeFirstCaption', 'toolDataStart', 'visibleSpan']) {
      assert.ok(imported[1].includes(name), `${name} is imported`);
    }
    // (1) The names own the left of Track 3: the data area starts right of the longest name, the marks are cut there and at
    // the canvas edge, and the default view leaves that room on the left so nothing is cut in it.
    // (T202: one function gives the default view of a canvas, for the live canvas and for the export's reference one)
    assert.match(track, /const dataMinX = toolDataStart\(uniqueTools, \{ nameX: TOOL_NAME_X, charWidth: text\.charWidth, gap: TOOL_NAME_BAR_GAP \}\);/);
    assert.match(track, /const leftBufferBpValue = leftBufferBp\(clusterSpan, bufferBp, dataMinX, width\);/);
    assert.match(track, /return \{ toolDataMinX: dataMinX, start: Math\.max\(0, clusterStart - leftBufferBpValue\), end: clusterEnd \+ bufferBp \};/);
    assert.match(track, /const defaultView = defaultViewAt\(canvasWidth, textMetrics\);\s*const totalStart = defaultView\.start;\s*const totalEnd = defaultView\.end;/);
    assert.match(track, /dataMinX=\{toolDataMinX\}/);
    assert.match(track, /clipId=\{toolClipId\}/);
    assert.match(track, /const clipSuffix = useId\(\)\.replace\(/, 'the clip path id is unique to the canvas');
    // The clip path is declared in the canvas's own <defs>, a direct child of the svg: the exporter copies those once and skips them
    // in the figure's body (a <defs> nested in a group would be copied twice, with a duplicate id).
    assert.match(track, /<defs>\s*<clipPath id=\{toolClipId\}>\s*<rect\s+x=\{toolDataMinX\}\s+y=\{toolTrackStartY\}\s+width=\{canvasWidth - toolDataMinX\}\s+height=\{uniqueTools\.length \* toolRowHeight\}/);
    assert.doesNotMatch(body, /<defs>|<clipPath/, 'no <defs> nested in the track group');
    assert.match(read('utils', 'exportUtils.ts'), /const defs = src\.querySelector\('defs'\);/, 'the exporter copies the first <defs> of the figure');
    // Both kinds of mark (the filled bar, the dashed anchor marker and its diamond) are drawn only inside the clip group.
    const clipped = [...body.matchAll(/<g clipPath=\{`url\(#\$\{clipId\}\)`\}>([\s\S]*?)<\/g>/g)].map((m) => m[1]);
    assert.strictEqual(clipped.length, 2, 'one clip group for the anchor marker, one for the bar');
    assert.ok(clipped.every((group) => /<rect\s/.test(group)));
    assert.strictEqual((body.match(/<rect\s/g) ?? []).length, 2, 'the anchor marker and the bar: no mark outside a clip group');
    assert.match(body, /const dataArea = \{ minX: dataMinX, maxX: canvasWidth \};/);
    assert.match(body, /visible: visibleSpan\(\{ x1, x2 \}, dataArea\)/);
    assert.match(body, /\(mark\.visible \? \[\{ i, \.\.\.mark\.visible, labelled: mark\.anchorOnly \}\] : \[\]\)/, 'a mark cut away is no obstacle to a label');
    // (2) The class text is centred on the part of the bar in the data area and drawn only where it fits there.
    assert.match(body, /placeBarText\(\{ x1: px1, x2: px1 \+ pw \}, p\.raw_class\.length \* metrics\.charWidth, dataArea\)/);
    assert.match(body, /\{classBox && \(\s*<text\s+x=\{classBox\.centre\}/);
    assert.doesNotMatch(body, /pw > 60 && p\.raw_class && \(/, 'the text is not drawn on the guess "the bar is wider than 60 px"');
    assert.doesNotMatch(body, /x=\{px1 \+ pw \/ 2\}/, 'the class text is no longer centred on the whole bar, whatever is in view');
    // (3) The island's box starts below the Track 1 title and its caption sits under the box, inside the canvas.
    assert.match(track, /const TRACK1_TITLE_OFFSET = 16;/);
    assert.match(track, /y=\{consensusTrackY - TRACK1_TITLE_OFFSET - \(titleLines\[0\]\.length - 1 - k\) \* TRACK_LINE\}/, 'the title\'s last line is drawn from the one constant the island reads (T197: an earlier line of a wrapped title is a line higher)');
    assert.match(track, /titleOffset: TRACK1_TITLE_OFFSET,/);
    assert.match(track, /const GENE_ARROW_HEIGHT = 22;/);
    assert.match(track, /geneHeight: GENE_ARROW_HEIGHT,/);
    assert.match(track, /const ISLAND_BOX_STROKE = 1\.5;/);
    assert.match(track, /strokeWidth=\{ISLAND_BOX_STROKE\}/);
    assert.match(track, /boxStroke: ISLAND_BOX_STROKE,/);
    // The numbers trackLayout.test.mjs assumes for the island are the ones the canvas declares.
    assert.match(track, /geneStroke: 1,\s+clearance: 1\.5,[\s\S]*?captionCapHeight: 9\.8,\s+captionGap: 3,/);
    assert.match(track, /const ISLAND_CAPTION_MARGIN = 4;/);
    assert.match(track, /const TOOL_NAME_BAR_GAP = 8;/);
    assert.match(track, /const island = islandGeometry\(consensusTrackY, ISLAND_METRICS\);/);
    assert.match(track, /y=\{island\.boxY\}/);
    assert.match(track, /height=\{island\.boxHeight\}/);
    assert.match(track, /\{captionBox && \(\s*<text\s+x=\{captionBox\.centre\}\s+y=\{island\.captionY\}/);
    assert.doesNotMatch(track, /consensusTrackY - 26|consensusTrackY - 30|height=\{40\}/, 'the box that started under the title is gone');
    assert.match(
      track,
      /placeFirstCaption\(\s*\{ x1: cx1, x2: cx2 \},\s*\[`CASSIS Co-regulated Island \[\$\{islandSize\}\]`, `CASSIS island \[\$\{islandSize\}\]`\]\.map\(\(text\) => \(\{\s*text,\s*width: text\.length \* textMetrics\.charWidth,\s*\}\)\),\s*canvasWidth,\s*ISLAND_CAPTION_MARGIN\s*\)/,
      'the island\'s caption in full, or in a shorter wording when the full one does not fit the canvas (T197)'
    );
    // The export serializes the live SVG, so the clip path and what it cuts are in the figure too.
    assert.match(track, /<ExportButton\s+targetRef=\{svgRef\}/);
  });

  it('keeps the ruler labels, the gene arrows, the captain markers and the island inside the canvas, with utils/trackLayout (T178)', () => {
    // Positions in, boxes out (web/src/tests/trackLayout.test.mjs and coordinateMath.test.mjs check the rules); the component only
    // feeds them the view and draws what they return. The cut at the canvas edge is a clip path in the canvas's own <defs>.
    const imported = track.match(/import \{([^}]*)\} from '\.\.\/\.\.\/utils\/trackLayout';/);
    assert.ok(imported, 'the canvas imports its placement rules from utils/trackLayout');
    for (const name of ['RulerLayout', 'layoutRuler', 'placeLocusTag', 'tagBodyOf']) {
      assert.ok(imported[1].includes(name), `${name} is imported`);
    }
    assert.match(track, /import \{ formatBp \} from '\.\.\/\.\.\/utils\/coordinateMath';/);
    assert.doesNotMatch(track, /calculateTicks/, 'the ruler no longer takes its ticks from a rule that ignores the label width');
    assert.doesNotMatch(read('utils', 'coordinateMath.ts'), /export function calculateTicks/);

    // (1) The ruler: ticks and label boxes from layoutRuler over the view, 8 px a character, 8 px between labels, 4 px from the edges.
    assert.match(track, /const CANVAS_TEXT_MARGIN = 4;/);
    assert.match(track, /const RULER_TARGET_TICKS = 8;/);
    assert.match(track, /const RULER_LABEL_GAP = 8;/);
    assert.match(
      track,
      /layoutRuler\(viewport\.start, viewport\.end, canvasWidth, \{\s*charWidth: textMetrics\.charWidth,\s*gap: RULER_LABEL_GAP,\s*margin: CANVAS_TEXT_MARGIN,\s*targetTicks: RULER_TARGET_TICKS,\s*\}\)/
    );
    assert.match(track, /<RulerTrack layout=\{rulerLayout\} rulerY=\{rulerY\} canvasWidth=\{canvasWidth\} metrics=\{textMetrics\} \/>/);
    const ruler = track.slice(track.indexOf('const RulerTrack'), track.indexOf('RulerTrack.displayName'));
    assert.match(ruler, /layout\.ticks\.map\(\(t\) => \(/, 'every tick is drawn');
    assert.match(ruler, /x1=\{t\.x\}/);
    assert.match(ruler, /\{t\.box && \(\s*<text\s+x=\{t\.box\.centre\}/, 'a label is drawn from its box, and only when it has one');
    assert.match(ruler, /fontSize=\{metrics\.fontSize\}\s+className="fill-slate-600 dark:fill-slate-400 font-mono"/);
    assert.doesNotMatch(ruler, /tx < 0 \|\| tx > canvasWidth|bpToX/, 'the label is no longer centred on a tick whatever the canvas edge');
    // The width of a label is characters times the advance of the `--fs-xs` monospace face (the T158 anchor is 16 characters = 127.97 px).
    assert.match(css, /--fs-xs:\s+calc\(12px \+ 1pt\);/, 'a different text-xs size needs a different TRACK_TEXT_PX');

    // (2) One clip path for the canvas, beside the Track 3 data area's, in the one <defs> the export copies.
    assert.match(track, /const canvasClipId = `track12-canvas-\$\{idSuffix\}`;/);
    assert.match(track, /const idSuffix = live \? clipSuffix : REFERENCE_CLIP_SUFFIX;/, 'the live ids are useId\'s, the reference instance\'s a fixed one (the file is the same each time)');
    assert.strictEqual((track.match(/^\s*<defs>/gm) ?? []).length, 1, 'one <defs> element, a direct child of the svg');
    const defs = track.slice(track.indexOf('<defs>'), track.indexOf('</defs>'));
    assert.match(defs, /<clipPath id=\{toolClipId\}>/);
    assert.match(defs, /<clipPath id=\{canvasClipId\}>\s*<rect x=\{0\} y=\{0\} width=\{canvasWidth\} height=\{totalSvgHeight\} \/>\s*<\/clipPath>/, 'the whole canvas: only x is cut');
    // The island's box, the gene arrows and the captain markers are drawn only inside a clip group of that path.
    const section = track.slice(track.indexOf('<RulerTrack layout='), track.indexOf('{/* Track 3: Tool Prediction'));
    assert.strictEqual((section.match(/<rect\s/g) ?? []).length, 1, 'the island box is the one rect of Tracks 1 and 2');
    assert.match(section, /<g clipPath=\{`url\(#\$\{canvasClipId\}\)`\}>\s*<rect\s+x=\{cx1\}/, 'the island box is cut at the canvas edge');
    assert.match(
      section,
      /<g clipPath=\{`url\(#\$\{canvasClipId\}\)`\}>\s*\{bgc\.genes\.map\(\(gene\) => \(\s*<GeneArrow/,
      'every gene arrow is cut at the canvas edge'
    );
    assert.match(track, /clipId=\{canvasClipId\}/, 'the captain markers get the same path');
    const captains = track.slice(track.indexOf('const CaptainTrack'), track.indexOf('CaptainTrack.displayName'));
    assert.match(captains, /<g clipPath=\{`url\(#\$\{clipId\}\)`\}>\s*<path\s+d=\{path\}/, 'a captain marker is cut at the canvas edge');
    assert.strictEqual((captains.match(/<path\s/g) ?? []).length, 1, 'no captain mark outside the clip group');
    // Texts are never cut by it: they are placed (below), so no <text> is inside a clip group of Tracks 1 and 2.
    const islandGroup = section.match(/<g clipPath=\{`url\(#\$\{canvasClipId\}\)`\}>\s*<rect\s+x=\{cx1\}[\s\S]*?<\/g>/);
    assert.ok(islandGroup, 'the island clip group is found');
    assert.doesNotMatch(islandGroup[0], /<text/);
    const arrowsGroup = section.slice(section.indexOf('Track 1: Consolidated Gene Features'), section.indexOf('Track 1 Locus Tag Labels'));
    assert.match(arrowsGroup, /<GeneArrow/);
    assert.doesNotMatch(arrowsGroup, /<text/);
    assert.doesNotMatch(captains.slice(captains.indexOf('<g clipPath'), captains.indexOf('</g>', captains.indexOf('<g clipPath'))), /<text/);
    assert.match(read('utils', 'exportUtils.ts'), /for \(const child of Array\.from\(defs\.children\)\)/, 'the export copies every clip path of the canvas defs');

    // (3) A locus tag is drawn where the arrow is in view: placeLocusTag over the arrow's body, kept off the canvas edges.
    assert.match(track, /const LOCUS_TAG_CHAR_RATIO = 0\.58;/);
    assert.match(track, /const tagArea = \{ minX: CANVAS_TEXT_MARGIN, maxX: canvasWidth - CANVAS_TEXT_MARGIN \};/);
    assert.match(track, /const naturalTextWidth = gene\.locus_tag\.length \* \(tagMetrics\.fontSize \* LOCUS_TAG_CHAR_RATIO\);/);
    assert.match(track, /placeLocusTag\(tagBodyOf\(shape, xLeft, xRight\), naturalTextWidth, tagArea, isSel \|\| isHov\)/, 'the tag is placed on the body of the arrow the outline spans, selected, hovered or focused or not (T207)');
    assert.match(track, /if \(!tag\) return null;/);
    assert.match(track, /x=\{tag\.centre\}/);
    assert.match(track, /textLength=\{tag\.squeezed \? tag\.width : undefined\}/);
    assert.match(track, /fontSize=\{tagMetrics\.fontSize\}/, 'the tag is drawn at the size the placement assumes: 12.33 CSS px at the measured scale (T197)');
    assert.doesNotMatch(track, /cx < -50|cx > canvasWidth \+ 50/, 'the guess "within 50 px of the canvas" is gone');
    assert.doesNotMatch(track, /needsCompress|availableWidth/, 'the room is placeLocusTag\'s');

    // (4) The label under a captain marker stays inside the canvas, moved inwards, and is left out only when no room is left for it
    // (T184: placeCaptainLabels, which keeps the T178 position for a label that covers no other, and checks the whole row).
    // T193: the nearest captain's label carries the chip's words after its name; every other captain's is the name and family only.
    assert.match(captains, /const labelText = suffix \? `\$\{captain\.gene_id\} \(\$\{family\}\) · \$\{suffix\}` : `\$\{captain\.gene_id\} \(\$\{family\}\)`;/);
    assert.match(captains, /\{labelBox && \(\s*<text\s+x=\{labelBox\.centre\}/);
  });

  it('counts the tools as the tier does and says how many of them only located a gene', () => {
    const preds = [
      { tool_name: 'antiSMASH_8', method: null, metadata: {} },
      { tool_name: 'FunBGCeX', method: 'upstream:funbgcex@1.0.1', metadata: {} },
      { tool_name: 'SMIPS', method: 'upstream:smips@x', metadata: { boundary_method: 'not_computed' } },
      { tool_name: 'SMIPS', method: 'upstream:smips@x', metadata: { boundary_method: 'not_computed' } },
      { tool_name: 'icsbgc', method: 'upstream:cassis@aacb854', metadata: { boundary_method: 'upstream:cassis@aacb854' } },
      { tool_name: 'icsbgc', method: 'upstream:pyhmmer-PF05141@0.12.3', metadata: { boundary_method: 'not_computed' } },
    ];
    const basis = evidenceBasis(preds);
    // Distinct tools by display name: what the consolidation counts for the tier (anchor-only ones included).
    assert.deepStrictEqual(basis.tools, ['antiSMASH', 'FunBGCeX', 'SMIPS', 'ICSBGC']);
    // icsBGC has one delimited row in this BGC, so it is not an anchor-only tool here; SMIPS only has anchors.
    assert.deepStrictEqual(basis.anchorOnlyTools, ['SMIPS']);
    assert.deepStrictEqual(basis.spanTools, ['antiSMASH', 'FunBGCeX', 'ICSBGC']);
    assert.strictEqual(basis.allAnchorOnly, false);
    const only = evidenceBasis([{ tool_name: 'icsbgc', metadata: { boundary_method: 'not_computed' } }]);
    assert.strictEqual(only.allAnchorOnly, true);
    assert.deepStrictEqual(only.spanTools, []);
    assert.strictEqual(evidenceBasis([]).allAnchorOnly, false, 'no evidence is not "anchor-only"');
    assert.strictEqual(evidenceBasis(undefined).tools.length, 0);
    // The badge keeps the tier's count and adds the anchor-only share.
    assert.match(badge, /const basis = evidenceBasis\(toolPredictions\);/);
    assert.match(badge, /const count = basis\.tools\.length;/);
    assert.match(badge, /anchor-only evidence: no boundary computed/);
    assert.match(badge, /of \$\{count\} anchor-only: no boundary computed/);
    assert.match(badge, /text-slate-700 dark:text-slate-300/);
  });

  it('flags a BGC whose whole span is anchor-only in the explorer grid and the dashboard table', () => {
    for (const [name, code] of [['BgcDataGrid', grid], ['TopHitsTable', topHits]]) {
      assert.match(code, /import \{ AnchorOnlyNote \} from '\.\.\/common\/AnchorOnlyNote';/, name);
      assert.match(code, /<AnchorOnlyNote predictions=\{bgc\.tool_predictions\} \/>/, name);
    }
    // The dashboard's average size does not pass an anchor gene off as a cluster length either.
    const kpi = read('components', 'dashboard', 'KpiBanner.tsx');
    assert.match(kpi, /evidenceBasis\(b\.tool_predictions\)\.allAnchorOnly/);
    assert.match(kpi, /Avg size: \$\{avgSizeKb\} kb\$\{anchorOnlyNote\}/);
    assert.match(kpi, /is' : 's are'\} an anchor gene only/);
    assert.match(note, /evidenceBasis\(predictions\)\.allAnchorOnly/);
    assert.match(note, /title=\{ANCHOR_ONLY_TEXT\}/);
    assert.match(note, /bg-amber-50 text-amber-900 border-amber-700 dark:bg-amber-950\/40 dark:text-amber-200 dark:border-amber-500/);
    assert.match(note, /text-slate-700 dark:text-slate-300/);
  });

  // ---- (29b) one caption per tool score ---------------------------------------------------------------

  it('heads the score column "Tool score" and captions each value by what its producer recorded', () => {
    assert.match(matrix, /<th scope="col" className="pb-3 pl-3">Tool score<\/th>/);
    assert.doesNotMatch(matrix, /Confidence Score|Rule-based/);
    assert.match(matrix, /toolScoreView\(p\.tool_name, p\.score\)/);
    assert.match(matrix, /toolScore\.label/);
    assert.match(matrix, /Scores of different tools are\s+not comparable and are neither sorted nor coloured on one scale\./);
    // One neutral colour for every tool's value: the old green read as "good" on any scale.
    const cell = matrix.slice(matrix.indexOf('{toolScore.recorded ?'), matrix.indexOf('<td className="py-3">\n                    <div className="flex items-center gap-2.5">'));
    assert.doesNotMatch(cell, /emerald|green/);
    assert.match(cell, /text-slate-900 dark:text-slate-100/);
    assert.match(cell, /text-slate-600 dark:text-slate-400/);
    // No other view prints a tool's score under a shared heading.
    assert.doesNotMatch(track, /Confidence Score|Rule-based/);
  });

  it('captions f-BGM\'s score a confidence and icsBGC\'s an HMM bit score, never the other way round', () => {
    // Verification-only values.
    const fbgm = toolScoreView('f-BGM', 0.99811);
    assert.deepStrictEqual([fbgm.recorded, fbgm.value, fbgm.kind], [true, '0.998', 'confidence']);
    assert.match(fbgm.label, /mean confidence/);
    const ics = toolScoreView('icsbgc', 318.5702209472656);
    assert.deepStrictEqual([ics.recorded, ics.value, ics.kind], [true, '318.6 bits', 'hmm_bit_score']);
    assert.match(ics.label, /HMM bit score/);
    assert.match(ics.label, /not a probability/);
    assert.doesNotMatch(ics.label + ics.description, /confidence/i, 'an HMM bit score is not a confidence');
    // A tool with no value says so, in the same words for every tool: never "Rule-based".
    for (const tool of ['antiSMASH_8', 'FunBGCeX', 'CASSIS', 'SMIPS', 'CoreFinder', 'icsbgc', 'f-BGM']) {
      for (const empty of [null, undefined, Number.NaN]) {
        const view = toolScoreView(tool, empty);
        assert.deepStrictEqual([view.recorded, view.value, view.label], [false, NO_SCORE_TEXT, '']);
      }
    }
    assert.strictEqual(NO_SCORE_TEXT, 'none recorded');
    // A value for a tool the table does not describe is shown as written, with no borrowed caption.
    const stray = toolScoreView('SomeNewTool', 7.25);
    assert.deepStrictEqual([stray.recorded, stray.value, stray.kind], [true, '7.25', 'unknown']);
    assert.match(stray.label, /meaning not documented/);
    const strayKnownNone = toolScoreView('CASSIS', 0.01);
    assert.match(strayKnownNone.label, /meaning not documented/);
    // Only f-BGM's caption may speak of confidence; the table names its source for every tool.
    const confidenceTools = Object.entries(TOOL_SCORE_MEANING).filter(([, m]) => /confidence/i.test(m.label));
    assert.deepStrictEqual(confidenceTools.map(([tool]) => tool), ['f-BGM']);
    for (const [tool, meaning] of Object.entries(TOOL_SCORE_MEANING)) {
      assert.ok(meaning.description.length > 20, `${tool} must say what its score is (or why it has none)`);
    }
  });
});

describe('The About page says the web app sets no threshold and where each job records the ones it used (T126)', () => {
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
  const repoRoot = path.resolve(webDir, '..');
  const about = read('pages/AboutPipelinePage.tsx');
  const start = about.indexOf('<section aria-labelledby="web-thresholds-heading"');
  const section = start >= 0 ? about.slice(start, about.indexOf('</section>', start)) : '';

  it('is a labelled landmark, with a heading that names it and a decorative icon', () => {
    assert.ok(start > 0, 'the About page must have the thresholds section');
    assert.match(section, /<h2\s+id="web-thresholds-heading"/);
    assert.match(section, /<SlidersHorizontal className="[^"]*" aria-hidden="true" \/>/);
    assert.match(section, /Thresholds: the web app runs the documented defaults/);
  });

  it('says the web app cannot set thresholds, where a job records them and how to use other values', () => {
    assert.match(section, /The launcher cannot set a threshold\./);
    assert.match(section, /Every web job runs each tool on its documented default/);
    // T193: the candidate-captain distance threshold is one of those settings, with its default and the flag that sets it.
    assert.match(section, /the farthest a starfish candidate captain may lie from a BGC/);
    assert.match(section, /metadata\.captain_max_distance_bp/);
    assert.match(section, /funsuite consolidate --captain-max-distance-bp BP/);
    assert.match(section, /metadata\.parameters/);
    assert.match(section, /results\/&lt;sample&gt;\/consolidated\/fungi_bgc_consolidated\.json/);
    assert.match(section, /\[parameters\]/);
    // Results of the CLI, of Snakemake and from before the record do not have it, and the page says so.
    assert.match(section, /do not carry it/);
    assert.match(section, /funsuite bgc-mining data\/genomes\/&lt;sample&gt; --bigscape-cutoff 0\.5 --mibig-evalue 1e-10 --output-dir results/);
    assert.match(section, /funsuite view results/);
  });

  it('names the key and the log marker the runner writes, and the command flags the CLI has', () => {
    const runner = fs.readFileSync(path.join(repoRoot, 'src/funsuite_bgc_np/server/pipeline_runner.py'), 'utf-8');
    const cli = fs.readFileSync(path.join(repoRoot, 'src/funsuite_bgc_np/cli.py'), 'utf-8');
    assert.match(runner, /JOB_PARAMETERS_KEY = "parameters"/);
    assert.match(runner, /job_manager\.append_log\(job_id, f"\[parameters\] \{line\}"\)/);
    for (const flag of ['--bigscape-cutoff', '--mibig-evalue']) {
      assert.ok(cli.includes(`"${flag}"`), `funsuite bgc-mining must take ${flag}, which the page tells the reader to use`);
    }
  });

  it('keeps the launcher free of threshold controls: the start request and the form carry none', () => {
    const api = read('services/api.ts');
    const options = api.slice(api.indexOf('export interface PipelineStartOptions'), api.indexOf('\n}', api.indexOf('export interface PipelineStartOptions')));
    assert.doesNotMatch(options, /cutoff|evalue|overlap|threshold|identity|min_|max_/i);
    const home = read('pages/HomePage.tsx');
    for (const tag of ['input', 'select', 'textarea']) {
      for (const { attributes } of findOpeningTags(home, tag)) {
        assert.doesNotMatch(attributes, /cutoff|evalue|e-value|threshold|overlap/i, `the launcher must not offer a threshold control: <${tag} ${attributes.slice(0, 80)}`);
      }
    }
  });
});

describe('recorded reasons reach the views: why a service has no answer for a BGC, and what each tool produced (T141)', () => {
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
  const tree = read('components/classification/ChemotaxonomyTree.tsx');
  const list = read('components/common/ToolRunsList.tsx');
  const notice = read('components/common/NoBgcNotice.tsx');
  const matrix = read('components/dashboard/ToolOverlapMatrix.tsx');
  const runs = read('utils/toolRuns.ts');
  const reasons = read('utils/serviceReasons.ts');

  it('shows the recorded ClassyFire and NPClassifier reason between the "not asked" reason and the generic sentence', () => {
    assert.match(tree, /import \{ serviceReason \} from '\.\.\/\.\.\/utils\/serviceReasons'/);
    assert.match(tree, /serviceReason\(classification, 'classyfire'\)/);
    assert.match(tree, /serviceReason\(classification, 'npclassifier'\)/);
    for (const [service, generic] of [
      ['classyfire', 'No ClassyFire classification: the BGC has no predicted SMILES'],
      ['npclassifier', 'No NPClassifier ontology: the BGC has no predicted SMILES'],
    ]) {
      const withheld = tree.indexOf(`data-testid="${service}-withheld"`);
      const recorded = tree.indexOf(`data-testid="${service}-error"`);
      const fallback = tree.indexOf(generic);
      assert.ok(withheld > 0 && recorded > withheld, `${service}: the recorded reason comes after the withheld reason`);
      assert.ok(fallback > recorded, `${service}: the generic sentence stays last, for a report that records no reason`);
    }
    // The text is the report's own, verbatim, with its HTTP status when it has one.
    assert.match(tree, /\{classyfireReason\.message\}/);
    assert.match(tree, /\{npclassifierReason\.message\}/);
    assert.match(tree, /\(HTTP \{classyfireReason\.httpStatus\}\)/);
    assert.match(tree, /\(HTTP \{npclassifierReason\.httpStatus\}\)/);
  });

  it('draws the reasons in a dual-theme, wrapping empty state at the 12.33px floor or above', () => {
    for (const service of ['classyfire', 'npclassifier']) {
      const at = tree.indexOf(`data-testid="${service}-error"`);
      const block = tree.slice(tree.lastIndexOf('<div', at), tree.indexOf('</div>', at));
      assert.match(block, /text-xs text-slate-700 dark:text-slate-300/, `${service}: the reason needs both themes`);
      assert.match(block, /break-words \[overflow-wrap:anywhere\]/, `${service}: a long failure message must wrap`);
      assert.match(block, /text-caption font-mono text-slate-600 dark:text-slate-400/, `${service}: the status sits on the caption token`);
      assert.doesNotMatch(block, /(?<!dark:)text-slate-[45]00(?! dark)/);
      assert.doesNotMatch(block, /text-\[(?:[0-9]|10)px\]/);
    }
  });

  it('reads only what the Chemical Classification step recorded: the keys, never the SMILES', () => {
    assert.match(reasons, /`\$\{service\}_error`/);
    assert.match(reasons, /`\$\{service\}_http_status`/);
    assert.doesNotMatch(reasons, /predicted_structure_smiles|\|\|\s*['"`]|\?\?\s*['"`]/, 'no message of its own: absent means no reason');
    assert.doesNotMatch(tree, /classyfireReason\s*\?\?\s*['"`]|classyfireReason\s*\|\|\s*['"`]/);
  });

  it('lists the tools with their recorded counts and notes as a labelled list with an accessible disclosure', () => {
    assert.match(list, /<ul\s+aria-labelledby=\{labelledBy\}/);
    assert.match(list, /data-testid="tool-runs"/);
    assert.match(list, /describeToolRun\(row\)/);
    assert.match(list, /<details\b/);
    assert.match(list, /<summary className="[^"]*focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"/);
    assert.match(list, /more note\{hidden\.length === 1 \? '' : 's'\} for \{row\.label\}/, 'the disclosure names its tool');
    assert.match(list, /text-slate-700 dark:text-slate-300/);
    assert.match(list, /text-slate-900 dark:text-slate-100/);
    assert.match(list, /text-cyan-700 dark:text-cyan-300/);
    assert.match(list, /\[overflow-wrap:anywhere\]/);
    assert.doesNotMatch(list, /(?<!dark:)text-slate-[45]00(?! dark)/);
    assert.doesNotMatch(list, /(?<!dark:)text-cyan-[456]00(?! dark)/);
    assert.doesNotMatch(list, /text-\[(?:[0-9]|10)px\]/);
    assert.doesNotMatch(list, /<button\b/, 'a disclosure needs no button: <summary> is the control');
  });

  it('invents no tool, count or note: every string of the list comes from the report', () => {
    for (const source of [list, runs, reasons]) {
      for (const tool of ['CASSIS', 'SMIPS', 'starfish', 'FunBGCeX', 'f-BGM', 'icsbgc', 'CoreFinder']) {
        // formatToolDisplayName (utils/colorScales) spells the names; nothing here types one.
        assert.ok(!new RegExp(`['"\`]${tool}['"\`]`).test(source), `no source of the tool list may hard-code ${tool}`);
      }
      assert.doesNotMatch(source, /MOCK_|Math\.random|\bfake\b|\bdummy\b/i);
    }
    assert.match(runs, /predictions: runs\[tool\]\?\.predictions \?\? null/, 'a tool with no entry has no count');
    assert.match(runs, /if \(row\.predictions === null\) return null;/);
    assert.match(runs, /return 'ran, 0 predictions';/);
  });

  it('keeps the zero-BGC notice as it was for a report without tool_runs and lists the tools with theirs otherwise', () => {
    assert.match(notice, /const detailed = hasToolRuns\(report\);/);
    assert.match(notice, /Tools that reported:\{' '\}/, 'the old sentence stays for a report written before T141');
    assert.match(notice, /Tools that reported, with what each one produced:/);
    assert.match(notice, /\{detailed && <ToolRunsList rows=\{toolRunRows\(report\)\} labelledBy="zero-bgc-tools" \/>\}/);
    assert.match(notice, /<p id="zero-bgc-tools"/);
  });

  it('adds a "Tool runs" section to the dashboard tool card only when the report records them', () => {
    assert.match(matrix, /\{hasToolRuns\(report\) && \(/);
    assert.match(matrix, /<section aria-labelledby="tool-runs-heading"/);
    assert.match(matrix, /<h4 id="tool-runs-heading"/);
    assert.match(matrix, /<ToolRunsList rows=\{toolRunRows\(report\)\} labelledBy="tool-runs-heading"/);
    assert.match(matrix, /border-slate-200 dark:border-slate-800/);
    assert.match(matrix, /text-slate-600 dark:text-slate-400/);
    // The matrix itself is unchanged: it still counts BGCs per tool and falls back to nothing invented.
    assert.match(matrix, /No multi-tool prediction overlaps detected in the active dataset\./);
  });
});

describe('Accent text, text on a fill, the skip link (T142) and the keyboard focus ring (T143) reach WCAG 2.2 AA contrast in both themes', () => {
  // Tailwind 3.4's default palette (tailwindcss/colors), the shades 50..950 of every hue. The scan below turns a class
  // such as `text-cyan-600` into a colour through this table, so a new hue or shade needs no change here but a hue
  // missing from the table fails the scan. A test cross-checks the table with the installed `tailwindcss` package.
  const SHADES = [50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 950];
  const PALETTE = {
    slate: ['f8fafc', 'f1f5f9', 'e2e8f0', 'cbd5e1', '94a3b8', '64748b', '475569', '334155', '1e293b', '0f172a', '020617'],
    gray: ['f9fafb', 'f3f4f6', 'e5e7eb', 'd1d5db', '9ca3af', '6b7280', '4b5563', '374151', '1f2937', '111827', '030712'],
    zinc: ['fafafa', 'f4f4f5', 'e4e4e7', 'd4d4d8', 'a1a1aa', '71717a', '52525b', '3f3f46', '27272a', '18181b', '09090b'],
    neutral: ['fafafa', 'f5f5f5', 'e5e5e5', 'd4d4d4', 'a3a3a3', '737373', '525252', '404040', '262626', '171717', '0a0a0a'],
    stone: ['fafaf9', 'f5f5f4', 'e7e5e4', 'd6d3d1', 'a8a29e', '78716c', '57534e', '44403c', '292524', '1c1917', '0c0a09'],
    red: ['fef2f2', 'fee2e2', 'fecaca', 'fca5a5', 'f87171', 'ef4444', 'dc2626', 'b91c1c', '991b1b', '7f1d1d', '450a0a'],
    orange: ['fff7ed', 'ffedd5', 'fed7aa', 'fdba74', 'fb923c', 'f97316', 'ea580c', 'c2410c', '9a3412', '7c2d12', '431407'],
    amber: ['fffbeb', 'fef3c7', 'fde68a', 'fcd34d', 'fbbf24', 'f59e0b', 'd97706', 'b45309', '92400e', '78350f', '451a03'],
    yellow: ['fefce8', 'fef9c3', 'fef08a', 'fde047', 'facc15', 'eab308', 'ca8a04', 'a16207', '854d0e', '713f12', '422006'],
    lime: ['f7fee7', 'ecfccb', 'd9f99d', 'bef264', 'a3e635', '84cc16', '65a30d', '4d7c0f', '3f6212', '365314', '1a2e05'],
    green: ['f0fdf4', 'dcfce7', 'bbf7d0', '86efac', '4ade80', '22c55e', '16a34a', '15803d', '166534', '14532d', '052e16'],
    emerald: ['ecfdf5', 'd1fae5', 'a7f3d0', '6ee7b7', '34d399', '10b981', '059669', '047857', '065f46', '064e3b', '022c22'],
    teal: ['f0fdfa', 'ccfbf1', '99f6e4', '5eead4', '2dd4bf', '14b8a6', '0d9488', '0f766e', '115e59', '134e4a', '042f2e'],
    cyan: ['ecfeff', 'cffafe', 'a5f3fc', '67e8f9', '22d3ee', '06b6d4', '0891b2', '0e7490', '155e75', '164e63', '083344'],
    sky: ['f0f9ff', 'e0f2fe', 'bae6fd', '7dd3fc', '38bdf8', '0ea5e9', '0284c7', '0369a1', '075985', '0c4a6e', '082f49'],
    blue: ['eff6ff', 'dbeafe', 'bfdbfe', '93c5fd', '60a5fa', '3b82f6', '2563eb', '1d4ed8', '1e40af', '1e3a8a', '172554'],
    indigo: ['eef2ff', 'e0e7ff', 'c7d2fe', 'a5b4fc', '818cf8', '6366f1', '4f46e5', '4338ca', '3730a3', '312e81', '1e1b4b'],
    violet: ['f5f3ff', 'ede9fe', 'ddd6fe', 'c4b5fd', 'a78bfa', '8b5cf6', '7c3aed', '6d28d9', '5b21b6', '4c1d95', '2e1065'],
    purple: ['faf5ff', 'f3e8ff', 'e9d5ff', 'd8b4fe', 'c084fc', 'a855f7', '9333ea', '7e22ce', '6b21a8', '581c87', '3b0764'],
    fuchsia: ['fdf4ff', 'fae8ff', 'f5d0fe', 'f0abfc', 'e879f9', 'd946ef', 'c026d3', 'a21caf', '86198f', '701a75', '4a044e'],
    pink: ['fdf2f8', 'fce7f3', 'fbcfe8', 'f9a8d4', 'f472b6', 'ec4899', 'db2777', 'be185d', '9d174d', '831843', '500724'],
    rose: ['fff1f2', 'ffe4e6', 'fecdd3', 'fda4af', 'fb7185', 'f43f5e', 'e11d48', 'be123c', '9f1239', '881337', '4c0519'],
  };
  const NEUTRAL_HUES = new Set(['slate', 'gray', 'zinc', 'neutral', 'stone']);

  // The project's own colours (`dark-*`) come from tailwind.config.js, never from a copy here.
  const configText = fs.readFileSync(path.join(webDir, 'tailwind.config.js'), 'utf-8');
  const DARK_SURFACES = {};
  for (const m of /dark:\s*\{([^}]*)\}/.exec(configText)[1].matchAll(/(\d+):\s*'#([0-9a-fA-F]{6})'/g)) {
    DARK_SURFACES[m[1]] = m[2].toLowerCase();
  }

  const toRgb = (hex) => [0, 2, 4].map((i) => parseInt(hex.slice(i, i + 2), 16));
  const luminance = ([r, g, b]) => {
    const lin = (v) => {
      const c = v / 255;
      return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
    };
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
  };
  const ratio = (a, b) => {
    const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
    return (hi + 0.05) / (lo + 0.05);
  };
  const over = (fg, alpha, bg) => fg.map((v, i) => v * alpha + bg[i] * (1 - alpha));

  /** `cyan-600` or `white` or `dark-800` to an rgb triple, or null when the name is not a colour. */
  function colorOf(hue, shade) {
    if (hue === 'white' || hue === 'black') return toRgb(hue === 'white' ? 'ffffff' : '000000');
    if (hue === 'dark') return DARK_SURFACES[shade] ? toRgb(DARK_SURFACES[shade]) : undefined;
    const row = PALETTE[hue];
    const at = SHADES.indexOf(Number(shade));
    return row && at >= 0 ? toRgb(row[at]) : undefined;
  }

  const LIGHT_PAGE = [toRgb('ffffff'), colorOf('slate', 50)]; // cards are white, the page behind them is slate-50
  const DARK_PAGE = [colorOf('dark', 800)]; // the lightest dark surface text sits on without a surface of its own

  const TOKEN = /^((?:[a-z0-9[\]-]+:)*)(text|fill|bg|from|via|to)-(white|black|transparent|[a-z]+-\d{2,3})(?:\/(\d{1,3}))?$/;
  const RESPONSIVE = new Set(['sm', 'md', 'lg', 'xl', '2xl']);
  const INACTIVE_OR_PSEUDO = new Set(['selection', 'placeholder', 'file', 'marker', 'before', 'after', 'disabled', 'print', 'peer-disabled']);
  const STATES = new Set(['hover', 'group-hover', 'focus', 'focus-visible', 'focus-within', 'active', 'group-focus-visible']);

  function parseToken(raw) {
    const m = TOKEN.exec(raw);
    if (!m) return null;
    const variants = m[1].split(':').filter(Boolean);
    const [kind, name, alpha] = [m[2], m[3], m[4] === undefined ? 1 : Number(m[4]) / 100];
    if (name === 'transparent') return null;
    const [hue, shade] = name.includes('-') ? name.split(/-(?=\d)/) : [name, null];
    return {
      kind,
      hue,
      shade,
      alpha,
      raw,
      dark: variants.includes('dark'),
      state: variants.some((v) => STATES.has(v) || v.startsWith('peer-')),
      ignored: variants.some((v) => INACTIVE_OR_PSEUDO.has(v) || (!RESPONSIVE.has(v) && !STATES.has(v) && v !== 'dark' && !v.startsWith('peer-') && !v.startsWith('group-') && !v.startsWith('motion-') && !v.startsWith('max-') && !v.startsWith('min-'))),
      color: colorOf(hue, shade),
    };
  }

  /** The opening tags of a TSX file with their start and end offsets (a generic version of findOpeningTags). */
  function allOpeningTags(code) {
    const tags = [];
    for (const open of code.matchAll(/<([A-Za-z][\w.]*)(?=[\s>/])/g)) {
      let i = open.index + open[0].length;
      let depth = 0;
      let quote = null;
      while (i < code.length) {
        const ch = code[i];
        if (quote) {
          if (ch === quote && code[i - 1] !== '\\') quote = null;
        } else if (ch === '"' || ch === "'" || ch === '`') quote = ch;
        else if (ch === '{') depth++;
        else if (ch === '}') depth--;
        else if (ch === '>' && depth === 0) {
          tags.push({ name: open[1], start: open.index, end: i + 1 });
          break;
        }
        i++;
      }
    }
    return tags;
  }

  const lucideNames = (code) => {
    const names = new Set();
    for (const m of code.matchAll(/import\s*\{([^}]*)\}\s*from\s*['"]lucide-react['"]/g)) {
      for (const part of m[1].split(',')) {
        const name = part.trim().split(/\s+as\s+/).pop();
        if (name) names.add(name);
      }
    }
    return names;
  };

  // A text colour whose surface is a parent the class string cannot see. Each entry names the parent's own classes, so the
  // pair is still computed (and must pass): add one only for a surface that is the same in both themes.
  const PARENT_SURFACES = [
    {
      file: 'components/discovery/ChemicalSpaceScatter.tsx',
      token: 'text-cyan-400',
      surface: 'bg-slate-900',
      reason: 'the hover tooltip is bg-slate-900 text-white in light and in dark mode',
    },
    {
      file: 'components/layout/Navbar.tsx',
      token: 'text-white',
      surface: 'from-cyan-600 via-indigo-600 to-purple-600',
      reason: 'the white logo glyph sits on the gradient tile of the header (3:1 for an icon)',
    },
  ];

  // Pairs that stay below 4.5:1 today and are the subject of another card: the scan skips exactly these, the test
  // below asserts each is still in the source (so the list cannot grow unnoticed), and it fails once the card fixes one
  // (the token or the fill it names has left the file). Empty since T156 gave the four gradient buttons a 4.5:1 label.
  const KNOWN_DEVIATIONS = [];

  const FILL_KINDS = ['bg', 'from', 'via', 'to'];

  /**
   * Every colour pair a class string declares: the text colour against the element's own fill (a `bg-*` or the stops of a
   * gradient, a hover or dark one where the state or theme has its own), or, with none, against the surfaces text sits
   * on (white and slate-50 in light mode, dark-800 in dark mode). `need` is 4.5 for text and 3 for an icon. A neutral
   * hue (slate, gray...) is only judged against a fill of its own. Returns the failing pairs.
   */
  function scanClassString(classes, { icon = false, file = '', parentSurface = '', svgText = false } = {}) {
    // on an SVG <text> the `fill-*` class is the text colour; on any other shape it is a drawing colour, not judged here
    const tokens = classes
      .split(/\s+/)
      .filter(Boolean)
      .map(parseToken)
      .filter((t) => t && !t.ignored && (t.kind !== 'fill' || svgText))
      .map((t) => (t.kind === 'fill' ? { ...t, kind: 'text' } : t));
    const inherited = parentSurface.split(/\s+/).filter(Boolean).map(parseToken).filter(Boolean);
    const found = [];
    const need = icon ? 3 : 4.5;
    const judged = (fg, fills, dark, label) => {
      if (!fg.color) {
        found.push({ token: fg.raw, why: `unknown colour "${fg.hue}-${fg.shade}": add the hue to PALETTE` });
        return;
      }
      if (KNOWN_DEVIATIONS.some((d) => d.file === file && d.token === fg.raw && fills.some((f) => f.raw === d.fill))) return;
      if (NEUTRAL_HUES.has(fg.hue) && !fills.length && !svgText && !icon) return;
      const page = dark ? DARK_PAGE : LIGHT_PAGE;
      let backgrounds = page;
      if (fills.length) {
        const known = fills.filter((f) => f.color);
        for (const f of fills.filter((x) => !x.color)) {
          found.push({ token: f.raw, why: `unknown colour "${f.hue}-${f.shade}": add the hue to PALETTE` });
        }
        backgrounds = known.map((f) => over(f.color, f.alpha, page[0]));
        // a gradient is judged along its length (T156): between two stops the colour is their sRGB mix, which can read worse
        // than both ends (a dark label on red-500 to blue-500 is 5.36:1 at each stop and 4.37:1 at the middle)
        const stops = known.filter((f) => f.kind !== 'bg').map((f) => over(f.color, f.alpha, page[0]));
        for (let i = 0; i + 1 < stops.length; i++) {
          for (let t = 1; t < 10; t++) backgrounds.push(stops[i].map((v, k) => v + (stops[i + 1][k] - v) * (t / 10)));
        }
      }
      let worst = Infinity;
      for (const bg of backgrounds) worst = Math.min(worst, ratio(over(fg.color, fg.alpha, bg), bg));
      if (worst < need) {
        found.push({ token: fg.raw, ratio: Math.round(worst * 100) / 100, need, on: fills.length ? fills.map((f) => f.raw).join(' ') : label });
      }
    };
    for (const dark of [false, true]) {
      const mine = tokens.filter((t) => t.dark === dark);
      // Tailwind: a plain class still applies in dark mode unless a dark: class replaces it
      const plain = tokens.filter((t) => !t.dark);
      const pick = (kind, state) => {
        const own = mine.filter((t) => t.kind === kind && t.state === state);
        if (own.length) return own;
        if (state) return [];
        return dark ? plain.filter((t) => t.kind === kind && !t.state) : [];
      };
      const fillsFor = (state) =>
        FILL_KINDS.flatMap((kind) => {
          const own = pick(kind, state);
          if (own.length) return own;
          const resting = state ? pick(kind, false) : [];
          return resting.length ? resting : inherited.filter((t) => t.kind === kind && !t.dark);
        });
      const resting = pick('text', false);
      const hover = pick('text', true);
      const hoverFillKinds = FILL_KINDS.some((kind) => mine.some((t) => t.kind === kind && t.state));
      const label = dark ? 'dark surfaces' : 'white / slate-50';
      for (const fg of resting) judged(fg, fillsFor(false), dark, label);
      for (const fg of hover) judged(fg, fillsFor(true), dark, label);
      if (hoverFillKinds) for (const fg of hover.length ? [] : resting) judged(fg, fillsFor(true), dark, label);
    }
    return found;
  }

  function scanSource(code, file) {
    const tags = allOpeningTags(code);
    const lucide = lucideNames(code);
    const consoleStart = file.endsWith('ProgressPage.tsx') ? code.indexOf('LIVE STREAMING TERMINAL CONSOLE') : -1;
    // comments are not class lists
    const clean = code.replace(/\/\*[\s\S]*?\*\//g, (m) => m.replace(/[^\n]/g, ' ')).replace(/^\s*\/\/.*$/gm, (m) => ' '.repeat(m.length));
    const violations = [];
    for (const lit of clean.matchAll(/(["'`])((?:\\.|(?!\1)[^\\\n])*)\1/g)) {
      const body = lit[2];
      if (!/(?:^|\s)(?:[a-z0-9:-]*:)?(?:text|fill|bg|from|via|to)-/.test(body)) continue;
      const at = lit.index + 1;
      if (consoleStart >= 0 && at >= consoleStart) continue; // the dedicated dark terminal console of the Progress page
      // a string compared with, or searched for (`cls.includes('text-white')`), is code that reads classes, not a class list
      if (/(?:includes|startsWith|endsWith|has|indexOf)\(\s*$|[!=]==?\s*$/.test(clean.slice(Math.max(0, lit.index - 16), lit.index))) continue;
      const tag = tags.filter((t) => t.start <= at && at < t.end).sort((a, b) => b.start - a.start)[0];
      const tagText = tag ? code.slice(tag.start, tag.end) : '';
      const svgText = !!tag && (tag.name === 'text' || tag.name === 'tspan');
      const icon =
        !!tag &&
        lucide.has(tag.name) &&
        /\b[wh]-\d/.test(tagText) &&
        !/\baria-label(?:ledby)?=/.test(tagText);
      const parent = PARENT_SURFACES.find((e) => e.file === file && body.split(/\s+/).includes(e.token));
      for (const f of scanClassString(body, { icon, file, svgText, parentSurface: parent ? parent.surface : '' })) {
        violations.push({ file, line: code.slice(0, at).split('\n').length, ...f, icon });
      }
    }
    // an SVG <text> coloured by a fill="#hex" attribute (and no fill-* class to override it) has no dark pair: it must read on both
    for (const tag of tags.filter((t) => t.name === 'text' || t.name === 'tspan')) {
      const text = code.slice(tag.start, tag.end);
      const hex = /\bfill="#([0-9a-fA-F]{6})"/.exec(text);
      if (!hex || /(?:^|[\s"'`])(?:dark:)?fill-[a-z]+-\d{2,3}/.test(text)) continue;
      const fg = toRgb(hex[1].toLowerCase());
      for (const [theme, page] of [['light', LIGHT_PAGE], ['dark', DARK_PAGE]]) {
        const worst = Math.min(...page.map((bg) => ratio(fg, bg)));
        if (worst < 4.5) {
          violations.push({ file, line: code.slice(0, tag.start).split('\n').length, token: `fill="#${hex[1]}"`, ratio: Math.round(worst * 100) / 100, need: 4.5, on: `${theme} surfaces (give the <text> a fill-* class and its dark: pair)` });
        }
      }
    }
    return violations;
  }

  it('keeps the colour table equal to the installed Tailwind palette', () => {
    const colorsFile = path.join(webDir, 'node_modules', 'tailwindcss', 'colors.js');
    assert.ok(fs.existsSync(colorsFile), 'run `npm --prefix web ci`: the tests compare the table with tailwindcss/colors');
    const colors = createRequire(import.meta.url)(colorsFile);
    for (const [hue, row] of Object.entries(PALETTE)) {
      SHADES.forEach((shade, i) => {
        assert.strictEqual(`#${row[i]}`, colors[hue][shade], `${hue}-${shade}`);
      });
    }
    assert.deepStrictEqual(Object.keys(DARK_SURFACES).sort(), ['600', '700', '750', '800', '850', '900', '950'], 'the dark-* surfaces read from tailwind.config.js');
  });

  it('flags light-mode accent text under 4.5:1, an icon under 3:1, and a text/fill pair under 4.5:1 (the scan itself)', () => {
    const failing = (classes, opts) => [...new Set(scanClassString(classes, opts).map((f) => f.token))];
    // the card's numbers: cyan-600 is 3.68:1 on white, cyan-700 5.36:1
    assert.deepStrictEqual(failing('font-bold text-cyan-600 dark:text-cyan-400'), ['text-cyan-600']);
    assert.deepStrictEqual(failing('font-bold text-cyan-700 dark:text-cyan-300'), []);
    assert.deepStrictEqual(failing('text-cyan-800 dark:text-cyan-300'), [], 'the footer link pair stays accepted');
    // the same class in a hover state, and for the other accent hues
    assert.deepStrictEqual(failing('text-slate-700 hover:text-cyan-600 dark:hover:text-cyan-400'), ['hover:text-cyan-600']);
    assert.deepStrictEqual(failing('group-hover:text-amber-600'), ['group-hover:text-amber-600']);
    assert.deepStrictEqual(failing('text-emerald-600'), ['text-emerald-600']);
    assert.deepStrictEqual(failing('text-emerald-700 dark:text-emerald-400'), []);
    assert.deepStrictEqual(failing('text-cyan-700'), ['text-cyan-700'], 'a light-only accent class is unreadable on the dark surfaces (cyan-700 is 3.1:1 on dark-800)');
    assert.deepStrictEqual(failing('text-rose-600'), ['text-rose-600'], 'rose-600 is 4.49:1 on the slate-50 page');
    assert.deepStrictEqual(failing('text-pink-600'), ['text-pink-600'], 'pink-600 is 4.39:1 on the slate-50 page');
    // a dark: class is judged on the dark surfaces: a dark shade there is unreadable
    assert.deepStrictEqual(failing('text-cyan-700 dark:text-cyan-800'), ['dark:text-cyan-800']);
    // SVG text: the fill-* class is the text colour (only on a <text>), a neutral one is judged too
    assert.deepStrictEqual(failing('fill-rose-500 dark:fill-rose-400', { svgText: true }), ['fill-rose-500']);
    assert.deepStrictEqual(failing('fill-rose-700 dark:fill-rose-400', { svgText: true }), []);
    assert.deepStrictEqual(failing('fill-slate-400 dark:fill-slate-400', { svgText: true }), ['fill-slate-400']);
    assert.deepStrictEqual(failing('fill-cyan-500', { svgText: false }), [], 'a fill on a shape is a drawing colour, not text');
    // an icon (a lucide component with a size) needs 3:1: cyan-600 passes, cyan-500 does not
    assert.deepStrictEqual(failing('w-4 h-4 text-cyan-600 dark:text-cyan-400', { icon: true }), []);
    assert.deepStrictEqual(failing('w-4 h-4 text-cyan-500', { icon: true }), ['text-cyan-500']);
    // a fill under 4.5:1 with white text, resting or on hover, and a neutral text on a tinted surface
    assert.deepStrictEqual(failing('bg-cyan-600 text-white'), ['text-white']);
    assert.deepStrictEqual(failing('bg-cyan-700 hover:bg-cyan-500 text-white'), ['text-white']);
    assert.deepStrictEqual(failing('bg-cyan-700 hover:bg-cyan-800 text-white'), []);
    assert.deepStrictEqual(failing('bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-500 hover:to-indigo-500 text-white'), ['text-white']);
    // T156: the dark label of the call-to-action gradients, as they were (3.21:1 at indigo-600, 3.75:1 at purple-600) and as they are
    assert.deepStrictEqual(failing('bg-gradient-to-r from-cyan-500 to-indigo-600 hover:from-cyan-400 hover:to-indigo-500 text-slate-950'), ['text-slate-950']);
    assert.deepStrictEqual(failing('bg-gradient-to-r from-cyan-500 via-emerald-500 to-purple-600 hover:from-cyan-400 hover:to-purple-500 text-slate-950'), ['text-slate-950']);
    assert.deepStrictEqual(failing('bg-gradient-to-r from-cyan-500 to-indigo-400 hover:from-cyan-400 hover:to-indigo-500 text-slate-950'), []);
    assert.deepStrictEqual(failing('bg-gradient-to-r from-cyan-500 via-emerald-500 to-purple-400 hover:from-cyan-400 hover:to-purple-500 text-slate-950'), []);
    // a gradient is judged along its length, not only at its stops: slate-950 is 5.36:1 on red-500 and on blue-500, 4.37:1 halfway
    assert.deepStrictEqual(failing('bg-gradient-to-r from-red-500 to-blue-500 text-slate-950'), ['text-slate-950']);
    assert.deepStrictEqual(failing('bg-gradient-to-r from-red-400 to-blue-400 text-slate-950'), []);
    assert.deepStrictEqual(failing('bg-slate-100 dark:bg-dark-800 text-slate-500'), ['text-slate-500'], 'slate-500 is 4.34:1 on slate-100 and 3.51:1 on dark-800');
    assert.strictEqual(scanClassString('bg-slate-100 dark:bg-dark-800 text-slate-500').length, 2, 'the light pair and the dark pair both fail');
    assert.deepStrictEqual(failing('bg-slate-100 dark:bg-dark-800 text-slate-600 dark:text-slate-400'), []);
    // text on its own dark surface is judged on that surface
    assert.deepStrictEqual(failing('bg-slate-900 text-cyan-400'), []);
    // an unknown hue is a failure, not a pass
    const unknown = scanClassString('text-chartreuse-600');
    assert.ok(unknown.length > 0 && unknown.every((f) => /unknown colour/.test(f.why)));
  });

  it('keeps every light-mode accent text class at 4.5:1 (icons at 3:1), every text on a fill likewise, in both themes', () => {
    const violations = [];
    for (const file of getAllFiles(webSrcDir, ['.tsx', '.ts'])) {
      const rel = path.relative(webSrcDir, file);
      if (rel.startsWith('tests')) continue;
      violations.push(...scanSource(fs.readFileSync(file, 'utf-8'), rel));
    }
    assert.strictEqual(
      violations.length,
      0,
      `Found ${violations.length} colour pairs under WCAG 2.2 AA (text 4.5:1, icon 3:1; cyan/emerald/amber/teal/blue/purple/pink/rose -700 on light surfaces):\n` +
        violations.map((v) => `${v.file}:${v.line} ${v.token}${v.icon ? ' (icon)' : ''} ${v.ratio ?? ''}${v.need ? `/${v.need}` : ''} on ${v.on ?? v.why}`).join('\n'),
    );
  });

  it('gives each gradient call-to-action button a dark label that holds 4.5:1 along the whole gradient, resting, hovered and in dark mode (T156)', () => {
    const buttons = [
      ['pages/DashboardPage.tsx', 'Go to Home'],
      ['pages/DiscoveryPage.tsx', 'Go to Home'],
      ['pages/ExplorerPage.tsx', 'Go to Home'],
      ['pages/HomePage.tsx', 'Start Pipeline'],
    ];
    for (const [file, name] of buttons) {
      const code = fs.readFileSync(path.join(webSrcDir, file), 'utf-8');
      const mine = allOpeningTags(code)
        .filter((t) => t.name === 'button')
        .map((t) => /className="([^"]*)"/.exec(code.slice(t.start, t.end))?.[1] ?? '')
        .filter((cls) => /\bbg-gradient-to-r\b/.test(cls) && /\btext-slate-950\b/.test(cls));
      assert.strictEqual(mine.length, 1, `${file}: the "${name}" gradient button (dark label) is no longer found: update this test`);
      assert.ok(/\bfrom-/.test(mine[0]) && /\bto-/.test(mine[0]) && /\bhover:from-/.test(mine[0]) && /\bhover:to-/.test(mine[0]), `${file}: ${name} has resting and hover stops`);
      assert.deepStrictEqual(scanClassString(mine[0], { file }), [], `${file}: the ${name} label is under 4.5:1 somewhere along its gradient`);
    }
  });

  it('lists every parent surface and every known deviation, and each still matches the source', () => {
    for (const e of PARENT_SURFACES) {
      const code = fs.readFileSync(path.join(webSrcDir, e.file), 'utf-8');
      assert.ok(code.includes(e.token), `${e.file} no longer has ${e.token}: drop the entry`);
      for (const cls of e.surface.split(/\s+/)) assert.ok(code.includes(cls), `${e.file}: the surface ${cls} the entry relies on is gone`);
      assert.ok(e.reason.length > 20);
    }
    for (const d of KNOWN_DEVIATIONS) {
      const code = fs.readFileSync(path.join(webSrcDir, d.file), 'utf-8');
      assert.ok(code.includes(d.token) && code.includes(d.fill), `${d.file} no longer has ${d.token} on ${d.fill}: ${d.card} is fixed, drop the entry`);
      assert.match(d.card, /^T\d+$/);
      assert.ok(d.why.length > 20);
    }
  });

  it('draws the skip link in white on cyan-700 (5.36:1), not cyan-600 (3.68:1)', () => {
    const css = fs.readFileSync(path.join(webSrcDir, 'index.css'), 'utf-8');
    const rule = /\.skip-link\s*\{([^}]*)\}/.exec(css)[1];
    const bg = /background-color:\s*#([0-9a-fA-F]{6})/.exec(rule)[1];
    const fg = /(?:^|[\s;])color:\s*#([0-9a-fA-F]{6})/.exec(rule)[1];
    assert.ok(ratio(toRgb(fg), toRgb(bg)) >= 4.5, `skip link ${fg} on ${bg} is ${ratio(toRgb(fg), toRgb(bg)).toFixed(2)}:1`);
  });

  it('draws the breadcrumb separator as a decorative, 4.5:1 character in both themes', () => {
    const page = fs.readFileSync(path.join(webSrcDir, 'pages', 'VisualizerPage.tsx'), 'utf-8');
    const sep = /<span className="([^"]*)" aria-hidden="true">\/<\/span>/.exec(page);
    assert.ok(sep, 'the "/" between "BGC Explorer" and the BGC id is aria-hidden');
    assert.deepStrictEqual(scanClassString(`bg-slate-50 dark:bg-dark-950 ${sep[1]}`).map((f) => f.token), []);
    assert.match(sep[1], /text-slate-500 dark:text-slate-400/);
  });

  it('chooses white or slate-950 ink for every class, role and tool fill so the label holds 4.5:1', async () => {
    const scales = await import('../utils/colorScales.ts');
    const fills = [
      ...Object.entries(scales.CLASS_COLORS).map(([k, v]) => [`class ${k}`, v]),
      ...Object.entries(scales.ROLE_COLORS).map(([k, v]) => [`role ${k}`, v.bg]),
      // T281: BGC Annotate's role fills (the chips, the gene table and the track coloured by BGC Annotate's role)
      ...Object.entries(scales.ANNOTATION_ROLE_COLORS).map(([k, v]) => [`BGC Annotate role ${k}`, v.bg]),
      ...Object.entries(scales.TOOL_COLORS).map(([k, v]) => [`tool ${k}`, v]),
      ['fallback', '#64748b'],
      ['fallback', '#06b6d4'],
    ];
    for (const [name, fill] of fills) {
      const ink = scales.readableTextColor(fill);
      assert.ok([scales.INK_LIGHT, scales.INK_DARK].includes(ink), name);
      const r = ratio(toRgb(ink.slice(1)), toRgb(fill.slice(1)));
      assert.ok(r >= 4.5, `${name}: ${ink} on ${fill} is ${r.toFixed(2)}:1`);
    }
    // the stored role ink is the helper's answer, so a chip never needs its own text-white
    for (const [name, role] of [...Object.entries(scales.ROLE_COLORS), ...Object.entries(scales.ANNOTATION_ROLE_COLORS)]) {
      assert.strictEqual(role.text, scales.readableTextColor(role.bg), name);
    }
    // the tool bars are drawn at 0.85 opacity over the page: white in light mode, dark-950 in dark mode, one ink per theme
    for (const [name, fill] of Object.entries(scales.TOOL_COLORS)) {
      for (const [surface, theme] of [['ffffff', 'light'], ['06090e', 'dark']]) {
        const ink = scales.readableTextColor(fill, { alpha: 0.85, surfaces: [`#${surface}`] });
        const blend = over(toRgb(fill.slice(1)), 0.85, toRgb(surface));
        assert.ok(ratio(toRgb(ink.slice(1)), blend) >= 4.5, `${name} (${theme}): ${ink} on ${fill} at 0.85 over #${surface}`);
      }
    }
    assert.deepStrictEqual(Object.keys(scales.INK_FILL_CLASS).sort(), [scales.INK_DARK, scales.INK_LIGHT].sort());
    assert.strictEqual(scales.INK_FILL_CLASS[scales.INK_LIGHT], 'fill-white');
    assert.strictEqual(scales.DARK_INK_FILL_CLASS[scales.INK_DARK], 'dark:fill-slate-950');
  });

  it('uses that ink at every place a label is drawn on a role, class or tool fill (no text-white on an inline background)', () => {
    for (const rel of ['components/inspector/GeneFeatureTable.tsx', 'components/inspector/SyntenyTab.tsx', 'components/visualizer/GenomicTrackCanvas.tsx', 'components/network/GcfNetworkGraph.tsx', 'components/annotation/AnnotationBadges.tsx']) {
      const code = fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
      for (const tag of allOpeningTags(code)) {
        const text = code.slice(tag.start, tag.end);
        if (/style=\{\{\s*backgroundColor:/.test(text)) {
          assert.doesNotMatch(text, /\btext-white\b/, `${rel}: a label on an inline fill takes its ink from readableTextColor`);
        }
      }
      for (const tag of allOpeningTags(code).filter((t) => t.name === 'text')) {
        assert.doesNotMatch(code.slice(tag.start, tag.end), /\bfill-(?:white|black)\b/, `${rel}: an SVG label on a coloured shape takes its ink from the fill`);
      }
    }
    const track = fs.readFileSync(path.join(webSrcDir, 'components/visualizer/GenomicTrackCanvas.tsx'), 'utf-8');
    assert.match(track, /fill=\{role\.text\}/, 'the locus tag on a gene arrow');
    assert.match(track, /\$\{INK_FILL_CLASS\[toolInkLight\]\} \$\{DARK_INK_FILL_CLASS\[toolInkDark\]\}/, 'the class label on a tool bar');
    assert.match(track, /readableTextColor\(toolColor, \{ alpha: 0\.85, surfaces: \['#ffffff'\] \}\)/);
    assert.match(track, /readableTextColor\(toolColor, \{ alpha: 0\.85, surfaces: \['#06090e'\] \}\)/);
    const synteny = fs.readFileSync(path.join(webSrcDir, 'components/inspector/SyntenyTab.tsx'), 'utf-8');
    assert.match(synteny, /const role = geneRole\(g, bgc\);\s+const ink = role\.text;/, 'the query gene labels');
    assert.match(synteny, /const REFERENCE_INK = readableTextColor\(REFERENCE_FILL\);/, 'the reference gene labels');
    assert.match(synteny, /fill=\{REFERENCE_FILL\}/);
    const gcf = fs.readFileSync(path.join(webSrcDir, 'components/network/GcfNetworkGraph.tsx'), 'utf-8');
    assert.match(gcf, /color: readableTextColor\(CLASS_COLORS\[selectedNode\.cluster_class\] \|\| '#64748b'\)/);
  });

  // ---- The keyboard focus ring (T143) -----------------------------------------------------------------------------
  // WCAG 2.2 SC 1.4.11 wants 3:1 for the focus indicator, and AGENTS.md says "the ring must reach 3:1 against the
  // surface in both themes" with the example ring `focus-visible:ring-2 focus-visible:ring-cyan-700
  // dark:focus-visible:ring-cyan-400` (the outline class beside it is the T155 describe's). The scan below reads every focus-state ring or
  // border colour class of an element, computes it from the same palette table as the text scan above (never by eye)
  // and fails on one that is under 3:1 on its surface, has no `dark:` counterpart, or touches a fill it cannot reach
  // 3:1 against without `ring-offset-2`. It reads ring and border classes only: the text scan never reads them.
  const FOCUS_RING_PAIR = 'focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400';
  const LIGHT_RING_SURFACES = [toRgb('ffffff'), colorOf('slate', 50), colorOf('slate', 100)]; // card, page, input / chip
  const DARK_RING_SURFACES = [colorOf('dark', 950), colorOf('dark', 900), colorOf('dark', 800)]; // page, card, input / chip
  const TERMINAL_SURFACES = [colorOf('slate', 900), colorOf('slate', 950)]; // the Progress page console, dark in both themes
  const FOCUS_COLOUR = /^((?:[a-z0-9[\]-]+:)*)(focus-visible|focus|focus-within):(ring|border)-([a-z]+)-(\d{2,3})(?:\/(\d{1,3}))?$/;
  const FOCUS_RING_WIDTH = /^(?:[a-z0-9[\]-]+:)*(?:focus-visible|focus|focus-within):ring-\d$/;
  const round2 = (n) => Math.round(n * 100) / 100;

  /**
   * The focus-state colours of one element's class text (every string of its opening tag). Returns the failing
   * findings: a ring or border colour under 3:1 on the light surfaces (white, slate-50, slate-100) or, for a `dark:`
   * one, on the dark ones (dark-950, dark-900, dark-800); a ring or border with no `dark:` counterpart (and a `dark:`
   * one with no light colour: Tailwind would draw its translucent default blue); a ring width with no colour; a ring
   * that touches a fill (resting, hover or `dark:`) it holds under 3:1 against, with no `focus-visible:ring-offset-2`
   * (the offset gap carries the surface), or an offset with no `dark:` colour (the default offset gap is white).
   * `terminal` judges the element on the always-dark terminal surfaces and asks for no `dark:` counterpart.
   */
  function scanFocusColours(text, { terminal = false } = {}) {
    const found = [];
    const words = text.match(/[A-Za-z0-9:/[\]._-]+/g) ?? [];
    const colours = [];
    for (const raw of words) {
      const m = FOCUS_COLOUR.exec(raw);
      if (!m) continue;
      const variants = m[1].split(':').filter(Boolean);
      if (variants.some((v) => !RESPONSIVE.has(v) && v !== 'dark')) continue; // hover:, group-*: not the focus indicator itself
      colours.push({
        raw,
        kind: m[3],
        dark: variants.includes('dark'),
        alpha: m[6] === undefined ? 1 : Number(m[6]) / 100,
        hue: m[4],
        shade: m[5],
        color: colorOf(m[4], m[5]),
      });
    }
    for (const kind of ['ring', 'border']) {
      const mine = colours.filter((c) => c.kind === kind);
      for (const c of mine) {
        if (!c.color) {
          found.push({ token: c.raw, why: `unknown colour "${c.hue}-${c.shade}": add the hue to PALETTE` });
          continue;
        }
        const surfaces = terminal ? TERMINAL_SURFACES : c.dark ? DARK_RING_SURFACES : LIGHT_RING_SURFACES;
        const worst = Math.min(...surfaces.map((s) => ratio(over(c.color, c.alpha, s), s)));
        if (worst < 3) {
          found.push({ token: c.raw, ratio: round2(worst), need: 3, on: terminal ? 'the dark terminal surfaces' : c.dark ? 'dark surfaces (dark-950/900/800)' : 'white / slate-50 / slate-100' });
        }
      }
      if (!terminal && mine.length && !mine.some((c) => c.dark)) {
        found.push({ token: mine[0].raw, why: `no dark: counterpart (${FOCUS_RING_PAIR.replace('ring', kind)}): the light colour is only judged on light surfaces` });
      }
      if (!terminal && mine.length && !mine.some((c) => !c.dark)) {
        found.push({ token: mine[0].raw, why: 'a dark: colour with no light-mode one: the ring falls back to Tailwind\'s translucent blue' });
      }
    }
    if (!colours.some((c) => c.kind === 'ring') && words.some((w) => FOCUS_RING_WIDTH.test(w))) {
      found.push({ token: words.find((w) => FOCUS_RING_WIDTH.test(w)), why: 'a ring width with no ring colour: Tailwind draws its translucent default blue' });
    }
    const rings = colours.filter((c) => c.kind === 'ring' && c.color);
    // element opacity dims the ring with the element (cyan-700 at opacity-60 over slate-50 measured 2.5:1): a dimmed element
    // that can take the focus returns to full opacity while it has it
    const dimmed = words.find((w) => /^(?:(?:sm|md|lg|xl|2xl):)*opacity-(?:\d|[1-9]\d)$/.test(w));
    if (rings.length && dimmed && !words.includes('focus-visible:opacity-100')) {
      found.push({ token: dimmed, why: `the ring is drawn through ${dimmed}: add focus-visible:opacity-100` });
    }
    if (rings.length && !terminal) {
      const fills = words.map(parseToken).filter((t) => t && FILL_KINDS.includes(t.kind) && t.color && !t.ignored);
      const surfaceBehind = (dark) => (dark ? colorOf('dark', 900) : toRgb('ffffff'));
      const fillsIn = (dark) =>
        FILL_KINDS.flatMap((kind) => {
          const own = fills.filter((t) => t.kind === kind && t.dark === dark);
          return own.length || !dark ? own : fills.filter((t) => t.kind === kind && !t.dark);
        });
      let touching = null;
      for (const dark of [false, true]) {
        const ring = rings.find((c) => c.dark === dark) ?? rings.find((c) => !c.dark);
        if (!ring) continue;
        for (const f of fillsIn(dark)) {
          const fill = over(f.color, f.alpha, surfaceBehind(dark));
          const r = ratio(over(ring.color, ring.alpha, surfaceBehind(dark)), fill);
          if (r < 3 && (!touching || r < touching.ratio)) touching = { fill: f.raw, ring: ring.raw, ratio: round2(r), dark };
        }
      }
      const offset = words.includes('focus-visible:ring-offset-2');
      const darkOffset = words.some((w) => /^dark:focus-visible:ring-offset-(?:dark-\d{3}|slate-\d{2,3}|black)$/.test(w));
      if (touching && !offset) {
        found.push({ token: touching.ring, ratio: touching.ratio, need: 3, on: `its own fill ${touching.fill}${touching.dark ? ' (dark mode)' : ''}: add focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900` });
      }
      if (offset && !darkOffset) {
        found.push({ token: 'focus-visible:ring-offset-2', why: 'an offset with no dark: colour (dark:focus-visible:ring-offset-dark-900): the default offset gap is white' });
      }
    }
    return found;
  }

  function scanFocusSource(code, file) {
    const clean = code.replace(/\/\*[\s\S]*?\*\//g, (m) => m.replace(/[^\n]/g, ' ')).replace(/^\s*\/\/.*$/gm, (m) => ' '.repeat(m.length));
    const tags = allOpeningTags(clean);
    const consoleStart = file.endsWith('ProgressPage.tsx') ? code.indexOf('LIVE STREAMING TERMINAL CONSOLE') : -1; // in the raw code: `clean` blanks the comment that holds the marker
    const units = tags.map((t) => ({ start: t.start, text: clean.slice(t.start, t.end), terminal: consoleStart >= 0 && t.start > consoleStart }));
    // a class list written outside any tag (a constant, a helper's return value)
    for (const lit of clean.matchAll(/(["'`])((?:\\.|(?!\1)[^\\\n])*)\1/g)) {
      if (!/\bfocus(?:-visible|-within)?:(?:ring|border)-/.test(lit[2])) continue;
      if (tags.some((t) => t.start <= lit.index && lit.index < t.end)) continue;
      units.push({ start: lit.index, text: lit[2], terminal: false });
    }
    const violations = [];
    for (const unit of units) {
      if (!/\bfocus(?:-visible|-within)?:(?:ring|border)-/.test(unit.text)) continue;
      for (const f of scanFocusColours(unit.text, { terminal: unit.terminal })) {
        const at = unit.start + Math.max(0, unit.text.indexOf(f.token));
        violations.push({ file, line: clean.slice(0, at).split('\n').length, ...f });
      }
    }
    return violations;
  }

  it('flags a focus ring under 3:1, without a dark: pair, or merged into its own fill (the scan itself)', () => {
    const failing = (classes, opts) => scanFocusColours(classes, opts).map((f) => f.token);
    // the card's numbers: cyan-500 is 2.43:1 on white (and 2.32 on slate-50), cyan-700 5.36:1
    const old = scanFocusColours('focus-visible:ring-2 focus-visible:ring-cyan-500 dark:focus-visible:ring-cyan-400');
    assert.deepStrictEqual(old.map((f) => f.token), ['focus-visible:ring-cyan-500']);
    assert.strictEqual(old[0].ratio, 2.22, 'the worst light surface is slate-100: 2.22:1');
    assert.deepStrictEqual(failing(`focus-visible:ring-2 ${FOCUS_RING_PAIR} focus-visible:outline-none`), [], 'the AGENTS.md example (ring pair + the outline class the build emits) passes');
    assert.deepStrictEqual(failing('focus:ring-2 focus:ring-cyan-500 dark:focus:ring-cyan-400'), ['focus:ring-cyan-500'], 'focus: is read like focus-visible:');
    // a light colour needs its dark pair, a dark one its light pair, a width needs a colour
    assert.deepStrictEqual(failing('focus-visible:ring-2 focus-visible:ring-cyan-700'), ['focus-visible:ring-cyan-700']);
    assert.deepStrictEqual(failing('focus-visible:ring-2 dark:focus-visible:ring-cyan-400'), ['dark:focus-visible:ring-cyan-400']);
    assert.deepStrictEqual(failing('focus-visible:ring-2 focus:outline-none'), ['focus-visible:ring-2']);
    // each theme is judged on its own surfaces: cyan-400 is 1.81:1 on white, cyan-900 is 2.11:1 on dark-900
    assert.deepStrictEqual(failing('focus-visible:ring-cyan-400 dark:focus-visible:ring-cyan-400'), ['focus-visible:ring-cyan-400']);
    assert.deepStrictEqual(failing('focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-900'), ['dark:focus-visible:ring-cyan-900']);
    // purple-500 (the starfish views) holds 3.61:1 on slate-100, the worst light surface; its dark pair is purple-400
    assert.deepStrictEqual(failing('focus-visible:ring-2 focus-visible:ring-purple-500 dark:focus-visible:ring-purple-400'), []);
    // a border that is the focus cue of an input is judged the same way
    assert.deepStrictEqual(failing('focus:border-cyan-500 dark:focus:border-cyan-400'), ['focus:border-cyan-500']);
    assert.deepStrictEqual(failing('focus:border-cyan-700 dark:focus:border-cyan-400'), []);
    assert.deepStrictEqual(failing('focus:border-cyan-700'), ['focus:border-cyan-700'], 'a border has no dark pair either');
    // hover and group variants are not the focus indicator
    assert.deepStrictEqual(failing('hover:ring-cyan-500 group-hover:ring-cyan-500'), []);
    // a ring that touches a fill it cannot reach 3:1 against needs the offset gap, and the gap needs a dark colour
    const onFill = (fill) => `${fill} text-white focus-visible:ring-2 ${FOCUS_RING_PAIR}`;
    assert.deepStrictEqual(failing(onFill('bg-cyan-700 hover:bg-cyan-800')), ['focus-visible:ring-cyan-700'], 'cyan-700 on a cyan-700 button is 1:1');
    const darkFill = scanFocusColours(onFill('bg-cyan-500 dark:bg-cyan-400'));
    assert.deepStrictEqual(darkFill.map((f) => [f.token, f.ratio]), [['dark:focus-visible:ring-cyan-400', 1]], 'the worst pair is dark mode: cyan-400 on a cyan-400 fill (light: cyan-700 on cyan-500 is 2.2:1)');
    assert.deepStrictEqual(failing(`${onFill('bg-cyan-700')} focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900`), []);
    assert.deepStrictEqual(failing(`${onFill('bg-cyan-700')} focus-visible:ring-offset-2`), ['focus-visible:ring-offset-2'], 'a white gap on a dark page');
    assert.deepStrictEqual(failing(onFill('bg-gradient-to-r from-purple-600 to-indigo-600')), ['focus-visible:ring-cyan-700']);
    assert.deepStrictEqual(failing(onFill('bg-slate-100 hover:bg-slate-200 dark:bg-dark-800')), [], 'a pale fill needs no gap: cyan-700 is 4.35:1 on slate-200');
    assert.deepStrictEqual(failing(onFill('bg-cyan-100 dark:bg-cyan-950/50')), []);
    // a dimmed element dims its ring: 2.5:1 at opacity-60, so it returns to full opacity while focused
    assert.deepStrictEqual(failing(`bg-slate-50 dark:bg-dark-950/60 opacity-60 focus-visible:ring-2 ${FOCUS_RING_PAIR}`), ['opacity-60']);
    assert.deepStrictEqual(failing(`bg-slate-50 dark:bg-dark-950/60 opacity-60 focus-visible:opacity-100 focus-visible:ring-2 ${FOCUS_RING_PAIR}`), []);
    assert.deepStrictEqual(failing(`bg-slate-50 dark:bg-dark-950/60 disabled:opacity-50 focus-visible:ring-2 ${FOCUS_RING_PAIR}`), [], 'a disabled control takes no focus');
    // the always-dark terminal: its ring is cyan-400 in both themes, a light-theme ring colour fails there
    assert.deepStrictEqual(failing('focus-visible:ring-2 focus-visible:ring-cyan-400', { terminal: true }), []);
    assert.deepStrictEqual(failing('focus-visible:ring-2 focus-visible:ring-cyan-900', { terminal: true }), ['focus-visible:ring-cyan-900'], 'a dark colour on the dark terminal');
    // an unknown hue is a failure, not a pass
    assert.ok(scanFocusColours('focus-visible:ring-chartreuse-600 dark:focus-visible:ring-cyan-400').some((f) => /unknown colour/.test(f.why)));
  });

  it('keeps every focus ring and focus border at 3:1 on its surface in both themes, with a dark: pair, and a gap where it meets a fill', () => {
    const violations = [];
    for (const file of getAllFiles(webSrcDir, ['.tsx', '.ts'])) {
      const rel = path.relative(webSrcDir, file);
      if (rel.startsWith('tests')) continue;
      violations.push(...scanFocusSource(fs.readFileSync(file, 'utf-8'), rel));
    }
    assert.strictEqual(
      violations.length,
      0,
      `Found ${violations.length} focus indicators under WCAG 2.2 SC 1.4.11 (3:1 on the surface in both themes; AGENTS.md: ${FOCUS_RING_PAIR}):\n` +
        violations.map((v) => `${v.file}:${v.line} ${v.token} ${v.ratio ?? ''}${v.need ? `/${v.need}` : ''} ${v.on ? `on ${v.on}` : (v.why ?? '')}`).join('\n'),
    );
  });

  it('draws the Progress page terminal ring in the dark colour and gives the panel the dark focus variable', () => {
    // The terminal (bg-slate-950 / bg-slate-900) is dark in both themes: the dark-theme ring (cyan-400, 9.88:1 on slate-900) is the one that
    // belongs there; the light-theme cyan-700 would still pass but only at 3.33:1.
    const progress = fs.readFileSync(path.join(webSrcDir, 'pages', 'ProgressPage.tsx'), 'utf-8');
    const terminal = progress.slice(progress.indexOf('LIVE STREAMING TERMINAL CONSOLE'));
    assert.match(terminal, /<div className="focus-on-dark bg-slate-950 /, 'the panel carries .focus-on-dark (the global outline reads --focus-ring)');
    const rings = terminal.match(/focus-visible:ring-(?:cyan|purple|emerald)-\d{3}\b/g) ?? [];
    assert.ok(rings.length >= 2, 'the Autoscroll and Copy buttons');
    assert.deepStrictEqual([...new Set(rings)], ['focus-visible:ring-cyan-400']);
    assert.deepStrictEqual(scanFocusSource(progress, 'pages/ProgressPage.tsx'), []);
  });

  it('keeps the focus token, the global outline, the SVG ring and the AGENTS.md example on one colour pair', () => {
    const token = /focus:\s*\{\s*DEFAULT:\s*'#([0-9a-fA-F]{6})'[^}]*?dark:\s*'#([0-9a-fA-F]{6})'/.exec(configText);
    assert.ok(token, 'tailwind.config.js defines the `focus` token ({ DEFAULT, dark })');
    const [light, dark] = [token[1].toLowerCase(), token[2].toLowerCase()];
    assert.strictEqual(light, PALETTE.cyan[SHADES.indexOf(700)], 'light: cyan-700');
    assert.strictEqual(dark, PALETTE.cyan[SHADES.indexOf(400)], 'dark: cyan-400');
    // 3:1 against every surface a ring sits on, in its own theme (the numbers of the card: 5.36 / 5.12 / 4.89 and 10.62 / 11.03)
    for (const s of LIGHT_RING_SURFACES) assert.ok(ratio(toRgb(light), s) >= 3, `the light focus colour on ${s}`);
    for (const s of DARK_RING_SURFACES) assert.ok(ratio(toRgb(dark), s) >= 3, `the dark focus colour on ${s}`);
    assert.ok(Math.abs(ratio(toRgb(light), toRgb('ffffff')) - 5.36) < 0.01);
    assert.ok(Math.abs(ratio(toRgb(dark), colorOf('dark', 900)) - 10.62) < 0.01);
    // the class pair of the example spells the same two colours
    const spelled = FOCUS_RING_PAIR.split(' ').map((w) => FOCUS_COLOUR.exec(w)).map((m) => colorOf(m[4], m[5]));
    assert.deepStrictEqual(spelled, [toRgb(light), toRgb(dark)]);
    // the global outline reads the same colours through one variable per theme, never a hex of its own
    const css = fs.readFileSync(path.join(webSrcDir, 'index.css'), 'utf-8');
    assert.match(css, /:root\s*\{\s*--focus-ring:\s*theme\('colors\.focus\.DEFAULT'\);\s*\}/);
    assert.match(css, /\.dark,\s*\.focus-on-dark\s*\{\s*--focus-ring:\s*theme\('colors\.focus\.dark'\);\s*\}/);
    const outline = /:focus-visible\s*\{([^}]*)\}/.exec(css);
    assert.ok(outline, 'the global :focus-visible rule stays');
    assert.match(outline[1], /outline:\s*2px solid var\(--focus-ring\)/);
    assert.doesNotMatch(outline[1], /#[0-9a-fA-F]{3,6}/, 'no literal colour in the global outline');
    // the SVG ring's focus stroke is the token too (class names `stroke-focus` / `stroke-focus-dark`), spelled once in the stroke table (T200)
    const svgRing = fs.readFileSync(path.join(webSrcDir, 'components', 'common', 'SvgFocusRing.tsx'), 'utf-8');
    assert.strictEqual(FOCUS_RING_STROKES.find((stroke) => stroke.name === 'focus').className, 'stroke-focus dark:stroke-focus-dark');
    assert.strictEqual(FOCUS_RING_STROKES.filter((stroke) => /stroke-focus\b/.test(stroke.className)).length, 1, 'one focus-coloured stroke');
    assert.doesNotMatch(svgRing, /stroke-cyan-500/);
    assert.doesNotMatch(fs.readFileSync(path.join(webSrcDir, 'utils', 'selectedStroke.ts'), 'utf-8'), /stroke-cyan-500/);
    // and the ring is the one AGENTS.md prescribes: the same pair on both lines of the example, the 3:1 sentence, no cyan-500
    const agents = fs.readFileSync(path.join(webDir, '..', 'AGENTS.md'), 'utf-8').split('\n');
    const examples = agents.filter((l) => l.includes('focus-visible:ring-2'));
    assert.strictEqual(examples.length, 2, 'the two example lines of AGENTS.md (accessible focus states, the focus-indicator test rule)');
    for (const line of examples) {
      assert.ok(line.includes(`focus-visible:ring-2 ${FOCUS_RING_PAIR}`), line);
      assert.doesNotMatch(line, /ring-cyan-500/);
    }
    assert.ok(examples.some((l) => l.includes('the ring must reach 3:1 against the surface in both themes')));
    // the rules that name cyan-500 as a ring are gone from the project guidance too
    for (const rel of [path.join('..', 'CLAUDE.md'), path.join('..', '.claude', 'rules', 'frontend.md'), path.join('..', 'README.md')]) {
      const text = fs.readFileSync(path.join(webDir, rel), 'utf-8');
      assert.doesNotMatch(text, /focus-visible:ring-cyan-500/, rel);
    }
  });

  // ---- The SVG ring's three strokes against the canvas and against every fill it can cross (T200) --------------------------
  // `stroke-white dark:stroke-dark-950` to the colour of each theme: a palette name from the table above, the `focus` token of
  // tailwind.config.js, the project's `dark-*` surfaces from the same file. Nothing here is a typed colour.
  const focusToken = /focus:\s*\{\s*DEFAULT:\s*'#([0-9a-fA-F]{6})'[^}]*?dark:\s*'#([0-9a-fA-F]{6})'/.exec(configText);
  function strokeTones(className) {
    const resolve = (cls) => {
      const m = /^(?:dark:)?stroke-(white|focus-dark|focus|[a-z]+-\d{2,3})$/.exec(cls);
      if (!m) return undefined;
      if (m[1] === 'white') return toRgb('ffffff');
      if (m[1] === 'focus') return toRgb(focusToken[1].toLowerCase());
      if (m[1] === 'focus-dark') return toRgb(focusToken[2].toLowerCase());
      const [hue, shade] = m[1].split(/-(?=\d)/);
      return colorOf(hue, shade);
    };
    const [light, dark] = className.split(' ');
    return { light: resolve(light), dark: resolve(dark) };
  }

  /** The Track's and the GCF network's canvases (the rects the figures paint), the scatter's card, the surfaces a ring is drawn over when no fill is under it. */
  const RING_CANVASES = {
    light: [toRgb('ffffff'), colorOf('slate', 50)],
    dark: [colorOf('dark', 950), colorOf('dark', 900)],
  };

  /** Every opaque fill a ring can cross: the Track's role fills, the class and tool colours (GCF nodes, Track 3), the scatter's pathway colours. */
  async function ringFills() {
    const scales = await import('../utils/colorScales.ts');
    const scatter = fs.readFileSync(path.join(webSrcDir, 'components', 'discovery', 'ChemicalSpaceScatter.tsx'), 'utf-8');
    const pathways = /const PATHWAY_COLORS[^=]*= \{([\s\S]*?)\};/.exec(scatter)?.[1] ?? '';
    const fills = [
      ...Object.entries(scales.ROLE_COLORS).map(([k, v]) => [`role ${k}`, v.bg]),
      // T281: the Track colours a gene by BGC Annotate's role too (utils/geneColour), and a gene with no summary in its neutral fill
      ...Object.entries(scales.ANNOTATION_ROLE_COLORS).map(([k, v]) => [`BGC Annotate role ${k}`, v.bg]),
      ['not in the BGC Annotate summary', '#cbd5e1'],
      ...Object.entries(scales.CLASS_COLORS).map(([k, v]) => [`class ${k}`, v]),
      ...Object.entries(scales.TOOL_COLORS).map(([k, v]) => [`tool ${k}`, v]),
      ...[...pathways.matchAll(/'?([\w -]+)'?: '(#[0-9a-fA-F]{6})'/g)].map((m) => [`pathway ${m[1].trim()}`, m[2]]),
    ];
    const seen = new Set();
    return fills.filter(([, hex]) => !seen.has(hex) && seen.add(hex)).map(([name, hex]) => ({ name, rgb: toRgb(hex.slice(1).toLowerCase()) }));
  }

  /** The fills over which none of `names` (strokes of the ring) holds `min`:1, in `theme`. A stroke is not drawn unless it is listed. */
  function fillsWithoutEdge(fills, theme, names, min = 3, strokes = FOCUS_RING_STROKES) {
    const tones = strokes.filter((st) => names.includes(st.name)).map((st) => strokeTones(st.className)[theme]);
    return fills.filter((f) => Math.max(...tones.map((t) => ratio(t, f.rgb))) < min).map((f) => f.name);
  }

  it('draws the SVG focus ring so that its neutral stroke, its keyline and its focus stroke hold what they must on the canvas in both themes', () => {
    const tones = Object.fromEntries(FOCUS_RING_STROKES.map(({ name, className }) => [name, strokeTones(className)]));
    for (const name of Object.keys(tones)) for (const theme of ['light', 'dark']) assert.ok(tones[name][theme], `${name}: a ${theme} colour that resolves`);
    // the neutral stroke holds 3:1 on every canvas of its theme: slate-900 on the light ones, white on the dark ones (the T143 numbers)
    for (const theme of ['light', 'dark']) for (const canvas of RING_CANVASES[theme]) {
      assert.ok(ratio(tones.neutral[theme], canvas) >= 3, `the neutral stroke on a ${theme} canvas`);
      assert.ok(ratio(tones.focus[theme], canvas) >= 3, `the focus stroke on a ${theme} canvas`);
    }
    // the keyline is the canvas colour: invisible over the plain canvas of each theme, the end of the scale opposite the neutral stroke
    for (const theme of ['light', 'dark']) {
      for (const canvas of RING_CANVASES[theme]) assert.ok(ratio(tones.keyline[theme], canvas) <= 1.1, `the keyline is the ${theme} canvas colour (1.1:1 at most against every canvas of its theme: invisible over it)`);
      assert.ok(ratio(tones.keyline[theme], tones.neutral[theme]) >= 17, `the keyline and the neutral stroke are the two ends of the scale (${theme})`);
    }
    assert.deepStrictEqual(tones.keyline.light, toRgb('ffffff'));
    assert.deepStrictEqual(tones.keyline.dark, colorOf('dark', 950));
    // the dark keyline is the colour the two figures paint their canvas with in the dark theme (`dark:fill-[#06090e]`), the Track's white one the light canvas
    for (const parts of [['visualizer', 'GenomicTrackCanvas.tsx'], ['network', 'GcfNetworkGraph.tsx']]) {
      const source = fs.readFileSync(path.join(webSrcDir, 'components', ...parts), 'utf-8');
      const canvas = /className="fill-(?:white|slate-50) dark:fill-\[#([0-9a-fA-F]{6})\]"/.exec(source);
      assert.ok(canvas, `${parts[1]}: the canvas rect has a light fill and a dark: pair`);
      assert.deepStrictEqual(toRgb(canvas[1].toLowerCase()), tones.keyline.dark, `${parts[1]}: the dark canvas is the keyline's colour`);
    }
  });

  it('holds 3:1 over every fill the ring can cross, in both themes: the keyline and the neutral stroke are the two ends of the scale (T200, the table of the card)', async () => {
    const fills = await ringFills();
    assert.ok(fills.length >= 12, `the fills: ${fills.map((f) => f.name)}`);
    const roles = fills.filter((f) => f.name.startsWith('role '));
    assert.ok(roles.length >= 6, 'the six role fills of the Track are in the table');
    for (const theme of ['light', 'dark']) {
      assert.deepStrictEqual(fillsWithoutEdge(fills, theme, ['neutral', 'keyline'], 3), [], `${theme}: every fill has an edge of 3:1 or more beside the ring`);
      assert.deepStrictEqual(fillsWithoutEdge(fills, theme, ['neutral', 'keyline'], 4.2), [], `${theme}: 4.2:1 or more (the two ends of the scale cannot be worse: a fill of luminance 0.25 reads 4.2 against one of them)`);
    }
    // the card's table: in the dark theme the white neutral stroke alone reads 2.15 to 2.54:1 on the tailoring, transport and regulator fills, so one tone is not enough;
    // in the light theme slate-900 alone held 3.75 or more on every role fill
    const roleNames = (list) => list.filter((n) => n.startsWith('role ')).sort();
    assert.deepStrictEqual(roleNames(fillsWithoutEdge(fills, 'dark', ['neutral'])), ['role regulator', 'role tailoring', 'role transport'], 'the neutral stroke alone, dark theme');
    assert.deepStrictEqual(roleNames(fillsWithoutEdge(fills, 'light', ['neutral'])), [], 'slate-900 alone, light theme');
    const neutralOnDark = Object.fromEntries(roles.map((f) => [f.name, ratio(strokeTones(FOCUS_RING_STROKES.find((st) => st.name === 'neutral').className).dark, f.rgb)]));
    assert.ok(Math.abs(neutralOnDark['role transport'] - 2.15) < 0.01 && Math.abs(neutralOnDark['role tailoring'] - 2.43) < 0.01 && Math.abs(neutralOnDark['role regulator'] - 2.54) < 0.01, JSON.stringify(neutralOnDark));
    // and the keyline is what reads there: dark #06090e against amber 9.3:1, against cyan 8.2:1, against emerald 7.9:1
    const keylineOnDark = (name) => ratio(strokeTones(FOCUS_RING_STROKES[0].className).dark, roles.find((f) => f.name === name).rgb);
    assert.ok(keylineOnDark('role transport') > 9 && keylineOnDark('role tailoring') > 8 && keylineOnDark('role regulator') > 7.5);
    // any opaque colour, not only the app's: the grey ramp and a grid over the RGB cube
    const probes = [];
    for (let v = 0; v < 256; v += 1) probes.push({ name: `grey ${v}`, rgb: [v, v, v] });
    for (let r = 0; r < 256; r += 15) for (let g = 0; g < 256; g += 15) for (let b = 0; b < 256; b += 15) probes.push({ name: `rgb ${r},${g},${b}`, rgb: [r, g, b] });
    for (const theme of ['light', 'dark']) assert.deepStrictEqual(fillsWithoutEdge(probes, theme, ['neutral', 'keyline'], 4.2).slice(0, 5), [], `${theme}: no colour at all is left without an edge of 4.2:1`);
  });

  it('fails a ring without the keyline, or with a keyline that is not the canvas colour, over the fills of the table (the scan itself, T200)', async () => {
    const fills = await ringFills();
    const without = FOCUS_RING_STROKES.filter((st) => st.name !== 'keyline');
    assert.ok(fillsWithoutEdge(fills, 'dark', ['neutral', 'keyline'], 3, without).length >= 3, 'the old ring (no keyline): the three fills of the card, dark theme');
    assert.deepStrictEqual(fillsWithoutEdge(fills, 'light', ['neutral', 'keyline'], 3, without), [], 'the old ring held in the light theme');
    const whiteKeyline = FOCUS_RING_STROKES.map((st) => (st.name === 'keyline' ? { ...st, className: 'stroke-white dark:stroke-white' } : st));
    assert.ok(fillsWithoutEdge(fills, 'dark', ['neutral', 'keyline'], 3, whiteKeyline).length >= 3, 'a keyline that is white in the dark theme is the neutral tone again');
    const slateKeyline = FOCUS_RING_STROKES.map((st) => (st.name === 'keyline' ? { ...st, className: 'stroke-slate-500 dark:stroke-slate-500' } : st));
    assert.ok(fillsWithoutEdge(fills, 'dark', ['neutral', 'keyline'], 4.2, slateKeyline).length > 0 || fillsWithoutEdge(fills, 'light', ['neutral', 'keyline'], 4.2, slateKeyline).length > 0, 'a mid-grey keyline has no fill it is better than the neutral stroke on');
  });

  // ---- Tailwind 3 class names and one focus indicator per element (T155) -----------------------------------------------
  // The project is on Tailwind 3.4 (package.json), where a Tailwind 4 spelling is a class that matches no rule: the
  // element silently has no shadow, no blur, no outline switch. T125 found `outline-hidden` (117 uses, the AGENTS.md
  // example), `shadow-xs`, `backdrop-blur-xs` and `drop-shadow-xs` that way. The tests below ask Tailwind itself (the
  // installed engine, this project's tailwind.config.js) whether a name draws a rule, so the list of v4-only names is
  // verified when the suite runs and cannot go stale or be guessed. T163 added the classes of two plugins the project
  // never installed (`tailwindcss-animate`, `tailwind-scrollbar`): they draw nothing in Tailwind 3 or 4 either, so the
  // same engine check covers them.
  describe('Tailwind 3 class names and one focus indicator per element (T155)', () => {
    const nodeRequire = createRequire(import.meta.url);
    const postcss = nodeRequire('postcss');
    const tailwindcss = nodeRequire('tailwindcss');
    const resolveConfig = nodeRequire('tailwindcss/resolveConfig');
    const tailwindVersion = nodeRequire('tailwindcss/package.json').version;
    let projectConfig = null;
    const loadConfig = async () => (projectConfig ??= (await import(pathToFileURL(path.join(webDir, 'tailwind.config.js')).href)).default);

    // A class name as it appears in a CSS selector: every character that is not a name character is escaped.
    const escapeClass = (name) => name.replace(/[^A-Za-z0-9_-]/g, (c) => `\\${c}`);

    /** Runs Tailwind over `names` and says which of them it drew a rule for (`has`), with the CSS it produced. */
    async function emitted(names) {
      const config = await loadConfig();
      const out = await postcss([tailwindcss({ ...config, content: [{ raw: names.join(' '), extension: 'html' }] })]).process('@tailwind utilities;', { from: undefined });
      const has = (name) => {
        const needle = `.${escapeClass(name)}`;
        for (let i = out.css.indexOf(needle); i !== -1; i = out.css.indexOf(needle, i + 1)) {
          if (!/[\w-]/.test(out.css[i + needle.length] ?? ' ')) return true;
        }
        return false;
      };
      return { css: out.css, has };
    }

    // Tailwind 4 spellings, each with the Tailwind 3.4 name of the same thing (null: no 3.4 name). `emitted` confirms
    // every entry (v4 name draws nothing, v3 name draws a rule) before the source is judged against the list.
    const V4_RENAMES = {
      'outline-hidden': 'outline-none',
      'shadow-xs': 'shadow-sm',
      'shadow-2xs': 'shadow-sm',
      'drop-shadow-xs': 'drop-shadow-sm',
      'drop-shadow-2xs': 'drop-shadow-sm',
      'blur-xs': 'blur-sm',
      'backdrop-blur-xs': 'backdrop-blur-sm',
      'rounded-xs': 'rounded-sm',
      'ring-3': 'ring',
      'inset-shadow-sm': null,
      'inset-ring': null,
      'text-shadow-sm': null,
      'bg-linear-to-r': 'bg-gradient-to-r',
      'bg-radial': null,
      'bg-conic': null,
    };
    // The class families of two plugins that `web/package.json` and `tailwind.config.js` do not have (T163): the shadcn
    // entrance classes of `tailwindcss-animate` and the `tailwind-scrollbar` classes. Nothing draws them, so a use is a
    // class that does nothing; the engine confirms that (and would stop confirming it the day a plugin is installed).
    // A CSS property such as `scrollbar-width:` is not a class and is not nominated.
    const PLUGIN_NAMES = [
      'animate-in',
      'animate-out',
      'fade-in',
      'fade-in-50',
      'fade-out',
      'zoom-in',
      'zoom-in-95',
      'zoom-out',
      'spin-in',
      'slide-in-from-top',
      'slide-in-from-top-2',
      'slide-in-from-bottom-4',
      'slide-in-from-left',
      'slide-in-from-right',
      'slide-out-to-top',
      'scrollbar',
      'scrollbar-thin',
      'scrollbar-none',
      'scrollbar-hide',
      'scrollbar-thumb-slate-800',
      'scrollbar-track-slate-100',
      'scrollbar-w-2',
    ];
    const PLUGIN_CANDIDATES = [
      /^animate-(?:in|out)$/,
      /^(?:fade|zoom|spin)-(?:in|out)(?:-\d+)?$/,
      /^slide-(?:in|out)-(?:from|to)-(?:top|bottom|left|right|start|end)(?:-\d+)?$/,
      /^scrollbar(?:-[\w.[\]/%-]+)?$/,
    ];
    // Tailwind 4 takes any integer or fraction where Tailwind 3 has a fixed scale: a numeric form is only v3 when the
    // engine's own theme has the key. These regexes only NOMINATE a class; the engine decides whether it is dead.
    const V4_CANDIDATES = [
      ...PLUGIN_CANDIDATES,
      /^outline-hidden$/,
      /^(?:drop-)?shadow-2?xs$/,
      /^(?:backdrop-)?blur-xs$/,
      /^rounded(?:-[a-z]{1,2})?-xs$/,
      /^(?:inset-shadow|text-shadow)-/,
      /^inset-ring(?:-|$)/,
      /^ring-3$/,
      /^bg-(?:linear|radial|conic)(?:-|$)/,
      /^-?scale(?:-[xyz])?-\d+$/,
      /^aspect-\d+\/\d+$/,
      /^(?:bg|text|border|ring|fill|stroke|from|via|to|divide|outline|shadow|decoration|accent|caret)-[a-z]+(?:-\d{2,3})?\/\d{1,3}$/,
    ];
    const VARIANTS = /^(?:[A-Za-z0-9[\]&>*.=_-]+:)+/;
    const baseName = (token) => token.replace(VARIANTS, '').replace(/^!/, '');
    const stripComments = (code) =>
      code.replace(/\/\*[\s\S]*?\*\//g, (m) => m.replace(/[^\n]/g, ' ')).replace(/^\s*\/\/.*$/gm, (m) => ' '.repeat(m.length));

    /** Tokens of `code` (comments blanked) that look like a Tailwind 4-only class, with their line. */
    function v4Candidates(code) {
      const clean = stripComments(code);
      const found = [];
      for (const m of clean.matchAll(/[A-Za-z0-9:/[\]._!%-]+/g)) {
        const base = baseName(m[0]);
        if (V4_CANDIDATES.some((rx) => rx.test(base))) {
          found.push({ token: m[0], base, line: clean.slice(0, m.index).split('\n').length });
        }
      }
      return found;
    }

    // Uses that stay, each with the card that owns them. A count is pinned: a new use fails, and a fixed one fails
    // until its row is deleted here. Empty since T163: its six rows were spelled so the build draws them or dropped
    // (`aspect-4/3` and `scale-102` drew nothing and moved no box, so they went; the scatter point's hover scale is
    // `hover:scale-[1.3]` with its own transform box and origin, checked below).
    const KNOWN_V4_USES = [];

    it('knows which Tailwind 4 names the installed Tailwind 3.4 draws nothing for, and the 3.4 name of each', async () => {
      assert.match(tailwindVersion, /^3\./, `Tailwind ${tailwindVersion} is installed: this list is about the 3.x engine; review V4_RENAMES for the upgrade`);
      const names = Object.entries(V4_RENAMES).flatMap(([v4, v3]) => (v3 ? [v4, v3] : [v4]));
      const out = await emitted(names);
      for (const [v4, v3] of Object.entries(V4_RENAMES)) {
        assert.ok(!out.has(v4), `${v4} draws a rule in Tailwind ${tailwindVersion}: it is no longer v4-only, drop it from V4_RENAMES`);
        if (v3) assert.ok(out.has(v3), `${v3} (the 3.4 name of ${v4}) draws no rule`);
      }
      // the variant forms the app writes, and what Tailwind 3.4 draws for the name that does the job
      const variants = await emitted(['focus-visible:outline-hidden', 'focus:outline-hidden', 'focus-visible:outline-none', 'focus:outline-none', 'dark:bg-cyan-500/8', 'dark:bg-cyan-500/[0.08]', 'bg-white/98', 'bg-white/[0.98]', 'scale-102', 'scale-[1.02]', 'aspect-4/3', 'aspect-[4/3]']);
      for (const dead of ['focus-visible:outline-hidden', 'focus:outline-hidden', 'dark:bg-cyan-500/8', 'bg-white/98', 'scale-102', 'aspect-4/3']) assert.ok(!variants.has(dead), `${dead} draws a rule`);
      for (const live of ['focus-visible:outline-none', 'focus:outline-none', 'dark:bg-cyan-500/[0.08]', 'bg-white/[0.98]', 'scale-[1.02]', 'aspect-[4/3]']) assert.ok(variants.has(live), `${live} draws no rule`);
      // the classes of the two plugins the project never installed draw nothing, with or without a variant
      const plugin = await emitted([...PLUGIN_NAMES, 'md:animate-in', 'dark:scrollbar-thumb-slate-700', 'hover:scrollbar-thin']);
      for (const name of [...PLUGIN_NAMES, 'md:animate-in', 'dark:scrollbar-thumb-slate-700', 'hover:scrollbar-thin']) {
        assert.ok(!plugin.has(name), `${name} draws a rule: a plugin that provides it is installed, so drop it from PLUGIN_NAMES and its candidates`);
      }
      // what the scatter point's hover scale is made of: a scale and a transform origin on an SVG shape
      const svgScale = await emitted(['hover:scale-[1.3]', 'focus-visible:scale-[1.3]', 'origin-center', '[transform-box:fill-box]', 'transition-transform', 'motion-reduce:transition-none']);
      for (const live of ['hover:scale-[1.3]', 'focus-visible:scale-[1.3]', 'origin-center', '[transform-box:fill-box]', 'transition-transform', 'motion-reduce:transition-none']) assert.ok(svgScale.has(live), `${live} draws no rule`);
      assert.match(svgScale.css, /transform-box:\s*fill-box/);
      assert.match(svgScale.css, /transform-origin:\s*center/);
      // the integer forms: Tailwind 3's own scale decides (a numeric form is v3 only where the theme has the key)
      const theme = resolveConfig(await loadConfig()).theme;
      assert.ok('105' in theme.scale && !('102' in theme.scale) && !('130' in theme.scale), 'scale: 3.4 has 105, not 102 or 130');
      assert.ok(!Object.keys(theme.aspectRatio).some((k) => /\d+\/\d+/.test(k)), 'aspect-ratio: 3.4 names auto, square and video only');
      assert.ok('95' in theme.opacity && !('98' in theme.opacity) && !('8' in theme.opacity), 'opacity: 3.4 has /95, not /98 or /8');
    });

    it('nominates every plugin class name (with or without a variant), and no CSS property or pseudo-element', () => {
      const withVariants = [...PLUGIN_NAMES, 'md:animate-in', 'dark:scrollbar-thumb-slate-700', 'motion-safe:fade-in'];
      assert.deepStrictEqual(
        v4Candidates(withVariants.join(' ')).map((c) => c.token),
        withVariants,
        'PLUGIN_CANDIDATES must nominate every PLUGIN_NAMES entry, or a use of it is never checked',
      );
      const css = '::-webkit-scrollbar-thumb:hover { background: red; }\n.dark ::-webkit-scrollbar { width: 6px; }\nhtml { scrollbar-width: thin; scrollbar-color: red blue; scroll-behavior: smooth; }';
      assert.deepStrictEqual(v4Candidates(css), [], 'a native scrollbar rule is not a plugin class');
      // a class name inside a comment is not a use
      assert.deepStrictEqual(v4Candidates('/* animate-in fade-in */\n// scrollbar-thin\nconst a = 1;'), []);
    });

    // A CSS transform on an SVG shape scales around the SVG origin (the corner of the <svg>), not around the shape: a
    // scale on a chart's circle would send it across the figure (the scatter's `hover:scale-130` of T155's list, spelled
    // `hover:scale-[1.3]` in T163, needs the two classes beside it). Returns `{ file, line, tag, token }` for each
    // shape whose class string has a scale and lacks either one.
    const SVG_SHAPES = new Set(['g', 'circle', 'ellipse', 'rect', 'path', 'line', 'polygon', 'polyline', 'text', 'tspan', 'use', 'image']);
    const SCALE_UTILITY = /^-?scale(?:-[xy])?-/;
    function svgScalesWithoutOrigin(code, file = 'x.tsx') {
      const ts = nodeRequire('typescript');
      const sf = ts.createSourceFile(file, code, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
      const found = [];
      const visit = (node) => {
        const opening = ts.isJsxSelfClosingElement(node) ? node : ts.isJsxOpeningElement(node) ? node : null;
        if (opening && SVG_SHAPES.has(opening.tagName.getText(sf))) {
          const cls = opening.attributes.properties.find((a) => ts.isJsxAttribute(a) && a.name.getText(sf) === 'className');
          if (cls?.initializer) {
            const tokens = [...cls.initializer.getText(sf).matchAll(/[A-Za-z0-9:/[\]._!%-]+/g)].map((m) => m[0]);
            // both unprefixed: they must hold in every state the scale is applied in
            const hasOrigin = tokens.includes('[transform-box:fill-box]') && tokens.includes('origin-center');
            if (!hasOrigin) {
              for (const token of tokens) {
                if (SCALE_UTILITY.test(baseName(token))) found.push({ file, line: sf.getLineAndCharacterOfPosition(opening.getStart(sf)).line + 1, tag: opening.tagName.getText(sf), token });
              }
            }
          }
        }
        ts.forEachChild(node, visit);
      };
      visit(sf);
      return found;
    }

    it('gives every SVG shape that scales a transform box and origin of its own', () => {
      const bad = [];
      for (const file of getAllFiles(webSrcDir, ['.tsx'])) {
        const rel = path.relative(webSrcDir, file);
        if (rel.startsWith('tests')) continue;
        bad.push(...svgScalesWithoutOrigin(fs.readFileSync(file, 'utf-8'), rel));
      }
      assert.deepStrictEqual(
        bad.map((b) => `${b.file}:${b.line} <${b.tag}> ${b.token}`),
        [],
        'a scale on an SVG shape moves it around the SVG origin: add [transform-box:fill-box] and origin-center to the same class string',
      );
      // the scan reads what it should: the scatter point is the one shape that scales, and it carries both
      const scatter = fs.readFileSync(path.join(webSrcDir, 'components/discovery/ChemicalSpaceScatter.tsx'), 'utf-8');
      assert.match(scatter, /className="[^"]*\borigin-center\b[^"]*\[transform-box:fill-box\][^"]*\bhover:scale-\[1\.3\][^"]*\bfocus-visible:scale-\[1\.3\]/);
      assert.match(scatter, /motion-reduce:transition-none/, 'the hover scale is a transition: reduced motion makes it instant');
      // and fails the shapes it should
      assert.strictEqual(svgScalesWithoutOrigin('const a = <circle className="hover:scale-[1.3] transition-transform" />;').length, 1);
      assert.strictEqual(svgScalesWithoutOrigin('const a = <g className={`x ${y ? "scale-105" : ""}`}></g>;').length, 1);
      assert.strictEqual(svgScalesWithoutOrigin('const a = <circle className="origin-center hover:scale-[1.3]" />;').length, 1, 'the transform box is missing');
      assert.strictEqual(svgScalesWithoutOrigin('const a = <circle className="[transform-box:fill-box] origin-center hover:scale-[1.3] focus-visible:scale-[1.3]" />;').length, 0);
      assert.strictEqual(svgScalesWithoutOrigin('const a = <div className="scale-105" />;').length, 0, 'an HTML box scales around its centre');
      assert.strictEqual(svgScalesWithoutOrigin('const a = <svg className="hover:scale-105" />;').length, 0, 'the root <svg> is a box like any other');
    });

    it('uses no Tailwind 4-only class anywhere in the running app (the 3.4 engine draws nothing for it)', async () => {
      const seen = [];
      for (const file of getAllFiles(webSrcDir, ['.tsx', '.ts', '.css', '.html'])) {
        const rel = path.relative(webSrcDir, file);
        if (rel.startsWith('tests')) continue;
        for (const c of v4Candidates(fs.readFileSync(file, 'utf-8'))) seen.push({ file: rel, ...c });
      }
      const index = path.join(webDir, 'index.html');
      if (fs.existsSync(index)) for (const c of v4Candidates(fs.readFileSync(index, 'utf-8'))) seen.push({ file: 'index.html', ...c });
      // the engine, not the regexes, says whether a candidate is dead
      const out = await emitted([...new Set(seen.map((s) => s.token))]);
      const dead = seen.filter((s) => !out.has(s.token));
      const known = new Map(KNOWN_V4_USES.map((k) => [`${k.file}|${k.token}`, k]));
      const counts = new Map();
      const unexpected = [];
      for (const d of dead) {
        const key = `${d.file}|${d.token}`;
        if (known.has(key)) counts.set(key, (counts.get(key) ?? 0) + 1);
        else unexpected.push(d);
      }
      assert.deepStrictEqual(
        unexpected.map((d) => `${d.file}:${d.line} ${d.token}${V4_RENAMES[d.base] ? ` (Tailwind 3.4: ${V4_RENAMES[d.base]})` : ''}`),
        [],
        'Tailwind 3.4 draws nothing for these classes: use the 3.4 name (V4_RENAMES), an arbitrary value such as bg-white/[0.98], scale-[1.02], aspect-[4/3], or drop it (animate-in, fade-in, zoom-in-*, slide-in-from-* and scrollbar-* belong to plugins the project does not install: write the effect in index.css, or leave it out)',
      );
      for (const k of KNOWN_V4_USES) {
        assert.strictEqual(counts.get(`${k.file}|${k.token}`) ?? 0, k.count, `${k.file} ${k.token}: pinned at ${k.count} (${k.card}); a fixed use is deleted from KNOWN_V4_USES, a new one is refused`);
      }
    });

    it('draws focus-visible:outline-none as Tailwind 3 spells it: a transparent outline that wins over the global rule and that forced-colours mode still draws', async () => {
      const out = await emitted(['focus-visible:outline-none', 'focus:outline-none']);
      assert.match(out.css, /\.focus-visible\\:outline-none:focus-visible\s*\{\s*outline:\s*2px solid transparent;\s*outline-offset:\s*2px;?\s*\}/);
      assert.match(out.css, /\.focus\\:outline-none:focus\s*\{\s*outline:\s*2px solid transparent;\s*outline-offset:\s*2px;?\s*\}/);
      // `outline: none` would take the forced-colours cue away too: neither class may be spelled that way
      assert.doesNotMatch(out.css, /outline:\s*none/);
      // a class plus a pseudo-class (0,2,0) beats the global `:focus-visible` (0,1,0) with no !important
      const css = fs.readFileSync(path.join(webSrcDir, 'index.css'), 'utf-8');
      const global = /(^|\n)\s*:focus-visible\s*\{([^}]*)\}/.exec(css);
      assert.ok(global, 'the global :focus-visible rule is the one indicator of an element that declares no ring');
      assert.match(global[2], /outline:\s*2px solid var\(--focus-ring\)/);
      assert.doesNotMatch(global[2], /!important/, 'an !important outline would win over focus-visible:outline-none');
    });

    // Every focusable element has ONE indicator: a ring (and `outline-none`, so the global outline does not draw beside
    // it), or the global outline alone. An element that switches the outline off must keep a ring of its own (the 7
    // inputs and selects whose only other cue is a 1 px border colour change were found by this), and an element with a
    // ring must switch the outline off (T155 measured both indicators on every ringed button before the fix).
    const OUTLINE_OFF = /(?:^|[^\w-])(?:focus|focus-visible):outline-none(?![\w-])/;
    const RING_COLOUR = /(?:^|[^\w-])(?:focus|focus-visible):ring-(?!offset)[a-z]+-\d{2,3}/;

    /** The class texts of `code`: every opening tag, and every string literal with a ring that sits outside a tag. */
    function ringUnits(code) {
      const clean = stripComments(code);
      const tags = allOpeningTags(clean);
      const units = tags.map((t) => ({ start: t.start, text: clean.slice(t.start, t.end), tag: t.name }));
      for (const lit of clean.matchAll(/(["'`])((?:\\.|(?!\1)[^\\\n])*)\1/g)) {
        if (!/\bfocus(?:-visible)?:(?:ring|outline)-/.test(lit[2])) continue;
        if (tags.some((t) => t.start <= lit.index && lit.index < t.end)) continue;
        units.push({ start: lit.index, text: lit[2], tag: null });
      }
      return units.map((u) => ({ ...u, line: clean.slice(0, u.start).split('\n').length }));
    }
    // The only two elements allowed to drop the outline with no ring: a landmark that takes the focus from the skip link, and the
    // genomic track's card, which takes it from a click on the canvas (T206) so that the track's keys answer after one. Both are
    // `tabIndex={-1}` (never a tab stop) and operate nothing: a control inside the card keeps its own ring.
    const isProgrammaticFocusTarget = (u) =>
      /tabIndex=\{-1\}/.test(u.text) && (u.tag === 'main' || (u.tag === 'div' && /\bref=\{containerRef\}/.test(u.text)));

    function focusIndicatorFindings(code) {
      const found = [];
      for (const u of ringUnits(code)) {
        const off = OUTLINE_OFF.test(u.text);
        const ring = RING_COLOUR.test(u.text);
        if (off && !ring && !isProgrammaticFocusTarget(u)) found.push({ line: u.line, why: 'drops the outline and draws no ring: no focus indicator is left' });
        if (ring && !off) found.push({ line: u.line, why: 'draws a ring and keeps the global outline: two indicators (add focus-visible:outline-none)' });
      }
      return found;
    }

    it('flags an element that drops the outline without a ring, and a ring that keeps the outline (the scan itself)', () => {
      const f = (cls, tag = 'button') => focusIndicatorFindings(`<${tag} className="${cls}">x</${tag}>`).map((x) => x.why.split(':')[0]);
      assert.deepStrictEqual(f(`focus-visible:ring-2 ${FOCUS_RING_PAIR} focus-visible:outline-none`), []);
      assert.deepStrictEqual(f(`focus:outline-none focus-visible:ring-2 ${FOCUS_RING_PAIR} focus:border-cyan-700 dark:focus:border-cyan-400`, 'input'), []);
      assert.deepStrictEqual(f('focus:outline-none focus:border-cyan-700 dark:focus:border-cyan-400', 'input'), ['drops the outline and draws no ring']);
      assert.deepStrictEqual(f(`focus-visible:ring-2 ${FOCUS_RING_PAIR}`), ['draws a ring and keeps the global outline']);
      assert.deepStrictEqual(f('focus-visible:ring-2 focus-visible:outline-none'), ['drops the outline and draws no ring'], 'a width is not a ring colour');
      assert.deepStrictEqual(f('p-2 text-sm'), [], 'an element with neither keeps the global outline: one indicator');
      assert.deepStrictEqual(f('focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900 focus-visible:outline-none'), ['drops the outline and draws no ring'], 'an offset is not a ring');
      assert.strictEqual(f('focus:outline-none', 'main').length, 1);
      assert.deepStrictEqual(focusIndicatorFindings('<main id="main-content" tabIndex={-1} className="flex-1 focus:outline-none">x</main>'), [], 'the skip link target is no control');
      // the track's card (T206) is the second one, and only as `tabIndex={-1}` with the track's own `ref`
      assert.deepStrictEqual(focusIndicatorFindings('<div ref={containerRef} tabIndex={-1} className="p-5 focus:outline-none">x</div>'), [], 'the card of the track takes a click\'s focus and operates nothing');
      assert.strictEqual(focusIndicatorFindings('<div tabIndex={-1} className="p-5 focus:outline-none">x</div>').length, 1, 'any other div that drops the outline needs a ring');
      assert.strictEqual(focusIndicatorFindings('<div ref={containerRef} tabIndex={0} className="p-5 focus:outline-none">x</div>').length, 1, 'a tab stop is a control');
      assert.strictEqual(focusIndicatorFindings('<div ref={containerRef} className="p-5 focus:outline-none">x</div>').length, 1);
      // a ring list written outside any tag (a constant) is judged too
      assert.strictEqual(focusIndicatorFindings(`const BTN = 'focus-visible:ring-2 ${FOCUS_RING_PAIR}';`).length, 1);
    });

    it('gives every element one focus indicator: a ring with focus-visible:outline-none, or the global outline alone', () => {
      const violations = [];
      for (const file of getAllFiles(webSrcDir, ['.tsx'])) {
        const rel = path.relative(webSrcDir, file);
        if (rel.startsWith('tests')) continue;
        for (const v of focusIndicatorFindings(fs.readFileSync(file, 'utf-8'))) violations.push(`${rel}:${v.line} ${v.why}`);
      }
      assert.deepStrictEqual(violations, []);
    });

    it('has exactly two elements that drop the outline with no ring: <main> and the track\'s card, both tabIndex -1', () => {
      const found = [];
      for (const file of getAllFiles(webSrcDir, ['.tsx'])) {
        const rel = path.relative(webSrcDir, file).split(path.sep).join('/');
        if (rel.startsWith('tests')) continue;
        for (const u of ringUnits(fs.readFileSync(file, 'utf-8'))) {
          if (OUTLINE_OFF.test(u.text) && !RING_COLOUR.test(u.text)) {
            assert.ok(isProgrammaticFocusTarget(u), `${rel}:${u.line}`);
            found.push(`${rel}:${u.tag}`);
          }
        }
      }
      assert.deepStrictEqual(found.sort(), ['App.tsx:main', 'components/visualizer/GenomicTrackCanvas.tsx:div']);
    });

    it('keeps a ring beside the border change of every input and select that switches its outline off', () => {
      let inputs = 0;
      for (const file of getAllFiles(webSrcDir, ['.tsx'])) {
        const rel = path.relative(webSrcDir, file);
        if (rel.startsWith('tests')) continue;
        for (const u of ringUnits(fs.readFileSync(file, 'utf-8'))) {
          if (!['input', 'select', 'textarea'].includes(u.tag ?? '')) continue;
          if (!OUTLINE_OFF.test(u.text)) continue;
          inputs++;
          assert.match(u.text, new RegExp(`focus-visible:ring-2 ${FOCUS_RING_PAIR.replace(/[-:]/g, (c) => `\\${c}`)}`), `${rel}:${u.line}: a field whose outline is off keeps the ring pair (a 1 px border change alone is no 3:1 indicator in forced-colours mode)`);
        }
      }
      assert.ok(inputs >= 7, `the explorer filters, the gene table search and the GCF toolbar: ${inputs} fields found`);
    });
  });

  // ---- Element opacity, neutral icons, the pending stage card (T157) ---------------------------------------------------
  // An element's `opacity` blends everything inside it with what is behind it: the Progress page's pending stage cards were
  // drawn at `opacity-60`, which took their text (slate-600 / slate-400, 7.6:1 and 7.8:1 at full opacity) to 2.82:1 and
  // 3.40:1, the clock icon to 2.26:1 and the focus ring with it, and no class scan above could see it (it reads colours,
  // never an opacity). The scan below reads the source with the TypeScript parser the build already uses and refuses a
  // dimming class on an element that holds text or an informative icon.
  describe('Element opacity and the pending stage card (T157)', () => {
    const ts = createRequire(import.meta.url)('typescript');

    // `opacity-60`, `opacity-[0.6]` and `animate-pulse` (Tailwind's keyframes take the element to opacity .5 at their midpoint),
    // with only variants that always apply: a `disabled:` control takes no focus and is exempt from SC 1.4.3, a `hover:` or
    // `group-hover:` dimming lasts while the pointer is on it, `focus-visible:opacity-100` is the way back.
    const DIMMING = /^((?:(?:sm|md|lg|xl|2xl|dark|motion-safe):)*)(?:opacity-(\d{1,3})|opacity-\[([0-9.]+)\]|(animate-pulse))$/;
    const dimmingWords = (text) =>
      (text.match(/[A-Za-z0-9:/[\]._-]+/g) ?? []).flatMap((raw) => {
        const m = DIMMING.exec(raw);
        if (!m) return [];
        const level = m[4] ? 50 : m[2] !== undefined ? Number(m[2]) : Number(m[3]) * 100;
        // opacity-0 hides an element until a state shows it (the SVG focus ring, `opacity-0 group-focus-visible:opacity-100`):
        // nothing is drawn at rest, and what is drawn is at full opacity
        return level > 0 && level < 100 ? [{ raw, level }] : [];
      });

    /**
     * Every element of `code` (a TSX/TS source) that is dimmed and holds text or an informative icon, as `{ file, line,
     * token, why }`. Dimmed: an `opacity-N` (N < 100) / `animate-pulse` class in any string of its `className` (a
     * conditional or a `cn(...)` too), a JSX `opacity={0.5}` attribute, a `style` with an `opacity`. Holds content: JSX text
     * or an expression among its descendants (an expression may be text: counted), a component that is not a lucide icon
     * (it may render text), an `aria-label`, or a lucide icon with an `aria-label`, `title` or `role="img"`. A bare icon or
     * shape is decoration. A class list written outside any JSX attribute is reported too: what it dims cannot be told.
     */
    function scanOpacity(code, file = 'x.tsx') {
      const sf = ts.createSourceFile(file, code, ts.ScriptTarget.Latest, true, file.endsWith('.tsx') ? ts.ScriptKind.TSX : ts.ScriptKind.TS);
      const lucide = lucideNames(code);
      const found = [];
      const lineOf = (node) => sf.getLineAndCharacterOfPosition(node.getStart(sf)).line + 1;
      const opening = (el) => (ts.isJsxElement(el) ? el.openingElement : el);
      const attrs = (el) => opening(el).attributes.properties.filter(ts.isJsxAttribute);
      const attr = (el, name) => attrs(el).find((a) => a.name.getText(sf) === name);
      const tagName = (el) => opening(el).tagName.getText(sf);
      const holdsContent = (el) => {
        const tag = tagName(el);
        if (lucide.has(tag)) return !!(attr(el, 'aria-label') || attr(el, 'title') || attr(el, 'role'));
        if (attr(el, 'aria-label')) return true;
        if (/^[A-Z]/.test(tag)) return true; // a component: it may render text
        if (!ts.isJsxElement(el)) return false;
        return el.children.some((child) => {
          if (ts.isJsxText(child)) return child.text.trim() !== '';
          if (ts.isJsxExpression(child)) return !!child.expression;
          return ts.isJsxElement(child) || ts.isJsxSelfClosingElement(child) ? holdsContent(child) : false;
        });
      };
      const ownerOf = (attribute) => {
        const open = attribute.parent.parent;
        return ts.isJsxOpeningElement(open) ? open.parent : open;
      };
      const report = (el, token, why) => found.push({ file, line: lineOf(el), token, why });
      const visit = (node) => {
        if (ts.isJsxAttribute(node)) {
          const name = node.name.getText(sf);
          const value = node.initializer;
          if (name === 'opacity' && value) {
            const literal = ts.isJsxExpression(value) ? value.expression : value;
            const level = literal && (ts.isNumericLiteral(literal) || ts.isStringLiteral(literal)) ? Number(literal.text) : NaN;
            if (!(level >= 1) && holdsContent(ownerOf(node))) report(ownerOf(node), `opacity=${value.getText(sf)}`, 'a JSX opacity attribute on an element that holds text');
          }
          if (name === 'style' && value && /\bopacity\s*:/.test(value.getText(sf)) && holdsContent(ownerOf(node))) {
            report(ownerOf(node), 'style opacity', 'an inline opacity on an element that holds text');
          }
        }
        if (ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node) || ts.isTemplateHead(node) || ts.isTemplateMiddle(node) || ts.isTemplateTail(node)) {
          const words = dimmingWords(node.text);
          if (words.length) {
            let owner = null;
            for (let n = node.parent; n; n = n.parent) {
              if (ts.isJsxAttribute(n)) {
                owner = ownerOf(n);
                break;
              }
            }
            for (const w of words) {
              if (!owner) report(node, w.raw, 'a class list outside JSX: say which element it dims, or write it where the element is');
              else if (holdsContent(owner)) report(owner, w.raw, `<${tagName(owner)}> holds text or an informative icon`);
            }
          }
        }
        ts.forEachChild(node, visit);
      };
      visit(sf);
      return found;
    }

    // A dimmed element that holds text and is known and owed to another card: `uses` is how many there are in the file, so a
    // new one fails, and one that was fixed fails until its entry is dropped (the test below). Empty since T172 gave the
    // three running-job pulses (the header pill, the Progress status pill, the running tool card) a halo that is not the text.
    const OPACITY_ALLOWED = [];

    it('flags a dimmed element that holds text or an informative icon, and nothing that is not (the scan itself)', () => {
      const tokens = (code) => scanOpacity(code).map((f) => f.token);
      // the card: opacity-60 on the stage card took its text to 2.82:1
      assert.deepStrictEqual(tokens('const A = () => <button type="button" className="p-4 border opacity-60 focus-visible:opacity-100"><span>the Chemical Classification step</span></button>;'), ['opacity-60']);
      assert.deepStrictEqual(tokens('const A = () => <div className={`p-3 ${done ? "bg-white" : "bg-slate-50 opacity-70"}`}>{label}</div>;'), ['opacity-70'], 'a conditional string of the className');
      assert.deepStrictEqual(tokens('const A = () => <div className={cn("p-3", dim && "opacity-[0.6]")}><p>text</p></div>;'), ['opacity-[0.6]'], 'a cn() call and an arbitrary value');
      assert.deepStrictEqual(tokens('const A = () => <div className="sm:opacity-50 dark:opacity-40"><p>text</p></div>;'), ['sm:opacity-50', 'dark:opacity-40'], 'responsive and dark variants always apply');
      assert.deepStrictEqual(tokens('const A = () => <div className="animate-pulse"><p>text</p></div>;'), ['animate-pulse'], 'the pulse keyframes dim to 50 %');
      assert.deepStrictEqual(tokens('const A = () => <g opacity={0.85}><text>t</text></g>;'), ['opacity={0.85}'], 'an SVG opacity attribute over a label');
      assert.deepStrictEqual(tokens('const A = () => <div style={{ opacity: 0.5 }}>text</div>;'), ['style opacity']);
      // an ancestor dims its descendants: the text may be several elements down
      assert.deepStrictEqual(tokens('const A = () => <section className="opacity-60"><div><ul><li>one</li></ul></div></section>;'), ['opacity-60']);
      // an informative icon (named for assistive technology) and a component that may render text
      assert.deepStrictEqual(tokens('import { Clock } from "lucide-react"; const A = () => <Clock aria-label="pending" className="w-4 h-4 opacity-60" />;'), ['opacity-60']);
      assert.deepStrictEqual(tokens('const A = () => <Card className="opacity-60" />;'), ['opacity-60']);
      // decoration: a bare icon, a shape, a dot, an empty element
      assert.deepStrictEqual(tokens('import { Atom } from "lucide-react"; const A = () => <Atom className="w-12 h-12 animate-pulse opacity-80" aria-hidden="true" />;'), []);
      assert.deepStrictEqual(tokens('const A = () => <rect opacity={0.85} width={3} />;'), []);
      assert.deepStrictEqual(tokens('const A = () => <span className="w-1.5 h-1.5 rounded-full bg-cyan-500 animate-pulse" />;'), []);
      assert.deepStrictEqual(tokens('const A = () => <g className="opacity-0 group-focus-visible:opacity-100" aria-hidden="true"><circle r={3} /></g>;'), []);
      // a state or pseudo variant is not a resting dimming: a disabled control (exempt), hover, the way back to full opacity
      assert.deepStrictEqual(tokens('const A = () => <button type="button" disabled className="disabled:opacity-50 hover:opacity-90 focus-visible:opacity-100">go</button>;'), []);
      assert.deepStrictEqual(tokens('const A = () => <p className="opacity-100">text</p>;'), []);
      // a class list outside any attribute cannot be tied to an element
      assert.deepStrictEqual(tokens('const DIM = "p-2 opacity-60";'), ['opacity-60']);
      assert.strictEqual(scanOpacity('const A = () => <p className="opacity-60">text</p>;')[0].line, 1);
    });

    it('draws no element dimmed by opacity over text or an informative icon, but the ones a card owns', () => {
      const found = [];
      for (const file of getAllFiles(webSrcDir, ['.tsx', '.ts'])) {
        const rel = path.relative(webSrcDir, file);
        if (rel.startsWith('tests')) continue;
        found.push(...scanOpacity(fs.readFileSync(file, 'utf-8'), rel));
      }
      const unexplained = found.filter((f) => !OPACITY_ALLOWED.some((a) => a.file === f.file && a.token === f.token));
      assert.deepStrictEqual(
        unexplained.map((f) => `${f.file}:${f.line} ${f.token}: ${f.why}`),
        [],
        'opacity blends text and icons with what is behind them (2.82:1 for slate-600 at opacity-60): draw a pending or inactive element with its own muted colours (>= 4.5:1 text, >= 3:1 icon), or list it in OPACITY_ALLOWED with the reason and the card that owns it',
      );
      for (const a of OPACITY_ALLOWED) {
        const uses = found.filter((f) => f.file === a.file && f.token === a.token).length;
        assert.strictEqual(uses, a.uses, `${a.file} has ${uses} ${a.token} on text, the entry says ${a.uses}: ${a.card} fixed one (drop or lower the entry) or a new one was added`);
        assert.match(a.card, /^T\d+$/);
        assert.ok(a.why.length > 40);
      }
    });

    it('judges a lucide icon of a neutral hue at 3:1 like the accent hues (the two placeholder glyphs were 1.48:1)', () => {
      const failing = (classes) => [...new Set(scanClassString(classes, { icon: true }).map((f) => f.token))];
      assert.deepStrictEqual(failing('w-12 h-12 text-slate-300 dark:text-slate-600 animate-pulse'), ['text-slate-300', 'dark:text-slate-600'], 'slate-300 is 1.48:1 on white and slate-600 2.2:1 on dark-800');
      assert.deepStrictEqual(failing('w-12 h-12 text-slate-500 dark:text-slate-400 animate-pulse'), [], 'slate-500 is 4.55:1 on slate-50, slate-400 6.51:1 on dark-800');
      assert.deepStrictEqual(failing('w-4 h-4 text-slate-400'), ['text-slate-400'], 'a light-only slate-400 icon is 2.45:1 on slate-50');
      // an icon beside a muted label: slate-500 on the page is the floor the icon rule accepts, slate-400 is not
      assert.ok(ratio(colorOf('slate', 500), colorOf('slate', 50)) >= 3);
      assert.ok(ratio(colorOf('slate', 400), colorOf('slate', 50)) < 3);
      // text keeps its own rule: a neutral class on no fill of its own is judged by the AGENTS.md pair rule, not here
      assert.deepStrictEqual([...new Set(scanClassString('text-slate-300').map((f) => f.token))], []);
      // and the three components that drew the glyphs no longer do
      for (const [rel, expected] of [
        ['components/classification/ChemotaxonomyTree.tsx', 1],
        ['components/structure/ChemicalStructureViewer.tsx', 1],
        ['components/structure/AssemblyRibbon.tsx', 2],
      ]) {
        const code = fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
        const glyphs = code.match(/<(?:Compass|Atom|ArrowRight) className="w-(?:12|4) h-(?:12|4) text-slate-500 dark:text-slate-400[^"]*"[^>]*\/>/g) ?? [];
        assert.strictEqual(glyphs.length, expected, `${rel}: the placeholder glyphs are slate-500 / dark slate-400`);
        for (const g of glyphs) assert.match(g, /aria-hidden="true"/, `${rel}: a decorative glyph is aria-hidden`);
        assert.doesNotMatch(code, /text-slate-300 dark:text-slate-600/, rel);
      }
    });

    it('draws the pending stage card of the Progress page as a muted outline: 4.5:1 text, 3:1 icon and border, no opacity', () => {
      const code = fs.readFileSync(path.join(webSrcDir, 'pages', 'ProgressPage.tsx'), 'utf-8');
      const sf = ts.createSourceFile('ProgressPage.tsx', code, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
      // the stage button: the JSX element with `aria-pressed={isViewed}`
      let button = null;
      const find = (node) => {
        if (ts.isJsxElement(node) && node.openingElement.attributes.properties.some((p) => ts.isJsxAttribute(p) && p.name.getText(sf) === 'aria-pressed' && p.initializer?.getText(sf) === '{isViewed}')) button = node;
        ts.forEachChild(node, find);
      };
      find(sf);
      assert.ok(button, 'the stage buttons carry aria-pressed={isViewed}');
      const text = button.getText(sf);
      assert.doesNotMatch(text, /\bopacity-|animate-pulse/, 'no element of the stage card is dimmed by opacity');
      // what the pending branch draws: the outline card, the chip, the title (each `isPending ? '<pending>' : '<other>'`)
      const pending = [...text.matchAll(/isPending\s*\?\s*'([^']+)'/g)].map((m) => m[1]);
      assert.strictEqual(pending.length, 3, 'the card, its "Step N" chip and its title have a pending branch');
      const [card, chip, title] = pending;
      assert.match(card, /\bborder-dashed\b/, 'a pending stage is an outline: the dashed border says "not started" beside the clock');
      // text on the card surface (slate-50 in light mode, the page's dark-950 in dark mode), the chip on its own slate-100 / dark-950
      assert.deepStrictEqual(scanClassString(`bg-slate-50 dark:bg-dark-950 ${title}`).map((f) => f.token), []);
      assert.deepStrictEqual(scanClassString(`bg-slate-100 dark:bg-dark-950 ${chip}`).map((f) => f.token), []);
      assert.deepStrictEqual(scanClassString('bg-slate-50 dark:bg-dark-950 text-slate-600 dark:text-slate-400').map((f) => f.token), [], 'the tool-name line (unchanged: it was fine at full opacity)');
      // the clock: the icon of the default branch, 3:1
      const clock = /<Clock className="([^"]+)"/.exec(text);
      assert.ok(clock, 'the pending stage card keeps its clock');
      assert.deepStrictEqual(scanClassString(`bg-slate-50 dark:bg-dark-950 ${clock[1]}`, { icon: true }).map((f) => f.token), []);
      // the dashed border: 3:1 against the page it outlines in both themes (slate-500 reads in dark mode too, there is no dark: pair)
      const border = /border-slate-(\d{3})\b/.exec(card);
      assert.ok(border, 'the dashed border is a slate colour');
      const borderColour = colorOf('slate', border[1]);
      for (const surface of [colorOf('slate', 50), toRgb('ffffff')]) assert.ok(ratio(borderColour, surface) >= 3, `light: ${card}`);
      assert.doesNotMatch(card, /dark:border-/, 'the one colour is judged on both themes');
      assert.ok(ratio(borderColour, colorOf('dark', 950)) >= 3, `dark: ${card}`);
      // the running and the stopped stage keep the card the finished ones have: only a stage that has not started is an outline
      assert.match(code, /const isPending = !isPassed && !isRunning && !isStopped;/);
    });

    it('draws the empty-log line of the always-dark Progress terminal for that surface in light mode too (slate-500 was 4.31:1)', () => {
      const code = fs.readFileSync(path.join(webSrcDir, 'pages', 'ProgressPage.tsx'), 'utf-8');
      const terminal = code.slice(code.indexOf('LIVE STREAMING TERMINAL CONSOLE'));
      const line = /<div className="([^"]*)">No logs recorded yet/.exec(terminal);
      assert.ok(line, 'the empty-log line of the terminal');
      assert.doesNotMatch(line[1], /\bdark:/, 'the console is dark in both themes: one colour, no light/dark pair');
      const shade = /\btext-slate-(\d{3})\b/.exec(line[1]);
      assert.ok(shade);
      // the console body is bg-black/40 over the slate-950 panel
      const surface = over(toRgb('000000'), 0.4, colorOf('slate', 950));
      assert.ok(ratio(colorOf('slate', shade[1]), surface) >= 4.5, `${line[1]} on the terminal surface`);
      assert.ok(ratio(colorOf('slate', 500), surface) < 4.5, 'the old slate-500 was under 4.5:1 there');
    });
  });

  // ---- The running-job cue is not a fade of the text, and a stroke drawn with currentColor is a graphical object (T172) ------
  // `animate-pulse` (Tailwind's keyframes: `50% { opacity: .5 }`, 2 s) took the three running-job elements, their text
  // included, to half opacity at the middle of every cycle: the header pill's label read 2.41:1 and the Progress status
  // pill's 2.23:1 in light mode (8.14:1 and 6.49:1 at rest). They ring a halo now (`running-halo` in index.css: the
  // box-shadow of an out-of-flow ::after), so the text is at full opacity at every instant. The second half of this block
  // is the other finding of T157's render pass: the Discovery scatter drew its axes as `<line stroke="currentColor"
  // className="text-slate-300 dark:text-slate-700">` (1.48:1 and 1.85:1), which no class scan read, because the colour of such
  // a shape is the `text-*` class of the shape or of an ancestor and the shape is neither text nor a lucide icon.
  describe('The running-job cue is not a fade of the text, and a stroke drawn with currentColor is a graphical object (T172)', () => {
    const ts = createRequire(import.meta.url)('typescript');
    const css = fs.readFileSync(path.join(webSrcDir, 'index.css'), 'utf-8');

    const sourceOf = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
    // the string literal that follows `<condition> ?` in a class list: what the element draws in that state
    const branch = (code, condition, mustHave) => {
      const escaped = condition.replace(/[.*+?^$(){}|[\]\\]/g, '\\$&');
      const found = [...code.matchAll(new RegExp(escaped + "\\s*\\?\\s*'([^']*)'", 'g'))].map((m) => m[1]).filter((cls) => cls.includes(mustHave));
      assert.strictEqual(found.length, 1, `the "${condition}" branch that holds ${mustHave} is not found exactly once: update this test`);
      return found[0];
    };

    it('rings a halo around the header pill, the Progress status pill and the running tool card, and fades nothing', () => {
      const navbar = sourceOf('components/layout/Navbar.tsx');
      const pill = allOpeningTags(navbar)
        .filter((t) => t.name === 'button')
        .map((t) => navbar.slice(t.start, t.end))
        .filter((text) => text.includes('aria-label="Executing Steps'));
      assert.strictEqual(pill.length, 1, 'the running-job pill of the header');
      assert.match(pill[0], /\brunning-halo\b/);
      assert.doesNotMatch(pill[0], /animate-pulse|\bopacity-/, 'the pill is not faded: its label is text');
      const progress = sourceOf('pages/ProgressPage.tsx');
      for (const [what, cls] of [
        ['the status pill', branch(progress, "jobStatus === 'running'", 'bg-cyan-100')],
        ['the running tool card', branch(progress, "tool.status === 'running'", 'border-cyan-400')],
      ]) {
        assert.match(cls, /\brunning-halo\b/, `${what} rings the halo`);
        assert.doesNotMatch(cls, /animate-pulse|\bopacity-/, `${what} is not faded: it holds text`);
      }
      // what is left of animate-pulse is a bare glyph, an empty dot or the empty-state tile of a placeholder (scanOpacity, with an empty allow-list, sees no text under it)
      for (const rel of ['components/layout/Navbar.tsx', 'pages/ProgressPage.tsx']) assert.doesNotMatch(sourceOf(rel), /animate-pulse/, rel);
    });

    it('animates the halo as a box-shadow only, stops it for reduced motion and under the keyboard focus, and pairs it per theme', () => {
      const keyframes = [...css.matchAll(/@keyframes\s+([\w-]+)\s*\{((?:[^{}]|\{[^{}]*\})*)\}/g)].map((m) => ({ name: m[1], body: m[2] }));
      assert.ok(keyframes.some((k) => k.name === 'runningHalo'), 'the halo keyframes');
      for (const k of keyframes) {
        const properties = new Set([...k.body.matchAll(/([a-z-]+)\s*:/g)].map((m) => m[1]));
        // a keyframe that fades an element (opacity, filter, a colour) takes its text with it: the only ones the app has move or shadow something
        assert.deepStrictEqual([...properties].filter((p) => !['transform', 'box-shadow'].includes(p)), [], `@keyframes ${k.name} animates only transform or box-shadow`);
      }
      const halo = css.slice(css.indexOf('.running-halo {'), css.indexOf('@keyframes runningHalo'));
      assert.match(halo, /\.running-halo \{\s*position: relative;/, 'the pseudo-element is placed from the element');
      assert.match(halo, /\.running-halo::after \{[^}]*content: '';[^}]*position: absolute;[^}]*inset: -1px;[^}]*border-radius: inherit;[^}]*pointer-events: none;[^}]*animation: runningHalo 2s [^;]*infinite;/, 'an out-of-flow, click-through ::after over the border box: no box moves');
      assert.match(halo, /\.running-halo:focus-visible::after \{\s*animation: none;/, 'the keyboard ring is the one indicator of a focused pill (T143)');
      const reduced = /@media \(prefers-reduced-motion: reduce\) \{\s*\.running-halo::after \{\s*animation: none;/.exec(css);
      assert.ok(reduced, 'no animation for a user who asked for less motion: the words "running" and "Executing Steps" carry the state');
      // the cyan pair of the focus token: cyan-700 on a light surface, cyan-400 on a dark one
      const rgb = (re) => re.exec(css)[1].split(' ').map(Number);
      assert.deepStrictEqual(rgb(/\.running-halo::after \{\s*--halo-rgb: ([\d ]+);/), toRgb(PALETTE.cyan[SHADES.indexOf(700)]));
      assert.deepStrictEqual(rgb(/\.dark \.running-halo::after \{\s*--halo-rgb: ([\d ]+);/), toRgb(PALETTE.cyan[SHADES.indexOf(400)]));
      const spread = /0 0 0 (\d+)px/.exec(keyframes.find((k) => k.name === 'runningHalo').body.split('100%')[1]);
      assert.ok(Number(spread[1]) <= 6, 'the halo stays inside the 8 px gap the header pill has to its neighbour');
    });

    // ---- the graphical-object scan --------------------------------------------------------------------------------------
    const SHAPES = new Set(['line', 'path', 'circle', 'rect', 'polygon', 'polyline', 'ellipse']);
    const COLOUR_CLASS = /^(?:[a-z0-9[\]-]+:)*text-(?:[a-z]+-\d{2,3}|white|black)(?:\/\d{1,3})?$/;
    const ALPHA_ATTRIBUTES = new Set(['opacity', 'strokeOpacity', 'fillOpacity']);

    /**
     * Every SVG shape of `code` painted with `currentColor` (a `stroke="currentColor"` or `fill="currentColor"` attribute),
     * with the Tailwind classes that colour it: the strings of its own `className`, or, when it names no `text-<colour>`,
     * those of the nearest JSX ancestor that does (`<g className="text-slate-300">`). `{ file, line, tag, classes, from }`,
     * `from` being 'own', 'ancestor', or 'none' (no colour class in this file: it comes from a parent the scan cannot see) and
     * `alpha` true for a shape with an opacity attribute (its contrast is not the class colour's).
     */
    function currentColourShapes(code, file = 'x.tsx') {
      const sf = ts.createSourceFile(file, code, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
      const found = [];
      const opening = (el) => (ts.isJsxElement(el) ? el.openingElement : el);
      const attrs = (el) => opening(el).attributes.properties.filter(ts.isJsxAttribute);
      const classesOf = (el) => {
        const attribute = attrs(el).find((a) => a.name.getText(sf) === 'className');
        const strings = [];
        const walk = (n) => {
          if (ts.isStringLiteral(n) || ts.isNoSubstitutionTemplateLiteral(n) || ts.isTemplateHead(n) || ts.isTemplateMiddle(n) || ts.isTemplateTail(n)) strings.push(n.text);
          ts.forEachChild(n, walk);
        };
        if (attribute?.initializer) walk(attribute.initializer);
        return strings.join(' ');
      };
      const namesColour = (classes) => classes.split(/\s+/).some((c) => COLOUR_CLASS.test(c));
      const visit = (node) => {
        if ((ts.isJsxSelfClosingElement(node) || ts.isJsxOpeningElement(node)) && SHAPES.has(node.tagName.getText(sf))) {
          const paint = node.attributes.properties.filter(ts.isJsxAttribute).filter((a) => ['stroke', 'fill'].includes(a.name.getText(sf)));
          const current = paint.some((a) => {
            const v = a.initializer && ts.isJsxExpression(a.initializer) ? a.initializer.expression : a.initializer;
            return v && ts.isStringLiteralLike(v) && v.text === 'currentColor';
          });
          if (current) {
            const own = ts.isJsxOpeningElement(node) ? node.parent : node;
            let classes = classesOf(own);
            let from = 'own';
            if (!namesColour(classes)) {
              from = 'none';
              for (let n = own.parent; n; n = n.parent) {
                if (ts.isJsxElement(n) && namesColour(classesOf(n))) {
                  classes = `${classes} ${classesOf(n)}`;
                  from = 'ancestor';
                  break;
                }
              }
            }
            found.push({
              file,
              line: sf.getLineAndCharacterOfPosition(node.getStart(sf)).line + 1,
              tag: node.tagName.getText(sf),
              classes,
              from,
              alpha: attrs(own).some((a) => ALPHA_ATTRIBUTES.has(a.name.getText(sf))) || /(?:^|\s)opacity-/.test(classes),
            });
          }
        }
        ts.forEachChild(node, visit);
      };
      visit(sf);
      return found;
    }

    /** The shapes of `code` whose currentColor stroke or fill is under 3:1 (a graphical object, SC 1.4.11) in either theme, or whose colour cannot be judged. */
    function lowContrastShapes(code, file = 'x.tsx') {
      return currentColourShapes(code, file).flatMap((shape) => {
        const base = { file, line: shape.line, tag: shape.tag };
        if (shape.from === 'none') return [{ ...base, tokens: [], why: 'no text-<colour> class on the shape or on a JSX ancestor in this file: its colour comes from a parent the scan cannot see' }];
        if (shape.alpha) return [{ ...base, tokens: [], why: 'an opacity on the shape: its contrast is not the class colour\'s' }];
        const failing = scanClassString(shape.classes, { icon: true, file });
        if (!failing.length) return [];
        return [{ ...base, tokens: [...new Set(failing.map((f) => f.token))], why: failing.map((f) => `${f.token} ${f.ratio ?? ''}:1 on ${f.on ?? f.why}`).join(', ') }];
      });
    }

    // Shapes under 3:1 that are not needed to understand the figure: every value they frame is also written as text. A new one fails.
    const GRAPHICS_ALLOWED = [
      {
        file: 'components/discovery/ChemicalSpaceScatter.tsx',
        tokens: ['text-slate-200', 'dark:text-slate-800'],
        elements: 1,
        why: 'the dashed quartile gridlines of the scatter: the y tick labels give the values, the x tick labels the molecular weights, and every point has its own value in its tooltip; the axes themselves are 3:1 (slate-500 / dark slate-400)',
      },
      {
        file: 'components/bioactivity/BioactivityRadar.tsx',
        tokens: ['text-slate-200', 'dark:text-slate-800'],
        elements: 2,
        why: 'the rings and the spokes of the radar are scaffolding: every axis is named with its value next to its vertex (`Antibacterial (62%)`) and the dominant propensity is stated under the figure',
      },
      {
        file: 'components/discovery/GenomeBioactivityRadar.tsx',
        tokens: ['text-slate-200', 'dark:text-slate-800'],
        elements: 2,
        why: 'the rings and the spokes of the genome radar are scaffolding: every axis is named with its percentage next to its vertex (`Antibacterial (62%)`)',
      },
      {
        file: 'components/bioactivity/LipinskiAuditCard.tsx',
        tokens: ['text-slate-200', 'dark:text-slate-800'],
        elements: 1,
        why: 'the unfilled track of the QED dial: the value is written in the middle of the dial and the coloured arc is the information',
      },
      {
        file: 'components/structure/BgcMapScorecard.tsx',
        tokens: ['text-slate-200', 'dark:text-slate-800'],
        elements: 1,
        why: 'the unfilled track of the BGC-MAP score dial: the percentage is written in the middle of the dial and the coloured arc is the information',
      },
    ];

    it('reads the colour of a stroke or fill drawn with currentColor and judges it at 3:1 (the scan itself)', () => {
      const low = (code) => lowContrastShapes(code).map((f) => f.tokens);
      // the finding: the scatter's axes, slate-300 on white 1.48:1, dark slate-700 on dark-800 under 3:1
      const axis = '<line x1={0} stroke="currentColor" strokeWidth="1.5" className="text-slate-300 dark:text-slate-700" />';
      assert.deepStrictEqual(low(`const A = () => <svg>${axis}</svg>;`), [['text-slate-300', 'dark:text-slate-700']]);
      assert.ok(ratio(colorOf('slate', 300), toRgb('ffffff')) < 1.5 && ratio(colorOf('slate', 700), colorOf('dark', 800)) < 3);
      // the fix: slate-500 is 4.76:1 on white, slate-400 7.5:1 on dark-900
      assert.deepStrictEqual(low('const A = () => <line stroke="currentColor" className="text-slate-500 dark:text-slate-400" />;'), []);
      assert.ok(ratio(colorOf('slate', 500), toRgb('ffffff')) >= 4.5 && ratio(colorOf('slate', 400), colorOf('dark', 900)) >= 7);
      // a pair with no dark: class keeps its light colour in dark mode (slate-500 is 3.5:1 on dark-800: passes), a light shade does not
      assert.deepStrictEqual(low('const A = () => <path stroke="currentColor" className="text-slate-500" />;'), []);
      assert.deepStrictEqual(low('const A = () => <path stroke="currentColor" className="text-slate-400 dark:text-slate-300" />;'), [['text-slate-400']]);
      // fill="currentColor" on a circle, a conditional class, a JSX expression
      assert.deepStrictEqual(low('const A = () => <circle fill="currentColor" className={on ? "text-slate-300" : "text-slate-500 dark:text-slate-400"} />;'), [['text-slate-300']]);
      assert.deepStrictEqual(low('const A = () => <circle fill={"currentColor"} className="text-cyan-500" />;'), [['text-cyan-500']], 'cyan-500 is 2.43:1 on white');
      // the colour of a group is the colour of what it holds
      const group = currentColourShapes('const A = () => <svg><g className="text-slate-300 dark:text-slate-700"><line stroke="currentColor" /><path d="M0 0" stroke="#fff" /></g></svg>;');
      assert.deepStrictEqual(group.map((s) => [s.tag, s.from]), [['line', 'ancestor']], 'a literal colour is not read, a currentColor one takes its ancestor\'s class');
      assert.deepStrictEqual(low('const A = () => <svg><g className="text-slate-300 dark:text-slate-700"><line stroke="currentColor" /></g></svg>;'), [['text-slate-300', 'dark:text-slate-700']]);
      // a colour the file does not show, and a translucent one, are not guessed at
      assert.match(lowContrastShapes('const A = () => <line stroke="currentColor" />;')[0].why, /comes from a parent/);
      assert.match(lowContrastShapes('const A = () => <line stroke="currentColor" strokeOpacity={0.4} className="text-slate-700" />;')[0].why, /opacity/);
      // what it must not read: a shape with a literal colour, a size class (`text-xs` is not a colour), a lucide icon, other tags
      assert.deepStrictEqual(currentColourShapes('const A = () => <line stroke="#cbd5e1" className="text-slate-300" />;'), []);
      assert.deepStrictEqual(currentColourShapes('const A = () => <div stroke="currentColor" className="text-slate-300" />;'), []);
      assert.strictEqual(currentColourShapes('const A = () => <line stroke="currentColor" className="text-xs" />;')[0].from, 'none');
      assert.strictEqual(currentColourShapes('const A = () => <line stroke="currentColor" className="text-slate-500" />;')[0].line, 1);
    });

    it('draws no stroke or fill of currentColor under 3:1 in either theme, but the gridlines, rings and dial tracks whose values are written as text', () => {
      const found = [];
      for (const file of getAllFiles(webSrcDir, ['.tsx'])) {
        const rel = path.relative(webSrcDir, file);
        if (rel.startsWith('tests')) continue;
        found.push(...lowContrastShapes(fs.readFileSync(file, 'utf-8'), rel));
      }
      const allowed = (f) => GRAPHICS_ALLOWED.some((a) => a.file === f.file && f.tokens.length > 0 && f.tokens.every((t) => a.tokens.includes(t)));
      assert.deepStrictEqual(
        found.filter((f) => !allowed(f)).map((f) => `${f.file}:${f.line} <${f.tag}> ${f.why}`),
        [],
        'a line or shape drawn with currentColor is a graphical object (WCAG 2.2 SC 1.4.11, 3:1 against the surface in both themes, with a dark: pair): recolour it (axes: text-slate-500 dark:text-slate-400), or list it in GRAPHICS_ALLOWED with the text that carries what it frames',
      );
      for (const a of GRAPHICS_ALLOWED) {
        const uses = found.filter((f) => f.file === a.file && allowed(f)).length;
        assert.strictEqual(uses, a.elements, `${a.file} has ${uses} allowed shapes, the entry says ${a.elements}: one was recoloured (lower the entry) or a new one was added`);
        assert.ok(a.why.length > 40);
      }
      // and the shapes that are judged are the ones the source draws: the scatter's three lines and the eight others
      const all = [];
      for (const file of getAllFiles(webSrcDir, ['.tsx'])) {
        const rel = path.relative(webSrcDir, file);
        if (!rel.startsWith('tests')) all.push(...currentColourShapes(fs.readFileSync(file, 'utf-8'), rel).map((s) => `${rel}:${s.tag}`));
      }
      assert.deepStrictEqual(all.filter((s) => s.startsWith('components/discovery/ChemicalSpaceScatter.tsx')), ['components/discovery/ChemicalSpaceScatter.tsx:line', 'components/discovery/ChemicalSpaceScatter.tsx:line', 'components/discovery/ChemicalSpaceScatter.tsx:line'], 'the gridlines and the two axes of the scatter');
    });

    it('draws the two axes of the Discovery scatter at 3:1 or more on the card in both themes (they were slate-300 / slate-700: 1.48:1 and 1.85:1)', () => {
      const code = sourceOf('components/discovery/ChemicalSpaceScatter.tsx');
      const axes = currentColourShapes(code, 'ChemicalSpaceScatter.tsx').filter((s) => s.classes.includes('text-slate-500'));
      assert.strictEqual(axes.length, 2, 'the x axis and the y axis');
      for (const axis of axes) {
        assert.match(axis.classes, /text-slate-500 dark:text-slate-400/);
        // the card is bg-white/95 (light) and bg-dark-900/90 (dark) over the slate-50 / dark-950 page
        for (const surface of [toRgb('ffffff'), colorOf('slate', 50)]) assert.ok(ratio(colorOf('slate', 500), surface) >= 3, 'light');
        for (const surface of [colorOf('dark', 900), colorOf('dark', 800), colorOf('dark', 950)]) assert.ok(ratio(colorOf('slate', 400), surface) >= 3, 'dark');
      }
      assert.doesNotMatch(code, /text-slate-300 dark:text-slate-700/);
    });
  });

  // ---- The focus indicator stays inside the container that clips it (T161) -------------------------------------------
  // A box-shadow ring and an outline are painted OUTSIDE the border box (2 px; 4 px with `ring-offset-2`), and an ancestor
  // with `overflow: hidden | auto | scroll | clip` cuts everything outside its padding box: T143's live sweep found a ring
  // visible on one side or none for the launcher's run list, the Help accordions, the table rows and the Progress terminal
  // (and a partly hidden tab in the 390 px navbar strip), and T161's own sweep read the same on the dashboard's class list,
  // the BGC page's tab strip, the gene table's chips and the gene panel's GO links. The technique per case:
  //   - a full-width control (a button, a tab, a link) draws its ring INSIDE: `focus-visible:ring-inset`, with the transparent
  //     outline that `outline-none` leaves (the forced-colours cue, where box-shadows are dropped) moved inside too:
  //     `focus-visible:-outline-offset-2`;
  //   - a table row, a link with no ring and the Progress log draw the global outline INSIDE: `focus-visible:-outline-offset-2`.
  //     It is the one indicator (no ring, no `outline-none`), it takes the `focus` token colour of the theme (`focus-on-dark`
  //     for the terminal), it paints over a scrollbar (a box-shadow is painted under it: an inset ring on the log read 1.0:1 on
  //     the scrollbar side) and over a cell, and engines paint a `<tr>` outline where they may not paint its box-shadow;
  //   - a control that a scroller leaves partly outside (Chrome counts an element as visible once 32 px of it are in the
  //     scroller, and does not scroll it on focus) is brought wholly in with `onFocus={revealFocused}` and `scroll-m-1.5`.
  // The scan below reads each file with the TypeScript parser. It cannot see an ancestor in another file, nor how wide a
  // table is: a control whose clipper is defined elsewhere is checked by the rendered sweep (Tab through every page, read the
  // indicator on all four sides from a screenshot), which found none that the scan misses.
  describe('The focus indicator stays inside the container that clips it (T161)', () => {
    const ts = createRequire(import.meta.url)('typescript');
    const nodeRequire = createRequire(import.meta.url);

    const CLIPPER = /(?:^|[\s"'`:])overflow(?:-[xy])?-(?:hidden|auto|scroll|clip)(?=[\s"'`]|$)/;
    // an SVG shape draws its own ring (SvgFocusRing, T125) and the scatter's points are SVG: not read here
    const SVG_TAGS = new Set(['svg', 'g', 'circle', 'rect', 'path', 'line', 'polyline', 'polygon', 'ellipse', 'text', 'tspan']);
    const HTML_FOCUSABLE = new Set(['a', 'button', 'input', 'select', 'textarea', 'summary']);
    // padding or margin on a side (`p-0` and `m-auto` are none), on the container or any element down to the control
    const ROOM = {
      left: /(?:^|[\s"'`:])(?:p|px|pl|ps|m|mx|ml)-(?!0(?:[\s"'`]|$)|auto)/,
      right: /(?:^|[\s"'`:])(?:p|px|pr|pe|m|mx|mr)-(?!0(?:[\s"'`]|$)|auto)/,
      top: /(?:^|[\s"'`:])(?:p|py|pt|m|my|mt)-(?!0(?:[\s"'`]|$)|auto)/,
      bottom: /(?:^|[\s"'`:])(?:p|py|pb|m|my|mb)-(?!0(?:[\s"'`]|$)|auto)/,
    };
    const DRAWS_RING = /(?:^|[\s"'`:])focus(?:-visible)?:ring-2(?=[\s"'`]|$)/;
    const RING_INSIDE = /(?:^|[\s"'`:])focus-visible:ring-inset(?=[\s"'`]|$)/;
    const OUTLINE_INSIDE = /(?:^|[\s"'`:])focus-visible:-outline-offset-\d(?=[\s"'`]|$)/;
    const OUTLINE_OFF = /(?:^|[\s"'`:])focus(?:-visible)?:outline-none(?=[\s"'`]|$)/;

    /**
     * Every focusable HTML element of `code` that sits in a clipping container of the same file and leaves its indicator
     * outside its box: `{ file, line, tag, text, why }`. A control is read when it is an `a`, `button`, `input`, `select`,
     * `textarea`, `summary` or has `tabIndex={0}`, and is not a component or an SVG shape. Its container is the nearest
     * JSX ancestor with an `overflow-hidden|auto|scroll|clip` class (a conditional class string counts). The container is
     * harmless when padding or a margin on every side, on it or on an element between it and the control, leaves the
     * indicator room (`p-1`, `px-4`, `pr-2` ...); otherwise a control with a ring needs `focus-visible:ring-inset` and
     * `focus-visible:-outline-offset-N` (the transparent outline of `outline-none`, the forced-colours cue), and one without
     * a ring needs `focus-visible:-outline-offset-N`. An element with no ring and `outline-none` draws nothing of its own
     * (the one-indicator scan above refuses that).
     */
    function scanClippedFocus(code, file = 'x.tsx') {
      const sf = ts.createSourceFile(file, code, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
      const found = [];
      const open = (el) => (ts.isJsxElement(el) ? el.openingElement : el);
      const tagOf = (el) => open(el).tagName.getText(sf);
      const classOf = (el) => {
        const a = open(el).attributes.properties.find((p) => ts.isJsxAttribute(p) && p.name.getText(sf) === 'className');
        return a?.initializer ? a.initializer.getText(sf) : '';
      };
      const parentOf = (n) => {
        for (let p = n.parent; p; p = p.parent) if (ts.isJsxElement(p) || ts.isJsxSelfClosingElement(p)) return p;
        return null;
      };
      const focusable = (el) => {
        const tag = tagOf(el);
        if (/^[A-Z]/.test(tag) || SVG_TAGS.has(tag)) return false;
        return HTML_FOCUSABLE.has(tag) || /\btabIndex=\{0\}/.test(open(el).getText(sf));
      };
      const visit = (node) => {
        if ((ts.isJsxElement(node) || ts.isJsxSelfClosingElement(node)) && focusable(node)) {
          const own = classOf(node);
          const ring = DRAWS_RING.test(own);
          if (!(OUTLINE_OFF.test(own) && !ring)) {
            const chain = [];
            for (let p = parentOf(node); p; p = parentOf(p)) {
              chain.push(classOf(p));
              if (CLIPPER.test(chain[chain.length - 1])) break;
            }
            if (chain.length && CLIPPER.test(chain[chain.length - 1])) {
              const missing = Object.entries(ROOM).filter(([, re]) => !chain.some((c) => re.test(c))).map(([side]) => side);
              const inside = ring ? RING_INSIDE.test(own) && OUTLINE_INSIDE.test(own) : OUTLINE_INSIDE.test(own);
              if (missing.length && !inside) {
                const line = sf.getLineAndCharacterOfPosition(node.getStart(sf)).line + 1;
                found.push({
                  file,
                  line,
                  tag: tagOf(node),
                  text: open(node).getText(sf),
                  why: `<${tagOf(node)}> sits in a container that clips (${chain[chain.length - 1].replace(/\s+/g, ' ').slice(0, 50)}) with no room on its ${missing.join(', ')} side: ${ring ? 'add focus-visible:ring-inset focus-visible:-outline-offset-2' : 'add focus-visible:-outline-offset-2'}`,
                });
              }
            }
          }
        }
        ts.forEachChild(node, visit);
      };
      visit(sf);
      return found;
    }

    // Controls inside a clipper whose room the scan cannot see, each read in the render: the cell's own padding, a heading or
    // a cap above or beside them. `uses` is how many there are in the file, so a new one fails and a changed one fails until
    // its entry follows.
    const ROOM_REVIEWED = [
      { file: 'components/dashboard/TopHitsTable.tsx', match: /View candidate cluster/, uses: 1, why: 'the last cell of a row (`pr-2`, `py-3`): the table\'s other columns are to its left' },
      { file: 'components/explorer/BgcDataGrid.tsx', match: /Export \$\{bgc\.consolidated_id\} JSON/, uses: 1, why: 'the last cell of a row (`pr-4`, `py-3.5`): the other columns are to its left' },
      { file: 'components/explorer/BgcDataGrid.tsx', match: /Inspect \$\{bgc\.consolidated_id\}`/, uses: 1, why: 'the last cell of a row (`pr-4`, `py-3.5`): the other columns are to its left' },
      { file: 'components/structure/CatalyticDomainTable.tsx', match: /toggle the alternative substrates/, uses: 1, why: 'the last cell of a row (`pr-4`, `py-3`): the other columns are to its left' },
      { file: 'components/network/GcfNetworkGraph.tsx', match: /show details/, uses: 1, why: 'a member button under its family heading, in a list with `px-4 pb-4`: the heading, not the container\'s top edge, is above it' },
      { file: 'components/structure/AssemblyRibbon.tsx', match: /Module \$\{idx \+ 1\}/, uses: 1, why: 'a module between the Initiation and Termination caps of the chain, which are not focusable: none touches an edge at rest, and when the keyboard focus scrolls one to the scroller\'s edge `scroll-m-1.5` (T180) leaves the 6 px that hold its 2 px ring (4 px with the selected offset)' },
    ];

    const sourceFiles = () => getAllFiles(webSrcDir, ['.tsx']).filter((f) => !path.relative(webSrcDir, f).startsWith('tests'));

    it('flags a control in a clipping container with no room, and nothing that has room or draws inside (the scan itself)', () => {
      const why = (code) => scanClippedFocus(code).map((f) => f.why.replace(/ \(.*?\)/, ''));
      const RING = 'focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none';
      // the Help accordion: a full-width button in an `overflow-hidden` card with no padding
      assert.strictEqual(scanClippedFocus(`const A = () => <div className="rounded-2xl overflow-hidden"><button type="button" className="w-full ${RING}">x</button></div>;`).length, 1);
      assert.match(why(`const A = () => <div className="overflow-hidden"><button type="button" className="${RING}">x</button></div>;`)[0], /no room on its left, right, top, bottom side: add focus-visible:ring-inset focus-visible:-outline-offset-2/);
      // the run list: `pr-1` leaves room on one side only
      assert.match(why(`const A = () => <div className="max-h-32 overflow-y-auto pr-1"><button type="button" className="${RING}">x</button></div>;`)[0], /no room on its left, top, bottom side/);
      // a row of a table in a scroller, and a link with no ring: the outline moves inside
      assert.match(why('const A = () => <div className="overflow-x-auto"><table><tbody><tr tabIndex={0} className="cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"><td>x</td></tr></tbody></table></div>;')[0], /add focus-visible:ring-inset focus-visible:-outline-offset-2/);
      assert.match(why('const A = () => <div className="overflow-y-auto pr-1"><a href="/x" className="block p-2">x</a></div>;')[0], /add focus-visible:-outline-offset-2/);
      // room on every side (`p-1`, `px-4 py-2`): the strip of tabs keeps its ring and offset
      assert.deepStrictEqual(why(`const A = () => <nav className="flex overflow-x-auto p-1"><button type="button" className="${RING}">x</button></nav>;`), []);
      assert.deepStrictEqual(why(`const A = () => <div className="overflow-hidden px-4"><div className="py-2"><button type="button" className="${RING}">x</button></div></div>;`), []);
      // inside: an inset ring with the outline moved inside too for a ring, the moved outline for a control with none
      assert.deepStrictEqual(why(`const A = () => <div className="overflow-hidden"><button type="button" className="focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none focus-visible:-outline-offset-2">x</button></div>;`), []);
      // an inset ring alone leaves the forced-colours outline outside the box (box-shadows are dropped there, the outline is the cue)
      assert.strictEqual(why(`const A = () => <div className="overflow-hidden"><button type="button" className="focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none">x</button></div>;`).length, 1);
      assert.deepStrictEqual(why('const A = () => <div className="overflow-x-auto"><table><tbody><tr tabIndex={0} className="focus-visible:-outline-offset-2"><td>x</td></tr></tbody></table></div>;'), []);
      // a ring that is not inset stays flagged although an outline offset sits beside it: the box-shadow is what is cut
      assert.strictEqual(why(`const A = () => <div className="overflow-hidden"><button type="button" className="${RING} focus-visible:-outline-offset-2">x</button></div>;`).length, 1);
      // no container, an unfocusable element, a component, an SVG shape: not read
      assert.deepStrictEqual(why(`const A = () => <div><button type="button" className="${RING}">x</button></div>;`), []);
      assert.deepStrictEqual(why(`const A = () => <div className="overflow-hidden"><span className="${RING}">x</span><Card className="${RING}" /></div>;`), []);
      assert.deepStrictEqual(why('const A = () => <div className="overflow-x-auto"><svg><circle tabIndex={0} className="cursor-pointer" /></svg></div>;'), []);
      // a conditional class string counts, and so does `tabIndex={0}` on a div
      assert.strictEqual(why(`const A = () => <div className={\`overflow-hidden \${open ? 'rounded' : ''}\`}><div role="button" tabIndex={0} className="${RING}">x</div></div>;`).length, 1);
      assert.strictEqual(scanClippedFocus(`const A = () => <div className="overflow-hidden">\n<button type="button" className="${RING}">x</button></div>;`)[0].line, 2);
    });

    it('draws no control\'s indicator outside the clipping container it sits in (every file of the app)', () => {
      const all = [];
      for (const file of sourceFiles()) all.push(...scanClippedFocus(fs.readFileSync(file, 'utf-8'), path.relative(webSrcDir, file)));
      const seen = new Map();
      const unexplained = [];
      for (const f of all) {
        const entry = ROOM_REVIEWED.find((r) => r.file === f.file && r.match.test(f.text));
        if (entry) seen.set(entry, (seen.get(entry) ?? 0) + 1);
        else unexplained.push(`${f.file}:${f.line} ${f.why}`);
      }
      assert.deepStrictEqual(unexplained, [], 'a ring or outline outside its box is cut by an overflow ancestor (T161): draw it inside, or review the control and list it in ROOM_REVIEWED');
      for (const r of ROOM_REVIEWED) {
        assert.strictEqual(seen.get(r) ?? 0, r.uses, `${r.file} ${r.match}: ${seen.get(r) ?? 0} found, the entry says ${r.uses}`);
        assert.ok(r.why.length > 30);
      }
    });

    it('draws each control the card names with the technique that fits it', () => {
      const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
      const tag = (code, needle, name) => {
        const i = code.indexOf(needle);
        assert.ok(i >= 0, `${name}: ${needle} is in the file`);
        const start = code.lastIndexOf(`<${name}`, i);
        const end = code.indexOf('>', code.indexOf('className', start));
        return code.slice(start, end);
      };
      // full-width controls: the ring inside
      for (const [rel, needle, name, label] of [
        ['pages/HomePage.tsx', 'Load completed run for sample', 'button', 'the launcher\'s run list'],
        ['pages/HelpPage.tsx', 'aria-expanded={isOpen}', 'button', 'the Help accordions'],
        ['components/dashboard/ClassDistribution.tsx', 'Filter by class', 'button', 'the dashboard\'s class list'],
        ['pages/VisualizerPage.tsx', 'role="tab"', 'button', 'the BGC page\'s tab strip'],
      ]) {
        const t = tag(read(rel), needle, name);
        assert.match(t, /focus-visible:ring-inset/, `${label}: ring-inset`);
        assert.match(t, /focus-visible:-outline-offset-2/, `${label}: the forced-colours outline inside too`);
        assert.match(t, /focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400/, `${label}: the ring pair of T143`);
        assert.doesNotMatch(t, /ring-offset/, `${label}: an offset does not combine with ring-inset`);
      }
      // rows, links with no ring: the global outline moved inside, the one indicator
      for (const [rel, needle, name, label] of [
        ['components/explorer/BgcDataGrid.tsx', 'Inspect BGC ${bgc.consolidated_id}', 'tr', 'the explorer\'s rows'],
        ['components/structure/CatalyticDomainTable.tsx', 'Domain ${dom.domain_id}, predicted substrate', 'tr', 'the domain table\'s rows'],
        ['components/inspector/GeneFeatureTable.tsx', 'Inspect gene ${gene.gene_name', 'tr', 'the gene table\'s rows'],
      ]) {
        const t = tag(read(rel), needle, name);
        assert.match(t, /focus-visible:-outline-offset-2/, `${label}: the outline inside`);
        assert.doesNotMatch(t, /focus(?:-visible)?:ring-|outline-none/, `${label}: one indicator, no ring beside the outline`);
      }
      // the Progress log: its scrollbar covers an inset ring, so the outline is the indicator, on a panel that is dark in both themes
      const progress = read('pages/ProgressPage.tsx');
      const log = tag(progress, 'aria-label="Live pipeline execution logs (scrolls)"', 'div');
      assert.match(log, /focus-visible:-outline-offset-2/);
      assert.doesNotMatch(log, /focus(?:-visible)?:ring-|outline-none/);
      // that scrollbar is dark in both themes too: a light track under the cyan-400 outline read 1.6:1
      const css = read('index.css');
      assert.match(css, /\.focus-on-dark ::-webkit-scrollbar-track\s*\{\s*background:\s*#0a0f18;/);
      const track = /\.focus-on-dark ::-webkit-scrollbar-track\s*\{\s*background:\s*#([0-9a-f]{6});/.exec(css)[1];
      assert.ok(ratio(colorOf('cyan', 400), toRgb(track)) >= 3, 'the terminal outline on its scrollbar track');
    });

    it('brings a keyboard-focused tab or link wholly into the scroller that cuts it (the navbar strip, the About references)', () => {
      const util = fs.readFileSync(path.join(webSrcDir, 'utils', 'focusScroll.ts'), 'utf-8');
      assert.match(util, /matches\(':focus-visible'\)/, 'only keyboard focus moves anything: a click focuses too');
      assert.match(util, /scrollIntoView\(\{ block: 'nearest', inline: 'nearest' \}\)/);
      const navbar = fs.readFileSync(path.join(webSrcDir, 'components', 'layout', 'Navbar.tsx'), 'utf-8');
      const tab = /<button\s+type="button"\s+key=\{item\.id\}[\s\S]*?className=\{`([^`]*)`/.exec(navbar);
      assert.ok(tab, 'the strip\'s tab button');
      assert.match(navbar, /onFocus=\{revealFocused\}/, 'the tab reveals itself on a keyboard focus');
      assert.match(tab[1], /\bscroll-m-1\.5\b/, 'the 6 px scroll margin leaves room for the 4 px of ring and offset');
      assert.match(tab[1], /ring-offset-2/, 'the strip keeps the T143 ring with its offset (p-1 holds its 4 px)');
      const about = fs.readFileSync(path.join(webSrcDir, 'pages', 'AboutPipelinePage.tsx'), 'utf-8');
      const link = /<a\s+href=\{`https:\/\/doi\.org\/\$\{tool\.doi\}`\}[\s\S]*?className="([^"]*)"/.exec(about);
      assert.ok(link, 'the reference link');
      assert.match(about, /onFocus=\{revealFocused\}/);
      assert.match(link[1], /\bscroll-m-1\.5\b/);
    });

    it('lets the installed Tailwind engine draw what the technique uses, and the outline offset beat the global rule', async () => {
      const postcss = nodeRequire('postcss');
      const tailwindcss = nodeRequire('tailwindcss');
      const config = (await import(pathToFileURL(path.join(webDir, 'tailwind.config.js')).href)).default;
      const names = ['focus-visible:-outline-offset-2', 'focus-visible:ring-inset', 'scroll-m-1.5'];
      const out = await postcss([tailwindcss({ ...config, content: [{ raw: names.join(' '), extension: 'html' }] })]).process('@tailwind utilities;', { from: undefined });
      assert.match(out.css, /\.focus-visible\\:-outline-offset-2:focus-visible\s*\{\s*outline-offset:\s*-2px;?\s*\}/);
      assert.match(out.css, /\.focus-visible\\:ring-inset:focus-visible\s*\{\s*--tw-ring-inset:\s*inset;?\s*\}/);
      assert.match(out.css, /\.scroll-m-1\\\.5\s*\{\s*scroll-margin:\s*0\.375rem;?\s*\}/);
      // beside `outline-none` (a transparent 2px outline at offset 2px, the forced-colours cue) the offset must come LATER in the
      // sheet to win on equal specificity, for the `focus:` and the `focus-visible:` spelling of `outline-none` alike
      const both = await postcss([tailwindcss({ ...config, content: [{ raw: 'focus-visible:outline-none focus:outline-none focus-visible:-outline-offset-2', extension: 'html' }] })]).process('@tailwind utilities;', { from: undefined });
      const at = (needle) => both.css.indexOf(needle);
      assert.ok(at('.focus-visible\\:-outline-offset-2:focus-visible') > at('.focus-visible\\:outline-none:focus-visible'), 'focus-visible:-outline-offset-2 after focus-visible:outline-none');
      assert.ok(at('.focus-visible\\:-outline-offset-2:focus-visible') > at('.focus\\:outline-none:focus'), 'focus-visible:-outline-offset-2 after focus:outline-none');
      // a class plus a pseudo-class (0,2,0) beats the global `:focus-visible` (0,1,0) without !important
      const global = /(^|\n)\s*:focus-visible\s*\{([^}]*)\}/.exec(fs.readFileSync(path.join(webSrcDir, 'index.css'), 'utf-8'));
      assert.match(global[2], /outline-offset:\s*2px/);
      assert.doesNotMatch(global[2], /!important/);
    });
  });

  // ---- The colour that marks a SELECTED state (T162) ---------------------------------------------------------------------
  // SC 1.4.11 asks 3:1 of "visual information required to identify user interface components and states". T143 swept the
  // keyboard focus ring and focus border; the colours that mark a component as the selected, pressed, viewed or checked one
  // are a different class string (`isSelected ? '... border-cyan-500' : '...'`) that its scan never read, and eight of them
  // were a `cyan-500` or paler border, ring or fill: 2.43:1 on white, 2.32:1 on the page, 2.22:1 on slate-100. The scan below
  // reads each file with the TypeScript parser, finds the class strings an element draws only while it is selected, and
  // judges their resting `border-*` / `ring-*` colours on the same surfaces and with the same palette table as the focus ring;
  // a second one judges the `accent-*` colour of a native checkbox or slider (the fill of its checked state).
  describe('The border, ring and accent that mark a selected state hold 3:1 on their surface in both themes (T162)', () => {
    const ts = createRequire(import.meta.url)('typescript');

    // An identifier that says "this is the chosen one": `isSelected`, `isViewed`, `isPipelineActive`, `activeTab`, `selectedDomainId`,
    // `isDragging`. `current` alone is too common (`currentBgc`): only `isCurrent` / `current` itself.
    const SELECTED_NAME = /(?:^|(?<=[a-z0-9]))(?:[Ss]elected|[Aa]ctive|[Vv]iewed|[Cc]hecked|[Pp]ressed|[Ff]iltered|[Hh]ighlighted|[Dd]ragging|[Cc]hosen)(?![a-z])|^(?:isCurrent|current)$/;
    // the ARIA state attributes: their own identifiers also make a class condition a selected-state one (`shownTab === tab.id`)
    const SELECTED_ARIA = new Set(['aria-selected', 'aria-pressed', 'aria-current', 'aria-checked']);
    const SELECTED_COLOUR = /^((?:[a-z0-9[\]-]+:)*)(border|ring)(-[trblxyse])?-([a-z]+)-(\d{2,3})(?:\/(\d{1,3}))?$/;
    const ACCENT_COLOUR = /^((?:[a-z0-9[\]-]+:)*)accent-([a-z]+)-(\d{2,3})(?:\/(\d{1,3}))?$/;
    const isTheme = (variants) => variants.every((v) => v === 'dark' || RESPONSIVE.has(v));

    const identifiersOf = (node) => {
      const out = [];
      const walk = (n) => {
        if (ts.isIdentifier(n)) out.push(n.text);
        ts.forEachChild(n, walk);
      };
      walk(node);
      return out;
    };
    const literalsOf = (node) => {
      const out = [];
      const walk = (n) => {
        if (ts.isStringLiteral(n) || ts.isNoSubstitutionTemplateLiteral(n) || ts.isTemplateHead(n) || ts.isTemplateMiddle(n) || ts.isTemplateTail(n)) out.push(n);
        ts.forEachChild(n, walk);
      };
      walk(node);
      return out;
    };

    /**
     * `colours` (`{ raw, line, side, dark, alpha, color }`) judged against the surfaces of their theme: a colour with a
     * `dark:` pair of the same side is judged on the dark surfaces by that pair and on the light ones by its plain
     * colour; a plain colour with no pair applies in dark mode too (Tailwind) and is judged on both. A finding is
     * `{ token, ratio, need: 3, on }`.
     */
    function judgeColours(colours, file) {
      const found = [];
      for (const dark of [false, true]) {
        for (const t of colours) {
          const pair = colours.some((x) => x.side === t.side && x.dark);
          const applies = t.dark === dark || (dark && !t.dark && !pair);
          if (!applies) continue;
          if (!t.color) {
            found.push({ file, line: t.line, token: t.raw, why: `unknown colour "${t.hue}-${t.shade}": add the hue to PALETTE` });
            continue;
          }
          const surfaces = dark ? DARK_RING_SURFACES : LIGHT_RING_SURFACES;
          const worst = Math.min(...surfaces.map((s) => ratio(over(t.color, t.alpha, s), s)));
          if (worst < 3) found.push({ file, line: t.line, token: t.raw, ratio: round2(worst), need: 3, on: dark ? 'dark surfaces (dark-950 / dark-900 / dark-800)' : 'white / slate-50 / slate-100' });
        }
      }
      return found;
    }

    /** the border and ring colour words of some string literals, with the line of each */
    function coloursIn(literals, sf, pattern, shape) {
      const out = [];
      for (const lit of literals) {
        let at = 0;
        for (const word of lit.text.split(/(\s+)/)) {
          const offset = at;
          at += word.length;
          const m = word.trim() ? pattern.exec(word) : null;
          if (!m) continue;
          const variants = m[1].split(':').filter(Boolean);
          if (!isTheme(variants)) continue; // hover:, focus:, group-*: a transient state, not read here
          out.push({ raw: word, line: sf.getLineAndCharacterOfPosition(lit.getStart(sf) + 1 + offset).line + 1, dark: variants.includes('dark'), ...shape(m) });
        }
      }
      return out;
    }

    /**
     * Every resting border or ring colour that an element draws only while it is selected, and under 3:1 on its surfaces:
     * `{ file, line, token, ratio, need, on }`. Selected: the true branch of a conditional class string whose condition
     * names a selected-state identifier (SELECTED_NAME) or an identifier of the element's own `aria-selected|pressed|
     * current|checked`, or the right side of `&&` on such a condition (a `!` swaps the branches). A variant other than
     * `dark:` and the breakpoints (`hover:`, `focus:`, `group-*`) is a transient state and is not read.
     */
    function scanSelectedCues(code, file = 'x.tsx') {
      const sf = ts.createSourceFile(file, code, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
      const found = [];
      const judge = (literals) =>
        found.push(
          ...judgeColours(
            coloursIn(literals, sf, SELECTED_COLOUR, (m) => ({ side: `${m[2]}${m[3] ?? ''}`, alpha: m[6] === undefined ? 1 : Number(m[6]) / 100, hue: m[4], shade: m[5], color: colorOf(m[4], m[5]) })),
            file,
          ),
        );
      const visit = (node) => {
        if (ts.isJsxAttribute(node) && node.name.getText(sf) === 'className' && node.initializer) {
          const ariaNames = new Set();
          for (const a of node.parent.properties.filter(ts.isJsxAttribute)) {
            if (SELECTED_ARIA.has(a.name.getText(sf)) && a.initializer) identifiersOf(a.initializer).forEach((i) => ariaNames.add(i));
          }
          const selectedCondition = (cond) => identifiersOf(cond).some((i) => SELECTED_NAME.test(i) || ariaNames.has(i));
          const inner = (n) => {
            if (ts.isConditionalExpression(n) && selectedCondition(n.condition)) {
              const negated = ts.isPrefixUnaryExpression(n.condition) && n.condition.operator === ts.SyntaxKind.ExclamationToken;
              judge(literalsOf(negated ? n.whenFalse : n.whenTrue));
            } else if (ts.isBinaryExpression(n) && n.operatorToken.kind === ts.SyntaxKind.AmpersandAmpersandToken && selectedCondition(n.left)) {
              judge(literalsOf(n.right));
            }
            ts.forEachChild(n, inner);
          };
          inner(node.initializer);
        }
        ts.forEachChild(node, visit);
      };
      visit(sf);
      // one finding per source token: the light and the dark judgement of a token that has no pair read the same word
      return found.filter((f, i) => found.findIndex((g) => g.line === f.line && g.token === f.token) === i);
    }

    /**
     * The `accent-*` colour of a native `<input>` is the fill of its checked box and of a slider's thumb and filled track:
     * 3:1 on the surfaces of its theme, like a selected border. `{ file, line, token, ratio, need, on }` for each one under.
     */
    function scanAccents(code, file = 'x.tsx', seen = []) {
      const sf = ts.createSourceFile(file, code, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
      const found = [];
      const visit = (node) => {
        const opening = ts.isJsxSelfClosingElement(node) ? node : ts.isJsxOpeningElement(node) ? node : null;
        if (opening && opening.tagName.getText(sf) === 'input') {
          const cls = opening.attributes.properties.find((a) => ts.isJsxAttribute(a) && a.name.getText(sf) === 'className');
          if (cls?.initializer) {
            const colours = coloursIn(literalsOf(cls.initializer), sf, ACCENT_COLOUR, (m) => ({ side: 'accent', alpha: m[4] === undefined ? 1 : Number(m[4]) / 100, hue: m[2], shade: m[3], color: colorOf(m[2], m[3]) }));
            seen.push(...colours.map((c) => c.raw));
            found.push(...judgeColours(colours, file));
          }
        }
        ts.forEachChild(node, visit);
      };
      visit(sf);
      return found.filter((f, i) => found.findIndex((g) => g.line === f.line && g.token === f.token) === i);
    }

    /**
     * A side colour (`border-t-cyan-700`) beside a dark colour for all four sides (`dark:border-slate-800`) with no `dark:` colour
     * of its own for that side: Tailwind writes `dark:border-slate-800` after `border-t-cyan-700`, so in dark mode the side takes
     * the all-sides colour and the side colour never shows (the active inspector tab's accent bar was missing in dark mode that way).
     * Returns the side tokens that lose.
     */
    function sideBorderLostInDark(classes) {
      const words = classes.split(/\s+/).filter(Boolean);
      const allSides = words.some((w) => /^dark:border-(?:[a-z]+-\d{2,3}|white|black)(?:\/\d+)?$/.test(w));
      if (!allSides) return [];
      return words
        .filter((w) => /^border-[trblxy]-[a-z]+-\d{2,3}(?:\/\d+)?$/.test(w))
        .filter((w) => {
          const side = /^border-([trblxy])-/.exec(w)[1];
          return !words.some((d) => d.startsWith(`dark:border-${side}-`) && /-\d{2,3}/.test(d));
        });
    }

    // Selected-state colours that stay under 3:1 on purpose, each with the cue that carries the state instead. `uses` pins
    // the count: a new one fails, a fixed one fails until its row is deleted.
    const SELECTED_ALLOWED = [
      {
        file: 'components/structure/AssemblyRibbon.tsx',
        token: 'ring-cyan-400/40',
        uses: 1,
        why: 'a translucent halo beside the border: the state is the border (cyan-700 / dark cyan-500, 5.36:1 on white and 6.87:1 on dark-800) plus the cyan-50 fill; the halo only softens it',
      },
      {
        file: 'pages/HomePage.tsx',
        token: 'border-cyan-400',
        uses: 1,
        why: 'the edge of a tool option card that is checked: the native checkbox inside it (accent-cyan-700 / dark cyan-500, with its check mark) carries the state; the tinted card and its edge repeat it',
      },
      {
        file: 'pages/HomePage.tsx',
        token: 'dark:border-cyan-500/50',
        uses: 1,
        why: 'the dark-mode edge of the same checked option card: the native checkbox inside it carries the state',
      },
      {
        file: 'pages/HomePage.tsx',
        token: 'border-emerald-300',
        uses: 1,
        why: 'the hairline of the option card\'s badge (its text is the tool kind and holds 4.5:1; the checkbox carries the state), not a state boundary',
      },
      {
        file: 'pages/HomePage.tsx',
        token: 'dark:border-emerald-800',
        uses: 1,
        why: 'the dark-mode hairline of the same badge: not a state boundary, the checkbox carries the state',
      },
      {
        file: 'pages/VisualizerPage.tsx',
        token: 'border-slate-200',
        uses: 1,
        why: 'the active tab\'s side edges, the same slate-200 as the strip\'s bottom rule so the tab reads as part of it: the state is the 2 px top bar (cyan-700, 5.12:1 on the page) beside them',
      },
      {
        file: 'pages/VisualizerPage.tsx',
        token: 'dark:border-slate-800',
        uses: 1,
        why: 'the dark-mode side edges of the same tab: the state is the top bar (dark cyan-500, 8.2:1)',
      },
    ];

    it('flags a selected border, ring or accent under 3:1 on its surface, in the true branch only (the scan itself)', () => {
      const tokens = (code) => scanSelectedCues(code).map((f) => f.token);
      // the card's numbers: cyan-500 is 2.43:1 on white, 2.32:1 on slate-50 and 2.22:1 on slate-100 (the worst light surface)
      const old = scanSelectedCues('const A = () => <button type="button" aria-pressed={isViewed} className={`p-4 border ${isViewed ? "bg-white border-cyan-500 shadow-md" : "border-slate-200"}`}>x</button>;');
      assert.deepStrictEqual(old.map((f) => [f.token, f.ratio, f.line]), [['border-cyan-500', 2.22, 1]]);
      assert.deepStrictEqual(tokens('const A = () => <div className={isSelected ? "border-cyan-700 dark:border-cyan-500" : "border-slate-200"} />;'), [], 'the pair holds 5.36:1 and 6.87:1');
      assert.deepStrictEqual(tokens('const A = () => <div className={isSelected ? "ring-2 ring-cyan-500" : ""} />;'), ['ring-cyan-500']);
      assert.deepStrictEqual(tokens('const A = () => <div className={isSelected ? "border-t-2 border-t-cyan-500" : ""} />;'), ['border-t-cyan-500'], 'a side border is read');
      // dark mode is judged too: a plain colour applies there, a dark: pair replaces it
      assert.deepStrictEqual(tokens('const A = () => <div className={isActive ? "border-cyan-700 dark:border-cyan-900" : ""} />;'), ['dark:border-cyan-900'], 'cyan-900 is 2.1:1 on dark-900');
      assert.deepStrictEqual(tokens('const A = () => <div className={isActive ? "border-cyan-300" : ""} />;'), ['border-cyan-300'], 'a plain pale colour fails on the light surfaces');
      // a translucent colour is judged over the surface
      assert.deepStrictEqual(tokens('const A = () => <div className={isSelected ? "ring-2 ring-cyan-400/40" : ""} />;'), ['ring-cyan-400/40']);
      // the unselected branch, a hover or focus colour and an unrelated condition are not read
      assert.deepStrictEqual(tokens('const A = () => <div className={isSelected ? "border-cyan-700 dark:border-cyan-500" : "border-cyan-200 hover:border-cyan-300"} />;'), []);
      assert.deepStrictEqual(tokens('const A = () => <div className={isSelected ? "border-cyan-700 dark:border-cyan-500 hover:border-cyan-300" : ""} />;'), []);
      assert.deepStrictEqual(tokens('const A = () => <div className={error ? "border-rose-400" : "border-slate-200"} />;'), [], 'an error colour is not a selected state');
      assert.deepStrictEqual(tokens('const A = () => <div className={currentBgc ? "border-cyan-200" : ""} />;'), [], '`currentBgc` is data, not a selection');
      // a `!` swaps the branches; `&&` reads its right side
      assert.deepStrictEqual(tokens('const A = () => <div className={!isSelected ? "border-slate-200" : "border-cyan-500"} />;'), ['border-cyan-500']);
      assert.deepStrictEqual(tokens('const A = () => <div className={`p-2 ${isFiltered && "border-cyan-500"}`} />;'), ['border-cyan-500']);
      // the element's own aria-* binding makes its condition a selected-state one, whatever the identifier is called
      assert.deepStrictEqual(tokens('const A = () => <button type="button" role="tab" aria-selected={shownTab === tab.id} className={shownTab === tab.id ? "border-cyan-500" : ""} />;'), ['border-cyan-500']);
      assert.deepStrictEqual(tokens('const A = () => <button type="button" className={shownTab === tab.id ? "border-cyan-500" : ""} />;'), [], 'with no selected-state name and no aria binding the condition is not recognised');
      // an unknown hue is a failure, not a pass
      assert.ok(scanSelectedCues('const A = () => <div className={isSelected ? "border-chartreuse-500" : ""} />;').some((f) => /unknown colour/.test(f.why)));
      // the accent of a native input: the fill of a checked box
      const accents = (code) => scanAccents(code).map((f) => f.token);
      assert.deepStrictEqual(accents('const A = () => <input type="checkbox" className="w-4 h-4 accent-cyan-500" />;'), ['accent-cyan-500']);
      assert.deepStrictEqual(accents('const A = () => <input type="checkbox" className="w-4 h-4 accent-cyan-700 dark:accent-cyan-500" />;'), []);
      assert.deepStrictEqual(accents('const A = () => <div className="accent-cyan-500" />;'), [], 'only a native input has a checked fill');
    });

    it('keeps every border or ring of a selected state at 3:1 on its surface in both themes, but the ones a cue beside it carries', () => {
      const found = [];
      for (const file of getAllFiles(webSrcDir, ['.tsx', '.ts'])) {
        const rel = path.relative(webSrcDir, file);
        if (rel.startsWith('tests')) continue;
        found.push(...scanSelectedCues(fs.readFileSync(file, 'utf-8'), rel));
      }
      const unexplained = found.filter((f) => !SELECTED_ALLOWED.some((a) => a.file === f.file && a.token === f.token));
      assert.deepStrictEqual(
        unexplained.map((f) => `${f.file}:${f.line} ${f.token} ${f.ratio ?? ''}${f.need ? `/${f.need}` : ''} ${f.on ? `on ${f.on}` : (f.why ?? '')}`),
        [],
        'the border or ring that marks a selected state needs 3:1 on its surface (WCAG 2.2 SC 1.4.11): `border-cyan-700 dark:border-cyan-500` (5.36:1 on white, 6.87:1 on dark-800), or list it in SELECTED_ALLOWED with the cue that carries the state instead',
      );
      for (const a of SELECTED_ALLOWED) {
        const uses = found.filter((f) => f.file === a.file && f.token === a.token).length;
        assert.strictEqual(uses, a.uses, `${a.file} has ${uses} selected-state ${a.token} under 3:1, the entry says ${a.uses}: one was fixed (drop or lower the entry) or a new one was added`);
        assert.ok(a.why.length > 40, 'say which cue carries the state');
      }
    });

    it('keeps the accent of every native checkbox and slider at 3:1 on its surface in both themes', () => {
      const found = [];
      const seen = [];
      for (const file of getAllFiles(webSrcDir, ['.tsx', '.ts'])) {
        const rel = path.relative(webSrcDir, file);
        if (rel.startsWith('tests')) continue;
        scanAccents(fs.readFileSync(file, 'utf-8'), rel, seen).forEach((f) => found.push(f));
      }
      // the launcher's checkboxes and its slider, and the explorer's slider (T316 removed the SMIPS-input and CASSIS-source radios)
      const inputs = seen.filter((w) => !w.startsWith('dark:')).length;
      assert.ok(inputs >= 7, `the launcher's checkboxes and sliders and the explorer's slider: ${inputs} inputs with an accent found`);
      assert.deepStrictEqual(found.map((f) => `${f.file}:${f.line} ${f.token} ${f.ratio}/${f.need} on ${f.on}`), [], 'accent-cyan-500 is 2.43:1 on white: the pair is accent-cyan-700 dark:accent-cyan-500');
    });

    it('finds a side border colour that the all-sides dark colour overrides in dark mode, and none in the source', () => {
      assert.deepStrictEqual(sideBorderLostInDark('border-t-2 border-t-cyan-500 border-x border-slate-200 dark:border-slate-800'), ['border-t-cyan-500'], 'the base: the bar was slate-800 in dark mode (measured 1.36:1)');
      assert.deepStrictEqual(sideBorderLostInDark('border-t-2 border-t-cyan-700 dark:border-t-cyan-500 border-x border-slate-200 dark:border-slate-800'), []);
      assert.deepStrictEqual(sideBorderLostInDark('border-l-4 border-l-emerald-600 border-slate-200'), [], 'no dark colour for all sides: nothing overrides it');
      assert.deepStrictEqual(sideBorderLostInDark('border-b border-b-slate-300 dark:border-b-slate-700 dark:border-slate-800'), []);
      const lost = [];
      for (const file of getAllFiles(webSrcDir, ['.tsx', '.ts'])) {
        const rel = path.relative(webSrcDir, file);
        if (rel.startsWith('tests')) continue;
        const code = fs.readFileSync(file, 'utf-8');
        for (const lit of code.matchAll(/(["'`])((?:\\.|(?!\1)[^\\\n])*)\1/g)) {
          for (const token of sideBorderLostInDark(lit[2])) lost.push(`${rel}:${code.slice(0, lit.index).split('\n').length} ${token}`);
        }
      }
      assert.deepStrictEqual(lost, [], 'a side border colour needs its own dark: colour when the same class string sets dark:border-<colour> for all sides');
    });

    // ---- the decisions, one by one -------------------------------------------------------------------------------------
    const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
    // the class strings of the first JSX opening tag of `rel` that holds `needle` (a comparison or a unique class)
    const tagWith = (rel, needle) => {
      const code = read(rel);
      const at = code.indexOf(needle);
      assert.ok(at >= 0, `${rel}: ${needle} not found`);
      const tag = allOpeningTags(code).filter((t) => t.start <= at && at < t.end).sort((a, b) => b.start - a.start)[0];
      assert.ok(tag, `${rel}: ${needle} is not inside an opening tag`);
      return code.slice(tag.start, tag.end);
    };

    it('draws the active inspector tab\'s top bar in cyan-700 (dark cyan-500), and the engine puts the dark colour after `dark:border-slate-800` (the bar was missing in dark mode)', async () => {
      const tab = tagWith('pages/VisualizerPage.tsx', "aria-selected={isActive}");
      assert.match(tab, /border-t-2 border-t-cyan-700 dark:border-t-cyan-500 border-x border-slate-200 dark:border-slate-800/);
      assert.doesNotMatch(tab, /(?<!dark:)border-t-cyan-500/, 'no plain cyan-500 bar (2.32:1 on the page)');
      // `dark:border-slate-800` sets all four sides: at the base `border-t-cyan-500` lost to it in dark mode (measured: the
      // top edge read slate-800, 1.36:1). A later rule wins, so the dark top colour must come after the all-sides one.
      const postcss = createRequire(import.meta.url)('postcss');
      const tailwindcss = createRequire(import.meta.url)('tailwindcss');
      const config = (await import(pathToFileURL(path.join(webDir, 'tailwind.config.js')).href)).default;
      const out = await postcss([tailwindcss({ ...config, content: [{ raw: 'dark:border-slate-800 dark:border-t-cyan-500 border-t-cyan-700', extension: 'html' }] })]).process('@tailwind utilities;', { from: undefined });
      const at = (needle) => out.css.indexOf(needle);
      assert.ok(at('dark\\:border-t-cyan-500') > at('dark\\:border-slate-800'), 'dark:border-t-cyan-500 after dark:border-slate-800');
      assert.ok(at('.border-t-cyan-700') >= 0, 'the light bar colour is a rule the engine draws');
      assert.ok(ratio(colorOf('cyan', 700), colorOf('slate', 50)) >= 3 && ratio(colorOf('cyan', 500), colorOf('dark', 950)) >= 3);
    });

    it('draws the selected funnel stage\'s ring in cyan-700 (dark cyan-500) and keeps the focus ring readable on top of it with a gap', () => {
      const code = read('components/discovery/TractabilityFunnel.tsx');
      const selected = /isSelected\s*\?\s*`([^`]*)`/.exec(code);
      assert.ok(selected, 'the selected branch of the stage card');
      assert.match(selected[1], /\bring-2 ring-cyan-700 dark:ring-cyan-500\b/);
      // the focus ring is cyan-700 / cyan-400 as well: with no gap a focused selected stage would look the same as a resting one
      assert.match(selected[1], /\bfocus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900\b/);
      assert.deepStrictEqual(scanFocusColours(`focus-visible:ring-2 ${FOCUS_RING_PAIR} ${selected[1]}`), []);
    });

    it('draws the viewed Progress step, the ribbon module, the GCF class chip, the drop zone, the About and How-to pills and the gene row with the 3:1 pair', () => {
      const cases = [
        ['pages/ProgressPage.tsx', 'aria-pressed={isViewed}', /isViewed\s*\?\s*'[^']*\bborder-cyan-700 dark:border-cyan-500\b/],
        ['components/structure/AssemblyRibbon.tsx', 'Module ${idx + 1}:', /isSelected\s*\?\s*'[^']*\bborder-cyan-700 dark:border-cyan-500\b/],
        ['components/network/GcfNetworkGraph.tsx', 'title={`Filter by ${cls}`}', /isFiltered\s*\?\s*'[^']*\bborder-cyan-700 dark:border-cyan-500\b/],
        ['pages/HomePage.tsx', 'onDragOver={handleDragOver}', /isDragging\s*\?\s*'[^']*\bborder-cyan-700 dark:border-cyan-500\b/],
        ['components/layout/Navbar.tsx', 'title="About Pipeline"', /isPipelineActive\s*\?\s*'[^']*\bborder-cyan-700 dark:border-cyan-500\b/],
        ['components/layout/Navbar.tsx', 'title="How to Use"', /isHelpActive\s*\?\s*'[^']*\bborder-cyan-700 dark:border-cyan-500\b/],
        ['components/inspector/GeneFeatureTable.tsx', 'Inspect gene ${gene.gene_name', /isSelected\s*\?\s*'[^']*\bring-1 ring-cyan-700 dark:ring-cyan-500\b/],
      ];
      for (const [rel, needle, expected] of cases) assert.match(tagWith(rel, needle), expected, `${rel}: ${needle}`);
    });

    it('marks the selected row of the domain table with a 4 px bar in cyan-700 (dark cyan-500) that holds 3:1, and keeps the focused selected module apart from the resting one (T175)', async () => {
      // The row's own cue, `bg-cyan-50/60` (dark `bg-cyan-950/40`) and a heavier weight, was reachable by nobody until T175 wired the
      // selection: measured in the render, the tint is 1.03:1 on white (1.11:1 in dark mode), so the bar is the cue. It is an inset
      // shadow on the first cell, which moves nothing (0 of 1100 elements moved when a row was selected, 1280 and 390 px).
      const table = read('components/structure/CatalyticDomainTable.tsx');
      const bar = /isSelected\s*\?\s*'(shadow-\[inset_4px_0_0_0_theme\(colors\.cyan\.700\)\] dark:shadow-\[inset_4px_0_0_0_theme\(colors\.cyan\.500\)\])'/.exec(table);
      assert.ok(bar, 'the first cell of a selected row draws the cyan-700 / dark cyan-500 bar');
      assert.ok(ratio(colorOf('cyan', 700), toRgb('ffffff')) >= 3 && ratio(colorOf('cyan', 700), colorOf('slate', 50)) >= 3, 'light bar on white / slate-50');
      for (const surface of [colorOf('dark', 950), colorOf('dark', 900), colorOf('dark', 800)]) assert.ok(ratio(colorOf('cyan', 500), surface) >= 3, `dark bar on ${surface}`);
      const tint = ratio(over(colorOf('cyan', 50), 0.6, toRgb('ffffff')), toRgb('ffffff'));
      assert.ok(tint < 1.1, `the tint alone is ${tint.toFixed(2)}:1: not a cue`);
      // the engine draws both classes (a class it has no rule for draws nothing: T155), with the two colours
      const postcss = createRequire(import.meta.url)('postcss');
      const tailwindcss = createRequire(import.meta.url)('tailwindcss');
      const config = (await import(pathToFileURL(path.join(webDir, 'tailwind.config.js')).href)).default;
      const css = (await postcss([tailwindcss({ ...config, content: [{ raw: bar[1], extension: 'html' }] })]).process('@tailwind utilities;', { from: undefined })).css;
      assert.match(css, /inset 4px 0 0 0 #0e7490/, 'the light bar is a rule, cyan-700');
      assert.match(css, /dark\\:shadow-\\\[inset_4px_0_0_0_theme\\\(colors\\\.cyan\\\.500\\\)\\\][^{]*\{[^}]*inset 4px 0 0 0 #06b6d4/, 'the dark bar is a rule, cyan-500');
      // a selected module that has the keyboard focus draws its (cyan-700 / cyan-400) ring with a gap, so it differs from a resting one
      const selected = /isSelected\s*\?\s*'([^']*\bborder-cyan-700[^']*)'/.exec(read('components/structure/AssemblyRibbon.tsx'));
      assert.ok(selected, 'the selected branch of the module');
      assert.match(selected[1], /\bfocus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900\b/);
    });

    it('fills the active navigation tab and the chosen isomer button 3:1 against their surface, keeping the dark label at 4.5:1', () => {
      const nav = /isActive\s*\?\s*'([^']*)'/.exec(read('components/layout/Navbar.tsx'));
      const iso = /selectedIsomerIdx === idx\s*\?\s*'([^']*)'/.exec(read('components/structure/ChemicalStructureViewer.tsx'));
      assert.ok(nav && iso, 'the two filled selected branches');
      assert.match(nav[1], /\bbg-cyan-600\b.*\bdark:bg-cyan-400\b/);
      assert.match(iso[1], /\bbg-cyan-600 dark:bg-cyan-500\b/);
      for (const classes of [nav[1], iso[1]]) {
        // the label: 4.5:1 on the fill, resting and in dark mode (the existing text scan, with the fill it declares)
        assert.deepStrictEqual(scanClassString(classes).map((f) => f.token), [], classes);
        // the fill itself against the surfaces it sits on: white and slate-50 in light mode, dark-950 / dark-900 in dark mode
        const fill = colorOf('cyan', 600);
        for (const s of [toRgb('ffffff'), colorOf('slate', 50)]) assert.ok(ratio(fill, s) >= 3, `${classes}: the light fill on ${s}`);
        const darkFill = colorOf('cyan', /dark:bg-cyan-(\d{3})/.exec(classes)[1]);
        for (const s of [colorOf('dark', 950), colorOf('dark', 900)]) assert.ok(ratio(darkFill, s) >= 3, `${classes}: the dark fill on ${s}`);
      }
      assert.ok(ratio(colorOf('cyan', 500), toRgb('ffffff')) < 3, 'the old fill, cyan-500, was 2.43:1');
    });

    // ---- The stroke and fill that mark a selected state of an SVG figure (T174) ----------------------------------------------
    // T162's scan reads class strings. Two SVG cues are colour ATTRIBUTES (a hex on an element), which it cannot see: the Track's
    // selected gene was outlined `stroke="#0f172a"` (slate-900: 17.9:1 on the white canvas, 1.12:1 on the dark one #06090e, so in
    // dark mode only a 50 % glow told the selected gene) and the GCF network's selected node had a `stroke="#06b6d4"` halo
    // (cyan-500: 2.32:1 on the slate-50 canvas). An attribute has no `dark:` pair and the export reads computed styles, so a cue
    // that must change with the theme is a class pair (`stroke-slate-900 dark:stroke-white`), which a CSS rule applies over the
    // attribute and which `utils/exportUtils.ts` stamps in its light-theme value. The scan below reads every SVG shape
    // (`<path|circle|rect|line|polygon|polyline|ellipse>`, not `<text>`: a text colour is the T142 scan's, and its stroke is a halo
    // behind the letters) that an element draws only while it is selected, and judges its `stroke` and opaque `fill`, written as a
    // hex or rgba attribute or as a `stroke-*` / `fill-*` class, on the same surfaces as the T162 borders.
    describe('The stroke and fill that mark a selected state of an SVG shape hold 3:1 on the canvas in both themes (T174)', () => {
      const SVG_SHAPES = new Set(['path', 'circle', 'rect', 'line', 'polygon', 'polyline', 'ellipse']);
      const PAINT_CLASS = /^((?:[a-z0-9[\]-]+:)*)(stroke|fill)-(?:([a-z]+)-(\d{2,3})|(white|black))(?:\/(\d{1,3}))?$/;
      const PAINT_ATTRIBUTES = ['stroke', 'fill'];
      const OPACITY_ATTRIBUTES = new Set(['opacity', 'strokeOpacity']);

      /** `#rgb`, `#rrggbb` or `rgba(r, g, b[, a])` to `{ color, alpha }`, or null for a keyword, `none`, `currentColor` or a variable. */
      function parsePaint(text) {
        const hex = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(text.trim());
        if (hex) {
          const h = hex[1].length === 3 ? [...hex[1]].map((c) => c + c).join('') : hex[1];
          return { color: toRgb(h.toLowerCase()), alpha: 1 };
        }
        const rgba = /^rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(?:,\s*([\d.]+)\s*)?\)$/.exec(text.trim());
        if (rgba) return { color: [Number(rgba[1]), Number(rgba[2]), Number(rgba[3])], alpha: rgba[4] === undefined ? 1 : Number(rgba[4]) };
        return null;
      }

      /**
       * The SVG shapes of `code` that are drawn only while something is selected (or active, viewed, checked ...), with the
       * colours they paint that state with, judged at 3:1 on the light and the dark surfaces. A shape is "in a selected state" when
       * its own attribute or class string is a conditional on a selected-state name (the true branch is read, a `!` swaps) or when it
       * is rendered only by such a condition (`{isSelected && <circle .../>}`). A `stroke` / `fill` attribute that a `stroke-*` /
       * `fill-*` class of the same element covers is not read (the class wins in CSS). A `fill` with a `fillOpacity` is a tint and is
       * not read. Findings: `{ file, line, token, ratio, need, on }` or `{ file, line, token, why }`.
       */
      function scanSvgSelectedCues(code, file = 'x.tsx') {
        return selectedSvgShapes(code, file).findings;
      }

      /**
       * The same walk, with the shapes it found too (T181): `{ findings, shapes }`, a shape being `{ file, line, node, strokeColours,
       * nonScaling }` (`parsed`: a source file the caller made, so that the nodes can be compared with its own) for each SVG shape that an element draws with a stroke colour in a selected state (`node` is its JSX
       * opening element, `nonScaling` whether it carries `vectorEffect="non-scaling-stroke"`).
       */
      function selectedSvgShapes(code, file = 'x.tsx', parsed = null) {
        const sf = parsed ?? ts.createSourceFile(file, code, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
        const found = [];
        const shapes = [];
        const lineOf = (node) => sf.getLineAndCharacterOfPosition(node.getStart(sf)).line + 1;
        const selectedCondition = (cond) => identifiersOf(cond).some((i) => SELECTED_NAME.test(i));
        const negated = (cond) => ts.isPrefixUnaryExpression(cond) && cond.operator === ts.SyntaxKind.ExclamationToken;
        // The literals an expression draws only in a selected state: the taken branch of a selected-state conditional, nested anywhere.
        const selectedLiterals = (expr) => {
          const out = [];
          const visit = (n) => {
            if (ts.isConditionalExpression(n) && selectedCondition(n.condition)) out.push(...literalsOf(negated(n.condition) ? n.whenFalse : n.whenTrue));
            else if (ts.isBinaryExpression(n) && n.operatorToken.kind === ts.SyntaxKind.AmpersandAmpersandToken && selectedCondition(n.left) && !negated(n.left)) out.push(...literalsOf(n.right));
            ts.forEachChild(n, visit);
          };
          visit(expr);
          return out;
        };
        const drawnOnlyWhenSelected = (element) => {
          for (let n = element, p = element.parent; p; n = p, p = p.parent) {
            if (ts.isBinaryExpression(p) && p.operatorToken.kind === ts.SyntaxKind.AmpersandAmpersandToken && p.right === n && selectedCondition(p.left) && !negated(p.left)) return true;
            if (ts.isConditionalExpression(p) && selectedCondition(p.condition) && n === (negated(p.condition) ? p.whenFalse : p.whenTrue)) return true;
          }
          return false;
        };
        const initializerOf = (attribute) => (attribute.initializer && ts.isJsxExpression(attribute.initializer) ? attribute.initializer.expression : attribute.initializer);
        const visit = (node) => {
          const opening = ts.isJsxSelfClosingElement(node) ? node : ts.isJsxElement(node) ? node.openingElement : null;
          if (opening && SVG_SHAPES.has(opening.tagName.getText(sf))) {
            const attrs = opening.attributes.properties.filter(ts.isJsxAttribute);
            const attr = (name) => attrs.find((a) => a.name.getText(sf) === name);
            const inside = drawnOnlyWhenSelected(node);
            const literalsFor = (attribute) => {
              const expr = attribute && initializerOf(attribute);
              if (!expr) return [];
              return inside ? literalsOf(expr) : selectedLiterals(expr);
            };
            // classes: every `stroke-*` / `fill-*` word of the selected-state strings, and the kinds any class string of the element covers
            const classAttr = attr('className');
            const classWords = [];
            for (const lit of literalsFor(classAttr)) {
              let at = 0;
              for (const word of lit.text.split(/(\s+)/)) {
                const offset = at;
                at += word.length;
                const m = word.trim() ? PAINT_CLASS.exec(word) : null;
                if (!m) continue;
                const variants = m[1].split(':').filter(Boolean);
                if (!isTheme(variants)) continue;
                classWords.push({ raw: word, line: sf.getLineAndCharacterOfPosition(lit.getStart(sf) + 1 + offset).line + 1, side: m[2], dark: variants.includes('dark'), alpha: m[6] === undefined ? 1 : Number(m[6]) / 100, hue: m[3] ?? m[5], shade: m[4], color: colorOf(m[3] ?? m[5], m[4]) });
              }
            }
            const coveredByClass = new Set();
            if (classAttr) {
              for (const lit of literalsOf(initializerOf(classAttr) ?? classAttr)) {
                for (const word of lit.text.split(/\s+/)) {
                  const m = PAINT_CLASS.exec(word);
                  if (m && isTheme(m[1].split(':').filter(Boolean))) coveredByClass.add(m[2]);
                }
              }
            }
            const hasOpacity = attrs.some((a) => OPACITY_ATTRIBUTES.has(a.name.getText(sf)));
            const tint = attrs.some((a) => a.name.getText(sf) === 'fillOpacity');
            const colours = [];
            for (const kind of classWords) {
              if (kind.side === 'fill' && tint) continue;
              colours.push(kind);
            }
            for (const name of PAINT_ATTRIBUTES) {
              if (coveredByClass.has(name)) continue;
              if (name === 'fill' && tint) continue;
              for (const lit of literalsFor(attr(name))) {
                const line = sf.getLineAndCharacterOfPosition(lit.getStart(sf) + 1).line + 1;
                const paint = parsePaint(lit.text);
                if (!paint) continue;
                colours.push({ raw: lit.text, line, side: `${name}-attribute`, dark: false, alpha: paint.alpha, color: paint.color });
              }
            }
            if (colours.length && hasOpacity) found.push({ file, line: lineOf(node), token: colours[0].raw, why: 'an opacity on the shape: its contrast is not the colour\'s' });
            else found.push(...judgeColours(colours, file));
            const strokeColours = colours.filter((c) => c.side === 'stroke' || c.side === 'stroke-attribute');
            if (strokeColours.length) {
              const effect = attr('vectorEffect');
              const effectLiterals = effect ? literalsOf(initializerOf(effect) ?? effect) : [];
              shapes.push({ file, line: lineOf(node), node: opening, strokeColours, nonScaling: effectLiterals.some((l) => l.text === 'non-scaling-stroke') });
            }
          }
          ts.forEachChild(node, visit);
        };
        visit(sf);
        return { findings: found.filter((f, i) => found.findIndex((g) => g.line === f.line && g.token === f.token) === i), shapes };
      }

      /**
       * The selected-state strokes of `code` that are written in drawing units (T181): a shape an element draws with a stroke colour
       * only while something is selected or active and that has no `vectorEffect="non-scaling-stroke"`. Such a stroke shrinks with
       * the figure (the Track is drawn at 0.36 and the GCF network at 0.27 at 390 px, so a 2-unit ring is half a pixel), and
       * at a device pixel ratio of 1 the state is not drawn at all. Findings: `{ file, line, token, why }`, the token being
       * the shape's first stroke colour.
       */
      function scanSvgSelectedStrokeWidths(code, file = 'x.tsx') {
        return selectedSvgShapes(code, file)
          .shapes.filter((shape) => !shape.nonScaling)
          .map((shape) => ({ file, line: shape.line, token: shape.strokeColours[0].raw, why: 'a selected-state stroke in drawing units: add vectorEffect="non-scaling-stroke" and a width in CSS px (utils/selectedStroke)' }));
      }

      /**
       * The focus rings (`<SvgFocusRing .../>`) of `code` that sit on the edge of a shape which draws its own selected-state stroke
       * (T181): in the ring's parent element, a shape with such a stroke (not inside another element of the parent). The ring's
       * `d` / `r` must then be a pushed-out copy of the shape, `ringOffsetPx(<the stroke's width>) / pxPerUnit` beyond its edge,
       * not the expression the shape itself is drawn with (an identifier is followed to its `const` declaration in the file): a
       * ring on the edge covers the outline, whose colour is the ring's neutral stroke. A `visible` ring is a layer after the shapes
       * (T173, T186): it has no parent beside the shape it rings, so it is checked against every such shape of the file. Findings:
       * `{ file, line, token, why }`.
       */
      function scanSelectedFocusRings(code, file = 'x.tsx') {
        const sf = ts.createSourceFile(file, code, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
        const { shapes } = selectedSvgShapes(code, file, sf);
        const found = [];
        const declarations = new Map();
        const collect = (n) => {
          if (ts.isVariableDeclaration(n) && ts.isIdentifier(n.name) && n.initializer) declarations.set(n.name.text, n.initializer.getText(sf));
          ts.forEachChild(n, collect);
        };
        collect(sf);
        const parentElement = (n) => {
          for (let p = n.parent; p; p = p.parent) if (ts.isJsxElement(p)) return p;
          return null;
        };
        // is `opening` a direct child of `parent`, seen through expressions (`{isSelected && (<circle/>)}`) but not through another element
        const isDirectChild = (opening, parent) => {
          for (let p = (ts.isJsxOpeningElement(opening) ? opening.parent : opening).parent; p; p = p.parent) {
            if (p === parent) return true;
            if (ts.isJsxElement(p) || ts.isJsxSelfClosingElement(p)) return false;
          }
          return false;
        };
        const visit = (node) => {
          if (ts.isJsxSelfClosingElement(node) && node.tagName.getText(sf) === 'SvgFocusRing') {
            const parent = parentElement(node);
            const isLayer = node.attributes.properties.filter(ts.isJsxAttribute).some((a) => a.name.getText(sf) === 'visible');
            const beside = isLayer ? shapes : parent ? shapes.filter((shape) => isDirectChild(shape.node, parent)) : [];
            if (beside.length) {
              const attrs = node.attributes.properties.filter(ts.isJsxAttribute);
              const geometry = attrs.find((a) => ['d', 'r'].includes(a.name.getText(sf)));
              const expr = geometry && geometry.initializer && ts.isJsxExpression(geometry.initializer) ? geometry.initializer.expression : null;
              // an identifier is followed to its `const`, and so is the callee of a call (`r={ringRadiusOf(node)}`: the helper holds the offset)
              const callee = expr && ts.isCallExpression(expr) && ts.isIdentifier(expr.expression) ? expr.expression.text : null;
              const text = expr ? (ts.isIdentifier(expr) && declarations.has(expr.text) ? declarations.get(expr.text) : callee && declarations.has(callee) ? declarations.get(callee) : expr.getText(sf)) : '';
              const siblingGeometry = beside.flatMap((shape) =>
                shape.node.attributes.properties.filter(ts.isJsxAttribute).filter((a) => ['d', 'r'].includes(a.name.getText(sf))).map((a) => (a.initializer && ts.isJsxExpression(a.initializer) ? a.initializer.expression.getText(sf) : '')));
              const line = sf.getLineAndCharacterOfPosition(node.getStart(sf)).line + 1;
              if (!text) found.push({ file, line, token: 'SvgFocusRing', why: 'the ring has no d / r expression the scan can read' });
              else if (siblingGeometry.includes(expr.getText(sf)) || siblingGeometry.includes(text)) found.push({ file, line, token: 'SvgFocusRing', why: 'the ring is the shape\'s own edge, where its selected stroke is: it covers it (the ring\'s neutral stroke is the outline\'s colour)' });
              else if (!/\bringOffsetPx\b/.test(text) || !/\bpxPerUnit\b/.test(text)) found.push({ file, line, token: 'SvgFocusRing', why: 'the ring must sit ringOffsetPx(<stroke width>) / pxPerUnit outside the shape\'s selected stroke (utils/selectedStroke)' });
            }
          }
          ts.forEachChild(node, visit);
        };
        visit(sf);
        return found;
      }

      // Selected-state strokes that stay in drawing units on purpose, each with the reason. `uses` pins the count.
      const SVG_STROKE_UNITS_ALLOWED = [
        {
          file: 'components/network/GcfNetworkGraph.tsx',
          token: '#ffffff',
          uses: 1,
          why: 'the white 3-unit outline of the selected node, a separating gap between its fill and its halo and not the cue: the halo ring is the cue and has a width in CSS px (ACTIVE_STROKE_PX)',
        },
        {
          file: 'components/dashboard/ToolOverlapMatrix.tsx',
          token: 'stroke-white',
          uses: 1,
          why: 'the 1.5-unit separator ring of an active dot of the overlap matrix: that SVG is drawn at its own pixel width (`width={width}`, `min-w-full` only widens it), so a unit is a CSS px or more at every viewport and nothing shrinks',
        },
        {
          file: 'components/dashboard/ToolOverlapMatrix.tsx',
          token: 'stroke-cyan-600',
          uses: 1,
          why: 'the 3-unit line that joins the active dots of one column of the overlap matrix (its guard is `activeRowIndices`): the same fixed-width SVG, so the line is 3 CSS px or more wide at every viewport',
        },
      ];

      // Selected-state shapes that stay under 3:1 on purpose, each with the cue that carries the state instead. `uses` pins the count.
      const SVG_SELECTED_ALLOWED = [
        {
          file: 'components/network/GcfNetworkGraph.tsx',
          token: '#ffffff',
          uses: 1,
          why: 'the white 3-unit outline of the selected node, between its fill and its halo: a separating gap, not the cue (white on the slate-50 canvas is 1.04:1 and the halo\'s tinted disc is behind it); the state is the halo ring (cyan-700 / dark cyan-500, 5.12:1 / 8.2:1), the larger node (12 against 8), its printed id and the open details drawer',
        },
        {
          file: 'components/dashboard/ToolOverlapMatrix.tsx',
          token: 'stroke-white',
          uses: 1,
          why: 'the 1.5 px separator between a dot of the matrix and the connector line through it (white on the white card): the state of the dot is its fill, cyan-600 / dark cyan-400 (3.68:1 / 9.9:1 on the card), with the "active" dot also larger (6 against 3.5)',
        },
        {
          file: 'components/dashboard/ToolOverlapMatrix.tsx',
          token: 'dark:stroke-dark-900',
          uses: 1,
          why: 'the dark-mode separator of the same dots (the card colour): the dot\'s fill carries the state',
        },
      ];

      const tokensOf = (code) => scanSvgSelectedCues(code).map((f) => f.token);

      it('flags a selected-state stroke or fill under 3:1 on its canvas, written as an attribute or as a class (the scan itself)', () => {
        // the two findings of the card: an attribute colour on a conditional, and one on a shape a selected condition renders
        const gene = scanSvgSelectedCues('const A = () => <path d={d} fill={bg} stroke={isSelected ? "#0f172a" : isHovered ? "#38bdf8" : border} strokeWidth={isSelected ? 2.5 : 1} />;');
        assert.deepStrictEqual(gene.map((f) => [f.token, f.line, f.on]), [['#0f172a', 1, 'dark surfaces (dark-950 / dark-900 / dark-800)']]);
        assert.ok(gene[0].ratio < 1.2, `slate-900 on the dark canvas is 1.12:1 (the worst dark surface reads ${gene[0].ratio})`);
        const halo = scanSvgSelectedCues('const A = () => <g>{isSelected && (<circle r={r + 6} fill="#06b6d4" fillOpacity={0.25} stroke="#06b6d4" strokeWidth={2} />)}</g>;');
        assert.deepStrictEqual(halo.map((f) => [f.token, f.ratio, f.on]), [['#06b6d4', 2.22, 'white / slate-50 / slate-100']], 'cyan-500 is 2.43:1 on white, 2.32 on slate-50, 2.22 on slate-100');
        // the fix: a class pair, in the branch or on the shape a selected condition renders
        assert.deepStrictEqual(tokensOf('const A = () => <path className={`x${isSelected ? " stroke-slate-900 dark:stroke-white" : ""}`} />;'), []);
        assert.deepStrictEqual(tokensOf('const A = () => <g>{isSelected && <circle className="stroke-cyan-700 dark:stroke-cyan-500" strokeWidth={2} />}</g>;'), []);
        // a pair half of which fails is flagged by that half; a plain pale colour fails on the light surfaces
        assert.deepStrictEqual(tokensOf('const A = () => <circle className={isSelected ? "stroke-cyan-700 dark:stroke-slate-900" : ""} />;'), ['dark:stroke-slate-900']);
        assert.deepStrictEqual(tokensOf('const A = () => <circle className={isActive ? "stroke-cyan-400" : ""} />;'), ['stroke-cyan-400']);
        assert.deepStrictEqual(tokensOf('const A = () => <circle className={isActive ? "stroke-white dark:stroke-dark-900" : ""} />;'), ['stroke-white', 'dark:stroke-dark-900'], 'a white ring on a white canvas');
        // an opaque fill is read, a tint (fillOpacity) is not
        assert.deepStrictEqual(tokensOf('const A = () => <circle className={isActive ? "fill-cyan-600 dark:fill-cyan-400" : "fill-slate-300"} />;'), []);
        assert.deepStrictEqual(tokensOf('const A = () => <circle fill="#06b6d4" fillOpacity={0.2} className="stroke-cyan-700 dark:stroke-cyan-500" />;'), []);
        assert.deepStrictEqual(tokensOf('const A = () => <g>{isSelected && <circle fill="#bae6fd" />}</g>;'), ['#bae6fd']);
        // rgba is parsed with its alpha over the surface: cyan-700 at 40 % is under 3:1
        assert.deepStrictEqual(tokensOf('const A = () => <rect stroke={isSelected ? "rgba(14, 116, 144, 0.4)" : "none"} />;'), ['rgba(14, 116, 144, 0.4)']);
        // an attribute that a class of the same element covers is not read (CSS applies the class), the class is
        assert.deepStrictEqual(tokensOf('const A = () => <line stroke={isEdgeActive ? "#06b6d4" : "#64748b"} className={isEdgeActive ? "stroke-cyan-600 dark:stroke-cyan-400" : "stroke-slate-500 dark:stroke-slate-400"} />;'), []);
        assert.deepStrictEqual(tokensOf('const A = () => <line stroke={isEdgeActive ? "#06b6d4" : "#64748b"} className={isEdgeActive ? "stroke-cyan-300" : ""} />;'), ['stroke-cyan-300']);
        // the unselected branch, a hover, an error, an unconditional shape, a text and a `<g>` are not read; a `!` swaps the branches
        assert.deepStrictEqual(tokensOf('const A = () => <path stroke={isSelected ? "#0f172a" : "#e2e8f0"} className="x" />;').filter((t) => t === '#e2e8f0'), [], 'the unselected branch is not read');
        assert.deepStrictEqual(tokensOf('const A = () => <path stroke={isHovered ? "#38bdf8" : border} />;'), []);
        assert.deepStrictEqual(tokensOf('const A = () => <path stroke={error ? "#fca5a5" : border} />;'), []);
        assert.deepStrictEqual(tokensOf('const A = () => <circle stroke="#06b6d4" />;'), [], 'drawn in every state: a graphical-object matter (T172), not a selected state');
        assert.deepStrictEqual(tokensOf('const A = () => <text stroke={isSelected ? "#ffffff" : "#000"} className={isSelected ? "stroke-white" : ""} />;'), [], 'a text colour is the T142 scan\'s and its stroke is a halo behind the letters');
        assert.deepStrictEqual(tokensOf('const A = () => <g className={isSelected ? "stroke-white" : ""} />;'), []);
        assert.deepStrictEqual(tokensOf('const A = () => <circle stroke={!isSelected ? "#e2e8f0" : "#06b6d4"} />;'), ['#06b6d4']);
        assert.deepStrictEqual(tokensOf('const A = () => <g>{!isSelected && <circle stroke="#06b6d4" />}</g>;'), [], 'rendered only when it is NOT selected: not a selected-state cue');
        // `&&` with two names (`isFamilyActive && !isSelected`) is a selected-state guard
        assert.deepStrictEqual(tokensOf('const A = () => <g>{isFamilyActive && !isSelected && <circle stroke="#06b6d4" />}</g>;'), ['#06b6d4']);
        // an opacity on a judged shape cannot be judged: it fails with its reason
        assert.match(scanSvgSelectedCues('const A = () => <circle strokeOpacity={0.5} stroke={isSelected ? "#06b6d4" : "none"} />;')[0].why, /opacity/);
        // an unknown hue is a failure, not a pass
        assert.ok(scanSvgSelectedCues('const A = () => <circle className={isSelected ? "stroke-chartreuse-500" : ""} />;').some((f) => /unknown colour/.test(f.why)));
      });

      it('keeps every selected-state stroke and fill of an SVG shape at 3:1 on the canvas in both themes, but the separators a cue beside them carries', () => {
        const found = [];
        for (const file of getAllFiles(webSrcDir, ['.tsx'])) {
          const rel = path.relative(webSrcDir, file);
          if (rel.startsWith('tests')) continue;
          found.push(...scanSvgSelectedCues(fs.readFileSync(file, 'utf-8'), rel));
        }
        const unexplained = found.filter((f) => !SVG_SELECTED_ALLOWED.some((a) => a.file === f.file && a.token === f.token));
        assert.deepStrictEqual(
          unexplained.map((f) => `${f.file}:${f.line} ${f.token} ${f.ratio ?? ''}${f.need ? `/${f.need}` : ''} ${f.on ? `on ${f.on}` : (f.why ?? '')}`),
          [],
          'the stroke or fill that marks a selected state of an SVG shape needs 3:1 on its canvas (WCAG 2.2 SC 1.4.11) in both themes: write it as a class pair (`stroke-cyan-700 dark:stroke-cyan-500`; a hex attribute has no dark: pair), or list it in SVG_SELECTED_ALLOWED with the cue that carries the state instead',
        );
        for (const a of SVG_SELECTED_ALLOWED) {
          const uses = found.filter((f) => f.file === a.file && f.token === a.token).length;
          assert.strictEqual(uses, a.uses, `${a.file} has ${uses} selected-state ${a.token} under 3:1, the entry says ${a.uses}: one was fixed (drop or lower the entry) or a new one was added`);
          assert.ok(a.why.length > 40, 'say which cue carries the state');
        }
      });

      it('reads the shapes the source draws for a selected state, so a pass is not a scan that found nothing', () => {
        const found = [];
        const shapes = [];
        for (const file of getAllFiles(webSrcDir, ['.tsx'])) {
          const rel = path.relative(webSrcDir, file);
          if (rel.startsWith('tests')) continue;
          const code = fs.readFileSync(file, 'utf-8');
          found.push(...scanSvgSelectedCues(code, rel));
          // the same shapes through a probe that records them: an attribute or class of a `<circle|path|...>` under a selected-state name
          for (const m of code.matchAll(/<(?:path|circle|rect|line|polygon|polyline|ellipse)\b[^>]*?(?:stroke|fill)[^>]*>/gs)) {
            if (/(?:[Ss]elected|[Aa]ctive|[Vv]iewed|[Cc]hecked)/.test(m[0])) shapes.push(`${rel}:${code.slice(0, m.index).split('\n').length}`);
          }
        }
        // what the allowed entries name is found (they are the ones that stay under 3:1), and the shapes with a selected-state paint exist
        for (const a of SVG_SELECTED_ALLOWED) assert.ok(found.some((f) => f.file === a.file && f.token === a.token), `${a.file}: ${a.token} is still found`);
        assert.ok(shapes.length >= 3, `the node outline, the family circle and the edge are shapes with a selected-state paint (${shapes.join(', ')})`);
        // the node's own outline is the allowed hex attribute, the one a class scan alone never saw
        assert.ok(scanSvgSelectedCues('const A = () => <circle stroke={isSelected ? "#ffffff" : "#0f172a"} />;').some((f) => f.token === '#ffffff'));
      });

      // ---- the decisions, one by one ----------------------------------------------------------------------------------------
      const slate50 = colorOf('slate', 50);
      const white = toRgb('ffffff');
      const darkCanvas = toRgb('06090e'); // the SVG canvas of both figures in dark mode (`fill-[#06090e]` = dark-950)

      it('outlines the selected gene in slate-900 on the light canvas and white on the dark one (3:1 each), where it was slate-900 on both', () => {
        const rel = 'components/visualizer/GenomicTrackCanvas.tsx';
        const code = read(rel);
        const arrow = tagWith(rel, 'strokeWidth={isSelected ? SELECTED_GENE_STROKE_PX : 1}');
        assert.match(arrow, /className=\{`transition-all duration-150 hover:brightness-110\$\{isSelected \? ' stroke-slate-900 dark:stroke-white' : ''\}`\}/);
        assert.match(arrow, /stroke=\{isHovered \? '#38bdf8' : roleCol\.border\}/, 'the attribute keeps the hover and the role border for the unselected genes');
        assert.ok(!/#0f172a/i.test(code), 'no slate-900 hex in the file: the attribute was 1.12:1 on the dark canvas');
        // the canvas of the figure is its own rect: white, and #06090e in dark mode
        assert.match(code, /className="fill-white dark:fill-\[#06090e\]"/);
        assert.deepStrictEqual(darkCanvas, colorOf('dark', 950));
        assert.ok(ratio(colorOf('slate', 900), white) >= 17 && ratio(colorOf('slate', 900), slate50) >= 16, 'light: the outline against the canvas');
        assert.ok(ratio(white, darkCanvas) >= 19, 'dark: the outline against the canvas');
        assert.ok(ratio(toRgb('0f172a'), darkCanvas) < 1.2, 'the old dark-mode outline: 1.12:1 (measured 1.12 from the render)');
        // an unselected gene draws its outline over the canvas in its role colour, 1 unit: the selected one is the neutral colour, in CSS px (T181)
        assert.match(arrow, /strokeWidth=\{isSelected \? SELECTED_GENE_STROKE_PX : 1\}/);
        // the keyboard ring of a gene (SvgFocusRing) stays: neutral under cyan, drawn after every arrow (T186); of a selected gene it is the arrow pushed outwards (T181)
        assert.match(code, /<SvgFocusRing visible d=\{ringPath\} \/>/);
      });

      it('draws the selected node\'s halo, the family glow and the active family circle with cyan-700 (dark cyan-500) and its legend swatch the same', () => {
        const rel = 'components/network/GcfNetworkGraph.tsx';
        const code = read(rel);
        const halo = tagWith(rel, 'r={r + 6}');
        const glow = tagWith(rel, 'r={r + 4}');
        for (const [name, tag] of [['halo', halo], ['glow', glow]]) {
          assert.match(tag, /className="stroke-cyan-700 dark:stroke-cyan-500"/, name);
          assert.doesNotMatch(tag, /\bstroke=/, `${name}: the attribute would be the dead colour a class covers`);
          assert.match(tag, /fill="#06b6d4"\s+fillOpacity=\{0\.2/, `${name}: the tint keeps its attribute (the export keeps fill-opacity, which it does not stamp)`);
        }
        const family = tagWith(rel, 'r={cluster.haloR}');
        assert.match(family, /stroke=\{isClusterActive \? undefined : '#8b5cf6'\}/);
        assert.match(family, /\$\{isClusterActive \? ' stroke-cyan-700 dark:stroke-cyan-500' : ''\}/);
        assert.ok(!/stroke="#06b6d4"|stroke=\{[^}]*'#06b6d4'/.test(code), 'no cyan-500 hex stroke is left');
        // the legend swatch copies the halo's colour
        assert.match(code, /w-4 h-4 rounded-full border-2 border-cyan-700 dark:border-cyan-500 bg-cyan-500\/20/);
        // the numbers: cyan-700 on the slate-50 canvas and white, cyan-500 on the dark canvas
        assert.ok(ratio(colorOf('cyan', 700), slate50) >= 5 && ratio(colorOf('cyan', 700), white) >= 5.3, 'light halo');
        assert.ok(ratio(colorOf('cyan', 500), darkCanvas) >= 8, 'dark halo');
        assert.ok(ratio(colorOf('cyan', 500), slate50) < 2.4, 'the old light halo, cyan-500: 2.32:1 (measured 2.32 from the render)');
        // the keyboard ring of a selected node is drawn outside the halo, so a focused selected node keeps both (T181: the offset is in CSS px)
        assert.match(code, /<SvgFocusRing visible cx=\{ringNode\.x\} cy=\{ringNode\.y\} r=\{ringRadiusOf\(ringNode\)\} \/>/);
        assert.match(code, /selectedNode\?\.id === node\.id \? radiusOf\(node\) \+ 6 \+ ringOffsetPx\(ACTIVE_STROKE_PX\) \/ pxPerUnit : radiusOf\(node\) \+ 5;/);
        assert.match(halo, /r=\{r \+ 6\}/);
      });

      it('draws the minimap\'s viewport window with the class pair too (it was a cyan-500 hex attribute: 2.43:1 on the white card)', () => {
        const rel = 'components/visualizer/MiniMap.tsx';
        const window = tagWith(rel, 'rx={4}');
        assert.match(window, /className="pointer-events-none stroke-cyan-700 dark:stroke-cyan-500"/);
        assert.doesNotMatch(window, /\bstroke="/);
        assert.match(read(rel), /bg-white dark:bg-dark-900/, 'the card the window sits on');
        assert.ok(ratio(colorOf('cyan', 700), white) >= 5.3 && ratio(colorOf('cyan', 500), colorOf('dark', 900)) >= 7);
      });

      // ---- T181: a width in CSS px for the strokes of a selected or active state, and the focus ring outside them -----------------
      // Both figures are drawn in a viewBox (980 and 1100 units) inside a `width="100%"` SVG, so at 390 px they are drawn at 0.36 and
      // 0.27: the selected gene's 2.5-unit outline was 0.9 px wide, the halo's 2-unit ring 0.5 px, and at a device pixel ratio of 1
      // (a narrow desktop window) the selected gene could not be told from its neighbours (selected against resting 1.00 to 1.09:1,
      // measured in T174). And the focus ring of a keyboard-focused selected gene was drawn on the arrow's own edge, where the outline
      // is, in the outline's colour: it covered it. The scans below keep both from coming back.
      const strokeWidthFindings = (code, file = 'x.tsx') => scanSvgSelectedStrokeWidths(code, file).map((f) => `${f.token}@${f.line}`);
      const ringFindings = (code, file = 'x.tsx') => scanSelectedFocusRings(code, file).map((f) => f.why);

      it('keeps every selected-state stroke of an SVG shape at a width in CSS px, but the ones that stay in drawing units for a stated reason (T181)', () => {
        const found = [];
        const seen = [];
        for (const file of getAllFiles(webSrcDir, ['.tsx'])) {
          const rel = path.relative(webSrcDir, file);
          if (rel.startsWith('tests')) continue;
          const code = fs.readFileSync(file, 'utf-8');
          found.push(...scanSvgSelectedStrokeWidths(code, rel));
          seen.push(...selectedSvgShapes(code, rel).shapes.filter((shape) => shape.nonScaling).map((shape) => `${rel}:${shape.line}`));
        }
        const unexplained = found.filter((f) => !SVG_STROKE_UNITS_ALLOWED.some((a) => a.file === f.file && a.token === f.token));
        assert.deepStrictEqual(
          unexplained.map((f) => `${f.file}:${f.line} ${f.token} ${f.why}`),
          [],
          'a stroke that marks a selected or active state is `vectorEffect="non-scaling-stroke"` with a width in CSS px, or is listed in SVG_STROKE_UNITS_ALLOWED with the reason',
        );
        for (const a of SVG_STROKE_UNITS_ALLOWED) {
          const uses = found.filter((f) => f.file === a.file && f.token === a.token).length;
          assert.strictEqual(uses, a.uses, `${a.file} has ${uses} selected-state ${a.token} strokes in drawing units, the entry says ${a.uses}`);
          assert.ok(a.why.length > 60, 'say why the stroke may shrink');
        }
        // the scan reads shapes: the gene, the halo, the glow, the family circle and the active edge are the ones with a width in CSS px
        const px = seen.map((x) => x.split(':')[0]);
        assert.strictEqual(px.filter((f) => f === 'components/visualizer/GenomicTrackCanvas.tsx').length, 1, 'the selected gene outline');
        assert.strictEqual(px.filter((f) => f === 'components/network/GcfNetworkGraph.tsx').length, 4, 'the halo, the glow, the family circle and the active edge');
      });

      it('puts the focus ring of a shape that has a selected-state stroke outside that stroke, by a distance in CSS px divided by the figure\'s scale (T181)', () => {
        const found = [];
        const rings = [];
        for (const file of getAllFiles(webSrcDir, ['.tsx'])) {
          const rel = path.relative(webSrcDir, file);
          if (rel.startsWith('tests')) continue;
          const code = fs.readFileSync(file, 'utf-8');
          found.push(...scanSelectedFocusRings(code, rel).map((f) => `${f.file}:${f.line} ${f.why}`));
          for (const m of code.matchAll(/<SvgFocusRing\b/g)) rings.push(rel);
        }
        assert.deepStrictEqual(found, [], 'a ring on the edge of a shape that draws its own selected stroke covers it: offset it with ringOffsetPx(<stroke width>) / pxPerUnit');
        assert.ok(rings.includes('components/visualizer/GenomicTrackCanvas.tsx') && rings.includes('components/network/GcfNetworkGraph.tsx'), 'the scan meets the two figures\' rings');
      });

      it('fails a selected-state stroke in drawing units and a ring on the edge of the shape it rings: the scans read the source (T181)', () => {
        // a halo / glow / outline / edge in drawing units is found, a width in CSS px is not
        assert.deepStrictEqual(strokeWidthFindings('const A = () => <g>{isSelected && <circle r={r + 6} strokeWidth={2} className="stroke-cyan-700 dark:stroke-cyan-500" />}</g>;'), ['stroke-cyan-700@1']);
        assert.deepStrictEqual(strokeWidthFindings('const A = () => <g>{isSelected && <circle r={r + 6} strokeWidth={2} vectorEffect="non-scaling-stroke" className="stroke-cyan-700 dark:stroke-cyan-500" />}</g>;'), []);
        assert.deepStrictEqual(strokeWidthFindings('const A = () => <path stroke={isSelected ? "#0f172a" : "#e2e8f0"} strokeWidth={isSelected ? 2.5 : 1} />;'), ['#0f172a@1'], 'an attribute colour in a selected state is read too');
        assert.deepStrictEqual(strokeWidthFindings('const A = () => <line className={isEdgeActive ? "stroke-cyan-600 dark:stroke-cyan-400" : "stroke-slate-500"} strokeWidth={isEdgeActive ? 2.5 : 1.25} vectorEffect={isEdgeActive ? "non-scaling-stroke" : undefined} />;'), []);
        assert.deepStrictEqual(strokeWidthFindings('const A = () => <circle stroke="#06b6d4" strokeWidth={2} />;'), [], 'drawn in every state: not a selected-state stroke');
        assert.deepStrictEqual(strokeWidthFindings('const A = () => <circle className={isSelected ? "fill-cyan-600" : ""} />;'), [], 'a fill has no width');
        // a ring on the very `d` of the selected shape, or on a `const` that does not push it out, is found
        const gene = (ring) => `const A = () => { const ringPath = ${ring}; return <g role="button"><path d={pathData} className={isSelected ? "stroke-slate-900 dark:stroke-white" : ""} vectorEffect="non-scaling-stroke" /><SvgFocusRing d={ringPath} /></g>; };`;
        assert.deepStrictEqual(ringFindings(gene('isSelected ? outsetPolygonPath(points, ringOffsetPx(4) / pxPerUnit) : pathData')), []);
        assert.match(ringFindings(gene('pathData'))[0], /own edge/, 'the ring declared as the shape\'s own edge');
        assert.match(ringFindings(gene('isSelected ? outsetPolygonPath(points, 2.5 / pxPerUnit) : pathData'))[0], /ring must sit ringOffsetPx/, 'a typed distance is not the offset of the stroke it must clear');
        assert.match(ringFindings(gene('isSelected ? outsetPolygonPath(points, ringOffsetPx(4)) : pathData'))[0], /pxPerUnit/, 'the offset is in CSS px: it needs the figure\'s scale');
        assert.match(ringFindings('const A = () => <g><path d={pathData} className={isSelected ? "stroke-slate-900" : ""} vectorEffect="non-scaling-stroke" /><SvgFocusRing d={pathData} /></g>;')[0], /own edge/);
        assert.match(ringFindings('const A = () => <g><circle r={r + 6} className={isSelected ? "stroke-cyan-700" : ""} /><SvgFocusRing cx={x} cy={y} r={r + 6} /></g>;')[0], /own edge/);
        // a ring beside shapes with no selected-state stroke, or one of another element, is not this scan's
        assert.deepStrictEqual(ringFindings('const A = () => <g><path d={pathData} stroke="#475569" /><SvgFocusRing d={pathData} /></g>;'), []);
        assert.deepStrictEqual(ringFindings('const A = () => <svg><g><circle className={isSelected ? "stroke-cyan-700" : ""} /></g><SvgFocusRing cx={x} cy={y} r={r} /></svg>;'), [], 'a shape inside another element is not a sibling');
        // a `visible` ring is a layer after the shapes (T173, T186): it has no sibling, so it is checked against every selected-stroke shape of the file
        assert.match(ringFindings('const A = () => <svg><g><circle r={r} className={isSelected ? "stroke-cyan-700" : ""} /></g><SvgFocusRing visible cx={x} cy={y} r={r} /></svg>;')[0], /own edge/, 'a layer ring on the shape\'s own radius');
        assert.match(ringFindings('const A = () => <svg><g><circle r={r} className={isSelected ? "stroke-cyan-700" : ""} /></g><SvgFocusRing visible cx={x} cy={y} r={r + 9} /></svg>;')[0], /ringOffsetPx/, 'a layer ring offset by a typed distance');
        assert.deepStrictEqual(ringFindings('const A = () => <svg><g><circle r={r} className={isSelected ? "stroke-cyan-700" : ""} /></g><SvgFocusRing visible cx={x} cy={y} r={r + ringOffsetPx(2) / pxPerUnit} /></svg>;'), []);
        assert.deepStrictEqual(ringFindings('const A = () => <svg><circle r={r} className="cursor-pointer" /><SvgFocusRing visible cx={x} cy={y} r={r} /></svg>;'), [], 'no selected-state stroke in the file: nothing to cover');
        // the real sources, each with the one thing the card is about taken out
        const mutated = (rel, from, to) => {
          const code = read(rel);
          assert.ok(code.includes(from), `${rel}: ${from} not found`);
          return code.replace(from, to);
        };
        const gcf = 'components/network/GcfNetworkGraph.tsx';
        const trk = 'components/visualizer/GenomicTrackCanvas.tsx';
        const haloTag = tagWith(gcf, 'r={r + 6}');
        const glowTag = tagWith(gcf, 'r={r + 4}');
        const familyTag = tagWith(gcf, 'r={cluster.haloR}');
        const geneTag = tagWith(trk, 'strokeWidth={isSelected ? SELECTED_GENE_STROKE_PX : 1}');
        const edgeTag = tagWith(gcf, 'strokeWidth={isEdgeActive ? ACTIVE_EDGE_PX : 1.25}');
        assert.deepStrictEqual(strokeWidthFindings(read(gcf), gcf).filter((f) => !f.startsWith('#ffffff')), []);
        for (const [rel, tag, label] of [[gcf, haloTag, 'halo'], [gcf, glowTag, 'glow'], [gcf, familyTag, 'family circle'], [gcf, edgeTag, 'active edge'], [trk, geneTag, 'selected gene']]) {
          const without = mutated(rel, tag, tag.replace(/\s*vectorEffect=(?:"non-scaling-stroke"|\{[^}]*\})/, ''));
          const found = strokeWidthFindings(without, rel).filter((f) => !f.startsWith('#ffffff'));
          assert.strictEqual(found.length, 1, `${label} without its vectorEffect is one finding (${found})`);
        }
        // the rings: back on the shape's edge, or offset in drawing units
        assert.match(ringFindings(mutated(trk, '<SvgFocusRing visible d={ringPath} />', '<SvgFocusRing visible d={pathData} />'), trk)[0], /own edge/);
        assert.match(ringFindings(mutated(trk, 'ringOffsetPx(SELECTED_GENE_STROKE_PX) / pxPerUnit', 'ringOffsetPx(SELECTED_GENE_STROKE_PX)'), trk)[0], /pxPerUnit/);
        assert.match(ringFindings(mutated(trk, 'ringOffsetPx(SELECTED_GENE_STROKE_PX) / pxPerUnit', '2.5 / pxPerUnit'), trk)[0], /ringOffsetPx/);
        assert.match(ringFindings(mutated(gcf, 'r={ringRadiusOf(ringNode)} />', 'r={radiusOf(ringNode) + 9} />'), gcf)[0], /ringOffsetPx/);
        assert.match(ringFindings(mutated(gcf, 'radiusOf(node) + 6 + ringOffsetPx(ACTIVE_STROKE_PX) / pxPerUnit', 'radiusOf(node) + 6 + ringOffsetPx(ACTIVE_STROKE_PX)'), gcf)[0], /pxPerUnit/);
        assert.match(ringFindings(mutated(gcf, 'r={ringRadiusOf(ringNode)} />', 'r={radiusOf(ringNode) + 6} />'), gcf)[0], /ringOffsetPx/, 'the halo\'s own radius is no ring');
        // a helper call the scan follows: a ring whose radius is a call of a helper that holds no offset
        assert.match(ringFindings('const ringOf = (n) => n.r + 9; const A = () => <svg><g><circle r={r} className={isSelected ? "stroke-cyan-700" : ""} /></g><SvgFocusRing visible cx={x} cy={y} r={ringOf(n)} /></svg>;')[0], /ringOffsetPx/, 'a call of a helper without the offset');
        assert.deepStrictEqual(ringFindings('const ringOf = (n) => n.r + ringOffsetPx(2) / pxPerUnit; const A = () => <svg><g><circle r={r} className={isSelected ? "stroke-cyan-700" : ""} /></g><SvgFocusRing visible cx={x} cy={y} r={ringOf(n)} /></svg>;'), [], 'a call of a helper that holds it');
        // and the unmutated sources have none
        assert.deepStrictEqual(ringFindings(read(trk), trk), []);
        assert.deepStrictEqual(ringFindings(read(gcf), gcf), []);
      });

      it('places the popover of a focused gene from its arrow, not from the group that also holds its (bigger, hidden) ring (T181)', () => {
        const code = read('components/visualizer/GenomicTrackCanvas.tsx');
        const from = code.indexOf('const placePopover = useCallback(');
        const place = code.slice(from, code.indexOf('const viewportRef = useRef(viewport);', from));
        assert.match(place, /const rect = \(element\.querySelector\('path'\) \?\? element\)\.getBoundingClientRect\(\);/);
        assert.match(place, /y: rect\.bottom - box\.top/);
        // the arrow is the only path of the gene's group: the ring is a layer of its own since T186, so the group's box is the arrow's
        const arrow = code.slice(code.indexOf('const GeneArrow'), code.indexOf('GeneArrow.displayName'));
        assert.strictEqual((arrow.match(/<path\b/g) ?? []).length, 1, 'the arrow is the one path of the gene\'s group');
        assert.doesNotMatch(arrow, /SvgFocusRing/, 'no ring inside the group');
      });

      it('draws the selected gene\'s outline as a band of 2 CSS px outside an arrow that keeps all its height, and its ring beyond a clear gap (T181)', () => {
        const rel = 'components/visualizer/GenomicTrackCanvas.tsx';
        const code = read(rel);
        const arrow = tagWith(rel, 'strokeWidth={isSelected ? SELECTED_GENE_STROKE_PX : 1}');
        assert.match(arrow, /vectorEffect=\{isSelected \? 'non-scaling-stroke' : undefined\}/, 'a width in CSS px');
        assert.match(arrow, /paintOrder=\{isSelected \? 'stroke' : undefined\}/, 'painted under the fill: only the outer half shows');
        // the fill the stroke is painted under is opaque (a translucent one would show the inner half): every role colour is a 6-digit hex
        const colours = read('utils/colorScales.ts');
        const roleFills = [...colours.slice(colours.indexOf('export const ROLE_COLORS'), colours.indexOf('export const CLASS_COLORS')).matchAll(/bg: '(#[0-9a-fA-F]+)'/g)].map((m) => m[1]);
        assert.ok(roleFills.length >= 6 && roleFills.every((hex) => /^#[0-9a-f]{6}$/i.test(hex)), `opaque role fills: ${roleFills}`);
        assert.match(arrow, /fill=\{roleCol\.bg\}/);
        // the numbers: the visible band is half of the stroke, a whole pixel row at any offset; the 0.36 scale of 390 px
        assert.strictEqual(SELECTED_GENE_STROKE_PX, 4);
        assert.ok(SELECTED_GENE_STROKE_PX / 2 >= 2, 'the band outside the edge covers a whole pixel row at any offset');
        const arrowPxAt390 = 22 * 0.36;
        assert.ok(arrowPxAt390 > 7.9 && arrowPxAt390 < 8, 'the arrow is 8 px high at 390 px');
        assert.ok(2.5 / 2 * 2 / arrowPxAt390 > 0.3, 'centred on the edge, a 2.5 px outline took more than 30 % of that height (the render left about 4 px of role colour)');
        // the ring: the outermost stroke of SvgFocusRing, its keyline, starts FOCUS_RING_GAP_PX beyond the outline's outer edge (T200: it was the neutral stroke)
        assert.strictEqual(FOCUS_RING_NEUTRAL_PX, 5);
        assert.strictEqual(FOCUS_RING_COLOUR_PX, 2.5);
        assert.strictEqual(FOCUS_RING_KEYLINE_PX, 2);
        assert.ok(FOCUS_RING_GAP_PX >= 1, 'a visible gap, a whole pixel at device pixel ratio 1');
        assert.strictEqual(ringOffsetPx(SELECTED_GENE_STROKE_PX), 7.75);
        assert.strictEqual(ringOffsetPx(SELECTED_GENE_STROKE_PX) - FOCUS_RING_HALF_WIDTH_PX - SELECTED_GENE_STROKE_PX / 2, FOCUS_RING_GAP_PX, 'the ring\'s inner keyline edge is the outline\'s outer edge plus the gap');
        assert.strictEqual(ringReachPx(SELECTED_GENE_STROKE_PX), 12.25, 'to the outer edge of the ring\'s keyline (T200; 8.25 before it)');
        const ring = read('components/common/SvgFocusRing.tsx');
        assert.match(ring, /strokeWidth=\{width\}/, 'each stroke\'s width comes from FOCUS_RING_STROKES (T200)');
        assert.doesNotMatch(ring, /strokeWidth=\{\d/, 'no width is typed in the component: the widths are the constants the offset is computed from');
        assert.deepStrictEqual(FOCUS_RING_STROKES.map((stroke) => stroke.width), [FOCUS_RING_NEUTRAL_PX + 2 * FOCUS_RING_KEYLINE_PX, FOCUS_RING_NEUTRAL_PX, FOCUS_RING_COLOUR_PX]);
        assert.match(code, /const ringPath = isSelected \? outsetPolygonPath\(points, ringOffsetPx\(SELECTED_GENE_STROKE_PX\) \/ pxPerUnit\) : pathData;/);
        assert.match(code, /const pxPerUnit = useSvgPxPerUnit\(svgRef, \[canvasWidth\]\);/, 'the scale of the canvas is measured, again whenever its viewBox changes (T197)');
        assert.match(code, /pxPerUnit=\{pxPerUnit\}/, 'and handed to the ring of the focused gene (T186: the arrows no longer need it)');
        // T125's roving tabindex stays, and the box outline stays off: the ring is the one indicator (T186: no `group`, the ring is not inside)
        assert.match(code, /className="cursor-pointer svg-own-focus-ring"/);
      });

      it('draws the GCF halo, the active family\'s glow and circle and the active edge with a width in CSS px, and the selected node\'s ring outside its halo (T181)', () => {
        const rel = 'components/network/GcfNetworkGraph.tsx';
        const code = read(rel);
        for (const needle of ['r={r + 6}', 'r={r + 4}']) {
          const tag = tagWith(rel, needle);
          assert.match(tag, /strokeWidth=\{ACTIVE_STROKE_PX\}/, needle);
          assert.match(tag, /vectorEffect="non-scaling-stroke"/, needle);
        }
        const family = tagWith(rel, 'r={cluster.haloR}');
        assert.match(family, /strokeWidth=\{isClusterActive \? ACTIVE_STROKE_PX : 1\}/);
        assert.match(family, /vectorEffect=\{isClusterActive \? 'non-scaling-stroke' : undefined\}/);
        const edge = tagWith(rel, 'strokeWidth={isEdgeActive ? ACTIVE_EDGE_PX : 1.25}');
        assert.match(edge, /vectorEffect=\{isEdgeActive \? 'non-scaling-stroke' : undefined\}/);
        // a line 2 px wide always covers one whole pixel row; the ring: 2 px of halo, a gap, then the ring's keyline and its 5 px stroke
        assert.strictEqual(ACTIVE_STROKE_PX, 2);
        assert.strictEqual(ACTIVE_EDGE_PX, 2.5);
        assert.strictEqual(ringOffsetPx(ACTIVE_STROKE_PX), 6.75);
        assert.strictEqual(ringOffsetPx(ACTIVE_STROKE_PX) - FOCUS_RING_HALF_WIDTH_PX - ACTIVE_STROKE_PX / 2, FOCUS_RING_GAP_PX);
        // the node's resting outline and the family circle's resting dash stay in drawing units: a resting thing is not a state
        assert.match(code, /stroke=\{isClusterActive \? undefined : '#8b5cf6'\}/);
        // the minimap's viewport window (a state of the figure, drawn at 0.3 at 390 px: 0.45 px wide) has a width in CSS px as well
        const window = tagWith('components/visualizer/MiniMap.tsx', 'rx={4}');
        assert.match(window, /vectorEffect="non-scaling-stroke"/);
        assert.match(window, /strokeWidth=\{1\.5\}/);
      });

      it('leaves the details drawer as the cue of a selected GCF node under it at 390 px: selection and drawer are one state, named by the node (T181)', () => {
        // Measured in T174: at 390 px the drawer (282 x 474 px at 54,115 of a 390 x 844 window) lies over the selected node of the demo's
        // network, and any overlay does: the figure is 300 x 245 px in the middle of a canvas that is at least 700 px high, and the
        // drawer takes 474 of it. A drawer below the figure would sit 700 px under the tap; a halo cannot be drawn under an opaque card.
        // What carries the state there is the drawer, because `selectedNode` is what opens it (no node is selected with the drawer shut), it
        // names the node, and the node says so to assistive technology.
        const rel = 'components/network/GcfNetworkGraph.tsx';
        const code = read(rel);
        assert.match(code, /\{selectedNode && \(\s*<div\s+id="gcf-node-details"/, 'the drawer is rendered exactly while a node is selected');
        const drawer = findOpeningTags(code, 'div').find((d) => /id="gcf-node-details"/.test(d.attributes));
        assert.match(drawer.attributes, /role="region"/);
        assert.match(drawer.attributes, /aria-label=\{`Details of \$\{selectedNode\.id\}`\}/, 'named by the node it opens for');
        assert.match(code, /<span className="font-mono font-bold text-slate-900 dark:text-cyan-300 text-xs">\s*\{selectedNode\.id\}\s*<\/span>/, 'and prints its id first');
        const node = findOpeningTags(code, 'g').find((g) => /role="button"/.test(g.attributes));
        assert.match(node.attributes, /aria-expanded=\{isSelected\}/);
        assert.match(node.attributes, /aria-controls=\{isSelected \? 'gcf-node-details' : undefined\}/);
        assert.match(code, /className="absolute top-4 right-4 left-4 sm:left-auto sm:w-80 /, 'the drawer stays an overlay on the figure (a bottom sheet would cover it as well, and a drawer below it is out of sight)');
        assert.strictEqual((code.match(/setSelectedNode\((?!null)/g) ?? []).length, 1, 'a node is selected in one place');
        assert.match(code.slice(code.indexOf('const openDetails'), code.indexOf('const closeDetails')), /setSelectedNode\(node\);/, 'openDetails, which is what opens the drawer');
      });

      it('exports the figures with the stroke widths in the file\'s own units: the clone drops `vector-effect`, which kept an outline 2 px wide however large the file was shown (T181)', () => {
        const exporter = read('utils/exportUtils.ts');
        assert.match(exporter, /to\.removeAttribute\('vector-effect'\);/);
        // it is dropped before the computed styles are stamped, outside the try: a style that cannot be read leaves no stray attribute
        assert.ok(exporter.indexOf("to.removeAttribute('vector-effect')") < exporter.indexOf('const cs = window.getComputedStyle(from)'));
        for (const prop of ['stroke', 'stroke-width']) assert.ok(/const INLINE_PROPS = \[([^\]]*)\]/.exec(exporter)[1].includes(`'${prop}'`), `${prop} is stamped`);
      });

      it('keeps a class-drawn stroke in an exported SVG: the exporter stamps the light-theme computed stroke, its width and its fill, and the engine writes the pair', async () => {
        // utils/exportUtils.ts clones the figure, reads the LIVE figure's computed styles with `<html class="dark">` off and stamps them on
        // the clone: `stroke` and `stroke-width` are in its list, so the outline of the selected gene and the halo of the selected node
        // (both classes, which a file with no stylesheet does not carry) leave as slate-900 and cyan-700. `fill-opacity` is not stamped:
        // the halo's tint is an attribute, which the clone keeps.
        const exporter = read('utils/exportUtils.ts');
        const props = /const INLINE_PROPS = \[([^\]]*)\]/.exec(exporter);
        assert.ok(props, 'the stamped properties');
        for (const p of ['fill', 'stroke', 'stroke-width']) assert.ok(props[1].includes(`'${p}'`), `${p} is stamped`);
        assert.match(exporter, /withLightTheme\(\(\) => \{\s*inlineComputedStyles\(live, copy\);/);
        assert.match(exporter, /to\.setAttribute\(prop, val\)/);
        // Tailwind 3.4 writes both halves of each pair (a class that is not in the sheet draws nothing)
        const postcss = createRequire(import.meta.url)('postcss');
        const tailwindcss = createRequire(import.meta.url)('tailwindcss');
        const config = (await import(pathToFileURL(path.join(webDir, 'tailwind.config.js')).href)).default;
        const names = 'stroke-slate-900 dark:stroke-white stroke-cyan-700 dark:stroke-cyan-500';
        const out = await postcss([tailwindcss({ ...config, content: [{ raw: names, extension: 'html' }] })]).process('@tailwind utilities;', { from: undefined });
        assert.match(out.css, /\.stroke-slate-900\s*\{\s*stroke:\s*#0f172a/);
        assert.match(out.css, /\.stroke-cyan-700\s*\{\s*stroke:\s*#0e7490/);
        assert.match(out.css, /\.dark\\:stroke-white:is\(\.dark \*\)\s*\{\s*stroke:\s*#fff/);
        assert.match(out.css, /\.dark\\:stroke-cyan-500:is\(\.dark \*\)\s*\{\s*stroke:\s*#06b6d4/);
      });
    });
  });

  describe("A candidate captain's orientation against the BGC's first gene is highlighted, worded from one helper and never carried by colour alone (T193)", () => {
    // The user's criterion after the demo: a captain oriented like the BGC's first gene is more reliable, so a table of BGCs, the
    // BGC page's Mobilome tab and Track 2 draw THAT state apart from the others (utils/captainOrientation.ts holds the words, whose
    // oracles are in captainOrientation.test.mjs). This scan pins how the views use the helper and how the chip and the marker are
    // drawn; each scan is run over mutated sources below.
    const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
    const CELL = 'components/common/NearestCaptainCell.tsx';
    const CHIP = 'components/common/CaptainOrientationChip.tsx';
    const TAB = 'components/inspector/MobilomeDeepDive.tsx';
    const TRACK = 'components/visualizer/GenomicTrackCanvas.tsx';
    const PAGE = 'pages/VisualizerPage.tsx';
    const HELPER = 'utils/captainOrientation.ts';
    const stripComments = (code) =>
      code.replace(/\{\/\*[\s\S]*?\*\/\}/g, '').replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '');
    const only = (findings, text) =>
      assert.ok(findings.length === 1 && findings[0].includes(text), `expected one finding about "${text}", got ${JSON.stringify(findings)}`);
    const swap = (code, from, to) => {
      assert.ok(code.includes(from), `mutation anchor missing: ${from}`);
      return code.replace(from, to);
    };

    // (1) Every view that reads nearest_captain reads its orientation through the shared helper, and none reads the raw fields.
    const viewSources = () => {
      const files = {};
      for (const file of getAllFiles(webSrcDir, ['.ts', '.tsx'])) {
        const rel = path.relative(webSrcDir, file).split(path.sep).join('/');
        if (rel === HELPER || rel === 'types/bgc.ts' || rel.startsWith('tests/')) continue;
        files[rel] = fs.readFileSync(file, 'utf-8');
      }
      return files;
    };
    function readFindings(files) {
      const found = [];
      for (const [rel, source] of Object.entries(files)) {
        const code = stripComments(source);
        if (code.includes('nearest_captain') && !/\bcaptainOrientation\(/.test(code)) found.push(`${rel} reads nearest_captain without reading its orientation through captainOrientation()`);
        const raw = code.match(/\.(strand_relation|first_gene_strand|first_gene_id|captain_strand)\b/);
        if (raw) found.push(`${rel} reads ${raw[1]} itself: the wording of the orientation is the helper's (by what the producer recorded, T125)`);
      }
      return found;
    }
    it('reads the orientation through captainOrientation() in every view that shows the nearest captain, and nowhere from the raw fields', () => {
      const files = viewSources();
      assert.deepStrictEqual(readFindings(files), []);
      const readers = Object.entries(files).filter(([, source]) => stripComments(source).includes('nearest_captain')).map(([rel]) => rel).sort();
      assert.deepStrictEqual(readers, [CELL, TAB, TRACK].sort(), 'the three places that show the nearest captain');
    });
    it('fails a view that reads the orientation itself or stops asking the helper (the scan itself)', () => {
      const files = viewSources();
      only(readFindings({ ...files, [CELL]: swap(files[CELL], 'captainOrientation(nearest)', 'nearest') }), `${CELL} reads nearest_captain without`);
      only(readFindings({ ...files, [TAB]: swap(files[TAB], 'const orientation = nearest ? captainOrientation(nearest) : null;', 'const orientation = null;') }), `${TAB} reads nearest_captain without`);
      only(readFindings({ ...files, [TRACK]: files[TRACK].replaceAll('captainOrientation(', 'identity(') }), `${TRACK} reads nearest_captain without`);
      only(readFindings({ ...files, [TAB]: files[TAB] + "\nconst quick = (n) => n.strand_relation === 'same';" }), 'reads strand_relation itself');
      only(readFindings({ ...files, [CELL]: files[CELL] + '\nconst id = (n) => n.first_gene_id;' }), 'reads first_gene_id itself');
    });

    // (2) The chip: the three states and the older report's differ by fill, border, words and arrows, never by colour alone.
    const chipStyles = (source) => {
      const block = source.slice(source.indexOf('const CHIP_STYLE'), source.indexOf('};', source.indexOf('const CHIP_STYLE')));
      const styles = {};
      for (const m of block.matchAll(/\b(same|opposite|undetermined|not_recorded):\s*'([^']*)'/g)) styles[m[1]] = m[2];
      return styles;
    };
    function chipFindings(source) {
      const found = [];
      const styles = chipStyles(source);
      if (Object.keys(styles).length !== 4) return ['CHIP_STYLE has an entry for each of the four states'];
      const classes = (state) => styles[state].split(/\s+/);
      if (!classes('same').includes('bg-cyan-600') || !classes('same').includes('dark:bg-cyan-400')) found.push('`same` is the filled chip: bg-cyan-600 (dark: bg-cyan-400)');
      for (const state of ['opposite', 'undetermined', 'not_recorded']) {
        if (!classes(state).includes('bg-white') || classes(state).some((c) => /^(dark:)?bg-cyan-/.test(c))) found.push(`${state} is an outlined chip on the surface (bg-white dark:bg-dark-900), never filled like \`same\``);
      }
      for (const state of ['undetermined', 'not_recorded']) if (!classes(state).includes('border-dashed')) found.push(`${state} has a dashed border`);
      for (const state of ['same', 'opposite']) if (classes(state).includes('border-dashed')) found.push(`${state} has a solid border`);
      if (!/<span className="inline-flex items-center gap-0\.5" aria-hidden="true">/.test(source)) found.push('the arrows are decorative (aria-hidden): the words carry the state');
      if (!/<span>\{orientation\.chipText\}<\/span>/.test(source)) found.push('the chip prints its words, visible text and not sr-only');
      for (const icon of ['ArrowRight', 'ArrowLeft', 'CircleQuestionMark']) if (!new RegExp(`<${icon} className="w-3\\.5 h-3\\.5"`).test(source)) found.push(`the glyph uses ${icon} for its strand`);
      if (!/data-captain-orientation=\{orientation\.state\}/.test(source)) found.push('the chip carries data-captain-orientation');
      if (/shrink-0/.test(source)) found.push('a chip is in a wrapping row: no shrink-0 (T171)');
      if (!/max-w-full/.test(source)) found.push('the chip may not be wider than its row');
      return found;
    }
    it('draws `same` as the one filled chip, the others outlined with their own border and arrows', () => {
      const chip = read(CHIP);
      assert.deepStrictEqual(chipFindings(chip), []);
      const helper = read(HELPER);
      for (const [state, words] of [['same', 'Oriented like first gene'], ['opposite', 'Oriented against first gene'], ['undetermined', 'Orientation undetermined'], ['not_recorded', 'Orientation not recorded']]) {
        assert.ok(helper.includes(`${state}: '${words}'`), `${state}: ${words}`);
      }
    });
    it('fails a chip that is filled for the wrong state, loses its dashes, its arrows or its words (the scan itself)', () => {
      const chip = read(CHIP);
      const sameFill = 'same: \'bg-cyan-600 dark:bg-cyan-400';
      only(chipFindings(swap(chip, sameFill, "same: 'bg-white dark:bg-dark-900")), '`same` is the filled chip');
      only(chipFindings(swap(chip, "opposite: 'bg-white dark:bg-dark-900", "opposite: 'bg-cyan-600 dark:bg-cyan-400")), 'opposite is an outlined chip');
      only(chipFindings(swap(chip, 'border-dashed border-slate-500 dark:border-slate-400 font-semibold\',\n  not_recorded', 'border-slate-500 dark:border-slate-400 font-semibold\',\n  not_recorded')), 'undetermined has a dashed border');
      only(chipFindings(swap(chip, '<span className="inline-flex items-center gap-0.5" aria-hidden="true">', '<span className="inline-flex items-center gap-0.5">')), 'decorative');
      only(chipFindings(swap(chip, '<span>{orientation.chipText}</span>', '<span className="sr-only">{orientation.chipText}</span>')), 'prints its words');
      only(chipFindings(swap(chip, '<ArrowLeft className="w-3.5 h-3.5"', '<ArrowRight className="w-3.5 h-3.5"')), 'ArrowLeft');
      only(chipFindings(swap(chip, 'inline-flex max-w-full items-center', 'inline-flex max-w-full shrink-0 items-center')), 'shrink-0');
      only(chipFindings(swap(chip, 'inline-flex max-w-full items-center', 'inline-flex items-center')), 'wider than its row');
    });

    // (3) Contrast of the chip, from the palette: the text on its fill at 4.5:1, the fill (or the border of an outlined chip) against
    // each surface the chip sits on at 3:1, in both themes; and `same` is told from the others in a greyscale picture.
    const colourClass = /(?:^|\s)(dark:)?(text|bg|border)-(white|[a-z]+-\d{2,3})(?=\s|$)/g;
    function chipColours(style) {
      const out = { light: {}, dark: {} };
      for (const m of style.matchAll(colourClass)) {
        const [hue, shade] = m[3] === 'white' ? ['white', null] : m[3].split(/-(?=\d)/);
        out[m[1] ? 'dark' : 'light'][m[2]] = colorOf(hue, shade);
      }
      // a colour with no `dark:` pair applies in the dark theme too
      out.dark = { ...out.light, ...out.dark };
      return out;
    }
    const SURFACES = { light: [colorOf('white'), colorOf('slate', 50), colorOf('slate', 100)], dark: [colorOf('dark', 950), colorOf('dark', 900), colorOf('dark', 800)] };
    const greyLevel = (rgb) => luminance(rgb);
    function contrastFindings(source) {
      const found = [];
      const styles = chipStyles(source);
      for (const state of Object.keys(styles)) {
        const colours = chipColours(styles[state]);
        for (const theme of ['light', 'dark']) {
          const c = colours[theme];
          if (!c.text || !c.bg || !c.border) { found.push(`${state} (${theme}) has no complete text/bg/border triple`); continue; }
          const textOnFill = ratio(c.text, c.bg);
          if (textOnFill < 4.5) found.push(`${state} (${theme}): text on its fill ${textOnFill.toFixed(2)}:1 < 4.5`);
          // an outlined chip's border, a filled chip's fill: the shape's edge against every surface under it
          const edge = state === 'same' ? c.bg : c.border;
          for (const surface of SURFACES[theme]) {
            const edgeOnSurface = ratio(edge, surface);
            if (edgeOnSurface < 3) found.push(`${state} (${theme}): ${state === 'same' ? 'fill' : 'border'} against a surface ${edgeOnSurface.toFixed(2)}:1 < 3`);
          }
        }
      }
      // greyscale: `same` is a mid-to-dark fill on the light theme and a pale one on the dark theme; the outlined chips are the surface itself
      for (const theme of ['light', 'dark']) {
        const same = chipColours(styles.same)[theme].bg;
        for (const other of ['opposite', 'undetermined', 'not_recorded']) {
          const fill = chipColours(styles[other])[theme].bg;
          const gap = ratio(same, fill);
          if (gap < 3) found.push(`same vs ${other} (${theme}): fills differ ${gap.toFixed(2)}:1 < 3 in greyscale (luminance ${greyLevel(same).toFixed(3)} vs ${greyLevel(fill).toFixed(3)})`);
        }
      }
      return found;
    }
    it('holds 4.5:1 for every chip text and 3:1 for its fill or border on every surface, and tells `same` from the others in greyscale', () => {
      assert.deepStrictEqual(contrastFindings(read(CHIP)), []);
    });
    it('fails a chip whose colours drop under those ratios (the scan itself)', () => {
      const chip = read(CHIP);
      assert.ok(contrastFindings(swap(chip, "same: 'bg-cyan-600 dark:bg-cyan-400", "same: 'bg-cyan-500 dark:bg-cyan-400")).some((f) => f.startsWith('same (light): fill against a surface')));
      assert.ok(contrastFindings(swap(chip, 'text-slate-950 border-cyan-700', 'text-slate-700 border-cyan-700')).some((f) => f.includes('text on its fill')));
      assert.ok(contrastFindings(swap(chip, "opposite: 'bg-white dark:bg-dark-900 text-slate-700 dark:text-slate-300 border-slate-500", "opposite: 'bg-white dark:bg-dark-900 text-slate-700 dark:text-slate-300 border-slate-300")).some((f) => f.startsWith('opposite (light): border against a surface')));
      assert.ok(contrastFindings(swap(chip, "same: 'bg-cyan-600 dark:bg-cyan-400", "same: 'bg-slate-50 dark:bg-dark-900")).some((f) => f.startsWith('same vs opposite')));
    });

    // (4) Track 2: the nearest captain oriented like the first gene is drawn apart by an outline in CSS px (a class pair, never a hex
    // attribute), named in its label and its accessible name, and the legend says what the outline means.
    function markerFindings(source) {
      const found = [];
      const captains = source.slice(source.indexOf('const CaptainTrack'), source.indexOf('CaptainTrack.displayName'));
      if (!/const isOriented = isNearest && orientation\?\.highlighted === true;/.test(captains)) found.push('only the nearest captain, and only when its orientation is highlighted (same), is drawn apart');
      if (!/className=\{isOriented \? 'fill-purple-600 dark:fill-purple-400 stroke-slate-900 dark:stroke-white' : 'fill-purple-600 dark:fill-purple-400'\}/.test(captains)) found.push('the outline is a class pair (stroke-slate-900 dark:stroke-white), never a hex attribute: it has no dark pair (T174)');
      if (!/vectorEffect=\{isOriented \? 'non-scaling-stroke' : undefined\}/.test(captains)) found.push('the outline keeps its width in CSS px at any figure scale (non-scaling-stroke, T181)');
      if (!/strokeWidth=\{isOriented \? ORIENTED_MARKER_STROKE_PX : undefined\}/.test(captains)) found.push('the outline is ORIENTED_MARKER_STROKE_PX wide');
      if (!/paintOrder=\{isOriented \? 'stroke' : undefined\}/.test(captains)) found.push('the outline is painted under the opaque fill, so the marker keeps its height (T181)');
      if (/stroke=("#|\{'#)/.test(captains) || /stroke=\{isOriented \? '#/.test(captains)) found.push('no hex stroke attribute on a captain marker');
      if (!/stroke=\{isOriented \? undefined : 'none'\}/.test(captains)) found.push('a captain that is not oriented keeps stroke="none", as before');
      if (!/const suffix = isNearest && orientation \? captainMarkerSuffix\(orientation\) : null;/.test(captains)) found.push("the nearest captain's label carries the chip's words");
      if (!/orientationDetail\(nearest\)/.test(captains)) found.push("the marker's accessible name and tooltip say the orientation with both strands");
      if (!/<g key=\{captain\.gene_id\} role="img" aria-label=\{description\}>/.test(captains)) found.push('the marker stays one role="img" with its name (no new tab stop, T125)');
      if (/tabIndex|onClick|onKeyDown/.test(captains)) found.push('Track 2 stays one tab stop per figure: the marker is not a control');
      if (!/captainNoneWithin\(thresholdBp, contigCaptains\.length, scaffold\)\.text/.test(source)) found.push('a view with no captain and none within the threshold says so, with the threshold');
      if (!/nearestOrientation\?\.highlighted && \(/.test(source)) found.push('the legend names the outline when it is drawn');
      if (!/border-2 border-slate-900 dark:border-white/.test(source)) found.push('the legend swatch has the same outline as the marker');
      if (!/Outlined: the nearest captain, oriented like the BGC&apos;s first gene/.test(source)) found.push('the legend says what the outline means');
      return found;
    }
    it('draws the oriented captain apart by a class-pair outline kept in CSS px, names it, and explains it in the legend', () => {
      assert.deepStrictEqual(markerFindings(read(TRACK)), []);
      assert.ok(read(HELPER).includes('export const ORIENTED_MARKER_STROKE_PX = 4;'));
      // the outline against the canvas it is drawn on: slate-900 on white, white on #06090e
      assert.ok(ratio(colorOf('slate', 900), colorOf('white')) >= 3);
      assert.ok(ratio(colorOf('white'), toRgb('06090e')) >= 3);
      assert.match(read(TRACK), /className="fill-white dark:fill-\[#06090e\]"/, 'the canvas the outline is drawn on');
    });
    it('fails a marker whose outline is a hex attribute, scales with the figure or is the only cue (the scan itself)', () => {
      const track = read(TRACK);
      only(markerFindings(swap(track, "'fill-purple-600 dark:fill-purple-400 stroke-slate-900 dark:stroke-white'", "'fill-purple-600 dark:fill-purple-400'")), 'class pair');
      only(markerFindings(swap(track, "vectorEffect={isOriented ? 'non-scaling-stroke' : undefined}", '')), 'CSS px');
      only(markerFindings(swap(track, "paintOrder={isOriented ? 'stroke' : undefined}", '')), 'painted under');
      only(markerFindings(swap(track, "const isOriented = isNearest && orientation?.highlighted === true;", 'const isOriented = isNearest;')), 'only the nearest captain');
      only(markerFindings(swap(track, "const suffix = isNearest && orientation ? captainMarkerSuffix(orientation) : null;", 'const suffix = null;')), 'label carries');
      only(markerFindings(swap(track, '{captainRunState === \'captains\' && nearestOrientation?.highlighted && (', '{false && (')), 'legend names');
      only(markerFindings(swap(track, '<g key={captain.gene_id} role="img" aria-label={description}>', '<g key={captain.gene_id} aria-label={description}>')), 'role="img"');
      only(markerFindings(swap(track, '<g clipPath={`url(#${clipId})`}>\n                <path\n', '<g clipPath={`url(#${clipId})`}>\n                <path\n                  tabIndex={0}\n')), 'one tab stop per figure');
      assert.ok(markerFindings(swap(track, "stroke={isOriented ? undefined : 'none'}", "stroke={isOriented ? '#0f172a' : 'none'}")).some((f) => f.includes('no hex stroke attribute')), 'a hex stroke on the oriented marker is found');
    });

    // (5) The first gene opens in the gene panel through the page's one selection; the empty state names the threshold.
    function wiringFindings(files) {
      const found = [];
      const page = stripComments(files[PAGE]);
      if ((page.match(/const selectGeneAndShow = \(gene: GeneFeature\) => \{\s*setSelectedGene\(gene\);\s*setActiveTab\('genes'\);\s*\};/g) ?? []).length !== 1) found.push('the page has one selectGeneAndShow: it selects the gene and opens the gene table');
      if (!/<GenomicTrackCanvas[^>]*onSelectGene=\{selectGeneAndShow\}/s.test(page)) found.push('the track selects a gene through selectGeneAndShow');
      if (!/<MobilomeDeepDive bgc=\{currentBgc\} onSelectGene=\{selectGeneAndShow\} \/>/.test(page)) found.push('the Mobilome tab opens the first gene through the same selectGeneAndShow, never a selection of its own');
      const tab = stripComments(files[TAB]);
      if (!/<button\s+type="button"\s+onClick=\{\(\) => onSelectGene\(firstGene\)\}/.test(tab)) found.push('the first gene is a type="button" that calls onSelectGene(firstGene)');
      if (!/min-h-6/.test(tab.slice(tab.indexOf('onSelectGene(firstGene)'), tab.indexOf('onSelectGene(firstGene)') + 700))) found.push('the first-gene button is at least 24 px high (WCAG 2.5.8)');
      if (!/focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none/.test(tab.slice(tab.indexOf('onSelectGene(firstGene)'), tab.indexOf('onSelectGene(firstGene)') + 900))) found.push('the first-gene button has the focus ring pair');
      for (const [rel, code] of [[CELL, files[CELL]], [TAB, files[TAB]], [TRACK, files[TRACK]]]) {
        if (!stripComments(code).includes('captainThresholdBp(report.metadata)')) found.push(`${rel} reads the threshold through captainThresholdBp(report.metadata) (the flat key)`);
        if (!/captainNoneWithin\(/.test(stripComments(code))) found.push(`${rel} words its empty state through captainNoneWithin()`);
      }
      return found;
    }
    const wiringSources = () => Object.fromEntries([CELL, TAB, TRACK, PAGE].map((rel) => [rel, read(rel)]));
    it('opens the first gene through the page\'s selection and gives every view its empty state with the threshold', () => {
      assert.deepStrictEqual(wiringFindings(wiringSources()), []);
    });
    it('fails a tab with a selection of its own, a table cell with no threshold, a first gene that is not a button (the scan itself)', () => {
      const files = wiringSources();
      only(wiringFindings({ ...files, [PAGE]: swap(files[PAGE], '<MobilomeDeepDive bgc={currentBgc} onSelectGene={selectGeneAndShow} />', '<MobilomeDeepDive bgc={currentBgc} onSelectGene={setSelectedGene} />') }), 'same selectGeneAndShow');
      only(wiringFindings({ ...files, [PAGE]: swap(files[PAGE], 'onSelectGene={selectGeneAndShow}\n', 'onSelectGene={setSelectedGene}\n') }), 'the track selects');
      only(wiringFindings({ ...files, [TAB]: swap(files[TAB], '<button\n                    type="button"\n                    onClick={() => onSelectGene(firstGene)}', '<div\n                    onClick={() => onSelectGene(firstGene)}') }), 'type="button"');
      only(wiringFindings({ ...files, [CELL]: swap(files[CELL], 'captainThresholdBp(report.metadata)', 'null') }), `${CELL} reads the threshold`);
      only(wiringFindings({ ...files, [TRACK]: swap(files[TRACK], 'captainThresholdBp(report.metadata)', 'null') }), `${TRACK} reads the threshold`);
      only(wiringFindings({ ...files, [TAB]: swap(files[TAB], 'const none = captainNoneWithin(', 'const none = noneWithin(') }), `${TAB} words its empty state`);
    });

    // (6) The words: no Starship-linked wording in any view or helper, the cautious reading beside the highlight, the table cell wraps.
    it('words the highlight as a FunSuite heuristic: the caveat is printed beside it, and no view says "Starship-linked"', () => {
      const tab = stripComments(read(TAB));
      assert.match(tab, /\{ORIENTATION_CAVEAT\}/, 'the Mobilome tab prints the caveat');
      assert.match(tab, /orientation\.state !== 'not_recorded' && \(/, 'a report that does not record the orientation prints no reading of it');
      const hits = [];
      for (const [rel, source] of Object.entries(viewSources())) {
        if (/Starship-linked/i.test(stripComments(source))) hits.push(rel);
      }
      assert.deepStrictEqual(hits, []);
      assert.ok(!/Starship-linked/i.test(stripComments(read(HELPER))));
    });
    it('keeps the table cell a stacked column with the chip first, wrapped to the cell and never squeezed', () => {
      const cell = stripComments(read(CELL));
      assert.match(cell, /<div\s+className="flex flex-col items-start gap-1 max-w-\[14rem\]"/);
      const order = [cell.indexOf('<CaptainOrientationChip'), cell.indexOf('formatBpCount(nearest.distance_bp)'), cell.indexOf('captainBadge(nearest)')];
      assert.ok(order.every((at) => at > 0) && order[0] < order[1] && order[1] < order[2], 'the highlighted chip is the first line of the cell: ' + order.join(','));
      assert.doesNotMatch(cell, /shrink-0/);
      const none = cell.slice(cell.indexOf("if (runState === 'captains')"), cell.indexOf('const reason = STARFISH_RUN_STATE_TEXT'));
      assert.match(none, /<span aria-hidden="true">\{none\.short\}<\/span>\s*<span className="sr-only">\{none\.text\}<\/span>/, 'the cell shows the short words and says the whole sentence to a screen reader');
    });

    // (6b) The Explorer's captain column is the third, so the chip is in the first screen of a table that scrolls sideways at any width
    // (the page is capped at 1280 px, the table is 1.7 kpx wide): as the tenth column, 196 of its 294 px were inside the scroller at 1280 px.
    it('puts the Explorer\'s nearest-captain column third, after the cluster and its class, in the head and in every row', () => {
      const grid = stripComments(read('components/explorer/BgcDataGrid.tsx'));
      const heads = [...grid.slice(grid.indexOf('<thead>'), grid.indexOf('</thead>')).matchAll(/<th scope="col"[^>]*>([^<]*)<\/th>/g)].map((m) => m[1].trim());
      assert.deepStrictEqual(heads.slice(0, 4), ['Cluster ID', 'Biosynthetic Class', 'Nearest candidate captain', 'Structure route']);
      const raw = read('components/explorer/BgcDataGrid.tsx');
      const row = raw.slice(raw.indexOf('{/* Cluster ID */}'));
      const at = (marker) => row.indexOf(marker);
      assert.ok(at('{/* Class */}') > 0 && at('{/* Class */}') < at('<NearestCaptainCell bgc={bgc} />') && at('<NearestCaptainCell bgc={bgc} />') < at('{/* Structure route'));
      assert.strictEqual((grid.match(/<NearestCaptainCell bgc=\{bgc\} \/>/g) ?? []).length, 1);
      assert.match(grid, /<td colSpan=\{13\}/, 'the empty row spans the 13 columns');
    });

    // (7) The Explorer, the dashboard table, the About page and the help page say what the interface now shows.
    it('says on the About page that the distance threshold is a command-line setting, and on the help page what the cell shows', () => {
      const about = read('pages/AboutPipelinePage.tsx');
      const start = about.indexOf('<section aria-labelledby="web-thresholds-heading"');
      const section = about.slice(start, about.indexOf('</section>', start));
      assert.match(section, /--captain-max-distance-bp/);
      assert.match(section, /metadata\.captain_max_distance_bp/);
      assert.match(section, /default 1,000 bp/);
      const help = read('pages/HelpPage.tsx');
      assert.match(help, /oriented like the BGC&apos;s first gene/);
      assert.match(help, /distance threshold/);
      assert.doesNotMatch(help, /\(distance only\)/, 'the help page no longer says the heuristic is the distance only');
    });
  });
});

describe('The Chemotaxonomy tab fits a phone: a ChemOnt chip shrinks and wraps instead of widening the page (T165)', () => {
  // Measured on the base build at 390 and at 320 px, mobile emulation on and off, both themes: `#/bgcs/BGC_003_NC_007199.1`,
  // Chemical Classification tab, the page was 435 px wide (51 px past the viewport at 390 px, 121 px at 320 px). The chip of the ClassyFire
  // Superclass held "Organoheterocyclic compounds" beside "CHEMONTID:0000002", a `flex-1` item whose minimum width was its
  // longest unbreakable run, so the column could not shrink below it.
  const tree = fs.readFileSync(path.join(webSrcDir, 'components', 'classification', 'ChemotaxonomyTree.tsx'), 'utf-8');

  it('lets the ClassyFire chip shrink below its longest word and wrap its name and its identifier', () => {
    const chip = tree.match(/<div className="([^"]*)">\s*<span className="([^"]*)">\{lvl\.val\}<\/span>\s*\{lvl\.id && \(\s*<span className="([^"]*)">\{lvl\.id\}<\/span>/);
    assert.ok(chip, 'the chip with the level name and its ChemOnt identifier');
    const [, box, name, id] = chip;
    for (const token of ['min-w-0', 'flex-1', 'flex-wrap']) assert.ok(box.split(/\s+/).includes(token), `chip: ${token}`);
    assert.ok(!/(?:^|\s)flex items-center justify-between gap-2(?:\s|$)/.test(box), 'the old chip, a flex row that cannot wrap');
    for (const [what, classes] of [['level name', name], ['identifier', id]]) {
      assert.ok(classes.split(/\s+/).includes('min-w-0'), `${what}: min-w-0`);
      assert.ok(classes.includes('[overflow-wrap:anywhere]'), `${what}: [overflow-wrap:anywhere] (an unbreakable CHEMONTID:0000002 is 17 characters)`);
      assert.ok(classes.split(/\s+/).includes('break-words'), `${what}: break-words`);
    }
  });

  it('lets the NPClassifier chip shrink and wrap as well, and stacks every level name above its chip below 640 px', () => {
    const np = tree.match(/<div className="([^"]*)">\s*\{lvl\.val\}\s*<\/div>/);
    assert.ok(np, 'the NPClassifier chip');
    for (const token of ['min-w-0', 'flex-1', 'break-words', '[overflow-wrap:anywhere]']) assert.ok(np[1].split(/\s+/).includes(token), `NPClassifier chip: ${token}`);
    const rows = [...tree.matchAll(/<div key=\{idx\} className="([^"]*)">\s*<div className="([^"]*)">\s*\{lvl\.label\}:/g)];
    assert.strictEqual(rows.length, 2, 'the ClassyFire and the NPClassifier rows');
    for (const [, row, label] of rows) {
      for (const token of ['flex', 'flex-col', 'sm:flex-row', 'sm:items-start', 'sm:gap-2.5']) assert.ok(row.split(/\s+/).includes(token), `row: ${token}`);
      for (const token of ['sm:w-20', 'sm:shrink-0']) assert.ok(label.split(/\s+/).includes(token), `label: ${token}`);
      assert.ok(!/(?:^|\s)w-20(?:\s|$)/.test(label), 'a fixed 80 px label column would be back below 640 px');
    }
  });

  it('keeps the page unclipped: the fix is the chip, never a hidden overflow', () => {
    assert.doesNotMatch(tree, /overflow-x-hidden|overflow-hidden/);
  });
});

describe('The Progress page of a finished job fits every width: its actions and chips wrap instead of widening the page (T171)', () => {
  // Measured on the base build (headless Chrome, `documentElement.scrollWidth` against `clientWidth`, 20 stubbed job states, 11 widths
  // from 1280 to 320 px): a completed job was 24 px too wide at 768 px (112 px with one warning, 800 px too) and a completed job with
  // warnings 38 to 46 px too wide at 320 px; a long, unbroken sample name (an uploaded file name) widened every state at every width.
  // The actions row (`flex-wrap ... shrink-0`) never wrapped beside the title, the status chips could not wrap, and the name could
  // not break.
  const progress = fs.readFileSync(path.join(webSrcDir, 'pages', 'ProgressPage.tsx'), 'utf-8');
  const tokens = (classes) => classes.split(/\s+/).filter(Boolean);
  const after = (code, marker, pattern) => {
    const at = code.indexOf(marker);
    assert.ok(at >= 0, `${marker} must stay in ProgressPage`);
    const m = code.slice(at).match(pattern);
    assert.ok(m, `${marker}: ${pattern}`);
    return m[1];
  };
  const header = '{/* HEADER & RUNTIME STATUS BANNER */}';

  it('lets the actions drop under the title when they do not fit beside it, and lets the title block shrink', () => {
    const box = after(progress, header, /<div className="([^"]*)">/);
    for (const token of ['flex', 'flex-col', 'md:flex-row', 'md:flex-wrap', 'md:items-center', 'justify-between']) assert.ok(tokens(box).includes(token), `header block: ${token}`);
    const title = after(progress, header, /<div className="([^"]*)">\s*<div className="[^"]*">\s*<div className="inline-flex/);
    assert.ok(tokens(title).includes('min-w-0'), 'the title block must be able to shrink: min-w-0');
    const actions = after(progress, '{/* Global Progress & Actions */}', /<div className="([^"]*)">/);
    assert.ok(tokens(actions).includes('flex-wrap'), 'the actions row wraps');
    assert.ok(!tokens(actions).includes('shrink-0'), 'shrink-0 kept the row at its full width (498 px) beside the title: it overflowed 768 px');
  });

  it('wraps the status chips and breaks a long sample name anywhere', () => {
    const chips = after(progress, header, /<div className="([^"]*)">\s*<div className="inline-flex items-center gap-1\.5 px-3 py-1 rounded-full/);
    assert.ok(tokens(chips).includes('flex-wrap'), 'the Monitor, status and warning chips wrap (the "1 warning" chip was 38 px past a 320 px page)');
    assert.ok(!tokens(chips).includes('gap-2.5'), 'a wrapped row names its row gap too: gap-x-2.5 gap-y-1.5');
    const h1 = after(progress, header, /<h1 className="([^"]*)">/);
    assert.ok(tokens(h1).includes('[overflow-wrap:anywhere]'), 'an unbroken sample name sets the page width otherwise (1022 px for 87 characters)');
  });

  it('breaks the sample name of the unknown-job button and of the completion alert too', () => {
    const group = after(progress, 'The server has no record of this job', /<div className="(flex items-center gap-2\.5 shrink-0[^"]*)">\s*\{sampleDisplayName && \(/);
    for (const token of ['max-w-full', 'sm:max-w-[50%]']) assert.ok(tokens(group).includes(token), `button group: ${token}`);
    const button = after(progress, 'The server has no record of this job', /<button[^>]*className="([^"]*)"[^>]*>\s*<span className="([^"]*)">Open results of/);
    assert.ok(tokens(button).includes('min-w-0'), 'button: min-w-0');
    const label = after(progress, 'The server has no record of this job', /<span className="([^"]*)">Open results of/);
    assert.ok(tokens(label).includes('[overflow-wrap:anywhere]'), 'button label: [overflow-wrap:anywhere]');
    const alertName = after(progress, 'COMPLETION ALERT MODAL', /<p className="([^"]*)">\s*Sample: <strong/);
    assert.ok(tokens(alertName).includes('[overflow-wrap:anywhere]'), 'alert name line');
    const alertBlock = after(progress, 'COMPLETION ALERT MODAL', /<div className="([^"]*)">\s*<div className=\{`inline-flex items-center gap-1\.5 px-2\.5 py-0\.5/);
    assert.ok(tokens(alertBlock).includes('min-w-0'), 'alert text block: min-w-0');
  });

  it('never gives a wrapping row `shrink-0` (it then keeps its one-line width beside its sibling and cannot wrap) anywhere in the app', () => {
    const offenders = [];
    for (const file of getAllFiles(webSrcDir, ['.tsx'])) {
      for (const m of fs.readFileSync(file, 'utf-8').matchAll(/"([^"\n]*)"|'([^'\n]*)'|`([^`]*)`/g)) {
        const classes = tokens(m[1] ?? m[2] ?? m[3]);
        if (classes.includes('flex-wrap') && classes.includes('shrink-0')) offenders.push(`${path.relative(webSrcDir, file)}: ${classes.join(' ')}`);
      }
    }
    assert.deepStrictEqual(offenders, []);
  });

  it('fixes the width at its source: the page and the header block never clip their overflow', () => {
    assert.doesNotMatch(progress, /overflow-x-(?:hidden|clip)/);
    assert.doesNotMatch(after(progress, header, /<div className="([^"]*)">/), /overflow-/);
  });
});

describe('The assembly ribbon and the catalytic domain table share one selected domain, and a module with no domain record is not a control (T175)', () => {
  // `VisualizerPage` rendered <AssemblyRibbon monomers domains /> and <CatalyticDomainTable domains /> with no selection props: each
  // module was `role="button"` with a tab stop under the words "Click any module to inspect catalytic specificity", and a click or
  // Enter did nothing; the selected style was drawn by no page (only an unused second copy of the step views wired it; T182
  // deleted that copy, so the page is the one place that wires the selection).
  const ts = createRequire(import.meta.url)('typescript');
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
  const page = read('pages/VisualizerPage.tsx');
  const ribbon = read('components/structure/AssemblyRibbon.tsx');
  const table = read('components/structure/CatalyticDomainTable.tsx');

  /** The attributes (name -> initializer text) of every JSX element called `name` in `source`. */
  function jsxAttributes(source, name) {
    const sf = ts.createSourceFile('x.tsx', source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
    const found = [];
    const visit = (node) => {
      const opening = ts.isJsxSelfClosingElement(node) ? node : ts.isJsxElement(node) ? node.openingElement : null;
      if (opening && opening.tagName.getText(sf) === name) {
        found.push(Object.fromEntries(opening.attributes.properties.filter(ts.isJsxAttribute).map((a) => [a.name.getText(sf), a.initializer ? a.initializer.getText(sf) : 'true'])));
      }
      ts.forEachChild(node, visit);
    };
    visit(sf);
    return found;
  }

  /** What is wrong with how the page hands the one selected domain to the ribbon and to the table. */
  function wiringFindings(source, label) {
    const found = [];
    const state = /const \[(\w*DomainId), (set\w*DomainId)\] = useState<string \| null>\(null\);/.exec(source);
    if (!state) return [`${label}: no \`const [selectedDomainId, setSelectedDomainId] = useState<string | null>(null)\`: the two views have no selection of their own`];
    const [, id, setId] = state;
    const ribbons = jsxAttributes(source, 'AssemblyRibbon');
    const tables = jsxAttributes(source, 'CatalyticDomainTable');
    if (ribbons.length !== 1) found.push(`${label}: expected one <AssemblyRibbon>, found ${ribbons.length}`);
    if (tables.length !== 1) found.push(`${label}: expected one <CatalyticDomainTable>, found ${tables.length}`);
    for (const [name, [attrs]] of [['AssemblyRibbon', [ribbons[0] ?? {}]], ['CatalyticDomainTable', [tables[0] ?? {}]]].map(([n, a]) => [n, a])) {
      if (attrs.selectedDomainId !== `{${id}}`) found.push(`${label}: <${name}> must get selectedDomainId={${id}}, it has ${attrs.selectedDomainId ?? 'none'}`);
      if (!attrs.onSelectDomain) found.push(`${label}: <${name}> has no onSelectDomain: its ${name === 'AssemblyRibbon' ? 'modules' : 'rows'} would look clickable and do nothing`);
    }
    if (ribbons[0]?.onSelectDomain && tables[0]?.onSelectDomain && ribbons[0].onSelectDomain !== tables[0].onSelectDomain) {
      found.push(`${label}: the ribbon and the table must select through the same handler (${ribbons[0].onSelectDomain} vs ${tables[0].onSelectDomain})`);
    }
    if (!new RegExp(`useEffect\\(\\(\\) => \\{\\s*${setId}\\(null\\);\\s*\\}, \\[currentBgc\\?\\.consolidated_id\\]\\);`).test(source)) {
      found.push(`${label}: ${setId}(null) must run when the BGC changes: useEffect(..., [currentBgc?.consolidated_id])`);
    }
    // a reload of #/bgcs/<id> renders once with no dataset: every hook runs before that early return (error #310, T83)
    if (!(source.indexOf(state[0]) < source.indexOf('if (bgcs.length === 0 && report.sample_id)'))) found.push(`${label}: the selection hooks must come before the early returns`);
    return found;
  }

  /** What is wrong with the two components: required props, a plain box for a module with no record, the hint, the row. */
  function componentFindings(ribbonSource, tableSource) {
    const found = [];
    for (const [label, source] of [['AssemblyRibbon', ribbonSource], ['CatalyticDomainTable', tableSource]]) {
      if (!/\n  selectedDomainId: string \| null;/.test(source)) found.push(`${label}: selectedDomainId must be a required prop (string | null)`);
      if (!/\n  onSelectDomain: \(domain: ADomainFeature\) => void;/.test(source)) found.push(`${label}: onSelectDomain must be a required prop`);
      if (/onSelectDomain &&/.test(source)) found.push(`${label}: no \`onSelectDomain &&\` guard: a missing handler is a type error, not a dead control`);
      if (!/aria-current=\{isSelected \? 'true' : undefined\}/.test(source)) found.push(`${label}: the selected ${label === 'AssemblyRibbon' ? 'module' : 'row'} must say so to a screen reader: aria-current`);
      if (!/const shownSelection = useRef\(selectedDomainId\);/.test(source) || !/if \(shownSelection\.current === selectedDomainId\) return;/.test(source)) {
        found.push(`${label}: the reveal must skip the mount (shownSelection), or coming back to the tab moves the page`);
      }
    }
    // the ribbon: a module with no domain record is a plain box, a module with one is the control
    const sf = ts.createSourceFile('AssemblyRibbon.tsx', ribbonSource, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
    let plain = null;
    const visit = (node) => {
      if (ts.isIfStatement(node) && node.expression.getText(sf) === '!domain') plain = node.thenStatement.getText(sf);
      ts.forEachChild(node, visit);
    };
    visit(sf);
    if (plain === null) found.push('AssemblyRibbon: no `if (!domain)` branch: a module with no domain record would still be a button that does nothing');
    else if (/\brole=|tabIndex|onClick|onKeyDown|cursor-pointer|aria-label|aria-current|hover:|focus/.test(plain)) {
      found.push('AssemblyRibbon: the module with no domain record must be a plain box (no role, tab stop, handler, pointer, hover or focus style)');
    }
    const control = plain === null ? ribbonSource : ribbonSource.replace(plain, '');
    for (const needle of ['role="button"', 'tabIndex={0}', 'onClick={select}', "if (e.key === 'Enter' || e.key === ' ')"]) {
      if (!control.includes(needle)) found.push(`AssemblyRibbon: the module with a domain record must keep ${needle}`);
    }
    if (!/\{domains\.length > 0 && \(\s*<span[^>]*>\s*Click any module to inspect catalytic specificity\s*<\/span>\s*\)\}/.test(ribbonSource)) {
      found.push('AssemblyRibbon: the "Click any module..." hint is shown only while a module can be clicked (domains.length > 0), never over a ribbon with none');
    }
    if (/scrollIntoView\(/.test(ribbonSource) || !/scroller\.scrollTo\(\{ left/.test(ribbonSource)) found.push('AssemblyRibbon: a row picked below scrolls the strip sideways (scrollTo({ left })), never the page (scrollIntoView)');
    // the table: the row selects, a key pressed on its own Alts button stays that button's, and the picked row is brought into view
    if (!/onClick=\{\(\) => onSelectDomain\(dom\)\}/.test(tableSource)) found.push('CatalyticDomainTable: a click on a row must call onSelectDomain(dom)');
    if (!tableSource.includes('if (e.target !== e.currentTarget) return;')) found.push("CatalyticDomainTable: the row's key handler must ignore a key pressed on its Alts button (preventDefault there cancelled the button's Enter)");
    if (!/scrollIntoView\(\{ block: 'nearest', inline: 'nearest' \}\)/.test(tableSource)) found.push('CatalyticDomainTable: a module picked above brings its row into view (scrollIntoView, block nearest)');
    return found;
  }

  it('shares one selected-domain id between the ribbon and the table on the BGC page, and resets it when the BGC changes', () => {
    assert.deepStrictEqual(wiringFindings(page, 'VisualizerPage'), []);
  });

  it('makes the selection props required, draws a module with no domain record as a plain box, and names what a click does', () => {
    assert.deepStrictEqual(componentFindings(ribbon, table), []);
  });

  it('flags each way the affordance can go dead again (the scan itself, run over mutated sources)', () => {
    const only = (findings, text) => assert.ok(findings.length === 1 && findings[0].includes(text), `expected one finding about "${text}", got ${JSON.stringify(findings)}`);
    const mutate = (source, from, to) => {
      assert.ok(source.includes(from), `mutation anchor missing: ${from} (the file no longer has this shape: the test above says why)`);
      return source.replace(from, to);
    };
    const pageFindings = (source) => wiringFindings(source, 'VisualizerPage');
    // the page
    const RIBBON_PROPS = '                domains={currentBgc.structure_prediction.a_domains || []}\n                selectedDomainId={selectedDomainId}\n                onSelectDomain={selectDomain}\n';
    const TABLE_PROPS = '                domains={currentBgc.structure_prediction.a_domains}\n                selectedDomainId={selectedDomainId}\n                onSelectDomain={selectDomain}\n';
    only(pageFindings(mutate(page, RIBBON_PROPS, RIBBON_PROPS.replace('                selectedDomainId={selectedDomainId}\n', ''))), '<AssemblyRibbon> must get selectedDomainId');
    only(pageFindings(mutate(page, TABLE_PROPS, TABLE_PROPS.replace('                selectedDomainId={selectedDomainId}\n', ''))), '<CatalyticDomainTable> must get selectedDomainId');
    only(pageFindings(mutate(page, RIBBON_PROPS, RIBBON_PROPS.replace('                onSelectDomain={selectDomain}\n', ''))), '<AssemblyRibbon> has no onSelectDomain');
    only(pageFindings(mutate(page, TABLE_PROPS, TABLE_PROPS.replace('onSelectDomain={selectDomain}', 'onSelectDomain={() => undefined}'))), 'same handler');
    only(pageFindings(mutate(page, '[currentBgc?.consolidated_id]);', '[]);')), 'must run when the BGC changes');
    only(pageFindings(mutate(page, 'const [selectedDomainId, setSelectedDomainId] = useState<string | null>(null);', 'const selectedDomainId = null; const setSelectedDomainId = (_: string) => undefined;')), 'no `const [selectedDomainId');
    // the components
    only(componentFindings(mutate(ribbon, '  selectedDomainId: string | null;', '  selectedDomainId?: string | null;'), table), 'selectedDomainId must be a required prop');
    only(componentFindings(ribbon, mutate(table, '  onSelectDomain: (domain: ADomainFeature) => void;', '  onSelectDomain?: (domain: ADomainFeature) => void;')), 'onSelectDomain must be a required prop');
    only(componentFindings(mutate(ribbon, 'const select = () => onSelectDomain(domain);', 'const select = () => domain && onSelectDomain && onSelectDomain(domain);'), table), 'no `onSelectDomain &&` guard');
    only(componentFindings(mutate(ribbon, '<div className="relative flex flex-col items-center p-3 rounded-xl border bg-white', '<div role="button" tabIndex={0} className="cursor-pointer relative flex flex-col items-center p-3 rounded-xl border bg-white'), table), 'must be a plain box');
    only(componentFindings(mutate(ribbon, '        {domains.length > 0 && (', '        {(\n'), table), 'hint is shown only while a module can be clicked');
    only(componentFindings(mutate(ribbon, 'aria-current={isSelected ? \'true\' : undefined}', ''), table), 'must say so to a screen reader');
    only(componentFindings(mutate(ribbon, 'scroller.scrollTo({ left: right - scroller.clientWidth })', 'node.scrollIntoView()'), table), 'scrollTo({ left })');
    only(componentFindings(ribbon, mutate(table, 'if (e.target !== e.currentTarget) return;', '')), "ignore a key pressed on its Alts button");
    only(componentFindings(ribbon, mutate(table, 'if (shownSelection.current === selectedDomainId) return;', '')), 'skip the mount');
    only(componentFindings(ribbon, mutate(table, "scrollIntoView({ block: 'nearest', inline: 'nearest' })", 'focus()')), 'brings its row into view');
  });
});

describe('A tab or module of a strip that scrolls sideways is brought wholly into it by the keyboard focus (T180)', () => {
  // Chrome treats an element as visible once 32 px of it are inside a scroller and does not scroll it when it takes the focus,
  // so Tab left a tab of the BGC inspector's strip (`role="tablist"`, `overflow-x-auto`, seven tabs wider than the page up to
  // 1280 px) 136-240 px beyond the strip's edge: its label cut, and the far side of its ring too. T161 fixed the navbar's
  // strip and the About references with `onFocus={revealFocused}` (`utils/focusScroll.ts`) and `scroll-m-1.5`; this card gave
  // the inspector's tabs the same, and so the assembly ribbon's modules (a chain of buttons in an `overflow-x-auto` row: the
  // third module of BGC_007 and BGC_008 sat 145 px beyond the ribbon's edge at 390 px), and the scan below is what keeps a
  // strip from missing them again. The scrollers that hold a table or a figure are not strips: a row of a table is wider than
  // its scroller (the row's outline is drawn inside, T161) and the render sweep found no other control of one cut by its edge.
  const ts = createRequire(import.meta.url)('typescript');
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');

  // `overflow-x-auto` and `overflow-auto` scroll sideways; `overflow-y-auto` does not
  const SIDEWAYS = /(?:^|[\s"'`:])overflow-(?:x-)?(?:auto|scroll)(?=[\s"'`]|$)/;
  const SCROLL_MARGIN = /(?:^|[\s"'`:])scroll-m-1\.5(?=[\s"'`]|$)/;
  // a full-window panel (the structure viewer's fullscreen state) keeps its controls inside its own padding: not a strip
  const FIXED = /(?:^|[\s"'`:])fixed(?=[\s"'`]|$)/;
  const TABLE_OR_FIGURE = new Set(['table', 'svg', 'canvas']);
  const SVG_TAGS = new Set(['svg', 'g', 'circle', 'rect', 'path', 'line', 'polyline', 'polygon', 'ellipse', 'text', 'tspan']);
  const HTML_FOCUSABLE = new Set(['a', 'button', 'input', 'select', 'textarea', 'summary']);

  /**
   * The strips of `code` and what is wrong with their controls: `{ strips: [{ file, line, controls }], findings: [string] }`.
   * A strip is a JSX element that scrolls sideways (`overflow-x-auto`, `overflow-auto` ...), is not a `fixed` panel, and is a
   * `role="tablist"`, a `<nav>`, or holds focusable controls and no `<table>`, `<svg>` or `<canvas>`: a row of tabs, pills or
   * modules, each as wide as its label, where a table's wide row or a figure is not. Its controls are
   * the focusable HTML elements (`a`, `button`, `input`, `select`, `textarea`, `summary`, `tabIndex={0}`, `role="tab"`) below it
   * in the JSX, and those made by a function of the same file that the strip calls (`{renderNavButton(item)}`). Each control
   * needs `onFocus={revealFocused}` and `scroll-m-1.5`: without them a tab at the edge stays cut when it takes the focus.
   */
  function scanStrips(code, file = 'x.tsx') {
    const sf = ts.createSourceFile(file, code, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
    const open = (el) => (ts.isJsxElement(el) ? el.openingElement : el);
    const isElement = (n) => ts.isJsxElement(n) || ts.isJsxSelfClosingElement(n);
    const tagOf = (el) => open(el).tagName.getText(sf);
    const attrOf = (el, name) => {
      const a = open(el).attributes.properties.find((p) => ts.isJsxAttribute(p) && p.name.getText(sf) === name);
      return a ? (a.initializer ? a.initializer.getText(sf) : 'true') : undefined;
    };
    const focusable = (el) => {
      const tag = tagOf(el);
      if (/^[A-Z]/.test(tag) || SVG_TAGS.has(tag)) return false;
      return HTML_FOCUSABLE.has(tag) || attrOf(el, 'tabIndex') === '{0}' || attrOf(el, 'role') === '"tab"';
    };
    // the functions of this file a strip can call to make its controls
    const functions = new Map();
    const collect = (n) => {
      if (ts.isVariableDeclaration(n) && ts.isIdentifier(n.name) && n.initializer && (ts.isArrowFunction(n.initializer) || ts.isFunctionExpression(n.initializer))) functions.set(n.name.text, n.initializer);
      if (ts.isFunctionDeclaration(n) && n.name) functions.set(n.name.text, n);
      ts.forEachChild(n, collect);
    };
    collect(sf);
    const within = (node, test, found = []) => {
      ts.forEachChild(node, (child) => {
        if (test(child)) found.push(child);
        within(child, test, found);
      });
      return found;
    };
    const strips = [];
    const findings = [];
    const visit = (node) => {
      const cls = isElement(node) ? (attrOf(node, 'className') ?? '') : '';
      if (isElement(node) && SIDEWAYS.test(cls) && !FIXED.test(cls)) {
        const controls = new Set(within(node, (n) => isElement(n) && focusable(n)));
        for (const call of within(node, (n) => ts.isCallExpression(n) && ts.isIdentifier(n.expression))) {
          const made = functions.get(call.expression.text);
          if (made) for (const c of within(made, (n) => isElement(n) && focusable(n))) controls.add(c);
        }
        const named = attrOf(node, 'role') === '"tablist"' || tagOf(node) === 'nav';
        const figure = within(node, (n) => isElement(n) && TABLE_OR_FIGURE.has(tagOf(n))).length > 0;
        if (named || (controls.size > 0 && !figure)) strips.push({ file, line: sf.getLineAndCharacterOfPosition(node.getStart(sf)).line + 1, controls: controls.size });
        else controls.clear();
        const line = (n) => sf.getLineAndCharacterOfPosition(n.getStart(sf)).line + 1;
        for (const c of controls) {
          if (attrOf(c, 'onFocus') !== '{revealFocused}') findings.push(`${file}:${line(c)} <${tagOf(c)}> of the sideways-scrolling strip at line ${line(node)} has no onFocus={revealFocused}: Tab leaves it cut by the strip's edge`);
          if (!SCROLL_MARGIN.test(attrOf(c, 'className') ?? '')) findings.push(`${file}:${line(c)} <${tagOf(c)}> of the sideways-scrolling strip at line ${line(node)} has no scroll-m-1.5: the 4 px of ring and offset have no room inside the edge`);
        }
      }
      ts.forEachChild(node, visit);
    };
    visit(sf);
    return { strips, findings };
  }

  const sourceFiles = () => getAllFiles(webSrcDir, ['.tsx']).filter((f) => !path.relative(webSrcDir, f).startsWith('tests'));
  const TAB = 'role="tab"\n        onFocus={revealFocused}\n        className="px-4 scroll-m-1.5"';

  it('reads a strip and its controls (the scan itself)', () => {
    const strip = (cls, tabs, extra = '') => `${extra}const A = () => <div role="tablist" className="${cls}">{tabs.map((t) => (${tabs}))}</div>;`;
    // the inspector's shape: a tablist that scrolls, a map of tabs
    assert.deepStrictEqual(scanStrips(strip('flex overflow-x-auto', `<button type="button" ${TAB}>x</button>`)).findings, []);
    // each of the two missing parts is named on its own
    const noHandler = scanStrips(strip('flex overflow-x-auto', '<button type="button" role="tab" className="px-4 scroll-m-1.5">x</button>')).findings;
    assert.strictEqual(noHandler.length, 1);
    assert.match(noHandler[0], /no onFocus=\{revealFocused\}/);
    const noMargin = scanStrips(strip('flex overflow-x-auto', '<button type="button" role="tab" onFocus={revealFocused} className="px-4">x</button>')).findings;
    assert.strictEqual(noMargin.length, 1);
    assert.match(noMargin[0], /no scroll-m-1\.5/);
    // another handler is no reveal, and a margin that is not the 6 px of T161 is not the room
    assert.strictEqual(scanStrips(strip('flex overflow-x-auto', '<button type="button" role="tab" onFocus={() => undefined} className="scroll-m-1.5">x</button>')).findings.length, 1);
    assert.strictEqual(scanStrips(strip('flex overflow-x-auto', '<button type="button" role="tab" onFocus={revealFocused} className="scroll-m-1">x</button>')).findings.length, 1);
    // `overflow-auto` scrolls sideways too; a conditional class string is read; `tabIndex={0}` and `role="tab"` make a control of a div
    assert.strictEqual(scanStrips(strip('flex overflow-auto', '<div role="tab" className="p-2">x</div>')).findings.length, 2);
    assert.strictEqual(scanStrips('const A = () => <nav className={`flex ${wide ? \'overflow-x-auto\' : \'\'}`}><a href="/x">x</a></nav>;').findings.length, 2);
    // the ribbon's shape: no role, no <nav>, a plain scroller holding a chain of focusable boxes
    const RIBBON = (box) => `const A = () => <div className="overflow-x-auto pb-3 pt-1"><div className="flex min-w-max">{modules.map((m) => ${box})}</div></div>;`;
    assert.deepStrictEqual(scanStrips(RIBBON('<div role="button" tabIndex={0} onFocus={revealFocused} className="scroll-m-1.5 p-3">x</div>')).findings, []);
    assert.strictEqual(scanStrips(RIBBON('<div role="button" tabIndex={0} className="p-3">x</div>')).findings.length, 2);
    assert.deepStrictEqual(scanStrips(RIBBON('<div role="button" tabIndex={0} className="p-3">x</div>')).strips.map((s) => s.controls), [1]);
    // a plain box in that chain (a module with no domain record) is no control; a scroller with none is no strip
    assert.deepStrictEqual(scanStrips(RIBBON('<div className="p-3">x</div>')), { strips: [], findings: [] });
    // a scroller that holds a table or a figure is not a strip even when it holds a control, nor is a fixed full-window panel
    assert.deepStrictEqual(scanStrips('const A = () => <div className="overflow-x-auto"><table><tbody><tr><td><button type="button">x</button></td></tr></tbody></table></div>;'), { strips: [], findings: [] });
    assert.deepStrictEqual(scanStrips('const A = () => <div className="overflow-x-auto"><svg><g /></svg><button type="button">x</button></div>;'), { strips: [], findings: [] });
    assert.deepStrictEqual(scanStrips('const A = () => <div className={`rounded ${full ? \'fixed inset-4 overflow-auto p-8\' : \'p-6\'}`}><button type="button">x</button></div>;'), { strips: [], findings: [] });
    // a strip that does not scroll sideways, one that only scrolls down, a table's scroller and a component are not read
    assert.deepStrictEqual(scanStrips(strip('flex flex-wrap', '<button type="button" role="tab">x</button>')), { strips: [], findings: [] });
    assert.deepStrictEqual(scanStrips(strip('flex overflow-y-auto', '<button type="button" role="tab">x</button>')).strips, []);
    assert.deepStrictEqual(scanStrips('const A = () => <div className="overflow-x-auto"><table><tbody><tr><td><a href="/x">x</a></td></tr></tbody></table></div>;').strips, []);
    assert.deepStrictEqual(scanStrips(strip('flex overflow-x-auto', '<Tab role="tab">x</Tab>')).findings, []);
    // the navbar's shape: the strip calls a function of the file that makes the buttons
    const NAV = (button) => `const render = (item) => ${button};\nconst A = () => <nav className="flex overflow-x-auto">{render(home)}{items.map((i) => render(i))}</nav>;`;
    assert.deepStrictEqual(scanStrips(NAV('<button type="button" onFocus={revealFocused} className="scroll-m-1.5">x</button>')).findings, []);
    assert.deepStrictEqual(scanStrips(NAV('<button type="button" onFocus={revealFocused} className="scroll-m-1.5">x</button>')).strips.map((s) => s.controls), [1]);
    assert.strictEqual(scanStrips(NAV('<button type="button" className="scroll-m-1.5">x</button>')).findings.length, 1);
    // the finding names the line
    assert.match(scanStrips(`const x = 1;\n${strip('flex overflow-x-auto', '<button type="button" role="tab">x</button>')}`).findings[0], /^x\.tsx:2 <button>/);
  });

  it('gives every control of every sideways-scrolling strip of the app the reveal and its margin (every file)', () => {
    const strips = [];
    const findings = [];
    for (const file of sourceFiles()) {
      const found = scanStrips(fs.readFileSync(file, 'utf-8'), path.relative(webSrcDir, file));
      strips.push(...found.strips);
      findings.push(...found.findings);
    }
    assert.deepStrictEqual(findings, [], 'a tab or pill at the edge of a strip that scrolls sideways stays cut when it takes the keyboard focus (T180): onFocus={revealFocused} and scroll-m-1.5');
    // the scan is not vacuous: the three strips of the app are read, each with a control (the navbar's through its render function)
    for (const file of ['pages/VisualizerPage.tsx', 'components/layout/Navbar.tsx', 'components/structure/AssemblyRibbon.tsx']) {
      assert.ok(strips.some((s) => s.file === file && s.controls >= 1), `${file}: its strip is read and holds a control`);
    }
  });

  it('keeps the inspector\'s tab with its inset ring, its outline inside and its reveal', () => {
    const page = read('pages/VisualizerPage.tsx');
    assert.match(page, /import \{ revealFocused \} from '\.\.\/utils\/focusScroll';/);
    const tab = /<button\s+type="button"\s+role="tab"[\s\S]*?className=\{`([^`]*)`/.exec(page);
    assert.ok(tab, 'the inspector\'s tab button');
    assert.match(tab[0], /onFocus=\{revealFocused\}/);
    assert.match(tab[1], /\bscroll-m-1\.5\b/);
    // the strip has no padding: the ring stays inside the tab (T161), and the room the margin leaves is the strip's own
    assert.match(tab[1], /focus-visible:ring-inset/);
    assert.match(tab[1], /focus-visible:-outline-offset-2/);
    assert.match(page, /role="tablist"\s+aria-label="BGC inspection tabs"\s+className="[^"]*\boverflow-x-auto\b/);
    // the helper moves the scroll position on a keyboard focus only: a click focuses the tab too, and must not move the strip
    const util = read('utils/focusScroll.ts');
    assert.match(util, /if \(el\.matches\(':focus-visible'\)\) el\.scrollIntoView\(\{ block: 'nearest', inline: 'nearest' \}\)/);
  });

  it('keeps the ribbon\'s module a button with its reveal, and the structure viewer\'s fullscreen panel out of the scan', () => {
    const ribbon = read('components/structure/AssemblyRibbon.tsx');
    assert.match(ribbon, /import \{ revealFocused \} from '\.\.\/\.\.\/utils\/focusScroll';/);
    const module = /role="button"\s+tabIndex=\{0\}[\s\S]*?className=\{`([^`]*)`/.exec(ribbon);
    assert.ok(module, 'the module button');
    assert.match(module[0], /onFocus=\{revealFocused\}/);
    assert.match(module[1], /\bscroll-m-1\.5\b/);
    // the ring stays outside the box (2 px, 4 px with the selected offset): the 6 px margin is its room inside the scroller's edge
    assert.match(module[1], /focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400/);
    assert.match(ribbon, /<div ref=\{scrollerRef\} className="overflow-x-auto pb-3 pt-1">/);
    const viewer = read('components/structure/ChemicalStructureViewer.tsx');
    assert.match(viewer, /'fixed inset-4 z-50 overflow-auto p-8/);
    assert.deepStrictEqual(scanStrips(viewer, 'components/structure/ChemicalStructureViewer.tsx'), { strips: [], findings: [] });
  });

  it('fails when a strip loses its reveal or its margin (the scan, run over mutated sources)', () => {
    const mutate = (source, from, to) => {
      assert.ok(source.includes(from), `mutation anchor missing: ${from}`);
      return source.replace(from, to);
    };
    const only = (findings, text) => assert.ok(findings.length === 1 && findings[0].includes(text), `expected one finding about "${text}", got ${JSON.stringify(findings)}`);
    const page = read('pages/VisualizerPage.tsx');
    const navbar = read('components/layout/Navbar.tsx');
    const ribbon = read('components/structure/AssemblyRibbon.tsx');
    assert.deepStrictEqual(scanStrips(page, 'pages/VisualizerPage.tsx').findings, []);
    assert.deepStrictEqual(scanStrips(navbar, 'components/layout/Navbar.tsx').findings, []);
    assert.deepStrictEqual(scanStrips(ribbon, 'components/structure/AssemblyRibbon.tsx').findings, []);
    only(scanStrips(mutate(page, '              onFocus={revealFocused}\n', ''), 'pages/VisualizerPage.tsx').findings, 'no onFocus={revealFocused}');
    only(scanStrips(mutate(page, 'onFocus={revealFocused}', 'onFocus={() => undefined}'), 'pages/VisualizerPage.tsx').findings, 'no onFocus={revealFocused}');
    only(scanStrips(mutate(page, ' scroll-m-1.5', ''), 'pages/VisualizerPage.tsx').findings, 'no scroll-m-1.5');
    only(scanStrips(mutate(navbar, '        onFocus={revealFocused}\n', ''), 'components/layout/Navbar.tsx').findings, 'no onFocus={revealFocused}');
    only(scanStrips(mutate(navbar, ' scroll-m-1.5', ''), 'components/layout/Navbar.tsx').findings, 'no scroll-m-1.5');
    only(scanStrips(mutate(ribbon, '                  onFocus={revealFocused}\n', ''), 'components/structure/AssemblyRibbon.tsx').findings, 'no onFocus={revealFocused}');
    only(scanStrips(mutate(ribbon, ' scroll-m-1.5', ''), 'components/structure/AssemblyRibbon.tsx').findings, 'no scroll-m-1.5');
    // a new strip of tabs that scrolls sideways and has neither is caught wherever it is
    const NEW = 'const B = () => <div role="tablist" className="flex gap-2 overflow-x-auto">{tabs.map((t) => <button type="button" role="tab" key={t}>{t}</button>)}</div>;';
    assert.strictEqual(scanStrips(`${page}\n${NEW}`, 'pages/VisualizerPage.tsx').findings.length, 2);
  });
});

describe('The keyboard focus ring of a genomic-track gene is a layer after every arrow, so a neighbour cannot cover it (T186)', () => {
  // WCAG 2.2 SC 2.4.7. An SVG paints in document order. The ring of a gene was drawn inside the gene's own <g>, so every gene
  // that comes later in `bgc.genes` painted over it: a neighbour that abuts the focused gene took the side of the ring it
  // touches, and the ring of the SELECTED gene (T181: 8.25 px beyond its arrow) lost more. The scatter's ring went to a layer
  // of its own after every point in T173; the Track's does now. This scan pins how the canvas draws it, and a second one fails
  // any ring that is drawn inside a component that is mapped over a list.
  const ts = createRequire(import.meta.url)('typescript');
  const read = (...parts) => fs.readFileSync(path.join(webSrcDir, ...parts), 'utf-8');
  const trackFile = 'components/visualizer/GenomicTrackCanvas.tsx';
  const track = read(...trackFile.split('/'));

  const between = (source, from, to) => {
    const start = source.indexOf(from);
    return start < 0 ? '' : source.slice(start, source.indexOf(to, start + from.length));
  };

  // ---- the Track's own ring layer -------------------------------------------------------------------------------------------

  function ringLayerFindings(source) {
    const found = [];
    const arrow = between(source, 'const GeneArrow', 'GeneArrow.displayName');
    const group = findOpeningTags(arrow, 'g').find((g) => /role="button"/.test(g.attributes));
    if (!arrow || !group) return ['the gene arrow component (a <g role="button">) is not found'];
    if (/SvgFocusRing/.test(arrow)) found.push('a gene arrow draws no ring of its own: every gene drawn after it paints over it (the ring is the layer after the last arrow)');
    if (/\bgroup\b/.test(group.attributes.replace(/svg-own-focus-ring/g, ''))) found.push('the arrow\'s <g> is no `group`: its ring is not inside it');
    if (!/\bsvg-own-focus-ring\b/.test(group.attributes)) found.push('the arrow\'s <g> keeps `svg-own-focus-ring` (the box outline is off: the layer ring is the one indicator)');
    if (!/onBlur=\{\(\) => onBlurGene\(gene\)\}/.test(group.attributes)) found.push('the arrow\'s blur goes to onBlurGene (the hover and the ring go with the focus)');
    if (!/onKeyDown=\{\(e\) => \{\s*onKeyGene\(gene, e\.currentTarget\);/.test(group.attributes)) {
      found.push('the arrow\'s first act on a key is onKeyGene: Chrome turns :focus-visible on at the first key after a mouse focus, and the ring follows');
    }
    const ring = between(source, 'const GeneFocusRing', '\n};');
    if (!/const \{ path: pathData, points \} = geneArrowAt\(gene, bpToX, trackY\);/.test(ring) || !/return <SvgFocusRing visible d=\{ringPath\} \/>;/.test(ring)) {
      found.push('GeneFocusRing draws the ring of the arrow geneArrowAt gives, as a `visible` SvgFocusRing');
    }
    if (!/const \{ path: pathData \} = geneArrowAt\(gene, bpToX, trackY\);/.test(arrow)) found.push('the arrow and its ring are drawn from the one shape geneArrowAt gives');
    if (!/const \[focusRingTag, setFocusRingTag\] = useState<string \| null>\(null\);/.test(source)) found.push('the ring follows a state: the focused gene\'s locus tag');
    const focus = between(source, 'const handleGeneFocus = useCallback(', '// The hover and the ring of a gene that lost the focus');
    if (!/setFocusRingTag\(element\.matches\(':focus-visible'\) \? gene\.locus_tag : null\);/.test(focus)) {
      found.push("only a keyboard focus (element.matches(':focus-visible')) sets the ring: a click focuses the gene too, and draws none");
    }
    if (!/const handleGeneBlur = useCallback\(\(gene: GeneFeature\) => \{\s*setHoveredGene\(null\);\s*setFocusRingTag\(\(tag\) => \(tag === gene\.locus_tag \? null : tag\)\);\s*\}, \[\]\);/.test(source)) {
      found.push('a blur clears the hover and the ring, the ring only when it is that gene\'s (a late blur must not take the next gene\'s ring)');
    }
    if (!/const handleGeneKey = useCallback\(\(gene: GeneFeature, element: SVGGElement\) => \{\s*if \(element\.matches\(':focus-visible'\)\) setFocusRingTag\(gene\.locus_tag\);\s*\}, \[\]\);/.test(source)) {
      found.push('a key on a focused gene sets its ring when the gene matches :focus-visible (the ring a mouse-focused gene gets at its first key)');
    }
    if (!/useEffect\(\(\) => \{\s*setFocusRingTag\(null\);\s*\}, \[bgc\.consolidated_id\]\);/.test(source)) {
      found.push('the ring is cleared when the BGC changes: the next track has no focused gene, and a kept tag would ring a gene that has no focus');
    }
    if (!/const ringGene = focusRingTag \? bgc\.genes\.find\(\(gene\) => gene\.locus_tag === focusRingTag\) : undefined;/.test(source)) {
      found.push('the ringed gene is found at every render, so the ring follows its arrow through a pan or a zoom');
    }
    // the layer: after the map of the arrows, in the same clip group (T178's clip still cuts it), before the locus tags
    const mapAt = source.search(/\{bgc\.genes\.map\(\(gene\) => \(\s*<GeneArrow/);
    const layerAt = source.search(/\{live && ringGene && \(\s*<GeneFocusRing\b/);
    const tagsAt = source.indexOf('Track 1 Locus Tag Labels');
    if (mapAt < 0 || layerAt < 0 || tagsAt < 0) found.push('the ring layer ({live && ringGene && <GeneFocusRing .../>}) is not found beside the arrows');
    else {
      if (layerAt < mapAt) found.push('the ring layer is drawn before the arrows: every arrow covers it');
      const clip = source.slice(mapAt, layerAt);
      if (/<\/g>/.test(clip) || layerAt > tagsAt) found.push('the ring layer is inside the arrows\' own clip group (a ring outside it would not be cut at the canvas edge, T178)');
      const layer = source.slice(layerAt, tagsAt);
      if (!/isSelected=\{selectedGene\?\.locus_tag === ringGene\.locus_tag\}\s*pxPerUnit=\{pxPerUnit\}/.test(layer)) found.push('the layer gives the ring the selection and the figure\'s scale (the selected gene\'s ring is pushed outwards, T181)');
    }
    for (const prop of ['onBlurGene={handleGeneBlur}', 'onKeyGene={handleGeneKey}']) {
      if (!source.includes(prop)) found.push(`the arrows get ${prop}`);
    }
    return found;
  }

  it('draws the ring of the focused gene in a layer after the last arrow, from a state a keyboard focus sets and a blur clears', () => {
    assert.deepStrictEqual(ringLayerFindings(track), []);
  });

  it('fails a canvas whose ring goes back inside the arrow, comes first, loses its keyboard-only rule or is not cleared (the scan itself)', () => {
    const mutated = (from, to) => {
      assert.ok(track.includes(from), `mutation anchor missing: ${from} (GenomicTrackCanvas.tsx no longer has this shape: the test above says why)`);
      return ringLayerFindings(track.replace(from, to));
    };
    const only = (findings, text) => assert.ok(findings.length === 1 && findings[0].includes(text), `expected one finding about "${text}", got ${JSON.stringify(findings)}`);
    // the layer is gone, or the ring is not the layer's `visible` one
    only(mutated('return <SvgFocusRing visible d={ringPath} />;', 'return null;'), 'GeneFocusRing draws');
    only(mutated('return <SvgFocusRing visible d={ringPath} />;', 'return <SvgFocusRing d={ringPath} />;'), 'GeneFocusRing draws');
    only(mutated('{live && ringGene && (', '{false && ('), 'ring layer ({live && ringGene');
    // the reference instance of the export (T202) draws no ring: the layer is guarded by `live`
    only(mutated('{live && ringGene && (', '{ringGene && ('), 'ring layer ({live && ringGene');
    // the ring is back inside the gene's <g>, the way it was before
    only(mutated('      </g>\n    );\n  }\n);\nGeneArrow.displayName', '        <SvgFocusRing d={pathData} />\n      </g>\n    );\n  }\n);\nGeneArrow.displayName'), 'draws no ring of its own');
    only(mutated('className="cursor-pointer svg-own-focus-ring"', 'className="group cursor-pointer svg-own-focus-ring"'), 'no `group`');
    only(mutated('className="cursor-pointer svg-own-focus-ring"', 'className="cursor-pointer"'), 'keeps `svg-own-focus-ring`');
    // the layer comes first, or leaves the clip group, or goes without the selection
    const layer = track.slice(track.search(/\{live && ringGene && \(\s*<GeneFocusRing\b/), track.indexOf('        </g>\n\n        {/* Track 1 Locus Tag Labels'));
    assert.ok(layer.startsWith('{live && ringGene && (') && layer.endsWith(')}\n'), `the layer block is found (${JSON.stringify(layer.slice(0, 40))} ... ${JSON.stringify(layer.slice(-12))})`);
    const mapStart = track.search(/\{bgc\.genes\.map\(\(gene\) => \(\s*<GeneArrow/);
    only(ringLayerFindings(track.replace(layer, '').slice(0, mapStart) + layer + track.replace(layer, '').slice(mapStart)), 'before the arrows');
    only(ringLayerFindings(track.replace(layer, '').replace('        </g>\n\n        {/* Track 1 Locus Tag Labels', `        </g>\n        ${layer}\n        {/* Track 1 Locus Tag Labels`)), 'clip group');
    only(mutated('isSelected={selectedGene?.locus_tag === ringGene.locus_tag}', 'isSelected={false}'), 'selection');
    // the state: set for a mouse focus too, cleared by any blur, never by the key or the BGC change
    only(mutated("setFocusRingTag(element.matches(':focus-visible') ? gene.locus_tag : null);", 'setFocusRingTag(gene.locus_tag);'), 'only a keyboard focus');
    only(mutated('setFocusRingTag((tag) => (tag === gene.locus_tag ? null : tag));', 'setFocusRingTag(null);'), 'a blur clears');
    only(mutated("if (element.matches(':focus-visible')) setFocusRingTag(gene.locus_tag);", 'setFocusRingTag(gene.locus_tag);'), 'a key on a focused gene');
    only(mutated('          onKeyGene(gene, e.currentTarget);\n', ''), 'first act on a key');
    only(mutated('onBlur={() => onBlurGene(gene)}', 'onBlur={() => onHover(null)}'), 'blur goes to onBlurGene');
    only(mutated('    setFocusRingTag(null);\n  }, [bgc.consolidated_id]);', '  }, [bgc.consolidated_id]);'), 'cleared when the BGC changes');
    only(mutated('const ringGene = focusRingTag ?', 'const ringGene = focusRingTag && false ?'), 'found at every render');
    only(mutated('onKeyGene={handleGeneKey}', ''), 'onKeyGene={handleGeneKey}');
  });

  // ---- no ring inside a component that is mapped over a list ------------------------------------------------------------------

  /**
   * The `<SvgFocusRing>` (without `visible`) of `sources` (`{ file, code }`) that a shape drawn after it can paint over: one inside
   * a `.map(...)` callback, or inside a component that some source renders inside one. Such a ring lives in the shape's own
   * `<g>`, and the shapes of the list that come later in the document cover it where they touch it (the Track's gene arrows, which
   * abut: T186). A ring in a layer after the list (`visible`) is what a figure with overlapping shapes draws instead (T173, T186).
   * Findings: `{ file, line, component, why }`.
   */
  function scanCoverableRings(sources) {
    const mappedTags = new Set();
    const rings = [];
    for (const { file, code } of sources) {
      const sf = ts.createSourceFile(file, code, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
      const isMapCallback = (fn) =>
        ts.isCallExpression(fn.parent) && fn.parent.arguments[0] === fn && ts.isPropertyAccessExpression(fn.parent.expression) && ['map', 'flatMap'].includes(fn.parent.expression.name.text);
      const componentOf = (node) => {
        for (let p = node.parent; p; p = p.parent) {
          if ((ts.isVariableDeclaration(p) || ts.isFunctionDeclaration(p)) && p.name && ts.isIdentifier(p.name) && /^[A-Z]/.test(p.name.text)) return p.name.text;
        }
        return null;
      };
      const visit = (node, mapped) => {
        const inList = mapped || ((ts.isArrowFunction(node) || ts.isFunctionExpression(node)) && isMapCallback(node));
        const opening = ts.isJsxSelfClosingElement(node) ? node : ts.isJsxOpeningElement(node) ? node : null;
        if (opening && inList) mappedTags.add(opening.tagName.getText(sf));
        if (ts.isJsxSelfClosingElement(node) && node.tagName.getText(sf) === 'SvgFocusRing') {
          const isLayer = node.attributes.properties.some((a) => ts.isJsxAttribute(a) && a.name.getText(sf) === 'visible');
          if (!isLayer) rings.push({ file, line: sf.getLineAndCharacterOfPosition(node.getStart(sf)).line + 1, component: componentOf(node), inList });
        }
        ts.forEachChild(node, (child) => visit(child, inList));
      };
      visit(sf, false);
    }
    return rings
      .filter((r) => r.inList || (r.component && mappedTags.has(r.component)))
      .map((r) => ({
        file: r.file,
        line: r.line,
        component: r.component,
        why: r.inList ? 'a ring inside the callback of a .map(): the shapes drawn after it cover it' : `a ring inside ${r.component}, which is rendered inside a .map(): the shapes drawn after it cover it`,
      }));
  }

  // The rings that stay in their shape's own <g> although the shapes are mapped, each with the reason. `uses` pins the count. Empty
  // since T199: the GCF node's ring was the last one (a later node's active-family glow, and the labels, covered part of it), and is a
  // layer after the nodes and the labels now (the next describe block). A ring that is added here needs a measurement that nothing
  // drawn after it reaches it.
  const COVERABLE_RINGS_ALLOWED = [];

  const allSources = () =>
    getAllFiles(webSrcDir, ['.tsx'])
      .map((file) => ({ file: path.relative(webSrcDir, file).split(path.sep).join('/'), code: fs.readFileSync(file, 'utf-8') }))
      .filter((s) => !s.file.startsWith('tests/'));

  it('draws no focus ring inside a component that is mapped over a list of shapes, but the ones it lists with a reason', () => {
    const sources = allSources();
    const found = scanCoverableRings(sources);
    const unlisted = found.filter((f) => !COVERABLE_RINGS_ALLOWED.some((a) => a.file === f.file));
    assert.deepStrictEqual(unlisted.map((f) => `${f.file}:${f.line} ${f.why}`), [], 'draw a ring that a neighbour can cover in a layer after the list (<SvgFocusRing visible />, T173 / T186)');
    for (const allowed of COVERABLE_RINGS_ALLOWED) {
      assert.strictEqual(found.filter((f) => f.file === allowed.file).length, allowed.uses, `${allowed.file}: the pinned count of rings left in a mapped shape`);
      assert.ok(allowed.why.length > 60, 'say why the ring may stay');
    }
    // the scan meets the figures that have rings: the Track's layer, the scatter's layer, the GCF node's own ring
    const rings = sources.filter((s) => /<SvgFocusRing\b/.test(s.code)).map((s) => s.file).sort();
    assert.deepStrictEqual(rings, ['components/discovery/ChemicalSpaceScatter.tsx', 'components/network/GcfNetworkGraph.tsx', trackFile]);
  });

  it('finds a ring inside a mapped callback or a mapped component, in this file or another, and lets a layer ring and an unmapped one be (the scan itself)', () => {
    const one = (code, file = 'x.tsx') => scanCoverableRings([{ file, code }]).map((f) => f.why.split(':')[0]);
    // directly inside the callback of a .map
    assert.deepStrictEqual(one('const A = () => <svg>{items.map((i) => <g key={i}><path d={i.d} /><SvgFocusRing d={i.d} /></g>)}</svg>;'), ['a ring inside the callback of a .map()']);
    // inside a component that the same file renders in a .map (the Track's shape before T186)
    assert.deepStrictEqual(one('const Arrow = () => <g><path d={d} /><SvgFocusRing d={d} /></g>; const A = () => <svg>{genes.map((g) => <Arrow key={g} />)}</svg>;'), ['a ring inside Arrow, which is rendered inside a .map()']);
    assert.deepStrictEqual(one('const Arrow = React.memo(() => { return <g><SvgFocusRing d={d} /></g>; }); const A = () => <svg>{genes.map((g) => <Arrow key={g} />)}</svg>;'), ['a ring inside Arrow, which is rendered inside a .map()'], 'a memo component');
    // a component of another file that a second file maps
    assert.strictEqual(scanCoverableRings([{ file: 'a.tsx', code: 'export const Node = () => <g><SvgFocusRing r={5} /></g>;' }, { file: 'b.tsx', code: 'const B = () => <svg>{nodes.map((n) => <Node key={n} />)}</svg>;' }]).length, 1);
    // a layer ring is the fix; a ring of a component no one maps, or of a single shape, is no list's
    assert.deepStrictEqual(one('const Ring = () => <SvgFocusRing visible d={d} />; const A = () => <svg>{genes.map((g) => <Arrow key={g} />)}<Ring /></svg>;'), []);
    assert.deepStrictEqual(one('const Arrow = () => <g><SvgFocusRing visible d={d} /></g>; const A = () => <svg>{genes.map((g) => <Arrow key={g} />)}</svg>;'), [], 'a visible ring inside a mapped component is still a layer ring');
    assert.deepStrictEqual(one('const Single = () => <g><SvgFocusRing d={d} /></g>; const A = () => <svg><Single /></svg>;'), []);
    assert.deepStrictEqual(one('const A = () => <svg>{items.forEach((i) => <g />)}<SvgFocusRing d={d} /></svg>;'), [], 'not a list the figure draws');
    // the real sources, each with the one thing the card is about put back
    const sources = allSources();
    assert.deepStrictEqual(scanCoverableRings(sources).filter((f) => f.file === trackFile), []);
    const mutated = (rel, from, to) => {
      const source = sources.find((s) => s.file === rel);
      assert.ok(source.code.includes(from), `${rel}: mutation anchor missing: ${from}`);
      return sources.map((s) => (s === source ? { file: s.file, code: s.code.replace(from, to) } : s));
    };
    // the ring back inside the gene arrow's group, where it was
    const back = scanCoverableRings(mutated(trackFile, '      </g>\n    );\n  }\n);\nGeneArrow.displayName', '        <SvgFocusRing d={pathData} />\n      </g>\n    );\n  }\n);\nGeneArrow.displayName')).filter((f) => f.file === trackFile);
    assert.strictEqual(back.length, 1);
    assert.match(back[0].why, /ring inside GeneArrow, which is rendered inside a \.map\(\)/);
    // the GCF node's ring back inside the node's <g> (where it was before T199) is found; the layer ring the source has is not listed
    const gcfFile = 'components/network/GcfNetworkGraph.tsx';
    assert.deepStrictEqual(scanCoverableRings(sources).filter((f) => f.file === gcfFile), [], 'the GCF node\'s ring is a layer ring');
    const gcfBack = scanCoverableRings(mutated(gcfFile, '                  className="transition-all duration-150"\n                />\n              </g>\n            );', '                  className="transition-all duration-150"\n                />\n                <SvgFocusRing cx={node.x} cy={node.y} r={ringRadiusOf(node)} />\n              </g>\n            );')).filter((f) => f.file === gcfFile);
    assert.strictEqual(gcfBack.length, 1);
    assert.match(gcfBack[0].why, /ring inside the callback of a \.map\(\)/);
    // a new ring in a mapped shape of a file that is not listed is caught
    const extra = scanCoverableRings(mutated('components/discovery/ChemicalSpaceScatter.tsx', '{live && focusRing && <SvgFocusRing visible', '{validPoints.map((b) => <SvgFocusRing key={b.consolidated_id} cx={1} cy={1} r={1} />)}{live && focusRing && <SvgFocusRing visible'));
    assert.deepStrictEqual(extra.filter((f) => f.file === 'components/discovery/ChemicalSpaceScatter.tsx').length, 1);
  });
});

describe('The keyboard focus ring of a GCF network node is the last layer of the figure, so no later node and no label covers it (T199)', () => {
  // WCAG 2.2 SC 2.4.7 / 2.4.11. An SVG paints in document order. The node's ring was drawn inside the node's own <g>, so every node
  // that comes later in `filteredNodes` painted over it: the 2 px opaque stroke of a later neighbour's active-family glow (r + 4)
  // cut a notch in the ring of a node a family-mate stands next to (the ring of the SELECTED node, pushed outwards by T181, lost the
  // most), and the family labels and the active id labels are drawn in front of every node. The Track's ring went to a layer after the
  // arrows in T186 and the scatter's in T173; the GCF node's does now, as the last child of the <svg>. This scan pins how the figure
  // draws it, from a state a keyboard focus sets, a blur clears and a node leaving the figure clears.
  const gcfFile = 'components/network/GcfNetworkGraph.tsx';
  const gcf = fs.readFileSync(path.join(webSrcDir, ...gcfFile.split('/')), 'utf-8');

  const between = (source, from, to) => {
    const start = source.indexOf(from);
    return start < 0 ? '' : source.slice(start, source.indexOf(to, start + from.length));
  };

  function gcfRingFindings(source) {
    const found = [];
    const group = findOpeningTags(source, 'g').find((g) => /role="button"/.test(g.attributes));
    const nodes = between(source, '{filteredNodes.map((node) => {', '{/* Permanent GCF Labels');
    if (!group || !nodes) return ['the node (<g role="button"> inside filteredNodes.map) is not found'];
    if (/SvgFocusRing/.test(nodes)) found.push('a node draws no ring of its own: every node drawn after it paints over it (the ring is the last layer of the <svg>)');
    if (/\bgroup\b/.test(group.attributes.replace(/svg-own-focus-ring/g, ''))) found.push('the node\'s <g> is no `group`: its ring is not inside it');
    if (!/\bsvg-own-focus-ring\b/.test(group.attributes)) found.push('the node\'s <g> keeps `svg-own-focus-ring` (the box outline is off: the layer ring is the one indicator)');
    const focus = group.attributes.slice(group.attributes.indexOf('onFocus='), group.attributes.indexOf('onBlur='));
    if (!/setRingNodeId\(e\.currentTarget\.matches\(':focus-visible'\) \? node\.id : null\);/.test(focus)) {
      found.push("only a keyboard focus (e.currentTarget.matches(':focus-visible')) sets the ring: a click focuses the node too, and draws none");
    }
    if (!/onBlur=\{\(\) => \{\s*setFocusedNode\(null\);\s*setRingNodeId\(\(id\) => \(id === node\.id \? null : id\)\);\s*\}\}/.test(group.attributes)) {
      found.push('a blur clears the hover styling and the ring, the ring only when it is that node\'s (a late blur must not take the next node\'s ring)');
    }
    const handler = between(source, 'const handleNodeKeyDown', 'const baseWidth');
    if (!/=> \{\s*(\/\/[^\n]*\n\s*)*if \(e\.currentTarget\.matches\(':focus-visible'\)\) setRingNodeId\(node\.id\);\s*if \(e\.key === 'Enter'/.test(handler)) {
      found.push('a key on a focused node sets its ring when the node matches :focus-visible, before anything else (the ring a mouse-focused node gets at its first key)');
    }
    if (!/const \[ringNodeId, setRingNodeId\] = useState<string \| null>\(null\);/.test(source)) found.push('the ring follows a state: the id of the node that has the keyboard focus');
    const effect = between(source, '  // A focused node that leaves the figure', '  // Every hook runs above these early returns');
    if (!/useEffect\(\(\) => \{\s*if \(ringNodeId === null\) return;\s*const element = nodeRefs\.current\.get\(ringNodeId\);\s*if \(!element \|\| document\.activeElement !== element\) setRingNodeId\(null\);\s*\}, \[ringNodeId, filteredNodes\]\);/.test(effect)) {
      found.push('the ring is cleared when the node leaves the figure or no longer has the focus (a removed focused node fires no blur in Chrome: a filter, another dataset)');
    }
    if (!/const ringNode = ringNodeId \? filteredNodes\.find\(\(n\) => n\.id === ringNodeId\) : undefined;/.test(source)) {
      found.push('the node that has the ring is found at every render, so the ring follows it through a layout change');
    }
    // the radius: one helper for the node and its ring, the ring outside the halo of a selected node by a distance in CSS px (T181)
    if (!/const radiusOf = \(node: NetworkNode\): number =>/.test(source) || !/const r = radiusOf\(node\);/.test(nodes)) found.push('the node and its ring read the node\'s radius from one helper (radiusOf)');
    if (!/const ringRadiusOf = \(node: NetworkNode\): number =>\s*selectedNode\?\.id === node\.id \? radiusOf\(node\) \+ 6 \+ ringOffsetPx\(ACTIVE_STROKE_PX\) \/ pxPerUnit : radiusOf\(node\) \+ 5;/.test(source)) {
      found.push('the ring is at the node\'s radius + 5, a selected node\'s outside its halo by ringOffsetPx(ACTIVE_STROKE_PX) / pxPerUnit (T181)');
    }
    // the layer: the last child of the <svg>, after the nodes, the family labels and the active labels
    const nodesAt = source.indexOf('{/* Nodes (Rendered in front of family circles and edges) */}');
    const familyLabelsAt = source.indexOf('Permanent GCF Labels across all clusters');
    const activeLabelsAt = source.indexOf('Active BGC ID Labels');
    const layerAt = source.search(/\{live && ringNode && <SvgFocusRing visible cx=\{ringNode\.x\} cy=\{ringNode\.y\} r=\{ringRadiusOf\(ringNode\)\} \/>\}/);
    const svgEnd = source.indexOf('</svg>', activeLabelsAt);
    if (nodesAt < 0 || familyLabelsAt < 0 || activeLabelsAt < 0 || layerAt < 0 || svgEnd < 0) found.push('the ring layer ({live && ringNode && <SvgFocusRing visible .../>}) is not found beside the nodes and the labels');
    else {
      if (!(nodesAt < familyLabelsAt && familyLabelsAt < activeLabelsAt)) found.push('the nodes come before the family labels and the active labels');
      if (layerAt < nodesAt) found.push('the ring layer is drawn before the nodes: every node covers it');
      if (layerAt < familyLabelsAt || layerAt < activeLabelsAt) found.push('the ring layer is drawn before the labels: a label covers it (the focus indicator is never obscured)');
      if (/<\/g>/.test(source.slice(layerAt, svgEnd)) || svgEnd - layerAt > 700) found.push('the ring layer is a direct child of the <svg>, the last one');
    }
    return found;
  }

  it('draws the ring of the focused node as the last layer of the figure, from a state a keyboard focus sets and a blur clears', () => {
    assert.deepStrictEqual(gcfRingFindings(gcf), []);
    // every hook of the component runs above its early returns (error #310, T83): the state and its effect are among them
    const earlyReturn = gcf.indexOf('  if (isLoading) {');
    assert.ok(gcf.indexOf('const [ringNodeId, setRingNodeId]') < earlyReturn && gcf.indexOf('// A focused node that leaves the figure') < earlyReturn, 'the ring\'s hooks are declared above the early returns');
    // the labels are placed clear of the ring (T187), so the ring over them hides nothing of them at rest: the radius they keep clear of is the ring's
    assert.match(gcf, /NODE_RADIUS\.hover \+ 5 \+ FOCUS_RING_HALF_WIDTH_PX \* unitsPerPx/, 'the pointed node\'s label keeps clear of the ring at r + 5, as wide as its halo (T200)');
  });

  it('fails a figure whose ring goes back inside the node, comes before a node or a label, loses its keyboard-only rule or is not cleared (the scan itself)', () => {
    const mutated = (from, to) => {
      assert.ok(gcf.includes(from), `mutation anchor missing: ${from} (GcfNetworkGraph.tsx no longer has this shape: the test above says why)`);
      return gcfRingFindings(gcf.replace(from, to));
    };
    const only = (findings, text) => assert.ok(findings.length === 1 && findings[0].includes(text), `expected one finding about "${text}", got ${JSON.stringify(findings)}`);
    // the ring back inside the node's <g>, with the `group` the CSS ring reads
    only(mutated('                  className="transition-all duration-150"\n                />\n              </g>\n            );', '                  className="transition-all duration-150"\n                />\n                <SvgFocusRing cx={node.x} cy={node.y} r={ringRadiusOf(node)} />\n              </g>\n            );'), 'draws no ring of its own');
    only(mutated('className="cursor-pointer svg-own-focus-ring"', 'className="group cursor-pointer svg-own-focus-ring"'), 'no `group`');
    only(mutated('className="cursor-pointer svg-own-focus-ring"', 'className="cursor-pointer"'), 'keeps `svg-own-focus-ring`');
    // the layer: absent, not `visible`, before the nodes, before the labels, or inside another group
    const layer = '{live && ringNode && <SvgFocusRing visible cx={ringNode.x} cy={ringNode.y} r={ringRadiusOf(ringNode)} />}';
    const without = gcf.replace(layer, '');
    only(mutated(layer, '{false && <SvgFocusRing visible cx={ringNode.x} cy={ringNode.y} r={ringRadiusOf(ringNode)} />}'), 'ring layer ({live && ringNode');
    only(mutated(layer, '{live && ringNode && <SvgFocusRing cx={ringNode.x} cy={ringNode.y} r={ringRadiusOf(ringNode)} />}'), 'ring layer ({live && ringNode');
    // the reference instance of the export (T202) draws no ring: it is a keyboard state of the page
    only(mutated(layer, '{ringNode && <SvgFocusRing visible cx={ringNode.x} cy={ringNode.y} r={ringRadiusOf(ringNode)} />}'), 'ring layer ({live && ringNode');
    // a layer put anywhere else breaks more than one of the layer's rules (it is no longer the last child), so these are looked for, not counted
    const has = (findings, text) => assert.ok(findings.some((f) => f.includes(text)), `expected a finding about "${text}", got ${JSON.stringify(findings)}`);
    has(gcfRingFindings(without.replace('        {/* Nodes (Rendered in front of family circles and edges) */}', `        ${layer}\n        {/* Nodes (Rendered in front of family circles and edges) */}`)), 'before the nodes');
    has(gcfRingFindings(without.replace('        {/* Permanent GCF Labels across all clusters', `        ${layer}\n        {/* Permanent GCF Labels across all clusters`)), 'before the labels');
    has(gcfRingFindings(without.replace('        {/* Active BGC ID Labels', `        ${layer}\n        {/* Active BGC ID Labels`)), 'before the labels');
    has(gcfRingFindings(without.replace('        </g>\n\n        {/* Keyboard focus ring of a node (T199)', `        <g>${layer}</g>\n\n        {/* Keyboard focus ring of a node (T199)`)), 'direct child');
    assert.deepStrictEqual(gcfRingFindings(gcf), [], 'the unmutated source has none');
    // the state: set for a mouse focus too, cleared by any blur, not set by a key, not cleared by a removal, not read from the radius helper
    only(mutated("setRingNodeId(e.currentTarget.matches(':focus-visible') ? node.id : null);", 'setRingNodeId(node.id);'), 'only a keyboard focus');
    only(mutated('setRingNodeId((id) => (id === node.id ? null : id));', 'setRingNodeId(null);'), 'a blur clears');
    only(mutated("if (e.currentTarget.matches(':focus-visible')) setRingNodeId(node.id);", 'setRingNodeId(node.id);'), 'a key on a focused node');
    only(mutated("if (e.currentTarget.matches(':focus-visible')) setRingNodeId(node.id);\n", ''), 'a key on a focused node');
    only(mutated('if (!element || document.activeElement !== element) setRingNodeId(null);', 'if (!element) setRingNodeId(null);'), 'leaves the figure');
    only(mutated('  }, [ringNodeId, filteredNodes]);', '  }, [ringNodeId]);'), 'leaves the figure');
    only(mutated('const ringNode = ringNodeId ?', 'const ringNode = ringNodeId && false ?'), 'found at every render');
    only(mutated('radiusOf(node) + 6 + ringOffsetPx(ACTIVE_STROKE_PX) / pxPerUnit', 'radiusOf(node) + 9'), 'ringOffsetPx(ACTIVE_STROKE_PX) / pxPerUnit');
    only(mutated('const r = radiusOf(node);', 'const r = NODE_RADIUS.base;'), 'one helper (radiusOf)');
  });
});

describe('A GCF details drawer that a key opened takes the focus, so it never hides the node that holds it (T215)', () => {
  // WCAG 2.2 SC 2.4.11 (Focus Not Obscured, Minimum). On a phone the details drawer is an HTML overlay of 282 x 473 px over a figure 300 x 245 px (T181):
  // at 390 px it lay over the selected node and its keyboard focus ring, 9 of 9 nodes of the verification samples (T199 measured it), because Enter on a
  // node left the focus on the node. A drawer opened by a KEY (Enter or Space on a node) now takes the focus: the region itself, named `Details of <id>`
  // and drawn with its own ring (the one thing the list's buttons already focus, so a screen reader announces its name before any control), Escape
  // closes it and hands the focus back to the node, and a click leaves the focus where the pointer put it (a pointer gives the node no ring, so
  // nothing is hidden). The drawer is a non-modal region: it traps no Tab (the controls inside are reached by Tab, the figure by Shift+Tab) and
  // makes nothing inert, so the figure stays reachable by the keyboard. This scan pins where the focus goes, and runs over mutated sources.
  const gcfFile = 'components/network/GcfNetworkGraph.tsx';
  const gcf = fs.readFileSync(path.join(webSrcDir, ...gcfFile.split('/')), 'utf-8');

  const between = (source, from, to) => {
    const start = source.indexOf(from);
    return start < 0 ? '' : source.slice(start, source.indexOf(to, start + from.length));
  };

  function gcfDrawerFocusFindings(source) {
    const found = [];
    const handler = between(source, 'const handleNodeKeyDown', 'const baseWidth');
    const keyBranch = /if \(e\.key === 'Enter' \|\| e\.key === ' '\) \{[\s\S]*?\} else if/.exec(handler)?.[0] ?? '';
    if (!keyBranch) found.push("Enter and Space on a node open the details in one branch of handleNodeKeyDown (if (e.key === 'Enter' || e.key === ' '))");
    else if (!/openDetails\(node, e\.currentTarget, true\);/.test(keyBranch)) found.push('a key that opens the details asks for the focus to move into them (openDetails(..., true)): the drawer lies over the node on a phone, so a focus left on the node and its ring is hidden (SC 2.4.11)');
    const node = findOpeningTags(source, 'g').find((g) => /role="button"/.test(g.attributes));
    if (!node || !/onClick=\{\(e\) => openDetails\(node, e\.currentTarget, false\)\}/.test(node.attributes)) {
      found.push('a click on a node leaves the focus on it (openDetails(..., false)): the pointer gives the node no ring, so nothing is hidden, and the click path is not changed');
    }
    const listButton = findOpeningTags(source, 'button').find((b) => /show details/.test(b.attributes));
    if (!listButton || !/openDetails\(node, e\.currentTarget, true\)/.test(listButton.attributes)) found.push('a list button takes the focus into the details (openDetails(..., true), T125)');
    const open = between(source, 'const openDetails', 'const closeDetails');
    if (!/if \(moveFocusToPanel\) setPanelFocusRequests\(\(n\) => n \+ 1\);/.test(open) || !/openerRef\.current = opener;/.test(open)) {
      found.push('openDetails remembers what opened the panel and counts every opening that asks for the focus, even on the node whose panel is already open');
    }
    const effect = between(source, '  useEffect(() => {\n    if (panelFocusRequests > 0)', '  // A focused node that leaves the figure');
    if (!/useEffect\(\(\) => \{\s*if \(panelFocusRequests > 0\) drawerRef\.current\?\.focus\(\);\s*\}, \[panelFocusRequests\]\);/.test(effect)) {
      found.push('an effect on panelFocusRequests focuses the drawer (drawerRef.current?.focus()), so the focus moves in the render that shows it');
    } else {
      if ((source.match(/drawerRef\.current\?\.focus\(\)/g) ?? []).length !== 1) found.push('the drawer is focused in one place only');
      if (source.indexOf('if (panelFocusRequests > 0) drawerRef.current?.focus();') > source.indexOf('  if (isLoading) {')) found.push('the focus effect is declared above the early returns (error #310, T83)');
    }
    const drawer = findOpeningTags(source, 'div').find((d) => /id="gcf-node-details"/.test(d.attributes));
    if (!drawer) found.push('the details drawer (id="gcf-node-details") is not found');
    else {
      if (!/ref=\{drawerRef\}/.test(drawer.attributes) || !/tabIndex=\{-1\}/.test(drawer.attributes)) found.push('the drawer is focusable by script only (ref={drawerRef}, tabIndex={-1}): it is no tab stop of its own');
      if (!/role="region"/.test(drawer.attributes) || !/aria-label=\{`Details of \$\{selectedNode\.id\}`\}/.test(drawer.attributes)) found.push('the drawer is a named region (`Details of <id>`): that name is what a screen reader announces when the focus enters it');
      if (/role="(dialog|alertdialog)"|aria-modal|\binert\b/.test(drawer.attributes)) found.push('the drawer is not a dialog and not modal: it opens by a click without taking the focus, and the figure stays reachable');
      if (/\bTab\b/.test(drawer.attributes)) found.push('the drawer traps no Tab: its controls are reached by Tab and the figure by Shift+Tab');
      if (!/e\.key === 'Escape'[\s\S]*closeDetails\(true\)/.test(drawer.attributes)) found.push('Escape inside the drawer closes it and hands the focus back to what opened it (closeDetails(true))');
      if (!/focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none/.test(drawer.attributes)) found.push('the drawer draws its own focus ring, in both themes: it is the indicator once the focus is in it');
    }
    if (/\bautoFocus\b|\binert\b/.test(source.replace(/\/\/[^\n]*/g, ''))) found.push('nothing moves the focus by autoFocus or makes the page inert');
    const close = between(source, 'const closeDetails', 'const handleNodeKeyDown');
    if (!/if \(restoreFocus\) target\?\.focus\(\);/.test(close)) found.push('closeDetails(true) returns the focus to the node (or the list button) that opened the panel');
    if (!/\} else if \(e\.key === 'Escape'\) \{\s*if \(selectedNode\) \{\s*e\.preventDefault\(\);\s*closeDetails\(false\);/.test(handler)) found.push('Escape on a node closes the panel and leaves the focus on the node (closeDetails(false))');
    return found;
  }

  it('moves the focus into a drawer a key opened, leaves it on the node for a click and takes it back with Escape', () => {
    assert.deepStrictEqual(gcfDrawerFocusFindings(gcf), []);
  });

  it('fails a figure whose key no longer moves the focus, whose click moves it, whose drawer traps Tab or is modal, or whose Escape does not return it (the scan itself)', () => {
    const mutated = (from, to) => {
      assert.ok(gcf.includes(from), `mutation anchor missing: ${from} (GcfNetworkGraph.tsx no longer has this shape: the test above says why)`);
      return gcfDrawerFocusFindings(gcf.replace(from, to));
    };
    const only = (findings, text) => assert.ok(findings.length === 1 && findings[0].includes(text), `expected one finding about "${text}", got ${JSON.stringify(findings)}`);
    // the keyboard branch leaves the focus on the node (the base), or the click moves it
    only(mutated('      openDetails(node, e.currentTarget, true);\n    } else if (e.key === \'Escape\')', '      openDetails(node, e.currentTarget, false);\n    } else if (e.key === \'Escape\')'), 'asks for the focus to move');
    only(mutated('onClick={(e) => openDetails(node, e.currentTarget, false)}', 'onClick={(e) => openDetails(node, e.currentTarget, true)}'), 'a click on a node leaves the focus');
    only(mutated('onClick={(e) => openDetails(node, e.currentTarget, true)}', 'onClick={(e) => openDetails(node, e.currentTarget, false)}'), 'a list button');
    // the request, the effect and the focus target
    only(mutated('if (moveFocusToPanel) setPanelFocusRequests((n) => n + 1);', 'if (moveFocusToPanel) setPanelFocusRequests(1);'), 'counts every opening');
    only(mutated('    openerRef.current = opener;\n    setRovingId', '    setRovingId'), 'counts every opening');
    only(mutated('if (panelFocusRequests > 0) drawerRef.current?.focus();', 'if (panelFocusRequests > 0) drawerRef.current?.querySelector<HTMLElement>(\'button\')?.focus();'), 'an effect on panelFocusRequests');
    only(mutated('  }, [panelFocusRequests]);', '  }, []);'), 'an effect on panelFocusRequests');
    // a drawer that is a dialog, modal, inert or that handles Tab
    // a role that is not `region` breaks two rules (the name's role and the not-a-dialog rule): both are looked for, not counted
    const has = (findings, text) => assert.ok(findings.some((f) => f.includes(text)), `expected a finding about "${text}", got ${JSON.stringify(findings)}`);
    const asDialog = mutated('role="region"\n            aria-label={`Details of ${selectedNode.id}`}', 'role="dialog"\n            aria-label={`Details of ${selectedNode.id}`}');
    has(asDialog, 'named region');
    has(asDialog, 'not a dialog');
    only(mutated('role="region"\n            aria-label={`Details of ${selectedNode.id}`}', 'role="region" aria-modal="true"\n            aria-label={`Details of ${selectedNode.id}`}'), 'not a dialog');
    only(mutated("              if (e.key === 'Escape') {\n                e.preventDefault();\n                closeDetails(true);\n              }", "              if (e.key === 'Escape') {\n                e.preventDefault();\n                closeDetails(true);\n              } else if (e.key === 'Tab') {\n                e.preventDefault();\n              }"), 'traps no Tab');
    only(mutated("              if (e.key === 'Escape') {\n                e.preventDefault();\n                closeDetails(true);\n              }", "              if (e.key === 'Escape') {\n                e.preventDefault();\n                closeDetails(false);\n              }"), 'Escape inside the drawer');
    only(mutated('            tabIndex={-1}\n            onKeyDown={(e) => {\n              if (e.key === \'Escape\')', '            tabIndex={0}\n            onKeyDown={(e) => {\n              if (e.key === \'Escape\')'), 'focusable by script only');
    only(mutated('space-y-3 z-20 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"', 'space-y-3 z-20"'), 'its own focus ring');
    // the hand-back
    only(mutated('if (restoreFocus) target?.focus();', 'if (restoreFocus) target?.blur();'), 'returns the focus');
    only(mutated('        e.preventDefault();\n        closeDetails(false);', '        e.preventDefault();\n        closeDetails(true);'), 'Escape on a node');
    assert.deepStrictEqual(gcfDrawerFocusFindings(gcf), [], 'the unmutated source has none');
  });
});

describe('A GCF node that takes a keyboard focus under the open details drawer closes it, so its ring is never hidden (T225)', () => {
  // WCAG 2.2 SC 2.4.11 (Focus Not Obscured, Minimum). T215 moved the focus into a drawer that a key opened, but left the drawer open when the focus came
  // back to the figure: on a phone the drawer (282 x 473 px) lies over the figure (300 x 245 px), so Shift+Tab out of the drawer landed on the
  // selected node, and an arrow after a click opened the drawer moved to a neighbour (or, at the edge of the graph, stayed on the node the pointer had
  // focused), with the ring of a keyboard focus drawn UNDER the drawer in 9 of 9 nodes of the verification samples. The user chose option A of the card
  // (2026-10-07): a node that takes a keyboard focus the drawer covers closes the drawer (the result of Escape on a node: the focus stays, the ring shows).
  // The test is geometry, read when the focus arrives: the disc of the node's ring (its centre and `nodeRingReachPx`) against the drawer's measured box
  // (`discOverlapsRect`, utils/graphNavigation), so a node the drawer does not cover (every node at 1280 px) keeps it open. Only a KEYBOARD focus counts
  // (`:focus-visible`: a click on a node never closes anything), only a focus and the arrow keys call it (Tab out of a node the pointer focused must still
  // reach the drawer's own controls), and the drawer closes with `closeDetails(false)`: the focus is on the node already. This scan pins all of that.
  const gcfFile = 'components/network/GcfNetworkGraph.tsx';
  const gcf = fs.readFileSync(path.join(webSrcDir, ...gcfFile.split('/')), 'utf-8');
  const ts = createRequire(import.meta.url)('typescript');

  const between = (source, from, to) => {
    const start = source.indexOf(from);
    return start < 0 ? '' : source.slice(start, source.indexOf(to, start + from.length));
  };

  // The ring's reach as the source computes it (`nodeRingReachPx`), evaluated: the snippet is transpiled with the TypeScript compiler and called with
  // the real constants of utils/selectedStroke.
  function reachOf(source) {
    const radii = /const NODE_RADIUS = \{[^}]*\} as const;/.exec(source)?.[0];
    const reach = /const nodeRingReachPx = [\s\S]*?;\n/.exec(source)?.[0];
    if (!radii || !reach) return null;
    const js = ts.transpileModule(`function make(ringReachPx, ACTIVE_STROKE_PX, FOCUS_RING_HALF_WIDTH_PX) {\n${radii}\n${reach}\nreturn nodeRingReachPx;\n}`, {
      compilerOptions: { target: ts.ScriptTarget.ES2020 },
    }).outputText;
    return new Function(`${js}\nreturn make;`)()(ringReachPx, ACTIVE_STROKE_PX, FOCUS_RING_HALF_WIDTH_PX);
  }

  function gcfDrawerCoverFindings(source) {
    const found = [];
    const helper = between(source, 'const closeDrawerOverFocusedNode', 'const handleNodeKeyDown');
    if (!helper) return ['the node-focus check (const closeDrawerOverFocusedNode) is not found'];
    if (!/if \(!selectedNode \|\| !drawer \|\| !element\.matches\(':focus-visible'\)\) return;/.test(helper)) {
      found.push("nothing is closed unless a drawer is open for a selected node and the node's focus is a keyboard one (element.matches(':focus-visible')): a pointer press is not a keyboard focus");
    }
    if (!/const drawer = drawerRef\.current;/.test(helper)) found.push('the drawer that is measured is the one the ref holds (drawerRef.current)');
    if (!/const box = element\.getBoundingClientRect\(\);\s*const ring = \{ x: box\.left \+ box\.width \/ 2, y: box\.top \+ box\.height \/ 2, r: nodeRingReachPx\(selectedNode\.id === node\.id, pxPerUnit\) \};/.test(helper)) {
      found.push("the ring is the disc around the node's centre, read from the page, with the reach of its ring at the figure's measured scale (nodeRingReachPx(selectedNode.id === node.id, pxPerUnit): the selected node's ring is outside its halo)");
    }
    if (!/if \(discOverlapsRect\(ring, drawer\.getBoundingClientRect\(\)\)\) closeDetails\(false\);/.test(helper)) {
      found.push("the ring is tested against the drawer's measured box (discOverlapsRect(ring, drawer.getBoundingClientRect())) and the drawer closes as Escape on a node does (closeDetails(false): the focus is on the node already)");
    }
    if (!/import \{ discOverlapsRect, GRAPH_NAVIGATION_KEYS, nextNodeId \} from '\.\.\/\.\.\/utils\/graphNavigation';/.test(source)) found.push('discOverlapsRect comes from utils/graphNavigation (the pure rule the node test covers)');
    // where it is called: a node taking the focus, and an arrow that leaves the focus where it is; nowhere else
    const group = findOpeningTags(source, 'g').find((g) => /role="button"/.test(g.attributes));
    const focus = group ? group.attributes.slice(group.attributes.indexOf('onFocus='), group.attributes.indexOf('onBlur=')) : '';
    if (!/setRingNodeId\(e\.currentTarget\.matches\(':focus-visible'\) \? node\.id : null\);\s*closeDrawerOverFocusedNode\(e\.currentTarget, node\);/.test(focus)) {
      found.push("a node that takes the focus checks the drawer once its ring is set (onFocus: closeDrawerOverFocusedNode(e.currentTarget, node)), for a keyboard focus by Tab, Shift+Tab or an arrow alike");
    }
    const handler = between(source, 'const handleNodeKeyDown', 'const baseWidth');
    if (!/\} else if \(GRAPH_NAVIGATION_KEYS\.includes\(e\.key\)\) \{\s*e\.preventDefault\(\);\s*const next = nextNodeId\(filteredNodes, node\.id, e\.key\);\s*if \(next\) nodeRefs\.current\.get\(next\)\?\.focus\(\);\s*else closeDrawerOverFocusedNode\(e\.currentTarget, node\);/.test(handler)) {
      found.push('an arrow, Home or End that finds no node to move to (the edge of the graph) checks the drawer too: the key has just turned the ring of the node the pointer focused on');
    }
    if (handler.slice(0, handler.indexOf("if (e.key === 'Enter'")).includes('closeDrawerOverFocusedNode')) found.push('a key press alone does not close the drawer: Tab out of a node the pointer focused must reach the drawer\'s Close button');
    if ((source.match(/closeDrawerOverFocusedNode/g) ?? []).length !== 3) found.push('closeDrawerOverFocusedNode is called from the node\'s focus and from the arrow keys only (its definition and two calls)');
    const open = between(source, 'const openDetails', 'const closeDetails');
    if (/closeDrawerOverFocusedNode/.test(open) || /onClick=\{[^}]*closeDrawerOverFocusedNode/.test(group?.attributes ?? '')) found.push('a click on a node never closes the drawer');
    // the ring's reach is the ring's: what nodeRingReachPx computes follows the radius the ring is drawn at
    const radiusOf = between(source, 'const radiusOf = (node: NetworkNode): number =>', 'const ringNode');
    if (!/selectedNode\?\.id === node\.id\s*\? NODE_RADIUS\.selected\s*: hoveredNode\?\.id === node\.id \|\| focusedNode\?\.id === node\.id\s*\? NODE_RADIUS\.hover/.test(radiusOf)) {
      found.push('a node with the keyboard focus is drawn at the hover size (NODE_RADIUS.hover), the selected one at NODE_RADIUS.selected: the sizes nodeRingReachPx reads');
    }
    let reach = null;
    try {
      reach = reachOf(source);
    } catch (error) {
      found.push(`nodeRingReachPx does not evaluate: ${error.message}`);
    }
    if (reach) {
      // Hand-written oracle: the ring of a focused node is drawn at 16 units (11 + 5), the selected one's at 18 units (12 + 6) plus 6.75 CSS px
      // (ringOffsetPx(2) = 1 + 1.25 + 4.5), and both reach 4.5 CSS px (the keyline) beyond the radius they are drawn at.
      const want = (selected, scale) => (selected ? 18 * scale + 6.75 + 4.5 : 16 * scale + 4.5);
      for (const scale of [0.207, 0.2709, 0.595, 0.78, 1, 2.34]) {
        for (const selected of [false, true]) {
          if (Math.abs(reach(selected, scale) - want(selected, scale)) > 1e-9) {
            found.push(`nodeRingReachPx(${selected}, ${scale}) is ${reach(selected, scale)}, the ring of ${selected ? 'a selected' : 'a focused'} node reaches ${want(selected, scale)} CSS px`);
          }
        }
      }
    } else if (!found.length || !found.some((f) => f.includes('nodeRingReachPx does not evaluate'))) found.push('nodeRingReachPx (the ring\'s reach in CSS px) is not found');
    return found;
  }

  it('closes the drawer when a node takes a keyboard focus that it covers, reading the geometry from the page', () => {
    assert.deepStrictEqual(gcfDrawerCoverFindings(gcf), []);
    // the oracle's own constants are the ring's (a change of the ring makes this fail: the reach must follow it)
    assert.strictEqual(FOCUS_RING_HALF_WIDTH_PX, 4.5, 'the keyline puts the ring 4.5 CSS px beyond its centre line');
    assert.strictEqual(ringOffsetPx(ACTIVE_STROKE_PX), 6.75, "the selected node's ring is 6.75 CSS px outside its halo's edge");
    assert.match(gcf, /const ringRadiusOf = \(node: NetworkNode\): number =>\s*selectedNode\?\.id === node\.id \? radiusOf\(node\) \+ 6 \+ ringOffsetPx\(ACTIVE_STROKE_PX\) \/ pxPerUnit : radiusOf\(node\) \+ 5;/, 'the ring is drawn at the radius the reach is computed for (T199 pins it too)');
    // the check runs inside the component body, after the early returns, like closeDetails (it is no hook)
    assert.ok(gcf.indexOf('const closeDrawerOverFocusedNode') > gcf.indexOf('  if (isLoading) {'), 'a plain function beside closeDetails, not a hook');
  });

  it('fails a figure whose drawer stays over the ring, closes for a click, moves the focus, closes on a bare key or measures the wrong disc (the scan itself)', () => {
    const mutated = (from, to) => {
      assert.ok(gcf.includes(from), `mutation anchor missing: ${from} (GcfNetworkGraph.tsx no longer has this shape: the test above says why)`);
      return gcfDrawerCoverFindings(gcf.replace(from, to));
    };
    const only = (findings, text) => assert.ok(findings.length === 1 && findings[0].includes(text), `expected one finding about "${text}", got ${JSON.stringify(findings)}`);
    const has = (findings, text) => assert.ok(findings.some((f) => f.includes(text)), `expected a finding about "${text}", got ${JSON.stringify(findings)}`);
    // the guard: a pointer focus closes it, nothing open is measured, no drawer is measured
    only(mutated("if (!selectedNode || !drawer || !element.matches(':focus-visible')) return;", 'if (!selectedNode || !drawer) return;'), 'keyboard one');
    only(mutated("if (!selectedNode || !drawer || !element.matches(':focus-visible')) return;", "if (!drawer || !element.matches(':focus-visible')) return;"), 'keyboard one');
    only(mutated("if (!selectedNode || !drawer || !element.matches(':focus-visible')) return;", "if (!selectedNode || !element.matches(':focus-visible')) return;"), 'keyboard one');
    only(mutated('const drawer = drawerRef.current;\n    if (!selectedNode', 'const drawer = document.getElementById(\'gcf-node-details\');\n    if (!selectedNode'), 'the ref holds');
    // the geometry: the wrong centre, a reach that ignores the selected node's halo, a box instead of the disc, the page instead of the drawer
    only(mutated('x: box.left + box.width / 2, y: box.top + box.height / 2,', 'x: box.left, y: box.top,'), 'disc around the node');
    only(mutated('nodeRingReachPx(selectedNode.id === node.id, pxPerUnit)', 'nodeRingReachPx(false, pxPerUnit)'), 'disc around the node');
    only(mutated('nodeRingReachPx(selectedNode.id === node.id, pxPerUnit)', 'nodeRingReachPx(selectedNode.id === node.id, 1)'), 'disc around the node');
    only(mutated('if (discOverlapsRect(ring, drawer.getBoundingClientRect())) closeDetails(false);', 'if (drawer.getBoundingClientRect().width > 0) closeDetails(false);'), "drawer's measured box");
    only(mutated('if (discOverlapsRect(ring, drawer.getBoundingClientRect())) closeDetails(false);', 'if (discOverlapsRect(ring, drawer.getBoundingClientRect())) closeDetails(true);'), "drawer's measured box");
    only(mutated('if (discOverlapsRect(ring, drawer.getBoundingClientRect())) closeDetails(false);', 'if (discOverlapsRect(ring, drawer.getBoundingClientRect())) setSelectedNode(null);'), "drawer's measured box");
    only(mutated("import { discOverlapsRect, GRAPH_NAVIGATION_KEYS, nextNodeId } from '../../utils/graphNavigation';", "import { GRAPH_NAVIGATION_KEYS, nextNodeId } from '../../utils/graphNavigation';\nconst discOverlapsRect = (..._args: unknown[]) => true;"), 'comes from utils/graphNavigation');
    // the call sites: a node that takes the focus, and the arrows; a bare key, a click or the opening are not
    has(mutated('                  closeDrawerOverFocusedNode(e.currentTarget, node);\n', ''), 'takes the focus checks the drawer');
    has(mutated('                  closeDrawerOverFocusedNode(e.currentTarget, node);\n', ''), 'arrow keys only');
    has(mutated("                  setRingNodeId(e.currentTarget.matches(':focus-visible') ? node.id : null);\n                  closeDrawerOverFocusedNode(e.currentTarget, node);", "                  closeDrawerOverFocusedNode(e.currentTarget, node);\n                  setRingNodeId(e.currentTarget.matches(':focus-visible') ? node.id : null);"), 'takes the focus checks the drawer');
    has(mutated('      else closeDrawerOverFocusedNode(e.currentTarget, node);\n', ''), 'finds no node to move to');
    has(mutated('      else closeDrawerOverFocusedNode(e.currentTarget, node);\n', '      closeDrawerOverFocusedNode(e.currentTarget, node);\n'), 'finds no node to move to');
    has(mutated("    if (e.currentTarget.matches(':focus-visible')) setRingNodeId(node.id);\n", "    if (e.currentTarget.matches(':focus-visible')) setRingNodeId(node.id);\n    closeDrawerOverFocusedNode(e.currentTarget, node);\n"), 'a key press alone');
    has(mutated("    if (e.currentTarget.matches(':focus-visible')) setRingNodeId(node.id);\n", "    closeDrawerOverFocusedNode(e.currentTarget, node);\n    if (e.currentTarget.matches(':focus-visible')) setRingNodeId(node.id);\n"), 'a key press alone');
    has(mutated("    openerRef.current = opener;\n    setRovingId(node.id);", "    openerRef.current = opener;\n    closeDrawerOverFocusedNode(opener as Element, node);\n    setRovingId(node.id);"), 'a click on a node never closes');
    has(mutated('onClick={(e) => openDetails(node, e.currentTarget, false)}', 'onClick={(e) => { openDetails(node, e.currentTarget, false); closeDrawerOverFocusedNode(e.currentTarget, node); }}'), 'arrow keys only');
    // the reach: a ring radius that is not the ring's, a keyline left out, a halo left out
    has(mutated('(NODE_RADIUS.hover + 5) * pxPerUnit + FOCUS_RING_HALF_WIDTH_PX', '(NODE_RADIUS.hover + 2) * pxPerUnit + FOCUS_RING_HALF_WIDTH_PX'), 'nodeRingReachPx(false');
    has(mutated('(NODE_RADIUS.hover + 5) * pxPerUnit + FOCUS_RING_HALF_WIDTH_PX', '(NODE_RADIUS.hover + 5) * pxPerUnit'), 'nodeRingReachPx(false');
    has(mutated('(NODE_RADIUS.hover + 5) * pxPerUnit + FOCUS_RING_HALF_WIDTH_PX', 'NODE_RADIUS.hover + 5 + FOCUS_RING_HALF_WIDTH_PX'), 'nodeRingReachPx(false');
    has(mutated('(NODE_RADIUS.selected + 6) * pxPerUnit + ringReachPx(ACTIVE_STROKE_PX)', '(NODE_RADIUS.selected + 6) * pxPerUnit + FOCUS_RING_HALF_WIDTH_PX'), 'nodeRingReachPx(true');
    has(mutated('(NODE_RADIUS.selected + 6) * pxPerUnit + ringReachPx(ACTIVE_STROKE_PX)', '(NODE_RADIUS.base + 6) * pxPerUnit + ringReachPx(ACTIVE_STROKE_PX)'), 'nodeRingReachPx(true');
    has(mutated('  selected\n    ? (NODE_RADIUS.selected + 6)', '  !selected\n    ? (NODE_RADIUS.selected + 6)'), 'nodeRingReachPx(');
    has(mutated('? NODE_RADIUS.hover\n', '? NODE_RADIUS.base\n'), 'hover size');
    assert.deepStrictEqual(gcfDrawerCoverFindings(gcf), [], 'the unmutated source has none');
  });
});

describe('The text of a figure that is scaled to its container is drawn at 12.33 CSS px, not 12.33 drawing units; the GCF network places its labels (T187)', () => {
  // AGENTS.md: SVG text renders at 12.33px or more. A figure drawn in a `viewBox` inside a `width="100%"` (or `w-full`) SVG shrinks
  // with the page, and a `fontSize="12.33"` written in its drawing units rendered at 10.99 px at 1280 px and 3.34 px at 390 px
  // (the GCF network, measured in T181): the guideline test read the attribute, not what the screen shows. The size of a text in
  // such a figure is `svgTextMetrics(pxPerUnit).fontSize` (utils/svgText: `12.33 / pxPerUnit` units, `pxPerUnit` the figure's
  // MEASURED scale, utils/useSvgPxPerUnit), its halo is `.halo`, and a label that is that big is placed by utils/labelPlacement.
  // This scan finds every such figure and fails a text whose size or halo is a bare number.
  const ts = createRequire(import.meta.url)('typescript');
  const read = (...parts) => fs.readFileSync(path.join(webSrcDir, ...parts), 'utf-8');
  const networkFile = 'components/network/GcfNetworkGraph.tsx';
  const network = read(...networkFile.split('/'));
  const trackFile = 'components/visualizer/GenomicTrackCanvas.tsx';
  const scatterFile = 'components/discovery/ChemicalSpaceScatter.tsx';

  /**
   * The files of `sources` (`{ file, code }`) that draw an `<svg>` with a `viewBox` that is scaled to its container (`width="100%"`,
   * or a `w-full` / `max-w-full` class: a figure of a fixed `width={n}` is drawn at its own size, scrolls instead of shrinking, and
   * is not scaled down), and the problems of the `<text>` elements of those files: a `fontSize` that is not `<metrics>.fontSize`
   * (a literal, a constant, a missing one) and, on a text with a `stroke`, a `strokeWidth` that is not `<metrics>.halo`; plus a
   * file that has no `svgTextMetrics(` call or no `useSvgPxPerUnit(` call at all, so its figure's scale is never read.
   * Returns `{ scaled: [{ file, texts }], problems: [{ file, line, why }] }`.
   */
  function scanScaledSvgText(sources) {
    const scaled = [];
    const problems = [];
    for (const { file, code } of sources) {
      const sf = ts.createSourceFile(file, code, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
      const svgs = [];
      const texts = [];
      const called = new Set();
      const visit = (node) => {
        if (ts.isCallExpression(node) && ts.isIdentifier(node.expression)) called.add(node.expression.text);
        const opening = ts.isJsxSelfClosingElement(node) || ts.isJsxOpeningElement(node) ? node : null;
        if (opening) {
          const tag = opening.tagName.getText(sf);
          if (tag === 'svg') svgs.push(opening);
          if (tag === 'text') texts.push(opening);
        }
        ts.forEachChild(node, visit);
      };
      visit(sf);
      const attribute = (opening, name) => opening.attributes.properties.find((p) => ts.isJsxAttribute(p) && p.name.getText(sf) === name);
      const initializerText = (opening, name) => attribute(opening, name)?.initializer?.getText(sf) ?? null;
      const isScaled = (svg) => {
        if (!attribute(svg, 'viewBox')) return false;
        // `width="100%"`, or (T202) `width={live ? '100%' : canvasWidth}`: the live figure's `<svg>` is scaled to its box, the export's reference instance is not
        if (/["']100%["']/.test(initializerText(svg, 'width') ?? '')) return true;
        return /(?:^|[\s"'`{])(?:w-full|max-w-full)(?=[\s"'`}])/.test(initializerText(svg, 'className') ?? '');
      };
      if (!svgs.some(isScaled)) continue;
      scaled.push({ file, texts: texts.length });
      const lineOf = (node) => sf.getLineAndCharacterOfPosition(node.getStart(sf)).line + 1;
      // `<something>.fontSize` / `<something>.halo`: a property of the metrics the figure computed from its measured scale
      const isMetric = (opening, name, property) => {
        const init = attribute(opening, name)?.initializer;
        return Boolean(init && ts.isJsxExpression(init) && init.expression && ts.isPropertyAccessExpression(init.expression) && init.expression.name.text === property);
      };
      for (const text of texts) {
        if (!isMetric(text, 'fontSize', 'fontSize')) {
          problems.push({ file, line: lineOf(text), why: `a <text> whose fontSize is ${initializerText(text, 'fontSize') ?? 'missing'}, not <metrics>.fontSize: in a scaled figure it renders at that many units times the scale, not CSS px` });
        }
        // a Tailwind size class (`text-xs`, `text-sm`, `text-[11px]`...) sets `font-size` in CSS, which beats the attribute: the metrics would be dead (T197)
        const sizeClass = /(?:^|[\s"'`{:])(text-(?:nav|caption|[23]xs|xs|sm|base|lg|[1-9]?xl|\[\d[\d.]*(?:px|rem|em|pt)\]))(?=[\s"'`}]|$)/.exec(initializerText(text, 'className') ?? '');
        if (sizeClass) {
          problems.push({ file, line: lineOf(text), why: `a <text> with the class ${sizeClass[1]}: a size class beats the fontSize attribute, so the text is not drawn at <metrics>.fontSize` });
        }
        const stroke = initializerText(text, 'stroke');
        if (stroke !== null && !/^["']none["']$/.test(stroke) && !isMetric(text, 'strokeWidth', 'halo')) {
          problems.push({ file, line: lineOf(text), why: `a <text> with a stroke whose strokeWidth is ${initializerText(text, 'strokeWidth') ?? 'missing'}, not <metrics>.halo: its halo shrinks with the figure` });
        }
      }
      if (texts.length > 0 && !called.has('svgTextMetrics')) problems.push({ file, line: 1, why: 'a scaled figure with text never calls svgTextMetrics(pxPerUnit)' });
      if (texts.length > 0 && !called.has('useSvgPxPerUnit')) problems.push({ file, line: 1, why: 'a scaled figure with text never measures its scale (useSvgPxPerUnit): an assumed scale is not the one on screen' });
    }
    return { scaled, problems };
  }

  // The scaled figures whose texts are still drawn in drawing units, each with the card that fixes it. `texts` pins the count, so a
  // text added to one of these files is noticed (a new figure must be written with the metrics, not listed here). The Track left this
  // list in T197 (it was measured at 3.9-4.3 px at 390 px): its canvas is drawn at the width of its card, scale 1, and its texts are written with the metrics.
  // The chemical-space scatter was the last entry (T201, measured 6.1-14.7 px): it is drawn the same way and the list is empty.
  const SCALED_TEXT_ALLOWED = [];

  const allSources = () =>
    getAllFiles(webSrcDir, ['.tsx'])
      .map((file) => ({ file: path.relative(webSrcDir, file).split(path.sep).join('/'), code: fs.readFileSync(file, 'utf-8') }))
      .filter((s) => !s.file.startsWith('tests/'));

  it('draws every text of a scaled figure at a size in CSS px (the metrics of its measured scale), but the ones it lists with the card that fixes them', () => {
    const sources = allSources();
    const { scaled, problems } = scanScaledSvgText(sources);
    const unlisted = problems.filter((p) => !SCALED_TEXT_ALLOWED.some((a) => a.file === p.file));
    assert.deepStrictEqual(unlisted.map((p) => `${p.file}:${p.line} ${p.why}`), [], 'write the text with svgTextMetrics(pxPerUnit) (utils/svgText), as the GCF network does');
    // the scan meets the figures that scale: if a figure is added or loses its scaling, this list says so
    assert.deepStrictEqual(scaled.map((s) => s.file).sort(), [
      'components/discovery/ChemicalSpaceScatter.tsx',
      networkFile,
      'components/visualizer/GenomicTrackCanvas.tsx',
      'components/visualizer/MiniMap.tsx',
    ]);
    for (const allowed of SCALED_TEXT_ALLOWED) {
      assert.strictEqual(scaled.find((s) => s.file === allowed.file)?.texts, allowed.texts, `${allowed.file}: the pinned count of texts that stay in drawing units (${allowed.card})`);
      assert.ok(problems.some((p) => p.file === allowed.file), `${allowed.file} still has the fault it is listed for: delete the entry when ${allowed.card} lands`);
      assert.ok(allowed.why.length > 100 && /^T\d+$/.test(allowed.card), 'say why the text may stay, and which card fixes it');
    }
    // the network itself, with its three texts, is clean
    assert.strictEqual(scaled.find((s) => s.file === networkFile).texts, 3, 'the family label, the selected id and the pointed id');
    assert.strictEqual(problems.filter((p) => p.file === networkFile).length, 0);
    // and so is the Track (T197): 13 texts (a ruler label, a tool name, the anchor-only words, a bar's class, a captain's label, a line of
    // the message, the two counts, the three titles, the island's caption and a locus tag), each written with the metrics of its figure
    assert.strictEqual(scaled.find((s) => s.file === trackFile).texts, 13);
    assert.deepStrictEqual(problems.filter((p) => p.file === trackFile), []);
    // and so is the chemical-space scatter (T201): four texts (the x ticks, the x title, the y ticks, the y title), in two sizes
    assert.strictEqual(scaled.find((s) => s.file === scatterFile).texts, 4);
    assert.deepStrictEqual(problems.filter((p) => p.file === scatterFile), []);
    assert.deepStrictEqual(SCALED_TEXT_ALLOWED, [], 'no figure is left in drawing units');
  });

  it('finds a text of a scaled figure whose size or halo is a number, and lets a fixed-size figure and a measured text be (the scan itself)', () => {
    const one = (code) => scanScaledSvgText([{ file: 'x.tsx', code }]).problems.map((p) => p.why.split(':')[0]);
    const imports = 'const m = svgTextMetrics(pxPerUnit); const s = useSvgPxPerUnit(ref);';
    // the base build's text, in a width="100%" figure, and in a w-full / max-w-full one
    assert.strictEqual(one(`${imports} const A = () => <svg width="100%" viewBox="0 0 10 10"><text fontSize="12.33">a</text></svg>;`).length, 1);
    assert.strictEqual(one(`${imports} const A = () => <svg viewBox="0 0 10 10" className="w-full max-w-lg"><text fontSize={12.33}>a</text></svg>;`).length, 1);
    assert.strictEqual(one(`${imports} const A = () => <svg viewBox="0 0 10 10" className="max-w-full"><text fontSize={FONT}>a</text></svg>;`).length, 1);
    assert.strictEqual(one(`${imports} const A = () => <svg width="100%" viewBox="0 0 10 10"><text>a</text></svg>;`).length, 1, 'no fontSize at all: the browser default');
    // a halo in units
    assert.strictEqual(one(`${imports} const A = () => <svg width="100%" viewBox="0 0 10 10"><text fontSize={m.fontSize} stroke="white" strokeWidth={3}>a</text></svg>;`).length, 1);
    assert.strictEqual(one(`${imports} const A = () => <svg width="100%" viewBox="0 0 10 10"><text fontSize={m.fontSize} stroke="white">a</text></svg>;`).length, 1, 'a stroke with no width');
    // a Tailwind size class beats the attribute, whatever its spelling: bare, in a template, with a variant, arbitrary (T197)
    const sized = (cls) => one(`${imports} const A = () => <svg width="100%" viewBox="0 0 10 10"><text fontSize={m.fontSize} className=${cls}>a</text></svg>;`);
    assert.strictEqual(sized('"font-mono text-xs fill-slate-700"').length, 1);
    assert.strictEqual(sized('{`font-mono ${INK} text-sm`}').length, 1);
    assert.strictEqual(sized('"sm:text-lg fill-white"').length, 1);
    assert.strictEqual(sized('"text-[11px]"').length, 1);
    assert.strictEqual(sized('"text-caption"').length, 1);
    assert.strictEqual(sized('"text-2xl font-bold"').length, 1);
    // a colour, an anchor or a decoration class is no size
    assert.deepStrictEqual(sized('"text-slate-700 dark:text-slate-300 text-center uppercase tracking-wider font-bold"'), []);
    assert.deepStrictEqual(sized('"text-[#ffffff] text-ellipsis text-left"'), []);
    assert.deepStrictEqual(sized('"fill-slate-700 font-mono pointer-events-none"'), []);
    // a figure that never reads its scale, or never builds the metrics
    assert.strictEqual(one('const A = () => <svg width="100%" viewBox="0 0 10 10"><text fontSize={m.fontSize}>a</text></svg>;').length, 2);
    // the right shapes
    assert.deepStrictEqual(one(`${imports} const A = () => <svg width="100%" viewBox="0 0 10 10"><text fontSize={m.fontSize} stroke="white" strokeWidth={m.halo}>a</text><text fontSize={metrics.fontSize} stroke="none">b</text></svg>;`), []);
    // a figure drawn at its own size (a numeric width, or min-w-full, which only grows), and an svg with no viewBox, are not scaled down
    assert.deepStrictEqual(one('const A = () => <svg width={500} viewBox="0 0 500 10" className="min-w-full"><text fontSize="12.33">a</text></svg>;'), []);
    assert.deepStrictEqual(one('const A = () => <svg width={size} height={size} className="overflow-visible"><text fontSize={12.33}>a</text></svg>;'), []);
    assert.deepStrictEqual(one('const A = () => <svg width="100%" height={4}><text fontSize="12.33">a</text></svg>;'), [], 'no viewBox: nothing scales');
    // a scaled figure with no text (the minimap) has nothing to judge, and no metrics to demand
    assert.deepStrictEqual(one('const A = () => <svg width="100%" viewBox="0 0 10 10"><rect /></svg>;'), []);
  });

  it('fails the GCF network when a text goes back to units: a bare fontSize, a constant, a halo in units, no metrics or no measured scale', () => {
    const mutated = (from, to) => {
      assert.ok(network.includes(from), `mutation anchor missing: ${from} (GcfNetworkGraph.tsx no longer has this shape: the test above says why)`);
      return scanScaledSvgText([{ file: networkFile, code: network.replace(from, to) }]).problems.map((p) => p.why);
    };
    const only = (findings, text) => assert.ok(findings.length === 1 && findings[0].includes(text), `expected one finding about "${text}", got ${JSON.stringify(findings)}`);
    assert.deepStrictEqual(scanScaledSvgText([{ file: networkFile, code: network }]).problems, []);
    // the three texts of the network, each put back the way the base build drew it
    const label = '                fontSize={textMetrics.fontSize}\n                fontWeight="800"';
    only(mutated(label, '                fontSize="12.33"\n                fontWeight="800"'), 'fontSize is "12.33"');
    only(mutated(label, '                fontSize={12.33}\n                fontWeight="800"'), 'fontSize is {12.33}');
    only(mutated(label, '                fontSize={FONT_SIZE}\n                fontWeight="800"'), 'fontSize is {FONT_SIZE}');
    only(mutated('strokeWidth={textMetrics.halo}\n                strokeLinejoin', 'strokeWidth={3}\n                strokeLinejoin'), 'strokeWidth is {3}');
    const idLabel = '              fontSize={textMetrics.fontSize}\n              fontWeight="800"';
    assert.ok(network.split(idLabel).length === 3, 'the two id labels share this shape');
    only(mutated(idLabel, '              fontSize="12.33"\n              fontWeight="800"'), 'fontSize is "12.33"');
    // the metrics are never computed, or the scale never measured
    assert.ok(mutated('const metrics = svgTextMetrics(scale);', 'const metrics = { fontSize: 12.33, charWidth: 7.4, lineHeight: 14.8, halo: 3, unitsPerPx: 1 };').some((w) => w.includes('never calls svgTextMetrics')));
    assert.ok(mutated('useSvgPxPerUnit(svgRef, [hasDrawing, isLoading, zoomLevel])', 'pxPerUnitFromSomewhere(svgRef)').some((w) => w.includes('never measures its scale')));
  });

  it('fails the Track when a text goes back to units, to a size class or to a size that is not the metrics\' (T197)', () => {
    const track = read(...trackFile.split('/'));
    const mutated = (from, to) => {
      assert.ok(track.includes(from), `mutation anchor missing: ${from} (GenomicTrackCanvas.tsx no longer has this shape)`);
      return scanScaledSvgText([{ file: trackFile, code: track.replace(from, to) }]).problems.map((p) => p.why);
    };
    const only = (findings, text) => assert.ok(findings.length === 1 && findings[0].includes(text), `expected one finding about "${text}", got ${JSON.stringify(findings)}`);
    assert.deepStrictEqual(scanScaledSvgText([{ file: trackFile, code: track }]).problems, []);
    // the locus tag as it was, a constant of drawing units
    only(mutated('fontSize={tagMetrics.fontSize}', 'fontSize="12.33"'), 'fontSize is "12.33"');
    // a size class back on a text beats the attribute it also has
    only(mutated('fontSize={metrics.fontSize}\n              className="fill-slate-600 dark:fill-slate-400 font-mono"', 'fontSize={metrics.fontSize}\n              className="fill-slate-600 dark:fill-slate-400 font-mono text-xs"'), 'class text-xs');
    only(mutated('className="fill-slate-700 dark:fill-slate-300 font-bold uppercase tracking-wider"', 'className="fill-slate-700 dark:fill-slate-300 font-bold text-sm uppercase tracking-wider"'), 'class text-sm');
    // a title without a size at all, or sized by a prop that is not a property of the metrics
    only(mutated('            fontSize={textMetrics.fontSize}\n            className="fill-purple-700 dark:fill-purple-300 font-bold uppercase tracking-wider"', '            className="fill-purple-700 dark:fill-purple-300 font-bold uppercase tracking-wider"'), 'fontSize is missing');
    only(mutated('fontSize={textMetrics.fontSize}\n            className="fill-cyan-700 dark:fill-cyan-400 font-bold uppercase tracking-wider"', 'fontSize={TRACK_TEXT_PX}\n            className="fill-cyan-700 dark:fill-cyan-400 font-bold uppercase tracking-wider"'), 'fontSize is {TRACK_TEXT_PX}');
    // the metrics are never computed, or the scale never measured
    // (T202: the reference instance of the export builds its metrics too, so the mutant takes every call away, the live memos and the reference ones)
    assert.ok(scanScaledSvgText([{ file: trackFile, code: track.replaceAll('svgTextMetrics(', 'fixedMetrics(') }]).problems.some((p) => p.why.includes('never calls svgTextMetrics')));
    assert.ok(mutated('useSvgPxPerUnit(svgRef, [canvasWidth])', 'pxPerUnitFromSomewhere(svgRef)').some((w) => w.includes('never measures its scale')));
  });

  it('fails the chemical-space scatter when a text goes back to units, to a size class or to a size that is not the metrics\' (T201)', () => {
    const scatter = read(...scatterFile.split('/'));
    const mutated = (from, to) => {
      assert.ok(scatter.includes(from), `mutation anchor missing: ${from} (ChemicalSpaceScatter.tsx no longer has this shape)`);
      return scanScaledSvgText([{ file: scatterFile, code: scatter.replace(from, to) }]).problems.map((p) => p.why);
    };
    const only = (findings, text) => assert.ok(findings.length === 1 && findings[0].includes(text), `expected one finding about "${text}", got ${JSON.stringify(findings)}`);
    assert.deepStrictEqual(scanScaledSvgText([{ file: scatterFile, code: scatter }]).problems, []);
    // the ticks and the titles as the base drew them, constants of drawing units
    only(mutated('fontSize={tickMetrics.fontSize}', 'fontSize="12.33"'), 'fontSize is "12.33"');
    only(mutated('fontSize={titleMetrics.fontSize}', 'fontSize="14.33"'), 'fontSize is "14.33"');
    only(mutated('fontSize={tickMetrics.fontSize}', 'fontSize={TICK_PX}'), 'fontSize is {TICK_PX}');
    // a size class beats the attribute it sits beside
    only(mutated('className="fill-slate-500 dark:fill-slate-400 font-mono select-none"', 'className="fill-slate-500 dark:fill-slate-400 font-mono select-none text-xs"'), 'class text-xs');
    only(mutated('className="font-semibold fill-slate-600 dark:fill-slate-400 select-none"', 'className="font-semibold fill-slate-600 dark:fill-slate-400 select-none text-[11px]"'), 'class text-[11px]');
    // a title with no size at all
    only(mutated('            fontSize={titleMetrics.fontSize}\n            className="font-semibold fill-slate-600 dark:fill-slate-400 select-none"', '            className="font-semibold fill-slate-600 dark:fill-slate-400 select-none"'), 'fontSize is missing');
    // the metrics are never computed, or the scale never measured
    assert.ok(scanScaledSvgText([{ file: scatterFile, code: scatter.replaceAll('svgTextMetrics(', 'fixedMetrics(') }]).problems.some((p) => p.why.includes('never calls svgTextMetrics')));
    assert.ok(mutated('useSvgPxPerUnit(svgRef, [hasPlot, canvas.width, canvas.height])', 'pxPerUnitFromSomewhere(svgRef)').some((w) => w.includes('never measures its scale')));
  });

  it('draws the chemical-space scatter at the width of its card, with the texts placed from their sizes, and takes the ring\'s room from the biggest point (T201)', () => {
    const scatter = read(...scatterFile.split('/'));
    // the canvas is the SVG box's width (measured in a layout effect, again when the SVG mounts), rounded down, at a height that is a px
    // attribute equal to the viewBox's: scale exactly 1, and the scale is measured anyway
    assert.match(scatter, /const svgBoxWidth = useElementWidth\(svgRef, \[hasPlot\]\);/);
    assert.match(scatter, /const canvas = scatterCanvasFor\(svgBoxWidth\);/);
    assert.match(scatter, /const pxPerUnit = useSvgPxPerUnit\(svgRef, \[hasPlot, canvas\.width, canvas\.height\]\);/);
    assert.match(scatter, /height=\{canvas\.height\}\s+viewBox=\{`0 0 \$\{canvas\.width\} \$\{canvas\.height\}`\}/, 'the height attribute is the viewBox\'s: the box\'s width is what fills it');
    assert.match(scatter, /className=\{live \? 'w-full max-w-lg overflow-visible' : 'overflow-visible'\}/, 'the live box is still the card\'s width up to 512 px (the export\'s reference instance is drawn at its own width, T202)');
    // the hooks are above the early return of the empty state (rules of hooks), the geometry below it
    const early = scatter.indexOf('if (!hasPlot) {');
    for (const hook of ['useElementWidth(svgRef', 'useSvgPxPerUnit(svgRef', 'svgTextMetrics(pxPerUnit']) {
      assert.ok(scatter.indexOf(hook) > 0 && scatter.indexOf(hook) < early, `${hook} is called before the early return`);
    }
    assert.ok(scatter.indexOf('scatterPlotArea(') > early, 'the plot area is computed once there is a plot');
    // the base's fixed 500 x 280 canvas, its padding and its hand-placed offsets are gone: the margins and the texts come from the helper
    assert.doesNotMatch(scatter, /const width = 500|const height = 280|\bpadding\b|height - 5\b|-height \/ 2|y=\{14\}|padding\.left - 8|\+ 16\b/, 'the base build\'s margins and offsets, in drawing units, are gone');
    // (T202: one function places the plot for a canvas and a pair of text sizes, the live figure's and the export's reference one)
    assert.match(scatter, /const area = scatterPlotArea\(cvs, tick, title, POINT_RING_REACH\);/);
    assert.match(scatter, /texts: placeScatterTexts\(\s*cvs,\s*area,\s*tick,\s*title,/);
    assert.match(scatter, /const frame = frameAt\(canvas, tickMetrics, titleMetrics\);/);
    assert.match(scatter, /\{texts\.xTicks\.map\(/);
    assert.match(scatter, /\{texts\.xTitle && \(/);
    assert.match(scatter, /\{texts\.yTicks\.map\(/);
    assert.match(scatter, /\{texts\.yTitle && \(/);
    assert.match(scatter, /transform="rotate\(-90\)"/);
    // a title is 14.33 px: the bottom of the 14.33-15.33 px band AGENTS.md gives axis titles, as the base declared it; the ticks are the 12.33 px floor
    assert.match(scatter, /const TITLE_PX = 14\.33;/);
    assert.match(scatter, /svgTextMetrics\(pxPerUnit, TITLE_PX\)/);
    assert.match(scatter, /const tickMetrics = useMemo\(\(\) => svgTextMetrics\(pxPerUnit\), \[pxPerUnit\]\);/, 'ticks: the 12.33 px default');
    // what had no room is countable on the SVG
    assert.match(scatter, /data-left-out-texts=\{leftOutTexts\}/);
    assert.match(scatter, /const leftOutTexts = texts\.xTicksLeftOut \+ \(texts\.xTitle \? 0 : 1\) \+ \(texts\.yTitle \? 0 : 1\);/);
    // the plot's top and right margins hold the focus ring of the biggest point: radius 5 + min(5, score x 6) = 10 at most, grown by FOCUS_SCALE,
    // the 5 px the ring is drawn outside it (onFocus) and half the ring's widest stroke (T200: its halo); the formulas are the point's own
    assert.match(scatter, /const MAX_POINT_RADIUS = 5 \+ 5;/);
    assert.match(scatter, /hasMapScore \? 5 \+ Math\.min\(5, mapScore \* 6\) : 5/, 'the biggest point is 10 px, as MAX_POINT_RADIUS says');
    assert.match(scatter, /const POINT_RING_REACH = MAX_POINT_RADIUS \* FOCUS_SCALE \+ 5 \+ FOCUS_RING_HALF_WIDTH_PX;/, 'the ring\'s reach is to the outer edge of its halo (T200)');
    assert.match(scatter, /r: r \* FOCUS_SCALE \+ 5 \}/, 'the ring is drawn 5 px outside the grown point');
    // the helper: pure, no React, no DOM
    const helper = read('utils', 'scatterLayout.ts');
    assert.doesNotMatch(helper, /from 'react'|document\.|window\.|getBoundingClientRect|getScreenCTM/);
    assert.match(helper, /export const SCATTER_MAX_WIDTH = 512;/);
    assert.match(helper, /export const SCATTER_MIN_HEIGHT = 190;/);
    // useElementWidth takes the dependencies that mount the element (the scatter has no SVG while no point can be plotted)
    assert.match(read('utils', 'useElementWidth.ts'), /deps: DependencyList = \[\]\): number \| null/);
    assert.match(read('utils', 'useElementWidth.ts'), /\}, \[ref, \.\.\.deps\]\);/);
  });

  // ---- the labels' placement in the GCF network -----------------------------------------------------------------------------

  it('places the network\'s labels with utils/labelPlacement: no hand offset, boxes from the helper, resting labels apart from the active ones', () => {
    assert.doesNotMatch(network, /selectedNode\.y - 18|labelNode\.y - 16|\blabelX\b|\blabelY\b|\bstemX1\b|\blabelWidth\b/, 'the label offsets of the base build (in drawing units, under the node\'s halo) are gone');
    // the resting layout: family labels, from the measured scale, the zoom, the filters and the layout, and from nothing the pointer changes
    // (T202: the placement is a function of a scale, `layoutLabelsAt`: the live figure's measured scale, memoised, and the export's reference one)
    const memo = network.slice(network.indexOf('const layoutLabelsAt = (scale: number)'), network.indexOf('  // A panel opened by the keyboard takes the focus (T215)'));
    assert.match(memo, /svgTextMetrics\(scale\)/);
    assert.match(memo, /const labelLayout = useMemo\(\(\) => layoutLabelsAt\(pxPerUnit\), \[pxPerUnit, zoomLevel, filteredNodes, visibleClusters\]\);/, 'the layout depends on the scale, the zoom, the filters and the layout (clusters follow it), never on hover, focus or selection');
    assert.doesNotMatch(memo, /hoveredNode|focusedNode|selectedNode|activeGcfId|force/, 'a resting label is never forced and never follows the pointer: the labels do not move when it does');
    assert.match(memo, /anchor: \{ x: c\.cx, y: c\.cy, r: c\.haloR \}/, 'a family label names the family\'s circle');
    assert.match(memo, /discs: nodeDiscs,\s*soft: halos,/, 'it keeps clear of every node and, if it can be had, of the other families\' circles');
    assert.match(memo, /nodeDiscs: Disc\[\] = filteredNodes\.map\(\(n\) => \(\{ x: n\.x, y: n\.y, r: NODE_OBSTACLE_RADIUS \+ px \}\)\)/);
    // the labels of what the person points at: placed after the resting ones, around the node's halo and ring, and forced
    const active = network.slice(network.indexOf('const activeRequests'), network.indexOf('const centreOf'));
    assert.strictEqual((active.match(/force: true,/g) ?? []).length, 3, 'the selected id, the pointed id and the active family\'s label must read');
    assert.match(active, /boxes: \[\.\.\.familyLabelBoxes\.values\(\)\]\.filter\(\(box\): box is Rect => box !== null\)/, 'they keep clear of the resting labels');
    assert.match(active, /NODE_RADIUS\.selected \+ 6 \+ ringReachPx\(ACTIVE_STROKE_PX\) \* unitsPerPx/, 'the selected node\'s anchor is its halo (r + 6) and its keyboard focus ring, to the outer edge of the ring\'s halo (T200)');
    assert.match(active, /NODE_RADIUS\.hover \+ 5 \+ FOCUS_RING_HALF_WIDTH_PX \* unitsPerPx/, 'the pointed node\'s anchor is its hover radius and the ring drawn at r + 5, as wide as its halo (T200)');
    assert.match(active, /reach: ACTIVE_LABEL_REACH/);
    assert.match(network, /const ACTIVE_LABEL_REACH = \[0, 1, 2, 3\] as const;/);
    // the texts are drawn at the centre of the boxes the helper gave
    assert.strictEqual((network.match(/x=\{at\.x\}|x=\{centreOf\(\w+\)\.x\}/g) ?? []).length, 3, 'three texts, three boxes');
    // the radii the placement keeps clear of are the radii the nodes are drawn with
    assert.match(network, /const NODE_RADIUS = \{ base: 8, family: 10, hover: 11, selected: 12 \} as const;/);
    assert.match(network, /const NODE_OBSTACLE_RADIUS = NODE_RADIUS\.family \+ 4;/, 'the largest a node is drawn while not selected: the family radius and the glow (r + 4)');
    assert.match(network, /r=\{r \+ 4\}/, 'the active-family glow of a node is still r + 4');
    assert.match(network, /\? NODE_RADIUS\.selected\s*:\s*hoveredNode\?\.id === node\.id \|\| focusedNode\?\.id === node\.id\s*\?\s*NODE_RADIUS\.hover\s*:\s*activeGcfId && activeGcfId === node\.gcf_id\s*\?\s*NODE_RADIUS\.family\s*:\s*NODE_RADIUS\.base/, 'radiusOf: the one place a node\'s radius is read from its state (the node and its ring)');
    assert.match(network, /const r = radiusOf\(node\);/, 'the node is drawn with it');
  });

  it('says how many family labels are left out for lack of room, in a dual-theme note, instead of crowding them in', () => {
    assert.match(network, /const familiesInView = visibleClusters\.filter\(\(c\) => distanceToRect\(labelBounds, c\.cx, c\.cy\) < c\.haloR\);/, 'only the families in the visible window are counted: zoomed in, most are off screen');
    assert.match(network, /const leftOutFamilies = familiesInView\.filter\(\(c\) => !familyLabelBoxes\.get\(c\.gcf_id\)\);/);
    const note = findOpeningTags(network, 'p').find((p) => /id="gcf-left-out-labels"/.test(p.attributes));
    assert.ok(note, 'the note exists');
    assert.match(note.attributes, /bg-white\/95 dark:bg-dark-900\/95/);
    assert.match(note.attributes, /text-slate-700 dark:text-slate-300/);
    assert.match(note.attributes, /border-slate-300 dark:border-slate-700/);
    assert.match(network, /left out for lack of room at this size\. Zoom in, point at\s+a family, or use the list below the graph to read/);
    assert.match(network, /\{leftOutFamilies\.length > 0 && \(\s*<p\s+id="gcf-left-out-labels"/, 'shown only when a label was left out');
    // both notices of the canvas share one stack, so they never cover each other
    assert.match(network, /\(allEdges\.length === 0 \|\| leftOutFamilies\.length > 0\) && \(\s*<div className="absolute bottom-4 left-4 right-4 sm:right-auto z-10 max-w-md flex flex-col gap-2">/);
    // a family has its name in the list, whatever the figure draws: the list is the way to every family and node
    assert.match(network, /\{gcfId\} \(\{members\.length\} member/);
  });

  it('reads the figure\'s scale before the browser paints, so no frame is drawn at the wrong text size', () => {
    const hook = read('utils', 'useSvgPxPerUnit.ts');
    assert.match(hook, /import \{ useLayoutEffect, useState \} from 'react';/);
    assert.match(hook, /useLayoutEffect\(\(\) => \{/);
    assert.doesNotMatch(hook, /\buseEffect\b/);
    assert.match(network, /const pxPerUnit = useSvgPxPerUnit\(svgRef, \[hasDrawing, isLoading, zoomLevel\]\);/);
  });
});

describe("The genomic track's canvas is as wide as its card, so a unit is a CSS px and no text shrinks; what does not fit is wrapped or left out, never drawn over (T197)", () => {
  // The Track was always 980 units drawn in a `width="100%"` SVG: below 980 px of card every text shrank with the figure, 12.33-13.33 px at 1280,
  // 11.45-12.38 at 1024, 8.4-9.1 at 768, 3.95-4.27 at 390 and 3.07-3.32 at 320 (measured in T193, 27 texts). Now the viewBox is as wide as the
  // card (utils/trackLayout `canvasWidthFor`, measured by `useElementWidth`), so the drawing is at scale 1, a unit is a CSS px, the helpers that
  // place its texts keep working in the sizes the texts are drawn at, and the rows stack with the room the wrapped titles and message need
  // (`trackRows`). The sizes still go through `svgTextMetrics(pxPerUnit)`, so the T187 scan (above) holds the Track to the rule too.
  const read = (...parts) => fs.readFileSync(path.join(webSrcDir, ...parts), 'utf-8');
  const track = read('components', 'visualizer', 'GenomicTrackCanvas.tsx');
  const hook = read('utils', 'useElementWidth.ts');
  const layout = read('utils', 'trackLayout.ts');

  function canvasFindings(source) {
    const found = [];
    const code = source.replace(/^\s*\/\/.*$/gm, '');
    const need = (re, why) => {
      if (!re.test(code)) found.push(why);
    };
    // (1) the width of the canvas comes from the card's box, never a constant
    need(/const svgBoxWidth = useElementWidth\(svgRef\);\s*const canvasWidth = canvasWidthFor\(svgBoxWidth\);/, 'the canvas is as wide as the SVG\'s box (useElementWidth + canvasWidthFor), up to 980');
    if (/const canvasWidth = 980;|canvasWidth=\{980\}|canvasWidth: 980/.test(code)) found.push('no 980 typed into the canvas: it is as wide as its card');
    need(/const pxPerUnit = useSvgPxPerUnit\(svgRef, \[canvasWidth\]\);/, 'the scale is measured again when the viewBox changes (a ResizeObserver sees the box, not the viewBox)');
    need(/<svg\s+ref=\{live \? svgRef : reference\.svgRef\}\s+width=\{live \? '100%' : canvasWidth\}\s+height=\{totalSvgHeight\}\s+viewBox=\{`0 0 \$\{canvasWidth\} \$\{totalSvgHeight\}`\}/, 'the SVG is width 100% (the export\'s reference instance canvasWidth px: scale 1), as high as its viewBox, and its viewBox is canvasWidth wide (so the height decides the scale: 1)');
    need(/<MiniMap[\s\S]*?width=\{canvasWidth\}/, 'the minimap is drawn over the same width');
    // (2) the sizes of the texts: two faces, from the measured scale, memoised so the memoised children keep their props
    need(/const textMetrics = useMemo\(\(\) => svgTextMetrics\(pxPerUnit, TRACK_TEXT_PX\), \[pxPerUnit\]\);/, 'the 13.33 px face is svgTextMetrics(pxPerUnit, TRACK_TEXT_PX), memoised');
    need(/const tagMetrics = useMemo\(\(\) => svgTextMetrics\(pxPerUnit\), \[pxPerUnit\]\);/, 'the 12.33 px face of a locus tag is svgTextMetrics(pxPerUnit), memoised');
    need(/const TRACK_TEXT_PX = 12 \+ 4 \/ 3;/, 'TRACK_TEXT_PX is --fs-xs, calc(12px + 1pt)');
    if (/fontSize="|fontSize=\{\d|MONO_CHAR_WIDTH|LOCUS_TAG_FONT_SIZE/.test(code)) found.push('no size typed in a <text>: every one is <metrics>.fontSize');
    // (3) the rows are stacked by trackRows from what the texts need
    need(/const \{ rulerY, consensusTrackY, captainTrackY, toolTrackStartY, totalHeight: totalSvgHeight \} = trackRows\(\s*\{\s*titleLines: \[titleLines\[0\]\.length, titleLines\[1\]\.length, titleLines\[2\]\.length\],\s*messageLines: messageLines\.length \+ detailLines\.length,\s*zoomedIn: isZoomedIn,\s*toolRows: uniqueTools\.length,\s*\},\s*toolRowHeight\s*\);/, 'the rows come from trackRows over the lines of the titles and the message');
    if (/const (rulerY|consensusTrackY|captainTrackY|toolTrackStartY) = \d|isZoomedIn \? 195|isZoomedIn \? 272/.test(code)) found.push('no row typed in the component: trackRows owns them');
    // (4) the titles: wrapped to the canvas by the estimate of their face, last line fixed, one <text> a line
    need(/const titleChar = TITLE_CHAR_EM \* textMetrics\.fontSize;\s*const room = canvasWidth - TITLE_X - TITLE_MARGIN;/, 'a title is wrapped inside the canvas less its margins, by the estimate TITLE_CHAR_EM of its face');
    for (const [k, y] of [[0, 'consensusTrackY - TRACK1_TITLE_OFFSET'], [1, 'captainTrackY - 14'], [2, 'toolTrackStartY - 14']]) {
      if (!code.includes(`{titleLines[${k}].map((line, k) => (`)) found.push(`title ${k + 1} is drawn a line to a <text>`);
      if (!code.includes(`y={${y} - (titleLines[${k}].length - 1 - k) * TRACK_LINE}`)) found.push(`the last line of title ${k + 1} stays ${y.replace(/Y.*/, 'Y')} where the one line was, the others a line higher each`);
    }
    need(/wrapLines\('Track 1: Consolidated Consensus Architecture', room, titleChar\),\s*wrapLines\(`Track 2: \$\{CAPTAIN_LABEL\}`, room, titleChar\),\s*wrapLines\(`Track 3: Individual Tool Evidence \(\$\{uniqueTools\.length\} tools\)`, room, titleChar\)/, 'the three titles are the words they always were');
    // (5) Track 2's message: from one function, wrapped, a line to a <text>
    need(/function captainMessage\(/, 'what Track 2 says in place of markers comes from captainMessage');
    need(/const messageLines = captainWords\.message \? wrapLines\(captainWords\.message, messageRoom, textMetrics\.charWidth\) : \[\];/, 'the message is wrapped to the canvas');
    need(/const detailLines = captainWords\.message && captainWords\.detail \? wrapLines\(captainWords\.detail, messageRoom, textMetrics\.charWidth\) : \[\];/, 'and so is its second sentence');
    need(/\{\[\.\.\.messageLines, \.\.\.detailLines\]\.map\(\(line, k\) => \(\s*<text\s+key=\{`message-\$\{k\}`\}\s+x=\{canvasWidth \/ 2\}\s+y=\{trackY \+ 4 \+ k \* TRACK_LINE\}/, 'each line of the message is centred and a TRACK_LINE under the one before');
    // (6) the counts of the captains out of view, and the island's caption in two wordings
    need(/const counterBoxes = placeEdgeCounters\(/, 'the counts of the captains out of view are placed by placeEdgeCounters');
    need(/const COUNTER_MARGIN = 12;\s*const COUNTER_CLEARANCE = 2;/, 'a count is drawn 12 from its edge, where it always was, and keeps 2 px from a marker or a label (not more: a count beside a marker 7-10 px away stays)');
    need(/x=\{counterBoxes\[0\]\.x1\}\s+y=\{counterY\(counterBoxes\[0\]\.row\)\}/, 'the left count is drawn from its box');
    need(/x=\{counterBoxes\[1\]\.x2\}\s+y=\{counterY\(counterBoxes\[1\]\.row\)\}/, 'the right count is drawn from its box');
    need(/\{lower > 0 && counterBoxes\[0\] && \(/, 'a count with no box is not drawn');
    need(/\{higher > 0 && counterBoxes\[1\] && \(/, 'a count with no box is not drawn');
    need(/\[`CASSIS Co-regulated Island \[\$\{islandSize\}\]`, `CASSIS island \[\$\{islandSize\}\]`\]/, 'the island\'s caption has a full and a short wording');
    // (7) the default view follows the canvas's width until the person moves it
    need(/const standardRef = useRef\(\{ id: bgc\.consolidated_id, start: standardStart, end: standardEnd \}\);\s*useLayoutEffect\(\(\) => \{\s*const previous = standardRef\.current;\s*standardRef\.current = \{ id: bgc\.consolidated_id, start: standardStart, end: standardEnd \};\s*setViewport\(\(view\) =>\s*previous\.id !== bgc\.consolidated_id \|\| \(view\.start === previous\.start && view\.end === previous\.end\)\s*\? \{ start: standardStart, end: standardEnd \}\s*: view\s*\);\s*\}, \[bgc\.consolidated_id, standardStart, standardEnd\]\);/, 'the view follows the default one when the canvas changes width, until the person moves it away, in a layout effect (no frame with the wrong view)');
    // (8) every text is placed with the advance of its own face
    need(/placeLocusTag\(tagBodyOf\(shape, xLeft, xRight\), naturalTextWidth, tagArea, isSel \|\| isHov\)/, 'the locus tag is still placed from the room of its arrow');
    return found;
  }

  it('draws the canvas as wide as its card, sizes every text with the metrics of its scale, and stacks the rows from what the texts need', () => {
    assert.deepStrictEqual(canvasFindings(track), []);
  });

  it('reads the card\'s width before the browser paints and keeps it current, and holds the limits and the line pitch in one place', () => {
    assert.match(hook, /import \{ useLayoutEffect, useState \} from 'react';/);
    assert.match(hook, /useLayoutEffect\(\(\) => \{/);
    assert.doesNotMatch(hook, /\buseEffect\b/, 'a layout effect: no frame is drawn at the width of another');
    assert.match(hook, /element\.getBoundingClientRect\(\)\.width/, 'the layout width (fractional), not the rounded clientWidth');
    assert.match(hook, /new ResizeObserver\(measure\)/);
    assert.match(hook, /if \(measured > 0\) setWidth\(measured\);/, 'a hidden card (width 0) keeps the last reading');
    assert.match(layout, /export const CANVAS_MAX_WIDTH = 980;/);
    assert.match(layout, /export const CANVAS_MIN_WIDTH = 160;/);
    assert.match(layout, /export const TRACK_LINE = 17;/);
    assert.match(layout, /Math\.max\(min, Math\.min\(max, Math\.floor\(boxWidth\)\)\)/, 'rounded DOWN: the drawing then fills the box and its height decides the scale');
    // the SVG's box does not depend on its drawing, so the width read from it cannot feed back
    assert.match(track, /<svg\s+ref=\{live \? svgRef : reference\.svgRef\}\s+width=\{live \? '100%' : canvasWidth\}/);
    // the pixel scale is 1 only because of the pair above: the sizes of the texts still follow what the browser reports
    assert.match(read('utils', 'svgText.ts'), /fontSize: font \* unitsPerPx,/);
  });

  it('fails the track when the canvas goes back to 980 units, a text to a constant or a size class, or a row to a typed number (the scan itself)', () => {
    const mutated = (from, to) => {
      assert.ok(track.includes(from), `mutation anchor missing: ${from} (GenomicTrackCanvas.tsx no longer has this shape: the test above says why)`);
      return canvasFindings(track.replace(from, to));
    };
    const only = (findings, text) => assert.ok(findings.length === 1 && findings[0].includes(text), `expected one finding about "${text}", got ${JSON.stringify(findings)}`);
    const some = (findings, text) => assert.ok(findings.some((f) => f.includes(text)), `expected a finding about "${text}", got ${JSON.stringify(findings)}`);
    some(mutated('const canvasWidth = canvasWidthFor(svgBoxWidth);', 'const canvasWidth = 980;'), 'as wide as the SVG');
    some(mutated('const canvasWidth = canvasWidthFor(svgBoxWidth);', 'const canvasWidth = 980;'), 'no 980 typed');
    only(mutated('const svgBoxWidth = useElementWidth(svgRef);\n  const canvasWidth', 'const svgBoxWidth = null;\n  const canvasWidth'), 'as wide as the SVG');
    only(mutated('useSvgPxPerUnit(svgRef, [canvasWidth])', 'useSvgPxPerUnit(svgRef)'), 'measured again');
    only(mutated('viewBox={`0 0 ${canvasWidth} ${totalSvgHeight}`}', 'viewBox={`0 0 980 ${totalSvgHeight}`}'), 'viewBox is canvasWidth wide');
    only(mutated('svgTextMetrics(pxPerUnit, TRACK_TEXT_PX), [pxPerUnit]', 'svgTextMetrics(1, TRACK_TEXT_PX), [pxPerUnit]'), '13.33 px face');
    only(mutated('const TRACK_TEXT_PX = 12 + 4 / 3;', 'const TRACK_TEXT_PX = 13.33;'), 'TRACK_TEXT_PX is --fs-xs');
    only(mutated('fontSize={tagMetrics.fontSize}', 'fontSize="12.33"'), 'no size typed');
    only(mutated('const messageLines = captainWords.message ? wrapLines(captainWords.message, messageRoom, textMetrics.charWidth) : [];', 'const messageLines = captainWords.message ? [captainWords.message] : [];'), 'message is wrapped');
    only(mutated('y={trackY + 4 + k * TRACK_LINE}', 'y={trackY + 4}'), 'a TRACK_LINE under');
    only(mutated('const counterBoxes = placeEdgeCounters(', 'const counterBoxes = placeEdgeCountersOld('), 'placeEdgeCounters');
    only(mutated('{lower > 0 && counterBoxes[0] && (', '{lower > 0 && ('), 'a count with no box');
    only(mutated('`CASSIS island [${islandSize}]`', '`CASSIS [${islandSize}]`'), 'full and a short wording');
    only(mutated('y={toolTrackStartY - 14 - (titleLines[2].length - 1 - k) * TRACK_LINE}', 'y={toolTrackStartY - 14}'), 'last line of title 3');
    only(mutated('{titleLines[1].map((line, k) => (', '{[titleLines[1][0]].map((line, k) => ('), 'title 2 is drawn a line to a <text>');
    only(mutated('messageLines: messageLines.length + detailLines.length,', 'messageLines: 0,'), 'rows come from trackRows');
    some(mutated('const { rulerY, consensusTrackY, captainTrackY, toolTrackStartY, totalHeight: totalSvgHeight } = trackRows(', 'const rulerY = 32;\n  const { consensusTrackY, captainTrackY, toolTrackStartY, totalHeight: totalSvgHeight } = trackRows('), 'no row typed');
    only(mutated('previous.id !== bgc.consolidated_id || (view.start === previous.start && view.end === previous.end)', 'true'), 'follows the default');
    only(mutated('useLayoutEffect(() => {\n    const previous = standardRef.current;', 'useEffect(() => {\n    const previous = standardRef.current;'), 'follows the default');
    only(mutated('const titleChar = TITLE_CHAR_EM * textMetrics.fontSize;', 'const titleChar = textMetrics.charWidth;'), 'wrapped inside the canvas');
  });
});

describe('A Bypassed cluster says why it has no structure, from what the Chemical Structure step recorded and what the Chemical Structure guide says (T188)', () => {
  // The Chemical Structure step records a cluster whose route runs no structure engine as tier "Bypassed" (T233: the derived alias of its structure route;
  // before it, the Tractability Gate's decision), with the class and `metadata.reason`. The BGC page's Chemical Structure tab said "bypassed" and never why. The note is worded from those recorded values and
  // from the Chemical Structure guide's section 2.1 (quoted word for word, labelled as the guide's), never from what the page could guess (T125).
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
  const repoRoot = path.resolve(webDir, '..');
  const guideSource = fs.readFileSync(path.join(repoRoot, 'docs', 'chemical_structure.md'), 'utf-8');
  const producerSource = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'chemical_structure.py'), 'utf-8');
  const notice = read('components/common/BypassedNotice.tsx');
  const viewer = read('components/structure/ChemicalStructureViewer.tsx');
  const page = read('pages/VisualizerPage.tsx');
  const REASON = 'Class does not follow collinear assembly-line logic';
  const bypassed = (consensus_class, metadata = { reason: REASON }) => ({
    bgc_id: 'B', consensus_class, tractability_tier: 'Bypassed', status: 'Bypassed - Non-tractable assembly line', a_domains: [], predicted_monomer_sequence: [], metadata,
  });

  // The words of the note, the viewer and where the note is drawn: one place, only for the Bypassed tier, dual-theme, a note.
  function pageFindings({ noticeSource, viewerSource, otherSources }) {
    const found = [];
    if (!/role="note"/.test(noticeSource)) found.push('the note must be role="note"');
    for (const pair of ['border-amber-700 dark:border-amber-500', 'bg-amber-50 dark:bg-amber-950/30', 'text-amber-900 dark:text-amber-200']) {
      if (!noticeSource.includes(pair)) found.push(`the note must carry the dual-theme pair ${pair}`);
    }
    if (!/<Info className="[^"]*" aria-hidden="true" \/>/.test(noticeSource)) found.push('the icon must be aria-hidden');
    if (!/\btext-xs\b/.test(noticeSource) || /\btext-(caption|nav)\b/.test(noticeSource)) found.push('the note text is text-xs (13.33 px), not smaller');
    if (/<button|<a\b|onClick/.test(noticeSource)) found.push('the note is not a control');
    if (!/\{note\.documented && \(/.test(noticeSource)) found.push("the guide's sentence is drawn only for a class the guide explains");
    if (!/note\.recordedReason\s*\?\s*`Reason recorded by the Chemical Structure step: \$\{note\.recordedReason\.replace\(/.test(noticeSource)) found.push('the reason is the record\'s metadata.reason, with its provenance named');
    if (!noticeSource.includes("'The Chemical Structure step recorded no reason for it.'")) found.push('a record with no reason says so, it does not invent one');
    if (/does not follow collinear|Non-tractable/.test(noticeSource)) found.push('the note must not hard-code what the Chemical Structure step recorded');
    if (!/Chemical Structure guide, section 2\.1 \(\{note\.documented\.subject\}\)/.test(noticeSource)) found.push("the guide's sentence is labelled as the guide's, with its section");
    if (!/const bypass = bypassNote\(prediction\);/.test(viewerSource)) found.push('the viewer reads the note from the prediction it shows');
    if (!/\{bypass && \(\s*<div className="pt-4">\s*<BypassedNotice note=\{bypass\} \/>\s*<\/div>\s*\)\}/.test(viewerSource)) found.push('the note is drawn only while bypassNote() gives one (the Bypassed tier)');
    if (!viewerSource.includes('{noEngine?.canvas ?? CANVAS_EMPTY}') || !viewerSource.includes('const noEngine = noEngineWords(prediction);')) found.push('the empty canvas says why only for a record no structure engine ran for (in its route\'s word, T244), as one text node');
    // T244: the note's first line is the helper's (the route's word, or the sentence alone for an older report); the component spells no
    // route sentence and no route word, and says "bypassed" only in the older report's branches.
    if (!/<p className="font-semibold">\{note\.heading\}<\/p>/.test(noticeSource)) found.push('the note opens with note.heading, worded by utils/bypassReason.ts');
    if (/the Chemical Structure step did not predict|runs no structure engine|Homology analog|Class only|Needs review|Skipped/.test(noticeSource.replace(/\/\*[\s\S]*?\*\//g, ''))) found.push('the note spells a route sentence or a route word of its own: it comes from the helper');
    const routedBranch = noticeSource.match(/\{note\.route !== null \? \(([\s\S]*?)\) : note\.iterativePks\.length > 0 \? \(/)?.[1] ?? '';
    if (!routedBranch) found.push('the note asks for the route first: a record that carries one is worded apart from an older report');
    else if (/bypass|Tractability Gate/i.test(routedBranch)) found.push('a record that carries its route says "bypassed" or names the Tractability Gate: only an older report does');
    const noRecord = viewerSource.match(/No Chemical Structure Prediction Available[\s\S]*?<\/p>/)?.[0] ?? '';
    if (!noRecord || /bypass/i.test(noRecord)) found.push('a BGC with no Chemical Structure record is not "bypassed": the Chemical Structure step records every bypassed cluster');
    // One place, not two: the page and every other file leave the note and its helper alone.
    for (const [name, source] of Object.entries(otherSources)) {
      if (/<BypassedNotice\b|\bbypassNote\(/.test(source)) found.push(`${name} draws the bypass note too: it belongs to ChemicalStructureViewer only`);
    }
    return found;
  }
  const otherTsx = () => Object.fromEntries(
    getAllFiles(webSrcDir, ['.tsx'])
      .map((file) => [path.relative(webSrcDir, file), fs.readFileSync(file, 'utf-8')])
      .filter(([name]) => name !== 'components/structure/ChemicalStructureViewer.tsx' && name !== 'components/common/BypassedNotice.tsx'),
  );

  // What the quoted sentences rest on: section 2.1 of the guide has them word for word, and the classes they explain are routed to no engine.
  const mappingSource = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'routing_mapping.py'), 'utf-8');
  function groundsFindings(guide, producer, mapping = mappingSource) {
    const found = [];
    const section = guide.slice(guide.indexOf('### 2.1'), guide.indexOf('### 2.2')).replaceAll('**', '');
    if (!section) return ['docs/chemical_structure.md has no section 2.1 before 2.2'];
    for (const reason of new Set(Object.values(DOCUMENTED_BYPASS_REASONS))) {
      if (!section.includes(reason.subject)) found.push(`section 2.1 has no "${reason.subject}"`);
      if (!section.includes(reason.quote)) found.push(`section 2.1 no longer says: ${reason.quote}`);
    }
    // The classes the guide explains (a terpene synthase, a tailoring/indole core, an HR-PKS, an NR-PKS) are routed to a route that runs no
    // engine in the approved mapping: the page may explain a bypass for them (the gate's old Tier A class set is gone, T233).
    for (const name of ['TERPENE_SYNTHASE', 'INDOLE_DMATS', 'PKS_HR', 'PKS_NR']) {
      const row = mapping.match(new RegExp(`CanonicalClass\\('CC-\\d+', '${name}', (?:True|False), '([A-Z_]+)'`));
      if (!row) found.push(`${name} not found in routing_mapping.py`);
      else if (row[1].startsWith('A_')) found.push(`${name} is routed to an engine (${row[1]}): it is not bypassed, so the page must not explain a bypass for it`);
    }
    // The Bypassed record's metadata comes from the route (T233; T204's keys derived from the route evidence): the reason in the route's
    // words, or the reason, the rule and the evidence of an iterative PKS core.
    const record = producer.match(/    def _bypassed_record\([\s\S]*?\n(?=    def )/)?.[0] ?? '';
    if (!record) return [...found, '_bypassed_record not found in chemical_structure.py'];
    if (!/tractability_tier=tractability_tier_for\([^)]*\),\s*status=TractabilityGate\.STATUS_BYPASSED,\s*a_domains=list\(domains\),[\s\S]*?metadata=metadata,/.test(record)) {
      found.push('The Chemical Structure step no longer records a Bypassed prediction with metadata.reason as the page reads it');
    }
    if (!/REASON_ITERATIVE_PKS = \(\s*"A tool's class names an iterative PKS \(HR-PKS, NR-PKS or PR-PKS\), which has no collinear domain order"\s*\)/.test(producer)) found.push('the producer no longer records the iterative PKS reason the page shows as recorded');
    if (!record.includes('metadata = {"reason": bypass_reason(result)}')) found.push('a locus with no iterative PKS core no longer records the route\'s own words as metadata.reason (bypass_reason)');
    for (const key of ['"reason": TractabilityGate.REASON_ITERATIVE_PKS', '"gate_rule": ROUTE_METHOD', '"iterative_pks_evidence": [entry.model_dump() for entry in iterative]']) {
      if (!record.includes(key)) found.push(`The Chemical Structure step no longer records ${key} for a locus with an iterative PKS core`);
    }
    return found;
  }

  it('words the note from the class and metadata.reason the Chemical Structure step recorded, and quotes the guide only for the classes it explains', () => {
    const terpene = bypassNote(bypassed('Terpene'));
    assert.deepStrictEqual(terpene, {
      consensusClass: 'Terpene',
      recordedReason: REASON,
      documented: DOCUMENTED_BYPASS_REASONS.TERPENE,
      iterativePks: [],
      route: null,
      heading: 'The Chemical Structure step did not predict a structure for this cluster.',
    });
    assert.match(terpene.documented.quote, /cyclases, prenyltransferases, and decorating monooxygenases/);
    // The guide's groups: terpenes, indoles and alkaloids share a sentence, the iterative PKS have their own.
    for (const cls of ['Terpene', 'terpene', ' TERPENE ', 'Indole', 'Alkaloid']) assert.strictEqual(bypassNote(bypassed(cls)).documented, DOCUMENTED_BYPASS_REASONS.TERPENE, cls);
    for (const cls of ['HR-PKS', 'NR-PKS', 'hr-pks']) assert.match(bypassNote(bypassed(cls)).documented.quote, /iterative single enzymes/, cls);
    // A class the guide does not explain gets the recorded reason and nothing else: no reason is invented for it.
    for (const cls of ['Other', 'Isocyanide', 'Saccharide', 'Hybrid PKS-NRPS', 'Terpene-NRPS']) {
      const note = bypassNote(bypassed(cls));
      assert.strictEqual(note.documented, null, cls);
      assert.strictEqual(note.recordedReason, REASON, cls);
      assert.strictEqual(note.consensusClass, cls);
    }
  });

  it('draws nothing for a Tier A cluster, a cluster with no Chemical Structure record or an older record, and shows no reason a record lacks', () => {
    assert.strictEqual(bypassNote(null), null);
    assert.strictEqual(bypassNote(undefined), null);
    for (const tier of ['Tier A', 'tier a', 'bypassed', '', 'Eligible - Processed']) {
      assert.strictEqual(bypassNote({ ...bypassed('Terpene'), tractability_tier: tier }), null, tier);
    }
    assert.strictEqual(bypassNote({ bgc_id: 'B', consensus_class: 'NRPS', tractability_tier: 'Tier A', status: 'Eligible - Processed', a_domains: [], predicted_monomer_sequence: [] }), null);
    // A Bypassed record without metadata (a report written by other means) still renders: the class, no reason, no guide.
    const withoutMetadata = bypassed('Other');
    delete withoutMetadata.metadata;
    assert.deepStrictEqual(bypassNote(withoutMetadata), { consensusClass: 'Other', recordedReason: null, documented: null, iterativePks: [], route: null, heading: NO_STRUCTURE_PREDICTED });
    assert.deepStrictEqual(bypassNote(bypassed('Other', null)), { consensusClass: 'Other', recordedReason: null, documented: null, iterativePks: [], route: null, heading: NO_STRUCTURE_PREDICTED });
    const unusual = [{}, { reason: '' }, { reason: '   ' }, { reason: 7 }, { reason: null }, { reason: ['x'] }];
    for (const metadata of unusual) assert.strictEqual(bypassNote(bypassed('Other', metadata)).recordedReason, null, JSON.stringify(metadata));
    assert.strictEqual(bypassNote(bypassed('Other', { reason: '  Recorded as written.  ' })).recordedReason, 'Recorded as written.');
    assert.deepStrictEqual(bypassNote(bypassed('', { reason: REASON })), { consensusClass: null, recordedReason: REASON, documented: null, iterativePks: [], route: null, heading: NO_STRUCTURE_PREDICTED });
    assert.deepStrictEqual(bypassNote(bypassed('   ')), { consensusClass: null, recordedReason: REASON, documented: null, iterativePks: [], route: null, heading: NO_STRUCTURE_PREDICTED });
  });

  it('opens the note of a record that carries its route with the route\'s word, and keeps an older report\'s words (T244)', () => {
    // T244 (the user's decision of 2026-10-19: reword by route): the note of a routed record starts with the route's word, read
    // through `noEngineRoute()`; the class, the reason and the guide's sentence it shows are unchanged by it (they are recorded facts).
    const routed = (structure_route, extra = {}) => ({ ...bypassed('Terpene'), structure_route, ...extra });
    const words = { B_HOMOLOGY: 'Homology analog', B_CLASS: 'Class only', REVIEW: 'Needs review', SKIP: 'Skipped' };
    for (const [code, word] of Object.entries(words)) {
      const note = bypassNote(routed(code));
      assert.strictEqual(note.route, word, code);
      assert.strictEqual(note.heading, `${word}: the Chemical Structure step did not predict a structure for this cluster.`, code);
      assert.doesNotMatch(note.heading, /bypass|Tractability Gate/i, code);
      assert.strictEqual(note.consensusClass, 'Terpene', code);
      assert.strictEqual(note.recordedReason, REASON, code);
      assert.strictEqual(note.documented, DOCUMENTED_BYPASS_REASONS.TERPENE, code);
      // a stale alias does not change it: the route decides (T231)
      assert.deepStrictEqual(bypassNote(routed(code, { tractability_tier: 'Tier A' })), note, code);
    }
    // a route that runs an engine has no note
    for (const code of ['A_ASSEMBLE', 'A_PARTIAL']) assert.strictEqual(bypassNote(routed(code)), null, code);
    // a record of an older report (no route, or a value that is not one of the six) keeps the sentence alone, and no route is guessed
    for (const extra of [{}, { structure_route: 'A_FOO' }, { structure_route: null }, { structure_route: '' }, { structure_route: 'class only' }]) {
      const note = bypassNote({ ...bypassed('Terpene'), ...extra });
      assert.strictEqual(note.route, null, JSON.stringify(extra));
      assert.strictEqual(note.heading, NO_STRUCTURE_PREDICTED, JSON.stringify(extra));
    }
    assert.strictEqual(NO_STRUCTURE_PREDICTED, 'The Chemical Structure step did not predict a structure for this cluster.');
  });

  it('compares a class the way the gate does (TractabilityGate.normalize_class)', () => {
    assert.strictEqual(normalizeGateClass('  Hybrid  PKS-NRPS '), 'HYBRID PKS-NRPS');
    assert.strictEqual(normalizeGateClass('hr_pks'), 'HR PKS');
    assert.strictEqual(normalizeGateClass(''), 'UNKNOWN');
    assert.strictEqual(normalizeGateClass(null), 'UNKNOWN');
    assert.match(producerSource, /cleaned = cleaned\.strip\(\)\.upper\(\)|cleaned = raw_class\.strip\(\)\.upper\(\)/);
    assert.match(producerSource, /re\.sub\(r"\[\\s_\]\+", " ", cleaned\)/);
  });

  it('rests the quoted sentences on the guide and the keys on the routed classes, and notices when either moves', () => {
    assert.deepStrictEqual(groundsFindings(guideSource, producerSource), []);
    const expectOne = (findings, text) => assert.ok(findings.length === 1 && findings[0].includes(text), `expected one finding about "${text}", got ${JSON.stringify(findings)}`);
    const guideWith = (from, to) => {
      assert.ok(guideSource.includes(from), `mutation anchor missing in the guide: ${from}`);
      return guideSource.replace(from, to);
    };
    expectOne(groundsFindings(guideWith('cyclases, prenyltransferases, and decorating', 'cyclases and decorating'), producerSource), 'no longer says');
    expectOne(groundsFindings(guideWith('iterative single enzymes** that reuse', 'iterative enzymes** that reuse'), producerSource), 'no longer says');
    expectOne(groundsFindings(guideWith('**Terpenes, Indoles, and Alkaloids**', '**Terpenes and Indoles**'), producerSource), 'has no "Terpenes, Indoles, and Alkaloids"');
    expectOne(groundsFindings('# a guide with no numbered sections', producerSource), 'no section 2.1');
    const producerWith = (from, to) => {
      assert.ok(producerSource.includes(from), `mutation anchor missing in the producer: ${from}`);
      return producerSource.replace(from, to);
    };
    // A class the guide explains stops being bypassed: the page would explain a bypass that does not happen.
    const mappingWith = (from, to) => {
      assert.ok(mappingSource.includes(from), `mutation anchor missing in routing_mapping.py: ${from}`);
      return mappingSource.replace(from, to);
    };
    expectOne(groundsFindings(guideSource, producerSource, mappingWith("'TERPENE_SYNTHASE', True, 'B_CLASS'", "'TERPENE_SYNTHASE', True, 'A_ASSEMBLE'")), 'TERPENE_SYNTHASE is routed to an engine');
    expectOne(groundsFindings(guideSource, producerSource, mappingWith("'PKS_HR', True, 'B_HOMOLOGY'", "'PKS_HR', True, 'A_PARTIAL'")), 'PKS_HR is routed to an engine');
    expectOne(groundsFindings(guideSource, producerSource, mappingSource.replace("'INDOLE_DMATS'", "'INDOLE_X'")), 'INDOLE_DMATS not found');
    // The producer stops recording what the page reads.
    expectOne(groundsFindings(guideSource, producerWith('REASON_ITERATIVE_PKS = (\n        "A tool\'s class names an iterative PKS (HR-PKS, NR-PKS or PR-PKS), which has no collinear domain order"', 'REASON_ITERATIVE_PKS = (\n        "x"')), 'iterative PKS reason');
    expectOne(groundsFindings(guideSource, producerWith('metadata = {"reason": bypass_reason(result)}', 'metadata = {}')), 'bypass_reason');
    expectOne(groundsFindings(guideSource, producerWith('status=TractabilityGate.STATUS_BYPASSED,\n            a_domains=list(domains),', 'status="x",\n            a_domains=list(domains),')), 'no longer records a Bypassed prediction');
    expectOne(groundsFindings(guideSource, producerWith('tractability_tier=tractability_tier_for(result.structure_route if result else None),\n            status=TractabilityGate.STATUS_BYPASSED,', 'tractability_tier="Skipped",\n            status=TractabilityGate.STATUS_BYPASSED,')), 'no longer records a Bypassed prediction');
    expectOne(groundsFindings(guideSource, producerWith('"gate_rule": ROUTE_METHOD', '"rule": ROUTE_METHOD')), '"gate_rule": ROUTE_METHOD');
    expectOne(groundsFindings(guideSource, producerWith('"iterative_pks_evidence": [entry.model_dump() for entry in iterative]', '"evidence": [entry.model_dump() for entry in iterative]')), '"iterative_pks_evidence"');
    expectOne(groundsFindings(guideSource, producerWith('"reason": TractabilityGate.REASON_ITERATIVE_PKS', '"reason": "x"')), '"reason": TractabilityGate.REASON_ITERATIVE_PKS');
    expectOne(groundsFindings(guideSource, 'class TractabilityGate:\n    pass\n'), '_bypassed_record not found');
  });

  it('draws the note in the structure viewer only, for the Bypassed tier only, as a dual-theme role="note"', () => {
    assert.deepStrictEqual(pageFindings({ noticeSource: notice, viewerSource: viewer, otherSources: otherTsx() }), []);
    // The BGC page owns neither the note nor the empty text: the viewer that already owns the bypassed branch does.
    assert.doesNotMatch(page, /BypassedNotice|bypassNote/);
    assert.match(page, /<ChemicalStructureViewer\s+prediction=\{currentBgc\.structure_prediction\}/);
    // The helper is pure data and logic: it imports types only, so it runs without a browser.
    assert.match(read('utils/bypassReason.ts'), /^import type \{ IterativePksEvidence, TierAStructurePrediction \} from '..\/types\/bgc';\n/);
  });

  it('flags a note that is drawn for every tier, in two places, in one theme, as a control or with a reason it invented (the scan itself)', () => {
    const base = { noticeSource: notice, viewerSource: viewer, otherSources: otherTsx() };
    const expectOne = (findings, text) => assert.ok(findings.length === 1 && findings[0].includes(text), `expected one finding about "${text}", got ${JSON.stringify(findings)}`);
    const mutated = (key, from, to) => {
      assert.ok(base[key].includes(from), `mutation anchor missing in ${key}: ${from} (the source no longer has this shape: the test above says why)`);
      return pageFindings({ ...base, [key]: base[key].replace(from, to) });
    };
    expectOne(mutated('noticeSource', 'role="note"', 'role="alert"'), 'role="note"');
    expectOne(mutated('noticeSource', 'border-amber-700 dark:border-amber-500', 'border-amber-700'), 'border-amber-700 dark:border-amber-500');
    expectOne(mutated('noticeSource', 'text-amber-900 dark:text-amber-200', 'text-amber-900'), 'text-amber-900 dark:text-amber-200');
    expectOne(mutated('noticeSource', 'bg-amber-50 dark:bg-amber-950/30', 'bg-amber-50'), 'bg-amber-50 dark:bg-amber-950/30');
    expectOne(mutated('noticeSource', ' aria-hidden="true" />', ' />'), 'aria-hidden');
    expectOne(mutated('noticeSource', 'text-xs leading-relaxed', 'text-caption leading-relaxed'), 'text-xs');
    expectOne(mutated('noticeSource', '        {note.recordedReason\n', '        <button type="button" />{note.recordedReason\n'), 'not a control');
    expectOne(mutated('noticeSource', '{note.documented && (', '{(true) && ('), "only for a class the guide explains");
    expectOne(mutated('noticeSource', "'The Chemical Structure step recorded no reason for it.'", "'No reason is known.'"), 'invent');
    expectOne(mutated('noticeSource', 'The Tractability Gate bypassed this cluster.', 'Class does not follow collinear assembly-line logic.'), 'hard-code');
    expectOne(mutated('noticeSource', 'Reason recorded by the Chemical Structure step: ', 'Reason: '), 'provenance');
    expectOne(mutated('noticeSource', 'Chemical Structure guide, section 2.1 (', 'Why ('), "labelled as the guide's");
    expectOne(mutated('viewerSource', '{bypass && (', '{(true) && ('), 'only while bypassNote()');
    expectOne(mutated('viewerSource', 'const bypass = bypassNote(prediction);', 'const bypass = null as null;'), 'reads the note');
    expectOne(mutated('viewerSource', '{noEngine?.canvas ?? CANVAS_EMPTY}', "{'No chemical scaffold was generated for this bypassed cluster.'}"), 'only for a record no structure engine ran for');
    // T244: the note words the route itself, says "bypassed" for a routed record, or skips the route's branch.
    const expectSome = (findings, text) => assert.ok(findings.some((f) => f.includes(text)), `expected a finding about "${text}", got ${JSON.stringify(findings)}`);
    expectSome(mutated('noticeSource', '<p className="font-semibold">{note.heading}</p>', '<p className="font-semibold">the Chemical Structure step did not predict a structure for this cluster.</p>'), 'spells a route sentence');
    expectSome(mutated('noticeSource', '<p className="font-semibold">{note.heading}</p>', '<p className="font-semibold">{note.route}: no structure engine</p>'), 'opens with note.heading');
    expectOne(mutated('noticeSource', '              Its consolidated class is', '              The Chemical Structure step bypassed this cluster; its consolidated class is'), 'says "bypassed"');
    expectOne(mutated('noticeSource', '{note.route !== null ? (', '{false ? ('), 'asks for the route first');
    expectOne(mutated('viewerSource', 'This BGC has no Chemical Structure record.', 'This BGC has not been processed through Chemical Structure prediction or is bypassed by the Tractability Gate.'), 'is not "bypassed"');
    // A second place that draws the note, or reads the helper, is refused whichever file it is in.
    const second = { ...base.otherSources, 'pages/VisualizerPage.tsx': `${page}\n<BypassedNotice note={bypassNote(sp)} />` };
    expectOne(pageFindings({ ...base, otherSources: second }), 'pages/VisualizerPage.tsx draws the bypass note too');
  });
});

describe('A cluster whose locus holds an iterative PKS core names the tools that said so, as recorded (T204, derived from the route evidence by T233)', () => {
  // The consolidation folds HR-PKS, NR-PKS and T1PKS into the class `PKS`, so the demo's BGC_009 was a Tier A record with a fragment SMILES.
  // T204 bypassed it when ANY tool's raw class named HR-PKS or NR-PKS and recorded who did in `metadata.iterative_pks_evidence`; T233 retired
  // that rule as a gate (the structure route sends such a core to B_HOMOLOGY) and derives the same three keys from the route evidence. The
  // page says what was recorded: the consolidated class, the tools and their strings, and the guide's sentence on iterative PKS, labelled as
  // the guide's. It never calls a cluster iterative on its own account and never says the class was bypassed.
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
  const notice = read('components/common/BypassedNotice.tsx');
  const helper = read('utils/bypassReason.ts');
  const EVIDENCE = { tool_name: 'FunBGCeX', original_id: 'BGC10', raw_class: 'HR-PKS, TC (Pyr4), PT (UbiA)', iterative_pks_classes: ['HR-PKS'] };
  const ITERATIVE_REASON = "A tool's class names an iterative PKS (HR-PKS, NR-PKS or PR-PKS), which has no collinear domain order";
  // The record `funsuite structure` wrote for BGC_009 of the demo `NC_007199.1` (Af293 chromosome 6) with the structure route (T233): real
  // producer output, used here for verification only (the running app reads the report, it bundles nothing). Its locus is B_CLASS (a terpene
  // synthase core outranks the HR-PKS core) and the reason and evidence are those of the iterative PKS.
  const REAL_BGC_009 = {
    bgc_id: 'BGC_009_NC_007199.1',
    consensus_class: 'PKS',
    tractability_tier: 'Bypassed',
    status: 'Bypassed - Non-tractable assembly line',
    a_domains: [],
    predicted_monomer_sequence: [],
    predicted_structure_smiles: null,
    predicted_structure_cyclic_smiles: [],
    structure_completeness: null,
    raichu_pathway_svg: null,
    raichu_product_svg: null,
    raichu_details: {},
    bgc_map_match_score: null,
    method: null,
    structure_route: 'B_CLASS',
    structure_source: 'none',
    metadata: { reason: ITERATIVE_REASON, gate_rule: 'funsuite-heuristic:structure-routing', iterative_pks_evidence: [EVIDENCE] },
  };
  // The same record as the T204 gate wrote it (a report on disk from before T233): no route, the old rule name.
  const T204_BGC_009 = {
    ...REAL_BGC_009,
    structure_route: undefined,
    structure_source: undefined,
    metadata: {
      reason: "A tool's class names an iterative PKS (HR-PKS or NR-PKS), which has no collinear domain order",
      gate_rule: 'funsuite-heuristic:iterative-pks-raw-class',
      iterative_pks_evidence: [EVIDENCE],
    },
  };
  const withEvidence = (evidence, extra = {}) => ({ ...REAL_BGC_009, ...extra, metadata: { ...REAL_BGC_009.metadata, iterative_pks_evidence: evidence } });

  it('reads the evidence of the real BGC_009 record and quotes the guide\'s iterative PKS sentence for it, though its class is PKS', () => {
    const note = bypassNote(REAL_BGC_009);
    assert.deepStrictEqual(note, {
      consensusClass: 'PKS',
      recordedReason: ITERATIVE_REASON,
      documented: DOCUMENTED_BYPASS_REASONS['HR-PKS'],
      iterativePks: [EVIDENCE],
      route: 'Class only',
      heading: 'Class only: the Chemical Structure step did not predict a structure for this cluster.',
    });
    // a report written by the T204 gate still reads: the same evidence and sentence, and the note says the gate did it, as it was written
    const legacy = bypassNote(T204_BGC_009);
    assert.deepStrictEqual(legacy.iterativePks, [EVIDENCE]);
    assert.strictEqual(legacy.route, null);
    assert.strictEqual(legacy.heading, NO_STRUCTURE_PREDICTED);
    assert.strictEqual(legacy.documented, DOCUMENTED_BYPASS_REASONS['HR-PKS']);
    assert.match(note.documented.quote, /iterative single enzymes/);
    assert.strictEqual(note.documented.subject, 'Iterative Fungal PKS (HR-PKS and NR-PKS)');
    // Without the evidence the same class says nothing of iterative enzymes: PKS is a class the guide does not explain, and no reason is invented.
    const without = bypassNote({ ...REAL_BGC_009, metadata: { reason: ITERATIVE_REASON } });
    assert.strictEqual(without.documented, null);
    assert.deepStrictEqual(without.iterativePks, []);
    // A cluster bypassed by its class holds no evidence and keeps the class wording of T188.
    const byClass = bypassNote({ ...REAL_BGC_009, consensus_class: 'Terpene', metadata: { reason: 'Class does not follow collinear assembly-line logic' } });
    assert.deepStrictEqual(byClass.iterativePks, []);
    assert.strictEqual(byClass.documented, DOCUMENTED_BYPASS_REASONS.TERPENE);
  });

  it('keeps every entry the gate wrote, in order, with the tool\'s string unchanged, and drops what is not an entry', () => {
    const second = { tool_name: 'FunBGCeX', original_id: 'BGC11', raw_class: 'NR-PKS, HR-PKS, NR-PKS', iterative_pks_classes: ['NR-PKS', 'HR-PKS'] };
    assert.deepStrictEqual(iterativePksEvidence(withEvidence([EVIDENCE, second])), [EVIDENCE, second]);
    assert.strictEqual(iterativePksEvidence(withEvidence([EVIDENCE, second]))[1].raw_class, 'NR-PKS, HR-PKS, NR-PKS');
    const kept = (evidence) => iterativePksEvidence(withEvidence(evidence));
    // Each field a gate entry always has; an entry missing one, or with an empty one, is not drawn (nothing is made up to fill it).
    for (const field of ['tool_name', 'original_id', 'raw_class']) {
      assert.deepStrictEqual(kept([{ ...EVIDENCE, [field]: '' }, EVIDENCE]), [EVIDENCE], `empty ${field}`);
      assert.deepStrictEqual(kept([{ ...EVIDENCE, [field]: '   ' }]), [], `blank ${field}`);
      assert.deepStrictEqual(kept([{ ...EVIDENCE, [field]: 7 }]), [], `${field} not a string`);
      const missing = { ...EVIDENCE };
      delete missing[field];
      assert.deepStrictEqual(kept([missing]), [], `no ${field}`);
    }
    assert.deepStrictEqual(kept([{ ...EVIDENCE, iterative_pks_classes: [] }]), [], 'no label read');
    assert.deepStrictEqual(kept([{ ...EVIDENCE, iterative_pks_classes: 'HR-PKS' }]), [], 'labels not a list');
    assert.deepStrictEqual(kept([{ ...EVIDENCE, iterative_pks_classes: ['HR-PKS', 3, ''] }]), [{ ...EVIDENCE, iterative_pks_classes: ['HR-PKS'] }], 'a label that is not one');
    assert.deepStrictEqual(kept([null, 'FunBGCeX', 3, [], EVIDENCE]), [EVIDENCE], 'entries that are not objects');
    for (const odd of [null, undefined, 'HR-PKS', 7, {}, true]) assert.deepStrictEqual(kept(odd), [], `evidence ${JSON.stringify(odd)}`);
    for (const metadata of [null, undefined, {}, { reason: 'x' }]) {
      assert.deepStrictEqual(iterativePksEvidence({ ...REAL_BGC_009, metadata }), [], JSON.stringify(metadata));
    }
    assert.deepStrictEqual(iterativePksEvidence(null), []);
    assert.deepStrictEqual(iterativePksEvidence(undefined), []);
    // A Tier A record is no Bypassed one: the note is null whatever its metadata holds.
    assert.strictEqual(bypassNote({ ...REAL_BGC_009, tractability_tier: 'Tier A', structure_route: 'A_ASSEMBLE' }), null);
    // The route decides when the record carries one (T231): a stale alias cannot make a Class only record an assembled one.
    assert.notStrictEqual(bypassNote({ ...REAL_BGC_009, tractability_tier: 'Tier A' }), null, 'a record whose route runs no engine is bypassed whatever its alias says');
    // A record of a report written before the routing is read through its alias.
    const { structure_route: _route, ...WITHOUT_ROUTE } = REAL_BGC_009;
    assert.strictEqual(bypassNote({ ...WITHOUT_ROUTE, tractability_tier: 'Tier A' }), null);
  });

  // The words of the note: the consolidated class, the tools' strings as written, the guide's sentence, and no claim of the page's own.
  function evidenceFindings({ noticeSource, helperSource }) {
    const found = [];
    // T244: a record that carries its route is asked about first (its note opens with the route's word and names its class); an
    // older report's record with evidence then says the Tractability Gate bypassed it, as written; only then the class wording.
    const routedAt = noticeSource.indexOf('{note.route !== null ? (');
    const evidenceAt = noticeSource.indexOf(') : note.iterativePks.length > 0 ? (');
    if (routedAt < 0 || evidenceAt < 0 || !(routedAt < evidenceAt && evidenceAt < noticeSource.indexOf(') : note.consensusClass ? ('))) found.push('the first sentence says the class was bypassed only after it has asked for the route and the evidence');
    if (!/Its consolidated class is <span className="font-semibold">\{note\.consensusClass\}<\/span>\./.test(noticeSource)) found.push('a record that carries its route is given its consolidated class (its heading says the route); only a record of an older report names the Tractability Gate');
    if (!/The Tractability Gate bypassed this cluster\s*\{note\.consensusClass && \(\s*<>\s*, whose consolidated class is <span className="font-semibold">\{note\.consensusClass\}<\/span>/.test(noticeSource)) found.push('a cluster bypassed on a tool\'s class is given its consolidated class, not "its class was bypassed"');
    if (!/\{note\.iterativePks\.length > 0 && \(\s*<p className="break-words" data-testid="bypassed-iterative-pks-evidence">/.test(noticeSource)) found.push('the evidence paragraph is drawn only when the record has evidence');
    if (!noticeSource.includes('Tool classes that name an iterative PKS: ')) found.push('the evidence is labelled as what the tools named');
    if (!noticeSource.includes('`${entry.tool_name} ${entry.original_id}: ${entry.raw_class}`')) found.push('each entry is the tool, its original id and its raw class exactly as recorded');
    if (/iterative_pks_classes|toUpperCase|toLowerCase|\.split\(/.test(noticeSource)) found.push('the page words the tools\' strings as written: it neither reads the gate\'s labels nor edits them');
    if (!helperSource.includes('iterativePks.length > 0\n        ? ITERATIVE_PKS')) found.push('the guide\'s iterative PKS sentence follows the evidence');
    if (!/export function iterativePksEvidence\(/.test(helperSource) || !helperSource.includes('typeof entry !== \'object\' || entry === null')) found.push('the evidence is read defensively: an entry that is not one is dropped');
    return found;
  }

  it('words the note from the recorded class, tools and strings, and from the guide, with nothing of the page\'s own', () => {
    assert.deepStrictEqual(evidenceFindings({ noticeSource: notice, helperSource: helper }), []);
    const expectOne = (findings, text) => assert.ok(findings.length === 1 && findings[0].includes(text), `expected one finding about "${text}", got ${JSON.stringify(findings)}`);
    const mutatedNotice = (from, to) => {
      assert.ok(notice.includes(from), `mutation anchor missing in the notice: ${from}`);
      return evidenceFindings({ noticeSource: notice.replace(from, to), helperSource: helper });
    };
    const mutatedHelper = (from, to) => {
      assert.ok(helper.includes(from), `mutation anchor missing in the helper: ${from}`);
      return evidenceFindings({ noticeSource: notice, helperSource: helper.replace(from, to) });
    };
    expectOne(mutatedNotice(') : note.iterativePks.length > 0 ? (', ') : note.consensusClass ? (\n          <>x</>\n        ) : note.iterativePks.length > 0 ? ('), 'only after it has asked');
    expectOne(mutatedNotice('Its consolidated class is <span', 'The Chemical Structure step bypassed it; class <span'), 'carries its route is given its consolidated class');
    expectOne(mutatedNotice(', whose consolidated class is ', ', its class is '), 'not "its class was bypassed"');
    expectOne(mutatedNotice('{note.iterativePks.length > 0 && (\n        <p className="break-words" data-testid="bypassed-iterative-pks-evidence">', '{(\n        <p className="break-words" data-testid="bypassed-iterative-pks-evidence">'), 'only when the record has evidence');
    expectOne(mutatedNotice('Tool classes that name an iterative PKS: ', 'Iterative PKS: '), 'labelled');
    expectOne(mutatedNotice('${entry.tool_name} ${entry.original_id}: ${entry.raw_class}', '${entry.tool_name}: ${entry.raw_class}'), 'exactly as recorded');
    // Editing the tool's string, or showing the gate's labels instead of it, breaks the exact template and is a second finding of its own.
    const expectSome = (findings, text) => assert.ok(findings.some((f) => f.includes(text)), `expected a finding about "${text}", got ${JSON.stringify(findings)}`);
    expectSome(mutatedNotice('${entry.raw_class}`', '${entry.raw_class.toUpperCase()}`'), 'neither reads the gate');
    expectSome(mutatedNotice('${entry.raw_class}`', '${entry.iterative_pks_classes.join(", ")}`'), 'neither reads the gate');
    expectOne(mutatedHelper('iterativePks.length > 0\n        ? ITERATIVE_PKS', 'false\n        ? ITERATIVE_PKS'), 'follows the evidence');
    expectOne(mutatedHelper("typeof entry !== 'object' || entry === null", 'false'), 'read defensively');
  });

  it('is drawn once, inside the one note, with the contrast and size of the note around it', () => {
    // The evidence paragraph is one more <p> of the note: it inherits the amber pair and the 13.33 px text of the T188 note, and adds no control.
    assert.strictEqual((notice.match(/<p /g) ?? []).length, 4);
    assert.strictEqual((notice.match(/<BypassedNotice\b/g) ?? []).length, 0);
    assert.ok(!/<button|<a\b|onClick|opacity-/.test(notice));
    assert.ok(notice.includes('text-xs leading-relaxed text-amber-900 dark:text-amber-200'));
  });
});

describe('The Chemical Structure tab states only values the Chemical Structure step recorded, and says why a Bypassed cluster has none (T203)', () => {
  // T188 made the tab say why a Bypassed cluster has no structure. The rest of the tab still stated values nothing had produced: the
  // subtitle "Stereochemically resolved structure synthesized by RAIChU ensemble", "Cyclization: Linear" (a fallback), "Synthesis Engine:
  // RAIChU + Stachelhaus-NN" (a constant), and an empty domain list and monomer list worded as a search that found nothing, for a cluster
  // `TractabilityGate` routed past every engine. The words are `utils/chemicalStructureRecord.ts`'s (checked by `chemicalStructureRecord.test.mjs`); this block
  // pins that the components use them, that "bypassed" is defined once, and what the words rest on in the producer and the Chemical Structure guide.
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
  const repoRoot = path.resolve(webDir, '..');
  const guideSource = fs.readFileSync(path.join(repoRoot, 'docs', 'chemical_structure.md'), 'utf-8');
  const producerSource = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'chemical_structure.py'), 'utf-8');
  const rippSource = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'ripp.py'), 'utf-8');
  const modelsSource = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
  const routingSource = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'structure_routing.py'), 'utf-8');
  const sources = () => ({
    viewer: read('components/structure/ChemicalStructureViewer.tsx'),
    badge: read('components/common/StructureRoute.tsx'),
    ribbon: read('components/structure/AssemblyRibbon.tsx'),
    table: read('components/structure/CatalyticDomainTable.tsx'),
    scorecard: read('components/structure/BgcMapScorecard.tsx'),
    page: read('pages/VisualizerPage.tsx'),
    record: read('utils/chemicalStructureRecord.ts'),
    others: Object.fromEntries(
      getAllFiles(webSrcDir, ['.ts', '.tsx'])
        .map((file) => [path.relative(webSrcDir, file), fs.readFileSync(file, 'utf-8')])
        .filter(([name]) => name !== 'utils/structureRoute.ts'),
    ),
  });

  function tabFindings({ viewer, badge: routeBadgeSource, ribbon, table, scorecard, page, record, others }) {
    const found = [];
    // The constants and fallbacks of the old tab are gone, from every component of it.
    const dead = ['Stereochemically resolved', 'synthesized by RAIChU ensemble', 'RAIChU + Stachelhaus-NN', "'Enzymatic Cyclic'", "'Linear'", '|| 0}'];
    for (const [name, source] of Object.entries({ viewer, ribbon, table, scorecard, page })) {
      for (const text of dead) if (source.includes(text)) found.push(`${name} still states ${text} as a constant or a fallback`);
    }
    if (/No collinear assembly monomers/.test(ribbon)) found.push('the ribbon words its empty text in the component: it comes from utils/chemicalStructureRecord.ts');
    if (/detected in this cluster/.test(table)) found.push('the domain table words its empty text in the component: it comes from utils/chemicalStructureRecord.ts');
    // The viewer words each statement from the record, through the helpers.
    if (!viewer.includes('{structureSubtitle(prediction)}')) found.push('the viewer subtitle comes from structureSubtitle(prediction)');
    if (!viewer.includes('<CellValue cell={monomersCell(prediction)} />')) found.push('the Monomers cell comes from monomersCell(prediction)');
    if (!viewer.includes('<CellValue cell={cyclizationCell(prediction)} capitalize />')) found.push('the Cyclization cell comes from cyclizationCell(prediction)');
    if (!viewer.includes('<CellValue cell={synthesisEngineCell(prediction)} />')) found.push('the Synthesis Engine cell comes from synthesisEngineCell(prediction)');
    if (!/cell\.recorded \?/.test(viewer) || !/text-xs font-semibold text-slate-700 dark:text-slate-300 mt-1/.test(viewer)) found.push('a cell with no value is drawn in its own quiet dual-theme style, apart from a value');
    if (!viewer.includes('{breakAfterUnderscores(cell.text)}') || !viewer.includes('<wbr key={i} />')) found.push('a recorded token such as ripp_hunter_raichu breaks after an underscore (a wbr), not in the middle of a word');
    if (!/\) : mapWithheld \? \([\s\S]*?\) : noEngine \? \(\s*<span[^>]*>\{noEngine\.notRun\}<\/span>\s*\) : \(\s*'N\/A'/.test(viewer)) found.push('the BGC-MAP Match cell says "Not run: <route>" for a record no structure engine ran for, after the withheld reason, before N/A');
    // The header: the title and the badge wrap, and the badge is a rounded box, never an oval.
    if (!/<div className="flex flex-wrap items-center gap-x-2 gap-y-1">\s*<h3/.test(viewer)) found.push('the title and the status badge wrap onto two rows when they do not fit (flex-wrap)');
    // (T231: the badge is `StructureRouteBadge`'s `badge` variant, the route's word; a report written before the routing keeps its status text.)
    const badge = routeBadgeSource.match(/'(max-w-full px-2\.5[^']*)'/)?.[1] ?? '';
    if (!/<StructureRouteBadge[^>]*variant="badge"/.test(viewer.replace(/\n\s*/g, ' '))) found.push('the viewer draws the route with the badge variant of StructureRouteBadge');
    if (!/\bmax-w-full\b/.test(badge) || !/\brounded-xl\b/.test(badge) || /\brounded-full\b/.test(badge)) found.push('the status badge is a rounded-xl box with max-w-full, not a rounded-full oval');
    // The components that would word an empty list as a finding are given the words of a record no structure engine ran for (T244: in
    // its route's word), by a required prop, and draw them as they come.
    for (const [name, source, empty, key] of [['ribbon', ribbon, 'RIBBON', 'ribbon'], ['table', table, 'DOMAINS', 'domains']]) {
      if (!/\n\s+noEngine: NoEngineWords \| null;\n/.test(source)) found.push(`${name}: the noEngine prop is required (a missing one is a tsc error)`);
      if (!source.includes(`{noEngine ? noEngine.${key} : ${empty}_EMPTY}`)) found.push(`${name}: the empty text is the no-engine one only for a record no structure engine ran for`);
    }
    if (!/\n\s+noEngine: NoEngineWords \| null;\n/.test(scorecard)) found.push('scorecard: the noEngine prop is required (a missing one is a tsc error)');
    if (!/!hasScore && withheldReason \? \([\s\S]*?\) : !hasScore && noEngine \? \(\s*<p[^>]*data-testid="bgc-map-bypassed">\s*\{noEngine\.bgcMap\}/.test(scorecard)) found.push('scorecard: a record no structure engine ran for says BGC-MAP was not run, after the withheld reason');
    if (!scorecard.includes("{hasScore ? ratingLabel : withheldReason ? 'Not Scored' : noEngine ? 'Not Run' : 'Not Evaluated'}")) found.push("scorecard: the badge says 'Not Run' for a record no structure engine ran for");
    // T244: no component spells a sentence of the route or of "bypassed": every one comes from utils/chemicalStructureRecord.ts or utils/bypassReason.ts.
    for (const [name, source] of Object.entries({ viewer, ribbon, table, scorecard, page })) {
      const code = source.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '');
      const own = code.match(/route runs no structure engine|route predicts none|Not run: |Not predicted: |bypassed cluster|it was bypassed|the Chemical Structure step bypassed/);
      if (own) found.push(`${name} spells "${own[0]}" itself: the words come from noEngineWords()`);
    }
    // The page defines nothing: one `noEngineWords()` (built on `isBypassed()`), handed down three times, and the count of a search that
    // did not happen is not drawn.
    if (!page.includes('const noEngine = noEngineWords(currentBgc.structure_prediction);')) found.push('the page reads the words from noEngineWords(), built on isBypassed(), the one definition');
    if ((page.match(/noEngine=\{noEngine\}/g) ?? []).length !== 3) found.push('the page hands noEngine to the BGC-MAP card, the ribbon and the domain table, and to nothing else');
    if (!page.includes('count: noEngine ? undefined : currentBgc.structure_prediction?.a_domains?.length,')) found.push('the Chemical Structure tab shows no domain count for a record no structure engine ran for (the Chemical Structure step did not count any)');
    if (/\bbypassNote\(/.test(page)) found.push('the page leaves the note and its helper to the viewer');
    // The one definition: the tier is read in utils/structureRoute.ts only (T231), and the words module reads it through isBypassed().
    for (const [name, source] of Object.entries(others)) {
      if (/tractability_tier\s*[!=]==?\s*['"]Bypassed['"]/.test(source)) found.push(`${name} compares the tier to 'Bypassed' itself: use isBypassed()`);
    }
    if (/tractability_tier/.test(record)) found.push('utils/chemicalStructureRecord.ts reads the tier itself: use isBypassed()');
    return found;
  }

  // What the words rest on: the Bypassed record is built by a branch that calls no hunter, RAIChU or BGC-MAP and no domain harvest of its own (T233:
  // `_predict_routed` routes first and dispatches to one of three record builders; T237: the one predictor call that branch makes is the A-domain
  // call of the NRPS module of a fused PKS-NRPS, `_substrate_calls`), and the producer records what the page reads for a Tier A one; the guide's
  // section 2.3 holds the words.
  function groundsFindings({ producer, ripp, models, guide, record, routing }) {
    const found = [];
    const methodBody = (name) => producer.match(new RegExp(`    def ${name}\\([\\s\\S]*?\\n(?=    def )`))?.[0] ?? '';
    const bypassed = methodBody('_bypassed_record');
    // T244: the tab says "the <route> route runs no structure engine" for the four routes the producer gives this record, in its own
    // words, and "keeps A-domain calls only for the NRPS module of a fused PKS-NRPS" for Homology analog alone (T237).
    if (!/whose locus route holds no structure engine \(``B_HOMOLOGY``, ``B_CLASS``, ``REVIEW``, ``SKIP``\)/.test(bypassed)) found.push('_bypassed_record no longer says it is the record of a locus route that holds no structure engine (B_HOMOLOGY, B_CLASS, REVIEW, SKIP)');
    const moduleLoci = routing.match(/def nrps_module_loci\([\s\S]*?\n(?=def )/)?.[0] ?? '';
    if (!/if locus_route != B_HOMOLOGY:\s*return \(\)/.test(moduleLoci)) found.push('nrps_module_loci no longer limits the fused PKS-NRPS module\'s A-domain calls to a B_HOMOLOGY locus');
    const partial = methodBody('_partial_record');
    const assembled = methodBody('_assembled_record');
    const routed = methodBody('_predict_routed');
    if (!bypassed || !partial || !assembled || !routed) return ['_predict_routed or one of its three record builders (_bypassed_record, _partial_record, _assembled_record) not found in chemical_structure.py'];
    for (const [what, needle] of [
      ['the domain harvest', '_specificity_domains('],
      ['the RiPP hunter', 'FungalRippPrecursorHunter.hunt('],
      ['RAIChU', 'self._raichu.predict_structure('],
      ['BGC-MAP', '_queue_bgc_map('],
    ]) {
      if (bypassed.includes(needle)) found.push(`the Bypassed record calls ${what}: the page says nothing ran for it`);
    }
    for (const [what, needle, where] of [
      ['the domain harvest', 'self._specificity_domains(', assembled],
      ['RAIChU', 'self._raichu.predict_structure(', assembled],
      ['the RiPP hunter', 'FungalRippPrecursorHunter.hunt(', partial],
    ]) if (!where.includes(needle)) found.push(`the builder of the route that allows ${what} no longer calls ${needle}`);
    // The dispatch: an assembled locus, then a partial one, and every other route gets the Bypassed record; BGC-MAP only scores an assembled SMILES.
    if (!/if plan\.assemble:[\s\S]*?elif plan\.route == A_PARTIAL:[\s\S]*?else:[\s\S]*?prediction = self\._bypassed_record\(/.test(routed)) found.push('_predict_routed no longer gives every route that runs no engine the Bypassed record');
    // T237: the one predictor call the Bypassed record may carry is the A-domain call of the NRPS module of a fused PKS-NRPS core (the plan's
    // `module_loci`, the design's A_PARTIAL contribution inside a B_HOMOLOGY locus); it is never a harvest of the whole BGC, and the record built
    // from it assembles nothing (no monomer, no SMILES, no RAIChU: the checks above).
    if (!/module_calls = \(\s*self\._substrate_calls\(\s*bgc, plan\.module_loci, LOW_CONFIDENCE_NRPS_MODULE, maspr_file, engine, antismash_data, \*\*kwargs\s*\)\s*if plan\.module_loci\s*else \[\]\s*\)/.test(routed)) found.push('the Bypassed record is given A-domain calls for something other than the NRPS module of a fused PKS-NRPS (plan.module_loci)');
    if (!routed.includes('if plan.assemble and not skip_bgc_map and prediction.predicted_structure_smiles:') || !routed.includes('self._queue_bgc_map(')) found.push('BGC-MAP is no longer asked for an assembled SMILES only');
    for (const [needle, where] of [
      ['"tools_executed": [t.name for t in self._tools]', assembled],
      ['"engine": engine,', assembled],
      ['metadata["engine"] = RIPP_ENGINE if ripp_ran else engine', partial],
      ['metadata["ripp_hunter_method"] = RIPP_HUNTER_METHOD if ripp_ran else METHOD_NOT_COMPUTED', partial],
      ['"source_mode": "fungal_ripp_hunter",', partial],
    ]) if (!where.includes(needle)) found.push(`The Chemical Structure step no longer records ${needle}`);
    // The RiPP record reports candidates: it claims no field of RAIChU, which does not run for it.
    for (const claimed of ['"is_cyclic"', '"raichu_version"', '"substrate_source"', 'RaichuRippRunner', 'self._raichu.']) {
      if (partial.includes(claimed)) found.push(`the RiPP record claims ${claimed}, which belongs to RAIChU: RAIChU does not run for it`);
    }
    if (!producer.includes('details["cyclisation_type"] = getattr(cluster, "cyclisation_type", None)')) found.push('the producer no longer records raichu_details.cyclisation_type from RAIChU');
    if (!/``is_cyclic`` is\s+always ``False``/.test(ripp)) found.push('ripp.py no longer says is_cyclic is always False');
    if (!/METHOD_NOT_COMPUTED = "not_computed"/.test(models)) found.push("METHOD_NOT_COMPUTED is no longer 'not_computed'");
    const start = guide.indexOf('### 2.3');
    const section = start < 0 ? '' : guide.slice(start, guide.indexOf('\n---', start));
    if (!section) return [...found, 'docs/chemical_structure.md has no section 2.3'];
    for (const [name, text] of Object.entries(record)) if (!section.includes(text)) found.push(`section 2.3 of the guide no longer quotes ${name}: "${text}"`);
    return found;
  }

  // T244: a record that carries its route is worded from the route's word; the guide quotes those words for Class only (and the domain
  // table's for Homology analog, the one route whose record may keep A-domain calls), and the older report's "bypassed" words as they read.
  const routedRecord = (structure_route) => ({
    bgc_id: 'B', consensus_class: 'Terpene', tractability_tier: 'Bypassed', status: 'Bypassed - Non-tractable assembly line', structure_route, a_domains: [], predicted_monomer_sequence: [],
  });
  const classOnly = noEngineWords(routedRecord('B_CLASS'));
  const recordModule = {
    BYPASSED_NOT_PREDICTED, BYPASSED_NOT_RUN, NOT_RECORDED, RIBBON_EMPTY_BYPASSED, DOMAINS_EMPTY_BYPASSED, BGC_MAP_BYPASSED,
    BYPASSED_SUBTITLE: BYPASSED_WORDS.subtitle,
    BYPASSED_CANVAS: BYPASSED_WORDS.canvas,
    CLASS_ONLY_SUBTITLE: classOnly.subtitle,
    CLASS_ONLY_NOT_PREDICTED: classOnly.notPredicted,
    CLASS_ONLY_NOT_RUN: classOnly.notRun,
    CLASS_ONLY_CANVAS: classOnly.canvas,
    CLASS_ONLY_RIBBON: classOnly.ribbon,
    CLASS_ONLY_DOMAINS: classOnly.domains,
    CLASS_ONLY_BGC_MAP: classOnly.bgcMap,
    HOMOLOGY_ANALOG_DOMAINS: noEngineWords(routedRecord('B_HOMOLOGY')).domains,
    CLASS_ONLY_NOTE_HEADING: bypassNote(routedRecord('B_CLASS')).heading,
  };

  it('words every value of the Chemical Structure tab from the record, through utils/chemicalStructureRecord.ts, and defines "bypassed" once', () => {
    assert.deepStrictEqual(tabFindings(sources()), []);
    assert.match(read('components/structure/AssemblyRibbon.tsx'), /import \{ RIBBON_EMPTY, type NoEngineWords \} from '..\/..\/utils\/chemicalStructureRecord';/);
    assert.match(read('components/structure/CatalyticDomainTable.tsx'), /import \{ DOMAINS_EMPTY, type NoEngineWords \} from '..\/..\/utils\/chemicalStructureRecord';/);
    assert.match(read('components/structure/BgcMapScorecard.tsx'), /import type \{ NoEngineWords \} from '..\/..\/utils\/chemicalStructureRecord';/);
    assert.match(read('pages/VisualizerPage.tsx'), /import \{ noEngineWords \} from '..\/utils\/chemicalStructureRecord';/);
    // the words are built on the one definition of "no structure engine ran" (T203) and the route's word (T231, T244)
    const words = read('utils/chemicalStructureRecord.ts');
    assert.ok(/export function noEngineWords\(prediction\?: TierAStructurePrediction \| null\): NoEngineWords \| null \{\s*if \(!prediction \|\| !isBypassed\(prediction\)\) return null;\s*const route = noEngineRoute\(prediction\);\s*if \(route === null\) return BYPASSED_WORDS;/.test(words), 'noEngineWords asks isBypassed() first, then the route helper, and keeps the old words for an older report');
  });

  it('rests the words on what the producer returns for a Bypassed cluster, records for a Tier A one, and the guide quotes', () => {
    assert.deepStrictEqual(groundsFindings({ producer: producerSource, ripp: rippSource, models: modelsSource, guide: guideSource, record: recordModule, routing: routingSource }), []);
  });

  it('flags a tab that states an engine, a cyclisation or a search that did not happen, or defines "bypassed" twice (the scan itself)', () => {
    const base = sources();
    const expectSome = (findings, text) => assert.ok(findings.some((f) => f.includes(text)), `expected a finding about "${text}", got ${JSON.stringify(findings)}`);
    const expectOne = (findings, text) => assert.ok(findings.length === 1 && findings[0].includes(text), `expected one finding about "${text}", got ${JSON.stringify(findings)}`);
    const mutated = (key, from, to) => {
      assert.ok(base[key].includes(from), `mutation anchor missing in ${key}: ${from} (the source no longer has this shape: the test above says why)`);
      return tabFindings({ ...base, [key]: base[key].replace(from, to) });
    };
    // The old constants and fallbacks come back, anywhere on the tab.
    expectSome(mutated('viewer', '{structureSubtitle(prediction)}', 'Stereochemically resolved structure synthesized by RAIChU ensemble'), 'Stereochemically resolved');
    expectSome(mutated('viewer', '<CellValue cell={synthesisEngineCell(prediction)} />', '<div>RAIChU + Stachelhaus-NN</div>'), 'RAIChU + Stachelhaus-NN');
    expectSome(mutated('viewer', '<CellValue cell={cyclizationCell(prediction)} capitalize />', "<div>{String(raichuDetails.cyclisation_type || 'Linear')}</div>"), "'Linear'");
    expectSome(mutated('viewer', '<CellValue cell={cyclizationCell(prediction)} capitalize />', "<div>{cyclicSmiles.length ? 'Enzymatic Cyclic' : ''}</div>"), "'Enzymatic Cyclic'");
    expectSome(mutated('viewer', '<CellValue cell={monomersCell(prediction)} />', '<div>{prediction.predicted_monomer_sequence?.length || 0} units</div>'), '|| 0}');
    expectSome(mutated('ribbon', '{noEngine ? noEngine.ribbon : RIBBON_EMPTY}', 'No collinear assembly monomers predicted for this cluster.'), 'the ribbon words its empty text');
    expectSome(mutated('table', '{noEngine ? noEngine.domains : DOMAINS_EMPTY}', 'No catalytic adenylation (A) or acyltransferase (AT) domains detected in this cluster.'), 'the domain table words its empty text');
    // A cell stops reading the record, or a Bypassed cluster is worded as a Tier A one.
    expectOne(mutated('viewer', '{structureSubtitle(prediction)}', '{prediction.status}'), 'structureSubtitle');
    expectOne(mutated('viewer', '<CellValue cell={monomersCell(prediction)} />', '<div>1 unit</div>'), 'monomersCell');
    expectOne(mutated('viewer', '<CellValue cell={synthesisEngineCell(prediction)} />', '<div>{String(prediction.metadata?.engine)}</div>'), 'synthesisEngineCell');
    expectOne(mutated('viewer', ') : noEngine ? (', ') : false ? ('), 'BGC-MAP Match cell');
    expectOne(mutated('viewer', 'text-xs font-semibold text-slate-700 dark:text-slate-300 mt-1', 'text-sm font-bold text-slate-800 dark:text-slate-100 mt-0.5'), 'quiet dual-theme style');
    expectOne(mutated('viewer', '{breakAfterUnderscores(cell.text)}', '{cell.text}'), 'breaks after an underscore');
    expectOne(mutated('badge', "'max-w-full px-2.5 py-0.5 rounded-xl", "'max-w-full px-2.5 py-0.5 rounded-full"), 'rounded-xl box');
    expectOne(mutated('badge', "'max-w-full px-2.5", "'px-2.5"), 'rounded-xl box');
    expectOne(mutated('viewer', 'variant="badge"', 'variant="chip"'), 'badge variant');
    expectOne(mutated('viewer', '<div className="flex flex-wrap items-center gap-x-2 gap-y-1">', '<div className="flex items-center gap-2">'), 'wrap onto two rows');
    expectOne(mutated('ribbon', '{noEngine ? noEngine.ribbon : RIBBON_EMPTY}', '{RIBBON_EMPTY}'), 'ribbon: the empty text is the no-engine one');
    expectOne(mutated('ribbon', '{noEngine ? noEngine.ribbon : RIBBON_EMPTY}', '{noEngine?.domains ?? RIBBON_EMPTY}'), 'ribbon: the empty text is the no-engine one');
    expectOne(mutated('table', '{noEngine ? noEngine.domains : DOMAINS_EMPTY}', '{DOMAINS_EMPTY}'), 'table: the empty text is the no-engine one');
    expectOne(mutated('ribbon', '  noEngine: NoEngineWords | null;\n', '  noEngine?: NoEngineWords | null;\n'), 'ribbon: the noEngine prop is required');
    expectOne(mutated('table', '  noEngine: NoEngineWords | null;\n', '  noEngine?: NoEngineWords | null;\n'), 'table: the noEngine prop is required');
    expectOne(mutated('scorecard', '  noEngine: NoEngineWords | null;\n', '  noEngine?: NoEngineWords | null;\n'), 'scorecard: the noEngine prop is required');
    expectOne(mutated('scorecard', ') : !hasScore && noEngine ? (', ') : false ? ('), 'says BGC-MAP was not run');
    expectOne(mutated('scorecard', "noEngine ? 'Not Run' : 'Not Evaluated'", "'Not Evaluated'"), "'Not Run'");
    // T244: a component that spells the words itself (a route sentence, a "Not run:" cell, the old "bypassed" ones)
    expectSome(mutated('ribbon', '{noEngine ? noEngine.ribbon : RIBBON_EMPTY}', '{noEngine ? `The Chemical Structure step assembled no monomers for this cluster: the ${noEngine.route} route runs no structure engine.` : RIBBON_EMPTY}'), 'ribbon spells "route runs no structure engine"');
    expectSome(mutated('viewer', '{noEngine.notRun}', '{`Not run: ${noEngine.route}`}'), 'viewer spells "Not run: "');
    expectSome(mutated('scorecard', '{noEngine.bgcMap}', "{'BGC-MAP was not run on this cluster: it scores a predicted structure, and the Chemical Structure step predicted none for this bypassed cluster.'}"), 'scorecard spells "bypassed cluster"');
    expectSome(mutated('viewer', '{noEngine?.canvas ?? CANVAS_EMPTY}', "{noEngine ? 'No chemical scaffold was generated: the Chemical Structure step bypassed it.' : CANVAS_EMPTY}"), 'viewer spells "the Chemical Structure step bypassed"');
    expectOne(mutated('table', 'noEngine ? noEngine.domains : DOMAINS_EMPTY}', "noEngine ? noEngine.domains : DOMAINS_EMPTY}{noEngine && ' (it was bypassed)'}"), 'table spells "it was bypassed"');
    // The page: one definition handed down, no count of a search that did not happen.
    const ownDefinition = base.page.replace('const noEngine = noEngineWords(currentBgc.structure_prediction);', "const noEngine = currentBgc.structure_prediction?.tractability_tier === 'Bypassed' ? null : null;");
    assert.notStrictEqual(ownDefinition, base.page);
    const twice = tabFindings({ ...base, page: ownDefinition, others: { ...base.others, 'pages/VisualizerPage.tsx': ownDefinition } });
    expectSome(twice, 'the page reads the words from noEngineWords()');
    expectSome(twice, "pages/VisualizerPage.tsx compares the tier to 'Bypassed' itself");
    expectOne(mutated('page', 'count: noEngine ? undefined : currentBgc', 'count: currentBgc'), 'no domain count');
    expectOne(mutated('page', '                  noEngine={noEngine}\n                />', '                />'), 'hands noEngine to the BGC-MAP card');
    expectOne(mutated('page', '                noEngine={noEngine}\n                firstDrawable={firstDrawable}\n              />\n            )}\n\n            {currentBgc.structure_prediction?.a_domains', '                firstDrawable={firstDrawable}\n              />\n            )}\n\n            {currentBgc.structure_prediction?.a_domains'), 'hands noEngine to the BGC-MAP card');
    expectOne(mutated('page', '<ChemicalStructureViewer\n', "{bypassNote(currentBgc.structure_prediction) && null}<ChemicalStructureViewer\n"), 'leaves the note and its helper to the viewer');
    // A second definition of "bypassed" anywhere, and the words module reading the tier itself.
    const second = { ...base.others, 'components/discovery/Other.tsx': "const b = p.tractability_tier === 'Bypassed';" };
    expectSome(tabFindings({ ...base, others: second }), "components/discovery/Other.tsx compares the tier to 'Bypassed' itself");
  });

  it('notices when the producer or the guide moves from what the words say', () => {
    const base = { producer: producerSource, ripp: rippSource, models: modelsSource, guide: guideSource, record: recordModule, routing: routingSource };
    const expectOne = (findings, text) => assert.ok(findings.length === 1 && findings[0].includes(text), `expected one finding about "${text}", got ${JSON.stringify(findings)}`);
    const producerWith = (from, to) => {
      assert.ok(producerSource.includes(from), `mutation anchor missing in the producer: ${from}`);
      return groundsFindings({ ...base, producer: producerSource.replace(from, to) });
    };
    const guideWith = (from, to) => {
      assert.ok(guideSource.includes(from), `mutation anchor missing in the guide: ${from}`);
      return groundsFindings({ ...base, guide: guideSource.replaceAll(from, to) });
    };
    // The Bypassed record stops being the record of a locus that ran nothing: it starts harvesting, hunting or drawing.
    const bypassedHead = '    def _bypassed_record(';
    assert.ok(producerSource.includes(bypassedHead), 'the _bypassed_record builder was not found');
    const bodyStart = producerSource.indexOf('        if result is None:\n            metadata: dict[str, Any] = {"reason": TractabilityGate.REASON_ROUTE_FAILED}');
    assert.ok(bodyStart > producerSource.indexOf(bypassedHead), 'the start of the Bypassed record was not found');
    const bypassedWith = (line) => groundsFindings({ ...base, producer: producerSource.slice(0, bodyStart) + line + '\n' + producerSource.slice(bodyStart) });
    expectOne(bypassedWith('        all_catalytic_domains = self._specificity_domains(bgc)'), 'the Bypassed record calls the domain harvest');
    expectOne(bypassedWith('        hunt = FungalRippPrecursorHunter.hunt(None)'), 'the Bypassed record calls the RiPP hunter');
    expectOne(bypassedWith('        raichu = self._raichu.predict_structure(bgc=bgc)'), 'the Bypassed record calls RAIChU');
    expectOne(bypassedWith('        self._queue_bgc_map(None, bgc, None, None, False)'), 'the Bypassed record calls BGC-MAP');
    expectOne(producerWith('            prediction = self._bypassed_record(\n                bgc, evidence, result, routing_error, module_calls, engine, antismash_data, antismash_dir\n            )', '            prediction = self._partial_record(bgc, evidence, result, plan, maspr_file, engine, antismash_data, antismash_dir, **kwargs)'), 'no longer gives every route');
    // T237: the Bypassed record's predictor call is the NRPS module's alone
    expectOne(producerWith('                if plan.module_loci\n                else []', '                if plan.route\n                else []'), 'NRPS module of a fused PKS-NRPS');
    expectOne(producerWith('bgc, plan.module_loci, LOW_CONFIDENCE_NRPS_MODULE, maspr_file', 'bgc, plan.substrate_loci, LOW_CONFIDENCE_NRPS_MODULE, maspr_file'), 'NRPS module of a fused PKS-NRPS');
    expectOne(producerWith('if plan.assemble and not skip_bgc_map and prediction.predicted_structure_smiles:', 'if not skip_bgc_map and prediction.predicted_structure_smiles:'), 'BGC-MAP is no longer asked for an assembled SMILES only');
    expectOne(producerWith('"tools_executed": [t.name for t in self._tools]', '"tools": [t.name for t in self._tools]'), 'tools_executed');
    expectOne(producerWith('metadata["ripp_hunter_method"] = RIPP_HUNTER_METHOD if ripp_ran else METHOD_NOT_COMPUTED', 'metadata["ripp_hunter_method"] = RIPP_HUNTER_METHOD'), 'ripp_hunter_method');
    expectOne(producerWith('metadata["engine"] = RIPP_ENGINE if ripp_ran else engine', 'metadata["engine"] = "ripp_hunter_raichu" if ripp_ran else engine'), 'RIPP_ENGINE');
    // The RiPP record claims a field of RAIChU, which does not run for it.
    expectOne(producerWith('"source_mode": "fungal_ripp_hunter",', '"source_mode": "fungal_ripp_hunter",\n                        "is_cyclic": False,'), '"is_cyclic"');
    expectOne(producerWith('"source_mode": "fungal_ripp_hunter",', '"source_mode": "fungal_ripp_hunter",\n                        "raichu_version": "1.0.2",'), '"raichu_version"');
    expectOne(producerWith('details["cyclisation_type"] = getattr(cluster, "cyclisation_type", None)', 'details["cyclisation"] = getattr(cluster, "cyclisation_type", None)'), 'cyclisation_type');
    expectOne(groundsFindings({ ...base, ripp: rippSource.replace(/``is_cyclic`` is\s+always ``False``/g, 'is_cyclic varies') }), 'is_cyclic is always False');
    expectOne(groundsFindings({ ...base, models: modelsSource.replace('METHOD_NOT_COMPUTED = "not_computed"', 'METHOD_NOT_COMPUTED = "none"') }), 'METHOD_NOT_COMPUTED');
    expectOne(groundsFindings({ ...base, guide: '# a guide with no numbered sections' }), 'no section 2.3');
    expectOne(producerWith('whose locus route holds no structure engine (``B_HOMOLOGY``, ``B_CLASS``, ``REVIEW``, ``SKIP``)', 'whose locus route holds no structure engine (``B_HOMOLOGY``, ``B_CLASS``)'), 'holds no structure engine');
    expectOne(groundsFindings({ ...base, routing: routingSource.replace('    if locus_route != B_HOMOLOGY:\n        return ()', '    if locus_route not in (B_HOMOLOGY, B_CLASS):\n        return ()') }), 'nrps_module_loci');
    for (const [name, text] of Object.entries(base.record)) {
      expectOne(guideWith(text, `${text.slice(0, -1)}!`), `no longer quotes ${name}`);
    }
  });
});

// Shared by the T205 (RiPP precursor viewer) and T247 (BGC page header) scans: what in `source` can widen a narrow card.
const WRAP_TS = createRequire(import.meta.url)('typescript');
const TEXT_BREAKS = ['[overflow-wrap:anywhere]', 'break-all'];

/** What in `source` can widen a narrow card: a flex row of two texts that cannot wrap, a recorded text that cannot break. */
function textWrapFindings(source, label) {
  const ts = WRAP_TS;
  const sf = ts.createSourceFile('x.tsx', source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  const found = [];
  const line = (node) => sf.getLineAndCharacterOfPosition(node.getStart(sf)).line + 1;
  const opening = (node) => (ts.isJsxElement(node) ? node.openingElement : ts.isJsxSelfClosingElement(node) ? node : null);
  const tokensOf = (node) => {
    const attr = opening(node)?.attributes.properties.find((a) => ts.isJsxAttribute(a) && a.name.getText(sf) === 'className');
    if (!attr?.initializer) return [];
    const strings = [];
    const collect = (n) => {
      if (ts.isStringLiteralLike(n) || ts.isTemplateHead(n) || ts.isTemplateMiddle(n) || ts.isTemplateTail(n)) strings.push(n.text);
      ts.forEachChild(n, collect);
    };
    collect(attr.initializer);
    return strings.join(' ').split(/\s+/).filter(Boolean);
  };
  const hasJsx = (n) => {
    let hit = false;
    const look = (x) => {
      if (ts.isJsxElement(x) || ts.isJsxSelfClosingElement(x) || ts.isJsxFragment(x)) hit = true;
      else ts.forEachChild(x, look);
    };
    look(n);
    return hit;
  };
  // `{value}` that draws a recorded string: no JSX inside, not a bare space, not a count (`.length`).
  const isTextSlot = (n) => {
    if (!ts.isJsxExpression(n) || !n.expression || hasJsx(n.expression)) return false;
    if (ts.isStringLiteralLike(n.expression) && !n.expression.text.trim()) return false;
    return !/\.length$/.test(n.expression.getText(sf));
  };
  // What an element shows, not its attributes: `onClick={() => ...}` is no text (T247: the back button counted as a text before).
  const holdsText = (n) => {
    if (ts.isJsxAttributes(n)) return false;
    if (ts.isJsxText(n)) return n.getText(sf).trim() !== '';
    if (isTextSlot(n)) return true;
    let hit = false;
    ts.forEachChild(n, (c) => {
      if (!hit && holdsText(c)) hit = true;
    });
    return hit;
  };
  const visit = (node, ancestors) => {
    const tokens = tokensOf(node);
    if (ts.isJsxElement(node)) {
      if (tokens.includes('flex-wrap') && tokens.includes('shrink-0')) {
        found.push(`${label}:${line(node)}: a flex-wrap row never carries shrink-0 (it keeps its one-line width and cannot wrap, T171)`);
      }
      if (tokens.includes('flex') && !tokens.includes('flex-col')) {
        const textChildren = node.children.filter((c) => holdsText(c));
        if (textChildren.length >= 2 && !tokens.includes('flex-wrap')) {
          found.push(`${label}:${line(node)}: a flex row with ${textChildren.length} text-bearing children has no flex-wrap: their minimum widths add up past a 320 px card`);
        }
      }
      for (const child of node.children) {
        if (isTextSlot(child) && ![node, ...ancestors].some((el) => tokensOf(el).some((t) => TEXT_BREAKS.includes(t)))) {
          found.push(`${label}:${line(child)}: {${child.expression.getText(sf).replace(/\s+/g, ' ').slice(0, 50)}} is recorded text in an element that cannot break it anywhere: [overflow-wrap:anywhere] on it or an ancestor`);
        }
      }
    }
    ts.forEachChild(node, (c) => visit(c, ts.isJsxElement(node) ? [node, ...ancestors] : ancestors));
  };
  visit(sf, []);
  return found;
}

describe('The RiPP precursor viewer wraps every row that holds text and breaks every recorded text anywhere, so the BGC page of a RiPP cluster fits 320 px (T205)', () => {
  // Measured on the base build (headless Chrome, `documentElement.scrollWidth` against `clientWidth`, mobile emulation on and off): the
  // Chemical Structure tab of the demo's Tier A RiPP cluster (BGC_002) was 335 px wide at 320 px. The viewer's header was ONE nowrap flex row:
  // [icon + title + family pill] [cleavage text]. The title wrapped to four lines and the pill to two (each at its longest word), the
  // cleavage text to four (88 px), and 209 + 88 px of minimum widths do not fit the card's 240 px, so the row ended at 335. With a
  // long recorded token (a family or cleavage name, a core peptide, an error path, a machinery keyword) the page went to 850-1,413 px:
  // those texts had no break opportunity. The fix is what T171 did for the Progress page: rows that hold text wrap, recorded text
  // breaks anywhere, nothing is clipped. This scan reads the viewer with the TypeScript compiler (the same one the T175 and T157
  // scans use) and fails the combination that made the page wide.
  const viewerPath = path.join(webSrcDir, 'components', 'structure', 'RippPrecursorViewer.tsx');
  const viewer = fs.readFileSync(viewerPath, 'utf-8');
  const wrapFindings = textWrapFindings;

  const tokens = (classes) => classes.split(/\s+/).filter(Boolean);
  const classOfFirst = (pattern, what) => {
    const m = viewer.match(pattern);
    assert.ok(m, `${what} must stay in RippPrecursorViewer: ${pattern}`);
    return tokens(m[1]);
  };

  it('has no row of texts that cannot wrap, no recorded text that cannot break, and no wrapping row with shrink-0', () => {
    assert.deepStrictEqual(wrapFindings(viewer, 'RippPrecursorViewer.tsx'), []);
  });

  it('keeps the header in reading order: the icon stays with the title, the family pill is a box, the cleavage text breaks anywhere', () => {
    // The icon and the title are one non-wrapping unit, so a wrapped header never leaves the icon alone on a row.
    assert.match(viewer, /<div className="flex items-center gap-2">\s*<Scissors className="[^"]*\bshrink-0\b[^"]*" \/>\s*<h4/);
    const header = classOfFirst(/<div className="(flex flex-wrap items-center justify-between[^"]*)">\s*<div className="flex min-w-0/, 'the header row');
    for (const token of ['flex-wrap', 'justify-between', 'gap-x-3', 'gap-y-1.5']) assert.ok(header.includes(token), `header row: ${token}`);
    const group = classOfFirst(/<div className="(flex min-w-0[^"]*)">\s*<div className="flex items-center gap-2">/, 'the title and pill group');
    for (const token of ['min-w-0', 'max-w-full', 'flex-wrap']) assert.ok(group.includes(token), `title and pill group: ${token}`);
    // The pill is a rounded box that can hold two lines (rounded-full made a two-line pill an oval, T203), never wider than its row.
    const pill = classOfFirst(/<span className="([^"]*)">\s*\{rippFamily \?/, 'the family pill');
    for (const token of ['max-w-full', 'rounded-xl', '[overflow-wrap:anywhere]']) assert.ok(pill.includes(token), `family pill: ${token}`);
    assert.ok(!pill.includes('rounded-full'), 'a family pill that wraps is not an oval');
    const chip = classOfFirst(/<span className="([^"]*)">\s*Cleavage hypothesis:/, 'the cleavage text');
    for (const token of ['min-w-0', 'max-w-full', '[overflow-wrap:anywhere]']) assert.ok(chip.includes(token), `cleavage text: ${token}`);
  });

  it('fixes the width at its source: nothing in the viewer hides or clips its overflow', () => {
    assert.doesNotMatch(viewer, /overflow-(?:x-)?(?:hidden|clip)|\btruncate\b|text-ellipsis/);
  });

  it('flags a viewer whose header cannot wrap or whose recorded text cannot break (the scan itself)', () => {
    const findingsWith = (from, to) => {
      assert.ok(viewer.includes(from), `mutation anchor missing: ${from} (the source no longer has this shape: the test above says why)`);
      return wrapFindings(viewer.replace(from, to), 'x');
    };
    const expectOne = (from, to, text) => {
      const found = findingsWith(from, to);
      assert.ok(found.length === 1 && found[0].includes(text), `expected one finding about "${text}", got ${JSON.stringify(found)}`);
    };
    const expectSome = (from, to, text) => {
      const found = findingsWith(from, to);
      assert.ok(found.some((f) => f.includes(text)), `expected a finding about "${text}", got ${JSON.stringify(found)}`);
    };
    // The shape found on the base: one nowrap row of [icon, title, pill] and a cleavage text, none of it able to break a recorded word.
    const before = `<div className="flex items-center justify-between mb-3">
      <div className="flex items-center gap-2"><Scissors className="w-4 h-4" /><h4>Title</h4>
        <span className="px-2 py-0.5 rounded-full text-xs">{rippFamily ? \`\${rippFamily} (hypothesis)\` : 'Family not determined'}</span></div>
      <span className="text-xs font-mono">Cleavage hypothesis: {cleavageHypothesis ?? 'not determined'}</span></div>`;
    const oldFindings = wrapFindings(`const x = (${before});`, 'before');
    assert.strictEqual(oldFindings.filter((f) => /no flex-wrap/.test(f)).length, 2, JSON.stringify(oldFindings));
    assert.strictEqual(oldFindings.filter((f) => /recorded text/.test(f)).length, 2, JSON.stringify(oldFindings));
    // The header row, the title/pill group, the sequence row and its legend each lose their wrap.
    expectOne('flex flex-wrap items-center justify-between gap-x-3 gap-y-1.5 mb-3', 'flex items-center justify-between gap-x-3 gap-y-1.5 mb-3', 'no flex-wrap');
    expectOne('flex min-w-0 max-w-full flex-wrap items-center gap-x-2 gap-y-1.5', 'flex min-w-0 max-w-full items-center gap-x-2 gap-y-1.5', 'no flex-wrap');
    expectOne('flex flex-wrap items-center justify-between gap-x-3 gap-y-1">', 'flex items-center justify-between gap-x-3 gap-y-1">', 'no flex-wrap');
    expectOne('flex flex-wrap items-center gap-x-3 gap-y-1">', 'flex items-center gap-x-3 gap-y-1">', 'no flex-wrap');
    // A wrapping row that cannot shrink keeps its one-line width.
    expectOne('flex flex-wrap items-center justify-between gap-x-3 gap-y-1.5 mb-3', 'flex flex-wrap shrink-0 items-center justify-between gap-x-3 gap-y-1.5 mb-3', 'shrink-0');
    // Each recorded text loses its break opportunity, one at a time.
    expectOne('border border-emerald-300 dark:border-emerald-700 [overflow-wrap:anywhere]', 'border border-emerald-300 dark:border-emerald-700', 'rippFamily');
    expectOne('font-mono [overflow-wrap:anywhere]">\n          Cleavage', 'font-mono">\n          Cleavage', 'cleavageHypothesis');
    expectOne('text-caption text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]', 'text-caption text-slate-600 dark:text-slate-400', 'hunterMethod');
    expectOne('dark:text-emerald-400 [overflow-wrap:anywhere]', 'dark:text-emerald-400', 'corePeptide');
    expectOne('text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]">\n              {searchError', 'text-slate-600 dark:text-slate-400">\n              {searchError', 'searchError');
    expectOne('font-mono font-medium [overflow-wrap:anywhere]', 'font-mono font-medium', '{m}');
    // The sequence box breaks its letters anywhere: without it the leader, the core, the follower and the whole precursor are findings.
    for (const slot of ['leaderSeq', 'corePeptide', 'followerSeq', 'fullPrecursor']) expectSome(' break-all leading-relaxed', ' leading-relaxed', slot);
    // A new row of two texts, or a new recorded text, is refused wherever it is added to the card.
    expectOne('      {/* Detected Machinery Enzymes */}', '      <div className="flex items-center justify-between"><span>a</span><span>b</span></div>\n      {/* Detected Machinery Enzymes */}', 'no flex-wrap');
    expectOne('      {/* Detected Machinery Enzymes */}', '      <p className="text-xs">{details.note}</p>\n      {/* Detected Machinery Enzymes */}', 'details.note');
    // What is not recorded text is left alone: a count, a bare space, a literal.
    assert.deepStrictEqual(wrapFindings('const x = (<p className="text-xs">{n.length} aa{\' \'}x</p>);', 'x'), []);
  });
});

describe('A gene whose arrow has no room for its locus tag has none, selected, hovered or focused too, and is still named elsewhere (T207)', () => {
  // T178 kept the tag of a selected or hovered gene "whatever the room": squeezed to 8 px and centred on its body, over the arrows beside it
  // (1 gene at 768 px, 5 at 390 and 7 at 320 of the demo's BGCs once T197 drew the canvas as wide as its card). The user decided on
  // 2026-10-07 to leave it out under `TAG_MIN_ROOM` (8 px). The rule is utils/trackLayout `placeLocusTag` (web/src/tests/trackLayout.test.mjs
  // holds its oracle); this scan pins that it stays the one place that decides, that a gene is told to it by the body of its drawn arrow, and
  // that what names the gene when its arrow has no tag is still there: the arrow's accessible name, the popover of a hover or a focus, the
  // gene panel's heading (the selection opens it, T193) and the gene table's row.
  const layoutSource = fs.readFileSync(path.join(webSrcDir, 'utils', 'trackLayout.ts'), 'utf-8');
  const trackSource = fs.readFileSync(path.join(webSrcDir, 'components', 'visualizer', 'GenomicTrackCanvas.tsx'), 'utf-8');
  const tableSource = fs.readFileSync(path.join(webSrcDir, 'components', 'inspector', 'GeneFeatureTable.tsx'), 'utf-8');
  const stripComments = (source) => source.replace(/^\s*\/\/.*$/gm, '').replace(/\/\*[\s\S]*?\*\//g, '');

  function tagFindings({ layout, track, table }) {
    const found = [];
    const code = stripComments(layout);
    const fnAt = code.indexOf('export function placeLocusTag(');
    const fn = code.slice(fnAt, code.indexOf('// ----', fnAt));
    if (fnAt < 0 || fn.length < 300) found.push('placeLocusTag is found (and is not empty)');
    if (!/export const TAG_MIN_ROOM = 8;/.test(code)) found.push('TAG_MIN_ROOM is 8: the least room a tag is drawn in, selected or not');
    if (!/export const TAG_BODY_PADDING = 4;/.test(code)) found.push('TAG_BODY_PADDING is 4: the body of an arrow is the arrow less its head and 4 px');
    if (!/return \{ centre: arrow\.centerX, room: xRight - xLeft - arrow\.headWidth - TAG_BODY_PADDING \};/.test(code)) {
      found.push('tagBodyOf reads the room from the width the outline spans (xRight - xLeft), not from the laid-out width, which is at least 12 px');
    }
    if (!/const room = cut \? visible\.x2 - visible\.x1 : body\.room;\s*if \(room < TAG_MIN_ROOM\) return null;\s*if \(room < TAG_MIN_SHOWN_ROOM && !forced\) return null;/.test(fn)) {
      found.push('placeLocusTag returns null under TAG_MIN_ROOM, before the thresholds that `forced` relaxes, on the room of the part of the body in the canvas (the body itself when it is not cut), forced or not');
    }
    if (/Math\.max\(TAG_MIN_ROOM/.test(code)) found.push('no room is raised to TAG_MIN_ROOM: that is how T178 kept a tag no arrow had room for');
    // `forced` decides only whether a tag with little room is kept; the two thresholds are the only places it is read.
    const reads = (fn.match(/\bforced\b/g) ?? []).length;
    if (reads !== 3 || !/room < TAG_MIN_SHOWN_ROOM && !forced\) return null;/.test(fn) || !/squeezed && room < TAG_MIN_SQUEEZED_ROOM && !forced\) return null;/.test(fn)) {
      found.push('placeLocusTag reads `forced` in its signature and the two thresholds only (a forced gene never skips the least room)');
    }

    // The component: one <text> draws a tag, from the placement; the rule is not repeated in it.
    const trackCode = stripComments(track);
    const tagsAt = track.indexOf('Track 1 Locus Tag Labels');
    const tags = stripComments(track.slice(tagsAt, track.indexOf('Track 2: starfish candidate captains', tagsAt)));
    if (tagsAt < 0 || tags.length < 500) found.push('the Track 1 locus tag group is found (and is not empty)');
    if (!/const shape = geneArrowShape\(xLeft, xRight, 0, arrowHeight, gene\.strand\);/.test(tags)) found.push('the tag reads the shape of the arrow the outline is drawn as');
    if (!/const tag = placeLocusTag\(tagBodyOf\(shape, xLeft, xRight\), naturalTextWidth, tagArea, isSel \|\| isHov\);\s*if \(!tag\) return null;/.test(tags)) {
      found.push('the tag is drawn only when placeLocusTag gives one, from the body of its arrow, with the selected / hovered flag as the only thing that is passed on');
    }
    if ((tags.match(/>\s*\{gene\.locus_tag\}\s*<\/text>/g) ?? []).length !== 1 || (tags.match(/<text\b/g) ?? []).length !== 1) found.push('the locus tag is written in one <text>, the placed one');
    if (/TAG_MIN_|\bTAG_BODY_PADDING\b/.test(trackCode)) found.push('the canvas does not repeat the rule: no TAG_MIN_* or TAG_BODY_PADDING in it');
    if (/\bisSel\b|\bisHov\b/.test(tags.replace(/const isSel = [^;]*;|const isHov = [^;]*;|isSel \|\| isHov\)|fontWeight=\{isSel \|\| isHov \? '800' : '700'\}/g, ''))) {
      found.push('a selected or hovered gene is given no tag of its own: isSel / isHov only weight the text and are passed to placeLocusTag');
    }

    // What names a gene whose arrow has no tag.
    const arrowAt = track.indexOf('const GeneArrow');
    const arrow = track.slice(arrowAt, track.indexOf('GeneArrow.displayName', arrowAt));
    if (!/const name = gene\.gene_name \|\| gene\.locus_tag;/.test(arrow)) found.push('the arrow\'s accessible name starts with the gene name, or the locus tag when it has none');
    // T310: a gene the input gave no product says so in the helper's words, never "uncharacterized protein"
    if (!/const label = `\$\{name\}, \$\{roleCol\.named\}, \$\{gene\.product \|\| NO_PRODUCT_RECORDED\}, \$\{gene\.start\.toLocaleString\(\)\} to \$\{gene\.end\.toLocaleString\(\)\} bp, \$\{strandWords\(gene\.strand\)\}`;/.test(arrow)) {
      found.push('the arrow\'s accessible name is the name, the role with its source (T371), product, coordinates and strand');
    }
    if (!/role="button"\s+tabIndex=\{tabIndex\}\s+aria-label=\{label\}\s+aria-current=\{isSelected \? 'true' : undefined\}/.test(arrow)) found.push('the arrow is a role="button" with that aria-label and aria-current while it is the selected one');
    if (!/\{hoveredGene && \(\s*<div\s+className="absolute z-50 pointer-events-none/.test(track)) found.push('a hovered or focused gene shows its popover');
    if (!/\{hoveredGene\.gene_name \|\| hoveredGene\.locus_tag\}/.test(track)) found.push('the popover is titled with the gene name, or the locus tag when it has none');
    if (!/\(gene: GeneFeature, element: SVGGElement\) => \{\s*setHoveredGene\(gene\);/.test(track)) found.push('a focused gene shows the popover a hovered one shows (handleGeneFocus sets hoveredGene)');
    if (!/<h4[^>]*>\s*<span[^>]*>\{selectedGene\.locus_tag\}<\/span>/.test(table)) found.push('the gene panel\'s heading starts with the selected gene\'s locus tag');
    if (!/\{gene\.gene_name && \(\s*<div className="text-xs text-slate-600 dark:text-slate-400 font-normal">\{gene\.locus_tag\}<\/div>\s*\)\}/.test(table)) found.push('the gene table prints the locus tag of a named gene under its name');
    return found;
  }

  const real = { layout: layoutSource, track: trackSource, table: tableSource };

  it('draws a locus tag only where placeLocusTag puts one, and never raises a body\'s room to the least for a selected, hovered or focused gene', () => {
    assert.deepStrictEqual(tagFindings(real), []);
  });

  it('keeps naming a gene whose arrow has no tag: its accessible name, its popover, the gene panel heading and the gene table', () => {
    // The selection opens the gene panel (the page's selectGeneAndShow is pinned by the T193 scan above), a hover and a keyboard focus open
    // the popover, and zooming in widens the arrow until it has the room.
    assert.match(fs.readFileSync(path.join(webSrcDir, 'pages', 'VisualizerPage.tsx'), 'utf-8'), /const selectGeneAndShow = \(gene: GeneFeature\) => \{\s*setSelectedGene\(gene\);\s*setActiveTab\('genes'\);\s*\};/);
    assert.match(trackSource, /aria-label="Zoom in genomic track"/);
    // The Help page says so, in the words of the rule (the least room, the three ways to the locus tag).
    const help = fs.readFileSync(path.join(webSrcDir, 'pages', 'HelpPage.tsx'), 'utf-8');
    assert.match(help, /An arrow carries its locus tag only when its body \(the arrow without its head\) is wide enough to hold it, and a narrower gene has none, selected or not\. Hover it or Tab onto it for its popover, select it \(click, Enter or Space\) to open it in the gene panel with its locus tag, or zoom in until the arrow is wide enough\./);
  });

  it('flags a rule that keeps a tag no arrow has room for, repeats it in the canvas, or loses a way to name the gene (the scan itself)', () => {
    const mutate = (which, from, to) => {
      assert.ok(real[which].includes(from), `mutation anchor missing: ${from}`);
      return tagFindings({ ...real, [which]: real[which].replace(from, to) });
    };
    const only = (findings, text) => assert.ok(findings.length === 1 && findings[0].includes(text), `expected one finding about "${text}", got ${JSON.stringify(findings)}`);
    const some = (findings, text) => assert.ok(findings.some((f) => f.includes(text)), `expected a finding about "${text}", got ${JSON.stringify(findings)}`);
    some(mutate('layout', 'if (room < TAG_MIN_ROOM) return null;', 'if (room < TAG_MIN_ROOM && !forced) return null;'), 'forced or not');
    only(mutate('layout', 'if (room < TAG_MIN_ROOM) return null;\n', ''), 'forced or not');
    some(mutate('layout', 'const room = cut ? visible.x2 - visible.x1 : body.room;', 'const room = cut ? Math.max(TAG_MIN_ROOM, visible.x2 - visible.x1) : body.room;'), 'forced or not');
    only(mutate('layout', 'const region = { x1: body.centre - body.room / 2, x2: body.centre + body.room / 2 };', 'const region = { x1: body.centre - Math.max(TAG_MIN_ROOM, body.room) / 2, x2: body.centre + Math.max(TAG_MIN_ROOM, body.room) / 2 };'), 'no room is raised');
    some(mutate('layout', 'if (room < TAG_MIN_SHOWN_ROOM && !forced) return null;', 'if (room < TAG_MIN_SHOWN_ROOM) return null;'), '`forced`');
    some(mutate('layout', 'if (room < TAG_MIN_SHOWN_ROOM && !forced) return null;', 'if (room < TAG_MIN_SHOWN_ROOM && !forced && natural > 0) return null;'), '`forced`');
    only(mutate('layout', 'export const TAG_MIN_ROOM = 8;', 'export const TAG_MIN_ROOM = 0;'), 'TAG_MIN_ROOM is 8');
    only(mutate('layout', 'export const TAG_BODY_PADDING = 4;', 'export const TAG_BODY_PADDING = 0;'), 'TAG_BODY_PADDING is 4');
    only(mutate('layout', 'room: xRight - xLeft - arrow.headWidth - TAG_BODY_PADDING', 'room: Math.max(12, xRight - xLeft) - arrow.headWidth - TAG_BODY_PADDING'), 'tagBodyOf reads');
    only(mutate('track', 'placeLocusTag(tagBodyOf(shape, xLeft, xRight), naturalTextWidth, tagArea, isSel || isHov);', 'placeLocusTag(tagBodyOf(shape, xLeft, xRight), naturalTextWidth, tagArea, true);'), 'drawn only when placeLocusTag');
    some(mutate('track', 'if (!tag) return null;', 'if (!tag && !isSel) return null;'), 'drawn only when placeLocusTag');
    only(mutate('track', 'const shape = geneArrowShape(xLeft, xRight, 0, arrowHeight, gene.strand);', 'const shape = geneArrowShape(xLeft, Math.max(xRight, xLeft + 12), 0, arrowHeight, gene.strand);'), 'shape of the arrow');
    only(mutate('track', "fontWeight={isSel || isHov ? '800' : '700'}", "fontWeight={isSel || isHov ? '800' : '700'} data-forced={isSel}"), 'no tag of its own');
    only(mutate('track', '  placeLocusTag,\n', '  placeLocusTag,\n  TAG_MIN_ROOM,\n'), 'does not repeat the rule');
    only(mutate('track', 'const name = gene.gene_name || gene.locus_tag;', 'const name = gene.gene_name;'), 'accessible name starts');
    only(mutate('track', 'aria-label={label}\n', ''), 'role="button"');
    only(mutate('track', '{hoveredGene.gene_name || hoveredGene.locus_tag}', '{hoveredGene.gene_name}'), 'popover is titled');
    only(mutate('track', '      setHoveredGene(gene);\n      setFocusRingTag', '      setFocusRingTag'), 'focused gene shows the popover');
    only(mutate('table', '<span className="[overflow-wrap:anywhere]">{selectedGene.locus_tag}</span>', '<span className="[overflow-wrap:anywhere]">{selectedGene.gene_name}</span>'), 'gene panel');
    only(mutate('table', '<div className="text-xs text-slate-600 dark:text-slate-400 font-normal">{gene.locus_tag}</div>', ''), 'gene table prints');
    // A tag written a second time, outside the placement, is refused.
    only(mutate('track', '{gene.locus_tag}\n              </text>', '{gene.locus_tag}\n              </text>\n              <text x={0}>{gene.locus_tag}</text>'), 'one <text>');
  });
});

describe('A figure that follows the screen is exported at one reference frame, not at the frame of the window (T202)', () => {
  // The GCF network (T187: text sized from its measured scale), the genomic track (T197) and the chemical-space scatter (T201: a canvas as wide
  // as its card) draw their live layout from the window, and their export used to clone it: the network's labels were stamped 15.81 units
  // from a 1280 px page and 45.51 from a 390 px one, the track was a 314-unit canvas from a phone-width window, the scatter 316 x 190. Each now
  // draws a SECOND instance of its SVG for the export, off screen and for one synchronous task (`components/common/ReferenceFrame`:
  // `flushSync` in, `flushSync` out in a `finally`), from the same state at the reference frame of `utils/exportFrame`, and the exporter clones
  // that. This scan pins the mechanism, what each figure gives the reference instance, and what it must not do (register a ref the live
  // figure's keyboard owns, draw a focus ring), and it fails a figure that follows the screen and has an ExportButton with no reference frame.
  const read = (...parts) => fs.readFileSync(path.join(webSrcDir, ...parts), 'utf-8');
  const sources = () => ({
    host: read('components', 'common', 'ReferenceFrame.tsx'),
    button: read('components', 'common', 'ExportButton.tsx'),
    gcf: read('components', 'network', 'GcfNetworkGraph.tsx'),
    track: read('components', 'visualizer', 'GenomicTrackCanvas.tsx'),
    scatter: read('components', 'discovery', 'ChemicalSpaceScatter.tsx'),
    frame: read('utils', 'exportFrame.ts'),
  });

  function referenceFindings(files) {
    const found = [];
    const need = (code, re, why) => {
      if (!re.test(code)) found.push(why);
    };
    const refuse = (code, re, why) => {
      if (re.test(code)) found.push(why);
    };
    const { host, button, gcf, track, scatter, frame } = files;

    // (1) the mechanism: in and out in one synchronous task, never a silent export of the live figure at the window's scale
    need(host, /import \{ createPortal, flushSync \} from 'react-dom';/, 'the host is a portal and the instance is mounted with flushSync');
    need(host, /enter: \(\) => \{\s*flushSync\(\(\) => setActive\(true\)\);\s*const svg = svgRef\.current;\s*if \(!svg\) \{\s*flushSync\(\(\) => setActive\(false\)\);\s*throw new Error\(/, 'enter() mounts the instance synchronously and throws, after unmounting it, when it did not mount (never a silent export of the live figure)');
    need(host, /release: \(\) => \{\s*flushSync\(\(\) => setActive\(false\)\);\s*\}/, 'release() unmounts it synchronously');
    need(host, /createPortal\(\s*<div data-export-reference="" aria-hidden="true" ref=\{\(host\) => host\?\.setAttribute\('inert', ''\)\} style=\{HOST_STYLE\}>[\s\S]*?document\.body\s*\)/, 'the host is a body child, aria-hidden and inert');
    const style = host.match(/const HOST_STYLE: CSSProperties = \{([^}]*)\};/)?.[1] ?? '';
    need(style, /position: 'fixed',/, 'the host is fixed: out of flow, so it moves nothing in the page');
    need(style, /left: -100000,/, 'the host is far left of the viewport');
    need(style, /pointerEvents: 'none',/, 'the host takes no pointer');
    refuse(style, /visibility|display|opacity|clip|overflow/, 'the host is rendered (not hidden, transparent or clipped): the exporter measures what the figure draws');
    need(host, /export function useReferenceFrame\(\): ReferenceFrame/, 'the figures use one hook');
    // (2) the button: the instance is read in a try, released in a finally, for the SVG and the PNG alike
    need(button, /referenceFrame\?: ReferenceFrameControl;/, 'the button takes the figure\'s reference frame');
    need(button, /const svg = referenceFrame\.enter\(\);\s*try \{\s*return use\(svg\);\s*\} finally \{\s*referenceFrame\.release\(\);\s*\}/, 'the reference instance is entered, read in a try and released in a finally');
    need(button, /withFigure\(\(svg\) => exportSvg\(svg, /, 'the SVG export reads the figure through withFigure');
    need(button, /await withFigure\(\(svg\) => exportPng\(svg, /, 'the PNG export reads the figure through withFigure (the sheet is built before exportPng returns its promise)');
    refuse(button, /exportSvg\(targetRef\.current|exportPng\(targetRef\.current/, 'no export reads the live figure directly');
    // (3) the reference frame is a constant, never read from the window
    need(frame, /export const REFERENCE_PX_PER_UNIT = 1;/, 'the reference scale is one CSS px per unit');
    // (4) the three figures
    const figures = [
      ['the GCF network', gcf, 'renderSvg', /width=\{live \? '100%' : viewBoxW\}\s+height=\{live \? '100%' : viewBoxH\}/, /referenceFrame = reference\.active \? frameAt\(REFERENCE_PX_PER_UNIT, layoutLabelsAt\(REFERENCE_PX_PER_UNIT\)\) : null;/, 'frameAt(REFERENCE_PX_PER_UNIT, layoutLabelsAt(REFERENCE_PX_PER_UNIT))'],
      ['the genomic track', track, 'renderCanvas', /width=\{live \? '100%' : canvasWidth\}\s+height=\{totalSvgHeight\}/, /frameAt\(TRACK_REFERENCE_WIDTH, REFERENCE_PX_PER_UNIT, referenceText, svgTextMetrics\(REFERENCE_PX_PER_UNIT\), exportedView, \(bp\) =>\s*bpToCanvasX\(exportedView, TRACK_REFERENCE_WIDTH, bp\)/, 'frameAt(TRACK_REFERENCE_WIDTH, REFERENCE_PX_PER_UNIT, ...)'],
      ['the chemical-space scatter', scatter, 'renderPlot', /width=\{live \? undefined : canvas\.width\}\s+height=\{canvas\.height\}/, /frameAt\(\s*scatterCanvasFor\(SCATTER_REFERENCE_WIDTH\),\s*svgTextMetrics\(REFERENCE_PX_PER_UNIT\),\s*svgTextMetrics\(REFERENCE_PX_PER_UNIT, TITLE_PX\)\s*\)/, 'frameAt(scatterCanvasFor(SCATTER_REFERENCE_WIDTH), svgTextMetrics(REFERENCE_PX_PER_UNIT) ...)'],
    ];
    for (const [name, code, render, sized, constants, constantsText] of figures) {
      // the reference instance is as many px wide as its viewBox is units, so it is drawn at scale exactly 1 wherever it sits
      need(code, sized, `${name}'s reference instance is as wide in px as its viewBox is in units (scale 1), the live figure's box is the page's`);
      need(code, /const reference = useReferenceFrame\(\);/, `${name} has a reference frame (useReferenceFrame)`);
      need(code, /<ExportButton\s+targetRef=\{svgRef\}\s+referenceFrame=\{reference\.control\}/, `${name} gives its ExportButton the control of its reference instance`);
      need(code, new RegExp(`<ReferenceHost active=\\{reference\\.active\\}>[^\\n]*${render}\\(\\w+(?:\\(\\))?, 'reference'\\)`), `${name} draws its reference instance with ${render}(frame, 'reference') inside <ReferenceHost active={reference.active}>`);
      need(code, new RegExp(`\\{${render}\\(frame, 'live'\\)\\}`), `${name} draws the live figure with the same ${render}(frame, 'live')`);
      need(code, new RegExp(`const ${render} = \\(frame: \\w+, mode: 'live' \\| 'reference'\\) => \\{\\s*const live = mode === 'live';`), `${name} has one render function for both modes`);
      need(code, /ref=\{live \? svgRef : reference\.svgRef\}/, `${name}'s live SVG keeps svgRef (the measured one) and the reference instance has its own`);
      need(code, constants, `${name}'s reference instance is laid out at ${constantsText}`);
      need(code, /import \{ REFERENCE_PX_PER_UNIT(?:, referenceView)? \} from '\.\.\/\.\.\/utils\/exportFrame';/, `${name} reads the reference scale from utils/exportFrame`);
      need(code, /import \{ ReferenceHost, useReferenceFrame \} from '\.\.\/common\/ReferenceFrame';/, `${name} imports the host and the hook`);
    }
    need(gcf, /ref=\{\s*live\s*\? \(element\) => \{\s*if \(element\) nodeRefs\.current\.set\(node\.id, element\);\s*else nodeRefs\.current\.delete\(node\.id\);\s*\}\s*: undefined\s*\}/, 'the GCF reference instance registers no node ref: a second registration would replace the live node\'s, and removing it would delete it');
    need(track, /registerRef=\{live \? registerGeneRef : ignoreGeneRef\}/, 'the track\'s reference instance registers no gene ref (the live arrows\' refs are the keyboard\'s)');
    need(track, /const ignoreGeneRef = \(\) => undefined;/, 'the no-op ref');
    need(track, /const REFERENCE_CLIP_SUFFIX = 'export';/, 'the reference instance\'s clip path ids are fixed, so the file is the same each time (useId counts up)');
    need(track, /const exportedView = referenceView\(viewport, \{ start: standardStart, end: standardEnd \}, \{ start: referenceStandard\.start, end: referenceStandard\.end \}\);/, 'the reference instance draws the page\'s view, the default one as the reference canvas\'s default');
    need(track, /const referenceStandard = defaultViewAt\(TRACK_REFERENCE_WIDTH, referenceText\);/, 'the reference canvas\'s default view comes from the same function as the live one');
    need(track, /const captainsInView = contigCaptains\.some\(\(c\) => c\.end >= exportedView\.start && c\.start <= exportedView\.end\);/, 'the export\'s legend is written for the view the export draws (the page\'s default view follows its card: a captain can be in the exported view and out of the page\'s)');
    refuse(track, /const referenceFrame = \(\): TrackFrame =>[^;]*(?:canvasWidth|pxPerUnit|textMetrics|tagMetrics)\b/, 'the track\'s reference frame reads nothing of the live canvas width, scale or metrics');
    refuse(gcf, /referenceFrame = reference\.active \? frameAt\((?!REFERENCE_PX_PER_UNIT)/, 'the GCF reference frame is built from the reference scale');
    // (5) a figure that follows the screen exports at a reference frame: any file with an ExportButton that measures its box or its scale
    return found;
  }

  function followsTheScreenFindings(entries) {
    const found = [];
    for (const { file, code } of entries) {
      if (!/<ExportButton\b/.test(code)) continue;
      const followsScreen = /\buseSvgPxPerUnit\(|\buseElementWidth\(/.test(code);
      const hasReference = /<ExportButton[^>]*\breferenceFrame=\{/.test(code) || /<ExportButton\s[\s\S]*?referenceFrame=\{reference\.control\}/.test(code);
      if (followsScreen && !hasReference) found.push(`${file}: it measures its box or its scale and exports its live SVG: give the ExportButton a referenceFrame (the export then does not depend on the window)`);
    }
    return found;
  }

  it('draws the export from a reference instance of each figure that follows the screen, entered and released in one task, at the reference frame', () => {
    assert.deepStrictEqual(referenceFindings(sources()), []);
  });

  it('exports every other figure as it always did, and fails a new figure that measures the screen and has no reference frame', () => {
    const entries = getAllFiles(webSrcDir, ['.tsx'])
      .filter((file) => !file.includes(`${path.sep}tests${path.sep}`))
      .map((file) => ({ file: path.relative(webSrcDir, file).split(path.sep).join('/'), code: fs.readFileSync(file, 'utf-8') }));
    assert.deepStrictEqual(followsTheScreenFindings(entries), []);
    // the scan meets the three: they measure the screen and have an ExportButton
    const measuring = entries.filter((e) => /<ExportButton\b/.test(e.code) && /\buseSvgPxPerUnit\(|\buseElementWidth\(/.test(e.code)).map((e) => e.file).sort();
    assert.deepStrictEqual(measuring, [
      'components/discovery/ChemicalSpaceScatter.tsx',
      'components/network/GcfNetworkGraph.tsx',
      'components/visualizer/GenomicTrackCanvas.tsx',
    ]);
    // the six that draw in fixed units have none: their live SVG is what they export
    const fixed = entries.filter((e) => /<ExportButton\b/.test(e.code) && !measuring.includes(e.file) && e.file !== 'components/common/ExportButton.tsx');
    assert.ok(fixed.length >= 6, `the figures that export their live SVG (${fixed.map((e) => e.file).join(', ')})`);
    for (const e of fixed) assert.doesNotMatch(e.code, /referenceFrame/, `${e.file} draws in fixed units: no reference instance`);
    // a figure that measures its scale and exports it as the window shows it is found
    assert.strictEqual(followsTheScreenFindings([{ file: 'x.tsx', code: 'const s = useSvgPxPerUnit(ref); const A = () => <ExportButton targetRef={ref} title="x" />;' }]).length, 1);
    assert.strictEqual(followsTheScreenFindings([{ file: 'x.tsx', code: 'const w = useElementWidth(ref); const A = () => <ExportButton targetRef={ref} />;' }]).length, 1);
    assert.deepStrictEqual(followsTheScreenFindings([{ file: 'x.tsx', code: 'const s = useSvgPxPerUnit(ref); const A = () => <ExportButton targetRef={ref} referenceFrame={reference.control} />;' }]), []);
    assert.deepStrictEqual(followsTheScreenFindings([{ file: 'x.tsx', code: 'const A = () => <ExportButton targetRef={ref} />;' }]), [], 'a figure in fixed units');
    assert.deepStrictEqual(followsTheScreenFindings([{ file: 'x.tsx', code: 'const s = useSvgPxPerUnit(ref); const A = () => <svg />;' }]), [], 'no export');
  });

  it('fails the mechanism when the instance is not released in a finally, is read by a silent fallback, is visible, or takes the live figure\'s ref or ring (the scan itself)', () => {
    const files = sources();
    assert.deepStrictEqual(referenceFindings(files), []);
    const mutate = (which, from, to) => {
      assert.ok(files[which].includes(from), `mutation anchor missing in ${which}: ${from}`);
      return referenceFindings({ ...files, [which]: files[which].replace(from, to) });
    };
    const only = (findings, text) => assert.ok(findings.length === 1 && findings[0].includes(text), `expected one finding about "${text}", got ${JSON.stringify(findings)}`);
    const some = (findings, text) => assert.ok(findings.some((f) => f.includes(text)), `expected a finding about "${text}", got ${JSON.stringify(findings)}`);
    // the host
    only(mutate('host', 'flushSync(() => setActive(true));\n        const svg', 'setActive(true);\n        const svg'), 'enter() mounts');
    only(mutate('host', "throw new Error('The figure could not be drawn at its reference scale, so nothing was exported.');", 'return document.createElementNS("http://www.w3.org/2000/svg", "svg") as SVGSVGElement;'), 'throws');
    only(mutate('host', '      release: () => {\n        flushSync(() => setActive(false));\n      },', '      release: () => {\n        setActive(false);\n      },'), 'release() unmounts');
    only(mutate('host', "position: 'fixed',", "position: 'absolute',"), 'out of flow');
    only(mutate('host', 'left: -100000,', 'left: 0,'), 'far left');
    only(mutate('host', "pointerEvents: 'none',", "pointerEvents: 'none',\n  visibility: 'hidden',"), 'not hidden');
    only(mutate('host', "pointerEvents: 'none',", "pointerEvents: 'none',\n  opacity: 0,"), 'not hidden');
    only(mutate('host', 'aria-hidden="true" ', ''), 'aria-hidden and inert');
    only(mutate('host', "host?.setAttribute('inert', '')", "host?.setAttribute('data-x', '')"), 'aria-hidden and inert');
    only(mutate('host', '    document.body\n', '    document.getElementById("root")!\n'), 'body child');
    // the button
    only(mutate('button', 'try {\n      return use(svg);\n    } finally {\n      referenceFrame.release();\n    }', 'const out = use(svg);\n    referenceFrame.release();\n    return out;'), 'finally');
    some(mutate('button', 'withFigure((svg) => exportSvg(svg, `${filename}.svg`, getExportOptions()));', 'exportSvg(targetRef.current!, `${filename}.svg`, getExportOptions());'), 'SVG export reads');
    some(mutate('button', 'await withFigure((svg) => exportPng(svg, `${filename}_300dpi.png`, getExportOptions(), 4));', 'await exportPng(targetRef.current!, `${filename}_300dpi.png`, getExportOptions(), 4);'), 'PNG export reads');
    only(mutate('button', 'referenceFrame?: ReferenceFrameControl;', 'referenceFrame?: unknown;'), 'takes the figure');
    // the reference scale
    only(mutate('frame', 'export const REFERENCE_PX_PER_UNIT = 1;', 'export const REFERENCE_PX_PER_UNIT = 0.78;'), 'one CSS px per unit');
    // the GCF network
    only(mutate('gcf', 'const reference = useReferenceFrame();', 'const reference = { active: false, svgRef, control: undefined as never };'), 'has a reference frame');
    only(mutate('gcf', '            referenceFrame={reference.control}\n', ''), 'gives its ExportButton');
    only(mutate('gcf', "{referenceFrame && renderSvg(referenceFrame, 'reference')}", '{referenceFrame && renderSvg(frame, \'live\')}'), 'draws its reference instance');
    only(mutate('gcf', 'ref={live ? svgRef : reference.svgRef}', 'ref={svgRef}'), 'keeps svgRef');
    some(mutate('gcf', 'frameAt(REFERENCE_PX_PER_UNIT, layoutLabelsAt(REFERENCE_PX_PER_UNIT))', 'frameAt(pxPerUnit, labelLayout)'), 'laid out at');
    only(mutate('gcf', '                    : undefined\n', '                    : (element) => nodeRefs.current.set(node.id, element as SVGGElement)\n'), 'registers no node ref');
    // the track
    only(mutate('track', 'registerRef={live ? registerGeneRef : ignoreGeneRef}', 'registerRef={registerGeneRef}'), 'registers no gene ref');
    only(mutate('track', "const REFERENCE_CLIP_SUFFIX = 'export';", 'const REFERENCE_CLIP_SUFFIX = clipSuffix;'), 'fixed');
    only(mutate('track', 'const exportedView = referenceView(viewport, { start: standardStart, end: standardEnd }, { start: referenceStandard.start, end: referenceStandard.end });', 'const exportedView = viewport;'), 'default one as the reference');
    only(mutate('track', 'const referenceStandard = defaultViewAt(TRACK_REFERENCE_WIDTH, referenceText);', 'const referenceStandard = defaultViewAt(canvasWidth, referenceText);'), 'same function as the live one');
    some(mutate('track', 'frameAt(TRACK_REFERENCE_WIDTH, REFERENCE_PX_PER_UNIT, referenceText, svgTextMetrics(REFERENCE_PX_PER_UNIT), exportedView,', 'frameAt(canvasWidth, pxPerUnit, textMetrics, tagMetrics, exportedView,'), 'laid out at');
    some(mutate('track', 'c.end >= exportedView.start && c.start <= exportedView.end);', 'c.end >= viewport.start && c.start <= viewport.end);'), 'legend is written for the view');
    only(mutate('track', 'width={live ? \'100%\' : canvasWidth}', 'width="100%"'), 'as wide in px');
    only(mutate('gcf', "width={live ? '100%' : viewBoxW}", 'width="100%"'), 'as wide in px');
    only(mutate('scatter', 'width={live ? undefined : canvas.width}', 'width={undefined}'), 'as wide in px');
    // the scatter
    only(mutate('scatter', '          referenceFrame={reference.control}\n', ''), 'gives its ExportButton');
    some(mutate('scatter', 'scatterCanvasFor(SCATTER_REFERENCE_WIDTH),', 'canvas,'), 'laid out at');
    some(mutate('scatter', 'svgTextMetrics(REFERENCE_PX_PER_UNIT),', 'tickMetrics,'), 'laid out at');
    only(mutate('scatter', "{referenceFrame && renderPlot(referenceFrame, 'reference')}", "{referenceFrame && renderPlot(frame, 'live')}"), 'draws its reference instance');
  });
});

describe('The Chemical Structure tab and the pages say nothing false about a record the structure route made (T233)', () => {
  // T233: the structure route decides the engines, and `tractability_tier` is only its alias: "Tier A" now includes records that hold building
  // blocks and no SMILES (A_PARTIAL), and no PKS is Tier A. Every sentence the pages used to say about Tier A or about the bypass is worded from
  // what the Chemical Structure step recorded, and the pages that described the old gate are corrected (the plain words of the route are phase 3).
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
  const ripp = read('components/structure/RippPrecursorViewer.tsx');
  const funnel = read('components/discovery/TractabilityFunnel.tsx');
  const help = read('pages/HelpPage.tsx');
  const about = read('pages/AboutPipelinePage.tsx');
  const types = read('types/bgc.ts');

  function findings({ rippSource, funnelSource, helpSource, aboutSource }) {
    const found = [];
    // The RiPP card claims a rendered product only for a record that holds a structure (a report written before T233).
    if (!/const productNote = prediction\.predicted_structure_smiles\s*\?\s*'The rendered product is the linear core peptide: no macrocyclisation is inferred\.'\s*:\s*'No structure is assembled from the core peptide candidate: it is reported as a hypothesis only\.';/.test(rippSource)) {
      found.push('the RiPP card states a rendered product only while the record has a SMILES, and says nothing was assembled otherwise');
    }
    if (/The rendered product is the linear core peptide/.test(rippSource.replace(/const productNote[\s\S]*?hypothesis only\.';/, ''))) found.push('the RiPP card states a rendered product outside the productNote');
    // A hunter that did not run is said so, not worded as a search that found no motif.
    if (!rippSource.includes("const hunterDidNotRun = prediction.metadata?.ripp_hunter_method === 'not_computed';") || !rippSource.includes("'The RiPP precursor hunter did not run for this cluster.'")) {
      found.push('the RiPP card says when the hunter did not run, instead of "no motif supported a boundary"');
    }
    // No page says that a polyketide synthase, or every RiPP, goes to structure generation.
    for (const [name, source] of Object.entries({ funnel: funnelSource, help: helpSource, about: aboutSource })) {
      if (/Collinear NRPS\/PKS|modular Type I PKS|NRPS, Type I PKS|NRPS, Type I PKS, Hybrids/.test(source)) found.push(`${name} still says a PKS is a collinear assembly line that the Chemical Structure step predicts a structure for`);
      if (/Tractability Gate/.test(source)) found.push(`${name} still describes the retired Tractability Gate`);
    }
    // The alias is documented as an alias in the types, and the source is typed.
    if (!/derived alias of `structure_route`/.test(types)) found.push('bgc.ts no longer says tractability_tier is a derived alias');
    if (!/structure_source\?: 'assembled' \| 'none' \| null;/.test(types)) found.push('bgc.ts no longer types structure_source');
    return found;
  }

  it('states a rendered product only for a record that holds a structure, and describes no retired gate', () => {
    assert.deepStrictEqual(findings({ rippSource: ripp, funnelSource: funnel, helpSource: help, aboutSource: about }), []);
  });

  it('flags a card, a page or a type that says what the route no longer does (the scan itself)', () => {
    const base = { rippSource: ripp, funnelSource: funnel, helpSource: help, aboutSource: about };
    const expectOne = (key, from, to, text) => {
      assert.ok(base[key].includes(from), `mutation anchor missing in ${key}: ${from}`);
      const found = findings({ ...base, [key]: base[key].replace(from, to) });
      assert.ok(found.length === 1 && found[0].includes(text), `expected one finding about "${text}", got ${JSON.stringify(found)}`);
    };
    expectOne('rippSource', "const productNote = prediction.predicted_structure_smiles\n    ?", "const productNote = true\n    ?", 'only while the record has a SMILES');
    expectOne('rippSource', "const hunterDidNotRun = prediction.metadata?.ripp_hunter_method === 'not_computed';", "const hunterDidNotRun = false;", 'when the hunter did not run');
    expectOne('funnelSource', "desc: 'RAIChU 2D chemical scaffolds',", "desc: 'Collinear NRPS/PKS & RiPPs',", 'funnel still says');
    expectOne('helpSource', 'Only a collinear NRPS is Assembled:', 'Collinear NRPS, Type I PKS, and RiPP precursor smORFs route through', 'help still says');
    expectOne('aboutSource', 'The <strong className="text-emerald-700 dark:text-emerald-300">structure route</strong> of each core enzyme', 'The <strong>Tractability Gate</strong> of each core enzyme', 'about still describes the retired Tractability Gate');
    const noAlias = findings({ ...base, rippSource: ripp, helpSource: help, aboutSource: about });
    assert.deepStrictEqual(noAlias, []);
    assert.ok(findings({ ...base, funnelSource: funnel + '\n// Tractability Gate' }).some((f) => f.includes('retired Tractability Gate')));
  });
});

describe('The structure route is read in one place and said in plain words (T231)', () => {
  // T231 (decision D3): the interface says Assembled, Partial, Homology analog, Class only, Needs review and Skipped, never "Tier", and no page
  // decides "has a structure" by comparing the derived alias `tractability_tier` any more (since T233 "Tier A" includes Partial, which has none).
  // `utils/structureRoute.ts` (checked by `structureRoute.test.mjs`, which reads the producer and the design) is the only file that reads the
  // route fields; an older report (no `structure_route`) keeps its two old words and says its route is not recorded. This block pins the
  // scan that keeps it so, the funnel's route row, the grid's column, the Chemical Structure tab, the Help entry, and runs each over mutated sources.
  const ts = createRequire(import.meta.url)('typescript');
  const repoRoot = path.resolve(webDir, '..');
  const HELPER = 'utils/structureRoute.ts';
  // T239: the one reader of the record's note that a module took the first drawable call (`metadata.first_drawable_calls`, Chemical Structure guide 4.11), a
  // sibling of the route helper under the same rule: a component gets `FirstDrawableNote` views, never these fields.
  const HELPERS = [HELPER, 'utils/firstDrawableCall.ts', 'utils/funbgcexRippCall.ts'];
  // T236 adds the evidence the Chemical Structure tab shows beside the route: the cores and what each one carries, the analog hit, antiSMASH's hint and
  // the predictors' calls. Components receive views (`coreEvidence()`, `analogHits()`, `hintSmiles()`), never these fields.
  const FIELDS = [
    'tractability_tier', 'structure_route', 'route_reasons', 'mixed_locus',
    'cores', 'canonical_class', 'module_counts', 'ks_subtype', 'iterative_risk', 'contributions', 'source_labels',
    'analog_hit', 'hint_smiles', 'predictor_calls',
    'first_drawable_calls', 'top_call', 'used_call', 'selection_reason', 'selection_method', 'substrate_source',
    // T245: the hint's drawing (`svg`, `svg_method`) and the markup the server embeds (`svg_content`): the hint block gets a `HintDrawingView`
    'svg', 'svg_method', 'svg_content',
    // T372: FunBGCeX's own RiPP precursor call, read by `utils/funbgcexRippCall.ts` alone (the RiPP card gets a `FunbgcexRippView`)
    'funbgcex_ripp_calls', 'usty_homologues', 'repeated_sequence', 'repeat_count', 'funbgcex_bgc', 'funbgcex_pfam',
  ];
  const CODES = /\b(?:A_ASSEMBLE|A_PARTIAL|B_HOMOLOGY|B_CLASS)\b/;
  const files = () =>
    Object.fromEntries(
      getAllFiles(webSrcDir, ['.ts', '.tsx'])
        .filter((file) => !file.includes(`${path.sep}tests${path.sep}`))
        .map((file) => [path.relative(webSrcDir, file).split(path.sep).join('/'), fs.readFileSync(file, 'utf-8')]),
    );
  const walk = (node, fn) => {
    fn(node);
    ts.forEachChild(node, (child) => walk(child, fn));
  };
  const COMPARISONS = new Set([ts.SyntaxKind.EqualsEqualsToken, ts.SyntaxKind.EqualsEqualsEqualsToken, ts.SyntaxKind.ExclamationEqualsToken, ts.SyntaxKind.ExclamationEqualsEqualsToken]);
  const OLD_WORDS = new Set(['Tier A', 'Bypassed']);
  const STRING_SEARCHES = new Set(['includes', 'startsWith', 'endsWith', 'match', 'indexOf', 'search', 'test']);

  // (1) The one-place rule: no other file reads a route field in code, compares to an old word, or prints "Tier A/B/C" or a route code.
  function readFindings(sources) {
    const found = [];
    for (const [name, code] of Object.entries(sources)) {
      if (HELPERS.includes(name) || name === 'types/bgc.ts') continue;
      const sf = ts.createSourceFile(name, code, ts.ScriptTarget.Latest, true, name.endsWith('.tsx') ? ts.ScriptKind.TSX : ts.ScriptKind.TS);
      const at = (node) => `${name}:${sf.getLineAndCharacterOfPosition(node.getStart(sf)).line + 1}`;
      walk(sf, (node) => {
        if (ts.isPropertyAccessExpression(node) && FIELDS.includes(node.name.text)) found.push(`${at(node)} reads .${node.name.text}: ask utils/structureRoute.ts`);
        if (ts.isBindingElement(node) && FIELDS.includes((node.propertyName ?? node.name).getText(sf))) found.push(`${at(node)} destructures ${(node.propertyName ?? node.name).getText(sf)}: ask utils/structureRoute.ts`);
        if (ts.isElementAccessExpression(node) && ts.isStringLiteralLike(node.argumentExpression) && FIELDS.includes(node.argumentExpression.text)) found.push(`${at(node)} reads ['${node.argumentExpression.text}']: ask utils/structureRoute.ts`);
        if (ts.isBinaryExpression(node) && COMPARISONS.has(node.operatorToken.kind)) {
          for (const side of [node.left, node.right]) {
            if (ts.isStringLiteralLike(side) && OLD_WORDS.has(side.text)) found.push(`${at(node)} compares with '${side.text}': use hasStructure() / isBypassed() / routeLabel()`);
          }
        }
        // T244: a Chemical Structure record's `status` is display text: searching it decides nothing (`isRippRecord()` reads the record).
        if (ts.isCallExpression(node) && ts.isPropertyAccessExpression(node.expression) && STRING_SEARCHES.has(node.expression.name.text)) {
          const target = node.expression.expression;
          if (ts.isPropertyAccessExpression(target) && target.name.text === 'status') found.push(`${at(node)} searches .status with .${node.expression.name.text}(): the status is display text, ask utils/structureRoute.ts`);
          if (node.arguments.some((arg) => ts.isPropertyAccessExpression(arg) && arg.name.text === 'status')) found.push(`${at(node)} searches .status with .${node.expression.name.text}(): the status is display text, ask utils/structureRoute.ts`);
        }
        const text = ts.isStringLiteralLike(node) ? node.text : ts.isJsxText(node) ? node.text : ts.isTemplateHead(node) || ts.isTemplateMiddle(node) || ts.isTemplateTail(node) ? node.text : null;
        if (text === null) return;
        if (/\bTier [A-C]\b/.test(text)) found.push(`${at(node)} says "${text.match(/\bTier [A-C]\b/)[0]}": the interface says the route's word`);
        if (CODES.test(text)) found.push(`${at(node)} prints a route code (${text.match(CODES)[0]}): the interface says the route's word`);
        if (text === 'tier_a') found.push(`${at(node)} names the old funnel stage tier_a`);
        if (/\bTractability Tier\b/.test(text)) found.push(`${at(node)} says "Tractability Tier"`);
      });
    }
    return found;
  }

  it('reads the route nowhere but utils/structureRoute.ts, compares no old word and prints no "Tier A/B/C" or route code', () => {
    assert.deepStrictEqual(readFindings(files()), []);
  });

  it('runs its scan over mutated sources (the scan itself)', () => {
    const base = files();
    const withFile = (name, code) => readFindings({ ...base, [name]: code });
    const one = (found, text) => assert.ok(found.length === 1 && found[0].includes(text), `expected one finding about "${text}", got ${JSON.stringify(found)}`);
    const aliasRead = withFile('components/Other.tsx', "export const f = (p) => p.tractability_tier === 'Tier A';");
    assert.ok(aliasRead.length === 3 && aliasRead.some((f) => f.includes('reads .tractability_tier')) && aliasRead.some((f) => f.includes("compares with 'Tier A'")) && aliasRead.some((f) => f.includes('says "Tier A"')), JSON.stringify(aliasRead));
    const alias = withFile('components/Other.tsx', "export const f = (p) => 'Bypassed' !== p.x;");
    assert.ok(alias.some((f) => f.includes("compares with 'Bypassed'")), JSON.stringify(alias));
    one(withFile('components/Other.tsx', "export const f = (p) => p.structure_route;"), 'reads .structure_route');
    one(withFile('components/Other.tsx', "export const f = (p) => p['route_reasons'];"), "reads ['route_reasons']");
    one(withFile('components/Other.tsx', "export const f = ({ mixed_locus }) => mixed_locus;"), 'destructures mixed_locus');
    // T239: the first drawable call is read in its own helper only
    one(withFile('components/Other.tsx', "export const f = (p) => p.metadata?.first_drawable_calls;"), 'reads .first_drawable_calls');
    one(withFile('components/Other.tsx', "export const f = (n) => n.top_call.substrate;"), 'reads .top_call');
    one(withFile('components/Other.tsx', "export const f = (n) => n['used_call'];"), "reads ['used_call']");
    one(withFile('components/Other.tsx', "export const f = ({ selection_reason }) => selection_reason;"), 'destructures selection_reason');
    one(withFile('components/Other.tsx', "export const f = (m) => m.substrate_source === 'x';"), 'reads .substrate_source');
    // T245: the drawing of a hint is read in the route helper only
    one(withFile('components/structure/HintSmilesBlock.tsx', base['components/structure/HintSmilesBlock.tsx'] + "\nexport const g = (h) => h.svg_content;"), 'reads .svg_content');
    one(withFile('components/Other.tsx', "export const f = (h) => h['svg'];"), "reads ['svg']");
    one(withFile('components/Other.tsx', "export const f = ({ svg_method }) => svg_method;"), 'destructures svg_method');
    one(withFile('components/structure/AssemblyRibbon.tsx', base['components/structure/AssemblyRibbon.tsx'] + "\nexport const g = (p) => p.selection_method;"), 'reads .selection_method');
    assert.deepStrictEqual(readFindings({ 'utils/firstDrawableCall.ts': 'export const f = (p) => p.metadata?.first_drawable_calls?.[0]?.top_call;' }), []);
    // T372: FunBGCeX's RiPP call is read in its own helper only
    one(withFile('components/structure/RippPrecursorViewer.tsx', base['components/structure/RippPrecursorViewer.tsx'] + "\nexport const g = (p) => p.funbgcex_ripp_calls;"), 'reads .funbgcex_ripp_calls');
    one(withFile('components/structure/FunbgcexRippCallBlock.tsx', base['components/structure/FunbgcexRippCallBlock.tsx'] + "\nexport const g = (c) => c.usty_homologues[0];"), 'reads .usty_homologues');
    one(withFile('components/Other.tsx', "export const f = (p) => p['repeated_sequence'];"), "reads ['repeated_sequence']");
    one(withFile('components/Other.tsx', "export const f = ({ repeat_count }) => repeat_count;"), 'destructures repeat_count');
    assert.deepStrictEqual(readFindings({ 'utils/funbgcexRippCall.ts': 'export const f = (p) => p?.funbgcex_ripp_calls?.[0]?.precursors[0]?.repeated_sequence;' }), []);
    assert.ok(withFile('components/Other.tsx', "export const f = (p) => p.x == 'Tier A';").some((f) => f.includes("compares with 'Tier A'")));
    one(withFile('components/Other.tsx', "export const T = () => <span>Tier A</span>;"), 'says "Tier A"');
    one(withFile('components/Other.tsx', "export const T = () => <span>{'Tier B'}</span>;"), 'says "Tier B"');
    one(withFile('components/Other.tsx', "export const T = (p) => `Tier C of ${p}`;"), 'says "Tier C"');
    one(withFile('components/Other.tsx', "export const T = () => <span>A_PARTIAL</span>;"), 'route code (A_PARTIAL)');
    one(withFile('components/Other.tsx', "export const id = 'tier_a';"), 'tier_a');
    one(withFile('components/Other.tsx', "export const t = 'Tractability Tier of a cluster';"), 'Tractability Tier');
    // the funnel's old comparison put back
    const funnel = base['components/discovery/TractabilityFunnel.tsx'];
    assert.ok(withFile('components/discovery/TractabilityFunnel.tsx', funnel.replace('const routes = routeGroups(bgcs);', "const routes = routeGroups(bgcs); const tierACount = bgcs.filter((b) => b.structure_prediction?.tractability_tier === 'Tier A').length;")).some((f) => f.includes('reads .tractability_tier')));
    // T244: the RiPP card decided from the status text, in any spelling of the search
    const ripp = base['components/structure/RippPrecursorViewer.tsx'];
    one(withFile('components/structure/RippPrecursorViewer.tsx', ripp.replace('if (!isRippRecord(prediction)) return null;', "if (!prediction.status?.includes('RiPP')) return null;")), 'searches .status with .includes()');
    one(withFile('components/Other.tsx', "export const f = (p) => p.status.startsWith('Eligible - RiPP');"), 'searches .status with .startsWith()');
    one(withFile('components/Other.tsx', "export const f = (p) => /RiPP/.test(p.status);"), 'searches .status with .test()');
    one(withFile('components/Other.tsx', "export const f = (p) => p.structure_prediction.status.match(/RiPP/);"), 'searches .status with .match()');
    // what is allowed stays allowed: the consensus tier, a lower-case job status, the old words in the helper and the types
    assert.deepStrictEqual(withFile('components/Other.tsx', "export const t = () => <span>Consensus Tier</span>; export const s = (j) => j.status === 'bypassed';"), []);
    const helper = fs.readFileSync(path.join(webSrcDir, HELPER), 'utf-8');
    assert.ok(/'Tier A'/.test(helper) && /\.tractability_tier/.test(helper), 'the helper is where the old words are read');
    assert.deepStrictEqual(readFindings({ [HELPER]: "p.tractability_tier === 'Tier A' && p.status?.includes('RiPP')", 'types/bgc.ts': "type T = 'Tier A' | 'Bypassed';" }), []);
    // a job status compared to a value, or a status read for display, is no search
    assert.deepStrictEqual(withFile('components/Other.tsx', "export const s = (j) => j.status === 'running' ? <span>{j.status}</span> : null;"), []);
  });

  // (2) The pages that show the route.
  const source = () => ({
    funnel: read('components/discovery/TractabilityFunnel.tsx'),
    grid: read('components/explorer/BgcDataGrid.tsx'),
    viewer: read('components/structure/ChemicalStructureViewer.tsx'),
    badge: read('components/common/StructureRoute.tsx'),
    discovery: read('pages/DiscoveryPage.tsx'),
    visualizer: read('pages/VisualizerPage.tsx'),
    help: read('pages/HelpPage.tsx'),
    gallery: read('components/discovery/MoleculeGallery.tsx'),
    bypass: read('utils/bypassReason.ts'),
  });
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');

  function pageFindings({ funnel, grid, viewer, badge, discovery, visualizer, help, gallery, bypass }) {
    const found = [];
    // the funnel: four stages that narrow, then the route row that partitions; the old stage is gone
    if (/\bid: 'tier_a'/.test(funnel)) found.push('the funnel still has the tier_a stage');
    if (!funnel.includes('const routes = routeGroups(bgcs);')) found.push('the funnel counts the routes from the records with routeGroups()');
    if (!/<section aria-labelledby="route-strip-heading"[^>]*data-testid="route-strip">/.test(funnel) || !/<h5 id="route-strip-heading"/.test(funnel)) found.push('the route row is a labelled section');
    if (!funnel.includes('Structure route of each cluster')) found.push('the route row says what it is');
    if (!/<button\s+type="button"\s+key=\{group\.id\}\s+aria-pressed=\{isSelected\}/.test(funnel)) found.push('each route is a real button with aria-pressed');
    if (!funnel.includes('const stageId = routeFilterId(group.id);') || !funnel.includes('onSelectStage(isSelected ? null : stageId)')) found.push('a route chip toggles the filter named by routeFilterId()');
    if (!/aria-label=\{`Filter by \$\{group\.word\}: \$\{group\.count\}/.test(funnel)) found.push('the chip\'s name starts with the visible word (SC 2.5.3)');
    if (!funnel.includes('<RouteNotRecordedNote unrouted={routes.unrouted} />')) found.push('an older report says its route is not recorded');
    if (!/data-testid="route-strip-empty"/.test(funnel) || !funnel.includes("routes.groups[0].id === 'NO_CHEMICAL_STRUCTURE_RECORD'")) found.push('a dataset with no Chemical Structure record says so instead of counting zeros');
    if (!/isSelected\s*\?\s*'bg-cyan-50 dark:bg-cyan-950\/40 border-cyan-700 dark:border-cyan-500 ring-2 ring-cyan-700 dark:ring-cyan-500 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900/.test(funnel)) found.push('the selected chip draws the T162 selected state');
    if (/Translational Tractability/.test(funnel)) found.push('the funnel heading still says Tractability');
    // the filter and the gallery
    if (!discovery.includes('if (routeFilterGroup(activeStage) !== null) {\n      return matchesRouteFilter(b, activeStage);')) found.push('the Discovery page filters by the route chip through matchesRouteFilter()');
    if (!discovery.includes('emptyReason={routeFilterEmptyNote(activeStage, filteredBgcs.length)}')) found.push('the gallery says why the chosen route holds no structure');
    if (!/\{emptyReason \?\? 'No clusters currently match/.test(gallery)) found.push('the gallery shows the route reason, else its own sentence');
    // the grid
    if (!/<th scope="col" className="py-3\.5">Structure route<\/th>/.test(grid)) found.push('the grid column is "Structure route"');
    if (!/<StructureRouteBadge prediction=\{bgc\.structure_prediction\} variant="chip" \/>/.test(grid)) found.push('the grid cell is the route badge');
    if (!grid.includes('No Chemical Structure record')) found.push('a cluster with no Chemical Structure record is not "bypassed" in the grid');
    if (!grid.includes('const unrouted = routeGroups(effectiveBgcs).unrouted;') || !grid.includes('<RouteNotRecordedNote unrouted={unrouted} />')) found.push('the grid says once that older clusters carry no route');
    // the Chemical Structure tab
    if (!viewer.includes('<StructureRouteBadge prediction={prediction} variant="badge" />')) found.push('the viewer draws the route badge');
    if (!/\{structureSubtitle\(prediction\)\}<\/p>\s*<StructureRouteNote prediction=\{prediction\} \/>/.test(viewer)) found.push('the route note follows the subtitle');
    if (!visualizer.includes('const structureHeld = hasStructure(currentBgc.structure_prediction);') || !visualizer.includes('highlight: structureHeld,')) found.push('the Chemical Structure tab is marked when the Chemical Structure step holds a structure, not when the alias says Tier A');
    // the badge: a word, a tone with a dark pair, an older report apart (the tab keeps the status it stored)
    if (!badge.includes("((variant === 'badge' ? status : null) ?? routeLabel(prediction))")) found.push('an older report keeps the status it stored in the Chemical Structure tab badge, and the old word in the chip');
    for (const route of ['A_ASSEMBLE', 'A_PARTIAL', 'B_HOMOLOGY', 'B_CLASS', 'REVIEW', 'SKIP', 'legacy']) {
      const tone = badge.match(new RegExp(`\\b${route}:\\s*\\n?\\s*'([^']*)'`))?.[1] ?? '';
      if (!/\bbg-[a-z]+-\d+\b/.test(tone) || !/\bdark:bg-/.test(tone) || !/\bborder-/.test(tone) || !/\bdark:border-/.test(tone) || !/\btext-[a-z]+-\d+\b/.test(tone) || !/\bdark:text-/.test(tone)) found.push(`the tone of ${route} has no complete light and dark pair: ${tone}`);
    }
    if (!/legacy:\s*'[^']*border-dashed/.test(badge)) found.push('an older report\'s word is drawn dashed and neutral, never as one of the six');
    if (!badge.includes('data-testid="structure-route-not-recorded"') || !badge.includes('explanation.notRecordedNote')) found.push('an older report gets the one-line note that it predates the routing');
    if (!badge.includes('data-testid="structure-route-mixed"')) found.push('a mixed locus is said');
    if (/<button|onClick|<a\b/.test(badge.replace(/<Info[^>]*>/g, ''))) found.push('the route badge and its note are no controls');
    // "bypassed" is decided once, by the route
    if (!/export function isBypassed\(prediction\?: TierAStructurePrediction \| null\): boolean \{\s*return isBypassedRecord\(prediction\);/.test(bypass) || /tractability_tier/.test(bypass.replace(/\/\*[\s\S]*?\*\//g, ''))) found.push('isBypassed() asks the route helper and reads no alias');
    if (!bypass.includes('const route = noEngineRoute(prediction)?.word ?? null;')) found.push('the bypass note asks the route helper for the route\'s word (null for a record that carries none)');
    // Help
    const glossaryTerms = [...help.matchAll(/term: '([^']*)'/g)].map((m) => m[1]);
    if (glossaryTerms.some((term) => /Tractability|Tier [A-C]/.test(term))) found.push(`the Help glossary still has a tier entry: ${glossaryTerms.join(' | ')}`);
    if (!glossaryTerms.includes('Structure Routes') || !/routes: true,/.test(help)) found.push('the Help glossary has the Structure Routes entry');
    if (!/\{STRUCTURE_ROUTES\.map\(\(route\) => \(/.test(help) || !help.includes('{ROUTE_WORDS[route]}') || !help.includes('{ROUTE_MEANINGS[route]}.')) found.push('the Help entry lists the six routes from the helper, word and meaning');
    if (!/<dl className="[^"]*">[\s\S]*?<dt>[\s\S]*?<\/dt>[\s\S]*?<dd /.test(help)) found.push('the Help routes are a definition list');
    const bullet = help.match(/Structure Routes:<\/strong>([\s\S]*?)<\/li>/)?.[1] ?? '';
    for (const word of ['Assembled', 'Partial', 'Homology analog', 'Class only', 'Needs review', 'Skipped']) if (!bullet.includes(word)) found.push(`the Help bullet does not name ${word}`);
    return found;
  }

  it('shows the route in the funnel, the grid, the Chemical Structure tab and Help in the six words, with an older report apart', () => {
    assert.deepStrictEqual(pageFindings(source()), []);
  });

  it('runs its page scan over mutated sources (the scan itself)', () => {
    const base = source();
    const mutated = (key, from, to) => {
      assert.ok(base[key].includes(from), `mutation anchor missing in ${key}: ${from} (the source no longer has this shape)`);
      return pageFindings({ ...base, [key]: base[key].replace(from, to) });
    };
    const some = (found, text) => assert.ok(found.some((f) => f.includes(text)), `expected a finding about "${text}", got ${JSON.stringify(found)}`);
    some(mutated('funnel', "    {\n      id: 'smiles',", "    {\n      id: 'tier_a',\n      name: 'x',\n    },\n    {\n      id: 'smiles',"), 'tier_a stage');
    some(mutated('funnel', 'const routes = routeGroups(bgcs);', 'const routes = { groups: [], unrouted: 0 };'), 'routeGroups()');
    some(mutated('funnel', 'aria-pressed={isSelected}', ''), 'real button with aria-pressed');
    some(mutated('funnel', 'type="button"\n                  key={group.id}', 'key={group.id}'), 'real button with aria-pressed');
    some(mutated('funnel', 'onSelectStage(isSelected ? null : stageId)', 'onSelectStage(null)'), 'toggles the filter');
    some(mutated('funnel', 'aria-label={`Filter by ${group.word}:', 'aria-label={`Filter:'), 'visible word');
    some(mutated('funnel', '<RouteNotRecordedNote unrouted={routes.unrouted} />', ''), 'route is not recorded');
    some(mutated('funnel', "routes.groups[0].id === 'NO_CHEMICAL_STRUCTURE_RECORD'", 'false'), 'no Chemical Structure record');
    some(mutated('funnel', 'border-cyan-700 dark:border-cyan-500 ring-2 ring-cyan-700 dark:ring-cyan-500 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900 shadow-md\'\n                      : \'bg-slate', 'border-cyan-500 ring-2 ring-cyan-500 shadow-md\'\n                      : \'bg-slate'), 'selected state');
    some(mutated('funnel', 'Structure Routes &amp; Discovery Funnel', 'Translational Tractability &amp; Discovery Funnel'), 'Tractability');
    some(mutated('discovery', 'return matchesRouteFilter(b, activeStage);', "return b.structure_prediction?.tractability_tier === 'Tier A';"), 'matchesRouteFilter()');
    some(mutated('discovery', 'emptyReason={routeFilterEmptyNote(activeStage, filteredBgcs.length)}', ''), 'why the chosen route holds no structure');
    some(mutated('gallery', '{emptyReason ?? ', '{'), 'route reason');
    some(mutated('grid', '>Structure route</th>', '>Tractability</th>'), 'Structure route');
    some(mutated('grid', 'variant="chip" />', 'variant="badge" />'), 'route badge');
    some(mutated('grid', 'No Chemical Structure record', 'Bypassed'), 'no Chemical Structure record');
    some(mutated('grid', '<RouteNotRecordedNote unrouted={unrouted} />', ''), 'older clusters');
    some(mutated('viewer', 'variant="badge"', 'variant="chip"'), 'route badge');
    some(mutated('badge', "((variant === 'badge' ? status : null) ?? routeLabel(prediction))", 'routeLabel(prediction)'), 'status it stored');
    some(mutated('viewer', '<StructureRouteNote prediction={prediction} />', ''), 'route note');
    some(mutated('visualizer', 'highlight: structureHeld,', "highlight: true,"), 'holds a structure');
    some(mutated('visualizer', 'hasStructure(currentBgc.structure_prediction)', "currentBgc.structure_prediction?.tractability_tier === 'Tier A'"), 'holds a structure');
    some(mutated('badge', "legacy: 'bg-slate-50 dark:bg-dark-900 border-dashed", "legacy: 'bg-slate-50 dark:bg-dark-900 border-solid"), 'dashed');
    some(mutated('badge', "A_PARTIAL: 'bg-teal-50 dark:bg-teal-950/60 border-teal-200 dark:border-teal-800 text-teal-800 dark:text-teal-300'", "A_PARTIAL: 'bg-teal-50 border-teal-200 text-teal-800'"), 'tone of A_PARTIAL');
    some(mutated('badge', 'data-testid="structure-route-not-recorded"', 'data-testid="x"'), 'predates the routing');
    some(mutated('badge', 'data-testid="structure-route-mixed"', 'data-testid="x"'), 'mixed locus');
    some(mutated('badge', '<Info className="w-4 h-4 mt-0.5 shrink-0 text-slate-600 dark:text-slate-400" aria-hidden="true" />', '<button type="button" onClick={() => 1}>x</button>'), 'no controls');
    some(mutated('bypass', 'return isBypassedRecord(prediction);', "return !!prediction && prediction.tractability_tier === 'Bypassed';"), 'isBypassed()');
    some(mutated('bypass', 'const route = noEngineRoute(prediction)?.word ?? null;', 'const route = null;'), 'route\'s word');
    some(mutated('help', "term: 'Structure Routes',", "term: 'Tractability Tier B & C',"), 'tier entry');
    some(mutated('help', '{STRUCTURE_ROUTES.map((route) => (', '{[].map((route) => ('), 'six routes from the helper');
    some(mutated('help', '{ROUTE_MEANINGS[route]}.', 'No SMILES.'), 'six routes from the helper');
    some(mutated('help', '<dl className=', '<ul className='), 'definition list');
    some(mutated('help', 'Homology analog, Class only,', 'Class only,'), 'does not name Homology analog');
  });

  it('keeps the two states of an old report apart in the badge and the notes (no route recorded, nothing guessed)', () => {
    const badge = read('components/common/StructureRoute.tsx');
    // the badge's label is the route's word, else the stored status, else the helper's label: never a word of its own
    assert.ok(badge.includes("const label = route !== null ? ROUTE_WORDS[route] : ((variant === 'badge' ? status : null) ?? routeLabel(prediction));"));
    assert.ok(badge.includes("title={reason ?? (route === null ? ROUTE_NOT_RECORDED_NOTE : undefined)}"));
    // the reason is the producer's, verbatim and labelled
    assert.ok(badge.includes('<span className="font-semibold">Reason recorded by the Chemical Structure step: </span>'));
    assert.ok(/\{explanation\.reason\}/.test(badge) && !/explanation\.reason\.(?:replace|toLowerCase|slice)/.test(badge));
    // the colour is only a hint: a word is always written
    assert.ok(badge.includes('{label}'));
  });
});

describe("The RiPP card shows FunBGCeX's own precursor call where the hunter had no region, as FunBGCeX wrote it (T372)", () => {
  // T372 (decision 42, T355's option d): a RiPP cluster antiSMASH has no region for gives the precursor hunter nothing to read; the record carries
  // FunBGCeX's own call instead (`funbgcex_ripp_calls`: the RiPP PP protein, its repeat and count, the cluster's UstY homologues). The record is read
  // by `utils/funbgcexRippCall.ts` alone (the T231 scan above lists its fields, and `funbgcexRippCall.test.mjs` checks its words), so what this
  // block pins is what the card does with the view: it shows it under the hunter's sentence, in a labelled section, every line the helper's,
  // no sentence of its own, no family or core peptide filled from it, recorded text that breaks anywhere and fits 320 px (the T205 scan), both themes.
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
  const strip = (code) => code.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:])\/\/.*$/gm, '$1');
  const source = () => ({ viewer: read('components/structure/RippPrecursorViewer.tsx'), block: read('components/structure/FunbgcexRippCallBlock.tsx') });
  const PAIRS = [
    ['bg-white', 'dark:bg-dark-950'], ['border-slate-200', 'dark:border-slate-800'], ['text-slate-800', 'dark:text-slate-100'],
    ['text-slate-600', 'dark:text-slate-400'], ['text-slate-700', 'dark:text-slate-300'], ['bg-slate-50', 'dark:bg-dark-900'],
    ['text-emerald-800', 'dark:text-emerald-200'], ['text-slate-800', 'dark:text-slate-200'],
  ];

  function findings({ viewer, block }) {
    const found = [];
    const v = strip(viewer);
    const b = strip(block);
    // the viewer: the helper's view, the block after the hunter's own box, a heading id from the record's id
    if (!v.includes("import { funbgcexRippCalls } from '../../utils/funbgcexRippCall';") || !v.includes("import { FunbgcexRippCallBlock } from './FunbgcexRippCallBlock';")) found.push('the RiPP card imports the helper and the block');
    if (!/const funbgcexCall = funbgcexRippCalls\(prediction\);/.test(v)) found.push('the RiPP card asks the helper for the view');
    const tag = '<FunbgcexRippCallBlock view={funbgcexCall} headingId={funbgcexHeadingId} />';
    if (!v.includes(tag)) found.push('the RiPP card renders the block with the view');
    if (!(v.indexOf("'The RiPP precursor hunter did not run for this cluster.'") < v.indexOf(tag) && v.indexOf(tag) < v.indexOf('Tailoring machinery keywords'))) found.push("the block sits under the hunter's sentence, before the machinery keywords");
    if (/funbgcexCall\.[a-z]/i.test(v.replace(tag, ''))) found.push('the RiPP card hands the view on and reads nothing of it (no family, core or cleavage filled from it)');
    // the block: nothing for a record that does not carry the call; a labelled section; the helper's words only
    if (!/if \(view\.state === 'not_recorded'\) return null;/.test(b)) found.push('the block renders nothing for a record that does not carry the call');
    if (!/<section\s+aria-labelledby=\{headingId\}\s+data-testid="funbgcex-ripp-call"/.test(b) || !/<h5 id=\{headingId\}[^>]*>\s*\{FUNBGCEX_RIPP_TITLE\}\s*<\/h5>/.test(b)) found.push('the block is a section named by its h5 title');
    if (!/>\{FUNBGCEX_RIPP_MEANING\}<\/p>/.test(b) || !/>\{view\.text\}<\/p>/.test(b) || !/>\{call\.provenance\}<\/p>/.test(b) || !/>\{call\.ustyNote\}<\/p>/.test(b)) found.push('the block prints the meaning, the empty sentence, the provenance and the UstY note from the view');
    if (!/\{f\.label\}<\/dt>/.test(b) || !/\{f\.value\}\s*<\/dd>/.test(b)) found.push('each line is the view\'s label and value, in a <dl>');
    const sf = WRAP_TS.createSourceFile('block.tsx', block, WRAP_TS.ScriptTarget.Latest, true, WRAP_TS.ScriptKind.TSX);
    const texts = [];
    const literals = [];
    const walk = (node) => {
      if (WRAP_TS.isJsxText(node) && node.text.trim()) texts.push(node.text.trim());
      if (WRAP_TS.isStringLiteralLike(node)) literals.push(node.text);
      WRAP_TS.forEachChild(node, walk);
    };
    walk(sf);
    if (texts.length > 0) found.push(`the block spells no words of its own (they are the helper's): ${JSON.stringify(texts)}`);
    for (const word of ['FunBGCeX', 'RiPP PP', 'Not recorded', 'core peptide', 'UstY', 'repeat']) if (b.replace(/import[\s\S]*?from '[^']+';/g, '').match(new RegExp(`['"\`][^'"\`]*${word}`))) found.push(`the block quotes "${word}" itself: the words are the helper's`);
    // layout: the label column folds above its value on a phone; a sequence breaks anywhere; recorded text breaks anywhere; nothing is clipped
    // one column at every width: in the card's narrow column (450 px at 1280) an auto label column beside values that break anywhere took the
    // width and left each value one character wide (measured on the first render of this block)
    if (!/<dl className="grid grid-cols-1 [^"]*">/.test(b) || /<dl className="[^"]*grid-cols-\[/.test(b)) found.push('the lines are one column: each label above its value');
    if (!/f\.sequence\s*\?\s*'font-mono tracking-wider break-all /.test(b)) found.push('a sequence is monospace and breaks anywhere');
    if (!/<section[\s\S]*?className="[^"]*\[overflow-wrap:anywhere\][^"]*"/.test(b)) found.push('the section breaks every recorded text anywhere');
    if (/overflow-(?:x-)?(?:hidden|clip)|\btruncate\b|text-ellipsis/.test(b)) found.push('nothing in the block hides or clips its overflow');
    if (/text-\[\d+px\]|text-\[\d*\.?\d+rem\]/.test(b)) found.push('the block uses the type tokens only');
    found.push(...textWrapFindings(block, 'FunbgcexRippCallBlock.tsx'));
    // both themes: every light class of a pair has its dark one in the same class string
    for (const classes of literals.filter((text) => /(?:^|\s)(?:text|bg|border)-/.test(text))) {
      const tokens = classes.split(/\s+/);
      for (const [light, dark] of PAIRS) if (tokens.includes(light) && !tokens.includes(dark) && !(light === 'text-slate-800' && tokens.some((t) => /^dark:text-slate-(100|200)$/.test(t)))) found.push(`${light} without ${dark} in "${classes}"`);
      for (const token of tokens) if (/^(?:text|bg|border)-(?:slate|emerald|white|dark)/.test(token) && !tokens.some((t) => t.startsWith('dark:') && t.split(':')[1].split('-')[0] === token.split('-')[0])) found.push(`${token} has no dark: pair in "${classes}"`);
    }
    return found;
  }

  it('shows the view under the hunter\'s sentence, in a labelled section of the helper\'s words, that fits 320 px in both themes', () => {
    assert.deepStrictEqual(findings(source()), []);
  });

  it('catches the call read, worded, placed, laid out or themed otherwise (mutants)', () => {
    const base = source();
    const some = (mutant, text) => {
      const found = findings(mutant);
      assert.ok(found.some((f) => f.includes(text)), `expected a finding about "${text}", got ${JSON.stringify(found)}`);
    };
    const mutated = (which, from, to) => {
      assert.ok(base[which].includes(from), `mutation anchor missing in ${which}: ${from}`);
      return { ...base, [which]: base[which].replace(from, to) };
    };
    some(mutated('viewer', '<FunbgcexRippCallBlock view={funbgcexCall} headingId={funbgcexHeadingId} />', ''), 'renders the block');
    some(mutated('viewer', 'const funbgcexCall = funbgcexRippCalls(prediction);', 'const funbgcexCall = { state: \'not_recorded\' } as const;'), 'asks the helper');
    some(mutated('viewer', "{rippFamily ? `${rippFamily} (hypothesis)` : 'Family not determined'}", "{rippFamily ? `${rippFamily} (hypothesis)` : funbgcexCall.state === 'calls' ? 'Dikaritin' : 'Family not determined'}"), 'reads nothing of it');
    some(mutated('block', "if (view.state === 'not_recorded') return null;", ''), 'renders nothing');
    some(mutated('block', 'aria-labelledby={headingId}', 'aria-label="FunBGCeX"'), 'section named by its h5');
    some(mutated('block', '{FUNBGCEX_RIPP_MEANING}', 'FunBGCeX says so'), 'prints the meaning');
    some(mutated('block', '>{call.provenance}</p>', '>FunBGCeX cluster</p>'), 'spells no words');
    some(mutated('block', '{view.text}', "{'FunBGCeX called none.'}"), 'quotes "FunBGCeX"');
    some(mutated('block', 'grid grid-cols-1 gap-y-0.5', 'grid grid-cols-1 sm:grid-cols-[auto_minmax(0,1fr)] gap-y-0.5'), 'each label above its value');
    some(mutated('block', 'grid grid-cols-1 gap-y-0.5', 'grid grid-cols-[auto_minmax(0,1fr)] gap-y-0.5'), 'each label above its value');
    some(mutated('block', "'font-mono tracking-wider break-all text-emerald-800 dark:text-emerald-200'", "'font-mono tracking-wider text-emerald-800 dark:text-emerald-200'"), 'breaks anywhere');
    some(mutated('block', 'space-y-2 [overflow-wrap:anywhere]', 'space-y-2'), 'breaks every recorded text anywhere');
    some(mutated('block', 'space-y-2 [overflow-wrap:anywhere]', 'space-y-2 [overflow-wrap:anywhere] overflow-hidden'), 'hides or clips');
    some(mutated('block', 'text-xs font-bold text-slate-800 dark:text-slate-100', 'text-[11px] font-bold text-slate-800 dark:text-slate-100'), 'type tokens');
    some(mutated('block', 'bg-white dark:bg-dark-950 border', 'bg-white border'), 'bg-white without dark:bg-dark-950');
    some(mutated('block', "'text-slate-600 dark:text-slate-400'", "'text-slate-600'"), 'text-slate-600');
    some(mutated('block', '<p className="text-caption font-mono text-slate-600 dark:text-slate-400">{call.provenance}</p>', '<p className="flex text-caption"><span>{call.provenance}</span><span>{call.ustyNote}</span></p>'), 'no flex-wrap');
  });
});

describe('The Chemical Structure tab shows the cores, their routes and reasons, the analog hit and antiSMASH\'s hint as what they are (T236)', () => {
  // T236 (`docs/chemical_structure_routing.md` 3.3 and 7.2): beside the route, the tab lists the cores with the route and the reasons of each, the closest
  // characterised cluster by name only (D4) and antiSMASH's own core structure as a hint (D15). The record is read by `utils/structureRoute.ts` alone (the
  // T231 scan above, now with these fields), so what this block pins is what the components DO with a view: the reasons are printed as recorded, the
  // deciding one first, the full list one button away; the analog hit holds no structure; the hint is text, labelled, and never reaches the structure
  // canvas; an older report (no route) gets nothing of it; and every control and scroller carries the guideline classes.
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
  const source = () => ({
    page: read('pages/VisualizerPage.tsx'),
    panel: read('components/structure/ChemicalStructureRoutingPanel.tsx'),
    table: read('components/structure/CoreRouteTable.tsx'),
    analog: read('components/structure/AnalogHitBlock.tsx'),
    hint: read('components/structure/HintSmilesBlock.tsx'),
    viewer: read('components/structure/ChemicalStructureViewer.tsx'),
  });
  const strip = (code) => code.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:])\/\/.*$/gm, '$1');
  const RING_PAIR = 'focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400';

  function findings({ page, panel, table, analog, hint, viewer }) {
    const found = [];
    // the page: one panel, keyed by the cluster so an open row does not follow the reader to the next one, between the viewer and the ribbon
    if (!page.includes("import { ChemicalStructureRoutingPanel } from '../components/structure/ChemicalStructureRoutingPanel';")) found.push('the page imports ChemicalStructureRoutingPanel');
    const tag = '<ChemicalStructureRoutingPanel key={currentBgc.consolidated_id} prediction={currentBgc.structure_prediction} />';
    if (!page.includes(tag)) found.push('the page renders the panel keyed by the cluster, from the Chemical Structure record');
    const at = (needle) => page.indexOf(needle);
    if (!(at('<ChemicalStructureViewer') < at(tag) && at(tag) < at('<AssemblyRibbon'))) found.push('the panel sits between the structure viewer and the assembly ribbon');
    // the panel: nothing for a record with no route (an older report renders as T231 left it); the three blocks otherwise
    if (!/if \(!prediction \|\| recordedRoute\(prediction\) === null\) return null;/.test(panel)) found.push('the panel renders nothing for a record that carries no route');
    for (const block of ['CoreRouteTable', 'AnalogHitBlock', 'HintSmilesBlock']) if (!panel.includes(`<${block} prediction={prediction} />`)) found.push(`the panel renders ${block}`);
    // the table: a real table, a labelled scroll region, one disclosure button that is a real button with its state
    if (!/<caption className="sr-only">/.test(table) || !/<table className="[^"]*min-w-\[46rem\][^"]*"/.test(table)) found.push('the cores are a real table with a caption that a screen reader reads');
    if (!/role="region"\s+aria-label="[^"]*scrolls sideways[^"]*"\s+tabIndex=\{0\}\s+className="[^"]*overflow-x-auto[^"]*focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"/.test(table)) found.push('the table scrolls in a labelled region that takes the focus and draws the ring');
    if ((table.match(/<button\b/g) ?? []).length !== 1 || !/<button\s+type="button"\s+aria-expanded=\{open\}\s+aria-controls=\{controls\}/.test(table)) found.push('the one disclosure button is type="button" with aria-expanded and aria-controls');
    if (!table.includes(RING_PAIR) || !/focus:outline-none focus-visible:ring-2/.test(table)) found.push('the disclosure button draws the focus ring pair');
    if (!/ariaLabel=\{`Details of \$\{name\}: toggle /.test(table) || !/>\s*Details\s*<\/ToggleButton>/.test(table)) found.push('the row button\'s name starts with its visible word (SC 2.5.3)');
    const heads = [...table.matchAll(/<th scope="(col|row)"/g)].length;
    if ((table.match(/<th\b/g) ?? []).length !== heads || heads < 7) found.push('every <th> of the table declares its scope');
    // the reasons are printed as recorded: the code and the message unchanged, the deciding one first, the full list behind a button, none invented
    const reasonLine = table.match(/export const ReasonLine[\s\S]*?\n\);\n/)?.[0] ?? '';
    if (!reasonLine.includes('{reason.code}</code>') || !reasonLine.includes('{reason.message}</span>') || /reason\.(?:code|message)\.[a-zA-Z]/.test(reasonLine)) found.push('a reason prints its code and its message unchanged');
    if (!/Decided by:[\s\S]*?reasons\.deciding \? \(\s*<ReasonLine reason=\{reasons\.deciding\} \/>\s*\) : \(\s*<span[^>]*data-testid="no-reason-recorded">\s*\{NO_REASON_RECORDED\}\s*<\/span>\s*\)/.test(table)) found.push('the deciding reason is printed first, and a record with none says so');
    if (!/reasons\.all\.length > 1 && \(/.test(table) || !table.includes('All {reasons.all.length} recorded reasons') || !table.includes('<ReasonList reasons={reasons.all} deciding={reasons.deciding}')) found.push('every recorded reason is one button away, with the deciding one marked');
    if (!table.includes("evidence.state === 'none' ? CORES_NONE : CORES_NOT_RECORDED")) found.push('no core and cores not recorded are told apart');
    if (!table.includes('assembledCoresWithoutStructure(prediction)') || !table.includes('{assembledNoStructureNote(assembledOnly)}')) found.push('an Assembled core of a cluster that is not Assembled says it gets no structure');
    if (!table.includes('data-testid="core-left-out"') || !table.includes('core.leftOut')) found.push('a core left out of the cluster\'s route says so');
    if (!/AGREEMENT_WORDS\[core\.agreement\]/.test(table) || !table.includes('antiSMASH {count(core.antismashModules)}') || !table.includes('FunBGCeX {count(core.funbgcexModules)}')) found.push('the A-T module count of each tool and whether they agree');
    if (!table.includes('{core.ksSubtype ?? (') || !/\{core\.integrity\.word\}<\/td>/.test(table)) found.push('the KS subtype and the integrity are columns');
    if (!table.includes('data-testid="core-domain-calls"') || !table.includes('as the predictor gave it')) found.push('the predictors\' calls are listed with their confidence as given');
    // the analog hit: a name, an accession and a similarity; no structure, no SMILES, no link
    if (!analog.includes('analogHits(prediction)') || !analog.includes('{ANALOG_NO_STRUCTURE}')) found.push('the analog hit says that no structure is recorded for it');
    if (/smiles/i.test(strip(analog).replace(/ANALOG_NO_STRUCTURE/g, ''))) found.push('the analog hit block mentions a SMILES: it is a name');
    if (/<a\b|href=|dangerouslySetInnerHTML|<svg|<img/.test(strip(analog))) found.push('the analog hit block draws nothing but text');
    if (!analog.includes('view.state === \'none\' ? ANALOG_NONE : ANALOG_NOT_RECORDED')) found.push('no analog hit and analog hit not recorded are told apart');
    if (!/\{hit\.similarity\}<\/span>\s*\{hit\.basis &&/.test(analog)) found.push('a similarity is printed with the number it is');
    // the hint: text, titled, labelled, flagged, never the canvas; since T245 PIKAChU's drawing that the Chemical Structure step made and the server embedded, under the title
    const code = strip(hint);
    if (!hint.includes('hintSmiles(prediction)') || !/\{HINT_TITLE\}/.test(hint) || !hint.includes('<p data-testid="hint-smiles-not-drawn">{HINT_NOT_DRAWN}</p>')) found.push('the hint carries the title "not a prediction" and says it is not drawn');
    if (!hint.includes('Hint, not a prediction')) found.push('each hint is labelled as one');
    if (/<svg|<canvas|raichu|ChemicalStructureViewer|predicted_structure|ExportButton/i.test(code)) found.push('the hint block draws or reuses the structure canvas');
    // T245, T246: the one thing it shows besides text is the producer's drawing, as one image through structureImageSrc, in the drawing component only
    const images = [...code.matchAll(/<img\s+src=\{([^}]*)\}/g)].map((m) => m[1].trim());
    if ((code.match(/<img\b/g) ?? []).length !== 1 || images.length !== 1 || images[0] !== 'structureImageSrc(markup)' || /dangerouslySetInnerHTML/.test(code) || !/const \{ markup \} = drawing;/.test(code) || !/drawing: Extract<HintDrawingView, \{ state: 'drawn' \}>/.test(code)) found.push('the hint block shows only the drawing the record carries, as one image through structureImageSrc');
    if (!code.includes("import { drawingBox, structureImageSrc } from '../../utils/structureSvg';") || /from '\.\.\/\.\.\/utils\/structureSvg'/.test(code.replace("import { drawingBox, structureImageSrc } from '../../utils/structureSvg';", ''))) found.push('the hint block takes only drawingBox and structureImageSrc of structureSvg');
    if (!/\{group\.drawing\.state === 'drawn' && <HintDrawing group=\{group\} drawing=\{group\.drawing\} \/>\}/.test(code) || (code.match(/<HintDrawing\b/g) ?? []).length !== 1) found.push('a hint is drawn only where the record carries its drawing');
    if (!/<figcaption className="[^"]*">\{HINT_TITLE\}<\/figcaption>\s*<div\s+role="region"/.test(code)) found.push('the title "not a prediction" is right above every drawing');
    if (!/role="region"\s+aria-label=\{HINT_DRAWING_REGION\}\s+tabIndex=\{0\}\s+className="overflow-x-auto [^"]*focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"/.test(code)) found.push('a drawing sits in a labelled scroll region that takes the focus and draws the ring (T154)');
    if (!/<img\s+src=\{structureImageSrc\(markup\)\}\s+alt=\{hintDrawingName\(group\)\}/.test(code)) found.push('the drawing is an image named as antiSMASH\'s hint, not a prediction');
    if (!code.includes('style={box ? { width: box.width, height: box.height } : undefined}') || !/data-testid="hint-drawing-image"[^>]*className="block max-w-none /.test(code) || /data-testid="hint-drawing-image"[^>]*(?:max-w-full|w-full|object-)/.test(code)) found.push('the drawing is shown at its own size (smallest text at 12.33 px), never shrunk to the card');
    if (!/data-testid="hint-drawing-image"[^>]*className="[^"]*dark:filter dark:invert dark:hue-rotate-180/.test(code)) found.push('the dark theme inverts the drawing as it inverts the structure canvas');
    if (!/\{group\.completeness === 'fragment' && \(\s*<p[^>]*data-testid="hint-drawing-wildcard">\s*\{HINT_WILDCARD_KEY\}/.test(code)) found.push('a fragment\'s drawing says what its * is');
    if (!/\{view\.drawingsRecorded \? \(\s*<p data-testid="hint-smiles-drawn">\{HINT_DRAWN\}<\/p>\s*\) : \(\s*<p data-testid="hint-smiles-not-drawn">\{HINT_NOT_DRAWN\}<\/p>\s*\)\}/.test(code)) found.push('the block says "shown as text" for a report with no drawing, and that the hints are drawn otherwise');
    if (!code.includes("group.drawing.state === 'none' && (") || !code.includes('{HINT_DRAWING_NONE}') || !code.includes('{hintDrawingNotFound(group.drawing.file)}')) found.push('a hint the Chemical Structure step did not draw, or whose file is not found, says so');
    if (!/<code\s+data-testid="hint-smiles-text"[^>]*select-all[^>]*>\s*\{group\.smiles\}\s*<\/code>/.test(hint)) found.push('the hint\'s SMILES is text, as the report holds it');
    if (!hint.includes('data-testid="hint-fragment"') || !hint.includes("group.completeness === 'fragment'") || !hint.includes('wildcard atom')) found.push('a wildcard fragment is flagged as one (T113)');
    if (!hint.includes('Wildcard check not recorded') || !hint.includes("group.completeness === 'whole'")) found.push('a hint with no wildcard check is not called whole');
    if (!hint.includes('No scorer or service was run on it: ') || !hint.includes('group.withheldFrom.length > 0')) found.push('the hint says what was not run on it, only when the record says so');
    if (!hint.includes('view.state === \'none\' ? HINT_NONE : HINT_NOT_RECORDED')) found.push('no hint and hint not recorded are told apart');
    // the structure canvas knows nothing of either object
    if (/hint|analog|ChemicalStructureRoutingPanel|CoreRouteTable/i.test(strip(viewer))) found.push('the structure viewer must not read or draw the hint or the analog hit');
    // none of the new files says "Tier" (the T231 scan fails it as well) or prints an engine's name as a finding of the page's own
    for (const [name, text] of Object.entries({ panel, table, analog, hint })) if (/\bTier\b/.test(strip(text))) found.push(`${name} says "Tier"`);
    return found;
  }

  it('shows the evidence blocks as the record holds them, with an older report left as it was', () => {
    assert.deepStrictEqual(findings(source()), []);
  });

  it('runs its scan over mutated sources (the scan itself)', () => {
    const base = source();
    const mutated = (key, from, to) => {
      assert.ok(base[key].includes(from), `mutation anchor missing in ${key}: ${from} (the source no longer has this shape)`);
      return findings({ ...base, [key]: base[key].replace(from, to) });
    };
    const some = (found, text) => assert.ok(found.some((f) => f.includes(text)), `expected a finding about "${text}", got ${JSON.stringify(found)}`);
    const TAG = '<ChemicalStructureRoutingPanel key={currentBgc.consolidated_id} prediction={currentBgc.structure_prediction} />';
    some(mutated('page', TAG, ''), 'renders the panel');
    some(mutated('page', 'key={currentBgc.consolidated_id} prediction={currentBgc.structure_prediction} />\n\n            {currentBgc.structure_prediction?.predicted_monomer_sequence', 'prediction={currentBgc.structure_prediction} />\n\n            {currentBgc.structure_prediction?.predicted_monomer_sequence'), 'keyed by the cluster');
    some(mutated('page', "import { ChemicalStructureRoutingPanel } from '../components/structure/ChemicalStructureRoutingPanel';", ''), 'imports ChemicalStructureRoutingPanel');
    some(mutated('panel', 'if (!prediction || recordedRoute(prediction) === null) return null;', 'if (!prediction) return null;'), 'no route');
    some(mutated('panel', '<AnalogHitBlock prediction={prediction} />', ''), 'renders AnalogHitBlock');
    some(mutated('panel', '<HintSmilesBlock prediction={prediction} />', ''), 'renders HintSmilesBlock');
    some(mutated('table', '<caption className="sr-only">', '<caption className="hidden">'), 'real table');
    some(mutated('table', 'tabIndex={0}\n          className="overflow-x-auto', 'className="overflow-x-auto'), 'labelled region');
    some(mutated('table', 'role="region"\n          aria-label', 'aria-label'), 'labelled region');
    some(mutated('table', ' focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"\n        >\n          <table', '"\n        >\n          <table'), 'labelled region');
    some(mutated('table', '<button\n    type="button"\n    aria-expanded={open}', '<button\n    aria-expanded={open}'), 'type="button"');
    some(mutated('table', '    aria-controls={controls}\n', ''), 'aria-controls');
    some(mutated('table', 'focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"\n  >\n    <span>{children}', 'focus:outline-none"\n  >\n    <span>{children}'), 'focus ring pair');
    some(mutated('table', 'ariaLabel={`Details of ${name}: toggle', 'ariaLabel={`Open ${name}: toggle'), 'visible word');
    some(mutated('table', '<th scope="col" className="py-2 pr-3">Core</th>', '<th className="py-2 pr-3">Core</th>'), 'scope');
    some(mutated('table', '{reason.message}</span>', '{reason.message.toLowerCase()}</span>'), 'unchanged');
    some(mutated('table', '{reason.code}</code>', '{reason.code.replace(/_/g, \' \')}</code>'), 'unchanged');
    some(mutated('table', 'Decided by:', 'Reason:'), 'deciding reason is printed first');
    some(mutated('table', 'NO_REASON_RECORDED}\n          </span>\n        )}\n      </div>\n      {reasons.all.length', "'No reason'}\n          </span>\n        )}\n      </div>\n      {reasons.all.length"), 'deciding reason is printed first');
    some(mutated('table', 'reasons.all.length > 1 && (', 'reasons.all.length > 99 && ('), 'one button away');
    some(mutated('table', "evidence.state === 'none' ? CORES_NONE : CORES_NOT_RECORDED", 'CORES_NONE'), 'told apart');
    some(mutated('table', '{assembledNoStructureNote(assembledOnly)}', ''), 'gets no structure');
    some(mutated('table', 'data-testid="core-left-out"', 'data-testid="x"'), 'left out');
    some(mutated('table', '{AGREEMENT_WORDS[core.agreement]}', ''), 'A-T module count');
    some(mutated('table', '{core.integrity.word}</td>', '</td>'), 'integrity');
    some(mutated('table', 'as the predictor gave it', 'as a probability'), 'predictors');
    some(mutated('analog', '{ANALOG_NO_STRUCTURE}', ''), 'no structure is recorded');
    some(mutated('analog', 'Accession</dt>', 'SMILES</dt>'), 'mentions a SMILES');
    some(mutated('analog', '<dt className="text-slate-600 dark:text-slate-400">Compound</dt>', '<dt className="text-slate-600 dark:text-slate-400"><a href="https://example.org">Compound</a></dt>'), 'nothing but text');
    some(mutated('analog', "view.state === 'none' ? ANALOG_NONE : ANALOG_NOT_RECORDED", 'ANALOG_NONE'), 'told apart');
    some(mutated('analog', '{hit.basis && <span', '{false && <span'), 'the number it is');
    some(mutated('hint', '{HINT_TITLE}', 'Predicted structure'), 'not a prediction');
    some(mutated('hint', '<p data-testid="hint-smiles-not-drawn">{HINT_NOT_DRAWN}</p>', ''), 'not drawn');
    some(mutated('hint', 'Hint, not a prediction', 'Prediction'), 'labelled as one');
    // T245, T246: the block shows one image, the drawing the record carries; a SMILES (or anything else) injected or drawn is still a finding
    some(mutated('hint', '<code\n                  data-testid="hint-smiles-text"', '<div dangerouslySetInnerHTML={{ __html: group.smiles }} /><code\n                  data-testid="hint-smiles-text"'), 'only the drawing the record carries');
    some(mutated('hint', '<code\n                  data-testid="hint-smiles-text"', '<img src={structureImageSrc(group.smiles)} alt="" /><code\n                  data-testid="hint-smiles-text"'), 'only the drawing the record carries');
    some(mutated('hint', '<code\n                  data-testid="hint-smiles-text"', '<svg /><code\n                  data-testid="hint-smiles-text"'), 'structure canvas');
    some(mutated('hint', "import type { TierAStructurePrediction } from '../../types/bgc';", "import type { TierAStructurePrediction } from '../../types/bgc';\nimport { ChemicalStructureViewer } from './ChemicalStructureViewer';"), 'structure canvas');
    some(mutated('hint', 'break-all select-all', 'break-all'), 'text, as the report holds it');
    some(mutated('hint', 'data-testid="hint-fragment"', 'data-testid="x"'), 'flagged as one');
    some(mutated('hint', 'Wildcard check not recorded', 'Whole compound'), 'not called whole');
    some(mutated('hint', 'group.withheldFrom.length > 0', 'true'), 'only when the record says so');
    some(mutated('hint', "view.state === 'none' ? HINT_NONE : HINT_NOT_RECORDED", 'HINT_NONE'), 'told apart');
    // T245: the drawing
    some(mutated('hint', 'src={structureImageSrc(markup)}', 'src={`data:image/svg+xml,${markup}`}'), 'through structureImageSrc');
    some(mutated('hint', '{group.drawing.state === \'drawn\' && <HintDrawing', '<div dangerouslySetInnerHTML={{ __html: group.smiles }} />\n                {group.drawing.state === \'drawn\' && <HintDrawing'), 'through structureImageSrc');
    some(mutated('hint', "import { drawingBox, structureImageSrc } from '../../utils/structureSvg';", "import { drawingBox, structureImageSrc } from '../../utils/structureSvg';\nimport { ChemicalStructureViewer } from './ChemicalStructureViewer';"), 'structure canvas');
    some(mutated('hint', "import { drawingBox, structureImageSrc } from '../../utils/structureSvg';", "import { drawingBox, structureImageSrc, someOther } from '../../utils/structureSvg';"), 'only drawingBox and structureImageSrc');
    some(mutated('hint', "{group.drawing.state === 'drawn' && <HintDrawing group={group} drawing={group.drawing} />}", "{group.drawing.state !== 'none' && <HintDrawing group={group} drawing={group.drawing} />}"), 'only where the record carries its drawing');
    some(mutated('hint', '<figcaption className="text-xs font-semibold text-slate-800 dark:text-slate-100 break-words">{HINT_TITLE}</figcaption>', ''), 'right above every drawing');
    some(mutated('hint', 'aria-label={HINT_DRAWING_REGION}\n        tabIndex={0}', 'aria-label={HINT_DRAWING_REGION}'), 'labelled scroll region');
    some(mutated('hint', 'alt={hintDrawingName(group)}', 'alt=""'), 'image named');
    some(mutated('hint', 'style={box ? { width: box.width, height: box.height } : undefined}', 'style={undefined}'), 'own size');
    some(mutated('hint', 'className="block max-w-none dark:filter', 'className="block max-w-full dark:filter'), 'own size');
    some(mutated('hint', 'className="block max-w-none dark:filter', 'className="block max-w-none object-contain dark:filter'), 'own size');
    some(mutated('hint', 'dark:filter dark:invert dark:hue-rotate-180', 'dark:filter'), 'inverts the drawing');
    some(mutated('hint', '{HINT_WILDCARD_KEY}', ''), 'what its * is');
    some(mutated('hint', '{view.drawingsRecorded ? (', '{true ? ('), '"shown as text"');
    some(mutated('hint', '{HINT_DRAWING_NONE}', ''), 'says so');
    some(mutated('viewer', '<StructureRouteNote prediction={prediction} />', '<StructureRouteNote prediction={prediction} /><HintSmilesBlock prediction={prediction} />'), 'must not read or draw the hint');
    some(mutated('viewer', 'const currentSmiles = allIsomers[selectedIsomerIdx] || smiles;', 'const currentSmiles = allIsomers[selectedIsomerIdx] || smiles || hintSmiles(prediction)?.groups?.[0]?.smiles;'), 'must not read or draw the hint');
    some(mutated('table', 'Core enzymes and the route of each', 'Tier A cores and the route of each'), 'Tier');
  });
});

describe('The BGC page says when a module of the structure took the first drawable call and not the tool\'s top call (T239)', () => {
  // T239 (Chemical Structure guide 2.3 and 4.11, decision D19): where the headline took the first call RAIChU can draw for an A domain whose top call it cannot,
  // the ribbon prints the call drawn and the domain table the top call, each true; the page says why they differ, in both places, in the record's words.
  // The record is read by `utils/firstDrawableCall.ts` alone (the T231 scan above lists its fields), so what this block pins is what the components DO with
  // its notes: the page reads them once and hands them to both views as a required prop, the ribbon's module and the table's row say it (the module's
  // accessible name and the row's too), the table's note prints the recorded reason unchanged, no component words the sentence itself, the classes hold
  // both themes and the 12.33 px floor, the note fits the scroller's visible width, and a record with no note renders as before.
  const ts = createRequire(import.meta.url)('typescript');
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
  const strip = (code) => code.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:])\/\/.*$/gm, '$1');
  const source = () => ({
    page: read('pages/VisualizerPage.tsx'),
    ribbon: read('components/structure/AssemblyRibbon.tsx'),
    table: read('components/structure/CatalyticDomainTable.tsx'),
  });

  /** The attributes (name -> initializer text) of every JSX element called `name` in `code`. */
  function attributesOf(code, name) {
    const sf = ts.createSourceFile('x.tsx', code, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
    const found = [];
    const visit = (node) => {
      const opening = ts.isJsxSelfClosingElement(node) ? node : ts.isJsxElement(node) ? node.openingElement : null;
      if (opening && opening.tagName.getText(sf) === name) {
        found.push(Object.fromEntries(opening.attributes.properties.filter(ts.isJsxAttribute).map((a) => [a.name.getText(sf), a.initializer ? a.initializer.getText(sf) : 'true'])));
      }
      ts.forEachChild(node, visit);
    };
    visit(sf);
    return found;
  }

  function findings({ page, ribbon, table }) {
    const found = [];
    // the page reads the notes once, after `noEngine`, and hands the same map to the two views
    if (!page.includes("import { firstDrawableCalls } from '../utils/firstDrawableCall';")) found.push('the page imports firstDrawableCalls');
    if (page.split('const firstDrawable = firstDrawableCalls(currentBgc.structure_prediction);').length !== 2) found.push('the page reads the notes once, from the Chemical Structure record of the cluster on screen');
    if (page.indexOf('const noEngine = noEngineWords(') < 0 || !(page.indexOf('const noEngine = noEngineWords(') < page.indexOf('const firstDrawable = '))) found.push('the notes are read after noEngine, with the other Chemical Structure views of the page');
    for (const name of ['AssemblyRibbon', 'CatalyticDomainTable']) {
      const instances = attributesOf(page, name);
      if (instances.length !== 1 || instances[0].firstDrawable !== '{firstDrawable}') found.push(`<${name}> must get firstDrawable={firstDrawable} (the same notes as the other view)`);
    }
    // both components: the prop is required (a caller that forgets it is a type error, not an unexplained module), and none words the sentence itself
    for (const [label, code] of [['AssemblyRibbon', ribbon], ['CatalyticDomainTable', table]]) {
      if (!/\n  firstDrawable: FirstDrawableNotes;/.test(code)) found.push(`${label}: firstDrawable must be a required prop (FirstDrawableNotes)`);
      if (/Drawn with|not the top call|first drawable call|FunSuite heuristic/.test(strip(code))) found.push(`${label}: the sentence and the rule come from utils/firstDrawableCall.ts, never from the component`);
      if (/\.metadata\b|first_drawable|top_call|used_call|selection_reason/.test(strip(code))) found.push(`${label}: reads the record: it gets the notes of firstDrawableCalls()`);
    }
    // the ribbon: only a module with a domain record, only while its monomer is the call drawn, in the name and under the locus tag
    if (!ribbon.includes('const note = noteFor(firstDrawable, domain.domain_id, monomer);')) found.push('the ribbon asks noteFor() with the module\'s domain and the monomer it prints');
    if (!(ribbon.indexOf('if (!domain) {') >= 0 && ribbon.indexOf('if (!domain) {') < ribbon.indexOf('noteFor('))) found.push('a module with no domain record is a plain box: noteFor() comes after its branch');
    if (!ribbon.includes("${note ? `. ${noteName(note)}` : ''}`}")) found.push('the module\'s accessible name carries the note (rule, then sentence)');
    const ribbonNote = ribbon.match(/\{note && \(\s*<div\s+data-testid="first-drawable-note"\s+className="([^"]*)"\s*>\s*\{note\.rule && <div className="font-semibold">\{note\.rule\}<\/div>\}\s*<div>\{note\.summary\}<\/div>\s*<\/div>\s*\)\}/);
    if (!ribbonNote) found.push('the ribbon draws the rule and the sentence of the note, and nothing else, under the module\'s locus line');
    else {
      for (const cls of ['text-caption', 'text-slate-600 dark:text-slate-400', '[overflow-wrap:anywhere]', 'max-w-[13rem]', 'text-center']) if (!ribbonNote[1].split(/\s+/).join(' ').includes(cls)) found.push(`the ribbon's note needs ${cls}`);
      if (/opacity|text-xs|text-\[|animate-/.test(ribbonNote[1])) found.push('the ribbon\'s note is no dimmed or sub-floor text');
    }
    if ((ribbon.match(/first-drawable-note/g) ?? []).length !== 1) found.push('one note per module');
    // the table: the domain of the row, the sentence in the row's name, an always-shown note under the row (before the alternatives), the recorded reason unchanged
    if (!table.includes('const note = noteFor(firstDrawable, domain_id_placeholder);'.replace('domain_id_placeholder', 'dom.domain_id'))) found.push('the table asks noteFor() with the row\'s domain and no monomer');
    if (!table.includes("${note ? `. ${note.summary}` : ''}`}")) found.push('the row\'s accessible name carries the sentence');
    const at = (needle) => table.indexOf(needle);
    if (!(at('onClick={() => onSelectDomain(dom)}') < at('data-testid="first-drawable-note"') && at('data-testid="first-drawable-note"') < at('Expanded Alternatives Row'))) found.push('the note row sits under its domain row, before the alternatives row');
    if ((table.match(/first-drawable-note/g) ?? []).length !== 1) found.push('one note row per domain, under that domain\'s row');
    if (!/\{note && \(\s*<tr data-testid="first-drawable-note">\s*<td colSpan=\{7\} className="p-0">/.test(table)) found.push('the note is its own row, one cell as wide as the table');
    if ((table.match(/<th scope="col"/g) ?? []).length !== 7 || (table.match(/<th\b/g) ?? []).length !== 7) found.push('the note\'s colSpan is the table\'s seven columns');
    const noteBlock = table.slice(at('data-testid="first-drawable-note"'), at('Expanded Alternatives Row'));
    if (!/role="note"\s+className="[^"]*border border-amber-700 dark:border-amber-500 bg-amber-50 dark:bg-amber-950\/30[^"]*"/.test(noteBlock)) found.push('the note is a role="note" with the amber pair of the bypass note, both themes');
    if (!/text-xs leading-relaxed text-amber-900 dark:text-amber-200 \[overflow-wrap:anywhere\]/.test(noteBlock)) found.push('the note\'s text is text-xs, amber-900 / dark amber-200 and breaks anywhere');
    if (!/<Info className="[^"]*text-amber-800 dark:text-amber-300" aria-hidden="true" \/>/.test(noteBlock)) found.push('the note\'s icon is decorative and has its dark pair');
    if (!/\{note\.rule && <p className="font-semibold">\{note\.rule\}<\/p>\}\s*<p>\{note\.summary\}\.<\/p>/.test(noteBlock)) found.push('the note says the rule and the sentence');
    if (!/\{note\.reason === null \? \(\s*FIRST_DRAWABLE_NO_REASON\s*\) : \(\s*<>\s*<span className="font-semibold">\{FIRST_DRAWABLE_REASON_LABEL\}<\/span>\s*\{note\.reason\}\s*<\/>\s*\)\}/.test(noteBlock) || /note\.reason\.[a-zA-Z]/.test(noteBlock)) found.push('the reason is printed as recorded under its label, and a note with none says so');
    if (!noteBlock.includes('w-[100cqw]') || /\bsticky\b|\bshrink-0 flex-wrap|flex-wrap shrink-0/.test(noteBlock.replace('shrink-0 text-amber', 'text-amber'))) found.push('the note is as wide as the scroller\'s visible part (100cqw), not the table');
    if (!table.includes('const noted = domains.some((dom) => noteFor(firstDrawable, dom.domain_id) !== null);') || !table.includes("<div className={noted ? 'overflow-x-auto [container-type:inline-size]' : 'overflow-x-auto'}>")) found.push('the scroller is a size container only while a note exists: a record with none renders as before');
    if (/\bsticky\b/.test(strip(table))) found.push('the table has no sticky element (T170 lists the bars of the page)');
    return found;
  }

  it('wires the notes from the page to the ribbon and the table, worded from the record, in both themes', () => {
    assert.deepStrictEqual(findings(source()), []);
  });

  it('runs its scan over mutated sources (the scan itself)', () => {
    const base = source();
    const mutated = (key, from, to) => {
      assert.ok(base[key].includes(from), `mutation anchor missing in ${key}: ${from} (the source no longer has this shape)`);
      return findings({ ...base, [key]: base[key].replace(from, to) });
    };
    const some = (found, text) => assert.ok(found.some((f) => f.includes(text)), `expected a finding about "${text}", got ${JSON.stringify(found)}`);
    // the page
    some(mutated('page', "import { firstDrawableCalls } from '../utils/firstDrawableCall';", ''), 'imports firstDrawableCalls');
    some(mutated('page', 'const firstDrawable = firstDrawableCalls(currentBgc.structure_prediction);', 'const firstDrawable = new Map();'), 'reads the notes once');
    some(mutated('page', '  const firstDrawable = firstDrawableCalls(currentBgc.structure_prediction);\n', ''), 'reads the notes once');
    some(mutated('page', '                noEngine={noEngine}\n                firstDrawable={firstDrawable}\n              />\n            )}\n\n            {currentBgc.structure_prediction?.a_domains', '                noEngine={noEngine}\n              />\n            )}\n\n            {currentBgc.structure_prediction?.a_domains'), '<AssemblyRibbon> must get firstDrawable');
    some(mutated('page', '                noEngine={noEngine}\n                firstDrawable={firstDrawable}\n              />\n            )}\n          </div>\n        )}\n\n        {shownTab === \'classification\'', '                noEngine={noEngine}\n              />\n            )}\n          </div>\n        )}\n\n        {shownTab === \'classification\''), '<CatalyticDomainTable> must get firstDrawable');
    some(mutated('page', '                noEngine={noEngine}\n                firstDrawable={firstDrawable}\n              />\n            )}\n          </div>\n        )}\n\n        {shownTab === \'classification\'', '                noEngine={noEngine}\n                firstDrawable={new Map()}\n              />\n            )}\n          </div>\n        )}\n\n        {shownTab === \'classification\''), '<CatalyticDomainTable> must get firstDrawable');
    // the ribbon
    some(mutated('ribbon', '  firstDrawable: FirstDrawableNotes;\n', '  firstDrawable?: FirstDrawableNotes;\n'), 'AssemblyRibbon: firstDrawable must be a required prop');
    some(mutated('ribbon', 'noteFor(firstDrawable, domain.domain_id, monomer)', 'noteFor(firstDrawable, domain.domain_id)'), 'the monomer it prints');
    some(mutated('ribbon', 'noteFor(firstDrawable, domain.domain_id, monomer)', 'firstDrawable.get(domain.domain_id)'), 'the monomer it prints');
    some(mutated('ribbon', "${note ? `. ${noteName(note)}` : ''}`}", '`}'), 'accessible name carries the note');
    some(mutated('ribbon', "${note ? `. ${noteName(note)}` : ''}", "${note ? `. ${note.summary}` : ''}"), 'accessible name carries the note');
    some(mutated('ribbon', '{note.rule && <div className="font-semibold">{note.rule}</div>}', ''), 'draws the rule and the sentence');
    some(mutated('ribbon', '<div>{note.summary}</div>', '<div>Drawn with the second call, not the top call</div>'), 'come from utils/firstDrawableCall.ts');
    some(mutated('ribbon', '<div>{note.summary}</div>', '<div>{note.summary} ({note.used.substrate})</div>'), 'draws the rule and the sentence');
    some(mutated('ribbon', 'text-caption leading-snug text-slate-600 dark:text-slate-400', 'text-xs leading-snug text-slate-600 dark:text-slate-400'), 'needs text-caption');
    some(mutated('ribbon', 'text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]', 'text-slate-600 [overflow-wrap:anywhere]'), 'text-slate-600 dark:text-slate-400');
    some(mutated('ribbon', ' [overflow-wrap:anywhere]"\n                    >', '"\n                    >'), '[overflow-wrap:anywhere]');
    some(mutated('ribbon', 'max-w-[13rem]', 'max-w-[20rem]'), 'max-w-[13rem]');
    some(mutated('ribbon', 'max-w-[13rem] text-center', 'max-w-[13rem] text-center opacity-70'), 'dimmed');
    some(mutated('ribbon', '            if (!domain) {', '            const early = noteFor(firstDrawable, "x");\n            if (!domain) {'), 'plain box');
    some(mutated('ribbon', "const confidence = ribbonConfidence(monomer, domain);", "const confidence = domain.metadata?.first_drawable_calls ?? ribbonConfidence(monomer, domain);"), 'reads the record');
    // the table
    some(mutated('table', '  firstDrawable: FirstDrawableNotes;\n', '  firstDrawable?: FirstDrawableNotes;\n'), 'CatalyticDomainTable: firstDrawable must be a required prop');
    some(mutated('table', 'noteFor(firstDrawable, dom.domain_id);', 'noteFor(firstDrawable, dom.domain_id, dom.predicted_substrate ?? undefined);'), 'no monomer');
    some(mutated('table', "${note ? `. ${note.summary}` : ''}`}", '`}'), 'row\'s accessible name carries the sentence');
    some(mutated('table', '                  {note && (\n                    <tr data-testid="first-drawable-note">', '                  {false && (\n                    <tr data-testid="first-drawable-note">'), 'its own row');
    some(mutated('table', '<td colSpan={7} className="p-0">\n                        <div className="w-[100cqw] px-4 py-2">', '<td colSpan={6} className="p-0">\n                        <div className="w-[100cqw] px-4 py-2">'), 'its own row');
    some(mutated('table', 'role="note"\n', ''), 'role="note"');
    some(mutated('table', 'bg-amber-50 dark:bg-amber-950/30 px-3 py-2"\n                          >\n                            <Info', 'bg-amber-50 px-3 py-2"\n                          >\n                            <Info'), 'amber pair');
    some(mutated('table', 'text-amber-900 dark:text-amber-200 [overflow-wrap:anywhere]', 'text-amber-900 [overflow-wrap:anywhere]'), 'amber-900');
    some(mutated('table', 'text-xs leading-relaxed text-amber-900', 'text-[11px] leading-relaxed text-amber-900'), 'text-xs');
    some(mutated('table', 'text-amber-800 dark:text-amber-300" aria-hidden="true" />\n                            <div className="min-w-0 space-y-1', 'text-amber-800 dark:text-amber-300" />\n                            <div className="min-w-0 space-y-1'), 'decorative');
    some(mutated('table', '{note.rule && <p className="font-semibold">{note.rule}</p>}', ''), 'says the rule and the sentence');
    some(mutated('table', '<p>{note.summary}.</p>', '<p>Drawn with the second call.</p>'), 'come from utils/firstDrawableCall.ts');
    some(mutated('table', '                                    {note.reason}\n', '                                    {note.reason.toLowerCase()}\n'), 'printed as recorded');
    some(mutated('table', '{note.reason === null ? (', '{false ? ('), 'printed as recorded');
    some(mutated('table', '<span className="font-semibold">{FIRST_DRAWABLE_REASON_LABEL}</span>', '<span className="font-semibold">Reason: </span>'), 'printed as recorded');
    some(mutated('table', '<div className="w-[100cqw] px-4 py-2">', '<div className="sticky left-0 w-[100cqw] px-4 py-2">'), 'sticky');
    some(mutated('table', '<div className="w-[100cqw] px-4 py-2">', '<div className="px-4 py-2">'), '100cqw');
    some(mutated('table', "<div className={noted ? 'overflow-x-auto [container-type:inline-size]' : 'overflow-x-auto'}>", '<div className="overflow-x-auto [container-type:inline-size]">'), 'size container only while a note exists');
    some(mutated('table', "const noted = domains.some((dom) => noteFor(firstDrawable, dom.domain_id) !== null);", 'const noted = true;'), 'size container only while a note exists');
    some(mutated('table', 'Expanded Alternatives Row */}', 'Expanded Alternatives Row */}\n                  {note && <tr data-testid="first-drawable-note"><td colSpan={7} /></tr>}'), 'one note row per domain');
  });
});

describe('The BGC page header lets a long cluster id and sample name wrap, so every BGC page fits 320 px in both emulations (T247)', () => {
  // Measured on the T245 base build (headless Chrome, `documentElement.scrollWidth` against `clientWidth`, all 116 BGC pages of the
  // demo's NC_007199.1 and NC_007198.1, Rickiella_edulis and GCF_000585535.1, 320 and 390 px, mobile emulation on and off, light and
  // dark): with desktop emulation (a classic 6 px scrollbar, 314 px of client width at 320 px) the pages of BGC_030, BGC_031, BGC_032,
  // BGC_033 and BGC_039 of Rickiella_edulis were 316 px wide. The breadcrumb `BGC Explorer / <id>` was one nowrap flex row, so its
  // minimum width was "Explorer", the slash and the whole id (184 px for 23 monospace characters), and with the back button the
  // header's text block ended 2 px past the window; a 90-character id or sample name (an uploaded name, T171) made the page 25 to
  // 538 px too wide from 1024 px down. The fix is the T171 / T205 one: the breadcrumb row wraps (the id drops under "BGC Explorer /"
  // when the two do not fit one line), the id and the "Cluster N of M in <sample>" line break anywhere, the text block and its group
  // can shrink, and the Prev / Next switcher keeps its width beside a long id, which breaks instead (without `shrink-0` a 90-character
  // id squeezed "Prev BGC" and "Next BGC" onto two lines each at 640, 768 and 1024 px). Nothing is clipped: the whole id stays
  // readable. The scan reads the page with the TypeScript compiler and the shared `textWrapFindings` of T205, and adds the header's
  // own rules.
  const ts = createRequire(import.meta.url)('typescript');
  const page = fs.readFileSync(path.join(webSrcDir, 'pages', 'VisualizerPage.tsx'), 'utf-8');
  const CLIPS = /^(?:overflow-(?:x-)?(?:hidden|clip)|truncate|text-ellipsis|whitespace-nowrap|line-clamp-\d+)$/;

  /** What in the BGC page header can widen a narrow page, squeeze the switcher or hide part of a recorded name. */
  function headerFindings(source, label = 'VisualizerPage.tsx') {
    const sf = ts.createSourceFile('x.tsx', source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
    const found = [];
    const line = (node) => sf.getLineAndCharacterOfPosition(node.getStart(sf)).line + 1;
    const opening = (node) => (ts.isJsxElement(node) ? node.openingElement : ts.isJsxSelfClosingElement(node) ? node : null);
    const attr = (node, name) => opening(node)?.attributes.properties.find((a) => ts.isJsxAttribute(a) && a.name.getText(sf) === name);
    const tokensOf = (node) => {
      const initializer = attr(node, 'className')?.initializer;
      if (!initializer) return [];
      const strings = [];
      const collect = (n) => {
        if (ts.isStringLiteralLike(n) || ts.isTemplateHead(n) || ts.isTemplateMiddle(n) || ts.isTemplateTail(n)) strings.push(n.text);
        ts.forEachChild(n, collect);
      };
      collect(initializer);
      return strings.join(' ').split(/\s+/).filter(Boolean);
    };
    const elements = (node) => (ts.isJsxElement(node) ? node.children.filter((c) => ts.isJsxElement(c) || ts.isJsxSelfClosingElement(c)) : []);
    const descendants = (node) => {
      const all = [];
      const walk = (n) => {
        if (ts.isJsxElement(n) || ts.isJsxSelfClosingElement(n)) all.push(n);
        ts.forEachChild(n, walk);
      };
      ts.forEachChild(node, walk);
      return all;
    };
    const parentElement = (node) => {
      let n = node.parent;
      while (n && !ts.isJsxElement(n)) n = n.parent;
      return n ?? null;
    };
    let back = null;
    const find = (n) => {
      if (!back && (ts.isJsxElement(n) || ts.isJsxSelfClosingElement(n)) && opening(n).tagName.getText(sf) === 'button') {
        const label = attr(n, 'aria-label')?.initializer;
        if (label && ts.isStringLiteral(label) && label.text === 'Back to BGC Explorer') back = n;
      }
      ts.forEachChild(n, find);
    };
    find(sf);
    const crumbs = back && parentElement(back);
    const row = crumbs && parentElement(crumbs);
    if (!row) return [`${label}: no header row around the "Back to BGC Explorer" button`];
    const switcher = elements(row).find((e) => e !== crumbs && e.getText(sf).includes('Prev BGC'));
    const textBlock = elements(crumbs).find((e) => e !== back);
    const idSpan = descendants(crumbs).find((e) => ts.isJsxElement(e) && e.children.some((c) => ts.isJsxExpression(c) && c.expression?.getText(sf) === 'currentBgc.consolidated_id'));
    const crumbRow = idSpan && parentElement(idSpan);
    const clusterLine = descendants(crumbs).find((e) => ts.isJsxElement(e) && e.children.some((c) => ts.isJsxText(c) && c.getText(sf).trim().startsWith('Cluster')));
    if (!switcher || !textBlock || !idSpan || !crumbRow || !clusterLine) {
      return [`${label}: the header row lost a part (switcher ${!!switcher}, text block ${!!textBlock}, id ${!!idSpan}, breadcrumb row ${!!crumbRow}, cluster line ${!!clusterLine})`];
    }
    // A flex row of texts that cannot wrap, a recorded text that cannot break, a wrapping row with shrink-0 (T205's scan, shared).
    found.push(...textWrapFindings(`${'\n'.repeat(line(crumbs) - 1)}const x = (${crumbs.getText(sf)});`, label));
    const need = (node, token, why) => {
      if (!tokensOf(node).includes(token)) found.push(`${label}:${line(node)}: ${why}: ${token}`);
    };
    need(crumbs, 'min-w-0', 'the back button and texts are one group that can shrink beside the switcher');
    need(textBlock, 'min-w-0', 'the text block can shrink below its longest word');
    need(idSpan, '[overflow-wrap:anywhere]', 'the cluster id breaks anywhere when it alone is wider than the page');
    need(clusterLine, '[overflow-wrap:anywhere]', 'the "Cluster N of M in <sample>" line breaks an uploaded sample name anywhere');
    if (tokensOf(crumbRow).some((t) => /^gap-\d/.test(t)) || !tokensOf(crumbRow).some((t) => /^gap-y-/.test(t))) {
      found.push(`${label}:${line(crumbRow)}: a wrapping breadcrumb row names its row gap (gap-x-2 gap-y-0): a bare gap-N puts that gap between the id and "BGC Explorer /" once it wraps`);
    }
    need(switcher, 'shrink-0', 'the Prev / Next switcher keeps its width beside a long id (the id breaks instead of "Prev BGC" wrapping)');
    if (tokensOf(switcher).includes('flex-wrap')) found.push(`${label}:${line(switcher)}: the switcher never wraps: its two buttons hold fixed labels (219 px at 320 px, which fits), and flex-wrap with shrink-0 is T171's trap`);
    const switcherSlots = [];
    const slots = (n) => {
      if (ts.isJsxExpression(n) && n.expression && n.parent && (ts.isJsxElement(n.parent) || ts.isJsxFragment(n.parent))) switcherSlots.push(n.expression.getText(sf));
      ts.forEachChild(n, slots);
    };
    slots(switcher);
    if (switcherSlots.length) found.push(`${label}:${line(switcher)}: the switcher draws recorded text ({${switcherSlots.join('}, {')}}): its width is no longer fixed, so shrink-0 can widen the page`);
    for (const node of [row, ...descendants(row)]) {
      const clipped = tokensOf(node).filter((t) => CLIPS.test(t));
      if (clipped.length) found.push(`${label}:${line(node)}: the header row hides part of a name (${clipped.join(' ')}): break it, never clip it`);
    }
    return found;
  }

  it('lets the id and the sample name break, the breadcrumb row wrap and the text block shrink, and keeps the switcher whole', () => {
    assert.deepStrictEqual(headerFindings(page), []);
  });

  it('flags a header that can widen the page, squeeze the switcher or clip a name (the scan itself)', () => {
    const mutated = (from, to) => {
      assert.ok(page.includes(from), `mutation anchor missing: ${from} (the header no longer has this shape: the test above says why)`);
      return headerFindings(page.replace(from, to));
    };
    const some = (found, text) => assert.ok(found.some((f) => f.includes(text)), `expected a finding about "${text}", got ${JSON.stringify(found)}`);
    const only = (found, text) => assert.ok(found.length === 1 && found[0].includes(text), `expected one finding about "${text}", got ${JSON.stringify(found)}`);
    // The base's header (T245 tip): every rule of the scan fails on it.
    const base = page
      .replace('<div className="flex min-w-0 items-center gap-3">', '<div className="flex items-center gap-3">')
      .replace('<div className="min-w-0">\n            <div className="flex flex-wrap items-center gap-x-2 gap-y-0">', '<div>\n            <div className="flex items-center gap-2">')
      .replace('<span className="min-w-0 text-xs font-mono text-cyan-700 dark:text-cyan-300 font-semibold [overflow-wrap:anywhere]">', '<span className="text-xs font-mono text-cyan-700 dark:text-cyan-300 font-semibold">')
      .replace('text-xs text-slate-600 dark:text-slate-400 font-medium [overflow-wrap:anywhere]', 'text-xs text-slate-600 dark:text-slate-400 font-medium')
      .replace('<div className="flex shrink-0 items-center gap-2 self-end sm:self-auto">', '<div className="flex items-center gap-2 self-end sm:self-auto">');
    assert.notStrictEqual(base, page);
    const baseFindings = headerFindings(base);
    for (const text of ['no flex-wrap', '{currentBgc.consolidated_id}', '{currentIndex + 1}', '{report.sample_id}', 'can shrink beside the switcher', 'below its longest word', 'names its row gap', 'keeps its width beside a long id']) some(baseFindings, text);
    // One rule at a time.
    some(mutated('flex flex-wrap items-center gap-x-2 gap-y-0', 'flex items-center gap-x-2 gap-y-0'), 'no flex-wrap');
    only(mutated('flex flex-wrap items-center gap-x-2 gap-y-0', 'flex flex-wrap items-center gap-2'), 'names its row gap');
    some(mutated('flex flex-wrap items-center gap-x-2 gap-y-0', 'flex flex-wrap shrink-0 items-center gap-x-2 gap-y-0'), 'never carries shrink-0');
    const idFindings = mutated('font-semibold [overflow-wrap:anywhere]">{currentBgc.consolidated_id}', 'font-semibold">{currentBgc.consolidated_id}');
    some(idFindings, '{currentBgc.consolidated_id}');
    some(idFindings, 'the cluster id breaks anywhere');
    const lineFindings = mutated('font-medium [overflow-wrap:anywhere]', 'font-medium');
    for (const text of ['{currentIndex + 1}', '{report.sample_id}', 'breaks an uploaded sample name']) some(lineFindings, text);
    only(mutated('<div className="flex min-w-0 items-center gap-3">', '<div className="flex items-center gap-3">'), 'can shrink beside the switcher');
    only(mutated('<div className="min-w-0">\n            <div className="flex flex-wrap', '<div>\n            <div className="flex flex-wrap'), 'below its longest word');
    only(mutated('flex shrink-0 items-center gap-2 self-end', 'flex items-center gap-2 self-end'), 'keeps its width beside a long id');
    some(mutated('flex shrink-0 items-center gap-2 self-end', 'flex flex-wrap shrink-0 items-center gap-2 self-end'), 'the switcher never wraps');
    only(mutated('<span>Next BGC</span>', '<span>Next: {nextBgc?.consolidated_id}</span>'), 'the switcher draws recorded text');
    only(mutated('font-semibold [overflow-wrap:anywhere]">{currentBgc', 'font-semibold [overflow-wrap:anywhere] truncate">{currentBgc'), 'hides part of a name');
    only(mutated('<div className="flex flex-col sm:flex-row items-start', '<div className="flex flex-col sm:flex-row overflow-hidden items-start'), 'hides part of a name');
    only(mutated('aria-label="Back to BGC Explorer"', 'aria-label="Back"'), 'no header row');
  });
});

describe('A step number is spelled in utils/steps.ts only; the stages and labels come from one catalogue (T253)', () => {
  // Decision 30 (`docs/pipeline_five_steps.md` §1, §3.7, §3.8): a step is named by its function everywhere in the interface, and its
  // number appears only in a badge ("Step 3"), which `utils/steps.ts` spells (`stepBadge`, `stepLabel`) from the catalogue that
  // `steps.test.mjs` keeps equal to `pipeline_steps.py`. A "Step <digit>" anywhere else in the app (a JSX text, a string, a comment:
  // the old numbering in a comment misleads as surely) is the old numbering, or a number that would drift from the step map; so
  // is a name such as `step2Record` (§3.1 renames them by function), and so is a number put after "Step " at run time
  // (`Step {st.step}`: the funnel's stages printed the old numbers that way). A docs path names the step by function since T254
  // (`docs/chemical_structure.md`), so it holds no number either.
  const STEP_NUMBER = /steps? ?\d|\bsteps? \$?\{/i;
  const appFiles = () =>
    getAllFiles(webSrcDir, ['.ts', '.tsx']).filter((file) => !path.relative(webSrcDir, file).startsWith('tests'));
  const stepNumberFindings = (sources) => {
    const found = [];
    for (const [rel, code] of Object.entries(sources)) {
      if (rel === path.join('utils', 'steps.ts')) continue;
      code.split('\n').forEach((line, index) => {
        if (STEP_NUMBER.test(line)) found.push(`${rel}:${index + 1}: ${line.trim().slice(0, 120)}`);
      });
    }
    return found;
  };
  const sources = Object.fromEntries(appFiles().map((file) => [path.relative(webSrcDir, file), fs.readFileSync(file, 'utf-8')]));
  const read = (rel) => sources[rel];

  it('writes no "Step <digit>" outside utils/steps.ts', () => {
    assert.ok(Object.keys(sources).length > 50, 'the app sources must be found');
    assert.deepStrictEqual(stepNumberFindings(sources), []);
  });

  it('flags a step number written anywhere else (the scan itself)', () => {
    const viewer = path.join('components', 'structure', 'ChemicalStructureViewer.tsx');
    const mutated = (rel, from, to) => {
      assert.ok(sources[rel].includes(from), `mutation anchor missing in ${rel}: ${from}`);
      return { ...sources, [rel]: sources[rel].replace(from, to) };
    };
    const one = (src, where) => {
      const found = stepNumberFindings(src);
      assert.ok(found.length === 1 && found[0].startsWith(where), `expected one finding in ${where}, got ${JSON.stringify(found)}`);
    };
    one(mutated(viewer, 'This BGC has no Chemical Structure record.', 'This BGC has no Step 3 record.'), viewer);
    one(mutated('App.tsx', '// Match #/discovery (Unified Discovery Studio)', '// Match #/discovery (Steps 3-5)'), 'App.tsx');
    one(mutated(path.join('pages', 'VisualizerPage.tsx'), 'label: stepLabel(CHEMICAL_STRUCTURE),', "label: 'Step 3: Chemical Structure',"), path.join('pages', 'VisualizerPage.tsx'));
    one(mutated(path.join('pages', 'AboutPipelinePage.tsx'), '{stepBadge(BGC_MINING)}', 'STEP 1'), path.join('pages', 'AboutPipelinePage.tsx'));
    one(mutated(path.join('components', 'discovery', 'TractabilityFunnel.tsx'), '<span>{stepBadge(st.step)}</span>', '<span>Step {st.step}</span>'), path.join('components', 'discovery', 'TractabilityFunnel.tsx'));
    one(mutated(path.join('pages', 'DiscoveryPage.tsx'), '{stepBadge(CHEMICAL_CLASSIFICATION)} &bull;', '{`Step ${order}`} &bull;'), path.join('pages', 'DiscoveryPage.tsx'));
    one(mutated(path.join('pages', 'VisualizerPage.tsx'), "import { noEngineWords } from '../utils/chemicalStructureRecord';", "import { noEngineWords } from '../utils/step2Record';"), path.join('pages', 'VisualizerPage.tsx'));
    // the catalogue itself spells the badge
    assert.deepStrictEqual(stepNumberFindings({ [path.join('utils', 'steps.ts')]: 'export const x = `Step ${n}`; // "Step 3"' }), []);
  });

  it('labels the navigation, the BGC page tabs, the step pages and the launcher from the catalogue', () => {
    const navbar = read(path.join('components', 'layout', 'Navbar.tsx'));
    assert.match(navbar, /label: stepLabel\(step\.id\),/);
    assert.match(navbar, /path: stepRoute\(step\.id\) \?\? '#\/',/);
    const visualizer = read(path.join('pages', 'VisualizerPage.tsx'));
    for (const id of ['CHEMICAL_STRUCTURE', 'CHEMICAL_CLASSIFICATION', 'BIOACTIVITY_PROPERTIES']) {
      assert.ok(visualizer.includes(`label: stepLabel(${id}),`), `the BGC page's ${id} tab is labelled from the catalogue`);
    }
    const discovery = read(path.join('pages', 'DiscoveryPage.tsx'));
    assert.match(discovery, /\{stepBadge\(CHEMICAL_CLASSIFICATION\)\} &bull; \{stepTitle\(CHEMICAL_CLASSIFICATION\)\}/);
    assert.match(discovery, /\{stepBadge\(BIOACTIVITY_PROPERTIES\)\} &bull; \{stepTitle\(BIOACTIVITY_PROPERTIES\)\}/);
    assert.match(read(path.join('components', 'discovery', 'TractabilityFunnel.tsx')), /\{stepBadge\(CHEMICAL_STRUCTURE\)\} &middot; Structure route of each cluster/);
    // the funnel's stages carry the badge of the step that produces what they count
    const funnel = read(path.join('components', 'discovery', 'TractabilityFunnel.tsx'));
    assert.deepStrictEqual([...funnel.matchAll(/\n {6}step: ([A-Z_]+),/g)].map((m) => m[1]), ['BGC_MINING', 'CHEMICAL_STRUCTURE', 'BIOACTIVITY_PROPERTIES', 'BIOACTIVITY_PROPERTIES']);
    assert.strictEqual(funnel.split('{stepBadge(st.step)}').length, 3);
    const home = read(path.join('pages', 'HomePage.tsx'));
    assert.match(home, /\{STEPS\.map\(\(st\) => \{\n\s+const \{ icon: Icon, color, desc \} = STEP_OVERVIEW\[st\.id\];/);
    assert.match(home, /\{stepBadge\(st\.id\)\}/);
    // T266, T316: the launcher says a job runs BGC Annotate beside Chemical Structure and which annotators it has, InterProScan and
    // SMIPS on the BGC proteins only (decision 41): the step is never presented as skipped
    assert.match(home, /\[BGC_ANNOTATE\]: \{[\s\S]{0,300}beside \$\{stepTitle\(CHEMICAL_STRUCTURE\)\}: the antiSMASH and consolidation context, InterProScan 6 \(every member installed on this server, GO terms and pathways\) and SMIPS run on the BGC proteins only, characterized references \(DIAMOND against MIBiG, MITE, Swiss-Prot Fungi and FunBGCs\), orthology, KEGG, COG, GO and EC by eggNOG-mapper with eggNOG 7, CAZyme families and subfamilies by run_dbcan, peptidase families by DIAMOND against MEROPS, transporter classes by DIAMOND against TCDB, localization, transcription factors, the integrity of catalytic sites and cytochrome P450 groups, housekeeping classes and fusions\./);
    assert.doesNotMatch(home, /no runner for it|a job skips it/);
    const about = read(path.join('pages', 'AboutPipelinePage.tsx'));
    // T266, T316: the About page's BGC Annotate card says every job runs it, which annotators write evidence (InterProScan and
    // SMIPS on the BGC proteins only, decision 41) and that reconciliation gives each gene a role (T279), and names its outputs
    assert.match(about, /Annotators so far:<\/strong> every job runs <code className="font-mono">funsuite bgc-annotate<\/code> beside \{stepTitle\(CHEMICAL_STRUCTURE\)\}: the antiSMASH harvest, InterProScan 6 with every member installed \(GO terms and pathways\) and SMIPS on the proteins of the consolidated BGCs only \(no genome-wide run\)/);
    // T277: the catalytic-integrity annotator is among them; T270: the characterized-reference search too; T271: eggNOG-mapper;
    // T272: run_dbcan; T273: MEROPS; T274: TCDB; T278: the P450 annotator
    assert.match(about, /the consolidation context, characterized references \(DIAMOND against MIBiG, MITE, Swiss-Prot Fungi and FunBGCs\), orthology, KEGG, COG, GO and EC \(eggNOG-mapper v3 with eggNOG 7\), CAZyme families and subfamilies \(run_dbcan, a family when two of its three methods agree\), peptidase families \(DIAMOND against MEROPS\), transporter classes and substrates \(DIAMOND against TCDB\), localization, transcription factors, the integrity of catalytic sites \(cited residue rules on HMM alignments\) and cytochrome P450 groups \(PANTHER families, project groups by MMseqs2, CYP51\/CYP61 housekeeping classes, P450-reductase fusions\) write evidence tables;/);
    // T279: reconciliation is built: the card says it gives each gene one role and level, and no longer that none has one
    assert.match(about, /then reconciliation turns that evidence into one role, one evidence level \(E1 to E5\) and a template summary per gene, and counts per role and level per BGC, written in bgc_annotate\.json\./);
    assert.doesNotMatch(about, /so no gene carries a role|reconciliation that gives each gene one role and level is not built/);
    assert.match(about, /Outputs: bgc_annotate\.json, evidence\/\*\.tsv, interproscan\//);
    assert.doesNotMatch(about, /no runner for it|Outputs: none yet/);
    for (const id of ['BGC_MINING', 'BGC_ANNOTATE', 'CHEMICAL_STRUCTURE', 'CHEMICAL_CLASSIFICATION', 'BIOACTIVITY_PROPERTIES']) {
      assert.ok(about.includes(`{stepBadge(${id})}`) && about.includes(`{stepTitle(${id})}`), `the About page's ${id} card reads the catalogue`);
    }
    assert.match(about, /\{STEPS\.filter\(\(s\) => TOOLS_DATA\.some\(\(tool\) => tool\.step === s\.id\)\)\.map\(\(s\) => \(/);
    assert.match(read(path.join('components', 'layout', 'Footer.tsx')), /\{STEPS\.length\} steps &bull; \{STEPS\.map\(\(step\) => step\.title\)\.join\(' · '\)\}/);
  });

  it('shows the stages the server sends, two side by side, a stage a web job does not run as not run, and one message for a job of the old layout', () => {
    const progress = read(path.join('pages', 'ProgressPage.tsx'));
    const api = read(path.join('services', 'api.ts'));
    // the stages are the server's, read through the catalogue's reader; a server of the old layout gets the one message
    assert.match(api, /if \(data && typeof data === 'object' && predatesFiveSteps\(data\)\) throw new Error\(PREDATES_FIVE_STEPS\);/);
    assert.match(api, /stages: readStages\(data\.stages\)/);
    assert.match(progress, /const stages: StageInfo\[\] = catalogue\?\.stages \?\? \[\];/);
    assert.match(progress, /if \(message === PREDATES_FIVE_STEPS\) setPredatesLayout\(true\);/);
    assert.match(progress, /if \(statusRes\.job && predatesFiveSteps\(statusRes\.job\)\) \{/);
    const notice = progress.slice(progress.indexOf('{predatesLayout ? ('), progress.indexOf(') : !catalogue ? ('));
    assert.match(notice, /role="status"/);
    assert.match(notice, /\{PREDATES_FIVE_STEPS\}/);
    assert.match(notice, /bg-amber-50 dark:bg-amber-950\/40 border-2 border-amber-500 dark:border-amber-500\/50/);
    assert.match(notice, /text-amber-900 dark:text-amber-200 break-words \[overflow-wrap:anywhere\]/);
    // the stages that start together stand in one labelled group, under the sentence that says so
    const group = progress.slice(progress.indexOf('return note ? ('), progress.indexOf(') : (', progress.indexOf('return note ? (')));
    assert.match(group, /role="group"\s+aria-labelledby=\{noteId\}/);
    assert.match(group, /border border-slate-300 dark:border-slate-700 bg-slate-100 dark:bg-dark-900\/60/);
    assert.match(group, /<p id=\{noteId\} className="px-1 text-caption font-semibold text-slate-700 dark:text-slate-300">/);
    // a stage a web job does not run: its own icon, the outline of a stage that has not started, its sentence under the title
    assert.match(progress, /isNotRun \? \(\s*<MinusCircle className="w-4 h-4 text-slate-500 dark:text-slate-400" aria-hidden="true" \/>/);
    assert.match(progress, /const isPending = !isPassed && !isRunning && !isStopped;/);
    assert.match(progress, /\) : shownStage && !stageRuns\(shownStage, cards\) \? \(\s*<p className="text-xs text-slate-700 dark:text-slate-300">\{STAGE_NOT_RUN\}<\/p>/);
    // the state of a stage is said in words too, the icon being decorative
    assert.match(progress, /\{hasJob && <span className="sr-only">\{`, \$\{STAGE_STATE_WORDS\[state\]\}`\}<\/span>\}/);
    // the completion text names the steps a web job does not run, never implies them; since T266 it says BGC Annotate's report
    // was written, the step's title from the catalogue
    assert.match(progress, /Not run in a web job: \{stagesNotRun\.map\(\(stage\) => stage\.title\)\.join\(', '\)\}\./);
    assert.match(progress, /BGC coordinates consolidated, the \{stepTitle\(BGC_ANNOTATE\)\} report written, 2D RAIChU chemical structures synthesized/);
    assert.match(progress, /\{stagesRun\} of \{stages\.length\} pipeline steps run in a web job/);
  });
});

describe('A gene shows what the input file names it and no functional annotation of that file (T261, decision 34)', () => {
  // Until T261 the consolidation read the InterPro, Pfam, KEGG, eggNOG, COG, GO, EC, BUSCO, secreted, membrane, MEROPS, CAZy and
  // db_xref notes of the input GenBank into thirteen GeneFeature lists, and the BGC page showed them: six columns and a three-card
  // panel in the gene table, four rows of the track's gene popover, two terms of the global search. The same gene had them or not
  // depending on who annotated the input. The fields left the contract (models.py, bgc.ts, the data dictionary), and every view of a
  // gene now shows its identity: locus tag, name, product, coordinates, strand, and the BGC Mining role. No placeholder stands where a
  // column was. Since T281 two columns come back from the pipeline's own annotation (decision 34): BGC Annotate's role and evidence
  // level, read through utils/annotationRecord.ts, with "Not computed" where the dataset holds no summary.
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
  const REMOVED = ['ec_numbers', 'busco', 'pfam', 'interpro', 'kegg', 'eggnog', 'cog', 'go_terms', 'secreted', 'membrane', 'protease', 'cazyme', 'db_xrefs'];
  const FIELD_READ = new RegExp(`(?:\\?\\.|\\.)(?:${REMOVED.join('|')})\\b|\\[\\s*['"](?:${REMOVED.join('|')})['"]\\s*\\]|^\\s*(?:${REMOVED.join('|')})\\??:`);
  // The databases the removed chips linked to; a link to one from a gene would be an annotation of the input file again.
  const ANNOTATION_LINKS = /genome\.jp\/entry|uniprot\.org\/uniprotkb\?query|orthodb\.org|amigo\.geneontology|ebi\.ac\.uk\/interpro\/entry|enzyme\.expasy\.org|cazy\.org|research\/cog/;
  const stripComments = (source) => source.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '');
  const sources = () => {
    const out = new Map();
    for (const file of getAllFiles(webSrcDir, ['.ts', '.tsx'])) {
      const rel = path.relative(webSrcDir, file);
      if (!rel.startsWith(`tests${path.sep}`)) out.set(rel, fs.readFileSync(file, 'utf-8'));
    }
    return out;
  };

  function fieldFindings(files) {
    const found = [];
    for (const [rel, code] of files) {
      stripComments(code).split('\n').forEach((line, i) => {
        if (FIELD_READ.test(line)) found.push(`${rel}:${i + 1}: ${line.trim()}`);
      });
    }
    return found;
  }

  function viewFindings({ table, track, context, filters, help }) {
    const found = [];
    const code = stripComments(table);
    const headers = [...code.matchAll(/<th scope="col"[^>]*>([^<]+)<\/th>/g)].map((m) => m[1].trim());
    // T371: one role column, the role shown with its source (utils/geneColour `geneRole`), and BGC Annotate's level
    if (JSON.stringify(headers) !== JSON.stringify(['Locus Tag / Name', 'Role (Source)', 'Level', 'Coordinates (Strand)', 'Product'])) {
      found.push(`the gene table has the identity columns, the role shown with its source and BGC Annotate's level only, got ${JSON.stringify(headers)}`);
    }
    // one cell per column: the identity cells, the role with its source, and the level or why there is none
    if (!/<td /.test(code) || (code.match(/<td /g) ?? []).length !== 5) found.push('one cell per column: five <td>');
    if (!/\{role\.level \? \(\s*<EvidenceLevelBadge level=\{role\.level\} \/>\s*\) : \(\s*<span className="[^"]*">\s*\{role\.noAnnotation === 'not_in_summary' \? 'Not in the summary' : 'Not computed'\}\s*<\/span>\s*\)\}/.test(code)) {
      found.push('a gene with no BGC Annotate summary says so in its level cell, never a placeholder level');
    }
    if (ANNOTATION_LINKS.test(code) || ANNOTATION_LINKS.test(stripComments(track))) found.push('no link of a gene to an annotation database');
    if (/<a\s/.test(code)) found.push('the gene table and its panel hold no link');
    // T353: the note also says what the BGC Mining role is built from, and that the identity is never read for a role
    if (!/export const GENE_IDENTITY_NOTE =\s*'Locus tag, name, product, coordinates and strand as the input file gives them, never read for a role\. The role combines the pipeline\\'s evidence: (?:[^'\\]|\\.)*\. Each role names its source\. No functional annotation is read from the input file\.';/.test(code)) {
      found.push('GENE_IDENTITY_NOTE says what the table holds and that no functional annotation is read from the input file');
    }
    if (!/<p data-testid="gene-identity-note" className="text-xs text-slate-600 dark:text-slate-400">\s*\{GENE_IDENTITY_NOTE\}\s*<\/p>/.test(code)) {
      found.push('the note is shown under the heading, 13.33 px, slate-600 / slate-400');
    }
    if (!/Consolidated Gene Catalog\s*<\/h4>/.test(code) || /Biological Annotations/.test(code)) found.push('the heading names a gene catalog, not annotations');
    if (!/placeholder="Search locus tag, gene name, product\.\.\."\s*aria-label="Search locus tag, gene name, product"/.test(code)) {
      found.push('the table search says what it searches: the identity');
    }
    if (!/g\.locus_tag\.toLowerCase\(\)\.includes\(term\) \|\|\s*\(g\.gene_name && g\.gene_name\.toLowerCase\(\)\.includes\(term\)\) \|\|\s*\(g\.product && g\.product\.toLowerCase\(\)\.includes\(term\)\)\s*\);/.test(code)) {
      found.push('the table search reads the locus tag, the gene name and the product, and nothing else');
    }
    if (/Pathway & Orthology|Structural & Transport|Gene Ontology|No KEGG|No EggNOG|No BUSCO|No GO terms|No secretory|No transmembrane/.test(code)) {
      found.push('the gene panel holds no annotation card and no empty-state sentence about an annotation of the input file');
    }
    // the gene panel's heading wraps at 320 px (one nowrap row was 331 px wide there, on the base too) and its recorded names break
    if (!/<div className="flex min-w-0 items-center gap-2">\s*<Dna className="w-5 h-5 shrink-0 text-cyan-600 dark:text-cyan-400" \/>\s*<div className="min-w-0">\s*<h4 className="text-sm font-bold text-slate-900 dark:text-slate-100 flex flex-wrap items-center gap-x-2 gap-y-1">\s*<span className="\[overflow-wrap:anywhere\]">\{selectedGene\.locus_tag\}<\/span>/.test(code)) {
      found.push('the gene panel heading is a flex-wrap row in a min-w-0 block, its locus tag breaking anywhere');
    }
    if (!/font-normal \[overflow-wrap:anywhere\]">\(\{selectedGene\.gene_name\}\)/.test(code) || !/mt-0\.5 \[overflow-wrap:anywhere\]">\s*\{selectedGene\.product/.test(code)) {
      found.push('the gene name and the product line of the panel break anywhere');
    }
    const popover = stripComments(track).slice(stripComments(track).indexOf('{hoveredGene.gene_name || hoveredGene.locus_tag}'));
    const rows = [...popover.slice(0, popover.indexOf('</div>\n          </div>\n        )}')).matchAll(/font-medium">([A-Za-z ]+): <\/span>/g)].map((m) => m[1]);
    if (JSON.stringify(rows) !== JSON.stringify(['Role from', 'Product'])) found.push(`the track popover says the role's source (T371), the product (and the coordinates) only, got ${JSON.stringify(rows)}`);
    if (!/\(g\.product && g\.product\.toLowerCase\(\)\.includes\(q\)\)\s*\);/.test(stripComments(context))) found.push('the global search reads a gene\'s identity only');
    if (!/placeholder="Search BGC, gene, product, GCF\.\.\."\s*aria-label="Search BGC, gene, product, GCF"/.test(filters) || /Pfam|CAZyme/.test(filters)) {
      found.push('the explorer search names what it searches, no Pfam or CAZyme');
    }
    if (!/Search by BGC id, consensus class, scaffold, a gene&apos;s locus tag, name or product, or GCF family ID\. A gene is found by what the input file names it: FunSuite reads no functional annotation \(Pfam, CAZyme, GO \.\.\.\) from the input file\./.test(help)) {
      found.push('the Help page says what the global search reads');
    }
    return found;
  }

  const views = () => ({
    table: read('components/inspector/GeneFeatureTable.tsx'),
    track: read('components/visualizer/GenomicTrackCanvas.tsx'),
    context: read('context/BgcDataContext.tsx'),
    filters: read('components/explorer/FacetedFilters.tsx'),
    help: read('pages/HelpPage.tsx'),
  });

  it('reads none of the thirteen fields anywhere in the running app, types included', () => {
    assert.deepStrictEqual(fieldFindings(sources()), []);
    const types = read('types/bgc.ts');
    const gene = types.slice(types.indexOf('export interface GeneFeature {'), types.indexOf('\n}', types.indexOf('export interface GeneFeature {')));
    assert.ok(gene.length > 100, 'bgc.ts declares GeneFeature');
    for (const field of REMOVED) assert.doesNotMatch(gene, new RegExp(`\\n  ${field}\\??:`), `GeneFeature.${field} is gone from bgc.ts`);
  });

  it('shows a gene by its identity in the table, the panel, the popover and the searches, and says so once', () => {
    assert.deepStrictEqual(viewFindings(views()), []);
  });

  it('catches a field read back, a column or a chip put back, and the searches or wording undone (mutants)', () => {
    const v = views();
    const mutants = [
      ['a field read in a component', () => fieldFindings(new Map([['x.tsx', 'const k = gene.kegg ?? [];']]))],
      ['an optional read', () => fieldFindings(new Map([['x.tsx', 'return g?.pfam;']]))],
      ['an indexed read', () => fieldFindings(new Map([['x.ts', "const v = gene['go_terms'];"]]))],
      ['a type field', () => fieldFindings(new Map([['x.ts', '  cazyme?: string[];']]))],
      ['a column back', () => viewFindings({ ...v, table: v.table.replace('<th scope="col" className="py-3">Product</th>', '<th scope="col" className="py-3">Product</th>\n<th scope="col" className="py-3">KEGG</th>') })],
      ['a cell back', () => viewFindings({ ...v, table: v.table.replace('                  </tr>', '<td className="py-3">-</td>\n                  </tr>') })],
      ['a chip link back', () => viewFindings({ ...v, table: v.table.replace('{gene.product || ', '<a href="https://enzyme.expasy.org/EC/1">EC</a>{gene.product || ') })],
      ['the note gone', () => viewFindings({ ...v, table: v.table.replace('{GENE_IDENTITY_NOTE}', '') })],
      ['the heading back', () => viewFindings({ ...v, table: v.table.replace('Consolidated Gene Catalog\n', 'Consolidated Gene Catalog & Biological Annotations\n') })],
      ['a panel card back', () => viewFindings({ ...v, table: v.table.replace('Selected Gene Feature', 'Selected Gene Feature</span><span>Pathway & Orthology Databases') })],
      ['the table search wider', () => viewFindings({ ...v, table: v.table.replace('(g.product && g.product.toLowerCase().includes(term))\n', '(g.product && g.product.toLowerCase().includes(term)) || (g.annotations !== undefined)\n') })],
      ['a popover row back', () => viewFindings({ ...v, track: v.track.replace('<div className="font-mono text-slate-700 dark:text-slate-300">', '<div><span className="text-slate-500 dark:text-slate-400 font-medium">Pfam: </span></div>\n              <div className="font-mono text-slate-700 dark:text-slate-300">') })],
      ['the panel heading on one line again', () => viewFindings({ ...v, table: v.table.replace('flex flex-wrap items-center gap-x-2 gap-y-1', 'flex items-center gap-2') })],
      ['the product line unbreakable', () => viewFindings({ ...v, table: v.table.replace('mt-0.5 [overflow-wrap:anywhere]', 'mt-0.5') })],
      ['the global search wider', () => viewFindings({ ...v, context: v.context.replace('(g.product && g.product.toLowerCase().includes(q))\n', '(g.product && g.product.toLowerCase().includes(q)) || (g.annotations !== undefined)\n') })],
      ['the explorer placeholder back', () => viewFindings({ ...v, filters: v.filters.replace('Search BGC, gene, product, GCF...', 'Search BGC, gene, Pfam, CAZyme...') })],
      ['the Help sentence back', () => viewFindings({ ...v, help: v.help.replace('a gene&apos;s locus tag, name or product', 'a gene&apos;s locus tag, name, product, Pfam accession') })],
    ];
    for (const [name, run] of mutants) assert.ok(run().length > 0, `the scan must catch: ${name}`);
  });
});


describe('No view reads a gene\'s identity labels for a decision or shows a product nobody recorded; the BGC Mining role is the BGC Mining tools\' own (T353, T310, decisions 34 and 38)', () => {
  // Spec §1.4 of docs/bgc_annotate.md (decision 38): `gene` and `product` are identity labels, "shown as the names the submitter
  // gave, are never evidence, never set a role, a class or a level, and are not parsed for keywords". Until T353 `getGeneRoleColor`
  // (the BGC Mining role of the gene table, the gene panel, the MIBiG Synteny tab and the track's BGC Mining colouring) read the
  // product for "p450", "methyl", "oxygenase", "mfs", "abc", "transcription", "zinc" and "tf": a zinc metallopeptidase that antiSMASH
  // calls tailoring was a Regulator, and a C6 transcription factor was a Regulator only because its submitter said so. The role is now
  // `is_core`, then the gene kind the consolidation records in `function` (antiSMASH's vocabulary, which CoreFinder's labels share).
  //
  // The scan parses every source file of the running app with the TypeScript compiler and classifies every read of `product` or
  // `gene_name`. A read may be shown (a JSX child, the value of a text attribute, a template that is shown, a local whose every use is
  // shown, through a `||` / `??` fallback or a conditional's branch), searched with the person's own words
  // (`<label>.toLowerCase().includes(<identifier>)`, guarded by `<label> &&`), or be the presence guard of what a JSX child shows
  // (`{gene.gene_name && (...)}`). Anything else (a keyword test, a comparison, a key into a table, a switch, a class, a colour, a
  // destructured label) is a decision and fails with file:line.
  //
  // T310: a gene the input file gives no product has `product: null`, and the views printed "Uncharacterized protein" there (the
  // gene table's cell and row name, the gene panel, the track's popover and arrow name), a UniProt naming convention no input said.
  // The same scan follows every shown `product` read to the page: each way it reaches the page ends in a fallback, and every fallback
  // is `NO_PRODUCT_RECORDED`, imported by that name from `utils/geneProduct` (or another product read, whose own fallback is checked);
  // a product shown only when given (`{gene.product && ...}`), shown with no fallback, or with any other one (a literal, `''`, an
  // alias, a local constant) fails, and so does a placeholder product spelled anywhere in the running app ("uncharacterized",
  // "hypothetical", "unknown / unnamed / predicted / putative protein").
  const ts = createRequire(import.meta.url)('typescript');
  const os = createRequire(import.meta.url)('node:os');
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
  const LABELS = new Set(['product', 'gene_name']);
  // the attributes whose value is text for a person or a component's name of the gene, never a class, a style or a key
  const TEXT_ATTRIBUTES = new Set(['title', 'aria-label', 'alt', 'name']);
  const sources = () => {
    const out = new Map();
    for (const file of getAllFiles(webSrcDir, ['.ts', '.tsx'])) {
      const rel = path.relative(webSrcDir, file);
      if (!rel.startsWith(`tests${path.sep}`)) out.set(rel, fs.readFileSync(file, 'utf-8'));
    }
    return out;
  };

  // T310: a placeholder product spelled in the running app, in a string, a template or JSX text
  const PLACEHOLDER_PRODUCT = /\b(?:un|non-?)characteri[sz]ed\b|\bhypothetical\b|\b(?:unknown|unnamed|predicted|putative) protein\b/i;

  function labelReads(files) {
    const found = [];
    const reads = [];
    const missing = [];
    for (const [rel, code] of files) {
      const sf = ts.createSourceFile(rel, code, ts.ScriptTarget.Latest, true, rel.endsWith('.tsx') ? ts.ScriptKind.TSX : ts.ScriptKind.TS);
      const at = (node) => `${rel}:${sf.getLineAndCharacterOfPosition(node.getStart(sf)).line + 1}: ${node.getText(sf).replace(/\s+/g, ' ')}`;
      const isFallback = (p) => ts.isBinaryExpression(p) && [ts.SyntaxKind.BarBarToken, ts.SyntaxKind.QuestionQuestionToken].includes(p.operatorToken.kind);
      // climb through what keeps the value the label's text; `alts` collects what stands in for it when it is missing (T310)
      const up = (node, alts = null) => {
        let n = node;
        for (;;) {
          const p = n.parent;
          if (ts.isParenthesizedExpression(p) || ts.isNonNullExpression(p)) n = p;
          else if (isFallback(p)) {
            if (alts && p.left === n) alts.push(p.right);
            n = p;
          } else if (ts.isConditionalExpression(p) && p.condition !== n) {
            if (alts) alts.push(p.whenTrue === n ? p.whenFalse : p.whenTrue);
            n = p;
          } else if (ts.isTemplateSpan(p)) n = p.parent;
          else return n;
        }
      };
      const isUse = (id) => {
        const p = id.parent;
        if (ts.isPropertyAccessExpression(p) && p.name === id) return false;
        if ((ts.isPropertyAssignment(p) || ts.isPropertySignature(p) || ts.isPropertyDeclaration(p) || ts.isMethodDeclaration(p)) && p.name === id) return false;
        if (ts.isJsxAttribute(p) || ts.isBindingElement(p) || (ts.isVariableDeclaration(p) && p.name === id) || ts.isParameter(p)) return false;
        return true;
      };
      // the uses of a local in its block
      const usesOf = (decl) => {
        const name = decl.name.text;
        let scope = decl;
        while (!ts.isBlock(scope) && !ts.isSourceFile(scope)) scope = scope.parent;
        const uses = [];
        const collect = (node) => {
          if (ts.isIdentifier(node) && node.text === name && isUse(node)) uses.push(node);
          ts.forEachChild(node, collect);
        };
        collect(scope);
        return uses;
      };
      const shown = (n, depth) => {
        const p = n.parent;
        if (ts.isJsxExpression(p)) {
          const holder = p.parent;
          if (ts.isJsxAttribute(holder)) return TEXT_ATTRIBUTES.has(holder.name.getText(sf));
          return ts.isJsxElement(holder) || ts.isJsxFragment(holder);
        }
        if (ts.isVariableDeclaration(p) && p.initializer === n && ts.isIdentifier(p.name) && depth < 3) {
          // a local that holds the text: every use of it in its block is shown
          const uses = usesOf(p);
          return uses.length > 0 && uses.every((use) => shown(up(use), depth + 1));
        }
        return false;
      };
      // T310: the fallbacks of each way a shown read reaches the page (one list per way: a local's every use is a way)
      const ways = (node, depth = 0, before = []) => {
        const alts = [...before];
        const top = up(node, alts);
        const p = top.parent;
        if (ts.isVariableDeclaration(p) && p.initializer === top && ts.isIdentifier(p.name) && depth < 3) {
          return usesOf(p).flatMap((use) => ways(use, depth + 1, alts));
        }
        return [alts];
      };
      // the helper's words: `NO_PRODUCT_RECORDED` imported by that name from utils/geneProduct and declared nowhere in the file
      const importsWords = sf.statements.some((s) => ts.isImportDeclaration(s) && /(^|\/)utils\/geneProduct(\.ts)?$/.test(s.moduleSpecifier.text) &&
        s.importClause?.namedBindings && ts.isNamedImports(s.importClause.namedBindings) &&
        s.importClause.namedBindings.elements.some((e) => e.name.text === 'NO_PRODUCT_RECORDED' && !e.propertyName));
      let declaresWords = false;
      const findDeclarations = (node) => {
        if ((ts.isVariableDeclaration(node) || ts.isParameter(node) || ts.isBindingElement(node) || ts.isFunctionDeclaration(node)) &&
          node.name && ts.isIdentifier(node.name) && node.name.text === 'NO_PRODUCT_RECORDED') declaresWords = true;
        ts.forEachChild(node, findDeclarations);
      };
      findDeclarations(sf);
      const isProductRead = (e) => (ts.isPropertyAccessExpression(e) && e.name.text === 'product') ||
        (ts.isElementAccessExpression(e) && ts.isStringLiteralLike(e.argumentExpression) && e.argumentExpression.text === 'product');
      const isNoProductWords = (alt) => {
        let e = alt;
        while (ts.isParenthesizedExpression(e)) e = e.expression;
        return (ts.isIdentifier(e) && e.text === 'NO_PRODUCT_RECORDED' && importsWords && !declaresWords) || isProductRead(e);
      };
      const literalNames = new Set();
      const collectLiterals = (node) => {
        if (ts.isVariableDeclaration(node) && ts.isIdentifier(node.name) && node.initializer && (ts.isStringLiteralLike(node.initializer) || ts.isRegularExpressionLiteral(node.initializer))) {
          literalNames.add(node.name.text);
        }
        ts.forEachChild(node, collectLiterals);
      };
      collectLiterals(sf);
      // `<label>.toLowerCase().includes(<the person's words>)`: an identifier that is not a constant keyword of the file
      const isSearch = (node) => {
        const lower = node.parent;
        if (!ts.isPropertyAccessExpression(lower) || lower.expression !== node || lower.name.text !== 'toLowerCase') return false;
        const lowered = lower.parent;
        if (!ts.isCallExpression(lowered) || lowered.expression !== lower || lowered.arguments.length !== 0) return false;
        const includes = lowered.parent;
        if (!ts.isPropertyAccessExpression(includes) || includes.name.text !== 'includes') return false;
        const call = includes.parent;
        return ts.isCallExpression(call) && call.expression === includes && call.arguments.length === 1 &&
          ts.isIdentifier(call.arguments[0]) && !literalNames.has(call.arguments[0].text);
      };
      const classify = (node) => {
        if (isSearch(node)) return 'search';
        const p = node.parent;
        if (ts.isBinaryExpression(p) && p.operatorToken.kind === ts.SyntaxKind.AmpersandAmpersandToken && p.left === node) {
          const right = ts.isParenthesizedExpression(p.right) ? p.right.expression : p.right;
          if (right.getText(sf).startsWith(`${node.getText(sf)}.toLowerCase().includes(`)) return 'search guard';
          const outer = up(p);
          if (ts.isJsxExpression(outer.parent) && !ts.isJsxAttribute(outer.parent.parent)) return 'shown if given';
          return null;
        }
        return shown(up(node), 0) ? 'shown' : null;
      };
      const visit = (node) => {
        let label = null;
        if (ts.isPropertyAccessExpression(node) && LABELS.has(node.name.text)) label = node.name.text;
        else if (ts.isElementAccessExpression(node) && ts.isStringLiteralLike(node.argumentExpression) && LABELS.has(node.argumentExpression.text)) label = node.argumentExpression.text;
        if (label) {
          const kind = classify(node);
          reads.push({ rel, label, kind });
          if (kind === null) found.push(`a ${label} read for a decision: ${at(node)}`);
          // T310: a shown product says a missing one in the helper's words, on every way it reaches the page
          if (label === 'product' && kind === 'shown if given') missing.push(`a product shown only when the input gives one: show it with \`|| NO_PRODUCT_RECORDED\`, ${at(node)}`);
          if (label === 'product' && kind === 'shown') {
            for (const alts of ways(node)) {
              if (alts.length === 0) missing.push(`a product shown as nothing when the input gives none: add \`|| NO_PRODUCT_RECORDED\`, ${at(node)}`);
              for (const alt of alts) {
                if (!isNoProductWords(alt)) missing.push(`a product nobody recorded in place of a missing one (${alt.getText(sf)}): use NO_PRODUCT_RECORDED from utils/geneProduct, ${at(node)}`);
              }
            }
          }
        } else if ((ts.isStringLiteralLike(node) || ts.isTemplateHead(node) || ts.isTemplateMiddle(node) || ts.isTemplateTail(node) || ts.isJsxText(node)) &&
          PLACEHOLDER_PRODUCT.test(node.text)) {
          missing.push(`a placeholder product spelled in the running app: ${at(node)}`);
        } else if (ts.isBindingElement(node) && LABELS.has((node.propertyName ?? node.name).getText(sf))) {
          found.push(`a destructured ${(node.propertyName ?? node.name).getText(sf)}: read it where it is shown, ${at(node)}`);
        }
        ts.forEachChild(node, visit);
      };
      visit(sf);
    }
    return { found, reads, missing };
  }

  // Real genes of the host's reports (consolidated by the BGC Mining tools; NC_007199.1 and NC_007198.1 of Af293, Rickiella edulis),
  // with the role the base drew from their product and the role their tools record.
  const REAL_GENES = [
    // locus tag, function, is_core, product, BGC Mining role before T353, after
    ['AFUA_6G09630', 'other', false, 'Zn(II)2Cys6 domain-containing transcription factor gliZ', 'Regulator / TF', 'Unknown'],
    ['AFUA_6G07230', 'other', false, 'putative C6 transcription factor', 'Regulator / TF', 'Unknown'],
    ['AFUA_6G00470', 'other', false, 'putative plasma membrane zinc ion transporter', 'Regulator / TF', 'Unknown'],
    ['AFUA_5G00160', 'other', false, 'putative MFS polyamine transporter', 'Transport / Efflux', 'Unknown'],
    ['RICKED_003739', 'other', false, 'Zinc resistance conferring protein', 'Regulator / TF', 'Unknown'],
    ['AFUA_6G09600', 'biosynthetic-additional', false, 'putative zinc metallopeptidase', 'Regulator / TF', 'Additional / Tailoring'],
    ['AFUA_5G02490', 'biosynthetic-additional', false, 'zinc-binding alcohol dehydrogenase family protein', 'Regulator / TF', 'Additional / Tailoring'],
    ['RICKED_000729', 'biosynthetic-additional', false, 'Putative suppressor of disruption of TFIIS', 'Regulator / TF', 'Additional / Tailoring'],
    ['AFUA_6G08460', 'biosynthetic-additional', false, 'cytochrome P450', 'Additional / Tailoring', 'Additional / Tailoring'],
    ['AFUA_6G09660', 'biosynthetic', true, 'nonribosomal peptide synthetase gliP', 'Core Biosynthetic', 'Core Biosynthetic'],
    ['AFUA_6G03470', 'transport', false, 'ABC-type transporter fsqE', 'Transport / Efflux', 'Transport / Efflux'],
    ['AFUA_6G08590', 'regulatory', false, 'serine/threonine-protein kinase', 'Regulator / TF', 'Regulator / TF'],
  ];
  // Every gene kind of antiSMASH's vocabulary and what is not one: the role each must give (a value outside it is no role).
  const KINDS = [
    ['biosynthetic', 'Core Biosynthetic'],
    ['biosynthetic-additional', 'Additional / Tailoring'],
    ['transport', 'Transport / Efflux'],
    ['regulatory', 'Regulator / TF'],
    ['resistance', 'Resistance'],
    ['other', 'Unknown'],
    ['', 'Unknown'],
    [null, 'Unknown'],
    [undefined, 'Unknown'],
    ['tailoring', 'Unknown'],
    ['regulator', 'Unknown'],
    ['core', 'Unknown'],
    ['Transport', 'Unknown'],
    ['biosynthetic ', 'Unknown'],
    ['nonribosomal peptide synthetase', 'Unknown'],
    ['constructor', 'Unknown'],
    ['__proto__', 'Unknown'],
    ['toString', 'Unknown'],
  ];
  const KEYWORDS = ['p450', 'methyl', 'oxygenase', 'mfs', 'abc', 'transcription', 'zinc', 'tf', 'synthase', 'synthetase', 'transporter', 'regulator'];

  function roleFindings(scales) {
    const found = [];
    const role = (gene) => {
      try {
        return scales.getGeneRoleColor(gene);
      } catch (error) {
        return { label: `throws ${error.message}` };
      }
    };
    const label = (gene) => role(gene)?.label ?? 'no role';
    const own = new Map(scales.BGC_MINING_ROLE_BY_GENE_KIND);
    for (const [kind, want] of KINDS) {
      const got = label({ function: kind, is_core: false });
      if (got !== want) found.push(`function ${JSON.stringify(kind)}: ${got}, not ${want}`);
      if (label({ function: kind, is_core: true }) !== 'Core Biosynthetic') found.push(`a core gene with function ${JSON.stringify(kind)} is Core Biosynthetic`);
      if (role({ function: kind, is_core: false }) !== scales.ROLE_COLORS[(own.has(kind) && own.get(kind)) || 'other']) {
        found.push(`function ${JSON.stringify(kind)}: the colour is ROLE_COLORS' own entry`);
      }
      for (const keyword of KEYWORDS) {
        for (const product of [keyword, keyword.toUpperCase(), `putative ${keyword} protein`]) {
          const withLabels = label({ function: kind, is_core: false, product, gene_name: product });
          if (withLabels !== got) found.push(`function ${JSON.stringify(kind)} with product ${JSON.stringify(product)}: ${withLabels}, not ${got}`);
        }
      }
    }
    for (const [tag, fn, isCore, product, , after] of REAL_GENES) {
      const got = label({ locus_tag: tag, function: fn, is_core: isCore, product });
      if (got !== after) found.push(`${tag} (${product}): ${got}, not ${after}`);
    }
    return found;
  }

  it('reads no product or gene name for a decision anywhere in the running app, and sees every read', () => {
    const { found, reads } = labelReads(sources());
    assert.deepStrictEqual(found, []);
    const kinds = new Set(reads.map((r) => r.kind));
    for (const kind of ['shown', 'search', 'search guard', 'shown if given']) assert.ok(kinds.has(kind), `the scan sees a read that is ${kind}`);
    const table = reads.filter((r) => r.rel === path.join('components', 'inspector', 'GeneFeatureTable.tsx'));
    assert.ok(table.filter((r) => r.label === 'product').length >= 6, 'the scan sees the gene table\'s product reads');
    assert.ok(reads.filter((r) => r.rel === path.join('components', 'visualizer', 'GenomicTrackCanvas.tsx')).length >= 4, 'and the track\'s');
    assert.ok(reads.some((r) => r.rel === path.join('context', 'BgcDataContext.tsx') && r.kind === 'search'), 'and the global search');
    assert.deepStrictEqual(reads.filter((r) => r.rel === path.join('utils', 'colorScales.ts')), [], 'colorScales.ts reads no label');
  });

  it('gives the role from is_core and the gene kind only: every kind of the vocabulary, nothing else, and no product or gene name', async () => {
    const scales = await import('../utils/colorScales.ts');
    assert.deepStrictEqual([...scales.BGC_MINING_ROLE_BY_GENE_KIND.entries()], [
      ['biosynthetic', 'core'],
      ['biosynthetic-additional', 'tailoring'],
      ['transport', 'transport'],
      ['regulatory', 'regulator'],
      ['resistance', 'resistance'],
      ['other', 'other'],
    ]);
    for (const role of scales.BGC_MINING_ROLE_BY_GENE_KIND.values()) assert.ok(scales.ROLE_COLORS[role], `${role} has a colour`);
    assert.deepStrictEqual(roleFindings(scales), []);
    // the signature takes no label, so a caller cannot hand one in for the role
    assert.match(read('utils/colorScales.ts'), /export function getGeneRoleColor\(gene: \{ function\?: string \| null; is_core\?: boolean \}\)/);
  });

  it('is the vocabulary the consolidation writes: one rule writes the gene kind on both CoreFinder routes (T358)', () => {
    // T358 (decision 42, option A): the merger (antiSMASH's gene_kind and the corefinder_annotation rule's summary) and the
    // CoreFinder run of `funsuite consolidate --run-corefinder` (integrate_corefinder_results) write `function` through ONE
    // rule, gene_kind_after_label of merger.py; before it the second route wrote `biosynthetic` for a core gene only, so a
    // gene it called tailoring, transport or regulatory stayed `other` (Unknown here).
    const repo = path.resolve(webDir, '..');
    const merger = fs.readFileSync(path.join(repo, 'src', 'funsuite_bgc_np', 'consolidation', 'merger.py'), 'utf-8');
    const etl = fs.readFileSync(path.join(repo, 'src', 'funsuite_bgc_np', 'consolidation', 'etl.py'), 'utf-8');
    const antismash = fs.readFileSync(path.join(repo, 'src', 'funsuite_bgc_np', 'consolidation', 'parsers', 'antismash.py'), 'utf-8');
    const kindFindings = (mergerSource, etlSource) => {
      const findings = [];
      // the rule's words are the vocabulary's kinds, and it returns one of them, the label's carried kind or what the gene had
      const constants = Object.fromEntries([...mergerSource.matchAll(/^([A-Z_]+_GENE_KINDS?) = (.+)$/gm)].map((m) => [m[1], m[2]]));
      const expected = {
        CORE_GENE_KIND: '"biosynthetic"',
        TAILORING_GENE_KIND: '"biosynthetic-additional"',
        NO_GENE_KIND: '"other"',
        CARRIED_GENE_KINDS: '("transport", "regulatory")',
      };
      if (JSON.stringify(constants) !== JSON.stringify(expected)) findings.push(`merger.py's kinds are ${JSON.stringify(constants)}`);
      const rule = mergerSource.match(/\ndef gene_kind_after_label\([\s\S]*?\n(?=\n\n\S)/)?.[0] ?? '';
      if (!rule) findings.push('merger.py has no gene_kind_after_label');
      const returns = [...rule.matchAll(/^ {4}(?:if (.+):\n {8})?return (.+)$/gm)].map((m) => `${m[1] ?? 'else'} -> ${m[2]}`);
      const expectedReturns = [
        'label_is_core -> True, CORE_GENE_KIND',
        'is_core -> True, function',
        'label_is_tailoring -> False, TAILORING_GENE_KIND',
        'label_kind in CARRIED_GENE_KINDS -> False, label_kind',
        'else -> False, function',
      ];
      if (JSON.stringify(returns) !== JSON.stringify(expectedReturns)) findings.push(`the rule reads ${JSON.stringify(returns)}`);
      // nothing else writes a gene kind: every assignment to `function` in the two files is the rule's result, and the
      // merger's default is NO_GENE_KIND
      for (const [name, source] of [['merger.py', mergerSource], ['etl.py', etlSource]]) {
        for (const m of source.matchAll(/^.*(?:\["function"\]|\.function)\s*=(?!=).*$/gm)) {
          if (!/(?:\["function"\]|\.function) = gene_kind_after_label\($/.test(m[0])) findings.push(`${name}: ${m[0].trim()}`);
        }
        for (const m of source.matchAll(/"function": (?!NO_GENE_KIND,)[^\n]*/g)) findings.push(`${name}: ${m[0]}`);
      }
      if (!/"function": NO_GENE_KIND,/.test(mergerSource)) findings.push('the merger\'s default kind is not NO_GENE_KIND');
      const calls = (source) => (source.match(/= gene_kind_after_label\(/g) ?? []).length;
      if (calls(mergerSource) !== 2) findings.push(`the merger calls the rule ${calls(mergerSource)} times, not 2 (core genes, labels)`);
      if (!/gene\.is_core, gene\.function = gene_kind_after_label\(/.test(etlSource)) findings.push('integrate_corefinder_results does not call the rule');
      return findings;
    };
    assert.deepStrictEqual(kindFindings(merger, etl), []);
    const call = 'gene.is_core, gene.function = gene_kind_after_label(';
    const mutants = [
      ['the second route back to core genes only', merger, etl.replace(call, 'gene.is_core, _kind = gene_kind_after_label(').replace('                    elif lt in cf_tailoring:\n', '                        gene.function = "biosynthetic"\n                    elif lt in cf_tailoring:\n')],
      ['a literal kind in the second route', merger, etl.replace(call, 'gene.function = "transport"\n                    gene.is_core, _kind = gene_kind_after_label(')],
      ['the merger writing transport itself', merger.replace('gene_map[locus]["is_core"], gene_map[locus]["function"] = gene_kind_after_label(', 'gene_map[locus]["function"] = ann.get("function")\n                        gene_map[locus]["is_core"], _kind = gene_kind_after_label('), etl],
      ['the rule letting a tailoring call replace a core gene\'s kind', merger.replace('    if is_core:\n        return True, function\n    if label_is_tailoring:\n        return False, TAILORING_GENE_KIND\n', '    if label_is_tailoring:\n        return is_core, TAILORING_GENE_KIND\n    if is_core:\n        return True, function\n'), etl],
      ['the rule carrying any kind', merger.replace('CARRIED_GENE_KINDS = ("transport", "regulatory")', 'CARRIED_GENE_KINDS = ("transport", "regulatory", "resistance")'), etl],
      ['a default other than other', merger.replace('"function": NO_GENE_KIND,', '"function": "biosynthetic",'), etl],
    ];
    for (const [name, mergerSource, etlSource] of mutants) {
      assert.ok(mergerSource !== merger || etlSource !== etl, `the mutant applies: ${name}`);
      assert.ok(kindFindings(mergerSource, etlSource).length > 0, `the scan must catch: ${name}`);
    }
    assert.match(antismash, /_CORE_GENE_KIND = "biosynthetic"\n_TAILORING_GENE_KIND = "biosynthetic-additional"/);
  });

  it('says in the gene table\'s note what the role is built from (T353, T371)', () => {
    const table = read('components/inspector/GeneFeatureTable.tsx');
    const note = table.match(/export const GENE_IDENTITY_NOTE =\s*'((?:[^'\\]|\\.)*)';/)?.[1];
    assert.ok(note, 'the gene table keeps its note');
    assert.match(note, /^Locus tag, name, product, coordinates and strand as the input file gives them, never read for a role\./);
    // T371 (decision 42, C353): BGC Annotate's role where it has a summary of the gene, which weighs every annotator and the BGC
    // Mining tools' calls; the BGC Mining tools' role otherwise, read as T353 made it; each role names its source
    assert.match(note, /where BGC Annotate has a summary of the gene it is BGC Annotate\\'s role and level, which its reconciliation decides from every annotator \(transcription factors and their known regulators, TCDB families with a membrane segment, characterized references, domains, orthology\) and the BGC Mining tools\\' calls\./);
    assert.match(note, /Otherwise it is the BGC Mining tools\\' role: Core Biosynthetic for a core gene of any of them, else the gene kind antiSMASH or CoreFinder gives it \(tailoring, transport, regulatory\), else Unknown\. Each role names its source\./);
    // beside this note the search field shrank to 77-166 px from 640 to 1280 px (107 px at 1280 px with the T353 note): the two
    // share a row from 1024 px only, the field at its 18 rem, and the field is under the note below it
    assert.match(table, /<div className="flex flex-col lg:flex-row items-start lg:items-center justify-between gap-3">\s*<div className="min-w-0 space-y-1">/);
    assert.match(table, /<div className="relative w-full lg:w-72 lg:shrink-0">\s*<Search /);
  });

  it('catches a label read for a decision, and a role that reads one again (mutants)', async () => {
    const files = sources();
    const colours = files.get(path.join('utils', 'colorScales.ts'));
    const tableRel = path.join('components', 'inspector', 'GeneFeatureTable.tsx');
    const scan = (rel, code) => labelReads(new Map([[rel, code]])).found;
    const mutants = [
      ['the base reading restored', () => scan('utils/colorScales.ts', colours.replace("  if (gene.is_core) return ROLE_COLORS.core;\n", "  if (gene.is_core) return ROLE_COLORS.core;\n  const prod = (gene.product || '').toLowerCase();\n  if (prod.includes('p450')) return ROLE_COLORS.tailoring;\n"))],
      ['an optional keyword test', () => scan('x.ts', "if (gene.product?.toLowerCase().includes('p450')) return ROLE_COLORS.tailoring;")],
      ['a regex test', () => scan('x.ts', "const t = /p450|oxygenase/i.test(gene.product ?? '');")],
      ['a comparison', () => scan('x.ts', "const r = gene.product === 'MFS transporter' ? ROLE_COLORS.transport : ROLE_COLORS.other;")],
      ['a key into a table', () => scan('x.ts', "const r = ROLE_BY_PRODUCT[gene.product ?? ''];")],
      ['a switch', () => scan('x.ts', 'switch (gene.product) { default: break; }')],
      ['an indexed read', () => scan('x.ts', "const z = gene['product'].includes('zinc');")],
      ['a destructured label', () => scan('x.ts', "const { product } = gene; const t = product.includes('tf');")],
      ['a search for a keyword', () => scan('x.ts', "const t = g.product && g.product.toLowerCase().includes('abc');")],
      ['a search for a constant keyword', () => scan('x.ts', "const KEY = 'zinc';\nconst t = g.product && g.product.toLowerCase().includes(KEY);")],
      ['a class from the label', () => scan('x.tsx', 'const c = <span className={gene.product}>x</span>;')],
      ['a colour from the label', () => scan('x.tsx', 'const c = <span style={{ backgroundColor: CLASS_COLORS[gene.product] }}>x</span>;')],
      ['a key from the label', () => scan('x.tsx', 'const c = <Chip key={gene.gene_name} />;')],
      ['a gene name prefix', () => scan('x.ts', "if (gene.gene_name?.startsWith('gli')) role = 'core';")],
      ['a local that is also tested', () => scan('x.tsx', "const f = () => { const name = gene.gene_name || gene.locus_tag; const isGli = name.startsWith('gli'); return <b>{name}</b>; };")],
      ['a presence that picks a role', () => scan('x.ts', 'const r = gene.product ? ROLE_COLORS.tailoring : ROLE_COLORS.other;')],
      ['a guard that decides', () => scan('x.ts', 'const r = gene.product && ROLE_COLORS.tailoring;')],
      ['a decision in the gene table', () => scan(tableRel, files.get(tableRel).replace('const role = geneRole(gene, bgc);', "const role = gene.product?.includes('P450') ? ROLE_COLORS.tailoring : geneRole(gene, bgc);"))],
    ];
    for (const [name, run] of mutants) assert.ok(run().length > 0, `the scan must catch: ${name}`);
    // the shown reads stay shown: a mutant the scan must let pass, so it does not catch everything
    assert.deepStrictEqual(scan('x.tsx', "import { NO_PRODUCT_RECORDED } from '../../utils/geneProduct';\nconst c = <td title={gene.product || NO_PRODUCT_RECORDED}>{gene.product || NO_PRODUCT_RECORDED}{gene.gene_name && <i>{gene.gene_name}</i>}</td>;"), []);

    // and the oracle notices a getGeneRoleColor that reads a label, matches the kind loosely or forgets is_core
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-t353-'));
    try {
      const role = colours.slice(colours.indexOf('export function getGeneRoleColor'), colours.indexOf('export const CLASS_COLORS'));
      const moduleMutants = [
        ['the product read again', role.replace("  if (gene.is_core) return ROLE_COLORS.core;\n", "  if (gene.is_core) return ROLE_COLORS.core;\n  if (((gene as { product?: string }).product ?? '').toLowerCase().includes('p450')) return ROLE_COLORS.tailoring;\n")],
        ['a loose match on the kind', role.replace("BGC_MINING_ROLE_BY_GENE_KIND.get(gene.function ?? '')", "[...BGC_MINING_ROLE_BY_GENE_KIND.entries()].find(([k]) => (gene.function ?? '').toLowerCase().includes(k.slice(0, 4)))?.[1]")],
        ['is_core forgotten', role.replace('  if (gene.is_core) return ROLE_COLORS.core;\n', '')],
        ['a lookup through the prototype', role.replace("BGC_MINING_ROLE_BY_GENE_KIND.get(gene.function ?? '')", "(Object.fromEntries(BGC_MINING_ROLE_BY_GENE_KIND) as Record<string, string>)[gene.function ?? '']")],
      ];
      let n = 0;
      for (const [name, mutated] of moduleMutants) {
        assert.notStrictEqual(mutated, role, `the mutant applies: ${name}`);
        const file = path.join(dir, `colorScales.${n++}.ts`);
        fs.writeFileSync(file, colours.replace(role, mutated));
        const scales = await import(pathToFileURL(file).href);
        assert.ok(roleFindings(scales).length > 0, `the oracle must catch: ${name}`);
      }
    } finally {
      fs.rmSync(dir, { recursive: true, force: true });
    }
  });

  it('says a missing product in one set of words wherever a product is shown, and spells no placeholder product (T310)', async () => {
    const { missing, reads } = labelReads(sources());
    assert.deepStrictEqual(missing, []);
    const { NO_PRODUCT_RECORDED } = await import('../utils/geneProduct.ts');
    assert.strictEqual(NO_PRODUCT_RECORDED, 'No product recorded');
    // the places the card names: the table's cell (and its title) and row name, the gene panel, the track's popover and arrow name
    const tableRel = path.join('components', 'inspector', 'GeneFeatureTable.tsx');
    const trackRel = path.join('components', 'visualizer', 'GenomicTrackCanvas.tsx');
    const shownProducts = (rel) => reads.filter((r) => r.rel === rel && r.label === 'product' && r.kind === 'shown').length;
    assert.strictEqual(shownProducts(tableRel), 4, 'the gene table shows the product in its cell, the cell\'s title, the row name and the panel');
    assert.strictEqual(shownProducts(trackRel), 2, 'the track shows it in the arrow\'s name and the popover');
    const table = read('components/inspector/GeneFeatureTable.tsx');
    const track = read('components/visualizer/GenomicTrackCanvas.tsx');
    assert.match(table, /<td className="py-3 text-slate-800 dark:text-slate-200 max-w-xs truncate text-xs" title=\{gene\.product \|\| NO_PRODUCT_RECORDED\}>\s*\{gene\.product \|\| NO_PRODUCT_RECORDED\}\s*<\/td>/);
    // a gene with no name is still named by its locus tag (T207, T193), then by its product or these words
    assert.match(table, /aria-label=\{`Inspect gene \$\{gene\.gene_name \|\| gene\.locus_tag\}, \$\{gene\.product \|\| NO_PRODUCT_RECORDED\}`\}/);
    assert.match(table, /\{selectedGene\.product \|\| NO_PRODUCT_RECORDED\} • Coordinates:/);
    assert.match(track, /const label = `\$\{name\}, \$\{roleCol\.named\}, \$\{gene\.product \|\| NO_PRODUCT_RECORDED\}, /);
    assert.match(track, /font-medium">Product: <\/span>\s*<span className="text-slate-800 dark:text-slate-200 font-medium">\s*\{hoveredGene\.product \|\| NO_PRODUCT_RECORDED\}\s*<\/span>/);
    // the data dictionary says it in the same words, and the GenBank a CDS is rebuilt in carries no placeholder product either
    const repo = path.resolve(webDir, '..');
    assert.match(fs.readFileSync(path.join(repo, 'docs', 'data_dictionary.md'), 'utf-8'), /"No product recorded"/);
    const genomeIo = fs.readFileSync(path.join(repo, 'src', 'funsuite_bgc_np', 'consolidation', 'genome_io.py'), 'utf-8');
    const rebuilt = genomeIo.slice(genomeIo.indexOf('def _cds_features_from_genes'), genomeIo.indexOf('def _placeholder_cluster_record'));
    assert.ok(rebuilt.length > 200, 'genome_io.py rebuilds CDS in _cds_features_from_genes');
    assert.doesNotMatch(rebuilt.replace(/"""[\s\S]*?"""/g, ''), /hypothetical|uncharacteri/i);
    assert.match(rebuilt, /if g\.product:\s*qualifiers\["product"\] = \[g\.product\]/);
  });

  it('catches a placeholder product, a product shown as nothing, and words that are not the helper\'s (T310 mutants)', () => {
    const files = sources();
    const tableRel = path.join('components', 'inspector', 'GeneFeatureTable.tsx');
    const trackRel = path.join('components', 'visualizer', 'GenomicTrackCanvas.tsx');
    const IMPORT = "import { NO_PRODUCT_RECORDED } from '../../utils/geneProduct';\n";
    const missingIn = (rel, code) => labelReads(new Map([[rel, code]])).missing;
    const mutate = (rel, from, to) => {
      const code = files.get(rel);
      assert.strictEqual(code.split(from).length, 2, `the mutant applies once: ${from}`);
      return missingIn(rel, code.replace(from, to));
    };
    const mutants = [
      ['the cell back to its placeholder', () => mutate(tableRel, '{gene.product || NO_PRODUCT_RECORDED}\n', "{gene.product || 'Uncharacterized protein'}\n")],
      ['the cell\'s title as nothing', () => mutate(tableRel, 'title={gene.product || NO_PRODUCT_RECORDED}', "title={gene.product || ''}")],
      ['the row name back', () => mutate(tableRel, '${gene.product || NO_PRODUCT_RECORDED}`', "${gene.product || 'Uncharacterized'}`")],
      ['the panel back', () => mutate(tableRel, '{selectedGene.product || NO_PRODUCT_RECORDED}', "{selectedGene.product || 'Uncharacterized protein'}")],
      ['the helper not imported', () => mutate(tableRel, "import { NO_PRODUCT_RECORDED } from '../../utils/geneProduct';\n", '')],
      ['the arrow name back', () => mutate(trackRel, '${gene.product || NO_PRODUCT_RECORDED}', "${gene.product || 'uncharacterized protein'}")],
      ['the popover back', () => mutate(trackRel, '{hoveredGene.product || NO_PRODUCT_RECORDED}', "{hoveredGene.product || 'Uncharacterized protein'}")],
      ['the popover with no fallback', () => mutate(trackRel, '{hoveredGene.product || NO_PRODUCT_RECORDED}', '{hoveredGene.product}')],
      ['a constant of the same name in the file', () => missingIn('x.tsx', "const NO_PRODUCT_RECORDED = 'Hypothetical protein';\nconst c = <b>{gene.product || NO_PRODUCT_RECORDED}</b>;")],
      ['a local that shadows the helper\'s words', () => missingIn('x.tsx', `${IMPORT}const f = (NO_PRODUCT_RECORDED: string) => <b>{gene.product || NO_PRODUCT_RECORDED}</b>;`)],
      ['an aliased import', () => missingIn('x.tsx', "import { NO_PRODUCT_RECORDED as NONE } from '../../utils/geneProduct';\nconst c = <b>{gene.product || NONE}</b>;")],
      ['the words of another module', () => missingIn('x.tsx', "import { NO_PRODUCT_RECORDED } from '../../utils/other';\nconst c = <b>{gene.product || NO_PRODUCT_RECORDED}</b>;")],
      ['a nullish fallback to a label', () => missingIn('x.tsx', `${IMPORT}const c = <b>{gene.product ?? 'Unknown'}</b>;`)],
      ['a conditional placeholder', () => missingIn('x.tsx', `${IMPORT}const c = <b>{open ? gene.product : NO_PRODUCT_RECORDED_TEXT}</b>;`)],
      ['a template fallback', () => missingIn('x.tsx', `${IMPORT}const c = <b title={\`\${gene.product || 'n/a'}\`}>x</b>;`)],
      ['an empty fallback', () => missingIn('x.tsx', `${IMPORT}const c = <b>{gene.product || ''}</b>;`)],
      ['a local shown with no fallback', () => missingIn('x.tsx', `${IMPORT}const f = () => { const p = gene.product; return <b>{p}</b>; };`)],
      ['a local with the words on one use only', () => missingIn('x.tsx', `${IMPORT}const f = () => { const p = gene.product; return <b>{p || NO_PRODUCT_RECORDED}{p}</b>; };`)],
      ['a product shown only when given', () => missingIn('x.tsx', `${IMPORT}const c = <b>{gene.product && <i>{gene.product || NO_PRODUCT_RECORDED}</i>}</b>;`)],
      ['a placeholder spelled in a constant', () => missingIn('x.ts', "export const FALLBACK = 'Uncharacterized protein';")],
      ['a placeholder spelled in JSX text', () => missingIn('x.tsx', 'const c = <i>Hypothetical protein</i>;')],
      ['a placeholder in a template', () => missingIn('x.ts', 'const t = `${tag}: unknown protein`;')],
    ];
    for (const [name, run] of mutants) assert.ok(run().length > 0, `the scan must catch: ${name}`);
    // what it must let pass: the helper's words directly, through a local, and a search that shows nothing
    assert.deepStrictEqual(missingIn('x.tsx', `${IMPORT}const c = <td title={gene.product || NO_PRODUCT_RECORDED}>{gene.product || NO_PRODUCT_RECORDED}{gene.gene_name && <i>{gene.gene_name}</i>}</td>;`), []);
    assert.deepStrictEqual(missingIn('x.tsx', `${IMPORT}const f = () => { const label = gene.product || NO_PRODUCT_RECORDED; return <b title={label}>{label}</b>; };`), []);
    assert.deepStrictEqual(missingIn('x.tsx', `${IMPORT}const c = <b aria-label={\`\${gene.locus_tag}, \${gene.product || NO_PRODUCT_RECORDED}\`}>{(gene.product || NO_PRODUCT_RECORDED)}</b>;`), []);
    assert.deepStrictEqual(missingIn('x.ts', 'const hit = g.product && g.product.toLowerCase().includes(term);'), []);
    // and the running app as it is passes, so the mutants above fail for what they change
    assert.deepStrictEqual(missingIn(tableRel, files.get(tableRel)), []);
    assert.deepStrictEqual(missingIn(trackRel, files.get(trackRel)), []);
  });
});

describe('BGC Annotate runs InterProScan and SMIPS on the BGC proteins in every job; the launcher says whether it can (T316, decision 41)', () => {
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
  const home = read('pages/HomePage.tsx');

  it('selects no InterProScan or SMIPS mining engine: neither is a BGC Mining tool any more', () => {
    const defaults = home.match(/const DEFAULT_SELECTED_TOOLS: Record<string, boolean> = \{([^}]*)\};/);
    assert.ok(defaults, 'the launcher keeps its default selection in one constant');
    assert.doesNotMatch(defaults[1], /interproscan|smips/);
    assert.match(defaults[1], /cassis: false,/, 'standalone CASSIS stays opt-in (decision 35)');
    assert.match(home, /useState<Record<string, boolean>>\(DEFAULT_SELECTED_TOOLS\)/);
    assert.doesNotMatch(home, /if \(id === 'interproscan'\)|if \(id === 'smips'\)/);
  });

  it('shows BGC Annotate\'s InterProScan readiness from the server in a labelled status, in both themes', () => {
    assert.match(read('services/api.ts'), /bgc_annotate: \{ ready: boolean; errors: string\[\] \};/);
    const section = home.slice(home.indexOf('aria-labelledby="bgc-annotate-interproscan-heading"'), home.indexOf('{/* Chemical Structure option (T243)'));
    assert.match(section, /<h4 id="bgc-annotate-interproscan-heading" className="text-xs font-bold text-slate-900 dark:text-white">/);
    assert.match(section, /id="bgc-annotate-interproscan-status" role="status"/);
    for (const text of ['availability.bgc_annotate.ready', 'availability.bgc_annotate.errors[0]', 'on the proteins of the consolidated BGCs only']) {
      assert.ok(section.includes(text), `the BGC Annotate status must mention ${text}`);
    }
    for (const pair of [/text-emerald-800 dark:text-emerald-300/, /text-rose-700 dark:text-rose-300/, /text-slate-600 dark:text-slate-400/, /bg-slate-50 dark:bg-dark-950\/60/]) {
      assert.match(section, pair);
    }
  });

  it('blocks the launch when the server cannot run BGC Annotate\'s InterProScan and SMIPS (the job would stop at its pre-flight)', () => {
    assert.match(home, /if \(availability && !availability\.bgc_annotate\.ready\) \{\n\s*return `\$\{stepTitle\(BGC_ANNOTATE\)\}: InterProScan and SMIPS cannot run on this server:/);
    assert.match(home, /run 'funsuite setup --tools interproscan,smips' on the server, or start its container engine\./);
  });
});


describe('BGC Annotate\'s summaries are read in one place and shown truthfully on the BGC page (T281)', () => {
  // T281 (decisions 31, 34, 38; docs/bgc_annotate.md §2.2, §5): the BGC page's "BGC Annotate" tab shows the summary of the cluster, every
  // gene's role, class, level, integrity and flags with the evidence behind them, and the cluster's own evidence rows; the gene table shows
  // each gene's BGC Annotate role and level; the track colours genes by BGC Annotate's role when the cluster has a summary. One helper,
  // `utils/annotationRecord.ts` (checked against the vocabulary, reconcile.py, the class map and the spec by `annotationRecord.test.mjs`),
  // reads the records: no other file reads `.annotation` or a field of a summary, so no view can word a missing value as a finding or
  // invent a role. This block pins that scan (with mutants), the components' semantics and the wiring.
  const ts = createRequire(import.meta.url)('typescript');
  const HELPER = 'utils/annotationRecord.ts';
  const FIELDS = [
    'annotation', 'context_rows', 'role_counts', 'level_counts', 'tailoring_profile', 'tf_families', 'tc_families',
    'integrity_fraction', 'unknown_fraction', 'evidence_ids', 'tools_run', 'protein_class', 'reaction_class', 'tm_count',
    'level_hint', 'evidence_class', 'locus_tags',
  ];
  const files = () =>
    Object.fromEntries(
      getAllFiles(webSrcDir, ['.ts', '.tsx'])
        .filter((file) => !file.includes(`${path.sep}tests${path.sep}`))
        .map((file) => [path.relative(webSrcDir, file).split(path.sep).join('/'), fs.readFileSync(file, 'utf-8')]),
    );
  const walk = (node, fn) => {
    fn(node);
    ts.forEachChild(node, (child) => walk(child, fn));
  };
  function readFindings(sources) {
    const found = [];
    for (const [name, code] of Object.entries(sources)) {
      if (name === HELPER || name === 'types/bgc.ts') continue;
      const sf = ts.createSourceFile(name, code, ts.ScriptTarget.Latest, true, name.endsWith('.tsx') ? ts.ScriptKind.TSX : ts.ScriptKind.TS);
      const at = (node) => `${name}:${sf.getLineAndCharacterOfPosition(node.getStart(sf)).line + 1}`;
      walk(sf, (node) => {
        if (ts.isPropertyAccessExpression(node) && FIELDS.includes(node.name.text)) found.push(`${at(node)} reads .${node.name.text}: ask ${HELPER}`);
        if (ts.isBindingElement(node) && FIELDS.includes((node.propertyName ?? node.name).getText(sf))) found.push(`${at(node)} destructures ${(node.propertyName ?? node.name).getText(sf)}: ask ${HELPER}`);
        if (ts.isElementAccessExpression(node) && ts.isStringLiteralLike(node.argumentExpression) && FIELDS.includes(node.argumentExpression.text)) found.push(`${at(node)} reads ['${node.argumentExpression.text}']: ask ${HELPER}`);
      });
    }
    return found;
  }
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
  const ANNOTATION_DIR = 'components/annotation';
  const annotationSources = () =>
    Object.fromEntries(fs.readdirSync(path.join(webSrcDir, ANNOTATION_DIR)).map((file) => [`${ANNOTATION_DIR}/${file}`, read(`${ANNOTATION_DIR}/${file}`)]));

  it('reads BGC Annotate\'s records nowhere but utils/annotationRecord.ts', () => {
    assert.deepStrictEqual(readFindings(files()), []);
  });

  it('runs its scan over mutated sources (the scan itself)', () => {
    const base = files();
    const one = (found, text) => assert.ok(found.length === 1 && found[0].includes(text), `expected one finding about "${text}", got ${JSON.stringify(found)}`);
    const withFile = (name, code) => readFindings({ ...base, [name]: code });
    one(withFile('components/Other.tsx', 'export const f = (g) => g.annotation?.role;'), 'reads .annotation');
    one(withFile('components/Other.tsx', "export const f = (b) => b['context_rows'];"), "reads ['context_rows']");
    one(withFile('components/Other.tsx', 'export const f = ({ tools_run }) => tools_run;'), 'destructures tools_run');
    one(withFile('components/annotation/GeneRoleTable.tsx', `${base['components/annotation/GeneRoleTable.tsx']}\nexport const g = (a) => a.evidence_ids;`), 'reads .evidence_ids');
    one(withFile('components/inspector/GeneFeatureTable.tsx', base['components/inspector/GeneFeatureTable.tsx'].replace('const role = geneRole(gene, bgc);', 'const role = geneRole(gene, bgc); const lvl = gene.annotation?.level;')), 'reads .annotation');
    one(withFile('components/visualizer/GenomicTrackCanvas.tsx', `${base['components/visualizer/GenomicTrackCanvas.tsx']}\nexport const h = (b) => b.annotation;`), 'reads .annotation');
    // the helper and the types are where the fields are read and declared
    assert.deepStrictEqual(readFindings({ [HELPER]: 'export const f = (g) => g.annotation?.role_counts;', 'types/bgc.ts': 'export interface G { annotation?: unknown; tools_run: string[] }' }), []);
    // a local variable that happens to be called `annotation` is no read of a record
    assert.deepStrictEqual(readFindings({ 'components/Other.tsx': 'const annotation = view(); export const s = annotation.state;' }), []);
  });

  it('puts the BGC Annotate tab first on the BGC page, labelled from the catalogue, and hands it the page\'s one gene selection', () => {
    const page = read('pages/VisualizerPage.tsx');
    const tabs = page.slice(page.indexOf('const tabs: TabItem[] = ['), page.indexOf('];', page.indexOf('const tabs: TabItem[] = [')));
    assert.deepStrictEqual([...tabs.matchAll(/id: '(\w+)',/g)].map((m) => m[1]), ['annotate', 'structure', 'classification', 'bioactivity', 'genes', 'mobilome', 'consensus', 'synteny']);
    assert.match(tabs, /id: 'annotate',\s*label: stepLabel\(BGC_ANNOTATE\),\s*icon: ClipboardList,\s*\}/);
    assert.match(page, /const shownTab: TabId = activeTab \?\? \(hasChemicalData \? 'structure' : 'genes'\);/, 'the tab shown first is unchanged');
    assert.match(page, /\{shownTab === 'annotate' && \(\s*<BgcAnnotationPanel bgc=\{currentBgc\} selectedGene=\{selectedGene\} onSelectGene=\{setSelectedGene\} \/>\s*\)\}/);
    assert.match(page, /const showGeneAnnotation = \(gene: GeneFeature\) => \{\s*setSelectedGene\(gene\);\s*setActiveTab\('annotate'\);\s*\};/);
    assert.match(page, /onShowAnnotation=\{showGeneAnnotation\}/);
  });

  it('shows the not-computed state, and only it, for a cluster with no summary or a run with no annotator', () => {
    const panel = read(`${ANNOTATION_DIR}/BgcAnnotationPanel.tsx`);
    assert.match(panel, /const view = bgcAnnotation\(bgc\);\s*if \(view\.state !== 'annotated'\) \{\s*return \(\s*<div data-testid="bgc-annotation-panel" className="space-y-6">\s*<AnnotationNotComputed note=\{view\.note\} command \/>\s*<\/div>\s*\);\s*\}/);
    assert.match(panel, /role="note"\s+data-testid="annotation-not-computed"/);
    assert.match(panel, /border-dashed border-slate-400 dark:border-slate-600 bg-slate-50 dark:bg-dark-950\/40/);
    assert.match(panel, /<code className="font-mono text-slate-900 dark:text-slate-100 \[overflow-wrap:anywhere\]">\{BGC_ANNOTATE_COMMAND\}<\/code>/);
    assert.match(panel, /<BgcAnnotationCard summary=\{view\.summary\} \/>\s*<GeneRoleTable bgc=\{bgc\} contextRows=\{view\.summary\.contextRows\} selectedGene=\{selectedGene\} onSelectGene=\{onSelectGene\} \/>\s*<BgcEvidenceRows rows=\{view\.summary\.contextRows\} \/>/);
  });

  function componentFindings(sources) {
    const found = [];
    const helper = read(HELPER);
    // the fixed sentences of the helper, as written there (template parts aside): no component spells one of its own
    const sentences = [...helper.matchAll(/export const [A-Z_]+ =\s*(?:'([^']{30,})'|`([^`]{30,})`);/g)].map((m) => (m[1] ?? m[2]).replace(/\$\{[^}]*\}/g, '\u0000').split(/\u0000|[.:;] /)).flat().map((part) => part.trim()).filter((part) => part.length >= 25);
    const roleWords = [...helper.slice(helper.indexOf('export const ROLE_WORDS'), helper.indexOf('};', helper.indexOf('export const ROLE_WORDS'))).matchAll(/: '([^']+)'/g)].map((m) => m[1]);
    const levelNames = [...helper.slice(helper.indexOf('export const LEVEL_NAMES'), helper.indexOf('};', helper.indexOf('export const LEVEL_NAMES'))).matchAll(/: '([^']+)'/g)].map((m) => m[1]);
    for (const [name, code] of Object.entries(sources)) {
      for (const part of sentences) if (code.includes(part)) found.push(`${name} spells a sentence of the helper ("${part.slice(0, 40)}..."): import it`);
      for (const word of [...roleWords.filter((w) => w.length > 9), ...levelNames]) if (code.includes(`'${word}'`) || code.includes(`>${word}<`)) found.push(`${name} spells "${word}": the helper words a role and a level`);
      if (/<a\s/.test(code)) found.push(`${name} holds a link: a row's qualifier link (antiSMASH's logomotif URL ...) is never followed from the page`);
      if (/\bsticky\b/.test(code)) found.push(`${name} has a sticky bar (T170 lists the known ones)`);
      if (/dangerouslySetInnerHTML/.test(code)) found.push(`${name} injects markup`);
      if (/\btext-white\b/.test(code)) found.push(`${name} writes white text: a chip takes its ink from readableTextColor`);
    }
    const table = sources[`${ANNOTATION_DIR}/GeneRoleTable.tsx`] ?? '';
    if (!/role="region"\s+aria-label="Genes of this cluster with their role, protein class, evidence level, integrity, localization and flags \(scrolls on a narrow screen\)"\s+tabIndex=\{0\}\s+className="overflow-auto max-h-\[32rem\][^"]*focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"/.test(table)) {
      found.push('the gene role table is a labelled scroll region with the ring pair');
    }
    if (!/<caption className="sr-only">/.test(table)) found.push('the gene role table has a caption');
    if (!/aria-expanded=\{isOpen\}\s+aria-controls=\{isOpen \? drawerId : undefined\}/.test(table)) found.push('the Evidence button says whether its drawer is open, and which');
    if (!/isOpen \? 'shadow-\[inset_4px_0_0_0_theme\(colors\.cyan\.700\)\] dark:shadow-\[inset_4px_0_0_0_theme\(colors\.cyan\.500\)\]' : ''/.test(table)) found.push('the open gene\'s row is marked by the T175 inset bar in both themes');
    const regionEnd = table.indexOf('</table>');
    if (regionEnd < 0 || table.indexOf('<AnnotationEvidenceDrawer', regionEnd) < 0) found.push('the drawer opens below the table, outside its scroll region (T236)');
    if (!/if \(tag\) buttons\.current\.get\(tag\)\?\.focus\(\);/.test(table)) found.push('closing the drawer gives the focus back to the gene\'s Evidence button');
    if (!/const how = opened\.current;\s*if \(!how \|\| !openTag\) return;\s*opened\.current = null;\s*if \(how === 'key'\) drawerRef\.current\?\.focus\(\);\s*else drawerRef\.current\?\.scrollIntoView\(\{ block: 'nearest' \}\);/.test(table)) found.push('the drawer is revealed after an opening here, never at mount, and takes the focus when a key opened it');
    if (!/opened\.current = openTag === gene\.locus_tag \? null : event\.detail === 0 \? 'key' : 'pointer';/.test(table)) found.push('a key (a click with detail 0) and a pointer open the drawer apart');
    const drawer = sources[`${ANNOTATION_DIR}/AnnotationEvidenceDrawer.tsx`] ?? '';
    if (!/tabIndex=\{-1\}\s+data-testid="annotation-evidence-drawer"\s+className="[^"]*focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400[^"]*focus-visible:outline-none"/.test(drawer)) found.push('the drawer can take the focus and draws its own ring');
    if (!/aria-labelledby=\{headingId\}/.test(drawer) || !/aria-label=\{`Close the evidence of \$\{gene\.locusTag\}`\}/.test(drawer)) found.push('the drawer is a labelled section with a named Close button');
    if (!/\{GENE_ROWS_NOT_SENT\}/.test(drawer)) found.push('the drawer says where a gene\'s evidence rows are when the dataset does not hold them');
    if (!/\{gene\.summary\}/.test(drawer)) found.push('the drawer shows the summary reconciliation wrote, unchanged');
    const rows = sources[`${ANNOTATION_DIR}/EvidenceRowsTable.tsx`] ?? '';
    for (const header of ['Feature', 'Annotator and tool', 'Method', 'Database', 'Level hint', 'Evidence class', 'Score and position']) {
      if (!rows.includes(`<th scope="col" className="py-2${header === 'Score and position' ? '' : ' pr-3'}">${header}</th>`)) found.push(`the evidence rows table has a "${header}" column`);
    }
    if (!/role="region"\s+aria-label=\{`\$\{label\} \(scrolls sideways on a narrow screen\)`\}\s+tabIndex=\{0\}/.test(rows)) found.push('the evidence rows table is a labelled scroll region');
    const badges = sources[`${ANNOTATION_DIR}/AnnotationBadges.tsx`] ?? '';
    if (!/style=\{\{ backgroundColor: colour\.bg, color: colour\.text \}\}\s*>\s*\{roleWord\(role\)\}/.test(badges)) found.push('a role chip is its words, on its fill, in the ink readableTextColor gives');
    if (!/\{name && <span className="sr-only">: \{name\}<\/span>\}/.test(badges)) found.push('a level badge names its level to assistive technology');
    const rowsSection = sources[`${ANNOTATION_DIR}/BgcEvidenceRows.tsx`] ?? '';
    if (!/aria-expanded=\{isOpen\}\s+aria-controls=\{id\}/.test(rowsSection)) found.push('each group of BGC-level rows opens behind a button that says so');
    if (!/rows\.state !== 'rows' \? \(\s*<p data-testid="bgc-evidence-rows-empty"[^>]*>\s*\{rows\.note\}/.test(rowsSection)) found.push('BGC-level rows absent from the dataset, or none, say which');
    return found;
  }

  it('builds the tab from the helper\'s views: labelled regions, captions, scoped headers, named buttons, no link, no sentence of its own', () => {
    assert.deepStrictEqual(componentFindings(annotationSources()), []);
  });

  it('catches a sentence spelled again, a role word typed, a link, a lost label or a drawer put back inside the table (mutants)', () => {
    const base = annotationSources();
    const mutate = (file, from, to) => {
      const rel = `${ANNOTATION_DIR}/${file}`;
      assert.ok(base[rel].includes(from), `mutation anchor missing in ${rel}: ${from}`);
      return { ...base, [rel]: base[rel].replace(from, to) };
    };
    const mutants = [
      ['a helper sentence typed in a component', mutate('BgcAnnotationPanel.tsx', '{note}', 'BGC Annotate ran no annotator on this sample, so nothing was annotated')],
      ['a role word typed', mutate('GeneRoleTable.tsx', '<AnnotationRoleChip role={view.gene.role} />', "<span>{'Scaffold biosynthesis'}</span>")],
      ['a level name typed', mutate('AnnotationBadges.tsx', '{level}\n', ">Family from sequence models or orthology<\n")],
      ['a link to a qualifier', mutate('EvidenceRowsTable.tsx', '{row.label}</div>}', '{row.label}</div>}<a href={row.method}>link</a>')],
      ['a sticky header', mutate('GeneRoleTable.tsx', '<thead>', '<thead className="sticky top-0">')],
      ['the region label gone', mutate('GeneRoleTable.tsx', 'role="region"\n', '')],
      ['the caption gone', mutate('GeneRoleTable.tsx', '<caption className="sr-only">', '<caption>')],
      ['aria-expanded gone', mutate('GeneRoleTable.tsx', 'aria-expanded={isOpen}', '')],
      ['the open row unmarked in dark mode', mutate('GeneRoleTable.tsx', ' dark:shadow-[inset_4px_0_0_0_theme(colors.cyan.500)]', '')],
      ['the focus not given back', mutate('GeneRoleTable.tsx', 'if (tag) buttons.current.get(tag)?.focus();', '')],
      ['the drawer revealed at mount', mutate('GeneRoleTable.tsx', 'if (!how || !openTag) return;', 'if (!openTag) return;')],
      ['the drawer left unfocused after a key', mutate('GeneRoleTable.tsx', "if (how === 'key') drawerRef.current?.focus();", '')],
      ['the drawer with no ring of its own', mutate('AnnotationEvidenceDrawer.tsx', ' focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400', '')],
      ['the rows-not-sent sentence gone', mutate('AnnotationEvidenceDrawer.tsx', '{GENE_ROWS_NOT_SENT}', '')],
      ['a column of the rows table gone', mutate('EvidenceRowsTable.tsx', '<th scope="col" className="py-2 pr-3">Method</th>', '')],
      ['a chip in white', mutate('AnnotationBadges.tsx', 'color: colour.text', "color: '#fff' } } className={'text-white'")],
      ['a level unnamed to assistive technology', mutate('AnnotationBadges.tsx', '{name && <span className="sr-only">: {name}</span>}', '')],
      ['the rows section silent when empty', mutate('BgcEvidenceRows.tsx', '{rows.note}', '')],
    ];
    for (const [name, sources] of mutants) assert.ok(componentFindings(sources).length > 0, `the scan must catch: ${name}`);
    // the drawer moved inside the table
    const table = base[`${ANNOTATION_DIR}/GeneRoleTable.tsx`];
    const drawerAt = table.indexOf('{openGene && openView?.state');
    const moved = table.slice(0, drawerAt).replace('</tbody>', `</tbody>${table.slice(drawerAt, table.indexOf(')}', drawerAt) + 2)}`) + table.slice(table.indexOf(')}', drawerAt) + 2);
    assert.ok(componentFindings({ ...base, [`${ANNOTATION_DIR}/GeneRoleTable.tsx`]: moved }).some((f) => f.includes('below the table')), 'the scan must catch a drawer inside the table');
  });

  it('colours the track\'s genes, its minimap and its legend through utils/geneColour, the control a labelled group of pressed buttons (T281, T371)', () => {
    const track = read('components/visualizer/GenomicTrackCanvas.tsx');
    assert.doesNotMatch(track, /getGeneRoleColor/, 'the track asks utils/geneColour for every colour');
    assert.match(track, /roleCol=\{colourOf\(gene\)\}/);
    assert.match(track, /const role = colourOf\(gene\);\s*if \(role\.hideTag\) return null;/);
    assert.match(track, /backgroundColor: colourOf\(hoveredGene\)\.bg,\s*color: colourOf\(hoveredGene\)\.text,/);
    assert.match(track, /fillOf=\{\(gene\) => colourOf\(gene\)\.bg\}/);
    assert.match(track, /<div role="group" aria-label="Colour the genes by"/);
    assert.match(track, /aria-pressed=\{isSelected\}/);
    assert.match(track, /isSelected\s*\? 'bg-cyan-50 dark:bg-cyan-950\/40 border-cyan-700 dark:border-cyan-500 text-cyan-800 dark:text-cyan-200 font-bold'/);
    assert.match(track, /Coloured by the role the BGC Mining tools record: BGC Annotate gives this cluster&apos;s genes no role \(no summary, or no annotator ran\)/);
    assert.match(track, /roleLegend\(bgc\.genes, bgc\)\.map\(\(entry\) => \(\{ \.\.\.entry, label: `\$\{COLOUR_MODE_WORDS\.role\}: \$\{entry\.label\}` \}\)\)/, 'the export\'s legend says what the colours are, each role with its source');
    const minimap = read('components/visualizer/MiniMap.tsx');
    assert.match(minimap, /const color = fillOf\(g\);/);
    assert.doesNotMatch(minimap, /getGeneRoleColor/);
  });

  it('shows the role with its source and BGC Annotate\'s level in the gene table, and in the gene panel its summary and the way to its evidence (T281, T371)', () => {
    const table = read('components/inspector/GeneFeatureTable.tsx');
    assert.match(table, /const role = geneRole\(gene, bgc\);/);
    assert.match(table, /<EvidenceLevelBadge level=\{role\.level\} \/>/);
    assert.match(table, /Roles from the BGC Mining tools: BGC Annotate&apos;s role and level are not computed\. \{annotation\.note\}/);
    assert.match(table, /\{selectedAnnotation\.gene\.summary\}/);
    assert.match(table, /onClick=\{\(\) => onShowAnnotation\(selectedGene\)\}/);
    assert.match(table, /<span className="font-semibold">BGC Annotate: not computed\.<\/span> \{selectedAnnotation\?\.note\}/);
  });
});

describe('The role a view shows for a gene is read in one place, utils/geneColour.ts geneRole, and names its source (T371, decision 42 C353)', () => {
  // The user's note on C353 (2026-10-21): "different sources can identify role: for example: transcription factor gliZ must stay as
  // Regulator. TCDB + deeptmhmm2 hist are transporters. and so on." BGC Annotate's reconciliation already combines those sources (the
  // TF annotator and its known regulators, TCDB with DeepTMHMM2's segments under P7, the references, the BGC Mining tools' gene kinds and
  // core calls): on Af293 chromosome 6 it gives gliZ `regulation` at E1 and every gene with a TCDB family and DeepTMHMM2 helices
  // `transport`, where the BGC Mining tools record `other`. So the gene table, the gene panel, the MIBiG Synteny tab and the track show
  // `geneRole`: BGC Annotate's role where it has a summary of the gene, else the BGC Mining tools' role (`getGeneRoleColor`, T353),
  // each named with its source. This block keeps that rule in one place: no file but utils/colorScales.ts reads a gene's `function` or
  // `is_core`, no file but utils/geneColour.ts asks `getGeneRoleColor`, and no view outside the BGC Annotate tab
  // (components/annotation, which shows BGC Annotate's own record) reads a summary's role; and it pins the words of the source in the
  // four views. Never a second weighing of the evidence in the browser (geneRole.test.mjs runs the helper's oracle and mutants).
  const ts = createRequire(import.meta.url)('typescript');
  const HELPER = 'utils/geneColour.ts';
  const MINING = 'utils/colorScales.ts';
  const ANNOTATE_TAB = 'components/annotation/';
  const KIND_FIELDS = new Set(['function', 'is_core']);
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
  const sources = () =>
    Object.fromEntries(
      getAllFiles(webSrcDir, ['.ts', '.tsx'])
        .filter((file) => !file.includes(`${path.sep}tests${path.sep}`))
        .map((file) => [path.relative(webSrcDir, file).split(path.sep).join('/'), fs.readFileSync(file, 'utf-8')]),
    );
  const walk = (node, fn) => {
    fn(node);
    ts.forEachChild(node, (child) => walk(child, fn));
  };

  function roleReadFindings(files) {
    const found = [];
    for (const [rel, code] of Object.entries(files)) {
      if (rel === 'types/bgc.ts') continue;
      const sf = ts.createSourceFile(rel, code, ts.ScriptTarget.Latest, true, rel.endsWith('.tsx') ? ts.ScriptKind.TSX : ts.ScriptKind.TS);
      const at = (node) => `${rel}:${sf.getLineAndCharacterOfPosition(node.getStart(sf)).line + 1}`;
      walk(sf, (node) => {
        if (rel !== MINING) {
          if (ts.isPropertyAccessExpression(node) && KIND_FIELDS.has(node.name.text)) found.push(`${at(node)} reads .${node.name.text}: ask ${HELPER} geneRole`);
          if (ts.isElementAccessExpression(node) && ts.isStringLiteralLike(node.argumentExpression) && KIND_FIELDS.has(node.argumentExpression.text)) {
            found.push(`${at(node)} reads ['${node.argumentExpression.text}']: ask ${HELPER} geneRole`);
          }
          if (ts.isBindingElement(node) && KIND_FIELDS.has((node.propertyName ?? node.name).getText(sf))) found.push(`${at(node)} destructures ${(node.propertyName ?? node.name).getText(sf)}: ask ${HELPER} geneRole`);
        }
        if (rel !== HELPER && rel !== MINING && ts.isIdentifier(node) && node.text === 'getGeneRoleColor') found.push(`${at(node)} names getGeneRoleColor: ask ${HELPER} geneRole`);
        if (
          rel !== HELPER &&
          !rel.startsWith(ANNOTATE_TAB) &&
          ts.isPropertyAccessExpression(node) &&
          node.name.text === 'role' &&
          ts.isPropertyAccessExpression(node.expression) &&
          node.expression.name.text === 'gene'
        ) {
          found.push(`${at(node)} reads a BGC Annotate summary's role: ask ${HELPER} geneRole`);
        }
      });
    }
    return found;
  }

  // what the four views say: the role through the helper, and its source in words beside it
  function viewFindings(files) {
    const found = [];
    const table = files['components/inspector/GeneFeatureTable.tsx'] ?? '';
    if (!/const role = geneRole\(gene, bgc\);/.test(table)) found.push('the gene table asks geneRole for each row');
    if (!/data-testid="gene-role-chip"[^>]*style=\{\{ backgroundColor: role\.bg, color: role\.text \}\}\s*>\s*\{role\.label\}\s*<\/span>\s*<div data-testid="gene-role-source" className="mt-0\.5 text-caption text-slate-600 dark:text-slate-400 whitespace-nowrap">\s*\{role\.sourceWords\}\s*<\/div>/.test(table)) {
      found.push('the gene table\'s role chip says its words, with its source under it');
    }
    if (!/const selectedRole = selectedGene \? geneRole\(selectedGene, bgc\) : null;/.test(table)) found.push('the gene panel asks geneRole');
    if (!/\{selectedRole\.label\}\s*<\/span>\s*<span data-testid="gene-panel-role-source" className="text-xs font-normal text-slate-600 dark:text-slate-400">\s*role from \{selectedRole\.sourceWords\}\s*<\/span>\s*\{selectedRole\.level && <EvidenceLevelBadge level=\{selectedRole\.level\} \/>\}/.test(table)) {
      found.push('the gene panel\'s role chip names its source and BGC Annotate\'s level');
    }
    const synteny = files['components/inspector/SyntenyTab.tsx'] ?? '';
    if (!/const role = geneRole\(g, bgc\);/.test(synteny)) found.push('the MIBiG Synteny tab fills a query gene with geneRole');
    if (!/strand \$\{strandSign\(g\.strand\)\}\), \$\{role\.named\}, matches/.test(synteny)) found.push('each synteny pair names its query gene\'s role and source');
    if ((synteny.match(/\$\{pair\.source_locus\}, \$\{geneRole\(g, bgc\)\.named\}, to \$\{pair\.target_locus\}/g) ?? []).length !== 2) found.push('the synteny figure\'s name says each query gene\'s role and source, ladder and scale');
    if (!/const queryRoles = roleLegend\(\s*placed\.map\(\(\{ gene: g \}\) => g\),\s*bgc,\s*\);/.test(synteny)) found.push('the synteny legend is roleLegend of the placed query genes');
    if (!/<ul aria-label="Query gene roles" data-testid="synteny-role-legend" className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">\s*\{queryRoles\.map\(\(entry\) => \(/.test(synteny)) {
      found.push('the synteny tab shows the legend of its query genes\' roles on the page, a wrapping labelled list');
    }
    if (!/<span className="text-slate-700 dark:text-slate-300 font-medium">Query gene: \{entry\.label\}<\/span>/.test(synteny)) found.push('each synteny legend entry is words, in a pair that reads in both themes');
    if (!/\.\.\.queryRoles\.map\(\(entry\) => \(\{ \.\.\.entry, label: `Query gene: \$\{entry\.label\}` \}\)\),/.test(synteny)) found.push('the synteny export\'s legend is the same');
    const track = files['components/visualizer/GenomicTrackCanvas.tsx'] ?? '';
    if (!/geneColour\(gene, bgc, colourMode\)/.test(track)) found.push('the track colours a gene through geneColour');
    if (!/const label = `\$\{name\}, \$\{roleCol\.named\}, /.test(track)) found.push('an arrow\'s accessible name says its role and source');
    if (!/<span className="text-slate-500 dark:text-slate-400 font-medium">Role from: <\/span>\s*<span className="text-slate-800 dark:text-slate-200 font-medium">\{colourOf\(hoveredGene\)\.sourceWords\}<\/span>/.test(track)) {
      found.push('the track\'s popover says where the role comes from');
    }
    if (!/\{colourMode === 'role'\s*\? roleLegend\(bgc\.genes, bgc\)\.map\(\(entry\) => \(\s*<div key=\{entry\.label\} className="flex items-center gap-1\.5">\s*<span className="w-3\.5 h-3\.5 rounded-sm" style=\{\{ backgroundColor: entry\.color \}\} \/>\s*<span className="text-slate-700 dark:text-slate-300 text-xs font-medium">\{entry\.label\}<\/span>/.test(track)) {
      found.push('the track\'s legend lists the roles shown with their source, each entry its words');
    }
    return found;
  }

  it('reads a gene\'s kind, its core call and a summary\'s role nowhere but in the helpers', () => {
    assert.deepStrictEqual(roleReadFindings(sources()), []);
  });

  it('shows the role through geneRole and names its source in the gene table, the gene panel, the MIBiG Synteny tab and the track', () => {
    assert.deepStrictEqual(viewFindings(sources()), []);
  });

  it('catches a view that weighs the role itself or loses its source (mutants)', () => {
    const base = sources();
    const TABLE = 'components/inspector/GeneFeatureTable.tsx';
    const SYNTENY = 'components/inspector/SyntenyTab.tsx';
    const TRACK = 'components/visualizer/GenomicTrackCanvas.tsx';
    const mutate = (rel, from, to) => {
      assert.strictEqual(base[rel].split(from).length, 2, `the mutant applies once in ${rel}: ${from}`);
      return { ...base, [rel]: base[rel].replace(from, to) };
    };
    const reads = [
      ['a gene kind read in a view', { ...base, 'components/Other.tsx': "export const r = (gene) => gene.function === 'regulatory';" }],
      ['an optional core read', { ...base, 'components/Other.tsx': 'export const r = (gene) => gene?.is_core;' }],
      ['an indexed kind', { ...base, 'components/Other.tsx': "export const r = (gene) => gene['function'];" }],
      ['a destructured core call', { ...base, 'components/Other.tsx': 'export const r = ({ is_core }) => is_core;' }],
      ['the BGC Mining role back in the gene table', mutate(TABLE, 'const role = geneRole(gene, bgc);', 'const role = getGeneRoleColor(gene);')],
      ['the BGC Mining role as a value in the Synteny tab', mutate(SYNTENY, 'const role = geneRole(g, bgc);', 'const role = [g].map(getGeneRoleColor)[0];')],
      ['a summary\'s role read in the gene panel', mutate(TABLE, 'const selectedRole = selectedGene ? geneRole(selectedGene, bgc) : null;', "const selectedRole = selectedGene ? geneRole(selectedGene, bgc) : null;\n  const own = selectedAnnotation?.state === 'annotated' ? selectedAnnotation.gene.role : null;")],
      ['the helper reading the kind itself', { ...base, [HELPER]: `${base[HELPER]}\nexport const k = (gene: { function: string }) => gene.function;` }],
    ];
    for (const [name, files] of reads) assert.ok(roleReadFindings(files).length > 0, `the scan must catch: ${name}`);
    // what it lets pass: the BGC Annotate tab's own record, the helpers, and a `.role` that is no summary's
    assert.deepStrictEqual(roleReadFindings({ 'components/annotation/GeneRoleTable.tsx': 'export const w = (view) => view.gene.role;' }), []);
    assert.deepStrictEqual(roleReadFindings({ [MINING]: 'export const r = (gene) => gene.is_core || gene.function;' }), []);
    assert.deepStrictEqual(roleReadFindings({ [HELPER]: 'export const r = (gene) => getGeneRoleColor(gene);', 'components/Other.tsx': 'export const w = COLOUR_MODE_WORDS.role;' }), []);

    const views = [
      ['the table\'s source caption gone', mutate(TABLE, '                        {role.sourceWords}\n', '')],
      ['the table\'s chip in a summary\'s words', mutate(TABLE, '                        {role.label}\n', '                        {role.named}\n')],
      ['the panel\'s source gone', mutate(TABLE, 'role from {selectedRole.sourceWords}', '')],
      ['the panel\'s level gone', mutate(TABLE, '{selectedRole.level && <EvidenceLevelBadge level={selectedRole.level} />}', '')],
      ['a synteny pair unnamed', mutate(SYNTENY, '), ${role.named}, matches', ') matches')],
      ['the synteny figure unnamed', mutate(SYNTENY, 'placed.map(({ pair, gene: g }) => `${pair.source_locus}, ${geneRole(g, bgc).named}, to', 'placed.map(({ pair, gene: g }) => `${pair.source_locus} to')],
      ['the synteny legend gone from the page', mutate(SYNTENY, '<ul aria-label="Query gene roles"', '<ul')],
      ['the synteny legend not wrapping', mutate(SYNTENY, 'className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs"', 'className="flex items-center gap-x-3 text-xs"')],
      ['the synteny legend in one theme only', mutate(SYNTENY, '<span className="text-slate-700 dark:text-slate-300 font-medium">Query gene: {entry.label}</span>', '<span className="text-slate-700 font-medium">Query gene: {entry.label}</span>')],
      ['the arrow named by its role alone', mutate(TRACK, '${roleCol.named}, ${gene.product', '${roleCol.label}, ${gene.product')],
      ['the popover\'s source gone', mutate(TRACK, '{colourOf(hoveredGene).sourceWords}', '')],
      ['the track\'s legend without its source', mutate(TRACK, "          {colourMode === 'role'\n            ? roleLegend(bgc.genes, bgc).map((entry) => (", "          {colourMode === 'role'\n            ? roleLegend(bgc.genes, bgc).map((entry) => ({ ...entry, label: entry.label.replace(/ \\(.*\\)$/, '') })).map((entry) => (")],
    ];
    for (const [name, files] of views) assert.ok(viewFindings(files).length > 0, `the scan must catch: ${name}`);
  });
});
