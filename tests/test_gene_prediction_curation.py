"""Step 0 · Gene Prediction: the host-model curation of the consensus (T565, T561 N2, ``docs/gene_prediction.md`` section 5a).

The unit tier tests FunSuite's rules without a tool: :mod:`funsuite_bgc_np.gene_prediction.curation` on models placed by hand (the curation reads coordinates, strands and intron
chains only), the choice of the host models that take part on a seeded random genome, the rescue's treatment of the models the curation decided, and ``run_combined_strategy`` and
``finish_step`` with the tools replaced by stand-ins that return models the test built, with the sequence the final gate judges them on.
"""

from __future__ import annotations

import csv
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from funsuite_bgc_np.consolidation.models import GenePredictionReport, HostModelsRecord
from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.gene_prediction import curation as cu, rescue as rs, strategies as st
from funsuite_bgc_np.gene_prediction.candidates import CandidateSegment, GeneCandidate
from funsuite_bgc_np.gene_prediction.gate import GateModel
from funsuite_bgc_np.gene_prediction.host_models import CATEGORY_HOST_DEFECT, HOST_TOOL, LiftedModel
from funsuite_bgc_np.gene_prediction.host_step import HostModelsResult, host_member
from funsuite_bgc_np.gene_prediction.outputs import inference_value, gff3_lines
from funsuite_bgc_np.gene_prediction.runner import PredictorResult
from funsuite_bgc_np.gene_prediction.step import finish_step

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gene_prediction_gate_testkit import Genome, intron, orf  # noqa: E402
from test_gene_prediction_combiners import Recorder, limit, ok_run  # noqa: E402
from test_host_models_ncbi import (  # noqa: E402
    CONTIG, CONTIG_ONLY_ROW, FIXTURES as NCBI_FIXTURES, HOST, PLACED_END, PLACED_START, RECORDED_PAF, FakeNcbi, guard_of, run as run_host_step, stand_in_programs, starbase_genbank,
)
from test_host_models_ncbi import recorded_taxonomy, recorded_taxonomy_dir  # noqa: E402, F401 - fixtures: T587's host check resolves the species of the recorded host

PARAMS = cu.CurationParameters.from_defaults()
RESCUE = rs.RescueParameters.from_defaults()
ORDER = ("geneml", "tiberius", "vipsania", "helixer", "annevo")


# ---------------------------------------------------------------------------------------------
# Models placed by hand
# ---------------------------------------------------------------------------------------------


def contender(tool: str, segments, strand: int = 1, cid: str | None = None, attributes=None, order: int | None = None) -> rs.Contender:
    parts = tuple(CandidateSegment(a, b, 0) for a, b in sorted(segments))
    candidate = GeneCandidate(
        tool=tool, method=f"upstream:{tool}@1" if tool != HOST_TOOL else "funsuite-heuristic:host-model-lift", candidate_id=cid or f"{tool}-{parts[0].start}",
        gene_id=f"{tool}-{parts[0].start}", seqid="S", start=parts[0].start, end=parts[-1].end, strand=strand, segments=parts, attributes=dict(attributes or {}),
    )  # fmt: skip
    model = GateModel(candidate=candidate, protein="M", protein_key="0" * 64, codon_start=1, partial_5=False, partial_3=False, flags=(), rank=0)
    return rs.contender_of(model, order if order is not None else (ORDER.index(tool) if tool in ORDER else 100))


def host(segments, source: str = "refseq", strand: int = 1, cid: str | None = None, locus_tag: str | None = None, protein_id: str | None = None) -> cu.HostModel:
    attributes = {"host_source": source, "host_accession": "NW_000001.1", "host_start": "5100", "host_end": "5400", "locus_tag": locus_tag or "", "protein_id": protein_id or ""}
    return cu.HostModel(contender(HOST_TOOL, segments, strand, cid, attributes, cu.HOST_CONTENDER_ORDER), source)


def fp(segments, strand: int = 1) -> rs.Footprint:
    return rs.make_footprint(segments, strand, 0)


#: A prediction of one exon, a host model of two exons (a 81-nt intron between them) over the same bases, and alignments with each of the two intron chains.
ONE_EXON = [(100, 399)]
TWO_EXONS = [(100, 189), (271, 399)]
THREE_EXONS = [(100, 150), (200, 250), (300, 399)]


def alignments_of(*chains: tuple[list, int]) -> list[rs.Footprint]:
    return [fp(segments) for segments, count in chains for _ in range(count)]


class TestTheProteinEvidenceOnAnIntronChain:
    def test_an_alignment_matches_a_model_with_exactly_its_introns(self):
        model = fp(TWO_EXONS)
        assert cu.chain_matches(fp(TWO_EXONS), model, PARAMS)
        assert not cu.chain_matches(fp(ONE_EXON), model, PARAMS)  # an intron the model has
        assert not cu.chain_matches(fp(THREE_EXONS), model, PARAMS)  # an intron it has not
        assert not cu.chain_matches(fp([(100, 189), (281, 399)]), model, PARAMS)  # another intron boundary
        assert not cu.chain_matches(fp(TWO_EXONS, -1), model, PARAMS)  # the other strand

    def test_a_chain_with_the_model_s_introns_but_in_another_frame_or_elsewhere_is_no_match(self):
        model = fp(TWO_EXONS)
        assert not cu.chain_matches(fp([(1100, 1189), (1271, 1399)]), model, PARAMS)  # no shared base
        assert not cu.chain_matches(fp([(101, 189), (271, 399)]), model, PARAMS)  # the first exon one base shorter: its frame shifts

    def test_an_alignment_that_has_both_chains_counts_for_neither(self):
        # two models that differ only at their ends have the same (empty) intron chain: no alignment can tell them apart
        host_fp, prediction_fp = fp([(100, 399)]), fp([(100, 300)])
        assert cu.pair_counts(host_fp, prediction_fp, [fp([(100, 399)])] * 3, PARAMS) == (0, 0)

    def test_each_alignment_counts_once_for_the_model_whose_chain_it_has(self):
        alignments = alignments_of((ONE_EXON, 4), (TWO_EXONS, 1), (THREE_EXONS, 2))
        assert cu.pair_counts(fp(TWO_EXONS), fp(ONE_EXON), alignments, PARAMS) == (1, 4)
        assert cu.pair_counts(fp(TWO_EXONS), fp(THREE_EXONS), alignments, PARAMS) == (1, 2)

    def test_the_structure_of_a_model_is_its_parts_strand_and_frame(self):
        assert cu.same_structure(fp(TWO_EXONS), fp(TWO_EXONS))
        assert not cu.same_structure(fp(TWO_EXONS), fp(TWO_EXONS, -1))
        assert not cu.same_structure(fp(ONE_EXON), rs.make_footprint(ONE_EXON, 1, 1))  # the same bases read in another frame
        assert cu.structure_text(fp(TWO_EXONS)) == "100-189,271-399"


