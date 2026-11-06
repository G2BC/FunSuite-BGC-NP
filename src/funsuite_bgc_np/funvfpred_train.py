"""Retrain FunVFPred's random forest from the repository's own MIT-licensed feature matrix, and compare it with the forest the authors publish (T715, board decision 81).

What :func:`funsuite_bgc_np.funvfpred.retrain_forest` executes with the interpreter of the ``funsuite-funvfpred`` environment (``FUNSUITE_FUNVFPRED_ENV``) during
``funsuite setup --tools funvfpred``, as a path and not as a module because that environment carries no funsuite package::

    python -I -B <this file> <request.json> <response.json>

This file imports nothing of the package: the standard library at module level (so the unit tests can import the pure functions below), then ``pandas``,
``numpy``, ``joblib`` and ``scikit-learn`` from the environment, inside the functions that need them.

**Why a retrained forest.** FunVFPred's code repository (MIT) publishes no weights: its ``predict_virulence.py`` loads a ``rf_model.joblib`` that is only in the
authors' separate ``FunVFPred-GUI`` repository, which states no licence. The repository does ship, under its MIT licence, the feature matrix the forest was trained on
(``FILES/merged_AAC_DDE_UNIREP.csv.gz``: amino-acid composition, dipeptide deviation and UniRep embedding of 1,232 proteins), the authors' own split of it
(``FILES/train_AAC.csv.gz``, ``test_AAC.csv.gz`` and ``validation_AAC.csv.gz``: the proteins and labels of each part, in the authors' order) and the training script
(``Classifier/RF_AAC_DDE_UNIREP.py``). FunSuite's runs use a forest **retrained here** from those files, so the default model is licence-clean; the authors' file stays
installed, and this module records, at setup, how the two agree on the proteins held out of training.

**What is upstream's and what is FunSuite's.** The forest class and its fitting are scikit-learn's. The hyper-parameters are read from the pinned training script with
:mod:`ast` (:func:`read_forest_parameters`: its one ``RandomForestClassifier(...)`` call, literal keywords only), never retyped here. The training script itself is not run:
it reads three CSV files nobody ships, imports matplotlib and seaborn, shows and saves plots and writes its model into the working directory. The data it would read are
the matrix rows of the authors' split, taken in the order the authors' split files list them (the order a forest's bootstrap samples depend on). The result is labelled
``funsuite-heuristic:funvfpred-retrain``, never upstream's answer.

**Reproducibility.** A fixed ``random_state`` makes the forest independent of the number of CPUs. Each build is repeated with ``n_jobs=1`` and the two pickles' sha256
and every probability on the 1,232 rows are compared: identical probabilities are required (a difference stops setup), identical bytes are recorded.

The request (format :data:`TRAIN_PROTOCOL_VERSION`)::

    {"version": 1, "matrix": "<.../merged_AAC_DDE_UNIREP.csv.gz>", "splits": {"train": "<...>", "test": "<...>", "validation": "<...>"},
     "training_script": "<.../RF_AAC_DDE_UNIREP.py>", "authors_model": "<.../rf_model.joblib>", "output_model": "<.../rf_model_retrained.joblib.part>"}

and the answer holds the parameters as read, the split sizes, the software versions, the new model's size and sha256, the reproducibility check, the paper-style metrics of
both forests on each part, their agreement and the comparison of their trees. Any exception ends the run (exit status 1, no answer written).
"""

from __future__ import annotations

import ast
import hashlib
import json
import platform
import sys
import tempfile
import time
import traceback
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

USAGE = "usage: python -I -B funvfpred_train.py <request.json> <response.json>"

#: Version of the request/answer format, written into the request by the launcher and echoed in the answer.
TRAIN_PROTOCOL_VERSION = 1

