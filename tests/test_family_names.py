"""T791: the names of the families a BGC Annotate report cites (``metadata.reconciliation.family_names``) and the CAZy family of a glycosyltransferase.

``docs/bgc_annotate.md`` §6.3, ``docs/data_dictionary.md`` §8.O. The block is derived after reconciliation from every evidence row of the run and the package's list of
regulator families; these tests build a handful of rows through the contract's own model (no tool, no server, no network) and check each kind of family, the order of the
sources, a subfamily and its family, an id no source names, and the class-map key that gives a glycosyltransferase its GT family. The real *Fusarium avenaceum* record is checked
by ``web/src/tests/familyNames.test.mjs`` and in the card's Outcome.
"""

from __future__ import annotations

import copy
import json
import random
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_annotation_reconcile import ALL_DONE, RESOURCES, cupp_group, dbcan_family, done, eggnog_cazy, ev, gene_of, resources_with, run  # noqa: E402
from test_annotation_runner import _write_tree  # noqa: E402
from test_annotation_virulence_families import peptidase, stand_in  # noqa: E402

from funsuite_bgc_np import step_reports
from funsuite_bgc_np.bgc_annotate import ANNOTATORS, load_scope, run_bgc_annotate
from funsuite_bgc_np.bgc_annotate import reconcile as rc
from funsuite_bgc_np.bgc_annotate.cazy_families import CAZY_CLASS_NAMES, class_of_family
from funsuite_bgc_np.bgc_annotate.family_names import FAMILY_NAMES_SUMMARY_KEY, KIND_OF_SUBCLASS_FEATURE, KIND_ORDER, TF_LIST_SOURCE, build_family_names
from funsuite_bgc_np.consolidation.models import FAMILY_NAMES_METHOD, FamilyNamesRecord
from funsuite_bgc_np.server import pipeline_runner

REPO_ROOT = Path(__file__).resolve().parents[1]
#: What the class map says each class's subclass is read from (class id -> feature type): the real map, so a class added to it is covered.
SUBCLASS_FROM = {entry.id: entry.subclass_from for entry in rc.load_resources().classes if entry.subclass_from}

IPR_LIST = SimpleNamespace(accession="IPR001138", name="Zn(2)Cys(6) fungal-type DNA-binding domain", status="current", interpro_release="110.0")
DELETED_LIST = SimpleNamespace(accession="IPR007087", name="Zinc finger, C2H2-type", status="deleted", interpro_release="110.0")
HOMEO_LIST = SimpleNamespace(accession="IPR001356", name="Homeodomain", status="current", interpro_release="110.0")
#: The list since card T816: the valid entry that stands for the workbook's IPR007087, which InterPro no longer holds.
C2H2_LIST = SimpleNamespace(accession="IPR013087", name="Zinc finger C2H2-type", status="current", interpro_release="110.0", replaces="IPR007087")


def gene(tag: str, protein_class: str | None, subclass: str | None) -> SimpleNamespace:
    return SimpleNamespace(locus_tag=tag, protein_class=protein_class, subclass=subclass)


def bgc(*, tf: tuple[str, ...] = (), tc: tuple[str, ...] = ()) -> SimpleNamespace:
    return SimpleNamespace(tf_families=list(tf), tc_families=list(tc))


def tf_row(family: str, label: str | None, tag: str = "G1"):
    return ev("transcription_factors", "tf_dbd_family", family, tag, heuristic=True, feature_label=label, qualifiers={"tf_role": "dbd"})


def tc_row(feature_id: str, family: str, name: str | None, tag: str = "G1"):
    qualifiers = {"tc_family": family, "tc_level": "family" if feature_id == family else "subfamily"}
    if name:
        qualifiers["tc_family_name"] = name
    return ev("tcdb", "transporter_tc", feature_id, tag, tool="diamond", db_name="TCDB", db_version="2026-11-04", feature_label=feature_id, qualifiers=qualifiers)


