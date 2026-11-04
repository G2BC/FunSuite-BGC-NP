"""T481: the localization values and the classical-secretion class of reconciliation (``docs/bgc_annotate.md`` §14.10).

Comparison rows C04 (a call from a share of the sequence), C05 (the classical secretion class), C06 (the GPI proxy and its
calibration), C07 (ER retention), C09 (a Plastid-only call) and C10 (the top label and the sorted set), on synthetic
evidence rows built through the contract's own model, as ``test_annotation_reconcile.py`` does. The calibration of the proxy
is a test's own record (never the package's measured one: a re-measurement must not change a test), and each test says which
rule it pins; the mutants at the end are copies of ``reconcile.py`` with one rule broken, which a test must catch.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any

import pytest
from test_annotation_reconcile import (
    ALL_DONE,
    BGC,
    RESOURCES as REPO_RESOURCES,
    done,
    ev,
    gene_of,
    key,
    mutant_reconcile,
    pfam,
    resources_with,
    run,
)

from funsuite_bgc_np.bgc_annotate import gpi_proxy
from funsuite_bgc_np.bgc_annotate import reconcile as rc
from funsuite_bgc_np.consolidation.models import AnnotationEvidence, GeneAnnotation
from funsuite_bgc_np.defaults import TOOL_DEFAULTS

SECRETION_RUNS = [*ALL_DONE, done("localization", "SignalP")]


def calibration_record(ppv: float | None = 0.90, *, model: str = "Fast", version: str = "2.1") -> bytes:
    """A calibration record in the layout ``tests/benchmark/gpi_proxy_calibration.py`` writes (the test's numbers, not the
    package's measurement)."""
    estimate = {"estimate": ppv, "low": None, "high": None, "successes": 0, "n": 0}
    return json.dumps(
        {
            "format": gpi_proxy.CALIBRATION_FORMAT,
            "method": gpi_proxy.GPI_PROXY_METHOD,
            "measured_on": "2026-10-29",
            "deeploc": {"model": model, "version": version},
            "gate_set": "extended",
            "sets": {"extended": {"positives": 36, "negatives": 300, "ppv": estimate, "sensitivity": {**estimate, "estimate": 0.9}}},
        }
    ).encode()


def resources(ppv: float | None = 0.90, **kwargs: Any) -> rc.Resources:
    """The package's resources with a calibration of this test's making (``ppv`` ``None``: no calibration at all)."""
    base = rc.load_resources()
    calibration = None if ppv is None else gpi_proxy.parse_calibration(calibration_record(ppv, **kwargs))
    return dataclasses.replace(base, gpi_calibration=calibration)


def sp(gene: str = "G1", end: int = 20) -> AnnotationEvidence:
    """SignalP 6's Sec/SPI signal peptide, residues 1 to ``end``."""
    return ev(
        "localization", "signal_peptide", "SignalP:SignalP-Sec-SPI", gene, tool="SignalP", q_start=1, q_end=end, score=0.99, score_kind="probability"
    )


def helix(gene: str = "G1", start: int = 60, end: int = 80, source: str = "DeepTMHMM2") -> AnnotationEvidence:
    feature_id = "DeepTMHMM2:TM_HELIX" if source == "DeepTMHMM2" else "Phobius:TRANSMEMBRANE"
    return ev("localization", "tm_topology", feature_id, gene, tool=source, q_start=start, q_end=end)


def deeploc(gene: str, label: str, probability: float = 0.9, *, call: str = "localization", level: str = "E4", length: int = 400,
            read: int | None = None, model: str = "Fast", version: str = "2.1", not_applicable: bool = False) -> AnnotationEvidence:
    """A DeepLoc 2.1 row as ``localization`` writes it (``upstream:deeploc@2.1``)."""
    prefix = "DeepLoc:" if call == "localization" else "DeepLoc:membrane_type:"
    qualifiers: dict[str, Any] = {
        "call": call,
        "model": model,
        "sequence_length": length,
        "residues_read": min(length, 1022) if read is None else read,
    }
    if not_applicable:
        qualifiers["fungal_applicability"] = "not applicable on fungi"
    return AnnotationEvidence.create(
        locus_tag=gene,
        bgc_ids=[BGC],
        seq_key=key(gene),
        annotator="localization",
        tool="DeepLoc",
        tool_version=version,
        method=f"upstream:deeploc@{version}",
        feature_type="subcellular_location",
        feature_id=prefix + "_".join(label.split()),
        feature_label=label if call == "localization" else f"membrane type: {label}",
        evidence_class="ml_prediction",
        level_hint="E5" if not_applicable else level,
        score=probability,
        score_kind="probability",
        qualifiers=qualifiers,
    )


def lipid(gene: str = "G1", **kwargs: Any) -> AnnotationEvidence:
    return deeploc(gene, "Lipid anchor", 0.8, call="membrane_type", **kwargs)


def er(gene: str = "G1", motif: str = "HDEL", classical: bool = True) -> AnnotationEvidence:
    return ev(
        "localization",
        "er_retention_signal",
        f"ER_retention:{motif}",
        gene,
        heuristic=True,
        level_hint="E4" if classical else "E5",
        qualifiers={"classical_basis": classical, "ps00014_broad": True, "motif": motif},
    )


def topology_check(gene: str = "G1") -> AnnotationEvidence:
    return ev(
        "localization",
        "tm_topology_check",
        "funsuite:DEEPTMHMM2_NO_FULL_LENGTH_TOPOLOGY",
        gene,
        heuristic=True,
        level_hint="E5",
        qualifiers={"problem": "DeepTMHMM2 wrote no prediction for it"},
    )


def secretion(rows: list[AnnotationEvidence], *, res: rc.Resources | None = None, tool_runs=None, gene: str = "G1"):
    """The gene's summary of the rows with a usable proxy (a PPV of 0.90 under DeepLoc 2.1 Fast) unless ``res`` says otherwise."""
    return gene_of(run(rows, tool_runs=SECRETION_RUNS if tool_runs is None else tool_runs, res=res or resources()), gene)


class TestTheLocalizationValues:
    def test_the_top_label_and_the_sorted_set_do_not_depend_on_the_probabilities(self):
        # C10: "Nucleus; Cytoplasm" and "Cytoplasm; Nucleus" are one label set; the set is one string whatever the order
        first = secretion([deeploc("G1", "Nucleus", 0.7), deeploc("G1", "Cytoplasm", 0.6)])
        second = secretion([deeploc("G1", "Nucleus", 0.6), deeploc("G1", "Cytoplasm", 0.7)])
        assert (first.localization, first.localization_top) == ("Nucleus; Cytoplasm", "Nucleus")
        assert (second.localization, second.localization_top) == ("Cytoplasm; Nucleus", "Cytoplasm")  # the old column keeps the order
        assert first.localization_set == second.localization_set == "Cytoplasm; Nucleus"

    def test_a_label_that_is_not_called_or_not_applicable_is_not_in_the_set(self):
        gene = secretion([deeploc("G1", "Cytoplasm", 0.9), deeploc("G1", "Plastid", 0.6, not_applicable=True), deeploc("G1", "Soluble", 0.9, call="membrane_type")])
        assert (gene.localization, gene.localization_top, gene.localization_set) == ("Cytoplasm", "Cytoplasm", "Cytoplasm")

    def test_a_plastid_only_call_is_none_applicable_not_an_empty_value(self):
        # C09: an empty value means DeepLoc did not run
        plastid = deeploc("G1", "Plastid", 0.8, not_applicable=True)
        gene = secretion([plastid])
        assert gene.localization == "none applicable (Plastid only)"
        assert (gene.localization_top, gene.localization_set) == (None, None)
        assert gene.localization_fraction_read == 1.0 and gene.localization_partial_sequence is False
        assert plastid.evidence_id in gene.evidence_ids  # the Plastid row is the evidence of the value
        none = secretion([sp()], tool_runs=[*ALL_DONE, done("localization", "SignalP")])
        assert (none.localization, none.localization_top, none.localization_set) == (None, None, None)
        assert none.localization_fraction_read is None and none.localization_partial_sequence is None

    def test_no_localization_annotator_gives_none_of_it(self):
        runs = [r for r in SECRETION_RUNS if r.annotator != "localization"]
        gene = secretion([pfam("PF00067")], tool_runs=runs)
        assert (gene.localization, gene.localization_set, gene.secretion_class, gene.gpi_proxy, gene.secretion_reasons) == (None, None, None, None, [])

    def test_a_call_from_under_half_the_sequence_is_flagged_and_the_summary_says_what_share(self):
        # C04: the Fast model reads at most 1,022 residues (the first and last 511 of a longer protein)
        long = secretion([deeploc("G1", "Cytoplasm", length=3000), pfam("PF00067")])
        assert (long.localization_fraction_read, long.localization_partial_sequence) == (0.341, True)
        assert "Localisation from 34% of the sequence" in long.summary
        edge = secretion([deeploc("G1", "Cytoplasm", length=2044), pfam("PF00067")])  # 1022 / 2044 = 0.5 exactly: not partial
        assert (edge.localization_fraction_read, edge.localization_partial_sequence) == (0.5, False)
        assert "Localisation from" not in edge.summary
        whole = secretion([deeploc("G1", "Cytoplasm", length=900), pfam("PF00067")])
        assert (whole.localization_fraction_read, whole.localization_partial_sequence) == (1.0, False)

    def test_the_share_is_a_policy_number_and_a_report_before_the_card_has_none(self, monkeypatch):
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "localization_partial_min_fraction", 0.6)
        gene = secretion([deeploc("G1", "Cytoplasm", length=2000), pfam("PF00067")])  # 1022 / 2000 = 0.511
        assert gene.localization_partial_sequence is True
        old = secretion([deeploc("G1", "Cytoplasm", length=2000).model_copy(update={"qualifiers": {"call": "localization"}}), pfam("PF00067")])
        assert (old.localization_fraction_read, old.localization_partial_sequence) == (None, None)  # a row without the lengths says nothing
        summary = run([deeploc("G1", "Cytoplasm", length=2000)], tool_runs=SECRETION_RUNS, res=resources()).summary
        assert summary["secretion"]["localization"]["partial_sequence_min_fraction"] == 0.6
        assert summary["secretion"]["localization"]["partial_sequence_genes"] == 1


