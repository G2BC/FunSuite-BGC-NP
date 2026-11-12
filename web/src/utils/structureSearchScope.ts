/**
 * The scope of the structure search (T287 split (b), the user's decision of 2026-11-12): which proteins BGC Annotate's opt-in `structure_search` annotator covers. The values and their order
 * are `SCOPES` of `src/funsuite_bgc_np/bgc_annotate/structure_search.py` (`funsuite bgc-annotate --structure-search-scope`, `structure_search_scope` of the job JSON,
 * `metadata.parameters.bgc_annotate.structure_search.scope`); `structureSearchScope.test.mjs` keeps the two equal. `all` is the default, and the launcher sends the scope only when the
 * person picks `dark`.
 */

export type StructureSearchScope = 'all' | 'dark';

/** The two values, the default first. */
export const STRUCTURE_SEARCH_SCOPES: readonly StructureSearchScope[] = ['all', 'dark'];

/** What the launcher starts at and what the Defaults button and a replaced genome return to. */
export const DEFAULT_STRUCTURE_SEARCH_SCOPE: StructureSearchScope = 'all';

/** The words of each value in the launcher's list. */
export const STRUCTURE_SEARCH_SCOPE_WORDS: Readonly<Record<StructureSearchScope, string>> = {
  all: 'Every protein of 100 residues or more (default)',
  dark: 'Only proteins the InterProScan rows leave unnamed',
};
