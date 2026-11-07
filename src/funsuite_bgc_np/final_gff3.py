"""The final GFF3: every gene of the sequence with its ``mRNA``, ``exon`` and ``CDS`` lines (T620, T612 part c; GFF3 1.26).

Built from the final GenBank's records (``<sample>.gbk``, which holds every gene of the input or of Gene Prediction with its exons), so the gene models are the ones of
that file and nothing is derived from a gene's span: a ``gene`` line over the gene, an ``mRNA`` (its own feature when the GenBank has one, else the CDS's
locations) with ``exon`` lines, and the ``CDS`` lines with the phase of each segment (``/codon_start`` honoured). A gene of a BGC gets ``bgc=<ids>`` and the
``fs_*`` attributes of BGC Annotate (lower-case: GFF3 reserves capitalised attribute names); the BGCs themselves are the consolidation's ``biosynthetic_gene_cluster`` lines.
"""

from __future__ import annotations

import re
from typing import Any

from .consolidation.genome_io import gff3_attribute_value

SOURCE = "FunSuite"


def _attributes(pairs: list[tuple[str, str | None]]) -> str:
    return ";".join(f"{key}={gff3_attribute_value(str(value))}" for key, value in pairs if value not in (None, ""))


def _parts(feature: Any) -> list[tuple[int, int, int]]:
    """``(start, end, strand)`` of each part, 1-based inclusive, in transcription order."""
    strand = feature.location.strand or 1
    parts = sorted(((int(p.start) + 1, int(p.end)) for p in feature.location.parts), key=lambda p: p[0], reverse=strand < 0)
    return [(start, end, strand) for start, end in parts]


def phases(parts: list[tuple[int, int, int]], codon_start: int = 1) -> list[int]:
    """The GFF3 phase of each CDS part, in the order given (transcription order)."""
    out, consumed = [], 0
    for start, end, _ in parts:
        out.append((3 - ((consumed - (codon_start - 1)) % 3)) % 3)
        consumed += end - start + 1
    return out


#: SO term of a domain or family match on a protein, in genome coordinates (T622; checked against the pinned SO release, ``resources/schema/so_terms.tsv``, T623).
PROTEIN_MATCH = "protein_match"
#: The SO release the type names are checked against (``resources/schema/so_terms.tsv``, a test).
SO_RELEASE = "2026-08-07"
PFAM_ACCESSION = re.compile(r"PF\d{5}")
#: InterProScan TSV columns read: analysis (3), signature accession (4), description (5), start (6), stop (7), score (8), InterPro accession (11).
MATCH_SKIPPED_ANALYSES = frozenset({"MobiDB-lite", "Coils"})


def read_interproscan_matches(path: Any) -> dict[str, list[dict[str, str]]]:
    """The InterProScan TSV rows by protein id (empty for a missing file); sequence-feature analyses that are no domain (MobiDB-lite, Coils) are left out."""
    from pathlib import Path

    out: dict[str, list[dict[str, str]]] = {}
    path = Path(path)
    if not path.is_file():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        f = line.split("\t")
        if len(f) < 8 or f[3] in MATCH_SKIPPED_ANALYSES or not f[6].isdigit() or not f[7].isdigit():
            continue
        out.setdefault(f[0], []).append(
            {"analysis": f[3], "signature": f[4], "description": f[5], "start": f[6], "end": f[7], "score": f[8] if len(f) > 8 else "-", "interpro": f[11] if len(f) > 11 else "-"}
        )
    return out


#: antiSMASH's domain feature types in its record GenBank (``aSDomain`` of an NRPS/PKS module, ``PFAM_domain`` of a Pfam hit): protein coordinates in the qualifiers.
ANTISMASH_DOMAIN_TYPES = frozenset({"aSDomain", "PFAM_domain"})


