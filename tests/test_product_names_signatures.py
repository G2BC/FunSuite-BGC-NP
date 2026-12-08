"""T778: a gene whose own sequence matches a protein signature is not named "hypothetical protein" (policy P18, rungs N6, N6a, N6b, N6c; ``docs/bgc_annotate.md`` §29 item 15).

T780 (the user's decision of 2026-11-11, option B): an InterPro Family entry, or a PANTHER family of the signed table, whose signatures cover less than ``product_family_min_coverage`` of the
protein names the gene as the part it matches, "<name> domain-containing protein"; the floor stays for "xxx family protein", the claim about the whole protein.

The cases are **real cut-down records** of the 368-Starship batch of 2026-11-05 (``tests/fixtures/product_names/signature_genes.json``: the InterProScan ``domain`` rows of one
gene for each cause that left a gene unnamed) run through the package's own naming functions, plus synthetic rows for the rules a record cannot show alone. The two signed
tables give a name only from a row the PI has signed; the tests sign rows in memory and never write one into the package.
"""

from __future__ import annotations

import csv
import dataclasses
import importlib.util
import io
import json
import re
from pathlib import Path
from typing import Any

import pytest
import yaml
from test_product_name_rungs import RESOURCES, gene_of, ipr, named, resources_with, run

from funsuite_bgc_np.bgc_annotate import product_names as pn
from funsuite_bgc_np.bgc_annotate import reconcile as rc
from funsuite_bgc_np.bgc_annotate import signature_names as sig
from funsuite_bgc_np.consolidation.models import INFERENCE_PATTERN
from funsuite_bgc_np.defaults import TOOL_DEFAULTS

REPO = Path(__file__).resolve().parents[1]
NAMING = RESOURCES / "naming"
FIXTURE = json.loads((REPO / "tests" / "fixtures" / "product_names" / "signature_genes.json").read_text())["genes"]
RULES = pn.load_rules()
POLICY = rc.load_resources().product_policy
VALUES = TOOL_DEFAULTS["bgc_annotate"]
SIGNED = dataclasses.replace(RULES, superfamilies=RULES.superfamilies.all_proposals_signed(), members=RULES.members.all_proposals_signed())


def as_proposed(table: sig.SignatureTable) -> sig.SignatureTable:
    """The table with no row signed: what it was before the review, and what a row added later is until it is signed."""
    rows = tuple(dataclasses.replace(row, status="proposed", signed_by=None, signed_on=None) for row in table.rows)
    return dataclasses.replace(table, curation_status="proposed", rows=rows, by_key={row.key: row for row in rows})


#: Every row of the package's two tables is signed (RULES); UNSIGNED reads the same rows as proposals, to show that a name comes only from a signed row.
UNSIGNED = dataclasses.replace(RULES, superfamilies=as_proposed(RULES.superfamilies), members=as_proposed(RULES.members))


def rows_of(case: str) -> tuple[list[rc.Row], int]:
    gene = FIXTURE[case]
    return [
        rc.Row(
            evidence_id=r["evidence_id"], annotator="interproscan_ingest", tool="InterProScan", feature_type="domain", feature_id=r["feature_id"], feature_label=r["feature_label"],
            evidence_class="sequence_model_match", level_hint=r["level_hint"], qualifiers=r["qualifiers"], q_start=r["q_start"], q_end=r["q_end"], db_name=r["db_name"], db_version=r["db_version"],
        )
        for r in gene["rows"]
    ], gene["protein_length"]


def outcome(case: str, rules: pn.ProductNameRules = RULES) -> pn.SignatureOutcome:
    rows, length = rows_of(case)
    return pn.signature_outcome(rows, length, rules, POLICY, VALUES)


def name_of(case: str, rules: pn.ProductNameRules = RULES) -> tuple[str | None, str | None]:
    found = outcome(case, rules)
    return (found.product.name, found.rung) if found.product else (None, None)


# --------------------------------------------------------------------------------------- the real records, one for each cause

#: case -> (name and rung if no row of the two tables were signed, name and rung as built: every row is signed)
REAL = {
    "no_rows": ((None, None), (None, None)),
    "no_signature_that_names": ((None, None), (None, None)),
    # homologous superfamilies (Q1): only a signed row names them, and a broad fold is proposed none
    "superfamily_kinase_like": ((None, None), ("protein kinase-like domain-containing protein", "N6b_superfamily_name")),
    "superfamily_mads_box": ((None, None), ("MADS-box domain-containing protein", "N6b_superfamily_name")),
    "superfamily_p_loop_broad_fold": ((None, None), (None, None)),
    # CDD and PANTHER signatures InterPro has not integrated (Q4): one signed table; PANTHER's own text is never copied
    "panther_signed_name": ((None, None), ("NB-ARC and TPR domain-containing protein", "N6a_signed_member_name")),
    "cdd_signed_name": ((None, None), ("Ty1/Copia RNase H domain-containing protein", "N6a_signed_member_name")),
    "panther_signed_none": ((None, None), (None, None)),  # PANTHER's text is 'AMELOGENIN', a tooth protein
    # families named after a toxin, a cluster or an organism, and a Domain entry named after a cluster protein (Q3): the identifier forms
    "family_names_a_locus_tag": (("YDR124W family protein", "N6c_signature_identifier"), ("YDR124W family protein", "N6c_signature_identifier")),
    "family_named_after_a_cluster": (("PF28515 family protein", "N6c_signature_identifier"), ("PF28515 family protein", "N6c_signature_identifier")),
    "domain_named_after_a_cluster_protein": (("PF28402 domain-containing protein", "N6c_signature_identifier"), ("PF28402 domain-containing protein", "N6c_signature_identifier")),
    # a Domain entry keeps InterPro's curated name (Q2), an inverted name is put in order (rule 1), a name that already says domain-containing is accepted (rule 2)
    "domain_with_a_founding_member_symbol": (("JmjC domain-containing protein", "N6_interpro_name"),) * 2,
    "domain_inverted_integrase": (("integrase catalytic core domain-containing protein", "N6_interpro_name"),) * 2,
    "domain_inverted_reverse_transcriptase": (("reverse transcriptase domain-containing protein", "N6_interpro_name"),) * 2,
    "domain_inverted_psq": (("Psq-type HTH DNA-binding domain-containing protein", "N6_interpro_name"),) * 2,
    "domain_inverted_rhodopsin": (("rhodopsin domain-containing protein", "N6_interpro_name"),) * 2,
    "family_already_domain_containing": (("zinc finger BED domain-containing protein", "N6_interpro_name"),) * 2,
    # repeats (rule 3)
    "repeat_only": (("ankyrin repeat-containing protein", "N6_interpro_name"),) * 2,
    "repeat_and_domain": (("ankyrin repeat and NWD NACHT-NTPase domain-containing protein", "N6_interpro_name"),) * 2,
    # the 0.60 coverage floor stays for "xxx family protein" (T780): a Family entry that covers less names the PART it matches, "xxx domain-containing protein"
    "family_under_the_floor_duf": (("DUF3716 domain-containing protein", "N6_interpro_name"),) * 2,
    "domain_wins_over_a_longer_family_under_the_floor": (("DUF6606 domain-containing protein", "N6_interpro_name"),) * 2,
    # ... and when the cleaning rules refuse the Family entry's name (a founding member's), the identifier form of a Domain entry, never a locus tag or "family protein"
    "family_under_the_coverage_floor": (("PTHR42085 domain-containing protein", "N6c_signature_identifier"),) * 2,
    "family_under_the_floor_name_refused_pfam": (("PF06140 domain-containing protein", "N6c_signature_identifier"),) * 2,
    "family_covering_the_protein_name_refused_pfam": (("PF06140 family protein", "N6c_signature_identifier"),) * 2,
    # a PANTHER family of the signed table: "reverse transcriptase family protein" at coverage, "reverse transcriptase domain-containing protein" under the floor (a signed row only)
    "panther_family_under_the_floor": ((None, None), ("reverse transcriptase domain-containing protein", "N6a_signed_member_name")),
    "panther_family_covering_the_protein": ((None, None), ("reverse transcriptase family protein", "N6a_signed_member_name")),
    # the only genes of the batch that carry a signature and stay unnamed: a PRINTS fingerprint of a virus protein family (no HMM identifier, and the family's name is a founding member's)
    "family_fingerprint_named_after_a_virus_protein": ((None, None), (None, None)),
}


