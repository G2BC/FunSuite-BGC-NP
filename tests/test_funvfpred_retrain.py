"""FunVFPred's retrained forest, its provenance and the training set for T688's overlap (T715, board decision 81; ``docs/bgc_annotate.md`` §32.15).

``funsuite setup --tools funvfpred`` retrains the forest from the MIT-licensed feature matrix of the FunVFPred repository (``funvfpred_train.py``, run in the helper environment)
and records how it agrees with the file the authors publish. The unit tier runs the trainer's functions on a **tiny synthetic matrix** (80 proteins, 6 features, scikit-learn
and pandas of the root environment), the launcher (:func:`funvfpred.retrain_forest`) around a stand-in trainer script, and the training-set reader with a stand-in DIAMOND.
The real matrix (14.6 MB) and the real forests are the integration test at the end.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import importlib.util
import json
import os
import stat
import sys
from pathlib import Path
from typing import Any

import pytest

from funsuite_bgc_np import funvfpred as fv
from funsuite_bgc_np import funvfpred_train as ft
from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.reporting import TimeLimit

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "src" / "funsuite_bgc_np"
BENCHMARK = REPO_ROOT / "tests" / "benchmark" / "virulence_calibration.py"

#: The shape of the authors' script (``Classifier/RF_AAC_DDE_UNIREP.py``): one import, one call, literal keywords.
SCRIPT = """\
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score

rf_model = RandomForestClassifier(
    n_estimators=12, max_depth=None, random_state=7, n_jobs=-1
)
rf_model.fit(X_train, y_train)
"""


# --------------------------------------------------------------------------------------------------------------------
# The parameters are READ from the script


class TestTheParametersAreReadFromTheScript:
    def test_the_keywords_of_the_one_forest_call_are_read_as_literals_in_the_scripts_order(self):
        assert ft.read_forest_parameters(SCRIPT) == {"n_estimators": 12, "max_depth": None, "random_state": 7, "n_jobs": -1}
        assert list(ft.read_forest_parameters(SCRIPT)) == ["n_estimators", "max_depth", "random_state", "n_jobs"]

    @pytest.mark.parametrize(
        ("source", "message"),
        [
            ("from sklearn.ensemble import RandomForestClassifier\nRandomForestClassifier(100, random_state=1)\n", "positional or"),
            ("from sklearn.ensemble import RandomForestClassifier\nRandomForestClassifier(**params)\n", "positional or"),
            ("from sklearn.ensemble import RandomForestClassifier\nRandomForestClassifier(n_estimators=N, random_state=1)\n", "not a literal"),
            ("from sklearn.ensemble import RandomForestClassifier\nRandomForestClassifier(n_estimators=3)\n", "no integer random_state"),
            ("from sklearn.ensemble import RandomForestClassifier\nRandomForestClassifier(random_state=1.5)\n", "no integer random_state"),
            ("from sklearn.ensemble import RandomForestClassifier\nRandomForestClassifier(random_state=1)\nRandomForestClassifier(random_state=2)\n", "2 times"),
            ("RandomForestClassifier(random_state=1)\n", "does not import"),
            ("from sklearn.ensemble import RandomForestClassifier as RF\nRF(random_state=1)\n", "does not import"),
            ("from sklearn.ensemble import RandomForestClassifier\nx = 1\n", "0 times"),
            ("def broken(:\n", "cannot be parsed"),
        ],
    )
    def test_anything_that_is_not_one_literal_seeded_call_is_refused(self, source, message):
        with pytest.raises(ft.TrainingError, match=message):
            ft.read_forest_parameters(source)

    def test_a_forest_without_a_seed_could_not_be_rebuilt(self):
        with pytest.raises(ft.TrainingError, match="could not be rebuilt"):
            ft.read_forest_parameters("from sklearn.ensemble import RandomForestClassifier\nRandomForestClassifier(n_estimators=100, n_jobs=-1)\n")

    def test_the_repository_script_is_not_run_and_not_copied(self):
        text = (SRC / "funvfpred_train.py").read_text(encoding="utf-8")
        assert "exec(" not in text and "runpy" not in text and "import_module" not in text, "the script is parsed with ast, never executed"
        assert not (SRC / "resources" / "funvfpred" / "RF_AAC_DDE_UNIREP.py").exists(), "nothing of upstream is vendored: setup downloads the script"
        assert fv.TRAINING_SCRIPT in fv.pinned_files() and fv.pinned_files()[fv.TRAINING_SCRIPT][1] == "4ecaa1141f6f531146edea87b38767389224973155f9a4a3c21a99a33e47624d"


# --------------------------------------------------------------------------------------------------------------------
# The trainer on a tiny synthetic matrix


def build_material(tmp_path: Path, *, authors_seed: int = 3) -> dict[str, Any]:
    """80 proteins with 6 features (two of which carry the label), split 48 / 20 / 12, the three parts as files in the authors' layout, a script, and a stand-in for
    the authors' forest fitted on the same data with another seed."""
    import joblib
    import numpy
    import pandas
    from sklearn.ensemble import RandomForestClassifier

    rng = numpy.random.default_rng(715)
    labels = numpy.array([1, 0] * 40)
    features = rng.normal(size=(80, 6))
    features[:, 0] += labels * 1.5
    features[:, 1] -= labels * 0.8
    ids = [f"{'positive' if label else 'negative'}_P{n:03d}" for n, label in enumerate(labels)]
    matrix = pandas.DataFrame(features, columns=[f"f{i}" for i in range(6)])
    matrix.insert(0, ft.ID_COLUMN, ids)
    matrix[ft.LABEL_COLUMN] = labels
    order = list(rng.permutation(80))  # the authors' order is a shuffle
    parts = {"train": order[:48], "test": order[48:68], "validation": order[68:]}
    paths = {"matrix": tmp_path / "matrix.csv.gz", "training_script": tmp_path / "RF.py", "authors_model": tmp_path / "authors.joblib", "output_model": tmp_path / "retrained.part"}
    matrix.to_csv(paths["matrix"], index=False)
    split_paths = {}
    for part, rows in parts.items():
        split_paths[part] = tmp_path / f"{part}.csv.gz"
        pandas.DataFrame({ft.ID_COLUMN: [ids[i] for i in rows], ft.LABEL_COLUMN: [int(labels[i]) for i in rows]}).to_csv(split_paths[part], index=False)
    paths["training_script"].write_text(SCRIPT, encoding="utf-8")
    train = matrix.set_index(ft.ID_COLUMN).loc[[ids[i] for i in parts["train"]]]
    authors = RandomForestClassifier(n_estimators=12, random_state=authors_seed).fit(train.drop(columns=[ft.LABEL_COLUMN]), train[ft.LABEL_COLUMN])
    joblib.dump(authors, paths["authors_model"])
    request = {
        "version": 1,
        "matrix": str(paths["matrix"]),
        "splits": {part: str(path) for part, path in split_paths.items()},
        "training_script": str(paths["training_script"]),
        "authors_model": str(paths["authors_model"]),
        "output_model": str(paths["output_model"]),
    }
    return {"request": request, "ids": ids, "labels": labels, "parts": parts, "paths": paths, "split_paths": split_paths, "matrix": matrix}


