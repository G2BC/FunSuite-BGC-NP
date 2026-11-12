import type { LauncherToolAvailability } from '../services/api';

/**
 * The launcher's tool cards each print the first pre-flight error of their tool. When the server
 * lacks the FUNSUITE_* variables `funsuite setup` stored, that error carries the whole diagnosis
 * (the variable, the stale shell, the re-activation step) and every card would repeat it. The
 * banner at the top of the launcher states it once, so the cards keep only the tool's own first
 * sentence and point at the banner. Without a server warning nothing changes.
 */
export const SEE_SERVER_WARNING = 'The cause for every tool is in the warning at the top of this page.';

export function briefReason(reason: string): string {
  const first = reason.split(/\.\s/)[0].replace(/\.$/, '');
  return `${first}. ${SEE_SERVER_WARNING}`;
}

const brief = (errors: string[]): string[] => errors.map(briefReason);

export function briefAvailability(
  availability: LauncherToolAvailability | null,
  serverWarning: string | null,
): LauncherToolAvailability | null {
  if (availability === null || !serverWarning) return availability;
  return {
    cassis: { ...availability.cassis, errors: brief(availability.cassis.errors) },
    bgc_annotate: { ...availability.bgc_annotate, errors: brief(availability.bgc_annotate.errors) },
    bgc_annotate_without_deeptmhmm2: {
      ...availability.bgc_annotate_without_deeptmhmm2,
      errors: brief(availability.bgc_annotate_without_deeptmhmm2.errors),
    },
    icsbgc: {
      ...availability.icsbgc,
      delimit_errors: brief(availability.icsbgc.delimit_errors),
      anchor_scan_errors: brief(availability.icsbgc.anchor_scan_errors),
    },
    deeppk: { ...availability.deeppk, errors: brief(availability.deeppk.errors) },
    chamois: { ...availability.chamois, errors: brief(availability.chamois.errors) },
    paras: { ...availability.paras, errors: brief(availability.paras.errors) },
    cupp: { ...availability.cupp, errors: brief(availability.cupp.errors) },
    structure_search: { ...availability.structure_search, errors: brief(availability.structure_search.errors) },
    hitec: { ...availability.hitec, errors: brief(availability.hitec.errors) },
    contp: { ...availability.contp, errors: brief(availability.contp.errors) },
  };
}
