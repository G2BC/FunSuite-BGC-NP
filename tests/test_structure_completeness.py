"""The wildcard-fragment policy of T113 (decision 19): flag it, keep it visible, withhold it.

A SMILES with a wildcard (dummy) atom, which RAIChU draws for an unassigned module, is a fragment,
not a compound. These tests cover the shared helper (``structure_completeness``), the data
contract (``StructureCompleteness``, older reports still load) and the entry point of every
scorer and service that could receive such a SMILES: BGC-MAP (``canonical_smiles`` and the
runner), NPClassifier, ClassyFire, ADMET-AI and Deep-PK. The orchestrators (Chemical Structure, Chemical Classification and Bioactivity & Properties) are
tested in ``test_chemical_structure.py`` / ``test_chemical_classification.py`` / ``test_bioactivity_properties.py``. No network and no model is
used: every transport raises when it is called, which is how "no request reaches a service" is
checked.
"""

from __future__ import annotations

import csv
import json
import sys
import types
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from pydantic import ValidationError

from funsuite_bgc_np import admet_ai as admet_mod
from funsuite_bgc_np import bgc_mac_map as mod
from funsuite_bgc_np.admet_ai import AdmetAiError, run_admet_predict
from funsuite_bgc_np.bgc_mac_map import BgcMacMapRunner, canonical_smiles, run_upstream_predict
from funsuite_bgc_np.classyfire import (
    ClassyFireClient,
    ClassyFireConfig,
    ClassyFireError,
    inchikey_from_smiles,
)
from funsuite_bgc_np.cli import main
from funsuite_bgc_np.consolidation.models import (
    ConsolidatedSampleReport,
    ChemicalStructureReport,
    StructureCompleteness,
    TierAStructurePrediction,
)
from funsuite_bgc_np.deeppk import DeepPKClient, DeepPKConfig
from funsuite_bgc_np.npclassifier import NPClassifierDriver, check_npclassifier_health
from funsuite_bgc_np.structure_completeness import (
    TOOLKIT_PIKACHU,
    TOOLKIT_RDKIT,
    WILDCARD_METHOD,
    WildcardSmilesError,
    assess_structure,
    completeness_from_record,
    count_wildcard_atoms,
    incomplete_reason,
    is_partial,
    refuse_wildcard,
    split_wildcard,
    withheld_of,
)

FRAGMENT = "OC(=O)C[*]"  # BGC_008 of NC_007194.1 (PKS): an unassigned module left as a wildcard
WHOLE = "CC(=O)O"
TWO_WILDCARDS = "[*]C(=O)O[*]"


def _no_request(*_args: Any, **_kwargs: Any) -> Any:
    raise AssertionError("a request was made for a SMILES that must be withheld")


# ---------------------------------------------------------------------------------------------
# The helper
# ---------------------------------------------------------------------------------------------


class TestCountingAtoms:
    @pytest.mark.parametrize("toolkit", [TOOLKIT_RDKIT, TOOLKIT_PIKACHU])
    def test_wildcard_atoms_are_counted_on_the_parsed_structure(self, toolkit: str) -> None:
        assert count_wildcard_atoms(FRAGMENT, toolkit) == 1
        assert count_wildcard_atoms("OC(=O)C*", toolkit) == 1  # the bare form is the same atom
        assert count_wildcard_atoms("C[*:1]", toolkit) == 1  # an atom-mapped wildcard too
        assert count_wildcard_atoms(TWO_WILDCARDS, toolkit) == 2
        assert count_wildcard_atoms(WHOLE, toolkit) == 0
        assert count_wildcard_atoms("NC(Cc1ccccc1)C(=O)O", toolkit) == 0

    @pytest.mark.parametrize("toolkit", [TOOLKIT_RDKIT, TOOLKIT_PIKACHU])
    def test_an_unparsable_or_empty_smiles_has_no_count(self, toolkit: str) -> None:
        assert count_wildcard_atoms("not-a-smiles", toolkit) is None
        assert count_wildcard_atoms("   ", toolkit) is None

    def test_both_toolkits_agree_on_what_chemical_structure_and_the_consumers_see(self) -> None:
        """Chemical Structure counts with PIKAChU (funsuite-raichu has no RDKit), every consumer with RDKit."""
        corpus = [FRAGMENT, WHOLE, TWO_WILDCARDS, "OC(=O)C*", "NCC(=O)NC(C)C(=O)O", "C[*:1]", "c1ccccc1[*]"]
        for smiles in corpus:
            assert count_wildcard_atoms(smiles, TOOLKIT_RDKIT) == count_wildcard_atoms(smiles, TOOLKIT_PIKACHU), smiles

    def test_an_unknown_toolkit_is_a_programming_error(self) -> None:
        with pytest.raises(ValueError, match="unknown toolkit"):
            count_wildcard_atoms(FRAGMENT, "openbabel")