class TestTheRealRecords:
    def test_every_case_of_the_fixture_is_tested_and_the_other_way_round(self):
        assert set(FIXTURE) == set(REAL)

    @pytest.mark.parametrize("case", sorted(REAL))
    def test_the_name_with_no_row_signed_and_as_built_with_every_row_signed(self, case):
        unsigned, signed = REAL[case]
        assert name_of(case, UNSIGNED) == unsigned, case
        assert name_of(case) == name_of(case, SIGNED) == signed, case

    def test_a_gene_the_batch_kept_unnamed_is_named_by_the_signature_it_carries(self):
        # 15 of the 20 genes were 'hypothetical protein' in the kept trees (the others are the Domain / Family cases, named by N6 before the rules changed)
        unnamed = [case for case, gene in FIXTURE.items() if gene["kept_source"] == "none"]
        assert len(unnamed) >= 15
        assert {c for c in unnamed if name_of(c, UNSIGNED)[0] is None and name_of(c)[0] is not None} >= {"superfamily_kinase_like", "panther_signed_name", "cdd_signed_name"}

    def test_a_gene_that_carries_a_signature_and_stays_unnamed_says_which_rule_refused_it(self):
        # T780: 2 genes of the 368-Starship batch (SSB0005214.1_g01320, SSB0005275.1_g01220) and no other carry a signature and stay unnamed: a PRINTS fingerprint of a Geminivirus
        # replication protein family, whose entry name is a founding member's ("AL1") and which has no HMM identifier (2.D: a fingerprint is no HMM)
        found = outcome("family_fingerprint_named_after_a_virus_protein", SIGNED)
        assert found.product is None and found.carries
        assert [(r.code, r.signature) for r in found.refusals] == [(pn.REFUSAL_FAMILY_NAMED_AFTER, "IPR001301"), (pn.REFUSAL_NO_IDENTIFIER, "IPR001301")]
        for case in ("no_rows", "no_signature_that_names", "superfamily_p_loop_broad_fold", "panther_signed_none"):
            assert not outcome(case, SIGNED).carries, case

    def test_a_signature_that_waits_for_a_signature_is_listed_and_a_signed_none_is_listed_as_the_decision_it_is(self):
        waiting = {(a.table, a.key, a.state) for a in outcome("superfamily_kinase_like", UNSIGNED).awaiting}
        assert waiting == {(pn.SUPERFAMILY_FILE, "IPR011009", pn.AWAIT_PROPOSED_NAME)}
        assert {(a.key, a.state) for a in outcome("superfamily_p_loop_broad_fold", UNSIGNED).awaiting} == {("IPR027417", pn.AWAIT_PROPOSED_NONE)}
        # as built every row is signed: nothing waits for a signature, and a signed `none` is listed as the decision it is
        assert not [a for a in outcome("superfamily_kinase_like").awaiting if a.state in (pn.AWAIT_PROPOSED_NAME, pn.AWAIT_PROPOSED_NONE)]
        assert {(a.key, a.state) for a in outcome("superfamily_p_loop_broad_fold").awaiting} == {("IPR027417", pn.AWAIT_SIGNED_NONE)}
        assert {(a.key, a.state) for a in outcome("panther_signed_none", SIGNED).awaiting} == {("PANTHER PTHR10039", pn.AWAIT_SIGNED_NONE)}

    def test_the_identifier_name_records_the_signature_and_its_release(self):
        found = outcome("family_named_after_a_cluster").product
        assert found is not None and found.signature == ("Pfam", "PF28515", "38.2")
        assert found.inferences == ("protein motif:Pfam:PF28515",)
        tag = outcome("family_names_a_locus_tag").product
        assert tag is not None and tag.signature == ("InterPro", "IPR021264", None) and tag.inferences == ("protein motif:InterPro:IPR021264",)


    def test_each_new_rung_cites_the_signature_it_rests_on_as_an_insdc_inference(self):
        superfamily = outcome("superfamily_kinase_like", SIGNED).product
        assert superfamily is not None and superfamily.inferences == ("protein motif:InterPro:IPR011009",)
        panther, cdd = outcome("panther_signed_name", SIGNED).product, outcome("cdd_signed_name", SIGNED).product
        assert panther is not None and panther.inferences == ("protein motif:PANTHER:PTHR35205",)
        assert cdd is not None and cdd.inferences == ("protein motif:CDD:cd09272",)
        for product in (superfamily, panther, cdd):
            assert all(INFERENCE_PATTERN.match(value) for value in product.inferences)


# --------------------------------------------------------------------------------------- the tables

HEADER_SF = "accession\tentry_name\tname\tstatus\tsigned_by\tsigned_on\tbasis\tnote"
HEADER_MEMBER = "database\taccession\tsignature_name\tkind\tname\tstatus\tsigned_by\tsigned_on\tbasis\tnote"


def table(header: str, *lines: str, version: str = "1.0.0", status: str = "proposed") -> str:
    return f"# version: {version}\n# curation_status: {status}\n{header}\n" + "\n".join(lines) + "\n"


def sf_row(name: str = "protein kinase-like domain-containing protein", state: str = "signed", note: str = "", accession: str = "IPR011009") -> str:
    signature = "\tpi\t2026-11-12" if state == "signed" else "\t\t"
    return f"{accession}\tProtein kinase-like domain superfamily\t{name}\t{state}{signature}\tbasis\t{note}"


def with_superfamilies(text: str) -> pn.ProductNameRules:
    return dataclasses.replace(RULES, superfamilies=sig.parse_superfamilies(text, RULES.name_rules.qc))


