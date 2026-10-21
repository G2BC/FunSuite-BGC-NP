import type { ConsolidatedBGC, GeneFeature } from '../types/bgc';
import { ANNOTATION_ROLES, annotatedRole, hasAnnotatorSummary, roleWord } from './annotationRecord.ts';
import { ANNOTATION_ROLE_COLORS, ANNOTATION_ROLE_FALLBACK, ROLE_COLORS, getGeneRoleColor, readableTextColor } from './colorScales.ts';

/**
 * What the genomic track colours a gene by (T281): BGC Annotate's role, when the BGC has a BGC Annotate summary, or the BGC Mining
 * role the track always drew (`getGeneRoleColor`). The person picks it above the track; a BGC with no summary offers only the BGC
 * Mining role. The colour is never the only cue: the arrow's accessible name, its popover and the legend say the role in words
 * (`label`), and the legend lists the roles the BGC's genes have.
 *
 * Pure: its cases are in `annotationRecord.test.mjs`, beside the reader it asks.
 */

export type GeneColourMode = 'annotate' | 'mining';

/** A gene's fill, outline, ink and the words of what the colour says. `hideTag`: no locus tag on its arrow (an unknown role). */
export interface GeneColour {
  bg: string;
  border: string;
  text: string;
  label: string;
  hideTag: boolean;
}

/** The words of a gene BGC Annotate's summary of its BGC does not list (the BGC has a summary, the gene none). */
export const NOT_IN_SUMMARY_LABEL = 'Not in the BGC Annotate summary';
const NOT_IN_SUMMARY_FILL = '#cbd5e1'; // slate-300: lighter than every role, so it is not read as one
const NOT_IN_SUMMARY: GeneColour = {
  bg: NOT_IN_SUMMARY_FILL,
  border: '#64748b',
  text: readableTextColor(NOT_IN_SUMMARY_FILL),
  label: NOT_IN_SUMMARY_LABEL,
  hideTag: true,
};

/** The roles whose genes' arrows carry no locus tag, as the BGC Mining "Unknown" ones never did. */
const UNTAGGED_ROLES: ReadonlySet<string> = new Set(['unknown', 'unknown_conserved']);

/** The modes a BGC offers: BGC Annotate's role only when the BGC has a summary of an annotator run. */
export function colourModes(bgc: Pick<ConsolidatedBGC, 'annotation'>): GeneColourMode[] {
  return hasAnnotatorSummary(bgc) ? ['annotate', 'mining'] : ['mining'];
}

/** The mode the track starts in: BGC Annotate's role when the BGC offers it. */
export const defaultColourMode = (bgc: Pick<ConsolidatedBGC, 'annotation'>): GeneColourMode => colourModes(bgc)[0];

/** The words of each mode, for the control and the legend. */
export const COLOUR_MODE_WORDS: Readonly<Record<GeneColourMode, string>> = {
  annotate: 'BGC Annotate role',
  mining: 'BGC Mining role',
};

/** A gene's colour in `mode`. */
export function geneColour(gene: GeneFeature, bgc: Pick<ConsolidatedBGC, 'annotation'>, mode: GeneColourMode): GeneColour {
  if (mode === 'mining') {
    const role = getGeneRoleColor(gene);
    return { ...role, hideTag: role.label === ROLE_COLORS.other.label };
  }
  const role = annotatedRole(gene, bgc);
  if (role === null) return NOT_IN_SUMMARY;
  const fill = ANNOTATION_ROLE_COLORS[role] ?? ANNOTATION_ROLE_FALLBACK;
  return { ...fill, label: roleWord(role), hideTag: UNTAGGED_ROLES.has(role) };
}

/** The legend of BGC Annotate's roles for the BGC's genes: the roles present, in the vocabulary's order, then any other. */
export function annotateLegend(bgc: Pick<ConsolidatedBGC, 'annotation' | 'genes'>): { label: string; color: string }[] {
  const present = new Set(bgc.genes.map((gene) => annotatedRole(gene, bgc)));
  const legend = ANNOTATION_ROLES.filter((role) => present.has(role)).map((role) => ({ label: roleWord(role), color: ANNOTATION_ROLE_COLORS[role].bg }));
  const others = [...present].filter((role): role is string => role !== null && !(ANNOTATION_ROLES as readonly string[]).includes(role));
  for (const role of others) legend.push({ label: roleWord(role), color: ANNOTATION_ROLE_FALLBACK.bg });
  if (present.has(null)) legend.push({ label: NOT_IN_SUMMARY_LABEL, color: NOT_IN_SUMMARY_FILL });
  return legend;
}
