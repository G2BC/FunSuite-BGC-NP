"""CoreFinder/BGC-Finder annotation orchestration.

Wraps the upstream BGC-Finder CLI (Kang et al. 2025, bioRxiv 10.1101/2025.04.29.651206 v2;
https://github.com/HUST-NingKang-Lab/BGC-Finder). Nothing of the model is reimplemented
here: :func:`annotate_with_corefinder` runs the upstream ``main.py annotate`` in a
subprocess through :mod:`funsuite_bgc_np.corefinder_driver`, which loads the published
checkpoints strictly (any weight missing from, unexpected in or mismatched with the
checkpoint aborts the run) and offline, at the revisions pinned below.

Installation vs. run time (AGENTS.md mandatory rule): :func:`bootstrap_corefinder` (``funsuite
setup`` / ``funsuite bootstrap-corefinder``) clones the source, downloads the classifier
checkpoint and prefetches the ESM-2 embedder into ``third_party/corefinder/``.
:func:`locate_corefinder_assets` only verifies those assets and fails with an actionable
message; the run itself sets ``HF_HUB_OFFLINE=1`` so nothing is downloaded.

Environment (T86): torch and the pinned transformers live only in
``workflow/envs/corefinder.yaml`` (conda env ``funsuite-corefinder``). ``funsuite setup`` stores
its prefix as ``FUNSUITE_COREFINDER_ENV``; when it is set, the driver runs with that
environment's interpreter and the package checks probe it (:func:`corefinder_python`), so the
root environment (consolidation in ``funsuite bgc-mining`` / ``mine-consolidate``, the web runner, the
Snakemake ``onstart`` gate) runs CoreFinder. Unset, the running environment must carry it.

Input cap
---------
The published classifier (``KangHuggingface/BGC-Finder``, ``corefinder_model/config.json``)
is a RoBERTa token classifier with ``max_position_embeddings = 128`` and relative
(``relative_key_query``) position embeddings, so its per-layer distance table holds
``2 * 128 - 1`` entries and a cluster is scored as one sequence of at most 128 positions:
one CLS row plus one row per CDS. A GenBank input with more than
:data:`MAX_CDS_PER_INPUT` (127) CDS features cannot be scored by the upstream code (it
fails inside the attention layer), so the wrapper rejects it up front instead of
truncating or splitting the cluster, which upstream never does. A Gene Prediction
sequence of more CDS is the one exception, and FunSuite's own rule, not the wrapper's: the
consolidation cuts it into non-overlapping windows of at most this many consecutive CDS
(``consolidation/corefinder_windows.py``, ``funsuite-heuristic:corefinder-windows``, T637) and
runs each window as an input of its own, so every input the wrapper sees is within the cap.

Reuse (T105)
------------
The summary JSON records its ``run`` (:func:`corefinder_run_record`): the name and SHA-256 of
every GenBank file BGC-Finder read, the BGC-Finder commit and the classifier and ESM-2
revisions. A completed run is reused only when that record equals the one of the run about to
be made (:func:`reusable_corefinder_run`); a run written before T105 records none and is never
reused. File names alone (:func:`is_corefinder_complete`) only say that a run finished.
"""

from __future__ import annotations

import csv
import hashlib
import json
import logging
import os
import pickle
import shutil
import sys
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .base import BaseTool, extract_sample_name, keyword_options, own_options, registry, resolve_tool_output_dir
from .results_layout import ResultsLayout, sample_root_of
from .pipeline_steps import BGC_MINING
from .defaults import thread_environment
from .reporting import PipelineReporter, TimeLimit, run_installation, run_process
from .tool_assets import asset_root_hint, tool_asset_root
from .tool_envs import (
    distribution_version,
    env_bin_dir,
    env_python,
    module_status,
    tool_subprocess_env,
    unset_variable_note,
)

#: The dedicated CoreFinder environment and the variable naming its prefix (or ``bin/``).
COREFINDER_ENV_FILE = "workflow/envs/corefinder.yaml"
COREFINDER_ENV_NAME = "funsuite-corefinder"
COREFINDER_ENV_VAR = "FUNSUITE_COREFINDER_ENV"

