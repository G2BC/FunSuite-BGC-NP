"""Answer one PARAS / PARASECT batch inside ``funsuite-paras`` by calling upstream's own predictor (T232).

What :meth:`funsuite_bgc_np.paras.ParasDriver.predict` executes with the interpreter of the
``funsuite-paras`` environment (``FUNSUITE_PARAS_ENV``), as a path and not as a module because that
environment carries no funsuite package::

    python -I -B <this file> <request.json> <response.json>

This file therefore imports nothing of the package: the standard library, then ``joblib`` and
upstream's ``parasect.api``, both from that environment. ``-I`` (isolated mode) keeps the package
directory off ``sys.path`` and ignores ``PYTHON*`` variables, as the launcher already drops them.

The request names the model, the directory ``funsuite setup`` filled, the protein FASTA and a scratch
directory (format :data:`PROTOCOL_VERSION`)::

    {"version": 1, "model": "paras" | "paras-all-substrates" | "parasect" | "parasect-bacterial",
     "model_dir": "<third_party/paras>", "fasta": "<proteins.fasta>", "temp_dir": "<empty directory>",
     "profile_alignment": false, "top_n": <int> | null}

and the answer holds, for every adenylation domain upstream found in the proteins, the coordinates,
sequence, 10-residue and 34-residue active-site signatures it extracted and its ranked substrates
(``top_n`` of them; ``null``: all), each with upstream's own number.

**What is called.** ``parasect.api.run_paras`` and ``parasect.api.run_parasect`` are the functions
behind upstream's ``paras`` and ``parasect`` commands (``cli_paras.py`` / ``cli_parasect.py`` read the
file, load the model with ``joblib.load`` and call them): they find the A domains of every protein with
upstream's HMMs (``hmmpfam2`` and ``hmmscan``, started by name from ``PATH``), extract the signature
(HMM-based, or the structure-guided profile alignment of ``muscle`` when ``profile_alignment``), run the
random forest and answer one :class:`~parasect.core.parasect_result.Result` per domain. This driver loads
the model **from the pinned file in** ``model_dir`` and calls that function; the A-domain detection, the
signature, the forest and the substrate table are upstream's, executed in this process, and nothing of
them is copied or rewritten here. After ``Result.sort()`` (upstream's own, used for its output file) the
answer lists the substrates by decreasing number.

**What is not called.** Upstream's two commands also *download* the model into the directory they are
given when it is not there, and *re-train* it from the data they ship when the installed scikit-learn is
not the version recorded in ``model_metadata.txt`` (``download_and_unpack_or_fetch``,
``model_needs_retraining``). This driver does neither: it never imports the download helper, and it
refuses to run, naming both versions, when the recorded scikit-learn version differs from the installed
one, so the model it answers with is always the published, checksummed one.

Two things are read as data and not as failures: upstream raises ``no adenylation domains found`` (this
text, ``api.py``) when none of the proteins holds an A domain, which is a fact about that input and is
answered as an empty list; but upstream 2.0.2 never looks at the exit status of ``hmmpfam2`` / ``hmmscan``,
so a broken HMMER would give the same message, and the driver therefore insists that both programs left
a non-empty result file before it believes it. Any other exception ends the batch (exit status 1, no
answer written), reported by the launcher with this process's output.
"""

from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path
from typing import Any

USAGE = "usage: python -I -B paras_driver.py <request.json> <response.json>"

#: Version of the request/answer format, written into the request by the launcher and echoed in the
#: answer, which the launcher checks. A request of a version above this one is refused.
PROTOCOL_VERSION = 1

#: Model key -> (archive file in the model directory, key of its scikit-learn version in
#: ``model_metadata.txt``, kind). The file names and keys are upstream's (``helpers.MODEL_ARCHIVES``,
#: ``models.ModelType``); the archives are those of Zenodo record 18682178.
MODELS: dict[str, tuple[str, str, str]] = {
    "paras": ("model.paras.gz", "sklearn_version_paras", "paras"),
    "paras-all-substrates": (
        "all_substrates_model.paras.gz",
        "sklearn_version_paras_all_substrates",
        "paras",
    ),
    "parasect": ("model.parasect.gz", "sklearn_version_parasect", "parasect"),
    "parasect-bacterial": (
        "bacterial_model.parasect.gz",
        "sklearn_version_parasect_bacterial",
        "parasect",
    ),
}

#: Next to the archives, upstream's record of the scikit-learn version each was pickled with.
METADATA_FILE = "model_metadata.txt"

#: The exception text upstream raises when no protein holds an A domain (``api.py``).
NO_DOMAINS_MESSAGE = "no adenylation domains found"

#: The result files ``featurisation._domains_from_fasta`` makes ``hmmpfam2`` and ``hmmscan`` write in
#: the scratch directory: empty when the program did not run, since upstream 2.0.2 does not check its
#: exit status.
HMMER_RESULT_FILES: tuple[str, ...] = ("run.hmm2_result", "run.hmm3_result")


class BatchError(RuntimeError):
    """The batch cannot be answered (a refusal, not a prediction)."""


def recorded_sklearn_versions(model_dir: Path) -> dict[str, str]:
    """``{metadata key: version}`` from ``model_metadata.txt`` (tab-separated, as upstream writes it)."""
    path = model_dir / METADATA_FILE
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise BatchError(f"cannot read {path}: {exc}") from exc
    versions: dict[str, str] = {}
    for line in text.splitlines():
        fields = line.split()
        if len(fields) == 2:
            versions[fields[0]] = fields[1]
    return versions


