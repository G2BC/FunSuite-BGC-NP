"""Answer one DeepLoc 2.1 batch inside ``funsuite-deeploc2`` by calling the user's own copy (T293).

What :meth:`funsuite_bgc_np.deeploc2.DeepLoc2Driver.predict` executes with the interpreter of the
``funsuite-deeploc2`` environment (``FUNSUITE_DEEPLOC2_ENV``), as a path and not as a module because that
environment carries no funsuite package::

    python -I -B <this file> <request.json> <response.json>

This file therefore imports nothing of the package. ``-I`` keeps the package directory off ``sys.path``
and ignores ``PYTHON*`` variables; ``-B`` writes no ``__pycache__`` into the installed copy, whose files
the manifest pins.

The request (format :data:`PROTOCOL_VERSION`)::

    {"version": 1, "package_dir": "<third_party/deeploc2>", "fasta": "<proteins.fasta>",
     "output_dir": "<empty directory>", "model": "Fast", "threads": <int>,
     "hub_checkpoints": "<torch hub>/checkpoints", "esm_files": ["esm1b_t33_650M_UR50S.pt", ...]}

**What is called.** The package directory the user installed is put first on ``sys.path`` and upstream's
``DeepLoc2.deeploc2.main`` (the function its ``deeploc2`` command runs after parsing ``-f``, ``-o``, ``-m``,
``-p`` and ``-d``) is called with those five arguments: the FASTA, the output directory, the ``Fast``
model, no attention plots and the ``cpu`` device. Reading the FASTA, the ESM-1b embedding, the five
classifier folds, the thresholds and the result table are upstream's, executed in this process; nothing of
them is copied or rewritten here, and nothing of the package is modified. Upstream writes one
``results_<timestamp>.csv`` into the output directory, which the answer names.

**What is not called.** The ``Accurate`` model (ProtT5-XL-UniRef50) would fetch its weights from Hugging
Face the first time it runs: the driver refuses it. The Fast model's ESM-1b weights are loaded by
fair-esm from torch's hub cache, where ``funsuite setup`` put them; the driver checks they are there
first (and that this interpreter's ``torch.hub.get_dir()`` is the cache FunSuite verified), so upstream
never reaches a download, and sets ``HF_HUB_OFFLINE`` / ``TRANSFORMERS_OFFLINE`` before the import.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from pathlib import Path
from typing import Any

USAGE = "usage: python -I -B deeploc2_driver.py <request.json> <response.json>"

#: Version of the request/answer format, written into the request by the launcher and echoed in the answer.
PROTOCOL_VERSION = 1

#: The model the driver runs: upstream's ``-m Fast`` (ESM-1b). ``Accurate`` is refused (module docstring).
MODEL = "Fast"

#: Distributions whose versions the answer records.
VERSION_DISTRIBUTIONS = ("torch", "fair-esm", "pytorch-lightning", "transformers", "numpy", "pandas")


class BatchError(RuntimeError):
    """The batch cannot be answered (a refusal, not a prediction)."""


def _versions() -> dict[str, str | None]:
    import importlib.metadata

    found: dict[str, str | None] = {}
    for name in VERSION_DISTRIBUTIONS:
        try:
            found[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            found[name] = None
    return found


def run_batch(request: dict[str, Any]) -> dict[str, Any]:
    """Answer ``request`` (module docstring) by calling upstream's ``main`` once."""
    version = int(request.get("version", 1))
    if version > PROTOCOL_VERSION:
        raise BatchError(f"the request is format version {version}, this driver speaks up to {PROTOCOL_VERSION}")
    if request.get("model") != MODEL:
        raise BatchError(
            f"model {request.get('model')!r} refused: only DeepLoc 2.1's Fast model (ESM-1b) is installed; "
            "the Accurate model would download ProtT5 at run time"
        )
    package_dir = Path(request["package_dir"]).resolve()
    if not (package_dir / "DeepLoc2" / "deeploc2.py").is_file():
        raise BatchError(f"{package_dir} holds no DeepLoc2/deeploc2.py: 'funsuite setup --tools deeploc2' installs it")
    output_dir = Path(request["output_dir"])
    output_dir.mkdir(parents=True, exist_ok=True)
    if any(output_dir.iterdir()):
        raise BatchError(f"{output_dir} is not empty")

    # Offline before anything imports transformers or huggingface_hub (the Fast model needs neither).
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    import torch

    hub_checkpoints = Path(torch.hub.get_dir()) / "checkpoints"
    if hub_checkpoints.resolve() != Path(request["hub_checkpoints"]).resolve():
        raise BatchError(
            f"torch reads its hub cache from {hub_checkpoints}, not {request['hub_checkpoints']} where FunSuite "
            "verified the ESM-1b weights (TORCH_HOME / XDG_CACHE_HOME differ between the two processes)"
        )
    for name in request["esm_files"]:
        if not (hub_checkpoints / name).is_file():
            raise BatchError(
                f"{hub_checkpoints / name} is missing: fair-esm would download it now, which a run never does; "
                "'funsuite setup --tools deeploc2' fetches it"
            )
    threads = int(request.get("threads") or 1)
    torch.set_num_threads(threads)

    sys.path.insert(0, str(package_dir))
    from DeepLoc2 import deeploc2 as upstream

    if Path(upstream.__file__).resolve().parent != (package_dir / "DeepLoc2").resolve():
        raise BatchError(f"imported {upstream.__file__}, not the installed copy in {package_dir}")
    args = argparse.Namespace(
        fasta=str(request["fasta"]),
        output=str(output_dir),
        model=MODEL,
        plot=False,
        device="cpu",
    )
    upstream.main(args)
    tables = sorted(output_dir.glob("results_*.csv"))
    if len(tables) != 1:
        raise BatchError(f"upstream wrote {len(tables)} results_*.csv file(s) in {output_dir}, expected 1")
    print(f"DeepLoc 2.1 ({MODEL}): {tables[0].name} written on {threads} thread(s)", flush=True)
    return {
        "version": PROTOCOL_VERSION,
        "model": MODEL,
        "results_csv": tables[0].name,
        "versions": _versions(),
        "torch_threads": torch.get_num_threads(),
        "python": sys.executable,
        "upstream_module": str(Path(upstream.__file__).resolve()),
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
        print(f"DeepLoc 2.1 driver refused the batch: {exc}", file=sys.stderr)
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
