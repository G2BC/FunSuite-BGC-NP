"""T566: Gene Prediction's related-species ortholog projection (``docs/gene_prediction.md`` §5a; T561 N8 and N9).

The unit tier tests FunSuite's side without the tools: the closeness order on a six-organism table and on the real OrthoDB lineage table, the candidates built from **real miniprot
output** (``fixtures/gene_prediction/real/miniprot_ssb000004_excerpt.gff``: the real program on Starship SSB000004.1), the adoption rules and their tie-breaks, the NCBI fallback (only
when the partition lacks the genus; offline recorded, never a failure) with stand-ins for NCBI and the two programs, and the whole stage inside ``run_combined_strategy`` and
``finish_step`` on a synthetic sequence (the report, the GFF3, the ``/inference``). The real MetaEuk and miniprot of the fallback run in the integration tier and in the live check of the card.
"""

from __future__ import annotations

import csv
import json
import sys
import zipfile
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from funsuite_bgc_np.consolidation.models import (
    CurationRecord,
    GenePredictionReport,
    PredictedGene,
    ProjectedFrom,
    RelatedSpeciesRecord,
)
from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.gene_prediction import miniprot as mp
from funsuite_bgc_np.gene_prediction import related_species as rs
from funsuite_bgc_np.gene_prediction import rescue, strategies as st
from funsuite_bgc_np.gene_prediction.candidates import CandidateSegment, GeneCandidate
from funsuite_bgc_np.gene_prediction.gate import GateModel, GateParameters, GateResult, apply_gate
from funsuite_bgc_np.gene_prediction.candidates import CandidateSegment as Segment  # noqa: F401
from funsuite_bgc_np.gene_prediction.input_guard import check_single_sequence_input
from funsuite_bgc_np.gene_prediction.ncbi_fetch import NcbiUnavailable, Retrieved
from funsuite_bgc_np.gene_prediction.related_species import Organism
from funsuite_bgc_np.gene_prediction.step import finish_step
from funsuite_bgc_np.consolidation.models import HostFetch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gene_prediction_gate_testkit import Genome, coding, orf  # noqa: E402
from gene_prediction_runner_testkit import policy_at_least  # noqa: E402
from test_gene_prediction_combiners import Recorder, limit, ok_run  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
REAL = REPO_ROOT / "tests" / "fixtures" / "gene_prediction" / "real"
METHOD = "upstream:miniprot@0.18-r281"


# ---------------------------------------------------------------------------------------------
# The closeness order
# ---------------------------------------------------------------------------------------------


def organism(org_id: str, species: int, genus: int, family: str, *, name: str | None = None, taxid: int | None = None) -> Organism:
    return Organism(org_id, str(taxid or species), name or f"Organism {org_id}", f"GCA_{org_id}", str(species), str(genus), f"Genus{genus}", family)


@pytest.fixture
def table() -> dict[str, Organism]:
    """Six organisms: two strains of species 100, a second species of genus 10, a species of the same family in another genus, another family, another order."""
    rows = [
        organism("100_0", 100, 10, "Fam A", name="Penicillium alpha"),
        organism("101_0", 100, 10, "Fam A", name="Penicillium alpha strain 2", taxid=101),
        organism("200_0", 200, 10, "Fam A", name="Penicillium beta"),
        organism("300_0", 300, 20, "Fam A", name="Aspergillus gamma"),
        organism("400_0", 400, 30, "Fam B", name="Fusarium delta"),
        organism("500_0", 500, 40, "Fam C", name="Neurospora epsilon"),
    ]
    return {row.org_id: row for row in rows}


class TestTheClosenessOrder:
    def test_the_six_organisms_are_ranked_by_the_lineage_columns(self, table):
        taxon = rs.resolve_input_taxon(100, table)
        assert taxon.ranked and taxon.lineage_source == "organism_table" and (taxon.genus_taxid, taxon.family) == ("10", "Fam A")
        ranks = {org_id: rs.rank_of(row, taxon) for org_id, row in table.items()}
        assert ranks == {"100_0": "same_species", "101_0": "same_species", "200_0": "same_genus", "300_0": "same_family", "400_0": "other", "500_0": "other"}
        assert rs.partition_ranks(table, taxon) == {"same_species": 2, "same_genus": 1, "same_family": 1, "other": 2}
        assert [rs.rank_index(rank) for rank in ranks.values()] == [0, 0, 1, 2, 3, 3]

    def test_a_strain_taxon_is_the_same_species_as_its_species(self, table):
        # 101 is the NCBI taxid of strain 2 (species 100): the species of the input is placed from the row, so strain 1 is the same species too
        taxon = rs.resolve_input_taxon("taxon:101", table)
        assert taxon.taxon_id == 101 and taxon.species_taxid == "100"
        assert rs.rank_of(table["100_0"], taxon) == "same_species"

    def test_a_species_the_table_lacks_is_placed_by_the_taxonomy_never_by_its_name(self, table):
        calls = []

        def lineage_of(taxid: int):
            calls.append(taxid)
            return ("Penicillium zeta", "999", "Genus10", "10", "Fam A")  # a new species of genus 10

        taxon = rs.resolve_input_taxon(999, table, lineage_of=lineage_of)
        assert calls == [999] and taxon.lineage_source == "ncbi_taxonomy" and taxon.species == "Penicillium zeta"
        assert {org_id: rs.rank_of(row, taxon) for org_id, row in table.items()} == {
            "100_0": "same_genus", "101_0": "same_genus", "200_0": "same_genus", "300_0": "same_family", "400_0": "other", "500_0": "other",
        }  # fmt: skip

    def test_no_taxon_is_an_unknown_order_and_every_organism_is_equal(self, table):
        for given in (None, "", "not recorded"):
            taxon = rs.resolve_input_taxon(given, table, lineage_of=lambda taxid: pytest.fail("no lineage is looked up without a taxon"))
            assert not taxon.ranked and "unknown" in taxon.reason
            assert {rs.rank_of(row, taxon) for row in table.values()} == {"unknown"} and {rs.rank_index("unknown")} == {0}
            assert rs.partition_ranks(table, taxon) == {"unknown": 6} and rs.genus_in_partition(table, taxon) is None

    def test_a_taxon_the_taxonomy_cannot_resolve_is_an_unknown_order_with_the_reason(self, table):
        taxon = rs.resolve_input_taxon(123456, table, lineage_of=lambda taxid: None)
        assert not taxon.ranked and "123456" in taxon.reason and taxon.taxon_id == 123456

    def test_the_partition_holds_the_genus_or_it_does_not(self, table):
        assert rs.genus_in_partition(table, rs.resolve_input_taxon(100, table)) is True
        absent = rs.resolve_input_taxon(777, table, lineage_of=lambda taxid: ("Newus novus", "777", "Newus", "55", "Fam A"))
        assert rs.genus_in_partition(table, absent) is False

    def test_the_real_lineage_table_ranks_penicillium_roqueforti(self):
        organisms = rs.read_organisms()
        assert len(organisms) == 1_425
        taxon = rs.resolve_input_taxon(5082, organisms)  # P. roqueforti, the host of Starship SSB000004.1
        assert (taxon.species, taxon.genus, taxon.family) == ("Penicillium roqueforti", "Penicillium", "Aspergillaceae")
        by_rank = rs.partition_ranks(organisms, taxon)
        assert by_rank["same_species"] >= 1 and by_rank["same_genus"] > 50 and sum(by_rank.values()) == 1_425
        assert rs.genus_in_partition(organisms, taxon) is True


