"""T792: the GO terms of the genes of a BGC Annotate report, counted by GO slim and tested for over-representation (``metadata.reconciliation.go_terms``).

``docs/bgc_annotate.md`` §6.4, ``docs/data_dictionary.md`` §8.Q, rule BA-48. The block is derived after reconciliation from the stamped ``go_term`` rows of the annotators that finished and the
pinned Gene Ontology. These tests build an ontology of a dozen terms, and a handful of genes and rows, through the contract's own models (no tool, no server, no network), check each step of
the rule against numbers computed by hand and against ``scipy.stats.fisher_exact``, and run the block once through ``run_bgc_annotate`` with the stand-in annotators of the runner's tests. The
real *Fusarium avenaceum* and Starship records are checked by ``web/src/tests/goTerms.test.mjs`` and in the card's Outcome.
"""

from __future__ import annotations

import copy
import itertools
import json
import random
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_annotation_runner import BGC_1, SAMPLE, StandInGoSearch, _go_search, _write_tree  # noqa: E402

from funsuite_bgc_np import go_ontology, step_reports
from funsuite_bgc_np.bgc_annotate import ANNOTATORS, load_scope, run_bgc_annotate
from funsuite_bgc_np.bgc_annotate import runner as annotate_runner
from funsuite_bgc_np.bgc_annotate.go_summary import (
    GO_TERMS_SUMMARY_KEY,
    NO_SOURCE_REASON,
    ROOTS,
    GoGroup,
    GoSettings,
    adjusted,
    build_go_terms,
    gene_terms,
    groups_of,
    lead_terms,
    not_assessed,
    tally_group,
)
from funsuite_bgc_np.consolidation.models import GO_TERMS_METHOD, GoRowCounts, GoTermsRecord
from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.server import pipeline_runner

REPO_ROOT = Path(__file__).resolve().parents[1]

#: An ontology of twelve terms written for the tests (the real one has 40,000): the three roots; a process (A) with a child (A1) and a part (A2); an unrelated process (B); a function (F) with a
#: child (F1); a component (C); an obsolete term and a term GO asks not to be used for annotation. Every term but the roots, B and the last one is in the slim ``goslim_test``.
OBO = """format-version: 1.2
data-version: releases/test

[Term]
id: GO:0008150
name: biological_process
namespace: biological_process

[Term]
id: GO:0003674
name: molecular_function
namespace: molecular_function

[Term]
id: GO:0005575
name: cellular_component
namespace: cellular_component

[Term]
id: GO:0000011
name: process A
namespace: biological_process
subset: goslim_test
is_a: GO:0008150 ! biological_process

[Term]
id: GO:0000012
name: child A1 of process A
namespace: biological_process
subset: goslim_test
is_a: GO:0000011 ! process A

[Term]
id: GO:0000013
name: part A2 of process A
namespace: biological_process
subset: goslim_test
relationship: part_of GO:0000011 ! process A

[Term]
id: GO:0000014
name: process B
namespace: biological_process
is_a: GO:0008150 ! biological_process

[Term]
id: GO:0000021
name: function F
namespace: molecular_function
subset: goslim_test
is_a: GO:0003674 ! molecular_function

[Term]
id: GO:0000022
name: child F1 of function F
namespace: molecular_function
subset: goslim_test
is_a: GO:0000021 ! function F

[Term]
id: GO:0000031
name: component C
namespace: cellular_component
subset: goslim_test
is_a: GO:0005575 ! cellular_component

[Term]
id: GO:0000032
name: an obsolete term
namespace: biological_process
is_obsolete: true
subset: goslim_test

[Term]
id: GO:0000033
name: not for annotation
namespace: biological_process
subset: gocheck_do_not_annotate
is_a: GO:0008150 ! biological_process
"""

SETTINGS = GoSettings(alpha=0.1, min_genes_genome=3, min_genes_sequence=2, slim_subset="goslim_test", lowest_listed=2)


@pytest.fixture(scope="module")
def ontology() -> go_ontology.GoOntology:
    return go_ontology.GoOntology.from_text(OBO, release="2026-08-05", sha256="0" * 64)


