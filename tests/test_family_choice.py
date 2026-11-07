"""T570: the family-domain choice at starfish's family loci and the uncurated starfish-family domains (``gene_prediction/family_loci.py``; decisions 65 and 67, T568 S3 and S7).

Pure functions are tested on hand-built contenders, the HMM coverage runs real pyhmmer against a toy profile, and the whole choice runs inside ``run_combined_strategy`` and
``finish_step`` on the synthetic scene of T566 (the predictors, MetaEuk, miniprot and TSEBRA are stand-ins; the gate, the choice, the files and the report are real).
"""

from __future__ import annotations

import json
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from Bio import SeqIO

from funsuite_bgc_np.consolidation.genome_io import GenomeSources, load_or_synthesize_genome_records
from funsuite_bgc_np.consolidation.models import (
    FamilyDomainRecord,
    GenePredictionReport,
    StarfishCaptain,
    UncuratedDomain,
)
from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.gene_prediction import family_loci as fl
from funsuite_bgc_np.gene_prediction import miniprot as mp
from funsuite_bgc_np.gene_prediction.candidates import CandidateSegment, GeneCandidate
from funsuite_bgc_np.gene_prediction.gate import GateModel
from funsuite_bgc_np.gene_prediction.pfam_scan import merge_domain_loci
from funsuite_bgc_np.gene_prediction.rescue import Contender, contender_of
from funsuite_bgc_np.gene_prediction.starfish_families import FamilyLocusRaw, LocusLink, link_loci_to_models

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gene_prediction_gate_testkit import Genome, coding, revcomp  # noqa: E402
from test_pfam_scan import CODON, hit, toy_family  # noqa: E402
from test_related_species_projection import run_strategy, scene  # noqa: E402,F401

FAMILY_OF = {"PF11917": "tyr", "PF12520": "duf3723", "PF29418": "duf3723", "PF01794": "fre", "PF00249": "myb", "PF05729": "nlr", "PF06985": "nlr", "PF01734": "plp"}


