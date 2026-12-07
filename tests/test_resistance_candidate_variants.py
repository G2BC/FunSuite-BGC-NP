"""The rule variants that would exclude a self-resistance candidate that is the cluster's own enzyme (``tests/benchmark/resistance_candidate_variants.py``, commands ``resistance_calibration.py variants``, ``reduce`` and ``roles``).

Synthetic records only: a handful of invented genes and BGCs, no kept run, no installed database, no annotation run. What is tested: the detector labels the two detector variants read, the
decision of each variant (excluded, kept, or not decidable from what was recorded), the panel guard, the counts crossed with the survey's classes and the documented positives, the way a role
that rests on a reference of the genome's own strain or species is told apart from an independent one, and that the commands stop loudly, naming what to do, when an input or an output path
is wrong.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
BENCHMARK = REPO / "tests" / "benchmark"
RESOURCES = REPO / "src" / "funsuite_bgc_np" / "resources"


def _load(name: str, module_name: str):
    sys.path.insert(0, str(BENCHMARK))
    spec = importlib.util.spec_from_file_location(module_name, BENCHMARK / name)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def cv():
    return _load("resistance_candidate_variants.py", "resistance_candidate_variants_module")


@pytest.fixture(scope="module")
def script():
    return _load("resistance_calibration.py", "resistance_calibration_script_for_variants")


def gene(genome="G1", tag="g1", *, functions=("other",), core=False, tailoring=False, panel="not_read", annotation=None, flagged=False, survey="no_entry", documented=None, strict=False, family="other"):
    return {
        "genome": genome, "locus_tag": tag, "flagged": flagged, "survey": survey, "documented": documented, "strict": strict, "family": family,
        "detector": {"functions": list(functions), "is_core": core, "is_tailoring": tailoring}, "panel_status": panel, "annotation": annotation,
    }


def annotated(role, independent="same", *, enzyme_class=False, ec=()):
    return {"role": role, "role_independent": role if independent == "same" else independent, "enzyme_class": enzyme_class, "protein_class": None, "ec": list(ec)}


# --------------------------------------------------------------------------- what the detectors say of a gene


class TestDetectorLabels:
    def test_a_gene_no_bgc_lists_has_no_labels(self, cv):
        assert cv.detector_labels([]) is None

    def test_the_labels_of_every_listing_are_combined(self, cv):
        labels = cv.detector_labels([{"function": "other", "is_core": False, "is_tailoring": False}, {"function": "biosynthetic-additional", "is_core": False, "is_tailoring": True}])
        assert labels == {"functions": ["biosynthetic-additional", "other"], "is_core": False, "is_tailoring": True}

    def test_the_rows_of_a_report_are_by_locus_tag(self, cv):
        bgcs = [{"genes": [{"locus_tag": "a", "function": "biosynthetic", "is_core": True}, {"locus_tag": "b", "function": "other"}]}, {"genes": [{"locus_tag": "b", "function": "regulatory"}]}]
        rows = cv.detector_label_rows(bgcs)
        assert rows["a"]["is_core"] is True
        assert rows["b"]["functions"] == ["other", "regulatory"]


# --------------------------------------------------------------------------- the detector variants


class TestDetectorVariants:
    @pytest.mark.parametrize(
        ("kwargs", "d", "d_core"),
        [
            ({"functions": ("other",)}, False, False),
            ({"functions": ("transport",)}, False, False),
            ({"functions": ("regulatory",)}, False, False),
            ({"functions": ("biosynthetic-additional",)}, True, False),
            ({"functions": ("biosynthetic",), "core": True}, True, True),
            ({"functions": ("other",), "tailoring": True}, True, False),
            ({"functions": ("other",), "core": True}, True, True),
        ],
    )
    def test_each_label_of_the_gene_decides_the_two_variants(self, cv, kwargs, d, d_core):
        assert cv.decide("D", gene(**kwargs)) is d
        assert cv.decide("D-core", gene(**kwargs)) is d_core

    def test_a_gene_no_bgc_lists_is_undecided_never_kept(self, cv):
        row = gene()
        row["detector"] = None
        assert cv.decide("D", row) is None
        assert cv.decide("D-core", row) is None

    def test_the_documented_additional_label_is_excluded_by_d_and_kept_by_the_core_call_only_variant(self, cv):
        hmgcr = gene(functions=("biosynthetic-additional",), documented="HMGCR/lovastatin")
        assert cv.decide("D", hmgcr) is True
        assert cv.decide("D-core", hmgcr) is False

    def test_a_variant_that_is_not_defined_is_refused(self, cv):
        with pytest.raises(ValueError, match="unknown variant"):
            cv.decide("D-everything", gene())


# --------------------------------------------------------------------------- the role variants


class TestRoleVariants:
    def test_a_gene_the_annotation_did_not_read_is_undecided(self, cv):
        for variant in ("R-independent", "R-reference", "E"):
            assert cv.decide(variant, gene()) is None

    def test_an_independent_biosynthetic_role_is_excluded_and_is_not_a_reference_role(self, cv):
        row = gene(annotation=annotated("tailoring"))
        assert cv.decide("R-independent", row) is True
        assert cv.decide("R-reference", row) is False

    def test_a_role_that_exists_only_through_a_reference_of_the_genomes_own_species_is_the_reference_variants(self, cv):
        row = gene(annotation=annotated("tailoring", independent="unknown_conserved"))
        assert cv.decide("R-independent", row) is False
        assert cv.decide("R-reference", row) is True

    @pytest.mark.parametrize("role", ["other_enzymatic", "unknown_conserved", "unknown", "transport", "resistance_immunity", "housekeeping_likely", "regulation"])
    def test_a_role_that_is_not_biosynthetic_excludes_nothing(self, cv, role):
        row = gene(annotation=annotated(role))
        assert cv.decide("R-independent", row) is False
        assert cv.decide("R-reference", row) is False

    @pytest.mark.parametrize("role", ["scaffold_biosynthesis", "tailoring", "precursor_biosynthesis"])
    def test_the_three_biosynthetic_roles_are_the_ones_that_count(self, cv, role):
        assert cv.decide("R-independent", gene(annotation=annotated(role))) is True

    def test_a_gene_whose_independence_was_not_assessed_is_undecided_by_both_role_variants(self, cv):
        row = gene(annotation=annotated("tailoring", independent=None))
        assert cv.decide("R-independent", row) is None
        assert cv.decide("R-reference", row) is None

    def test_the_two_role_variants_never_exclude_the_same_gene(self, cv):
        for role in ("tailoring", "unknown"):
            for independent in ("tailoring", "unknown", "scaffold_biosynthesis"):
                row = gene(annotation=annotated(role, independent=independent))
                assert not (cv.decide("R-independent", row) and cv.decide("R-reference", row))

    def test_the_enzyme_control_reads_the_class_and_the_accepted_ec(self, cv):
        assert cv.decide("E", gene(annotation=annotated("unknown", enzyme_class=True))) is True
        assert cv.decide("E", gene(annotation=annotated("unknown", ec=["EC:1.1.1.-"]))) is True
        assert cv.decide("E", gene(annotation=annotated("unknown"))) is False


# --------------------------------------------------------------------------- the panel guard


class TestPanelGuard:
    def test_a_matched_panel_keeps_a_gene_a_variant_excludes(self, cv):
        row = gene(functions=("biosynthetic-additional",), panel="matched")
        assert cv.decide("D", row) is True
        assert cv.decide("D", row, plus_panel=True) is False

    def test_a_panel_that_matched_nothing_leaves_the_exclusion(self, cv):
        row = gene(functions=("biosynthetic-additional",), panel="no_match")
        assert cv.decide("D", row, plus_panel=True) is True

    def test_a_panel_that_was_not_read_leaves_an_excluded_gene_undecided_never_kept_or_removed(self, cv):
        row = gene(functions=("biosynthetic-additional",), panel="not_read")
        assert cv.decide("D", row, plus_panel=True) is None

    def test_the_guard_changes_nothing_for_a_gene_the_variant_keeps(self, cv):
        row = gene(panel="not_read")
        assert cv.decide("D", row, plus_panel=True) is False


# --------------------------------------------------------------------------- the survey's class of a candidate


def swissprot_entry(kind, grade=None, leans=None):
    return {"state": "entry", "verdict": {"kind": kind, "grade": grade, "leans": leans}}


class TestSurveyClass:
    @pytest.mark.parametrize(
        ("row", "expected"),
        [
            (None, "no_entry"),
            ({"state": "homologue_only", "verdict": None}, "no_entry"),
            ({"state": "entry", "verdict": None}, "no_entry"),
            (swissprot_entry("error", "stated"), "stated_error"),
            (swissprot_entry("confirmation", "stated"), "confirmation"),
            (swissprot_entry("undetermined", "hedged", "error"), "hedged_error"),
            (swissprot_entry("undetermined", "hedged", "confirmation"), "hedged_confirmation"),
            (swissprot_entry("undetermined", "membership_only", "error"), "membership_only_error"),
            (swissprot_entry("undetermined"), "other_entry"),
        ],
    )
    def test_the_grade_decides_the_class(self, cv, row, expected):
        assert cv.survey_class(row) == expected


# --------------------------------------------------------------------------- the counts


def population(cv):
    return [
        gene("G1", "err", functions=("other",), survey="stated_error", flagged=True, annotation=annotated("tailoring", independent="unknown_conserved")),
        gene("G1", "conf", functions=("other",), survey="confirmation", flagged=True, documented="PROTEASOME/fellutamide", strict=True, annotation=annotated("unknown", enzyme_class=True)),
        gene("G1", "hmgcr", functions=("biosynthetic-additional",), survey="other_entry", flagged=True, documented="HMGCR/lovastatin", strict=True, panel="matched"),
        gene("G2", "plain", functions=("biosynthetic-additional",), survey="no_entry", family="transporter"),
        gene("G2", "other", functions=("other",), survey="no_entry"),
    ]


class TestTally:
    def test_a_variant_leaves_the_rest_and_says_which_graded_genes_it_removes(self, cv):
        t = cv.tally(population(cv), "D")
        assert (t["candidates"], t["decided"], t["excluded"], t["left"]) == (5, 5, 2, 3)
        assert t["removed_by_survey_class"]["other_entry"] == ["G1|hmgcr"]
        assert t["removed_by_survey_class"]["no_entry"] == ["G2|plain"]
        assert t["removed_by_survey_class"]["stated_error"] == []
        assert t["left_by_genome"] == {"G1": 2, "G2": 1}
        assert t["flagged_left"] == ["G1|conf", "G1|err"]
        assert t["flagged_excluded"] == ["G1|hmgcr"]

    def test_the_documented_positives_that_stay_and_those_that_go_are_listed(self, cv):
        t = cv.tally(population(cv), "D")
        assert t["documented_kept"] == ["G1|conf"]
        assert t["documented_excluded"] == ["G1|hmgcr"]
        assert t["documented"]["G1|conf"]["strict"] is True

    def test_the_families_of_the_removed_genes_are_counted(self, cv):
        t = cv.tally(population(cv), "D")
        assert t["removed_families"] == {"other": 1, "transporter": 1}

    def test_a_variant_a_gene_cannot_decide_counts_it_apart(self, cv):
        t = cv.tally(population(cv), "R-independent")
        assert (t["decided"], t["undecided"]) == (2, 3)
        assert t["excluded"] == 0
        assert t["documented_undecided"] == ["G1|hmgcr"]

    def test_the_two_role_variants_are_counted_apart(self, cv):
        independent = cv.tally(population(cv), "R-independent")
        reference = cv.tally(population(cv), "R-reference")
        assert independent["removed_by_survey_class"]["stated_error"] == []
        assert reference["removed_by_survey_class"]["stated_error"] == ["G1|err"]

    def test_the_panel_guard_keeps_the_matched_documented_gene(self, cv):
        t = cv.tally(population(cv), "D", plus_panel=True)
        assert "G1|hmgcr" in t["documented_kept"]
        assert (t["excluded"], t["undecided"]) == (0, 1)  # the other gene D excludes had no panel read

    def test_the_variants_are_listed_in_the_order_they_are_printed_and_the_added_one_is_marked(self, cv):
        assert list(cv.VARIANTS) == ["D", "D-core", "R-independent", "R-reference", "E"]
        assert [name for name, spec in cv.VARIANTS.items() if spec["added"]] == ["D-core"]


class TestDocumentedGenes:
    def test_the_documented_genes_among_the_candidates_with_the_strict_recalls(self, cv):
        record = {
            "cases": [
                {"case": "A/x", "genome": "G1", "target_tags": ["t1", "t1"], "stage": "candidate"},
                {"case": "B/y", "genome": "G1", "target_tags": ["t2"], "stage": "locus_not_found"},
                {"case": "C/z", "genome": "G2", "target_tags": ["t3"], "stage": "not_a_marker_match"},
                {"case": "D/w", "genome": None, "stage": "not_measurable"},
            ]
        }
        found = cv.documented_genes(record, ["G1|t1", "G1|t2"])
        assert found == {"G1|t1": {"case": "A/x", "strict": True}, "G1|t2": {"case": "B/y", "strict": False}}


# --------------------------------------------------------------------------- the commands


def variants_args(tmp_path, **kwargs):
    base = {"work": tmp_path / "work", "survey": tmp_path / "survey.json", "roles": None, "json": None, "write_record": False, "threads": 1}
    base.update(kwargs)
    return argparse.Namespace(**base)


class TestCommand:
    def test_a_work_directory_with_no_runs_stops_naming_it(self, script, tmp_path):
        with pytest.raises(SystemExit, match="holds no runs/"):
            script.cmd_variants(variants_args(tmp_path))

    def test_a_missing_survey_says_how_to_make_it(self, script, tmp_path):
        (tmp_path / "work" / "runs").mkdir(parents=True)
        with pytest.raises(SystemExit, match="survey --work"):
            script.cmd_variants(variants_args(tmp_path))

    def test_the_json_is_refused_inside_the_packages_resources_and_inside_the_kept_work_directory(self, script, tmp_path):
        (tmp_path / "work" / "runs").mkdir(parents=True)
        (tmp_path / "survey.json").write_text(json.dumps({"genes": [], "flagged": 0}), encoding="utf-8")
        for target in (RESOURCES / "resistance" / "variants.json", tmp_path / "work" / "variants.json"):
            with pytest.raises(SystemExit, match="write no record there"):
                script.cmd_variants(variants_args(tmp_path, json=target))

    def test_reduce_refuses_an_output_that_overlaps_the_kept_work_directory(self, script, tmp_path):
        (tmp_path / "work" / "runs").mkdir(parents=True)
        for out in (tmp_path / "work", tmp_path / "work" / "reduced", tmp_path):
            with pytest.raises(SystemExit, match="overlap"):
                script.cmd_reduce(argparse.Namespace(work=tmp_path / "work", out=out, cluster=None, all_bgcs=False))

    def test_reduce_refuses_a_cluster_the_kept_report_does_not_hold(self, script, tmp_path):
        run = tmp_path / "work" / "runs" / "GX" / "c_step1_bgc_mining"
        run.mkdir(parents=True)
        (run / "bgc_mining.json").write_text(json.dumps({"bgcs": [{"consolidated_id": "BGC_1", "genes": []}]}), encoding="utf-8")
        with pytest.raises(SystemExit, match="BGC_9 is not a BGC"):
            script.cmd_reduce(argparse.Namespace(work=tmp_path / "work", out=tmp_path / "out", cluster=["GX=BGC_9"], all_bgcs=False))

    def test_reduce_keeps_only_the_named_clusters_and_leaves_the_kept_run_alone(self, script, tmp_path):
        run = tmp_path / "work" / "runs" / "GX"
        (run / "c_step1_bgc_mining").mkdir(parents=True)
        (run / "a_input").mkdir()
        report = {"total_consolidated_bgcs": 2, "bgcs": [{"consolidated_id": "BGC_1", "genes": [{"locus_tag": "a"}]}, {"consolidated_id": "BGC_2", "genes": [{"locus_tag": "b"}, {"locus_tag": "c"}]}]}
        (run / "c_step1_bgc_mining" / "bgc_mining.json").write_text(json.dumps(report), encoding="utf-8")
        before = (run / "c_step1_bgc_mining" / "bgc_mining.json").read_bytes()
        script.cmd_reduce(argparse.Namespace(work=tmp_path / "work", out=tmp_path / "out", cluster=["GX=BGC_2"], all_bgcs=False))
        reduced = json.loads((tmp_path / "out" / "GX" / "c_step1_bgc_mining" / "bgc_mining.json").read_text(encoding="utf-8"))
        assert [b["consolidated_id"] for b in reduced["bgcs"]] == ["BGC_2"]
        assert reduced["total_consolidated_bgcs"] == 1
        assert (run / "c_step1_bgc_mining" / "bgc_mining.json").read_bytes() == before

    def test_reduce_can_keep_every_bgc_of_every_kept_run_and_not_together_with_a_named_cluster(self, script, tmp_path):
        for genome, ids in (("GX", ["BGC_1", "BGC_2"]), ("GY", ["BGC_7"])):
            run = tmp_path / "work" / "runs" / genome / "c_step1_bgc_mining"
            run.mkdir(parents=True)
            (run / "bgc_mining.json").write_text(json.dumps({"bgcs": [{"consolidated_id": i, "genes": [{"locus_tag": i}]} for i in ids]}), encoding="utf-8")
        with pytest.raises(SystemExit, match="exclude each other"):
            script.cmd_reduce(argparse.Namespace(work=tmp_path / "work", out=tmp_path / "out0", cluster=["GX=BGC_1"], all_bgcs=True))
        script.cmd_reduce(argparse.Namespace(work=tmp_path / "work", out=tmp_path / "out", cluster=None, all_bgcs=True))
        kept = {genome: [b["consolidated_id"] for b in json.loads((tmp_path / "out" / genome / "c_step1_bgc_mining" / "bgc_mining.json").read_text(encoding="utf-8"))["bgcs"]] for genome in ("GX", "GY")}
        assert kept == {"GX": ["BGC_1", "BGC_2"], "GY": ["BGC_7"]}

    def test_the_clusters_reduce_keeps_by_default_are_the_ones_of_the_graded_genes(self, script):
        assert set(script.KNOWN_CLUSTERS) == {"GCF_000011425.1", "GCA_000150145.1", "GCF_000149615.1", "GCF_028827555.1", "GCF_000240135.3"}
        assert {name for clusters in script.KNOWN_CLUSTERS.values() for name in clusters.values()} >= {"aspercryptin", "fellutamide B", "gliotoxin", "lovastatin", "mycophenolic acid"}


# --------------------------------------------------------------------------- the independence of a gene's role


class Row:
    def __init__(self, feature_type="ref_hit", level_hint="E3", **qualifiers):
        self.feature_type, self.level_hint, self.qualifiers = feature_type, level_hint, qualifiers


class TestIndependence:
    def test_a_hit_whose_taxon_relation_is_recorded_leaves_the_gene_assessable(self, script):
        assert script.independence_not_assessed({"a": Row(taxon_relation="R3"), "b": Row(taxon_relation="R1", non_independent=True)}) is False

    def test_a_hit_that_can_inform_a_level_and_has_no_relation_makes_the_gene_not_assessable(self, script):
        assert script.independence_not_assessed({"a": Row(taxon_relation="not_assessed")}) is True
        assert script.independence_not_assessed({"a": Row()}) is True

    def test_a_support_only_hit_or_a_row_of_another_type_does_not(self, script):
        assert script.independence_not_assessed({"a": Row(level_hint="E4"), "b": Row("domain", "E3")}) is False

    def test_a_gene_with_no_reference_row_is_assessable(self, script):
        assert script.independence_not_assessed({}) is False


class TestRolesCommand:
    def test_a_folder_with_no_annotated_tree_stops_naming_the_commands_to_run(self, script, tmp_path):
        (tmp_path / "reduced" / "GX").mkdir(parents=True)
        with pytest.raises(SystemExit, match="holds no annotated tree"):
            script.cmd_roles(argparse.Namespace(reduced=tmp_path / "reduced", json=None, interproscan_from=None))

    def test_a_missing_folder_stops_the_same_way(self, script, tmp_path):
        with pytest.raises(SystemExit, match="reduce"):
            script.cmd_roles(argparse.Namespace(reduced=tmp_path / "nowhere", json=None, interproscan_from=None))

    def test_the_json_is_refused_inside_the_packages_resources(self, script, tmp_path):
        with pytest.raises(SystemExit, match="write no record there"):
            script.cmd_roles(argparse.Namespace(reduced=tmp_path, json=RESOURCES / "resistance" / "roles.json", interproscan_from=None))


class TestRoleBasis:
    @pytest.mark.parametrize(
        ("summary", "expected"),
        [
            ("Tailoring (E3). Class: cytochrome P450. Role from the class cytochrome P450. 3 support item(s).", "class"),
            ("Scaffold biosynthesis (E3). Role from the core call antiSMASH:NRPS. 20 support item(s).", "core_call"),
            ("Tailoring (E1). Role from the characterized reference swissprot_fungi:E9R9Y3 (gliK), whose entry states membership.", "characterized_reference"),
            ("Tailoring (E3). Role from the syntenic ortholog of a curated cluster gene.", "syntenic_ortholog"),
            ("Other cellular (E3). Role from the KofamScan ortholog K29019 (x).", "kofamscan_ortholog"),
            ("Housekeeping likely (E3). Role from P4: a primary-metabolism KEGG ortholog.", "p4_housekeeping"),
            ("Other enzymatic (E3). Role from enzyme evidence with no role-giving class (P20): an accepted EC number EC:1.1.1.34.", "enzyme_evidence"),
            ("Unknown, conserved (E4). Role from no role-giving class: family, orthology or support evidence only.", "no_role_giving_class"),
            ("Unknown (E5): no row of the 10 annotator(s) that ran informs a role or a level.", "none"),
            ("Something else entirely.", "other"),
            (None, "other"),
        ],
    )
    def test_the_sentence_that_gives_the_role_names_what_gave_it(self, cv, summary, expected):
        assert cv.role_basis(summary) == expected