def row(term: str, *, annotator: str = "eggnog_mapper", status: str = "current", tags: list[str] | None = None, primary: str | None = None, feature_type: str = "go_term") -> SimpleNamespace:
    """A stamped ``go_term`` row as the runner hands it on (``go_ontology.stamp_rows`` writes these qualifiers)."""
    qualifiers: dict[str, Any] = {"go_status": status, "go_primary_id": primary or term}
    if tags:
        qualifiers["go_tags"] = tags
    return SimpleNamespace(annotator=annotator, feature_type=feature_type, feature_id=term, qualifiers=qualifiers)


def genes_of(**terms: list[str]) -> dict[str, list[SimpleNamespace]]:
    """``{locus tag: its rows}`` from ``g01=["GO:..."]`` keyword arguments."""
    return {tag: [row(term) for term in own] for tag, own in terms.items()}


#: Ten genes. A1 (and so A) on g01-g03 and A alone on g05; F1 (and so F) on g02-g04 and F alone on g09; B on g01 and g05-g08; a root alone on g10 (a gene with a term, whose terms are none).
TEN = genes_of(
    g01=["GO:0000012", "GO:0000014"],
    g02=["GO:0000012", "GO:0000022"],
    g03=["GO:0000012", "GO:0000022"],
    g04=["GO:0000022"],
    g05=["GO:0000011", "GO:0000014"],
    g06=["GO:0000014"],
    g07=["GO:0000014"],
    g08=["GO:0000014"],
    g09=["GO:0000021"],
    g10=["GO:0008150"],
)
GROUP = GoGroup("NRPS", "class", 2, frozenset({"g01", "g02", "g03", "g04"}))


class TestAGenesTerms:
    def test_a_term_comes_with_every_ancestor_by_is_a_and_part_of_and_never_with_a_root(self, ontology):
        terms, _ = gene_terms(genes_of(g=["GO:0000012", "GO:0000013"], h=["GO:0000022"]), ontology)
        assert terms["g"] == {"GO:0000012", "GO:0000013", "GO:0000011"}  # the part_of parent too, and no GO:0008150
        assert terms["h"] == {"GO:0000022", "GO:0000021"}
        assert not any(set(own) & ROOTS for own in terms.values())

    def test_a_row_the_release_does_not_hold_as_current_or_the_rules_tagged_is_left_out_and_counted(self, ontology):
        rows = {
            "g1": [
                row("GO:0000012"),
                row("GO:0000032", status="obsolete"),
                row("GO:0000033", status="do_not_annotate"),
                row("GO:0000014", tags=["go_compound_specific"]),
                row("GO:0009999", status="not_in_release"),
                row("GO:0000999"),  # stamped current but no term of this release (a stamp made against another file)
                row("GO:0000022", annotator="interproscan_ingest"),
            ],
            "g2": [row("GO:0000014", tags=["go_bulk_transfer"], annotator="interproscan_ingest")],
        }
        terms, counts = gene_terms(rows, ontology)
        assert terms == {"g1": {"GO:0000012", "GO:0000011", "GO:0000022", "GO:0000021"}}  # g2 has no usable term: it is not in the mapping
        assert counts == GoRowCounts(read={"eggnog_mapper": 6, "interproscan_ingest": 2}, not_current=4, tagged=2, used=2)

    def test_a_row_is_read_by_its_primary_id_and_a_row_of_another_feature_type_is_ignored(self, ontology):
        terms, counts = gene_terms({"g": [row("GO:0099999", primary="GO:0000022"), row("PF00001", feature_type="domain")]}, ontology)
        assert terms == {"g": {"GO:0000022", "GO:0000021"}} and counts.read == {"eggnog_mapper": 1}

    def test_a_run_with_no_row_has_no_term_and_no_count(self, ontology):
        terms, counts = gene_terms({}, ontology)
        assert terms == {} and counts == GoRowCounts(read={}, not_current=0, tagged=0, used=0)


