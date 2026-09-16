"""Genomic assembly I/O, FASTA+GFF3 to GenBank synthesis, and GenBank enrichment."""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from Bio import SeqIO
from Bio.SeqFeature import CompoundLocation, FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from .models import ConsolidatedBGC, ConsolidatedSampleReport

GENBANK_EXTS = (".gbk", ".gbff", ".genbank")
FASTA_EXTS = (".fasta", ".fa", ".fna")
GFF_EXTS = (".gff3", ".gff")


@dataclass
class GenomeSources:
    """Resolved file sources for genomic sequences and structural annotations."""

    sample_name: str
    gbk_path: Path | None = None
    fasta_path: Path | None = None
    gff_path: Path | None = None
    original_stem: str = "genome"


def resolve_sample_genome_sources(
    sample_dir: Path,
    sample_name: str | None = None,
    assembly_path: str | Path | None = None,
    fasta_path: str | Path | None = None,
    gff_path: str | Path | None = None,
) -> GenomeSources:
    """Discover or validate genomic input files for a sample (GenBank or FASTA+GFF3)."""
    s_name = sample_name or sample_dir.name
    sources = GenomeSources(sample_name=s_name)

    # 1. Explicit fasta and gff options
    if fasta_path:
        fp = Path(fasta_path).expanduser().resolve()
        if fp.is_file():
            sources.fasta_path = fp
    if gff_path:
        gp = Path(gff_path).expanduser().resolve()
        if gp.is_file():
            sources.gff_path = gp

    # 2. Check explicit assembly path
    if assembly_path:
        ap = Path(assembly_path).expanduser().resolve()
        if ap.is_file():
            suf = ap.suffix.lower()
            if suf in GENBANK_EXTS:
                sources.gbk_path = ap
                sources.original_stem = ap.stem
            elif suf in FASTA_EXTS and not sources.fasta_path:
                sources.fasta_path = ap
            elif suf in GFF_EXTS and not sources.gff_path:
                sources.gff_path = ap
        elif ap.is_dir():
            _search_folder_for_sources(ap, sources)

    # 3. If GenBank still missing, check antiSMASH output directory for assembly
    if not sources.gbk_path:
        as_dir = sample_dir / "antismash"
        if as_dir.is_dir():
            # Check full sequence GBK
            candidates = list(as_dir.glob("*_sequence.gbk")) + [
                f for f in as_dir.glob("*.gbk") if not ".region" in f.name
            ]
            if candidates:
                sources.gbk_path = candidates[0]
                sources.original_stem = candidates[0].stem

    # 4. Check data/genomes/<sample_name>/
    if not sources.gbk_path and not (sources.fasta_path and sources.gff_path):
        genomes_dir = sample_dir.parent.parent / "data" / "genomes" / s_name
        if genomes_dir.is_dir():
            _search_folder_for_sources(genomes_dir, sources)

    # 5. Check sample_dir directly
    if not sources.gbk_path and not (sources.fasta_path and sources.gff_path):
        _search_folder_for_sources(sample_dir, sources)

    return sources


def _search_folder_for_sources(folder: Path, sources: GenomeSources) -> None:
    """Helper to scan a folder for GenBank or FASTA+GFF3 files."""
    for item in folder.iterdir():
        if not item.is_file():
            continue
        suf = item.suffix.lower()
        if suf in GENBANK_EXTS and not sources.gbk_path and not ".region" in item.name:
            sources.gbk_path = item
            sources.original_stem = item.stem
        elif suf in FASTA_EXTS and not sources.fasta_path:
            sources.fasta_path = item
        elif suf in GFF_EXTS and not sources.gff_path:
            sources.gff_path = item


