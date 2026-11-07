"""Deep-PK REST adapter (T91): the client, Bioactivity & Properties integration and the CLI.

Every answer replayed here is a real one recorded from the public service on 2026-09-28
(``tests/fixtures/deeppk/``, provenance in its README); no test touches the network except the
``integration`` one at the end.
"""

from __future__ import annotations

import collections
import hashlib
import io
import json
import logging
import os
from pathlib import Path
from unittest.mock import patch

import pytest

from funsuite_bgc_np import deeppk
from funsuite_bgc_np.cli import main
from funsuite_bgc_np.consolidation.models import BioactivityProperties, BioactivityPropertiesReport
from funsuite_bgc_np.deeppk import (
    DeepPKClient,
    DeepPKConfig,
    DeepPKError,
    DeepPKJobError,
    DeepPKResponseError,
    DeepPKUnavailableError,
    check_deeppk_health,
    parse_molecule_record,
    parse_poll_response,
    parse_submit_response,
    run_deeppk,
)
from funsuite_bgc_np import bioactivity_properties as bioactivity_properties_mod
from funsuite_bgc_np.bioactivity_properties import (
    BioactivityPropertiesPredictor,
)

FIXTURES = Path(__file__).parent / "fixtures" / "deeppk"
ASPIRIN = "CC(=O)Oc1ccccc1C(=O)O"
ASPIRIN_OTHER_SPELLING = "OC(=O)c1ccccc1OC(C)=O"
CAFFEINE = "Cn1cnc2c1c(=O)n(C)c(=O)n2C"
ASPIRIN_JOB = "admet_1790618056.4380455"
EXPECTED_CATEGORIES = {
    "Absorption": 8,
    "Distribution": 5,
    "Metabolism": 13,
    "Excretion": 3,
    "Toxicity": 35,
    "General Properties": 9,
}