class TestTheTest:
    def _tally(self, ontology, *, min_genes=3, members=GROUP.locus_tags):
        terms, _ = gene_terms(TEN, ontology)
        universe = sorted(terms)
        in_universe: dict[str, int] = {}
        for own in terms.values():
            for term in own:
                in_universe[term] = in_universe.get(term, 0) + 1
        rows, annotated = tally_group(terms, members, universe, in_universe, ontology, min_genes)
        return rows, annotated, universe

    def test_the_p_values_are_the_hypergeometric_tail_computed_by_hand(self, ontology):
        rows, annotated, universe = self._tally(ontology)
        assert annotated == 4 and len(universe) == 10  # g10 carries a term, a root: it is a gene with a term and none of its terms is counted
        by_id = {r.id: r for r in rows}
        # A1 and F1: 3 of the 4 genes of the group, 3 of the 10 genes of the set: C(3,3) * C(7,1) / C(10,4) = 7 / 210
        assert by_id["GO:0000012"].p == pytest.approx(7 / 210) and by_id["GO:0000022"].p == pytest.approx(7 / 210)
        # A and F: 3 of the group, 4 of the set: [C(4,3) * C(6,1) + C(4,4)] / C(10,4) = 25 / 210
        assert by_id["GO:0000011"].p == pytest.approx(25 / 210) and by_id["GO:0000021"].p == pytest.approx(25 / 210)
        first = by_id["GO:0000012"]
        assert (first.group_genes, first.group_size, first.set_genes, first.set_size) == (3, 4, 3, 10)
        # Benjamini and Hochberg inside an aspect (two terms each): the larger keeps its p-value, the smaller is doubled and kept under the larger
        for term, expected in (("GO:0000012", 14 / 210), ("GO:0000011", 25 / 210), ("GO:0000022", 14 / 210), ("GO:0000021", 25 / 210)):
            assert by_id[term].p_adjusted == pytest.approx(expected), term
        assert [r.id for r in rows] == ["GO:0000012", "GO:0000022", "GO:0000011", "GO:0000021"]  # by p-value, then id

    def test_the_p_values_equal_fishers_exact_test_on_the_same_tables(self, ontology):
        from scipy.stats import fisher_exact

        rows, _, _ = self._tally(ontology, min_genes=1)
        assert len(rows) == 5  # A1, A, F1, F and B (one gene of the group)
        for r in rows:
            table = [[r.group_genes, r.group_size - r.group_genes], [r.set_genes - r.group_genes, r.set_size - r.set_genes - (r.group_size - r.group_genes)]]
            assert r.p == pytest.approx(fisher_exact(table, alternative="greater")[1], rel=1e-9, abs=0), r.id

    def test_a_term_fewer_genes_than_the_minimum_carry_is_not_tested(self, ontology):
        three, _, _ = self._tally(ontology, min_genes=3)
        assert "GO:0000014" not in {r.id for r in three}  # one gene of the group carries B
        group = {"g01", "g05", "g06", "g07"}
        assert {r.id for r in self._tally(ontology, min_genes=3, members=group)[0]} == {"GO:0000014"}  # B on all four; A on two (g01 through A1, g05)
        assert {r.id for r in self._tally(ontology, min_genes=2, members=group)[0]} == {"GO:0000014", "GO:0000011"}  # A1 is on g01 alone

    def test_a_group_with_no_annotated_gene_is_tested_on_nothing(self, ontology):
        rows, annotated, _ = self._tally(ontology, members={"not-a-gene-of-the-scope"})
        assert rows == [] and annotated == 0

    def test_the_adjusted_values_are_benjamini_and_hochbergs(self):
        assert adjusted([0.01, 0.04, 0.03, 0.005]) == pytest.approx([0.02, 0.04, 0.04, 0.02])
        assert adjusted([]) == [] and adjusted([0.3]) == [0.3] and adjusted([0.9, 0.9]) == [0.9, 0.9]
        assert adjusted([0.04, 0.04]) == pytest.approx([0.04, 0.04])  # ties
        rng = random.Random(7)
        values = [rng.random() ** 3 for _ in range(40)]
        corrected = adjusted(values)
        assert all(0.0 <= p <= q + 1e-15 and q <= 1.0 for p, q in zip(values, corrected, strict=True))
        order = sorted(range(40), key=lambda i: values[i])
        assert all(corrected[a] <= corrected[b] + 1e-15 for a, b in itertools.pairwise(order))  # monotone in the p-value

    def test_the_lead_of_each_line_of_descent_is_the_first_term_in_the_order_of_the_p_value(self, ontology):
        rows, _, _ = self._tally(ontology)
        assert lead_terms(ontology, rows) == {"GO:0000012", "GO:0000022"}  # A and F are ancestors of the A1 and F1 that come before them; the two lines are unrelated
        assert lead_terms(ontology, [rows[2], rows[0]]) == {"GO:0000011"}  # A came first, so its child is not a lead
        assert lead_terms(ontology, []) == set()


