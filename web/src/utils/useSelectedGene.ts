import { useCallback } from 'react';
import type { GeneFeature } from '../types/bgc';
import { useViewChoices } from './useViewChoices';

/**
 * The gene whose evidence is open (T799): the address's `gene`, the locus tag, looked up in the genes the page lists. A tag that is none of them (a link made for another cluster, a typo)
 * selects nothing, and the address is left as it is. Choosing a gene, or closing its evidence, REPLACES the address (no history entry: Back leaves the page, it does not close a drawer), so
 * a copied address opens on the same gene and a reload keeps it. The track's click and the genes table's row both go through this one function.
 */
export function useSelectedGene(genes: ReadonlyArray<Pick<GeneFeature, 'locus_tag'>>): [selected: GeneFeature | null, select: (gene: Pick<GeneFeature, 'locus_tag'> | null) => void] {
  const { choice, replace } = useViewChoices();
  const tag = choice('gene');
  const selected = tag === '' ? null : ((genes.find((gene) => gene.locus_tag === tag) as GeneFeature | undefined) ?? null);
  const select = useCallback((gene: Pick<GeneFeature, 'locus_tag'> | null) => replace({ gene: gene === null ? null : gene.locus_tag }), [replace]);
  return [selected, select];
}