class TestTheClassicalSecretionClass:
    def test_a_signal_peptide_with_nothing_against_it_is_classical(self):
        gene = secretion([sp(), deeploc("G1", "Extracellular"), deeploc("G1", "Soluble", call="membrane_type")])
        assert (gene.secretion_class, gene.secretion_reasons, gene.gpi_proxy) == ("classical", [], "negative")

    def test_a_helix_after_the_signal_peptide_makes_it_sp_retained(self):
        gene = secretion([sp(end=20), helix(start=60, end=80), deeploc("G1", "Cell membrane")])
        assert (gene.secretion_class, gene.secretion_reasons) == ("sp_retained", ["tm_helix_after_signal_peptide"])

    def test_a_helix_that_starts_inside_or_at_the_end_of_the_signal_peptide_does_not_count(self):
        # the signal peptide's own hydrophobic core is not a second anchor: only a helix STARTING after the SP end counts
        inside = secretion([sp(end=24), helix(start=5, end=26), deeploc("G1", "Extracellular")])
        at_end = secretion([sp(end=24), helix(start=24, end=44), deeploc("G1", "Extracellular")])
        after = secretion([sp(end=24), helix(start=25, end=45), deeploc("G1", "Extracellular")])
        assert inside.secretion_class == at_end.secretion_class == "classical"
        assert after.secretion_class == "sp_retained"

    def test_a_beta_strand_is_no_helix(self):
        strand = ev("localization", "tm_topology", "DeepTMHMM2:TM_BETA", "G1", tool="DeepTMHMM2", q_start=60, q_end=70)
        assert secretion([sp(), strand, deeploc("G1", "Extracellular")]).secretion_class == "classical"

    def test_the_er_retention_rule_makes_it_sp_retained_and_the_broad_pattern_alone_does_not(self):
        assert secretion([sp(), er(), deeploc("G1", "Endoplasmic reticulum")]).secretion_reasons == ["er_retention_signal"]
        broad = secretion([sp(), er(motif="QDEL", classical=False), deeploc("G1", "Extracellular")])
        assert (broad.secretion_class, broad.secretion_reasons) == ("classical", [])  # PS00014 is a reporting flag only

    def test_a_lipid_anchor_with_a_usable_proxy_makes_it_sp_retained(self):
        gene = secretion([sp(), lipid(), deeploc("G1", "Cell membrane")])
        assert (gene.secretion_class, gene.secretion_reasons, gene.gpi_proxy) == ("sp_retained", ["gpi_anchor_proxy"], "positive")

    def test_a_lipid_anchor_without_a_signal_peptide_is_no_proxy_reading(self):
        gene = secretion([lipid(), deeploc("G1", "Cell membrane")])
        assert (gene.secretion_class, gene.gpi_proxy) == ("not_secreted", None)

    def test_the_reasons_come_in_the_rules_order_and_every_one_is_named(self):
        gene = secretion([sp(), helix(), er(), lipid(), deeploc("G1", "Cell membrane")])
        assert gene.secretion_reasons == ["tm_helix_after_signal_peptide", "er_retention_signal", "gpi_anchor_proxy"]

    def test_deeploc_extracellular_without_a_signal_peptide_is_reported_apart_and_never_merged(self):
        only = secretion([deeploc("G1", "Extracellular"), deeploc("G1", "Soluble", call="membrane_type")])
        assert (only.secretion_class, only.secretion_reasons) == ("deeploc_extracellular_only", [])
        nothing = secretion([deeploc("G1", "Cytoplasm")])
        assert nothing.secretion_class == "not_secreted"
        # a signal peptide and an Extracellular call are the classical protein, not "both"
        assert secretion([sp(), deeploc("G1", "Extracellular")]).secretion_class == "classical"

    def test_signalp_not_run_gives_no_class_at_all(self):
        gene = secretion([deeploc("G1", "Extracellular")], tool_runs=ALL_DONE)
        assert (gene.secretion_class, gene.secretion_reasons) == (None, [])

    def test_the_class_is_a_hint_that_sets_no_role_and_no_level(self):
        gene = secretion([sp(), deeploc("G1", "Extracellular")])
        assert (gene.role, gene.level) == ("unknown", "E5") and gene.secretion_class == "classical"
        with_family = secretion([sp(), deeploc("G1", "Extracellular"), pfam("PF04082")])
        assert (with_family.role, with_family.level) == ("unknown_conserved", "E3")
        assert "Secretion class classical" in with_family.summary and "funsuite-heuristic:classical-secretion" in with_family.summary

    def test_the_rows_the_class_rests_on_are_the_genes_evidence(self):
        rows = [sp(), helix(), deeploc("G1", "Cell membrane")]
        gene = secretion(rows)
        assert {rows[0].evidence_id, rows[1].evidence_id} <= set(gene.evidence_ids)


