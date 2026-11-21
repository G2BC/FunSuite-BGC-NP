/**
 * Text drawn on a coloured chip, bar or arrow (the class, role and tool colours below are fills, not text colours).
 * The two ink colours are white and Tailwind slate-950; `readableTextColor` returns whichever has the higher WCAG 2.x
 * contrast ratio against the fill, so a label is never lower than the better of the two (4.5:1 for every colour in this
 * file, which `frontendGuidelines.test.mjs` checks). The chip keeps its hue: only the ink changes.
 */
export const INK_LIGHT = '#ffffff';
export const INK_DARK = '#020617';

function channels(hex: string): [number, number, number] {
  const h = hex.replace('#', '');
  return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16)) as [number, number, number];
}

function relativeLuminance([r, g, b]: [number, number, number]): number {
  const lin = (v: number) => {
    const c = v / 255;
    return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
  };
  return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
}

/** WCAG 2.x contrast ratio of two opaque `#rrggbb` colours. */
export function contrastRatio(a: string, b: string): number {
  const la = relativeLuminance(channels(a));
  const lb = relativeLuminance(channels(b));
  return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
}

function blend(fill: string, alpha: number, surface: string): [number, number, number] {
  const f = channels(fill);
  const s = channels(surface);
  return [0, 1, 2].map((i) => f[i] * alpha + s[i] * (1 - alpha)) as [number, number, number];
}

/** Tailwind fill classes for the two inks (literal strings, so the class scanner of the build sees them). */
export const INK_FILL_CLASS: Record<string, string> = { [INK_LIGHT]: 'fill-white', [INK_DARK]: 'fill-slate-950' };
export const DARK_INK_FILL_CLASS: Record<string, string> = { [INK_LIGHT]: 'dark:fill-white', [INK_DARK]: 'dark:fill-slate-950' };

/**
 * The ink (white or slate-950) for text on `background`. A fill drawn at `alpha` over `surfaces` (the page behind it
 * in each theme: pass both) is judged on its worst blend, so the ink holds in light and dark mode alike.
 */
export function readableTextColor(
  background: string,
  options: { alpha?: number; surfaces?: string[] } = {},
): string {
  const alpha = options.alpha ?? 1;
  const surfaces = options.surfaces ?? ['#ffffff'];
  const worst = (ink: string) =>
    Math.min(
      ...surfaces.map((surface) => {
        const bg = blend(background, alpha, surface);
        const inkLum = relativeLuminance(channels(ink));
        const bgLum = relativeLuminance(bg);
        return (Math.max(inkLum, bgLum) + 0.05) / (Math.min(inkLum, bgLum) + 0.05);
      }),
    );
  return worst(INK_LIGHT) >= worst(INK_DARK) ? INK_LIGHT : INK_DARK;
}

export const ROLE_COLORS: Record<string, { bg: string; border: string; text: string; label: string }> = {
  core: {
    bg: '#6366f1', // Indigo
    border: '#4338ca',
    text: readableTextColor('#6366f1'),
    label: 'Core Biosynthetic',
  },
  biosynthetic: {
    bg: '#6366f1',
    border: '#4338ca',
    text: readableTextColor('#6366f1'),
    label: 'Core Biosynthetic',
  },
  tailoring: {
    bg: '#06b6d4', // Cyan
    border: '#0e7490',
    text: readableTextColor('#06b6d4'),
    label: 'Additional / Tailoring',
  },
  transport: {
    bg: '#f59e0b', // Amber
    border: '#b45309',
    text: readableTextColor('#f59e0b'),
    label: 'Transport / Efflux',
  },
  regulator: {
    bg: '#10b981', // Emerald
    border: '#047857',
    text: readableTextColor('#10b981'),
    label: 'Regulator / TF',
  },
  resistance: {
    bg: '#ec4899', // Pink
    border: '#be185d',
    text: readableTextColor('#ec4899'),
    label: 'Resistance',
  },
  other: {
    bg: '#64748b', // Slate
    border: '#475569',
    text: readableTextColor('#64748b'),
    label: 'Unknown',
  },
};

