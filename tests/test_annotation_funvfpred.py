"""BGC Annotate: the ``funvfpred`` annotator, FunVFPred host-gated to the animal track and E5 until locally calibrated (T683, board decision 79; ``docs/bgc_annotate.md`` §32.13).

The annotator runs FunVFPred (Kaur & Acharya 2026) as FunSuite's own batch driver in the helper environment: upstream's ``predict_virulence`` feature functions (amino-acid
composition, dipeptide deviation, TAPE's UniRep embedding) and its released random forest. The unit tier runs a **stand-in driver script** (a few lines of python that reads
the request of the real launcher, writes an answer in the exact protocol of the real driver and records what environment it was started in) through the real launcher
(``funvfpred.FunvfpredDriver``: the real process, environment, request, answer parser) and the real runner (cache, chunks, reading key, tool runs); the pure functions of the
real driver and its batch loop are tested with stand-ins for the four places torch, TAPE and scikit-learn are used. The real program is the integration test at the end (it needs
``funsuite setup --tools funvfpred``).
"""

from __future__ import annotations

import ast
import csv
import hashlib
import importlib.util
import json
import os
import random
import re
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml
from funsuite_bgc_np import __version__ as FUNSUITE_VERSION
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np import funvfpred as fv
from funsuite_bgc_np import funvfpred_driver as drv
from funsuite_bgc_np import host_context as hc
from funsuite_bgc_np import step_reports
from funsuite_bgc_np.annotation_contract import sequence_key, vocabulary
from funsuite_bgc_np.bgc_annotate import (
    ANNOTATORS,
    annotator_tools,
    default_annotator_names,
    load_scope,
    run_bgc_annotate,
    tools_left_out_for_host,
    tools_left_out_for_input,
)
from funsuite_bgc_np.bgc_annotate import funvfpred as annotator
from funsuite_bgc_np.bgc_annotate import reconcile as rc
from funsuite_bgc_np.bgc_annotate.funvfpred import ANNOTATOR, Funvfpred, level_cap_problem, protein_row, run_funvfpred_command
from funsuite_bgc_np.cli import build_parser
from funsuite_bgc_np.consolidation.models import AnnotationEvidence, BgcAnnotateReport
from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS, TOOL_TIMEOUTS_MIN
from funsuite_bgc_np.reporting import TimeLimit
from funsuite_bgc_np.setup_envs import TOOL_ENVS
from funsuite_bgc_np.setup_tools import KNOWN_TOOLS, SETUP_STEP_BY_TOOL, required_tools_for_step
from test_annotation_reconcile import ALL_DONE, done, ev, run
from test_virulence_axis import CLASSIFIER_RUNS, axis_run, block, phi, with_constant

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "src" / "funsuite_bgc_np"
SAMPLE = "SYN_001"


def fresh_limit() -> TimeLimit:
    """A ten-minute limit that starts now. A limit made when the module is imported starts at collection, so it
    ends ten minutes into the test session whatever the test does."""
    return TimeLimit.fixed("test", 600, "test")


#: Eight synthetic proteins of 60 to 67 residues in two BGCs; the stand-in's call is chosen by ``len(sequence) % 3`` and a length divisible by 7 is skipped.
GENES = [f"SYN_{i:03d}" for i in range(1, 9)]
BGCS = {"BGC_A": GENES[:4], "BGC_B": GENES[4:]}


def _protein(number: int) -> str:
    rng = random.Random(683_000 + number)
    return "M" + "".join(rng.choices("ACDEFGHIKLMNPQRSTVWY", k=59 + number))


PROTEINS = {tag: _protein(number) for number, tag in enumerate(GENES)}
KEYS = {tag: sequence_key(sequence) for tag, sequence in PROTEINS.items()}

#: What the stand-in answers for ``len(sequence) % 3``: (label, probability of the virulent class).
STAND_IN_CALLS = {0: ("Virulent", 0.8), 1: ("Non-Virulent", 0.3), 2: ("Virulent", 0.55)}
SKIP_REASON = "the UniRep tokenizer of TAPE does not know the character(s) '*'"


def _stand_in_call(tag: str) -> tuple[str, float] | None:
    """The call the stand-in makes for gene ``tag`` (``None``: it skips the protein)."""
    length = len(PROTEINS[tag])
    return None if length % 7 == 0 else STAND_IN_CALLS[length % 3]


STAND_IN = f'''#!/usr/bin/env python3
"""Stand-in for funvfpred_driver.py: same command line, same request, same answer; the call is chosen by the length of each sequence. Records its environment."""
import json, os, sys
CALLS = {json.dumps(STAND_IN_CALLS)}
request = json.load(open(sys.argv[1]))
with open(os.environ["STAND_IN_SEEN"], "w") as seen:
    json.dump({{"argv": sys.argv[1:], "flags_isolated": sys.flags.isolated, "dont_write_bytecode": sys.flags.dont_write_bytecode, "request": request,
               "path": os.environ["PATH"].split(os.pathsep)[:2], "pythonpath": os.environ.get("PYTHONPATH"), "omp": os.environ.get("OMP_NUM_THREADS"),
               "cwd": os.getcwd()}}, seen)
proteins = []
for item in request["sequences"]:
    n = len(item["sequence"])
    entry = {{"id": item["id"], "length": n, "unirep_truncated": n > 1024, "label": None, "probability_virulent": None, "probability_non_virulent": None, "skipped": None}}
    if n % 7 == 0:
        entry["skipped"] = {SKIP_REASON!r}
    else:
        label, p = CALLS[str(n % 3)]
        entry.update(label=label, probability_virulent=p, probability_non_virulent=1.0 - p)
    proteins.append(entry)
print("FunVFPred loaded in 0.0 s (stand-in)", flush=True)
json.dump({{"version": 1, "torch": "2.7.0", "python": sys.executable, "threads": request["threads"], "proteins": proteins,
           "proteins_scored": sum(1 for p in proteins if not p["skipped"]), "proteins_skipped": sum(1 for p in proteins if p["skipped"]), "wall_time_s": 0.01}}, open(sys.argv[2], "w"))
'''


class DriverCounter:
    """How many driver processes the runner started."""

    processes = 0


RETRAINED_SHA = "ab" * 32


def retrained_manifest(sha: str = RETRAINED_SHA) -> dict[str, Any]:
    """The part of the manifest ``funsuite setup`` writes that a run reads (T715): the retrained forest, its provenance and how it agrees with the authors' file."""
    return {
        "retrained": {
            "method": "funsuite-heuristic:funvfpred-retrain",
            "model": {"path": fv.RETRAINED_MODEL_FILE, "bytes": 1_344_537, "sha256": sha},
            "inputs": {},
            "parameters": {"random_forest": {"n_estimators": 100, "max_depth": None, "random_state": 42, "n_jobs": -1}},
            "split": {"train": {"n": 862}, "test": {"n": 246}, "validation": {"n": 124}},
            "software": {"scikit-learn": "1.6.1", "python": "3.12.16"},
            "reproducibility": {"predictions_identical": True, "pickle_bytes_identical": True, "second_build_n_jobs": 1, "rows_compared": 1232},
            "agreement": {"held_out": {"n": 370, "agree": 369, "rate": 0.9973, "disagree": ["negative_C5MGC0"]}},
            "metrics": {"retrained": {"validation": {"n": 124, "accuracy": 0.774194, "mcc": 0.550973}}},
        }
    }


class Manifest:
    """The manifest the stand-in installation reads (a test may change it)."""

    data: dict[str, Any] = {}


