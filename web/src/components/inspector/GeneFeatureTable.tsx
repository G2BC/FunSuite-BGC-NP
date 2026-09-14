import React, { useState } from 'react';
import { Table, Search, Sparkles } from 'lucide-react';
import { ConsolidatedBGC, GeneFeature } from '../../types/bgc';
import { getGeneRoleColor } from '../../utils/colorScales';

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
  const genes = bgc.genes || [];

  const filteredGenes = genes.filter((g) => {
    const term = searchTerm.toLowerCase();
    return (
      g.locus_tag.toLowerCase().includes(term) ||
      (g.gene_name && g.gene_name.toLowerCase().includes(term)) ||
      (g.product && g.product.toLowerCase().includes(term)) ||
      (g.pfam && g.pfam.some((p) => p.toLowerCase().includes(term))) ||
      (g.ec_numbers && g.ec_numbers.some((e) => e.toLowerCase().includes(term)))
    );
  });

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-dark-900/80 p-5 shadow-sm dark:shadow-lg backdrop-blur-xs space-y-4">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Table className="w-4 h-4 text-cyan-600 dark:text-cyan-400" />
          <h4 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Consolidated Gene Catalog & Biological Annotations
          </h4>
        </div>

        {/* Search bar */}
        <div className="relative w-full sm:w-64">
          <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            placeholder="Filter genes by Pfam, EC, tag..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full pl-9 pr-3 py-1.5 rounded-lg bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-800 text-xs text-slate-900 dark:text-slate-200 focus:outline-hidden focus:border-cyan-500 placeholder-slate-400"
          />
        </div>
      </div>

      <div className="overflow-x-auto max-h-96 overflow-y-auto">
        <table className="w-full text-left text-xs sm:text-sm">
          <thead className="sticky top-0 bg-slate-50 dark:bg-dark-950 border-b border-slate-200 dark:border-slate-800 text-slate-500 dark:text-slate-400 font-semibold uppercase tracking-wider text-xs z-10">
            <tr>
              <th className="py-3 pl-2">Locus Tag / Name</th>
              <th className="py-3">Role</th>
              <th className="py-3">Coordinates (Strand)</th>
              <th className="py-3">Functional Product</th>
              <th className="py-3">PFAM</th>
              <th className="py-3">InterPro</th>
              <th className="py-3">EC Number</th>
              <th className="py-3">Features & Tags</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 font-sans">
            {filteredGenes.map((gene) => {
              const role = getGeneRoleColor(gene);
              const isSelected = selectedGene?.locus_tag === gene.locus_tag;

              return (
                <tr
                  key={gene.locus_tag}
                  onClick={() => onSelectGene(gene)}
                  className={`cursor-pointer transition-colors ${
                    isSelected
                      ? 'bg-cyan-500/10 ring-1 ring-cyan-500/40'
                      : 'hover:bg-slate-50 dark:hover:bg-dark-800/60'
                  }`}
                >
                  {/* Locus Tag */}
                  <td className="py-3 pl-2 font-mono font-semibold text-cyan-600 dark:text-cyan-300 whitespace-nowrap text-xs">
                    <div>{gene.gene_name || gene.locus_tag}</div>
                    {gene.gene_name && (
                      <div className="text-xs text-slate-400 dark:text-slate-500 font-normal">{gene.locus_tag}</div>
                    )}
                  </td>

                  {/* Role */}
                  <td className="py-3 whitespace-nowrap">
                    <span
                      className="px-2.5 py-0.5 rounded-md text-xs font-semibold text-white inline-block shadow-xs"
                      style={{ backgroundColor: role.bg }}
                    >
                      {role.label}
                    </span>
                  </td>

                  {/* Coordinates */}
                  <td className="py-3 font-mono text-xs text-slate-600 dark:text-slate-300 whitespace-nowrap">
                    {gene.start.toLocaleString()} – {gene.end.toLocaleString()} ({gene.strand > 0 ? '+' : '-'})
                  </td>

                  {/* Product */}
                  <td className="py-3 text-slate-800 dark:text-slate-200 max-w-xs truncate text-xs" title={gene.product || ''}>
                    {gene.product || 'Uncharacterized protein'}
                  </td>

                  {/* PFAM */}
                  <td className="py-3 font-mono text-xs min-w-[130px] max-w-[200px]">
                    {gene.pfam && gene.pfam.length > 0 ? (
                      <div className="flex flex-wrap items-center gap-1 py-0.5">
                        {gene.pfam.map((p) => (
                          <a
                            key={p}
                            href={`https://www.ebi.ac.uk/interpro/entry/pfam/${p}`}
                            target="_blank"
                            rel="noreferrer"
                            onClick={(e) => e.stopPropagation()}
                            className="inline-flex items-center px-1.5 py-0.5 rounded bg-purple-500/15 text-purple-700 dark:text-purple-300 border border-purple-500/30 hover:bg-purple-500/30 transition-colors font-medium text-[11px] whitespace-nowrap"
                            title={`View ${p} in InterPro/Pfam`}
                          >
                            {p}
                          </a>
                        ))}
                      </div>
                    ) : (
                      <span className="text-slate-400 dark:text-slate-600">-</span>
                    )}
                  </td>

                  {/* InterPro */}
                  <td className="py-3 font-mono text-xs min-w-[130px] max-w-[200px]">
                    {gene.interpro && gene.interpro.length > 0 ? (
                      <div className="flex flex-wrap items-center gap-1 py-0.5">
                        {gene.interpro.map((ipr) => (
                          <a
                            key={ipr}
                            href={`https://www.ebi.ac.uk/interpro/entry/${ipr}`}
                            target="_blank"
                            rel="noreferrer"
                            onClick={(e) => e.stopPropagation()}
                            className="inline-flex items-center px-1.5 py-0.5 rounded bg-indigo-500/15 text-indigo-700 dark:text-indigo-300 border border-indigo-500/30 hover:bg-indigo-500/30 transition-colors font-medium text-[11px] whitespace-nowrap"
                            title={`View ${ipr} in InterPro`}
                          >
                            {ipr}
                          </a>
                        ))}
                      </div>
                    ) : (
                      <span className="text-slate-400 dark:text-slate-600">-</span>
                    )}
                  </td>

                  {/* EC Number */}
                  <td className="py-3 font-mono text-xs min-w-[110px] max-w-[170px]">
                    {gene.ec_numbers && gene.ec_numbers.length > 0 ? (
                      <div className="flex flex-wrap items-center gap-1 py-0.5">
                        {gene.ec_numbers.map((ec) => (
                          <a
                            key={ec}
                            href={`https://enzyme.expasy.org/EC/${ec}`}
                            target="_blank"
                            rel="noreferrer"
                            onClick={(e) => e.stopPropagation()}
                            className="inline-flex items-center px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30 hover:bg-emerald-500/30 transition-colors font-medium text-[11px] whitespace-nowrap"
                            title={`View EC ${ec} on ExPASy`}
                          >
                            {ec}
                          </a>
                        ))}
                      </div>
                    ) : (
                      <span className="text-slate-400 dark:text-slate-600">-</span>
                    )}
                  </td>

                  {/* Extra Biological Categories & Clickable Database Links */}
                  <td className="py-3">
                    <div className="flex flex-wrap gap-1 text-xs font-mono">
                      {gene.busco && gene.busco.length > 0 && (
                        <span className="px-1.5 py-0.5 rounded bg-blue-500/15 text-blue-700 dark:text-blue-300 border border-blue-500/30">
                          BUSCO:{gene.busco[0]}
                        </span>
                      )}
                      {gene.cazyme && gene.cazyme.length > 0 && (
                        <div className="flex items-center gap-1">
                          {gene.cazyme.map((caz) => (
                            <a
                              key={caz}
                              href={`http://www.cazy.org/${caz}.html`}
                              target="_blank"
                              rel="noreferrer"
                              onClick={(e) => e.stopPropagation()}
                              className="px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-700 dark:text-amber-300 border border-amber-500/30 hover:bg-amber-500/30 transition-colors"
                              title={`View ${caz} in CAZy`}
                            >
                              CAZy:{caz}
                            </a>
                          ))}
                        </div>
                      )}
                      {gene.secreted && gene.secreted.length > 0 && (
                        <span className="px-1.5 py-0.5 rounded bg-pink-500/15 text-pink-700 dark:text-pink-300 border border-pink-500/30">
                          Secreted
                        </span>
                      )}
                      {gene.membrane && gene.membrane.length > 0 && (
                        <span className="px-1.5 py-0.5 rounded bg-cyan-500/15 text-cyan-700 dark:text-cyan-300 border border-cyan-500/30">
                          TM
                        </span>
                      )}
                      {gene.protease && gene.protease.length > 0 && (
                        <span className="px-1.5 py-0.5 rounded bg-rose-500/15 text-rose-700 dark:text-rose-300 border border-rose-500/30">
                          Protease
                        </span>
                      )}
                      {gene.cog && gene.cog.length > 0 && (
                        <div className="flex items-center gap-1">
                          {gene.cog.map((cg) => (
                            <a
                              key={cg}
                              href="https://www.ncbi.nlm.nih.gov/research/cog#"
                              target="_blank"
                              rel="noreferrer"
                              onClick={(e) => e.stopPropagation()}
                              className="px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 border border-slate-200 dark:border-slate-700 hover:bg-slate-200 transition-colors"
                              title={`View COG ${cg} in NCBI COG`}
                            >
                              COG:{cg}
                            </a>
                          ))}
                        </div>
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
  );
};
