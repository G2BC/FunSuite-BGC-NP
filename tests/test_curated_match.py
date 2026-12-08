"""BGC Annotate: the curated-match decision S1 to S4 across MIBiG and FunBGCs (T600, curated pack of 2026-10-30, board decisions 56 and 68; ``docs/bgc_annotate.md`` §31).

Four layers, all on tiny SYNTHETIC records (``tests/curated_match_testkit.py``, no installation, no tool, each test far under a second): the gene-role rules (their own examples and
counter-examples, and the order MIBiG's categories, the biosynthesis section and the names decide in); the label rule at every boundary (an exact table at, and just under, each number,
and a mutant of every comparison of the rule that the table must catch); one entry judged for each thing a label is made of (a missing transporter, a missing tailoring gene, an
unknown-role gene, a missing backbone gene, a gene no search could match, the order of the pairs, the taxon, a retired entry); and the consolidation of a locus (one record with both
sources, the better label, the merged compounds, the superclusters).
"""

from __future__ import annotations

import inspect
import re
import textwrap
from typing import Any

import pytest

import curated_match_testkit as kit
from funsuite_bgc_np.bgc_annotate import curated_match as cm
from funsuite_bgc_np.consolidation.models import CURATED_MATCH_LABEL_NAMES, CuratedMatchRecord, CuratedMatchSourceRecord
from funsuite_bgc_np.defaults import TOOL_DEFAULTS

RULE = cm.MatchRule.from_defaults()
ROLES = cm.RoleRules.load()


# ---------------------------------------------------------------------------------------------------------------------
# The rule's numbers
# ---------------------------------------------------------------------------------------------------------------------


class TestTheRuleTable:
    def test_the_card_s_numbers(self) -> None:
        assert (RULE.s1_min_reference_coverage, RULE.s1_min_mean_identity, RULE.s1_min_abs_tau) == (0.90, 0.95, 0.80)
        assert (RULE.s2_min_reference_coverage, RULE.s2_min_backbone_identity, RULE.s2_max_missing_tailoring, RULE.s2_max_missing_backbone) == (0.80, 0.80, 1, 0)
        assert (RULE.s3_min_backbone_identity, RULE.s3_min_reference_coverage) == (0.50, 0.50)
        assert RULE.s1_taxon_relations == {"R0", "R1", "R2"} and RULE.s2_taxon_relations == {"R0", "R1", "R2", "R3"}
        assert RULE.s2_claim == "curated_analogue"  # D-C2: S2 replaces predictions as curated_analogue until T607 says otherwise
        assert RULE.supercluster_max_label == "S3" and RULE.supercluster_min_mibig_partners == 2
        assert RULE.missing_counts_as_tailoring == {"tailoring", "unknown"}
        # T737 (the user's rule of 2026-11-07): the genome's own strain, near-identical matched genes
        assert (RULE.s1_own_strain_relations, RULE.s1_own_strain_min_mean_identity, RULE.s1_own_strain_requires_backbone_hit) == ({"R0", "R1"}, 0.95, True)
        assert RULE.rule_version == "4"

    def test_the_reference_floor_and_the_order_floor_are_read_from_their_cards_never_retyped(self) -> None:
        assert RULE.min_reference_genes == TOOL_DEFAULTS["bgc_annotate"]["mibig_label_min_ref_genes"] == 3  # T479
        assert RULE.tau_min_pairs == TOOL_DEFAULTS["bgc_annotate"]["curated_collinearity_min_pairs"] == 3  # T599
        assert "min_reference_genes" not in TOOL_DEFAULTS["curated_match"]

    @pytest.mark.parametrize(
        ("key", "value"),
        [
            ("s2_claim", "identical"),
            ("s1_min_reference_coverage", 1.5),
            ("s1_taxon_relations", ["R9"]),
            ("backbone_identity", "median"),
            ("supercluster_min_mibig_partners", 1),
            ("s4_listed_max", -1),
        ],
    )
    def test_a_bad_number_is_refused_naming_the_key(self, key: str, value: Any) -> None:
        with pytest.raises(ValueError, match=key):
            cm.MatchRule.from_defaults({**TOOL_DEFAULTS["curated_match"], key: value})

    def test_the_reversion_of_d_c2_is_one_constant(self) -> None:
        rule = cm.MatchRule.from_defaults({**TOOL_DEFAULTS["curated_match"], "s2_claim": "analog_of"})
        world = _locus_world(taxid=1001)  # same genus: S2
        records = cm.decide_bgc(kit.bgc(), [kit.mibig_row("BGC9000001", kit.all_pairs(6), 6)], catalog=world, rule=rule, relations=kit.FixedRelations())
        assert records[0].label == "S2" and records[0].claim == "analog_of" and records[0].propagates[0] == "analog_of"
        base = cm.decide_bgc(kit.bgc(), [kit.mibig_row("BGC9000001", kit.all_pairs(6), 6)], catalog=world, rule=RULE, relations=kit.FixedRelations())
        assert base[0].label == "S2" and base[0].claim == "curated_analogue" and base[0].propagates[0] == "curated_analogue"


# ---------------------------------------------------------------------------------------------------------------------
# Gene roles of the reference
# ---------------------------------------------------------------------------------------------------------------------


class TestGeneRoles:
    def test_every_keyword_rule_matches_its_examples_and_none_of_its_counter_examples(self) -> None:
        for rule in ROLES.name_rules:
            assert rule.examples and rule.counter_examples, rule.id
            for example in rule.examples:
                assert ROLES.of_name(example) == (rule.role, rule.id) or ROLES.of_name(example)[0] == rule.role, (rule.id, example)
                assert rule.pattern.search(example), (rule.id, example)
            for counter in rule.counter_examples:
                assert not rule.pattern.search(counter), (rule.id, counter)

    @pytest.mark.parametrize(
        ("name", "role"),
        [
            ("nonribosomal peptide synthetase GliP", "backbone"),
            ("PKS-like enzyme, ketoreductase", "tailoring"),  # a stand-alone partner of a synthase is tested before the backbone words
            ("terpene cycase", "backbone"),
            ("C6 finger transcription factor", "regulation"),
            ("major facilitator superfamily transporter GliA", "transport"),
            ("cytochrome P450 monooxygenase GliF", "tailoring"),
            ("GliP", "unknown"),  # a gene symbol says nothing
            ("hypothetical protein", "unknown"),
            ("conserved hypothetical protein", "unknown"),
            (None, "unknown"),
        ],
    )
    def test_names(self, name: str | None, role: str) -> None:
        assert ROLES.of_name(name)[0] == role

    def test_a_mibig_function_category_decides_before_the_biosynthesis_section_and_the_name(self) -> None:
        entry = kit.mibig_entry(
            "BGC9000001",
            [kit.OMT, kit.OMT, kit.OMT, kit.OMT],
            categories={1: ["Scaffold biosynthesis"], 2: ["Transport", "Tailoring"]},
            module_genes=[2, 3],
            synthases=[4],
        )
        genes = {g.reference.split(":")[1]: g for g in cm.mibig_gene_roles(entry, ROLES)}
        assert (genes["P1"].role, genes["P1"].role_basis, genes["P1"].rule) == ("backbone", "mibig_function", "Scaffold biosynthesis")  # the category beats the name "O-methyltransferase"
        assert (genes["P2"].role, genes["P2"].role_basis) == ("tailoring", "mibig_function")  # several categories: the first role of the precedence
        assert (genes["P3"].role, genes["P3"].role_basis, genes["P3"].rule) == ("backbone", "mibig_biosynthesis", "biosynthesis.modules.genes")
        assert (genes["P4"].role, genes["P4"].role_basis, genes["P4"].rule) == ("backbone", "mibig_biosynthesis", "biosynthesis.classes.synthases")

    def test_a_gene_with_no_record_is_unknown_with_no_basis_and_the_order_is_the_entry_s(self) -> None:
        entry = kit.mibig_entry("BGC9000001", [kit.PKS, kit.NONE])
        genes = cm.mibig_gene_roles(entry, ROLES)
        assert [g.order for g in genes] == [1, 2]
        assert (genes[0].role, genes[0].role_basis) == ("backbone", "name_keyword")
        assert (genes[1].role, genes[1].role_basis, genes[1].rule) == ("unknown", "none", None)

    def test_funbgcs_names_are_read_and_an_unsearchable_gene_is_marked(self) -> None:
        cluster = kit.funbgcs_cluster("FBGC90001", [kit.PKS, kit.MFS, kit.NONE], unsearchable=(3,))
        genes = cm.funbgcs_gene_roles(cluster, ROLES)
        assert [g.role for g in genes] == ["backbone", "transport", "unknown"]
        assert [g.searchable for g in genes] == [True, True, False]

    def test_the_resource_is_what_the_records_say_it_is(self) -> None:
        assert ROLES.curation_status == "reviewed" and ROLES.version == "1"
        assert ROLES.record()["method"] == "funsuite-heuristic:reference-gene-role"


# ---------------------------------------------------------------------------------------------------------------------
# The label rule at every boundary
# ---------------------------------------------------------------------------------------------------------------------


def _measures(**changes: Any) -> cm.Measures:
    base: dict[str, Any] = {
        "reference_genes": 10,
        "coverage": 1.0,
        "mean_identity": 0.99,
        "taxon_relation": "R2",
        "backbone_hit": True,
        "backbone_missing": 0,
        "backbone_identity": 0.99,
        "missing_tailoring": 0,
        "abs_tau": 1.0,
    }
    base.update(changes)
    return cm.Measures(**base)


