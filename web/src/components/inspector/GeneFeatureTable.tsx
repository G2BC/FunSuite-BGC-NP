import React, { useRef, useState } from 'react';
import {
  Table,
  Search,
  ExternalLink,
  Dna,
  Layers,
  Sparkles,
  Info,
  CheckCircle,
  Database,
} from 'lucide-react';
import { ConsolidatedBGC, GeneFeature } from '../../types/bgc';
import { getGeneRoleColor } from '../../utils/colorScales';
import { strandClause, strandMark } from '../../utils/geneStrand';
import { useHeightVariable } from '../../utils/useHeightVariable';

interface GeneFeatureTableProps {
  bgc: ConsolidatedBGC;
  selectedGene: GeneFeature | null;
  onSelectGene: (gene: GeneFeature) => void;
}

export const GeneFeatureTable: React.FC<GeneFeatureTableProps> = ({
  bgc,
  selectedGene,
  onSelectGene,
}) => {
  const [searchTerm, setSearchTerm] = useState('');
  const [expandedFields, setExpandedFields] = useState<Record<string, boolean>>({});
  const genes = bgc.genes || [];
  // The header row sticks to the top of the table's own scroller and would cover the row that takes the keyboard focus
  // when Shift+Tab walks up the table: the scroller's `scroll-padding-top` is that row's measured height (T170).
  const scrollerRef = useRef<HTMLDivElement>(null);
  const theadRef = useRef<HTMLTableSectionElement>(null);
  useHeightVariable(theadRef, '--thead-height', scrollerRef);

  const toggleExpand = (key: string, e: React.MouseEvent) => {
    e.stopPropagation();
    setExpandedFields((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const getGoId = (raw: string): string => {
    const match = raw.match(/GO:\d{7}/i);
    return match ? match[0].toUpperCase() : raw;
  };

  const getGoDetails = (raw: string) => {
    const goId = getGoId(raw);
    let category = 'GO';
    let termName = '';
    const lower = raw.toLowerCase();

    if (lower.includes('component')) category = 'Component';
    else if (lower.includes('function')) category = 'Function';
    else if (lower.includes('process')) category = 'Process';

    // Extract name if in format "GO_type: GO:xxxxxxx - name [Evidence ...]"
    const dashParts = raw.split(' - ');
    if (dashParts.length > 1) {
      termName = dashParts[1].split('[')[0].trim();
    }

    return { goId, category, termName };
  };

  // Filter GO terms to retain only terms with description and classification when available
  const getDescriptiveGoTerms = (terms?: string[]) => {
    if (!terms || terms.length === 0) return [];
    const withDesc = terms.filter((term) => {
      const { category, termName } = getGoDetails(term);
      return category !== 'GO' || Boolean(termName);
    });
    return withDesc.length > 0 ? withDesc : terms;
  };

  // Unique GO terms by GO ID for compact badge rendering in the table
  const getTableGoBadges = (terms?: string[]) => {
    const descriptive = getDescriptiveGoTerms(terms);
    const seen = new Set<string>();
    const unique: string[] = [];
    for (const t of descriptive) {
      const id = getGoId(t);
      if (!seen.has(id)) {
        seen.add(id);
        unique.push(t);
      }
    }
    return unique;
  };

  const renderBadgeList = (
    items: string[] | undefined,
    fieldKey: string,
    urlBuilder: (item: string) => string,
    badgeClassName: string,
    moreBadgeClassName: string,
    linkTitlePrefix: string,
    displayFormatter?: (item: string) => string,
    maxVisible: number = 1
  ) => {
    if (!items || items.length === 0) {
      return <span className="text-slate-500 dark:text-slate-400">-</span>;
    }

    const isExpanded = !!expandedFields[fieldKey];
    const displayItems = isExpanded || items.length <= maxVisible ? items : items.slice(0, maxVisible);
    const remainingCount = items.length - maxVisible;

    return (
      <div className="flex flex-wrap items-center gap-1 py-0.5">
        {displayItems.map((item) => {
          const displayText = displayFormatter ? displayFormatter(item) : item;
          return (
            <a
              key={item}
              href={urlBuilder(item)}
              target="_blank"
              rel="noreferrer"
              onClick={(e) => e.stopPropagation()}
              className={`inline-flex items-center px-1.5 py-0.5 rounded border transition-colors font-medium text-caption whitespace-nowrap ${badgeClassName}`}
              title={`${linkTitlePrefix} ${item}`}
            >
              {displayText}
            </a>
          );
        })}
        {items.length > maxVisible && (
          <button
            type="button"
            onClick={(e) => toggleExpand(fieldKey, e)}
            className={`inline-flex items-center px-1.5 py-0.5 rounded border text-caption font-bold cursor-pointer transition-colors whitespace-nowrap focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none ${moreBadgeClassName}`}
            title={isExpanded ? 'Show less' : `+${remainingCount} more: ${items.slice(maxVisible).join(', ')}`}
            aria-label={isExpanded ? 'Show less' : `Show ${remainingCount} more items`}
          >
            {isExpanded ? '−' : `+${remainingCount}`}
          </button>
        )}
      </div>
    );
  };

  const filteredGenes = genes.filter((g) => {
    const term = searchTerm.toLowerCase();
    return (
      g.locus_tag.toLowerCase().includes(term) ||
      (g.gene_name && g.gene_name.toLowerCase().includes(term)) ||
      (g.product && g.product.toLowerCase().includes(term)) ||
      (g.kegg && g.kegg.some((k) => k.toLowerCase().includes(term))) ||
      (g.eggnog && g.eggnog.some((e) => e.toLowerCase().includes(term))) ||
      (g.busco && g.busco.some((b) => b.toLowerCase().includes(term))) ||
      (g.go_terms && g.go_terms.some((go) => go.toLowerCase().includes(term))) ||
      (g.pfam && g.pfam.some((p) => p.toLowerCase().includes(term))) ||
      (g.ec_numbers && g.ec_numbers.some((e) => e.toLowerCase().includes(term)))
    );
  });

  return (
    <div className="space-y-4">
      {/* Main Table Container */}
      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-dark-900/80 p-5 shadow-sm dark:shadow-lg backdrop-blur-sm space-y-4">
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Table className="w-4 h-4 text-cyan-600 dark:text-cyan-400" />
            <h4 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Consolidated Gene Catalog & Biological Annotations
            </h4>
            <span className="text-xs px-2 py-0.5 rounded-full bg-cyan-500/10 text-cyan-700 dark:text-cyan-300 font-mono font-medium">
              {filteredGenes.length} gene{filteredGenes.length === 1 ? '' : 's'}
            </span>
          </div>

          {/* Search bar */}
          <div className="relative w-full sm:w-72">
            <Search className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" aria-hidden="true" />
            <input
              type="text"
              placeholder="Search orthology, KEGG, GO, Pfam, locus..."
              aria-label="Search orthology, KEGG, GO, Pfam, locus"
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
                <th scope="col" className="py-3">Role</th>
                <th scope="col" className="py-3">Coordinates (Strand)</th>
                <th scope="col" className="py-3">Functional Product</th>
                <th scope="col" className="py-3 min-w-[90px] w-[95px]">KEGG</th>
                <th scope="col" className="py-3 min-w-[130px] w-[140px]">Orthology</th>
                <th scope="col" className="py-3 min-w-[100px] w-[110px]">GO Terms</th>
                <th scope="col" className="py-3 min-w-[95px] max-w-[115px] w-[105px]">PFAM</th>
                <th scope="col" className="py-3 min-w-[95px] max-w-[115px] w-[105px]">InterPro</th>
                <th scope="col" className="py-3">Features & Topology</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 font-sans">
              {filteredGenes.map((gene) => {
                const role = getGeneRoleColor(gene);
                const isSelected = selectedGene?.locus_tag === gene.locus_tag;

                return (
                  <tr
                    key={gene.locus_tag}
                    role="row"
                    tabIndex={0}
                    aria-label={`Inspect gene ${gene.gene_name || gene.locus_tag}, ${gene.product || 'Uncharacterized'}`}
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

                    {/* Role */}
                    <td className="py-3 whitespace-nowrap">
                      <span
                        className="px-2.5 py-0.5 rounded-md text-xs font-semibold inline-block shadow-sm"
                        style={{ backgroundColor: role.bg, color: role.text }}
                      >
                        {role.label}
                      </span>
                    </td>

                    {/* Coordinates */}
                    <td className="py-3 font-mono text-xs text-slate-600 dark:text-slate-300 whitespace-nowrap">
                      {gene.start.toLocaleString()} – {gene.end.toLocaleString()} ({strandMark(gene.strand)})
                    </td>

                    {/* Product */}
                    <td className="py-3 text-slate-800 dark:text-slate-200 max-w-xs truncate text-xs" title={gene.product || ''}>
                      {gene.product || 'Uncharacterized protein'}
                    </td>

                    {/* KEGG Orthology */}
                    <td className="py-3 font-mono text-xs min-w-[90px] w-[95px]">
                      {renderBadgeList(
                        gene.kegg,
                        `${gene.locus_tag}_kegg`,
                        (k) => `https://www.genome.jp/entry/${k}`,
                        'bg-teal-500/15 text-teal-800 dark:text-teal-300 border-teal-500/30 hover:bg-teal-500/30',
                        'bg-teal-500/20 text-teal-800 dark:text-teal-300 border-teal-500/40 hover:bg-teal-500/35',
                        'View in KEGG:',
                        undefined,
                        1
                      )}
                    </td>

                    {/* Orthology (EggNOG + BUSCO) */}
                    <td className="py-3 font-mono text-xs min-w-[130px] w-[140px]">
                      {(!gene.eggnog || gene.eggnog.length === 0) && (!gene.busco || gene.busco.length === 0) ? (
                        <span className="text-slate-500 dark:text-slate-400">-</span>
                      ) : (
                        <div className="flex flex-col gap-0.5">
                          {gene.eggnog && gene.eggnog.length > 0 && (
                            renderBadgeList(
                              gene.eggnog,
                              `${gene.locus_tag}_eggnog`,
                              (e) => `https://www.uniprot.org/uniprotkb?query=${e}`,
                              'bg-sky-500/15 text-sky-800 dark:text-sky-300 border-sky-500/30 hover:bg-sky-500/30',
                              'bg-sky-500/20 text-sky-800 dark:text-sky-300 border-sky-500/40 hover:bg-sky-500/35',
                              'View in UniProt:',
                              (e) => `EggNog:${e}`,
                              1
                            )
                          )}
                          {gene.busco && gene.busco.length > 0 && (
                            renderBadgeList(
                              gene.busco,
                              `${gene.locus_tag}_busco`,
                              (b) => `https://www.orthodb.org/?query=${b}`,
                              'bg-blue-500/15 text-blue-700 dark:text-blue-300 border-blue-500/30 hover:bg-blue-500/30',
                              'bg-blue-500/20 text-blue-800 dark:text-blue-300 border-blue-500/40 hover:bg-blue-500/35',
                              'View in OrthoDB:',
                              (b) => `BUSCO:${b}`,
                              1
                            )
                          )}
                        </div>
                      )}
                    </td>

                    {/* Gene Ontology (AmiGO) */}
                    <td className="py-3 font-mono text-xs min-w-[100px] w-[110px]">
                      {renderBadgeList(
                        getTableGoBadges(gene.go_terms),
                        `${gene.locus_tag}_go`,
                        (raw) => `https://amigo.geneontology.org/amigo/medial_search?q=${encodeURIComponent(getGoId(raw))}`,
                        'bg-blue-500/15 text-blue-700 dark:text-blue-300 border-blue-500/30 hover:bg-blue-500/30',
                        'bg-blue-500/20 text-blue-800 dark:text-blue-300 border-blue-500/40 hover:bg-blue-500/35',
                        'View in AmiGO 2:',
                        (raw) => getGoId(raw),
                        1
                      )}
                    </td>

                    {/* PFAM */}
                    <td className="py-3 font-mono text-xs min-w-[95px] max-w-[115px] w-[105px]">
                      {renderBadgeList(
                        gene.pfam,
                        `${gene.locus_tag}_pfam`,
                        (p) => `https://www.ebi.ac.uk/interpro/entry/pfam/${p}`,
                        'bg-purple-500/15 text-purple-700 dark:text-purple-300 border-purple-500/30 hover:bg-purple-500/30',
                        'bg-purple-500/20 text-purple-800 dark:text-purple-300 border-purple-500/40 hover:bg-purple-500/35',
                        'View in InterPro/Pfam:',
                        undefined,
                        1
                      )}
                    </td>

                    {/* InterPro */}
                    <td className="py-3 font-mono text-xs min-w-[95px] max-w-[115px] w-[105px]">
                      {renderBadgeList(
                        gene.interpro,
                        `${gene.locus_tag}_ipr`,
                        (ipr) => `https://www.ebi.ac.uk/interpro/entry/${ipr}`,
                        'bg-indigo-500/15 text-indigo-700 dark:text-indigo-300 border-indigo-500/30 hover:bg-indigo-500/30',
                        'bg-indigo-500/20 text-indigo-700 dark:text-indigo-300 border-indigo-500/40 hover:bg-indigo-500/35',
                        'View in InterPro:',
                        undefined,
                        1
                      )}
                    </td>

                    {/* Extra Biological Categories & Structural Motifs */}
                    <td className="py-3">
                      <div className="flex flex-wrap gap-1 text-xs font-mono">
                        {/* Secreted Signal Peptide */}
                        {gene.secreted && gene.secreted.length > 0 && (
                          <span
                            className="px-1.5 py-0.5 rounded bg-pink-500/15 text-pink-700 dark:text-pink-300 border border-pink-500/30 cursor-help"
                            title={`SECRETED: ${gene.secreted.join(', ')}; signal peptide`}
                          >
                            Secreted:{gene.secreted[0]}
                          </span>
                        )}

                        {/* TransMembrane Topology */}
                        {gene.membrane && gene.membrane.length > 0 && (
                          <span
                            className="px-1.5 py-0.5 rounded bg-cyan-500/15 text-cyan-700 dark:text-cyan-300 border border-cyan-500/30 cursor-help max-w-[130px] truncate"
                            title={`TransMembrane: ${gene.membrane.join(', ')};`}
                          >
                            TM:{gene.membrane[0]}
                          </span>
                        )}

                        {/* EC Numbers */}
                        {gene.ec_numbers && gene.ec_numbers.length > 0 && (
                          <a
                            href={`https://enzyme.expasy.org/EC/${gene.ec_numbers[0]}`}
                            target="_blank"
                            rel="noreferrer"
                            onClick={(e) => e.stopPropagation()}
                            className="px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-800 dark:text-emerald-300 border border-emerald-500/30 hover:bg-emerald-500/30 transition-colors focus-visible:-outline-offset-2"
                            title={`EC: ${gene.ec_numbers.join(', ')}`}
                          >
                            EC:{gene.ec_numbers[0]}
                          </a>
                        )}

                        {/* CAZy */}
                        {gene.cazyme && gene.cazyme.length > 0 && (
                          <a
                            href={`http://www.cazy.org/${gene.cazyme[0]}.html`}
                            target="_blank"
                            rel="noreferrer"
                            onClick={(e) => e.stopPropagation()}
                            className="px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-800 dark:text-amber-300 border border-amber-500/30 hover:bg-amber-500/30 transition-colors focus-visible:-outline-offset-2"
                            title={`View ${gene.cazyme[0]} in CAZy`}
                          >
                            CAZy:{gene.cazyme[0]}
                          </a>
                        )}

                        {/* COG */}
                        {gene.cog && gene.cog.length > 0 && (
                          <a
                            href="https://www.ncbi.nlm.nih.gov/research/cog#"
                            target="_blank"
                            rel="noreferrer"
                            onClick={(e) => e.stopPropagation()}
                            className="px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 border border-slate-200 dark:border-slate-700 hover:bg-slate-200 transition-colors focus-visible:-outline-offset-2"
                            title={`View COG ${gene.cog[0]} in NCBI COG`}
                          >
                            COG:{gene.cog[0]}
                          </a>
                        )}
                      </div>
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
        <div className="rounded-2xl border border-cyan-500/30 bg-white/95 dark:bg-dark-900/90 p-5 shadow-lg backdrop-blur-md space-y-4">
          <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 border-b border-slate-200 dark:border-slate-800 pb-3">
            <div className="flex items-center gap-2">
              <Dna className="w-5 h-5 text-cyan-600 dark:text-cyan-400" />
              <div>
                <h4 className="text-sm font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
                  <span>{selectedGene.locus_tag}</span>
                  {selectedGene.gene_name && (
                    <span className="text-cyan-700 dark:text-cyan-300 font-normal">({selectedGene.gene_name})</span>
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
                <p className="text-xs text-slate-600 dark:text-slate-400 mt-0.5">
                  {selectedGene.product || 'Uncharacterized protein'} • Coordinates: {selectedGene.start.toLocaleString()} - {selectedGene.end.toLocaleString()} ({strandClause(selectedGene.strand)}, {(selectedGene.end - selectedGene.start + 1).toLocaleString()} bp)
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <span className="text-xs text-slate-500 dark:text-slate-400">Selected Gene Feature</span>
            </div>
          </div>

          {/* Detailed Annotation Grids */}
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 text-xs font-sans">
            {/* Column 1: Functional Pathways (KEGG, EggNOG / UniProt) */}
            <div className="space-y-3 p-3.5 rounded-xl bg-slate-50 dark:bg-dark-950/60 border border-slate-200 dark:border-slate-800">
              <div className="font-semibold text-slate-900 dark:text-slate-200 flex items-center gap-1.5">
                <Database className="w-3.5 h-3.5 text-teal-600 dark:text-teal-500" />
                <span>Pathway & Orthology Databases</span>
              </div>

              {/* KEGG */}
              <div>
                <span className="text-caption font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wider block mb-1">
                  KEGG Orthology
                </span>
                {selectedGene.kegg && selectedGene.kegg.length > 0 ? (
                  <div className="flex flex-wrap gap-1.5">
                    {selectedGene.kegg.map((k) => (
                      <a
                        key={k}
                        href={`https://www.genome.jp/entry/${k}`}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 px-2 py-1 rounded-md bg-teal-500/15 text-teal-800 dark:text-teal-300 border border-teal-500/30 hover:bg-teal-500/25 transition-colors font-mono font-bold text-xs"
                      >
                        <span>KEGG:{k}</span>
                        <ExternalLink className="w-3 h-3" />
                      </a>
                    ))}
                  </div>
                ) : (
                  <span className="text-slate-500 dark:text-slate-400 italic">No KEGG orthology match</span>
                )}
              </div>

              {/* EggNOG / UniProt */}
              <div>
                <span className="text-caption font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wider block mb-1">
                  EggNOG / UniProt Cross-Reference
                </span>
                {selectedGene.eggnog && selectedGene.eggnog.length > 0 ? (
                  <div className="flex flex-wrap gap-1.5">
                    {selectedGene.eggnog.map((e) => (
                      <a
                        key={e}
                        href={`https://www.uniprot.org/uniprotkb?query=${e}`}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 px-2 py-1 rounded-md bg-sky-500/15 text-sky-700 dark:text-sky-300 border border-sky-500/30 hover:bg-sky-500/25 transition-colors font-mono font-bold text-xs"
                      >
                        <span>EggNog:{e}</span>
                        <ExternalLink className="w-3 h-3" />
                      </a>
                    ))}
                  </div>
                ) : (
                  <span className="text-slate-500 dark:text-slate-400 italic">No EggNOG ID</span>
                )}
              </div>

              {/* BUSCO Orthology */}
              <div>
                <span className="text-caption font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wider block mb-1">
                  BUSCO Orthology (OrthoDB)
                </span>
                {selectedGene.busco && selectedGene.busco.length > 0 ? (
                  <div className="flex flex-wrap gap-1.5">
                    {selectedGene.busco.map((b) => (
                      <a
                        key={b}
                        href={`https://www.orthodb.org/?query=${b}`}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 px-2 py-1 rounded-md bg-blue-500/15 text-blue-700 dark:text-blue-300 border border-blue-500/30 hover:bg-blue-500/25 transition-colors font-mono font-bold text-xs"
                      >
                        <span>BUSCO:{b}</span>
                        <ExternalLink className="w-3 h-3" />
                      </a>
                    ))}
                  </div>
                ) : (
                  <span className="text-slate-500 dark:text-slate-400 italic">No BUSCO orthology match</span>
                )}
              </div>

              {/* EC Number */}
              {selectedGene.ec_numbers && selectedGene.ec_numbers.length > 0 && (
                <div>
                  <span className="text-caption font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wider block mb-1">
                    Enzyme Commission (EC)
                  </span>
                  <div className="flex flex-wrap gap-1.5">
                    {selectedGene.ec_numbers.map((ec) => (
                      <a
                        key={ec}
                        href={`https://enzyme.expasy.org/EC/${ec}`}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 px-2 py-1 rounded-md bg-emerald-500/15 text-emerald-800 dark:text-emerald-300 border border-emerald-500/30 hover:bg-emerald-500/25 transition-colors font-mono font-bold text-xs"
                      >
                        <span>EC:{ec}</span>
                        <ExternalLink className="w-3 h-3" />
                      </a>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* Column 2: Structural & Transport Motifs (Secreted, TransMembrane) */}
            <div className="space-y-3 p-3.5 rounded-xl bg-slate-50 dark:bg-dark-950/60 border border-slate-200 dark:border-slate-800">
              <div className="font-semibold text-slate-900 dark:text-slate-200 flex items-center gap-1.5">
                <Sparkles className="w-3.5 h-3.5 text-pink-600 dark:text-pink-500" />
                <span>Structural & Transport Motifs</span>
              </div>

              {/* Secreted Signal Peptide */}
              <div>
                <span className="text-caption font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wider block mb-1">
                  Secretory Pathway (Signal Peptide)
                </span>
                {selectedGene.secreted && selectedGene.secreted.length > 0 ? (
                  <div className="space-y-1">
                    {selectedGene.secreted.map((sec, idx) => (
                      <div
                        key={idx}
                        className="p-2 rounded-lg bg-pink-500/10 border border-pink-500/30 text-pink-700 dark:text-pink-300 font-mono text-xs"
                      >
                        <div className="font-bold">SECRETED: {sec}; signal peptide</div>
                        <div className="text-caption text-slate-600 dark:text-slate-400 font-sans mt-0.5">
                          Signal peptide cleavage predicted at {sec}
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <span className="text-slate-500 dark:text-slate-400 italic">No secretory signal peptide detected</span>
                )}
              </div>

              {/* TransMembrane Topology */}
              <div>
                <span className="text-caption font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wider block mb-1">
                  Transmembrane Helices & Topology
                </span>
                {selectedGene.membrane && selectedGene.membrane.length > 0 ? (
                  <div className="space-y-1">
                    {selectedGene.membrane.map((mem, idx) => (
                      <div
                        key={idx}
                        className="p-2 rounded-lg bg-cyan-500/10 border border-cyan-500/30 text-cyan-800 dark:text-cyan-200 font-mono text-xs break-all"
                      >
                        <div className="font-bold">TransMembrane: {mem};</div>
                        <div className="text-caption text-slate-600 dark:text-slate-400 font-sans mt-0.5">
                          Membrane spanning topology with inward/outward orientations
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <span className="text-slate-500 dark:text-slate-400 italic">No transmembrane domains predicted</span>
                )}
              </div>
            </div>

            {/* Column 3: Gene Ontology (AmiGO) */}
            <div className="space-y-3 p-3.5 rounded-xl bg-slate-50 dark:bg-dark-950/60 border border-slate-200 dark:border-slate-800">
              <div className="font-semibold text-slate-900 dark:text-slate-200 flex items-center gap-1.5">
                <Layers className="w-3.5 h-3.5 text-blue-500" />
                <span>Gene Ontology (AmiGO 2)</span>
              </div>

              {(() => {
                const displayTerms = getDescriptiveGoTerms(selectedGene.go_terms);
                return displayTerms.length > 0 ? (
                  <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
                    {displayTerms.map((term, idx) => {
                      const { goId, category, termName } = getGoDetails(term);
                      return (
                        <a
                          key={idx}
                          href={`https://amigo.geneontology.org/amigo/medial_search?q=${encodeURIComponent(goId)}`}
                          target="_blank"
                          rel="noreferrer"
                          className="block p-2 rounded-lg bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800 hover:border-blue-500/50 transition-colors group focus-visible:-outline-offset-2"
                        >
                          <div className="flex items-center justify-between gap-1 mb-0.5">
                            <span className="font-mono font-bold text-blue-600 dark:text-blue-400 text-xs group-hover:underline">
                              {goId}
                            </span>
                            <span
                              className={`px-1.5 py-0.2 rounded text-caption font-semibold ${
                                category === 'Function'
                                  ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30'
                                  : category === 'Process'
                                  ? 'bg-blue-500/15 text-blue-700 dark:text-blue-300 border border-blue-500/30'
                                  : category === 'Component'
                                  ? 'bg-purple-500/15 text-purple-700 dark:text-purple-300 border border-purple-500/30'
                                  : 'bg-slate-500/15 text-slate-700 dark:text-slate-300 border border-slate-500/30'
                              }`}
                            >
                              {category}
                            </span>
                          </div>
                          {termName && (
                            <div className="text-slate-700 dark:text-slate-300 text-caption leading-tight">
                              {termName}
                            </div>
                          )}
                        </a>
                      );
                    })}
                  </div>
                ) : (
                  <span className="text-slate-500 dark:text-slate-400 italic">No GO terms annotated for this gene</span>
                );
              })()}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
