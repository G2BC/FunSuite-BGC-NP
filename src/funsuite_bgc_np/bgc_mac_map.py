"""BGC-MAC and BGC-MAP integration: upstream featurisation, strict checkpoint loading.

BGC-MAC classifies a biosynthetic gene cluster into six biosynthetic classes and BGC-MAP
scores a candidate SMILES against a cluster. Both are the attention ensembles of
Lu et al., *J. Chem. Inf. Model.* (DOI 10.1021/acs.jcim.5c02082); the published weights are
Zenodo record 10.5281/zenodo.20688675 and the code is EvoCatalysis/BGC_annotation.

How FunSuite runs them (T43, T85)
----------------------------------
* **Environment** (T85): the whole stack (torch, fair-esm, rdkit and the rest of the ``ml`` and
  ``bgcmac`` extras) lives only in ``workflow/envs/bgc_mac_map.yaml`` (conda env
  ``funsuite-bgc-mac-map``). ``funsuite setup`` stores its prefix as ``FUNSUITE_BGC_MAC_MAP_ENV``;
  when it is set, the packages are probed in that environment's interpreter and the models run
  there (:func:`bgc_mac_map_python`, strict). Unset, the running environment must carry them, as
  the ``chemical_classification`` rule environment does.
* **Batch driver** (:func:`run_bgc_mac_map_batch`): Chemical Structure and Chemical Classification, ``funsuite bgc-mac`` and
  ``funsuite bgc-map`` hand every region of a sample to one
  ``python -m funsuite_bgc_np.bgc_mac_map_driver`` process (JSON in, JSON out), which runs one
  :class:`BgcMacMapRunner` for the whole batch: the proteins of all its regions are embedded up
  front in the few calls of :meth:`BgcMacMapRunner.prefetch_embeddings`, and each ensemble is
  loaded once.
* **Runner** (:class:`BgcMacMapRunner`, inside that process): the upstream clone
  (:func:`bgc_mac_map_root`) is imported and its own code does the work: featurisation is
  ``data_preparation.BGC.Bgc(gbk, database="new").get_enzyme_list()`` (an aSDomain replaces
  its parent CDS; a CDS without domains contributes its whole translation), the ESM-2
  representations come from a call into upstream's own
  ``data_preparation.esm2_emb_cal.generate_embedding(df, esm_ckpt)`` (T132: FunSuite keeps no
  copy of its loop; it only decides which proteins go into which call, see "Memory of the ESM-2
  embedding" below), the datasets and collate functions are ``MACDataset`` / ``MAPDataset`` /
  ``MAC_collate_fn`` / ``MAP_collate_fn``, the ensembles are built by
  ``experiment.ensemble_utils.generate_ensemblelist`` (strict ``load_state_dict``) and scored by
  ``predict_MAC`` / ``predict_MAP``, and SMILES are canonicalised with RDKit and tokenised by
  ``experiment.train.get_smiles_index`` exactly as ``experiment/predict_new.py`` does. No
  FunSuite code reproduces an upstream function.
* **Subprocess** (:func:`run_upstream_predict`): runs ``experiment/predict_new.py`` unchanged and
  parses its CSV, with the same interpreter. This is the ground truth the runner and the driver
  are tested against (``tests/test_bgc_mac_map.py``); ``funsuite bgc-mac --upstream-cli``
  exposes it.

Memory of the ESM-2 embedding (T112, T132)
------------------------------------------
``generate_embedding(df, esm_ckpt)`` reloads the 650M model on every call, has no batching hook and
fixes ``batch_size=32``: it flattens the proteins of every row of ``df`` into one list and embeds
consecutive runs of 32, so a batch spans BGC boundaries and is padded by the alphabet's batch
converter to the longest protein it holds. On the CPU fair-esm 2.0.0's rotary attention
materialises the scores (``torch.bmm``, ``masked_fill``, ``softmax``: about two float32
``heads x T x T`` matrices per protein), so the working set of one batch of ``B`` proteins
padded to ``T`` tokens is about ``190 * B * T^2 + 115000 * B * T`` bytes on top of the model
(:func:`esm_batch_bytes`; measured on the development Mac, ``docs/chemical_classification.md``):
one 3839-aa protein in a batch of 15 is ~49 GB, matching the 38-50 GB peaks that swapped a 32 GB
machine (T85). One call over a whole sample would pad 31 proteins to its longest one, so
:meth:`BgcMacMapRunner.prefetch_embeddings` plans the calls (:func:`plan_esm_calls`): when upstream's
own batches over the sample's proteins in their order all fit ``FUNSUITE_BGC_MAC_MAP_ESM_MB``
(default 8000 MB: :func:`esm_working_set_limit`) it makes that single call, exactly what upstream
does with a frame of many BGCs; otherwise it hands upstream's function one frame row per protein,
the sample's proteins sorted by length, longest first, in as many calls as it takes for every batch
of every call to fit (a call that cannot hold a full batch of 32 at its longest protein holds only
the proteins that fit, and the first call that can holds all that remain). The upstream function is
called unchanged; only its input is arranged. This changes only the padding a protein sees (the
attention mask ignores padding), which moves the representations by float rounding only
(measured: the docs), and every result records it (``esm_batching``). A protein that does not fit
the limit even alone is refused with its name, length and the memory it needs
(:class:`EsmMemoryError`); the region then has no BGC-MAC / BGC-MAP value and the warning says
why. On CUDA upstream's own truncation to 1022 tokens bounds the batch, so none of this applies
there: one call, upstream's batches.

Every asset (two ensemble checkpoints, the ESM-2 650M weights and their contact-regression
head) is downloaded by ``funsuite setup`` only and md5-verified against the Zenodo records
before it is loaded; nothing is downloaded at run time. The clone is pinned like MASPR's and
NP-Classifier's (T297): ``funsuite setup`` checks out :data:`BGC_MAC_MAP_PINNED_SHA`, and the
pre-flight refuses a clone whose ``HEAD`` is another commit. A cluster that upstream cannot score
(no CDS translation) yields ``None`` values plus a warning, never a default class or a 0.0.

Upstream quirks that are reproduced deliberately (do not "fix" them here):
* ``generate_embedding`` truncates sequences to 1022 tokens only when it runs on CUDA; on CPU
  the whole translation is embedded. ``esm_truncated_to_1022`` in every result records which
  branch ran. The same region can therefore score differently on a CUDA host and on a CPU one:
  a protein longer than 1020 residues is cut on CUDA and whole on the CPU. FunSuite does not
  change this.
* ``experiment/predict_new.py`` names its class columns ``NRP, Other, Polyketdie, RiPP,
  Saccharide, Terpene`` (sic) and rounds MAC probabilities to two decimals; its ``--ckpt``
  defaults to ``MAC_default`` even in MAP mode, so the subprocess mode passes ``--ckpt MAP_default``.
* ``experiment/trainer.py`` imports ``torch.utils.tensorboard`` at module level; tensorboard then
  probes for TensorFlow, which crashes next to torch on hosts where a TensorFlow wheel is also
  installed. tensorboard's documented opt-out, a ``tensorboard.compat.notf`` marker module, makes
  it use its own stub instead. Prediction never writes a summary, so the numbers are unaffected.
* ``predict_new.py`` loads the MAP checkpoint without ``map_location`` although its tensors were
  saved on CUDA, so on a CPU-only host the unmodified script cannot open it. The subprocess mode's
  ``sitecustomize`` therefore defaults ``torch.load``'s ``map_location`` to ``"cpu"`` when CUDA is
  unavailable (what torch's own error message prescribes); it is a no-op on CUDA hosts. The
  in-process runner passes ``map_location="cpu"`` explicitly, as upstream's MAC branch does.

References:
    Lu et al. 2025/2026, J. Chem. Inf. Model., DOI 10.1021/acs.jcim.5c02082
    Weights: https://doi.org/10.5281/zenodo.20688675 (concept 10.5281/zenodo.15206671)
    ESM-2 650M: Lin et al. 2023, Science; weights https://doi.org/10.5281/zenodo.7566741
    Source: https://github.com/EvoCatalysis/BGC_annotation
"""

from __future__ import annotations

import csv
import hashlib
import json
import logging
import os
import pickle
import shutil
import subprocess
import sys
import tempfile
import types
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from functools import partial
from pathlib import Path
from typing import Any, NamedTuple

from .consolidation.models import upstream_method
from .defaults import resolve_cpus, thread_environment
from .reporting import TimeLimit, guard_process, run_installation, run_process
from .structure_completeness import WildcardSmilesError, refuse_wildcard
from .tool_assets import (
    HOME,
    THIRD_PARTY,
    asset_dir_override,
    asset_dir_variable,
    asset_root_hint,
    default_asset_root,
    tool_asset_root,
)
from .tool_envs import (
    env_bin_dir,
    env_python,
    module_status,
    tool_subprocess_env,
    unset_variable_note,
)

logger = logging.getLogger("funsuite.bgc_mac_map")

#: FunSuite's names for the six BGC-MAC classes, in checkpoint index order.
BIOSYNTHETIC_CLASSES: list[str] = [
    "NRP",
    "Other",
    "Polyketide",
    "RiPP",
    "Saccharide",
    "Terpene",
]
#: Column order written by ``experiment/predict_new.py`` (``biosyn_class`` there); "Polyketdie"
#: is upstream's typo and is kept verbatim so the CSV parser matches the real file.
UPSTREAM_MAC_COLUMNS: list[str] = ["NRP", "Other", "Polyketdie", "RiPP", "Saccharide", "Terpene"]
UPSTREAM_TO_FUNSUITE_CLASS: dict[str, str] = dict(
    zip(UPSTREAM_MAC_COLUMNS, BIOSYNTHETIC_CLASSES, strict=True)
)
UPSTREAM_MAP_COLUMNS: list[str] = ["", "Gbk_file", "Prospective Product", "Probability"]

#: The dedicated environment (T85) and the variable naming its prefix (or ``bin/``).
BGC_MAC_MAP_ENV_FILE = "workflow/envs/bgc_mac_map.yaml"
BGC_MAC_MAP_ENV_NAME = "funsuite-bgc-mac-map"
BGC_MAC_MAP_ENV_VAR = "FUNSUITE_BGC_MAC_MAP_ENV"
#: Overrides :func:`bgc_mac_map_root` (T89); named after the tool, like the variable above.
BGC_MAC_MAP_DIR_VAR = asset_dir_variable("bgc_mac_map")
#: The name both default clone directories had until T292 (after upstream's repository). A clone
#: left there is never read; the pre-flight only says so (:func:`retired_default_roots`).
RETIRED_CLONE_DIR_NAME = "bgc_annotation"
#: What :func:`run_bgc_mac_map_batch` runs with that environment's interpreter.
DRIVER_MODULE = "funsuite_bgc_np.bgc_mac_map_driver"

