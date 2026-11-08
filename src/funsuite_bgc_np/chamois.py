"""CHAMOIS wrapper: ChemOnt classes of a BGC predicted from its genes (Chemical Classification, T51).

CHAMOIS (*Chemical Hierarchy Approximation for secondary Metabolism clusters Obtained In
Silico*; Larralde & Zeller, bioRxiv 2025, doi:10.1101/2025.03.13.642868; source
https://github.com/zellerlab/CHAMOIS, tag ``v0.2.2`` = commit
``aabd6250df21934d870fcd3f6b49b08270441d1d``; licence GPL-3.0-or-later) predicts, for each BGC
record, the probability of each of 539 ChemOnt classes (the ClassyFire ontology) from the Pfam
domains of its genes. It needs no predicted structure, so it classifies BGCs that Chemical Structure gave
no SMILES; ClassyFire (``classyfire.py``) stays the separate producer of the classes of the
Chemical Structure SMILES. This module only *runs* the upstream ``chamois predict`` command in a subprocess
and converts the AnnData file it writes: no model, domain annotation or class propagation is
reimplemented, and every probability comes from CHAMOIS. FunSuite never imports ``chamois``.

Verified against chamois-tool 0.2.2 on 2026-09-28 (bioconda noarch package
``chamois-0.2.2-pyhdfd78af_0.conda``, sha256 ``c780b93afc2dcadd31e95cd235ddea820a46e7aa1e382f07bf8d2cf9a67d1829``;
source read at the tag: ``chamois/cli/__init__.py``, ``cli/_parser.py``, ``cli/predict.py``,
``cli/_common.py``, ``cli/render.py``, ``orf.py``, ``compositions.py``, ``domains/__init__.py``,
``setup.py``; ``chamois predict --help`` run in ``workflow/envs/chamois.yaml``; live runs on
upstream's ``tests/data/BGC0000703.4.gbk`` and on 31 real fungal antiSMASH regions):

* ``chamois [-j JOBS] [--seed SEED] [-q] [--no-color] [--no-markup] predict -i INPUT [-i ...]
  [-H HMM] [--disentangle] [-m MODEL] [--cds] -o OUTPUT [--render]``; the global options
  precede the subcommand.
* ``--cds`` takes the CDS features of the GenBank records as the genes (``CDSFinder``: the
  ``/translation`` qualifier when present, ``/locus_tag`` as protein id). Without it
  Pyrodigal predicts genes in metagenomic mode, a prokaryotic gene finder that knows no
  introns, so FunSuite, whose BGCs are fungal, always passes ``--cds``. A CDS without
  ``/translation`` would be translated from its ``start..end`` span with table 11, ignoring
  its exons, so FunSuite submits only records whose every CDS carries a ``/translation``
  (antiSMASH regions always do); any other record is reported, never submitted.
* The trained model (``chamois/predictor/predictor.json``) and the Pfam 38.0 profile HMMs of
  its features (``chamois/domains/Pfam38.0.hmm.zst``, fetched when the package was built)
  ship inside the package: nothing is downloaded at setup or run time. Domains are searched
  with pyhmmer's ``hmmsearch`` at the trusted cutoffs.
* The output is an AnnData HDF5 file (``anndata.read_h5ad``): ``X`` holds the probabilities
  (records x classes, float64); ``obs`` is indexed by the GenBank record name (LOCUS) with the
  columns ``source``, ``length``, ``genes`` and ``ic`` (information content of the predicted
  classes); ``var`` is indexed by ``CHEMONTID:*`` with ``name``, ``description``,
  ``n_positives`` and ``information_accretion``; ``uns["chamois"]`` records ``version``,
  ``datetime``, ``command`` and ``predictor`` (the model's sha256). The file is converted to
  JSON by :data:`_EXPORT_PROBE`, run with the interpreter of the CHAMOIS environment.
* Upstream calls a class predicted when its probability is above 0.5 (``predict.py``:
  ``model.propagate(probas > 0.5)`` for ``ic``; ``render.py``: ``build_tree``). FunSuite keeps
  a ChemOnt class as CHAMOIS' prediction for a BGC only at a probability of at least
  ``TOOL_DEFAULTS["chamois"]["min_probability"]`` (0.9, the user's decision of 2026-11-08), a
  floor above upstream's call, so ``ChamoisPrediction.classes`` holds the classes at or above
  it, each also upstream's call, and ``probability_threshold`` records that floor. The
  probabilities of every class stay in the run's HDF5 file and its JSON export, and
  ``information_content`` is upstream's ``ic`` over its own call (``p > 0.5``), as it writes it.
* Records are matched to observations by their GenBank record name
  (``compositions.build_compositions``: ``obs.index.get_loc(domain.protein.cluster.id)``), so
  the names must be unique within a run. antiSMASH writes the contig's LOCUS name into every
  region file of that contig, so FunSuite writes the records of one run into one GenBank file,
  each renamed to a unique key (Biopython; nothing else changes: the fixture region gave
  bit-identical probabilities staged and alone), and runs ``chamois predict`` once over it.

Environment: ``chamois`` and its stack live only in ``workflow/envs/chamois.yaml`` (conda env
``funsuite-chamois``, a helper environment without the funsuite package). ``funsuite setup``
stores its prefix as ``FUNSUITE_CHAMOIS_ENV``; when it is set, ``chamois`` is taken from that
environment's ``bin/`` only and the AnnData file is read with its interpreter, so the root
environment (``funsuite chemical-classification``, ``funsuite chamois``) and the Chemical Classification rule run CHAMOIS.
Unset, the running environment must carry it.
"""

