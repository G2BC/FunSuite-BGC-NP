# FungiBGC Consolidated Data Dictionary

This document provides a formal specification of the consolidated data schema output by Step 1 (`fungi_bgc_consolidated.json`), detailing all entities, fields, data types, constraints, and consensus scoring metrics.

---

## 1. Top-Level Entity: `ConsolidatedSampleReport`

The root object representing all consolidated biosynthetic gene cluster predictions and mobilome contexts for a fungal genome assembly.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `sample_id` | `string` | Yes | Unique identifier of the fungal sample / genome assembly (e.g., `GCF_000002655.1`). |
| `assembly_id` | `string \| null` | No | Accession or FASTA header of the source genome assembly. |
| `created_at` | `string` (ISO 8601) | Yes | UTC timestamp of ETL consolidation execution. |
| `tools_detected` | `list[string]` | Yes | List of Step 1 mining tools contributing predictions to this report. |
| `total_consolidated_bgcs` | `integer` | Yes | Total count of consolidated non-redundant super-BGCs ($N \ge 0$). |
| `tier_summary` | `dict[string, integer]` | Yes | Frequency of clusters grouped by consensus confidence tier (`High`, `Medium`, `Low`). |
| `class_summary` | `dict[string, integer]` | Yes | Frequency of clusters grouped by secondary metabolite product class. |
| `bgcs` | `list[ConsolidatedBGC]` | Yes | Array of consolidated BGC objects. |
| `mobilome_elements` | `list[object]` | No | Array of all raw Starship mobile genetic elements detected by Starfish. |
| `metadata` | `dict[string, any]` | No | Additional pipeline provenance, parameters, and environment logs. |

---

## 2. Core Entity: `ConsolidatedBGC`

Represents a merged biosynthetic gene cluster synthesized across overlapping tool predictions.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `consolidated_id` | `string` | Yes | Canonical cluster ID formatted as `BGC_{idx:03d}_{scaffold}`. |
| `scaffold` | `string` | Yes | Contig, scaffold, or chromosome identifier where the BGC is located. |
| `consensus_class` | `string` | Yes | Resolved secondary metabolite product class (e.g., `PKS`, `NRPS`, `Hybrid PKS-NRPS`, `Terpene`). |
| `consensus_tier` | `string` | Yes | Confidence tier assigned based on tool ensemble agreement (`High`, `Medium`, `Low`). |
| `max_start` | `integer` | Yes | Earliest 1-based genomic start coordinate across all agreeing tools ($\min_{t} start_t$). |
| `max_end` | `integer` | Yes | Furthest 1-based genomic end coordinate across all agreeing tools ($\max_{t} end_t$). |
| `cassis_boundaries` | `[integer, integer] \| null` | No | Promoter-motif delimited co-regulation island boundaries predicted by CASSIS. |
| `genes` | `list[GeneFeature]` | Yes | Consolidated CDS features located within the cluster span. |
| `tool_predictions` | `list[ToolEvidence]` | Yes | Lossless provenance of every individual tool prediction forming this cluster. |
| `mobilome` | `MobilomeContext` | Yes | Proximity and cargo association with Starfish Starship elements. |
| `gcf_id` | `string \| null` | No | Gene Cluster Family ID assigned by BiG-SCAPE 2. |
| `mibig_top_hit` | `MibigHit \| null` | No | Highest-scoring known cluster homolog from local MIBiG BLAST+. |
| `metadata` | `dict[string, any]` | No | Extra cluster metadata, tool counts, and cross-references. |

---

## 3. Sub-Entity: `GeneFeature`

