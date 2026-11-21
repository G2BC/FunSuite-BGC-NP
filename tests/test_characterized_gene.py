"""T782 (the user's decision of 2026-11-11, D1 to D5): a characterized gene takes its gene symbol and product from the source that records it.

A gene that is the SAME PROTEIN as a characterized gene of the SAME SPECIES (a Swiss-Prot Fungi hit at an identity of at least 0.95 with both coverages of at least 0.80 and a taxon relation of
R0 to R2, or a FunBGCs gene an S1 curated match pairs with it) takes the source's protein name verbatim (policy P18 rung ``N0b_characterized_gene``) and the gene symbol the source records
(``GeneAnnotation.gene_symbol``), Swiss-Prot Fungi before FunBGCs, every source kept beside the chosen one.

The cases are REAL rows of the kept 368-Starship batch (``tests/fixtures/annotation/characterized_gene/rows.json``: the ``reference_homology`` and ``context_ingest`` rows of five genes' clusters
with an identity of at least 0.9, qualifiers cut to the keys the rule reads): the four genes of SSB002279.1's fumihopaside cluster (``afumA`` to ``afumD``, Swiss-Prot Fungi and an S1 FunBGCs
pair), a Swiss-Prot-only effector (``BAS1``), an HrmA cluster protein whose name carries the reference strain's locus tag and has no symbol, ``pgaB`` whose every hit is of another family (R4)
and a Starship MYB that rung N0 names. The S2 pair is derived from the afumA pair; each floor, the source order and the locus-tag removal are attacked by a mutant of the module.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from test_annotation_reconcile import ALL_DONE, BGC, done, key
from test_ec_consensus import NOM, egg_ec, hitec_ec
from test_ec_consensus import ev as ev_ec

from funsuite_bgc_np.bgc_annotate import characterized_gene as cg
from funsuite_bgc_np.bgc_annotate import product_names as pn
from funsuite_bgc_np.bgc_annotate import reconcile as rc
from funsuite_bgc_np.bgc_annotate import syntenic_ortholog as so
from funsuite_bgc_np.bgc_annotate.export import AnnotationFeature
from funsuite_bgc_np.bgc_annotate.reconcile import BgcContext, GeneInput, reconcile
from funsuite_bgc_np.consolidation import models as m
from funsuite_bgc_np.consolidation.genome_io import add_gene_annotation_qualifiers, annotate_cds_features
from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.final_output import gene_rows

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "annotation" / "characterized_gene" / "rows.json"
CASES = json.loads(FIXTURE.read_text(encoding="utf-8"))["genes"]
DONE = [*ALL_DONE, done("curated_match"), done("cupp"), done("ec_predictor_hitec")]
VALUES = TOOL_DEFAULTS["bgc_annotate"]
AFUM = CASES["afum_cluster_ssb002279"]["loci"]
G160, G170, G180, G190 = (f"SSB002279.1_g00{n}" for n in (160, 170, 180, 190))


@pytest.fixture(autouse=True)
def _defaults(monkeypatch):
    for name, value in (
        ("reconcile_merops_min_unit_coverage", 0.5),
        ("reconcile_class_from_capped_rows", False),
        ("reconcile_p7_family_level", True),
        ("reconcile_ignored_reference_databases", []),
        ("reconcile_ignored_annotators", []),
        ("reconcile_ignored_interproscan_members", []),
    ):
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], name, value)


# ------------------------------------------------------------------------------------------------------ the rows of the real cases


def _rows(locus: str, case: str, edit: Any = None) -> list:
    """The evidence rows of one real gene (``edit`` may change a row's dict first)."""
    rows = []
    for raw in CASES[case]["loci"][locus]["rows"]:
        raw = json.loads(json.dumps(raw))
        if edit is not None:
            edit(raw)
        rows.append(
            ev_ec(
                raw["annotator"],
                raw["feature_type"],
                raw["feature_id"],
                locus,
                level_hint=raw["level_hint"],
                qualifiers=raw["qualifiers"],
                identity=float(raw["identity"]) if raw["identity"] else None,
                q_coverage=float(raw["q_coverage"]) if raw["q_coverage"] else None,
                t_coverage=float(raw["t_coverage"]) if raw["t_coverage"] else None,
                **({"score": float(raw["score"]), "score_kind": "bitscore"} if raw["score"] else {}),
                db_name=raw["db_name"] or None,
                db_version=raw["db_version"] or None,
            )
        )
    return rows


def _pairs(locus: str, case: str, *, label: str | None = None) -> list[so.SyntenicGene]:
    return [
        so.SyntenicGene(
            locus_tag=locus,
            bgc_id=BGC,
            record_id=p["record_id"],
            label=label or p["label"],
            label_name=p["label_name"],
            source=p["source"],
            accession=p["accession"],
            reference=p["reference"],
            identity=p["identity"],
            abs_tau=p["abs_tau"],
            symbol=p["symbol"],
            product=p["product"],
            source_label=label or p["label"],
        )
        for p in CASES[case]["loci"][locus]["pairs"]
    ]


def _run(rows: list, pairs: list[so.SyntenicGene] = (), *, tag: str, product: str | None = None, gene_name: str | None = None):
    by_key: dict[str, list] = {}
    for row in rows:
        by_key.setdefault(str(row.seq_key), []).append(row)
    original = rc.syntenic_genes
    rc.syntenic_genes = lambda _rows, bgc_id, *, min_identity: [p for p in pairs if p.identity is not None and p.identity >= min_identity]
    try:
        result = reconcile(
            [GeneInput(tag, None, (BGC,), key(tag), None, gene_name, product, None)],
            [BgcContext(BGC, (tag,), None)],
            by_key,
            {},
            DONE,
            bgc_searchers={"antismash_harvest", "context_ingest"},
            nomenclature=NOM,
        )
    finally:
        rc.syntenic_genes = original
    return next(g for g in result.genes if g.locus_tag == tag)


def _afum(locus: str, **kw):
    return _run(_rows(locus, "afum_cluster_ssb002279"), _pairs(locus, "afum_cluster_ssb002279"), tag=locus, **kw)


# ------------------------------------------------------------------------------------------------------ SSB002279.1: afumA to afumD


class TestTheFumihopasideCluster:
    @pytest.mark.parametrize(
        ("locus", "symbol", "accession", "swissprot_name", "funbgcs_name"),
        [
            (G160, "afumA", "B0Y565", "Squalene hopane cyclase afumA", "oxidosqualene cyclase AfumA"),
            (G170, "afumB", "B0Y566", "Cytochrome P450 monooxygenase afumB", "cytochrome P450 monooxygenase AfumB"),
            (G180, "afumC", "B0Y567", "Glycosyltransferase afumC", "glycosyltransferase AfumC"),
            (G190, "afumD", "B0Y568", "Zn(2)-C6 fungal-type transcription factor afumD", "transcription factor AfumD"),
        ],
    )
    def test_each_gene_takes_swiss_prots_symbol_and_name_with_funbgcs_beside_it(self, locus, symbol, accession, swissprot_name, funbgcs_name):
        gene = _afum(locus)
        assert (gene.gene_symbol, gene.gene_symbol_source) == (symbol, f"swissprot_fungi:{accession}")
        # D2 and D3: Swiss-Prot's name verbatim (the symbol stays in it) and it is the gene's product
        assert (gene.predicted_product, gene.predicted_product_source) == (swissprot_name, "funsuite:N0b_characterized_gene")
        assert (gene.product, gene.product_source) == (swissprot_name, "funsuite:N0b_characterized_gene")
        assert gene.predicted_product_rule_version == "7"
        # D2: every source is kept beside the chosen one, Swiss-Prot Fungi first
        assert [r.source for r in gene.characterized_references] == ["swissprot_fungi", "funbgcs"]
        sp, fb = gene.characterized_references
        assert (sp.accession, sp.entry, sp.release, sp.symbol, sp.product, sp.name) == (accession, f"{symbol.upper()}_ASPFC", "2026_03", symbol, swissprot_name, swissprot_name)
        assert sp.taxon_relation == "R2" and sp.identity >= 0.95 and sp.q_coverage >= 0.8 and sp.t_coverage >= 0.8 and sp.reference_locus_tags == []
        assert (fb.symbol, fb.product, fb.name, fb.entry, fb.curated_record, fb.taxon_relation) == (symbol, funbgcs_name, funbgcs_name, "FBGC00466", "BGC0002173+FBGC00466", "R2")
        # the evidence behind the symbol and the INSDC citation of both
        assert len(gene.gene_symbol_evidence_ids) == 1 and gene.gene_symbol_evidence_ids == sp.evidence_ids
        assert gene.gene_symbol_inferences == [f"similar to AA sequence (same species):UniProtKB:{accession}"]
        assert gene.predicted_product_inferences == gene.gene_symbol_inferences
        assert fb.inference == f"similar to AA sequence (same species):FunBGCs:{fb.accession}"
        assert gene.gene_name is None  # the input gave none: the symbol sits beside it, never in its place

    def test_the_symbol_alone_comes_from_the_next_source_when_swiss_prot_records_none(self):
        def drop_symbol(raw):
            if raw["db_name"] == "swissprot_fungi":
                raw["qualifiers"]["source_details"]["gene_names"] = []

        gene = _run(_rows(G160, "afum_cluster_ssb002279", drop_symbol), _pairs(G160, "afum_cluster_ssb002279"), tag=G160)
        assert (gene.gene_symbol, gene.gene_symbol_source) == ("afumA", "funbgcs:PROT003686")  # D2: Swiss-Prot first, then FunBGCs, each field from the first source that has it
        assert gene.product == "Squalene hopane cyclase afumA" and gene.product_source == "funsuite:N0b_characterized_gene"
        assert gene.gene_symbol_inferences == ["similar to AA sequence (same species):FunBGCs:PROT003686"]

    def test_funbgcs_names_the_gene_when_no_swiss_prot_hit_qualifies(self):
        rows = [r for r in _rows(G170, "afum_cluster_ssb002279") if r.db_name != "swissprot_fungi"]
        gene = _run(rows, _pairs(G170, "afum_cluster_ssb002279"), tag=G170)
        assert (gene.product, gene.product_source) == ("cytochrome P450 monooxygenase AfumB", "funsuite:N0b_characterized_gene")
        assert (gene.gene_symbol, gene.gene_symbol_source) == ("afumB", "funbgcs:PROT003687")
        assert [r.source for r in gene.characterized_references] == ["funbgcs"]

    def test_an_s2_pair_takes_nothing(self):
        rows = [r for r in _rows(G170, "afum_cluster_ssb002279") if r.db_name != "swissprot_fungi"]
        gene = _run(rows, _pairs(G170, "afum_cluster_ssb002279", label="S2"), tag=G170)
        assert gene.gene_symbol is None and gene.characterized_references == [] and gene.predicted_product_source != "funsuite:N0b_characterized_gene"

    def test_a_pair_whose_funbgcs_source_is_weaker_than_s1_takes_nothing(self):
        rows = [r for r in _rows(G170, "afum_cluster_ssb002279") if r.db_name != "swissprot_fungi"]
        pairs = [p.__class__(**{**p.__dict__, "source_label": "S2"}) for p in _pairs(G170, "afum_cluster_ssb002279")]
        assert _run(rows, pairs, tag=G170).characterized_references == []

    def test_an_informative_input_product_and_the_input_gene_name_win(self):
        gene = _afum(G160, product="putative terpene cyclase", gene_name="hopA")
        assert (gene.product, gene.product_source) == ("putative terpene cyclase", "input_annotation")
        assert gene.gene_name == "hopA"
        # the predicted name and the symbol are recorded beside them, never in their place
        assert (gene.predicted_product, gene.gene_symbol) == ("Squalene hopane cyclase afumA", "afumA")

    def test_an_uninformative_input_product_is_replaced(self):
        gene = _afum(G160, product="hypothetical protein")
        assert (gene.product, gene.product_source) == ("Squalene hopane cyclase afumA", "funsuite:N0b_characterized_gene")

    def test_the_rung_goes_before_enzymes_name_and_before_the_curated_pair_name(self):
        rows = [*_rows(G170, "afum_cluster_ssb002279"), egg_ec("1.14.14.1", G170), hitec_ec("1.14.14.1", gene=G170)]
        gene = _run(rows, _pairs(G170, "afum_cluster_ssb002279"), tag=G170)
        assert gene.predicted_product_source == "funsuite:N0b_characterized_gene"
        assert gene.ec  # the EC consensus still holds: the name is the only thing the rung moves


# ------------------------------------------------------------------------------------------------------ the other real genes


class TestTheOtherCases:
    def test_a_swiss_prot_only_gene_takes_its_symbol_and_name(self):
        tag = "SSB0005223.1_g00030"
        gene = _run(_rows(tag, "bas1_swissprot_only"), tag=tag)
        assert (gene.gene_symbol, gene.gene_symbol_source) == ("BAS1", "swissprot_fungi:G5EHI7")
        assert (gene.product, gene.product_source) == ("Biotrophy-associated secreted protein 1", "funsuite:N0b_characterized_gene")
        assert [r.source for r in gene.characterized_references] == ["swissprot_fungi"]

    def test_an_hrma_cluster_protein_has_no_symbol_and_loses_the_reference_strains_locus_tag(self):
        tag = "SSB000034.1_g00190"
        rows = _rows(tag, "hrma_cluster_protein_no_symbol")
        # two entries at the same identity: the one of the closest taxon relation (R1, the strain of the genome's species' reference) is taken
        assert sorted((r.qualifiers["accession"], r.qualifiers["taxon_relation"]) for r in rows) == [("B0Y8Z0", "R2"), ("Q4WWA0", "R1")]
        gene = _run(rows, tag=tag)
        assert gene.gene_symbol is None and gene.gene_symbol_source is None and gene.gene_symbol_evidence_ids == []
        assert (gene.product, gene.product_source) == ("Subtelomeric hrmA-associated cluster protein", "funsuite:N0b_characterized_gene")
        ref = gene.characterized_references[0]
        assert (ref.accession, ref.product, ref.reference_locus_tags) == ("Q4WWA0", "Subtelomeric hrmA-associated cluster protein AFUA_5G14930", ["AFUA_5G14930"])
        # the card's example: the entry of the other strain, B0Y8Z0
        only = _run([r for r in rows if r.qualifiers["accession"] == "B0Y8Z0"], tag=tag)
        ref = only.characterized_references[0]
        assert ref.product == "Subtelomeric hrmA-associated cluster protein AFUB_079040" and ref.reference_locus_tags == ["AFUB_079040"]
        assert ref.name == "Subtelomeric hrmA-associated cluster protein" and ref.symbol is None and only.product == ref.name

    def test_a_gene_whose_every_hit_is_of_another_family_takes_nothing(self):
        tag = "SSB000654.1_g00270"
        rows = _rows(tag, "pgab_other_family_r4")
        assert {r.qualifiers["taxon_relation"] for r in rows} == {"R4"} and max(r.identity for r in rows) == 1.0
        gene = _run(rows, tag=tag)
        assert gene.gene_symbol is None and gene.characterized_references == [] and gene.predicted_product_source != "funsuite:N0b_characterized_gene"

    def test_a_starship_component_keeps_its_n0_name_and_the_reference_is_recorded_beside_it(self):
        tag = "SSB000395.1_g00130"
        gene = _run(_rows(tag, "starship_myb_with_n0_name"), tag=tag)
        assert (gene.product, gene.product_source) == ("Starship MYB (Myb DNA-binding protein)", "funsuite:N0_starship_component")
        ref = gene.characterized_references[0]
        assert (ref.source, ref.accession, ref.name) == ("swissprot_fungi", "A4D9H4", "Subtelomeric hrmA-associated cluster protein") and ref.reference_locus_tags == ["AFUA_5G14865"]
        assert gene.gene_symbol is None

    @pytest.mark.parametrize(
        "edit, nothing",
        [
            (lambda raw: raw.update(identity="0.94"), "identity below the floor"),
            (lambda raw: raw.update(q_coverage="0.79"), "query coverage below the floor"),
            (lambda raw: raw.update(t_coverage="0.79"), "target coverage below the floor"),
            (lambda raw: raw["qualifiers"].update(taxon_relation="R3"), "a relation that is not the same species"),
            (lambda raw: raw["qualifiers"].pop("taxon_relation"), "a relation that is not assessed"),
        ],
    )
    def test_each_floor_is_a_floor(self, edit, nothing):
        tag = "SSB0005223.1_g00030"
        gene = _run(_rows(tag, "bas1_swissprot_only", edit), tag=tag)
        assert gene.characterized_references == [] and gene.gene_symbol is None, nothing

    @pytest.mark.parametrize("relation", ["R0", "R1", "R2"])
    def test_the_relations_of_the_same_species_count(self, relation):
        tag = "SSB0005223.1_g00030"
        gene = _run(_rows(tag, "bas1_swissprot_only", lambda raw: raw["qualifiers"].update(taxon_relation=relation)), tag=tag)
        assert gene.gene_symbol == "BAS1" and gene.characterized_references[0].taxon_relation == relation

    def test_an_orf_name_is_never_a_symbol(self):
        tag = "SSB0005223.1_g00030"

        def orf(raw):
            raw["qualifiers"]["source_details"]["gene_names"] = ["AFUA_5G14870", "two words"]

        gene = _run(_rows(tag, "bas1_swissprot_only", orf), tag=tag)
        assert gene.gene_symbol is None and gene.characterized_references[0].symbol is None
        assert gene.product == "Biotrophy-associated secreted protein 1"  # the name is still the gene's

    def test_a_name_left_with_nothing_informative_gives_the_next_rung(self):
        tag = "SSB0005223.1_g00030"

        def uncharacterized(raw):
            if raw["db_name"] == "swissprot_fungi":
                raw["qualifiers"]["name"] = "Uncharacterized protein AFUA_5G14870"

        gene = _run(_rows(tag, "bas1_swissprot_only", uncharacterized), tag=tag)
        assert gene.predicted_product_source != "funsuite:N0b_characterized_gene"
        ref = gene.characterized_references[0]
        assert ref.product == "Uncharacterized protein AFUA_5G14870" and ref.name is None and ref.reference_locus_tags == ["AFUA_5G14870"]
        assert gene.gene_symbol == "BAS1"  # the symbol is the gene's identity, whatever its product

    def test_the_locus_tag_removal_changes_nothing_else(self):
        nr = pn.load_rules().name_rules
        assert cg.strip_reference_locus_tags("Subtelomeric hrmA-associated cluster protein AFUB_079040", nr) == ("Subtelomeric hrmA-associated cluster protein", ["AFUB_079040"])
        assert cg.strip_reference_locus_tags("Serine/threonine protein kinase (AFUB_078980)", nr) == ("Serine/threonine protein kinase", ["AFUB_078980"])
        assert cg.strip_reference_locus_tags("Probable endopolygalacturonase B", nr) == ("Probable endopolygalacturonase B", [])
        assert cg.strip_reference_locus_tags("Squalene hopane cyclase afumA", nr) == ("Squalene hopane cyclase afumA", [])
        assert cg.strip_reference_locus_tags("Cytochrome  P450\tmonooxygenase  AN6793", nr) == ("Cytochrome P450 monooxygenase", ["AN6793"])


# ------------------------------------------------------------------------------------------------------ a name moves nothing but names


class TestNothingReadsTheSymbolOrTheName:
    def test_no_role_class_level_flag_conflict_or_ec_changes_with_the_text_of_the_name_or_the_symbol(self):
        def reword(raw):
            if raw["db_name"] == "swissprot_fungi":
                # T826 (P20 step 4a, the user's decision of 2026-11-20): a characterized reference named as a transcription factor gives regulation to a gene with no role vote, so
                # the one thing about a reference's name that a role reads is whether it names a transcription factor; the reworded name keeps saying so and nothing else of the gene may move
                raw["qualifiers"]["name"] = "Zzz quite another transcription factor name"
                raw["qualifiers"]["source_details"]["gene_names"] = ["zzzA"]

        rows = _rows(G190, "afum_cluster_ssb002279")
        base = _run(rows, _pairs(G190, "afum_cluster_ssb002279"), tag=G190)
        changed = _run(_rows(G190, "afum_cluster_ssb002279", reword), _pairs(G190, "afum_cluster_ssb002279"), tag=G190)
        names = {"product", "product_source", "predicted_product", "predicted_product_source", "predicted_product_inferences", "characterized_references", "gene_symbol", "gene_symbol_source", "gene_symbol_inferences", "summary"}
        assert (base.gene_symbol, changed.gene_symbol) == ("afumD", "zzzA")
        assert {k: v for k, v in base.model_dump().items() if k not in names} == {k: v for k, v in changed.model_dump().items() if k not in names}

    def test_the_characterized_rung_adds_no_condition_to_role_level_or_class(self):
        # the same rows, with the rung left out of the ladder: only the names differ
        original = pn._RUNG_FUNCTIONS
        try:
            pn._RUNG_FUNCTIONS = tuple(item for item in original if item[0] != pn.N0B)
            without = _afum(G180)
        finally:
            pn._RUNG_FUNCTIONS = original
        with_rung = _afum(G180)
        assert with_rung.product_source == "funsuite:N0b_characterized_gene" and without.product_source != "funsuite:N0b_characterized_gene"
        names = {"product", "product_source", "predicted_product", "predicted_product_source", "predicted_product_evidence_ids", "predicted_product_inferences", "predicted_product_rule_version", "summary"}
        assert {k: v for k, v in with_rung.model_dump().items() if k not in names} == {k: v for k, v in without.model_dump().items() if k not in names}

    def test_the_run_summary_counts_the_genes_and_the_symbols(self):
        tags = [G160, G170, "SSB0005223.1_g00030"]
        rows = [*_rows(G160, "afum_cluster_ssb002279"), *_rows(G170, "afum_cluster_ssb002279"), *_rows(tags[2], "bas1_swissprot_only")]
        by_key: dict[str, list] = {}
        for row in rows:
            by_key.setdefault(str(row.seq_key), []).append(row)
        result = reconcile([GeneInput(t, None, (BGC,), key(t), None, None, None, None) for t in tags], [BgcContext(BGC, tuple(tags), None)], by_key, {}, DONE, bgc_searchers={"antismash_harvest", "context_ingest"}, nomenclature=NOM)
        summary = result.summary["product_names"]
        assert (summary["genes_with_characterized_reference"], summary["genes_with_gene_symbol"]) == (3, 3)
        assert summary["gene_symbol_by_source"] == {"swissprot_fungi": 3}
        assert summary["predicted_product_by_rung"]["N0b_characterized_gene"] == 3


# ------------------------------------------------------------------------------------------------------ the contract and the exports


class TestTheContract:
    def test_a_report_written_before_the_card_loads_unchanged(self):
        gene = _afum(G160)
        old = {k: v for k, v in gene.model_dump(mode="json").items() if not k.startswith("gene_symbol") and k != "characterized_references"}
        loaded = m.GeneAnnotation.model_validate(old)
        assert (loaded.gene_symbol, loaded.gene_symbol_source, loaded.gene_symbol_evidence_ids, loaded.characterized_references) == (None, None, [], [])

    def test_the_symbol_the_source_and_the_references_come_together(self):
        gene = _afum(G160).model_dump(mode="json")
        for edit in (
            {"gene_symbol": None},  # a source with no symbol
            {"gene_symbol_source": None},
            {"gene_symbol_source": "uniprot:B0Y565"},  # not one of the two sources
            {"gene_symbol_source": "swissprot_fungi:NOPE"},  # not one of the gene's references
            {"gene_symbol": " "},
            {"gene_symbol_inferences": ["not an inference"]},
            {"characterized_references": []},
        ):
            with pytest.raises(ValueError):
                m.GeneAnnotation.model_validate({**gene, **edit})
        m.GeneAnnotation.model_validate(gene)


def _feature(locus: str, **qualifiers: list[str]):
    from Bio.SeqFeature import FeatureLocation, SeqFeature

    return SeqFeature(FeatureLocation(0, 30, strand=1), type="CDS", qualifiers={"locus_tag": [locus], **qualifiers})


class TestTheExports:
    def test_the_genbank_cds_gets_the_symbol_the_inference_and_a_note_where_the_input_gave_no_gene_name(self):
        gene = _afum(G160)
        feature = _feature(G160)
        add_gene_annotation_qualifiers(feature, gene)
        q = feature.qualifiers
        assert q["gene"] == ["afumA"] and q["product"] == ["Squalene hopane cyclase afumA"]
        assert q["inference"] == ["similar to AA sequence (same species):UniProtKB:B0Y565"]
        notes = q["note"]
        assert any(n.startswith("product name: FunSuite N0b_characterized_gene (7)") for n in notes)
        assert "gene symbol: FunSuite took it from Swiss-Prot Fungi 2026_03: entry B0Y565 (AFUMA_ASPFC), identity 98.8 %, coverage 93.8 % / 90.5 %, taxon relation R2" in notes

    def test_the_inputs_own_gene_name_is_never_replaced(self):
        gene = _afum(G160, gene_name="hopA")
        feature = _feature(G160, gene=["hopA"])
        add_gene_annotation_qualifiers(feature, gene)
        assert feature.qualifiers["gene"] == ["hopA"] and not any(n.startswith(m.GENE_SYMBOL_NOTE_PREFIX) for n in feature.qualifiers["note"])
        assert m.gene_symbol_export_facts(gene) == {} and m.gene_name_and_source(gene) == ("hopA", "input_annotation")
        # a CDS the input gave a /gene keeps it even if the summary has none recorded
        feature = _feature(G160, gene=["old"])
        add_gene_annotation_qualifiers(feature, _afum(G160))
        assert feature.qualifiers["gene"] == ["old"]

    def test_the_gene_feature_of_the_locus_takes_the_symbol_too(self):
        from Bio.SeqFeature import FeatureLocation, SeqFeature

        gene_feature = SeqFeature(FeatureLocation(0, 30, strand=1), type="gene", qualifiers={"locus_tag": [G160]})
        cds = _feature(G160)
        annotate_cds_features([gene_feature, cds], {G160: _afum(G160)})
        assert gene_feature.qualifiers["gene"] == ["afumA"] and cds.qualifiers["gene"] == ["afumA"]
        named = SeqFeature(FeatureLocation(0, 30, strand=1), type="gene", qualifiers={"locus_tag": [G160], "gene": ["x"]})
        annotate_cds_features([named, _feature(G160)], {G160: _afum(G160)})
        assert named.qualifiers["gene"] == ["x"]

    def test_the_gff3_attributes_the_gene_table_and_the_final_table(self):
        gene = _afum(G160)
        assert m.gene_symbol_export_facts(gene) == {"gene": "afumA", "gene_source": "swissprot_fungi:B0Y565"}
        assert m.GENE_SYMBOL_EXPORT_FIELDS == ("gene", "gene_source")
        feature = AnnotationFeature.of("S", "BGC_001", gene)
        assert (feature.gene_name, feature.gene_name_source) == ("afumA", "swissprot_fungi:B0Y565")
        plain = AnnotationFeature.of("S", "BGC_001", _run(_rows("SSB000654.1_g00270", "pgab_other_family_r4"), tag="SSB000654.1_g00270"))
        assert (plain.gene_name, plain.gene_name_source) == (None, None) and plain.cells()[4:6] == ("", "")
        data = {"sample_id": "S", "bgcs": [{"consolidated_id": "BGC_001", "genes": [{"locus_tag": G160, "annotation": gene.model_dump(mode="json")}, {"locus_tag": "X_1", "gene_name": "inp", "annotation": None}]}]}
        rows = gene_rows(data)
        assert (rows[0]["gene_name"], rows[0]["gene_name_source"]) == ("afumA", "swissprot_fungi:B0Y565")
        assert (rows[1]["gene_name"], rows[1]["gene_name_source"]) == ("inp", "input_annotation")


# ------------------------------------------------------------------------------------------------------ mutants of the module


def _mutant(monkeypatch, old: str, new: str) -> ModuleType:
    source = Path(cg.__file__).read_text(encoding="utf-8")
    assert source.count(old) == 1, f"the mutant's text is not in characterized_gene.py once: {old!r}"
    name = "funsuite_bgc_np.bgc_annotate._characterized_gene_mutant"
    module = ModuleType(name)
    module.__package__ = "funsuite_bgc_np.bgc_annotate"
    module.__file__ = cg.__file__
    monkeypatch.setitem(sys.modules, name, module)
    exec(compile(source.replace(old, new), cg.__file__, "exec"), module.__dict__)
    return module


def _characterize(module: ModuleType, rows: list, pairs: list[so.SyntenicGene] = ()):
    res = rc.load_resources()
    call = type("Call", (), {"rows": [rc.Row.of(r) for r in rows]})()
    return module.characterize(call, res, {"characterized_min_identity": 0.95, "characterized_min_coverage": 0.8, "characterized_relations": ["R0", "R1", "R2"]}, pairs)


def _case(edit: Any):
    tag = "SSB0005223.1_g00030"
    return _rows(tag, "bas1_swissprot_only", edit)


_FLOORS = "    return identity >= identity_floor and q_coverage >= coverage_floor and t_coverage >= coverage_floor"


@pytest.mark.parametrize(
    ("old", "new", "edit"),
    [
        (_FLOORS, "    return q_coverage >= coverage_floor and t_coverage >= coverage_floor", lambda raw: raw.update(identity="0.9")),
        (_FLOORS, "    return identity >= identity_floor and t_coverage >= coverage_floor", lambda raw: raw.update(q_coverage="0.7")),
        (_FLOORS, "    return identity >= identity_floor and q_coverage >= coverage_floor", lambda raw: raw.update(t_coverage="0.7")),
        ("relation not in allowed", "relation is None", lambda raw: raw["qualifiers"].update(taxon_relation="R4")),
        ("relation not in allowed", "False", lambda raw: raw["qualifiers"].pop("taxon_relation")),
    ],
    ids=["identity", "query_coverage", "target_coverage", "relation_r4", "relation_not_assessed"],
)
def test_a_mutant_of_a_floor_is_caught(monkeypatch, old, new, edit):
    assert _characterize(cg, _case(edit)).references == ()
    mutant = _mutant(monkeypatch, old, new)
    assert len(_characterize(mutant, _case(edit)).references) == 1


def test_a_mutant_of_the_orf_name_rule_gives_an_orf_name_as_the_symbol(monkeypatch):
    def orf(raw):
        raw["qualifiers"]["source_details"]["gene_names"] = ["AFUA_5G14870"]

    assert _characterize(cg, _case(orf)).symbol is None
    mutant = _mutant(monkeypatch, "    return bool(core) and any(pattern.fullmatch(core) for _, pattern in name_rules.identifier_patterns)", "    return False")
    assert _characterize(mutant, _case(orf)).symbol is not None


def test_a_mutant_of_the_source_order_is_caught(monkeypatch):
    rows = _rows(G160, "afum_cluster_ssb002279")
    pairs = _pairs(G160, "afum_cluster_ssb002279")
    assert [r.source for r in _characterize(cg, rows, pairs).references] == ["swissprot_fungi", "funbgcs"]
    assert _characterize(cg, rows, pairs).product.name == "Squalene hopane cyclase afumA"
    mutant = _mutant(
        monkeypatch,
        "            _swissprot_reference(rows, values, name_rules, table),\n            _funbgcs_reference(rows, syntenic, values, name_rules, table),",
        "            _funbgcs_reference(rows, syntenic, values, name_rules, table),\n            _swissprot_reference(rows, values, name_rules, table),",
    )
    assert _characterize(mutant, rows, pairs).product.name == "oxidosqualene cyclase AfumA"


def test_a_mutant_of_the_pair_label_is_caught(monkeypatch):
    rows = [r for r in _rows(G160, "afum_cluster_ssb002279") if r.db_name != "swissprot_fungi"]
    s2 = _pairs(G160, "afum_cluster_ssb002279", label="S2")
    assert _characterize(cg, rows, s2).references == ()
    mutant = _mutant(monkeypatch, "pair.label != PAIR_LABEL or (pair.source_label is not None and pair.source_label != PAIR_LABEL)", "False")
    assert len(_characterize(mutant, rows, s2).references) == 1


def test_a_mutant_of_the_locus_tag_removal_is_caught(monkeypatch):
    tag = "SSB000034.1_g00190"
    rows = _rows(tag, "hrma_cluster_protein_no_symbol")
    assert _characterize(cg, rows).product.name == "Subtelomeric hrmA-associated cluster protein"
    mutant = _mutant(monkeypatch, "        if _identifier_like(token, name_rules):\n            removed.append", "        if False:\n            removed.append")
    assert _characterize(mutant, rows).product.name == "Subtelomeric hrmA-associated cluster protein AFUA_5G14930"


def test_a_mutant_of_the_informative_name_check_is_caught(monkeypatch):
    def uncharacterized(raw):
        if raw["db_name"] == "swissprot_fungi":
            raw["qualifiers"]["name"] = "Uncharacterized protein AFUA_5G14870"

    rows = _case(uncharacterized)
    assert _characterize(cg, rows).product is None
    mutant = _mutant(monkeypatch, "    if not text or not table.judge(text).informative:", "    if not text:")
    assert _characterize(mutant, rows).product is not None
