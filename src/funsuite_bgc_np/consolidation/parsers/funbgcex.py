"""Parser for FunBGCeX cluster predictions."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from ..ontology import standardize_scaffold_name
from .base import BaseParser, RawBGC


class FunBGCeXParser(BaseParser):
    """Parses FunBGCeX allBGCs.csv reports."""

    tool_name = "FunBGCeX"

    def can_parse(self, tool_dir: Path) -> bool:
        if not tool_dir.is_dir():
            return False
        return (tool_dir / "allBGCs.csv").is_file()

    def parse(
        self,
        tool_dir: Path,
        sample_name: str,
        known_scaffolds: set[str] | None = None,
    ) -> list[RawBGC]:
        csv_file = tool_dir / "allBGCs.csv"
        if not csv_file.is_file() or csv_file.stat().st_size == 0:
            return []

        raw_bgcs: list[RawBGC] = []
        with open(csv_file, encoding="utf-8", errors="replace") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                bgc_no = row.get("BGC no.", "FunBGC")
                scaffold_raw = row.get("Scaffold", sample_name)
                scaffold = standardize_scaffold_name(scaffold_raw, known_scaffolds)

                try:
                    start = int(row.get("Start position", 1))
                    end = int(row.get("End position", start))
                except ValueError:
                    continue

                raw_class = row.get("Core enzymes", "Other").strip()
                core_genes = [raw_class] if raw_class and raw_class != "-" else []

                start_locus = row.get("Locus tag start", "").strip()
                end_locus = row.get("Locus tag end", "").strip()
                all_genes = [g for g in (start_locus, end_locus) if g and g != "-"]

                similar_bgc = row.get("Similar BGC", "").strip()
                sim_score_str = row.get("Similarity score", "").strip()
                metabolite = row.get("Metabolite from similar BGC", "").strip()

                top_hit: dict[str, Any] | None = None
                if similar_bgc and similar_bgc != "-":
                    try:
                        score_val = float(sim_score_str)
                    except ValueError:
                        score_val = None
                    top_hit = {
                        "accession": similar_bgc,
                        "description": metabolite if metabolite != "-" else "",
                        "similarity": score_val,
                    }

                domains_raw = row.get("Pfam domains", "")
                domains = self._parse_funbgcex_domains(domains_raw)

                raw_bgcs.append(
                    RawBGC(
                        tool_name=self.tool_name,
                        original_id=bgc_no,
                        scaffold=scaffold,
                        start=start,
                        end=end,
                        raw_class=raw_class,
                        core_genes=core_genes,
                        all_genes=all_genes,
                        domains=domains,
                        mibig_top_hit=top_hit,
                        metadata={
                            "similar_bgc": similar_bgc,
                            "metabolite": metabolite,
                            "similarity_score": sim_score_str,
                        },
                    )
                )

        return raw_bgcs

    def _parse_funbgcex_domains(self, raw_str: str) -> list[dict[str, Any]]:
        import re

        domains: list[dict[str, Any]] = []
        # Format: [AFUA_1G00960: none],[AFUA_1G00970: MFS_1],[AFUA_1G00980: FAD_binding_4, BBE]
        matches = re.findall(r"\[([\w\.\-]+):\s*([^\]]+)\]", raw_str)
        for locus, d_list_str in matches:
            if d_list_str.strip().lower() != "none":
                for d in d_list_str.split(","):
                    d_clean = d.strip()
                    if d_clean:
                        domains.append(
                            {"locus_tag": locus, "domain": d_clean, "source": "FunBGCeX"}
                        )
        return domains