def fx(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def records(name: str) -> dict:
    return json.loads(json.loads(fx(name)))


class FakeService:
    """Replays scripted ``(status, body)`` answers (or raises) and records every request."""

    def __init__(self, script: list) -> None:
        self.script = list(script)
        self.requests: list[tuple[str, str, bytes, dict[str, str]]] = []

    def __call__(self, method: str, url: str, body: bytes, headers: dict[str, str], timeout_s: float):
        self.requests.append((method, url, body, headers))
        if not self.script:
            raise AssertionError(f"unexpected {method} request")
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        status, answer = item
        return status, {"content-type": "application/json"}, answer


class FakeTime:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds

    def clock(self) -> float:
        return self.now


def make_client(tmp_path: Path, script: list, **cfg) -> tuple[DeepPKClient, FakeService, FakeTime]:
    service, fake_time = FakeService(script), FakeTime()
    config = DeepPKConfig(cache_dir=tmp_path / "cache", **cfg)
    client = DeepPKClient(config, transport=service, sleep=fake_time.sleep, clock=fake_time.clock, canonical_fn=lambda s: s)
    return client, service, fake_time


ASPIRIN_JOB_SCRIPT = [
    (200, fx("submit_aspirin_job_id.json")),
    (200, fx("poll_running.json")),
    (200, fx("poll_done_aspirin.json")),
]


# ------------------------------------------------------------------------------ parsing


class TestRecordedAnswers:
    def test_finished_job_is_a_json_string_with_73_endpoints(self) -> None:
        answer = parse_poll_response(200, fx("poll_done_aspirin.json"), ASPIRIN_JOB)
        assert list(answer) == ["0"]
        smiles, endpoints = parse_molecule_record(answer["0"])
        assert smiles == ASPIRIN
        assert len(endpoints) == 73
        assert collections.Counter(e.category for e in endpoints) == EXPECTED_CATEGORIES
        assert collections.Counter(e.task for e in endpoints) == {"classification": 49, "regression": 24}
        by_name = {(e.category, e.name): e for e in endpoints}
        herg = by_name[("Toxicity", "hERG Blockers")]
        assert (herg.task, herg.prediction, herg.probability) == ("classification", "Safe", 0.003)
        assert herg.interpretation == "Safe  (High Confidence)"
        logp = by_name[("General Properties", "Log(P)")]
        assert (logp.task, logp.prediction, logp.probability) == ("regression", 1.3, None)
        assert logp.interpretation == "Proper Value: 0 to 3 log mol/L"
        caco2 = by_name[("Absorption", "Caco-2 (logPaap)")]
        assert (caco2.prediction, caco2.interpretation) == (-4.92, "None")  # verbatim, never cleaned

    def test_batch_records_follow_submission_order_and_echo_the_smiles(self) -> None:
        answer = parse_poll_response(200, fx("poll_done_caffeine_aspirin.json"), "admet_1790618415.4170666")
        assert [answer[k]["SMILES"] for k in ("0", "1")] == [CAFFEINE, ASPIRIN_OTHER_SPELLING]
        # Two spellings of aspirin: identical values for every endpoint (why the cache key is canonical).
        _s, single = parse_molecule_record(records("poll_done_aspirin.json")["0"])
        _s, batched = parse_molecule_record(answer["1"])
        assert single == batched

    def test_submission_answers(self) -> None:
        assert parse_submit_response(200, fx("submit_aspirin_job_id.json")) == ASPIRIN_JOB
        with pytest.raises(DeepPKJobError, match="No valid molecules were provided"):
            parse_submit_response(200, fx("submit_invalid_smiles_refused.json"))
        with pytest.raises(DeepPKResponseError, match="pred_type") as excinfo:
            parse_submit_response(400, fx("submit_pred_type_ADMET_http400.json"))
        assert excinfo.value.status == 400 and not excinfo.value.retryable

    def test_poll_answers(self) -> None:
        assert parse_poll_response(200, fx("poll_running.json"), ASPIRIN_JOB) is None
        with pytest.raises(DeepPKJobError, match="ERROR while running!") as excinfo:
            parse_poll_response(200, fx("poll_batch_with_invalid_smiles_error.json"), "admet_1790618172.9686368")
        assert excinfo.value.job_id == "admet_1790618172.9686368"
        for name in ("poll_unknown_job_http500.json", "poll_query_string_http500.json"):
            with pytest.raises(DeepPKResponseError) as excinfo:
                parse_poll_response(500, fx(name), "admet_1000000000.0")
            assert excinfo.value.retryable

    @pytest.mark.parametrize(
        "body",
        [
            b"<html><body>Service Unavailable</body></html>",
            b'{"unexpected": 1}',
            b'"not json inside"',
            b'{"a": {"SMILES": "C"}}',
        ],
    )
    def test_a_malformed_answer_is_refused(self, body: bytes) -> None:
        with pytest.raises(DeepPKResponseError):
            parse_poll_response(200, body, "job")

    @pytest.mark.parametrize(
        "mutate, message",
        [
            (lambda r: r.pop("SMILES"), "lacks its SMILES"),
            (lambda r: r.__setitem__("[Toxicity/hERG Blockers] Unit", "none"), "unexpected key"),
            (lambda r: r.__setitem__("[Toxicity/hERG Blockers] Predictions", None), "prediction is None"),
            (lambda r: r.__setitem__("[Toxicity/hERG Blockers] Probability", "high"), "probability is 'high'"),
            (lambda r: r.pop("[Toxicity/hERG Blockers] Predictions"), "has no prediction"),
        ],
    )
    def test_a_record_off_the_verified_shape_is_refused(self, mutate, message: str) -> None:
        record = records("poll_done_aspirin.json")["0"]
        mutate(record)
        with pytest.raises(DeepPKResponseError, match=message):
            parse_molecule_record(record)

    def test_the_documented_dash_probability_reads_as_none(self) -> None:
        _s, (endpoint,) = parse_molecule_record(
            {"SMILES": "C", "[General Properties/Boiling Point] Predictions": 474.788,
             "[General Properties/Boiling Point] Probability": "-"}
        )
        assert (endpoint.task, endpoint.probability, endpoint.interpretation) == ("regression", None, None)


class TestConfig:
    def test_pred_type_is_lower_cased_and_checked(self) -> None:
        assert DeepPKConfig(pred_type="ADMET").pred_type == "admet"
        with pytest.raises(ValueError, match="pred_type"):
            DeepPKConfig(pred_type="general_properties")

    def test_from_mapping(self, tmp_path: Path) -> None:
        cfg = DeepPKConfig.from_mapping(
            {"enabled": True, "endpoint": "http://dp.local/api/predict", "pred_type": "toxicity",
             "timeout_s": 5, "max_retries": 2, "poll_interval_s": 3, "job_timeout_s": 90,
             "cache_dir": str(tmp_path / "c")}
        )
        assert (cfg.endpoint, cfg.pred_type, cfg.timeout_s, cfg.max_retries) == ("http://dp.local/api/predict", "toxicity", 5.0, 2)
        assert (cfg.poll_interval_s, cfg.job_timeout_s, cfg.cache_dir) == (3.0, 90.0, tmp_path / "c")
        assert DeepPKConfig.from_mapping(None) == DeepPKConfig()
        for bad in ({"poll_interval_s": 0}, {"job_timeout_s": -1}, {"max_retries": 0}, {"timeout_s": 0}):
            with pytest.raises(ValueError):
                DeepPKConfig.from_mapping(bad)


# ------------------------------------------------------------------------------ client


class TestClient:
    def test_one_molecule_submit_poll_parse_and_cache(self, tmp_path: Path) -> None:
        client, service, fake_time = make_client(tmp_path, ASPIRIN_JOB_SCRIPT, poll_interval_s=20)
        results, failures = client.predict_many([ASPIRIN, ASPIRIN, None, "  "])
        assert failures == []
        result = results[ASPIRIN]
        assert (result.job_id, result.submitted_smiles, result.from_cache) == (ASPIRIN_JOB, ASPIRIN, False)
        assert len(result.endpoints) == 73
        assert result.method.startswith("upstream:deep-pk@20") and len(result.method) == len("upstream:deep-pk@YYYY-MM-DD")

        post, poll1, poll2 = service.requests
        assert post[0] == "POST" and post[1] == deeppk.DEFAULT_ENDPOINT
        assert post[3]["Content-Type"].startswith("multipart/form-data; boundary=")
        assert b'name="smiles"\r\n\r\nCC(=O)Oc1ccccc1C(=O)O\r\n' in post[2]
        assert b'name="pred_type"\r\n\r\nadmet\r\n' in post[2]
        # The poll is a GET with the job id as a form body (a query string answers HTTP 500).
        for poll in (poll1, poll2):
            assert poll[:3] == ("GET", deeppk.DEFAULT_ENDPOINT, b"job_id=admet_1790618056.4380455")
            assert poll[3]["Content-Type"] == "application/x-www-form-urlencoded"
        assert fake_time.sleeps == [20, 20]
        assert (client.requests_sent, client.cache_hits) == (3, 0)
        # T452: the job also records the SHA-256 of the response that ended it (the final poll, as received)
        assert client.jobs == [
            {
                "job_id": ASPIRIN_JOB, "molecules": 1, "status": "done", "seconds": 40.0, "records": 1,
                "response_sha256": hashlib.sha256(fx("poll_done_aspirin.json")).hexdigest(),
            }
        ]

        # A second run sends nothing: the answer comes from the cache with its original date.
        again, service2, _t = make_client(tmp_path, [])
        cached, failures = again.predict_many([ASPIRIN])
        assert failures == [] and service2.requests == []
        assert cached[ASPIRIN].from_cache and cached[ASPIRIN].retrieved_at == result.retrieved_at
        assert cached[ASPIRIN].endpoints == result.endpoints
        assert again.cache_hits == 1

    def test_several_molecules_go_out_as_one_smiles_file_job(self, tmp_path: Path) -> None:
        script = [(200, b'{"job_id": "admet_1790618415.4170666"}'), (200, fx("poll_done_caffeine_aspirin.json"))]
        client, service, _t = make_client(tmp_path, script)
        results, failures = client.predict_many([CAFFEINE, ASPIRIN_OTHER_SPELLING])
        assert failures == [] and list(results) == [CAFFEINE, ASPIRIN_OTHER_SPELLING]
        body = service.requests[0][2]
        assert b'name="smiles_file"; filename="funsuite_deeppk.smi"' in body
        assert f"SMILES\n{CAFFEINE}\n{ASPIRIN_OTHER_SPELLING}\n".encode() in body
        assert b'name="smiles"\r\n' not in body
        assert {r.job_id for r in results.values()} == {"admet_1790618415.4170666"}

    def test_a_failed_batch_is_resubmitted_one_molecule_at_a_time(self, tmp_path: Path) -> None:
        script = [
            (200, b'{"job_id": "admet_1790618172.9686368"}'),
            (200, fx("poll_batch_with_invalid_smiles_error.json")),
            *ASPIRIN_JOB_SCRIPT,
            (200, fx("submit_invalid_smiles_refused.json")),
        ]
        client, service, fake_time = make_client(tmp_path, script)
        results, failures = client.predict_many([ASPIRIN, "not-a-smiles"])
        assert list(results) == [ASPIRIN]
        assert failures == [
            {
                "stage": "deeppk",
                "smiles": "not-a-smiles",
                "message": "Deep-PK refused the input: No valid molecules were provided. Or your input is not in the requested format",
                "job_id": None,
            }
        ]
        assert [j["status"] for j in client.jobs] == ["failed", "done", "failed"]
        assert "ERROR while running!" in client.jobs[0]["message"]
        assert len(service.requests) == 6 and fake_time.sleeps == [30.0, 30.0, 30.0]

    def test_refused_molecules_are_each_named_and_submissions_spaced(self, tmp_path: Path) -> None:
        refused = (200, fx("submit_invalid_smiles_refused.json"))
        client, service, fake_time = make_client(tmp_path, [refused, refused, refused])
        results, failures = client.predict_many(["not-a-smiles", "Xx"])
        assert results == {} and [f["smiles"] for f in failures] == ["not-a-smiles", "Xx"]
        assert len(service.requests) == 3
        assert fake_time.sleeps == [deeppk.SUBMIT_SPACING_S, deeppk.SUBMIT_SPACING_S]

    def test_a_single_molecule_failure_is_recorded_not_raised(self, tmp_path: Path) -> None:
        client, _service, _t = make_client(tmp_path, [(200, fx("submit_invalid_smiles_refused.json"))])
        results, failures = client.predict_many(["not-a-smiles"])
        assert results == {} and failures[0]["smiles"] == "not-a-smiles"

    def test_a_molecule_without_a_record_is_a_failure(self, tmp_path: Path) -> None:
        script = [(200, b'{"job_id": "j"}'), (200, fx("poll_done_caffeine_aspirin.json"))]
        client, _service, _t = make_client(tmp_path, script)
        results, failures = client.predict_many([CAFFEINE, ASPIRIN_OTHER_SPELLING, "CCO"])
        assert list(results) == [CAFFEINE, ASPIRIN_OTHER_SPELLING]
        assert failures == [{"stage": "deeppk", "smiles": "CCO", "message": "Deep-PK job j returned no record for this molecule", "job_id": "j"}]

    def test_a_record_for_another_smiles_stops_the_run(self, tmp_path: Path) -> None:
        script = [(200, b'{"job_id": "j"}'), (200, fx("poll_done_caffeine_aspirin.json"))]
        client, _service, _t = make_client(tmp_path, script)
        with pytest.raises(DeepPKResponseError, match="not the submitted"):
            client.predict_many([ASPIRIN_OTHER_SPELLING, CAFFEINE])
        assert not list((tmp_path / "cache").rglob("*.json"))

    def test_an_unreachable_service_fails_loudly_after_the_retries(self, tmp_path: Path) -> None:
        down = DeepPKUnavailableError("URLError: <urlopen error [Errno 8] nodename nor servname provided>")
        client, service, fake_time = make_client(tmp_path, [down, down, down])
        with pytest.raises(DeepPKUnavailableError, match="after 3 attempt") as excinfo:
            client.predict_many([ASPIRIN])
        assert "opt-in" in str(excinfo.value) and "--skip-deeppk" not in str(excinfo.value)
        assert len(service.requests) == 3 and fake_time.sleeps == [5.0, 10.0]
        assert client.jobs[0]["status"] == "failed"

    def test_a_persistent_server_error_while_polling_fails_loudly(self, tmp_path: Path) -> None:
        error = (500, fx("poll_unknown_job_http500.json"))
        client, _service, _t = make_client(tmp_path, [(200, fx("submit_aspirin_job_id.json")), error, error, error])
        with pytest.raises(DeepPKUnavailableError, match="Internal Server Error"):
            client.predict_many([ASPIRIN])

    def test_a_transient_server_error_is_retried(self, tmp_path: Path) -> None:
        script = [ASPIRIN_JOB_SCRIPT[0], (500, fx("poll_unknown_job_http500.json")), ASPIRIN_JOB_SCRIPT[2]]
        client, _service, _t = make_client(tmp_path, script)
        results, failures = client.predict_many([ASPIRIN])
        assert ASPIRIN in results and failures == []

    def test_a_bad_request_is_not_retried(self, tmp_path: Path) -> None:
        client, service, _t = make_client(tmp_path, [(400, fx("submit_pred_type_ADMET_http400.json"))])
        with pytest.raises(DeepPKResponseError, match="HTTP 400"):
            client.predict_many([ASPIRIN])
        assert len(service.requests) == 1

    def test_a_job_past_its_deadline_fails_loudly(self, tmp_path: Path) -> None:
        running = (200, fx("poll_running.json"))
        client, service, _t = make_client(
            tmp_path, [ASPIRIN_JOB_SCRIPT[0], running, running, running], poll_interval_s=30, job_timeout_s=90
        )
        with pytest.raises(DeepPKUnavailableError, match=f"{ASPIRIN_JOB} was still running after 90 s"):
            client.predict_many([ASPIRIN])
        assert len(service.requests) == 4

    # -- T433, decision 53: Bioactivity & Properties asks for the failure to be recorded, not raised

    def test_a_service_error_is_recorded_per_molecule_when_asked(self, tmp_path: Path) -> None:
        down = DeepPKUnavailableError("URLError: <urlopen error [Errno 61] Connection refused>")
        client, service, _t = make_client(tmp_path, [down, down, down])
        results, failures = client.predict_many([ASPIRIN, CAFFEINE], record_service_errors=True)
        assert results == {}
        assert [f["smiles"] for f in failures] == [ASPIRIN, CAFFEINE]
        assert len({f["message"] for f in failures}) == 1 and "after 3 attempt" in failures[0]["message"]
        assert "Connection refused" in failures[0]["message"] and failures[0]["stage"] == "deeppk"
        assert client.service_error == failures[0]["message"]
        assert len(service.requests) == 3  # the retries of one logical call, then it stops

    def test_the_default_still_raises_and_a_later_call_forgets_the_error(self, tmp_path: Path) -> None:
        down = DeepPKUnavailableError("URLError: offline")
        client, _service, _t = make_client(tmp_path, [down, down, down, down, down, down, *ASPIRIN_JOB_SCRIPT])
        with pytest.raises(DeepPKUnavailableError):
            client.predict_many([ASPIRIN])
        assert client.service_error is None  # raised, not recorded
        client.predict_many([ASPIRIN], record_service_errors=True)
        assert client.service_error is not None
        results, failures = client.predict_many([ASPIRIN], record_service_errors=True)
        assert ASPIRIN in results and failures == [] and client.service_error is None

    def test_answers_already_held_are_kept_when_the_service_then_fails(self, tmp_path: Path) -> None:
        seed, _service, _t = make_client(tmp_path, ASPIRIN_JOB_SCRIPT)
        seed.predict_many([ASPIRIN])  # now in the cache
        down = DeepPKUnavailableError("URLError: offline")
        client, service, _t = make_client(tmp_path, [down, down, down])
        results, failures = client.predict_many([ASPIRIN, CAFFEINE], record_service_errors=True)
        assert list(results) == [ASPIRIN] and results[ASPIRIN].from_cache
        assert [f["smiles"] for f in failures] == [CAFFEINE]
        assert len(service.requests) == 3

    def test_the_jobs_after_a_failed_one_are_not_submitted(self, tmp_path: Path) -> None:
        down = DeepPKUnavailableError("URLError: offline")
        client, service, _t = make_client(tmp_path, [down, down, down])
        with patch.object(deeppk, "MAX_MOLECULES_PER_JOB", 1):
            results, failures = client.predict_many([ASPIRIN, CAFFEINE, "CCO"], record_service_errors=True)
        assert results == {} and len(service.requests) == 3  # one job tried, the others never sent
        first, second, third = failures
        assert first["smiles"] == ASPIRIN and first["message"] == client.service_error
        for later in (second, third):
            assert later["message"] == f"not submitted: the service failed earlier in this run: {client.service_error}"

    def test_a_failure_in_the_one_at_a_time_pass_keeps_the_molecules_already_answered(self, tmp_path: Path) -> None:
        down = DeepPKUnavailableError("URLError: offline")
        script = [
            (200, b'{"job_id": "admet_1790618172.9686368"}'),
            (200, fx("poll_batch_with_invalid_smiles_error.json")),
            *ASPIRIN_JOB_SCRIPT,
            down, down, down,
        ]
        client, _service, _t = make_client(tmp_path, script)
        results, failures = client.predict_many([ASPIRIN, CAFFEINE], record_service_errors=True)
        assert list(results) == [ASPIRIN]
        assert [f["smiles"] for f in failures] == [CAFFEINE] and failures[0]["message"] == client.service_error

    def test_an_answer_of_an_unknown_shape_is_recorded_too(self, tmp_path: Path) -> None:
        script = [(200, b'{"job_id": "j"}'), (200, fx("poll_done_caffeine_aspirin.json"))]
        client, _service, _t = make_client(tmp_path, script)
        results, failures = client.predict_many([ASPIRIN_OTHER_SPELLING, CAFFEINE], record_service_errors=True)
        assert results == {} and len(failures) == 2
        assert "not the submitted" in failures[0]["message"] and client.service_error == failures[0]["message"]
        assert not list((tmp_path / "cache").rglob("*.json"))

    def test_every_spelling_of_a_molecule_the_service_did_not_answer_gets_the_failure(self, tmp_path: Path) -> None:
        down = DeepPKUnavailableError("URLError: offline")
        service, fake_time = FakeService([down, down, down]), FakeTime()
        client = DeepPKClient(
            DeepPKConfig(cache_dir=tmp_path / "cache"),
            transport=service,
            sleep=fake_time.sleep,
            clock=fake_time.clock,
            canonical_fn=lambda s: "aspirin" if s in (ASPIRIN, ASPIRIN_OTHER_SPELLING) else s,
        )
        results, failures = client.predict_many([ASPIRIN, ASPIRIN_OTHER_SPELLING], record_service_errors=True)
        assert results == {} and [f["smiles"] for f in failures] == [ASPIRIN, ASPIRIN_OTHER_SPELLING]
        assert failures[1]["message"].endswith(f"(this molecule was submitted once, as {ASPIRIN!r})")

    def test_the_cache_key_is_the_canonical_smiles(self, tmp_path: Path) -> None:
        pytest.importorskip("rdkit")
        client = DeepPKClient(
            DeepPKConfig(cache_dir=tmp_path / "cache"), transport=FakeService(ASPIRIN_JOB_SCRIPT),
            sleep=FakeTime().sleep, clock=FakeTime().clock,
        )
        client.predict_many([ASPIRIN])
        other = DeepPKClient(DeepPKConfig(cache_dir=tmp_path / "cache"), transport=FakeService([]))
        results, _failures = other.predict_many([ASPIRIN_OTHER_SPELLING])
        hit = results[ASPIRIN_OTHER_SPELLING]
        assert hit.from_cache and hit.smiles == ASPIRIN_OTHER_SPELLING and hit.submitted_smiles == ASPIRIN
        # Another pred_type or endpoint is another cache entry.
        assert DeepPKClient(DeepPKConfig(cache_dir=tmp_path / "cache", pred_type="toxicity"))._read_cache(ASPIRIN) is None

    # ------------------------------------------------------------------ one molecule, one job (T119)

    @staticmethod
    def _same_molecule(tmp_path: Path, script: list, **cfg) -> tuple[DeepPKClient, FakeService, FakeTime]:
        """A client that knows the two aspirin spellings are one molecule (the canonical key RDKit gives)."""
        service, fake_time = FakeService(script), FakeTime()
        client = DeepPKClient(
            DeepPKConfig(cache_dir=tmp_path / "cache", **cfg),
            transport=service,
            sleep=fake_time.sleep,
            clock=fake_time.clock,
            canonical_fn=lambda s: "aspirin" if s in (ASPIRIN, ASPIRIN_OTHER_SPELLING) else s,
        )
        return client, service, fake_time

    def test_two_spellings_of_one_molecule_are_submitted_once(self, tmp_path: Path) -> None:
        client, service, _t = self._same_molecule(tmp_path, ASPIRIN_JOB_SCRIPT)
        results, failures = client.predict_many([ASPIRIN, ASPIRIN_OTHER_SPELLING])
        assert failures == []
        # One submission, of the first spelling, for one molecule: the `smiles` form, not a file.
        (post, *polls) = service.requests
        assert post[0] == "POST" and all(p[0] == "GET" for p in polls) and len(service.requests) == 3
        assert b'name="smiles"\r\n\r\nCC(=O)Oc1ccccc1C(=O)O\r\n' in post[2] and b"smiles_file" not in post[2]
        assert [(j["molecules"], j["status"]) for j in client.jobs] == [(1, "done")]
        # The answer goes to both spellings: `smiles` is the caller's, `submitted_smiles` the one sent.
        assert list(results) == [ASPIRIN, ASPIRIN_OTHER_SPELLING]
        sent, other = results[ASPIRIN], results[ASPIRIN_OTHER_SPELLING]
        assert (sent.smiles, sent.submitted_smiles) == (ASPIRIN, ASPIRIN)
        assert (other.smiles, other.submitted_smiles) == (ASPIRIN_OTHER_SPELLING, ASPIRIN)
        assert (other.job_id, other.retrieved_at, other.from_cache) == (ASPIRIN_JOB, sent.retrieved_at, False)
        assert other.endpoints == sent.endpoints and len(other.endpoints) == 73
        assert other.profile() == sent.profile() and other.to_dict()["smiles"] == ASPIRIN_OTHER_SPELLING

    def test_the_fan_out_keeps_the_callers_order_and_the_other_molecules(self, tmp_path: Path) -> None:
        script = [(200, b'{"job_id": "admet_1790618415.4170666"}'), (200, fx("poll_done_caffeine_aspirin.json"))]
        client, service, _t = self._same_molecule(tmp_path, script)
        results, failures = client.predict_many([CAFFEINE, ASPIRIN_OTHER_SPELLING, ASPIRIN])
        assert failures == [] and list(results) == [CAFFEINE, ASPIRIN_OTHER_SPELLING, ASPIRIN]
        # Two molecules in the job, the aspirin spelling sent being the first one seen.
        assert f"SMILES\n{CAFFEINE}\n{ASPIRIN_OTHER_SPELLING}\n".encode() in service.requests[0][2]
        assert ASPIRIN.encode() not in service.requests[0][2].replace(ASPIRIN_OTHER_SPELLING.encode(), b"")
        assert results[ASPIRIN].submitted_smiles == ASPIRIN_OTHER_SPELLING
        assert results[ASPIRIN].endpoints == results[ASPIRIN_OTHER_SPELLING].endpoints

    def test_a_failure_of_the_molecule_is_recorded_under_every_spelling(self, tmp_path: Path) -> None:
        client, service, _t = self._same_molecule(tmp_path, [(200, fx("submit_invalid_smiles_refused.json"))])
        results, failures = client.predict_many([ASPIRIN, ASPIRIN_OTHER_SPELLING])
        assert results == {} and len(service.requests) == 1
        assert [f["smiles"] for f in failures] == [ASPIRIN, ASPIRIN_OTHER_SPELLING]
        first, second = failures
        assert first["message"].startswith("Deep-PK refused the input")
        assert second["message"].startswith(first["message"]) and f"submitted once, as {ASPIRIN!r}" in second["message"]
        assert (second["stage"], second["job_id"]) == ("deeppk", first["job_id"])

    def test_spellings_answered_from_the_cache_send_nothing(self, tmp_path: Path) -> None:
        first, _service, _t = self._same_molecule(tmp_path, ASPIRIN_JOB_SCRIPT)
        first.predict_many([ASPIRIN])
        again, service, _t2 = self._same_molecule(tmp_path, [])
        results, failures = again.predict_many([ASPIRIN_OTHER_SPELLING, ASPIRIN])
        assert failures == [] and service.requests == [] and again.cache_hits == 2
        assert [(r.smiles, r.from_cache) for r in results.values()] == [(ASPIRIN_OTHER_SPELLING, True), (ASPIRIN, True)]

    def test_a_wildcard_spelling_stays_withheld_beside_the_fan_out(self, tmp_path: Path) -> None:
        """T113: the fragment is reported with `withheld: true` and never sent; the whole spellings go out once."""
        client, service, _t = self._same_molecule(tmp_path, ASPIRIN_JOB_SCRIPT)
        results, failures = client.predict_many([ASPIRIN, "C(=O)C[*]", ASPIRIN_OTHER_SPELLING])
        assert list(results) == [ASPIRIN, ASPIRIN_OTHER_SPELLING]
        (fragment,) = failures
        assert (fragment["smiles"], fragment["withheld"], fragment["job_id"]) == ("C(=O)C[*]", True, None)
        assert b"[*]" not in b"".join(r[2] for r in service.requests)
        assert [j["molecules"] for j in client.jobs] == [1]

    def test_rdkit_sees_the_two_spellings_as_one_molecule(self, tmp_path: Path) -> None:
        pytest.importorskip("rdkit")
        service, fake_time = FakeService(ASPIRIN_JOB_SCRIPT), FakeTime()
        client = DeepPKClient(
            DeepPKConfig(cache_dir=tmp_path / "cache"), transport=service, sleep=fake_time.sleep, clock=fake_time.clock
        )
        results, failures = client.predict_many([ASPIRIN, ASPIRIN_OTHER_SPELLING])
        assert failures == [] and len(service.requests) == 3 and [j["molecules"] for j in client.jobs] == [1]
        assert results[ASPIRIN_OTHER_SPELLING].submitted_smiles == ASPIRIN

    def test_run_deeppk_payload(self, tmp_path: Path) -> None:
        client, _service, _t = make_client(tmp_path, ASPIRIN_JOB_SCRIPT)
        payload = run_deeppk([ASPIRIN], client)
        assert payload["tool"] == "deeppk" and payload["pred_type"] == "admet"
        (result,) = payload["results"]
        assert result["smiles"] == ASPIRIN and len(result["endpoints"]) == 73
        assert payload["failures"] == [] and payload["requests_sent"] == 3


class TestHealth:
    def test_ready_offline(self, tmp_path: Path) -> None:
        pytest.importorskip("rdkit")
        status = check_deeppk_health(DeepPKConfig(cache_dir=tmp_path / "not" / "yet"))
        assert status["ready"], status["errors"]
        assert status["assets"] == {"endpoint": True, "cache_dir": True}

    def test_bad_endpoint_and_unwritable_cache(self, tmp_path: Path) -> None:
        locked = tmp_path / "locked"
        locked.mkdir()
        locked.chmod(0o500)
        try:
            status = check_deeppk_health(DeepPKConfig(endpoint="ftp://example.org", cache_dir=locked / "c"))
        finally:
            locked.chmod(0o700)
        assert not status["ready"]
        assert status["assets"]["endpoint"] is False
        if os.geteuid() != 0:  # root writes anywhere
            assert status["assets"]["cache_dir"] is False

    def test_missing_rdkit_is_a_preflight_failure(self, tmp_path: Path) -> None:
        with patch("importlib.util.find_spec", return_value=None):
            status = check_deeppk_health(DeepPKConfig(cache_dir=tmp_path))
        assert not status["ready"] and "rdkit" in status["errors"][0]


# ------------------------------------------------------------------------------ Bioactivity & Properties


def _write_chemical_structure(sample_dir: Path, predictions: list[dict]) -> Path:
    path = sample_dir / "chemical_structure" / "chemical_structure.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"sample_id": sample_dir.name, "predictions": predictions}), encoding="utf-8")
    return path


class TestBioactivityProperties:
    def _sample(self, tmp_path: Path) -> Path:
        sample_dir = tmp_path / "sample_dpk"
        _write_chemical_structure(
            sample_dir,
            [
                {"bgc_id": "BGC_1", "consensus_class": "NRPS", "predicted_structure_smiles": ASPIRIN},
                {"bgc_id": "BGC_2", "consensus_class": "PKS", "predicted_structure_smiles": "not-a-smiles"},
                {"bgc_id": "BGC_3", "consensus_class": "NRPS", "predicted_structure_smiles": ASPIRIN},
                {"bgc_id": "BGC_4", "consensus_class": "Terpene"},
            ],
        )
        return sample_dir

    def test_deeppk_block_beside_admet_fields_with_its_own_provenance(self, tmp_path: Path) -> None:
        script = [
            (200, b'{"job_id": "admet_batch"}'),
            (200, fx("poll_batch_with_invalid_smiles_error.json")),
            *ASPIRIN_JOB_SCRIPT,
            (200, fx("submit_invalid_smiles_refused.json")),
        ]
        client, service, _t = make_client(tmp_path, script)
        sample_dir = self._sample(tmp_path)
        report = BioactivityPropertiesPredictor(
            skip_admet_ai=True, deeppk=True, deeppk_client=client
        ).process_sample(sample_dir)

        by_id = {p.bgc_id: p for p in report.predictions}
        for bgc_id in ("BGC_1", "BGC_3"):
            record = by_id[bgc_id]
            assert record.deeppk is not None and record.deeppk.job_id == ASPIRIN_JOB
            assert len(record.deeppk.endpoints) == 73
            assert record.metadata["provenance"]["deeppk"] == record.deeppk.method
            # ADMET-AI was skipped: Deep-PK fills none of its fields, and the record method is PIKAChU's.
            assert record.logp is None and record.tpsa is None and record.qed is None
            assert record.method.startswith("upstream:pikachu-chem@")
            assert record.metadata["deeppk_requested"] is True
        assert by_id["BGC_2"].deeppk is None
        assert by_id["BGC_2"].metadata["provenance"]["deeppk"] == "not_computed"
        assert "No valid molecules" in by_id["BGC_2"].metadata["deeppk_error"]
        assert by_id["BGC_4"].deeppk is None and "deeppk_error" not in by_id["BGC_4"].metadata
        # Requested but no answer for this record: the record itself says the run asked for it.
        assert by_id["BGC_2"].metadata["deeppk_requested"] is True
        assert by_id["BGC_4"].metadata["deeppk_requested"] is True

        meta = report.metadata["deeppk"]
        assert meta["enabled"] and meta["smiles_submitted"] == 2 and meta["smiles_predicted"] == 1
        assert meta["pred_type"] == "admet" and meta["methods"] == [by_id["BGC_1"].deeppk.method]
        assert [f["smiles"] for f in meta["failures"]] == ["not-a-smiles"]
        assert report.metadata["deeppk_profiles"] == 2
        assert sum(1 for r in service.requests if r[0] == "POST") == 3

        written = json.loads((sample_dir / "bioactivity_properties" / "bioactivity_properties.json").read_text(encoding="utf-8"))
        reloaded = BioactivityPropertiesReport.model_validate(written)
        assert reloaded.predictions[0].deeppk.endpoints[0].category == "Absorption"
        herg = next(e for e in written["predictions"][0]["deeppk"]["endpoints"] if e["name"] == "hERG Blockers")
        assert herg == {"category": "Toxicity", "name": "hERG Blockers", "task": "classification",
                        "prediction": "Safe", "probability": 0.003, "interpretation": "Safe  (High Confidence)"}

    def test_two_spellings_in_two_bgcs_are_one_job_and_both_get_the_profile(self, tmp_path: Path) -> None:
        """T119: the Bioactivity & Properties check that a Deep-PK answer is for the BGC's own SMILES passes through the
        fan-out: each BGC gets its spelling's answer, and the service saw the molecule once."""
        service, fake_time = FakeService(ASPIRIN_JOB_SCRIPT), FakeTime()
        client = DeepPKClient(
            DeepPKConfig(cache_dir=tmp_path / "cache"),
            transport=service,
            sleep=fake_time.sleep,
            clock=fake_time.clock,
            canonical_fn=lambda s: "aspirin" if s in (ASPIRIN, ASPIRIN_OTHER_SPELLING) else s,
        )
        sample_dir = tmp_path / "sample_spellings"
        _write_chemical_structure(
            sample_dir,
            [
                {"bgc_id": "BGC_1", "consensus_class": "NRPS", "predicted_structure_smiles": ASPIRIN},
                {"bgc_id": "BGC_2", "consensus_class": "PKS", "predicted_structure_smiles": ASPIRIN_OTHER_SPELLING},
            ],
        )
        report = BioactivityPropertiesPredictor(
            skip_admet_ai=True, deeppk=True, deeppk_client=client
        ).process_sample(sample_dir)
        first, second = report.predictions
        assert first.deeppk is not None and second.deeppk is not None
        assert (first.deeppk.submitted_smiles, second.deeppk.submitted_smiles) == (ASPIRIN, ASPIRIN)
        assert first.deeppk.endpoints == second.deeppk.endpoints and first.deeppk.job_id == second.deeppk.job_id
        assert sum(1 for r in service.requests if r[0] == "POST") == 1
        meta = report.metadata["deeppk"]
        # Two SMILES were asked about, one molecule was sent: the job says so.
        assert meta["smiles_submitted"] == 2 and meta["smiles_predicted"] == 2
        assert [j["molecules"] for j in meta["jobs"]] == [1] and meta["failures"] == []
        assert report.metadata["deeppk_profiles"] == 2

    def test_the_job_id_reaches_the_bioactivity_properties_log_file_and_terminal(self, tmp_path: Path) -> None:
        """T119 (36b): `funsuite.bioactivity_properties.deeppk` is a child of Bioactivity & Properties' logger, so the line that names the
        job (the only other place an id lives is metadata.deeppk.jobs) is in the run's log."""
        client, _service, _t = make_client(tmp_path, ASPIRIN_JOB_SCRIPT)
        sample_dir = tmp_path / "sample_log"
        _write_chemical_structure(
            sample_dir, [{"bgc_id": "BGC_1", "consensus_class": "NRPS", "predicted_structure_smiles": ASPIRIN}]
        )
        log_file = tmp_path / "logs" / "step4.log"
        bioactivity_properties_logger = logging.getLogger("funsuite.bioactivity_properties")
        try:
            # The terminal handler is created by the first `setup_logger`; point it at a buffer to read it.
            bioactivity_properties_mod.setup_logger(log_file)
            (terminal,) = [h for h in bioactivity_properties_logger.handlers if type(h) is logging.StreamHandler]
            terminal.setStream(buffer := io.StringIO())
            BioactivityPropertiesPredictor(skip_admet_ai=True, deeppk=True, deeppk_client=client).process_sample(
                sample_dir, log_file=log_file
            )
        finally:
            bioactivity_properties_mod.setup_logger(None)
        expected = f"[Bioactivity & Properties] Deep-PK job {ASPIRIN_JOB} submitted (1 molecule(s), pred_type admet)"
        for where in (log_file.read_text(encoding="utf-8"), buffer.getvalue()):
            lines = [line for line in where.splitlines() if "Deep-PK job" in line]
            assert len(lines) == 1 and lines[0].endswith(expected), lines
        assert deeppk.logger.name == "funsuite.bioactivity_properties.deeppk" and deeppk.logger.propagate is True

    def test_deeppk_is_off_by_default_and_sends_nothing(self, tmp_path: Path) -> None:
        """Opt-in (decision 15, T95): a client on hand does not switch Deep-PK on, `deeppk=True` does."""
        client, service, _t = make_client(tmp_path, [])
        sample_dir = self._sample(tmp_path)
        report = BioactivityPropertiesPredictor(skip_admet_ai=True, deeppk_client=client).process_sample(sample_dir)
        assert service.requests == []
        assert all(p.deeppk is None for p in report.predictions)
        assert report.metadata["deeppk"]["enabled"] is False
        assert report.metadata["deeppk"]["smiles_submitted"] == 0
        reason = report.metadata["deeppk"]["reason"]
        assert reason.startswith("not requested") and "--deeppk" in reason and "no SMILES was sent" in reason
        assert report.metadata["deeppk_profiles"] == 0
        for record in report.predictions:
            # Not missing data: every record says the run never asked for it, and names no error.
            assert record.metadata["deeppk_requested"] is False
            assert "deeppk_error" not in record.metadata
            assert record.metadata["provenance"]["deeppk"] == "not_computed"
        written = json.loads((sample_dir / "bioactivity_properties" / "bioactivity_properties.json").read_text(encoding="utf-8"))
        assert written["metadata"]["deeppk"]["enabled"] is False

    def test_reports_written_before_t95_still_load(self) -> None:
        """T91 reports have no `deeppk_requested` and an `enabled: false` reason from `--skip-deeppk`:
        both load unchanged (the key lives in the free-form metadata, not in a new model field)."""
        old = {
            "sample_id": "old",
            "created_at": "2026-09-28T00:00:00+00:00",
            "total_evaluated_bgcs": 2,
            "predictions": [
                {"bgc_id": "A", "predicted_structure_smiles": ASPIRIN, "metadata": {"provenance": {"deeppk": "not_computed"}}},
                {"bgc_id": "B", "metadata": {}},
            ],
            "metadata": {"deeppk": {"enabled": False, "reason": "skipped (--skip-deeppk / deeppk.enabled: false): no SMILES was sent"}},
        }
        report = BioactivityPropertiesReport.model_validate(old)
        assert [p.deeppk for p in report.predictions] == [None, None]
        assert all("deeppk_requested" not in p.metadata for p in report.predictions)
        assert "deeppk_requested" not in BioactivityPropertiesReport.model_fields
        assert "deeppk_requested" not in BioactivityProperties.model_fields

    def test_an_unreachable_service_is_recorded_and_the_report_is_still_written(self, tmp_path: Path) -> None:
        """T433 (decision 53): it used to raise and write nothing, losing the PIKAChU values too."""
        down = DeepPKUnavailableError("URLError: timed out")
        client, service, _t = make_client(tmp_path, [down, down, down])
        sample_dir = self._sample(tmp_path)
        report = BioactivityPropertiesPredictor(
            skip_admet_ai=True, deeppk=True, deeppk_client=client
        ).process_sample(sample_dir)

        by_id = {p.bgc_id: p for p in report.predictions}
        for bgc_id in ("BGC_1", "BGC_2", "BGC_3"):
            record = by_id[bgc_id]
            assert record.deeppk is None and record.metadata["deeppk_requested"] is True
            assert "gave no usable answer" in record.metadata["deeppk_error"] and "timed out" in record.metadata["deeppk_error"]
        assert "deeppk_error" not in by_id["BGC_4"].metadata  # no SMILES: nothing was asked
        assert by_id["BGC_1"].molecular_weight == 180.16 and by_id["BGC_3"].molecular_weight == 180.16  # PIKAChU, unaffected
        meta = report.metadata["deeppk"]
        assert (meta["smiles_submitted"], meta["smiles_predicted"]) == (2, 0)
        assert meta["error"] == by_id["BGC_1"].metadata["deeppk_error"] and len(meta["failures"]) == 2
        assert report.metadata["deeppk_profiles"] == 0
        assert len(service.requests) == 3
        written = json.loads((sample_dir / "bioactivity_properties" / "bioactivity_properties.json").read_text(encoding="utf-8"))
        assert written["metadata"]["deeppk"]["error"] == meta["error"]
        assert (sample_dir / "bioactivity_properties" / "bioactivity_predictions.tsv").is_file()


class TestStepStatusAndRestProvenance:
    """T452: Bioactivity & Properties says complete, degraded or failed; a Deep-PK answer carries the hash of its response."""

    def _run(self, tmp_path: Path, script: list, **predictor):
        client, service, _t = make_client(tmp_path, script)
        sample_dir = tmp_path / "sample_status"
        _write_chemical_structure(
            sample_dir,
            [
                {"bgc_id": "BGC_1", "consensus_class": "NRPS", "predicted_structure_smiles": ASPIRIN},
                {"bgc_id": "BGC_2", "consensus_class": "PKS", "predicted_structure_smiles": ASPIRIN},
                {"bgc_id": "BGC_3", "consensus_class": "Terpene"},
            ],
        )
        report = BioactivityPropertiesPredictor(skip_admet_ai=True, deeppk=True, deeppk_client=client, **predictor).process_sample(sample_dir)
        return report, service, client

    def test_an_answered_run_is_complete_and_the_answer_is_labelled_with_the_hash_of_the_final_poll(self, tmp_path: Path) -> None:
        report, _service, _client = self._run(tmp_path, ASPIRIN_JOB_SCRIPT)
        status = report.step_status
        assert status is not None and status.level == "complete"
        by_tool = {t.tool: t for t in status.tools}
        assert by_tool["deeppk"].state == "answered" and (by_tool["deeppk"].eligible, by_tool["deeppk"].answered) == (2, 2)
        assert by_tool["admet_ai"].state == "not_requested"  # skip_admet_ai: the run did not ask
        response = report.predictions[0].deeppk.response
        assert response is not None and response.reproducible is False and response.service == "Deep-PK"
        assert response.response_sha256 == hashlib.sha256(fx("poll_done_aspirin.json")).hexdigest()
        assert response.response_bytes == len(fx("poll_done_aspirin.json")) and response.http_status == 200
        assert response.service_version is None  # the API states no version: never the retrieval date
        assert response.retrieved_at == report.predictions[0].deeppk.retrieved_at
        assert report.predictions[1].deeppk.response == response  # the two molecules shared the one job
        rest = by_tool["deeppk"].rest
        assert rest is not None and rest.reproducible is False and (rest.answers, rest.answers_with_hash) == (2, 2)
        job = report.metadata["deeppk"]["jobs"][0]
        assert job["response_sha256"] == response.response_sha256

    def test_a_service_that_failed_degrades_the_step_with_the_recorded_reason_and_the_pikachu_values_stay(self, tmp_path: Path) -> None:
        """T433's case, now with its level: Deep-PK unreachable, the report written, the step degraded (not failed, and not 'complete')."""
        down = DeepPKUnavailableError("URLError: timed out")
        report, _service, _client = self._run(tmp_path, [down, down, down])
        status = report.step_status
        assert status is not None and status.level == "degraded"
        deeppk_tool = next(t for t in status.tools if t.tool == "deeppk")
        assert deeppk_tool.state == "failed" and (deeppk_tool.eligible, deeppk_tool.answered, deeppk_tool.missing) == (2, 0, 2)
        assert "timed out" in (deeppk_tool.reasons[0].reason or "") and deeppk_tool.reasons[0].count == 2
        assert deeppk_tool.rest is None  # no answer was received, so there is nothing to label
        assert next(t for t in status.tools if t.tool == "pikachu").state == "answered"
        assert "Deep-PK answered 0 of 2 BGCs" in status.summary

    def test_a_cache_entry_written_before_the_field_has_no_hash_and_says_so(self, tmp_path: Path) -> None:
        report, _service, client = self._run(tmp_path, ASPIRIN_JOB_SCRIPT)
        path = client._cache_path(ASPIRIN)
        entry = json.loads(path.read_text(encoding="utf-8"))
        assert entry["response"]["response_sha256"] == report.predictions[0].deeppk.response.response_sha256
        entry.pop("response")
        path.write_text(json.dumps(entry), encoding="utf-8")
        cached = DeepPKClient(DeepPKConfig(cache_dir=tmp_path / "cache"), transport=FakeService([]), canonical_fn=lambda s: s).predict_many([ASPIRIN])[0][ASPIRIN]
        assert cached.from_cache and cached.response["response_sha256"] is None and "before FunSuite recorded the response hash" in cached.response["note"]


class TestCli:
    def test_parsers(self) -> None:
        from funsuite_bgc_np.cli import build_parser

        parser = build_parser()
        # Off by default; --deeppk turns it on and the --deeppk-* options keep their meaning.
        assert parser.parse_args(["bioactivity-properties", "results/s"]).deeppk is False
        assert parser.parse_args(["bioactivity-properties", "results/s", "--deeppk"]).deeppk is True
        args = parser.parse_args(
            ["bioactivity-properties", "results/s", "--deeppk", "--deeppk-pred-type", "toxicity", "--deeppk-poll-interval", "5"]
        )
        assert (args.deeppk, args.deeppk_pred_type, args.deeppk_poll_interval) == (True, "toxicity", 5.0)
        args = parser.parse_args(["deeppk", "--smiles", ASPIRIN, "--job-timeout", "60", "--cache-dir", "/tmp/c"])
        assert (args.deeppk_job_timeout, args.deeppk_cache_dir) == (60.0, "/tmp/c")
        assert parser.parse_args(["deeppk", "--smiles", ASPIRIN, "--pred-type", "ADMET"]).deeppk_pred_type == "admet"
        with pytest.raises(SystemExit):
            parser.parse_args(["deeppk", "--smiles", ASPIRIN, "--pred-type", "general_properties"])

    def test_deeppk_command(self, tmp_path: Path, capsys) -> None:
        pytest.importorskip("rdkit")
        out = tmp_path / "dpk.json"
        with patch.object(deeppk, "urllib_transport", FakeService(ASPIRIN_JOB_SCRIPT)):
            rc = main(["deeppk", "--smiles", ASPIRIN, "-o", str(out), "--poll-interval", "0.001",
                       "--cache-dir", str(tmp_path / "cache"), "--log-dir", str(tmp_path / "logs")])
        assert rc == 0
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["results"][0]["job_id"] == ASPIRIN_JOB and len(payload["results"][0]["endpoints"]) == 73
        assert "73 endpoint(s)" in capsys.readouterr().out

    def test_deeppk_command_unreachable_returns_1(self, tmp_path: Path, capsys) -> None:
        pytest.importorskip("rdkit")
        down = DeepPKUnavailableError("URLError: offline")
        with patch.object(deeppk, "urllib_transport", FakeService([down])):
            rc = main(["deeppk", "--smiles", ASPIRIN, "--retries", "1", "--cache-dir", str(tmp_path / "cache"),
                       "--log-dir", str(tmp_path / "logs")])
        assert rc == 1
        assert "gave no usable answer" in capsys.readouterr().err

    def test_bioactivity_with_deeppk(self, tmp_path: Path) -> None:
        pytest.importorskip("rdkit")
        sample_dir = tmp_path / "cli_sample"
        _write_chemical_structure(sample_dir, [{"bgc_id": "BGC_1", "consensus_class": "NRPS", "predicted_structure_smiles": ASPIRIN}])
        with (
            patch("funsuite_bgc_np.cli.ensure_tool_ready") as ready,
            patch.object(deeppk, "urllib_transport", FakeService(ASPIRIN_JOB_SCRIPT)),
        ):
            rc = main(["bioactivity-properties", str(sample_dir), "--skip-admet-ai", "--deeppk", "--deeppk-poll-interval", "0.001",
                       "--deeppk-cache-dir", str(tmp_path / "cache"), "--log-dir", str(tmp_path / "logs")])
        assert rc == 0
        # Deep-PK's pre-flight runs with the given settings (no network); PIKAChU's through ensure_tool_ready.
        assert [c.args[0] for c in ready.call_args_list] == ["bioactivity_properties"]
        written = json.loads((sample_dir / "bioactivity_properties" / "bioactivity_properties.json").read_text(encoding="utf-8"))
        assert written["predictions"][0]["deeppk"]["job_id"] == ASPIRIN_JOB
        assert written["metadata"]["deeppk"]["smiles_predicted"] == 1
        assert written["metadata"]["deeppk"]["enabled"] is True
        assert written["predictions"][0]["metadata"]["deeppk_requested"] is True

    def test_bioactivity_without_deeppk_sends_nothing(self, tmp_path: Path) -> None:
        """No --deeppk: no request, no Deep-PK pre-flight, a report that says "not requested"."""
        sample_dir = tmp_path / "cli_sample_off"
        _write_chemical_structure(sample_dir, [{"bgc_id": "BGC_1", "consensus_class": "NRPS", "predicted_structure_smiles": ASPIRIN}])
        service = FakeService([])
        with (
            patch("funsuite_bgc_np.cli.ensure_tool_ready") as ready,
            patch("funsuite_bgc_np.cli._ensure_deeppk_ready") as deeppk_ready,
            patch.object(deeppk, "urllib_transport", service),
        ):
            rc = main(["bioactivity-properties", str(sample_dir), "--skip-admet-ai", "--log-dir", str(tmp_path / "logs")])
        assert rc == 0
        assert service.requests == []
        deeppk_ready.assert_not_called()
        assert [c.args[0] for c in ready.call_args_list] == ["bioactivity_properties"]
        written = json.loads((sample_dir / "bioactivity_properties" / "bioactivity_properties.json").read_text(encoding="utf-8"))
        assert written["predictions"][0]["deeppk"] is None
        assert written["predictions"][0]["metadata"]["deeppk_requested"] is False
        assert written["metadata"]["deeppk"]["enabled"] is False
        assert written["metadata"]["deeppk"]["reason"].startswith("not requested")

    def test_skip_deeppk_was_removed_and_names_its_replacement(self, tmp_path: Path, capsys) -> None:
        sample_dir = tmp_path / "cli_sample_old"
        _write_chemical_structure(sample_dir, [{"bgc_id": "BGC_1", "consensus_class": "NRPS", "predicted_structure_smiles": ASPIRIN}])
        service = FakeService([])
        with patch("funsuite_bgc_np.cli.ensure_tool_ready"), patch.object(deeppk, "urllib_transport", service):
            with pytest.raises(SystemExit) as excinfo:
                main(["bioactivity-properties", str(sample_dir), "--skip-deeppk", "--log-dir", str(tmp_path / "logs")])
        assert excinfo.value.code == 2
        err = capsys.readouterr().err
        assert "--skip-deeppk was removed" in err and "--deeppk" in err
        assert service.requests == []
        assert not (sample_dir / "bioactivity_properties" / "bioactivity_properties.json").exists()

    def test_deeppk_options_without_the_flag_are_refused(self, tmp_path: Path, capsys) -> None:
        """A --deeppk-* option alone must not be silently ignored: it asks for Deep-PK, which is off."""
        sample_dir = tmp_path / "cli_sample_stray"
        _write_chemical_structure(sample_dir, [{"bgc_id": "BGC_1", "consensus_class": "NRPS", "predicted_structure_smiles": ASPIRIN}])
        with patch("funsuite_bgc_np.cli.ensure_tool_ready"), pytest.raises(SystemExit) as excinfo:
            main(["bioactivity-properties", str(sample_dir), "--deeppk-pred-type", "toxicity", "--log-dir", str(tmp_path / "logs")])
        assert excinfo.value.code == 2
        err = capsys.readouterr().err
        assert "--deeppk-pred-type only apply with --deeppk" in err and "Add --deeppk to run it" in err
        assert not (sample_dir / "bioactivity_properties" / "bioactivity_properties.json").exists()

    def test_bioactivity_unreachable_deeppk_returns_0_and_writes_the_report(self, tmp_path: Path, capsys) -> None:
        """T433 (decision 53): it returned 1 and wrote no report. Snakemake's rule runs this command, so it succeeds too."""
        pytest.importorskip("rdkit")
        sample_dir = tmp_path / "cli_sample_down"
        _write_chemical_structure(sample_dir, [{"bgc_id": "BGC_1", "consensus_class": "NRPS", "predicted_structure_smiles": ASPIRIN}])
        down = DeepPKUnavailableError("URLError: offline")
        with (
            patch("funsuite_bgc_np.cli.ensure_tool_ready"),
            patch.object(deeppk, "urllib_transport", FakeService([down])),
        ):
            rc = main(["bioactivity-properties", str(sample_dir), "--skip-admet-ai", "--deeppk", "--deeppk-retries", "1",
                       "--deeppk-cache-dir", str(tmp_path / "cache"), "--log-dir", str(tmp_path / "logs")])
        assert rc == 0
        captured = capsys.readouterr()
        assert "DEEP-PK FAILED" in captured.out and "URLError: offline" in captured.out and "metadata.deeppk_error" in captured.out
        assert "aborted" not in captured.out + captured.err
        written = json.loads((sample_dir / "bioactivity_properties" / "bioactivity_properties.json").read_text(encoding="utf-8"))
        (record,) = written["predictions"]
        assert record["deeppk"] is None and "URLError: offline" in record["metadata"]["deeppk_error"]
        assert record["molecular_weight"] == 180.16
        assert "URLError: offline" in written["metadata"]["deeppk"]["error"]
        assert (sample_dir / "bioactivity_properties" / "bioactivity_predictions.tsv").is_file()

    def test_invalid_deeppk_settings_fail_the_preflight(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "cli_sample_bad"
        _write_chemical_structure(sample_dir, [{"bgc_id": "BGC_1", "consensus_class": "NRPS", "predicted_structure_smiles": ASPIRIN}])
        with patch("funsuite_bgc_np.cli.ensure_tool_ready"), pytest.raises(RuntimeError, match="deeppk"):
            main(["bioactivity-properties", str(sample_dir), "--skip-admet-ai", "--deeppk", "--deeppk-endpoint", "not-a-url",
                  "--deeppk-cache-dir", str(tmp_path / "cache"), "--log-dir", str(tmp_path / "logs")])


@pytest.mark.integration
def test_live_service_predicts_aspirin(tmp_path: Path) -> None:
    """One real job on the public service (about a minute); skipped offline."""
    import urllib.request

    try:
        urllib.request.urlopen("https://biosig.lab.uq.edu.au/deeppk/api_docs", timeout=15).close()
    except OSError as exc:
        pytest.skip(f"Deep-PK is not reachable from this host: {exc}")
    client = DeepPKClient(DeepPKConfig(cache_dir=tmp_path / "cache", poll_interval_s=15, job_timeout_s=900))
    try:
        results, failures = client.predict_many([ASPIRIN])
    except DeepPKError as exc:  # the service itself is down: report, do not hide
        pytest.fail(f"Deep-PK answered but gave no usable result: {exc}")
    assert failures == []
    endpoints = results[ASPIRIN].endpoints
    assert collections.Counter(e.category for e in endpoints) == EXPECTED_CATEGORIES
