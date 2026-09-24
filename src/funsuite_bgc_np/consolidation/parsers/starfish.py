"""Parser for upstream ``starfish`` outputs — not yet implemented (T31).

The upstream ``starfish summarize`` step writes ``<prefix>.elements.bed``,
``<prefix>.elements.feat`` and ``<prefix>.elements.fna`` (``main/summarize`` lines 221,
225 and 236 of clone ``37a0544``, v1.1.0); ``starfish insert`` writes
``<prefix>.insert.bed`` / ``<prefix>.insert.stats`` (``main/insert`` 300–301) and
``starfish flank`` writes ``<prefix>.flank.bed`` / ``<prefix>.flank.singleDR.stats``
(``main/flank`` 191, 196). The column layout of ``.elements.feat`` has not been pinned
against a real run, so no parser exists yet: ``can_parse`` recognises a directory that
holds real ``starfish`` element files and ``parse`` / ``parse_starships`` then fail
loudly instead of guessing (see ``docs/remediation/tasks/T31``).

Planned scope (T30/T31, one genome): FunSuite will never produce those element files,
because ``insert`` delimits elements only against empty sites in *other* genomes. T31
replaces this parser with one that reads the per-genome outputs: ``annotate``'s
``.filt_intersect.*``, ``sketch``'s ``<prefix>.bed`` and the captain-family ``hmmsearch``
table. Those give candidate captains and their family, with boundaries always ``null``.

The previous parser read ``starfish_elements.tsv`` / ``starfish_summary.json``, an
invented schema written by the Python reimplementation deleted in T17. Those files are no
longer recognised, so stale heuristic Starship calls can never enter consolidation.
"""

from __future__ import annotations

from pathlib import Path

from .base import BaseParser, RawBGC, RawStarship

#: Suffixes of the element files written by ``starfish summarize`` (``<prefix>.elements.*``).
STARFISH_ELEMENT_SUFFIXES: tuple[str, ...] = (".elements.bed", ".elements.feat")

STARFISH_PARSER_NOT_IMPLEMENTED = (
    "starfish output parser not yet implemented: the <prefix>.elements.feat column layout "
    "must be pinned against a real starfish run before it is parsed; see "
    "docs/remediation/tasks/T31."
)


class StarfishParser(BaseParser):
    """Recognises upstream ``starfish`` element files; parsing lands with T31."""

    tool_name = "starfish"

    def can_parse(self, tool_dir: Path) -> bool:
        if not tool_dir.is_dir():
            return False
        return any(
            entry.is_file() and entry.name.endswith(STARFISH_ELEMENT_SUFFIXES)
            for entry in tool_dir.iterdir()
        )

    def parse(
        self,
        tool_dir: Path,
        sample_name: str,
        known_scaffolds: set[str] | None = None,
    ) -> list[RawBGC]:
        if not self.can_parse(tool_dir):
            return []
        raise NotImplementedError(STARFISH_PARSER_NOT_IMPLEMENTED)

    def parse_starships(
        self,
        tool_dir: Path,
        sample_name: str,
        known_scaffolds: set[str] | None = None,
    ) -> list[RawStarship]:
        """Return the Starship elements of a real ``starfish`` run (not implemented: T31)."""
        if not self.can_parse(tool_dir):
            return []
        raise NotImplementedError(STARFISH_PARSER_NOT_IMPLEMENTED)
