"""Score proteins with ConTP inside ``funsuite-contp`` by loading upstream's own model class and released tensors (T540).

What :meth:`funsuite_bgc_np.contp.ContpDriver.predict` executes with the interpreter of the ``funsuite-contp`` environment
(``FUNSUITE_CONTP_ENV``), as a path and not as a module because that environment carries no funsuite package::

    python -I -B <this file> <request.json> <response.json>

This file imports nothing of the package: the standard library at module level (so the unit tests can import the pure functions
below without torch), then ``torch``, ``numpy`` and fair-esm from the environment and upstream's ``model/ConTP.py`` from the
installed ConTP directory. ``-I`` (isolated mode) keeps the package directory off ``sys.path`` and ignores ``PYTHON*`` variables.

ConTP (Feng, He, ..., Gao, *Communications Biology*, 2026, doi:10.1038/s42003-026-11044-8; https://github.com/Wonka1999/ConTP, tag
``v1.0.0``) embeds a protein as the mean over its residues of the last layer of ESM-2 650M, projects it with a three-layer MLP
(``model.ConTP.ConTP``) and compares it with the class prototypes of the task: the nearest of the 70 substrate prototypes (a
multi-label call from the softmax of the negative distances) and the nearest of the 1,064 TC prototypes. Nothing of that is
rewritten here: the driver imports upstream's ``ConTP`` class and calls its ``forward`` and ``find_nearest_cluster`` (the
distance is ``torch.cdist`` between the L2-normalised vectors), loads the released checkpoints' weights and the released class
prototypes, and embeds with fair-esm's own ``load_model_and_alphabet_local`` and the mean of ``representations[33][1 : len + 1]``
(upstream's ``ESMWrapper.forward``). What it adds is stated: the **checkpoint loader** (a Lightning file whose only non-tensor
objects are inert ``omegaconf`` containers of the hyper-parameters, read by an unpickler that allows nothing else: no arbitrary
code runs), the **device choice**, the **ceiling** on the length (a protein longer than ``max_residues`` is ``not_assessed``,
never scored and never given a distance) and a protein with a residue the ESM-2 alphabet does not know is ``not_assessed`` too.
The driver decides no call: it returns the distances and the probabilities, and the caller applies its cut-off.

The request (format :data:`PROTOCOL_VERSION`)::

    {"version": 1, "contp_dir": "<third_party/contp>", "hub_checkpoints": "<torch hub>/checkpoints", "esm_model": "esm2_t33_650M_UR50D",
     "esm_layer": 33, "esm_files": [...], "device": "auto", "threads": 4, "max_residues": 2000, "batch_tokens": 6000,
     "top_substrates": 5, "top_tc": 2, "sequences": [{"id": "<key>", "sequence": "<residues>"}, ...]}

and the answer lists, for each sequence in order, ``status`` (``scored`` or ``not_assessed`` with a ``reason``), its ``length``,
``tc`` (the nearest ``top_tc`` TC prototypes: ``tcid``, its family, name and description from the label map, and the
``distance``) and ``substrates`` (the ``top_substrates`` highest probabilities of ``softmax(-distance)``, with the distance).
Any exception ends the batch (exit status 1, no answer written), reported by the launcher with this process's output.
"""

from __future__ import annotations

import csv
import json
import pickle
import sys
import time
import traceback
import warnings
from collections.abc import Callable
from pathlib import Path
from typing import Any

USAGE = "usage: python -I -B contp_driver.py <request.json> <response.json>"

#: Version of the request/answer format, written into the request by the launcher and echoed in the answer.
PROTOCOL_VERSION = 1