#: The provenance label of the retrained forest (the project rule: a value FunSuite produces is a ``funsuite-heuristic``, never upstream's answer).
RETRAIN_METHOD = "funsuite-heuristic:funvfpred-retrain"
#: The columns of the matrix that are not features, and the parts of the authors' split.
ID_COLUMN, LABEL_COLUMN = "protein_ids", "label"
SPLITS: tuple[str, ...] = ("train", "test", "validation")
#: The one class the training script builds, read from its ``from sklearn.ensemble import RandomForestClassifier``.
FOREST_MODULE, FOREST_CLASS = "sklearn.ensemble", "RandomForestClassifier"
#: The metrics ``Classifier/RF_AAC_DDE_UNIREP.py`` prints for each part (its ``calculate_metrics``), in its order.
METRIC_NAMES: tuple[str, ...] = ("accuracy", "roc_auc", "mcc", "precision", "recall", "f1", "sensitivity", "specificity")
#: The paper's headline for the shipped forest (Table 2, AAC + DDE + UniRep, the validation set), as read in card T683.
PAPER_TABLE_2: dict[str, Any] = {
    "part": "validation",
    "accuracy": 0.7741,
    "mcc": 0.5509,
    "source": "Table 2 of Kaur & Acharya, iScience 29(9):117217, 2026 (AAC + DDE + UniRep random forest), as read in card T683",
}


class TrainingError(RuntimeError):
    """The forest cannot be retrained or the retraining cannot be trusted (a refusal, not a result)."""


# --------------------------------------------------------------------------------------------------------------------
# Pure functions (standard library only)


def read_forest_parameters(source: str) -> dict[str, Any]:
    """The keyword arguments of the one ``RandomForestClassifier(...)`` call of the training script ``source``, as literals, in the script's order.

    The script must import the class from ``sklearn.ensemble`` and call it exactly once with keyword arguments that are all literals (``n_estimators=100``,
    ``max_depth=None``, ``random_state=42``, ``n_jobs=-1``); a positional argument, a ``**`` expansion, a computed value, a second call or no ``random_state`` is
    a refusal (a forest without a seed could not be rebuilt).
    """
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise TrainingError(f"the training script cannot be parsed: {exc}") from exc
    imported = any(
        isinstance(node, ast.ImportFrom) and node.module == FOREST_MODULE and any(alias.name == FOREST_CLASS and alias.asname is None for alias in node.names)
        for node in ast.walk(tree)
    )
    if not imported:
        raise TrainingError(f"the training script does not import {FOREST_CLASS} from {FOREST_MODULE}")
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == FOREST_CLASS]
    if len(calls) != 1:
        raise TrainingError(f"the training script calls {FOREST_CLASS} {len(calls)} times, expected exactly once")
    call = calls[0]
    if call.args or any(keyword.arg is None for keyword in call.keywords):
        raise TrainingError(f"the {FOREST_CLASS}(...) call of the training script uses positional or ** arguments")
    parameters: dict[str, Any] = {}
    for keyword in call.keywords:
        try:
            parameters[str(keyword.arg)] = ast.literal_eval(keyword.value)
        except ValueError as exc:
            raise TrainingError(f"the keyword {keyword.arg}= of the {FOREST_CLASS}(...) call is not a literal") from exc
    if not isinstance(parameters.get("random_state"), int) or isinstance(parameters.get("random_state"), bool):
        raise TrainingError(f"the {FOREST_CLASS}(...) call of the training script has no integer random_state: the forest could not be rebuilt")
    return parameters


