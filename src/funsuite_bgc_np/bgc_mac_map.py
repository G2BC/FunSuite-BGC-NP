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
  the ``step3_chemical_classification`` rule environment does.
* **Batch driver** (:func:`run_bgc_mac_map_batch`): Steps 2 and 3, ``funsuite bgc-mac`` and
  ``funsuite bgc-map`` hand every region of a sample to one
  ``python -m funsuite_bgc_np.bgc_mac_map_driver`` process (JSON in, JSON out), which runs one
  :class:`BgcMacMapRunner` for the whole batch, so ESM-2 650M and each ensemble are loaded once.
* **Runner** (:class:`BgcMacMapRunner`, inside that process): the upstream clone in
  ``third_party/bgc_annotation`` is imported and its own code does the work: featurisation is
  ``data_preparation.BGC.Bgc(gbk, database="new").get_enzyme_list()`` (an aSDomain replaces
  its parent CDS; a CDS without domains contributes its whole translation), the ESM-2 batches
  come from ``data_preparation.esm2_emb_cal.Esm_BGC`` and the alphabet's batch converter, the
  datasets and collate functions are ``MACDataset`` / ``MAPDataset`` / ``MAC_collate_fn`` /
  ``MAP_collate_fn``, the ensembles are built by ``experiment.ensemble_utils.generate_ensemblelist``
  (strict ``load_state_dict``) and scored by ``predict_MAC`` / ``predict_MAP``, and SMILES are
  canonicalised with RDKit and tokenised by ``experiment.train.get_smiles_index`` exactly as
  ``experiment/predict_new.py`` does. The only loop written here is the ESM-2 embedding loop of
  ``generate_embedding``, mirrored line by line so that the 650M model stays resident instead of
  being reloaded from disk for every cluster.
* **Subprocess** (:func:`run_upstream_predict`): runs ``experiment/predict_new.py`` unchanged and
  parses its CSV, with the same interpreter. This is the ground truth the runner and the driver
  are tested against (``tests/test_bgc_mac_map.py``); ``funsuite bgc-mac --upstream-cli``
  exposes it.

Every asset (two ensemble checkpoints, the ESM-2 650M weights and their contact-regression
head) is downloaded by ``funsuite setup`` only and md5-verified against the Zenodo records
before it is loaded; nothing is downloaded at run time. A cluster that upstream cannot score
(no CDS translation) yields ``None`` values plus a warning, never a default class or a 0.0.

Upstream quirks that are reproduced deliberately (do not "fix" them here):
* ``generate_embedding`` truncates sequences to 1022 tokens only when it runs on CUDA; on CPU
  the whole translation is embedded. ``esm_truncated_to_1022`` in every result records which
  branch ran.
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

import argparse
import csv
import hashlib
import json
import logging
import os
import pickle
import subprocess
import sys
import tempfile
import types
from collections import deque
from collections.abc import Mapping, Sequence
from functools import partial
from pathlib import Path
from typing import Any

