/**
 * The widths the wide tables of a dashboard need, in px (T805): ADMET-AI's and Deep-PK's tables have one column for each endpoint (41 and about 54 of them for a genome's compounds) and the CHAMOIS table one
 * for each cluster (70). Each table keeps its columns at the width below and scrolls inside its own labelled region where the panel is narrower; the approved page holds them at 1280 px, so the
 * widths are numbers a test can check against the width a panel has there (`PANEL_INNER_PX_AT_1280`, measured in a browser: the page's 1,274 px less the margins and the card's padding).
 *
 * Pure: the components take their `minWidth` from here, so a change of a column's width is a change of one number and its test.
 */

/** The inner width of a full-width panel at a window 1,280 px wide (measured from the rendered page with a classic scrollbar). */
export const PANEL_INNER_PX_AT_1280 = 1184;

/** The room for the names of the compounds in a table of endpoints, and the width of one cell: a table of calls is narrower (a glyph), a table of percentiles holds a number of two digits. */
export const FINGERPRINT_LABEL_PX = 150;
export const fingerprintCellPx = (narrow: boolean): number => (narrow ? 16 : 20);

/** A category with few endpoints is narrower than its own name: it gets one blank column as wide as the name needs, so every name is whole and none touches the next. */
export function fingerprintPadPx(group: string, columns: number, cell: number): number {
  return Math.max(0, Math.round(group.length * 7 + 12) - (columns * (cell + 3) + 4));
}

/** The width of a table of endpoints grouped by category: the names, then each category's columns and its padding. */
export function fingerprintMinWidth(groups: readonly { group: string; columns: readonly unknown[] }[], narrow: boolean): number {
  const cell = fingerprintCellPx(narrow);
  return FINGERPRINT_LABEL_PX + groups.reduce((sum, g) => sum + g.columns.length * (cell + 1) + fingerprintPadPx(g.group, g.columns.length, cell) + 6, 0);
}

/** The table of classes by cluster: room for the names of the classes, then a band (8 px and its gap) or an upright id (a line of text) for each cluster, then the count. */
export const MATRIX_LABEL_PX = 190;
export const MATRIX_COUNT_PX = 56;
export const MATRIX_BANDED_PITCH_PX = 10;
export const MATRIX_UPRIGHT_PITCH_PX = 14;
export const clusterMatrixMinWidth = (columns: number, banded: boolean): number => MATRIX_LABEL_PX + (banded ? MATRIX_BANDED_PITCH_PX : MATRIX_UPRIGHT_PITCH_PX) * columns + MATRIX_COUNT_PX;