class TestTheGpiProxyIsUsedOnlyWhileItIsMeasured:
    def test_a_proxy_that_was_never_measured_is_recorded_and_not_used(self):
        gene = secretion([sp(), lipid(), deeploc("G1", "Cell membrane")], res=resources(None))
        assert (gene.gpi_proxy, gene.secretion_class, gene.secretion_reasons) == ("positive", "gpi_not_assessed", ["gpi_proxy_not_used"])

    def test_a_ppv_under_the_minimum_is_not_used_and_the_minimum_itself_is(self):
        assert TOOL_DEFAULTS["bgc_annotate"]["gpi_proxy_min_ppv"] == 0.80
        below = secretion([sp(), deeploc("G1", "Extracellular")], res=resources(0.79))
        assert (below.secretion_class, below.secretion_reasons, below.gpi_proxy) == ("gpi_not_assessed", ["gpi_proxy_not_used"], "negative")
        at_minimum = secretion([sp(), deeploc("G1", "Extracellular")], res=resources(0.80))
        assert at_minimum.secretion_class == "classical"

    def test_the_minimum_is_a_number_of_the_defaults(self, monkeypatch):
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "gpi_proxy_min_ppv", 0.95)
        gene = secretion([sp(), deeploc("G1", "Extracellular")], res=resources(0.90))
        assert gene.secretion_class == "gpi_not_assessed"

    def test_a_calibration_under_another_deeploc_model_or_release_is_not_used(self):
        other_model = secretion([sp(), deeploc("G1", "Extracellular")], res=resources(0.99, model="Accurate"))
        other_release = secretion([sp(), deeploc("G1", "Extracellular")], res=resources(0.99, version="2.0"))
        assert other_model.secretion_class == other_release.secretion_class == "gpi_not_assessed"
        rows_of_accurate = secretion([sp(), deeploc("G1", "Extracellular", model="Accurate")], res=resources(0.99, model="Accurate"))
        assert rows_of_accurate.secretion_class == "classical"  # the calibration's model is the rows' model

    def test_a_calibration_with_no_called_lipid_anchor_has_no_ppv_and_is_not_used(self):
        record = json.loads(calibration_record(0.9))
        record["sets"]["extended"]["ppv"]["estimate"] = None
        res = dataclasses.replace(rc.load_resources(), gpi_calibration=gpi_proxy.parse_calibration(json.dumps(record)))
        assert secretion([sp(), deeploc("G1", "Extracellular")], res=res).secretion_class == "gpi_not_assessed"

    def test_a_proxy_that_fails_does_not_hide_a_reason_that_does_not_need_it(self):
        gene = secretion([sp(), helix(), lipid(), deeploc("G1", "Cell membrane")], res=resources(0.5))
        assert (gene.secretion_class, gene.secretion_reasons, gene.gpi_proxy) == ("sp_retained", ["tm_helix_after_signal_peptide"], "positive")

    def test_deeploc_not_run_leaves_the_proxy_unread(self):
        runs = [r for r in SECRETION_RUNS if r.tool != "DeepLoc"]
        gene = secretion([sp(), pfam("PF00067")], tool_runs=runs)
        assert (gene.secretion_class, gene.secretion_reasons, gene.gpi_proxy) == ("gpi_not_assessed", ["deeploc_not_run"], None)

    def test_the_summary_says_how_the_proxy_stood(self):
        rows = [sp("G1"), lipid("G1"), deeploc("G1", "Cell membrane"), sp("G2"), deeploc("G2", "Extracellular")]
        result = run(rows, ["G1", "G2"], tool_runs=SECRETION_RUNS, res=resources(0.9))
        secret = result.summary["secretion"]
        assert (secret["method"], secret["level_hint"], secret["sets_role"]) == ("funsuite-heuristic:classical-secretion", "E4", False)
        assert secret["genes_by_class"]["sp_retained"] == 1 and secret["genes_by_class"]["classical"] == 1
        proxy = secret["gpi_proxy"]
        assert proxy["method"] == "funsuite-heuristic:gpi-proxy-deeploc-lipid-anchor" and proxy["minimum_ppv"] == 0.8
        assert proxy["calibration"]["ppv"] == 0.9 and proxy["calibration"]["deeploc_model"] == "Fast"
        assert proxy["readings"] == {"positive": 1, "negative": 1}
        assert list(proxy["genes_by_usability"]) == ["used: the measured PPV 0.90 reaches the minimum 0.80 (gpi_proxy_min_ppv)"]
        none = run(rows, ["G1", "G2"], tool_runs=SECRETION_RUNS, res=resources(None)).summary["secretion"]["gpi_proxy"]
        assert none["calibration"] is None and list(none["genes_by_usability"])[0].startswith("not used: the proxy was never measured")

    def test_the_calibration_is_part_of_the_reconciliation_version_and_of_its_databases(self):
        rows = [sp(), deeploc("G1", "Extracellular")]
        measured = run(rows, tool_runs=SECRETION_RUNS, res=resources(0.9))
        remeasured = run(rows, tool_runs=SECRETION_RUNS, res=resources(0.7))
        unmeasured = run(rows, tool_runs=SECRETION_RUNS, res=resources(None))
        assert len({measured.version, remeasured.version, unmeasured.version}) == 3
        names = [database.name for database in rc.resource_databases(resources(0.9))]
        assert names[-1] == "localization/gpi_proxy_calibration.json" and len(rc.resource_databases(resources(None))) == len(names) - 1


