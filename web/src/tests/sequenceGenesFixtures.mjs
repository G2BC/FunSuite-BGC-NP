// The records the T639 / T640 tests share (a module, not a test: `node --test` does not run it alone). `sequenceGenes.records.json` is REAL (the merged dataset of the reference Starship
// SSB000756.1, cut down); `wholeSequenceReport` is DERIVED from it; `syntheticSequence` is SYNTHETIC (a 400-gene sequence of 697,938 bp).
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
export const R = JSON.parse(fs.readFileSync(path.join(here, 'sequenceGenes.records.json'), 'utf-8'));
export const clone = (value) => JSON.parse(JSON.stringify(value));
export const report = (edit) => {
  const r = clone(R);
  if (edit) edit(r);
  return r;
};

/** A whole-sequence BGC: DERIVED from the real record (every gene is in the one BGC no detector called, none lies outside it). */
export const wholeSequenceReport = () =>
  report((r) => {
    const bgc = r.bgcs[0];
    bgc.consensus_class = 'Other';
    bgc.consensus_tier = 'Low';
    bgc.tool_predictions = [];
    bgc.max_start = 1;
    bgc.max_end = r.metadata.gene_prediction.input_length_bp;
    bgc.whole_sequence = {
      start: 1,
      end: r.metadata.gene_prediction.input_length_bp,
      gene_count: 35,
      reason: 'No BGC Mining tool called a BGC on this sequence (asked: antismash, fbgm, funbgcex), so the whole sequence is analysed as one BGC (a FunSuite rule, not a detection).',
      rule_version: '1',
      method: 'funsuite-heuristic:whole-starship-bgc',
      detectors_asked: ['antismash', 'fbgm', 'funbgcex'],
    };
    for (const gene of r.genes_outside_bgcs) {
      const { scaffold, ...rest } = gene;
      bgc.genes.push({ ...rest, detector_support: { method: 'funsuite-heuristic:gene-detector-support', support_types: [], tier_types: [], detectors: [], in_core: null, core_basis: null } });
    }
    bgc.genes.sort((a, b) => a.start - b.start);
    bgc.genes[bgc.genes.findIndex((g) => g.locus_tag.endsWith('g00090'))].detector_support = { method: 'funsuite-heuristic:gene-detector-support', support_types: [], tier_types: [], detectors: [], in_core: null, core_basis: null };
    r.genes_outside_bgcs = [];
  });

/** A synthetic Gene Prediction sequence of `n` genes over `length` bp (the largest curated Starship has 697,938 bp and 240 to 395 genes), one detected BGC over genes 100 to 109 and two captains. */
export function syntheticSequence(n = 400, length = 697_938) {
  const step = Math.floor(length / n);
  const gene = (i, scaffold) => ({
    locus_tag: `SYN_g${String((i + 1) * 10).padStart(5, '0')}`,
    gene_name: null,
    product: null,
    start: 1 + i * step,
    end: i * step + 1_200,
    strand: i % 2 === 0 ? 1 : -1,
    function: 'other',
    is_core: false,
    annotations: { corefinder_function: i % 7 === 0 ? 'biosynthetic-additional' : 'other' },
    origins: [],
    detector_support: i >= 100 && i < 110 ? { method: 'funsuite-heuristic:gene-detector-support', support_types: ['learned'], tier_types: ['learned'], detectors: [{ tool_name: 'f-BGM', detector_type: 'learned', prediction_ids: ['B1'], membership: ['listed'] }] } : { method: 'funsuite-heuristic:gene-detector-support', support_types: [], tier_types: [], detectors: [] },
    annotation: { locus_tag: `SYN_g${String((i + 1) * 10).padStart(5, '0')}`, bgc_ids: i >= 100 && i < 110 ? ['BGC_001_SYN'] : [], role: 'unknown', level: 'E5', tools_run: ['merops'], evidence_ids: [], flags: [], conflicts: [] },
    ...(scaffold ? { scaffold } : {}),
  });
  const all = Array.from({ length: n }, (_, i) => i);
  const inside = all.filter((i) => i >= 100 && i < 110);
  const captain = (i) => ({ tool_name: 'starfish', gene_id: gene(i).locus_tag, contig: 'SYN', start: 1 + i * step, end: i * step + 1_200, strand: 1, neighbourhood_id: `s${i}`, neighbourhood_start: 1, neighbourhood_end: 2, gene_origin: 'existing', captain_family: 'prometheusFam', family_evalue: 1e-50, family_bitscore: 200, method: 'upstream:starfish@1.1.0', boundaries: null, boundary_method: 'not_computed', scope: 'single-genome' });
  return {
    sample_id: 'SYN',
    taxonomy: [],
    tools_detected: [],
    bgcs: [
      {
        consolidated_id: 'BGC_001_SYN',
        scaffold: 'SYN',
        consensus_class: 'Terpene',
        consensus_tier: 'Low',
        max_start: 1 + 100 * step,
        max_end: 109 * step + 1_200,
        genes: inside.map((i) => gene(i)),
        tool_predictions: [{ tool_name: 'f-BGM' }],
        annotation: { bgc_id: 'BGC_001_SYN', locus_tags: inside.map((i) => gene(i).locus_tag), tools_run: ['merops'] },
      },
    ],
    genes_outside_bgcs: all.filter((i) => !inside.includes(i)).map((i) => gene(i, 'SYN')),
    starfish_captains: [captain(20), captain(300)],
    metadata: {
      input_from_step: 'gene_prediction',
      corefinder: { status: 'completed', scope: 'sequence', sequences: [{ sequence_id: 'SYN', status: 'ran', cds_count: n, scope: 'sequence', genes_labelled: n, genes_labelled_in_bgcs: 10, genes_labelled_outside_bgcs: n - 10, raw_class: 'Other' }] },
      gene_prediction: { strategy: 'combined', policy_version: '1.0.0', max_sequence_bp_used: 1_192_580, input_record_id: 'SYN', input_length_bp: length, gene_count: n, predictors: [] },
    },
  };
}

