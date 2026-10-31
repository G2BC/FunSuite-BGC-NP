"""T368 (board decision 51): BGC Mining's report with the results of every step merged in, written once after them.

``funsuite merge-reports``, the Snakemake rule ``merged_dataset`` (through ``workflow/scripts/run_merged_dataset.py``) and a web
job (``write_merged_dataset``) write one file, ``merged/fungi_bgc_merged.json``: the dataset ``GET /api/results`` serves, on
disk. ``consolidated/fungi_bgc_consolidated.json`` is never written by any of them: it is an input of Chemical Structure and
BGC Annotate, so a rewrite makes the next ``snakemake`` run plan both again (measured with a real dry run: ``scripts`` of the
card's Outcome). Every record is synthetic; no tool runs.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
from test_annotation_rows_endpoint import BGC, _tree

from funsuite_bgc_np import step_reports
from funsuite_bgc_np.cli import main
from funsuite_bgc_np.server.pipeline_runner import (
    load_merged_dataset,
    merged_counts_words,
    merged_step_counts,
    write_merged_dataset,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "workflow" / "scripts"
RULE = REPO_ROOT / "workflow" / "rules" / "merged_dataset.smk"
SNAKEFILE = REPO_ROOT / "workflow" / "Snakefile"
MERGED = step_reports.MERGED_DATASET_REPORT

STRUCTURE = {"predictions": [{"bgc_id": BGC, "predicted_structure_smiles": "CC(=O)O"}]}
CLASSIFICATION = {"classifications": [{"bgc_id": BGC, "funsuite_rule_based_class": "PKS"}]}
BIOACTIVITY = {"predictions": [{"bgc_id": BGC, "molecular_weight": 60.05}]}


def _full_tree(root: Path) -> Path:
    """A sample with BGC Mining's report, BGC Annotate's, and the three later steps' reports."""
    sample = _tree(root)
    for report, payload in (
        (step_reports.CHEMICAL_STRUCTURE_REPORT, STRUCTURE),
        (step_reports.CHEMICAL_CLASSIFICATION_REPORT, CLASSIFICATION),
        (step_reports.BIOACTIVITY_PROPERTIES_REPORT, BIOACTIVITY),
    ):
        (sample / report).parent.mkdir(parents=True, exist_ok=True)
        (sample / report).write_text(json.dumps(payload), encoding="utf-8")
    return sample


_RUNS = iter(range(1, 1000))


def _run(*args: str) -> int:
    """``funsuite <args>`` in this process. A run's log directory is named by the second and the process, so each run gets
    its own ``--log-dir`` (the one a test names is the parent of them)."""
    args = list(args)
    if "--log-dir" in args:
        at = args.index("--log-dir") + 1
        args[at] = str(Path(args[at]) / f"run{next(_RUNS)}")
    try:
        return main(args)
    except SystemExit as exit_info:
        return int(exit_info.code or 0)


class TestTheDatasetOnDisk:
    def test_it_is_what_the_web_serves_and_consolidated_is_not_written(self, tmp_path):
        sample = _full_tree(tmp_path)
        consolidated = sample / step_reports.BGC_MINING_REPORT
        before, mtime = consolidated.read_bytes(), consolidated.stat().st_mtime_ns

        enrichment = write_merged_dataset(consolidated)

        assert enrichment.failures == [] and enrichment.save_error is None
        written = json.loads((sample / MERGED).read_text(encoding="utf-8"))
        assert written == load_merged_dataset(consolidated).data == enrichment.data
        bgc = written["bgcs"][0]
        assert bgc["annotation"]["bgc_id"] == BGC and "context_rows" not in bgc["annotation"]
        assert {g["locus_tag"] for g in bgc["genes"] if g.get("annotation")} == {"AFUA_6G08470", "AFUA_6G08480"}
        assert bgc["structure_prediction"]["predicted_structure_smiles"] == "CC(=O)O"
        assert bgc["chemical_classification"]["funsuite_rule_based_class"] == "PKS"
        assert bgc["bioactivity_properties"]["molecular_weight"] == 60.05
        assert consolidated.read_bytes() == before and consolidated.stat().st_mtime_ns == mtime
        assert "annotation" not in json.loads(before)["bgcs"][0]

    def test_a_step_that_has_not_run_is_skipped_and_counted_as_none(self, tmp_path):
        sample = _tree(tmp_path)  # BGC Mining and BGC Annotate only
        enrichment = write_merged_dataset(sample / step_reports.BGC_MINING_REPORT)
        assert enrichment.failures == [] and enrichment.warnings == []
        assert merged_step_counts(enrichment.data) == {
            "bgc_annotate": 1, "chemical_structure": 0, "chemical_classification": 0, "bioactivity_properties": 0
        }
        assert merged_counts_words(enrichment.data) == (
            "BGC Annotate 1 of 1, Chemical Structure 0 of 1, Chemical Classification 0 of 1, Bioactivity & Properties 0 of 1"
        )

    def test_the_counts_come_from_the_dataset_and_not_from_the_files_found(self, tmp_path):
        sample = _full_tree(tmp_path)
        other = {"predictions": [{"bgc_id": "BGC_099_other", "predicted_structure_smiles": "C"}]}
        (sample / step_reports.CHEMICAL_STRUCTURE_REPORT).write_text(json.dumps(other), encoding="utf-8")
        enrichment = write_merged_dataset(sample / step_reports.BGC_MINING_REPORT)
        assert merged_step_counts(enrichment.data)["chemical_structure"] == 0  # the report names a BGC the dataset does not hold