def cyp_row(feature_id: str, family: str, name: str | None, tag: str = "G1", *, release: str | None = "19.0"):
    qualifiers = {"family": family, "family_name": name, "panther_release": release, "rank": "family" if feature_id == family else "subfamily"}
    return ev("p450", "cyp_clade", feature_id, tag, tool="InterProScan", db_name="PANTHER", db_version="19.0", feature_label=f"PANTHER {feature_id}", qualifiers=qualifiers)


def merops_row(family: str, tag: str = "G1", *, catalytic_type: str | None = "serine", clan: str | None = "SB", name: str | None = None):
    qualifiers = {"inhibitor": False, "non_peptidase_homologue": False, "catalytic_type": catalytic_type, "clan": clan, "family_name": name}
    return ev("merops", "peptidase_family", family, tag, tool="diamond", db_name="MEROPS", db_version="12.5", feature_label=family, qualifiers=qualifiers)


def names(genes=(), bgcs=(), rows=(), tf=()) -> dict[tuple[str, str], Any]:
    """The block's entries by (kind, id)."""
    record = build_family_names(genes, bgcs, rows, SUBCLASS_FROM, tf)
    return {(entry.kind, entry.id): entry for entry in record.families}


class TestEachKindIsNamedFromItsSource:
    def test_a_regulator_a_transporter_a_p450_a_peptidase_and_a_cazy_family(self):
        rows = [
            tf_row("IPR001138", "Zn(2)Cys(6) fungal-type DNA-binding domain"),
            tc_row("2.A.1", "2.A.1", "The Major Facilitator Superfamily (MFS)", "G2"),
            cyp_row("PTHR46300", "PTHR46300", "P450, PUTATIVE (EUROFUNG)-RELATED-RELATED", "G3"),
            merops_row("S08", "G4"),
            dbcan_family("GH5", "G5"),
        ]
        genes = [
            gene("G1", "transcription_factor", "IPR001138"),
            gene("G2", "mfs_transporter", "2.A.1"),
            gene("G3", "cytochrome_p450", "PTHR46300"),
            gene("G4", "peptidase", "S08"),
            gene("G5", "carbohydrate_active_enzyme", "GH5"),
        ]
        found = names(genes, rows=rows, tf=[IPR_LIST])
        tf = found[("tf_family", "IPR001138")]
        assert (tf.name, tf.source, tf.release, tf.status) == ("Zn(2)Cys(6) fungal-type DNA-binding domain", "funsuite-heuristic:test", "110.0", "current")
        tc = found[("tc_family", "2.A.1")]
        assert (tc.name, tc.source, tc.release, tc.parent) == ("The Major Facilitator Superfamily (MFS)", "upstream:diamond@1", "2026-11-04", None)
        panther = found[("panther_family", "PTHR46300")]
        assert (panther.name, panther.source, panther.release) == ("P450, PUTATIVE (EUROFUNG)-RELATED-RELATED", "upstream:InterProScan@1", "19.0")
        merops = found[("merops_family", "S08")]
        assert (merops.name, merops.catalytic_type, merops.clan, merops.release, merops.source) == (None, "serine", "SB", "12.5", "upstream:diamond@1")
        cazy = found[("cazy_family", "GH5")]
        assert (cazy.name, cazy.source, cazy.release, cazy.parent) == (None, None, None, "GH")  # no row records the name of a CAZy family: none is made up
        assert found[("cazy_class", "GH")].name == "Glycoside hydrolases"

    def test_every_subclass_feature_of_the_class_map_is_a_kind_the_block_names(self):
        assert set(SUBCLASS_FROM.values()) <= set(KIND_OF_SUBCLASS_FEATURE), "a class whose subclass is a new kind of family needs a kind (T791)"
        assert set(KIND_OF_SUBCLASS_FEATURE.values()) | {"cazy_class"} == set(KIND_ORDER)

    def test_a_class_whose_subclass_is_no_family_cites_nothing(self):
        found = names([gene("G1", "methyltransferase", "anything"), gene("G2", None, None), gene("G3", "peptidase", None)])
        assert {kind for kind, _ in found} == {"cazy_class"}


