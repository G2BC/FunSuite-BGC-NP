"""T534 part B: a class for an E1 reference the class map has none for (``docs/bgc_annotate.md`` §6.2 P1, §23; ``resources/refhits/reference_name_to_class.tsv``).

A gene whose strongest evidence is a characterized reference (E1) can have no protein class. P1 may name one from the reference, in this order
and only for a gene with none: (1) the reference's EC numbers (a shown activity) lie in the EC group that a class of the class map *defines*
(``ec_defines``); (2) a SIGNED row of the PI's table lists the entry. An unsigned row gives no class. The pipeline lists the E1 references that got
none in ``metadata.reconciliation.reference_class``.
"""

from __future__ import annotations

import pytest

from funsuite_bgc_np.bgc_annotate import reconcile as rc
from funsuite_bgc_np.bgc_annotate import reference_class as refclass
from funsuite_bgc_np.consolidation.models import AnnotationEvidence

from test_annotation_reconcile import RESOURCES, gene_of, mutant_reconcile, pfam, ref, resources_with, run

OTHER = "PF99999"  # a Pfam domain no class of the class map names: the gene has evidence and no class
HEADER = "\t".join(refclass.COLUMNS)


def table_text(*rows: dict[str, str], version: str = "9.9.9", status: str = "proposed") -> str:
    """A name-to-class table with ``rows`` (a dict of the columns that are not empty)."""
    lines = [f"# version: {version}", f"# curation_status: {status}", HEADER]
    for row in rows:
        cells = {"database": "Swiss-Prot Fungi", "status": "proposed", "basis": "test", **row}
        lines.append("\t".join(cells.get(column, "") for column in refclass.COLUMNS))
    return "\n".join(lines) + "\n"


def signed(accession: str, protein_class: str, **extra: str) -> dict[str, str]:
    return {"accession": accession, "protein_class": protein_class, "status": "signed", "signed_by": "PI", "signed_on": "2026-10-30", **extra}


def reference(
    ec: list[str], *, gene: str = "G1", accession: str = "P00001", activity: bool = True, database: str = "Swiss-Prot Fungi", stamps: dict | None = None
) -> AnnotationEvidence:
    """A confirmed E1 reference as ``reference_homology`` writes it (T468: ``ec_transferable`` only with a shown activity); ``stamps`` are the ENZYME
    check's ``ec_normalised`` (T489)."""
    row = ref(gene, database=database, accession=accession, ec=ec, activity=activity)
    qualifiers = {**row.qualifiers, "accession": accession, **({"ec_normalised": stamps} if stamps is not None else {})}
    return row.model_copy(update={"qualifiers": qualifiers})


def the_gene(rows, **kwargs):
    result = run(rows, **kwargs)
    return gene_of(result), result


# --------------------------------------------------------------------------- the EC route