class TestTheNumbers:
    def test_every_value_lives_in_the_defaults_and_the_policy_version_moved(self):
        values = TOOL_DEFAULTS["gene_prediction"]["curation"]
        assert set(values) == {"source_order", "chain_match_min_overlap", "prediction_favoured_min_excess"}
        assert values["source_order"] == ["refseq", "genbank", "user_supplied"]  # T561 N2 item 4
        assert cu.CurationParameters.from_defaults().as_record() == values
        major, minor, _patch = (int(part) for part in TOOL_DEFAULTS["gene_prediction"]["policy_version"].split("."))
        assert (major, minor) >= (1, 13)


# ---------------------------------------------------------------------------------------------
# The host models that take part
# ---------------------------------------------------------------------------------------------


class TestTheHostModelsThatTakePart:
    def world(self):
        genome = Genome(5000, seed=21)
        genome.gene(200, orf(100, seed=3), tool="refseq", gene_id="r1")  # to place the bases; the candidates below are rebuilt per source
        return genome

    def candidate(self, genome: Genome, start: int, source: str, gene_id: str, cid: str, seed: int = 3, strand: int = 1):
        placed = genome.gene(start, orf(100, seed=seed), strand=strand, tool=HOST_TOOL, gene_id=gene_id, candidate_id=cid)
        return replace(placed.candidate, attributes={"host_source": source, "host_accession": "NW_000001.1"})

    def test_a_refseq_model_outranks_a_genbank_model_that_overlaps_it(self):
        genome = Genome(5000, seed=21)
        refseq = self.candidate(genome, 300, "refseq", "gR", "rna-R1")
        genbank = replace(refseq, candidate_id="genbank-1", gene_id="gG", attributes={"host_source": "genbank"})
        other = self.candidate(genome, 2000, "genbank", "gO", "genbank-2", seed=9)  # a GenBank model where RefSeq has none: it takes part
        selection = cu.select_host_models([genbank, other, refseq], genome.sequence, PARAMS)
        assert [(item.source, item.candidate.candidate_id) for item in selection.models] == [("refseq", "rna-R1"), ("genbank", "genbank-2")]
        assert [(item.candidate_id, item.source, item.reason) for item in selection.not_used] == [("genbank-1", "genbank", cu.NOT_USED_OUTRANKED)]
        assert "refseq outranks genbank" in selection.not_used[0].detail

    def test_a_user_supplied_model_is_the_last_to_count(self):
        genome = Genome(5000, seed=21)
        refseq = self.candidate(genome, 300, "refseq", "gR", "rna-R1")
        user = replace(refseq, candidate_id="mine", gene_id="gU", attributes={"host_source": "user_supplied"})
        selection = cu.select_host_models([user, refseq], genome.sequence, PARAMS)
        assert [item.source for item in selection.models] == ["refseq"] and selection.not_used[0].candidate_id == "mine"

    def test_one_transcript_of_a_gene_takes_part_in_the_annotations_own_order(self):
        genome = Genome(5000, seed=21)
        first = self.candidate(genome, 300, "refseq", "gene1", "rna-1")
        second = replace(first, candidate_id="rna-2")  # another transcript of the same gene
        selection = cu.select_host_models([first, second], genome.sequence, PARAMS)
        assert [item.candidate.candidate_id for item in selection.models] == ["rna-1"]
        assert [(item.candidate_id, item.reason) for item in selection.not_used] == [("rna-2", "non_representative_transcript")]

    def test_a_model_that_is_not_intact_on_the_input_takes_no_part(self):
        genome = Genome(5000, seed=21)
        good = self.candidate(genome, 300, "refseq", "gR", "rna-R1")
        broken = replace(self.candidate(genome, 2000, "refseq", "gB", "rna-B", seed=9), segments=(CandidateSegment(2000, 2001, 0),), end=2001)
        selection = cu.select_host_models([good, broken], genome.sequence, PARAMS)
        assert [item.candidate.candidate_id for item in selection.models] == ["rna-R1"] and selection.not_used[0].candidate_id == "rna-B"


# ---------------------------------------------------------------------------------------------
# The rules
# ---------------------------------------------------------------------------------------------


class TestRetrievalAndConfirmation:
    def test_an_intact_host_model_where_the_consensus_has_none_is_adopted(self):
        far = contender("geneml", [(5000, 5299)])
        h = host(ONE_EXON, locus_tag="AO_1", protein_id="XP_1")
        outcome = cu.curate([far], [h], [], PARAMS)
        assert [a.kind for a in outcome.actions] == ["host_recovered"] and outcome.actions[0].kept is h.contender
        assert outcome.consensus == (far,) and outcome.replaced == ()
        assert [(p.contender.key, p.stage, p.kind) for p in outcome.protected] == [(h.key, rs.STAGE_CURATION, rs.KIND_HOST_RECOVERED)]
        assert "AO_1/XP_1" in outcome.actions[0].reason and "refseq" in outcome.actions[0].reason

    def test_a_host_model_on_the_other_strand_is_a_different_locus(self):
        minus = contender("geneml", ONE_EXON, -1)
        outcome = cu.curate([minus], [host(ONE_EXON)], [], PARAMS)
        assert [a.kind for a in outcome.actions] == ["host_recovered"] and outcome.consensus == (minus,)

    def test_a_host_model_inside_an_intron_of_a_prediction_is_a_different_locus(self):
        spliced = contender("geneml", TWO_EXONS)
        outcome = cu.curate([spliced], [host([(200, 260)])], [], PARAMS)
        assert [a.kind for a in outcome.actions] == ["host_recovered"]

    def test_a_host_model_with_the_very_structure_of_a_prediction_confirms_it(self):
        twin = contender("geneml", TWO_EXONS)
        outcome = cu.curate([twin], [host(TWO_EXONS)], alignments_of((ONE_EXON, 5)), PARAMS)
        action = outcome.actions[0]
        assert action.kind == "host_confirmed" and action.kept is twin and action.predictions == (twin,)
        assert [(p.contender.key, p.stage, p.kind) for p in outcome.protected] == [(twin.key, rs.STAGE_CONSENSUS, rs.KIND_CONSENSUS)]
        assert outcome.consensus == () and outcome.replaced == ()  # the prediction is protected, not replaced; no evidence is looked at

    def test_the_same_bases_in_another_frame_are_no_confirmation(self):
        prediction = contender("geneml", [(100, 399)])
        other_frame = cu.HostModel(rs.contender_of(replace(host([(101, 400)]).contender.model), 200), "refseq")
        assert cu.curate([prediction], [other_frame], [], PARAMS).actions[0].kind == "host_corrected"


