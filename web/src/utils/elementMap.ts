/**
 * The geometry of the Starship dashboard's element map (T801; the function `element_map` of `docs/redesign/tools/build_dashboards.py`, `docs/redesign/proposal.md` section 6.4): the whole
 * element on one ruler, every gene an arrow in its direction, the captain and every Starship component flagged above its gene with its family and a mark for its state, a detected cluster
 * bracketed under its genes. Grown from the track of BGC Mining's step page (`utils/sequenceTrack.ts`), which draws one zoomable strip in pixels; this map is drawn in PERCENTAGES of the
 * row, so it follows the width of the page and never scrolls at rest, and an element longer than `MAP_ROW_BP` is drawn in several rows, all at one scale.
 *
 * Pure: the records come in as plain values (`utils/starshipDashboard.ts` reads them from the dataset), the shapes and boxes go out, and `elementMap.test.mjs` runs it without a browser over the
 * real genes of two Starships. Nothing is invented: a gene is where the record puts it (1-based inclusive), a flag is a record's component, a bracket a detected cluster. The labels' lanes are
 * `utils/flagLayout.ts`'s, laid out for the map at a 1280 px window.
 */
import { FLAG_CHAR_PX, FLAG_EXTRA_PX, LANE_PX, MAP_NOMINAL_PX, flagWidth, placeFlags } from './flagLayout.ts';

/** An element longer than this many bases is drawn in several rows, all at one scale (the longest of the 368 Starships, 697,938 bp, takes three). */
export const MAP_ROW_BP = 250_000;

/** The height of the strip of genes, in the units of its view box (`0 0 1000 32`). */
export const TRACK_HEIGHT = 32;
const SCAFFOLD_BAND: readonly [number, number] = [2, 30];
const PLAIN_BAND: readonly [number, number] = [7, 25];
/** The longest an arrow's head is, in view-box units. */
const HEAD_MAX = 6;
/** The narrowest a gene is drawn, in view-box units: a gene is never lost to a hair. */
const MIN_GENE_UNITS = 1.2;

const TICK_STEPS_BP = [1000, 2000, 5000, 10_000, 20_000, 25_000, 50_000, 100_000];
/** The distance between the ticks of a row's ruler: the least round step that gives 12 ticks or fewer. */
export function mapTickStep(spanBp: number): number {
  return TICK_STEPS_BP.find((step) => spanBp / step <= 12) ?? 200_000;
}

/** The names of starfish's six families on a flag. */
export const FLAG_FAMILY_WORDS: Readonly<Record<string, string>> = { tyr: 'YR', duf3723: 'DUF3723', fre: 'FRE', myb: 'Myb', nlr: 'NLR', plp: 'PLP' };

export interface MapGene {
  locusTag: string;
  start: number;
  end: number;
  strand: number | null;
  /** The role as BGC Annotate records it; `null` where it has none. */
  role: string | null;
  roleWord: string;
  productName: string | null;
}

export interface MapComponent {
  family: string;
  state: string;
  stateWord: string;
  locusTag: string | null;
  start: number;
  end: number;
  /** `called` for a YR locus that starfish called a captain. */
  captainCall: string | null;
  captainFamily: string | null;
}

export interface MapCluster {
  id: string;
  classWord: string;
  /** The id as a person reads it within one sample (`BGC_003`). */
  shortId: string;
  start: number;
  end: number;
}

export interface MapInput {
  length: number;
  genes: readonly MapGene[];
  components: readonly MapComponent[];
  clusters: readonly MapCluster[];
  /** What a called YR locus is named: `Captain` on a Starship sequence. */
  captainWord: string;
  /** The width the labels are laid out for. */
  nominalPx?: number;
}

export interface MapTick {
  /** Percent of the row. */
  left: number;
  label: string;
  side: 'start' | 'end' | 'middle';
}

export interface MapGeneShape {
  locusTag: string;
  /** `x,y` pairs in the view box `0 0 1000 32`. */
  points: string;
  role: string | null;
  /** A gene with no role recorded or of unknown role is an outline; scaffold biosynthesis is taller. */
  outline: boolean;
  tall: boolean;
  title: string;
}

export interface MapFlag {
  key: string;
  left: number;
  lane: number;
  leftOfStem: boolean;
  name: string;
  family: string;
  state: string;
  stateWord: string;
  captain: boolean;
  locusTag: string | null;
  title: string;
}

export interface MapBracket {
  clusterId: string;
  left: number;
  width: number;
  /** The label hangs from the right end (the bracket starts past 60 % of the row). */
  right: boolean;
  /** The row where the bracket starts carries the words. */
  label: { classWord: string; shortId: string } | null;
  name: string;
}

export interface MapRow {
  from: number;
  to: number;
  ticks: MapTick[];
  genes: MapGeneShape[];
  flags: MapFlag[];
  lanes: number;
  brackets: MapBracket[];
  /** `1 to 93,334 bp`: the row's accessible name. */
  words: string;
}

export interface ElementMap {
  rows: MapRow[];
  length: number;
}

const n0 = (n: number): string => n.toLocaleString('en-US');

/** The name on a flag: a called YR locus is the captain of its family, any other locus is its family's short name. */
export function flagName(component: Pick<MapComponent, 'family' | 'captainCall' | 'captainFamily'>, captainWord: string): { name: string; captain: boolean } {
  if (component.family === 'tyr' && component.captainCall === 'called') return { name: `${captainWord} ${component.captainFamily ?? 'no family hit'}`, captain: true };
  return { name: FLAG_FAMILY_WORDS[component.family] ?? component.family, captain: false };
}

