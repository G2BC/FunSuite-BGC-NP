"""Score proteins with HIT-EC inside ``funsuite-hitec`` by loading upstream's own model class and checkpoint (T471).

What :meth:`funsuite_bgc_np.hitec.HitecDriver.predict` executes with the interpreter of the ``funsuite-hitec``
environment (``FUNSUITE_HITEC_ENV``), as a path and not as a module because that environment carries no funsuite
package::

    python -I -B <this file> <request.json> <response.json>

This file therefore imports nothing of the package: the standard library at module level (so the unit tests can import
the pure functions below without torch), then ``torch`` and upstream's ``model.model`` from the environment and the
installed upstream code directory. ``-I`` (isolated mode) keeps the package directory off ``sys.path`` and ignores
``PYTHON*`` variables, as the launcher already drops them.

HIT-EC (Dumontet et al., *Nat. Commun.* 17:1146, 2026, doi:10.1038/s41467-026-68727-3; code MIT,
https://github.com/datax-lab/HIT-EC tag v2.0.0) is a four-level transformer: one output per EC class at each level of the
EC hierarchy (7, 72, 268 and 4,255 classes), a sigmoid on each. Nothing of the architecture is rewritten here: the
driver imports upstream's ``model.model.Model``, builds it with the configuration ``Demo.ipynb`` of the tag gives for the
released checkpoint, loads the checkpoint's ``state_dict`` and calls ``model(sequence, mode='infer')`` exactly as the demo
does. The preprocessing is upstream's too: its pickled Keras character tokenizer (``utils/tokenizer.pickle``), the
beginning-of-sequence token 22 in front and zero padding to 1,024 positions.

**What FunSuite adds, and labels.**

* *Windowing* (``funsuite-heuristic:hitec-windowing``). The model has 1,024 positions (the token 22 and at most 1,023
  residues), so upstream cannot score a longer protein at all. A protein of more than ``max_tokens`` residues is cut in
  windows of ``max_tokens`` residues every ``stride`` residues, the last one anchored at the C-terminus, each window is
  scored as the demo scores a sequence, and each class keeps its **maximum** probability over the windows
  (:func:`window_starts`, :func:`merge_windows`). A protein that fits is scored whole: one window, upstream's own answer.
* *The threshold.* ``Demo.ipynb`` lists as candidates the level-4 classes whose sigmoid is above 0.4 (``thresh=0.4``,
  ``probs_l4 > thresh``). The driver returns, at every level, the classes whose probability is **strictly above** the
  request's ``min_probability`` and does not decide anything else; which of them is an EC row is the caller's.
* *The names of levels 1 to 3.* The release ships the 4,255 level-4 classes (``utils/label_encoder.pkl``, a
  ``LabelEncoder`` whose classes are sorted) and no table for levels 1 to 3; the classes of those levels are the sorted
  distinct prefixes of the level-4 classes (:func:`level_labels`), and the driver refuses a label table whose counts are not
  the model's heads (7, 72, 268). That this order is the model's own was measured, not assumed (card T471, Outcome).

The request (format :data:`PROTOCOL_VERSION`)::

    {"version": 1, "code_dir": "<third_party/hitec/code>", "checkpoint": "<.../model.ckpt>",
     "sequences": [{"id": "<key>", "sequence": "<residues>"}, ...], "min_probability": 0.4,
     "max_tokens": 1023, "stride": 512, "batch_size": 8, "threads": 4}

and the answer lists, for each sequence, how many windows were scored and, per level, the classes above the threshold with
the probability of each class's chain of prefixes (``chain``: the probability of its level-1, level-2, ... ancestors, the
class itself last). Any exception ends the batch (exit status 1, no answer written), reported by the launcher with this
process's output.
"""

from __future__ import annotations

import json
import sys
import time
import traceback
import warnings
from collections.abc import Callable
from pathlib import Path
from typing import Any

USAGE = "usage: python -I -B hitec_driver.py <request.json> <response.json>"