# BGC-Finder accepts GenBank suffixes (.gb, .gbk), with staging support for .gbff and .genbank.
GENBANK_EXTENSIONS = (".gb", ".gbk", ".gbff", ".genbank")
COREFINDER_REPOSITORY = "https://github.com/HUST-NingKang-Lab/BGC-Finder.git"
#: Hugging Face repository of the published token classifier and the commit ``funsuite
#: setup`` downloads (the repository's ``main`` at the time of pinning).
COREFINDER_MODEL_REPOSITORY = "KangHuggingface/BGC-Finder"
COREFINDER_MODEL_REVISION = "3fd913a3ca2ee923b07527aff188827d8837e092"
#: Files upstream ``annotate.py`` reads from ``<-m>/corefinder_model/`` (the root of the
#: Hugging Face repository; its nested ``corefinder_model/`` copy is byte-identical).
COREFINDER_MODEL_FILES = ("config.json", "pytorch_model.bin")
#: ESM-2 embedder hard-coded in upstream ``annotate.py`` and the commit prefetched at setup
#: into ``HF_HOME=<assets>/huggingface`` (``hub/models--facebook--esm2_t33_650M_UR50D``).
ESM_REPOSITORY = "facebook/esm2_t33_650M_UR50D"
ESM_REVISION = "08e4846e537177426273712802403f7ba8261b6c"
#: Snapshot files ``EsmModel.from_pretrained`` / ``EsmTokenizer.from_pretrained`` need
#: (safetensors weights; the duplicate ``pytorch_model.bin`` and ``tf_model.h5`` are not fetched).
ESM_FILES = (
    "config.json",
    "model.safetensors",
    "special_tokens_map.json",
    "tokenizer_config.json",
    "vocab.txt",
)
#: ``{module: pip name}`` the driver's interpreter must import (``pkg_resources`` is imported by
#: upstream ``main.py``; ``funsuite_bgc_np`` holds the driver it runs with ``-m``).
COREFINDER_RUNTIME_MODULES: dict[str, str] = {
    "torch": "torch",
    "transformers": "transformers",
    "huggingface_hub": "huggingface_hub",
    "tqdm": "tqdm",
    "Bio": "biopython",
    "pandas": "pandas",
    "pkg_resources": "setuptools<81",
    "funsuite_bgc_np": "funsuite-bgc-np",
}
#: transformers 5 renames checkpoint keys; the upstream freeze is 4.41.2 (requirements.txt).
TRANSFORMERS_MAX_MAJOR = 4
#: Upstream label vocabularies (annotate.py ``prod_dict`` and model_utils.py ``label_dict``).
COREFINDER_PRODUCTS = (
    "Alkaloid",
    "NRP",
    "Other",
    "Polyketide",
    "RiPP",
    "Saccharide",
    "Terpene",
)
COREFINDER_GENE_LABELS = (
    "biosynthetic",
    "biosynthetic-additional",
    "other",
    "regulatory",
    "transport",
)
#: See the module docstring: 128 positions = 1 CLS row + at most 127 CDS.
MAX_CDS_PER_INPUT = 127
SETUP_HINT = (
    "All downloads and configurations must occur during installation and not during "
    "initialization: run 'funsuite setup' (or 'funsuite bootstrap-corefinder') during "
    "installation."
)
#: Fields of a summary's ``run`` record (:func:`corefinder_run_record`) that must equal those of
#: the run about to be made for its annotations to stand for it (T105): the BGC-Finder commit
#: (``method``), the classifier (its pinned revision, and its directory, the only identity of a
#: custom ``--model-dir``), the ESM-2 revision and the GenBank files read (name and SHA-256).
COREFINDER_REUSE_FIELDS = ("method", "model_revision", "model_dir", "esm_revision", "inputs")

logger = logging.getLogger(__name__)


def corefinder_assets_dir() -> Path:
    """Managed CoreFinder assets (source, classifier, ESM-2 snapshot): ``FUNSUITE_COREFINDER_DIR``,
    else ``third_party/corefinder`` of the checkout (:func:`tool_assets.tool_asset_root`)."""
    return tool_asset_root("corefinder")


def esm_cache_home(assets: Path | None = None) -> Path:
    """``HF_HOME`` used for CoreFinder runs (``<assets>/huggingface``)."""
    return (assets or corefinder_assets_dir()) / "huggingface"


def esm_snapshot_dir(assets: Path | None = None) -> Path:
    """Directory of the pinned ESM-2 snapshot inside the managed Hugging Face cache."""
    return (
        esm_cache_home(assets)
        / "hub"
        / f"models--{ESM_REPOSITORY.replace('/', '--')}"
        / "snapshots"
        / ESM_REVISION
    )


def missing_esm_files(assets: Path | None = None) -> list[str]:
    """ESM-2 snapshot files that are absent (symlinks are followed, so a blob must exist)."""
    snapshot = esm_snapshot_dir(assets)
    return [name for name in ESM_FILES if not (snapshot / name).is_file()]


def missing_model_files(model_dir: Path) -> list[str]:
    """Classifier files absent from ``<model_dir>/corefinder_model/`` (what upstream reads)."""
    classifier = Path(model_dir) / "corefinder_model"
    return [name for name in COREFINDER_MODEL_FILES if not (classifier / name).is_file()]


def corefinder_python() -> Path:
    """Interpreter that runs the CoreFinder driver: the ``funsuite-corefinder`` environment's
    when ``FUNSUITE_COREFINDER_ENV`` is set (strict), else this one (inside that environment or
    its Snakemake rule environment). The path may not exist; the checks report it."""
    return env_python(COREFINDER_ENV_VAR) or Path(sys.executable)


def corefinder_env_hint() -> str:
    """Where CoreFinder's runtime was looked up and where it lives, for the pre-flight messages."""
    bin_dir = env_bin_dir(COREFINDER_ENV_VAR)
    where = (
        f"{COREFINDER_ENV_VAR} names {bin_dir}"
        if bin_dir is not None
        else f"{COREFINDER_ENV_VAR} is not set, so this environment ({sys.prefix}) was checked"
    )
    return (
        f"{where}. CoreFinder's runtime (torch, transformers 4.41.2) lives only in conda env "
        f"'{COREFINDER_ENV_NAME}' ({COREFINDER_ENV_FILE}), which 'funsuite setup --tools "
        f"corefinder' creates and stores in {COREFINDER_ENV_VAR}; the root environment.yml does "
        f"not carry transformers.{unset_variable_note(COREFINDER_ENV_VAR)}"
    )


def corefinder_package_status() -> dict[str, bool]:
    """``{pip name: importable}`` of :data:`COREFINDER_RUNTIME_MODULES` in :func:`corefinder_python`."""
    python = corefinder_python()
    if not python.is_file():
        return {pip: False for pip in COREFINDER_RUNTIME_MODULES.values()}
    return module_status(python, COREFINDER_RUNTIME_MODULES)


def transformers_pin_error() -> str | None:
    """Message when the transformers of :func:`corefinder_python` violates the ``<5`` pin."""
    python = corefinder_python()
    installed = distribution_version(python, "transformers") if python.is_file() else None
    if installed is None:
        return None
    try:
        major = int(installed.split(".", 1)[0])
    except ValueError:
        return None
    if major <= TRANSFORMERS_MAX_MAJOR:
        return None
    return (
        f"transformers {installed} is installed ({python}), but CoreFinder is pinned to "
        "transformers<5 (upstream freeze 4.41.2): a transformers 5 build renames checkpoint "
        "keys and would re-initialise weights of the published network. "
        + corefinder_env_hint()
    )


