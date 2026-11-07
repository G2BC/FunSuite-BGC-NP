"""ANNEVO: the licence notice, the installation and its opt-out, the pre-flight and the runner of Gene Prediction's fifth predictor (T557).

ANNEVO (Zhang, Xu, Wang et al., "Highly accurate ab initio gene annotation with ANNEVO", *Nature Methods* 23:740-748, 2026, doi:10.1038/s41592-026-03036-7;
https://github.com/xjtu-omics/ANNEVO, tag ``v2.3.2``) predicts the genes of a sequence with a deep network and decodes them with a hidden Markov model. It is **not
open source**: the ANNEVO Non-Commercial License v1.0 grants use "to academic institutions and non-profit organizations" for non-commercial research and requires a
separate licence for any commercial use. The user decided (2026-10-29, board decision 65, U8 and U18) that it is installed **by default**, as KOfam is (board decision 61):
:func:`bootstrap_annevo` prints the licence's grant and commercial-use sentences **before it downloads anything**, and ``funsuite setup --skip annevo`` opts out. The opt-out
is recorded (:func:`record_opt_out`, a file in the asset root); ``combined`` then runs without ANNEVO and its report says ``opted_out`` (T547, T559), and the single-predictor
strategy ``annevo`` refuses to run. A plain ``funsuite setup`` after an opt-out stays opted out; ``funsuite setup --tools annevo`` opts back in. FunSuite never redistributes
ANNEVO: its files are fetched from upstream at the pinned commit.

**What is installed.** ANNEVO is not a package. Its code (11 files, ~100 kB, and the LICENSE) and the ``Fungi`` model (``saved_model/ANNEVO_Fungi.pt``, 58.6 MB) are fetched one by one from
``raw.githubusercontent.com/xjtu-omics/ANNEVO/<commit>/<path>`` into ``third_party/annevo`` (``FUNSUITE_ANNEVO_DIR``), each pinned by size and sha256 (:data:`ANNEVO_FILES`; the
repository's other five models are not fetched, which keeps the download at 59 MB instead of the 333 MB of a clone). The helper environment ``funsuite-annevo``
(``workflow/envs/annevo.yaml``) holds what the code imports: python 3.10, conda-forge's CPU pytorch 2.1.0, numpy, h5py, pandas, tqdm, numba and biopython.

**The runner** (T557, :func:`run_annevo`) follows the shape T549 set for geneML (``runner.py``): one process in the helper environment under the step's time limit, ANNEVO's own
files kept unchanged under ``raw/annevo/``, a normalised GFF3, one candidate per transcript, a run record. What is ANNEVO's own:

* **The command** is ``python -I <root>/annotation.py -g input/<id>.fa -m <root>/saved_model/ANNEVO_Fungi.pt -l Fungi -o raw/annevo/annevo.gff3 -t <cpus> --num_workers <n> --tmp_path
  raw/annevo/tmp --batch_size 32 --min_intron_length 20 --min_prot_length 100 -s 100`` (flags read from ``annotation.py`` at the tag; the numbers are
  ``TOOL_DEFAULTS["gene_prediction"]["annevo"]``, ANNEVO's own defaults, stated so that a run records them). ``annotation.py`` runs ``prediction.py`` and ``decoding.py`` with the
  same interpreter; ``-t`` is the number of decoding processes and ``--num_workers`` the data-loading workers of the prediction (the run passes ``min(cpus, max_workers)``, and
  ``DataLoader`` needs at least one: ``persistent_workers`` is set). The output is byte-identical for 1 and 4 CPUs.
* **``TMPDIR`` is a short path, not the run directory.** With workers PyTorch starts ``torch_shm_manager``, whose Unix socket lives in ``$TMPDIR/torch-shm-dir-XXXXXX/manager.sock``;
  macOS limits a socket path to 104 bytes, and a run directory such as the one of a long results tree fails with ``RuntimeError: no response from torch_shm_manager`` (found in the
  first real run). :func:`short_temp_directory` gives the system's temporary directory, else ``/tmp``; ANNEVO's own intermediate file (``model_prediction.h5``) goes to ``raw/annevo/tmp`` by
  ``--tmp_path`` and is removed by ANNEVO, and the directory by the runner.
* **The GFF3 is not valid as written.** ANNEVO's file starts with ``#`` comment lines (the version, the citation, one block per gene) and has **no ``##gff-version 3`` line at all**;
  the normalised copy puts that directive first and changes nothing else, then gives the ``CDS`` lines of a transcript one ``ID`` as for every predictor (§4.2). The raw file is kept.
* **Two versions are recorded.** The tag is ``v2.3.2``; the code writes ``ANNEVO (v2.3.1)`` in the header of its GFF3 (``src/gene_decoding.py``). The run record holds the tag
  (``version`` ``2.3.2``, ``commit``) and, in ``parameters``, ``self_reported_version``; a header that says another version means the code is not the pinned one and fails the run.
* **Candidates.** One transcript per gene (``<sequence>-g1.t1``); the gene line's score (the mean probability of the CDS bases, ``calculate_gene_score``) is the candidate's score; no
  protein file (the gate derives its own translation).
* **No gene is an answer;** a run whose GFF3 is missing fails.
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from ..consolidation.genome_io import read_gff3_gene_models
from ..consolidation.models import GenePredictorRun, upstream_method
from ..defaults import TOOL_DEFAULTS
from ..reporting import TimeLimit
from ..tool_assets import asset_dir_variable, asset_root_hint, tool_asset_root
from ..tool_envs import distribution_version, env_python, module_status, unmet_requirements, unset_variable_note
from .assets import download_pinned, file_problem, say, sha256_of, write_manifest
from .candidates import CandidateError, candidates_from_models, gene_line_count, normalise_gff3
from .input_guard import GuardResult
from .runner import (
    CONSOLE_FILE,
    PredictorError,
    PredictorResult,
    candidates_directory,
    clear_previous_run,
    failed_run,
    predictor_environment,
    raw_directory,
    run_predictor_process,
    write_guarded_sequence,
    write_outputs,
    write_run_record,
)

# ---------------------------------------------------------------------------------------------
# Upstream pins (verified against the GitHub API and the downloaded files on 2026-10-30)
# ---------------------------------------------------------------------------------------------

#: The ``funsuite setup`` tool and the pre-flight's name, the tool name rows carry and the name in the provenance label.
TOOL = "annevo"
ANNEVO_TOOL = "ANNEVO"
ANNEVO_METHOD_TOOL = "annevo"
ANNEVO_VERSION = "2.3.2"
ANNEVO_TAG = "v2.3.2"
ANNEVO_REPO_URL = "https://github.com/xjtu-omics/ANNEVO"
#: The commit the tag points at (``GET /repos/xjtu-omics/ANNEVO/git/ref/tags/v2.3.2``).
ANNEVO_COMMIT = "37bdd9aa62ddf24fa55941fb827061f7ed49ce53"
#: What the code of that commit writes in its GFF3 header (``ANNEVO (v2.3.1)``): the quirk the run record keeps beside the tag.
ANNEVO_SELF_REPORTED_VERSION = "2.3.1"
ANNEVO_LICENCE = "ANNEVO Non-Commercial License v1.0 (academic institutions and non-profit organizations, non-commercial research; commercial use needs a separate licence)"
ANNEVO_PAPER = "Zhang, Xu, Wang et al., Nature Methods 23:740-748, 2026, doi:10.1038/s41592-026-03036-7"
ANNEVO_ENV_VAR = "FUNSUITE_ANNEVO_ENV"
ANNEVO_DIR_VAR = asset_dir_variable(TOOL)
ANNEVO_ENV_FILE = "workflow/envs/annevo.yaml"
ANNEVO_ENV_NAME = "funsuite-annevo"
ANNEVO_MANIFEST = "funsuite_annevo_manifest.json"
ANNEVO_OPT_OUT_FILE = "funsuite_annevo_opted_out.json"
ANNEVO_RAW_URL = f"https://raw.githubusercontent.com/xjtu-omics/ANNEVO/{ANNEVO_COMMIT}/{{path}}"
ANNEVO_PINS_MODULE = "src/funsuite_bgc_np/gene_prediction/annevo.py"

#: The model the card names (the only one fetched): the ``Fungi`` lineage's, a file of the repository at the tag (not Git LFS).
ANNEVO_LINEAGE = "Fungi"
ANNEVO_MODEL_FILE = "saved_model/ANNEVO_Fungi.pt"
#: The files fetched from the commit: size and sha256 of each (the same bytes as the tag's archive, compared on 2026-10-30). ``annotation.py`` is the entry point; it runs
#: ``prediction.py`` and ``decoding.py``, which import ``src``, ``model`` and ``datamodule``. ``model/ANNEVO_plant.py`` is imported by ``src/predict_nucleotide.py`` whatever the lineage.
ANNEVO_FILES: dict[str, tuple[int, str]] = {
    "LICENSE": (4_850, "7be49b84b88942a1875d0a02cef455b39a3a31045145babdd53afc7780d7d456"),
    "annotation.py": (4_000, "a82525c37410cba0a79aeec2b9ba52537965ef4f0c4c6f891f335d45454e65c8"),
    "decoding.py": (1_847, "4ce061a66962b3dc7656a6dec9245d5d0a242cf42b0af7827b95b4861d041bf6"),
    "prediction.py": (2_920, "f65777db6b099b112129b432af5eaad92bf4eb15610de5567b9df03bd8193b1c"),
    "datamodule/data_load.py": (611, "d5656f86546efca6310bff67e32349c50fccc9fce6bbd9c808c9b97b88b381a7"),
    "model/ANNEVO_plant.py": (9_040, "41e0ae6db1fce5eb1e86f9cf4cee4623f7d9a477bfffe28b70ecb71382fc3598"),
    "model/ANNEVO_seq.py": (17_257, "1c4bfdb0f11d05eaefc577546ce49be69663d42847b68722a0a8c1def61de970"),
    "src/HMM.py": (28_461, "31fc8ebe7b8e822d35391ce21aad6776260a6e06fc0f3155b9cc35c53aed76d7"),
    "src/__init__.py": (0, "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"),
    "src/gene_decoding.py": (26_768, "dc096f0bfa6750a5de22f99c4e607d840c6526dda1389cf7c66b550454d9d4bf"),
    "src/predict_nucleotide.py": (10_477, "7f8dd726fb994eeec6549346076c086afb1d0babd7b87d506f07aae574a3e467"),
    "src/utils.py": (3_119, "9ee056b1bb35b1743537922baa764c2607000fd2e00912680d9c6f32bcf79973"),
    ANNEVO_MODEL_FILE: (58_562_884, "bb0fa9fe9d9dfda3d7c1b8e96560a24bdf1072282bfd14e520c0f1c9c3c80262"),
}
ANNEVO_ENTRY_POINT = "annotation.py"

#: What the licence says (the LICENSE of the tag, section 1 and the preamble, verbatim), printed before any download.
ANNEVO_NOTICE_LINES: tuple[str, ...] = (
    "ANNEVO is distributed under the ANNEVO Non-Commercial License v1.0, which is not an open-source licence (the README: 'ANNEVO is not licensed under the GNU GPL or any OSI-approved open source license').",
    "Its grant: 'Permission is hereby granted, free of charge, to academic institutions and non-profit organizations to use, copy, and modify this software and associated "
    "documentation files (the “Software”) for non-commercial research purposes'.",
    "Its limit: 'The Software may not be used for any commercial purpose, including but not limited to use in a commercial product, service, or for-profit research, without "
    "prior written permission from the copyright holder.' and 'Commercial entities wishing to use the Software must obtain a separate commercial license' "
    "(Pengyu Zhang, pengyuzhang@stu.xjtu.edu.cn, or Kai Ye, kaiye@xjtu.edu.cn).",
    "Its definition: 'Commercial Use' means 'any use by a commercial entity, or use intended for commercial advantage or monetary compensation. This includes, but is not limited to, "
    "use in commercial products or services, contract research, fee-for-service activities, or collaborations where results are intended for commercial purposes'.",
    "If you are outside that grant, opt out now: 'funsuite setup --skip annevo' (Gene Prediction's default strategy then runs without ANNEVO and its report says so). FunSuite never "
    "redistributes ANNEVO: its files are downloaded from upstream at a pinned commit.",
)

#: The packages the helper environment must provide (``{distribution: module}``) and the versions it pins (``workflow/envs/annevo.yaml``; a test keeps them equal).
ANNEVO_PACKAGES: dict[str, str] = {
    "torch": "torch",
    "numpy": "numpy",
    "h5py": "h5py",
    "pandas": "pandas",
    "tqdm": "tqdm",
    "numba": "numba",
    "biopython": "Bio",
    "bcbio-gff": "BCBio",
    "torchmetrics": "torchmetrics",
    "bx-python": "bx",
    "pydeprecate": "deprecate",
}
def same_release(found: str | None, wanted: str) -> bool:
    """``found`` is the pinned release: equal, or the same release with a post-release tag (T658: conda-forge's linux-64 ``pytorch-2.1.0`` build 3 reports
    ``2.1.0.post3``, its build 0 on macOS ``2.1.0``; a post-release (PEP 440) is the release again, never another one)."""
    return found == wanted or (found is not None and found.startswith(f"{wanted}.post") and found[len(wanted) + 5 :].isdigit())


ANNEVO_PINNED_VERSIONS: dict[str, str] = {
    "torch": "2.1.0",
    "numpy": "1.26.4",
    "h5py": "3.14.0",
    "pandas": "2.3.3",
    "tqdm": "4.67.1",
    "numba": "0.65.1",
    "biopython": "1.88",
    "bcbio-gff": "0.7.1",
    "torchmetrics": "0.8.2",
    "bx-python": "0.15.1",
    "pydeprecate": "0.3.2",
}

HELPER_ENV_HINT = (
    f"'funsuite setup --tools {TOOL}' creates {ANNEVO_ENV_FILE} (conda env '{ANNEVO_ENV_NAME}') and stores "
    f"{ANNEVO_ENV_VAR} in the funsuite environments; otherwise point {ANNEVO_ENV_VAR} at that environment's prefix or bin/ "
    "directory; nothing is installed at run time"
)
SETUP_HINT = f"Run 'funsuite setup --tools {TOOL}' (or 'funsuite bootstrap-{TOOL}') during installation."
OPTED_OUT_MESSAGE = (
    f"ANNEVO is opted out ('funsuite setup --skip {TOOL}' recorded it in {{path}}): Gene Prediction runs without it. To use it, check that your use is within its "
    f"licence (academic institutions and non-profit organizations, non-commercial research) and run 'funsuite setup --tools {TOOL}'."
)


def annevo_method() -> str:
    """``upstream:annevo@2.3.2``: the provenance label of every value ANNEVO gave."""
    return upstream_method(ANNEVO_METHOD_TOOL, ANNEVO_VERSION)


# ---------------------------------------------------------------------------------------------
# Locations and the opt-out
# ---------------------------------------------------------------------------------------------


def annevo_root() -> Path:
    """The asset root: ``FUNSUITE_ANNEVO_DIR`` or ``third_party/annevo`` (:func:`tool_assets.tool_asset_root`)."""
    return tool_asset_root(TOOL)


def annevo_env_python() -> Path | None:
    """Interpreter of the helper environment (``FUNSUITE_ANNEVO_ENV``: prefix or ``bin/``), or ``None`` when unset."""
    return env_python(ANNEVO_ENV_VAR)


def model_path(root: Path | None = None) -> Path:
    """``<root>/saved_model/ANNEVO_Fungi.pt``."""
    return (root or annevo_root()) / ANNEVO_MODEL_FILE


def opt_out_path(root: Path | None = None) -> Path:
    """The record of ``funsuite setup --skip annevo``: ``<root>/funsuite_annevo_opted_out.json``."""
    return (root or annevo_root()) / ANNEVO_OPT_OUT_FILE


def annevo_opted_out(root: Path | None = None) -> bool:
    """``True`` when the user opted out of ANNEVO at setup and has not opted back in."""
    return opt_out_path(root).is_file()


def record_opt_out(root: Path | None = None) -> Path:
    """Record the opt-out (``funsuite setup --skip annevo``). Nothing is downloaded, and a copy installed earlier is left where it is (it is not used while the record exists)."""
    path = opt_out_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "tool": TOOL,
        "opted_out": True,
        "recorded_by": f"funsuite setup --skip {TOOL}",
        "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "licence": ANNEVO_LICENCE,
        "opt_back_in": f"funsuite setup --tools {TOOL}",
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def clear_opt_out(root: Path | None = None) -> bool:
    """Remove the opt-out record (``funsuite setup --tools annevo`` opts back in); ``True`` when there was one."""
    path = opt_out_path(root)
    if not path.is_file():
        return False
    path.unlink()
    return True


def annevo_state(root: Path | None = None) -> Literal["opted_out", "installed", "not_installed"]:
    """What the report says about ANNEVO as a member of a strategy: ``opted_out`` (a record, whatever is installed), ``installed`` (its files pass the size check) or ``not_installed``."""
    if annevo_opted_out(root):
        return "opted_out"
    return "installed" if not annevo_asset_problems(root) else "not_installed"


def annevo_parameters() -> dict[str, Any]:
    """The numbers a run passes, from ``TOOL_DEFAULTS["gene_prediction"]["annevo"]``."""
    return dict(TOOL_DEFAULTS["gene_prediction"]["annevo"])


def short_temp_directory() -> Path:
    """A temporary directory short enough for PyTorch's ``torch_shm_manager`` socket (``<dir>/torch-shm-dir-XXXXXX/manager.sock`` under 104 bytes, macOS' limit): the
    system's, else ``/tmp``. The run directory is never used, whatever its length."""
    system = Path(tempfile.gettempdir())
    return system if len(str(system)) <= 60 else Path("/tmp")