class TestARegulatorsName:
    def test_the_row_names_the_family_and_the_list_says_what_interpro_did_with_it(self):
        found = names([gene("G1", "transcription_factor", "IPR007087")], rows=[tf_row("IPR007087", "Zinc finger, C2H2-type")], tf=[IPR_LIST, DELETED_LIST])
        entry = found[("tf_family", "IPR007087")]
        assert (entry.name, entry.source, entry.status, entry.release) == ("Zinc finger, C2H2-type", "funsuite-heuristic:test", "deleted", "110.0")
        assert ("tf_family", "IPR001138") not in found  # only what a summary cites

    def test_a_family_of_the_resolved_list_is_current_under_the_valid_accession(self):
        """T816: a run made with the list names the C2H2 family IPR013087, a current entry."""
        found = names([gene("G1", "transcription_factor", "IPR013087")], rows=[tf_row("IPR013087", "Zinc finger C2H2-type")], tf=[IPR_LIST, C2H2_LIST])
        entry = found[("tf_family", "IPR013087")]
        assert (entry.name, entry.source, entry.status, entry.release) == ("Zinc finger C2H2-type", "funsuite-heuristic:test", "current", "110.0")
        assert ("tf_family", "IPR007087") not in found

    def test_a_row_written_before_names_the_obsolete_accession_and_the_list_says_it_is_deleted(self):
        """T816: the list holds no row for IPR007087 any more, but knows it replaces it. A family a kept row still names by the
        obsolete accession is ``deleted`` with the release the list was checked against; its name is the row's, and with no row
        there is none (the valid entry's name is never given to the obsolete accession)."""
        found = names([gene("G1", "transcription_factor", "IPR007087")], rows=[tf_row("IPR007087", "Zinc finger, C2H2-type")], tf=[IPR_LIST, C2H2_LIST])
        entry = found[("tf_family", "IPR007087")]
        assert (entry.name, entry.source, entry.status, entry.release) == ("Zinc finger, C2H2-type", "funsuite-heuristic:test", "deleted", "110.0")
        unnamed = names(bgcs=[bgc(tf=("IPR007087",))], tf=[C2H2_LIST])[("tf_family", "IPR007087")]
        assert (unnamed.name, unnamed.source, unnamed.status, unnamed.release) == (None, None, "deleted", "110.0")
        # an accession the list neither holds nor replaces says nothing of a status
        unknown = names(bgcs=[bgc(tf=("IPR999999",))], tf=[C2H2_LIST, IPR_LIST])[("tf_family", "IPR999999")]
        assert (unknown.name, unknown.status, unknown.release) == (None, None, None)

    def test_the_real_list_replaces_six_accessions_and_holds_none_of_them(self):
        from funsuite_bgc_np.bgc_annotate.tf import load_tf_list

        replaced = {entry.replaces: entry.accession for entry in load_tf_list() if entry.replaces}
        assert replaced["IPR007087"] == "IPR013087" and len(replaced) == 6 and not set(replaced) & {entry.accession for entry in load_tf_list()}
        found = names(bgcs=[bgc(tf=("IPR007087", "IPR013087"))], tf=load_tf_list())
        assert found[("tf_family", "IPR007087")].status == "deleted" and found[("tf_family", "IPR007087")].name is None
        assert (found[("tf_family", "IPR013087")].name, found[("tf_family", "IPR013087")].status) == ("Zinc finger C2H2-type", "current")

    def test_a_family_no_row_names_is_named_by_the_list_and_says_so(self):
        found = names(bgcs=[bgc(tf=("IPR001356",))], tf=[HOMEO_LIST])
        entry = found[("tf_family", "IPR001356")]
        assert (entry.name, entry.source, entry.status, entry.release) == ("Homeodomain", TF_LIST_SOURCE, "current", "110.0")

    def test_the_lists_current_name_wins_over_the_name_the_user_gave_through_the_lists_own_property(self):
        current = SimpleNamespace(accession="IPR000007", name="Tubby, C-terminal", status="current", interpro_release="110.0")  # TfListEntry.name = current_name or name_user
        assert names(bgcs=[bgc(tf=("IPR000007",))], tf=[current])[("tf_family", "IPR000007")].name == "Tubby, C-terminal"

    def test_a_row_label_is_preferred_to_the_list_and_a_blank_one_is_no_name(self):
        rows = [tf_row("IPR001138", "   ")]
        entry = names(bgcs=[bgc(tf=("IPR001138",))], rows=rows, tf=[IPR_LIST])[("tf_family", "IPR001138")]
        assert (entry.name, entry.source) == (IPR_LIST.name, TF_LIST_SOURCE)
        rows = [tf_row("IPR001138", "a name the annotator wrote")]
        assert names(bgcs=[bgc(tf=("IPR001138",))], rows=rows, tf=[IPR_LIST])[("tf_family", "IPR001138")].name == "a name the annotator wrote"

    def test_an_accession_neither_a_row_nor_the_list_knows_has_an_entry_with_no_name(self):
        entry = names(bgcs=[bgc(tf=("PF99999",))])[("tf_family", "PF99999")]
        assert (entry.name, entry.source, entry.release, entry.status) == (None, None, None, None)


