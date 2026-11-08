"""Gene Prediction: how many of the kept genes each tool gave or supports (T766, ``funsuite-heuristic:genes-per-tool``, ``docs/gene_prediction.md`` §7).

The rule is ``gene_prediction/genes_per_tool.py``. This file checks it four ways: over a hand-made report that has every role and every way a gene is kept; over the
real report of the Starbase Starship SSB000429.1 (cut down by ``tests/fixtures/gene_prediction/make_tool_genes_fixture.py``, the tallies in it made by plain counters);
through ``finish_step`` and the summary the dataset carries; and against mutants of the module, each of which the scenarios must notice.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from funsuite_bgc_np.consolidation.models import (
    GenePredictionMember,
    GenePredictionReport,
    GenePredictionSummary,
    GenePredictorRun,
    GenePredictorSummary,
    PredictedGene,
    PredictedGeneFamily,
    PredictedGeneSource,
    PredictedGeneSupport,
    ProjectedFrom,
    StepStatusReason,
)
from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.gene_prediction import genes_per_tool as gpt
from funsuite_bgc_np.gene_prediction.genes_per_tool import GENES_PER_TOOL_KEY, ToolGenes, count_runs, report_tool_genes, stamp_runs, tool_genes
from funsuite_bgc_np.gene_prediction.input_guard import check_single_sequence_input
from funsuite_bgc_np.gene_prediction.report import gene_prediction_summary
from funsuite_bgc_np.gene_prediction.step import finish_step

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gene_prediction_gate_testkit import SEQID, Genome, orf  # noqa: E402
from gene_prediction_testkit import complete_report, degraded_report, key as protein_key  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "gene_prediction" / "real" / "ssb000429_1_tool_genes.json"

PROJECTED = ProjectedFrom(protein="XP_000000001.1", organism="Synthetica relativa", taxon_id="9000002", source="ncbi", rank="same_genus", references=2)
FAMILY = PredictedGeneFamily(families=["tyr"], domain_coverage=0.97, profile="clade1", choice="replaced", site="FC001")


def source(tool: str) -> PredictedGeneSource:
    return PredictedGeneSource(tool=tool, method="funsuite-heuristic:test")


def kept(tag: int, sources: list[str], intact: int | None, curation: str | None = None, **fields: Any) -> PredictedGene:
    """A kept gene with the fields the rule reads (one segment, a protein key made from the tag)."""
    start = tag * 1000
    return PredictedGene(
        locus_tag=f"T_g{tag:05d}", start=start, end=start + 299, strand=1, segments=[{"start": start, "end": start + 299, "phase": 0}], protein_key=protein_key(f"PROTEIN{tag}"),
        sources=[source(tool) for tool in sources],
        support=None if intact == -1 else PredictedGeneSupport(predictors_agreeing=len(sources), protein_alignments_intact=intact),
        curation=curation, **fields,
    )  # type: ignore[arg-type]


def runs_of_every_role(*, host_state: str = "answered") -> list[GenePredictorRun]:
    def run(tool: str, role: str, state: str = "answered", **fields: Any) -> GenePredictorRun:
        return GenePredictorRun(tool=tool, label=tool, role=role, state=state, **fields)  # type: ignore[arg-type]

    return [
        run("geneml", "predictor", genes_called=9), run("tiberius", "predictor", genes_called=4),
        run("annevo", "predictor", "failed", reasons=[StepStatusReason(reason="out of memory", count=1)]),
        run("metaeuk", "protein_evidence"), run("miniprot", "protein_evidence"),
        run("tsebra", "consensus", genes_called=7), run("projection", "projection", genes_called=2),
        run("host_models", "host_curation", host_state, genes_called=5 if host_state == "answered" else None),
        run("starfish", "family_finder"), run("pfam", "domain_scan"),
    ]


def genes_of_every_kind() -> list[PredictedGene]:
    """Eleven kept genes, one for each way a gene is kept; the comment says what each is."""
    return [
        kept(1, ["geneml", "tiberius"], 3),  # the consensus selected it; two predictors proposed it; miniprot supports it
        kept(2, ["geneml"], 0),  # consensus; no intact alignment
        kept(3, ["tiberius"], 2, "supported_rescue"),  # the rescue adopted it: not the consensus's
        kept(4, ["host_models"], 1, "host_recovered", host_source="refseq"),  # a host model adopted where the consensus had none
        kept(5, ["tiberius", "host_models"], 2, "host_confirmed", host_source="refseq"),  # the prediction stays, the host annotation agrees
        kept(6, ["geneml"], None, "host_model_conflict", host_source="refseq"),  # the prediction outweighed a host model: the consensus's, not the host's
        kept(7, ["homology_projected"], 2, "homology_projected", projected_from=PROJECTED),  # the projection's
        kept(8, ["host_models"], None, "family_domain_choice", host_source="genbank", family=FAMILY),  # the family-domain choice chose a host model
        kept(9, ["geneml"], None, "family_domain_choice", family=FAMILY),  # the family-domain choice chose a predictor's model; its support records no count
        kept(10, ["geneml"], 0, "single_source"),  # the rescue kept a single-predictor model
        kept(11, ["homology_projected"], None, "family_domain_choice", projected_from=PROJECTED, family=FAMILY),  # the family-domain choice chose a projected model: still a projected gene
    ]


EXPECTED = {
    "geneml": ToolGenes(kept=5),  # genes 1, 2, 6, 9, 10
    "tiberius": ToolGenes(kept=3),  # genes 1, 3, 5
    "annevo": ToolGenes(),  # it failed
    "metaeuk": ToolGenes(),  # evidence for miniprot: no gene
    "miniprot": ToolGenes(supported=5),  # genes 1 (3), 3 (2), 4 (1), 5 (2), 7 (2); a gene whose support records no count is not counted
    "tsebra": ToolGenes(kept=4),  # genes 1, 2, 5, 6
    "projection": ToolGenes(kept=2),  # genes 7 and 11
    "host_models": ToolGenes(kept=2, supported=1),  # genes 4 and 8 came from a host model; gene 5 has a host model's structure
    "starfish": ToolGenes(),
    "pfam": ToolGenes(),
}


class TestTheRulePerRole:
    def test_every_role_is_counted_by_its_rule(self) -> None:
        assert count_runs(runs_of_every_role(), genes_of_every_kind(), "used") == EXPECTED

    def test_a_gene_proposed_by_several_tools_counts_for_each_of_them(self) -> None:
        counts = count_runs(runs_of_every_role(), [kept(1, ["geneml", "tiberius"], 1)], "used")
        assert (counts["geneml"].kept, counts["tiberius"].kept) == (1, 1)

    def test_a_predictor_that_answered_and_gave_no_kept_gene_has_zero_not_none(self) -> None:
        counts = count_runs(runs_of_every_role(), [kept(1, ["tiberius"], 1)], "used")
        assert counts["geneml"] == ToolGenes(kept=0)

    def test_no_kept_gene_at_all_is_zero_for_the_tools_that_count(self) -> None:
        counts = count_runs(runs_of_every_role(), [], "used")
        assert counts["geneml"].kept == 0 and counts["tsebra"].kept == 0 and counts["projection"].kept == 0
        assert counts["miniprot"].supported == 0 and counts["host_models"] == ToolGenes(kept=0, supported=0)

    def test_a_tool_that_did_not_answer_has_no_count(self) -> None:
        failed = GenePredictorRun(tool="tsebra", label="TSEBRA", role="consensus", state="failed", reasons=[StepStatusReason(reason="x", count=1)])
        not_asked = GenePredictorRun(tool="projection", label="p", role="projection", state="not_requested")
        assert tool_genes(failed, genes_of_every_kind(), "used") == ToolGenes() and tool_genes(not_asked, genes_of_every_kind(), "used") == ToolGenes()

    @pytest.mark.parametrize("status", ["placement_failed", "no_host", "no_annotation", "unavailable", "not_requested", None])
    def test_host_models_that_were_not_used_have_no_gene_to_count(self, status: str | None) -> None:
        host = GenePredictorRun(tool="host_models", label="h", role="host_curation", state="answered", genes_called=0)
        assert tool_genes(host, genes_of_every_kind(), status) == ToolGenes()

    def test_miniprot_is_not_recorded_when_no_gene_keeps_an_alignment_count(self) -> None:
        miniprot = GenePredictorRun(tool="miniprot", label="m", role="protein_evidence", state="answered")
        genes = [kept(1, ["geneml"], None), kept(2, ["geneml"], None)]
        assert tool_genes(miniprot, genes, None) == ToolGenes()  # a report written before the combination: not recorded, never 0
        assert tool_genes(miniprot, [*genes, kept(3, ["geneml"], 0)], None) == ToolGenes(supported=0)
        assert tool_genes(miniprot, [kept(1, ["geneml"], -1)], None) == ToolGenes()  # a gene with no support block at all

    def test_the_consensus_is_the_genes_none_of_the_other_ways_kept(self) -> None:
        tsebra = GenePredictorRun(tool="tsebra", label="TSEBRA", role="consensus", state="answered")
        by_curation = {
            None: 1, "host_confirmed": 1, "host_model_conflict": 1, "supported_rescue": 0, "single_source": 0, "host_recovered": 0, "host_corrected": 0, "homology_projected": 0,
            "family_domain_choice": 0,
        }
        for curation, expected in by_curation.items():
            assert tool_genes(tsebra, [kept(1, ["geneml"], 1, curation)], "used").kept == expected, curation

    def test_a_host_model_that_corrected_a_prediction_came_from_the_host(self) -> None:
        host = GenePredictorRun(tool="host_models", label="h", role="host_curation", state="answered", genes_called=3)
        assert tool_genes(host, [kept(1, ["host_models"], 2, "host_corrected", host_source="refseq")], "used") == ToolGenes(kept=1, supported=0)

    def test_the_rules_are_documented_once_in_the_module(self) -> None:
        text = Path(gpt.__file__).read_text(encoding="utf-8")
        for role in ("predictor", "consensus", "projection", "host_curation", "protein_evidence"):
            assert f"``{role}``" in text
        assert gpt.GENES_PER_TOOL_METHOD == "funsuite-heuristic:genes-per-tool" and gpt.GENES_PER_TOOL_RULE_VERSION == 1


@pytest.fixture(scope="module")
def real() -> dict[str, Any]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


class TestTheRealReport:
    """SSB000429.1's kept genes (80), counted by the rule and by the plain tallies the fixture's script made from the same report."""

    @staticmethod
    def genes(real: dict[str, Any]) -> list[PredictedGene]:
        out = []
        for item in real["genes"]:
            out.append(
                PredictedGene.model_validate(
                    {
                        "locus_tag": item["locus_tag"], "start": item["start"], "end": item["end"], "strand": item["strand"],
                        "segments": [{"start": item["start"], "end": item["end"], "phase": 0}], "protein_key": protein_key(item["locus_tag"]),
                        "sources": item["sources"], "support": item["support"], "curation": item["curation"], "host_source": item["host_source"],
                        "projected_from": item["projected_from"], "family": item["family"],
                    }
                )
            )
        return out

    @staticmethod
    def runs(real: dict[str, Any]) -> list[GenePredictorRun]:
        return [GenePredictorRun.model_validate({**run, "reasons": run["reasons"] or []}) for run in real["runs"]]

    def test_the_counts_are_the_plain_tallies(self, real: dict[str, Any]) -> None:
        genes, runs = self.genes(real), self.runs(real)
        assert len(genes) == real["tally"]["genes"] == 80
        counts = count_runs(runs, genes, real["host_status"])
        for tool in ("geneml", "tiberius", "vipsania", "helixer", "annevo"):
            assert counts[tool].kept == real["tally"]["sources"][tool]
        assert [counts[t].kept for t in ("geneml", "tiberius", "vipsania", "helixer", "annevo")] == [34, 23, 25, 37, 23]
        assert counts["tsebra"].kept == real["tally"]["curation"]["None"] == 39
        assert counts["projection"].kept == real["tally"]["projected_from"] == 16 == real["tally"]["curation"]["homology_projected"]
        assert counts["miniprot"].supported == real["tally"]["intact_miniprot_alignment"] == 55
        assert counts["metaeuk"] == counts["starfish"] == counts["pfam"] == ToolGenes()

    def test_the_host_run_failed_so_it_has_no_count(self, real: dict[str, Any]) -> None:
        assert real["host_status"] == "placement_failed"
        counts = count_runs(self.runs(real), self.genes(real), real["host_status"])
        assert counts["host_models"] == ToolGenes() and real["tally"]["host_source"] == 0

    def test_the_other_ways_a_gene_was_kept_are_not_the_consensus(self, real: dict[str, Any]) -> None:
        kinds = real["tally"]["curation"]
        assert (kinds["supported_rescue"], kinds["single_source"], kinds["family_domain_choice"]) == (17, 7, 1)
        assert 39 + 17 + 7 + 16 + 1 == 80  # the five ways partition the 80 kept genes; the tools' counts overlap, these do not


class TestStampingAndTheSummary:
    def test_stamp_runs_writes_the_counts_and_leaves_the_records_alone(self) -> None:
        runs, genes = runs_of_every_role(), genes_of_every_kind()
        stamped = stamp_runs(runs, genes, "used")
        assert {run.tool: ToolGenes(run.genes_kept, run.genes_supported) for run in stamped} == EXPECTED
        assert all(run.genes_kept is None and run.genes_supported is None for run in runs)  # the originals are untouched
        assert [run.model_dump(exclude={"genes_kept", "genes_supported"}) for run in stamped] == [run.model_dump(exclude={"genes_kept", "genes_supported"}) for run in runs]

    def test_a_stamped_report_gives_the_run_records_own_counts_and_an_older_one_derives_them(self) -> None:
        stamped = complete_report()
        assert GENES_PER_TOOL_KEY in stamped.metadata and stamped.metadata[GENES_PER_TOOL_KEY] == {"method": "funsuite-heuristic:genes-per-tool", "rule_version": 1}
        assert {run.tool: ToolGenes(run.genes_kept, run.genes_supported) for run in stamped.predictors} == dict(report_tool_genes(stamped))
        # the run record is believed where the report says it was counted
        tampered = stamped.model_copy(update={"predictors": [run.model_copy(update={"genes_kept": 99}) if run.tool == "geneml" else run for run in stamped.predictors]})
        assert report_tool_genes(tampered)["geneml"].kept == 99
        # an older report keeps nothing in its run records: the counts are derived from its kept genes
        older = degraded_report()
        assert GENES_PER_TOOL_KEY not in older.metadata and all(run.genes_kept is None for run in older.predictors)
        assert dict(report_tool_genes(older)) == {"geneml": ToolGenes(kept=1), "tiberius": ToolGenes()}

    def test_the_summary_carries_the_counts_and_derives_them_for_an_older_report(self) -> None:
        by_tool = {run.tool: run for run in gene_prediction_summary(complete_report()).predictors}
        assert (by_tool["geneml"].genes_kept, by_tool["tsebra"].genes_kept, by_tool["projection"].genes_kept) == (3, 4, 1)
        assert (by_tool["miniprot"].genes_kept, by_tool["miniprot"].genes_supported, by_tool["metaeuk"].genes_kept) == (None, 3, None)
        older = {run.tool: run for run in gene_prediction_summary(degraded_report()).predictors}
        assert (older["geneml"].genes_kept, older["tiberius"].genes_kept, older["tiberius"].state) == (1, None, "failed")
        for summary in (gene_prediction_summary(complete_report()), gene_prediction_summary(degraded_report())):
            GenePredictionSummary.model_validate(summary.model_dump(mode="json"))

    def test_a_summary_written_before_loads_with_no_count(self) -> None:
        old = {"tool": "geneml", "label": "geneML", "role": "predictor", "state": "answered", "version": "1.3.2"}
        loaded = GenePredictorSummary.model_validate(old)
        assert loaded.genes_kept is None and loaded.genes_supported is None
        run = GenePredictorRun.model_validate({"tool": "geneml", "label": "geneML", "role": "predictor", "state": "answered", "genes_called": 3})
        assert run.genes_kept is None and run.genes_supported is None

    def test_finish_step_stamps_the_report_and_the_file_on_disk(self, tmp_path: Path) -> None:
        genome = Genome(4000)
        candidate = genome.gene(100, orf(40)).candidate
        genome_file = tmp_path / "in" / f"{SEQID}.fasta"
        genome_file.parent.mkdir()
        genome_file.write_text(f">{SEQID} a synthetic record\n{genome.sequence}\n", encoding="utf-8")
        guard = check_single_sequence_input(genome_file, 1_192_580)
        outcome = finish_step(
            guard, tmp_path / "out", sample_id="S", strategy="geneml",
            members=[GenePredictionMember(tool="geneml", label="geneML", role="predictor", installed=True, run=True)],
            runs=[GenePredictorRun(tool="geneml", label="geneML", role="predictor", state="answered", required=True, genes_called=1)],
            candidates=[candidate], labels={"geneml": "geneML"},
        )
        (geneml,) = outcome.report.predictors
        assert (geneml.genes_called, geneml.genes_kept, geneml.genes_supported) == (1, 1, None)
        assert outcome.report.metadata[GENES_PER_TOOL_KEY] == {"method": "funsuite-heuristic:genes-per-tool", "rule_version": 1}
        on_disk = GenePredictionReport.model_validate_json(outcome.files["report"].read_text(encoding="utf-8"))
        assert on_disk == outcome.report and on_disk.predictors[0].genes_kept == 1
        assert gene_prediction_summary(on_disk).predictors[0].genes_kept == 1
        assert TOOL_DEFAULTS["gene_prediction"]["policy_version"] == on_disk.policy_version


# --------------------------------------------------------------------------- mutants a test must catch


def mutant(monkeypatch: pytest.MonkeyPatch, old: str, new: str) -> ModuleType:
    """:mod:`gpt` with ``old`` replaced by ``new`` in its source (once), loaded as a module of its own."""
    source = Path(gpt.__file__).read_text(encoding="utf-8")
    assert source.count(old) == 1, f"the mutant's text is not in genes_per_tool.py once: {old!r}"
    name = "funsuite_bgc_np.gene_prediction._genes_per_tool_mutant"
    module = ModuleType(name)
    module.__package__ = "funsuite_bgc_np.gene_prediction"
    module.__file__ = gpt.__file__
    monkeypatch.setitem(sys.modules, name, module)
    exec(compile(source.replace(old, new), gpt.__file__, "exec"), module.__dict__)
    return module


def observed(module: ModuleType) -> dict[str, tuple[int | None, int | None]]:
    counts = module.count_runs(runs_of_every_role(), genes_of_every_kind(), "used")
    extra = module.count_runs(runs_of_every_role(host_state="failed"), genes_of_every_kind(), "placement_failed")
    unused = module.tool_genes(GenePredictorRun(tool="host_models", label="h", role="host_curation", state="answered", genes_called=0), genes_of_every_kind(), "placement_failed")
    older = module.tool_genes(GenePredictorRun(tool="miniprot", label="m", role="protein_evidence", state="answered"), [kept(1, ["geneml"], None)], None)
    zero = module.tool_genes(GenePredictorRun(tool="miniprot", label="m", role="protein_evidence", state="answered"), [kept(1, ["geneml"], 0)], None)
    return {
        **{tool: (c.kept, c.supported) for tool, c in counts.items()},
        "host_failed": (extra["host_models"].kept, extra["host_models"].supported),
        "host_unused": (unused.kept, unused.supported),
        "miniprot_old": (older.kept, older.supported),
        "miniprot_zero": (zero.kept, zero.supported),
    }


MUTANTS = {
    "a predictor counts every gene": ("kept=sum(1 for gene in genes if any(source.tool == run.tool for source in gene.sources))", "kept=len(genes)"),
    "a predictor counts only the gene's first source": ("kept=sum(1 for gene in genes if any(source.tool == run.tool for source in gene.sources))", "kept=sum(1 for gene in genes if gene.sources and gene.sources[0].tool == run.tool)"),
    "the consensus counts the rescue": ('CONSENSUS_CURATIONS: tuple[str | None, ...] = (None, "host_confirmed", "host_model_conflict")', 'CONSENSUS_CURATIONS: tuple[str | None, ...] = (None, "host_confirmed", "host_model_conflict", "supported_rescue", "single_source")'),
    "the consensus loses a prediction a host model agrees with": ('(None, "host_confirmed", "host_model_conflict")', '(None, "host_model_conflict")'),
    "the consensus counts the family-domain choice": ('(None, "host_confirmed", "host_model_conflict")', '(None, "host_confirmed", "host_model_conflict", "family_domain_choice")'),
    "the projection counts by curation alone": ("    return gene.curation == PROJECTION_CURATION or gene.projected_from is not None", "    return gene.curation == PROJECTION_CURATION"),
    "a host-confirmed prediction came from the host": ('HOST_MODEL_CURATIONS: tuple[str, ...] = ("host_recovered", "host_corrected")', 'HOST_MODEL_CURATIONS: tuple[str, ...] = ("host_recovered", "host_corrected", "host_confirmed")'),
    "a family-domain choice of a host model is not the host's": (' or (gene.curation == FAMILY_CHOICE_CURATION and gene.host_source is not None)', ""),
    "an outweighed host model's conflict is the host's": ('HOST_MODEL_CURATIONS: tuple[str, ...] = ("host_recovered", "host_corrected")', 'HOST_MODEL_CURATIONS: tuple[str, ...] = ("host_recovered", "host_corrected", "host_model_conflict")'),
    "the host supports nothing": ("supported=sum(1 for gene in genes if gene.curation == HOST_AGREES_CURATION),", "supported=0,"),
    "a host that was not used still counts": ("        if host_status != HOST_USED:\n            return NOTHING\n", ""),
    "miniprot counts a gene with any alignment record": ("    return sum(1 for intact in recorded if intact > 0)", "    return len(recorded)"),
    "miniprot counts a gene without an alignment count as supported": (
        "    recorded = [gene.support.protein_alignments_intact for gene in genes if gene.support is not None and gene.support.protein_alignments_intact is not None]",
        "    recorded = [gene.support.protein_alignments_intact or 1 for gene in genes if gene.support is not None]",
    ),
    "an unrecorded alignment count is zero": ("    if genes and not recorded:\n        return None\n", ""),
    "a tool that failed has a count": ('    if run.state != "answered":\n        return NOTHING\n', ""),
    "MetaEuk counts as miniprot": ('run.role == "protein_evidence" and run.tool == MINIPROT_TOOL', 'run.role == "protein_evidence"'),
}


class TestMutants:
    def test_the_scenarios_pin_the_package(self) -> None:
        assert observed(gpt) == {
            "geneml": (5, None), "tiberius": (3, None), "annevo": (None, None), "metaeuk": (None, None), "miniprot": (None, 5), "tsebra": (4, None), "projection": (2, None),
            "host_models": (2, 1), "starfish": (None, None), "pfam": (None, None), "host_failed": (None, None), "host_unused": (None, None), "miniprot_old": (None, None), "miniprot_zero": (None, 0),
        }

    @pytest.mark.parametrize("name", sorted(MUTANTS))
    def test_a_mutant_of_the_rule_is_caught_by_the_scenarios(self, name: str, monkeypatch: pytest.MonkeyPatch) -> None:
        old, new = MUTANTS[name]
        module = mutant(monkeypatch, old, new)
        try:
            survived = observed(module) == observed(gpt)
        except Exception:  # the contract's own models refused what the mutant built: also a catch
            survived = False
        assert survived is False, f"the mutant {name!r} survived"
