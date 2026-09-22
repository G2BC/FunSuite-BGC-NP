"""BGC-MAC and BGC-MAP Integration Module for FunSuite-BGC-NP.

Provides attention-based biosynthetic classification (BGC-MAC) across 6 natural product classes
and cross-modal biosynthetic gene cluster to chemical structure matching (BGC-MAP).

References:
    BGC-MAC & BGC-MAP: https://doi.org/10.1021/acs.jcim.5c02082
    Source: https://github.com/EvoCatalysis/BGC_annotation
"""

from __future__ import annotations

import importlib.util
import logging
import os
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from Bio import SeqIO
from Bio.SeqRecord import SeqRecord

logger = logging.getLogger("funsuite.bgc_mac_map")

# 6 biosynthetic classes predicted by BGC-MAC
BIOSYNTHETIC_CLASSES: list[str] = [
    "NRP",
    "Other",
    "Polyketide",
    "RiPP",
    "Saccharide",
    "Terpene",
]

# SMILES token dictionary used in BGC-MAP (138 vocabulary items)
SMILES_TOKEN_DICT: dict[str, int] = {
    "#": 0,
    "%10": 1,
    "%11": 2,
    "%12": 3,
    "%13": 4,
    "%14": 5,
    "%15": 6,
    "%16": 7,
    "%17": 8,
    "%18": 9,
    "%19": 10,
    "%20": 11,
    "%21": 12,
    "%22": 13,
    "%23": 14,
    "%24": 15,
    "%25": 16,
    "%26": 17,
    "(": 18,
    ")": 19,
    ".": 20,
    "1": 21,
    "2": 22,
    "3": 23,
    "4": 24,
    "5": 25,
    "6": 26,
    "7": 27,
    "8": 28,
    "9": 29,
    "=": 30,
    "B": 31,
    "Br": 32,
    "C": 33,
    "Cl": 34,
    "F": 35,
    "I": 36,
    "N": 37,
    "O": 38,
    "P": 39,
    "S": 40,
    "[55Fe+3]": 41,
    "[As+]": 42,
    "[As]": 43,
    "[B-]": 44,
    "[B@-]": 45,
    "[B@@-]": 46,
    "[BH4+3]": 47,
    "[BrH+]": 48,
    "[C+]": 49,
    "[C-]": 50,
    "[C@@H2]": 51,
    "[C@@H]": 52,
    "[C@@]": 53,
    "[Fe+]": 65,
    "[Fe-3]": 66,
    "[Fe-4]": 67,
    "[Fe@@]": 68,
    "[FeH2-2]": 69,
    "[Fe]": 70,
    "[H+]": 71,
    "[H]": 72,
    "[I+]": 73,
    "[IH2]": 74,
    "[K]": 75,
    "[Mo+2]": 76,
    "[N+3]": 77,
    "[N+]": 78,
    "[N-]": 79,
    "[N@+]": 80,
    "[N@@+]": 81,
    "[N@@H+]": 82,
    "[N@@]": 83,
    "[N@H+]": 84,
    "[N@]": 85,
    "[NH+]": 86,
    "[NH-]": 87,
    "[NH2+2]": 88,
    "[NH2+]": 89,
    "[NH2]": 90,
    "[NH3+]": 91,
    "[NH3]": 92,
    "[NH]": 93,
    "[N]": 94,
    "[Na+]": 95,
    "[Na]": 96,
    "[Ni]": 97,
    "[O+]": 98,
    "[O-]": 99,
    "[O@@]": 100,
    "[OH+]": 101,
    "[OH2+]": 102,
    "[O]": 103,
    "[P+]": 104,
    "[P@+]": 105,
    "[P@@H]": 106,
    "[P@@]": 107,
    "[P@H]": 108,
    "[P@]": 109,
    "[PH]": 110,
    "[P]": 111,
    "[S+]": 112,
    "[S-]": 113,
    "[S@+]": 114,
    "[S@@+]": 115,
    "[S@@]": 116,
    "[S@]": 117,
    "[SH+]": 118,
    "[SH]": 119,
    "[S]": 120,
    "[Se+]": 121,
    "[Se@@]": 122,
    "[SeH]": 123,
    "[Se]": 124,
    "[SiH2]": 125,
    "[SiH]": 126,
    "[Si]": 127,
    "[c+]": 128,
    "[c-]": 129,
    "[c@]": 130,
    "[cH-]": 131,
    "[n+]": 132,
    "[nH]": 133,
    "c": 134,
    "n": 135,
    "o": 136,
    "s": 137,
}

