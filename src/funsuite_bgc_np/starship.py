"""Starship elements in the final output (T620, T612 part d; board decision 70, D-O5 = A): the curated record, the captain-family genes with their evidence, and the
element's summary.

Everything is read, never re-derived: the input GenBank's ``##Starbase-Data##`` comment (curated values, shown as recorded; no boundary row is chosen as canonical,
Starbase's own note OQ-004), Step 0's report (each gene's ``family``, ``family_domain``, ``starfish_captains``) and its ``evidence/pfam_domain_hits.tsv`` (Pfam,
gathering cut-offs). A Pfam-only ``tyr`` call is a *captain-family domain*, never a captain: starfish's YR profiles classify a captain. The Step 2 role
``starship_machinery`` and the GBK/GFF3 repeat features are T621.
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any

from .results_layout import ResultsLayout
from .step_reports import BGC_MINING_GENBANK, GENE_PREDICTION_REPORT

METHOD = "funsuite-heuristic:starship-elements"
STARBASE_COMMENT = "Starbase-Data"
CAPTAIN_FAMILY = "tyr"
PFAM_HITS_RELATIVE = Path("gene_prediction") / "evidence" / "pfam_domain_hits.tsv"
_ROW = re.compile(r"row (?P<row>\d+): (?P<contig>.+):(?P<start>\d+)-(?P<end>\d+)\((?P<strand>[+-])\); (?P<rest>.*)")

SUMMARY_COLUMNS = (
    "sample", "element_length_bp", "starbase_accession", "starship_id", "captain_id", "family", "navis", "haplotype", "curation_status", "evidence",
    "source_dataset", "host_assembly", "starbase_release", "boundary_rows", "boundary_row_matching_record", "direct_repeats", "terminal_inverted_repeats",
    "genes_kept", "genes_rejected", "genes_unsupported", "captain_candidates", "captain_candidate_details", "captain_agrees_with_curated_id",
    "mobile_element_like_pfam_loci", "bgc_count", "bgc_ids", "bgc_classes", "step_status",
)


def parse_starbase_comment(comment: dict[str, str] | None, record_length: int | None = None) -> dict[str, Any] | None:
    """The curated element record of a ``Starbase-Data`` structured comment (``None`` without one); boundary rows are all kept, none chosen."""
    if not comment:
        return None
    rows = []
    for key in sorted(comment):
        if not key.startswith("Element-Feature-"):
            continue
        match = _ROW.match(str(comment[key]))
        if not match:
            rows.append({"raw": str(comment[key])})
            continue
        fields = dict(part.strip().split("=", 1) for part in match["rest"].split(";") if "=" in part)
        start, end = int(match["start"]), int(match["end"])
        rows.append({
            "row": int(match["row"]), "host_contig": match["contig"], "start": start, "end": end, "strand": match["strand"], "length": end - start + 1,
            "boundary_type": fields.get("boundaryType"), "up_dr": fields.get("upDR"), "down_dr": fields.get("downDR"), "up_tir": fields.get("upTIR"), "down_tir": fields.get("downTIR"),
            "equals_record_length": record_length is not None and end - start + 1 == record_length,
        })
    get = comment.get
    return {
        "accession": get("Accession"), "ssa_accession": get("SSA-Accession"), "starship_id": get("StarshipID"), "captain_id": get("Captain-ID"),
        "family": get("Family"), "navis": get("Navis"), "haplotype": get("Haplotype"), "curation_status": get("Curation-Status"), "evidence": get("Evidence"),
        "source_dataset": get("Source-Dataset"), "host_assembly": get("Host-Assembly"), "host_genome": get("Host-Genome"),
        "sequence_length": get("Sequence-Length"), "sequence_md5": get("Sequence-MD5"),
        "release": (comment.get("Starbase-Release") or "").split(" ")[0] or None, "element_features": rows,
        "note": "curated values as recorded; no boundary row is chosen as canonical (Starbase OQ-004)",
    }


def _pfam_hits(sample_dir: Path) -> list[dict[str, str]]:
    path = ResultsLayout(sample_dir).locate(PFAM_HITS_RELATIVE)
    if not path.is_file():
        return []
    with open(path, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def captain_candidates(report: dict[str, Any], hits: list[dict[str, str]]) -> list[dict[str, Any]]:
    """Each ``tyr``-family gene of Step 0 with its evidence: ``source`` is ``step0_family_domain`` (Pfam), ``starfish`` or ``both``; ``split_across_frames`` when its Pfam hits lie in more than one frame."""
    starfish = {str(c.get("gene_id")) for c in report.get("starfish_captains") or []}
    out = []
    for gene in report.get("genes") or []:
        family = gene.get("family") or {}
        if CAPTAIN_FAMILY not in (family.get("families") or []):
            continue
        inside = [h for h in hits if int(h["start"]) >= gene["start"] and int(h["end"]) <= gene["end"] and h["accession"].startswith("PF")]
        pfam = [{
            "accession": h["accession"], "name": h["name"], "frame": h["frame"], "start": int(h["start"]), "end": int(h["end"]), "bit_score": float(h["bitscore"]),
            "i_evalue": h["i_evalue"], "c_evalue": h["c_evalue"],
        } for h in inside]
        in_starfish = gene["locus_tag"] in starfish
        source = "both" if pfam and in_starfish else "starfish" if in_starfish else "step0_family_domain"
        out.append({
            "locus_tag": gene["locus_tag"], "start": gene["start"], "end": gene["end"], "strand": gene["strand"], "source": source,
            "label": "captain candidate (starfish YR profiles)" if in_starfish else f"captain-family domain (Pfam {family.get('profile') or 'DUF3435'}), not a captain call",
            "pfam_hits": pfam, "domain_coverage": family.get("domain_coverage"), "profile": family.get("profile"),
            "split_across_frames": len({p["frame"] for p in pfam}) > 1,
        })
    return out


def starship_block(sample_dir: Path, data: dict[str, Any], starbase_comment: dict[str, str] | None) -> dict[str, Any] | None:
    """The ``starship`` block of the final JSON, or ``None`` when the sample has neither a curated Starbase record nor a Step 0 captain-family gene."""
    layout = ResultsLayout(sample_dir)
    path = layout.locate(GENE_PREDICTION_REPORT)
    report: dict[str, Any] = {}
    if path.is_file():
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            report = {}
    length = (report.get("input") or {}).get("length_bp")
    starbase = parse_starbase_comment(starbase_comment, length)
    candidates = captain_candidates(report, _pfam_hits(sample_dir)) if report else []
    if starbase is None and not candidates:
        return None
    pfam_scan = report.get("pfam_scan") or {}
    return {
        "method": METHOD, "element_length_bp": length, "starbase": starbase, "captain_candidates": candidates,
        "mobile_element_like_pfam_loci": pfam_scan.get("mobile_element_like"), "pfam_release": pfam_scan.get("release"),
        "genes": {"kept": len(report.get("genes") or []), "rejected": len(report.get("rejected") or []), "unsupported": len(report.get("unsupported_candidates") or [])},
        "bgcs": [{"id": b.get("consolidated_id"), "class": b.get("consensus_class"), "whole_sequence": bool(b.get("whole_sequence"))} for b in data.get("bgcs", [])],
    }


def summary_row(sample: str, block: dict[str, Any], step_status: str = "") -> dict[str, Any]:
    starbase = block.get("starbase") or {}
    rows = starbase.get("element_features") or []
    matching = [r for r in rows if r.get("equals_record_length")]
    candidates = block.get("captain_candidates") or []
    curated_captain = starbase.get("captain_id")
    details = []
    for c in candidates:
        pf = "|".join(f"{p['accession']}:{p['bit_score']}:{p['i_evalue']}" for p in c["pfam_hits"])
        details.append(f"{c['locus_tag']}({c['source']};{pf};coverage={c['domain_coverage']};{c['start']}-{c['end']}{'+' if c['strand'] == 1 else '-'};split_across_frames={str(c['split_across_frames']).lower()})")
    return {
        "sample": sample, "element_length_bp": block.get("element_length_bp"), "starbase_accession": starbase.get("accession"), "starship_id": starbase.get("starship_id"),
        "captain_id": curated_captain, "family": starbase.get("family"), "navis": starbase.get("navis"), "haplotype": starbase.get("haplotype"),
        "curation_status": starbase.get("curation_status"), "evidence": starbase.get("evidence"), "source_dataset": starbase.get("source_dataset"),
        "host_assembly": starbase.get("host_assembly"), "starbase_release": starbase.get("release"), "boundary_rows": len(rows),
        "boundary_row_matching_record": ";".join(f"row {r['row']} {r['boundary_type']}" for r in matching),
        "direct_repeats": ";".join(f"{r['up_dr']}/{r['down_dr']}" for r in matching), "terminal_inverted_repeats": ";".join(f"{r['up_tir']}/{r['down_tir']}" for r in matching),
        "genes_kept": (block.get("genes") or {}).get("kept"), "genes_rejected": (block.get("genes") or {}).get("rejected"),
        "genes_unsupported": (block.get("genes") or {}).get("unsupported"), "captain_candidates": ";".join(c["locus_tag"] for c in candidates),
        "captain_candidate_details": ";".join(details),
        # Starbase's Captain-ID names the element's captain in Starbase's own gene ids; Step 0's loci are FunSuite's: the two are comparable only when one equals the other
        "captain_agrees_with_curated_id": "" if not curated_captain or not candidates else ("true" if any(curated_captain == c["locus_tag"] for c in candidates) else "not_comparable"),
        "mobile_element_like_pfam_loci": block.get("mobile_element_like_pfam_loci"), "bgc_count": len(block.get("bgcs") or []),
        "bgc_ids": ";".join(str(b["id"]) for b in block.get("bgcs") or []), "bgc_classes": ";".join(str(b["class"]) for b in block.get("bgcs") or []), "step_status": step_status,
    }


def starbase_comment_of(sample_dir: Path) -> dict[str, str] | None:
    """The input's ``Starbase-Data`` comment as BGC Mining's GenBank kept it (``None`` without a GenBank or a comment)."""
    path = ResultsLayout(sample_dir).locate(BGC_MINING_GENBANK)
    if not path.is_file():
        return None
    from Bio import SeqIO

    for record in SeqIO.parse(str(path), "genbank"):
        comment = (record.annotations.get("structured_comment") or {}).get(STARBASE_COMMENT)
        if comment:
            merged = dict(comment)
            release = (record.annotations["structured_comment"].get("Starbase-Export-Data") or {}).get("Starbase-Release")
            if release:
                merged["Starbase-Release"] = release
            return merged
    return None


#: How far from each end of the record a recorded repeat is looked for (bp), and the Sequence Ontology terms of the GFF3 features (T621).
REPEAT_SEARCH_WINDOW_BP = 200
SO_TERMS = {"direct": ("direct_repeat", "SO:0000314"), "inverted": ("inverted_repeat", "SO:0000294"), "region": ("repeat_region", "SO:0000657")}


def place_repeats(block: dict[str, Any], sequence: str | None) -> list[dict[str, Any]]:
    """The direct repeats (DR) and terminal inverted repeats (TIR) of the curated boundary row that spans the record, found where the record's own sequence holds them (1-based inclusive).

    Only the row whose span equals the record is read (the other rows are other boundary calls, none canonical: Starbase OQ-004). Each recorded sequence is searched, ignoring case,
    in the first or the last ``REPEAT_SEARCH_WINDOW_BP`` bp (upstream copies at the 5' end, downstream copies at the 3' end); it is placed only when it occurs exactly once there, else it is
    not placed (never an invented position). The downstream TIR is drawn on the minus strand: it is the inverted copy.
    """
    starbase = block.get("starbase") or {}
    rows = [r for r in starbase.get("element_features") or [] if r.get("equals_record_length")]
    if not rows or not sequence:
        return []
    text, length = sequence.lower(), len(sequence)
    out: list[dict[str, Any]] = []
    for row in rows[:1]:
        for kind, end_key, strand in (("direct", "up_dr", "+"), ("direct", "down_dr", "+"), ("inverted", "up_tir", "+"), ("inverted", "down_tir", "-")):
            wanted = str(row.get(end_key) or "").lower()
            if not wanted or not wanted.isalpha():
                continue
            side = "up" if end_key.startswith("up") else "down"
            lo, hi = (0, min(REPEAT_SEARCH_WINDOW_BP, length)) if side == "up" else (max(0, length - REPEAT_SEARCH_WINDOW_BP), length)
            hits = [i for i in range(lo, hi) if text.startswith(wanted, i) and i + len(wanted) <= hi + len(wanted)]
            if len(hits) != 1:
                continue
            out.append({"kind": kind, "side": side, "key": end_key, "start": hits[0] + 1, "end": hits[0] + len(wanted), "strand": strand, "sequence": wanted, "row": row.get("row")})
    return out


def genbank_features(block: dict[str, Any], record_id: str, record_length: int, sequence: str | None = None) -> list[Any]:
    """The GenBank features of the element: a ``mobile_element`` over the record when a curated Starbase record says it is one, and a ``misc_feature`` for each Pfam hit
    of a captain-family gene (``/db_xref="PFAM:<accession>"``, score, E-value, frame). Repeats (DR, TIR) are ``repeat_region`` features placed by :func:`place_repeats` when ``sequence`` is given."""
    from Bio.SeqFeature import FeatureLocation, SeqFeature

    features: list[Any] = []
    starbase = block.get("starbase")
    if starbase:
        features.append(SeqFeature(
            FeatureLocation(0, record_length, strand=1), type="mobile_element",
            qualifiers={
                "mobile_element_type": ["other:Starship"],
                "note": [f"Starship element, family {starbase.get('family')}, Starbase {starbase.get('accession')} (StarshipID {starbase.get('starship_id')}); curated values as recorded in the input's Starbase comment"],
            },
        ))
    for repeat in place_repeats(block, sequence):
        features.append(SeqFeature(
            FeatureLocation(repeat["start"] - 1, repeat["end"], strand=1 if repeat["strand"] == "+" else -1), type="repeat_region",
            qualifiers={
                "rpt_type": ["direct" if repeat["kind"] == "direct" else "inverted"],
                "note": [f"Starship {'direct repeat' if repeat['kind'] == 'direct' else 'terminal inverted repeat'} ({repeat['side']}stream), {repeat['sequence']}, as recorded in Starbase boundary row {repeat['row']}; placed by an exact match in the record's own sequence"],
            },
        ))
    for candidate in block.get("captain_candidates") or []:
        for hit in candidate["pfam_hits"]:
            features.append(SeqFeature(
                FeatureLocation(hit["start"] - 1, hit["end"], strand=1 if hit["frame"] and str(hit["frame"]).startswith("+") or candidate["strand"] == 1 else -1), type="misc_feature",
                qualifiers={
                    "db_xref": [f"PFAM:{hit['accession'].split('.')[0]}"], "locus_tag": [candidate["locus_tag"]],
                    "note": [f"{hit['name']} ({hit['accession']}), Pfam gathering cut-off; bit score {hit['bit_score']}, i-E-value {hit['i_evalue']}, frame {hit['frame']}; {candidate['label']}"],
                },
            ))
    return features


def gff3_lines(block: dict[str, Any], record_id: str, record_length: int, sequence: str | None = None) -> list[str]:
    """GFF3 lines of the same elements: ``transposable_element`` over the record and a ``protein_hmm_match`` for each Pfam hit (lower-case FunSuite attributes, ``Dbxref``)."""
    lines = []
    starbase = block.get("starbase")
    if starbase:
        family = str(starbase.get("family") or "").replace(";", ",").replace("=", ":")
        lines.append(f"{record_id}\tFunSuite\ttransposable_element\t1\t{record_length}\t.\t+\t.\tID=starship_{record_id};Name={starbase.get('starship_id')};starship_family={family};Dbxref=Starbase:{starbase.get('accession')}")
    for number, repeat in enumerate(place_repeats(block, sequence), 1):
        term, so_id = SO_TERMS[repeat["kind"]]
        lines.append(
            f"{record_id}\tFunSuite\t{term}\t{repeat['start']}\t{repeat['end']}\t.\t{repeat['strand']}\t.\t"
            f"ID=starship_repeat_{number};Name={repeat['side']}stream_{'DR' if repeat['kind'] == 'direct' else 'TIR'};Ontology_term={so_id};sequence={repeat['sequence']};starbase_row={repeat['row']}"
        )
    for number, candidate in enumerate(block.get("captain_candidates") or [], 1):
        for hit_number, hit in enumerate(candidate["pfam_hits"], 1):
            lines.append(
                f"{record_id}\tFunSuite\tprotein_hmm_match\t{hit['start']}\t{hit['end']}\t{hit['bit_score']}\t{candidate['strand'] == 1 and '+' or '-'}\t.\t"
                f"ID=pfam_{number}_{hit_number};Name={hit['name']};Dbxref=Pfam:{hit['accession'].split('.')[0]};locus_tag={candidate['locus_tag']};i_evalue={hit['i_evalue']};frame={hit['frame']}"
            )
    return lines


def candidate_records(sample_dir: Path) -> list[dict[str, Any]]:
    """The ``StarshipCaptainCandidate`` records of a sample with a Step 0 report (``[]`` without one): what the consolidation writes beside ``starfish_captains``."""
    path = ResultsLayout(sample_dir).locate(GENE_PREDICTION_REPORT)
    if not path.is_file():
        return []
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    scan = report.get("pfam_scan") or {}
    out = []
    for c in captain_candidates(report, _pfam_hits(sample_dir)):
        out.append({
            "locus_tag": c["locus_tag"], "start": c["start"], "end": c["end"], "strand": c["strand"], "source": c["source"], "label": c["label"],
            "profile": c.get("profile"), "domain_coverage": c.get("domain_coverage"), "split_across_frames": c["split_across_frames"],
            "pfam_release": scan.get("release"), "method": scan.get("method"), "pfam_hits": c["pfam_hits"],
        })
    return out