#: The files of the ConTP directory the driver reads, by their repository path (the launcher verifies each by size and sha256).
MODEL_SOURCE = "model/ConTP.py"
CHECKPOINTS = {
    "substrate": "ckpt/lightning_logs/substrate/checkpoints/last.ckpt",
    "tc": "ckpt/lightning_logs/tc/checkpoints/last.ckpt",
}
PROTOTYPES = {"substrate": "temp/inference_substrate/class_embeddings.pth", "tc": "temp/inference_tc/class_embeddings.pth"}
SELECT_CLUSTER = {"substrate": "temp/inference_substrate/select_cluster.npy", "tc": "temp/inference_tc/select_cluster.npy"}
LABELS = {"substrate": "data/substrate_mapping.csv", "tc": "data/tc_mapping.csv"}
#: The sizes the released heads have (checked after loading: a different file is refused, not adapted to).
HEAD_SHAPES = {"substrate": (70, 320), "tc": (1064, 320)}
DEVICES = ("auto", "cpu", "mps", "cuda")


class BatchError(RuntimeError):
    """The batch cannot be answered (a refusal, not a prediction)."""


# --------------------------------------------------------------------------------------------------------------------
# Pure functions (no torch)

#: The codes of the reasons a protein is not assessed (``reason_code`` of an entry): the summary counts by them.
NOT_ASSESSED_CODES = ("empty", "too_long", "unknown_residue")


def not_assessed_reason(sequence: str, max_residues: int, alphabet: set[str] | None) -> tuple[str, str] | None:
    """``(code, why)`` for a sequence that is not scored, or ``None`` when it is: empty, longer than ``max_residues``, or a residue the
    ESM-2 alphabet (``alphabet``: its letters, or ``None`` when not known yet) does not know. Never a guess: such a protein gets no
    distance."""
    if not sequence:
        return "empty", "the protein has no residue"
    if len(sequence) > max_residues:
        return "too_long", (
            f"the protein has {len(sequence)} residues, more than the ceiling of {max_residues} (ConTP's training sequences have at most 1,049)"
        )
    if alphabet is not None:
        unknown = sorted({letter for letter in sequence if letter not in alphabet})
        if unknown:
            return "unknown_residue", f"the sequence has residue letters the ESM-2 alphabet does not know: {''.join(unknown)}"
    return None


def batches(lengths: list[int], batch_tokens: int) -> list[list[int]]:
    """Indices of ``lengths`` in batches of similar length: sorted by length, a batch closed when its padded size (the longest
    sequence plus the two special tokens, times the count) would pass ``batch_tokens``; a sequence over the budget is a batch of one."""
    order = sorted(range(len(lengths)), key=lambda i: (lengths[i], i))
    result: list[list[int]] = []
    current: list[int] = []
    for index in order:
        width = lengths[index] + 2
        if current and (len(current) + 1) * width > batch_tokens:
            result.append(current)
            current = []
        current.append(index)
    if current:
        result.append(current)
    return result


def softmax_negative(distances: list[float]) -> list[float]:
    """``softmax(-distance)`` of one protein's distances to the class prototypes (upstream's substrate rule reads these)."""
    import math

    shifted = [-value for value in distances]
    top = max(shifted)
    exps = [math.exp(value - top) for value in shifted]
    total = sum(exps)
    return [value / total for value in exps]


def label_table(path: Path, columns: tuple[str, ...]) -> dict[int, dict[str, str]]:
    """The label map of a task by class id (``id`` column): the named columns of each row."""
    with path.open(encoding="utf-8", newline="") as handle:
        table = {int(row["id"]): {column: str(row.get(column) or "").strip() for column in columns} for row in csv.DictReader(handle)}
    if not table:
        raise BatchError(f"{path} holds no label")
    return table


# --------------------------------------------------------------------------------------------------------------------
# The checkpoint (a Lightning pickle read without running code)

_ALLOWED_GLOBALS = {
    ("collections", "OrderedDict"),
    ("collections", "defaultdict"),
    ("torch._utils", "_rebuild_tensor_v2"),
    ("torch", "FloatStorage"),
    ("typing", "Any"),
    ("builtins", "dict"),
    ("__builtin__", "dict"),
}