class TestASubfamilyAndItsFamily:
    def test_a_panther_subfamily_has_no_name_of_its_own_and_its_family_is_written_too(self):
        rows = [cyp_row("PTHR46300:SF2", "PTHR46300", "P450, PUTATIVE (EUROFUNG)-RELATED-RELATED"), cyp_row("PTHR24296", "PTHR24296", "CYTOCHROME P450", "G2")]
        found = names([gene("G1", "cytochrome_p450", "PTHR46300:SF2"), gene("G2", "cytochrome_p450", "PTHR24296")], rows=rows)
        sub = found[("panther_family", "PTHR46300:SF2")]
        assert (sub.name, sub.source, sub.release, sub.parent) == (None, None, None, "PTHR46300")
        family = found[("panther_family", "PTHR46300")]
        assert (family.name, family.release, family.parent) == ("P450, PUTATIVE (EUROFUNG)-RELATED-RELATED", "19.0", None)
        assert found[("panther_family", "PTHR24296")].name == "CYTOCHROME P450"
        assert len([key_ for key_ in found if key_[0] == "panther_family"]) == 3

    def test_a_family_is_named_by_a_row_of_a_subfamily_and_a_release_falls_back_to_the_rows(self):
        found = names([gene("G1", "cytochrome_p450", "PTHR1:SF4")], rows=[cyp_row("PTHR1:SF4", "PTHR1", "CYTOCHROME P450", release=None)])
        assert (found[("panther_family", "PTHR1")].name, found[("panther_family", "PTHR1")].release) == ("CYTOCHROME P450", "19.0")

    def test_a_tcdb_subfamily_has_no_name_and_its_family_is_written_with_the_name_of_a_row_that_names_it(self):
        rows = [tc_row("2.A.3.10", "2.A.3", "The Amino Acid-Polyamine-Organocation (APC) Family"), tc_row("2.A.3", "2.A.3", None, "G2")]
        found = names([gene("G1", "mfs_transporter", "2.A.3.10")], rows=rows)
        sub = found[("tc_family", "2.A.3.10")]
        assert (sub.name, sub.source, sub.parent) == (None, None, "2.A.3")
        assert found[("tc_family", "2.A.3")].name == "The Amino Acid-Polyamine-Organocation (APC) Family"  # the name is in a row that cites the family, not the one that gives the subfamily id

    def test_a_cazy_family_names_its_class_and_a_family_of_no_known_class_names_none(self):
        found = names([gene("G1", "carbohydrate_active_enzyme", "GH5"), gene("G2", "glycosyltransferase", "GT2"), gene("G3", "cazy_auxiliary_activity", "XX7")])
        assert [found[("cazy_family", f)].parent for f in ("GH5", "GT2", "XX7")] == ["GH", "GT", None]
        assert class_of_family("CBM13") == "CBM" and class_of_family("GH") is None and class_of_family("GH5_7") is None