def read_antismash_domains(antismash_dir: Any) -> dict[str, list[dict[str, str]]]:
    """antiSMASH's domain features by gene locus tag, from the record GenBank files of ``antismash_dir`` (the region files hold the same features and are left out).

    Each hit is in the shape of :func:`read_interproscan_matches`' rows: ``analysis`` (antiSMASH's ``aSTool``), ``signature`` (the Pfam accession of ``db_xref`` or the ``aSDomain``
    name), ``description``, ``start`` / ``end`` (``protein_start`` / ``protein_end``), ``score`` (the E-value), ``interpro`` ``-`` and the ``source`` ``antiSMASH``. A missing folder or one
    with no record file gives ``{}``; a record that cannot be parsed is skipped by Biopython's own error, never by a guess.
    """
    from pathlib import Path

    from Bio import SeqIO

    out: dict[str, list[dict[str, str]]] = {}
    base = Path(antismash_dir)
    if not base.is_dir():
        return out
    for path in sorted(base.glob("*.gbk")):
        if ".region" in path.name:
            continue
        for record in SeqIO.parse(str(path), "genbank"):
            for feature in record.features:
                q = feature.qualifiers
                if feature.type not in ANTISMASH_DOMAIN_TYPES or not q.get("locus_tag") or not (q.get("protein_start") and q.get("protein_end")):
                    continue
                xref = next((x.split(".")[0] for x in q.get("db_xref", []) if x.startswith("PF")), None)
                out.setdefault(q["locus_tag"][0], []).append(
                    {
                        "analysis": (q.get("aSTool") or ["antiSMASH"])[0],
                        "signature": xref or (q.get("aSDomain") or ["domain"])[0],
                        "name": (q.get("aSDomain") or [""])[0],
                        "description": (q.get("description") or ["-"])[0],
                        "start": q["protein_start"][0],
                        "end": q["protein_end"][0],
                        "score": (q.get("evalue") or ["-"])[0],
                        "interpro": "-",
                        "source": "antiSMASH",
                    }
                )
    return out


def protein_segments(parts: list[tuple[int, int, int]], codon_start: int, aa_start: int, aa_end: int) -> list[tuple[int, int]]:
    """The genomic intervals (1-based inclusive, in coordinate order) of protein residues ``aa_start``..``aa_end`` (1-based) through the CDS ``parts`` (transcription order)."""
    first = (codon_start - 1) + (aa_start - 1) * 3  # offsets along the CDS, 0-based
    last = (codon_start - 1) + aa_end * 3 - 1
    out, consumed = [], 0
    for start, end, strand in parts:
        length = end - start + 1
        lo, hi = max(first, consumed), min(last, consumed + length - 1)
        if lo <= hi:
            a, b = lo - consumed, hi - consumed
            out.append((start + a, start + b) if strand > 0 else (end - b, end - a))
        consumed += length
    return sorted(out)