ZENODO_RECORD_ID: str = "20688675"
ESM_ZENODO_RECORD_ID: str = "7566741"
UPSTREAM_REPO_URL: str = "https://github.com/EvoCatalysis/BGC_annotation.git"
#: Commit "latest code", 2025-12-19: upstream's ``main`` (``git ls-remote``, 2026-10-21; the
#: repository has no releases), the commit the ground-truth CSVs of ``tests/fixtures/bgc_mac``
#: were written with (T297). :func:`bootstrap_bgc_mac_map` checks it out and
#: :func:`check_bgc_mac_map_assets` refuses a clone at any other commit.
BGC_MAC_MAP_PINNED_SHA: str = "d6119811d9c1bab2ea45ef77fc5d20dfb6fc3361"

METHOD_BGC_MAC: str = upstream_method("bgc-mac", f"zenodo-{ZENODO_RECORD_ID}")
METHOD_BGC_MAP: str = upstream_method("bgc-map", f"zenodo-{ZENODO_RECORD_ID}")

#: The role a BGC-MAC value has in every record that carries one (decision 55, T455): an opinion beside the other classes,
#: never the class of the cluster. ``funsuite_rule_based_class``, the MIBiG hit's class and the Chemical Structure route do
#: not read it, and nothing overrides a class with it.
BGC_MAC_ROLE: str = "secondary_opinion"

#: What was measured about BGC-MAC's correctness, worded ONCE (decision 55, T455): the ``funsuite chemical-classification
#: --bgc-mac`` and ``funsuite bgc-mac`` help, the run log, every record BGC-MAC answered
#: (``ChemicalClassification.bgc_mac_correctness_note``), ``docs/chemical_classification.md`` and the data dictionary quote
#: it. The figures are the assessment of 2026-10-23 on the reference genome (audit finding CHEM-05; Claude Science M3 and
#: M10); ``third_party/bgc_mac_map/configs/dataset.yaml`` names the training data (``mibig_json_4.0`` and ``mibig_gbk_4.0``).
#: A figure measured again changes here and nowhere else; the web never shows BGC-MAC (decision 55).
BGC_MAC_CORRECTNESS_NOTE: str = (
    "BGC-MAC is a secondary opinion and never sets a class. Measured on the 21 characterised Aspergillus fumigatus Af293 "
    "clusters, its class matched the known compound family 6 times, and it called Terpene for 27 of 53 BGCs; its top "
    "probability does not predict correctness (correct for 1 of 5 below 0.6, 2 of 10 from 0.6 to 0.8, 3 of 6 at 0.8 or above). "
    "It is trained on MIBiG 4.0, so it is in-distribution for any genome with MIBiG entries and no clean evaluation on "
    "curated fungal clusters is possible."
)

#: The training-set caveat of BGC-MAP, worded ONCE (the user's decision of 2026-10-28 on card T455's point 5: BGC-MAP stays
#: as it is, and this is stated wherever its score is shown). It is on the ``funsuite chemical-structure --skip-bgc-map`` and
#: ``funsuite bgc-map`` help, in the run log of every BGC-MAP run, in ``docs/chemical_structure.md`` and in the web, which
#: mirrors it in ``web/src/utils/bgcMapCaveat.ts`` (a test reads this constant and fails a copy that differs).
BGC_MAP_TRAINING_CAVEAT: str = (
    "BGC-MAP is trained on MIBiG 4.0, which contains Aspergillus fumigatus Af293, so a score for that reference genome is "
    "in-distribution; its correctness has not been measured."
)

#: Every downloadable asset: URL, byte size and md5 as published (Zenodo 20688675 for the
#: ensembles, Zenodo 7566741 for ESM-2; the fair-esm CDN serves the same ESM files) and the
#: path relative to the clone root where upstream expects it (``predict_new.py`` reads the
#: checkpoints under ``ckpt/`` and ESM-2 plus its regression head, co-located, under ``data/``).
ASSET_FILES: dict[str, dict[str, Any]] = {
    "MAC_default.ckpt": {
        "url": f"https://zenodo.org/api/records/{ZENODO_RECORD_ID}/files/MAC_default.ckpt/content",
        "md5": "a310297405b44a4c2ac5e8a92c1273dd",
        "size": 80_784_014,
        "relpath": "ckpt/BGC_MAC/MAC_default/MAC_default.ckpt",
    },
    "MAP_default.ckpt": {
        "url": f"https://zenodo.org/api/records/{ZENODO_RECORD_ID}/files/MAP_default.ckpt/content",
        "md5": "9b369317e9e59859ad1a33b72e690c8b",
        "size": 1_186_519_414,
        "relpath": "ckpt/BGC_MAP/MAP_default/MAP_default.ckpt",
    },
    "esm2_t33_650M_UR50D.pt": {
        "url": "https://dl.fbaipublicfiles.com/fair-esm/models/esm2_t33_650M_UR50D.pt",
        "md5": "ba6d997e29db07a2ad9dca20e024b102",
        "size": 2_604_537_549,
        "relpath": "data/esm2_t33_650M_UR50D.pt",
    },
    "esm2_t33_650M_UR50D-contact-regression.pt": {
        "url": "https://dl.fbaipublicfiles.com/fair-esm/regression/esm2_t33_650M_UR50D-contact-regression.pt",
        "md5": "743354dd846c9460fd2fe50892033543",
        "size": 3_687,
        "relpath": "data/esm2_t33_650M_UR50D-contact-regression.pt",
    },
}
ESM_ASSETS: tuple[str, str] = (
    "esm2_t33_650M_UR50D.pt",
    "esm2_t33_650M_UR50D-contact-regression.pt",
)

#: Files of the upstream clone that the in-process and subprocess paths import or run.
UPSTREAM_REQUIRED_FILES: tuple[str, ...] = (
    "model/BGC_models.py",
    "data_preparation/BGC.py",
    "data_preparation/esm2_emb_cal.py",
    "data_preparation/BGCdataset.py",
    "experiment/dataloaders.py",
    "experiment/ensemble_utils.py",
    "experiment/train.py",
    "experiment/predict_new.py",
    "configs/dataset.yaml",
)

#: ``{import name: pip name}`` of everything the upstream modules import at load time.
REQUIRED_PACKAGES: dict[str, str] = {
    "torch": "torch",
    "esm": "fair-esm",
    "rdkit": "rdkit",
    "hydra": "hydra-core",
    "omegaconf": "omegaconf",
    "rotary_embedding_torch": "rotary-embedding-torch",
    "sklearn": "scikit-learn",
    "pandas": "pandas",
    "tensorboard": "tensorboard",
    "pytz": "pytz",
    "gradnorm_pytorch": "gradnorm-pytorch",
    "Bio": "biopython",
    "tqdm": "tqdm",
}

#: What the driver itself needs besides :data:`REQUIRED_PACKAGES`: the funsuite package, which
#: ``bgc_mac_map.yaml`` installs editable (``python -m funsuite_bgc_np.bgc_mac_map_driver``).
DRIVER_PACKAGES: dict[str, str] = {**REQUIRED_PACKAGES, "funsuite_bgc_np": "funsuite-bgc-np"}

#: ``sitecustomize`` placed on the PYTHONPATH of the subprocess mode (module docstring, quirks):
#: tensorboard's ``notf`` opt-out marker (also registered in-process by
#: :func:`prepare_upstream_imports`) and, on hosts without CUDA only, a CPU default for
#: ``torch.load``'s ``map_location`` so the CUDA-saved MAP checkpoint can be opened.
UPSTREAM_SITECUSTOMIZE: str = '''import sys, types
sys.modules.setdefault("tensorboard.compat.notf", types.ModuleType("tensorboard.compat.notf"))
import torch
if not torch.cuda.is_available():
    _torch_load = torch.load

    def _cpu_default_load(*args, **kwargs):
        kwargs.setdefault("map_location", "cpu")
        return _torch_load(*args, **kwargs)

    torch.load = _cpu_default_load
'''


# ---------------------------------------------------------------------------------------------
# Locations, pre-flight, checksums, bootstrap
# ---------------------------------------------------------------------------------------------


def bgc_mac_map_root() -> Path:
    """Root of the EvoCatalysis/BGC_annotation clone and its checkpoints.

    ``FUNSUITE_BGC_MAC_MAP_DIR`` when it is set (strict, :func:`tool_assets.tool_asset_root`),
    else ``third_party/bgc_mac_map`` of the checkout, where ``funsuite setup`` clones it, like
    every other upstream clone (board decision 23). Nothing under ``~/.funsuite/`` is read for this
    tool (the user, 2026-10-19, T292): the earlier defaults, ``third_party/`` when present else
    ``~/.funsuite/``, under upstream's repository name, are only named by the pre-flight
    (:func:`retired_default_roots`).
    """
    return tool_asset_root("bgc_mac_map")


def retired_default_roots() -> list[Path]:
    """The earlier default clone directories that exist on this host, ``third_party/`` first. Never
    read: the pre-flight only names them, so that a clone that stopped being found is explained.

    They are upstream's repository name (:data:`RETIRED_CLONE_DIR_NAME`) under either base, the two
    defaults before T292, and ``~/.funsuite/bgc_mac_map``, the per-user fallback T292 first kept and
    then dropped the same day.
    """
    candidates = (
        default_asset_root("bgc_mac_map", THIRD_PARTY, RETIRED_CLONE_DIR_NAME),
        default_asset_root("bgc_mac_map", HOME, RETIRED_CLONE_DIR_NAME),
        default_asset_root("bgc_mac_map", HOME),
    )
    return [path for path in candidates if path.is_dir()]


def retired_root_note(root: Path) -> str:
    """What the pre-flight adds to a missing or incomplete clone at the default ``root`` when an
    earlier default directory exists (empty when ``FUNSUITE_BGC_MAC_MAP_DIR`` chose ``root``).

    A move is offered only while ``root`` is free, and only for the first directory listed, so that
    one command keeps the files: ``third_party/`` of the checkout first.
    """
    if asset_dir_override("bgc_mac_map") is not None:
        return ""
    retired = [str(path) for path in retired_default_roots()]
    if not retired:
        return ""
    names = retired[0] if len(retired) == 1 else ", ".join(retired[:-1]) + " and " + retired[-1]
    verb = "is" if len(retired) == 1 else "are"
    note = (
        f" {names} {verb} no longer read (since T292 the clone's one default directory is {root}): "
        f"'funsuite setup --tools bgc_mac_map' installs the clone there"
    )
    if not root.exists():
        note += f", or 'mv {retired[0]} {root}' keeps its files"
    return note + "."


def bgc_mac_map_python() -> Path:
    """Interpreter that runs BGC-MAC / BGC-MAP: the ``funsuite-bgc-mac-map`` environment's when
    ``FUNSUITE_BGC_MAC_MAP_ENV`` is set (strict), else this one (inside that environment or its
    Snakemake rule environment). The path may not exist; the pre-flight reports it."""
    return env_python(BGC_MAC_MAP_ENV_VAR) or Path(sys.executable)