@pytest.fixture
def installed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A stand-in driver script and a helper environment whose python is this interpreter; the pre-flight of the pinned files is stood in for."""
    root = tmp_path / "assets"
    root.mkdir()
    script = tmp_path / "stand_in_driver.py"
    script.write_text(STAND_IN, encoding="utf-8")
    env = tmp_path / "funsuite-funvfpred"
    (env / "bin").mkdir(parents=True)
    (env / "bin" / "python").symlink_to(sys.executable)
    seen = tmp_path / "stand_in_seen.json"
    monkeypatch.setenv("FUNSUITE_FUNVFPRED_DIR", str(root))
    monkeypatch.setenv("FUNSUITE_FUNVFPRED_ENV", str(env))
    monkeypatch.setenv("STAND_IN_SEEN", str(seen))
    monkeypatch.setattr(fv, "FUNVFPRED_DRIVER_SCRIPT", script)
    monkeypatch.setattr(fv, "missing_funvfpred_assets", lambda root=None, deep=False: [])
    monkeypatch.setattr(fv, "funvfpred_asset_problems", lambda root=None, deep=False: {"files": []})
    Manifest.data = retrained_manifest()
    monkeypatch.setattr(fv, "read_manifest", lambda root=None: Manifest.data)
    DriverCounter.processes = 0
    original = fv.FunvfpredDriver.predict

    def counting(self, sequences):
        DriverCounter.processes += 1
        return original(self, sequences)

    monkeypatch.setattr(fv.FunvfpredDriver, "predict", counting)
    return root


def _seen(tmp_path: Path) -> dict[str, Any]:
    return json.loads((tmp_path / "stand_in_seen.json").read_text(encoding="utf-8"))


def _tree(root: Path) -> Path:
    """A BGC Mining report and GenBank of the synthetic sample (synthetic coordinates; the annotator reads the proteins)."""
    sample = root / SAMPLE
    (sample / "consolidated").mkdir(parents=True, exist_ok=True)
    where = {tag: (100 * n + 1, 100 * n + 30) for n, tag in enumerate(GENES)}
    features = [
        SeqFeature(FeatureLocation(start - 1, end, strand=1), type="CDS", qualifiers={"locus_tag": [tag], "translation": [PROTEINS[tag]]})
        for tag, (start, end) in where.items()
    ]
    record = SeqRecord(Seq("N" * 900), id=SAMPLE, name=SAMPLE, description="test", features=features)
    record.annotations["molecule_type"] = "DNA"
    SeqIO.write([record], str(sample / step_reports.BGC_MINING_GENBANK), "genbank")
    report = {
        "sample_id": SAMPLE,
        "created_at": "2026-11-05T00:00:00Z",
        "bgcs": [
            {
                "consolidated_id": bgc_id,
                "scaffold": SAMPLE,
                "consensus_class": "NRPS",
                "consensus_tier": "Low",
                "max_start": min(where[tag][0] for tag in members),
                "max_end": max(where[tag][1] for tag in members),
                "genes": [{"locus_tag": tag, "start": where[tag][0], "end": where[tag][1], "strand": 1} for tag in members],
                "tool_predictions": [{"tool_name": "FunBGCeX", "original_id": "BGC1", "raw_class": "NRPS", "start": 1, "end": 2}],
                "mobilome": {},
            }
            for bgc_id, members in BGCS.items()
        ],
        "metadata": {"tool_runs": {}},
    }
    (sample / step_reports.BGC_MINING_REPORT).write_text(json.dumps(report), encoding="utf-8")
    return sample


def _run(sample: Path, host: str = "animal") -> BgcAnnotateReport:
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [Funvfpred()], cpus=2, host_context=host)


def _table(sample: Path) -> list[dict[str, Any]]:
    with open(sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR), encoding="utf-8", newline="") as handle:
        return [{**row, "qualifiers": json.loads(row["qualifiers"])} for row in csv.DictReader(handle, delimiter="\t")]


def _table_exists(sample: Path) -> bool:
    return (sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).is_file()


def _row(sample: Path, tag: str) -> dict[str, Any]:
    (found,) = [r for r in _table(sample) if r["locus_tag"] == tag]
    return found


@pytest.fixture
def annotated(tmp_path: Path, installed: Path):
    sample = _tree(tmp_path)
    return sample, _run(sample)


def call(identifier: str = "p1", label: str | None = "Virulent", p1: float | None = 0.8, *, length: int = 300, skipped: str | None = None) -> fv.FunvfpredCall:
    p0 = None if p1 is None else 1.0 - p1
    return fv.FunvfpredCall(identifier, length, length > 1024, label, p1, p0, skipped)


# --------------------------------------------------------------------------------------------------------------------
# The driver's pure functions (no torch) and its batch loop


class TestTheDriverRefusesWhatUpstreamCannotScore:
    def test_the_letters_are_those_of_tapes_unirep_vocabulary(self):
        # tape/tokenizers.py UNIREP_VOCAB of tape-proteins 0.5, written out from the file: M R H K D E S T N Q C U G P A V I F Y W L O X Z B J (and three special tokens)
        assert drv.UNIREP_LETTERS == set("MRHKDESTNQCUGPAVIFYWLOXZBJ") and len(drv.UNIREP_LETTERS) == 26
        assert drv.skip_reason("MKTAYIAKQRX") is None and drv.skip_reason("MKTAYIAKQRBZUJO") is None

    @pytest.mark.parametrize(
        ("sequence", "fragment"),
        [("", "no residue"), ("MKT*", "'*'"), ("mkt", "'m', 'k', 't'"), ("MK-T", "'-'"), ("MKT AYI", "' '")],
    )
    def test_an_empty_protein_or_a_character_tape_does_not_know_is_skipped_with_the_reason(self, sequence, fragment):
        assert fragment in (drv.skip_reason(sequence) or "")

    def test_each_unknown_character_is_named_once_in_order_of_first_appearance(self):
        assert drv.unknown_residues("M*K*-*") == ["*", "-"]

    def test_the_forest_must_have_the_two_classes_in_the_order_upstream_prints(self):
        assert drv.class_probabilities([0, 1], [0.2, 0.8]) == (0.2, 0.8)
        with pytest.raises(drv.BatchError, match="not \\[0, 1\\]"):
            drv.class_probabilities([1, 0], [0.2, 0.8])

    def test_a_scored_answer_carries_upstreams_label_and_both_probabilities(self):
        yes = drv.protein_answer("a", "M" * 10, 1, (0.2, 0.8), None)
        no = drv.protein_answer("b", "M" * 2000, 0, (0.7, 0.3), None)
        assert (yes["label"], yes["probability_virulent"], yes["probability_non_virulent"], yes["unirep_truncated"]) == ("Virulent", 0.8, 0.2, False)
        assert (no["label"], no["unirep_truncated"], no["length"]) == ("Non-Virulent", True, 2000), "upstream encodes only the first 1,024 residues for UniRep"

    def test_the_label_must_be_the_class_of_the_larger_probability_and_a_tie_is_class_zero(self):
        with pytest.raises(drv.BatchError, match="predict\\(\\) gave class 1"):
            drv.protein_answer("a", "MK", 1, (0.9, 0.1), None)
        assert drv.protein_answer("a", "MK", 0, (0.5, 0.5), None)["label"] == "Non-Virulent"
        with pytest.raises(drv.BatchError, match="predict\\(\\) gave class 0"):
            drv.protein_answer("a", "MK", 0, (0.4, 0.6), None)

    def test_a_skipped_answer_has_no_prediction(self):
        entry = drv.protein_answer("a", "MK*", None, None, "reason")
        assert entry["skipped"] == "reason" and entry["label"] is None and entry["probability_virulent"] is None
        with pytest.raises(drv.BatchError, match="no prediction"):
            drv.protein_answer("a", "MK", None, None, None)

    def test_only_the_two_known_warnings_of_upstream_and_tape_are_hidden(self):
        import warnings

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            drv.silence_known_warnings()
            warnings.warn("`torch.nn.utils.weight_norm` is deprecated in favor of parametrizations", FutureWarning, stacklevel=1)
            warnings.warn("Creating a tensor from a list of numpy.ndarrays is extremely slow. Please", UserWarning, stacklevel=1)
            warnings.warn("something else is deprecated", FutureWarning, stacklevel=1)
            warnings.warn("`torch.nn.utils.weight_norm` is deprecated", UserWarning, stacklevel=1)
        assert [str(w.message) for w in caught] == ["something else is deprecated", "`torch.nn.utils.weight_norm` is deprecated"]

    def test_the_constants_are_upstreams(self):
        assert drv.UNIREP_MAX_RESIDUES == TOOL_DEFAULTS["funvfpred"]["unirep_max_residues"] == 1024
        assert (drv.AAC_FEATURES, drv.DDE_FEATURES, drv.UNIREP_FEATURES, drv.FEATURE_COUNT) == (20, 400, 1900, 2320)
        assert (drv.LABEL_VIRULENT, drv.LABEL_NON_VIRULENT, drv.UNIREP_NAME) == ("Virulent", "Non-Virulent", "babbler-1900")


class TestTheBatchLoop:
    @staticmethod
    def request(sequences: list[tuple[str, str]], **extra: Any) -> dict[str, Any]:
        return {"version": 1, "sequences": [{"id": a, "sequence": b} for a, b in sequences], "threads": 3, **extra}

    @staticmethod
    def stand_ins(calls: list[int]):
        def featurize(upstream, sequences):
            calls.append(len(sequences))
            return [len(s) for s in sequences]

        def score(forest, features):
            predicted = [1 if f % 2 == 0 else 0 for f in features]
            return predicted, [(0.25, 0.75) if p else (0.75, 0.25) for p in predicted]

        return {"load": lambda request: (None, None), "featurize": featurize, "score": score, "configure": lambda threads: f"torch-stand-in-{threads}"}

    def test_it_answers_every_protein_in_order_and_skips_what_upstream_cannot_read(self, capsys):
        calls: list[int] = []
        answer = drv.run_batch(self.request([("a", "M" * 10), ("b", "M*"), ("c", "M" * 7), ("d", "")]), **self.stand_ins(calls))
        assert [p["id"] for p in answer["proteins"]] == ["a", "b", "c", "d"]
        assert [p["label"] for p in answer["proteins"]] == ["Virulent", None, "Non-Virulent", None]
        assert [bool(p["skipped"]) for p in answer["proteins"]] == [False, True, False, True]
        assert calls == [2], "only the two scorable proteins reach upstream's functions, in one call"
        assert (answer["proteins_scored"], answer["proteins_skipped"], answer["torch"], answer["threads"]) == (2, 2, "torch-stand-in-3", 3)
        assert "FunVFPred loaded" in capsys.readouterr().out

    def test_progress_splits_the_calls_and_each_call_prints_a_line(self, capsys):
        calls: list[int] = []
        drv.run_batch(self.request([(f"p{i}", "M" * (5 + i)) for i in range(5)], progress_every=2), **self.stand_ins(calls))
        assert calls == [2, 2, 1]
        assert capsys.readouterr().out.count("FunVFPred scored") == 3

    def test_two_sequences_with_one_identifier_are_refused(self):
        with pytest.raises(drv.BatchError, match="same identifier"):
            drv.run_batch(self.request([("a", "MK"), ("a", "MKT")]), **self.stand_ins([]))

    def test_a_request_of_a_newer_format_is_refused(self):
        with pytest.raises(drv.BatchError, match="format version 9"):
            drv.run_batch({**self.request([("a", "MK")]), "version": 9}, **self.stand_ins([]))

    def test_a_forest_that_answers_the_wrong_number_of_proteins_is_refused(self):
        ins = self.stand_ins([])
        ins["score"] = lambda forest, features: ([1], [(0.2, 0.8)])
        with pytest.raises(drv.BatchError, match="answered 1 protein"):
            drv.run_batch(self.request([("a", "MK"), ("b", "MKT")]), **ins)

    def test_main_writes_the_answer_whole_or_not_at_all(self, tmp_path, monkeypatch, capsys):
        request, response = tmp_path / "request.json", tmp_path / "response.json"
        request.write_text(json.dumps(self.request([("a", "M" * 10)])), encoding="utf-8")
        monkeypatch.setattr(drv, "run_batch", lambda req: {"version": 1, "proteins": []})
        assert drv.main([str(request), str(response)]) == 0 and json.loads(response.read_text()) == {"version": 1, "proteins": []}
        response.unlink()

        def refuse(req):
            raise drv.BatchError("no thanks")

        monkeypatch.setattr(drv, "run_batch", refuse)
        assert drv.main([str(request), str(response)]) == 1 and not response.exists() and not response.with_name("response.json.partial").exists()
        assert "refused the batch: no thanks" in capsys.readouterr().err
        assert drv.main([str(tmp_path / "missing.json"), str(response)]) == 2 and drv.main([]) == 2


class TestTheDriverPointsTapeAtTheLocalFilesAndMakesNoRequest:
    @pytest.fixture
    def fake_upstream(self, tmp_path, monkeypatch):
        """Upstream's module, TAPE and joblib stood in for by modules that record what they were asked; nothing is imported from the environment."""
        code = tmp_path / "code"
        code.mkdir()
        (code / "predict_virulence.py").write_text("MARKER = 'upstream stand-in'\n", encoding="utf-8")
        for name, content in (("rf_model.joblib", b"forest"), ("config.json", b"{}"), ("weights.bin", b"weights")):
            (tmp_path / name).write_bytes(content)
        asked: dict[str, Any] = {"loaded": []}

        class Config:
            pretrained_config_archive_map = {"babbler-1900": "https://s3.amazonaws.com/songlabdata/proteindata/pytorch-models/unirep-base-config.json"}

        class UniRepModel:
            config_class = Config
            pretrained_model_archive_map = {"babbler-1900": "https://s3.amazonaws.com/songlabdata/proteindata/pytorch-models/unirep-base-pytorch_model.bin"}

        class Forest:
            n_features_in_ = 2320
            classes_ = [0, 1]
            n_jobs = -1  # a pickle records the n_jobs of the script that fitted it (the retrained forest: -1)

            def set_params(self, **params):
                self.__dict__.update(params)
                return self

        tape = ModuleType("tape")
        tape.UniRepModel = UniRepModel
        tokenizers = ModuleType("tape.tokenizers")
        tokenizers.UNIREP_VOCAB = {token: i for i, token in enumerate(["<pad>", *drv.UNIREP_LETTERS, "<cls>", "<sep>"])}
        joblib = ModuleType("joblib")
        joblib.load = lambda path: asked["loaded"].append(str(path)) or Forest()
        for name, module in (("tape", tape), ("tape.tokenizers", tokenizers), ("joblib", joblib)):
            monkeypatch.setitem(sys.modules, name, module)
        monkeypatch.delitem(sys.modules, "predict_virulence", raising=False)
        request = {
            "code_dir": str(code),
            "model": str(tmp_path / "rf_model.joblib"),
            "unirep_config": str(tmp_path / "config.json"),
            "unirep_weights": str(tmp_path / "weights.bin"),
        }
        yield request, asked, UniRepModel, Config
        sys.modules.pop("predict_virulence", None)

    def test_the_two_babbler_entries_become_the_pinned_local_paths_and_the_forest_is_loaded_from_the_pinned_file(self, fake_upstream, tmp_path):
        request, asked, UniRepModel, Config = fake_upstream
        upstream, forest = drv.load_upstream(request)
        assert upstream.MARKER == "upstream stand-in", "upstream's module is imported from the pinned code directory, unchanged"
        assert UniRepModel.pretrained_model_archive_map["babbler-1900"] == str(tmp_path / "weights.bin")
        assert Config.pretrained_config_archive_map["babbler-1900"] == str(tmp_path / "config.json")
        assert not any(str(v).startswith(("http", "s3")) for v in (*UniRepModel.pretrained_model_archive_map.values(), *Config.pretrained_config_archive_map.values()))
        assert asked["loaded"] == [str(tmp_path / "rf_model.joblib")] and forest.n_features_in_ == 2320
        assert forest.n_jobs == 1, "a run predicts serially whatever n_jobs the pickle records: the job's CPUs are its allocation"
        assert str(Path(request["code_dir"])) not in sys.path, "the code directory is not left on sys.path"

    def test_a_missing_file_is_a_refusal_naming_the_setup_command(self, fake_upstream, tmp_path):
        request, *_ = fake_upstream
        (tmp_path / "weights.bin").unlink()
        with pytest.raises(drv.BatchError, match="UniRep weights.*funsuite setup --tools funvfpred"):
            drv.load_upstream(request)

    def test_a_forest_with_another_number_of_features_is_refused(self, fake_upstream, monkeypatch):
        request, *_ = fake_upstream
        sys.modules["joblib"].load = lambda path: type("F", (), {"n_features_in_": 20})()
        with pytest.raises(drv.BatchError, match="expects 20 features"):
            drv.load_upstream(request)

    def test_a_tape_whose_vocabulary_changed_is_refused(self, fake_upstream):
        request, *_ = fake_upstream
        sys.modules["tape.tokenizers"].UNIREP_VOCAB = {**sys.modules["tape.tokenizers"].UNIREP_VOCAB, "@": 99}
        with pytest.raises(drv.BatchError, match="vocabulary is not the one"):
            drv.load_upstream(request)


