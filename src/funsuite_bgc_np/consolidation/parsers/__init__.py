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
from .toucan import TOUCANParser

ALL_PARSERS: list[type[BaseParser]] = [
    AntiSMASHParser,
    CoreFinderParser,
    FBGMParser,
    TOUCANParser,
    FunBGCeXParser,
    SMIPSParser,
    CASSISParser,
    ICSBGCParser,
    StarfishParser,
]


def load_all_parsers() -> list[BaseParser]:
    """Instantiate all registered Step 1 tool parsers."""
    return [parser_cls() for parser_cls in ALL_PARSERS]


def find_parser_for_tool(tool_name: str) -> BaseParser | None:
    """Find a parser by canonical tool name."""
    t_lower = tool_name.lower().replace("-", "").replace("_", "")
    for parser_cls in ALL_PARSERS:
        name_clean = parser_cls.tool_name.lower().replace("-", "").replace("_", "")
        if t_lower in name_clean or name_clean in t_lower:
            return parser_cls()
    return None


__all__ = [
    "ALL_PARSERS",
    "AntiSMASHParser",
    "BaseParser",
    "CASSISParser",
    "CoreFinderParser",
    "FBGMParser",
    "FunBGCeXParser",
    "ICSBGCParser",
    "RawBGC",
    "RawStarship",
    "SMIPSParser",
    "StarfishParser",
    "TOUCANParser",
    "find_parser_for_tool",
    "load_all_parsers",
]