/**
 * The BGC Mining role of each gene kind the consolidation records in `GeneFeature.function` (T353): antiSMASH's own vocabulary
 * (`GeneFunction` of antiSMASH 8: the `gene_kind` of its region GenBank), which CoreFinder's labels share. The merger writes
 * `biosynthetic` with `is_core`, `biosynthetic-additional`, `transport`, `regulatory` or `other` (`consolidation/merger.py`); every
 * value on the host's reports is one of these five. `resistance` is antiSMASH's sixth kind, which the merger does not carry today.
 * A value outside the vocabulary is no role (`other`, "Unknown"), never a guess.
 */
export const BGC_MINING_ROLE_BY_GENE_KIND: ReadonlyMap<string, string> = new Map([
  ['biosynthetic', 'core'],
  ['biosynthetic-additional', 'tailoring'],
  ['transport', 'transport'],
  ['regulatory', 'regulator'],
  ['resistance', 'resistance'],
  ['other', 'other'],
]);

/**
 * A gene's BGC Mining role (T353, decisions 34 and 38): what the BGC Mining tools record about it and nothing else. A core gene of
 * any BGC Mining tool (`is_core`) is Core Biosynthetic; otherwise the gene kind the consolidation recorded (`function`) gives the
 * role, through `BGC_MINING_ROLE_BY_GENE_KIND`. The input file's `product` and `gene` labels are identity, shown as given and never
 * read here: until T353 the letters "p450", "methyl", "oxygenase", "mfs", "abc", "transcription", "zinc" or "tf" anywhere in the
 * product made a gene Tailoring, Transport or Regulator, so its role depended on how the submitter named it.
 *
 * No view calls it (T371): the role a view shows is `utils/geneColour.ts` `geneRole`, BGC Annotate's role where it has a summary of
 * the gene and this one otherwise, each named with its source.
 */
export function getGeneRoleColor(gene: { function?: string | null; is_core?: boolean }): {
  bg: string;
  border: string;
  text: string;
  label: string;
} {
  if (gene.is_core) return ROLE_COLORS.core;
  return ROLE_COLORS[BGC_MINING_ROLE_BY_GENE_KIND.get(gene.function ?? '') ?? 'other'];
}

export const CLASS_COLORS: Record<string, string> = {
  PKS: '#6366f1',
  NRPS: '#8b5cf6',
  'Hybrid PKS-NRPS': '#ec4899',
  Terpene: '#10b981',
  RiPP: '#06b6d4',
  Isocyanide: '#f59e0b',
  Saccharide: '#14b8a6',
  Alkaloid: '#eab308',
  Other: '#64748b',
};

/** The swatch of a consensus class (the cluster table's class cell, T806): the palette's colour, or the neutral `Other` one for a class the palette does not hold. */
export const classSwatchColour = (word: string): string => (Object.prototype.hasOwnProperty.call(CLASS_COLORS, word) ? CLASS_COLORS[word] : CLASS_COLORS.Other);

export const TOOL_COLORS: Record<string, string> = {
  antiSMASH: '#3b82f6',
  antiSMASH_8: '#3b82f6',
  antismash: '#3b82f6',
  CoreFinder: '#8b5cf6',
  corefinder: '#8b5cf6',
  'f-BGM': '#06b6d4',
  fbgm: '#06b6d4',
  FunBGCeX: '#f59e0b',
  funbgcex: '#f59e0b',
  SMIPS: '#ec4899',
  smips: '#ec4899',
  CASSIS: '#f43f5e',
  cassis: '#f43f5e',
  ICSBGC: '#eab308',
  icsbgc: '#eab308',
  starfish: '#e11d48',
};

