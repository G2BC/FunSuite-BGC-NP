"""Score proteins with FunVFPred inside ``funsuite-funvfpred`` by calling upstream's own feature functions and its released forest (T683).

What :meth:`funsuite_bgc_np.funvfpred.FunvfpredDriver.predict` executes with the interpreter of the ``funsuite-funvfpred``
environment (``FUNSUITE_FUNVFPRED_ENV``), as a path and not as a module because that environment carries no funsuite package::

    python -I -B <this file> <request.json> <response.json>

This file therefore imports nothing of the package: the standard library at module level (so the unit tests can import the
pure functions below without torch), then upstream's ``predict_virulence`` module, ``tape``, ``joblib`` and ``numpy`` from the
environment and the installed upstream code directory. ``-I`` (isolated mode) keeps the package directory off ``sys.path``
and ignores ``PYTHON*`` variables, as the launcher already drops them.

FunVFPred (Kaur & Acharya, *iScience* 29(9):117217, 2026, doi:10.1016/j.isci.2026.117217; code MIT,
https://github.com/ekjotkaurm/FunVFPred) is a random forest of 100 trees on 2,320 features of a protein: its amino-acid
composition (AAC, 20), a dipeptide deviation from the expected composition (DDE, 400) and the 1,900 mean hidden states of the
UniRep mLSTM (``babbler-1900``, through TAPE), trained on 616 virulence factors of eight *Candida* species against 57,841
putatively non-virulent proteins of the same species at a 1:1 class ratio. **Nothing of upstream is rewritten here**: the
driver imports upstream's ``predict_virulence.py`` and calls its ``compute_aac``, ``compute_dde`` and ``extract_unirep_features`` exactly
as its ``predict_from_fasta`` does, then ``joblib.load`` of the forest the request names (the one FunSuite retrained, or the authors' released file) and its ``predict`` and ``predict_proba``. These are the
functions of the repository's training scripts (``Feature_extraction/aac.py``, ``dde.py`` and ``unirep.py``: the same code, compared on
2026-11-05), and on proteins of the shipped training matrix (``FILES/merged_AAC_DDE_UNIREP.csv.gz``) they reproduce its AAC and DDE columns to
1e-16 and its UniRep columns to 8e-7 with the pinned environment (card T683, Outcome).

**What FunSuite adds, and labels.**

* *No network.* Upstream's ``UniRepModel.from_pretrained("babbler-1900")`` resolves two ``https://s3.amazonaws.com/...`` URLs
  through TAPE's cache (a HEAD request for the ETag, then a download on a miss). The driver changes nothing of TAPE's code: it
  sets the two entries of TAPE's own ``pretrained_*_archive_map`` for ``babbler-1900`` to the pinned local files that
  ``funsuite setup --tools funvfpred`` installed, which TAPE's ``cached_path`` accepts as a local path (no request is made).
* *The probability.* Upstream prints only the label (``predict``). The forest's own ``predict_proba`` is read as well (the mean of
  the trees' class fractions; with fully grown trees each tree votes 0 or 1, so it is the share of trees that vote virulent) and
  the label is checked to be the class of its largest value. It is not calibrated: the forest was trained at 1:1.
* *Refusals, not guesses.* TAPE's UniRep tokenizer raises ``KeyError`` for a character it does not know (``*``, ``-``, a lower-case
  letter), which would fail the whole batch: a protein with such a character, or no residue at all, is answered ``skipped`` with
  the reason and is never scored on an altered sequence.
* *Truncation is upstream's.* ``extract_unirep_features`` encodes only the first 1,024 residues (AAC and DDE use the whole protein);
  the answer records ``unirep_truncated`` for a longer one.

The request (format :data:`PROTOCOL_VERSION`)::

    {"version": 1, "code_dir": "<third_party/funvfpred/code>", "model": "<.../model/rf_model.joblib>",
     "unirep_config": "<.../unirep/unirep-base-config.json>", "unirep_weights": "<.../unirep/unirep-base-pytorch_model.bin>",
     "sequences": [{"id": "<key>", "sequence": "<residues>"}, ...], "threads": 3, "progress_every": 25}

and the answer lists, for each sequence, the label, the probability of each class and the lengths. Any exception ends the batch
(exit status 1, no answer written), reported by the launcher with this process's output.
"""

