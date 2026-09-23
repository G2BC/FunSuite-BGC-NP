"""Bioinformatics tool adapters for FunSuite-BGC-NP."""

from __future__ import annotations

from .admet_ai import AdmetAiAdapter
from .antismash import AntiSmashAdapter
from .base import ToolAdapter
from .bgc_mac_map import BgcMacMapAdapter
from .bigscape import BigScapeAdapter
from .cassis import CassisAdapter
from .classyfire import ClassyFireAdapter
from .corefinder import CoreFinderAdapter
from .fbgm import FbgmAdapter
from .funbgcex import FunBgcExAdapter
from .icsbgc import IcsBgcAdapter
from .maspr import MasprAdapter
from .mibig_blast import MibigBlastAdapter
from .npclassifier import NPClassifierAdapter
from .smips import SmipsAdapter
from .starfish import StarfishAdapter
from .toucan import ToucanAdapter

__all__ = [
    "ToolAdapter",
    "AdmetAiAdapter",
    "AntiSmashAdapter",
    "BgcMacMapAdapter",
    "BigScapeAdapter",
    "CassisAdapter",
    "SmipsAdapter",
    "ClassyFireAdapter",
    "CoreFinderAdapter",
    "FbgmAdapter",
    "FunBgcExAdapter",
    "IcsBgcAdapter",
    "MasprAdapter",
    "MibigBlastAdapter",
    "NPClassifierAdapter",
    "StarfishAdapter",
    "ToucanAdapter",
]

