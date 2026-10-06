"""Answer a batch of NPClassifier queries inside ``funsuite-npclassifier`` by calling upstream's own code (T191).

What :meth:`funsuite_bgc_np.npclassifier.NPClassifierDriver.classify_many` executes with the
interpreter of the ``funsuite-npclassifier`` environment (``FUNSUITE_NPCLASSIFIER_ENV``), as a path
and not as a module because that environment carries no funsuite package (it pins the TensorFlow
2.15 / RDKit stack the NP-Classifier models were made for)::

    python -I <this file> <request.json> <response.json>

This file therefore imports nothing of the package: the standard library, then upstream's own
modules, ``numpy`` and ``tensorflow`` from that environment. ``-I`` (isolated mode) keeps the
package directory off ``sys.path`` and ignores ``PYTHON*`` variables, as the launcher already drops
them.

The request names the clone and the queries::

    {"root": "<third_party/npclassifier>", "threads": <CPUs of the job> | null,
     "queries": [{"key": "<opaque>", "smiles": "<SMILES>"}, ...]}

and the answer holds, in the same order, ``{"key": ..., "pathway_results": [...],
"superclass_results": [...], "class_results": [...], "isglycoside": <bool>}`` (upstream's own four
fields) or ``{"key": ..., "error": "<upstream's exception>"}`` when upstream raised on that SMILES,
plus the TensorFlow version and the interpreter.

**What is called.** ``app.py`` of https://github.com/mwang87/NP-Classifier at the pinned commit is the
module behind ``https://npclassifier.gnps2.org``. Its ``/classify`` route calls
``_process_full_classification(smiles)``, which calls ``classify_structure(smiles)``: the
fingerprint (``Classifier/fingerprint_handler.calculate_fingerprint``), the glycoside rule
(``fingerprint_handler._isglycoside``), the three thresholds (0.3 superclass, 0.1 class, 0.5
pathway), the class -> pathway hierarchy of ``Classifier/dict/index_v1.json`` and the vote
(``Classifier/prediction_voting.vote_classification``). This driver imports that module and calls
``_process_full_classification``; none of that is copied or rewritten here, and the answer is the
dictionary upstream builds.

**What upstream does not do in its own process, and the two stand-ins.** Upstream's deployment is a
Flask/Dash container plus a TensorFlow Serving container: ``classify_structure`` POSTs the
fingerprint to ``http://npclassifier-tf-server:8501/v1/models/<NAME>:predict`` and reads
``predictions`` from the answer, and ``app.py`` imports a SQLite response cache (``models.py``,
``/data/database.db``) at module level. A host install has neither, so two things upstream's
deployment provides are provided here, and nothing else:

* :class:`ModelServer` replaces the name ``requests`` in upstream's module. It answers the three
  ``.../v1/models/{SUPERCLASS,CLASS,PATHWAY}:predict`` calls from the Keras models that upstream's
  own ``Classifier/models_folder/models/get_models.sh`` downloads (``NP_classifier_*_V1.hdf5``,
  loaded with ``tf.keras.models.load_model``, as upstream's ``convert_keras_to_tf.py`` loads them
  before it exports the SavedModels that TensorFlow Serving serves) once per process, and returns
  the ``{"predictions": ...}`` JSON TensorFlow Serving returns. Any other URL raises: the driver
  opens no socket and a call to anything but those three endpoints never leaves the process.
* ``models`` (upstream's response cache) is registered as an empty module before the import: the
  cache is a deployment detail of the public service (a lookup that never hits, a store that does
  nothing), so every SMILES of the batch is classified by the models.

Everything else, including the fingerprint, the thresholds, the hierarchy, the vote and the
messages of the exceptions upstream raises (an unparseable SMILES ends in RDKit's
``ArgumentError`` from ``AddHs(None)``), is upstream's, executed in this process.
"""

from __future__ import annotations

import importlib
import json
import os
import re
import sys
import traceback
import warnings
from pathlib import Path
from typing import Any

USAGE = "usage: python -I npclassifier_driver.py <request.json> <response.json>"

