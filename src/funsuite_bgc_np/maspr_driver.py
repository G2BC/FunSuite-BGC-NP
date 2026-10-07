"""Answer a batch of MASPR queries inside ``funsuite-maspr`` by calling upstream's own predictor (T190).

What :meth:`funsuite_bgc_np.maspr.MasprDriver.ask` executes with the interpreter of the
``funsuite-maspr`` environment (``FUNSUITE_MASPR_ENV``), as a path and not as a module because
that environment carries no funsuite package (upstream pins ``numpy==1.24.3`` /
``pandas==1.4.2`` / ``scikit-learn==1.0.2``, which the package's own requirements exclude)::

    python -I <this file> <request.json> <response.json>

This file therefore imports nothing of the package: the standard library, then ``torch`` and
upstream's own module, both from that environment. ``-I`` (isolated mode) keeps the package
directory off ``sys.path`` and ignores ``PYTHON*`` variables, as the launcher already drops them.

The request names the clone and the queries (format :data:`PROTOCOL_VERSION`)::

    {"version": 2, "root": "<third_party/maspr>", "threads": <CPUs of the job> | null,
     "queries": [{"key": "<opaque>", "sequence": "<protein>", "k": <labels per A-domain>}, ...]}

and the answer holds, in the same order, ``{"key": ..., "predictions": [[label, ...], ...]}`` (one
ranked list per A-domain upstream extracted from the sequence) or ``{"key": ..., "error":
"<detail>"}`` when upstream refused that sequence (for example ``No A-domains found in the input
sequence.``), plus the format version, the device and the interpreter.

**Follow-up queries (T194, version 2).** A query may carry ``"expect": <int>`` and ``"then":
[{"key": ..., "sequence": ..., "k": ...}, ...]``. The process asks the ``then`` queries, in
order, **only when the answer to the query itself is a refusal or ranks a number of A-domains other
than** ``expect``; the answer rows of the follow-ups come right after the query's own, and the query's
row says whether they were asked (``"then_asked": true|false``). That is the whole of the decision
logic in this file, one comparison (:func:`matches`): the caller says how many A-domains it expects
in a protein and which slices of it to try when upstream disagrees, so a sample whose proteins do
not all match is still answered by **one** process (one load of ESM-2 650M), where version 1 needed
a second process for the slices. Which slices exist is chosen by the caller
(``MasprRunner``); a follow-up carries no ``expect`` / ``then`` of its own. A sequence asked twice
in one batch (``k`` included) is answered by upstream once and the answer repeated (the same
sequence ranks the same inside one process: ``tests/test_maspr_real.py``), which is what asking each
distinct sequence once means for a sample whose genes overlap. A request without ``expect`` /
``then`` is a version-1 request and gets the version-1 answers.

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

#: Version of the request/answer format, written into the request by the launcher and echoed in the
#: answer, which the launcher checks. 1 (T190): a flat list of queries, one answer row each, in
#: order, no ``version`` key. 2 (T194): a query may carry ``expect`` and ``then`` (module docstring).
#: A request of a version above this one is refused (a driver older than its caller).
PROTOCOL_VERSION = 2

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


def matches(answer: dict[str, Any], expect: int) -> bool:
    """True when upstream ranked exactly ``expect`` A-domains: the follow-up queries are then not asked.

    A refusal (``{"error": ...}``) never matches, and neither does any other number of rankings
    (``MasprRunner._whole_protein_rankings`` states the same rule from the other side).
    """
    return "predictions" in answer and len(answer["predictions"]) == int(expect)


def describe(answer: dict[str, Any]) -> str:
    if "predictions" in answer:
        return f"{len(answer['predictions'])} A-domain(s) ranked"
    return f"no call ({answer['error']!r})"


def run_batch(request: dict[str, Any], upstream: Any = None) -> dict[str, Any]:
    """Answer ``request`` (module docstring) with one loaded upstream module."""
    version = int(request.get("version", 1))
    if version > PROTOCOL_VERSION:
        raise ValueError(
            f"the request is format version {version}, this driver speaks up to {PROTOCOL_VERSION}"
        )
    queries = list(request.get("queries") or [])
    if upstream is None:
        upstream = load_upstream(request["root"], request.get("threads"))
    answers: list[dict[str, Any]] = []
    #: upstream's answer per (sequence, k): a sequence asked twice is answered once
    asked: dict[tuple[str, int], dict[str, Any]] = {}
    calls = 0

    def ask(query: dict[str, Any], label: str) -> dict[str, Any]:
        nonlocal calls
        sequence, k = str(query["sequence"]), int(query["k"])
        known = (sequence, k) in asked
        if not known:
            calls += 1
            asked[(sequence, k)] = answer_query(upstream, sequence, k)
        answer = asked[(sequence, k)]
        again = ", answered above" if known else ""
        print(f"MASPR {label} ({len(sequence)} aa): {describe(answer)}{again}", flush=True)
        return answer

    skipped = 0
    for index, query in enumerate(queries, start=1):
        answer = ask(query, f"{index}/{len(queries)}")
        row: dict[str, Any] = {"key": query["key"], **answer}
        follow_ups = list(query.get("then") or [])
        needed = False
        if follow_ups:
            if "expect" not in query:
                raise ValueError(f"query {query['key']!r} has follow-up queries and no 'expect'")
            needed = not matches(answer, query["expect"])
            row["then_asked"] = needed
            verdict = (
                f"asking {len(follow_ups)} follow-up(s)"
                if needed
                else f"{len(follow_ups)} follow-up(s) not needed"
            )
            print(f"MASPR {index}/{len(queries)} expected {query['expect']}: {verdict}", flush=True)
        answers.append(row)
        if needed:
            for number, follow_up in enumerate(follow_ups, start=1):
                label = f"{index}/{len(queries)} follow-up {number}/{len(follow_ups)}"
                answers.append({"key": follow_up["key"], **ask(follow_up, label)})
        else:
            skipped += len(follow_ups)
    print(f"MASPR: {calls} upstream call(s), {skipped} follow-up(s) not needed", flush=True)
    device = getattr(getattr(upstream, UPSTREAM_MODEL_OBJECT, None), "device", None)
    return {
        "version": PROTOCOL_VERSION,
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