def verify_corefinder_dependencies() -> None:
    """Fail before analysis if CoreFinder's Python runtime is incomplete or unpinned."""
    missing = [pkg for pkg, present in corefinder_package_status().items() if not present]
    if missing:
        raise RuntimeError(
            f"CoreFinder dependencies are missing for {corefinder_python()}: "
            f"{', '.join(missing)}. {corefinder_env_hint()}"
        )
    pin_error = transformers_pin_error()
    if pin_error:
        raise RuntimeError(pin_error)


@dataclass(frozen=True)
class CoreFinderAssets:
    """Verified locations of everything a CoreFinder run reads."""

    script: Path  #: upstream ``main.py``
    model_dir: Path  #: passed to upstream ``-m``; it reads ``<model_dir>/corefinder_model/``
    esm_snapshot: Path  #: pinned ESM-2 snapshot inside the managed cache
    assets: Path  #: managed assets root (``HF_HOME`` is ``<assets>/huggingface``)


def locate_corefinder_assets(
    script: str | Path | None = None, model_dir: str | Path | None = None
) -> CoreFinderAssets:
    """Verify (never download) the source, classifier checkpoint and ESM-2 snapshot.

    ``script`` (or ``$COREFINDER_SCRIPT``) and ``model_dir`` override the managed locations
    under :func:`corefinder_assets_dir`; the ESM-2 snapshot is always the managed one.
    """
    assets = corefinder_assets_dir()
    problems: list[str] = []

    explicit_script = script or os.environ.get("COREFINDER_SCRIPT")
    resolved_script = (
        Path(explicit_script).expanduser().resolve()
        if explicit_script
        else assets / "source" / "main.py"
    )
    if not resolved_script.is_file():
        problems.append(f"BGC-Finder entry point not found: {resolved_script}")

    resolved_model = (
        Path(model_dir).expanduser().resolve() if model_dir else assets / "model"
    )
    for name in missing_model_files(resolved_model):
        problems.append(
            f"classifier file missing: {resolved_model / 'corefinder_model' / name}"
        )

    snapshot = esm_snapshot_dir(assets)
    for name in missing_esm_files(assets):
        problems.append(f"ESM-2 snapshot file missing: {snapshot / name}")

    if problems:
        raise RuntimeError(
            "CoreFinder assets are incomplete:\n  - "
            + "\n  - ".join(problems)
            + f"\n{SETUP_HINT}{asset_root_hint('corefinder')}"
        )
    return CoreFinderAssets(
        script=resolved_script,
        model_dir=resolved_model,
        esm_snapshot=snapshot,
        assets=assets,
    )


def corefinder_source_commit(source_dir: str | Path) -> str | None:
    """Commit of the BGC-Finder checkout, read from its ``.git`` without invoking git."""
    git_dir = Path(source_dir) / ".git"
    try:
        head = (git_dir / "HEAD").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if not head.startswith("ref: "):
        return head or None
    ref = head[len("ref: ") :].strip()
    try:
        return (git_dir / ref).read_text(encoding="utf-8").strip() or None
    except OSError:
        pass
    try:
        packed = (git_dir / "packed-refs").read_text(encoding="utf-8")
    except OSError:
        return None
    for line in packed.splitlines():
        fields = line.split()
        if len(fields) == 2 and fields[1] == ref:
            return fields[0]
    return None


def corefinder_method_label(source_dir: str | Path) -> str:
    """``upstream:bgc-finder@<commit>`` for the checkout that produced a result."""
    from .consolidation.models import upstream_method

    return upstream_method("bgc-finder", corefinder_source_commit(source_dir) or "unknown")


def prepare_corefinder(reporter: PipelineReporter | None = None) -> tuple[Path, Path]:
    """Verify CoreFinder dependencies and assets before analysis (no downloads)."""
    verify_corefinder_dependencies()
    assets = locate_corefinder_assets()

    if reporter:
        python = corefinder_python()
        reporter.initialization(f"CoreFinder interpreter: {python}")
        for package in ("torch", "transformers", "huggingface-hub"):
            found = distribution_version(python, package)
            reporter.initialization(f"{package}: {found or 'version unavailable'}")
        reporter.initialization(f"CoreFinder script: {assets.script}")
        reporter.initialization(
            f"CoreFinder source commit: {corefinder_source_commit(assets.script.parent) or 'unknown'}"
        )
        reporter.initialization(f"CoreFinder model: {assets.model_dir / 'corefinder_model'}")
        reporter.initialization(f"ESM-2 snapshot: {assets.esm_snapshot}")

    return assets.script, assets.model_dir


