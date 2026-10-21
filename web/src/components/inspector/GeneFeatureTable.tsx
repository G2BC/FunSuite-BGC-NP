import React, { useRef, useState } from 'react';
import { Table, Search, Dna, ClipboardList } from 'lucide-react';
import { ConsolidatedBGC, GeneFeature } from '../../types/bgc';
import { getGeneRoleColor } from '../../utils/colorScales';
import { strandClause, strandMark } from '../../utils/geneStrand';
import { NO_PRODUCT_RECORDED } from '../../utils/geneProduct';
import { useHeightVariable } from '../../utils/useHeightVariable';
import { bgcAnnotation, geneAnnotation } from '../../utils/annotationRecord';
import { AnnotationRoleChip, EvidenceLevelBadge } from '../annotation/AnnotationBadges';

/**
 * What the table holds, said once above it (decision 34, T261, T281, T353): a gene's identity is the input file's and is never read
 * for a role; its BGC Mining role is what the BGC Mining tools record (`utils/colorScales.ts` `getGeneRoleColor`: `is_core`, then
 * the gene kind in `function`), its BGC Annotate role and level the pipeline's own annotation, and the input file's functional
 * annotations (Pfam, InterPro, KEGG, GO, EC ...) are not read.
 */
export const GENE_IDENTITY_NOTE =
  'Locus tag, name, product, coordinates and strand as the input file gives them, never read for a role. The BGC Mining role is what the BGC Mining tools record: Core Biosynthetic for a core gene of any of them, else the gene kind antiSMASH or CoreFinder gives it (tailoring, transport, regulatory), else Unknown. The BGC Annotate role and level come from BGC Annotate, the pipeline\'s own annotation. No functional annotation is read from the input file.';

interface GeneFeatureTableProps {
  bgc: ConsolidatedBGC;
  selectedGene: GeneFeature | null;
  onSelectGene: (gene: GeneFeature) => void;
  /** Opens the BGC Annotate tab on this gene's evidence (T281). */
  onShowAnnotation: (gene: GeneFeature) => void;
}

