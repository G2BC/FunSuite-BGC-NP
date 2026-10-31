"""T617: the curated re-assembly, in the curated join (the user's decision of 2026-10-31). RAIChU is stood in for: the real assembly is `integration`-free here (a live check runs it in funsuite-raichu)."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from test_curated_join import _prediction, _s1

from funsuite_bgc_np import curated_join as cj
from funsuite_bgc_np import curated_reassembly as cr
from funsuite_bgc_np.consolidation.models import (
    ChemicalStructureReport,
    CuratedSubstrateCall,
    StructureOfRecord,
    StructureOfRecordEntry,
    StructureOfRecordReport,
    TierAStructurePrediction,
)

HEADLINE = "CC(N)C(=O)O"


def _call(domain_id: str, locus: str, substrate: str) -> CuratedSubstrateCall:
    return CuratedSubstrateCall(
        domain_id=domain_id, locus_tag=locus, module="1", substrate=substrate, substrates=[{"name": substrate, "smiles": "C1=CC=CC=C1N"}], entry="BGC0000355", method=cj.SUBSTRATE_METHOD
    )


def _entry(prediction: TierAStructurePrediction, calls: list[CuratedSubstrateCall], *, matched: bool = True) -> StructureOfRecordEntry:
    architecture = cj.CuratedArchitecture(
        entry="BGC0000355", matched=matched, reason="r", curated_a_domains=len(calls), predicted_a_domains=len(calls), method=cj.ARCHITECTURE_METHOD
    )
    return StructureOfRecordEntry(
        bgc_id=prediction.bgc_id,
        structure_of_record=StructureOfRecord(basis="predicted", reason="t", method=cj.METHOD),
        superseded_by_curated=False,
        curated_substrate_calls=calls if matched else [],
        curated_architecture=architecture,
    )


def _report(*entries: StructureOfRecordEntry) -> StructureOfRecordReport:
    return StructureOfRecordReport(sample_id="S", created_at="t", structure_report_sha256="a", annotate_report_sha256="b", entries=list(entries), rule_version="5", method=cj.METHOD)


def _structure(prediction: TierAStructurePrediction) -> ChemicalStructureReport:
    return ChemicalStructureReport(sample_id="S", created_at="t", predictions=[prediction])


def _assembled(domains: list[tuple[str, str, int, int]], **extra: Any) -> TierAStructurePrediction:
    return _prediction(HEADLINE, domains=domains, structure_source="assembled", **extra)


class _Runner:
    """A stand-in for the RAIChU subprocess: answers from a table of ``{domain_id: substrate RAIChU drew}``."""

    def __init__(self, smiles: str | None = "CC(N)C(=O)NC1=CC=CC=C1", drawn: dict[str, str] | None = None, error: str | None = None) -> None:
        self.requests: list[dict[str, Any]] = []
        self.smiles, self.drawn, self.error = smiles, drawn, error

    def __call__(self, request: dict[str, Any]) -> dict[str, Any]:
        self.requests.append(request)
        results = []
        for item in request["items"]:
            modules = [
                {"domain_id": c["domain_id"], "raichu_substrate": (self.drawn or {}).get(c["domain_id"], c["raichu_substrate"] or "**Unknown**")} for c in item["choices"]
            ]
            results.append({"bgc_id": item["bgc_id"], "smiles": self.smiles, "cyclic_smiles": [], "modules": modules, "error": self.error, "structure_method": "upstream:raichu@1.0.2"})
        return {"python": "/env/bin/python", "raichu_version": "1.0.2", "results": results}


class TestThePlan:
    def test_a_drawable_substrate_is_told_to_raichu_and_an_unnamed_one_is_named_not_guessed(self) -> None:
        prediction = _assembled([("d1", "G1", 100, 1), ("d2", "G1", 2000, 1)])
        calls = [_call("d1", "G1", "anthanillic acid"), _call("d2", "G1", "tryptophan")]
        first, second = cr.plan_choices(prediction, calls)
        assert (first.drawable, first.raichu_substrate, first.reason) == (False, None, "RAIChU has no name for it"), "MIBiG's own spelling is never corrected"
        assert first.substrate == "anthanillic acid" and first.smiles == "C1=CC=CC=C1N"
        assert (second.drawable, second.raichu_substrate, second.reason) == (True, "tryptophan", None)

    def test_an_acid_is_drawable_only_at_the_first_module(self) -> None:
        prediction = _assembled([("d1", "G1", 100, 1), ("d2", "G1", 2000, 1)])
        at_start, later = cr.plan_choices(prediction, [_call("d1", "G1", "anthranilic acid"), _call("d2", "G1", "anthranilic acid")])
        assert at_start.drawable and at_start.raichu_substrate == "anthranilic acid"
        assert not later.drawable and "only as the first module" in (later.reason or "")

    def test_the_headline_substrate_is_recorded_beside_it(self) -> None:
        prediction = _assembled([("d1", "G1", 100, 1)])
        prediction.a_domains[0].substrate_drawn = SimpleNamespace(raichu_substrate="alanine")  # type: ignore[assignment]
        (choice,) = cr.plan_choices(prediction, [_call("d1", "G1", "tryptophan")])
        assert choice.headline_substrate == "alanine"


class TestWhatIsDue:
    CALLS = [_call("d1", "G1", "tryptophan")]

    def test_a_matched_architecture_of_an_assembled_locus_is_due(self) -> None:
        prediction = _assembled([("d1", "G1", 100, 1)])
        assert cr.due(_entry(prediction, self.CALLS), prediction) == (True, None)

    def test_no_match_or_no_call_makes_no_record(self) -> None:
        prediction = _assembled([("d1", "G1", 100, 1)])
        assert cr.due(_entry(prediction, self.CALLS, matched=False), prediction) == (False, None)
        entry = _report(_entry(prediction, self.CALLS)).entries[0]
        entry.curated_architecture = None
        assert cr.due(entry, prediction) == (False, None)

    def test_a_route_that_runs_no_raichu_or_a_record_with_no_assembly_says_why(self) -> None:
        prediction = _assembled([("d1", "G1", 100, 1)], structure_route="A_PARTIAL")
        ok, why = cr.due(_entry(prediction, self.CALLS), prediction)
        assert not ok and "A_PARTIAL" in (why or "")
        skipped = _prediction(None, domains=[("d1", "G1", 100, 1)], structure_route="A_ASSEMBLE", structure_source="none")
        ok, why = cr.due(_entry(skipped, self.CALLS), skipped)
        assert not ok and "no structure assembled by RAIChU" in (why or "")


class TestTheAlternative:
    def _run(self, runner: _Runner | None, calls: list[CuratedSubstrateCall], domains: list[tuple[str, str, int, int]]) -> tuple[StructureOfRecordReport, TierAStructurePrediction]:
        prediction = _assembled(domains)
        report = _report(_entry(prediction, calls))
        cr.reassemble(report, _structure(prediction), runner)
        return report, prediction

    def test_an_assembly_with_the_curated_substrates_is_a_ranked_alternative_and_never_the_headline(self) -> None:
        runner = _Runner()
        report, prediction = self._run(runner, [_call("d1", "G1", "tryptophan")], [("d1", "G1", 100, 1)])
        alternative = report.entries[0].curated_reassembly
        assert alternative is not None and alternative.status == "assembled" and alternative.smiles == "CC(N)C(=O)NC1=CC=CC=C1"
        assert (alternative.rank, alternative.score_type, alternative.method) == (1, "curated", cr.METHOD) and alternative.structure_method == "upstream:raichu@1.0.2"
        assert alternative.same_as_headline is False and alternative.undrawable == []
        assert set(alternative.withheld) >= {"bgc_map", "classyfire"} and all("ranked alternative" in v for v in alternative.withheld.values())
        assert prediction.predicted_structure_smiles == HEADLINE, "the headline is byte for byte what it was"
        assert report.reassembly["status"] == "ran" and report.reassembly["assembled"] == 1 and report.reassembly["interpreter"] == "/env/bin/python"
        (item,) = runner.requests[0]["items"]
        assert item["bgc_id"] == prediction.bgc_id and item["choices"][0]["raichu_substrate"] == "tryptophan"

    def test_an_undrawable_substrate_is_named_and_the_structure_is_partial_not_guessed(self) -> None:
        runner = _Runner()
        report, _ = self._run(runner, [_call("d1", "G1", "anthanillic acid")], [("d1", "G1", 100, 1)])
        alternative = report.entries[0].curated_reassembly
        assert alternative is not None and alternative.status == "assembled"
        assert alternative.undrawable == ["anthanillic acid"] and "no name for anthanillic acid" in (alternative.reason or "")
        assert [c.drawable for c in alternative.choices] == [False]

    def test_raichu_drawing_other_substrates_than_asked_is_an_error_not_a_structure(self) -> None:
        report, _ = self._run(_Runner(drawn={"d1": "alanine"}), [_call("d1", "G1", "tryptophan")], [("d1", "G1", 100, 1)])
        alternative = report.entries[0].curated_reassembly
        assert alternative is not None and alternative.status == "not_assembled" and alternative.smiles is None
        assert "drew d1 with 'alanine'" in (alternative.error or "")

    def test_a_wildcard_where_a_name_was_given_or_the_reverse_is_refused(self) -> None:
        prediction = _assembled([("d1", "G1", 100, 1)])
        (named,) = cr.plan_choices(prediction, [_call("d1", "G1", "tryptophan")])
        (unnamed,) = cr.plan_choices(prediction, [_call("d1", "G1", "anthanillic acid")])
        assert cr.check_modules([named], [{"domain_id": "d1", "raichu_substrate": "**Unknown**"}]) is not None
        assert "should have left a wildcard" in (cr.check_modules([unnamed], [{"domain_id": "d1", "raichu_substrate": "alanine"}]) or "")
        assert cr.check_modules([named], []) is not None and cr.check_modules([named], [{"domain_id": "d9", "raichu_substrate": "x"}]) is not None

    def test_raichu_assembling_nothing_is_recorded_with_its_reason(self) -> None:
        report, _ = self._run(_Runner(smiles=None, error="no collinear module"), [_call("d1", "G1", "tryptophan")], [("d1", "G1", 100, 1)])
        alternative = report.entries[0].curated_reassembly
        assert alternative is not None and alternative.status == "not_assembled" and "no collinear module" in (alternative.reason or "")

    def test_the_headline_molecule_drawn_again_is_said(self) -> None:
        report, _ = self._run(_Runner(smiles=HEADLINE), [_call("d1", "G1", "tryptophan")], [("d1", "G1", 100, 1)])
        assert report.entries[0].curated_reassembly.same_as_headline is True  # type: ignore[union-attr]

    def test_a_join_asked_for_none_records_not_requested_and_starts_nothing(self) -> None:
        report, _ = self._run(None, [_call("d1", "G1", "tryptophan")], [("d1", "G1", 100, 1)])
        alternative = report.entries[0].curated_reassembly
        assert alternative is not None and alternative.status == "not_requested" and alternative.reason == cr.NOT_REQUESTED_REASON
        assert report.reassembly["status"] == "not_requested" and report.reassembly["not_requested"] == 1

    def test_nothing_due_starts_no_subprocess(self) -> None:
        prediction = _assembled([("d1", "G1", 100, 1)])
        report = _report(_entry(prediction, [], matched=False))

        def boom(_request: dict[str, Any]) -> dict[str, Any]:
            raise AssertionError("no BGC is due: no worker may start")

        cr.reassemble(report, _structure(prediction), boom)
        assert report.entries[0].curated_reassembly is None and report.reassembly["status"] == "no_candidates"


class TestTheSubprocess:
    def test_the_worker_runs_in_the_raichu_interpreter_with_the_request(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        seen: dict[str, Any] = {}
        monkeypatch.setattr(cr, "preflight", lambda python=None: Path("/env/funsuite-raichu/bin/python"))

        def fake_run(command: list[str], **kwargs: Any) -> Any:
            seen["command"], seen["kwargs"] = command, kwargs
            request = json.loads(Path(command[-2]).read_text(encoding="utf-8"))
            seen["request"] = request
            Path(command[-1]).write_text(json.dumps({"python": command[0], "results": []}), encoding="utf-8")
            return SimpleNamespace(returncode=0, stdout="", stderr="")

        monkeypatch.setattr(cr, "run_process", fake_run)
        runner = cr.subprocess_runner(tmp_path / "consolidated.json", tmp_path / "chemical_structure.json")
        assert runner({"items": [{"bgc_id": "B"}]})["python"] == "/env/funsuite-raichu/bin/python"
        assert seen["command"][1:3] == ["-m", "funsuite_bgc_np.curated_reassembly"]
        assert seen["request"]["consolidated_json"].endswith("consolidated.json") and seen["request"]["items"] == [{"bgc_id": "B"}]
        assert seen["kwargs"]["limit"].minutes > 0

    def test_a_worker_that_fails_stops_the_join_loudly(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        monkeypatch.setattr(cr, "preflight", lambda python=None: Path("/env/bin/python"))
        monkeypatch.setattr(cr, "run_process", lambda command, **kw: SimpleNamespace(returncode=3, stdout="", stderr="Traceback\nImportError: raichu"))
        with pytest.raises(cr.ReassemblyError, match="exited with 3"):
            cr.subprocess_runner(tmp_path / "c.json", tmp_path / "s.json")({"items": []})

    def test_a_missing_raichu_environment_is_a_preflight_failure_naming_setup(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from funsuite_bgc_np import setup_tools

        def not_ready(python: Path, tools: list[str], hint: str | None = None) -> None:
            raise RuntimeError(f"Tool 'raichu' failed pre-flight verification with {python}\nRun funsuite setup")

        monkeypatch.setattr(setup_tools, "ensure_tools_ready_with", not_ready)
        with pytest.raises(cr.ReassemblyError, match="(?s)needs RAIChU.*funsuite setup"):
            cr.preflight(Path("/nowhere/bin/python"))


class TestTheJoinRunsIt:
    def _tree(self, tmp_path: Path) -> Path:
        from test_curated_join import write_join_tree  # noqa: PLC0415

        return write_join_tree(tmp_path / "S1", {"BGC_A": "predicted"})

    def test_the_default_join_fails_before_writing_when_raichu_is_missing(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        sample = self._tree(tmp_path)
        out = sample / "chemical_structure" / "structure_of_record.json"
        out.unlink(missing_ok=True)
        prediction = _assembled([("d1", "G1", 100, 1)])
        entry = _entry(prediction, [_call("d1", "G1", "tryptophan")])
        monkeypatch.setattr(cj, "build_join", lambda *a, **k: (_report(entry), _structure(prediction)))
        monkeypatch.setattr(cr, "preflight", lambda python=None: (_ for _ in ()).throw(cr.ReassemblyError("no RAIChU")))
        with pytest.raises(cr.ReassemblyError):
            cj.run_curated_join(sample)
        assert not out.exists(), "nothing is written when the re-assembly cannot run"

    def test_skip_reassembly_and_the_ensure_join_fallback_run_no_raichu(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        sample = self._tree(tmp_path)
        prediction = _assembled([("d1", "G1", 100, 1)])
        entry = _entry(prediction, [_call("d1", "G1", "tryptophan")])
        monkeypatch.setattr(cj, "build_join", lambda *a, **k: (_report(entry), _structure(prediction)))
        monkeypatch.setattr(cj, "draw_curated_structures", lambda _r, _p: (0, 0))
        monkeypatch.setattr(cr, "preflight", lambda python=None: (_ for _ in ()).throw(AssertionError("no RAIChU is wanted")))
        report = cj.run_curated_join(sample, reassemble=False)
        assert report.entries[0].curated_reassembly.status == "not_requested"  # type: ignore[union-attr]
        assert cj.join_payloads(report)["BGC_001"]["curated_reassembly"]["status"] == "not_requested"

    def test_the_payload_carries_the_alternative_and_chemical_structures_record_omits_it(self) -> None:
        prediction = _assembled([("d1", "G1", 100, 1)])
        report = _report(_entry(prediction, [_call("d1", "G1", "tryptophan")]))
        cr.reassemble(report, _structure(prediction), _Runner())
        payload = cj.join_payloads(report)[prediction.bgc_id]["curated_reassembly"]
        assert payload["status"] == "assembled" and payload["score_type"] == "curated"
        assert "curated_reassembly" not in prediction.model_dump(mode="json"), "Chemical Structure's report never holds it"
        merged = TierAStructurePrediction.model_validate({**prediction.model_dump(mode="json"), "curated_reassembly": payload})
        assert merged.curated_reassembly is not None and merged.model_dump(mode="json")["curated_reassembly"]["smiles"] == payload["smiles"]
        assert StructureOfRecordReport.model_validate_json(report.model_dump_json()).reassembly["assembled"] == 1


class TestTheWorker:
    def test_every_curated_substrate_is_forced_and_nothing_else_changes(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from funsuite_bgc_np.consolidation import core_extent

        monkeypatch.setattr(core_extent, "gene_scope_view", lambda bgc, scope: SimpleNamespace(loci=frozenset({"G1"})))
        seen: dict[str, Any] = {}

        class FakeRaichu:
            version = "1.0.2"

            def predict_structure(self, **kwargs: Any) -> dict[str, Any]:
                seen.update(kwargs)
                return {"smiles": "CCN", "cyclic_smiles": [], "details": {"modules": [{"domain_id": "d1", "raichu_substrate": "tryptophan"}]}, "warnings": []}

        class FakePredictor:
            _raichu = FakeRaichu()

            @staticmethod
            def assess_structure_completeness(smiles: str | None, details: dict[str, Any] | None = None) -> None:
                return None

        prediction = _assembled([("d1", "G1", 100, 1), ("d2", "G2", 4000, 1)], metadata={"gene_scope": {"used": "core"}})
        (choice,) = cr.plan_choices(prediction, [_call("d1", "G1", "tryptophan")])
        out = cr.assemble_item(FakePredictor(), SimpleNamespace(), prediction, [choice], None)
        assert seen["forced_domains"] == ["d1"] and seen["output_svg_dir"] is None and seen["gene_loci"] == frozenset({"G1"})
        by_id = {d.domain_id: d for d in seen["domains"]}
        assert (by_id["d1"].predicted_substrate, by_id["d1"].tool) == ("tryptophan", cr.CURATED_TOOL)
        assert by_id["d2"].predicted_substrate is None and by_id["d2"].tool == "antiSMASH_NRPSPredictor", "an A domain with no curated call is left as Chemical Structure had it"
        assert out["smiles"] == "CCN" and out["structure_method"] == "upstream:raichu@1.0.2" and out["error"] is None
