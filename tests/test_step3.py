"""Unit and integration test suite for Step 3 Chemical Classification.

The NPClassifier REST service is never contacted here: every client is built on a scripted
``FakeTransport`` (or ``urllib_transport`` is patched for the CLI paths). The scripted
answers reproduce what the live service returned on 2026-09-23 (see
``docs/step_03_chemical_classification.md``): a ``200`` whose JSON body is labelled
``text/html``, and a ``500`` HTML page for an unparseable SMILES.
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import pytest

from funsuite_bgc_np.cli import build_parser, main
from funsuite_bgc_np.consolidation.models import (
    METHOD_NOT_COMPUTED,
    ChemicalClassification,
    Step3ClassificationReport,
)
from funsuite_bgc_np.npclassifier import (
    DEFAULT_ENDPOINT,
    NPClassifierClient,
    NPClassifierConfig,
    NPClassifierError,
    NPClassifierResponseError,
    NPClassifierResult,
    NPClassifierTransportError,
    parse_classify_response,
    run_npclassifier,
    smiles_from_input,
    unique_smiles,
)
from funsuite_bgc_np.step3_chemical_classifier import (
    CLASS_RULE_METHOD,
    Step3ChemicalClassifier,
    rule_based_class,
)

CLASSYFIRE_FIELDS = (
    "classyfire_kingdom",
    "classyfire_superclass",
    "classyfire_class",
    "classyfire_subclass",
)
NPCLASSIFIER_FIELDS = (
    "npclassifier_pathway",
    "npclassifier_superclass",
    "npclassifier_class",
)
NP_METHOD_RE = re.compile(r"^upstream:npclassifier@\d{4}-\d{2}-\d{2}$")

ASPIRIN = "CC(=O)Oc1ccccc1C(=O)O"
CYCLIC_DIPEPTIDE = "CC([C@H](NC(=O)CNC(=O)[C@@H](N2)Cc1ccccc1)C2=O)C"
#: Live answer of https://npclassifier.gnps2.org/classify?smiles=<aspirin> on 2026-09-23.
ASPIRIN_ANSWER = {
    "class_results": ["Simple phenolic acids"],
    "superclass_results": ["Phenolic acids (C6-C1)"],
    "pathway_results": ["Shikimates and Phenylpropanoids"],
    "isglycoside": False,
}
PEPTIDE_ANSWER = {
    "class_results": ["Cyclic peptides", "Dipeptides"],
    "superclass_results": ["Oligopeptides"],
    "pathway_results": ["Amino acids and Peptides"],
    "isglycoside": False,
}
HTML_500 = (
    b'<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 3.2 Final//EN">\n'
    b"<title>500 Internal Server Error</title>\n<h1>Internal Server Error</h1>\n"
    b"<p>The server encountered an internal error and was unable to complete your request. "
    b"Either the server is overloaded or there is an error in the application.</p>"
)
TEXT_HTML = "text/html; charset=utf-8"


def ok(answer: dict) -> tuple[int, bytes]:
    return 200, json.dumps(answer).encode()


class FakeTransport:
    """Scripted answers per SMILES: a list is consumed in order (the last entry repeats)."""

    def __init__(self, answers: dict[str, list]) -> None:
        self.answers = {k: list(v) for k, v in answers.items()}
        self.calls: list[str] = []

    def __call__(self, url: str, timeout_s: float) -> tuple[int, dict[str, str], bytes]:
        self.calls.append(url)
        smiles = parse_qs(urlparse(url).query)["smiles"][0]
        script = self.answers[smiles]
        step = script.pop(0) if len(script) > 1 else script[0]
        if isinstance(step, Exception):
            raise step
        status, body = step
        return status, {"content-type": TEXT_HTML, "date": "Wed, 23 Sep 2026 05:45:18 GMT"}, body


def make_client(tmp_path: Path, transport: FakeTransport, **overrides) -> NPClassifierClient:
    cfg = {"cache_dir": tmp_path / "npcache", "requests_per_second": 0.0}
    cfg.update(overrides)
    return NPClassifierClient(NPClassifierConfig(**cfg), transport=transport, sleep=lambda _s: None)


def _assert_no_classyfire(result: ChemicalClassification) -> None:
    """ClassyFire is not wired: its fields, scaffold_family and confidence stay null."""
    for field in CLASSYFIRE_FIELDS:
        assert getattr(result, field) is None, field
    assert result.scaffold_family is None
    assert result.confidence is None
    provenance = result.metadata["provenance"]
    assert provenance["classyfire"] == METHOD_NOT_COMPUTED
    assert provenance["scaffold_family"] == METHOD_NOT_COMPUTED


def _assert_no_npclassifier(result: ChemicalClassification) -> None:
    for field in NPCLASSIFIER_FIELDS:
        assert getattr(result, field) is None, field
    assert result.metadata["provenance"]["npclassifier"] == METHOD_NOT_COMPUTED
    assert "npclassifier" not in result.metadata


def _assert_aspirin_taxonomy(result: ChemicalClassification) -> None:
    assert result.npclassifier_pathway == "Shikimates and Phenylpropanoids"
    assert result.npclassifier_superclass == "Phenolic acids (C6-C1)"
    assert result.npclassifier_class == "Simple phenolic acids"
    assert NP_METHOD_RE.match(result.metadata["provenance"]["npclassifier"])
    verbatim = result.metadata["npclassifier"]
    assert verbatim["pathway_results"] == ["Shikimates and Phenylpropanoids"]
    assert verbatim["isglycoside"] is False
    assert verbatim["smiles"] == ASPIRIN


# --------------------------------------------------------------------------- client


class TestParseClassifyResponse:
    """Status first, then the body; the content type is informative only."""

    def test_200_json_labelled_text_html_is_accepted(self) -> None:
        payload = parse_classify_response(ASPIRIN, 200, TEXT_HTML, json.dumps(ASPIRIN_ANSWER).encode())
        assert payload == ASPIRIN_ANSWER

    def test_500_html_page_is_a_retryable_failure_never_parsed(self) -> None:
        with pytest.raises(NPClassifierResponseError) as info:
            parse_classify_response("not-a-smiles", 500, TEXT_HTML, HTML_500)
        assert info.value.status == 500
        assert info.value.retryable is True
        assert "HTTP 500" in str(info.value) and "HTML error page" in str(info.value)

    def test_200_with_html_body_is_rejected(self) -> None:
        with pytest.raises(NPClassifierResponseError) as info:
            parse_classify_response(ASPIRIN, 200, TEXT_HTML, b"<html><body>maintenance</body></html>")
        assert info.value.retryable is True
        assert "HTML page" in str(info.value)

    def test_4xx_is_not_retried(self) -> None:
        with pytest.raises(NPClassifierResponseError) as info:
            parse_classify_response(ASPIRIN, 404, TEXT_HTML, b"Not Found")
        assert info.value.retryable is False

    @pytest.mark.parametrize(
        "body",
        [
            b'{"class_results": []}',
            b'{"class_results": [], "superclass_results": [], "pathway_results": "x", "isglycoside": false}',
            b'{"class_results": [], "superclass_results": [], "pathway_results": [], "isglycoside": "no"}',
            b'{"class_results": [1], "superclass_results": [], "pathway_results": [], "isglycoside": false}',
            b"[]",
        ],
    )
    def test_unexpected_shape_is_rejected_without_retry(self, body: bytes) -> None:
        with pytest.raises(NPClassifierResponseError) as info:
            parse_classify_response(ASPIRIN, 200, "application/json", body)
        assert info.value.retryable is False

    def test_malformed_json_is_retryable(self) -> None:
        with pytest.raises(NPClassifierResponseError) as info:
            parse_classify_response(ASPIRIN, 200, TEXT_HTML, b'{"class_results": [')
        assert info.value.retryable is True


class TestNPClassifierConfig:
    def test_defaults_and_validation(self) -> None:
        cfg = NPClassifierConfig()
        assert cfg.endpoint == DEFAULT_ENDPOINT == "https://npclassifier.gnps2.org"
        assert cfg.classify_url("C(=O)O") == "https://npclassifier.gnps2.org/classify?smiles=C%28%3DO%29O"
        assert NPClassifierConfig(endpoint="http://np.local:5000/").endpoint == "http://np.local:5000"
        with pytest.raises(ValueError):
            NPClassifierConfig(max_retries=0)
        with pytest.raises(ValueError):
            NPClassifierConfig(timeout_s=0)
        with pytest.raises(ValueError):
            NPClassifierConfig(requests_per_second=-1)

    def test_from_mapping_ignores_unset_and_unknown_keys(self, tmp_path: Path) -> None:
        cfg = NPClassifierConfig.from_mapping(
            {"endpoint": "http://np.local:5000", "timeout_s": "5", "enabled": True, "cache_dir": str(tmp_path)}
        )
        assert cfg.endpoint == "http://np.local:5000"
        assert cfg.timeout_s == 5.0
        assert cfg.max_retries == 3
        assert cfg.cache_dir == tmp_path
        assert NPClassifierConfig.from_mapping(None) == NPClassifierConfig()


class TestNPClassifierClient:
    def test_one_request_per_smiles_then_disk_cache(self, tmp_path: Path) -> None:
        transport = FakeTransport({ASPIRIN: [ok(ASPIRIN_ANSWER)]})
        client = make_client(tmp_path, transport)

        first = client.classify(ASPIRIN)
        assert first.pathway_results == ("Shikimates and Phenylpropanoids",)
        assert first.superclass_results == ("Phenolic acids (C6-C1)",)
        assert first.class_results == ("Simple phenolic acids",)
        assert first.isglycoside is False
        assert first.from_cache is False
        assert NP_METHOD_RE.match(first.method)
        assert first.method == f"upstream:npclassifier@{first.retrieved_at[:10]}"
        assert transport.calls == [NPClassifierConfig().classify_url(ASPIRIN)]
        assert list((tmp_path / "npcache").rglob("*.json"))

        second = client.classify(ASPIRIN)
        assert second.from_cache is True
        assert second.retrieved_at == first.retrieved_at  # the date the service answered
        assert len(transport.calls) == 1
        assert (client.requests_sent, client.cache_hits) == (1, 1)

        # A fresh client on the same cache directory needs no request either.
        again = make_client(tmp_path, transport).classify(ASPIRIN)
        assert again.from_cache is True and len(transport.calls) == 1

    def test_cache_is_keyed_by_endpoint(self, tmp_path: Path) -> None:
        transport = FakeTransport({ASPIRIN: [ok(ASPIRIN_ANSWER)]})
        make_client(tmp_path, transport).classify(ASPIRIN)
        make_client(tmp_path, transport, endpoint="http://np.local:5000").classify(ASPIRIN)
        assert len(transport.calls) == 2
        assert transport.calls[1].startswith("http://np.local:5000/classify?")

    def test_bounded_retries_then_failure_and_nothing_cached(self, tmp_path: Path) -> None:
        transport = FakeTransport({"not-a-smiles": [(500, HTML_500)]})
        sleeps: list[float] = []
        client = NPClassifierClient(
            NPClassifierConfig(cache_dir=tmp_path / "npcache", requests_per_second=0, max_retries=3),
            transport=transport,
            sleep=sleeps.append,
        )
        with pytest.raises(NPClassifierError) as info:
            client.classify("not-a-smiles")
        assert info.value.attempts == 3
        assert info.value.status == 500
        assert "HTTP 500" in str(info.value)
        assert len(transport.calls) == 3
        assert sleeps == [1.0, 2.0]  # back-off between attempts, never after the last
        assert not list((tmp_path / "npcache").rglob("*.json"))

    def test_transient_500_then_success(self, tmp_path: Path) -> None:
        transport = FakeTransport({ASPIRIN: [(500, HTML_500), ok(ASPIRIN_ANSWER)]})
        result = make_client(tmp_path, transport).classify(ASPIRIN)
        assert result.class_results == ("Simple phenolic acids",)
        assert len(transport.calls) == 2

    def test_transport_errors_are_retried_then_reported(self, tmp_path: Path) -> None:
        transport = FakeTransport({ASPIRIN: [NPClassifierTransportError("", "URLError: name resolution failed")]})
        client = make_client(tmp_path, transport, max_retries=2)
        with pytest.raises(NPClassifierError) as info:
            client.classify(ASPIRIN)
        assert info.value.attempts == 2
        assert "name resolution failed" in str(info.value)

    def test_unreachable_endpoint_stops_the_run_but_serves_the_cache(self, tmp_path: Path) -> None:
        # Warm the cache for the peptide, then make the endpoint unreachable.
        warm = FakeTransport({CYCLIC_DIPEPTIDE: [ok(PEPTIDE_ANSWER)]})
        make_client(tmp_path, warm).classify(CYCLIC_DIPEPTIDE)
        down = FakeTransport(
            {
                ASPIRIN: [NPClassifierTransportError("", "URLError: [Errno 8] nodename nor servname provided")],
                "CCO": [ok(ASPIRIN_ANSWER)],
            }
        )
        client = make_client(tmp_path, down, max_retries=2)
        results, failures = client.classify_many([ASPIRIN, "CCO", CYCLIC_DIPEPTIDE])
        assert set(results) == {CYCLIC_DIPEPTIDE}
        assert results[CYCLIC_DIPEPTIDE].from_cache is True
        assert len(down.calls) == 2  # ASPIRIN twice (max_retries); "CCO" never attempted
        assert [f["smiles"] for f in failures] == [ASPIRIN, "CCO"]
        assert failures[0]["attempts"] == 2 and failures[0]["http_status"] is None
        assert failures[1]["attempts"] == 0 and "unreachable" in failures[1]["message"]

    def test_4xx_is_not_retried(self, tmp_path: Path) -> None:
        transport = FakeTransport({ASPIRIN: [(404, b"Not Found")]})
        with pytest.raises(NPClassifierError) as info:
            make_client(tmp_path, transport).classify(ASPIRIN)
        assert info.value.attempts == 1
        assert len(transport.calls) == 1

    def test_requests_are_spaced_at_the_configured_rate(self, tmp_path: Path) -> None:
        transport = FakeTransport({ASPIRIN: [ok(ASPIRIN_ANSWER)], CYCLIC_DIPEPTIDE: [ok(PEPTIDE_ANSWER)]})
        now = [100.0]
        sleeps: list[float] = []

        def sleep(seconds: float) -> None:
            sleeps.append(seconds)
            now[0] += seconds

        client = NPClassifierClient(
            NPClassifierConfig(cache_dir=tmp_path / "npcache", requests_per_second=2.0),
            transport=transport,
            sleep=sleep,
            clock=lambda: now[0],
        )
        client.classify(ASPIRIN)
        client.classify(CYCLIC_DIPEPTIDE)
        assert sleeps == [0.5]

    def test_empty_smiles_is_rejected_without_a_request(self, tmp_path: Path) -> None:
        transport = FakeTransport({})
        with pytest.raises(NPClassifierError):
            make_client(tmp_path, transport).classify("   ")
        assert transport.calls == []

    def test_classify_many_returns_failures_instead_of_raising(self, tmp_path: Path) -> None:
        transport = FakeTransport({ASPIRIN: [ok(ASPIRIN_ANSWER)], "not-a-smiles": [(500, HTML_500)]})
        client = make_client(tmp_path, transport, max_retries=1)
        results, failures = client.classify_many([ASPIRIN, "not-a-smiles", ASPIRIN, "", None])
        assert set(results) == {ASPIRIN}
        assert len(failures) == 1
        assert failures[0]["stage"] == "npclassifier"
        assert failures[0]["smiles"] == "not-a-smiles"
        assert failures[0]["http_status"] == 500
        assert failures[0]["attempts"] == 1
        assert len(transport.calls) == 2  # ASPIRIN once, the bad SMILES once

    def test_run_npclassifier_payload(self, tmp_path: Path) -> None:
        transport = FakeTransport({ASPIRIN: [ok(ASPIRIN_ANSWER)]})
        payload = run_npclassifier([ASPIRIN, ASPIRIN], make_client(tmp_path, transport))
        assert payload["tool"] == "npclassifier"
        assert payload["endpoint"] == DEFAULT_ENDPOINT
        assert payload["results"][0]["pathway_results"] == ["Shikimates and Phenylpropanoids"]
        assert NP_METHOD_RE.match(payload["results"][0]["method"])
        assert payload["failures"] == []
        assert (payload["requests_sent"], payload["cache_hits"]) == (1, 0)


class TestSmilesInputs:
    def test_unique_smiles_keeps_first_seen_order(self) -> None:
        assert unique_smiles([" C ", None, "CC", "C", "", 3, "CC"]) == ["C", "CC"]

    def test_smiles_from_step2_json_and_text(self, tmp_path: Path) -> None:
        step2 = tmp_path / "step2_predictions.json"
        step2.write_text(
            json.dumps({"predictions": [{"predicted_structure_smiles": ASPIRIN}, {}, {"predicted_structure_smiles": ASPIRIN}]})
        )
        assert smiles_from_input(step2) == [ASPIRIN]
        cons = tmp_path / "fungi_bgc_consolidated.json"
        cons.write_text(json.dumps({"bgcs": [{"structure_prediction": {"predicted_structure_smiles": CYCLIC_DIPEPTIDE}}, {}]}))
        assert smiles_from_input(cons) == [CYCLIC_DIPEPTIDE]
        txt = tmp_path / "list.smi"
        txt.write_text(f"# header\n{ASPIRIN} aspirin\n\n{CYCLIC_DIPEPTIDE}\n")
        assert smiles_from_input(txt) == [ASPIRIN, CYCLIC_DIPEPTIDE]
        bad = tmp_path / "other.json"
        bad.write_text(json.dumps({"foo": []}))
        with pytest.raises(ValueError):
            smiles_from_input(bad)


# ---------------------------------------------------------------------- Step 3 records


class TestRuleBasedClass:
    """The only class label FunSuite derives itself is a string rule over the consensus class."""

    @pytest.mark.parametrize(
        ("consensus_class", "expected"),
        [
            ("NRPS", "NRP"),
            ("nrps-like", "NRP"),
            ("Hybrid PKS-NRPS", "Polyketide+NRP"),
            ("T1PKS-NRPS", "Polyketide+NRP"),
            ("T1PKS", "Polyketide"),
            ("HR-PKS", "Polyketide"),
            ("NR-PKS", "Polyketide"),
            ("Terpene", "Terpene"),
            ("Indole", "Alkaloid"),
            ("Alkaloid", "Alkaloid"),
        ],
    )
    def test_known_classes(self, consensus_class: str, expected: str) -> None:
        assert rule_based_class(consensus_class) == expected

    @pytest.mark.parametrize("consensus_class", ["", "Unknown", "RiPP", "Saccharide", "Other", None])
    def test_unmapped_classes_are_none_not_echoed(self, consensus_class: str | None) -> None:
        assert rule_based_class(consensus_class) is None

    def test_method_label_vocabulary(self) -> None:
        assert CLASS_RULE_METHOD == "funsuite-heuristic:class-rule"


def _aspirin_result(**overrides) -> NPClassifierResult:
    fields = {
        "smiles": ASPIRIN,
        "pathway_results": ("Shikimates and Phenylpropanoids",),
        "superclass_results": ("Phenolic acids (C6-C1)",),
        "class_results": ("Simple phenolic acids",),
        "isglycoside": False,
        "endpoint": DEFAULT_ENDPOINT,
        "retrieved_at": "2026-09-23T05:45:18+00:00",
    }
    fields.update(overrides)
    return NPClassifierResult(**fields)


class TestStep3ChemicalClassifier:
    """Test suite for the Step 3 record builder."""

    def test_nrps_record_has_rule_class_and_no_taxonomy(self) -> None:
        classifier = Step3ChemicalClassifier()
        result = classifier.classify_bgc(
            bgc_id="BGC_001",
            consensus_class="NRPS",
            monomers=["D-Phe", "Pro", "Val"],
        )
        assert isinstance(result, ChemicalClassification)
        assert result.bgc_id == "BGC_001"
        assert result.funsuite_rule_based_class == "NRP"
        assert result.method == CLASS_RULE_METHOD
        assert result.metadata["provenance"]["funsuite_rule_based_class"] == CLASS_RULE_METHOD
        assert result.metadata["monomer_count"] == 3
        _assert_no_classyfire(result)
        _assert_no_npclassifier(result)

    def test_hybrid_terpene_indole_rule_classes(self) -> None:
        classifier = Step3ChemicalClassifier()
        cases = {
            "Hybrid PKS-NRPS": "Polyketide+NRP",
            "HR-PKS": "Polyketide",
            "Terpene": "Terpene",
            "Indole": "Alkaloid",
        }
        for consensus_class, expected in cases.items():
            result = classifier.classify_bgc(bgc_id="BGC_X", consensus_class=consensus_class)
            assert result.funsuite_rule_based_class == expected, consensus_class
            assert result.method == CLASS_RULE_METHOD
            _assert_no_classyfire(result)
            _assert_no_npclassifier(result)

    def test_unknown_class_is_not_computed(self) -> None:
        classifier = Step3ChemicalClassifier()
        result = classifier.classify_bgc(bgc_id="BGC_U", consensus_class="Unknown")
        assert result.funsuite_rule_based_class is None
        assert result.method == METHOD_NOT_COMPUTED
        assert result.metadata["provenance"]["funsuite_rule_based_class"] == METHOD_NOT_COMPUTED
        _assert_no_classyfire(result)
        _assert_no_npclassifier(result)

    def test_mibig_class_only_from_hit_never_from_rule(self) -> None:
        classifier = Step3ChemicalClassifier()
        without_hit = classifier.classify_bgc(bgc_id="BGC_A", consensus_class="NRPS")
        assert without_hit.mibig_chemical_class is None
        with_hit = classifier.classify_bgc(
            bgc_id="BGC_B",
            consensus_class="NRPS",
            mibig_hit={"accession": "BGC0000001", "product_class": "Polyketide"},
        )
        assert with_hit.mibig_chemical_class == "Polyketide"
        assert with_hit.funsuite_rule_based_class == "NRP"

    def test_smiles_without_service_answer_yields_no_taxonomy(self) -> None:
        classifier = Step3ChemicalClassifier()
        result = classifier.classify_bgc(
            bgc_id="BGC_C",
            consensus_class="NRPS",
            monomers=["Val", "Phe"],
            smiles=CYCLIC_DIPEPTIDE,
            cyclic_smiles=[CYCLIC_DIPEPTIDE],
            raichu_details={"source_mode": "synthetic", "cyclic_products_count": 1},
        )
        assert result.predicted_structure_smiles == CYCLIC_DIPEPTIDE
        assert result.metadata["is_cyclic"] is True
        assert result.metadata["cyclic_smiles_count"] == 1
        _assert_no_classyfire(result)
        _assert_no_npclassifier(result)

    def test_npclassifier_answer_fills_fields_and_provenance(self) -> None:
        classifier = Step3ChemicalClassifier()
        result = classifier.classify_bgc(
            bgc_id="BGC_N", consensus_class="Other", smiles=ASPIRIN, npclassifier=_aspirin_result()
        )
        _assert_aspirin_taxonomy(result)
        assert result.metadata["provenance"]["npclassifier"] == "upstream:npclassifier@2026-09-23"
        assert result.metadata["npclassifier"]["endpoint"] == DEFAULT_ENDPOINT
        # The record-level method still describes the rule label; per-source provenance is in metadata.
        assert result.method == METHOD_NOT_COMPUTED
        _assert_no_classyfire(result)

    def test_multi_valued_answers_are_joined_and_kept_verbatim(self) -> None:
        answer = _aspirin_result(
            smiles=CYCLIC_DIPEPTIDE,
            pathway_results=("Amino acids and Peptides",),
            superclass_results=("Oligopeptides",),
            class_results=("Cyclic peptides", "Dipeptides"),
        )
        result = Step3ChemicalClassifier().classify_bgc(
            bgc_id="BGC_P", consensus_class="NRPS", smiles=CYCLIC_DIPEPTIDE, npclassifier=answer
        )
        assert result.npclassifier_class == "Cyclic peptides; Dipeptides"
        assert result.metadata["npclassifier"]["class_results"] == ["Cyclic peptides", "Dipeptides"]

    def test_empty_answer_lists_are_null_not_empty_strings(self) -> None:
        answer = _aspirin_result(pathway_results=(), superclass_results=(), class_results=())
        result = Step3ChemicalClassifier().classify_bgc(
            bgc_id="BGC_E", consensus_class="Other", smiles=ASPIRIN, npclassifier=answer
        )
        for field in NPCLASSIFIER_FIELDS:
            assert getattr(result, field) is None, field
        assert result.metadata["provenance"]["npclassifier"] == "upstream:npclassifier@2026-09-23"

    def test_answer_for_another_smiles_is_refused(self) -> None:
        with pytest.raises(ValueError, match="NPClassifier answer is for"):
            Step3ChemicalClassifier().classify_bgc(
                bgc_id="BGC_M", consensus_class="Other", smiles=CYCLIC_DIPEPTIDE, npclassifier=_aspirin_result()
            )

    def test_bgc_mac_prediction_is_passed_through(self) -> None:
        classifier = Step3ChemicalClassifier()
        result = classifier.classify_bgc(
            bgc_id="BGC_M",
            consensus_class="Terpene",
            bgc_mac_prediction="Terpene",
            bgc_mac_probabilities={"Terpene": 0.9, "NRP": 0.1},
        )
        assert result.bgc_mac_prediction == "Terpene"
        assert result.bgc_mac_probabilities == {"Terpene": 0.9, "NRP": 0.1}

    def test_process_sample_end_to_end_without_service(self, tmp_path: Path) -> None:
        classifier = Step3ChemicalClassifier()
        sample_dir = tmp_path / "sample_01"
        structures_dir = sample_dir / "structures"
        structures_dir.mkdir(parents=True)

        step2_payload = {
            "sample_id": "sample_01",
            "predictions": [
                {
                    "bgc_id": "BGC_001",
                    "consensus_class": "NRPS",
                    "predicted_monomer_sequence": ["Phe", "Leu"],
                },
                {
                    "bgc_id": "BGC_002",
                    "consensus_class": "Terpene",
                    "predicted_monomer_sequence": [],
                },
            ],
        }
        with open(structures_dir / "step2_predictions.json", "w") as f:
            json.dump(step2_payload, f)

        transport = FakeTransport({})
        report = classifier.process_sample(
            sample_dir, skip_bgc_mac=True, npclassifier_client=make_client(tmp_path, transport)
        )
        assert isinstance(report, Step3ClassificationReport)
        assert report.total_classified_bgcs == 2
        assert (sample_dir / "classification" / "step3_classification.json").is_file()
        assert (sample_dir / "classification" / "chemical_classification.tsv").is_file()
        for record in report.classifications:
            _assert_no_classyfire(record)
            _assert_no_npclassifier(record)
        assert [c.funsuite_rule_based_class for c in report.classifications] == ["NRP", "Terpene"]
        # No SMILES at all: the service is never contacted.
        assert transport.calls == []
        assert report.metadata["npclassifier_unique_smiles"] == 0
        assert report.metadata["npclassifier_classified"] == 0
        assert report.metadata["npclassifier_warnings"] == []
        assert report.metadata["npclassifier_skipped"] is False

    def test_process_sample_queries_each_unique_smiles_once(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "sample_np"
        structures_dir = sample_dir / "structures"
        structures_dir.mkdir(parents=True)
        step2_payload = {
            "sample_id": "sample_np",
            "predictions": [
                {"bgc_id": "BGC_A", "consensus_class": "NRPS", "predicted_structure_smiles": ASPIRIN},
                {"bgc_id": "BGC_B", "consensus_class": "T1PKS", "predicted_structure_smiles": ASPIRIN},
                {"bgc_id": "BGC_C", "consensus_class": "NRPS", "predicted_structure_smiles": "not-a-smiles"},
                {"bgc_id": "BGC_D", "consensus_class": "Terpene"},
            ],
        }
        (structures_dir / "step2_predictions.json").write_text(json.dumps(step2_payload))
        transport = FakeTransport({ASPIRIN: [ok(ASPIRIN_ANSWER)], "not-a-smiles": [(500, HTML_500)]})
        client = make_client(tmp_path, transport, max_retries=2)

        report = Step3ChemicalClassifier().process_sample(sample_dir, skip_bgc_mac=True, npclassifier_client=client)

        by_id = {c.bgc_id: c for c in report.classifications}
        _assert_aspirin_taxonomy(by_id["BGC_A"])
        _assert_aspirin_taxonomy(by_id["BGC_B"])
        _assert_no_npclassifier(by_id["BGC_C"])
        _assert_no_npclassifier(by_id["BGC_D"])
        assert by_id["BGC_C"].predicted_structure_smiles == "not-a-smiles"
        # ASPIRIN once (shared by two BGCs), the bad SMILES twice (max_retries=2), nothing for BGC_D.
        assert len(transport.calls) == 3
        meta = report.metadata
        assert meta["npclassifier_endpoint"] == DEFAULT_ENDPOINT
        assert meta["npclassifier_unique_smiles"] == 2
        assert meta["npclassifier_classified"] == 2
        assert meta["npclassifier_requests_sent"] == 3
        assert meta["npclassifier_cache_hits"] == 0
        assert len(meta["npclassifier_warnings"]) == 1
        assert meta["npclassifier_warnings"][0]["smiles"] == "not-a-smiles"
        assert meta["npclassifier_warnings"][0]["http_status"] == 500

        # The written JSON and TSV carry the same values.
        written = json.loads((sample_dir / "classification" / "step3_classification.json").read_text())
        rec_a = next(c for c in written["classifications"] if c["bgc_id"] == "BGC_A")
        assert rec_a["npclassifier_pathway"] == "Shikimates and Phenylpropanoids"
        assert NP_METHOD_RE.match(rec_a["metadata"]["provenance"]["npclassifier"])
        with open(sample_dir / "classification" / "chemical_classification.tsv", encoding="utf-8", newline="") as f:
            rows = {r["bgc_id"]: r for r in csv.DictReader(f, delimiter="\t")}
        assert rows["BGC_A"]["npclassifier_class"] == "Simple phenolic acids"
        assert rows["BGC_C"]["npclassifier_class"] == "N/A"
        assert rows["BGC_D"]["npclassifier_pathway"] == "N/A"

    def test_process_sample_skip_npclassifier_makes_no_request(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "sample_skip"
        structures_dir = sample_dir / "structures"
        structures_dir.mkdir(parents=True)
        (structures_dir / "step2_predictions.json").write_text(
            json.dumps({"predictions": [{"bgc_id": "BGC_A", "consensus_class": "NRPS", "predicted_structure_smiles": ASPIRIN}]})
        )
        transport = FakeTransport({ASPIRIN: [ok(ASPIRIN_ANSWER)]})
        report = Step3ChemicalClassifier().process_sample(
            sample_dir, skip_bgc_mac=True, skip_npclassifier=True, npclassifier_client=make_client(tmp_path, transport)
        )
        assert transport.calls == []
        _assert_no_npclassifier(report.classifications[0])
        assert report.metadata["npclassifier_skipped"] is True
        assert report.metadata["npclassifier_endpoint"] is None
        assert report.metadata["npclassifier_unique_smiles"] == 1

    def test_process_consolidated_report_copies_mibig_hit_class(self, tmp_path: Path) -> None:
        classifier = Step3ChemicalClassifier()
        sample_dir = tmp_path / "sample_02"
        cons_dir = sample_dir / "consolidated"
        cons_dir.mkdir(parents=True)
        payload = {
            "sample_id": "sample_02",
            "bgcs": [
                {
                    "consolidated_id": "BGC_001_scaffold_1",
                    "consensus_class": "T1PKS",
                    "mibig_top_hit": {"accession": "BGC0000002", "product_class": "Polyketide"},
                    "structure_prediction": {"predicted_structure_smiles": ASPIRIN},
                },
                {
                    "consolidated_id": "BGC_002_scaffold_1",
                    "consensus_class": "Other",
                },
            ],
        }
        with open(cons_dir / "fungi_bgc_consolidated.json", "w") as f:
            json.dump(payload, f)

        transport = FakeTransport({ASPIRIN: [ok(ASPIRIN_ANSWER)]})
        report = classifier.process_sample(sample_dir, skip_bgc_mac=True, npclassifier_client=make_client(tmp_path, transport))
        by_id = {c.bgc_id: c for c in report.classifications}
        assert by_id["BGC_001_scaffold_1"].mibig_chemical_class == "Polyketide"
        assert by_id["BGC_001_scaffold_1"].funsuite_rule_based_class == "Polyketide"
        _assert_aspirin_taxonomy(by_id["BGC_001_scaffold_1"])
        assert by_id["BGC_002_scaffold_1"].mibig_chemical_class is None
        assert by_id["BGC_002_scaffold_1"].funsuite_rule_based_class is None
        assert by_id["BGC_002_scaffold_1"].method == METHOD_NOT_COMPUTED
        _assert_no_npclassifier(by_id["BGC_002_scaffold_1"])
        assert len(transport.calls) == 1


# ------------------------------------------------------------------------------- CLI


def _write_step2(sample_dir: Path, smiles: str) -> None:
    structures_dir = sample_dir / "structures"
    structures_dir.mkdir(parents=True)
    step2_payload = {
        "sample_id": sample_dir.name,
        "predictions": [
            {
                "bgc_id": "BGC_TEST",
                "consensus_class": "NRPS",
                "predicted_monomer_sequence": ["Val", "Phe"],
                "predicted_structure_smiles": smiles,
                "predicted_structure_cyclic_smiles": [smiles],
                "raichu_details": {"source_mode": "synthetic", "cyclic_products_count": 1},
            }
        ],
    }
    with open(structures_dir / "step2_predictions.json", "w") as f:
        json.dump(step2_payload, f)


class TestStep3CliIntegration:
    """Test CLI parser and command dispatch for Step 3."""

    def test_cli_parser_classify(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["classify", "results/sample"])
        assert args.command == "classify"
        assert args.sample_dir_or_json == "results/sample"
        assert args.skip_npclassifier is False
        assert args.npclassifier_endpoint is None

    def test_cli_parser_npclassifier_options(self) -> None:
        parser = build_parser()
        args = parser.parse_args(
            ["classify", "results/sample", "--skip-npclassifier", "--npclassifier-endpoint", "http://np.local:5000",
             "--npclassifier-timeout", "5", "--npclassifier-retries", "2", "--npclassifier-rate", "0", "--npclassifier-cache-dir", "/tmp/npc"]
        )
        assert args.skip_npclassifier is True
        assert (args.npclassifier_endpoint, args.npclassifier_timeout, args.npclassifier_retries) == ("http://np.local:5000", 5.0, 2)
        assert (args.npclassifier_rate, args.npclassifier_cache_dir) == (0.0, "/tmp/npc")
        standalone = parser.parse_args(["npclassifier", "--smiles", ASPIRIN, "--endpoint", "http://np.local:5000", "--rate", "0"])
        assert standalone.command == "npclassifier"
        assert standalone.smiles == ASPIRIN
        assert standalone.npclassifier_endpoint == "http://np.local:5000"

    def test_cli_parser_aliases(self) -> None:
        parser = build_parser()
        args1 = parser.parse_args(["classify-chemical", "results/sample"])
        assert args1.command == "classify-chemical"

        args2 = parser.parse_args(["step3", "results/sample"])
        assert args2.command == "step3"

    def test_cli_execution_end_to_end_skipping_the_service(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "test_sample"
        _write_step2(sample_dir, CYCLIC_DIPEPTIDE)

        # Pre-flight is host-dependent (BGC-MAC checkpoints); it has its own tests.
        with patch("funsuite_bgc_np.cli.ensure_tool_ready"), patch(
            "funsuite_bgc_np.npclassifier.urllib_transport", side_effect=AssertionError("no network")
        ):
            rc = main(["classify", str(sample_dir), "--skip-bgc-mac", "--skip-npclassifier", "--log-dir", str(tmp_path / "logs")])
        assert rc == 0
        json_out = sample_dir / "classification" / "step3_classification.json"
        assert json_out.is_file()
        with open(json_out, "r", encoding="utf-8") as f:
            report_data = json.load(f)
        assert report_data["total_classified_bgcs"] == 1
        assert report_data["metadata"]["raichu_structures_classified"] == 1
        assert report_data["metadata"]["npclassifier_skipped"] is True
        c0 = report_data["classifications"][0]
        assert c0["predicted_structure_smiles"] == CYCLIC_DIPEPTIDE
        assert c0["funsuite_rule_based_class"] == "NRP"
        assert c0["method"] == "funsuite-heuristic:class-rule"
        for field in CLASSYFIRE_FIELDS + NPCLASSIFIER_FIELDS:
            assert c0[field] is None, field
        assert c0["scaffold_family"] is None
        assert c0["confidence"] is None
        assert c0["metadata"]["provenance"]["classyfire"] == "not_computed"
        assert c0["metadata"]["provenance"]["npclassifier"] == "not_computed"

        tsv_out = sample_dir / "classification" / "chemical_classification.tsv"
        assert tsv_out.is_file()
        with open(tsv_out, encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f, delimiter="\t"))
        assert len(rows) == 1
        row = rows[0]
        assert row["predicted_structure_smiles"] == CYCLIC_DIPEPTIDE
        assert row["funsuite_rule_based_class"] == "NRP"
        assert row["method"] == "funsuite-heuristic:class-rule"
        for field in CLASSYFIRE_FIELDS + NPCLASSIFIER_FIELDS + ("scaffold_family", "confidence"):
            assert row[field] == "N/A", field

    def test_cli_execution_with_scripted_service(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "np_sample"
        _write_step2(sample_dir, ASPIRIN)
        transport = FakeTransport({ASPIRIN: [ok(ASPIRIN_ANSWER)]})
        with patch("funsuite_bgc_np.cli.ensure_tool_ready"), patch("funsuite_bgc_np.npclassifier.urllib_transport", transport):
            rc = main(
                ["classify", str(sample_dir), "--skip-bgc-mac", "--npclassifier-rate", "0",
                 "--npclassifier-cache-dir", str(tmp_path / "npcache"), "--log-dir", str(tmp_path / "logs")]
            )
        assert rc == 0
        assert len(transport.calls) == 1
        report_data = json.loads((sample_dir / "classification" / "step3_classification.json").read_text())
        c0 = report_data["classifications"][0]
        assert c0["npclassifier_pathway"] == "Shikimates and Phenylpropanoids"
        assert c0["npclassifier_superclass"] == "Phenolic acids (C6-C1)"
        assert c0["npclassifier_class"] == "Simple phenolic acids"
        assert NP_METHOD_RE.match(c0["metadata"]["provenance"]["npclassifier"])
        assert c0["metadata"]["npclassifier"]["isglycoside"] is False
        assert report_data["metadata"]["npclassifier_classified"] == 1
        with open(sample_dir / "classification" / "chemical_classification.tsv", encoding="utf-8", newline="") as f:
            row = next(csv.DictReader(f, delimiter="\t"))
        assert row["npclassifier_pathway"] == "Shikimates and Phenylpropanoids"

    def test_cli_rejects_invalid_npclassifier_settings_before_any_work(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "bad_sample"
        _write_step2(sample_dir, ASPIRIN)
        with patch("funsuite_bgc_np.cli.ensure_tool_ready"), pytest.raises(RuntimeError, match="npclassifier.endpoint"):
            main(["classify", str(sample_dir), "--skip-bgc-mac", "--npclassifier-endpoint", "ftp://nowhere", "--log-dir", str(tmp_path / "logs")])
        assert not (sample_dir / "classification").exists()

    def test_standalone_npclassifier_command(self, tmp_path: Path) -> None:
        transport = FakeTransport({ASPIRIN: [ok(ASPIRIN_ANSWER)], "not-a-smiles": [(500, HTML_500)]})
        out = tmp_path / "np.json"
        with patch("funsuite_bgc_np.npclassifier.urllib_transport", transport):
            rc = main(["npclassifier", "--smiles", ASPIRIN, "--rate", "0", "--cache-dir", str(tmp_path / "npcache"),
                       "--output", str(out), "--log-dir", str(tmp_path / "logs")])
        assert rc == 0
        payload = json.loads(out.read_text())
        assert payload["results"][0]["pathway_results"] == ["Shikimates and Phenylpropanoids"]
        assert payload["failures"] == []

        smi = tmp_path / "list.smi"
        smi.write_text("not-a-smiles\n")
        with patch("funsuite_bgc_np.npclassifier.urllib_transport", transport):
            rc = main(["npclassifier", "--input", str(smi), "--rate", "0", "--retries", "1",
                       "--cache-dir", str(tmp_path / "npcache"), "--output", str(out), "--log-dir", str(tmp_path / "logs2")])
        assert rc == 1  # every SMILES failed
        payload = json.loads(out.read_text())
        assert payload["results"] == []
        assert payload["failures"][0]["http_status"] == 500