class TestTheEcRoute:
    @pytest.mark.parametrize(
        ("ec", "klass", "role"),
        [
            (["2.4.1.-"], "glycosyltransferase", "tailoring"),
            (["3.4.-.-"], "peptidase", "other_enzymatic"),
            (["2.1.1.-"], "methyltransferase", "tailoring"),
            (["2.7.8.7"], "phosphopantetheinyl_transferase", "activation_processing"),
            (["2.5.1.18"], "glutathione_s_transferase", "tailoring"),
        ],
    )
    def test_an_ec_in_the_group_that_defines_a_class_names_it_for_a_gene_with_none(self, ec, klass, role):
        rows = [pfam(OTHER), reference(ec)]
        gene, result = the_gene(rows)
        assert (gene.protein_class, gene.role, gene.level) == (klass, role, "E1")
        label = rc.load_resources().klass(klass).label
        named = "the characterized reference Swiss-Prot Fungi:P00001 (reference P00001)"
        assert f"The class {label} is named by {named}: its EC {ec[0]} lies in EC " in gene.summary and "which the class map says defines it (P1)" in gene.summary
        assert f"Role from the class {label} (named by {named})" in gene.summary
        assert rows[1].evidence_id in gene.evidence_ids  # the reference is the class's evidence
        facts = result.summary["reference_class"]
        assert facts["genes_given"] == ["G1"] and facts["given_by_route"] == {"ec": 1, "name_table": 0} and facts["unmapped_entries"] == 0

    @pytest.mark.parametrize(
        "ec",
        [
            ["2.5.1.-"],  # a partial EC above the defining group 2.5.1.18
            ["2.7.8.-"],
            ["1.14.14.1"],  # no class defines the oxidoreductases
            ["3.2.1.-"],  # the allow-list's '3.' (alpha/beta-hydrolase) is not a definition
            ["4.2.3.5"],  # the terpene cyclase's '4.2.3.' is not either (threonine synthase is a C-O lyase of that subclass)
            ["7.2.2.8"],
            [],
        ],
    )
    def test_an_ec_no_class_defines_names_no_class(self, ec):
        gene, result = the_gene([pfam(OTHER), reference(ec)])
        role = "other_enzymatic" if ec else "other_cellular"  # T825 (P20, A2): a reference that shows an activity gives a reaction class, which is evidence that the gene is an enzyme; no class, though; T826 step 4d: with no sign, a known non-enzyme function
        assert gene.protein_class is None and gene.role == role and gene.level == "E1"
        assert result.summary["reference_class"]["unmapped_genes"] == 1 and result.summary["reference_class"]["genes_given"] == []

    def test_ec_numbers_of_groups_that_define_two_classes_give_none(self):
        gene, _ = the_gene([pfam(OTHER), reference(["2.4.1.-", "3.4.-.-"])])
        assert gene.protein_class is None
        found = refclass.class_from_ecs(["2.4.1.-", "3.4.-.-"], rc.load_resources().ec_defining)
        assert found.class_id is None and "different classes: glycosyltransferase, peptidase" in found.why_not
        # an EC that no class defines says nothing, beside one that does
        assert refclass.class_from_ecs(["2.4.1.-", "1.1.1.1"], rc.load_resources().ec_defining).class_id == "glycosyltransferase"

    def test_the_longest_defining_group_wins(self):
        prefixes = refclass.defining_prefixes([("coarse", ["2.4."], ["2.4."]), ("fine", ["2.4.1.99"], ["2.4."])])
        assert refclass.class_of_ec("2.4.1.99", prefixes).class_id == "fine"
        assert refclass.class_of_ec("2.4.1.1", prefixes).class_id == "coarse"
        assert refclass.class_of_ec("2.4.1.-", prefixes).class_id == "coarse"
        assert refclass.class_of_ec("EC:2.4.2.3", prefixes).class_id == "coarse"
        assert refclass.class_of_ec("2.5.1.1", prefixes) is None and refclass.class_of_ec("not an ec", prefixes) is None

    def test_only_a_reference_that_shows_an_activity_names_a_class_by_its_ec(self):
        gene, result = the_gene([pfam(OTHER), reference(["2.4.1.-"], activity=False)])
        assert gene.protein_class is None and gene.level == "E1"
        (entry,) = result.summary["reference_class"]["unmapped"]
        assert entry["accession"] == "P00001" and entry["shown_activity"] is False and entry["ec"] == ["2.4.1.-"] and entry["genes"] == ["G1"]

    def test_an_ec_the_enzyme_check_dropped_names_nothing_and_a_renumbered_one_is_read_as_the_release_numbers_it(self):
        assert the_gene([pfam(OTHER), reference(["2.4.1.-"], stamps={"2.4.1.-": None})])[0].protein_class is None
        assert the_gene([pfam(OTHER), reference(["2.4.1.-"], stamps={"2.4.1.-": "3.4.-.-"})])[0].protein_class == "peptidase"
        assert the_gene([pfam(OTHER), reference(["2.4.1.-"], stamps={"3.1.1.1": "3.1.1.1"})])[0].protein_class == "glycosyltransferase"  # not listed: as written

    def test_a_gene_that_has_a_class_keeps_it_and_the_reference_names_none(self):
        gene, result = the_gene([pfam("PF00891"), reference(["2.1.1.-"])])
        assert gene.protein_class == "methyltransferase" and "is named by the characterized reference" not in gene.summary
        assert result.summary["reference_class"]["genes_given"] == [] and result.summary["reference_class"]["unmapped_entries"] == 0

    def test_a_reference_of_another_database_names_no_class(self):
        assert the_gene([pfam(OTHER), reference(["2.4.1.-"], database="MITE")])[0].protein_class is None

    def test_a_gene_that_is_not_e1_takes_nothing_from_a_reference(self):
        gene, result = the_gene([pfam(OTHER), ref(identity=0.4, e1=False, ec=["2.4.1.-"])])
        assert gene.protein_class is None and gene.level == "E3" and result.summary["reference_class"]["unmapped_entries"] == 0


