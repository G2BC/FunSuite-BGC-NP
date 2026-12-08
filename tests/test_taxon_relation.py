"""T437: the taxon relation between the genome and a reference's organism (``funsuite_bgc_np.taxon_relation``; development plan §7 Q4;
board decisions 56 and 57; audit C03).

The unit tier reads a SYNTHETIC taxonomy (``tests/taxon_testkit.py``: invented ``Fict...`` taxa in NCBI's line format). The real pinned
taxdump is read by the integration test at the end (it skips naming ``FUNSUITE_TAXDUMP_DIR`` when the host has none).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from taxon_testkit import (
    SPECIES_ALPHA,
    SPECIES_BETA,
    SPECIES_CHRYSO,
    SPECIES_DELTA,
    SPECIES_EPSILON,
    SPECIES_GAMMA,
    SPECIES_RUBENS,
    STRAIN_X1,
    STRAIN_X2,
    write_taxonomy,
)

from funsuite_bgc_np import taxon_relation as tr
from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.taxonomy import Taxonomy

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def taxonomy(tmp_path_factory):
    root = write_taxonomy(tmp_path_factory.mktemp("synthetic-taxonomy"))
    with Taxonomy(root / "taxonomy.sqlite") as reader:
        yield reader


@pytest.fixture
def resolver(taxonomy):
    return tr.TaxonResolver(taxonomy, tr.SynonymTable({}, frozenset(), "", 0))


RULES = tr.RelationRules.from_defaults()


def relation(sample: tr.Taxon, reference: tr.Taxon, *, identity=0.9, coverage=0.99, synonyms=None) -> tr.Relation:
    return tr.relate(sample, reference, RULES, synonyms, identity, coverage, coverage)


class TestTheRules:
    def test_the_numbers_are_the_defaults_and_the_non_independent_relations_are_decision_56s(self):
        assert RULES.own_record_min_identity == 0.98 and RULES.own_record_min_coverage == 0.95
        assert RULES.non_independent == {"R0", "R1", "R2"}  # same strain and same species count, flagged (decision 56)
        assert TOOL_DEFAULTS["bgc_annotate"]["reference_non_independent_relations"] == ["R0", "R1", "R2"]

    def test_an_unknown_relation_in_the_defaults_is_refused(self, monkeypatch):
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "reference_non_independent_relations", ["R2", "R9"])
        with pytest.raises(tr.TaxonRelationError, match="R9"):
            tr.RelationRules.from_defaults()

    def test_the_tiers_and_their_names(self):
        assert tr.RELATIONS == ("R0", "R1", "R2", "R3", "R4", "R5")
        assert [tr.RELATION_NAMES[code] for code in tr.RELATIONS] == [
            "own_record", "same_strain", "same_species", "same_genus", "same_family_order", "other",
        ]  # fmt: skip
        # the depth table and the naming floors of the policies are keyed by these codes
        assert set(TOOL_DEFAULTS["bgc_annotate"]["ec_depth_by_relation"]) <= set(tr.RELATIONS)
        assert set(TOOL_DEFAULTS["bgc_annotate"]["product_ref_min_identity_by_relation"]) <= {*tr.RELATIONS, tr.NOT_ASSESSED}


class TestResolvingTaxa:
    def test_a_taxid_resolves_to_its_lineage_and_a_merged_one_to_the_current_taxon(self, resolver):
        strain = resolver.from_taxid("20")
        assert (strain.taxid, strain.rank, strain.species, strain.genus) == (20, "strain", (19, "Fictomyces alpha"), (17, "Fictomyces"))
        assert strain.family == (16, "Fictomycetaceae") and strain.order == (15, "Fictomycetales") and strain.source == tr.SOURCE_RECORD
        merged = resolver.from_taxid(100)  # merged into 19
        assert merged.taxid == 19 and merged.rank == "species"

    def test_a_deleted_unknown_or_malformed_taxid_is_unresolved_and_says_why(self, resolver):
        for value, word in (("200", "deleted"), ("999", "unknown"), ("x1", "not a taxid")):
            taxon = resolver.from_taxid(value)
            assert not taxon.resolved and taxon.source == tr.SOURCE_UNRESOLVED and word in taxon.reason

    @pytest.mark.parametrize(
        ("name", "taxid", "source"),
        [
            ("Fictomyces alpha X1", 20, tr.SOURCE_NAME_SCIENTIFIC),  # the strain's own name: a strain
            ("fictomyces  ALPHA", 19, tr.SOURCE_NAME_SCIENTIFIC),  # case and white space
            ("Teleofictum alpha", 19, tr.SOURCE_NAME_SYNONYM),  # a synonym NCBI records
            ("Fictomyces alpha (strain ATCC 1 / X9)", 19, tr.SOURCE_NAME_BINOMIAL),  # UniProt's organism line: the strain label is cut
            ("Fictomyces beta QZ-77", 21, tr.SOURCE_NAME_BINOMIAL),  # a strain label that is not a UniProt one
            ("Fictomyces sp", 17, tr.SOURCE_NAME_GENUS),  # no species epithet
            ("Fictomyces", 17, tr.SOURCE_NAME_SCIENTIFIC),  # the genus's own name
        ],
    )
    def test_a_name_resolves_by_the_taxdump_then_by_cutting_a_strain_label_never_to_a_strain(self, resolver, name, taxid, source):
        taxon = resolver.from_name(name)
        assert (taxon.taxid, taxon.source) == (taxid, source)

    def test_a_cut_name_is_never_a_strain(self, resolver):
        for name in ("Fictomyces alpha QZ-77", "Fictomyces alpha (strain Q)"):
            assert resolver.from_name(name).rank == "species"

    def test_a_name_the_taxdump_does_not_resolve_is_unresolved(self, resolver):
        taxon = resolver.from_name("Nowhere nothing N-1")
        assert not taxon.resolved and "Nowhere nothing" in (taxon.reason or "")
        assert not resolver.from_name("").resolved

    def test_the_reference_uses_its_taxid_first_then_its_organism(self, resolver):
        assert resolver.reference({"taxon_id": "26", "organism": "Fictomyces beta"}).taxid == 26
        assert resolver.reference({"taxon_id": None, "organism": "Fictomyces beta"}).taxid == 21
        gone = resolver.reference({"taxon_id": None, "organism": None})
        assert not gone.resolved and "neither a taxid nor an organism" in gone.reason

    def test_the_genome_s_taxon_is_its_tax_id_then_its_organism_with_its_strain(self, resolver):
        assert resolver.sample("taxon:20", "ignored", None).taxid == 20 and resolver.sample("taxon:20").source == tr.SOURCE_SAMPLE_TAXID
        by_strain = resolver.sample(None, "Fictomyces alpha", "X1")  # NCBI names the strain "Fictomyces alpha X1"
        assert (by_strain.taxid, by_strain.rank) == (20, "strain")
        by_organism = resolver.sample(None, "Fictomyces alpha", None)
        assert (by_organism.taxid, by_organism.rank) == (19, "species")
        unknown_strain = resolver.sample(None, "Fictomyces alpha", "Z99")  # no such strain taxon: the species, never a guess
        assert unknown_strain.taxid == 19
        nothing = resolver.sample(None, None, None)
        assert not nothing.resolved and "neither an NCBI taxid nor an organism" in nothing.reason

    def test_the_synonym_table_resolves_a_name_the_taxdump_does_not(self, taxonomy):
        table = tr.parse_synonyms(
            "kind\tvalue\ttaxid\treason\tsource\n" "name\tNowhere nothing\t21\tA reviewed row\tA paper\n"
        )
        resolver = tr.TaxonResolver(taxonomy, table)
        taxon = resolver.from_name("Nowhere nothing N-1")
        assert (taxon.taxid, taxon.source) == (21, tr.SOURCE_SYNONYM_TABLE)


class TestTheTiers:
    """Sample: the strain X1 of Fictomyces alpha."""

    @pytest.fixture
    def sample(self, resolver):
        return resolver.from_taxid(STRAIN_X1, tr.SOURCE_SAMPLE_TAXID)

    @pytest.mark.parametrize(
        ("reference_taxid", "identity", "coverage", "code", "basis", "non_independent"),
        [
            (STRAIN_X1, 0.99, 0.99, "R0", "same_taxid_own_record", True),  # the genome's own record: same taxid, identity and coverages at the floors
            (STRAIN_X1, 0.97, 0.99, "R1", "same_taxid", True),  # a paralogue of the genome's own protein is possible
            (STRAIN_X1, 0.99, 0.90, "R1", "same_taxid", True),  # a coverage under the own-record floor
            (STRAIN_X2, 0.99, 0.99, "R2", "same_species", True),  # another strain of the species
            (SPECIES_ALPHA, 0.99, 0.99, "R2", "same_species", True),  # a record at the species rank
            (SPECIES_BETA, 0.99, 0.99, "R3", "same_genus", False),
            (SPECIES_EPSILON, 0.99, 0.99, "R4", "same_family", False),  # same family, another genus
            (SPECIES_DELTA, 0.99, 0.99, "R4", "same_order", False),  # same order, another family
            (SPECIES_GAMMA, 0.99, 0.99, "R5", "other_order", False),
        ],
    )
    def test_each_tier(self, resolver, sample, reference_taxid, identity, coverage, code, basis, non_independent):
        found = relation(sample, resolver.from_taxid(reference_taxid), identity=identity, coverage=coverage)
        assert (found.code, found.basis, found.non_independent) == (code, basis, non_independent)

    def test_a_genome_at_the_species_rank_cannot_have_a_same_strain_record(self, resolver):
        sample = resolver.from_taxid(SPECIES_ALPHA, tr.SOURCE_SAMPLE_TAXID)
        for reference in (SPECIES_ALPHA, STRAIN_X1):
            assert relation(sample, resolver.from_taxid(reference), identity=1.0, coverage=1.0).code == "R2"
        assert relation(sample, resolver.from_taxid(SPECIES_ALPHA), identity=1.0, coverage=1.0).basis == "same_taxid_species_level"

    def test_a_synonym_row_makes_two_species_taxa_one_species(self, resolver, taxonomy):
        table = tr.parse_synonyms(f"kind\tvalue\ttaxid\treason\tsource\nspecies_taxid\t{SPECIES_CHRYSO}\t{SPECIES_RUBENS}\tA revision\tA paper\n")
        rubens = resolver.from_taxid(SPECIES_RUBENS, tr.SOURCE_SAMPLE_TAXID)
        chryso = resolver.from_taxid(SPECIES_CHRYSO)
        assert relation(rubens, chryso).code == "R3"  # without the row: two species of one genus
        assert relation(rubens, chryso, synonyms=table).code == "R2"
        assert table.same_species(SPECIES_RUBENS, SPECIES_CHRYSO) and table.same_species(SPECIES_CHRYSO, SPECIES_RUBENS)

    def test_a_genome_with_no_taxon_or_a_reference_that_does_not_resolve_is_not_assessed_and_never_guessed(self, resolver, sample):
        nothing = resolver.sample(None, None, None)
        reference = resolver.from_taxid(STRAIN_X1)
        found = relation(nothing, reference)
        assert (found.code, found.basis, found.non_independent) == ("not_assessed", "genome_taxon_not_recorded", False)
        assert relation(None, reference).code == "not_assessed"
        lost = resolver.from_taxid("999")
        assert (relation(sample, lost).code, relation(sample, lost).basis) == ("not_assessed", "reference_taxon_unresolved")


class TestTheContext:
    def context(self, taxonomy, sample, **kwargs):
        return tr.RelationContext.build(taxonomy, sample, synonyms=tr.SynonymTable({}, frozenset(), "abc", 0), **kwargs)

    def test_the_qualifiers_of_a_row_say_the_relation_how_the_reference_was_resolved_and_the_method(self, taxonomy):
        context = self.context(taxonomy, {"tax_id": "taxon:20", "organism": "Fictomyces alpha X1", "strain": "X1"})
        q = context.qualifiers({"taxon_id": "26", "organism": "Fictomyces alpha X2"}, 0.9, 0.99, 0.99)
        assert q == {
            "taxon_relation": "R2",
            "taxon_relation_name": "same_species",
            "taxon_relation_basis": "same_species",
            "non_independent": True,
            "ref_taxid": 26,
            "ref_taxid_source": "reference_record",
            "ref_taxon_name": "Fictomyces alpha X2",
            "ref_species": "Fictomyces alpha",
            "taxon_relation_method": "funsuite-heuristic:taxon-relation",
            "taxonomy_snapshot": "2000-01-01",
        }

    def test_a_genome_that_records_nothing_gives_every_row_not_assessed_and_the_record_says_why(self, taxonomy):
        context = self.context(taxonomy, {})
        q = context.qualifiers({"taxon_id": "20"}, 1.0, 1.0, 1.0)
        assert q["taxon_relation"] == "not_assessed" and q["non_independent"] is False and q["ref_taxid"] == 20
        record = context.record()
        assert record["genome_taxon"]["taxid"] is None and "neither an NCBI taxid nor an organism" in record["genome_taxon"]["reason"]

    def test_the_record_is_what_the_reading_key_holds_and_moves_with_the_genome_the_table_and_the_rules(self, taxonomy, monkeypatch):
        base = self.context(taxonomy, {"tax_id": "20"}).record()
        assert json.loads(json.dumps(base)) == base  # plain JSON
        assert self.context(taxonomy, {"tax_id": "26"}).record() != base  # another genome
        other_table = tr.RelationContext.build(taxonomy, {"tax_id": "20"}, synonyms=tr.SynonymTable({}, frozenset(), "def", 1)).record()
        assert other_table != base  # another synonym table
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "taxon_own_record_min_identity", 0.9)
        assert self.context(taxonomy, {"tax_id": "20"}).record() != base  # another rule
        assert base["rules"]["rule_version"] == tr.RULE_VERSION and base["synonym_table"]["curation_status"] == "reviewed"


class TestTheSynonymTable:
    def test_the_shipped_table_parses_and_every_row_has_a_reason_and_a_source(self):
        table = tr.load_synonyms()
        assert table.rows >= 1 and table.same_species(5076, 1108849)  # P. chrysogenum and P. rubens (Houbraken 2011)
        text = (REPO / "src" / "funsuite_bgc_np" / "resources" / "refhits" / "taxon_synonyms.tsv").read_text(encoding="utf-8")
        assert "Houbraken" in text and tr.SYNONYM_CURATION == "reviewed" and f"curation_status: {tr.SYNONYM_CURATION} " in text.splitlines()[0]

    def test_the_four_reviewed_rows_are_the_species_pair_and_the_three_spellings_of_funbgcs(self):
        """The table as it was reviewed: one pair of species taxa that are one species for the relation, and three names of FunBGCs the taxdump does not resolve."""
        table = tr.load_synonyms()
        assert table.rows == 4 and table.species == frozenset({frozenset((5076, 1108849))})
        assert {name: taxid for name, (taxid, _reason) in table.names.items()} == {
            "aspergillus nomius": 41061,
            "penicillium soppi": 69789,
            "penicillium purpurogenum": 1266744,
        }

    @pytest.mark.parametrize(
        ("text", "says"),
        [
            ("kind\tvalue\ttaxid\tsource\nname\tA b\t1\ts\n", "must start with the header"),
            ("kind\tvalue\ttaxid\treason\tsource\nname\tA b\t1\t\ts\n", "a reason for every row"),
            ("kind\tvalue\ttaxid\treason\tsource\nbad\tA b\t1\tr\ts\n", "neither name nor species_taxid"),
            ("kind\tvalue\ttaxid\treason\tsource\nname\tA b\tnope\tr\ts\n", "not a taxid"),
            ("kind\tvalue\ttaxid\treason\tsource\nname\tA b\t1\tr\ts\nname\ta  B\t2\tr\ts\n", "given two taxids"),
        ],
    )
    def test_a_table_that_breaks_its_rules_is_refused(self, text, says):
        with pytest.raises(tr.TaxonRelationError, match=says):
            tr.parse_synonyms(text)


@pytest.mark.integration
class TestTheRealTaxdump:
    """The pinned NCBI taxdump on the host (``funsuite setup --tools taxdump``): Af293's own record is the strain Swiss-Prot's 981 entries name."""

    def test_af293_strain_species_and_genus_relations(self, monkeypatch):
        try:
            taxonomy = Taxonomy.open_installed()
        except Exception as exc:  # noqa: BLE001
            pytest.skip(f"the NCBI taxonomy is not installed (FUNSUITE_TAXDUMP_DIR): {exc}")
        with taxonomy:
            context = tr.RelationContext.build(taxonomy, {"tax_id": "taxon:330879", "organism": "Aspergillus fumigatus Af293", "strain": "Af293"})
            assert (context.sample.taxid, context.sample.rank) == (330879, "strain")
            expectations = {
                "330879": ("R0", 0.99), "451804": ("R2", 0.99), "746128": ("R2", 0.99), "162425": ("R3", 0.99), "5518": ("R5", 0.99),
            }  # fmt: skip
            for taxid, (code, identity) in expectations.items():
                q = context.qualifiers({"taxon_id": taxid}, identity, 0.99, 0.99)
                assert q["taxon_relation"] == code, (taxid, q)
            assert context.qualifiers({"taxon_id": "330879"}, 0.7, 0.99, 0.99)["taxon_relation"] == "R1"
