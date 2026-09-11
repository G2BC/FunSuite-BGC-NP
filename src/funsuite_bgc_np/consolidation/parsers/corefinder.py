"""Parser for CoreFinder (BGC-Finder) outputs."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from ..ontology import standardize_scaffold_name
from .base import BaseParser, RawBGC


class CoreFinderParser(BaseParser):
    """Parses CoreFinder summary TSV/JSON and gene role classifications."""

    tool_name = "CoreFinder"

    def can_parse(self, tool_dir: Path) -> bool:
        if not tool_dir.is_dir():
            return False
        return (
            any(tool_dir.glob("*_corefinder_summary.tsv"))
            or any(tool_dir.glob("*_corefinder_summary.json"))
            or (tool_dir / "manifest.tsv").is_file()
        )

    def parse(
        self,
        tool_dir: Path,
        sample_name: str,
        known_scaffolds: set[str] | None = None,
    ) -> list[RawBGC]:
        tsv_files = list(tool_dir.glob("*_corefinder_summary.tsv"))
        json_files = list(tool_dir.glob("*_corefinder_summary.json"))

        scaffold = standardize_scaffold_name(sample_name, known_scaffolds)

        if json_files:
            try:
                with open(json_files[0], encoding="utf-8") as fh:
                    data = json.load(fh)
                if isinstance(data, dict) and "regions" in data:
                    return self._parse_json_dict(data, scaffold)
                if isinstance(data, list):
                    return self._parse_records(data, scaffold)
            except (OSError, ValueError, KeyError, json.JSONDecodeError):
                pass

        if tsv_files:
            with open(tsv_files[0], encoding="utf-8") as fh:
                reader = csv.DictReader(fh, delimiter="\t")
                records = list(reader)
            return self._parse_records(records, scaffold)

        return []

    def _parse_json_dict(
        self, data: dict[str, Any], default_scaffold: str
    ) -> list[RawBGC]:
        regions_dict = data.get("regions", {})
        raw_bgcs: list[RawBGC] = []
        for reg_id, rdata in regions_dict.items():
            product = str(rdata.get("product", "Other"))
            core_genes = list(rdata.get("core_genes", []))
            all_genes = [g.get("locus_tag") for g in rdata.get("genes", []) if g.get("locus_tag")]
            if not all_genes:
                all_genes = core_genes + list(rdata.get("tailoring_genes", [])) + list(rdata.get("other_genes", []))
            gene_annotations = {}
            for g in rdata.get("genes", []):
                lt = g.get("locus_tag")
                if lt:
                    gene_annotations[lt] = {
                        "is_core": g.get("is_core", False),
                        "is_tailoring": g.get("is_tailoring", False),
                        "function": g.get("gene_function", "other"),
                    }
            raw_bgcs.append(
                RawBGC(
                    tool_name=self.tool_name,
                    original_id=reg_id,
                    scaffold=default_scaffold,
                    start=0,
                    end=0,
                    raw_class=product,
                    core_genes=core_genes,
                    all_genes=all_genes,
                    gene_annotations=gene_annotations,
                    metadata={"source_genbank": rdata.get("source_genbank")},
                )
            )
        return raw_bgcs

    def _parse_records(
        self, records: list[dict[str, Any]], default_scaffold: str
    ) -> list[RawBGC]:
        # Group by region
        from collections import defaultdict

        regions: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for rec in records:
            reg = rec.get("region", "unknown_region")
            regions[reg].append(rec)

        raw_bgcs: list[RawBGC] = []
        for reg_id, rows in regions.items():
            first_row = rows[0]
            raw_class = str(first_row.get("product", "Other"))

            core_genes: list[str] = []
            all_genes: list[str] = []
            gene_annotations: dict[str, dict[str, Any]] = {}

            for r in rows:
                # Case-insensitive / alias lookup
                row_clean = {k.lower().strip(): v for k, v in r.items()}
                locus = row_clean.get("locus_tag") or row_clean.get("gene") or row_clean.get("gene_id")
                if not locus:
                    continue
                all_genes.append(locus)

                role_str = str(row_clean.get("role", "")).lower()
                is_core = (
                    str(row_clean.get("is_core", "")).lower() == "true"
                    or "core" in role_str
                )
                is_tailoring = (
                    str(row_clean.get("is_tailoring", "")).lower() == "true"
                    or "tailor" in role_str
                )
                func = str(row_clean.get("gene_function") or row_clean.get("function") or "other")

                if is_core and locus not in core_genes:
                    core_genes.append(locus)

                gene_annotations[locus] = {
                    "is_core": is_core,
                    "is_tailoring": is_tailoring,
                    "function": func,
                }

            # Coordinates are determined relative to the assembly / region
            # If coordinates are missing from TSV, set placeholder (0, 0)
            # which will be resolved during interval unification with upstream antiSMASH regions
            raw_bgcs.append(
                RawBGC(
                    tool_name=self.tool_name,
                    original_id=reg_id,
                    scaffold=default_scaffold,
                    start=int(first_row.get("start", 0)),
                    end=int(first_row.get("end", 0)),
                    raw_class=raw_class,
                    core_genes=core_genes,
                    all_genes=all_genes,
                    gene_annotations=gene_annotations,
                    metadata={"total_genes_classified": len(all_genes)},
                )
            )

        return raw_bgcs