class TestTheExactTaxonNameLookup:
    """T595: an input with a name and no taxon id is looked up by its exact scientific name; an unknown or ambiguous name stays ``unknown``."""

    @staticmethod
    def finder(table: dict[str, tuple[int, ...]], asked: list[str] | None = None):
        def find(name: str):
            if asked is not None:
                asked.append(name)
            return table.get(name, ())

        return find

    def test_a_unique_name_is_the_taxon_and_the_record_says_how_it_was_found(self, table):
        asked: list[str] = []
        taxon = rs.resolve_input_taxon(None, table, organism_name="  Penicillium   alpha ", name_finder=self.finder({"Penicillium alpha": (100,)}, asked))
        assert asked == ["Penicillium alpha"]  # white space folded, nothing else changed: no genus-only, no strain, no synonym
        assert (taxon.taxon_id, taxon.taxon_source, taxon.asked_name, taxon.lineage_source) == (100, rs.TAXON_SOURCE_NAME, "Penicillium alpha", "organism_table")
        assert taxon.ranked and rs.rank_of(table["100_0"], taxon) == "same_species" and rs.rank_of(table["200_0"], taxon) == "same_genus"
        assert rs.partition_ranks(table, taxon) == {"same_species": 2, "same_genus": 1, "same_family": 1, "other": 2}

    def test_a_name_the_table_lacks_is_placed_by_the_taxonomy(self, table):
        taxon = rs.resolve_input_taxon(
            None, table, organism_name="Newus novus", name_finder=self.finder({"Newus novus": (777,)}),
            lineage_of=lambda taxid: ("Newus novus", "777", "Newus", "55", "Fam A"),
        )  # fmt: skip
        assert (taxon.taxon_source, taxon.lineage_source, taxon.genus, taxon.family) == (rs.TAXON_SOURCE_NAME, "ncbi_taxonomy", "Newus", "Fam A")

    @pytest.mark.parametrize("found", [(), (100, 200)])
    def test_an_unknown_or_ambiguous_name_stays_unknown_with_the_reason(self, table, found):
        taxon = rs.resolve_input_taxon(
            None, table, organism_name="Penicillium alpha", name_finder=self.finder({"Penicillium alpha": found}),
            lineage_of=lambda taxid: pytest.fail("nothing is placed without one taxon"),
        )  # fmt: skip
        assert taxon.taxon_id is None and not taxon.ranked and taxon.taxon_source == rs.TAXON_SOURCE_NONE and taxon.asked_name == "Penicillium alpha"
        assert ("ambiguous" if found else "no taxon") in taxon.reason
        assert rs.partition_ranks(table, taxon) == {"unknown": 6} and rs.rank_of(table["100_0"], taxon) == rs.UNKNOWN

    def test_a_recorded_taxid_wins_and_the_name_is_never_looked_up(self, table):
        taxon = rs.resolve_input_taxon("taxon:100", table, organism_name="Penicillium beta", name_finder=lambda name: pytest.fail("the record's id is used"))
        assert (taxon.taxon_id, taxon.taxon_source, taxon.asked_name) == (100, rs.TAXON_SOURCE_RECORD, None)

    def test_no_id_and_no_name_is_none(self, table):
        for name in (None, "", "   "):
            taxon = rs.resolve_input_taxon(None, table, organism_name=name, name_finder=lambda n: pytest.fail("no name, no lookup"))
            assert taxon.taxon_source == rs.TAXON_SOURCE_NONE and not taxon.ranked and "no organism name" in taxon.reason

    def test_the_stage_records_the_source_the_name_and_the_note(self, table, tmp_path):
        genome = Genome(3000, seed=9)
        fasta = tmp_path / "in" / "S.fa"
        fasta.parent.mkdir()
        fasta.write_text(">SSB000009.1\n" + genome.sequence + "\n")
        guard = check_single_sequence_input(fasta, 1_192_580)

        def project(**options):
            return rs.project_related_species(guard, tmp_path / "out", kept=[], alignments=[], classes={}, options=rs.RelatedSpeciesOptions(fetcher=FakeFetcher(tmp_path), **options), cpus=1, limit=limit())  # type: ignore[arg-type]

        found = project(organism_name="Penicillium flavigenum", name_finder=lambda name: (254877,)).record
        assert (found.input_taxon_id, found.taxon_source, found.taxon_name, found.taxon_note, found.closeness) == (254877, "name_lookup", "Penicillium flavigenum", None, "ranked")
        assert found.partition_by_rank["same_species"] == 1 and found.partition_genus_present is True and found.ncbi_fallback == "not_needed"
        lost = project(organism_name="Penicillium nothing", name_finder=lambda name: ()).record
        assert (lost.input_taxon_id, lost.taxon_source, lost.taxon_name, lost.closeness) == (None, "none", "Penicillium nothing", "unknown") and "no taxon" in lost.taxon_note
        recorded = project(tax_id=254877, organism_name="Penicillium nothing", name_finder=lambda name: pytest.fail("not asked")).record
        assert (recorded.input_taxon_id, recorded.taxon_source, recorded.taxon_name) == (254877, "record_taxid", None)

    def test_a_report_written_before_t595_still_loads(self):
        old = {"state": "applied", "input_taxon_id": 5082, "taxon_source": "the input record", "closeness": "ranked"}
        record = RelatedSpeciesRecord.model_validate(old)
        assert record.taxon_source == "the input record" and record.taxon_name is None and record.taxon_note is None

    def test_the_policy_is_at_least_1_15(self):
        assert policy_at_least(1, 15, 0)

    @pytest.mark.integration
    def test_the_installed_taxonomy_ranks_penicillium_flavigenum_first_for_ssb000002(self):
        """SSB000002.1 records no taxon id (``Taxonomy-TaxID :: not written``, organism *Penicillium flavigenum*): the exact scientific name of the pinned NCBI Taxonomy gives
        taxon 254877, so the partition's own *P. flavigenum* proteome ranks first. Needs ``funsuite setup --tools taxdump``."""
        from funsuite_bgc_np.taxonomy import TaxonomyNotInstalled

        organisms = rs.read_organisms()
        try:
            taxon = rs.resolve_input_taxon(None, organisms, organism_name="Penicillium flavigenum")
        except TaxonomyNotInstalled as exc:
            pytest.skip(f"the NCBI Taxonomy is not installed: {exc}")
        assert (taxon.taxon_id, taxon.taxon_source) == (254877, "name_lookup")
        first = min(organisms.values(), key=lambda organism: (rs.rank_index(rs.rank_of(organism, taxon)), organism.org_id))
        assert first.name == "Penicillium flavigenum" and rs.rank_of(first, taxon) == "same_species"
        assert rs.resolve_input_taxon(None, organisms, organism_name="Penicillium flavigen").taxon_source == "none"  # a partial name matches nothing