class TestCorrection:
    def test_a_differently_structured_host_model_replaces_the_prediction_when_no_evidence_favours_it(self):
        prediction = contender("geneml", ONE_EXON)
        h = host(TWO_EXONS)
        outcome = cu.curate([prediction], [h], [], PARAMS)
        action = outcome.actions[0]
        assert action.kind == "host_corrected" and action.predictions == (prediction,) and (action.host_alignments, action.prediction_alignments) == (0, 0)
        assert [(r.contender.key, r.winner.key) for r in outcome.replaced] == [(prediction.key, h.key)]
        assert outcome.consensus == () and [p.contender.key for p in outcome.protected] == [h.key]
        assert "replaces it" in action.reason

    def test_evidence_for_the_host_model_s_introns_is_no_reason_to_keep_the_prediction(self):
        outcome = cu.curate([contender("geneml", ONE_EXON)], [host(TWO_EXONS)], alignments_of((TWO_EXONS, 3), (ONE_EXON, 1)), PARAMS)
        action = outcome.actions[0]
        assert action.kind == "host_corrected" and (action.host_alignments, action.prediction_alignments) == (3, 1)

    def test_a_tie_of_the_evidence_goes_to_the_host_model(self):
        outcome = cu.curate([contender("geneml", ONE_EXON)], [host(TWO_EXONS)], alignments_of((TWO_EXONS, 2), (ONE_EXON, 2)), PARAMS)
        assert outcome.actions[0].kind == "host_corrected"

    def test_one_more_alignment_on_the_prediction_s_chain_is_enough(self):
        # "more intact alignments match the prediction's intron chain than match the host model's": strictly more, by the number of prediction_favoured_min_excess (1)
        outcome = cu.curate([contender("geneml", ONE_EXON)], [host(TWO_EXONS)], alignments_of((ONE_EXON, 2), (TWO_EXONS, 1)), PARAMS)
        assert outcome.actions[0].kind == "host_model_conflict" and (outcome.actions[0].host_alignments, outcome.actions[0].prediction_alignments) == (1, 2)
        stricter = replace(PARAMS, prediction_favoured_min_excess=2)
        assert cu.curate([contender("geneml", ONE_EXON)], [host(TWO_EXONS)], alignments_of((ONE_EXON, 2), (TWO_EXONS, 1)), stricter).actions[0].kind == "host_corrected"

    def test_more_alignments_on_the_prediction_s_chain_keep_it_and_flag_a_conflict(self):
        prediction = contender("geneml", ONE_EXON)
        h = host(TWO_EXONS, locus_tag="AO_9")
        outcome = cu.curate([prediction], [h], alignments_of((ONE_EXON, 3), (TWO_EXONS, 1)), PARAMS)
        action = outcome.actions[0]
        assert action.kind == "host_model_conflict" and action.kept is prediction and (action.host_alignments, action.prediction_alignments) == (1, 3)
        assert outcome.replaced == () and [(p.contender.key, p.stage) for p in outcome.protected] == [(prediction.key, rs.STAGE_CONSENSUS)]
        assert "may be wrong" in action.reason and "AO_9" in action.reason

    def test_agreement_between_predictors_does_not_count_against_a_host_model(self):
        # three predictors propose the same one-exon model; no alignment: the host model still replaces it (they share their training data)
        pool = [contender(tool, ONE_EXON) for tool in ("geneml", "tiberius", "helixer")]
        outcome = cu.curate(pool[:1], [host(TWO_EXONS)], [], PARAMS)
        assert outcome.actions[0].kind == "host_corrected"

    def test_a_host_model_replaces_several_predictions_only_when_it_is_favoured_against_each(self):
        left, right = contender("geneml", [(100, 199)]), contender("tiberius", [(250, 399)])
        h = host(TWO_EXONS)  # overlaps both single-exon predictions
        replaced = cu.curate([left, right], [h], [], PARAMS)
        assert [a.kind for a in replaced.actions] == ["host_corrected"] and {r.contender.key for r in replaced.replaced} == {left.key, right.key}
        assert replaced.actions[0].predictions == (left, right)
        # the evidence favours one of them (single-exon alignments on its own chain): the host replaces neither
        evidence = [fp([(250, 399)])] * 2
        kept = cu.curate([left, right], [h], evidence, PARAMS)
        assert [a.kind for a in kept.actions] == ["host_model_conflict"] and kept.replaced == ()
        assert [p.contender.key for p in kept.protected] == [right.key] and kept.consensus == (left,)

    def test_a_host_model_cannot_replace_a_prediction_another_host_model_s_conflict_keeps(self):
        prediction = contender("geneml", ONE_EXON)
        first, second = host([(100, 189), (271, 399)], cid="h1"), host([(100, 150), (200, 399)], cid="h2")  # two hosts over one prediction
        outcome = cu.curate([prediction], [first, second], alignments_of((ONE_EXON, 3), (TWO_EXONS, 0), ([(100, 150), (200, 399)], 3)), PARAMS)
        # first: 3 alignments on the prediction's chain against 0 on its own: conflict; second: 3 against 3, it would replace, but the prediction is kept against the first
        kinds = {a.host.key: a.kind for a in outcome.actions}
        assert kinds == {first.key: "host_model_conflict", second.key: "host_model_conflict"} and outcome.replaced == ()
        assert "kept against another host model" in next(a.reason for a in outcome.actions if a.host.key == second.key)

    def test_the_models_the_curation_decided_are_not_in_what_is_left_to_the_rescue(self):
        a, b, c = contender("geneml", ONE_EXON), contender("geneml", [(2000, 2299)]), contender("tiberius", [(4000, 4299)])
        outcome = cu.curate([a, b, c], [host(TWO_EXONS)], [], PARAMS)
        assert outcome.consensus == (b, c) and outcome.count_by_kind() == {"host_corrected": 1}


