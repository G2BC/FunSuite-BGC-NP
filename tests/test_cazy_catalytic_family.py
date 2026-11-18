"""T810: a CAZyme records its catalytic family as its family, and every CAZy family it carries, the carbohydrate-binding modules included.

The user's decision of 2026-11-18: "both catalytic family (GH, CE, PL or AA) AND CBM are important to be presented". ``docs/bgc_annotate.md`` §6.3, ``docs/data_dictionary.md`` §8.B,
rule BA-47 of ``docs/features_and_rules.md``. A gene summary has one ``subclass`` (the class map's ``subclass_prefixes`` and ``subclass_fallback_prefixes`` choose it) and a list
``cazy_families`` (``GeneAnnotation``). The real *Fusarium avenaceum* record is checked by ``web/src/tests/cazyFamilies.test.mjs`` and in the card's Outcome; these tests build a handful of
rows through the contract's own model (no tool, no server, no network).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_annotation_reconcile import ALL_DONE, RESOURCES, cupp_group, dbcan_candidate, dbcan_family, done, eggnog_cazy, ev, gene_of, resources_with, run  # noqa: E402

from funsuite_bgc_np.bgc_annotate import reconcile as rc
from funsuite_bgc_np.bgc_annotate.cazy_families import ordered_families
from funsuite_bgc_np.bgc_annotate.family_names import build_family_names
from funsuite_bgc_np.consolidation.models import GeneAnnotation

WITH_CUPP = [*ALL_DONE, done("cupp", "CUPP")]
WITHOUT_DBCAN = [tool_run for tool_run in ALL_DONE if tool_run.annotator != "dbcan"]
CLASS_MAP = (RESOURCES / rc.CLASS_MAP_FILE).read_text(encoding="utf-8")
#: The class map as it was before T810 (class map 1.15.0: no prefixes on the two CAZyme classes).
OLD_CLASS_MAP = (
    CLASS_MAP.replace("    subclass_prefixes: [GH, CE, PL]  # T810: the catalytic family; a gene with a carbohydrate-binding module and no catalytic family takes the module\n    subclass_fallback_prefixes: [CBM]\n", "")
    .replace("    subclass_prefixes: [AA]  # T810: the auxiliary-activity family; a module-only gene takes the module\n    subclass_fallback_prefixes: [CBM]\n", "")
)


def families(gene) -> list[str] | None:
    return gene.cazy_families


class TestTheClassMapSaysIt:
    def test_the_two_cazyme_classes_take_their_catalytic_family_and_fall_back_to_the_module(self):
        res = rc.load_resources()
        assert [(k.subclass_prefixes, k.subclass_fallback_prefixes) for k in (res.klass("carbohydrate_active_enzyme"), res.klass("cazy_auxiliary_activity"))] == [
            (("GH", "CE", "PL"), ("CBM",)),
            (("AA",), ("CBM",)),
        ]
        glycosyl = res.klass("glycosyltransferase")
        assert (glycosyl.subclass_prefixes, glycosyl.subclass_fallback_prefixes) == (("GT",), ())  # T791: a GT family, never another kind

    def test_the_old_class_map_is_the_new_one_without_those_lines(self):
        assert OLD_CLASS_MAP != CLASS_MAP and "\n    subclass_fallback_prefixes:" not in OLD_CLASS_MAP
        assert resources_with(class_map=OLD_CLASS_MAP).klass("carbohydrate_active_enzyme").subclass_prefixes == ()

    @pytest.mark.parametrize(
        "new",
        [
            "    subclass_fallback_prefixes: CBM\n",
            "    subclass_fallback_prefixes: [CBM, '']\n",
            "    subclass_fallback_prefixes: [1]\n",
        ],
    )
    def test_the_fallback_key_is_refused_unless_it_is_a_list_of_prefixes(self, new):
        text = CLASS_MAP.replace("    subclass_fallback_prefixes: [CBM]\n", new, 1)
        with pytest.raises(rc.ReconciliationResourceError, match="subclass_fallback_prefixes"):
            resources_with(class_map=text)

    def test_the_fallback_key_is_refused_without_prefixes_to_fall_back_from(self):
        text = CLASS_MAP.replace("    subclass_prefixes: [AA]  # T810: the auxiliary-activity family; a module-only gene takes the module\n", "", 1)
        assert text != CLASS_MAP
        with pytest.raises(rc.ReconciliationResourceError, match="subclass_fallback_prefixes"):
            resources_with(class_map=text)


class TestACatalyticFamilyAndItsModules:
    def test_a_glycoside_hydrolase_with_a_binding_module_records_both(self):
        """HG530_003977 of the Fusarium avenaceum run: GH55 and CBM50 (its subclass was CBM50)."""
        gene = gene_of(run([dbcan_family("GH55"), dbcan_family("CBM50")]))
        assert (gene.protein_class, gene.subclass, gene.role, gene.level) == ("carbohydrate_active_enzyme", "GH55", "other_enzymatic", "E3")
        assert families(gene) == ["GH55", "CBM50"]
        assert "Class: carbohydrate-active enzyme (glycoside hydrolase, carbohydrate esterase or polysaccharide lyase) (GH55, CBM50)." in gene.summary

    def test_a_carbohydrate_esterase_with_a_binding_module_records_both(self):
        """HG530_001462: CE1 and CBM1 (its subclass was CBM1)."""
        gene = gene_of(run([dbcan_family("CBM1"), dbcan_family("CE1")]))
        assert (gene.protein_class, gene.subclass) == ("carbohydrate_active_enzyme", "CE1")
        assert families(gene) == ["CE1", "CBM1"]  # catalytic first, whatever the order of the rows
        assert "(CE1, CBM1)." in gene.summary

    def test_a_polysaccharide_lyase_and_an_auxiliary_activity_enzyme_take_their_own_family(self):
        lyase = gene_of(run([dbcan_family("PL1"), dbcan_family("CBM13")]))
        assert (lyase.protein_class, lyase.subclass, families(lyase)) == ("carbohydrate_active_enzyme", "PL1", ["PL1", "CBM13"])
        lpmo = gene_of(run([dbcan_family("AA9"), dbcan_family("CBM1")]))
        assert (lpmo.protein_class, lpmo.subclass, lpmo.role, families(lpmo)) == ("cazy_auxiliary_activity", "AA9", "other_enzymatic", ["AA9", "CBM1"])
        assert "(AA9, CBM1)." in lpmo.summary

    def test_a_gene_with_no_module_is_what_it_was(self):
        gene = gene_of(run([dbcan_family("GH16")]))
        assert (gene.protein_class, gene.subclass, families(gene)) == ("carbohydrate_active_enzyme", "GH16", ["GH16"])
        assert "(GH16)." in gene.summary

    def test_the_families_are_sorted_within_their_group_with_the_numbers_read_as_numbers(self):
        gene = gene_of(run([dbcan_family(f) for f in ("GH16", "CBM20", "GH5", "CE4", "CBM1", "PL1", "GH105")]))
        assert families(gene) == ["CE4", "GH5", "GH16", "GH105", "PL1", "CBM1", "CBM20"]
        assert gene.subclass == "GH105"  # the subclass keeps its rule: the longest id among the catalytic families (T791)
        assert gene.cazy_families == ordered_families(reversed(gene.cazy_families))

    def test_a_family_of_another_kind_is_listed_and_is_never_the_subclass(self):
        """A gene whose class is a glycoside hydrolase and that also carries an AA family or a GT family lists all of them."""
        gene = gene_of(run([dbcan_family("GH5"), dbcan_family("AA9"), dbcan_family("CBM1")]))
        assert (gene.protein_class, gene.subclass, families(gene)) == ("carbohydrate_active_enzyme", "GH5", ["AA9", "GH5", "CBM1"])
        assert "(GH5, CBM1)." in gene.summary and "AA9" not in gene.summary.split("Other classes")[0]  # the summary names the families of the class's own kind and the modules
        assert "CAZy auxiliary-activity enzyme" in gene.summary  # the other kind is in "Other classes in its evidence"

    def test_a_glycosyltransferase_names_its_gt_family_and_its_modules_and_a_family_of_another_kind_stays_out_of_its_class_words(self):
        gene = gene_of(run([dbcan_family("GT2"), dbcan_family("GH5"), dbcan_family("CBM13")]))
        assert (gene.protein_class, gene.subclass, families(gene)) == ("glycosyltransferase", "GT2", ["GH5", "GT2", "CBM13"])
        assert "Class: glycosyltransferase (GT2, CBM13)." in gene.summary


class TestAGeneWithAModuleAndNoCatalyticFamily:
    def test_the_subclass_keeps_the_module_when_the_class_is_a_cazyme_class(self):
        """A class that no family of the gene gave (a signed reference, T534): the module is the subclass of the CAZyme class."""
        res = rc.load_resources()
        rows = [rc.Row.of(dbcan_family("CBM50"))]
        assert rc._subclass(rows, res.klass("carbohydrate_active_enzyme")) == "CBM50"
        assert rc._subclass(rows, res.klass("cazy_auxiliary_activity")) == "CBM50"
        assert rc._subclass(rows, res.klass("glycosyltransferase")) is None  # T791: never another kind
        assert rc._subclass([*rows, rc.Row.of(dbcan_family("GH5")), rc.Row.of(dbcan_family("CBM20"))], res.klass("carbohydrate_active_enzyme")) == "GH5"
        assert rc._subclass([rc.Row.of(dbcan_family("AA9"))], res.klass("carbohydrate_active_enzyme")) is None  # a catalytic family of another kind is no subclass of the class

    def test_a_module_alone_gives_no_class_and_is_listed(self):
        gene = gene_of(run([dbcan_family("CBM50")]))
        assert (gene.protein_class, gene.subclass, gene.role) == (None, None, "unknown_conserved")
        assert families(gene) == ["CBM50"]
        assert "CBM50" not in gene.summary  # the summary names a family only beside a class

    def test_a_module_the_consensus_names_is_the_fallback_too(self):
        res = rc.load_resources()
        found = rc.CazyConsensus("CBM50", ("cupp", "eggnog_mapper"), ())
        assert rc._subclass([], res.klass("carbohydrate_active_enzyme"), {"CBM50": found}) == "CBM50"
        assert rc._subclass([], res.klass("carbohydrate_active_enzyme"), {"CBM50": found, "GH5": rc.CazyConsensus("GH5", ("cupp", "eggnog_mapper"), ())}) == "GH5"


class TestAFamilyTheConsensusNamesThatDbcanDidNotKeep:
    def test_cupp_and_eggnog_mapper_give_the_class_and_the_family_and_dbcan_adds_its_module(self):
        gene = gene_of(run([cupp_group("GH16"), eggnog_cazy("GH16"), dbcan_family("CBM1")], tool_runs=WITH_CUPP))
        assert (gene.protein_class, gene.subclass) == ("carbohydrate_active_enzyme", "GH16")
        assert families(gene) == ["GH16", "CBM1"]
        assert "(GH16, CBM1)." in gene.summary

    def test_a_family_one_annotator_names_is_no_family_of_the_gene(self):
        """eggNOG-mapper alone: its row is a vote, not a family of the gene; dbCAN's candidate row is a vote too."""
        gene = gene_of(run([dbcan_family("GH5"), eggnog_cazy("GH16"), dbcan_candidate("CE4")]))
        assert families(gene) == ["GH5"]

    def test_the_consensus_alone_is_a_family_when_dbcan_did_not_run(self):
        gene = gene_of(run([cupp_group("GH16"), eggnog_cazy("GH16")], tool_runs=[*WITHOUT_DBCAN, done("cupp", "CUPP")]))
        assert (gene.subclass, families(gene)) == ("GH16", ["GH16"])