/** The outline of one gene in the row `from` to `to`: an arrow in its direction when the arrowhead lies in the row, a plain box where the gene runs past the row's end or has no known strand. */
function geneShape(gene: MapGene, from: number, to: number, span: number): MapGeneShape {
  const x1 = Math.max(0, ((gene.start - from) / span) * 1000);
  const x2 = Math.max(Math.min(1000, ((gene.end - from) / span) * 1000), x1 + MIN_GENE_UNITS);
  const head = Math.min(HEAD_MAX, (x2 - x1) / 2);
  const tall = gene.role === 'scaffold_biosynthesis';
  const [top, bottom] = tall ? SCAFFOLD_BAND : PLAIN_BAND;
  const middle = (top + bottom) / 2;
  const f = (x: number): string => x.toFixed(1);
  let points: string;
  if (gene.strand === 1 && gene.end <= to) points = `${f(x1)},${top} ${f(x2 - head)},${top} ${f(x2)},${f(middle)} ${f(x2 - head)},${bottom} ${f(x1)},${bottom}`;
  else if (gene.strand === -1 && gene.start >= from) points = `${f(x2)},${top} ${f(x1 + head)},${top} ${f(x1)},${f(middle)} ${f(x1 + head)},${bottom} ${f(x2)},${bottom}`;
  else points = `${f(x1)},${top} ${f(x2)},${top} ${f(x2)},${bottom} ${f(x1)},${bottom}`;
  return {
    locusTag: gene.locusTag,
    points,
    role: gene.role,
    outline: gene.role === null || gene.role === 'unknown',
    tall,
    title: `${gene.locusTag}: ${gene.productName ?? 'no product recorded'} (${gene.role === null ? 'no role recorded' : gene.roleWord})`,
  };
}

/** The map of the element: the rows, each with its ruler, genes, flags and brackets. A length that is not a positive whole number gives no row. */
export function buildElementMap(input: MapInput): ElementMap {
  const length = input.length;
  if (!Number.isInteger(length) || length < 1) return { rows: [], length: 0 };
  const nominal = input.nominalPx ?? MAP_NOMINAL_PX;
  const count = Math.max(1, Math.ceil(length / MAP_ROW_BP));
  const span = length / count;
  const step = mapTickStep(span);
  const rows: MapRow[] = [];
  for (let r = 0; r < count; r += 1) {
    const from = r * span;
    const to = (r + 1) * span;
    const pct = (position: number): number => ((position - from) / span) * 100;
    // the components whose locus' midpoint lies in this row; the last row takes any beyond its end
    const here = input.components.filter((c) => {
      const mid = (c.start + c.end) / 2;
      return (mid >= from && mid < to) || (r === count - 1 && mid >= to);
    });
    const named = here.map((c) => flagName(c, input.captainWord));
    const placement = placeFlags(
      here.map((c, i) => ({ x: (pct((c.start + c.end) / 2) / 100) * nominal, width: flagWidth(named[i].name) })),
      nominal,
    );
    const flags: MapFlag[] = here
      .map((c, i): MapFlag => {
        const stateWord = c.stateWord.toLowerCase();
        return {
          key: `${c.family}:${c.locusTag ?? `${c.start}-${c.end}`}`,
          left: pct((c.start + c.end) / 2),
          lane: placement.spots[i].lane,
          leftOfStem: placement.spots[i].leftOfStem,
          name: named[i].name,
          family: c.family,
          state: c.state,
          stateWord,
          captain: named[i].captain,
          locusTag: c.locusTag,
          title: `${named[i].name}, ${stateWord}`,
        };
      })
      .sort((a, b) => a.left - b.left);
    const ticks: MapTick[] = [];
    for (let position = Math.ceil(from / step) * step; position <= to + 1; position += step) {
      const left = pct(position);
      if (left >= 0 && left <= 100) ticks.push({ left, label: position === 0 ? '0' : `${Number((position / 1000).toPrecision(6))} kb`, side: left > 96 ? 'end' : left < 1 ? 'start' : 'middle' });
    }
    const genes = input.genes.filter((g) => !(g.end < from || g.start > to)).map((g) => geneShape(g, from, to, span));
    const brackets: MapBracket[] = input.clusters
      .filter((c) => !(c.end < from || c.start > to))
      .map((c): MapBracket => {
        const x1 = Math.max(0, pct(c.start));
        const x2 = Math.min(100, pct(c.end));
        return {
          clusterId: c.id,
          left: x1,
          width: x2 - x1,
          right: x1 > 60,
          label: c.start >= from ? { classWord: c.classWord, shortId: c.shortId } : null,
          name: `Cluster ${c.id}, ${c.classWord}, ${n0(c.start)} to ${n0(c.end)}`,
        };
      });
    rows.push({ from, to, ticks, genes, flags, lanes: placement.lanes, brackets, words: `${n0(Math.round(from) + (r > 0 ? 1 : 0))} to ${n0(Math.round(to))} bp` });
  }
  return { rows, length };
}

/** The height of a row's strip of flags, in px: its lanes and the stem foot. */
export const flagsHeight = (lanes: number): number => lanes * LANE_PX + 6;

export { FLAG_CHAR_PX, FLAG_EXTRA_PX, LANE_PX };
