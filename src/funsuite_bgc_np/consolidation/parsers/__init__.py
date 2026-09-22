"""Parser registry and loader for multi-tool consolidation."""

from __future__ import annotations

from .antismash import AntiSMASHParser
from .base import BaseParser, RawBGC, RawStarship
from .cassis import CASSISParser
from .corefinder import CoreFinderParser
from .fbgm import FBGMParser
from .funbgcex import FunBGCeXParser
from .icsbgc import ICSBGCParser
from .smips import SMIPSParser
from .starfish import StarfishParser
from .toucan import PfamWindowParser

ALL_PARSERS: list[type[BaseParser]] = [
    AntiSMASHParser,
    CoreFinderParser,
    FBGMParser,
    PfamWindowParser,
    FunBGCeXParser,
    SMIPSParser,
    CASSISParser,
    ICSBGCParser,
    StarfishParser,
]


def normalize_tool_name(tool_name: str) -> str:
    """Normalise a tool name for registry lookup: lower-case, no ``-``/``_``/whitespace."""
    return "".join(ch for ch in tool_name.lower() if ch not in "-_ \t")


def _build_parser_index() -> dict[str, type[BaseParser]]:
    index: dict[str, type[BaseParser]] = {}
    for parser_cls in ALL_PARSERS:
        key = normalize_tool_name(parser_cls.tool_name)
        if key in index:
            raise RuntimeError(
                f"Parser registry collision: {parser_cls.__name__} and "
                f"{index[key].__name__} both normalise to {key!r}"
            )
        index[key] = parser_cls
    return index


PARSERS_BY_NAME: dict[str, type[BaseParser]] = _build_parser_index()


def load_all_parsers() -> list[BaseParser]:
    """Instantiate all registered Step 1 tool parsers."""
    return [parser_cls() for parser_cls in ALL_PARSERS]


def find_parser_for_tool(tool_name: str) -> BaseParser:
    """Instantiate the parser whose ``tool_name`` matches ``tool_name`` exactly.

    Matching ignores case, ``-``, ``_`` and whitespace, but is otherwise exact:
    ``"f-BGM"``, ``"fbgm"`` and ``"F_BGM"`` all resolve to :class:`FBGMParser`,
    while partial names such as ``"smash"`` or ``"star"`` never resolve.

    Raises:
        KeyError: if no registered parser has that name.
    """
    parser_cls = PARSERS_BY_NAME.get(normalize_tool_name(tool_name))
    if parser_cls is None:
        known = ", ".join(cls.tool_name for cls in ALL_PARSERS)
        raise KeyError(f"Unknown Step 1 tool {tool_name!r}; registered parsers: {known}")
    return parser_cls()


__all__ = [
    "ALL_PARSERS",
    "PARSERS_BY_NAME",
    "AntiSMASHParser",
    "BaseParser",
    "CASSISParser",
    "CoreFinderParser",
    "FBGMParser",
    "FunBGCeXParser",
    "ICSBGCParser",
    "PfamWindowParser",
    "RawBGC",
    "RawStarship",
    "SMIPSParser",
    "StarfishParser",
    "find_parser_for_tool",
    "load_all_parsers",
    "normalize_tool_name",
]