SMI_REGEX_PATTERN: str = (
    r"(\[[^\]]+\]|Br?|Cl?|N|O|S|P|F|I|b|c|n|o|s|p|\(|\)|\.|=|#|\+|\\\/|:|@|\?|\>|\*|\$|\%[0-9]{2}|[0-9])"
)

ZENODO_RECORD_ID: str = "20688675"
ZENODO_FILES: dict[str, str] = {
    "MAC_default.ckpt": f"https://zenodo.org/api/records/{ZENODO_RECORD_ID}/files/MAC_default.ckpt/content",
    "MAP_default.ckpt": f"https://zenodo.org/api/records/{ZENODO_RECORD_ID}/files/MAP_default.ckpt/content",
}
ESM2_650M_URL: str = (
    "https://dl.fbaipublicfiles.com/fair-esm/models/esm2_t33_650M_UR50D.pt"
)


def bgc_annotation_root() -> Path:
    """Return root path to EvoCatalysis/BGC_annotation third-party clone or user cache."""
    # 1. Check third_party inside repository
    repo_third_party = (
        Path(__file__).resolve().parent.parent.parent
        / "third_party"
        / "bgc_annotation"
    )
    if repo_third_party.is_dir():
        return repo_third_party

    # 2. Check user cache ~/.funsuite/bgc_annotation
    user_cache = Path.home() / ".funsuite" / "bgc_annotation"
    return user_cache


def get_checkpoint_paths() -> dict[str, Path]:
    """Return expected paths for BGC-MAC, BGC-MAP checkpoints and ESM-2 weights."""
    root = bgc_annotation_root()
    mac_ckpt = root / "ckpt" / "BGC_MAC" / "MAC_default" / "MAC_default.ckpt"
    map_ckpt = root / "ckpt" / "BGC_MAP" / "MAP_default" / "MAP_default.ckpt"

    # ESM-2 650M can be in torch hub cache, bgc_annotation/data, or ~/.funsuite
    esm_hub = (
        Path.home()
        / ".cache"
        / "torch"
        / "hub"
        / "checkpoints"
        / "esm2_t33_650M_UR50D.pt"
    )
    esm_repo = root / "data" / "esm2_t33_650M_UR50D.pt"
    esm_funsuite = Path.home() / ".funsuite" / "esm2_t33_650M_UR50D.pt"

    esm_path = esm_hub
    if not esm_path.is_file():
        if esm_repo.is_file():
            esm_path = esm_repo
        elif esm_funsuite.is_file():
            esm_path = esm_funsuite

    return {
        "mac_ckpt": mac_ckpt,
        "map_ckpt": map_ckpt,
        "esm2_weights": esm_path,
        "root": root,
    }


