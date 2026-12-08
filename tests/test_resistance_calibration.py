"""T696 (board decision 79; the T282 pattern): the calibration of the resistance submodule, its records and the release gate.

``tests/benchmark/resistance_calibration.py`` (a maintainer script) measures; ``bgc_annotate/resistance_calibration.py`` holds the statistics, the rules and the layout of the records;
``resources/resistance/*.json`` are the records, ``calibration_panel.yaml`` the genome panel and ``calibration_panel_review.yaml`` its review, bound to the panel's sha256. What is tested here, with SYNTHETIC data only (no search is repeated):

* the statistics and rules (the decoy counts, the stages of a documented pair, the recall, the family assignment and the dominance rule, the boundary grid, the statement);
* the records as records: their layout, that every one names the panel it rests on (by sha256), that the numbers the constants and the statement quote are the records' own, and that the
  rules reproduce the records' conclusions from their own counts;
* **the release gate**: ``policies.P6.release_gate`` lists exactly the records the package holds (date, source, sha256), the gate is closed while the error rate of measurement 1 is not approved
  and while a measurement of 1, 2 or 3 is missing, an approval names the CURRENT record and statement, a policies file that weakens the gate is refused, the run's record carries the gate
  state, and none of it changes a role (T694's contract tests stay the guarantee of that).
"""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest
import yaml

from funsuite_bgc_np.bgc_annotate import reconcile as rc
from funsuite_bgc_np.bgc_annotate import resistance_calibration as cal
from funsuite_bgc_np.defaults import TOOL_DEFAULTS

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_resistance_block import block_run, r2_row  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "tests" / "benchmark" / "resistance_calibration.py"
RESOURCES = REPO / "src" / "funsuite_bgc_np" / "resources"
REPORT = REPO / "docs" / "benchmarks" / "resistance_calibration.md"