class TestAssessment:
    def test_a_fragment_is_partial_with_its_reason_and_provenance(self) -> None:
        flag = assess_structure(FRAGMENT, toolkit=TOOLKIT_PIKACHU, unassigned_modules=[3, 1])
        assert flag is not None
        assert (flag.status, flag.wildcard_atoms, flag.unassigned_modules) == ("partial", 1, [1, 3])
        assert flag.method == WILDCARD_METHOD == "funsuite-heuristic:wildcard-atom"
        assert flag.toolkit.startswith("pikachu-chem@")
        assert flag.reason is not None and flag.reason.startswith("incomplete structure:")
        assert "module_index 1, 3" in flag.reason
        assert is_partial(flag)

    def test_a_whole_molecule_is_complete_and_names_no_reason(self) -> None:
        flag = assess_structure(WHOLE, unassigned_modules=[2])  # modules are ignored without a wildcard
        assert flag is not None
        assert (flag.status, flag.wildcard_atoms, flag.reason, flag.unassigned_modules) == ("complete", 0, None, [])
        assert flag.toolkit.startswith("rdkit@")
        assert not is_partial(flag)

    def test_no_smiles_and_an_unparsable_smiles_have_no_flag(self) -> None:
        assert assess_structure(None) is None
        assert assess_structure("  ") is None
        assert assess_structure("not-a-smiles") is None

    def test_the_reason_is_the_same_text_every_consumer_records(self) -> None:
        assert incomplete_reason(2) == (
            "incomplete structure: the SMILES has 2 wildcard atom(s) (`*`), so it is a fragment and not a whole compound"
        )
        assert assess_structure(TWO_WILDCARDS).reason == incomplete_reason(2)  # type: ignore[union-attr]

    def test_the_model_refuses_a_flag_that_contradicts_itself(self) -> None:
        common = {"toolkit": "rdkit@x", "method": WILDCARD_METHOD}
        with pytest.raises(ValidationError, match="contradicts"):
            StructureCompleteness(status="partial", wildcard_atoms=0, reason="r", **common)
        with pytest.raises(ValidationError, match="contradicts"):
            StructureCompleteness(status="complete", wildcard_atoms=2, **common)
        with pytest.raises(ValidationError, match="carries the reason"):
            StructureCompleteness(status="partial", wildcard_atoms=1, **common)
        with pytest.raises(ValidationError, match="method"):
            StructureCompleteness(status="complete", wildcard_atoms=0, toolkit="rdkit@x", method="rdkit")


