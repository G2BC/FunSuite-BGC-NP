import type { ConsolidatedBGC, GeneFeature } from '../types/bgc';
import { ANNOTATION_ROLES, geneAnnotation, hasAnnotatorSummary, roleWord, type GeneScope } from './annotationRecord.ts';
import { ANNOTATION_ROLE_COLORS, ANNOTATION_ROLE_FALLBACK, ROLE_COLORS, getGeneRoleColor } from './colorScales.ts';

/**
 * The role a gene is shown with, and who gave it (T371, decision 42 C353; decisions 34 and 38).
 *
 * The pipeline has more sources of a gene's role than the BGC Mining tools: the transcription-factor annotator and its known
 * regulators, TCDB with DeepTMHMM2's membrane segments, the characterized references, the core calls ... BGC Annotate's
 * reconciliation (T279) already weighs all of them, the BGC Mining tools' gene kinds and core calls among them (its
 * `antismash_gene_kind`, `corefinder_gene_role` and `miner_core_call` rows), under its policies P1 to P16. So the role a view shows
 * is BGC Annotate's role where BGC Annotate has a summary of the gene from a run in which an annotator ran, and the BGC Mining role
 * (`getGeneRoleColor`: `is_core`, then the gene kind in `function`) otherwise; never a second weighing of the evidence here, and never
 * the input file's `product` or `gene` label (identity only). On Af293 chromosome 6 the gliotoxin regulator gliZ is `regulation`
 * (E1) there and every gene with a TCDB family and DeepTMHMM2 helices `transport`, where the BGC Mining tools record `other`.
 *
 * `geneRole` is the one reader of that rule: the gene table, the gene panel, the MIBiG Synteny tab and the genomic track (and its
 * minimap) ask it, and no view reads `function`, `is_core` or a summary's role itself (`frontendGuidelines.test.mjs`, T371). Every
 * role names its source in words (`named`, `sourceWords`): the colour is never the only cue.
 *
 * The track can still be coloured by the BGC Mining tools alone ('mining'), for a cluster BGC Annotate has a summary of: what those
 * tools record, said so in the control's words.
 *
 * Pure: its cases are in `geneRole.test.mjs` (real records of Af293 chromosomes 6 and 5, and mutants) and `annotationRecord.test.mjs`.
 */

/** Who gave the role shown: BGC Annotate's reconciliation, or the BGC Mining tools when BGC Annotate gives the gene none. */
export type RoleSource = 'annotate' | 'mining';

/** The words of each source. */
export const ROLE_SOURCE_WORDS: Readonly<Record<RoleSource, string>> = {
  annotate: 'BGC Annotate',
  mining: 'BGC Mining tools',
};

/** Why the BGC Mining tools give the role: BGC Annotate has no summary of the cluster, ran no annotator, or does not list the gene. */
export type NoAnnotation = 'not_in_dataset' | 'no_annotator' | 'not_in_summary';

/** A gene's fill, outline, ink and the words of what the colour says. `hideTag`: no locus tag on its arrow (an unknown role). */
export interface GeneColour {
  bg: string;
  border: string;
  text: string;
  /** The role's words alone ("Regulation", "Regulator / TF"). */
  label: string;
  hideTag: boolean;
  source: RoleSource;
  sourceWords: string;
  /** The role and its source in words, for names, popovers and legends: "Regulation (BGC Annotate)". */
  named: string;
}

/** The role a view shows. `level`: BGC Annotate's evidence level, null when the BGC Mining tools gave the role. */
export interface GeneRole extends GeneColour {
  level: string | null;
  /** Why BGC Annotate gives the gene no role, when the BGC Mining tools gave it; null when BGC Annotate gave it. */
  noAnnotation: NoAnnotation | null;
}

/** The roles whose genes' arrows carry no locus tag, as the BGC Mining "Unknown" ones never did. */
const UNTAGGED_ROLES: ReadonlySet<string> = new Set(['unknown', 'unknown_conserved']);

const named = (label: string, source: RoleSource) => `${label} (${ROLE_SOURCE_WORDS[source]})`;

/** The BGC Mining tools' role of a gene (T353, T358): what they record, `is_core` then `function`, and nothing else. */
function miningRole(gene: Pick<GeneFeature, 'function' | 'is_core'>, noAnnotation: NoAnnotation | null): GeneRole {
  const role = getGeneRoleColor(gene);
  return {
    bg: role.bg,
    border: role.border,
    text: role.text,
    label: role.label,
    hideTag: role.label === ROLE_COLORS.other.label,
    source: 'mining',
    sourceWords: ROLE_SOURCE_WORDS.mining,
    named: named(role.label, 'mining'),
    level: null,
    noAnnotation,
  };
}

/** The role a view shows for `gene` of `bgc`: BGC Annotate's where it has a summary of the gene, else the BGC Mining tools'. */
export function geneRole(
  gene: Pick<GeneFeature, 'locus_tag' | 'annotation' | 'function' | 'is_core'>,
  bgc?: GeneScope | null,
): GeneRole {
  const view = geneAnnotation(gene, bgc);
  if (view.state !== 'annotated') return miningRole(gene, view.state);
  const role = view.gene.role;
  const fill = Object.prototype.hasOwnProperty.call(ANNOTATION_ROLE_COLORS, role) ? ANNOTATION_ROLE_COLORS[role] : ANNOTATION_ROLE_FALLBACK;
  const label = roleWord(role);
  return {
    bg: fill.bg,
    border: fill.border,
    text: fill.text,
    label,
    hideTag: UNTAGGED_ROLES.has(role),
    source: 'annotate',
    sourceWords: ROLE_SOURCE_WORDS.annotate,
    named: named(label, 'annotate'),
    level: view.gene.level || null,
    noAnnotation: null,
  };
}

