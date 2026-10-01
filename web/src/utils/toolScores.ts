import { formatToolDisplayName } from './colorScales.ts';

/**
 * What `ToolEvidence.score` means for each tool that can write one (T125). The producers record
 * different things under the one field, so a view never prints a bare number or a shared heading
 * such as "Confidence": it prints the value with the caption of its own tool, taken from this
 * table. The meanings come from the parsers that fill the field (`consolidation/parsers/`):
 *
 * - f-BGM (`fbgm.py`): its `putative_BGC.csv` column `confidence_score (mean)`: the mean, over the
 *   cluster's genes, of the model's per-gene score (a sigmoid output between 0 and 1, averaged
 *   over the model's submodels; `third_party/fbgm` `bgc_prediction.py`, `model.py`).
 * - icsBGC (`icsbgc.py`, `anchor_score`): the PF05141 anchor hit's `pyhmmer` `Hit.score`, the bit
 *   score of the whole sequence after null2 correction. It is unbounded and not a probability,
 *   and it scores the anchor gene, not the locus.
 * - antiSMASH, FunBGCeX, CoreFinder, CASSIS, SMIPS: no score. (CASSIS's MEME E-value is kept in
 *   its metadata on purpose: it is not a confidence. antiSMASH's KnownClusterBlast score and
 *   FunBGCeX's similarity belong to the MIBiG hit and the FunBGCs entry, not to the evidence.)
 *
 * `tests/dataIngestion.test.mjs` fails when a parser starts passing a score the table does not
 * know, so a new producer cannot be shown under another tool's caption by accident.
 */
export type ToolScoreKind = 'confidence' | 'hmm_bit_score' | 'none';

export interface ToolScoreMeaning {
  kind: ToolScoreKind;
  /** Caption under the value: what the number is. */
  label: string;
  /** Appended to the value. */
  unit: string;
  decimals: number;
  /** One sentence for a tooltip: what the producer recorded and its range. */
  description: string;
}

const NO_SCORE = (description: string): ToolScoreMeaning => ({
  kind: 'none',
  label: 'none recorded',
  unit: '',
  decimals: 3,
  description,
});

/** Keyed by `formatToolDisplayName(tool_name)`. */
export const TOOL_SCORE_MEANING: Record<string, ToolScoreMeaning> = {
  'f-BGM': {
    kind: 'confidence',
    label: 'mean confidence, 0 to 1',
    unit: '',
    decimals: 3,
    description:
      "f-BGM's confidence_score (mean): the mean over the cluster's genes of the model's per-gene score, between 0 and 1.",
  },
  ICSBGC: {
    kind: 'hmm_bit_score',
    label: 'PF05141 anchor HMM bit score, not a probability',
    unit: ' bits',
    decimals: 1,
    description:
      'The PF05141 anchor hit: pyhmmer Hit.score, the bit score of the whole sequence after null2 correction. Higher is a stronger profile match; it is unbounded and scores the anchor gene, not the locus.',
  },
  antiSMASH: NO_SCORE('antiSMASH records no score on its regions (its KnownClusterBlast score belongs to the MIBiG hit).'),
  FunBGCeX: NO_SCORE("FunBGCeX records no score on its predictions (its similarity score belongs to the FunBGCs entry)."),
  CoreFinder: NO_SCORE('CoreFinder emits labels only.'),
  CASSIS: NO_SCORE('CASSIS records no score: its MEME motif E-value is kept in the evidence metadata, not as a score.'),
  SMIPS: NO_SCORE('SMIPS records no score on its anchor genes.'),
};

export interface ToolScoreView {
  /** False when the tool recorded no value. */
  recorded: boolean;
  /** The value with its unit, or `none recorded`. */
  value: string;
  /** What the value is, in the producer's terms; empty when nothing was recorded. */
  label: string;
  /** Tooltip sentence about this tool's score. */
  description: string;
  kind: ToolScoreKind | 'unknown';
}

export const NO_SCORE_TEXT = 'none recorded';

export function toolScoreView(toolName: string, score: number | null | undefined): ToolScoreView {
  const meaning = TOOL_SCORE_MEANING[formatToolDisplayName(toolName)];
  const present = typeof score === 'number' && Number.isFinite(score);
  if (!present) {
    return {
      recorded: false,
      value: NO_SCORE_TEXT,
      label: '',
      description: meaning ? meaning.description : 'This tool recorded no score.',
      kind: meaning ? meaning.kind : 'unknown',
    };
  }
  if (!meaning || meaning.kind === 'none') {
    // A value the table has no meaning for: shown as written, never under a caption of another tool.
    return {
      recorded: true,
      value: String(score),
      label: 'score, meaning not documented for this tool',
      description: 'The tool recorded a score; its meaning is not documented here, so it is not interpreted.',
      kind: meaning ? 'none' : 'unknown',
    };
  }
  return {
    recorded: true,
    value: `${score.toFixed(meaning.decimals)}${meaning.unit}`,
    label: meaning.label,
    description: meaning.description,
    kind: meaning.kind,
  };
}