#: (changes to the baseline S1 match, the label it must get): at each number, and just under it.
BOUNDARIES: list[tuple[dict[str, Any], str]] = [
    ({}, "S1"),
    # S1 coverage 0.90
    ({"coverage": 0.90}, "S1"),
    ({"coverage": 0.8999}, "S2"),
    # S1 mean identity 0.95
    ({"mean_identity": 0.95}, "S1"),
    ({"mean_identity": 0.9499}, "S2"),
    # S1 needs no missing tailoring gene; S2 allows one; S3 any number
    ({"missing_tailoring": 1}, "S2"),
    ({"missing_tailoring": 2}, "S3"),
    # S1 and S2 need no missing backbone gene (S3 needs the backbone matched: a second backbone gene is what is missing)
    ({"backbone_missing": 1}, "S3"),
    # S1 order: |tau| 0.80 over the positioned pairs; no order available (None) is not a failure
    ({"abs_tau": 0.80}, "S1"),
    ({"abs_tau": 0.7999}, "S2"),
    ({"abs_tau": None}, "S1"),
    # the taxon: S1 same strain or species, S2 up to the genus, S3 anything else
    ({"taxon_relation": "R0"}, "S1"),
    ({"taxon_relation": "R1"}, "S1"),
    ({"taxon_relation": "R2"}, "S1"),
    ({"taxon_relation": "R3"}, "S2"),
    ({"taxon_relation": "R4"}, "S3"),
    ({"taxon_relation": "R5"}, "S3"),
    ({"taxon_relation": "not_assessed"}, "S3"),
    # S2 coverage 0.80 and backbone identity 0.80
    ({"taxon_relation": "R3", "coverage": 0.80, "mean_identity": 0.85}, "S2"),
    ({"taxon_relation": "R3", "coverage": 0.7999}, "S3"),
    ({"taxon_relation": "R3", "backbone_identity": 0.80}, "S2"),
    ({"taxon_relation": "R3", "backbone_identity": 0.7999}, "S3"),
    # S3 backbone identity 0.50 or coverage 0.50
    ({"taxon_relation": "R5", "backbone_identity": 0.50, "coverage": 0.40}, "S3"),
    ({"taxon_relation": "R5", "backbone_identity": 0.4999, "coverage": 0.40}, "S4"),
    ({"taxon_relation": "R5", "backbone_identity": 0.40, "coverage": 0.50}, "S3"),
    ({"taxon_relation": "R5", "backbone_identity": 0.40, "coverage": 0.4999}, "S4"),
    # a reference of fewer than three genes is S4 whatever it matches (T479); three is enough
    ({"reference_genes": 2}, "S4"),
    ({"reference_genes": 3}, "S1"),
    # a match that pairs no backbone gene is S4 (decision 56: a hit propagates only when the backbone is hit)
    ({"backbone_hit": False}, "S4"),
    # T510: a RiPP reference whose backbone no pair reached is not asked for it (the other checks stand: a backbone identity there is none, so S2 is out of reach)
    ({"backbone_hit": False, "backbone_exempt": True, "backbone_identity": None}, "S1"),
    ({"backbone_hit": False, "backbone_exempt": True, "backbone_identity": None, "taxon_relation": "R3"}, "S3"),
    ({"backbone_hit": False, "backbone_exempt": True, "backbone_identity": None, "coverage": 0.40}, "S4"),
    # no coverage computed is never a pass
    ({"coverage": None}, "S3"),  # S3 is still reached on the backbone identity alone
    ({"coverage": None, "backbone_identity": 0.4}, "S4"),
    ({"mean_identity": None}, "S2"),
    ({"backbone_identity": None, "taxon_relation": "R3"}, "S3"),
    # a reference gene list that is not the entry's is no basis for S1 or S2
    ({"reference_list_complete": False}, "S3"),
    # caps
    ({"cap": "S3"}, "S3"),
    ({"cap": "S2"}, "S2"),
    ({"cap": "S3", "taxon_relation": "R5", "backbone_identity": 0.2, "coverage": 0.2}, "S4"),  # a cap never raises a label
]


class TestTheLabelRule:
    @pytest.mark.parametrize(("changes", "label"), BOUNDARIES, ids=[f"{i:02d}-{label}-{'-'.join(f'{k}={v}' for k, v in c.items()) or 'baseline'}" for i, (c, label) in enumerate(BOUNDARIES)])
    def test_boundary(self, changes: dict[str, Any], label: str) -> None:
        got, _failed = cm.label_of(_measures(**changes), RULE)
        assert got == label

    def test_label_failed_says_why_a_better_label_was_not_reached(self) -> None:
        label, failed = cm.label_of(_measures(missing_tailoring=1, coverage=0.85, taxon_relation="R3"), RULE)
        assert label == "S2"
        assert failed["S1"] == ["taxon_relation", "reference_coverage", "tailoring_missing"] and "S2" not in failed
        label, failed = cm.label_of(_measures(backbone_hit=False), RULE)
        assert label == "S4" and failed["S1"] == ["backbone_not_matched"] and failed["S3"] == ["backbone_not_matched"]
        label, failed = cm.label_of(_measures(abs_tau=0.17), RULE)
        assert label == "S2" and failed == {"S1": ["collinearity"]}
        label, failed = cm.label_of(_measures(cap="S3"), RULE)
        assert label == "S3" and failed == {"cap": ["the label is capped at S3"]}

    def test_the_labels_are_names_and_a_smaller_number_is_a_stronger_claim(self) -> None:
        assert CURATED_MATCH_LABEL_NAMES == {"S1": "same_cluster", "S2": "orthologous_cluster", "S3": "related_partial", "S4": "weak"}
        assert [cm.rank(label) for label in ("S1", "S2", "S3", "S4")] == [0, 1, 2, 3]
        assert cm.worse("S1", "S3") == "S3" and cm.worse("S4", "S3") == "S4"


#: Every comparison and number of the rule, as a textual mutant: each must change at least one answer of BOUNDARIES (a mutant the table cannot see is a boundary nobody tests).
MUTANTS: list[tuple[str, str]] = [
    ("m.coverage < rule.s1_min_reference_coverage", "m.coverage <= rule.s1_min_reference_coverage"),
    ("m.mean_identity < rule.s1_min_mean_identity", "m.mean_identity <= rule.s1_min_mean_identity"),
    ("m.backbone_missing > rule.s1_max_missing_backbone", "m.backbone_missing >= rule.s1_max_missing_backbone"),
    ("m.missing_tailoring > rule.s1_max_missing_tailoring", "m.missing_tailoring >= rule.s1_max_missing_tailoring"),
    ("m.abs_tau < rule.s1_min_abs_tau", "m.abs_tau <= rule.s1_min_abs_tau"),
    ("m.abs_tau is not None and m.abs_tau < rule.s1_min_abs_tau", "m.abs_tau is not None and m.abs_tau > rule.s1_min_abs_tau"),
    ("m.taxon_relation not in rule.s1_taxon_relations", "m.taxon_relation in rule.s1_taxon_relations"),
    ("m.taxon_relation not in rule.s2_taxon_relations", "m.taxon_relation in rule.s2_taxon_relations"),
    ("m.coverage < rule.s2_min_reference_coverage", "m.coverage <= rule.s2_min_reference_coverage"),
    ("m.backbone_identity < rule.s2_min_backbone_identity", "m.backbone_identity <= rule.s2_min_backbone_identity"),
    ("m.backbone_missing > rule.s2_max_missing_backbone", "m.backbone_missing >= rule.s2_max_missing_backbone"),
    ("m.missing_tailoring > rule.s2_max_missing_tailoring", "m.missing_tailoring >= rule.s2_max_missing_tailoring"),
    ("m.backbone_identity >= rule.s3_min_backbone_identity", "m.backbone_identity > rule.s3_min_backbone_identity"),
    ("m.coverage >= rule.s3_min_reference_coverage", "m.coverage > rule.s3_min_reference_coverage"),
    ("(m.backbone_identity is not None and m.backbone_identity >= rule.s3_min_backbone_identity) or (m.coverage", "(m.backbone_identity is not None and m.backbone_identity >= rule.s3_min_backbone_identity) and (m.coverage"),
    ("m.reference_genes < rule.min_reference_genes", "m.reference_genes <= rule.min_reference_genes"),
    ("if not m.backbone_hit and not m.backbone_exempt:", "if m.backbone_hit and not m.backbone_exempt:"),
    ("if not m.backbone_hit and not m.backbone_exempt:", "if not m.backbone_hit and m.backbone_exempt:"),
    ("if not m.backbone_hit and not m.backbone_exempt:", "if not m.backbone_hit:"),
    ("if m.cap is not None and rank(label) < rank(m.cap):", "if m.cap is not None and rank(label) > rank(m.cap):"),
    ("if not m.reference_list_complete:\n        s1.append", "if m.reference_list_complete:\n        s1.append"),
    ("if not m.reference_list_complete:\n        s2.append", "if m.reference_list_complete:\n        s2.append"),
    ('label = "S1" if not s1 else "S2" if not s2 else "S3" if not s3 else "S4"', 'label = "S1" if not s1 else "S3" if not s3 else "S2" if not s2 else "S4"'),
    ("m.coverage is None or m.coverage < rule.s1_min_reference_coverage", "m.coverage is not None and m.coverage < rule.s1_min_reference_coverage"),
]


class TestEveryBoundaryIsTested:
    @staticmethod
    def _mutant(old: str, new: str):
        source = textwrap.dedent(inspect.getsource(cm.decide_label))
        assert old in source, f"the mutant's text is not in decide_label any more: {old!r}"
        namespace = dict(vars(cm))
        exec(compile(source.replace(old, new, 1), "<mutant>", "exec"), namespace)  # noqa: S102 - a test of the test table
        return namespace["decide_label"]

    @pytest.mark.parametrize(("old", "new"), MUTANTS, ids=[f"{i:02d}" for i in range(len(MUTANTS))])
    def test_the_table_catches_the_mutant(self, old: str, new: str) -> None:
        mutant = self._mutant(old, new)
        differences = [changes for changes, label in BOUNDARIES if _safe(mutant, _measures(**changes)) != label]
        assert differences, f"no boundary case catches the mutant {old!r} -> {new!r}"


def _safe(function: Any, measures: cm.Measures) -> str | None:
    try:
        return function(measures, RULE).label
    except TypeError:  # a mutant that compares None: it is wrong too
        return None


# ---------------------------------------------------------------------------------------------------------------------
# T737: the own-strain rule
# ---------------------------------------------------------------------------------------------------------------------