class _Inert:
    """Stands for an ``omegaconf`` container of the checkpoint's hyper-parameters: it keeps nothing and does nothing."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        pass

    def __setstate__(self, state: Any) -> None:
        self.state = state


class _RestrictedUnpickler(pickle.Unpickler):
    def find_class(self, module: str, name: str) -> Any:
        if (module, name) in _ALLOWED_GLOBALS:
            return super().find_class(module, name)
        if module.startswith("omegaconf."):
            return _Inert
        raise pickle.UnpicklingError(f"the checkpoint refers to {module}.{name}, which this reader does not allow")


class _PickleModule:
    """What ``torch.load(pickle_module=...)`` needs: an ``Unpickler`` and a ``load``, here the restricted ones."""

    __name__ = "pickle"
    Unpickler = _RestrictedUnpickler

    @staticmethod
    def load(handle: Any, **kwargs: Any) -> Any:
        return _RestrictedUnpickler(handle, **kwargs).load()


def read_checkpoint(path: Path) -> dict[str, Any]:
    """The ``state_dict`` of a released ConTP checkpoint, read by the restricted unpickler (any other object is refused)."""
    import torch

    try:
        checkpoint = torch.load(path, map_location="cpu", weights_only=False, pickle_module=_PickleModule)
    except pickle.UnpicklingError as exc:
        raise BatchError(f"{path} is not the checkpoint that was pinned: {exc}") from exc
    state = checkpoint.get("state_dict") if isinstance(checkpoint, dict) else None
    if not isinstance(state, dict):
        raise BatchError(f"{path} has no state_dict")
    return {key[len("model.") :]: value for key, value in state.items() if key.startswith("model.")}


# --------------------------------------------------------------------------------------------------------------------
# The models (torch, upstream's code)

def choose_device(requested: str) -> str:
    """``auto``: CUDA when there is one, else Apple's MPS, else the CPU; an explicit device that is not there is a refusal."""
    import torch

    if requested not in DEVICES:
        raise BatchError(f"device {requested!r} is none of {', '.join(DEVICES)}")
    available = {
        "cuda": bool(torch.cuda.is_available()),
        "mps": bool(getattr(torch.backends, "mps", None) and torch.backends.mps.is_available()),
        "cpu": True,
    }
    if requested == "auto":
        return next(name for name in ("cuda", "mps", "cpu") if available[name])
    if not available[requested]:
        raise BatchError(f"device {requested} is not available in this environment")
    return requested