# ---------------------------------------------------------------------------------------------
# The candidates, from real miniprot output
# ---------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def real_alignments():
    alignments = mp.parse_alignments((REAL / "miniprot_ssb000004_excerpt.gff").read_text(encoding="utf-8"))
    classes = {a.alignment_id: mp.classify(a, False, min_coverage=0.8) for a in alignments}
    return alignments, classes


class TestTheCandidatesOfARealRun:
    def test_the_recorded_projected_models_are_reproduced(self, real_alignments):
        """The real miniprot alignments of Starship SSB000004.1 (P. roqueforti): five alignments, three intact and complete, two lesion-flagged and unconfirmed (no candidate)."""
        alignments, classes = real_alignments
        organisms = rs.read_organisms()
        taxon = rs.resolve_input_taxon(5082, organisms)
        candidates, left_out = rs.build_candidates(alignments, classes, rs.orthodb_sources(organisms, taxon), method=METHOD)
        recorded = [
            ("proj:69789_0:0007c0:1", 2453, 2887, -1, "same_genus", "Penicillium soppii", 0.875),
            ("proj:1070780_0:00122d:1", 2453, 3158, -1, "same_family", "Aspergillus affinis", 0.845),
            ("proj:69789_0:0007b7:1", 11146, 15576, 1, "same_genus", "Penicillium soppii", 0.926),
        ]
        assert [(c.candidate.candidate_id, c.candidate.start, c.candidate.end, c.candidate.strand, c.rank, c.origin.organism, round(c.identity, 3)) for c in candidates] == recorded
        assert left_out == 0 and {c.candidate.tool for c in candidates} == {"homology_projected"} and all(c.references == 1 for c in candidates)
        first = candidates[0].provenance()
        assert (first.protein, first.source, first.taxon_id, first.assembly_accession) == ("69789_0:0007c0", "orthodb", "69789", organisms["69789_0"].assembly)
        assert first.method == "funsuite-heuristic:related-species-projection"

    def test_a_protein_that_is_not_an_orthodb_protein_projects_nothing(self, real_alignments):
        alignments, classes = real_alignments
        organisms = rs.read_organisms()
        taxon = rs.resolve_input_taxon(5082, organisms)
        describe = rs.orthodb_sources(organisms, taxon)
        assert describe("P12345") is None and describe("999999999_0:0001") is None  # the light set's accession; an organism the table lacks
        candidates, left_out = rs.build_candidates(alignments, classes, lambda target: None, method=METHOD)
        assert candidates == [] and left_out == 3

    def test_without_a_taxon_the_organisms_are_unranked_and_the_identity_decides(self, real_alignments):
        alignments, classes = real_alignments
        organisms = rs.read_organisms()
        candidates, _ = rs.build_candidates(alignments, classes, rs.orthodb_sources(organisms, rs.resolve_input_taxon(None, organisms)), method=METHOD)
        assert {c.rank for c in candidates} == {"unknown"} and {c.provenance().rank for c in candidates} == {"unknown"}
        ordered = sorted(candidates, key=rs.ProjectedModel.preference)
        assert [c.origin.protein for c in ordered][:1] == ["69789_0:0007b7"]  # the highest identity (0.926) at the same (unknown) rank


def competing_pair(genome: Genome, start: int, *, strand: int = 1) -> tuple[Any, Any]:
    """Two intact models of one locus on the genome: the full ORF and the shorter one that starts at an in-frame ATG 40 codons in (the same stop). Each has ``.candidate``."""
    cds = "ATG" + coding(39, 1) + "ATG" + coding(100, 2) + "TAA"
    full = genome.gene(start, cds, strand=strand, tool="x", gene_id=f"full{start}", candidate_id=f"full{start}")
    candidate = full.candidate
    if strand == 1:
        inner = replace(candidate, candidate_id=f"inner{start}", gene_id=f"inner{start}", start=candidate.start + 120, segments=(CandidateSegment(candidate.start + 120, candidate.end, 0),))
    else:
        inner = replace(candidate, candidate_id=f"inner{start}", gene_id=f"inner{start}", end=candidate.end - 120, segments=(CandidateSegment(candidate.start, candidate.end - 120, 0),))
    return full, SimpleNamespace(candidate=inner)


# ---------------------------------------------------------------------------------------------
# The adoption rules
# ---------------------------------------------------------------------------------------------


def projected(identifier: str, start: int, codons: int, *, rank: str = "same_genus", identity: float = 0.8, strand: int = 1, protein: str | None = None, references: int = 1) -> rs.ProjectedModel:
    end = start + 3 * (codons + 2) - 1
    candidate = GeneCandidate(
        tool=rs.PROJECTED_TOOL, method=METHOD, candidate_id=identifier, gene_id=identifier, seqid="S", start=start, end=end, strand=strand, segments=(CandidateSegment(start, end, 0),)
    )
    origin = rs.ProteinSource(protein or f"P_{identifier}", "orthodb", f"Organism of {identifier}", "1", "GCA_1.1", rank)
    return rs.ProjectedModel(candidate, origin, identity, 0.95, references, f"{origin.protein}:1")


def pass_gate(candidates, sequence, params):
    """A gate that keeps every candidate (the models' translations are not under test here)."""
    return GateResult(kept=tuple(GateModel(c, "M", "0" * 64, 1, False, False, (), 0) for c in candidates), rejected=())


def kept_model(start: int, codons: int, strand: int = 1, tool: str = "geneml") -> rescue.Contender:
    end = start + 3 * (codons + 2) - 1
    candidate = GeneCandidate(tool=tool, method=f"upstream:{tool}@1", candidate_id=f"{tool}-{start}", gene_id=f"{tool}{start}", seqid="S", start=start, end=end, strand=strand, segments=(CandidateSegment(start, end, 0),))
    return rescue.contender_of(GateModel(candidate, "M", "0" * 64, 1, False, False, (), 0), 0)


def choose(models, kept=(), gate=pass_gate):
    return rs.choose(models, list(kept), "A" * 5000, GateParameters.from_defaults(), gate=gate)


def fates(choice) -> dict[str, str]:
    return {d.model.candidate.candidate_id: d.decision for d in choice.decisions}


