export const ROLE_COLORS: Record<string, { bg: string; border: string; text: string; label: string }> = {
  core: {
    bg: '#6366f1', // Indigo
    border: '#4338ca',
    text: '#ffffff',
    label: 'Core Biosynthetic',
  },
  biosynthetic: {
    bg: '#6366f1',
    border: '#4338ca',
    text: '#ffffff',
    label: 'Core Biosynthetic',
  },
  tailoring: {
    bg: '#06b6d4', // Cyan
    border: '#0e7490',
    text: '#ffffff',
    label: 'Additional / Tailoring',
  },
  transport: {
    bg: '#f59e0b', // Amber
    border: '#b45309',
    text: '#ffffff',
    label: 'Transport / Efflux',
  },
  regulator: {
    bg: '#10b981', // Emerald
    border: '#047857',
    text: '#ffffff',
    label: 'Regulator / TF',
  },
  resistance: {
    bg: '#ec4899', // Pink
    border: '#be185d',
    text: '#ffffff',
    label: 'Resistance',
  },
  other: {
    bg: '#64748b', // Slate
    border: '#475569',
    text: '#ffffff',
    label: 'Unknown',
  },
};

export function getGeneRoleColor(gene: { function?: string | null; is_core?: boolean; product?: string | null }): {
  bg: string;
  border: string;
  text: string;
  label: string;
} {
  if (gene.is_core) return ROLE_COLORS.core;
  const fn = (gene.function || '').toLowerCase();
  const prod = (gene.product || '').toLowerCase();

  if (fn.includes('core') || fn.includes('synthase') || fn.includes('synthetase')) return ROLE_COLORS.core;
  if (fn.includes('tailor') || prod.includes('p450') || prod.includes('methyl') || prod.includes('oxygenase')) return ROLE_COLORS.tailoring;
  if (fn.includes('transp') || fn.includes('efflux') || prod.includes('mfs') || prod.includes('abc')) return ROLE_COLORS.transport;
  if (fn.includes('reg') || prod.includes('transcription') || prod.includes('zinc') || prod.includes('tf')) return ROLE_COLORS.regulator;
  if (fn.includes('resist')) return ROLE_COLORS.resistance;
  if (fn.includes('bio')) return ROLE_COLORS.tailoring;

  return ROLE_COLORS.other;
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

export const TOOL_COLORS: Record<string, string> = {
  antiSMASH: '#3b82f6',
  antiSMASH_8: '#3b82f6',
  antismash: '#3b82f6',
  CoreFinder: '#8b5cf6',
  corefinder: '#8b5cf6',
  'f-BGM': '#06b6d4',
  fbgm: '#06b6d4',
  'funsuite-pfamwin': '#10b981',
  toucan: '#10b981',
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

export function formatToolDisplayName(tool: string): string {
  if (!tool) return '';
  const lower = tool.toLowerCase().trim();
  if (lower.startsWith('antismash')) return 'antiSMASH';
  if (lower === 'corefinder') return 'CoreFinder';
  if (lower === 'fbgm' || lower === 'f-bgm') return 'f-BGM';
  if (lower === 'toucan' || lower === 'funsuite-pfamwin') return 'funsuite-pfamwin';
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