def bgc_mac_map_env_hint() -> str:
    """Where BGC-MAC/BGC-MAP's runtime was looked up and where it lives, for the diagnostics."""
    bin_dir = env_bin_dir(BGC_MAC_MAP_ENV_VAR)
    where = (
        f"{BGC_MAC_MAP_ENV_VAR} names {bin_dir}"
        if bin_dir is not None
        else f"{BGC_MAC_MAP_ENV_VAR} is not set, so this environment ({sys.prefix}) was checked"
    )
    return (
        f"{where}. BGC-MAC/BGC-MAP's runtime (torch, fair-esm, rdkit and the rest of the 'ml' "
        f"and 'bgcmac' extras) lives only in conda env '{BGC_MAC_MAP_ENV_NAME}' "
        f"({BGC_MAC_MAP_ENV_FILE}), which 'funsuite setup --tools bgc_mac_map' creates and "
        f"stores in {BGC_MAC_MAP_ENV_VAR}; environment.yml and workflow/envs/raichu.yaml do not "
        f"carry it.{unset_variable_note(BGC_MAC_MAP_ENV_VAR)}"
    )


def bgc_mac_map_package_status() -> dict[str, bool]:
    """``{pip name: importable}`` of :data:`DRIVER_PACKAGES` in :func:`bgc_mac_map_python`."""
    python = bgc_mac_map_python()
    if not python.is_file():
        return {pip: False for pip in DRIVER_PACKAGES.values()}
    return module_status(python, DRIVER_PACKAGES)


def bgc_mac_map_subprocess_env(threads: int | None = None) -> dict[str, str]:
    """Environment of a process run with :func:`bgc_mac_map_python`: from another environment,
    its ``bin/`` leads ``PATH`` and none of this environment's ``PYTHONPATH`` reaches it
    (:func:`tool_envs.tool_subprocess_env`); inside it, everything is inherited. The OpenMP /
    BLAS thread pools torch loads with are set to ``threads`` (``None``: every available CPU;
    T100), so they follow the job's allocation instead of a library default."""
    bin_dir = env_bin_dir(BGC_MAC_MAP_ENV_VAR)
    env = tool_subprocess_env(bin_dir) if bin_dir is not None else dict(os.environ)
    return thread_environment(threads, base=env)


def get_checkpoint_paths(root: Path | None = None) -> dict[str, Path]:
    """Paths of the clone, the checkpoints, the co-located ESM-2 files and the predict script."""
    root = root or bgc_mac_map_root()
    return {
        "root": root,
        "mac_ckpt": root / ASSET_FILES["MAC_default.ckpt"]["relpath"],
        "map_ckpt": root / ASSET_FILES["MAP_default.ckpt"]["relpath"],
        "esm2_weights": root / ASSET_FILES["esm2_t33_650M_UR50D.pt"]["relpath"],
        "esm2_regression": root / ASSET_FILES["esm2_t33_650M_UR50D-contact-regression.pt"]["relpath"],
        "predict_script": root / "experiment" / "predict_new.py",
        "esm_cache_dir": root / "data" / "esm_cache",
    }


def _asset_path(name: str, root: Path) -> Path:
    return root / ASSET_FILES[name]["relpath"]


def _md5(path: Path, chunk_size: int = 8 * 1024 * 1024) -> str:
    digest = hashlib.md5()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _size_ok(path: Path, expected: int) -> bool:
    try:
        return path.is_file() and path.stat().st_size == expected
    except OSError:
        return False