class TestWhatIsNotAssessed:
    def test_a_protein_deeptmhmm2_gave_no_full_length_topology_is_not_assessed_for_helices(self):
        gene = secretion([sp(), topology_check(), deeploc("G1", "Extracellular")])
        assert (gene.secretion_class, gene.secretion_reasons) == ("topology_not_assessed", ["deeptmhmm2_no_full_length_topology"])
        assert gene.tm_count is None and gene.flag_names == {"tm_topology_not_assessed"}  # T501: not assessed, never zero helices

    def test_a_protein_deeptmhmm2_did_not_assess_is_read_from_phobius_when_phobius_ran(self):
        """T501: the TM source is the protein's own, as for ``tm_count``: DeepTMHMM2 is skipped for a protein it gave no
        full-length topology, and the next source, Phobius, answers when its tool run is done."""
        runs = [*SECRETION_RUNS, done("localization", "Phobius")]
        classical = secretion([sp(), topology_check(), deeploc("G1", "Extracellular")], tool_runs=runs)
        assert (classical.secretion_class, classical.secretion_reasons, classical.tm_count) == ("classical", [], 0)
        assert not classical.flags
        retained = secretion([sp(end=20), topology_check(), helix(source="Phobius"), deeploc("G1", "Cell membrane")], tool_runs=runs)
        assert (retained.secretion_class, retained.secretion_reasons, retained.tm_count) == ("sp_retained", ["tm_helix_after_signal_peptide"], 1)

    def test_a_helix_of_a_partial_prediction_after_the_signal_peptide_is_still_a_reason(self):
        gene = secretion([sp(end=20), topology_check(), helix(start=60, end=80), deeploc("G1", "Cell membrane")])
        assert (gene.secretion_class, gene.secretion_reasons) == ("sp_retained", ["tm_helix_after_signal_peptide"])
        assert gene.tm_count is None and gene.flag_names == {"tm_topology_not_assessed"}  # a lower bound is not the count

    def test_a_reason_against_secretion_wins_over_what_is_not_assessed(self):
        gene = secretion([sp(), topology_check(), er(), deeploc("G1", "Endoplasmic reticulum")])
        assert (gene.secretion_class, gene.secretion_reasons) == ("sp_retained", ["er_retention_signal"])
        helix_too = secretion([sp(), topology_check(), helix(), deeploc("G1", "Cell membrane")])
        assert helix_too.secretion_class == "sp_retained"

    def test_the_topology_is_named_first_when_both_halves_are_not_assessed(self):
        gene = secretion([sp(), topology_check(), lipid(), deeploc("G1", "Cell membrane")], res=resources(None))
        assert (gene.secretion_class, gene.secretion_reasons) == ("topology_not_assessed", ["deeptmhmm2_no_full_length_topology", "gpi_proxy_not_used"])

    def test_no_transmembrane_source_run_is_not_assessed_either(self):
        runs = [r for r in SECRETION_RUNS if r.tool not in ("DeepTMHMM2", "Phobius")]
        gene = secretion([sp(), deeploc("G1", "Extracellular")], tool_runs=runs)
        assert (gene.secretion_class, gene.secretion_reasons) == ("topology_not_assessed", ["no_tm_source_run"])
        assert gene.tm_count is None

    def test_phobius_is_the_transmembrane_source_when_deeptmhmm2_did_not_run(self):
        runs = [r for r in SECRETION_RUNS if r.tool != "DeepTMHMM2"] + [done("localization", "Phobius")]
        retained = secretion([sp(end=20), helix(source="Phobius"), deeploc("G1", "Cell membrane")], tool_runs=runs)
        assert retained.secretion_reasons == ["tm_helix_after_signal_peptide"]
        # a DeepTMHMM2 helix row is not read when DeepTMHMM2's tool run is not done; the topology check is DeepTMHMM2's
        ignored = secretion([sp(), helix(), topology_check(), deeploc("G1", "Extracellular")], tool_runs=runs)
        assert ignored.secretion_class == "classical"


