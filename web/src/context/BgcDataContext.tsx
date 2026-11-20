import React, { createContext, useContext, useState, useEffect, useMemo, useCallback, useRef, useSyncExternalStore } from 'react';
import { geneProductMatches } from '../utils/annotationRecord';
import { referenceFamilyView } from '../utils/bigscapeNetwork';
import { ConsolidatedSampleReport, ConsolidatedBGC } from '../types/bgc';
import { mibigHitScore } from '../utils/mibigScore';
import { knownClusterHit } from '../utils/knownCluster';
import { passesCuratedFacets } from '../utils/curatedChemistry';
import { tierCode } from '../utils/evidenceTier';
import { fetchResultsFolders, openResultsFolder as openResultsFolderRequest, removeResultsFolder as removeResultsFolderRequest, responseErrorMessage } from '../services/api';
import { availableSamplesOf, belongsToFolder } from '../utils/resultsFolders';
import type { OpenedFolder, ResultsFolder } from '../utils/resultsFolders';
import { withServedSample } from '../utils/sampleKey';
import { SAMPLE_ROUTE_PREFIX, parseViewRoute, routeWithQuery } from '../utils/viewRoute';
import type { ChoicePatch, ViewQuery } from '../utils/viewRoute';
import { currentHash, replaceHash, subscribeToHash } from '../utils/hashRoute';
import { CLEARED_FILTERS, explorerFilters, filterPatch, passesRouteFilter } from '../utils/explorerFilters';

/** A processed sample the server lists; `unreadable` is set when its consolidated JSON cannot be read (T116). */
export interface AvailableSample {
  id: string;
  name: string;
  organism: string;
  strain: string;
  isReal: boolean;
  unreadable?: boolean;
  /** Why the dataset cannot be read, when `unreadable`. */
  error?: string;
  /** A sample of an opened results folder (T759): the folder's id and path and the sample's place in it. Only samples this version loads are here; the ones it does not are `ResultsFolder.unloaded`. */
  folder?: string;
  folderPath?: string;
  relative?: string;
}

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
  /**
   * The results directory the server answered `GET /api/results?sample=` for, when the open dataset is that answer; `null` for
   * no dataset and for one opened from a file (T350). It is what the page may ask the server about (a BGC's evidence rows);
   * `activeSampleName` of a file is only the name the file gives itself, which can be another sample's directory.
   */
  servedSampleId: string | null;
  availableSamples: AvailableSample[];
  /** The results folders the user opened (T759); `null` when the server does not offer them (it refuses unless it listens on a loopback address). */
  resultsFolders: ResultsFolder[] | null;
  /** Open (or open again) the folder at `path` on the server's machine; a refusal throws the server's sentence. The sample list and the folder list are read again. */
  openResultsFolder: (path: string) => Promise<OpenedFolder>;
  /** Forget an opened folder; the sample open from it, if any, is closed. */
  removeResultsFolder: (id: string) => Promise<void>;
  isLoading: boolean;
  error: string | null;
  loadSampleById: (id: string, options?: { silent?: boolean }) => Promise<void>;
  loadCustomJson: (fileOrJson: File | string) => Promise<void>;
  refreshAvailableSamples: () => Promise<void>;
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
  // The curated-chemistry facets (T606): the curated match label, the database that gave it and the basis of the structure of record
  curatedLabelFilter: string;
  setCuratedLabelFilter: (v: string) => void;
  curatedSourceFilter: string;
  setCuratedSourceFilter: (v: string) => void;
  structureBasisFilter: string;
  setStructureBasisFilter: (v: string) => void;
  // The structure route of the cluster (T812): `All`, or the code of a route some cluster has (`utils/explorerFilters.ts` `routeFacet`)
  routeFilter: string;
  setRouteFilter: (v: string) => void;
  minSimilarity: number;
  setMinSimilarity: (val: number) => void;
  resetFilters: () => void;
  filteredBgcs: ConsolidatedBGC[];
}

const BgcDataContext = createContext<BgcContextType | undefined>(undefined);