@pytest.fixture
def material(tmp_path: Path) -> dict[str, Any]:
    return build_material(tmp_path)


class TestTheTrainerOnATinyMatrix:
    def test_it_fits_the_forest_with_the_parameters_it_read_on_the_authors_training_rows_in_the_authors_order(self, material):
        import joblib
        from sklearn.ensemble import RandomForestClassifier

        answer = ft.run_training(material["request"])
        forest = joblib.load(material["paths"]["output_model"])
        assert forest.get_params()["n_estimators"] == 12 and forest.get_params()["random_state"] == 7 and forest.get_params()["n_jobs"] == -1, "the pickle records the parameters as read"
        assert answer["parameters"] == {"random_forest": {"n_estimators": 12, "max_depth": None, "random_state": 7, "n_jobs": -1}}
        virulent = {part: int(sum(material["labels"][i] for i in rows)) for part, rows in material["parts"].items()}
        assert answer["split"] == {part: {"n": n, "virulent": virulent[part], "non_virulent": n - virulent[part]} for part, n in (("train", 48), ("test", 20), ("validation", 12))}
        matrix = material["matrix"].set_index(ft.ID_COLUMN)
        rows = matrix.loc[[material["ids"][i] for i in material["parts"]["train"]]]
        direct = RandomForestClassifier(n_estimators=12, max_depth=None, random_state=7).fit(rows.drop(columns=[ft.LABEL_COLUMN]), rows[ft.LABEL_COLUMN])
        everything = matrix.drop(columns=[ft.LABEL_COLUMN])
        assert (forest.predict_proba(everything) == direct.predict_proba(everything)).all(), "the same rows in the same order with the same seed give the same forest"
        assert answer["method"] == "funsuite-heuristic:funvfpred-retrain" == ft.RETRAIN_METHOD
        assert answer["software"]["scikit-learn"] and answer["model"]["bytes"] == material["paths"]["output_model"].stat().st_size
        assert answer["model"]["sha256"] == hashlib.sha256(material["paths"]["output_model"].read_bytes()).hexdigest() == ft.sha256_of(material["paths"]["output_model"])

    def test_a_second_build_with_one_worker_must_give_the_same_probabilities_and_the_pickle_bytes_are_recorded(self, material):
        answer = ft.run_training(material["request"])
        assert answer["reproducibility"] == {"second_build_n_jobs": 1, "predictions_identical": True, "rows_compared": 80, "pickle_bytes_identical": True}
        first = material["paths"]["output_model"].read_bytes()
        ft.run_training(material["request"])
        assert material["paths"]["output_model"].read_bytes() == first, "a rerun in the same process gives the same bytes"

    def test_a_build_that_is_not_reproducible_is_refused(self, material, monkeypatch):
        real = ft.fit_and_dump
        builds: list[Any] = []

        def unstable(parameters, features, labels, path, *, n_jobs="as read"):
            builds.append(n_jobs)
            changed = dict(parameters, random_state=parameters["random_state"] + (0 if n_jobs == "as read" else 1))
            return real(changed, features, labels, path, n_jobs=n_jobs)

        monkeypatch.setattr(ft, "fit_and_dump", unstable)
        with pytest.raises(ft.TrainingError, match="not reproducible.*It was not installed"):
            ft.run_training(material["request"])
        assert builds == ["as read", 1]

    def test_it_records_the_paper_style_metrics_of_both_forests_on_each_part_and_how_they_agree(self, material):
        import joblib

        answer = ft.run_training(material["request"])
        for kind in ("retrained", "authors"):
            for part, n in (("train", 48), ("test", 20), ("validation", 12)):
                record = answer["metrics"][kind][part]
                assert record["n"] == n and set(record) == {"n", *ft.METRIC_NAMES, "confusion"}
                assert sum(record["confusion"].values()) == n and 0 <= record["accuracy"] <= 1 and -1 <= record["mcc"] <= 1
                assert record["sensitivity"] == record["recall"], "the script's sensitivity is the recall of class 1"
        new, authors = joblib.load(material["paths"]["output_model"]), joblib.load(material["paths"]["authors_model"])
        matrix = material["matrix"].set_index(ft.ID_COLUMN)
        test = matrix.loc[[material["ids"][i] for i in material["parts"]["test"]]]
        x = test.drop(columns=[ft.LABEL_COLUMN])
        differ = [name for name, a, b in zip(test.index, new.predict(x), authors.predict(x), strict=True) if a != b]
        assert answer["agreement"]["test"]["disagree"] == differ and answer["agreement"]["test"]["agree"] == 20 - len(differ)
        held = answer["agreement"]["held_out"]
        assert held["n"] == 32 and held["agree"] == 32 - len(held["disagree"]) and held["rate"] == round(held["agree"] / 32, 4)
        assert set(held["disagree"]) == set(answer["agreement"]["test"]["disagree"]) | set(answer["agreement"]["validation"]["disagree"]), "held out = test + validation"
        assert answer["paper_table_2"]["accuracy"] == 0.7741 and answer["paper_table_2"]["mcc"] == 0.5509 and answer["paper_table_2"]["part"] == "validation"

    def test_a_disagreement_with_the_authors_forest_is_recorded_and_never_a_failure(self, tmp_path):
        answer = ft.run_training(build_material(tmp_path, authors_seed=11)["request"])
        assert answer["agreement"]["held_out"]["n"] == 32 and answer["agreement"]["held_out"]["rate"] is not None
        assert answer["structure"]["trees"] == 12

    def test_the_same_forest_has_every_tree_with_the_same_structure(self, material):
        import joblib

        ft.run_training(material["request"])
        forest = joblib.load(material["paths"]["output_model"])
        assert ft.structure_comparison(forest, forest) == {"trees": 12, "same_structure": 12, "max_threshold_difference": 0.0}
        other = joblib.load(material["paths"]["authors_model"])
        comparison = ft.structure_comparison(forest, other)
        assert comparison["trees"] == 12 and comparison["same_structure"] < 12, "a forest of another seed has other trees"
        assert ft.structure_comparison(forest, type("F", (), {"estimators_": forest.estimators_[:3]})()) == {"trees": [12, 3], "same_structure": None, "max_threshold_difference": None}

    def test_the_agreement_function_counts_classes_and_the_largest_probability_difference(self):
        import numpy

        record = ft.agreement(["a", "b", "c"], [1, 0, 1], [1, 1, 1], numpy.array([[0.2, 0.8], [0.9, 0.1], [0.4, 0.6]]), numpy.array([[0.1, 0.9], [0.3, 0.7], [0.4, 0.6]]))
        assert record == {"n": 3, "agree": 2, "rate": 0.6667, "disagree": ["b"], "max_probability_difference": 0.6}
        assert ft.agreement([], [], [], numpy.zeros((0, 2)), numpy.zeros((0, 2)))["rate"] is None

    def test_the_metrics_are_the_scripts_own_definitions(self):
        record = ft.forest_metrics([1, 1, 1, 0, 0, 0, 0, 0], [1, 1, 0, 0, 0, 0, 1, 1], [0.9, 0.8, 0.4, 0.2, 0.1, 0.3, 0.7, 0.6])
        assert record["confusion"] == {"tn": 3, "fp": 2, "fn": 1, "tp": 2}
        assert (record["accuracy"], record["precision"], record["recall"], record["specificity"]) == (0.625, 0.5, 0.666667, 0.6)
        assert record["sensitivity"] == record["recall"] and record["f1"] == round(2 * 0.5 * (2 / 3) / (0.5 + 2 / 3), 6)

    @pytest.mark.parametrize(
        ("mutate", "message"),
        [
            ("absent", "the matrix does not hold"),
            ("repeated", "repeats a protein"),
            ("label", "labels of the test split are not the matrix's"),
            ("incomplete", "hold 79 proteins, the matrix 80"),
        ],
    )
    def test_a_split_that_is_not_the_matrixs_own_is_refused(self, material, mutate, message):
        import pandas

        split = pandas.read_csv(material["split_paths"]["test"])
        if mutate == "absent":
            split.loc[0, ft.ID_COLUMN] = "positive_NOT_IN_THE_MATRIX"
        elif mutate == "repeated":
            split.loc[0, ft.ID_COLUMN] = pandas.read_csv(material["split_paths"]["train"]).loc[0, ft.ID_COLUMN]
        elif mutate == "label":
            split.loc[0, ft.LABEL_COLUMN] = 1 - split.loc[0, ft.LABEL_COLUMN]
        elif mutate == "incomplete":
            split = split.iloc[1:]
        split.to_csv(material["split_paths"]["test"], index=False)
        with pytest.raises(ft.TrainingError, match=message):
            ft.run_training(material["request"])
        assert not material["paths"]["output_model"].exists() or message.startswith("hold"), "nothing is fitted on a split that is not the matrix's"

    def test_a_matrix_that_does_not_run_from_the_id_to_the_label_is_refused(self, material):
        material["matrix"].rename(columns={ft.LABEL_COLUMN: "y"}).to_csv(material["paths"]["matrix"], index=False)
        with pytest.raises(ft.TrainingError, match="does not run from protein_ids to label"):
            ft.run_training(material["request"])

    def test_an_authors_forest_fitted_on_other_columns_is_refused(self, material, tmp_path):
        import joblib
        from sklearn.ensemble import RandomForestClassifier

        other = RandomForestClassifier(n_estimators=3, random_state=1).fit(material["matrix"].drop(columns=[ft.ID_COLUMN, ft.LABEL_COLUMN, "f5"]), material["labels"])
        joblib.dump(other, material["paths"]["authors_model"])
        with pytest.raises(ft.TrainingError, match="not fitted on the columns of the matrix"):
            ft.run_training(material["request"])

    def test_a_missing_file_is_a_refusal_naming_the_setup_command(self, material):
        material["paths"]["training_script"].unlink()
        with pytest.raises(ft.TrainingError, match="training script .* does not exist: 'funsuite setup --tools funvfpred' installs it"):
            ft.run_training(material["request"])

    def test_a_newer_request_format_is_refused(self, material):
        with pytest.raises(ft.TrainingError, match="format version 9"):
            ft.run_training({**material["request"], "version": 9})

    def test_main_writes_the_answer_whole_or_not_at_all(self, material, tmp_path, capsys):
        request_file, response = tmp_path / "request.json", tmp_path / "response.json"
        request_file.write_text(json.dumps(material["request"]), encoding="utf-8")
        assert ft.main([str(request_file), str(response)]) == 0 and json.loads(response.read_text())["version"] == 1 and not (tmp_path / "response.json.partial").exists()
        response.unlink()
        material["paths"]["training_script"].write_text("x = 1\n", encoding="utf-8")
        assert ft.main([str(request_file), str(response)]) == 1 and not response.exists()
        assert "FunVFPred trainer refused" in capsys.readouterr().err
        assert ft.main([str(tmp_path / "missing.json"), str(response)]) == 2 and ft.main([]) == 2