# --------------------------------------------------------------------------------------------------------------------
# The launcher: the real process, request and answer parser around the stand-in driver


class TestTheLauncher:
    def test_it_runs_the_driver_isolated_with_the_pinned_paths_and_reads_its_answer(self, tmp_path, installed):
        proteins = [(KEYS[tag], PROTEINS[tag]) for tag in GENES[:3]]
        driver = fv.FunvfpredDriver(threads=3, time_limit=fresh_limit())
        calls = driver.predict(proteins)
        assert [c.identifier for c in calls] == [k for k, _ in proteins]
        assert [(c.label, c.probability_virulent) for c in calls] == [("Virulent", 0.8), ("Non-Virulent", 0.3), ("Virulent", 0.55)]
        seen = _seen(tmp_path)
        assert seen["flags_isolated"] == 1 and seen["dont_write_bytecode"] == 1, "python -I -B"
        assert seen["pythonpath"] is None and seen["omp"] == "3"
        env_dir = Path(os.environ["FUNSUITE_FUNVFPRED_ENV"])
        assert seen["path"][0] == str(env_dir / "bin")
        request = seen["request"]
        assert request["version"] == 1 and request["threads"] == 3 and request["progress_every"] == fv.PROGRESS_EVERY
        assert request["code_dir"] == str(installed / "code") and request["model"] == str(installed / fv.RETRAINED_MODEL_FILE), "a run answers with the retrained forest"
        assert request["unirep_config"] == str(installed / fv.UNIREP_CONFIG) and request["unirep_weights"] == str(installed / fv.UNIREP_WEIGHTS)
        assert [s["id"] for s in request["sequences"]] == [k for k, _ in proteins]
        assert driver.runs == 1 and driver.report["torch"] == "2.7.0" and driver.report["proteins_scored"] == 3

    def test_the_authors_forest_is_asked_for_by_name_and_an_unknown_one_is_refused(self, tmp_path, installed):
        fv.FunvfpredDriver(threads=1, time_limit=fresh_limit(), model="authors").predict([(KEYS["SYN_001"], PROTEINS["SYN_001"])])
        assert _seen(tmp_path)["request"]["model"] == str(installed / fv.MODEL_FILE)
        with pytest.raises(fv.FunvfpredError, match="unknown FunVFPred forest 'mine'"):
            fv.FunvfpredDriver(threads=1, time_limit=fresh_limit(), model="mine")

    def test_a_host_pythonpath_never_reaches_the_driver(self, tmp_path, installed, monkeypatch):
        monkeypatch.setenv("PYTHONPATH", "/somewhere")
        fv.FunvfpredDriver(threads=1, time_limit=fresh_limit()).predict([(KEYS["SYN_001"], PROTEINS["SYN_001"])])
        assert _seen(tmp_path)["pythonpath"] is None

    def test_a_skipped_protein_comes_back_with_its_reason_and_no_prediction(self, installed):
        (skipped,) = fv.FunvfpredDriver(time_limit=fresh_limit()).predict([(KEYS["SYN_004"], PROTEINS["SYN_004"])])
        assert skipped.skipped == SKIP_REASON and skipped.label is None and skipped.virulent is None and skipped.probability_virulent is None

    def test_a_refusal_or_crash_of_the_driver_is_an_error_with_what_it_printed(self, tmp_path, installed):
        fv.FUNVFPRED_DRIVER_SCRIPT.write_text("import sys\nprint('boom: the forest has 20 features')\nsys.exit(1)\n", encoding="utf-8")
        with pytest.raises(fv.FunvfpredDriverError, match="(?s)exited with 1.*boom: the forest has 20 features"):
            fv.FunvfpredDriver(time_limit=fresh_limit()).predict([(KEYS["SYN_001"], PROTEINS["SYN_001"])])

    def test_an_answer_that_is_not_the_protocol_is_refused(self, installed):
        fv.FUNVFPRED_DRIVER_SCRIPT.write_text("import json, sys\njson.dump({'version': 7, 'proteins': []}, open(sys.argv[2], 'w'))\n", encoding="utf-8")
        with pytest.raises(fv.FunvfpredDriverError, match="format version 7"):
            fv.FunvfpredDriver(time_limit=fresh_limit()).predict([(KEYS["SYN_001"], PROTEINS["SYN_001"])])
        fv.FUNVFPRED_DRIVER_SCRIPT.write_text("import json, sys\njson.dump({'version': 1, 'proteins': [{'id': 'other'}]}, open(sys.argv[2], 'w'))\n", encoding="utf-8")
        with pytest.raises(fv.FunvfpredDriverError, match="unexpected payload"):
            fv.FunvfpredDriver(time_limit=fresh_limit()).predict([(KEYS["SYN_001"], PROTEINS["SYN_001"])])

    def test_an_unconfigured_environment_or_missing_files_are_loud_errors_naming_the_setup_command(self, installed, monkeypatch):
        monkeypatch.delenv("FUNSUITE_FUNVFPRED_ENV")
        with pytest.raises(fv.FunvfpredDriverError, match="funsuite setup --tools funvfpred"):
            fv.FunvfpredDriver(time_limit=fresh_limit()).predict([(KEYS["SYN_001"], PROTEINS["SYN_001"])])

    def test_no_sequence_runs_no_process(self, installed):
        assert fv.FunvfpredDriver(time_limit=fresh_limit()).predict([]) == [] and DriverCounter.processes == 1  # the counter counts the call, the stand-in never started

    @pytest.mark.parametrize(
        ("entry", "message"),
        [
            ({"id": "p", "length": 5, "unirep_truncated": False, "label": "Virulent", "probability_virulent": 0.3, "probability_non_virulent": 0.7, "skipped": None}, "disagrees"),
            ({"id": "p", "length": 5, "unirep_truncated": False, "label": "Virulent", "probability_virulent": 0.8, "probability_non_virulent": 0.8, "skipped": None}, "not a distribution"),
            ({"id": "p", "length": 5, "unirep_truncated": False, "label": "Maybe", "probability_virulent": 0.8, "probability_non_virulent": 0.2, "skipped": None}, "unexpected answer"),
            ({"id": "p", "length": 5, "unirep_truncated": False, "label": "Virulent", "probability_virulent": 0.8, "probability_non_virulent": 0.2, "skipped": "why"}, "carries a prediction"),
            ({"id": "p", "length": 5, "unirep_truncated": False, "label": None, "probability_virulent": None, "probability_non_virulent": None, "skipped": " "}, "no reason"),
        ],
    )
    def test_the_parser_refuses_an_answer_that_contradicts_itself(self, entry, message):
        with pytest.raises(fv.FunvfpredError, match=message):
            fv.parse_call(entry)

    def test_the_answer_kept_for_a_chunk_is_the_one_the_parser_reads(self):
        for original in (call(), call(label="Non-Virulent", p1=0.3), call(label=None, p1=None, skipped="reason", length=3)):
            assert fv.parse_call(annotator.call_entry(original)) == original


# --------------------------------------------------------------------------------------------------------------------
# The rows


class TestTheRows:
    def test_one_row_per_protein_at_e5_with_the_probabilities_the_forest_gave(self, annotated):
        sample, report = annotated
        table = _table(sample)
        assert len(table) == 8 and {r["locus_tag"] for r in table} == set(GENES)
        for tag in GENES:
            row = _row(sample, tag)
            q = row["qualifiers"]
            assert (row["feature_type"], row["tool"], row["tool_version"], row["method"], row["evidence_class"]) == (
                "virulence_prediction", "funsuite", FUNSUITE_VERSION, "funsuite-heuristic:funvfpred-retrain", "ml_prediction"
            ), "a row answered by the forest FunSuite retrained is FunSuite's (the contract allows a funsuite-heuristic method on a funsuite row only)"
            assert row["db_version"] == f"code 1909ded170; retrained forest {RETRAINED_SHA[:12]}"
            assert row["level_hint"] == "E5"
            made = _stand_in_call(tag)
            if made is None:
                assert (row["feature_id"], q["polarity"], q["prediction"], q["called_virulent"], row["score"]) == ("not_assessed", "none", None, None, "")
                assert q["not_assessed_reason"] == SKIP_REASON and row["feature_label"] == f"Not assessed: {SKIP_REASON}"
            else:
                label, p1 = made
                assert q["prediction"] == label and q["probability_virulent"] == p1 and q["probability_non_virulent"] == pytest.approx(1 - p1)
                assert float(row["score"]) == p1, "the score is the probability of the virulent class, whatever the call"
                assert (row["feature_id"], q["polarity"]) == (("virulent", "positive") if label == "Virulent" else ("non_virulent", "none"))

    def test_the_row_carries_what_the_card_and_the_virulence_axis_ask_for(self, annotated):
        sample, _ = annotated
        for tag in GENES:
            q = _row(sample, tag)["qualifiers"]
            assert q["track"] == "animal" and q["host_context"] == "animal"
            assert q["training_clade"] == "Saccharomycotina" and q["evaluated_on"] == "Aspergillus fumigatus" and q["locally_calibrated"] is False
            assert q["correlated_with"] == ["phibase", "sscp_features"] and "PHI-base" in q["correlation_reason"]
            assert q["training_sources"] == ["DFVF", "Victors", "PHI-base"]
            assert q["training_overlap_unmeasured"] is True and q["input_not_filtered_to_secretome"] is True
            assert q["model"] == fv.MODEL_NAME and q["model_version"] == "FunVFPred commit 1909ded170"
            assert (q["model_kind"], q["model_sha256"], q["model_licence"]) == ("retrained", RETRAINED_SHA, "MIT"), "every row says which forest answered"
            assert "retrained by FunSuite" in q["model_source"] and "MIT-licensed" in q["model_source"]
            assert q["trained_at_class_ratio"].startswith("1:1") and "not a probability at natural prevalence" in q["probability_basis"]
            assert q["paper_evaluation"]["species"] == "Aspergillus fumigatus" and (q["paper_evaluation"]["virulent"], q["paper_evaluation"]["non_virulent"]) == (73, 73)

    @pytest.mark.parametrize("kind", fv.MODEL_KINDS)
    def test_a_row_is_a_valid_contract_row(self, installed, kind):
        forest = fv.model_record(kind)
        for original in (call(), call(label="Non-Virulent", p1=0.3), call(label=None, p1=None, skipped="reason", length=3)):
            row = protein_row(original, "animal", forest)
            made = AnnotationEvidence.create(**row, locus_tag="G1", bgc_ids=["B1"], seq_key=sequence_key("MKTAYIAKQR"), annotator=ANNOTATOR)
            assert made.level_hint == "E5" and made.evidence_class == "ml_prediction" and made.feature_type == "virulence_prediction"
            assert made.method == forest.method and row["qualifiers"]["model_kind"] == kind and row["qualifiers"]["locally_calibrated"] is False

    def test_each_forest_carries_its_own_method_licence_and_sha256(self, installed):
        retrained, authors = fv.model_record("retrained"), fv.model_record("authors")
        assert (retrained.method, retrained.licence, retrained.sha256) == ("funsuite-heuristic:funvfpred-retrain", "MIT", RETRAINED_SHA)
        assert (authors.method, authors.licence, authors.sha256) == ("upstream:funvfpred@1909ded", "no licence stated", fv.pinned_files()[fv.MODEL_FILE][1])
        assert authors.provenance["commit"] == fv.FUNVFPRED_GUI_COMMIT and authors.size == 1_343_417
        held = retrained.provenance["held_out_agreement_with_authors"]
        assert held == {"n": 370, "agree": 369, "rate": 0.9973} and retrained.provenance["parameters"]["random_state"] == 42
        assert retrained.provenance["reproduced"]["predictions_identical"] is True and retrained.provenance["split"]["train"]["n"] == 862
        assert fv.ModelRecord.from_dict(retrained.as_dict()) == retrained and fv.ModelRecord.from_dict(authors.as_dict()) == authors
        with pytest.raises(fv.FunvfpredError, match="unreadable"):
            fv.ModelRecord.from_dict({"kind": "retrained"})
        with pytest.raises(fv.FunvfpredError, match="unknown forest 'mine'"):
            fv.ModelRecord.from_dict({**retrained.as_dict(), "kind": "mine"})

    def test_a_manifest_written_before_the_retrained_forest_is_refused_naming_the_setup_command(self, installed):
        Manifest.data = {}
        with pytest.raises(fv.FunvfpredError, match="installed before the retrained forest.*funsuite setup --tools funvfpred"):
            fv.model_record("retrained")
        assert fv.model_record("authors").kind == "authors", "the authors' forest needs only the pinned table"

    def test_the_summary_counts_the_calls_and_states_the_caveats(self, annotated):
        _, report = annotated
        summary = report.metadata["annotator_summaries"][ANNOTATOR]
        assert summary["ran"] is True and summary["host_gate_reason"] is None and summary["host_context"] == "animal" and summary["host_track"] == "animal"
        assert summary["by_prediction"] == {"non_virulent": 3, "not_assessed": 1, "virulent": 4} and summary["genes_by_prediction"] == summary["by_prediction"]
        assert summary["proteins"] == {"in_scope": 8, "called_virulent": 4, "non_virulent": 3, "not_assessed": 1}
        assert summary["not_assessed_reasons"] == {SKIP_REASON: 1} and summary["rows"] == {"gene_rows": 8} and summary["genes"] == 8
        assert summary["locally_calibrated"] is False and summary["level_hint"] == "E5" and summary["training_clade"] == "Saccharomycotina"
        assert summary["correlated_with"] == ["phibase", "sscp_features"] and summary["training_overlap_unmeasured"] is True
        assert summary["tool"]["proteins_run_now"] == 8 and summary["tool"]["proteins_from_cache"] == 0 and summary["tool"]["torch"] == "2.7.0"
        assert (summary["model"]["kind"], summary["model"]["sha256"], summary["model"]["licence"]) == ("retrained", RETRAINED_SHA, "MIT")
        assert summary["model"]["method"] == "funsuite-heuristic:funvfpred-retrain" and summary["model"]["provenance"]["parameters"]["n_estimators"] == 100
        (run_,) = [r for r in report.tool_runs if r.annotator == ANNOTATOR]
        assert (run_.status, run_.tool, run_.tool_version, run_.keys_searched, run_.keys_with_rows) == ("done", "FunVFPred", "1909ded", 8, 8)
        assert run_.databases[0].name == annotator.DATABASE_NAME and run_.databases[0].sha256 == fv.files_table_sha256()
        assert RETRAINED_SHA[:12] in run_.databases[0].version and "retrained forest" in run_.databases[0].version

    def test_the_genes_of_a_shared_protein_each_get_the_row(self, tmp_path, installed):
        sample = _tree(tmp_path)
        record = SeqIO.read(str(sample / step_reports.BGC_MINING_GENBANK), "genbank")
        for feature in record.features:
            if feature.qualifiers["locus_tag"] == ["SYN_002"]:
                feature.qualifiers["translation"] = [PROTEINS["SYN_001"]]
        SeqIO.write([record], str(sample / step_reports.BGC_MINING_GENBANK), "genbank")
        _run(sample)
        assert DriverCounter.processes == 1
        assert _row(sample, "SYN_001")["feature_label"] == _row(sample, "SYN_002")["feature_label"] and len(_table(sample)) == 8