export const GeneFeatureTable: React.FC<GeneFeatureTableProps> = ({
  bgc,
  selectedGene,
  onSelectGene,
  onShowAnnotation,
}) => {
  const [searchTerm, setSearchTerm] = useState('');
  const genes = bgc.genes || [];
  // The header row sticks to the top of the table's own scroller and would cover the row that takes the keyboard focus
  // when Shift+Tab walks up the table: the scroller's `scroll-padding-top` is that row's measured height (T170).
  const scrollerRef = useRef<HTMLDivElement>(null);
  const theadRef = useRef<HTMLTableSectionElement>(null);
  useHeightVariable(theadRef, '--thead-height', scrollerRef);
  // T281: BGC Annotate's role and level of each gene, or one sentence above the table saying why there is none
  const annotation = bgcAnnotation(bgc);
  const selectedAnnotation = selectedGene ? geneAnnotation(selectedGene, bgc) : null;

  // A gene is what the input file names it (decision 34, T261): its locus tag, gene name and product. FunSuite reads no
  // functional annotation from the input file, so there is none to search or show here.
  const filteredGenes = genes.filter((g) => {
    const term = searchTerm.toLowerCase();
    return (
      g.locus_tag.toLowerCase().includes(term) ||
      (g.gene_name && g.gene_name.toLowerCase().includes(term)) ||
      (g.product && g.product.toLowerCase().includes(term))
    );
  });

  return (
    <div className="space-y-4">
      {/* Main Table Container */}
      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-dark-900/80 p-5 shadow-sm dark:shadow-lg backdrop-blur-sm space-y-4">
        {/* The note and the search field share a row from 1024 px only, the field at its 18 rem (T353): beside a note this long
            the field shrank to 77-166 px from 640 to 1280 px (base), 107 px at 1280 px with the T353 note */}
        <div className="flex flex-col lg:flex-row items-start lg:items-center justify-between gap-3">
          <div className="min-w-0 space-y-1">
            <div className="flex items-center gap-2">
              <Table className="w-4 h-4 shrink-0 text-cyan-600 dark:text-cyan-400" />
              <h4 className="min-w-0 text-sm font-semibold text-slate-900 dark:text-slate-100">
                Consolidated Gene Catalog
              </h4>
              <span className="shrink-0 whitespace-nowrap text-xs px-2 py-0.5 rounded-full bg-cyan-500/10 text-cyan-700 dark:text-cyan-300 font-mono font-medium">
                {filteredGenes.length} gene{filteredGenes.length === 1 ? '' : 's'}
              </span>
            </div>
            <p data-testid="gene-identity-note" className="text-xs text-slate-600 dark:text-slate-400">
              {GENE_IDENTITY_NOTE}
            </p>
            {annotation.state !== 'annotated' && (
              <p data-testid="gene-annotation-note" className="text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
                BGC Annotate role and level: not computed. {annotation.note}
              </p>
            )}
          </div>

          {/* Search bar */}
          <div className="relative w-full lg:w-72 lg:shrink-0">
            <Search className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" aria-hidden="true" />
            <input
              type="text"
              placeholder="Search locus tag, gene name, product..."
              aria-label="Search locus tag, gene name, product"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="w-full pl-9 pr-3 py-1.5 rounded-lg bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-800 text-xs text-slate-900 dark:text-slate-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus:border-cyan-700 dark:focus:border-cyan-400 placeholder-slate-400"
            />
          </div>
        </div>

        <div ref={scrollerRef} className="overflow-x-auto max-h-96 overflow-y-auto scroll-pt-[calc(var(--thead-height,0px)_+_0.5rem)]">
          <table className="w-full text-left text-xs sm:text-sm">
            <thead ref={theadRef} className="sticky top-0 bg-slate-50 dark:bg-dark-950 border-b border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-400 font-semibold uppercase tracking-wider text-xs z-10">
              <tr>
                <th scope="col" className="py-3 pl-2">Locus Tag / Name</th>
                <th scope="col" className="py-3 pr-3">BGC Mining Role</th>
                <th scope="col" className="py-3 pr-3">BGC Annotate Role</th>
                <th scope="col" className="py-3 pr-3">Level</th>
                <th scope="col" className="py-3">Coordinates (Strand)</th>
                <th scope="col" className="py-3">Product</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 font-sans">
              {filteredGenes.map((gene) => {
                const role = getGeneRoleColor(gene);
                const isSelected = selectedGene?.locus_tag === gene.locus_tag;
                const annotated = geneAnnotation(gene, bgc);

                return (
                  <tr
                    key={gene.locus_tag}
                    role="row"
                    tabIndex={0}
                    aria-label={`Inspect gene ${gene.gene_name || gene.locus_tag}, ${gene.product || NO_PRODUCT_RECORDED}`}
                    onClick={() => onSelectGene(gene)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        onSelectGene(gene);
                      }
                    }}
                    className={`cursor-pointer transition-colors focus-visible:-outline-offset-2 ${
                      isSelected
                        ? 'bg-cyan-500/10 ring-1 ring-cyan-700 dark:ring-cyan-500'
                        : 'hover:bg-slate-50 dark:hover:bg-dark-800/60'
                    }`}
                  >
                    {/* Locus Tag */}
                    <td className="py-3 pl-2 font-mono font-semibold text-cyan-700 dark:text-cyan-300 whitespace-nowrap text-xs">
                      <div>{gene.gene_name || gene.locus_tag}</div>
                      {gene.gene_name && (
                        <div className="text-xs text-slate-600 dark:text-slate-400 font-normal">{gene.locus_tag}</div>
                      )}
                    </td>

                    {/* BGC Mining role */}
                    <td className="py-3 pr-3 whitespace-nowrap">
                      <span
                        className="px-2.5 py-0.5 rounded-md text-xs font-semibold inline-block shadow-sm"
                        style={{ backgroundColor: role.bg, color: role.text }}
                      >
                        {role.label}
                      </span>
                    </td>

                    {/* BGC Annotate role and level (T281): the gene's summary, or why it has none */}
                    {annotated.state === 'annotated' ? (
                      <>
                        <td className="py-3 pr-3 min-w-[8rem]">
                          <AnnotationRoleChip role={annotated.gene.role} />
                        </td>
                        <td className="py-3 pr-3">
                          <EvidenceLevelBadge level={annotated.gene.level} />
                        </td>
                      </>
                    ) : (
                      <td colSpan={2} className="py-3 pr-3 text-xs text-slate-600 dark:text-slate-400 whitespace-nowrap">
                        {annotated.state === 'not_in_summary' ? 'Not in the summary' : 'Not computed'}
                      </td>
                    )}

                    {/* Coordinates */}
                    <td className="py-3 font-mono text-xs text-slate-600 dark:text-slate-300 whitespace-nowrap">
                      {gene.start.toLocaleString()} – {gene.end.toLocaleString()} ({strandMark(gene.strand)})
                    </td>

                    {/* Product: the input file's label, or the words that say it gave none (T310), never a product nobody recorded */}
                    <td className="py-3 text-slate-800 dark:text-slate-200 max-w-xs truncate text-xs" title={gene.product || NO_PRODUCT_RECORDED}>
                      {gene.product || NO_PRODUCT_RECORDED}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Selected Gene Detailed Inspection Card */}
      {selectedGene && (
        <div className="rounded-2xl border border-cyan-500/30 bg-white/95 dark:bg-dark-900/90 p-5 shadow-lg backdrop-blur-md">
          <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
            {/* The heading wraps and a recorded name breaks anywhere: the one-line row was 331 px wide at 320 px (T261) */}
            <div className="flex min-w-0 items-center gap-2">
              <Dna className="w-5 h-5 shrink-0 text-cyan-600 dark:text-cyan-400" />
              <div className="min-w-0">
                <h4 className="text-sm font-bold text-slate-900 dark:text-slate-100 flex flex-wrap items-center gap-x-2 gap-y-1">
                  <span className="[overflow-wrap:anywhere]">{selectedGene.locus_tag}</span>
                  {selectedGene.gene_name && (
                    <span className="text-cyan-700 dark:text-cyan-300 font-normal [overflow-wrap:anywhere]">({selectedGene.gene_name})</span>
                  )}
                  <span
                    className="px-2 py-0.5 rounded-full text-xs font-semibold shadow-sm"
                    style={{
                      backgroundColor: getGeneRoleColor(selectedGene).bg,
                      color: getGeneRoleColor(selectedGene).text,
                    }}
                  >
                    {getGeneRoleColor(selectedGene).label}
                  </span>
                </h4>
                <p className="text-xs text-slate-600 dark:text-slate-400 mt-0.5 [overflow-wrap:anywhere]">
                  {selectedGene.product || NO_PRODUCT_RECORDED} • Coordinates: {selectedGene.start.toLocaleString()} - {selectedGene.end.toLocaleString()} ({strandClause(selectedGene.strand)}, {(selectedGene.end - selectedGene.start + 1).toLocaleString()} bp)
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <span className="text-xs text-slate-500 dark:text-slate-400">Selected Gene Feature</span>
            </div>
          </div>

          {/* T281: BGC Annotate's summary of the gene, as the report wrote it, and the way to its evidence */}
          <div data-testid="gene-panel-annotation" className="mt-4 pt-3 border-t border-slate-200 dark:border-slate-800 space-y-2">
            {selectedAnnotation?.state === 'annotated' ? (
              <>
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                  <span className="text-xs font-semibold text-slate-800 dark:text-slate-200">BGC Annotate:</span>
                  <AnnotationRoleChip role={selectedAnnotation.gene.role} />
                  <EvidenceLevelBadge level={selectedAnnotation.gene.level} />
                </div>
                <p className="text-xs leading-relaxed text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">{selectedAnnotation.gene.summary}</p>
                <button
                  type="button"
                  onClick={() => onShowAnnotation(selectedGene)}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-semibold bg-slate-100 dark:bg-dark-800 hover:bg-slate-200 dark:hover:bg-dark-700 text-slate-800 dark:text-slate-200 border border-slate-300 dark:border-slate-600 transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
                >
                  <ClipboardList className="w-3.5 h-3.5" aria-hidden="true" />
                  <span>Show its evidence on the BGC Annotate tab</span>
                </button>
              </>
            ) : (
              <p className="text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
                <span className="font-semibold">BGC Annotate: not computed.</span> {selectedAnnotation?.note}
              </p>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
