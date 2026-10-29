"""T483: GO hygiene and over-propagation tags (annotation pack 2026-10-28, lane Orthology, comparison rows A03 to A05).

The reader (``go_ontology``), the setup tool (``go_db``), the stamps and tags (``go_ontology.stamp_rows``), what reconciliation
does with them and the wiring of the two annotators that carry GO terms. The Gene Ontology is the small release of
``tests/go_testkit.py`` (160 verbatim stanzas of the pinned ``go-basic.obo`` and everything they reach, GO release 2026-08-05) plus
stanzas written in the tests for the cases the real release has none of; the runner-level tests (a stand-in annotator through
``run_bgc_annotate``) are ``TestTheGoChecks`` of ``test_annotation_runner.py``. The ``integration`` test reads the release
``funsuite setup --tools go`` installed.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from go_testkit import DATA_VERSION, RELEASE, excerpt_text, install_for_unit_tests, sha256_text, write_release
from test_annotation_reconcile import RESOURCES, ev, gene_of, pfam, resources_with, run

from funsuite_bgc_np import go_db, go_ontology as go
from funsuite_bgc_np.annotation_contract import vocabulary
from funsuite_bgc_np.bgc_annotate import reconcile as rc
from funsuite_bgc_np.bgc_annotate.annotator import ANNOTATORS, Annotator, register_annotator
from funsuite_bgc_np.bgc_annotate.reconcile import Row
from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.refhits_db import PinMismatch, PinnedFile
from funsuite_bgc_np.setup_envs import TOOL_ENVS
from funsuite_bgc_np.setup_tools import KNOWN_TOOLS, SETUP_STEP_BY_TOOL, check_tool_health


@pytest.fixture(scope="module")
def ontology() -> go.GoOntology:
    return go.GoOntology.from_text(excerpt_text(), RELEASE)


@pytest.fixture(scope="module")
def rules() -> go.GoRules:
    return go.load_rules()


def obo(*stanzas: str, header: str = f"format-version: 1.2\ndata-version: {DATA_VERSION}\n") -> str:
    """A small OBO text of ``stanzas`` (each the lines of one ``[Term]`` after its marker)."""
    return header + "".join(f"\n[Term]\n{stanza.strip()}\n" for stanza in stanzas)


# --------------------------------------------------------------------------------------------------------------------
# The reader


class TestTheOntologyReader:
    def test_the_excerpt_is_real_stanzas_of_the_pinned_release(self, ontology):
        assert ontology.data_version == DATA_VERSION == go_db.DATA_VERSION and ontology.release == RELEASE == go_db.RELEASE
        assert len(ontology) == 181 and ontology.counts()["alt_ids"] == 122
        term = ontology.terms["GO:1900812"]
        assert (term.name, term.namespace) == ("helvolic acid biosynthetic process", "biological_process")
        assert ontology.terms["GO:0000049"].alt_ids == ("GO:0000946",)
        assert "terms:license http://creativecommons.org/licenses/by/4.0/" in excerpt_text()

    @pytest.mark.parametrize(
        ("go_id", "primary", "status"),
        [
            ("GO:0016787", "GO:0016787", "current"),
            ("GO:0000946", "GO:0000049", "current"),  # an alt_id, resolved to its primary term
            ("GO:0006268", "GO:0006268", "obsolete_replaced_by:GO:0006260"),  # one live replacement
            ("GO:0000002", "GO:0000002", "obsolete"),  # no replacement
            ("GO:0009058", "GO:0009058", "do_not_annotate"),  # subset gocheck_do_not_annotate
            ("GO:9999999", None, "not_in_release"),
            ("GO:12", None, "not_in_release"),
            ("not a term", None, "not_in_release"),
            (None, None, "not_in_release"),
        ],
    )
    def test_the_status_of_an_id(self, ontology, go_id, primary, status):
        check = ontology.check(go_id)
        assert (check.primary_id, check.status) == (primary, status)
        assert go.status_kind(check.status) == status.split(":")[0]

    def test_an_obsolete_term_with_several_or_a_dead_replacement_has_none(self):
        text = obo(
            "id: GO:0000010\nname: obsolete a\nnamespace: biological_process\nis_obsolete: true\nreplaced_by: GO:0000011\nreplaced_by: GO:0000012",
            "id: GO:0000011\nname: b\nnamespace: biological_process",
            "id: GO:0000012\nname: c\nnamespace: biological_process",
            "id: GO:0000013\nname: obsolete d\nnamespace: biological_process\nis_obsolete: true\nreplaced_by: GO:0000014",
            "id: GO:0000014\nname: obsolete e\nnamespace: biological_process\nis_obsolete: true",
            "id: GO:0000015\nname: obsolete f\nnamespace: biological_process\nis_obsolete: true\nreplaced_by: GO:0000099",
            "id: GO:0000016\nname: obsolete g\nnamespace: biological_process\nalt_id: GO:0000017\nis_obsolete: true\nreplaced_by: GO:0000011",
        )
        ontology = go.GoOntology.from_text(text, "test")
        assert ontology.check("GO:0000010").status == "obsolete"  # two replacements: ambiguous
        assert ontology.check("GO:0000013").status == "obsolete"  # the replacement is itself obsolete
        assert ontology.check("GO:0000015").status == "obsolete"  # the replacement is not in the release
        # an alt_id of an obsolete term resolves to it and is as obsolete (here with its one live replacement)
        assert ontology.check("GO:0000017") == go.GoCheck("GO:0000017", "GO:0000016", "obsolete_replaced_by:GO:0000011", "obsolete g", "biological_process")

    def test_an_obsolete_term_is_obsolete_before_it_is_do_not_annotate(self):
        ontology = go.GoOntology.from_text(
            obo("id: GO:0000020\nname: obsolete x\nnamespace: biological_process\nsubset: gocheck_do_not_annotate\nis_obsolete: true"), "test"
        )
        assert ontology.check("GO:0000020").kind == go.OBSOLETE

    def test_parents_are_is_a_and_part_of_and_modifiers_are_ignored(self):
        text = obo(
            "id: GO:0000030\nname: top\nnamespace: biological_process",
            "id: GO:0000031\nname: mid\nnamespace: biological_process\nis_a: GO:0000030 {source=\"x\"} ! top",
            "id: GO:0000032\nname: leaf\nnamespace: biological_process\nis_a: GO:0000031 ! mid\nrelationship: part_of GO:0000030 ! top\n"
            "relationship: occurs_in GO:0000099 ! elsewhere\nrelationship: has_part GO:0000098 ! part\nrelationship: positively_regulates GO:0000031 ! mid",
            "[Typedef]\nid: part_of\nname: part of\n",
        )
        ontology = go.GoOntology.from_text(text, "test")
        assert ontology.terms["GO:0000032"].parents == ("GO:0000031", "GO:0000030")
        assert ontology.terms["GO:0000032"].regulates == (("positively_regulates", "GO:0000031"),)
        assert ontology.ancestors("GO:0000032") == {"GO:0000031", "GO:0000030"} and ontology.ancestors("GO:0000099") == frozenset()
        assert ontology.non_redundant({"GO:0000030", "GO:0000031", "GO:0000032"}) == ["GO:0000032"]
        assert len(ontology) == 3

    def test_non_redundant_keeps_the_most_specific_terms(self, ontology):
        ids = {"GO:0006412", "GO:0003735", "GO:0005634", "GO:0016787", "GO:0003824", "GO:0016491"}
        # hydrolase activity and oxidoreductase activity are children of catalytic activity: it is redundant beside them
        assert ontology.non_redundant(ids) == ["GO:0003735", "GO:0005634", "GO:0006412", "GO:0016491", "GO:0016787"]
        assert ontology.non_redundant([]) == []

    @pytest.mark.parametrize("text", ["", "format-version: 1.2\ndata-version: x\n", "format-version: 1.2\n\n[Term]\nid: GO:0000001\nname: a\n"])
    def test_a_file_that_is_not_an_ontology_is_refused(self, text):
        with pytest.raises(go.GoFormatError):
            go.GoOntology.from_text(text, "test")

    def test_the_data_version_is_the_headers(self):
        assert go.GoOntology.from_text(obo("id: GO:0000001\nname: a\nnamespace: biological_process"), "r").data_version == DATA_VERSION


# --------------------------------------------------------------------------------------------------------------------
# The rules and the tags


class TestTheRulesAndTheTags:
    def test_the_rules_are_the_r_edulis_filters_and_fit_the_release(self, ontology, rules):
        assert rules.compound_root == "GO:0019748" and rules.symbiont_root == "GO:0044403"
        assert len(rules.class_level) == 13 and set(rules.specific_function) == {"GO:0050637", "GO:0046572", "GO:0140398"}
        assert [p.pattern for p in rules.symbiont_name_patterns] == ["^symbiont", "^development of symbiont in host", "^venom-mediated", "^hematophagy"]
        assert rules.regulation_of_compound is True and dict(rules.go_basis) == {"PANTHER": "phylogenetic_inference"}
        assert go.rules_problems(ontology, rules) == []
        assert len(rules.sha256) == 64 and go.load_rules() is rules  # read once

    @pytest.mark.parametrize(
        ("term", "tags"),
        [
            ("GO:1900812", {"go_compound_specific": "G1"}),  # helvolic acid biosynthetic process
            ("GO:1900563", {"go_compound_specific": "G1"}),  # dehydroaustinol biosynthetic process
            ("GO:2001310", {"go_compound_specific": "G1"}),  # gliotoxin biosynthetic process
            ("GO:0043386", {"go_compound_specific": "G1"}),  # mycotoxin: R. edulis generalised it too (not a class-level term)
            ("GO:0009804", {"go_compound_specific": "G1"}),
            ("GO:0030640", {"go_compound_specific": "G1"}),
            ("GO:0010913", {"go_compound_specific": "G1r"}),  # regulation of a G1 process
            ("GO:1900198", {"go_compound_specific": "G1r"}),
            ("GO:0050637", {"go_compound_specific": "G3"}),  # lovastatin nonaketide synthase activity
            ("GO:0046572", {"go_compound_specific": "G3"}),
            ("GO:0140398", {"go_compound_specific": "G3"}),
            ("GO:0044403", {"go_symbiont_interaction": "G2"}),  # the root of the subtree
            ("GO:0044406", {"go_symbiont_interaction": "G2"}),
            ("GO:0033660", {"go_symbiont_interaction": "G2"}),
            ("GO:0044114", {"go_symbiont_interaction": "G2b"}),  # by name, outside the subtree
            ("GO:0020003", {"go_symbiont_interaction": "G2b"}),
            ("GO:0044278", {"go_symbiont_interaction": "G2b"}),
            ("GO:0140106", {"go_symbiont_interaction": "G2b"}),
            ("GO:0019748", {}),  # the 13 class-level terms are not compound-specific
            ("GO:0044550", {}),
            ("GO:0016114", {}),
            ("GO:0006412", {}),  # translation
            ("GO:0005634", {}),
            ("GO:0006268", {}),  # an obsolete term has no tag
            ("GO:9999999", {}),
        ],
    )
    def test_the_tag_of_a_term(self, ontology, rules, term, tags):
        assert go.term_tags(ontology, rules, term) == tags

    def test_no_class_level_term_is_tagged(self, ontology, rules):
        # some of the 13 (terpenoid metabolic process) are not below GO:0019748 at all; none names one compound
        for term in rules.class_level:
            assert go.TAG_COMPOUND_SPECIFIC not in go.term_tags(ontology, rules, term)

    def test_switching_the_regulation_rule_off_leaves_g1r_untagged(self, ontology, rules):
        off = go.GoRules.from_text(go.rules_path().read_text(encoding="utf-8").replace("regulation_of_compound_processes: true", "regulation_of_compound_processes: false"))
        assert go.term_tags(ontology, off, "GO:0010913") == {} and go.term_tags(ontology, off, "GO:1900812") == {go.TAG_COMPOUND_SPECIFIC: "G1"}

    def test_a_refreshed_release_that_renamed_or_obsoleted_a_rule_term_fails_loudly(self, rules):
        renamed = excerpt_text().replace("name: secondary metabolite biosynthetic process", "name: secondary metabolite production", 1)
        problems = go.rules_problems(go.GoOntology.from_text(renamed, "test"), rules)
        assert problems and "GO:0044550" in problems[0] and "secondary metabolite production" in problems[0]
        obsoleted = excerpt_text().replace("id: GO:0050637\n", "id: GO:0050637\nis_obsolete: true\n", 1)
        assert any("GO:0050637" in p and "obsolete" in p for p in go.rules_problems(go.GoOntology.from_text(obsoleted, "test"), rules))
        missing = excerpt_text().replace("id: GO:0140398\n", "id: GO:0140399\n", 1)
        assert any("GO:0140398 is no term" in p for p in go.rules_problems(go.GoOntology.from_text(missing, "test"), rules))

    def test_the_rules_file_is_checked_when_it_is_read(self):
        text = go.rules_path().read_text(encoding="utf-8")
        with pytest.raises(go.GoFormatError, match="no GO id"):
            go.GoRules.from_text(text.replace("root: GO:0019748", "root: GO:19748", 1))
        with pytest.raises(go.GoFormatError):
            go.GoRules.from_text(text.replace("name_patterns:", "name_pattern:", 1))
        with pytest.raises(go.GoFormatError):
            go.GoRules.from_text("- a list")


# --------------------------------------------------------------------------------------------------------------------
# The stamps


def go_row(term: str, *, label: str | None = None, db_name: str | None = None, **qualifiers: Any) -> dict[str, Any]:
    return {"feature_type": "go_term", "feature_id": term, "feature_label": label, "db_name": db_name, "qualifiers": dict(qualifiers)}


class TestTheStamps:
    def test_a_row_gets_the_check_in_its_qualifiers_and_nothing_else_changes(self, ontology, rules):
        original = go_row("GO:0000946", label="tRNA binding (eggNOG's name)", namespace="molecular_function")
        rows = [original, {"feature_type": "orthology_og", "feature_id": "x", "qualifiers": {"a": 1}}]
        out, stamped, bulk_count = go.stamp_rows(rows, ("go_term",), ontology, rules)
        assert bulk_count is None and len(stamped) == 1 and out[1] == rows[1] and out[1] is not rows[1]
        stamp = out[0]["qualifiers"]
        assert (out[0]["feature_id"], out[0]["feature_label"]) == ("GO:0000946", "tRNA binding (eggNOG's name)")  # as the tool wrote them
        assert stamp == {
            "namespace": "molecular_function",
            "go_primary_id": "GO:0000049",
            "go_name": "tRNA binding",
            "go_status": "current",
            "go_release": RELEASE,
            "go_check_method": "funsuite-heuristic:go-hygiene",
        }
        assert original["qualifiers"] == {"namespace": "molecular_function"}  # the input is not changed

    def test_an_id_the_release_does_not_hold_is_stamped_not_in_release(self, ontology, rules):
        (row,), (stamped,), _ = go.stamp_rows([go_row("GO:9999999")], ("go_term",), ontology, rules)
        assert row["qualifiers"]["go_primary_id"] == "GO:9999999" and row["qualifiers"]["go_status"] == "not_in_release"
        assert "go_name" not in row["qualifiers"] and stamped.check.kind == go.NOT_IN_RELEASE

    def test_tags_come_with_their_rule_and_method_in_a_fixed_order(self, ontology, rules):
        (row,), _, _ = go.stamp_rows([go_row("GO:1900812", label="helvolic acid biosynthetic process")], ("go_term",), ontology, rules)
        q = row["qualifiers"]
        assert q["go_tags"] == ["go_compound_specific"] and q["go_tag_rules"] == {"go_compound_specific": "G1"}
        assert q["go_tag_method"] == "funsuite-heuristic:go-overpropagation"
        (plain,), _, _ = go.stamp_rows([go_row("GO:0006412")], ("go_term",), ontology, rules)
        assert not {"go_tags", "go_tag_rules", "go_tag_method", "go_bulk_transfer_terms", "go_basis"} & set(plain["qualifiers"])

    def test_a_panther_term_is_phylogenetic_inference_and_an_interpro_term_is_not(self, ontology, rules):
        out, _, _ = go.stamp_rows([go_row("GO:0006412", db_name="PANTHER"), go_row("GO:0006412", db_name="InterPro"), go_row("GO:0006412")], ("go_term",), ontology, rules)
        assert [r["qualifiers"].get("go_basis") for r in out] == ["phylogenetic_inference", None, None]

    def test_a_stamp_of_an_earlier_release_or_rules_is_replaced_and_stamping_twice_changes_nothing(self, ontology, rules):
        old = go_row(
            "GO:0016787",
            go_primary_id="GO:0000000", go_status="obsolete", go_release="2020-01-01", go_tags=["go_symbiont_interaction"],
            go_tag_rules={"go_symbiont_interaction": "G2"}, go_tag_method="x", go_bulk_transfer_terms=99, go_basis="x", go_check_method="x", go_name="old",
        )
        once, _, _ = go.stamp_rows([old], ("go_term",), ontology, rules)
        assert once[0]["qualifiers"] == {
            "go_primary_id": "GO:0016787", "go_name": "hydrolase activity", "go_status": "current", "go_release": RELEASE,
            "go_check_method": "funsuite-heuristic:go-hygiene",
        }
        assert go.stamp_rows(once, ("go_term",), ontology, rules)[0] == once

    def test_only_the_named_feature_types_are_stamped(self, ontology, rules):
        rows = [go_row("GO:0016787"), {**go_row("GO:0016787"), "feature_type": "antismash_go"}]
        out, stamped, _ = go.stamp_rows(rows, ("go_term",), ontology, rules)
        assert len(stamped) == 1 and "go_status" in out[0]["qualifiers"] and "go_status" not in out[1]["qualifiers"]


class TestTheBulkTransfer:
    LEAVES = ["GO:0006412", "GO:0003735", "GO:0005634", "GO:0016787"]  # four unrelated terms

    def stamp(self, terms, ontology, rules, maximum):
        return go.stamp_rows([go_row(t) for t in terms], ("go_term",), ontology, rules, bulk_max_terms=maximum)

    def test_more_non_redundant_terms_than_the_maximum_tag_every_row(self, ontology, rules):
        out, stamped, count = self.stamp(self.LEAVES, ontology, rules, 3)
        assert count == 4 and all(r["qualifiers"]["go_tags"] == ["go_bulk_transfer"] for r in out)
        assert all(r["qualifiers"]["go_bulk_transfer_terms"] == 4 and r["qualifiers"]["go_tag_rules"] == {"go_bulk_transfer": "bulk_transfer"} for r in out)
        assert all(s.tags == {"go_bulk_transfer": "bulk_transfer"} for s in stamped)

    def test_the_maximum_itself_is_not_a_bulk(self, ontology, rules):
        out, _, count = self.stamp(self.LEAVES, ontology, rules, 4)
        assert count == 4 and not any("go_tags" in r["qualifiers"] for r in out)

    def test_an_ancestor_beside_its_descendant_is_one_term(self, ontology, rules):
        # catalytic activity is an ancestor of hydrolase activity: five rows, four non-redundant terms
        _, _, count = self.stamp([*self.LEAVES, "GO:0003824"], ontology, rules, 100)
        assert count == 4

    def test_an_alt_id_and_its_primary_are_one_term(self, ontology, rules):
        _, _, count = self.stamp(["GO:0000049", "GO:0000946"], ontology, rules, 100)
        assert count == 1

    def test_obsolete_do_not_annotate_and_unknown_terms_do_not_count(self, ontology, rules):
        _, _, count = self.stamp([*self.LEAVES, "GO:0006268", "GO:0000002", "GO:0009058", "GO:9999999"], ontology, rules, 100)
        assert count == 4

    def test_an_annotator_that_does_not_transfer_by_orthology_has_no_bulk_count(self, ontology, rules):
        out, _, count = go.stamp_rows([go_row(t) for t in self.LEAVES], ("go_term",), ontology, rules)
        assert count is None and not any("go_tags" in r["qualifiers"] for r in out)

    def test_the_bulk_tag_comes_with_the_terms_own_tags(self, ontology, rules):
        out, _, _ = self.stamp([*self.LEAVES, "GO:1900812"], ontology, rules, 3)
        assert out[-1]["qualifiers"]["go_tags"] == ["go_bulk_transfer", "go_compound_specific"]
        assert out[-1]["qualifiers"]["go_tag_rules"] == {"go_bulk_transfer": "bulk_transfer", "go_compound_specific": "G1"}

    def test_the_maximum_is_a_default_of_the_package(self):
        assert TOOL_DEFAULTS["bgc_annotate"]["go_bulk_transfer_max_terms"] == 50


class TestTheSummary:
    def test_it_counts_the_rows_by_status_and_tag(self, ontology, rules):
        rows = [go_row(t) for t in ("GO:0016787", "GO:0000946", "GO:0006268", "GO:0009058", "GO:9999999", "GO:1900812", "GO:0044403")]
        _, stamped, _ = go.stamp_rows(rows, ("go_term",), ontology, rules)
        summary = go.stamp_summary(ontology, rules, len(rows), stamped, 2, 50)
        assert summary["release"] == RELEASE and summary["data_version"] == DATA_VERSION and summary["rows_with_go"] == 7
        assert summary["rows_by_status"] == {"current": 4, "obsolete": 0, "obsolete_replaced_by": 1, "do_not_annotate": 1, "not_in_release": 1}
        assert summary["rows_with_alt_id"] == 1 and summary["distinct_terms"] == 7
        assert summary["rows_by_tag"] == {"go_bulk_transfer": 0, "go_compound_specific": 1, "go_symbiont_interaction": 1} and summary["rows_tagged"] == 2
        assert summary["bulk_transfer"] == {"max_terms": 50, "proteins": 2}
        assert summary["check_method"] == go.CHECK_METHOD and summary["tag_method"] == go.TAG_METHOD
        assert summary["rules_sha256"] == rules.sha256 and summary["rules_version"] == "1"
        json.dumps(summary)


# --------------------------------------------------------------------------------------------------------------------
# What reconciliation does with the stamps

STAMP_RELEASE = {"go_release": RELEASE, "go_check_method": go.CHECK_METHOD}


def stamped_go(term: str, status: str = "current", *, primary: str | None = None, tags: list[str] | None = None, annotator: str = "interproscan_ingest", gene: str = "G1", **fields: Any):
    qualifiers: dict[str, Any] = {"go_primary_id": primary or term, "go_status": status, **STAMP_RELEASE}
    if tags:
        qualifiers.update(go_tags=tags, go_tag_rules={tag: "x" for tag in tags}, go_tag_method=go.TAG_METHOD)
    db = {"interproscan_ingest": ("InterPro", "110.0"), "eggnog_mapper": ("eggNOG", "7.0")}[annotator]
    return ev(annotator, "go_term", term, gene, db_name=db[0], db_version=db[1], qualifiers=qualifiers, **fields)


class TestReconciliation:
    def test_the_policies_carry_the_go_block_and_the_version(self):
        policies = yaml.safe_load((RESOURCES / rc.POLICIES_FILE).read_text())
        assert tuple(map(int, policies["version"].split("."))) >= (1, 14, 0)  # T483 took 1.14.0; a later card moves it on (T474: 1.15.0, T488: 1.16.0)
        assert policies["go_hygiene"]["never_informs_level_statuses"] == ["obsolete", "obsolete_replaced_by", "do_not_annotate"]
        assert set(policies["go_hygiene"]["not_product_evidence_tags"]) == set(go.TAGS)
        assert policies["policies"]["P14"]["term_identity_qualifier"] == {"go_term": "go_primary_id"}
        assert set(policies["go_hygiene"]["never_informs_level_statuses"]) <= set(go.STATUS_KINDS)

    @pytest.mark.parametrize("status", ["obsolete", "obsolete_replaced_by:GO:0006260", "do_not_annotate"])
    def test_an_obsolete_or_do_not_annotate_term_informs_no_level(self, status):
        res = rc.load_resources()
        row = Row.of(stamped_go("GO:0006268", status))
        assert rc.go_excluded(row, res) is True and rc.informs_level(row, "E3", res) is False
        result = run([stamped_go("GO:0006268", status)])
        gene = gene_of(result)
        assert (gene.level, gene.role) == ("E5", "unknown")  # nothing else informs it

    @pytest.mark.parametrize("status", ["current", "not_in_release"])
    def test_a_current_or_unjudgeable_term_informs_as_before(self, status):
        res = rc.load_resources()
        row = Row.of(stamped_go("GO:0016787", status))
        assert rc.go_excluded(row, res) is False and rc.informs_level(row, "E3", res) is True
        assert gene_of(run([stamped_go("GO:0016787", status)])).level == "E3"

    def test_a_row_written_before_the_check_informs_as_before(self):
        res = rc.load_resources()
        row = Row.of(ev("interproscan_ingest", "go_term", "GO:0006268", db_name="InterPro", db_version="110.0", qualifiers={"source": "InterPro"}))
        assert rc.go_excluded(row, res) is False and rc.informs_level(row, "E3", res) is True

    def test_an_excluded_term_is_no_support_item_and_the_summary_counts_it_without_naming_it(self):
        rows = [pfam("PF00067"), stamped_go("GO:0006268", "obsolete_replaced_by:GO:0006260"), stamped_go("GO:0009058", "do_not_annotate"), stamped_go("GO:0016787")]
        gene = gene_of(run(rows))
        assert "2 support item(s) in 2 informative row(s)" in gene.summary  # the domain and the one current term
        assert "GO terms: 2 obsolete or do-not-annotate (they inform no level) (card T483)." in gene.summary
        assert "GO:" not in gene.summary and "obsolete DNA unwinding" not in gene.summary

    def test_p14_counts_a_go_term_on_its_primary_id(self):
        res = rc.load_resources()
        # InterPro wrote the alt_id, eggNOG the primary term: one fact
        alt = Row.of(stamped_go("GO:0000946", primary="GO:0000049"))
        primary = Row.of(stamped_go("GO:0000049", annotator="eggnog_mapper"))
        assert rc.support_items([alt, primary], res) == 1
        other = Row.of(stamped_go("GO:0000049", primary="GO:0000050", annotator="eggnog_mapper"))
        assert rc.support_items([alt, other], res) == 2
        # a row with no stamp is identified by its own id (a report written before)
        old_alt = Row.of(ev("interproscan_ingest", "go_term", "GO:0000946", db_name="InterPro", db_version="110.0"))
        assert rc.support_items([old_alt, primary], res) == 2

    def test_a_tagged_term_still_informs_but_is_not_the_deciding_row_nor_cited(self):
        tagged = stamped_go("GO:1900812", tags=["go_compound_specific"])
        plain = pfam("PF00067")
        gene = gene_of(run([tagged, plain]))
        assert gene.level == "E3" and plain.evidence_id in gene.evidence_ids and tagged.evidence_id not in gene.evidence_ids
        assert "1 tagged as over-propagated (1 go_compound_specific; evidence rows, not product evidence)" in gene.summary
        assert "GO:1900812" not in gene.summary and "helvolic" not in gene.summary
        # without another row of the level, the tagged row is all the level rests on, and it is cited as that
        alone = gene_of(run([tagged]))
        assert alone.level == "E3" and tagged.evidence_id in alone.evidence_ids

    def test_the_note_counts_each_term_once_by_tag(self):
        rows = [
            pfam("PF00067"),
            stamped_go("GO:0016787", tags=["go_bulk_transfer"], annotator="eggnog_mapper"),
            stamped_go("GO:1900812", tags=["go_bulk_transfer", "go_compound_specific"], annotator="eggnog_mapper"),
            stamped_go("GO:1900812", tags=["go_compound_specific"]),  # the same term from another source
            stamped_go("GO:0044403", tags=["go_symbiont_interaction"], annotator="eggnog_mapper"),
            # a bulk-transferred term that is also obsolete is counted once, as excluded
            stamped_go("GO:0006268", "obsolete", tags=["go_bulk_transfer"], annotator="eggnog_mapper"),
        ]
        gene = gene_of(run(rows))
        assert "1 obsolete or do-not-annotate (they inform no level) and 3 tagged as over-propagated (2 go_bulk_transfer, 1 go_compound_specific, 1 go_symbiont_interaction;" in gene.summary

    def test_a_gene_with_no_excluded_or_tagged_term_has_no_go_note(self):
        assert "GO terms:" not in gene_of(run([pfam("PF00067"), stamped_go("GO:0016787")])).summary

    def test_product_evidence_is_current_and_untagged_only(self):
        res = rc.load_resources()
        rows = [
            Row.of(stamped_go("GO:0016787")),
            Row.of(stamped_go("GO:0006268", "obsolete")),
            Row.of(stamped_go("GO:0009058", "do_not_annotate")),
            Row.of(stamped_go("GO:9999999", "not_in_release")),
            Row.of(stamped_go("GO:1900812", tags=["go_compound_specific"])),
            Row.of(stamped_go("GO:0044403", tags=["go_symbiont_interaction"])),
            Row.of(stamped_go("GO:0006412", tags=["go_bulk_transfer"], annotator="eggnog_mapper")),
            Row.of(ev("interproscan_ingest", "go_term", "GO:0003824", db_name="InterPro", db_version="110.0")),  # not stamped: nothing is assumed
            Row.of(pfam("PF00067")),
        ]
        assert [row.feature_id for row in rc.go_product_evidence(rows, res)] == ["GO:0016787"]

    def test_the_policy_block_is_validated(self):
        text = (RESOURCES / rc.POLICIES_FILE).read_text()
        for old, new, message in (
            ("never_informs_level_statuses: [obsolete, obsolete_replaced_by, do_not_annotate]", "never_informs_level_statuses: [obsolete, gone]", "kinds of go_status"),
            ("not_product_evidence_tags: [go_bulk_transfer, go_compound_specific, go_symbiont_interaction]", "not_product_evidence_tags: [go_odd]", "go tags"),
            ("  feature_type: go_term\n  status_qualifier", "  feature_type: go_nothing\n  status_qualifier", "go_hygiene feature_type"),
        ):
            assert old in text
            with pytest.raises(rc.ReconciliationResourceError, match=message):
                resources_with(policies=text.replace(old, new, 1))

    def test_dropping_the_status_rule_makes_an_obsolete_term_inform(self):
        text = (RESOURCES / rc.POLICIES_FILE).read_text()
        weaker = resources_with(policies=text.replace("never_informs_level_statuses: [obsolete, obsolete_replaced_by, do_not_annotate]", "never_informs_level_statuses: [do_not_annotate]", 1))
        row = Row.of(stamped_go("GO:0006268", "obsolete"))
        assert rc.informs_level(row, "E3", weaker) is True and rc.informs_level(row, "E3", rc.load_resources()) is False


# --------------------------------------------------------------------------------------------------------------------
# The annotators and their registration


class TestTheAnnotators:
    def test_the_two_annotators_that_carry_go_terms_declare_it(self):
        from funsuite_bgc_np import bgc_annotate  # noqa: F401  (registers the built annotators)

        declared = {name: cls for name, cls in ANNOTATORS.items() if cls.go_terms}
        assert set(declared) == {"eggnog_mapper", "interproscan_ingest"}
        assert all(cls.go_terms == ("go_term",) and "go" in cls.required_tools for cls in declared.values())
        assert ANNOTATORS["eggnog_mapper"].go_bulk_transfer is True and ANNOTATORS["interproscan_ingest"].go_bulk_transfer is False
        # the feature type is one the vocabulary gives exactly these two annotators
        assert {e.annotator for e in vocabulary().feature_types["go_term"].emitters} == set(declared)

    def test_an_annotator_cannot_declare_go_terms_without_the_go_tool(self):
        saved = dict(ANNOTATORS)
        ANNOTATORS.clear()  # the built ones are registered under every vocabulary name
        try:
            class NoTool(Annotator):
                name = "eggnog_mapper"
                tool = "standin"
                go_terms = ("go_term",)

                def describe(self, context): ...
                def annotate(self, proteins, workdir, context): ...

            with pytest.raises(ValueError, match="must require the 'go' tool"):
                register_annotator(NoTool)

            class BadType(NoTool):
                required_tools = ("go",)
                go_terms = ("not_a_feature",)

            with pytest.raises(ValueError, match="no feature type of the vocabulary"):
                register_annotator(BadType)

            class BulkOnly(NoTool):
                required_tools = ("go",)
                go_terms = ()
                go_bulk_transfer = True

            with pytest.raises(ValueError, match="go_bulk_transfer"):
                register_annotator(BulkOnly)
        finally:
            ANNOTATORS.clear()
            ANNOTATORS.update(saved)

    def test_the_eggnog_rows_are_the_tools_rows_and_the_runner_adds_the_stamps(self):
        from funsuite_bgc_np.bgc_annotate import eggnog

        assert "go_status" not in json.dumps(eggnog.FEATURE_TYPES)
        # reading eggNOG's files makes no GO stamp: it needs no ontology, and a new release re-stamps without re-reading
        assert "go_release" not in json.dumps(eggnog.reading_parameters()) and int(eggnog.ROWS_VERSION) >= 3  # T483 left it at 3; a later card moves it (T488: 4)


# --------------------------------------------------------------------------------------------------------------------
# The setup tool


class TestSetup:
    def test_it_is_a_setup_step_with_no_environment_and_a_check(self):
        step = SETUP_STEP_BY_TOOL["go"]
        assert "go" in KNOWN_TOOLS and step.helpers == () and step.requires == () and step.env is None
        assert "go" not in TOOL_ENVS

    def test_the_pin_is_the_release_archive_and_names_its_release(self):
        pin = go_db.ONTOLOGY
        assert pin.url == f"https://release.geneontology.org/{go_db.RELEASE}/ontology/go-basic.obo" and go_db.RELEASE == "2026-08-05"
        assert (pin.size, len(pin.sha256)) == (32227785, 64) and go_db.DATA_VERSION == "releases/2026-07-26"
        assert go_db.FILES == (pin,) and "CC BY 4.0" in go_db.LICENCE and "10.1093/genetics/iyad031" in go_db.CITATION
        assert go_db.LICENCE_STATEMENT in excerpt_text()  # the line of the real header the builder requires

    def test_the_health_check_names_the_command_when_nothing_is_installed(self, tmp_path, monkeypatch):
        monkeypatch.setenv("FUNSUITE_GO_DIR", str(tmp_path / "none"))
        health = check_tool_health("go")
        assert health["ready"] is False and "funsuite setup --tools go" in health["errors"][0] and "FUNSUITE_GO_DIR names this directory" in health["errors"][0]

    def test_an_installation_is_ready_and_a_changed_file_is_not(self, tmp_path, monkeypatch):
        root = install_for_unit_tests(monkeypatch, tmp_path / "go")
        health = check_tool_health("go")
        assert health["ready"] is True and health["release"] == RELEASE and health["data_version"] == DATA_VERSION and health["assets"]["go-basic.obo"] is True
        (root / "go-basic.obo").write_text(excerpt_text() + "\n! a changed byte\n", encoding="utf-8")
        again = check_tool_health("go")
        assert again["ready"] is False and "funsuite setup --tools go" in again["errors"][0]
        (root / "go-basic.obo").write_text(excerpt_text(), encoding="utf-8")
        (root / "go-basic.obo").write_bytes((root / "go-basic.obo").read_bytes()[:-1] + b"#")  # same size, other bytes
        assert "sha256 differs" in check_tool_health("go")["errors"][0]

    def test_another_builder_or_release_in_the_manifest_is_not_ready(self, tmp_path, monkeypatch):
        root = install_for_unit_tests(monkeypatch, tmp_path / "go")
        manifest = json.loads((root / "manifest.json").read_text())
        for key, value, says in (("builder_version", "0", "builder version"), ("release", "2020-01-01", "not the pinned")):
            (root / "manifest.json").write_text(json.dumps({**manifest, key: value}), encoding="utf-8")
            assert says in check_tool_health("go")["errors"][0]

    def fake_fetch(self, text: str):
        def fetch(url: str, target: Path):
            target.write_text(text, encoding="utf-8")
            return target.stat().st_size, sha256_text(text)

        return fetch

    def patched(self, monkeypatch, text: str):
        pin = PinnedFile("go-basic.obo", go_db.ONTOLOGY.url, len(text.encode("utf-8")), sha256_text(text))
        monkeypatch.setattr(go_db, "ONTOLOGY", pin)
        monkeypatch.setattr(go_db, "FILES", (pin,))
        return pin

    def test_the_builder_installs_the_pinned_file_and_writes_the_manifest_last(self, tmp_path, monkeypatch):
        text = excerpt_text()
        self.patched(monkeypatch, text)
        root = tmp_path / "go"
        manifest = go_db.build_installation(root, fetch=self.fake_fetch(text))
        assert sorted(p.name for p in root.iterdir()) == ["go-basic.obo", "manifest.json"]
        assert (root / "go-basic.obo").read_text(encoding="utf-8") == text
        assert manifest["release"] == RELEASE and manifest["data_version"] == DATA_VERSION and manifest["counts"]["terms"] == 181
        assert manifest["counts"]["obsolete"] == 4 and manifest["licence"].startswith("CC BY 4.0") and manifest["files"][0]["sha256"] == sha256_text(text)
        monkeypatch.setenv("FUNSUITE_GO_DIR", str(root))
        assert check_tool_health("go")["ready"] is True

    def test_bootstrap_installs_once_and_keeps_a_complete_installation(self, tmp_path, monkeypatch, capsys):
        text = excerpt_text()
        self.patched(monkeypatch, text)
        root = tmp_path / "go"
        monkeypatch.setenv("FUNSUITE_GO_DIR", str(root))
        real, fetches = go_db.build_installation, []

        def build(target, reporter=None):  # the default fetch is the real download: stand in for it
            def fetch(url, path):
                fetches.append(url)
                return self.fake_fetch(text)(url, path)

            return real(target, reporter, fetch)

        monkeypatch.setattr(go_db, "build_installation", build)
        assert go_db.bootstrap_go() == root and fetches == [go_db.ONTOLOGY.url]
        out = capsys.readouterr().out
        assert "installing the Gene Ontology" in out and "181 terms (4 obsolete, 41 do-not-annotate, 122 alt_ids)" in out
        assert go_db.bootstrap_go() == root and fetches == [go_db.ONTOLOGY.url]  # complete: nothing downloaded again
        assert "present in" in capsys.readouterr().out

    def test_a_download_that_is_not_the_pin_is_refused_and_leaves_nothing(self, tmp_path, monkeypatch):
        text = excerpt_text()
        self.patched(monkeypatch, text)
        root = tmp_path / "go"
        with pytest.raises(PinMismatch, match="pinned"):
            go_db.build_installation(root, fetch=self.fake_fetch(text + "x"))
        assert not (root / "go-basic.obo").exists() and not (root / "manifest.json").exists()

    def test_a_header_without_the_licence_line_is_refused(self, tmp_path, monkeypatch):
        text = excerpt_text().replace("property_value: terms:license http://creativecommons.org/licenses/by/4.0/\n", "")
        assert text != excerpt_text()
        self.patched(monkeypatch, text)
        with pytest.raises(go.GoError, match="no longer states the licence"):
            go_db.build_installation(tmp_path / "go", fetch=self.fake_fetch(text))

    def test_another_data_version_than_the_pin_is_refused(self, tmp_path, monkeypatch):
        text = excerpt_text().replace(f"data-version: {DATA_VERSION}", "data-version: releases/2027-01-01", 1)
        self.patched(monkeypatch, text)
        with pytest.raises(go.GoError, match="data-version releases/2027-01-01, this package pins"):
            go_db.build_installation(tmp_path / "go", fetch=self.fake_fetch(text))

    def test_rules_that_do_not_fit_the_downloaded_release_are_refused(self, tmp_path, monkeypatch):
        text = excerpt_text().replace("name: lovastatin nonaketide synthase activity", "name: lovastatin synthase activity", 1)
        self.patched(monkeypatch, text)
        with pytest.raises(go.GoError, match="do not fit the pinned release"):
            go_db.build_installation(tmp_path / "go", fetch=self.fake_fetch(text))

    def test_the_installed_files_are_read_once_per_version(self, tmp_path, monkeypatch):
        root = install_for_unit_tests(monkeypatch, tmp_path / "go")
        first = go.open_installed()
        assert go.open_installed() is first and first.release == go_db.RELEASE
        assert go.installed_manifest()["release"] == go_db.RELEASE
        write_release(root, excerpt_text() + "\n[Term]\nid: GO:0099999\nname: added\nnamespace: biological_process\n")
        assert "GO:0099999" in go.open_installed().terms and go.open_installed() is not first

    def test_a_missing_installation_is_not_installed(self, tmp_path, monkeypatch):
        monkeypatch.setenv("FUNSUITE_GO_DIR", str(tmp_path / "none"))
        with pytest.raises(go.GoNotInstalled, match="funsuite setup --tools go"):
            go.open_installed()
        with pytest.raises(go.GoNotInstalled, match="funsuite setup --tools go"):
            go.installed_manifest()

    def test_the_asset_root_follows_the_helper(self, monkeypatch):
        monkeypatch.delenv("FUNSUITE_GO_DIR", raising=False)
        assert go.go_root().name == "go" and go.go_root().parent.name == "third_party"


# --------------------------------------------------------------------------------------------------------------------
# The installed release (needs `funsuite setup --tools go`)


@pytest.fixture(scope="module")
def installed() -> go.GoOntology:
    if not (go.go_root() / go.MANIFEST_FILE).is_file():
        pytest.skip("the Gene Ontology is not installed: run 'funsuite setup --tools go' (or set FUNSUITE_GO_DIR)")
    return go.open_installed()


@pytest.mark.integration
class TestTheInstalledRelease:
    """Reads the file ``funsuite setup --tools go`` installed (``FUNSUITE_GO_DIR`` or ``third_party/go``)."""

    def test_it_is_the_pinned_release_and_the_rules_fit_it(self, installed):
        assert go_db.check_go_health()["ready"] is True
        assert (installed.release, installed.data_version, installed.sha256) == (go_db.RELEASE, go_db.DATA_VERSION, go_db.ONTOLOGY.sha256)
        assert go.rules_problems(installed, go.load_rules()) == []
        counts = installed.counts()
        assert counts == {"terms": 48340, "current": 38092, "obsolete": 10248, "do_not_annotate": 459, "alt_ids": 3646}

    def test_the_excerpt_is_verbatim(self, installed):
        excerpt = go.GoOntology.from_text(excerpt_text(), RELEASE)
        for identifier, term in excerpt.terms.items():
            assert installed.terms[identifier] == term, identifier