# ---------------------------------------------------------------------------------------------
# The host models that fail the gate
# ---------------------------------------------------------------------------------------------


def lifted(category: str, *, rule: str | None = "no_start_codon", start: int = 100, end: int = 399, source: str = "refseq") -> LiftedModel:
    placed = contender(HOST_TOOL, [(start, end)], attributes={"host_source": source, "locus_tag": "AO_7", "protein_id": "XP_7", "host_accession": "NW_000001.1", "host_start": "10", "host_end": "309"})
    verdict = SimpleNamespace()
    return LiftedModel(
        transcript=SimpleNamespace(), lift=None, host_verdict=verdict, input_verdict=None, candidate=placed.model.candidate, category=category, rule=rule, value="CTG", reason="the first codon is CTG"
    )  # type: ignore[arg-type]


class TestHostErrors:
    def test_only_a_failure_on_the_host_sequence_itself_is_a_host_error(self):
        models = [lifted(CATEGORY_HOST_DEFECT), lifted("lift_indel", rule="internal_stop"), lifted("lift_clipped", rule="no_stop_codon"), lifted("intact", rule=None)]
        assert [m.category for m in cu.host_defects(models)] == [CATEGORY_HOST_DEFECT]

    def test_a_model_with_no_place_on_the_input_is_left_out(self):
        gone = replace(lifted(CATEGORY_HOST_DEFECT), candidate=None)
        assert cu.host_defects([gone]) == ()

    def test_the_record_names_the_model_in_the_host_annotation_and_the_gate_s_rule(self):
        seed = st._seed_of_defect(lifted(CATEGORY_HOST_DEFECT), [])
        assert seed.kind == "host_model_defect" and seed.key is None and (seed.start, seed.end, seed.strand) == (100, 399, 1) and seed.host_source == "refseq"
        assert seed.details["rule"] == "no_start_codon" and seed.details["host_locus_tag"] == "AO_7" and seed.details["host_protein_id"] == "XP_7"
        assert seed.details["host_accession"] == "NW_000001.1" and (seed.details["host_start"], seed.details["host_end"]) == (10, 309)
        assert "No kept model lies at this locus" in seed.reason and "never adopted" in seed.reason

    def test_the_record_names_the_prediction_that_stays_at_its_locus(self):
        stays = contender("geneml", [(150, 399)])
        seed = st._seed_of_defect(lifted(CATEGORY_HOST_DEFECT), [stays])
        assert seed.key == stays.key and "geneml geneml-150" in seed.reason


# ---------------------------------------------------------------------------------------------
# The rescue after the curation
# ---------------------------------------------------------------------------------------------


class TestTheRescueRespectsTheCuration:
    def test_a_curated_host_model_is_not_displaced_by_a_better_supported_pool_model(self):
        # the pool has the one-exon model from three predictors (it would outrank anything); the host model's conflict-free correction stands
        pool = [contender(tool, ONE_EXON) for tool in ("geneml", "tiberius", "helixer")]
        h = host(TWO_EXONS)
        curated = cu.curate([pool[0]], [h], [], PARAMS)
        outcome = rs.combine(pool, list(curated.consensus), [], [], RESCUE, protected=curated.protected, replaced=curated.replaced)
        assert [(item.assessment.key, item.stage, item.kind) for item in outcome.kept] == [(h.key, rs.STAGE_CURATION, rs.KIND_HOST_CORRECTED)]
        stages = {item.lost.assessment.key: (item.stage, item.lost.identical) for item in outcome.lost}
        assert stages[pool[0].key][0] == rs.STAGE_CURATION  # the replaced consensus model
        assert stages[pool[1].key][0] == rs.STAGE_RESCUE and "host-curated model" in next(i.lost.reason for i in outcome.lost if i.lost.assessment.key == pool[1].key)
        assert outcome.kept_by_stage() == {"consensus": 0, "rescue": 0, "curation": 1}

    def test_a_prediction_kept_against_a_host_model_is_not_displaced_either(self):
        pool = [contender("geneml", [(100, 300)]), contender("tiberius", ONE_EXON), contender("helixer", ONE_EXON)]
        h = host(TWO_EXONS)
        evidence = alignments_of(([(100, 300)], 3))
        curated = cu.curate([pool[0]], [h], evidence, PARAMS)
        assert curated.actions[0].kind == "host_model_conflict"
        outcome = rs.combine(pool, list(curated.consensus), evidence, [], RESCUE, protected=curated.protected, replaced=curated.replaced)
        assert [item.assessment.key for item in outcome.kept] == [pool[0].key]

    def test_a_run_without_curation_is_the_rescue_of_t559(self):
        pool = [contender("geneml", [(100, 399)]), contender("helixer", [(1000, 1299)])]
        plain = rs.combine(pool, pool[:1], [], [], RESCUE)
        same = rs.combine(pool, pool[:1], [], [], RESCUE, protected=(), replaced=())
        assert plain == same and plain.kept_by_stage() == {"consensus": 1, "rescue": 1}

    def test_a_protected_model_is_assessed_like_any_other(self):
        pool = [contender("geneml", [(100, 399)]), contender("tiberius", [(100, 399)])]
        h = host([(100, 189), (271, 399)])
        curated = cu.curate(pool[:1], [h], [], PARAMS)
        outcome = rs.combine(pool, list(curated.consensus), [], [], RESCUE, protected=curated.protected, replaced=curated.replaced)
        a = outcome.assessments[h.key]
        assert a.agreeing_tools == ("geneml", "tiberius") and a.identical_tools == () and a.protein_alignments == 0  # two predictors agree on its coding bases; none has its structure