from __future__ import annotations

import json
import sys
import time
import traceback
import warnings
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

USAGE = "usage: python -I -B funvfpred_driver.py <request.json> <response.json>"

#: Version of the request/answer format, written into the request by the launcher and echoed in the answer.
PROTOCOL_VERSION = 1

#: The module of the code directory that is upstream's ``predict_virulence.py``, and the three functions of it the driver calls.
UPSTREAM_MODULE = "predict_virulence"
#: TAPE's name for the UniRep model (``UniRepModel.from_pretrained("babbler-1900")``, hard-coded in upstream's ``extract_unirep_features``).
UNIREP_NAME = "babbler-1900"
#: Upstream encodes ``seq[:1024]`` for UniRep (``extract_unirep_features``): the residues past it are not seen by the UniRep part.
UNIREP_MAX_RESIDUES = 1024
#: The features of the forest: 20 (AAC) + 400 (DDE) + 1,900 (UniRep).
AAC_FEATURES, DDE_FEATURES, UNIREP_FEATURES = 20, 400, 1900
FEATURE_COUNT = AAC_FEATURES + DDE_FEATURES + UNIREP_FEATURES
#: The labels upstream prints and the class each is (``predict_from_fasta``: ``'Virulent' if p == 1 else 'Non-Virulent'``).
LABEL_VIRULENT, LABEL_NON_VIRULENT = "Virulent", "Non-Virulent"
#: The letters TAPE's UniRep vocabulary knows (``tape.tokenizers.UNIREP_VOCAB`` without its three special tokens); a protein with any other
#: character is skipped. ``tape_vocabulary_letters`` is compared with this at run time, so a TAPE that changes it is refused.
UNIREP_LETTERS: frozenset[str] = frozenset("MRHKDESTNQCUGPAVIFYWLOXZBJ")
#: The scikit-learn warning a numpy array draws from a forest fitted on a data frame (upstream's own call does the same); the answers are those of the array.
FEATURE_NAMES_WARNING = "X does not have valid feature names"
#: The two warnings upstream's code and TAPE 0.5 draw on every batch, with torch 2.x, and nothing else: TAPE's ``weight_norm`` is deprecated in favour of the parametrization
#: API (the weights load unchanged), and upstream builds each tensor from a list of arrays (slower, same values). Both are named, not silenced wholesale: any other warning
#: still reaches the run log.
KNOWN_WARNINGS: tuple[tuple[str, type[Warning]], ...] = (
    (r"`torch\.nn\.utils\.weight_norm` is deprecated", FutureWarning),
    (r"Creating a tensor from a list of numpy\.ndarrays is extremely slow", UserWarning),
)


class BatchError(RuntimeError):
    """The batch cannot be answered (a refusal, not a prediction)."""


# --------------------------------------------------------------------------------------------------------------------
# Pure functions (no torch)

def unknown_residues(sequence: str) -> list[str]:
    """The distinct characters of ``sequence`` that TAPE's UniRep tokenizer does not know, in order of first appearance."""
    seen: list[str] = []
    for character in sequence:
        if character not in UNIREP_LETTERS and character not in seen:
            seen.append(character)
    return seen


def skip_reason(sequence: str) -> str | None:
    """Why upstream's functions cannot score ``sequence`` (``None``: they can). An empty sequence divides by zero in ``compute_aac``; a character
    outside the UniRep vocabulary raises ``KeyError`` in TAPE and would fail the batch."""
    if not sequence:
        return "the protein has no residue"
    unknown = unknown_residues(sequence)
    if unknown:
        shown = ", ".join(repr(c) for c in unknown[:5])
        return f"the UniRep tokenizer of TAPE does not know the character(s) {shown}"
    return None


def class_probabilities(classes: Sequence[Any], row: Sequence[float]) -> tuple[float, float]:
    """``(probability of class 0, probability of class 1)`` from a ``predict_proba`` row and the forest's ``classes_``, which must be ``[0, 1]``."""
    if [int(c) for c in classes] != [0, 1]:
        raise BatchError(f"the forest's classes are {list(classes)!r}, not [0, 1] (non-virulent, virulent)")
    return float(row[0]), float(row[1])