#: A same-strain entry (R1) whose genes are near-identical but whose match every ordinary S1 check would fail: a fifth of the entry, three missing tailoring genes, a broken order, a gene list that is not the entry's.
LOW = {"taxon_relation": "R1", "coverage": 0.30, "missing_tailoring": 3, "abs_tau": 0.10, "reference_list_complete": False, "backbone_missing": 1}
#: (changes to the baseline, label, basis) of the own-strain rule at each of its checks.
OWN_STRAIN: list[tuple[dict[str, Any], str, str]] = [
    (LOW, "S1", "own_strain_near_identical"),
    ({**LOW, "taxon_relation": "R0"}, "S1", "own_strain_near_identical"),
    ({**LOW, "mean_identity": 0.95}, "S1", "own_strain_near_identical"),  # the floor is inclusive
    ({**LOW, "mean_identity": 0.9499}, "S3", "thresholds"),  # a paralog-like match falls to the ordinary rule: the backbone is matched at 0.99, so S3
    ({**LOW, "mean_identity": None}, "S3", "thresholds"),
    ({**LOW, "taxon_relation": "R2"}, "S3", "thresholds"),  # another strain of the species is judged by the thresholds only
    ({**LOW, "taxon_relation": "R3"}, "S3", "thresholds"),
    ({**LOW, "taxon_relation": "not_assessed"}, "S3", "thresholds"),
    ({**LOW, "reference_genes": 2}, "S4", "thresholds"),  # a reference of two genes is no cluster whatever the strain
    ({**LOW, "backbone_hit": False}, "S4", "thresholds"),  # the backbone must be matched (decision 56)
    ({**LOW, "backbone_hit": False, "backbone_exempt": True, "backbone_identity": None}, "S1", "own_strain_near_identical"),  # the RiPP exemption stands
    ({**LOW, "cap": "S3"}, "S3", "thresholds"),  # a supercluster reference stays capped
    ({"taxon_relation": "R1"}, "S1", "thresholds"),  # the thresholds already give S1: they labelled it
]


class TestTheOwnStrainRule:
    @pytest.mark.parametrize(("changes", "label", "basis"), OWN_STRAIN, ids=[f"{i:02d}-{label}-{basis}" for i, (_c, label, basis) in enumerate(OWN_STRAIN)])
    def test_boundary(self, changes: dict[str, Any], label: str, basis: str) -> None:
        decision = cm.decide_label(_measures(**changes), RULE)
        assert (decision.label, decision.basis) == (label, basis)
        assert cm.label_of(_measures(**changes), RULE) == (decision.label, decision.failed)

    def test_the_decision_says_what_was_waived_and_label_failed_has_no_s1_for_it(self) -> None:
        decision = cm.decide_label(_measures(**LOW), RULE)
        assert decision.waived == ("reference_coverage", "backbone_missing", "tailoring_missing", "collinearity", "reference_gene_list_incomplete")
        assert "S1" not in decision.failed and set(decision.waived) <= set(cm.OWN_STRAIN_WAIVES)
        ordinary = cm.decide_label(_measures(), RULE)
        assert (ordinary.waived, ordinary.basis, ordinary.failed) == ((), "thresholds", {})
        capped = cm.decide_label(_measures(**LOW, cap="S3"), RULE)
        assert capped.waived == () and capped.failed["cap"] and capped.basis == "thresholds"

    def test_the_backbone_check_is_the_users_to_turn_off(self) -> None:
        import dataclasses

        relaxed = dataclasses.replace(RULE, s1_own_strain_requires_backbone_hit=False)
        assert cm.decide_label(_measures(**LOW, backbone_hit=False), relaxed).label == "S1"
        assert cm.decide_label(_measures(**LOW, backbone_hit=False, reference_genes=2), relaxed).label == "S4"  # the reference-size floor is not the switch's
        assert cm.decide_label(_measures(**{**LOW, "taxon_relation": "R2"}, backbone_hit=False), relaxed).label == "S4"  # other strains stay on the thresholds

    def test_the_rule_is_data_and_a_bad_value_is_refused(self) -> None:
        for key, value in (("s1_own_strain_relations", []), ("s1_own_strain_relations", ["R7"]), ("s1_own_strain_min_mean_identity", 1.5), ("s1_own_strain_requires_backbone_hit", "yes")):
            with pytest.raises(ValueError, match=key):
                cm.MatchRule.from_defaults({**TOOL_DEFAULTS["curated_match"], key: value})
        record = RULE.as_record()["s1"]["own_strain"]
        assert record == {
            "taxon_relations": ["R0", "R1"],
            "min_mean_identity": 0.95,
            "requires_backbone_hit": True,
            "waives": list(cm.OWN_STRAIN_WAIVES),
            "keeps": ["reference_genes_below_minimum", "backbone_not_matched"],
        }

    #: Every comparison of the own-strain block as a textual mutant: each must change an answer of OWN_STRAIN.
    OWN_MUTANTS: list[tuple[str, str]] = [
        ("if m.taxon_relation not in rule.s1_own_strain_relations:", "if m.taxon_relation in rule.s1_own_strain_relations:"),
        ("m.mean_identity < rule.s1_own_strain_min_mean_identity", "m.mean_identity <= rule.s1_own_strain_min_mean_identity"),
        ("if m.mean_identity is None or m.mean_identity < rule.s1_own_strain_min_mean_identity:", "if m.mean_identity is not None and m.mean_identity < rule.s1_own_strain_min_mean_identity:"),
        ('own = [check for check in common if check != "backbone_not_matched" or rule.s1_own_strain_requires_backbone_hit]', "own = []"),
        ('own = [check for check in common if check != "backbone_not_matched" or rule.s1_own_strain_requires_backbone_hit]', 'own = [check for check in common if check != "backbone_not_matched"]'),
        ("if not own:", "if own:"),
        ("if s1:\n        own", "if True:\n        own"),
        ("label, basis, waived = m.cap, BASIS_THRESHOLDS, ()", "label = m.cap"),
        ('failed.pop("S1", None)', "pass"),
        ("waived = \"S1\", BASIS_OWN_STRAIN, tuple(check for check in s1 if check not in common)", "waived = \"S1\", BASIS_OWN_STRAIN, tuple(s1)"),
    ]

    @pytest.mark.parametrize(("old", "new"), OWN_MUTANTS, ids=[f"{i:02d}" for i in range(len(OWN_MUTANTS))])
    def test_the_table_catches_the_mutant(self, old: str, new: str) -> None:
        import dataclasses

        mutant = TestEveryBoundaryIsTested._mutant(old, new)
        relaxed = dataclasses.replace(RULE, s1_own_strain_requires_backbone_hit=False)
        cases = [(_measures(**changes), RULE) for changes, _label, _basis in OWN_STRAIN] + [(_measures(**LOW, backbone_hit=False), relaxed)]
        expected = [cm.decide_label(m, rule) for m, rule in cases]
        found = []
        for (m, rule), want in zip(cases, expected, strict=True):
            try:
                got = mutant(m, rule)
            except TypeError:
                got = None
            found.append(got != want)
        assert any(found), f"no own-strain case catches the mutant {old!r} -> {new!r}"


# ---------------------------------------------------------------------------------------------------------------------
# One entry judged
# ---------------------------------------------------------------------------------------------------------------------


def _locus_world(*, taxid: int | None = kit.GENOME_TAXID, genes: list[Any] | None = None, status: str = "active", with_funbgcs: bool = False, evidence: tuple[str, ...] = (), **mibig_kwargs: Any) -> cm.ReferenceCatalog:
    genes = genes or kit.SIX
    mibig = [kit.mibig_entry("BGC9000001", genes, taxid=taxid, status=status, evidence=evidence, **mibig_kwargs)]
    funbgcs = [kit.funbgcs_cluster("FBGC90001", genes, taxid=taxid)] if with_funbgcs else []
    crosswalk = [kit.crosswalk_row("FBGC90001", "BGC9000001", shared=len(genes), funbgcs_genes=len(genes), mibig_genes=len(genes))] if with_funbgcs else []
    return kit.catalog(mibig=mibig, funbgcs=funbgcs, crosswalk=crosswalk)


def _judge_mibig(genes: list[Any], pairs: list[tuple[str, int, float]], *, taxid: int | None = kit.GENOME_TAXID, core: tuple[str, ...] = ("G1",), kcb: list[dict[str, Any]] | None = None, status: str = "active", relations: Any = None, entry_class: list[str] | None = None) -> CuratedMatchSourceRecord:
    catalog = _locus_world(taxid=taxid, genes=genes, status=status)
    rows = [kit.mibig_row("BGC9000001", pairs, len(genes), entry_class=entry_class), *(kcb or [])]
    candidate = cm.entry_candidates(rows)[0]
    return cm.judge_source(candidate, bgc=kit.bgc(core=core), catalog=catalog, rule=RULE, relations=relations or kit.FixedRelations(), kcb=cm.kcb_hits(rows)).record


