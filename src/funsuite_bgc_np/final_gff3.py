"""The final GFF3: every gene of the sequence with its ``mRNA``, ``exon`` and ``CDS`` lines (T620, T612 part c; GFF3 1.26).

Built from the final GenBank's records (``<sample>.gbk``, which holds every gene of the input or of Step 0 with its exons), so the gene models are the ones of
that file and nothing is derived from a gene's span: a ``gene`` line over the gene, an ``mRNA`` (its own feature when the GenBank has one, else the CDS's
locations) with ``exon`` lines, and the ``CDS`` lines with the phase of each segment (``/codon_start`` honoured). A gene of a BGC gets ``bgc=<ids>`` and the
``fs_*`` attributes of BGC Annotate (lower-case: GFF3 reserves capitalised attribute names); the BGCs themselves are the consolidation's ``gene_cluster`` lines.
"""

from __future__ import annotations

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


def gene_lines(record: Any, membership: dict[str, list[str]]) -> list[str]:
    """The ``gene``, ``mRNA``, ``exon`` and ``CDS`` lines of every gene of ``record`` (a SeqRecord), grouped by gene, in coordinate order."""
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
                ("ID", tag), ("locus_tag", tag), ("Name", (gene.qualifiers.get("gene") or [None])[0]), ("bgc", ",".join(membership.get(tag, [])))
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
                    attributes += [("product", (q.get("product") or [None])[0]), ("protein_id", (q.get("protein_id") or [None])[0]), *extra, ("fs_note", note if extra else None)]
                    first = False
                lines.append("\t".join((seqid, SOURCE, "CDS", str(start), str(end), ".", strand, str(phase), _attributes(attributes))))
        groups.append(lines)
    return [line for group in groups for line in group]