# --------------------------------------------------------------------------------------------------------------------
# The launcher: the real process, request and answer parser around a stand-in trainer

STAND_IN_TRAINER = '''#!/usr/bin/env python3
"""Stand-in for funvfpred_train.py: same command line, same request, a canned answer; records its environment."""
import hashlib, json, os, sys
request = json.load(open(sys.argv[1]))
with open(os.environ["STAND_IN_SEEN"], "w") as seen:
    json.dump({"argv": sys.argv[1:], "flags_isolated": sys.flags.isolated, "dont_write_bytecode": sys.flags.dont_write_bytecode, "request": request,
               "pythonpath": os.environ.get("PYTHONPATH"), "omp": os.environ.get("OMP_NUM_THREADS"), "loky": os.environ.get("LOKY_MAX_CPU_COUNT"), "cwd": os.getcwd()}, seen)
mode = os.environ.get("STAND_IN_MODE", "ok")
print("FunVFPred stand-in trainer", flush=True)
if mode == "crash":
    print("boom: the matrix has no label column")
    sys.exit(1)
body = b"retrained pickle"
open(request["output_model"], "wb").write(body)
sha = hashlib.sha256(body).hexdigest() if mode != "wrong_sha" else "0" * 64
answer = {
    "version": 1, "method": "funsuite-heuristic:funvfpred-retrain", "parameters": {"random_forest": {"random_state": 42}},
    "split": {"train": {"n": 862}}, "software": {"scikit-learn": "1.6.1"}, "model": {"bytes": len(body), "sha256": sha},
    "reproducibility": {"predictions_identical": mode != "irreproducible", "pickle_bytes_identical": True}, "metrics": {}, "agreement": {"held_out": {"n": 370, "agree": 369}}, "structure": {},
}
json.dump(answer, open(sys.argv[2], "w"))
'''


