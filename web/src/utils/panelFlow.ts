/**
 * Panels in rows of twelve columns (T800; the function `flow` of `docs/redesign/tools/build_sections.py`). A section is a grid of panels, each asking for a span of 3 to 12 columns; the flow
 * puts them in order, fills each row and answers the span each panel is drawn at:
 *
 *  - a panel with no body is left out before anything is placed (`isBlank`): a row never has a hole where a chart had no record, and nothing is drawn for it;
 *  - a panel goes to the row being filled while its span still fits in twelve, else it starts the next row;
 *  - a row that does not fill is STRETCHED over the twelve columns: the missing columns are given one at a time, from the first panel on, round and round (a lone panel of 4 is 12 wide,
 *    two panels of 4 are 6 and 6, a 5 and a 4 are 7 and 5);
 *  - one small panel (4 columns or less) left alone in a row after a row of three panels of 4 is PAIRED with the third of them, so the page has two rows of two and no row of one.
 *
 * Pure: no React, so a test loads it directly. A panel's `body` is whatever the caller built (a node, a string, null): `isBlank` reads only what is certain to draw nothing.
 */

/** The columns of the grid. */
export const FLOW_COLUMNS = 12;

/** A panel is small, and is paired with the row before it when it stands alone, at this many columns or fewer. */
export const SMALL_PANEL_SPAN = 4;

/** What a panel is to the flow: how many columns it asks for. */
export interface Flowable {
  readonly span: number;
}

export interface PlacedPanel<T extends Flowable> {
  readonly item: T;
  /** The columns the panel is drawn at, after the row has been stretched. */
  readonly span: number;
  /** The row it is in, from 0. */
  readonly row: number;
}

/** True for a body that is certain to draw nothing: null, undefined, a boolean, an empty string or an array of such. A React element, a number and a non-empty string are bodies. */
export function isBlank(body: unknown): boolean {
  if (body === null || body === undefined || typeof body === 'boolean') return true;
  if (typeof body === 'string') return body.trim() === '';
  if (Array.isArray(body)) return body.every(isBlank);
  return false;
}

/**
 * The placed panels, in the order given. An entry that is not an item (null, undefined, false: what `cond && panel` leaves) and an item `isEmpty` says has nothing to draw are left out.
 * A span outside 1 to 12 is a mistake of the caller and throws.
 */
export function flowPanels<T extends Flowable>(
  items: readonly (T | null | undefined | false)[],
  isEmpty: (item: T) => boolean = () => false,
): PlacedPanel<T>[] {
  const kept: T[] = [];
  for (const entry of items) {
    if (entry === null || entry === undefined || entry === false) continue;
    if (!Number.isInteger(entry.span) || entry.span < 1 || entry.span > FLOW_COLUMNS) {
      throw new RangeError(`a panel spans 1 to ${FLOW_COLUMNS} columns, not ${entry.span}`);
    }
    if (isEmpty(entry)) continue;
    kept.push(entry);
  }
  const rows: T[][] = [];
  let row: T[] = [];
  for (const item of kept) {
    if (row.length > 0 && row.reduce((sum, x) => sum + x.span, 0) + item.span > FLOW_COLUMNS) {
      rows.push(row);
      row = [];
    }
    row.push(item);
  }
  if (row.length > 0) rows.push(row);
  // three small panels and then one alone: two rows of two
  for (let i = 1; i < rows.length; i += 1) {
    const above = rows[i - 1];
    if (rows[i].length === 1 && rows[i][0].span <= SMALL_PANEL_SPAN && above.length === 3 && above.every((x) => x.span === SMALL_PANEL_SPAN)) {
      rows[i] = [above[2], rows[i][0]];
      rows[i - 1] = above.slice(0, 2);
    }
  }
  const placed: PlacedPanel<T>[] = [];
  rows.forEach((members, index) => {
    const spans = members.map((x) => x.span);
    const missing = FLOW_COLUMNS - spans.reduce((sum, n) => sum + n, 0);
    for (let i = 0; i < missing; i += 1) spans[i % spans.length] += 1;
    members.forEach((item, k) => placed.push({ item, span: spans[k], row: index }));
  });
  return placed;
}
