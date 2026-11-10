/**
 * The colour of a point of the chemical-space scatter, and the legend that names the colours the plot draws.
 *
 * A point is coloured by the NP-Classifier pathway its record holds, as the record writes it, and by nothing else: not the consensus class, not a guess. NP-Classifier's pathway list is
 * seven names, in the plural (`Terpenoids`, `Polyketides` ...: `Classifier/dict/index_v1.json` of the pinned clone, MIT; `pathwayColours.test.mjs` keeps the table equal to that list and
 * to the pathways of the real records). The producer writes the scalar `npclassifier_pathway` by joining the pathways NP-Classifier answered with `"; "`
 * (`NPClassifierResult.join`), so one record may hold several: such a point takes ONE colour, `SEVERAL_PATHWAYS`, and its hover card lists them. A record with no pathway
 * (the tool gave none or did not run) is drawn in the neutral colour and named `NO_PATHWAY.label`; a name this table does not know is printed as recorded and drawn in the neutral colour
 * (never matched to the nearest one).
 *
 * The point's fill is ONE hex in both themes, so every colour holds 3:1 against the scatter card's surface in the light theme (white, slate-50) and in the dark theme (dark-950, dark-900)
 * (SC 1.4.11) and the first four, the pathways of nearly every fungal BGC, hold the data-viz skill's all-pairs gates (normal-vision and colour-blind separation); `pathwayColours.test.mjs`
 * computes both from the hexes. Pure: no browser.
 */

/** How NP-Classifier's pathway answers are joined in the scalar field (`NPClassifierResult.join`); several pathways are told apart by it. */
export const PATHWAY_SEPARATOR = ';';

export interface PathwayColour {
  /** NP-Classifier's name of the pathway, as it writes it. */
  name: string;
  colour: string;
}

/** NP-Classifier's seven pathways, in the legend's fixed order (the likeliest in a fungal BGC first), with their colours. */
export const NP_CLASSIFIER_PATHWAYS: readonly PathwayColour[] = [
  { name: 'Polyketides', colour: '#0d69f2' },
  { name: 'Amino acids and Peptides', colour: '#b62eb0' },
  { name: 'Terpenoids', colour: '#19966e' },
  { name: 'Alkaloids', colour: '#f4430c' },
  { name: 'Shikimates and Phenylpropanoids', colour: '#a24b36' },
  { name: 'Fatty acids', colour: '#9a76d4' },
  { name: 'Carbohydrates', colour: '#cb6c6d' },
];

/** A record that holds more than one pathway. */
export const SEVERAL_PATHWAYS = { label: 'Several pathways', colour: '#8b8318' } as const;

/** A record with no NP-Classifier pathway, and the colour of a pathway name the table does not know. */
export const NO_PATHWAY = { label: 'No NP-Classifier pathway', colour: '#64748b' } as const;

/** How the hover card and the accessible name word a point with no pathway. */
export const PATHWAY_NOT_RECORDED = 'none recorded';

export type PathwayKind = 'none' | 'single' | 'several';

export interface PathwayView {
  kind: PathwayKind;
  /** The pathways as the record writes them, in its order; empty for `none`. */
  names: string[];
  /** The legend entry the point belongs to: the pathway's name, `SEVERAL_PATHWAYS.label`, or `NO_PATHWAY.label`. */
  label: string;
  colour: string;
  /** The point has one pathway and the table knows it (a name it does not know is drawn neutral and listed under its own name). */
  known: boolean;
}

const COLOUR_OF = new Map(NP_CLASSIFIER_PATHWAYS.map((p) => [p.name, p.colour] as const));

/** The view of a pathway field as a record holds it (`npclassifier_pathway`): `null`, empty or blank is none. */
export function pathwayView(recorded: string | null | undefined): PathwayView {
  const names = typeof recorded === 'string' ? recorded.split(PATHWAY_SEPARATOR).map((n) => n.trim()).filter((n) => n !== '') : [];
  if (names.length === 0) return { kind: 'none', names, label: NO_PATHWAY.label, colour: NO_PATHWAY.colour, known: false };
  if (names.length > 1) return { kind: 'several', names, label: SEVERAL_PATHWAYS.label, colour: SEVERAL_PATHWAYS.colour, known: true };
  const colour = COLOUR_OF.get(names[0]);
  return { kind: 'single', names, label: names[0], colour: colour ?? NO_PATHWAY.colour, known: colour !== undefined };
}

export interface PathwayLegendEntry {
  label: string;
  colour: string;
}

/**
 * The legend of a set of points: the entries the plot draws and no other, in one fixed order: the table's pathways, `Several pathways`, the names the table does not know (in the order
 * they first appear, neutral), and `No NP-Classifier pathway` last.
 */
export function pathwayLegend(views: Iterable<PathwayView>): PathwayLegendEntry[] {
  const drawn = new Set<string>();
  const unknown: string[] = [];
  for (const view of views) {
    drawn.add(view.label);
    if (view.kind === 'single' && !view.known && !unknown.includes(view.label)) unknown.push(view.label);
  }
  const entries: PathwayLegendEntry[] = [];
  for (const { name, colour } of NP_CLASSIFIER_PATHWAYS) if (drawn.has(name)) entries.push({ label: name, colour });
  if (drawn.has(SEVERAL_PATHWAYS.label)) entries.push({ label: SEVERAL_PATHWAYS.label, colour: SEVERAL_PATHWAYS.colour });
  for (const name of unknown) entries.push({ label: name, colour: NO_PATHWAY.colour });
  if (drawn.has(NO_PATHWAY.label)) entries.push({ label: NO_PATHWAY.label, colour: NO_PATHWAY.colour });
  return entries;
}

/** `Pathway: Terpenoids`, `Pathways: Alkaloids; Amino acids and Peptides` or `Pathway: none recorded`: the hover card's line and the accessible name's phrase. */
export function pathwayLine(view: PathwayView): string {
  if (view.kind === 'none') return `Pathway: ${PATHWAY_NOT_RECORDED}`;
  return `${view.kind === 'several' ? 'Pathways' : 'Pathway'}: ${view.names.join('; ')}`;
}