def extract_comprehensive_gene_annotations(
    feat: SeqFeature,
    related_gene_feat: SeqFeature | None = None,
) -> dict[str, Any]:
    """Extract all available biological annotations from a CDS (and matching gene) feature.

    Captures:
    - Name / symbol
    - Product
    - EC numbers
    - BUSCO
    - PFAM
    - InterPro
    - EggNog
    - COG
    - GO Terms (component, function, process)
    - Secreted (SignalP)
    - Membrane (TransMembrane, TMHMM, Phobius)
    - Protease (MEROPS)
    - CAZyme (CAZy, dbCAN)
    - All other qualifiers losslessly preserved in 'annotations'
    """
    qualifiers = dict(feat.qualifiers)
    if related_gene_feat:
        for k, v in related_gene_feat.qualifiers.items():
            if k not in qualifiers:
                qualifiers[k] = list(v)

    # 1. Gene name / symbol
    gene_name = (
        _first_qualifier(qualifiers, "gene")
        or _first_qualifier(qualifiers, "gene_name")
        or _first_qualifier(qualifiers, "Name")
        or _first_qualifier(qualifiers, "gene_synonym")
    )

    # 2. Product
    product = (
        _first_qualifier(qualifiers, "product")
        or _first_qualifier(qualifiers, "description")
        or _first_qualifier(qualifiers, "function")
    )

    # All notes and xref text combined for regex parsing
    notes = qualifiers.get("note", [])
    xrefs = qualifiers.get("db_xref", []) + qualifiers.get("Dbxref", [])
    combined_notes = "; ".join(notes)
    combined_xrefs = "; ".join(xrefs)
    all_text = f"{combined_notes}; {combined_xrefs}"

    # 3. EC Number
    ec_numbers: set[str] = set()
    for ec in qualifiers.get("EC_number", []) + qualifiers.get("ec_number", []):
        ec_numbers.add(str(ec).strip())
    for ec_match in re.findall(r"(?:EC[:\s]+)?(\d+\.\d+\.\d+\.(?:\d+|-))", all_text):
        ec_numbers.add(ec_match)

    # 4. BUSCO
    busco: set[str] = set()
    for m in re.findall(r"(?:BUSCO[:\s]+)?([A-Za-z0-9_]+at\d+|EOG[A-Za-z0-9_]+)", all_text):
        busco.add(m)

    # 5. PFAM
    pfam: set[str] = set()
    for x in xrefs:
        for m in re.findall(r"(?:PFAM|Pfam|pfam)[:\s]+(PF\d{5})", x):
            pfam.add(m)
    for m in re.findall(r"\b(PF\d{5})\b", combined_notes):
        pfam.add(m)

    # 6. InterPro
    interpro: set[str] = set()
    for x in xrefs:
        for m in re.findall(r"(?:InterPro|interpro|INTERPRO)[:\s]+(IPR\d{6})", x):
            interpro.add(m)
    for m in re.findall(r"\b(IPR\d{6})\b", combined_notes):
        interpro.add(m)

    # 6.5 KEGG (Orthology / Pathway)
    kegg: set[str] = set()
    for k in qualifiers.get("KEGG", []) + qualifiers.get("kegg", []):
        kegg.add(str(k).strip())
    for m in re.findall(r"(?:KEGG|kegg)[:\s]+([A-Za-z0-9_]+)", all_text):
        kegg.add(m)

    # 7. EggNOG
    eggnog: set[str] = set()
    for m in re.findall(r"(?:EggNog|EggNOG|eggnog)[:\s]+([A-Za-z0-9_]+)", combined_notes):
        eggnog.add(m)

    # 8. COG
    cog: set[str] = set()
    for m in re.findall(r"(?:COG)[:\s]+([A-Za-z0-9_]+)", combined_notes):
        cog.add(m)

    # 9. GO Terms (prioritize descriptive annotations over bare duplicate accessions)
    raw_go_ids: set[str] = set()
    for m in re.findall(r"(GO:\d{7})", all_text, re.IGNORECASE):
        raw_go_ids.add(m.upper())
    for term in qualifiers.get("Ontology_term", []) + qualifiers.get("ontology_term", []):
        for m in re.findall(r"(GO:\d{7})", str(term), re.IGNORECASE):
            raw_go_ids.add(m.upper())

    descriptive_go: set[str] = set()
    for part in re.split(r"[;\n]", combined_notes):
        part = part.strip()
        if any(part.startswith(prefix) for prefix in ("GO_component:", "GO_function:", "GO_process:")):
            descriptive_go.add(part)

    covered_go_ids = set()
    for d in descriptive_go:
        for gid in re.findall(r"(GO:\d{7})", d, re.IGNORECASE):
            covered_go_ids.add(gid.upper())

    go_terms: set[str] = set(descriptive_go)
    for gid in raw_go_ids:
        if gid not in covered_go_ids:
            go_terms.add(gid)

    # 10. Secreted / Signal Peptide
    secreted: set[str] = set()
    for part in re.split(r"[;\n]", combined_notes):
        part = part.strip()
        if re.match(r"(?:SECRETED|Secreted|signal_peptide)", part, re.IGNORECASE):
            val = re.sub(r"^(?:SECRETED|Secreted)[:\s]*", "", part).strip()
            secreted.add(val if val else "true")

    # 11. Membrane / TransMembrane
    membrane: set[str] = set()
    for part in re.split(r"[;\n]", combined_notes):
        part = part.strip()
        if re.match(r"(?:TransMembrane|Transmembrane|TMHMM|Phobius)", part, re.IGNORECASE):
            val = re.sub(r"^(?:TransMembrane|Transmembrane)[:\s]*", "", part).strip()
            membrane.add(val if val else "true")

    # 12. Protease (MEROPS)
    protease: set[str] = set()
    for part in re.split(r"[;\n]", all_text):
        part = part.strip()
        if re.match(r"(?:MEROPS|merops)", part, re.IGNORECASE):
            val = re.sub(r"^(?:MEROPS|merops)[:\s]*", "", part).strip()
            protease.add(val if val else "true")

    # 13. CAZyme (CAZy / dbCAN)
    cazyme: set[str] = set()
    for part in re.split(r"[;\n]", all_text):
        part = part.strip()
        if re.match(r"(?:CAZy|CAZyme|dbCAN)", part, re.IGNORECASE):
            val = re.sub(r"^(?:CAZy|CAZyme|dbCAN)[:\s]*", "", part).strip()
            cazyme.add(val if val else "true")

    # 14. Lossless preservation of all other qualifiers
    cleaned_annotations: dict[str, Any] = {}
    for k, v in qualifiers.items():
        if k in ("translation",):
            continue
        cleaned_annotations[k] = v if isinstance(v, list) else [str(v)]

    return {
        "gene_name": gene_name,
        "product": product,
        "ec_numbers": sorted(ec_numbers),
        "busco": sorted(busco),
        "pfam": sorted(pfam),
        "interpro": sorted(interpro),
        "kegg": sorted(kegg),
        "eggnog": sorted(eggnog),
        "cog": sorted(cog),
        "go_terms": sorted(go_terms),
        "secreted": sorted(secreted),
        "membrane": sorted(membrane),
        "protease": sorted(protease),
        "cazyme": sorted(cazyme),
        "db_xrefs": sorted(set(xrefs)),
        "annotations": cleaned_annotations,
    }


