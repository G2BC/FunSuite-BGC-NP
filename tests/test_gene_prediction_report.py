"""Gene Prediction's report, its summary in the dataset and the places that name it (T547).

``docs/gene_prediction.md`` §7, ``docs/data_dictionary.md`` §14. The models are ``consolidation/models.py``'s; the status level is
``step_status.gene_prediction_status`` (its cases are in ``tests/test_step_status.py``). Every report here is built by
``tests/gene_prediction_testkit.py`` from invented values: nothing runs a tool, nothing downloads and no genome is read but the T546 fixture.
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any, get_args

import pytest
from gene_prediction_testkit import (
    GOLDEN,
    SUMMARY_GOLDEN,
    LENGTH_BP,
    complete_report,
    degraded_report,
    failed_report,
    gene,
    golden_text,
    input_block,
    member,
    opted_out,
    run,
    scenarios,
    summary_golden_text,
    zero_genes_report,
)
from pydantic import ValidationError

from funsuite_bgc_np import step_reports
from funsuite_bgc_np.base import NON_MINING_RESULT_DIRS
from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.consolidation.models import (
    GENE_PREDICTION_GENE_FLAGS,
    GENE_PREDICTION_NO_GENE_FLAG,
    GENE_PREDICTION_ROLES,
    ConsolidatedSampleReport,
    GeneModelSupport,
    GeneStage,
    GenePredictionInput,
    GenePredictionReport,
    GenePredictionRole,
    GenePredictionGeneFlag,
    GenePredictionSegment,
    GenePredictionSummary,
    PredictedGene,
    PredictedGeneSupport,
    StepStatus,
)
from funsuite_bgc_np.gene_prediction import check_single_sequence_input, finalize_report, gene_prediction_summary, input_block as guard_input_block
from funsuite_bgc_np.gene_prediction.genes_per_tool import EVIDENCE_MODEL_KEYS, GENE_STAGES, GENES_PER_TOOL_KEY, evidence_loci, evidence_models, gene_stage, genes_by_stage
from funsuite_bgc_np.gene_prediction.input_guard import GUARD_METHOD
from funsuite_bgc_np.gene_prediction.report import GENE_PREDICTION_SUMMARY_KEY, gene_support, weak_flag_source
from funsuite_bgc_np.pipeline_steps import GENE_PREDICTION
from funsuite_bgc_np.server import pipeline_runner
from funsuite_bgc_np.weak_gene_model import WEAK_GENE_MODEL_FLAG, WEAK_GENE_MODEL_KEY, flags_of_gene

REPO = Path(__file__).resolve().parents[1]
FIXTURES = REPO / "tests" / "fixtures" / "gene_prediction"


def _validation_error(match: str, **changes: Any) -> None:
    """Rebuild the complete report with ``changes`` and require the contract to refuse it, with ``match`` in the message."""
    data = complete_report().model_dump(mode="json")
    data.update(changes)
    with pytest.raises(ValidationError, match=match):
        GenePredictionReport.model_validate(data)


# --------------------------------------------------------------------------------------------------------------------
# The input block


class TestTheInputBlock:
    def test_an_accepted_guard_result_becomes_the_input_of_the_report(self) -> None:
        guard = check_single_sequence_input(FIXTURES / "synthetic_single.gbk", 1_192_580)
        block = guard_input_block(guard)
        assert block.file_format == "genbank" and block.record_id == "SYN000001.1" and block.length_bp == 6000
        assert block.file_sha256 == guard.file_sha256 and block.sequence_sha256 == guard.sequence_sha256
        assert Path(block.path).is_absolute() and Path(block.path).name == "synthetic_single.gbk"
        assert block.organism == "synthetic construct" and block.tax_id == "taxon:32630"
        assert block.non_acgt_bp == guard.non_acgt_bp

    def test_its_method_is_the_guards(self) -> None:
        assert GenePredictionInput.model_fields["method"].default == GUARD_METHOD
        assert guard_input_block(check_single_sequence_input(FIXTURES / "synthetic_single.fasta", 1_192_580)).method == GUARD_METHOD

    def test_a_fasta_gives_no_organism_and_nothing_is_taken_from_its_header(self) -> None:
        block = guard_input_block(check_single_sequence_input(FIXTURES / "synthetic_single.fasta", 1_192_580))
        assert block.file_format == "fasta" and block.organism is None and block.taxonomy == [] and block.tax_id is None

    def test_a_refused_input_is_never_the_input_of_a_report(self) -> None:
        refused = check_single_sequence_input(FIXTURES / "synthetic_two_records.fasta", 1_192_580)
        assert not refused.accepted
        with pytest.raises(ValueError, match="only an input the guard accepted"):
            guard_input_block(refused)

    def test_the_checksums_are_sha256_digits_and_the_counts_are_consistent(self) -> None:
        good = input_block().model_dump()
        for field in ("file_sha256", "sequence_sha256"):
            with pytest.raises(ValidationError):
                GenePredictionInput.model_validate({**good, field: "not-a-digest"})
        with pytest.raises(ValidationError, match="non_acgt_bp cannot exceed"):
            GenePredictionInput.model_validate({**good, "non_acgt_bp": good["length_bp"] + 1})
        with pytest.raises(ValidationError):
            GenePredictionInput.model_validate({**good, "length_bp": 0})
        with pytest.raises(ValidationError):
            GenePredictionInput.model_validate({**good, "file_format": "gff3"})


# --------------------------------------------------------------------------------------------------------------------
# The gene model


class TestAGeneModel:
    def _gene(self, **changes: Any) -> PredictedGene:
        fields: dict[str, Any] = {"locus_tag": "S_g00010", "start": 100, "end": 600, "strand": 1, "protein_key": "a" * 64}
        fields["segments"] = [{"start": 100, "end": 600}]
        return PredictedGene.model_validate({**fields, **changes})

    def test_a_gene_without_an_intron_has_one_segment_that_spans_it(self) -> None:
        kept = self._gene()
        assert [(s.start, s.end) for s in kept.segments] == [(100, 600)] and kept.codon_start == 1 and not kept.partial_5 and not kept.partial_3

    def test_the_segments_are_ascending_and_span_the_gene(self) -> None:
        self._gene(start=100, end=600, segments=[{"start": 100, "end": 300}, {"start": 400, "end": 600}])
        with pytest.raises(ValidationError, match="span 100-300, not 100-600"):
            self._gene(segments=[{"start": 100, "end": 300}])
        with pytest.raises(ValidationError, match="ascending and do not overlap"):
            self._gene(segments=[{"start": 100, "end": 400}, {"start": 400, "end": 600}])
        with pytest.raises(ValidationError, match="ascending and do not overlap"):  # out of order in the middle
            self._gene(segments=[{"start": 100, "end": 200}, {"start": 400, "end": 450}, {"start": 300, "end": 350}, {"start": 500, "end": 600}])
        with pytest.raises(ValidationError):
            self._gene(segments=[])
        with pytest.raises(ValidationError, match="start 500 > end 400"):
            GenePredictionSegment(start=500, end=400)

    def test_coordinates_are_one_based_and_a_strand_is_one_or_minus_one(self) -> None:
        for bad in (0, 2):
            with pytest.raises(ValidationError):
                self._gene(strand=bad)
        with pytest.raises(ValidationError):
            self._gene(start=0, segments=[{"start": 1, "end": 600}])

    def test_a_codon_start_other_than_one_is_only_for_a_model_cut_at_its_5_prime_end(self) -> None:
        with pytest.raises(ValidationError, match="only for a model cut at its 5' end"):
            self._gene(codon_start=2)
        assert self._gene(codon_start=3, partial_5=True, flags=["boundary_partial"]).codon_start == 3

    def test_the_key_is_the_sequence_key_a_locus_tag_has_no_whitespace_and_a_flag_is_listed_once(self) -> None:
        with pytest.raises(ValidationError, match="64 lower-case hexadecimal"):
            self._gene(protein_key="ABC")
        with pytest.raises(ValidationError, match="no whitespace"):
            self._gene(locus_tag="S g1")
        with pytest.raises(ValidationError, match="listed once"):
            self._gene(flags=["ambiguous_residues", "ambiguous_residues"])
        with pytest.raises(ValidationError):
            self._gene(flags=["pseudogene"])

    def test_the_key_of_a_gene_is_funsuites_sequence_key(self) -> None:
        from funsuite_bgc_np.annotation_contract import sequence_key

        assert gene("S_g1", 1, 30, 1, "MKV*").protein_key == sequence_key("MKV")  # a terminal stop is not part of the key

    def test_a_field_the_contract_does_not_name_is_refused(self) -> None:
        with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
            self._gene(product="hypothetical protein")  # Gene Prediction writes no functional note


# --------------------------------------------------------------------------------------------------------------------
# The report


class TestTheReport:
    def test_the_four_scenarios_are_valid_and_survive_a_round_trip(self) -> None:
        for name, built in scenarios().items():
            again = GenePredictionReport.model_validate(built)
            assert again.model_dump(mode="json") == built, name

    def test_the_report_names_what_it_ran_and_what_it_made(self) -> None:
        report = complete_report()
        assert report.strategy == "combined" and report.policy_version == TOOL_DEFAULTS["gene_prediction"]["policy_version"] and report.max_sequence_bp_used == 1_192_580
        assert [m.tool for m in report.strategy_members if m.opted_out] == ["annevo"]
        assert [r.tool for r in report.predictors] == ["geneml", "tiberius", "metaeuk", "miniprot", "tsebra", "projection", "starfish", "pfam"]
        assert report.starfish is not None and report.starfish.captains == len(report.starfish_captains) == 1 and report.starfish.models_written == 0  # T569
        assert len(report.genes) == 5 and report.rejected and report.deferred_lesion_loci and report.unsupported_candidates
        assert report.evidence and report.host_models is not None and report.curation
        assert report.related_species is not None and report.related_species.adopted == 1 and [g.curation for g in report.genes].count("homology_projected") == 1  # T566
        assert report.step_status is not None and report.step_status.level == "complete" and report.flags == []

    def test_the_policy_version_is_the_one_of_the_defaults(self) -> None:
        assert complete_report().policy_version == TOOL_DEFAULTS["gene_prediction"]["policy_version"]

    def test_the_input_must_be_within_the_limit_the_report_says_was_applied(self) -> None:
        _validation_error("over the limit 79,999 bp", max_sequence_bp_used=LENGTH_BP - 1)

    def test_a_gene_past_the_end_of_the_input_or_a_repeated_locus_tag_is_refused(self) -> None:
        genes = complete_report().model_dump(mode="json")["genes"]
        past = copy.deepcopy(genes)
        past[3]["end"] = past[3]["segments"][-1]["end"] = LENGTH_BP + 1
        _validation_error("past the input's 80,000 bp", genes=past)
        twice = copy.deepcopy(genes)
        twice[1]["locus_tag"] = twice[0]["locus_tag"]
        _validation_error("one gene per locus tag", genes=twice)

    def test_the_policy_version_is_three_numbers_and_the_strategy_is_named(self) -> None:
        _validation_error("policy_version", policy_version="1.0")
        _validation_error("names its strategy", strategy=" ")

    def test_a_tool_is_a_member_once_and_has_one_run_record(self) -> None:
        members = complete_report().model_dump(mode="json")["strategy_members"]
        _validation_error("one strategy member per tool", strategy_members=[*members, members[0]])
        predictors = complete_report().model_dump(mode="json")["predictors"]
        _validation_error("one run record per tool", predictors=[*predictors, predictors[0]])

    def test_the_members_and_the_run_records_agree(self) -> None:
        data = complete_report().model_dump(mode="json")
        # a run record of a tool the strategy does not list
        _validation_error("not a member of the strategy", strategy_members=[m for m in data["strategy_members"] if m["tool"] != "tiberius"])
        # a member that ran has a run record
        _validation_error("a member that ran has a run record", predictors=[p for p in data["predictors"] if p["tool"] != "tiberius"])
        # an opted-out member has no run record
        extra = {**data["predictors"][0], "tool": "annevo", "label": "ANNEVO"}
        _validation_error("opted out of has no run record", predictors=[*data["predictors"], extra])
        # the member's role and the run's
        predictors = copy.deepcopy(data["predictors"])
        predictors[0]["role"] = "consensus"
        _validation_error("role 'predictor' and the run's 'consensus' differ", predictors=predictors)
        # run=True while the run record says it was not asked
        predictors = copy.deepcopy(data["predictors"])
        predictors[0]["state"] = "not_requested"
        predictors[0]["genes_called"] = None
        predictors[0]["genes_kept"] = None  # the stamped complete report counts the kept genes of geneML (T766)
        _validation_error("says run=True but the run record's state is 'not_requested'", predictors=predictors)

    def test_a_member_is_installed_to_run_and_an_opted_out_member_is_neither(self) -> None:
        with pytest.raises(ValidationError, match="a member that ran is installed"):
            member("geneml", "geneML", installed=False)
        with pytest.raises(ValidationError, match="neither installed nor run"):
            member("annevo", "ANNEVO", opted_out=True)  # installed and run by default here
        assert opted_out("annevo", "ANNEVO").opted_out

    def test_a_tool_that_answered_gives_no_failure_reason_and_a_tool_that_did_not_proposes_no_model(self) -> None:
        reasons = [{"reason": "x", "count": 1}]
        with pytest.raises(ValidationError, match="answered gives no failure reason"):
            run("geneml", "geneML", reasons=reasons)
        with pytest.raises(ValidationError, match="only a tool that answered proposes"):
            run("geneml", "geneML", state="failed", genes_called=2)
        with pytest.raises(ValidationError, match="only a tool that answered has kept genes"):
            run("geneml", "geneML", state="failed", genes_kept=2)
        with pytest.raises(ValidationError, match="only a tool that answered has kept genes"):
            run("miniprot", "miniprot", "protein_evidence", state="not_requested", genes_supported=1)
        assert run("geneml", "geneML", state="failed", reasons=reasons).state == "failed"
        with pytest.raises(ValidationError):
            run("geneml", "geneML", state="done")
        with pytest.raises(ValidationError):
            run("geneml", "geneML", role="annotator")

    def test_zero_kept_genes_is_a_result_and_is_flagged_only_then(self) -> None:
        zero = zero_genes_report()
        assert zero.genes == [] and zero.flags == [GENE_PREDICTION_NO_GENE_FLAG] and zero.step_status is not None and zero.step_status.level == "complete"
        # genes and the flag together: refused; no genes, not failed and no flag: refused; a failed step has no flag
        _validation_error("is for a report with no kept gene", flags=[GENE_PREDICTION_NO_GENE_FLAG])
        data = zero.model_dump(mode="json")
        with pytest.raises(ValidationError, match="is flagged no_gene_predicted"):
            GenePredictionReport.model_validate({**data, "flags": []})
        failed = failed_report().model_dump(mode="json")
        with pytest.raises(ValidationError, match="a failed step has none"):
            GenePredictionReport.model_validate({**failed, "flags": [GENE_PREDICTION_NO_GENE_FLAG]})
        assert failed_report().flags == []

    def test_finalizing_sets_the_status_and_the_flag_and_nothing_else(self) -> None:
        for name, built in scenarios().items():
            bare = GenePredictionReport.model_validate({**built, "step_status": None, "flags": []})
            closed = finalize_report(bare)
            assert closed.model_dump(mode="json") == built, name
            assert closed.genes == bare.genes and closed.predictors == bare.predictors and closed.metadata == bare.metadata

    def test_a_report_not_closed_records_no_status_and_none_is_made_up(self) -> None:
        bare = GenePredictionReport.model_validate({**degraded_report().model_dump(mode="json"), "step_status": None})
        assert bare.step_status is None

    def test_the_status_recorded_must_follow_the_tools(self) -> None:
        data = degraded_report().model_dump(mode="json")
        data["step_status"]["level"] = "complete"
        with pytest.raises(ValidationError, match="does not follow from the tools"):
            GenePredictionReport.model_validate(data)


# --------------------------------------------------------------------------------------------------------------------
# The vocabularies, the golden file and the names


class TestVocabularies:
    def test_the_role_and_flag_tuples_are_the_literals(self) -> None:
        assert tuple(get_args(GenePredictionRole)) == GENE_PREDICTION_ROLES
        assert tuple(get_args(GenePredictionGeneFlag)) == GENE_PREDICTION_GENE_FLAGS

    def test_only_a_predictor_makes_models(self) -> None:
        assert GENE_PREDICTION_ROLES[0] == "predictor"

    def test_the_golden_file_of_the_web_is_what_the_testkit_builds(self) -> None:
        assert GOLDEN.read_text(encoding="utf-8") == golden_text(), (
            "web/src/tests/genePrediction.report.json is out of date: rewrite it with "
            "`PYTHONPATH=src:tests python tests/gene_prediction_testkit.py` and review the diff"
        )
        assert set(json.loads(GOLDEN.read_text(encoding="utf-8"))) == {"complete", "degraded", "zero_genes", "failed"}

    def test_the_summary_golden_of_the_web_is_what_the_server_would_put_in_the_dataset(self) -> None:
        assert SUMMARY_GOLDEN.read_text(encoding="utf-8") == summary_golden_text(), (
            "web/src/tests/genePrediction.summary.json is out of date: rewrite it with "
            "`PYTHONPATH=src:tests python tests/gene_prediction_testkit.py` and review the diff"
        )
        for summary in json.loads(SUMMARY_GOLDEN.read_text(encoding="utf-8")).values():
            GenePredictionSummary.model_validate(summary)
        text = SUMMARY_GOLDEN.read_text(encoding="utf-8")
        assert str(REPO) not in text and "/Users/" not in text and "/private/" not in text

    def test_the_golden_holds_no_path_of_this_machine(self) -> None:
        text = GOLDEN.read_text(encoding="utf-8")
        assert str(REPO) not in text and "/Users/" not in text and "/private/" not in text


class TestTheNames:
    def test_the_report_is_named_after_its_step(self) -> None:
        assert step_reports.GENE_PREDICTION_DIR == Path(GENE_PREDICTION)
        assert step_reports.GENE_PREDICTION_REPORT == Path(GENE_PREDICTION) / f"{GENE_PREDICTION}.json"
        assert pipeline_runner.GENE_PREDICTION_JSON is step_reports.GENE_PREDICTION_REPORT
        assert GENE_PREDICTION in step_reports.REPORT_DIRECTORIES

    def test_the_sample_of_the_report_is_the_parent_of_its_directory(self, tmp_path: Path) -> None:
        assert step_reports.sample_dir_of_report(tmp_path / "S1" / step_reports.GENE_PREDICTION_REPORT) == tmp_path / "S1"

    def test_its_directory_is_never_read_as_a_mining_tools_output(self) -> None:
        assert GENE_PREDICTION in NON_MINING_RESULT_DIRS

    def test_the_summary_key_is_one_word_in_the_helper_the_server_and_the_dictionary(self) -> None:
        assert GENE_PREDICTION_SUMMARY_KEY == "gene_prediction"
        dictionary = (REPO / "docs" / "data_dictionary.md").read_text(encoding="utf-8")
        assert "`metadata.gene_prediction`" in dictionary and "`metadata.step_status.gene_prediction`" in dictionary


# --------------------------------------------------------------------------------------------------------------------
# The summary and the merge


def _write_report(sample: Path, report: GenePredictionReport | dict[str, Any] | str) -> Path:
    path = sample / step_reports.GENE_PREDICTION_REPORT
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(report, str):
        path.write_text(report, encoding="utf-8")
    else:
        payload = report.model_dump(mode="json") if isinstance(report, GenePredictionReport) else report
        path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _tree(tmp_path: Path) -> Path:
    """A results tree as it was written before Gene Prediction existed: BGC Mining's report only."""
    sample = tmp_path / "S"
    (sample / "consolidated").mkdir(parents=True)
    return sample


