"""T475: the gene product in BGC Annotate, an informative input product kept and FunSuite naming only the rest.

``docs/bgc_annotate.md`` §29, ``docs/data_dictionary.md`` §8.B and §8.K; board decision 58 U3 ("a product already annotated in the
input, anything other than 'hypothetical protein' / 'uncharacterized protein', keeps its original product and gene name") and
decisions 34 and 38 (the input ``gene`` and ``product`` are identity labels, never evidence). The tests cover the preservation
rule on the card's own examples, the contract (a report written before T475 loads and exports as it did), reconciliation (no
input product moves a role, a class, a level, a flag or a conflict), the run summary and the version, the scope that carries
the labels, and the three exports. Nothing here runs a tool or reads a results tree.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
import yaml
from Bio import SeqIO
from test_annotation_export import (
    BGC_1,
    BGC_2,
    _export,
    _genes,
    _gff3_attributes,
    _report,
    _tsv,
    _write_tree,
)
from test_annotation_reconcile import ALL_DONE, BGC, ev, key, pfam

from funsuite_bgc_np import step_reports
from funsuite_bgc_np.bgc_annotate import load_scope, naming, run_bgc_annotate
from funsuite_bgc_np.bgc_annotate import reconcile as rc
from funsuite_bgc_np.bgc_annotate.export import ANNOTATED_GENES_TSV, ANNOTATED_GFF3, ANNOTATION_FEATURE_COLUMNS
from funsuite_bgc_np.bgc_annotate.reconcile import BgcContext, GeneInput, reconcile
from funsuite_bgc_np.consolidation.models import (
    ANNOTATION_RECONCILE_METHOD,
    NO_NAME_PRODUCT,
    BgcAnnotateReport,
    EcVote,
    EcVoteSource,
    GeneAnnotation,
    gene_product_export_facts,
    gene_product_inferences,
    gene_product_notes,
)

REPO = Path(__file__).resolve().parents[1]
RESOURCES = REPO / "src" / "funsuite_bgc_np" / "resources"
TABLE = naming.load_uninformative_products()


def judge(product: str | None, locus_tag: str = "AFUA_1G00910", protein_id: str | None = "XP_747123.1") -> naming.ProductJudgement:
    return TABLE.judge(product, locus_tag, protein_id)


def decide(product: str | None, gene_name: str | None = None, predicted: naming.PredictedProduct | None = None, **kw: Any):
    return naming.decide_product(
        locus_tag=kw.get("locus_tag", "AFUA_1G00910"),
        protein_id=kw.get("protein_id", "XP_747123.1"),
        input_product=product,
        input_gene_name=gene_name,
        table=TABLE,
        predicted=predicted,
    )


NAME = naming.PredictedProduct(
    name="MFS transporter",
    source="funsuite:N4_family_name",
    evidence_ids=("0123456789abcdef0002", "0123456789abcdef0001"),
    rule_version="1",
    inferences=("similar to AA sequence:UniProtKB:P12345", "protein motif:InterPro:IPR011701"),
)


# --------------------------------------------------------------------------- the preservation rule (the card's tests)


class TestThePreservationRule:
    @pytest.mark.parametrize(
        "product",
        [
            "putative MFS transporter",  # the card: kept verbatim
            "DUF3328 domain-containing protein",  # the card: kept
            "Zn(II)2Cys6 transcription factor",
            "cytochrome P450",
            "protein of unknown function DUF1234",  # a DUF name is informative
            "hypothetical protein, conserved",  # the whole name is not on the list
            "hypothetical protein-like",
            "uncharacterized protein 2",  # a bare number is no identifier: the product stays informative (conservative)
            "uncharacterized AFUA_1G00910 protein",  # an identifier in the middle is part of the name
            "hypothetical protein family",
            "Uncharacterized protein C1F5.07c family",
        ],
    )
    def test_every_other_product_is_informative_and_kept(self, product: str):
        assert judge(product) == naming.ProductJudgement(True, naming.REASON_INFORMATIVE)

    @pytest.mark.parametrize(
        "product, reason",
        [
            ("uncharacterized protein AFUA_1G00910", naming.REASON_LISTED),  # the card
            ("Hypothetical Protein", naming.REASON_LISTED),  # the card
            ("hypothetical protein", naming.REASON_LISTED),
            ("uncharacterized protein", naming.REASON_LISTED),
            ("  hypothetical \t protein  ", naming.REASON_LISTED),  # whitespace is normalised
            ("hypothetical protein", naming.REASON_LISTED),  # a no-break space is whitespace
            ("UNCHARACTERIZED PROTEIN", naming.REASON_LISTED),
            ("hypothetical protein (XP_747123.1)", naming.REASON_LISTED),  # a parenthetical id token
            ("Hypothetical protein [AFUA_1G00910]", naming.REASON_LISTED),
            ("hypothetical protein XP_747123", naming.REASON_LISTED),  # the protein id without its version
            ("hypothetical protein ANI_1_1234", naming.REASON_LISTED),  # a locus-tag-like token of another gene
            ("uncharacterized protein XP_001234567.1", naming.REASON_LISTED),  # a RefSeq accession
            ("hypothetical protein EAL12345.1", naming.REASON_LISTED),  # a GenBank accession with its version
            ("hypothetical protein AFUA_1G00910 XP_747123.1", naming.REASON_LISTED),  # two trailing identifiers
            ("conserved hypothetical protein", naming.REASON_LISTED),  # the six equivalents, decided by the user (decision 61)
            ("putative uncharacterized protein", naming.REASON_LISTED),
            ("uncharacterised protein", naming.REASON_LISTED),
            ("predicted protein", naming.REASON_LISTED),
            ("unnamed protein product", naming.REASON_LISTED),
            ("protein of unknown function", naming.REASON_LISTED),
            (None, naming.REASON_MISSING),  # the card: a missing product
            ("", naming.REASON_BLANK),
            ("   ", naming.REASON_BLANK),
            ("AFUA_1G00910", naming.REASON_IS_IDENTIFIER),  # the gene's locus tag
            ("afua_1g00910", naming.REASON_IS_IDENTIFIER),
            ("XP_747123.1", naming.REASON_IS_IDENTIFIER),  # its protein id
            ("XP_747123", naming.REASON_IS_IDENTIFIER),
        ],
    )
    def test_the_list_a_missing_product_and_a_product_that_is_the_gene_s_own_id_are_uninformative(self, product, reason: str):
        verdict = judge(product)
        assert not verdict.informative and verdict.reason == reason

    def test_a_product_that_is_only_some_other_genes_identifier_is_kept(self):
        # the card names the gene's own locus tag and protein id; a bare token of another gene is not guessed at
        assert judge("AFUA_2G00100").informative and judge("XP_999999.1").informative

    def test_the_name_is_matched_whole_never_by_a_word_inside_it(self):
        assert judge("putative hypothetical protein homolog").informative
        assert judge("hypothetical protein kinase").informative

    def test_the_list_is_the_two_names_of_the_user_then_the_six_equivalents_he_decided(self):
        """T523 (board decision 61, 2026-10-29, option A): the six names card T475 proposed are decided; nothing is proposed any more."""
        assert TABLE.decided == (
            "hypothetical protein",
            "uncharacterized protein",
            "conserved hypothetical protein",
            "putative uncharacterized protein",
            "uncharacterised protein",
            "predicted protein",
            "unnamed protein product",
            "protein of unknown function",
        )
        assert TABLE.proposed == ()
        assert TABLE.curation_status == "decided" and TABLE.version == "1.1.0"
        assert TABLE.names == {name.casefold() for name in TABLE.decided}
        assert yaml.safe_load((RESOURCES / "naming" / "uninformative_products.yaml").read_text(encoding="utf-8"))["confirmed_by"].startswith("board decision 61")

    def test_a_product_is_never_stripped_down_to_nothing(self):
        assert TABLE.strip_identifiers("AFUA_1G00910", "AFUA_1G00910") == "AFUA_1G00910"
        assert TABLE.strip_identifiers("hypothetical protein AFUA_1G00910", "AFUA_1G00910") == "hypothetical protein"


# --------------------------------------------------------------------------- the decision


class TestTheProductOfAGene:
    def test_an_informative_input_product_is_kept_verbatim(self):
        for product in ("putative MFS transporter", "Putative  MFS Transporter", "DUF3328 domain-containing protein", "Pfs, NACHT; x=y"):
            decision = decide(product)
            assert (decision.product, decision.product_source) == (product, "input_annotation")  # no cleaning, case or rewording

    def test_an_uninformative_input_becomes_hypothetical_protein_until_a_name_is_predicted(self):
        for product in ("uncharacterized protein AFUA_1G00910", "Hypothetical Protein", None, ""):
            decision = decide(product)
            assert (decision.product, decision.product_source) == (NO_NAME_PRODUCT, "none") and decision.predicted is None

    def test_an_uninformative_input_takes_the_predicted_name(self):
        decision = decide("hypothetical protein", predicted=NAME)
        assert (decision.product, decision.product_source) == ("MFS transporter", "funsuite:N4_family_name")
        assert decision.fields()["predicted_product_evidence_ids"] == ["0123456789abcdef0001", "0123456789abcdef0002"]  # sorted

    def test_the_predicted_name_never_replaces_an_informative_input_product(self):
        decision = decide("putative MFS transporter", predicted=NAME)
        fields = decision.fields()
        assert (fields["product"], fields["product_source"]) == ("putative MFS transporter", "input_annotation")
        assert (fields["predicted_product"], fields["predicted_product_source"]) == ("MFS transporter", "funsuite:N4_family_name")
        assert fields["predicted_product_rule_version"] == "1" and len(fields["predicted_product_inferences"]) == 2

    def test_the_input_gene_name_is_preserved_whatever_the_product_is(self):
        assert decide("putative MFS transporter", "mfsA").gene_name == "mfsA"
        assert decide("hypothetical protein", "mfsA").gene_name == "mfsA"
        assert decide("hypothetical protein", "mfsA", predicted=NAME).gene_name == "mfsA"

    def test_no_symbol_is_ever_invented(self):
        # a gene the input gives no symbol keeps none: not from the product, the predicted name or the locus tag
        for product in ("gliP", "GliZ transcription factor", "hypothetical protein", None):
            assert decide(product, None, predicted=NAME).gene_name is None
        assert decide("x", "   ").gene_name is None  # a blank name is no name
        assert decide("x", "").gene_name is None
        assert naming.predict_product(None, None, None) is None  # a gene no annotator searched has no call

    def test_the_predictor_is_the_one_seam(self):
        # a gene no annotator searched has no call, and a resource without the policy names nothing
        assert naming.predict_product(None, object(), rc.load_resources()) is None
        assert naming.predict_product(object(), object(), object()) is None


# --------------------------------------------------------------------------- the resource


class TestTheResource:
    def text(self) -> str:
        return (RESOURCES / "naming" / "uninformative_products.yaml").read_text(encoding="utf-8")

    def test_the_file_is_what_the_module_reads(self):
        assert TABLE.sha256 == naming.parse_uninformative_products(self.text()).sha256
        assert naming.UNINFORMATIVE_PRODUCT_METHOD == "funsuite-heuristic:uninformative-product"
        assert yaml.safe_load(self.text())["method"] == naming.UNINFORMATIVE_PRODUCT_METHOD

    @pytest.mark.parametrize(
        "old, new, message",
        [
            ("method: funsuite-heuristic:uninformative-product", "method: funsuite-heuristic:other", "method must be"),
            ("  decided:\n    - hypothetical protein", "  decided:\n    - uncharacterized protein", "first decided name"),
            ("    - predicted protein\n", "    - predicted protein\n    - Predicted Protein\n", "listed once"),
            ("curation_status: decided", "curation_status: proposed", "'decided' exactly when no name is proposed"),
            ("curation_status: decided", "curation_status: approved", "curation_status must be one of decided, proposed"),
            ("  proposed: []\n", "  proposed:\n    - protein of unknown function 2\n", "'decided' exactly when no name is proposed"),
            ("  proposed: []\n", "  proposed: nothing\n", "names.proposed must be a non-empty list"),
            ("  decided:\n    - hypothetical protein", "  decided: []\n  x:\n    - hypothetical protein", "names must hold"),
            ('version: "1.1.0"', "version: ''", "no version"),
            ("pattern: \"[A-Za-z]{2}_[0-9]{6,}(?:\\\\.[0-9]+)?\"", 'pattern: "[A-Z"', "identifier token refseq_protein"),
            ("    - predicted protein\n", "    - predicted protein\n    - AB_123456\n", "matched by an identifier token"),
            ("  proposed: []\n", "  other: []\n", "decided.*proposed"),
        ],
    )
    def test_a_resource_that_breaks_its_rules_is_refused(self, old: str, new: str, message: str):
        text = self.text()
        assert old in text, old
        with pytest.raises(naming.NamingResourceError, match=message):
            naming.parse_uninformative_products(text.replace(old, new, 1))

    def resources_with_naming(self, text: str | None) -> rc.Resources:
        return rc.parse_resources(
            (RESOURCES / rc.POLICIES_FILE).read_text(),
            (RESOURCES / rc.CLASS_MAP_FILE).read_text(),
            (RESOURCES / rc.KO_FILE).read_text(),
            (RESOURCES / "tf" / "te_domains.tsv").read_text(),
            (RESOURCES / "kegg" / "ko_specificity.tsv").read_text(),
            naming_text=text,
        )

    def test_the_list_is_part_of_the_reconciliation_version_and_of_its_tool_run(self):
        res = rc.load_resources()
        same = self.resources_with_naming(self.text())
        other = self.resources_with_naming(self.text().replace("    - predicted protein\n", "", 1))
        assert other.uninformative.sha256 != same.uninformative.sha256
        assert rc.reconciliation_version(other, rc.thresholds()) != rc.reconciliation_version(same, rc.thresholds())
        assert rc.reconciliation_version(self.resources_with_naming(None), rc.thresholds()) == rc.reconciliation_version(same, rc.thresholds())
        database = next(d for d in rc.resource_databases(res) if d.name == rc.NAMING_FILE)
        assert (database.version, database.sha256) == (TABLE.version, TABLE.sha256)


# --------------------------------------------------------------------------- the contract


def _gene(**values: Any) -> GeneAnnotation:
    base: dict[str, Any] = {
        "locus_tag": "G1",
        "bgc_ids": [BGC],
        "role": "unknown",
        "level": "E5",
        "summary": "Unknown (E5).",
        "method": ANNOTATION_RECONCILE_METHOD,
    }
    return GeneAnnotation(**{**base, **values})


class TestTheContract:
    def test_a_summary_written_before_the_card_loads_and_records_no_product(self):
        gene = _gene()
        assert (gene.gene_name, gene.product, gene.product_source) == (None, None, None)
        assert (gene.predicted_product, gene.predicted_product_source, gene.predicted_product_evidence_ids) == (None, None, [])
        assert (gene.predicted_product_rule_version, gene.predicted_product_inferences) == (None, [])
        assert gene_product_export_facts(gene) == {} and gene_product_notes(gene) == [] and gene_product_inferences(gene) == []
        # and a report on disk that has none of the keys loads
        dumped = json.loads(gene.model_dump_json())
        for name in (
            "gene_name", "product", "product_source", "predicted_product", "predicted_product_source",
            "predicted_product_evidence_ids", "predicted_product_rule_version", "predicted_product_inferences",
        ):
            del dumped[name]
        assert GeneAnnotation.model_validate(dumped) == gene

    def test_the_three_sources(self):
        assert _gene(product="putative MFS transporter", product_source="input_annotation").product_source == "input_annotation"
        assert _gene(product=NO_NAME_PRODUCT, product_source="none").product == NO_NAME_PRODUCT
        named = _gene(
            product="MFS transporter", product_source="funsuite:N4_family_name", predicted_product="MFS transporter",
            predicted_product_source="funsuite:N4_family_name", predicted_product_rule_version="1",
        )
        assert named.product == named.predicted_product

    @pytest.mark.parametrize(
        "values, message",
        [
            ({"product": "x"}, "recorded together"),
            ({"product_source": "none"}, "recorded together"),
            ({"product": "x", "product_source": "database"}, "not 'input_annotation'"),
            ({"product": "x", "product_source": "funsuite:"}, "not 'input_annotation'"),
            ({"product": "x", "product_source": "none"}, "gene with product_source none"),
            ({"product": "  ", "product_source": "input_annotation"}, "never blank"),
            ({"gene_name": " "}, "never blank"),
            ({"product": "x", "product_source": "funsuite:N1"}, "predicted_product as its product"),
            (
                {"product": "x", "product_source": "funsuite:N1", "predicted_product": "x", "predicted_product_source": "funsuite:N2",
                 "predicted_product_rule_version": "1"},
                "predicted_product_source as its product_source",
            ),
            ({"predicted_product_source": "funsuite:N1"}, "come with a predicted_product"),
            ({"predicted_product_inferences": ["protein motif:InterPro:IPR1"]}, "come with a predicted_product"),
            ({"predicted_product": "x"}, "with its source"),
            ({"predicted_product": "x", "predicted_product_source": "input_annotation"}, "with its source"),
            ({"predicted_product": "x", "predicted_product_source": "funsuite:N1"}, "version of the rule"),
            (
                {"predicted_product": "x", "predicted_product_source": "funsuite:N1", "predicted_product_rule_version": "1",
                 "predicted_product_evidence_ids": ["b" * 20, "a" * 20]},
                "sorted",
            ),
            (
                {"predicted_product": "x", "predicted_product_source": "funsuite:N1", "predicted_product_rule_version": "1",
                 "predicted_product_inferences": ["UniProt says so"]},
                "INSDC /inference",
            ),
            (
                {"predicted_product": "x", "predicted_product_source": "funsuite:N1", "predicted_product_rule_version": "1",
                 "predicted_product_inferences": ["similar to AA sequence"]},
                "INSDC /inference",
            ),
        ],
    )
    def test_a_summary_that_breaks_the_rules_is_refused(self, values: dict[str, Any], message: str):
        with pytest.raises(ValueError, match=message):
            _gene(**values)

    @pytest.mark.parametrize(
        "inference",
        [
            "similar to AA sequence:UniProtKB:P12345",
            "protein motif:InterPro:IPR001128",
            "profile:Pfam:PF00067",
            "similar to AA sequence (same species):RefSeq:XP_747123.1",
            "EXISTENCE: similar to AA sequence:UniProtKB:P12345",
            "ab initio prediction:SignalP:6.0",
        ],
    )
    def test_the_inference_values_are_insdc_valid(self, inference: str):
        gene = _gene(
            product="MFS transporter", product_source="funsuite:N4", predicted_product="MFS transporter",
            predicted_product_source="funsuite:N4", predicted_product_rule_version="1", predicted_product_inferences=[inference],
        )
        assert gene_product_inferences(gene) == [inference]

    def test_the_inferences_of_a_name_the_input_gave_are_not_written(self):
        gene = _gene(
            product="putative MFS transporter", product_source="input_annotation", predicted_product="MFS transporter",
            predicted_product_source="funsuite:N4", predicted_product_rule_version="1",
            predicted_product_inferences=["protein motif:InterPro:IPR011701"],
        )
        assert gene_product_inferences(gene) == [] and gene_product_notes(gene) == []


# --------------------------------------------------------------------------- reconciliation


def _vote() -> list[EcVote]:
    return [
        EcVote(
            ec="EC:1.1.1.-", depth=3, families=["ORTH", "REF"], status="accepted",
            sources=[EcVoteSource(family="ORTH", annotator="eggnog_mapper", evidence_id="0123456789abcdef0001", ec="EC:1.1.1.-")],
        )
    ]


class TestReconciliation:
    GENES = [
        ("G1", "putative MFS transporter", "mfsA"),
        ("G2", "uncharacterized protein G2", None),
        ("G3", "Hypothetical Protein", "gliP"),
        ("G4", "DUF3328 domain-containing protein", None),
        ("G5", None, None),
        ("G6", "Zn(II)2Cys6 transcription factor", "gliZ"),
    ]

    def reconcile(self, genes=None, **kw):
        genes = genes or self.GENES
        rows = [
            pfam("PF00067", tag) for tag, _, _ in genes if tag not in kw.get("keyless", ())
        ] + [ev("antismash_harvest", "miner_core_call", "antiSMASH:core", tag) for tag, _, _ in genes if tag not in kw.get("keyless", ())]
        by_key: dict[str, list] = {}
        for row in rows:
            by_key.setdefault(str(row.seq_key), []).append(row)
        inputs = [
            GeneInput(
                tag, f"XP_{tag}.1", (BGC,), None if tag in kw.get("keyless", ()) else key(tag),
                "the translation holds an internal stop (*) at residue 4" if tag in kw.get("keyless", ()) else None, name, product,
            )
            for tag, product, name in genes
        ]
        return reconcile(inputs, [BgcContext(BGC, tuple(tag for tag, _, _ in genes))], by_key, {}, ALL_DONE, res=rc.load_resources())

    def test_each_gene_gets_the_product_the_rule_gives(self):
        result = self.reconcile()
        by_tag = {gene.locus_tag: gene for gene in result.genes}
        expected = {
            "G1": ("putative MFS transporter", "input_annotation", "mfsA"),
            "G2": ("cytochrome P450", "funsuite:N4_family_name", None),  # P18 (T476): the class's generic name
            "G3": ("cytochrome P450", "funsuite:N4_family_name", "gliP"),
            "G4": ("DUF3328 domain-containing protein", "input_annotation", None),
            "G5": ("cytochrome P450", "funsuite:N4_family_name", None),
            "G6": ("Zn(II)2Cys6 transcription factor", "input_annotation", "gliZ"),
        }
        assert {tag: (gene.product, gene.product_source, gene.gene_name) for tag, gene in by_tag.items()} == expected
        # the predicted name is computed for every gene, an informative input included, and never replaces the input's product
        assert {gene.predicted_product for gene in result.genes} == {"cytochrome P450"}

    def test_a_gene_with_no_usable_translation_keeps_its_input_product_and_stays_unknown(self):
        result = self.reconcile(keyless=("G1", "G2"))
        by_tag = {gene.locus_tag: gene for gene in result.genes}
        assert (by_tag["G1"].product, by_tag["G1"].product_source, by_tag["G1"].gene_name) == ("putative MFS transporter", "input_annotation", "mfsA")
        assert (by_tag["G2"].product, by_tag["G2"].product_source) == (NO_NAME_PRODUCT, "none")
        assert by_tag["G1"].role == "unknown" and by_tag["G1"].level == "E5" and by_tag["G1"].tools_run == []

    def test_an_input_product_is_an_identity_label_it_moves_nothing(self):
        """Decisions 34 and 38: change every input product (and gene name) to anything, and no role, class, level, flag,
        conflict, EC, evidence row or summary moves. Only the product fields do."""
        def decided(result) -> list[dict[str, Any]]:
            skipped = {"gene_name", "product", "product_source", "predicted_product", "predicted_product_source"}
            return [{k: v for k, v in gene.model_dump().items() if k not in skipped} for gene in result.genes]

        base = self.reconcile()
        for product, name in (
            ("cytochrome P450 monooxygenase", "cyp1"),
            ("polyketide synthase", None),
            ("transcription factor", "gliZ"),
            ("ABC transporter", "abcA"),
            ("hypothetical protein", None),
            (None, None),
        ):
            changed = self.reconcile([(tag, product, name) for tag, _, _ in self.GENES])
            assert decided(changed) == decided(base), product
            assert [b.model_dump() for b in changed.bgcs] == [b.model_dump() for b in base.bgcs]
        # a product that says "polyketide synthase" does not make a gene one: it is informative and kept, nothing more
        gene = next(g for g in self.reconcile([("G1", "polyketide synthase", None)]).genes)
        assert gene.product == "polyketide synthase" and gene.protein_class != "polyketide_synthase"

    def test_the_summary_template_does_not_mention_the_product(self):
        with_product = self.reconcile([("G1", "putative MFS transporter", "mfsA")]).genes[0]
        without = self.reconcile([("G1", None, None)]).genes[0]
        assert with_product.summary == without.summary and "MFS" not in with_product.summary

    def test_the_run_summary_counts_what_it_kept_and_what_it_left_to_be_named(self):
        summary = self.reconcile().summary["product_names"]
        assert summary["method"] == "funsuite-heuristic:uninformative-product"
        assert (summary["genes"], summary["informative_input"], summary["uninformative_input"]) == (6, 3, 3)
        assert summary["uninformative_by_reason"] == {"listed": 2, "missing": 1}
        assert summary["uninformative_by_listed_name"] == {"hypothetical protein": 1, "uncharacterized protein": 1}
        assert summary["by_product_source"] == {"input_annotation": 3, "funsuite": 3}
        assert (summary["genes_with_predicted_product"], summary["genes_with_input_gene_name"]) == (6, 3)
        assert summary["predicted_product_by_rung"] == {"N4_family_name": 6}
        assert summary["predicted_product_method"] == "funsuite-heuristic:product-name" and summary["predicted_product_rule_version"] == "7"
        assert set(summary["predicted_product_tables"]) == {
            "naming/name_rules.yaml", "naming/core_architecture_names.yaml", "naming/family_name_templates.yaml", "naming/mibig_compound_stems.yaml",
            "naming/starship_component_names.yaml", "naming/superfamily_names.tsv", "naming/cdd_panther_names.tsv",
        }
        assert summary["list_version"] == TABLE.version and summary["list_curation_status"] == "decided"
        assert "policy P18" in summary["note"] and "curation_status decided/reviewed and the classes' generic names (the class map's product_name) are reviewed" in summary["note"]
        resources = self.reconcile().summary["resources"]
        assert resources[rc.NAMING_FILE]["sha256"] == TABLE.sha256

    def test_the_policies_are_at_the_version_that_carries_the_card(self):
        version = yaml.safe_load((RESOURCES / rc.POLICIES_FILE).read_text())["version"]
        assert tuple(int(part) for part in version.split(".")) >= (1, 17, 0)


# --------------------------------------------------------------------------- the scope


class TestTheScopeCarriesTheInputLabels:
    def test_load_scope_reads_the_labels_of_the_bgc_mining_report(self, tmp_path: Path):
        sample = _write_tree(tmp_path / "results")
        path = sample / step_reports.BGC_MINING_REPORT
        data = json.loads(path.read_text())
        labels = {"TST_0001": ("gliP", "putative MFS transporter"), "TST_0003": (None, "uncharacterized protein TST_0003")}
        for bgc in data["bgcs"]:
            for gene in bgc["genes"]:
                if gene["locus_tag"] in labels:
                    gene["gene_name"], gene["product"] = labels[gene["locus_tag"]]
        path.write_text(json.dumps(data), encoding="utf-8")
        scope = load_scope(path)
        assert (scope.genes["TST_0001"].gene_name, scope.genes["TST_0001"].product) == ("gliP", "putative MFS transporter")
        assert (scope.genes["TST_0003"].gene_name, scope.genes["TST_0003"].product) == (None, "uncharacterized protein TST_0003")
        assert (scope.genes["TST_0002"].gene_name, scope.genes["TST_0002"].product) == (None, None)  # the input gave none
        report = run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [], cpus=1)
        by_tag = {gene.locus_tag: gene for gene in report.genes}
        assert (by_tag["TST_0001"].product, by_tag["TST_0001"].product_source, by_tag["TST_0001"].gene_name) == (
            "putative MFS transporter", "input_annotation", "gliP"
        )
        assert (by_tag["TST_0003"].product, by_tag["TST_0003"].product_source) == (NO_NAME_PRODUCT, "none")
        assert (by_tag["TST_0002"].product, by_tag["TST_0002"].product_source) == (NO_NAME_PRODUCT, "none")
        assert report.metadata["reconciliation"]["product_names"]["informative_input"] == 1
        disk = BgcAnnotateReport.model_validate_json((sample / step_reports.BGC_ANNOTATE_REPORT).read_text())
        assert disk == report


# --------------------------------------------------------------------------- the exports


def _genes_with_products() -> list[GeneAnnotation]:
    """The export tests' four genes with product fields; the GenBank of the test tree gives every CDS ``/product="<tag> product"``
    but TST_0002's."""
    named = dict(
        predicted_product="serine/threonine protein kinase", predicted_product_source="funsuite:N4_family_name",
        predicted_product_rule_version="1",
        predicted_product_evidence_ids=["0123456789abcdef0003"],
        predicted_product_inferences=["similar to AA sequence:UniProtKB:P12345", "protein motif:InterPro:IPR000719"],
    )
    plan: dict[str, dict[str, Any]] = {
        # the input annotated it: kept verbatim, its gene name too; FunSuite predicts a name beside it that is not used
        "TST_0001": dict(
            product="TST_0001 product", product_source="input_annotation", gene_name="abcA",
            predicted_product="cytochrome P450", predicted_product_source="funsuite:N4_family_name",
            predicted_product_rule_version="1", predicted_product_inferences=["protein motif:InterPro:IPR001128"],
        ),
        # the input gave nothing and FunSuite has no name: hypothetical protein, and the accepted EC goes to a /note
        "TST_0002": dict(
            product=NO_NAME_PRODUCT, product_source="none", ec=["EC:1.1.1.-"], ec_votes=_vote(), ec_rule_version="1",
        ),
        # the input gave nothing and FunSuite names it
        "TST_0003": dict(product=named["predicted_product"], product_source="funsuite:N4_family_name", **named),
        # the input annotated it, FunSuite predicted another name: the input wins
        "TST_0004": dict(
            product="TST_0004 product", product_source="input_annotation", predicted_product="MFS transporter",
            predicted_product_source="funsuite:N4_family_name", predicted_product_rule_version="1",
            predicted_product_inferences=["protein motif:InterPro:IPR011701"],
        ),
    }
    return [gene.model_copy(update=plan[gene.locus_tag]) for gene in _genes()]


