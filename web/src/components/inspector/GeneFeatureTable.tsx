import React, { useState } from 'react';
import { Search, Table, ExternalLink } from 'lucide-react';
import { ConsolidatedBGC, GeneFeature } from '../../types/bgc';
import { getGeneRoleColor } from '../../utils/colorScales';

export const GeneFeatureTable: React.FC<{
  bgc: ConsolidatedBGC;
  selectedGene: GeneFeature | null;
  onSelectGene: (gene: GeneFeature) => void;
}> = ({ bgc, selectedGene, onSelectGene }) => {
  const [search, setSearch] = useState('');
  const genes = bgc.genes || [];

  const filteredGenes = genes.filter((g) => {
    if (!search.trim()) return true;
    const q = search.toLowerCase();
    return (
      (g.locus_tag && g.locus_tag.toLowerCase().includes(q)) ||
      (g.gene_name && g.gene_name.toLowerCase().includes(q)) ||
      (g.product && g.product.toLowerCase().includes(q)) ||
      (g.pfam && g.pfam.some((p) => p.toLowerCase().includes(q))) ||
      (g.interpro && g.interpro.some((i) => i.toLowerCase().includes(q))) ||
      (g.ec_numbers && g.ec_numbers.some((e) => e.toLowerCase().includes(q))) ||
      (g.cazyme && g.cazyme.some((c) => c.toLowerCase().includes(q))) ||
      (g.busco && g.busco.some((b) => b.toLowerCase().includes(q))) ||
      (g.eggnog && g.eggnog.some((en) => en.toLowerCase().includes(q))) ||
      (g.cog && g.cog.some((co) => co.toLowerCase().includes(q)))
    );
  });

  return (
    <div className="rounded-2xl border border-slate-800 bg-dark-900/80 p-5 shadow-lg backdrop-blur-sm space-y-4">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Table className="w-4 h-4 text-cyan-400" />
          <h4 className="text-sm font-semibold text-slate-200">
            Gene & Functional Annotation Catalog ({genes.length} CDS)
          </h4>
        </div>

        <div className="relative w-full sm:w-64">
          <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search genes, Pfam, EC, CAZy..."
            className="w-full pl-8 pr-3 py-1.5 bg-dark-950 border border-slate-700/80 rounded-xl text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-cyan-500"
          />
        </div>
      </div>

      <div className="overflow-x-auto max-h-96 overflow-y-auto">
        <table className="w-full text-left text-xs">
          <thead className="sticky top-0 bg-dark-950 border-b border-slate-800 text-slate-400 font-semibold uppercase tracking-wider text-[10px] z-10">
            <tr>
              <th className="py-2.5 pl-2">Locus Tag / Name</th>
              <th className="py-2.5">Role</th>
              <th className="py-2.5">Coordinates (Strand)</th>
              <th className="py-2.5">Functional Product</th>
              <th className="py-2.5">Domains / Pfam</th>
              <th className="py-2.5">InterPro</th>
              <th className="py-2.5">EC Number</th>
              <th className="py-2.5">Features & Tags</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/60 font-sans">
            {filteredGenes.map((gene) => {
              const role = getGeneRoleColor(gene);
              const isSelected = selectedGene?.locus_tag === gene.locus_tag;

              return (
                <tr
                  key={gene.locus_tag}
                  onClick={() => onSelectGene(gene)}
                  className={`cursor-pointer transition-colors ${
                    isSelected ? 'bg-cyan-500/10 ring-1 ring-cyan-500/40' : 'hover:bg-dark-800/60'
                  }`}
                >
                  {/* Locus Tag */}
                  <td className="py-3 pl-2 font-mono font-semibold text-cyan-300 whitespace-nowrap">
                    <div>{gene.gene_name || gene.locus_tag}</div>
                    {gene.gene_name && (
                      <div className="text-[10px] text-slate-500 font-normal">{gene.locus_tag}</div>
                    )}
                  </td>

                  {/* Role */}
                  <td className="py-3 whitespace-nowrap">
                    <span
                      className="px-2 py-0.5 rounded text-[10px] font-semibold text-white inline-block"
                      style={{ backgroundColor: role.bg }}
                    >
                      {role.label}
                    </span>
                  </td>

                  {/* Coordinates */}
                  <td className="py-3 font-mono text-[11px] text-slate-300 whitespace-nowrap">
                    {gene.start.toLocaleString()} – {gene.end.toLocaleString()} ({gene.strand > 0 ? '+' : '-'})
                  </td>

                  {/* Product */}
                  <td className="py-3 text-slate-200 max-w-xs truncate" title={gene.product || ''}>
                    {gene.product || 'Uncharacterized protein'}
                  </td>

                  {/* Pfam / Domains */}
                  <td className="py-3 font-mono text-[11px] text-purple-300 whitespace-nowrap">
                    {gene.pfam && gene.pfam.length > 0 ? (
                      <div className="flex flex-wrap gap-1 max-w-xs">
                        {gene.pfam.slice(0, 3).map((p) => (
                          <span key={p} className="px-1.5 py-0.2 rounded bg-purple-500/15 border border-purple-500/25">
                            {p}
                          </span>
                        ))}
                        {gene.pfam.length > 3 && (
                          <span className="text-slate-400 text-[10px]">+{gene.pfam.length - 3}</span>
                        )}
                      </div>
                    ) : (
                      <span className="text-slate-600">-</span>
                    )}
                  </td>

                  {/* InterPro */}
                  <td className="py-3 font-mono text-[11px] text-indigo-300 whitespace-nowrap">
                    {gene.interpro && gene.interpro.length > 0 ? (
                      <span title={gene.interpro.join(', ')}>
                        {gene.interpro[0]} {gene.interpro.length > 1 ? `(+${gene.interpro.length - 1})` : ''}
                      </span>
                    ) : (
                      <span className="text-slate-600">-</span>
                    )}
                  </td>

                  {/* EC Number */}
                  <td className="py-3 font-mono text-[11px] text-emerald-400 whitespace-nowrap">
                    {gene.ec_numbers && gene.ec_numbers.length > 0 ? (
                      gene.ec_numbers.join(', ')
                    ) : (
                      <span className="text-slate-600">-</span>
                    )}
                  </td>

                  {/* Extra Biological Categories */}
                  <td className="py-3">
                    <div className="flex flex-wrap gap-1 text-[10px] font-mono">
                      {gene.busco && gene.busco.length > 0 && (
                        <span className="px-1.5 py-0.2 rounded bg-blue-500/15 text-blue-300 border border-blue-500/30">
                          BUSCO:{gene.busco[0]}
                        </span>
                      )}
                      {gene.cazyme && gene.cazyme.length > 0 && (
                        <span className="px-1.5 py-0.2 rounded bg-amber-500/15 text-amber-300 border border-amber-500/30">
                          CAZy:{gene.cazyme[0]}
                        </span>
                      )}
                      {gene.secreted && gene.secreted.length > 0 && (
                        <span className="px-1.5 py-0.2 rounded bg-pink-500/15 text-pink-300 border border-pink-500/30">
                          Secreted
                        </span>
                      )}
                      {gene.membrane && gene.membrane.length > 0 && (
                        <span className="px-1.5 py-0.2 rounded bg-cyan-500/15 text-cyan-300 border border-cyan-500/30">
                          TM
                        </span>
                      )}
                      {gene.protease && gene.protease.length > 0 && (
                        <span className="px-1.5 py-0.2 rounded bg-rose-500/15 text-rose-300 border border-rose-500/30">
                          Protease
                        </span>
                      )}
                      {gene.cog && gene.cog.length > 0 && (
                        <span className="px-1 py-0.2 rounded bg-slate-800 text-slate-300">
                          COG:{gene.cog[0]}
                        </span>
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