class TestTheAdoption:
    def test_the_closest_rank_wins_over_a_higher_identity(self):
        near, far = projected("near", 100, 90, rank="same_species", identity=0.55), projected("far", 100, 90, rank="same_family", identity=0.97)
        choice = choose([far, near])
        assert fates(choice) == {"near": "adopted", "far": "lost_to_adopted"} and [d.model.candidate.candidate_id for d in choice.adopted] == ["near"]
        lost = next(d for d in choice.decisions if d.decision == "lost_to_adopted")
        assert lost.overlaps == "near" and "better projected model" in lost.reason

    def test_within_a_rank_the_higher_identity_then_the_longer_cds_then_the_lower_start_then_the_id(self):
        # identity
        assert fates(choose([projected("low", 100, 90, identity=0.7), projected("high", 100, 90, identity=0.8)]))["high"] == "adopted"
        # equal identity: the longer CDS (the two overlap: same strand, shared bases)
        assert fates(choose([projected("short", 100, 80), projected("long", 100, 100)]))["long"] == "adopted"
        # equal identity and length: the lower start
        both = choose([projected("later", 130, 90), projected("earlier", 100, 90)])
        assert fates(both) == {"later": "lost_to_adopted", "earlier": "adopted"}
        # nothing else differs: the candidate id decides, so the answer never depends on the order the models arrive in
        for order in ([projected("b", 100, 90), projected("a", 100, 90)], [projected("a", 100, 90), projected("b", 100, 90)]):
            assert fates(choose(order)) == {"a": "adopted", "b": "lost_to_adopted"}

    def test_models_that_do_not_overlap_are_all_adopted_and_an_unknown_order_is_equal(self):
        models = [projected(f"u{i}", 100 + 600 * i, 90, rank="unknown", identity=0.5 + i / 10) for i in range(3)]
        choice = choose(models)
        assert [d.model.candidate.candidate_id for d in choice.adopted] == ["u2", "u1", "u0"]  # adoption order is the preference order (identity at an equal rank)
        assert choice.empty_loci == 3 and set(fates(choice).values()) == {"adopted"}

    def test_a_candidate_that_overlaps_a_kept_model_is_protein_evidence_only(self):
        kept = [kept_model(100, 90)]
        over = projected("over", 130, 120, rank="same_species", identity=0.99)  # closer and better than anything, and the kept model stays
        elsewhere = projected("elsewhere", 1000, 90)
        choice = choose([over, elsewhere], kept)
        assert fates(choice) == {"over": "evidence_only", "elsewhere": "adopted"}
        evidence = next(d for d in choice.decisions if d.decision == "evidence_only")
        assert evidence.overlaps == "geneml geneml-100" and "protein evidence only" in evidence.reason and choice.empty_loci == 1

    def test_the_other_strand_and_an_intron_are_not_an_overlap(self):
        kept = [kept_model(100, 90, strand=1)]
        antisense = projected("anti", 100, 90, strand=-1)
        assert fates(choose([antisense], kept)) == {"anti": "adopted"}  # the gate's own rule: an overlap is a shared coding base on one strand

    def test_a_candidate_the_gate_rejects_is_listed_with_the_rule_and_never_adopted(self, monkeypatch):
        genome = Genome(3000, seed=9)
        good = genome.gene(200, orf(100, seed=4), tool=rs.PROJECTED_TOOL, gene_id="good", candidate_id="proj:good")
        no_stop = genome.gene(1500, orf(100, seed=5, stop=""), tool=rs.PROJECTED_TOOL, gene_id="bad", candidate_id="proj:bad")
        origin = rs.ProteinSource("P1", "orthodb", "Organism", "1", None, "same_genus")
        models = [rs.ProjectedModel(p.candidate, origin, 0.9, 0.95, 1, "P1:1") for p in (good, no_stop)]
        choice = rs.choose(models, [], genome.sequence, GateParameters.from_defaults())
        assert fates(choice) == {"proj:good": "adopted", "proj:bad": "rejected_by_gate"}
        assert [(r.tool, r.candidate_id) for r in choice.rejected] == [(rs.PROJECTED_TOOL, "proj:bad")]
        rejected = next(d for d in choice.decisions if d.decision == "rejected_by_gate")
        assert choice.rejected[0].rule in rejected.reason and choice.adopted[0].gated is not None

    def test_every_candidate_is_gated_on_its_own_so_the_closeness_order_beats_the_longer_cds(self):
        """The gate resolves overlaps within one tool by the longer CDS: gating all the candidates together would let a distant, longer model displace the closest one."""
        genome = Genome(3000, seed=9)
        full, inner = competing_pair(genome, 200)
        near = rs.ProjectedModel(inner.candidate, rs.ProteinSource("PN", "orthodb", "Near", "1", None, "same_species"), 0.6, 0.9, 1, "PN:1")
        far = rs.ProjectedModel(full.candidate, rs.ProteinSource("PF", "orthodb", "Far", "2", None, "other"), 0.9, 0.9, 1, "PF:1")
        for candidate in (full.candidate, inner.candidate):
            assert apply_gate([candidate], genome.sequence, GateParameters.from_defaults()).kept  # both are intact models
        together = apply_gate([full.candidate, inner.candidate], genome.sequence, GateParameters.from_defaults())
        assert [m.candidate.candidate_id for m in together.kept] == ["full200"]  # the gate alone would have kept the longer one
        choice = rs.choose([near, far], [], genome.sequence, GateParameters.from_defaults())
        assert [d.model.candidate.candidate_id for d in choice.adopted] == [inner.candidate.candidate_id] and fates(choice)[full.candidate.candidate_id] == "lost_to_adopted"


# ---------------------------------------------------------------------------------------------
# The NCBI fallback
# ---------------------------------------------------------------------------------------------


def report(accession: str, species_taxid: int, name: str, *, category: str | None = None, release: str = "2020-01-01", paired: str | None = None, annotated: bool = True) -> dict[str, Any]:
    return {
        "accession": accession,
        "paired_accession": paired,
        "source_database": "SOURCE_DATABASE_REFSEQ" if accession.startswith("GCF_") else "SOURCE_DATABASE_GENBANK",
        "organism": {"tax_id": species_taxid, "organism_name": name},
        "assembly_info": {"refseq_category": category} if category else {},
        "annotation_info": {"release_date": release} if annotated else None,
    }


class FakeFetcher:
    """A stand-in for :class:`~funsuite_bgc_np.gene_prediction.ncbi_fetch.NcbiFetcher`: answers ``taxon_reports`` by name and ``protein_package`` with a ZIP built by the test."""

    def __init__(self, tmp_path: Path, reports: dict[str, list[dict[str, Any]]] | None = None, *, offline: bool = False, error: Exception | None = None, proteins: dict[str, str] | None = None) -> None:
        self.reports = reports or {}
        self.offline = offline
        self.error = error
        self.proteins = proteins or {}
        self.tmp_path = tmp_path
        self.fetches: list[HostFetch] = []
        self.asked: list[tuple[str, str]] = []

    def taxon_reports(self, name: str):
        self.asked.append(("taxon_reports", name))
        if self.error is not None:
            raise self.error
        self.fetches.append(HostFetch(url=f"https://example.invalid/taxon/{name}", cached=self.offline, kind="taxon_reports", accession=name))
        return self.reports.get(name, [])

    def protein_package(self, accession: str) -> Retrieved:
        self.asked.append(("protein_package", accession))
        path = self.tmp_path / f"{accession}.zip"
        with zipfile.ZipFile(path, "w") as bundle:
            bundle.writestr(f"ncbi_dataset/data/{accession}/protein.faa", self.proteins.get(accession, ""))
        fetch = HostFetch(url=f"https://example.invalid/{accession}", cached=False, kind="protein_package", accession=accession)
        self.fetches.append(fetch)
        return Retrieved(path, fetch)


