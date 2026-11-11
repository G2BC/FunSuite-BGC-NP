"""T605 (board decision 68): the syntenic orthologue relation of a reliable curated cluster match.

Tiny SYNTHETIC records (no installation, no tool, no network; each test far under a second): the pairs of an S1 or S2 record are read from the BGC-level rows, stamped on the
``ref_hit`` rows that are those pairs, and read by policy P18's rung ``N1b_syntenic_curated_name`` and by P1's ``syntenic_ortholog`` role vote. The preconditions are pinned one by
one (S1 and S2 only, the paired gene only, an informative input product wins, ENZYME's name wins where the EC consensus holds, a name needs the curated source's own name, a role needs
evidence and never beats a class), and each is attacked by a mutant of the code.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import copy

import pytest
from test_annotation_reconcile import ALL_DONE, BGC, done, key
from test_curated_match_facts import _record
from test_ec_consensus import NOM, egg_ec, hitec_ec
from test_ec_consensus import ev as ev_ec

import curated_match_testkit as kit
from funsuite_bgc_np.bgc_annotate import curated_match as cm
from funsuite_bgc_np.bgc_annotate import product_names
from funsuite_bgc_np.bgc_annotate import reconcile as rc
from funsuite_bgc_np.bgc_annotate import syntenic_ortholog as so
from funsuite_bgc_np.bgc_annotate.reconcile import BgcContext, GeneInput, reconcile
from funsuite_bgc_np.defaults import TOOL_DEFAULTS

DONE = [*ALL_DONE, done("curated_match"), done("cupp"), done("ec_predictor_hitec")]
FLOOR = TOOL_DEFAULTS["bgc_annotate"]["syntenic_min_pair_identity"]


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


# ------------------------------------------------------------------------------------------------------ the pairs of a record


def _rows(record, pairs):
    """The BGC-level rows of one BGC: the curated record's row and the two entry rows its pairs come from."""
    listing = cm.listing_of([record], cm.MatchRule.from_defaults())
    return [cm.row_of(record, listing, evidence_class="funsuite_heuristic"), kit.mibig_row("BGC9000001", pairs, 6), kit.funbgcs_row("FBGC90001", pairs, 6)]


class TestThePairsOfARecord:
    def setup_method(self) -> None:
        self.pairs = kit.all_pairs(6)
        self.record = _record(self.pairs, with_funbgcs=True)
        self.rows = _rows(self.record, self.pairs)

    def test_every_pair_of_both_sources_of_an_s1_record_is_a_syntenic_gene(self) -> None:
        found = so.syntenic_genes(self.rows, "BGC_001", min_identity=FLOOR)
        assert self.record.label == "S1"
        assert sorted((p.source, p.locus_tag) for p in found) == sorted([("mibig", f"G{i}") for i in range(1, 7)] + [("funbgcs", f"G{i}") for i in range(1, 7)])
        first = next(p for p in found if p.source == "mibig" and p.locus_tag == "G1")
        assert (first.label, first.reference, first.accession, first.identity) == ("S1", "BGC9000001:P1", "BGC9000001", 0.99)
        # what the curated source says of the reference gene rides with the pair
        assert first.product == "nonribosomal peptide synthetase" and first.symbol == "tstA" and first.functions == ("Scaffold biosynthesis",)
        assert [e["method"] for e in first.evidence] == ["Knock-out", "Activity assay"]

    def test_a_gene_the_matching_left_unpaired_is_no_syntenic_gene(self) -> None:
        pairs = kit.all_pairs(6, skip=(2,))
        record = _record(pairs, with_funbgcs=True)
        found = so.syntenic_genes(_rows(record, pairs), "BGC_001", min_identity=FLOOR)
        assert "G2" not in {p.locus_tag for p in found} and record.label in ("S1", "S2")

    def test_a_pair_under_the_identity_floor_is_left_out(self) -> None:
        assert so.syntenic_genes(self.rows, "BGC_001", min_identity=0.995) == []

    def test_only_s1_and_s2_records_count(self) -> None:
        for label, name in (("S3", "related_partial"), ("S4", "weak")):
            weaker = self.record.model_copy(update={"label": label, "label_name": name, "facts": None, "compounds": []})
            assert so.syntenic_genes([cm.row_of(weaker, cm.listing_of([weaker], cm.MatchRule.from_defaults()), evidence_class="funsuite_heuristic"), *self.rows[1:]], "BGC_001", min_identity=FLOOR) == []

    def test_a_source_record_that_is_itself_weaker_adds_no_pair(self) -> None:
        sources = [sr.model_copy(update={"label": "S3"}) if sr.source == "funbgcs" else sr for sr in self.record.source_records]
        record = self.record.model_copy(update={"source_records": sources})
        found = so.syntenic_genes(_rows(record, self.pairs), "BGC_001", min_identity=FLOOR)
        assert {p.source for p in found} == {"mibig"}

    def test_a_part_of_a_supercluster_entry_adds_only_the_pairs_of_its_own_part(self) -> None:
        # T750: the FunBGCs row holds all the entry's pairs; the source record of a part names the BGC's genes of that part, and only those are the record's syntenic genes
        sources = [sr.model_copy(update={"query_genes_paired": ["G1", "G2", "G3"]}) if sr.source == "funbgcs" else sr for sr in self.record.source_records]
        record = self.record.model_copy(update={"source_records": sources})
        found = so.syntenic_genes(_rows(record, self.pairs), "BGC_001", min_identity=FLOOR)
        assert sorted(p.locus_tag for p in found if p.source == "funbgcs") == ["G1", "G2", "G3"]
        assert sorted(p.locus_tag for p in found if p.source == "mibig") == [f"G{i}" for i in range(1, 7)]

    def test_an_entry_that_does_not_decide_adds_no_pair(self) -> None:
        sources = [sr.model_copy(update={"decides": False, "entry_status": "retired", "not_deciding_reason": "retired"}) if sr.source == "mibig" else sr for sr in self.record.source_records]
        record = self.record.model_copy(update={"source_records": sources})
        assert {p.source for p in so.syntenic_genes(_rows(record, self.pairs), "BGC_001", min_identity=FLOOR)} == {"funbgcs"}