# --------------------------------------------------------------------------------------------------------------------
# E5 until locally calibrated (T677 D3 = B): the contract, the policy and the axis


class TestE5UntilLocallyCalibrated:
    def test_no_row_is_ever_above_e5_while_locally_calibrated_is_false(self, annotated):
        sample, _ = annotated
        assert {r["level_hint"] for r in _table(sample)} == {"E5"} and {r["qualifiers"]["locally_calibrated"] for r in _table(sample)} == {False}
        assert [level_cap_problem({"level_hint": r["level_hint"], "qualifiers": r["qualifiers"]}) for r in _table(sample)] == [None] * 8

    @pytest.mark.parametrize("level", ["E1", "E2", "E3", "E4"])
    def test_the_contract_test_refuses_a_row_above_e5_and_accepts_one_that_says_it_was_calibrated(self, installed, level):
        row = protein_row(call(), "animal", fv.model_record())
        row["level_hint"] = level
        assert "above E5 while locally_calibrated is false" in (level_cap_problem(row) or "")
        row["qualifiers"] = {**row["qualifiers"], "locally_calibrated": True}
        assert level_cap_problem(row) is None, "only a calibrated row may be higher: T688's constants write that, never this annotator"
        assert level_cap_problem({"level_hint": "E9", "qualifiers": {}}) == "level_hint 'E9' is not a level"

    def test_the_annotator_cannot_make_a_row_above_the_starting_cap(self, installed, monkeypatch):
        res = rc.load_resources()
        (cap,) = [c for c in res.policies["caps"] if c.get("feature_type") == "virulence_prediction"]
        assert annotator.STARTING_CAP == cap["max"] == annotator.LEVEL_HINT == "E5", "the hint is the cap the policies' data states"
        monkeypatch.setattr(annotator, "LEVEL_HINT", "E4")
        with pytest.raises(fv.FunvfpredError, match="above E5 while locally_calibrated is false"):
            protein_row(call(), "animal", fv.model_record())

    def test_policy_caps_the_type_at_e5_and_it_never_informs_a_level(self):
        res = rc.load_resources()
        assert "virulence_prediction" in res.policies["never_informs_level"]["feature_types"]
        assert {"policy": "P3", "feature_type": "virulence_prediction", "max": "E5"} in res.policies["caps"]
        assert vocabulary().feature_types["virulence_prediction"].emitters[0].evidence_class == "ml_prediction"
        # T688 measurement 3 (2026-11-07) confirmed the cap: the constant is the cap itself, so no classifier rises (a constant above E5 would need a measurement the record does not hold)
        constant = res.virulence.calibration.get("virulence_prediction", {}).get("animal")
        assert constant is not None and constant.level == "E5" and constant.min_score is None, "the measured constant of FunVFPred is its cap"

    def test_a_virulent_call_alone_is_a_candidate_at_e5_and_gives_the_gene_no_role_and_no_level(self, annotated):
        sample, _ = annotated
        row = _row(sample, "SYN_001")
        rows = [ev(ANNOTATOR, "virulence_prediction", row["feature_id"], "G1", level_hint=row["level_hint"], qualifiers=row["qualifiers"], heuristic=True,
                   score=float(row["score"]), score_kind="probability")]
        result = axis_run(rows, runs=CLASSIFIER_RUNS, host="animal")
        found = block(result)
        assert (found.association, found.association_level, found.evidence_kinds) == ("candidate", "E5", ["classifier"])
        assert found.association_withheld is None or "T688" in found.association_withheld
        gene = result.genes[0]
        assert (gene.role, gene.level) == ("unknown", "E5"), "nothing on the virulence axis touches the role (D1)"

    def test_a_non_virulent_call_and_a_skipped_protein_make_no_claim(self, annotated):
        sample, _ = annotated
        for tag in ("SYN_002", "SYN_004"):
            row = _row(sample, tag)
            rows = [ev(ANNOTATOR, "virulence_prediction", row["feature_id"], "G1", level_hint=row["level_hint"], qualifiers=row["qualifiers"], heuristic=True)]
            assert block(axis_run(rows, runs=CLASSIFIER_RUNS, host="animal")).association == "none", tag

    def test_a_funvfpred_call_and_a_phi_base_hit_on_the_same_gene_are_one_support(self, annotated):
        """The authors' positives come from PHI-base: the row names the annotator, so the axis counts the two once (P19)."""
        sample, _ = annotated
        row = _row(sample, "SYN_001")
        call_row = ev(ANNOTATOR, "virulence_prediction", row["feature_id"], "G1", level_hint="E5", qualifiers=row["qualifiers"], heuristic=True)
        found = block(axis_run([phi(), call_row], runs=CLASSIFIER_RUNS, host="animal"))
        assert found.independent_supports == 1 and found.correlated_evidence_ids == [call_row.evidence_id]

    def test_a_funvfpred_call_and_an_effectorp_call_are_one_support_through_the_shared_feature_family(self, annotated):
        sample, _ = annotated
        row = _row(sample, "SYN_001")
        call_row = ev(ANNOTATOR, "virulence_prediction", row["feature_id"], "G1", level_hint="E5", qualifiers=row["qualifiers"], heuristic=True)
        other = ev("effector_predict", "effector_prediction", "cytoplasmic_effector", "G1", level_hint="E4", tool="EffectorP",
                   qualifiers={"polarity": "positive", "correlated_with": ["sscp_features"], "track": "plant"})
        assert block(axis_run([call_row, other], runs=CLASSIFIER_RUNS, host="both")).independent_supports == 1

    def test_a_measured_constant_raises_the_row_with_no_further_decision_only_once_the_gate_names_are_recorded(self, annotated):
        """D3 = B: the policy's data does it. T688 writes the constant; this annotator writes nothing of it (the rise is P19's, tested with a policies variant)."""
        sample, _ = annotated
        row = _row(sample, "SYN_001")
        rows = [ev(ANNOTATOR, "virulence_prediction", row["feature_id"], "G1", level_hint="E5", qualifiers=row["qualifiers"], heuristic=True, score=0.8, score_kind="probability")]
        constant = '{level: E4, min_score: 0.7, measured: "2026-12-01", source: "t"}'
        raised = block(axis_run(rows, runs=CLASSIFIER_RUNS, host="animal", res=with_constant("virulence_prediction", "animal", constant)))
        assert raised.association_level == "E4" and raised.association == "candidate"
        unrecorded = block(axis_run(rows, runs=CLASSIFIER_RUNS, host="animal", res=with_constant("virulence_prediction", "animal", constant, recorded=False)))
        assert unrecorded.association_level == "E5", "no measurement is recorded: the starting cap holds"


# --------------------------------------------------------------------------------------------------------------------
# The host gate (T677 D2) and the pre-flight that follows it


