/**
 * The mark of each compound of a dashboard (T800; the function `compound_marks` of `docs/redesign/tools/build_sections.py`). A chart that draws one thing for each compound (a strip of
 * measured values, a row of a table, a legend) names the compound by a COLOUR AND A SHAPE, never by colour alone, and the same mark names the compound in every chart of the page.
 *
 *  - Up to six compounds (`FEW_COMPOUNDS`) each have their own colour (six tones, `mark.compound-1` to `-6` of `tailwind.config.js`) and one of three shapes (circle, square, diamond), so
 *    the first six marks are all different.
 *  - With more, the COLOUR says the kind of compound, a curated compound or a predicted core scaffold, and the SHAPE says which compound of that kind: eight shapes to a kind
 *    (`KIND_SHAPES`). A kind with more than eight compounds (`SHAPES_PER_KIND`) keeps one mark for all of them, a circle for the curated ones and a diamond for the predicted ones: nothing is
 *    drawn twice with two meanings, and a shape that repeated would say a false identity.
 *
 * A mark is a description (`CompoundMarkSpec`); `components/common/CompoundMark.tsx` draws it. Pure: no React, so a test loads it directly.
 */

export type CompoundKind = 'curated' | 'predicted';

export type MarkShape = 'circle' | 'square' | 'diamond' | 'triangle' | 'triangle-down' | 'cross' | 'ring' | 'frame';

/** Up to this many compounds each has its own colour. */
export const FEW_COMPOUNDS = 6;

/** The shapes of a kind, in the order they are given: the first compound of a kind is a circle, the second a square ... */
export const KIND_SHAPES: readonly MarkShape[] = ['circle', 'square', 'diamond', 'triangle', 'triangle-down', 'cross', 'ring', 'frame'];

/** More compounds of one kind than this and the kind keeps one mark. */
export const SHAPES_PER_KIND: number = KIND_SHAPES.length;

/** The three shapes of the first six compounds, in order. */
const OWN_SHAPES: readonly MarkShape[] = ['circle', 'square', 'diamond'];

/** The colours of the first six compounds (CSS variables of the active theme; their light and dark hexes are `mark.compound-N` of `tailwind.config.js`). */
export const COMPOUND_TONES: readonly string[] = [1, 2, 3, 4, 5, 6].map((n) => `var(--dv-compound-${n})`);

/** The colour of a kind of compound. */
export const KIND_TONES: Readonly<Record<CompoundKind, string>> = { curated: 'var(--dv-curated)', predicted: 'var(--dv-predicted)' };

/** The words of a kind, as the legend and a mark's name say them. */
export const KIND_WORDS: Readonly<Record<CompoundKind, string>> = { curated: 'Curated compound', predicted: 'Predicted core scaffold' };

/** The one mark of a kind that has more compounds than shapes. */
const CROWDED_SHAPE: Readonly<Record<CompoundKind, MarkShape>> = { curated: 'circle', predicted: 'diamond' };

export type MarkMode = 'own' | 'kind';

export interface CompoundMarkSpec {
  readonly shape: MarkShape;
  /** A CSS colour: a variable of the active theme. */
  readonly tone: string;
  readonly kind: CompoundKind;
  /** `own`: this compound has its own colour and shape. `kind`: the colour says the kind, the shape which compound of the kind. */
  readonly mode: MarkMode;
  /** The kind has more compounds than shapes: this one mark stands for all of them. */
  readonly shared: boolean;
}

/** The mark of each compound, in the order of `kinds` (what each compound is). An empty list has no marks. */
export function compoundMarks(kinds: readonly CompoundKind[]): CompoundMarkSpec[] {
  if (kinds.length <= FEW_COMPOUNDS) {
    return kinds.map((kind, k) => ({ shape: OWN_SHAPES[k % OWN_SHAPES.length], tone: COMPOUND_TONES[k % COMPOUND_TONES.length], kind, mode: 'own', shared: false }));
  }
  const total: Record<CompoundKind, number> = { curated: 0, predicted: 0 };
  for (const kind of kinds) total[kind] += 1;
  const seen: Record<CompoundKind, number> = { curated: 0, predicted: 0 };
  return kinds.map((kind) => {
    const nth = seen[kind];
    seen[kind] += 1;
    const shared = total[kind] > SHAPES_PER_KIND;
    return { shape: shared ? CROWDED_SHAPE[kind] : KIND_SHAPES[nth], tone: KIND_TONES[kind], kind, mode: 'kind', shared };
  });
}

export interface CompoundKey {
  readonly kind: CompoundKind;
  readonly words: string;
  readonly count: number;
  readonly tone: string;
}

/**
 * What the colour says, for a legend: the kinds present with how many compounds each has. Empty for six compounds or fewer (each has its own colour and is named where it is drawn),
 * so the legend is drawn only where the colour alone would not say which compound a mark is.
 */
export function compoundKeys(kinds: readonly CompoundKind[]): CompoundKey[] {
  if (kinds.length <= FEW_COMPOUNDS) return [];
  return (Object.keys(KIND_TONES) as CompoundKind[])
    .map((kind) => ({ kind, words: KIND_WORDS[kind], count: kinds.filter((x) => x === kind).length, tone: KIND_TONES[kind] }))
    .filter((key) => key.count > 0);
}

/** The accessible name of a mark: the compound, then what its colour and shape say. */
export function compoundMarkName(name: string, spec: CompoundMarkSpec): string {
  const shape = spec.shape.replace('-', ' ');
  if (spec.mode === 'own') return `${name} (${shape})`;
  return `${name}: ${KIND_WORDS[spec.kind].toLowerCase()}, ${spec.shared ? 'one mark for all of its kind' : shape}`;
}