# ------------------------------------------------------------------------------------------------------ the stamp


def _ref_row(database: str, reference_id: str, accession: str | None, gene: str = "G1", **extra: Any) -> SimpleNamespace:
    q = {"database": database, "reference_id": reference_id, "taxon_relation": "R0", "non_independent": True, **extra}
    if accession:
        q["mibig_accession"] = accession
    return SimpleNamespace(feature_type="ref_hit", seq_key=key(gene), qualifiers=q)


class TestTheStamp:
    def setup_method(self) -> None:
        pairs = kit.all_pairs(6)
        self.genes = so.syntenic_genes(_rows(_record(pairs, with_funbgcs=True), pairs), "BGC_001", min_identity=FLOOR)
        self.by_key: dict[str, list[so.SyntenicGene]] = {}
        for pair in self.genes:
            self.by_key.setdefault(key(pair.locus_tag), []).append(pair)

    def test_the_ref_hit_that_is_a_pair_carries_the_match_the_label_the_identity_and_the_relation(self) -> None:
        mibig = _ref_row("MIBiG", "BGC9000001:P1", "BGC9000001")
        funbgcs = _ref_row("FunBGCs", "PROT9000101", None)
        assert so.stamp_rows([mibig, funbgcs], self.by_key) == 2
        stamp = mibig.qualifiers[so.QUALIFIER]
        assert stamp["label"] == "S1" and stamp["record_id"] == self.genes[0].record_id and stamp["identity"] == 0.99 and stamp["locus_tags"] == ["G1"]
        assert stamp["method"] == "funsuite-heuristic:syntenic-ortholog" and (stamp["taxon_relation"], stamp["non_independent"]) == ("R0", True)
        assert funbgcs.qualifiers[so.QUALIFIER]["source"] == "funbgcs"

    def test_a_row_that_is_no_pair_is_left_alone(self) -> None:
        other_protein = _ref_row("MIBiG", "BGC9000001:P9", "BGC9000001")
        other_entry = _ref_row("MIBiG", "BGC9000002:P1", "BGC9000002")
        other_gene = _ref_row("MIBiG", "BGC9000001:P1", "BGC9000001", gene="G9")
        swissprot = _ref_row("Swiss-Prot Fungi", "P12345", None)
        assert so.stamp_rows([other_protein, other_entry, other_gene, swissprot], self.by_key) == 0
        assert not any(so.QUALIFIER in row.qualifiers for row in (other_protein, other_entry, other_gene, swissprot))


# ------------------------------------------------------------------------------------------------------ the rung N1b and the role vote