def _dataset() -> dict[str, Any]:
    return {"sample_id": "S", "bgcs": [{"consolidated_id": "B1", "genes": []}], "metadata": {"tool_runs": {}}}


class TestTheSummary:
    def test_it_carries_the_strategy_the_tools_with_their_versions_the_count_and_the_level(self) -> None:
        summary = gene_prediction_summary(complete_report())
        assert (summary.strategy, summary.policy_version, summary.gene_count, summary.status_level) == ("combined", TOOL_DEFAULTS["gene_prediction"]["policy_version"], 5, "complete")
        assert (summary.input_record_id, summary.input_length_bp, summary.max_sequence_bp_used) == ("SYN000001.1", LENGTH_BP, 1_192_580)
        assert [(p.tool, p.role, p.state, p.version) for p in summary.predictors][:2] == [
            ("geneml", "predictor", "answered", "1.3.2"),
            ("tiberius", "predictor", "answered", "2.0.9"),
        ]
        assert summary.flags == []

    def test_the_summary_of_a_failed_failed_and_zero_gene_report_say_so(self) -> None:
        assert gene_prediction_summary(failed_report()).status_level == "failed"
        zero = gene_prediction_summary(zero_genes_report())
        assert zero.gene_count == 0 and zero.flags == [GENE_PREDICTION_NO_GENE_FLAG] and zero.status_level == "complete"
        assert gene_prediction_summary(degraded_report()).predictors[1].state == "failed"

    def test_a_report_with_no_status_has_a_summary_with_no_level(self) -> None:
        bare = GenePredictionReport.model_validate({**degraded_report().model_dump(mode="json"), "step_status": None})
        assert gene_prediction_summary(bare).status_level is None

    def test_it_is_a_valid_model_and_json_clean(self) -> None:
        summary = gene_prediction_summary(complete_report())
        assert GenePredictionSummary.model_validate(summary.model_dump(mode="json")) == summary