class TestOneEntryJudged:
    def test_a_complete_near_identical_match_of_the_same_species_is_s1_and_says_what_it_is_made_of(self) -> None:
        record = _judge_mibig(kit.SIX, kit.all_pairs(6))
        assert record.label == "S1" and record.label_failed == {}
        assert (record.reference_genes, record.reference_genes_matched, record.reference_coverage, record.mean_identity) == (6, 6, 1.0, 0.99)
        assert record.backbone.basis == "reference_role" and record.backbone.hit and record.backbone.matched == 1 and record.backbone.missing == 0
        assert record.taxon.relation == "R2" and record.taxon.non_independent is True
        assert record.missing_genes == [] and record.query_genes_unpaired == ["G7"]  # the BGC's seventh gene has no counterpart: an "extra" gene, listed
        assert record.evidence_ids == ["ev-BGC9000001"]

    def test_a_missing_transporter_or_regulator_does_not_cost_the_label(self) -> None:
        for gene in (7, 8):  # the transporter, the regulator of the ten-gene entry: nine of ten is the 0.90 floor
            record = _judge_mibig(kit.TEN, kit.all_pairs(10, skip=(gene,)))
            assert record.label == "S1", gene
            assert [g.role for g in record.missing_genes] == [kit.TEN[gene - 1][1]] and record.missing_by_role == {kit.TEN[gene - 1][1]: 1}

    def test_a_missing_tailoring_gene_costs_s1_a_second_costs_s2(self) -> None:
        one = _judge_mibig(kit.TEN, kit.all_pairs(10, skip=(2,)))
        assert one.label == "S2" and one.label_failed["S1"] == ["tailoring_missing"] and [g.role for g in one.missing_genes] == ["tailoring"]
        two = _judge_mibig(kit.TEN, kit.all_pairs(10, skip=(2, 3)))
        assert two.label == "S3" and two.label_failed["S2"] == ["tailoring_missing"]

    def test_a_gene_whose_role_is_unknown_counts_as_tailoring_when_it_is_missing(self) -> None:
        record = _judge_mibig(kit.TEN, kit.all_pairs(10, skip=(10,)))
        assert [(g.reference.split(":")[1], g.role, g.role_basis) for g in record.missing_genes] == [("P10", "unknown", "none")]
        assert record.label == "S2" and record.label_failed["S1"] == ["tailoring_missing"]

    def test_a_missing_backbone_gene_caps_the_label_at_s3_when_another_backbone_gene_is_matched(self) -> None:
        record = _judge_mibig(kit.TWO_BACKBONE, kit.all_pairs(6, skip=(2,)))
        assert record.backbone.reference_genes == 2 and record.backbone.matched == 1 and record.backbone.missing == 1 and record.backbone.hit
        assert record.label == "S3" and "S3" not in record.label_failed
        assert "backbone_missing" in record.label_failed["S1"] and "backbone_missing" in record.label_failed["S2"]

    def test_a_match_that_misses_the_only_backbone_gene_is_weak(self) -> None:
        record = _judge_mibig(kit.SIX, kit.all_pairs(6, skip=(1,)), core=("G2",))
        assert not record.backbone.hit and record.backbone.missing == 1
        assert record.label == "S4" and record.label_failed["S3"] == ["backbone_not_matched"]

    def test_a_reference_that_records_no_backbone_gene_uses_the_genes_the_bgc_mining_tools_call_core(self) -> None:
        genes = [kit.NONE, kit.OMT, kit.OMT, kit.NONE]  # no role names a backbone
        record = _judge_mibig(genes, kit.all_pairs(4), core=("G1",))
        assert record.backbone.basis == "query_core_gene" and record.backbone.hit and record.backbone.reference_genes == 0
        assert record.label == "S1"
        none = _judge_mibig(genes, kit.all_pairs(4), core=("G7",))  # the core gene of the BGC is paired with nothing
        assert none.backbone.basis == "none" and not none.backbone.hit and none.label == "S4"

    def test_a_ripp_entry_whose_backbone_no_pair_reached_is_not_judged_on_it_t510(self) -> None:
        """T479's RiPP adaptation: a ribosomal entry's precursor is a short peptide a search rarely pairs. Three of the entry's four genes pair (asperipin 2a's case on Af293),
        none of them a gene the BGC Mining tools call core: a non-RiPP entry is S4 (``backbone_not_matched``), a ribosomal one is judged on the other checks and flagged."""
        genes = [kit.NONE, kit.OMT, kit.OMT, kit.NONE]
        pairs = kit.all_pairs(4, skip=(1,))
        plain = _judge_mibig(genes, pairs, core=("G7",), entry_class=["PKS"])
        assert plain.label == "S4" and plain.label_failed["S3"] == ["backbone_not_matched"] and not plain.backbone.ripp_exempt
        ripp = _judge_mibig(genes, pairs, core=("G7",), entry_class=["ribosomal"])
        assert ripp.backbone.basis == "none" and not ripp.backbone.hit and ripp.backbone.ripp_exempt and ripp.backbone.missing == 0
        assert ripp.label == "S3" and "S3" not in ripp.label_failed  # coverage 0.75 reaches the S3 floor; the backbone was not asked for
        assert "backbone_not_matched" not in ripp.label_failed["S2"] and "backbone_identity" in ripp.label_failed["S2"]  # a backbone identity there is none, so S2 stays out of reach
        hybrid = _judge_mibig(genes, pairs, core=("G7",), entry_class=["PKS", "ribosomal"])
        assert hybrid.backbone.ripp_exempt and hybrid.label == "S3"
        for not_recorded in (None, []):  # a row written before T510, or an entry the table gives no class: nothing is inferred
            assert not _judge_mibig(genes, pairs, core=("G7",), entry_class=not_recorded).backbone.ripp_exempt

    def test_a_ripp_entry_whose_backbone_is_matched_is_not_exempt_and_the_exemption_is_not_a_hit(self) -> None:
        genes = [kit.NONE, kit.OMT, kit.OMT, kit.NONE]
        matched = _judge_mibig(genes, kit.all_pairs(4), core=("G1",), entry_class=["ribosomal"])
        assert matched.backbone.hit and not matched.backbone.ripp_exempt and matched.label == "S1"
        # the ribosomal waiver lifts nothing else: a thin match of a RiPP is still weak
        thin = _judge_mibig(genes, kit.all_pairs(4, skip=(1, 2, 3)), core=("G7",), entry_class=["ribosomal"])
        assert thin.backbone.ripp_exempt and thin.label == "S4" and "backbone_not_matched" not in thin.label_failed["S3"]

    def test_the_ripp_adaptation_is_a_mibig_entrys_a_funbgcs_entry_records_no_class(self) -> None:
        rows = [kit.funbgcs_row("FBGC90001", kit.all_pairs(4, skip=(1,)), 4)]
        candidate = cm.entry_candidates(rows)[0]
        assert candidate.entry_classes == ()
        catalog = kit.catalog(funbgcs=[kit.funbgcs_cluster("FBGC90001", [kit.NONE, kit.OMT, kit.OMT, kit.NONE])])
        record = cm.judge_source(candidate, bgc=kit.bgc(core=("G7",)), catalog=catalog, rule=RULE, relations=kit.FixedRelations()).record
        assert not record.backbone.ripp_exempt and record.label == "S4"

    def test_a_gene_no_search_could_match_is_listed_and_never_counted_missing(self) -> None:
        genes = kit.TEN
        catalog = kit.catalog(funbgcs=[kit.funbgcs_cluster("FBGC90001", genes, unsearchable=(2,))])
        rows = [kit.funbgcs_row("FBGC90001", kit.all_pairs(10, skip=(2,)), 10)]
        record = cm.judge_source(cm.entry_candidates(rows)[0], bgc=kit.bgc(), catalog=catalog, rule=RULE, relations=kit.FixedRelations()).record
        assert [(g.reference, g.searchable, g.role) for g in record.missing_genes] == [("PROT9000102", False, "tailoring")]
        assert record.reference_coverage == 0.9  # it stays in the denominator: nothing is made up for it
        assert record.label == "S1"  # but its absence is not asserted: no search could have found it

    def test_the_taxon_is_the_entry_s_taxid_through_the_relation_and_a_name_decides_nothing(self) -> None:
        relations = kit.FixedRelations()
        assert _judge_mibig(kit.SIX, kit.all_pairs(6), taxid=1001, relations=relations).label == "S2"
        assert relations.asked == [1001]
        assert _judge_mibig(kit.SIX, kit.all_pairs(6), taxid=1002).label == "S3"
        capped = _judge_mibig(kit.SIX, kit.all_pairs(6), taxid=None)  # an entry that records no taxid: not assessed, whatever its organism name says
        assert capped.taxon.relation == "not_assessed" and capped.taxon.basis == "entry_records_no_taxid" and capped.label == "S3"
        assert capped.label_failed == {"S1": ["taxon_relation"], "S2": ["taxon_relation"]}

    def test_funbgcs_uses_its_own_genbank_taxid_not_the_organism_name(self) -> None:
        catalog = kit.catalog(funbgcs=[kit.funbgcs_cluster("FBGC90001", kit.SIX, taxid=1001)])
        record = cm.judge_source(cm.entry_candidates([kit.funbgcs_row("FBGC90001", kit.all_pairs(6), 6)])[0], bgc=kit.bgc(), catalog=catalog, rule=RULE, relations=kit.FixedRelations()).record
        assert record.taxon.taxid == 1001 and record.taxon.relation == "R3" and record.label == "S2"  # "Neosartorya fischeri" and Aspergillus fumigatus: the same genus by taxid

    def test_an_entry_with_no_taxid_in_funbgcs_is_not_assessed(self) -> None:
        catalog = kit.catalog(funbgcs=[kit.funbgcs_cluster("FBGC90001", kit.SIX, taxid=None)])
        record = cm.judge_source(cm.entry_candidates([kit.funbgcs_row("FBGC90001", kit.all_pairs(6), 6, taxid=None)])[0], bgc=kit.bgc(), catalog=catalog, rule=RULE, relations=kit.FixedRelations()).record
        assert record.taxon.relation == "not_assessed" and record.label == "S3"

    def test_scattered_best_hits_are_not_the_same_cluster(self) -> None:
        # FBGC00592 of Af293 chromosome 6: eligible by T479's rule, |tau| 0.17 over five blocks (T599)
        catalog = kit.catalog(funbgcs=[kit.funbgcs_cluster("FBGC90001", kit.SIX)])
        scattered = {"kendall_tau": 0.17, "kendall_tau_abs": 0.17, "pairs_positioned": 6}
        record = cm.judge_source(cm.entry_candidates([kit.funbgcs_row("FBGC90001", kit.all_pairs(6), 6, collinearity=scattered)])[0], bgc=kit.bgc(), catalog=catalog, rule=RULE, relations=kit.FixedRelations()).record
        assert record.label != "S1" and record.label_failed["S1"] == ["collinearity"]
        assert record.collinearity_basis == "funbgcs_pairs" and record.collinearity["kendall_tau_abs"] == 0.17
        # the same pairs in order, or with no order to judge (fewer than three positioned pairs: tau is null), may be S1
        ordered = {"kendall_tau": -1.0, "kendall_tau_abs": 1.0, "pairs_positioned": 6}
        assert cm.judge_source(cm.entry_candidates([kit.funbgcs_row("FBGC90001", kit.all_pairs(6), 6, collinearity=ordered)])[0], bgc=kit.bgc(), catalog=catalog, rule=RULE, relations=kit.FixedRelations()).record.label == "S1"
        too_few = {"kendall_tau": None, "kendall_tau_abs": None, "pairs_positioned": 2, "reason": "2 of the 2 pairs have a place"}
        assert cm.judge_source(cm.entry_candidates([kit.funbgcs_row("FBGC90001", kit.all_pairs(6), 6, collinearity=too_few)])[0], bgc=kit.bgc(), catalog=catalog, rule=RULE, relations=kit.FixedRelations()).record.label == "S1"

    def test_a_mibig_entry_takes_its_order_from_the_knownclusterblast_hit_of_the_same_entry(self) -> None:
        scattered = {"kendall_tau": 0.1, "kendall_tau_abs": 0.1, "pairs_positioned": 6}
        record = _judge_mibig(kit.SIX, kit.all_pairs(6), kcb=[kit.kcb_row("BGC9000001", collinearity=scattered)])
        assert record.collinearity_basis == "knownclusterblast_pairs" and record.label != "S1" and record.label_failed["S1"] == ["collinearity"]
        assert [c["accession"] for c in record.corroboration] == ["BGC9000001.1"] and "kcb-BGC9000001" in record.evidence_ids
        # with only the hit's pairs (positions in the reference cluster's own frame), the order is made from them
        synteny = [{"source_locus": f"G{i}", "target_locus": f"K{i}", "identity": 99, "target_start": 1 + (i - 1) * 1000, "target_end": 900 + (i - 1) * 1000, "target_strand": 1} for i in range(1, 7)]
        made = _judge_mibig(kit.SIX, kit.all_pairs(6), kcb=[kit.kcb_row("BGC9000001", synteny=synteny)])
        assert made.collinearity_basis == "knownclusterblast_pairs" and made.collinearity["kendall_tau_abs"] == 1.0 and made.label == "S1"
        # a MIBiG entry with no hit of KnownClusterBlast has no order to judge: said so, and the S1 checks do not pretend otherwise
        none = _judge_mibig(kit.SIX, kit.all_pairs(6))
        assert none.collinearity is None and none.collinearity_basis == "not_available" and none.label == "S1"

    def test_a_retired_entry_never_decides_and_says_why(self) -> None:
        record = _judge_mibig(kit.SIX, kit.all_pairs(6), status="retired")
        assert record.entry_status == "retired" and record.decides is False and "never the basis of a label" in (record.not_deciding_reason or "")
        assert record.label == "S1"  # what it would earn alone is recorded; it decides nothing (see the consolidation)

    def test_locus_evidence_and_quality_are_recorded_and_change_nothing(self) -> None:
        with_evidence = cm.judge_source(
            cm.entry_candidates([kit.mibig_row("BGC9000001", kit.all_pairs(6), 6)])[0],
            bgc=kit.bgc(),
            catalog=_locus_world(evidence=("Knock-out studies", "Heterologous expression")),
            rule=RULE,
            relations=kit.FixedRelations(),
        ).record
        without = _judge_mibig(kit.SIX, kit.all_pairs(6))
        assert with_evidence.label == without.label == "S1"
        assert with_evidence.curated["locus_evidence_methods"] == ["Heterologous expression", "Knock-out studies"] and with_evidence.curated["locus_evidence_recorded"] is True
        assert without.curated["locus_evidence_methods"] == [] and without.curated["locus_evidence_recorded"] is False
        assert without.curated["quality"] == "questionable" and "no information for fungi" in without.curated["quality_note"]

    def test_an_entry_the_table_does_not_know_does_not_decide(self) -> None:
        catalog = kit.catalog()
        record = cm.judge_source(cm.entry_candidates([kit.mibig_row("BGC9999999", kit.all_pairs(6), 6)])[0], bgc=kit.bgc(), catalog=catalog, rule=RULE, relations=kit.FixedRelations()).record
        assert record.entry_status == "not_in_table" and not record.decides
        assert record.label == "S3" and "reference_gene_list_incomplete" in record.label_failed["S1"]  # no gene of it is listed: no S1 or S2 claim over a reference whose genes are unknown

    def test_a_source_record_that_does_not_decide_must_say_why(self) -> None:
        good = _judge_mibig(kit.SIX, kit.all_pairs(6))
        with pytest.raises(ValueError, match="says why"):
            CuratedMatchSourceRecord.model_validate({**good.model_dump(), "decides": False, "entry_status": "retired", "not_deciding_reason": None})
        with pytest.raises(ValueError, match="active"):
            CuratedMatchSourceRecord.model_validate({**good.model_dump(), "decides": False})