def label_of(predicted: int) -> str:
    """Upstream's label of the forest's class."""
    return LABEL_VIRULENT if int(predicted) == 1 else LABEL_NON_VIRULENT


def protein_answer(
    identifier: str, sequence: str, predicted: int | None, probabilities: tuple[float, float] | None, skipped: str | None
) -> dict[str, Any]:
    """The answer for one protein. A scored one carries upstream's ``label`` and the forest's two probabilities; the label is checked to be the class
    of the larger probability (a tie goes to class 0, as ``numpy.argmax`` and the forest's ``predict`` do)."""
    entry: dict[str, Any] = {
        "id": identifier,
        "length": len(sequence),
        "unirep_truncated": len(sequence) > UNIREP_MAX_RESIDUES,
        "label": None,
        "probability_non_virulent": None,
        "probability_virulent": None,
        "skipped": skipped,
    }
    if skipped is not None:
        return entry
    if predicted is None or probabilities is None:
        raise BatchError(f"{identifier}: no prediction for a protein that was not skipped")
    p0, p1 = probabilities
    argmax = 1 if p1 > p0 else 0
    if int(predicted) != argmax:
        raise BatchError(f"{identifier}: the forest's predict() gave class {predicted} but its predict_proba() is {p0}, {p1}")
    entry.update(label=label_of(predicted), probability_non_virulent=p0, probability_virulent=p1)
    return entry


# --------------------------------------------------------------------------------------------------------------------
# Upstream (torch, TAPE, scikit-learn)

def configure_torch(threads: int) -> str:
    """Set torch's thread pool to the job's allocation and return its version (a test replaces it)."""
    import torch

    torch.set_num_threads(max(int(threads), 1))
    return str(torch.__version__)


def silence_known_warnings() -> None:
    """Hide :data:`KNOWN_WARNINGS` (exactly those two messages) for the rest of the process."""
    for message, category in KNOWN_WARNINGS:
        warnings.filterwarnings("ignore", message=message, category=category)


def load_upstream(request: dict[str, Any]) -> tuple[Any, Any]:
    """``(upstream module, forest)``: upstream's ``predict_virulence`` imported from the pinned code directory with TAPE's two ``babbler-1900`` entries
    pointed at the pinned local files, and the released forest loaded. Nothing is downloaded and no request is made."""
    silence_known_warnings()
    import joblib

    code_dir = Path(request["code_dir"])
    files = {
        "upstream code": code_dir / f"{UPSTREAM_MODULE}.py",
        "forest": Path(request["model"]),
        "UniRep configuration": Path(request["unirep_config"]),
        "UniRep weights": Path(request["unirep_weights"]),
    }
    for what, path in files.items():
        if not path.is_file():
            raise BatchError(f"the {what} {path} does not exist: 'funsuite setup --tools funvfpred' installs it")
    sys.path.insert(0, str(code_dir))
    try:
        import predict_virulence as upstream  # upstream's module, unchanged
    finally:
        sys.path.remove(str(code_dir))
    from tape import UniRepModel
    from tape.tokenizers import UNIREP_VOCAB

    letters = {token for token in UNIREP_VOCAB if len(token) == 1}
    if letters != UNIREP_LETTERS:
        raise BatchError(f"TAPE's UniRep vocabulary is not the one this driver was written against ({sorted(letters ^ UNIREP_LETTERS)} differ)")
    # TAPE's cached_path takes a local path as it is; these dictionaries are TAPE's own configuration of where "babbler-1900" lives.
    UniRepModel.pretrained_model_archive_map[UNIREP_NAME] = str(files["UniRep weights"])
    UniRepModel.config_class.pretrained_config_archive_map[UNIREP_NAME] = str(files["UniRep configuration"])
    forest = joblib.load(files["forest"])
    if int(getattr(forest, "n_features_in_", -1)) != FEATURE_COUNT:
        raise BatchError(f"the forest expects {getattr(forest, 'n_features_in_', None)} features, FunVFPred's are {FEATURE_COUNT}")
    # A pickle records the n_jobs of the script that fitted it (the retrained forest, -1: every CPU of the host). The job's CPUs are its allocation, and the UniRep recurrence
    # is the cost of a run, so the forest is asked serially, as the authors' file (n_jobs None) always was: the probabilities are the same.
    forest.set_params(n_jobs=1)
    return upstream, forest