@pytest.fixture(scope="module")
def script():
    sys.path.insert(0, str(SCRIPT.parent))
    spec = importlib.util.spec_from_file_location("resistance_calibration_script", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def records():
    return {m: cal.load_record(m) for m in cal.MEASUREMENTS}


@pytest.fixture(scope="module")
def gate():
    return yaml.safe_load((RESOURCES / "annotation_policies.yaml").read_text())["policies"]["P6"]["release_gate"]


# --------------------------------------------------------------------------- the rules


class TestTheRules:
    def test_decoy_counts_separates_errors_other_functions_and_the_uncurated(self):
        flagged = [{"categories": ["Tailoring"]}, {"categories": ["Regulation"]}, {"categories": []}, {"categories": []}, {"categories": ["Precursor biosynthesis", "Transport"]}]
        counts = cal.decoy_counts(flagged)
        assert (counts["flagged"], counts["errors"], counts["curated_other"], counts["uncurated"], counts["curated"]) == (5, 2, 1, 2, 3)
        assert counts["error_rate_floor"]["rate"] == 0.4 and counts["error_rate_among_curated"]["rate"] == pytest.approx(0.6667, abs=1e-4)
        assert counts["error_rate_floor"]["wilson95"][0] < 0.4 < counts["error_rate_floor"]["wilson95"][1]
        empty = cal.decoy_counts([])
        assert empty["error_rate_floor"]["rate"] is None and empty["error_rate_floor"]["wilson95"] == [0.0, 1.0]

    def test_a_curated_resistance_function_is_no_error(self):
        assert cal.decoy_counts([{"categories": [cal.RESISTANCE_CATEGORY]}])["errors"] == 0

    @pytest.mark.parametrize(
        "kwargs,stage",
        [
            (dict(genome=False, locus_found=False, target_found=False, marker=False, outside_copies=0), cal.NOT_MEASURABLE),
            (dict(genome=True, locus_found=False, target_found=False, marker=False, outside_copies=0), cal.LOCUS_NOT_FOUND),
            (dict(genome=True, locus_found=True, target_found=False, marker=False, outside_copies=0), cal.TARGET_NOT_FOUND),
            (dict(genome=True, locus_found=True, target_found=True, marker=False, outside_copies=3), cal.NOT_A_MARKER),
            (dict(genome=True, locus_found=True, target_found=True, marker=True, outside_copies=0), cal.COLOCATION_ONLY),
            (dict(genome=True, locus_found=True, target_found=True, marker=True, outside_copies=1), cal.CANDIDATE),
        ],
    )
    def test_the_stage_a_documented_gene_reaches(self, kwargs, stage):
        assert cal.stage_of(min_outside_copies=1, **kwargs) == stage

    def test_a_case_that_could_not_be_measured_is_no_miss(self):
        summary = cal.recall_summary([cal.NOT_MEASURABLE] * 9 + [cal.CANDIDATE, cal.CANDIDATE, cal.NOT_A_MARKER, cal.NOT_A_MARKER, cal.NOT_A_MARKER])
        assert summary["cases"] == 14 and summary["measured"] == 5
        assert summary["strict_recall"]["k"] == 2 and summary["strict_recall"]["n"] == 5 and summary["strict_recall"]["rate"] == 0.4
        assert summary["fires_given_reachable"]["n"] == 2
        assert summary["funarts_strict_recall"] == {"hits": 2, "controls": 13, "rate": 0.1538}

    def test_the_family_of_a_candidate_comes_from_its_descriptions(self):
        assert cal.family_of("Cytochrome P450", "sterol 14-alpha demethylase Cyp51A") == "CYP51"
        assert cal.family_of("hydroxymethylglutaryl-CoA lyase", None) == cal.OTHER_FAMILY  # a lyase is no reductase
        assert cal.family_of("HMG-CoA reductase", None) == "HMGCR" and cal.family_of("reductase", "3-hydroxy-3-methylglutaryl-coenzyme A reductase") == "HMGCR"
        assert cal.family_of("ABC transporter", "x") == "transporter" and cal.family_of("Major facilitator superfamily domain", None) == "transporter"
        assert cal.family_of("succinate dehydrogenase", "iron-sulfur protein") == "SDH"
        assert cal.family_of(None, None) == cal.OTHER_FAMILY

    def test_the_review_families_dominate_only_above_a_majority(self):
        assert cal.dominance({"transporter": 5, "HMGCR": 1, "other": 6})["suppression_needed"] is False  # 50 %, not more
        assert cal.dominance({"transporter": 5, "CYP51": 2, "other": 6})["suppression_needed"] is True
        assert cal.dominance({"other": 9})["suppression_needed"] is False and cal.dominance({})["suppression_needed"] is False

    def test_the_boundary_grid_counts_the_candidates_near_an_edge(self):
        grid = cal.boundary_sensitivity([0, 500, 4_000, 15_000, None])["grid"]
        assert [(row["within_bp"], row["near"], row["remaining_if_excluded"]) for row in grid] == [(0, 1, 3), (1_000, 2, 2), (5_000, 3, 1), (10_000, 3, 1), (20_000, 4, 0)]
        assert cal.boundary_sensitivity([None])["with_distance"] == 0


# --------------------------------------------------------------------------- the records


class TestTheRecords:
    def test_every_measurement_has_a_valid_record_that_names_its_script_and_panel(self, records):
        assert all(records[m] is not None for m in cal.MEASUREMENTS), "a measurement of T696 has no record: run it and record it in policies.P6.release_gate.recorded"
        for measurement, record in records.items():
            assert record["script"] == "tests/benchmark/resistance_calibration.py"
            assert record["measured_on"] == TOOL_DEFAULTS["self_resistance"]["calibration"]["measured_on"], "the six records are one measurement: make them together"
            assert record["panel_sha256"] == cal.panel_sha256(), f"measurement {measurement} rests on another panel than the committed one"
            assert record["method"] == cal.METHOD

    def test_a_malformed_record_is_refused(self, records):
        raw = json.dumps(records[cal.M3])
        for broken in (raw.replace('"format": "1"', '"format": "2"'), raw.replace(cal.METHOD, "x"), raw.replace('"measurement": "3"', '"measurement": "4"'), "not json"):
            with pytest.raises(cal.CalibrationError):
                cal.parse_record(broken, cal.M3)
        without = dict(records[cal.M3])
        del without["panel_sha256"]
        with pytest.raises(cal.CalibrationError):
            cal.parse_record(json.dumps(without), cal.M3)

    def test_the_panel_is_reviewed_never_af293_and_covers_the_classes(self):
        panel = yaml.safe_load(cal.panel_bytes())
        # the panel file keeps the bytes the six records name (its own status still reads as proposed); the review is bound to those bytes
        assert panel["curation_status"] == "proposed"
        review = cal.panel_review()
        assert review["curation_status"] == "reviewed" and review["panel_sha256"] == cal.panel_sha256(), "the panel changed after its review: review it again"
        assert review["panel_file"] == cal.PANEL_FILE and review["reviewed_on"] and review["finding"]
        held_out = {"GCF_000011425.1", "GCF_000149615.1", "GCF_000226395.1", "GCF_000240135.3", "GCF_000143535.2"}  # the five used held-out genomes
        assert held_out <= {g["accession"] for g in panel["genomes"]} and set(review["held_out_genomes_in_panel"]) == held_out
        accessions = [g["accession"] for g in panel["genomes"]]
        assert "GCF_000002655.1" not in accessions and "Af293" not in json.dumps(panel["genomes"]).replace("NOT Af293", "")
        assert {g["class"] for g in panel["genomes"]} == {"Eurotiomycetes", "Sordariomycetes", "Dothideomycetes", "Leotiomycetes"}
        for genome in panel["genomes"]:
            assert genome["download"]["md5"] and genome["download"]["sha256"] and genome["busco_dataset"].endswith("_odb12.2") and genome["why"]
            assert genome["busco_dataset"] == f"{genome['class'].lower()}_odb12.2"
        assert any(g["accession"] == "GCA_000150145.1" and "m5" in g["roles"] for g in panel["genomes"])

    def test_the_genomes_the_records_rest_on_are_the_ones_the_panel_says_were_run(self, records):
        panel = yaml.safe_load(cal.panel_bytes())["genomes"]
        run = {g["accession"] for g in panel if g["run_in_t696"]}
        assert {g["accession"] for g in records[cal.M3]["by_genome"]} == run
        assert {g["accession"] for g in records[cal.M6]["by_genome"]} == {g["accession"] for g in panel if "m6" in g["roles"] and g["run_in_t696"]}
        assert run == {g["accession"] for g in panel}, "the whole panel was run: a genome left out is said so in the panel file and the report"
        assert {g["class"] for g in records[cal.M3]["by_genome"]} == {"Eurotiomycetes", "Sordariomycetes", "Dothideomycetes", "Leotiomycetes"}

    def test_measurement_1_is_reproduced_from_its_own_counts(self, records):
        record = records[cal.M1]
        flagged = record["b_whole_criterion"]["flagged_genes"]
        counts = cal.decoy_counts(flagged)
        for key in ("flagged", "errors", "curated_other", "uncurated", "error_rate_floor", "error_rate_among_curated"):
            assert record["headline"][key] == counts[key], key
        assert cal.error_statement(record) == record["statement"]
        assert record["a_marker_match_half"]["entries"] == 426  # the 427th Ascomycota entry has no protein in refhits
        # the honest reading, pinned: MIBiG curates a function for a few genes only, so the criterion's error cannot be stated from it
        assert record["a_marker_match_half"]["proteins_with_a_curated_function"] < 0.05 * record["a_marker_match_half"]["proteins"]
        assert record["headline"]["uncurated"] == record["headline"]["flagged"] and record["headline"]["curated"] == 0

    def test_measurement_2_is_reproduced_and_the_number_to_beat_is_funarts_strict_recall(self, records, script):
        record = records[cal.M2]
        # the record is the measurement of its own day: the panel gained the chlorflavonin case afterwards, and the six records are one dated measurement, so the record still holds 14
        assert len(record["cases"]) == 14
        panel = yaml.safe_load((RESOURCES / "resistance" / "self_resistance_targets.yaml").read_text())
        in_panel = {(f["id"], c["compound"]) for f in panel["families"] for c in f["cases"]}
        measured = {(c["family"], c["compound"]) for c in record["cases"]}
        assert measured <= in_panel and in_panel - measured == {("ALS", "chlorflavonin")}
        assert next(c for c in script.CASES if c["compound"] == "chlorflavonin")["genome"] is None  # a re-run can only record it as not measurable
        assert cal.recall_summary([c["stage"] for c in record["cases"]]) == record["summary"]
        by_name = {c["case"]: c["stage"] for c in record["cases"]}
        assert by_name["PROTEASOME_BETA/fellutamide B"] == cal.CANDIDATE and by_name["HMGCR/lovastatin"] == cal.CANDIDATE
        assert by_name["DHAD/aspterric acid"] == cal.NOT_A_MARKER  # the criterion cannot reach a gene that is no conserved single-copy marker
        without_genome = {c["case"] for c in record["cases"] if c["genome"] is None}
        assert without_genome == {c["case"] for c in record["cases"] if c["stage"] == cal.NOT_MEASURABLE}
        assert record["summary"]["by_stage"][cal.NOT_MEASURABLE] == len(without_genome) == 5 and record["summary"]["measured"] == 6
        for case in record["cases"]:
            if case["stage"] == cal.NOT_MEASURABLE:
                assert case["reason"], "a case that was not measured says why"
        # mycophenolic acid: the pipeline's own reading flags the producer's IMP dehydrogenase, but the curated cluster maps at under 60 % in another strain, so the strict recall does not count it
        impdh = next(c for c in record["cases"] if c["family"] == "IMPDH")
        assert impdh["stage"] == cal.LOCUS_NOT_FOUND and all("self_resistance_candidate" in p["annotator_rows"] for p in impdh["pipeline"])

    def test_the_cases_are_the_panels_documented_pairs(self, script):
        panel = yaml.safe_load((RESOURCES / "resistance" / "self_resistance_targets.yaml").read_text())
        expected = sorted((f["id"], c["compound"]) for f in panel["families"] for c in f["cases"])
        assert len(script.CASES) == 15
        assert sorted((c["family"], c["compound"]) for c in script.CASES) == expected

    def test_measurement_3_reproduces_its_dominance_and_the_variants_it_quotes(self, records):
        record = records[cal.M3]
        assert cal.dominance(record["families"]) == record["dominance"]
        assert sum(record["families"].values()) == record["pooled"]["candidate_genes"] == len(record["candidates"])
        variants = {v["name"]: v["candidates_total"] for v in record["rule_variants"]}
        assert variants["current"] == record["pooled"]["candidate_genes"]
        # the numbers TOOL_DEFAULTS quotes in its findings are the record's
        quoted = TOOL_DEFAULTS["self_resistance"]["calibration"]
        current = variants["current"]
        assert f"{current} to {variants['min_outside_copies_2']} candidates" in quoted["min_outside_copies"]["finding"]
        assert f"({current} to {variants['count_fragmented_matches']})" in quoted["count_fragmented_matches"]["finding"]
        assert f"{variants['top_fraction_0.85']} of {current} candidates" in quoted["top_fraction_filter"]["finding"]
        review = round(100 * record["dominance"]["review_families_share"])
        assert f"{review} % of the {current} candidates" in quoted["family_suppression"]["finding"]
        assert record["dominance"]["suppression_needed"] is False and quoted["family_suppression"]["built"] is False

    def test_measurement_4_says_where_the_candidates_lie(self, records):
        m3, m4 = records[cal.M3], records[cal.M4]
        assert cal.boundary_sensitivity([c["boundary_distance_bp"] for c in m3["candidates"]]) == m4["pooled"]
        assert m4["core_extent"]["inside_core_extent"] + m4["core_extent"]["outside_core_extent"] == m4["core_extent"]["candidates_with_a_recorded_core"] == len(m3["candidates"])

    def test_measurement_5_inspects_the_clinical_markers_it_finds_flagged(self, records):
        record = records[cal.M5]
        assert record["genome"] == "GCA_000150145.1"  # A1163, never Af293
        flagged = [m for m in record["markers"] if m["status"] == "candidate"]
        assert [m["marker"] for m in flagged] == record["overlap"]["flagged"]
        assert record["overlap"]["markers_listed_by_card"] == 8
        cob = next(m for m in record["markers"] if m["marker"] == "cytochrome b")
        assert cob["status"] == "not_in_proteome"

    def test_measurement_6_counts_both_sets(self, records):
        record = records[cal.M6]
        assert record["pooled"]["ascomycota_set_candidates"] == sum(g["ascomycota_set_candidates"] for g in record["by_genome"])
        assert all(g["in_both"] + g["only_class_set"] == g["class_set_candidates"] and g["in_both"] + g["only_ascomycota_set"] == g["ascomycota_set_candidates"] for g in record["by_genome"])

    def test_every_constant_that_names_a_measurement_names_a_recorded_one(self):
        quoted = TOOL_DEFAULTS["self_resistance"]["calibration"]
        recorded = set(cal.recorded_measurements())
        assert quoted["measured_on"] == {r["measured_on"] for r in (cal.load_record(m) for m in cal.MEASUREMENTS)}.pop()
        for name, entry in quoted.items():
            if isinstance(entry, dict):
                assert set(entry["measurements"]) <= recorded, name
        assert TOOL_DEFAULTS["self_resistance"]["min_outside_copies"] == quoted["min_outside_copies"]["value"] == 1
        assert TOOL_DEFAULTS["self_resistance"]["count_fragmented_matches"] is quoted["count_fragmented_matches"]["value"] is False

    def test_the_report_exists_and_says_what_it_rests_on(self):
        text = REPORT.read_text()
        for needle in ("reviewed", "antiSMASH", "Eurotiomycetes", "A1163", "floor", "gate", "calibration_panel_review.yaml"):
            assert needle in text


# --------------------------------------------------------------------------- the release gate


class TestTheReleaseGate:
    def test_the_shipped_policies_pass_the_gate(self, gate, records):
        assert cal.gate_problems(gate, error_rate_record=records[cal.M1]) == []

    def test_the_gate_is_closed_until_the_error_rate_is_approved(self, gate):
        state = cal.gate_state(gate)
        assert gate["error_rate"]["approved"] is None
        assert state["state"] == "closed" and state["surfaced_as_prioritisation"] is False
        assert state["missing_measurements"] == [] and state["awaiting"] == ["approval of the error rate of measurement 1"]

    def test_the_gate_asks_for_measurements_1_2_and_3_and_names_them(self, gate):
        assert list(gate["surface_requires"]) == ["1", "2", "3"] == list(cal.SURFACE_REQUIRES)
        assert set(gate["names"]) == set(cal.MEASUREMENTS)

    def test_a_missing_measurement_keeps_it_closed_even_with_the_approval(self, gate):
        for missing in cal.SURFACE_REQUIRES:
            changed = copy.deepcopy(gate)
            del changed["recorded"][missing]
            changed["error_rate"]["approved"] = {"by": "x", "date": "2026-11-06", "record_sha256": "a", "statement_sha256": "b"}
            state = cal.gate_state(changed)
            assert state["state"] == "closed" and state["missing_measurements"] == [missing]

    def test_a_current_approval_opens_it_and_a_stale_one_is_refused(self, gate, records):
        approved = copy.deepcopy(gate)
        approved["error_rate"].pop("declined", None)  # a new answer replaces the decline: both are never set
        approved["error_rate"]["approved"] = {
            "by": "the PI", "date": "2026-11-06", "record_sha256": cal.record_sha256(cal.M1), "statement_sha256": cal.error_statement_sha256(records[cal.M1]),
        }
        assert cal.gate_problems(approved, error_rate_record=records[cal.M1]) == []
        assert cal.gate_state(approved)["state"] == "open" and cal.gate_state(approved)["surfaced_as_prioritisation"] is True
        stale = copy.deepcopy(approved)
        stale["error_rate"]["approved"]["record_sha256"] = "0" * 64
        assert any("not the current record" in p for p in cal.gate_problems(stale, error_rate_record=records[cal.M1]))
        reworded = copy.deepcopy(approved)
        reworded["error_rate"]["approved"]["statement_sha256"] = hashlib.sha256(b"another sentence").hexdigest()
        assert any("not the one" in p for p in cal.gate_problems(reworded, error_rate_record=records[cal.M1]))
        anonymous = copy.deepcopy(approved)
        del anonymous["error_rate"]["approved"]["by"]
        assert any("has no by" in p for p in cal.gate_problems(anonymous, error_rate_record=records[cal.M1]))

    def test_the_shipped_gate_is_closed_and_holds_no_answer_to_an_older_record(self, gate, records):
        """A new record of measurement 1 needs a new answer: whatever the file holds names the CURRENT record (a decline of an older one is removed, not left to go stale)."""
        assert gate["error_rate"]["approved"] is None
        declined = gate["error_rate"].get("declined")
        assert declined is None or declined["record_sha256"] == cal.record_sha256(cal.M1)
        assert cal.gate_state(gate)["state"] == "closed" and cal.gate_state(gate)["error_rate_approved"] is False
        assert cal.gate_problems(gate, error_rate_record=records[cal.M1]) == []

    def test_a_decline_names_its_record_and_goes_stale_with_a_new_measurement(self, gate, records):
        declined = copy.deepcopy(gate)
        declined["error_rate"]["declined"] = {"by": "x", "date": "2026-12-01", "record_sha256": cal.record_sha256(cal.M1), "reason": "a stated reason"}
        assert cal.gate_problems(declined, error_rate_record=records[cal.M1]) == []
        assert cal.gate_state(declined)["state"] == "closed" and cal.gate_state(declined)["error_rate_approved"] is False
        stale = copy.deepcopy(declined)
        stale["error_rate"]["declined"]["record_sha256"] = "0" * 64
        assert any("declined names a record" in p for p in cal.gate_problems(stale, error_rate_record=records[cal.M1]))
        anonymous = copy.deepcopy(declined)
        del anonymous["error_rate"]["declined"]["reason"]
        assert any("declined has no reason" in p for p in cal.gate_problems(anonymous, error_rate_record=records[cal.M1]))
        both = copy.deepcopy(declined)
        both["error_rate"]["approved"] = {"by": "x", "date": "d", "record_sha256": cal.record_sha256(cal.M1), "statement_sha256": cal.error_statement_sha256(records[cal.M1])}
        assert any("both approved and declined" in p for p in cal.gate_problems(both, error_rate_record=records[cal.M1]))

    def test_an_approval_without_measurement_1_is_refused(self, gate, records):
        changed = copy.deepcopy(gate)
        del changed["recorded"]["1"]
        changed["error_rate"]["approved"] = {"by": "x", "date": "d", "record_sha256": "a", "statement_sha256": "b"}
        assert any("measurement 1 is not recorded" in p for p in cal.gate_problems(changed, error_rate_record=records[cal.M1]))

    def test_a_measurement_listed_without_its_record_or_with_another_sha_fails(self, gate):
        invented = copy.deepcopy(gate)
        invented["recorded"]["3"]["record_sha256"] = "f" * 64
        assert any("measurement 3" in p and "record_sha256" in p for p in cal.gate_problems(invented))
        absent = copy.deepcopy(gate)
        assert any("no valid record" in p for p in cal.gate_problems(absent, records={m: v for m, v in cal.recorded_measurements().items() if m != "2"}))

    def test_the_loader_refuses_a_policies_file_that_weakens_the_gate(self):
        text = (RESOURCES / "annotation_policies.yaml").read_text()
        from test_annotation_reconcile import resources_with

        for old, new, says in (
            ('surface_requires: ["1", "2", "3"]', 'surface_requires: ["1", "2"]', "surface_requires"),
            ('        measurement: "1"\n        approved: null', '        measurement: "2"\n        approved: null', "error_rate"),
        ):
            assert old in text
            with pytest.raises(rc.ReconciliationResourceError, match=says):
                resources_with(policies=text.replace(old, new, 1))
        removed = text[: text.index("    release_gate:\n      recorded:")] + text[text.index("  P7:") :]
        with pytest.raises(rc.ReconciliationResourceError, match="release_gate"):
            resources_with(policies=removed)

    def test_the_run_record_carries_the_gate_and_the_gate_changes_no_role(self):
        result = block_run([r2_row()])
        gate_state = result.summary["resistance"]["release_gate"]
        assert gate_state["state"] == "closed" and gate_state["surfaced_as_prioritisation"] is False and gate_state["awaiting"]
        assert "never contributes to role reconciliation" in gate_state["no_role_effect"]
        # the genes are the same whatever the gate says: reconcile again with an open gate and compare roles, levels and classes
        text = (RESOURCES / "annotation_policies.yaml").read_text()
        from test_annotation_reconcile import resources_with

        opened = text.replace(
            '        measurement: "1"\n        approved: null',
            '        measurement: "1"\n        approved: {by: "the PI", date: "2026-11-06", record_sha256: "a", statement_sha256: "b"}',
            1,
        )
        again = block_run([r2_row()], res=resources_with(policies=opened))
        assert again.summary["resistance"]["release_gate"]["state"] == "open"
        for before, after in zip(result.genes, again.genes, strict=True):
            for field in ("role", "protein_class", "reaction_class", "ec", "level", "flags", "conflicts"):
                assert getattr(before, field, None) == getattr(after, field, None), field

    def test_no_resistance_call_contributes_to_role_reconciliation(self):
        """T689's guarantee is T694's loader and contract tests (``tests/test_resistance_block.py``); this pins that T696 did not move it: the three types stay guarded, capped and named by no class."""
        res = rc.load_resources()
        assert res.resistance is not None and res.resistance.role == "resistance_immunity"
        never = set(res.policies["never_informs_level"]["feature_types"])
        assert set(res.resistance.max_levels) <= never