def _with_genes(*genes: PredictedGene, metadata: dict[str, Any] | None = None) -> GenePredictionReport:
    """The complete report with other kept genes (and, when given, other metadata); the report is not validated again, the summary reads only what it holds."""
    base = complete_report()
    return base.model_copy(update={"genes": list(genes), "metadata": metadata if metadata is not None else base.metadata})


def _kept(tag: str, start: int, agreeing: int | None, intact: int | None, *, sources: tuple[str, ...] = ("geneml",), record: bool = True, **fields: Any) -> PredictedGene:
    """A kept gene of the invented input with a support record of its own."""
    from funsuite_bgc_np.consolidation.models import PredictedGeneSource

    return gene(
        f"SYN000001.1_{tag}", start, start + 299, 1, "MSTNPKPQRKTKRNT",
        sources=[PredictedGeneSource(tool=tool, method=f"upstream:{tool}@1") for tool in sources],
        support=PredictedGeneSupport(predictors_agreeing=agreeing, protein_alignments_intact=intact) if record else None,
        **fields,
    )


class TestTheSupportOfTheKeptGenes:
    """T790: what backs each kept gene, in the summary the dataset carries (``GenePredictionSummary.gene_support``)."""

    @staticmethod
    def _eight() -> GenePredictionReport:
        return _with_genes(
            _kept("g00010", 100, 1, 0),  # weak: one predictor, no intact alignment, no host model
            _kept("g00020", 500, 2, 0, sources=("geneml", "tiberius")),  # not weak: a second predictor
            _kept("g00030", 900, 1, 3),  # not weak: an intact alignment
            _kept("g00040", 1300, 1, 0, curation="host_confirmed", host_source="refseq"),  # not weak: a host model has this very structure
            _kept("g00050", 1700, 1, 0, curation="host_model_conflict", host_source="refseq"),  # weak: the host model contradicts the gene
            _kept("g00060", 2100, 1, None),  # not assessed: no alignment count
            _kept("g00070", 2500, 0, 2, sources=("homology_projected",), curation="homology_projected", projected_from=complete_report().genes[-1].projected_from),  # no predictor proposed it
            _kept("g00080", 2900, None, None, record=False),  # no support record at all: not assessed
        )

    def test_a_gene_of_each_verdict_is_read_by_the_one_function(self) -> None:
        entries = {entry.locus_tag.split("_")[-1]: entry for entry in gene_support(self._eight())}
        assert {tag: entry.weak for tag, entry in entries.items()} == {
            "g00010": True, "g00020": False, "g00030": False, "g00040": False, "g00050": True, "g00060": None, "g00070": False, "g00080": None,
        }
        assert {tag: entry.host_supported for tag, entry in entries.items() if entry.host_supported} == {"g00040": True}
        assert not entries["g00050"].host_supported and entries["g00050"].curation == "host_model_conflict"
        assert [tag for tag, entry in entries.items() if entry.projected] == ["g00070"]
        assert entries["g00070"].sources == ["homology_projected"] and entries["g00070"].predictors_agreeing == 0
        assert entries["g00020"].sources == ["geneml", "tiberius"]

    def test_a_count_the_report_does_not_record_stays_none(self) -> None:
        entries = {entry.locus_tag.split("_")[-1]: entry for entry in gene_support(self._eight())}
        assert entries["g00060"].protein_alignments_intact is None and entries["g00060"].predictors_agreeing == 1
        assert (entries["g00080"].predictors_agreeing, entries["g00080"].protein_alignments_intact) == (None, None)
        assert entries["g00010"].protein_alignments_intact == 0, "a recorded zero is a zero"

    def test_the_entries_are_in_the_reports_order_and_place_the_gene(self) -> None:
        report = self._eight()
        entries = gene_support(report)
        assert [e.locus_tag for e in entries] == [g.locus_tag for g in report.genes]
        assert [(e.start, e.end) for e in entries] == [(g.start, g.end) for g in report.genes]

    def test_the_flags_equal_the_ones_function_for_every_gene(self) -> None:
        for report in (self._eight(), complete_report()):
            for entry, gene_ in zip(gene_support(report), report.genes, strict=True):
                assert entry.flags == flags_of_gene(gene_.model_dump(mode="json")), entry.locus_tag
                assert (WEAK_GENE_MODEL_FLAG in entry.flags) == (entry.weak is True)

    def test_a_report_written_before_the_flag_has_it_derived_and_says_so(self) -> None:
        report = self._eight()
        assert WEAK_GENE_MODEL_KEY not in report.metadata and all(WEAK_GENE_MODEL_FLAG not in g.flags for g in report.genes)
        summary = gene_prediction_summary(report)
        assert summary.weak_flag_source == "derived"
        assert [e.weak for e in summary.gene_support or []].count(True) == 2
        assert summary.gene_flags[WEAK_GENE_MODEL_FLAG] == 2, "the page's flag counts follow the support list"

    def test_a_report_that_records_the_flag_is_read_as_recorded_and_unchanged(self) -> None:
        genes = [
            _kept("g00010", 100, 1, 0, flags=[WEAK_GENE_MODEL_FLAG]),
            _kept("g00020", 500, 2, 0, sources=("geneml", "tiberius")),
        ]
        report = _with_genes(*genes, metadata={**complete_report().metadata, WEAK_GENE_MODEL_KEY: {"method": "funsuite-heuristic:weak-gene-model", "rule_version": 1}})
        summary = gene_prediction_summary(report)
        assert summary.weak_flag_source == "recorded" == weak_flag_source(report)
        assert [e.flags for e in summary.gene_support or []] == [[WEAK_GENE_MODEL_FLAG], []]
        assert summary.gene_flags == {WEAK_GENE_MODEL_FLAG: 1}

    def test_a_report_with_no_kept_gene_has_no_support_list(self) -> None:
        summary = gene_prediction_summary(zero_genes_report())
        assert summary.gene_count == 0 and summary.gene_support is None
        assert gene_prediction_summary(complete_report()).gene_support is not None

    def test_the_summary_is_a_valid_model_json_clean_and_an_older_summary_loads(self) -> None:
        summary = gene_prediction_summary(self._eight())
        assert GenePredictionSummary.model_validate(summary.model_dump(mode="json")) == summary
        older = summary.model_dump(mode="json")
        for key in ("gene_support", "weak_flag_source"):
            del older[key]
        for tool in older["predictors"]:
            del tool["evidence_models"]
        loaded = GenePredictionSummary.model_validate(older)
        assert loaded.gene_support is None and loaded.weak_flag_source is None and all(t.evidence_models is None for t in loaded.predictors)

    def test_an_entry_refuses_a_field_the_contract_does_not_name(self) -> None:
        with pytest.raises(ValidationError):
            GeneModelSupport.model_validate({"locus_tag": "x", "start": 1, "end": 2, "extra": 1})

    def test_the_support_of_two_real_starships_equals_the_kept_snapshots_gene_by_gene(self) -> None:
        """``web/src/tests/genePrediction.support.json`` holds the summaries of SSB002279.1 and SSB000683.1 (``make_gene_support_fixture.py``); the snapshots kept with the tests
        (``tests/fixtures/snapshots/support_starship_*.json``) are the server's older answers read with the same functions, so every gene must agree, and the figures are the numbers the snapshots hold."""
        fixture = json.loads((REPO / "web" / "src" / "tests" / "genePrediction.support.json").read_text(encoding="utf-8"))
        expected = {"SSB002279.1": ("example", 46, 8, 36, 2, 68, 79), "SSB000683.1": ("typical", 58, 12, 42, 4, 61, 41)}
        assert set(fixture) == set(expected)
        for tag, (name, total, weak, not_weak, not_assessed, metaeuk, miniprot) in expected.items():
            summary = GenePredictionSummary.model_validate(fixture[tag])
            support = summary.gene_support or []
            verdicts = [entry.weak for entry in support]
            assert (len(support), verdicts.count(True), verdicts.count(False), verdicts.count(None)) == (total, weak, not_weak, not_assessed), tag
            assert {t.tool: t.evidence_models for t in summary.predictors if t.evidence_models is not None} == {"metaeuk": metaeuk, "miniprot": miniprot}, tag
            assert summary.weak_flag_source == "derived"
            snapshot = json.loads((REPO / "tests" / "fixtures" / "snapshots" / f"support_starship_{name}.json").read_text(encoding="utf-8"))
            assert len(snapshot["genes"]) == total
            for entry, oracle in zip(support, snapshot["genes"], strict=True):
                assert (entry.locus_tag, entry.start, entry.end, entry.sources) == (oracle["locus_tag"], oracle["start"], oracle["end"], oracle["sources"])
                assert (entry.predictors_agreeing, entry.protein_alignments_intact, entry.curation, entry.projected) == (
                    oracle["predictors_agreeing"], oracle["protein_alignments_intact"], oracle["curation"], oracle["projected"],
                )
                assert (entry.flags, entry.weak) == (oracle["flags"], oracle["weak"]), entry.locus_tag
            assert snapshot["evidence_tools"]["metaeuk"]["predictions"] == metaeuk and snapshot["evidence_tools"]["miniprot"]["candidates"] == miniprot


