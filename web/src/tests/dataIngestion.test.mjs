import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';

describe('FunSuite-BGC-Map Data Ingestion & Schema Conformance', () => {
  const candidatePaths = [
    path.resolve('./public/data/GCA_014839625.1.json'),
    path.resolve('../results/Palbidus_MPD161/consolidated/fungi_bgc_consolidated.json'),
    path.resolve('../results/GCA_014839625.1/consolidated/fungi_bgc_consolidated.json'),
  ];
  const samplePath = candidatePaths.find((p) => fs.existsSync(p)) || candidatePaths[0];

  it('should parse real consolidated JSON output without error', () => {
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

  it('should validate ConsolidatedBGC fields on every cluster', () => {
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

  it('should correctly evaluate mobilome linkage constraints', () => {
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

  it('should validate taxonomic metadata and gene functional annotations', () => {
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
});