from __future__ import annotations

import copy
import json
import logging
import math
import shutil
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from Bio import SeqIO
from Bio.SeqRecord import SeqRecord

from .consolidation.models import ChamoisClass, ChamoisPrediction, upstream_method
from .defaults import TOOL_DEFAULTS, resolve_cpus, thread_environment
from .reporting import TimeLimit, run_process
from .tool_envs import (
    distribution_version,
    env_bin_dir,
    env_python,
    module_location,
    module_status,
    tool_subprocess_env,
    unset_variable_note,
)

logger = logging.getLogger("funsuite.chamois")

#: The dedicated CHAMOIS environment and the variable naming its prefix (or ``bin/``).
CHAMOIS_ENV_FILE = "workflow/envs/chamois.yaml"
CHAMOIS_ENV_NAME = "funsuite-chamois"
CHAMOIS_ENV_VAR = "FUNSUITE_CHAMOIS_ENV"

#: Tool name used in ``method`` labels (``upstream:chamois@<version>``).
CHAMOIS_TOOL = "chamois"
#: Distribution name of the upstream package (PyPI ``chamois-tool``, bioconda ``chamois``).
CHAMOIS_DIST = "chamois-tool"
#: Release pinned in ``workflow/envs/chamois.yaml`` and verified here.
CHAMOIS_PINNED_VERSION = "0.2.2"
#: Upstream console script (``chamois.cli:run``).
CHAMOIS_BINARY = "chamois"
#: Upstream's positive call: a class is predicted when its probability is above this value
#: (``cli/predict.py`` and ``cli/render.py`` at v0.2.2). Not a FunSuite threshold.
POSITIVE_THRESHOLD = 0.5
#: FunSuite's floor above that call: a ChemOnt class counts as CHAMOIS' prediction only at a probability of at
#: least this (the user's decision of 2026-11-08). The one place the number lives is ``TOOL_DEFAULTS["chamois"]``;
#: ``web/src/utils/chamois.ts`` mirrors it for a report written under the earlier floor of 0.5 and a test keeps the two equal.
MIN_PROBABILITY: float = TOOL_DEFAULTS["chamois"]["min_probability"]

#: Files of one run, in its work directory.
STAGED_INPUT_NAME = "chamois_input.gbk"
OUTPUT_HDF5_NAME = "chamois_predictions.hdf5"
EXPORT_JSON_NAME = "chamois_predictions.json"

#: ``{module: pip name}`` that ``chamois predict`` and the export import.
CHAMOIS_RUNTIME_MODULES: dict[str, str] = {
    "chamois": "chamois-tool",
    "anndata": "anndata",
    "h5py": "h5py",
    "pyhmmer": "pyhmmer",
    "gb_io": "gb-io",
}

