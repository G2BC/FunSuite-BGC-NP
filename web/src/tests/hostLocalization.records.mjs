// The host-localization records T831's tests read, BUILT BY HAND from the data contract (`HostLocalizationAnnotation`, `HostLocalizationCall`, `BgcHostLocalization` and
// `HostLocalizationGene` of `models.py`): no kept results tree carries this field yet, because LOCALIZER runs only under a declared plant host and the kept runs declared none.
// Every value is what the producer writes (`bgc_annotate/host_localization_block.py`): the summaries, the sorted `evidence_ids`, the window 62-130 in the full protein against
// LOCALIZER's own 42-110 in the mature sequence, and the nucleus with NO probability and NO window are that module's own output for one chloroplast-and-nucleus gene, one gene
// asked about and called nothing for, one gene it was not asked about and one with a mitochondrial transit peptide.

/** The provenance label of both blocks: reconciliation's reading of the rows, a FunSuite rule. */
export const BLOCK_METHOD = 'funsuite-heuristic:host-localization-block';

/** The gene with a chloroplast transit peptide and a nuclear localization signal, as the producer writes it. */
export const CHLOROPLAST_AND_NUCLEUS = {
  status: 'assessed',
  reason: null,
  compartments: ['chloroplast', 'nucleus'],
  calls: [
    { compartment: 'chloroplast', probability: 0.877, start: 62, end: 130, mature_start: 42, mature_end: 110, motifs: [], evidence_id: '504bb19065153caa6610' },
    { compartment: 'nucleus', probability: null, start: null, end: null, mature_start: null, mature_end: null, motifs: ['KRKR'], evidence_id: '3ddbf4ede65aff2e11bc' },
  ],
  signal_peptide_end: 20,
  signal_peptide_source: 'SignalP 6 (fast)',
  evidence_ids: ['3ddbf4ede65aff2e11bc', '504bb19065153caa6610'],
  summary:
    'In the plant cell LOCALIZER predicts a chloroplast transit peptide at 62-130 (probability 0.877); a nuclear localization signal (KRKR) (its mature sequence was cut after residue 20, the site SignalP 6 (fast) recorded). This is where LOCALIZER predicts the protein would go inside a plant cell, not where it goes in the fungus.',
  rule_version: '1',
  method: BLOCK_METHOD,
};

/** A protein LOCALIZER was asked about and called nothing for: a RESULT. */
export const ASKED_NONE_CALLED = {
  status: 'assessed',
  reason: null,
  compartments: [],
  calls: [],
  signal_peptide_end: 20,
  signal_peptide_source: 'SignalP 6 (fast)',
  evidence_ids: ['3273a043ff11f87c157f'],
  summary:
    'LOCALIZER found no transit peptide and no nuclear localization signal for this protein in the plant cell (its mature sequence was cut after residue 20, the site SignalP 6 (fast) recorded). This is where LOCALIZER predicts the protein would go inside a plant cell, not where it goes in the fungus.',
  rule_version: '1',
  method: BLOCK_METHOD,
};

/** A protein LOCALIZER was NOT asked about, with the producer's reason. */
export const NOT_ASKED = {
  status: 'not_assessed',
  reason: 'no signal peptide is recorded for this protein',
  compartments: [],
  calls: [],
  signal_peptide_end: null,
  signal_peptide_source: null,
  evidence_ids: ['65aa3d86e97daf121ae3'],
  summary:
    "LOCALIZER was not asked about this protein: no signal peptide is recorded for this protein. LOCALIZER's question is where a protein would go inside a plant cell, not in the fungus that secretes it.",
  rule_version: '1',
  method: BLOCK_METHOD,
};

/** A mitochondrial transit peptide alone (the third compartment of the contract). */
export const MITOCHONDRION = {
  status: 'assessed',
  reason: null,
  compartments: ['mitochondrion'],
  calls: [{ compartment: 'mitochondrion', probability: 0.712, start: 24, end: 61, mature_start: 4, mature_end: 41, motifs: [], evidence_id: 'bb11c0ffee22d33e44f5' }],
  signal_peptide_end: 20,
  signal_peptide_source: 'TargetP 2.0',
  evidence_ids: ['bb11c0ffee22d33e44f5'],
  summary:
    'In the plant cell LOCALIZER predicts a mitochondrial transit peptide at 24-61 (probability 0.712) (its mature sequence was cut after residue 20, the site TargetP 2.0 recorded). This is where LOCALIZER predicts the protein would go inside a plant cell, not where it goes in the fungus.',
  rule_version: '1',
  method: BLOCK_METHOD,
};

/** The cluster's block of the four genes above, as the producer writes it. */
export const CLUSTER_BLOCK = {
  genes_assessed: 3,
  genes_not_assessed: 1,
  by_compartment: { chloroplast: 1, mitochondrion: 1, nucleus: 1 },
  not_assessed_reasons: { 'no signal peptide is recorded for this protein': 1 },
  genes: [
    { locus_tag: 'G1', compartments: ['chloroplast', 'nucleus'], chloroplast_probability: 0.877, mitochondrion_probability: null },
    { locus_tag: 'G4', compartments: ['mitochondrion'], chloroplast_probability: null, mitochondrion_probability: 0.712 },
  ],
  summary:
    'Of 3 secreted protein(s) of this cluster asked about, LOCALIZER predicts a compartment of the plant cell for some (1 chloroplast, 1 mitochondrion, 1 nucleus). This is where LOCALIZER predicts the protein would go inside a plant cell, not where it goes in the fungus.',
  rule_version: '1',
  method: BLOCK_METHOD,
};

/** The whole cluster as the dataset carries it: the summary of the BGC and the four genes with their own summaries. */
export function clusterOf(block = CLUSTER_BLOCK, genes = [['G1', CHLOROPLAST_AND_NUCLEUS], ['G2', ASKED_NONE_CALLED], ['G3', NOT_ASKED], ['G4', MITOCHONDRION]]) {
  const tags = genes.map(([tag]) => tag);
  return {
    consolidated_id: 'BGC_001',
    annotation: {
      bgc_id: 'BGC_001',
      locus_tags: tags,
      tools_run: ['localization', 'host_localization'],
      role_counts: { unknown_conserved: tags.length },
      level_counts: { E4: tags.length },
      tf_families: [],
      tc_families: [],
      integrity_fraction: null,
      unknown_fraction: null,
      context_rows: {},
      nearest_captain: null,
      method: 'funsuite-heuristic:annotation-reconcile',
      ...(block === null ? {} : { host_localization: block }),
    },
    genes: genes.map(([tag, host]) => ({
      locus_tag: tag,
      start: 1,
      end: 300,
      strand: 1,
      annotation: {
        locus_tag: tag,
        role: 'unknown_conserved',
        level: 'E4',
        integrity: null,
        localization: null,
        tm_count: null,
        flags: [],
        conflicts: [],
        evidence_ids: [],
        tools_run: ['localization', 'host_localization'],
        summary: 'a gene of the cluster',
        method: 'funsuite-heuristic:annotation-reconcile',
        ...(host === null ? {} : { host_localization: host }),
      },
    })),
  };
}