def _product_report() -> BgcAnnotateReport:
    genes = [GeneAnnotation.model_validate(gene.model_dump()) for gene in _genes_with_products()]  # validated, not only copied
    return _report(genes)


@pytest.fixture
def sample(tmp_path: Path) -> Path:
    return _write_tree(tmp_path / "results")


def _cds(path: Path) -> dict[str, dict[str, list[str]]]:
    record = SeqIO.read(str(path), "genbank")
    return {f.qualifiers["protein_id"][0]: dict(f.qualifiers) for f in record.features if f.type == "CDS"}


class TestTheExports:
    def test_the_gene_table_carries_the_names(self, sample: Path):
        exports, _ = _export(sample, _product_report())
        rows = _tsv(exports / ANNOTATED_GENES_TSV)
        assert tuple(rows[0]) == ANNOTATION_FEATURE_COLUMNS
        assert rows[0][:10] == [
            "sample_id", "bgc_id", "locus_tag", "protein_id", "gene_name", "gene_name_source", "product", "product_source",
            "predicted_product", "predicted_product_source",
        ]
        by_tag = {row[2]: dict(zip(rows[0], row, strict=True)) for row in rows[1:]}
        assert (by_tag["TST_0001"]["gene_name"], by_tag["TST_0001"]["product"], by_tag["TST_0001"]["product_source"]) == (
            "abcA", "TST_0001 product", "input_annotation"
        )
        assert (by_tag["TST_0001"]["predicted_product"], by_tag["TST_0001"]["predicted_product_source"]) == (
            "cytochrome P450", "funsuite:N4_family_name"
        )
        assert (by_tag["TST_0002"]["product"], by_tag["TST_0002"]["product_source"], by_tag["TST_0002"]["predicted_product"]) == (
            NO_NAME_PRODUCT, "none", ""
        )
        assert (by_tag["TST_0003"]["product"], by_tag["TST_0003"]["product_source"]) == ("serine/threonine protein kinase", "funsuite:N4_family_name")

    def test_the_gff3_carries_product_and_its_source_after_protein_id(self, sample: Path):
        exports, _ = _export(sample, _product_report())
        lines = [line for line in (exports / ANNOTATED_GFF3).read_text(encoding="utf-8").splitlines() if "\tCDS\t" in line]
        first = _gff3_attributes(next(line for line in lines if f"{BGC_1}_TST_0001" in line))
        assert (first["protein_id"], first["product"], first["product_source"]) == ("XP_1.1", "TST_0001 product", "input_annotation")
        assert list(first)[list(first).index("protein_id") + 1 : list(first).index("protein_id") + 3] == ["product", "product_source"]
        third = _gff3_attributes(next(line for line in lines if f"{BGC_1}_TST_0003" in line))
        assert (third["product"], third["product_source"]) == ("serine/threonine protein kinase", "funsuite:N4_family_name")
        assert "gene_name" not in first and "gene=" not in "".join(lines)  # the GFF3 asks for no symbol

    def test_the_genbank_product_is_the_inputs_verbatim_when_the_input_annotated_the_gene(self, sample: Path):
        exports, _ = _export(sample, _product_report())
        whole = {f.qualifiers["protein_id"][0]: dict(f.qualifiers) for f in next(SeqIO.parse(str(sample / step_reports.BGC_MINING_GENBANK), "genbank")).features if f.type == "CDS"}
        written = _cds(exports / "clusters" / f"{BGC_1}.gbk")
        # byte for byte the input's own /product, and nothing of FunSuite's naming added to the CDS
        for protein_id in ("XP_1.1", "XP_4.1"):
            qualifiers = written.get(protein_id) or _cds(exports / "clusters" / f"{BGC_2}.gbk")[protein_id]
            assert qualifiers["product"] == whole[protein_id]["product"]
            assert "inference" not in qualifiers
            assert not any(note.startswith("product name:") for note in qualifiers["note"])

    def test_the_input_gene_name_is_the_only_gene_qualifier(self, sample: Path):
        exports, _ = _export(sample, _product_report())
        written = _cds(exports / "clusters" / f"{BGC_1}.gbk")
        assert written["XP_1.1"]["gene"] == ["abcA"]  # the input's name, the CDS had none
        assert "gene" not in written["XP_2.1"] and "gene" not in written["XP_3.1"]  # no symbol is invented
        # a CDS that has a /gene keeps it: the export never overwrites an input symbol
        gene = _genes_with_products()[0].model_copy(update={"gene_name": "other"})
        from Bio.SeqFeature import FeatureLocation, SeqFeature

        from funsuite_bgc_np.consolidation.genome_io import add_gene_annotation_qualifiers

        feature = SeqFeature(FeatureLocation(0, 9, strand=1), type="CDS", qualifiers={"locus_tag": ["TST_0001"], "gene": ["abcA"]})
        add_gene_annotation_qualifiers(feature, gene)
        assert feature.qualifiers["gene"] == ["abcA"]

    def test_a_hypothetical_protein_is_written_and_its_ec_goes_to_a_note_never_to_ec_number(self, sample: Path):
        exports, _ = _export(sample, _product_report())
        qualifiers = _cds(exports / "clusters" / f"{BGC_1}.gbk")["XP_2.1"]
        assert qualifiers["product"] == [NO_NAME_PRODUCT]
        assert "EC_number" not in qualifiers and "inference" not in qualifiers
        notes = qualifiers["note"]
        assert any("EC:1.1.1.-" in note and "not in /EC_number" in note and NO_NAME_PRODUCT in note for note in notes)
        assert qualifiers["fs_ec"] == ["EC:1.1.1.-"]
        # an input-preserved CDS gets no EC note: its EC is /fs_ec, and nothing is added for the naming
        none_for_a_named_product = _cds(exports / "clusters" / f"{BGC_1}.gbk")["XP_1.1"]
        assert not any("EC number" in note or "EC_number" in note for note in none_for_a_named_product["note"])

    def test_a_funsuite_named_cds_cites_its_rule_and_its_evidence(self, sample: Path):
        exports, _ = _export(sample, _product_report())
        qualifiers = _cds(exports / "clusters" / f"{BGC_1}.gbk")["XP_3.1"]
        assert qualifiers["product"] == ["serine/threonine protein kinase"]
        assert "product name: FunSuite N4_family_name (1)" in qualifiers["note"]
        assert qualifiers["inference"] == ["similar to AA sequence:UniProtKB:P12345", "protein motif:InterPro:IPR000719"]
        assert qualifiers["note"][0] == "a note the consolidation kept"  # the CDS's own note keeps its place
        # the gene two BGCs share is written the same in both
        assert _cds(exports / "clusters" / f"{BGC_2}.gbk")["XP_3.1"]["inference"] == qualifiers["inference"]

    def test_a_report_written_before_the_card_exports_as_it_did(self, sample: Path):
        exports, _ = _export(sample)  # the export tests' old-style genes: no product anywhere
        lines = [line for line in (exports / ANNOTATED_GFF3).read_text(encoding="utf-8").splitlines() if "\tCDS\t" in line]
        assert not re.search(r"product=|product_source=|gene=", "".join(lines))
        rows = _tsv(exports / ANNOTATED_GENES_TSV)
        columns = {name: index for index, name in enumerate(rows[0])}
        assert {row[columns[name]] for row in rows[1:] for name in ("gene_name", "product", "product_source", "predicted_product", "predicted_product_source")} == {""}
        written = _cds(exports / "clusters" / f"{BGC_1}.gbk")
        assert written["XP_1.1"]["product"] == ["TST_0001 product"]  # the input's own /product, untouched
        assert "product" not in written["XP_2.1"] and "gene" not in written["XP_1.1"]
        assert not any(note.startswith("product name:") for qualifiers in written.values() for note in qualifiers["note"])