# ---------------------------------------------------------------------------------------------
# Pre-flight (zero downloads)
# ---------------------------------------------------------------------------------------------

ANNEVO_ASSET_KEYS: tuple[str, ...] = ("model", "code")


def annevo_asset_problems(root: Path | None = None, *, deep: bool = False) -> list[str]:
    """What is wrong with the installed files (empty: usable). ``deep`` also compares every sha256 (``funsuite setup`` and ``--check-only``; a run sizes the files,
    and its runner compares the sha256 of the code it is about to start)."""
    return [message for messages in annevo_asset_problems_by_key(root, deep=deep).values() for message in messages]


def annevo_asset_problems_by_key(root: Path | None = None, *, deep: bool = False) -> dict[str, list[str]]:
    """Problems per asset key (:data:`ANNEVO_ASSET_KEYS`): ``model`` (``saved_model/ANNEVO_Fungi.pt``) and ``code`` (the other twelve files); every list empty when ready."""
    root = root or annevo_root()
    fix = f"{SETUP_HINT}{asset_root_hint(TOOL)}"
    out: dict[str, list[str]] = {key: [] for key in ANNEVO_ASSET_KEYS}
    for name, (size, digest) in ANNEVO_FILES.items():
        problem = file_problem(root / name, size, digest, deep=deep, what="The ANNEVO model" if name == ANNEVO_MODEL_FILE else f"The ANNEVO file {name}", fix=fix)
        if problem:
            out["model" if name == ANNEVO_MODEL_FILE else "code"].append(problem)
    return out