# ---------------------------------------------------------------------------------------------
# What the files and the report say
# ---------------------------------------------------------------------------------------------


class TestTheGff3AndTheInference:
    def model_of(self, c: rs.Contender):
        return c.model

    def test_a_host_model_is_not_an_ab_initio_prediction(self):
        lifted_model = host(ONE_EXON).contender.model
        assert inference_value(lifted_model, {}) == "similar to DNA sequence:RefSeq:NW_000001.1"  # a RefSeq accession is named so
        genbank_model = contender(HOST_TOOL, ONE_EXON, attributes={"host_source": "genbank", "host_accession": "JAKIKJ010000022.1"}).model
        assert inference_value(genbank_model, {}) == "similar to DNA sequence:INSD:JAKIKJ010000022.1"
        file_model = contender(HOST_TOOL, ONE_EXON, attributes={"host_source": "user_supplied"}).model
        assert inference_value(file_model, {}) == "non-experimental evidence, no additional details recorded"
        assert inference_value(contender("geneml", ONE_EXON).model, {"geneml": "geneML"}).startswith("ab initio prediction:geneML:")

    def test_curation_and_host_source_are_attributes_of_every_line_of_a_curated_model(self):
        model = contender("geneml", ONE_EXON).model
        lines = gff3_lines("S_g00010", model, "S", labels={}, notes={"curation": "host_confirmed", "host_source": "refseq"})
        assert len(lines) == 3 and all("locus_tag=S_g00010;" in line or line.endswith("locus_tag=S_g00010") or "locus_tag=S_g00010" in line for line in lines)
        assert all("curation=host_confirmed" in line and "host_source=refseq" in line for line in lines)
        assert not any("curation=" in line for line in gff3_lines("S_g00010", model, "S", labels={}))


# ---------------------------------------------------------------------------------------------
# The strategy and the step: the real sequence, the stand-in tools
# ---------------------------------------------------------------------------------------------


class Scene:
    """One genome that holds a prediction (geneML, a single exon of 100 codons that contains an in-frame 'intron' text), the host's spliced version of it, a gene the host
    has and no predictor found, and a second host model with an error in the host annotation."""

    def __init__(self) -> None:
        self.genome = Genome(9000, seed=17)
        text = None
        for seed in range(1, 400):
            body = intron(21, seed=seed)  # a 21-nt intron with GT..AG: in frame in the unspliced reading, and free of stop codons there
            first = orf(49, seed=seed)[:-3]  # ATG + 49 codons: 150 nt, no stop
            second = orf(39, seed=seed + 1, start="")  # 39 codons + TAA: 120 nt
            unspliced = first + body + second
            if all(unspliced[i : i + 3] not in ("TAA", "TAG", "TGA") for i in range(0, len(unspliced) - 3, 3)):
                text = (first, body, second)
                break
        assert text is not None
        first, body, second = text
        self.start = 500
        self.genome.put(self.start, first + body + second)
        a_end = self.start + len(first) - 1
        b_start = a_end + len(body) + 1
        b_end = b_start + len(second) - 1
        self.prediction = self.candidate("geneml", [(self.start, b_end)], "pred-1")
        self.host_spliced = self.candidate(HOST_TOOL, [(self.start, a_end), (b_start, b_end)], "rna-1", host=True)
        self.span = (self.start, b_end, (self.start, a_end), (b_start, b_end))
        # a gene only the host annotation has
        placed = self.genome.gene(3000, orf(100, seed=9), tool=HOST_TOOL, gene_id="hostonly", candidate_id="rna-2")
        self.host_only = replace(placed.candidate, attributes=self.attributes("AO_2"))
        # a host model that is not intact on the host (no start codon): a host annotation error, on the input as well
        bad = self.genome.gene(6000, "CTG" + orf(60, seed=5)[3:], tool=HOST_TOOL, gene_id="bad", candidate_id="rna-3")
        self.host_defect = replace(bad.candidate, attributes=self.attributes("AO_3"))

    def attributes(self, tag: str) -> dict[str, str]:
        return {"host_source": "refseq", "host_accession": "NW_000001.1", "host_start": "1000", "host_end": "1600", "locus_tag": tag, "protein_id": f"XP_{tag}"}

    def candidate(self, tool: str, segments, cid: str, host: bool = False) -> GeneCandidate:
        parts = tuple(CandidateSegment(a, b, None) for a, b in segments)
        # phases from the lengths (the first part is in frame)
        out, consumed = [], 0
        for a, b in segments:
            out.append(CandidateSegment(a, b, (3 - consumed % 3) % 3))
            consumed += b - a + 1
        return GeneCandidate(
            tool=tool, method="funsuite-heuristic:host-model-lift" if host else f"upstream:{tool}@1", candidate_id=cid, gene_id=cid, seqid="SSB000001.1", start=parts[0].start, end=parts[-1].end,
            strand=1, segments=tuple(out), attributes=self.attributes("AO_1") if host else {},
        )  # fmt: skip


def stub_tools(monkeypatch, geneml_candidates, selected):
    """The tools of ``run_combined_strategy`` replaced by stand-ins: geneML proposes ``geneml_candidates``, the other predictors nothing, MetaEuk and miniprot answer with nothing and TSEBRA selects
    the geneML candidates whose id is in ``selected``. Returns the class that stands for miniprot's result (a test gives it alignments)."""
    from funsuite_bgc_np.gene_prediction import annevo as annevo_module
    from funsuite_bgc_np.gene_prediction import combine_tsebra as tse

    def runner(tool):
        def run(guard, output_dir, *, cpus, limit, required):
            candidates = tuple(geneml_candidates) if tool == "geneml" else ()
            return PredictorResult(run=ok_run(tool, tool, genes_called=len(candidates)), candidates=candidates, transcripts=len(candidates), genes=len(candidates))

        return run

    for tool in st.PREDICTOR_RUNNERS:
        monkeypatch.setitem(st.PREDICTOR_RUNNERS, tool, runner(tool))
    monkeypatch.setattr(annevo_module, "annevo_opted_out", lambda: False)
    monkeypatch.setattr(st, "annevo_opted_out", lambda: False)

    class Metaeuk:
        answered = True
        reason = ""
        run = ok_run("metaeuk", "MetaEuk", "protein_evidence", parameters={"calls": 0, "predictions": 0, "preselected_orthodb_proteins": 0})
        files = {}

    class Miniprot:
        answered = True
        reason = ""
        run = ok_run("miniprot", "miniprot", "protein_evidence", parameters={"alignments": 0, "alignments_by_class": {"intact": 0}, "lesions": {"calls": []}})
        alignments: tuple = ()
        classes: dict = {}
        candidates = ()
        lesion_alignments = ()
        files = {}

    monkeypatch.setattr(st, "run_metaeuk_search", lambda *a, **k: Metaeuk)
    monkeypatch.setattr(st, "run_miniprot", lambda *a, **k: Miniprot)

    def fake_tsebra(models_by_tool, hints, **k):
        chosen = tuple(tse.SelectedTranscript("geneml", item.candidate_id, f"geneml.{index}", f"g{index}") for index, item in enumerate(geneml_candidates, 1) if item.candidate_id in selected)
        return tse.TsebraResult(run=ok_run("tsebra", "TSEBRA", "consensus", genes_called=len(chosen), required=True), selected=chosen, scores={})

    monkeypatch.setattr(st, "run_tsebra", fake_tsebra)
    return Miniprot


