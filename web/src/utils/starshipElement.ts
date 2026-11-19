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
  /** What the Starship dashboard's head and its element record read from the same row (T801); `elementRecord`. */
  record: ElementRecord;
}

/** One line of the dashboard's element record: the column, its label, the value as the file holds it and whether it is an identifier or a sequence (drawn in the monospace face, breaking anywhere). */
export interface ElementRecordRow {
  column: string;
  label: string;
  value: string;
  mono: boolean;
}

/**
 * What the Starship dashboard reads of the row (T801; the head and the `Element record` of `docs/redesign/proposal.md` section 6.4): `head` is the family, navis and haplotype
 * Starbase records, printed beside the element's id (a cell the file writes as `not recorded` is not in it); `rows` is the record below the sections, in the order of the mock-up. Each is
 * a field the file holds a value for and nothing else: no field is defaulted and none is computed.
 */
export interface ElementRecord {
  head: { column: string; label: string; value: string }[];
  rows: ElementRecordRow[];
}

/** The head: what Starbase says of the element. */
export const ELEMENT_HEAD_COLUMNS: readonly { column: string; label: string }[] = [
  { column: 'family', label: 'Family' },
  { column: 'navis', label: 'Navis' },
  { column: 'haplotype', label: 'Haplotype' },
];

/** The element record, in the order of the approved page: the three fields the app showed before, then the five of the same file that it did not. */
export const ELEMENT_RECORD_COLUMNS: readonly { column: string; label: string; mono: boolean }[] = [
  { column: 'starship_id', label: 'StarshipID', mono: true },
  { column: 'direct_repeats', label: 'Direct repeats (DR)', mono: true },
  { column: 'terminal_inverted_repeats', label: 'Terminal inverted repeats (TIR)', mono: true },
  { column: 'host_assembly', label: 'Host assembly', mono: true },
  { column: 'curation_status', label: 'Curation status', mono: false },
  { column: 'evidence', label: 'Evidence', mono: false },
  { column: 'source_dataset', label: 'Source dataset', mono: false },
  { column: 'starbase_release', label: 'Starbase release', mono: false },
];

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

/** The head and the record of one row of the file: the fields that hold a value. */
function elementRecord(header: readonly string[], cells: readonly string[]): ElementRecord {
  const value = (column: string): string | null => {
    const index = header.indexOf(column);
    return index < 0 ? null : cell(cells[index]);
  };
  return {
    head: ELEMENT_HEAD_COLUMNS.flatMap(({ column, label }) => {
      const found = value(column);
      return found === null ? [] : [{ column, label, value: found }];
    }),
    rows: ELEMENT_RECORD_COLUMNS.flatMap(({ column, label, mono }) => {
      const found = value(column);
      return found === null ? [] : [{ column, label, value: found, mono }];
    }),
  };
}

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
      return { sample: cell(cells[at('sample')]) ?? '', fields, record: elementRecord(header, cells) };
    })
    .filter((row) => row.fields.length > 0);
}
