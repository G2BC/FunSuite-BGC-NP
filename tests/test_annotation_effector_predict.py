"""BGC Annotate: the ``effector_predict`` annotator, EffectorP 3.0 host-gated and capped at E4 (T682, board decision 79; ``docs/bgc_annotate.md`` §32.12).

The annotator runs EffectorP 3.0 as its own process (``python EffectorP.py -i <fasta> -o <table>``, with WEKA 3.8.4 behind it) on every protein in scope under
``host_context`` ``plant`` or ``both`` and reads upstream's own table. The unit tier runs a **stand-in ``EffectorP.py``** (a few lines of python that writes a table in
the exact format of upstream's, chosen by each sequence's length, and records what environment it was started in) through the real wrapper (``effectorp.run_effectorp``:
the real process, environment, arguments and parser) and the real runner (cache, chunks, reading key, tool runs); the real program is the integration test at the end
(it needs ``funsuite setup --tools effectorp``). The recorded oracle of the parser is ``tests/fixtures/annotation/effectorp/effectors_table.tsv``, the unedited table the
real tool wrote for the nine proteins of its own self-test.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import random
import re
import stat
import sys
import tarfile
import zipfile
from pathlib import Path
from typing import Any

import pytest
import yaml
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np import effectorp as ef
from funsuite_bgc_np import host_context as hc
from funsuite_bgc_np import step_reports
from funsuite_bgc_np.annotation_contract import sequence_key, vocabulary
from funsuite_bgc_np.bgc_annotate import ANNOTATORS, annotator_tools, default_annotator_names, load_scope, run_bgc_annotate
from funsuite_bgc_np.bgc_annotate import effector_predict as annotator
from funsuite_bgc_np.bgc_annotate import reconcile as rc
from funsuite_bgc_np.bgc_annotate.effector_predict import ANNOTATOR, EffectorPredict, protein_row, run_effectorp_command
from funsuite_bgc_np.cli import build_parser
from funsuite_bgc_np.consolidation.models import AnnotationEvidence, BgcAnnotateReport
from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS, TOOL_TIMEOUTS_MIN
from funsuite_bgc_np.reporting import TimeLimit
from funsuite_bgc_np.setup_envs import TOOL_ENVS
from funsuite_bgc_np.setup_tools import KNOWN_TOOLS, SETUP_STEP_BY_TOOL, required_tools_for_step
from test_annotation_reconcile import ALL_DONE, done, ev, run

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "src" / "funsuite_bgc_np"
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "annotation" / "effectorp" / "effectors_table.tsv"
SAMPLE = "SYN_001"


def fresh_limit() -> TimeLimit:
    """A ten-minute limit that starts now. A limit made when the module is imported starts at collection, so it
    ends ten minutes into the test session whatever the test does."""
    return TimeLimit.fixed("test", 600, "test")


#: Eight synthetic proteins of 60 to 67 residues in two BGCs; the stand-in's label is chosen by ``len(sequence) % 5``.
GENES = [f"SYN_{i:03d}" for i in range(1, 9)]
BGCS = {"BGC_A": GENES[:4], "BGC_B": GENES[4:]}


def _protein(number: int) -> str:
    rng = random.Random(682_000 + number)
    return "M" + "".join(rng.choices("ACDEFGHIKLMNPQRSTVWY", k=59 + number))


PROTEINS = {tag: _protein(number) for number, tag in enumerate(GENES)}
KEYS = {tag: sequence_key(sequence) for tag, sequence in PROTEINS.items()}

#: What the stand-in prints for ``len(sequence) % 5`` (the five labels of upstream's table, with the probabilities its code prints for them).
STAND_IN_ROWS = {
    0: ("Y (0.91)", "-", "-", "Cytoplasmic effector"),
    1: ("-", "Y (0.82)", "-", "Apoplastic effector"),
    2: ("Y (0.63)", "Y (0.77)", "-", "Apoplastic/cytoplasmic effector"),
    3: ("Y (0.88)", "Y (0.55)", "-", "Cytoplasmic/apoplastic effector"),
    4: ("-", "-", "Y (0.71)", "Non-effector"),
}

STAND_IN = f'''#!/usr/bin/env python3
"""Stand-in for upstream's EffectorP.py: same command line, same table, labels chosen by the length of each sequence. Records its environment."""
import getopt, json, os, sys, tempfile
ROWS = {json.dumps(STAND_IN_ROWS)}
opts, _ = getopt.getopt(sys.argv[1:], "hfso:E:N:i:")
options = dict(opts)
ids, seqs = [], []
for line in open(options["-i"]):
    line = line.rstrip("\\n")
    if line.startswith(">"):
        ids.append(line[1:].strip()); seqs.append("")
    else:
        seqs[-1] += line.strip()
run_dir = tempfile.mkdtemp()  # upstream does this too: TMPDIR must be the scratch directory
with open(os.path.join(os.getcwd(), "stand_in_seen.json"), "w") as seen:
    json.dump({{"argv": sys.argv[1:], "cwd": os.getcwd(), "tmp": run_dir, "path": os.environ["PATH"].split(os.pathsep)[:3], "java_home": os.environ.get("JAVA_HOME"),
               "pythonpath": os.environ.get("PYTHONPATH"), "java_tool_options": os.environ.get("JAVA_TOOL_OPTIONS"), "nobytecode": os.environ.get("PYTHONDONTWRITEBYTECODE"),
               "script_dir": sys.path[0]}}, seen)
lines = ["# Identifier\\tCytoplasmic effector\\tApoplastic effector\\tNon-effector\\tPrediction"]
for ident, seq in zip(ids, seqs):
    lines.append("\\t".join([ident, *ROWS[str(len(seq) % 5)]]))