def annevo_deep_problems() -> list[str]:
    """The sha256 check ``funsuite setup`` and ``--check-only`` add to the sizes a run checks (none while the user is opted out: nothing is expected to be installed)."""
    return [] if annevo_opted_out() else annevo_asset_problems(deep=True)


def check_annevo_health() -> dict[str, Any]:
    """Health record of the ``annevo`` tool id (the ``check_tool_health`` shape).

    A user who opted out gets ``ready: False`` with ``opted_out: True`` and the opt-out message: the single-predictor strategy ``annevo`` refuses to run, and ``combined`` does
    not ask for it (:func:`~funsuite_bgc_np.gene_prediction.strategy_tools`). Otherwise: ``assets`` (the model and the code files, by size), ``binaries`` (the helper
    environment's interpreter), ``packages`` (importable, at their pinned versions) and the entry point's requirements. Nothing is downloaded or installed and no model is loaded.
    """
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    if annevo_opted_out():
        status["ready"] = False
        status["opted_out"] = True
        status["errors"].append(OPTED_OUT_MESSAGE.format(path=opt_out_path()))
        return status
    by_key = annevo_asset_problems_by_key()
    for key in ANNEVO_ASSET_KEYS:
        status["assets"][key] = not by_key[key]
        if by_key[key]:
            status["ready"] = False
            status["errors"].extend(by_key[key])

    python = annevo_env_python()
    status["binaries"]["annevo_env_python"] = python is not None and python.is_file()
    if python is None or not python.is_file():
        status["ready"] = False
        for dist in ANNEVO_PACKAGES:
            status["packages"][dist] = False
        where = f" ({python} does not exist)" if python is not None else ""
        status["errors"].append(f"ANNEVO helper environment not configured{where}: {HELPER_ENV_HINT}.{unset_variable_note(ANNEVO_ENV_VAR)}")
        return status

    status["packages"].update(module_status(python, {module: dist for dist, module in ANNEVO_PACKAGES.items()}))
    missing = [dist for dist, ok in status["packages"].items() if not ok]
    if missing:
        status["ready"] = False
        status["errors"].append(
            f"Python packages missing from the ANNEVO helper environment {python}: {', '.join(missing)}. They are installed when {ANNEVO_ENV_FILE} is created; "
            "nothing is installed at run time."
        )
        return status
    for dist, wanted in ANNEVO_PINNED_VERSIONS.items():
        found = distribution_version(python, dist)
        status.setdefault("versions", {})[dist] = found
        if not same_release(found, wanted):
            status["ready"] = False
            status["errors"].append(
                f"{dist} {found or '(not installed)'} in the ANNEVO helper environment {python}, but {wanted} is pinned. "
                f"Recreate the environment from {ANNEVO_ENV_FILE}; nothing is installed at run time."
            )
    unmet = [entry for dist in ("torchmetrics", "bcbio-gff") for entry in unmet_requirements(python, dist)]
    if unmet:
        status["ready"] = False
        status["errors"].append(f"The requirements of torchmetrics and bcbio-gff are not met in {python}: {'; '.join(unmet)}. Recreate the environment from {ANNEVO_ENV_FILE}.")
    return status


