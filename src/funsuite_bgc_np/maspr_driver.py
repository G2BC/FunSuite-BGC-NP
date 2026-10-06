"""Answer a batch of MASPR queries inside ``funsuite-maspr`` by calling upstream's own predictor (T190).

What :meth:`funsuite_bgc_np.maspr.MasprDriver.predict_many` executes with the interpreter of the
``funsuite-maspr`` environment (``FUNSUITE_MASPR_ENV``), as a path and not as a module because
that environment carries no funsuite package (upstream pins ``numpy==1.24.3`` /
``pandas==1.4.2`` / ``scikit-learn==1.0.2``, which the package's own requirements exclude)::

    python -I <this file> <request.json> <response.json>

This file therefore imports nothing of the package: the standard library, then ``torch`` and
upstream's own module, both from that environment. ``-I`` (isolated mode) keeps the package
directory off ``sys.path`` and ignores ``PYTHON*`` variables, as the launcher already drops them.

The request names the clone and the queries::

    {"root": "<third_party/maspr>", "threads": <CPUs of the job> | null,
     "queries": [{"key": "<opaque>", "sequence": "<protein>", "k": <labels per A-domain>}, ...]}

and the answer holds, in the same order, ``{"key": ..., "predictions": [[label, ...], ...]}`` (one
ranked list per A-domain upstream extracted from the sequence) or ``{"key": ..., "error":
"<detail>"}`` when upstream refused that sequence (for example ``No A-domains found in the input
sequence.``), plus the device and the interpreter.

**What is called.** ``maspr_server.py`` at the pinned commit is a FastAPI module whose import
loads ESM-2 650M and ``maspr_model.pt`` once (``maspr_model = MASPR()``, line 152) and defines one
route, ``predict(request: PredictionRequest)`` (line 163), whose body calls
``maspr_model.predict(sequence, k)`` and answers ``PredictionResponse(predictions=...)`` or raises
``HTTPException(500, detail=str(e))``. Importing it starts no server and opens no port (``app =
FastAPI()`` only builds an object nobody serves); the route is a plain function, so this driver
imports the module and *calls that function* with the request model upstream defines. The A-domain
extraction (the bundled ``aden_predict`` binary), the ESM-2 embeddings of the ten Stachelhaus
residues, the nearest neighbours in fingerprint space, the ranking and the error messages are
upstream's, executed in this process; nothing of them is copied or rewritten here, and the
``detail`` of an ``HTTPException`` is returned verbatim, never reworded. A query upstream refuses
is data about that sequence; any other exception ends the batch (exit status 1, no answer
written), as an unreachable server ended the run.

Upstream opens ``./maspr_model.pt`` and runs ``./aden_predict`` or ``./osx_aden_predict`` by
relative path, so the process changes directory to the clone before importing it.
"""

from __future__ import annotations

import json
import os
import sys
import traceback
from pathlib import Path
from typing import Any

USAGE = "usage: python -I maspr_driver.py <request.json> <response.json>"

#: What the driver needs from upstream's module, read by the pre-flight without importing it
#: (``maspr.upstream_entry_problem``): the route function, its request model and the model object.
UPSTREAM_MODULE = "maspr_server"
UPSTREAM_ROUTE = "predict"
UPSTREAM_REQUEST_MODEL = "PredictionRequest"
UPSTREAM_MODEL_OBJECT = "maspr_model"


def load_upstream(root: str | Path, threads: int | None = None) -> Any:
    """Import ``maspr_server`` from the clone ``root``: ESM-2 650M and the model load here, once.

    The working directory becomes ``root`` (upstream's relative paths) and ``root`` leads
    ``sys.path``. ``threads`` is the job's allocation for torch's own pool (``None``: torch's
    default, which is every CPU).
    """
    root = Path(root).resolve()
    os.chdir(root)
    sys.path.insert(0, str(root))
    if threads:
        import torch

        torch.set_num_threads(int(threads))
    import maspr_server  # upstream's module: starts nothing, loads the model at import

    return maspr_server


def answer_query(upstream: Any, sequence: str, k: int) -> dict[str, Any]:
    """Upstream's route on one sequence: ``{"predictions": ...}`` or ``{"error": <its detail>}``."""
    route = getattr(upstream, UPSTREAM_ROUTE)
    request = getattr(upstream, UPSTREAM_REQUEST_MODEL)(sequence=sequence, k=int(k))
    try:
        response = route(request)
    except upstream.HTTPException as exc:
        return {"error": str(exc.detail)}
    return {"predictions": [[str(label) for label in ranking] for ranking in response.predictions]}


def run_batch(request: dict[str, Any], upstream: Any = None) -> dict[str, Any]:
    """Answer ``request`` (module docstring) with one loaded upstream module."""
    queries = list(request.get("queries") or [])
    if upstream is None:
        upstream = load_upstream(request["root"], request.get("threads"))
    answers: list[dict[str, Any]] = []
    for index, query in enumerate(queries, start=1):
        answer = answer_query(upstream, str(query["sequence"]), int(query["k"]))
        answers.append({"key": query["key"], **answer})
        length = len(str(query["sequence"]))
        if "predictions" in answer:
            outcome = f"{len(answer['predictions'])} A-domain(s) ranked"
        else:
            outcome = f"no call ({answer['error']!r})"
        print(f"MASPR {index}/{len(queries)} ({length} aa): {outcome}", flush=True)
    device = getattr(getattr(upstream, UPSTREAM_MODEL_OBJECT, None), "device", None)
    return {
        "answers": answers,
        "device": getattr(device, "type", None),
        "python": sys.executable,
    }


def main(argv: list[str] | None = None, upstream: Any = None) -> int:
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