def check_bgc_annotation_assets() -> dict[str, Any]:
    """Pre-flight check for BGC-MAC and BGC-MAP assets and dependencies.

    Strict rule: No downloads permitted during initialization or execution.
    """
    paths = get_checkpoint_paths()
    status: dict[str, Any] = {
        "tool": "bgc_mac_map",
        "ready": True,
        "packages": {},
        "assets": {},
        "errors": [],
    }

    # Required Python packages
    required_packages = {
        "torch": "torch",
        "esm": "esm",
        "rotary_embedding_torch": "rotary-embedding-torch",
        "hydra": "hydra-core",
        "omegaconf": "omegaconf",
    }
    for mod, pkg in required_packages.items():
        present = importlib.util.find_spec(mod) is not None
        status["packages"][pkg] = present
        if not present:
            status["ready"] = False
            status["errors"].append(
                f"Missing Python package: {pkg} (installed when the environment is created "
                "from environment.yml or workflow/envs/bgc_mac_map.yaml; nothing is "
                "installed at run time)"
            )

    # Check checkpoints and models
    mac_ok = (
        paths["mac_ckpt"].is_file()
        and paths["mac_ckpt"].stat().st_size > 10 * 1024 * 1024
    )
    map_ok = (
        paths["map_ckpt"].is_file()
        and paths["map_ckpt"].stat().st_size > 500 * 1024 * 1024
    )
    esm_ok = (
        paths["esm2_weights"].is_file()
        and paths["esm2_weights"].stat().st_size > 1024 * 1024 * 1024
    )

    status["assets"]["mac_default_ckpt"] = mac_ok
    status["assets"]["map_default_ckpt"] = map_ok
    status["assets"]["esm2_650M_weights"] = esm_ok

    if not mac_ok:
        status["ready"] = False
        status["errors"].append(
            f"BGC-MAC checkpoint missing or corrupt at {paths['mac_ckpt']}. Run 'funsuite setup' during installation."
        )
    if not map_ok:
        status["ready"] = False
        status["errors"].append(
            f"BGC-MAP checkpoint missing or corrupt at {paths['map_ckpt']}. Run 'funsuite setup' during installation."
        )
    if not esm_ok:
        status["ready"] = False
        status["errors"].append(
            f"ESM-2 650M weights missing at {paths['esm2_weights']}. Run 'funsuite setup' during installation."
        )

    return status


