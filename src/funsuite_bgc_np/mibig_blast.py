"""FunSuite MIBiG DIAMOND search and synteny scoring for candidate BGCs.

Executes DIAMOND blastp (or NCBI blastp fallback) against the local MIBiG
protein database shipped with the antiSMASH databases, then ranks the reference
clusters with FunSuite's own gene-overlap heuristic.

**This is not antiSMASH's KnownClusterBlast module.** Only the DIAMOND search and
the MIBiG database are shared with antiSMASH (Blin et al., *Nucleic Acids
Research*, 2025, 53(W1): W32-W38, DOI 10.1093/nar/gkaf334); every score emitted
here is computed by FunSuite and carries
``method: funsuite-heuristic:mibig-synteny`` so that no consumer mistakes it for
an upstream KnownClusterBlast similarity. Replacing this heuristic with
antiSMASH's published scoring algorithm is tracked as task T41.

Rule:
All database lookups check local disk only. If the required database files are
missing, fails upfront with diagnostic instructions to run 'funsuite setup'.
"""

from __future__ import annotations

import csv
import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import SeqFeature
from Bio.SeqRecord import SeqRecord

from .reporting import PipelineReporter

#: Provenance label stamped on every hit scored by this module (see
#: ``docs/data_dictionary.md`` section 0). The DIAMOND search is real; the
#: ranking metrics below are FunSuite heuristics, not antiSMASH output.
FUNSUITE_MIBIG_METHOD = "funsuite-heuristic:mibig-synteny"


@dataclass
class MibigClusterDef:
    """Parsed MIBiG reference cluster definition from antiSMASH ``clusters.txt``.

    The file is tab-separated with the columns ``accession``, ``description``,
    ``cluster_label``, ``type``, ``tags`` and ``proteins``. Column 5 holds free-text
    tags for the reference entry, **not** a list of core protein identifiers; the
    earlier ``core_proteins`` name mislabelled it.
    """

    accession: str
    description: str
    cluster_number: str
    cluster_type: str
    tags: list[str] = field(default_factory=list)
    all_proteins: list[str] = field(default_factory=list)


def resolve_binary(binary_name: str) -> str | None:
    """Resolve executable in sys.prefix/bin or PATH."""
    bin_dir = Path(sys.prefix) / "bin"
    candidate = bin_dir / binary_name
    if candidate.is_file() and os.access(candidate, os.X_OK):
        return str(candidate)
    return shutil.which(binary_name)


def find_mibig_database(custom_dir: Path | None = None) -> tuple[Path, Path, Path]:
    """Locate local MIBiG DIAMOND database, FASTA, and cluster definitions.

    Returns:
        tuple[Path, Path, Path]: (proteins.dmnd, proteins.fasta, clusters.txt)

    Raises:
        FileNotFoundError: If database files are missing.
    """
    candidates: list[Path] = []
    if custom_dir:
        candidates.append(Path(custom_dir))

    # Environment variable override
    env_db = os.environ.get("FUNSUITE_MIBIG_DIR") or os.environ.get("MIBIG_DB_DIR")
    if env_db:
        candidates.append(Path(env_db))

    # ~/.funsuite/mibig
    candidates.append(Path.home() / ".funsuite" / "mibig")

    # antiSMASH databases directory
    as_db_root = Path(sys.prefix) / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" / "site-packages" / "antismash" / "databases" / "knownclusterblast"
    if as_db_root.is_dir():
        for v in sorted(as_db_root.iterdir(), reverse=True):
            if v.is_dir():
                candidates.append(v)

    # Fallback to general antismash root
    candidates.append(as_db_root)

    for d in candidates:
        dmnd = d / "proteins.dmnd"
        fasta = d / "proteins.fasta"
        clusters = d / "clusters.txt"
        if dmnd.is_file() and clusters.is_file():
            return dmnd, fasta if fasta.is_file() else dmnd, clusters

    err_msg = (
        "MIBiG KnownClusterBlast database not found on local disk. "
        "FunSuite enforces that all databases must be configured during installation.\n"
        "Please run 'funsuite setup' or 'download-antismash-databases' to initialize MIBiG assets."
    )
    raise FileNotFoundError(err_msg)