@contextmanager
def _bootstrap_lock(assets_dir: Path) -> Iterator[None]:
    """Serialize bootstrap work when multiple Snakemake samples start together."""
    assets_dir.mkdir(parents=True, exist_ok=True)
    lock_file = assets_dir / ".bootstrap.lock"
    with lock_file.open("w") as handle:
        try:
            import fcntl
        except ImportError:
            yield
            return
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def bootstrap_corefinder(
    assets_dir: str | Path | None = None, reporter: PipelineReporter | None = None
) -> tuple[Path, Path]:
    """Download the upstream source, classifier and ESM-2 embedder into the managed assets.

    Installation step only (``funsuite setup``). Idempotent: the source goes to
    ``source/`` (untouched afterwards: the driver injects its run-time kwargs instead of
    patching ``annotate.py``), the classifier to ``model/corefinder_model/`` at
    :data:`COREFINDER_MODEL_REVISION`, and the ESM-2 snapshot at :data:`ESM_REVISION` into
    the Hugging Face cache under ``<assets>/huggingface`` so runs work with
    ``HF_HUB_OFFLINE=1``.
    """
    assets = (
        Path(assets_dir).expanduser().resolve()
        if assets_dir
        else corefinder_assets_dir()
    )
    source_dir = assets / "source"
    script = source_dir / "main.py"
    model_dir = assets / "model"
    model = model_dir / "corefinder_model"

    with _bootstrap_lock(assets):
        if not script.is_file():
            if source_dir.exists() and any(source_dir.iterdir()):
                raise RuntimeError(
                    f"Incomplete CoreFinder source directory: {source_dir}"
                )
            command = [
                "git",
                "clone",
                "--depth",
                "1",
                COREFINDER_REPOSITORY,
                str(source_dir),
            ]
            limit = TimeLimit.installation("the CoreFinder clone")
            if reporter:
                reporter.initialization("downloading CoreFinder source")
                reporter.run_command(command, log_file=reporter.initialization_log, limit=limit)
            else:
                run_installation(command, what="The CoreFinder clone", check=True)

        need_model = bool(missing_model_files(model_dir))
        need_esm = bool(missing_esm_files(assets))
        if need_model or need_esm:
            try:
                from huggingface_hub import snapshot_download
                try:
                    from huggingface_hub import disable_progress_bars
                except ImportError:
                    try:
                        from huggingface_hub.utils import disable_progress_bars
                    except ImportError:
                        def disable_progress_bars() -> None:
                            pass
            except ImportError as error:
                raise RuntimeError(
                    "CoreFinder bootstrap requires huggingface-hub. Reinstall FunSuite-BGC-NP to install it."
                ) from error
            if reporter:
                disable_progress_bars()
        if need_model:
            model.mkdir(parents=True, exist_ok=True)
            if reporter:
                reporter.initialization(
                    f"downloading CoreFinder model {COREFINDER_MODEL_REPOSITORY}@{COREFINDER_MODEL_REVISION[:12]}"
                )
            snapshot_download(
                repo_id=COREFINDER_MODEL_REPOSITORY,
                revision=COREFINDER_MODEL_REVISION,
                local_dir=str(model),
                allow_patterns=list(COREFINDER_MODEL_FILES),
            )
            still_missing = missing_model_files(model_dir)
            if still_missing:
                raise RuntimeError(
                    f"CoreFinder model download left files missing in {model}: {', '.join(still_missing)}"
                )
        if need_esm:
            cache_dir = esm_cache_home(assets) / "hub"
            cache_dir.mkdir(parents=True, exist_ok=True)
            if reporter:
                reporter.initialization(
                    f"prefetching ESM-2 embedder {ESM_REPOSITORY}@{ESM_REVISION[:12]} into {cache_dir}"
                )
            snapshot_download(
                repo_id=ESM_REPOSITORY,
                revision=ESM_REVISION,
                cache_dir=str(cache_dir),
                allow_patterns=list(ESM_FILES),
            )
            still_missing = missing_esm_files(assets)
            if still_missing:
                raise RuntimeError(
                    f"ESM-2 prefetch left files missing in {esm_snapshot_dir(assets)}: {', '.join(still_missing)}"
                )
        if reporter:
            reporter.version(
                "CoreFinder source",
                ["git", "-C", str(source_dir), "rev-parse", "--short", "HEAD"],
            )
            reporter.initialization(
                f"CoreFinder model: {COREFINDER_MODEL_REPOSITORY}@{COREFINDER_MODEL_REVISION[:12]}"
            )
            reporter.initialization(f"ESM-2 embedder: {ESM_REPOSITORY}@{ESM_REVISION[:12]}")

    return script, model_dir


def find_corefinder_inputs(
    input_path: str | Path,
    antismash_dir: str | Path | None = None,
) -> list[Path]:
    """Return antiSMASH region GenBank files or genome GenBank files, in deterministic order."""
    path = Path(input_path).expanduser().resolve()
    if not path.exists():
        raise FileNotFoundError(f"CoreFinder input does not exist: {path}")
    if path.is_file():
        if path.suffix.lower() not in GENBANK_EXTENSIONS:
            raise ValueError(f"CoreFinder input must be a GenBank file: {path}")
        return [path]

    # 1. Direct cluster or region GenBank files in input_path
    region_or_clusters = sorted(
        (
            item
            for item in path.iterdir()
            if item.is_file()
            and item.suffix.lower() in GENBANK_EXTENSIONS
            and (
                ".region" in item.name.lower()
                or "_bgc" in item.name.lower()
                or "cluster" in item.name.lower()
                or "cluster" in path.name.lower()
                or "consolidated" in path.name.lower()
            )
        ),
        key=lambda item: item.name.lower(),
    )
    if region_or_clusters:
        return region_or_clusters

    # 2. Check if antiSMASH outputs exist for this sample (e.g. from preceding antiSMASH step)
    sample_name = extract_sample_name(path)
    candidates: list[Path] = []
    if antismash_dir:
        candidates.append(Path(antismash_dir).expanduser().resolve())
        candidates.append(
            Path(antismash_dir).expanduser().resolve() / sample_name
        )
    candidates.append(ResultsLayout(path).tool_dir("bgc_mining", "antismash"))  # the sample directory itself, in either layout (T623)
    candidates.extend([
        # Sample-centric structure: results/<sample>/antismash
        path.parent / "results" / sample_name / "antismash",
        Path.cwd() / "results" / sample_name / "antismash",
        Path("results") / sample_name / "antismash",
        # Legacy tool-centric structure: results/antismash/<sample>
        path.parent / "results" / "antismash" / sample_name,
        Path.cwd() / "results" / "antismash" / sample_name,
        Path("results/antismash") / sample_name,
    ])
    for cand in candidates:
        if cand.is_dir():
            cand_regions = sorted(
                cand.glob("*.region*.gbk"), key=lambda item: item.name.lower()
            )
            if cand_regions:
                return cand_regions

    # 3. Direct GenBank files in input directory (fallback for whole-genome GenBank)
    direct_genbanks = sorted(
        (
            item
            for item in path.iterdir()
            if item.is_file() and item.suffix.lower() in GENBANK_EXTENSIONS
        ),
        key=lambda item: item.name.lower(),
    )
    if direct_genbanks:
        return direct_genbanks

    raise FileNotFoundError(
        f"No GenBank files or antiSMASH regions were found in CoreFinder input: {path}"
    )


