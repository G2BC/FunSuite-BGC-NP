"""A genome consolidated over every gene: ``funsuite consolidate --every-gene`` records the genes no BGC lists and BGC Annotate annotates them (``docs/bgc_mining.md``, ``docs/bgc_annotate.md`` §1).

The switch is off by default and, off, the report and BGC Annotate's scope are what they always were; on, the report also holds ``genes_outside_bgcs`` and ``metadata.every_gene`` and nothing else
differs. These tests run the real consolidation and the real runner on the two-gene sequence of ``test_bgc_mining_from_gene_prediction`` (one gene called by an f-BGM prediction, the other in no BGC),
read as a genome (no ``input_from_step``), with no tool but the one that reads the consolidated report (``context_ingest``).
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

from funsuite_bgc_np import mining, step_reports
from funsuite_bgc_np.bgc_annotate import load_scope, run_bgc_annotate
from funsuite_bgc_np.bgc_annotate.context_ingest import ContextIngest
from funsuite_bgc_np.bgc_annotate.runner import EVERY_GENE_TIMEOUT_MIN, every_gene_limit_problem
from funsuite_bgc_np.cli import build_parser
from funsuite_bgc_np.consolidation import consolidate_sample
from funsuite_bgc_np.consolidation.etl import EVERY_GENE_STEP_0_REFUSAL
from funsuite_bgc_np.consolidation.models import EVERY_GENE_KEY, ConsolidatedSampleReport, OutsideBgcGene
from funsuite_bgc_np.defaults import TOOL_TIMEOUTS_MIN

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_a_bgc_needs_a_detector import OPTIONS, STEP_0, write_fbgm_call  # noqa: E402
from test_bgc_mining_from_gene_prediction import Step0, step_record_id  # noqa: E402

pytestmark = pytest.mark.usefixtures("corefinder_stand_in")

#: The five keys of ``metadata.scope`` a genome has always had.
OLD_SCOPE_KEYS = {"bgcs", "genes", "distinct_sequence_keys", "genbank", "genes_without_usable_translation"}


def genome(tmp_path: Path) -> tuple[Step0, str, str]:
    """A sequence whose first gene an f-BGM call puts in a BGC and whose second is in none."""
    step = Step0(tmp_path)
    write_fbgm_call(step)
    return step, f"{step_record_id()}_g00010", f"{step_record_id()}_g00020"


def consolidated(step: Step0, **kwargs) -> ConsolidatedSampleReport:
    return consolidate_sample(sample_dir=step.sample_dir, assembly_path=step.genbank, asked_tools=["fbgm"], **OPTIONS, **kwargs)


def report_path(step: Step0) -> Path:
    return step.sample_dir / step_reports.BGC_MINING_REPORT


def normalised(path: Path) -> dict:
    """The report as written, without what a run stamps on it (the time and the code that wrote it)."""
    data = json.loads(path.read_text(encoding="utf-8"))
    data.pop("created_at", None)
    for key in ("funsuite_commit", "funsuite_dirty", "funsuite_dirty_files", "funsuite_version"):
        data["metadata"].pop(key, None)
    return data


class TestTheSwitchIsOffByDefault:
    def test_a_genome_has_no_genes_outside_its_bgcs_and_its_json_holds_neither_key(self, tmp_path):
        step, in_bgc, _ = genome(tmp_path)
        report = consolidated(step)
        assert report.genes_outside_bgcs is None and EVERY_GENE_KEY not in report.metadata
        assert [gene.locus_tag for bgc in report.bgcs for gene in bgc.genes] == [in_bgc]
        text = report_path(step).read_text(encoding="utf-8")
        assert "genes_outside_bgcs" not in text and '"every_gene"' not in text

    def test_saying_off_is_the_same_as_saying_nothing(self, tmp_path):
        step, _, _ = genome(tmp_path)
        consolidated(step)
        silent = normalised(report_path(step))
        consolidated(step, every_gene=False)
        assert normalised(report_path(step)) == silent

    def test_bgc_annotate_s_scope_of_such_a_report_is_the_old_one(self, tmp_path):
        step, in_bgc, outside = genome(tmp_path)
        consolidated(step)
        scope = load_scope(report_path(step))
        assert set(scope.genes) == {in_bgc} and outside not in scope.genes and scope.every_gene is None and not scope.over_every_gene
        assert set(scope.description()) == OLD_SCOPE_KEYS  # not one key more
        annotated = run_bgc_annotate(scope, step.sample_dir / step_reports.BGC_ANNOTATE_REPORT, [ContextIngest()], cpus=2)
        assert set(annotated.metadata["scope"]) == OLD_SCOPE_KEYS and {gene.locus_tag for gene in annotated.genes} == {in_bgc}


class TestTheSwitchOn:
    def test_the_report_records_the_genes_no_bgc_lists_and_what_the_genome_is(self, tmp_path):
        step, in_bgc, outside = genome(tmp_path)
        report = consolidated(step, every_gene=True)
        assert [gene.locus_tag for bgc in report.bgcs for gene in bgc.genes] == [in_bgc]
        (gene,) = report.genes_outside_bgcs or []
        assert isinstance(gene, OutsideBgcGene) and gene.locus_tag == outside and gene.scaffold == step_record_id() and gene.origins == []
        assert report.metadata[EVERY_GENE_KEY] == {"sequences": 1, "length_bp": 3000, "genes": 2}
        data = json.loads(report_path(step).read_text(encoding="utf-8"))
        assert [g["locus_tag"] for g in data["genes_outside_bgcs"]] == [outside] and data["metadata"]["every_gene"] == {"sequences": 1, "length_bp": 3000, "genes": 2}
        assert "input_from_step" not in data["metadata"]  # still a genome: no Starship wording, BiG-SCAPE and the other rules of a genome as before
        assert ConsolidatedSampleReport.model_validate(data).genes_outside_bgcs is not None  # and it loads again

    def test_nothing_else_of_the_report_differs(self, tmp_path):
        step, _, _ = genome(tmp_path)
        consolidated(step)
        off = normalised(report_path(step))
        consolidated(step, every_gene=True)
        on = normalised(report_path(step))
        extra = {"genes_outside_bgcs", "metadata.every_gene"}
        assert {key for key in on if key not in off} == {"genes_outside_bgcs"} and {key for key in on["metadata"] if key not in off["metadata"]} == {"every_gene"}
        on_without, off_metadata = {k: v for k, v in on.items() if k != "genes_outside_bgcs"}, copy.deepcopy(off)
        on_without["metadata"] = {k: v for k, v in on["metadata"].items() if k != "every_gene"}
        assert on_without == off_metadata, extra

    def test_bgc_annotate_annotates_every_gene_and_says_which_scope_ran(self, tmp_path):
        step, in_bgc, outside = genome(tmp_path)
        consolidated(step, every_gene=True)
        scope = load_scope(report_path(step))
        assert set(scope.genes) == {in_bgc, outside} and scope.genes[outside].bgc_ids == () and scope.genes[outside].seq_key is not None
        assert scope.over_every_gene and scope.input_from_step is None and scope.genes_outside_bgcs == 1
        described = scope.description()
        assert described["genes"] == 2 and (described["genes_in_bgcs"], described["genes_outside_bgcs"]) == (1, 1)
        assert described[EVERY_GENE_KEY] == {"sequences": 1, "length_bp": 3000, "genes": 2} and "input_from_step" not in described
        annotated = run_bgc_annotate(scope, step.sample_dir / step_reports.BGC_ANNOTATE_REPORT, [ContextIngest()], cpus=2)
        assert {gene.locus_tag for gene in annotated.genes} == {in_bgc, outside}
        assert annotated.metadata["scope"][EVERY_GENE_KEY]["length_bp"] == 3000 and annotated.metadata["scope"]["genes_outside_bgcs"] == 1

    def test_a_report_with_genes_outside_and_no_record_of_the_switch_is_not_read_as_one_by_a_guess(self, tmp_path):
        step, _, _ = genome(tmp_path)
        consolidated(step, every_gene=True)
        data = json.loads(report_path(step).read_text(encoding="utf-8"))
        del data["metadata"][EVERY_GENE_KEY]
        report_path(step).write_text(json.dumps(data), encoding="utf-8")
        scope = load_scope(report_path(step))
        assert scope.every_gene is None and set(scope.description()) == OLD_SCOPE_KEYS and len(scope.genes) == 2  # the genes are in scope, the description says nothing new

    def test_it_is_refused_with_gene_prediction_before_anything_is_written(self, tmp_path):
        step, _, _ = genome(tmp_path)
        with pytest.raises(ValueError, match="already records every gene"):
            consolidated(step, every_gene=True, input_from_step=STEP_0)
        assert not report_path(step).exists()
        with pytest.raises(ValueError, match="already records every gene"):
            mining.discover_bgcs([step.input_dir], output_dir=step.results, cpus=1, tools="antismash", every_gene=True, from_gene_prediction=True)
        assert "already records every gene" in EVERY_GENE_STEP_0_REFUSAL


class TestTheTimeLimit:
    def test_a_genome_over_every_gene_is_refused_the_limit_of_a_run_over_the_genes_of_its_bgcs(self, tmp_path):
        step, _, _ = genome(tmp_path)
        consolidated(step, every_gene=True)
        scope = load_scope(report_path(step))
        production = TOOL_TIMEOUTS_MIN["bgc_annotate"]
        problem = every_gene_limit_problem(scope, production)
        assert problem and "--every-gene" in problem and "--timeout-min" in problem and "timeouts.bgc_annotate" in problem
        assert every_gene_limit_problem(scope, production - 1) == problem.replace(f"{production:g} minutes", f"{production - 1:g} minutes")
        assert every_gene_limit_problem(scope, production + 1) is None and every_gene_limit_problem(scope, EVERY_GENE_TIMEOUT_MIN) is None
        assert every_gene_limit_problem(scope, None) is None  # a caller that names none gets the limit of a whole-genome InterProScan run
        with pytest.raises(ValueError, match="stopped hours in"):
            run_bgc_annotate(scope, step.sample_dir / step_reports.BGC_ANNOTATE_REPORT, [ContextIngest()], cpus=2, timeout_min=production)
        assert not (step.sample_dir / step_reports.BGC_ANNOTATE_REPORT).exists()

    def test_with_no_limit_named_it_is_the_whole_genome_interproscan_limit_and_the_log_says_so(self, tmp_path):
        step, _, _ = genome(tmp_path)
        consolidated(step, every_gene=True)
        scope = load_scope(report_path(step))
        lines: list[str] = []
        run_bgc_annotate(scope, step.sample_dir / step_reports.BGC_ANNOTATE_REPORT, [ContextIngest()], cpus=2, log=lines.append)
        assert EVERY_GENE_TIMEOUT_MIN == TOOL_TIMEOUTS_MIN["interproscan"] > TOOL_TIMEOUTS_MIN["bgc_annotate"]
        assert any("over every gene of the genome: 2 gene(s)" in line and f"time limit {EVERY_GENE_TIMEOUT_MIN:g} min" in line for line in lines)

    def test_the_limit_of_every_other_scope_is_untouched(self, tmp_path):
        step, _, _ = genome(tmp_path)
        consolidated(step)
        scope = load_scope(report_path(step))
        assert every_gene_limit_problem(scope, TOOL_TIMEOUTS_MIN["bgc_annotate"]) is None  # a run over the genes of the BGCs keeps its limit, and so does a Gene Prediction input


class TestTheCommands:
    @pytest.mark.parametrize("command", ["bgc-mining", "consolidate"])
    def test_the_option_is_off_by_default_and_named_in_the_help(self, command, capsys):
        parser = build_parser()
        args = parser.parse_args([command, "x"])
        assert args.every_gene is False and parser.parse_args([command, "x", "--every-gene"]).every_gene is True
        with pytest.raises(SystemExit):
            parser.parse_args([command, "x", "--help"])
        assert "--every-gene" in capsys.readouterr().out

    def test_discover_bgcs_takes_it_as_an_option_of_the_consolidation(self):
        assert "every_gene" in mining.bgc_mining_option_names()
        mining.check_bgc_mining_options({"every_gene": True})

    def test_bgc_mining_and_consolidate_refuse_it_with_gene_prediction_at_once(self, capsys, tmp_path):
        from funsuite_bgc_np.cli import main

        for argv in (["bgc-mining", str(tmp_path), "--every-gene", "--from-gene-prediction"], ["consolidate", str(tmp_path), "--every-gene", "--from-gene-prediction"]):
            with pytest.raises(SystemExit):
                main(argv)
            assert "already records every gene" in capsys.readouterr().err