export const EMPTY_REPORT: ConsolidatedSampleReport = {
  sample_id: '',
  assembly_id: '',
  created_at: '',
  tools_detected: [],
  total_consolidated_bgcs: 0,
  tier_summary: {},
  class_summary: {},
  bgcs: [],
  species: '',
  strain: '',
  organism: '',
  taxonomy: [],
};

export const BgcDataProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [report, setReport] = useState<ConsolidatedSampleReport>(EMPTY_REPORT);
  const [activeSampleName, setActiveSampleName] = useState<string>(() => {
    return sessionStorage.getItem('funsuite_active_sample') || sessionStorage.getItem('funsuite_active_sample_name') || '';
  });
  const [servedSampleId, setServedSampleId] = useState<string | null>(null);
  const [availableSamples, setAvailableSamples] = useState<AvailableSample[]>([]);
  const [resultsFolders, setResultsFolders] = useState<ResultsFolder[] | null>(null);
  const [recentProjects, setRecentProjects] = useState<RecentProject[]>(() => {
    try {
      const saved = localStorage.getItem('funsuite_recent_projects');
      if (saved) return JSON.parse(saved);
    } catch {
      // ignore
    }
    return [];
  });
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedBgcId, setSelectedBgcId] = useState<string | null>(null);

  // The filters of the cluster table are the address's (T799): `#/s/<sample>/all/clusters?class=Terpene&tier=multi_evidence&q=...`. A link made for a filter opens on it, a reload and Back keep
  // it, and a value the dataset does not have for a facet is no filter (`utils/explorerFilters.ts`). They are read only in the place that lists the clusters: no other view is filtered by
  // them. Typing and choosing in a list REPLACE the address (no history entry for each letter); the table's page is dropped by every change of filter.
  const route = useSyncExternalStore(subscribeToHash, currentHash, currentHash);
  const tableQuery = useMemo<ViewQuery>(() => {
    const place = parseViewRoute(route);
    return place !== null && place.cluster === null && place.view === 'clusters' ? place.query : {};
  }, [route]);
  const filters = useMemo(() => explorerFilters(tableQuery, report.bgcs), [tableQuery, report.bgcs]);
  const { searchQuery, scaffoldFilter, classFilter, tierFilter, curatedLabelFilter, curatedSourceFilter, structureBasisFilter, routeFilter, minSimilarity } = filters;
  const replaceQuery = useCallback((patch: ChoicePatch) => replaceHash(routeWithQuery(currentHash(), patch)), []);
  const setSearchQuery = useCallback((q: string) => replaceQuery(filterPatch('q', q)), [replaceQuery]);
  const setScaffoldFilter = useCallback((value: string) => replaceQuery(filterPatch('scaffold', value)), [replaceQuery]);
  const setClassFilter = useCallback((value: string) => replaceQuery(filterPatch('class', value)), [replaceQuery]);
  const setTierFilter = useCallback((value: string) => replaceQuery(filterPatch('tier', value)), [replaceQuery]);
  const setCuratedLabelFilter = useCallback((value: string) => replaceQuery(filterPatch('label', value)), [replaceQuery]);
  const setCuratedSourceFilter = useCallback((value: string) => replaceQuery(filterPatch('source', value)), [replaceQuery]);
  const setStructureBasisFilter = useCallback((value: string) => replaceQuery(filterPatch('basis', value)), [replaceQuery]);
  const setRouteFilter = useCallback((value: string) => replaceQuery(filterPatch('route', value)), [replaceQuery]);
  const setMinSimilarity = useCallback((value: number) => replaceQuery(filterPatch('score', value)), [replaceQuery]);

  // Truthful empty state: nothing stays "active" unless the server actually returned it.
  const clearActiveSample = useCallback(() => {
    setReport(EMPTY_REPORT);
    setActiveSampleName('');
    setServedSampleId(null);
    setSelectedBgcId(null);
    sessionStorage.removeItem('funsuite_active_sample');
    sessionStorage.removeItem('funsuite_active_sample_name');
  }, []);

  // Initial load: Fetch available genuine samples from the backend.
  const refreshAvailableSamples = useCallback(async () => {
    const foldersRequest = fetchResultsFolders();
    try {
      const res = await fetch('/api/samples');
      if (res.ok) {
        const data = await res.json();
        if (data.samples && Array.isArray(data.samples)) {
          setAvailableSamples(availableSamplesOf(data));
        }
      }
    } catch {
      // Backend not serving or offline
    }
    setResultsFolders(await foldersRequest);
  }, []);

  const openResultsFolder = useCallback(
    async (path: string): Promise<OpenedFolder> => {
      const opened = await openResultsFolderRequest(path);
      await refreshAvailableSamples();
      return opened;
    },
    [refreshAvailableSamples]
  );

  const removeResultsFolder = useCallback(
    async (id: string): Promise<void> => {
      await removeResultsFolderRequest(id);
      // A sample open from the folder cannot be asked about any more (its rows, exports and downloads are the folder's): close it.
      if (belongsToFolder(servedSampleId, id)) clearActiveSample();
      await refreshAvailableSamples();
    },
    [clearActiveSample, refreshAvailableSamples, servedSampleId]
  );

  // The latest request wins (T795): the sample is read from the address, so two requests can be in flight when the address changes, and an
  // answer that arrives after a later request was made must change nothing (it would load the sample the address no longer names).
  const latestRequest = useRef(0);
  // The requests that show the loading state are counted, so a request that a later one replaced still ends its own (the state is "loading" while any is in flight).
  const visibleRequests = useRef(0);

  const loadSampleById = useCallback(async (id?: string, options?: { silent?: boolean }) => {
    const targetId = (id || '').trim();
    const isSilent = options?.silent ?? false;
    const request = ++latestRequest.current;

    if (!isSilent) {
      visibleRequests.current += 1;
      setIsLoading(true);
      setError(null);
    }

    try {
      if (!targetId) {
        throw new Error('No sample selected. Choose a completed run or launch the pipeline from the Home page.');
      }

      // Single source of truth: the server resolves `sample` by exact results directory name and
      // answers 404 otherwise. No bundled datasets, no static-file fallback, no "latest run" fallback.
      const res = await fetch(`/api/results?sample=${encodeURIComponent(targetId)}`);
      if (res.status === 404) {
        throw new Error(
          `No consolidated results exist for sample "${targetId}". Run the pipeline on this genome or pick a completed run.`
        );
      }
      if (!res.ok) {
        // The server says why (an unreadable dataset, a step report it cannot merge): show its words.
        const reason = await responseErrorMessage(res);
        throw new Error(reason ?? `The server returned HTTP ${res.status} while loading sample "${targetId}".`);
      }

      const loadedData = (await res.json()) as ConsolidatedSampleReport | null;
      if (!loadedData || !Array.isArray(loadedData.bgcs)) {
        throw new Error(`The results file for sample "${targetId}" is not a consolidated BGC report (missing "bgcs" array).`);
      }
      // a later request was made while this one was answered: it decides what is loaded
      if (request !== latestRequest.current) return;

      setReport(loadedData);
      setServedSampleId(targetId);
      // The key of the open sample is the results directory the server answered for (`targetId`),
      // never the report's own `sample_id`, which differs for a copied or renamed results directory:
      // a reload would then ask for a directory that does not exist (T122, utils/sampleKey.ts).
      setActiveSampleName(targetId);
      setSelectedBgcId(loadedData.bgcs[0]?.consolidated_id || null);
      sessionStorage.setItem('funsuite_active_sample', targetId);
      sessionStorage.setItem('funsuite_active_sample_name', targetId);

      // Keep available samples in sync
      setAvailableSamples((prev) => withServedSample(prev, targetId, loadedData));
    } catch (err: unknown) {
      if (request !== latestRequest.current) return;
      console.warn('Dataset fetch failed:', err);
      clearActiveSample();
      if (!isSilent) {
        setError(err instanceof Error ? err.message : `Could not load results for sample "${targetId}".`);
      }
    } finally {
      if (!isSilent) {
        visibleRequests.current -= 1;
        if (visibleRequests.current === 0) setIsLoading(false);
      }
    }
  }, [clearActiveSample]);

  // Restore active sample on mount if stored in session. An address of a place in the results names its own sample, which the app loads (T795): the one the
  // tab remembers is not asked for in its place.
  useEffect(() => {
    refreshAvailableSamples();
    const savedSample =
      sessionStorage.getItem('funsuite_active_sample') ||
      sessionStorage.getItem('funsuite_active_sample_name');
    if (savedSample && !window.location.hash.startsWith(SAMPLE_ROUTE_PREFIX)) {
      loadSampleById(savedSample, { silent: true }).catch(() => {});
    }
  }, [refreshAvailableSamples, loadSampleById]);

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
      setServedSampleId(null);
      const sampleId = parsed.sample_id || filename.replace('.json', '');
      const speciesName = parsed.species || parsed.organism || 'Fungal species';
      const strainName = parsed.strain || '';
      const displayName = `"${sampleId}" (${speciesName}${strainName ? ' ' + strainName : ''})`;

      setActiveSampleName(sampleId);
      setAvailableSamples((prev) => [
        { id: sampleId, name: displayName, organism: speciesName, strain: strainName, isReal: true },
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

  const resetFilters = () => replaceQuery(CLEARED_FILTERS);

  const filteredBgcs = useMemo(() => {
    return report.bgcs.filter((b) => {
      // Search
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        const matchesId = b.consolidated_id.toLowerCase().includes(q);
        const matchesClass = b.consensus_class.toLowerCase().includes(q);
        const matchesScaff = b.scaffold.toLowerCase().includes(q);
        // A gene is found by its identity (locus tag, gene name) and by its product: the input file's label, BGC Annotate's product and the name FunSuite
        // predicts (T509). The input file's functional annotations are not read (decision 34, T261)
        const matchesGene = b.genes.some((g) =>
          (g.locus_tag && g.locus_tag.toLowerCase().includes(q)) ||
          (g.gene_name && g.gene_name.toLowerCase().includes(q)) ||
          geneProductMatches(g, q)
        );
        const matchesGcf = b.gcf_id?.toLowerCase().includes(q);
        // A MIBiG entry of the BGC's BiG-SCAPE reference family (T451) is found by its accession
        const matchesReference = referenceFamilyView(b)?.entries.some((entry) => entry.accession.toLowerCase().includes(q)) ?? false;
        if (!matchesId && !matchesClass && !matchesScaff && !matchesGene && !matchesGcf && !matchesReference) {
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
      if (tierFilter !== 'All' && tierCode(b) !== tierFilter) {
        return false;
      }

      // Curated-chemistry facets (T606): label, source and structure basis, each as the dataset records it
      if (!passesCuratedFacets(b, curatedLabelFilter, curatedSourceFilter, structureBasisFilter)) {
        return false;
      }

      // Structure route (T812): the Chemical Structure step's route of the cluster, read by the route strip's own predicate
      if (!passesRouteFilter(b, routeFilter)) {
        return false;
      }

      // MIBiG hit score filter (KnownClusterBlast similarity; a FunBGCs entry is not a MIBiG hit, T134)
      if (minSimilarity > 0) {
        const sim = mibigHitScore(knownClusterHit(b)) ?? 0;
        if (sim < minSimilarity) return false;
      }

      return true;
    });
  }, [report, searchQuery, scaffoldFilter, classFilter, tierFilter, curatedLabelFilter, curatedSourceFilter, structureBasisFilter, routeFilter, minSimilarity]);

  return (
    <BgcDataContext.Provider
      value={{
        report,
        activeSampleName,
        servedSampleId,
        availableSamples,
        resultsFolders,
        openResultsFolder,
        removeResultsFolder,
        isLoading,
        error,
        loadSampleById,
        loadCustomJson,
        refreshAvailableSamples,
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
        curatedLabelFilter,
        setCuratedLabelFilter,
        curatedSourceFilter,
        setCuratedSourceFilter,
        structureBasisFilter,
        setStructureBasisFilter,
        routeFilter,
        setRouteFilter,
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
