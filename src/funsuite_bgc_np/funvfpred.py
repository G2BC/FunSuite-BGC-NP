"""FunVFPred wrapper: the installation, the pre-flight and the driver launcher of BGC Annotate's animal-track virulence classifier (T683, board decision 79).

FunVFPred (Kaur & Acharya, "FunVFPred: Predicting fungal virulence factors using a unified representation learning model", *iScience* 29(9):117217,
2026, doi:10.1016/j.isci.2026.117217; https://github.com/ekjotkaurm/FunVFPred, code MIT) is a random forest of 100 trees on the amino-acid composition, a
dipeptide deviation and the UniRep embedding (TAPE's ``babbler-1900``) of a protein, trained on 616 virulence factors of eight *Candida* species (Saccharomycotina,
from DFVF, Victors and PHI-base) against 57,841 putatively non-virulent proteins of the same species, balanced 1:1. It is the only predictor with human-pathogen
training material that FunSuite wraps, and it is still one step removed from the organisms it is asked about: the clade it was trained on is not the one it is applied
to (Pezizomycotina), and its one test outside Candida is on *Aspergillus fumigatus* (accuracy 0.625 to 0.6875, MCC 0.38 to 0.48 on 73 + 73 proteins, Table 5 of the paper).
The annotator that uses it is :mod:`funsuite_bgc_np.bgc_annotate.funvfpred` (``funvfpred``, host-gated to ``host_context`` animal or both, E5 until T688 measures it);
this module is what it and ``funsuite setup`` share.

**Nothing of upstream is modified, vendored or re-implemented.** The repository publishes no release, no tag and no weights. ``funsuite setup --tools funvfpred``
(:func:`bootstrap_funvfpred`) downloads, each file pinned by size and sha256 in ``resources/funvfpred/funvfpred_files.tsv``: upstream's ``predict_virulence.py`` and
``LICENSE`` at commit :data:`FUNVFPRED_COMMIT` of the code repository (its head on 2025-06-12; there is no later commit); the trained forest ``rf_model.joblib``, which
the authors publish in their separate ``FunVFPred-GUI`` repository (commit :data:`FUNVFPRED_GUI_COMMIT`; its Streamlit app loads exactly this file, with scikit-learn
1.6.1, which the pickle records); and the two files of the UniRep model that TAPE (``tape-proteins`` 0.5) downloads at run time from ``s3.amazonaws.com/songlabdata``
(:data:`UNIREP_FILES`): a download that setup does instead, so that **nothing is fetched at run time**. They go into ``third_party/funvfpred``
(``FUNSUITE_FUNVFPRED_DIR``). :class:`FunvfpredDriver` runs :mod:`funsuite_bgc_np.funvfpred_driver` in the helper environment ``funsuite-funvfpred``
(``workflow/envs/funvfpred.yaml``: python 3.12, PyTorch 2.7.0 CPU, scikit-learn 1.6.1, numpy 2.0.2, the versions of the authors' Docker image but for python, and
``tape-proteins`` installed hash-checked by ``funvfpred.post-deploy.sh``; reached through ``FUNSUITE_FUNVFPRED_ENV``): JSON in, JSON out, upstream's own feature
functions and ``joblib.load`` of the forest. :func:`check_funvfpred_health` is the pre-flight every execution path runs first: it verifies and downloads nothing.

**The forest a run uses (T715, board decision 81).** The authors' file has no licence of its own, so a run does **not** use it: ``funsuite setup --tools funvfpred`` also
downloads, from the MIT repository at the same commit, the feature matrix the forest was trained on, the authors' split of it and their training script
(``resources/funvfpred/funvfpred_files.tsv``, ``training/``), and **retrains the forest** in the helper environment (:func:`retrain_forest`, run by
:mod:`funsuite_bgc_np.funvfpred_train`): scikit-learn's ``RandomForestClassifier`` with the hyper-parameters read from the pinned script, fitted on the rows of the
authors' training split in the authors' order. It is installed beside the authors' file as ``model/rf_model_retrained.joblib``, and the manifest records its sha256 and
size, the sha256 of every input, the parameters as read, the software versions, the check that a second build gives the same probabilities, and how the two forests
agree on the proteins the authors held out of training. A row and the annotator's summary name the forest that answered (``model_kind`` ``retrained`` or ``authors``,
its sha256 and its licence); the forest is in the cache key. :data:`PAPER_TABLE_2` is the paper's headline for the authors' file, which the setup record repeats beside
both forests' own figures. The authors' file stays installed and pinned (``funsuite funvfpred --model authors`` answers with it) and is never redistributed.

**Licence of what is installed.** The code is MIT ("Copyright (c) 2024 ekjotkaurm", ``code/LICENSE``), and so is the feature matrix with its split and script: the retrained
forest is FunSuite's own artefact, built from MIT-licensed files with MIT-licensed code by scikit-learn (BSD-3-Clause), and is labelled
``funsuite-heuristic:funvfpred-retrain``. The authors' forest is published in their ``FunVFPred-GUI`` repository, which states **no licence**; it was trained by the same
authors (that repository's README credits "Model development and core script creation" to Ekjot Kaur) with the MIT repository's training script on its data, and is
downloaded for each user at setup, never redistributed. The UniRep files are the converted weights that TAPE (BSD-3-Clause, "Data, weights, and code for running the TAPE
benchmark") hosts; they carry no licence file of their own and the original UniRep repository declares none. FunSuite's licence gives no right on the authors' file and the UniRep files, which the
user uses under whatever terms their authors state (``docs/third_party_licenses.md``, ``NOTICE``); setup prints the notice before it downloads.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import logging
import os
import subprocess
import sys
import tempfile
import urllib.request
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Any

from .consolidation.models import heuristic_method, upstream_method
from .defaults import TOOL_DEFAULTS, resolve_cpus, thread_environment
from .funvfpred_driver import PROTOCOL_VERSION
from .funvfpred_train import PAPER_TABLE_2, RETRAIN_METHOD, TRAIN_PROTOCOL_VERSION
from .reporting import TimeLimit, guard_process, run_process
from .tool_assets import asset_dir_variable, asset_root_hint, tool_asset_root
from .tool_envs import (
    distribution_version,
    module_status,
    tool_subprocess_env,
    unmet_requirements,
    unset_variable_note,
)

logger = logging.getLogger("funsuite.funvfpred")

# ---------------------------------------------------------------------------------------------
# Upstream pins (verified against the GitHub API and the downloaded files on 2026-11-05)
# ---------------------------------------------------------------------------------------------

#: The ``funsuite setup`` tool and the pre-flight's name, the tool name rows carry and the name in the provenance label.
TOOL = "funvfpred"
FUNVFPRED_TOOL = "FunVFPred"
FUNVFPRED_METHOD_TOOL = "funvfpred"
#: The code repository (MIT) and the commit every code file is pinned to: its head on 2025-06-12 ("Update predict_virulence.py"); the repository has no tag or release,
#: so the abbreviated commit is the version a row records.
FUNVFPRED_REPO_URL = "https://github.com/ekjotkaurm/FunVFPred"
FUNVFPRED_COMMIT = "1909ded170096a599b9edcbcb90853fbbb0f5e5a"
FUNVFPRED_VERSION = FUNVFPRED_COMMIT[:7]
#: The authors' GUI repository, the only place the trained forest is published (its head on 2025-06-17: "Add files via upload"), and the path of the file in it.
FUNVFPRED_GUI_REPO_URL = "https://github.com/ekjotkaurm/FunVFPred-GUI"
FUNVFPRED_GUI_COMMIT = "c3baf5d739553ba7089ce8e769816482dd20cb8c"
FUNVFPRED_PAPER_DOI = "10.1016/j.isci.2026.117217"
FUNVFPRED_PAPER = "Kaur & Acharya, iScience 29(9):117217, 2026"
#: The model a row names: the forest, and the embedding it was trained on.
MODEL_NAME = "FunVFPred random forest (AAC + DDE + UniRep babbler-1900)"
#: What the paper states of the training, for the rows and the docs (verified in the article's text on 2026-11-05).
TRAINING_CLADE = "Saccharomycotina"
TRAINING_SPECIES = (
    "Candida albicans",
    "Candida glabrata",
    "Candida tropicalis",
    "Candida parapsilosis",
    "Candida dubliniensis",
    "Candida orthopsilosis",
    "Candida metapsilosis",
    "Pichia kudriavzevii",
)
TRAINING_SOURCES = ("DFVF", "Victors", "PHI-base")
TRAINING_POSITIVES = 616
TRAINING_NEGATIVES = 57_841
EVALUATED_ON = "Aspergillus fumigatus"
#: The paper's own evaluation on A. fumigatus (Table 5, random forest, AAC + DDE + UniRep): 73 virulent and 73 non-virulent proteins, balanced by undersampling.
PAPER_EVALUATION: dict[str, Any] = {
    "species": EVALUATED_ON,
    "virulent": 73,
    "non_virulent": 73,
    "accuracy": 0.6250,
    "mcc": 0.3779,
    "auc_roc": 0.8125,
    "source": "Table 5 of the paper (AAC + DDE + UniRep random forest)",
}

FUNVFPRED_ENV_VAR = "FUNSUITE_FUNVFPRED_ENV"
FUNVFPRED_DIR_VAR = asset_dir_variable(TOOL)
FUNVFPRED_ENV_FILE = "workflow/envs/funvfpred.yaml"
FUNVFPRED_ENV_NAME = "funsuite-funvfpred"
FUNVFPRED_MANIFEST = "funsuite_funvfpred_manifest.json"
#: The directory of a sample's results ``funsuite funvfpred`` writes (``<sample>/funvfpred/``).
SAMPLE_DIR = "funvfpred"

#: The files table (package data, ``resources/funvfpred/funvfpred_files.tsv``): path under the asset root, size, sha256 and URL of each pinned file.
CODE_DIR = "code"
UPSTREAM_SCRIPT = f"{CODE_DIR}/predict_virulence.py"
CODE_LICENCE = f"{CODE_DIR}/LICENSE"
MODEL_FILE = "model/rf_model.joblib"
UNIREP_CONFIG = "unirep/unirep-base-config.json"
UNIREP_WEIGHTS = "unirep/unirep-base-pytorch_model.bin"
#: The two UniRep files TAPE would download (``tape.models.modeling_unirep.UNIREP_PRETRAINED_*_ARCHIVE_MAP``), as paths of the table.
UNIREP_FILES: tuple[str, ...] = (UNIREP_CONFIG, UNIREP_WEIGHTS)
#: The files whose bytes are executed or unpickled (python code and a joblib pickle): their sha256 is checked by EVERY pre-flight, not only by setup. The 73 MB UniRep
#: weights are read by ``torch.load`` (``weights_only`` since torch 2.6), so only their size is checked at run time.
EXECUTED_FILES: tuple[str, ...] = (UPSTREAM_SCRIPT, MODEL_FILE)

#: The forests (T715, board decision 81). ``retrained`` is FunSuite's own training from the repository's MIT-licensed feature matrix (``funvfpred_train.py``), the one a run uses;
#: ``authors`` is the file the authors publish in FunVFPred-GUI (:data:`MODEL_FILE`, no licence stated), kept installed and pinned. The kind is a constant of the code
#: (``TOOL_DEFAULTS["funvfpred"]["model"]``: no option on a pipeline path, so every run of one FunSuite release answers with the same forest); the standalone command can ask
#: for the other.
MODEL_RETRAINED = "retrained"
MODEL_AUTHORS = "authors"
MODEL_KINDS: tuple[str, ...] = (MODEL_RETRAINED, MODEL_AUTHORS)
RETRAINED_MODEL_FILE = "model/rf_model_retrained.joblib"
#: The licence a row records for each forest (short), and the sentence that says why.
MODEL_LICENCES: dict[str, str] = {MODEL_RETRAINED: "MIT", MODEL_AUTHORS: "no licence stated"}
MODEL_SOURCES: dict[str, str] = {
    MODEL_RETRAINED: (
        "retrained by FunSuite (funsuite-heuristic:funvfpred-retrain) with scikit-learn from the MIT-licensed feature matrix, split and training script of the FunVFPred "
        "repository; the licence is that of the files it was built from"
    ),
    MODEL_AUTHORS: "the rf_model.joblib the authors publish in FunVFPred-GUI, which states no licence",
}
#: The files of the repository's training material that setup pins (``resources/funvfpred/funvfpred_files.tsv``, ``training/``): the feature matrix of the 1,232 proteins the forest
#: was trained and evaluated on, the authors' split of it (the proteins and labels of each part, in the authors' order), the training script (read, never run) and the sequences.
TRAINING_DIR = "training"
TRAINING_SCRIPT = f"{TRAINING_DIR}/Classifier/RF_AAC_DDE_UNIREP.py"
TRAINING_MATRIX = f"{TRAINING_DIR}/FILES/merged_AAC_DDE_UNIREP.csv.gz"
TRAINING_SPLITS: dict[str, str] = {
    "train": f"{TRAINING_DIR}/FILES/train_AAC.csv.gz",
    "test": f"{TRAINING_DIR}/FILES/test_AAC.csv.gz",
    "validation": f"{TRAINING_DIR}/FILES/validation_AAC.csv.gz",
}
TRAINING_FASTA = f"{TRAINING_DIR}/DATA/input.fasta"
TRAINING_LABELS = f"{TRAINING_DIR}/DATA/labels.csv"
#: The one limit of the retraining at setup (about 3 seconds on a laptop; the limit only stops a hung process).
RETRAIN_LIMIT_S = 900

#: The packages the helper environment must provide (``{distribution: module}``) and their pinned versions (``workflow/envs/funvfpred.yaml``; a test keeps the two equal).
FUNVFPRED_PACKAGES: dict[str, str] = {
    "torch": "torch",
    "numpy": "numpy",
    "scikit-learn": "sklearn",
    "joblib": "joblib",
    "pandas": "pandas",
    "biopython": "Bio",
    "tape-proteins": "tape",
}
FUNVFPRED_PINNED_VERSIONS: dict[str, str] = {
    "torch": "2.7.0",
    "numpy": "2.0.2",
    "scikit-learn": "1.6.1",
    "joblib": "1.5.1",
    "pandas": "2.2.3",
    "biopython": "1.85",
    "tape-proteins": "0.5",
}

#: The files run by path in the helper environment (they import nothing of this package): the batch driver of a run, and the trainer of ``funsuite setup``.
FUNVFPRED_DRIVER_SCRIPT = Path(__file__).with_name("funvfpred_driver.py")
FUNVFPRED_DRIVER_NAME = "funvfpred_driver.py"
FUNVFPRED_TRAIN_SCRIPT = Path(__file__).with_name("funvfpred_train.py")
FUNVFPRED_TRAIN_NAME = "funvfpred_train.py"
#: Proteins scored between two progress lines of the driver (each call of upstream's UniRep function loads the embedding model once: about 0.5 s).
PROGRESS_EVERY = 25

HELPER_ENV_HINT = (
    f"'funsuite setup --tools {TOOL}' creates {FUNVFPRED_ENV_FILE} (conda env '{FUNVFPRED_ENV_NAME}') and stores "
    f"{FUNVFPRED_ENV_VAR} in the funsuite environments; otherwise point {FUNVFPRED_ENV_VAR} at that environment's prefix or bin/ "
    "directory; nothing is installed at run time"
)

LICENCE_NOTICE = (
    "FunVFPred's code is MIT-licensed (code/LICENSE), and so are the feature matrix, the split and the training script of its repository: a run uses a forest FunSuite "
    "retrains from them at setup. The forest the authors publish (rf_model.joblib, in their FunVFPred-GUI repository) states no licence and is kept for comparison only; "
    "the UniRep weights are the converted files that TAPE (BSD-3-Clause) hosts and carry no licence file of their own. All are downloaded for you, run only as "
    "FunSuite's own process of the helper environment and never redistributed; FunSuite's licence gives no right on the authors' file and the UniRep weights, which you use under whatever terms "
    "their authors state (docs/third_party_licenses.md)."
)


class FunvfpredError(RuntimeError):
    """FunVFPred could not run, or answered something FunSuite cannot read."""


class FunvfpredDriverError(FunvfpredError):
    """The driver process failed as a whole: no interpreter, a refusal, a crash, or no answer written."""


def funvfpred_method() -> str:
    """``upstream:funvfpred@1909ded``: the provenance label of a value the authors' own forest gave."""
    return upstream_method(FUNVFPRED_METHOD_TOOL, FUNVFPRED_VERSION)