def genus_taxon() -> rs.InputTaxon:
    return rs.InputTaxon(5555, "record_taxid", None, "ncbi_taxonomy", "Newus novus", "5555", "Newus", "55", "Fam A")


class TestTheNcbiFallbackChoice:
    def test_the_nearest_annotated_assemblies_are_chosen_by_the_rules_of_the_card(self, tmp_path):
        reports = {
            "Newus": [
                report("GCA_000000010.1", 9001, "Newus b", release="2024-01-01"),
                report("GCF_000000011.1", 9002, "Newus c", release="2019-01-01"),  # RefSeq, no category
                report("GCF_000000012.1", 9003, "Newus d", category="reference genome", release="2018-01-01"),
                report("GCF_000000013.1", 9004, "Newus e", release="2023-06-01"),  # RefSeq, newer than c
                report("GCA_000000014.1", 9005, "Newus f", paired="GCF_000000013.1"),  # a GenBank assembly whose RefSeq pair is listed: left out
                report("GCA_000000015.1", 9006, "Newus g", annotated=False),  # no annotation
            ],
            "Fam A": [report("GCF_000000099.1", 9100, "Othergenus h")],
        }
        choices = rs.choose_assemblies(FakeFetcher(tmp_path, reports), genus_taxon())
        assert [c.accession for c in choices] == ["GCF_000000012.1", "GCF_000000013.1", "GCF_000000011.1"]  # reference first, then the newest RefSeq, then the older one; at most 3
        assert {c.level for c in choices} == {"genus"} and {c.rank for c in choices} == {"same_genus"}

    def test_the_family_fills_what_the_genus_cannot(self, tmp_path):
        reports = {"Newus": [report("GCF_000000011.1", 9002, "Newus c")], "Fam A": [report("GCF_000000099.1", 9100, "Othergenus h"), report("GCF_000000011.1", 9002, "Newus c")]}
        fetcher = FakeFetcher(tmp_path, reports)
        choices = rs.choose_assemblies(fetcher, genus_taxon())
        assert [(c.accession, c.level, c.rank) for c in choices] == [("GCF_000000011.1", "genus", "same_genus"), ("GCF_000000099.1", "family", "same_family")]
        assert fetcher.asked == [("taxon_reports", "Newus"), ("taxon_reports", "Fam A")]

    def test_the_same_species_comes_first_in_its_level(self, tmp_path):
        reports = {"Newus": [report("GCF_000000011.1", 9002, "Newus c", category="reference genome"), report("GCA_000000010.1", 5555, "Newus novus", release="2010-01-01")]}
        choices = rs.choose_assemblies(FakeFetcher(tmp_path, reports), genus_taxon())
        assert [(c.accession, c.rank) for c in choices][0] == ("GCA_000000010.1", "same_species")


def clean_taxon_options(tmp_path, fetcher, *, tax_id: Any = 5555, lineage=("Newus novus", "5555", "Newus", "55", "Fam A")):
    return rs.RelatedSpeciesOptions(offline=fetcher.offline, fetcher=fetcher, tax_id=tax_id, lineage_of=lambda taxid: lineage)  # type: ignore[arg-type]


@pytest.fixture
def guard(tmp_path):
    genome = Genome(3000, seed=9)
    fasta = tmp_path / "in" / "S.fa"
    fasta.parent.mkdir()
    fasta.write_text(">SSB000009.1\n" + genome.sequence + "\n")
    result = check_single_sequence_input(fasta, 1_192_580)
    assert result.accepted
    return result


