import type { Step2Warning, TierAStructurePrediction } from '../types/bgc';

/**
 * What Step 2 recorded about a BGC it could not fully predict (T115). Until then a failure to read
 * an antiSMASH file, a region RAIChU could not parse, a diagram that was not drawn or a RiPP search
 * that failed was only a DEBUG line; now the BGC's own record says so (`metadata.chemical_structure_warnings`,
 * `raichu_details.error` / `region_parse_error` / `svg_error`). Everything here reads what the report
 * recorded; nothing is inferred and no value is invented.
 */

export interface Step2Problem {
  stage: string;
  /** What failed, in words. */
  label: string;
  message: string;
  file: string | null;
}

/** Display names of the `stage` values Step 2 records; an unknown stage is shown as written. */
export const STEP2_STAGE_LABELS: Record<string, string> = {
  'antismash-gbk': 'antiSMASH GenBank',
  'antismash-json': 'antiSMASH JSON',
  'antismash-dir': 'antiSMASH directory',
  'region-domains': 'Region domains',
  'raichu-region': 'RAIChU region parse',
  'raichu-structure': 'RAIChU structure',
  'raichu-cyclic': 'RAIChU cyclic products',
  'raichu-svg': 'RAIChU diagram',
  'raichu-alternative': 'RAIChU alternative assembly',
  'ripp-hunter': 'RiPP precursor search',
  'ripp-structure': 'RiPP structure',
  'ripp-svg': 'RiPP diagram',
  'routing-evidence': 'Routing evidence',
  'routing': 'Structure routing',
  'routing-mapping': 'Routing mapping',
  'paras': 'PARAS join',
};

const nonEmptyString = (value: unknown): string | null =>
  typeof value === 'string' && value.trim() !== '' ? value.trim() : null;

/**
 * The problems of one Step 2 prediction: its recorded warnings, then each of `raichu_details`'
 * `region_parse_error`, `error` and `svg_error` that no recorded warning already says (a report older
 * than T115 holds only those; "no collinear module could be assembled" is one of them). Empty when
 * nothing went wrong.
 */
export function step2Problems(prediction?: TierAStructurePrediction | null): Step2Problem[] {
  if (!prediction) return [];
  const problems: Step2Problem[] = [];
  const recorded = prediction.metadata?.chemical_structure_warnings;
  if (Array.isArray(recorded)) {
    for (const entry of recorded as Partial<Step2Warning>[]) {
      const message = nonEmptyString(entry?.message);
      if (!message) continue;
      const stage = nonEmptyString(entry?.stage) ?? 'step2';
      problems.push({
        stage,
        label: STEP2_STAGE_LABELS[stage] ?? stage,
        message,
        file: nonEmptyString(entry?.file),
      });
    }
  }
  const details = prediction.raichu_details ?? {};
  const fromDetails: [string, unknown][] = [
    ['raichu-region', details.region_parse_error],
    ['raichu-structure', details.error],
    ['raichu-svg', details.svg_error],
  ];
  for (const [stage, value] of fromDetails) {
    const message = nonEmptyString(value);
    if (!message || problems.some((p) => p.message.includes(message))) continue;
    problems.push({ stage, label: STEP2_STAGE_LABELS[stage], message, file: null });
  }
  return problems;
}