class TestReadingARecord:
    """What a consumer does with the flag a record carries, and with none (an older report)."""

    def test_a_partial_flag_is_honoured_as_written(self) -> None:
        written = assess_structure(FRAGMENT, toolkit=TOOLKIT_PIKACHU, unassigned_modules=[4])
        assert written is not None
        for form in (written, written.model_dump()):
            read = completeness_from_record(form, FRAGMENT)
            assert read is not None and read.unassigned_modules == [4] and read.toolkit.startswith("pikachu-chem@")

    def test_a_record_without_a_flag_is_checked_against_its_smiles(self) -> None:
        """T113 old reports: a wildcard SMILES written before the flag existed is withheld too."""
        flag = completeness_from_record(None, FRAGMENT)
        assert flag is not None and flag.status == "partial" and flag.toolkit.startswith("rdkit@")
        whole = completeness_from_record(None, WHOLE)
        assert whole is not None and whole.status == "complete"

    def test_a_complete_flag_is_not_trusted_against_a_wildcard_smiles(self) -> None:
        stale = assess_structure(WHOLE)
        assert stale is not None
        flag = completeness_from_record(stale.model_dump(), FRAGMENT)
        assert flag is not None and flag.status == "partial"

    def test_a_complete_flag_is_kept_for_a_whole_smiles(self) -> None:
        written = assess_structure(WHOLE, toolkit=TOOLKIT_PIKACHU)
        assert written is not None
        assert completeness_from_record(written, WHOLE) == written

    def test_a_malformed_flag_is_ignored_and_the_smiles_decides(self) -> None:
        flag = completeness_from_record({"status": "complete", "wildcard_atoms": 9}, FRAGMENT)
        assert flag is not None and flag.status == "partial" and flag.wildcard_atoms == 1

    def test_no_smiles_means_no_flag_and_an_unparsable_one_keeps_the_record_flag(self) -> None:
        assert completeness_from_record(assess_structure(WHOLE), None) is None
        assert completeness_from_record(None, "not-a-smiles") is None
        kept = assess_structure(WHOLE, toolkit=TOOLKIT_PIKACHU)
        assert completeness_from_record(kept, "not-a-smiles") == kept

    def test_the_withheld_mapping_of_a_record(self) -> None:
        assert withheld_of({"withheld": {"bgc_map": "r"}}) == {"bgc_map": "r"}
        assert withheld_of({}) == {} and withheld_of(None) == {} and withheld_of({"withheld": "x"}) == {}


class TestGuards:
    def test_refuse_wildcard_raises_a_value_error_with_the_reason(self) -> None:
        refuse_wildcard(WHOLE)
        refuse_wildcard("not-a-smiles")  # not a wildcard: the consumer reports it in its own words
        with pytest.raises(WildcardSmilesError, match="incomplete structure") as err:
            refuse_wildcard(FRAGMENT)
        assert isinstance(err.value, ValueError) and err.value.smiles == FRAGMENT and err.value.atoms == 1

    def test_split_keeps_order_and_leaves_the_unparsable_to_the_consumer(self) -> None:
        whole, withheld = split_wildcard([WHOLE, FRAGMENT, "not-a-smiles", TWO_WILDCARDS, "CCO"])
        assert whole == [WHOLE, "not-a-smiles", "CCO"]
        assert withheld == {FRAGMENT: incomplete_reason(1), TWO_WILDCARDS: incomplete_reason(2)}


# ---------------------------------------------------------------------------------------------
# The data contract: an older report still loads, the flag round-trips
# ---------------------------------------------------------------------------------------------