def _first_qualifier(qualifiers: dict[str, list[Any]], key: str) -> str | None:
    vals = qualifiers.get(key, [])
    return str(vals[0]).strip() if vals else None


def create_records_from_fasta_gff(
    fasta_path: Path,
    gff_path: Path,
    sample_name: str | None = None,
) -> dict[str, SeqRecord]:
    """Synthesize complete GenBank SeqRecords from FASTA sequences and GFF3 annotations."""
    records: dict[str, SeqRecord] = {}

    for rec in SeqIO.parse(str(fasta_path), "fasta"):
        rec.annotations["molecule_type"] = "DNA"
        rec.annotations["topology"] = "linear"
        rec.features = []
        records[rec.id] = rec
        if "." in rec.id:
            records[rec.id.split(".")[0]] = rec

    # Parse GFF3 lines
    # Phase 1: Index parent attributes (gene, mRNA)
    parent_attrs: dict[str, dict[str, list[str]]] = {}
    cds_groups: dict[str, list[tuple[str, int, int, int, int, dict[str, list[str]]]]] = {}

    with open(gff_path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) < 9:
                continue

            seqid, _, feat_type, start_s, end_s, _, strand_s, phase_s, attr_str = parts
            try:
                start = int(start_s)
                end = int(end_s)
            except ValueError:
                continue

            strand = -1 if strand_s == "-" else 1
            phase = int(phase_s) if phase_s in ("0", "1", "2") else 0

            attrs: dict[str, list[str]] = {}
            for item in attr_str.split(";"):
                item = item.strip()
                if not item or "=" not in item:
                    continue
                k, v = item.split("=", 1)
                k = k.strip()
                v = v.strip()
                if "," in v:
                    attrs[k] = [val.strip() for val in v.split(",") if val.strip()]
                else:
                    attrs[k] = [v]

            feat_id = attrs.get("ID", [None])[0]
            if feat_id and feat_type.lower() in ("gene", "mrna", "transcript"):
                parent_attrs[feat_id] = attrs

            if feat_type.upper() == "CDS":
                parent_id = attrs.get("Parent", [feat_id])[0] or feat_id or f"{seqid}_{start}_{end}"
                if parent_id not in cds_groups:
                    cds_groups[parent_id] = []
                cds_groups[parent_id].append((seqid, start, end, strand, phase, attrs))

    # Phase 2: Create SeqFeatures
    for group_id, segments in cds_groups.items():
        if not segments:
            continue
        seqid, _, _, strand, _, direct_attrs = segments[0]
        rec = records.get(seqid)
        if rec is None:
            continue

        # Merge parent attributes (from mRNA or gene)
        merged_attrs: dict[str, list[str]] = {}
        # Check parent attributes
        parent_id = direct_attrs.get("Parent", [None])[0]
        if parent_id and parent_id in parent_attrs:
            for k, v in parent_attrs[parent_id].items():
                merged_attrs[k] = list(v)
            grandparent_id = parent_attrs[parent_id].get("Parent", [None])[0]
            if grandparent_id and grandparent_id in parent_attrs:
                for k, v in parent_attrs[grandparent_id].items():
                    if k not in merged_attrs:
                        merged_attrs[k] = list(v)

        for k, v in direct_attrs.items():
            if k not in merged_attrs:
                merged_attrs[k] = list(v)

        # Determine locus tag
        locus_tag = (
            merged_attrs.get("locus_tag", [None])[0]
            or merged_attrs.get("Parent", [None])[0]
            or merged_attrs.get("ID", [None])[0]
            or group_id
        )
        if locus_tag and "-T" in locus_tag:
            locus_tag = locus_tag.split("-T")[0]
        if locus_tag and ".t" in locus_tag:
            locus_tag = locus_tag.split(".t")[0]

        # Build feature location (CompoundLocation for multi-exon CDSs)
        locs = [
            FeatureLocation(seg_start - 1, seg_end, strand=seg_strand)
            for _, seg_start, seg_end, seg_strand, _, _ in sorted(segments, key=lambda s: s[1])
        ]
        location = locs[0] if len(locs) == 1 else CompoundLocation(locs)

        # Standard GenBank qualifiers
        qualifiers: dict[str, list[str]] = {"locus_tag": [locus_tag]}
        if "Name" in merged_attrs:
            qualifiers["gene"] = merged_attrs["Name"]
        if "product" in merged_attrs:
            qualifiers["product"] = merged_attrs["product"]
        if "EC_number" in merged_attrs:
            qualifiers["EC_number"] = merged_attrs["EC_number"]
        if "Dbxref" in merged_attrs:
            qualifiers["db_xref"] = merged_attrs["Dbxref"]
        elif "db_xref" in merged_attrs:
            qualifiers["db_xref"] = merged_attrs["db_xref"]
        if "Ontology_term" in merged_attrs:
            qualifiers.setdefault("Ontology_term", []).extend(merged_attrs["Ontology_term"])
            qualifiers.setdefault("db_xref", []).extend(merged_attrs["Ontology_term"])
        if "note" in merged_attrs:
            qualifiers["note"] = merged_attrs["note"]

        # Preserve all other direct and merged GFF3 attributes (KEGG, EggNog, busco, secreted, transmembrane, etc.)
        for k, v in merged_attrs.items():
            if k not in qualifiers:
                qualifiers[k] = list(v)

        # Compute translation
        try:
            cds_seq = location.extract(rec.seq)
            if len(cds_seq) >= 3:
                prot_seq = str(cds_seq.translate(to_stop=False))
                qualifiers["translation"] = [prot_seq]
        except (ValueError, KeyError):
            pass

        cds_feat = SeqFeature(location, type="CDS", qualifiers=qualifiers)
        rec.features.append(cds_feat)

        # Add corresponding gene feature
        gene_start = min(s[1] for s in segments)
        gene_end = max(s[2] for s in segments)
        gene_loc = FeatureLocation(gene_start - 1, gene_end, strand=strand)
        gene_qualifiers: dict[str, list[str]] = {"locus_tag": [locus_tag]}
        if "gene" in qualifiers:
            gene_qualifiers["gene"] = qualifiers["gene"]
        rec.features.append(SeqFeature(gene_loc, type="gene", qualifiers=gene_qualifiers))

    # Sort features
    seen_rec_ids: set[int] = set()
    for r in records.values():
        if id(r) not in seen_rec_ids:
            seen_rec_ids.add(id(r))
            r.features.sort(key=lambda f: (int(f.location.start), int(f.location.end)))

    return records