# ---------------------------------------------------------------------------------------------------------------------
# One record per locus
# ---------------------------------------------------------------------------------------------------------------------


def _decide(catalog: cm.ReferenceCatalog, rows: list[dict[str, Any]], *, bgc: Any = None) -> list[CuratedMatchRecord]:
    return cm.decide_bgc(bgc or kit.bgc(), rows, catalog=catalog, rule=RULE, relations=kit.FixedRelations())


INCHIKEY = "AAAAAAAAAAAAAA-BBBBBBBBBB-N"


SAME_STRAIN = 1004  # FixedRelations: R1


class TestTheOwnStrainRuleOnRecords:
    """T737 on the records: a same-strain entry matched at 0.99 over six of its ten genes (coverage 0.60, three tailoring genes missing) is S1 with everything S1 gives; the same entry of the
    genome's species (R2) is not."""

    PAIRS = kit.all_pairs(10, skip=(3, 4, 5, 6))

    def test_a_same_strain_entry_is_s1_by_the_own_strain_rule_and_says_what_it_waived(self) -> None:
        record = _judge_mibig(kit.TEN, self.PAIRS, taxid=SAME_STRAIN)
        assert record.label == "S1" and record.label_basis == "own_strain_near_identical" and record.label_failed.get("S1") is None
        assert (record.reference_coverage, record.mean_identity, record.taxon.relation) == (0.6, 0.99, "R1")
        assert record.label_waived == ["reference_coverage", "tailoring_missing"]  # the ordinary S1 checks that failed; the order was not asked (no pairs positioned) and the backbone was matched
        assert len(record.missing_genes) == 4

    def test_the_same_entry_of_another_strain_is_judged_by_the_thresholds_only(self) -> None:
        record = _judge_mibig(kit.TEN, self.PAIRS, taxid=1000)  # R2: another strain of the genome's species
        assert record.label == "S3" and record.label_basis == "thresholds" and record.label_waived == []
        assert record.label_failed["S1"] == ["reference_coverage", "tailoring_missing"] and record.taxon.relation == "R2"

    def test_a_same_strain_entry_below_the_identity_floor_falls_to_the_ordinary_rule(self) -> None:
        thin = [(tag, index, 0.90) for tag, index, _identity in self.PAIRS]  # a paralog's identity
        record = _judge_mibig(kit.TEN, thin, taxid=SAME_STRAIN)
        assert record.label == "S3" and record.label_basis == "thresholds" and "mean_identity" in record.label_failed["S1"]

    def test_the_record_gives_everything_s1_gives_and_the_basis(self) -> None:
        catalog = kit.catalog(
            mibig=[kit.mibig_entry("BGC9000001", kit.TEN, taxid=SAME_STRAIN, compounds=("testoxin",))],
            compounds=[kit.compound("testoxin", inchikey=INCHIKEY, sources=["mibig:BGC9000001"])],
        )
        rows = [kit.mibig_row("BGC9000001", self.PAIRS, 10)]
        record = _decide(catalog, rows)[0]
        assert record.label == "S1" and record.label_basis == "own_strain_near_identical" and record.label_source == "mibig"
        assert record.claim == "curated_compound_set" and record.propagates == ["compound_set", "name", "class"]
        assert [c.name for c in record.compounds] == ["testoxin"] and record.facts is not None  # S1 stores every curated fact (T601)
        assert record.rule_version == "4" and record.source_records[0].label_basis == "own_strain_near_identical"
        assert cm.known_cluster_of(record.label, searched=True, hits_judged=True) == "curated_match"
        # the BGC-level row carries it, and an older row without the field loads as the thresholds
        listing = cm.listing_of([record], RULE)
        row = cm.row_of(record, listing, evidence_class="heuristic_rule")
        assert row["qualifiers"]["record"]["label_basis"] == "own_strain_near_identical"
        older = {k: v for k, v in row["qualifiers"]["record"].items() if k != "label_basis"}
        older["source_records"] = [{k: v for k, v in r.items() if k not in ("label_basis", "label_waived")} for r in older["source_records"]]
        older["label"], older["label_name"], older["claim"] = "S3", "related_partial", "analog_of"
        older["source_records"][0]["label"] = "S3"
        assert CuratedMatchRecord.model_validate(older).label_basis == "thresholds"

    def test_the_record_s_basis_is_the_thresholds_when_any_winning_source_reached_the_label_by_them(self) -> None:
        catalog = kit.catalog(
            mibig=[kit.mibig_entry("BGC9000001", kit.TEN, taxid=SAME_STRAIN)],
            funbgcs=[kit.funbgcs_cluster("FBGC90001", kit.TEN, taxid=SAME_STRAIN)],
            crosswalk=[kit.crosswalk_row("FBGC90001", "BGC9000001", shared=10, funbgcs_genes=10, mibig_genes=10)],
        )
        rows = [kit.mibig_row("BGC9000001", self.PAIRS, 10), kit.funbgcs_row("FBGC90001", kit.all_pairs(10), 10)]
        record = _decide(catalog, rows)[0]
        assert record.source_labels == {"mibig": "S1", "funbgcs": "S1"} and record.label_source == "both"
        assert [r.label_basis for r in record.source_records] == ["own_strain_near_identical", "thresholds"] and record.label_basis == "thresholds"

    def test_a_retired_entry_never_decides_even_of_the_genomes_own_strain(self) -> None:
        catalog = kit.catalog(mibig=[kit.mibig_entry("BGC9000001", kit.TEN, taxid=SAME_STRAIN, status="retired")])
        record = _decide(catalog, [kit.mibig_row("BGC9000001", self.PAIRS, 10)])[0]
        assert record.label == "S4" and record.label_source == "none" and record.label_basis == "thresholds" and "no_deciding_source" in record.flags

    def test_the_contract_refuses_an_own_strain_label_that_is_not_s1(self) -> None:
        record = _judge_mibig(kit.TEN, self.PAIRS, taxid=SAME_STRAIN).model_dump(mode="json")
        with pytest.raises(ValueError, match="own-strain rule"):
            CuratedMatchSourceRecord.model_validate({**record, "label": "S2"})
        with pytest.raises(ValueError, match="only the own-strain rule"):
            CuratedMatchSourceRecord.model_validate({**record, "label_basis": "thresholds"})


