import type { ConsolidatedBGC } from '../types/bgc';
import { formatToolDisplayName } from './colorScales.ts';

/**
 * The tools that ANNOTATE a BGC and never detect one (T447, T461): CoreFinder, BiG-SCAPE and the MIBiG search. The consolidation names
 * the set once (`ANNOTATOR_TOOL_KEYS` of `consolidation/models.py`) and `detectorToolsMatch` in `detectorTools.test.mjs` fails if this copy
 * differs from it. Each entry is a tool name lower-cased with everything but letters and digits dropped (`toolKey`).
 */
export const ANNOTATOR_TOOL_KEYS: readonly string[] = ['bigscape', 'corefinder', 'mibig', 'mibigblast'];

type EvidenceHolder = Pick<ConsolidatedBGC, 'tool_predictions'>;

/** `toolKey` of `models.py`: `BiG-SCAPE` is `bigscape`. */
export function toolKey(toolName: string): string {
  return String(toolName ?? '').toLowerCase().replace(/[^a-z0-9]/g, '');
}

export function isAnnotatorTool(toolName: string): boolean {
  return ANNOTATOR_TOOL_KEYS.includes(toolKey(toolName));
}

/** Every tool with evidence on the BGC, annotators included, by display name: the rows of Track 3, which keeps the annotators visible. */
export function evidenceToolNames(bgc: EvidenceHolder): string[] {
  return Array.from(new Set((bgc.tool_predictions ?? []).map((t) => formatToolDisplayName(t.tool_name))));
}

/** The tools that PREDICTED the BGC, by display name: `evidenceToolNames` without the annotators. The one place a web count of tools comes from. */
export function detectorToolNames(bgc: EvidenceHolder): string[] {
  return Array.from(
    new Set((bgc.tool_predictions ?? []).filter((t) => !isAnnotatorTool(t.tool_name)).map((t) => formatToolDisplayName(t.tool_name)))
  );
}