class TestNoneIsNotAssessedAndEmptyIsAssessed:
    def test_a_gene_dbcan_searched_and_found_no_family_for_has_an_empty_list(self):
        gene = gene_of(run([ev("merops", "peptidase_family", "S08", qualifiers={"inhibitor": False, "non_peptidase_homologue": False})]))
        assert families(gene) == []

    def test_a_run_without_dbcan_assessed_nothing(self):
        gene = gene_of(run([ev("merops", "peptidase_family", "S08", qualifiers={"inhibitor": False, "non_peptidase_homologue": False})], tool_runs=WITHOUT_DBCAN))
        assert families(gene) is None

    def test_a_run_no_annotator_finished_in_assessed_nothing(self):
        result = run([], genes=["G1"], tool_runs=[])
        assert families(gene_of(result)) is None

    def test_a_report_written_before_t810_loads_with_none(self):
        gene = gene_of(run([dbcan_family("GH5")]))
        old = gene.model_dump(mode="json")
        del old["cazy_families"]
        loaded = GeneAnnotation.model_validate(old)
        assert loaded.cazy_families is None and loaded.subclass == "GH5"

    def test_the_model_refuses_a_family_listed_twice_or_blank(self):
        data = gene_of(run([dbcan_family("GH5")])).model_dump(mode="json")
        for bad in (["GH5", "GH5"], ["GH5", " "]):
            with pytest.raises(ValueError, match="cazy_families"):
                GeneAnnotation.model_validate({**data, "cazy_families": bad})