from .consolidation.models import upstream_method
from .defaults import resolve_cpus, thread_environment
from .reporting import TimeLimit, guard_process, run_installation, run_process
from .tool_assets import (
    HOME,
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
#: Overrides :func:`bgc_annotation_root` (T89); named after the tool, like the variable above.
BGC_MAC_MAP_DIR_VAR = asset_dir_variable("bgc_mac_map")
#: What :func:`run_bgc_mac_map_batch` runs with that environment's interpreter.
DRIVER_MODULE = "funsuite_bgc_np.bgc_mac_map_driver"

ZENODO_RECORD_ID: str = "20688675"
ESM_ZENODO_RECORD_ID: str = "7566741"
UPSTREAM_REPO_URL: str = "https://github.com/EvoCatalysis/BGC_annotation.git"

METHOD_BGC_MAC: str = upstream_method("bgc-mac", f"zenodo-{ZENODO_RECORD_ID}")
METHOD_BGC_MAP: str = upstream_method("bgc-map", f"zenodo-{ZENODO_RECORD_ID}")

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


def bgc_annotation_root() -> Path:
    """Root of the EvoCatalysis/BGC_annotation clone and its checkpoints.

    ``FUNSUITE_BGC_MAC_MAP_DIR`` when it is set (strict, :func:`tool_assets.tool_asset_root`);
    otherwise ``third_party/bgc_annotation`` of the checkout when that directory exists, else
    ``~/.funsuite/bgc_annotation``. The two defaults are the ones earlier versions used, so
    existing installations keep working.
    """
    repository = tool_asset_root("bgc_mac_map", relative="bgc_annotation")
    if asset_dir_override("bgc_mac_map") is not None or repository.is_dir():
        return repository
    return default_asset_root("bgc_mac_map", HOME, "bgc_annotation")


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
    root = root or bgc_annotation_root()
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


def verify_asset_checksums(
    names: Sequence[str] | None = None, root: Path | None = None
) -> dict[str, str]:
    """md5-verify assets against the published checksums; raise on any mismatch.

    Returns ``{name: md5}`` for the verified files. A missing or corrupt file raises
    ``RuntimeError`` naming it and ``funsuite setup``; nothing is re-downloaded here.
    """
    root = root or bgc_annotation_root()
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
            + "\nRun 'funsuite setup' (or 'funsuite bootstrap-bgc-annotation') during installation "
            "to re-download the published files; nothing is downloaded at run time."
        )
    return digests


def check_bgc_annotation_assets(verify_checksums: bool = False) -> dict[str, Any]:
    """Pre-flight for BGC-MAC and BGC-MAP: packages, clone files and assets. Downloads nothing.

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

    missing_files = [rel for rel in UPSTREAM_REQUIRED_FILES if not (root / rel).is_file()]
    status["assets"]["upstream_clone"] = not missing_files
    if missing_files:
        status["ready"] = False
        status["errors"].append(
            f"EvoCatalysis/BGC_annotation clone incomplete at {root} (missing "
            f"{', '.join(missing_files)}). Run 'funsuite setup' during installation."
            f"{asset_root_hint('bgc_mac_map')}"
        )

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
                f"at {path}. Run 'funsuite setup' during installation."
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
    import shutil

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


def bootstrap_bgc_annotation(
    target_dir: Path | None = None,
    reporter: Any = None,
    hub_dir: Path | None = None,
) -> bool:
    """Clone the upstream code and fetch + md5-verify every asset (``funsuite setup`` only).

    The ESM-2 files are downloaded into the torch hub cache (``hub_dir``, default
    :func:`torch_hub_checkpoints_dir`, where fair-esm keeps them) and linked into the clone's
    ``data/`` directory, which is where ``predict_new.py`` and the in-process runner read them.
    A file whose md5 does not match the published record is deleted and the setup fails.
    """
    root = target_dir or bgc_annotation_root()
    root.mkdir(parents=True, exist_ok=True)
    hub_dir = hub_dir or torch_hub_checkpoints_dir()

    if reporter:
        reporter.initialization("Bootstrapping BGC-MAC and BGC-MAP (code, checkpoints, ESM-2 650M)...")

    if not (root / "experiment" / "predict_new.py").is_file():
        if reporter:
            reporter.initialization(f"Cloning {UPSTREAM_REPO_URL} into {root}...")
        res = run_installation(
            ["git", "clone", UPSTREAM_REPO_URL, str(root)],
            what="The BGC_annotation clone",
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode != 0 or not (root / "experiment" / "predict_new.py").is_file():
            raise RuntimeError(f"Failed to clone BGC_annotation into {root}: {res.stderr.strip()}")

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

    if reporter:
        reporter.initialization("Verifying md5 checksums against the Zenodo records...")
    try:
        digests = verify_asset_checksums(root=root)
    except RuntimeError as exc:
        for name in ASSET_FILES:
            path = _asset_path(name, root)
            if path.is_file() and not path.is_symlink() and _md5(path) != ASSET_FILES[name]["md5"]:
                path.unlink()
        raise RuntimeError(f"{exc}\nCorrupt downloads were removed; rerun 'funsuite setup'.") from exc

    get_checkpoint_paths(root)["esm_cache_dir"].mkdir(parents=True, exist_ok=True)
    if reporter:
        for name, digest in digests.items():
            reporter.initialization(f"  {name}: md5 {digest} OK")
        reporter.initialization("BGC-MAC and BGC-MAP assets installed and verified.")
    return True


def prepare_upstream_imports(root: Path | None = None) -> Path:
    """Make the clone importable (``model``, ``data_preparation``, ``experiment`` packages).

    Also registers tensorboard's ``notf`` opt-out so that importing ``experiment.trainer``
    (through ``ensemble_utils`` / ``train``) never loads TensorFlow; see the module docstring.
    """
    root = root or bgc_annotation_root()
    root_str = str(root.resolve())
    if root_str not in sys.path:
        sys.path.insert(0, root_str)
    sys.modules.setdefault("tensorboard.compat.notf", types.ModuleType("tensorboard.compat.notf"))
    return root


def upstream_clone_commit(root: Path | None = None) -> str | None:
    """Short git commit of the clone, for provenance (``None`` when unavailable)."""
    root = root or bgc_annotation_root()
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

    Raises ``ValueError`` for a SMILES RDKit cannot parse (upstream crashes on the same input).
    """
    from rdkit import Chem

    text = smiles.strip()
    if not text:
        raise ValueError("Empty SMILES string")
    mol = Chem.MolFromSmiles(text)
    if mol is None:
        raise ValueError(f"RDKit could not parse SMILES {text!r}")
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
    budget; Steps 2 and 3 pass theirs): past it the process group is killed and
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
# Runner (run by the batch driver, inside funsuite-bgc-mac-map)
# ---------------------------------------------------------------------------------------------