class TestTheSignedTables:
    def test_both_tables_are_data_reviewed_and_list_what_the_batch_showed(self):
        assert RULES.superfamilies.curation_status == RULES.members.curation_status == "reviewed"
        assert (RULES.superfamilies.version, RULES.members.version) == ("1.1.1", "1.1.1")
        assert (RULES.superfamilies.counts()["rows"], RULES.members.counts()["rows"]) == (139, 162)
        # every row is signed, the names and the `none` rows alike; a name comes only from a signed row
        assert (RULES.superfamilies.counts()["signed"], RULES.members.counts()["signed"]) == (139, 162)
        assert RULES.superfamilies.counts()["signed_with_a_name"] == 93 and RULES.members.counts()["signed_with_a_name"] == 84
        assert RULES.superfamilies.counts()["signed_none"] == 46 and RULES.members.counts()["signed_none"] == 78
        assert {(row.signed_by, row.signed_on) for row in (*RULES.superfamilies.rows, *RULES.members.rows)} == {("Alexandre Rafael Lenz", "2026-12-07")}

    def test_a_table_says_reviewed_only_when_every_row_is_signed(self):
        assert sig.parse_superfamilies(table(HEADER_SF, sf_row(), status="reviewed"), RULES.name_rules.qc).curation_status == "reviewed"
        # a row added later is proposed, gives no name, and the table says proposed with it
        later = table(HEADER_SF, sf_row(), sf_row(state="proposed", accession="IPR036879"), status="proposed")
        assert sig.parse_superfamilies(later, RULES.name_rules.qc).counts()["proposed"] == 1
        assert as_proposed(RULES.superfamilies).counts()["signed"] == 0 and UNSIGNED.superfamilies.curation_status == "proposed"

    def test_a_proposed_row_gives_no_name_a_signed_row_does_and_a_signed_none_gives_none(self):
        case = "superfamily_kinase_like"
        assert name_of(case, with_superfamilies(table(HEADER_SF, sf_row(state="proposed")))) == (None, None)
        assert name_of(case, with_superfamilies(table(HEADER_SF, sf_row(state="signed")))) == ("protein kinase-like domain-containing protein", "N6b_superfamily_name")
        assert name_of(case, with_superfamilies(table(HEADER_SF, sf_row(name="none", state="signed", note="a broad fold")))) == (None, None)
        # a row for another entry says nothing about this one
        assert name_of(case, with_superfamilies(table(HEADER_SF, sf_row(accession="IPR036879")))) == (None, None)

    def test_the_name_of_a_signed_row_is_the_pis_not_the_entrys(self):
        found = name_of("superfamily_kinase_like", with_superfamilies(table(HEADER_SF, sf_row(name="kinase fold family protein"))))
        assert found == ("kinase fold family protein", "N6b_superfamily_name")

    @pytest.mark.parametrize(
        "text, says",
        [
            ("# version: 1\n" + HEADER_SF + "\n", "curation_status"),
            (table("accession\tname", sf_row()), "the header must be"),
            (table(HEADER_SF, sf_row(accession="PF00001")), "IPR accession"),
            (table(HEADER_SF, sf_row(state="maybe")), "status must be"),
            (table(HEADER_SF, sf_row().replace("\tpi\t2026-11-12", "\t\t")), "who signed it and when"),
            (table(HEADER_SF, sf_row().replace("2026-11-12", "yesterday")), "ISO date"),
            (table(HEADER_SF, sf_row(state="proposed").replace("proposed\t\t", "proposed\tpi\t")), "carries no signature"),
            (table(HEADER_SF, sf_row(name="none", state="proposed")), "says why"),
            (table(HEADER_SF, sf_row(name="protein kinase-like protein kinase")), "forms"),
            (table(HEADER_SF, sf_row(name="Uncharacterized kinase domain-containing protein")), "QC"),
            (table(HEADER_SF, sf_row(), sf_row()), "twice"),
            (table(HEADER_SF, sf_row(), status="approved"), "curation_status must be"),
            (table(HEADER_SF, sf_row(), sf_row(state="proposed", accession="IPR036879"), status="reviewed"), "only when every row is signed"),
            (table(HEADER_SF, sf_row().replace("\tbasis\t", "\t\t")), "basis"),
        ],
    )
    def test_a_table_that_breaks_its_rules_is_refused(self, text, says):
        with pytest.raises(sig.SignatureTableError, match=says):
            sig.parse_superfamilies(text, RULES.name_rules.qc)

    def test_the_member_table_checks_its_database_accession_and_kind(self):
        good = "PANTHER\tPTHR24198\tANKYRIN\tfamily\tankyrin repeat-containing protein\tproposed\t\t\tb\t"
        assert sig.parse_members(table(HEADER_MEMBER, good), pn.MEMBER_DATABASES).rows[0].key == ("PANTHER", "PTHR24198")
        for bad, says in (
            (good.replace("PANTHER\t", "Pfam\t", 1), "database must be"),
            (good.replace("PTHR24198", "cd00001"), "no PANTHER accession"),
            (good.replace("\tfamily\t", "\tfold\t"), "kind must be"),
        ):
            with pytest.raises(sig.SignatureTableError, match=says):
                sig.parse_members(table(HEADER_MEMBER, bad), pn.MEMBER_DATABASES)

    def test_a_table_that_breaks_its_rules_stops_reconciliation_with_the_file_named(self):
        text = (NAMING / "superfamily_names.tsv").read_text().replace("protein kinase-like domain-containing protein", "protein kinase-like", 1)
        with pytest.raises(rc.ReconciliationResourceError, match="superfamily_names"):
            resources_with(tables={pn.SUPERFAMILY_FILE: text})

    def test_the_tables_are_part_of_the_reconciliation_version(self):
        res, values = rc.load_resources(), rc.thresholds()
        text = (NAMING / "superfamily_names.tsv").read_text()
        row = "IPR011009\tProtein kinase-like domain superfamily\tprotein kinase-like domain-containing protein\tsigned\tAlexandre Rafael Lenz\t2026-12-07"
        signed = text.replace(row, row.replace("2026-12-07", "2026-12-08"), 1)  # one signature of one row
        assert signed != text
        other = resources_with(tables={pn.SUPERFAMILY_FILE: signed})
        assert rc.reconciliation_version(other, values).split("-")[0] != rc.reconciliation_version(res, values).split("-")[0]

    def test_every_name_the_tables_write_passes_the_qc_and_the_guidelines_forms(self):
        for row in (*RULES.superfamilies.rows, *RULES.members.rows):
            if row.name is not None:
                assert RULES.name_rules.qc(row.name) is None, row
                assert sig.NAME_FORM.match(row.name), row
                assert not RULES.name_rules.pathway_reason(row.name, RULES.compounds.stems), row
        # PANTHER's own text is never copied: a name written in capitals, with '-RELATED' or a locus tag, is refused
        for row in RULES.members.rows:
            if row.name is not None:
                assert not re.search(r"-related|\bafu_orthologue\b|\bAFU[A-Z]?_", row.name, re.I) and row.name != row.name.upper(), row

    def test_every_row_states_its_basis_and_a_none_says_why(self):
        for row in (*RULES.superfamilies.rows, *RULES.members.rows):
            assert row.basis
            if row.name is None:
                assert row.note, row

    def test_a_broad_fold_is_a_signed_none(self):
        for accession in ("IPR027417", "IPR036397", "IPR012337", "IPR043502", "IPR036691", "IPR009057"):  # P-loop NTPase, RNase H (2), DNA/RNA polymerase, EEP, homeodomain-like
            row = RULES.superfamilies.get(accession)
            assert row is not None and row.name is None and row.signed and row.note, accession

    def test_a_row_is_listed_for_every_signature_the_batch_leaves_to_the_tables(self):
        """The rows are the keys the audit of the 368-Starship batch showed: the six kinds of case above have a row."""
        for accession in ("IPR011009", "IPR036879", "IPR011333", "IPR036770", "IPR032675"):
            assert RULES.superfamilies.get(accession) is not None, accession
        for database, accession in (("CDD", "cd14688"), ("CDD", "cd12148"), ("PANTHER", "PTHR10039"), ("PANTHER", "PTHR33481")):
            assert RULES.members.get(database, accession) is not None, accession
        assert RULES.members.get("PANTHER", "PTHR10039").name is None  # AMELOGENIN


# --------------------------------------------------------------------------------------- rungs N6 (rules 1 to 4)


def entry(accession: str, name: str, kind: str, start: int, end: int, *, member: str = "Pfam", feature_id: str | None = None, db_version: str = "38.2") -> rc.Row:
    return rc.Row(
        evidence_id=f"e{accession[3:]}{start:05d}".ljust(20, "0")[:20], annotator="interproscan_ingest", tool="InterProScan", feature_type="domain",
        feature_id=feature_id or f"PF{accession[3:]}", feature_label=name, evidence_class="sequence_model_match", level_hint="E3",
        qualifiers={"member": member, "interpro": accession, "interpro_description": name, "interpro_type": kind}, q_start=start, q_end=end, db_name=member, db_version=db_version,
    )


def stem_of(name: str, kind: str = "Domain") -> str | None:
    return RULES.name_rules.entry_stem(name, kind).name


def best(rows: list[rc.Row], length: int | None = 300, rules: pn.ProductNameRules = RULES) -> tuple[str | None, str | None]:
    found = pn.signature_outcome(rows, length, rules, POLICY, VALUES)
    return (found.product.name, found.rung) if found.product else (None, None)


