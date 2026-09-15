/**
 * Strict TypeScript interfaces for FungiBGC Consolidated Database.
 * Perfectly mirrors the backend Pydantic schemas in funsuite_bgc_np.consolidation.models.
 */

export type JsonValue =
  | string
  | number
  | boolean
  | null
  | JsonValue[]
  | { [key: string]: JsonValue };

export type JsonObject = Record<string, JsonValue | unknown>;

export interface ToolEvidence {
  tool_name: string;
  original_id: string;
  raw_class: string;
  start: number;
  end: number;
  score?: number | null;
  metadata?: JsonObject;
}

export interface DomainFeature {
  id?: string;
  name?: string;
  domain?: string;
  start?: number;
  end?: number;
  source?: string;
  score?: number;
}

export interface GeneFeature {
  locus_tag: string;
  gene_name?: string | null;
  product?: string | null;
  start: number;
  end: number;
  strand: number;
  function: string; // "core", "biosynthetic", "tailoring", "transport", "regulator", "other"
  is_core: boolean;
  is_tailoring?: boolean;
  ec_numbers?: string[];
  busco?: string[];
  pfam?: string[];
  interpro?: string[];
  kegg?: string[];
  eggnog?: string[];
  cog?: string[];
  go_terms?: string[];
  secreted?: string[];
  membrane?: string[];
  protease?: string[];
  cazyme?: string[];
  db_xrefs?: string[];
  annotations?: JsonObject;
  domains?: DomainFeature[];
  origins?: ToolEvidence[];
}

export interface MobilomeContext {
  is_starship_linked: boolean;
  element_id?: string | null;
  captain_gene?: string | null;
  captain_family?: string | null;
  distance_to_bgc: number;
  tir_boundaries?: [number, number] | null;
  tsd_sequence?: string | null;
  hgt_confidence?: number | null;
  cargo_genes?: string[];
}

export interface MibigHit {
  accession: string;
  description: string;
  similarity: number; // 0 - 100 percentage
  compound?: string;
  query_coverage?: number;
  reference_coverage?: number;
  jaccard_similarity?: number;
  matched_genes_count?: number;
  matched_mibig_count?: number;
  total_query_genes?: number;
  total_mibig_genes?: number;
  synteny_genes?: Array<{
    source_locus: string;
    target_locus: string;
    identity: number; // 0 - 100
  }>;
}

export interface ConsolidatedBGC {
  consolidated_id: string;
  scaffold: string;
  consensus_class: string;
  consensus_tier: 'High' | 'Medium' | 'Low' | string;
  max_start: number;
  max_end: number;
  organism?: string;
  strain?: string;
  cassis_boundaries?: [number, number] | null;
  genes: GeneFeature[];
  tool_predictions: ToolEvidence[];
  mobilome: MobilomeContext;
  gcf_id?: string | null;
  mibig_top_hit?: MibigHit | null;
  metadata?: JsonObject;
}

export interface MobilomeElementRecord {
  element_id: string;
  scaffold: string;
  start: number;
  end: number;
  strand?: number;
  captain_locus?: string;
  captain_family?: string;
  bgc_classes?: string[];
  dr_sequence?: string;
  cargo_genes?: string[];
  [key: string]: unknown;
}

export interface ConsolidatedSampleReport {
  sample_id: string;
  assembly_id: string;
  created_at: string;
  tools_detected: string[];
  total_consolidated_bgcs: number;
  tier_summary: Record<string, number>;
  class_summary: Record<string, number>;
  bgcs: ConsolidatedBGC[];
  mobilome_elements?: MobilomeElementRecord[];
  species?: string;
  strain?: string;
  organism?: string;
  taxonomy?: string[];
  tax_id?: string;
  metadata?: JsonObject;
}

export interface GcfNode {
  id: string;
  bgc_id: string;
  label: string;
  cluster_class: string;
  tier: string;
  scaffold: string;
  is_starship_linked: boolean;
  gcf_id: string;
  similarity_to_mibig: number;
  length_kb: number;
  tools_count: number;
}

export interface GcfEdge {
  source: string;
  target: string;
  weight: number; // 0 to 1
}

export interface GcfNetworkData {
  nodes: GcfNode[];
  edges: GcfEdge[];
}