open(options["-o"], "w").write("\\n".join(lines) + "\\n")
print("EffectorP 3.0 is running for", len(ids), "proteins (stand-in)")
'''


@pytest.fixture
def installed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An asset root holding the stand-in ``EffectorP.py`` and a helper environment whose python is this interpreter and whose ``lib/jvm/bin/java`` is a stand-in."""
    root = tmp_path / "assets"
    root.mkdir()
    (root / ef.SCRIPT).write_text(STAND_IN, encoding="utf-8")
    env = tmp_path / "funsuite-effectorp"
    (env / "bin").mkdir(parents=True)
    (env / "bin" / "python").symlink_to(sys.executable)
    java = env / "lib" / "jvm" / "bin" / "java"
    java.parent.mkdir(parents=True)
    java.write_text('#!/bin/sh\necho \'openjdk version "17.0.18" 2026-01-20 LTS\' >&2\n', encoding="utf-8")
    java.chmod(java.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("FUNSUITE_EFFECTORP_DIR", str(root))
    monkeypatch.setenv("FUNSUITE_EFFECTORP_ENV", str(env))
    monkeypatch.setattr(ef, "missing_effectorp_assets", lambda root=None, deep=False: [])
    monkeypatch.setattr(ef, "effectorp_asset_problems", lambda root=None, deep=False: {"files": []})
    EffectorCounter.processes = 0
    original = ef.run_effectorp

    def counting(*args: Any, **kwargs: Any):
        EffectorCounter.processes += 1
        return original(*args, **kwargs)

    monkeypatch.setattr(ef, "run_effectorp", counting)
    return root


class EffectorCounter:
    """How many EffectorP processes the runner started."""

    processes = 0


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


def _run(sample: Path, host: str = "plant") -> BgcAnnotateReport:
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [EffectorPredict()], cpus=2, host_context=host)


def _table(sample: Path) -> list[dict[str, Any]]:
    with open(sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR), encoding="utf-8", newline="") as handle:
        return [{**row, "qualifiers": json.loads(row["qualifiers"])} for row in csv.DictReader(handle, delimiter="\t")]


def _row(sample: Path, tag: str) -> dict[str, Any]:
    (found,) = [r for r in _table(sample) if r["locus_tag"] == tag]
    return found


def _label(tag: str) -> str:
    return STAND_IN_ROWS[len(PROTEINS[tag]) % 5][3]


@pytest.fixture
def annotated(tmp_path: Path, installed: Path):
    sample = _tree(tmp_path)
    return sample, _run(sample)


# --------------------------------------------------------------------------------------------------------------------
# The table of upstream's tool: the parser, against the recorded real output


class TestTheTable:
    def test_the_real_table_of_the_self_test_parses_to_the_calls_the_authors_show(self):
        calls = ef.parse_table(FIXTURE.read_text(encoding="utf-8"))
        assert [(c.identifier, c.prediction) for c in calls][:3] == [
            ("AvrM Melampsora lini", "Cytoplasmic effector"),
            ("Avr1-CO39 Magnaporthe oryzae", "Cytoplasmic/apoplastic effector"),
            ("ToxA Parastagonospora nodorum", "Apoplastic/cytoplasmic effector"),
        ]
        by_name = {c.identifier.split()[0]: c for c in calls}
        assert (by_name["AvrM"].cytoplasmic, by_name["AvrM"].apoplastic, by_name["AvrM"].non_effector) == (1.0, None, None)
        assert (by_name["Avr1-CO39"].cytoplasmic, by_name["Avr1-CO39"].apoplastic) == (0.945, 0.667) and by_name["Avr1-CO39"].called == ("cytoplasmic", "apoplastic")
        assert by_name["ToxA"].called == ("apoplastic", "cytoplasmic") and (by_name["ToxA"].apoplastic, by_name["ToxA"].cytoplasmic) == (0.767, 0.551)
        assert by_name["Zt6"].called == ("apoplastic",) and by_name["Zt6"].cytoplasmic is None
        assert by_name["Zinc"].called == () and by_name["Zinc"].non_effector == 0.737 and by_name["Zinc"].cytoplasmic is None and by_name["Zinc"].apoplastic is None
        assert len(calls) == 9 and sum(1 for c in calls if c.called) == 7

    def test_a_probability_is_printed_only_for_a_class_the_label_calls(self):
        for call in ef.parse_table(FIXTURE.read_text(encoding="utf-8")):
            assert (call.cytoplasmic is not None) == ("cytoplasmic" in call.called)
            assert (call.apoplastic is not None) == ("apoplastic" in call.called)
            assert (call.non_effector is not None) == (not call.called)

    @pytest.mark.parametrize(
        ("mutation", "message"),
        [
            (lambda t: t.replace("# Identifier", "# Name", 1), "header"),
            (lambda t: t.replace("Cytoplasmic effector\n", "Cytoplasmic toxin\n", 1), "unknown prediction"),
            (lambda t: t.replace("Y (1.0)\t-\t-\tCytoplasmic effector", "Y (1.0)\t-\t-\t-\tCytoplasmic effector", 1), "column"),
            (lambda t: t.replace("Y (1.0)", "Y (1.7)", 1), "expected"),
            (lambda t: t.replace("Y (1.0)\t-\t-\tCytoplasmic effector", "-\t-\t-\tCytoplasmic effector", 1), "do not agree"),
            (lambda t: t.replace("\t-\t-\tY (0.737)", "\tY (0.5)\t-\tY (0.737)", 1), "do not agree"),
            (lambda t: "", "empty"),
        ],
    )
    def test_anything_unexpected_is_an_error_never_a_guess(self, mutation, message):
        with pytest.raises(ef.EffectorpError, match=message):
            ef.parse_table(mutation(FIXTURE.read_text(encoding="utf-8")))

    def test_the_five_labels_and_the_stated_rates_are_the_papers(self):
        assert set(ef.PREDICTIONS) == {"Cytoplasmic effector", "Apoplastic effector", "Cytoplasmic/apoplastic effector", "Apoplastic/cytoplasmic effector", "Non-effector"}
        assert ef.STATED_FALSE_POSITIVE_RATES == {"apoplastic": 0.03, "cytoplasmic": 0.08} and ef.CALL_THRESHOLD == 0.5


# --------------------------------------------------------------------------------------------------------------------
# The run: the real wrapper around the stand-in program


class TestTheRun:
    def test_it_runs_the_program_as_its_own_process_with_the_java_environment_and_reads_its_table(self, tmp_path, installed):
        work = tmp_path / "work"
        proteins = [(KEYS[tag], PROTEINS[tag]) for tag in GENES[:3]]
        result = ef.run_effectorp(proteins, work, fresh_limit())
        assert [c.identifier for c in result.calls] == [k for k, _ in proteins]
        assert result.command[1] == str(installed / ef.SCRIPT) and result.command[2:] == ("-i", str(work / "input.faa"), "-o", str(work / "effectorp.tsv"))
        seen = json.loads((work / "stand_in_seen.json").read_text(encoding="utf-8"))
        env_dir = Path(os.environ["FUNSUITE_EFFECTORP_ENV"])
        assert seen["path"][:2] == [str(env_dir / "bin"), str(env_dir / "lib" / "jvm" / "bin")], "the environment's bin/ and its JVM's bin/ lead PATH: upstream runs `java` by name"
        assert seen["java_home"] == str(env_dir / "lib" / "jvm") and seen["pythonpath"] is None and seen["nobytecode"] == "1"
        assert seen["tmp"].startswith(str(work / "tmp")), "upstream's scratch directory is made inside the chunk's work directory"
        assert seen["script_dir"] == str(installed), "upstream imports its own functions.py from its directory"
        assert (work / "effectorp.tsv").is_file() and (work / "effectorp.log").read_text(encoding="utf-8").startswith("EffectorP 3.0 is running for 3 proteins")
        assert not (work / "tmp").exists(), "the scratch directory is removed"

    def test_a_host_java_option_never_reaches_the_program(self, tmp_path, installed, monkeypatch):
        monkeypatch.setenv("JAVA_TOOL_OPTIONS", "-Xmx1g")
        monkeypatch.setenv("PYTHONPATH", "/somewhere")
        ef.run_effectorp([(KEYS["SYN_001"], PROTEINS["SYN_001"])], tmp_path / "w", fresh_limit())
        seen = json.loads((tmp_path / "w" / "stand_in_seen.json").read_text(encoding="utf-8"))
        assert seen["java_tool_options"] is None and seen["pythonpath"] is None

    def test_fungal_mode_is_upstreams_dash_f_and_is_off_by_default(self, tmp_path, installed):
        assert TOOL_DEFAULTS["effectorp"] == {"fungal_mode": False} and "effectorp" in FIXED_SECTIONS
        ef.run_effectorp([(KEYS["SYN_001"], PROTEINS["SYN_001"])], tmp_path / "a", fresh_limit())
        ef.run_effectorp([(KEYS["SYN_001"], PROTEINS["SYN_001"])], tmp_path / "b", fresh_limit(), fungal_mode=True)
        assert "-f" not in json.loads((tmp_path / "a" / "stand_in_seen.json").read_text())["argv"]
        assert "-f" in json.loads((tmp_path / "b" / "stand_in_seen.json").read_text())["argv"]

    def test_a_failure_of_the_program_is_an_error_with_what_it_printed(self, tmp_path, installed):
        (installed / ef.SCRIPT).write_text("import sys\nprint('Error calling WEKA: boom')\nsys.exit(1)\n", encoding="utf-8")
        with pytest.raises(ef.EffectorpError, match="exited with 1.*Error calling WEKA: boom"):
            ef.run_effectorp([(KEYS["SYN_001"], PROTEINS["SYN_001"])], tmp_path / "w", fresh_limit())
        assert not (tmp_path / "w" / "tmp").exists()

    def test_a_table_that_does_not_name_the_proteins_in_order_is_refused(self, tmp_path, installed):
        (installed / ef.SCRIPT).write_text(
            "import getopt, sys\no = dict(getopt.getopt(sys.argv[1:], 'i:o:f')[0])\n"
            "open(o['-o'], 'w').write('# Identifier\\tCytoplasmic effector\\tApoplastic effector\\tNon-effector\\tPrediction\\nother\\t-\\t-\\tY (0.7)\\tNon-effector\\n')\n",
            encoding="utf-8",
        )
        with pytest.raises(ef.EffectorpError, match="not, in order"):
            ef.run_effectorp([(KEYS["SYN_001"], PROTEINS["SYN_001"])], tmp_path / "w", fresh_limit())

    def test_an_identifier_with_a_space_or_an_empty_protein_is_refused_before_anything_runs(self, tmp_path, installed):
        with pytest.raises(ef.EffectorpError, match="one word"):
            ef.run_effectorp([("two words", "MKT")], tmp_path / "w", fresh_limit())
        with pytest.raises(ef.EffectorpError, match="no sequence"):
            ef.run_effectorp([("p1", "")], tmp_path / "w", fresh_limit())
        assert EffectorCounter.processes == 2 and not (tmp_path / "w" / "stand_in_seen.json").exists()

    def test_an_unconfigured_environment_is_a_loud_error_naming_the_setup_command(self, tmp_path, installed, monkeypatch):
        monkeypatch.delenv("FUNSUITE_EFFECTORP_ENV")
        with pytest.raises(ef.EffectorpError, match="funsuite setup --tools effectorp"):
            ef.run_effectorp([(KEYS["SYN_001"], PROTEINS["SYN_001"])], tmp_path / "w", fresh_limit())


# --------------------------------------------------------------------------------------------------------------------
# The rows


class TestTheRows:
    def test_one_row_per_protein_at_e4_with_the_probabilities_the_tool_printed(self, annotated):
        sample, report = annotated
        table = _table(sample)
        assert len(table) == 8 and {r["locus_tag"] for r in table} == set(GENES)
        for tag in GENES:
            row = _row(sample, tag)
            q = row["qualifiers"]
            cyto, apo, non, label = STAND_IN_ROWS[len(PROTEINS[tag]) % 5]
            value = lambda cell: None if cell == "-" else float(re.search(r"[0-9.]+", cell).group())  # noqa: E731
            assert (row["feature_type"], row["tool"], row["tool_version"], row["method"], row["evidence_class"]) == ("effector_prediction", "EffectorP", "3.0", "upstream:effectorp@3.0", "ml_prediction")
            assert row["level_hint"] == "E4" and row["feature_label"] == label
            assert (q["cytoplasmic_probability"], q["apoplastic_probability"], q["non_effector_probability"]) == (value(cyto), value(apo), value(non))
            assert q["prediction"] == label and q["probabilities_printed_from"] == 0.5

    def test_the_two_class_probabilities_are_separate_and_never_summed(self):
        call = ef.parse_table(FIXTURE.read_text(encoding="utf-8"))[1]  # Avr1-CO39: cytoplasmic 0.945 and apoplastic 0.667
        row = protein_row(call, "plant")
        q = row["qualifiers"]
        assert (q["cytoplasmic_probability"], q["apoplastic_probability"], q["non_effector_probability"]) == (0.945, 0.667, None)
        assert row["score"] == 0.945 and row["score_kind"] == "probability", "the score is the probability of the first class called, not a sum"
        assert q["called_classes"] == ["cytoplasmic", "apoplastic"] and q["primary_class"] == "cytoplasmic" and row["feature_id"] == "cytoplasmic_apoplastic_effector"
        numbers = [row["score"], *(v for v in q.values() if isinstance(v, float))]
        assert not any(abs(v - (0.945 + 0.667)) < 1e-9 for v in numbers), "no field is the sum of the two probabilities"

    def test_a_class_the_tool_did_not_call_is_not_printed_so_it_is_none_never_zero(self):
        cyto_only = ef.parse_table(FIXTURE.read_text(encoding="utf-8"))[0]
        q = protein_row(cyto_only, "plant")["qualifiers"]
        assert q["apoplastic_probability"] is None and q["non_effector_probability"] is None and q["cytoplasmic_probability"] == 1.0

    def test_the_stated_false_positive_rate_is_the_papers_for_the_class_called(self):
        calls = {c.identifier.split()[0]: c for c in ef.parse_table(FIXTURE.read_text(encoding="utf-8"))}
        assert protein_row(calls["AvrM"], "plant")["qualifiers"]["stated_false_positive_rate"] == 0.08
        assert protein_row(calls["Zt6"], "plant")["qualifiers"]["stated_false_positive_rate"] == 0.03
        both = protein_row(calls["Avr1-CO39"], "plant")["qualifiers"]  # cytoplasmic first
        assert both["stated_false_positive_rate"] == 0.08 and both["stated_false_positive_rates"] == {"cytoplasmic": 0.08, "apoplastic": 0.03}
        none = protein_row(calls["Zinc"], "plant")["qualifiers"]
        assert none["stated_false_positive_rate"] is None and none["stated_false_positive_rates"] == {}
        assert "3 and 8%" not in both["false_positive_rate_source"] and "doi:10.1094/MPMI-08-21-0201-R" in both["false_positive_rate_source"]

    def test_the_row_carries_what_the_virulence_axis_reads(self, annotated):
        """``polarity`` (P19: a call is positive, a non-effector no claim), ``track`` and the correlation with the size / cysteine / charge heuristic."""
        sample, _ = annotated
        for tag in GENES:
            q = _row(sample, tag)["qualifiers"]
            assert q["polarity"] == ("none" if _label(tag) == "Non-effector" else "positive")
            assert q["track"] == "plant" and q["host_context"] == "plant"
            assert q["correlated_with"] == ["sscp_features"]
            assert q["training_overlap_unmeasured"] is True and q["input_not_filtered_to_secretome"] is True
            assert q["model"] == "EffectorP 3.0 (WEKA 3.8.4 ensemble)" and q["mode"] == "default"

    def test_no_row_is_ever_above_e4_and_reconciliation_would_cap_one_that_was(self, annotated):
        sample, _ = annotated
        assert {r["level_hint"] for r in _table(sample)} == {"E4"}
        # the row is a valid contract row at E4; if a hint above the cap ever reached reconciliation, P3 (an ml_prediction is E4 at most) holds it there, and the
        # type never informs a level whatever its hint (tests/test_virulence_resistance_foundation.py pins both)
        row = protein_row(ef.parse_table(FIXTURE.read_text(encoding="utf-8"))[0], "plant")
        capped = AnnotationEvidence.create(**row, locus_tag="G1", bgc_ids=["B1"], seq_key=sequence_key("MKTAYIAKQR"), annotator=ANNOTATOR)
        assert capped.level_hint == "E4" and capped.evidence_class == "ml_prediction" and annotator.LEVEL_HINT == "E4"
        high = ev(ANNOTATOR, "effector_prediction", "cytoplasmic_effector", "G1", level_hint="E2", qualifiers=row["qualifiers"], tool="EffectorP")
        assert run([high], tool_runs=[*ALL_DONE, done(ANNOTATOR)]).genes[0].level == "E5", "even a hint above the cap informs no level"

    def test_the_summary_counts_the_labels_and_states_the_caveats(self, annotated):
        _, report = annotated
        summary = report.metadata["annotator_summaries"][ANNOTATOR]
        assert summary["ran"] is True and summary["host_gate_reason"] is None and summary["host_context"] == "plant" and summary["host_track"] == "plant"
        expected = {}
        for tag in GENES:
            expected[_label(tag)] = expected.get(_label(tag), 0) + 1
        assert summary["by_prediction"] == dict(sorted(expected.items())) and summary["genes_by_prediction"] == summary["by_prediction"]
        assert summary["proteins"] == {"in_scope": 8, "called_effector": 8 - expected.get("Non-effector", 0), "non_effector": expected.get("Non-effector", 0)}
        assert summary["rows"] == {"gene_rows": 8} and summary["genes"] == 8
        assert summary["stated_false_positive_rates"] == {"apoplastic": 0.03, "cytoplasmic": 0.08}
        assert summary["training_overlap_unmeasured"] is True and summary["correlated_with"] == ["sscp_features"] and summary["level_hint"] == "E4"
        assert summary["tool"]["proteins_run_now"] == 8 and summary["tool"]["proteins_from_cache"] == 0 and summary["tool"]["mode"] == "default"
        (run_,) = [r for r in report.tool_runs if r.annotator == ANNOTATOR]
        assert (run_.status, run_.tool, run_.tool_version, run_.keys_searched, run_.keys_with_rows) == ("done", "EffectorP", "3.0", 8, 8)
        assert run_.databases[0].name == "EffectorP 3.0 ensemble models" and run_.databases[0].sha256 == ef.files_table_sha256()

    def test_the_genes_of_a_shared_protein_each_get_the_row(self, tmp_path, installed):
        sample = _tree(tmp_path)
        report = json.loads((sample / step_reports.BGC_MINING_REPORT).read_text())
        # SYN_002 carries the same protein as SYN_001
        record = SeqIO.read(str(sample / step_reports.BGC_MINING_GENBANK), "genbank")
        for feature in record.features:
            if feature.qualifiers["locus_tag"] == ["SYN_002"]:
                feature.qualifiers["translation"] = [PROTEINS["SYN_001"]]
        SeqIO.write([record], str(sample / step_reports.BGC_MINING_GENBANK), "genbank")
        (sample / step_reports.BGC_MINING_REPORT).write_text(json.dumps(report), encoding="utf-8")
        _run(sample)
        assert EffectorCounter.processes == 1
        assert _row(sample, "SYN_001")["feature_label"] == _row(sample, "SYN_002")["feature_label"] and len(_table(sample)) == 8


# --------------------------------------------------------------------------------------------------------------------
# The host gate (T677 D2)


class TestTheHostGate:
    @pytest.mark.parametrize("host", ["plant", "both"])
    def test_plant_and_both_run_it(self, tmp_path, installed, host):
        sample = _tree(tmp_path)
        report = _run(sample, host)
        assert len(_table(sample)) == 8 and EffectorCounter.processes == 1
        assert report.metadata["annotator_summaries"][ANNOTATOR]["host_context"] == host

    @pytest.mark.parametrize(
        ("host", "reason"),
        [
            ("animal", "host context is animal; EffectorP's positive class does not occur in this input"),
            ("unknown", f"{hc.HOST_CONTEXT_UNDECLARED_REASON} ({hc.HOST_CONTEXT_HOW})"),
        ],
    )
    def test_animal_and_unknown_run_nothing_and_say_why_exactly(self, tmp_path, installed, host, reason):
        sample = _tree(tmp_path)
        report = _run(sample, host)
        assert EffectorCounter.processes == 0, "no EffectorP process, no model"
        assert _table(sample) == [], "no row at all"
        (run_,) = [r for r in report.tool_runs if r.annotator == ANNOTATOR]
        assert (run_.status, run_.tool, run_.reason) == ("not_requested", "EffectorP", reason)
        summary = report.metadata["annotator_summaries"][ANNOTATOR]
        assert summary["ran"] is False and summary["host_gate_reason"] == reason and summary["host_context"] == host
        assert "proteins" not in summary and "by_prediction" not in summary
        assert reason == annotator.gate_reason(host)

    def test_the_gate_is_the_one_helper_of_the_host_context_module(self):
        for host in hc.HOST_CONTEXTS:
            assert annotator.gate_reason(host) == hc.host_gate_reason(host, ("plant",), "EffectorP's positive class")
        assert annotator.gate_reason("plant") is None and annotator.gate_reason("both") is None

    def test_plant_and_both_share_one_cache_and_a_gated_run_is_another_key(self, tmp_path, installed):
        sample = _tree(tmp_path)
        key = lambda: json.loads((sample / "bgc_annotate" / "cache" / ANNOTATOR / "manifest.json").read_text())["cache_key"]  # noqa: E731
        _run(sample, "plant")
        plant_key, table = key(), (sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes()
        assert EffectorCounter.processes == 1
        _run(sample, "both")
        assert key() == plant_key and EffectorCounter.processes == 1, "both is served from plant's cache"
        _run(sample, "animal")
        assert key() != plant_key and _table(sample) == []
        _run(sample, "plant")
        assert EffectorCounter.processes == 2, "a table is never served to a gated run, and the plant run after it is a new search"
        assert (sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes() == table

    def test_a_gated_run_read_again_with_a_new_reading_stays_empty_and_runs_nothing(self, tmp_path, installed, monkeypatch):
        sample = _tree(tmp_path)
        _run(sample, "animal")
        monkeypatch.setattr(annotator, "ROWS_VERSION", "2")
        report = _run(sample, "animal")
        (run_,) = [r for r in report.tool_runs if r.annotator == ANNOTATOR]
        assert run_.status == "not_requested" and _table(sample) == [] and EffectorCounter.processes == 0

    def test_the_host_context_reaches_the_annotator_through_its_options_only(self, tmp_path, installed):
        sample = _tree(tmp_path)
        seen: list[Any] = []

        class Spy(EffectorPredict):
            def describe(self, context):
                seen.append(dict(context.options))
                return super().describe(context)

        scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
        run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [Spy()], cpus=2, host_context="animal")
        assert seen == [{"host_context": "animal"}]


# --------------------------------------------------------------------------------------------------------------------
# The reading key and the cache


class TestTheReadingKey:
    def test_a_new_reading_re_reads_the_kept_tables_and_runs_no_model(self, tmp_path, installed, monkeypatch):
        sample = _tree(tmp_path)
        _run(sample)
        assert EffectorCounter.processes == 1
        before = _table(sample)
        monkeypatch.setattr(annotator, "ROWS_VERSION", "2")
        _run(sample)
        assert EffectorCounter.processes == 1, "the model is not run again"
        assert [r["feature_id"] for r in _table(sample)] == [r["feature_id"] for r in before]

    def test_both_after_plant_re_reads_and_records_the_new_host_context(self, tmp_path, installed):
        sample = _tree(tmp_path)
        _run(sample, "plant")
        _run(sample, "both")
        assert EffectorCounter.processes == 1
        assert {r["qualifiers"]["host_context"] for r in _table(sample)} == {"both"}

    def test_a_deleted_kept_table_fails_the_re_read_and_a_second_run_asks_again(self, tmp_path, installed, monkeypatch):
        sample = _tree(tmp_path)
        _run(sample)
        for table in (sample / "bgc_annotate" / "raw" / ANNOTATOR).rglob(annotator.TABLE_FILE):
            table.unlink()
        monkeypatch.setattr(annotator, "ROWS_VERSION", "3")
        report = _run(sample)
        (run_,) = [r for r in report.tool_runs if r.annotator == ANNOTATOR]
        # never silent empty rows: a chunk whose kept table is gone runs again, or the re-read fails loudly naming the file
        if run_.status == "done":
            assert EffectorCounter.processes == 2 and len(_table(sample)) == 8
        else:
            assert run_.status == "failed" and "effectorp.tsv" in (run_.reason or "")

    def test_the_fungal_mode_is_in_the_cache_key(self, tmp_path, installed, monkeypatch):
        sample = _tree(tmp_path)
        _run(sample)
        monkeypatch.setitem(TOOL_DEFAULTS["effectorp"], "fungal_mode", True)
        _run(sample)
        assert EffectorCounter.processes == 2
        assert {r["qualifiers"]["mode"] for r in _table(sample)} == {"fungal"}


# --------------------------------------------------------------------------------------------------------------------
# Kept apart from function


class TestKeptApartFromFunction:
    def test_it_is_registered_default_and_built_and_in_never_informs_level(self):
        res = rc.load_resources()
        assert "effector_prediction" in res.policies["never_informs_level"]["feature_types"]
        assert {"policy": "P3", "evidence_class": "ml_prediction", "max": "E4"} in res.policies["caps"], "an ml_prediction is E4 at most, so is effector_prediction"
        assert vocabulary().feature_types["effector_prediction"].emitters[0].evidence_class == "ml_prediction"
        assert ANNOTATOR in ANNOTATORS and ANNOTATOR in default_annotator_names() and ANNOTATOR not in vocabulary().unbuilt_annotators
        assert vocabulary().annotators[ANNOTATOR] == {"card": "T682", "default": True}
        assert EffectorPredict.required_tools == ("effectorp",) and annotator_tools([ANNOTATOR]) == ["effectorp"]
        assert "effectorp" in required_tools_for_step("bgc_annotate")

    def test_a_gene_keeps_its_role_level_class_ec_and_product_when_effector_rows_are_added(self, annotated):
        sample, _ = annotated
        effector = [
            ev(ANNOTATOR, "effector_prediction", row["feature_id"], "G1", level_hint=row["level_hint"], qualifiers=row["qualifiers"], tool="EffectorP")
            for row in (_row(sample, tag) for tag in GENES)
            if row["qualifiers"]["polarity"] == "positive"
        ]
        assert effector and {r.level_hint for r in effector} == {"E4"}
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
        with_rows = run([*function, *effector[:1]], tool_runs=runs).genes[0].model_dump(mode="json")
        for field in ("evidence_ids", "summary"):
            without.pop(field), with_rows.pop(field)
        # T686 (P19): the rows are the gene's virulence axis, beside the role and never in its place: a classifier call alone is a candidate at E4, and nothing else moves
        virulence_with, virulence_without = with_rows.pop("virulence"), without.pop("virulence")
        assert (virulence_with["association"], virulence_with["association_level"], virulence_with["evidence_kinds"]) == ("candidate", "E4", ["classifier"])
        assert virulence_without["association"] == "none"
        assert with_rows == without and without["level"] == "E1" and without["role"] != "unknown"
        alone = run(effector[:1], tool_runs=runs).genes[0]
        assert (alone.role, alone.level) == ("unknown", "E5"), "an effector call alone gives a gene no role and no level"

    def test_no_function_reader_names_the_type_or_the_annotator(self):
        for module in ("ec_consensus.py", "naming.py", "product_names.py", "reference_class.py", "syntenic_ortholog.py", "mibig_entry_similarity.py", "funbgcs_entry_similarity.py"):
            text = (SRC / "bgc_annotate" / module).read_text(encoding="utf-8")
            assert "effector_prediction" not in text and "effectorp" not in text.lower(), module
        for resource in (SRC / "resources" / "annotation_class_map.yaml", *(SRC / "resources" / "naming").glob("*.yaml")):
            assert "effector_prediction" not in resource.read_text(encoding="utf-8"), resource.name
        imports = [line for line in (SRC / "bgc_annotate" / "effector_predict.py").read_text(encoding="utf-8").splitlines() if re.match(r"(from|import) ", line)]
        assert imports and not [line for line in imports if re.search(r"ec_nomenclature|ec_consensus|product_names|naming|reference_class|reconcile|syntenic|refhits_claims", line)]

    def test_it_re_implements_nothing_of_the_tool(self):
        """Every number in a row is read from upstream's table: the module has no feature, no WEKA call and no model of its own."""
        for module in (SRC / "effectorp.py", SRC / "bgc_annotate" / "effector_predict.py"):
            text = module.read_text(encoding="utf-8")
            assert not re.search(r"HYDRO_DIC|MOLECULAR_WEIGHT|\bARFF\b|weka\.classifiers", text), module.name
        assert "weka.classifiers" not in (SRC / "effectorp.py").read_text(encoding="utf-8")


# --------------------------------------------------------------------------------------------------------------------
# The standalone command


class TestTheStandaloneCommand:
    def test_it_writes_one_line_per_protein_and_applies_no_host_gate(self, tmp_path, installed):
        out = tmp_path / "out"
        proteins = [(KEYS[tag], PROTEINS[tag]) for tag in GENES[:4]]
        record = run_effectorp_command(proteins, out, fresh_limit(), identities={KEYS["SYN_001"]: (("SYN_001",), ("BGC_A",))})
        assert record["queries"] == 4 and record["level_hint"] == "E4" and record["mode"] == "default" and record["tool_version"] == "3.0"
        assert record["host_gate"].startswith("not applied by the standalone command") and record["training_overlap_unmeasured"] is True
        with open(out / "effectorp.tsv", encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle, delimiter="\t"))
        assert [r["query"] for r in rows] == [KEYS[t] for t in GENES[:4]] and rows[0]["locus_tags"] == "SYN_001" and rows[0]["bgc_ids"] == "BGC_A"
        assert rows[0]["prediction"] == _label("SYN_001") and rows[0]["level_hint"] == "E4"
        assert (out / "raw" / "effectorp.tsv").is_file() and (out / "raw" / "input.faa").is_file() and (out / "raw" / "effectorp.log").is_file()
        assert json.loads((out / "effectorp.json").read_text(encoding="utf-8")) == record
        assert EffectorCounter.processes == 1

    def test_the_command_is_wired_like_the_other_standalone_tools(self):
        parser = build_parser()
        args = parser.parse_args(["effectorp", "--fasta", "x.faa", "-o", "out"])
        assert (args.fasta, args.output_dir, args.timeout_min) == ("x.faa", "out", TOOL_TIMEOUTS_MIN["effectorp"])
        assert not hasattr(args, "host_context"), "the standalone command applies no host gate"
        assert parser.parse_args(["effectorp", "results/S1"]).sample_dir_or_json == "results/S1"
        assert parser.parse_args(["bootstrap-effectorp"]).command == "bootstrap-effectorp"


# --------------------------------------------------------------------------------------------------------------------
# The installation and the pre-flight


def _synthetic_archive(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, tamper: str | None = None) -> tuple[Path, Path]:
    """A tiny archive laid out like upstream's (one top directory, the files, a WEKA zip) and the pins that describe it, installed over the module's constants."""
    jar, copying = b"JAR" * 40, b"GPL text"
    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w") as zipped:
        zipped.writestr("weka-3-8-4/weka.jar", jar)
        zipped.writestr("weka-3-8-4/COPYING", copying)
        zipped.writestr("weka-3-8-4/other.txt", b"not kept")
    weka_zip = zip_buffer.getvalue()
    files = {
        "EffectorP.py": b"print('hi')\n",
        "functions.py": b"x = 1\n",
        "LICENCE.txt": b"licence",
        "COPYING.txt": b"gpl",
        "Effectors.fasta": b">a\nMK\n",
        "TrainingData_Apoplastic_Animal_Bayes/trainingdata_iteration19_ratio3.model": b"model1",
        "TrainingData_Apoplastic_Animal_J48/trainingdata_iteration70_ratio3.model": b"model2",
    }
    table = {name: (len(data), hashlib.sha256(data).hexdigest()) for name, data in files.items()}
    table["weka-3-8-4/weka.jar"] = (len(jar), hashlib.sha256(jar).hexdigest())
    table["weka-3-8-4/COPYING"] = (len(copying), hashlib.sha256(copying).hexdigest())
    archive = tmp_path / "EffectorP-abc.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        for name, data in {**files, "weka-3-8-4.zip": weka_zip, "TrainingData_Apoplastic_Animal_Bayes/trainingdata_iteration19_ratio3.arff": b"not kept"}.items():
            payload = data[::-1] if name == tamper else data  # the same size, other bytes: only the sha256 can tell
            info = tarfile.TarInfo(f"EffectorP-3.0-abc/{name}")
            info.size = len(payload)
            tar.addfile(info, io.BytesIO(payload))
    monkeypatch.setattr(ef, "pinned_files", lambda: table)
    monkeypatch.setattr(ef, "files_table_sha256", lambda: "t" * 64)
    monkeypatch.setattr(ef, "EFFECTORP_ARCHIVE_SIZE", archive.stat().st_size)
    monkeypatch.setattr(ef, "EFFECTORP_ARCHIVE_SHA256", ef.sha256_of(archive))
    monkeypatch.setattr(ef, "WEKA_ZIP_SIZE", len(weka_zip))
    monkeypatch.setattr(ef, "WEKA_ZIP_SHA256", hashlib.sha256(weka_zip).hexdigest())
    return archive, tmp_path / "installed"


class TestTheInstallation:
    def test_the_install_keeps_only_the_pinned_files_and_writes_the_manifest_last(self, tmp_path, monkeypatch):
        archive, root = _synthetic_archive(tmp_path, monkeypatch)
        ef.bootstrap_effectorp(target_dir=root, archive=archive)
        installed_files = sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file())
        assert installed_files == sorted([*ef.pinned_files(), ef.EFFECTORP_MANIFEST]), "the training data, the WEKA zip and WEKA's other members are not kept"
        assert archive.is_file(), "an archive given by the caller is kept"
        manifest = json.loads((root / ef.EFFECTORP_MANIFEST).read_text(encoding="utf-8"))
        assert manifest["commit"] == ef.EFFECTORP_COMMIT and manifest["weka"]["version"] == "3.8.4" and manifest["files_table_sha256"] == "t" * 64
        assert ef.missing_effectorp_assets(root, deep=True) == []
        before = (root / "functions.py").stat().st_mtime_ns
        ef.bootstrap_effectorp(target_dir=root, archive=archive)
        assert (root / "functions.py").stat().st_mtime_ns == before, "an intact installation is left alone"

    def test_a_tampered_member_stops_the_install_and_nothing_is_written(self, tmp_path, monkeypatch):
        archive, root = _synthetic_archive(tmp_path, monkeypatch, tamper="functions.py")
        with pytest.raises(RuntimeError, match="functions.py.*not the pinned file"):
            ef.bootstrap_effectorp(target_dir=root, archive=archive)
        assert not [p for p in root.rglob("*") if p.is_file()]

    def test_a_wrong_archive_is_refused_before_it_is_read(self, tmp_path, monkeypatch):
        archive, root = _synthetic_archive(tmp_path, monkeypatch)
        monkeypatch.setattr(ef, "EFFECTORP_ARCHIVE_SHA256", "0" * 64)
        with pytest.raises(RuntimeError, match="not the pinned EffectorP archive"):
            ef.bootstrap_effectorp(target_dir=root, archive=archive)
        assert not [p for p in root.rglob("*") if p.is_file()]

    def test_a_changed_or_missing_file_is_a_loud_pre_flight_failure_naming_the_setup_command(self, tmp_path, monkeypatch):
        archive, root = _synthetic_archive(tmp_path, monkeypatch)
        ef.bootstrap_effectorp(target_dir=root, archive=archive)
        (root / "functions.py").write_text("x = 2\n", encoding="utf-8")  # same size, other bytes
        assert ef.missing_effectorp_assets(root) == [] and "pinned sha256" in ef.missing_effectorp_assets(root, deep=True)[0]
        (root / "EffectorP.py").unlink()
        (problem,) = [m for m in ef.missing_effectorp_assets(root) if "EffectorP.py" in m]
        assert "funsuite setup --tools effectorp" in problem
        assert "not installed" in ef.missing_effectorp_assets(tmp_path / "nowhere")[0]

    def test_a_manifest_made_from_another_pin_is_refused(self, tmp_path, monkeypatch):
        archive, root = _synthetic_archive(tmp_path, monkeypatch)
        ef.bootstrap_effectorp(target_dir=root, archive=archive)
        monkeypatch.setattr(ef, "files_table_sha256", lambda: "x" * 64)
        assert "another pin" in ef.missing_effectorp_assets(root)[0]

    def test_the_packaged_table_pins_the_files_a_run_reads(self):
        table = ef.pinned_files()
        assert len(table) == 97 and len([n for n in table if n.endswith(".model")]) == 90
        assert {ef.SCRIPT, "functions.py", "LICENCE.txt", "COPYING.txt", ef.WEKA_JAR, ef.WEKA_COPYING} <= set(table)
        assert all(re.fullmatch(r"[0-9a-f]{64}", digest) and size > 0 for size, digest in table.values())
        assert all(re.fullmatch(r"TrainingData_[A-Za-z_]+_(Bayes|J48)/trainingdata_iteration[0-9]+_ratio3\.model", n) for n in table if n.endswith(".model"))
        assert ef.EFFECTORP_ARCHIVE_URL.endswith(f"{ef.EFFECTORP_COMMIT}.tar.gz") and len(ef.EFFECTORP_COMMIT) == 40
        assert (ef.WEKA_ZIP_SIZE, ef.WEKA_ZIP_SHA256[:12]) == (55_903_656, "d44a972c03c3") and (ef.EFFECTORP_ARCHIVE_SIZE, ef.EFFECTORP_ARCHIVE_SHA256[:12]) == (66_917_368, "b2219812660b")

    def test_the_environment_spec_is_python_and_openjdk_at_the_pinned_versions(self):
        spec = yaml.safe_load((REPO_ROOT / ef.EFFECTORP_ENV_FILE).read_text(encoding="utf-8"))
        assert spec["name"] == ef.EFFECTORP_ENV_NAME == "funsuite-effectorp" and spec["channels"] == ["conda-forge"]
        pins = dict(item.split("=", 1) for item in spec["dependencies"])
        assert pins == ef.EFFECTORP_PINNED_VERSIONS


class TestThePreFlight:
    def test_a_host_without_the_environment_fails_naming_the_setup_command(self, tmp_path, monkeypatch):
        monkeypatch.setenv("FUNSUITE_EFFECTORP_DIR", str(tmp_path / "none"))
        monkeypatch.delenv("FUNSUITE_EFFECTORP_ENV", raising=False)
        health = ef.check_effectorp_health()
        assert health["ready"] is False and health["assets"] == {"files": False} and health["binaries"]["java"] is False
        assert all("funsuite setup --tools effectorp" in e for e in health["errors"])

    def test_java_at_the_pinned_major_version_is_ready_and_another_is_not(self, tmp_path, installed, monkeypatch):
        health = ef.check_effectorp_health()
        assert health["ready"] is True and health["versions"] == {"openjdk": "17.0.18"}
        java = Path(os.environ["FUNSUITE_EFFECTORP_ENV"]) / "lib" / "jvm" / "bin" / "java"
        java.write_text('#!/bin/sh\necho \'openjdk version "21.0.2" 2026-01-20\' >&2\n', encoding="utf-8")
        health = ef.check_effectorp_health()
        assert health["ready"] is False and "17 is pinned" in health["errors"][0]

    def test_a_broken_java_is_an_error(self, tmp_path, installed):
        java = Path(os.environ["FUNSUITE_EFFECTORP_ENV"]) / "lib" / "jvm" / "bin" / "java"
        java.write_text("#!/bin/sh\nexit 3\n", encoding="utf-8")
        health = ef.check_effectorp_health()
        assert health["ready"] is False and "failed (exit 3)" in health["errors"][0]


class TestTheWiring:
    def test_the_setup_step_the_known_tool_and_the_environment_agree(self):
        assert "effectorp" in KNOWN_TOOLS and "effectorp" in SETUP_STEP_BY_TOOL
        step = SETUP_STEP_BY_TOOL["effectorp"]
        assert step.helpers == ("effectorp",) and not step.requires
        spec = TOOL_ENVS["effectorp"]
        assert (spec.file, spec.name, spec.variable, spec.carries_funsuite) == (ef.EFFECTORP_ENV_FILE, "funsuite-effectorp", "FUNSUITE_EFFECTORP_ENV", False)
        assert ef.EFFECTORP_DIR_VAR == "FUNSUITE_EFFECTORP_DIR"
        from funsuite_bgc_np.setup_tools import DEEP_SHA256_CHECKS

        assert DEEP_SHA256_CHECKS["effectorp"] is ef.effectorp_deep_problems, "setup and --check-only compare every sha256"

    def test_the_standalone_adapter_and_the_factory_entry_exist(self):
        sys.path.insert(0, str(REPO_ROOT / "workflow" / "scripts"))
        try:
            from adapters import EffectorpAdapter
            from factory import ToolAdapterFactory
        finally:
            sys.path.pop(0)
        assert ToolAdapterFactory._adapters["effectorp"] is EffectorpAdapter and EffectorpAdapter.name == "effectorp"

    def test_the_thresholds_the_timeout_and_the_web_job_record(self):
        assert TOOL_TIMEOUTS_MIN["effectorp"] == 1440
        text = (SRC / "server" / "pipeline_runner.py").read_text(encoding="utf-8")
        assert 'bgc_annotate["effector_predict"]' in text and "effectorp_gate_reason" in text


# --------------------------------------------------------------------------------------------------------------------
# The real program (integration tier: needs `funsuite setup --tools effectorp`, the helper environment and its Java)


@pytest.mark.integration
def test_the_installed_effectorp_reproduces_its_recorded_self_test(tmp_path):
    health = ef.check_effectorp_health()
    if not health["ready"]:
        pytest.skip("EffectorP is not installed: " + "; ".join(health["errors"][:2]))
    fasta = ef.effectorp_root() / ef.SELFTEST_FASTA
    records = [(str(i), str(r.seq)) for i, r in enumerate(SeqIO.parse(str(fasta), "fasta"))]
    result = ef.run_effectorp(records, tmp_path / "work", TimeLimit.fixed("test", 600, "test"))
    recorded = ef.parse_table(FIXTURE.read_text(encoding="utf-8"))
    assert [c.prediction for c in result.calls] == [c.prediction for c in recorded]
    for got, want in zip(result.calls, recorded, strict=True):
        for name in ("cytoplasmic", "apoplastic", "non_effector"):
            a, b = getattr(got, name), getattr(want, name)
            assert (a is None) == (b is None) and (a is None or abs(a - b) < 0.01), (want.identifier, name, a, b)