def bootstrap_bgc_annotation(
    target_dir: Path | None = None,
    reporter: Any = None,
) -> bool:
    """Download and set up BGC-MAC and BGC-MAP checkpoints and model weights during installation.

    MANDATORY RULE: All downloads must occur during installation ('funsuite setup').
    """
    import subprocess
    import urllib.request

    root = target_dir or bgc_annotation_root()
    root.mkdir(parents=True, exist_ok=True)

    if reporter:
        reporter.initialization("Bootstrapping BGC-MAC and BGC-MAP models...")

    # 1. Check if git clone is needed
    if not (root / "model" / "BGC_models.py").is_file():
        if reporter:
            reporter.initialization(
                f"Cloning EvoCatalysis/BGC_annotation into {root}..."
            )
        cmd = [
            "git",
            "clone",
            "https://github.com/EvoCatalysis/BGC_annotation.git",
            str(root),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0 and not (root / "model" / "BGC_models.py").is_file():
            raise RuntimeError(f"Failed to clone BGC_annotation: {res.stderr}")

    # 2. Download MAC_default.ckpt
    mac_dir = root / "ckpt" / "BGC_MAC" / "MAC_default"
    mac_dir.mkdir(parents=True, exist_ok=True)
    mac_ckpt = mac_dir / "MAC_default.ckpt"
    if not mac_ckpt.is_file() or mac_ckpt.stat().st_size < 10 * 1024 * 1024:
        if reporter:
            reporter.initialization(
                f"Downloading BGC-MAC checkpoint from Zenodo to {mac_ckpt}..."
            )
        urllib.request.urlretrieve(
            ZENODO_FILES["MAC_default.ckpt"], str(mac_ckpt)
        )

    # 3. Download MAP_default.ckpt
    map_dir = root / "ckpt" / "BGC_MAP" / "MAP_default"
    map_dir.mkdir(parents=True, exist_ok=True)
    map_ckpt = map_dir / "MAP_default.ckpt"
    if not map_ckpt.is_file() or map_ckpt.stat().st_size < 500 * 1024 * 1024:
        if reporter:
            reporter.initialization(
                f"Downloading BGC-MAP checkpoint from Zenodo to {map_ckpt}..."
            )
        urllib.request.urlretrieve(
            ZENODO_FILES["MAP_default.ckpt"], str(map_ckpt)
        )

    # 4. Download ESM-2 650M weights
    esm_dir = Path.home() / ".cache" / "torch" / "hub" / "checkpoints"
    esm_dir.mkdir(parents=True, exist_ok=True)
    esm_ckpt = esm_dir / "esm2_t33_650M_UR50D.pt"
    if not esm_ckpt.is_file() or esm_ckpt.stat().st_size < 1024 * 1024 * 1024:
        if reporter:
            reporter.initialization(
                f"Downloading ESM-2 650M model weights to {esm_ckpt}..."
            )
        urllib.request.urlretrieve(ESM2_650M_URL, str(esm_ckpt))

    if reporter:
        reporter.initialization(
            "BGC-MAC and BGC-MAP assets installed successfully."
        )
    return True


def tokenize_smiles(smiles: str) -> list[int]:
    """Tokenize a SMILES string into vocabulary token indices for BGC-MAP."""
    canon_smiles = smiles.strip()
    try:
        from rdkit import Chem

        mol = Chem.MolFromSmiles(smiles)
        if mol is not None:
            canon_smiles = Chem.MolToSmiles(mol)
    except ImportError:
        pass

    tokens = re.findall(SMI_REGEX_PATTERN, canon_smiles)
    vocab_size = len(SMILES_TOKEN_DICT)
    indices = [SMILES_TOKEN_DICT.get(tk, vocab_size) for tk in tokens]
    return indices


def extract_bgc_sequences(
    gbk_path: Path | str,
) -> list[str]:
    """Extract protein/domain amino acid sequences from a BGC GenBank file.

    Follows EvoCatalysis/BGC_annotation logic:
    If CDS features contain aSDomain annotations, domain sequences are used.
    Otherwise, full CDS translation sequences are used.
    """
    path = Path(gbk_path)
    if not path.is_file():
        raise FileNotFoundError(f"GenBank file not found: {gbk_path}")

    records: list[SeqRecord] = list(SeqIO.parse(str(path), "genbank"))
    if not records:
        return []

    cds_list: list[str] = []
    domain_list: list[str] = []

    for record in records:
        for feat in record.features:
            if feat.type == "CDS":
                transl = feat.qualifiers.get("translation")
                if transl and transl[0].strip():
                    cds_list.append(transl[0].strip())
            elif feat.type == "aSDomain":
                transl = feat.qualifiers.get("translation")
                if transl and transl[0].strip():
                    domain_list.append(transl[0].strip())

    # If domain sequences exist, EvoCatalysis prioritizes domain representations
    if domain_list:
        return domain_list
    return cds_list


class BgcMacMapRunner:
    """Inference runner for BGC-MAC and BGC-MAP ensemble models."""

    def __init__(
        self,
        device: str | None = None,
        lazy_load: bool = True,
    ) -> None:
        """Initialize runner.

        Args:
            device: 'cuda', 'cpu', or 'mps'. If None, auto-detected.
            lazy_load: If True, models and weights are loaded on first call.
        """
        import torch

        if device:
            self.device = torch.device(device)
        elif torch.cuda.is_available():
            self.device = torch.device("cuda")
        else:
            self.device = torch.device("cpu")

        self._mac_models: list[Any] | None = None
        self._map_models: list[Any] | None = None
        self._esm_model: Any = None
        self._esm_alphabet: Any = None
        self._esm_batch_converter: Any = None
        self._cache: dict[str, Any] = {}

        self._ensure_paths()

        if not lazy_load:
            self.load_mac_ensemble()
            self.load_map_ensemble()
            self.load_esm_model()

    def _ensure_paths(self) -> None:
        """Ensure third_party repo is available on sys.path for model imports."""
        root = bgc_annotation_root()
        root_str = str(root.resolve())
        if root_str not in sys.path:
            sys.path.insert(0, root_str)

    def load_esm_model(self) -> None:
        """Load ESM-2 650M pretrained embedding model."""
        if self._esm_model is not None:
            return

        import argparse
        import esm
        import torch

        if hasattr(torch.serialization, "add_safe_globals"):
            torch.serialization.add_safe_globals([argparse.Namespace])

        paths = get_checkpoint_paths()
        esm_weights = paths["esm2_weights"]
        if not esm_weights.is_file():
            raise RuntimeError(
                f"ESM-2 650M weights missing at {esm_weights}. "
                "Run 'funsuite setup' or 'funsuite bootstrap-bgc-annotation' during installation."
            )

        logger.info("Loading ESM-2 650M model from %s...", esm_weights)
        try:
            model, alphabet = esm.pretrained.load_model_and_alphabet_local(
                str(esm_weights)
            )
        except Exception:
            # Fallback for PyTorch 2.6+ if esm package call fails with weights_only or missing contact regression
            model_data = torch.load(
                str(esm_weights), map_location="cpu", weights_only=False
            )
            model, alphabet, state_dict = (
                esm.pretrained._load_model_and_alphabet_core_v2(model_data)
            )
            model.load_state_dict(state_dict, strict=False)
        model = model.to(self.device)
        model.eval()

        self._esm_model = model
        self._esm_alphabet = alphabet
        self._esm_batch_converter = alphabet.get_batch_converter()

    def load_mac_ensemble(self) -> list[Any]:
        """Load BGC-MAC 9-model ensemble from checkpoint."""
        if self._mac_models is not None:
            return self._mac_models

        import torch
        from model.BGC_models import BGCClassifier
        from omegaconf import OmegaConf

        paths = get_checkpoint_paths()
        ckpt_path = paths["mac_ckpt"]
        if not ckpt_path.is_file():
            raise RuntimeError(
                f"BGC-MAC checkpoint missing at {ckpt_path}. "
                "Run 'funsuite setup' or 'funsuite bootstrap-bgc-annotation' during installation."
            )

        logger.info("Loading BGC-MAC ensemble checkpoint from %s...", ckpt_path)
        ckpt = torch.load(
            str(ckpt_path), weights_only=False, map_location="cpu"
        )
        cfg = OmegaConf.create(ckpt["config"])
        m_cfg = cfg.model_parameters

        models = []
        for state_dict in ckpt["state_dict"]:
            m = BGCClassifier(
                esm_size=m_cfg.esm_size,
                gearnet_size=getattr(m_cfg, "gearnet_size", 3072),
                num_classes=m_cfg.num_classes,
                attention_dim=m_cfg.attention_dim,
                num_heads=m_cfg.num_heads,
                dropout=m_cfg.dropout,
            )
            m.load_state_dict(state_dict)
            m.to(self.device)
            m.eval()
            models.append(m)

        self._mac_models = models
        return models

    def load_map_ensemble(self) -> list[Any]:
        """Load BGC-MAP 9-model ensemble from checkpoint."""
        if self._map_models is not None:
            return self._map_models

        import torch
        from model.BGC_models import ProductMatching
        from omegaconf import OmegaConf

        paths = get_checkpoint_paths()
        ckpt_path = paths["map_ckpt"]
        if not ckpt_path.is_file():
            raise RuntimeError(
                f"BGC-MAP checkpoint missing at {ckpt_path}. "
                "Run 'funsuite setup' or 'funsuite bootstrap-bgc-annotation' during installation."
            )

        logger.info("Loading BGC-MAP ensemble checkpoint from %s...", ckpt_path)
        ckpt = torch.load(
            str(ckpt_path), weights_only=False, map_location="cpu"
        )
        cfg = OmegaConf.create(ckpt["config"])
        m_cfg = cfg.model_parameters

        models = []
        for state_dict in ckpt["state_dict"]:
            m = ProductMatching(
                esm_size=m_cfg.esm_size,
                gearnet_size=getattr(m_cfg, "gearnet_size", 3072),
                attention_dim=m_cfg.attention_dim,
                num_heads=m_cfg.num_heads,
                vocab_size=m_cfg.vocab_size,
                dropout=m_cfg.dropout,
            )
            m.load_state_dict(state_dict)
            m.to(self.device)
            m.eval()
            models.append(m)

        self._map_models = models
        return models

    def embed_bgc_proteins(
        self,
        sequences: Sequence[str],
        batch_size: int = 16,
    ) -> Any:
        """Compute ESM-2 650M layer 33 representations for BGC protein sequences.

        Returns:
            torch.Tensor of shape (1, num_proteins, 1280)
        """
        import torch

        if not sequences:
            # Return empty embedding tensor
            return torch.zeros((1, 0, 1280), device=self.device)

        self.load_esm_model()

        data = [(f"prot_{i}", seq) for i, seq in enumerate(sequences)]
        embs: list[torch.Tensor] = []

        with torch.no_grad():
            for i in range(0, len(data), batch_size):
                chunk = data[i : i + batch_size]
                _, _, toks = self._esm_batch_converter(chunk)
                # Truncate to maximum 1022 tokens as in EvoCatalysis
                toks = toks[:, :1022].to(self.device)
                out = self._esm_model(
                    toks, repr_layers=[33], return_contacts=False
                )
                reps = out["representations"][33]  # (B, L, 1280)
                # First token index 0 is <s> (BOS) token embedding
                for j in range(len(chunk)):
                    embs.append(reps[j, 0, :].clone())

        # Stack into (1, num_proteins, 1280)
        stacked = torch.stack(embs, dim=0).unsqueeze(0).to(self.device)
        return stacked

    def get_bgc_embedding(
        self,
        gbk_path: Path | str,
        cache_dir: Path | str | None = None,
    ) -> Any:
        """Retrieve or compute ESM-2 embedding tensor for a BGC GenBank file."""
        import torch

        path = Path(gbk_path).resolve()
        bgc_id = path.stem

        # 1. In-memory cache
        if str(path) in self._cache:
            return self._cache[str(path)]

        # 2. Disk cache
        if cache_dir:
            c_dir = Path(cache_dir)
            c_dir.mkdir(parents=True, exist_ok=True)
            disk_cache = c_dir / f"{bgc_id}_esm.pt"
            if disk_cache.is_file():
                emb = torch.load(str(disk_cache), map_location=self.device)
                self._cache[str(path)] = emb
                return emb

        # 3. Compute
        seqs = extract_bgc_sequences(path)
        emb = self.embed_bgc_proteins(seqs)

        # Cache
        self._cache[str(path)] = emb
        if cache_dir:
            c_dir = Path(cache_dir)
            disk_cache = c_dir / f"{bgc_id}_esm.pt"
            torch.save(emb.cpu(), str(disk_cache))

        return emb

    def predict_class(
        self,
        gbk_path: Path | str,
        cache_dir: Path | str | None = None,
    ) -> dict[str, Any]:
        """Predict biosynthetic class probabilities using BGC-MAC ensemble.

        Args:
            gbk_path: Path to BGC GenBank (.gbk) file.
            cache_dir: Optional cache directory for ESM embeddings.

        Returns:
            Dictionary containing:
                - bgc_id: Cluster ID
                - top_class: Top predicted biosynthetic class
                - confidence: Highest class probability
                - probabilities: Dict mapping each class to probability [0.0, 1.0]
        """
        import torch

        path = Path(gbk_path).resolve()
        bgc_id = path.stem
        models = self.load_mac_ensemble()

        emb = self.get_bgc_embedding(path, cache_dir=cache_dir)
        num_proteins = emb.shape[1]

        if num_proteins == 0:
            # Fallback for empty GenBank
            empty_probs = {c: 0.0 for c in BIOSYNTHETIC_CLASSES}
            return {
                "bgc_id": bgc_id,
                "top_class": "Other",
                "confidence": 0.0,
                "probabilities": empty_probs,
                "gbk_file": str(path),
            }

        # class_indices: (1, 6) tensor [0, 1, 2, 3, 4, 5]
        class_tokens = (
            torch.arange(6, device=self.device).unsqueeze(0)
        )  # (1, 6)
        mask = torch.zeros(
            (1, num_proteins), dtype=torch.bool, device=self.device
        )

        all_preds = []
        with torch.no_grad():
            for m in models:
                # forward(pros, class_indices, mask, structure=None)
                logits, _ = m(emb, class_tokens, mask, structure=None)
                # sigmoid output
                probs = torch.sigmoid(logits)  # (1, 6)
                all_preds.append(probs)

            # Average across 9 ensemble models
            mean_probs = (
                torch.stack(all_preds, dim=0).mean(dim=0).squeeze(0)
            )  # (6,)

        prob_dict: dict[str, float] = {}
        for idx, cname in enumerate(BIOSYNTHETIC_CLASSES):
            prob_dict[cname] = round(float(mean_probs[idx].item()), 4)

        top_class = max(prob_dict, key=lambda k: prob_dict[k])
        confidence = prob_dict[top_class]

        return {
            "bgc_id": bgc_id,
            "top_class": top_class,
            "confidence": confidence,
            "probabilities": prob_dict,
            "gbk_file": str(path),
        }

    def match_product(
        self,
        gbk_path: Path | str,
        smiles: str,
        cache_dir: Path | str | None = None,
    ) -> dict[str, Any]:
        """Compute matching probability between a BGC and a candidate SMILES structure using BGC-MAP.

        Args:
            gbk_path: Path to BGC GenBank (.gbk) file.
            smiles: Chemical structure SMILES string.
            cache_dir: Optional cache directory for ESM embeddings.

        Returns:
            Dictionary containing:
                - bgc_id: Cluster ID
                - smiles: Input canonical SMILES
                - match_score: Probability P(SMILES | BGC) in [0.0, 1.0]
        """
        import torch

        path = Path(gbk_path).resolve()
        bgc_id = path.stem
        models = self.load_map_ensemble()

        emb = self.get_bgc_embedding(path, cache_dir=cache_dir)
        num_proteins = emb.shape[1]

        if num_proteins == 0 or not smiles.strip():
            return {
                "bgc_id": bgc_id,
                "smiles": smiles,
                "match_score": 0.0,
                "gbk_file": str(path),
            }

        tokens = tokenize_smiles(smiles)
        if not tokens:
            return {
                "bgc_id": bgc_id,
                "smiles": smiles,
                "match_score": 0.0,
                "gbk_file": str(path),
            }

        subs = (
            torch.tensor(tokens, dtype=torch.long, device=self.device)
            .unsqueeze(0)
        )  # (1, smiles_len)
        mask1 = torch.zeros(
            (1, num_proteins), dtype=torch.bool, device=self.device
        )
        mask2 = torch.zeros(
            (1, len(tokens)), dtype=torch.bool, device=self.device
        )

        all_preds = []
        with torch.no_grad():
            for m in models:
                # forward(pros, subs, structure=None, mask1=None, mask2=None, average_cross_attn=True)
                logits, _ = m(
                    emb,
                    subs,
                    structure=None,
                    mask1=mask1,
                    mask2=mask2,
                    average_cross_attn=True,
                )
                score = torch.sigmoid(logits)  # (1, 1)
                all_preds.append(score)

            mean_score = (
                torch.stack(all_preds, dim=0).mean(dim=0).squeeze().item()
            )

        return {
            "bgc_id": bgc_id,
            "smiles": smiles,
            "match_score": round(float(mean_score), 4),
            "gbk_file": str(path),
        }

    def match_products_batch(
        self,
        gbk_path: Path | str,
        smiles_list: Sequence[str],
        cache_dir: Path | str | None = None,
    ) -> list[dict[str, Any]]:
        """Score multiple candidate SMILES against a single BGC GenBank file."""
        results = []
        for smi in smiles_list:
            res = self.match_product(gbk_path, smi, cache_dir=cache_dir)
            results.append(res)
        return results