def _pair(**kw: Any) -> so.SyntenicGene:
    fields: dict[str, Any] = dict(
        locus_tag="G1", bgc_id=BGC, record_id="BGC9000001+FBGC90001", label="S1", label_name="same_cluster", source="funbgcs", accession="FBGC90001", reference="PROT9000101",
        identity=0.99, abs_tau=1.0, symbol="tstA", product="thioredoxin reductase TstA", functions=(), evidence=(),
    )
    fields.update(kw)
    return so.SyntenicGene(**fields)


def _ref_hit(pair: so.SyntenicGene, gene: str = "G1", level: str = "E3", identity: float = 0.99):
    if pair.source == "funbgcs":
        q: dict[str, Any] = {"database": "FunBGCs", "reference_id": pair.reference, "accession": pair.reference}
        database = "funbgcs"
    else:
        q = {"database": "MIBiG", "reference_id": pair.reference, "mibig_accession": pair.accession, "experimental": True, "mibig_category": []}
        database = "mibig"
    return ev_ec("reference_homology", "ref_hit", f"{database}:{pair.reference}", gene, level_hint=level, identity=identity, q_coverage=0.99, t_coverage=0.99, db_name=database, db_version="1", qualifiers=q)


def _run(rows, pairs, *, product: str | None = None, genes: tuple[str, ...] = ("G1",)):
    by_key: dict[str, list] = {}
    for row in rows:
        by_key.setdefault(str(row.seq_key), []).append(row)
    original = rc.syntenic_genes
    rc.syntenic_genes = lambda _rows, bgc_id, *, min_identity: [p for p in pairs if p.identity is not None and p.identity >= min_identity]
    try:
        return reconcile(
            [GeneInput(tag, None, (BGC,), key(tag), None, None, product, None) for tag in genes],
            [BgcContext(BGC, genes, None)],
            by_key,
            {},
            DONE,
            bgc_searchers={"antismash_harvest", "context_ingest"},
            nomenclature=NOM,
        )
    finally:
        rc.syntenic_genes = original


def _gene(result, tag: str = "G1"):
    return next(g for g in result.genes if g.locus_tag == tag)


class TestTheRungN1b:
    def test_a_paired_gene_takes_the_curated_name_cleaned_and_cites_its_ref_hit(self) -> None:
        pair = _pair()
        row = _ref_hit(pair)
        gene = _gene(_run([row], [pair]))
        assert (gene.predicted_product, gene.predicted_product_source) == ("thioredoxin reductase", "funsuite:N1b_syntenic_curated_name")
        assert gene.product == "thioredoxin reductase" and gene.product_source == "funsuite:N1b_syntenic_curated_name"
        assert gene.predicted_product_evidence_ids == [row.evidence_id] and gene.predicted_product_rule_version == "6"

    def test_a_gene_with_no_pair_is_not_named_by_the_rung(self) -> None:
        gene = _gene(_run([_ref_hit(_pair())], []))
        assert gene.predicted_product_source != "funsuite:N1b_syntenic_curated_name"

    def test_a_pair_under_the_floor_or_without_a_curated_name_names_nothing(self) -> None:
        for pair in (_pair(identity=FLOOR - 0.01), _pair(product=None)):
            assert _gene(_run([_ref_hit(pair)], [pair])).predicted_product_source != "funsuite:N1b_syntenic_curated_name", pair

    def test_an_informative_input_product_wins_and_the_name_stays_beside_it(self) -> None:
        pair = _pair()
        gene = _gene(_run([_ref_hit(pair)], [pair], product="putative thioredoxin reductase"))
        assert (gene.product, gene.product_source) == ("putative thioredoxin reductase", "input_annotation")
        assert gene.predicted_product_source == "funsuite:N1b_syntenic_curated_name"

    def test_enzymes_name_wins_where_the_ec_consensus_holds(self) -> None:
        pair = _pair()
        rows = [_ref_hit(pair), egg_ec("3.2.1.15"), hitec_ec("3.2.1.15")]
        gene = _gene(_run(rows, [pair]))
        assert gene.predicted_product_source == "funsuite:N1_enzyme_name" and gene.predicted_product == "endo-polygalacturonase"

    def test_a_name_with_function_evidence_goes_before_one_without(self) -> None:
        plain = _pair(product="hypothetical kinase TstB", symbol="tstB", identity=1.0)
        evidenced = _pair(source="mibig", accession="BGC9000001", reference="BGC9000001:P1", product="aminotransferase", symbol="tstA", evidence=({"method": "Knock-out", "references": []},), identity=0.9)
        gene = _gene(_run([_ref_hit(plain), _ref_hit(evidenced)], [plain, evidenced]))
        assert gene.predicted_product == "aminotransferase"

    def test_the_rung_sits_between_n1_and_n2_in_the_policy_and_the_code(self) -> None:
        assert product_names.RUNGS[:5] == ("N0_starship_component", "N0b_characterized_gene", "N1_enzyme_name", "N1b_syntenic_curated_name", "N2_core_architecture_name")  # N0 (T628) is the top rung, N0b (T782) the next
        p18 = rc.load_resources().policy("P18")
        assert [r["id"] for r in p18["rungs"]][:3] == list(product_names.RUNGS[:3]) and p18["rule_version"] == 6