#: What the driver needs from upstream, read by the pre-flight without importing it
#: (``npclassifier.upstream_entry_problem``): the module, the function behind ``/classify``, the
#: function that talks to TensorFlow Serving and the name through which it does.
UPSTREAM_MODULE = "app"
UPSTREAM_CLASSIFY = "_process_full_classification"
UPSTREAM_PREDICT_CALLER = "classify_structure"
UPSTREAM_TRANSPORT = "requests"
#: The response cache module ``app.py`` imports (``from models import ClassifyEntity``).
UPSTREAM_CACHE_MODULE = "models"

#: Where upstream puts the models its ``get_models.sh`` downloads, relative to the clone, and the
#: model each TensorFlow Serving name serves (``get_models.sh`` converts ``NP_classifier_<x>_V1.hdf5``
#: into ``<X>/000001``; ``models.config`` names the three).
MODELS_SUBDIR = "Classifier/models_folder/models"
MODEL_FILES: dict[str, str] = {
    "SUPERCLASS": "NP_classifier_superclass_V1.hdf5",
    "CLASS": "NP_classifier_class_V1.hdf5",
    "PATHWAY": "NP_classifier_pathway_V1.hdf5",
}
#: The only URLs ``classify_structure`` posts to (``app.py``), the way TensorFlow Serving names them.
SERVING_URL = re.compile(r"^http://npclassifier-tf-server:8501/v1/models/(SUPERCLASS|CLASS|PATHWAY):predict$")


#: The model server of this process (set by :func:`load_upstream`), for the summary of the answer.
_SERVER: ModelServer | None = None


class _Answer:
    """What ``requests.post`` returns to upstream: it reads ``.text`` only."""

    def __init__(self, text: str) -> None:
        self.text = text


class ModelServer:
    """The ``requests`` of upstream's module, answered in this process by the Keras models.

    ``post(url, data=..., headers=...)`` is the one call ``classify_structure`` makes to TensorFlow
    Serving: ``data`` is ``{"instances": [{"input_2048": [...], "input_4096": [...]}]}`` and the
    answer text is ``{"predictions": [[...]]}``. The models load once, here.
    """

    def __init__(self, models_dir: Path, threads: int | None = None) -> None:
        os.environ.setdefault("CUDA_VISIBLE_DEVICES", "-1")  # upstream's NPC_ensemble.py: CPU environment
        os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
        import numpy
        import tensorflow

        if threads:
            tensorflow.config.threading.set_intra_op_parallelism_threads(int(threads))
            tensorflow.config.threading.set_inter_op_parallelism_threads(int(threads))
        self._numpy = numpy
        self.tensorflow_version = tensorflow.__version__
        self.models = {
            name: tensorflow.keras.models.load_model(str(models_dir / filename), compile=False)
            for name, filename in MODEL_FILES.items()
        }
        #: Calls answered (one per model per SMILES), for the log line at the end.
        self.calls = 0

    def post(self, url: str, data: Any = None, headers: Any = None, **kwargs: Any) -> _Answer:
        match = SERVING_URL.match(str(url))
        if match is None or kwargs:
            raise ConnectionError(
                f"the NPClassifier driver answers only TensorFlow Serving predict calls in-process, not {url!r}"
            )
        model = self.models[match.group(1)]
        instances = json.loads(data)["instances"]
        batch = {
            name: self._numpy.asarray([instance[name] for instance in instances], dtype="float32")
            for name in model.input_names
        }
        predictions = model(batch, training=False).numpy()
        self.calls += 1
        return _Answer(json.dumps({"predictions": predictions.tolist()}))


def _empty_cache_module() -> Any:
    """``models`` as ``app.py`` imports it, without upstream's SQLite file: no entry is ever found or kept.

    ``ClassifyEntity.get`` raises (upstream's ``_process_full_classification`` wraps the lookup in a
    bare ``try/except`` and classifies), ``ClassifyEntity.create`` stores nothing (wrapped the same way).
    """
    import types

    class ClassifyEntity:
        smiles = None

        @classmethod
        def get(cls, *args: Any, **kwargs: Any) -> Any:
            raise LookupError("no response cache: every SMILES is classified by the models")

        @classmethod
        def create(cls, **kwargs: Any) -> None:
            return None

    module = types.ModuleType(UPSTREAM_CACHE_MODULE)
    module.ClassifyEntity = ClassifyEntity  # type: ignore[attr-defined]
    return module


