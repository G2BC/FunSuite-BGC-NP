"""Parser for upstream ``cassis.pl`` outputs — not yet implemented (T33).

``cassis.pl --prediction`` writes, per anchor gene,
``<dir>/<cluster>/CLUSTER/<anchor>_all_predictions.csv`` (``cassis.pl`` lines 1718–1722 of
clone ``aacb854``; header ``# motif, motif score, first promoter, last promoter, first gene,
last gene, length``), the genome-wide promoter table ``<dir>/PROMOTERS/all_promoter_positions.csv``
(line 611) and, per motif, the FIMO binding-site counts ``bs_per_promoter_fimo.csv`` (TAB;
header ``#  promoter  binding sites  lowest p-value  contig``, lines 1630–1646). The column
semantics have not been pinned against a real run, so no parser exists yet: ``can_parse``
recognises a directory that holds real ``*_all_predictions.csv`` files and ``parse`` then fails
loudly instead of guessing (see ``docs/remediation/tasks/T33``).

The previous parser read ``<sample>_cassis_summary.tsv`` / ``.json``, an invented schema written
by the Python reimplementation deleted in T18. Those files are no longer recognised, so stale
heuristic cluster calls can never enter consolidation (``cassis_boundaries`` stays ``null``
until T33).
"""

from __future__ import annotations

from pathlib import Path

from .base import BaseParser, RawBGC

#: Suffix of the per-anchor prediction table written by ``cassis.pl`` (``<anchor>_all_predictions.csv``).
CASSIS_PREDICTIONS_SUFFIX = "_all_predictions.csv"

CASSIS_PARSER_NOT_IMPLEMENTED = (
    "CASSIS output parser not yet implemented: the <anchor>_all_predictions.csv column "
    "semantics must be pinned against a real cassis.pl run before it is parsed; see "
    "docs/remediation/tasks/T33."
)


class CASSISParser(BaseParser):
    """Recognises upstream ``cassis.pl`` prediction tables; parsing lands with T33."""

    tool_name = "CASSIS"

    def can_parse(self, tool_dir: Path) -> bool:
        if not tool_dir.is_dir():
            return False
        return any(
            entry.is_file() for entry in tool_dir.rglob(f"*{CASSIS_PREDICTIONS_SUFFIX}")
        )

    def parse(
        self,
        tool_dir: Path,
        sample_name: str,
        known_scaffolds: set[str] | None = None,
    ) -> list[RawBGC]:
        if not self.can_parse(tool_dir):
            return []
        raise NotImplementedError(CASSIS_PARSER_NOT_IMPLEMENTED)