def load_model(request: dict[str, Any]) -> Any:
    """The published model of ``request["model"]``, loaded from ``request["model_dir"]``.

    Refused (never re-trained, never fetched) when the scikit-learn of this environment is not the
    version the file was pickled with.
    """
    import joblib
    import sklearn

    key = request["model"]
    if key not in MODELS:
        raise BatchError(f"unknown model {key!r}: expected one of {', '.join(MODELS)}")
    filename, metadata_key, _kind = MODELS[key]
    model_dir = Path(request["model_dir"])
    recorded = recorded_sklearn_versions(model_dir).get(metadata_key)
    if recorded is None:
        raise BatchError(f"{model_dir / METADATA_FILE} does not record {metadata_key}")
    if recorded != sklearn.__version__:
        raise BatchError(
            f"{filename} was pickled with scikit-learn {recorded} and this environment has "
            f"{sklearn.__version__}: upstream would re-train the model from its own data at this point, "
            "which this driver never does. Recreate the environment from workflow/envs/paras.yaml."
        )
    path = model_dir / filename
    if not path.is_file():
        raise BatchError(f"{path} does not exist: 'funsuite setup --tools paras' installs it")
    return joblib.load(path)


def hmmer_ran(temp_dir: Path) -> str | None:
    """``None`` when ``hmmpfam2`` and ``hmmscan`` both left a non-empty result file in ``temp_dir``, else why not."""
    for name in HMMER_RESULT_FILES:
        path = temp_dir / name
        if not path.is_file() or path.stat().st_size == 0:
            return (
                f"upstream found no A domain, but {name} is {'empty' if path.is_file() else 'missing'}: "
                "hmmpfam2 / hmmscan did not run (upstream does not check their exit status), so this is "
                "a broken install and not an input without A domains"
            )
    return None


def result_row(result: Any, top_n: int | None) -> dict[str, Any]:
    """One A domain of upstream's :class:`Result`, substrates sorted by decreasing number (upstream's ``sort``)."""
    result.sort()
    data = result.to_json()
    predictions = [
        {
            "substrate": str(p["substrate_name"]),
            "smiles": None if p["substrate_smiles"] is None else str(p["substrate_smiles"]),
            "probability": float(p["probability"]),
        }
        for p in data["predictions"]
    ]
    return {
        "protein": str(data["domain_name"]),
        "domain_nr": int(data["domain_nr"]),
        "start": int(data["domain_start"]),
        "end": int(data["domain_end"]),
        "sequence": str(data["domain_sequence"]),
        "signature": str(data["domain_signature"]),
        "extended_signature": str(data["domain_extended_signature"]),
        "n_substrates": len(predictions),
        "predictions": predictions if top_n is None else predictions[: int(top_n)],
    }


def run_batch(request: dict[str, Any]) -> dict[str, Any]:
    """Answer ``request`` (module docstring) with one loaded model."""
    version = int(request.get("version", 1))
    if version > PROTOCOL_VERSION:
        raise BatchError(
            f"the request is format version {version}, this driver speaks up to {PROTOCOL_VERSION}"
        )
    import importlib.metadata

    import sklearn
    from parasect import api

    model_key = request["model"]
    kind = MODELS[model_key][2] if model_key in MODELS else None
    model = load_model(request)
    text = Path(request["fasta"]).read_text(encoding="utf-8")
    temp_dir = Path(request["temp_dir"])
    profile = bool(request.get("profile_alignment", False))
    note: str | None = None
    results: list[Any] = []
    try:
        if kind == "paras":
            results = api.run_paras(text, "fasta", str(temp_dir), model, profile)
        else:
            results = api.run_parasect(
                text,
                "fasta",
                str(temp_dir),
                model,
                use_structure_guided_alignment=profile,
                bacterial_only=model_key == "parasect-bacterial",
            )
    except Exception as exc:  # noqa: BLE001  (upstream's own refusal below is data, the rest ends the batch)
        if str(exc) != NO_DOMAINS_MESSAGE:
            raise
        broken = hmmer_ran(temp_dir)
        if broken:
            raise BatchError(broken) from exc
        note = NO_DOMAINS_MESSAGE
    top_n = request.get("top_n")
    rows = [result_row(result, top_n) for result in results]
    print(
        f"{model_key}: {len(rows)} A domain(s) in {Path(request['fasta']).name}"
        + (f" ({note})" if note else ""),
        flush=True,
    )
    return {
        "version": PROTOCOL_VERSION,
        "model": model_key,
        "paras": importlib.metadata.version("paras"),
        "sklearn": sklearn.__version__,
        "python": sys.executable,
        "profile_alignment": profile,
        "domains": rows,
        "note": note,
    }


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 2:
        print(USAGE, file=sys.stderr)
        return 2
    request_path, response_path = Path(argv[0]), Path(argv[1])
    try:
        request = json.loads(request_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"cannot read the request {request_path}: {exc}", file=sys.stderr)
        return 2
    try:
        answer = run_batch(request)
    except BatchError as exc:
        print(f"PARAS driver refused the batch: {exc}", file=sys.stderr)
        return 1
    except Exception:  # noqa: BLE001  (the whole batch failed: reported by the exit status)
        traceback.print_exc()
        return 1
    # Written whole or not at all: the caller reads the file only after a zero exit status.
    partial = response_path.with_name(response_path.name + ".partial")
    partial.write_text(json.dumps(answer), encoding="utf-8")
    partial.replace(response_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