# ---------------------------------------------------------------------------------------------
# Installation (funsuite setup / funsuite bootstrap-annevo)
# ---------------------------------------------------------------------------------------------


def print_licence_notice(reporter: Any = None) -> None:
    """Print the licence's grant and commercial-use sentences, and how to opt out: the first thing :func:`bootstrap_annevo` does, before any download."""
    say("NOTICE (ANNEVO licence):", reporter)
    for line in ANNEVO_NOTICE_LINES:
        say(line, reporter)


def _write_manifest(root: Path) -> None:
    write_manifest(
        root,
        ANNEVO_MANIFEST,
        {
            "tool": ANNEVO_TOOL,
            "version": ANNEVO_VERSION,
            "tag": ANNEVO_TAG,
            "commit": ANNEVO_COMMIT,
            "self_reported_version": ANNEVO_SELF_REPORTED_VERSION,
            "repository": ANNEVO_REPO_URL,
            "licence": ANNEVO_LICENCE,
            "paper": ANNEVO_PAPER,
            "lineage": ANNEVO_LINEAGE,
            "source": ANNEVO_RAW_URL.format(path="<path>"),
            "files": {name: {"bytes": size, "sha256": digest} for name, (size, digest) in ANNEVO_FILES.items()},
        },
    )


def bootstrap_annevo(reporter: Any = None, target_dir: Path | None = None) -> Path:
    """Fetch ANNEVO's code and ``Fungi`` model from the pinned commit (installation only), after printing the licence notice.

    The notice comes first, before any download. Idempotent: a file present with its pinned size and sha256 is left alone; a missing, truncated or different one is
    fetched again and verified before it replaces anything (a refused download leaves nothing behind). The Python packages are **not** installed here: they come from
    ``workflow/envs/annevo.yaml`` when the helper environment is created. Raises ``RuntimeError`` when the result does not pass :func:`annevo_asset_problems` (``deep``).
    """
    print_licence_notice(reporter)
    root = target_dir or annevo_root()
    root.mkdir(parents=True, exist_ok=True)
    say(f"Bootstrapping ANNEVO {ANNEVO_VERSION} (tag {ANNEVO_TAG}, commit {ANNEVO_COMMIT[:10]}), lineage {ANNEVO_LINEAGE}: {len(ANNEVO_FILES)} files...", reporter)
    for name, (size, digest) in ANNEVO_FILES.items():
        path = root / name
        if file_problem(path, size, digest, deep=True, what=name, fix="") is None:
            continue
        download_pinned(ANNEVO_RAW_URL.format(path=name), path, size, digest, tool=TOOL, pins_file=ANNEVO_PINS_MODULE, reporter=reporter)
    remaining = annevo_asset_problems(root, deep=True)
    if remaining:
        raise RuntimeError("ANNEVO bootstrap incomplete:\n  - " + "\n  - ".join(remaining))
    _write_manifest(root)
    say(f"ANNEVO files ready: {len(ANNEVO_FILES)} files ({sum(size for size, _ in ANNEVO_FILES.values())} bytes) in {root}. Python packages: {HELPER_ENV_HINT}.", reporter)
    return root