class TestOneRecordPerLocus:
    def _same_locus(self, **kwargs: Any) -> cm.ReferenceCatalog:
        return kit.catalog(
            mibig=[kit.mibig_entry("BGC9000001", kit.SIX, **kwargs)],
            funbgcs=[kit.funbgcs_cluster("FBGC90001", kit.SIX)],
            crosswalk=[kit.crosswalk_row("FBGC90001", "BGC9000001")],
            compounds=[kit.compound("testoxin", inchikey=INCHIKEY, sources=["mibig:BGC9000001", "funbgcs:FBGC90001"])],
        )

    def test_a_mibig_entry_and_its_crosswalked_funbgcs_entry_are_one_record_with_both_source_records(self) -> None:
        rows = [kit.mibig_row("BGC9000001", kit.all_pairs(6), 6), kit.funbgcs_row("FBGC90001", kit.all_pairs(6), 6)]
        records = _decide(self._same_locus(), rows)
        assert len(records) == 1
        record = records[0]
        assert (record.record_id, record.mibig, record.funbgcs) == ("BGC9000001+FBGC90001", "BGC9000001", "FBGC90001")
        assert [r.source for r in record.source_records] == ["mibig", "funbgcs"]
        assert record.label == "S1" and record.label_source == "both" and record.source_labels == {"mibig": "S1", "funbgcs": "S1"}
        assert record.crosswalk["relation"] == "same_locus" and record.deciding_sources == ["mibig", "funbgcs"]
        assert record.claim == "curated_compound_set" and record.propagates == ["compound_set", "name", "class"]
        assert record.non_independent is True and "non_independent" in record.flags
        assert record.rule_version == "4" and record.roles_version == ROLES.version and record.method == "funsuite-heuristic:curated-match"

    def test_the_label_is_the_better_of_the_two_and_both_are_kept(self) -> None:
        rows = [kit.mibig_row("BGC9000001", kit.all_pairs(6), 6), kit.funbgcs_row("FBGC90001", kit.all_pairs(6, skip=(2,)), 6)]
        record = _decide(self._same_locus(), rows)[0]
        assert record.source_labels == {"mibig": "S1", "funbgcs": "S2"} and record.label == "S1" and record.label_source == "mibig"
        reverse = [kit.mibig_row("BGC9000001", kit.all_pairs(6, skip=(2,)), 6), kit.funbgcs_row("FBGC90001", kit.all_pairs(6), 6)]
        record = _decide(self._same_locus(), reverse)[0]
        assert record.source_labels == {"mibig": "S2", "funbgcs": "S1"} and record.label == "S1" and record.label_source == "funbgcs"

    def test_two_sources_are_never_two_votes_the_records_are_not_counted_twice(self) -> None:
        rows = [kit.mibig_row("BGC9000001", kit.all_pairs(6), 6), kit.funbgcs_row("FBGC90001", kit.all_pairs(6), 6)]
        summary = cm.summary_of(_decide(self._same_locus(), rows), RULE, lookup=cm.lookup_of(searched=True, reason="", inputs={}))
        assert summary.records_by_label == {"S1": 1, "S2": 0, "S3": 0, "S4": 0} and summary.others == []

    def test_a_funbgcs_entry_with_no_mibig_partner_among_the_bgc_s_entries_is_a_record_of_its_own(self) -> None:
        rows = [kit.funbgcs_row("FBGC90001", kit.all_pairs(6), 6)]
        records = _decide(self._same_locus(), rows)
        assert len(records) == 1 and records[0].mibig is None and records[0].funbgcs == "FBGC90001" and records[0].source_labels == {"mibig": None, "funbgcs": "S1"}
        assert records[0].label_source == "funbgcs" and records[0].name_agreement == "one_source"

    def test_two_entries_of_different_loci_are_two_records_best_first(self) -> None:
        catalog = kit.catalog(
            mibig=[kit.mibig_entry("BGC9000001", kit.SIX), kit.mibig_entry("BGC9000002", kit.SIX)],
        )
        rows = [kit.mibig_row("BGC9000002", kit.all_pairs(6, skip=(2,)), 6), kit.mibig_row("BGC9000001", kit.all_pairs(6), 6)]
        records = _decide(catalog, rows)
        assert [(r.record_id, r.label) for r in records] == [("BGC9000001", "S1"), ("BGC9000002", "S2")]

    def test_the_compound_sets_are_merged_by_inchikey_and_a_retired_entry_that_names_one_corroborates(self) -> None:
        catalog = kit.catalog(
            mibig=[kit.mibig_entry("BGC9000001", kit.SIX)],
            funbgcs=[kit.funbgcs_cluster("FBGC90001", kit.SIX)],
            crosswalk=[kit.crosswalk_row("FBGC90001", "BGC9000001")],
            compounds=[
                kit.compound("testoxin", inchikey=INCHIKEY, sources=["mibig:BGC9000001", "funbgcs:FBGC90001", "mibig_retired:BGC9000000"]),
                kit.compound("TestoxinB", inchikey="CCCCCCCCCCCCCC-DDDDDDDDDD-N", sources=["mibig:BGC9000001"]),
            ],
        )
        record = _decide(catalog, [kit.mibig_row("BGC9000001", kit.all_pairs(6), 6), kit.funbgcs_row("FBGC90001", kit.all_pairs(6), 6)])[0]
        assert [(c.name, c.inchikey) for c in record.compounds] == [("testoxin", INCHIKEY), ("TestoxinB", "CCCCCCCCCCCCCC-DDDDDDDDDD-N")]
        assert record.compounds[0].sources == ["funbgcs:FBGC90001", "mibig:BGC9000001", "mibig_retired:BGC9000000"]
        assert "retired_entry_corroborates" in record.flags and record.name_agreement == "agree"
        assert not any(source.decides is False for source in record.source_records)  # the retired entry corroborates a compound; it is no source record

    @pytest.mark.parametrize(
        ("mibig_names", "funbgcs_name", "agreement", "flag"),
        [
            (["gliotoxin"], "Gliotoxin", "agree", False),
            (["asterrelenin", "epi-aszonalenin A"], "aszonalenin", "substring", False),
            (["gliotoxin"], "fungal family X", "differ", True),
        ],
    )
    def test_a_name_difference_between_the_sources_is_a_flag_and_changes_no_label(self, mibig_names: list[str], funbgcs_name: str, agreement: str, flag: bool) -> None:
        if agreement == "agree":  # one name key is one row of the compound table: it lists both entries
            compounds = [kit.compound(funbgcs_name, inchikey=None, sources=["mibig:BGC9000001", "funbgcs:FBGC90001"])]
        else:
            compounds = [kit.compound(name, inchikey=None, sources=["mibig:BGC9000001"]) for name in mibig_names] + [kit.compound(funbgcs_name, inchikey=None, sources=["funbgcs:FBGC90001"])]
        catalog = kit.catalog(
            mibig=[kit.mibig_entry("BGC9000001", kit.SIX)],
            funbgcs=[kit.funbgcs_cluster("FBGC90001", kit.SIX, metabolite=funbgcs_name)],
            crosswalk=[kit.crosswalk_row("FBGC90001", "BGC9000001")],
            compounds=compounds,
        )
        record = _decide(catalog, [kit.mibig_row("BGC9000001", kit.all_pairs(6), 6), kit.funbgcs_row("FBGC90001", kit.all_pairs(6), 6)])[0]
        assert record.name_agreement == agreement and ("compound_name_disagreement" in record.flags) is flag and record.label == "S1"

    def test_a_retired_entry_never_decides_the_label_of_its_record(self) -> None:
        catalog = self._same_locus(status="retired", retirement_reasons=("validation failed",))
        # the retired entry alone: nothing decides
        alone = _decide(catalog, [kit.mibig_row("BGC9000001", kit.all_pairs(6), 6)])[0]
        assert alone.label == "S4" and alone.label_source == "none" and alone.deciding_sources == [] and "no_deciding_source" in alone.flags and "non_deciding_entry_listed" in alone.flags
        assert alone.claim == "none" and alone.propagates == []
        assert alone.source_records[0].label == "S1" and alone.source_records[0].decides is False
        assert "validation failed" in (alone.source_records[0].not_deciding_reason or "")
        # beside an active FunBGCs entry at the locus, the FunBGCs entry decides and the retired one is listed
        both = _decide(catalog, [kit.mibig_row("BGC9000001", kit.all_pairs(6), 6), kit.funbgcs_row("FBGC90001", kit.all_pairs(6, skip=(2,)), 6)])[0]
        assert both.label == "S2" and both.label_source == "funbgcs" and both.deciding_sources == ["funbgcs"]
        assert both.source_labels == {"mibig": "S1", "funbgcs": "S2"}  # the retired entry's own label is kept and decides nothing
        assert "non_deciding_entry_listed" in both.flags

    def test_a_taxon_that_is_not_assessed_is_flagged(self) -> None:
        catalog = kit.catalog(mibig=[kit.mibig_entry("BGC9000001", kit.SIX, taxid=None)])
        record = _decide(catalog, [kit.mibig_row("BGC9000001", kit.all_pairs(6), 6)])[0]
        assert record.label == "S3" and "taxon_not_assessed" in record.flags and record.non_independent is None

    def test_scattered_pairs_are_flagged_and_an_unknown_order_is_said(self) -> None:
        catalog = kit.catalog(funbgcs=[kit.funbgcs_cluster("FBGC90001", kit.SIX)])
        low = {"kendall_tau_abs": 0.3}
        record = _decide(catalog, [kit.funbgcs_row("FBGC90001", kit.all_pairs(6), 6, collinearity=low)])[0]
        assert "collinearity_low" in record.flags and record.label != "S1"
        unknown = _decide(catalog, [kit.funbgcs_row("FBGC90001", kit.all_pairs(6), 6)])[0]
        assert "collinearity_not_assessed" in unknown.flags


