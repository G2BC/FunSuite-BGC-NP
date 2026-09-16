import React, { createContext, useContext, useState, useEffect, useMemo } from 'react';
import { ConsolidatedSampleReport, ConsolidatedBGC } from '../types/bgc';
import { MOCK_REPORT_FOR_TESTS } from '../data/mockBgcData';

export interface RecentProject {
  id: string;
  name: string;
  species: string;
  strain: string;
  bgcCount: number;
  timestamp: string;
  rawJson?: string;
}

interface BgcContextType {
  report: ConsolidatedSampleReport;
  activeSampleName: string;
  availableSamples: { id: string; name: string; isReal: boolean }[];
  isLoading: boolean;
  error: string | null;
  loadSampleById: (id: string) => Promise<void>;
  loadCustomJson: (fileOrJson: File | string) => Promise<void>;
  recentProjects: RecentProject[];
  loadRecentProject: (proj: RecentProject) => Promise<void>;
  removeRecentProject: (id: string) => void;
  clearRecentProjects: () => void;
  selectedBgc: ConsolidatedBGC | null;
  selectedBgcId: string | null;
  setSelectedBgcId: (id: string | null) => void;
  // Filters
  searchQuery: string;
  setSearchQuery: (q: string) => void;
  scaffoldFilter: string;
  setScaffoldFilter: (s: string) => void;
  classFilter: string;
  setClassFilter: (c: string) => void;
  tierFilter: string;
  setTierFilter: (t: string) => void;
  starshipFilter: 'All' | 'Linked' | 'NotLinked';
  setStarshipFilter: (f: 'All' | 'Linked' | 'NotLinked') => void;
  minSimilarity: number;
  setMinSimilarity: (val: number) => void;
  resetFilters: () => void;
  filteredBgcs: ConsolidatedBGC[];
}

const BgcDataContext = createContext<BgcContextType | undefined>(undefined);