class TestTheRoleVote:
    def _mibig_pair(self, **kw: Any) -> so.SyntenicGene:
        fields: dict[str, Any] = dict(
            source="mibig", accession="BGC9000001", reference="BGC9000001:P1", product="O-methyltransferase", symbol="tstO", functions=("Tailoring",),
            evidence=({"method": "Knock-out", "details": None, "references": ["pubmed:1"]},),
        )
        fields.update(kw)
        return _pair(**fields)

    def test_the_curated_function_with_evidence_gives_the_role_at_the_level_of_the_pairs_row_and_cites_it(self) -> None:
        pair = self._mibig_pair()
        row = _ref_hit(pair)
        gene = _gene(_run([row], [pair]))
        assert (gene.role, gene.level) == ("tailoring", "E3")
        assert row.evidence_id in gene.evidence_ids and "syntenic ortholog P1 of BGC9000001" in gene.summary and "Knock-out" in gene.summary

    def test_without_the_vote_the_same_gene_has_no_role(self) -> None:
        pair = self._mibig_pair()
        assert _gene(_run([_ref_hit(pair)], [])).role == "unknown_conserved"

    def test_a_function_with_no_evidence_or_below_the_floor_or_with_no_role_gives_nothing(self) -> None:
        for pair in (self._mibig_pair(evidence=()), self._mibig_pair(identity=FLOOR - 0.01), self._mibig_pair(functions=("Other",)), self._mibig_pair(functions=())):
            assert _gene(_run([_ref_hit(pair)], [pair])).role == "unknown_conserved", pair

    def test_a_funbgcs_pair_gives_no_role(self) -> None:
        pair = _pair(functions=("Tailoring",), evidence=({"method": "Knock-out"},))
        assert _gene(_run([_ref_hit(pair)], [pair])).role == "unknown_conserved"

    def test_the_vote_is_held_to_e3_even_for_a_confirmed_e1_row(self) -> None:
        pair = self._mibig_pair()
        row = rc.Row.of(_ref_hit(pair, level="E1"))
        gate = SimpleNamespace(role="transport", withholds=False)
        vote, _notes = rc._syntenic_role_vote([pair], [row], {row.evidence_id: "E1"}, [], [row], gate, [], rc.load_resources(), rc.thresholds())
        assert vote is not None and (vote.kind, vote.role, vote.level) == ("syntenic", "tailoring", "E3")

    def test_a_class_with_another_role_decides_and_the_difference_is_a_p1_conflict(self) -> None:
        from test_product_name_rungs import pfam  # a P450 domain: the class gives tailoring

        pair = self._mibig_pair(functions=("Scaffold biosynthesis",))
        rows = [_ref_hit(pair), pfam("PF00067")]
        gene = _gene(_run(rows, [pair]))
        assert gene.role == "tailoring"
        assert any(c.policy == "P1" and "syntenic ortholog" in c.note for c in gene.conflicts)

    def test_a_regulation_role_needs_a_transcription_factor_call(self) -> None:
        pair = self._mibig_pair(functions=("Regulation",))
        gene = _gene(_run([_ref_hit(pair)], [pair]))
        assert gene.role != "regulation"

    def test_it_does_not_void_a_core_call(self) -> None:
        pair = self._mibig_pair(functions=("Tailoring",))
        core = ev_ec("context_ingest", "miner_core_call", "antismash:t1pks", "G1", qualifiers={"detector": "antiSMASH", "heuristic": False}, level_hint="E3")
        gene = _gene(_run([_ref_hit(pair), core], [pair]))
        assert not any("P10" == c.policy for c in gene.conflicts)

    def test_the_levels_other_than_the_role_do_not_move(self) -> None:
        pair = self._mibig_pair()
        with_vote = _gene(_run([_ref_hit(pair)], [pair]))
        without = _gene(_run([_ref_hit(pair)], []))
        assert (with_vote.level, with_vote.protein_class, with_vote.ec, with_vote.flags) == (without.level, without.protein_class, without.ec, without.flags)