class TestTheLauncher:
    @pytest.fixture
    def stand_in(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        root = tmp_path / "assets"
        root.mkdir()
        script = tmp_path / "stand_in_trainer.py"
        script.write_text(STAND_IN_TRAINER, encoding="utf-8")
        env = tmp_path / "funsuite-funvfpred"
        (env / "bin").mkdir(parents=True)
        (env / "bin" / "python").symlink_to(sys.executable)
        monkeypatch.setenv("FUNSUITE_FUNVFPRED_ENV", str(env))
        monkeypatch.setenv("STAND_IN_SEEN", str(tmp_path / "seen.json"))
        monkeypatch.setattr(fv, "FUNVFPRED_TRAIN_SCRIPT", script)
        return root, tmp_path / "seen.json"

    def test_it_runs_the_trainer_isolated_with_the_pinned_paths_and_installs_the_pickle_it_checked(self, stand_in, monkeypatch):
        root, seen_path = stand_in
        monkeypatch.setenv("PYTHONPATH", "/somewhere")
        answer = fv.retrain_forest(root, threads=3)
        seen = json.loads(seen_path.read_text())
        assert seen["flags_isolated"] == 1 and seen["dont_write_bytecode"] == 1 and seen["pythonpath"] is None, "python -I -B, no host PYTHONPATH"
        assert seen["omp"] == "3" and seen["loky"] == "3", "the forest's workers are the job's CPUs, not every CPU of the host"
        request = seen["request"]
        assert request["matrix"] == str(root / fv.TRAINING_MATRIX) and request["training_script"] == str(root / fv.TRAINING_SCRIPT)
        assert request["splits"] == {part: str(root / path) for part, path in fv.TRAINING_SPLITS.items()} and request["authors_model"] == str(root / fv.MODEL_FILE)
        assert request["output_model"] == str(root / (fv.RETRAINED_MODEL_FILE + ".part")), "the pickle is built beside its place and moved when it has been checked"
        assert (root / fv.RETRAINED_MODEL_FILE).read_bytes() == b"retrained pickle" and not (root / (fv.RETRAINED_MODEL_FILE + ".part")).exists()
        assert answer["model"]["sha256"] == hashlib.sha256(b"retrained pickle").hexdigest()

    @pytest.mark.parametrize(
        ("mode", "message"),
        [
            ("wrong_sha", "is not the file the trainer reported"),
            ("irreproducible", "not shown to be reproducible"),
            ("crash", "(?s)stand_in_trainer.py exited with 1.*boom: the matrix has no label column"),
        ],
    )
    def test_a_trainer_that_fails_or_misreports_installs_nothing(self, stand_in, monkeypatch, mode, message):
        root, _ = stand_in
        monkeypatch.setenv("STAND_IN_MODE", mode)
        (root / "model").mkdir()
        (root / fv.RETRAINED_MODEL_FILE).write_bytes(b"the forest from an earlier setup")
        with pytest.raises(fv.FunvfpredError, match=message):
            fv.retrain_forest(root)
        assert (root / fv.RETRAINED_MODEL_FILE).read_bytes() == b"the forest from an earlier setup", "the earlier forest is replaced only by a checked one"
        assert not (root / (fv.RETRAINED_MODEL_FILE + ".part")).exists()

    def test_an_answer_that_is_not_the_protocol_is_refused(self, stand_in, tmp_path):
        root, _ = stand_in
        (tmp_path / "other.py").write_text("import json, sys\njson.dump({'version': 7}, open(sys.argv[2], 'w'))\n", encoding="utf-8")
        fv.FUNVFPRED_TRAIN_SCRIPT = tmp_path / "other.py"  # restored by monkeypatch of the fixture
        with pytest.raises(fv.FunvfpredError, match="unexpected format"):
            fv.retrain_forest(root)

    def test_an_unconfigured_environment_is_a_loud_error_naming_the_variable_and_the_command(self, stand_in, monkeypatch):
        root, _ = stand_in
        monkeypatch.delenv("FUNSUITE_FUNVFPRED_ENV")
        with pytest.raises(fv.FunvfpredError, match="FUNSUITE_FUNVFPRED_ENV.*funsuite setup --tools funvfpred|funsuite setup --tools funvfpred.*FUNSUITE_FUNVFPRED_ENV"):
            fv.retrain_forest(root)

    def test_nothing_is_downloaded_at_run_time_and_retraining_is_installation_only(self):
        text = (SRC / "funvfpred.py").read_text(encoding="utf-8")
        retrain = text.split("def retrain_forest(")[1].split("def _checked_training_answer(")[0]
        assert "urlopen" not in retrain and "_download" not in retrain
        runtime = (SRC / "bgc_annotate" / "funvfpred.py").read_text(encoding="utf-8")
        assert "retrain_forest" not in runtime and "bootstrap_funvfpred" not in runtime, "a run never retrains"


# --------------------------------------------------------------------------------------------------------------------
# The training set, for the overlap that T688 must declare


def write_training_root(root: Path) -> dict[str, str]:
    """Six proteins of the 'authors' set': four in the training part, one in test and one in validation; the sequences are 60 to 90 residues of a fixed alphabet."""
    sequences = {
        "positive_P1": "MKTAYIAKQRQISFVKSHFSRQLEERLGLIEVQAPILSRVGDGTQDNLSGAEKAVQVKVKALPDAQFEVV",
        "positive_P2": "MSDTNENNASETPDVKPDLQGQGDAPKSETHINLKVSDGSSEIFFKIKKTTPLRRLMEAFAKRQGKEMDSLRFLYDG",
        "negative_N1": "MATSGGLQREMEDAANSIESLRVSDLKAICRSISLGVTGRKVELQDRIKQFIKQSMAKGHIDPWRPKAIKILAQKAILNED",
        "negative_N2": "MGSSHHHHHHSSGLVPRGSHMASMTGGQQMGRGSEFELRRQACGRTRAPPPPPLRSGCGKLPDVNNRGQSLVPT",
        "positive_P3": "MNFLRGFAVFATLASAEKVHYGPDGNLYTVKPSGDGHLRFDVVTSTLLEDPKVVVNKELNFLKSYRN",
        "negative_N3": "MTEYKLVVVGAGGVGKSALTIQLIQNHFVDEYDPTIEDSYRKQVVIDGETCLLDILDTAGQEEYSAMRDQ",
    }
    parts = {"train": ["positive_P1", "positive_P2", "negative_N1", "negative_N2"], "test": ["positive_P3"], "validation": ["negative_N3"]}
    base = root / fv.TRAINING_DIR
    (base / "DATA").mkdir(parents=True)
    (base / "FILES").mkdir(parents=True)
    (root / fv.TRAINING_FASTA).write_text("".join(f">{name}\n{sequence}\n" for name, sequence in sequences.items()), encoding="utf-8")
    label = lambda name: 1 if name.startswith("positive") else 0  # noqa: E731
    (root / fv.TRAINING_LABELS).write_text("protein_ids,label\n" + "".join(f"{name},{label(name)}\n" for name in sequences), encoding="utf-8")
    for part, names in parts.items():
        with gzip.open(root / fv.TRAINING_SPLITS[part], "wt", encoding="utf-8", newline="") as handle:
            handle.write("protein_ids,AAC_1,label\n" + "".join(f"{name},0.1,{label(name)}\n" for name in names))
    return sequences


STAND_IN_DIAMOND = '''#!/usr/bin/env python3
"""Stand-in for DIAMOND: makedb touches the database; blastp answers a canned table by the query's name and records its command line."""
import json, os, sys
args = sys.argv[1:]
open(os.environ["STAND_IN_DIAMOND_SEEN"], "a").write(json.dumps(args) + "\\n")
if args[0] == "makedb":
    open(args[args.index("--db") + 1] + ".dmnd", "w").write("database")
    sys.exit(0)
if os.environ.get("STAND_IN_DIAMOND_FAIL"):
    print("diamond: out of memory", file=sys.stderr)
    sys.exit(3)
queries = [line[1:].strip() for line in open(args[args.index("--query") + 1]) if line.startswith(">")]
rows = {
    "q_near": [("positive_P2", 97.5, 100.0, 96.0, 300.0)],
    "q_homolog": [("negative_N1", 55.0, 80.0, 70.0, 150.0)],
    "q_weak": [("negative_N2", 30.0, 90.0, 90.0, 80.0)],
    "q_short_cover": [("positive_P3", 99.0, 40.0, 100.0, 90.0)],
    "q_two": [("positive_P1", 41.0, 70.0, 70.0, 100.0), ("negative_N3", 99.0, 100.0, 100.0, 400.0), ("positive_P2", 97.0, 100.0, 100.0, 399.0)],
}
with open(args[args.index("--out") + 1], "w") as out:
    for name in queries:
        for target, pident, qcov, scov, bits in rows.get(name, []):
            out.write("\\t".join([name, target, str(pident), "60", "60", "70", "1", "60", "1", "60", "1e-30", str(bits), str(qcov), str(scov)]) + "\\n")
'''


@pytest.fixture
def training_root(tmp_path: Path) -> Path:
    root = tmp_path / "assets"
    write_training_root(root)
    return root


@pytest.fixture
def diamond(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    script = tmp_path / "diamond"
    script.write_text(f"#!{sys.executable}\n" + STAND_IN_DIAMOND.split("\n", 1)[1], encoding="utf-8")
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("STAND_IN_DIAMOND_SEEN", str(tmp_path / "diamond_seen.txt"))
    return str(script)


def fresh_limit() -> TimeLimit:
    """A ten-minute limit that starts now. A limit made when the module is imported starts at collection, so it
    ends ten minutes into the test session whatever the test does."""
    return TimeLimit.fixed("test", 600, "test")


class TestTheTrainingSetReader:
    def test_all_is_the_authors_set_and_training_the_rows_the_forests_were_fitted_on(self, training_root):
        everything = fv.read_training_set(training_root)
        assert [p.identifier for p in everything] == ["positive_P1", "positive_P2", "negative_N1", "negative_N2", "positive_P3", "negative_N3"]
        assert [(p.accession, p.label, p.split) for p in everything] == [
            ("P1", 1, "train"), ("P2", 1, "train"), ("N1", 0, "train"), ("N2", 0, "train"), ("P3", 1, "test"), ("N3", 0, "validation")
        ]
        trained = fv.read_training_set(training_root, scope="training")
        assert [p.identifier for p in trained] == ["positive_P1", "positive_P2", "negative_N1", "negative_N2"] and {p.split for p in trained} == {"train"}
        assert fv.OVERLAP_SCOPES == ("all", "training") and fv.SCOPE_ALL == "all", "the careful side is the default"

    def test_the_sequences_are_the_files_own(self, tmp_path, training_root):
        sequences = write_training_root(tmp_path / "again")
        assert {p.identifier: p.sequence for p in fv.read_training_set(training_root)} == sequences

    @pytest.mark.parametrize(
        ("damage", "message"),
        [
            ("missing", "training material is not installed.*funsuite setup --tools funvfpred"),
            ("label", "label of positive_P1 in the train split is not the one of labels.csv"),
            ("twice", "is in two parts of the authors' split"),
            ("fasta", "do not hold the same proteins"),
            ("unlabelled", "label of positive_P2 in the train split is not the one of labels.csv"),
            ("extra", "do not hold the same proteins"),
        ],
    )
    def test_files_that_disagree_are_refused_not_reconciled(self, training_root, damage, message):
        if damage == "missing":
            (training_root / fv.TRAINING_FASTA).unlink()
        elif damage == "label":
            (training_root / fv.TRAINING_LABELS).write_text((training_root / fv.TRAINING_LABELS).read_text().replace("positive_P1,1", "positive_P1,0"), encoding="utf-8")
        elif damage == "twice":
            with gzip.open(training_root / fv.TRAINING_SPLITS["test"], "wt", encoding="utf-8", newline="") as handle:
                handle.write("protein_ids,AAC_1,label\npositive_P3,0.1,1\npositive_P1,0.1,1\n")
        elif damage == "fasta":
            lines = (training_root / fv.TRAINING_FASTA).read_text().splitlines()
            (training_root / fv.TRAINING_FASTA).write_text("\n".join(lines[:-2]) + "\n", encoding="utf-8")
        elif damage == "extra":
            with (training_root / fv.TRAINING_LABELS).open("a", encoding="utf-8") as handle:
                handle.write("negative_N9,0\n")
        else:
            (training_root / fv.TRAINING_LABELS).write_text("protein_ids,label\npositive_P1,1\n", encoding="utf-8")
        with pytest.raises(fv.FunvfpredError, match=message):
            fv.read_training_set(training_root)

    def test_an_unknown_scope_is_refused(self, training_root):
        with pytest.raises(fv.FunvfpredError, match="unknown training-set scope 'some'"):
            fv.read_training_set(training_root, scope="some")


class TestTheOverlapStrata:
    def test_the_strata_and_floors_are_those_of_t688s_effectorp_measurement(self):
        assert fv.OVERLAP_STRATA == ("identical_or_near", "homologous", "none")
        spec = importlib.util.spec_from_file_location("virulence_calibration_overlap", BENCHMARK)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        assert (TOOL_DEFAULTS["funvfpred"]["training_overlap"]["near_min_identity"], TOOL_DEFAULTS["funvfpred"]["training_overlap"]["near_min_coverage"]) == module.OVERLAP_NEAR
        assert (TOOL_DEFAULTS["funvfpred"]["training_overlap"]["homologous_min_identity"], TOOL_DEFAULTS["funvfpred"]["training_overlap"]["homologous_min_coverage"]) == module.OVERLAP_HOMOLOG
        for identity, coverage in ((100.0, 1.0), (95.0, 0.90), (97.0, 0.89), (94.99, 1.0), (40.0, 0.60), (39.9, 1.0), (80.0, 0.59), (10.0, 0.1)):
            hit = {"pident": identity, "qcovhsp": coverage * 100, "scovhsp": coverage * 100}
            assert fv.overlap_stratum(identity, coverage) == module.overlap_class(hit), (identity, coverage)
        assert fv.overlap_stratum(None, None) == "none" == module.overlap_class(None)

    def test_a_search_option_is_t688s_too(self):
        text = BENCHMARK.read_text(encoding="utf-8")
        assert '"--ultra-sensitive", "--evalue", "1e-3", "--max-target-seqs", "5", "--max-hsps", "1"' in text
        assert fv._DIAMOND_COLUMNS == tuple("qseqid sseqid pident length qlen slen qstart qend sstart send evalue bitscore qcovhsp scovhsp".split())


class TestTheOverlapOfQueries:
    def queries(self, training_root: Path) -> dict[str, str]:
        known = {p.identifier: p.sequence for p in fv.read_training_set(training_root)}
        return {
            "twin": known["positive_P2"],
            "twin_with_stop": known["negative_N3"] + "*",
            "q_near": "A" * 60,
            "q_homolog": "C" * 60,
            "q_weak": "D" * 60,
            "q_short_cover": "E" * 60,
            "q_two": "F" * 60,
            "q_nothing": "G" * 60,
        }

    def test_each_query_gets_a_stratum_from_its_best_hit_and_an_identical_one_needs_no_search(self, training_root, diamond, tmp_path):
        result = fv.training_overlap(self.queries(training_root), work=tmp_path / "work", threads=2, root=training_root, diamond=diamond, limit=fresh_limit())
        assert list(result) == list(self.queries(training_root)), "an entry for every query, in order"
        strata = {name: overlap.stratum for name, overlap in result.items()}
        assert strata == {
            "twin": "identical_or_near", "twin_with_stop": "identical_or_near", "q_near": "identical_or_near", "q_homolog": "homologous", "q_weak": "none",
            "q_short_cover": "none", "q_two": "identical_or_near", "q_nothing": "none",
        }
        assert result["twin"].exact and result["twin"].training_protein == "positive_P2" and result["twin"].identity == 100.0 and result["twin"].training_split == "train"
        assert result["twin_with_stop"].exact and result["twin_with_stop"].training_protein == "negative_N3" and result["twin_with_stop"].training_split == "validation"
        assert not result["q_near"].exact and (result["q_near"].training_protein, result["q_near"].identity, result["q_near"].coverage) == ("positive_P2", 97.5, 0.96), "the coverage of both proteins (the smaller of the two)"
        assert result["q_two"].training_protein == "negative_N3" and result["q_two"].training_label == 0, "the best hit is the highest bit score, not the highest identity or the first"
        assert result["q_nothing"].training_protein is None and result["q_nothing"].identity is None
        assert result["q_homolog"].training_label == 0 and result["q_homolog"].training_split == "train"
        seen = [json.loads(line) for line in (tmp_path / "diamond_seen.txt").read_text().splitlines()]
        assert [a[0] for a in seen] == ["makedb", "blastp"]
        blastp = seen[1]
        for flag, value in (("--ultra-sensitive", None), ("--evalue", "0.001"), ("--max-target-seqs", "5"), ("--max-hsps", "1"), ("--outfmt", "6"), ("--threads", "2")):
            assert flag in blastp and (value is None or blastp[blastp.index(flag) + 1] == value), flag
        subject = (tmp_path / "work" / "training.faa").read_text()
        assert subject.count(">") == 6, "scope all: the six proteins of the set"

    def test_scope_training_searches_only_the_rows_the_forests_were_fitted_on(self, training_root, diamond, tmp_path):
        known = {p.identifier: p.sequence for p in fv.read_training_set(training_root)}
        result = fv.training_overlap({"held_out_twin": known["positive_P3"], "trained_twin": known["positive_P1"]}, work=tmp_path / "w", root=training_root, scope="training", diamond=diamond, limit=fresh_limit())
        assert result["held_out_twin"].stratum == "none" and result["trained_twin"].stratum == "identical_or_near"
        assert (tmp_path / "w" / "training.faa").read_text().count(">") == 4
        everything = fv.training_overlap({"held_out_twin": known["positive_P3"]}, work=tmp_path / "w2", root=training_root, diamond=diamond, limit=fresh_limit())
        assert everything["held_out_twin"].stratum == "identical_or_near" and everything["held_out_twin"].training_split == "test"

    def test_only_identical_queries_run_no_search(self, training_root, diamond, tmp_path):
        known = {p.identifier: p.sequence for p in fv.read_training_set(training_root)}
        fv.training_overlap({"a": known["positive_P1"]}, work=tmp_path / "w", root=training_root, diamond=diamond, limit=fresh_limit())
        assert not (tmp_path / "diamond_seen.txt").exists(), "DIAMOND is not started for proteins that are identical to a training protein"

    def test_a_diamond_failure_and_a_bad_accession_are_loud(self, training_root, diamond, tmp_path, monkeypatch):
        monkeypatch.setenv("STAND_IN_DIAMOND_FAIL", "1")
        with pytest.raises(fv.FunvfpredError, match="DIAMOND failed .blastp, exit 3.: diamond: out of memory"):
            fv.training_overlap({"q_near": "A" * 60}, work=tmp_path / "w", root=training_root, diamond=diamond, limit=fresh_limit())
        with pytest.raises(fv.FunvfpredError, match="holds a space"):
            fv.training_overlap({"two words": "A" * 60}, work=tmp_path / "w2", root=training_root, diamond=diamond, limit=fresh_limit())

    def test_the_overlap_table_is_what_t688s_m3_reads_with_overlap_and_has_no_header_line(self, training_root, diamond, tmp_path):
        result = fv.training_overlap(self.queries(training_root), work=tmp_path / "w", root=training_root, diamond=diamond, limit=fresh_limit())
        table = fv.write_overlap_table(result, tmp_path / "overlap.tsv")
        lines = table.read_text().splitlines()
        assert len(lines) == len(result) and not lines[0].startswith("accession"), "a header line would be read by m3 as the accession 'accession'"
        # m3's own reading of --overlap (cmd_m3 -> read_overlap_table): every line of two or more cells is (accession, stratum, best hit)
        read = {row[0]: row[1] for row in csv.reader(table.open(encoding="utf-8"), delimiter="\t") if len(row) >= 2}
        assert read == {name: overlap.stratum for name, overlap in result.items()} and set(read.values()) <= set(fv.OVERLAP_STRATA)
        spec = importlib.util.spec_from_file_location("virulence_calibration_overlap_table", BENCHMARK)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        script_read = module.read_overlap_table(table)
        assert {name: entry["stratum"] for name, entry in script_read.items()} == read
        assert script_read["q_near"]["identity_percent"] == 97.5 and script_read["q_near"]["coverage_of_shorter"] == 0.96 and script_read["q_near"]["training_protein"] == "positive_P2"
        assert script_read["q_near"]["training_label"] == 1 and script_read["q_near"]["training_split"] == "train"
        assert script_read["q_nothing"]["identity_percent"] is None and script_read["q_nothing"]["training_protein"] is None
        near = [line.split("\t") for line in lines if line.startswith("q_near")][0]
        assert near == ["q_near", "identical_or_near", "97.50", "0.9600", "positive_P2", "1", "train"]
        assert [line.split("\t") for line in lines if line.startswith("q_nothing")][0] == ["q_nothing", "none", "", "", "", "", ""]

    def test_the_reader_is_what_the_benchmark_harness_would_call(self):
        text = BENCHMARK.read_text(encoding="utf-8")
        assert "--overlap" in text and "read_overlap_table" in text and 'r["overlap"] != "identical_or_near"' in text, "m3 reads (accession, stratum) and drops identical_or_near from its held-out set"


# --------------------------------------------------------------------------------------------------------------------
# The real program (needs `funsuite setup --tools funvfpred`): the retrained forest against the authors'


@pytest.mark.integration
def test_the_installed_retrained_forest_reproduces_the_authors_validation_headline(tmp_path):
    root = os.environ.get("FUNSUITE_FUNVFPRED_DIR")
    if not root or not os.environ.get("FUNSUITE_FUNVFPRED_ENV") or fv.missing_funvfpred_assets(deep=True):
        pytest.skip("FunVFPred is not installed: run `funsuite setup --tools funvfpred` and set FUNSUITE_FUNVFPRED_DIR and FUNSUITE_FUNVFPRED_ENV")
    record = fv.read_manifest()["retrained"]
    validation = record["metrics"]["retrained"]["validation"]
    assert (record["split"]["train"]["n"], record["split"]["test"]["n"], record["split"]["validation"]["n"]) == (862, 246, 124)
    assert round(validation["accuracy"], 4) == 0.7742 and round(validation["mcc"], 4) == 0.5510, "the paper's Table 2 headline (0.7741, 0.5509)"
    assert record["agreement"]["held_out"]["n"] == 370 and record["agreement"]["held_out"]["rate"] >= 0.99
    assert record["reproducibility"]["predictions_identical"] is True
    assert len(fv.read_training_set()) == 1232 and len(fv.read_training_set(scope="training")) == 862