#: Version of the request/answer format, written into the request by the launcher and echoed in the answer.
PROTOCOL_VERSION = 1

#: The configuration ``Demo.ipynb`` of tag v2.0.0 builds the released checkpoint with (``ah``: attention heads, ``dr``:
#: dropout, ``beta``: the weight of the global head against the four local heads, ``output_dims``: the classes of the four
#: levels). ``Model(config)`` also defaults ``dimension=1024`` and ``vocab_size=23``.
MODEL_CONFIG: dict[str, Any] = {"ah": 2, "dr": 0.1, "beta": 0.59, "output_dims": [7, 72, 268, 4255]}
LEVEL_SIZES: tuple[int, ...] = (7, 72, 268, 4255)
#: The input has 1,024 positions: the beginning-of-sequence token and at most this many residues (``Demo.ipynb``).
MODEL_POSITIONS = 1024
BOS_TOKEN = 22
PAD_TOKEN = 0
#: The files of the upstream code directory the driver reads, relative to it.
MODEL_SOURCE = "model/model.py"
TOKENIZER_FILE = "utils/tokenizer.pickle"
LABEL_ENCODER_FILE = "utils/label_encoder.pkl"
#: The module upstream's ``Demo.ipynb`` imports the class from (``from model.model import Model``).
MODEL_MODULE = "model.model"


class BatchError(RuntimeError):
    """The batch cannot be answered (a refusal, not a prediction)."""


# --------------------------------------------------------------------------------------------------------------------
# Pure functions (no torch): windowing, labels, the merge of windows, the answer of one protein

def window_starts(n_tokens: int, max_tokens: int, stride: int) -> list[int]:
    """The 0-based starts of the windows of a protein of ``n_tokens`` residues.

    A protein of at most ``max_tokens`` residues is one window (start 0). A longer one has a window of ``max_tokens``
    residues every ``stride`` residues from the N-terminus and a last window that ends at the C-terminus
    (``n_tokens - max_tokens``), never listed twice: the first and last windows always cover the ends.
    """
    if max_tokens < 1 or stride < 1:
        raise ValueError("max_tokens and stride are positive")
    if n_tokens <= max_tokens:
        return [0]
    last = n_tokens - max_tokens
    starts = list(range(0, last, stride))
    starts.append(last)
    return starts


def level_labels(level4_classes: list[str]) -> list[list[str]]:
    """The class names of the four levels: the sorted distinct prefixes of the level-4 classes (``'1'``, ``'1.1'``,
    ``'1.1.1'``) and the level-4 classes as the label encoder lists them (already sorted). Refused when the counts are not
    :data:`LEVEL_SIZES` (the heads of the released checkpoint)."""
    classes = [str(c) for c in level4_classes]
    if any(len(c.split(".")) != 4 for c in classes):
        raise BatchError("the label encoder holds a class that is not a four-part EC number")
    if classes != sorted(classes):
        raise BatchError("the label encoder's classes are not sorted: the prefixes of levels 1 to 3 could not be ordered")
    levels = [sorted({".".join(c.split(".")[:depth]) for c in classes}) for depth in (1, 2, 3)]
    levels.append(classes)
    counts = tuple(len(level) for level in levels)
    if counts != LEVEL_SIZES:
        raise BatchError(f"the label encoder gives {counts} classes at levels 1 to 4, the checkpoint's heads are {LEVEL_SIZES}")
    return levels


def merge_windows(per_window: list[list[float]]) -> list[float]:
    """The per-class **maximum** over the windows' probability vectors (a protein of one window is its own answer)."""
    if not per_window:
        raise ValueError("a protein has at least one window")
    if len(per_window) == 1:
        return list(per_window[0])
    return [max(values) for values in zip(*per_window, strict=True)]


