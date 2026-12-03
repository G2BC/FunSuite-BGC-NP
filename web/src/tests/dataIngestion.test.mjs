import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';

import { fileURLToPath } from 'node:url';

// Pure helpers of the running app, loaded through Node's TypeScript type stripping (Node >= 23.6;
// CI runs Node 24). They import types only, so nothing else of the bundle is pulled in.
import {
  bigscapeCutoff,
  bigscapeVersion,
  collapseBgcEdges,
  readBigscapeMetadata,
} from '../utils/bigscapeNetwork.ts';
import {
  FUNBGCS_ENTRY_BASE_URL,
  funbgcsEntryOf,
  funbgcsEntryTitle,
  funbgcsEntryUrl,
  isFunbgcsAccession,
  mibigHitOf,
} from '../utils/funbgcs.ts';
import { knownCluster, knownClusterHit } from '../utils/knownCluster.ts';
import { referencePosition, referenceView, syntenyLadder } from '../utils/syntenyPairs.ts';
import { boundaryProvenance, evidenceBasis } from '../utils/boundaryProvenance.ts';
import { TOOL_SCORE_MEANING, toolScoreView } from '../utils/toolScores.ts';
import { serviceReason } from '../utils/serviceReasons.ts';
import { describeToolRun, hasToolRuns, readToolRuns, toolRunRows } from '../utils/toolRuns.ts';
import { naturalSize, STRUCTURE_IMAGE_PREFIX, structureImageSrc } from '../utils/structureSvg.ts';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const webDir = path.resolve(__dirname, '..', '..');
const repoRoot = path.resolve(webDir, '..');

// Provenance vocabulary of the optional `method` field. Must stay identical to
// METHOD_LABEL_PATTERN in src/funsuite_bgc_np/consolidation/models.py, the
// MethodLabel type in web/src/types/bgc.ts and docs/data_dictionary.md §0.
// What a report records of the MIBiG search (`toolStates.mibigSearchContext`), as the known-cluster reader takes it (T503)
const SEARCH_RAN = { search: 'completed', reason: null, release: '4.0' };
const SEARCH_NOT_RECORDED = { search: 'unrecorded', reason: null, release: null };
const METHOD_LABEL_PATTERN = /^(?:upstream:[^\s@]+@\S+|funsuite-heuristic:\S+|not_computed)$/;

// The five Starship element keys that `MobilomeContext` carried until T127. A single-genome run delimits
// no element, so a producer could only write their constants; a report written before T127 still holds
// them, and consolidation/models.py ignores them on load (extra="ignore").
const RETIRED_MOBILOME_CONSTANTS = {
  is_starship_linked: false,
  element_id: null,
  captain_gene: null,
  distance_to_bgc: -1,
  tir_boundaries: null,
};
const RETIRED_MOBILOME_KEYS = Object.keys(RETIRED_MOBILOME_CONSTANTS);

// A mobilome object holds `nearest_captain`, `captains` (T632: every captain of the contig; absent in a report written before it) and, in a
// report written before T127, the retired keys with the constants the old producer always wrote. Anything else is a field the contract does not declare.
function assertMobilomeCarriesNoElement(mobilome, where) {
  assert.ok(typeof mobilome === 'object' && mobilome !== null, `${where}.mobilome must be an object`);
  for (const [key, value] of Object.entries(mobilome)) {
    if (key === 'nearest_captain' || key === 'captains') continue;
    assert.ok(key in RETIRED_MOBILOME_CONSTANTS, `${where}.mobilome.${key} is not a MobilomeContext field`);
    assert.deepStrictEqual(value, RETIRED_MOBILOME_CONSTANTS[key], `${where}.mobilome.${key} must hold its retired constant`);
  }
}

// Every non-test source of the web app (components, pages, context, services, utils, types).
function webSourceFiles(dir) {
  const out = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      if (entry.name !== 'tests') out.push(...webSourceFiles(full));
    } else if (/\.(tsx?|mjs|css)$/.test(entry.name)) {
      out.push(full);
    }
  }
  return out;
}

function assertMethodLabel(value, where) {
  if (value === null || value === undefined) return;
  assert.strictEqual(typeof value, 'string', `${where}.method must be a string when present`);
  assert.match(value, METHOD_LABEL_PATTERN, `${where}.method has an invalid provenance label: ${value}`);
}

// The GeneFeature lists the consolidation filled from the input GenBank's notes until T261 (decision 34: an input file
// gives identity only). They are gone from models.py, web/src/types/bgc.ts and docs/data_dictionary.md section 3.
const REMOVED_GENE_FIELDS = [
  'ec_numbers', 'busco', 'pfam', 'interpro', 'kegg', 'eggnog', 'cog', 'go_terms',
  'secreted', 'membrane', 'protease', 'cazyme', 'db_xrefs',
];

// Field names of a Pydantic class in models.py (4-space-indented `name:` lines of its body,
// docstrings removed first).
function pydanticFields(source, className) {
  const start = source.indexOf(`\nclass ${className}(`);
  assert.ok(start >= 0, `models.py must define ${className}`);
  const rest = source.slice(start + 1);
  const next = rest.slice(1).search(/\n(?:class |\S)/);
  const body = (next >= 0 ? rest.slice(0, next + 1) : rest).replace(/"""[\s\S]*?"""/g, '');
  return [...body.matchAll(/^ {4}(\w+):/gm)].map((m) => m[1]).filter((name) => name !== 'model_config');
}

// Field names of an exported TypeScript interface in bgc.ts.
function tsInterfaceFields(source, name) {
  const start = source.indexOf(`export interface ${name} {`);
  assert.ok(start >= 0, `bgc.ts must declare ${name}`);
  const body = source.slice(start, source.indexOf('\n}', start));
  return [...body.matchAll(/^ {2}(\w+)\??:/gm)].map((m) => m[1]);
}

// A data-dictionary section: from the heading naming `entity` to the next heading or rule.
function dictionarySection(source, entity) {
  const start = source.search(new RegExp(`\\n#{2,3} [^\\n]*\`${entity}\``));
  assert.ok(start >= 0, `docs/data_dictionary.md must have a section for ${entity}`);
  const next = source.slice(start + 1).search(/\n(?:#{2,3} |---)/);
  return next >= 0 ? source.slice(start, start + 1 + next) : source.slice(start);
}

// T230: what a Chemical Classification or Bioactivity & Properties record may say about the Chemical Structure route it carries. The three fields are copied from the Chemical Structure record
// (null/absent for a report written before the route existed), and a reason that begins `route ` in `metadata.withheld` names that
// route and exists only for a record that holds no SMILES on a route other than A_ASSEMBLE.
const STRUCTURE_ROUTES = ['A_ASSEMBLE', 'A_PARTIAL', 'B_HOMOLOGY', 'B_CLASS', 'REVIEW', 'SKIP'];
function assertCarriedRoute(record, where) {
  const route = record.structure_route;
  if (route !== undefined && route !== null) {
    assert.ok(STRUCTURE_ROUTES.includes(route), `${where}.structure_route is one of the six routes, got ${route}`);
  }
  const source = record.structure_source;
  if (source !== undefined && source !== null) {
    assert.ok(['assembled', 'none'].includes(source), `${where}.structure_source is assembled or none, got ${source}`);
  }
  const reason = record.structure_route_reason;
  if (reason !== undefined && reason !== null) {
    assert.strictEqual(typeof reason.code, 'string', `${where}.structure_route_reason.code must be a string`);
    assert.ok(reason.code !== '', `${where}.structure_route_reason.code must not be blank`);
    assert.strictEqual(typeof reason.message, 'string', `${where}.structure_route_reason.message must be a string`);
  }
  const withheld = record.metadata && typeof record.metadata.withheld === 'object' && record.metadata.withheld ? record.metadata.withheld : {};
  for (const [consumer, text] of Object.entries(withheld)) {
    if (typeof text !== 'string' || !text.startsWith('route ')) continue;
    assert.ok(route && route !== 'A_ASSEMBLE', `${where}: a route reason for ${consumer} needs a known route other than A_ASSEMBLE`);
    assert.ok(!record.predicted_structure_smiles, `${where}: a route that holds no structure has no SMILES`);
    assert.strictEqual(text, `route ${route}: no structure is predicted for this route`, `${where}.metadata.withheld.${consumer}`);
  }
}

// No consolidated dataset is bundled with the frontend (web/public/data/ is git-ignored, T07).
// The schema-conformance checks below run against real pipeline output only: the file named by
// FUNSUITE_CONSOLIDATED_JSON, or else the first results/<sample>/consolidated/fungi_bgc_consolidated.json
// found in the repo. When neither exists the checks are skipped (reported, never silently passed).
// T252 (decisions 30, 39): a results tree written before the five-step renumbering is not read by the server, so these tests do
// not read one either: a tree that holds a step report under its old name and not under its new one is passed over (the pairs of
// `step_reports.PRE_FIVE_STEP_REPORTS`).
const PRE_FIVE_STEP_REPORTS = [
  ['structures/step2_predictions.json', 'chemical_structure/chemical_structure.json'],
  ['classification/step3_classification.json', 'chemical_classification/chemical_classification.json'],
  ['bioactivity/step4_bioactivity.json', 'bioactivity_properties/bioactivity_properties.json'],
];

function predatesFiveSteps(sampleDir) {
  return PRE_FIVE_STEP_REPORTS.some(([old, now]) => fs.existsSync(path.join(sampleDir, old)) && !fs.existsSync(path.join(sampleDir, now)));
}

function findLocalConsolidatedJson() {
  const override = process.env.FUNSUITE_CONSOLIDATED_JSON;
  if (override && fs.existsSync(override)) return path.resolve(override);
  const resultsDir = path.resolve(repoRoot, 'results');
  if (!fs.existsSync(resultsDir)) return null;
  const hits = fs
    .readdirSync(resultsDir, { withFileTypes: true })
    .filter((d) => d.isDirectory() && !predatesFiveSteps(path.join(resultsDir, d.name)))
    .map((d) => path.join(resultsDir, d.name, 'consolidated', 'fungi_bgc_consolidated.json'))
    .filter((p) => fs.existsSync(p))
    .sort();
  return hits[0] ?? null;
}

// The `score=` argument of every `RawBGC(...)` call of one parser module (T125): `null` when the call leaves
// it out (the default is None), otherwise the argument's text.
function rawBgcScoreArguments(source) {
  const found = [];
  let at = 0;
  while ((at = source.indexOf('RawBGC(', at)) >= 0) {
    let end = at + 'RawBGC('.length;
    let depth = 1;
    while (end < source.length && depth > 0) {
      if (source[end] === '(') depth += 1;
      else if (source[end] === ')') depth -= 1;
      end += 1;
    }
    const body = source.slice(at + 'RawBGC('.length, end - 1);
    let nested = 0;
    let score = null;
    for (let i = 0; i < body.length; i += 1) {
      const c = body[i];
      if ('([{'.includes(c)) nested += 1;
      else if (')]}'.includes(c)) nested -= 1;
      else if (nested === 0 && body.startsWith('score=', i) && /[\s,(]/.test(body[i - 1] ?? ' ')) {
        score = body.slice(i + 'score='.length).split(/,\s*\n|\n\s*\w+=/)[0].trim().replace(/,$/, '');
        break;
      }
    }
    found.push(score);
    at = end;
  }
  return found;
}

describe('FunSuite-BGC-Map Data Ingestion & Schema Conformance', () => {
  const samplePath = findLocalConsolidatedJson();
  const skipReason = samplePath
    ? false
    : 'no local results/<sample>/consolidated/fungi_bgc_consolidated.json (run the pipeline or set FUNSUITE_CONSOLIDATED_JSON)';

  it('should parse real consolidated JSON output without error', { skip: skipReason }, () => {
    assert.ok(fs.existsSync(samplePath), `Expected sample file at ${samplePath}`);
    const rawContent = fs.readFileSync(samplePath, 'utf-8');
    const data = JSON.parse(rawContent);

    // Verify top-level report schema
    assert.strictEqual(typeof data.sample_id, 'string');
    assert.ok(Array.isArray(data.tools_detected), 'tools_detected must be an array');
    assert.ok(data.total_consolidated_bgcs > 0, 'total_consolidated_bgcs must be > 0');
    assert.strictEqual(typeof data.tier_summary, 'object');
    assert.strictEqual(typeof data.class_summary, 'object');
    assert.ok(Array.isArray(data.bgcs), 'bgcs must be an array');
    assert.strictEqual(data.bgcs.length, data.total_consolidated_bgcs);
  });

  it('should validate ConsolidatedBGC fields on every cluster', { skip: skipReason }, () => {
    const rawContent = fs.readFileSync(samplePath, 'utf-8');
    const data = JSON.parse(rawContent);

    for (const bgc of data.bgcs) {
      assert.ok(bgc.consolidated_id.startsWith('BGC_'), `Invalid BGC ID: ${bgc.consolidated_id}`);
      assert.ok(typeof bgc.scaffold === 'string');
      assert.ok(bgc.max_start > 0, `Start must be positive: ${bgc.max_start}`);
      assert.ok(bgc.max_end >= bgc.max_start, `End must be >= start: ${bgc.max_end} vs ${bgc.max_start}`);
      // the evidence tier (T443 d), or the tool-count word of a report written before it
      assert.ok(['multi_evidence', 'single_evidence', 'anchor_only', 'High', 'Medium', 'Low'].includes(bgc.consensus_tier), `Invalid tier: ${bgc.consensus_tier}`);
      assert.ok(typeof bgc.consensus_class === 'string');
      assert.ok(Array.isArray(bgc.tool_predictions), 'tool_predictions must be array');
      assert.ok(bgc.tool_predictions.length > 0, 'Every BGC must have >= 1 tool prediction');
      assert.ok(typeof bgc.mobilome === 'object' && bgc.mobilome !== null, 'mobilome must be an object');

      // Verify genes array
      assert.ok(Array.isArray(bgc.genes));
      for (const gene of bgc.genes) {
        assert.ok(typeof gene.locus_tag === 'string');
        assert.ok(gene.start > 0);
        assert.ok(gene.end >= gene.start);
        assert.strictEqual(typeof gene.is_core, 'boolean');
      }
    }
  });

  // T127: the mobilome of a BGC is `nearest_captain` and nothing else. A report written before T127
  // still holds five constant element keys (RETIRED_MOBILOME_KEYS); they are read by nothing, so they
  // are tolerated here, but only with the values the retired producer always wrote.
  it('should show every real structure drawing as an image that is the file as written (T246)', { skip: skipReason }, () => {
    // The structure canvas and the gallery show RAIChU's drawing as <img src={structureImageSrc(svg)}>: a data: URL whose markup decodes back
    // to the file the backend wrote, byte for byte (a `#` left unencoded would cut it: matplotlib writes `fill: #ffffff` and `xlink:href="#..."`),
    // in the box the injected <svg> had (`naturalSize`: matplotlib writes the root's width and height in pt). The atom links the backend writes
    // (<a xlink:href="N_7" target="_blank">) stay in the file and are inert in an image (T173). Real RAIChU output, not a hand-made string.
    const data = JSON.parse(fs.readFileSync(samplePath, 'utf-8'));
    for (const bgc of data.bgcs) {
      const prediction = bgc.structure_prediction ?? {};
      for (const svg of [prediction.raichu_product_svg_content, prediction.raichu_svg]) {
        if (typeof svg !== 'string' || !svg) continue;
        const src = structureImageSrc(svg);
        assert.ok(src.startsWith(STRUCTURE_IMAGE_PREFIX), `${bgc.consolidated_id}: an SVG image`);
        assert.strictEqual(decodeURIComponent(src.slice(STRUCTURE_IMAGE_PREFIX.length)), svg, `${bgc.consolidated_id}: the image is the file as written`);
        assert.strictEqual(new URL(src).hash, '', `${bgc.consolidated_id}: no fragment cuts the file`);
        const size = naturalSize(svg);
        assert.ok(size && size.width > 0 && size.height > 0, `${bgc.consolidated_id}: the drawing's own size is read from its root (${JSON.stringify(size)})`);
      }
    }
  });

  it('should carry only nearest_captain and captains in the mobilome, tolerating the retired constants of an older report', { skip: skipReason }, () => {
    const data = JSON.parse(fs.readFileSync(samplePath, 'utf-8'));
    if ('starfish_captains' in data) assert.ok(Array.isArray(data.starfish_captains), 'starfish_captains must be an array');
    for (const bgc of data.bgcs) {
      assertMobilomeCarriesNoElement(bgc.mobilome, bgc.consolidated_id);
    }
  });

  it('should read starfish candidate captains and captain proximity', { skip: skipReason }, () => {
    const data = JSON.parse(fs.readFileSync(samplePath, 'utf-8'));
    const captains = data.starfish_captains ?? [];
    const byGene = new Map(captains.map((c) => [c.gene_id, c]));
    for (const c of captains) {
      assert.match(c.method, /^upstream:starfish@\S+$/, `${c.gene_id}.method must name the upstream starfish`);
      assert.strictEqual(c.boundaries, null, `${c.gene_id}.boundaries must be null`);
      assert.strictEqual(c.boundary_method, 'not_computed');
      assert.strictEqual(c.scope, 'single-genome');
      assert.ok([1, -1].includes(c.strand), `${c.gene_id}.strand must be 1 or -1`);
      assert.ok(c.start >= 1 && c.start <= c.end, `${c.gene_id} must have 1 <= start <= end`);
      assert.ok(
        c.neighbourhood_start <= c.start && c.end <= c.neighbourhood_end,
        `${c.gene_id} must lie inside its sketch neighbourhood`
      );
    }
    for (const bgc of data.bgcs) {
      // T632: every captain of the contig, in coordinate order, whatever its distance; absent only in a report written before it
      const listed = bgc.mobilome.captains;
      if (listed !== undefined && listed !== null) {
        assert.ok(Array.isArray(listed), `${bgc.consolidated_id}.mobilome.captains must be a list`);
        const onContig = captains.filter((c) => c.contig === bgc.scaffold).map((c) => c.gene_id);
        assert.deepStrictEqual([...listed.map((p) => p.gene_id)].sort(), [...onContig].sort(), `${bgc.consolidated_id}: one record for each captain of the contig`);
        const starts = listed.map((p) => byGene.get(p.gene_id).start);
        assert.deepStrictEqual(starts, [...starts].sort((a, b) => a - b), `${bgc.consolidated_id}: captains in coordinate order`);
        for (const p of listed) {
          assert.strictEqual(p.method, 'funsuite-heuristic:captain-proximity');
          assert.strictEqual(p.contig, bgc.scaffold);
          assert.ok(Number.isInteger(p.distance_bp) && p.distance_bp >= 0, `${p.gene_id}.distance_bp must be >= 0`);
          assert.ok(['overlaps', '3prime', '5prime'].includes(p.bgc_side), `${p.gene_id}.bgc_side: ${p.bgc_side}`);
        }
        if (bgc.mobilome.nearest_captain) {
          assert.deepStrictEqual(listed.find((p) => p.gene_id === bgc.mobilome.nearest_captain.gene_id), bgc.mobilome.nearest_captain, 'nearest_captain is one entry of captains');
        }
      }
      const prox = bgc.mobilome.nearest_captain;
      if (prox === null || prox === undefined) continue;
      const where = `${bgc.consolidated_id}.mobilome.nearest_captain`;
      assert.strictEqual(prox.method, 'funsuite-heuristic:captain-proximity', `${where}.method`);
      assert.ok(Number.isInteger(prox.distance_bp) && prox.distance_bp >= 0, `${where}.distance_bp must be >= 0`);
      assert.ok(['overlaps', '3prime', '5prime'].includes(prox.bgc_side), `${where}.bgc_side: ${prox.bgc_side}`);
      assert.strictEqual(prox.contig, bgc.scaffold, `${where} must be on the BGC's own contig`);
      const captain = byGene.get(prox.gene_id);
      assert.ok(captain, `${where}.gene_id must be one of the report's starfish_captains`);
      assert.strictEqual(prox.contig, captain.contig);
      assert.strictEqual(prox.bgc_side === 'overlaps', prox.distance_bp === 0 && bgc.max_start <= captain.end && captain.start <= bgc.max_end);
      // T192: a captain is reported only within the threshold the report records (inclusive).
      const limit = data.metadata?.captain_max_distance_bp;
      if (limit !== undefined && limit !== null) {
        assert.ok(Number.isInteger(limit) && limit >= 0, 'metadata.captain_max_distance_bp must be a whole number of bp, 0 or more');
        assert.ok(prox.distance_bp <= limit, `${where}.distance_bp ${prox.distance_bp} exceeds the report's threshold ${limit}`);
      }
      // T192: the orientation fields, when the report has them (a report written before T192 has none).
      if ('captain_strand' in prox) {
        assert.strictEqual(prox.captain_strand, captain.strand, `${where}.captain_strand is the captain's own strand`);
        assert.ok(['same', 'opposite', 'undetermined'].includes(prox.strand_relation), `${where}.strand_relation: ${prox.strand_relation}`);
        const first = prox.first_gene_id === null ? null : bgc.genes.find((g) => g.locus_tag === prox.first_gene_id);
        if (prox.first_gene_id === null) {
          assert.strictEqual(prox.first_gene_strand, null);
        } else {
          assert.ok(first, `${where}.first_gene_id must be one of the BGC's genes`);
          assert.notStrictEqual(first.locus_tag, prox.gene_id, `${where}: the captain is never its own reference gene`);
          assert.strictEqual(prox.first_gene_strand, [1, -1].includes(first.strand) ? first.strand : null);
        }
        const expected = prox.first_gene_strand === null ? 'undetermined' : prox.first_gene_strand === prox.captain_strand ? 'same' : 'opposite';
        assert.strictEqual(prox.strand_relation, expected, `${where}.strand_relation follows from the two recorded strands only`);
      }
    }
  });

  // T192: the orientation of a candidate captain against the BGC's first gene, and the threshold it was kept
  // under, are hand-synced across models.py, bgc.ts and the data dictionary like the other starfish records
  // (the field-for-field comparison is in the test above). What only this test pins: a record written before
  // T192 loads and is never read as oriented the same, and the report states its threshold on every path.
  it('should keep an older captain record readable and tell it from one whose orientation is undetermined (T192)', () => {
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const etl = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'etl.py'), 'utf-8');
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');

    const klass = models.slice(models.indexOf('class CaptainProximity'), models.indexOf('class MobilomeContext'));
    // the defaults of a record that lacks the fields: nothing is assumed "same"
    assert.match(klass, /captain_strand: Literal\[1, -1\] \| None = None/);
    assert.match(klass, /first_gene_id: str \| None = None/);
    assert.match(klass, /first_gene_strand: Literal\[1, -1\] \| None = None/);
    assert.match(klass, /strand_relation: Literal\["same", "opposite", "undetermined"\] = "undetermined"/);
    // the TypeScript names the four fields optional and the relation's three values
    const proximity = types.slice(types.indexOf('export interface CaptainProximity'), types.indexOf('export interface MobilomeContext'));
    assert.match(proximity, /captain_strand\?: 1 \| -1 \| null;/);
    assert.match(proximity, /first_gene_id\?: string \| null;/);
    assert.match(proximity, /first_gene_strand\?: 1 \| -1 \| null;/);
    assert.match(proximity, /strand_relation\?: 'same' \| 'opposite' \| 'undetermined';/);
    // the discriminator is documented where the reader of the data looks for it
    const section = dictionarySection(dictionary, 'CaptainProximity');
    assert.match(section, /`captain_strand` is `null` only in such a record/);
    assert.match(section, /not recorded/i);

    // the threshold: the report records it whichever path ran, and the dictionary says where
    assert.match(etl, /"captain_max_distance_bp": self\.merger\.captain_max_distance_bp/);
    assert.match(dictionary, /`captain_max_distance_bp`/);
    assert.match(dictionarySection(dictionary, 'JobParameters'), /`captain_max_distance_bp`/);

    // a record written before T192 and one written now, read the way a view must (nothing assumed)
    const before = { gene_id: 'AFUA_1G00100', contig: 'chr1', distance_bp: 0, bgc_side: 'overlaps', method: 'funsuite-heuristic:captain-proximity' };
    const now = { ...before, captain_strand: 1, first_gene_id: null, first_gene_strand: null, strand_relation: 'undetermined' };
    const recorded = (p) => p.captain_strand !== undefined && p.captain_strand !== null;
    assert.strictEqual(recorded(before), false, 'a record without the fields does not record the orientation');
    assert.strictEqual(recorded(now), true, 'a record written now records it, even as undetermined');
    // the same after the backend loaded the old record and wrote it back with its defaults
    const reloaded = { ...before, captain_strand: null, first_gene_id: null, first_gene_strand: null, strand_relation: 'undetermined' };
    assert.strictEqual(recorded(reloaded), false);
  });

  // T195: the TSV, the GFF3 and the GenBank carry the facts a BGC's nearest captain records, under one set of
  // names (models.py `CAPTAIN_EXPORT_FIELDS`). No model field changed, so models.py and bgc.ts stay as they are;
  // what this pins is that the data dictionary documents every name, and that the TSV appends them AFTER the
  // original 17 columns (a reader that takes columns by position must not shift).
  it('should document every export name of the nearest captain and append the TSV columns after the original 17 (T195)', () => {
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const etl = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'etl.py'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const tuple = models.match(/CAPTAIN_EXPORT_FIELDS = \(([^)]*)\)/);
    assert.ok(tuple, 'models.py must define CAPTAIN_EXPORT_FIELDS');
    const names = [...tuple[1].matchAll(/"(\w+)"/g)].map((m) => m[1]);
    assert.deepStrictEqual(names, [
      'nearest_captain',
      'captain_distance_bp',
      'captain_side',
      'captain_strand_relation',
      'captain_first_gene',
    ]);
    const section = dictionarySection(dictionary, 'fungi_bgc_consolidated.tsv');
    for (const name of names) {
      assert.ok(section.includes(`| \`${name}\` |`), `data dictionary 4.C must document ${name}`);
    }
    // the header is the original 17 names, then the captain names: appended, not inserted
    assert.match(etl, /"funbgcs_similar_bgc",\n\s+\*CAPTAIN_EXPORT_FIELDS,\n\s+\]/);
    // a distance and an orientation, never a Starship call (T127)
    assert.doesNotMatch(section, /starship_linked|is_starship_linked/i);
  });

  // T127: no type, document or source of the web carries the five retired element fields, and a report
  // that still holds them (written before T127) needs none of them to be read.
  it('should declare no element field in MobilomeContext and read none of the retired keys anywhere in the web', () => {
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    assert.deepStrictEqual(tsInterfaceFields(types, 'MobilomeContext'), ['nearest_captain', 'captains']);
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const hits = [];
    for (const [where, text] of [
      ['web/src/types/bgc.ts', types],
      ['docs/data_dictionary.md', dictionary],
      ...webSourceFiles(path.join(webDir, 'src')).map((f) => [path.relative(repoRoot, f), fs.readFileSync(f, 'utf-8')]),
    ]) {
      for (const key of RETIRED_MOBILOME_KEYS) {
        if (new RegExp(`\\b${key}\\b`).test(text)) hits.push(`${where} names ${key}`);
      }
    }
    assert.deepStrictEqual(hits, []);
  });

  it('should read a mobilome written before T127 (five constant element keys) and one written now alike', () => {
    const legacy = {
      ...RETIRED_MOBILOME_CONSTANTS,
      nearest_captain: {
        gene_id: 'AFUA_1G00100',
        captain_family: null,
        contig: 'chr1',
        distance_bp: 0,
        bgc_side: 'overlaps',
        method: 'funsuite-heuristic:captain-proximity',
      },
    };
    const { nearest_captain: nearest, ...retired } = legacy;
    assert.deepStrictEqual(Object.keys(retired).sort(), [...RETIRED_MOBILOME_KEYS].sort());
    const current = { nearest_captain: nearest };
    // T632: a mobilome that lists every captain of the contig, with and without a nearest one; and one that records none (`null`/absent)
    const listed = { nearest_captain: null, captains: [{ ...nearest, distance_bp: 14603, bgc_side: '3prime' }, { ...nearest, gene_id: 'AFUA_1G00200', distance_bp: 16811, bgc_side: '3prime' }] };
    for (const [where, mobilome] of [['legacy', legacy], ['current', current], ['no captain', {}], ['null captain', { nearest_captain: null }], ['listed', listed], ['empty list', { nearest_captain: null, captains: [] }], ['null list', { captains: null }]]) {
      assertMobilomeCarriesNoElement(mobilome, where);
      // every reader of the views does exactly this (`bgc.mobilome?.nearest_captain ?? null`)
      const read = mobilome?.nearest_captain ?? null;
      assert.strictEqual(read === null ? null : read.gene_id, where === 'legacy' || where === 'current' ? 'AFUA_1G00100' : null);
    }
  });

  it('should validate taxonomic metadata', { skip: skipReason }, () => {
    const rawContent = fs.readFileSync(samplePath, 'utf-8');
    const data = JSON.parse(rawContent);

    // Shapes that hold for every sample: optional identity fields are strings and the taxonomy is a list of strings.
    for (const key of ['organism', 'strain', 'tax_id']) {
      assert.ok(
        data[key] === null || data[key] === undefined || typeof data[key] === 'string',
        `${key} must be a string or null, got ${typeof data[key]}`
      );
    }
    assert.ok(Array.isArray(data.taxonomy), 'taxonomy must be array');
    assert.ok(data.taxonomy.every((rank) => typeof rank === 'string'), 'taxonomy must hold strings');

    // Identity of one known assembly, keyed on its id (it passes vacuously for any other sample).
    if (data.sample_id === 'GCA_014839625.1') {
      assert.strictEqual(data.organism, 'Penicillium ucsense');
      assert.strictEqual(data.strain, 'S1M29');
      assert.ok(data.taxonomy.includes('Penicillium'), 'Taxonomy must include genus Penicillium');
      assert.strictEqual(data.tax_id, 'taxon:2839758');
    }
  });

  // T261 (decision 34): a gene is what the input file names it. GeneFeature is the same in its three places, holds none of the
  // lists the input's notes used to fill, and the dictionary says that gene and product are identity labels and annotations is
  // CoreFinder's only.
  it('should keep GeneFeature the same in models.py, bgc.ts and the data dictionary, with no annotation of the input file (T261)', () => {
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const fields = pydanticFields(models, 'GeneFeature');
    assert.deepStrictEqual(fields, [
      'locus_tag', 'gene_name', 'product', 'start', 'end', 'strand', 'function', 'is_core', 'is_tailoring',
      'annotations', 'domains', 'origins', 'detector_support', 'annotation', 'gene_prediction_flags',
    ]);
    assert.deepStrictEqual([...tsInterfaceFields(types, 'GeneFeature')].sort(), [...fields].sort(), 'bgc.ts GeneFeature must declare exactly the models.py fields');
    const section = dictionarySection(dictionary, 'GeneFeature');
    const documented = [...section.matchAll(/^\| `(\w+)` \|/gm)].map((m) => m[1]);
    assert.deepStrictEqual([...documented].sort(), [...fields].sort(), 'data dictionary GeneFeature must document exactly the models.py fields');
    for (const field of REMOVED_GENE_FIELDS) {
      assert.ok(!fields.includes(field) && !documented.includes(field), `${field} is no GeneFeature field any more`);
    }
    assert.match(section, /Identity only from the input file/);
    assert.match(section, /\| `product` \| `string \\\| null` \| No \| [^|]*identity label[^|]*never evidence/);
    assert.match(section, /\| `annotations` \| [^\n]*CoreFinder[^\n]*nothing of the input file/);
    // T783: the flags Gene Prediction recorded on the gene, `null` = not recorded (never "no flag"), the key left out of a dump when `null`; the flag words are `GenePredictionGeneFlag`'s
    assert.match(section, /\| `gene_prediction_flags` \| `list\[string\] \\\| null` \| No \| [^\n]*weak_gene_model[^\n]*null[^\n]*not recorded[^\n]*never "no flag"/);
    assert.match(types, /gene_prediction_flags\?: GenePredictionGeneFlag\[\] \| null;/);
  });

  it('should validate the Chemical Structure, Chemical Classification and Bioactivity & Properties schemas on enriched BGCs', { skip: skipReason }, () => {
    const rawContent = fs.readFileSync(samplePath, 'utf-8');
    const data = JSON.parse(rawContent);

    // Filter clusters with structure prediction
    const bgcsWithStruct = data.bgcs.filter((b) => b.structure_prediction);
    assert.ok(bgcsWithStruct.length > 0, 'Must have clusters with a structure_prediction');

    for (const b of bgcsWithStruct) {
      const sp = b.structure_prediction;
      assert.ok(['Tier A', 'Bypassed'].includes(sp.tractability_tier), `Invalid tractability_tier: ${sp.tractability_tier}`);
      assert.ok(typeof sp.status === 'string');
      assert.ok(Array.isArray(sp.predicted_monomer_sequence));

      if (sp.tractability_tier === 'Tier A' && sp.predicted_structure_smiles) {
        assert.ok(typeof sp.predicted_structure_smiles === 'string');
        assert.ok(sp.predicted_structure_smiles.length > 0);
      }

      if (sp.raichu_product_svg_content) {
        assert.ok(sp.raichu_product_svg_content.includes('<svg'), 'SVG content must contain <svg tag');
      }
    }

    // Chemical Classification validation
    const bgcsWithClass = data.bgcs.filter((b) => b.chemical_classification);
    assert.ok(bgcsWithClass.length > 0, 'Must have clusters with a chemical_classification');

    const CLASSYFIRE_FIELDS = ['classyfire_kingdom', 'classyfire_superclass', 'classyfire_class', 'classyfire_subclass'];
    const NPCLASSIFIER_FIELDS = ['npclassifier_pathway', 'npclassifier_superclass', 'npclassifier_class'];

    for (const b of bgcsWithClass) {
      const cc = b.chemical_classification;
      assert.ok(typeof cc.bgc_id === 'string');
      assertCarriedRoute(cc, `${cc.bgc_id}.chemical_classification`);
      if (cc.bgc_mac_probabilities) {
        assert.strictEqual(typeof cc.bgc_mac_probabilities, 'object');
        assert.ok(Object.keys(cc.bgc_mac_probabilities).length > 0);
      }
      if (cc.funsuite_rule_based_class !== null && cc.funsuite_rule_based_class !== undefined) {
        assert.strictEqual(typeof cc.funsuite_rule_based_class, 'string');
      }
      // A taxonomy declared not_computed must not carry any label (no fabricated ClassyFire/NPClassifier output).
      const provenance = cc.metadata && cc.metadata.provenance ? cc.metadata.provenance : {};
      if (provenance.classyfire === 'not_computed') {
        for (const key of CLASSYFIRE_FIELDS) {
          assert.ok(cc[key] === null || cc[key] === undefined, `${cc.bgc_id}.${key} must be null when classyfire is not_computed`);
        }
      }
      if (provenance.npclassifier === 'not_computed') {
        for (const key of NPCLASSIFIER_FIELDS) {
          assert.ok(cc[key] === null || cc[key] === undefined, `${cc.bgc_id}.${key} must be null when npclassifier is not_computed`);
        }
      }
      // A ClassyFire label is only ever the service's own answer: it must come with the verbatim
      // metadata block whose kingdom carries a chemont_id and the classification_version (T39).
      if (typeof provenance.classyfire === 'string' && provenance.classyfire.startsWith('upstream:classyfire@')) {
        const cf = cc.metadata.classyfire;
        assert.ok(cf && typeof cf === 'object', `${cc.bgc_id}: metadata.classyfire must hold the verbatim answer`);
        assert.strictEqual(typeof cf.classification_version, 'string');
        assert.ok(cf.kingdom && /^CHEMONTID:\d{7}$/.test(cf.kingdom.chemont_id), `${cc.bgc_id}: kingdom needs a chemont_id`);
        for (const level of ['superclass', 'class', 'subclass']) {
          const label = cc[`classyfire_${level}`];
          if (label !== null && label !== undefined) {
            assert.strictEqual(cf[level] && cf[level].name, label, `${cc.bgc_id}.classyfire_${level} must match metadata.classyfire.${level}.name`);
            assert.ok(/^CHEMONTID:\d{7}$/.test(cf[level].chemont_id), `${cc.bgc_id}: ${level} needs a chemont_id`);
          }
        }
      }
      // CHAMOIS (T51): a block only when CHAMOIS ran, with its own provenance and only the
      // classes above its threshold; never a fabricated block when declared not_computed.
      if (provenance.chamois === 'not_computed') {
        assert.ok(cc.chamois === null || cc.chamois === undefined, `${cc.bgc_id}.chamois must be null when not_computed`);
      }
      // CHAMOIS is opt-in (T101): a record says whether the run asked for it, and a requested run
      // that gave no block says why. Reports older than T101 carry neither key and must still load.
      const chamoisRequested = cc.metadata ? cc.metadata.chamois_requested : undefined;
      if (chamoisRequested !== undefined) {
        assert.strictEqual(typeof chamoisRequested, 'boolean', `${cc.bgc_id}.metadata.chamois_requested must be a boolean`);
      }
      if (cc.chamois) {
        assert.notStrictEqual(chamoisRequested, false, `${cc.bgc_id}: a CHAMOIS block proves the run asked for it`);
      }
      if (cc.metadata && cc.metadata.chamois_error !== undefined) {
        assert.strictEqual(chamoisRequested, true, `${cc.bgc_id}: chamois_error only exists on a requested run`);
        assert.ok(cc.chamois === null || cc.chamois === undefined, `${cc.bgc_id}: chamois_error and a block are exclusive`);
        assert.strictEqual(typeof cc.metadata.chamois_error, 'string');
      }
      // T141: why a service has no answer for this BGC (`<service>_error`, with an optional HTTP status).
      // Written only when the service gave no answer and the structure was not withheld (that reason is
      // `metadata.withheld`, never repeated); reports older than T141 carry neither key.
      for (const service of ['classyfire', 'npclassifier']) {
        const meta = cc.metadata || {};
        const error = meta[`${service}_error`];
        const status = meta[`${service}_http_status`];
        if (error !== undefined) {
          assert.strictEqual(typeof error, 'string', `${cc.bgc_id}.metadata.${service}_error must be a string`);
          assert.ok(error.trim() !== '', `${cc.bgc_id}.metadata.${service}_error must not be blank`);
          assert.ok(!meta[service], `${cc.bgc_id}: ${service}_error and a ${service} answer are exclusive`);
          assert.ok(
            !(meta.withheld && typeof meta.withheld === 'object' && meta.withheld[service]),
            `${cc.bgc_id}: a withheld ${service} keeps its reason in metadata.withheld, not in ${service}_error`
          );
        }
        if (status !== undefined) {
          assert.ok(error !== undefined, `${cc.bgc_id}: ${service}_http_status only exists beside ${service}_error`);
          assert.ok(Number.isInteger(status), `${cc.bgc_id}.metadata.${service}_http_status must be an integer`);
        }
      }
      if (cc.chamois) {
        assert.match(cc.chamois.method, /^upstream:chamois@\S+$/);
        assert.strictEqual(provenance.chamois, cc.chamois.method);
        assert.ok(Array.isArray(cc.chamois.classes));
        for (const k of cc.chamois.classes) {
          assert.ok(/^CHEMONTID:\d{7}$/.test(k.chemont_id), `${cc.bgc_id}: CHAMOIS class needs a chemont_id`);
          // T770: a class counts at or above the floor the report records (0.9 since 2026-11-08; a report written before holds upstream's 0.5, the classes above it)
          assert.ok(k.probability >= cc.chamois.probability_threshold && k.probability <= 1);
        }
      }
    }

    // Bioactivity & Properties validation
    const bgcsWithBio = data.bgcs.filter((b) => b.bioactivity_properties);
    assert.ok(bgcsWithBio.length > 0, 'Must have clusters with bioactivity_properties');

    const BIOACTIVITY_PROPERTIES_PHYSCHEM_FIELDS = ['logp', 'tpsa', 'hbd', 'hba', 'rotatable_bonds', 'qed', 'lipinski_violations'];
    const BIOACTIVITY_PROPERTIES_SCORE_FIELDS = [
      'antibacterial_score',
      'antifungal_score',
      'cytotoxic_anticancer_score',
      'antiviral_score',
      'immunosuppressive_score',
    ];

    for (const b of bgcsWithBio) {
      const bp = b.bioactivity_properties;
      assertCarriedRoute(bp, `${bp.bgc_id}.bioactivity_properties`);
      // lipinski_violations is nullable since T11 (null = not computed).
      if (bp.lipinski_violations !== null && bp.lipinski_violations !== undefined) {
        assert.strictEqual(typeof bp.lipinski_violations, 'number');
        assert.ok(bp.lipinski_violations >= 0 && bp.lipinski_violations <= 4);
      }

      if (bp.molecular_weight !== null && bp.molecular_weight !== undefined) {
        assert.ok(bp.molecular_weight > 0, 'Molecular weight must be > 0');
      }

      if (bp.qed !== null && bp.qed !== undefined) {
        assert.ok(bp.qed >= 0 && bp.qed <= 1.0, 'QED must be between 0 and 1');
      }

      if (bp.antibacterial_score !== null && bp.antibacterial_score !== undefined) {
        assert.ok(bp.antibacterial_score >= 0 && bp.antibacterial_score <= 1.0);
      }

      // A value declared not_computed must be null (no fabricated physchem/ADMET/bioactivity output).
      const provenance = bp.metadata && bp.metadata.provenance ? bp.metadata.provenance : {};
      for (const key of BIOACTIVITY_PROPERTIES_PHYSCHEM_FIELDS) {
        if (provenance[key] === 'not_computed') {
          assert.ok(bp[key] === null || bp[key] === undefined, `${bp.bgc_id}.${key} must be null when not_computed`);
        }
      }
      if (provenance.molecular_weight === 'not_computed') {
        assert.ok(bp.molecular_weight === null || bp.molecular_weight === undefined, `${bp.bgc_id}.molecular_weight must be null when not_computed`);
      }
      if (provenance.bioactivity_scores === 'not_computed') {
        for (const key of BIOACTIVITY_PROPERTIES_SCORE_FIELDS) {
          assert.ok(bp[key] === null || bp[key] === undefined, `${bp.bgc_id}.${key} must be null when bioactivity_scores is not_computed`);
        }
      }
      if (provenance.predicted_targets === 'not_computed') {
        assert.ok(!bp.predicted_targets || bp.predicted_targets.length === 0, `${bp.bgc_id}.predicted_targets must be empty when not_computed`);
      }
    }
  });

  it('should accept only the documented provenance vocabulary for `method`', () => {
    // Synthetic labels: verification-only, never rendered by the app.
    const valid = [
      'upstream:antiSMASH@8.0.1',
      'upstream:BiG-SCAPE@2.0.0-beta.1',
      'upstream:RAIChU@git:abc123',
      'funsuite-heuristic:consensus-sweep',
      'not_computed',
    ];
    const invalid = ['', 'antiSMASH', 'upstream:antiSMASH', 'upstream:@8.0', 'heuristic:x', 'not computed', 'upstream:a b@1'];
    for (const label of valid) {
      assert.match(label, METHOD_LABEL_PATTERN, `expected valid: ${label}`);
    }
    for (const label of invalid) {
      assert.doesNotMatch(label, METHOD_LABEL_PATTERN, `expected invalid: ${label}`);
    }
  });

  it('should carry a valid `method` label (or none) on every provenance-bearing record', { skip: skipReason }, () => {
    const rawContent = fs.readFileSync(samplePath, 'utf-8');
    const data = JSON.parse(rawContent);

    for (const bgc of data.bgcs) {
      const id = bgc.consolidated_id;
      assertMethodLabel(bgc.method, id);
      for (const ev of bgc.tool_predictions) {
        assertMethodLabel(ev.method, `${id}.tool_predictions[${ev.tool_name}]`);
      }
      for (const gene of bgc.genes) {
        for (const origin of gene.origins ?? []) {
          assertMethodLabel(origin.method, `${id}.genes[${gene.locus_tag}].origins`);
        }
      }
      if (bgc.mibig_top_hit) assertMethodLabel(bgc.mibig_top_hit.method, `${id}.mibig_top_hit`);
      if (bgc.funbgcs_similar_bgc) assertMethodLabel(bgc.funbgcs_similar_bgc.method, `${id}.funbgcs_similar_bgc`);
      if (bgc.structure_prediction) {
        assertMethodLabel(bgc.structure_prediction.method, `${id}.structure_prediction`);
        for (const dom of bgc.structure_prediction.a_domains ?? []) {
          assertMethodLabel(dom.method, `${id}.structure_prediction.a_domains[${dom.domain_id}]`);
        }
      }
      if (bgc.chemical_classification) {
        assertMethodLabel(bgc.chemical_classification.method, `${id}.chemical_classification`);
      }
      if (bgc.bioactivity_properties) {
        assertMethodLabel(bgc.bioactivity_properties.method, `${id}.bioactivity_properties`);
      }
      if (bgc.mobilome && bgc.mobilome.nearest_captain) {
        assertMethodLabel(bgc.mobilome.nearest_captain.method, `${id}.mobilome.nearest_captain`);
      }
    }
    for (const captain of data.starfish_captains ?? []) {
      assertMethodLabel(captain.method, `starfish_captains[${captain.gene_id}]`);
    }
  });

  // T77: the single-genome starfish records are hand-synced across models.py, bgc.ts and the
  // data dictionary; every Pydantic field must be typed in bgc.ts and documented.
  it('should type and document the single-genome starfish records', () => {
    const models = fs.readFileSync(
      path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'),
      'utf-8'
    );
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');

    for (const entity of ['StarfishCaptain', 'CaptainProximity', 'StarshipCaptainCandidate']) {
      const fields = pydanticFields(models, entity);
      assert.ok(fields.length > 0, `no fields found for ${entity} in models.py`);
      assert.deepStrictEqual(
        [...tsInterfaceFields(types, entity)].sort(),
        [...fields].sort(),
        `bgc.ts ${entity} must declare exactly the models.py fields`
      );
      const section = dictionarySection(dictionary, entity);
      for (const field of fields) {
        assert.ok(section.includes(`| \`${field}\` |`), `data dictionary ${entity} must document ${field}`);
      }
    }

    // T628 (board decision 72): the Starship components of Gene Prediction, in the three places of the contract
    for (const entity of ['StarshipComponent', 'StarshipComponentProfile', 'StarshipComponentLesion']) {
      const fields = pydanticFields(models, entity);
      assert.ok(fields.length > 0, `no fields found for ${entity} in models.py`);
      assert.deepStrictEqual([...tsInterfaceFields(types, entity)].sort(), [...fields].sort(), `bgc.ts ${entity} must declare exactly the models.py fields`);
      const section = dictionarySection(dictionary, entity);
      for (const field of fields) {
        assert.ok(section.includes(`| \`${field}\` |`), `data dictionary ${entity} must document ${field}`);
      }
    }
    assert.ok(pydanticFields(models, 'ConsolidatedSampleReport').includes('starship_components'), 'the consolidated report carries Gene Prediction\'s components');
    assert.ok(pydanticFields(models, 'GenePredictionSummary').includes('starship_components'), 'the Gene Prediction summary carries them for the page');

    const mobilomePy = pydanticFields(models, 'MobilomeContext');
    assert.ok(mobilomePy.includes('nearest_captain'), 'MobilomeContext must carry nearest_captain');
    assert.ok(mobilomePy.includes('captains'), 'MobilomeContext must carry captains (T632: every captain of the contig)');
    // T78 removed the TypeScript-only fields no producer emitted (captain_family, tsd_sequence,
    // hgt_confidence, cargo_genes): bgc.ts now declares exactly the models.py fields.
    assert.deepStrictEqual(
      [...tsInterfaceFields(types, 'MobilomeContext')].sort(),
      [...mobilomePy].sort(),
      'bgc.ts MobilomeContext must declare exactly the models.py fields'
    );
    const mobilomeDoc = dictionarySection(dictionary, 'MobilomeContext');
    for (const field of mobilomePy) {
      assert.ok(mobilomeDoc.includes(`| \`${field}\` |`), `data dictionary MobilomeContext must document ${field}`);
    }

    assert.ok(pydanticFields(models, 'ConsolidatedSampleReport').includes('starfish_captains'));
    assert.ok(tsInterfaceFields(types, 'ConsolidatedSampleReport').includes('starfish_captains'));
    assert.match(dictionarySection(dictionary, 'ConsolidatedSampleReport'), /\| `starfish_captains` \|/);
  });

  // T90: the report's top-level fields are the same in models.py, bgc.ts and the data dictionary,
  // so a retired field cannot linger in one of them. `species` is the one TypeScript-only key: a
  // legacy organism alias the loaders still read, which no producer writes.
  it('should type and document exactly the top-level report fields of models.py', () => {
    const models = fs.readFileSync(
      path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'),
      'utf-8'
    );
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');

    const fields = pydanticFields(models, 'ConsolidatedSampleReport');
    assert.ok(fields.includes('bgcs') && fields.includes('starfish_captains'), 'no report fields found in models.py');
    assert.deepStrictEqual(
      tsInterfaceFields(types, 'ConsolidatedSampleReport').filter((field) => field !== 'species').sort(),
      [...fields].sort(),
      'bgc.ts ConsolidatedSampleReport must declare exactly the models.py fields (plus the legacy species alias)'
    );
    const documented = [...dictionarySection(dictionary, 'ConsolidatedSampleReport').matchAll(/^\| `(\w+)` \|/gm)].map(
      (m) => m[1]
    );
    assert.deepStrictEqual(
      [...documented].sort(),
      [...fields].sort(),
      'data dictionary §1 must document exactly the models.py report fields'
    );
  });

  // T134: FunBGCeX's own "Similar BGC" (a FunBGCs-database entry, not a MIBiG hit) is typed and
  // documented in all three places, and ConsolidatedBGC carries it in its own field.
  it('should type and document the FunBGCs entry of a BGC (T134)', () => {
    const models = fs.readFileSync(
      path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'),
      'utf-8'
    );
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');

    const fields = pydanticFields(models, 'FunbgcsSimilarBgc');
    assert.deepStrictEqual(fields, ['accession', 'description', 'similarity', 'method']);
    assert.deepStrictEqual(
      [...tsInterfaceFields(types, 'FunbgcsSimilarBgc')].sort(),
      [...fields].sort(),
      'bgc.ts FunbgcsSimilarBgc must declare exactly the models.py fields'
    );
    const section = dictionarySection(dictionary, 'FunbgcsSimilarBgc');
    for (const field of fields) {
      assert.ok(section.includes(`| \`${field}\` |`), `data dictionary FunbgcsSimilarBgc must document ${field}`);
    }

    assert.ok(pydanticFields(models, 'ConsolidatedBGC').includes('funbgcs_similar_bgc'));
    assert.ok(tsInterfaceFields(types, 'ConsolidatedBGC').includes('funbgcs_similar_bgc'));
    assert.match(types, /\n {2}funbgcs_similar_bgc\?: FunbgcsSimilarBgc \| null;/);
    assert.match(dictionarySection(dictionary, 'ConsolidatedBGC'), /\| `funbgcs_similar_bgc` \|/);
    // The accession pattern is the same in the Python model and the web helper.
    assert.match(models, /FUNBGCS_ACCESSION_PATTERN = re\.compile\(r"\^\(\?:FBGC\|FPROT\)\\d\+\$"\)/);
  });

  // T259: every CASSIS prediction of a BGC's borders, antiSMASH's own (`--cassis`) and cassis.pl's, is one kind of
  // record told apart by its method; it is typed and documented in all three places, ConsolidatedBGC carries it in its
  // own list, and the two method labels are the only ones the model accepts.
  it('should type and document the CASSIS boundary evidence of a BGC (T259)', () => {
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');

    const fields = pydanticFields(models, 'CassisBoundaryEvidence');
    assert.deepStrictEqual(fields, [
      'anchor',
      'start',
      'end',
      'first_gene',
      'last_gene',
      'method',
      'source_tool',
      'source_id',
      'in_antismash_region',
      'metadata',
    ]);
    assert.deepStrictEqual(
      [...tsInterfaceFields(types, 'CassisBoundaryEvidence')].sort(),
      [...fields].sort(),
      'bgc.ts CassisBoundaryEvidence must declare exactly the models.py fields'
    );
    const section = dictionarySection(dictionary, 'CassisBoundaryEvidence');
    for (const field of fields) {
      assert.ok(section.includes(`| \`${field}\` |`), `data dictionary CassisBoundaryEvidence must document ${field}`);
    }
    // The two implementations, by the tool part of their method; the source tools are the parsers' tool names.
    assert.match(models, /\nANTISMASH_CASSIS_TOOL = "antismash-cassis"\n/);
    assert.match(models, /\nCASSIS_PL_TOOL = "cassis"\n/);
    assert.match(models, /source_tool: Literal\["antiSMASH_8", "CASSIS"\]/);
    assert.match(types, /source_tool: 'antiSMASH_8' \| 'CASSIS';/);
    for (const label of ['upstream:antismash-cassis@8.0.4', 'upstream:cassis@aacb854']) {
      assert.match(label, METHOD_LABEL_PATTERN);
      assert.ok(section.includes(`\`${label}\``), `the dictionary must give ${label} as an example`);
    }

    assert.ok(pydanticFields(models, 'ConsolidatedBGC').includes('cassis_boundary_evidence'));
    assert.match(types, /\n {2}cassis_boundary_evidence\?: CassisBoundaryEvidence\[\];/);
    assert.match(dictionarySection(dictionary, 'ConsolidatedBGC'), /\| `cassis_boundary_evidence` \| `list\[CassisBoundaryEvidence\]` \|/);
  });

  // T280: BGC Annotate's exports carry a gene's summary under the same names in the GFF3 and the GenBank, and a BGC's
  // summary in columns appended after the consolidation's 22 (17 + the captain's five): a reader that takes the BGC
  // table's columns by position does not shift. The names and the reader's columns are documented in §8.K.
  it('should document the names of the annotation exports and append the BGC columns after the captain ones (T280)', () => {
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const etl = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'etl.py'), 'utf-8');
    const exporter = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'bgc_annotate', 'export.py'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const section = dictionarySection(dictionary, 'load_annotation_features');
    const gene = models.match(/GENE_ANNOTATION_EXPORT_FIELDS = \(([^)]*)\)/);
    assert.ok(gene, 'models.py must define GENE_ANNOTATION_EXPORT_FIELDS');
    const names = [...gene[1].matchAll(/"(\w+)"/g)].map((m) => m[1]);
    assert.deepStrictEqual(names, ['fs_role', 'fs_class', 'fs_subclass', 'fs_cazy_families', 'fs_level', 'fs_level_independent', 'fs_integrity', 'fs_integrity_kind', 'fs_integrity_source', 'fs_ec', 'fs_ec_support', 'fs_method']);
    for (const name of names) {
      assert.ok(section.includes(`| \`${name}\` |`), `data dictionary 8.K must document ${name}`);
    }
    const columns = exporter.match(/ANNOTATION_FEATURE_COLUMNS: tuple\[str, \.\.\.\] = \(([^)]*)\)/);
    assert.ok(columns, 'export.py must define ANNOTATION_FEATURE_COLUMNS');
    const reader = [...columns[1].matchAll(/"(\w+)"/g)].map((m) => m[1]);
    assert.deepStrictEqual(reader.slice(0, 4), ['sample_id', 'bgc_id', 'locus_tag', 'protein_id']);
    for (const name of reader) {
      assert.ok(section.includes(`| \`${name}\` |`), `data dictionary 8.K must document the reader's column ${name}`);
    }
    // the consolidation's 17 + the captain's five, then the annotation's, and only when the report carries summaries
    // (the core extent's six columns, T443 b, come between: the captain's five, then the core's, then T503's one `mibig_known_cluster`, then the annotation's)
    assert.match(etl, /"funbgcs_similar_bgc",\n\s+\*CAPTAIN_EXPORT_FIELDS,\n\s+\]\n\s+with_core = any\(b\.core is not None for b in report\.bgcs\)\n\s+if with_core:\n\s+headers\.extend\(CORE_EXPORT_FIELDS\)\n\s+with_tier = any\(b\.tier_basis is not None for b in report\.bgcs\)\n\s+if with_tier:\n\s+headers\.extend\(TIER_EXPORT_FIELDS\)\n\s+with_known = any\(hit_known_cluster\(b\.mibig_top_hit\) for b in report\.bgcs\)\n\s+if with_known:\n\s+headers\.append\(KNOWN_CLUSTER_EXPORT_FIELD\)\n\s+if annotated:\n\s+headers\.extend\(BGC_ANNOTATION_EXPORT_FIELDS\)/);
    for (const name of ['annotation_role_<role>', 'annotation_level_<level>', 'annotation_level_independent_<level>', 'annotation_integrity_fraction', 'annotation_unknown_fraction', 'annotation_tailoring_profile', 'annotation_tf_families', 'annotation_tc_families', 'annotation_method']) {
      assert.ok(section.includes(`\`${name}\``), `data dictionary 8.K must name the BGC column ${name}`);
    }
  });

  // T263: the BGC Annotate contract (docs/bgc_annotate.md §2-§5, decisions 31 and 38). The entities that reach the
  // dataset (the evidence row, a gene's and a BGC's summary, their flags and conflicts) are typed in bgc.ts exactly as
  // models.py declares them and documented in the dictionary's §8; the report-level entities (the tool runs, the
  // report itself) are documented but not typed, because the web receives the merged dataset, never the report. The
  // six vocabulary lists are the same in annotation_vocab.yaml, the Literal types of models.py and the unions of
  // bgc.ts, and the dictionary lists every term of the file.
  it('should type and document the BGC Annotate contract and keep its vocabulary in step (T263)', () => {
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const vocab = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'annotation_vocab.yaml'), 'utf-8');

    for (const entity of ['AnnotationEvidence', 'AnnotationFlag', 'AnnotationConflict', 'EcVoteSource', 'EcVote', 'VirulenceAnnotation', 'CharacterizedReference', 'GeneAnnotation', 'MibigAnalogueHit', 'MibigAnalogue', 'BgcStarshipCargo', 'BgcAnnotationSummary']) {
      const fields = pydanticFields(models, entity);
      assert.ok(fields.length > 0, `no fields found for ${entity} in models.py`);
      assert.deepStrictEqual(
        [...tsInterfaceFields(types, entity)].sort(),
        [...fields].sort(),
        `bgc.ts ${entity} must declare exactly the models.py fields`
      );
      const section = dictionarySection(dictionary, entity);
      for (const field of fields) {
        assert.ok(section.includes(`| \`${field}\` |`), `data dictionary ${entity} must document ${field}`);
      }
    }
    for (const entity of ['AnnotationDatabase', 'AnnotationToolRun', 'AnnotationWarning', 'BgcAnnotateReport']) {
      const fields = pydanticFields(models, entity);
      assert.ok(fields.length > 0, `no fields found for ${entity} in models.py`);
      const section = dictionarySection(dictionary, entity);
      for (const field of fields) {
        assert.ok(section.includes(`| \`${field}\` |`), `data dictionary ${entity} must document ${field}`);
      }
      assert.ok(!types.includes(`export interface ${entity} `), `${entity} is the report's, never the dataset's: bgc.ts does not type it`);
    }
    // The evidence row's columns are §3.1's, in their order: bgc_id first (a BGC row), then locus_tag.
    assert.deepStrictEqual(pydanticFields(models, 'AnnotationEvidence').slice(0, 4), ['bgc_id', 'locus_tag', 'protein_id', 'bgc_ids']);

    // The summaries are the `annotation` of a gene and of a BGC in all three places.
    for (const [entity, type] of [['GeneFeature', 'GeneAnnotation'], ['ConsolidatedBGC', 'BgcAnnotationInDataset']]) {
      assert.ok(pydanticFields(models, entity).includes('annotation'), `models.py ${entity} must carry annotation`);
      assert.match(types, new RegExp(`\\n {2}annotation\\?: ${type} \\| null;`), `bgc.ts ${entity}.annotation must be ${type} | null`);
      assert.match(dictionarySection(dictionary, entity), /\| `annotation` \|/, `data dictionary ${entity} must document annotation`);
    }

    // T350 (decision 42): the dataset carries no BGC-level evidence rows. models.py names the fields the merge leaves out, bgc.ts types the
    // dataset's block without them (and lets a dataset written before T350 still hold them), the dictionary says so, and the body of the
    // endpoint that gives one BGC's rows is declared in models.py, typed in bgc.ts and documented in the dictionary.
    const omitted = [...models.match(/BGC_ANNOTATION_NOT_IN_DATASET = frozenset\(\{([^}]*)\}\)/)[1].matchAll(/"(\w+)"/g)].map((m) => m[1]);
    assert.deepStrictEqual(omitted, ['context_rows']);
    for (const name of omitted) assert.ok(pydanticFields(models, 'BgcAnnotationSummary').includes(name), `${name} must be a BgcAnnotationSummary field`);
    assert.ok(
      types.includes(`export type BgcAnnotationInDataset = Omit<BgcAnnotationSummary, ${omitted.map((name) => `'${name}'`).join(' | ')}> & { context_rows?: Record<string, AnnotationEvidence> };`),
      'bgc.ts BgcAnnotationInDataset must be BgcAnnotationSummary without the fields the dataset leaves out',
    );
    assert.match(dictionarySection(dictionary, 'BgcAnnotationSummary'), /\| `context_rows` \|[^\n]*In the report only[^\n]*BGC_ANNOTATION_NOT_IN_DATASET/);
    const bodyFields = pydanticFields(models, 'BgcContextRows');
    assert.deepStrictEqual(bodyFields, ['sample', 'bgc_id', 'count', 'context_rows', 'source']);
    assert.deepStrictEqual([...tsInterfaceFields(types, 'BgcContextRowsResponse')].sort(), [...bodyFields].sort(), 'bgc.ts BgcContextRowsResponse must declare the models.py BgcContextRows fields');
    for (const field of bodyFields) assert.ok(dictionarySection(dictionary, 'BgcContextRows').includes(`| \`${field}\` |`), `data dictionary BgcContextRows must document ${field}`);
    const endpoint = '/api/results/annotation-context';
    const registry = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'server', 'annotation_rows.py'), 'utf-8');
    const client = fs.readFileSync(path.join(webDir, 'src', 'services', 'api.ts'), 'utf-8');
    assert.ok(registry.includes(`"${endpoint}": bgc_context_rows,`), 'the server registers the endpoint');
    assert.ok(client.includes('`${BASE_URL}' + endpoint + '?'), 'the client asks the same path');
    assert.ok(dictionarySection(dictionary, 'BgcContextRows').includes(`GET ${endpoint}`), 'the dictionary names the same path');

    // T352 (decision 42): the second endpoint of the family gives the gene evidence rows behind the summaries of one BGC's genes; its body is
    // declared in models.py, typed in bgc.ts and documented in the dictionary, and the three places name the same path.
    const geneFields = pydanticFields(models, 'BgcGeneEvidenceRows');
    assert.deepStrictEqual(geneFields, ['sample', 'bgc_id', 'count', 'gene_rows', 'tables']);
    assert.deepStrictEqual([...tsInterfaceFields(types, 'BgcGeneEvidenceRowsResponse')].sort(), [...geneFields].sort(), 'bgc.ts BgcGeneEvidenceRowsResponse must declare the models.py BgcGeneEvidenceRows fields');
    for (const field of geneFields) assert.ok(dictionarySection(dictionary, 'BgcGeneEvidenceRows').includes(`| \`${field}\` |`), `data dictionary BgcGeneEvidenceRows must document ${field}`);
    const geneEndpoint = '/api/results/annotation-evidence';
    assert.ok(registry.includes(`"${geneEndpoint}": gene_evidence_rows,`), 'the server registers the gene evidence endpoint');
    assert.ok(client.includes('`${BASE_URL}' + geneEndpoint + '?'), 'the client asks the same path for the gene rows');
    assert.ok(dictionarySection(dictionary, 'BgcGeneEvidenceRows').includes(`GET ${geneEndpoint}`), 'the dictionary names the same gene evidence path');
    assert.ok(types.includes('gene_rows: Record<string, Record<string, AnnotationEvidence>>;'), 'bgc.ts types the rows by gene and by evidence id');

    // T368 (board decision 51): the exports endpoint lists BGC Annotate's annotated TSV, GFF3 and GenBank files; its body is declared in
    // models.py, typed in bgc.ts and documented in the dictionary, and the server, the client and the dictionary name the same path.
    const exportFields = pydanticFields(models, 'AnnotationExports');
    assert.deepStrictEqual(exportFields, ['sample', 'dir', 'files', 'genbank', 'archive']);
    assert.deepStrictEqual([...tsInterfaceFields(types, 'AnnotationExportsResponse')].sort(), [...exportFields].sort(), 'bgc.ts AnnotationExportsResponse must declare the models.py AnnotationExports fields');
    for (const [model, tsName] of [['AnnotationExportFile', 'AnnotationExportFile'], ['AnnotationExportGenbank', 'AnnotationExportGenbank']]) {
      const fields = pydanticFields(models, model);
      assert.deepStrictEqual([...tsInterfaceFields(types, tsName)].sort(), [...fields].sort(), `bgc.ts ${tsName} must declare the models.py ${model} fields`);
      for (const field of fields) assert.ok(dictionarySection(dictionary, 'AnnotationExports').includes(`\`${field}\``), `data dictionary AnnotationExports must document ${model}.${field}`);
    }
    for (const field of exportFields) assert.ok(dictionarySection(dictionary, 'AnnotationExports').includes(`| \`${field}\` |`), `data dictionary AnnotationExports must document ${field}`);
    const exportsEndpoint = '/api/results/annotation-exports';
    const exportsServer = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'server', 'app.py'), 'utf-8');
    assert.ok(exportsServer.includes(`ANNOTATION_EXPORTS_ENDPOINT = "${exportsEndpoint}"`), 'the server names the exports endpoint');
    assert.ok(client.includes('`${BASE_URL}' + exportsEndpoint + '?'), 'the client asks the same path');
    assert.ok(dictionarySection(dictionary, 'AnnotationExports').includes(`GET ${exportsEndpoint}`), 'the dictionary names the same exports path');
    assert.ok(types.includes("kind: 'bgc_table' | 'gff3' | 'gene_table' | 'compound_table';") && /kind: Literal\["bgc_table", "gff3", "gene_table", "compound_table"\]/.test(models), 'the export kinds are the same four words in models.py and bgc.ts');

    // The six vocabulary lists (the integrity kinds since T820), read from the YAML without a parser (the file's layout: a section at column 0, its
    // entries at two spaces), from the Literal types of models.py and from the unions of bgc.ts.
    const vocabEntries = (section) => {
      const lines = vocab.split('\n');
      const start = lines.indexOf(`${section}:`);
      assert.ok(start >= 0, `annotation_vocab.yaml must have a ${section} section`);
      const names = [];
      for (const line of lines.slice(start + 1)) {
        if (/^\S/.test(line)) break;
        const match = line.match(/^ {2}(\w+):/);
        if (match) names.push(match[1]);
      }
      return names;
    };
    const pyLiteral = (name) => {
      const match = models.match(new RegExp(`\\n${name} = Literal\\[([^\\]]*)\\]`));
      assert.ok(match, `models.py must define ${name} as a Literal`);
      return [...match[1].matchAll(/"([^"]+)"/g)].map((m) => m[1]);
    };
    const tsUnion = (name) => {
      const match = types.match(new RegExp(`export type ${name} =([^;]*);`));
      assert.ok(match, `bgc.ts must declare the union ${name}`);
      return [...match[1].matchAll(/'([^']+)'/g)].map((m) => m[1]);
    };
    for (const [section, name] of [
      ['levels', 'EvidenceLevel'],
      ['evidence_classes', 'EvidenceClass'],
      ['roles', 'AnnotationRole'],
      ['integrity', 'IntegrityStatus'],
      ['integrity_kinds', 'IntegrityKind'],
      ['flags', 'AnnotationFlagName'],
    ]) {
      const listed = vocabEntries(section);
      assert.ok(listed.length > 0, `annotation_vocab.yaml ${section} is empty`);
      assert.deepStrictEqual(pyLiteral(name), listed, `models.py ${name} must list annotation_vocab.yaml ${section} in its order`);
      assert.deepStrictEqual(tsUnion(name), listed, `bgc.ts ${name} must list annotation_vocab.yaml ${section} in its order`);
    }

    // T481: the classical-secretion class, its reasons and the GPI proxy's reading are the same words in models.py and bgc.ts, and each is
    // documented in the dictionary's row of the gene field it fills.
    const geneSection = dictionarySection(dictionary, 'GeneAnnotation');
    for (const [name, field] of [
      ['SecretionClass', 'secretion_class'],
      ['SecretionReason', 'secretion_reasons'],
      ['GpiProxyReading', 'gpi_proxy'],
    ]) {
      const words = pyLiteral(name);
      assert.ok(words.length > 0, `models.py ${name} is empty`);
      assert.deepStrictEqual(tsUnion(name), words, `bgc.ts ${name} must list the models.py words in their order`);
      const row = geneSection.split('\n').find((line) => line.startsWith(`| \`${field}\` |`));
      assert.ok(row, `data dictionary GeneAnnotation must document ${field}`);
      for (const word of words) assert.ok(row.includes(`\`${word}\``), `data dictionary GeneAnnotation ${field} must name ${word}`);
    }

    // T686 (policy P19, decision 79): the virulence axis is a block BESIDE the role, every field nullable and the whole block absent from a report written before the card; its words are the
    // same in models.py and bgc.ts and each is named in the dictionary's row of the field it fills; the BGC's Starship cargo position is a block of its own, a position only.
    const virulenceSection = dictionarySection(dictionary, 'VirulenceAnnotation');
    for (const [name, field] of [
      ['VirulenceAssociation', 'association'],
      ['VirulenceEvidenceKind', 'evidence_kinds'],
      ['VirulenceHostTrack', 'host_track'],
    ]) {
      const words = pyLiteral(name);
      assert.ok(words.length > 0, `models.py ${name} is empty`);
      assert.deepStrictEqual(tsUnion(name), words, `bgc.ts ${name} must list the models.py words in their order`);
      const row = virulenceSection.split('\n').find((line) => line.startsWith(`| \`${field}\` |`));
      assert.ok(row, `data dictionary VirulenceAnnotation must document ${field}`);
      if (name !== 'VirulenceHostTrack') for (const word of words) assert.ok(row.includes(`\`${word}\``), `data dictionary VirulenceAnnotation ${field} must name ${word}`);
    }
    assert.deepStrictEqual(tsUnion('StarshipContainment'), pyLiteral('StarshipContainment'), 'bgc.ts StarshipContainment must list the models.py words');
    assert.match(types, /\n {2}virulence\?: VirulenceAnnotation \| null;/, 'bgc.ts GeneAnnotation.virulence is optional and nullable (absent in a report written before T686)');
    assert.match(types, /\n {2}starship_cargo\?: BgcStarshipCargo \| null;/, 'bgc.ts BgcAnnotationSummary.starship_cargo is optional and nullable');
    assert.match(models, /virulence: VirulenceAnnotation \| None = None/, 'models.py GeneAnnotation.virulence defaults to None');
    assert.match(models, /starship_cargo: BgcStarshipCargo \| None = None/, 'models.py BgcAnnotationSummary.starship_cargo defaults to None');
    for (const field of pydanticFields(models, 'VirulenceAnnotation').filter((name) => !['evidence_kinds', 'correlated_evidence_ids', 'evidence_ids', 'summary', 'rule_version', 'method'].includes(name))) {
      assert.match(types, new RegExp(`\\n {2}${field}: [^;\\n]*\\| null;`), `bgc.ts VirulenceAnnotation.${field} is nullable (every field of the block is)`);
    }
    // the exports' names are declared once in models.py and documented in the dictionary: the gene's five (fs_*) and the BGC's three
    const exportNames = [...models.match(/VIRULENCE_GENE_EXPORT_FIELDS = \(([^)]*)\)/)[1].matchAll(/"(\w+)"/g)].map((m) => m[1]);
    assert.deepStrictEqual(exportNames, ['fs_virulence_association', 'fs_virulence_level', 'fs_virulence_evidence_kinds', 'fs_effector_candidate', 'fs_predicted_virulence_role']);
    const exportsSection = dictionarySection(dictionary, 'GeneAnnotation').length > 0 ? dictionary.slice(dictionary.indexOf('### K. Exports and the reader')) : '';
    for (const name of [...exportNames, 'starship_element', 'starship_family', 'starship_containment', 'virulence_association', 'virulence_level', 'virulence_evidence_kinds', 'effector_candidate', 'predicted_virulence_role']) {
      assert.ok(exportsSection.includes(`\`${name}\``), `data dictionary 8.K must name the export ${name}`);
    }

    // T694 (policy P6, decisions 79 and 80): the resistance track is a pair of blocks BESIDE the role (a gene's `self_resistance` and a BGC's `resistance_candidates`), every field nullable and both absent from a
    // report written before the card; the words are the same in models.py and bgc.ts, every field of every model is in the interface of the same name and in the data dictionary, and the curated panel's
    // lifted record (`predicted_target`) is typed field for field.
    for (const [name, field, section] of [
      ['ResistanceStatus', 'status', 'BgcResistanceCandidates'],
      ['TargetPanelStatus', 'target_panel_status', 'SelfResistanceAnnotation'],
      ['TargetEvidenceType', 'evidence_type', 'ResistanceCandidate'],
    ]) {
      const words = pyLiteral(name);
      assert.ok(words.length > 0, `models.py ${name} is empty`);
      assert.deepStrictEqual(tsUnion(name), words, `bgc.ts ${name} must list the models.py words in their order`);
      if (name !== 'TargetEvidenceType') {
        const text = dictionarySection(dictionary, section);
        const row = text.split('\n').find((line) => line.startsWith(`| \`${field}\` |`));
        assert.ok(row, `data dictionary ${section} must document ${field}`);
        for (const word of words) assert.ok(row.includes(`\`${word}\``), `data dictionary ${section} ${field} must name ${word}`);
      }
    }
    for (const model of ['PanelReference', 'PanelCase', 'PanelBasis', 'PanelCaveat', 'PredictedTargetFamily', 'PredictedTarget', 'ResistanceCandidate', 'BgcResistanceCandidates', 'SelfResistanceAnnotation']) {
      assert.deepStrictEqual(tsInterfaceFields(types, model).sort(), pydanticFields(models, model).sort(), `bgc.ts ${model} must have the fields of models.py ${model}`);
    }
    for (const [model, entity] of [['SelfResistanceAnnotation', 'SelfResistanceAnnotation'], ['BgcResistanceCandidates', 'BgcResistanceCandidates'], ['ResistanceCandidate', 'ResistanceCandidate'], ['PredictedTarget', 'PredictedTarget']]) {
      const text = dictionarySection(dictionary, entity);
      for (const field of pydanticFields(models, model)) assert.ok(text.split('\n').some((line) => line.startsWith(`| \`${field}\``) || line.startsWith(`| \`${field}\`,`) || new RegExp(`^\\| [^|]*\`${field}\``).test(line)), `data dictionary ${entity} must document ${field}`);
    }
    {
      const family = dictionarySection(dictionary, 'PredictedTarget');
      for (const field of pydanticFields(models, 'PredictedTargetFamily')) assert.ok(family.includes(`\`${field}\``), `data dictionary PredictedTarget must document the family field ${field}`);
    }
    assert.match(types, /\n {2}self_resistance\?: SelfResistanceAnnotation \| null;/, 'bgc.ts GeneAnnotation.self_resistance is optional and nullable (absent in a report written before T694)');
    assert.match(types, /\n {2}resistance_candidates\?: BgcResistanceCandidates \| null;/, 'bgc.ts BgcAnnotationSummary.resistance_candidates is optional and nullable');
    assert.match(models, /self_resistance: SelfResistanceAnnotation \| None = None/, 'models.py GeneAnnotation.self_resistance defaults to None');
    assert.match(models, /resistance_candidates: BgcResistanceCandidates \| None = None/, 'models.py BgcAnnotationSummary.resistance_candidates defaults to None');
    for (const field of pydanticFields(models, 'SelfResistanceAnnotation').filter((name) => !['evidence_ids', 'summary', 'rule_version', 'method'].includes(name))) {
      assert.match(types, new RegExp(`\\n {2}${field}: [^;\\n]*\\| null;`), `bgc.ts SelfResistanceAnnotation.${field} is nullable (every field of the block is)`);
    }
    {
      // the exports' names are declared once in models.py and documented in the dictionary: the gene's three (fs_*) and the BGC's three
      const exportsOf = (name) => [...models.match(new RegExp(`${name} = \\(([^)]*)\\)`))[1].matchAll(/"(\w+)"/g)].map((m) => m[1]);
      const geneNames = exportsOf('RESISTANCE_GENE_EXPORT_FIELDS');
      const bgcNames = exportsOf('BGC_RESISTANCE_EXPORT_FIELDS');
      assert.deepStrictEqual(geneNames, ['fs_self_resistance_candidate', 'fs_busco_model', 'fs_target_family']);
      assert.deepStrictEqual(bgcNames, ['resistance_candidate_state', 'resistance_candidate_count', 'resistance_candidate_genes']);
      const exportsText = dictionary.slice(dictionary.indexOf('### K. Exports and the reader'));
      for (const name of [...geneNames, ...bgcNames, 'self_resistance_candidate', 'busco_model', 'target_family', 'resistance_candidates']) {
        assert.ok(exportsText.includes(`\`${name}\``), `data dictionary 8.K must name the export ${name}`);
      }
    }

    // T501: `tm_count` is an integer or null in the three places, null is "not assessed" (never zero helices) where the dictionary documents it, and the
    // flag that says why a protein has none is in the models' Literal, the TypeScript union and the dictionary's row of the field
    assert.match(models, /tm_count: int \| None = Field\(default=None, ge=0\)/, 'models.py tm_count is an integer or None');
    assert.match(types, /tm_count: number \| null;/, 'bgc.ts tm_count is a number or null');
    const tmRow = geneSection.split('\n').find((line) => line.startsWith('| `tm_count` |'));
    assert.ok(tmRow, 'data dictionary GeneAnnotation must document tm_count');
    assert.ok(/NOT ASSESSED, never zero/.test(tmRow) && tmRow.includes('`tm_topology_not_assessed`'), 'the dictionary says a null tm_count is not assessed and names its flag');
    assert.ok(pyLiteral('AnnotationFlagName').includes('tm_topology_not_assessed') && tsUnion('AnnotationFlagName').includes('tm_topology_not_assessed'));
    // T522: the flag of a transport role withheld (a class or a reference would give it; the TCDB call or the membrane segment is missing)
    assert.ok(pyLiteral('AnnotationFlagName').includes('transport_role_withheld') && tsUnion('AnnotationFlagName').includes('transport_role_withheld'));
    assert.ok(dictionary.includes('`transport_role_withheld`'), 'the dictionary names the flag');

    // The dictionary's §8 lists every term of the file: the feature types (each in a row of its own), the annotators,
    // the roles, the flags, the integrity values and each evidence class with its ECO id.
    const vocabulary = dictionary.slice(dictionary.indexOf('### J. Vocabulary: `annotation_vocab.yaml`'));
    assert.ok(vocabulary.length > 0 && dictionary.includes('### J. Vocabulary: `annotation_vocab.yaml`'), 'data dictionary §8.J must document the vocabulary');
    const vocabularyText = vocabulary.slice(0, vocabulary.search(/\n---/));
    for (const section of ['feature_types', 'annotators', 'roles', 'flags', 'integrity', 'integrity_kinds', 'levels']) {
      for (const term of vocabEntries(section)) {
        assert.ok(vocabularyText.includes(`\`${term}\``), `data dictionary §8.J must name the ${section} entry ${term}`);
      }
    }
    for (const [, name, eco] of vocab.matchAll(/^ {2}(\w+):\n {4}eco_id: "(ECO:\d{7})"/gm)) {
      assert.match(vocabularyText, new RegExp(`\\| \`${name}\` \\| ${eco} \\|`), `data dictionary §8.J must map ${name} to ${eco}`);
    }
  });

  // T91: the Deep-PK block of the Bioactivity & Properties record is typed and documented in all three places.
  it('should type and document the Deep-PK profile of the Bioactivity & Properties record (T91)', () => {
    const models = fs.readFileSync(
      path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'),
      'utf-8'
    );
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');

    for (const entity of ['DeepPKEndpointPrediction', 'DeepPKProfile', 'BioactivityProperties', 'CuratedCompoundProfile', 'CuratedBioactivityObservation', 'PredictedActivityContradiction', 'CuratedActivityComparison', 'PredictedProfileBenchmark']) {
      const fields = pydanticFields(models, entity);
      assert.ok(fields.length > 0, `no fields found for ${entity} in models.py`);
      assert.deepStrictEqual(
        [...tsInterfaceFields(types, entity)].sort(),
        [...fields].sort(),
        `bgc.ts ${entity} must declare exactly the models.py fields`
      );
      const section = dictionarySection(dictionary, entity);
      for (const field of fields) {
        assert.ok(section.includes(`| \`${field}\` |`), `data dictionary ${entity} must document ${field}`);
      }
    }
    assert.ok(pydanticFields(models, 'BioactivityProperties').includes('deeppk'));
    assert.match(types, /\n {2}deeppk\?: DeepPKProfile \| null;/);
    assert.match(types, /task: 'classification' \| 'regression';/);
  });

  // T51: the CHAMOIS block of the Chemical Classification record is typed and documented in all three places.
  it('should type and document the CHAMOIS prediction of the Chemical Classification record (T51)', () => {
    const models = fs.readFileSync(
      path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'),
      'utf-8'
    );
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');

    for (const entity of ['ChamoisClass', 'ChamoisPrediction', 'ChemicalClassification', 'CuratedCompoundClassification', 'CuratedClassSet', 'PredictedBenchmark']) {
      const fields = pydanticFields(models, entity);
      assert.ok(fields.length > 0, `no fields found for ${entity} in models.py`);
      assert.deepStrictEqual(
        [...tsInterfaceFields(types, entity)].sort(),
        [...fields].sort(),
        `bgc.ts ${entity} must declare exactly the models.py fields`
      );
      const section = dictionarySection(dictionary, entity);
      for (const field of fields) {
        assert.ok(section.includes(`| \`${field}\` |`), `data dictionary ${entity} must document ${field}`);
      }
    }
    assert.ok(pydanticFields(models, 'ChemicalClassification').includes('chamois'));
    assert.match(types, /\n {2}chamois\?: ChamoisPrediction \| null;/);
    assert.match(types, /\n {2}classes: ChamoisClass\[\];/);
  });

  // T113: the partial-structure flag is typed and documented in all three places, on the three records.
  it('should type and document the structure-completeness flag of the Chemical Structure, Chemical Classification and Bioactivity & Properties records (T113)', () => {
    const models = fs.readFileSync(
      path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'),
      'utf-8'
    );
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');

    // TierAStructurePrediction is not compared whole: bgc.ts also declares the SVG contents the server embeds.
    for (const entity of ['StructureCompleteness', 'ChemicalClassification', 'BioactivityProperties']) {
      const fields = pydanticFields(models, entity);
      assert.ok(fields.length > 0, `no fields found for ${entity} in models.py`);
      assert.deepStrictEqual(
        [...tsInterfaceFields(types, entity)].sort(),
        [...fields].sort(),
        `bgc.ts ${entity} must declare exactly the models.py fields`
      );
      const section = dictionarySection(dictionary, entity);
      for (const field of fields) {
        assert.ok(section.includes(`| \`${field}\` |`), `data dictionary ${entity} must document ${field}`);
      }
    }
    assert.ok(tsInterfaceFields(types, 'TierAStructurePrediction').includes('structure_completeness'));
    assert.ok(dictionarySection(dictionary, 'TierAStructurePrediction').includes('| `structure_completeness` |'));
    assert.deepStrictEqual(pydanticFields(models, 'StructureCompleteness'), [
      'status',
      'wildcard_status',
      'wildcard_atoms',
      'reason',
      'unassigned_modules',
      'toolkit',
      'method',
    ]);
    for (const entity of ['TierAStructurePrediction', 'ChemicalClassification', 'BioactivityProperties']) {
      assert.ok(pydanticFields(models, entity).includes('structure_completeness'), `${entity} must carry the flag`);
    }
    assert.match(types, /\n {2}structure_completeness\?: StructureCompleteness \| null;/);
    assert.match(types, /status: 'complete' \| 'partial';/);
    // The flag is FunSuite's own and says so: its provenance label is the one heuristic of the policy.
    assert.match(dictionarySection(dictionary, 'StructureCompleteness'), /funsuite-heuristic:wildcard-atom/);
    // Reading an older report is defined where the flag is, and the withheld reasons are documented.
    assert.match(dictionarySection(dictionary, 'StructureCompleteness'), /Reading an older report/);
    assert.match(dictionarySection(dictionary, 'StructureCompleteness'), /`metadata\.withheld`/);
    // The two TSVs gained their trailing column.
    assert.match(dictionary, /\| `structure_completeness` \| `string` \| `complete` or `partial`/);
  });

  // T204 (T233): the evidence of a locus that holds an iterative PKS core is a list in the free-form `metadata` of the Chemical Structure
  // record (no Pydantic field of TierAStructurePrediction), so it is checked against the model that builds each entry
  // (`IterativePksEvidence`, models.py), the interface bgc.ts types it with, the dictionary section that documents it, and the
  // keys the Chemical Structure step writes (derived from the route evidence since T233) and the web helper reads.
  it('should type and document the iterative-PKS evidence of a Bypassed Chemical Structure record (T204)', () => {
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const producer = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'chemical_structure.py'), 'utf-8');
    const helper = fs.readFileSync(path.join(webDir, 'src', 'utils', 'bypassReason.ts'), 'utf-8');

    const fields = pydanticFields(models, 'IterativePksEvidence');
    assert.deepStrictEqual(fields, ['tool_name', 'original_id', 'raw_class', 'iterative_pks_classes']);
    assert.deepStrictEqual([...tsInterfaceFields(types, 'IterativePksEvidence')].sort(), [...fields].sort(), 'bgc.ts IterativePksEvidence must declare exactly the models.py fields');
    const section = dictionarySection(dictionary, 'IterativePksEvidence');
    for (const field of fields) assert.ok(section.includes(`| \`${field}\` |`), `data dictionary IterativePksEvidence must document ${field}`);
    assert.match(types, /\n {2}iterative_pks_classes: string\[\];/);

    // The keys of the Bypassed record's metadata: written by the gate, documented on the record, read by the helper.
    const metadataOf = producer.match(/    def _bypassed_record\([\s\S]*?\n(?=    def )/)?.[0] ?? '';
    const record = dictionarySection(dictionary, 'TierAStructurePrediction');
    for (const key of ['reason', 'gate_rule', 'iterative_pks_evidence']) {
      assert.ok(metadataOf.includes(`"${key}"`), `The Chemical Structure step must write metadata.${key}`);
      assert.ok(record.includes(`\`${key}\``), `the TierAStructurePrediction section must document metadata.${key}`);
    }
    assert.ok(helper.includes('prediction?.metadata?.iterative_pks_evidence'), 'utils/bypassReason.ts must read metadata.iterative_pks_evidence');
    for (const field of fields) assert.ok(helper.includes(field), `utils/bypassReason.ts must read ${field}`);
    // The entry is built from the model, so a field added to the model reaches the record.
    assert.ok(metadataOf.includes('[entry.model_dump() for entry in iterative]'));
    // FunSuite's reading of the label is declared as such: the route's method (the T204 rule name is kept for the older reports).
    assert.ok(metadataOf.includes('"gate_rule": ROUTE_METHOD'));
    assert.match(fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'structure_routing.py'), 'utf-8'), /ROUTE_METHOD = heuristic_method\("structure-routing"\)/);
    assert.match(section, /funsuite-heuristic:structure-routing/);
    assert.match(section, /funsuite-heuristic:iterative-pks-raw-class/);  // the older reports' form is documented
    assert.ok(!/ITERATIVE_PKS_RULE|iterative-pks-raw-class/.test(producer), 'the retired T204 rule leaves no name in the producer');
    assert.match(section, /Reading an older report/);
  });

  // T227: the per-core routing evidence of a Chemical Structure record is hand-synced across models.py, bgc.ts and the data dictionary (8 new
  // entities and two new fields). Every Pydantic field is typed in bgc.ts and documented, the producer writes `cores` on every
  // record, and nothing in the running web reads them yet (a card of the structure routing does, later).
  it('should type and document the per-core routing evidence and the predictor calls of a Chemical Structure record (T227)', () => {
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const producer = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'chemical_structure.py'), 'utf-8');
    const evidence = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'routing_evidence.py'), 'utf-8');

    for (const entity of [
      'PredictorCall',
      'CoreSourceLabel',
      'CoreDomain',
      'CoreModule',
      'CoreModuleCounts',
      'CoreIntegrityCheck',
      'CoreIntegrity',
      'CoreEvidence',
    ]) {
      const fields = pydanticFields(models, entity);
      assert.ok(fields.length > 0, `no fields found for ${entity} in models.py`);
      assert.deepStrictEqual(
        [...tsInterfaceFields(types, entity)].sort(),
        [...fields].sort(),
        `bgc.ts ${entity} must declare exactly the models.py fields`
      );
      const section = dictionarySection(dictionary, entity);
      for (const field of fields) {
        assert.ok(section.includes(`| \`${field}\` |`), `data dictionary ${entity} must document ${field}`);
      }
    }
    // The two new fields of the existing entities: typed, optional, documented in their own table.
    assert.ok(pydanticFields(models, 'ADomainFeature').includes('predictor_calls'));
    assert.ok(tsInterfaceFields(types, 'ADomainFeature').includes('predictor_calls'));
    assert.ok(dictionarySection(dictionary, 'ADomainFeature').includes('| `predictor_calls` |'));
    assert.ok(pydanticFields(models, 'TierAStructurePrediction').includes('cores'));
    assert.ok(tsInterfaceFields(types, 'TierAStructurePrediction').includes('cores'));
    assert.ok(dictionarySection(dictionary, 'TierAStructurePrediction').includes('| `cores` |'));
    assert.match(types, /\n {2}cores\?: CoreEvidence\[\] \| null;/);
    assert.match(types, /\n {2}predictor_calls\?: PredictorCall\[\];/);
    assert.match(types, /flag: 'passed' \| 'failed' \| 'not_assessed';/);
    // An older report: `cores` defaults to null ("not harvested", never read as "no core") and the dictionary says how it loads.
    assert.match(models, /cores: list\[CoreEvidence\] \| None = None/);
    assert.match(dictionarySection(dictionary, 'CoreEvidence'), /Reading an older report/);
    assert.match(dictionarySection(dictionary, 'PredictorCall'), /Reading an older report/);
    // The values FunSuite reads from the tools' records are FunSuite's, and say so.
    assert.match(evidence, /CORE_EVIDENCE_METHOD = heuristic_method\("core-evidence"\)/);
    assert.match(dictionarySection(dictionary, 'CoreEvidence'), /funsuite-heuristic:core-evidence/);
    // The record is written by the producer on every path (Tier A, RiPP and Bypassed), and the problem stage is documented and labelled.
    assert.strictEqual(producer.match(/\*\*self\._route_fields\(result, evidence\),/g)?.length, 3, 'The Chemical Structure step must set cores (and the route) on the bypassed, partial and assembled records');
    assert.ok(producer.includes('return {"cores": evidence.cores}') && producer.includes('"cores": result.cores,'), 'a record whose route failed still carries the harvested cores');
    assert.ok(producer.includes('chemical_structure_warning("routing-evidence"'));
    assert.ok(dictionarySection(dictionary, 'ChemicalStructureWarning').includes('`routing-evidence`'));
    // The evidence is read by no component: the web types it, and one helper (utils/structureRoute.ts, T231) reads each core's route and
    // reasons to pick the reason that decided the BGC's route, the way Python's `deciding_reason` does.
    const readers = [];
    const walk = (dir) => {
      for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) walk(full);
        else if (/\.tsx?$/.test(entry.name) && entry.name !== 'bgc.ts' && /\b(?:\.cores\b|predictor_calls|source_labels|module_counts)\b/.test(fs.readFileSync(full, 'utf-8')))
          readers.push(path.relative(webDir, full).split(path.sep).join('/'));
      }
    };
    walk(path.join(webDir, 'src'));
    assert.deepStrictEqual(readers, ['src/utils/structureRoute.ts'], 'only the route helper reads the routing evidence (T231)');
  });

  // T243: PARAS / PARASECT is a fourth predictor of `predictor_calls`, opt-in. The two fields a PARAS call adds (`score_kind`,
  // `alternatives`) and their entity are hand-synced across models.py, bgc.ts and the dictionary; they are optional and left out of
  // a call that does not record them (so an older report, and a run without --paras, are written as before); `metadata.paras`,
  // the `paras` warning stage and the job parameter are documented; and the producer's opt-in and rank are where the guide says.
  it('should type and document the PARAS call of predictor_calls, its alternatives and its record (T243)', () => {
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const producer = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'chemical_structure.py'), 'utf-8');

    for (const entity of ['PredictorCall', 'PredictorAlternative']) {
      const fields = pydanticFields(models, entity);
      assert.ok(fields.length > 0, `no fields found for ${entity} in models.py`);
      assert.deepStrictEqual([...tsInterfaceFields(types, entity)].sort(), [...fields].sort(), `bgc.ts ${entity} must declare exactly the models.py fields`);
      const section = dictionarySection(dictionary, entity);
      for (const field of fields) {
        assert.ok(section.includes(`| \`${field}\` |`), `data dictionary ${entity} must document ${field}`);
      }
    }
    // T453: PARAS's `score_kind` is `score_type` on every call; a report between T243 and T453 is read into the new name (no field of the old one)
    assert.ok(pydanticFields(models, 'PredictorCall').includes('score_type') && pydanticFields(models, 'PredictorCall').includes('alternatives'));
    assert.ok(!pydanticFields(models, 'PredictorCall').includes('score_kind'), 'score_kind is read into score_type, not a field any more (T453)');
    // optional on both sides, and left out of the serialised call when unset (a test on the Python side checks the bytes)
    assert.match(types, /\n {2}score_type\?: string \| null;\n {2}implausible_for_taxon\?: boolean \| null;\n {2}alternatives\?: PredictorAlternative\[\];/);
    assert.match(models, /score_type: str \| None = None/);
    assert.match(models, /alternatives: list\[PredictorAlternative\] = Field\(default_factory=list\)/);
    assert.match(models, /@model_serializer\(mode="wrap"\)\n {4}def _leave_out_unset/);
    // T765: how a PARAS call was joined to a domain with no sequence of its own; left out of the serialised call when unset
    assert.ok(pydanticFields(models, 'PredictorCall').includes('join_method'));
    assert.match(types, /\n {2}join_method\?: MethodLabel \| null;\n\}/);
    assert.match(models, /join_method: MethodLabel \| None = None/);
    assert.match(models, /for key in \("score_type", "implausible_for_taxon", "join_method"\):/);
    assert.match(dictionarySection(dictionary, 'PredictorCall'), /`join_method`[^\n]*`funsuite-heuristic:paras-single-a-domain-join`/);
    // T774: MASPR joins a domain with no sequence of its own the same way, with its own label, on the same field
    assert.match(dictionarySection(dictionary, 'PredictorCall'), /`join_method`[^\n]*`funsuite-heuristic:maspr-single-a-domain-join`/);
    assert.match(models, /def _read_score_kind\(cls, data: Any\) -> Any:/);
    assert.match(dictionarySection(dictionary, 'PredictorCall'), /A call written by an earlier version may lack `alternatives`, `score_type`, `implausible_for_taxon` or `join_method`/);
    // what the record and the report say, documented
    const adomain = dictionarySection(dictionary, 'ADomainFeature');
    for (const key of ['paras_domain', 'paras_note', 'chemical_structure_start', 'domain_nr', 'join_method']) assert.ok(adomain.includes(`\`${key}\``), `ADomainFeature metadata must document ${key}`);
    assert.ok(adomain.includes('`maspr_join_method`'), 'ADomainFeature metadata must document maspr_join_method (T774)');
    const report = dictionarySection(dictionary, 'ChemicalStructureReport');
    for (const key of ['paras', 'score_kind', 'rank_rule', 'calls_recorded', 'driver_runs', 'domains_not_joined', 'domains_joined_single_a_domain']) assert.ok(report.includes(`\`${key}\``), `metadata.paras must document ${key}`);
    assert.match(report, /`maspr` \(`\{k, flank, commit, warnings\}`[^|]*`domains_joined_single_a_domain`/, 'metadata.maspr must document domains_joined_single_a_domain (T774)');
    for (const key of ['ranked', 'substrate_selection', 'taxon_reference', 'domains_selected']) assert.ok((adomain + report).includes(`\`${key}\``), `T453 must document ${key}`);
    assert.ok(dictionarySection(dictionary, 'ChemicalStructureWarning').includes('`paras`'));
    assert.ok(dictionarySection(dictionary, 'JobParameters').includes('`paras.requested`'));
    // the producer: the runner is optional (`--no-paras`: no runner, no trace), the call last in predictor_calls, the key absent without it
    assert.match(producer, /paras: ParasRunner \| None = None/);
    assert.match(producer, /rank=max\(\(c\.rank for c in dom\.predictor_calls\), default=0\) \+ 1,/);
    assert.match(producer, /\*\*\(\{"paras": self\._paras\.report_metadata\(predictions\)\} if self\._paras is not None else \{\}\),/);
  });

  // T453 (board decision 56): which of an A domain's calls the structure uses. Three hand-synced additions to ADomainFeature
  // (`substrate_called`, `substrate_drawn`, `selection_basis`), two entities (`SubstrateChoice`, `SubstrateSelectionBasis`) and the
  // call's `score_type` / `implausible_for_taxon`: typed in bgc.ts, documented in the dictionary, optional so that an older report loads,
  // and read by two helpers only (`utils/substrateSelection.ts`, and `utils/structureRoute.ts` for a call's own fields).
  it('should type and document the substrate selection of an A domain: called, drawn, why, and the score type of every call (T453)', () => {
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const selection = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'substrate_selection.py'), 'utf-8');
    const defaults = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'defaults.py'), 'utf-8');

    for (const entity of ['SubstrateChoice', 'SubstrateSelectionBasis', 'ADomainFeature', 'PredictorCall']) {
      const fields = pydanticFields(models, entity);
      assert.ok(fields.length > 0, `no fields found for ${entity} in models.py`);
      assert.deepStrictEqual([...tsInterfaceFields(types, entity)].sort(), [...fields].sort(), `bgc.ts ${entity} must declare exactly the models.py fields`);
      const section = dictionarySection(dictionary, entity);
      for (const field of fields) assert.ok(section.includes(`| \`${field}\` |`), `data dictionary ${entity} must document ${field}`);
    }
    // optional everywhere: an older report (no selection) and an AT domain load, and are written back without the three keys
    assert.match(types, /\n {2}substrate_called\?: SubstrateChoice \| null;\n {2}substrate_drawn\?: SubstrateChoice \| null;\n {2}selection_basis\?: SubstrateSelectionBasis \| null;/);
    assert.match(models, /substrate_called: SubstrateChoice \| None = None/);
    assert.match(models, /def _leave_out_unselected\(self, handler: SerializerFunctionWrapHandler\)/);
    // the rule codes and the warning codes of the producer are the ones the dictionary documents
    const basis = dictionarySection(dictionary, 'SubstrateSelectionBasis');
    for (const code of [...models.matchAll(/^(?:CALLED|DRAWN)_RULE_\w+ = "([\w-]+)"/gm)].map((m) => m[1])) {
      assert.ok(basis.includes(`\`${code}\``), `the dictionary must document the rule code ${code}`);
    }
    for (const code of [...models.matchAll(/^SELECTION_WARNING_\w+ = "([\w-]+)"/gm)].map((m) => m[1])) {
      assert.ok(basis.includes(`\`${code}\``), `the dictionary must document the warning code ${code}`);
    }
    for (const type of ['none', 'match_rank', 'vote_fraction', 'interaction_probability']) {
      assert.ok(models.includes(`"${type}"`) && dictionarySection(dictionary, 'PredictorCall').includes(`\`${type}\``), `score type ${type} is defined and documented`);
    }
    assert.ok(dictionarySection(dictionary, 'ChemicalStructureWarning').includes('`substrate-selection`'));
    for (const key of ['substrate_selection', 'paras_vote_fraction_floor', 'paras_alternatives_kept']) {
      assert.ok(dictionarySection(dictionary, 'JobParameters').includes(`\`${key}\``), `JobParameters must document ${key}`);
    }
    // the rule's numbers live in TOOL_DEFAULTS (a versioned constant of the code), never retyped by the selection
    assert.match(defaults, /"substrate_selection": \{\n {8}"version": "1",\n {8}"order": \["PARAS", "antiSMASH", "Stachelhaus-NN", "MASPR"\],\n {8}"paras_vote_fraction_floor": 0\.60,/);
    const code = selection.replace(/"""[\s\S]*?"""/g, '').replace(/#.*$/gm, '');
    assert.ok(!/\b0\.60?\b|\b0\.05\b/.test(code), 'the selection reads the floor and the alternatives rule from TOOL_DEFAULTS');
    // the web reads the fields through the two helpers
    const readers = [];
    const walk = (dir) => {
      for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) {
          if (entry.name !== 'tests') walk(full);
        } else if (/\.tsx?$/.test(entry.name) && entry.name !== 'bgc.ts' && /\.(?:substrate_called|substrate_drawn|selection_basis|implausible_for_taxon|score_type)\b/.test(fs.readFileSync(full, 'utf-8'))) {
          readers.push(path.relative(webDir, full).split(path.sep).join('/'));
        }
      }
    };
    walk(path.join(webDir, 'src'));
    assert.deepStrictEqual(readers.sort(), ['src/utils/structureRoute.ts', 'src/utils/substrateSelection.ts'], 'only the two Chemical Structure helpers read the selection fields (T453)');
  });

  // T228: the structure route recorded beside the Tractability Gate is hand-synced across models.py, bgc.ts and the data dictionary
  // (3 new entities, route fields on CoreEvidence, TierAStructurePrediction and ChemicalStructureReport). Every Pydantic field is typed and
  // documented, the reason codes the router can write are all documented, the route vocabulary is the same in the three places, an
  // older report still loads (every new field defaults to null / empty), and no running component reads the route yet.
  it('should type and document the structure route recorded beside the Tractability Gate (T228)', () => {
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const producer = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'chemical_structure.py'), 'utf-8');
    const router = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'structure_routing.py'), 'utf-8');
    const mapping = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'routing_mapping.py'), 'utf-8');

    for (const entity of ['RouteReason', 'RouteContribution', 'RoutingProvenance']) {
      const fields = pydanticFields(models, entity);
      assert.ok(fields.length > 0, `no fields found for ${entity} in models.py`);
      assert.deepStrictEqual(
        [...tsInterfaceFields(types, entity)].sort(),
        [...fields].sort(),
        `bgc.ts ${entity} must declare exactly the models.py fields`
      );
      const section = dictionarySection(dictionary, entity);
      for (const field of fields) {
        assert.ok(section.includes(`| \`${field}\` |`), `data dictionary ${entity} must document ${field}`);
      }
    }
    // The route fields added to the existing entities: typed (bgc.ts), documented (their own table) and defaulting to "not routed".
    const added = {
      CoreEvidence: ['canonical_class', 'structure_route', 'route_reasons', 'contributions', 'iterative_risk', 'tailoring_modelled', 'route_method'],
      TierAStructurePrediction: ['structure_route', 'route_reasons', 'mixed_locus', 'tailoring_modelled', 'route_method'],
    };
    for (const [entity, fields] of Object.entries(added)) {
      for (const field of fields) {
        assert.ok(pydanticFields(models, entity).includes(field), `models.py ${entity} must define ${field}`);
        assert.ok(tsInterfaceFields(types, entity).includes(field), `bgc.ts ${entity} must type ${field}`);
        assert.ok(dictionarySection(dictionary, entity).includes(`| \`${field}\` |`), `the dictionary must document ${entity}.${field}`);
      }
    }
    for (const field of ['route_counts', 'routing']) {
      assert.ok(pydanticFields(models, 'ChemicalStructureReport').includes(field), `models.py ChemicalStructureReport must define ${field}`);
      assert.ok(dictionarySection(dictionary, 'ChemicalStructureReport').includes(`| \`${field}\` |`), `the dictionary must document the report's ${field}`);
    }
    // An older report loads: nothing is inferred from a missing route (null / empty defaults, never a made-up route).
    for (const line of [
      /structure_route: StructureRoute \| None = None/,
      /mixed_locus: bool \| None = None/,
      /route_counts: dict\[str, int\] \| None = None/,
      /routing: RoutingProvenance \| None = None/,
      /iterative_risk: Literal\["unknown", "signature"\] \| None = None/,
      /tailoring_modelled: bool = False/,
    ]) {
      assert.match(models, line);
    }
    assert.match(dictionarySection(dictionary, 'CoreEvidence'), /Reading a report written before the routes were computed/);
    // The six routes are the same set in the model, the TypeScript union and the mapping module, in the dictionary's words.
    const routes = ['A_ASSEMBLE', 'A_PARTIAL', 'B_HOMOLOGY', 'B_CLASS', 'REVIEW', 'SKIP'];
    assert.match(models, /StructureRoute = Literal\["A_ASSEMBLE", "A_PARTIAL", "B_HOMOLOGY", "B_CLASS", "REVIEW", "SKIP"\]/);
    assert.match(types, /export type StructureRoute = 'A_ASSEMBLE' \| 'A_PARTIAL' \| 'B_HOMOLOGY' \| 'B_CLASS' \| 'REVIEW' \| 'SKIP';/);
    assert.match(mapping, /ROUTES = \("A_ASSEMBLE", "A_PARTIAL", "B_HOMOLOGY", "B_CLASS", "REVIEW", "SKIP"\)/);
    for (const route of routes) assert.ok(dictionarySection(dictionary, 'TierAStructurePrediction').includes(route) || dictionary.includes(route), route);
    // Every reason code the router names is documented in the dictionary's RouteReason table.
    const reasonSection = dictionarySection(dictionary, 'RouteReason');
    const codeBlock = router.slice(router.indexOf('# --- reason codes'), router.indexOf('#: The classes whose lone core is'));
    const codes = [...codeBlock.matchAll(/^[A-Z][A-Z_]+ = "([a-z_]+)"/gm)].map((m) => m[1]);
    assert.ok(codes.length >= 25, `expected the router's reason codes, found ${codes.length}`);
    for (const code of codes) assert.ok(reasonSection.includes(`\`${code}`), `the dictionary must document the reason code ${code}`);
    // The parameters are constants of the table, recorded in the report; the producer writes the route on the record and the report.
    assert.match(fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'defaults.py'), 'utf-8'), /"structure_routing": \{"min_at_modules": 2, "assembly_cap": 8\}/);
    assert.ok(producer.includes('"structure_route": result.structure_route,'));
    assert.ok(producer.includes('route_counts={route:') && producer.includes('routing=RoutingProvenance('));
    assert.ok(producer.includes('chemical_structure_warning(\n                        "routing-mapping"') || producer.includes('"routing-mapping"'));
    // The route is read through ONE helper (T231): `utils/structureRoute.ts` is the only file whose code reads `structure_route`,
    // `route_reasons` or `mixed_locus` (`frontendGuidelines.test.mjs` scans the syntax tree of every page and component for it);
    // `utils/bypassReason.ts` only names the field in a comment and asks the helper for the route's word (T233, T244).
    const readers = [];
    const walk = (dir) => {
      for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) walk(full);
        else if (/\.tsx?$/.test(entry.name) && entry.name !== 'bgc.ts' && /\b(?:structure_route|route_reasons|mixed_locus|canonical_class|route_counts|iterative_risk)\b/.test(fs.readFileSync(full, 'utf-8')))
          readers.push(path.relative(webDir, full).split(path.sep).join('/'));
      }
    };
    walk(path.join(webDir, 'src'));
    assert.deepStrictEqual(readers, ['src/utils/bypassReason.ts', 'src/utils/structureRoute.ts'], 'the route helper reads the structure route (bypassReason.ts names it in a comment)');
    const helper = fs.readFileSync(path.join(webDir, 'src', 'utils', 'bypassReason.ts'), 'utf-8');
    assert.ok(helper.includes('const route = noEngineRoute(prediction)?.word ?? (routingFailed(prediction) ? ROUTING_FAILED_WORD : null);'), 'the note asks the route helper for the route\'s word, or says the routing failed (T430)');
    assert.ok(!/\.structure_route\b/.test(helper), 'bypassReason.ts never reads the field itself: structureRoute.ts does');
  });

  // T230: Steps 3 and 4 copy the Chemical Structure route; the three fields are hand-synced across models.py, bgc.ts and the data dictionary for both
  // records (the whole-entity comparisons above already require the same field set), the producers write the two TSV columns after the
  // T454 (board decision 56 Q9.2): "complete" says only "no wildcard atom"; what the structure IS is its scope. Both are typed and documented in all three places, on every record that carries them.
  it('should type and document the wildcard status and the structure scope of the records that carry them (T454)', () => {
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const chemicalClassification = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'chemical_classification.py'), 'utf-8');
    const bioactivityProperties = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'bioactivity_properties.py'), 'utf-8');
    // the two word lists, in the three places
    assert.match(models, /WildcardStatus = Literal\["no_wildcards", "has_wildcards"\]/);
    assert.match(models, /StructureScope = Literal\["core_scaffold", "tailored_product"\]/);
    assert.match(types, /export type WildcardStatus = 'no_wildcards' \| 'has_wildcards';/);
    assert.match(types, /export type StructureScope = 'core_scaffold' \| 'tailored_product';/);
    // the wildcard word is the status's twin: typed, optional, documented, and refused when it contradicts the status
    assert.ok(pydanticFields(models, 'StructureCompleteness').includes('wildcard_status'));
    assert.ok(tsInterfaceFields(types, 'StructureCompleteness').includes('wildcard_status'));
    assert.match(types, /wildcard_status\?: WildcardStatus \| null;/);
    assert.match(dictionarySection(dictionary, 'StructureCompleteness'), /\| `wildcard_status` \| `string \\\| null` \| No \|/);
    assert.match(models, /contradicts wildcard_status/);
    // the scope is on the Chemical Structure record (with its method), on its two ranked assemblies, on the two later steps' records and on the two benchmarks: optional, null by default, typed, documented
    for (const entity of ['TierAStructurePrediction', 'StructureAlternative', 'CuratedReassembly', 'ChemicalClassification', 'PredictedBenchmark', 'BioactivityProperties', 'PredictedProfileBenchmark']) {
      assert.ok(pydanticFields(models, entity).includes('structure_scope'), `models.py ${entity}.structure_scope`);
      assert.ok(tsInterfaceFields(types, entity).includes('structure_scope'), `bgc.ts ${entity}.structure_scope`);
      assert.ok(dictionarySection(dictionary, entity).includes('| `structure_scope` |'), `the dictionary documents ${entity}.structure_scope`);
      const body = models.slice(models.indexOf(`\nclass ${entity}(`));
      assert.match(body, /\n {4}structure_scope: StructureScope \| None = None/, `${entity}.structure_scope is null by default (an older report loads)`);
      assert.match(types.slice(types.indexOf(`export interface ${entity} {`)), /structure_scope\?: StructureScope \| null;/);
    }
    assert.ok(pydanticFields(models, 'TierAStructurePrediction').includes('structure_scope_method'));
    assert.ok(tsInterfaceFields(types, 'TierAStructurePrediction').includes('structure_scope_method'));
    assert.ok(dictionarySection(dictionary, 'TierAStructurePrediction').includes('| `structure_scope_method` |'));
    assert.match(dictionary, /funsuite-heuristic:structure-scope/);
    // a Chemical Structure record that holds no SMILES leaves both keys out of its serialised form (its report is byte for byte what it was)
    assert.ok(models.includes('for key in ("structure_scope", "structure_scope_method"):'), 'the record leaves the two keys out when it holds no scope');
    // the two TSVs gained their trailing columns, the dictionary lists them, and the producers write them in that order
    assert.match(dictionary.slice(dictionary.indexOf('### E. Tabular Deliverable: `chemical_classification.tsv`')), /\| `class_disagreement` \| `string` \|[^\n]*\n\| `wildcard_status` \| `string` \|[^\n]*\n\| `structure_scope` \| `string` \|/);
    assert.match(dictionary.slice(dictionary.indexOf('### E. Tabular Deliverable: `bioactivity_predictions.tsv`')), /\| `structure_source` \| `string` \|[^\n]*\n\| `wildcard_status` \| `string` \|[^\n]*\n\| `structure_scope` \| `string` \|/);
    assert.match(chemicalClassification, /"class_disagreement",\s*"wildcard_status",\s*"structure_scope",\s*"structure_gene_scope",\s*\]/);
    assert.match(bioactivityProperties, /"structure_source",\s*"wildcard_status",\s*"structure_scope",\s*"structure_gene_scope",\s*\]/);
  });

  // T470 (board decision 84, option B): Chemical Classification and Bioactivity & Properties carry the genes the SMILES was made from; nothing else about the scope is theirs
  it('should carry the gene scope Chemical Structure read in the two later steps, typed and documented in the three places (T470)', () => {
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const toolScope = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'tool_scope.py'), 'utf-8');
    const common = fs.readFileSync(path.join(repoRoot, 'workflow', 'rules', 'common.smk'), 'utf-8');
    for (const field of ['requested', 'used', 'genes', 'core_rule_version', 'core_status', 'reason']) {
      assert.ok(pydanticFields(models, 'StructureGeneScope').includes(field), `models.py StructureGeneScope.${field}`);
      assert.ok(tsInterfaceFields(types, 'StructureGeneScope').includes(field), `bgc.ts StructureGeneScope.${field}`);
      assert.ok(dictionarySection(dictionary, 'ChemicalClassification').includes(`\`${field}\``), `the dictionary names ${field}`);
    }
    for (const entity of ['ChemicalClassification', 'BioactivityProperties']) {
      assert.ok(pydanticFields(models, entity).includes('structure_gene_scope'), `models.py ${entity}.structure_gene_scope`);
      assert.ok(tsInterfaceFields(types, entity).includes('structure_gene_scope'), `bgc.ts ${entity}.structure_gene_scope`);
      assert.ok(dictionarySection(dictionary, entity).includes('| `structure_gene_scope` |'), `the dictionary documents ${entity}.structure_gene_scope`);
      const body = models.slice(models.indexOf(`\nclass ${entity}(`));
      assert.match(body, /\n {4}structure_gene_scope: StructureGeneScope \| None = None/, `${entity}.structure_gene_scope is null by default (an older report loads)`);
      assert.match(types.slice(types.indexOf(`export interface ${entity} {`)), /structure_gene_scope\?: StructureGeneScope \| null;/);
    }
    assert.match(types, /export interface StructureGeneScope \{\s*requested: GeneScope;\s*used: GeneScope;\s*genes: number;/);
    assert.match(models, /GeneScope = Literal\["core", "envelope"\]/);
    // the two TSVs end with the word and the dictionary lists it; the helper that carries the route carries the scope from the record's metadata
    assert.match(dictionary.slice(dictionary.indexOf('### E. Tabular Deliverable: `chemical_classification.tsv`')), /\| `structure_scope` \| `string` \|[^\n]*\n\| `structure_gene_scope` \| `string` \|/);
    assert.match(dictionary.slice(dictionary.indexOf('### E. Tabular Deliverable: `bioactivity_predictions.tsv`')), /\| `structure_scope` \| `string` \|[^\n]*\n\| `structure_gene_scope` \| `string` \|/);
    assert.match(toolScope, /gene_scope: StructureGeneScope \| None = None/);
    assert.match(toolScope, /metadata\.get\("gene_scope"\)/);
    // carried and never chosen: these steps have no config key for the scope
    assert.ok(/"chemical_classification": \([^)]*\)/.test(common) && !/"chemical_classification": \([^)]*gene_scope/.test(common), 'CONFIG_SECTION_KEYS gives chemical_classification no gene_scope key');
  });

  // columns of earlier versions, and the web reads none of them yet (phase 3).
  it('should type and document the route a Chemical Classification and a Bioactivity & Properties record carry (T230)', () => {
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const chemicalClassification = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'chemical_classification.py'), 'utf-8');
    const bioactivityProperties = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'bioactivity_properties.py'), 'utf-8');
    const fields = ['structure_route', 'structure_source', 'structure_route_reason'];
    for (const entity of ['ChemicalClassification', 'BioactivityProperties']) {
      const python = pydanticFields(models, entity);
      const typescript = tsInterfaceFields(types, entity);
      const section = dictionarySection(dictionary, entity);
      for (const field of fields) {
        assert.ok(python.includes(field), `models.py ${entity} must define ${field}`);
        assert.ok(typescript.includes(field), `bgc.ts ${entity} must declare ${field}`);
        assert.ok(section.includes(`| \`${field}\` |`), `the dictionary must document ${entity}.${field}`);
      }
      // the route, its source and its reason are the Chemical Structure record's types, null in an older report
      const body = models.slice(models.indexOf(`\nclass ${entity}(`));
      assert.match(body, /structure_route: StructureRoute \| None = None/);
      assert.match(body, /structure_source: Literal\["assembled", "none"\] \| None = None/);
      assert.match(body, /structure_route_reason: RouteReason \| None = None/);
      assert.match(types.slice(types.indexOf(`export interface ${entity} {`), types.indexOf('\n}', types.indexOf(`export interface ${entity} {`))), /structure_route\?: StructureRoute \| null;[\s\S]*structure_source\?: 'assembled' \| 'none' \| null;[\s\S]*structure_route_reason\?: RouteReason \| null;/);
    }
    // the compound-level reason is documented with its exact text, and the report counters apart from the partial-structure ones
    for (const entity of ['ChemicalClassification', 'BioactivityProperties']) {
      assert.match(dictionarySection(dictionary, entity), /route <name>: no structure is predicted for this route/);
    }
    for (const [entity, counters] of [['ChemicalClassificationReport', ['route_counts', 'route_withheld']], ['BioactivityPropertiesReport', ['route_counts', 'route_withheld']]]) {
      for (const counter of counters) assert.ok(dictionarySection(dictionary, entity).includes(`\`${counter}\``), `${entity} must document ${counter}`);
    }
    // the TSV columns come after the ones of earlier versions, and the dictionary lists them
    // BGC-MAC's two secondary-opinion columns (decision 55, T455) come after the route and the source, and ClassyFire's match (T462) follows; T603 appends the kcb class, the curated class set and the disagreement
    assert.match(chemicalClassification, /"structure_completeness",\s*"structure_route",\s*"structure_source",\s*"bgc_mac_top_probability",\s*"bgc_mac_role",\s*"classyfire_matched_on",\s*"kcb_cluster_type",\s*"curated_class_set",\s*"class_disagreement",\s*"wildcard_status",\s*"structure_scope",\s*"structure_gene_scope",\s*\]/);
    assert.match(bioactivityProperties, /"structure_completeness",\s*"structure_route",\s*"structure_source",\s*"wildcard_status",\s*"structure_scope",\s*"structure_gene_scope",\s*\]/);
    assert.match(dictionarySection(dictionary, 'ChemicalClassificationReport') + dictionary.slice(dictionary.indexOf('### E. Tabular Deliverable: `chemical_classification.tsv`')), /\| `structure_route` \| `string` \|[^\n]*\n\| `structure_source` \| `string` \|/);
    assert.match(dictionary.slice(dictionary.indexOf('### E. Tabular Deliverable: `bioactivity_predictions.tsv`')), /\| `structure_route` \| `string` \|[^\n]*\n\| `structure_source` \| `string` \|/);
    // no component or helper reads the Chemical Classification / Bioactivity & Properties record's route fields yet (T231 and T236 read the Chemical Structure record's only; the Chemical Classification and Bioactivity & Properties pages say nothing of the route)
    const scan = (dir) => {
      const hits = [];
      for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) { if (entry.name !== 'tests') hits.push(...scan(full)); }
        else if (/\.tsx?$/.test(entry.name) && entry.name !== 'bgc.ts' && /\bstructure_route_reason\b/.test(fs.readFileSync(full, 'utf-8'))) hits.push(full);
      }
      return hits;
    };
    assert.deepStrictEqual(scan(path.join(webDir, 'src')), [], 'no component reads structure_route_reason (the Chemical Classification and Bioactivity & Properties pages do not show the route yet)');
  });

  // T233: `structure_source` and the derived alias are hand-synced across models.py, bgc.ts and the data dictionary; the producer sets the source
  // on every record with the same function, the alias only through `tractability_tier_for`, and an older report keeps what it was stored with.
  it('should type and document structure_source and the derived tractability_tier of a Chemical Structure record (T233)', () => {
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const producer = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'chemical_structure.py'), 'utf-8');
    assert.ok(pydanticFields(models, 'TierAStructurePrediction').includes('structure_source'));
    assert.ok(tsInterfaceFields(types, 'TierAStructurePrediction').includes('structure_source'));
    const record = dictionarySection(dictionary, 'TierAStructurePrediction');
    assert.ok(record.includes('| `structure_source` |'), 'the dictionary must document structure_source');
    // the two values of decision D4 (no homology transfer), null in an older report, in the three places
    assert.match(models, /structure_source: Literal\["assembled", "none"\] \| None = None/);
    assert.match(types, /structure_source\?: 'assembled' \| 'none' \| null;/);
    assert.match(record, /`"assembled"`[\s\S]*`"none"`[\s\S]*`null` in a report written by an earlier version/);
    // every record gets its source from the one function, and the alias only from `tractability_tier_for`
    assert.strictEqual(producer.match(/structure_source=structure_source_for\(/g)?.length, 3, 'The Chemical Structure step must set structure_source on the bypassed, partial and assembled records');
    const aliasAssignments = [...producer.matchAll(/tractability_tier=([^\n,]+)/g)].map((m) => m[1]);
    assert.ok(aliasAssignments.length > 0 && aliasAssignments.every((a) => a.startsWith('tractability_tier_for(')), `tractability_tier is derived in one place: ${aliasAssignments}`);
    // the alias is documented as derived, with its lifetime, and an older report keeps its tier
    assert.match(dictionarySection(dictionary, 'TierAStructurePrediction'), /derived alias of `structure_route`[\s\S]*0\.2\.0/);
    assert.match(types, /derived alias of `structure_route`[^\n]*until 0\.2\.0/);
    // the three status strings keep their spelling for the alias (decision of T233): Python compares them only through TractabilityGate
    for (const status of ['Eligible - Processed', 'Eligible - RiPP Precursor Assembly', 'Bypassed - Non-tractable assembly line']) {
      assert.ok(producer.includes(`"${status}"`), `the status ${status} keeps its spelling`);
      assert.ok(record.includes(status), `the dictionary documents the status ${status}`);
    }
  });

  // T229: what a BGC offers in place of a structure, as two separate objects on the Chemical Structure record, is hand-synced across models.py,
  // bgc.ts and the data dictionary (2 new entities and 2 new fields). Every Pydantic field is typed and documented, an older report
  // loads (both default to []), the invariants the design fixes (an analog hit has no structure, a hint assumes collinearity) are in
  // the model and the TypeScript type, the producer writes both on every record, and no running component reads either yet.
  it('should type and document the analog hit and the hint SMILES of a Chemical Structure record (T229)', () => {
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const producer = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'chemical_structure.py'), 'utf-8');
    const evidence = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'routing_evidence.py'), 'utf-8');
    const router = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'structure_routing.py'), 'utf-8');

    // T245: `svg_content` of a hint is the one field the web server adds (the text of the drawing), never written by the Chemical Structure step
    const serverOnly = { AnalogHit: [], HintSmiles: ['svg_content'] };
    for (const entity of ['AnalogHit', 'HintSmiles']) {
      const fields = pydanticFields(models, entity);
      assert.ok(fields.length > 0, `no fields found for ${entity} in models.py`);
      assert.deepStrictEqual(
        [...tsInterfaceFields(types, entity)].filter((field) => !serverOnly[entity].includes(field)).sort(),
        [...fields].sort(),
        `bgc.ts ${entity} must declare exactly the models.py fields`
      );
      for (const field of serverOnly[entity]) assert.ok(!fields.includes(field) && tsInterfaceFields(types, entity).includes(field), `${field} is the server's, typed in bgc.ts only`);
      const section = dictionarySection(dictionary, entity);
      for (const field of fields) {
        assert.ok(section.includes(`| \`${field}\` |`), `data dictionary ${entity} must document ${field}`);
      }
      assert.match(section, /Reading an older report/);
    }
    // The two fields added to the existing entity: typed, optional, documented in its table, defaulting to "none" (an older report loads).
    for (const field of ['analog_hit', 'hint_smiles']) {
      assert.ok(pydanticFields(models, 'TierAStructurePrediction').includes(field), `models.py TierAStructurePrediction must define ${field}`);
      assert.ok(tsInterfaceFields(types, 'TierAStructurePrediction').includes(field), `bgc.ts must type ${field}`);
      assert.ok(dictionarySection(dictionary, 'TierAStructurePrediction').includes(`| \`${field}\` |`), `the dictionary must document ${field}`);
    }
    assert.match(models, /analog_hit: list\[AnalogHit\] = Field\(default_factory=list\)/);
    assert.match(models, /hint_smiles: list\[HintSmiles\] = Field\(default_factory=list\)/);
    assert.match(types, /\n {2}analog_hit\?: AnalogHit\[\];/);
    assert.match(types, /\n {2}hint_smiles\?: HintSmiles\[\];/);
    // The design's invariants, in the model and in the type: an analog hit never holds a structure, a hint always assumes collinearity.
    assert.match(models, /structure: None = None/);
    assert.match(types, /\n {2}structure: null;/);
    assert.match(models, /collinearity_assumed: Literal\[True\] = True/);
    assert.match(types, /\n {2}collinearity_assumed: true;/);
    assert.match(models, /scope: Literal\["cluster"\] = "cluster"/);
    assert.match(types, /\n {2}scope: 'cluster';/);
    // The vocabularies are the same set in the three places (the sources, the similarity bases, the hint source).
    const sources = { ANALOG_SOURCE_MIBIG: 'mibig_knownclusterblast', ANALOG_SOURCE_FUNBGCS: 'funbgcex_similar_bgc' };
    const bases = { SIMILARITY_BASIS_KCB: 'knownclusterblast_cluster_similarity', SIMILARITY_BASIS_FUNBGCEX: 'funbgcex_similarity_score' };
    for (const [name, value] of Object.entries({ ...sources, ...bases, HINT_SOURCE: 'antismash.modules.nrps_pks.region_predictions' })) {
      assert.ok(models.includes(`${name} = "${value}"`), `models.py must define ${name} = "${value}"`);
      assert.ok(types.includes(`'${value}'`), `bgc.ts must type '${value}'`);
      assert.ok(dictionary.includes(`\`${value}\``), `the dictionary must name \`${value}\``);
    }
    assert.match(models, /source: Literal\["mibig_knownclusterblast", "funbgcex_similar_bgc"\]/);
    assert.match(types, /source: 'mibig_knownclusterblast' \| 'funbgcex_similar_bgc';/);
    assert.match(models, /similarity_basis: Literal\["knownclusterblast_cluster_similarity", "funbgcex_similarity_score"\] \| None = None/);
    // The sources are told apart by the accession, never by the field it was stored in (a report written before T134 keeps a FunBGCs
    // entry in mibig_top_hit), and a hint is read from the JSON with PIKAChU's parse, never from the GenBank or by looking for '*'.
    assert.ok(router.includes('is_funbgcs_accession(hit_accession)'), 'the analog hit must classify by is_funbgcs_accession');
    assert.ok(evidence.includes('toolkit=TOOLKIT_PIKACHU') && evidence.includes('upstream_method("antiSMASH"'));
    assert.ok(evidence.includes('NRPS_PKS_MODULE = "antismash.modules.nrps_pks"') && evidence.includes('"region_predictions"'));
    assert.ok(!/['"]\*['"]\s+in\b|\.count\(\s*['"]\*['"]/.test(evidence), 'routing_evidence.py must not search a SMILES for "*"');
    // The consumers a hint is never offered to are the vocabulary of metadata.withheld, each named in the dictionary.
    const consumers = ['bgc_map', 'npclassifier', 'classyfire', 'molecular_weight', 'admet_ai', 'deeppk'];
    for (const consumer of consumers) assert.ok(dictionarySection(dictionary, 'HintSmiles').includes(`\`${consumer}\``), `the dictionary must name the withheld consumer ${consumer}`);
    for (const name of ['BGC_MAP', 'NPCLASSIFIER', 'CLASSYFIRE', 'MOLECULAR_WEIGHT', 'ADMET_AI', 'DEEPPK']) {
      assert.ok(evidence.includes(`CONSUMER_${name},`), `HINT_WITHHELD_CONSUMERS must name CONSUMER_${name}`);
    }
    // The producer writes both on every record (Bypassed, RiPP and Tier A), from the harvest and from the BGC's own two hit fields.
    assert.strictEqual(producer.match(/\n {12,20}hint_smiles=evidence\.hints,/g)?.length, 3, 'The Chemical Structure step must set hint_smiles on the bypassed, partial and assembled records');
    assert.strictEqual(producer.match(/\n {12,20}analog_hit=analog_hits\(bgc\.mibig_top_hit, bgc\.funbgcs_similar_bgc\),/g)?.length, 3, 'The Chemical Structure step must set analog_hit on the bypassed, partial and assembled records');
    // Neither is read by a component: since T236 the Chemical Structure tab shows them, and one helper (utils/structureRoute.ts) reads the two fields and
    // hands the blocks a view (a hint is shown as text, labelled as antiSMASH's hint and never as predicted).
    const readers = [];
    const walk = (dir) => {
      for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) walk(full);
        else if (/\.tsx?$/.test(entry.name) && entry.name !== 'bgc.ts' && /\b(?:analog_hit|hint_smiles|collinearity_assumed)\b/.test(fs.readFileSync(full, 'utf-8')))
          readers.push(path.relative(webDir, full).split(path.sep).join('/'));
      }
    };
    walk(path.join(webDir, 'src'));
    assert.deepStrictEqual(readers, ['src/utils/structureRoute.ts'], 'only the route helper reads the analog hit and the hint (T236)');
  });

  // T372 (decision 42): FunBGCeX's own RiPP precursor call, carried by a RiPP record whose hunter had no antiSMASH region. Four new entities in the three
  // places (models.py, bgc.ts, the dictionary), the record's field optional and null by default (an older report loads), the producer setting it in the
  // RiPP record only, the reader the one of FunBGCeX's analysis file, and one helper of the web reading it.
  it("should type, document and produce FunBGCeX's own RiPP precursor call (T372)", () => {
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const producer = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'chemical_structure.py'), 'utf-8');
    const reader = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'parsers', 'funbgcex.py'), 'utf-8');
    const evidence = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'routing_evidence.py'), 'utf-8');
    for (const entity of ['FunbgcexRippCall', 'FunbgcexRippPrecursor', 'FunbgcexUstyHomologue', 'FunbgcexHomologue']) {
      const fields = pydanticFields(models, entity);
      assert.ok(fields.length > 0, `no fields found for ${entity} in models.py`);
      assert.deepStrictEqual([...tsInterfaceFields(types, entity)].sort(), [...fields].sort(), `bgc.ts ${entity} must declare exactly the models.py fields`);
      const section = dictionarySection(dictionary, entity);
      for (const field of fields) assert.ok(section.includes(`| \`${field}\` |`), `data dictionary ${entity} must document ${field}`);
    }
    assert.match(dictionarySection(dictionary, 'FunbgcexHomologue'), /Reading an older report: `funbgcex_ripp_calls` is not written and loads as `null`/);
    // the record's field: optional, null by default, typed and documented
    assert.ok(pydanticFields(models, 'TierAStructurePrediction').includes('funbgcex_ripp_calls'));
    assert.match(models, /\n {4}funbgcex_ripp_calls: list\[FunbgcexRippCall\] \| None = None {2}#/);
    assert.match(types, /\n {2}funbgcex_ripp_calls\?: FunbgcexRippCall\[\] \| null;/);
    assert.ok(dictionarySection(dictionary, 'TierAStructurePrediction').includes('| `funbgcex_ripp_calls` |'));
    // every value is FunBGCeX's: the method is an upstream label, a missing value carries its reason
    assert.match(models, /class FunbgcexRippCall\(BaseModel\):[\s\S]*?\n {4}method: MethodLabel\n/);
    for (const entity of ['FunbgcexRippCall', 'FunbgcexRippPrecursor', 'FunbgcexUstyHomologue']) assert.ok(pydanticFields(models, entity).includes('not_recorded'), `${entity} says why a value is null`);
    // the producer: set on the RiPP record (the partial one) and nowhere else, from the routing evidence
    assert.strictEqual(producer.match(/\n {12}funbgcex_ripp_calls=funbgcex_ripp_calls,/g)?.length, 1, 'the Chemical Structure step sets funbgcex_ripp_calls on one record builder');
    const partial = producer.slice(producer.indexOf('    def _partial_record('), producer.indexOf('    def _assembled_record('));
    assert.ok(partial.includes('funbgcex_ripp_calls=funbgcex_ripp_calls,') && partial.includes('funbgcex_ripp_calls = list(evidence.funbgcex_ripp_calls)'), 'the RiPP record carries the evidence\'s calls');
    assert.ok(evidence.includes('call = funbgcex_ripp_call(cluster.original_id, rows, cluster.method or funbgcex_method_label({}))'), 'the routing evidence asks the one reader of the analysis file');
    // the reader: FunBGCeX's own columns and its own UstY test, nothing searched in a sequence
    assert.ok(reader.includes('FUNBGCEX_USTY_PFAM = ("UstYa", "PhomB", "VicY")') && reader.includes('"repeated_sequence": "repeated_sequence"') && reader.includes('"homologue_accession": "known_homologue FBGC or FPROT ID"'));
    assert.doesNotMatch(reader.replace(/"{3}[\s\S]*?"{3}/g, ''), /re\.(?:search|findall|finditer)\([^)]*(?:sequence|repeat)/, 'the reader searches no sequence for a repeat');
    // one reader in the web
    const readers = [];
    const walk = (dir) => {
      for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) walk(full);
        else if (/\.tsx?$/.test(entry.name) && entry.name !== 'bgc.ts' && /\bfunbgcex_ripp_calls\b/.test(fs.readFileSync(full, 'utf-8'))) readers.push(path.relative(webDir, full).split(path.sep).join('/'));
      }
    };
    walk(path.join(webDir, 'src'));
    assert.deepStrictEqual(readers, ['src/utils/funbgcexRippCall.ts'], 'only the helper reads funbgcex_ripp_calls (T372)');
  });

  // T245: antiSMASH's core structure of each hint is drawn by PIKAChU in the Chemical Structure step (decided 2026-10-19), recorded on the hint as a path relative to
  // the results tree with who drew it, embedded by the server as `svg_content`, shown by the hint block only. The three places agree, an older
  // report loads with no drawing, the producer wraps PIKAChU's call and draws nothing itself, and the server reads only a file inside the tree.
  it('should type, document and produce the drawing of an antiSMASH core structure hint (T245)', () => {
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const producer = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'chemical_structure.py'), 'utf-8');
    const drawing = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'structure_drawing.py'), 'utf-8');
    const server = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'server', 'pipeline_runner.py'), 'utf-8');
    // the contract: optional, null by default, so a report written before T245 loads unchanged
    assert.match(models, /\n {4}svg: str \| None = None {2}#/);
    assert.match(models, /\n {4}svg_method: MethodLabel \| None = None {2}#/);
    assert.match(types, /\n {2}svg\?: string \| null;\n {2}svg_method\?: MethodLabel \| null;\n[^\n]*\n {2}svg_content\?: string \| null;\n\}/);
    const section = dictionarySection(dictionary, 'HintSmiles');
    for (const field of ['svg', 'svg_method']) assert.ok(section.includes(`| \`${field}\` |`), `the dictionary documents ${field}`);
    assert.ok(section.includes('`svg_content` is not in the report') && section.includes('merge_step_reports'), 'the dictionary says where svg_content comes from');
    assert.ok(section.includes('In a report written before the drawing existed a hint has no `svg`'), 'the dictionary says how an older report reads');
    assert.ok(dictionary.includes('`hint_svgs_drawn` and `hint_svgs_failed`'), 'the report metadata counts are documented');
    // the producer: PIKAChU's documented call, nothing drawn by FunSuite, the file beside the report, recorded relative to the tree
    assert.ok(drawing.includes('from pikachu.general import read_smiles, svg_from_smiles') && (drawing.match(/svg_from_smiles\(text, str\(target\)\)/g) ?? []).length === 1, 'the wrapper calls svg_from_smiles once');
    assert.doesNotMatch(drawing.replace(/"{3}[\s\S]*?"{3}/g, ''), /Drawer\(|write_svg\(|matplotlib|f"<|'<(?:svg|line|text)\b/, 'the wrapper draws nothing of its own');
    assert.ok(producer.includes('HINT_SVG_DIR_NAME = "hints"') && producer.includes('first_file[hint.smiles].relative_to(tree_root).as_posix()') && producer.includes('tree_root = report_path.parent.parent'), 'the drawing is recorded relative to the results tree');
    assert.ok(producer.includes('svgs[smiles] = draw_smiles_svg(smiles, target)') && producer.includes('first_file[smiles] = target'), 'each distinct SMILES is drawn once and kept for the run (T620: its first file is what later BGCs record)');
    // the server: a relative .svg inside the tree only, added as svg_content and nothing else
    assert.ok(server.includes('def _embed_hint_svgs(') && server.includes('_embed_hint_svgs(record, tree, warnings)') && server.includes('tree = Path(report).parent.parent'));
    // T248: one tree rule for the hint drawings and RAIChU's diagrams (`_svg_inside_tree`: a .svg name that resolves, links followed, to a .svg inside the tree)
    assert.ok(server.includes('Path(relative).is_absolute()') && server.includes('_svg_inside_tree(drawing, tree)'), "the server reads only a drawing inside the sample's tree");
    assert.ok(server.includes('if path.suffix != ".svg":') && server.includes('real = path.resolve()') && server.includes('return real.suffix == ".svg" and real.is_relative_to(tree.resolve())'), 'the one tree rule');
  });

  // T234: the alternative assemblies of an A_ASSEMBLE locus whose predictors disagree (decision D17) are hand-synced across models.py, bgc.ts
  // and the data dictionary (5 new entities, 2 new fields of the record, 2 report counters). Every Pydantic field is typed and documented, an
  // older report loads (the record defaults to [] and null), the invariants (rank from 2, at least two options, the counts that add up) are in
  // the model, the producer reads the cap from TOOL_DEFAULTS (never spells it), no scorer or component reads an alternative, and the word
  // `raichu-alternative` is a documented stage of chemical_structure_warnings.
  it('should type and document the alternative assemblies of a Chemical Structure record (T234)', () => {
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const producer = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'chemical_structure.py'), 'utf-8');
    const search = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'assembly_alternatives.py'), 'utf-8');

    // Each entity: the same fields in models.py and bgc.ts, and each documented. A table row per field where the entity has a section of its own;
    // the two entities documented in a sentence (a domain and a choice) are named field by field in the section that holds them.
    const sections = {
      AlternativesSearch: dictionarySection(dictionary, 'AlternativesSearch'),
      SubstrateOption: dictionarySection(dictionary, 'SubstrateOption'),
      DisagreeingDomain: dictionarySection(dictionary, 'DisagreeingDomain'),
      StructureAlternative: dictionarySection(dictionary, 'StructureAlternative'),
      AlternativeChoice: dictionarySection(dictionary, 'StructureAlternative'),
    };
    for (const entity of Object.keys(sections)) {
      const fields = pydanticFields(models, entity);
      assert.ok(fields.length > 0, `no fields found for ${entity} in models.py`);
      assert.deepStrictEqual([...tsInterfaceFields(types, entity)].sort(), [...fields].sort(), `bgc.ts ${entity} must declare exactly the models.py fields`);
      for (const field of fields) {
        const documented = ['AlternativesSearch', 'SubstrateOption', 'StructureAlternative'].includes(entity)
          ? sections[entity].includes(`| \`${field}\` |`)
          : sections[entity].includes(`\`${field}\``);
        assert.ok(documented, `data dictionary ${entity} must document ${field}`);
      }
    }
    assert.match(sections.AlternativesSearch, /Reading an older report/);

    // The two fields added to the record: typed, optional, documented in its table, defaulting to "none" (an older report loads).
    for (const field of ['structure_alternatives', 'alternatives_search']) {
      assert.ok(pydanticFields(models, 'TierAStructurePrediction').includes(field), `models.py TierAStructurePrediction must define ${field}`);
      assert.ok(tsInterfaceFields(types, 'TierAStructurePrediction').includes(field), `bgc.ts must type ${field}`);
      assert.ok(dictionarySection(dictionary, 'TierAStructurePrediction').includes(`| \`${field}\` |`), `the dictionary must document ${field}`);
    }
    assert.match(models, /structure_alternatives: list\[StructureAlternative\] = Field\(default_factory=list\)/);
    assert.match(models, /alternatives_search: AlternativesSearch \| None = None/);
    assert.match(types, /\n {2}structure_alternatives\?: StructureAlternative\[\];/);
    assert.match(types, /\n {2}alternatives_search\?: AlternativesSearch \| null;/);

    // The invariants the design fixes, in the model and the dictionary: the headline is rank 1 (an alternative ranks from 2), a disagreeing
    // domain offers at least two options, and the counts add up (the headline is the combination that is neither attempted nor not tried).
    assert.match(models, /rank: int = Field\(ge=2\)/);
    assert.match(models, /options: list\[SubstrateOption\] = Field\(min_length=2\)/);
    assert.match(models, /attempted \+ not_tried must equal combinations - 1/);
    assert.match(models, /above the cap no alternative is assembled/);
    assert.ok(sections.StructureAlternative.includes('From 2, contiguous'));
    assert.ok(sections.AlternativesSearch.includes('`combinations` - 1 - `attempted`'));

    // The provenance: the choice of combinations is FunSuite's heuristic, each SMILES is RAIChU's.
    assert.ok(models.includes('ASSEMBLY_ALTERNATIVES_METHOD = heuristic_method("assembly-alternatives")'));
    assert.ok(dictionary.includes('`funsuite-heuristic:assembly-alternatives`') && types.includes('`funsuite-heuristic:assembly-alternatives`'));
    assert.match(sections.StructureAlternative, /`upstream:raichu@<version>`/);

    // The cap is TOOL_DEFAULTS' (8, no option): the producer reads it through RoutingParameters, and neither module spells it.
    assert.ok(producer.includes('RoutingParameters.from_defaults().assembly_cap'), 'the search must read the cap from TOOL_DEFAULTS');
    assert.ok(!/assembly_cap\s*=\s*8\b|\bcap\s*=\s*8\b/.test(producer + search), 'no module may spell the cap');
    assert.ok(sections.AlternativesSearch.includes('`TOOL_DEFAULTS["structure_routing"]["assembly_cap"]`') && sections.AlternativesSearch.includes('no option'));

    // The producer sets both on the assembled record only (a bypassed or partial record has no assembly to vary), and calls the same RAIChU.
    assert.strictEqual(producer.match(/\n {12}structure_alternatives=alternatives,\n {12}alternatives_search=search,/g)?.length, 1, 'The Chemical Structure step must set both on the assembled record only');
    assert.ok(producer.includes('forced_domains=[dom.domain_id for'), 'each alternative is one more call of RaichuRunner.predict_structure');
    assert.ok(!/RaichuRunner\(\)\.predict_structure|class \w*Raichu\w*Alternative/.test(search), 'the choice of combinations is pure: it never calls RAIChU');

    // The consumers an alternative is never offered to are the vocabulary of metadata.withheld, each named in the dictionary and in the code.
    for (const consumer of ['bgc_map', 'npclassifier', 'classyfire', 'molecular_weight', 'admet_ai', 'deeppk']) {
      assert.ok(sections.StructureAlternative.includes(`\`${consumer}\``), `the dictionary must name the withheld consumer ${consumer}`);
    }
    for (const name of ['BGC_MAP', 'NPCLASSIFIER', 'CLASSYFIRE', 'MOLECULAR_WEIGHT', 'ADMET_AI', 'DEEPPK']) {
      assert.ok(search.includes(`CONSUMER_${name},`), `ALTERNATIVE_WITHHELD_CONSUMERS must name CONSUMER_${name}`);
    }

    // The report counts what the search cost, in the free-form metadata the producer writes and the dictionary names; the stage of a failed
    // alternative is a documented chemical_structure_warnings stage.
    for (const key of ['raichu_alternatives_attempted', 'raichu_alternatives_cap_exceeded']) {
      assert.ok(producer.includes(`"${key}"`), `The Chemical Structure step must write metadata.${key}`);
      assert.ok(dictionarySection(dictionary, 'ChemicalStructureReport').includes(`\`${key}\``), `the dictionary must document metadata.${key}`);
    }
    assert.ok(producer.includes('chemical_structure_warning(\n                        "raichu-alternative"') || /chemical_structure_warning\(\s*"raichu-alternative"/.test(producer));
    assert.ok(dictionarySection(dictionary, 'ChemicalStructureWarning').includes('`raichu-alternative`'));

    // No component reads an alternative yet: the web may type them, not show them, until the card that does (an alternative is not the
    // predicted structure, and no running view may present one as it).
    const readers = [];
    const walk = (dir) => {
      for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) walk(full);
        // T802: `utils/predictedStructure.ts` counts the ranked alternatives of a predicted scaffold for the Starship dashboard's card ("2 alternatives"); a count is no alternative drawn as the structure
        else if (/\.tsx?$/.test(entry.name) && entry.name !== 'bgc.ts' && entry.name !== 'predictedStructure.ts' && /\b(?:structure_alternatives|alternatives_search)\b/.test(fs.readFileSync(full, 'utf-8')))
          readers.push(path.relative(webDir, full));
      }
    };
    walk(path.join(webDir, 'src'));
    assert.deepStrictEqual(readers, [], 'no web file reads the alternatives before the card that shows them');
  });

  // T238 (decision D19): two refinements of T234, hand-synced like it. (1) The recorded top-k is added only while the combinations fit the cap:
  // the one new Pydantic field is `DisagreeingDomain.top_k_skipped` (T234's loop above already compares it across the three places; here its
  // default, its type and its meaning are pinned). (2) The headline takes, for an A domain whose top call RAIChU cannot draw, the first call it
  // can: that is written in free-form dictionaries (a module of `raichu_details.modules`, the record's `metadata.first_drawable_calls`, the
  // report's `metadata.raichu_first_drawable_calls`), so the keys are checked against the code that writes them.
  it('should type and document the first drawable call and the top-k that fits the cap (T238)', () => {
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const producer = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'chemical_structure.py'), 'utf-8');
    const search = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'assembly_alternatives.py'), 'utf-8');

    // The top-k skipped: a list of strings defaulting to [] (an older report loads), optional in TypeScript, described in the dictionary.
    assert.match(models, /top_k_skipped: list\[str\] = Field\(default_factory=list\)/);
    assert.match(types, /\n {2}top_k_skipped\?: string\[\];/);
    const domainSection = dictionarySection(dictionary, 'DisagreeingDomain');
    assert.ok(domainSection.includes('`top_k_skipped`') && domainSection.includes('exceeded `cap`') && domainSection.includes('in a report written by an earlier version, which loads with `[]`'));
    assert.ok(dictionarySection(dictionary, 'AlternativesSearch').includes('the predictors\' own calls first'));

    // The rule lives in the pure module and in RaichuRunner.resolve_substrate only: the pure function chooses, the runner applies it.
    assert.match(search, /def first_drawable_call\(/);
    assert.match(search, /def choose_options\(/);
    // T453: the legacy path (a domain with no selection) still asks the one mapping, at the module's position (an acid only opens a line)
    assert.ok(producer.includes('first_drawable_call(domain.predictor_calls, lambda text: cls.map_substrate_at(text, is_starter))'), 'resolve_substrate must use the one mapping');
    assert.ok(!/\bSUBSTRATE_MAP\b/.test(search), 'the pure module must not hold a list of drawable substrates of its own');

    // The method label and the new substrate source: one spelling in the model, the producer, the types and the dictionary.
    assert.ok(models.includes('FIRST_DRAWABLE_CALL_METHOD = heuristic_method("first-drawable-call")'));
    assert.ok(producer.includes('SUBSTRATE_SOURCE_FIRST_DRAWABLE = "chemical-structure-first-drawable-call"'));
    for (const text of [types, dictionary]) {
      assert.ok(text.includes('chemical-structure-first-drawable-call') && text.includes('funsuite-heuristic:first-drawable-call'));
    }

    // Per-module keys the producer writes beside the T115/T44 ones: typed in RaichuModuleProvenance and named in the raichu_details row.
    const moduleFields = tsInterfaceFields(types, 'RaichuModuleProvenance');
    const recordRow = dictionarySection(dictionary, 'TierAStructurePrediction');
    for (const key of ['selection_method', 'selection_rank', 'top_call', 'selection_reason']) {
      assert.ok(moduleFields.includes(key), `bgc.ts RaichuModuleProvenance must type ${key}`);
      assert.ok(producer.includes(`"${key}":`), `resolve_substrate must write ${key}`);
      assert.ok(recordRow.includes(`\`${key}\``), `the dictionary must document the module key ${key}`);
    }

    // The record-level note: the keys the producer writes are the FirstDrawableCall interface's and the dictionary's.
    const noteFields = tsInterfaceFields(types, 'FirstDrawableCall');
    assert.deepStrictEqual([...noteFields].sort(), ['domain_id', 'locus_tag', 'method', 'reason', 'top_call', 'used_call']);
    const noteSource = producer.slice(producer.indexOf('def _first_drawable_calls('), producer.indexOf('def _monomer_sequence('));
    for (const key of noteFields) assert.ok(noteSource.includes(`"${key}":`), `The Chemical Structure step must write first_drawable_calls[].${key}`);
    assert.ok(recordRow.includes('`first_drawable_calls`') && recordRow.includes('`used_call`'));
    assert.match(producer, /"first_drawable_calls": first_drawable/);

    // The report counts the overrides in the free-form metadata the producer writes and the dictionary names.
    assert.ok(producer.includes('"raichu_first_drawable_calls"'));
    assert.ok(dictionarySection(dictionary, 'ChemicalStructureReport').includes('`raichu_first_drawable_calls`'));

    // The monomers follow what RAIChU drew; the domain record keeps the predictors' calls (no code rewrites a domain's headline fields).
    assert.ok(dictionarySection(dictionary, 'TierAStructurePrediction').includes('listed by that call, what RAIChU drew'));
    assert.ok(!/predicted_substrate["']?\s*:\s*chosen\.substrate[\s\S]{0,200}model_copy/.test(producer), 'no domain record may be rewritten with the chosen call');

    // One helper reads the note (T239, `utils/firstDrawableCall.ts`) and hands the components a view of it; `top_k_skipped` is read by no
    // component yet (the web may type it until the card that shows it).
    const readers = [];
    const walk = (dir) => {
      for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) walk(full);
        else if (/\.tsx?$/.test(entry.name) && entry.name !== 'bgc.ts' && /\b(?:first_drawable_calls|FirstDrawableCall|top_k_skipped)\b/.test(fs.readFileSync(full, 'utf-8')))
          readers.push(path.relative(webDir, full).split(path.sep).join('/'));
      }
    };
    walk(path.join(webDir, 'src'));
    assert.deepStrictEqual(readers, ['src/utils/firstDrawableCall.ts'], 'only the first-drawable-call helper reads the note (T239)');
  });

  // T115: the problems the Chemical Structure step records live in free-form metadata dictionaries (no Pydantic field), so
  // the three places are checked against the code that writes them: stages, keys and raichu_details keys.
  it('should type and document the Chemical Structure problems recorded in metadata (T115)', () => {
    const chemicalStructure = fs.readFileSync(
      path.join(repoRoot, 'src', 'funsuite_bgc_np', 'chemical_structure.py'),
      'utf-8'
    );
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const labels = fs.readFileSync(path.join(webDir, 'src', 'utils', 'chemicalStructureProblems.ts'), 'utf-8');

    // The entry's keys are the ones chemical_structure_warning() returns.
    const entry = chemicalStructure.match(/return \{"stage": stage, "bgc_id": bgc_id, "file": file, "message": message\}/);
    assert.ok(entry, 'chemical_structure_warning() must return {stage, bgc_id, file, message}');
    assert.deepStrictEqual([...tsInterfaceFields(types, 'ChemicalStructureWarning')].sort(), ['bgc_id', 'file', 'message', 'stage']);
    const section = dictionarySection(dictionary, 'ChemicalStructureWarning');
    for (const field of ['stage', 'bgc_id', 'file', 'message']) {
      assert.ok(section.includes(`| \`${field}\` |`), `the dictionary must document ${field}`);
    }
    // Every stage the code records is documented and has a label in the web view.
    const stages = [...new Set([...chemicalStructure.matchAll(/chemical_structure_warning\(\s*"([a-z-]+)"/g)].map((m) => m[1]))].sort();
    assert.deepStrictEqual(stages, [
      'antismash-dir',
      'antismash-gbk',
      'antismash-json',
      'paras',
      'raichu-alternative',
      'raichu-cyclic',
      'raichu-region',
      'raichu-structure',
      'raichu-svg',
      'region-domains',
      'ripp-hunter',
      'routing',
      'routing-evidence',
      'routing-mapping',
      'substrate-selection',
    ]);
    // `ripp-structure` and `ripp-svg` belonged to the RAIChU peptide the Chemical Structure step stopped assembling (T233): no new record carries them, the
    // dictionary and the web still know them for the reports written before.
    for (const retired of ['ripp-structure', 'ripp-svg']) {
      assert.ok(section.includes(`\`${retired}\``), `the dictionary still documents the stage ${retired} of older reports`);
      assert.match(labels, new RegExp(`'${retired}': '`));
      assert.ok(!chemicalStructure.includes(`"${retired}"`), `The Chemical Structure step no longer records ${retired}`);
    }
    for (const stage of stages) {
      assert.ok(section.includes(`\`${stage}\``), `the dictionary must document the stage ${stage}`);
      assert.match(labels, new RegExp(`'${stage}': '`), `the web view must label the stage ${stage}`);
    }
    // raichu_details keys the views read, and the report/BGC metadata keys, are in the dictionary.
    const raichuRow = dictionary.split('\n').find((line) => line.startsWith('| `raichu_details` |')) ?? '';
    for (const key of ['error', 'svg_error', 'cyclic_products_failed', 'region_parse_error']) {
      assert.ok(raichuRow.includes(`\`${key}\``), `raichu_details.${key} must be documented`);
      assert.match(types, new RegExp(`\\n {4}${key}\\?: `), `bgc.ts raichu_details must type ${key}`);
    }
    const reportSection = dictionarySection(dictionary, 'ChemicalStructureReport');
    for (const key of ['raichu_structures_failed', 'chemical_structure_warnings', 'chemical_structure_warnings_by_stage']) {
      assert.ok(reportSection.includes(`\`${key}\``), `the report metadata must document ${key}`);
    }
    assert.ok(dictionarySection(dictionary, 'TierAStructurePrediction').includes('`chemical_structure_warnings`'));
  });

  // T203: the Chemical Structure tab words its cells from free-form keys of `raichu_details` and `metadata` (no Pydantic field), so the keys it
  // reads are checked against the three places: typed in bgc.ts, documented in the dictionary, written by the producer.
  it('should type, document and find in the producer the free-form keys the Chemical Structure tab reads for its cells (T203)', () => {
    const chemicalStructure = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'chemical_structure.py'), 'utf-8');
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const reader = fs.readFileSync(path.join(webDir, 'src', 'utils', 'chemicalStructureRecord.ts'), 'utf-8');
    const raichuRow = dictionary.split('\n').find((line) => line.startsWith('| `raichu_details` |')) ?? '';
    // `is_cyclic` is written by the standalone RiPP command and by Chemical Structure reports written before T233 (the page reads it for those); the Chemical Structure step
    // no longer writes it, because RAIChU does not run for a RiPP.
    const ripp = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'ripp.py'), 'utf-8');
    for (const key of ['source_mode', 'cyclisation_type', 'is_cyclic']) {
      assert.ok(raichuRow.includes(`\`${key}\``), `raichu_details.${key} must be documented`);
      assert.match(types, new RegExp(`\\n {4}${key}\\?: `), `bgc.ts raichu_details must type ${key}`);
      assert.ok(reader.includes(`details?.${key}`), `utils/chemicalStructureRecord.ts must read raichu_details.${key}`);
      assert.ok((key === 'is_cyclic' ? ripp : chemicalStructure).includes(`"${key}"`), `the producer must write raichu_details.${key}`);
    }
    assert.ok(!chemicalStructure.includes('"is_cyclic"'), 'The Chemical Structure step no longer claims is_cyclic: it is a field of RAIChU, which does not run for a RiPP');
    const prediction = dictionarySection(dictionary, 'TierAStructurePrediction');
    for (const key of ['tools_executed', 'engine', 'ripp_hunter_method']) {
      assert.ok(prediction.includes(`\`${key}\``), `metadata.${key} must be documented`);
      assert.ok(reader.includes(`metadata?.${key}`), `utils/chemicalStructureRecord.ts must read metadata.${key}`);
      assert.ok(chemicalStructure.includes(`"${key}":`), `the producer must write metadata.${key}`);
    }
  });

  // T150: the numbers of ADomainFeature.start/end are scaffold coordinates in all three places. The coordinate
  // system is not a field, so the check is on the words each place uses.
  it('should declare ADomainFeature start/end as scaffold coordinates in models.py, bgc.ts and the dictionary (T150)', () => {
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const modelLines = models.split('\n').filter((line) => /^ {4}(start|end): int = 0 {2}#/.test(line));
    assert.strictEqual(modelLines.length, 2, 'ADomainFeature in models.py must comment start and end');
    assert.match(modelLines[0], /on the scaffold \(T150\)/);
    const typeBody = types.slice(types.indexOf('export interface ADomainFeature {'), types.indexOf('\n}', types.indexOf('export interface ADomainFeature {')));
    assert.match(typeBody, /start: number; \/\/ 1-based inclusive, on the scaffold \(T150\)/);
    const section = dictionarySection(dictionary, 'ADomainFeature');
    for (const field of ['start', 'end']) {
      const row = section.split('\n').find((line) => line.startsWith(`| \`${field}\` |`)) ?? '';
      assert.match(row, /on the scaffold/, `the dictionary row of ${field} must name the coordinate system`);
    }
    const dictionaryStart = section.split('\n').find((line) => line.startsWith('| `start` |')) ?? '';
    assert.match(dictionaryStart, /a report written by an earlier version may hold region-relative numbers/);
  });

  // T183: ADomainFeature.strand is 1, -1 or 0 ("not recorded") in all three places, and its default is 0: the model
  // used to give a record that carries no strand `1`, a forward strand nobody read. The default is not a field name,
  // so the check is on the words each place uses (as for start/end above).
  it('should declare ADomainFeature.strand as 0 = not recorded, never forward, in models.py, bgc.ts and the dictionary (T183)', () => {
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const classBody = models.slice(models.indexOf('class ADomainFeature(BaseModel):'), models.indexOf('class StructureCompleteness('));
    const modelLine = classBody.split('\n').find((line) => /^ {4}strand: int/.test(line)) ?? '';
    assert.match(modelLine, /^ {4}strand: int = 0 {2}# 1 or -1; 0 = not recorded \(T176, T183\)/, 'the model default of ADomainFeature.strand must be 0');
    const typeBody = types.slice(types.indexOf('export interface ADomainFeature {'), types.indexOf('\n}', types.indexOf('export interface ADomainFeature {')));
    assert.match(typeBody, /strand: number; \/\/ 1 or -1; 0 = not recorded \(T176, T183\)/);
    const section = dictionarySection(dictionary, 'ADomainFeature');
    const row = section.split('\n').find((line) => line.startsWith('| `strand` |')) ?? '';
    assert.match(row, /`0` is \*\*not recorded\*\*/);
    assert.match(row, /never read as forward/);
    assert.match(row, /The model's default is `0`/);
  });

  // T141: two recorded reasons that used to stop at the report. `metadata.tool_runs` and the per-BGC
  // `classyfire_error` / `npclassifier_error` live in free-form metadata dictionaries (no Pydantic field), so
  // the three places are checked against the code that writes them, as T115 does for the Chemical Structure problems.
  it('should type and document the per-tool run record and the per-BGC service reasons (T141)', () => {
    const models = fs.readFileSync(
      path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'),
      'utf-8'
    );
    const etl = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'etl.py'), 'utf-8');
    const chemicalClassification = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'chemical_classification.py'), 'utf-8');
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');

    // metadata.tool_runs: written by the consolidation, described by the model, typed, documented.
    assert.match(etl, /"total_raw_predictions": len\(candidates\),\s*"tool_runs": tool_runs,/);
    assert.match(models, /``metadata\["tool_runs"\]`` \(T141\)/);
    assert.ok(models.includes('{<tool name>: {"predictions": <int>, "notes": [<str>, ...]}}'), 'models.py must state the tool_runs shape');
    assert.deepStrictEqual([...tsInterfaceFields(types, 'ToolRun')].sort(), ['notes', 'predictions']);
    assert.match(types, /tool_runs\?: Record<string, ToolRun> \| null/);
    const section = dictionarySection(dictionary, 'ToolRun');
    for (const field of ['predictions', 'notes']) {
      assert.ok(section.includes(`| \`${field}\` |`), `data dictionary ToolRun must document ${field}`);
    }
    assert.match(section, /A report written by an earlier version has no `tool_runs` at all/);
    assert.match(section, /free-form/);
    const metadataRow = dictionary.split('\n').find((line) => line.startsWith('| `metadata` | `dict[string, any]` | No | Additional pipeline provenance')) ?? '';
    assert.ok(metadataRow.includes('`tool_runs`'), 'the report metadata row must name tool_runs');
    // tools_detected no longer claims to list the tools that contributed predictions.
    const toolsRow = dictionary.split('\n').find((line) => line.startsWith('| `tools_detected` |')) ?? '';
    assert.match(toolsRow, /ran and predicted nothing/);
    assert.ok(!/List of BGC Mining tools contributing predictions/.test(toolsRow));
    assert.match(types, /A tool that ran and predicted nothing is listed/);

    // The per-BGC reasons: the keys the Chemical Classification step writes, in the three places, with the same three names (T191:
    // NP-Classifier runs locally, so it has no HTTP status; an older report that carries one still loads).
    for (const key of ['classyfire_error', 'npclassifier_error', 'classyfire_http_status']) {
      assert.ok(models.includes(key), `models.py must name ${key}`);
    }
    assert.ok(!chemicalClassification.includes('npclassifier_http_status'), 'The Chemical Classification step writes no npclassifier_http_status since T191');
    assert.match(chemicalClassification, /meta\[f"\{service\}_error"\] = error/);
    assert.match(chemicalClassification, /meta\[f"\{service\}_http_status"\] = status/);
    assert.match(models, /``metadata\["classyfire_error"\]`` \/ ``metadata\["npclassifier_error"\]`` \(T141\)/);
    assert.match(types, /`metadata\.classyfire_error` \/ `metadata\.npclassifier_error` \(T141\)/);
    const classification = dictionarySection(dictionary, 'ChemicalClassification');
    for (const key of ['classyfire_error', 'npclassifier_error', 'classyfire_http_status']) {
      assert.ok(classification.includes(`\`${key}\``), `data dictionary ChemicalClassification must document ${key}`);
    }
    assert.ok(classification.includes('an older report may still carry `npclassifier_http_status`'), 'the section must say an older report may carry the retired status');
    assert.match(dictionary, /a report written by an earlier version has none, and loads and renders as before/);
    // T429: BGC-MAC and ADMET-AI say why a record has none of their values in the same way (the producer writes the key, the three places name it).
    assert.match(chemicalClassification, /meta\["bgc_mac_error"\] = bgc_mac_error/);
    // T455: BGC-MAC is opt-in, so the record says whether it was requested and the error is written only for a run that asked for it
    assert.match(chemicalClassification, /BGC_MAC_NOT_REQUESTED_REASON = \(/);
    // a run that did not ask for BGC-MAC writes the producer's own `skipped (` word on every record (T452 and the web's isSkippedReason read the prefix)
    assert.match(chemicalClassification, /BGC_MAC_NOT_REQUESTED_ERROR = "skipped \(BGC-MAC is opt-in: --bgc-mac not given\)"/);
    assert.match(chemicalClassification, /BGC_MAC_SKIPPED_REASON = "skipped \(--skip-bgc-mac\)"/);
    assert.match(chemicalClassification, /if bgc_mac_prediction is None and bgc_mac_error:/);
    assert.match(models, /``metadata\["bgc_mac_requested"\]`` and ``metadata\["bgc_mac_error"\]`` \(T429, T455\)/);
    assert.match(models, /``metadata\["admet_ai_error"\]``/);
    assert.match(types, /`metadata\.bgc_mac_error`/);
    assert.ok(classification.includes('`bgc_mac_error`'), 'data dictionary ChemicalClassification must document bgc_mac_error');
    assert.match(dictionary, /\*\*A report written by an earlier version has none\*\*/);
    assert.match(dictionary, /`admet_ai_error` is also written, as `skipped \(--skip-admet-ai/);
  });

  // T430: a Chemical Structure record says why a tool that was meant to run for it gave nothing, as Chemical Classification's `<tool>_error` keys do.
  // The producer writes the four keys, models.py, bgc.ts and the data dictionary name them, and the web reads them through one reader.
  it('should write, type and document why a Chemical Structure tool gave a record nothing (T430)', () => {
    const producer = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'chemical_structure.py'), 'utf-8');
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const reasons = fs.readFileSync(path.join(webDir, 'src', 'utils', 'serviceReasons.ts'), 'utf-8');
    const states = fs.readFileSync(path.join(webDir, 'src', 'utils', 'toolStates.ts'), 'utf-8');
    // the producer: one place per key, the flag-named texts, and the BGC-MAP miss copied from the report's warnings after the driver run
    assert.match(producer, /BGC_MAP_SKIPPED_REASON = "skipped \(--skip-bgc-map\)"/);
    assert.match(producer, /RAICHU_SKIPPED_REASON = "skipped \(--skip-raichu\)"/);
    assert.match(producer, /RIPP_HUNTER_SKIPPED_REASON = "skipped \(--skip-ripp\)"/);
    assert.match(producer, /f"skipped \(--engine \{engine\} runs no RAIChU\)"/);
    assert.match(producer, /prediction\.metadata\["bgc_map_error"\] = BGC_MAP_SKIPPED_REASON/);
    assert.match(producer, /prediction\.metadata\["bgc_map_error"\] = "; "\.join\(messages\)/);
    assert.match(producer, /self\.score_pending_bgc_map\(\)\n\s+self\.record_bgc_map_misses\(predictions, skip_bgc_map=skip_bgc_map\)/, 'recorded after the driver run, in the one path the CLI, Snakemake and the web job share');
    assert.match(producer, /\*\*\(\{\} if raichu_used else \{"raichu_error": raichu_not_run_reason\(skip_raichu, engine\)\}\)/);
    assert.match(producer, /metadata\["ripp_hunter_error"\] = ripp_error/);
    assert.match(producer, /prediction\.metadata\["paras_requested"\] = True/);
    // models.py, bgc.ts, the data dictionary: all four keys
    for (const key of ['bgc_map_error', 'raichu_error', 'ripp_hunter_error', 'paras_requested']) {
      assert.ok(models.includes(`\`\`metadata["${key}"]\`\``), `models.py must document ${key}`);
      assert.ok(types.includes(`\`metadata.${key}\``), `bgc.ts must document ${key}`);
      assert.ok(dictionarySection(dictionary, 'TierAStructurePrediction').includes(`\`metadata.${key}\``), `the data dictionary (TierAStructurePrediction) must document ${key}`);
    }
    assert.match(dictionary, /\*\*A report written by an earlier version has none of the four\*\*/);
    // the web: the three `<tool>_error` keys are read where every other one is, and the PARAS key beside the state that asks for it
    assert.match(reasons, /export type StructureService = 'bgc_map' \| 'raichu' \| 'ripp_hunter';/);
    assert.match(states, /serviceReason\(sp, service\)/);
    assert.match(states, /sp\.metadata\?\.paras_requested !== true/);
  });

  it('should read the per-BGC service reasons only as recorded, and an older record as having none (T141)', () => {
    const record = {
      metadata: {
        classyfire_error: '  ClassyFire gave no usable answer ... HTTP 500 from ClassyFire  ',
        classyfire_http_status: 500,
        npclassifier_error: 'skipped (--skip-npclassifier, or npclassifier.enabled: false in the config)',
      },
    };
    assert.deepStrictEqual(serviceReason(record, 'classyfire'), {
      message: 'ClassyFire gave no usable answer ... HTTP 500 from ClassyFire',
      httpStatus: 500,
    });
    // A failure that had no HTTP status, and a status that is not an integer, read as none.
    assert.deepStrictEqual(serviceReason(record, 'npclassifier'), { message: record.metadata.npclassifier_error, httpStatus: null });
    assert.strictEqual(serviceReason({ metadata: { classyfire_error: 'x', classyfire_http_status: '500' } }, 'classyfire').httpStatus, null);
    assert.strictEqual(serviceReason({ metadata: { classyfire_error: 'x', classyfire_http_status: 50.5 } }, 'classyfire').httpStatus, null);
    // The two services do not read each other's keys.
    assert.strictEqual(serviceReason({ metadata: { classyfire_error: 'x' } }, 'npclassifier'), null);
    // An older report (no key), a blank or non-string value, and no record: nothing is shown or invented.
    for (const none of [{ metadata: {} }, { metadata: { classyfire_error: '   ' } }, { metadata: { classyfire_error: 7 } }, { metadata: null }, {}, null, undefined]) {
      assert.strictEqual(serviceReason(none, 'classyfire'), null);
    }
  });

  it('should read the per-tool run record, and a report without one, without inventing a count (T141)', () => {
    const report = {
      tools_detected: ['CASSIS', 'CoreFinder', 'antiSMASH_8', 'starfish'],
      metadata: {
        tool_runs: {
          CASSIS: { predictions: 0, notes: ['anchor G3: no cluster prediction (G3_all_predictions.csv has no rows)', '', 7] },
          antiSMASH_8: { predictions: 1, notes: [] },
          starfish: { predictions: 0, notes: ['3 candidate captain(s) read'] },
          icsbgc: { predictions: 2, notes: [] },
        },
      },
    };
    assert.strictEqual(hasToolRuns(report), true);
    const rows = toolRunRows(report);
    // tools_detected order first, then an entry it does not name; CoreFinder only annotates: no count.
    assert.deepStrictEqual(rows.map((r) => r.tool), ['CASSIS', 'CoreFinder', 'antiSMASH_8', 'starfish', 'icsbgc']);
    assert.deepStrictEqual(rows.map((r) => r.label), ['CASSIS', 'CoreFinder', 'antiSMASH', 'starfish', 'ICSBGC']);
    assert.deepStrictEqual(rows.map((r) => describeToolRun(r)), ['ran, 0 predictions', null, '1 prediction', 'ran, 0 predictions', '2 predictions']);
    assert.deepStrictEqual(rows[0].notes, ['anchor G3: no cluster prediction (G3_all_predictions.csv has no rows)']);
    assert.strictEqual(rows[1].predictions, null);

    // Malformed entries are dropped, never repaired: a negative, fractional or missing count is not a count.
    const malformed = {
      metadata: { tool_runs: { A: { predictions: -1, notes: [] }, B: { predictions: 1.5 }, C: 'x', D: null, E: { notes: ['n'] }, F: { predictions: 3 } } },
    };
    assert.deepStrictEqual(readToolRuns(malformed), { F: { predictions: 3, notes: [] } });
    for (const bad of [[], 'x', 7, null]) assert.deepStrictEqual(readToolRuns({ metadata: { tool_runs: bad } }), {});

    // A report written before T141: no record, so the tools are listed by name only, as before.
    const old = { tools_detected: ['antiSMASH_8', 'CoreFinder'], metadata: { total_raw_predictions: 3 } };
    assert.strictEqual(hasToolRuns(old), false);
    assert.strictEqual(hasToolRuns({ tools_detected: [], metadata: { tool_runs: {} } }), false);
    assert.strictEqual(hasToolRuns({ tools_detected: [] }), false);
    assert.deepStrictEqual(toolRunRows(old).map((r) => [r.tool, r.predictions, describeToolRun(r), r.notes]), [
      ['antiSMASH_8', null, null, []],
      ['CoreFinder', null, null, []],
    ]);
    assert.deepStrictEqual(toolRunRows({ tools_detected: undefined, metadata: undefined }), []);
  });

  it('should carry a well-formed tool-run record, and one consistent with the tools detected, when the report has one (T141)', { skip: skipReason }, () => {
    const data = JSON.parse(fs.readFileSync(samplePath, 'utf-8'));
    const runs = data.metadata && data.metadata.tool_runs;
    if (runs === undefined) return; // a report written before T141
    assert.ok(runs && typeof runs === 'object' && !Array.isArray(runs), 'metadata.tool_runs must be an object');
    for (const [tool, run] of Object.entries(runs)) {
      assert.ok(data.tools_detected.includes(tool), `tool_runs.${tool} must be a tool of tools_detected`);
      assert.ok(Number.isInteger(run.predictions) && run.predictions >= 0, `tool_runs.${tool}.predictions`);
      assert.ok(Array.isArray(run.notes) && run.notes.every((n) => typeof n === 'string' && n.trim() !== ''), `tool_runs.${tool}.notes`);
      // starfish calls no BGC in a single-genome run: its count is 0 and the captains are separate records.
      if (tool === 'starfish') assert.strictEqual(run.predictions, 0);
    }
    // The raw predictions of the tools that locate BGCs are at least the BGCs' evidence rows' tools.
    const evidenceTools = new Set(data.bgcs.flatMap((b) => b.tool_predictions.map((t) => t.tool_name)));
    for (const tool of evidenceTools) {
      if (runs[tool] !== undefined) assert.ok(runs[tool].predictions >= 1, `${tool} has evidence on a BGC, so it parsed a prediction`);
    }
  });

  // T125: `ToolEvidence.score` holds a different kind of number per producer, so the matrix captions each value
  // from one table (utils/toolScores.ts). A parser that starts passing a score must be added to that table first.
  it('should keep the tool-score table in step with the parsers that record a score (T125)', () => {
    const parsersDir = path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'parsers');
    // Parser module -> the tool name the web shows for its evidence.
    const DISPLAY = {
      'antismash.py': 'antiSMASH',
      'cassis.py': 'CASSIS',
      'corefinder.py': 'CoreFinder',
      'fbgm.py': 'f-BGM',
      'funbgcex.py': 'FunBGCeX',
      'icsbgc.py': 'ICSBGC',
      'smips.py': 'SMIPS',
    };
    const recording = [];
    for (const [file, tool] of Object.entries(DISPLAY)) {
      const calls = rawBgcScoreArguments(fs.readFileSync(path.join(parsersDir, file), 'utf-8'));
      assert.ok(calls.length > 0, `${file} must build RawBGC records (the scan found none)`);
      if (calls.some((arg) => arg !== null && arg !== 'None')) recording.push(tool);
    }
    // Every parser module is one of the listed ones (a new tool must be added here and to the table).
    const modules = fs.readdirSync(parsersDir).filter((n) => n.endsWith('.py') && !['__init__.py', 'base.py', 'starfish.py'].includes(n));
    assert.deepStrictEqual(modules.sort(), Object.keys(DISPLAY).sort(), 'a new parser needs a row in this test and in utils/toolScores.ts');
    // Exactly the tools whose parsers pass a score have a meaning in the table; the others are documented as "none".
    const withMeaning = Object.entries(TOOL_SCORE_MEANING).filter(([, m]) => m.kind !== 'none').map(([tool]) => tool);
    assert.deepStrictEqual(recording.sort(), withMeaning.sort());
    for (const tool of Object.values(DISPLAY)) {
      assert.ok(tool in TOOL_SCORE_MEANING, `${tool} must be listed in TOOL_SCORE_MEANING, with its score or "none"`);
    }
    assert.deepStrictEqual(withMeaning.sort(), ['ICSBGC', 'f-BGM']);
  });

  it('should give every score in a real report the caption of its own tool, and read its boundaries as recorded (T125)', { skip: skipReason }, () => {
    const data = JSON.parse(fs.readFileSync(samplePath, 'utf-8'));
    for (const bgc of data.bgcs) {
      const id = bgc.consolidated_id;
      const names = new Set(bgc.tool_predictions.map((p) => p.tool_name));
      // The badge shows the count the tier is computed from (the consolidation counts distinct tool names).
      assert.strictEqual(evidenceBasis(bgc.tool_predictions).tools.length, names.size, `${id}: tool count`);
      if (bgc.tier_rule_version === undefined || bgc.tier_rule_version === null) {
        // a report written before T443 d: the tool-count tier, read as recorded
        const expectedTier = names.size >= 4 ? 'High' : names.size >= 2 ? 'Medium' : 'Low';
        assert.strictEqual(bgc.consensus_tier, expectedTier, `${id}: the tier counts distinct tools, anchor-only ones included`);
      } else {
        // the evidence tier: a word of the rule (every BGC is one a detector called, so its basis records a detector type)
        assert.ok(['multi_evidence', 'single_evidence', 'anchor_only'].includes(bgc.consensus_tier), `${id}: ${bgc.consensus_tier}`);
      }
      for (const p of bgc.tool_predictions) {
        const where = `${id}.tool_predictions[${p.tool_name}:${p.original_id}]`;
        const view = toolScoreView(p.tool_name, p.score);
        assert.strictEqual(view.recorded, p.score !== null && p.score !== undefined, `${where}: a recorded score must show`);
        if (!view.recorded) {
          assert.strictEqual(view.value, 'none recorded', where);
          continue;
        }
        assert.ok(['confidence', 'hmm_bit_score'].includes(view.kind), `${where}: a score of ${p.tool_name} has no documented meaning`);
        if (view.kind === 'confidence') {
          assert.ok(p.score >= 0 && p.score <= 1, `${where}: a confidence lies in [0, 1], got ${p.score}`);
        } else {
          assert.ok(p.score > 0, `${where}: an HMM bit score of a reported hit is positive`);
          assert.ok(!/confidence/i.test(view.label), `${where}: an HMM bit score must not be captioned a confidence`);
        }
        // Boundaries: an evidence row is exactly one of the three recorded kinds.
        const kind = boundaryProvenance(p).kind;
        assert.ok(['delimited', 'not_computed', 'tool_span'].includes(kind), where);
      }
      for (const p of bgc.tool_predictions) {
        const recorded = p.metadata?.boundary_method;
        const expected = recorded === 'not_computed' ? 'not_computed' : recorded ? 'delimited' : 'tool_span';
        assert.strictEqual(boundaryProvenance(p).kind, expected, `${id}.${p.tool_name}: boundary kind`);
      }
    }
  });

  // T64: `metadata.bigscape` is typed in all three places, like the starfish records.
  it('should type and document the BiG-SCAPE run record and its edges (T64)', () => {
    const models = fs.readFileSync(
      path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'),
      'utf-8'
    );
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');

    for (const entity of ['BigscapeMetadata', 'BigscapeEdge', 'ReferenceFamily', 'ReferenceFamilyMember']) {
      const fields = pydanticFields(models, entity);
      assert.ok(fields.length > 0, `no fields found for ${entity} in models.py`);
      assert.deepStrictEqual(
        [...tsInterfaceFields(types, entity)].sort(),
        [...fields].sort(),
        `bgc.ts ${entity} must declare exactly the models.py fields`
      );
      const section = dictionarySection(dictionary, entity);
      for (const field of fields) {
        assert.ok(section.includes(`| \`${field}\` |`), `data dictionary ${entity} must document ${field}`);
      }
    }
    assert.match(types, /export type ReportMetadata = JsonObject & \{ bigscape\?: BigscapeMetadata \| null; mibig_blast\?: MibigBlastMetadata \| null; corefinder\?: CorefinderMetadata \| null; parameters\?: JobParameters \| null; tool_runs\?: Record<string, ToolRun> \| null; captain_max_distance_bp\?: number \| null; step_status\?: StepStatusRecord \| null; step_provenance\?: StepProvenanceRecord \| null; step_toolchain\?: StepToolchainRecord \| null; gene_prediction\?: GenePredictionSummary \| null \}/);
    assert.match(types, /\n {2}metadata\?: ReportMetadata;\n\}\n?$/, 'ConsolidatedSampleReport.metadata must be ReportMetadata');
    // The unused network shapes and the never-produced 'Singleton' sentinel are gone.
    for (const dead of ['GcfNode', 'GcfEdge', 'GcfNetworkData']) {
      assert.doesNotMatch(types, new RegExp(`\\b${dead}\\b`), `bgc.ts must not declare ${dead}`);
    }
  });

  // T651: the code that wrote each step's report. The three keys are the provenance module's, the model is `StepProvenance` (models.py, bgc.ts, §16.P.1), the dataset
  // lists them by step id in `metadata.step_provenance`, and every writer stamps its own report (an older report has none and loads unchanged).
  it('should type and document the FunSuite code of each step and stamp it in every step report (T651)', () => {
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const src = (...parts) => fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', ...parts), 'utf-8');
    const fields = pydanticFields(models, 'StepProvenance');
    assert.deepStrictEqual(fields, ['funsuite_commit', 'funsuite_dirty', 'funsuite_dirty_files']);
    assert.deepStrictEqual([...tsInterfaceFields(types, 'StepProvenance')].sort(), [...fields].sort(), 'bgc.ts StepProvenance must declare exactly the models.py fields');
    const section = dictionarySection(dictionary, 'StepProvenance');
    for (const field of fields) assert.ok(section.includes(`| \`${field}\` |`), `data dictionary StepProvenance must document ${field}`);
    assert.match(src('provenance.py'), /STEP_PROVENANCE_KEYS = \("funsuite_commit", "funsuite_dirty", "funsuite_dirty_files"\)/);
    assert.match(src('provenance.py'), /STEP_PROVENANCE_KEY = "step_provenance"/);
    assert.match(types, /export type StepProvenanceRecord = Partial<Record<'gene_prediction' \| 'bgc_mining' \| 'bgc_annotate' \| 'chemical_structure' \| 'curated_join' \| 'chemical_classification' \| 'bioactivity_properties', StepProvenance>>;/);
    // each of the seven writers stamps in the one place it builds its report
    for (const [file, call] of [
      [['consolidation', 'etl.py'], 'provenance.stamp_step(report.metadata, BGC_MINING)'],
      [['bgc_annotate', 'runner.py'], '**provenance.step_record(BGC_ANNOTATE)'],
      [['chemical_structure.py'], 'provenance.stamp_step(chemical_structure_report.metadata, CHEMICAL_STRUCTURE)'],
      [['chemical_classification.py'], 'provenance.stamp_step(report.metadata, CHEMICAL_CLASSIFICATION)'],
      [['bioactivity_properties.py'], 'provenance.stamp_step(report.metadata, BIOACTIVITY_PROPERTIES)'],
      [['gene_prediction', 'report.py'], 'provenance.stamp_step(closed["metadata"], GENE_PREDICTION)'],
      [['curated_join.py'], 'metadata=provenance.step_record()'],
    ]) {
      assert.ok(src(...file).includes(call), `${file.join('/')} must stamp its report with ${call}`);
    }
    // the join's report gains the optional metadata, and every section that documents a step report's metadata names the keys
    assert.ok(pydanticFields(models, 'StructureOfRecordReport').includes('metadata'));
    assert.ok(dictionarySection(dictionary, 'StructureOfRecordReport').includes('| `metadata` |'));
    assert.ok((dictionary.match(/record the FunSuite code that wrote this report/g) ?? []).length >= 6, 'six step reports document the three keys');
  });

  // T745: the environments and databases a step's tools ran with, captured at its pre-flight (`toolchain.py`), stamped in the step's report by the same call that stamps its code (T651)
  // and copied by the merge into `metadata.step_toolchain`. The four models are typed in bgc.ts and documented in §16.P.2 to §16.P.5; an older report has none and loads unchanged.
  it('should type and document the environments and databases of each step and stamp them in the step report (T745)', () => {
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const src = (...parts) => fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', ...parts), 'utf-8');
    for (const [name, expected] of [
      ['ToolchainEnvironment', ['variable', 'prefix', 'spec_sha256', 'spec_file']],
      ['ToolchainDatabase', ['name', 'root', 'manifest', 'manifest_sha256', 'versions']],
      ['ToolchainTool', ['tool', 'environments', 'databases', 'versions', 'problems']],
      ['StepToolchain', ['method', 'tools']],
    ]) {
      const fields = pydanticFields(models, name);
      assert.deepStrictEqual(fields, expected, `${name} fields`);
      assert.deepStrictEqual([...tsInterfaceFields(types, name)].sort(), [...fields].sort(), `bgc.ts ${name} must declare exactly the models.py fields`);
      const section = dictionarySection(dictionary, name);
      for (const field of fields) assert.ok(section.includes(`| \`${field}\` |`), `data dictionary ${name} must document ${field}`);
    }
    assert.match(src('toolchain.py'), /TOOLCHAIN_KEY = "toolchain"/);
    assert.match(src('toolchain.py'), /STEP_TOOLCHAIN_KEY = "step_toolchain"/);
    assert.match(types, /export type StepToolchainRecord = Partial<Record<'gene_prediction' \| 'bgc_mining' \| 'bgc_annotate' \| 'chemical_structure' \| 'chemical_classification' \| 'bioactivity_properties', StepToolchain>>;/);
    // the pre-flight notes what it verified, in the two places that verify a tool
    assert.ok(src('setup_tools.py').includes('toolchain.note_verified(tool_name, health)'), 'ensure_tool_ready must note the tool it verified');
    assert.ok(src('setup_tools.py').includes('toolchain.note_verified(tool, healths[tool])'), 'ensure_tools_ready_with must note the tools it verified');
  });

  // T126: `metadata.parameters` is free-form on the Python side (a `dict`, written by the web runner and, a shorter record, by the consolidation of a CLI or Snakemake run, T448); the
  // fields the report names are typed in bgc.ts and documented in §1.C, and nothing requires the key.
  it('should type and document the thresholds a web job records, and not require them (T126)', () => {
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const runner = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'server', 'pipeline_runner.py'), 'utf-8');

    const fields = [...tsInterfaceFields(types, 'JobParameters')].sort();
    assert.deepStrictEqual(fields, ['basis', 'bgc_annotate', 'bgc_mining', 'bioactivity_properties', 'chemical_classification', 'chemical_structure', 'cpus', 'gene_prediction', 'source', 'tool_methods']);
    // T553: opt-in Gene Prediction's entry comes first (it runs first): `{ requested: false }` for a job whose box was not ticked, the request when it was
    assert.match(runner, /GENE_PREDICTION: gene_prediction\.as_record\(\) if gene_prediction is not None else not_requested_record\(\),\n\s+BGC_MINING: bgc_mining,/);
    // T252: the steps are keyed by their id, the runner's own constants, never by a number; BGC Annotate's entry (T266) follows
    // BGC Mining's, in the order of the steps.
    assert.match(runner, /BGC_MINING: bgc_mining,\n\s+BGC_ANNOTATE: bgc_annotate,/);
    // T316 (decision 41): InterProScan and SMIPS left BGC Mining's record; BGC Annotate's names the run of the BGC proteins.
    assert.match(runner, /bgc_annotate\[INTERPROSCAN_TOOL\] = \{\n\s+"scope": "the proteins of the consolidated BGCs",/);
    assert.match(runner, /bgc_annotate\["smips"\] = \{"applications": list\(SMIPS_APPLICATIONS\)\}/);
    assert.doesNotMatch(runner, /bgc_mining\[INTERPROSCAN_TOOL\]|bgc_mining\["smips"\]/);
    assert.match(runner, /\n\s+CHEMICAL_STRUCTURE: \{/);
    assert.match(runner, /\n\s+CHEMICAL_CLASSIFICATION: \{/);
    assert.match(runner, /\n\s+BIOACTIVITY_PROPERTIES: \{/);
    assert.doesNotMatch(runner, /"step[1-5]": /, 'job_parameters keys no step by its number');
    const section = dictionarySection(dictionary, 'JobParameters');
    for (const field of fields) {
      assert.ok(section.includes(`| \`${field}\` |`), `data dictionary JobParameters must document ${field}`);
    }
    // The key is the one the runner writes, and the metadata row says which reports have it.
    assert.match(runner, /JOB_PARAMETERS_KEY = "parameters"/);
    assert.match(runner, /JOB_PARAMETERS_SOURCE = WEB_SOURCE/);
    assert.match(fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'run_record.py'), 'utf-8'), /WEB_SOURCE = "funsuite-web"/);
    assert.match(dictionary, /carries `metadata\.parameters`/);
    // T448: a CLI or Snakemake consolidation writes the shorter record, and the dictionary says which reports have which
    assert.match(section, /A CLI or Snakemake run records what it was asked, too\./);
    assert.match(section, /`funsuite-cli`/);
    assert.match(section, /`funsuite-snakemake`/);
    // Optional everywhere: a report without it (the CLI, Snakemake, before T126) is a valid ConsolidatedSampleReport.
    assert.match(types, /parameters\?: JobParameters \| null/);
    assert.doesNotMatch(types, /\n {2}parameters: JobParameters/);
  });

  // T235: the structure routing's two constants are recorded by a web job as `chemical_structure.routing`, copied from TOOL_DEFAULTS and never
  // retyped by the runner; the dictionary documents them (§1.C) and the routes table (§7.E2); the web reads neither yet.
  it('should type and document the routing constants a web job records and the structure routes table (T235)', () => {
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const runner = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'server', 'pipeline_runner.py'), 'utf-8');
    const defaults = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'defaults.py'), 'utf-8');
    const router = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'structure_routing.py'), 'utf-8');
    const producer = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'chemical_structure.py'), 'utf-8');

    // The two keys are the table's, the TypeScript type's (a Pick of the report's own `routing` record) and §1.C's.
    const table = defaults.match(/"structure_routing": \{"min_at_modules": (\d+), "assembly_cap": (\d+)\}/);
    assert.ok(table, 'defaults.py must hold TOOL_DEFAULTS["structure_routing"] = {min_at_modules, assembly_cap}');
    const keys = ['min_at_modules', 'assembly_cap'];
    assert.match(types, /export type JobRoutingParameters = Pick<RoutingProvenance, 'min_at_modules' \| 'assembly_cap'>;/);
    assert.match(types, /chemical_structure\?: JsonObject & \{ routing\?: JobRoutingParameters \};/);
    const jobSection = dictionarySection(dictionary, 'JobParameters');
    for (const key of ['routing', ...keys]) assert.ok(jobSection.includes(`\`${key}\``), `§1.C must document chemical_structure.${key}`);
    assert.match(jobSection, /`routing`: the structure routing's two constants/);
    for (const field of keys) assert.ok(pydanticFields(fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8'), 'RoutingProvenance').includes(field));
    // The runner copies the table (every key it has) and types no number of its own.
    assert.ok(runner.includes('"routing": defaults("structure_routing"),'), 'job_parameters copies TOOL_DEFAULTS["structure_routing"]');
    assert.doesNotMatch(runner, new RegExp(`min_at_modules|assembly_cap|\\b${table[1]}\\b, ?${table[2]}\\b`), 'the runner never retypes the two constants');

    // The routes table: every column the writer has is documented, the file is written by the one place that writes the Chemical Structure
    // outputs, and its name is one constant.
    const columns = router.match(/ROUTES_TSV_COLUMNS = \(([^)]*)\)/);
    assert.ok(columns, 'structure_routing.py must define ROUTES_TSV_COLUMNS');
    const names = [...columns[1].matchAll(/"(\w+)"/g)].map((m) => m[1]);
    assert.deepStrictEqual(names, ['bgc_id', 'scope', 'locus_tag', 'canonical_class', 'structure_route', 'route_reasons', 'mixed_locus', 'module_counts', 'contig_edge']);
    const tsvSection = dictionarySection(dictionary, 'structure_routes.tsv');
    for (const name of names) assert.ok(tsvSection.includes(`| \`${name}\` |`), `§7.E2 must document the column ${name}`);
    assert.match(router, /ROUTES_TSV_NAME = "structure_routes\.tsv"/);
    assert.ok(producer.includes('self.export_routes_tsv(predictions, routes_target)'), 'process_sample writes the routes table');
    assert.ok(producer.includes('"routes_tsv": str(routes_target) if routes_target else None,'));
    assert.ok(dictionarySection(dictionary, 'ChemicalStructureReport').includes('`routes_tsv`'), '§7.D must document metadata.routes_tsv');
    // The web reads neither: a job's card names the table, the pages show routes from the report. The route helper only mirrors the
    // producer's `NO_STRUCTURE_WHY` text, whose Needs review entry names the table (T231: the page does not print that one).
    const readers = [];
    const walk = (dir) => {
      for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) walk(full);
        else if (/\.tsx?$/.test(entry.name) && entry.name !== 'bgc.ts' && /structure_routes|routes_tsv|assembly_cap|min_at_modules/.test(fs.readFileSync(full, 'utf-8')))
          readers.push(path.relative(webDir, full).split(path.sep).join('/'));
      }
    };
    walk(path.join(webDir, 'src'));
    assert.deepStrictEqual(readers, ['src/utils/structureRoute.ts'], 'no web file reads the routes table or the routing constants; the route helper mirrors the producer\'s wording only');
  });

  it('should record the routing constants of a web job as the table has them (T235)', { skip: skipReason }, () => {
    const data = JSON.parse(fs.readFileSync(samplePath, 'utf-8'));
    const parameters = data.metadata && data.metadata.parameters;
    if (parameters === undefined || parameters === null) return; // a CLI or Snakemake report, or one from before T235
    const defaults = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'defaults.py'), 'utf-8');
    const table = defaults.match(/"structure_routing": \{"min_at_modules": (\d+), "assembly_cap": (\d+)\}/);
    const routing = parameters.chemical_structure.routing;
    if (routing === undefined) return; // a job written before T235
    assert.deepStrictEqual(routing, { min_at_modules: Number(table[1]), assembly_cap: Number(table[2]) });
  });

  it('should read the report as before whether or not it carries the thresholds record (T126)', { skip: skipReason }, () => {
    const data = JSON.parse(fs.readFileSync(samplePath, 'utf-8'));
    const parameters = data.metadata && data.metadata.parameters;
    if (parameters === undefined || parameters === null) return; // a CLI or Snakemake report, or one from before T126
    assert.strictEqual(parameters.source, 'funsuite-web');
    assert.strictEqual(typeof parameters.basis, 'string');
    assert.ok(Number.isInteger(parameters.cpus) && parameters.cpus >= 1);
    for (const step of ['bgc_mining', 'chemical_structure', 'chemical_classification', 'bioactivity_properties']) {
      assert.strictEqual(typeof parameters[step], 'object', `parameters.${step}`);
    }
    assert.strictEqual(typeof parameters.tool_methods, 'object');
    // A completed BiG-SCAPE run says the same cutoff in both records.
    const run = data.metadata.bigscape;
    if (run && run.status === 'completed' && parameters.bgc_mining.bigscape && parameters.bgc_mining.bigscape.run) {
      assert.strictEqual(parameters.bgc_mining.bigscape.cutoff, run.cutoff);
      assert.strictEqual(parameters.bgc_mining.bigscape.classify, run.classify);
    }
  });

  it('should collapse BiG-SCAPE record pairs onto consolidated BGCs without inventing any', () => {
    // Synthetic pairs: verification-only, never rendered by the app.
    const edges = [
      { source: 'r1', target: 'r2', distance: 0.21, jaccard: 1, adjacency: 1, dss: 0.8, bin: 'other', source_bgc: 'BGC_002_s', target_bgc: 'BGC_001_s' },
      { source: 'r3', target: 'r4', distance: 0.12, jaccard: 1, adjacency: 1, dss: 0.9, bin: 'NRPS', source_bgc: 'BGC_001_s', target_bgc: 'BGC_002_s' },
      { source: 'r5', target: 'r6', distance: 0.3, jaccard: 1, adjacency: 1, dss: 0.5, bin: 'NRPS', source_bgc: 'BGC_001_s', target_bgc: 'BGC_003_s' },
      { source: 'r7', target: 'r8', distance: 0.0, jaccard: 1, adjacency: 1, dss: 1, bin: 'other', source_bgc: 'BGC_003_s', target_bgc: 'BGC_003_s' },
      { source: 'r9', target: 'r0', distance: 0.05, jaccard: 1, adjacency: 1, dss: 1, bin: 'other', source_bgc: null, target_bgc: 'BGC_001_s' },
    ];
    const { edges: collapsed, unmapped, sameBgc } = collapseBgcEdges(edges);
    assert.deepStrictEqual(collapsed, [
      { source: 'BGC_001_s', target: 'BGC_002_s', distance: 0.12, bin: 'NRPS', pairs: 2 },
      { source: 'BGC_001_s', target: 'BGC_003_s', distance: 0.3, bin: 'NRPS', pairs: 1 },
    ]);
    assert.strictEqual(unmapped, 1);
    assert.strictEqual(sameBgc, 1);
    assert.deepStrictEqual(collapseBgcEdges(undefined), { edges: [], unmapped: 0, sameBgc: 0 });

    const completed = { status: 'completed', method: 'upstream:big-scape@2.0.3', run_label: 'x', cutoff: 0.3, edges };
    assert.strictEqual(bigscapeCutoff(readBigscapeMetadata({ metadata: { bigscape: completed } })), 0.3);
    assert.strictEqual(bigscapeVersion(readBigscapeMetadata({ metadata: { bigscape: completed } })), '2.0.3');
    const skipped = { status: 'skipped', reason: 'no candidate BGCs to cluster' };
    assert.strictEqual(bigscapeCutoff(readBigscapeMetadata({ metadata: { bigscape: skipped } })), null);
    assert.strictEqual(readBigscapeMetadata({ metadata: {} }), null);
    assert.strictEqual(readBigscapeMetadata({}), null);
    assert.strictEqual(readBigscapeMetadata({ metadata: { bigscape: { status: 'failed' } } }), null);
  });

  it('should read a BGC\'s MIBiG hit once, and make no novelty claim from its absence (T503)', () => {
    // Synthetic hits: verification-only, never rendered by the app.
    assert.strictEqual(knownClusterHit({ mibig_top_hit: undefined }), null);
    assert.strictEqual(knownClusterHit({ mibig_top_hit: null }), null);
    const hit = { accession: 'BGC0000001.5', description: 'x', similarity: 3 };
    assert.strictEqual(knownClusterHit({ mibig_top_hit: hit }), hit);
    // a BGC without a hit is "no reference match" only when the report records that the search ran, and never "novel"
    assert.strictEqual(knownCluster({ mibig_top_hit: null }, SEARCH_RAN).status, 'no_reference_match');
    assert.strictEqual(knownCluster({}, SEARCH_NOT_RECORDED).status, 'not_assessed');
    // a hit that records no verdict (a report written before T479) is not a curated match, and is not called weak either
    assert.strictEqual(knownCluster({ mibig_top_hit: hit }, SEARCH_RAN).status, 'not_recorded');
  });

  // T134: FunBGCeX's "Similar BGC" is an entry of the FunBGCs database, not a MIBiG hit. A BGC with
  // only that entry has no MIBiG hit (before T134 it counted as known and the MIBiG search skipped it); its entry is shown
  // beside the status, never as a MIBiG hit (T503: "FunBGCs entry only", a status the rule does not judge).
  it('should not count a FunBGCs entry as a MIBiG hit, in a new report or an old one', () => {
    const entry = { accession: 'FBGC00058', description: 'gliotoxin', similarity: 80, method: 'upstream:funbgcex@1.0.1' };
    const mibig = { accession: 'BGC0002162.3', description: 'sesterfisherol', similarity: 100, method: 'upstream:antiSMASH@8.0.4' };

    // New report: the entry has its own field.
    const onlyEntry = { mibig_top_hit: null, funbgcs_similar_bgc: entry };
    assert.strictEqual(knownCluster(onlyEntry, SEARCH_RAN).status, 'funbgcs_entry_only'); // not a MIBiG hit, and not "no reference match" either
    assert.strictEqual(knownClusterHit(onlyEntry), null);
    assert.deepStrictEqual(funbgcsEntryOf(onlyEntry), { entry, fromMibigField: false });
    const both = { mibig_top_hit: mibig, funbgcs_similar_bgc: entry };
    assert.strictEqual(knownCluster(both, SEARCH_RAN).hit, mibig);
    assert.strictEqual(knownClusterHit(both), mibig);
    assert.strictEqual(funbgcsEntryOf(both).entry, entry);

    // Old report (before T134): the entry sits in mibig_top_hit. It loads as written and is read
    // as the FunBGCs entry it is: not a MIBiG hit, not a MIBiG link, not "known".
    for (const accession of ['FBGC00253', 'FPROT00001']) {
      const old = { mibig_top_hit: { accession, description: 'x', similarity: 80, method: 'upstream:funbgcex@1.0.1' } };
      assert.strictEqual(mibigHitOf(old), null, `${accession} in mibig_top_hit is not a MIBiG hit`);
      assert.strictEqual(knownCluster(old, SEARCH_RAN).status, 'funbgcs_entry_only');
      assert.strictEqual(knownClusterHit(old), null);
      assert.deepStrictEqual(funbgcsEntryOf(old), {
        entry: { accession, description: 'x', similarity: 80, method: 'upstream:funbgcex@1.0.1' },
        fromMibigField: true,
      });
    }
    const oldNoScore = funbgcsEntryOf({ mibig_top_hit: { accession: 'FBGC00253', description: 'x' } });
    assert.strictEqual(oldNoScore.entry.similarity, null);
    assert.strictEqual(oldNoScore.entry.method, null);

    // A MIBiG hit is never taken for a FunBGCs entry, and nothing is invented for a BGC without either.
    assert.strictEqual(mibigHitOf({ mibig_top_hit: mibig }), mibig);
    assert.strictEqual(funbgcsEntryOf({ mibig_top_hit: mibig }), null);
    assert.strictEqual(funbgcsEntryOf({}), null);
    assert.strictEqual(funbgcsEntryOf({ mibig_top_hit: null, funbgcs_similar_bgc: null }), null);
    assert.strictEqual(mibigHitOf({}), null);
  });

  it('should recognise FunBGCs ids exactly and link them as FunBGCeX\'s own report does', () => {
    for (const id of ['FBGC00001', 'FBGC05837', 'FPROT00269']) assert.strictEqual(isFunbgcsAccession(id), true, id);
    for (const id of ['BGC0000001.5', 'FBGC', 'fbgc00001', 'XFBGC00001', 'FBGC00001.1', 'FBGC00001 ', '', null, undefined]) {
      assert.strictEqual(isFunbgcsAccession(id), false, String(id));
    }
    assert.strictEqual(FUNBGCS_ENTRY_BASE_URL, 'http://staffweb1.cityu.edu.hk/ymatsuda/funbgcs/funbgcs/');
    assert.strictEqual(funbgcsEntryUrl('FBGC00058'), 'http://staffweb1.cityu.edu.hk/ymatsuda/funbgcs/funbgcs/FBGC00058.html');
    assert.strictEqual(funbgcsEntryUrl('FPROT00001'), 'http://staffweb1.cityu.edu.hk/ymatsuda/funbgcs/funbgcs/FPROT00001.html');
    // No link is built from an id that is not a FunBGCs one.
    assert.strictEqual(funbgcsEntryUrl('BGC0000001.5'), null);
    assert.strictEqual(funbgcsEntryUrl('FBGC00058/../x'), null);
    const title = funbgcsEntryTitle({ accession: 'FBGC00058', description: 'gliotoxin', similarity: 80 });
    assert.match(title, /FunBGCs entry FBGC00058 \(gliotoxin\), FunBGCeX similarity score 80/);
    assert.match(title, /not a MIBiG hit/);
    assert.doesNotMatch(funbgcsEntryTitle({ accession: 'FPROT00001', description: '' }), /score|\(\)/);
  });

  it('should carry a well-formed BiG-SCAPE run record when the report has one', { skip: skipReason }, () => {
    const data = JSON.parse(fs.readFileSync(samplePath, 'utf-8'));
    const meta = data.metadata && data.metadata.bigscape;
    if (meta === undefined || meta === null) return; // consolidated with --skip-bigscape, or before T48
    assert.ok(['completed', 'skipped'].includes(meta.status), `metadata.bigscape.status: ${meta.status}`);
    if (meta.status === 'skipped') {
      assert.strictEqual(typeof meta.reason, 'string');
      assert.deepStrictEqual(meta.edges ?? [], []);
      return;
    }
    assert.match(meta.method, /^upstream:big-scape@\S+$/);
    assert.strictEqual(typeof meta.cutoff, 'number');
    const ids = new Set(data.bgcs.map((b) => b.consolidated_id));
    for (const e of meta.edges) {
      // BiG-SCAPE keeps distance < cutoff on the unrounded value and writes two decimals.
      assert.ok(e.distance >= 0 && e.distance <= meta.cutoff, `${e.source}-${e.target}: distance ${e.distance} above cutoff ${meta.cutoff}`);
      for (const end of [e.source_bgc, e.target_bgc]) {
        assert.ok(end === null || ids.has(end), `edge end ${end} must be null or a consolidated_id`);
      }
    }
    const { edges: collapsed } = collapseBgcEdges(meta.edges);
    for (const edge of collapsed) {
      const pairs = meta.edges.filter(
        (e) => [e.source_bgc, e.target_bgc].sort().join('|') === [edge.source, edge.target].join('|')
      );
      assert.strictEqual(edge.pairs, pairs.length);
      assert.strictEqual(edge.distance, Math.min(...pairs.map((e) => e.distance)));
    }
  });

  // T41: FunSuite's MIBiG search now ranks with antiSMASH's KnownClusterBlast scoring, so
  // both producers emit antiSMASH's score parts; the pre-T41 `funsuite_` heuristic fields
  // stay declared only so older result files still load (data dictionary section 0).
  it('should declare the KnownClusterBlast score parts and the legacy heuristic fields in the MibigHit type', () => {
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const block = types.slice(types.indexOf('export interface MibigHit'));
    const iface = block.slice(0, block.indexOf('\n}'));
    for (const field of [
      'similarity', 'score', 'hits', 'core_gene_hits', 'core_bonus', 'synteny_score', 'blast_score',
      'cluster_label', 'data_version',
      'funsuite_synteny_score', 'funsuite_jaccard_score', 'funsuite_ranking_score',
    ]) {
      assert.match(iface, new RegExp(`(?<![A-Za-z_])${field}\\?:`), `MibigHit must declare ${field}`);
    }
    for (const stale of ['jaccard_similarity', 'ranking_score', 'core_proteins', 'core_genes_matched']) {
      assert.doesNotMatch(
        iface,
        new RegExp(`(?<![A-Za-z_])${stale}`),
        `MibigHit must not declare the retired field ${stale}`
      );
    }
  });

  // T479: the keys `consolidation/mibig_label.py` writes into a MIBiG hit (METRIC_KEYS, LABEL_KEYS) and into `metadata.mibig_label_rule`
  // are typed in bgc.ts and documented in the dictionary (section 5 and 1.L), so a field added to the producer is not left out of either.
  it('should type and document the keys the MIBiG label rule writes into a hit and into the report metadata (T479)', () => {
    const rule = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'mibig_label.py'), 'utf-8');
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const tuple = (name) => {
      const match = rule.match(new RegExp(`\\n${name} = \\(([\\s\\S]*?)\\n\\)`));
      assert.ok(match, `mibig_label.py must define ${name}`);
      return [...match[1].matchAll(/"(\w+)"/g)].map((m) => m[1]);
    };
    const written = [...tuple('METRIC_KEYS'), ...tuple('LABEL_KEYS'), 'ref_genes_total', 'label_detail', 'derived_by'];
    assert.ok(written.length >= 16);
    const hitFields = tsInterfaceFields(types, 'MibigHit');
    const hitSection = dictionarySection(dictionary, 'MibigHit');
    for (const key of written) {
      assert.ok(hitFields.includes(key), `bgc.ts MibigHit must type ${key}`);
      assert.ok(hitSection.includes(`\`${key}\``), `the dictionary section of MibigHit must document ${key}`);
    }
    // the rule record: the keys of LabelRule.as_record() are the type's fields and the dictionary's rows
    const record = [...rule.slice(rule.indexOf('def as_record')).split('def mibig_label_rule_metadata')[0].matchAll(/^ {12}"(\w+)":/gm)].map((m) => m[1]);
    assert.ok(record.length === 9, `as_record() writes 9 keys, found ${record.length}`);
    assert.deepStrictEqual([...tsInterfaceFields(types, 'MibigLabelRuleMetadata')].sort(), [...record].sort());
    const section = dictionarySection(dictionary, 'MibigLabelRuleMetadata');
    for (const key of record) assert.ok(section.includes(`\`${key}\``), `the dictionary must document metadata.mibig_label_rule.${key}`);
    // the four numbers are the ones TOOL_DEFAULTS holds, and a label is never typed as a novelty claim
    const defaults = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'defaults.py'), 'utf-8');
    for (const [name, value] of [['mibig_label_min_ref_genes', '3'], ['mibig_label_require_core_match', 'True'], ['mibig_label_min_query_coverage', '0.20'], ['mibig_label_query_coverage_basis', '"core"'], ['mibig_label_min_similarity_one_to_one', '0.50']]) {
      assert.match(defaults, new RegExp(`"${name}": ${value},`), `TOOL_DEFAULTS must hold ${name} ${value}`);
      assert.ok(section.includes(`\`${name}\``), `the dictionary must name ${name}`);
    }
    assert.doesNotMatch(types.slice(types.indexOf('known_cluster?:'), types.indexOf('known_cluster?:') + 90), /novel/i);
  });

  // T480: a BGC's MIBiG analogue and the rows of the BGC's similarity to the fungal entries of MIBiG 5.0rc1 are typed and documented in all
  // three places, the three numbers are TOOL_DEFAULTS', the sources are the same words, and the annotated BGC table's columns are documented.
  it('should type and document the MIBiG analogue and the MIBiG 5 entry similarity (T480)', () => {
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const defaults = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'defaults.py'), 'utf-8');
    const vocab = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'annotation_vocab.yaml'), 'utf-8');
    // the two sources are the same words in models.py and bgc.ts
    const sources = [...models.match(/MIBIG_ANALOGUE_SOURCES = \(([^)]*)\)/)[1].matchAll(/"(\w+)"/g)].map((m) => m[1]);
    assert.deepStrictEqual(sources, ['knownclusterblast', 'reference_homology', 'funbgcs_entry']); // T598 added the third
    for (const source of sources) assert.ok(types.includes(`'${source}'`), `bgc.ts must name the source ${source}`);
    for (const status of ['chosen', 'none_eligible', 'not_assessed']) {
      assert.ok(types.includes(`'${status}'`) && dictionarySection(dictionary, 'MibigAnalogue').includes(`\`${status}\``), `${status} must be typed and documented`);
    }
    // the summary field is optional (a summary written before the card has none) and a view has to say "not recorded", never "no analogue"
    assert.match(types, /\n {2}mibig_analogue\?: MibigAnalogue \| null;/);
    assert.match(dictionarySection(dictionary, 'BgcAnnotationSummary'), /\| `mibig_analogue` \|[^\n]*`null` in a summary written by an earlier version/);
    // the three numbers and the feature type
    for (const [name, value] of [['mibig_entry_min_identity', '0.30'], ['mibig_entry_min_query_coverage', '0.25'], ['mibig_entry_query_coverage_basis', '"core"']]) {
      assert.match(defaults, new RegExp(`"${name}": ${value},`), `TOOL_DEFAULTS must hold ${name} ${value}`);
      assert.ok(dictionary.includes(`\`${name}\``), `the dictionary must name ${name}`);
    }
    // T523 (decision 61): the floor on matched genes is a TOOL_DEFAULTS number, named in the dictionary with the card that decided it
    assert.match(defaults, /"mibig_entry_min_matched_genes": 2,/, 'TOOL_DEFAULTS must hold mibig_entry_min_matched_genes 2');
    assert.ok(dictionary.includes('`mibig_entry_min_matched_genes`'), 'the dictionary must name mibig_entry_min_matched_genes');
    assert.match(dictionarySection(dictionary, 'mibig_entry_similarity'), /mibig_entry_min_matched_genes/, 'section 8.J1 must say the floor');
    assert.match(vocab, /\n {2}mibig_entry_similarity:\n {4}scope: \[bgc\]\n[^\n]*\n {4}emitters:\n {6}- \{card: T270, annotator: reference_homology, evidence_class: sequence_similarity\}/);
    // T598: the FunBGCs side of the same rule, its four numbers in TOOL_DEFAULTS, its feature type in the vocabulary and the dictionary
    for (const [name, value] of [['funbgcs_entry_min_identity', '0.30'], ['funbgcs_entry_min_matched_genes', '2'], ['funbgcs_entry_min_query_coverage', '0.25'], ['funbgcs_entry_query_coverage_basis', '"core"']]) {
      assert.match(defaults, new RegExp(`"${name}": ${value},`), `TOOL_DEFAULTS must hold ${name} ${value}`);
      assert.ok(dictionary.includes(`\`${name}\``), `the dictionary must name ${name}`);
    }
    assert.match(vocab, /\n {2}funbgcs_entry_similarity:\n {4}scope: \[bgc\]\n[^\n]*\n {4}emitters:\n {6}- \{card: T270, annotator: reference_homology, evidence_class: sequence_similarity\}/);
    assert.match(dictionarySection(dictionary, 'funbgcs_entry_similarity'), /funbgcs_entry_min_matched_genes/, 'the dictionary must say the floor of the FunBGCs rows');
    assert.match(dictionarySection(dictionary, 'funbgcs_entry_similarity'), /pairs_schema/, 'the dictionary must say the shape of the pairs T599 adopts');
    // a summary written before T598 has two keys per source record: typed as Partial, documented
    assert.match(types, /sources: Partial<Record<MibigAnalogueSourceName, boolean>>;/);
    assert.match(dictionarySection(dictionary, 'MibigAnalogue'), /A summary written by an earlier version has two sources/);
    // the export columns of the annotated BGC table are the ones the dictionary names
    const fields = models.slice(models.indexOf('BGC_ANNOTATION_EXPORT_FIELDS = ('), models.indexOf('def ec_support_words'));
    for (const [, column] of fields.matchAll(/"(annotation_mibig\w*)"/g)) {
      assert.ok(dictionary.includes(`\`${column}\``), `the dictionary must name the column ${column}`);
    }
    // no novelty claim anywhere in the typed contract of the analogue
    const analogue = types.slice(types.indexOf('export interface MibigAnalogueHit'), types.indexOf('export interface BgcAnnotationSummary'));
    assert.doesNotMatch(analogue.replace(/never (?:an identification or )?a novelty claim/g, ''), /novel/i);
  });

  // T599 (curated pack 2026-10-30): one synteny pair for the MIBiG hit and the FunBGCs rows, and the collinearity of a match, typed and documented in all three places
  it('should type and document the synteny pair of a curated match and its collinearity (T599)', () => {
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const defaults = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'defaults.py'), 'utf-8');
    const helper = fs.readFileSync(path.join(webDir, 'src', 'utils', 'syntenyPairs.ts'), 'utf-8');
    for (const entity of ['CuratedSyntenyPair', 'CuratedCollinearity']) {
      const fields = pydanticFields(models, entity);
      assert.ok(fields.length > 8, `${entity} has its fields`);
      assert.deepStrictEqual([...tsInterfaceFields(types, entity)].sort(), [...fields].sort(), `bgc.ts ${entity} must declare exactly the models.py fields`);
      const section = dictionarySection(dictionary, entity);
      for (const field of fields) assert.ok(section.includes(`\`${field}\``), `data dictionary ${entity} must document ${field}`);
    }
    // the shape and the bases are the same words in the model, the web reader and the dictionary
    const schema = models.match(/CURATED_SYNTENY_PAIR_SCHEMA = "([^"]+)"/)[1];
    assert.strictEqual(schema, 'funsuite-curated-synteny-pair/1');
    assert.ok(helper.includes(`export const CURATED_PAIR_SCHEMA = '${schema}';`), 'the web reader reads the schema the model writes');
    assert.ok(dictionary.includes(`\`${schema}\``), 'the dictionary names the schema');
    const bases = [...models.match(/CURATED_POSITION_BASES = \(([^)]*)\)/)[1].matchAll(/"(\w+)"/g)].map((m) => m[1]);
    assert.deepStrictEqual(bases, ['genbank', 'proteins_csv_order', 'kcb_data', 'mibig_protein_order']);
    assert.match(types, /export type CuratedPositionBasis = 'genbank' \| 'proteins_csv_order' \| 'kcb_data' \| 'mibig_protein_order';/);
    for (const basis of bases) assert.ok(dictionarySection(dictionary, 'CuratedSyntenyPair').includes(`\`${basis}\``), `the dictionary says what ${basis} is`);
    // a KnownClusterBlast hit carries the collinearity beside its metrics; its stored pairs keep their own fields
    assert.match(types, /\n {2}collinearity\?: CuratedCollinearity;/);
    assert.match(types, /derived_by\?: \{ coverage: string; one_to_one: string; eligibility: string; collinearity\?: string \};/);
    assert.match(dictionarySection(dictionary, 'MibigHit'), /\| `collinearity` \|/);
    // the one number of the rule is a TOOL_DEFAULTS number and is named in the dictionary and the job parameters
    assert.match(defaults, /"curated_collinearity_min_pairs": 3,/);
    assert.ok(dictionary.includes('`curated_collinearity_min_pairs`'));
    // the FunBGCs row documents its pairs in the one schema and its collinearity
    const row = dictionarySection(dictionary, 'funbgcs_entry_similarity');
    assert.match(row, /funsuite-curated-synteny-pair\/1/);
    assert.match(row, /collinearity/);
    assert.doesNotMatch(row.replace(/0-t598-draft/g, ''), /T599 defines the final shape/);
  });

  // T600 (curated pack 2026-10-30, board decisions 56 and 68): the curated match of a BGC (S1 to S4), its lookup and its records, typed and documented in all three places
  it('should type and document the curated match of a BGC, its lookup and its records (T600)', () => {
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const defaults = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'defaults.py'), 'utf-8');
    for (const entity of ['CuratedReferenceGene', 'CuratedMatchTaxon', 'CuratedMatchBackbone', 'CuratedMatchSourceRecord', 'CuratedMatchCompound', 'CuratedMatchRecord', 'CuratedMatchBrief', 'CuratedMatchLookup', 'CuratedMatch',
      // T601: the curated facts behind a match
      'CuratedEvidenceItem', 'CuratedBioactivity', 'CuratedMappedGene', 'CuratedModuleDomain', 'CuratedModule', 'CuratedBiosynthesis', 'CuratedGeneFunction', 'CuratedLocusEvidence', 'CuratedSourceFacts', 'CuratedMatchFacts']) {
      const fields = pydanticFields(models, entity);
      assert.ok(fields.length >= 3, `${entity} has its fields`);
      assert.deepStrictEqual([...tsInterfaceFields(types, entity)].sort(), [...fields].sort(), `bgc.ts ${entity} must declare exactly the models.py fields`);
      const section = dictionarySection(dictionary, entity);
      for (const field of fields) assert.ok(section.includes(`| \`${field}\` |`), `data dictionary ${entity} must document ${field}`);
    }
    // the summary carries the lookup and the match, in the three places
    for (const name of ['curated_match_lookup', 'curated_match']) {
      assert.ok(pydanticFields(models, 'BgcAnnotationSummary').includes(name), `models.py BgcAnnotationSummary has ${name}`);
      assert.match(types, new RegExp(`\\n {2}${name}\\?: \\w+ \\| null;`), `bgc.ts BgcAnnotationSummary has ${name}`);
      assert.ok(dictionarySection(dictionary, 'BgcAnnotationSummary').includes(`| \`${name}\` |`), `the dictionary documents ${name}`);
    }
    // the labels, their names, the sources and the roles are the same words in the model, the types and the dictionary
    const labels = [...models.match(/CURATED_MATCH_LABELS = \(([^)]*)\)/)[1].matchAll(/"(S\d)"/g)].map((m) => m[1]);
    assert.deepStrictEqual(labels, ['S1', 'S2', 'S3', 'S4']);
    assert.match(types, /export type CuratedMatchLabel = 'S1' \| 'S2' \| 'S3' \| 'S4';/);
    const names = [...models.match(/CURATED_MATCH_LABEL_NAMES = \{([^}]*)\}/)[1].matchAll(/"S\d": "(\w+)"/g)].map((m) => m[1]);
    assert.deepStrictEqual(names, ['same_cluster', 'orthologous_cluster', 'related_partial', 'weak']);
    assert.match(types, /export type CuratedMatchLabelName = 'same_cluster' \| 'orthologous_cluster' \| 'related_partial' \| 'weak';/);
    for (const name of names) assert.ok(dictionarySection(dictionary, 'CuratedMatch').includes(`\`${name}\``) || dictionarySection(dictionary, 'CuratedMatchRecord').includes(`\`${name}\``), `the dictionary names ${name}`);
    const roles = [...models.match(/CURATED_GENE_ROLES = \(([^)]*)\)/)[1].matchAll(/"(\w+)"/g)].map((m) => m[1]);
    assert.match(types, new RegExp(`export type CuratedGeneRole = ${roles.map((r) => `'${r}'`).join(' \\| ')};`));
    // the rule's numbers are a constant of the code, recorded with their version; the dictionary says where they are
    assert.match(defaults, /"curated_match": \{\n\s+"rule_version": "4",/); // 4 (T750): a supercluster is cut along its MIBiG entries; 3 (T737): the own-strain rule; 2 (T510): the RiPP exemption of the backbone check
    assert.ok(dictionary.includes('`TOOL_DEFAULTS["curated_match"]`') && dictionary.includes('`resources/curated_match/reference_gene_roles.yaml`'));
    // the export columns the annotated BGC table gains are documented
    for (const column of ['annotation_curated_match', 'annotation_curated_match_label', 'annotation_curated_match_known_cluster', 'annotation_curated_compounds']) {
      assert.ok(models.includes(`"${column}",`) && dictionary.includes(`\`${column}\``), `${column} is exported and documented`);
    }
  });

  // T601: the curated facts behind a match are exported as a table, one row per BGC x compound, and as three attributes of a BGC's GFF3 line
  it('should document the curated compound table and the GFF3 attributes of a curated match (T601)', () => {
    const exportPy = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'bgc_annotate', 'export.py'), 'utf-8');
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const columns = [...exportPy.match(/CURATED_COMPOUND_COLUMNS: tuple\[str, \.\.\.\] = \(([^)]*)\)/)[1].matchAll(/"(\w+)"/g)].map((m) => m[1]);
    assert.ok(columns.length >= 20 && columns.includes('inchikey') && columns.includes('smiles') && columns.includes('references'));
    assert.ok(dictionary.includes('`exports/fungi_bgc_curated_compounds.tsv`'), 'the dictionary names the table');
    for (const column of columns) assert.ok(dictionary.includes(`\`${column}\``), `the dictionary names the column ${column}`);
    for (const attribute of ['curated_match', 'curated_match_label', 'curated_compounds']) {
      assert.ok(models.includes(`("${attribute}", "annotation_`), `models.py writes the GFF3 attribute ${attribute}`);
      assert.ok(dictionary.includes(`\`${attribute}\``), `the dictionary names the GFF3 attribute ${attribute}`);
    }
    // an S4 record stores no compound and no fact: the contract refuses it and the dictionary says so
    assert.match(models, /an S4 record stores no compound and no curated fact/);
    assert.match(dictionarySection(dictionary, 'CuratedMatchCompound'), /an S4 record no compound/);
  });

  it('should read MIBiG hit scores through the shared helper, never the raw field', () => {
    const srcDir = path.join(webDir, 'src');
    const offenders = [];
    const walk = (dir) => {
      for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) {
          if (entry.name !== 'tests') walk(full);
        } else if (/\.tsx?$/.test(entry.name) && entry.name !== 'mibigScore.ts' && entry.name !== 'bgc.ts') {
          const text = fs.readFileSync(full, 'utf-8');
          if (/mibig_top_hit[^\n]*\.similarity/.test(text)) {
            offenders.push(path.relative(webDir, full));
          }
        }
      }
    };
    walk(srcDir);
    assert.deepStrictEqual(
      offenders,
      [],
      `read mibig_top_hit scores via mibigHitScore() from utils/mibigScore: ${offenders.join(', ')}`
    );
  });

  // Records written before T23 keep their old keys and load unchanged (data dictionary section 0);
  // only a hit that carries the new FunSuite score must also declare where that score came from.
  it('should label every FunSuite-scored MIBiG hit with its heuristic provenance', { skip: skipReason }, () => {
    const data = JSON.parse(fs.readFileSync(samplePath, 'utf-8'));
    for (const bgc of data.bgcs) {
      const hit = bgc.mibig_top_hit;
      if (!hit || !('funsuite_synteny_score' in hit)) continue;
      assert.strictEqual(
        hit.method,
        'funsuite-heuristic:mibig-synteny',
        `${bgc.consolidated_id}.mibig_top_hit carries a FunSuite score without its method label`
      );
    }
  });

  // T134: `mibig_top_hit` holds a MIBiG accession only, and FunBGCeX's own entry is in its own
  // field. A report written before T134 has no `funbgcs_similar_bgc` key at all and may still hold
  // the FunBGCs entry in `mibig_top_hit` (the views read it as the FunBGCs entry it is).
  it('should keep FunBGCs ids out of mibig_top_hit and in funbgcs_similar_bgc', { skip: skipReason }, () => {
    const data = JSON.parse(fs.readFileSync(samplePath, 'utf-8'));
    for (const bgc of data.bgcs) {
      const id = bgc.consolidated_id;
      const entry = bgc.funbgcs_similar_bgc;
      if (entry) {
        assert.ok(isFunbgcsAccession(entry.accession), `${id}.funbgcs_similar_bgc.accession is not a FunBGCs id: ${entry.accession}`);
        assert.strictEqual(typeof entry.description, 'string', `${id}.funbgcs_similar_bgc.description`);
        assert.ok(entry.similarity === null || entry.similarity === undefined || typeof entry.similarity === 'number');
      }
      if ('funbgcs_similar_bgc' in bgc) {
        assert.ok(
          !isFunbgcsAccession(bgc.mibig_top_hit?.accession),
          `${id}.mibig_top_hit holds the FunBGCs entry ${bgc.mibig_top_hit?.accession}`
        );
      }
    }
  });

  // T106: the Chemical Classification step copies the hit's KnownClusterBlast `cluster_type` (a biosynthetic class) into
  // `mibig_chemical_class`, unchanged; a null class carries its reason. Records written before
  // T106 have neither the class nor the reason (`null` everywhere) and are left out.
  it('should hold the MIBiG hit\'s cluster_type in mibig_chemical_class, or say why it is null', { skip: skipReason }, () => {
    const data = JSON.parse(fs.readFileSync(samplePath, 'utf-8'));
    for (const bgc of data.bgcs) {
      const cc = bgc.chemical_classification;
      if (!cc) continue;
      const id = `${bgc.consolidated_id}.chemical_classification`;
      const reason = cc.metadata?.mibig_chemical_class_reason;
      if (cc.mibig_chemical_class) {
        assert.strictEqual(cc.mibig_chemical_class, bgc.mibig_top_hit?.cluster_type, `${id} is not the hit's cluster_type`);
      } else if (reason !== undefined) {
        assert.strictEqual(typeof reason, 'string', `${id} has a null MIBiG class and no reason`);
        assert.ok(
          !bgc.mibig_top_hit?.cluster_type || reason.startsWith('MIBiG hit not read'),
          `${id} dropped the cluster_type ${bgc.mibig_top_hit?.cluster_type}`
        );
      }
    }
  });

  // A hit carrying KnownClusterBlast score parts came from antiSMASH itself or from
  // mibig_blast.py's port of its scoring; nothing else may present them.
  it('should label every KnownClusterBlast-scored MIBiG hit with one of its two producers', { skip: skipReason }, () => {
    const data = JSON.parse(fs.readFileSync(samplePath, 'utf-8'));
    for (const bgc of data.bgcs) {
      const hit = bgc.mibig_top_hit;
      if (!hit || !('synteny_score' in hit)) continue;
      assert.match(
        String(hit.method),
        /^upstream:(?:antiSMASH|antismash-kcb-algorithm)@\S+$/,
        `${bgc.consolidated_id}.mibig_top_hit carries KnownClusterBlast scores without a KnownClusterBlast method label`
      );
    }
  });

  // T164: a synteny pair holds the same fields in its three places (the producers, `bgc.ts`, the data dictionary),
  // so the reference gene's position cannot be written by one and unknown to the others.
  it('should produce, type and document the same synteny pair fields, with the reference position in the reference cluster frame', () => {
    const pairFields = ['source_locus', 'target_locus', 'identity', 'target_start', 'target_end', 'target_strand'];
    const producer = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'mibig_blast.py'), 'utf-8');
    const record = producer.slice(producer.indexOf('def kcb_pair_record('));
    const returned = record.slice(record.indexOf('    return {'), record.indexOf('\n    }', record.indexOf('    return {')));
    assert.deepStrictEqual([...returned.matchAll(/^ {8}"(\w+)":/gm)].map((m) => m[1]), pairFields);
    // the antiSMASH parser builds its pairs through the same function: one record, one conversion of "+" / "-"
    const parser = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'parsers', 'antismash.py'), 'utf-8');
    assert.match(parser, /from \.\.\.mibig_blast import kcb_pair_record/);
    assert.match(parser, /subject\.get\("start"\),\s+subject\.get\("end"\),\s+subject\.get\("strand"\),/);
    assert.match(producer, /subject\.perc_ident, subject\.start, subject\.end, subject\.strand/);
    assert.match(producer, /\{"\+": 1, "-": -1\}/, 'the strand is converted in one place');

    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const block = types.slice(types.indexOf('  synteny_genes?: Array<{'));
    const declared = block.slice(0, block.indexOf('  }>;'));
    assert.deepStrictEqual([...declared.matchAll(/^ {4}(\w+)\??:/gm)].map((m) => m[1]), pairFields);
    for (const optional of ['target_start', 'target_end', 'target_strand']) {
      assert.match(declared, new RegExp(`^ {4}${optional}\\?: number \\| null;`, 'm'), `${optional} is optional: a report written before T164 has none`);
    }
    assert.match(declared, /REFERENCE CLUSTER's own frame/);

    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const row = dictionarySection(dictionary, 'MibigHit').split('\n').find((line) => line.startsWith('| `synteny_genes` |'));
    assert.ok(row, 'the dictionary documents synteny_genes');
    for (const field of pairFields) assert.ok(row.includes(`\`${field}\``), `the dictionary row names ${field}`);
    assert.match(row, /1-based inclusive/);
    assert.match(row, /reference cluster's own frame/);
    assert.match(row, /not MIBiG record coordinates/);
  });

  // T159, T164: the report records what KnownClusterBlast scored (query CDS, reference locus tag, identity) and, since
  // T164, where upstream puts the reference gene. A report written before T164 has the first three only and the tab draws
  // a ladder; one written since has all six on every pair of a hit (or none of the three position fields, never some)
  // and the tab draws the matched reference genes to scale. A pair is tied to the gene it names by locus tag and to no
  // other; one whose query gene is not in the BGC is listed as such.
  it('should record each synteny pair completely or not at all, and tie it to its own gene', { skip: skipReason }, () => {
    const data = JSON.parse(fs.readFileSync(samplePath, 'utf-8'));
    const BASE = ['identity', 'source_locus', 'target_locus'];
    const POSITION = ['target_end', 'target_start', 'target_strand'];
    for (const bgc of data.bgcs) {
      const hit = knownClusterHit(bgc);
      const pairs = hit?.synteny_genes ?? [];
      for (const pair of pairs) {
        const keys = Object.keys(pair).sort();
        assert.ok(
          JSON.stringify(keys) === JSON.stringify(BASE) || JSON.stringify(keys) === JSON.stringify([...BASE, ...POSITION].sort()),
          `${bgc.consolidated_id}: a pair holds source_locus, target_locus and identity, with all three target_* fields or none (got ${keys})`
        );
      }
      const withPosition = pairs.filter((pair) => 'target_start' in pair);
      assert.ok(
        withPosition.length === 0 || withPosition.length === pairs.length,
        `${bgc.consolidated_id}: the pairs of one hit are all written by one producer (${withPosition.length} of ${pairs.length} carry a position)`
      );
      for (const pair of withPosition) {
        // upstream's own values: a pair that has them has them whole, 1-based, in order and on a strand
        const position = referencePosition(pair);
        assert.ok(position, `${bgc.consolidated_id}: ${pair.source_locus} -> ${pair.target_locus} holds an incomplete or impossible reference position`);
        assert.ok([1, -1].includes(pair.target_strand) && position.start >= 1 && position.end >= position.start);
      }
      const { placed, unplaced } = syntenyLadder(bgc.genes, pairs);
      assert.strictEqual(placed.length + unplaced.length, pairs.length, `${bgc.consolidated_id}: every pair is drawn or listed`);
      const view = referenceView(pairs, placed);
      assert.strictEqual(
        view.mode === 'scale',
        pairs.length > 0 && withPosition.length === pairs.length && placed.length > 0,
        `${bgc.consolidated_id}: the tab draws to scale exactly when every pair has a position`
      );
      const known = new Set(bgc.genes.map((g) => g.locus_tag));
      for (const { gene, pair } of placed) {
        assert.strictEqual(gene.locus_tag, pair.source_locus, `${bgc.consolidated_id}: ${pair.source_locus} is drawn as another gene`);
      }
      for (const { pair } of unplaced) {
        assert.ok(!known.has(pair.source_locus), `${bgc.consolidated_id}: ${pair.source_locus} is a gene of the BGC but was not tied to it`);
      }
    }
  });
});


// T431: `metadata.mibig_blast` and `metadata.corefinder` are typed in the three places, like `metadata.bigscape` (T64).
describe('the BGC Mining run records are typed in models.py, bgc.ts and the data dictionary (T431)', () => {
  const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
  const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
  const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');

  it('declares the same fields of MibigBlastMetadata and CorefinderMetadata and documents each one', () => {
    for (const entity of ['MibigBlastMetadata', 'CorefinderMetadata']) {
      const fields = pydanticFields(models, entity);
      assert.ok(fields.length > 0, `no fields found for ${entity} in models.py`);
      assert.deepStrictEqual([...tsInterfaceFields(types, entity)].sort(), [...fields].sort(), `bgc.ts ${entity} must declare exactly the models.py fields`);
      const section = dictionarySection(dictionary, entity);
      for (const field of fields) assert.ok(section.includes(`| \`${field}\` |`), `data dictionary ${entity} must document ${field}`);
    }
    assert.match(models, /if value\.get\("mibig_blast"\) is not None:\s*MibigBlastMetadata\.model_validate\(value\["mibig_blast"\]\)/, 'the report checks the record when it loads');
    assert.match(models, /if value\.get\("corefinder"\) is not None:\s*CorefinderMetadata\.model_validate\(value\["corefinder"\]\)/);
  });

  // T444 (board decision 77): whether the MIBiG search covered each BGC. models.py declares the three entities, bgc.ts types them, the dictionary (§2.L-N) documents
  // them, and the real producer's records (`mibigBgcSearch.records.json`) carry exactly the declared fields. A report written before it loads without the key.
  it('types and documents the MIBiG search\'s status for each BGC and the CDS it could not translate (T444)', () => {
    for (const entity of ['MibigBgcSearch', 'MibigPredictionSearch', 'MibigUntranslatableCds']) {
      const fields = pydanticFields(models, entity);
      assert.ok(fields.length > 0, `no fields found for ${entity} in models.py`);
      assert.deepStrictEqual([...tsInterfaceFields(types, entity)].sort(), [...fields].sort(), `bgc.ts ${entity} must declare exactly the models.py fields`);
      const section = dictionarySection(dictionary, entity);
      for (const field of fields) assert.ok(section.includes(`| \`${field}\` |`), `data dictionary ${entity} must document ${field}`);
    }
    assert.ok(pydanticFields(models, 'ConsolidatedBGC').includes('mibig_search'), 'models.py: ConsolidatedBGC carries mibig_search');
    assert.ok(tsInterfaceFields(types, 'ConsolidatedBGC').includes('mibig_search'), 'bgc.ts: ConsolidatedBGC carries mibig_search');
    assert.match(dictionarySection(dictionary, 'ConsolidatedBGC'), /\| `mibig_search` \| `MibigBgcSearch \\\| null` \| No \|[^\n]*"not recorded"/);
    // the tool prediction carries it (set by the search), the consolidated BGC rolls it up, and the evidence of a prediction never holds it twice
    const base = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'parsers', 'base.py'), 'utf-8');
    assert.match(base, /^ {4}mibig_search: MibigPredictionSearch \| None = None$/m, 'RawBGC carries the prediction\'s status');
    assert.doesNotMatch(base.slice(base.indexOf('def to_evidence')), /mibig_search/, 'to_evidence leaves it out');
    assert.match(fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'merger.py'), 'utf-8'), /mibig_search=rollup_mibig_search\(predictions\),/);
    // the three states are the same words in the three places
    assert.match(models, /MibigSearchState = Literal\["searched", "no_query_proteins", "skipped_parser_hit"\]/);
    assert.match(types, /export type MibigSearchState = 'searched' \| 'no_query_proteins' \| 'skipped_parser_hit';/);
    for (const word of ['searched', 'no_query_proteins', 'skipped_parser_hit']) assert.ok(dictionarySection(dictionary, 'MibigPredictionSearch').includes(`\`${word}\``), `the dictionary names ${word}`);
    // the status is FunSuite's own account: its method is a heuristic label, written in the contract
    assert.match(models, /MIBIG_SEARCH_STATUS_METHOD = heuristic_method\("mibig-search-status"\)/);
    assert.match(dictionarySection(dictionary, 'MibigBgcSearch'), /`funsuite-heuristic:mibig-search-status`/);
  });

  it('reads the records the real search wrote: the keys are the declared fields, and a report written before it has none (T444)', () => {
    const records = JSON.parse(fs.readFileSync(path.join(webDir, 'src', 'tests', 'mibigBgcSearch.records.json'), 'utf-8'));
    const bgc = new Set(pydanticFields(models, 'MibigBgcSearch'));
    const prediction = new Set(pydanticFields(models, 'MibigPredictionSearch'));
    const cds = new Set(pydanticFields(models, 'MibigUntranslatableCds'));
    let seen = 0;
    for (const [name, record] of Object.entries(records)) {
      const search = record.mibig_search;
      for (const field of Object.keys(search)) assert.ok(bgc.has(field), `${name}: mibig_search.${field} is not a declared field`);
      assert.ok(['searched', 'no_query_proteins', 'skipped_parser_hit'].includes(search.status), `${name}: status`);
      assert.match(search.method, METHOD_LABEL_PATTERN);
      for (const one of search.predictions) {
        seen += 1;
        for (const field of Object.keys(one)) assert.ok(prediction.has(field), `${name}: predictions[].${field} is not a declared field`);
        for (const item of one.untranslatable_cds) for (const field of Object.keys(item)) assert.ok(cds.has(field), `${name}: untranslatable_cds[].${field} is not a declared field`);
      }
      // the roll-up of one prediction is that prediction's own status (and a not-searched BGC says why)
      assert.strictEqual(search.status, search.predictions[0].status, name);
      assert.strictEqual(search.status === 'no_query_proteins', typeof search.reason === 'string' && search.reason.length > 0, `${name}: a reason exactly when nothing was searched`);
    }
    assert.strictEqual(seen, 4);
    // an older report: the key is absent, which the type allows (optional), and nothing reads it as "not searched"
    assert.match(types, /mibig_search\?: MibigBgcSearch \| null;/);
  });

  // T614: with Gene Prediction BGC Annotate annotates every protein Gene Prediction kept; the genes no BGC lists and CoreFinder's per-sequence record are typed and documented in all three places
  it('types and documents the genes outside every BGC (T614) and has no CoreFinder run over a sequence (T823)', () => {
    // an OutsideBgcGene adds `scaffold` to the GeneFeature it extends, in both places: the interface is read here as `extends GeneFeature`
    const extended = (name) => {
      const start = types.indexOf(`export interface ${name} extends GeneFeature {`);
      assert.ok(start >= 0, `bgc.ts must declare ${name} as an extension of GeneFeature`);
      return [...types.slice(start, types.indexOf('\n}', start)).matchAll(/^ {2}(\w+)\??:/gm)].map((m) => m[1]);
    };
    for (const entity of ['OutsideBgcGene']) {
      const fields = pydanticFields(models, entity);
      assert.ok(fields.length > 0, `no fields found for ${entity} in models.py`);
      assert.deepStrictEqual([...(entity === 'OutsideBgcGene' ? extended(entity) : tsInterfaceFields(types, entity))].sort(), [...fields].sort(), `bgc.ts ${entity} must declare exactly the models.py fields`);
      const section = dictionarySection(dictionary, entity);
      for (const field of fields) assert.ok(section.includes(`| \`${field}\` |`), `data dictionary ${entity} must document ${field}`);
    }
    assert.match(types, /export interface OutsideBgcGene extends GeneFeature \{/, 'an OutsideBgcGene is a GeneFeature with the record it lies on');
    assert.match(models, /class OutsideBgcGene\(GeneFeature\):/, 'models.py: the same');
    // CoreFinder reads the cluster GenBank of a BGC a detector called and never a whole sequence (T823): its record has no per-sequence run and no scope
    assert.ok(!pydanticFields(models, 'CorefinderMetadata').includes('sequences') && !pydanticFields(models, 'CorefinderMetadata').includes('scope'));
    assert.ok(!/CorefinderSequenceRun|CorefinderWindow/.test(models) && !/CorefinderSequenceRun|CorefinderWindow/.test(types));
    // the key is written only for a Gene Prediction input or a genome consolidated with --every-gene: any other report keeps its bytes (the model leaves it out of every dump)
    assert.match(models, /def _omit_genes_outside_bgcs_when_not_recorded/);
    // a genome asked for every gene records the genes no BGC lists and what the genome is, under one key of the metadata that the dictionary, the types and the writer all name
    assert.match(models, /\nEVERY_GENE_KEY = "every_gene"\n/);
    assert.ok(dictionary.includes('`every_gene` (`{"sequences": <records of the input>, "length_bp": <their lengths added>, "genes": <distinct locus tags>}`'), 'the dictionary documents metadata.every_gene');
    assert.ok(dictionary.includes('consolidate --every-gene'), 'the dictionary names the switch');
    assert.match(types, /`metadata\.every_gene` `\{ sequences, length_bp, genes \}`/, 'bgc.ts says what the key holds');
    const etl = fs.readFileSync(path.join(repoRoot, 'src/funsuite_bgc_np/consolidation/etl.py'), 'utf8');
    assert.match(etl, /genes_outside_bgcs=self\.merger\.genes_outside_bgcs\(assembly_recs, consolidated\) if \(step_0 or every_gene\) else None/, 'the writer records them for Gene Prediction or when asked');
    assert.match(etl, /if every_gene:[^\n]*\n\s+report\.metadata\[EVERY_GENE_KEY\]/, 'and writes the record only then');
  });

  it('reads the records the real consolidation wrote: the keys of every scenario are the declared fields', async () => {
    const { scenarios } = await import('./miningScenarios.mjs');
    const mibig = new Set(pydanticFields(models, 'MibigBlastMetadata'));
    const corefinder = new Set(pydanticFields(models, 'CorefinderMetadata'));
    const bigscape = new Set(pydanticFields(models, 'BigscapeMetadata'));
    let seen = 0;
    for (const [name, report] of Object.entries(scenarios)) {
      for (const [key, fields] of [['mibig_blast', mibig], ['corefinder', corefinder], ['bigscape', bigscape]]) {
        const record = report.metadata[key];
        if (!record) continue;
        seen += 1;
        for (const field of Object.keys(record)) assert.ok(fields.has(field), `${name}: metadata.${key}.${field} is not a declared field`);
        assert.ok(['completed', 'skipped', 'failed'].includes(record.status), `${name}: ${key} status`);
      }
    }
    assert.ok(seen >= 12, 'the scenarios carry the records');
    // the sentence of a skipped run is the producer's constant, and the dictionary names it
    assert.strictEqual(scenarios.nomibig.metadata.mibig_blast.reason, 'the MIBiG search was skipped on request (--skip-mibig-blast)');
    assert.strictEqual(scenarios.nobigscape.metadata.bigscape.reason, 'BiG-SCAPE was skipped on request (--skip-bigscape)');
    assert.ok(dictionary.includes('the MIBiG search was skipped on request (--skip-mibig-blast)'));
    assert.ok(dictionary.includes('BiG-SCAPE was skipped on request (--skip-bigscape)'));
  });
});

// T432 (board decision 52): the dataset carries how BGC Annotate's run ended (`metadata.bgc_annotate`: the report's tool runs with their recorded
// reasons), because the summaries on the genes and BGCs say nothing of why an annotator did not run. models.py declares the three entities, bgc.ts
// types them, the dictionary (§8.O) documents them, and the server's merge writes the key the web reads.
describe('The dataset records how BGC Annotate\'s run ended, in all three places (T432)', () => {
  const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
  const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
  const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
  const runner = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'server', 'pipeline_runner.py'), 'utf-8');
  const helper = fs.readFileSync(path.join(webDir, 'src', 'utils', 'annotationRecord.ts'), 'utf-8');

  it('types and documents the three entities exactly as models.py declares them', () => {
    for (const entity of ['AnnotationRunState', 'AnnotationSummariesNotPlaced', 'BgcAnnotateStates']) {
      const fields = pydanticFields(models, entity);
      assert.ok(fields.length > 0, `no fields found for ${entity} in models.py`);
      assert.deepStrictEqual([...tsInterfaceFields(types, entity)].sort(), [...fields].sort(), `bgc.ts ${entity} must declare exactly the models.py fields`);
      const section = dictionarySection(dictionary, 'BgcAnnotateStates');
      for (const field of fields) assert.ok(section.includes(`\`${field}\``), `data dictionary §8.O must document ${entity}.${field}`);
    }
  });

  it('copies only what a view needs of a tool run, and the key is one word in the server, the helper and the dictionary', () => {
    assert.deepStrictEqual(pydanticFields(models, 'AnnotationRunState'), ['annotator', 'tool', 'status', 'reason', 'tool_version', 'keys_searched', 'keys_with_rows']);
    for (const left of ['command', 'inputs', 'databases', 'wall_time_s']) assert.ok(!pydanticFields(models, 'AnnotationRunState').includes(left), `${left} stays in the report`);
    assert.match(runner, /BGC_ANNOTATE_STATES_KEY = "bgc_annotate"/);
    assert.match(runner, /metadata\[BGC_ANNOTATE_STATES_KEY\] = bgc_annotate_states\(annotate_report, missing_bgcs, missing_genes\)\.model_dump\(mode="json"\)/);
    assert.match(helper, /const raw = isObject\(metadata\) \? metadata\.bgc_annotate : undefined;/);
    assert.ok(dictionarySection(dictionary, 'BgcAnnotateStates').includes('`metadata.bgc_annotate`'));
    // the status words are the report's (`done`, `failed`, `not_requested`) in all three places
    assert.match(models, /AnnotationToolRunStatus = Literal\["done", "failed", "not_requested"\]/);
    assert.ok(types.includes("status: 'done' | 'failed' | 'not_requested';"));
    assert.match(helper, /TOOL_RUN_WORDS = \{ done: 'Ran', failed: 'Failed', not_requested: 'Not requested' \} as const;/);
  });

  it('is built from a real report: the three states of the real trees reach the dataset with the report\'s own reasons', () => {
    const scenarios = JSON.parse(fs.readFileSync(path.join(__dirname, 'annotateStates.scenarios.json'), 'utf-8'));
    for (const [name, scenario] of Object.entries(scenarios)) {
      const digest = scenario.metadata.bgc_annotate;
      if (name === 'norecord') {
        assert.strictEqual(digest, undefined, 'a sample with no BGC Annotate report has no record');
        continue;
      }
      assert.deepStrictEqual(Object.keys(digest).sort(), ['not_placed', 'reconciliation_version', 'status', 'tool_runs'], name);
      for (const run of digest.tool_runs) {
        assert.deepStrictEqual(Object.keys(run).sort(), [...pydanticFields(models, 'AnnotationRunState')].sort(), `${name}: ${run.annotator}`);
        assert.ok(['done', 'failed', 'not_requested'].includes(run.status));
        assert.strictEqual(run.status === 'done', run.reason === null, `${name}: ${run.annotator} gives a reason exactly when it did not run`);
      }
    }
    assert.ok(scenarios.failed.metadata.bgc_annotate.tool_runs.some((run) => run.annotator === 'merops' && run.status === 'failed' && /DIAMOND blastp on MEROPS failed/.test(run.reason)));
  });
});

// T791: the dataset carries the names of the families a gene or BGC summary cites (`metadata.reconciliation.family_names`: BGC Annotate's own record, derived after reconciliation from every row of the
// run and the package's list of regulator families, copied by the server's merge). models.py declares the two entities, bgc.ts types them, the dictionary (§8.P) documents them, and
// `utils/familyNames.ts` is the one reader of the key.
describe('The dataset names the families the summaries cite, in all three places (T791)', () => {
  const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
  const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
  const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
  const server = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'server', 'pipeline_runner.py'), 'utf-8');
  const producer = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'bgc_annotate', 'family_names.py'), 'utf-8');
  const helper = fs.readFileSync(path.join(webDir, 'src', 'utils', 'familyNames.ts'), 'utf-8');
  const record = JSON.parse(fs.readFileSync(path.join(__dirname, 'familyNames.records.json'), 'utf-8'));
  const kinds = (source, pattern) => [...(source.match(pattern)?.[1] ?? '').matchAll(/["']([^"']+)["']/g)].map((m) => m[1]);

  it('declares the same fields of FamilyNameEntry and FamilyNamesRecord in models.py and bgc.ts and documents each one', () => {
    assert.deepStrictEqual(pydanticFields(models, 'FamilyNameEntry'), ['id', 'kind', 'name', 'source', 'release', 'parent', 'status', 'catalytic_type', 'clan']);
    assert.deepStrictEqual(pydanticFields(models, 'FamilyNamesRecord'), ['method', 'rule_version', 'families']);
    for (const entity of ['FamilyNameEntry', 'FamilyNamesRecord']) {
      const fields = pydanticFields(models, entity);
      assert.deepStrictEqual([...tsInterfaceFields(types, entity)].sort(), [...fields].sort(), `bgc.ts ${entity} must declare exactly the models.py fields`);
      const section = dictionarySection(dictionary, entity);
      const documented = [...section.matchAll(/^\| `(\w+)` \|/gm)].map((m) => m[1]);
      for (const field of fields) assert.ok(documented.includes(field), `data dictionary §8.P must document ${entity}.${field}`);
    }
  });

  it('names the kinds once in models.py, bgc.ts, the producer, the reader and the dictionary', () => {
    const python = kinds(models, /\nFamilyNameKind = Literal\[([^\]]*)\]/);
    assert.deepStrictEqual(kinds(types, /export type FamilyNameKind =([^;]*);/), python);
    assert.deepStrictEqual(kinds(producer, /KIND_ORDER: tuple\[FamilyNameKind, \.\.\.\] = \(([^)]*)\)/), python);
    assert.deepStrictEqual(kinds(helper, /FAMILY_NAME_KINDS: readonly FamilyNameKind\[\] = \[([^\]]*)\]/), python);
    const section = dictionarySection(dictionary, 'FamilyNameEntry');
    for (const kind of python) assert.ok(section.includes(`\`${kind}\``), `data dictionary §8.P names the kind ${kind}`);
    assert.strictEqual(python.length, 6);
  });

  it('is one key of metadata.reconciliation in the producer, the server\'s merge and the one reader', () => {
    assert.match(producer, /FAMILY_NAMES_SUMMARY_KEY = "family_names"/);
    assert.match(server, /from \.\.bgc_annotate\.family_names import FAMILY_NAMES_SUMMARY_KEY/);
    assert.match(server, /\(FAMILY_NAMES_SUMMARY_KEY, family_names\)/);
    assert.match(server, /names = reconciliation\.get\(FAMILY_NAMES_SUMMARY_KEY\) if isinstance\(reconciliation, dict\) else None/);
    assert.match(helper, /const record = isObject\(reconciliation\) \? reconciliation\.family_names : undefined;/);
    assert.ok(dictionarySection(dictionary, 'FamilyNamesRecord').includes('`metadata.reconciliation.family_names`'));
  });

  it('holds in the real record of the kept Fusarium run: every key a declared field, every kind a word of the contract, a parent that is in the record', () => {
    const fields = pydanticFields(models, 'FamilyNameEntry');
    const words = kinds(types, /export type FamilyNameKind =([^;]*);/);
    assert.deepStrictEqual(Object.keys(record.family_names).sort(), [...pydanticFields(models, 'FamilyNamesRecord')].sort());
    const ids = new Set(record.family_names.families.map((e) => e.id));
    for (const e of record.family_names.families) {
      assert.deepStrictEqual(Object.keys(e).sort(), [...fields].sort(), e.id);
      assert.ok(words.includes(e.kind), `${e.id}: ${e.kind}`);
      assert.ok(e.parent === null || ids.has(e.parent), `${e.id}: its parent ${e.parent} is in the record`);
      assert.ok(e.status === null || ['current', 'deleted'].includes(e.status), `${e.id}: ${e.status}`);
    }
    assert.strictEqual(record.family_names.method, 'funsuite-heuristic:family-names');
    assert.ok(record.family_names.families.every((e) => e.kind !== 'cazy_class' || e.name !== null), 'the six CAZy classes are always named');
  });
});

// T792: the dataset carries the GO terms of the genes counted by GO slim and tested for over-representation (`metadata.reconciliation.go_terms`: BGC Annotate's own record, derived after
// reconciliation from the stamped GO rows of eggNOG-mapper and InterProScan, copied by the server's merge). models.py declares the entities, bgc.ts types them, the dictionary (§8.Q) documents them,
// and `utils/goTerms.ts` is the one reader of the key.
describe('The dataset carries the GO terms of the genes, counted by GO slim and tested, in all three places (T792)', () => {
  const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
  const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
  const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
  const server = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'server', 'pipeline_runner.py'), 'utf-8');
  const producer = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'bgc_annotate', 'go_summary.py'), 'utf-8');
  const runner = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'bgc_annotate', 'runner.py'), 'utf-8');
  const defaults = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'defaults.py'), 'utf-8');
  const helper = fs.readFileSync(path.join(webDir, 'src', 'utils', 'goTerms.ts'), 'utf-8');
  const records = JSON.parse(fs.readFileSync(path.join(__dirname, 'goTerms.records.json'), 'utf-8')).records;
  const ENTITIES = ['GoTermsRecord', 'GoRowCounts', 'GoTermsParameters', 'GoGroupTest', 'GoTermTest', 'GoSlimCounts', 'GoSlimTerm'];
  const words = (source, pattern, quote) => [...(source.match(pattern)?.[1] ?? '').matchAll(new RegExp(`${quote}([^${quote}]+)${quote}`, 'g'))].map((m) => m[1]);

  it('declares the same fields of each entity in models.py and bgc.ts and documents each one', () => {
    assert.deepStrictEqual(pydanticFields(models, 'GoTermsRecord'), [
      'method', 'rule_version', 'status', 'reason', 'kind', 'reference_set', 'go_release', 'go_data_version', 'ontology_sha256', 'sources', 'rows', 'genes', 'annotated_genes', 'parameters', 'tests', 'slim',
    ]);
    assert.deepStrictEqual(pydanticFields(models, 'GoTermTest'), ['id', 'name', 'namespace', 'group_genes', 'group_size', 'set_genes', 'set_size', 'p', 'p_adjusted', 'lead']);
    for (const entity of ENTITIES) {
      const fields = pydanticFields(models, entity);
      assert.deepStrictEqual([...tsInterfaceFields(types, entity)].sort(), [...fields].sort(), `bgc.ts ${entity} must declare exactly the models.py fields`);
      const section = dictionarySection(dictionary, entity);
      // a row names one field (`reason`) or several that share its description (`id`, `name`, `namespace`)
      const documented = [...section.matchAll(/^\| ((?:`\w+`(?:, )?)+) \|/gm)].flatMap((m) => [...m[1].matchAll(/`(\w+)`/g)].map((x) => x[1]));
      for (const field of fields) assert.ok(documented.includes(field), `data dictionary §8.Q must document ${entity}.${field}`);
    }
  });

  it('names the words once in models.py, bgc.ts and the dictionary', () => {
    for (const name of ['GoTermsStatus', 'GoInputKind', 'GoReferenceSet', 'GoGroupKind', 'GoNamespace']) {
      const python = words(models, new RegExp(`\\n${name} = Literal\\[([^\\]]*)\\]`), '"');
      assert.ok(python.length >= 2, `models.py names ${name}`);
      assert.deepStrictEqual(words(types, new RegExp(`export type ${name} =([^;]*);`), "'"), python, name);
      const section = dictionarySection(dictionary, 'GoTermsRecord');
      for (const word of python) assert.ok(section.includes(`\`${word}\``), `data dictionary §8.Q names ${word} (${name})`);
    }
  });

  it('is one key of metadata.reconciliation in the producer, the runner, the server\'s merge and the one reader', () => {
    assert.match(producer, /GO_TERMS_SUMMARY_KEY = "go_terms"/);
    assert.match(runner, /result\.summary\[GO_TERMS_SUMMARY_KEY\] = _go_terms\(scope, runs, rows_by_key\)\.model_dump\(mode="json"\)/);
    assert.match(server, /from \.\.bgc_annotate\.go_summary import GO_TERMS_SUMMARY_KEY/);
    assert.match(server, /\(GO_TERMS_SUMMARY_KEY, go_terms\)/);
    assert.match(server, /terms = reconciliation\.get\(GO_TERMS_SUMMARY_KEY\) if isinstance\(reconciliation, dict\) else None/);
    assert.match(helper, /const \{ go_terms: block \} = isObject\(metadata\.reconciliation\)/);
    assert.ok(dictionarySection(dictionary, 'GoTermsRecord').includes('`metadata.reconciliation.go_terms`'));
  });

  it('states the numbers once, in TOOL_DEFAULTS, the record\'s parameters and the dictionary', () => {
    const block = defaults.match(/"go_enrichment": \{([^}]*)\}/)?.[1] ?? '';
    const numbers = Object.fromEntries([...block.matchAll(/"(\w+)": ("?[\w.]+"?)/g)].map((m) => [m[1], JSON.parse(m[2])]));
    assert.deepStrictEqual(numbers, { alpha: 0.05, min_genes_genome: 3, min_genes_sequence: 2, slim_subset: 'goslim_yeast', lowest_listed: 6 });
    for (const tag of ['genome_fusarium', 'starship_example', 'starship_typical']) {
      const p = records[tag].go_terms.parameters;
      const expectedMin = records[tag].go_terms.kind === 'genome' ? numbers.min_genes_genome : numbers.min_genes_sequence;
      assert.deepStrictEqual([p.alpha, p.min_genes, p.slim_subset, p.lowest_listed], [numbers.alpha, expectedMin, numbers.slim_subset, numbers.lowest_listed], tag);
    }
  });

  it('holds in the real records of the kept Fusarium run and two kept Starships: every key a declared field, every word one of the contract, the counts adding up', () => {
    const wordsOf = (name) => words(types, new RegExp(`export type ${name} =([^;]*);`), "'");
    for (const [tag, { go_terms: record }] of Object.entries(records)) {
      assert.deepStrictEqual(Object.keys(record).sort(), [...pydanticFields(models, 'GoTermsRecord')].sort(), tag);
      assert.strictEqual(record.method, 'funsuite-heuristic:go-over-representation');
      assert.strictEqual(record.status, 'assessed');
      assert.ok(wordsOf('GoInputKind').includes(record.kind) && wordsOf('GoReferenceSet').includes(record.reference_set), tag);
      assert.deepStrictEqual(Object.keys(record.rows).sort(), [...pydanticFields(models, 'GoRowCounts')].sort());
      assert.deepStrictEqual(Object.keys(record.parameters).sort(), [...pydanticFields(models, 'GoTermsParameters')].sort());
      assert.strictEqual(record.rows.not_current + record.rows.tagged + record.rows.used, Object.values(record.rows.read).reduce((a, b) => a + b, 0), `${tag}: the rows add up`);
      assert.ok(record.annotated_genes <= record.genes, tag);
      for (const test of record.tests) {
        assert.deepStrictEqual(Object.keys(test).sort(), [...pydanticFields(models, 'GoGroupTest')].sort(), `${tag} ${test.group}`);
        assert.ok(wordsOf('GoGroupKind').includes(test.group_kind));
        assert.strictEqual(test.significant, test.terms.length, `${tag} ${test.group}`);
        assert.ok(test.annotated <= test.genes && test.significant <= test.terms_tested, `${tag} ${test.group}`);
        assert.ok(test.lowest.length === 0 || test.terms.length === 0, `${tag} ${test.group}: lowest is for a group with none below alpha`);
        for (const term of [...test.terms, ...test.lowest]) {
          assert.deepStrictEqual(Object.keys(term).sort(), [...pydanticFields(models, 'GoTermTest')].sort(), `${tag} ${term.id}`);
          assert.ok(/^GO:\d{7}$/.test(term.id) && wordsOf('GoNamespace').includes(term.namespace), `${tag} ${term.id}`);
          assert.ok(term.group_genes <= term.group_size && term.group_size <= term.set_size && term.group_genes <= term.set_genes && term.set_genes <= term.set_size, `${tag} ${term.id}: the counts fit`);
          assert.ok(term.p >= 0 && term.p <= 1 && term.p_adjusted >= 0 && term.p_adjusted <= 1, `${tag} ${term.id}`);
        }
        assert.ok(test.terms.every((term) => term.p_adjusted < record.parameters.alpha), `${tag} ${test.group}: a term listed is below alpha`);
        assert.ok(test.lowest.every((term) => term.lead === false), `${tag} ${test.group}: no term of lowest is a lead`);
      }
      assert.strictEqual(new Set(record.tests.map((t) => t.group)).size, record.tests.length, `${tag}: a group is tested once`);
      for (const term of record.slim.terms) {
        assert.deepStrictEqual(Object.keys(term).sort(), [...pydanticFields(models, 'GoSlimTerm')].sort());
        assert.ok(term.cluster + term.rest >= 1, `${tag} ${term.id}`);
      }
      assert.ok(!/locus_tag/.test(JSON.stringify(record)), `${tag}: no gene is in the block`);
    }
  });
});

// T443 part (a) (board decision 56): which BGC Mining detectors put each gene inside one of their predictions, by detector type.
// The vector is additive (a report written before it loads, `null` meaning "not recorded"), typed and documented in all three
// places, and its rule is versioned in the report's metadata. models.py is the source of truth for the five types.
describe('the per-gene detector support is the same in models.py, bgc.ts and the data dictionary (T443 a)', () => {
  const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
  const support = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'detector_support.py'), 'utf-8');
  const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
  const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
  const TYPES = ['rule_hmm', 'curated_homology', 'learned', 'promoter', 'anchor'];

  it('declares the same fields of GeneSupport, GeneDetector and GeneSupportMetadata and documents each one', () => {
    for (const entity of ['GeneSupport', 'GeneDetector', 'GeneSupportMetadata']) {
      const fields = pydanticFields(models, entity);
      assert.ok(fields.length > 0, `no fields found for ${entity} in models.py`);
      assert.deepStrictEqual([...tsInterfaceFields(types, entity)].sort(), [...fields].sort(), `bgc.ts ${entity} must declare exactly the models.py fields`);
      const section = dictionarySection(dictionary, entity);
      const documented = [...section.matchAll(/^\| `(\w+)` \|/gm)].map((m) => m[1]);
      assert.deepStrictEqual([...documented].sort(), [...fields].sort(), `data dictionary ${entity} must document exactly the models.py fields`);
    }
    // part (b) (T443 b) added the two core fields after the four of part (a)
    assert.deepStrictEqual(pydanticFields(models, 'GeneSupport'), ['method', 'support_types', 'tier_types', 'detectors', 'in_core', 'core_basis']);
    assert.deepStrictEqual(pydanticFields(models, 'GeneDetector'), ['tool_name', 'detector_type', 'prediction_ids', 'membership']);
  });

  it('names the five detector types once in each place, in the plan\'s order', () => {
    assert.match(models, /\nDetectorType = Literal\["rule_hmm", "curated_homology", "learned", "promoter", "anchor"\]\n/);
    assert.match(types, /export type DetectorType = 'rule_hmm' \| 'curated_homology' \| 'learned' \| 'promoter' \| 'anchor';/);
    const section = dictionarySection(dictionary, 'GeneSupport');
    for (const kind of TYPES) assert.ok(section.includes(`\`${kind}\``), `data dictionary §3.A must name ${kind}`);
    // the tool table maps each tool to one of them and antiSMASH is matched by prefix
    assert.match(support, /"funbgcex": "curated_homology"/);
    assert.match(support, /"fbgm": "learned"/);
    assert.match(support, /"cassis": "promoter"/);
    assert.match(support, /"icsbgc": "anchor"/);
    assert.match(support, /key\.startswith\(_ANTISMASH_KEY_PREFIX\):\s*return "rule_hmm"/);
    // CASSIS counts for a boundary and is folded into antiSMASH's type for a tier (decision 56)
    assert.match(support, /TIER_TYPE_FOLD: dict\[DetectorType, DetectorType\] = \{"promoter": "rule_hmm"\}/);
  });

  it('puts the vector on the gene, as a record that is absent in an older report, and the rule in the report metadata', () => {
    assert.deepStrictEqual(pydanticFields(models, 'GeneFeature').filter((f) => f === 'detector_support'), ['detector_support']);
    assert.match(models, /\n {4}detector_support: GeneSupport \| None = None\n/);
    assert.match(types, /\n {2}detector_support\?: GeneSupport \| null;/);
    assert.match(dictionarySection(dictionary, 'GeneFeature'), /\| `detector_support` \| `GeneSupport \\\| null` \| No \|[^\n]*not recorded/);
    assert.match(models, /if value\.get\("gene_support"\) is not None:\s*GeneSupportMetadata\.model_validate\(value\["gene_support"\]\)/, 'the report checks the record when it loads');
    // the rule version has one home and is written to the report; the dictionary names the key and the version
    assert.match(support, /\nGENE_SUPPORT_RULE_VERSION = "1"\n/);
    assert.match(support, /rule_version=GENE_SUPPORT_RULE_VERSION/);
    assert.ok(dictionary.includes('`metadata.gene_support`'));
    assert.match(dictionarySection(dictionary, 'GeneSupportMetadata'), /GENE_SUPPORT_RULE_VERSION[^\n]*`"1"`/);
  });

  it('records and decides nothing else: no change to a tier, and the exports do not carry the vector', () => {
    // the TSV, GFF3 and GenBank writers do not read the vector: the exports are byte-identical to before (the core columns the
    // TSV gained in part (b) are the core's, tested below)
    for (const file of ['etl.py', 'genome_io.py']) {
      const source = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', file), 'utf-8');
      assert.ok(!/\b\w+\.detector_support\b|["']detector_support["']/.test(source), `${file} must not export the vector`);
    }
  });
});

// T443 part (b) (board decisions 56 and 57): the core extent and the envelope as extents, the per-gene `in_core` / `core_basis`, the
// rule's version and constants, the steps' gene scope. Additive (a report written before it loads, `null` meaning "not recorded"),
// typed and documented in all three places. models.py is the source of truth for the words.
describe('the core extent is the same in models.py, bgc.ts and the data dictionary (T443 b)', () => {
  const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
  const core = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'core_extent.py'), 'utf-8');
  const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
  const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
  const defaults = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'defaults.py'), 'utf-8');
  const ENTITIES = ['EnvelopeExtent', 'CoreRun', 'CoreBoundarySource', 'CoreExtent', 'CoreExtentMetadata'];
  const BASES = ['detector_types', 'funbgcex_prediction', 'antismash_cassis', 'cassis_pl', 'backbone_gene', 'gap_bridge'];
  const SOURCES = ['funbgcex_prediction', 'antismash_cassis', 'cassis_pl'];

  it('declares the same fields of the five entities and documents each one', () => {
    for (const entity of ENTITIES) {
      const fields = pydanticFields(models, entity);
      assert.ok(fields.length > 0, `no fields found for ${entity} in models.py`);
      assert.deepStrictEqual([...tsInterfaceFields(types, entity)].sort(), [...fields].sort(), `bgc.ts ${entity} must declare exactly the models.py fields`);
      const documented = [...dictionarySection(dictionary, entity).matchAll(/^\| `(\w+)` \|/gm)].map((m) => m[1]);
      assert.deepStrictEqual([...documented].sort(), [...fields].sort(), `data dictionary ${entity} must document exactly the models.py fields`);
    }
    assert.deepStrictEqual(pydanticFields(models, 'CoreExtent'), [
      'method', 'rule_version', 'status', 'reason', 'start', 'end', 'gene_count', 'contig_edge', 'runs', 'backbone_genes',
      'boundary_sources', 'starship_captain_genes', 'notes',
    ]);
    assert.deepStrictEqual(pydanticFields(models, 'CoreExtentMetadata'), ['rule_version', 'method', 'parameters', 'source_order', 'bases', 'rule']);
  });

  it('names the six bases and the three sources once in each place, in the rule\'s order', () => {
    const literal = (words) => words.map((w) => `"${w}"`).join(',\\s*');
    assert.match(models, new RegExp(`\\nCoreBasis = Literal\\[\\s*${literal(BASES)}\\s*\\]\\n`));
    assert.match(models, new RegExp(`\\nCoreSource = Literal\\[${literal(SOURCES)}\\]\\n`));
    assert.match(types, new RegExp(`export type CoreBasis = ${BASES.map((w) => `'${w}'`).join(' \\| ')};`));
    assert.match(types, new RegExp(`export type CoreSource = ${SOURCES.map((w) => `'${w}'`).join(' \\| ')};`));
    const section = dictionarySection(dictionary, 'GeneSupport');
    for (const word of BASES) assert.ok(section.includes(`\`${word}\``), `data dictionary §3.A must name ${word}`);
    for (const word of BASES) assert.match(core, new RegExp(`\\n    "${word}":`), `core_extent.py must say what ${word} means`);
    assert.deepStrictEqual(SOURCES.every((w) => BASES.includes(w)), true, 'a source is a basis');
    assert.match(core, /SOURCE_ORDER: tuple\[CoreSource, \.\.\.\] = \("funbgcex_prediction", "antismash_cassis", "cassis_pl"\)/);
  });

  it('puts the extents on the BGC and the two fields on the vector, all absent in an older report', () => {
    assert.match(models, /\n {4}envelope: EnvelopeExtent \| None = None\n {4}core: CoreExtent \| None = None\n/);
    assert.match(types, /\n {2}envelope\?: EnvelopeExtent \| null;\n[^\n]*\n {2}core\?: CoreExtent \| null;/);
    const section = dictionarySection(dictionary, 'ConsolidatedBGC');
    assert.match(section, /\| `envelope` \| `EnvelopeExtent \\\| null` \| No \|[^\n]*not recorded/);
    assert.match(section, /\| `core` \| `CoreExtent \\\| null` \| No \|[^\n]*not recorded/);
    assert.match(models, /\n {4}in_core: bool \| None = None\n {4}core_basis: list\[CoreBasis\] \| None = None\n/);
    assert.match(types, /in_core\?: boolean \| null;[\s\S]*?core_basis\?: CoreBasis\[\] \| null;/);
    // they are recorded together and agree; an empty core says why and is not the envelope
    assert.match(models, /raise ValueError\("in_core and core_basis are recorded together or not at all"\)/);
    assert.match(models, /raise ValueError\("an empty core has a reason and no run, extent or gene"\)/);
    // the report checks the rule's record when it loads
    assert.match(models, /if value\.get\("core_extent"\) is not None:\s*CoreExtentMetadata\.model_validate\(value\["core_extent"\]\)/);
    assert.ok(dictionary.includes('`metadata.core_extent`'));
  });

  it('has one home for the rule version and for the constants, and the version moves with a number', () => {
    assert.match(core, /\nCORE_RULE_VERSION = "1"\n/);
    assert.match(core, /return f"\{CORE_RULE_VERSION\}:k\{p\.min_detector_types\}g\{p\.run_gap_genes\}b\{int\(p\.backbone_in_core\)\}"/);
    assert.match(defaults, /"core_extent": \{"min_detector_types": 2, "run_gap_genes": 2, "backbone_in_core": True\}/);
    assert.match(defaults, /FIXED_SECTIONS: frozenset\[str\] = frozenset\(\s*\{[^}]*"core_extent"/, 'a constant of the code: no flag and no config key');
    assert.match(dictionarySection(dictionary, 'CoreExtentMetadata'), /`1:k2g2b1`/);
    assert.match(dictionarySection(dictionary, 'CoreExtent'), /`1:k2g2b1`/);
  });

  it('writes the core columns of the TSV after the captain\'s and before the annotation\'s, and the dictionary says so', () => {
    const fields = [...models.match(/CORE_EXPORT_FIELDS = \(([^)]*)\)/)[1].matchAll(/"(\w+)"/g)].map((m) => m[1]);
    assert.deepStrictEqual(fields, ['core_status', 'core_start', 'core_end', 'core_gene_count', 'core_runs', 'core_rule_version']);
    const heading = dictionary.indexOf('### F. Core Facts in the TSV');
    assert.ok(heading >= 0, 'the dictionary must have the core-facts section of the TSV (§2.F)');
    const section = dictionary.slice(heading, dictionary.indexOf('\n---', heading));
    for (const field of fields) assert.ok(section.includes(`\`${field}\``), `data dictionary §2.F must name ${field}`);
    const etl = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'etl.py'), 'utf-8');
    assert.match(etl, /with_core = any\(b\.core is not None for b in report\.bgcs\)\s*if with_core:\s*headers\.extend\(CORE_EXPORT_FIELDS\)\s*with_tier = any\(b\.tier_basis is not None for b in report\.bgcs\)\s*if with_tier:\s*headers\.extend\(TIER_EXPORT_FIELDS\)\s*with_known = any\(hit_known_cluster\(b\.mibig_top_hit\) for b in report\.bgcs\)\s*if with_known:\s*headers\.append\(KNOWN_CLUSTER_EXPORT_FIELD\)\s*if annotated:\s*headers\.extend\(BGC_ANNOTATION_EXPORT_FIELDS\)/);
  });

  it('types the steps\' gene scope as the package\'s two words and the web job runs the default', () => {
    assert.match(models, /\nGeneScope = Literal\["core", "envelope"\]\n/);
    assert.match(types, /export type GeneScope = 'core' \| 'envelope';/);
    assert.match(core, /\nDEFAULT_GENE_SCOPE: GeneScope = "core"\n/);
    const runner = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'server', 'pipeline_runner.py'), 'utf-8');
    assert.match(runner, /\nCHEMICAL_STRUCTURE_GENE_SCOPE = DEFAULT_GENE_SCOPE\n/);
    assert.match(runner, /"--gene-scope",\s*CHEMICAL_STRUCTURE_GENE_SCOPE,/);
    assert.match(runner, /"gene_scope": CHEMICAL_STRUCTURE_GENE_SCOPE,/);
    assert.match(dictionarySection(dictionary, 'JobParameters'), /`gene_scope`[^\n]*`core`/);
  });
});

// T452 (audit C19, Q9.4): each step records ONE status level in its own report; the server's merge copies the five into `metadata.step_status`; a
// web job's record carries `stage_status`. models.py declares the entities, bgc.ts types them, the dictionary (§13) documents them.
describe('Each step records a status level, in all three places (T452)', () => {
  const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
  const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
  const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
  const runner = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'server', 'pipeline_runner.py'), 'utf-8');
  const jobs = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'server', 'job_manager.py'), 'utf-8');
  const api = fs.readFileSync(path.join(webDir, 'src', 'services', 'api.ts'), 'utf-8');

  it('types and documents the five entities exactly as models.py declares them', () => {
    const section = dictionarySection(dictionary, 'StepStatus');
    const whole = dictionary.slice(dictionary.indexOf('## 13. Step status levels'));
    for (const entity of ['StepStatus', 'StepToolStatus', 'StepStatusReason', 'RestResponse', 'RestServiceSummary']) {
      const fields = pydanticFields(models, entity);
      assert.ok(fields.length > 0, `no fields found for ${entity} in models.py`);
      assert.deepStrictEqual([...tsInterfaceFields(types, entity)].sort(), [...fields].sort(), `bgc.ts ${entity} must declare exactly the models.py fields`);
      for (const field of fields) assert.ok(whole.includes(`\`${field}\``), `data dictionary §13 must document ${entity}.${field}`);
    }
    assert.ok(section.includes('`level_for_tools`'), 'the dictionary names the one rule');
  });

  it('spells the levels, the tool states and the units the same in models.py, bgc.ts and the dictionary', () => {
    assert.match(models, /StepStatusLevel = Literal\["complete", "degraded", "failed"\]/);
    assert.ok(types.includes("export type StepStatusLevel = 'complete' | 'degraded' | 'failed';"));
    assert.match(models, /StepToolState = Literal\["answered", "degraded", "failed", "no_items", "not_requested"\]/);
    assert.ok(types.includes("export type StepToolState = 'answered' | 'degraded' | 'failed' | 'no_items' | 'not_requested';"));
    assert.match(models, /StepStatusUnit = Literal\["bgc", "tool_run"\]/);
    assert.ok(types.includes("export type StepStatusUnit = 'bgc' | 'tool_run';"));
    for (const word of ['complete', 'degraded', 'failed', 'no_items', 'not_requested']) assert.ok(dictionary.includes(`\`${word}\``), word);
  });

  it('adds the field to each of the five reports, the Deep-PK profile and the job record, and the merge writes the one key the web reads', () => {
    for (const report of ['ConsolidatedSampleReport', 'BgcAnnotateReport', 'ChemicalStructureReport', 'ChemicalClassificationReport', 'BioactivityPropertiesReport']) {
      assert.ok(pydanticFields(models, report).includes('step_status'), `${report} carries step_status`);
    }
    assert.ok(pydanticFields(models, 'DeepPKProfile').includes('response'));
    assert.ok(tsInterfaceFields(types, 'DeepPKProfile').includes('response'));
    assert.ok(tsInterfaceFields(types, 'ConsolidatedSampleReport').includes('step_status'));
    assert.match(runner, /STEP_STATUS_KEY = "step_status"/);
    assert.match(runner, /metadata\[STEP_STATUS_KEY\] = statuses/);
    // the opt-in Gene Prediction (T547) has its own id in the record, first, beside the five
    assert.ok(types.includes("export type StepStatusRecord = Partial<Record<'gene_prediction' | 'bgc_mining' | 'bgc_annotate' | 'chemical_structure' | 'chemical_classification' | 'bioactivity_properties', StepStatus>>;"));
    assert.match(jobs, /"stage_status": \{stage: self\.stage_status\[stage\] for stage in STAGE_IDS if stage in self\.stage_status\}/);
    assert.ok(api.includes('stage_status: Partial<Record<StepId, StepStatus>>;'));
  });

  it('is built from a real report: the status the real Chemical Classification step wrote loads through the contract', () => {
    const records = JSON.parse(fs.readFileSync(path.join(__dirname, 'stepStatus.records.json'), 'utf-8'));
    for (const [name, status] of Object.entries(records)) {
      assert.deepStrictEqual(Object.keys(status).sort(), [...pydanticFields(models, 'StepStatus')].sort(), name);
      assert.ok(['complete', 'degraded', 'failed'].includes(status.level), name);
      for (const tool of status.tools) assert.deepStrictEqual(Object.keys(tool).sort(), [...pydanticFields(models, 'StepToolStatus')].sort(), `${name}: ${tool.tool}`);
    }
  });
});

// T462 (board decision 57): how a ClassyFire answer was matched to the structure asked about. `metadata.classyfire` is a free dict of the record, so the vocabulary lives in
// models.py (`CLASSYFIRE_MATCHED_ON`), bgc.ts types the three keys (`ClassyFireMatchKeys`), the dictionary documents them and the real records carry them.
describe('A ClassyFire answer records how it was matched, in all three places (T462)', () => {
  const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
  const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
  const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
  const classification = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'chemical_classification.py'), 'utf-8');
  const records = JSON.parse(fs.readFileSync(path.join(__dirname, 'classyfireMatch.records.json'), 'utf-8'));

  it('spells the two values the same in models.py, bgc.ts and the dictionary', () => {
    assert.match(models, /ClassyFireMatchedOn = Literal\["exact_inchikey", "stereo_free_inchikey"\]/);
    assert.ok(types.includes("export type ClassyFireMatchedOn = 'exact_inchikey' | 'stereo_free_inchikey';"));
    for (const word of ['exact_inchikey', 'stereo_free_inchikey']) assert.ok(dictionary.includes(`\`${word}\``), word);
  });

  it('types the three keys and documents them with the report count and the TSV column', () => {
    assert.deepStrictEqual([...tsInterfaceFields(types, 'ClassyFireMatchKeys')].sort(), ['entity_inchikey', 'inchikey', 'matched_on']);
    const paragraph = dictionary.slice(dictionary.indexOf('**How ClassyFire\'s answer was matched to the structure.**'));
    assert.ok(paragraph.length > 0, 'the dictionary has the T462 paragraph');
    for (const key of ['inchikey', 'entity_inchikey', 'matched_on', 'metadata.classyfire_stereo_free', 'classyfire_matched_on']) {
      assert.ok(paragraph.slice(0, paragraph.indexOf('\n\n', 10)).includes(`\`${key}\``), `the dictionary paragraph names ${key}`);
    }
    assert.match(dictionary, /\| `classyfire_matched_on` \| `string` \|/);
    assert.match(classification, /"classyfire_stereo_free": cf_stereo_free/);
    assert.ok(dictionary.includes('`classyfire_stereo_free` (how many of those classes'), 'the report metadata row names the count');
  });

  it('is carried by the real records: the keys, the flag, and none in a record written before', () => {
    for (const name of ['stereo_free', 'stereo_free_second', 'exact']) {
      const block = records[name].metadata.classyfire;
      assert.ok(['exact_inchikey', 'stereo_free_inchikey'].includes(block.matched_on), name);
      assert.match(block.inchikey, /^[A-Z]{14}-[A-Z]{10}-[A-Z]$/);
      assert.match(block.entity_inchikey, /^[A-Z]{14}-[A-Z]{10}-[A-Z]$/);
    }
    assert.strictEqual(records.stereo_free.metadata.classyfire.matched_on, 'stereo_free_inchikey');
    assert.strictEqual(records.exact.metadata.classyfire.matched_on, 'exact_inchikey');
    assert.ok(!('matched_on' in records.before_t462.metadata.classyfire), 'a record written before T462 has no matched_on');
    assert.strictEqual(records.report_metadata.flat.classyfire_stereo_free, 2);
    assert.strictEqual(records.report_metadata.live.classyfire_stereo_free, 0);
  });
});

// T443 part (c) (board decisions 56 and 57): a consensus BGC that holds several independent core anchors is split. Additive (a report
// written before it loads, `null` meaning "not recorded"), typed and documented in all three places. models.py is the source of truth.
describe('the split of a BGC is the same in models.py, bgc.ts and the data dictionary (T443 c)', () => {
  const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
  const split = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'split.py'), 'utf-8');
  const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
  const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
  const defaults = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'defaults.py'), 'utf-8');
  const TYPED = ['AntismashProtocluster', 'AntismashCandidate', 'AnchorDonor', 'BgcAnchor', 'SplitJoin', 'SplitCut', 'SplitDecision', 'SplitRuleMetadata'];
  const TABLES = ['BgcAnchor', 'SplitDecision', 'SplitRuleMetadata'];
  const JOINS = ['protocluster', 'hybrid_candidate', 'donor', 'adjacent', 'interleaved', 'spanning_prediction', 'no_antismash_protocluster'];

  it('declares the same fields of the eight entities in models.py and bgc.ts and documents every field', () => {
    for (const entity of TYPED) {
      const fields = pydanticFields(models, entity);
      assert.ok(fields.length > 0, `no fields found for ${entity} in models.py`);
      assert.deepStrictEqual([...tsInterfaceFields(types, entity)].sort(), [...fields].sort(), `bgc.ts ${entity} must declare exactly the models.py fields`);
    }
    for (const entity of TABLES) {
      const fields = pydanticFields(models, entity);
      const documented = [...dictionarySection(dictionary, entity).matchAll(/^\| `(\w+)` \|/gm)].map((m) => m[1]);
      assert.deepStrictEqual([...documented].sort(), [...fields].sort(), `data dictionary ${entity} must document exactly the models.py fields`);
    }
    const anchorText = dictionarySection(dictionary, 'BgcAnchor') + dictionarySection(dictionary, 'SplitDecision');
    for (const entity of ['AntismashProtocluster', 'AntismashCandidate', 'AnchorDonor', 'SplitJoin', 'SplitCut']) {
      for (const field of pydanticFields(models, entity).filter((f) => !['model_config'].includes(f))) {
        assert.ok(anchorText.includes(`\`${field}\``), `data dictionary §2.G / §2.H must name ${entity}.${field}`);
      }
    }
    assert.deepStrictEqual(pydanticFields(models, 'SplitRuleMetadata'), ['rule_version', 'method', 'parameters', 'rule', 'decisions']);
    assert.deepStrictEqual(pydanticFields(models, 'BgcAnchor'), ['locus_tag', 'basis', 'classes', 'detectors', 'protoclusters', 'candidates', 'donors']);
  });

  it('names the join bases once in each place and the anchor bases in the two typed ones', () => {
    assert.match(models, new RegExp(`SplitJoinBasis = Literal\\[\\s*${JOINS.map((w) => `"${w}"`).join(',\\s*')}\\s*\\]`));
    assert.match(types, new RegExp(`export type SplitJoinBasis =\\s*${JOINS.map((w) => `\\| '${w}'`).join('\\s*')};`));
    const decision = dictionarySection(dictionary, 'SplitDecision');
    for (const word of JOINS) assert.ok(decision.includes(`\`${word}\``), `data dictionary §2.H must name ${word}`);
    assert.match(models, /AnchorBasis = Literal\["scaffold", "sole_core"\]/);
    assert.match(types, /export type AnchorBasis = 'scaffold' \| 'sole_core';/);
  });

  it('puts the three fields on the BGC, absent in an older report, and checks the rule\'s record when a report loads', () => {
    assert.match(models, /\n {4}split_from: str \| None = None\n {4}split_rule_version: str \| None = None\n {4}anchors: list\[BgcAnchor\] \| None = None\n/);
    assert.match(types, /split_from\?: string \| null;[\s\S]*?split_rule_version\?: string \| null;[\s\S]*?anchors\?: BgcAnchor\[\] \| null;/);
    const section = dictionarySection(dictionary, 'ConsolidatedBGC');
    for (const field of ['split_from', 'split_rule_version', 'anchors']) {
      assert.match(section, new RegExp(`\\| \`${field}\` \\|[^\\n]*\\| No \\|`), `data dictionary §2 must document ${field} as optional`);
    }
    assert.match(models, /if value\.get\("split_rule"\) is not None:\s*SplitRuleMetadata\.model_validate\(value\["split_rule"\]\)/);
    assert.ok(dictionary.includes('`metadata.split_rule`'));
  });

  it('has one home for the rule version and for the constants, and the version moves with a number', () => {
    assert.match(split, /\nSPLIT_RULE_VERSION = "1"\n/);
    assert.match(split, /return f"\{SPLIT_RULE_VERSION\}:d\{p\.min_anchor_gene_distance\}:h\{kinds\}:p\{prevented\}"/);
    assert.match(defaults, /"split_rule": \{"min_anchor_gene_distance": 2, "hybrid_candidate_kinds": \["chemical_hybrid", "interleaved"\], "prevented_by_types": \[\]\}/);
    assert.match(defaults, /FIXED_SECTIONS: frozenset\[str\] = frozenset\(\s*\{[^}]*"split_rule"/, 'a constant of the code: no flag and no config key');
    assert.match(dictionarySection(dictionary, 'SplitRuleMetadata'), /`1:d2:hchemical_hybrid\+interleaved:p-`/);
  });

  it('keeps a FunBGCeX cluster from joining anchors (decision 57) and the split ids out of the unsplit counter', () => {
    assert.ok(split.includes('two anchors that share a FunBGCeX cluster are still independent'), 'split.py must say decision 57');
    assert.match(defaults, /"prevented_by_types": \[\]\}/);
    assert.match(split, /return \[f"BGC_\{cluster_idx:03d\}\{letter\}_\{scaffold\}" for letter in part_letters\(count\)\]/);
  });
});

// T443 part (d) (board decisions 56 and 77): the evidence tier. `consensus_tier` keeps its name and takes the words `multi_evidence`, `single_evidence`,
// and `anchor_only`; `tier_rule_version` and `tier_basis` say how, `metadata.tier_rule` states the rule. Additive (a report written before it
// holds a tool-count word and no version, `null` meaning "not recorded"), typed and documented in all three places. models.py is the source of truth for the words.
describe('the evidence tier is the same in models.py, bgc.ts and the data dictionary (T443 d)', () => {
  const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
  const tier = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'evidence_tier.py'), 'utf-8');
  const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
  const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
  const defaults = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'defaults.py'), 'utf-8');
  const TYPED = ['TierBasis', 'TierRuleMetadata'];
  const TIERS = ['multi_evidence', 'single_evidence', 'anchor_only'];

  it('declares the same fields of the two entities in models.py and bgc.ts and documents every field', () => {
    for (const entity of TYPED) {
      const fields = pydanticFields(models, entity);
      assert.ok(fields.length > 0, `no fields found for ${entity} in models.py`);
      assert.deepStrictEqual([...tsInterfaceFields(types, entity)].sort(), [...fields].sort(), `bgc.ts ${entity} must declare exactly the models.py fields`);
      const documented = [...dictionarySection(dictionary, entity).matchAll(/^\| `(\w+)` \|/gm)].map((m) => m[1]);
      assert.deepStrictEqual([...documented].sort(), [...fields].sort(), `data dictionary ${entity} must document exactly the models.py fields`);
    }
    assert.deepStrictEqual(pydanticFields(models, 'TierBasis'), ['method', 'scope', 'reason', 'genes', 'support_types', 'types', 'genes_per_type']);
    assert.deepStrictEqual(pydanticFields(models, 'TierRuleMetadata'), ['rule_version', 'method', 'parameters', 'tiers', 'tier_fold', 'rule']);
  });

  it('names the three tier words, the legacy words and the three scopes once in each place, in the rule\'s order', () => {
    const literal = (words) => words.map((w) => `"${w}"`).join(',\\s*');
    assert.match(models, new RegExp(`\\nEvidenceTier = Literal\\[${literal(TIERS)}\\]\\n`));
    assert.match(types, new RegExp(`export type EvidenceTier = ${TIERS.map((w) => `'${w}'`).join(' \\| ')};`));
    assert.match(models, /\nLEGACY_TIER_WORDS: tuple\[str, \.\.\.\] = \("High", "Medium", "Low"\)\n/);
    assert.match(types, /export type LegacyTierWord = 'High' \| 'Medium' \| 'Low';/);
    assert.match(models, /\nTierScope = Literal\["core", "envelope", "predictions"\]\n/);
    assert.match(types, /export type TierScope = 'core' \| 'envelope' \| 'predictions';/);
    const section = dictionarySection(dictionary, 'TierBasis') + dictionarySection(dictionary, 'TierRuleMetadata');
    for (const word of TIERS) assert.ok(section.includes(`\`${word}\``), `data dictionary §1.R / §2.K must name ${word}`);
    for (const word of TIERS) assert.match(tier, new RegExp(`\\n    "${word}":`), `evidence_tier.py must say what ${word} means`);
  });

  it('puts the two fields on the BGC, absent in an older report, and checks the rule\'s record when a report loads', () => {
    assert.match(models, /\n {4}tier_rule_version: str \| None = None\n {4}tier_basis: TierBasis \| None = None\n/);
    assert.match(types, /tier_rule_version\?: string \| null;[\s\S]*?tier_basis\?: TierBasis \| null;/);
    const section = dictionarySection(dictionary, 'ConsolidatedBGC');
    for (const field of ['tier_rule_version', 'tier_basis']) {
      assert.match(section, new RegExp(`\\| \`${field}\` \\|[^\\n]*\\| No \\|`), `data dictionary §2 must document ${field} as optional`);
    }
    assert.match(section, /\| `consensus_tier` \| `string` \| Yes \|[^\n]*`multi_evidence`[^\n]*`High`/);
    assert.match(models, /if value\.get\("tier_rule"\) is not None:\s*TierRuleMetadata\.model_validate\(value\["tier_rule"\]\)/);
    assert.ok(dictionary.includes('`metadata.tier_rule`'));
    // the tool-count tier is gone from the code: nothing writes a High, Medium or Low
    const consolidator = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'consolidator.py'), 'utf-8');
    assert.ok(!/compute_consensus_tier|CONSENSUS_TIER_MIN_TOOLS/.test(consolidator), 'consolidator.py must not keep the tool-count tier');
  });

  it('has one home for the rule version and for the constants, and the version moves with a number', () => {
    assert.match(tier, /\nTIER_RULE_VERSION = "1"\n/);
    assert.match(tier, /return f"\{TIER_RULE_VERSION\}:m\{p\.multi_evidence_min_types\}:a\{'\+'\.join\(p\.anchor_only_types\) or '-'\}"/);
    assert.match(defaults, /"evidence_tier": \{"multi_evidence_min_types": 2, "anchor_only_types": \["anchor", "promoter"\]\}/);
    assert.match(defaults, /FIXED_SECTIONS: frozenset\[str\] = frozenset\(\s*\{[^}]*"evidence_tier"/, 'a constant of the code: no flag and no config key');
    assert.match(dictionarySection(dictionary, 'TierRuleMetadata'), /`1:m2:aanchor\+promoter`/);
  });

  it('writes the tier columns of the TSV after the core\'s and before the MIBiG status\'s, only for a report that records a basis, and the final output counts the words', () => {
    const fields = [...models.match(/TIER_EXPORT_FIELDS = \(([^)]*)\)/)[1].matchAll(/"(\w+)"/g)].map((m) => m[1]);
    assert.deepStrictEqual(fields, ['tier_types', 'tier_rule_version']);
    const section = dictionarySection(dictionary, 'TierBasis');
    for (const field of fields) assert.ok(section.includes(`\`${field}\``), `data dictionary §2.K must name ${field}`);
    const etl = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'etl.py'), 'utf-8');
    assert.match(etl, /headers\.extend\(CORE_EXPORT_FIELDS\)\s*with_tier = any\(b\.tier_basis is not None for b in report\.bgcs\)\s*if with_tier:\s*headers\.extend\(TIER_EXPORT_FIELDS\)\s*with_known/);
    // the final output's genome summary counts the words (they were tier_high / tier_medium / tier_low)
    const finalOutput = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'final_output.py'), 'utf-8');
    for (const word of TIERS) assert.ok(finalOutput.includes(`"tier_${word}"`), `final_output.py must count tier_${word}`);
    assert.ok(!/"tier_(?:high|medium|low)"/.test(finalOutput), 'the tool-count columns are gone');
    assert.ok(dictionary.includes('`tier_multi_evidence`'), 'the data dictionary must name the genome summary columns');
  });

  it('keeps the web\'s words equal to the producer\'s (utils/evidenceTier.ts mirrors TIER_MEANINGS in order)', () => {
    const helper = fs.readFileSync(path.join(webDir, 'src', 'utils', 'evidenceTier.ts'), 'utf-8');
    const order = [...tier.matchAll(/\n    "(multi_evidence|single_evidence|anchor_only)": (?:\(|")/g)].map((m) => m[1]);
    assert.deepStrictEqual(order, TIERS);
    const web = [...helper.matchAll(/^ {2}(multi_evidence|single_evidence|anchor_only): \{/gm)].map((m) => m[1]);
    assert.deepStrictEqual(web, TIERS, 'utils/evidenceTier.ts must define the three tiers in the producer\'s order');
  });
});

// T547 (board decision 65): the report of the opt-in Gene Prediction (`GenePredictionReport`, docs/gene_prediction.md §7). models.py declares
// the entities, bgc.ts types them, the dictionary (§14) documents them, and `genePrediction.report.json` holds four reports built by the real
// models (`tests/gene_prediction_testkit.py`, kept equal to the file by a Python test) whose every key must be a field of the entity it sits in.
describe('the Gene Prediction report is the same in models.py, bgc.ts and the data dictionary (T547)', () => {
  const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
  const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
  const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
  const runner = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'server', 'pipeline_runner.py'), 'utf-8');
  const stepReports = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'step_reports.py'), 'utf-8');
  const golden = JSON.parse(fs.readFileSync(path.join(__dirname, 'genePrediction.report.json'), 'utf-8'));

  const ENTITIES = [
    'GenePredictionReport', 'GenePredictionInput', 'GenePredictionMember', 'GenePredictorRun', 'PredictedGene', 'GenePredictionSegment',
    'PredictedGeneSource', 'PredictedGeneSupport', 'RejectedModel', 'LesionLocus', 'UnsupportedCandidate', 'EvidenceSetRecord', 'EvidenceFile',
    'HostFetch', 'HostModelsRecord', 'HostPlacement', 'CurationRecord', 'GenePredictionSummary', 'GenePredictorSummary',
    // T564: the host lookup, the annotation NCBI states and the validation of the lifted GFF3
    'HostLookupAttempt', 'HostAnnotation', 'HostValidation',
    // T587: the check of a host assembly's species and strain (a lookup attempt carries it)
    'HostIdentityCheck',
    // T566: the related-species projection (the protein a projected gene comes from, the NCBI fallbacks, the record of the stage)
    'ProjectedFrom', 'RelatedSpeciesFallback', 'RelatedSpeciesRecord',
    // T569: starfish's six gene families in Gene Prediction (the captains on Gene Prediction's genes are the StarfishCaptain of BGC Mining's report)
    'StarfishFamilyLocus', 'StarfishStepRecord',
    // T567: the Pfam domain scan of the DNA (the loci, among them the uncurated starfish-family domains)
    'PfamScanRecord', 'PfamDomainLocus',
    // T570: the family-domain choice at starfish's family loci and the uncurated starfish-family domains
    'PredictedGeneFamily', 'FamilyLocusRecord', 'FamilyCandidateScore', 'FamilyChoice', 'UncuratedDomain', 'FamilyDomainRecord',
    // T553: what the dataset summarises of the rejections and the host models, and the listing of the files the web offers
    'GeneRejectionSummary', 'GenePredictionHostSummary', 'GenePredictionFile', 'GenePredictionFiles',
    // T790: what backs each kept gene model, in the summary the dataset carries (the Starship dashboard's support figure)
    'GeneModelSupport',
  ];

  // The words of a `Name = Literal[...]` in models.py and of an `export type Name = ...;` in bgc.ts.
  const pyWords = (name) => {
    const match = models.match(new RegExp(`\\n${name} = Literal\\[([^\\]]*)\\]`));
    assert.ok(match, `models.py must define ${name}`);
    return [...match[1].matchAll(/"([^"]+)"/g)].map((m) => m[1]);
  };
  const tsWords = (name) => {
    const start = types.indexOf(`export type ${name} =`);
    assert.ok(start >= 0, `bgc.ts must declare ${name}`);
    return [...types.slice(start, types.indexOf(';', start)).matchAll(/'([^']+)'/g)].map((m) => m[1]);
  };

  it('declares the same fields of all 38 entities in models.py and bgc.ts, and documents each one', () => {
    for (const entity of ENTITIES) {
      const fields = pydanticFields(models, entity);
      assert.ok(fields.length > 0, `no fields found for ${entity} in models.py`);
      assert.deepStrictEqual([...tsInterfaceFields(types, entity)].sort(), [...fields].sort(), `bgc.ts ${entity} must declare exactly the models.py fields`);
      const section = dictionarySection(dictionary, entity);
      for (const field of fields) assert.ok(section.includes(`\`${field}\``), `data dictionary §14 must document ${entity}.${field}`);
    }
  });

  it('puts the report\'s fields in the order the guard, the strategy and the tools were recorded, and the contract\'s core fields', () => {
    assert.deepStrictEqual(pydanticFields(models, 'GenePredictionReport'), [
      'sample_id', 'created_at', 'input', 'max_sequence_bp_used', 'strategy', 'strategy_members', 'policy_version', 'predictors', 'genes', 'rejected',
      'deferred_lesion_loci', 'unsupported_candidates', 'evidence', 'host_models', 'curation', 'related_species', 'starfish', 'starfish_captains', 'pfam_scan', 'family_domain', 'starship_components', 'flags', 'metadata', 'step_status',
    ]);
    assert.deepStrictEqual(pydanticFields(models, 'PredictedGene'), [
      'locus_tag', 'start', 'end', 'strand', 'segments', 'codon_start', 'partial_5', 'partial_3', 'protein_key', 'sources', 'support', 'flags', 'curation', 'host_source', 'projected_from', 'family',
    ]);
    // a Gene Prediction gene carries identity and provenance only: nothing functional (decision 34)
    for (const left of ['product', 'gene_name', 'function', 'annotation', 'role']) assert.ok(!pydanticFields(models, 'PredictedGene').includes(left), `${left} is not a Gene Prediction field`);
  });

  it('names every closed vocabulary once in models.py, once in bgc.ts and once in the dictionary', () => {
    const vocabularies = [
      ['GenePredictionRole', 'GenePredictionRole'], ['GenePredictorState', 'GenePredictorState'], ['GenePredictionInputFormat', 'GenePredictionInputFormat'],
      ['GenePredictionGeneFlag', 'GenePredictionGeneFlag'], ['GenePredictionReportFlag', 'GenePredictionReportFlag'], ['HostModelsSource', 'HostModelsSource'],
      ['HostModelsStatus', 'HostModelsStatus'], ['HostAnnotationSource', 'HostAnnotationSource'], ['CurationKind', 'CurationKind'],
      ['HostLookupSource', 'HostLookupSource'], ['HostLookupOutcome', 'HostLookupOutcome'],
      ['RelatedSpeciesRank', 'RelatedSpeciesRank'], ['RelatedSpeciesSource', 'RelatedSpeciesSource'], ['RelatedSpeciesState', 'RelatedSpeciesState'],
      ['RelatedSpeciesFallbackState', 'RelatedSpeciesFallbackState'],
      ['StarfishFamilyKey', 'StarfishFamilyKey'], ['StarfishLocusLink', 'StarfishLocusLink'], ['PfamLocusStatus', 'PfamLocusStatus'],
      ['FamilyChoiceKind', 'FamilyChoiceKind'], ['FamilyCandidateSource', 'FamilyCandidateSource'], ['FamilyChoiceOutcome', 'FamilyChoiceOutcome'],
      ['UncuratedDomainKind', 'UncuratedDomainKind'], ['CaptainFamilyState', 'CaptainFamilyState'],
      ['WeakFlagSource', 'WeakFlagSource'],
    ];
    for (const [py, ts] of vocabularies) {
      const words = pyWords(py);
      assert.ok(words.length >= 1, `${py} lists its words`);
      assert.deepStrictEqual(tsWords(ts), words, `bgc.ts ${ts} must list the words of models.py ${py}, in order`);
      // the dictionary names every word (in backticks) somewhere in §14
      const section = dictionary.slice(dictionary.indexOf('## 14. Gene Prediction'));
      for (const word of words) assert.ok(section.includes(`\`${word}\``), `data dictionary §14 must name ${py}: ${word}`);
    }
    // the tuples the code reads equal the literals (the Python test compares them to `get_args`)
    assert.deepStrictEqual(pyWords('GenePredictionRole')[0], 'predictor');
    assert.match(models, /GENE_PREDICTION_NO_GENE_FLAG = "no_gene_predicted"/);
  });

  it('records the status of Gene Prediction by its own id beside the other steps', () => {
    assert.match(types, /export type StepStatusRecord = Partial<Record<'gene_prediction' \| 'bgc_mining' \| 'bgc_annotate' \| 'chemical_structure' \| 'chemical_classification' \| 'bioactivity_properties', StepStatus>>;/);
    assert.match(runner, /GENE_PREDICTION_JSON = GENE_PREDICTION_REPORT/);
    // T553: the summary also says whether BGC Mining read this very output (the merge's own comparison with the BGC Mining report)
    assert.match(runner, /metadata\[GENE_PREDICTION_SUMMARY_KEY\] = gene_prediction_summary\(\n\s+gene_prediction_report,\n\s+read_by_bgc_mining=_bgc_mining_read_step_0\(metadata, Path\(gene_prediction_json_path\)\),\n\s+\)\.model_dump\(mode="json"\)/);
    assert.match(runner, /statuses\[GENE_PREDICTION\] = gene_prediction_report\.step_status\.model_dump\(mode="json"\)/);
    assert.match(stepReports, /GENE_PREDICTION_REPORT = GENE_PREDICTION_DIR \/ "gene_prediction\.json"/);
    for (const key of ['`metadata.gene_prediction`', '`metadata.step_status.gene_prediction`', '`gene_prediction/gene_prediction.json`']) {
      assert.ok(dictionary.includes(key), `data dictionary must name ${key}`);
    }
    assert.ok(dictionary.includes('`input.path`'), 'the input path is documented as provenance (§0b)');
  });

  it('is built from the real models: every key of the four reports is a field of the entity it sits in', () => {
    const exact = (value, entity, where) => {
      assert.ok(value && typeof value === 'object' && !Array.isArray(value), `${where} must be an object`);
      assert.deepStrictEqual(Object.keys(value).sort(), [...tsInterfaceFields(types, entity)].sort(), `${where}: keys of ${entity}`);
    };
    const each = (list, entity, where) => list.forEach((value, index) => exact(value, entity, `${where}[${index}]`));
    assert.deepStrictEqual(Object.keys(golden).sort(), ['complete', 'degraded', 'failed', 'zero_genes']);
    for (const [name, report] of Object.entries(golden)) {
      exact(report, 'GenePredictionReport', name);
      exact(report.input, 'GenePredictionInput', `${name}.input`);
      each(report.strategy_members, 'GenePredictionMember', `${name}.strategy_members`);
      each(report.predictors, 'GenePredictorRun', `${name}.predictors`);
      for (const run of report.predictors) each(run.reasons, 'StepStatusReason', `${name}.${run.tool}.reasons`);
      each(report.genes, 'PredictedGene', `${name}.genes`);
      for (const g of report.genes) {
        each(g.segments, 'GenePredictionSegment', `${name}.${g.locus_tag}.segments`);
        // T566: a projected gene names its protein and organism, and only a projected gene has them
        assert.strictEqual(g.projected_from !== null, g.curation === 'homology_projected', `${name}.${g.locus_tag}: projected_from is set exactly for a homology_projected gene`);
        if (g.projected_from !== null) {
          exact(g.projected_from, 'ProjectedFrom', `${name}.${g.locus_tag}.projected_from`);
          assert.ok(tsWords('RelatedSpeciesRank').includes(g.projected_from.rank) && tsWords('RelatedSpeciesSource').includes(g.projected_from.source), `${name}.${g.locus_tag}.projected_from`);
        }
        each(g.sources, 'PredictedGeneSource', `${name}.${g.locus_tag}.sources`);
        if (g.support !== null) exact(g.support, 'PredictedGeneSupport', `${name}.${g.locus_tag}.support`);
        // T551 (T544 D2): every flag is a word of the vocabulary, and boundary_partial is set exactly when an end of the ORF is cut by the sequence's end
        for (const flag of g.flags) assert.ok(tsWords('GenePredictionGeneFlag').includes(flag), `${name}.${g.locus_tag}: ${flag}`);
        assert.strictEqual(g.flags.includes('boundary_partial'), g.partial_5 || g.partial_3, `${name}.${g.locus_tag}: boundary_partial follows partial_5 / partial_3`);
      }
      each(report.rejected, 'RejectedModel', `${name}.rejected`);
      each(report.deferred_lesion_loci, 'LesionLocus', `${name}.deferred_lesion_loci`);
      each(report.unsupported_candidates, 'UnsupportedCandidate', `${name}.unsupported_candidates`);
      each(report.evidence, 'EvidenceSetRecord', `${name}.evidence`);
      for (const set of report.evidence) each(set.files, 'EvidenceFile', `${name}.${set.name}.files`);
      if (report.host_models !== null) {
        exact(report.host_models, 'HostModelsRecord', `${name}.host_models`);
        if (report.host_models.placement !== null) exact(report.host_models.placement, 'HostPlacement', `${name}.host_models.placement`);
        each(report.host_models.fetches, 'HostFetch', `${name}.host_models.fetches`);
        each(report.host_models.lookup, 'HostLookupAttempt', `${name}.host_models.lookup`);
        for (const attempt of report.host_models.lookup) if (attempt.identity !== null) exact(attempt.identity, 'HostIdentityCheck', `${name}.host_models.lookup.identity`);
        if (report.host_models.annotation !== null) exact(report.host_models.annotation, 'HostAnnotation', `${name}.host_models.annotation`);
        if (report.host_models.validation !== null) exact(report.host_models.validation, 'HostValidation', `${name}.host_models.validation`);
        // T564: every status, lookup source and outcome the record uses is a word of the vocabulary
        assert.ok(tsWords('HostModelsStatus').includes(report.host_models.status), `${name}.host_models.status`);
        for (const attempt of report.host_models.lookup) {
          assert.ok(tsWords('HostLookupSource').includes(attempt.source) && tsWords('HostLookupOutcome').includes(attempt.outcome), `${name}.host_models.lookup`);
        }
        if (report.host_models.identified_by !== null) assert.ok(tsWords('HostLookupSource').includes(report.host_models.identified_by));
      }
      each(report.curation, 'CurationRecord', `${name}.curation`);
      for (const record of report.curation) if (record.projected_from !== null) exact(record.projected_from, 'ProjectedFrom', `${name}.curation.projected_from`);
      // T566: the record of the related-species projection, its fallbacks and fetches
      if (report.related_species !== null) {
        const related = report.related_species;
        exact(related, 'RelatedSpeciesRecord', `${name}.related_species`);
        each(related.fallbacks, 'RelatedSpeciesFallback', `${name}.related_species.fallbacks`);
        each(related.fetches, 'HostFetch', `${name}.related_species.fetches`);
        assert.ok(tsWords('RelatedSpeciesState').includes(related.state) && tsWords('RelatedSpeciesFallbackState').includes(related.ncbi_fallback), `${name}.related_species`);
        assert.strictEqual(related.adopted, Object.values(related.adopted_by_rank).reduce((a, b) => a + b, 0), `${name}.related_species.adopted counts adopted_by_rank`);
        assert.strictEqual(related.adopted, report.genes.filter((g) => g.curation === 'homology_projected').length, `${name}.related_species.adopted counts the projected genes`);
      }
      // T567: the Pfam domain scan: the counts add up to the loci listed, a covered locus names its models, an uncurated one is a starfish family's and no gene is made from a domain
      if (report.pfam_scan !== null) {
        exact(report.pfam_scan, 'PfamScanRecord', `${name}.pfam_scan`);
        each(report.pfam_scan.loci_list, 'PfamDomainLocus', `${name}.pfam_scan.loci_list`);
        assert.strictEqual(report.pfam_scan.loci, report.pfam_scan.loci_list.length, `${name}.pfam_scan.loci counts loci_list`);
        for (const status of tsWords('PfamLocusStatus')) {
          assert.strictEqual(report.pfam_scan[status], report.pfam_scan.loci_list.filter((l) => l.status === status).length, `${name}.pfam_scan.${status} counts its loci`);
        }
        assert.strictEqual(report.pfam_scan.genes_from_domains, 0, `${name}.pfam_scan: no gene is made from a domain`);
        for (const locus of report.pfam_scan.loci_list) {
          assert.strictEqual(locus.status === 'covered', locus.models.length > 0, `${name}.${locus.locus_id}: a covered locus names its models`);
          assert.ok(locus.status !== 'uncurated' || tsWords('StarfishFamilyKey').includes(locus.starfish_family), `${name}.${locus.locus_id}: only a starfish family's empty locus is uncurated`);
        }
      }
      // T570: the family-domain choice: the counts add up, a chosen gene is in the report, an uncurated domain is never a gene and its captain family is Step 1's or null
      if (report.family_domain !== null) {
        exact(report.family_domain, 'FamilyDomainRecord', `${name}.family_domain`);
        each(report.family_domain.loci, 'FamilyLocusRecord', `${name}.family_domain.loci`);
        each(report.family_domain.choices, 'FamilyChoice', `${name}.family_domain.choices`);
        each(report.family_domain.uncurated, 'UncuratedDomain', `${name}.family_domain.uncurated`);
        for (const outcome of ['replaced', 'adopted']) {
          assert.strictEqual(report.family_domain[outcome], report.family_domain.choices.filter((c) => c.outcome === outcome).length, `${name}.family_domain.${outcome} counts its choices`);
        }
        assert.strictEqual(report.family_domain.host_conflicts, report.family_domain.choices.filter((c) => c.host_conflict).length, `${name}.family_domain.host_conflicts counts its choices`);
        assert.strictEqual(report.family_domain.genes_from_domains, 0, `${name}.family_domain: no gene is made from a domain`);
        const tags = new Set(report.genes.map((g) => g.locus_tag));
        for (const choice of report.family_domain.choices) {
          each(choice.candidates, 'FamilyCandidateScore', `${name}.${choice.site}.candidates`);
          assert.strictEqual(choice.outcome === 'left_empty', choice.locus_tag === null, `${name}.${choice.site}: a gene exists exactly when the locus is not left empty`);
          assert.ok(choice.locus_tag === null || tags.has(choice.locus_tag), `${name}.${choice.site}: its locus tag is a kept gene`);
        }
        for (const feature of report.family_domain.uncurated) {
          assert.strictEqual(feature.status, 'uncurated', `${name}.${feature.feature_id}: status`);
          assert.ok(!tags.has(feature.feature_id) && feature.captain_family === null || feature.captain_family_state === 'starfish_family', `${name}.${feature.feature_id}: a captain family is Step 1's`);
          assert.ok(feature.family === 'tyr' || feature.captain_family_state === 'not_applicable', `${name}.${feature.feature_id}: only the YR family has a captain family`);
        }
      }
      for (const gene of report.genes) {
        if (gene.family !== null) {
          exact(gene.family, 'PredictedGeneFamily', `${name}.${gene.locus_tag}.family`);
          assert.ok(report.family_domain !== null && report.family_domain.choices.some((c) => c.site === gene.family.site && c.locus_tag === gene.locus_tag), `${name}.${gene.locus_tag}: its family choice is recorded`);
        }
      }
      // T569: starfish's record and its candidate captains (the model of BGC Mining's report, 'StarfishCaptain')
      if (report.starfish !== null) {
        exact(report.starfish, 'StarfishStepRecord', `${name}.starfish`);
        each(report.starfish.loci, 'StarfishFamilyLocus', `${name}.starfish.loci`);
        assert.deepStrictEqual(Object.keys(report.starfish.families), tsWords('StarfishFamilyKey'), `${name}.starfish.families counts the six families, in order`);
        for (const locus of report.starfish.loci) {
          assert.ok(tsWords('StarfishFamilyKey').includes(locus.family) && tsWords('StarfishLocusLink').includes(locus.link), `${name}.starfish.loci`);
          assert.strictEqual(locus.link === 'kept_model', locus.models.length > 0, `${name}.${locus.starfish_gene}: a kept_model link names the models`);
        }
        assert.strictEqual(report.starfish.models_written, 0, 'no starfish model is written as a gene');
        assert.strictEqual(report.starfish.captains, report.starfish_captains.length);
      }
      each(report.starfish_captains, 'StarfishCaptain', `${name}.starfish_captains`);
      exact(report.step_status, 'StepStatus', `${name}.step_status`);
      each(report.step_status.tools, 'StepToolStatus', `${name}.step_status.tools`);
      // every word the report uses is one of the vocabularies' words
      for (const run of report.predictors) {
        assert.ok(tsWords('GenePredictionRole').includes(run.role) && tsWords('GenePredictorState').includes(run.state), `${name}.${run.tool}`);
      }
      for (const flag of report.flags) assert.ok(tsWords('GenePredictionReportFlag').includes(flag));
      assert.ok(['complete', 'degraded', 'failed'].includes(report.step_status.level));
    }
  });

  // T790: the summary's support of each kept gene, the models of the two evidence tools and the source of the flag (data dictionary §14.R, §14.S, §14.AL). The goldens are the real models'
  // output (the testkit's, and two real Starships cut down by `make_gene_support_fixture.py`): every key must be a field of the entity it sits in.
  it('carries the support of each kept gene in the summary: the same fields in models.py, bgc.ts and the dictionary, in the goldens and in two real Starships', () => {
    const summaries = JSON.parse(fs.readFileSync(path.join(__dirname, 'genePrediction.summary.json'), 'utf-8'));
    const real = JSON.parse(fs.readFileSync(path.join(__dirname, 'genePrediction.support.json'), 'utf-8'));
    assert.ok(pydanticFields(models, 'GenePredictionSummary').includes('gene_support') && pydanticFields(models, 'GenePredictionSummary').includes('weak_flag_source'));
    assert.ok(pydanticFields(models, 'GenePredictorSummary').includes('evidence_models'));
    // T815: the kept genes by stage and the loci of starfish and the Pfam scan, in the three places
    assert.ok(pydanticFields(models, 'GenePredictionSummary').includes('genes_by_stage') && tsInterfaceFields(types, 'GenePredictionSummary').includes('genes_by_stage'));
    assert.ok(pydanticFields(models, 'GenePredictorSummary').includes('evidence_loci') && tsInterfaceFields(types, 'GenePredictorSummary').includes('evidence_loci'));
    assert.ok(dictionary.includes('| `genes_by_stage` |') && dictionary.includes('| `evidence_loci` |'));
    assert.deepStrictEqual(tsWords('GeneStage'), ['consensus', 'host_model', 'rescue', 'projection', 'family_domain_choice']);
    for (const summary of Object.values(real)) assert.deepStrictEqual(Object.keys(summary.genes_by_stage), tsWords('GeneStage'), 'every stage, in the strategy\'s order');
    assert.deepStrictEqual(pydanticFields(models, 'GeneModelSupport'), [
      'locus_tag', 'start', 'end', 'sources', 'predictors_agreeing', 'protein_alignments_intact', 'curation', 'host_supported', 'projected', 'flags', 'weak',
    ]);
    const check = (summary, entity, where) => {
      for (const key of Object.keys(summary)) assert.ok(tsInterfaceFields(types, entity).includes(key), `${where}: ${key} is a field of ${entity}`);
      for (const tool of summary.predictors) for (const key of Object.keys(tool)) assert.ok(tsInterfaceFields(types, 'GenePredictorSummary').includes(key), `${where}.${tool.tool}: ${key}`);
      for (const g of summary.gene_support ?? []) {
        assert.deepStrictEqual(Object.keys(g).sort(), [...tsInterfaceFields(types, 'GeneModelSupport')].sort(), `${where}.${g.locus_tag}`);
        for (const flag of g.flags) assert.ok(tsWords('GenePredictionGeneFlag').includes(flag), `${where}.${g.locus_tag}: ${flag}`);
        assert.ok(g.curation === null || tsWords('CurationKind').includes(g.curation), `${where}.${g.locus_tag}: ${g.curation}`);
        // the verdict and the flag say the same thing: a weak gene carries the flag and an assessed, supported one does not
        assert.strictEqual(g.flags.includes('weak_gene_model'), g.weak === true, `${where}.${g.locus_tag}`);
        assert.ok(g.weak !== null || g.predictors_agreeing === null || g.protein_alignments_intact === null, `${where}.${g.locus_tag}: a gene is not assessed only for a count the report does not record`);
      }
      assert.ok(summary.weak_flag_source === null || tsWords('WeakFlagSource').includes(summary.weak_flag_source), where);
    };
    for (const [name, summary] of Object.entries(summaries)) check(summary, 'GenePredictionSummary', `golden ${name}`);
    for (const [name, summary] of Object.entries(real)) check(summary, 'GenePredictionSummary', `real ${name}`);
    assert.strictEqual(summaries.zero_genes.gene_support, null, 'a report with no kept gene has no support list');
    assert.deepStrictEqual(Object.keys(summaries.complete.gene_support[0]).length, 11);
    // the flag counts of the summary follow the support list
    for (const summary of [...Object.values(summaries), ...Object.values(real)]) {
      assert.strictEqual(summary.gene_flags.weak_gene_model ?? 0, (summary.gene_support ?? []).filter((g) => g.weak === true).length);
    }
  });

  it('holds the four cases the status rule distinguishes, with the sentence the producer wrote', () => {
    assert.deepStrictEqual(Object.fromEntries(Object.entries(golden).map(([name, r]) => [name, [r.step_status.level, r.flags.length, r.genes.length]])), {
      complete: ['complete', 0, 5],
      degraded: ['degraded', 0, 1],
      zero_genes: ['complete', 1, 0],
      failed: ['failed', 0, 0],
    });
    assert.deepStrictEqual(golden.zero_genes.flags, ['no_gene_predicted']);
    assert.ok(golden.zero_genes.step_status.summary.endsWith('No gene was predicted (no_gene_predicted).'));
    // a member the user opted out of at setup is not requested, never a failure
    const annevo = golden.complete.step_status.tools.find((tool) => tool.tool === 'annevo');
    assert.strictEqual(annevo.state, 'not_requested');
    assert.ok(dictionary.includes(annevo.reasons[0].reason), 'the opted-out reason is the dictionary\'s sentence');
    assert.strictEqual(golden.complete.strategy_members.find((m) => m.tool === 'annevo').opted_out, true);
    // coordinates are 1-based inclusive, strand 1 or -1, and every gene lies within the input
    for (const report of Object.values(golden)) {
      for (const g of report.genes) {
        assert.ok(g.start >= 1 && g.end <= report.input.length_bp && g.start <= g.end);
        assert.ok(g.strand === 1 || g.strand === -1);
        assert.strictEqual(g.segments[0].start, g.start);
        assert.strictEqual(g.segments[g.segments.length - 1].end, g.end);
      }
    }
  });
});

// T823 (the user's rule of 2026-11-21, "BGC only can be found by a BGC prediction tool"): T589's whole-sequence BGC is gone. A BGC exists only because a BGC Mining detector called it, so no
// record of a BGC no detector called is typed or documented any more, the evidence tier has no word for it, and CoreFinder reads the cluster GenBank of a BGC a detector called and nothing else.
describe('the whole-sequence BGC is gone from models.py, bgc.ts and the data dictionary (T823)', () => {
  const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
  const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
  const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
  const defaults = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'defaults.py'), 'utf-8');
  const consolidation = path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation');

  it('has no entity, field, rule file or constant of the rule that made a BGC of a whole Gene Prediction sequence', () => {
    for (const word of ['WholeSequenceBgc', 'WholeStarshipRuleMetadata', 'WHOLE_STARSHIP_BGC_METHOD', 'whole_starship_bgc']) {
      assert.ok(!models.includes(word), `models.py must not hold ${word}`);
      assert.ok(!types.includes(word), `bgc.ts must not hold ${word}`);
      assert.ok(!dictionary.includes(`\`${word}\``) && !dictionary.includes(`### ${word}`), `the data dictionary must not document ${word}`);
    }
    assert.ok(!/\n {4}whole_sequence: /.test(models), 'ConsolidatedBGC has no whole_sequence field');
    assert.ok(!/\n {2}whole_sequence\??: /.test(types.slice(types.indexOf('export interface ConsolidatedBGC'), types.indexOf('export interface ConsolidatedBGC') + 6000)), 'bgc.ts ConsolidatedBGC has no whole_sequence field');
    assert.ok(!fs.existsSync(path.join(consolidation, 'whole_sequence.py')), 'the rule file is gone');
    assert.ok(!/"whole_starship_bgc"/.test(defaults), 'no constant of the rule');
  });

  it('keeps no word of CoreFinder over a whole sequence: no scope, no windows, no per-sequence run', () => {
    for (const word of ['CorefinderSequenceRun', 'CorefinderWindow', 'COREFINDER_WHOLE_SEQUENCE_SCOPE', 'COREFINDER_WINDOW_SCOPE', 'COREFINDER_INPUT_SCOPES']) {
      assert.ok(!models.includes(word) && !types.includes(word), `${word} is gone`);
    }
    assert.ok(!fs.existsSync(path.join(consolidation, 'corefinder_windows.py')), 'the windows of T637 are gone');
    assert.ok(!/"corefinder": \{/.test(defaults), 'no window constant');
  });

  it('has an evidence tier of three words: a BGC always has a detector type', () => {
    assert.match(models, /\nEvidenceTier = Literal\["multi_evidence", "single_evidence", "anchor_only"\]\n/);
    assert.ok(!/no_detector/.test(models) && !/no_detector/.test(types));
  });

  it('lets a report written before T823 load: its BgcStarshipCargo ignores the removed key', () => {
    assert.match(models, /class BgcStarshipCargo\(BaseModel\):[\s\S]*?model_config = ConfigDict\(extra="ignore"\)/);
  });
});

// T641 (the user's decision of 2026-11-01, "Rule now, calibrate later"): an f-BGM call that no other detector supports and that holds no putative core enzyme is evidence, not a BGC, on a
// Gene Prediction input. The record sits in the report's free-form `metadata`, so it is typed and documented in the three places; additive (a report written before it has no key).
describe('the f-BGM evidence-only record is the same in models.py, bgc.ts and the data dictionary (T641)', () => {
  const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
  const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
  const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
  const defaults = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'defaults.py'), 'utf-8');
  const rule = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'fbgm_evidence.py'), 'utf-8');

  it('declares the same fields of the two entities and documents each one', () => {
    for (const entity of ['FbgmEvidenceOnlyMetadata', 'FbgmEvidenceOnly']) {
      const fields = pydanticFields(models, entity);
      assert.ok(fields.length > 0, `no fields found for ${entity} in models.py`);
      assert.deepStrictEqual([...tsInterfaceFields(types, entity)].sort(), [...fields].sort(), `bgc.ts ${entity} must declare exactly the models.py fields`);
      const documented = [...dictionarySection(dictionary, entity).matchAll(/^\| `(\w+)`(?: \/ `(\w+)`)? \|/gm)].flatMap((m) => [m[1], m[2]]).filter(Boolean);
      assert.deepStrictEqual([...documented].sort(), [...fields].sort(), `data dictionary ${entity} must document exactly the models.py fields`);
    }
    assert.deepStrictEqual(pydanticFields(models, 'FbgmEvidenceOnlyMetadata'), ['method', 'rule_version', 'enabled', 'rule', 'records']);
    assert.deepStrictEqual(pydanticFields(models, 'FbgmEvidenceOnly'), [
      'tool_name', 'original_id', 'scaffold', 'start', 'end', 'genes', 'pep_count', 'confidence_score_mean', 'confidence_score_max', 'putative_core_enzyme', 'pfam_domains',
      'raw_class', 'tool_method', 'run_dir', 'method', 'rule_version', 'reason',
    ]);
  });

  it('checks the record when a report loads and names it in the metadata paragraph of the dictionary', () => {
    assert.match(models, /if value\.get\("fbgm_evidence_only"\) is not None:[^\n]*\n\s*FbgmEvidenceOnlyMetadata\.model_validate\(value\["fbgm_evidence_only"\]\)/);
    assert.ok(dictionary.includes('`metadata.fbgm_evidence_only`'));
    assert.match(types, /records: FbgmEvidenceOnly\[\];/);
  });

  it('has one home for the method, the version and the switch, which is a constant of the code with no number', () => {
    assert.match(models, /FBGM_EVIDENCE_ONLY_METHOD = heuristic_method\("fbgm-step0-evidence-only"\)/);
    assert.match(rule, /\nFBGM_EVIDENCE_ONLY_RULE_VERSION = "1"\n/);
    assert.match(rule, /\nFBGM_EVIDENCE_KEY = "fbgm_evidence_only"\n/);
    assert.match(defaults, /"fbgm_step0_evidence_only": \{"enabled": True\}/);
    assert.match(defaults, /FIXED_SECTIONS: frozenset\[str\] = frozenset\(\s*\{[^}]*"fbgm_step0_evidence_only"/, 'a constant of the code: no flag and no config key');
    assert.match(dictionarySection(dictionary, 'FbgmEvidenceOnlyMetadata'), /`1`: the revision of the rule/);
  });
});

// T611 (the user's bug report on SSB000082.1): CoreFinder's answer for a BGC no BGC Mining detector called is evidence only. The record sits in the BGC's free-form
// `metadata`, so it is typed and documented in the three places like the other records, and no view reads it.
describe('CoreFinder evidence-only record is the same in models.py, bgc.ts and the data dictionary (T611)', () => {
  const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
  const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
  const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
  const rule = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'corefinder_evidence.py'), 'utf-8');

  it('declares the same fields of CorefinderEvidenceOnly and documents exactly those', () => {
    const fields = pydanticFields(models, 'CorefinderEvidenceOnly');
    assert.deepStrictEqual(fields, [
      'tool_name', 'role', 'bgc_id', 'original_id', 'raw_class', 'mapped_class', 'start', 'end', 'core_genes', 'tailoring_genes', 'method', 'rule', 'rule_version', 'reason',
    ]);
    assert.deepStrictEqual([...tsInterfaceFields(types, 'CorefinderEvidenceOnly')].sort(), [...fields].sort(), 'bgc.ts must declare exactly the models.py fields');
    const documented = [...dictionarySection(dictionary, 'CorefinderEvidenceOnly').matchAll(/^\| `(\w+)` \|/gm)].map((m) => m[1]);
    assert.deepStrictEqual([...documented].sort(), [...fields].sort(), 'the data dictionary must document exactly the models.py fields');
  });

  it('keeps the count in the report record, the key of the BGC metadata and the rule version in one place each', () => {
    assert.match(models, /bgcs_evidence_only: int \| None = None/);
    assert.match(types, /bgcs_evidence_only\?: number \| null;/);
    assert.match(rule, /\nCOREFINDER_EVIDENCE_KEY = "corefinder_evidence"\n/);
    assert.match(rule, /\nEVIDENCE_ONLY_RULE_VERSION = "1"\n/);
    assert.match(models, /COREFINDER_EVIDENCE_ONLY_METHOD = heuristic_method\("corefinder-evidence-only"\)/);
    assert.ok(dictionarySection(dictionary, 'ConsolidatedBGC').includes('`corefinder_evidence`'));
    assert.ok(dictionarySection(dictionary, 'ConsolidatedBGC').includes('which is always one a detector called (a BGC no detector called'));
  });

  it('is read by no view: the web reads CoreFinder through the tool states only', () => {
    const offenders = [];
    const walk = (dir) => {
      for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) { if (entry.name !== 'tests') walk(full); continue; }
        if (/\.(ts|tsx)$/.test(entry.name) && fs.readFileSync(full, 'utf-8').includes('corefinder_evidence') && entry.name !== 'bgc.ts' && entry.name !== 'toolStates.ts') offenders.push(full);
      }
    };
    walk(path.join(webDir, 'src'));
    assert.deepStrictEqual(offenders, []);
  });
  // T602 (board decision 68 D-C1, D-C2; the user's decision of 2026-10-31, "join after both"): the structure of record. Six new entities in the three places, the five fields of the
  // structure record optional and null by default and left out of the serialised record (Chemical Structure's own report is unchanged), the join written by one module, the
  // bases of the web's words equal to the model's, and the web reading the fields in one place.
  it('should type, document and keep out of Chemical Structure\'s own report the structure of record (T602)', () => {
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    const join = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'curated_join.py'), 'utf-8');
    // StructureOfRecordEntry and StructureOfRecordReport are the join's own files (never in the dataset's records): documented, not typed in bgc.ts
    for (const entity of ['StructureOfRecord', 'CuratedStructure', 'CuratedSubstrateCall', 'CuratedArchitecture', 'CuratedReassembly', 'CuratedReassemblyChoice']) {
      const fields = pydanticFields(models, entity);
      assert.ok(fields.length > 0, `no fields found for ${entity} in models.py`);
      // T618: `svg_content` of a curated structure is the one field the web server adds (the text of the drawing), never written by the join
      const serverOnly = entity === 'CuratedStructure' ? ['svg_content'] : [];
      assert.deepStrictEqual([...tsInterfaceFields(types, entity)].sort(), [...fields, ...serverOnly].sort(), `bgc.ts ${entity} must declare exactly the models.py fields`);
      const section = dictionarySection(dictionary, entity);
      for (const field of [...fields, ...serverOnly]) assert.ok(section.includes(`\`${field}\``), `data dictionary ${entity} must document ${field}`);
    }
    for (const entity of ['StructureOfRecordEntry', 'StructureOfRecordReport']) {
      const section = dictionarySection(dictionary, 'StructureOfRecordReport');
      for (const field of pydanticFields(models, entity)) assert.ok(section.includes(`\`${field}\``), `data dictionary must document ${entity}.${field}`);
    }
    // T603: the donor's MIBiG class is the join's own record, documented (§7.Z3) and carried by the entry
    const donor = dictionarySection(dictionary, 'MibigClassOfRecord');
    for (const field of pydanticFields(models, 'MibigClassOfRecord')) assert.ok(donor.includes(`\`${field}\``), `data dictionary must document MibigClassOfRecord.${field}`);
    assert.ok(pydanticFields(models, 'StructureOfRecordEntry').includes('mibig_class'));
    // the five fields of the structure record: optional, null by default, typed, documented, and left out of the serialised record
    const fields = ['structure_of_record', 'curated_structures', 'superseded_by_curated', 'curated_substrate_calls', 'curated_architecture', 'curated_reassembly'];
    const record = pydanticFields(models, 'TierAStructurePrediction');
    for (const field of fields) {
      assert.ok(record.includes(field), `models.py TierAStructurePrediction.${field}`);
      assert.ok(tsInterfaceFields(types, 'TierAStructurePrediction').includes(field), `bgc.ts TierAStructurePrediction.${field}`);
      assert.ok(dictionarySection(dictionary, 'TierAStructurePrediction').includes(`| \`${field}\` |`), `the dictionary documents ${field}`);
      assert.match(models, new RegExp(`\\n {4}${field}: [^\\n]*= None\\n`), `${field} is null by default (an older report loads)`);
    }
    assert.ok(models.includes('for key in ("structure_of_record", "curated_structures", "superseded_by_curated", "curated_substrate_calls", "curated_architecture", "curated_reassembly"):'), 'Chemical Structure\'s report leaves the six fields out');
    // the bases are one list
    const bases = /STRUCTURE_OF_RECORD_BASES = \(([^)]*)\)/.exec(models)[1].split(',').map((x) => x.trim().replace(/"/g, '')).filter(Boolean);
    assert.deepStrictEqual(bases, ['curated', 'curated_analogue', 'predicted', 'none']);
    assert.match(types, /export type StructureOfRecordBasis = 'curated' \| 'curated_analogue' \| 'predicted' \| 'none';/);
    // the join is one module; Chemical Structure never reads BGC Annotate (it does not import the join) and the join never rewrites Chemical Structure's report
    const structureStep = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'chemical_structure.py'), 'utf-8');
    assert.ok(!/curated_join|structure_of_record/.test(structureStep.replace(/"{3}[\s\S]*?"{3}/g, '').replace(/^\s*#.*$/gm, '')), 'Chemical Structure does not read BGC Annotate and its code does not know the join (its docstrings may say so)');
    assert.ok(!/write_text\([^)]*structure_path|open\([^)]*structure_path[^)]*"w"/.test(join), 'the join never writes Chemical Structure\'s report');
  });
});

// T810: a gene summary lists every CAZy family the gene carries (`GeneAnnotation.cazy_families`: the catalytic families first, the carbohydrate-binding modules after them) and a CAZyme's `subclass` is its
// catalytic family. models.py declares the field, bgc.ts types it, the dictionary (§8.B) documents it, and `utils/annotationRecord.ts` (`cazyFamiliesView`) is its one reader.
describe('A gene summary lists the CAZy families the gene carries, in all three places (T810)', () => {
  const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
  const types = fs.readFileSync(path.join(webDir, 'src', 'types', 'bgc.ts'), 'utf-8');
  const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
  const reader = fs.readFileSync(path.join(webDir, 'src', 'utils', 'annotationRecord.ts'), 'utf-8');
  const fixture = JSON.parse(fs.readFileSync(path.join(__dirname, 'cazyFamilies.records.json'), 'utf-8'));

  it('declares cazy_families in models.py (null by default: an older report loads), in bgc.ts (optional and nullable) and in the dictionary', () => {
    assert.ok(pydanticFields(models, 'GeneAnnotation').includes('cazy_families'));
    assert.match(models, /\n {4}cazy_families: list\[str\] \| None = None\n/);
    assert.ok(tsInterfaceFields(types, 'GeneAnnotation').includes('cazy_families'));
    assert.match(types, /\n {2}cazy_families\?: string\[\] \| null;/);
    assert.ok(dictionarySection(dictionary, 'GeneAnnotation').includes('| `cazy_families` |'), 'data dictionary §8.B documents cazy_families');
  });

  it('keeps the field after subclass in the model and the interface, and reads it through one function', () => {
    const order = (names) => names.indexOf('cazy_families') - names.indexOf('subclass');
    assert.strictEqual(order(pydanticFields(models, 'GeneAnnotation')), 1);
    assert.strictEqual(order(tsInterfaceFields(types, 'GeneAnnotation')), 1);
    assert.match(reader, /export function cazyFamiliesView\(value: unknown\): CazyFamiliesView \{/);
    assert.match(reader, /cazyFamilies: cazyFamiliesView\(raw\.cazy_families\),/);
  });

  it('holds in the real summaries of the kept Fusarium run: each key a declared field of GeneAnnotation, the families a list of text', () => {
    const declared = pydanticFields(models, 'GeneAnnotation');
    for (const gene of fixture.genes) {
      for (const key of Object.keys(gene)) assert.ok(declared.includes(key), `${gene.locus_tag}: ${key} is a field of GeneAnnotation`);
      assert.ok(Array.isArray(gene.cazy_families) && gene.cazy_families.every((family) => typeof family === 'string' && family.trim() !== ''), gene.locus_tag);
      assert.strictEqual(new Set(gene.cazy_families).size, gene.cazy_families.length, `${gene.locus_tag}: each family once`);
    }
  });
});