class TestDataContract:
    def test_an_older_chemical_structure_report_loads_with_no_flag(self) -> None:
        older = {
            "sample_id": "S",
            "created_at": "2026-09-01T00:00:00Z",
            "predictions": [
                {
                    "bgc_id": "BGC_008",
                    "consensus_class": "T1PKS",
                    "status": "Eligible - Processed",
                    "predicted_structure_smiles": FRAGMENT,
                    "bgc_map_match_score": 0.0196,
                }
            ],
        }
        report = ChemicalStructureReport.model_validate(older)
        prediction = report.predictions[0]
        assert prediction.structure_completeness is None  # not assessed: loading changes nothing
        assert prediction.predicted_structure_smiles == FRAGMENT and prediction.bgc_map_match_score == 0.0196
        assert "withheld" not in prediction.metadata

    def test_an_older_consolidated_report_with_structures_loads(self) -> None:
        report = ConsolidatedSampleReport.model_validate(
            {
                "sample_id": "S",
                "created_at": "2026-09-01T00:00:00Z",
                "bgcs": [
                    {
                        "consolidated_id": "BGC_1",
                        "scaffold": "s1",
                        "consensus_class": "PKS",
                        "consensus_tier": "High",
                        "max_start": 1,
                        "max_end": 100,
                        "mobilome": {},
                        "structure_prediction": {
                            "bgc_id": "BGC_1",
                            "consensus_class": "PKS",
                            "status": "Eligible - Processed",
                            "predicted_structure_smiles": FRAGMENT,
                        },
                    }
                ],
            }
        )
        assert report.bgcs[0].structure_prediction is not None
        assert report.bgcs[0].structure_prediction.structure_completeness is None

    def test_the_flag_round_trips_through_json(self) -> None:
        flag = assess_structure(FRAGMENT, toolkit=TOOLKIT_PIKACHU, unassigned_modules=[2])
        prediction = TierAStructurePrediction(
            bgc_id="B", consensus_class="PKS", status="s", predicted_structure_smiles=FRAGMENT, structure_completeness=flag
        )
        again = TierAStructurePrediction.model_validate(json.loads(prediction.model_dump_json()))
        assert again.structure_completeness == flag and again.predicted_structure_smiles == FRAGMENT


# ---------------------------------------------------------------------------------------------
# BGC-MAP
# ---------------------------------------------------------------------------------------------


def _bare_runner(tmp_path: Path) -> BgcMacMapRunner:
    runner = BgcMacMapRunner.__new__(BgcMacMapRunner)
    runner.root = tmp_path
    runner.device = types.SimpleNamespace(type="cpu")
    runner.upstream_commit = None
    runner._esm_batching = {}
    return runner


class _Bgc:
    def __init__(self, gbk: str) -> None:
        self.gbk, self.bgc_number, self.gene_number = gbk, Path(gbk).stem, 3

    def get_enzyme_list(self) -> list[int]:
        return [1, 2, 3]


