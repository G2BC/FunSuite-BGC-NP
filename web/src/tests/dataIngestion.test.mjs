import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';

import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const webDir = path.resolve(__dirname, '..', '..');
const repoRoot = path.resolve(webDir, '..');

// Provenance vocabulary of the optional `method` field. Must stay identical to
// METHOD_LABEL_PATTERN in src/funsuite_bgc_np/consolidation/models.py, the
// MethodLabel type in web/src/types/bgc.ts and docs/data_dictionary.md §0.
const METHOD_LABEL_PATTERN = /^(?:upstream:[^\s@]+@\S+|funsuite-heuristic:\S+|not_computed)$/;

function assertMethodLabel(value, where) {
  if (value === null || value === undefined) return;
  assert.strictEqual(typeof value, 'string', `${where}.method must be a string when present`);
  assert.match(value, METHOD_LABEL_PATTERN, `${where}.method has an invalid provenance label: ${value}`);
}

// No consolidated dataset is bundled with the frontend (web/public/data/ is git-ignored, T07).
// The schema-conformance checks below run against real pipeline output only: the file named by
// FUNSUITE_CONSOLIDATED_JSON, or else the first results/<sample>/consolidated/fungi_bgc_consolidated.json
// found in the repo. When neither exists the checks are skipped (reported, never silently passed).
function findLocalConsolidatedJson() {
  const override = process.env.FUNSUITE_CONSOLIDATED_JSON;
  if (override && fs.existsSync(override)) return path.resolve(override);
  const resultsDir = path.resolve(repoRoot, 'results');
  if (!fs.existsSync(resultsDir)) return null;
  const hits = fs
    .readdirSync(resultsDir, { withFileTypes: true })
    .filter((d) => d.isDirectory())
    .map((d) => path.join(resultsDir, d.name, 'consolidated', 'fungi_bgc_consolidated.json'))
    .filter((p) => fs.existsSync(p))
    .sort();
  return hits[0] ?? null;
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
      assert.ok(['High', 'Medium', 'Low'].includes(bgc.consensus_tier), `Invalid tier: ${bgc.consensus_tier}`);
      assert.ok(typeof bgc.consensus_class === 'string');
      assert.ok(Array.isArray(bgc.tool_predictions), 'tool_predictions must be array');
      assert.ok(bgc.tool_predictions.length > 0, 'Every BGC must have >= 1 tool prediction');
      assert.ok(typeof bgc.mobilome === 'object', 'mobilome must be an object');
      assert.strictEqual(typeof bgc.mobilome.is_starship_linked, 'boolean');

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

  it('should correctly evaluate mobilome linkage constraints', { skip: skipReason }, () => {
    const rawContent = fs.readFileSync(samplePath, 'utf-8');
    const data = JSON.parse(rawContent);

    for (const bgc of data.bgcs) {
      if (bgc.mobilome.is_starship_linked) {
        assert.ok(
          bgc.mobilome.distance_to_bgc >= 0 && bgc.mobilome.distance_to_bgc <= 50000,
          `Linked starship distance must be <= 50kb, got ${bgc.mobilome.distance_to_bgc}`
        );
        assert.ok(bgc.mobilome.element_id, 'Linked starship must have element_id');
      } else {
        assert.strictEqual(bgc.mobilome.distance_to_bgc, -1);
      }
    }
  });

  it('should validate taxonomic metadata and gene functional annotations', { skip: skipReason }, () => {
    const rawContent = fs.readFileSync(samplePath, 'utf-8');
    const data = JSON.parse(rawContent);

    if (data.sample_id === 'GCA_014839625.1') {
      assert.strictEqual(data.organism, 'Penicillium ucsense');
      assert.strictEqual(data.strain, 'S1M29');
      assert.ok(Array.isArray(data.taxonomy), 'taxonomy must be array');
      assert.ok(data.taxonomy.includes('Penicillium'), 'Taxonomy must include genus Penicillium');
      assert.strictEqual(data.tax_id, 'taxon:2839758');

      // Verify genes contain extracted KEGG, EggNOG, and GO annotations
      const allGenes = data.bgcs.flatMap((b) => b.genes);
      const genesWithKegg = allGenes.filter((g) => g.kegg && g.kegg.length > 0);
      assert.ok(genesWithKegg.length > 0, 'Must have genes with KEGG annotations');

      const genesWithEggnog = allGenes.filter((g) => g.eggnog && g.eggnog.length > 0);
      assert.ok(genesWithEggnog.length > 0, 'Must have genes with EggNOG annotations');

      const genesWithSecreted = allGenes.filter((g) => g.secreted && g.secreted.length > 0);
      assert.ok(genesWithSecreted.length > 0, 'Must have genes with secreted signal peptides');

      const genesWithMembrane = allGenes.filter((g) => g.membrane && g.membrane.length > 0);
      assert.ok(genesWithMembrane.length > 0, 'Must have genes with transmembrane topologies');
    }
  });

  it('should validate Step 2, Step 3, and Step 4 schemas on enriched BGCs', { skip: skipReason }, () => {
    const rawContent = fs.readFileSync(samplePath, 'utf-8');
    const data = JSON.parse(rawContent);

    // Filter clusters with structure prediction
    const bgcsWithStruct = data.bgcs.filter((b) => b.structure_prediction);
    assert.ok(bgcsWithStruct.length > 0, 'Must have clusters with Step 2 structure_prediction');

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

    // Step 3 chemical classification validation
    const bgcsWithClass = data.bgcs.filter((b) => b.chemical_classification);
    assert.ok(bgcsWithClass.length > 0, 'Must have clusters with Step 3 chemical_classification');

    const CLASSYFIRE_FIELDS = ['classyfire_kingdom', 'classyfire_superclass', 'classyfire_class', 'classyfire_subclass'];
    const NPCLASSIFIER_FIELDS = ['npclassifier_pathway', 'npclassifier_superclass', 'npclassifier_class'];

    for (const b of bgcsWithClass) {
      const cc = b.chemical_classification;
      assert.ok(typeof cc.bgc_id === 'string');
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
    }

    // Step 4 bioactivity & properties validation
    const bgcsWithBio = data.bgcs.filter((b) => b.bioactivity_properties);
    assert.ok(bgcsWithBio.length > 0, 'Must have clusters with Step 4 bioactivity_properties');

    const STEP4_PHYSCHEM_FIELDS = ['logp', 'tpsa', 'hbd', 'hba', 'rotatable_bonds', 'qed', 'lipinski_violations'];
    const STEP4_SCORE_FIELDS = [
      'antibacterial_score',
      'antifungal_score',
      'cytotoxic_anticancer_score',
      'antiviral_score',
      'immunosuppressive_score',
    ];

    for (const b of bgcsWithBio) {
      const bp = b.bioactivity_properties;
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
      for (const key of STEP4_PHYSCHEM_FIELDS) {
        if (provenance[key] === 'not_computed') {
          assert.ok(bp[key] === null || bp[key] === undefined, `${bp.bgc_id}.${key} must be null when not_computed`);
        }
      }
      if (provenance.molecular_weight === 'not_computed') {
        assert.ok(bp.molecular_weight === null || bp.molecular_weight === undefined, `${bp.bgc_id}.molecular_weight must be null when not_computed`);
      }
      if (provenance.bioactivity_scores === 'not_computed') {
        for (const key of STEP4_SCORE_FIELDS) {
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
});