# --------------------------------------------------------------------------- the PI's table


SEED = "Q4WZB3"  # ayg1, the one seed that names a class: its row is signed
UNSIGNED_SEED = "O14434"  # arp1, a seed no class of the class map fits: its row stays proposed with no class


class TestTheNameTable:
    def test_a_proposed_row_gives_no_class_whatever_it_names(self):
        res = resources_with(reference_class=table_text({"accession": "P00001", "protein_class": "glycosyltransferase", "status": "proposed"}))
        gene, result = the_gene([pfam(OTHER), reference(["2.4.1.-"], activity=False)], res=res)
        assert gene.protein_class is None and gene.role == "other_cellular"  # T826 step 4d: an E1 reference that shows no activity, no enzyme sign
        (entry,) = result.summary["reference_class"]["unmapped"]
        assert entry["table_row"] == {"status": "proposed", "protein_class": "glycosyltransferase", "would_give": "glycosyltransferase"}
        assert result.summary["reference_class"]["proposed_would_give"] == 1

    def test_a_signed_row_names_the_class_and_says_who_signed_it_and_when(self):
        res = resources_with(reference_class=table_text(signed("P00001", "glycosyltransferase")))
        rows = [pfam(OTHER), reference(["2.4.1.-"], activity=False)]
        gene, result = the_gene(rows, res=res)
        assert (gene.protein_class, gene.role, gene.level) == ("glycosyltransferase", "tailoring", "E1")
        assert "refhits/reference_name_to_class.tsv lists the entry P00001 as that class, signed by PI on 2026-10-30 (P1)" in gene.summary
        facts = result.summary["reference_class"]
        assert facts["given_by_route"] == {"ec": 0, "name_table": 1} and facts["given_by_class"] == {"glycosyltransferase": 1} and facts["unmapped_entries"] == 0

    def test_the_entry_need_not_show_an_activity_unless_the_policy_says_so(self):
        res = resources_with(reference_class=table_text(signed("P00001", "glycosyltransferase")))
        text = (RESOURCES / rc.POLICIES_FILE).read_text()
        strict = resources_with(policies=text.replace("name_table_needs_shown_activity: false", "name_table_needs_shown_activity: true"), reference_class=table_text(signed("P00001", "glycosyltransferase")))
        rows = [pfam(OTHER), reference(["2.4.1.-"], activity=False)]
        assert the_gene(rows, res=res)[0].protein_class == "glycosyltransferase"
        assert the_gene(rows, res=strict)[0].protein_class is None
        assert the_gene([pfam(OTHER), reference(["2.4.1.-"], activity=True)], res=strict)[0].protein_class == "glycosyltransferase"

    def test_the_ec_route_comes_first_and_a_signed_row_never_overrides_it(self):
        res = resources_with(reference_class=table_text(signed("P00001", "peptidase")))
        gene, _ = the_gene([pfam(OTHER), reference(["2.4.1.-"])], res=res)
        assert gene.protein_class == "glycosyltransferase" and "which the class map says defines it" in gene.summary

    def test_a_signed_class_the_reference_s_ec_cannot_be_consistent_with_gives_none_and_says_why(self):
        res = resources_with(reference_class=table_text(signed("P00001", "glycosyltransferase")))
        gene, _ = the_gene([pfam(OTHER), reference(["3.7.1.-"], activity=False)], res=res)
        assert gene.protein_class is None
        assert "The signed row of refhits/reference_name_to_class.tsv for Swiss-Prot Fungi:P00001 (reference P00001) names the class glycosyltransferase, which is not used" in gene.summary

    def test_the_row_is_the_entry_s_and_a_second_entry_is_not_named(self):
        res = resources_with(reference_class=table_text(signed("P00002", "glycosyltransferase")))
        assert the_gene([pfam(OTHER), reference(["2.4.1.-"], accession="P00001", activity=False)], res=res)[0].protein_class is None

    def test_the_table_is_part_of_the_reconciliation_version_and_of_the_tool_run(self):
        base = resources_with(reference_class=table_text())
        edited = resources_with(reference_class=table_text(signed("P00001", "peptidase")))
        assert edited.reference_names.sha256 != base.reference_names.sha256
        assert rc.reconciliation_version(edited, rc.thresholds()).split("-")[0] != rc.reconciliation_version(base, rc.thresholds()).split("-")[0]
        assert [d for d in rc.resource_databases(edited) if d.name == refclass.TABLE_NAME][0].sha256 == edited.reference_names.sha256
        _gene, result = the_gene([pfam(OTHER), reference(["2.4.1.-"])], res=edited)
        assert result.summary["resources"][refclass.TABLE_NAME] == {"version": "9.9.9", "sha256": edited.reference_names.sha256, "curation_status": "proposed"}

    def test_a_mutant_that_reads_an_unsigned_row_is_caught(self, monkeypatch):
        res = resources_with(reference_class=table_text({"accession": "P00001", "protein_class": "glycosyltransferase", "status": "proposed"}))
        rows = [pfam(OTHER), reference(["2.4.1.-"], activity=False)]
        assert the_gene(rows, res=res)[0].protein_class is None
        mutant = mutant_reconcile(monkeypatch, "if entry is None or not entry.signed:", "if entry is None:")
        assert gene_of(run(rows, res=res, module=mutant)).protein_class == "glycosyltransferase"  # the rule is what keeps it out

    @pytest.mark.parametrize(
        ("row", "says"),
        [
            ({"accession": "P00001", "protein_class": "no_such_class"}, "is no class of the class map"),
            ({"accession": "P00001", "status": "signed", "protein_class": "peptidase"}, "names its class, who signed it and when"),
            ({"accession": "P00001", "status": "signed", "protein_class": "", "signed_by": "PI", "signed_on": "2026-10-30"}, "names its class, who signed it and when"),
            ({"accession": "P00001", **{"status": "signed", "protein_class": "peptidase", "signed_by": "PI", "signed_on": "30/10/2026"}}, "ISO date"),
            ({"accession": "P00001", "signed_by": "PI"}, "carries no signature"),
            ({"accession": "P00001", "status": "reviewed"}, "status must be one of"),
            ({"accession": "P00001", "basis": ""}, "states its basis"),
            ({"accession": "p-1"}, "named by its UniProt accession"),
            ({"accession": "P00001", "database": "MIBiG"}, "named by its UniProt accession"),
        ],
    )
    def test_a_row_that_breaks_the_rules_is_refused(self, row, says):
        with pytest.raises(refclass.ReferenceClassError, match=says):
            refclass.parse_table(table_text(row), ["peptidase", "glycosyltransferase"])

    def test_a_table_with_a_duplicate_row_a_wrong_header_or_no_metadata_is_refused(self):
        with pytest.raises(refclass.ReferenceClassError, match="listed twice"):
            refclass.parse_table(table_text({"accession": "P00001"}, {"accession": "P00001"}), [])
        with pytest.raises(refclass.ReferenceClassError, match="the header must be"):
            refclass.parse_table(table_text().replace("accession", "acc"), [])
        with pytest.raises(refclass.ReferenceClassError, match="no '# version"):
            refclass.parse_table(table_text().replace("# version: 9.9.9\n", ""), [])
        with pytest.raises(refclass.ReferenceClassError, match="columns, not"):
            refclass.parse_table(table_text().rstrip("\n") + "\nSwiss-Prot Fungi\tP00001\n", [])

    def test_the_table_states_its_own_review_status_and_a_reviewed_one_holds_no_row_that_waits_for_a_signature(self):
        classes = ["peptidase", "glycosyltransferase"]
        assert refclass.TABLE_STATUSES == ("proposed", "reviewed")
        with pytest.raises(refclass.ReferenceClassError, match="curation_status is one of proposed, reviewed, not 'signed'"):
            refclass.parse_table(table_text(status="signed"), classes)
        with pytest.raises(refclass.ReferenceClassError, match="no '# curation_status"):
            refclass.parse_table(table_text().replace("# curation_status: proposed\n", ""), classes)
        waiting = {"accession": "P00001", "protein_class": "peptidase"}
        assert refclass.parse_table(table_text(waiting), classes).counts()["proposed_with_a_class"] == 1  # an unreviewed table may propose
        with pytest.raises(refclass.ReferenceClassError, match=r"a reviewed table has no proposed row that names a class \(P00001\)"):
            refclass.parse_table(table_text(waiting, status="reviewed"), classes)
        # what a reviewed table holds: signed rows, seeds no class fits (no_class) and, still allowed, a seed proposed with no class
        reviewed = refclass.parse_table(
            table_text(signed("P00001", "peptidase"), {"accession": "P00002"}, {"accession": "P00003", "status": "no_class"}, status="reviewed"), classes
        )
        assert reviewed.curation_status == "reviewed"
        assert reviewed.counts() == {"rows": 3, "signed": 1, "proposed": 1, "proposed_with_a_class": 0, "no_class": 1}
        assert not reviewed.by_key[("Swiss-Prot Fungi", "P00003")].signed

    def test_a_no_class_row_names_no_class_and_carries_no_signature(self):
        classes = ["peptidase", "glycosyltransferase"]
        assert refclass.STATUSES == ("proposed", "signed", "no_class")
        with pytest.raises(refclass.ReferenceClassError, match="a no_class row names no class \\('peptidase'\\)"):
            refclass.parse_table(table_text({"accession": "P00001", "status": "no_class", "protein_class": "peptidase"}), classes)
        with pytest.raises(refclass.ReferenceClassError, match="a no_class row carries no signature"):
            refclass.parse_table(table_text({"accession": "P00001", "status": "no_class", "signed_by": "PI", "signed_on": "2026-10-30"}), classes)
        with pytest.raises(refclass.ReferenceClassError, match="status must be one of"):
            refclass.parse_table(table_text({"accession": "P00001", "status": "declined"}), classes)