#: Reads the AnnData HDF5 file ``argv[1]`` written by ``chamois predict`` and writes its
#: content as JSON to ``argv[2]``: ``uns["chamois"]``, one entry per observation (record name,
#: ``genes``, ``length``, ``ic``), the classes (``var`` index and ``name``) and the probability
#: matrix. Run with the CHAMOIS environment's interpreter (``python -I -c``), where anndata is.
_EXPORT_PROBE = (
    "import json, math, sys\n"
    "import anndata\n"
    "data = anndata.read_h5ad(sys.argv[1])\n"
    "matrix = data.X.toarray() if hasattr(data.X, 'toarray') else data.X\n"
    "def num(value):\n"
    "    value = float(value)\n"
    "    return None if math.isnan(value) else value\n"
    "obs = data.obs\n"
    "def column(name, i, cast):\n"
    "    return cast(obs[name].iloc[i]) if name in obs.columns else None\n"
    "out = {\n"
    "    'uns': {str(k): str(v) for k, v in dict(data.uns.get('chamois', {})).items()},\n"
    "    'observations': [\n"
    "        {'name': str(name), 'genes': column('genes', i, int),\n"
    "         'length': column('length', i, int), 'ic': column('ic', i, num)}\n"
    "        for i, name in enumerate(data.obs_names)\n"
    "    ],\n"
    "    'classes': [\n"
    "        {'id': str(cid), 'name': str(data.var['name'].iloc[j])}\n"
    "        for j, cid in enumerate(data.var_names)\n"
    "    ],\n"
    "    'probabilities': [[num(p) for p in row] for row in matrix],\n"
    "}\n"
    "with open(sys.argv[2], 'w', encoding='utf-8') as fh:\n"
    "    json.dump(out, fh)\n"
)


class ChamoisError(RuntimeError):
    """``chamois predict`` failed, or its output does not follow the verified contract."""


class ChamoisUnavailableError(ChamoisError):
    """``chamois`` is not found (it lives only in workflow/envs/chamois.yaml)."""


# ---------------------------------------------------------------------------
# The CHAMOIS environment
# ---------------------------------------------------------------------------


def chamois_python() -> Path:
    """Interpreter of the CHAMOIS environment: ``funsuite-chamois``'s when
    ``FUNSUITE_CHAMOIS_ENV`` is set (strict), else this one. The path may not exist."""
    return env_python(CHAMOIS_ENV_VAR) or Path(sys.executable)


def chamois_binary_path(binary: str = CHAMOIS_BINARY) -> str | None:
    """``binary`` in the ``bin/`` of ``FUNSUITE_CHAMOIS_ENV`` only when it is set, else on
    ``PATH``; ``None`` when it is not found."""
    bin_dir = env_bin_dir(CHAMOIS_ENV_VAR)
    return shutil.which(binary, path=str(bin_dir)) if bin_dir is not None else shutil.which(binary)


def chamois_env_hint() -> str:
    """Where CHAMOIS was looked up and where it lives, for the pre-flight messages."""
    bin_dir = env_bin_dir(CHAMOIS_ENV_VAR)
    where = (
        f"{CHAMOIS_ENV_VAR} names {bin_dir}"
        if bin_dir is not None
        else f"{CHAMOIS_ENV_VAR} is not set, so this environment's PATH ({sys.prefix}) was used"
    )
    return (
        f"{where}. CHAMOIS is installed only by {CHAMOIS_ENV_FILE} (conda env "
        f"'{CHAMOIS_ENV_NAME}'), which 'funsuite setup --tools chamois' creates and stores in "
        f"{CHAMOIS_ENV_VAR}.{unset_variable_note(CHAMOIS_ENV_VAR)}"
    )


def chamois_package_status() -> dict[str, bool]:
    """``{pip name: importable}`` of :data:`CHAMOIS_RUNTIME_MODULES` in :func:`chamois_python`."""
    python = chamois_python()
    if not python.is_file():
        return {pip: False for pip in CHAMOIS_RUNTIME_MODULES.values()}
    return module_status(python, CHAMOIS_RUNTIME_MODULES)