class TestSuperclusters:
    """FBGC00287: one 21-gene fumagillin and pseurotin entry; MIBiG keeps BGC0001067 and BGC0001037 apart. T750 (board decision 84): the entry is cut along them, each part its own reference."""

    def _world(self, *, metabolite: str = "a/b") -> cm.ReferenceCatalog:
        a = [kit.PKS, kit.OMT, kit.P450, kit.OMT]
        b = [kit.PKS2, kit.OMT, kit.P450, kit.OMT]
        # the supercluster entry holds both pathways one after the other: genes 1-4 are A's, genes 5-8 are B's
        return kit.catalog(
            mibig=[kit.mibig_entry("BGC9000001", a), kit.mibig_entry("BGC9000002", b)],
            funbgcs=[kit.funbgcs_cluster("FBGC90001", a + b, metabolite=metabolite)],
            crosswalk=[
                kit.crosswalk_row("FBGC90001", "BGC9000001", relation="overlapping_locus", shared=4, funbgcs_genes=8, mibig_genes=4, rank=1),
                kit.crosswalk_row("FBGC90001", "BGC9000002", relation="overlapping_locus", shared=4, funbgcs_genes=8, mibig_genes=4, rank=2),
            ],
            compounds=[
                kit.compound("a", inchikey="AAAAAAAAAAAAAA-BBBBBBBBBB-N", sources=["mibig:BGC9000001"]),
                kit.compound("b", inchikey="CCCCCCCCCCCCCC-DDDDDDDDDD-N", sources=["mibig:BGC9000002"]),
                kit.compound("a/b", inchikey=None, sources=["funbgcs:FBGC90001"]),
            ],
        )

    def _funbgcs(self, record: Any) -> Any:
        return next(r for r in record.source_records if r.source == "funbgcs")

    def test_a_part_is_its_own_reference_s1_from_both_databases_and_not_capped(self) -> None:
        catalog = self._world()
        part_a = kit.bgc(4, core=("G1",), bgc_id="BGC_001a")
        rows = [kit.mibig_row("BGC9000001", kit.all_pairs(4), 4), kit.funbgcs_row("FBGC90001", kit.all_pairs(4), 8)]
        records = _decide(catalog, rows, bgc=part_a)
        assert len(records) == 1
        record = records[0]
        assert (record.mibig, record.funbgcs, record.label, record.label_source) == ("BGC9000001", "FBGC90001", "S1", "both")
        funbgcs = self._funbgcs(record)
        assert funbgcs.label == "S1" and funbgcs.supercluster["reason"] == "crosswalk_overlaps_several_mibig_entries" and funbgcs.supercluster["mibig_entries"] == ["BGC9000001", "BGC9000002"]
        assert funbgcs.supercluster["split"]["state"] == "part" and funbgcs.supercluster["split"]["mibig_entry"] == "BGC9000001" and funbgcs.supercluster["max_label"] is None
        assert funbgcs.supercluster["sub_span_orders"] == [1, 4] and funbgcs.reference_genes == 4 and funbgcs.reference_coverage == 1.0  # judged on the genes of its own part
        assert funbgcs.missing_genes == [] and "cap" not in funbgcs.label_failed
        assert "supercluster_part" in record.flags and "supercluster_reference" not in record.flags
        # the compounds are the MIBiG entry's: the joined name of the supercluster ("a/b") is no compound of this locus
        assert [c.name for c in record.compounds] == ["a"]

    def test_the_other_part_gets_its_own_entry_and_the_same_funbgcs_entry(self) -> None:
        catalog = self._world()
        part_b = kit.bgc(4, core=("G1",), bgc_id="BGC_001b")
        rows = [kit.mibig_row("BGC9000002", kit.all_pairs(4), 4), kit.funbgcs_row("FBGC90001", [(f"G{i}", i + 4, 0.99) for i in range(1, 5)], 8)]
        record = _decide(catalog, rows, bgc=part_b)[0]
        assert (record.mibig, record.funbgcs, record.label) == ("BGC9000002", "FBGC90001", "S1")
        assert self._funbgcs(record).supercluster["sub_span_orders"] == [5, 8] and [c.name for c in record.compounds] == ["b"]

    def test_a_whole_supercluster_in_one_bgc_is_two_records_one_for_each_pathway_both_s1(self) -> None:
        catalog = self._world()
        rows = [kit.mibig_row("BGC9000001", kit.all_pairs(4), 4), kit.mibig_row("BGC9000002", [(f"G{i + 4}", i, 0.99) for i in range(1, 5)], 4), kit.funbgcs_row("FBGC90001", kit.all_pairs(8), 8)]
        records = _decide(catalog, rows, bgc=kit.bgc(8, core=("G1", "G5")))
        assert sorted((r.mibig, r.funbgcs, r.label, r.label_source) for r in records) == [("BGC9000001", "FBGC90001", "S1", "both"), ("BGC9000002", "FBGC90001", "S1", "both")]
        # the entry is in as many records as it has parts, once in each, each with the genes of its own part
        parts = {r.mibig: self._funbgcs(r).supercluster["split"] for r in records}
        assert parts["BGC9000001"]["pairs"] == 4 and parts["BGC9000002"]["pairs"] == 4 and parts["BGC9000001"]["entry_genes_outside_parts"] == []
        assert {r.record_id for r in records} == {"BGC9000001+FBGC90001", "BGC9000002+FBGC90001"}
        # the curated facts follow the part: each record holds FunBGCs' names of the genes of its own part only
        named = {r.mibig: sorted(f.gene.gene for f in r.facts.gene_functions if f.source == "funbgcs") for r in records}
        assert named == {"BGC9000001": [f"PROT90001{i:02d}" for i in range(1, 5)], "BGC9000002": [f"PROT90001{i:02d}" for i in range(5, 9)]}

    def test_a_supercluster_with_no_mibig_entry_matched_stays_capped_and_says_why(self) -> None:
        catalog = self._world()
        records = _decide(catalog, [kit.funbgcs_row("FBGC90001", kit.all_pairs(4), 8)], bgc=kit.bgc(4))
        assert len(records) == 1 and records[0].mibig is None and records[0].label == "S3" and "supercluster_reference" in records[0].flags and "supercluster_part" not in records[0].flags
        split = self._funbgcs(records[0]).supercluster["split"]
        assert split["state"] == "not_split" and "BGC9000001, BGC9000002" in split["reason"] and "stays capped" in split["reason"]
        assert self._funbgcs(records[0]).label_failed["cap"] == ["the label is capped at S3"]

    def test_the_genes_no_mibig_entry_pairs_are_a_capped_remainder_and_the_rest_a_part(self) -> None:
        catalog = self._world()
        # only A's MIBiG entry pairs a gene of the BGC; the eight genes of the entry are all paired
        rows = [kit.mibig_row("BGC9000001", kit.all_pairs(4), 4), kit.funbgcs_row("FBGC90001", kit.all_pairs(8), 8)]
        records = _decide(catalog, rows, bgc=kit.bgc(8, core=("G1", "G5")))
        by_state = {self._funbgcs(r).supercluster["split"]["state"]: r for r in records}
        assert set(by_state) == {"part", "remainder"}
        part, remainder = by_state["part"], by_state["remainder"]
        assert (part.mibig, part.label) == ("BGC9000001", "S1")
        assert (remainder.mibig, remainder.funbgcs, remainder.label, remainder.record_id) == (None, "FBGC90001", "S3", "FBGC90001")
        why = self._funbgcs(remainder).supercluster["split"]["reason"]
        assert "4 genes" in why and "their compound has no MIBiG entry here" in why and "capped at S3" in why
        assert self._funbgcs(remainder).supercluster["split"]["pairs"] == 4 and "supercluster_reference" in remainder.flags

    def test_a_few_unpaired_genes_below_the_reference_floor_are_listed_on_the_parts_and_judged_by_nobody(self) -> None:
        catalog = self._world()
        rows = [kit.mibig_row("BGC9000001", kit.all_pairs(4), 4), kit.funbgcs_row("FBGC90001", kit.all_pairs(6), 8)]
        records = _decide(catalog, rows, bgc=kit.bgc(6, core=("G1",)))
        assert len(records) == 1  # two leftover genes (G5, G6) are under the three-gene floor: no remainder record
        assert self._funbgcs(records[0]).supercluster["split"]["entry_genes_outside_parts"] == ["PROT9000105", "PROT9000106"]

    def test_mibig_entries_that_describe_one_locus_twice_make_one_part_not_two_clusters(self) -> None:
        catalog = self._world()
        # both MIBiG entries pair the same four genes of the BGC (MIBiG holds the locus twice): the entry that pairs most of the entry's genes takes them, the other gets no part
        rows = [kit.mibig_row("BGC9000002", kit.all_pairs(4), 4), kit.mibig_row("BGC9000001", kit.all_pairs(4), 4), kit.funbgcs_row("FBGC90001", kit.all_pairs(4), 8)]
        records = _decide(catalog, rows, bgc=kit.bgc(4))
        assert sorted((r.mibig, r.funbgcs) for r in records) == [("BGC9000001", "FBGC90001"), ("BGC9000002", None)]
        # and the one that pairs more of the entry's genes takes it, whatever its accession
        more = [kit.mibig_row("BGC9000002", kit.all_pairs(4), 4), kit.mibig_row("BGC9000001", kit.all_pairs(2), 4), kit.funbgcs_row("FBGC90001", kit.all_pairs(4), 8)]
        assert sorted((r.mibig, r.funbgcs) for r in _decide(catalog, more, bgc=kit.bgc(4))) == [("BGC9000001", None), ("BGC9000002", "FBGC90001")]

    def test_an_entry_no_mibig_entry_covers_whose_name_joins_compounds_is_judged_on_the_sub_span_and_capped(self) -> None:
        cluster = kit.funbgcs_cluster("FBGC90001", [kit.PKS, kit.OMT, kit.P450, kit.OMT, kit.PKS2, kit.OMT, kit.OMT, kit.MFS], metabolite="aflatoxin/sterigmatocystin")
        catalog = kit.catalog(funbgcs=[cluster])
        record = _decide(catalog, [kit.funbgcs_row("FBGC90001", kit.all_pairs(4), 8)], bgc=kit.bgc(4))[0]
        source = record.source_records[0]
        assert source.supercluster["reason"] == "name_joins_several_compounds" and source.label == "S3" and record.label == "S3"
        assert source.supercluster["split"]["state"] == "not_split" and "no MIBiG entry covers a compound of this entry" in source.supercluster["split"]["reason"]
        # the same entry with a single compound is no supercluster
        single = kit.catalog(funbgcs=[kit.funbgcs_cluster("FBGC90001", kit.SIX)])
        assert cm.supercluster_of(single, RULE, "FBGC90001") is None

    def test_a_name_that_joins_compounds_is_a_supercluster_only_when_no_mibig_entry_covers_it(self) -> None:
        cluster = kit.funbgcs_cluster("FBGC90001", kit.SIX, metabolite="a/b")
        covered = kit.catalog(mibig=[kit.mibig_entry("BGC9000001", kit.SIX)], funbgcs=[cluster], crosswalk=[kit.crosswalk_row("FBGC90001", "BGC9000001")])
        assert cm.supercluster_of(covered, RULE, "FBGC90001") is None
        assert cm.supercluster_of(kit.catalog(funbgcs=[cluster]), RULE, "FBGC90001")["reason"] == "name_joins_several_compounds"

    def test_turning_the_cut_off_restores_the_capped_whole_entry(self) -> None:
        catalog = self._world()
        rule = cm.MatchRule.from_defaults({**TOOL_DEFAULTS["curated_match"], "supercluster_split": False})
        rows = [kit.mibig_row("BGC9000001", kit.all_pairs(4), 4), kit.funbgcs_row("FBGC90001", kit.all_pairs(4), 8)]
        record = cm.decide_bgc(kit.bgc(4, core=("G1",)), rows, catalog=catalog, rule=rule, relations=kit.FixedRelations())[0]
        funbgcs = self._funbgcs(record)
        assert (record.label, record.label_source, funbgcs.label) == ("S1", "mibig", "S3") and "supercluster_reference" in record.flags
        assert funbgcs.supercluster["split"]["state"] == "not_split" and "turned off" in funbgcs.supercluster["split"]["reason"]
        assert [c.name for c in record.compounds] == ["a", "a/b"]  # the joined name is a compound of the whole entry, as before T750

    def test_a_part_has_the_order_of_its_own_pairs_not_of_the_whole_entry(self) -> None:
        catalog = self._world()
        scattered = {"kendall_tau": 0.1, "kendall_tau_abs": 0.1, "pairs_positioned": 8}  # the whole entry's order is broken ...
        rows = [kit.mibig_row("BGC9000001", kit.all_pairs(4), 4), kit.funbgcs_row("FBGC90001", kit.all_pairs(4), 8, collinearity=scattered)]
        funbgcs = self._funbgcs(_decide(catalog, rows, bgc=kit.bgc(4, core=("G1",)))[0])
        assert funbgcs.collinearity_basis == "funbgcs_pairs" and funbgcs.collinearity["kendall_tau_abs"] == 1.0 and funbgcs.collinearity["pairs"] == 4  # ... the part's own pairs keep it
        assert funbgcs.label == "S1"

    def test_the_genes_of_the_other_part_are_not_this_parts_missing_genes(self) -> None:
        # the entry's genes interleave: part A pairs genes 1, 3, 4; part B pairs genes 2, 5, 6, 7, 8, so gene 2 (a tailoring gene) lies inside A's sub-span and is B's
        a = [kit.PKS, kit.OMT, kit.P450, kit.OMT]
        b = [kit.PKS2, kit.OMT, kit.P450, kit.OMT]
        catalog = kit.catalog(
            mibig=[kit.mibig_entry("BGC9000001", a), kit.mibig_entry("BGC9000002", b)],
            funbgcs=[kit.funbgcs_cluster("FBGC90001", [kit.PKS, kit.OMT, kit.P450, kit.OMT, kit.PKS2, kit.OMT, kit.P450, kit.OMT], metabolite="a/b")],
            crosswalk=[kit.crosswalk_row("FBGC90001", "BGC9000001", relation="overlapping_locus", shared=3, funbgcs_genes=8, mibig_genes=4), kit.crosswalk_row("FBGC90001", "BGC9000002", relation="overlapping_locus", shared=5, funbgcs_genes=8, mibig_genes=4, rank=2)],
        )
        pairs = [("G1", 1, 0.99), ("G2", 3, 0.99), ("G3", 4, 0.99), ("G4", 2, 0.99), ("G5", 5, 0.99), ("G6", 6, 0.99), ("G7", 7, 0.99), ("G8", 8, 0.99)]
        rows = [
            kit.mibig_row("BGC9000001", [("G1", 1, 0.99), ("G2", 2, 0.99), ("G3", 3, 0.99)], 4),
            kit.mibig_row("BGC9000002", [("G4", 1, 0.99), ("G5", 2, 0.99), ("G6", 3, 0.99), ("G7", 4, 0.99), ("G8", 4, 0.99)], 4),
            kit.funbgcs_row("FBGC90001", pairs, 8),
        ]
        records = {r.mibig: r for r in _decide(catalog, rows, bgc=kit.bgc(8, core=("G1", "G5")))}
        part_a = self._funbgcs(records["BGC9000001"])
        assert part_a.supercluster["sub_span_orders"] == [1, 4] and part_a.missing_genes == [] and part_a.label == "S1"