def inspect_corefinder_input(genbank: str | Path) -> int:
    """Count the CDS features BGC-Finder will embed and reject inputs it cannot score.

    Mirrors what upstream ``annotate.py`` reads (every ``CDS`` feature, its
    ``/locus_tag`` and ``/translation``) without running it, so that a file upstream
    would abort on, or that exceeds the 128-position cap (see the module docstring),
    fails here with an explicit message. Returns the CDS count.
    """
    from Bio import SeqIO

    path = Path(genbank)
    try:
        records = list(SeqIO.parse(str(path), "genbank"))
    except (ValueError, AssertionError, OSError) as error:
        raise RuntimeError(f"CoreFinder input is not a readable GenBank file: {path} ({error})") from error

    count = 0
    problems: list[str] = []
    for record in records:
        for feature in record.features:
            if feature.type != "CDS":
                continue
            count += 1
            label = feature.qualifiers.get("locus_tag", [""])[0] or str(feature.location)
            if not feature.qualifiers.get("locus_tag", [""])[0]:
                problems.append(f"CDS at {feature.location} of {record.id} has no /locus_tag")
            if not feature.qualifiers.get("translation", [""])[0]:
                problems.append(f"CDS {label} of {record.id} has no /translation")
    if problems:
        raise RuntimeError(
            f"CoreFinder input {path} cannot be scored: BGC-Finder reads /locus_tag and "
            "/translation of every CDS and would abort on "
            + "; ".join(problems[:5])
            + (f"; {len(problems) - 5} more" if len(problems) > 5 else "")
        )
    if count == 0:
        raise RuntimeError(f"CoreFinder input {path} has no CDS feature; BGC-Finder needs at least one")
    if count > MAX_CDS_PER_INPUT:
        raise RuntimeError(
            f"CoreFinder input {path} has {count} CDS, above the {MAX_CDS_PER_INPUT}-CDS cap of the "
            "published classifier (128 positions including the CLS row, relative_key_query "
            "distance table). FunSuite does not truncate or split clusters because upstream "
            "never does; score a smaller region instead."
        )
    return count


def read_corefinder_predictions(
    pkl_path: str | Path, expected_genes: int | None = None
) -> dict[str, Any]:
    """Load one upstream ``*_annotations.pkl`` and enforce the upstream output contract.

    ``annotate.py`` writes ``{"product": <one of 7 labels>, "gene_function": [<one of 5
    labels> per CDS], "gene_name": [<locus_tag> per CDS]}``. Anything else (unreadable
    pickle, other labels, ``gene_function``/``gene_name`` of different lengths, a count that
    differs from the CDS the input carries) raises instead of being padded or defaulted.
    """
    path = Path(pkl_path)
    if not path.is_file() or path.stat().st_size == 0:
        raise RuntimeError(
            f"CoreFinder completed without creating its expected output: {path}"
        )
    try:
        with path.open("rb") as handle:
            preds = pickle.load(handle)
    except (
        pickle.UnpicklingError,
        EOFError,
        AttributeError,
        ImportError,
        IndexError,
        ValueError,
        OSError,
    ) as error:
        raise RuntimeError(
            f"CoreFinder output is not a readable pickle: {path} ({error})"
        ) from error

    problems: list[str] = []
    if not isinstance(preds, dict):
        problems.append(f"expected a dict, got {type(preds).__name__}")
    else:
        product = preds.get("product")
        functions = preds.get("gene_function")
        names = preds.get("gene_name")
        if product not in COREFINDER_PRODUCTS:
            problems.append(
                f"product {product!r} is not one of the upstream labels {COREFINDER_PRODUCTS}"
            )
        if not isinstance(functions, list) or not isinstance(names, list):
            problems.append("gene_function and gene_name must both be lists")
        else:
            if len(functions) != len(names):
                problems.append(
                    f"{len(functions)} gene_function label(s) for {len(names)} gene_name(s)"
                )
            if expected_genes is not None and len(names) != expected_genes:
                problems.append(
                    f"{len(names)} gene_name(s) for the {expected_genes} CDS of the input"
                )
            unknown = sorted({str(f) for f in functions if f not in COREFINDER_GENE_LABELS})
            if unknown:
                problems.append(
                    f"gene_function label(s) outside the upstream vocabulary: {', '.join(unknown)}"
                )
    if problems:
        raise RuntimeError(
            f"CoreFinder output {path} does not match the upstream contract: "
            + "; ".join(problems)
            + ". The upstream code or checkpoint differs from the pinned versions."
        )
    return preds


def is_corefinder_complete(output_path: Path, sample_name: str | None = None) -> bool:
    """Check whether CoreFinder completed and produced manifest and summary outputs.

    This says only that a run finished, not what it read: whether it can be reused is
    :func:`reusable_corefinder_run`'s question.
    """
    out = Path(output_path)
    if not out.is_dir():
        return False
    if not (out / "manifest.tsv").is_file():
        return False
    if sample_name:
        return (out / f"{sample_name}_corefinder_summary.tsv").is_file()
    return len(list(out.glob("*_corefinder_summary.tsv"))) > 0