class TestTheStage:
    def _project(self, guard, tmp_path, options, **kwargs):
        return rs.project_related_species(guard, tmp_path / "out", kept=[], alignments=[], classes={}, options=options, cpus=1, limit=limit(), **kwargs)

    def test_the_fallback_is_used_only_when_the_partition_lacks_the_genus(self, guard, tmp_path, monkeypatch):
        organisms = rs.read_organisms()
        genus_of_a_listed_organism = next(iter(organisms.values()))
        # 1. the genus is in the partition: NCBI is never asked
        fetcher = FakeFetcher(tmp_path)
        listed = rs.RelatedSpeciesOptions(fetcher=fetcher, tax_id=genus_of_a_listed_organism.species_taxid)  # type: ignore[arg-type]
        outcome = self._project(guard, tmp_path, listed)
        assert fetcher.asked == [] and outcome.record.ncbi_fallback == "not_needed" and outcome.record.partition_genus_present is True
        # 2. no taxon: the genus is not known, so the partition cannot be said to lack it: NCBI is never asked
        fetcher = FakeFetcher(tmp_path)
        outcome = self._project(guard, tmp_path, rs.RelatedSpeciesOptions(fetcher=fetcher))  # type: ignore[arg-type]
        assert fetcher.asked == [] and outcome.record.ncbi_fallback == "not_applicable" and outcome.record.closeness == "unknown" and outcome.record.partition_genus_present is None
        # 3. the genus is not in the partition: the fallback is tried (here NCBI lists nothing)
        fetcher = FakeFetcher(tmp_path)
        outcome = self._project(guard, tmp_path, clean_taxon_options(tmp_path, fetcher))
        assert [name for what, name in fetcher.asked] == ["Newus", "Fam A"] and outcome.record.ncbi_fallback == "no_assemblies" and outcome.record.partition_genus_present is False
        assert outcome.run.state == "answered" and outcome.record.state == "applied" and outcome.record.closeness == "ranked"

    def test_an_offline_run_without_the_fallback_is_recorded_not_failed(self, guard, tmp_path):
        fetcher = FakeFetcher(tmp_path, offline=True, error=NcbiUnavailable("offline: the taxon_reports of Newus is not in the cache"))
        outcome = self._project(guard, tmp_path, clean_taxon_options(tmp_path, fetcher))
        record = outcome.record
        assert record.ncbi_fallback == "unavailable" and "not in the cache" in record.fallback_reason and record.offline is True
        assert outcome.run.state == "answered" and outcome.run.reasons == [] and record.state == "applied"

    def test_an_online_failure_of_the_fallback_is_loud_the_run_record_fails_and_the_partition_still_projects(self, guard, tmp_path):
        fetcher = FakeFetcher(tmp_path, error=NcbiUnavailable("the taxon_reports of Newus could not be fetched from NCBI: HTTP 503"))
        outcome = self._project(guard, tmp_path, clean_taxon_options(tmp_path, fetcher))
        assert outcome.run.state == "failed" and "HTTP 503" in outcome.run.reasons[0].reason and outcome.record.ncbi_fallback == "unavailable"
        assert outcome.record.state == "applied"  # the stage ran; the projections of the partition are adopted

    def test_the_fetched_proteomes_are_written_once_with_their_sources(self, tmp_path):
        proteins = {
            "GCF_000000011.1": ">XP_000001.1 hypothetical protein [Newus c]\nMAAA\nGGG\n>XP_000002.1 other\nMKK\n",
            "GCF_000000012.1": ">XP_000002.1 the same accession\nMZZ\n>KAI0000003.1 x\nMLL\n>bad|id\nMXX\n",
        }
        fetcher = FakeFetcher(tmp_path, proteins=proteins)
        choices = [rs.AssemblyChoice(report("GCF_000000011.1", 9002, "Newus c"), "genus", "same_genus"), rs.AssemblyChoice(report("GCF_000000012.1", 9003, "Newus d"), "genus", "same_genus")]
        fasta, fetched, sources = rs.fetch_proteomes(fetcher, choices, tmp_path / "ncbi.faa")
        assert fasta.read_text() == ">XP_000001.1\nMAAA\nGGG\n>XP_000002.1\nMKK\n>KAI0000003.1\nMLL\n"
        assert [(f.proteins, f.duplicates) for f in fetched] == [(2, 0), (1, 1)]  # the repeat of an accession is counted and left out; an id with a bar (MetaEuk cannot carry it) is left out
        assert sources["XP_000001.1"].assembly == "GCF_000000011.1" and sources["KAI0000003.1"].organism == "Newus d" and sources["XP_000002.1"].rank == "same_genus"
        assert {s.source for s in sources.values()} == {"ncbi"}

    def test_a_fetched_protein_projects_like_an_orthodb_one_and_the_record_names_the_assemblies(self, tmp_path, monkeypatch):
        genome = Genome(3000, seed=9)
        placed = genome.gene(300, orf(100, seed=4), tool="x", gene_id="g", candidate_id="c")
        fasta = tmp_path / "in" / "S.fa"
        fasta.parent.mkdir()
        fasta.write_text(">SSB000009.1\n" + genome.sequence + "\n")
        guard = check_single_sequence_input(fasta, 1_192_580)
        alignment = alignment_of(placed, "XP_000001.1", identity=0.83)
        reports = {"Newus": [report("GCF_000000011.1", 9002, "Newus c", release="2021-02-03")]}
        fetcher = FakeFetcher(tmp_path, reports, proteins={"GCF_000000011.1": ">XP_000001.1 x\nMAAA\n"})
        searched = rs.FetchedSearch((alignment,), {alignment.alignment_id: "intact"}, {"metaeuk": ["metaeuk"], "miniprot_align": ["miniprot"]}, targets_selected=1, calls=3)
        seen = []
        monkeypatch.setattr(rs, "search_fetched_proteins", lambda *a, **k: seen.append(a[2].read_text()) or searched)
        outcome = rs.project_related_species(guard, tmp_path / "out", kept=[], alignments=[], classes={}, options=clean_taxon_options(tmp_path, fetcher), cpus=1, limit=limit())
        record = outcome.record
        assert seen == [">XP_000001.1\nMAAA\n"]  # MetaEuk's database is made from the fetched proteins alone
        assert record.ncbi_fallback == "used" and [f.accession for f in record.fallbacks] == ["GCF_000000011.1"] and record.fallbacks[0].annotation_release == "2021-02-03"
        assert record.fallbacks[0].annotation_source == "refseq" and record.fallbacks[0].proteins == 1 and record.candidates == 1 and record.adopted == 1
        assert [f.kind for f in record.fetches] == ["taxon_reports", "taxon_reports", "protein_package"] and record.parameters["miniprot_alignments_fetched"] == 1
        assert outcome.run.argv == ["miniprot"] and outcome.run.state == "answered" and record.adopted_by_rank == {"same_genus": 1}
        gene = outcome.adopted[0].model.provenance()
        assert (gene.protein, gene.source, gene.assembly_accession, gene.organism, gene.rank) == ("XP_000001.1", "ncbi", "GCF_000000011.1", "Newus c", "same_genus")


# ---------------------------------------------------------------------------------------------
# The stage inside the strategy and the step
# ---------------------------------------------------------------------------------------------


def alignment_of(placed, target: str, *, identity: float = 0.9, rank: int = 1) -> mp.MiniprotAlignment:
    """The miniprot alignment of a placed gene: its CDS as the exons, complete (starts at an ATG, stop codon included)."""
    candidate = placed.candidate
    exons = tuple(mp.AlignedExon(s.start, s.end, s.phase or 0, identity, 500, 1, 100) for s in candidate.segments)
    stop = (candidate.end - 2, candidate.end) if candidate.strand == 1 else (candidate.start, candidate.start + 2)
    return mp.MiniprotAlignment(
        alignment_id=f"{target}:{rank}", target_id=target, rank=rank, contig=candidate.seqid, strand=candidate.strand, start=candidate.start, end=candidate.end, identity=identity,
        positive=identity, query_length=100, query_start=0, query_end=100, frameshifts=0, stops=0, start_distance=0, stop_distance=0, score=500, cigar="", paf_start=candidate.start - 1,
        paf_end=candidate.end - 3, exons=exons, stop_codon=stop,
    )  # fmt: skip