class TestTheShippedTable:
    def test_it_is_the_eight_seeds_reviewed_with_the_one_row_that_names_a_class_signed(self):
        table = rc.load_resources().reference_names
        assert table.curation_status == "reviewed" and table.version == "1.2.0"
        assert {row.entry_name for row in table.rows} == {
            "GLIK_ASPFU", "GLIT_ASPFU", "AYG1_ASPFU", "ARP1_ASPFU", "TPCI_ASPFU", "TPCK_ASPFU", "TPCL_ASPFU", "HELE_ASPFU"
        }  # gliK, gliT, ayg1, arp1, tpcI, tpcK, tpcL and helE
        assert table.counts() == {"rows": 8, "signed": 1, "proposed": 0, "proposed_with_a_class": 0, "no_class": 7}
        (the_signed,) = [row for row in table.rows if row.signed]
        assert (the_signed.accession, the_signed.protein_class, the_signed.reference_name) == (SEED, "alpha_beta_hydrolase", "Heptaketide hydrolyase ayg1")
        assert (the_signed.signed_by, the_signed.signed_on) == ("Alexandre Rafael Lenz", "2026-12-08") and "AB hydrolase superfamily" in the_signed.basis
        others = [row for row in table.rows if row.accession != SEED]
        assert all(row.status == "no_class" and row.protein_class is None and row.signed_by is None and row.signed_on is None for row in others)
        assert all("read and left without a class (no_class)" in row.note for row in others) and all(row.basis and row.note for row in table.rows)

    def test_the_signed_seed_names_its_class_and_a_seed_no_class_fits_names_none(self):
        gene, result = the_gene([pfam(OTHER), reference(["3.7.1.-"], accession=SEED, activity=False)])
        assert (gene.protein_class, gene.role, gene.level) == ("alpha_beta_hydrolase", "tailoring", "E1")
        assert f"lists the entry {SEED} as that class, signed by Alexandre Rafael Lenz on 2026-12-08 (P1)" in gene.summary
        facts = result.summary["reference_class"]
        assert facts["given_by_route"] == {"ec": 0, "name_table": 1} and facts["unmapped_entries"] == 0 and facts["proposed_would_give"] == 0
        assert facts["routes"][1]["curation_status"] == "reviewed" and facts["routes"][1]["proposed_with_a_class"] == 0
        # a seed left unsigned names nothing, and the report says so
        unsigned_gene, unsigned = the_gene([pfam(OTHER), reference(["4.2.1.94"], accession=UNSIGNED_SEED, activity=False)])
        assert unsigned_gene.protein_class is None and unsigned_gene.level == "E1"
        (entry,) = unsigned.summary["reference_class"]["unmapped"]
        assert entry["accession"] == UNSIGNED_SEED and entry["table_row"] == {"status": "no_class", "protein_class": None, "would_give": None}

    def test_the_same_row_unsigned_gives_no_class_and_the_report_says_what_a_signature_would_give(self):
        text = (RESOURCES / "refhits" / "reference_name_to_class.tsv").read_text(encoding="utf-8")
        line = next(line for line in text.splitlines() if line.split("\t")[1:2] == [SEED])
        cells = line.split("\t")
        cells[refclass.COLUMNS.index("status")], cells[refclass.COLUMNS.index("signed_by")], cells[refclass.COLUMNS.index("signed_on")] = "proposed", "", ""
        unsigned = text.replace(line, "\t".join(cells)).replace("# curation_status: reviewed\n", "# curation_status: proposed\n", 1)
        gene, result = the_gene([pfam(OTHER), reference(["3.7.1.-"], accession=SEED, activity=False)], res=resources_with(reference_class=unsigned))
        assert gene.protein_class is None and gene.role == "other_cellular"  # P20 step 4d: an E1 reference that shows no activity, no enzyme sign
        (entry,) = result.summary["reference_class"]["unmapped"]
        assert entry["table_row"] == {"status": "proposed", "protein_class": "alpha_beta_hydrolase", "would_give": "alpha_beta_hydrolase"}
        assert result.summary["reference_class"]["proposed_would_give"] == 1


