"""Bioinformatics tool adapters for FunSuite-BGC-NP."""

from __future__ import annotations

from .admet_ai import AdmetAiAdapter
from .antismash import AntiSmashAdapter
from .base import ToolAdapter
from .baktfold import BaktfoldAdapter
from .bgc_mac_map import BgcMacMapAdapter
from .bigscape import BigScapeAdapter
from .cassis import CassisAdapter
from .chamois import ChamoisAdapter
from .cazy import CazyAdapter
from .cupp import CuppAdapter
from .classyfire import ClassyFireAdapter
from .corefinder import CoreFinderAdapter
from .deeploc2 import DeepLoc2Adapter
from .deeppk import DeepPKAdapter
from .eggnog import EggnogAdapter
from .fbgm import FbgmAdapter
from .kofamscan import KofamscanAdapter
from .funbgcex import FunBgcExAdapter
from .annevo import AnnevoAdapter
from .geneml import GenemlAdapter
from .helixer import HelixerAdapter
from .contp import ContpAdapter
from .effectorp import EffectorpAdapter
from .funvfpred import FunvfpredAdapter
from .hitec import HitecAdapter
from .icsbgc import IcsBgcAdapter
from .interproscan import InterProScanAdapter
from .localizer import LocalizerAdapter
from .maspr import MasprAdapter
from .merops import MeropsAdapter
from .metaeuk import MetaeukAdapter
from .mibig_blast import MibigBlastAdapter
from .miniprot import MiniprotAdapter
from .npclassifier import NPClassifierAdapter
from .paras import ParasAdapter
from .phibase import PhibaseAdapter
from .refhits import RefHitsAdapter
from .smips import SmipsAdapter
from .starfish import StarfishAdapter
from .tcdb import TcdbAdapter
from .tiberius import TiberiusAdapter
from .vipsania import VipsaniaAdapter

__all__ = [
    "ToolAdapter",
    "AdmetAiAdapter",
    "AntiSmashAdapter",
    "BaktfoldAdapter",
    "BgcMacMapAdapter",
    "BigScapeAdapter",
    "CassisAdapter",
    "ChamoisAdapter",
    "SmipsAdapter",
    "ClassyFireAdapter",
    "CazyAdapter",
    "CuppAdapter",
    "CoreFinderAdapter",
    "DeepLoc2Adapter",
    "DeepPKAdapter",
    "EggnogAdapter",
    "FbgmAdapter",
    "KofamscanAdapter",
    "FunBgcExAdapter",
    "GenemlAdapter",
    "ContpAdapter",
    "EffectorpAdapter",
    "FunvfpredAdapter",
    "HitecAdapter",
    "IcsBgcAdapter",
    "InterProScanAdapter",
    "LocalizerAdapter",
    "MasprAdapter",
    "MeropsAdapter",
    "MibigBlastAdapter",
    "NPClassifierAdapter",
    "ParasAdapter",
    "PhibaseAdapter",
    "RefHitsAdapter",
    "StarfishAdapter",
    "TcdbAdapter",
    "TiberiusAdapter",
    "VipsaniaAdapter",
    "HelixerAdapter",
    "AnnevoAdapter",
    "MetaeukAdapter",
    "MiniprotAdapter",
]

