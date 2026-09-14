"""Parser for f-BGM deep learning predictions."""

from __future__ import annotations

import ast
import csv
import re
from pathlib import Path
from typing import Any

from ..ontology import standardize_scaffold_name
from .base import BaseParser, RawBGC


class FBGMParser(BaseParser):
    """Parses f-BGM putative_BGC.csv outputs."""

    tool_name = "f-BGM"

    def can_parse(self, tool_dir: Path) -> bool:
        if not tool_dir.is_dir():
            return False
        if (tool_dir / "putative_BGC.csv").is_file():
            return True
        return len(list(tool_dir.glob("prediction_result/*/putative_BGC.csv"))) > 0

    def parse(
        self,
        tool_dir: Path,
        sample_name: str,
        known_scaffolds: set[str] | None = None,
    ) -> list[RawBGC]:
        csv_file = tool_dir / "putative_BGC.csv"
        if not csv_file.is_file() or csv_file.is_symlink():
            # If symlink broken or missing, check prediction_result
            sub_csvs = list(tool_dir.glob("prediction_result/*/putative_BGC.csv"))
            if sub_csvs:
                csv_file = sub_csvs[0]

        if not csv_file.is_file() or csv_file.stat().st_size == 0:
            return []

        raw_bgcs: list[RawBGC] = []
        with open(csv_file, encoding="utf-8", errors="replace") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                bgc_id = row.get("BGC_id", "BGC_unknown")
                contig_raw = row.get("contig", sample_name)
                scaffold = standardize_scaffold_name(contig_raw, known_scaffolds)

                try:
                    start = int(row.get("start", 1))
                    end = int(row.get("end", start))
                except ValueError:
                    continue

                # Parse confidence score
                score: float | None = None
                for col in ("confidence_score (mean)", "confidence_score (max)", "confidence_score", "score"):
                    if row.get(col):
                        try:
                            score = float(row[col])
                            break
                        except ValueError:
                            pass

                # Parse pep_id list
                all_genes = self._safe_parse_list(row.get("pep_id", "[]"))

                # Parse putative_core_enzyme
                core_data = self._safe_parse_core(row.get("putative_core_enzyme", "{}"))
                core_genes = list(core_data.keys())

                # Determine raw_class
                classes: list[str] = []
                for cl_list in core_data.values():
                    classes.extend(cl_list)
                if not classes and "classes" in row and row["classes"]:
                    classes.append(row["classes"])
                if not classes and "class" in row and row["class"]:
                    classes.append(row["class"])
                raw_class = ", ".join(classes) if classes else "Other"

                # Parse pfam_description
                domains = self._safe_parse_domains(row.get("pfam_description", "{}"))

                raw_bgcs.append(
                    RawBGC(
                        tool_name=self.tool_name,
                        original_id=bgc_id,
                        scaffold=scaffold,
                        start=start,
                        end=end,
                        raw_class=raw_class,
                        score=score,
                        core_genes=core_genes,
                        all_genes=all_genes,
                        domains=domains,
                        metadata={
                            "pep_count": len(all_genes),
                            "raw_core_dict": str(core_data),
                        },
                    )
                )

        return raw_bgcs

    def _safe_parse_list(self, val_str: str) -> list[str]:
        if not val_str:
            return []
        try:
            val = ast.literal_eval(val_str)
            if isinstance(val, list):
                return [str(item) for item in val]
        except (ValueError, SyntaxError, TypeError):
            pass
        # Fallback to regex tokenization
        return re.findall(r"[\w\.\-]+", val_str)

    def _safe_parse_core(self, core_str: str) -> dict[str, list[str]]:
        if not core_str or core_str.strip() in ("{}", ""):
            return {}
        # Clean numpy strings if present (e.g. np.str_('PKS') -> 'PKS')
        cleaned = re.sub(r"np\.str_\((['\"][^'\"]+['\"])\)", r"\1", core_str)
        try:
            val = ast.literal_eval(cleaned)
            if isinstance(val, dict):
                res: dict[str, list[str]] = {}
                for k, v in val.items():
                    res[str(k)] = [str(item) for item in v] if isinstance(v, list) else [str(v)]
                return res
        except (ValueError, SyntaxError, TypeError):
            pass

        # Fallback extraction with regex
        res = {}
        for match in re.finditer(r"['\"]([\w\.\-]+)['\"]\s*:\s*\[?['\"]?([\w\.\-]+)", cleaned):
            res[match.group(1)] = [match.group(2)]
        return res

    def _safe_parse_domains(self, pfam_str: str) -> list[dict[str, Any]]:
        if not pfam_str or pfam_str.strip() in ("{}", ""):
            return []
        try:
            val = ast.literal_eval(pfam_str)
            if isinstance(val, dict):
                domains: list[dict[str, Any]] = []
                for gene, pfams in val.items():
                    if isinstance(pfams, list):
                        for pfam in pfams:
                            domains.append({"locus_tag": str(gene), "domain": str(pfam), "source": "f-BGM"})
                return domains
        except (ValueError, SyntaxError, TypeError):
            pass
        return []