class TestTheRecord:
    def _build(self, ontology, rows=TEN, settings=SETTINGS, groups=(GROUP,), kind="genome", sources=("interproscan_ingest", "eggnog_mapper")):
        genes = {*rows, "g11", "g12"}  # two genes of the scope that carry no term
        return build_go_terms(ontology, kind, sources, rows, genes, list(groups), settings)

    def test_a_term_below_alpha_is_kept_with_its_counts_and_the_lead_and_the_others_are_only_counted(self, ontology):
        record = self._build(ontology)
        assert record.status == "assessed" and record.method == GO_TERMS_METHOD and record.reason is None
        assert (record.kind, record.reference_set, record.genes, record.annotated_genes) == ("genome", "cluster_genes", 12, 10)
        assert record.sources == ["eggnog_mapper", "interproscan_ingest"]
        assert (record.go_release, record.go_data_version, record.ontology_sha256) == ("2026-08-05", "releases/test", "0" * 64)
        (test,) = record.tests
        assert (test.group, test.group_kind, test.clusters, test.genes, test.annotated, test.terms_tested, test.significant) == ("NRPS", "class", 2, 4, 4, 4, 2)
        assert [(t.id, t.lead) for t in test.terms] == [("GO:0000012", True), ("GO:0000022", True)] and test.lowest == []  # adjusted 14/210 < 0.1; 25/210 is not
        assert all(t.p_adjusted < SETTINGS.alpha for t in test.terms)

    def test_a_group_with_no_term_below_alpha_keeps_its_lowest_p_values_and_none_is_called_significant(self, ontology):
        record = self._build(ontology, settings=GoSettings(0.05, 3, 2, "goslim_test", 3))
        (test,) = record.tests
        assert test.significant == 0 and test.terms == [] and test.terms_tested == 4
        assert [t.id for t in test.lowest] == ["GO:0000012", "GO:0000022", "GO:0000011"] and not any(t.lead for t in test.lowest)
        none_listed = self._build(ontology, settings=GoSettings(0.05, 3, 2, "goslim_test", 0)).tests[0]
        assert none_listed.lowest == [] and none_listed.terms_tested == 4

    def test_the_slim_counts_the_genes_that_carry_each_term_of_the_slim_in_the_clusters_and_outside_them(self, ontology):
        record = self._build(ontology)
        slim = {t.id: (t.cluster, t.rest) for t in record.slim.terms}
        assert record.slim.subset == "goslim_test"
        assert slim == {"GO:0000011": (3, 1), "GO:0000012": (3, 0), "GO:0000021": (3, 1), "GO:0000022": (3, 0)}  # B is in no slim; no root and no obsolete term ever is
        # g05 has A alone and g09 F alone, and neither lies in the group
        order = [(t.namespace, -(t.cluster + t.rest), t.id) for t in record.slim.terms]
        assert order == sorted(order)  # by aspect, then by genes (descending), then by id

    def test_without_a_group_every_gene_is_outside_a_cluster_and_nothing_is_tested(self, ontology):
        record = self._build(ontology, groups=(), kind="starship")
        assert record.tests == [] and record.reference_set == "element_genes" and record.parameters.min_genes == 2
        assert all(t.cluster == 0 for t in record.slim.terms) and {t.id: t.rest for t in record.slim.terms}["GO:0000011"] == 4

    def test_a_genome_and_a_starship_take_their_own_minimum_of_genes(self, ontology):
        assert SETTINGS.min_genes("genome") == 3 and SETTINGS.min_genes("starship") == 2
        group = GoGroup("c", "cluster", 1, frozenset({"g01", "g05", "g06"}))  # B on all three, A on two (g01 through A1, and g05), A1 on g01 alone
        genome = self._build(ontology, kind="genome", groups=(group,)).tests[0]
        starship = self._build(ontology, kind="starship", groups=(group,)).tests[0]
        assert genome.terms_tested == 1 and [(t.id, t.lead) for t in genome.terms] == [("GO:0000014", True)] and genome.lowest == []  # alone in its aspect: adjusted = 10 / 120 < 0.1
        assert starship.terms_tested == 2 and [t.id for t in starship.lowest] == ["GO:0000014", "GO:0000011"]  # by p-value: 10 / 120 and 40 / 120
        by_hand = {t.id: t for t in starship.lowest}
        assert by_hand["GO:0000014"].p == pytest.approx(10 / 120) and by_hand["GO:0000011"].p == pytest.approx(40 / 120)
        assert by_hand["GO:0000014"].p_adjusted == pytest.approx(20 / 120)  # twice its p-value, under the larger one

    def test_a_run_whose_sources_found_no_term_is_assessed_with_no_annotated_gene_and_not_not_assessed(self, ontology):
        record = build_go_terms(ontology, "genome", ["eggnog_mapper"], {}, ["g1", "g2"], [GROUP], SETTINGS)
        assert record.status == "assessed" and (record.genes, record.annotated_genes) == (2, 0) and record.rows == GoRowCounts(read={}, not_current=0, tagged=0, used=0)
        assert record.tests[0].annotated == 0 and record.tests[0].terms_tested == 0 and record.slim.terms == []

    def test_the_order_of_the_rows_changes_nothing_and_a_gene_outside_the_scope_is_no_part_of_the_reference_set(self, ontology):
        base = json.dumps(self._build(ontology).model_dump(mode="json"), sort_keys=True)
        shuffled = dict(random.Random(3).sample(sorted(TEN.items()), len(TEN)))
        assert json.dumps(self._build(ontology, rows={tag: list(reversed(rows)) for tag, rows in shuffled.items()}).model_dump(mode="json"), sort_keys=True) == base
        with_extra = {**TEN, "not-in-scope": [row("GO:0000012")]}
        record = build_go_terms(ontology, "genome", ["eggnog_mapper", "interproscan_ingest"], with_extra, {*TEN, "g11", "g12"}, [GROUP], SETTINGS)
        assert record.annotated_genes == 10 and record.tests[0].terms[0].set_size == 10

    def test_a_release_with_no_term_in_the_slim_is_not_assessed_rather_than_a_slim_of_nothing(self, ontology):
        record = self._build(ontology, settings=GoSettings(0.1, 3, 2, "goslim_nowhere", 2))
        assert record.status == "not_assessed" and "goslim_nowhere" in (record.reason or "") and record.tests == [] and record.slim is None