@pytest.fixture
def scene(tmp_path, monkeypatch):
    """A synthetic sequence with one gene the predictors found (A), and the projections of OrthoDB proteins of Penicillium organisms: one over A, two competing in an empty locus and
    one in another. The predictors, MetaEuk, miniprot and TSEBRA are stand-ins; the projection stage, the gate and the step are real."""
    from funsuite_bgc_np.gene_prediction import annevo as annevo_module

    organisms = rs.read_organisms()
    species = next(row for row in organisms.values() if row.name == "Penicillium roqueforti")
    genus_mates = [row for row in organisms.values() if row.genus_taxid == species.genus_taxid and row.org_id != species.org_id]
    family_mate = next(row for row in organisms.values() if row.genus_taxid != species.genus_taxid and row.family == species.family)
    near, other = genus_mates[0], genus_mates[1]

    genome = Genome(9000, seed=21)
    a = genome.gene(300, orf(120, seed=3), tool="geneml", gene_id="geneml300", candidate_id="geneml-300")
    over_a = SimpleNamespace(candidate=replace(a.candidate, start=a.candidate.start + 90, segments=(CandidateSegment(a.candidate.start + 90, a.candidate.end, 0),)))  # a shorter model of A's locus
    empty_close, empty_far = competing_pair(genome, 3000)  # two intact models of one empty locus: `empty_far` (the inner one) comes from the closer relative
    lone = genome.gene(6000, orf(90, seed=8), tool="x", gene_id="w", candidate_id="w", strand=-1)
    fasta = tmp_path / "in" / "S.fa"
    fasta.parent.mkdir()
    fasta.write_text(">SSB000001.1\n" + genome.sequence + "\n")
    guard = check_single_sequence_input(fasta, 1_192_580)
    assert guard.accepted

    alignments = [
        alignment_of(over_a, f"{near.org_id}:00000a", identity=0.99),
        alignment_of(empty_far, f"{species.org_id}:00000b", identity=0.95),  # the same species: the closest, although its identity is the lower
        alignment_of(empty_close, f"{near.org_id}:00000c", identity=0.97),
        alignment_of(lone, f"{family_mate.org_id}:00000d", identity=0.7),
    ]
    classes = {x.alignment_id: "intact" for x in alignments}

    def runner(tool):
        def run(guard_, output_dir, *, cpus, limit, required):
            from funsuite_bgc_np.gene_prediction.runner import PredictorResult

            candidates = (a.candidate,) if tool == "geneml" else ()
            return PredictorResult(run=ok_run(tool, tool, genes_called=len(candidates)), candidates=candidates, transcripts=len(candidates), genes=len(candidates))

        return run

    for tool in st.PREDICTOR_RUNNERS:
        monkeypatch.setitem(st.PREDICTOR_RUNNERS, tool, runner(tool))
    monkeypatch.setattr(annevo_module, "annevo_opted_out", lambda: False)
    monkeypatch.setattr(st, "annevo_opted_out", lambda: False)

    class Metaeuk:
        answered = True
        reason = ""
        run = ok_run("metaeuk", "MetaEuk", "protein_evidence", parameters={"calls": 4, "predictions": 1, "preselected_orthodb_proteins": 4})
        files = {}

    class Miniprot:
        answered = True
        reason = ""
        run = ok_run("miniprot", "miniprot", "protein_evidence", parameters={"alignments": 4, "alignments_by_class": {"intact": 4}, "lesions": {"calls": []}})
        candidates = ()
        lesion_alignments = ()
        files = {}

    Miniprot.alignments = tuple(alignments)
    Miniprot.classes = classes
    monkeypatch.setattr(st, "run_metaeuk_search", lambda *a, **k: Metaeuk)
    monkeypatch.setattr(st, "run_miniprot", lambda *a, **k: Miniprot)

    def fake_tsebra(models_by_tool, hints, **k):
        from funsuite_bgc_np.gene_prediction import combine_tsebra as tse

        selected = (tse.SelectedTranscript("geneml", "geneml-300", "geneml.1", "g"),)
        return tse.TsebraResult(run=ok_run("tsebra", "TSEBRA", "consensus", genes_called=1, required=True), selected=selected, scores={})

    monkeypatch.setattr(st, "run_tsebra", fake_tsebra)
    return guard, SimpleNamespace(species=species, near=near, other=other, family=family_mate, a=a, empty_close=empty_close, empty_far=empty_far, lone=lone)


def run_strategy(scene, tmp_path, **kwargs):
    guard, world = scene
    options = rs.RelatedSpeciesOptions(tax_id=5082, offline=True)  # P. roqueforti: in the table, so no taxonomy and no NCBI
    run = st.run_combined_strategy("combined", guard, tmp_path / "out", cpus=1, limit_for=lambda tool: limit(), related_species=options, **kwargs)
    outcome = finish_step(
        guard, tmp_path / "out", sample_id="S", strategy="combined", members=run.members, runs=run.runs, candidates=run.candidates, labels=st.PREDICTOR_LABELS,
        lesions=run.lesions, host=run.host, pfam=run.pfam, combination=run.combination,
    )  # fmt: skip
    return run, outcome