class TestTheEvidenceToolsModels:
    """T790: the number of models the two protein-evidence tools made, from their run records (``GenePredictorSummary.evidence_models``)."""

    def test_metaeuk_and_miniprot_carry_their_counts_and_no_other_tool_does(self) -> None:
        summary = gene_prediction_summary(complete_report())
        assert {p.tool: p.evidence_models for p in summary.predictors if p.evidence_models is not None} == {"metaeuk": 12, "miniprot": 9}
        assert EVIDENCE_MODEL_KEYS == {"metaeuk": "predictions", "miniprot": "candidates"}

    def test_a_run_that_records_none_has_none_never_zero(self) -> None:
        by_tool = {p.tool: p.evidence_models for p in gene_prediction_summary(degraded_report()).predictors}
        assert set(by_tool.values()) == {None}
        bare = run("metaeuk", "MetaEuk", "protein_evidence")
        assert evidence_models(bare) is None

    def test_a_count_that_is_no_whole_number_or_a_tool_that_did_not_answer_has_none(self) -> None:
        for value in (True, "12", 3.5, -1, None):
            assert evidence_models(run("metaeuk", "MetaEuk", "protein_evidence", parameters={"predictions": value})) is None, value
        assert evidence_models(run("metaeuk", "MetaEuk", "protein_evidence", state="failed", parameters={"predictions": 4})) is None
        assert evidence_models(run("metaeuk", "MetaEuk", "protein_evidence", parameters={"predictions": 0})) == 0, "a recorded zero is a zero"

    def test_the_keys_of_the_other_tool_or_of_another_role_are_not_read(self) -> None:
        assert evidence_models(run("miniprot", "miniprot", "protein_evidence", parameters={"predictions": 5})) is None
        assert evidence_models(run("geneml", "geneML", "predictor", parameters={"predictions": 5, "candidates": 5})) is None
        assert evidence_models(run("metaeuk", "MetaEuk", "predictor", parameters={"predictions": 5})) is None