class TestTheGroups:
    def bgc(self, bgc_id, cls, tags):
        return SimpleNamespace(bgc_id=bgc_id, consensus_class=cls, locus_tags=tags)

    def test_a_genome_groups_the_clusters_by_class_in_the_order_the_classes_first_appear(self):
        groups = groups_of("genome", [self.bgc("B1", "PKS", ["a", "b"]), self.bgc("B2", "NRPS", ["c"]), self.bgc("B3", "PKS", ["b", "d"]), self.bgc("B4", None, ["e"])])
        assert [(g.name, g.kind, g.clusters, set(g.locus_tags)) for g in groups] == [
            ("PKS", "class", 2, {"a", "b", "d"}),
            ("NRPS", "class", 1, {"c"}),
            ("unclassified", "class", 1, {"e"}),
        ]

    def test_a_starship_groups_each_cluster_a_detector_called_and_has_no_group_when_none_did(self):
        groups = groups_of("starship", [self.bgc("B1", "PKS", ["a"]), self.bgc("B3", "NRPS", ["c"])])
        assert [(g.name, g.kind, g.clusters, set(g.locus_tags)) for g in groups] == [("B1", "cluster", 1, {"a"}), ("B3", "cluster", 1, {"c"})]
        assert groups_of("starship", []) == [] and groups_of("genome", []) == []  # T823: no BGC, no group (never a group made of the whole element)