def sha256_of(path: Path, chunk_size: int = 8 * 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def rate(part: int, whole: int) -> float | None:
    return None if whole == 0 else round(part / whole, 4)


# --------------------------------------------------------------------------------------------------------------------
# scikit-learn, pandas, numpy and joblib (the helper environment)


def software_versions() -> dict[str, str]:
    import joblib
    import numpy
    import pandas
    import sklearn

    return {
        "python": ".".join(str(part) for part in sys.version_info[:3]),
        # the CPU architecture decides the last bits of the split search (fused multiply-add on arm64): the same inputs give the same pickle on one machine and, measured on
        # macOS arm64 against Linux x86_64, trees that differ in 2 of 100, so the manifest says which machine built the forest
        "machine": platform.machine(),
        "system": platform.system(),
        "scikit-learn": sklearn.__version__,
        "numpy": numpy.__version__,
        "pandas": pandas.__version__,
        "joblib": joblib.__version__,
    }


def forest_metrics(y_true: Sequence[int], y_pred: Sequence[int], probability_virulent: Sequence[float]) -> dict[str, Any]:
    """The metrics the training script prints for a part (``calculate_metrics``: accuracy, ROC-AUC of the probability of class 1, MCC, precision, recall and F1 of class 1,
    sensitivity and specificity from the confusion matrix), rounded to 6 decimals, with the confusion counts."""
    from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, matthews_corrcoef, precision_score, recall_score, roc_auc_score

    tn, fp, fn, tp = (int(value) for value in confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel())
    values = {
        "accuracy": accuracy_score(y_true, y_pred),
        "roc_auc": roc_auc_score(y_true, probability_virulent),
        "mcc": matthews_corrcoef(y_true, y_pred),
        "precision": precision_score(y_true, y_pred, pos_label=1),
        "recall": recall_score(y_true, y_pred, pos_label=1),
        "f1": f1_score(y_true, y_pred, pos_label=1),
        "sensitivity": tp / (tp + fn),
        "specificity": tn / (tn + fp),
    }
    return {"n": len(y_true), **{name: round(float(values[name]), 6) for name in METRIC_NAMES}, "confusion": {"tn": tn, "fp": fp, "fn": fn, "tp": tp}}


def agreement(ids: Sequence[str], predicted_a: Sequence[int], predicted_b: Sequence[int], proba_a: Any, proba_b: Any) -> dict[str, Any]:
    """How two forests answer the same proteins: the count and rate of identical classes, the proteins on which they differ and the largest difference of the probability
    of the virulent class."""
    import numpy

    differ = [str(name) for name, a, b in zip(ids, predicted_a, predicted_b, strict=True) if int(a) != int(b)]
    gap = float(numpy.abs(numpy.asarray(proba_a)[:, 1] - numpy.asarray(proba_b)[:, 1]).max()) if len(ids) else 0.0
    return {
        "n": len(ids),
        "agree": len(ids) - len(differ),
        "rate": rate(len(ids) - len(differ), len(ids)),
        "disagree": differ,
        "max_probability_difference": round(gap, 6),
    }


def structure_comparison(forest_a: Any, forest_b: Any) -> dict[str, Any]:
    """Compare the trees of two forests one by one: how many have the same structure (node count, split features, children, node sizes and class fractions) and, for those,
    the largest difference between split thresholds (the thresholds are midpoints of feature values, so they follow the precision of the matrix the forest was grown on)."""
    import numpy

    trees_a, trees_b = list(forest_a.estimators_), list(forest_b.estimators_)
    if len(trees_a) != len(trees_b):
        return {"trees": [len(trees_a), len(trees_b)], "same_structure": None, "max_threshold_difference": None}
    same, gap = 0, 0.0
    for tree_a, tree_b in zip(trees_a, trees_b, strict=True):
        a, b = tree_a.tree_, tree_b.tree_
        if a.node_count != b.node_count or not all(
            numpy.array_equal(getattr(a, name), getattr(b, name)) for name in ("feature", "children_left", "children_right", "n_node_samples", "value")
        ):
            continue
        same += 1
        if a.node_count:
            gap = max(gap, float(numpy.abs(a.threshold - b.threshold).max()))
    return {"trees": len(trees_a), "same_structure": same, "max_threshold_difference": round(gap, 9)}


def read_split(path: Path) -> tuple[list[str], list[int]]:
    """The protein ids and labels of one part of the authors' split, in file order."""
    import pandas

    frame = pandas.read_csv(path, usecols=[ID_COLUMN, LABEL_COLUMN])
    return [str(value) for value in frame[ID_COLUMN]], [int(value) for value in frame[LABEL_COLUMN]]


def load_matrix(path: Path) -> Any:
    """The feature matrix indexed by protein id; its first column is the id, its last the label, every column between them a feature."""
    import pandas

    matrix = pandas.read_csv(path)
    columns = list(matrix.columns)
    if len(columns) < 3 or columns[0] != ID_COLUMN or columns[-1] != LABEL_COLUMN:
        raise TrainingError(f"the matrix {path.name} does not run from {ID_COLUMN} to {LABEL_COLUMN}: {columns[:2]} ... {columns[-2:]}")
    if not matrix[ID_COLUMN].is_unique:
        raise TrainingError(f"the matrix {path.name} lists a protein more than once")
    return matrix.set_index(ID_COLUMN)


def split_frames(matrix: Any, split_paths: Mapping[str, Path]) -> dict[str, tuple[Any, Any]]:
    """``{part: (features, labels)}`` of the matrix rows of each part of the authors' split, in the authors' order. The parts must hold the matrix's proteins exactly once and
    each protein's label must be the matrix's."""
    frames: dict[str, tuple[Any, Any]] = {}
    seen: set[str] = set()
    for part in SPLITS:
        ids, labels = read_split(Path(split_paths[part]))
        absent = [name for name in ids if name not in matrix.index]
        if absent:
            raise TrainingError(f"the {part} split lists {len(absent)} protein(s) the matrix does not hold, e.g. {absent[0]}")
        if seen & set(ids) or len(set(ids)) != len(ids):
            raise TrainingError(f"the {part} split repeats a protein of another part")
        seen |= set(ids)
        rows = matrix.loc[ids]
        if [int(value) for value in rows[LABEL_COLUMN]] != labels:
            raise TrainingError(f"the labels of the {part} split are not the matrix's")
        frames[part] = (rows.drop(columns=[LABEL_COLUMN]), rows[LABEL_COLUMN])
    if seen != set(matrix.index):
        raise TrainingError(f"the three parts of the split hold {len(seen)} proteins, the matrix {len(matrix.index)}")
    return frames


# --------------------------------------------------------------------------------------------------------------------
# The run


def fit_and_dump(parameters: Mapping[str, Any], features: Any, labels: Any, path: Path, *, n_jobs: int | None | str = "as read") -> Any:
    """Fit ``RandomForestClassifier(**parameters)`` on a data frame (as the training script does) and ``joblib.dump`` it to ``path``. ``n_jobs`` replaces the parameter for
    the fit only; the pickle always records the parameter as read."""
    import joblib
    from sklearn.ensemble import RandomForestClassifier

    fit_parameters = dict(parameters)
    if n_jobs != "as read":
        fit_parameters["n_jobs"] = n_jobs
    forest = RandomForestClassifier(**fit_parameters)
    forest.fit(features, labels)
    if n_jobs != "as read":
        forest.set_params(n_jobs=parameters.get("n_jobs"))
    joblib.dump(forest, path)
    return forest


def run_training(request: dict[str, Any]) -> dict[str, Any]:
    """Answer ``request`` (module docstring): retrain, rebuild, compare. Writes the new forest to ``request["output_model"]``."""
    import joblib
    import numpy

    version = int(request.get("version", 1))
    if version > TRAIN_PROTOCOL_VERSION:
        raise TrainingError(f"the request is format version {version}, this trainer speaks up to {TRAIN_PROTOCOL_VERSION}")
    started = time.monotonic()
    paths = {
        "training script": Path(request["training_script"]),
        "matrix": Path(request["matrix"]),
        "authors' forest": Path(request["authors_model"]),
        **{f"{part} split": Path(request["splits"][part]) for part in SPLITS},
    }
    for what, path in paths.items():
        if not path.is_file():
            raise TrainingError(f"the {what} {path} does not exist: 'funsuite setup --tools funvfpred' installs it")
    output = Path(request["output_model"])
    parameters = read_forest_parameters(paths["training script"].read_text(encoding="utf-8"))
    print(f"FunVFPred training script: {FOREST_CLASS}({', '.join(f'{key}={value!r}' for key, value in parameters.items())})", flush=True)
    matrix = load_matrix(paths["matrix"])
    frames = split_frames(matrix, {part: paths[f"{part} split"] for part in SPLITS})
    sizes = {part: {"n": len(frame[0]), "virulent": int(frame[1].sum()), "non_virulent": int(len(frame[1]) - frame[1].sum())} for part, frame in frames.items()}
    print("authors' split: " + ", ".join(f"{part} {sizes[part]['n']}" for part in SPLITS), flush=True)
    features_train, labels_train = frames["train"]

    output.parent.mkdir(parents=True, exist_ok=True)
    forest = fit_and_dump(parameters, features_train, labels_train, output)
    first_sha = sha256_of(output)
    # the same forest again, grown with one worker and pickled to a scratch file: a fixed seed must make the result independent of the CPUs
    with tempfile.TemporaryDirectory(prefix="funsuite_funvfpred_rebuild_") as tmp:
        again_path = Path(tmp) / "again.joblib"
        again = fit_and_dump(parameters, features_train, labels_train, again_path, n_jobs=1)
        again_sha = sha256_of(again_path)
    all_features = matrix.drop(columns=[LABEL_COLUMN])
    proba = forest.predict_proba(all_features)
    if not numpy.array_equal(proba, again.predict_proba(all_features)):
        raise TrainingError("the retrained forest is not reproducible: a second build with n_jobs=1 gives other probabilities. It was not installed")
    reproducibility = {
        "second_build_n_jobs": 1,
        "predictions_identical": True,
        "rows_compared": int(len(all_features)),
        "pickle_bytes_identical": first_sha == again_sha,
    }

    authors = joblib.load(paths["authors' forest"])
    if list(getattr(authors, "feature_names_in_", [])) != list(features_train.columns):
        raise TrainingError("the authors' forest was not fitted on the columns of the matrix, in the same order")
    metrics: dict[str, Any] = {"retrained": {}, "authors": {}}
    compared: dict[str, Any] = {}
    held: dict[str, list[Any]] = {"ids": [], "new": [], "authors": [], "proba_new": [], "proba_authors": []}
    for part in SPLITS:
        features, labels = frames[part]
        y = [int(value) for value in labels]
        predicted_new, predicted_authors = [int(p) for p in forest.predict(features)], [int(p) for p in authors.predict(features)]
        proba_new, proba_authors = forest.predict_proba(features), authors.predict_proba(features)
        metrics["retrained"][part] = forest_metrics(y, predicted_new, proba_new[:, 1])
        metrics["authors"][part] = forest_metrics(y, predicted_authors, proba_authors[:, 1])
        compared[part] = agreement(list(features.index), predicted_new, predicted_authors, proba_new, proba_authors)
        if part != "train":
            held["ids"] += list(features.index)
            held["new"] += predicted_new
            held["authors"] += predicted_authors
            held["proba_new"].append(proba_new)
            held["proba_authors"].append(proba_authors)
    compared["held_out"] = agreement(held["ids"], held["new"], held["authors"], numpy.concatenate(held["proba_new"]), numpy.concatenate(held["proba_authors"]))
    print(
        f"FunVFPred retrained: validation accuracy {metrics['retrained']['validation']['accuracy']:.4f} (authors' {metrics['authors']['validation']['accuracy']:.4f}); "
        f"agrees with the authors' forest on {compared['held_out']['agree']} of {compared['held_out']['n']} held-out proteins",
        flush=True,
    )
    return {
        "version": TRAIN_PROTOCOL_VERSION,
        "method": RETRAIN_METHOD,
        "parameters": {"random_forest": parameters},
        "split": sizes,
        "software": software_versions(),
        "model": {"bytes": output.stat().st_size, "sha256": first_sha},
        "reproducibility": reproducibility,
        "metrics": metrics,
        "agreement": compared,
        "structure": structure_comparison(forest, authors),
        "paper_table_2": dict(PAPER_TABLE_2),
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
        answer = run_training(request)
    except TrainingError as exc:
        print(f"FunVFPred trainer refused: {exc}", file=sys.stderr)
        return 1
    except Exception:  # noqa: BLE001  (the whole run failed: reported by the exit status)
        traceback.print_exc()
        return 1
    # Written whole or not at all: the caller reads the file only after a zero exit status.
    partial = response_path.with_name(response_path.name + ".partial")
    partial.write_text(json.dumps(answer), encoding="utf-8")
    partial.replace(response_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