def gene_lines(
    record: Any,
    membership: dict[str, list[str]],
    matches: dict[str, list[dict[str, str]]] | None = None,
    domains: dict[str, list[dict[str, str]]] | None = None,
    starship: dict[str, dict[str, str]] | None = None,
) -> list[str]:
    """The ``gene``, ``mRNA``, ``exon`` and ``CDS`` lines of every gene of ``record`` (a SeqRecord), grouped by gene, in coordinate order. ``starship`` (T628) maps a locus tag to the
    attributes of a Starship component gene (``starship_component``, ``starship_component_state``, ``starship_component_note``): written on its ``gene`` line and on the first ``CDS`` line."""
    seqid = record.id
    mrnas = {f.qualifiers["locus_tag"][0]: f for f in record.features if f.type == "mRNA" and f.qualifiers.get("locus_tag")}
    cdss = {f.qualifiers["locus_tag"][0]: f for f in record.features if f.type == "CDS" and f.qualifiers.get("locus_tag")}
    genes = sorted((f for f in record.features if f.type == "gene" and f.qualifiers.get("locus_tag")), key=lambda f: (int(f.location.start), int(f.location.end)))
    groups: list[list[str]] = []
    for gene in genes:
        tag = gene.qualifiers["locus_tag"][0]
        strand = "-" if gene.location.strand == -1 else "+" if gene.location.strand == 1 else "."
        cds = cdss.get(tag)
        q = cds.qualifiers if cds is not None else {}
        extra = [(key, "; ".join(value)) for key, value in q.items() if key.startswith("fs_")]
        note = q.get("note", [None])[0]
        lines = [
            "\t".join((seqid, SOURCE, "gene", str(int(gene.location.start) + 1), str(int(gene.location.end)), ".", strand, ".", _attributes([
                ("ID", tag), ("locus_tag", tag), ("Name", (gene.qualifiers.get("gene") or [None])[0]), ("bgc", ",".join(membership.get(tag, []))),
                *[(key, value) for key, value in (starship or {}).get(tag, {}).items() if key != "starship_component_note"],
            ])))
        ]
        if cds is not None:
            parts = _parts(cds)
            codon_start = int((q.get("codon_start") or ["1"])[0])
            mrna = mrnas.get(tag)
            exon_parts = _parts(mrna) if mrna is not None else parts
            mrna_id = f"{tag}.t1"
            lows = [p[0] for p in exon_parts] + [p[0] for p in parts]
            highs = [p[1] for p in exon_parts] + [p[1] for p in parts]
            lines.append("\t".join((seqid, SOURCE, "mRNA", str(min(lows)), str(max(highs)), ".", strand, ".", _attributes([("ID", mrna_id), ("Parent", tag), ("locus_tag", tag)]))))
            for number, (start, end, _) in enumerate(exon_parts, 1):
                lines.append("\t".join((seqid, SOURCE, "exon", str(start), str(end), ".", strand, ".", _attributes([("ID", f"{tag}.exon{number}"), ("Parent", mrna_id)]))))
            first = True
            for (start, end, _), phase in zip(parts, phases(parts, codon_start), strict=True):
                attributes = [("ID", f"{tag}.cds"), ("Parent", mrna_id)]
                if first:  # the gene's labels and BGC Annotate's summary are written once, on the first segment of the CDS
                    attributes += [("product", (q.get("product") or [None])[0]), ("protein_id", (q.get("protein_id") or [None])[0]), *extra, ("fs_note", note if "fs_role" in q else None)]
                    attributes += list((starship or {}).get(tag, {}).items())
                    first = False
                lines.append("\t".join((seqid, SOURCE, "CDS", str(start), str(end), ".", strand, str(phase), _attributes(attributes))))
            hits = [*((matches or {}).get((q.get("protein_id") or [tag])[0]) or (matches or {}).get(tag) or []), *((domains or {}).get(tag) or [])]
            for number, hit in enumerate(hits, 1):
                aa_start, aa_end = int(hit["start"]), int(hit["end"])
                database = "Pfam" if PFAM_ACCESSION.fullmatch(hit["signature"]) else hit["analysis"]
                dbxref = [f"{database}:{hit['signature']}"] + ([f"InterPro:{hit['interpro']}"] if hit["interpro"] not in ("-", "") else [])
                score = hit["score"] if hit["score"] != "-" else None
                for start, end in protein_segments(parts, codon_start, aa_start, aa_end):
                    lines.append("\t".join((seqid, hit.get("source") or hit["analysis"], PROTEIN_MATCH, str(start), str(end), score or ".", strand, ".", _attributes([
                        ("ID", f"{tag}.match{number}"), ("Parent", mrna_id), ("Target", f"{hit['signature']} {aa_start} {aa_end}"),
                        ("Note", hit["description"] if hit["description"] != "-" else None), ("e_value", score),
                    ]) + ";Dbxref=" + ",".join(gff3_attribute_value(x) for x in dbxref))))
        groups.append(lines)
    return [line for group in groups for line in group]