class TestEveryRowOfTheRunNotOnlyTheCitedOnes:
    def test_a_cluster_summary_names_a_transporter_family_through_a_row_no_gene_summary_cites(self):
        rows = [tc_row("3.A.1.201", "3.A.1", "The ATP-binding Cassette (ABC) Superfamily", "G9")]
        found = names(bgcs=[bgc(tc=("3.A.1",))], rows=rows)
        assert found[("tc_family", "3.A.1")].name == "The ATP-binding Cassette (ABC) Superfamily"

    def test_a_family_with_no_row_of_the_run_that_names_it_is_listed_with_no_name(self):
        found = names(bgcs=[bgc(tc=("8.A.228",))], rows=[tc_row("2.A.1", "2.A.1", "The Major Facilitator Superfamily (MFS)")])
        assert (found[("tc_family", "8.A.228")].name, found[("tc_family", "8.A.228")].source) == (None, None)
        assert ("tc_family", "2.A.1") not in found

    def test_the_first_row_by_evidence_id_gives_the_name_whatever_the_order_the_rows_come_in(self):
        rows = [tf_row("IPR001138", "name from the first row"), tf_row("IPR001138", "name from the second row", "G2")]
        wanted = min(rows, key=lambda r: r.evidence_id).feature_label
        for order in (rows, rows[::-1]):
            assert names(bgcs=[bgc(tf=("IPR001138",))], rows=order)[("tf_family", "IPR001138")].name == wanted


class TestTheRecord:
    def test_the_six_cazy_classes_are_always_written_with_cazy_orgs_names(self):
        record = build_family_names([], [], [], SUBCLASS_FROM, [])
        assert [(e.kind, e.id, e.name) for e in record.families] == [("cazy_class", k, v) for k, v in CAZY_CLASS_NAMES.items()]
        assert set(CAZY_CLASS_NAMES) == {"GH", "GT", "PL", "CE", "AA", "CBM"}
        assert (record.method, record.rule_version) == (FAMILY_NAMES_METHOD, "1")

    def test_the_entries_come_in_the_order_of_the_kinds_then_of_the_ids_whatever_the_order_of_the_rows(self):
        rows = [tc_row("2.A.1", "2.A.1", "MFS"), tc_row("2.A.11", "2.A.11", "x", "G2"), tc_row("2.A.4", "2.A.4", "y", "G3"), tf_row("IPR001138", "z", "G4"), merops_row("M12", "G5"), merops_row("C01", "G5")]
        genes = [gene("G1", "mfs_transporter", "2.A.11"), gene("G2", "mfs_transporter", "2.A.4"), gene("G3", "mfs_transporter", "2.A.1"), gene("G4", "transcription_factor", "IPR001138"),
                 gene("G5", "peptidase", "M12"), gene("G6", "peptidase", "C01"), gene("G7", "carbohydrate_active_enzyme", "GH10"), gene("G8", "carbohydrate_active_enzyme", "GH2")]
        first = build_family_names(genes, [], rows, SUBCLASS_FROM, [])
        order = [(e.kind, e.id) for e in first.families]
        assert order == [
            ("tf_family", "IPR001138"), ("tc_family", "2.A.1"), ("tc_family", "2.A.4"), ("tc_family", "2.A.11"), ("merops_family", "C01"), ("merops_family", "M12"),
            ("cazy_family", "GH2"), ("cazy_family", "GH10"), *[("cazy_class", c) for c in CAZY_CLASS_NAMES],
        ]
        shuffled = random.Random(7)
        for _ in range(5):
            mixed, mixed_genes = rows[:], genes[:]
            shuffled.shuffle(mixed), shuffled.shuffle(mixed_genes)
            assert build_family_names(mixed_genes, [], mixed, SUBCLASS_FROM, []).model_dump() == first.model_dump()

    def test_the_record_is_the_contracts_and_refuses_an_id_listed_twice(self):
        record = build_family_names([gene("G1", "peptidase", "S08")], [], [merops_row("S08")], SUBCLASS_FROM, [])
        assert FamilyNamesRecord.model_validate(json.loads(record.model_dump_json())) == record
        twice = record.model_dump(mode="json")
        twice["families"].append(copy.deepcopy(twice["families"][0]))
        with pytest.raises(ValueError, match="listed twice"):
            FamilyNamesRecord.model_validate(twice)
        with pytest.raises(ValueError):
            FamilyNamesRecord.model_validate({**record.model_dump(mode="json"), "invented": 1})

    def test_the_block_holds_no_gene_and_no_summary_text(self):
        record = build_family_names([gene("G1", "peptidase", "S08")], [], [merops_row("S08")], SUBCLASS_FROM, []).model_dump_json()
        assert "G1" not in record and "locus" not in record