# ------------------------------------------------------------------------------------------------------ mutants


class TestMutants:
    """Each precondition of the relation is attacked in the code and one named test must fail: a test suite that survives the mutant does not pin the precondition."""

    @staticmethod
    def _expect_failure(monkeypatch: pytest.MonkeyPatch, target: Any, name: str, value: Any, test) -> None:
        monkeypatch.setattr(target, name, value)
        with pytest.raises(AssertionError):
            test()

    def test_the_labels_s1_and_s2_only(self, monkeypatch: pytest.MonkeyPatch) -> None:
        pairs = kit.all_pairs(6)
        record = _record(pairs, with_funbgcs=True).model_copy(update={"label": "S3", "label_name": "related_partial"})
        rows = _rows(record, pairs)
        monkeypatch.setattr(so, "LABELS", ("S1", "S2", "S3"))
        with pytest.raises(AssertionError):
            assert so.syntenic_genes(rows, "BGC_001", min_identity=FLOOR) == []

    def test_the_input_product_wins_mutant(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from funsuite_bgc_np.bgc_annotate import naming

        original = naming.decide_product

        def predicted_first(**kw):
            kw["input_product"] = None
            return original(**kw)

        monkeypatch.setattr(naming, "decide_product", predicted_first)
        pair = _pair()
        with pytest.raises(AssertionError):
            gene = _gene(_run([_ref_hit(pair)], [pair], product="putative thioredoxin reductase"))
            assert (gene.product, gene.product_source) == ("putative thioredoxin reductase", "input_annotation")

    def test_the_enzyme_name_wins_mutant(self, monkeypatch: pytest.MonkeyPatch) -> None:
        reordered = (*product_names._RUNG_FUNCTIONS[:2], product_names._RUNG_FUNCTIONS[3], product_names._RUNG_FUNCTIONS[2], *product_names._RUNG_FUNCTIONS[4:])  # N1b ahead of N1 (N0 and N0b stay on top)
        monkeypatch.setattr(product_names, "_RUNG_FUNCTIONS", reordered)
        pair = _pair()
        with pytest.raises(AssertionError):
            gene = _gene(_run([_ref_hit(pair), egg_ec("3.2.1.15"), hitec_ec("3.2.1.15")], [pair]))
            assert gene.predicted_product_source == "funsuite:N1_enzyme_name"

    def test_the_unpaired_gene_mutant_names_every_gene_from_the_first_pair(self, monkeypatch: pytest.MonkeyPatch) -> None:
        pair = _pair()
        original = product_names._syntenic_name

        def any_gene(ctx):
            ctx.syntenic = [pair]
            return original(ctx)

        monkeypatch.setattr(product_names, "_RUNG_FUNCTIONS", tuple((n, any_gene if n == product_names.N1B else f) for n, f in product_names._RUNG_FUNCTIONS))
        with pytest.raises(AssertionError):
            gene = _gene(_run([_ref_hit(pair, gene="G2")], [], genes=("G2",)), "G2")
            assert gene.predicted_product_source != "funsuite:N1b_syntenic_curated_name"

    def test_the_evidence_requirement_is_a_switch_of_the_policy_and_is_on(self) -> None:
        pair = TestTheRoleVote()._mibig_pair(evidence=())
        row = rc.Row.of(_ref_hit(pair))
        real = rc.load_resources()
        gate = SimpleNamespace(role="transport", withholds=False)

        def vote(requires: bool):
            p1 = copy.deepcopy(dict(real.policy("P1")))
            p1["syntenic_ortholog"]["requires_function_evidence"] = requires
            res = SimpleNamespace(policy=lambda name: p1 if name == "P1" else real.policy(name))
            return rc._syntenic_role_vote([pair], [row], {row.evidence_id: "E3"}, [], [], gate, [], res, rc.thresholds())[0]

        assert vote(True) is None  # the policy as shipped
        assert vote(False) is not None  # the mutant: without the requirement a function with no evidence would give the role
        assert real.policy("P1")["syntenic_ortholog"]["requires_function_evidence"] is True