# ---------------------------------------------------------------------------------------------
# The runner (T557)
# ---------------------------------------------------------------------------------------------

#: The names of the files of a run, under ``raw/annevo/``.
RAW_GFF3 = "annevo.gff3"
#: The directory ``--tmp_path`` names, under ``raw/annevo/``; it is removed after the run.
RAW_TMP = "tmp"
_HEADER_VERSION = re.compile(r"^# This output was generated with ANNEVO \(v([0-9][0-9A-Za-z.]*)\)\.\s*$")


def annevo_label() -> str:
    return ANNEVO_TOOL


def self_reported_version(gff3: Path) -> str | None:
    """The version ANNEVO writes in the header of its GFF3 (``# This output was generated with ANNEVO (v2.3.1).``), or ``None`` when the file has no such line."""
    with open(gff3, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if not line.startswith("#"):
                return None
            found = _HEADER_VERSION.match(line)
            if found:
                return found.group(1)
    return None


def gff3_with_version_directive(raw: Path, target: Path) -> Path:
    """Write ``target``: ``##gff-version 3`` and then ``raw`` byte for byte. ANNEVO's file has no such directive (its first line is a ``#`` comment), which GFF3 requires first."""
    text = raw.read_text(encoding="utf-8")
    if text.startswith("##gff-version"):
        target.write_text(text, encoding="utf-8")
    else:
        target.write_text("##gff-version 3\n" + text, encoding="utf-8")
    return target


def transcript_scores(raw: Path) -> dict[str, float]:
    """``{transcript id: score}`` from the gene lines: ANNEVO writes its score (the mean probability of the CDS bases) in column 6 of the ``gene`` line and ``.`` on the ``mRNA``
    line, and the transcript of ``<gene>`` is ``<gene>.t1``. The transcript's own ``Parent`` attribute is followed, not the name."""
    gene_scores: dict[str, float] = {}
    scores: dict[str, float] = {}
    for line in raw.read_text(encoding="utf-8").splitlines():
        columns = line.split("\t")
        if line.startswith("#") or len(columns) < 9:
            continue
        attributes = dict(item.split("=", 1) for item in columns[8].split(";") if "=" in item)
        if columns[2] == "gene" and "ID" in attributes:
            try:
                gene_scores[attributes["ID"]] = float(columns[5])
            except ValueError:
                continue
        elif columns[2] == "mRNA" and attributes.get("Parent") in gene_scores and "ID" in attributes:
            scores[attributes["ID"]] = gene_scores[attributes["Parent"]]
    return scores


def annevo_python_command(python: Path, sequence: Path, raw: Path, root: Path, parameters: dict[str, Any], threads: int) -> list[str]:
    """``python -I <root>/annotation.py -g <sample>.fa -m <root>/saved_model/ANNEVO_Fungi.pt -l Fungi -o <raw>/annevo.gff3 -t <cpus> --num_workers <n> --tmp_path <raw>/tmp
    --batch_size 32 --min_intron_length 20 --min_prot_length 100 -s 100``: ANNEVO's entry point with the pinned model and no other option (flags read from ``annotation.py`` at
    the tag). ``-I`` (isolated mode) keeps every ``PYTHON*`` variable and the working directory off the interpreter's path; the scripts ANNEVO starts find ``src`` through their own directory."""
    return [
        str(python),
        "-I",
        str(root / ANNEVO_ENTRY_POINT),
        "-g",
        str(sequence),
        "-m",
        str(model_path(root)),
        "-l",
        str(parameters["lineage"]),
        "-o",
        str(raw / RAW_GFF3),
        "-t",
        str(threads),
        "--num_workers",
        str(max(1, min(threads, int(parameters["max_workers"])))),
        "--tmp_path",
        str(raw / RAW_TMP),
        "--batch_size",
        str(parameters["batch_size"]),
        "--min_intron_length",
        str(parameters["min_intron_length"]),
        "--min_prot_length",
        str(parameters["min_prot_length"]),
        "-s",
        str(parameters["genome_size_threshold"]),
    ]


def run_annevo(
    guard: GuardResult,
    output_dir: Path,
    *,
    cpus: int,
    limit: TimeLimit,
    required: bool = True,
) -> PredictorResult:
    """Run ANNEVO on the guard's sequence (as ``input/<record id>.fa``) and leave the layout of :mod:`.runner` in ``output_dir``.

    ``cpus`` is the number of decoding processes and bounds the data-loading workers and the library thread pools, ``limit`` bounds the run, ``required`` marks it as one the
    strategy cannot do without. The result is ``answered`` with the candidates (every transcript ANNEVO wrote; none is an answer) or ``failed`` with the reason: the opt-out, the
    time limit, a non-zero exit, a GFF3 that is missing or whose header names another version than the pinned code's, or a GFF3 FunSuite cannot account for. Nothing is
    downloaded: a missing environment or file is a failed run naming ``funsuite setup --tools annevo``; a user who opted out gets a failed run saying so.
    """
    label, method = ANNEVO_TOOL, annevo_method()
    raw = raw_directory(output_dir, TOOL)
    python = annevo_env_python()
    argv: list[str] = []
    parameters: dict[str, Any] = {}
    identity: dict[str, Any] = {"model_name": ANNEVO_MODEL_FILE.rsplit("/", 1)[-1].removesuffix(".pt")}
    elapsed: float | None = None
    try:
        if annevo_opted_out():
            raise PredictorError(OPTED_OUT_MESSAGE.format(path=opt_out_path()))
        if python is None or not python.is_file():
            raise PredictorError(
                f"The ANNEVO helper environment is not usable ({python if python else ANNEVO_ENV_VAR} is missing): {HELPER_ENV_HINT}.{unset_variable_note(ANNEVO_ENV_VAR)}"
            )
        root = annevo_root()
        problems = annevo_asset_problems(root)
        if problems:
            raise PredictorError("ANNEVO is not installed:\n  - " + "\n  - ".join(problems))
        deep = [
            f"{name} has sha256 {sha256_of(root / name)[:12]}..., not the pinned {digest[:12]}..."
            for name, (_size, digest) in ANNEVO_FILES.items()
            if sha256_of(root / name) != digest
        ]
        if deep:
            raise PredictorError("The ANNEVO files are not the pinned ones: " + "; ".join(deep) + f". {SETUP_HINT}{asset_root_hint(TOOL)}")
        identity["model_sha256"] = ANNEVO_FILES[ANNEVO_MODEL_FILE][1]
        identity["version"] = ANNEVO_VERSION
        numbers = annevo_parameters()

        clear_previous_run(output_dir, TOOL)
        sequence = write_guarded_sequence(guard, output_dir)
        raw.mkdir(parents=True, exist_ok=True)
        tmp = raw / RAW_TMP
        tmp.mkdir()
        argv = annevo_python_command(python, sequence, raw, root, numbers, cpus)
        try:
            elapsed = run_predictor_process(
                argv,
                limit=limit,
                env=predictor_environment(
                    python.parent,
                    cpus,
                    {"TMPDIR": str(short_temp_directory()), "NUMBA_NUM_THREADS": str(cpus)},
                ),
                cwd=raw,
                console=raw / CONSOLE_FILE,
            )
        finally:
            shutil.rmtree(tmp, ignore_errors=True)  # ANNEVO removes its own intermediate directory; whatever is left goes too

        if not (raw / RAW_GFF3).is_file():
            raise PredictorError(f"ANNEVO wrote no GFF3 ({raw / RAW_GFF3})")
        reported = self_reported_version(raw / RAW_GFF3)
        parameters = {
            "lineage": numbers["lineage"],
            "batch_size": numbers["batch_size"],
            "min_intron_length": numbers["min_intron_length"],
            "min_prot_length": numbers["min_prot_length"],
            "genome_size_threshold": numbers["genome_size_threshold"],
            "overlap_pred": False,
            "decoding_processes": cpus,
            "num_workers": max(1, min(cpus, int(numbers["max_workers"]))),
            "tag": ANNEVO_TAG,
            "self_reported_version": reported,
            "input_format": "fasta",
            "input_length_bp": guard.length,
            "input_sha256": sha256_of(sequence),
        }
        if reported != ANNEVO_SELF_REPORTED_VERSION:
            raise PredictorError(
                f"ANNEVO's GFF3 says it was generated by version {reported!r}, but the pinned code (tag {ANNEVO_TAG}) writes {ANNEVO_SELF_REPORTED_VERSION!r}: "
                f"the code that ran is not the pinned one. {SETUP_HINT}"
            )
        normalised = candidates_directory(output_dir) / f"{TOOL}.gff3"
        directive = candidates_directory(output_dir) / f"{TOOL}.directive.gff3"
        candidates_directory(output_dir).mkdir(parents=True, exist_ok=True)
        gff3_with_version_directive(raw / RAW_GFF3, directive)
        try:
            result_gff = normalise_gff3(directive, normalised, tool=ANNEVO_TOOL)
        finally:
            directive.unlink(missing_ok=True)
        models = read_gff3_gene_models(normalised)
        candidates = candidates_from_models(
            models,
            tool=TOOL,
            method=method,
            seqid=guard.record_id or "",
            length=guard.length or 0,
            source=normalised,
            scores=transcript_scores(raw / RAW_GFF3),
        )
        genes = gene_line_count(models)
        parameters.update(
            {
                "transcripts": len(candidates),
                "genes": genes,
                "normalisation": {
                    "method": "funsuite-heuristic:gene-prediction-gff3-normalise",
                    "gff_version_directive_added": True,
                    "renamed_attributes": result_gff.renamed_attributes,
                    "cds_lines_given_a_transcript_id": result_gff.shared_cds_ids,
                },
            }
        )
        run = GenePredictorRun(
            tool=TOOL,
            label=label,
            role="predictor",
            state="answered",
            required=required,
            method=method,
            version=ANNEVO_VERSION,
            commit=ANNEVO_COMMIT,
            model_name=identity["model_name"],
            model_sha256=identity["model_sha256"],
            argv=argv,
            parameters=parameters,
            genes_called=genes,
            wall_time_s=round(elapsed, 3),
            raw_dir=f"raw/{TOOL}",
            note=f"{genes} gene model(s) proposed; tag {ANNEVO_TAG} (self-reported v{reported}), lineage {ANNEVO_LINEAGE}, batch size {numbers['batch_size']}",
        )
        files = {"sequence": sequence, "raw_gff3": raw / RAW_GFF3, "console": raw / CONSOLE_FILE, "normalised_gff3": normalised}
        files = {role: path for role, path in files.items() if path.is_file()}
        files.update(write_outputs(output_dir, run, candidates))
        return PredictorResult(run=run, candidates=tuple(candidates), transcripts=len(candidates), genes=genes, files=files)
    except (PredictorError, CandidateError) as exc:
        run = failed_run(
            tool=TOOL,
            label=label,
            required=required,
            reason=str(exc),
            version=identity.get("version"),
            commit=ANNEVO_COMMIT,
            method=method,
            model_name=identity["model_name"],
            model_sha256=identity.get("model_sha256"),
            argv=argv,
            parameters=parameters,
            wall_time_s=elapsed,
            raw_dir=f"raw/{TOOL}" if raw.exists() else None,
        )
        write_run_record(run, output_dir, candidates=0)
        return PredictorResult(run=run)
