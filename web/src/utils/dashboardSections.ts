/**
 * The seven sections of a dashboard and the colour of each (`docs/redesign/proposal.md` section 6.14; T800). A dashboard is one page of seven numbered sections, one for each stage of the
 * analysis, and each section has ONE colour: its heading's left rule, its number's fill and the bars of its charts that are not about a category.
 *
 * The colours are tokens (`section` of `tailwind.config.js`), read through the CSS variables `--dv-sec-<id>` (the fill under the white number: 4.5:1 or more in both themes) and
 * `--dv-bar-<id>` (the same hue as a bar, a rule and a border: DEFAULT on a light card, the lighter `dark` tone on a dark one, 3:1 or more on the card in each theme) of the
 * `dashboard parts` block of `index.css`. This module spells the variable names and nothing else: `frontendGuidelines.test.mjs` computes every pair from the config.
 *
 * Pure: nothing is imported at run time, so a test loads it directly.
 */

export type SectionId =
  | 'gene-prediction'
  | 'gene-annotation'
  | 'bgc-prediction'
  | 'bgc-annotation'
  | 'chemical-structures'
  | 'chemical-classification'
  | 'bioactivities';

export interface SectionDef {
  readonly id: SectionId;
  /** The number in the badge, 1 to 7, in the order of the analysis. */
  readonly number: number;
  /** The heading, as the mock-ups print it. */
  readonly title: string;
}

/** The seven sections, in order. A dashboard draws the ones it has records for, with their own numbers: a Starship with no cluster has sections 1 to 3 only. */
export const DASHBOARD_SECTIONS: readonly SectionDef[] = [
  { id: 'gene-prediction', number: 1, title: 'Gene Prediction' },
  { id: 'gene-annotation', number: 2, title: 'Gene Annotation' },
  { id: 'bgc-prediction', number: 3, title: 'BGC Prediction' },
  { id: 'bgc-annotation', number: 4, title: 'BGC Annotation' },
  { id: 'chemical-structures', number: 5, title: 'Chemical Structures' },
  { id: 'chemical-classification', number: 6, title: 'Chemical Classification' },
  { id: 'bioactivities', number: 7, title: 'Bioactivities, Pharmacokinetics and ADMET' },
];

const BY_ID: ReadonlyMap<SectionId, SectionDef> = new Map(DASHBOARD_SECTIONS.map((section) => [section.id, section]));

export function sectionOf(id: SectionId): SectionDef {
  const found = BY_ID.get(id);
  if (found === undefined) throw new Error(`unknown dashboard section: ${id}`);
  return found;
}

/** The id of the section's element, the target of its chip in the section navigation. */
export const sectionAnchor = (id: SectionId): string => `s-${id}`;

/** The id of the section's heading, which names the section for a screen reader and takes the focus when its chip is followed. */
export const sectionHeadingId = (id: SectionId): string => `h-${id}`;

/** The two variables of a section's colour: the fill under its white number and its bar tone, in the theme in force. */
export function sectionTone(id: SectionId): { readonly fill: string; readonly bar: string } {
  return { fill: `var(--dv-sec-${id})`, bar: `var(--dv-bar-${id})` };
}

/** The sections of `ids` in the order of the analysis, each once, and none this module does not know: what a navigation lists. */
export function sectionsInOrder(ids: Iterable<SectionId>): SectionDef[] {
  const wanted = new Set(ids);
  return DASHBOARD_SECTIONS.filter((section) => wanted.has(section.id));
}

/**
 * The colour of the chip that carries a family's id (`IPR000001`, `PF00172`): the database the id belongs to, read from its letters. InterPro is cyan, Pfam violet, any other database
 * slate (the `family` tokens of `tailwind.config.js`). White text on each holds 4.5:1 and each holds 3:1 against a card in both themes, so the id is text on a chip and never a colour alone.
 */
export function familyIdTone(id: string): string {
  const prefix = /^[A-Z]+/.exec(id)?.[0] ?? '';
  if (prefix === 'IPR') return 'var(--dv-family-ipr)';
  if (prefix === 'PF') return 'var(--dv-family-pfam)';
  return 'var(--dv-family-other)';
}