def chamois_version() -> str:
    """``chamois-tool`` version in :func:`chamois_python`, or ``unknown`` when not installed."""
    python = chamois_python()
    found = distribution_version(python, CHAMOIS_DIST) if python.is_file() else None
    return found or "unknown"


def chamois_method_label(version: str | None = None) -> str:
    """Provenance label of the values CHAMOIS produced: ``upstream:chamois@<version>``."""
    return upstream_method(CHAMOIS_TOOL, version or chamois_version())


def missing_chamois_assets() -> list[str]:
    """Files of the ``chamois`` package of :func:`chamois_python` that ``predict`` reads and
    that are absent: the trained model and the Pfam profile HMMs of its features.

    Empty when the package is complete. Nothing is downloaded: both ship inside the package,
    so a missing file means a broken installation to repair by recreating the environment.
    """
    python = chamois_python()
    package = module_location(python, "chamois") if python.is_file() else None
    if package is None:
        return [f"package chamois is not importable by {python}"]
    missing: list[str] = []
    if not (package / "predictor" / "predictor.json").is_file():
        missing.append("chamois/predictor/predictor.json (the trained model)")
    domains = package / "domains"
    if not domains.is_dir() or not any(p.name.startswith("Pfam") and ".hmm" in p.name for p in domains.iterdir()):
        missing.append("chamois/domains/Pfam*.hmm* (the profile HMMs of the model's features)")
    return missing


def check_chamois_health() -> dict[str, Any]:
    """Pre-flight of CHAMOIS: the ``chamois`` binary, the packages ``predict`` and the export
    import (in :func:`chamois_python`) and the model and HMMs bundled in the package.

    Nothing is installed or downloaded; every missing piece sets ``ready`` to False with the
    ``funsuite setup`` instruction.
    """
    status: dict[str, Any] = {
        "name": "chamois",
        "ready": True,
        "binaries": {},
        "packages": {},
        "assets": {},
        "errors": [],
    }
    found = chamois_binary_path() is not None
    status["binaries"][CHAMOIS_BINARY] = found
    if not found:
        status["ready"] = False
        status["errors"].append(f"Required binary '{CHAMOIS_BINARY}' not found: {chamois_env_hint()}.")
    packages = chamois_package_status()
    status["packages"].update(packages)
    absent = [pkg for pkg, present in packages.items() if not present]
    if absent:
        status["ready"] = False
        status["errors"].append(
            f"CHAMOIS packages missing for {chamois_python()}: {', '.join(absent)}. {chamois_env_hint()}."
        )
    if packages.get("chamois-tool"):
        missing = missing_chamois_assets()
        status["assets"]["bundled_model_and_hmms"] = not missing
        status["version"] = chamois_version()
        if missing:
            status["ready"] = False
            status["errors"].append(
                f"CHAMOIS package incomplete ({', '.join(missing)}): recreate the environment from "
                f"{CHAMOIS_ENV_FILE} (the model and the HMMs ship inside the package; nothing is "
                "downloaded at run time)."
            )
    return status


# ---------------------------------------------------------------------------
# Input: region GenBank records, staged under unique names
# ---------------------------------------------------------------------------


@dataclass
class ChamoisInput:
    """One GenBank record submitted to CHAMOIS under the unique name ``key``."""

    key: str
    genbank_file: Path
    record: SeqRecord

    @property
    def record_name(self) -> str:
        return str(self.record.name)


def read_genbank_records(path: Path) -> list[SeqRecord]:
    """Every record of the GenBank file ``path`` (Biopython)."""
    with open(path, encoding="utf-8") as fh:
        return list(SeqIO.parse(fh, "genbank"))


def record_input_problem(record: SeqRecord) -> str | None:
    """Why ``chamois predict --cds`` cannot be given ``record`` faithfully, or ``None``.

    A record without CDS features gives CHAMOIS no gene (it would predict from an empty
    domain set), and a CDS without ``/translation`` would be translated from its start..end
    span with table 11, ignoring its exons.
    """
    cds = [feature for feature in record.features if feature.type == "CDS"]
    if not cds:
        return "the record has no CDS feature, so chamois predict --cds would find no gene"
    missing = [feature for feature in cds if not feature.qualifiers.get("translation")]
    if missing:
        return (
            f"{len(missing)} of {len(cds)} CDS features have no /translation, which chamois "
            "predict --cds would translate from their start..end span with table 11, ignoring exons"
        )
    return None