def protein_levels(
    probabilities: list[float], labels: list[list[str]], min_probability: float
) -> dict[str, list[dict[str, Any]]]:
    """The classes of each level whose probability is **strictly above** ``min_probability`` (the demo's
    ``probs_l4 > thresh``), by decreasing probability then name, each with the probabilities of its chain of ancestors.

    ``probabilities`` is the 4,602-value vector of one protein (levels 1 to 4 concatenated, as the model gives them).
    """
    offsets = [0]
    for size in LEVEL_SIZES[:-1]:
        offsets.append(offsets[-1] + size)
    index = [{name: position for position, name in enumerate(level)} for level in labels]
    answer: dict[str, list[dict[str, Any]]] = {}
    for level, (start, names) in enumerate(zip(offsets, labels, strict=True), start=1):
        found = []
        for position, name in enumerate(names):
            value = probabilities[start + position]
            if value > min_probability:
                chain = []
                for depth in range(1, level + 1):
                    prefix = ".".join(name.split(".")[:depth])
                    chain.append(probabilities[offsets[depth - 1] + index[depth - 1][prefix]])
                found.append({"ec": name, "probability": value, "chain": chain})
        found.sort(key=lambda item: (-item["probability"], item["ec"]))
        answer[str(level)] = found
    return answer


# --------------------------------------------------------------------------------------------------------------------
# The model (torch, upstream's code)

def load_upstream(request: dict[str, Any]) -> tuple[Any, Any, list[list[str]]]:
    """``(model, tokenizer, labels)``: upstream's ``Model`` with the released checkpoint's ``state_dict`` loaded and in
    evaluation mode (the demo's cell), upstream's pickled tokenizer and the four levels' class names."""
    import pickle

    import torch

    code_dir = Path(request["code_dir"])
    checkpoint = Path(request["checkpoint"])
    for path in (code_dir / MODEL_SOURCE, code_dir / TOKENIZER_FILE, code_dir / LABEL_ENCODER_FILE, checkpoint):
        if not path.is_file():
            raise BatchError(f"{path} does not exist: 'funsuite setup --tools hitec' installs it")
    sys.path.insert(0, str(code_dir))
    try:
        from model.model import Model  # upstream's module, unchanged
    finally:
        sys.path.remove(str(code_dir))
    # The checkpoint is a Lightning file: its callbacks are pickled with it, so torch >= 2.6 needs weights_only=False. The
    # file is the release asset pinned by size and sha256 at setup and verified by the launcher before this process starts.
    state = torch.load(checkpoint, map_location=torch.device("cpu"), weights_only=False)["state_dict"]
    model = Model(dict(MODEL_CONFIG))
    model.load_state_dict(state)
    model.eval()
    with open(code_dir / TOKENIZER_FILE, "rb") as handle:
        tokenizer = pickle.load(handle)  # noqa: S301  (upstream's pickle, pinned by sha256 at setup)
    with warnings.catch_warnings():
        # The label encoder was pickled with scikit-learn 1.5.1; its one attribute, the sorted ``classes_``, is read as it is
        # and checked by level_labels.
        warnings.simplefilter("ignore", UserWarning)
        with open(code_dir / LABEL_ENCODER_FILE, "rb") as handle:
            encoder = pickle.load(handle)  # noqa: S301
    return model, tokenizer, level_labels([str(c) for c in encoder.classes_])


def tokenize(tokenizer: Any, sequence: str) -> list[int]:
    """Upstream's tokenization of one sequence: its Keras character tokenizer (a residue it does not know, such as ``U``
    or ``*``, is dropped, as in the demo)."""
    return list(tokenizer.texts_to_sequences([sequence])[0])


def model_input(tokens: list[int]) -> list[int]:
    """The demo's input row: the beginning-of-sequence token, the residues and zeros up to 1,024 positions."""
    row = [BOS_TOKEN, *tokens]
    if len(row) > MODEL_POSITIONS:
        raise BatchError(f"{len(row)} positions do not fit the model's {MODEL_POSITIONS}: the caller windows first")
    return row + [PAD_TOKEN] * (MODEL_POSITIONS - len(row))


