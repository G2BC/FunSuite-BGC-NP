"""Parser for Fungal_ICSBGCs (isocyanide synthase) predictions."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from ..ontology import standardize_scaffold_name
from .base import BaseParser, RawBGC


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
            try:
                with open(json_files[0], encoding="utf-8") as fh:
                    records = json.load(fh)
                return self._parse_records(records, sample_name, known_scaffolds)
            except (OSError, ValueError, KeyError, json.JSONDecodeError):
                pass

        if tsv_files:
            with open(tsv_files[0], encoding="utf-8") as fh:
                reader = csv.DictReader(fh, delimiter="\t")
                records = list(reader)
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

            b_start = rec.get("boundary_start_gene")
            b_end = rec.get("boundary_end_gene")
            all_genes = [g for g in (anchor, b_start, b_end) if g]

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
                        "prediction_method": rec.get("prediction_method"),
                        "anchor_evalue": rec.get("anchor_evalue"),
                    },
                )
            )

        return raw_bgcs