class TestTheCommand:
    def test_it_writes_the_dataset_and_a_second_run_writes_the_same_bytes(self, tmp_path, capsys):
        sample = _full_tree(tmp_path)
        consolidated = sample / step_reports.BGC_MINING_REPORT
        before = consolidated.read_bytes()

        assert _run("merge-reports", str(sample), "--log-dir", str(tmp_path / "logs")) == 0
        first = (sample / MERGED).read_bytes()
        out = capsys.readouterr().out
        assert "BGC Annotate 1 of 1, Chemical Structure 1 of 1, Chemical Classification 1 of 1, Bioactivity & Properties 1 of 1" in out
        assert str(sample / MERGED) in out

        assert _run("merge-reports", str(consolidated), "--log-dir", str(tmp_path / "logs")) == 0  # the JSON path names the same sample
        assert (sample / MERGED).read_bytes() == first
        assert consolidated.read_bytes() == before
        # the command, a job (write_merged_dataset) and what GET /api/results serves are one dataset
        assert json.loads(first) == load_merged_dataset(consolidated).data
        assert list((tmp_path / "logs").glob("run*/run-*/initialization.log"))  # the run was logged

    def test_the_output_option_names_the_file(self, tmp_path):
        sample = _full_tree(tmp_path)
        target = tmp_path / "elsewhere" / "dataset.json"
        assert _run("merge-reports", "-i", str(sample), "-o", str(target), "--log-dir", str(tmp_path / "logs")) == 0
        assert json.loads(target.read_text(encoding="utf-8"))["bgcs"][0]["annotation"]["bgc_id"] == BGC
        assert not (sample / MERGED).exists()

    def test_a_report_that_exists_and_cannot_be_merged_is_exit_1_and_an_earlier_dataset_stays(self, tmp_path, capsys):
        sample = _full_tree(tmp_path)
        assert _run("merge-reports", str(sample), "--log-dir", str(tmp_path / "logs")) == 0
        earlier = (sample / MERGED).read_bytes()
        (sample / step_reports.CHEMICAL_CLASSIFICATION_REPORT).write_text('{"classifications": [{"bgc_id": ', encoding="utf-8")
        capsys.readouterr()

        assert _run("merge-reports", str(sample), "--log-dir", str(tmp_path / "logs")) == 1
        out = capsys.readouterr().out
        assert "Chemical Classification report" in out and "exists but cannot be merged" in out
        assert "No merged dataset was written" in out and "Run finished with errors" in out
        assert (sample / MERGED).read_bytes() == earlier  # never half-merged

    def test_a_dataset_that_cannot_be_read_is_a_usage_error_before_any_log_is_made(self, tmp_path, capsys):
        sample = _full_tree(tmp_path)
        (sample / step_reports.BGC_MINING_REPORT).write_text('{"sample_id": "x", "bgcs": [', encoding="utf-8")
        assert _run("merge-reports", str(sample), "--log-dir", str(tmp_path / "logs")) == 2
        assert "cannot be read" in capsys.readouterr().err
        assert not (tmp_path / "logs").exists() and not (sample / step_reports.MERGED_DIR).exists()

    def test_no_input_and_a_missing_path_are_usage_errors(self, tmp_path, capsys):
        assert _run("merge-reports", "--log-dir", str(tmp_path / "logs")) == 2
        assert "Please provide a sample directory" in capsys.readouterr().err
        assert _run("merge-reports", str(tmp_path / "nope"), "--log-dir", str(tmp_path / "logs")) == 2
        assert "does not exist" in capsys.readouterr().err

    def test_a_diagram_outside_the_tree_is_a_warning_and_the_dataset_is_written(self, tmp_path, capsys):
        sample = _full_tree(tmp_path)
        outside = tmp_path / "elsewhere.svg"
        outside.write_text("<svg/>", encoding="utf-8")
        report = {"predictions": [{**STRUCTURE["predictions"][0], "raichu_product_svg": str(outside)}]}
        (sample / step_reports.CHEMICAL_STRUCTURE_REPORT).write_text(json.dumps(report), encoding="utf-8")
        assert _run("merge-reports", str(sample), "--log-dir", str(tmp_path / "logs")) == 0
        assert "is not read" in capsys.readouterr().out
        assert "raichu_product_svg_content" not in json.loads((sample / MERGED).read_text())["bgcs"][0]["structure_prediction"]


