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
 * The fill of each BGC Annotate role (T281; the 13 roles of `annotation_vocab.yaml`, decision 38), for the role chips of the
 * BGC Annotate tab and the gene table and for the track when it colours genes by BGC Annotate's role. A chip always carries the
 * role's words too (`utils/annotationRecord.ts` `ROLE_WORDS`): the colour is never the only cue. `border` is the -700 of the
 * hue (the track's arrow outline) and `text` the ink `readableTextColor` gives (4.5:1 on every fill, `frontendGuidelines.test.mjs`).
 * Where a role has a BGC Mining twin it keeps that hue (scaffold indigo, tailoring cyan, transport amber, regulation emerald,
 * resistance pink, unknown slate); the starfish captain's gene keeps the purple of the track's captain markers.
 */
const annotationRole = (bg: string, border: string) => ({ bg, border, text: readableTextColor(bg) });
export const ANNOTATION_ROLE_COLORS: Record<string, { bg: string; border: string; text: string }> = {
  scaffold_biosynthesis: annotationRole('#6366f1', '#4338ca'), // indigo
  tailoring: annotationRole('#06b6d4', '#0e7490'), // cyan
  precursor_biosynthesis: annotationRole('#8b5cf6', '#6d28d9'), // violet
  activation_processing: annotationRole('#14b8a6', '#0f766e'), // teal
  transport: annotationRole('#f59e0b', '#b45309'), // amber
  regulation: annotationRole('#10b981', '#047857'), // emerald
  resistance_immunity: annotationRole('#ec4899', '#be185d'), // pink
  other_enzymatic: annotationRole('#3b82f6', '#1d4ed8'), // blue
  starship_machinery: annotationRole('#9333ea', '#6b21a8'), // purple, as the captain markers
  te_derived: annotationRole('#f43f5e', '#be123c'), // rose
  housekeeping_likely: annotationRole('#84cc16', '#4d7c0f'), // lime
  unknown_conserved: annotationRole('#94a3b8', '#475569'), // slate-400
  unknown: annotationRole('#64748b', '#334155'), // slate-500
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

export const TIER_CONFIG: Record<
  string,
  { badgeBg: string; text: string; border: string; pillBg: string; pillText: string }
> = {
  // The evidence tiers (T443 d): the codes as recorded. Each word has its own colour pair; the word itself is always printed, so colour never carries it alone.
  multi_evidence: {
    badgeBg: 'bg-emerald-50 dark:bg-emerald-500/15',
    text: 'text-emerald-800 dark:text-emerald-300',
    border: 'border-emerald-300 dark:border-emerald-500/30',
    pillBg: 'bg-emerald-200/80 dark:bg-black/40',
    pillText: 'text-emerald-950 dark:text-emerald-200',
  },
  single_evidence: {
    badgeBg: 'bg-cyan-50 dark:bg-cyan-500/15',
    text: 'text-cyan-800 dark:text-cyan-300',
    border: 'border-cyan-300 dark:border-cyan-500/30',
    pillBg: 'bg-cyan-200/80 dark:bg-black/40',
    pillText: 'text-cyan-950 dark:text-cyan-200',
  },
  anchor_only: {
    badgeBg: 'bg-slate-100 dark:bg-slate-500/15',
    text: 'text-slate-700 dark:text-slate-300',
    border: 'border-slate-300 dark:border-slate-500/30',
    pillBg: 'bg-slate-200/80 dark:bg-black/40',
    pillText: 'text-slate-900 dark:text-slate-200',
  },
  // The tool-count words of a report written before the evidence tier: shown as recorded, in the colours they always had.
  High: {
    badgeBg: 'bg-emerald-50 dark:bg-emerald-500/15',
    text: 'text-emerald-800 dark:text-emerald-300',
    border: 'border-emerald-300 dark:border-emerald-500/30',
    pillBg: 'bg-emerald-200/80 dark:bg-black/40',
    pillText: 'text-emerald-950 dark:text-emerald-200',
  },
  Medium: {
    badgeBg: 'bg-cyan-50 dark:bg-cyan-500/15',
    text: 'text-cyan-800 dark:text-cyan-300',
    border: 'border-cyan-300 dark:border-cyan-500/30',
    pillBg: 'bg-cyan-200/80 dark:bg-black/40',
    pillText: 'text-cyan-950 dark:text-cyan-200',
  },
  Low: {
    badgeBg: 'bg-slate-100 dark:bg-slate-500/15',
    text: 'text-slate-700 dark:text-slate-300',
    border: 'border-slate-300 dark:border-slate-500/30',
    pillBg: 'bg-slate-200/80 dark:bg-black/40',
    pillText: 'text-slate-900 dark:text-slate-200',
  },
};
