"""Parser for SMIPS secondary metabolite anchor predictions."""

from __future__ import annotations

import csv
from pathlib import Path

from ..ontology import standardize_scaffold_name
from .base import BaseParser, RawBGC


class SMIPSParser(BaseParser):
    """Parses SMIPS anchor gene detection reports."""

    tool_name = "SMIPS"

    def can_parse(self, tool_dir: Path) -> bool:
        if not tool_dir.is_dir():
            return False
        return any(tool_dir.glob("*_smips_summary.tsv")) or any(tool_dir.glob("*_smips_summary.json"))

    def parse(
        self,
        tool_dir: Path,
        sample_name: str,
        known_scaffolds: set[str] | None = None,
    ) -> list[RawBGC]:
        tsv_files = list(tool_dir.glob("*_smips_summary.tsv"))
        if not tsv_files:
            return []

        raw_bgcs: list[RawBGC] = []
        with open(tsv_files[0], encoding="utf-8") as fh:
            reader = csv.DictReader(fh, delimiter="\t")
            for row in reader:
                gene_id = row.get("gene_id", "smips_anchor")
                contig_raw = row.get("contig", sample_name)
                scaffold = standardize_scaffold_name(contig_raw, known_scaffolds)

                try:
                    start = int(row.get("start", 1))
                    end = int(row.get("end", start))
                except ValueError:
                    continue

                raw_class = row.get("backbone_type", "Other").strip()
                arch = row.get("architecture", "")
                domains_raw = row.get("domains", "")

                domains = []
                for d in domains_raw.split(","):
                    d_clean = d.strip()
                    if d_clean:
                        domains.append({"locus_tag": gene_id, "domain": d_clean, "source": "SMIPS"})

                raw_bgcs.append(
                    RawBGC(
                        tool_name=self.tool_name,
                        original_id=gene_id,
                        scaffold=scaffold,
                        start=start,
                        end=end,
                        raw_class=raw_class,
                        core_genes=[gene_id],
                        all_genes=[gene_id],
                        domains=domains,
                        metadata={"architecture": arch},
                    )
                )

        return raw_bgcs