class TestInterproEntryNames:
    def test_every_entry_rule_has_the_real_entries_it_was_written_for_and_each_one_fires(self):
        for rule in RULES.name_rules.entry_rules:
            assert rule.examples, rule.id
            for example in rule.examples:
                accession, name = example.split(" ", 1)
                assert re.fullmatch(r"IPR[0-9]{6}", accession), example
                kinds = sorted(rule.types) if rule.types else ["Domain", "Family", "Repeat"]
                fired = [rule.id in RULES.name_rules.entry_rewrite(name, kind)[1] for kind in kinds]
                assert any(fired), (rule.id, example)

    @pytest.mark.parametrize(
        "name, kind, stem",
        [
            ("Integrase, catalytic core", "Domain", "integrase catalytic core"),  # the card's examples
            ("Zinc finger, RING-type", "Domain", "RING-type zinc finger"),
            ("DNA binding HTH domain, Psq-type", "Domain", "Psq-type HTH DNA-binding domain"),
            ("Rhodopsin domain, fungi", "Domain", "rhodopsin domain"),
            ("Reverse transcriptase, RNA-dependent DNA polymerase", "Domain", "reverse transcriptase"),
            ("Zinc finger BED domain-containing", "Family", "zinc finger BED domain-containing"),
            ("Spore killer, N-terminal domain", "Domain", "spore killer domain"),  # a position is not part of a name (2.F)
            ("BCS1, N-terminal", "Domain", "BCS1"),
            ("Glycoside hydrolase, family 3, N-terminal", "Domain", "glycoside hydrolase family 3"),
            ("Thiamin pyrophosphokinase, eukaryotic", "Domain", "thiamin pyrophosphokinase"),  # a kingdom is not (2.E)
            ("HAT, C-terminal dimerisation domain", "Domain", "HAT dimerization domain"),  # American spelling (2.A)
            ("Homogentisate 1,2-dioxygenase, C-terminal domain", "Domain", "homogentisate 1,2-dioxygenase domain"),  # a comma between digits stays
            ("DNA2/NAM7 helicase, helicase domain", "Domain", "DNA2/NAM7 helicase domain"),
            ("Domain of unknown function (DUF3723), N-terminal domain", "Domain", "DUF3723 domain"),
            ("Repeat of unknown function DUF7104", "Repeat", "DUF7104 repeat"),
            ("Tetratricopeptide repeat 2", "Repeat", "tetratricopeptide repeat"),
            ("Leucine-rich repeat, typical subtype", "Repeat", "leucine-rich repeat"),
            ("Peptidase C2, calpain, catalytic domain", "Domain", "peptidase C2 calpain catalytic domain"),
        ],
    )
    def test_an_inverted_name_is_put_in_order_and_never_cleaned_away(self, name, kind, stem):
        assert stem_of(name, kind) == stem

    def test_an_entry_the_rules_do_not_cover_gives_no_stem_and_the_next_rule_is_tried(self):
        assert stem_of("Uncharacterized protein y4pG/y4sC, wHTH domain") is None  # 2.F: a first word to avoid
        assert RULES.name_rules.entry_stem("Uncharacterized protein y4pG/y4sC, wHTH domain", "Domain").refusal == "forbidden_first_word"

    def test_the_entry_rules_change_no_name_of_rungs_n3_and_n5(self):
        # the shared cleaning is untouched: a reference's name with a comma is still refused, a KO definition keeps its words
        assert RULES.name_rules.clean("Integrase, catalytic core").name is None
        assert RULES.name_rules.clean("Zinc finger, C2H2-type").name == "C2H2-type zinc finger"
        assert RULES.name_rules.clean("dimerisation domain protein").name == "dimerisation domain protein"

    def test_a_domain_keeps_interpros_curated_name_even_when_it_looks_like_a_gene_symbol(self):
        for accession, name, expected in (
            ("IPR003347", "JmjC domain", "JmjC domain-containing protein"),
            ("IPR006600", "HTH CenpB-type DNA-binding domain", "HTH CenpB-type DNA-binding domain-containing protein"),
            ("IPR063679", "HAC6, N-terminal domain", "HAC6 domain-containing protein"),
            ("IPR062105", "HrmB/C, middle domain", "HrmB/C middle domain-containing protein"),
        ):
            assert best([entry(accession, name, "Domain", 10, 100)]) == (expected, "N6_interpro_name"), name

    def test_the_symbol_test_stays_for_a_family_entry_and_for_a_reference_name(self):
        rows = [entry("IPR900001", "Hri1 family", "Family", 10, 290, feature_id="PF90001")]
        assert best(rows) == ("PF90001 family protein", "N6c_signature_identifier")  # refused by N6 (a founding member's name), named by its identifier
        assert RULES.name_rules.family_reason("Hri1 family", RULES.compounds.stems)
        assert RULES.name_rules.symbol_reason("Hri1 family") == "Hri1"

    def test_a_name_that_is_already_a_guidelines_name_is_accepted(self):
        assert best([entry("IPR900002", "Multifunctional ankyrin repeat domain-containing protein", "Domain", 10, 290)]) == (
            "multifunctional ankyrin repeat domain-containing protein", "N6_interpro_name",
        )
        assert best([entry("IPR052035", "Zinc finger BED domain-containing", "Family", 10, 290)]) == ("zinc finger BED domain-containing protein", "N6_interpro_name")
        # a name that contains the words elsewhere is not a Guidelines name
        assert best([entry("IPR900003", "Alpha/beta hydrolase domain-containing protein 17C-like", "Domain", 10, 290)]) == ("PF900003 domain-containing protein", "N6c_signature_identifier")

    def test_a_repeat_entry_gives_a_repeat_containing_protein(self):
        assert best([entry("IPR002110", "Ankyrin repeat", "Repeat", 10, 100)]) == ("ankyrin repeat-containing protein", "N6_interpro_name")
        assert best([entry("IPR001680", "WD40 repeat", "Repeat", 10, 100), entry("IPR019734", "Tetratricopeptide repeat", "Repeat", 120, 150)]) == (
            "WD40 repeat-containing protein", "N6_interpro_name",
        )  # two repeats: the longer coverage alone

    def test_a_domain_and_a_repeat_give_both_ordered_by_coverage_with_one_hyphen_at_the_end(self):
        domain, repeat = entry("IPR000719", "Protein kinase domain", "Domain", 10, 200), entry("IPR002110", "Ankyrin repeat", "Repeat", 210, 260)
        assert best([domain, repeat]) == ("protein kinase domain and ankyrin repeat-containing protein", "N6_interpro_name")
        longer_repeat = entry("IPR002110", "Ankyrin repeat", "Repeat", 10, 200)
        assert best([entry("IPR000719", "Protein kinase domain", "Domain", 210, 260), longer_repeat]) == ("ankyrin repeat and protein kinase domain-containing protein", "N6_interpro_name")

    def test_two_domains_give_the_longer_one_alone_and_a_repeat_the_domain_already_says_is_not_added(self):
        a, b = entry("IPR000719", "Protein kinase domain", "Domain", 10, 200), entry("IPR001452", "SH3 domain", "Domain", 210, 260)
        assert best([a, b]) == ("protein kinase domain-containing protein", "N6_interpro_name")
        overlap = [entry("IPR900010", "Ankyrin repeat domain", "Domain", 10, 200), entry("IPR002110", "Ankyrin repeat", "Repeat", 210, 260)]
        assert best(overlap) == ("ankyrin repeat domain-containing protein", "N6_interpro_name")

    def test_a_family_that_covers_the_protein_still_comes_first(self):
        rows = [entry("IPR900001", "Shikimate dehydrogenase", "Family", 10, 290), entry("IPR000719", "Protein kinase domain", "Domain", 10, 290), entry("IPR002110", "Ankyrin repeat", "Repeat", 10, 90)]
        assert best(rows) == ("shikimate dehydrogenase family protein", "N6_interpro_name")

    def test_a_family_under_the_floor_gives_way_to_the_domain_and_names_the_part_alone(self):
        under = entry("IPR900001", "Shikimate dehydrogenase", "Family", 10, 100)
        assert best([under]) == ("shikimate dehydrogenase domain-containing protein", "N6_interpro_name")
        assert pn.signature_outcome([under], 300, RULES, POLICY, VALUES).refusals == ()  # it named the gene: nothing was refused
        assert best([under, entry("IPR000719", "Protein kinase domain", "Domain", 120, 290)]) == ("protein kinase domain-containing protein", "N6_interpro_name")
        # no protein length, no coverage: "family protein" (the whole protein) cannot be shown, "domain-containing protein" (the part) needs none
        assert best([entry("IPR900001", "Shikimate dehydrogenase", "Family", 10, 290)], length=None) == ("shikimate dehydrogenase domain-containing protein", "N6_interpro_name")


# --------------------------------------------------------------------------------------- a Family entry under the coverage floor (T780)


def coverage_of(rows: list[rc.Row], length: int) -> float:
    return pn._covered([(int(r.q_start), int(r.q_end)) for r in rows]) / length


