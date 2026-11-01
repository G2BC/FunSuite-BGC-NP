/**
 * The Starship element of a Gene Prediction sequence as the curated Starbase record gives it (T629, board decision 73), read from the final output's
 * `<sample>.starship_summary.tsv` (`starship.SUMMARY_COLUMNS`, written by `funsuite export`): the length of the element, its Starbase accession and
 * StarshipID, its family, navis and haplotype, and the direct and terminal inverted repeats placed on it, each AS RECORDED. The dataset the page loads does
 * not carry the Starbase comment of the input GenBank, so the tab reads this file through the server; a cell the file writes as `not recorded` or leaves empty is
 * not shown (nothing is defaulted, nothing is computed here, no boundary row is chosen: Starbase's own note OQ-004).
 *
 * Pure: a text in, rows out, so `starshipElement.test.mjs` runs it without a browser.
 */

/** The cell the producer writes for a value the record does not hold. */
export const NOT_RECORDED_CELL = 'not recorded';

/** One field of the element: the column it comes from, the label the tab prints and the value as the file holds it. */
export interface ElementField {
  column: string;
  label: string;
  value: string;
}

export interface ElementView {
  /** The sample of the row (the Starship's own id). */
  sample: string;
  fields: ElementField[];
}

/** The columns the tab shows, in the order it shows them, with their labels. */
export const ELEMENT_COLUMNS: readonly { column: string; label: string; unit?: string }[] = [
  { column: 'element_length_bp', label: 'Length', unit: 'bp' },
  { column: 'starbase_accession', label: 'Starbase accession' },
  { column: 'starship_id', label: 'StarshipID' },
  { column: 'family', label: 'Family' },
  { column: 'navis', label: 'Navis' },
  { column: 'haplotype', label: 'Haplotype' },
  { column: 'direct_repeats', label: 'Direct repeats (DR)' },
  { column: 'terminal_inverted_repeats', label: 'Terminal inverted repeats (TIR)' },
];

const cell = (value: string | undefined): string | null => {
  const text = (value ?? '').trim();
  return text === '' || text === NOT_RECORDED_CELL ? null : text;
};

const withUnit = (value: string, unit: string | undefined): string => {
  if (unit === undefined) return value;
  const n = Number(value);
  return Number.isFinite(n) && Number.isInteger(n) ? `${n.toLocaleString('en-US')} ${unit}` : `${value} ${unit}`;
};

/**
 * The element rows of a Starship summary: one per data row, with the fields that hold a value. A text with no header or no row, or one whose rows hold none of the
 * columns above, is `[]` (the tab then draws no element block).
 */
export function elementRows(tsv: string): ElementView[] {
  const lines = tsv.split(/\r?\n/).filter((line) => line !== '');
  if (lines.length < 2) return [];
  const header = lines[0].split('\t');
  const at = (name: string): number => header.indexOf(name);
  return lines
    .slice(1)
    .map((line) => {
      const cells = line.split('\t');
      const fields: ElementField[] = [];
      for (const { column, label, unit } of ELEMENT_COLUMNS) {
        const index = at(column);
        const value = index < 0 ? null : cell(cells[index]);
        if (value !== null) fields.push({ column, label, value: withUnit(value, unit) });
      }
      return { sample: cell(cells[at('sample')]) ?? '', fields };
    })
    .filter((row) => row.fields.length > 0);
}