def score_windows(model: Any, rows: list[list[int]], batch_size: int) -> list[list[float]]:
    """The 4,602 sigmoid probabilities of each input row, in order (``torch.sigmoid(model(batch, mode='infer'))``)."""
    import torch

    probabilities: list[list[float]] = []
    with torch.no_grad():
        for begin in range(0, len(rows), batch_size):
            batch = torch.tensor(rows[begin : begin + batch_size], dtype=torch.int32)
            logits = model(batch, mode="infer")
            probabilities.extend(torch.sigmoid(logits).tolist())
    return probabilities


def configure_torch(threads: int) -> str:
    """Set torch's thread pool to the job's allocation and return its version (the one place torch is imported besides the
    model; a test replaces it)."""
    import torch

    torch.set_num_threads(max(threads, 1))
    return str(torch.__version__)


def run_batch(
    request: dict[str, Any],
    *,
    load: Callable[[dict[str, Any]], tuple[Any, Any, list[list[str]]]] | None = None,
    score: Callable[[Any, list[list[int]], int], list[list[float]]] | None = None,
    configure: Callable[[int], str] | None = None,
) -> dict[str, Any]:
    """Answer ``request`` (module docstring) with one loaded model.

    ``load``, ``score`` and ``configure`` default to :func:`load_upstream`, :func:`score_windows` and
    :func:`configure_torch`; the unit tier passes stand-ins for the three, which are the only places torch is used.
    """
    load, score, configure = load or load_upstream, score or score_windows, configure or configure_torch
    version = int(request.get("version", 1))
    if version > PROTOCOL_VERSION:
        raise BatchError(f"the request is format version {version}, this driver speaks up to {PROTOCOL_VERSION}")
    threads = int(request.get("threads") or 1)
    torch_version = configure(threads)
    started = time.monotonic()
    model, tokenizer, labels = load(request)
    min_probability = float(request["min_probability"])
    max_tokens = int(request["max_tokens"])
    stride = int(request["stride"])
    batch_size = max(int(request.get("batch_size") or 1), 1)
    if max_tokens + 1 > MODEL_POSITIONS:
        raise BatchError(f"max_tokens {max_tokens} leaves no room for the beginning-of-sequence token in {MODEL_POSITIONS} positions")
    print(f"HIT-EC loaded in {time.monotonic() - started:.1f} s (torch {torch_version}, {threads} thread(s))", flush=True)
    sequences = list(request["sequences"])
    proteins: list[dict[str, Any]] = []
    scored = 0
    windows_total = 0
    for number, item in enumerate(sequences, start=1):
        tokens = tokenize(tokenizer, str(item["sequence"]))
        entry: dict[str, Any] = {"id": str(item["id"]), "tokens": len(tokens), "n_windows": 0, "levels": None, "skipped": None}
        if not tokens:
            entry["skipped"] = "no residue the HIT-EC tokenizer knows"
            proteins.append(entry)
            continue
        starts = window_starts(len(tokens), max_tokens, stride)
        rows = [model_input(tokens[start : start + max_tokens]) for start in starts]
        merged = merge_windows(score(model, rows, batch_size))
        entry["n_windows"] = len(starts)
        entry["levels"] = protein_levels(merged, labels, min_probability)
        proteins.append(entry)
        scored += 1
        windows_total += len(starts)
        if number % 50 == 0 or number == len(sequences):
            print(f"HIT-EC scored {number} of {len(sequences)} protein(s) ({windows_total} window(s))", flush=True)
    return {
        "version": PROTOCOL_VERSION,
        "torch": torch_version,
        "python": sys.executable,
        "threads": threads,
        "proteins": proteins,
        "proteins_scored": scored,
        "windows": windows_total,
        "wall_time_s": round(time.monotonic() - started, 3),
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
        print(f"HIT-EC driver refused the batch: {exc}", file=sys.stderr)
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