@pytest.fixture
def scene(tmp_path, monkeypatch):
    """The synthetic scene on a sequence file; geneML proposes the one-exon prediction, TSEBRA selects it; miniprot, MetaEuk and the other predictors answer with nothing."""
    from funsuite_bgc_np.gene_prediction.input_guard import check_single_sequence_input

    world = Scene()
    fasta = tmp_path / "in" / "S.fa"
    fasta.parent.mkdir()
    fasta.write_text(">SSB000001.1\n" + world.genome.sequence + "\n")
    guard = check_single_sequence_input(fasta, 1_192_580)
    assert guard.accepted
    miniprot = stub_tools(monkeypatch, [world.prediction], {"pred-1"})
    return guard, world, miniprot


def host_result(world: Scene, guard, *, candidates, defects=()) -> HostModelsResult:
    record = HostModelsRecord(source="ncbi", status="used", annotation_source="refseq", assembly_accession="GCF_000000000.1", models_lifted=len(candidates) + len(defects), models_intact=len(candidates))
    run = ok_run(HOST_TOOL, "Host-genome models (NCBI)", "host_curation")
    lifted_defects = tuple(
        LiftedModel(transcript=SimpleNamespace(), lift=None, host_verdict=SimpleNamespace(), input_verdict=None, candidate=c, category=CATEGORY_HOST_DEFECT, rule="no_start_codon", value="CTG", reason="the first codon is CTG")  # type: ignore[arg-type]
        for c in defects
    )
    return HostModelsResult(record=record, run=run, member=host_member(run=True), candidates=tuple(candidates), lifted=lifted_defects)


def run_and_finish(scene_fixture, tmp_path, result, alignments=()):
    guard, world, miniprot = scene_fixture
    if alignments:
        miniprot.alignments = tuple(alignments)
        miniprot.classes = {a.alignment_id: "intact" for a in alignments}
    out = tmp_path / "out"
    run = st.run_combined_strategy("combined", guard, out, cpus=1, limit_for=lambda tool: limit(), host_stage=lambda: result, progress=Recorder())
    outcome = finish_step(
        guard, out, sample_id="S", strategy="combined", members=run.members, runs=run.runs, candidates=run.candidates, labels=st.PREDICTOR_LABELS, lesions=run.lesions, host=run.host,
        combination=run.combination,
    )  # fmt: skip
    return run, outcome, out


def alignment(world: Scene, segments, alignment_id: str):
    exons = []
    consumed = 0
    for a, b in segments:
        exons.append(SimpleNamespace(start=a, end=b, phase=(3 - consumed % 3) % 3))
        consumed += b - a + 1
    return SimpleNamespace(alignment_id=alignment_id, contig="SSB000001.1", strand=1, exons=tuple(exons), query_start=1, start_distance=-1, stop_codon=None)