class TestTheContract:
    def test_a_gene_of_a_report_before_the_card_loads_with_none_of_it(self):
        old = {
            "locus_tag": "G1",
            "bgc_ids": [BGC],
            "role": "unknown",
            "level": "E5",
            "summary": "Unknown (E5).",
            "method": "funsuite-heuristic:annotation-reconcile",
            "tools_run": ["localization"],
            "localization": "Cytoplasm",
            "tm_count": 0,
        }
        gene = GeneAnnotation.model_validate(old)
        assert (gene.localization_top, gene.localization_set, gene.localization_partial_sequence, gene.gpi_proxy) == (None, None, None, None)
        assert (gene.secretion_class, gene.secretion_reasons, gene.localization_fraction_read) == (None, [], None)

    def test_the_new_values_come_from_the_localization_annotator(self):
        base = {"locus_tag": "G1", "bgc_ids": [BGC], "role": "unknown", "level": "E5", "summary": "Unknown (E5).", "method": "funsuite-heuristic:annotation-reconcile"}
        for extra in ({"localization_top": "Nucleus"}, {"secretion_class": "classical"}, {"gpi_proxy": "positive"}, {"localization_fraction_read": 0.5, "localization_partial_sequence": False}):
            with pytest.raises(ValueError, match="localization annotator"):
                GeneAnnotation.model_validate({**base, **extra})
        ok = GeneAnnotation.model_validate({**base, "tools_run": ["localization"], "secretion_class": "classical"})
        assert ok.secretion_class == "classical"

    def test_a_class_and_its_reasons_agree(self):
        base = {"locus_tag": "G1", "bgc_ids": [BGC], "role": "unknown", "level": "E5", "summary": "Unknown (E5).", "method": "funsuite-heuristic:annotation-reconcile", "tools_run": ["localization"]}
        for bad, says in (
            ({"secretion_class": "classical", "secretion_reasons": ["er_retention_signal"]}, "no secretion reason"),
            ({"secretion_class": "sp_retained"}, "says why"),
            ({"secretion_class": "gpi_not_assessed"}, "says why"),
            ({"secretion_reasons": ["er_retention_signal"]}, "explain a secretion_class"),
            ({"localization_fraction_read": 0.4}, "exactly when"),
        ):
            with pytest.raises(ValueError, match=says):
                GeneAnnotation.model_validate({**base, **bad})
        with pytest.raises(ValueError):
            GeneAnnotation.model_validate({**base, "secretion_class": "sp_retained", "secretion_reasons": ["not_a_reason"]})

    def test_the_policies_name_the_models_classes_and_the_thresholds_exist(self):
        for name in ("gpi_proxy_min_ppv", "localization_partial_min_fraction"):
            assert name in rc.THRESHOLD_KEYS and name in TOOL_DEFAULTS["bgc_annotate"]
        text = (REPO_RESOURCES / rc.POLICIES_FILE).read_text()
        assert "classes: [classical, sp_retained, topology_not_assessed, gpi_not_assessed, targetp_only, deeploc_extracellular_only, not_secreted]" in text
        for edit, says in (
            ("classes: [classical, sp_retained,", "classes: [sp_retained, classical,"),  # another order than the model's
            ("gpi_proxy_min_ppv: gpi_proxy_min_ppv", "gpi_proxy_min_ppv: not_a_threshold"),
            ("partial_min_fraction: localization_partial_min_fraction", "partial_min_fraction: nowhere"),
        ):
            with pytest.raises(rc.ReconciliationResourceError):
                resources_with(policies=text.replace(edit, says))