class TestEveryFamilyOfAGeneHasAnEntryInTheFamilyNames:
    def test_the_modules_and_the_catalytic_families_are_cited_with_their_class(self):
        genes = [gene_of(run([dbcan_family("GH55"), dbcan_family("CBM50")])), gene_of(run([dbcan_family("CBM13")]))]
        record = build_family_names(genes, [], [], {entry.id: entry.subclass_from for entry in rc.load_resources().classes if entry.subclass_from}, [])
        found = {(entry.kind, entry.id): entry for entry in record.families}
        for family, parent in (("GH55", "GH"), ("CBM50", "CBM"), ("CBM13", "CBM")):
            assert found[("cazy_family", family)].parent == parent
        assert found[("cazy_class", "CBM")].name == "Carbohydrate-binding modules"


class TestNothingButTheSubclassTheFamiliesAndTheWordsThatQuoteThemChanges:
    def test_the_class_map_without_the_new_lines_against_the_shipped_one_over_genes_of_several_classes(self):
        rows = [
            dbcan_family("GH55", "G1"), dbcan_family("CBM50", "G1"),
            dbcan_family("CE1", "G2"), dbcan_family("CBM1", "G2"),
            dbcan_family("AA9", "G3"), dbcan_family("CBM1", "G3"),
            dbcan_family("GH5", "G4"),
            dbcan_family("GT2", "G5"), dbcan_family("GH5", "G5"),
            dbcan_family("CBM50", "G6"),
            ev("merops", "peptidase_family", "S08", "G7", qualifiers={"inhibitor": False, "non_peptidase_homologue": False}),
        ]
        genes = [f"G{n}" for n in range(1, 8)]
        before = run(rows, genes, res=resources_with(class_map=OLD_CLASS_MAP)).genes
        after = run(rows, genes).genes
        differing = []
        for a, b in zip(before, after, strict=True):
            da, db = a.model_dump(mode="json"), b.model_dump(mode="json")
            if (da["subclass"], da["summary"]) != (db["subclass"], db["summary"]):
                differing.append(a.locus_tag)
            assert da["cazy_families"] == db["cazy_families"], a.locus_tag  # the families are the same in both: only the choice of the subclass and the words moved
            for field in ("subclass", "summary", "cazy_families"):
                da.pop(field), db.pop(field)
            assert da == db, a.locus_tag  # no role, class, level, EC, flag, conflict or product changes
        assert differing == ["G1", "G2", "G3"]  # the three CAZymes whose longest family id was a module (CBM50, CBM1, CBM1: the longest id wins, then the first); G4 and G5 are unchanged

    def test_the_resources_version_moves_and_nothing_else_of_the_version_does(self):
        old, new = resources_with(class_map=OLD_CLASS_MAP), rc.load_resources()
        assert old.class_map_sha256 != new.class_map_sha256
        assert rc.reconciliation_version(old, rc.thresholds()) != rc.reconciliation_version(new, rc.thresholds())