def retrained_method() -> str:
    """``funsuite-heuristic:funvfpred-retrain``: the provenance label of a value the forest FunSuite retrained gave (the features are upstream's, the forest is FunSuite's)."""
    return heuristic_method(RETRAIN_METHOD.split(":", 1)[1])


def method_of(kind: str) -> str:
    """The ``method`` of a row answered by the forest of ``kind``."""
    return {MODEL_RETRAINED: retrained_method, MODEL_AUTHORS: funvfpred_method}[kind]()


def selected_model_kind() -> str:
    """The forest every run of this release uses (``TOOL_DEFAULTS["funvfpred"]["model"]``, a constant of the code): ``retrained``."""
    kind = TOOL_DEFAULTS["funvfpred"]["model"]
    if kind not in MODEL_KINDS:
        raise FunvfpredError(f"TOOL_DEFAULTS['funvfpred']['model'] is {kind!r}, not one of {', '.join(MODEL_KINDS)}")
    return str(kind)


def model_file(kind: str) -> str:
    """The path under the asset root of the forest of ``kind``."""
    if kind not in MODEL_KINDS:
        raise FunvfpredError(f"unknown FunVFPred forest {kind!r}: one of {', '.join(MODEL_KINDS)}")
    return RETRAINED_MODEL_FILE if kind == MODEL_RETRAINED else MODEL_FILE