Represents an individual protein-coding gene (CDS) located within a consolidated cluster.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `locus_tag` | `string` | Yes | Unique gene or CDS identifier (e.g., `AFUA_1G00970`). |
| `gene_name` | `string \| null` | No | Standard gene symbol if annotated (e.g., `gliP`, `pksCT`). |
| `product` | `string \| null` | No | Functional product description (e.g., `polyketide synthase`). |
| `start` | `integer` | Yes | 1-based genomic start position. |
| `end` | `integer` | Yes | 1-based genomic end position ($end \ge start$). |
| `strand` | `integer` | Yes | Transcription orientation ($+1$ for forward, $-1$ for reverse). |
| `function` | `string` | Yes | Functional role: `core`, `biosynthetic`, `tailoring`, `transport`, `regulator`, or `other`. |
| `is_core` | `boolean` | Yes | True if designated as a core biosynthetic enzyme by any mining tool. |
| `is_tailoring` | `boolean` | No | True if designated as an enzymatic tailoring / modifying gene. |
| `ec_numbers` | `list[string]` | No | Enzyme Commission identifiers (e.g., `2.3.1.-`). |
| `pfam` | `list[string]` | No | Annotated Pfam domain accessions (e.g., `PF00550`, `PF00109`). |
| `cazyme` | `list[string]` | No | Carbohydrate-Active Enzyme family designations (e.g., `GH18`, `AA9`). |
| `secreted` | `list[string]` | No | Secretion signal peptide annotations (SignalP). |
| `domains` | `list[object]` | No | Domain architectures identified across tools. |
| `origins` | `list[ToolEvidence]` | Yes | Provenance tracking which tools identified this gene. |

---

## 4. Sub-Entity: `MobilomeContext`

Details spatial and functional association with Starfish Starship giant mobile elements.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `is_starship_linked` | `boolean` | Yes | `true` if a Starship element resides within 50,000 bp of the BGC boundary. |
| `element_id` | `string \| null` | No | Identifier(s) of the proximal Starship transposon(s). |
| `captain_gene` | `string \| null` | No | Locus tag of the tyrosine recombinase captain enzyme. |
| `distance_to_bgc` | `integer` | Yes | Distance in base pairs to nearest BGC coordinate ($0$ if overlapping, $-1$ if unlinked). |
| `tir_boundaries` | `[integer, integer] \| null` | No | Terminal Inverted Repeat (TIR) coordinates `(start, end)` of the mobile element. |

---

## 5. Sub-Entity: `ToolEvidence`

Maintains lossless provenance under the suite's Zero Data Loss policy.

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `tool_name` | `string` | Yes | Name of the originating detection tool (e.g., `antiSMASH_8`, `f-BGM`, `starfish`). |
| `original_id` | `string` | Yes | Identifier assigned by the native tool (e.g., `region001`, `BGC_04`). |
| `raw_class` | `string` | Yes | Unmodified product classification assigned by the tool. |
| `start` | `integer` | Yes | 1-based start coordinate predicted by this tool. |
| `end` | `integer` | Yes | 1-based end coordinate predicted by this tool. |
| `score` | `float \| null` | No | Machine-learning or alignment confidence score ($0.0 \le score \le 1.0$). |
| `metadata` | `dict[string, any]` | No | Tool-specific metadata, core gene lists, and blast hits. |

---

## 6. Consensus Scoring Methodology

### A. comBGC Sweeping Window Clustering
1. **Grouping**: Predictions are partitioned by scaffold.
2. **Sorting**: Intervals on each scaffold are sorted ascendingly by start position ($O(N \log N)$).
3. **Linear Sweep**: An active cluster component is maintained with a running maximum end coordinate $curr\_max\_end$.
4. **Merge Criterion**: A new prediction $[start, end]$ is merged into the active cluster if:
   $$\text{overlap}(\text{cluster\_start}, curr\_max\_end, start, end) \ge \text{min\_overlap\_bp}$$
   *(Default: $\text{min\_overlap\_bp} = 1$)*.
5. **Boundary Expansion**:
   $$\text{max\_start} = \min_{p \in \text{cluster}} p.start, \quad \text{max\_end} = \max_{p \in \text{cluster}} p.end$$

### B. Consensus Tier Assignment
Confidence tiers reflect agreement across independent computational methodologies:
- **High Tier ($\ge 4$ tools)**: Supported by 4 or more distinct mining tools. High confidence for wet-lab validation.
- **Medium Tier ($2 - 3$ tools)**: Supported by 2 or 3 distinct mining tools.
- **Low Tier ($1$ tool)**: Novel or specialized cluster detected by a single standalone tool (e.g. Starfish-only mobilome cargo, CASSIS-only co-regulated island). Preserved under Zero Data Loss.