class TestTheStageInTheStrategy:
    def test_a_projected_gene_fills_each_empty_locus_with_the_closest_relative_and_names_its_protein(self, scene, tmp_path):
        guard, world = scene
        run, outcome = run_strategy(scene, tmp_path)
        report = outcome.report
        projected_genes = [g for g in report.genes if g.curation == "homology_projected"]
        assert len(report.genes) == 3 and len(projected_genes) == 2
        by_start = {g.start: g for g in projected_genes}
        # the empty locus with two competing models: the one of the same species wins although its identity (0.95) is the lower of the two
        winner = by_start[world.empty_far.candidate.start]
        assert winner.projected_from.rank == "same_species" and winner.projected_from.protein.startswith(world.species.org_id) and winner.projected_from.organism == world.species.name
        assert winner.projected_from.source == "orthodb" and winner.projected_from.taxon_id == world.species.taxid and winner.projected_from.identity == 0.95
        lone = by_start[world.lone.candidate.start]
        assert lone.projected_from.rank == "same_family" and lone.strand == -1 and lone.sources[0].tool == "homology_projected" and lone.sources[0].method == METHOD
        assert lone.support.protein_alignments_intact == 1 and lone.support.predictors_agreeing == 0 and lone.flags == []
        # the gene the predictors found is untouched, and the projection over it is protein evidence only
        kept = next(g for g in report.genes if g.curation is None)
        assert (kept.start, kept.end) == (world.a.candidate.start, world.a.candidate.end) and kept.projected_from is None

    def test_the_record_counts_what_was_adopted_rejected_and_kept_as_evidence(self, scene, tmp_path):
        run, outcome = run_strategy(scene, tmp_path)
        record = outcome.report.related_species
        assert isinstance(record, RelatedSpeciesRecord) and record.state == "applied" and record.closeness == "ranked" and record.input_taxon_id == 5082
        assert (record.candidates, record.evidence_only, record.empty_loci, record.adopted, record.lost_to_adopted, record.gate_rejected) == (4, 1, 3, 2, 1, 0)
        assert record.candidates_by_rank == {"same_species": 1, "same_genus": 2, "same_family": 1} and record.adopted_by_rank == {"same_species": 1, "same_family": 1}
        assert record.partition_genus_present is True and record.ncbi_fallback == "not_needed" and record.fetches == [] and record.offline is True
        assert record.partition_by_rank["same_species"] >= 1
        assert outcome.report.metadata["combination"]["slots"]["projection"] == "applied" and outcome.report.metadata["combination"]["projection"]["adopted"] == 2
        projection = next(r for r in outcome.report.predictors if r.tool == "projection")
        assert projection.role == "projection" and projection.state == "answered" and projection.genes_called == 2 and projection.method == "funsuite-heuristic:related-species-projection"
        assert outcome.report.step_status is not None and outcome.report.step_status.level == "complete"

    def test_each_adoption_is_a_curation_record_with_the_reason_and_the_protein(self, scene, tmp_path):
        guard, world = scene
        run, outcome = run_strategy(scene, tmp_path)
        records = [r for r in outcome.report.curation if r.kind == "homology_projected"]
        assert len(records) == 2 and all(r.locus_tag and r.projected_from and r.method == "funsuite-heuristic:related-species-projection" for r in records)
        genes = {g.locus_tag: g for g in outcome.report.genes}
        for item in records:
            assert genes[item.locus_tag].projected_from == item.projected_from and "no model of the run holds" in item.reason and item.projected_from.protein in item.reason
            assert (item.start, item.end) == (genes[item.locus_tag].start, genes[item.locus_tag].end)
            # T767: the count is the gene's support, made by the same function as every kept gene's: the shorter model of the empty locus is also backed by the longer model's alignment
            assert item.intact_alignments == genes[item.locus_tag].support.protein_alignments_intact == (2 if item.start == world.empty_far.candidate.start else 1)

    def test_the_files_say_it_on_every_line_and_in_the_inference(self, scene, tmp_path):
        run, outcome = run_strategy(scene, tmp_path)
        out = tmp_path / "out"
        gff = (out / "S.gff3").read_text().splitlines()
        tagged = [line for line in gff if "curation=homology_projected" in line]
        assert len(tagged) == 6  # a gene, an mRNA and a CDS line for each of the two genes
        assert all("projected_protein=" in line and "projected_organism=" in line and "projected_rank=" in line for line in tagged)
        cds = [line for line in tagged if "\tCDS\t" in line]
        assert all("inference=similar%20to%20AA%20sequence:OrthoDB:" in line or "inference=similar to AA sequence:OrthoDB:" in line for line in cds), cds
        assert not any("ab initio" in line for line in tagged)
        genbank = (out / "S.gbk").read_text()
        assert "similar to AA sequence:OrthoDB:" in genbank and "ab initio prediction:geneML" in genbank  # the predictors' gene keeps its own inference

    def test_the_table_lists_every_projected_candidate_and_its_fate(self, scene, tmp_path):
        run, outcome = run_strategy(scene, tmp_path)
        rows = list(csv.DictReader((tmp_path / "out" / "candidates" / "projection.tsv").open(), delimiter="\t"))
        assert sorted(r["decision"] for r in rows) == ["adopted", "adopted", "evidence_only", "lost_to_adopted"]
        assert {r["source"] for r in rows} == {"orthodb"} and all(r["protein"] and r["organism"] and r["rank"] for r in rows)
        assert "projection" in outcome.report.metadata["outputs"]

    def test_no_projected_model_overlaps_another_kept_model(self, scene, tmp_path):
        run, outcome = run_strategy(scene, tmp_path)
        kept = [rescue.make_footprint([(s.start, s.end) for s in g.segments], g.strand, g.codon_start - 1) for g in outcome.report.genes]
        for index, left in enumerate(kept):
            for right in kept[index + 1 :]:
                assert not rescue.overlaps(left, right)

    def test_a_caller_that_does_not_ask_records_it_and_changes_nothing(self, scene, tmp_path):
        guard, world = scene
        run = st.run_combined_strategy("combined", guard, tmp_path / "out", cpus=1, limit_for=lambda tool: limit())
        projection = next(r for r in run.runs if r.tool == "projection")
        assert projection.state == "not_requested" and "did not ask" in projection.reasons[0].reason and run.combination.related_species is None
        assert len(run.candidates) == 1 and run.metadata["slots"]["projection"] == "not_requested"

    def test_the_projection_stage_is_announced_between_the_selection_and_the_gate(self, scene, tmp_path):
        guard, _ = scene
        progress = Recorder()
        st.run_combined_strategy("combined", guard, tmp_path / "out", cpus=1, limit_for=lambda tool: limit(), progress=progress, related_species=rs.RelatedSpeciesOptions(tax_id=5082, offline=True))
        begins = [name.split()[0] for kind, name in progress.lines if kind == "begin"]
        assert begins[-2:] == ["Selection", "Related-species"]
        assert st.stage_count("combined", host_requested=False) == st.stage_count("combined", host_requested=False, projection_requested=False) + 1

    def test_a_failed_consensus_projects_nothing_and_says_why(self, scene, tmp_path, monkeypatch):
        from funsuite_bgc_np.consolidation.models import GenePredictorRun
        from funsuite_bgc_np.gene_prediction import combine_tsebra as tse

        monkeypatch.setattr(
            st, "run_tsebra",
            lambda *a, **k: tse.TsebraResult(run=GenePredictorRun(tool="tsebra", label="TSEBRA", role="consensus", state="failed", required=True, reasons=[{"reason": "boom", "count": 1}])),
        )  # fmt: skip
        guard, _ = scene
        run = st.run_combined_strategy("combined", guard, tmp_path / "out", cpus=1, limit_for=lambda tool: limit(), related_species=rs.RelatedSpeciesOptions(tax_id=5082, offline=True))
        assert run.combination.related_species.state == "skipped" and "consensus failed" in run.combination.related_species.reason and run.candidates == ()


# ---------------------------------------------------------------------------------------------
# The contract
# ---------------------------------------------------------------------------------------------


class TestTheContract:
    def test_the_policy_is_at_least_1_14(self):
        assert policy_at_least(1, 14, 0)
        settings = TOOL_DEFAULTS["gene_prediction"]["projection"]
        assert settings["ncbi_max_assemblies"] == 3 and settings["ncbi_levels"] == ["genus", "family"]
        assert settings["adoption_order"] == ["closeness_rank", "identity_desc", "cds_length_desc", "start_asc"]

    def test_the_tool_id_the_files_read_is_the_projections(self):
        from funsuite_bgc_np.gene_prediction import outputs

        assert outputs.PROJECTED_TOOL == rs.PROJECTED_TOOL == "homology_projected"

    def test_a_report_and_a_gene_written_before_the_projection_still_load(self):
        gene = PredictedGene.model_validate(
            {"locus_tag": "X_g00010", "start": 1, "end": 30, "strand": 1, "segments": [{"start": 1, "end": 30, "phase": 0}], "protein_key": "0" * 64}
        )
        assert gene.projected_from is None
        record = CurationRecord.model_validate({"kind": "homology_projected", "start": 1, "end": 30, "strand": 1})
        assert record.projected_from is None

    def test_the_closed_vocabularies_are_the_ones_the_code_writes(self):
        from typing import get_args

        from funsuite_bgc_np.consolidation import models

        assert set(get_args(models.RelatedSpeciesRank)) == {*rs.RANKS, rs.UNKNOWN}
        assert set(get_args(models.RelatedSpeciesSource)) == {rs.SOURCE_ORTHODB, rs.SOURCE_NCBI}

    def test_the_counts_of_a_record_must_add_up(self):
        with pytest.raises(ValueError, match="adopted"):
            RelatedSpeciesRecord(state="applied", adopted=2, adopted_by_rank={"same_genus": 1})
        with pytest.raises(ValueError, match="adopted nothing"):
            RelatedSpeciesRecord(state="skipped", candidates=1, candidates_by_rank={"other": 1})

    def test_a_projected_from_refuses_a_field_it_does_not_name(self):
        with pytest.raises(ValueError):
            ProjectedFrom.model_validate({"protein": "P", "source": "orthodb", "rank": "other", "guess": True})

    def test_the_report_round_trips_through_json(self, scene, tmp_path):
        run, outcome = run_strategy(scene, tmp_path)
        reloaded = GenePredictionReport.model_validate(json.loads((tmp_path / "out" / "gene_prediction.json").read_text()))
        assert reloaded.related_species == outcome.report.related_species and [g.projected_from for g in reloaded.genes] == [g.projected_from for g in outcome.report.genes]