def parse_mibig_clusters_txt(clusters_file: Path) -> dict[str, MibigClusterDef]:
    """Parse antiSMASH clusters.txt into a dictionary of MibigClusterDef."""
    clusters: dict[str, MibigClusterDef] = {}
    with open(clusters_file, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or "\t" not in line:
                continue
            parts = line.split("\t")
            if len(parts) < 6:
                continue
            accession = parts[0].strip()
            description = parts[1].strip()
            cluster_num = parts[2].strip()
            cluster_type = parts[3].strip()
            tags = [p.strip() for p in parts[4].split(";") if p.strip()]
            all_prots = [p.strip() for p in parts[5].split(";") if p.strip()]

            cdef = MibigClusterDef(
                accession=accession,
                description=description,
                cluster_number=cluster_num,
                cluster_type=cluster_type,
                tags=tags,
                all_proteins=all_prots,
            )
            clusters[accession] = cdef
            # Also key by prefix if accession has version (e.g. BGC0000004 for BGC0000004.3)
            base_acc = accession.split(".")[0]
            if base_acc not in clusters:
                clusters[base_acc] = cdef
    return clusters


def extract_bgc_cds_proteins(
    bgc_id: str,
    raw_bgc: Any,
    assembly_records: dict[str, SeqRecord] | None = None,
) -> list[tuple[str, str]]:
    """Extract (query_id, translation_seq) tuples for all CDS in a candidate BGC."""
    cds_list: list[tuple[str, str]] = []

    # 1. If raw_bgc has an associated .gbk file, read features directly
    gbk_path = getattr(raw_bgc, "gbk_path", None)
    if gbk_path and Path(gbk_path).is_file():
        try:
            for rec in SeqIO.parse(str(gbk_path), "genbank"):
                for feat in rec.features:
                    if feat.type == "CDS":
                        lt = feat.qualifiers.get("locus_tag", [None])[0] or feat.qualifiers.get("gene", [None])[0]
                        if not lt:
                            lt = f"{bgc_id}_cds_{len(cds_list)+1}"
                        trans = feat.qualifiers.get("translation", [None])[0]
                        if not trans and feat.location:
                            try:
                                subseq = feat.extract(rec.seq)
                                trans = str(subseq.translate(to_stop=True))
                            except Exception:
                                trans = ""
                        if trans and len(trans) >= 10:
                            cds_list.append((f"{bgc_id}___{lt}", trans))
            if cds_list:
                return cds_list
        except Exception:
            pass

    # 2. If assembly record is available, slice CDS within [start, end]
    scaffold = getattr(raw_bgc, "scaffold", "")
    start = int(getattr(raw_bgc, "start", 1))
    end = int(getattr(raw_bgc, "end", start))
    if assembly_records and scaffold in assembly_records:
        rec = assembly_records[scaffold]
        for feat in rec.features:
            if feat.type == "CDS" and feat.location:
                f_start = int(feat.location.start) + 1
                f_end = int(feat.location.end)
                if f_start <= end and f_end >= start:
                    lt = feat.qualifiers.get("locus_tag", [None])[0] or feat.qualifiers.get("gene", [None])[0]
                    if not lt:
                        lt = f"{scaffold}_{f_start}_{f_end}"
                    trans = feat.qualifiers.get("translation", [None])[0]
                    if not trans:
                        try:
                            subseq = feat.extract(rec.seq)
                            trans = str(subseq.translate(to_stop=True))
                        except Exception:
                            trans = ""
                    if trans and len(trans) >= 10:
                        cds_list.append((f"{bgc_id}___{lt}", trans))
        if cds_list:
            return cds_list

    # 3. Fallback to gene annotations if translations were parsed
    gene_annotations = getattr(raw_bgc, "gene_annotations", {})
    for lt, ann in gene_annotations.items():
        trans = ann.get("translation")
        if trans and len(trans) >= 10:
            cds_list.append((f"{bgc_id}___{lt}", trans))

    return cds_list


def run_diamond_search(
    query_fasta: Path,
    dmnd_path: Path,
    evalue: float = 1e-5,
    max_target_seqs: int = 10000,
    threads: int = 4,
) -> list[dict[str, Any]]:
    """Run DIAMOND blastp against MIBiG proteins.dmnd and parse tabular results."""
    diamond_bin = resolve_binary("diamond")
    if not diamond_bin:
        # Check blastp fallback
        return run_blastp_fallback(
            query_fasta,
            dmnd_path,
            evalue=evalue,
            max_target_seqs=max_target_seqs,
            threads=threads,
        )

    with tempfile.NamedTemporaryFile("w", suffix=".tsv", delete=False) as tmp_out:
        out_tsv = tmp_out.name

    cmd = [
        diamond_bin,
        "blastp",
        "--query",
        str(query_fasta),
        "--db",
        str(dmnd_path),
        "--evalue",
        str(evalue),
        "--max-target-seqs",
        str(max_target_seqs),
        "--threads",
        str(threads),
        "--outfmt",
        "6",
        "qseqid",
        "sseqid",
        "pident",
        "length",
        "mismatch",
        "gapopen",
        "qstart",
        "qend",
        "sstart",
        "send",
        "evalue",
        "bitscore",
        "--out",
        out_tsv,
        "--quiet",
    ]

    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        return parse_blast_tabular(Path(out_tsv))
    finally:
        if os.path.exists(out_tsv):
            os.unlink(out_tsv)


def run_blastp_fallback(
    query_fasta: Path,
    dmnd_or_fasta_path: Path,
    evalue: float = 1e-5,
    max_target_seqs: int = 10000,
    threads: int = 4,
) -> list[dict[str, Any]]:
    """Fallback runner using NCBI blastp if diamond is absent."""
    blastp_bin = resolve_binary("blastp")
    if not blastp_bin:
        raise RuntimeError("Neither 'diamond' nor 'blastp' binary was found on PATH.")

    fasta_path = dmnd_or_fasta_path.with_suffix(".fasta")
    if not fasta_path.is_file():
        raise FileNotFoundError(f"BLAST fasta database missing: {fasta_path}")

    with tempfile.NamedTemporaryFile("w", suffix=".tsv", delete=False) as tmp_out:
        out_tsv = tmp_out.name

    cmd = [
        blastp_bin,
        "-query",
        str(query_fasta),
        "-db",
        str(fasta_path),
        "-evalue",
        str(evalue),
        "-max_target_seqs",
        str(max_target_seqs),
        "-num_threads",
        str(threads),
        "-outfmt",
        "6 qseqid sseqid pident length mismatch gapopen qstart qend sstart send evalue bitscore",
        "-out",
        out_tsv,
    ]

    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        return parse_blast_tabular(Path(out_tsv))
    finally:
        if os.path.exists(out_tsv):
            os.unlink(out_tsv)


def parse_blast_tabular(tsv_path: Path) -> list[dict[str, Any]]:
    """Parse standard blast outfmt 6 tabular records."""
    hits: list[dict[str, Any]] = []
    if not tsv_path.is_file():
        return hits

    with open(tsv_path, encoding="utf-8") as fh:
        for line in fh:
            parts = line.strip().split("\t")
            if len(parts) < 12:
                continue
            hits.append(
                {
                    "qseqid": parts[0],
                    "sseqid": parts[1],
                    "pident": float(parts[2]),
                    "length": int(parts[3]),
                    "mismatch": int(parts[4]),
                    "gapopen": int(parts[5]),
                    "qstart": int(parts[6]),
                    "qend": int(parts[7]),
                    "sstart": int(parts[8]),
                    "send": int(parts[9]),
                    "evalue": float(parts[10]),
                    "bitscore": float(parts[11]),
                }
            )
    return hits


def score_mibig_synteny_hits(
    blast_hits: list[dict[str, Any]],
    clusters_dict: dict[str, MibigClusterDef],
    query_gene_counts: dict[str, int] | None = None,
    min_identity: float = 30.0,
    max_evalue: float = 1e-5,
) -> dict[str, list[dict[str, Any]]]:
    """Rank MIBiG reference clusters per candidate BGC with the FunSuite synteny heuristic.

    None of the metrics produced here come from antiSMASH: ``funsuite_synteny_score``
    is a bidirectional gene-overlap ratio and ``funsuite_ranking_score`` is an
    in-house weighted sum, both stamped with :data:`FUNSUITE_MIBIG_METHOD`. They must
    never be reported as a KnownClusterBlast similarity. Task T41 replaces this
    function with antiSMASH's published scoring algorithm.

    Returns:
        dict[bgc_id, list[hit_dict]] sorted by ``funsuite_ranking_score`` descending.
    """
    bgc_mibig_hits: dict[str, dict[str, list[dict[str, Any]]]] = {}

    # Build reverse lookup: protein ID -> cluster accession
    prot_to_cluster: dict[str, str] = {}
    for acc, cdef in clusters_dict.items():
        for p in cdef.all_proteins:
            prot_to_cluster[p] = cdef.accession

    for h in blast_hits:
        if h["pident"] < min_identity or h["evalue"] > max_evalue:
            continue

        qseqid = h.get("qseqid") or h.get("query") or ""
        if "___" in qseqid:
            bgc_id, locus_tag = qseqid.split("___", 1)
        else:
            bgc_id, locus_tag = qseqid, qseqid

        sseqid = h.get("sseqid") or h.get("target") or ""
        # Format of sseqid in antismash MIBiG: BGC0000001.5|c1|1-1083|+|AEK75490.1|...
        mibig_acc = sseqid.split("|")[0].strip() if "|" in sseqid else sseqid.split(".")[0].strip()
        prot_id = ""
        if "|" in sseqid:
            fields = sseqid.split("|")
            if len(fields) >= 5:
                prot_id = fields[4].strip()
        if not prot_id:
            prot_id = sseqid

        # Fallback: if mibig_acc is not directly recognized, resolve via protein membership
        if mibig_acc not in clusters_dict and prot_id in prot_to_cluster:
            mibig_acc = prot_to_cluster[prot_id]

        if bgc_id not in bgc_mibig_hits:
            bgc_mibig_hits[bgc_id] = {}
        if mibig_acc not in bgc_mibig_hits[bgc_id]:
            bgc_mibig_hits[bgc_id][mibig_acc] = []

        h_copy = dict(h)
        h_copy["locus_tag"] = locus_tag
        h_copy["mibig_protein"] = prot_id
        bgc_mibig_hits[bgc_id][mibig_acc].append(h_copy)

    results: dict[str, list[dict[str, Any]]] = {}

    for bgc_id, mibig_map in bgc_mibig_hits.items():
        cluster_scores: list[dict[str, Any]] = []
        total_query_genes = (
            query_gene_counts.get(bgc_id, 0)
            if query_gene_counts
            else 0
        )

        for mibig_acc, hits in mibig_map.items():
            cdef = clusters_dict.get(mibig_acc)
            if not cdef:
                base_acc = mibig_acc.split(".")[0]
                cdef = clusters_dict.get(base_acc)

            total_prots = len(cdef.all_proteins) if cdef and cdef.all_proteins else 1
            # Column 5 of clusters.txt is a free-text tag list, not a core-protein
            # list; matching MIBiG protein IDs against it is a FunSuite heuristic.
            ref_tags = set(cdef.tags) if cdef else set()

            matched_mibig_prots: set[str] = set()
            matched_query_genes: set[str] = set()
            best_evalue = 1.0

            prot_best_bits: dict[str, float] = {}
            best_gene_pairs: dict[tuple[str, str], float] = {}

            for hit in hits:
                mprot = hit["mibig_protein"]
                qlocus = hit["locus_tag"]
                matched_mibig_prots.add(mprot)
                matched_query_genes.add(qlocus)
                bs = hit["bitscore"]
                pident = float(hit.get("pident", 0.0))

                pair_key = (qlocus, mprot)
                if pair_key not in best_gene_pairs or pident > best_gene_pairs[pair_key]:
                    best_gene_pairs[pair_key] = pident

                if mprot not in prot_best_bits or bs > prot_best_bits[mprot]:
                    prot_best_bits[mprot] = bs
                if hit["evalue"] < best_evalue:
                    best_evalue = hit["evalue"]

            total_bitscore = sum(prot_best_bits.values())
            matched_query_count = len(matched_query_genes)
            matched_mibig_count = len(matched_mibig_prots)

            # Determine query cluster size (at least matched_query_count)
            eff_query_genes = max(total_query_genes, matched_query_count, 1)

            # FunSuite bidirectional gene-overlap heuristic (not antiSMASH's formula)
            query_coverage = round((matched_query_count / eff_query_genes) * 100.0, 1)
            reference_coverage = round((matched_mibig_count / total_prots) * 100.0, 1)
            funsuite_synteny_score = round(
                (matched_query_count / max(eff_query_genes, total_prots)) * 100.0, 1
            )
            funsuite_jaccard_score = round(
                (matched_query_count / (eff_query_genes + total_prots - matched_query_count)) * 100.0, 1
            )

            tag_matches = len(matched_mibig_prots.intersection(ref_tags))
            funsuite_ranking_score = (
                (matched_query_count * 10.0)
                + (tag_matches * 15.0)
                + (funsuite_synteny_score * 0.5)
                + (total_bitscore * 0.01)
            )

            synteny_pairs = [
                {"source_locus": q, "target_locus": m, "identity": round(ident, 1)}
                for (q, m), ident in sorted(best_gene_pairs.items(), key=lambda x: x[1], reverse=True)
            ]

            entry = {
                "accession": cdef.accession if cdef else mibig_acc,
                "description": cdef.description if cdef else "Unknown compound",
                "cluster_type": cdef.cluster_type if cdef else "Other",
                "funsuite_synteny_score": funsuite_synteny_score,
                "query_coverage": query_coverage,
                "reference_coverage": reference_coverage,
                "funsuite_jaccard_score": funsuite_jaccard_score,
                "matched_genes_count": matched_query_count,
                "matched_mibig_count": matched_mibig_count,
                "total_query_genes": eff_query_genes,
                "total_mibig_genes": total_prots,
                "funsuite_tag_matches": tag_matches,
                "bitscore": round(total_bitscore, 1),
                "evalue": best_evalue,
                "funsuite_ranking_score": round(funsuite_ranking_score, 2),
                "matched_genes": sorted(list(matched_query_genes)),
                "synteny_genes": synteny_pairs,
                "method": FUNSUITE_MIBIG_METHOD,
            }
            cluster_scores.append(entry)

        cluster_scores.sort(
            key=lambda x: (
                x["funsuite_ranking_score"],
                x["funsuite_synteny_score"],
                x["bitscore"],
            ),
            reverse=True,
        )
        results[bgc_id] = cluster_scores

    return results


def annotate_raw_bgcs_with_mibig(
    raw_bgcs: list[Any],
    assembly_records: dict[str, SeqRecord] | None = None,
    output_dir: Path | None = None,
    sample_name: str = "sample",
    reporter: PipelineReporter | None = None,
    custom_db_dir: Path | None = None,
    evalue: float = 1e-5,
    threads: int = 4,
) -> int:
    """Run DIAMOND blastp against MIBiG for all candidate BGCs and decorate RawBGC instances.

    ``evalue`` and ``threads`` are forwarded to DIAMOND (or to the blastp fallback) and
    to the hit filter; ``custom_db_dir`` overrides MIBiG database discovery. All three
    are exposed as ``funsuite mibig-blast --evalue / --cpus / --mibig-dir``.

    Returns:
        int: Number of candidate BGCs annotated with MIBiG hits.
    """
    if not raw_bgcs:
        return 0

    try:
        dmnd_path, fasta_path, clusters_path = find_mibig_database(custom_db_dir)
    except FileNotFoundError as err:
        if reporter:
            reporter.warning(f"Skipping MIBiG BLAST: {err}")
        return 0

    clusters_dict = parse_mibig_clusters_txt(clusters_path)

    # 1. Collect all CDS proteins across candidate BGCs
    all_queries: list[tuple[str, str]] = []
    bgc_id_map: dict[str, Any] = {}
    query_gene_counts: dict[str, int] = {}

    for idx, bgc in enumerate(raw_bgcs):
        tool_name = getattr(bgc, "tool_name", "tool")
        orig_id = getattr(bgc, "original_id", f"bgc_{idx+1}")
        bgc_key = f"{tool_name}_{orig_id}".replace(" ", "_")
        bgc_id_map[bgc_key] = bgc

        queries = extract_bgc_cds_proteins(bgc_key, bgc, assembly_records)
        total_genes = len(getattr(bgc, "all_genes", []))
        query_gene_counts[bgc_key] = max(total_genes, len(queries), 1)

        # If antiSMASH already has a verified top hit, we can preserve it
        existing_hit = getattr(bgc, "mibig_top_hit", None)
        if existing_hit and isinstance(existing_hit, dict) and existing_hit.get("accession"):
            continue

        all_queries.extend(queries)

    if not all_queries:
        return sum(1 for b in raw_bgcs if getattr(b, "mibig_top_hit", None))

    if reporter:
        reporter.progress(
            f"Running DIAMOND against MIBiG for {len(all_queries)} proteins across candidate BGCs "
            f"(E-value {evalue}, {threads} thread(s); FunSuite synteny scoring, not antiSMASH KnownClusterBlast)..."
        )

    # 2. Write queries to temporary FASTA
    with tempfile.NamedTemporaryFile("w", suffix=".faa", delete=False) as qf:
        query_fasta = Path(qf.name)
        for qid, seq in all_queries:
            qf.write(f">{qid}\n{seq}\n")

    try:
        blast_hits = run_diamond_search(
            query_fasta, dmnd_path, evalue=evalue, threads=threads
        )
        ranked_results = score_mibig_synteny_hits(
            blast_hits,
            clusters_dict,
            query_gene_counts=query_gene_counts,
            max_evalue=evalue,
        )
    finally:
        if query_fasta.is_file():
            query_fasta.unlink()

    # 3. Decorate RawBGC instances
    annotated_count = 0
    all_summary_rows: list[dict[str, Any]] = []

    for bgc_key, bgc in bgc_id_map.items():
        ranking = ranked_results.get(bgc_key, [])
        if ranking:
            top_hit = ranking[0]
            hit_payload = {
                "accession": top_hit["accession"],
                "description": top_hit["description"],
                "compound": top_hit["description"],
                "cluster_type": top_hit["cluster_type"],
                "funsuite_synteny_score": top_hit["funsuite_synteny_score"],
                "query_coverage": top_hit["query_coverage"],
                "reference_coverage": top_hit["reference_coverage"],
                "funsuite_jaccard_score": top_hit["funsuite_jaccard_score"],
                "funsuite_ranking_score": top_hit["funsuite_ranking_score"],
                "matched_genes_count": top_hit["matched_genes_count"],
                "matched_mibig_count": top_hit["matched_mibig_count"],
                "total_query_genes": top_hit["total_query_genes"],
                "total_mibig_genes": top_hit["total_mibig_genes"],
                "matched_genes": top_hit["matched_genes"],
                "synteny_genes": top_hit.get("synteny_genes", []),
                "bitscore": top_hit["bitscore"],
                "evalue": top_hit["evalue"],
                "method": FUNSUITE_MIBIG_METHOD,
            }
            bgc.mibig_top_hit = hit_payload
            bgc.metadata["mibig_hits"] = ranking[:10]
            annotated_count += 1

            all_summary_rows.append(
                {
                    "bgc_key": bgc_key,
                    "tool": getattr(bgc, "tool_name", ""),
                    "scaffold": getattr(bgc, "scaffold", ""),
                    "start": getattr(bgc, "start", 0),
                    "end": getattr(bgc, "end", 0),
                    "top_mibig_accession": top_hit["accession"],
                    "top_mibig_compound": top_hit["description"],
                    "top_mibig_type": top_hit["cluster_type"],
                    "funsuite_synteny_score": top_hit["funsuite_synteny_score"],
                    "query_coverage": top_hit["query_coverage"],
                    "reference_coverage": top_hit["reference_coverage"],
                    "matched_genes_count": top_hit["matched_genes_count"],
                    "total_query_genes": top_hit["total_query_genes"],
                    "total_mibig_genes": top_hit["total_mibig_genes"],
                    "bitscore": top_hit["bitscore"],
                    "evalue": top_hit["evalue"],
                    "method": FUNSUITE_MIBIG_METHOD,
                }
            )

    # 4. Save summary artifacts if output_dir provided
    if output_dir:
        out_p = Path(output_dir)
        mibig_out_dir = out_p if ("mibig" in out_p.name.lower()) else out_p / "mibig_blast"
        mibig_out_dir.mkdir(parents=True, exist_ok=True)

        summary_tsv = mibig_out_dir / f"{sample_name}_mibig_blast.tsv"
        with open(summary_tsv, "w", newline="", encoding="utf-8") as fh:
            fieldnames = [
                "bgc_key",
                "tool",
                "scaffold",
                "start",
                "end",
                "top_mibig_accession",
                "top_mibig_compound",
                "top_mibig_type",
                "funsuite_synteny_score",
                "query_coverage",
                "reference_coverage",
                "matched_genes_count",
                "total_query_genes",
                "total_mibig_genes",
                "bitscore",
                "evalue",
                "method",
            ]
            writer = csv.DictWriter(fh, fieldnames=fieldnames, delimiter="\t", extrasaction="ignore")
            writer.writeheader()
            for row in all_summary_rows:
                writer.writerow(row)

        summary_json = mibig_out_dir / f"{sample_name}_mibig_blast.json"
        with open(summary_json, "w", encoding="utf-8") as fh:
            json.dump({"sample": sample_name, "bgcs": ranked_results}, fh, indent=2)

    return annotated_count