class TestCalibrationStatistics:
    def test_wilson_interval_matches_the_textbook_values(self):
        interval = gpi_proxy.wilson_interval(80, 100)
        assert interval["estimate"] == 0.8 and abs(interval["low"] - 0.7111) < 1e-3 and abs(interval["high"] - 0.8666) < 1e-3
        edge = gpi_proxy.wilson_interval(0, 10)
        assert edge["estimate"] == 0.0 and edge["low"] == 0.0 and abs(edge["high"] - 0.2775) < 1e-3
        assert gpi_proxy.wilson_interval(0, 0)["estimate"] is None
        with pytest.raises(ValueError):
            gpi_proxy.wilson_interval(3, 2)

    def test_the_ppv_of_the_pools_prevalence_weights_the_sampled_negatives(self):
        stats = gpi_proxy.confusion_statistics(tp=30, fn=6, fp=10, tn=290, negative_weight=2.0)
        assert stats["sensitivity"]["estimate"] == round(30 / 36, 6) and stats["specificity"]["estimate"] == round(290 / 300, 6)
        assert stats["ppv_unweighted"]["estimate"] == 0.75 and stats["ppv"]["estimate"] == 0.6  # 30 / (30 + 10 * 2)
        assert gpi_proxy.confusion_statistics(tp=0, fn=3, fp=0, tn=5)["ppv"]["estimate"] is None
        assert gpi_proxy.ppv_at_prevalence(0.9, 0.98, 0.05) == pytest.approx(0.9 * 0.05 / (0.9 * 0.05 + 0.02 * 0.95))

    def test_a_calibration_record_with_another_layout_is_refused(self):
        with pytest.raises(gpi_proxy.CalibrationError):
            gpi_proxy.parse_calibration(b"not json")
        with pytest.raises(gpi_proxy.CalibrationError):
            gpi_proxy.parse_calibration(json.dumps({"format": "0"}))
        record = json.loads(calibration_record())
        record["gate_set"] = "nowhere"
        with pytest.raises(gpi_proxy.CalibrationError, match="gate_set"):
            gpi_proxy.parse_calibration(json.dumps(record))

    def test_the_packages_own_record_is_readable_when_there_is_one(self):
        record = gpi_proxy.load_calibration()
        if record is None:  # the maintainer has not made the measurement: the proxy is then never used
            assert gpi_proxy.proxy_usability(None, 0.8, "Fast", "2.1")[0] is False
            return
        assert record.deeploc_model == "Fast" and record.gate_set in record.record["sets"]
        assert record.record["reference"]["sha256"] and record.record["sets"][record.gate_set]["positives"] > 0