export const BgcDataProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [report, setReport] = useState<ConsolidatedSampleReport>(MOCK_REPORT_FOR_TESTS);
  const [activeSampleName, setActiveSampleName] = useState<string>('GCA_014839625.1');
  const [availableSamples, setAvailableSamples] = useState([
    { id: 'GCA_014839625.1', name: '"GCA_014839625.1" (Penicillium ucsense S1M29)', isReal: true },
    { id: 'Palbidus_MPD161', name: '"Palbidus_MPD161" (Pleurotus albidus MPD161)', isReal: true },
    { id: 'mock_test', name: '"mock_test" (Pleurotus albidus MPD161)', isReal: false },
  ]);
  const [recentProjects, setRecentProjects] = useState<RecentProject[]>(() => {
    try {
      const saved = localStorage.getItem('funsuite_recent_projects');
      if (saved) return JSON.parse(saved);
    } catch {
      // ignore
    }
    return [
      {
        id: 'GCA_014839625.1',
        name: 'Penicillium ucsense S1M29',
        species: 'Penicillium ucsense',
        strain: 'S1M29',
        bgcCount: 46,
        timestamp: 'Built-in Reference Dataset',
      },
      {
        id: 'Palbidus_MPD161',
        name: 'Pleurotus albidus MPD161',
        species: 'Pleurotus albidus',
        strain: 'MPD161',
        bgcCount: 38,
        timestamp: 'Built-in Reference Dataset',
      },
    ];
  });
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedBgcId, setSelectedBgcId] = useState<string | null>(null);

  // Filters
  const [searchQuery, setSearchQuery] = useState('');
  const [scaffoldFilter, setScaffoldFilter] = useState('All');
  const [classFilter, setClassFilter] = useState('All');
  const [tierFilter, setTierFilter] = useState('All');
  const [starshipFilter, setStarshipFilter] = useState<'All' | 'Linked' | 'NotLinked'>('All');
  const [minSimilarity, setMinSimilarity] = useState(0);

  // Initial load: Attempt to load real GCA_014839625.1.json first
  useEffect(() => {
    loadSampleById('GCA_014839625.1').catch(() => {
      // Fallback to Palbidus_MPD161, then mock test data
      loadSampleById('Palbidus_MPD161').catch(() => {
        setReport(MOCK_REPORT_FOR_TESTS);
        setActiveSampleName('Palbidus_MPD161');
        setIsLoading(false);
      });
    });
  }, []);

  const loadSampleById = async (id: string) => {
    setIsLoading(true);
    setError(null);
    try {
      if (id === 'mock_test') {
        setReport(MOCK_REPORT_FOR_TESTS);
        setActiveSampleName('mock_test');
        setSelectedBgcId(MOCK_REPORT_FOR_TESTS.bgcs[0]?.consolidated_id || null);
        setIsLoading(false);
        return;
      }

      // Try fetching from backend REST API or public/data/<id>.json
      const paths = [
        `/api/results?sample=${encodeURIComponent(id)}`,
        `./data/${id}.json`,
        `./data/fungi_bgc_consolidated.json`,
        `/data/${id}.json`,
      ];
      let loadedData: ConsolidatedSampleReport | null = null;

      for (const p of paths) {
        try {
          const res = await fetch(p);
          if (res.ok) {
            loadedData = await res.json();
            break;
          }
        } catch {
          // continue
        }
      }

      if (loadedData && loadedData.bgcs) {
        setReport(loadedData);
        setActiveSampleName(loadedData.sample_id || id);
        setSelectedBgcId(loadedData.bgcs[0]?.consolidated_id || null);
      } else {
        throw new Error(`Could not load dataset for ${id}`);
      }
    } catch (err: unknown) {
      console.warn('Real dataset fetch failed, falling back to mock test data:', err);
      setReport(MOCK_REPORT_FOR_TESTS);
      setActiveSampleName('mock_test');
      setSelectedBgcId(MOCK_REPORT_FOR_TESTS.bgcs[0]?.consolidated_id || null);
    } finally {
      setIsLoading(false);
    }
  };

  const loadCustomJson = async (fileOrJson: File | string) => {
    setIsLoading(true);
    setError(null);
    try {
      let text = '';
      let filename = 'Custom Dataset';
      if (typeof fileOrJson === 'string') {
        text = fileOrJson;
      } else {
        filename = fileOrJson.name;
        text = await fileOrJson.text();
      }

      const parsed: ConsolidatedSampleReport = JSON.parse(text);
      if (!parsed.bgcs || !Array.isArray(parsed.bgcs)) {
        throw new Error('Invalid JSON format: missing "bgcs" array.');
      }

      setReport(parsed);
      const sampleId = parsed.sample_id || filename.replace('.json', '');
      const speciesName = parsed.species || parsed.organism || 'Fungal species';
      const strainName = parsed.strain || '';
      const displayName = `"${sampleId}" (${speciesName}${strainName ? ' ' + strainName : ''})`;

      setActiveSampleName(sampleId);
      setAvailableSamples((prev) => [
        { id: sampleId, name: displayName, isReal: true },
        ...prev.filter((s) => s.id !== sampleId),
      ]);
      setSelectedBgcId(parsed.bgcs[0]?.consolidated_id || null);

      // Save to recentProjects
      const newProj: RecentProject = {
        id: sampleId,
        name: displayName,
        species: speciesName,
        strain: strainName,
        bgcCount: parsed.total_consolidated_bgcs || parsed.bgcs.length,
        timestamp: new Date().toLocaleString(),
        rawJson: text.length < 5000000 ? text : undefined,
      };

      setRecentProjects((prev) => {
        const updated = [newProj, ...prev.filter((p) => p.id !== sampleId)].slice(0, 10);
        try {
          // Persist without giant rawJson if size is large
          const toStore = updated.map((u) => ({ ...u, rawJson: undefined }));
          localStorage.setItem('funsuite_recent_projects', JSON.stringify(toStore));
        } catch {
          // ignore
        }
        return updated;
      });
    } catch (err: unknown) {
      const errMsg = err instanceof Error ? err.message : 'Failed to parse JSON file';
      setError(errMsg);
      console.error(err);
    } finally {
      setIsLoading(false);
    }
  };

  const loadRecentProject = async (proj: RecentProject) => {
    if (proj.rawJson) {
      await loadCustomJson(proj.rawJson);
    } else {
      await loadSampleById(proj.id);
    }
  };

  const removeRecentProject = (id: string) => {
    setRecentProjects((prev) => {
      const updated = prev.filter((p) => p.id !== id);
      try {
        localStorage.setItem('funsuite_recent_projects', JSON.stringify(updated));
      } catch {
        // ignore
      }
      return updated;
    });
  };

  const clearRecentProjects = () => {
    setRecentProjects([]);
    try {
      localStorage.removeItem('funsuite_recent_projects');
    } catch {
      // ignore
    }
  };

  const selectedBgc = useMemo(() => {
    if (!selectedBgcId) return report.bgcs[0] || null;
    return report.bgcs.find((b) => b.consolidated_id === selectedBgcId) || report.bgcs[0] || null;
  }, [report, selectedBgcId]);

  const resetFilters = () => {
    setSearchQuery('');
    setScaffoldFilter('All');
    setClassFilter('All');
    setTierFilter('All');
    setStarshipFilter('All');
    setMinSimilarity(0);
  };

  const filteredBgcs = useMemo(() => {
    return report.bgcs.filter((b) => {
      // Search
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        const matchesId = b.consolidated_id.toLowerCase().includes(q);
        const matchesClass = b.consensus_class.toLowerCase().includes(q);
        const matchesScaff = b.scaffold.toLowerCase().includes(q);
        const matchesGene = b.genes.some((g) =>
          (g.locus_tag && g.locus_tag.toLowerCase().includes(q)) ||
          (g.gene_name && g.gene_name.toLowerCase().includes(q)) ||
          (g.product && g.product.toLowerCase().includes(q)) ||
          (g.pfam && g.pfam.some((p) => p.toLowerCase().includes(q))) ||
          (g.cazyme && g.cazyme.some((c) => c.toLowerCase().includes(q)))
        );
        const matchesStarship = b.mobilome.element_id?.toLowerCase().includes(q) ||
          b.mobilome.captain_gene?.toLowerCase().includes(q);
        const matchesGcf = b.gcf_id?.toLowerCase().includes(q);
        if (!matchesId && !matchesClass && !matchesScaff && !matchesGene && !matchesStarship && !matchesGcf) {
          return false;
        }
      }

      // Scaffold filter
      if (scaffoldFilter !== 'All' && b.scaffold !== scaffoldFilter) {
        return false;
      }

      // Class filter
      if (classFilter !== 'All' && b.consensus_class !== classFilter) {
        return false;
      }

      // Tier filter
      if (tierFilter !== 'All' && b.consensus_tier !== tierFilter) {
        return false;
      }

      // Starship filter
      if (starshipFilter === 'Linked' && !b.mobilome.is_starship_linked) {
        return false;
      }
      if (starshipFilter === 'NotLinked' && b.mobilome.is_starship_linked) {
        return false;
      }

      // MIBiG similarity filter
      if (minSimilarity > 0) {
        const sim = b.mibig_top_hit?.similarity || 0;
        if (sim < minSimilarity) return false;
      }

      return true;
    });
  }, [report, searchQuery, scaffoldFilter, classFilter, tierFilter, starshipFilter, minSimilarity]);

  return (
    <BgcDataContext.Provider
      value={{
        report,
        activeSampleName,
        availableSamples,
        isLoading,
        error,
        loadSampleById,
        loadCustomJson,
        recentProjects,
        loadRecentProject,
        removeRecentProject,
        clearRecentProjects,
        selectedBgc,
        selectedBgcId,
        setSelectedBgcId,
        searchQuery,
        setSearchQuery,
        scaffoldFilter,
        setScaffoldFilter,
        classFilter,
        setClassFilter,
        tierFilter,
        setTierFilter,
        starshipFilter,
        setStarshipFilter,
        minSimilarity,
        setMinSimilarity,
        resetFilters,
        filteredBgcs,
      }}
    >
      {children}
    </BgcDataContext.Provider>
  );
};

export const useBgcData = (): BgcContextType => {
  const context = useContext(BgcDataContext);
  if (!context) {
    throw new Error('useBgcData must be used within a BgcDataProvider');
  }
  return context;
};