/**
 * The fill of each BGC Annotate role (T281; the 20 roles of `annotation_vocab.yaml`: decision 38's thirteen and, since T826, signaling, nonself recognition, meiotic drive, virulence, stress resistance, DNA and chromatin, other
 * cellular), for the role chips of the BGC Annotate tab and the gene table and for the track and the maps when they colour genes by BGC Annotate's role. A chip always carries the role's words too
 * (`utils/annotationRecord.ts` `ROLE_WORDS`): the colour is never the only cue, and a gene of unknown role is drawn as an outline.
 * `border` is the darker tone of the hue (the arrow's outline, 5:1 or more on white) and `text` the ink `readableTextColor` gives (4.5:1 on every fill); a fill holds 3:1 on the lightest dark surface (dark-800).
 * Every two fills differ by at least 16 in CIEDE2000, so no two roles are told apart by a hair of colour (T827; `roleColours.test.mjs` computes it for every pair of the twenty, and the palette's
 * nearest pair is 16.3). Where a role has a BGC Mining twin it keeps that hue (scaffold indigo, tailoring cyan, transport amber, regulation emerald, resistance pink, unknown slate), and
 * seven fills are the Tailwind 500s they always were (transport, regulation, resistance, virulence, starship machinery, housekeeping, unknown conserved); the others moved along their own hue by lightness or
 * chroma, and the five that sat close to another role (T826's signaling, meiotic drive, stress resistance, DNA and chromatin, other cellular) took their own: signaling a vermilion, meiotic drive a mustard,
 * stress resistance a deep green, DNA and chromatin a petrol blue, other cellular a tan (not a second grey). The starfish captain's gene keeps the purple of the track's captain markers.
 */
const annotationRole = (bg: string, border: string) => ({ bg, border, text: readableTextColor(bg) });
export const ANNOTATION_ROLE_COLORS: Record<string, { bg: string; border: string; text: string }> = {
  scaffold_biosynthesis: annotationRole('#4b69ed', '#1248bf'), // indigo-blue
  tailoring: annotationRole('#06b7d8', '#007997'), // cyan
  precursor_biosynthesis: annotationRole('#997bbd', '#735995'), // lilac
  activation_processing: annotationRole('#159993', '#00746f'), // teal
  transport: annotationRole('#f59e0b', '#b45309'), // amber
  regulation: annotationRole('#10b981', '#047857'), // emerald
  resistance_immunity: annotationRole('#ec4899', '#be185d'), // pink
  other_enzymatic: annotationRole('#1e93f6', '#006fc9'), // azure
  signaling: annotationRole('#f37224', '#bd4b00'), // vermilion
  nonself_recognition: annotationRole('#ed5aff', '#b729c9'), // magenta
  meiotic_drive: annotationRole('#e7c62a', '#826d00'), // mustard
  virulence: annotationRole('#dc2626', '#991b1b'), // red
  stress_resistance: annotationRole('#249c0c', '#007600'), // deep green
  dna_chromatin: annotationRole('#0f7596', '#005270'), // petrol blue
  other_cellular: annotationRole('#ae906f', '#856a4c'), // tan
  starship_machinery: annotationRole('#9333ea', '#6b21a8'), // purple, as the captain markers
  te_derived: annotationRole('#f66c72', '#be414b'), // coral
  housekeeping_likely: annotationRole('#84cc16', '#4d7c0f'), // lime
  unknown_conserved: annotationRole('#94a3b8', '#475569'), // slate-400
  unknown: annotationRole('#6c7281', '#4b505d'), // grey-blue, drawn as an outline wherever it can be
};

/** The fill of a role the palette does not hold (a newer vocabulary): neutral, as the role's words say what it is. */
export const ANNOTATION_ROLE_FALLBACK = annotationRole('#64748b', '#334155');

export function formatToolDisplayName(tool: string): string {
  if (!tool) return '';
  const lower = tool.toLowerCase().trim();
  if (lower.startsWith('antismash')) return 'antiSMASH';
  if (lower === 'corefinder') return 'CoreFinder';
  if (lower === 'fbgm' || lower === 'f-bgm') return 'f-BGM';
  if (lower === 'funbgcex') return 'FunBGCeX';
  if (lower === 'smips') return 'SMIPS';
  if (lower === 'cassis') return 'CASSIS';
  if (lower === 'icsbgc') return 'ICSBGC';
  if (lower === 'starfish') return 'starfish';
  return tool;
}