# ---------------------------------------------------------------------------------------------------------------------
# What the rows list, and known_cluster
# ---------------------------------------------------------------------------------------------------------------------


class TestListingAndKnownCluster:
    def _records(self, labels: list[str]) -> list[Any]:
        class Stub:
            def __init__(self, label: str) -> None:
                self.label = label

        return [Stub(label) for label in labels]

    def test_every_s1_to_s3_record_is_listed_and_the_best_s4_ones_up_to_the_cap(self) -> None:
        records = self._records(["S1", "S3", "S4", "S4", "S4", "S4", "S4"])
        kept, left_out = cm.listed_records(records, RULE)
        assert [r.label for r in kept] == ["S1", "S3", "S4", "S4", "S4"] and left_out == 2 == len(records) - len(kept)
        assert RULE.s4_listed_max == 3

    @pytest.mark.parametrize(
        ("label", "searched", "judged", "expected"),
        [
            ("S1", True, False, "curated_match"),
            ("S2", True, False, "curated_match"),
            ("S3", True, False, "weak_similarity"),
            ("S4", True, False, "weak_similarity"),
            (None, True, True, "weak_similarity"),  # a hit judged and left below a floor is a hit that may not name the BGC
            (None, True, False, "no_reference_match"),
            ("S1", False, False, None),  # a BGC that was not searched has no statement, never no_reference_match
            (None, False, False, None),
        ],
    )
    def test_known_cluster_follows_the_label(self, label: str | None, searched: bool, judged: bool, expected: str | None) -> None:
        assert cm.known_cluster_of(label, searched=searched, hits_judged=judged) == expected

    def test_the_summary_of_a_bgc_with_no_record_says_so(self) -> None:
        lookup = cm.lookup_of(searched=True, reason="reference_homology ran", inputs={"mibig": True, "funbgcs": True, "knownclusterblast": True})
        summary = cm.summary_of([], RULE, lookup=lookup)
        assert summary.label is None and summary.best is None and summary.known_cluster == "no_reference_match" and summary.records_by_label == {"S1": 0, "S2": 0, "S3": 0, "S4": 0}

    def test_the_summary_validator_refuses_a_label_that_does_not_match_its_known_cluster(self) -> None:
        rows = [kit.mibig_row("BGC9000001", kit.all_pairs(6), 6)]
        records = _decide(_locus_world(), rows)
        good = cm.summary_of(records, RULE, lookup=cm.lookup_of(searched=True, reason="", inputs={})).model_dump()
        from funsuite_bgc_np.consolidation.models import CuratedMatch

        assert CuratedMatch.model_validate(good).known_cluster == "curated_match"
        with pytest.raises(ValueError, match="S1 and S2"):
            CuratedMatch.model_validate({**good, "known_cluster": "weak_similarity"})
        with pytest.raises(ValueError, match="best record"):
            CuratedMatch.model_validate({**good, "best": None})


class TestRecordValidation:
    def test_a_record_is_a_funsuite_rule_with_both_source_labels(self) -> None:
        record = _decide(_locus_world(), [kit.mibig_row("BGC9000001", kit.all_pairs(6), 6)])[0]
        data = record.model_dump()
        assert CuratedMatchRecord.model_validate(data).label == "S1"
        with pytest.raises(ValueError, match="funsuite-heuristic"):
            CuratedMatchRecord.model_validate({**data, "method": "upstream:diamond@2.2.8"})
        with pytest.raises(ValueError, match="one entry for each source"):
            CuratedMatchRecord.model_validate({**data, "source_labels": {"mibig": "S1"}})
        with pytest.raises(ValueError, match="name of the label"):
            CuratedMatchRecord.model_validate({**data, "label_name": "weak"})

    def test_the_source_records_survive_a_json_round_trip(self) -> None:
        import json

        record = _decide(_locus_world(), [kit.mibig_row("BGC9000001", kit.all_pairs(6, skip=(5,)), 6)])[0]
        again = CuratedMatchRecord.model_validate(json.loads(json.dumps(record.model_dump(mode="json"))))
        assert again == record and re.fullmatch(r"[A-Za-z0-9+_.]+", record.record_id)