class TestTheStagesAndTheEvidenceLoci:
    """T815: the kept genes by the stage that decided each (``GenePredictionSummary.genes_by_stage``) and the loci of starfish and the Pfam scan (``evidence_loci``)."""

    @staticmethod
    def _one_of_each() -> GenePredictionReport:
        projected = complete_report().genes[-1].projected_from
        return _with_genes(
            _kept("g00010", 100, 3, 2),  # the consensus selected it
            _kept("g00020", 500, 2, 1, curation="host_confirmed", host_source="refseq"),  # the consensus's, a host model agrees
            _kept("g00030", 900, 1, 0, curation="host_model_conflict", host_source="refseq"),  # the consensus's, the host model disagrees
            _kept("g00040", 1300, 0, 0, sources=("host_models",), curation="host_recovered", host_source="refseq"),
            _kept("g00050", 1700, 1, 0, curation="host_corrected", host_source="refseq"),
            _kept("g00060", 2100, 1, 0, curation="family_domain_choice", host_source="refseq"),  # a family-domain choice of a host model is the host's
            _kept("g00070", 2500, 2, 1, curation="family_domain_choice"),
            _kept("g00080", 2900, 1, 0, curation="single_source"),
            _kept("g00090", 3300, 1, 2, curation="supported_rescue"),
            _kept("g00100", 3700, 0, 2, sources=("homology_projected",), curation="homology_projected", projected_from=projected),
        )

    def test_every_kept_gene_is_in_one_stage_and_the_stages_add_up_to_the_gene_count(self) -> None:
        report = self._one_of_each()
        assert [gene_stage(g) for g in report.genes] == [
            "consensus", "consensus", "consensus", "host_model", "host_model", "host_model", "family_domain_choice", "rescue", "rescue", "projection",
        ]
        stages = genes_by_stage(report.genes)
        assert list(stages) == list(GENE_STAGES) == list(get_args(GeneStage))
        assert stages == {"consensus": 3, "host_model": 3, "rescue": 2, "projection": 1, "family_domain_choice": 1}
        assert sum(stages.values()) == len(report.genes)
        assert genes_by_stage([]) == dict.fromkeys(GENE_STAGES, 0), "a stage with no gene is a recorded zero"

    def test_the_stages_equal_the_per_tool_counts_of_the_consensus_the_host_and_the_projection(self) -> None:
        # the invented genes' per-tool counts are derived from them: the base report's stamped counts describe its own genes (``genes_per_tool.report_tool_genes``)
        unstamped = self._one_of_each()
        unstamped = unstamped.model_copy(update={"metadata": {k: v for k, v in unstamped.metadata.items() if k != GENES_PER_TOOL_KEY}})
        for report in (unstamped, complete_report()):
            summary = gene_prediction_summary(report)
            kept = {p.role: p.genes_kept for p in summary.predictors if p.genes_kept is not None}
            stages = summary.genes_by_stage or {}
            assert sum(stages.values()) == summary.gene_count
            for role, stage in (("consensus", "consensus"), ("projection", "projection"), ("host_curation", "host_model")):
                if role in kept:
                    assert kept[role] == stages[stage], role

    def test_starfish_and_the_pfam_scan_carry_their_loci_and_no_other_tool_does(self) -> None:
        report = complete_report()
        summary = gene_prediction_summary(report)
        assert {p.tool: p.evidence_loci for p in summary.predictors if p.evidence_loci is not None} == {
            "starfish": len(report.starfish.loci), "pfam": report.pfam_scan.loci,
        }

    def test_a_tool_that_did_not_answer_or_a_report_with_no_record_has_none_never_zero(self) -> None:
        report = complete_report()
        assert evidence_loci(run("starfish", "starfish", "family_finder", state="failed"), report) is None
        assert evidence_loci(run("starfish", "starfish", "family_finder"), report.model_copy(update={"starfish": None})) is None
        assert evidence_loci(run("pfam", "Pfam domain scan", "domain_scan"), report.model_copy(update={"pfam_scan": None})) is None
        assert evidence_loci(run("metaeuk", "MetaEuk", "protein_evidence"), report) is None

    def test_an_older_summary_loads_with_none(self) -> None:
        older = gene_prediction_summary(complete_report()).model_dump(mode="json")
        del older["genes_by_stage"]
        for tool in older["predictors"]:
            del tool["evidence_loci"]
        loaded = GenePredictionSummary.model_validate(older)
        assert loaded.genes_by_stage is None and all(t.evidence_loci is None for t in loaded.predictors)

    def test_the_two_real_starships_split_their_kept_genes_by_stage(self) -> None:
        fixture = json.loads((REPO / "web" / "src" / "tests" / "genePrediction.support.json").read_text(encoding="utf-8"))
        expected = {
            "SSB002279.1": ({"consensus": 29, "host_model": 0, "rescue": 13, "projection": 2, "family_domain_choice": 2}, {"starfish": 3, "pfam": 31}),
            "SSB000683.1": ({"consensus": 31, "host_model": 10, "rescue": 12, "projection": 1, "family_domain_choice": 4}, {"starfish": 7, "pfam": 24}),
        }
        for tag, (stages, loci) in expected.items():
            summary = GenePredictionSummary.model_validate(fixture[tag])
            assert summary.genes_by_stage == stages and sum(stages.values()) == summary.gene_count, tag
            assert {t.tool: t.evidence_loci for t in summary.predictors if t.evidence_loci is not None} == loci, tag