class TestTheRule:
    def test_the_rule_declares_the_reports_and_the_merged_dataset_and_never_the_consolidated_report_as_an_output(self):
        text = RULE.read_text(encoding="utf-8")
        assert 'consolidated_json=L("results/{sample}/consolidated/fungi_bgc_consolidated.json")' in text
        assert f'merged_json=L("results/{{sample}}/{MERGED.as_posix()}")' in text
        assert 'conda:\n        "funsuite-bgc-np"' in text and "../scripts/run_merged_dataset.py" in text
        # the rule waits for the report of every step the run makes
        for report in (
            step_reports.BGC_ANNOTATE_REPORT,
            step_reports.CHEMICAL_STRUCTURE_REPORT,
            step_reports.CHEMICAL_CLASSIFICATION_REPORT,
            step_reports.BIOACTIVITY_PROPERTIES_REPORT,
        ):
            assert report.as_posix() in text, report
        for step_list in ("CHEMICAL_STRUCTURE_TOOLS", "CHEMICAL_CLASSIFICATION_TOOLS", "BIOACTIVITY_PROPERTIES_TOOLS"):
            assert step_list in text
        # it is a target of every sample, and the rule's file is included
        snakefile = SNAKEFILE.read_text(encoding="utf-8")
        assert 'include: "rules/merged_dataset.smk"' in snakefile
        assert 'expand(L("results/{sample}/merged/fungi_bgc_merged.json"), sample=GENOMES)' in snakefile

    def test_only_the_consolidation_writes_the_consolidated_report(self):
        """Two rules writing one file are one file written twice; a rule that rewrote it after the steps made Snakemake plan
        the steps again (T368)."""
        for smk in sorted((REPO_ROOT / "workflow" / "rules").glob("*.smk")):
            blocks = re.findall(r"\n    output:\n((?:        .*\n)+)", smk.read_text(encoding="utf-8"))
            writers = [block for block in blocks if "consolidated/fungi_bgc_consolidated.json" in block]
            assert len(writers) == (1 if smk.name == "bgc_mining.smk" else 0), smk.name

    def test_the_script_is_dual_mode_runs_the_command_and_checks_the_file(self, tmp_path, monkeypatch):
        text = (SCRIPTS_DIR / "run_merged_dataset.py").read_text(encoding="utf-8")
        assert 'if "snakemake" in globals():' in text and "def main_cli()" in text and "from __future__" not in text
        monkeypatch.syspath_prepend(str(SCRIPTS_DIR))
        import run_merged_dataset

        seen: dict = {}

        def fake(cmd, **kwargs):
            seen["cmd"], seen["kwargs"] = list(cmd), kwargs
            Path(cmd[cmd.index("--output") + 1]).write_text("{}", encoding="utf-8")
            return 0

        monkeypatch.setattr(run_merged_dataset, "run_logged_command", fake)
        consolidated = tmp_path / "results" / "s" / "consolidated" / "fungi_bgc_consolidated.json"
        out = tmp_path / "results" / "s" / "merged" / "fungi_bgc_merged.json"
        log = tmp_path / "logs" / "s" / "merged_dataset.log"
        assert run_merged_dataset.run_merged_dataset_job(consolidated, out, log) == out
        assert seen["cmd"][:3] == ["funsuite", "merge-reports", str(consolidated)]
        assert seen["cmd"][seen["cmd"].index("--output") + 1] == str(out)
        assert seen["cmd"][seen["cmd"].index("--log-dir") + 1] == str(log.parent)
        assert seen["kwargs"]["log_file"] == log

        monkeypatch.setattr(run_merged_dataset, "run_logged_command", lambda cmd, **kwargs: 3)
        with pytest.raises(subprocess.CalledProcessError):
            run_merged_dataset.run_merged_dataset_job(consolidated, out, log)
        monkeypatch.setattr(run_merged_dataset, "run_logged_command", lambda cmd, **kwargs: 0)
        out.unlink()
        with pytest.raises(FileNotFoundError, match="wrote no"):
            run_merged_dataset.run_merged_dataset_job(consolidated, out, log)

    def test_the_rule_script_and_the_command_write_one_file(self, tmp_path):
        """The script's command line, run for real with this interpreter, gives the bytes the command and a job give."""
        sample = _full_tree(tmp_path)
        consolidated = sample / step_reports.BGC_MINING_REPORT
        direct = write_merged_dataset(consolidated, output_path=tmp_path / "direct.json")
        assert direct.failures == []
        shim = tmp_path / "bin" / "funsuite"
        shim.parent.mkdir()
        shim.write_text(f"#!/bin/sh\nexec {sys.executable} -m funsuite_bgc_np.cli \"$@\"\n", encoding="utf-8")
        shim.chmod(0o755)
        env_path = f"{shim.parent}:/usr/bin:/bin"
        import os

        done = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "run_merged_dataset.py"), str(consolidated), "--output", str(sample / MERGED)],
            env={**os.environ, "PATH": env_path, "PYTHONPATH": str(REPO_ROOT / "src")},
            capture_output=True,
            text=True,
            check=False,
            cwd=tmp_path,
        )
        assert done.returncode == 0, done.stdout + done.stderr
        assert (sample / MERGED).read_bytes() == (tmp_path / "direct.json").read_bytes()