def features_of(upstream: Any, sequences: Sequence[str]) -> Any:
    """The ``(n, 2320)`` feature matrix of ``sequences`` exactly as upstream's ``predict_from_fasta`` builds it: AAC, DDE, UniRep, side by side."""
    import numpy as np

    aac = np.array([upstream.compute_aac(sequence) for sequence in sequences])
    dde = np.array([upstream.compute_dde(sequence) for sequence in sequences])
    unirep = np.asarray(upstream.extract_unirep_features(list(sequences)))
    features = np.concatenate([aac, dde, unirep], axis=1)
    if features.shape != (len(sequences), FEATURE_COUNT) or not np.isfinite(features).all():
        raise BatchError(f"the features are {features.shape} (expected {(len(sequences), FEATURE_COUNT)}) or hold a value that is not finite")
    return features


def score_features(forest: Any, features: Any) -> tuple[list[int], list[tuple[float, float]]]:
    """The forest's ``predict`` and ``predict_proba`` on ``features``."""
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message=FEATURE_NAMES_WARNING, category=UserWarning)
        predicted = [int(p) for p in forest.predict(features)]
        probabilities = [class_probabilities(forest.classes_, row) for row in forest.predict_proba(features)]
    return predicted, probabilities


def run_batch(
    request: dict[str, Any],
    *,
    load: Callable[[dict[str, Any]], tuple[Any, Any]] | None = None,
    featurize: Callable[[Any, Sequence[str]], Any] | None = None,
    score: Callable[[Any, Any], tuple[list[int], list[tuple[float, float]]]] | None = None,
    configure: Callable[[int], str] | None = None,
) -> dict[str, Any]:
    """Answer ``request`` (module docstring) with one loaded forest.

    ``load``, ``featurize``, ``score`` and ``configure`` default to :func:`load_upstream`, :func:`features_of`, :func:`score_features` and
    :func:`configure_torch`; the unit tier passes stand-ins for the four, which are the only places torch, TAPE and scikit-learn are used.
    """
    load, featurize, score, configure = load or load_upstream, featurize or features_of, score or score_features, configure or configure_torch
    version = int(request.get("version", 1))
    if version > PROTOCOL_VERSION:
        raise BatchError(f"the request is format version {version}, this driver speaks up to {PROTOCOL_VERSION}")
    threads = int(request.get("threads") or 1)
    torch_version = configure(threads)
    started = time.monotonic()
    upstream, forest = load(request)
    print(f"FunVFPred loaded in {time.monotonic() - started:.1f} s (torch {torch_version}, {threads} thread(s))", flush=True)
    items = [(str(item["id"]), str(item["sequence"])) for item in request["sequences"]]
    identifiers = [name for name, _ in items]
    if len(set(identifiers)) != len(identifiers):
        raise BatchError("two sequences of the request have the same identifier")
    reasons = {name: skip_reason(sequence) for name, sequence in items}
    scored = [(name, sequence) for name, sequence in items if reasons[name] is None]
    answers: dict[str, dict[str, Any]] = {name: protein_answer(name, sequence, None, None, reasons[name]) for name, sequence in items if reasons[name] is not None}
    step = max(int(request.get("progress_every") or len(scored) or 1), 1)
    for begin in range(0, len(scored), step):
        part = scored[begin : begin + step]
        sequences = [sequence for _, sequence in part]
        predicted, probabilities = score(forest, featurize(upstream, sequences))
        if len(predicted) != len(part) or len(probabilities) != len(part):
            raise BatchError(f"the forest answered {len(predicted)} protein(s) for {len(part)}")
        for (name, sequence), p, proba in zip(part, predicted, probabilities, strict=True):
            answers[name] = protein_answer(name, sequence, p, proba, None)
        print(f"FunVFPred scored {begin + len(part)} of {len(scored)} protein(s)", flush=True)
    return {
        "version": PROTOCOL_VERSION,
        "torch": torch_version,
        "python": sys.executable,
        "threads": threads,
        "proteins": [answers[name] for name in identifiers],
        "proteins_scored": len(scored),
        "proteins_skipped": len(items) - len(scored),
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
        print(f"FunVFPred driver refused the batch: {exc}", file=sys.stderr)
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