class TestTheMerge:
    def test_a_tree_with_no_step_0_report_merges_exactly_as_before(self, tmp_path: Path) -> None:
        sample = _tree(tmp_path)
        data = _dataset()
        before = copy.deepcopy(data)
        enrichment = pipeline_runner.merge_step_reports(data, sample)
        assert enrichment.failures == [] and enrichment.warnings == []
        assert enrichment.data == before  # nothing is added: no key, no status
        assert GENE_PREDICTION_SUMMARY_KEY not in enrichment.data["metadata"]

    def test_a_step_0_report_adds_its_summary_and_its_status_and_nothing_else(self, tmp_path: Path) -> None:
        sample = _tree(tmp_path)
        without = pipeline_runner.merge_step_reports(_dataset(), sample).data
        _write_report(sample, degraded_report())
        enrichment = pipeline_runner.merge_step_reports(_dataset(), sample)
        assert enrichment.failures == [] and enrichment.warnings == []
        merged = enrichment.data
        summary = merged["metadata"].pop(GENE_PREDICTION_SUMMARY_KEY)
        status = merged["metadata"].pop(pipeline_runner.STEP_STATUS_KEY)
        code = merged["metadata"].pop("step_provenance")  # T651: the code that wrote the report, the one thing a merge adds beside the summary and the status
        assert list(code) == ["gene_prediction"] and set(code["gene_prediction"]) == {"funsuite_commit", "funsuite_dirty", "funsuite_dirty_files"}
        assert merged == without  # the difference is those three keys
        # a dataset that records no Gene Prediction hand-off was not mined from this report's output: the merge says so (T553)
        assert GenePredictionSummary.model_validate(summary) == gene_prediction_summary(degraded_report(), read_by_bgc_mining=False)
        assert list(status) == [GENE_PREDICTION]
        assert StepStatus.model_validate(status[GENE_PREDICTION]) == degraded_report().step_status
        assert status[GENE_PREDICTION]["level"] == "degraded"

    def test_the_status_of_step_0_comes_first_among_the_steps(self, tmp_path: Path) -> None:
        sample = _tree(tmp_path)
        _write_report(sample, complete_report())
        data = _dataset()
        data["step_status"] = StepStatus(level="complete", unit="tool_run", summary="x").model_dump(mode="json")
        recorded = pipeline_runner.merge_step_reports(data, sample).data["metadata"][pipeline_runner.STEP_STATUS_KEY]
        assert list(recorded) == [GENE_PREDICTION, "bgc_mining"]

    def test_a_report_with_no_status_adds_its_summary_and_no_level(self, tmp_path: Path) -> None:
        sample = _tree(tmp_path)
        bare = {**degraded_report().model_dump(mode="json"), "step_status": None}
        _write_report(sample, bare)
        merged = pipeline_runner.merge_step_reports(_dataset(), sample).data
        assert merged["metadata"][GENE_PREDICTION_SUMMARY_KEY]["status_level"] is None
        assert pipeline_runner.STEP_STATUS_KEY not in merged["metadata"]

    def test_the_summary_is_added_to_a_dataset_with_no_metadata_too(self, tmp_path: Path) -> None:
        sample = _tree(tmp_path)
        _write_report(sample, complete_report())
        merged = pipeline_runner.merge_step_reports({"sample_id": "S", "bgcs": []}, sample).data
        assert merged["metadata"][GENE_PREDICTION_SUMMARY_KEY]["gene_count"] == 5

    @pytest.mark.parametrize("breakage", ["not json {", json.dumps({"sample_id": "S"}), "unknown field"])
    def test_a_report_that_breaks_the_contract_is_a_failure_and_none_of_it_is_merged(self, tmp_path: Path, breakage: str) -> None:
        sample = _tree(tmp_path)
        if breakage == "unknown field":
            _write_report(sample, {**complete_report().model_dump(mode="json"), "product": "x"})
        else:
            _write_report(sample, breakage)
        enrichment = pipeline_runner.merge_step_reports(_dataset(), sample)
        assert len(enrichment.failures) == 1 and enrichment.failures[0].startswith("Gene Prediction report ")
        assert "cannot be merged into the dataset" in enrichment.failures[0]
        assert GENE_PREDICTION_SUMMARY_KEY not in enrichment.data["metadata"]
        assert pipeline_runner.STEP_STATUS_KEY not in enrichment.data["metadata"]

    def test_the_report_is_found_by_its_given_path_too(self, tmp_path: Path) -> None:
        elsewhere = _write_report(tmp_path / "elsewhere", zero_genes_report())
        sample = _tree(tmp_path)
        merged = pipeline_runner.merge_step_reports(_dataset(), sample, gene_prediction_json_path=elsewhere).data
        assert merged["metadata"][GENE_PREDICTION_SUMMARY_KEY]["flags"] == [GENE_PREDICTION_NO_GENE_FLAG]