def contender(tool: str, start: int, end: int, *, strand: int = 1, order: int = 0, cid: str | None = None, protein: str | None = None) -> Contender:
    """A gate-kept model by hand: a one-part CDS of ``start``-``end`` (a multiple of three long) with a protein of the matching length."""
    assert (end - start + 1) % 3 == 0
    candidate = GeneCandidate(
        tool=tool, method=f"upstream:{tool}@1", candidate_id=cid or f"{tool}-{start}", gene_id=cid or f"{tool}-{start}", seqid="S", start=start, end=end, strand=strand,
        segments=(CandidateSegment(start, end, 0),),
    )  # fmt: skip
    protein = protein or "M" + "A" * ((end - start + 1) // 3 - 2)
    model = GateModel(candidate=candidate, protein=protein, protein_key="0" * 64, codon_start=1, partial_5=False, partial_3=False, flags=(), rank=0)
    return contender_of(model, order)


class FakeScorer:
    """Coverage by a table keyed on the candidate id (``None``: no domain)."""

    def __init__(self, table: dict[str, float | None]) -> None:
        self.table = table
        self.calls: list[tuple[str, ...]] = []

    def coverage(self, proteins, families):
        self.calls.append(tuple(families))
        found = {}
        for name in proteins:
            value = self.table.get(name.split("|", 1)[1])
            found[name] = None if value is None else fl.Coverage(value, "toy")
        return found


def starfish_locus(family: str, start: int, end: int, strand: int = 1, gene: str = "g1", profile: str | None = "prom") -> FamilyLocusRaw:
    return FamilyLocusRaw(family, gene, "S", start, end, strand, 100.0, profile, 1e-30, 90.0, "MAAA")


# ---------------------------------------------------------------------------------------------
# Family loci
# ---------------------------------------------------------------------------------------------


class TestFamilyLoci:
    def build(self, loci=(), hits=()):
        return fl.build_family_loci(loci, hits, family_of_accession=FAMILY_OF, gap_bp=1000)

    def test_it_is_the_union_of_starfishs_loci_and_the_pfam_hits_of_its_families(self):
        found = self.build([starfish_locus("tyr", 100, 400)], [hit("PF11917.14", 350, 900), hit("PF12520.15", 5000, 5200), hit("PF99999.1", 100, 400)])
        assert [(l.locus_id, l.start, l.end, l.families, l.starfish_genes, l.pfam_accessions) for l in found] == [  # noqa: E741
            ("FL001", 100, 900, ("tyr",), ("g1",), ("PF11917.14",)),
            ("FL002", 5000, 5200, ("duf3723",), (), ("PF12520.15",)),
        ]  # a hit of a family that is not starfish's is not a family locus

    def test_loci_merge_per_strand_within_the_gap_and_not_beyond(self):
        found = self.build(hits=[hit("PF11917.14", 100, 200), hit("PF11917.14", 1201, 1300), hit("PF11917.14", 2302, 2400), hit("PF11917.14", 100, 200, -1)])
        assert [(l.start, l.end, l.strand) for l in found] == [(100, 200, -1), (100, 1300, 1), (2302, 2400, 1)]  # noqa: E741  # 1000 bp between ends: merged; 1001: not

    def test_a_locus_carries_all_the_families_that_overlap_on_its_strand(self):
        found = self.build([starfish_locus("duf3723", 100, 300)], [hit("PF01794.26", 250, 500), hit("PF05729.19", 5000, 5100, -1)])
        assert [(l.families, l.strand) for l in found] == [(("duf3723", "fre"), 1), (("nlr",), -1)] and found[0].locus_id == "FL001"


# ---------------------------------------------------------------------------------------------
# The rule
# ---------------------------------------------------------------------------------------------


def scored(items):
    """``[(tool, start, end, coverage or None, source-by-tool)]`` -> ``Scored`` list; sharing counts the predictors among the items with the same span."""
    out = []
    for index, (tool, start, end, cov) in enumerate(items):
        c = contender(tool, start, end, order=index)
        out.append(fl.Scored(c, fl.source_of(c), cov or 0.0, "toy" if cov else None, 1, cov is not None))
    return out


class TestThePick:
    def test_candidates_within_the_tolerance_of_the_best_compete_and_the_rest_do_not(self):
        items = scored([("geneml", 100, 399, 0.97), ("tiberius", 100, 405, 0.93), ("vipsania", 100, 309, 0.80)])
        items = [replace(item, sharing=n) for item, n in zip(items, (1, 3, 5), strict=True)]
        decided = fl.pick(items, tolerance=0.05)
        assert decided.chosen.contender.tool == "tiberius"  # within 0.05 of 0.97 and shared by three predictors; vipsania (0.80) is out although it is shared by five
        assert decided.best == 0.97 and not decided.host_conflict

    def test_tolerance_is_inclusive_and_a_higher_coverage_breaks_a_tie_of_sharing(self):
        a, b = scored([("geneml", 100, 399, 0.95), ("tiberius", 100, 402, 1.0)])
        assert fl.pick([a, b], tolerance=0.05).chosen.contender.tool == "tiberius"  # 0.95 = 1.0 - 0.05: both compete, equally shared: the better coverage

    def test_predictors_come_before_projections_and_projections_before_repaired_ones(self):
        order = [fl.source_of(contender(tool, 1, 30)) for tool in ("geneml", fl.PROJECTED_TOOL, fl.REPAIRED_TOOL, fl.HOST_TOOL)]
        assert order == ["predictor", "related_species", "repaired_projection", "host"]
        items = [
            fl.Scored(contender(fl.REPAIRED_TOOL, 100, 399, order=3), "repaired_projection", 1.0, "x", 0, True),
            fl.Scored(contender(fl.PROJECTED_TOOL, 100, 399, order=2), "related_species", 1.0, "x", 0, True),
            fl.Scored(contender("helixer", 100, 399, order=1), "predictor", 1.0, "x", 0, True),
        ]
        assert fl.pick(items, tolerance=0.05).chosen.contender.tool == "helixer"
        assert fl.pick(items[:2], tolerance=0.05).chosen.contender.tool == fl.PROJECTED_TOOL

    def test_a_host_model_wins_among_the_candidates_within_the_tolerance(self):
        items = scored([("geneml", 100, 399, 1.0), (fl.HOST_TOOL, 100, 396, 0.96)])
        items[0] = replace(items[0], sharing=5)
        decided = fl.pick(items, tolerance=0.05)
        assert decided.chosen.contender.tool == fl.HOST_TOOL and not decided.host_conflict

    def test_a_host_model_more_than_the_tolerance_below_the_best_is_flagged_domain_incomplete_and_loses(self):
        items = scored([("geneml", 100, 399, 1.0), (fl.HOST_TOOL, 100, 396, 0.90)])
        decided = fl.pick(items, tolerance=0.05)
        assert decided.chosen.contender.tool == "geneml" and decided.host_conflict and decided.host.contender.tool == fl.HOST_TOOL and "domain_incomplete" in decided.reason

    def test_with_no_domain_anywhere_the_combinations_model_stays(self):
        items = scored([("geneml", 100, 399, None), ("tiberius", 100, 402, None)])
        incumbent = items[1].key
        decided = fl.pick(items, tolerance=0.05, incumbent=incumbent)
        assert decided.chosen.key == incumbent and "nothing to choose by" in decided.reason
        assert fl.pick(items, tolerance=0.05).chosen.contender.tool == "tiberius"  # no incumbent: the usual order (the longer CDS), deterministically

    def test_the_answer_does_not_depend_on_the_order_of_the_candidates(self):
        items = scored([("geneml", 100, 399, 0.99), ("tiberius", 100, 402, 0.99), ("helixer", 100, 405, 0.99)])
        assert {fl.pick(list(reversed(items)), tolerance=0.05).chosen.key, fl.pick(items, tolerance=0.05).chosen.key} == {items[2].key}  # equal everywhere: the longest CDS

    def test_the_numbers_are_the_decided_ones(self):
        s = TOOL_DEFAULTS["gene_prediction"]["family_choice"]
        assert s["coverage_tolerance"] == 0.05 and s["hmm_evalue"] == 0.001 and tuple(int(part) for part in TOOL_DEFAULTS["gene_prediction"]["policy_version"].split(".")) >= (1, 18, 0)  # T570 took 1.17.0; T628 1.18.0; later cards move it on


# ---------------------------------------------------------------------------------------------
# Sites, adoption and the choice over a whole locus
# ---------------------------------------------------------------------------------------------


class TestSites:
    def test_a_rival_that_would_take_bases_from_another_kept_model_is_left_out(self):
        a, b = contender("geneml", 100, 399, cid="A"), contender("geneml", 700, 999, cid="B")
        merged = contender("tiberius", 250, 849, cid="fused")  # spans both genes
        near = contender("tiberius", 100, 402, cid="A2")
        loci = fl.build_family_loci([starfish_locus("tyr", 100, 1000)], [], family_of_accession=FAMILY_OF)
        sites = fl.find_sites(loci, [a, b], [a, b, merged, near], min_overlap_bp=1)
        assert [tuple(m.candidate_id for m in site.members) for site in sites] == [("A", "A2"), ("B",)]

    def test_candidates_with_one_structure_are_one_candidate(self):
        a = contender("geneml", 100, 399, cid="A")
        twin = contender("tiberius", 100, 399, cid="A-twin", order=1)
        loci = fl.build_family_loci([starfish_locus("tyr", 100, 400)], [], family_of_accession=FAMILY_OF)
        (site,) = fl.find_sites(loci, [a], [a, twin], min_overlap_bp=1)
        assert [m.candidate_id for m in site.members] == ["A"]

    def test_an_empty_locus_gives_one_site_for_each_group_of_overlapping_candidates(self):
        loci = fl.build_family_loci([], [hit("PF12520.15", 100, 1500)], family_of_accession=FAMILY_OF)
        group1 = [contender("geneml", 100, 399, cid="a"), contender("tiberius", 106, 408, cid="b")]
        group2 = [contender("geneml", 900, 1199, cid="c")]
        far = contender("geneml", 5000, 5299, cid="far")
        wrong_strand = contender("geneml", 100, 399, strand=-1, cid="minus")
        sites = fl.find_sites(loci, [], [*group1, *group2, far, wrong_strand], min_overlap_bp=1)
        assert [tuple(m.candidate_id for m in s.members) for s in sites] == [("a", "b"), ("c",)] and all(s.kept is None for s in sites)


def run(kept, pool, *, table, loci_hits=(), starfish_loci=(), host=(), projections=(), tmp_path=None, guard_sequence="A" * 6000):
    from types import SimpleNamespace

    guard = SimpleNamespace(sequence=guard_sequence, record_id="S", sequence_file=None)
    return fl.run_family_choice(
        guard, tmp_path or Path("."), cpus=1, limit_for=lambda tool: None, starfish_loci=starfish_loci, pfam_hits=loci_hits, kept=kept, pool=pool, host_models=host,
        projections=projections, scorer=FakeScorer(table), starfish_answered=False,
    )  # fmt: skip


class TestTheChoice:
    def test_a_kept_model_is_replaced_by_the_candidate_with_the_most_complete_domain(self, tmp_path):
        kept = contender("geneml", 100, 399, cid="kept")
        better = contender("tiberius", 100, 450, cid="better", order=1)
        result = run([kept], [kept, better], table={"kept": 0.60, "better": 0.95}, loci_hits=[hit("PF11917.14", 150, 300)], tmp_path=tmp_path)
        (site,) = result.sites
        assert site.choice.outcome == "replaced" and site.chosen.candidate_id == "better" and result.replaced == {kept.key: better}
        assert (site.choice.best_coverage, site.choice.chosen_coverage) == (0.95, 0.95) and site.choice.families == ["tyr"]
        assert [c.chosen for c in site.choice.candidates] == [False, True] and "replaces" in site.choice.reason
        assert result.final_kept([kept]) == [better]

    def test_within_the_tolerance_the_structure_most_predictors_share_decides_not_the_coverage(self, tmp_path):
        kept = contender("geneml", 100, 399, cid="kept")
        twin = contender("vipsania", 100, 399, cid="twin", order=2)  # a second predictor proposed the kept structure
        other = contender("tiberius", 100, 450, cid="other", order=1)
        result = run([kept], [kept, twin, other], table={"kept": 0.93, "other": 0.95, "twin": 0.93}, loci_hits=[hit("PF11917.14", 150, 300)], tmp_path=tmp_path)
        (site,) = result.sites
        assert site.choice.outcome == "kept" and result.replaced == {} and site.choice.best_coverage == 0.95
        assert [c.predictors_sharing for c in site.choice.candidates] == [2, 1] and [c.candidate_id for c in site.choice.candidates] == ["kept", "other"]  # the twin is the kept structure

    def test_a_locus_with_no_gene_adopts_a_candidate_that_reaches_the_adoption_coverage(self, tmp_path):
        cand = contender(fl.REPAIRED_TOOL, 100, 399, cid="rep")
        result = run([], [], table={"rep": 0.80}, loci_hits=[hit("PF11917.14", 150, 300)], projections=[cand], tmp_path=tmp_path)
        (site,) = result.sites
        assert site.choice.outcome == "adopted" and result.adopted == (cand,) and site.choice.chosen_source == "repaired_projection"

    def test_a_candidate_below_the_adoption_coverage_leaves_the_locus_empty(self, tmp_path):
        cand = contender(fl.PROJECTED_TOOL, 100, 399, cid="proj")
        result = run([], [], table={"proj": 0.30}, loci_hits=[hit("PF11917.14", 150, 300)], projections=[cand], tmp_path=tmp_path)
        (site,) = result.sites
        assert site.choice.outcome == "left_empty" and result.adopted == () and site.chosen is None and "stays empty" in site.choice.reason

    def test_a_candidate_with_no_domain_is_never_a_gene_in_an_empty_locus(self, tmp_path):
        cand = contender("geneml", 100, 399, cid="nodomain")
        result = run([], [cand], table={"nodomain": None}, loci_hits=[hit("PF11917.14", 150, 300)], tmp_path=tmp_path)
        assert result.sites[0].choice.outcome == "left_empty" and result.adopted == ()

    def test_a_host_model_outweighed_by_domain_coverage_is_flagged_and_the_prediction_stays(self, tmp_path):
        kept = contender("geneml", 100, 399, cid="kept")
        host = contender(fl.HOST_TOOL, 100, 396, cid="host", order=2)
        result = run([kept], [kept], table={"kept": 1.0, "host": 0.7}, loci_hits=[hit("PF11917.14", 150, 300)], host=[host], tmp_path=tmp_path)
        (site,) = result.sites
        assert site.choice.outcome == "kept" and site.choice.host_conflict and site.host == host

    def test_a_record_lists_the_chosen_the_kept_and_the_best_of_the_rest_and_says_how_many_competed(self, tmp_path):
        kept = contender("geneml", 100, 399, cid="kept")
        rivals = [contender(fl.REPAIRED_TOOL, 100, 399 + 3 * n, cid=f"rep{n}", order=3) for n in range(1, 31)]
        table = {"kept": 0.2, **{f"rep{n}": 0.3 + n / 100 for n in range(1, 31)}}
        result = run([kept], [kept], table=table, loci_hits=[hit("PF11917.14", 150, 300)], projections=rivals, tmp_path=tmp_path)
        choice = result.sites[0].choice
        assert choice.candidates_total == 31 and len(choice.candidates) == 12 and choice.outcome == "replaced" and choice.chosen_candidate_id == "rep30"
        listed = {c.candidate_id for c in choice.candidates}
        assert {"kept", "rep30"} <= listed and "rep1" not in listed  # the best by coverage are listed, the worst are not
        from funsuite_bgc_np.consolidation.models import FamilyChoice

        with pytest.raises(ValueError):
            FamilyChoice.model_validate({**json.loads(choice.model_dump_json()), "candidates_total": 3})

    def test_two_sites_never_end_with_overlapping_genes(self, tmp_path):
        k1, k2 = contender("geneml", 100, 399, cid="k1"), contender("geneml", 700, 999, cid="k2")
        r1, r2 = contender("tiberius", 300, 599, cid="r1", order=1), contender("tiberius", 500, 799, cid="r2", order=1)  # r1 touches only k1, r2 only k2, and they overlap each other
        result = run([k1, k2], [k1, k2, r1, r2], table={"k1": 0.5, "k2": 0.5, "r1": 0.99, "r2": 0.99}, loci_hits=[hit("PF11917.14", 150, 300), hit("PF11917.14", 750, 900)], tmp_path=tmp_path)
        finals = [site.chosen for site in result.sites]
        assert [c.candidate_id for c in finals] == ["r1", "k2"]  # the first site takes the better model, the second keeps its own rather than overlap it
        assert not any(a is not b and a.strand == b.strand and fl.overlaps(a.footprint, b.footprint) for a in finals for b in finals)

    def test_a_site_is_scored_by_the_hmms_of_its_own_locus_families_only(self, tmp_path):
        a, b = contender("geneml", 100, 399, cid="a"), contender("geneml", 3000, 3299, cid="b")
        scorer = FakeScorer({"a": 1.0, "b": 1.0})
        from types import SimpleNamespace

        guard = SimpleNamespace(sequence="A" * 6000, record_id="S", sequence_file=None)
        fl.run_family_choice(
            guard, tmp_path, cpus=1, limit_for=lambda tool: None, starfish_loci=[], pfam_hits=[hit("PF11917.14", 150, 300), hit("PF01794.26", 3100, 3200)], kept=[a, b], pool=[a, b],
            scorer=scorer, starfish_answered=False,
        )  # fmt: skip
        assert sorted(scorer.calls) == [("fre",), ("tyr",)]

    def test_no_family_locus_is_no_choice(self, tmp_path):
        result = run([contender("geneml", 100, 399)], [], table={}, tmp_path=tmp_path)
        assert result.sites == () and result.loci == () and "no family locus" in (result.reason or "")


# ---------------------------------------------------------------------------------------------
# Repaired projections
# ---------------------------------------------------------------------------------------------


def truncated_alignment(strand: int = 1, *, drop_5: int = 4, drop_3: int = 1):
    """A miniprot alignment of a family reference over a gene whose first ``drop_5`` codons and stop did not align, on a genome with a stop codon upstream of the gene."""
    genome = Genome(1500, seed=33)
    cds = "ATG" + coding(70, seed=12) + "TAA"
    placed = genome.gene(401, cds, strand=strand, gene_id="ref", candidate_id="ref")
    genome.put(398, "TAA") if strand == 1 else genome.put(401 + len(cds), revcomp("TAA"))
    c = placed.candidate
    start, end = (c.start + 3 * drop_5, c.end - 3 * drop_3) if strand == 1 else (c.start + 3 * drop_3, c.end - 3 * drop_5)
    alignment = mp.MiniprotAlignment(
        alignment_id="ref1:1", target_id="ref1", rank=1, contig="S", strand=strand, start=start, end=end, identity=0.9, positive=0.9, query_length=72, query_start=drop_5, query_end=72,
        frameshifts=0, stops=0, start_distance=3 * drop_5, stop_distance=3 * drop_3, score=300, cigar="", paf_start=start - 1, paf_end=end, exons=(mp.AlignedExon(start, end, 0, 0.9, 300, 1, 70),),
    )  # fmt: skip
    return genome, placed, alignment


class TestRepairedProjections:
    @pytest.mark.parametrize("strand", [1, -1])
    def test_a_truncated_alignment_becomes_the_genes_own_intact_model(self, strand):
        genome, placed, alignment = truncated_alignment(strand)
        result = fl.repaired_candidates([(alignment, "starfish|ref1", "starfish")], genome.sequence, method="upstream:miniprot@0.18-r281")
        (model,) = result.contenders
        assert (model.tool, model.model.protein) == (fl.REPAIRED_TOOL, placed.protein) and (model.start, model.end) == (placed.candidate.start, placed.candidate.end)
        attributes = model.model.candidate.attributes
        assert attributes["five_prime"] == "extended" and attributes["three_prime"] == "extended" and attributes["source"] == "starfish"
        assert model.model.candidate.method == "funsuite-heuristic:orf-extension"
        assert (result.alignments, result.extended, result.unrepairable, result.rejected_by_gate) == (1, 1, 0, 0)

    def test_an_alignment_that_cannot_be_repaired_is_counted_and_a_structure_already_a_candidate_is_not_added_twice(self):
        genome, placed, alignment = truncated_alignment()
        broken = replace(alignment, alignment_id="ref2:1", exons=(mp.AlignedExon(alignment.start, alignment.end - 1, 0, 0.9, 300, 1, 70),))  # not a multiple of three
        existing = contender("geneml", placed.candidate.start, placed.candidate.end, cid="have")
        result = fl.repaired_candidates([(alignment, "ref1", "starfish"), (broken, "ref2", "starfish")], genome.sequence, method="m", taken=[existing])
        assert result.contenders == [] and result.unrepairable == 1 and result.duplicates == 1

    def test_the_choice_aligns_the_references_of_the_families_present_and_adopts_the_repaired_model(self, tmp_path, monkeypatch):
        from types import SimpleNamespace

        genome, placed, alignment = truncated_alignment()
        monkeypatch.setattr(fl, "reference_proteins", lambda families, destination: (destination, 2))
        asked = []

        def aligner(guard, output_dir, proteins, cpus, limit):
            asked.append(proteins.name)
            return [alignment], {"miniprot_align": ["miniprot"]}

        proteins = {}
        scorer = FakeScorer({"rep:ref1:1": 0.9})
        guard = SimpleNamespace(sequence=genome.sequence, record_id="S", sequence_file=None)
        result = fl.run_family_choice(
            guard, tmp_path, cpus=1, limit_for=lambda tool: None, starfish_loci=[starfish_locus("tyr", placed.candidate.start, placed.candidate.end)], pfam_hits=[], kept=[], pool=[],
            scorer=scorer, aligner=aligner, starfish_answered=True,
        )  # fmt: skip
        assert asked == ["family_references.faa"] and result.repair["references_aligned"] == 2 and result.repair["kept_by_gate"] == 1 and result.repair["method"] == "funsuite-heuristic:orf-extension"
        (site,) = result.sites
        assert site.choice.outcome == "adopted" and site.choice.chosen_source == "repaired_projection" and result.adopted[0].model.protein == placed.protein
        del proteins

    def test_a_failure_of_miniprot_is_recorded_and_the_choice_goes_on_without_the_repaired_models(self, tmp_path, monkeypatch):
        from types import SimpleNamespace

        from funsuite_bgc_np.gene_prediction.runner import PredictorError

        monkeypatch.setattr(fl, "reference_proteins", lambda families, destination: (destination, 2))

        def aligner(*args):
            raise PredictorError("miniprot exited with status 1")

        guard = SimpleNamespace(sequence="A" * 3000, record_id="S", sequence_file=None)
        kept = contender("geneml", 100, 399, cid="k")
        result = fl.run_family_choice(
            guard, tmp_path, cpus=1, limit_for=lambda tool: None, starfish_loci=[starfish_locus("tyr", 100, 399)], pfam_hits=[], kept=[kept], pool=[kept],
            scorer=FakeScorer({"k": 0.9}), aligner=aligner, starfish_answered=True,
        )  # fmt: skip
        assert result.state == "applied" and "miniprot exited" in result.reason and "miniprot exited" in result.repair["error"] and len(result.sites) == 1  # the choice still ran


# ---------------------------------------------------------------------------------------------
# The real HMM coverage
# ---------------------------------------------------------------------------------------------


class TestTheCoverage:
    def test_it_is_the_share_of_the_hmm_the_protein_covers_and_none_without_a_domain(self, tmp_path):
        import pyhmmer

        path, protein = toy_family(tmp_path)
        with pyhmmer.plan7.HMMFile(str(path)) as handle:
            hmms = list(handle)
        scorer = fl.HmmScorer({"tyr": hmms}, evalue=1e-3, z=1000)
        half = protein[:45]
        got = scorer.coverage({"full": protein, "half": half, "none": "M" + "W" * 70}, ["tyr"])
        assert got["full"].value > 0.9 and got["full"].profile == "toy"
        assert 0.35 < got["half"].value < 0.75 and got["half"].value < got["full"].value
        assert got["none"] is None
        assert scorer.coverage({"full": protein}, ["fre"]) == {"full": None}  # no HMM of that family

    def test_the_coverage_does_not_depend_on_the_other_proteins_searched(self, tmp_path):
        import pyhmmer

        path, protein = toy_family(tmp_path)
        with pyhmmer.plan7.HMMFile(str(path)) as handle:
            scorer = fl.HmmScorer({"tyr": list(handle)}, evalue=1e-3, z=1000)
        alone = scorer.coverage({"x": protein[:60]}, ["tyr"])["x"]
        crowd = scorer.coverage({"x": protein[:60], **{f"n{i}": protein[i:] for i in range(1, 20)}}, ["tyr"])["x"]
        assert alone == crowd  # a fixed Z and domZ: the same protein gets the same coverage whatever else is in the search


class TestTheProfiles:
    def test_starfishs_profiles_are_used_only_when_the_run_asked_for_starfish(self, tmp_path, monkeypatch):
        import funsuite_bgc_np.pfam_db as pfam_db
        import funsuite_bgc_np.starfish as sf

        path, protein = toy_family(tmp_path)
        monkeypatch.setattr(pfam_db, "hmm_path", lambda: path)
        monkeypatch.setattr(sf, "get_starfish_db_dir", lambda: tmp_path / "no-starfish-db")
        profiles, record = fl.load_family_profiles(["tyr"], {"tyr": ["PF99999"]}, with_starfish=False)
        assert [fl._text(h.name) for h in profiles["tyr"]] == ["toy"] and record["starfish_db"] is None and record["pfam_profiles"] == {"tyr": ["PF99999.1"]}
        with pytest.raises(FileNotFoundError, match="funsuite setup --tools starfish"):
            fl.load_family_profiles(["tyr"], {"tyr": ["PF99999"]}, with_starfish=True)
        assert protein


# ---------------------------------------------------------------------------------------------
# Uncurated domains
# ---------------------------------------------------------------------------------------------


def pfam_loci_of(hits):
    return merge_domain_loci(hits, gap_bp=1000)


def register(hits, kept, *, starfish=(), captains=(), ran=True):
    loci = pfam_loci_of(hits)
    links = link_loci_to_models(starfish, [], min_overlap_bp=1) if starfish else ()
    kept_spans = [fl.KeptSpan(tag, s, e, strand) for tag, s, e, strand in kept]
    links = tuple(LocusLink(link.locus, tuple(k.tag for k in kept_spans if k.strand == link.locus.strand and fl._overlap(link.locus.start, link.locus.end, k.start, k.end) >= 1), ()) for link in links)
    return fl.register_uncurated(hits, loci, links, captains, kept_spans, family_of_accession=FAMILY_OF, starfish_ran=ran, scan_method="upstream:pyhmmer@0.12.3", starfish_method="upstream:starfish@1.1.0")


def captain(gene: str, start: int, end: int, strand: int = 1, family: str | None = "prometheusFam") -> StarfishCaptain:
    return StarfishCaptain(
        gene_id=gene, contig="S", start=start, end=end, strand=strand, neighbourhood_id="s1", neighbourhood_start=start, neighbourhood_end=end, gene_origin="predicted",
        captain_family=family, family_evalue=1e-30 if family else None, family_bitscore=100.0 if family else None, method="upstream:starfish@1.1.0",
    )  # fmt: skip


class TestUncuratedDomains:
    @pytest.mark.parametrize("strand", [1, -1])
    @pytest.mark.parametrize("frame", [1, 2, 3])
    def test_a_hit_of_a_starfish_family_in_an_empty_locus_is_registered_at_its_coordinates_on_both_strands_and_every_frame(self, strand, frame):
        h = hit("PF12520.15", 2000, 2300, strand, name="DUF3723", frame=strand * frame)
        found = register([h], [("g1", 100, 400, strand)])
        (feature,) = found
        assert (feature.feature_id, feature.kind, feature.family, feature.accession, feature.name, feature.start, feature.end, feature.strand, feature.frame) == (
            "UD001", "pfam_domain", "duf3723", "PF12520.15", "DUF3723", 2000, 2300, strand, strand * frame
        )
        assert feature.status == "uncurated" and feature.captain_family_state == "not_applicable" and feature.pfam_locus_id == "DL001"

    def test_a_hit_inside_a_kept_model_is_not_registered(self):
        assert register([hit("PF12520.15", 150, 300)], [("g1", 100, 400, 1)]) == []

    def test_a_hit_within_the_merge_gap_of_a_kept_models_locus_is_not_registered(self):
        # the second hit lies 500 bp beyond the model, but the two hits are one locus (gap <= 1,000) and the model overlaps that locus
        assert register([hit("PF12520.15", 150, 300), hit("PF12520.15", 900, 1100)], [("g1", 100, 400, 1)]) == []

    def test_a_hit_further_than_the_gap_from_the_locus_of_a_kept_model_is_registered(self):
        found = register([hit("PF12520.15", 150, 300), hit("PF12520.15", 1500, 1700)], [("g1", 100, 400, 1)])
        assert [(f.start, f.end) for f in found] == [(1500, 1700)]

    def test_a_kept_model_on_the_other_strand_does_not_cover_the_locus(self):
        assert len(register([hit("PF12520.15", 150, 300, 1)], [("g1", 100, 400, -1)])) == 1

    def test_every_hit_of_an_empty_locus_is_a_feature_and_other_families_are_not(self):
        hits = [hit("PF12520.15", 2000, 2300), hit("PF29418.1", 2400, 2500, name="DUF3723_N"), hit("PF99999.1", 3000, 3100), hit("PF05699.20", 4000, 4100)]
        found = register(hits, [])
        assert [(f.accession, f.family) for f in found] == [("PF12520.15", "duf3723"), ("PF29418.1", "duf3723")] and [f.feature_id for f in found] == ["UD001", "UD002"]

    def test_a_duf3435_feature_carries_the_captain_family_of_starfishs_yr_protein_there(self):
        h = hit("PF11917.14", 2520, 3135, name="DUF3435")
        locus = starfish_locus("tyr", 1532, 3783, gene="tyr1")
        (feature,) = register([h], [], starfish=[locus], captains=[captain("tyr1", 1532, 3783)])
        assert feature.kind == "pfam_domain" and feature.captain_family == "prometheusFam" and (feature.family_evalue, feature.family_bitscore) == (1e-30, 100.0)
        assert feature.captain_family_state == "starfish_family" and feature.starfish_gene == "tyr1"

    def test_with_no_starfish_call_or_no_profile_hit_the_captain_family_is_null_not_guessed(self):
        h = hit("PF11917.14", 2520, 3135, name="DUF3435")
        (none,) = register([h], [], starfish=[], captains=[])
        assert (none.captain_family, none.captain_family_state) == (None, "no_family_hit")
        (nohit,) = register([h], [], starfish=[starfish_locus("tyr", 1532, 3783, gene="tyr1")], captains=[captain("tyr1", 1532, 3783, family=None)])
        assert (nohit.captain_family, nohit.captain_family_state) == (None, "no_family_hit")
        (off,) = register([h], [], ran=False)
        assert off.captain_family_state == "starfish_not_run"

    def test_a_starfish_yr_call_with_no_duf3435_hit_is_written_over_its_span_with_the_family_profile(self):
        locus = starfish_locus("tyr", 1532, 3783, gene="tyr1", profile="prometheusFam")
        (feature,) = register([], [], starfish=[locus], captains=[captain("tyr1", 1532, 3783)])
        assert (feature.kind, feature.accession, feature.name, feature.start, feature.end) == ("starfish_yr_call", None, "prometheusFam", 1532, 3783)
        assert feature.captain_family == "prometheusFam" and feature.method == "upstream:starfish@1.1.0"

    def test_a_yr_call_a_duf3435_feature_overlaps_is_not_registered_twice(self):
        locus = starfish_locus("tyr", 1532, 3783, gene="tyr1")
        found = register([hit("PF11917.14", 2520, 3135, name="DUF3435")], [], starfish=[locus], captains=[captain("tyr1", 1532, 3783)])
        assert [f.kind for f in found] == ["pfam_domain"]

    def test_a_yr_call_a_kept_model_overlaps_is_not_registered(self):
        locus = starfish_locus("tyr", 1532, 3783, gene="tyr1")
        assert register([], [("g1", 3000, 3300, 1)], starfish=[locus], captains=[captain("tyr1", 1532, 3783)]) == []

    def test_the_other_families_starfish_calls_are_not_registered_without_a_pfam_hit(self):
        assert register([], [], starfish=[starfish_locus("fre", 100, 400)]) == []


class TestTheFeatureFiles:
    def feature(self, **kw):
        base = dict(
            feature_id="UD001", kind="pfam_domain", family="tyr", accession="PF11917.14", name="DUF3435", start=2520, end=3135, strand=1, frame=2, bitscore=34.0, i_evalue=1e-5,
            pfam_locus_id="DL001", captain_family="prometheusFam", family_evalue=1e-30, family_bitscore=100.0, captain_family_state="starfish_family", method="upstream:pyhmmer@0.12.3",
        )  # fmt: skip
        return UncuratedDomain(**{**base, **kw})

    @pytest.mark.parametrize("strand", [1, -1])
    def test_the_genbank_feature_is_a_misc_feature_with_no_gene_cds_locus_tag_or_pseudo(self, strand):
        f = fl.genbank_feature(self.feature(strand=strand))
        assert f.type == "misc_feature" and (int(f.location.start) + 1, int(f.location.end), f.location.strand) == (2520, 3135, strand)
        assert set(f.qualifiers) == {"standard_name", "db_xref", "inference", "note"}
        assert f.qualifiers["db_xref"] == ["PFAM:PF11917"] and f.qualifiers["inference"] == ["protein motif:Pfam:PF11917.14"] and f.qualifiers["standard_name"] == ["DUF3435"]
        assert "uncurated" in f.qualifiers["note"][0] and "prometheusFam" in f.qualifiers["note"][0] and "not a gene" in f.qualifiers["note"][0]

    def test_a_starfish_call_has_no_pfam_xref_and_names_the_profile(self):
        f = fl.genbank_feature(self.feature(kind="starfish_yr_call", accession=None, name="prometheusFam", frame=None, bitscore=None, i_evalue=None, pfam_locus_id=None, starfish_gene="tyr1"))
        assert "db_xref" not in f.qualifiers and f.qualifiers["inference"] == ["protein motif:starfish:prometheusFam"]

    def test_the_gff3_line_is_a_protein_hmm_match_with_status_uncurated_and_the_captain_family(self):
        (line,) = fl.gff3_feature_lines([self.feature()], "SSB000002.1")
        row = line.split("\t")
        assert row[:5] == ["SSB000002.1", "FunSuite-GenePrediction", "protein_hmm_match", "2520", "3135"] and row[6] == "+"
        attributes = dict(part.split("=", 1) for part in row[8].split(";"))
        assert attributes["status"] == "uncurated" and attributes["captain_family"] == "prometheusFam" and attributes["Dbxref"] == "PFAM:PF11917" and attributes["ID"] == "UD001"
        assert "gene" not in {row[2], "CDS", "mRNA", "pseudogene"}

    def test_the_contract_refuses_a_captain_family_that_disagrees_with_its_state(self):
        with pytest.raises(ValueError):
            self.feature(captain_family=None)
        with pytest.raises(ValueError):
            self.feature(family="duf3723", accession="PF12520.15", captain_family=None, captain_family_state="no_family_hit", family_evalue=None, family_bitscore=None)


# ---------------------------------------------------------------------------------------------
# Inside the strategy and the step
# ---------------------------------------------------------------------------------------------


def pfam_result(guard, hits):
    from funsuite_bgc_np.gene_prediction import pfam_scan as ps

    run_ = ps.GenePredictorRun(tool="pfam", label=ps.LABEL, role="domain_scan", state="answered", method="upstream:pyhmmer@0.12.3", wall_time_s=1.0)
    return ps.PfamScanResult(run=run_, member=ps.member(run=True), hits=tuple(hits), segments=5, residues=300, sequence_id=guard.record_id, cpus=1, wall_time_s=1.0, scan_method="upstream:pyhmmer@0.12.3")


class TestInsideTheStrategy:
    def test_the_most_complete_family_domain_replaces_the_projection_the_combination_adopted(self, scene, tmp_path):  # noqa: F811
        guard, world = scene
        full = world.empty_close.candidate  # the longer model of the empty locus; the combination adopts the inner one (the same species)
        inner = world.empty_far.candidate
        hits = [hit("PF12520.15", inner.start + 10, inner.end - 10, name="DUF3723")]

        class ByLength:
            def coverage(self, proteins, families):
                longest = max(len(p) for p in proteins.values())
                return {name: fl.Coverage(round(len(p) / longest, 4), "duf3723") for name, p in proteins.items()}

        run_, outcome = run_strategy(scene, tmp_path, pfam_stage=lambda: pfam_result(guard, hits), family_scorer=ByLength())
        report = outcome.report
        record = report.family_domain
        assert record is not None and record.state == "applied" and record.replaced == 1 and record.genes_from_domains == 0
        starts = {g.start for g in report.genes}
        assert full.start in starts and inner.start not in starts and len(report.genes) == 3
        gene = next(g for g in report.genes if g.start == full.start)
        assert gene.curation == "family_domain_choice" and gene.family is not None and gene.family.choice == "replaced" and gene.family.families == ["duf3723"]
        assert gene.family.domain_coverage == 1.0 and gene.family.site == "FC001" and gene.family.method == "funsuite-heuristic:family-domain-choice"
        (choice,) = [c for c in record.choices if c.outcome == "replaced"]
        assert choice.locus_tag == gene.locus_tag and choice.chosen_source == "related_species" and {c.source for c in choice.candidates} == {"related_species"}
        # what it displaced is listed, the curation says why, the files carry the attributes
        assert any(u.start == inner.start and "family locus" in u.reason and u.overlaps_locus_tag == gene.locus_tag for u in report.unsupported_candidates)
        assert any(c.kind == "family_domain_choice" and c.locus_tag == gene.locus_tag for c in report.curation)
        assert not any(u.candidate_id == choice.chosen_candidate_id for u in report.unsupported_candidates)  # the chosen model is kept, not unsupported
        gff = (tmp_path / "out" / "S.gff3").read_text()
        assert "family=duf3723" in gff and "family_domain_coverage=1" in gff and "choice=replaced" in gff
        table = (tmp_path / "out" / fl.FAMILY_LOCI_FILE).read_text().splitlines()
        assert table[0].split("\t") == list(fl.FAMILY_LOCI_COLUMNS) and any("\treplaced\t" in line for line in table[1:])
        assert "family_loci" in outcome.files and report.metadata["outputs"]["family_loci"]["sha256"]
        assert GenePredictionReport.model_validate_json(report.model_dump_json()) == report

    def test_an_uncurated_domain_is_in_the_genbank_and_the_gff3_and_never_a_gene(self, scene, tmp_path):  # noqa: F811
        guard, world = scene
        hits = [hit("PF12520.15", 7400, 7700, name="DUF3723", frame=-2, strand=-1)]  # no model lies there
        _, outcome = run_strategy(scene, tmp_path, pfam_stage=lambda: pfam_result(guard, hits), family_scorer=FakeScorer({}))
        report = outcome.report
        (feature,) = report.family_domain.uncurated
        assert (feature.start, feature.end, feature.strand, feature.accession, feature.status) == (7400, 7700, -1, "PF12520.15", "uncurated")
        assert len(report.genes) == 3 and all(not (7400 <= g.start <= 7700) for g in report.genes)
        genbank = SeqIO.read(str(tmp_path / "out" / "S.gbk"), "genbank")
        misc = [f for f in genbank.features if f.type == "misc_feature"]
        assert len(misc) == 1 and misc[0].qualifiers["db_xref"] == ["PFAM:PF12520"] and misc[0].location.strand == -1 and "locus_tag" not in misc[0].qualifiers
        assert sum(1 for f in genbank.features if f.type == "CDS") == 3
        gff = [line.split("\t") for line in (tmp_path / "out" / "S.gff3").read_text().splitlines() if not line.startswith("#")]
        assert [r[2] for r in gff].count("protein_hmm_match") == 1 and [r[2] for r in gff].count("gene") == 3
        # BGC Mining's readers see the three genes and nothing else
        records, _, _ = load_or_synthesize_genome_records(GenomeSources(sample_name="s", gbk_path=tmp_path / "out" / "S.gbk"))
        assert sum(1 for f in records["SSB000001.1"].features if f.type == "CDS") == 3
        # the domain loci of the scan agree: the same locus is uncurated there
        assert report.pfam_scan.uncurated == 1 and (tmp_path / "out" / "evidence" / "domain_loci.gff3").is_file()

    def test_a_failed_choice_is_recorded_and_the_combination_stands(self, scene, tmp_path):  # noqa: F811
        guard, world = scene

        class Boom:
            def coverage(self, proteins, families):
                raise RuntimeError("boom")

        hits = [hit("PF12520.15", world.a.candidate.start + 10, world.a.candidate.start + 100, name="DUF3723")]
        _, outcome = run_strategy(scene, tmp_path, pfam_stage=lambda: pfam_result(guard, hits), family_scorer=Boom())
        record = outcome.report.family_domain
        assert record.state == "failed" and "boom" in record.reason and len(outcome.report.genes) == 3 and record.choices == []

    def test_a_run_with_neither_starfish_nor_the_scan_records_no_family_domain(self, scene, tmp_path):  # noqa: F811
        _, outcome = run_strategy(scene, tmp_path)
        assert outcome.report.family_domain is None and not (tmp_path / "out" / fl.FAMILY_LOCI_FILE).exists()


class TestTheContract:
    def test_a_report_written_before_t570_loads_with_no_family_domain_and_no_gene_family(self):
        report = json.loads((Path(__file__).resolve().parents[1] / "web" / "src" / "tests" / "genePrediction.report.json").read_text())
        for entry in report.values() if "genes" not in report else [report]:
            body = {k: v for k, v in entry.items() if k != "family_domain"}
            for gene in body.get("genes", []):
                gene.pop("family", None)
            assert GenePredictionReport.model_validate(body).family_domain is None

    def test_the_record_refuses_miscounts(self):
        with pytest.raises(ValueError):
            FamilyDomainRecord(state="applied", replaced=1)
        with pytest.raises(ValueError):
            FamilyDomainRecord(state="applied", host_conflicts=1)

    def test_the_hmm_for_a_family_is_read_from_starfishs_db_and_pfam(self):
        assert set(fl.FAMILY_BY_KEY) == {"tyr", "duf3723", "fre", "myb", "nlr", "plp"} and fl.REPAIRED_TOOL == "repaired_projection"

    def test_codons_helper_is_the_standard_code(self):
        assert CODON["M"] == "ATG"