def load_upstream(request: dict[str, Any], device: str) -> dict[str, Any]:
    """Upstream's ESM-2 650M (fair-esm's own loader, from the local file: nothing is downloaded), upstream's ``ConTP`` class
    with each head's released weights, the class prototypes, the TC task's selected-class table and the label maps."""
    import importlib.util

    import esm
    import numpy as np
    import torch

    root = Path(request["contp_dir"])
    hub = Path(request["hub_checkpoints"])
    for name in request["esm_files"]:
        if not (hub / name).is_file():
            raise BatchError(f"{hub / name} is missing: fair-esm would download it now, which a run never does; 'funsuite setup --tools contp' installs it")
    for path in (root / MODEL_SOURCE, *(root / name for name in (*CHECKPOINTS.values(), *PROTOTYPES.values(), *SELECT_CLUSTER.values(), *LABELS.values()))):
        if not path.is_file():
            raise BatchError(f"{path} does not exist: 'funsuite setup --tools contp' installs it")
    spec = importlib.util.spec_from_file_location("contp_upstream_model", root / MODEL_SOURCE)
    if spec is None or spec.loader is None:
        raise BatchError(f"cannot load {root / MODEL_SOURCE}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)  # upstream's file, pinned by sha256 at setup
    heads: dict[str, Any] = {}
    for task in ("substrate", "tc"):
        state = read_checkpoint(root / CHECKPOINTS[task])
        hidden, esm_dim = state["fc1.weight"].shape
        out_dim = state["fc3.weight"].shape[0]
        head = module.ConTP(hidden_dim=int(hidden), out_dim=int(out_dim), esm_dim=int(esm_dim), dropout=0.0)
        head.load_state_dict(state, strict=True)
        head.eval().to(device)
        prototypes = torch.load(root / PROTOTYPES[task], map_location="cpu", weights_only=True).to(device)
        if tuple(prototypes.shape) != HEAD_SHAPES[task]:
            raise BatchError(f"the {task} prototypes are {tuple(prototypes.shape)}, not the released {HEAD_SHAPES[task]}")
        selected = np.load(root / SELECT_CLUSTER[task], allow_pickle=False)
        heads[task] = {"model": head, "prototypes": prototypes, "select": [int(value) for value in selected]}
    heads["substrate_labels"] = label_table(root / LABELS["substrate"], ("substrate",))
    heads["tc_labels"] = label_table(root / LABELS["tc"], ("tcid", "family_id", "family", "superfamily", "description"))
    model_path = hub / f"{request['esm_model']}.pt"
    with warnings.catch_warnings():
        # fair-esm 2.0.0 calls torch.load without weights_only: torch 2.5.1 (pinned below 2.6 for it) says so on every load
        warnings.simplefilter("ignore", FutureWarning)
        esm_model, alphabet = esm.pretrained.load_model_and_alphabet_local(str(model_path))
    esm_model.eval().to(device)
    heads["esm"] = esm_model
    heads["alphabet"] = alphabet
    return heads


def embed_batch(models: dict[str, Any], sequences: list[str], layer: int, device: str) -> list[Any]:
    """The mean over the residues of ESM-2's layer-``layer`` representation of each sequence (upstream's ``ESMWrapper.forward``:
    ``representations[layer][i, 1 : len + 1].mean(0)``), one vector each."""
    import torch

    converter = models["alphabet"].get_batch_converter()
    _labels, _strs, tokens = converter([(f"s{i}", sequence) for i, sequence in enumerate(sequences)])
    with torch.no_grad():
        result = models["esm"](tokens.to(device), repr_layers=[layer], return_contacts=False)
    representation = result["representations"][layer]
    return [representation[i, 1 : len(sequence) + 1].mean(0).float() for i, sequence in enumerate(sequences)]


def score_embeddings(models: dict[str, Any], embeddings: list[Any], top_tc: int, top_substrates: int) -> list[dict[str, Any]]:
    """Each embedding through both heads: the nearest TC prototypes and the substrate probabilities. Upstream's ``forward`` and
    ``find_nearest_cluster`` give the distances; the labels are the label maps'."""
    import torch

    stacked = torch.stack(embeddings)
    answers: list[dict[str, Any]] = [{} for _ in embeddings]
    with torch.no_grad():
        tc, substrate = models["tc"], models["substrate"]
        _pred, tc_distance = tc["model"].find_nearest_cluster(tc["model"](stacked), tc["prototypes"], return_dist=True)
        _pred, substrate_distance = substrate["model"].find_nearest_cluster(
            substrate["model"](stacked), substrate["prototypes"], return_dist=True
        )
    labels = models["tc_labels"]
    names = models["substrate_labels"]
    for row, answer in enumerate(answers):
        distances = tc_distance[row].tolist()
        nearest = sorted(range(len(distances)), key=lambda i: (distances[i], i))[:top_tc]
        answer["tc"] = []
        for index in nearest:
            info = labels[tc["select"][index]]
            answer["tc"].append({"tcid": info["tcid"], "family_id": info["family_id"], "family": info["family"], "superfamily": info["superfamily"], "description": info["description"], "distance": distances[index]})
        sub_distances = substrate_distance[row].tolist()
        probabilities = softmax_negative(sub_distances)
        order = sorted(range(len(probabilities)), key=lambda i: (-probabilities[i], i))[:top_substrates]
        answer["substrates"] = [
            {"substrate": names[index]["substrate"], "probability": probabilities[index], "distance": sub_distances[index]} for index in order
        ]
    return answers


def configure_torch(threads: int) -> str:
    """Set torch's thread pool to the job's allocation and return its version (a test replaces it)."""
    import torch

    torch.set_num_threads(max(threads, 1))
    return str(torch.__version__)


def run_batch(
    request: dict[str, Any],
    *,
    load: Callable[[dict[str, Any], str], dict[str, Any]] | None = None,
    embed: Callable[[dict[str, Any], list[str], int, str], list[Any]] | None = None,
    score: Callable[[dict[str, Any], list[Any], int, int], list[dict[str, Any]]] | None = None,
    configure: Callable[[int], str] | None = None,
    pick_device: Callable[[str], str] | None = None,
) -> dict[str, Any]:
    """Answer ``request`` (module docstring) with one loaded set of models.

    The keyword arguments default to the functions above; the unit tier passes stand-ins for the torch ones, which are the only
    places torch, numpy and fair-esm are used.
    """
    load, embed, score = load or load_upstream, embed or embed_batch, score or score_embeddings
    configure, pick_device = configure or configure_torch, pick_device or choose_device
    version = int(request.get("version", 1))
    if version > PROTOCOL_VERSION:
        raise BatchError(f"the request is format version {version}, this driver speaks up to {PROTOCOL_VERSION}")
    threads = int(request.get("threads") or 1)
    torch_version = configure(threads)
    started = time.monotonic()
    requested = str(request.get("device") or "auto")
    device = pick_device(requested)
    models = load(request, device)
    max_residues = int(request["max_residues"])
    batch_tokens = max(int(request["batch_tokens"]), 1)
    top_tc, top_substrates = max(int(request["top_tc"]), 1), max(int(request["top_substrates"]), 1)
    layer = int(request["esm_layer"])
    alphabet_tokens = getattr(models.get("alphabet"), "tok_to_idx", None)
    alphabet = {letter for letter in alphabet_tokens if len(letter) == 1} if isinstance(alphabet_tokens, dict) else None
    print(f"ConTP loaded in {time.monotonic() - started:.1f} s (torch {torch_version}, device {device}, {threads} thread(s))", flush=True)
    sequences = list(request["sequences"])
    entries: list[dict[str, Any]] = []
    scorable: list[int] = []
    for index, item in enumerate(sequences):
        sequence = str(item["sequence"])
        found = not_assessed_reason(sequence, max_residues, alphabet)
        reason_code, reason = found if found else (None, None)
        entries.append(
            {
                "id": str(item["id"]),
                "length": len(sequence),
                "status": "not_assessed" if found else "scored",
                "reason_code": reason_code,
                "reason": reason,
                "tc": None,
                "substrates": None,
            }
        )
        if found is None:
            scorable.append(index)
    done = 0
    for group in batches([len(str(sequences[i]["sequence"])) for i in scorable], batch_tokens):
        members = [scorable[position] for position in group]
        vectors = embed(models, [str(sequences[i]["sequence"]) for i in members], layer, device)
        for member, answer in zip(members, score(models, vectors, top_tc, top_substrates), strict=True):
            entries[member]["tc"] = answer["tc"]
            entries[member]["substrates"] = answer["substrates"]
        done += len(members)
        if done % 50 < len(members) or done == len(scorable):
            print(f"ConTP scored {done} of {len(scorable)} protein(s)", flush=True)
    try:
        from importlib.metadata import version

        esm_version = version("fair-esm")
    except Exception:  # noqa: BLE001  (a test's stand-in has no fair-esm)
        esm_version = ""
    return {
        "version": PROTOCOL_VERSION,
        "torch": torch_version,
        "fair_esm": esm_version,
        "python": sys.executable,
        "device": device,
        "device_requested": requested,
        "threads": threads,
        "proteins": entries,
        "proteins_scored": len(scorable),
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
        print(f"ConTP driver refused the batch: {exc}", file=sys.stderr)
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