# --------------------------------------------------------------------------- the class map and the report


class TestTheClassMap:
    def test_the_classes_that_define_an_ec_group_are_the_five_the_card_seeds(self):
        res = rc.load_resources()
        assert {prefix.text: prefix.class_id for prefix in res.ec_defining} == {
            "2.1.1.": "methyltransferase",
            "2.4.": "glycosyltransferase",
            "2.5.1.18": "glutathione_s_transferase",
            "2.7.8.7": "phosphopantetheinyl_transferase",
            "3.4.": "peptidase",
        }
        # a defining group is inside the class's own allow-list, never one of the broad ones
        for klass in res.classes:
            for group in klass.ec_defines:
                assert group.startswith(klass.ec_prefixes) and len(group.rstrip(".").split(".")) >= 2

    @pytest.mark.parametrize(
        ("edit", "says"),
        [
            (('    ec_defines: ["2.4."]  # ENZYME subclass 2.4: glycosyltransferases\n', '    ec_defines: ["3.2."]\n'), "is outside the class's ec_prefixes"),
            (('    ec_defines: ["2.4."]  # ENZYME subclass 2.4: glycosyltransferases\n', '    ec_defines: ["2.4.", "2.4."]\n'), "is claimed by"),
            (('    ec_defines: ["2.4."]  # ENZYME subclass 2.4: glycosyltransferases\n', '    ec_defines: ["glycosyl"]\n'), "is not an EC group"),
        ],
    )
    def test_a_malformed_ec_defines_is_refused(self, edit, says):
        text = (RESOURCES / rc.CLASS_MAP_FILE).read_text()
        assert edit[0] in text
        with pytest.raises(rc.ReconciliationResourceError, match=says):
            resources_with(class_map=text.replace(*edit))

    def test_the_class_map_documents_the_key_and_the_version_moved(self):
        text = (RESOURCES / rc.CLASS_MAP_FILE).read_text()
        assert "#   ec_defines:   the EC groups whose IUBMB name is this protein class itself" in text
        major, minor, *_ = (int(part) for part in rc.load_resources().versions["class_map"].split("."))
        assert (major, minor) >= (1, 8)  # T534 moved it to 1.8.0; a later card (T634: label_step_0) moves it again

    def test_p1_names_the_two_routes_and_a_malformed_block_is_refused(self):
        text = (RESOURCES / rc.POLICIES_FILE).read_text()
        for edit in (("routes: [ec, name_table]", "routes: [name_table, ec]"), ("database: Swiss-Prot Fungi\n      routes", "database: MIBiG\n      routes"), ("      name_table_needs_shown_activity: false\n", "      name_table_needs_shown_activity: maybe\n")):
            assert edit[0] in text
            with pytest.raises(rc.ReconciliationResourceError, match="P1 class_from_reference names the database"):
                resources_with(policies=text.replace(*edit, 1))