/** What the genomic track colours a gene by: the role shown (`geneRole`), or the BGC Mining tools' role alone. */
export type GeneColourMode = 'role' | 'mining';

/** The modes a BGC offers: the BGC Mining tools alone only beside a BGC Annotate summary (otherwise the role shown is theirs). */
export function colourModes(bgc: Pick<ConsolidatedBGC, 'annotation'>): GeneColourMode[] {
  return hasAnnotatorSummary(bgc) ? ['role', 'mining'] : ['role'];
}

/** The mode the track starts in: the role shown. */
export const defaultColourMode = (bgc: Pick<ConsolidatedBGC, 'annotation'>): GeneColourMode => colourModes(bgc)[0];

/** The words of each mode, for the control and the export's legend. */
export const COLOUR_MODE_WORDS: Readonly<Record<GeneColourMode, string>> = {
  role: 'Role',
  mining: 'BGC Mining tools only',
};

/** A gene's colour in `mode`. */
export function geneColour(
  gene: Pick<GeneFeature, 'locus_tag' | 'annotation' | 'function' | 'is_core'>,
  bgc: Pick<ConsolidatedBGC, 'annotation'>,
  mode: GeneColourMode,
): GeneColour {
  const role = mode === 'mining' ? miningRole(gene, null) : geneRole(gene, bgc);
  return {
    bg: role.bg,
    border: role.border,
    text: role.text,
    label: role.label,
    hideTag: role.hideTag,
    source: role.source,
    sourceWords: role.sourceWords,
    named: role.named,
  };
}

/** The BGC Mining roles of the track's legend in its 'mining' mode, in their order (the five it always listed). */
export const MINING_LEGEND_ROLES: readonly string[] = ['core', 'tailoring', 'transport', 'regulator', 'other'];

/**
 * The legend of the roles `genes` are shown with (each named with its source), one entry per role and source: BGC Annotate's in
 * the vocabulary's order, then any other role it gave, then the BGC Mining tools' in their palette's order.
 */
export function roleLegend(
  genes: readonly Pick<GeneFeature, 'locus_tag' | 'annotation' | 'function' | 'is_core'>[],
  bgc: Pick<ConsolidatedBGC, 'annotation'>,
): { label: string; color: string }[] {
  const shown = new Map<string, GeneRole>();
  for (const gene of genes) {
    const role = geneRole(gene, bgc);
    if (!shown.has(role.named)) shown.set(role.named, role);
  }
  const vocabulary = ANNOTATION_ROLES.map((role) => roleWord(role));
  const miningLabels = [...new Set(Object.values(ROLE_COLORS).map((role) => role.label))];
  const rank = (role: GeneRole) => {
    if (role.source === 'annotate') {
      const at = vocabulary.indexOf(role.label);
      return at >= 0 ? at : vocabulary.length;
    }
    return vocabulary.length + 1 + miningLabels.indexOf(role.label);
  };
  return [...shown.values()]
    .sort((a, b) => rank(a) - rank(b) || a.named.localeCompare(b.named))
    .map((role) => ({ label: role.named, color: role.bg }));
}

/** The words of the roles whose gene is drawn as an outline and not as a filled shape: BGC Annotate's `unknown` (no informative evidence) and the BGC Mining tools' "Unknown". */
const OPEN_ROLE_LABELS: ReadonlySet<string> = new Set([roleWord('unknown'), ROLE_COLORS.other.label]);

/**
 * Is the gene of this role drawn as a dashed outline (the one-row gene strip, T798)? A second cue beside the hue: the role's words are the legend's, and an unknown gene is the one shape that is
 * open, so a role is never told by colour alone. Unknown, conserved is a filled shape: it has a family or an orthology assignment.
 */
export const isOpenRole = (role: Pick<GeneRole, 'label'>): boolean => OPEN_ROLE_LABELS.has(role.label);

/** One role of a set of genes: the entry of `roleLegend` with how many genes have it, and what its shape is drawn with. */
export interface RoleTally {
  /** The role and its source in words, as `roleLegend` names it. */
  named: string;
  /** The role's words alone. */
  label: string;
  source: RoleSource;
  bg: string;
  border: string;
  open: boolean;
  count: number;
}

/** The roles `genes` are shown with, in the legend's order (`roleLegend`: one entry per role and source), each with the number of genes that have it. Every gene is in exactly one entry. */
export function roleTally(
  genes: readonly Pick<GeneFeature, 'locus_tag' | 'annotation' | 'function' | 'is_core'>[],
  bgc: Pick<ConsolidatedBGC, 'annotation'>,
): RoleTally[] {
  const found = new Map<string, { role: GeneRole; count: number }>();
  for (const gene of genes) {
    const role = geneRole(gene, bgc);
    const entry = found.get(role.named);
    if (entry) entry.count += 1;
    else found.set(role.named, { role, count: 1 });
  }
  return roleLegend(genes, bgc).flatMap((entry) => {
    const hit = found.get(entry.label);
    return hit ? [{ named: hit.role.named, label: hit.role.label, source: hit.role.source, bg: hit.role.bg, border: hit.role.border, open: isOpenRole(hit.role), count: hit.count }] : [];
  });
}
