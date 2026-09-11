"""Parser for TOUCAN supervised ML predictions."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from ..ontology import standardize_scaffold_name
from .base import BaseParser, RawBGC


class TOUCANParser(BaseParser):
    """Parses TOUCAN summary TSV/JSON reports."""

    tool_name = "TOUCAN"

    def can_parse(self, tool_dir: Path) -> bool:
        if not tool_dir.is_dir():
            return False
        return (
            any(tool_dir.glob("*_toucan_summary.tsv"))
            or any(tool_dir.glob("*_toucan_summary.json"))
        )

    def parse(
        self,
        tool_dir: Path,
        sample_name: str,
        known_scaffolds: set[str] | None = None,
    ) -> list[RawBGC]:
        json_files = list(tool_dir.glob("*_toucan_summary.json"))
        tsv_files = list(tool_dir.glob("*_toucan_summary.tsv"))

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
            cluster_id = rec.get("cluster_id", "toucan_cluster")
            contig = rec.get("contig", sample_name)
            scaffold = standardize_scaffold_name(str(contig), known_scaffolds)

            try:
                start = int(rec.get("start", 1))
                end = int(rec.get("end", start))
            except ValueError:
                continue

            score = None
            if "score" in rec and rec["score"] is not None:
                try:
                    score = float(rec["score"])
                except ValueError:
                    pass

            genes_raw = rec.get("genes", [])
            if isinstance(genes_raw, str):
                all_genes = [g.strip() for g in genes_raw.split(",") if g.strip()]
            elif isinstance(genes_raw, list):
                all_genes = [str(g) for g in genes_raw]
            else:
                all_genes = []

            pfams_raw = rec.get("pfam_domains", [])
            if isinstance(pfams_raw, str):
                pfam_list = [p.strip() for p in pfams_raw.split(",") if p.strip()]
            elif isinstance(pfams_raw, list):
                pfam_list = [str(p) for p in pfams_raw]
            else:
                pfam_list = []

            domains = [{"domain": p, "source": "TOUCAN"} for p in pfam_list]

            raw_bgcs.append(
                RawBGC(
                    tool_name=self.tool_name,
                    original_id=cluster_id,
                    scaffold=scaffold,
                    start=start,
                    end=end,
                    raw_class="TOUCAN-ML",
                    score=score,
                    all_genes=all_genes,
                    domains=domains,
                    metadata={
                        "gene_count": len(all_genes),
                        "pfam_count": len(pfam_list),
                    },
                )
            )

        return raw_bgcs
