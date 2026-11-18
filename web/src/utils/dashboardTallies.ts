/**
 * The counting helpers the sections of a dashboard share (T800; the `d.tally`, `grouped` and `coding` of `docs/redesign/tools/build_sections.py`). A dashboard counts records and plots the counts:
 * the web computes no statistic, and a count is a tally of what the dataset holds, nothing inferred. Each helper takes the records and a function that reads ONE field of one record (the
 * dashboard reads that field through the module that owns it: `utils/annotationRecord.ts` for a gene's role, level and class), so this module knows no field and no record's shape.
 *
 *  - `tally`, `tallyBy`: the records by one reading, the commonest first, ties in alphabetical order, a record with no value (null, undefined, blank) in none of them;
 *  - `countMissing`: the records that have none, said apart: a gene with no recorded value is "not recorded", never counted as a value;
 *  - `crossTally`: the records by two readings, with the total of each row and each column;
 *  - `where`: the records whose reading is one of the values (the genes of a role);
 *  - `basesCoveredOnce`: the bases under a set of spans, each base once (genes overlap), 1-based inclusive like every coordinate of the app;
 *  - `takeTop`: the first entries of a tally and how many there were, for a unit line that says "the 7 most frequent of 31".
 *
 * Pure: no React, so a test loads it directly and compares it with the counts the final output already holds (`genome_summary.tsv`, `starship_summary.tsv`).
 */

export type Counted<K> = ReadonlyArray<readonly [K, number]>;

const isValue = (value: unknown): boolean => value !== null && value !== undefined && !(typeof value === 'string' && value.trim() === '');

const byCountThenName = <K extends string | number>(a: readonly [K, number], b: readonly [K, number]): number => {
  if (b[1] !== a[1]) return b[1] - a[1];
  const x = String(a[0]);
  const y = String(b[0]);
  return x < y ? -1 : x > y ? 1 : 0;
};

/** The values counted: [value, how many], the commonest first, ties in the order of their names. A null, undefined or blank value is left out. */
export function tally<K extends string | number>(values: Iterable<K | null | undefined>): [K, number][] {
  const counts = new Map<K, number>();
  for (const value of values) {
    if (!isValue(value)) continue;
    counts.set(value as K, (counts.get(value as K) ?? 0) + 1);
  }
  return [...counts.entries()].sort(byCountThenName);
}

/** The records counted by one reading of each. */
export function tallyBy<T, K extends string | number>(items: Iterable<T>, key: (item: T) => K | null | undefined): [K, number][] {
  const values: (K | null | undefined)[] = [];
  for (const item of items) values.push(key(item));
  return tally(values);
}

/** How many records have no value for the reading: what `tallyBy` leaves out. */
export function countMissing<T>(items: Iterable<T>, key: (item: T) => unknown): number {
  let missing = 0;
  for (const item of items) if (!isValue(key(item))) missing += 1;
  return missing;
}

/** The records whose reading is one of `values` (for a role, the genes of that role), in their order. */
export function where<T, K extends string | number>(items: readonly T[], key: (item: T) => K | null | undefined, ...values: readonly K[]): T[] {
  const wanted = new Set<K>(values);
  return items.filter((item) => {
    const value = key(item);
    return value !== null && value !== undefined && wanted.has(value);
  });
}

export interface CrossTally<R, C> {
  /** The values of the first reading, the commonest first unless an order was given. */
  readonly rows: readonly R[];
  readonly cols: readonly C[];
  /** The records with this row and this column; 0 where there are none. */
  count(row: R, col: C): number;
  rowTotal(row: R): number;
  colTotal(col: C): number;
  /** The records that have a value for both readings. */
  readonly total: number;
  /** The records that lack one of the two: they are in no cell, and are said apart. */
  readonly missing: number;
}

/**
 * The records by two readings: the cell of a row and a column is how many records have both values. A record that lacks either reading is in no cell (`missing`), so every row total
 * and column total is a count of records that have both. `rowOrder` and `colOrder` fix the order (and drop a value they do not list); by default the commonest comes first.
 */
export function crossTally<T, R extends string | number, C extends string | number>(
  items: Iterable<T>,
  row: (item: T) => R | null | undefined,
  col: (item: T) => C | null | undefined,
  order: { rows?: readonly R[]; cols?: readonly C[] } = {},
): CrossTally<R, C> {
  const cells = new Map<string, number>();
  const rowCounts = new Map<R, number>();
  const colCounts = new Map<C, number>();
  const key = (r: R, c: C): string => `${typeof r}:${String(r)}|${typeof c}:${String(c)}`;
  let total = 0;
  let missing = 0;
  for (const item of items) {
    const r = row(item);
    const c = col(item);
    if (!isValue(r) || !isValue(c)) {
      missing += 1;
      continue;
    }
    total += 1;
    cells.set(key(r as R, c as C), (cells.get(key(r as R, c as C)) ?? 0) + 1);
    rowCounts.set(r as R, (rowCounts.get(r as R) ?? 0) + 1);
    colCounts.set(c as C, (colCounts.get(c as C) ?? 0) + 1);
  }
  const sorted = <K extends string | number>(counts: Map<K, number>, given?: readonly K[]): K[] =>
    given !== undefined ? [...given] : [...counts.entries()].sort(byCountThenName).map(([value]) => value);
  return {
    rows: sorted(rowCounts, order.rows),
    cols: sorted(colCounts, order.cols),
    count: (r, c) => cells.get(key(r, c)) ?? 0,
    rowTotal: (r) => rowCounts.get(r) ?? 0,
    colTotal: (c) => colCounts.get(c) ?? 0,
    total,
    missing,
  };
}

export interface BaseSpan {
  /** 1-based, inclusive. */
  readonly start: number;
  readonly end: number;
}

/**
 * The bases under a set of spans, each counted once: two genes that overlap cover their union, not the sum of their lengths. Coordinates are 1-based and inclusive, so a span of
 * 1 to 3 covers three bases. A span that is not a pair of whole numbers with start <= end covers nothing.
 */
export function basesCoveredOnce(spans: Iterable<BaseSpan>): number {
  const valid = [...spans]
    .filter((s) => Number.isInteger(s.start) && Number.isInteger(s.end) && s.start >= 1 && s.end >= s.start)
    .sort((a, b) => a.start - b.start || a.end - b.end);
  let covered = 0;
  let reach = 0;
  for (const { start, end } of valid) {
    covered += Math.max(0, end - Math.max(start - 1, reach));
    reach = Math.max(reach, end);
  }
  return covered;
}

export interface Top<K> {
  /** The first `limit` entries. */
  readonly shown: Counted<K>;
  /** How many entries there were before the cut. */
  readonly of: number;
  /** The entries cut. */
  readonly more: number;
}

/** The first entries of a tally and how many there were, so a unit line can say what is shown of how many. */
export function takeTop<K>(entries: Counted<K>, limit: number): Top<K> {
  const n = Math.max(0, Math.floor(limit));
  return { shown: entries.slice(0, n), of: entries.length, more: Math.max(0, entries.length - n) };
}