class TestOlderReportsLoadUnchanged:
    def test_no_report_of_the_other_steps_gained_a_required_field(self) -> None:
        """Gene Prediction adds models and one key of the dataset's metadata; every report that existed before loads from its minimum."""
        from funsuite_bgc_np.consolidation.models import (
            BgcAnnotateReport,
            BioactivityPropertiesReport,
            ChemicalClassificationReport,
            ChemicalStructureReport,
        )

        minimum = {"sample_id": "s", "created_at": "t"}
        assert ConsolidatedSampleReport.model_validate(minimum).metadata == {}
        for model in (ChemicalStructureReport, ChemicalClassificationReport, BioactivityPropertiesReport):
            assert model.model_validate(minimum).step_status is None
        assert BgcAnnotateReport.model_validate({**minimum, "status": "no_annotator_run", "vocabulary_version": "1.0.0"}).step_status is None

    def test_a_consolidated_report_with_metadata_of_step_0_still_loads(self) -> None:
        """The dataset the web loads holds ``metadata.gene_prediction`` and ``metadata.step_status.gene_prediction``; ``ConsolidatedSampleReport``
        keeps ``metadata`` free-form, so a merged dataset validates (and an older one does too)."""
        summary = gene_prediction_summary(complete_report()).model_dump(mode="json")
        status = complete_report().step_status
        assert status is not None
        report = ConsolidatedSampleReport.model_validate(
            {"sample_id": "s", "created_at": "t", "metadata": {"gene_prediction": summary, "step_status": {"gene_prediction": status.model_dump(mode="json")}}}
        )
        assert report.metadata["gene_prediction"]["strategy"] == "combined"


def test_the_testkit_does_not_depend_on_this_checkout_path() -> None:
    """The invented input never names the machine (the golden is committed)."""
    assert re.fullmatch(r"/data/synthetic/SYN000001\.1\.gbk", complete_report().input.path)