class TestTheRecordIsTheContract:
    def test_the_settings_are_the_defaults_and_the_record_states_them(self):
        defaults = TOOL_DEFAULTS["bgc_annotate"]["go_enrichment"]
        assert defaults == {"alpha": 0.05, "min_genes_genome": 3, "min_genes_sequence": 2, "slim_subset": "goslim_yeast", "lowest_listed": 6}
        settings = GoSettings.from_defaults()
        assert (settings.alpha, settings.min_genes("genome"), settings.min_genes("starship"), settings.slim_subset) == (0.05, 3, 2, "goslim_yeast")
        assert settings.parameters("starship").model_dump() == {
            "alpha": 0.05,
            "min_genes": 2,
            "slim_subset": "goslim_yeast",
            "lowest_listed": 6,
            "test": "hypergeometric_upper_tail",
            "correction": "benjamini_hochberg_within_group_and_namespace",
        }

    def test_a_block_that_was_not_assessed_says_why_and_holds_no_count(self):
        dumped = not_assessed("genome", NO_SOURCE_REASON, SETTINGS).model_dump(mode="json")
        assert dumped["status"] == "not_assessed" and dumped["reason"] == NO_SOURCE_REASON and dumped["tests"] == [] and dumped["slim"] is None
        assert dumped["rows"] is None and dumped["genes"] is None and dumped["annotated_genes"] is None
        for broken in ({**dumped, "reason": None}, {**dumped, "rows": {"read": {}, "not_current": 0, "tagged": 0, "used": 0}}, {**dumped, "genes": 3}):
            with pytest.raises(ValueError):
                GoTermsRecord.model_validate(broken)

    def test_an_assessed_block_refuses_what_does_not_add_up(self, ontology):
        good = build_go_terms(ontology, "genome", ["eggnog_mapper"], TEN, set(TEN), [GROUP], SETTINGS).model_dump(mode="json")
        assert GoTermsRecord.model_validate(good).status == "assessed"
        breaks = [
            lambda d: d.update(reason="oops"),
            lambda d: d["rows"].update(used=d["rows"]["used"] + 1),
            lambda d: d.update(annotated_genes=d["genes"] + 1),
            lambda d: d["tests"][0].update(significant=d["tests"][0]["significant"] + 1),
            lambda d: d["tests"][0]["terms"][0].update(group_genes=99),
            lambda d: d["tests"][0]["terms"][0].update(id="GOterm"),
            lambda d: d["tests"][0]["terms"][0].update(namespace="process"),
            lambda d: d["tests"].append(copy.deepcopy(d["tests"][0])),
            lambda d: d["slim"]["terms"][0].update(cluster=0, rest=0),
            lambda d: d.update(unexpected=1),
        ]
        for mutate in breaks:
            broken = copy.deepcopy(good)
            mutate(broken)
            with pytest.raises(ValueError):
                GoTermsRecord.model_validate(broken)

    def test_the_ontology_helper_lists_the_current_terms_of_a_slim_only(self, ontology):
        assert ontology.subset_terms("goslim_test") == {"GO:0000011", "GO:0000012", "GO:0000013", "GO:0000021", "GO:0000022", "GO:0000031"}  # not the obsolete GO:0000032
        assert ontology.subset_terms("goslim_nowhere") == frozenset()


