"""Score a batch of regions with BGC-MAC / BGC-MAP inside ``funsuite-bgc-mac-map`` (T85).

What :func:`funsuite_bgc_np.bgc_mac_map.run_bgc_mac_map_batch` executes with that environment's
interpreter (``FUNSUITE_BGC_MAC_MAP_ENV``), once per sample::

    python -m funsuite_bgc_np.bgc_mac_map_driver <request.json> <response.json>

The request names the regions to classify and the (region, SMILES) pairs to score::

    {"mac": {"<key>": "<region.gbk>", ...},
     "map": {"<key>": {"gbk": "<region.gbk>", "smiles": ["<SMILES>", ...]}, ...},
     "cache_dir": "<ESM cache dir>" | null,
     "threads": <CPUs of the job> | null}

``threads`` is the job's allocation (T100): the runner sets torch's thread pool to it (null:
every available CPU).

One :class:`~funsuite_bgc_np.bgc_mac_map.BgcMacMapRunner` serves the whole batch: ESM-2 650M and
each ensemble the batch needs are md5-verified and loaded once, before the first region, and a
region's ESM-2 embedding is reused when it is both classified and matched. Every score is what
the runner returns (upstream featurisation, datasets, collate functions and predictors; see
:mod:`funsuite_bgc_np.bgc_mac_map`); nothing is computed here. The answer holds, per key,
``{"result": <predict_class dict | match_products list>}`` or, when upstream raised for that
region, ``{"error": "<ExceptionType>: <message>"}``, plus the upstream commit, the device and the
interpreter. A failure that concerns the whole batch (the runner or a model cannot be loaded)
exits with status 1 and writes no answer; the caller records it.
"""

from __future__ import annotations

import json
import os
import sys
import traceback
from pathlib import Path
from typing import Any

from .bgc_mac_map import BgcMacMapRunner

USAGE = "usage: python -m funsuite_bgc_np.bgc_mac_map_driver <request.json> <response.json>"


def _error(exc: BaseException) -> dict[str, str]:
    return {"error": f"{type(exc).__name__}: {exc}"}


def run_batch(request: dict[str, Any], runner: Any = None) -> dict[str, Any]:
    """Answer ``request`` (module docstring) with one runner; per-region failures are recorded."""
    mac_jobs: dict[str, str] = dict(request.get("mac") or {})
    map_jobs: dict[str, dict[str, Any]] = dict(request.get("map") or {})
    cache_dir = request.get("cache_dir") or None
    runner = runner or BgcMacMapRunner(lazy_load=True, threads=request.get("threads"))

    # Everything the batch needs is loaded (and md5-verified) once, up front: a model that cannot
    # be loaded fails the whole batch here instead of once per region.
    if mac_jobs or map_jobs:
        runner.load_esm_model()
    if mac_jobs:
        runner.load_mac_ensemble()
    if map_jobs:
        runner.load_map_ensemble()

    answer: dict[str, Any] = {"mac": {}, "map": {}}
    for index, (key, gbk) in enumerate(mac_jobs.items(), start=1):
        try:
            result = runner.predict_class(gbk, cache_dir=cache_dir)
        except Exception as exc:  # noqa: BLE001  (returned to the caller, which records it)
            answer["mac"][key] = _error(exc)
            print(f"BGC-MAC {index}/{len(mac_jobs)} {Path(gbk).name}: failed ({_error(exc)['error']})", flush=True)
            continue
        answer["mac"][key] = {"result": result}
        print(f"BGC-MAC {index}/{len(mac_jobs)} {Path(gbk).name}: {result.get('top_class')}", flush=True)
    for index, (key, job) in enumerate(map_jobs.items(), start=1):
        gbk, smiles = job["gbk"], list(job.get("smiles") or [])
        try:
            results = runner.match_products(gbk, smiles, cache_dir=cache_dir)
        except Exception as exc:  # noqa: BLE001  (returned to the caller, which records it)
            answer["map"][key] = _error(exc)
            print(f"BGC-MAP {index}/{len(map_jobs)} {Path(gbk).name}: failed ({_error(exc)['error']})", flush=True)
            continue
        answer["map"][key] = {"result": results}
        scores = ", ".join(str(r.get("match_score")) for r in results)
        print(f"BGC-MAP {index}/{len(map_jobs)} {Path(gbk).name}: {scores}", flush=True)
    answer["upstream_commit"] = getattr(runner, "upstream_commit", None)
    device = getattr(runner, "device", None)
    answer["device"] = getattr(device, "type", None)
    answer["python"] = sys.executable
    return answer


def main(argv: list[str] | None = None, runner: Any = None) -> int:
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
        answer = run_batch(request, runner=runner)
    except Exception:  # noqa: BLE001  (the whole batch failed: reported by the exit status)
        traceback.print_exc()
        return 1
    partial = response_path.with_name(response_path.name + ".part")
    partial.write_text(json.dumps(answer), encoding="utf-8")
    os.replace(partial, response_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