class BgcMacMapRunner:
    """Run the BGC-MAC and BGC-MAP ensembles through the upstream clone's own code.

    It needs torch and the rest of the stack in the running interpreter, so FunSuite creates it
    only inside ``funsuite-bgc-mac-map``, in the batch driver (:mod:`.bgc_mac_map_driver`).
    Models are loaded lazily, once, and every checkpoint is md5-verified before it is read.
    The ensembles stay on the CPU (``generate_ensemblelist`` never moves them, so upstream
    scores on the CPU too); ESM-2 runs on CUDA when available, as in ``generate_embedding``.
    """

    ESM_BATCH_SIZE: int = 32  # data_preparation/esm2_emb_cal.py::generate_embedding
    ESM_MAX_TOKENS: int = 1022  # idem; applied on CUDA only (upstream behaviour)
    ESM_LAYER: int = 33

    def __init__(
        self, device: str | None = None, lazy_load: bool = True, threads: int | None = None
    ) -> None:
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
                "Run 'funsuite setup' or 'funsuite bootstrap-bgc-annotation' during installation."
            )
        prepare_upstream_imports(self.root)

        if device:
            self.device = torch.device(device)
        else:
            self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

        self._esm_model: Any = None
        self._esm_alphabet: Any = None
        self._mac_models: list[Any] | None = None
        self._mac_config: Any = None
        self._map_models: list[Any] | None = None
        self._map_config: Any = None
        self._verified: set[str] = set()
        self._cache: dict[str, dict[str, list[Any]]] = {}
        self.upstream_commit = upstream_clone_commit(self.root)

        if not lazy_load:
            self.load_esm_model()
            self.load_mac_ensemble()
            self.load_map_ensemble()

    # -- loading -----------------------------------------------------------------------------

    def _verify(self, names: Sequence[str]) -> None:
        pending = [n for n in names if n not in self._verified]
        if pending:
            verify_asset_checksums(pending, root=self.root)
            self._verified.update(pending)

    def load_esm_model(self) -> None:
        """Load ESM-2 650M strictly (regression head co-located, as ``load_model_and_alphabet_local`` requires)."""
        if self._esm_model is not None:
            return
        import esm
        import torch

        # esm2_emb_cal.py does this at import: the checkpoint pickles an argparse.Namespace.
        torch.serialization.add_safe_globals([argparse.Namespace])
        self._verify(ESM_ASSETS)
        weights = get_checkpoint_paths(self.root)["esm2_weights"]
        logger.info("Loading ESM-2 650M from %s", weights)
        model, alphabet = esm.pretrained.load_model_and_alphabet_local(str(weights))
        model.eval()
        if self.device.type == "cuda":
            model = model.cuda()
        self._esm_model = model
        self._esm_alphabet = alphabet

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
    def _bgc_dataframe(bgc: Any) -> Any:
        """The ``BGC_data`` frame of ``predict_new.py::extract_bgc`` for one ``Bgc``."""
        import pandas as pd

        columns = ["BGC_number", "product", "biosyn_class", "enzyme_list", "is_product"]
        frame = pd.DataFrame(columns=columns)
        for info in bgc.get_info():
            frame.loc[len(frame)] = info
        return frame

    # -- ESM-2 embedding (mirror of generate_embedding with a resident model) ----------------

    def embed_sequences(self, bgc_number: str, sequences: Sequence[str]) -> dict[str, list[Any]]:
        """Layer-33 first-token ESM-2 representations, one tensor per sequence.

        Mirrors ``data_preparation/esm2_emb_cal.py::generate_embedding`` (dataset ``Esm_BGC``,
        the alphabet's batch converter as collate, batch size 32, no shuffling, truncation to
        1022 tokens on CUDA only, ``representations[33][i, 0, :]``) with the model already
        loaded by :meth:`load_esm_model` instead of reloading it from disk per call.
        """
        import pandas as pd
        import torch
        from data_preparation.esm2_emb_cal import Esm_BGC
        from torch.utils.data import DataLoader

        self.load_esm_model()
        frame = pd.DataFrame({"BGC_number": [bgc_number], "enzyme_list": [list(sequences)]})
        dataset = Esm_BGC.from_df(frame)
        dataloader = DataLoader(
            dataset,
            collate_fn=self._esm_alphabet.get_batch_converter(),
            batch_size=self.ESM_BATCH_SIZE,
            shuffle=False,
        )
        result: dict[str, list[Any]] = {}
        with torch.no_grad():
            for labels, _strs, toks in dataloader:
                if self.device.type == "cuda":
                    toks = toks.to(device="cuda", non_blocking=True)
                    toks = toks[:, : self.ESM_MAX_TOKENS]
                out = self._esm_model(toks, repr_layers=[self.ESM_LAYER], return_contacts=False)
                representations = {
                    layer: t.to(device="cpu") for layer, t in out["representations"].items()
                }
                for i, label in enumerate(labels):
                    result.setdefault(label, [])
                    for t in representations.values():  # one requested layer: the first token
                        result[label].append(t[i, 0, :].clone())
        return result

    def get_bgc_embedding(
        self, bgc: Any, cache_dir: Path | str | None = None
    ) -> dict[str, list[Any]]:
        """``{bgc_number: [tensor per enzyme]}`` for one ``Bgc`` (memory and optional disk cache)."""
        import torch

        key = str(Path(bgc.gbk).resolve())
        if key in self._cache:
            return self._cache[key]
        disk_cache: Path | None = None
        if cache_dir:
            disk_cache = Path(cache_dir).expanduser() / f"{bgc.bgc_number}_esm.pt"
            if disk_cache.is_file():
                esm_rep = torch.load(str(disk_cache), map_location="cpu", weights_only=True)
                self._cache[key] = esm_rep
                return esm_rep
        esm_rep = self.embed_sequences(bgc.bgc_number, self.enzyme_sequences(bgc))
        self._cache[key] = esm_rep
        if disk_cache is not None:
            disk_cache.parent.mkdir(parents=True, exist_ok=True)
            torch.save(esm_rep, str(disk_cache))
        return esm_rep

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
            "upstream_commit": self.upstream_commit,
            "warnings": [],
        }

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
        esm_rep = self.get_bgc_embedding(bgc, cache_dir=cache_dir)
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
        """
        path = Path(gbk_path).expanduser().resolve()
        if not smiles_list:
            return []
        canonical = [canonical_smiles(s) for s in smiles_list]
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
        esm_rep = self.get_bgc_embedding(bgc, cache_dir=cache_dir)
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