class TestAFamilyEntryUnderTheCoverageFloor:
    """T780 (the user's decision of 2026-11-11, option B): "xxx family protein" says the whole protein belongs to the family, so the floor (``product_family_min_coverage``, 0.60) stays for that claim; a
    Family entry that covers less names the protein as the part it matches, "xxx domain-containing protein" (the Guidelines' 3.B and 3.A d)."""

    def test_the_floor_is_the_one_of_the_policy(self):
        assert float(POLICY.setting("family_coverage", VALUES)) == 0.60

    def test_a_duf_family_under_the_floor_is_named_by_its_duf_as_the_part_it_matches(self):
        rows, length = rows_of("family_under_the_floor_duf")
        assert coverage_of(rows, length) < 0.60  # the real record: IPR022190 covers 26 % of 219 residues (DUF3716)
        found = outcome("family_under_the_floor_duf")
        assert (found.product.name, found.rung) == ("DUF3716 domain-containing protein", "N6_interpro_name")
        assert found.refusals == () and found.carries  # it named the gene: nothing was refused
        assert found.product.inferences == ("protein motif:Pfam:PF12511",) and found.product.evidence_ids == tuple(sorted(r.evidence_id for r in rows if r.qualifiers.get("interpro") == "IPR022190"))

    def test_the_same_entry_keeps_the_family_form_where_it_covers_the_protein_and_takes_the_part_form_where_it_does_not(self):
        under, under_length = rows_of("family_under_the_floor_name_refused_pfam")
        covering, covering_length = rows_of("family_covering_the_protein_name_refused_pfam")
        assert {r.qualifiers["interpro"] for r in under} == {r.qualifiers["interpro"] for r in covering} >= {"IPR009311"}  # one InterPro entry on two real genes: 45 % of 188 residues and exactly 60 % of 125
        assert coverage_of([r for r in under if r.qualifiers["interpro_type"] == "Family"], under_length) < 0.60 <= coverage_of([r for r in covering if r.qualifiers["interpro_type"] == "Family"], covering_length)
        # the entry's own name is a founding member's (IFI6/IFI27), so the identifier form of rung N6c: "family protein" only for the covering gene
        assert name_of("family_covering_the_protein_name_refused_pfam") == ("PF06140 family protein", "N6c_signature_identifier")
        assert name_of("family_under_the_floor_name_refused_pfam") == ("PF06140 domain-containing protein", "N6c_signature_identifier")
        product = outcome("family_under_the_floor_name_refused_pfam").product
        assert product is not None and product.signature == ("Pfam", "PF06140", "38.2") and product.inferences == ("protein motif:Pfam:PF06140",)

    def test_no_name_made_from_a_signature_says_family_protein_unless_the_signature_covers_the_floor(self):
        """The mutant that drops the floor fails here too: over the 27 real records, every N6, N6a and N6c name that ends "family protein" rests on signatures covering 60 % or more of the protein."""
        seen = 0
        for case in FIXTURE:
            for rules in (RULES, SIGNED):
                found = outcome(case, rules)
                if found.product is None or found.rung not in ("N6_interpro_name", "N6a_signed_member_name", "N6c_signature_identifier") or not found.product.name.endswith(" family protein"):
                    continue
                rows, length = rows_of(case)
                cited = {r.qualifiers.get("interpro") or (r.db_name, r.feature_id) for r in rows if r.evidence_id in found.product.evidence_ids}
                signature = [r for r in rows if (r.qualifiers.get("interpro") or (r.db_name, r.feature_id)) in cited]  # every member signature of the entry, not only the one an identifier cites
                assert coverage_of(signature, length) >= 0.60, (case, found.product.name)
                seen += 1
        assert seen >= 4  # the covering families of the fixture: a locus tag, a cluster, the Pfam pair, a PANTHER family

    def test_a_domain_entry_that_names_the_gene_is_kept_even_where_the_family_under_the_floor_covers_more(self):
        rows, length = rows_of("domain_wins_over_a_longer_family_under_the_floor")
        family = [r for r in rows if r.qualifiers.get("interpro_type") == "Family"]
        domain = [r for r in rows if r.qualifiers.get("interpro_type") == "Domain"]
        assert coverage_of(family, length) < 0.60 and coverage_of(family, length) > coverage_of(domain, length)  # the OTU deubiquitinase A20 family covers 58 % of 1,731 residues, DUF6606 9 %
        assert name_of("domain_wins_over_a_longer_family_under_the_floor") == ("DUF6606 domain-containing protein", "N6_interpro_name")
        assert FIXTURE["domain_wins_over_a_longer_family_under_the_floor"]["kept_product"] == "DUF6606 domain-containing protein"  # the kept tree (rule version 3) named it the same way

    def test_a_repeat_entry_is_kept_too_and_two_families_under_the_floor_are_taken_in_the_order_of_their_coverage(self):
        under_short = entry("IPR900001", "Shikimate dehydrogenase", "Family", 10, 100)
        under_long = entry("IPR900002", "Chorismate mutase", "Family", 120, 290)
        assert best([under_short, entry("IPR002110", "Ankyrin repeat", "Repeat", 120, 150)]) == ("ankyrin repeat-containing protein", "N6_interpro_name")
        assert best([under_short, under_long], length=400) == ("chorismate mutase domain-containing protein", "N6_interpro_name")  # 171 residues before 91
        # a Family entry that covers the protein still comes first, and with a "family protein" name
        assert best([under_short, entry("IPR900004", "Chorismate lyase", "Family", 10, 290)]) == ("chorismate lyase family protein", "N6_interpro_name")

    def test_a_family_name_the_cleaning_rules_refuse_is_still_refused_under_the_floor_and_takes_the_part_form_of_the_identifier(self):
        found = outcome("family_under_the_coverage_floor", SIGNED)  # the real record: "Uncharacterized protein AN11006-like", a founding member's name, PANTHER only
        assert [(r.code, r.signature) for r in found.refusals] == [(pn.REFUSAL_FAMILY_NAMED_AFTER, "IPR038883")]
        assert (found.product.name, found.rung) == ("PTHR42085 domain-containing protein", "N6c_signature_identifier")
        assert found.product.signature == ("PANTHER", "PTHR42085", "19.0")
        # the locus tag an entry names carries the "family" qualifier only (2.E): under the floor the entry takes the identifier of its signature instead

        def cluster(start: int, end: int) -> list[rc.Row]:
            return [entry("IPR900004", "Cluster protein AFUB_079030", "Family", start, end, feature_id="PF90004")]

        assert best(cluster(10, 290)) == ("AFUB_079030 family protein", "N6c_signature_identifier")
        assert best(cluster(10, 100)) == ("PF90004 domain-containing protein", "N6c_signature_identifier")
        # a Domain entry named after a pathway or a compound is not an under-the-floor case: its identifier form is the one it always had
        assert best([entry("IPR059857", "Pneumocandin biosynthesis cluster protein B-like, C-terminal domain", "Domain", 10, 100, feature_id="PF28402")]) == ("PF28402 domain-containing protein", "N6c_signature_identifier")

    def test_a_family_under_the_floor_names_the_gene_before_an_identifier_a_superfamily_or_nothing_does(self):
        refused = entry("IPR900001", "Aflatoxin biosynthesis regulator", "Family", 10, 290, feature_id="PF90001")  # covers the protein, name refused: an identifier
        under = entry("IPR900002", "Shikimate dehydrogenase", "Family", 10, 100)
        superfamily = entry("IPR011009", "Protein kinase-like domain superfamily", "Homologous_superfamily", 20, 250, member="SUPERFAMILY", feature_id="SSF56112")
        assert best([refused]) == ("PF90001 family protein", "N6c_signature_identifier")
        assert best([refused, under]) == ("shikimate dehydrogenase domain-containing protein", "N6_interpro_name")  # a clean entry name outranks an identifier, as a clean Domain entry does
        assert best([under, superfamily], rules=SIGNED) == ("shikimate dehydrogenase domain-containing protein", "N6_interpro_name")

    def test_a_panther_family_of_the_signed_table_follows_the_floor_and_a_proposed_row_still_gives_no_name(self):
        assert name_of("panther_family_covering_the_protein", SIGNED) == ("reverse transcriptase family protein", "N6a_signed_member_name")
        assert name_of("panther_family_under_the_floor", SIGNED) == ("reverse transcriptase domain-containing protein", "N6a_signed_member_name")
        assert name_of("panther_family_under_the_floor", UNSIGNED) == (None, None)  # a row nobody has signed
        assert pn._family_name_as_part("reverse transcriptase family protein") == "reverse transcriptase domain-containing protein"
        for not_a_family_name in (None, "BTB domain-containing protein", "kinase-like protein", " family protein"):
            assert pn._family_name_as_part(not_a_family_name) is None

    def test_the_summary_of_reconciliation_counts_no_unnamed_gene_for_the_floor(self):
        """The audit's "unnamed although the gene carries a signature" has no family_below_coverage entry any more for an InterPro Family entry; the only refusal of the floor left is a signed name that is not a family name."""
        refusals = {r.code for case in FIXTURE for r in outcome(case, SIGNED).refusals}
        assert pn.REFUSAL_FAMILY_BELOW_COVERAGE not in refusals


# --------------------------------------------------------------------------------------- rung N6c


