import type { ChemicalStructureWarning, TierAStructurePrediction } from '../types/bgc';

/**
 * What the Chemical Structure step recorded about a BGC it could not fully predict (T115). Until then a failure to read
 * an antiSMASH file, a region RAIChU could not parse, a diagram that was not drawn or a RiPP search
 * that failed was only a DEBUG line; now the BGC's own record says so (`metadata.chemical_structure_warnings`,
 * `raichu_details.error` / `region_parse_error` / `svg_error`). Everything here reads what the report
 * recorded; nothing is inferred and no value is invented.
 */

export interface ChemicalStructureProblem {
  stage: string;
  /** What failed, in words. */
  label: string;
  message: string;
  file: string | null;
}

/** Display names of the `stage` values the Chemical Structure step records; an unknown stage is shown as written. */
export const CHEMICAL_STRUCTURE_STAGE_LABELS: Record<string, string> = {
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
  // T453: an A domain whose drawn substrate is not the called one, a call RAIChU cannot draw that outranks one it can, or a substrate not met in fungi
  'substrate-selection': 'Substrate selection',
};

const nonEmptyString = (value: unknown): string | null =>
  typeof value === 'string' && value.trim() !== '' ? value.trim() : null;

/**
 * The problems of one Chemical Structure prediction: its recorded warnings, then each of `raichu_details`'
 * `region_parse_error`, `error` and `svg_error` that no recorded warning already says (a report older
 * than T115 holds only those; "no collinear module could be assembled" is one of them). Empty when
 * nothing went wrong.
 */
export function chemicalStructureProblems(prediction?: TierAStructurePrediction | null): ChemicalStructureProblem[] {
  if (!prediction) return [];
  const problems: ChemicalStructureProblem[] = [];
  const recorded = prediction.metadata?.chemical_structure_warnings;
  if (Array.isArray(recorded)) {
    for (const entry of recorded as Partial<ChemicalStructureWarning>[]) {
      const message = nonEmptyString(entry?.message);
      if (!message) continue;
      const stage = nonEmptyString(entry?.stage) ?? 'chemical-structure';
      problems.push({
        stage,
        label: CHEMICAL_STRUCTURE_STAGE_LABELS[stage] ?? stage,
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
    problems.push({ stage, label: CHEMICAL_STRUCTURE_STAGE_LABELS[stage], message, file: null });
  }
  return problems;
}

/** The problems of one prediction that belong to any of these stages (`CHEMICAL_STRUCTURE_STAGE_LABELS` keys), in the order recorded (T430). */
export const problemsOfStages = (prediction: TierAStructurePrediction | null | undefined, ...stages: string[]): ChemicalStructureProblem[] =>
  chemicalStructureProblems(prediction).filter((problem) => stages.includes(problem.stage));

/**
 * Why the structure route of a record could not be computed (T430): the messages of its `routing` entries, joined by `; `, as the
 * Chemical Structure step recorded them; null when it recorded none. A record that carries no route AND this entry is a routing FAILURE
 * (`chemical_structure.py`, `_warn_unrouted`), which is not the same as a report written before the routing (no route, no entry):
 * `utils/structureRoute.ts` tells the two apart with it, and nothing is inferred from the class, the status or the tier.
 */
export function routingFailureReason(prediction?: TierAStructurePrediction | null): string | null {
  const messages = problemsOfStages(prediction, 'routing').map((problem) => problem.message);
  return messages.length > 0 ? messages.join('; ') : null;
}