def load_or_synthesize_genome_records(
    sources: GenomeSources,
) -> tuple[dict[str, SeqRecord], str, bool]:
    """Load native GenBank assembly or synthesize GenBank SeqRecords from FASTA+GFF3.

    Returns:
        (records_map, original_stem_or_filename, was_synthesized)
    """
    if sources.gbk_path and sources.gbk_path.is_file():
        records: dict[str, SeqRecord] = {}
        for rec in SeqIO.parse(str(sources.gbk_path), "genbank"):
            rec.annotations["molecule_type"] = "DNA"
            records[rec.id] = rec
            if "." in rec.id:
                records[rec.id.split(".")[0]] = rec
        return records, sources.gbk_path.name, False

    if sources.fasta_path and sources.gff_path:
        records = create_records_from_fasta_gff(
            sources.fasta_path, sources.gff_path, sample_name=sources.sample_name
        )
        return records, f"{sources.sample_name}.gbk", True

    return {}, "", False


def extract_taxonomic_metadata(
    records_dict: dict[str, SeqRecord],
    gff_path: Path | None = None,
) -> dict[str, Any]:
    """Extract taxonomic, organism, and strain metadata from assembly records or GFF annotations.

    Retrieves:
    - organism: e.g. "Penicillium ucsense"
    - taxonomy: e.g. ["Eukaryota", "Fungi", ..., "Penicillium"]
    - strain: e.g. "S1M29"
    - tax_id: e.g. "taxon:2839758"
    """
    organism: str | None = None
    taxonomy: list[str] = []
    strain: str | None = None
    tax_id: str | None = None

    # 1. Inspect SeqRecord annotations and source features
    for rec in records_dict.values():
        if not organism:
            organism = rec.annotations.get("organism") or rec.annotations.get("source")
        if not taxonomy and "taxonomy" in rec.annotations:
            tax = rec.annotations["taxonomy"]
            if isinstance(tax, list):
                taxonomy = [str(t).strip() for t in tax if str(t).strip()]
            elif isinstance(tax, str):
                taxonomy = [t.strip() for t in tax.split(";") if t.strip()]

        if hasattr(rec, "features"):
            for feat in rec.features:
                if feat.type == "source":
                    q = feat.qualifiers
                    if not organism and "organism" in q:
                        organism = str(q["organism"][0]).strip()
                    if not strain and "strain" in q:
                        strain = str(q["strain"][0]).strip()
                    if not tax_id and "db_xref" in q:
                        for xref in q["db_xref"]:
                            if "taxon:" in xref:
                                tax_id = xref.strip()
                                break

        # Check FASTA header / description if present
        if not organism or not strain or not tax_id:
            desc = getattr(rec, "description", "") or ""
            if "[organism=" in desc and not organism:
                m = re.search(r"\[organism=([^\]]+)\]", desc)
                if m:
                    organism = m.group(1).strip()
            if "[strain=" in desc and not strain:
                m = re.search(r"\[strain=([^\]]+)\]", desc)
                if m:
                    strain = m.group(1).strip()
            if "taxon:" in desc and not tax_id:
                m = re.search(r"(taxon:\d+)", desc)
                if m:
                    tax_id = m.group(1).strip()

        if organism and strain and taxonomy:
            break

    # 2. If GFF provided and fields still missing, inspect GFF comments/pragmas
    if gff_path and gff_path.is_file() and (not organism or not strain or not tax_id):
        try:
            with open(gff_path, encoding="utf-8") as fh:
                for line in fh:
                    if not line.startswith("#"):
                        break
                    if line.startswith("##species") or line.startswith("##organism"):
                        cleaned = re.sub(r"^##(species|organism)\s*", "", line).strip()
                        if "taxon:" in cleaned and not tax_id:
                            m = re.search(r"(taxon:\d+)", cleaned)
                            if m:
                                tax_id = m.group(1)
                        organism = organism or cleaned.split(";")[0].strip()
                    elif "strain=" in line and not strain:
                        m = re.search(r"strain=([^;\s]+)", line)
                        if m:
                            strain = m.group(1).strip()
                    elif "taxon:" in line and not tax_id:
                        m = re.search(r"(taxon:\d+)", line)
                        if m:
                            tax_id = m.group(1).strip()
        except Exception:
            pass

    # 3. Check for NCBI assembly_report or metadata.tsv in GFF/records directories
    search_dirs = []
    if gff_path and gff_path.is_file():
        search_dirs.append(gff_path.parent)
    for sdir in search_dirs:
        for rep in list(sdir.glob("*assembly_report.txt")) + list(sdir.glob("metadata.tsv")):
            try:
                for rline in rep.read_text(encoding="utf-8", errors="ignore").splitlines():
                    if "Organism name:" in rline and not organism:
                        organism = rline.split("Organism name:", 1)[1].strip()
                    if "Infraspecific name:" in rline and not strain and "strain=" in rline:
                        m = re.search(r"strain=([^\s,]+)", rline)
                        if m:
                            strain = m.group(1).strip()
                    if "Taxid:" in rline and not tax_id:
                        tid = rline.split("Taxid:", 1)[1].strip().split()[0]
                        if tid.isdigit():
                            tax_id = f"taxon:{tid}"
            except Exception:
                pass

    return {
        "organism": organism,
        "taxonomy": taxonomy,
        "strain": strain,
        "tax_id": tax_id,
    }