class TestInAStepRun:
    @pytest.fixture
    def registry(self):
        saved = dict(ANNOTATORS)
        ANNOTATORS.clear()
        yield ANNOTATORS
        ANNOTATORS.clear()
        ANNOTATORS.update(saved)

    def _run(self, tmp_path: Path, registry, annotators=None, *, tree=None):
        sample = tree if tree is not None else _write_tree(tmp_path)
        chosen = annotators if annotators is not None else [_go_search(registry, tmp_path)]
        for annotator in chosen:
            registry[annotator.name] = type(annotator)
        scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
        return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, chosen, cpus=2)

    def test_reconciliation_writes_the_block_from_the_rows_the_run_stamped(self, tmp_path: Path, registry):
        report = self._run(tmp_path, registry)
        block = report.metadata["reconciliation"][GO_TERMS_SUMMARY_KEY]
        record = GoTermsRecord.model_validate(block)
        assert (record.status, record.kind, record.reference_set, record.sources) == ("assessed", "genome", "cluster_genes", ["eggnog_mapper"])
        assert (record.genes, record.annotated_genes) == (5, 4)  # TST_0004 has no usable translation, so no row
        # five terms on each of four genes: two usable (GO:0016787 and the alt_id of GO:0000049, read by its primary id), two not current (obsolete, not for annotation), one tagged (compound-specific)
        assert record.rows == GoRowCounts(read={"eggnog_mapper": 20}, not_current=8, tagged=4, used=8)
        (test,) = record.tests
        assert (test.group, test.clusters, test.genes, test.annotated) == ("NRPS", 2, 5, 4)  # the two BGCs are one class
        assert test.lowest and all(t.p_adjusted == 1.0 and t.group_genes == 4 for t in test.lowest)  # every annotated gene carries them: nothing is over-represented
        slim = {t.id: t for t in record.slim.terms}
        assert slim and all(t.cluster == 4 and t.rest == 0 for t in slim.values())  # every annotated gene lies in a cluster
        assert block["method"] == GO_TERMS_METHOD and GO_TERMS_SUMMARY_KEY == "go_terms"
        assert pipeline_runner.go_terms_record(report) == block
        assert "TST_" not in json.dumps(block)  # no gene is in the block

    def test_the_block_informs_nothing_so_the_summaries_are_what_they_are_without_it(self, tmp_path: Path, registry, monkeypatch):
        with_block = self._run(tmp_path / "with", registry)
        monkeypatch.setattr(annotate_runner, "_go_terms", lambda scope, runs, rows: not_assessed("genome", "left out by the test", SETTINGS))
        without = self._run(tmp_path / "without", registry)
        assert without.metadata["reconciliation"][GO_TERMS_SUMMARY_KEY]["status"] == "not_assessed"
        assert with_block.metadata["reconciliation"][GO_TERMS_SUMMARY_KEY]["status"] == "assessed"
        assert [g.model_dump() for g in with_block.genes] == [g.model_dump() for g in without.genes]
        assert [b.model_dump() for b in with_block.bgcs] == [b.model_dump() for b in without.bgcs]
        assert with_block.reconciliation_version == without.reconciliation_version

    def test_no_module_that_decides_a_gene_reads_the_block(self):
        readers = sorted(
            path.relative_to(REPO_ROOT / "src").as_posix()
            for path in (REPO_ROOT / "src" / "funsuite_bgc_np").rglob("*.py")
            if "GO_TERMS_SUMMARY_KEY" in path.read_text(encoding="utf-8") or '"go_terms"]' in path.read_text(encoding="utf-8")
        )
        assert readers == [
            "funsuite_bgc_np/bgc_annotate/go_summary.py",
            "funsuite_bgc_np/bgc_annotate/runner.py",
            "funsuite_bgc_np/server/pipeline_runner.py",
        ]

    def test_a_run_with_no_go_source_is_not_assessed_with_that_reason(self, tmp_path: Path, registry):
        from test_annotation_virulence_families import peptidase, stand_in

        report = self._run(tmp_path, registry, [stand_in("merops", {"MWWH": [peptidase("S08")]})])
        record = GoTermsRecord.model_validate(report.metadata["reconciliation"][GO_TERMS_SUMMARY_KEY])
        assert (record.status, record.reason, record.sources) == ("not_assessed", NO_SOURCE_REASON, [])

    def test_a_source_that_failed_is_no_source(self, tmp_path: Path, registry, monkeypatch):
        monkeypatch.setenv("FUNSUITE_GO_DIR", str(tmp_path / "not-installed"))  # the annotator cannot check its GO terms: it fails, and a failed run says nothing of GO
        report = self._run(tmp_path, registry)
        assert any(run.annotator == "eggnog_mapper" and run.status == "failed" for run in report.tool_runs)
        assert report.metadata["reconciliation"][GO_TERMS_SUMMARY_KEY]["reason"] == NO_SOURCE_REASON

    def test_an_ontology_that_cannot_be_read_after_the_sources_finished_is_not_assessed_with_the_sources_named(self, tmp_path: Path, registry, monkeypatch):
        sample = _write_tree(tmp_path)
        scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
        registry["eggnog_mapper"] = StandInGoSearch

        def gone():
            raise go_ontology.GoNotInstalled("The Gene Ontology is not installed. Run 'funsuite setup --tools go'")

        monkeypatch.setattr(go_ontology, "open_installed", gone)
        record = annotate_runner._go_terms(scope, [SimpleNamespace(annotator="eggnog_mapper", status="done")], {})
        assert record.status == "not_assessed" and record.sources == ["eggnog_mapper"] and "funsuite setup --tools go" in (record.reason or "")

    def test_a_gene_prediction_input_groups_by_cluster_and_a_gene_outside_every_cluster_is_in_the_reference_set_only(self, tmp_path: Path, registry):
        sample = _write_tree(tmp_path)
        path = sample / step_reports.BGC_MINING_REPORT
        report = json.loads(path.read_text(encoding="utf-8"))
        report["metadata"] = {"input_from_step": "gene_prediction"}
        second = report["bgcs"].pop(1)  # one cluster a detector called; the genes of the other are outside every BGC (T823: there is no whole-sequence BGC)
        report["genes_outside_bgcs"] = [{**gene, "scaffold": SAMPLE} for gene in second["genes"] if gene["locus_tag"] not in {g["locus_tag"] for g in report["bgcs"][0]["genes"]}]
        path.write_text(json.dumps(report), encoding="utf-8")
        scope = load_scope(path)
        assert [b.bgc_id for b in scope.bgcs] == [BGC_1] and {b.consensus_class for b in scope.bgcs} == {"NRPS"}
        record = GoTermsRecord.model_validate(self._run(tmp_path, registry, tree=sample).metadata["reconciliation"][GO_TERMS_SUMMARY_KEY])
        assert (record.kind, record.reference_set, record.parameters.min_genes) == ("starship", "element_genes", 2)
        assert [(t.group, t.group_kind, t.clusters) for t in record.tests] == [(BGC_1, "cluster", 1)]
        # the cluster holds TST_0001 to TST_0003; TST_0005 lies outside every cluster, so it is counted as "rest" (TST_0004 has no row)
        assert {(t.cluster, t.rest) for t in record.slim.terms} == {(3, 1)}

    def test_a_gene_prediction_input_with_no_bgc_has_no_group_and_says_so_it_is_assessed_and_nothing_was_tested(self, tmp_path: Path, registry):
        sample = _write_tree(tmp_path)
        path = sample / step_reports.BGC_MINING_REPORT
        report = json.loads(path.read_text(encoding="utf-8"))
        report["metadata"] = {"input_from_step": "gene_prediction"}
        every = {g["locus_tag"]: g for bgc in report["bgcs"] for g in bgc["genes"]}
        report["bgcs"] = []
        report["genes_outside_bgcs"] = [{**gene, "scaffold": SAMPLE} for gene in every.values()]
        path.write_text(json.dumps(report), encoding="utf-8")
        record = GoTermsRecord.model_validate(self._run(tmp_path, registry, tree=sample).metadata["reconciliation"][GO_TERMS_SUMMARY_KEY])
        assert (record.status, record.kind) == ("assessed", "starship") and record.tests == []  # no group was tested: never "nothing enriched"
        assert record.annotated_genes > 0 and all(term.cluster == 0 and term.rest > 0 for term in record.slim.terms)
