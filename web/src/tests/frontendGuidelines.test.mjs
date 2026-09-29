import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

// Pure helper of the running app, loaded through Node's TypeScript type stripping (types-only imports).
import { boundaryProvenance } from '../utils/boundaryProvenance.ts';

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

      lines.forEach((line, lineNo) => {
        // Exclude dedicated dark code/terminal streaming console in ProgressPage
        if (file.endsWith('ProgressPage.tsx') && lineNo >= 754 && lineNo <= 799) return;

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

  it('should render Step 4 not_computed values as empty states, never as numeric fallbacks (T67)', () => {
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
      `Found ${violations.length} numeric fallbacks on nullable Step 4 values:\n` + JSON.stringify(violations, null, 2)
    );

    // Every Step 4 consumer shows the shared empty state where a value is not computed.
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
        `${consumer} must render <BioactivityNotComputed> for a not_computed Step 4 value`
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

describe('SMIPS and CASSIS in the launcher (T70)', () => {
  const read = (rel) => fs.readFileSync(path.join(webSrcDir, rel), 'utf-8');
  const toolBlock = (source, id) => {
    const start = source.indexOf(`id: '${id}'`);
    assert.ok(start >= 0, `launcher must list ${id}`);
    return source.slice(start, source.indexOf('}', start));
  };

  it('offers SMIPS and CASSIS as two cards, gated by the server check, never hard-disabled', () => {
    const home = read('pages/HomePage.tsx');
    for (const id of ['smips', 'cassis']) {
      const block = toolBlock(home, id);
      assert.match(block, /gated:\s*true/, `${id} must be gated by the server pre-flight`);
      assert.doesNotMatch(block, /disabled:\s*true/, `${id} must be selectable when the server is ready`);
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

  it('never sends a tool location or a server path to the pipeline start', () => {
    const forbidden = /\b(smips_interproscan|interproscan_tsv|interproscan_dir|anchors_file|meme_bin_dir|icsbgc_meme_bin_dir|meme_dir)\b/;
    for (const rel of ['pages/HomePage.tsx', 'services/api.ts']) {
      assert.doesNotMatch(read(rel), forbidden, `${rel} must name inputs by kind only`);
    }
    const api = read('services/api.ts');
    assert.match(api, /smips_input\?: SmipsInput/);
    assert.match(api, /cassis_anchor_source\?: CassisAnchorSource/);
    assert.match(api, /\/api\/upload\/interproscan-tsv\?sample=/);
  });

  it('blocks the launch until SMIPS and CASSIS have their inputs', () => {
    const home = read('pages/HomePage.tsx');
    assert.match(home, /disabled=\{isLaunching \|\| anchorToolsBlocker !== null\}/);
    assert.match(home, /if \(!stagedInfo \|\| anchorToolsBlocker\) return;/);
    assert.match(home, /cassisAnchorSource === 'smips' && !isSelected\('smips'\)/);
    assert.match(home, /smipsInput === 'uploaded_tsv' && !tsvUpload/);
  });

  it('tracks SMIPS and CASSIS as separate tools in the progress telemetry', () => {
    const progress = read('pages/ProgressPage.tsx');
    assert.match(toolBlock(progress, 'smips'), /smips\/<sample>_smips_anchors\.txt/);
    assert.match(toolBlock(progress, 'cassis'), /cassis\/<sample>_cassis_runs\.json/);
  });
});

describe('Step 3/4 artifacts carry the output-contract file names (T84)', () => {
  const progress = fs.readFileSync(path.join(webSrcDir, 'pages/ProgressPage.tsx'), 'utf-8');
  const toolBlock = (id) => {
    const start = progress.indexOf(`id: '${id}'`);
    assert.ok(start >= 0, `progress telemetry must list ${id}`);
    return progress.slice(start, progress.indexOf('}', start));
  };

  it('names the files funsuite classify, funsuite bioactivity and Snakemake write', () => {
    assert.match(toolBlock('bgcmac'), /outputArtifact: 'classification\/chemical_classification\.tsv'/);
    assert.match(toolBlock('pikachu'), /outputArtifact: 'bioactivity\/bioactivity_predictions\.tsv'/);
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
    const start = progress.indexOf("id: 'stachelhaus_nn'");
    assert.ok(start >= 0, 'progress telemetry must list stachelhaus_nn');
    const block = progress.slice(start, progress.indexOf('}', start));
    assert.match(block, /name: 'Stachelhaus-NN \(A-domain code matcher, FunSuite heuristic\)'/);
    assert.match(block, /outputArtifact: 'structures\/stachelhaus_nn_predictions\.tsv'/);
  });

  it('keeps no stage called maspr: that id names only the upstream MASPR wrapper', () => {
    assert.doesNotMatch(jobManager, /"id": "maspr"/);
    assert.doesNotMatch(progress, /id: 'maspr'/);
    // The A-domain table lists each domain's producer; MASPR is only one of them.
    assert.doesNotMatch(read('components/inspector/ChemicalDiscoveryCockpit.tsx'), /MASPR & Harvester/);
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
    assert.match(toggle.attributes, /focus-visible:ring-2 focus-visible:ring-cyan-500/);
    assert.match(toggle.attributes, /aria-describedby="icsbgc-mode-status"/);
    assert.match(home, /<label htmlFor="icsbgc-anchor-scan-only"/);
    assert.match(home, /id="icsbgc-mode-status"/);
    // Defaults puts cassis.pl boundaries back.
    assert.match(home, /corefinder: false,\n\s*\}\);\n\s*setIcsbgcAnchorScanOnly\(false\);/);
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
    const start = progress.indexOf("id: 'icsbgc'");
    const block = progress.slice(start, progress.indexOf('}', start));
    assert.ok(block.includes(`name: '${name}'`));
    assert.match(block, /outputArtifact: 'icsbgc\/<sample>_ics_summary\.json'/);
    assert.doesNotMatch(progress + jobManager, /icsbgc_predictions\.tsv|anchor scan \+ cassis\.pl borders/);
    // The card shows the server's whole line (loci per boundary_method), not a truncated one.
    assert.match(progress, /font-mono leading-relaxed break-words">\s*\{tool\.logSnippet/);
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
