// Where the words beside the anchor-only markers of one Track 3 row go (T158). Pure: positions in,
// label boxes out, so the rule is tested without a browser (web/src/tests/trackLabels.test.mjs).
// `pickLabelBoxes` (T184) is the choice rule shared with the labels under the captain markers of Track 2
// (utils/trackLayout `placeCaptainLabels`).

/** Gap between a marker and its own label, in canvas px. */
export const ANCHOR_LABEL_GAP = 8;
/**
 * Free space a label keeps from every other mark of the row and from every other label, in canvas px:
 * twice the gap to its own marker, so a label squeezed between two marks still sits nearer the one it names.
 */
export const LABEL_CLEARANCE = 16;

/** One mark of a tool's row: the horizontal extent it is drawn over, in canvas px (`x1 <= x2`). */
export interface RowMark {
  x1: number;
  x2: number;
  /** An anchor-only marker, which carries a label. A filled bar is only an obstacle to the others'. */
  labelled: boolean;
}

/** The box one label is drawn in (`x1 < x2`), beside the marker it names. */
export interface LabelBox {
  side: 'right' | 'left';
  x1: number;
  x2: number;
}

export interface LabelLayout {
  /** The label's width in canvas px (monospace: characters times the advance). */
  width: number;
  /** Leftmost x a label may start at: the right end of the row's tool name, with room. */
  minX: number;
  /** Rightmost x a label may reach: the canvas width. */
  maxX: number;
  gap?: number;
  clearance?: number;
}

/**
 * One label for each anchor-only marker of a row, in the order of `marks` (`null` where the mark has
 * none: it is not an anchor-only marker, or no room is left for its label).
 *
 * A label sits at its marker's right, or at its left when something blocks the right: a label never
 * covers another mark of the row, another label, the row's tool name, or leaves the canvas. When a
 * marker has no room on either side it gets no label; its text alternative and the legend line carry
 * the sentence, so nothing is invented (no count, no merged label). The layout labels as many markers
 * as the row has room for, and among those prefers the right-hand side, so a lone marker keeps its
 * label to its right.
 */
export function placeAnchorLabels(marks: ReadonlyArray<RowMark>, layout: LabelLayout): Array<LabelBox | null> {
  const { width, minX, maxX } = layout;
  const gap = layout.gap ?? ANCHOR_LABEL_GAP;
  const clearance = layout.clearance ?? LABEL_CLEARANCE;

  // The boxes each marker could take: right and left of it, in bounds and clear of every other mark.
  const candidates = marks.map((mark, i): LabelBox[] => {
    if (!mark.labelled || mark.x2 < 0 || mark.x1 > maxX) return [];
    const boxes: LabelBox[] = [
      { side: 'right', x1: mark.x2 + gap, x2: mark.x2 + gap + width },
      { side: 'left', x1: mark.x1 - gap - width, x2: mark.x1 - gap },
    ];
    return boxes.filter(
      (box) =>
        box.x1 >= minX &&
        box.x2 <= maxX &&
        marks.every((other, k) => k === i || box.x2 <= other.x1 - clearance || box.x1 >= other.x2 + clearance)
    );
  });

  // Marks left to right; the shared rule picks the most labels, preferring the right-hand side.
  const order = marks.map((_, i) => i).sort((a, b) => marks[a].x1 - marks[b].x1 || marks[a].x2 - marks[b].x2 || a - b);
  return pickLabelBoxes(candidates, order, clearance, (box) => box.side === 'right');
}

/**
 * Which of the boxes each marker could take to draw (T184: the rule `placeAnchorLabels` always had, shared with the captain
 * labels of Track 2): at most one box per marker, as many markers labelled as the row has room for, and among the
 * layouts with the most labels the one with the most `preferred` boxes. `order` lists the markers left to right; a
 * box must start at least `clearance` right of the end of the box picked before it, so no two overlap, and the
 * answer is in the order of `candidates` (`null`: the marker gets no label).
 */
export function pickLabelBoxes<T extends { x1: number; x2: number }>(
  candidates: ReadonlyArray<ReadonlyArray<T>>,
  order: ReadonlyArray<number>,
  clearance: number,
  preferred: (box: T) => boolean
): Array<T | null> {
  type Best = { count: number; preferred: number; picks: Array<T | null> };
  const memo = new Map<string, Best>();
  const solve = (k: number, edge: number): Best => {
    if (k === order.length) return { count: 0, preferred: 0, picks: [] };
    const key = `${k}|${edge}`;
    const known = memo.get(key);
    if (known) return known;
    const skipped = solve(k + 1, edge);
    let best: Best = { count: skipped.count, preferred: skipped.preferred, picks: [null, ...skipped.picks] };
    for (const box of candidates[order[k]]) {
      if (box.x1 < edge + clearance) continue;
      const rest = solve(k + 1, box.x2);
      const count = rest.count + 1;
      const liked = rest.preferred + (preferred(box) ? 1 : 0);
      if (count > best.count || (count === best.count && liked > best.preferred)) {
        best = { count, preferred: liked, picks: [box, ...rest.picks] };
      }
    }
    memo.set(key, best);
    return best;
  };

  const placed = solve(0, -Infinity).picks;
  const result: Array<T | null> = candidates.map(() => null);
  order.forEach((markIndex, k) => {
    result[markIndex] = placed[k];
  });
  return result;
}