@dataclass(frozen=True)
class ModelRecord:
    """The forest that answers (T715): what a row, a chunk's kept answer and the annotator's summary say so that a report can be read years later."""

    kind: str
    path: str
    sha256: str
    size: int
    licence: str
    method: str
    source: str
    provenance: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "path": self.path,
            "sha256": self.sha256,
            "bytes": self.size,
            "licence": self.licence,
            "method": self.method,
            "source": self.source,
            "provenance": self.provenance,
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> ModelRecord:
        try:
            record = cls(
                kind=str(value["kind"]),
                path=str(value["path"]),
                sha256=str(value["sha256"]),
                size=int(value["bytes"]),
                licence=str(value["licence"]),
                method=str(value["method"]),
                source=str(value["source"]),
                provenance=dict(value["provenance"]),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise FunvfpredError(f"a FunVFPred model record is unreadable: {exc}") from exc
        if record.kind not in MODEL_KINDS:
            raise FunvfpredError(f"a FunVFPred model record names the unknown forest {record.kind!r}")
        return record

    def qualifiers(self) -> dict[str, Any]:
        """The qualifiers every row carries."""
        return {"model_kind": self.kind, "model_sha256": self.sha256, "model_licence": self.licence, "model_source": self.source}

    def summary(self) -> dict[str, Any]:
        """The record the annotator's summary carries: the qualifiers, the size, the label of the method and where the forest comes from."""
        return {
            "kind": self.kind,
            "sha256": self.sha256,
            "bytes": self.size,
            "licence": self.licence,
            "method": self.method,
            "source": self.source,
            "provenance": self.provenance,
        }


def read_manifest(root: Path | None = None) -> dict[str, Any]:
    """The manifest ``funsuite setup`` wrote (a :class:`FunvfpredError` naming the setup command when it is missing or unreadable)."""
    root = root or funvfpred_root()
    try:
        manifest = json.loads((root / FUNVFPRED_MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise FunvfpredError(f"FunVFPred is not installed: {root / FUNVFPRED_MANIFEST} is missing or unreadable. Run 'funsuite setup --tools {TOOL}'.") from exc
    if not isinstance(manifest, dict):
        raise FunvfpredError(f"{root / FUNVFPRED_MANIFEST} is not a FunVFPred manifest. Run 'funsuite setup --tools {TOOL}'.")
    return manifest


def model_record(kind: str | None = None, root: Path | None = None) -> ModelRecord:
    """The record of the forest of ``kind`` (default :func:`selected_model_kind`) as installed: the authors' from the pinned files table, the retrained one from the manifest
    setup wrote (its sha256 is what the pre-flight verified the file against)."""
    kind = kind or selected_model_kind()
    path = model_file(kind)
    if kind == MODEL_AUTHORS:
        size, digest, _url = pinned_files()[MODEL_FILE]
        return ModelRecord(
            kind,
            path,
            digest,
            size,
            MODEL_LICENCES[kind],
            method_of(kind),
            MODEL_SOURCES[kind],
            {"repository": FUNVFPRED_GUI_REPO_URL, "commit": FUNVFPRED_GUI_COMMIT, "scikit-learn": "1.6.1 (as the pickle records)"},
        )
    retrained = read_manifest(root).get("retrained")
    if not isinstance(retrained, dict) or not isinstance(retrained.get("model"), dict):
        raise FunvfpredError(f"FunVFPred in {root or funvfpred_root()} was installed before the retrained forest. Run 'funsuite setup --tools {TOOL}'.")
    held = retrained.get("agreement", {}).get("held_out", {})
    validation = retrained.get("metrics", {}).get("retrained", {}).get("validation", {})
    return ModelRecord(
        kind,
        path,
        str(retrained["model"]["sha256"]),
        int(retrained["model"]["bytes"]),
        MODEL_LICENCES[kind],
        method_of(kind),
        MODEL_SOURCES[kind],
        {
            "inputs": {
                "feature_matrix": {"path": TRAINING_MATRIX, "sha256": pinned_files()[TRAINING_MATRIX][1]},
                "training_script": {"path": TRAINING_SCRIPT, "sha256": pinned_files()[TRAINING_SCRIPT][1]},
                "code_commit": FUNVFPRED_COMMIT,
            },
            "parameters": retrained.get("parameters", {}).get("random_forest"),
            "split": retrained.get("split"),
            "software": retrained.get("software"),
            "reproduced": retrained.get("reproducibility"),
            "held_out_agreement_with_authors": {key: held.get(key) for key in ("n", "agree", "rate")},
            "validation": {key: validation.get(key) for key in ("n", "accuracy", "mcc")},
        },
    )


# ---------------------------------------------------------------------------------------------
# The pinned files
# ---------------------------------------------------------------------------------------------


@lru_cache(maxsize=1)
def files_table_text() -> str:
    return (resources.files("funsuite_bgc_np") / "resources" / "funvfpred" / "funvfpred_files.tsv").read_text(encoding="utf-8")


def files_table_sha256() -> str:
    return hashlib.sha256(files_table_text().encode("utf-8")).hexdigest()


@lru_cache(maxsize=1)
def pinned_files() -> dict[str, tuple[int, str, str]]:
    """``{path under the asset root: (size, sha256, url)}`` of the packaged files table."""
    rows = list(csv.DictReader(files_table_text().splitlines(), delimiter="\t"))
    return {row["path"]: (int(row["bytes"]), row["sha256"], row["url"]) for row in rows}


def sha256_of(path: Path, chunk_size: int = 8 * 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _size_ok(path: Path, expected: int) -> bool:
    try:
        return path.is_file() and path.stat().st_size == expected
    except OSError:
        return False


# ---------------------------------------------------------------------------------------------
# Locations
# ---------------------------------------------------------------------------------------------


def funvfpred_root() -> Path:
    """The asset root: ``FUNSUITE_FUNVFPRED_DIR`` or ``third_party/funvfpred`` (:func:`tool_assets.tool_asset_root`)."""
    return tool_asset_root(TOOL)


def code_dir(root: Path | None = None) -> Path:
    """The kept files of upstream's code repository (``predict_virulence.py``, ``LICENSE``)."""
    return (root or funvfpred_root()) / CODE_DIR


def funvfpred_env_python() -> Path | None:
    """Interpreter of the helper environment (``FUNSUITE_FUNVFPRED_ENV``: prefix or ``bin/``), or ``None`` when unset.

    The path is returned even when it does not exist, so the pre-flight reports it as missing.
    """
    raw = os.environ.get(FUNVFPRED_ENV_VAR)
    if not raw:
        return None
    base = Path(raw).expanduser().resolve()
    for candidate in (base / "python", base / "bin" / "python"):
        if candidate.is_file():
            return candidate
    return base / "bin" / "python"


# ---------------------------------------------------------------------------------------------
# Pre-flight (zero downloads)
# ---------------------------------------------------------------------------------------------

FUNVFPRED_ASSET_KEYS: tuple[str, ...] = ("files",)


def _retrained_problems(root: Path, manifest: Mapping[str, Any], hint: str) -> list[str]:
    """Why the retrained forest cannot be trusted (empty: it can): the manifest must record it for the pinned inputs and the pinned scikit-learn, and the pickle that is
    unpickled must be the one setup built (size and sha256, at every call)."""
    record = manifest.get("retrained")
    model = record.get("model") if isinstance(record, dict) else None
    if not isinstance(record, dict) or not isinstance(model, dict) or model.get("path") != RETRAINED_MODEL_FILE:
        return [f"FunVFPred in {root} has no retrained forest recorded (it was installed before FunSuite retrained it). {hint}"]
    problems: list[str] = []
    pinned = pinned_files()
    recorded = record.get("inputs", {})
    for what, name in (("feature matrix", TRAINING_MATRIX), ("training script", TRAINING_SCRIPT)):
        if name in pinned and recorded.get(name) != pinned[name][1]:
            problems.append(f"The retrained FunVFPred forest in {root} was built from another {what} than the pinned one. {hint}")
    if record.get("software", {}).get("scikit-learn") != FUNVFPRED_PINNED_VERSIONS["scikit-learn"]:
        problems.append(
            f"The retrained FunVFPred forest in {root} was fitted with scikit-learn {record.get('software', {}).get('scikit-learn')}, but "
            f"{FUNVFPRED_PINNED_VERSIONS['scikit-learn']} is pinned. {hint}"
        )
    if record.get("reproducibility", {}).get("predictions_identical") is not True:
        problems.append(f"The retrained FunVFPred forest in {root} was not shown to be reproducible. {hint}")
    path = root / RETRAINED_MODEL_FILE
    if not _size_ok(path, int(model.get("bytes", -1))):
        problems.append(f"FunVFPred file missing or changed: {path} (expected {model.get('bytes')} bytes). {hint}")
    elif sha256_of(path) != model.get("sha256"):
        problems.append(f"FunVFPred file {path} does not match the sha256 setup recorded for it ({str(model.get('sha256'))[:12]}...); delete it and run setup again. {hint}")
    return problems


def funvfpred_asset_problems(root: Path | None = None, *, deep: bool = False) -> dict[str, list[str]]:
    """Problems per asset key (:data:`FUNVFPRED_ASSET_KEYS`); every list empty when the assets are ready.

    ``files``: the manifest ``funsuite setup`` wrote (and the files table it was made from, which must be the one this package carries), each of :func:`pinned_files` at its
    size; the sha256 of the files that are executed or unpickled (:data:`EXECUTED_FILES`, 1.3 MB) on every call, and of every file (the 73 MB UniRep weights and the 15 MB of
    training material too) with ``deep``; and the retrained forest (:func:`_retrained_problems`), whose pickle is hashed on every call. Nothing is downloaded.
    """
    root = root or funvfpred_root()
    problems: dict[str, list[str]] = {key: [] for key in FUNVFPRED_ASSET_KEYS}
    hint = f"Run 'funsuite setup --tools {TOOL}' (or 'funsuite bootstrap-{TOOL}') during installation.{asset_root_hint(TOOL)}"
    manifest_path = root / FUNVFPRED_MANIFEST
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        problems["files"].append(f"FunVFPred is not installed: {manifest_path} is missing or unreadable. {hint}")
        return problems
    if manifest.get("commit") != FUNVFPRED_COMMIT or manifest.get("files_table_sha256") != files_table_sha256():
        problems["files"].append(
            f"FunVFPred in {root} was installed from another pin than this FunSuite's (commit {manifest.get('commit')!r}, expected {FUNVFPRED_COMMIT}). {hint}"
        )
        return problems
    for name, (size, digest, _url) in pinned_files().items():
        path = root / name
        if not _size_ok(path, size):
            problems["files"].append(f"FunVFPred file missing or changed: {path} (expected {size} bytes). {hint}")
        elif (deep or name in EXECUTED_FILES) and sha256_of(path) != digest:
            problems["files"].append(f"FunVFPred file {path} does not match the pinned sha256 {digest[:12]}...; delete it and run setup again. {hint}")
    problems["files"].extend(_retrained_problems(root, manifest, hint))
    return problems


def missing_funvfpred_assets(root: Path | None = None, *, deep: bool = False) -> list[str]:
    """Flat list of :func:`funvfpred_asset_problems` messages (empty when the assets are ready)."""
    return [message for messages in funvfpred_asset_problems(root, deep=deep).values() for message in messages]


def funvfpred_deep_problems() -> list[str]:
    """The sha256 comparison of every installed file that ``funsuite setup`` and ``--check-only`` add to what a run checks (reads 74 MB)."""
    return missing_funvfpred_assets(deep=True)


def check_funvfpred_health() -> dict[str, Any]:
    """Health record of the ``funvfpred`` tool id (the ``check_tool_health`` shape).

    ``assets`` covers the five pinned files (size; the sha256 of the executed ones); ``binaries`` the helper environment's interpreter; ``packages`` what that
    interpreter can import, every one at its pinned version (:data:`FUNVFPRED_PINNED_VERSIONS`: the stack the features were compared against the authors'
    shipped matrix with), and the requirements of ``tape-proteins`` (it declares ``boto3``, ``tensorboardX``, ``lmdb`` ...). Nothing is downloaded or installed and
    no model is loaded.
    """
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    problems = funvfpred_asset_problems()
    for key in FUNVFPRED_ASSET_KEYS:
        status["assets"][key] = not problems[key]
        if problems[key]:
            status["ready"] = False
            status["errors"].extend(problems[key])

    python = funvfpred_env_python()
    status["binaries"]["funvfpred_env_python"] = python is not None and python.is_file()
    if python is None or not python.is_file():
        status["ready"] = False
        for dist in FUNVFPRED_PACKAGES:
            status["packages"][dist] = False
        where = f" ({python} does not exist)" if python is not None else ""
        status["errors"].append(f"FunVFPred helper environment not configured{where}: {HELPER_ENV_HINT}.{unset_variable_note(FUNVFPRED_ENV_VAR)}")
        return status

    status["packages"].update(module_status(python, {module: dist for dist, module in FUNVFPRED_PACKAGES.items()}))
    missing = [dist for dist, ok in status["packages"].items() if not ok]
    if missing:
        status["ready"] = False
        status["errors"].append(
            f"Python packages missing from the FunVFPred helper environment {python}: {', '.join(missing)}. They are installed "
            f"when {FUNVFPRED_ENV_FILE} is created; nothing is installed at run time."
        )
        return status
    for dist, wanted in FUNVFPRED_PINNED_VERSIONS.items():
        found = distribution_version(python, dist)
        status.setdefault("versions", {})[dist] = found
        if found != wanted:
            status["ready"] = False
            status["errors"].append(
                f"{dist} {found or '(not installed)'} in the FunVFPred helper environment {python}, but {wanted} is pinned (the stack the features were checked "
                f"against the authors' with). Recreate the environment from {FUNVFPRED_ENV_FILE}; nothing is installed at run time."
            )
    unmet = unmet_requirements(python, "tape-proteins")
    if unmet:
        status["ready"] = False
        status["errors"].append(
            f"The requirements of tape-proteins are not met in {python}: {'; '.join(unmet)}. Recreate the environment from {FUNVFPRED_ENV_FILE}."
        )
    return status


# ---------------------------------------------------------------------------------------------
# Installation (funsuite setup / funsuite bootstrap-funvfpred)
# ---------------------------------------------------------------------------------------------


def _say(message: str, reporter: Any = None) -> None:
    if reporter:
        reporter.initialization(message)
    else:
        print(f"  ➜ {message}")


def _download(url: str, target: Path, size: int, digest: str, reporter: Any = None) -> None:
    """Fetch one pinned file through a ``.part`` file; refuse any size or sha256 but the pinned ones."""
    manual = f"Download {url} (sha256 {digest}) by hand to {target} and rerun 'funsuite setup --tools {TOOL}'."
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    _say(f"Downloading {url} ({size} bytes) -> {target}", reporter)
    hasher = hashlib.sha256()
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "FunSuite-BGC-NP"})
        with urllib.request.urlopen(request, timeout=60) as response, part.open("wb") as out:
            for chunk in iter(lambda: response.read(8 * 1024 * 1024), b""):
                out.write(chunk)
                hasher.update(chunk)
    except OSError as exc:
        part.unlink(missing_ok=True)
        raise RuntimeError(f"Failed to download {url}: {exc}. {manual}") from exc
    problem = None
    if part.stat().st_size != size:
        problem = f"{part.stat().st_size} bytes, not the pinned {size}"
    elif hasher.hexdigest() != digest:
        problem = f"sha256 {hasher.hexdigest()}, not the pinned {digest}"
    if problem:
        part.unlink()
        raise RuntimeError(
            f"The download of {url} has {problem}; it was deleted and nothing was installed. "
            f"Review the pins in src/funsuite_bgc_np/resources/funvfpred/funvfpred_files.tsv. {manual}"
        )
    os.replace(part, target)


def _write_manifest(root: Path, retrained: Mapping[str, Any]) -> None:
    manifest = {
        "tool": FUNVFPRED_TOOL,
        "version": FUNVFPRED_VERSION,
        "commit": FUNVFPRED_COMMIT,
        "repository": FUNVFPRED_REPO_URL,
        "gui_repository": FUNVFPRED_GUI_REPO_URL,
        "gui_commit": FUNVFPRED_GUI_COMMIT,
        "licence": LICENCE_NOTICE,
        "paper": f"doi:{FUNVFPRED_PAPER_DOI}",
        "files_table_sha256": files_table_sha256(),
        "files": {name: {"bytes": size, "sha256": digest, "url": url} for name, (size, digest, url) in pinned_files().items()},
        "retrained": dict(retrained),
    }
    (root / FUNVFPRED_MANIFEST).write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def run_json_script(
    python: Path,
    script: Path,
    request: Mapping[str, Any],
    *,
    name: str,
    what: str,
    limit: TimeLimit,
    env: Mapping[str, str],
    log: logging.Logger,
    on_line: Callable[[str], None] | None = None,
    prefix: str = "funsuite_funvfpred_",
) -> Any:
    """Run ``python -I -B <script> request.json response.json`` (a helper-environment script of this package) in its own session under ``limit`` and return the parsed answer.

    The request and the answer are two files of a temporary directory: the process opens no port and reads no terminal. Its output lines go to ``log`` and ``on_line``. A
    process that exits with a status other than 0 is a :class:`FunvfpredDriverError` with the last lines it printed; so is an answer that is not JSON.
    """
    with tempfile.TemporaryDirectory(prefix=prefix) as tmp:
        scratch = Path(tmp)
        request_path, response_path = scratch / "request.json", scratch / "response.json"
        request_path.write_text(json.dumps(request), encoding="utf-8")
        # -I: isolated mode (this package's directory must not lead sys.path in an environment that has none of its dependencies, and no PYTHON* variable of the
        # caller may change what upstream imports). -B: write no __pycache__ into the environment or the upstream code directory.
        cmd = [str(python), "-I", "-B", str(script), str(request_path), str(response_path)]
        tail: deque[str] = deque(maxlen=15)
        try:
            # A helper script reads its request from a file, never the terminal (T117).
            proc = subprocess.Popen(
                cmd,
                cwd=scratch,
                env=dict(env),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                start_new_session=True,
            )
        except OSError as exc:
            raise FunvfpredDriverError(f"cannot run {python}: {exc}") from exc
        with proc:
            assert proc.stdout is not None
            with guard_process(proc, limit, cmd):
                for line in proc.stdout:
                    line = line.rstrip()
                    if line:
                        tail.append(line)
                        log.info("[%s] %s", name, line)
                        if on_line is not None:
                            on_line(line)
                returncode = proc.wait()
        if returncode != 0:
            raise FunvfpredDriverError(f"{script.name} exited with {returncode} before answering:\n" + "\n".join(tail))
        try:
            return json.loads(response_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise FunvfpredDriverError(f"the {what} wrote no readable answer: {exc}") from exc


def retrain_forest(root: Path | None = None, reporter: Any = None, *, threads: int | None = None, python: str | Path | None = None) -> dict[str, Any]:
    """Retrain the forest from the pinned training material in the helper environment and install it as :data:`RETRAINED_MODEL_FILE` (installation only; a few seconds).

    :mod:`funsuite_bgc_np.funvfpred_train` reads the hyper-parameters from the pinned training script, fits the forest on the authors' training split, rebuilds it with one worker to
    show that the CPUs do not matter, and compares it with the authors' file on the proteins held out of training. The new pickle is checked against the size and sha256 the trainer
    reports and replaces the old one in one step. Returns the trainer's answer (the ``retrained`` record of the manifest, before the inputs are added). A disagreement with the
    authors' forest is recorded and never a failure; a forest that is not reproducible, or any refusal of the trainer, raises :class:`FunvfpredError` and installs nothing.
    """
    root = root or funvfpred_root()
    interpreter = Path(python) if python else funvfpred_env_python()
    if interpreter is None or not interpreter.is_file():
        where = f" ({interpreter} does not exist)" if interpreter is not None else ""
        raise FunvfpredError(f"FunVFPred helper environment not configured{where}: {HELPER_ENV_HINT}.{unset_variable_note(FUNVFPRED_ENV_VAR)}")
    part = root / (RETRAINED_MODEL_FILE + ".part")
    part.parent.mkdir(parents=True, exist_ok=True)
    part.unlink(missing_ok=True)
    request = {
        "version": TRAIN_PROTOCOL_VERSION,
        "matrix": str(root / TRAINING_MATRIX),
        "splits": {split: str(root / path) for split, path in TRAINING_SPLITS.items()},
        "training_script": str(root / TRAINING_SCRIPT),
        "authors_model": str(root / MODEL_FILE),
        "output_model": str(part),
    }
    env = thread_environment(threads, base=tool_subprocess_env(interpreter.parent))
    env.update({"PYTHONUNBUFFERED": "1", "PYTHONDONTWRITEBYTECODE": "1", "LOKY_MAX_CPU_COUNT": str(resolve_cpus(threads))})
    _say("Retraining the FunVFPred forest from the repository's MIT-licensed feature matrix (scikit-learn, parameters read from its training script)...", reporter)
    limit = TimeLimit.fixed(TOOL, RETRAIN_LIMIT_S, f"fixed (funsuite setup --tools {TOOL})")
    try:
        answer = run_json_script(
            interpreter,
            FUNVFPRED_TRAIN_SCRIPT,
            request,
            name=FUNVFPRED_TRAIN_NAME,
            what="FunVFPred trainer",
            limit=limit,
            env=env,
            log=logger,
            on_line=lambda line: _say(line, reporter),
            prefix="funsuite_funvfpred_train_",
        )
        answer = _checked_training_answer(answer, part)
        os.replace(part, root / RETRAINED_MODEL_FILE)
    finally:
        part.unlink(missing_ok=True)
    return answer


def _checked_training_answer(answer: Any, part: Path) -> dict[str, Any]:
    """The trainer's answer in the documented shape, with the pickle it names verified against the file on disk; anything else is an error and installs nothing."""
    if not isinstance(answer, dict) or answer.get("version") != TRAIN_PROTOCOL_VERSION or answer.get("method") != RETRAIN_METHOD:
        raise FunvfpredError(f"the FunVFPred trainer answered an unexpected format: {str(answer)[:200]}")
    model = answer.get("model")
    if not isinstance(model, dict) or not part.is_file() or part.stat().st_size != model.get("bytes") or sha256_of(part) != model.get("sha256"):
        raise FunvfpredError("the retrained FunVFPred forest is not the file the trainer reported (size or sha256); nothing was installed")
    if answer.get("reproducibility", {}).get("predictions_identical") is not True:
        raise FunvfpredError("the retrained FunVFPred forest was not shown to be reproducible; nothing was installed")
    for key in ("parameters", "split", "software", "metrics", "agreement", "structure"):
        if not isinstance(answer.get(key), dict):
            raise FunvfpredError(f"the FunVFPred trainer's answer has no {key!r} record")
    return answer


def _retrained_record(answer: Mapping[str, Any]) -> dict[str, Any]:
    """The ``retrained`` record of the manifest: the trainer's answer, the pinned inputs it was made from (by path and sha256), the licence and where the pickle is."""
    pinned = pinned_files()
    inputs = {name: pinned[name][1] for name in (TRAINING_MATRIX, TRAINING_SCRIPT, *TRAINING_SPLITS.values(), MODEL_FILE)}
    return {
        "method": RETRAIN_METHOD,
        "licence": (
            "MIT: FunSuite's own artefact, fitted by scikit-learn (BSD-3-Clause) on the MIT-licensed feature matrix of the FunVFPred repository with the hyper-parameters of its "
            "MIT-licensed training script; the authors' forest, which states no licence, was not used to make it and is only compared with it"
        ),
        "model": {"path": RETRAINED_MODEL_FILE, **answer["model"]},
        "inputs": inputs,
        "parameters": answer["parameters"],
        "split": answer["split"],
        "software": answer["software"],
        "reproducibility": answer["reproducibility"],
        "metrics": answer["metrics"],
        "agreement": answer["agreement"],
        "structure": answer["structure"],
        "paper_table_2": answer.get("paper_table_2", dict(PAPER_TABLE_2)),
    }


def bootstrap_funvfpred(reporter: Any = None, target_dir: Path | None = None) -> Path:
    """Download FunVFPred's code, the authors' forest, the UniRep files and the training material, and retrain the forest (installation only; 90 MB, a few seconds of CPU).

    Idempotent: a file that is present with its pinned size and sha256 is left alone; a missing, truncated or different one is downloaded again and verified before it replaces
    anything; and when nothing had to be downloaded and the installation passes the deep check, the forest is not retrained. Otherwise the forest is retrained in the helper
    environment (:func:`retrain_forest`; the environment must exist: ``funsuite setup`` creates it before this step) and the manifest, written last, records it. The Python
    packages are **not** installed here: they come from ``workflow/envs/funvfpred.yaml`` (and its post-deploy script) when the helper environment is created. Raises
    ``RuntimeError`` when the result does not pass :func:`missing_funvfpred_assets`.
    """
    root = target_dir or funvfpred_root()
    root.mkdir(parents=True, exist_ok=True)
    _say(f"Bootstrapping FunVFPred {FUNVFPRED_VERSION} (commit {FUNVFPRED_COMMIT[:10]}; the authors' forest from FunVFPred-GUI {FUNVFPRED_GUI_COMMIT[:10]})...", reporter)
    _say(f"LICENCE NOTICE: {LICENCE_NOTICE}", reporter)
    downloaded = 0
    for name, (size, digest, url) in pinned_files().items():
        path = root / name
        if _size_ok(path, size) and sha256_of(path) == digest:
            _say(f"{name} is already present and intact in {root}", reporter)
            continue
        _download(url, path, size, digest, reporter)
        downloaded += 1
    if not downloaded and not missing_funvfpred_assets(root, deep=True):
        _say(f"The retrained forest is already installed and verified in {root}", reporter)
    else:
        answer = retrain_forest(root, reporter)
        _write_manifest(root, _retrained_record(answer))
    remaining = missing_funvfpred_assets(root, deep=True)
    if remaining:
        raise RuntimeError("FunVFPred bootstrap incomplete:\n  - " + "\n  - ".join(remaining))
    held = read_manifest(root)["retrained"]["agreement"]["held_out"]
    _say(
        f"FunVFPred assets ready in {root}: the retrained forest agrees with the authors' on {held['agree']} of {held['n']} held-out proteins. "
        f"Python packages: {HELPER_ENV_HINT}.",
        reporter,
    )
    return root


# ---------------------------------------------------------------------------------------------
# The driver
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class FunvfpredCall:
    """One protein of the driver's answer: upstream's label and the forest's two probabilities (``None``: the protein was skipped, with the reason)."""

    identifier: str
    length: int
    unirep_truncated: bool
    label: str | None
    probability_virulent: float | None
    probability_non_virulent: float | None
    skipped: str | None

    @property
    def virulent(self) -> bool | None:
        """Whether the forest called the protein a virulence factor (``None``: it was not scored)."""
        return None if self.label is None else self.label == "Virulent"


class FunvfpredDriver:
    """Run :mod:`funsuite_bgc_np.funvfpred_driver` in the helper environment: JSON in, JSON out.

    :meth:`predict` starts one process with the helper environment's interpreter (:func:`funvfpred_env_python`: ``FUNSUITE_FUNVFPRED_ENV``) that loads the
    forest and the UniRep model and scores every sequence it is given. It opens no port and reads no terminal: the request and the answer are two files in a
    temporary directory. ``threads`` is the job's allocation (``None``: every available CPU, T100) for torch's pools. ``time_limit`` bounds each process; past it
    the process group is killed and :class:`~funsuite_bgc_np.reporting.ToolTimeoutError` is raised. The driver's output lines go to ``log`` and to ``on_line``.
    ``model`` is the forest that answers (:data:`MODEL_KINDS`; ``None``: :func:`selected_model_kind`, the retrained one).
    """

    def __init__(
        self,
        root: Path | None = None,
        python: str | Path | None = None,
        threads: int | None = None,
        time_limit: TimeLimit | None = None,
        log: logging.Logger | None = None,
        on_line: Callable[[str], None] | None = None,
        model: str | None = None,
    ) -> None:
        self.root = (root or funvfpred_root()).resolve()
        self.python = Path(python) if python else funvfpred_env_python()
        self.threads = threads
        self.time_limit = time_limit
        self.log = log or logger
        self.on_line = on_line
        #: The forest that answers (``retrained`` or ``authors``).
        self.model = model or selected_model_kind()
        model_file(self.model)
        #: How many driver processes this object started (each loads the models once).
        self.runs = 0
        #: What the last answer reported (torch's version, the proteins scored and skipped, the driver's own time).
        self.report: dict[str, Any] = {}

    def environment(self) -> dict[str, str]:
        """Environment of the driver process: the helper env's ``bin/`` first on ``PATH``, none of this environment's ``PYTHONPATH``, the thread pools at the job's allocation."""
        env = tool_subprocess_env(Path(self.python or sys.executable).parent)
        env["PYTHONUNBUFFERED"] = "1"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        return thread_environment(self.threads, base=env)

    def predict(self, sequences: Sequence[tuple[str, str]]) -> list[FunvfpredCall]:
        """One call per sequence, in order. A refusal or a crash of the driver raises :class:`FunvfpredDriverError` with what it printed; a run past its time limit raises
        :class:`~funsuite_bgc_np.reporting.ToolTimeoutError`."""
        if self.python is None or not Path(self.python).is_file():
            raise FunvfpredDriverError(f"FunVFPred helper environment not configured: {HELPER_ENV_HINT}.{unset_variable_note(FUNVFPRED_ENV_VAR)}")
        problems = missing_funvfpred_assets(self.root)
        if problems:
            raise FunvfpredDriverError("FunVFPred is not ready:\n  - " + "\n  - ".join(problems))
        if not sequences:
            return []
        limit = self.time_limit or TimeLimit.start(TOOL, tool="the FunVFPred driver")
        threads = resolve_cpus(self.threads)
        request = {
            "version": PROTOCOL_VERSION,
            "code_dir": str(code_dir(self.root)),
            "model": str(self.root / model_file(self.model)),
            "unirep_config": str(self.root / UNIREP_CONFIG),
            "unirep_weights": str(self.root / UNIREP_WEIGHTS),
            "sequences": [{"id": name, "sequence": sequence} for name, sequence in sequences],
            "threads": threads,
            "progress_every": PROGRESS_EVERY,
        }
        self.log.info(
            "FunVFPred driver: %d sequence(s), the %s forest, with %s on %d thread(s) (the models load once in the process)", len(sequences), self.model, self.python, threads
        )
        self.runs += 1
        answer = run_json_script(
            Path(self.python),
            FUNVFPRED_DRIVER_SCRIPT,
            request,
            name="funvfpred driver",
            what="FunVFPred driver",
            limit=limit,
            env=self.environment(),
            log=self.log,
            on_line=self.on_line,
        )
        return self._calls(answer, [name for name, _ in sequences])

    def _calls(self, answer: Any, names: Sequence[str]) -> list[FunvfpredCall]:
        """The driver's answer in the documented shape; anything else is a driver error."""
        if not isinstance(answer, dict) or answer.get("version") != PROTOCOL_VERSION:
            raise FunvfpredDriverError(
                f"the FunVFPred driver answered format version {answer.get('version') if isinstance(answer, dict) else None!r}, expected {PROTOCOL_VERSION}: {str(answer)[:200]}"
            )
        proteins = answer.get("proteins")
        if not isinstance(proteins, list) or [str(p.get("id")) for p in proteins if isinstance(p, dict)] != list(names):
            raise FunvfpredDriverError(f"the FunVFPred driver answered an unexpected payload: {str(answer)[:200]}")
        calls = [parse_call(p) for p in proteins]
        self.report = {key: answer.get(key) for key in ("torch", "python", "threads", "proteins_scored", "proteins_skipped", "wall_time_s")}
        return calls


def parse_call(entry: dict[str, Any]) -> FunvfpredCall:
    """One protein of the driver's answer as a :class:`FunvfpredCall`; a scored protein must carry a label that agrees with the larger probability, a skipped one a reason."""
    identifier = str(entry["id"])
    skipped = entry.get("skipped")
    label = entry.get("label")
    p1, p0 = entry.get("probability_virulent"), entry.get("probability_non_virulent")
    if skipped is not None:
        if label is not None or p1 is not None or p0 is not None or not str(skipped).strip():
            raise FunvfpredError(f"{identifier}: a skipped protein carries a prediction or no reason: {entry!r}")
        return FunvfpredCall(identifier, int(entry["length"]), bool(entry["unirep_truncated"]), None, None, None, str(skipped))
    if label not in ("Virulent", "Non-Virulent") or not isinstance(p1, (int, float)) or not isinstance(p0, (int, float)):
        raise FunvfpredError(f"{identifier}: an unexpected answer {entry!r}")
    if not (0.0 <= p1 <= 1.0 and 0.0 <= p0 <= 1.0) or abs(p0 + p1 - 1.0) > 1e-6:
        raise FunvfpredError(f"{identifier}: the probabilities {p0}, {p1} are not a distribution")
    if (label == "Virulent") != (p1 > p0):
        raise FunvfpredError(f"{identifier}: the label {label!r} disagrees with the probabilities {p0}, {p1}")
    return FunvfpredCall(identifier, int(entry["length"]), bool(entry["unirep_truncated"]), str(label), float(p1), float(p0), None)


# ---------------------------------------------------------------------------------------------
# The training set, for the overlap that T688's measurement 3 must declare (T715)
# ---------------------------------------------------------------------------------------------

#: Which proteins count as "trained on": ``all`` (the default) is every protein of the authors' set of 1,232 (the 862 the forests were fitted on and the 370 the authors held out
#: for testing and validation, which they also used to choose the model), the careful side for a calibration; ``training`` is the 862 the forests were fitted on.
SCOPE_ALL = "all"
SCOPE_TRAIN = "training"
OVERLAP_SCOPES: tuple[str, ...] = (SCOPE_ALL, SCOPE_TRAIN)
#: The strata of T688's measurement 2 (``tests/benchmark/virulence_calibration.py`` ``overlap_class``), in the words its ``--overlap`` table is read with: ``identical_or_near`` is the
#: only one that drops a protein from the held-out set; a fourth word would be counted as held out, so there is none.
STRATUM_NEAR, STRATUM_HOMOLOGOUS, STRATUM_NONE = "identical_or_near", "homologous", "none"
OVERLAP_STRATA: tuple[str, ...] = (STRATUM_NEAR, STRATUM_HOMOLOGOUS, STRATUM_NONE)
#: The columns DIAMOND is asked for (T688's ``COLUMNS``).
_DIAMOND_COLUMNS = ("qseqid", "sseqid", "pident", "length", "qlen", "slen", "qstart", "qend", "sstart", "send", "evalue", "bitscore", "qcovhsp", "scovhsp")


@dataclass(frozen=True)
class TrainingProtein:
    """A protein of the authors' set: its identifier in ``input.fasta`` (``positive_<accession>`` or ``negative_<accession>``), sequence, label (1 virulent, 0 not) and the part of
    the authors' split it belongs to (``train``, ``test`` or ``validation``)."""

    identifier: str
    sequence: str
    label: int
    split: str

    @property
    def accession(self) -> str:
        return self.identifier.split("_", 1)[1] if "_" in self.identifier else self.identifier


@dataclass(frozen=True)
class TrainingOverlap:
    """Whether one protein is identical to, close to, homologous to or unrelated to a protein FunVFPred was trained on (``stratum`` in :data:`OVERLAP_STRATA`), with the best hit."""

    accession: str
    stratum: str
    identity: float | None
    coverage: float | None
    training_protein: str | None
    training_label: int | None
    training_split: str | None
    exact: bool


def _read_fasta(path: Path) -> dict[str, str]:
    records: dict[str, list[str]] = {}
    name: str | None = None
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line.startswith(">"):
                name = line[1:].split()[0] if line[1:].split() else ""
                if not name or name in records:
                    raise FunvfpredError(f"{path} has an empty or repeated identifier ({name!r})")
                records[name] = []
            elif name is not None and line:
                records[name].append(line)
    return {key: "".join(parts) for key, parts in records.items()}


def _read_ids(path: Path, *, columns: tuple[str, ...]) -> list[tuple[str, ...]]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", newline="") as handle:  # type: ignore[call-overload]
        reader = csv.DictReader(handle)
        missing = [column for column in columns if column not in (reader.fieldnames or [])]
        if missing:
            raise FunvfpredError(f"{path} has no column(s) {', '.join(missing)}")
        return [tuple(row[column] for column in columns) for row in reader]


def read_training_set(root: Path | None = None, *, scope: str = SCOPE_ALL) -> list[TrainingProtein]:
    """The proteins FunVFPred was trained on, read from the pinned files setup installed (``training/DATA/input.fasta`` with ``labels.csv``, and the authors' split files for the part
    of each): ``scope`` ``all`` is the authors' 1,232, ``training`` the 862 the forests were fitted on. Standard library only. The files must agree (the same proteins in the
    sequences, the labels and exactly one part of the split, the same label in each); anything else is a :class:`FunvfpredError`."""
    if scope not in OVERLAP_SCOPES:
        raise FunvfpredError(f"unknown training-set scope {scope!r}: one of {', '.join(OVERLAP_SCOPES)}")
    root = root or funvfpred_root()
    paths = {"sequences": root / TRAINING_FASTA, "labels": root / TRAINING_LABELS, **{f"{part} split": root / path for part, path in TRAINING_SPLITS.items()}}
    absent = [str(path) for path in paths.values() if not path.is_file()]
    if absent:
        raise FunvfpredError(f"the FunVFPred training material is not installed ({absent[0]} is missing). Run 'funsuite setup --tools {TOOL}'.")
    sequences = _read_fasta(paths["sequences"])
    labels = {name: int(label) for name, label in _read_ids(paths["labels"], columns=("protein_ids", "label"))}
    split_of: dict[str, str] = {}
    for part in TRAINING_SPLITS:
        for name, label in _read_ids(paths[f"{part} split"], columns=("protein_ids", "label")):
            if name in split_of:
                raise FunvfpredError(f"{name} is in two parts of the authors' split ({split_of[name]} and {part})")
            if labels.get(name) != int(label):
                raise FunvfpredError(f"the label of {name} in the {part} split is not the one of labels.csv")
            split_of[name] = part
    if set(sequences) != set(labels) or set(labels) != set(split_of):
        raise FunvfpredError(
            f"the sequences ({len(sequences)}), the labels ({len(labels)}) and the authors' split ({len(split_of)}) do not hold the same proteins"
        )
    return [
        TrainingProtein(name, sequences[name], labels[name], split_of[name])
        for name in sequences
        if scope == SCOPE_ALL or split_of[name] == "train"
    ]


def _plain(sequence: str) -> str:
    return "".join(sequence.split()).rstrip("*").upper()


def overlap_stratum(identity: float | None, coverage: float | None) -> str:
    """The stratum of a best hit at ``identity`` percent over ``coverage`` (a fraction; the smaller of the query's and the training protein's) under ``TOOL_DEFAULTS["funvfpred"]["training_overlap"]``."""
    floors = TOOL_DEFAULTS["funvfpred"]["training_overlap"]
    if identity is None or coverage is None:
        return STRATUM_NONE
    if identity >= floors["near_min_identity"] and coverage >= floors["near_min_coverage"]:
        return STRATUM_NEAR
    if identity >= floors["homologous_min_identity"] and coverage >= floors["homologous_min_coverage"]:
        return STRATUM_HOMOLOGOUS
    return STRATUM_NONE


def training_overlap(
    queries: Mapping[str, str],
    *,
    work: Path,
    threads: int | None = None,
    scope: str = SCOPE_ALL,
    root: Path | None = None,
    limit: TimeLimit | None = None,
    diamond: str | None = None,
) -> dict[str, TrainingOverlap]:
    """Declare, for each query protein, whether it is identical or close to a protein FunVFPred was trained on, as T688's measurement 2 does for EffectorP.

    ``queries`` is ``{accession: sequence}`` (an accession must contain no space). A sequence equal to a training sequence is ``identical_or_near`` without a search; every other
    protein is searched with DIAMOND (the one of ``funsuite-mibig-blast``, ``FUNSUITE_MIBIG_BLAST_ENV``) against the training proteins of ``scope`` with ``--ultra-sensitive --evalue
    1e-3 --max-target-seqs 5 --max-hsps 1`` and its best hit by bit score decides the stratum (:func:`overlap_stratum`: 95 % identity and 90 % coverage of both proteins (the smaller of the two), then
    40 % and 60 %). ``threads`` is the job's allocation (``None``: every available CPU). ``work`` receives the DIAMOND database and tables. Every query gets an entry. Nothing is downloaded.
    """
    from .phibase_db import diamond_binary

    bad = [name for name in queries if not name or any(character.isspace() for character in name)]
    if bad:
        raise FunvfpredError(f"a query accession is empty or holds a space (DIAMOND would cut it): {bad[0]!r}")
    reference = read_training_set(root, scope=scope)
    binary = diamond or diamond_binary()
    work.mkdir(parents=True, exist_ok=True)
    limit = limit or TimeLimit.fixed("diamond", 3600, f"fixed (the training overlap of funsuite funvfpred, scope {scope})")
    cpus = resolve_cpus(threads)
    by_sequence = {_plain(protein.sequence): protein for protein in reference}
    by_identifier = {protein.identifier: protein for protein in reference}
    results: dict[str, TrainingOverlap] = {}
    searched: dict[str, str] = {}
    for name, sequence in queries.items():
        twin = by_sequence.get(_plain(sequence))
        if twin is not None:
            results[name] = TrainingOverlap(name, STRATUM_NEAR, 100.0, 1.0, twin.identifier, twin.label, twin.split, True)
        else:
            searched[name] = _plain(sequence)
    if searched:
        subject, query = work / "training.faa", work / "queries.faa"
        subject.write_text("".join(f">{protein.identifier}\n{_plain(protein.sequence)}\n" for protein in reference), encoding="utf-8")
        query.write_text("".join(f">{name}\n{sequence}\n" for name, sequence in searched.items() if sequence), encoding="utf-8")
        database, table = work / "training.dmnd", work / "hits.tsv"
        steps = (
            [binary, "makedb", "--in", str(subject), "--db", str(database), "--threads", str(cpus), "--quiet"],
            [
                binary, "blastp", "--db", str(database), "--query", str(query), "--out", str(table), "--outfmt", "6", *_DIAMOND_COLUMNS, "--ultra-sensitive",
                "--evalue", f"{TOOL_DEFAULTS['funvfpred']['training_overlap']['evalue']:g}",
                "--max-target-seqs", str(TOOL_DEFAULTS["funvfpred"]["training_overlap"]["max_target_seqs"]), "--max-hsps", "1",
                "--threads", str(cpus), "--tmpdir", str(work), "--compress", "0", "--quiet",
            ],
        )  # fmt: skip
        for command in steps:
            result = run_process(command, limit=limit, capture_output=True, text=True, check=False)
            if result.returncode != 0:
                raise FunvfpredError(f"DIAMOND failed ({command[1]}, exit {result.returncode}): {(result.stderr or '').strip()[-400:]}")
        best: dict[str, dict[str, float | str]] = {}
        for line in table.read_text(encoding="utf-8").splitlines():
            row = dict(zip(_DIAMOND_COLUMNS, line.split("\t"), strict=True))
            hit = {"sseqid": row["sseqid"], "pident": float(row["pident"]), "bitscore": float(row["bitscore"]), "cover": min(float(row["qcovhsp"]), float(row["scovhsp"])) / 100.0}
            if row["qseqid"] not in best or hit["bitscore"] > best[row["qseqid"]]["bitscore"]:  # type: ignore[operator]
                best[row["qseqid"]] = hit
        for name in searched:
            hit = best.get(name)
            if hit is None:
                results[name] = TrainingOverlap(name, STRATUM_NONE, None, None, None, None, None, False)
                continue
            twin = by_identifier[str(hit["sseqid"])]
            results[name] = TrainingOverlap(
                name, overlap_stratum(float(hit["pident"]), float(hit["cover"])), float(hit["pident"]), float(hit["cover"]), twin.identifier, twin.label, twin.split, False
            )
    return {name: results[name] for name in queries}


def write_overlap_table(overlaps: Mapping[str, TrainingOverlap], path: Path) -> Path:
    """The table T688's ``m3 --overlap`` reads: one line per query, ``accession<TAB>stratum`` first, **no header line** (its reader takes every line with two cells as a pair). The
    other columns are the best hit: identity, coverage, the training protein, its label and its part of the authors' split."""
    lines = []
    for name, overlap in overlaps.items():
        cells = [
            name,
            overlap.stratum,
            "" if overlap.identity is None else f"{overlap.identity:.2f}",
            "" if overlap.coverage is None else f"{overlap.coverage:.4f}",
            overlap.training_protein or "",
            "" if overlap.training_label is None else str(overlap.training_label),
            overlap.training_split or "",
        ]
        lines.append("\t".join(cells))
    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return path