# --------------------------------------------------------------------------- the mutants a test above must catch


class TestMutants:
    """Each is :mod:`reconcile` with one rule broken, run on the case that pins it (the package's module is untouched)."""

    def test_a_helix_starting_at_the_signal_peptides_end_counted_would_be_caught(self, monkeypatch):
        mutant = mutant_reconcile(monkeypatch, "(row.q_start or 0) > signal_end", "(row.q_start or 0) >= signal_end")
        rows = [sp(end=24), helix(start=24, end=44), deeploc("G1", "Extracellular")]
        assert gene_of(run(rows, tool_runs=SECRETION_RUNS, res=resources(), module=mutant)).secretion_class == "sp_retained"
        assert secretion(rows).secretion_class == "classical"

    def test_a_proxy_used_without_the_minimum_would_be_caught(self, monkeypatch):
        mutant = mutant_reconcile(monkeypatch, 'if reading == "positive" and usability is not None and usability[0]:', 'if reading == "positive":')
        rows = [sp(), lipid(), deeploc("G1", "Cell membrane")]
        assert gene_of(run(rows, tool_runs=SECRETION_RUNS, res=resources(0.3), module=mutant)).secretion_class == "sp_retained"
        assert secretion(rows, res=resources(0.3)).secretion_class == "gpi_not_assessed"

    def test_a_topology_that_was_not_assessed_read_as_none_would_be_caught(self, monkeypatch):
        mutant = mutant_reconcile(monkeypatch, "if rows is not None and _not_assessed_rows(source, rows):", "if False:")
        rows = [sp(), topology_check(), deeploc("G1", "Extracellular")]
        assert gene_of(run(rows, tool_runs=SECRETION_RUNS, res=resources(), module=mutant)).secretion_class == "classical"
        assert secretion(rows).secretion_class == "topology_not_assessed"

    def test_a_set_in_the_order_of_the_probabilities_would_be_caught(self, monkeypatch):
        mutant = mutant_reconcile(monkeypatch, 'label_set="; ".join(sorted(labels, key=lambda label: (label.casefold(), label)))', 'label_set="; ".join(labels)')
        rows = [deeploc("G1", "Nucleus", 0.6), deeploc("G1", "Cytoplasm", 0.7)]
        assert gene_of(run(rows, tool_runs=SECRETION_RUNS, res=resources(), module=mutant)).localization_set == "Cytoplasm; Nucleus"
        rows = [deeploc("G1", "Nucleus", 0.7), deeploc("G1", "Cytoplasm", 0.6)]
        assert gene_of(run(rows, tool_runs=SECRETION_RUNS, res=resources(), module=mutant)).localization_set == "Nucleus; Cytoplasm"  # wrong
        assert secretion(rows).localization_set == "Cytoplasm; Nucleus"

    def test_a_plastid_only_call_read_as_no_call_would_be_caught(self, monkeypatch):
        mutant = mutant_reconcile(monkeypatch, "        if not inapplicable:\n", "        if True:\n")
        rows = [deeploc("G1", "Plastid", 0.8, not_applicable=True)]
        assert gene_of(run(rows, tool_runs=SECRETION_RUNS, res=resources(), module=mutant)).localization is None
        assert secretion(rows).localization == "none applicable (Plastid only)"

    def test_the_partial_share_compared_the_wrong_way_would_be_caught(self, monkeypatch):
        mutant = mutant_reconcile(monkeypatch, 'fraction < float(values[rule["partial_min_fraction"]])', 'fraction > float(values[rule["partial_min_fraction"]])')
        rows = [deeploc("G1", "Cytoplasm", length=3000), pfam("PF00067")]
        assert gene_of(run(rows, tool_runs=SECRETION_RUNS, res=resources(), module=mutant)).localization_partial_sequence is False
        assert secretion(rows).localization_partial_sequence is True