def stage_chamois_input(inputs: Sequence[ChamoisInput], path: Path) -> Path:
    """Write the records of ``inputs`` to the GenBank file ``path``, each renamed to its key.

    Only the record name (the LOCUS name CHAMOIS indexes its observations by) changes.
    """
    keys = [item.key for item in inputs]
    if len(set(keys)) != len(keys):
        raise ValueError("stage_chamois_input: the keys must be unique")
    records = []
    for item in inputs:
        record = copy.copy(item.record)  # a shallow copy: the caller's record keeps its name
        record.name = item.key
        records.append(record)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        SeqIO.write(records, fh, "genbank")
    return path


# ---------------------------------------------------------------------------
# Output: the AnnData file, exported to JSON, and its parser
# ---------------------------------------------------------------------------


def parse_chamois_export(
    export: Mapping[str, Any], threshold: float = MIN_PROBABILITY
) -> tuple[str, dict[str, dict[str, Any]]]:
    """``(version, {record name: observation})`` of an exported ``chamois predict`` output.

    Each observation holds ``genes``, ``length``, ``ic`` and ``classes``: the
    :class:`ChamoisClass` of every class whose probability is at least ``threshold`` (FunSuite's
    floor, :data:`MIN_PROBABILITY`) and above upstream's own call (:data:`POSITIVE_THRESHOLD`),
    in the model's class order. An export that does not follow the verified 0.2.2 layout raises
    :class:`ChamoisError`.
    """
    try:
        version = str(export["uns"]["version"])
        observations = list(export["observations"])
        classes = list(export["classes"])
        matrix = list(export["probabilities"])
    except (KeyError, TypeError) as exc:
        raise ChamoisError(
            f"CHAMOIS output lacks {exc}: the parser follows chamois-tool {CHAMOIS_PINNED_VERSION} "
            "(uns['chamois'], obs, var['name'], X)"
        ) from exc
    if not classes:
        raise ChamoisError("CHAMOIS output has no class")
    if len(matrix) != len(observations):
        raise ChamoisError(
            f"CHAMOIS output has {len(matrix)} probability rows for {len(observations)} records"
        )
    names = [str(obs["name"]) for obs in observations]
    if len(set(names)) != len(names):
        raise ChamoisError("CHAMOIS output has duplicate record names")
    parsed: dict[str, dict[str, Any]] = {}
    for obs, row in zip(observations, matrix, strict=True):
        if len(row) != len(classes):
            raise ChamoisError(
                f"CHAMOIS output row {obs['name']!r} has {len(row)} probabilities for {len(classes)} classes"
            )
        predicted = [
            ChamoisClass(chemont_id=str(cls["id"]), name=str(cls["name"]), probability=float(p))
            for cls, p in zip(classes, row, strict=True)
            if p is not None and float(p) > POSITIVE_THRESHOLD and float(p) >= threshold
        ]
        ic = obs.get("ic")
        parsed[str(obs["name"])] = {
            "genes": obs.get("genes"),
            "length": obs.get("length"),
            "ic": None if ic is None or math.isnan(float(ic)) else float(ic),
            "classes": predicted,
        }
    return version, parsed


def chamois_predict_command(
    input_gbk: Path,
    output_hdf5: Path,
    *,
    binary: str = CHAMOIS_BINARY,
    jobs: int | None = None,
) -> list[str]:
    """The verified ``chamois predict`` invocation (flags of chamois-tool 0.2.2)."""
    cmd = [binary, "--no-color"]
    if jobs is not None:
        cmd.extend(["--jobs", str(int(jobs))])
    cmd.extend(["predict", "--cds", "--input", str(input_gbk), "--output", str(output_hdf5)])
    return cmd


