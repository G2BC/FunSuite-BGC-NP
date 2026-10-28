/**
 * What the web says wherever it shows a BGC-MAP score (the user's decision of 2026-10-28 on card T455): BGC-MAP, Chemical Structure's
 * structure-to-BGC match, is trained on MIBiG 4.0, which contains the reference genome, and its correctness has not been measured. Worded
 * ONCE here; the Python side has the same sentence (`bgc_mac_map.BGC_MAP_TRAINING_CAVEAT`, quoted by the CLI help, the run log and the
 * docs) and `bgcMapCaveat.test.mjs` reads that constant and fails a copy that differs. Every view that draws a score renders
 * `components/common/BgcMapCaveat.tsx`, which prints this and nothing else (`frontendGuidelines.test.mjs` fails a file that reads
 * `bgc_map_match_score` and does not).
 */
export const BGC_MAP_TRAINING_CAVEAT =
  'BGC-MAP is trained on MIBiG 4.0, which contains Aspergillus fumigatus Af293, so a score for that reference genome is in-distribution; its correctness has not been measured.';