class TestTheCombinedStrategyWithHostModels:
    def test_without_host_models_curation_is_not_requested_and_nothing_changes(self, scene, tmp_path):
        guard, world, _ = scene
        out = tmp_path / "out"
        run = st.run_combined_strategy("combined", guard, out, cpus=1, limit_for=lambda tool: limit())
        curation = run.metadata["curation"]
        assert curation["state"] == "not_requested" and run.metadata["slots"]["host_curation"] == "not_requested" and "by_kind" not in curation
        assert [c.candidate_id for c in run.candidates] == ["pred-1"] and run.combination.curation == []

    def test_a_host_stage_that_could_not_be_used_is_skipped_and_says_why(self, scene, tmp_path):
        guard, world, _ = scene
        record = HostModelsRecord(source="ncbi", status="unavailable", reason="NCBI did not answer")
        result = HostModelsResult(record=record, run=ok_run(HOST_TOOL, "Host-genome models (NCBI)", "host_curation"), member=host_member(run=True))
        run = st.run_combined_strategy("combined", guard, tmp_path / "out", cpus=1, limit_for=lambda tool: limit(), host_stage=lambda: result)
        assert run.metadata["curation"]["state"] == "skipped" and "NCBI did not answer" in run.metadata["curation"]["reason"]
        assert [c.candidate_id for c in run.candidates] == ["pred-1"]

    def test_the_host_model_corrects_the_prediction_recovers_the_missed_gene_and_records_the_error(self, scene, tmp_path):
        guard, world, _ = scene
        result = host_result(world, guard, candidates=[world.host_spliced, world.host_only], defects=[world.host_defect])
        run, outcome, out = run_and_finish(scene, tmp_path, result)
        report = outcome.report
        kinds = [record.kind for record in report.curation]
        assert sorted(kinds) == ["host_corrected", "host_model_defect", "host_recovered"]
        genes = {gene.locus_tag: gene for gene in report.genes}
        assert len(genes) == 2
        by_curation = {gene.curation: gene for gene in genes.values()}
        assert set(by_curation) == {"host_corrected", "host_recovered"} and all(gene.host_source == "refseq" for gene in genes.values())
        corrected = by_curation["host_corrected"]
        assert [(s.start, s.end) for s in corrected.segments] == [world.span[2], world.span[3]]  # the host's two exons, not the prediction's one
        assert [s.tool for s in corrected.sources] == [HOST_TOOL] and corrected.flags == []
        record = next(r for r in report.curation if r.kind == "host_corrected")
        assert record.locus_tag == corrected.locus_tag and record.replaced == ["geneml pred-1"] and record.host_locus_tag == "AO_1" and record.host_protein_id == "XP_AO_1"
        assert record.host_structure == f"{world.span[2][0]}-{world.span[2][1]},{world.span[3][0]}-{world.span[3][1]}" and record.prediction_structure == f"{world.span[0]}-{world.span[1]}"
        assert record.method == "funsuite-heuristic:host-curation" and record.host_alignments == 0 and record.prediction_alignments == 0
        defect = next(r for r in report.curation if r.kind == "host_model_defect")
        assert defect.locus_tag is None and defect.rule == "no_start_codon" and defect.host_locus_tag == "AO_3" and defect.value == "CTG"
        # the replaced prediction is listed as a candidate that was not kept, with the model it lost to
        assert [(u.tool, u.candidate_id, u.overlaps_locus_tag) for u in report.unsupported_candidates] == [("geneml", "pred-1", corrected.locus_tag)]
        assert report.metadata["combination"]["curation"]["by_kind"] == {"host_recovered": 1, "host_corrected": 1, "host_model_defect": 1}
        assert report.metadata["combination"]["kept_by_stage"]["curation"] == 2
        # the gff3 says it on every line of the kept models; the gene file holds the host's structure
        gff = (out / "S.gff3").read_text().splitlines()
        assert sum("curation=host_corrected" in line for line in gff) == 4  # gene, mRNA and the two CDS lines
        assert sum("curation=host_recovered" in line for line in gff) == 3 and all("host_source=refseq" in line for line in gff if "curation=" in line)
        assert all("similar to DNA sequence:RefSeq:NW_000001.1" in line for line in gff if "curation=host_" in line and "\tCDS\t" in line)
        assert "ab initio" not in "\n".join(line for line in gff if "curation=host_" in line)
        assert not (out / "host_model_conflicts.tsv").exists()  # no conflict: no file

    def test_the_protein_evidence_keeps_the_prediction_and_the_conflict_is_listed(self, scene, tmp_path):
        guard, world, miniprot = scene
        s = world.span
        evidence = [alignment(world, [(s[0], s[1])], f"aln{i}") for i in range(3)]  # three intact alignments with the prediction's chain (one exon)
        result = host_result(world, guard, candidates=[world.host_spliced])
        run, outcome, out = run_and_finish(scene, tmp_path, result, evidence)
        report = outcome.report
        assert [r.kind for r in report.curation] == ["host_model_conflict"]
        conflict = report.curation[0]
        gene = report.genes[0]
        assert [g.locus_tag for g in report.genes] == [conflict.locus_tag] and gene.curation == "host_model_conflict" and gene.host_source == "refseq"
        assert [(seg.start, seg.end) for seg in gene.segments] == [(s[0], s[1])]  # the prediction stays
        assert (conflict.host_alignments, conflict.prediction_alignments) == (0, 3) and conflict.prediction_tool == "geneml" and conflict.host_locus_tag == "AO_1"
        rows = list(csv.DictReader((out / "host_model_conflicts.tsv").open(), delimiter="\t"))
        assert len(rows) == 1 and rows[0]["locus_tag"] == gene.locus_tag and rows[0]["host_locus_tag"] == "AO_1" and rows[0]["host_alignments"] == "0" and rows[0]["prediction_alignments"] == "3"
        assert rows[0]["host_structure"] == conflict.host_structure and rows[0]["prediction_structure"] == conflict.prediction_structure
        assert "host_conflicts" in report.metadata["outputs"]

    def test_a_host_model_with_the_prediction_s_own_structure_confirms_it(self, scene, tmp_path):
        guard, world, _ = scene
        twin = replace(world.host_only, candidate_id="rna-twin")  # not at the prediction's locus: make the twin by re-reading the prediction's structure
        twin = replace(world.prediction, tool=HOST_TOOL, candidate_id="rna-twin", gene_id="twin", attributes=world.attributes("AO_1"))
        result = host_result(world, guard, candidates=[twin])
        run, outcome, out = run_and_finish(scene, tmp_path, result)
        report = outcome.report
        assert [r.kind for r in report.curation] == ["host_confirmed"]
        gene = report.genes[0]
        assert gene.curation == "host_confirmed" and gene.host_source == "refseq" and [s.tool for s in gene.sources] == ["geneml", HOST_TOOL]
        assert report.unsupported_candidates == []

    def test_the_combination_table_names_what_became_of_the_host_models(self, scene, tmp_path):
        guard, world, _ = scene
        result = host_result(world, guard, candidates=[world.host_spliced, world.host_only])
        run, outcome, out = run_and_finish(scene, tmp_path, result)
        rows = list(csv.DictReader((out / "candidates" / "combination.tsv").open(), delimiter="\t"))
        decisions = {(r["tool"], r["candidate_id"]): r["decision"] for r in rows}
        assert decisions == {
            ("geneml", "pred-1"): "lost_curation",
            (HOST_TOOL, "rna-1"): "kept_curation_host_corrected",
            (HOST_TOOL, "rna-2"): "kept_curation_host_recovered",
        }

    def test_the_report_is_valid_and_loads_again(self, scene, tmp_path):
        guard, world, _ = scene
        result = host_result(world, guard, candidates=[world.host_spliced, world.host_only], defects=[world.host_defect])
        run, outcome, out = run_and_finish(scene, tmp_path, result)
        reloaded = GenePredictionReport.model_validate_json((out / "gene_prediction.json").read_text())
        assert reloaded.curation == outcome.report.curation and [g.curation for g in reloaded.genes] == [g.curation for g in outcome.report.genes]

    def test_a_report_written_before_the_curation_still_loads(self):
        from funsuite_bgc_np.consolidation.models import CurationRecord, PredictedGene

        record = CurationRecord.model_validate({"kind": "host_recovered", "start": 1, "end": 30, "strand": 1, "locus_tag": "X_g00010"})
        assert record.host_locus_tag is None and record.replaced == [] and record.method is None
        gene = PredictedGene.model_validate(
            {"locus_tag": "X_g00010", "start": 1, "end": 30, "strand": 1, "segments": [{"start": 1, "end": 30, "phase": 0}], "protein_key": "0" * 64}
        )
        assert gene.curation is None and gene.host_source is None