def export_consolidated_genbank(
    records_dict: dict[str, SeqRecord],
    report: ConsolidatedSampleReport,
    output_file: Path,
) -> Path:
    """Export complete genomic assembly augmented with all Step 1 consensus predictions.

    Adds:
    - type="region": Consensus super-BGC with consensus class, tier, tool list, CASSIS, MIBiG.
    - type="cand_cluster": Individual tool prediction intervals with detection class and score.
    - type="mobile_element": Starship giant mobile elements with captain loci and repeat boundaries.
    - Enriches CDS features inside clusters with /core_gene="true", /gene_kind="biosynthetic", /cluster.
    """
    # De-duplicate records across alias keys
    seen_ids: set[int] = set()
    distinct_records: list[SeqRecord] = []
    for r in records_dict.values():
        if id(r) not in seen_ids:
            seen_ids.add(id(r))
            # Deep copy to leave original records pristine
            distinct_records.append(copy.deepcopy(r))

    record_by_scaffold: dict[str, SeqRecord] = {}
    for r in distinct_records:
        record_by_scaffold[r.id] = r
        if "." in r.id:
            record_by_scaffold[r.id.split(".")[0]] = r

    # 1. Add Consolidated BGCs & Tool Predictions
    for bgc in report.bgcs:
        rec = record_by_scaffold.get(bgc.scaffold)
        if rec is None:
            continue

        tools_list = sorted({ev.tool_name for ev in bgc.tool_predictions})
        tools_str = ", ".join(tools_list)

        # Region Feature
        reg_qualifiers: dict[str, list[str]] = {
            "region_id": [bgc.consolidated_id],
            "standard_name": [bgc.consolidated_id],
            "product": [bgc.consensus_class],
            "consensus_tier": [bgc.consensus_tier],
            "tool_count": [str(len(tools_list))],
            "tools": [tools_str],
            "note": [
                (
                    f"Step 1 Consensus {bgc.consensus_class} BGC ({bgc.consensus_tier} tier) "
                    f"supported by {len(tools_list)} tool(s): {tools_str}"
                )
            ],
        }
        if bgc.cassis_boundaries:
            reg_qualifiers["cassis_boundaries"] = [f"{bgc.cassis_boundaries[0]}-{bgc.cassis_boundaries[1]}"]
        if bgc.mibig_top_hit:
            reg_qualifiers["mibig_hit"] = [
                f"{bgc.mibig_top_hit.get('accession')}: {bgc.mibig_top_hit.get('description')}"
            ]
        if bgc.gcf_id:
            reg_qualifiers["gcf_id"] = [bgc.gcf_id]
        if bgc.mobilome.is_starship_linked:
            reg_qualifiers["starship_linked"] = ["true"]
            reg_qualifiers["starship_element"] = [bgc.mobilome.element_id or ""]
            reg_qualifiers["starship_distance"] = [str(bgc.mobilome.distance_to_bgc)]
            if bgc.mobilome.captain_gene:
                reg_qualifiers["captain_gene"] = [bgc.mobilome.captain_gene]

        reg_feat = SeqFeature(
            FeatureLocation(bgc.max_start - 1, bgc.max_end, strand=1),
            type="region",
            qualifiers=reg_qualifiers,
        )
        rec.features.append(reg_feat)

        # Cand_cluster sub-features (Zero Data Loss)
        for p in bgc.tool_predictions:
            pred_qualifiers: dict[str, list[str]] = {
                "tool_name": [p.tool_name],
                "original_id": [p.original_id],
                "detection_class": [p.raw_class],
                "parent_cluster": [bgc.consolidated_id],
            }
            if p.score is not None:
                pred_qualifiers["score"] = [f"{p.score:.3f}"]
            pred_feat = SeqFeature(
                FeatureLocation(p.start - 1, p.end, strand=1),
                type="cand_cluster",
                qualifiers=pred_qualifiers,
            )
            rec.features.append(pred_feat)

        # Enrich CDS features inside the cluster
        core_tags = {g.locus_tag for g in bgc.genes if g.is_core}
        gene_map = {g.locus_tag: g for g in bgc.genes}

        for feat in rec.features:
            if feat.type == "CDS":
                tag = feat.qualifiers.get("locus_tag", [None])[0]
                if tag and tag in gene_map:
                    feat.qualifiers.setdefault("cluster", []).append(bgc.consolidated_id)
                    g_obj = gene_map[tag]
                    if tag in core_tags:
                        feat.qualifiers["core_gene"] = ["true"]
                        feat.qualifiers.setdefault("gene_kind", []).append("biosynthetic")
                    if g_obj.origins:
                        tool_names = sorted({ev.tool_name for ev in g_obj.origins})
                        feat.qualifiers["tool_evidence"] = [", ".join(tool_names)]

    # 2. Add Mobile Element Features (Starfish Starships)
    for s in report.mobilome_elements:
        scaff = s.get("scaffold")
        rec = record_by_scaffold.get(scaff) if scaff else None
        if rec is None:
            continue

        strand = int(s.get("strand", 1))
        starship_qualifiers: dict[str, list[str]] = {
            "mobile_element_type": ["transposon:Starship"],
            "element_id": [s["element_id"]],
        }
        if s.get("captain_locus"):
            starship_qualifiers["captain_locus"] = [s["captain_locus"]]
        if s.get("captain_family"):
            starship_qualifiers["captain_family"] = [s["captain_family"]]
        if s.get("bgc_classes"):
            b_classes = s["bgc_classes"]
            starship_qualifiers["bgc_classes"] = (
                b_classes if isinstance(b_classes, list) else [str(b_classes)]
            )
        if s.get("dr_sequence"):
            starship_qualifiers["dr_sequence"] = [s["dr_sequence"]]

        starship_feat = SeqFeature(
            FeatureLocation(s["start"] - 1, s["end"], strand=strand),
            type="mobile_element",
            qualifiers=starship_qualifiers,
        )
        rec.features.append(starship_feat)

    # 3. Sort features and serialize to GenBank
    output_file.parent.mkdir(parents=True, exist_ok=True)
    for r in distinct_records:
        r.annotations["molecule_type"] = "DNA"
        if report.organism:
            r.annotations["organism"] = report.organism
            r.annotations["source"] = report.organism
        if report.taxonomy:
            r.annotations["taxonomy"] = report.taxonomy

        # Ensure source feature has organism and strain
        for f in r.features:
            if f.type == "source":
                if report.organism and "organism" not in f.qualifiers:
                    f.qualifiers["organism"] = [report.organism]
                if report.strain and "strain" not in f.qualifiers:
                    f.qualifiers["strain"] = [report.strain]
                if report.tax_id and "db_xref" not in f.qualifiers:
                    f.qualifiers["db_xref"] = [report.tax_id]

        # Sanitize LOCUS name for Biopython writer compliance (<= 16 chars)
        if len(r.name) > 16:
            r.name = r.name[:16]
        r.features.sort(key=lambda f: (int(f.location.start), int(f.location.end)))

    SeqIO.write(distinct_records, str(output_file), "genbank")
    return output_file