class TestTheIdentifierRung:
    def test_a_family_that_names_a_locus_tag_takes_it_with_the_family_qualifier(self):
        yeast = entry("IPR021264", "Subtelomeric hrmA-associated cluster protein AFUB_079030/YDR124W-like", "Family", 10, 290)
        found = pn.signature_outcome([yeast], 300, RULES, POLICY, VALUES).product
        assert found is not None and found.name == "YDR124W family protein" and found.source == "funsuite:N6c_signature_identifier"
        species = entry("IPR900004", "Cluster protein AFUB_079030", "Family", 10, 290, feature_id="PF90004")
        assert best([species]) == ("AFUB_079030 family protein", "N6c_signature_identifier")  # the species locus tag when it is the only one

    def test_a_domain_never_takes_a_locus_tag_only_the_identifier_of_its_signature(self):
        rows = [entry("IPR047092", "Subtelomeric hrmA-associated cluster protein AFUB_079030/YDR124W-like, helical bundle domain", "Domain", 10, 100, feature_id="PF28501")]
        assert best(rows) == ("PF28501 domain-containing protein", "N6c_signature_identifier")

    def test_the_identifier_is_the_one_of_the_most_preferred_member_with_a_name_no_database_refuses(self):
        rows = [
            entry("IPR900005", "Aflatoxin biosynthesis regulator", "Family", 10, 290, member="PANTHER", feature_id="PTHR90005"),
            entry("IPR900005", "Aflatoxin biosynthesis regulator", "Family", 10, 290, member="SMART", feature_id="SM90005"),
            entry("IPR900005", "Aflatoxin biosynthesis regulator", "Family", 10, 290, member="Pfam", feature_id="PF90005"),
        ]
        assert best(rows) == ("PF90005 family protein", "N6c_signature_identifier")
        assert best(rows[:2]) == ("SM90005 family protein", "N6c_signature_identifier")
        assert best(rows[:1]) == ("PTHR90005 family protein", "N6c_signature_identifier")
        prints = [entry("IPR900006", "Aflatoxin biosynthesis regulator", "Family", 10, 290, member="PRINTS", feature_id="PR90006")]
        found = pn.signature_outcome(prints, 300, RULES, POLICY, VALUES)
        assert found.product is None and found.carries and found.refusals[-1].code == pn.REFUSAL_NO_IDENTIFIER  # a fingerprint is no HMM

    def test_a_repeat_and_a_domain_entry_get_their_own_qualifier(self):
        assert best([entry("IPR900007", "Biosynthesis cluster protein repeat", "Repeat", 10, 90, feature_id="PF90007")]) == ("PF90007 repeat-containing protein", "N6c_signature_identifier")

    def test_the_policy_narrows_the_entry_types_the_rung_names(self):
        text = (RESOURCES / rc.POLICIES_FILE).read_text().replace("identifier_entry_types: [Family, Domain, Repeat]", "identifier_entry_types: [Family]")
        policy = resources_with(policies=text).product_policy
        domain = [entry("IPR059857", "Pneumocandin biosynthesis cluster protein B-like, C-terminal domain", "Domain", 10, 100, feature_id="PF28402")]
        assert pn.signature_outcome(domain, 300, RULES, policy, VALUES).product is None
        assert pn.signature_outcome(domain, 300, RULES, POLICY, VALUES).product.name == "PF28402 domain-containing protein"

    def test_a_name_from_a_table_or_from_n6_outranks_an_identifier(self):
        refused = entry("IPR900001", "Aflatoxin biosynthesis regulator", "Family", 10, 290, feature_id="PF90001")
        superfamily = entry("IPR011009", "Protein kinase-like domain superfamily", "Homologous_superfamily", 20, 250, member="SUPERFAMILY", feature_id="SSF56112")
        assert best([refused, superfamily], rules=UNSIGNED) == ("PF90001 family protein", "N6c_signature_identifier")
        assert best([refused, superfamily]) == best([refused, superfamily], rules=SIGNED) == ("protein kinase-like domain-containing protein", "N6b_superfamily_name")
        assert best([refused, entry("IPR000719", "Protein kinase domain", "Domain", 20, 250, feature_id="PF00069")], rules=SIGNED) == ("protein kinase domain-containing protein", "N6_interpro_name")

    def test_the_longer_superfamily_names_the_gene_and_a_signed_member_outranks_a_superfamily(self):
        a = entry("IPR011009", "Protein kinase-like domain superfamily", "Homologous_superfamily", 10, 100, member="SUPERFAMILY", feature_id="SSF56112")
        b = entry("IPR036879", "Transcription factor, MADS-box superfamily", "Homologous_superfamily", 10, 200, member="SUPERFAMILY", feature_id="SSF55455")
        assert best([a, b], rules=SIGNED) == ("MADS-box domain-containing protein", "N6b_superfamily_name")
        cdd = rc.Row(
            evidence_id="c" * 20, annotator="interproscan_ingest", tool="InterProScan", feature_type="domain", feature_id="cd14688", feature_label="bZIP", evidence_class="sequence_model_match",
            level_hint="E3", qualifiers={"member": "CDD"}, q_start=10, q_end=60, db_name="CDD", db_version="3.21",
        )
        assert best([a, b, cdd], rules=SIGNED) == ("bZIP domain-containing protein", "N6a_signed_member_name")

    def test_a_family_name_of_a_member_table_needs_the_coverage_a_domain_name_does_not(self):
        pther = rc.Row(
            evidence_id="d" * 20, annotator="interproscan_ingest", tool="InterProScan", feature_type="domain", feature_id="PTHR33481", feature_label="REVERSE TRANSCRIPTASE",
            evidence_class="sequence_model_match", level_hint="E3", qualifiers={"member": "PANTHER"}, q_start=10, q_end=60, db_name="PANTHER", db_version="19.0",
        )
        # T780: 'reverse transcriptase family protein' would claim the whole protein; the family covers 17 % of 300 residues, so it names the part it matches
        assert best([pther], rules=SIGNED) == ("reverse transcriptase domain-containing protein", "N6a_signed_member_name")
        assert best([pther], length=None, rules=SIGNED) == ("reverse transcriptase domain-containing protein", "N6a_signed_member_name")
        assert best([pther], length=60, rules=SIGNED) == ("reverse transcriptase family protein", "N6a_signed_member_name")
        domain = dataclasses.replace(pther, feature_id="PTHR47843", feature_label="BTB DOMAIN-CONTAINING PROTEIN-RELATED")
        assert best([domain], rules=SIGNED) == ("BTB domain-containing protein", "N6a_signed_member_name")


# --------------------------------------------------------------------------------------- the ladder, the policy, reconciliation


