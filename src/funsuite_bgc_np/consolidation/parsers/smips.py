"""Parser for upstream ``smips.pl`` outputs — not yet implemented (T35).

``smips.pl`` extends the name of its InterProScan TSV input with two TAB-separated files
(``smips.pl`` clone ``cfbd7fc``): ``<input>.anchor_gene_domains.csv`` (lines 509–512; header
``# ID  Domain  Start  Stop  IPR  Type  Annotation``) and ``<input>.anchor_genes.csv`` (lines
790–911; no header, a ``#`` legend block, then ragged rows ``ID  anchor type  domain
arrangement  <domain details…>``). Genomic coordinates are not part of either file and must be
joined from the annotation. Nothing has been pinned against a real run, so no parser exists yet:
``can_parse`` recognises a directory that holds real ``smips.pl`` files and ``parse`` then fails
loudly instead of guessing (see ``docs/remediation/tasks/T35``).

The previous parser read ``<sample>_smips_summary.tsv`` / ``.json``, an invented schema written
by the PyHMMER/Pfam substitute deleted in T18. Those files are no longer recognised, so stale
heuristic anchor calls can never enter consolidation.
"""

from __future__ import annotations

from pathlib import Path

from .base import BaseParser, RawBGC

#: Suffixes of the files written by ``smips.pl`` next to its InterProScan input.
SMIPS_OUTPUT_SUFFIXES: tuple[str, ...] = (".anchor_genes.csv", ".anchor_gene_domains.csv")

SMIPS_PARSER_NOT_IMPLEMENTED = (
    "SMIPS output parser not yet implemented: the <input>.anchor_genes.csv / "
    ".anchor_gene_domains.csv layout must be pinned against a real smips.pl run and joined "
    "with genomic coordinates before it is parsed; see docs/remediation/tasks/T35."
)


class SMIPSParser(BaseParser):
    """Recognises upstream ``smips.pl`` anchor tables; parsing lands with T35."""

    tool_name = "SMIPS"

    def can_parse(self, tool_dir: Path) -> bool:
        if not tool_dir.is_dir():
            return False
        return any(
            entry.is_file() and entry.name.endswith(SMIPS_OUTPUT_SUFFIXES)
            for entry in tool_dir.rglob("*.csv")
        )

    def parse(
        self,
        tool_dir: Path,
        sample_name: str,
        known_scaffolds: set[str] | None = None,
    ) -> list[RawBGC]:
        if not self.can_parse(tool_dir):
            return []
        raise NotImplementedError(SMIPS_PARSER_NOT_IMPLEMENTED)