def corefinder_summary_paths(output_dir: Path, sample_name: str) -> tuple[Path, Path]:
    """The ``<sample>_corefinder_summary.tsv`` / ``.json`` files of a run in ``output_dir``."""
    out = Path(output_dir)
    return out / f"{sample_name}_corefinder_summary.tsv", out / f"{sample_name}_corefinder_summary.json"


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def corefinder_run_record(inputs: list[Path], assets: CoreFinderAssets) -> dict[str, Any]:
    """What a CoreFinder run is made from: the ``run`` record of its summary JSON (T105).

    ``inputs`` are the GenBank files BGC-Finder reads, in the order it reads them
    (:func:`find_corefinder_inputs`); each is recorded by name (the region name of the summary
    derives from it) and SHA-256. :data:`COREFINDER_REUSE_FIELDS` are the fields two runs must
    share for one's annotations to stand for the other's.
    """
    managed_model = assets.model_dir == corefinder_assets_dir() / "model"
    return {
        "method": corefinder_method_label(assets.script.parent),
        "model_revision": COREFINDER_MODEL_REVISION if managed_model else None,
        "model_dir": str(assets.model_dir / "corefinder_model"),
        "esm_revision": ESM_REVISION,
        "max_cds_per_input": MAX_CDS_PER_INPUT,
        "inputs": [{"genbank": Path(p).name, "sha256": _sha256_file(Path(p))} for p in inputs],
    }


def _inputs_difference(recorded: Any, current: list[dict[str, str]]) -> str:
    """``inputs`` of a record that differs: how many of the files it read are the ones read now."""
    if not isinstance(recorded, list):
        return "inputs"
    now = {(item["genbank"], item["sha256"]) for item in current}
    same = sum(
        1 for item in recorded if isinstance(item, dict) and (item.get("genbank"), item.get("sha256")) in now
    )
    return (
        f"inputs (it read {len(recorded)} GenBank file(s), {same} of them identical to the "
        f"{len(current)} read here)"
    )