def load_upstream(root: str | Path, threads: int | None = None) -> Any:
    """Import upstream's ``app`` from the clone ``root``, with the models loaded once.

    The working directory becomes ``root`` (``app.py`` opens ``Classifier/dict/index_v1.json`` and
    inserts ``Classifier`` in ``sys.path`` by relative path) and ``root`` leads ``sys.path``.
    """
    root = Path(root).resolve()
    os.chdir(root)
    sys.path.insert(0, str(root))
    # Dash 2 still ships dash_core_components / dash_html_components / dash_table (which app.py
    # imports) as deprecated re-exports and says so at import time.
    warnings.filterwarnings("ignore", message=r"(?s).*package is deprecated.*", category=UserWarning)
    global _SERVER
    _SERVER = ModelServer(root / MODELS_SUBDIR, threads)
    sys.modules[UPSTREAM_CACHE_MODULE] = _empty_cache_module()
    upstream = importlib.import_module(UPSTREAM_MODULE)
    setattr(upstream, UPSTREAM_TRANSPORT, _SERVER)
    return upstream


def _plain(value: Any) -> Any:
    """JSON-ready form of a value upstream returned (numpy scalars and arrays become Python ones)."""
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    if hasattr(value, "tolist"):
        return value.tolist()
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    return str(value)


def _message(exc: BaseException) -> str:
    """``Type: message`` of the exception upstream raised, whitespace collapsed (RDKit's ``ArgumentError`` spans lines)."""
    text = " ".join(str(exc).split())
    return f"{type(exc).__name__}: {text}" if text else type(exc).__name__


def answer_query(upstream: Any, smiles: str) -> dict[str, Any]:
    """Upstream's ``_process_full_classification`` on one SMILES: its four fields, or ``{"error": ...}``."""
    classify = getattr(upstream, UPSTREAM_CLASSIFY)
    try:
        result = classify(smiles)
    except Exception as exc:  # noqa: BLE001  (upstream's exception is data about that SMILES)
        return {"error": _message(exc)}
    return {
        "pathway_results": _plain(result["pathway_results"]),
        "superclass_results": _plain(result["superclass_results"]),
        "class_results": _plain(result["class_results"]),
        "isglycoside": _plain(result["isglycoside"]),
    }


def run_batch(request: dict[str, Any], upstream: Any = None) -> dict[str, Any]:
    """Answer ``request`` (module docstring) with one loaded upstream module."""
    queries = list(request.get("queries") or [])
    if upstream is None:
        upstream = load_upstream(request["root"], request.get("threads"))
    answers: list[dict[str, Any]] = []
    for index, query in enumerate(queries, start=1):
        answer = answer_query(upstream, str(query["smiles"]))
        answers.append({"key": query["key"], **answer})
        if "error" in answer:
            outcome = f"no answer ({answer['error'][:120]})"
        else:
            outcome = (
                f"{len(answer['pathway_results'])} pathway(s), {len(answer['superclass_results'])} "
                f"superclass(es), {len(answer['class_results'])} class(es)"
            )
        print(f"NPClassifier {index}/{len(queries)}: {outcome}", flush=True)
    return {
        "answers": answers,
        "tensorflow": getattr(_SERVER, "tensorflow_version", None),
        "python": sys.executable,
    }


def main(argv: list[str] | None = None, upstream: Any = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 2:
        print(USAGE, file=sys.stderr)
        return 2
    # Absolute before the import changes the working directory to the clone.
    request_path, response_path = Path(argv[0]).resolve(), Path(argv[1]).resolve()
    try:
        request = json.loads(request_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"cannot read the request {request_path}: {exc}", file=sys.stderr)
        return 2
    try:
        answer = run_batch(request, upstream=upstream)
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