class TestAGlycosyltransferaseTakesItsGtFamily:
    """T791 item 3: the class map's ``subclass_prefixes`` makes the GT family dbCAN recorded the subclass of a glycosyltransferase."""

    def test_the_class_map_says_it(self):
        klass = rc.load_resources().klass("glycosyltransferase")
        assert (klass.subclass_from, klass.subclass_prefixes) == ("cazy_family", ("GT",))

    def test_the_family_dbcan_recorded_is_the_subclass_and_a_family_of_another_class_is_never(self):
        gene_ = gene_of(run([dbcan_family("GT2"), dbcan_family("GH5")]))
        assert (gene_.protein_class, gene_.subclass, gene_.role, gene_.level) == ("glycosyltransferase", "GT2", "tailoring", "E3")
        longest = gene_of(run([dbcan_family("GT2"), dbcan_family("GT32")]))
        assert longest.subclass == "GT32"  # the longest id, as for every subclass

    def test_a_glycosyltransferase_dbcan_recorded_no_family_for_keeps_an_empty_subclass(self):
        gene_ = gene_of(run([ev("interproscan_ingest", "domain", "PF00201", qualifiers={"member": "Pfam"}, q_start=10, q_end=200)]))
        assert (gene_.protein_class, gene_.subclass) == ("glycosyltransferase", None)

    def test_the_family_the_consensus_names_is_the_subclass_as_for_every_cazy_class(self):
        gene_ = gene_of(run([cupp_group("GT31"), eggnog_cazy("GT31")], tool_runs=[*ALL_DONE, done("cupp")]))
        assert (gene_.protein_class, gene_.subclass) == ("glycosyltransferase", "GT31")

    def test_nothing_but_the_subclass_of_a_glycosyltransferase_and_the_words_that_quote_it_changes(self):
        """The class map with the two lines (T791) taken out against the shipped one, over genes of several classes: role, class, level, EC, flags, conflicts and the product are the same."""
        shipped = (RESOURCES / rc.CLASS_MAP_FILE).read_text(encoding="utf-8")
        old = shipped.replace("    subclass_from: cazy_family  # T791: the GT family dbCAN recorded (a gene whose class comes from PF00201 alone has none)\n    subclass_prefixes: [GT]\n", "")
        assert old != shipped
        rows = [
            dbcan_family("GT2", "G1"), dbcan_family("GH5", "G1"),
            dbcan_family("GT32", "G2"), dbcan_family("GH16", "G3"), dbcan_family("AA9", "G4"),
            ev("interproscan_ingest", "domain", "PF00201", "G5", qualifiers={"member": "Pfam"}, q_start=10, q_end=200),
            ev("transcription_factors", "tf_dbd_family", "IPR001138", "G6", heuristic=True, feature_label="Zn", qualifiers={"tf_role": "dbd"}),
            merops_row("S08", "G7"),
        ]
        genes = [f"G{n}" for n in range(1, 8)]
        before = run(rows, genes, res=resources_with(class_map=old)).genes
        after = run(rows, genes).genes
        differing = []
        for a, b in zip(before, after, strict=True):
            da, db = a.model_dump(mode="json"), b.model_dump(mode="json")
            if (da["subclass"], da["summary"]) != (db["subclass"], db["summary"]):
                differing.append(a.locus_tag)
                assert a.protein_class == "glycosyltransferase" and a.subclass is None and b.subclass is not None
                assert db["summary"] == da["summary"].replace("Class: glycosyltransferase.", f"Class: glycosyltransferase ({b.subclass}).")
            for field in ("subclass", "summary"):
                da.pop(field), db.pop(field)
            assert da == db, a.locus_tag
        assert differing == ["G1", "G2"]  # the two glycosyltransferases with a dbCAN GT family; G5 has none and is unchanged

    @pytest.mark.parametrize(
        "old, new",
        [
            ("    subclass_from: cazy_family  # T791: the GT family dbCAN recorded (a gene whose class comes from PF00201 alone has none)\n    subclass_prefixes: [GT]\n", "    subclass_prefixes: [GT]\n"),
            ("    subclass_prefixes: [GT]\n", "    subclass_prefixes: GT\n"),
            ("    subclass_prefixes: [GT]\n", "    subclass_prefixes: [GT, '']\n"),
        ],
    )
    def test_the_key_is_refused_unless_it_is_a_list_of_prefixes_of_a_subclass_from_class(self, old, new):
        text = (RESOURCES / rc.CLASS_MAP_FILE).read_text(encoding="utf-8").replace(old, new)
        with pytest.raises(rc.ReconciliationResourceError, match="subclass_prefixes"):
            resources_with(class_map=text)