# ---------------------------------------------------------------------------------------------
# The recorded Starship SSB000003.1 and its RefSeq host (T564's recorded NCBI responses)
# ---------------------------------------------------------------------------------------------


class TestOnTheRecordedStarship:
    """The real RefSeq annotation of the host of SSB000003.1 (20 CDS lifted, 17 intact on the Starship), recorded on 2026-10-30. Every intact host model must be in the output unless a
    ``host_model_conflict`` explains its absence."""

    @pytest.fixture
    def host_step(self, tmp_path, monkeypatch):
        from Bio import SeqIO
        from Bio.Seq import Seq

        contig = str(SeqIO.read(str(NCBI_FIXTURES / "efetch" / CONTIG / "fasta.whole.fa"), "fasta").seq).upper()
        starship = str(Seq(contig[PLACED_START - 1 : PLACED_END]).reverse_complement())  # the Starship Starbase exported (T564's test checks its sha256)
        stand_in_programs(tmp_path, monkeypatch, RECORDED_PAF)
        guard = guard_of(starbase_genbank(tmp_path / "in" / "SSB000003.1.gbk", starship, dblink=HOST, elements=CONTIG_ONLY_ROW))
        result = run_host_step(tmp_path / "host", guard, opener=FakeNcbi())
        assert result.record.status == "used"
        return guard, result

    def test_the_recorded_host_gives_seventeen_intact_models_and_two_host_errors(self, host_step):
        guard, result = host_step
        assert (result.record.models_lifted, result.record.models_intact) == (20, 17)
        defects = cu.host_defects(result.lifted)
        assert sorted(item.rule for item in defects) == ["no_start_codon", "splice_site_class"]  # the two host annotation errors; the clipped model is a lift artefact, not one
        selection = cu.select_host_models(result.candidates, guard.sequence, PARAMS)
        assert len(selection.models) == 17 and not selection.not_used

    def test_with_no_prediction_every_intact_host_model_is_retrieved(self, host_step):
        guard, result = host_step
        selection = cu.select_host_models(result.candidates, guard.sequence, PARAMS)
        outcome = cu.curate([], selection.models, [], PARAMS)
        assert outcome.count_by_kind() == {"host_recovered": 17} and {p.contender.key for p in outcome.protected} == {h.key for h in selection.models}

    def _perturbed(self, models) -> list[rs.Contender]:
        """A wrong prediction at each host model: a multi-exon model with its first intron filled in, a single-exon model shifted by three bases (the first intron is the only change an alignment can tell)."""
        out = []
        for index, model in enumerate(models):
            segments = list(model.contender.footprint.segments)
            wrong = [(segments[0][0], segments[1][1]), *segments[2:]] if len(segments) > 1 else [(segments[0][0] + 3, segments[0][1])]
            out.append(contender("geneml", wrong, model.contender.strand, f"wrong-{index}"))
        return out

    def test_every_host_model_is_kept_or_explained_when_the_predictions_are_wrong(self, host_step):
        guard, result = host_step
        selection = cu.select_host_models(result.candidates, guard.sequence, PARAMS)
        wrong = self._perturbed(selection.models)
        # no evidence: the host models correct every prediction
        corrected = cu.curate(wrong, selection.models, [], PARAMS)
        assert corrected.count_by_kind() == {"host_corrected": 17} and corrected.consensus == ()
        # alignments with the predictions' chains outweigh the host models that have an intron to tell them apart
        evidence = [item.footprint for item in wrong for _ in range(3)]
        outcome = cu.curate(wrong, selection.models, evidence, PARAMS)
        explained = {a.host.key for a in outcome.actions if a.kind == "host_model_conflict"}
        retrieved = {p.contender.key for p in outcome.protected if p.stage == rs.STAGE_CURATION}
        assert explained | retrieved == {h.key for h in selection.models} and explained.isdisjoint(retrieved) and explained
        multi_exon = {h.key for h in selection.models if len(h.contender.footprint.segments) > 1}
        assert explained == multi_exon  # a single-exon model and its shifted twin have the same (empty) chain: the evidence cannot favour either

    def test_the_whole_step_keeps_every_intact_host_model_the_predictors_missed_or_got_right(self, host_step, tmp_path, monkeypatch):
        guard, result = host_step
        # geneML proposes the first ten host models as they are (the host annotation agrees); TSEBRA selects them; the other seven are the host's alone
        proposals = [replace(c, tool="geneml", method="upstream:geneml@1.3.2", candidate_id=f"geneml-{index}", gene_id=f"geneml-{index}", attributes={}) for index, c in enumerate(result.candidates[:10])]
        stub_tools(monkeypatch, proposals, {p.candidate_id for p in proposals})
        out = tmp_path / "host" / "out"  # where the host step wrote its files
        run = st.run_combined_strategy("combined", guard, out, cpus=1, limit_for=lambda tool: limit(), host_stage=lambda: result)
        outcome = finish_step(
            guard, out, sample_id="SSB000003.1", strategy="combined", members=run.members, runs=run.runs, candidates=run.candidates, labels=st.PREDICTOR_LABELS, lesions=run.lesions,
            host=run.host, combination=run.combination,
        )  # fmt: skip
        report = outcome.report
        assert len(report.genes) == 17  # every intact host model is in the output
        kinds = [r.kind for r in report.curation]
        assert kinds.count("host_confirmed") == 10 and kinds.count("host_recovered") == 7 and kinds.count("host_model_defect") == 2 and "host_model_conflict" not in kinds
        assert sorted(g.curation for g in report.genes) == ["host_confirmed"] * 10 + ["host_recovered"] * 7 and all(g.host_source == "refseq" for g in report.genes)
        defects = [r for r in report.curation if r.kind == "host_model_defect"]
        assert sorted(r.rule for r in defects) == ["no_start_codon", "splice_site_class"] and all(r.host_locus_tag and r.host_protein_id and r.locus_tag is None for r in defects)
        assert not (out / "host_model_conflicts.tsv").exists() and (out / "host_model_defects.tsv").is_file()
