"""Parser for Fungal_ICSBGCs (isocyanide synthase) predictions."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..ontology import standardize_scaffold_name
from .base import BaseParser, RawBGC, safe_read_json, safe_read_tabular


class ICSBGCParser(BaseParser):
    """Parses ICS BGC isocyanide synthase cluster predictions."""

    tool_name = "icsbgc"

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
        json_files = list(tool_dir.glob("*_ics_summary.json"))
        tsv_files = list(tool_dir.glob("*_ics_summary.tsv"))

        if json_files:
            records = safe_read_json(json_files[0])
            if isinstance(records, list):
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

            score = None
            if "anchor_score" in rec and rec["anchor_score"] is not None:
                try:
                    score = float(rec["anchor_score"])
                except ValueError:
                    pass

            anchor = rec.get("anchor_locus_tag")
            core_genes = [str(anchor)] if anchor else []

            # Until the real CASSIS wrapper lands (T36) both boundary genes are the anchor
            # itself and ``boundary_method`` is ``not_computed``.
            b_start = rec.get("boundary_start_gene")
            b_end = rec.get("boundary_end_gene")
            all_genes = list(dict.fromkeys(str(g) for g in (anchor, b_start, b_end) if g))

            raw_bgcs.append(
                RawBGC(
                    tool_name=self.tool_name,
                    original_id=cluster_id,
                    scaffold=scaffold,
                    start=start,
                    end=end,
                    raw_class="Isocyanide",
                    score=score,
                    core_genes=core_genes,
                    all_genes=all_genes,
                    metadata={
                        "anchor_method": rec.get("anchor_method"),
                        "boundary_method": rec.get("boundary_method"),
                        "anchor_evalue": rec.get("anchor_evalue"),
                    },
                )
            )

        return raw_bgcs