def clone_commit(root: Path | None = None) -> str | None:
    """Full commit of the clone's HEAD, or ``None`` when it is not a git checkout."""
    root = root or bgc_mac_map_root()
    git = shutil.which("git")
    if git is None or not (root / ".git").exists():
        return None
    try:
        res = subprocess.run(
            [git, "-C", str(root), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if res.returncode != 0:
        return None
    return res.stdout.strip() or None


def verify_asset_checksums(
    names: Sequence[str] | None = None, root: Path | None = None
) -> dict[str, str]:
    """md5-verify assets against the published checksums; raise on any mismatch.

    Returns ``{name: md5}`` for the verified files. A missing or corrupt file raises
    ``RuntimeError`` naming it and ``funsuite setup``; nothing is re-downloaded here.
    """
    root = root or bgc_mac_map_root()
    names = list(names) if names else list(ASSET_FILES)
    digests: dict[str, str] = {}
    problems: list[str] = []
    for name in names:
        path = _asset_path(name, root)
        expected = ASSET_FILES[name]["md5"]
        if not path.is_file():
            problems.append(f"{name}: missing at {path}")
            continue
        digest = _md5(path)
        digests[name] = digest
        if digest != expected:
            problems.append(f"{name}: md5 {digest} != published {expected} ({path})")
    if problems:
        raise RuntimeError(
            "BGC-MAC/BGC-MAP asset verification failed:\n  - "
            + "\n  - ".join(problems)
            + "\nRun 'funsuite setup --tools bgc_mac_map' (or 'funsuite bootstrap-bgc-mac-map') during "
            "installation to re-download the published files; nothing is downloaded at run time."
        )
    return digests


def check_bgc_mac_map_assets(verify_checksums: bool = False) -> dict[str, Any]:
    """Pre-flight for BGC-MAC and BGC-MAP: packages, the clone (its files and its ``HEAD`` at
    :data:`BGC_MAC_MAP_PINNED_SHA`) and assets. Downloads nothing.

    The packages are probed in the interpreter that will run them (:func:`bgc_mac_map_python`:
    ``funsuite-bgc-mac-map`` through ``FUNSUITE_BGC_MAC_MAP_ENV``, else this one), without
    importing anything. Assets are checked by exact byte size (as published) so the gate stays
    cheap; the runner md5-verifies every file once more before loading it.
    ``verify_checksums=True`` does the md5 pass here as well.
    """
    paths = get_checkpoint_paths()
    root = paths["root"]
    python = bgc_mac_map_python()
    status: dict[str, Any] = {
        "name": "bgc_mac_map",
        "tool": "bgc_mac_map",
        "ready": True,
        "packages": {},
        "assets": {},
        "errors": [],
        "root": str(root),
        "interpreter": str(python),
    }

    packages = bgc_mac_map_package_status()
    status["packages"].update(packages)
    missing_packages = [pkg for pkg, present in packages.items() if not present]
    if missing_packages:
        status["ready"] = False
        where = f"no interpreter at {python}" if not python.is_file() else f"missing for {python}"
        status["errors"].append(
            f"BGC-MAC/BGC-MAP Python packages are missing ({where}): "
            f"{', '.join(missing_packages)}. {bgc_mac_map_env_hint()} Nothing is pip-installed "
            "by 'funsuite setup' or at run time."
        )

    try:
        esm_working_set_limit()
    except ValueError as exc:  # a set but unusable limit stops the run here, not inside the driver
        status["ready"] = False
        status["errors"].append(str(exc))

    setup_hint = "Run 'funsuite setup --tools bgc_mac_map' during installation."
    missing_files = [rel for rel in UPSTREAM_REQUIRED_FILES if not (root / rel).is_file()]
    clone_problem: str | None = None
    if missing_files:
        clone_problem = (
            f"EvoCatalysis/BGC_annotation clone incomplete at {root} (missing "
            f"{', '.join(missing_files)}). {setup_hint}{asset_root_hint('bgc_mac_map')}"
            f"{retired_root_note(root)}"
        )
    else:
        head = clone_commit(root)
        if head is None:
            clone_problem = (
                f"EvoCatalysis/BGC_annotation clone at {root} is not a git checkout, so its commit "
                f"cannot be verified against the pinned {BGC_MAC_MAP_PINNED_SHA}. Move it aside and run "
                "'funsuite setup --tools bgc_mac_map' during installation: it clones the pinned commit "
                f"there.{asset_root_hint('bgc_mac_map')}"
            )
        elif head != BGC_MAC_MAP_PINNED_SHA:
            clone_problem = (
                f"EvoCatalysis/BGC_annotation clone at {root} is at commit {head}, not the pinned "
                f"{BGC_MAC_MAP_PINNED_SHA}. Run 'funsuite setup --tools bgc_mac_map' during installation: "
                f"it checks out the pinned commit.{asset_root_hint('bgc_mac_map')}"
            )
    status["assets"]["upstream_clone"] = clone_problem is None
    if clone_problem:
        status["ready"] = False
        status["errors"].append(clone_problem)

    asset_keys = {
        "MAC_default.ckpt": "mac_default_ckpt",
        "MAP_default.ckpt": "map_default_ckpt",
        "esm2_t33_650M_UR50D.pt": "esm2_650M_weights",
        "esm2_t33_650M_UR50D-contact-regression.pt": "esm2_650M_contact_regression",
    }
    for name, key in asset_keys.items():
        path = _asset_path(name, root)
        ok = _size_ok(path, ASSET_FILES[name]["size"])
        status["assets"][key] = ok
        if not ok:
            status["ready"] = False
            status["errors"].append(
                f"{name} missing or not the published file (expected {ASSET_FILES[name]['size']} bytes) "
                f"at {path}. Run 'funsuite setup --tools bgc_mac_map' during installation."
            )

    if verify_checksums and status["ready"]:
        try:
            status["checksums"] = verify_asset_checksums(root=root)
        except RuntimeError as exc:
            status["ready"] = False
            status["errors"].append(str(exc))

    return status


def _download(url: str, dest: Path, reporter: Any = None) -> None:
    """Fetch ``url`` to ``dest`` through a ``.part`` file (installation only)."""
    import urllib.request

    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    if reporter:
        reporter.initialization(f"Downloading {dest.name} from {url} ...")
    urllib.request.urlretrieve(url, str(part))
    os.replace(part, dest)


def _link_or_copy(source: Path, dest: Path) -> None:
    """Expose ``source`` at ``dest`` (symlink, else copy) so upstream finds it under ``data/``."""
    if dest.is_symlink() or dest.exists():
        if dest.resolve() == source.resolve():
            return
        dest.unlink()
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        dest.symlink_to(source.resolve())
    except OSError:
        shutil.copyfile(source, dest)


def torch_hub_checkpoints_dir() -> Path:
    """Where fair-esm reads its checkpoints: ``torch.hub.get_dir()/checkpoints``.

    Resolved the way torch resolves it (``$TORCH_HOME``, else ``$XDG_CACHE_HOME/torch``, else
    ``~/.cache/torch``) and without importing torch, so every FunSuite bootstrapper fills the
    same cache. Hard-coding ``~/.cache`` here made ``funsuite setup`` download the 2.6 GB ESM-2
    weights a second time on any host that sets ``TORCH_HOME`` (T37).
    """
    raw = os.environ.get("TORCH_HOME")
    if raw:
        return Path(raw).expanduser() / "hub" / "checkpoints"
    cache = os.environ.get("XDG_CACHE_HOME")
    base = Path(cache).expanduser() if cache else Path.home() / ".cache"
    return base / "torch" / "hub" / "checkpoints"


def _git(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    git = shutil.which("git")
    if git is None:
        raise RuntimeError("git is required to clone BGC_annotation during installation and is not on PATH.")
    return run_installation(
        [git, *args],
        what=f"The BGC_annotation clone (git {args[0]})",
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def _say(message: str, reporter: Any = None) -> None:
    if reporter:
        reporter.initialization(message)
    else:
        print(f"  ➜ {message}")


def bootstrap_bgc_mac_map(
    target_dir: Path | None = None,
    reporter: Any = None,
    hub_dir: Path | None = None,
) -> bool:
    """Clone the upstream code at the pinned commit and fetch + md5-verify every asset
    (``funsuite setup`` only).

    Idempotent: an existing clone is fetched and moved to :data:`BGC_MAC_MAP_PINNED_SHA` only when
    its HEAD differs, and the commit it was at is reported (T297). The ESM-2 files are downloaded
    into the torch hub cache (``hub_dir``, default :func:`torch_hub_checkpoints_dir`, where
    fair-esm keeps them) and linked into the clone's ``data/`` directory, which is where
    ``predict_new.py`` and the in-process runner read them (upstream's ``.gitignore`` ignores
    ``ckpt/`` and ``data/``, so a checkout leaves them alone). A file whose md5 does not match the
    published record is deleted and the setup fails.
    """
    root = target_dir or bgc_mac_map_root()
    root.mkdir(parents=True, exist_ok=True)
    hub_dir = hub_dir or torch_hub_checkpoints_dir()

    _say(
        f"Bootstrapping BGC-MAC and BGC-MAP (code at {BGC_MAC_MAP_PINNED_SHA[:12]}, checkpoints, ESM-2 650M)...",
        reporter,
    )

    if not (root / ".git").exists():
        _say(f"Cloning {UPSTREAM_REPO_URL} into {root}...", reporter)
        res = _git(["clone", UPSTREAM_REPO_URL, str(root)])
        if res.returncode != 0:
            raise RuntimeError(f"Failed to clone BGC_annotation into {root}: {res.stderr.strip()}")
    head = clone_commit(root)
    if head != BGC_MAC_MAP_PINNED_SHA:
        _say(
            f"The BGC_annotation clone at {root} is at commit {head or '(unreadable)'}, not the pinned "
            f"{BGC_MAC_MAP_PINNED_SHA}: checking out the pinned commit...",
            reporter,
        )
        fetch = _git(["fetch", "--quiet", "origin"], cwd=root)
        if fetch.returncode != 0:
            logger.warning("git fetch in %s failed: %s", root, fetch.stderr.strip())
        res = _git(["checkout", "--quiet", "--detach", BGC_MAC_MAP_PINNED_SHA], cwd=root)
        if res.returncode != 0:
            raise RuntimeError(
                f"Could not check out BGC_annotation commit {BGC_MAC_MAP_PINNED_SHA} in {root}: "
                f"{res.stderr.strip()}"
            )
    if not (root / "experiment" / "predict_new.py").is_file():
        raise RuntimeError(
            f"The BGC_annotation clone at {root} has no experiment/predict_new.py at commit "
            f"{BGC_MAC_MAP_PINNED_SHA}: restore the clone's files ('git -C {root} checkout -- .') or delete "
            "the directory, and rerun 'funsuite setup --tools bgc_mac_map'."
        )

    for name in ("MAC_default.ckpt", "MAP_default.ckpt"):
        spec = ASSET_FILES[name]
        dest = _asset_path(name, root)
        if not _size_ok(dest, spec["size"]):
            if dest.exists():
                dest.unlink()
            _download(spec["url"], dest, reporter)

    for name in ESM_ASSETS:
        spec = ASSET_FILES[name]
        hub_file = hub_dir / name
        if not _size_ok(hub_file, spec["size"]):
            if hub_file.exists():
                hub_file.unlink()
            _download(spec["url"], hub_file, reporter)
        dest = _asset_path(name, root)
        if not _size_ok(dest, spec["size"]) or dest.is_symlink():
            _link_or_copy(hub_file, dest)

    _say("Verifying md5 checksums against the Zenodo records...", reporter)
    try:
        digests = verify_asset_checksums(root=root)
    except RuntimeError as exc:
        for name in ASSET_FILES:
            path = _asset_path(name, root)
            if path.is_file() and not path.is_symlink() and _md5(path) != ASSET_FILES[name]["md5"]:
                path.unlink()
        raise RuntimeError(f"{exc}\nCorrupt downloads were removed; rerun 'funsuite setup'.") from exc

    get_checkpoint_paths(root)["esm_cache_dir"].mkdir(parents=True, exist_ok=True)
    for name, digest in digests.items():
        _say(f"  {name}: md5 {digest} OK", reporter)
    _say(f"BGC-MAC and BGC-MAP assets installed and verified: {root} @ {BGC_MAC_MAP_PINNED_SHA[:12]}.", reporter)
    return True


def prepare_upstream_imports(root: Path | None = None) -> Path:
    """Make the clone importable (``model``, ``data_preparation``, ``experiment`` packages).

    Also registers tensorboard's ``notf`` opt-out so that importing ``experiment.trainer``
    (through ``ensemble_utils`` / ``train``) never loads TensorFlow; see the module docstring.
    """
    root = root or bgc_mac_map_root()
    root_str = str(root.resolve())
    if root_str not in sys.path:
        sys.path.insert(0, root_str)
    sys.modules.setdefault("tensorboard.compat.notf", types.ModuleType("tensorboard.compat.notf"))
    return root


def upstream_clone_commit(root: Path | None = None) -> str | None:
    """Short git commit of the clone, for provenance (``None`` when unavailable)."""
    root = root or bgc_mac_map_root()
    try:
        res = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if res.returncode != 0:
        return None
    return res.stdout.strip() or None


# ---------------------------------------------------------------------------------------------
# SMILES handling and upstream CSV parsing
# ---------------------------------------------------------------------------------------------


def canonical_smiles(smiles: str) -> str:
    """RDKit canonical SMILES, exactly as ``predict_new.py::canonize_smiles`` computes it.

    Raises ``ValueError`` for a SMILES RDKit cannot parse (upstream crashes on the same input)
    and its subclass :class:`~funsuite_bgc_np.structure_completeness.WildcardSmilesError` for one
    with a wildcard (dummy) atom: RDKit parses ``[*]``, but a fragment is not a compound and its
    match probability would mean nothing (T113, decision 19). The rule lives in
    ``structure_completeness``; this is where BGC-MAP applies it.
    """
    from rdkit import Chem

    text = smiles.strip()
    if not text:
        raise ValueError("Empty SMILES string")
    mol = Chem.MolFromSmiles(text)
    if mol is None:
        raise ValueError(f"RDKit could not parse SMILES {text!r}")
    wildcards = sum(1 for atom in mol.GetAtoms() if atom.GetAtomicNum() == 0)
    if wildcards:
        raise WildcardSmilesError(text, wildcards)
    return Chem.MolToSmiles(mol)


def parse_upstream_mac_csv(path: Path | str) -> list[dict[str, Any]]:
    """Rows of a ``MAC_<stem>_<timestamp>.csv`` written by ``experiment/predict_new.py``.

    The header is ``,NRP,Other,Polyketdie,RiPP,Saccharide,Terpene`` (unnamed index column holding
    the GenBank path; probabilities rounded to two decimals by upstream). Class names are
    translated to FunSuite's spelling; anything else in the header, or a row without exactly one
    value per class, is rejected (``ValueError``).
    """
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        header = next(reader, None)
        if header != [""] + UPSTREAM_MAC_COLUMNS:
            raise ValueError(
                f"{path}: not a BGC-MAC prediction CSV (header {header!r}, expected "
                f"{[''] + UPSTREAM_MAC_COLUMNS!r})"
            )
        rows: list[dict[str, Any]] = []
        for record in reader:
            if not record:
                continue
            probabilities = {
                UPSTREAM_TO_FUNSUITE_CLASS[col]: float(value)
                for col, value in zip(UPSTREAM_MAC_COLUMNS, record[1:], strict=True)
            }
            top_class = max(probabilities, key=probabilities.__getitem__)
            rows.append(
                {
                    "gbk_file": record[0],
                    "bgc_id": Path(record[0]).stem,
                    "top_class": top_class,
                    "confidence": probabilities[top_class],
                    "probabilities": probabilities,
                    "method": METHOD_BGC_MAC,
                }
            )
    return rows


def parse_upstream_map_csv(path: Path | str) -> list[dict[str, Any]]:
    """Rows of a ``MAP_<stem>_<timestamp>.csv``: ``,Gbk_file,Prospective Product,Probability``."""
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        header = next(reader, None)
        if header != UPSTREAM_MAP_COLUMNS:
            raise ValueError(
                f"{path}: not a BGC-MAP prediction CSV (header {header!r}, expected {UPSTREAM_MAP_COLUMNS!r})"
            )
        rows: list[dict[str, Any]] = []
        for record in reader:
            if not record:
                continue
            _, gbk_file, smiles, probability = record
            rows.append(
                {
                    "gbk_file": gbk_file,
                    "bgc_id": Path(gbk_file).stem,
                    "smiles": smiles,
                    "match_score": float(probability),
                    "method": METHOD_BGC_MAP,
                }
            )
    return rows


# ---------------------------------------------------------------------------------------------
# Subprocess mode: experiment/predict_new.py unchanged (ground truth)
# ---------------------------------------------------------------------------------------------


def run_upstream_predict(
    gbk_path: Path | str,
    smiles: str | Sequence[str] | None = None,
    output_dir: Path | str | None = None,
    esm_cache: Path | str | None = None,
    time_limit: TimeLimit | None = None,
    threads: int | None = None,
) -> dict[str, Any]:
    """Run ``experiment/predict_new.py`` on one GenBank file and parse its CSV.

    ``time_limit`` bounds the run (default: a fresh ``TOOL_TIMEOUTS_MIN["bgc_mac_map"]``
    budget); past it the script and its children are killed (``ToolTimeoutError``, T88).
    ``threads`` sizes the script's OpenMP/BLAS thread pools (``None``: every available CPU, T100).

    ``smiles`` switches the script to BGC-MAP: a string is passed with ``--smiles``, a list is
    written as the pickle ``[[smiles, ...]]`` the script expects for one GenBank file (it
    canonicalises the SMILES itself). ``--ckpt`` is set explicitly (``MAC_default`` /
    ``MAP_default``) because the script's default is ``MAC_default`` in both modes. The script
    is run from ``<clone>/experiment`` with ``PYTHONPATH=<clone>`` and the ``notf`` sitecustomize
    (module docstring), with the interpreter of :func:`bgc_mac_map_python` (T85); it writes its
    ESM cache pickle into ``<clone>/data/esm_cache``, which is created when missing (the script
    does not create it).
    """
    for candidate in [smiles] if isinstance(smiles, str) else list(smiles or []):
        refuse_wildcard(candidate)  # T113: predict_new.py canonicalises a fragment and scores it
    paths = get_checkpoint_paths()
    root, script = paths["root"], paths["predict_script"]
    if not script.is_file():
        raise RuntimeError(
            f"Upstream predict script missing at {script}. Run 'funsuite setup' during installation."
        )
    gbk = Path(gbk_path).expanduser().resolve()
    if not gbk.is_file():
        raise FileNotFoundError(f"GenBank file not found: {gbk}")
    verify_asset_checksums(root=root)
    paths["esm_cache_dir"].mkdir(parents=True, exist_ok=True)

    out_dir = (
        Path(output_dir).expanduser().resolve()
        if output_dir
        else Path(tempfile.mkdtemp(prefix="funsuite_bgc_mac_map_"))
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    model = "MAP" if smiles else "MAC"
    cmd = [
        str(bgc_mac_map_python()),
        "predict_new.py",
        "--gbk",
        str(gbk),
        "--ckpt",
        f"{model}_default",
        "--output",
        str(out_dir),
    ]
    if esm_cache:
        cmd += ["--esm_cache", str(Path(esm_cache).expanduser().resolve())]

    before = {p.name for p in out_dir.glob(f"{model}_*.csv")}
    with tempfile.TemporaryDirectory(prefix="funsuite_notf_") as shim_dir:
        (Path(shim_dir) / "sitecustomize.py").write_text(UPSTREAM_SITECUSTOMIZE, encoding="utf-8")
        if isinstance(smiles, str):
            cmd += ["--smiles", smiles]
        elif smiles:
            smiles_pkl = Path(shim_dir) / "smiles.pkl"
            with open(smiles_pkl, "wb") as handle:
                pickle.dump([list(smiles)], handle)
            cmd += ["--smiles", str(smiles_pkl)]
        env = {**bgc_mac_map_subprocess_env(threads), "PYTHONPATH": os.pathsep.join([str(root), shim_dir])}
        logger.info("Running upstream predict_new.py: %s", " ".join(cmd))
        proc = run_process(
            cmd,
            cwd=str(root / "experiment"),
            env=env,
            capture_output=True,
            text=True,
            check=False,
            limit=time_limit or TimeLimit.start("bgc_mac_map", tool=f"predict_new.py ({gbk.name})"),
        )
    if proc.returncode != 0:
        tail = "\n".join(proc.stderr.strip().splitlines()[-15:])
        raise RuntimeError(
            f"experiment/predict_new.py exited with {proc.returncode} for {gbk.name}:\n{tail}"
        )
    new_csvs = sorted(
        (p for p in out_dir.glob(f"{model}_*.csv") if p.name not in before),
        key=lambda p: p.stat().st_mtime,
    )
    if not new_csvs:
        raise RuntimeError(
            f"experiment/predict_new.py wrote no {model}_*.csv into {out_dir}\n{proc.stdout[-2000:]}"
        )
    csv_path = new_csvs[-1]
    rows = parse_upstream_mac_csv(csv_path) if model == "MAC" else parse_upstream_map_csv(csv_path)
    return {
        "mode": "upstream-cli",
        "model": model,
        "method": METHOD_BGC_MAC if model == "MAC" else METHOD_BGC_MAP,
        "command": cmd,
        "cwd": str(root / "experiment"),
        "csv": str(csv_path),
        "rows": rows,
        "upstream_commit": upstream_clone_commit(root),
    }


# ---------------------------------------------------------------------------------------------
# Batch driver client (T85): every region of a sample in one process of funsuite-bgc-mac-map
# ---------------------------------------------------------------------------------------------


class BgcMacMapDriverError(RuntimeError):
    """The driver process failed as a whole: no interpreter, a crash, or no answer written."""


def run_bgc_mac_map_batch(
    mac_jobs: Mapping[str, Path | str] | None = None,
    map_jobs: Mapping[str, tuple[Path | str, Sequence[str]]] | None = None,
    cache_dir: Path | str | None = None,
    log: logging.Logger | None = None,
    time_limit: TimeLimit | None = None,
    threads: int | None = None,
) -> dict[str, Any]:
    """Score a whole batch with one ``python -m funsuite_bgc_np.bgc_mac_map_driver`` process.

    ``mac_jobs`` maps a caller key to a region GenBank file (BGC-MAC); ``map_jobs`` maps a key
    to ``(GenBank file, [candidate SMILES, ...])`` (BGC-MAP). The process runs with
    :func:`bgc_mac_map_python` and :func:`bgc_mac_map_subprocess_env`, loads ESM-2 650M and the
    ensembles it needs once, and answers every key with ``{"result": ...}`` (what
    :meth:`BgcMacMapRunner.predict_class` / :meth:`BgcMacMapRunner.match_products` return) or
    ``{"error": "<ExceptionType>: <message>"}`` when upstream raised for that region. Its output
    lines are logged as they come.

    Raises :class:`BgcMacMapDriverError` when the process cannot start, exits non-zero (for
    example a checkpoint that fails its md5 check) or writes no answer; nothing is scored then.
    ``time_limit`` bounds the process (default: a fresh ``TOOL_TIMEOUTS_MIN["bgc_mac_map"]``
    budget; Chemical Structure and Chemical Classification pass theirs): past it the process group is killed and
    :class:`~funsuite_bgc_np.reporting.ToolTimeoutError` (not a driver error the steps record
    and continue past) is raised (T88). ``threads`` is the job's allocation (``None``: every
    available CPU, T100): the process starts with its OpenMP/BLAS pools at that count and the
    driver sets torch's own (``torch.set_num_threads``) to it, so scoring uses the cores the job
    was given, never fewer.
    """
    limit = time_limit or TimeLimit.start("bgc_mac_map", tool="the BGC-MAC/BGC-MAP driver")
    threads = resolve_cpus(threads)
    log = log or logger
    mac_jobs = dict(mac_jobs or {})
    map_jobs = dict(map_jobs or {})
    python = bgc_mac_map_python()
    if not python.is_file():
        raise BgcMacMapDriverError(f"no interpreter at {python}. {bgc_mac_map_env_hint()}")
    request_body = {
        "mac": {key: str(Path(gbk).expanduser().resolve()) for key, gbk in mac_jobs.items()},
        "map": {
            key: {"gbk": str(Path(gbk).expanduser().resolve()), "smiles": [str(s) for s in smiles]}
            for key, (gbk, smiles) in map_jobs.items()
        },
        "cache_dir": str(Path(cache_dir).expanduser().resolve()) if cache_dir else None,
        "threads": threads,
    }
    env = bgc_mac_map_subprocess_env(threads)
    env["PYTHONUNBUFFERED"] = "1"
    with tempfile.TemporaryDirectory(prefix="funsuite_bgc_mac_map_") as tmp:
        request = Path(tmp) / "request.json"
        response = Path(tmp) / "response.json"
        request.write_text(json.dumps(request_body), encoding="utf-8")
        cmd = [str(python), "-m", DRIVER_MODULE, str(request), str(response)]
        log.info(
            "BGC-MAC/BGC-MAP driver: %d BGC-MAC and %d BGC-MAP region(s) with %s on %d thread(s)",
            len(mac_jobs), len(map_jobs), python, threads,
        )
        tail: deque[str] = deque(maxlen=15)
        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,  # the driver reads its request from a file, not the terminal (T117)
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                env=env,
                start_new_session=True,
            )
        except OSError as exc:
            raise BgcMacMapDriverError(f"cannot run {python}: {exc}") from exc
        with proc:
            assert proc.stdout is not None
            with guard_process(proc, limit, cmd):
                for line in proc.stdout:
                    line = line.rstrip()
                    if line:
                        tail.append(line)
                        log.info("[bgc-mac-map driver] %s", line)
                returncode = proc.wait()
        if returncode != 0:
            raise BgcMacMapDriverError(
                f"{' '.join(cmd[:3])} exited with {returncode}:\n" + "\n".join(tail)
            )
        try:
            answer = json.loads(response.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise BgcMacMapDriverError(f"the driver wrote no readable answer: {exc}") from exc
    answer.setdefault("mac", {})
    answer.setdefault("map", {})
    for kind, keys in (("mac", mac_jobs), ("map", map_jobs)):
        for key in keys:
            answer[kind].setdefault(key, {"error": "the driver returned no answer for this region"})
    answer["interpreter"] = str(python)
    return answer


# ---------------------------------------------------------------------------------------------
# ESM-2 batching and its memory (T112)
# ---------------------------------------------------------------------------------------------

#: Variable that sets the working set one ESM-2 batch may use on the CPU, in MB
#: (:func:`esm_working_set_limit`).
ESM_MEM_MB_VAR = "FUNSUITE_BGC_MAC_MAP_ESM_MB"
#: Default of that limit. On top of the ~5.3 GB the loaded model occupies (and the memory the
#: allocator keeps between regions) the driver process peaked at 15.3 GB for BGC-MAC and 16.3 GB
#: for BGC-MAP on the regions of GCA_014839625.1, which ``chemical_classification.mem_mb`` and ``chemical_structure.mem_mb``
#: declare (``config/README.md``).
ESM_DEFAULT_WORKING_SET_MB: int = 8000
#: Fitted to psutil RSS peaks of ``BgcMacMapRunner.embed_sequences`` on random proteins
#: (12 batch shapes, 1 x 500 to 3 x 3839 aa and 32 x 600 aa; ``docs/chemical_classification.md``),
#: then rounded up ~10 %: bytes per (protein x token x token) for the two attention matrices
#: ESM-2 650M materialises (20 heads x 4 B x ~2.2 copies), and bytes per (protein x token) for the
#: activations.
ESM_ATTENTION_BYTES_PER_PAIR: int = 190
ESM_ACTIVATION_BYTES_PER_TOKEN: int = 115_000
#: The upstream batch size (``generate_embedding``).
ESM_UPSTREAM_BATCH_SIZE: int = 32
#: ``esm_batching`` of a result: the sample's proteins went through one ``generate_embedding`` call in
#: their own order (upstream's batches), or were sorted by length and split into the calls that fit
#: the memory limit (:func:`plan_esm_calls`).
ESM_BATCHING_UPSTREAM = "upstream"
ESM_BATCHING_LENGTH_SORTED = "length-sorted"


class EsmMemoryError(RuntimeError):
    """A protein cannot be embedded within the ESM-2 working-set limit of this run (T112)."""


def esm_batch_bytes(n_proteins: int, n_tokens: int) -> int:
    """Working set of one ESM-2 650M batch on the CPU, in bytes (estimate from the measured law).

    ``n_tokens`` is the padded length including the two special tokens (``len(protein) + 2``).
    """
    return (
        ESM_ATTENTION_BYTES_PER_PAIR * n_proteins * n_tokens * n_tokens
        + ESM_ACTIVATION_BYTES_PER_TOKEN * n_proteins * n_tokens
    )


def esm_working_set_limit(environ: Mapping[str, str] | None = None) -> int:
    """The working set one ESM-2 batch may use, in bytes: ``FUNSUITE_BGC_MAC_MAP_ESM_MB`` or 8000 MB.

    A set but unusable value is an error naming the variable, never replaced by the default.
    """
    environ = os.environ if environ is None else environ
    raw = environ.get(ESM_MEM_MB_VAR)
    if raw is None or not raw.strip():
        return ESM_DEFAULT_WORKING_SET_MB * 1_000_000
    try:
        megabytes = int(raw.strip())
    except ValueError:
        megabytes = 0
    if megabytes <= 0:
        raise ValueError(
            f"{ESM_MEM_MB_VAR}={raw!r} is not a positive whole number of megabytes "
            f"(default {ESM_DEFAULT_WORKING_SET_MB}); unset it or give the MB one ESM-2 batch may use"
        )
    return megabytes * 1_000_000


def _batches_of(call: Sequence[int], batch_size: int) -> list[list[int]]:
    """The batches ``generate_embedding`` forms from one frame: consecutive runs of ``batch_size`` (``DataLoader(shuffle=False)``)."""
    return [list(call[i : i + batch_size]) for i in range(0, len(call), batch_size)]


class EsmCallPlan:
    """How proteins reach ``generate_embedding``: ``calls`` of indices into the protein list.

    The proteins of one call go into one frame in the order listed, and upstream embeds them in
    consecutive batches of ``batch_size`` (:attr:`batches`, each padded to its longest protein).
    """

    def __init__(
        self,
        calls: list[list[int]],
        strategy: str,
        peak_bytes: int,
        batch_size: int = ESM_UPSTREAM_BATCH_SIZE,
    ) -> None:
        self.calls = calls
        self.strategy = strategy
        #: Estimated working set of the largest batch (:func:`esm_batch_bytes`).
        self.peak_bytes = peak_bytes
        self.batch_size = batch_size

    @property
    def batches(self) -> list[list[int]]:
        """Every batch upstream will form, call after call."""
        return [batch for call in self.calls for batch in _batches_of(call, self.batch_size)]

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return (
            f"EsmCallPlan({self.strategy}, {len(self.calls)} call(s), {len(self.batches)} batches, "
            f"{self.peak_bytes / 1e9:.1f} GB)"
        )


def refuse_protein_too_long(
    token_lengths: Sequence[int],
    limit_bytes: int,
    batch_size: int = ESM_UPSTREAM_BATCH_SIZE,
    names: Sequence[str] | None = None,
) -> None:
    """Raise :class:`EsmMemoryError` when the longest protein does not fit ``limit_bytes`` even alone.

    ``token_lengths`` holds ``len(protein) + 2`` per protein. The error names the protein
    (``names``, default its position), its length, the memory it needs, what upstream's batch
    would take and the variable that raises the limit.
    """
    count = len(token_lengths)
    if count == 0:
        return
    longest = max(range(count), key=lambda i: (token_lengths[i], -i))
    alone = esm_batch_bytes(1, token_lengths[longest])
    if alone > limit_bytes:
        label = names[longest] if names else f"#{longest + 1}"
        raise EsmMemoryError(
            f"protein {label} is {token_lengths[longest] - 2} aa long: ESM-2 650M on the CPU needs "
            f"about {alone / 1e9:.1f} GB of working memory to embed it alone (upstream's batch of "
            f"{min(count, batch_size)} padded to it, about "
            f"{esm_batch_bytes(min(count, batch_size), token_lengths[longest]) / 1e9:.0f} GB), "
            f"above this run's limit of {limit_bytes / 1e9:.1f} GB; raise {ESM_MEM_MB_VAR} on a host "
            "with the memory (upstream truncates to 1022 tokens on CUDA only)"
        )


def _plan_peak(batches: Sequence[Sequence[int]], token_lengths: Sequence[int]) -> int:
    return max(
        (esm_batch_bytes(len(batch), max(token_lengths[i] for i in batch)) for batch in batches),
        default=0,
    )


def plan_esm_calls(
    token_lengths: Sequence[int],
    limit_bytes: int,
    batch_size: int = ESM_UPSTREAM_BATCH_SIZE,
    names: Sequence[str] | None = None,
) -> EsmCallPlan:
    """Plan the ``generate_embedding`` calls so that no batch upstream forms exceeds ``limit_bytes``.

    ``token_lengths`` holds ``len(protein) + 2`` per protein, in the order the caller gives them
    (the proteins of every region of the sample). Upstream's function embeds the proteins of a
    frame in consecutive batches of ``batch_size``, each padded to its longest protein, reloads the
    model on every call and offers no batching hook, so memory is controlled by what goes into a
    frame and in which order:

    * When the proteins in the given order already batch within the limit, one call holds them all
      (strategy ``"upstream"``: what upstream itself does with a frame of many BGCs).
    * Otherwise the proteins are sorted by length, longest first (ties keep their order), and
      cut into calls (strategy ``"length-sorted"``). A call starts at the longest protein left,
      ``T`` tokens. If a full batch of ``batch_size`` proteins padded to ``T`` fits, every later
      protein (no longer than ``T``) fits in a batch of its own padded length, so the call takes
      all that is left; if not, the call takes exactly the ``k < batch_size`` proteins that fit
      together at ``T`` (a single batch) and the next call starts after them. Calls therefore
      cost a model reload each, and only the long proteins need more than one.

    A protein that does not fit alone raises :class:`EsmMemoryError` naming it
    (:func:`refuse_protein_too_long`).
    """
    count = len(token_lengths)
    if count == 0:
        return EsmCallPlan([], ESM_BATCHING_UPSTREAM, 0, batch_size)
    refuse_protein_too_long(token_lengths, limit_bytes, batch_size, names)
    natural = [list(range(count))]
    natural_peak = _plan_peak(_batches_of(natural[0], batch_size), token_lengths)
    if natural_peak <= limit_bytes:
        return EsmCallPlan(natural, ESM_BATCHING_UPSTREAM, natural_peak, batch_size)
    order = sorted(range(count), key=lambda i: (-token_lengths[i], i))
    calls: list[list[int]] = []
    position = 0
    while position < count:
        fits = limit_bytes // esm_batch_bytes(1, token_lengths[order[position]])  # >= 1: nothing is too long alone
        if fits >= batch_size:
            calls.append(order[position:])
            break
        calls.append(order[position : position + fits])
        position += fits
    plan = EsmCallPlan(calls, ESM_BATCHING_LENGTH_SORTED, 0, batch_size)
    plan.peak_bytes = _plan_peak(plan.batches, token_lengths)
    return plan


class EsmRegion(NamedTuple):
    """One region whose proteins :meth:`BgcMacMapRunner.prefetch_embeddings` embeds."""

    key: str  # the resolved GenBank path: the cache key
    bgc_number: str
    sequences: Sequence[str]
    names: Sequence[str]


class EsmBatching(NamedTuple):
    """How a region's proteins were embedded: ``esm_batching`` and ``esm_batches`` of its results."""

    strategy: str
    batches: int


# ---------------------------------------------------------------------------------------------
# Runner (run by the batch driver, inside funsuite-bgc-mac-map)
# ---------------------------------------------------------------------------------------------


class BgcMacMapRunner:
    """Run the BGC-MAC and BGC-MAP ensembles through the upstream clone's own code.

    It needs torch and the rest of the stack in the running interpreter, so FunSuite creates it
    only inside ``funsuite-bgc-mac-map``, in the batch driver (:mod:`.bgc_mac_map_driver`).
    The ESM-2 representations come from upstream's ``generate_embedding``, which loads the model
    it needs on each call (after the md5 check of :meth:`verify_esm_assets`) and runs it on CUDA
    when available; the ensembles are loaded lazily, once, each md5-verified before it is read,
    and stay on the CPU (``generate_ensemblelist`` never moves them, so upstream scores on the
    CPU too).
    """

    ESM_BATCH_SIZE: int = ESM_UPSTREAM_BATCH_SIZE  # data_preparation/esm2_emb_cal.py::generate_embedding

    def __init__(self, lazy_load: bool = True, threads: int | None = None) -> None:
        import torch

        # torch's intra-op pool follows the job's allocation (``None``: every available CPU;
        # T100), whatever OMP_NUM_THREADS the environment carried. Scores do not depend on it
        # beyond floating-point summation order.
        torch.set_num_threads(resolve_cpus(threads))
        paths = get_checkpoint_paths()
        self.root = paths["root"]
        if not paths["predict_script"].is_file():
            raise RuntimeError(
                f"EvoCatalysis/BGC_annotation clone missing at {self.root}. "
                "Run 'funsuite setup --tools bgc_mac_map' or 'funsuite bootstrap-bgc-mac-map' during "
                "installation."
            )
        prepare_upstream_imports(self.root)

        #: Where ESM-2 runs: upstream's ``generate_embedding`` picks CUDA when it is available.
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

        self._mac_models: list[Any] | None = None
        self._mac_config: Any = None
        self._map_models: list[Any] | None = None
        self._map_config: Any = None
        self._verified: set[str] = set()
        self._cache: dict[str, dict[str, list[Any]]] = {}
        #: How each region's embedding was batched, by the cache key (:class:`EsmBatching`).
        self._esm_batching: dict[str, EsmBatching] = {}
        #: Regions with a protein too long for the limit, and regions whose ESM-2 call failed.
        self._esm_refused: dict[str, EsmMemoryError] = {}
        self._esm_failed: dict[str, Exception] = {}
        #: Working set one ESM-2 batch may use on the CPU (T112); a bad variable fails the batch.
        self.esm_limit_bytes = esm_working_set_limit()
        self.upstream_commit = upstream_clone_commit(self.root)

        if not lazy_load:
            self.verify_esm_assets()
            self.load_mac_ensemble()
            self.load_map_ensemble()

    # -- loading -----------------------------------------------------------------------------

    def _verify(self, names: Sequence[str]) -> None:
        pending = [n for n in names if n not in self._verified]
        if pending:
            verify_asset_checksums(pending, root=self.root)
            self._verified.update(pending)

    def verify_esm_assets(self) -> None:
        """md5-verify ESM-2 650M's weights and contact-regression head (nothing is loaded here).

        ``generate_embedding`` loads the model itself, strictly, with
        ``esm.pretrained.load_model_and_alphabet_local`` (the head must sit next to the weights),
        so this is the gate that keeps it from reading a corrupt file.
        """
        self._verify(ESM_ASSETS)

    def _load_ensemble(self, name: str, expected_task: str) -> tuple[list[Any], Any]:
        import torch
        from experiment.ensemble_utils import generate_ensemblelist
        from omegaconf import OmegaConf

        self._verify([name])
        ckpt_path = _asset_path(name, self.root)
        logger.info("Loading %s ensemble from %s", expected_task, ckpt_path)
        ckpt = torch.load(str(ckpt_path), weights_only=False, map_location="cpu")
        config = OmegaConf.create(ckpt["config"])
        if config.get("task") != expected_task:
            raise RuntimeError(
                f"{ckpt_path} is a '{config.get('task')}' checkpoint, expected '{expected_task}'"
            )
        models = generate_ensemblelist(ckpt)  # strict load_state_dict, one model per fold
        if not models:
            raise RuntimeError(f"{ckpt_path} holds no ensemble state_dicts")
        return models, config

    def load_mac_ensemble(self) -> list[Any]:
        """BGC-MAC 9-model ensemble (``experiment.ensemble_utils.generate_ensemblelist``)."""
        if self._mac_models is None:
            self._mac_models, self._mac_config = self._load_ensemble("MAC_default.ckpt", "classification")
        return self._mac_models

    def load_map_ensemble(self) -> list[Any]:
        """BGC-MAP 9-model ensemble (``experiment.ensemble_utils.generate_ensemblelist``)."""
        if self._map_models is None:
            self._map_models, self._map_config = self._load_ensemble("MAP_default.ckpt", "product_matching")
        return self._map_models

    # -- featurisation (upstream) ------------------------------------------------------------

    def featurise(self, gbk_path: Path | str, smiles: Sequence[str] | None = None) -> Any:
        """``data_preparation.BGC.Bgc(gbk, database="new", product=smiles)``: upstream's parser.

        Raises whatever upstream raises: a CDS without ``/translation`` is a ``TypeError`` there,
        a GenBank record without sequence fails in ``feature.extract``.
        """
        from data_preparation.BGC import Bgc

        path = Path(gbk_path).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"GenBank file not found: {path}")
        return Bgc(str(path), database="new", product=list(smiles) if smiles else None)

    @staticmethod
    def enzyme_sequences(bgc: Any) -> list[str]:
        """Amino-acid sequences upstream embeds: ``[pro.aa_sequence for pro in bgc.get_enzyme_list()]``."""
        return [pro.aa_sequence for pro in bgc.get_enzyme_list()]

    @staticmethod
    def enzyme_names(bgc: Any) -> list[str]:
        """One label per sequence of :meth:`enzyme_sequences`, for messages: the locus tag,
        protein id or gene of a CDS, or the locus tag and label of an aSDomain."""
        names: list[str] = []
        for index, pro in enumerate(bgc.get_enzyme_list(), start=1):
            identifier = getattr(pro, "identifier", None)
            if isinstance(identifier, Mapping):
                name = identifier.get("locus_tag") or identifier.get("protein_id") or identifier.get("gene")
            else:
                locus, label = getattr(pro, "locus_tag", None), getattr(pro, "label", None)
                name = f"{locus} {label}" if locus and label else locus or label
            names.append(str(name) if name else f"sequence #{index}")
        return names

    @staticmethod
    def _bgc_dataframe(bgc: Any) -> Any:
        """The ``BGC_data`` frame of ``predict_new.py::extract_bgc`` for one ``Bgc``."""
        import pandas as pd

        columns = ["BGC_number", "product", "biosyn_class", "enzyme_list", "is_product"]
        frame = pd.DataFrame(columns=columns)
        for info in bgc.get_info():
            frame.loc[len(frame)] = info
        return frame

    # -- ESM-2 embedding: upstream's generate_embedding, called on planned groups of proteins ---

    @staticmethod
    def upstream_generate_embedding() -> Callable[[Any, str], dict[Any, list[Any]]]:
        """``data_preparation.esm2_emb_cal.generate_embedding(df, esm_ckpt)``, imported from the clone.

        It takes a frame with ``BGC_number`` and ``enzyme_list`` columns and the ESM-2 weights
        path, loads the model on every call (``esm.pretrained.load_model_and_alphabet_local``),
        embeds the flattened proteins in consecutive batches of 32 (truncated to 1022 tokens on
        CUDA only) and returns ``{BGC_number: [layer-33 first-token vector per protein]}``.
        """
        from data_preparation.esm2_emb_cal import generate_embedding

        return generate_embedding

    @staticmethod
    def _disk_cache_path(bgc_number: str, cache_dir: Path | str | None) -> Path | None:
        return Path(cache_dir).expanduser() / f"{bgc_number}_esm.pt" if cache_dir else None

    def _load_disk_cache(self, key: str, bgc_number: str, cache_dir: Path | str | None) -> bool:
        """Put the region's ``<bgc_number>_esm.pt`` into the memory cache; ``False`` when it has none."""
        disk_cache = self._disk_cache_path(bgc_number, cache_dir)
        if disk_cache is None or not disk_cache.is_file():
            return False
        import torch

        self._cache[key] = torch.load(str(disk_cache), map_location="cpu", weights_only=True)
        return True

    def _known_embedding(self, key: str) -> dict[str, list[Any]] | None:
        """The region's embedding when it is known, its recorded failure raised, ``None`` when pending."""
        if key in self._cache:
            return self._cache[key]
        if key in self._esm_refused:
            raise self._esm_refused[key]
        if key in self._esm_failed:
            raise self._esm_failed[key]
        return None

    def prefetch_embeddings(
        self,
        gbk_paths: Sequence[Path | str],
        cache_dir: Path | str | None = None,
        report: Callable[[str], None] | None = None,
    ) -> None:
        """Embed the proteins of every region of a batch up front, in as few upstream calls as the memory limit allows.

        The regions are featurised with upstream's parser and the proteins of all of them are
        handed to :meth:`embed_regions` together, so that upstream's ``generate_embedding`` is
        called per planned group of proteins (:func:`plan_esm_calls`) and not once per region.
        A region that is cached (memory or ``<bgc_number>_esm.pt`` in ``cache_dir``), has no
        protein, or that upstream's parser rejects is left to the scoring call, which says so (the
        parser's error is raised again there and recorded for that region).
        """
        regions: list[EsmRegion] = []
        seen: set[str] = set()
        for gbk in gbk_paths:
            key = str(Path(gbk).expanduser().resolve())
            if key in seen or key in self._cache or key in self._esm_refused or key in self._esm_failed:
                continue
            seen.add(key)
            try:
                bgc = self.featurise(key)
            except Exception as exc:  # noqa: BLE001  (raised again by the scoring call, which records it for this region)
                logger.debug("ESM-2 prefetch: %s not featurised (%s: %s)", key, type(exc).__name__, exc)
                continue
            sequences = self.enzyme_sequences(bgc)
            if sequences and not self._load_disk_cache(key, bgc.bgc_number, cache_dir):
                regions.append(EsmRegion(key, bgc.bgc_number, sequences, self.enzyme_names(bgc)))
        if regions:
            self.embed_regions(regions, cache_dir=cache_dir, report=report)

    def embed_regions(
        self,
        regions: Sequence[EsmRegion],
        cache_dir: Path | str | None = None,
        report: Callable[[str], None] | None = None,
    ) -> None:
        """Layer-33 first-token ESM-2 representations of every protein of ``regions``, by upstream's function.

        Calls ``data_preparation.esm2_emb_cal.generate_embedding`` (:meth:`upstream_generate_embedding`)
        once per call of :func:`plan_esm_calls`, with a frame that has one row per protein (label
        ``BGC_number`` = the protein's position in the batch of regions) so that the order and
        grouping of proteins is the plan's. The vectors are put back per region in enzyme-list order
        into the cache (``{bgc_number: [tensor per protein]}``, which :meth:`get_bgc_embedding`
        returns and ``<bgc_number>_esm.pt`` stores) and ``esm_batching`` / ``esm_batches`` are recorded
        for each region. On the CPU a region with a protein that does not fit the limit even alone
        is refused (:class:`EsmMemoryError`, recorded and raised for that region by
        :meth:`get_bgc_embedding`); a call that fails is recorded for the regions it held, and
        raised here only when no call at all succeeded.
        """
        import gc
        import math

        import pandas as pd

        self.verify_esm_assets()
        cuda = self.device.type == "cuda"
        embeddable: list[EsmRegion] = []
        for region in regions:
            if not cuda:  # CUDA: upstream truncates to 1022 tokens, which bounds every batch
                try:
                    refuse_protein_too_long(
                        [len(seq) + 2 for seq in region.sequences],
                        self.esm_limit_bytes,
                        self.ESM_BATCH_SIZE,
                        region.names,
                    )
                except EsmMemoryError as exc:
                    self._esm_refused[region.key] = exc
                    continue
            if region.sequences:
                embeddable.append(region)
        if not embeddable:
            return

        proteins: list[str] = []
        positions: list[list[int]] = []  # per region: indices into ``proteins``
        for region in embeddable:
            positions.append(list(range(len(proteins), len(proteins) + len(region.sequences))))
            proteins.extend(region.sequences)
        token_lengths = [len(seq) + 2 for seq in proteins]
        if cuda:
            plan = EsmCallPlan(
                [list(range(len(proteins)))], ESM_BATCHING_UPSTREAM, 0, self.ESM_BATCH_SIZE
            )
        else:
            plan = plan_esm_calls(token_lengths, self.esm_limit_bytes, self.ESM_BATCH_SIZE)

        generate_embedding = self.upstream_generate_embedding()
        weights = str(get_checkpoint_paths(self.root)["esm2_weights"])
        vectors: dict[int, Any] = {}
        failed: dict[int, Exception] = {}
        for number, call in enumerate(plan.calls, start=1):
            message = (
                f"ESM-2 650M, upstream generate_embedding call {number}/{len(plan.calls)}: "
                f"{len(call)} protein(s) in {math.ceil(len(call) / self.ESM_BATCH_SIZE)} batch(es), "
                f"longest {max(token_lengths[i] for i in call) - 2} aa"
            )
            logger.info(message)
            if report is not None:
                report(message)
            frame = pd.DataFrame({"BGC_number": list(call), "enzyme_list": [[proteins[i]] for i in call]})
            try:
                result = generate_embedding(frame, weights)
            except Exception as exc:  # noqa: BLE001  (recorded for the regions this call held)
                logger.error("ESM-2 call %d/%d failed: %s: %s", number, len(plan.calls), type(exc).__name__, exc)
                # No traceback is kept: its frames hold the model of the failed call (2.6 GB).
                failed.update({i: exc.with_traceback(None) for i in call})
                continue
            finally:
                gc.collect()  # the model of this call is garbage before the next call loads its own
            for i in call:
                vectors[i] = result[i][0]
        if failed and not vectors:
            raise next(iter(failed.values()))

        batch_of = {i: number for number, batch in enumerate(plan.batches) for i in batch}
        for region, indices in zip(embeddable, positions, strict=True):
            error = next((failed[i] for i in indices if i in failed), None)
            if error is not None:
                self._esm_failed[region.key] = error
                continue
            esm_rep = {region.bgc_number: [vectors[i] for i in indices]}
            self._cache[region.key] = esm_rep
            self._esm_batching[region.key] = EsmBatching(
                plan.strategy, len({batch_of[i] for i in indices})
            )
            disk_cache = self._disk_cache_path(region.bgc_number, cache_dir)
            if disk_cache is not None:
                import torch

                disk_cache.parent.mkdir(parents=True, exist_ok=True)
                torch.save(esm_rep, str(disk_cache))

    def get_bgc_embedding(
        self, bgc: Any, cache_dir: Path | str | None = None
    ) -> dict[str, list[Any]]:
        """``{bgc_number: [tensor per enzyme]}`` for one ``Bgc`` (memory and optional disk cache).

        Regions the driver prefetched are answered from the cache (or with their recorded
        :class:`EsmMemoryError` / failure); any other region is embedded now, alone.
        """
        key = str(Path(bgc.gbk).resolve())
        known = self._known_embedding(key)
        if known is not None:
            return known
        if self._load_disk_cache(key, bgc.bgc_number, cache_dir):
            return self._cache[key]
        self.embed_regions(
            [EsmRegion(key, bgc.bgc_number, self.enzyme_sequences(bgc), self.enzyme_names(bgc))],
            cache_dir=cache_dir,
        )
        known = self._known_embedding(key)
        assert known is not None
        return known

    # -- scoring (upstream datasets, collate functions and predictors) ----------------------

    def _mac_probabilities(self, frame: Any, esm_rep: dict[str, list[Any]]) -> Any:
        """Ensemble-mean sigmoid probabilities, shape ``(n_rows, 6)``, as ``predict_new.py`` computes them."""
        import numpy as np
        from data_preparation.BGCdataset import MACDataset
        from experiment.dataloaders import MAC_collate_fn
        from experiment.ensemble_utils import predict_MAC
        from torch.utils.data import DataLoader

        models = self.load_mac_ensemble()
        data_cfg = self._mac_config.data
        frame = frame.copy()
        frame["protein_rep"] = frame["BGC_number"].map(esm_rep)
        dataset = MACDataset.from_df(frame, data_cfg.use_structure)
        loader = DataLoader(dataset, batch_size=data_cfg.test_bsz, collate_fn=MAC_collate_fn)
        all_preds, _mean_attn, _all_attn = predict_MAC(models, loader)  # (n_models, n_rows, 6)
        return np.mean(all_preds, axis=0)

    def _map_probabilities(self, frame: Any, esm_rep: dict[str, list[Any]]) -> Any:
        """Ensemble-mean match probabilities, shape ``(n_rows,)``, as ``predict_new.py`` computes them."""
        import numpy as np
        from data_preparation.BGCdataset import MAPDataset
        from experiment.dataloaders import MAP_collate_fn
        from experiment.ensemble_utils import predict_MAP
        from experiment.train import get_smiles_index
        from torch.utils.data import DataLoader

        models = self.load_map_ensemble()
        data_cfg = self._map_config.data
        frame = frame.copy()
        frame["protein_rep"] = frame["BGC_number"].map(esm_rep)
        frame["product_index"] = frame["product"].apply(get_smiles_index)
        dataset = MAPDataset.from_df(frame, data_cfg.use_structure)
        loader = DataLoader(
            dataset,
            batch_size=data_cfg.test_bsz,
            collate_fn=partial(MAP_collate_fn, is_training=False),
        )
        all_preds, _mean_attn, _all_attn = predict_MAP(models, loader)  # (n_models, n_rows, 1)
        return np.mean(all_preds, axis=0).reshape(-1)

    def _base_result(self, bgc: Any, path: Path, method: str) -> dict[str, Any]:
        return {
            "bgc_id": bgc.bgc_number,
            "gbk_file": str(path),
            "method": method,
            "n_sequences": len(bgc.get_enzyme_list()),
            "n_cds": bgc.gene_number,
            "esm_truncated_to_1022": self.device.type == "cuda",
            # How the ESM-2 batches were formed (T112, T132): "upstream" or "length-sorted" and the
            # number of batches that held this region's proteins; null when nothing was embedded
            # (no sequence, a protein too long for the limit, a disk cache).
            "esm_batching": None,
            "esm_batches": None,
            "upstream_commit": self.upstream_commit,
            "warnings": [],
        }

    def _esm_fields(self, bgc: Any) -> dict[str, Any]:
        """``esm_batching`` / ``esm_batches`` of the embedding :meth:`get_bgc_embedding` made for ``bgc``."""
        batching = self._esm_batching.get(str(Path(bgc.gbk).resolve()))
        if batching is None:
            return {}
        return {"esm_batching": batching.strategy, "esm_batches": batching.batches}

    def predict_class(
        self, gbk_path: Path | str, cache_dir: Path | str | None = None
    ) -> dict[str, Any]:
        """BGC-MAC class probabilities for one GenBank file.

        Returns ``bgc_id``, ``gbk_file``, ``top_class``, ``confidence``, ``probabilities`` (four
        decimals; upstream's CSV rounds to two), ``method``, ``n_sequences``, ``n_cds``,
        ``esm_truncated_to_1022``, ``upstream_commit`` and ``warnings``. A cluster without any
        CDS translation cannot be scored by upstream: the three prediction fields are ``None``
        and ``warnings`` says why. Parser errors propagate.
        """
        path = Path(gbk_path).expanduser().resolve()
        bgc = self.featurise(path)
        result = self._base_result(bgc, path, METHOD_BGC_MAC)
        if result["n_sequences"] == 0:
            result.update({"top_class": None, "confidence": None, "probabilities": None})
            result["warnings"].append(
                f"{path.name}: no CDS translation to embed; upstream BGC-MAC cannot score an "
                "empty enzyme list, so no class was assigned"
            )
            return result
        frame = self._bgc_dataframe(bgc)
        try:
            esm_rep = self.get_bgc_embedding(bgc, cache_dir=cache_dir)
        except EsmMemoryError as exc:
            result.update({"top_class": None, "confidence": None, "probabilities": None})
            result["warnings"].append(f"{path.name}: BGC-MAC not computed: {exc}")
            return result
        result.update(self._esm_fields(bgc))
        probabilities = self._mac_probabilities(frame, esm_rep)[0]
        prob_dict = {
            name: round(float(value), 4)
            for name, value in zip(BIOSYNTHETIC_CLASSES, probabilities, strict=True)
        }
        top_class = max(prob_dict, key=prob_dict.__getitem__)
        result.update(
            {"top_class": top_class, "confidence": prob_dict[top_class], "probabilities": prob_dict}
        )
        return result

    def match_products(
        self,
        gbk_path: Path | str,
        smiles_list: Sequence[str],
        cache_dir: Path | str | None = None,
    ) -> list[dict[str, Any]]:
        """BGC-MAP match probabilities of several candidate SMILES against one GenBank file.

        Each SMILES is canonicalised with RDKit first (a SMILES RDKit rejects raises
        ``ValueError``, as upstream's ``canonize_smiles`` would). All pairs go through one
        ``MAPDataset`` / ``DataLoader`` exactly like the multi-product mode of ``predict_new.py``.

        A SMILES with a wildcard atom (T113) is not scored: its entry has ``match_score`` ``None``,
        ``withheld`` (the reason, ``incomplete structure: ...``), that reason as its only
        warning and no ``canonical_smiles``; the other SMILES are scored as they would be alone.
        """
        path = Path(gbk_path).expanduser().resolve()
        if not smiles_list:
            return []
        canonical: list[str | None] = []
        withheld: dict[int, str] = {}
        for index, raw in enumerate(smiles_list):
            try:
                canonical.append(canonical_smiles(raw))
            except WildcardSmilesError as exc:
                canonical.append(None)
                withheld[index] = str(exc)
        if not withheld:
            return self._match_canonical(path, list(smiles_list), [str(c) for c in canonical], cache_dir)
        kept = [i for i in range(len(smiles_list)) if i not in withheld]
        scored = (
            self._match_canonical(
                path, [smiles_list[i] for i in kept], [str(canonical[i]) for i in kept], cache_dir
            )
            if kept
            else []
        )
        base = scored[0] if scored else self._base_result(self.featurise(path), path, METHOD_BGC_MAP)
        answers = iter(scored)
        results: list[dict[str, Any]] = []
        for index, raw in enumerate(smiles_list):
            if index in withheld:
                results.append(
                    {
                        **base,
                        "esm_batching": None,
                        "esm_batches": None,
                        "warnings": [f"{path.name}: BGC-MAP not run: {withheld[index]}"],
                        "smiles": raw,
                        "canonical_smiles": None,
                        "match_score": None,
                        "withheld": withheld[index],
                    }
                )
            else:
                results.append(next(answers))
        return results

    def _match_canonical(
        self,
        path: Path,
        smiles_list: Sequence[str],
        canonical: Sequence[str],
        cache_dir: Path | str | None,
    ) -> list[dict[str, Any]]:
        """Score ``canonical`` (RDKit canonical forms of ``smiles_list``) against ``path``."""
        bgc = self.featurise(path, smiles=canonical)
        base = self._base_result(bgc, path, METHOD_BGC_MAP)
        results = [
            {**base, "warnings": list(base["warnings"]), "smiles": raw, "canonical_smiles": canon}
            for raw, canon in zip(smiles_list, canonical, strict=True)
        ]
        if base["n_sequences"] == 0:
            for item in results:
                item["match_score"] = None
                item["warnings"].append(
                    f"{path.name}: no CDS translation to embed; upstream BGC-MAP cannot score an "
                    "empty enzyme list, so no match probability was computed"
                )
            return results
        frame = self._bgc_dataframe(bgc)  # one row per SMILES (Bgc.get_info)
        try:
            esm_rep = self.get_bgc_embedding(bgc, cache_dir=cache_dir)
        except EsmMemoryError as exc:
            for item in results:
                item["match_score"] = None
                item["warnings"].append(f"{path.name}: BGC-MAP not computed: {exc}")
            return results
        for item in results:
            item.update(self._esm_fields(bgc))
        scores = self._map_probabilities(frame, esm_rep)
        if len(scores) != len(results):
            raise RuntimeError(
                f"BGC-MAP returned {len(scores)} scores for {len(results)} SMILES ({path.name})"
            )
        for item, score in zip(results, scores, strict=True):
            item["match_score"] = round(float(score), 4)
        return results

    def match_product(
        self, gbk_path: Path | str, smiles: str, cache_dir: Path | str | None = None
    ) -> dict[str, Any]:
        """BGC-MAP match probability of one candidate SMILES (see :meth:`match_products`)."""
        return self.match_products(gbk_path, [smiles], cache_dir=cache_dir)[0]

    def match_products_batch(
        self,
        gbk_path: Path | str,
        smiles_list: Sequence[str],
        cache_dir: Path | str | None = None,
    ) -> list[dict[str, Any]]:
        """Alias of :meth:`match_products` kept for the CLI."""
        return self.match_products(gbk_path, smiles_list, cache_dir=cache_dir)