class TestTheLadderAndTheGuarantee:
    def test_the_new_rungs_follow_n6_in_the_policy_and_the_ladder(self):
        assert pn.RUNGS[-5:] == ("N6_interpro_name", "N6a_signed_member_name", "N6b_superfamily_name", "N6c_signature_identifier", "N6d_structure_label_name")  # N6d (T287) is the bottom rung
        assert [rung for rung, _label in POLICY.rungs] == list(pn.RUNGS)
        assert POLICY.rule_version == "7" and POLICY.signatures.identifier_entry_types == ("Family", "Domain", "Repeat")
        assert POLICY.signatures.identifier_members == ("Pfam", "NCBIFAM", "SMART", "PIRSF", "HAMAP", "PANTHER")
        assert RULES.name_rules.version == "1.1.1"  # 1.1.1: the review status alone

    def test_a_policy_without_its_signatures_section_or_with_an_unknown_pattern_is_refused(self):
        text = (RESOURCES / rc.POLICIES_FILE).read_text()
        with pytest.raises(rc.ReconciliationResourceError, match="signatures section"):
            resources_with(policies=text.replace("    signatures:\n      identifier_entry_types", "    signaturez:\n      identifier_entry_types", 1))
        with pytest.raises(rc.ReconciliationResourceError, match="no_such_pattern|lacks"):
            resources_with(policies=text.replace("locus_tag_patterns: [orf_budding_yeast,", "locus_tag_patterns: [no_such_pattern, orf_budding_yeast,", 1))

    def test_a_name_of_an_earlier_rung_is_never_replaced_by_a_signature_name(self):
        from test_product_name_rungs import ev

        rows = [
            ipr("IPR001128", "Cytochrome P450", "Family", 10, 290, pfam_id="PF00067"),
            ev(
                "interproscan_ingest", "domain", "SSF56112", q_start=20, q_end=250,
                qualifiers={"member": "SUPERFAMILY", "interpro": "IPR011009", "interpro_type": "Homologous_superfamily", "interpro_description": "Protein kinase-like domain superfamily"},
            ),
        ]
        assert named(rows, length=300) == ("cytochrome P450", "N4_family_name")

    def test_the_cdd_and_panther_rows_are_cited_by_their_own_accession_and_an_integrated_one_by_its_entry(self):
        from test_product_name_rungs import ev

        cdd = ev("interproscan_ingest", "domain", "cd14688", q_start=10, q_end=60, qualifiers={"member": "CDD"})
        integrated = ev("interproscan_ingest", "domain", "cd00593", q_start=10, q_end=60, qualifiers={"member": "CDD", "interpro": "IPR000999", "interpro_type": "Domain", "interpro_description": "Ribonuclease III domain"})
        pther = ev("interproscan_ingest", "domain", "PTHR24198", q_start=10, q_end=60, qualifiers={"member": "PANTHER"})
        policy = rc.load_resources().product_policy
        cited = [pn.render_inference(policy, rc.Row.of(r)) for r in (cdd, integrated, pther)]
        assert cited == ["protein motif:CDD:cd14688", "protein motif:InterPro:IPR000999", "protein motif:PANTHER:PTHR24198"]

    def test_reconciliation_names_a_gene_by_n6_and_counts_the_genes_that_stay_unnamed_with_the_rule_that_refused_each(self):
        from test_product_name_rungs import ev

        under = ipr("IPR900001", "Shikimate dehydrogenase", "Family", 10, 100, gene="G2", pfam_id="PF90001")
        # a PRINTS fingerprint of a family named after a founding member (T780: the only kind of signature the batch leaves a gene unnamed for): no HMM identifier, no name
        fingerprint = ev(
            "interproscan_ingest", "domain", "PR00228", "G4", q_start=44, q_end=58,
            qualifiers={"member": "PRINTS", "interpro": "IPR001301", "interpro_type": "Family", "interpro_description": "Geminivirus AL1 replication-associated protein, CLV type"},
        )
        # (a superfamily no class of the class map names)
        superfamily = ev(
            "interproscan_ingest", "domain", "SSF53681", "G3", q_start=20, q_end=250,
            qualifiers={"member": "SUPERFAMILY", "interpro": "IPR001920", "interpro_type": "Homologous_superfamily", "interpro_description": "Asp/Glu racemase"},
        )
        rows = [ipr("IPR000719", "Protein kinase domain", "Domain", 10, 200, gene="G1", pfam_id="PF00069"), under, superfamily, fingerprint]
        # as built the superfamily's row is signed and names the gene
        built = run(rows, length=300, genes=["G1", "G2", "G3", "G4"])
        g3 = gene_of(built, "G3")
        assert (g3.product, g3.product_source) == ("Asp/Glu racemase family protein", "funsuite:N6b_superfamily_name")
        assert g3.predicted_product_inferences == ["protein motif:InterPro:IPR001920"]
        assert built.summary["product_names"]["signatures"]["genes_awaiting_signature"] == 0 and built.summary["product_names"]["signatures"]["awaiting"] == []
        assert built.summary["product_names"]["signatures"]["tables"][pn.SUPERFAMILY_FILE]["curation_status"] == "reviewed"
        assert built.summary["product_names"]["predicted_product_by_rung"] == {"N6_interpro_name": 2, "N6b_superfamily_name": 1}
        # the same row before anybody signed it (what a row added later is): no name, and the summary lists the signature as waiting
        text = (NAMING / "superfamily_names.tsv").read_text()
        row = "IPR001920\tAsp/Glu racemase\tAsp/Glu racemase family protein\tsigned\tAlexandre Rafael Lenz\t2026-12-07"
        assert row in text
        unsigned = text.replace(row, "IPR001920\tAsp/Glu racemase\tAsp/Glu racemase family protein\tproposed\t\t", 1).replace("# curation_status: reviewed", "# curation_status: proposed", 1)
        result = run(rows, length=300, genes=["G1", "G2", "G3", "G4"], res=resources_with(tables={pn.SUPERFAMILY_FILE: unsigned}))
        g1, g2, g3, g4 = (gene_of(result, tag) for tag in ("G1", "G2", "G3", "G4"))
        assert (g1.product, g1.product_source) == ("protein kinase domain-containing protein", "funsuite:N6_interpro_name")
        assert g1.predicted_product_inferences == ["protein motif:Pfam:PF00069"]
        assert (g2.product, g2.product_source) == ("shikimate dehydrogenase domain-containing protein", "funsuite:N6_interpro_name")  # T780: the Family entry under the floor names the part
        for gene in (g3, g4):
            assert (gene.product, gene.product_source) == ("hypothetical protein", "none")
        summary = result.summary["product_names"]["signatures"]
        assert summary["genes_unnamed_with_a_signature"] == 1 and summary["unnamed_by_refusal"] == {"family_named_after_toxin_cluster_organism": 1}
        assert summary["genes_awaiting_signature"] == 1
        assert summary["awaiting"] == [{"table": pn.SUPERFAMILY_FILE, "key": "IPR001920", "label": "Asp/Glu racemase", "state": "proposed_name", "genes": 1}]
        assert summary["identifier_names"] == [] and summary["genes_unnamed_by_a_signed_none"] == 0
        assert summary["tables"][pn.SUPERFAMILY_FILE]["rows"] == 139 and summary["tables"][pn.SUPERFAMILY_FILE]["curation_status"] == "proposed"
        assert result.summary["product_names"]["predicted_product_by_rung"] == {"N6_interpro_name": 2}

    def test_reconciliation_records_the_signature_and_release_of_an_identifier_name(self):
        row = ipr("IPR900001", "Aflatoxin biosynthesis regulator", "Family", 10, 290, pfam_id="PF90001")
        result = run([row], length=300)
        gene = gene_of(result)
        assert (gene.product, gene.product_source) == ("PF90001 family protein", "funsuite:N6c_signature_identifier")
        assert gene.predicted_product_inferences == ["protein motif:Pfam:PF90001"]
        # the test rows record no database release (the batch's Pfam rows record 38.2, see TestTheRealRecords): the summary says "not recorded", never a release it made up
        assert result.summary["product_names"]["signatures"]["identifier_names"] == [{"database": "Pfam", "signature": "PF90001", "release": None, "genes": 1}]

    def test_no_role_class_level_flag_or_conflict_reads_a_signature_name(self):
        rows = [ipr("IPR000719", "Protein kinase domain", "Domain", 10, 200, pfam_id="PF00069")]
        with_name, without = run(rows, length=300), run(rows, length=None)
        a, b = gene_of(with_name), gene_of(without)
        assert a.product != b.product or a.product_source == b.product_source
        assert (a.role, a.level, a.protein_class, a.flag_names, a.conflicts, a.evidence_ids) == (b.role, b.level, b.protein_class, b.flag_names, b.conflicts, b.evidence_ids)


# --------------------------------------------------------------------------------------- the audit script


def audit_module():
    spec = importlib.util.spec_from_file_location("product_name_audit", REPO / "tests" / "benchmark" / "product_name_audit.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_tree(tmp_path: Path, cases: list[str]) -> Path:
    tree = tmp_path / "SSBTEST.1"
    (tree / "bgc_annotate" / "evidence").mkdir(parents=True)
    (tree / "bgc_annotate" / "interproscan").mkdir()
    columns = "locus_tag protein_id bgc_ids evidence_id seq_key annotator tool tool_version db_name db_version method feature_type feature_id feature_label q_start q_end score score_kind evalue identity q_coverage t_coverage evidence_class level_hint qualifiers".split()
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=columns, delimiter="\t", lineterminator="\n")
    writer.writeheader()
    genes, fasta = [], []
    for case in cases:
        gene = FIXTURE[case]
        tag = f"SSBTEST.1_{case}"
        genes.append({"locus_tag": tag, "product": gene["kept_product"], "product_source": gene["kept_source"]})
        fasta.append(f">{tag}\n{'M' * gene['protein_length']}\n")
        for r in gene["rows"]:
            writer.writerow(
                {**dict.fromkeys(columns, ""), "locus_tag": tag, "evidence_id": r["evidence_id"], "annotator": "interproscan_ingest", "tool": "InterProScan", "db_name": r["db_name"], "db_version": r["db_version"],
                 "feature_type": "domain", "feature_id": r["feature_id"], "feature_label": r["feature_label"] or "", "q_start": r["q_start"], "q_end": r["q_end"], "level_hint": r["level_hint"],
                 "evidence_class": "sequence_model_match", "qualifiers": json.dumps(r["qualifiers"])}
            )
    (tree / "bgc_annotate" / "evidence" / "interproscan_ingest.tsv").write_text(out.getvalue())
    (tree / "bgc_annotate" / "interproscan" / "proteins.fasta").write_text("".join(fasta))
    (tree / "bgc_annotate" / "bgc_annotate.json").write_text(json.dumps({"genes": genes}))
    return tree


