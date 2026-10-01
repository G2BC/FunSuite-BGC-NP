"""Parser for the Fungal_ICSBGCs (isocyanide synthase) loci written by ``funsuite icsbgc``.

One :class:`RawBGC` per row of ``<sample>_ics_summary.json`` (or ``.tsv``): the PF05141
anchor gene (``core_genes``, plus the co-anchors merged into the same locus) and, when the
upstream ``cassis.pl`` delimited the locus (T36), the CDS features inside upstream's
first/last gene span (``all_genes``) with ``method = boundary_method = upstream:cassis@<clone
commit>``. A locus ``cassis.pl`` did not delimit is the anchor CDS alone:
``boundary_method = not_computed``, ``metadata.boundary_note`` says why and ``method`` is the
anchor scan's own label (``upstream:pyhmmer-PF05141@<version>``). Summary coordinates are
1-based inclusive. Nothing here scores, extends or trims a locus.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..models import METHOD_LABEL_PATTERN
from ..ontology import standardize_scaffold_name
from .base import BaseParser, RawBGC, safe_read_json, safe_read_tabular

#: How ``funsuite icsbgc`` takes the borders from cassis.pl's table (upstream's
#: ``CassisToClusters.py``); recorded in ``metadata.boundary_rule`` of delimited loci.
BOUNDARY_RULE = (
    "Fungal_ICSBGCs CassisToClusters.py: first row of <anchor>_all_predictions.csv (best "
    "motif score); 'A+B' promoter names reduced to the outer gene"
)


def _as_list(value: Any) -> list[str]:
    """A JSON list, or the comma-joined TSV spelling of it."""
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item) for item in value if item]
    return [part for part in str(value).split(",") if part]


def _optional_float(value: Any) -> float | None:
    try:
        return None if value in (None, "") else float(value)
    except (TypeError, ValueError):
        return None


def _optional_int(value: Any) -> int | None:
    try:
        return None if value in (None, "") else int(value)
    except (TypeError, ValueError):
        return None


def _method_label(value: Any) -> str | None:
    text = str(value) if value not in (None, "") else ""
    return text if METHOD_LABEL_PATTERN.match(text) else None


class ICSBGCParser(BaseParser):
    """Parses ICS BGC isocyanide synthase cluster predictions."""

    tool_name = "icsbgc"

    def __init__(self) -> None:
        self._notes: list[str] = []

    def run_notes(self) -> list[str]:
        """Why the last :meth:`parse` returned no locus, when the summary says so (T141)."""
        return list(self._notes)

    def can_parse(self, tool_dir: Path) -> bool:
        if not tool_dir.is_dir():
            return False
        return (
            any(tool_dir.glob("*_ics_summary.tsv"))
            or any(tool_dir.glob("*_ics_summary.json"))
        )

    def parse(
        self,
        tool_dir: Path,
        sample_name: str,
        known_scaffolds: set[str] | None = None,
    ) -> list[RawBGC]:
        self._notes = []
        json_files = list(tool_dir.glob("*_ics_summary.json"))
        tsv_files = list(tool_dir.glob("*_ics_summary.tsv"))

        if json_files:
            records = safe_read_json(json_files[0])
            if isinstance(records, list):
                if not records:
                    # The scan ran and wrote an empty summary: no anchor gene, so nothing to delimit.
                    self._notes.append(
                        f"{json_files[0].name} holds no locus: the PF05141 anchor scan found no anchor "
                        "gene, so cassis.pl had no locus to delimit"
                    )
                return self._parse_records(records, sample_name, known_scaffolds)

        if tsv_files:
            records = safe_read_tabular(tsv_files[0], delimiter="\t")
            if records:
                return self._parse_records(records, sample_name, known_scaffolds)

        return []

    def _parse_records(
        self,
        records: list[dict[str, Any]],
        sample_name: str,
        known_scaffolds: set[str] | None = None,
    ) -> list[RawBGC]:
        raw_bgcs: list[RawBGC] = []

        for rec in records:
            cluster_id = rec.get("cluster_id", "ics_cluster")
            contig = rec.get("contig", sample_name)
            scaffold = standardize_scaffold_name(str(contig), known_scaffolds)

            try:
                start = int(rec.get("start", 1))
                end = int(rec.get("end", start))
            except ValueError:
                continue

            anchor = rec.get("anchor_locus_tag")
            co_anchors = _as_list(rec.get("co_anchor_locus_tags"))
            core_genes = [str(anchor), *co_anchors] if anchor else co_anchors

            # Delimited loci list every CDS inside the cassis.pl span; anchor-only loci (and
            # summaries written before T36) name the anchor and the two boundary genes.
            all_genes = _as_list(rec.get("gene_locus_tags")) or list(
                dict.fromkeys(
                    str(g)
                    for g in (anchor, rec.get("boundary_start_gene"), rec.get("boundary_end_gene"))
                    if g
                )
            )

            anchor_method = _method_label(rec.get("anchor_method"))
            boundary_method = _method_label(rec.get("boundary_method"))
            delimited = bool(boundary_method and boundary_method.startswith("upstream:"))
            metadata: dict[str, Any] = {
                "anchor_method": anchor_method,
                "boundary_method": boundary_method,
                "anchor_evalue": _optional_float(rec.get("anchor_evalue")),
                "boundary_start_gene": rec.get("boundary_start_gene") or None,
                "boundary_end_gene": rec.get("boundary_end_gene") or None,
                "boundary_motif": rec.get("boundary_motif") or None,
                "boundary_motif_score": _optional_float(rec.get("boundary_motif_score")),
                "boundary_motif_score_type": "MEME motif E-value (lower is better)",
                "cassis_predictions": _optional_int(rec.get("cassis_predictions")),
                "boundary_note": rec.get("boundary_note") or None,
                "boundary_rule": BOUNDARY_RULE if delimited else None,
                "co_anchor_locus_tags": co_anchors,
                "gene_count": _optional_int(rec.get("gene_count")),
            }

            raw_bgcs.append(
                RawBGC(
                    tool_name=self.tool_name,
                    original_id=cluster_id,
                    scaffold=scaffold,
                    start=start,
                    end=end,
                    raw_class="Isocyanide",
                    score=_optional_float(rec.get("anchor_score")),
                    method=boundary_method if delimited else anchor_method,
                    core_genes=core_genes,
                    all_genes=all_genes,
                    metadata=metadata,
                )
            )

        return raw_bgcs