def reusable_corefinder_run(
    output_dir: Path, sample_name: str, record: dict[str, Any]
) -> tuple[dict[str, Any] | None, str]:
    """The summary of the run in ``output_dir`` when it records the same run as ``record`` (T105).

    Returns ``(summary, "")`` when the run is complete (:func:`is_corefinder_complete`) and every
    :data:`COREFINDER_REUSE_FIELDS` value of its summary's ``run`` record equals the one in
    ``record``, else ``(None, reason)``. A summary written before T105 records no run and is
    never reused. Nothing is written.
    """
    if not is_corefinder_complete(output_dir, sample_name):
        return None, "it holds no completed run"
    _tsv, summary_json = corefinder_summary_paths(output_dir, sample_name)
    try:
        summary = json.loads(summary_json.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, f"its summary cannot be read ({exc})"
    recorded = summary.get("run") if isinstance(summary, dict) else None
    if not isinstance(recorded, dict):
        return None, "it records no run (written before T105)"
    differing = [
        _inputs_difference(recorded.get(name), record["inputs"]) if name == "inputs" else name
        for name in COREFINDER_REUSE_FIELDS
        if recorded.get(name) != record.get(name)
    ]
    if differing:
        return None, "its run differs in " + ", ".join(differing)
    if not isinstance(summary.get("regions"), dict):
        return None, "it holds no regions"
    return summary, ""


def corefinder_annotation_problem(output_dir: Path, sample_name: str, sample_dir: Path) -> str | None:
    """Why the run in ``output_dir`` is not the CoreFinder annotation of ``sample_dir`` now, or ``None``.

    ``output_dir`` is ``<sample_dir>/corefinder/``, the ``corefinder_annotation`` rule's output. The
    rule annotates the antiSMASH regions of ``<sample_dir>/antismash/`` (:func:`find_corefinder_inputs`),
    and its summary records the name and SHA-256 of every GenBank file it read (``run.inputs``, T105).
    Consolidation reads that summary as gene roles only when those are the files
    ``<sample_dir>/antismash/`` holds now (T108); a run made from other files, one whose inputs can no
    longer be found, or a summary that records no run (written before T105) is a stale file, not
    the current annotation. Nothing is written and no CoreFinder asset is needed.
    """
    if not is_corefinder_complete(output_dir, sample_name):
        return "it holds no completed run"
    _tsv, summary_json = corefinder_summary_paths(output_dir, sample_name)
    try:
        summary = json.loads(summary_json.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return f"its summary cannot be read ({exc})"
    recorded = summary.get("run") if isinstance(summary, dict) else None
    if not isinstance(recorded, dict):
        return "it records no run (written before T105)"
    try:
        current = find_corefinder_inputs(sample_dir, antismash_dir=ResultsLayout(sample_dir).tool_dir("bgc_mining", "antismash"))
    except (FileNotFoundError, ValueError) as exc:
        return f"the GenBank files it read cannot be found now ({exc})"
    now = [{"genbank": path.name, "sha256": _sha256_file(path)} for path in current]
    if recorded.get("inputs") != now:
        return "its run differs in " + _inputs_difference(recorded.get("inputs"), now)
    return None


def annotate_with_corefinder(
    input_path: str | Path,
    output_dir: str | Path = "results",
    corefinder_script: str | Path | None = None,
    model_dir: str | Path | None = None,
    reporter: PipelineReporter | None = None,
    log_file: Path | None = None,
    tool_idx: int = 1,
    total_tools: int = 1,
    timeout_min: float | None = None,
    time_limit: TimeLimit | None = None,
    reuse_completed: bool = True,
    threads: int | None = None,
    inputs: Sequence[Path] | None = None,
    **kwargs: Any,
) -> Path:
    """Run CoreFinder annotation for every selected antiSMASH region or genome GenBank.

    ``timeout_min`` (``--timeout-min``; default ``TOOL_TIMEOUTS_MIN["corefinder"]``) bounds all
    the CoreFinder runs of the call together (T88); ``time_limit`` is a budget already running
    (consolidation's), used instead. ``threads`` is the job's CPU allocation (``None``: every
    available CPU, T100): CoreFinder's torch/OpenMP thread pools run with that many threads, in
    the driver's environment before torch loads. Predictions do not depend on it.

    Generates manifest.tsv, <sample>_corefinder_summary.tsv, and
    <sample>_corefinder_summary.json alongside upstream pickle outputs. The summary JSON
    records the provenance (``method: upstream:bgc-finder@<commit>``, model and ESM-2
    revisions) that consolidation copies into the CoreFinder ``ToolEvidence``, and the ``run``
    record (:func:`corefinder_run_record`) of what it read.

    With ``reuse_completed`` (the default) a completed run already in the output directory is
    reused when its ``run`` record equals this one (:func:`reusable_corefinder_run`); otherwise
    the reason is reported and CoreFinder runs again. The assets are verified first either way.
    Consolidation passes ``False`` after deciding on reuse itself.

    ``inputs`` (T614) names the GenBank files to run on, in order, instead of discovering them from ``input_path``: with Gene Prediction consolidation runs CoreFinder over
    the whole sequence (``consolidated/sequences/<record id>.gbk``), and a directory is never searched for antiSMASH regions in its place. Each file is checked as
    any input is (:func:`inspect_corefinder_input`, the 127-CDS cap included).
    """
    output_path = resolve_tool_output_dir(
        input_path, output_dir, "corefinder", sample_name=kwargs.get("sample_name")
    )
    input_p = Path(input_path).expanduser().resolve()
    sample_name = kwargs.get("sample_name") or extract_sample_name(input_p)
    display_name = f"CoreFinder ({sample_name})" if sample_name else "CoreFinder"

    own_tool_lifecycle = False
    if log_file is None and reporter is not None:
        log_file = reporter.start_tool(BGC_MINING, tool_idx, total_tools, display_name)
        own_tool_lifecycle = True

    assets = locate_corefinder_assets(corefinder_script, model_dir)
    script = assets.script
    antismash_candidate = ResultsLayout(sample_root_of(output_path)).tool_dir("bgc_mining", "antismash")
    explicit_inputs = inputs is not None
    inputs = (
        [Path(item).expanduser().resolve() for item in inputs]
        if inputs is not None
        else find_corefinder_inputs(
            input_path,
            antismash_dir=kwargs.get("antismash_dir", antismash_candidate),
        )
    )
    run_record = corefinder_run_record(inputs, assets)

    if reuse_completed and is_corefinder_complete(output_path, sample_name):
        earlier, why = reusable_corefinder_run(output_path, sample_name, run_record)
        if earlier is not None:
            if reporter and log_file:
                reporter.progress(
                    f"Reused completed CoreFinder output: {output_path} (same {len(inputs)} GenBank "
                    "file(s), BGC-Finder commit, classifier and ESM-2 revisions)",
                    log_file=log_file,
                )
                if own_tool_lifecycle:
                    reporter.complete_tool(
                        BGC_MINING,
                        tool_idx,
                        total_tools,
                        display_name,
                        details=str(output_path),
                    )
            return output_path / "manifest.tsv"
        message = f"Not reusing the CoreFinder run in {output_path}: {why}; CoreFinder runs again."
        if reporter:
            reporter.warning(message, log_file=log_file)
        else:
            logger.warning(message)

    cds_counts = {source: inspect_corefinder_input(source) for source in inputs}
    output_path.mkdir(parents=True, exist_ok=True)
    source_commit = corefinder_source_commit(script.parent)
    method = run_record["method"]
    managed_model = run_record["model_revision"] is not None

    if reporter and log_file:
        reporter.progress(
            f"Model: {assets.model_dir / 'corefinder_model'} | ESM-2: {ESM_REPOSITORY}@{ESM_REVISION[:12]} "
            f"| Input clusters: {len(inputs)} GenBank file(s)",
            log_file=log_file,
        )
        if source_commit is None:
            reporter.warning(
                f"BGC-Finder checkout {script.parent} has no readable .git; provenance recorded as {method}",
                log_file=log_file,
            )

    rows: list[tuple[str, str]] = []
    staged_dir = output_path / ".staged_inputs"
    python = corefinder_python()
    env_bin = env_bin_dir(COREFINDER_ENV_VAR)
    limit = time_limit or TimeLimit.start("corefinder", timeout_min, tool=display_name)
    for source in inputs:
        target_source = source
        # Upstream BGC-Finder annotate.py only recognizes .gb/.gbk; stage if other GenBank format
        if source.suffix.lower() not in (".gb", ".gbk"):
            staged_dir.mkdir(parents=True, exist_ok=True)
            target_source = staged_dir / f"{source.stem}.gbk"
            if not target_source.exists():
                try:
                    target_source.symlink_to(source)
                except OSError:
                    shutil.copyfile(source, target_source)

        command = [
            str(python),
            "-m",
            "funsuite_bgc_np.corefinder_driver",
            str(script.parent),
            "annotate",
            "-i",
            str(target_source),
            "-o",
            str(output_path),
            "-m",
            str(assets.model_dir),
            # Upstream parser requires these pipeline arguments even in annotate mode
            "-p",
            str(output_path),
            "-of",
            str(target_source),
            "-gf",
            str(output_path),
        ]
        # From another environment, the CoreFinder env's bin/ leads PATH and none of this
        # environment's PYTHONPATH reaches its interpreter; inside it, everything is inherited.
        environment = tool_subprocess_env(env_bin) if env_bin is not None else os.environ.copy()
        # The prefetched cache is the only source of the ESM-2 weights: never download.
        environment["HF_HOME"] = str(esm_cache_home(assets.assets))
        environment["HF_HUB_OFFLINE"] = "1"
        environment["TRANSFORMERS_OFFLINE"] = "1"
        environment.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
        environment = thread_environment(threads, base=environment)
        if reporter and log_file:
            reporter.run_command(
                command, log_file=log_file, cwd=script.parent, env=environment, limit=limit
            )
        else:
            run_process(command, check=True, cwd=script.parent, env=environment, limit=limit)

        output_file = output_path / f"{target_source.name}_annotations.pkl"
        read_corefinder_predictions(output_file, expected_genes=cds_counts[source])
        rows.append((str(source), str(output_file)))

    # Export standardized TSV and JSON summaries for downstream aggregation
    summary_tsv, summary_json = corefinder_summary_paths(output_path, sample_name)
    tsv_rows: list[list[str]] = []
    json_data: dict[str, Any] = {
        "sample": sample_name,
        "tool": "BGC-Finder (CoreFinder)",
        "method": method,
        "source_repository": COREFINDER_REPOSITORY,
        "source_commit": source_commit,
        "model_repository": COREFINDER_MODEL_REPOSITORY if managed_model else None,
        "model_revision": COREFINDER_MODEL_REVISION if managed_model else None,
        "model_dir": str(assets.model_dir / "corefinder_model"),
        "esm_repository": ESM_REPOSITORY,
        "esm_revision": ESM_REVISION,
        "max_cds_per_input": MAX_CDS_PER_INPUT,
        "run": run_record,
        "regions": {},
    }

    total_core = 0
    total_tailoring = 0
    for source_path_str, pkl_path_str in rows:
        preds = read_corefinder_predictions(pkl_path_str)

        region_name = Path(source_path_str).stem.replace(".region", "_region")
        product = str(preds["product"])
        gene_functions = preds["gene_function"]
        gene_names = preds["gene_name"]

        region_entry: dict[str, Any] = {
            "source_genbank": source_path_str,
            "product": product,
            "cds_count": len(gene_names),
            "core_genes": [],
            "tailoring_genes": [],
            "regulatory_genes": [],
            "transport_genes": [],
            "other_genes": [],
            "genes": [],
        }

        for locus_tag, func in zip(gene_names, gene_functions, strict=True):
            func = str(func)
            is_core = func == "biosynthetic"
            is_tailoring = func == "biosynthetic-additional"
            if is_core:
                region_entry["core_genes"].append(locus_tag)
                total_core += 1
            elif is_tailoring:
                region_entry["tailoring_genes"].append(locus_tag)
                total_tailoring += 1
            elif func == "regulatory":
                region_entry["regulatory_genes"].append(locus_tag)
            elif func == "transport":
                region_entry["transport_genes"].append(locus_tag)
            else:
                region_entry["other_genes"].append(locus_tag)

            gene_info = {
                "locus_tag": locus_tag,
                "gene_function": func,
                "is_core": is_core,
                "is_tailoring": is_tailoring,
            }
            region_entry["genes"].append(gene_info)
            tsv_rows.append([
                sample_name,
                region_name,
                product,
                locus_tag,
                func,
                str(is_core),
                str(is_tailoring),
            ])

        json_data["regions"][region_name] = region_entry

    with summary_tsv.open("w", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t")
        writer.writerow([
            "sample",
            "region",
            "product",
            "locus_tag",
            "gene_function",
            "is_core",
            "is_tailoring",
        ])
        writer.writerows(tsv_rows)

    with summary_json.open("w") as handle:
        json.dump(json_data, handle, indent=2)

    if reporter and log_file:
        reporter.progress(
            f"CoreFinder: annotated {len(rows)} {'sequence' if explicit_inputs else 'BGC cluster'}(s) "
            f"({total_core} core enzyme(s), {total_tailoring} tailoring enzyme(s)); method {method}",
            log_file=log_file,
        )
        if own_tool_lifecycle:
            reporter.complete_tool(
                BGC_MINING, tool_idx, total_tools, display_name, details=str(output_path)
            )

    manifest = output_path / "manifest.tsv"
    with manifest.open("w", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t")
        writer.writerow(("input_genbank", "annotation_pickle"))
        writer.writerows(rows)
    return manifest


class CoreFinderTool(BaseTool):
    """CoreFinder / BGC-Finder BGC identification and annotation tool."""

    name = "corefinder"
    step = BGC_MINING
    step_name = "BGC Identification"
    description = (
        "BGC-Finder / CoreFinder: context-aware deep learning framework leveraging ESM2 and RoBERTa "
        "for core biosynthetic and tailoring gene identification and BGC product typing"
    )

    def check_dependencies(self) -> bool:
        verify_corefinder_dependencies()
        locate_corefinder_assets()
        return True

    def bootstrap(self, reporter: PipelineReporter | None = None) -> tuple[Path, Path]:
        return bootstrap_corefinder(reporter=reporter)

    def prepare(self, reporter: PipelineReporter | None = None) -> None:
        prepare_corefinder(reporter=reporter)

    # discover_bgcs never runs this tool (CoreFinder runs inside the consolidation, whose
    # corefinder_script / model_dir options it forwards there), so these count only here.
    # annotate_with_corefinder reads ``sample_name`` and ``antismash_dir`` from its **kwargs.
    run_options = keyword_options(annotate_with_corefinder) | {"sample_name", "antismash_dir"}

    def run(
        self,
        input_path: str | Path,
        output_dir: str | Path = "results",
        reporter: PipelineReporter | None = None,
        log_file: Path | None = None,
        tool_idx: int = 1,
        total_tools: int = 1,
        **kwargs: Any,
    ) -> Path:
        kwargs_copy = own_options(kwargs, self.run_options)
        # ``discover_bgcs`` passes its CPU count as ``cpus``; annotate_with_corefinder's own name is ``threads``.
        kwargs_copy.setdefault("threads", kwargs.get("cpus"))
        corefinder_script = kwargs_copy.pop("corefinder_script", None)
        model_dir = kwargs_copy.pop("model_dir", None)

        manifest = annotate_with_corefinder(
            input_path,
            output_dir=output_dir,
            corefinder_script=corefinder_script,
            model_dir=model_dir,
            reporter=reporter,
            log_file=log_file,
            tool_idx=tool_idx,
            total_tools=total_tools,
            **kwargs_copy,
        )
        return manifest.parent

    def is_complete(self, result_dir: str | Path) -> bool:
        return is_corefinder_complete(Path(result_dir))


registry.register(CoreFinderTool())
