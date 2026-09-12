"""Parser for Starfish giant mobile element (Starship) & cargo BGC outputs."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from ..ontology import standardize_scaffold_name
from .base import BaseParser, RawBGC, RawStarship


class StarfishParser(BaseParser):
    """Parses Starfish mobile elements, captain loci, repeat boundaries, and cargo BGCs."""

    tool_name = "starfish"

    def can_parse(self, tool_dir: Path) -> bool:
        if not tool_dir.is_dir():
            return False
        return (
            (tool_dir / "starfish_elements.tsv").is_file()
            or (tool_dir / "starfish_summary.json").is_file()
        )

    def parse(
        self,
        tool_dir: Path,
        sample_name: str,
        known_scaffolds: set[str] | None = None,
    ) -> list[RawBGC]:
        starships = self.parse_starships(tool_dir, sample_name, known_scaffolds)
        raw_bgcs: list[RawBGC] = []

        for s in starships:
            # Preserve all predicted Starships under Zero Data Loss
            raw_class = ", ".join(s.bgc_classes) if s.bgc_classes else "Starship"
            core_genes = [s.captain_locus] if s.captain_locus else []
            cargo_genes = [
                g if isinstance(g, str) else str(g.get("locus_tag", ""))
                for g in s.cargo_genes
            ]
            cargo_genes = [g for g in cargo_genes if g]
            raw_bgcs.append(
                RawBGC(
                    tool_name=self.tool_name,
                    original_id=s.element_id,
                    scaffold=s.scaffold,
                    start=s.start,
                    end=s.end,
                    raw_class=raw_class,
                    core_genes=core_genes,
                    all_genes=cargo_genes,
                    metadata={
                        "captain_family": s.captain_family,
                        "has_dr": s.has_dr,
                        "dr_sequence": s.dr_sequence,
                        "is_starship_cargo": True,
                    },
                )
            )

        return raw_bgcs

    def parse_starships(
        self,
        tool_dir: Path,
        sample_name: str,
        known_scaffolds: set[str] | None = None,
    ) -> list[RawStarship]:
        """Extract all RawStarship elements from starfish outputs."""
        json_file = tool_dir / "starfish_summary.json"
        tsv_file = tool_dir / "starfish_elements.tsv"

        if json_file.is_file():
            try:
                with open(json_file, encoding="utf-8") as fh:
                    data = json.load(fh)
                elements_data = data if isinstance(data, list) else data.get("elements", [])
                return self._parse_json_elements(elements_data, sample_name, known_scaffolds)
            except (OSError, ValueError, KeyError, json.JSONDecodeError):
                pass

        if tsv_file.is_file():
            with open(tsv_file, encoding="utf-8") as fh:
                reader = csv.DictReader(fh, delimiter="\t")
                records = list(reader)
            return self._parse_tsv_records(records, sample_name, known_scaffolds)

        return []

    def _parse_tsv_records(
        self,
        records: list[dict[str, Any]],
        sample_name: str,
        known_scaffolds: set[str] | None = None,
    ) -> list[RawStarship]:
        starships: list[RawStarship] = []

        for row in records:
            # Case-insensitive dict lookup
            rec = {k.lower().strip(): v for k, v in row.items()}

            element_id = rec.get("element_id") or rec.get("element") or "starship"
            contig = (
                rec.get("contig")
                or rec.get("contig_id")
                or rec.get("scaffold")
                or sample_name
            )
            scaffold = standardize_scaffold_name(str(contig), known_scaffolds)

            try:
                start = int(rec.get("start", 1))
                end = int(rec.get("end", start))
            except ValueError:
                continue

            try:
                strand = int(rec.get("strand", 1))
            except ValueError:
                strand = 1

            captain_locus = (
                rec.get("captain_locus")
                or rec.get("captain_gene")
                or rec.get("captain_locus_tag")
            )
            captain_fam = rec.get("captain_family")
            dr_seq = rec.get("dr_sequence") or rec.get("target_site_dr")
            has_dr = str(rec.get("has_dr", "")).lower() == "true" or bool(dr_seq)

            bgc_classes_str = rec.get("bgc_classes") or rec.get("bgc_cargo") or ""
            bgc_classes = (
                [c.strip() for c in bgc_classes_str.split(",") if c.strip()]
                if bgc_classes_str
                else []
            )

            cargo_genes_str = rec.get("cargo_genes") or rec.get("cargo_cds") or ""
            cargo_genes = (
                [g.strip() for g in cargo_genes_str.split(",") if g.strip()]
                if cargo_genes_str
                else []
            )

            starships.append(
                RawStarship(
                    element_id=element_id,
                    scaffold=scaffold,
                    start=start,
                    end=end,
                    strand=strand,
                    captain_locus=captain_locus,
                    captain_family=captain_fam,
                    dr_sequence=dr_seq,
                    has_dr=has_dr,
                    cargo_genes=cargo_genes,
                    bgc_classes=bgc_classes,
                    metadata={"accessory_types": rec.get("accessory_types")},
                )
            )

        return starships

    def _parse_json_elements(
        self,
        elements: list[dict[str, Any]],
        sample_name: str,
        known_scaffolds: set[str] | None = None,
    ) -> list[RawStarship]:
        starships: list[RawStarship] = []
        for el in elements:
            contig = (
                el.get("contig_id")
                or el.get("contig")
                or el.get("scaffold")
                or sample_name
            )
            scaffold = standardize_scaffold_name(str(contig), known_scaffolds)

            captain_info = el.get("captain") if isinstance(el.get("captain"), dict) else {}
            captain_locus = (
                el.get("captain_locus_tag")
                or el.get("captain_locus")
                or captain_info.get("locus_tag")
            )
            captain_family = el.get("captain_family") or captain_info.get("family")
            dr_seq = el.get("target_site_dr") or el.get("dr_sequence")
            has_dr = bool(dr_seq or el.get("has_dr"))

            cargo_genes: list[str] = []
            for g in el.get("cargo_genes") or el.get("cargo_cds") or []:
                if isinstance(g, str):
                    cargo_genes.append(g)
                elif isinstance(g, dict) and g.get("locus_tag"):
                    cargo_genes.append(str(g["locus_tag"]))

            bgc_classes = el.get("bgc_classes") or []
            if isinstance(bgc_classes, str):
                bgc_classes = [c.strip() for c in bgc_classes.split(",") if c.strip()]

            starships.append(
                RawStarship(
                    element_id=el.get("element_id", "starship"),
                    scaffold=scaffold,
                    start=int(el.get("start", 1)),
                    end=int(el.get("end", 1)),
                    strand=int(el.get("strand", 1)),
                    captain_locus=captain_locus,
                    captain_family=captain_family,
                    dr_sequence=dr_seq,
                    has_dr=has_dr,
                    cargo_genes=cargo_genes,
                    bgc_classes=bgc_classes,
                    metadata=el,
                )
            )
        return starships