@dataclass
class ChamoisRun:
    """Outcome of one ``chamois predict`` run over the staged records."""

    version: str
    method: str
    predictor: str | None
    command: list[str]
    staged_input: Path
    output_hdf5: Path
    export_json: Path
    predictions: dict[str, ChamoisPrediction] = field(default_factory=dict)
    failures: dict[str, str] = field(default_factory=dict)

    def summary(self) -> dict[str, Any]:
        """JSON-ready description of the run for a report's ``metadata``."""
        return {
            "version": self.version,
            "method": self.method,
            "predictor_sha256": self.predictor,
            "command": " ".join(self.command),
            "staged_input": str(self.staged_input),
            "output_hdf5": str(self.output_hdf5),
            "export_json": str(self.export_json),
            "probability_threshold": MIN_PROBABILITY,
            "upstream_threshold": POSITIVE_THRESHOLD,
            "records_submitted": len(self.predictions) + len(self.failures),
            "records_predicted": len(self.predictions),
        }


def _run_logged(
    cmd: list[str],
    *,
    env: dict[str, str] | None,
    limit: TimeLimit,
    log_file: Path | None,
    label: str,
    shown: str | None = None,
) -> None:
    """Run ``cmd`` under ``limit``, its output appended to ``log_file``; raise on a failure.
    ``shown`` is how the command is written in the log and the error (default: ``cmd``)."""
    shown = shown or " ".join(cmd)
    if log_file:
        log_file = Path(log_file)
        log_file.parent.mkdir(parents=True, exist_ok=True)
        with open(log_file, "a", encoding="utf-8") as fh:
            fh.write(f"\n--- [{label}] {shown} ---\n")
            fh.flush()
            proc = run_process(cmd, stdout=fh, stderr=subprocess.STDOUT, check=False, env=env, limit=limit)
        tail = f"see {log_file}"
    else:
        proc = run_process(cmd, capture_output=True, text=True, check=False, env=env, limit=limit)
        tail = (proc.stdout or "")[-2000:] + (proc.stderr or "")[-2000:]
    if proc.returncode != 0:
        raise ChamoisError(f"{label} exited with code {proc.returncode}: {shown}\n{tail}")


