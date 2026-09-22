"""Parser for the FunSuite Pfam-window classifier (``funsuite-pfamwin``) summaries.

The producer is :mod:`funsuite_bgc_np.toucan` (a legacy module name kept until
``docs/remediation/tasks/T69`` renames the identifiers; its results still live in
``results/<sample>/toucan/``, hence :attr:`PfamWindowParser.output_dir_names`). Every locus is
a FunSuite heuristic: the parser stamps ``method = funsuite-heuristic:pfamwin`` so the
consolidated dataset never presents these loci as upstream tool output.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..models import heuristic_method
from ..ontology import standardize_scaffold_name
from .base import BaseParser, RawBGC, safe_read_json, safe_read_tabular

#: Evidence ``tool_name`` of the Pfam-window classifier; also its GFF3 source column and
#: GenBank ``/tool`` qualifier.
PFAMWIN_TOOL_NAME = "funsuite-pfamwin"
#: Provenance label stamped on every locus the classifier emits.
PFAMWIN_METHOD = heuristic_method("pfamwin")


class PfamWindowParser(BaseParser):
    """Parses ``<sample>_pfamwin_summary.json`` / ``.tsv`` written by ``run_toucan``."""

    tool_name = PFAMWIN_TOOL_NAME
    output_dir_names = ("toucan",)

    def can_parse(self, tool_dir: Path) -> bool:
        if not tool_dir.is_dir():
            return False
        return (
            any(tool_dir.glob("*_pfamwin_summary.tsv"))
            or any(tool_dir.glob("*_pfamwin_summary.json"))
        )

    def parse(
        self,
        tool_dir: Path,
        sample_name: str,
        known_scaffolds: set[str] | None = None,
    ) -> list[RawBGC]:
        json_files = list(tool_dir.glob("*_pfamwin_summary.json"))
        tsv_files = list(tool_dir.glob("*_pfamwin_summary.tsv"))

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
            cluster_id = rec.get("cluster_id") or "pfamwin_cluster"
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

            domains = [{"domain": p, "source": PFAMWIN_TOOL_NAME} for p in pfam_list]

            raw_bgcs.append(
                RawBGC(
                    tool_name=self.tool_name,
                    original_id=str(cluster_id),
                    scaffold=scaffold,
                    start=start,
                    end=end,
                    # The classifier scores windows as BGC / non-BGC; it has no product class.
                    raw_class="Other",
                    score=score,
                    method=PFAMWIN_METHOD,
                    all_genes=all_genes,
                    domains=domains,
                    metadata={
                        "gene_count": len(all_genes),
                        "pfam_count": len(pfam_list),
                        "classifier": rec.get("classifier"),
                    },
                )
            )

        return raw_bgcs