class TestBgcMap:
    def test_canonical_smiles_refuses_a_wildcard_atom_rdkit_parses(self) -> None:
        from rdkit import Chem

        assert Chem.MolFromSmiles(FRAGMENT) is not None  # RDKit accepts it, which is the defect
        with pytest.raises(WildcardSmilesError, match="incomplete structure"):
            canonical_smiles(FRAGMENT)
        with pytest.raises(ValueError, match="could not parse"):
            canonical_smiles("not-a-smiles")
        assert canonical_smiles(WHOLE) == "CC(=O)O"

    def test_the_runner_scores_the_whole_smiles_and_withholds_the_fragment_in_place(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        gbk = tmp_path / "region001.gbk"
        gbk.write_text("LOCUS x\n")
        runner = _bare_runner(tmp_path)
        seen: dict[str, Any] = {}

        def fake_match(path: Path, raw: list[str], canonical: list[str], cache_dir: Any) -> list[dict[str, Any]]:
            seen["raw"], seen["canonical"] = list(raw), list(canonical)
            base = runner._base_result(_Bgc(str(path)), path, mod.METHOD_BGC_MAP)
            return [
                {**base, "warnings": [], "smiles": r, "canonical_smiles": c, "match_score": 0.61}
                for r, c in zip(raw, canonical, strict=True)
            ]

        monkeypatch.setattr(runner, "_match_canonical", fake_match)
        monkeypatch.setattr(runner, "featurise", lambda path, smiles=None: pytest.fail("parsed the GenBank for nothing"))
        results = runner.match_products(gbk, [FRAGMENT, WHOLE, TWO_WILDCARDS])

        assert seen["raw"] == [WHOLE] and seen["canonical"] == ["CC(=O)O"]  # only the whole one is scored
        assert [r["smiles"] for r in results] == [FRAGMENT, WHOLE, TWO_WILDCARDS]  # caller's order
        assert [r["match_score"] for r in results] == [None, 0.61, None]
        assert results[0]["withheld"] == incomplete_reason(1) and results[2]["withheld"] == incomplete_reason(2)
        assert results[0]["canonical_smiles"] is None and results[0]["esm_batching"] is None
        assert results[0]["warnings"] == [f"region001.gbk: BGC-MAP not run: {incomplete_reason(1)}"]
        assert "withheld" not in results[1]
        assert results[0]["bgc_id"] == "region001" and results[0]["method"] == mod.METHOD_BGC_MAP

    def test_only_fragments_embed_nothing(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        gbk = tmp_path / "region001.gbk"
        gbk.write_text("LOCUS x\n")
        runner = _bare_runner(tmp_path)
        monkeypatch.setattr(runner, "featurise", lambda path, smiles=None: _Bgc(str(path)))
        monkeypatch.setattr(runner, "_match_canonical", lambda *a, **k: pytest.fail("scored a fragment"))
        monkeypatch.setattr(runner, "get_bgc_embedding", lambda *a, **k: pytest.fail("embedded for a fragment"))
        (result,) = runner.match_products(gbk, [FRAGMENT])
        assert result["match_score"] is None and result["withheld"] == incomplete_reason(1)
        assert result["n_sequences"] == 3 and result["gbk_file"] == str(gbk)

    def test_upstream_cli_mode_refuses_before_touching_anything(self, tmp_path: Path) -> None:
        with pytest.raises(WildcardSmilesError):
            run_upstream_predict(tmp_path / "missing.gbk", smiles=FRAGMENT)
        with pytest.raises(WildcardSmilesError):
            run_upstream_predict(tmp_path / "missing.gbk", smiles=[WHOLE, FRAGMENT])

    def test_cli_bgc_map_upstream_cli_names_the_fragment(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        gbk = tmp_path / "region001.gbk"
        gbk.write_text("LOCUS x\n")
        with pytest.raises(SystemExit) as exit_info:
            main(["bgc-map", str(gbk), "--smiles", FRAGMENT, "--upstream-cli", "--log-dir", str(tmp_path / "logs")])
        assert exit_info.value.code == 2
        error = capsys.readouterr().err
        assert "wildcard atom" in error and FRAGMENT in error and "incomplete structure" in error

    def test_cli_bgc_map_reports_the_withheld_fragment_from_the_driver(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        gbk = tmp_path / "region001.gbk"
        gbk.write_text("LOCUS x\n")
        answer = {
            "map": {
                "0": {
                    "result": [
                        {
                            "bgc_id": "region001",
                            "gbk_file": str(gbk),
                            "method": mod.METHOD_BGC_MAP,
                            "smiles": FRAGMENT,
                            "match_score": None,
                            "withheld": incomplete_reason(1),
                            "warnings": [f"region001.gbk: BGC-MAP not run: {incomplete_reason(1)}"],
                        }
                    ]
                }
            }
        }
        with (
            patch("funsuite_bgc_np.cli.ensure_tool_ready"),
            patch("funsuite_bgc_np.cli.run_bgc_mac_map_batch", return_value=answer) as driver,
        ):
            rc = main(["bgc-map", str(gbk), "--smiles", FRAGMENT, "--log-dir", str(tmp_path / "logs")])
        assert rc in (0, None)
        assert driver.call_args.kwargs["map_jobs"]["0"][1] == [FRAGMENT]  # the driver is where it is withheld
        out = capsys.readouterr().out
        assert "none" in out and "incomplete structure" in out and FRAGMENT in out


# ---------------------------------------------------------------------------------------------
# NPClassifier, ClassyFire, Deep-PK, ADMET-AI: no request, no input row
# ---------------------------------------------------------------------------------------------


class TestServices:
    def test_npclassifier_classify_many_runs_nothing_for_a_fragment(self) -> None:
        driver = NPClassifierDriver(python="/not/used")
        with patch.object(NPClassifierDriver, "_run", side_effect=AssertionError("no driver run")):
            results, failures = driver.classify_many([FRAGMENT, TWO_WILDCARDS])
        assert results == {} and driver.runs == 0
        assert [f["smiles"] for f in failures] == [FRAGMENT, TWO_WILDCARDS]
        assert all(f["withheld"] is True and "attempts" not in f and "http_status" not in f for f in failures)
        assert failures[0]["message"] == f"{incomplete_reason(1)}; it was not given to NP-Classifier"

    def test_npclassifier_health_needs_rdkit_for_the_check(self) -> None:
        """The wildcard rule counts dummy atoms with RDKit in the calling environment: its absence is a
        pre-flight failure there, whatever the helper environment holds."""
        helper = {"tensorflow": True}
        with patch("funsuite_bgc_np.npclassifier.npclassifier_asset_problems", return_value={"upstream_clone": [], "models": []}), patch(
            "funsuite_bgc_np.npclassifier.npclassifier_env_python", return_value=Path(sys.executable)
        ), patch("funsuite_bgc_np.npclassifier.probe_packages", return_value=helper):
            assert check_npclassifier_health()["packages"]["rdkit (this environment)"] is True
            with patch("funsuite_bgc_np.npclassifier.importlib.util.find_spec", return_value=None):
                health = check_npclassifier_health()
        assert health["ready"] is False and health["packages"]["rdkit (this environment)"] is False
        assert any("rdkit" in error and "nothing is pip-installed" in error for error in health["errors"])

    def test_classyfire_classify_many_sends_and_reads_nothing_for_a_fragment(self, tmp_path: Path) -> None:
        client = ClassyFireClient(
            ClassyFireConfig(cache_dir=tmp_path / "cf", requests_per_second=0.0),
            transport=_no_request,
            sleep=lambda _s: None,
        )
        results, failures = client.classify_many([FRAGMENT])
        assert results == {} and client.requests_sent == 0 and client.cache_hits == 0
        (failure,) = failures
        assert failure["withheld"] is True and failure["attempts"] == 0 and failure["inchikey"] is None
        assert failure["message"] == f"{incomplete_reason(1)}; nothing was sent to ClassyFire"
        with pytest.raises(ClassyFireError, match="incomplete structure"):
            client.classify(FRAGMENT)

    def test_classyfire_messages_say_what_actually_happened(self) -> None:
        """The InChIKey step failed on `[*]` with "RDKit could not parse the SMILES" although RDKit
        parsed it: each cause now has its own message."""
        with pytest.raises(ClassyFireError) as wildcard:
            inchikey_from_smiles(FRAGMENT)
        assert "incomplete structure" in str(wildcard.value) and "could not parse" not in str(wildcard.value)
        assert "nothing was sent to ClassyFire" in str(wildcard.value)
        with pytest.raises(ClassyFireError) as garbage:
            inchikey_from_smiles("not-a-smiles")
        assert "RDKit could not parse the SMILES" in str(garbage.value)
        with patch("rdkit.Chem.MolToInchiKey", return_value=""), pytest.raises(ClassyFireError) as no_key:
            inchikey_from_smiles(WHOLE)
        assert "parsed the SMILES but InChI gave no valid InChIKey" in str(no_key.value)
        assert "could not parse" not in str(no_key.value)
        assert inchikey_from_smiles(WHOLE) == "QTBSBXVTEAMEQO-UHFFFAOYSA-N"  # acetic acid

    def test_deeppk_predict_many_sends_no_job_for_a_fragment(self, tmp_path: Path) -> None:
        client = DeepPKClient(
            DeepPKConfig(cache_dir=tmp_path / "dp"), transport=_no_request, sleep=lambda _s: None
        )
        results, failures = client.predict_many([FRAGMENT, TWO_WILDCARDS])
        assert results == {} and client.requests_sent == 0 and client.jobs == []
        assert [f["smiles"] for f in failures] == [FRAGMENT, TWO_WILDCARDS]
        assert all(f["withheld"] is True and f["job_id"] is None for f in failures)
        assert failures[0]["message"] == f"{incomplete_reason(1)}; nothing was sent to Deep-PK"

    def test_admet_predict_leaves_a_fragment_out_of_the_input_csv(self, tmp_path: Path) -> None:
        submitted: list[list[str]] = []

        def fake_run(cmd: list[str], **_kwargs: Any) -> Any:
            data_path = Path(cmd[cmd.index("--data_path") + 1])
            with open(data_path, encoding="utf-8", newline="") as fh:
                submitted.append([row["smiles"] for row in csv.DictReader(fh)])
            save_path = Path(cmd[cmd.index("--save_path") + 1])
            header = ["smiles", *admet_mod.PHYSCHEM_COLUMNS]
            with open(save_path, "w", encoding="utf-8", newline="") as fh:
                writer = csv.writer(fh)
                writer.writerow(header)
                for smiles in submitted[-1]:
                    writer.writerow([smiles, *["1.0"] * len(admet_mod.PHYSCHEM_COLUMNS)])
            return types.SimpleNamespace(returncode=0, stdout="", stderr="")

        sp = MagicMock()
        sp.run.side_effect = fake_run
        with (
            patch.object(admet_mod, "run_process", sp.run),
            patch.object(admet_mod, "shutil") as sh,
            patch.object(admet_mod, "admet_ai_version", return_value="2.0.1"),
        ):
            sh.which.return_value = "/fake/bin/admet_predict"
            run = run_admet_predict([FRAGMENT, WHOLE, FRAGMENT], tmp_path / "admet")
        assert submitted == [[WHOLE]]  # the fragment never reaches admet_predict
        assert list(run.results) == [WHOLE] and run.failures == {}
        assert run.withheld == {FRAGMENT: f"{incomplete_reason(1)}; nothing was sent to ADMET-AI"}
        assert run.summary()["smiles_submitted"] == 1 and run.summary()["withheld"] == run.withheld

    def test_admet_predict_with_only_fragments_runs_nothing(self, tmp_path: Path) -> None:
        with (
            patch.object(admet_mod, "run_process", side_effect=_no_request),
            pytest.raises(AdmetAiError, match="every SMILES has a wildcard atom"),
        ):
            run_admet_predict([FRAGMENT], tmp_path / "admet")
        assert not (tmp_path / "admet" / admet_mod.INPUT_CSV_NAME).exists()


class TestStandaloneCommands:
    """``funsuite npclassifier|classyfire|deeppk --smiles 'OC(=O)C[*]'`` label the fragment WITHHELD
    and run or send nothing (the ClassyFire and Deep-PK transports are the real ones, pointed at a port
    nothing listens on: a request would come back as a connection failure, not as WITHHELD; the
    NP-Classifier driver run is replaced by one that fails the test if it is started)."""

    @pytest.mark.parametrize(
        ("command", "flags"),
        [
            ("npclassifier", []),
            ("classyfire", ["--mirror", "http://127.0.0.1:9", "--endpoint", "http://127.0.0.1:9", "--cache-dir", "CACHE"]),
            ("deeppk", ["--endpoint", "http://127.0.0.1:9/deeppk", "--cache-dir", "CACHE"]),
        ],
    )
    def test_the_fragment_is_withheld_not_failed(
        self, command: str, flags: list[str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        out = tmp_path / f"{command}.json"
        flags = [str(tmp_path / "cache") if flag == "CACHE" else flag for flag in flags]
        with patch("funsuite_bgc_np.cli.ensure_tool_ready"), patch.object(
            NPClassifierDriver, "_run", side_effect=AssertionError("no driver run")
        ):
            rc = main(
                [command, "--smiles", FRAGMENT, *flags, "--output", str(out), "--log-dir", str(tmp_path / "logs")]
            )
        assert rc == 1  # nothing was classified: it is not a success
        printed = capsys.readouterr().out
        assert f"[{FRAGMENT}] WITHHELD: incomplete structure" in printed and "FAILED" not in printed
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["results"] == [] and payload["failures"][0]["withheld"] is True
        assert payload.get("requests_sent", 0) == 0