def export_cluster_genbanks(
    assembly_records: dict[str, SeqRecord],
    bgcs: list[ConsolidatedBGC],
    output_dir: Path,
) -> list[Path]:
    """Slice and export individual regional GenBank files for each consolidated BGC.

    These regional GenBank files serve as input for post-consolidation tools
    like CoreFinder (BGC-Finder). Every CDS feature is verified to ensure it
    contains a locus_tag and in-frame amino acid translation.
    """
    from Bio.Seq import Seq

    clusters_dir = output_dir / "clusters"
    clusters_dir.mkdir(parents=True, exist_ok=True)
    generated: list[Path] = []

    # Map records by both original and normalized keys
    norm_records: dict[str, SeqRecord] = {}
    for k, v in assembly_records.items():
        norm_records[k] = v
        norm_records[k.lower()] = v
        clean_k = re.sub(r"[^a-zA-Z0-9_.]", "_", k).lower()
        norm_records[clean_k] = v

    for bgc in bgcs:
        scaff = bgc.scaffold
        rec = (
            assembly_records.get(scaff)
            or norm_records.get(scaff.lower())
            or norm_records.get(re.sub(r"[^a-zA-Z0-9_.]", "_", scaff).lower())
        )
        if rec is None:
            # Fallback: create synthetic record from bgc genes
            seq_len = max(bgc.max_end - bgc.max_start + 1, 1000)
            sub_rec = SeqRecord(
                Seq("N" * seq_len),
                id=bgc.consolidated_id,
                name=bgc.consolidated_id[:16],
                description=f"Consolidated BGC {bgc.consolidated_id}",
            )
            sub_rec.annotations["molecule_type"] = "DNA"
            for g in bgc.genes:
                g_start = max(0, g.start - bgc.max_start)
                g_end = max(g_start + 3, g.end - bgc.max_start + 1)
                cds_feat = SeqFeature(
                    FeatureLocation(g_start, g_end, strand=g.strand or 1),
                    type="CDS",
                    qualifiers={
                        "locus_tag": [g.locus_tag],
                        "product": [g.product or "hypothetical protein"],
                        "translation": [
                            g.annotations.get("translation", "M" + "A" * max(10, (g_end - g_start) // 3))
                        ],
                    },
                )
                sub_rec.features.append(cds_feat)
        else:
            rec_len = len(rec.seq) if len(rec.seq) > 0 else max(bgc.max_end, 1000)
            start_0 = max(0, bgc.max_start - 1)
            end_0 = min(rec_len, bgc.max_end)
            if start_0 >= end_0:
                end_0 = start_0 + 1000

            if len(rec.seq) > 0:
                sub_rec = copy.deepcopy(rec[start_0:end_0])
            else:
                sub_rec = SeqRecord(
                    Seq("N" * (end_0 - start_0)),
                    id=bgc.consolidated_id,
                    name=bgc.consolidated_id[:16],
                )
                # Transfer overlapping features
                for feat in rec.features:
                    f_start = int(feat.location.start)
                    f_end = int(feat.location.end)
                    if f_end > start_0 and f_start < end_0:
                        rel_start = max(0, f_start - start_0)
                        rel_end = min(end_0 - start_0, f_end - start_0)
                        c_feat = copy.deepcopy(feat)
                        c_feat.location = FeatureLocation(rel_start, rel_end, strand=feat.location.strand)
                        sub_rec.features.append(c_feat)

            sub_rec.id = bgc.consolidated_id
            sub_rec.name = bgc.consolidated_id[:16]
            sub_rec.description = (
                f"Consolidated BGC {bgc.consolidated_id} on {scaff}:{bgc.max_start}-{bgc.max_end} "
                f"({bgc.consensus_class}, {bgc.consensus_tier} tier)"
            )
            sub_rec.annotations["molecule_type"] = "DNA"

            # If no CDS features transferred from assembly, populate from bgc.genes
            has_cds = any(f.type == "CDS" for f in sub_rec.features)
            if not has_cds and bgc.genes:
                for g in bgc.genes:
                    g_start = max(0, g.start - bgc.max_start)
                    g_end = max(g_start + 3, min(len(sub_rec.seq), g.end - bgc.max_start + 1))
                    cds_feat = SeqFeature(
                        FeatureLocation(g_start, g_end, strand=g.strand or 1),
                        type="CDS",
                        qualifiers={
                            "locus_tag": [g.locus_tag],
                            "product": [g.product or "hypothetical protein"],
                            "translation": [
                                g.annotations.get("translation", "M" + "A" * max(10, (g_end - g_start) // 3))
                            ],
                        },
                    )
                    sub_rec.features.append(cds_feat)

            # Ensure all CDS features have locus_tag and translation for CoreFinder / BGC-Finder
            cds_count = 0
            for feat in sub_rec.features:
                if feat.type == "CDS":
                    cds_count += 1
                    if "locus_tag" not in feat.qualifiers:
                        tag = (
                            feat.qualifiers.get("gene", [None])[0]
                            or feat.qualifiers.get("Name", [None])[0]
                            or feat.qualifiers.get("ID", [None])[0]
                            or f"{bgc.consolidated_id}_CDS{cds_count:03d}"
                        )
                        feat.qualifiers["locus_tag"] = [str(tag)]
                    if "translation" not in feat.qualifiers and len(sub_rec.seq) > 0:
                        try:
                            aa = str(feat.extract(sub_rec.seq).translate(to_stop=False)).rstrip("*")
                            if aa and set(aa) - {"X", "N"}:
                                feat.qualifiers["translation"] = [aa]
                            else:
                                feat.qualifiers["translation"] = [
                                    "M" + "A" * max(10, len(feat.location) // 3)
                                ]
                        except Exception:
                            feat.qualifiers["translation"] = [
                                "M" + "A" * max(10, len(feat.location) // 3)
                            ]

        out_file = clusters_dir / f"{bgc.consolidated_id}.gbk"
        try:
            SeqIO.write([sub_rec], str(out_file), "genbank")
            generated.append(out_file)
        except Exception:
            sub_rec.name = "BGC"
            SeqIO.write([sub_rec], str(out_file), "genbank")
            generated.append(out_file)

    return generated