def run_chamois_predict(
    inputs: Sequence[ChamoisInput],
    workdir: Path,
    *,
    log_file: Path | None = None,
    jobs: int | None = None,
    time_limit: TimeLimit | None = None,
) -> ChamoisRun:
    """Run ``chamois predict --cds`` once over ``inputs`` and parse its output.

    ``workdir`` receives the staged GenBank file, the upstream HDF5 output and its JSON export.
    ``jobs`` is the job's CPU allocation (``None``: every available CPU, T100): ``chamois --jobs``
    (the threads of its HMMER search) and the command's OpenMP/BLAS pools.
    ``time_limit`` bounds both commands (default: a fresh ``TOOL_TIMEOUTS_MIN["chamois"]``
    budget; Chemical Classification passes its own): past it the process group is killed and
    ``ToolTimeoutError`` is raised (T88). A missing binary raises
    :class:`ChamoisUnavailableError`; a non-zero exit or an output that does not follow the
    verified layout raises :class:`ChamoisError`. An empty ``inputs`` is a caller error
    (``ValueError``): the command is never invoked for nothing.
    """
    if not inputs:
        raise ValueError("run_chamois_predict: no GenBank record to submit")
    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    staged = stage_chamois_input(inputs, workdir / STAGED_INPUT_NAME)
    output_hdf5 = workdir / OUTPUT_HDF5_NAME
    export_json = workdir / EXPORT_JSON_NAME
    for stale in (output_hdf5, export_json):
        if stale.exists():
            stale.unlink()

    binary = chamois_binary_path()
    if binary is None:
        raise ChamoisUnavailableError(
            f"'{CHAMOIS_BINARY}' was not found: {chamois_env_hint()}. Create that environment "
            "during installation (funsuite setup --tools chamois); CHAMOIS is opt-in, so a run "
            "that does not ask for it (no --chamois) needs none. Nothing is installed at run time."
        )
    jobs = resolve_cpus(jobs)
    cmd = chamois_predict_command(staged, output_hdf5, binary=binary, jobs=jobs)
    logger.info("CHAMOIS: %s", " ".join(cmd))
    # From another environment, the CHAMOIS env's bin/ leads PATH and none of this
    # environment's PYTHONPATH reaches its interpreter; inside it, everything is inherited.
    env_bin = env_bin_dir(CHAMOIS_ENV_VAR)
    run_env = thread_environment(jobs, base=tool_subprocess_env(env_bin) if env_bin is not None else None)
    limit = time_limit or TimeLimit.start("chamois", tool=f"CHAMOIS chamois predict ({len(inputs)} records)")
    _run_logged(cmd, env=run_env, limit=limit, log_file=log_file, label="chamois predict")
    if not output_hdf5.is_file():
        raise ChamoisError(f"chamois predict exited 0 but wrote no {output_hdf5}: {' '.join(cmd)}")

    export_cmd = [str(chamois_python()), "-I", "-c", _EXPORT_PROBE, str(output_hdf5), str(export_json)]
    _run_logged(
        export_cmd,
        env=run_env,
        limit=limit,
        log_file=log_file,
        label="read the CHAMOIS output (anndata)",
        shown=f"{export_cmd[0]} -I -c <chamois._EXPORT_PROBE> {output_hdf5} {export_json}",
    )
    try:
        export = json.loads(export_json.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ChamoisError(f"the export of {output_hdf5} is not readable: {exc}") from exc
    version, observations = parse_chamois_export(export)
    method = chamois_method_label(version)
    run = ChamoisRun(
        version=version,
        method=method,
        predictor=export["uns"].get("predictor"),
        command=cmd,
        staged_input=staged,
        output_hdf5=output_hdf5,
        export_json=export_json,
    )
    for item in inputs:
        obs = observations.get(item.key)
        if obs is None:
            run.failures[item.key] = "the CHAMOIS output has no row for this record"
            continue
        run.predictions[item.key] = ChamoisPrediction(
            method=method,
            genbank_file=item.genbank_file.name,
            record_name=item.record_name,
            genes=obs["genes"],
            information_content=obs["ic"],
            probability_threshold=MIN_PROBABILITY,
            classes=obs["classes"],
        )
    if run.failures:
        logger.warning("CHAMOIS: %d of %d records not predicted", len(run.failures), len(inputs))
    return run


def run_chamois_payload(
    genbank_files: Sequence[Path],
    workdir: Path,
    *,
    log_file: Path | None = None,
    jobs: int | None = None,
    timeout_min: float | None = None,
) -> dict[str, Any]:
    """Standalone ``funsuite chamois`` payload: one entry per GenBank record plus failures.

    Every record of every file is a BGC. A record :func:`record_input_problem` refuses is
    listed under ``failures`` (``<file>:<record>``), never submitted. A file named twice (the
    same resolved path) counts once. ``timeout_min`` is
    ``--timeout-min`` (default ``TOOL_TIMEOUTS_MIN["chamois"]``, T88).
    """
    inputs: list[ChamoisInput] = []
    refused: dict[str, str] = {}
    seen: set[Path] = set()
    for gbk in genbank_files:
        gbk = Path(gbk)
        if gbk.resolve() in seen:
            # The same file named twice is staged, predicted and listed once (T101).
            continue
        seen.add(gbk.resolve())
        records = read_genbank_records(gbk)
        if not records:
            refused[gbk.name] = "no GenBank record in the file"
        for record in records:
            problem = record_input_problem(record)
            if problem:
                refused[f"{gbk.name}:{record.name}"] = problem
                continue
            inputs.append(ChamoisInput(key=f"rec{len(inputs) + 1:05d}", genbank_file=gbk, record=record))
    if not inputs:
        raise ChamoisError("no GenBank record CHAMOIS can be given: " + "; ".join(f"{k}: {v}" for k, v in refused.items()))
    run = run_chamois_predict(
        inputs,
        workdir,
        log_file=log_file,
        jobs=jobs,
        time_limit=TimeLimit.start("chamois", timeout_min, tool="CHAMOIS chamois predict"),
    )
    by_key = {item.key: item for item in inputs}
    failures = dict(refused)
    for key, reason in run.failures.items():
        item = by_key[key]
        failures[f"{item.genbank_file.name}:{item.record_name}"] = reason
    payload: dict[str, Any] = {"tool": CHAMOIS_TOOL}
    payload.update(run.summary())
    payload["results"] = [prediction.model_dump() for prediction in run.predictions.values()]
    payload["failures"] = failures
    return payload