class TestInAStepRun:
    @pytest.fixture
    def registry(self):
        saved = dict(ANNOTATORS)
        ANNOTATORS.clear()
        yield ANNOTATORS
        ANNOTATORS.clear()
        ANNOTATORS.update(saved)

    def _run(self, tmp_path: Path, registry):
        sample = _write_tree(tmp_path)
        row = peptidase("S08")
        row["qualifiers"] = {**row["qualifiers"], "catalytic_type": "serine", "clan": "SB"}  # as merops.py writes them
        annotators = [stand_in("merops", {"MWWH": [row]})]
        for annotator in annotators:
            registry[annotator.name] = type(annotator)
        scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
        return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, annotators, cpus=2)

    def test_reconciliation_writes_the_block_beside_its_other_records_and_changes_no_summary(self, tmp_path: Path, registry):
        report = self._run(tmp_path, registry)
        block = report.metadata["reconciliation"][FAMILY_NAMES_SUMMARY_KEY]
        record = FamilyNamesRecord.model_validate(block)
        by_id = {(e.kind, e.id): e for e in record.families}
        merops = by_id[("merops_family", "S08")]
        assert (merops.release, merops.source, merops.catalytic_type, merops.clan, merops.name) == ("12.5", "upstream:diamond@2.1.9", "serine", "SB", None)
        assert {kind for kind, _ in by_id} == {"merops_family", "cazy_class"}
        assert FAMILY_NAMES_SUMMARY_KEY == "family_names" and FAMILY_NAMES_METHOD.startswith("funsuite-heuristic:")
        assert "G1" not in json.dumps(block) and "TST_" not in json.dumps(block)
        assert pipeline_runner.family_names_record(report) == block

    def test_a_report_without_the_block_has_none_and_the_dataset_then_has_none(self, tmp_path: Path, registry):
        report = self._run(tmp_path, registry)
        report.metadata["reconciliation"].pop(FAMILY_NAMES_SUMMARY_KEY)
        assert pipeline_runner.family_names_record(report) is None
        report.metadata.pop("reconciliation")
        assert pipeline_runner.family_names_record(report) is None