class TestTheAuditScript:
    def test_it_reports_the_three_numbers_the_refusals_and_the_signatures_that_wait(self, tmp_path, capsys):
        cases = ["no_rows", "superfamily_kinase_like", "panther_signed_name", "family_names_a_locus_tag", "family_fingerprint_named_after_a_virus_protein", "panther_signed_none", "domain_inverted_integrase"]
        tree = write_tree(tmp_path, cases)
        assert audit_module().main([str(tree)]) == 0
        report = capsys.readouterr().out
        assert all(FIXTURE[c]["kept_source"] == "none" for c in cases)  # the kept trees named all seven 'hypothetical protein'
        assert "kept 'hypothetical protein': 7" in report
        # as built every row of the two tables is signed: the inverted Integrase entry (N6), the locus-tag family (N6c) and the two signed rows (N6a, N6b) name four
        named_four = "still unnamed 3 (42.9 % of them); named 4: N6_interpro_name 1, N6a_signed_member_name 1, N6b_superfamily_name 1, N6c_signature_identifier 1"
        assert f"as built (a row that is not signed gives no name): {named_four}" in report
        assert f"if every proposed row were signed: {named_four}" in report
        assert "unnamed although the gene carries a signature that could name it (every proposed row signed): 1" in report and "family_named_after_toxin_cluster_organism" in report
        assert "because a signed 'none' decides the signature gives no name (every proposed 'none' read as signed): 1" in report
        wait = report.split("signatures the two tables give no name for")[1]
        assert "PTHR10039" in wait and "IPR027417" in wait and "IPR011009" not in wait and "PTHR35205" not in wait  # the two signed `none` rows; no row waits for a signature
        assert "unlisted 0, proposed 0, signed none 2)" in wait

    def test_it_separates_what_the_tables_give_from_what_signing_the_proposed_rows_would_give(self, tmp_path, capsys, monkeypatch):
        cases = ["no_rows", "superfamily_kinase_like", "panther_signed_name", "family_names_a_locus_tag", "family_fingerprint_named_after_a_virus_protein", "panther_signed_none", "domain_inverted_integrase"]
        tree = write_tree(tmp_path, cases)
        module = audit_module()
        # the tables read with no row signed: what they were before the review, and what any row added later is
        unsigned = dataclasses.replace(rc.load_resources(), product_names=UNSIGNED)
        monkeypatch.setattr(module.rc, "load_resources", lambda: unsigned)
        assert module.main([str(tree)]) == 0
        report = capsys.readouterr().out
        assert "as built (a row that is not signed gives no name): still unnamed 5 (71.4 % of them); named 2: N6_interpro_name 1, N6c_signature_identifier 1" in report
        assert "if every proposed row were signed: still unnamed 3 (42.9 % of them); named 4:" in report
        assert "N6a_signed_member_name 1, N6b_superfamily_name 1" in report
        wait = report.split("signatures the two tables give no name for")[1]
        assert "IPR011009" in wait and "PTHR35205" in wait and "PTHR10039" in wait and "signed none 0)" in wait

    def test_it_reads_a_batch_of_trees_and_writes_one_line_for_each_unnamed_gene(self, tmp_path, capsys):
        batch = tmp_path / "batch"
        batch.mkdir()
        tree = write_tree(tmp_path, ["no_rows", "superfamily_kinase_like"])
        tree.rename(batch / "SSBTEST.1")
        out = tmp_path / "audit.tsv"
        assert audit_module().main([str(batch), "--tsv", str(out)]) == 0
        lines = out.read_text().splitlines()
        assert lines[0].split("\t")[:3] == ["sample", "locus_tag", "protein_length"] and len(lines) == 3
        assert any(line.split("\t")[7] == "protein kinase-like domain-containing protein" for line in lines[1:])  # if signed

    def test_it_refuses_a_directory_that_is_no_results_tree(self, tmp_path):
        with pytest.raises(SystemExit, match="no results tree"):
            audit_module().main([str(tmp_path)])

    def test_it_runs_the_packages_naming_and_reimplements_none_of_it(self):
        source = (REPO / "tests" / "benchmark" / "product_name_audit.py").read_text()
        assert "product_names" in source and "signature_outcome" in source
        assert not re.search(r"family_reason|pathway_reason|entry_stem|\.clean\(", source)


# --------------------------------------------------------------------------------------- mutants of the new rules


def xrow(accession: str, name: str, kind: str, start: int, end: int, *, member: str = "Pfam", feature_id: str | None = None):
    from test_product_name_rungs import ev

    return ev(
        "interproscan_ingest", "domain", feature_id or f"PF{accession[3:]}", q_start=start, q_end=end,
        qualifiers={"member": member, "interpro": accession, "interpro_description": name, "interpro_name": name, "interpro_type": kind},
    )


#: Reconciliation with the PI's two tables read as signed (a measurement; no run does it), to reach the signed PANTHER and CDD names through the module the mutants patch.
SIGNED_RESOURCES = dataclasses.replace(rc.load_resources(), product_names=SIGNED)


def panther_row(accession: str, start: int, end: int):
    """A PANTHER signature InterPro has not integrated into an entry (no ``interpro`` qualifier), as the signed table of rung N6a names it."""
    from test_product_name_rungs import ev

    return ev("interproscan_ingest", "domain", accession, q_start=start, q_end=end, qualifiers={"member": "PANTHER"})


def scenarios() -> dict[str, Any]:
    """Through reconciliation, which calls the module the mutants patch."""
    return {
        "combination": named([xrow("IPR000719", "Protein kinase domain", "Domain", 10, 200), xrow("IPR002110", "Ankyrin repeat", "Repeat", 210, 260)], length=300),
        # (the repeat's accession is a made-up one: IPR002110 is in the class map's ankyrin class, whose name (rung N4) would hide the signature rung)
        "overlap": named([xrow("IPR900010", "Ankyrin repeat domain", "Domain", 10, 200), xrow("IPR900011", "Ankyrin repeat", "Repeat", 210, 260)], length=300),
        "tied_family": named([xrow("IPR900001", "Aflatoxin biosynthesis regulator", "Family", 10, 290, feature_id="PF90001")], length=300),
        "family_floor": named([xrow("IPR900001", "Shikimate dehydrogenase", "Family", 10, 100)], length=300),
        # T780: a Family entry under the floor never outranks a Domain entry that names the gene, even where it covers more of the protein
        "domain_first": named([xrow("IPR900001", "Shikimate dehydrogenase", "Family", 10, 150), xrow("IPR000719", "Protein kinase domain", "Domain", 260, 290)], length=300),
        # ... never takes the locus tag it names (2.E: only the "family" qualifier may carry one) ...
        "no_tag_under_the_floor": named([xrow("IPR900004", "Cluster protein AFUB_079030", "Family", 10, 100, feature_id="PF90004")], length=300),
        # ... and a PANTHER family of the signed table follows the same floor
        "member_floor": named([panther_row("PTHR33481", 10, 60)], length=300, res=SIGNED_RESOURCES),
        "pathway_domain": named([xrow("IPR059857", "Pneumocandin biosynthesis cluster protein B-like, C-terminal domain", "Domain", 10, 100, feature_id="PF28402")], length=300),
        "hmm_preference": named(
            [
                xrow("IPR900005", "Aflatoxin biosynthesis regulator", "Family", 10, 290, member="SMART", feature_id="SM90005"),
                xrow("IPR900005", "Aflatoxin biosynthesis regulator", "Family", 10, 290, member="Pfam", feature_id="PF90005"),
            ],
            length=300,
        ),
    }


@pytest.mark.parametrize(
    "old, new, broken",
    [
        ("partner = next(((e, i) for e, i in usable[1:] if e.kind != leader.kind and i.part is not None), None)", "partner = None", "combination"),
        ('lead_item.part.lower() not in (partner[1].part or "").lower() and (partner[1].part or "").lower() not in lead_item.part.lower()', "True", "overlap"),
        ("        why = nr.family_reason(entry.name, stems)\n        if why:", "        why = None\n        if why:", "tied_family"),
        ("        if cover is None or cover < minimum:\n            under_floor.append(entry)", "        if cover is None:\n            under_floor.append(entry)", "family_floor"),
        ("            item, code = _entry_item(nr, entry, as_part=True)", "            item, code = _entry_item(nr, entry)", "family_floor"),
        ("    if N6 not in by_rung:\n        for entry in under_floor:", "    if True:\n        for entry in under_floor:", "domain_first"),
        ("    if entry.kind == \"Family\" and not as_part:", "    if entry.kind == \"Family\":", "no_tag_under_the_floor"),
        ("            if row.kind == \"family\" and (cover is None or cover < minimum):", "            if row.kind == \"family\" and cover is None:", "member_floor"),
        ("            why = nr.pathway_reason(entry.name, stems)\n            if why:\n                refusals.append(SignatureRefusal(entry.key, REFUSAL_PATHWAY, why))", "            why = None\n            if why:\n                refusals.append(SignatureRefusal(entry.key, REFUSAL_PATHWAY, why))", "pathway_domain"),
        ("    for member in policy.identifier_members:\n        found = sorted(", "    for member in reversed(policy.identifier_members):\n        found = sorted(", "hmm_preference"),
    ],
)
def test_a_mutant_of_the_signature_rungs_is_caught(monkeypatch, old, new, broken):
    from test_product_name_rungs import mutate

    expected = scenarios()
    mutate(monkeypatch, old, new)
    assert scenarios()[broken] != expected[broken], broken


def test_the_yaml_of_the_entry_rules_is_the_one_the_code_reads():
    document = yaml.safe_load((NAMING / "name_rules.yaml").read_text())
    assert [r["id"] for r in document["interpro_entries"]["rules"]] == [r.id for r in RULES.name_rules.entry_rules]