class TestTheHostGate:
    @pytest.mark.parametrize("host", ["animal", "both"])
    def test_animal_and_both_run_it(self, tmp_path, installed, host):
        sample = _tree(tmp_path)
        report = _run(sample, host)
        assert len(_table(sample)) == 8 and DriverCounter.processes == 1
        assert report.metadata["annotator_summaries"][ANNOTATOR]["host_context"] == host

    @pytest.mark.parametrize(
        ("host", "reason"),
        [
            ("plant", "host context is plant; FunVFPred's positive class (a virulence factor of an animal or human pathogen) does not occur in this input"),
            ("unknown", f"{hc.HOST_CONTEXT_UNDECLARED_REASON} ({hc.HOST_CONTEXT_HOW})"),
        ],
    )
    def test_plant_and_unknown_run_nothing_and_say_why_exactly(self, tmp_path, installed, host, reason):
        sample = _tree(tmp_path)
        report = _run(sample, host)
        assert DriverCounter.processes == 0, "no driver process, no model"
        assert _table(sample) == [], "no row at all"
        (run_,) = [r for r in report.tool_runs if r.annotator == ANNOTATOR]
        assert (run_.status, run_.tool, run_.reason) == ("not_requested", "FunVFPred", reason)
        summary = report.metadata["annotator_summaries"][ANNOTATOR]
        assert summary["ran"] is False and summary["host_gate_reason"] == reason and summary["host_context"] == host
        assert "proteins" not in summary and "by_prediction" not in summary
        assert reason == annotator.gate_reason(host)

    def test_the_gate_is_the_one_helper_of_the_host_context_module(self):
        for host in hc.HOST_CONTEXTS:
            assert annotator.gate_reason(host) == hc.host_gate_reason(host, ("animal",), annotator.GATE_WHAT)
        assert annotator.gate_reason("animal") is None and annotator.gate_reason("both") is None
        assert [h for h in hc.HOST_CONTEXTS if annotator.gate_reason(h) is None] == ["animal", "both"]

    def test_animal_and_both_share_one_cache_and_a_gated_run_is_another_key(self, tmp_path, installed):
        sample = _tree(tmp_path)
        key = lambda: json.loads((sample / "bgc_annotate" / "cache" / ANNOTATOR / "manifest.json").read_text())["cache_key"]  # noqa: E731
        _run(sample, "animal")
        animal_key, table = key(), (sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes()
        assert DriverCounter.processes == 1
        _run(sample, "both")
        assert key() == animal_key and DriverCounter.processes == 1, "both is served from animal's cache"
        _run(sample, "plant")
        assert key() != animal_key and _table(sample) == []
        _run(sample, "animal")
        assert DriverCounter.processes == 2, "a table is never served to a gated run, and the animal run after it is a new search"
        assert (sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes() == table

    def test_the_host_context_reaches_the_annotator_through_its_options_only(self, tmp_path, installed):
        sample = _tree(tmp_path)
        seen: list[Any] = []

        class Spy(Funvfpred):
            def describe(self, context):
                seen.append(dict(context.options))
                return super().describe(context)

        scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
        run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [Spy()], cpus=2, host_context="plant")
        assert seen == [{"host_context": "plant"}]

    def test_the_pre_flight_asks_for_the_tool_only_under_a_host_that_runs_it(self):
        assert Funvfpred.required_tools == ("funvfpred",)
        by_host = {host: Funvfpred.required_tools_for(None, host) for host in (None, *hc.HOST_CONTEXTS)}
        assert by_host == {None: ("funvfpred",), "unknown": (), "plant": (), "animal": ("funvfpred",), "both": ("funvfpred",)}
        assert annotator_tools([ANNOTATOR]) == ["funvfpred"] and annotator_tools([ANNOTATOR], None, "unknown") == [] and annotator_tools([ANNOTATOR], None, "both") == ["funvfpred"]

    def test_effectorp_is_the_mirror_image_and_the_two_never_both_wait_on_unknown(self):
        from funsuite_bgc_np.bgc_annotate.effector_predict import EffectorPredict

        assert {h: EffectorPredict.required_tools_for(None, h) for h in (None, *hc.HOST_CONTEXTS)} == {
            None: ("effectorp",), "unknown": (), "plant": ("effectorp",), "animal": (), "both": ("effectorp",)
        }
        both = ["effector_predict", "funvfpred"]
        assert annotator_tools(both, None, "unknown") == [] and annotator_tools(both, None, "plant") == ["effectorp"]
        assert annotator_tools(both, None, "animal") == ["funvfpred"] and annotator_tools(both, None, "both") == ["effectorp", "funvfpred"]
        assert annotator_tools(both) == ["effectorp", "funvfpred"]

    def test_the_curated_starship_batch_needs_neither_tool_installed(self):
        """The batch declares no host (`unknown`): nothing of the virulence track's classifiers is demanded on the Linux host."""
        defaults = default_annotator_names()
        unknown = required_tools_for_step("bgc_annotate", annotators=defaults, host_context="unknown")
        # T831 added a third host-gated tool, LOCALIZER (plant, both): a run that declares no host needs none of the three
        assert "effectorp" not in unknown and "funvfpred" not in unknown and "localizer" not in unknown
        assert unknown == [t for t in required_tools_for_step("bgc_annotate", annotators=defaults) if t not in ("effectorp", "funvfpred", "localizer")]
        assert "localizer" in required_tools_for_step("bgc_annotate", annotators=defaults, host_context="plant")
        assert "funvfpred" in required_tools_for_step("bgc_annotate", annotators=defaults, host_context="animal")
        assert "effectorp" in required_tools_for_step("bgc_annotate", annotators=defaults, host_context="plant")

    def test_what_is_left_out_is_named_with_the_reason_and_the_input_kind_is_not_confused_with_it(self):
        left = dict(tools_left_out_for_host([ANNOTATOR, "effector_predict"], "unknown"))
        assert set(left) == {"funvfpred", "effectorp"}
        assert left["funvfpred"].startswith("funvfpred does not run: host context undeclared") and left["effectorp"].startswith("effector_predict does not run: host context undeclared")
        assert list(dict(tools_left_out_for_host([ANNOTATOR, "effector_predict"], "animal"))) == ["effectorp"]
        assert tools_left_out_for_host([ANNOTATOR, "effector_predict"], "both") == [] and tools_left_out_for_host(None, None) == []
        assert "plant" in dict(tools_left_out_for_host([ANNOTATOR], "plant"))["funvfpred"]
        assert tools_left_out_for_input([ANNOTATOR], "gene_prediction") == [], "a Gene Prediction input leaves out no FunVFPred file: the host context does"

    def test_the_cli_verifies_funvfpred_only_for_an_animal_host_and_says_what_it_left_out(self, tmp_path, monkeypatch, capsys):
        from types import SimpleNamespace

        from funsuite_bgc_np import cli

        sample = _tree(tmp_path)

        runs = iter(range(100))

        def asked(*extra: str) -> list[str]:
            tools: list[str] = []
            monkeypatch.setattr(cli, "ensure_tool_ready", lambda tool, *a, **k: tools.append(tool))
            monkeypatch.setattr(cli, "run_bgc_annotate", lambda scope, out, annotators, **kw: SimpleNamespace(status="annotated", tool_runs=[], metadata={}, step_status=None))
            cli.main(["bgc-annotate", str(sample), "--annotators", "effector_predict,funvfpred", "--log-dir", str(tmp_path / f"logs{next(runs)}"), *extra])
            return tools

        assert asked() == [], "no host declared"
        out = capsys.readouterr().out
        assert "funvfpred: not verified, funvfpred does not run: host context undeclared" in out and "effectorp: not verified, effector_predict does not run: host context undeclared" in out
        assert asked("--host-context", "animal") == ["funvfpred"]
        assert "effectorp: not verified, effector_predict does not run: host context is animal" in capsys.readouterr().out
        assert asked("--host-context", "plant") == ["effectorp"]
        assert "funvfpred: not verified, funvfpred does not run: host context is plant" in capsys.readouterr().out
        assert asked("--host-context", "both") == ["effectorp", "funvfpred"]
        assert "not verified" not in capsys.readouterr().out


# --------------------------------------------------------------------------------------------------------------------
# The reading key and the cache


class TestTheReadingKey:
    def test_a_new_reading_re_reads_the_kept_answers_and_runs_no_model(self, tmp_path, installed, monkeypatch):
        sample = _tree(tmp_path)
        _run(sample)
        assert DriverCounter.processes == 1
        before = _table(sample)
        monkeypatch.setattr(annotator, "ROWS_VERSION", "2")
        _run(sample)
        assert DriverCounter.processes == 1, "the model is not run again"
        assert [r["feature_id"] for r in _table(sample)] == [r["feature_id"] for r in before]

    def test_both_after_animal_re_reads_and_records_the_new_host_context(self, tmp_path, installed):
        sample = _tree(tmp_path)
        _run(sample, "animal")
        _run(sample, "both")
        assert DriverCounter.processes == 1
        assert {r["qualifiers"]["host_context"] for r in _table(sample)} == {"both"}

    def test_a_gated_run_read_again_with_a_new_reading_stays_empty_and_runs_nothing(self, tmp_path, installed, monkeypatch):
        sample = _tree(tmp_path)
        _run(sample, "plant")
        monkeypatch.setattr(annotator, "ROWS_VERSION", "2")
        report = _run(sample, "plant")
        (run_,) = [r for r in report.tool_runs if r.annotator == ANNOTATOR]
        assert run_.status == "not_requested" and _table(sample) == [] and DriverCounter.processes == 0

    def test_a_deleted_kept_answer_never_gives_silent_empty_rows(self, tmp_path, installed, monkeypatch):
        sample = _tree(tmp_path)
        _run(sample)
        for kept in (sample / "bgc_annotate" / "raw" / ANNOTATOR).rglob(annotator.ANSWER_FILE):
            kept.unlink()
        monkeypatch.setattr(annotator, "ROWS_VERSION", "3")
        report = _run(sample)
        (run_,) = [r for r in report.tool_runs if r.annotator == ANNOTATOR]
        if run_.status == "done":
            assert DriverCounter.processes == 2 and len(_table(sample)) == 8
        else:
            assert run_.status == "failed" and annotator.ANSWER_FILE in (run_.reason or "")

    def test_the_pinned_files_and_the_forest_that_answers_are_in_the_cache_key(self, installed):
        parameters = annotator.run_parameters(None)
        pinned = fv.pinned_files()
        assert parameters["forest_sha256"] == RETRAINED_SHA and parameters["model"] == "retrained" and parameters["unirep_weights_sha256"] == pinned[fv.UNIREP_WEIGHTS][1]
        assert parameters["funvfpred_commit"] == fv.FUNVFPRED_COMMIT and parameters["unirep_max_residues"] == 1024 and parameters["host_gate"] is None
        assert "training_overlap" not in parameters, "the overlap rule changes no answer"
        gated = annotator.run_parameters("a reason")
        assert gated["host_gate"] == "a reason" and "host_context" not in parameters and gated["forest_sha256"] is None, "a gated run needs no installed file"

    def test_a_tree_annotated_with_another_forest_is_scored_again(self, tmp_path, installed):
        """The authors' file (or a forest retrained with another software) answered before: the forest's sha256 is in the cache key, so every protein is scored once more."""
        sample = _tree(tmp_path)
        _run(sample)
        assert DriverCounter.processes == 1
        _run(sample)
        assert DriverCounter.processes == 1, "the same forest is served from the cache"
        Manifest.data = retrained_manifest("cd" * 32)
        _run(sample)
        assert DriverCounter.processes == 2
        assert {r["qualifiers"]["model_sha256"] for r in _table(sample)} == {"cd" * 32}

    def test_the_kept_answer_names_the_forest_that_gave_it_and_a_re_reading_keeps_the_name(self, tmp_path, installed, monkeypatch):
        sample = _tree(tmp_path)
        _run(sample)
        (kept,) = list((sample / "bgc_annotate" / "raw" / ANNOTATOR).rglob(annotator.ANSWER_FILE))
        answer = json.loads(kept.read_text(encoding="utf-8"))
        assert answer["version"] == annotator.ANSWER_VERSION == 2 and answer["model"]["sha256"] == RETRAINED_SHA and answer["model"]["kind"] == "retrained"
        monkeypatch.setattr(annotator, "ROWS_VERSION", "9")
        _run(sample)
        assert DriverCounter.processes == 1 and {r["qualifiers"]["model_sha256"] for r in _table(sample)} == {RETRAINED_SHA}

    def test_an_answer_kept_without_the_forest_is_never_read_as_rows(self, tmp_path, installed, monkeypatch):
        sample = _tree(tmp_path)
        _run(sample)
        for kept in (sample / "bgc_annotate" / "raw" / ANNOTATOR).rglob(annotator.ANSWER_FILE):
            answer = json.loads(kept.read_text(encoding="utf-8"))
            answer.pop("model")
            kept.write_text(json.dumps(answer), encoding="utf-8")
        monkeypatch.setattr(annotator, "ROWS_VERSION", "5")
        report = _run(sample)
        (run_,) = [r for r in report.tool_runs if r.annotator == ANNOTATOR]
        assert run_.status == "failed" and "is unreadable: 'model'" in (run_.reason or "") and "bgc_annotate/raw/funvfpred" in (run_.reason or "")
        assert _table_exists(sample) is False, "no rows are made up for the proteins of the unreadable answer"


# --------------------------------------------------------------------------------------------------------------------
# The installation, the pinned files and the pre-flight (setup builds them; nothing is downloaded here)


class TestThePins:
    def test_the_files_table_pins_twelve_files_by_size_sha256_and_a_commit_pinned_url(self):
        files = fv.pinned_files()
        training = {fv.TRAINING_SCRIPT, fv.TRAINING_MATRIX, *fv.TRAINING_SPLITS.values(), fv.TRAINING_FASTA, fv.TRAINING_LABELS}
        assert set(files) == {fv.UPSTREAM_SCRIPT, fv.CODE_LICENCE, fv.MODEL_FILE, fv.UNIREP_CONFIG, fv.UNIREP_WEIGHTS, *training}
        assert sum(size for size, _, _url in files.values()) == 74_228_187 + 15_492_594, "the original five files, and the repository's training material (15.5 MB)"
        for name in training:
            assert files[name][2] == f"https://raw.githubusercontent.com/ekjotkaurm/FunVFPred/{fv.FUNVFPRED_COMMIT}/{name.removeprefix('training/')}", name
        for path, (size, digest, _url) in files.items():
            assert size > 0 and re.fullmatch(r"[0-9a-f]{64}", digest), path
        assert files[fv.UPSTREAM_SCRIPT][2] == f"https://raw.githubusercontent.com/ekjotkaurm/FunVFPred/{fv.FUNVFPRED_COMMIT}/predict_virulence.py"
        assert files[fv.CODE_LICENCE][2] == f"https://raw.githubusercontent.com/ekjotkaurm/FunVFPred/{fv.FUNVFPRED_COMMIT}/LICENSE"
        assert files[fv.MODEL_FILE][2] == f"https://raw.githubusercontent.com/ekjotkaurm/FunVFPred-GUI/{fv.FUNVFPRED_GUI_COMMIT}/rf_model.joblib"
        assert files[fv.UNIREP_WEIGHTS][2].startswith("https://s3.amazonaws.com/songlabdata/proteindata/pytorch-models/unirep-base-")
        assert re.fullmatch(r"[0-9a-f]{40}", fv.FUNVFPRED_COMMIT) and re.fullmatch(r"[0-9a-f]{40}", fv.FUNVFPRED_GUI_COMMIT)
        assert fv.files_table_sha256() == hashlib.sha256(fv.files_table_text().encode()).hexdigest()

    def test_the_table_is_tab_separated_with_four_columns(self):
        lines = fv.files_table_text().splitlines()
        assert lines[0] == "path\tbytes\tsha256\turl" and all(len(line.split("\t")) == 4 for line in lines)

    def test_only_the_code_and_the_pickles_are_hashed_at_every_pre_flight(self):
        assert set(fv.EXECUTED_FILES) == {fv.UPSTREAM_SCRIPT, fv.MODEL_FILE}, "the retrained pickle is hashed against the manifest, which records its sha256"

    def test_the_method_and_version_are_the_commit(self):
        assert fv.FUNVFPRED_VERSION == fv.FUNVFPRED_COMMIT[:7] == "1909ded" and fv.funvfpred_method() == "upstream:funvfpred@1909ded"

    def test_the_paper_figures_in_the_rows_are_table_5_of_the_paper(self):
        assert fv.PAPER_EVALUATION == {
            "species": "Aspergillus fumigatus", "virulent": 73, "non_virulent": 73, "accuracy": 0.625, "mcc": 0.3779, "auc_roc": 0.8125,
            "source": "Table 5 of the paper (AAC + DDE + UniRep random forest)",
        }
        assert (fv.TRAINING_POSITIVES, fv.TRAINING_NEGATIVES, fv.TRAINING_CLADE) == (616, 57_841, "Saccharomycotina") and len(fv.TRAINING_SPECIES) == 8


class TestTheAssets:
    RETRAINED_BYTES = b"retrained forest pickle"

    @pytest.fixture
    def root(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
        """A tiny asset root whose files table is a synthetic one (the real one pins 90 MB) and whose retraining is a stand-in that writes a fixed pickle."""
        sources = {
            "code/predict_virulence.py": b"# upstream\n",
            "code/LICENSE": b"MIT\n",
            "model/rf_model.joblib": b"forest" * 10,
            "unirep/unirep-base-config.json": b"{}\n",
            "unirep/unirep-base-pytorch_model.bin": b"w" * 100,
            fv.TRAINING_SCRIPT: b"# training script\n",
            fv.TRAINING_MATRIX: b"matrix" * 5,
            **{path: f"split {part}".encode() for part, path in fv.TRAINING_SPLITS.items()},
            fv.TRAINING_FASTA: b">positive_A\nMKT\n",
            fv.TRAINING_LABELS: b"protein_ids,label\npositive_A,1\n",
        }
        table = {name: (len(data), hashlib.sha256(data).hexdigest(), f"https://example.invalid/{name}") for name, data in sources.items()}
        monkeypatch.setattr(fv, "pinned_files", lambda: table)
        monkeypatch.setattr(fv, "files_table_sha256", lambda: "t" * 64)
        self.sources = sources
        self.retrained = 0
        return tmp_path / "root"

    def answer(self, root: Path, scikit_learn: str = "1.6.1", reproducible: bool = True) -> dict[str, Any]:
        """What the real trainer answers (the part of its answer the manifest keeps), with the pickle it names written to disk."""
        (root / fv.RETRAINED_MODEL_FILE).parent.mkdir(parents=True, exist_ok=True)
        (root / fv.RETRAINED_MODEL_FILE).write_bytes(self.RETRAINED_BYTES)
        manifest = retrained_manifest(hashlib.sha256(self.RETRAINED_BYTES).hexdigest())["retrained"]
        return {
            "model": {"bytes": len(self.RETRAINED_BYTES), "sha256": manifest["model"]["sha256"]},
            "parameters": manifest["parameters"],
            "split": manifest["split"],
            "software": {"scikit-learn": scikit_learn},
            "reproducibility": {**manifest["reproducibility"], "predictions_identical": reproducible},
            "metrics": manifest["metrics"],
            "agreement": manifest["agreement"],
            "structure": {"trees": 100, "same_structure": 98},
        }

    def _install(self, root: Path, monkeypatch: pytest.MonkeyPatch, corrupt: str | None = None, **answer: Any) -> list[str]:
        fetched: list[str] = []

        def download(url: str, target: Path, size: int, digest: str, reporter: Any = None) -> None:
            name = str(target.relative_to(root))
            fetched.append(name)
            data = self.sources[name] if name != corrupt else b"x" * size
            if hashlib.sha256(data).hexdigest() != digest:
                raise RuntimeError(f"The download of {url} has sha256 mismatch")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)

        def retrain(where: Path, reporter: Any = None, **_: Any) -> dict[str, Any]:
            self.retrained += 1
            return self.answer(where, **answer)

        monkeypatch.setattr(fv, "_download", download)
        monkeypatch.setattr(fv, "retrain_forest", retrain)
        fv.bootstrap_funvfpred(target_dir=root)
        return fetched

    def test_setup_downloads_each_file_checks_it_retrains_and_writes_the_manifest_last(self, root, monkeypatch, capsys):
        fetched = self._install(root, monkeypatch)
        assert fetched == list(fv.pinned_files()) and fv.missing_funvfpred_assets(root, deep=True) == [] and self.retrained == 1
        manifest = json.loads((root / fv.FUNVFPRED_MANIFEST).read_text())
        assert manifest["commit"] == fv.FUNVFPRED_COMMIT and manifest["gui_commit"] == fv.FUNVFPRED_GUI_COMMIT and manifest["files_table_sha256"] == "t" * 64
        assert set(manifest["files"]) == set(fv.pinned_files()) and "no licence" in manifest["licence"] and "retrains" in manifest["licence"]
        retrained = manifest["retrained"]
        assert retrained["method"] == "funsuite-heuristic:funvfpred-retrain" and retrained["licence"].startswith("MIT")
        assert retrained["model"] == {"path": fv.RETRAINED_MODEL_FILE, "bytes": len(self.RETRAINED_BYTES), "sha256": hashlib.sha256(self.RETRAINED_BYTES).hexdigest()}
        pinned = fv.pinned_files()
        assert retrained["inputs"] == {
            name: pinned[name][1] for name in (fv.TRAINING_MATRIX, fv.TRAINING_SCRIPT, *fv.TRAINING_SPLITS.values(), fv.MODEL_FILE)
        }, "the manifest names every input by path and sha256"
        assert retrained["software"] == {"scikit-learn": "1.6.1"} and retrained["parameters"]["random_forest"]["random_state"] == 42
        assert retrained["agreement"]["held_out"]["agree"] == 369 and retrained["reproducibility"]["predictions_identical"] is True
        out = capsys.readouterr().out
        assert "LICENCE NOTICE" in out and "agrees with the authors' on 369 of 370 held-out proteins" in out, "the notice is printed before anything is downloaded"

    def test_a_second_setup_downloads_and_retrains_nothing(self, root, monkeypatch):
        self._install(root, monkeypatch)
        assert self._install(root, monkeypatch) == [] and self.retrained == 1

    def test_a_changed_file_is_downloaded_again_and_the_forest_is_retrained(self, root, monkeypatch):
        self._install(root, monkeypatch)
        (root / "model/rf_model.joblib").write_bytes(b"tampered" * 8)
        assert self._install(root, monkeypatch) == ["model/rf_model.joblib"] and self.retrained == 2
        (root / fv.TRAINING_MATRIX).write_bytes(b"other")
        assert self._install(root, monkeypatch) == [fv.TRAINING_MATRIX] and self.retrained == 3

    def test_a_wrong_download_installs_nothing_and_a_failed_retraining_leaves_no_manifest(self, root, monkeypatch):
        self._install(root, monkeypatch)
        (root / "unirep/unirep-base-config.json").unlink()
        with pytest.raises(RuntimeError, match="mismatch"):
            self._install(root, monkeypatch, corrupt="unirep/unirep-base-config.json")
        assert not (root / "unirep/unirep-base-config.json").exists(), "a wrong download installs nothing"
        self._install(root, monkeypatch)
        (root / fv.FUNVFPRED_MANIFEST).unlink()
        (root / fv.RETRAINED_MODEL_FILE).unlink()

        def refuse(where: Path, reporter: Any = None, **_: Any) -> dict[str, Any]:
            raise fv.FunvfpredError("the retrained FunVFPred forest was not shown to be reproducible; nothing was installed")

        monkeypatch.setattr(fv, "retrain_forest", refuse)
        with pytest.raises(fv.FunvfpredError, match="not shown to be reproducible"):
            fv.bootstrap_funvfpred(target_dir=root)
        assert not (root / fv.FUNVFPRED_MANIFEST).exists() and "not installed" in fv.missing_funvfpred_assets(root)[0]

    def test_the_pre_flight_names_the_setup_command_for_a_missing_tampered_or_stale_install(self, root, monkeypatch):
        problems = fv.missing_funvfpred_assets(root)
        assert len(problems) == 1 and "funsuite setup --tools funvfpred" in problems[0] and "not installed" in problems[0]
        self._install(root, monkeypatch)
        assert fv.missing_funvfpred_assets(root) == []
        (root / "unirep/unirep-base-pytorch_model.bin").write_bytes(b"short")
        assert "missing or changed" in fv.missing_funvfpred_assets(root)[0]
        (root / "unirep/unirep-base-pytorch_model.bin").write_bytes(b"x" * 100)
        assert fv.missing_funvfpred_assets(root) == [], "a run checks the size of the UniRep weights, not their hash"
        assert "does not match the pinned sha256" in fv.missing_funvfpred_assets(root, deep=True)[0]
        (root / fv.TRAINING_MATRIX).write_bytes(b"MATRIX" * 5)
        assert fv.missing_funvfpred_assets(root) == [], "a run does not read the training material, and checks its size only"
        assert "does not match the pinned sha256" in fv.missing_funvfpred_assets(root, deep=True)[-1] or any(
            "does not match the pinned sha256" in problem for problem in fv.missing_funvfpred_assets(root, deep=True)
        )
        (root / fv.TRAINING_MATRIX).write_bytes(self.sources[fv.TRAINING_MATRIX])
        (root / "model/rf_model.joblib").write_bytes(b"y" * 60)
        assert "does not match the pinned sha256" in fv.missing_funvfpred_assets(root)[0], "the pickle that is executed is hashed at every run"
        (root / "model/rf_model.joblib").write_bytes(self.sources["model/rf_model.joblib"])
        manifest = json.loads((root / fv.FUNVFPRED_MANIFEST).read_text())
        (root / fv.FUNVFPRED_MANIFEST).write_text(json.dumps({**manifest, "commit": "0" * 40}), encoding="utf-8")
        assert "another pin than this FunSuite's" in fv.missing_funvfpred_assets(root)[0]

    def test_the_retrained_pickle_is_unpickled_only_when_it_is_the_file_setup_built(self, root, monkeypatch):
        self._install(root, monkeypatch)
        path = root / fv.RETRAINED_MODEL_FILE
        path.write_bytes(self.RETRAINED_BYTES[:-1])
        assert "missing or changed" in fv.missing_funvfpred_assets(root)[0]
        path.write_bytes(b"x" * len(self.RETRAINED_BYTES))
        assert "does not match the sha256 setup recorded" in fv.missing_funvfpred_assets(root)[0]
        path.unlink()
        assert "missing or changed" in fv.missing_funvfpred_assets(root)[0]

    def test_a_manifest_from_before_the_retrained_forest_or_from_other_inputs_or_software_is_stale(self, root, monkeypatch):
        self._install(root, monkeypatch)
        manifest_path = root / fv.FUNVFPRED_MANIFEST
        manifest = json.loads(manifest_path.read_text())

        def stale(**changes: Any) -> list[str]:
            record = json.loads(json.dumps(manifest))
            for key, value in changes.items():
                if value is None:
                    record.pop(key)
                else:
                    record["retrained"][key] = value
            manifest_path.write_text(json.dumps(record), encoding="utf-8")
            return fv.missing_funvfpred_assets(root)

        assert "no retrained forest recorded" in " ".join(stale(retrained=None))
        assert "another feature matrix" in " ".join(stale(inputs={**manifest["retrained"]["inputs"], fv.TRAINING_MATRIX: "0" * 64}))
        assert "another training script" in " ".join(stale(inputs={**manifest["retrained"]["inputs"], fv.TRAINING_SCRIPT: "0" * 64}))
        assert "fitted with scikit-learn 1.5.0, but 1.6.1 is pinned" in " ".join(stale(software={"scikit-learn": "1.5.0"}))
        assert "not shown to be reproducible" in " ".join(stale(reproducibility={"predictions_identical": False}))
        assert stale() == []

    def test_a_asset_root_override_is_strict_and_named(self, root, monkeypatch):
        monkeypatch.setenv("FUNSUITE_FUNVFPRED_DIR", str(root))
        assert fv.funvfpred_root() == root.resolve() and "FUNSUITE_FUNVFPRED_DIR names this directory" in fv.missing_funvfpred_assets()[0]


class TestTheHealthCheck:
    def test_an_unset_environment_is_a_failure_naming_the_variable_and_the_command(self, monkeypatch):
        monkeypatch.delenv("FUNSUITE_FUNVFPRED_ENV", raising=False)
        monkeypatch.setattr(fv, "funvfpred_asset_problems", lambda root=None, deep=False: {"files": []})
        status = fv.check_funvfpred_health()
        assert status["ready"] is False and status["binaries"] == {"funvfpred_env_python": False} and set(status["packages"]) == set(fv.FUNVFPRED_PACKAGES)
        assert "FUNSUITE_FUNVFPRED_ENV" in status["errors"][0] and "funsuite setup --tools funvfpred" in status["errors"][0]

    def test_the_packages_are_probed_in_the_environment_at_their_pinned_versions(self, tmp_path, monkeypatch):
        env = tmp_path / "env"
        (env / "bin").mkdir(parents=True)
        (env / "bin" / "python").symlink_to(sys.executable)
        monkeypatch.setenv("FUNSUITE_FUNVFPRED_ENV", str(env))
        monkeypatch.setattr(fv, "funvfpred_asset_problems", lambda root=None, deep=False: {"files": []})
        monkeypatch.setattr(fv, "module_status", lambda python, modules: {dist: True for dist in modules.values()})
        monkeypatch.setattr(fv, "unmet_requirements", lambda python, dist: [])
        versions = dict(fv.FUNVFPRED_PINNED_VERSIONS)
        monkeypatch.setattr(fv, "distribution_version", lambda python, dist: versions[dist])
        assert fv.check_funvfpred_health()["ready"] is True
        versions["scikit-learn"] = "1.7.0"
        status = fv.check_funvfpred_health()
        assert status["ready"] is False and "scikit-learn 1.7.0" in status["errors"][0] and "1.6.1 is pinned" in status["errors"][0]
        versions["scikit-learn"] = "1.6.1"
        monkeypatch.setattr(fv, "unmet_requirements", lambda python, dist: ["boto3 (not installed)"])
        assert "requirements of tape-proteins are not met" in fv.check_funvfpred_health()["errors"][0]
        monkeypatch.setattr(fv, "module_status", lambda python, modules: {dist: dist != "tape-proteins" for dist in modules.values()})
        assert "tape-proteins" in fv.check_funvfpred_health()["errors"][0]


class TestTheEnvironmentSpec:
    SPEC = yaml.safe_load((REPO_ROOT / "workflow" / "envs" / "funvfpred.yaml").read_text(encoding="utf-8"))

    def _pins(self) -> dict[str, str]:
        pins: dict[str, str] = {}
        for dep in self.SPEC["dependencies"]:
            name, _, rest = str(dep).partition("=")
            pins[name] = rest.split("=")[0]
        return pins

    def test_the_spec_pins_exactly_the_versions_the_pre_flight_demands(self):
        pins = self._pins()
        wanted = {"torch": "pytorch", "numpy": "numpy", "scikit-learn": "scikit-learn", "joblib": "joblib", "pandas": "pandas", "biopython": "biopython"}
        for dist, conda_name in wanted.items():
            assert pins[conda_name] == fv.FUNVFPRED_PINNED_VERSIONS[dist], dist
        assert self.SPEC["name"] == fv.FUNVFPRED_ENV_NAME and "tape-proteins" in fv.FUNVFPRED_PINNED_VERSIONS and "tape" not in pins

    def test_it_is_a_cpu_build_and_has_no_funsuite_package(self):
        assert "pytorch=2.7.0=cpu*" in self.SPEC["dependencies"] and self.SPEC["channels"] == ["conda-forge"]
        assert not any("funsuite" in str(d) for d in self.SPEC["dependencies"])

    def test_tape_is_installed_hash_checked_without_resolution_by_the_post_deploy_script(self):
        script = (REPO_ROOT / "workflow" / "envs" / "funvfpred.post-deploy.sh").read_text(encoding="utf-8")
        assert "--no-deps --require-hashes" in script and "pip check" in script and "tape_proteins-0.5-py3-none-any.whl" in script
        assert "--hash=sha256:955e0f49f26418567009be4e762463087b77f6f83725d6255b5ce29093c64502" in script

    def test_the_conda_requirements_of_tape_are_all_in_the_spec(self):
        # tape-proteins 0.5 Requires-Dist: tqdm, tensorboardX, scipy, lmdb, boto3, requests, biopython, filelock (torch and numpy it imports without declaring)
        pins = self._pins()
        for needed in ("tqdm", "tensorboardx", "scipy", "python-lmdb", "boto3", "requests", "biopython", "filelock", "pytorch", "numpy"):
            assert needed in pins, needed


class TestTheWiring:
    def test_it_is_a_known_setup_tool_with_its_helper_environment_and_a_health_check(self):
        assert "funvfpred" in KNOWN_TOOLS and SETUP_STEP_BY_TOOL["funvfpred"].helpers == ("funvfpred",)
        spec = TOOL_ENVS["funvfpred"]
        assert (spec.file, spec.name, spec.variable, spec.carries_funsuite) == ("workflow/envs/funvfpred.yaml", "funsuite-funvfpred", "FUNSUITE_FUNVFPRED_ENV", False)
        assert spec.post_deploy is not None and spec.post_deploy.name == "funvfpred.post-deploy.sh"

    def test_it_is_registered_default_and_built(self):
        assert ANNOTATOR in ANNOTATORS and ANNOTATOR in default_annotator_names() and ANNOTATOR not in vocabulary().unbuilt_annotators
        assert vocabulary().annotators[ANNOTATOR] == {"card": "T683", "default": True}
        assert [e.annotator for e in vocabulary().feature_types["virulence_prediction"].emitters] == [ANNOTATOR]
        assert "funvfpred" in required_tools_for_step("bgc_annotate")

    def test_the_constants_and_the_timeout_are_registered(self):
        assert "funvfpred" in FIXED_SECTIONS and TOOL_TIMEOUTS_MIN["funvfpred"] == 1440
        assert TOOL_DEFAULTS["funvfpred"]["unirep_max_residues"] == 1024 and TOOL_DEFAULTS["funvfpred"]["model"] == "retrained" == fv.selected_model_kind()
        assert TOOL_DEFAULTS["funvfpred"]["training_overlap"] == {
            "near_min_identity": 95.0, "near_min_coverage": 0.90, "homologous_min_identity": 40.0, "homologous_min_coverage": 0.60, "evalue": 1e-3, "max_target_seqs": 5,
        }
        assert annotator.options() == {"unirep_max_residues": 1024, "model": "retrained"}

    def test_the_standalone_commands_exist_with_cpus_and_timeout_options(self):
        parser = build_parser()
        args = parser.parse_args(["funvfpred", "--fasta", "p.faa", "--output", "out", "--cpus", "3", "--timeout-min", "5"])
        assert (args.command, args.fasta, args.output_dir, args.cpus, args.timeout_min) == ("funvfpred", "p.faa", "out", 3, 5)
        assert parser.parse_args(["bootstrap-funvfpred"]).command == "bootstrap-funvfpred"

    def test_the_workflow_adapter_shells_out_to_the_command_and_is_in_the_factory(self, tmp_path, monkeypatch):
        sys.path.insert(0, str(REPO_ROOT / "workflow" / "scripts"))
        try:
            from adapters.funvfpred import FunvfpredAdapter
            from factory import ToolAdapterFactory

            assert ToolAdapterFactory.get_adapter("funvfpred").__class__ is FunvfpredAdapter
            adapter = FunvfpredAdapter()
            seen: list[list[str]] = []
            monkeypatch.setattr(adapter, "_execute_command", lambda cmd, log_file=None: seen.append(list(cmd)))
            adapter.run(tmp_path / "s", tmp_path / "out", threads=3)
            adapter.run(tmp_path / "p.faa", tmp_path / "out2")
        finally:
            sys.path.remove(str(REPO_ROOT / "workflow" / "scripts"))
        assert seen[0][:3] == ["funsuite", "funvfpred", str(tmp_path / "s")] and seen[0][seen[0].index("--cpus") + 1] == "3" and "--output" in seen[0]
        assert seen[1][:4] == ["funsuite", "funvfpred", "--fasta", str(tmp_path / "p.faa")] and "--cpus" not in seen[1]


# --------------------------------------------------------------------------------------------------------------------
# Kept apart from function


class TestKeptApartFromFunction:
    def test_no_function_reader_names_the_type_or_the_annotator(self):
        for module in ("ec_consensus.py", "naming.py", "product_names.py", "reference_class.py", "syntenic_ortholog.py", "mibig_entry_similarity.py", "funbgcs_entry_similarity.py"):
            text = (SRC / "bgc_annotate" / module).read_text(encoding="utf-8")
            assert "virulence_prediction" not in text and "funvfpred" not in text.lower(), module
        for resource in (SRC / "resources" / "annotation_class_map.yaml", *(SRC / "resources" / "naming").glob("*.yaml")):
            assert "virulence_prediction" not in resource.read_text(encoding="utf-8"), resource.name
        imports = [line for line in (SRC / "bgc_annotate" / "funvfpred.py").read_text(encoding="utf-8").splitlines() if re.match(r"(from|import) ", line)]
        assert imports and not [line for line in imports if re.search(r"ec_nomenclature|ec_consensus|product_names|naming|reference_class|reconcile|syntenic|refhits_claims", line)]

    def test_a_gene_keeps_its_role_level_class_ec_and_product_when_virulence_rows_are_added(self, annotated):
        sample, _ = annotated
        rows = [
            ev(ANNOTATOR, "virulence_prediction", r["feature_id"], "G1", level_hint=r["level_hint"], qualifiers=r["qualifiers"], heuristic=True)
            for r in (_row(sample, tag) for tag in GENES)
            if r["qualifiers"]["polarity"] == "positive"
        ]
        function = [
            ev(
                "reference_homology", "ref_hit", "swissprot_fungi:Q00001", "G1", level_hint="E1", identity=0.9, q_coverage=0.95, t_coverage=0.95,
                db_name="swissprot_fungi", db_version="1",
                qualifiers={"database": "swissprot_fungi", "name": "Cytochrome P450 monooxygenase", "e1_candidate": True, "experimental": True, "experimental_activity": True, "ec": ["1.14.14.1"],
                            "ec_transferable": ["1.14.14.1"], "mibig_category": [], "mite_reaction": []},
            )
        ]
        runs = [*ALL_DONE, done(ANNOTATOR)]
        without = run(function, tool_runs=runs).genes[0].model_dump(mode="json")
        with_rows = run([*function, *rows[:1]], tool_runs=runs).genes[0].model_dump(mode="json")
        for field in ("evidence_ids", "summary"):
            without.pop(field), with_rows.pop(field)
        virulence_with, virulence_without = with_rows.pop("virulence"), without.pop("virulence")
        assert (virulence_with["association"], virulence_with["association_level"]) == ("candidate", "E5") and virulence_without["association"] == "none"
        assert with_rows == without and without["level"] == "E1" and without["role"] != "unknown"
        assert {r.level_hint for r in rows} == {"E5"}

    def test_it_re_implements_nothing_of_the_tool(self):
        """The features and the forest are upstream's: the module and the wrapper have no amino-acid composition, no dipeptide count, no UniRep and no tree of their own."""
        for module in (SRC / "funvfpred.py", SRC / "funvfpred_driver.py", SRC / "bgc_annotate" / "funvfpred.py"):
            text = module.read_text(encoding="utf-8")
            assert not re.search(r"def compute_(aac|dde)|RandomForestClassifier\(|class mLSTM|\.fit\(|ACDEFGHIKLMNPQRSTVWY", text), module.name
        assert "predict_virulence" in (SRC / "funvfpred_driver.py").read_text(encoding="utf-8")
        trainer = ast.parse((SRC / "funvfpred_train.py").read_text(encoding="utf-8"))
        keywords = {kw.arg for node in ast.walk(trainer) if isinstance(node, ast.Call) for kw in node.keywords}
        starred = [node for node in ast.walk(trainer) if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "RandomForestClassifier"]
        assert len(starred) == 1 and starred[0].keywords[0].arg is None and not starred[0].args, "the forest is built from the parameters READ from the pinned script (**)"
        assert not keywords & {"n_estimators", "max_depth", "random_state", "min_samples_split", "min_samples_leaf", "max_features", "bootstrap", "criterion"}, "none retyped"


# --------------------------------------------------------------------------------------------------------------------
# The standalone command


class TestTheStandaloneCommand:
    def test_it_writes_one_line_per_protein_and_applies_no_host_gate(self, tmp_path, installed):
        out = tmp_path / "out"
        proteins = [(KEYS[tag], PROTEINS[tag]) for tag in GENES[:4]]
        record = run_funvfpred_command(proteins, out, 2, fresh_limit(), identities={KEYS["SYN_001"]: (("SYN_001",), ("BGC_A",))})
        assert record["queries"] == 4 and record["level_hint"] == "E5" and record["tool_version"] == "1909ded" and record["locally_calibrated"] is False
        assert record["by_prediction"] == {"non_virulent": 1, "not_assessed": 1, "virulent": 2} and record["queries_called_virulent"] == 2
        assert record["host_gate"].startswith("not applied by the standalone command") and record["training_overlap_unmeasured"] is True
        with open(out / "funvfpred.tsv", encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle, delimiter="\t"))
        assert [r["query"] for r in rows] == [KEYS[t] for t in GENES[:4]] and rows[0]["locus_tags"] == "SYN_001" and rows[0]["bgc_ids"] == "BGC_A"
        assert (rows[0]["prediction"], rows[0]["probability_virulent"], rows[0]["level_hint"]) == ("Virulent", "0.8", "E5")
        assert (rows[3]["prediction"], rows[3]["not_assessed_reason"]) == ("not assessed", SKIP_REASON)
        assert (out / "raw" / annotator.ANSWER_FILE).is_file()
        assert json.loads((out / "funvfpred.json").read_text(encoding="utf-8")) == record
        assert record["model"]["kind"] == "retrained" and record["model"]["sha256"] == RETRAINED_SHA and record["method"] == "funsuite-heuristic:funvfpred-retrain"
        assert record["training_overlap"] is None and record["scores_table"] == "funvfpred_scores.tsv"

    def test_it_writes_the_score_table_t688s_measurement_3_reads_with_scores(self, tmp_path, installed):
        out = tmp_path / "out"
        proteins = [(KEYS[tag], PROTEINS[tag]) for tag in GENES[:4]]
        run_funvfpred_command(proteins, out, 2, fresh_limit())
        lines = (out / "funvfpred_scores.tsv").read_text(encoding="utf-8").splitlines()
        assert lines[0] == "accession\tscore" and len(lines) == 1 + 3, "the skipped protein has no score and no line"
        spec = importlib.util.spec_from_file_location("virulence_calibration_scores", REPO_ROOT / "tests" / "benchmark" / "virulence_calibration.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        read = module.read_scores(out / "funvfpred_scores.tsv")
        assert read == {KEYS[t]: _stand_in_call(t)[1] for t in GENES[:4] if _stand_in_call(t) is not None}, "m3's own reader takes the table as it is"

    def test_the_authors_forest_answers_on_request_under_its_own_method_and_licence(self, tmp_path, installed):
        out = tmp_path / "out"
        record = run_funvfpred_command([(KEYS["SYN_001"], PROTEINS["SYN_001"])], out, 1, fresh_limit(), model="authors")
        assert record["model"]["kind"] == "authors" and record["method"] == "upstream:funvfpred@1909ded" and record["model"]["licence"] == "no licence stated"
        assert _seen(tmp_path)["request"]["model"] == str(installed / fv.MODEL_FILE)
        kept = json.loads((out / "raw" / annotator.ANSWER_FILE).read_text(encoding="utf-8"))
        assert kept["model"]["kind"] == "authors" and kept["model"]["sha256"] == fv.pinned_files()[fv.MODEL_FILE][1]
        with pytest.raises(fv.FunvfpredError, match="unknown FunVFPred forest 'mine'"):
            run_funvfpred_command([(KEYS["SYN_001"], PROTEINS["SYN_001"])], out, 1, fresh_limit(), model="mine")

    def test_the_training_overlap_is_declared_for_each_protein_and_written_as_t688s_overlap_table(self, tmp_path, installed, monkeypatch):
        asked: dict[str, Any] = {}

        def overlap(queries, *, work, threads, scope, limit, **_):
            asked.update(queries=dict(queries), work=work, threads=threads, scope=scope)
            return {
                name: fv.TrainingOverlap(name, "identical_or_near" if n == 0 else "none", 100.0 if n == 0 else None, 1.0 if n == 0 else None, "positive_P1" if n == 0 else None, 1 if n == 0 else None,
                                         "train" if n == 0 else None, n == 0)
                for n, name in enumerate(queries)
            }

        monkeypatch.setattr(fv, "training_overlap", overlap)
        out = tmp_path / "out"
        proteins = [(KEYS[tag], PROTEINS[tag]) for tag in GENES[:3]]
        record = run_funvfpred_command(proteins, out, 3, fresh_limit(), overlap_scope="training")
        assert asked["queries"] == dict(proteins) and asked["scope"] == "training" and asked["threads"] == 3
        lines = (out / "funvfpred_training_overlap.tsv").read_text(encoding="utf-8").splitlines()
        assert [line.split("\t")[:2] for line in lines] == [[KEYS["SYN_001"], "identical_or_near"], [KEYS["SYN_002"], "none"], [KEYS["SYN_003"], "none"]]
        assert record["training_overlap"]["strata"] == {"identical_or_near": 1, "homologous": 0, "none": 2} and record["training_overlap"]["scope"] == "training"
        assert record["training_overlap"]["header_line"] is False and record["training_overlap_unmeasured"] is True, "declaring the overlap is not measuring it"
        assert not (out / "funvfpred_training_overlap.tsv").read_text().startswith("accession")

    def test_the_command_has_a_model_and_an_overlap_option_and_asks_for_diamond_before_it_scores(self, tmp_path, monkeypatch, capsys):
        parser = build_parser()
        args = parser.parse_args(["funvfpred", "--fasta", "p.faa", "--output", "out", "--model", "authors", "--training-overlap", "training"])
        assert (args.model, args.training_overlap) == ("authors", "training")
        assert parser.parse_args(["funvfpred", "--fasta", "p.faa", "--output", "out"]).model is None
        with pytest.raises(SystemExit):
            parser.parse_args(["funvfpred", "--fasta", "p.faa", "--output", "out", "--model", "mine"])
        from funsuite_bgc_np import phibase_db
        from funsuite_bgc_np.cli import main

        fasta = tmp_path / "p.faa"
        fasta.write_text(">p1\nMKTAYIAKQRQISFVKSHFSRQ\n", encoding="utf-8")
        monkeypatch.setattr(phibase_db, "diamond_problem", lambda: "DIAMOND was not found in this environment")
        monkeypatch.setattr(fv, "FunvfpredDriver", lambda *a, **k: pytest.fail("the driver must not start when DIAMOND is missing"))
        with pytest.raises(SystemExit) as stop:
            main(["funvfpred", "--fasta", str(fasta), "--output", str(tmp_path / "out"), "--training-overlap", "all", "--log-dir", str(tmp_path / "logs")])
        assert stop.value.code == 2 and "--training-overlap needs DIAMOND" in capsys.readouterr().err

    def test_a_rerun_replaces_the_raw_answer(self, tmp_path, installed):
        out = tmp_path / "out"
        run_funvfpred_command([(KEYS["SYN_001"], PROTEINS["SYN_001"])], out, 1, fresh_limit())
        (out / "raw" / "stale.txt").write_text("old", encoding="utf-8")
        run_funvfpred_command([(KEYS["SYN_002"], PROTEINS["SYN_002"])], out, 1, fresh_limit())
        assert not (out / "raw" / "stale.txt").exists()


# --------------------------------------------------------------------------------------------------------------------
# The real program (needs `funsuite setup --tools funvfpred`)


@pytest.mark.integration
def test_the_real_driver_scores_proteins_with_upstreams_functions_and_forest(tmp_path):
    root = os.environ.get("FUNSUITE_FUNVFPRED_DIR")
    env = os.environ.get("FUNSUITE_FUNVFPRED_ENV")
    if not root or not env or fv.missing_funvfpred_assets(deep=True) or not fv.check_funvfpred_health()["ready"]:
        pytest.skip("FunVFPred is not installed: run `funsuite setup --tools funvfpred` and set FUNSUITE_FUNVFPRED_DIR and FUNSUITE_FUNVFPRED_ENV")
    sequences = [("short_a", "MKTAYIAKQRQISFVKSHFSRQ" * 3), ("with_stop", "MKTAYIAKQR*"), ("empty", "")]
    calls = fv.FunvfpredDriver(threads=1, time_limit=fresh_limit()).predict(sequences)
    assert [c.identifier for c in calls] == ["short_a", "with_stop", "empty"]
    assert calls[0].label in ("Virulent", "Non-Virulent") and abs(calls[0].probability_virulent + calls[0].probability_non_virulent - 1) < 1e-6
    assert "'*'" in (calls[1].skipped or "") and "no residue" in (calls[2].skipped or "")