class TestTheReport:
    def test_the_unmapped_entries_are_listed_by_entry_with_the_genes_they_leave_without_a_class(self):
        rows = [
            pfam(OTHER, "G1"), reference(["1.1.-.-"], gene="G1", accession="P00001", activity=False),
            pfam(OTHER, "G2"), reference(["1.1.-.-"], gene="G2", accession="P00001", activity=False),
            pfam(OTHER, "G3"), reference(["4.2.1.94"], gene="G3", accession="P00003", activity=True),
            pfam(OTHER, "G4"), reference(["2.4.1.-"], gene="G4", accession="P00004", activity=True),
        ]
        result = run(rows, ["G1", "G2", "G3", "G4"])
        facts = result.summary["reference_class"]
        assert facts["method"] == "funsuite-heuristic:class-from-reference"
        assert (facts["genes_given_a_class"], facts["genes_given"], facts["unmapped_entries"], facts["unmapped_genes"]) == (1, ["G4"], 2, 3)
        first, second = facts["unmapped"]  # most genes first, then by accession
        assert (first["accession"], first["genes"], first["shown_activity"], first["table_row"]) == ("P00001", ["G1", "G2"], False, None)
        assert (second["accession"], second["genes"], second["shown_activity"], second["ec"]) == ("P00003", ["G3"], True, ["4.2.1.94"])
        assert facts["routes"][0]["defining_ec_groups"]["3.4."] == "peptidase" and "left without one" in facts["note"]

    def test_the_entry_of_the_report_is_the_closest_reference_the_table_lists_else_the_closest_one(self):
        """A gene can have several E1 references (an ortholog at 0.99 beside the seed's own entry at 0.90): the PI signs the entry, so the report
        shows the table's when the table lists one of them, and the closest reference otherwise."""
        listed = reference(["4.2.1.94"], accession=UNSIGNED_SEED, activity=False)
        closer = reference(["4.2.1.94"], accession="P00009", activity=False)
        listed = listed.model_copy(update={"identity": 0.90})
        closer = closer.model_copy(update={"identity": 0.99})
        (entry,) = the_gene([pfam(OTHER), closer, listed])[1].summary["reference_class"]["unmapped"]
        assert entry["accession"] == UNSIGNED_SEED and entry["table_row"] == {"status": "no_class", "protein_class": None, "would_give": None}
        (entry,) = the_gene([pfam(OTHER), closer])[1].summary["reference_class"]["unmapped"]
        assert entry["accession"] == "P00009" and entry["table_row"] is None
        # and a signed row is read for its entry even beside a closer reference the table does not list
        signed_entry = reference(["3.7.1.-"], accession=SEED, activity=False).model_copy(update={"identity": 0.90})
        closer_hydrolase = reference(["3.7.1.-"], accession="P00009", activity=False).model_copy(update={"identity": 0.99})
        assert the_gene([pfam(OTHER), closer_hydrolase, signed_entry])[0].protein_class == "alpha_beta_hydrolase"

    def test_the_resource_is_listed_with_its_curation_status(self):
        _gene, result = the_gene([pfam(OTHER), reference(["2.4.1.-"])])
        entry = result.summary["resources"][refclass.TABLE_NAME]
        assert entry["curation_status"] == "reviewed" and entry["version"] == "1.2.0"
