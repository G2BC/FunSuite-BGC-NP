"""Unit and integration tests for Bioactivity & Properties.

Bioactivity & Properties fills ``molecular_weight`` from PIKAChU and, through the upstream ``admet_predict``
command (ADMET-AI, T40), ``logp`` / ``tpsa`` / ``hbd`` / ``hba`` / ``qed`` /
``lipinski_violations``. ``rotatable_bonds``, the five bioactivity scores and
``predicted_targets`` must stay ``None`` / empty and declared ``not_computed``. The
``admet_predict`` subprocess is mocked here with a fake that writes a CSV carrying the
header verified against admet_ai 2.0.1 (a live run is recorded in
docs/bioactivity_properties.md); the values for Gly-Ala are the ones that live
run returned.
"""

from __future__ import annotations

import csv
import io
import json
import logging
import os
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from funsuite_bgc_np import admet_ai as admet_mod
from funsuite_bgc_np import bioactivity_properties
from funsuite_bgc_np.admet_ai import (
    PHYSCHEM_COLUMNS,
    AdmetAiError,
    AdmetAiPrediction,
    AdmetAiUnavailableError,
    admet_predict_command,
    parse_admet_predictions,
    run_admet_ai_payload,
    run_admet_predict,
)
from funsuite_bgc_np.cli import build_parser, main
from funsuite_bgc_np.defaults import THREAD_ENV_VARS, available_cpus
from funsuite_bgc_np.consolidation.models import (
    METHOD_NOT_COMPUTED,
    BioactivityProperties,
    BioactivityPropertiesReport,
)
from funsuite_bgc_np.prediction import predict_bioactivity
from funsuite_bgc_np.bioactivity_properties import (
    ADMET_AI_FIELDS,
    BIOACTIVITY_SCORE_FIELDS,
    NEVER_COMPUTED_PHYSCHEM_FIELDS,
    PHYSCHEM_FIELDS,
    PikachuUnavailableError,
    BioactivityPropertiesPredictor,
    pikachu_method_label,
    read_bioactivity_properties_input,
)
from funsuite_bgc_np.step_reports import ReportInputError

GLY_ALA_SMILES = "NCC(=O)NC(C)C(=O)O"  # C5H10N2O3, average mass 146.14
PHE_SMILES = "NC(Cc1ccccc1)C(=O)O"  # C9H11NO2, average mass 165.19
ADMET_METHOD = "upstream:admet-ai@2.0.1"
OLD_TSV_HEADERS = [
    "bgc_id",
    "predicted_structure_smiles",
    "molecular_weight",
    "logp",
    "tpsa",
    "hbd",
    "hba",
    "rotatable_bonds",
    "qed",
    "lipinski_violations",
    "antibacterial_score",
    "antifungal_score",
    "cytotoxic_anticancer_score",
    "antiviral_score",
    "immunosuppressive_score",
    "predicted_targets",
    "structure_completeness",
]
#: The two columns T230 appends (the Chemical Structure route and where the SMILES came from) and the two T454 appends (the wildcard check in its precise words, what the structure is).
TSV_HEADERS = [*OLD_TSV_HEADERS, "structure_route", "structure_source", "wildcard_status", "structure_scope", "structure_gene_scope"]

# admet_predict output for Gly-Ala, live run of admet_ai 2.0.1 on 2026-09-23 (physchem block
# verbatim; two of the 41 TDC endpoints and their DrugBank percentiles as representatives).
ENDPOINT_COLUMNS = ["AMES", "hERG"]
LIVE_ROWS: dict[str, dict[str, float]] = {
    GLY_ALA_SMILES: {
        "molecular_weight": 146.146,
        "logP": -1.4655999999999998,
        "hydrogen_bond_acceptors": 3.0,
        "hydrogen_bond_donors": 3.0,
        "Lipinski": 4.0,
        "QED": 0.4531041896404298,
        "stereo_centers": 1.0,
        "tpsa": 92.42,
        "PAINS_alert": 0.0,
        "BRENK_alert": 0.0,
        "NIH_alert": 0.0,
        "AMES": 0.12,
        "hERG": 0.05,
        "AMES_drugbank_approved_percentile": 8.5,
        "hERG_drugbank_approved_percentile": 3.0,
    },
    PHE_SMILES: {
        "molecular_weight": 165.192,
        "logP": -0.6,
        "hydrogen_bond_acceptors": 2.0,
        "hydrogen_bond_donors": 2.0,
        "Lipinski": 4.0,
        "QED": 0.55,
        "stereo_centers": 1.0,
        "tpsa": 63.32,
        "PAINS_alert": 0.0,
        "BRENK_alert": 0.0,
        "NIH_alert": 0.0,
        "AMES": 0.2,
        "hERG": 0.1,
        "AMES_drugbank_approved_percentile": 20.0,
        "hERG_drugbank_approved_percentile": 9.0,
    },
}
CSV_HEADER = (
    ["smiles"]
    + list(PHYSCHEM_COLUMNS)
    + ENDPOINT_COLUMNS
    + [f"{c}_drugbank_approved_percentile" for c in ENDPOINT_COLUMNS]
)


def _write_fake_preds(cmd: list[str]) -> None:
    """What admet_predict does with the input CSV: one output row per input SMILES, in order;
    a SMILES RDKit rejects keeps its row with every prediction column empty."""
    data_path = Path(cmd[cmd.index("--data_path") + 1])
    save_path = Path(cmd[cmd.index("--save_path") + 1])
    with open(data_path, encoding="utf-8", newline="") as fh:
        smiles_in = [row["smiles"] for row in csv.DictReader(fh)]
    save_path.parent.mkdir(parents=True, exist_ok=True)
    with open(save_path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(CSV_HEADER)
        for smiles in smiles_in:
            values = LIVE_ROWS.get(smiles)
            writer.writerow([smiles] + ([values[c] for c in CSV_HEADER[1:]] if values else [""] * (len(CSV_HEADER) - 1)))


class _FakeProc:
    def __init__(self, returncode: int = 0) -> None:
        self.returncode = returncode
        self.stdout = "Predicting 1/1\n"
        self.stderr = ""


@contextmanager
def _admet_runs() -> Iterator[MagicMock]:
    """``sp.run`` of the yielded mock stands in for admet_ai's ``run_process``, which runs
    ``admet_predict`` under its time limit (T88)."""
    sp = MagicMock()
    with patch.object(admet_mod, "run_process", sp.run):
        yield sp


@pytest.fixture
def fake_admet_predict():
    """Mock the admet_predict subprocess (binary on PATH, version 2.0.1, CSV written by the fake)."""
    calls: list[list[str]] = []

    def fake_run(cmd, **kwargs):
        calls.append(list(cmd))
        _write_fake_preds(list(cmd))
        return _FakeProc(0)

    # The module references are patched (not the global subprocess/shutil modules) so that
    # nothing else in the process, e.g. the reporter's platform probe, hits the fake.
    with (
        patch.object(admet_mod, "shutil") as sh,
        patch.object(admet_mod, "admet_ai_version", return_value="2.0.1"),
        _admet_runs() as sp,
    ):
        sh.which.return_value = "/fake/env/bin/admet_predict"
        sp.run.side_effect = fake_run
        sp.STDOUT = subprocess.STDOUT
        yield calls


def _assert_not_computed_beyond(result: BioactivityProperties, computed: tuple[str, ...]) -> None:
    """Every physchem field outside ``computed`` plus the scores/targets is null and declared not_computed."""
    provenance = result.metadata["provenance"]
    for field in PHYSCHEM_FIELDS:
        if field in computed:
            assert getattr(result, field) is not None, field
            assert provenance[field] == ADMET_METHOD
        else:
            assert getattr(result, field) is None, f"{field} must be None"
            assert provenance[field] == METHOD_NOT_COMPUTED
    for field in BIOACTIVITY_SCORE_FIELDS:
        assert getattr(result, field) is None, f"{field} must be None (T11)"
    assert result.predicted_targets == []
    assert provenance["bioactivity_scores"] == METHOD_NOT_COMPUTED
    assert provenance["predicted_targets"] == METHOD_NOT_COMPUTED


def _assert_only_molecular_weight_may_be_filled(result: BioactivityProperties) -> None:
    _assert_not_computed_beyond(result, computed=())
    assert result.metadata["provenance"]["molecular_weight"] == result.method
    assert result.metadata["admet_ai"] is None


def _write_chemical_structure(sample_dir: Path, predictions: list[dict]) -> Path:
    structures_dir = sample_dir / "chemical_structure"
    structures_dir.mkdir(parents=True, exist_ok=True)
    path = structures_dir / "chemical_structure.json"
    path.write_text(json.dumps({"sample_id": sample_dir.name, "predictions": predictions}), encoding="utf-8")
    return path


def _gly_ala_prediction() -> AdmetAiPrediction:
    row = LIVE_ROWS[GLY_ALA_SMILES]
    return AdmetAiPrediction(
        smiles=GLY_ALA_SMILES,
        method=ADMET_METHOD,
        physchem={c: row[c] for c in PHYSCHEM_COLUMNS},
        admet={c: row[c] for c in ENDPOINT_COLUMNS},
        drugbank_percentiles={f"{c}_drugbank_approved_percentile": row[f"{c}_drugbank_approved_percentile"] for c in ENDPOINT_COLUMNS},
    )


class TestAdmetAiContract:
    """The wrapper follows the admet_ai 2.0.1 command line and CSV contract; nothing is computed here."""

    def test_command_line_is_the_verified_one(self, tmp_path: Path) -> None:
        cmd = admet_predict_command(tmp_path / "in.csv", tmp_path / "preds.csv")
        assert cmd == [
            "admet_predict",
            "--data_path",
            str(tmp_path / "in.csv"),
            "--save_path",
            str(tmp_path / "preds.csv"),
            "--smiles_column",
            "smiles",
        ]
        assert admet_predict_command(tmp_path / "a", tmp_path / "b", num_workers=0)[-2:] == ["--num_workers", "0"]

    def test_parse_live_header_valid_and_invalid_rows(self, tmp_path: Path) -> None:
        preds = tmp_path / "preds.csv"
        with open(tmp_path / "in.csv", "w", encoding="utf-8", newline="") as fh:
            csv.writer(fh).writerows([["smiles"], [GLY_ALA_SMILES], ["not-a-smiles"]])
        _write_fake_preds(["admet_predict", "--data_path", str(tmp_path / "in.csv"), "--save_path", str(preds)])

        results, failures = parse_admet_predictions(preds, method=ADMET_METHOD)
        assert list(results) == [GLY_ALA_SMILES]
        assert list(failures) == ["not-a-smiles"]
        assert "RDKit could not parse" in failures["not-a-smiles"]
        pred = results[GLY_ALA_SMILES]
        assert pred.method == ADMET_METHOD
        assert pred.physchem["Lipinski"] == 4.0 and pred.physchem["stereo_centers"] == 1.0
        assert pred.admet == {"AMES": 0.12, "hERG": 0.05}
        assert pred.drugbank_percentiles == {"AMES_drugbank_approved_percentile": 8.5, "hERG_drugbank_approved_percentile": 3.0}
        # Field mapping: hba/hbd as ints, lipinski_violations = 4 - satisfied, the rest unchanged.
        assert pred.bioactivity_fields() == {
            "logp": -1.4655999999999998,
            "tpsa": 92.42,
            "hba": 3,
            "hbd": 3,
            "qed": 0.4531041896404298,
            "lipinski_violations": 0,
        }

    def test_parse_rejects_a_csv_without_the_physchem_block(self, tmp_path: Path) -> None:
        preds = tmp_path / "preds.csv"
        preds.write_text("smiles,AMES\nCCO,0.1\n", encoding="utf-8")
        with pytest.raises(AdmetAiError, match="physicochemical column"):
            parse_admet_predictions(preds, method=ADMET_METHOD)
        preds.write_text("structure,AMES\nCCO,0.1\n", encoding="utf-8")
        with pytest.raises(AdmetAiError, match="no 'smiles' column"):
            parse_admet_predictions(preds, method=ADMET_METHOD)

    def test_run_writes_input_csv_invokes_binary_once_and_parses(self, tmp_path: Path, fake_admet_predict) -> None:
        run = run_admet_predict([GLY_ALA_SMILES, PHE_SMILES, GLY_ALA_SMILES, "not-a-smiles"], tmp_path / "wd")
        assert fake_admet_predict == [
            [
                "/fake/env/bin/admet_predict",
                "--data_path",
                str(tmp_path / "wd" / "admet_ai_input.csv"),
                "--save_path",
                str(tmp_path / "wd" / "admet_ai_predictions.csv"),
                "--smiles_column",
                "smiles",
            ]
        ]
        assert (tmp_path / "wd" / "admet_ai_input.csv").read_text(encoding="utf-8").splitlines() == [
            "smiles",
            GLY_ALA_SMILES,
            PHE_SMILES,
            "not-a-smiles",
        ]
        assert run.version == "2.0.1" and run.method == ADMET_METHOD
        assert set(run.results) == {GLY_ALA_SMILES, PHE_SMILES}
        assert list(run.failures) == ["not-a-smiles"]
        assert run.summary()["smiles_submitted"] == 3 and run.summary()["smiles_predicted"] == 2

    def test_missing_binary_is_loud_and_names_the_env(self, tmp_path: Path) -> None:
        with patch.object(admet_mod, "shutil") as sh, _admet_runs() as sp:
            sh.which.return_value = None
            with pytest.raises(AdmetAiUnavailableError, match="admet_ai.yaml") as excinfo:
                run_admet_predict([GLY_ALA_SMILES], tmp_path / "wd")
        assert "--skip-admet-ai" in str(excinfo.value)
        sp.run.assert_not_called()

    def test_non_zero_exit_and_missing_output_are_errors(self, tmp_path: Path) -> None:
        with (
            patch.object(admet_mod, "shutil") as sh,
            patch.object(admet_mod, "admet_ai_version", return_value="2.0.1"),
            _admet_runs() as sp,
        ):
            sh.which.return_value = "/fake/env/bin/admet_predict"
            sp.run.return_value = _FakeProc(1)
            with pytest.raises(AdmetAiError, match="exited with code 1"):
                run_admet_predict([GLY_ALA_SMILES], tmp_path / "wd")
            sp.run.return_value = _FakeProc(0)  # exit 0 but no CSV written
            with pytest.raises(AdmetAiError, match="wrote no"):
                run_admet_predict([GLY_ALA_SMILES], tmp_path / "wd")
        with pytest.raises(ValueError, match="no SMILES"):
            run_admet_predict([], tmp_path / "wd")

    def test_standalone_payload(self, tmp_path: Path, fake_admet_predict) -> None:
        payload = run_admet_ai_payload([PHE_SMILES, "not-a-smiles"], tmp_path / "wd")
        assert payload["tool"] == "admet-ai" and payload["version"] == "2.0.1" and payload["method"] == ADMET_METHOD
        assert [r["smiles"] for r in payload["results"]] == [PHE_SMILES]
        assert payload["results"][0]["physchem"]["tpsa"] == 63.32
        assert list(payload["failures"]) == ["not-a-smiles"]
        assert payload["output_csv"].endswith("admet_ai_predictions.csv")


class TestAdmetAiEnvironment:
    """T86: ADMET-AI is reached through FUNSUITE_ADMET_AI_ENV from any funsuite environment."""

    @staticmethod
    def _env(root: Path, *programs: str) -> Path:
        bin_dir = root / "bin"
        bin_dir.mkdir(parents=True)
        for name in ("python", *programs):
            (bin_dir / name).write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
            (bin_dir / name).chmod(0o755)
        return bin_dir

    def test_admet_predict_runs_from_the_named_env_only(self, tmp_path: Path, monkeypatch) -> None:
        elsewhere = self._env(tmp_path / "elsewhere", "admet_predict")
        env_bin = self._env(tmp_path / "funsuite-admet-ai", "admet_predict")
        monkeypatch.setenv("PATH", f"{elsewhere}{os.pathsep}{os.environ['PATH']}")
        monkeypatch.setenv("FUNSUITE_ADMET_AI_ENV", str(env_bin.parent))
        monkeypatch.setenv("PYTHONPATH", "/root-env/leak")
        calls: list[tuple[list[str], dict]] = []

        def fake_run(cmd, **kwargs):
            calls.append((list(cmd), kwargs["env"]))
            _write_fake_preds(list(cmd))
            return _FakeProc(0)

        with (
            patch.object(admet_mod, "distribution_version", return_value="2.0.1") as version,
            patch.object(admet_mod, "run_process", side_effect=fake_run),
        ):
            run = run_admet_predict([GLY_ALA_SMILES], tmp_path / "wd")

        version.assert_called_once_with(env_bin / "python", "admet_ai")
        assert run.method == ADMET_METHOD
        [(cmd, env)] = calls
        assert cmd[0] == str(env_bin / "admet_predict")
        assert env["PATH"].split(os.pathsep)[0] == str(env_bin)
        assert "PYTHONPATH" not in env
        # T100: torch/OpenMP/BLAS run with every available CPU unless a count is given; the
        # data-loader `--num_workers` is another thing and is never derived from it
        assert {env[name] for name in THREAD_ENV_VARS} == {str(available_cpus())}
        assert "--num_workers" not in cmd
        calls.clear()
        with (
            patch.object(admet_mod, "distribution_version", return_value="2.0.1"),
            patch.object(admet_mod, "run_process", side_effect=fake_run),
        ):
            run_admet_predict([GLY_ALA_SMILES], tmp_path / "wd", threads=3)
        [(_cmd, env)] = calls
        assert {env[name] for name in THREAD_ENV_VARS} == {"3"}

        # Strict: an env without admet_predict is not completed from PATH.
        (env_bin / "admet_predict").unlink()
        with pytest.raises(AdmetAiUnavailableError, match="FUNSUITE_ADMET_AI_ENV names"):
            run_admet_predict([GLY_ALA_SMILES], tmp_path / "wd")

    def test_health_probes_the_named_env(self, tmp_path: Path, monkeypatch) -> None:
        from funsuite_bgc_np.setup_tools import check_tool_health

        env_bin = self._env(tmp_path / "funsuite-admet-ai", "admet_predict")
        monkeypatch.setenv("FUNSUITE_ADMET_AI_ENV", str(env_bin.parent))
        package = tmp_path / "site-packages" / "admet_ai"
        for ensemble in ("admet_classification", "admet_regression"):
            (package / "resources" / "models" / ensemble).mkdir(parents=True)
            (package / "resources" / "models" / ensemble / "model_0.pt").write_bytes(b"x")
        (package / "resources" / "data").mkdir()
        for name in ("admet.csv", "drugbank_approved.csv"):
            (package / "resources" / "data" / name).write_text("smiles\n", encoding="utf-8")
        probed: list[Path] = []

        def status(python: Path, modules: dict[str, str]) -> dict[str, bool]:
            probed.append(python)
            return {pip: True for pip in modules.values()}

        with (
            patch.object(admet_mod, "module_status", side_effect=status),
            patch.object(admet_mod, "module_location", return_value=package) as location,
            patch.object(admet_mod, "distribution_version", return_value="2.0.1"),
        ):
            health = check_tool_health("admet_ai")
            assert health["ready"] is True, health["errors"]
            assert health["version"] == "2.0.1"
            assert health["binaries"] == {"admet_predict": True}
            assert probed == [env_bin / "python"]
            location.assert_called_with(env_bin / "python", "admet_ai")

            (package / "resources" / "data" / "admet.csv").unlink()
            health = check_tool_health("admet_ai")
            assert health["ready"] is False
            assert any("data/admet.csv" in err for err in health["errors"])

        monkeypatch.setenv("FUNSUITE_ADMET_AI_ENV", str(tmp_path / "missing-env"))
        health = check_tool_health("admet_ai")
        assert health["ready"] is False
        assert health["binaries"] == {"admet_predict": False}
        assert not any(health["packages"].values())
        assert all("FUNSUITE_ADMET_AI_ENV names" in err for err in health["errors"])


class TestBioactivityPropertiesRecord:
    """``predict_for_bgc`` never fabricates a value."""

    def test_smiles_without_admet_gives_pikachu_molecular_weight_only(self) -> None:
        result = BioactivityPropertiesPredictor().predict_for_bgc(
            bgc_id="BGC_RAICHU_001",
            consensus_class="NRPS",
            monomers=["Gly", "Ala"],
            smiles=GLY_ALA_SMILES,
        )
        assert isinstance(result, BioactivityProperties)
        assert result.predicted_structure_smiles == GLY_ALA_SMILES
        assert result.molecular_weight is not None
        assert 146.0 < result.molecular_weight < 146.3
        assert result.method == pikachu_method_label()
        assert result.method.startswith("upstream:pikachu-chem@")
        assert result.metadata["chemoinformatics_engine"].startswith("pikachu-chem@")
        assert result.metadata["monomer_count"] == 2
        _assert_only_molecular_weight_may_be_filled(result)

    def test_admet_row_fills_the_six_fields_with_admet_provenance(self) -> None:
        result = BioactivityPropertiesPredictor().predict_for_bgc(
            bgc_id="BGC_RAICHU_001",
            consensus_class="NRPS",
            monomers=["Gly", "Ala"],
            smiles=GLY_ALA_SMILES,
            admet=_gly_ala_prediction(),
        )
        # PIKAChU still owns molecular_weight; ADMET-AI owns the six drug-likeness fields.
        assert 146.0 < result.molecular_weight < 146.3
        assert result.metadata["provenance"]["molecular_weight"] == pikachu_method_label()
        assert result.method == ADMET_METHOD
        assert result.logp == -1.4655999999999998
        assert result.tpsa == 92.42
        assert result.hbd == 3 and result.hba == 3
        assert result.qed == 0.4531041896404298
        assert result.lipinski_violations == 0
        _assert_not_computed_beyond(result, computed=ADMET_AI_FIELDS)
        assert NEVER_COMPUTED_PHYSCHEM_FIELDS == ("rotatable_bonds",)
        admet_meta = result.metadata["admet_ai"]
        assert admet_meta["method"] == ADMET_METHOD
        assert admet_meta["physchem"]["molecular_weight"] == 146.146  # ADMET-AI's own MolWt, kept raw
        assert admet_meta["physchem"]["PAINS_alert"] == 0.0
        assert admet_meta["admet"] == {"AMES": 0.12, "hERG": 0.05}
        assert admet_meta["drugbank_percentiles"]["hERG_drugbank_approved_percentile"] == 3.0
        assert "admet_ai_error" not in result.metadata

    def test_admet_failure_leaves_fields_null_with_the_reason(self) -> None:
        result = BioactivityPropertiesPredictor().predict_for_bgc(
            bgc_id="BGC_X",
            consensus_class="NRPS",
            smiles=GLY_ALA_SMILES,
            admet_error="ADMET-AI returned no prediction for this SMILES",
        )
        assert result.molecular_weight is not None
        assert result.method == pikachu_method_label()
        assert result.metadata["admet_ai_error"].startswith("ADMET-AI returned no prediction")
        _assert_only_molecular_weight_may_be_filled(result)

    @pytest.mark.parametrize(
        ("consensus_class", "monomers"),
        [
            ("NRPS", ["Phe", "Leu", "Val"]),
            ("Hybrid PKS-NRPS", ["Malonyl-CoA", "Phe"]),
            ("Terpene", None),
            ("Indole alkaloid", []),
        ],
    )
    def test_no_smiles_means_nothing_is_fabricated(self, consensus_class: str, monomers: list[str] | None) -> None:
        # The former MonomerFallback / ClassFallback and per-class bioactivity constants are gone.
        result = BioactivityPropertiesPredictor().predict_for_bgc(
            bgc_id="BGC_001",
            consensus_class=consensus_class,
            monomers=monomers,
        )
        assert result.molecular_weight is None
        assert result.method == METHOD_NOT_COMPUTED
        assert result.metadata["chemoinformatics_engine"] is None
        assert result.metadata["consensus_class"] == consensus_class
        assert result.metadata["monomer_count"] == len(monomers or [])
        _assert_only_molecular_weight_may_be_filled(result)

    def test_unparseable_smiles_is_not_computed_with_a_reason(self) -> None:
        result = BioactivityPropertiesPredictor().predict_for_bgc(
            bgc_id="BGC_BAD",
            consensus_class="NRPS",
            smiles="not-a-smiles",
        )
        assert result.molecular_weight is None
        assert result.method == METHOD_NOT_COMPUTED
        assert "could not parse" in result.metadata["molecular_weight_error"]
        _assert_only_molecular_weight_may_be_filled(result)

    def test_atomless_smiles_is_not_reported_as_zero_mass(self) -> None:
        # PIKAChU parses "1" leniently into a structure with no atoms; a 0.0 mass would be fabricated.
        result = BioactivityPropertiesPredictor().predict_for_bgc(
            bgc_id="BGC_EMPTY",
            consensus_class="NRPS",
            smiles="1",
        )
        assert result.molecular_weight is None
        assert result.method == METHOD_NOT_COMPUTED
        assert "no atoms" in result.metadata["molecular_weight_error"]

    def test_missing_pikachu_is_a_loud_failure(self) -> None:
        predictor = BioactivityPropertiesPredictor()
        with patch.object(bioactivity_properties, "_PIKACHU_IMPORT_ERROR", ImportError("No module named 'pikachu'")):
            with pytest.raises(PikachuUnavailableError, match="funsuite setup"):
                predictor.predict_for_bgc(bgc_id="BGC_X", consensus_class="NRPS", smiles=GLY_ALA_SMILES)
            # Without a SMILES PIKAChU is not needed, and still nothing is fabricated.
            result = predictor.predict_for_bgc(bgc_id="BGC_Y", consensus_class="NRPS")
        assert result.molecular_weight is None
        assert result.method == METHOD_NOT_COMPUTED


class TestBioactivityPropertiesProcessSample:
    def test_process_sample_end_to_end_with_admet_ai(self, tmp_path: Path, fake_admet_predict) -> None:
        sample_dir = tmp_path / "sample_02"
        _write_chemical_structure(
            sample_dir,
            [
                {
                    "bgc_id": "BGC_010",
                    "consensus_class": "NRPS",
                    "predicted_monomer_sequence": ["Gly", "Ala"],
                    "predicted_structure_smiles": GLY_ALA_SMILES,
                },
                {
                    "bgc_id": "BGC_011",
                    "consensus_class": "Terpene",
                    "predicted_monomer_sequence": [],
                    "predicted_structure_smiles": None,
                },
                {
                    "bgc_id": "BGC_012",
                    "consensus_class": "NRPS",
                    "predicted_monomer_sequence": ["Gly", "Ala"],
                    "predicted_structure_smiles": GLY_ALA_SMILES,  # duplicate SMILES: submitted once
                },
                {
                    "bgc_id": "BGC_013",
                    "consensus_class": "NRPS",
                    "predicted_monomer_sequence": [],
                    "predicted_structure_smiles": "not-a-smiles",
                },
            ],
        )

        report = BioactivityPropertiesPredictor().process_sample(sample_dir)
        assert isinstance(report, BioactivityPropertiesReport)
        assert report.total_evaluated_bgcs == 4
        assert report.metadata["raichu_structures_profiled"] == 3
        assert report.metadata["molecular_weights_computed"] == 2
        assert report.metadata["admet_ai_profiles"] == 2
        assert report.metadata["chemoinformatics_engine"].startswith("pikachu-chem@")
        admet_meta = report.metadata["admet_ai"]
        assert admet_meta["enabled"] is True
        assert admet_meta["version"] == "2.0.1" and admet_meta["method"] == ADMET_METHOD
        assert admet_meta["smiles_submitted"] == 2 and admet_meta["smiles_predicted"] == 1
        assert list(admet_meta["failures"]) == ["not-a-smiles"]
        assert admet_meta["output_csv"] == str(sample_dir / "bioactivity_properties" / "admet_ai" / "admet_ai_predictions.csv")
        assert "--data_path" in admet_meta["command"]
        # One admet_predict run per sample, over the unique SMILES only.
        assert len(fake_admet_predict) == 1
        assert (sample_dir / "bioactivity_properties" / "admet_ai" / "admet_ai_input.csv").read_text(encoding="utf-8").splitlines() == [
            "smiles",
            GLY_ALA_SMILES,
            "not-a-smiles",
        ]
        assert report.metadata["not_computed"] == ["rotatable_bonds", *BIOACTIVITY_SCORE_FIELDS, "predicted_targets"]

        rec_010, rec_011, rec_012, rec_013 = report.predictions
        for rec in (rec_010, rec_012):
            assert rec.method == ADMET_METHOD and rec.qed == 0.4531041896404298 and rec.lipinski_violations == 0
            _assert_not_computed_beyond(rec, computed=ADMET_AI_FIELDS)
        assert rec_011.molecular_weight is None and rec_011.method == METHOD_NOT_COMPUTED
        _assert_only_molecular_weight_may_be_filled(rec_011)
        assert rec_013.molecular_weight is None and rec_013.qed is None
        assert "RDKit could not parse" in rec_013.metadata["admet_ai_error"]
        _assert_only_molecular_weight_may_be_filled(rec_013)

        # JSON output round-trips through the model.
        out_json = sample_dir / "bioactivity_properties" / "bioactivity_properties.json"
        assert out_json.is_file()
        reloaded = BioactivityPropertiesReport.model_validate(json.loads(out_json.read_text(encoding="utf-8")))
        assert reloaded.predictions[0].lipinski_violations == 0
        assert reloaded.predictions[0].metadata["provenance"]["qed"] == ADMET_METHOD
        assert reloaded.predictions[0].metadata["provenance"]["rotatable_bonds"] == METHOD_NOT_COMPUTED
        assert reloaded.predictions[1].metadata["provenance"]["qed"] == METHOD_NOT_COMPUTED

        # TSV: the 16 value columns as before (ADMET-AI columns filled, the rest N/A), the
        # structure_completeness column of T113 and the route and source columns of T230.
        tsv_path = sample_dir / "bioactivity_properties" / "bioactivity_predictions.tsv"
        assert tsv_path.is_file()
        rows = [line.split("\t") for line in tsv_path.read_text(encoding="utf-8").splitlines()]
        assert rows[0] == TSV_HEADERS
        row = dict(zip(rows[0], rows[1], strict=True))
        assert row["predicted_structure_smiles"] == GLY_ALA_SMILES
        assert row["molecular_weight"] == "146.15"
        assert row["logp"] == "-1.47" and row["tpsa"] == "92.4" and row["hbd"] == "3" and row["hba"] == "3"
        assert row["qed"] == "0.45" and row["lipinski_violations"] == "0"
        assert row["rotatable_bonds"] == "N/A"
        for column in OLD_TSV_HEADERS[10:-1]:
            assert row[column] == "N/A", column
        assert row["structure_completeness"] == "complete"
        assert row["structure_route"] == "N/A" and row["structure_source"] == "N/A"  # a report with no route
        assert row["wildcard_status"] == "no_wildcards" and row["structure_scope"] == "N/A"  # T454: the flag's own word; no scope is recorded, none is inferred
        assert rows[2][2:] == ["N/A"] * 20  # no SMILES → nothing, not assessed, no route, no scope, no gene scope

    def test_skip_admet_ai_never_invokes_the_binary(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "sample_skip"
        _write_chemical_structure(sample_dir, [{"bgc_id": "BGC_1", "consensus_class": "NRPS", "predicted_structure_smiles": GLY_ALA_SMILES}])
        with _admet_runs() as sp, patch.object(admet_mod, "shutil") as sh:
            report = BioactivityPropertiesPredictor(skip_admet_ai=True).process_sample(sample_dir)
        sp.run.assert_not_called()
        sh.which.assert_not_called()
        assert report.metadata["admet_ai"]["enabled"] is False
        assert "skipped" in report.metadata["admet_ai"]["reason"]
        assert report.metadata["admet_ai_profiles"] == 0
        assert report.metadata["not_computed"][: len(PHYSCHEM_FIELDS)] == list(PHYSCHEM_FIELDS)
        record = report.predictions[0]
        assert record.method.startswith("upstream:pikachu-chem@")
        _assert_only_molecular_weight_may_be_filled(record)
        assert not (sample_dir / "bioactivity_properties" / "admet_ai").exists()
        # The record that would have reached ADMET-AI says why it has no profile (T429), in the report's own words.
        assert record.metadata["admet_ai_error"] == report.metadata["admet_ai"]["reason"]

    def test_a_skipped_admet_ai_gives_a_reason_only_to_a_record_it_would_have_profiled(self) -> None:
        predictor = BioactivityPropertiesPredictor(skip_admet_ai=True)
        whole = predictor.predict_for_bgc("BGC_W", "NRPS", smiles=GLY_ALA_SMILES)
        assert whole.metadata["admet_ai_error"].startswith("skipped (--skip-admet-ai")
        none = predictor.predict_for_bgc("BGC_N", "Terpene")  # no structure: nothing to profile, nothing to explain
        assert "admet_ai_error" not in none.metadata
        # A run that did not skip it records no skip reason on a record it did not profile for another reason.
        assert "admet_ai_error" not in BioactivityPropertiesPredictor().predict_for_bgc("BGC_M", "NRPS", smiles=GLY_ALA_SMILES).metadata

    def test_no_smiles_means_no_admet_run(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "sample_nosmiles"
        _write_chemical_structure(sample_dir, [{"bgc_id": "BGC_1", "consensus_class": "Terpene", "predicted_structure_smiles": None}])
        with _admet_runs() as sp:
            report = BioactivityPropertiesPredictor().process_sample(sample_dir)
        sp.run.assert_not_called()
        assert report.metadata["admet_ai"] == {
            "enabled": True,
            "smiles_submitted": 0,
            "smiles_predicted": 0,
            "failures": {},
            "reason": "no predicted SMILES to submit",
        }

    def test_missing_admet_predict_is_a_loud_failure_not_an_empty_result(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "sample_missing"
        _write_chemical_structure(sample_dir, [{"bgc_id": "BGC_1", "consensus_class": "NRPS", "predicted_structure_smiles": GLY_ALA_SMILES}])
        with patch.object(admet_mod, "shutil") as sh:
            sh.which.return_value = None
            with pytest.raises(AdmetAiUnavailableError, match="admet_ai.yaml"):
                BioactivityPropertiesPredictor().process_sample(sample_dir)
        assert not (sample_dir / "bioactivity_properties" / "bioactivity_properties.json").exists()

    def test_process_sample_from_chemical_classification_classification(self, tmp_path: Path, fake_admet_predict) -> None:
        """Bioactivity & Properties can ingest the Chemical Classification classification report directly."""
        sample_dir = tmp_path / "sample_chemical_classification"
        classif_dir = sample_dir / "chemical_classification"
        classif_dir.mkdir(parents=True)
        chemical_classification_payload = {
            "sample_id": "sample_chemical_classification",
            "classifications": [
                {
                    "bgc_id": "BGC_CYCLIC_001",
                    "funsuite_rule_based_class": "NRP",
                    "method": "funsuite-heuristic:class-rule",
                    "predicted_structure_smiles": PHE_SMILES,
                    "metadata": {"consensus_class": "NRPS", "monomers": ["Phe"]},
                }
            ],
        }
        (classif_dir / "chemical_classification.json").write_text(json.dumps(chemical_classification_payload), encoding="utf-8")

        report = BioactivityPropertiesPredictor().process_sample(sample_dir)
        assert report.total_evaluated_bgcs == 1
        record = report.predictions[0]
        assert record.predicted_structure_smiles == PHE_SMILES
        assert 165.0 < record.molecular_weight < 165.4
        assert record.method == ADMET_METHOD
        assert record.tpsa == 63.32 and record.hbd == 2 and record.hba == 2
        assert record.metadata["consensus_class"] == "NRPS"
        assert record.metadata["monomer_count"] == 1
        _assert_not_computed_beyond(record, computed=ADMET_AI_FIELDS)

    def test_chemical_classification_mibig_class_is_never_the_consensus_class(self) -> None:
        """A MIBiG biosynthetic class (``PKS``, ``terpene``, ...) is not a BGC Mining consensus class (T106).

        Chemical Classification always writes ``metadata.consensus_class``; when a report lacks it, the chain
        ends at the FunSuite rule class and then ``Unknown``, never at ``mibig_chemical_class``.
        """
        report = {
            "classifications": [
                {"bgc_id": "BGC_A", "mibig_chemical_class": "PKS", "funsuite_rule_based_class": "NRP"},
                {"bgc_id": "BGC_B", "mibig_chemical_class": "terpene"},
                {"bgc_id": "BGC_C", "mibig_chemical_class": "terpene", "metadata": {"consensus_class": "Terpene"}},
            ]
        }
        records = bioactivity_properties._records_from_report(report, Path("chemical_classification.json"))
        assert [r["consensus_class"] for r in records] == ["NRP", "Unknown", "Terpene"]

    def test_process_sample_from_bgc_mining_consolidated(self, tmp_path: Path, fake_admet_predict) -> None:
        sample_dir = tmp_path / "sample_bgc_mining"
        consolidated_dir = sample_dir / "consolidated"
        consolidated_dir.mkdir(parents=True)
        payload = {
            "sample_id": "sample_bgc_mining",
            "bgcs": [
                {
                    "consolidated_id": "BGC_001",
                    "consensus_class": "NRPS",
                    "structure_prediction": {
                        "predicted_monomer_sequence": ["Phe"],
                        "predicted_structure_smiles": PHE_SMILES,
                    },
                },
                {"consolidated_id": "BGC_002", "consensus_class": "PKS"},
            ],
        }
        (consolidated_dir / "fungi_bgc_consolidated.json").write_text(json.dumps(payload), encoding="utf-8")

        report = BioactivityPropertiesPredictor().process_sample(sample_dir)
        assert [p.bgc_id for p in report.predictions] == ["BGC_001", "BGC_002"]
        assert 165.0 < report.predictions[0].molecular_weight < 165.4
        assert report.predictions[0].logp == -0.6
        assert report.predictions[1].molecular_weight is None and report.predictions[1].logp is None
        assert report.metadata["molecular_weights_computed"] == 1
        assert report.metadata["admet_ai_profiles"] == 1


class TestPredictionEntryPoint:
    def test_json_input_delegates_to_bioactivity_properties(self, tmp_path: Path, fake_admet_predict) -> None:
        sample_dir = tmp_path / "sample_json"
        chemical_structure_json = _write_chemical_structure(
            sample_dir,
            [{"bgc_id": "BGC_1", "consensus_class": "NRPS", "predicted_structure_smiles": GLY_ALA_SMILES}],
        )
        target = tmp_path / "out" / "predictions.tsv"
        assert predict_bioactivity(chemical_structure_json, output_path=target) == target
        assert target.is_file()
        assert "146.15" in target.read_text(encoding="utf-8")
        assert "\t92.4\t" in target.read_text(encoding="utf-8")
        assert len(fake_admet_predict) == 1

    def test_skip_admet_ai_passthrough(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "sample_json_skip"
        chemical_structure_json = _write_chemical_structure(sample_dir, [{"bgc_id": "BGC_1", "consensus_class": "NRPS", "predicted_structure_smiles": GLY_ALA_SMILES}])
        target = tmp_path / "out" / "predictions.tsv"
        with _admet_runs() as sp:
            predict_bioactivity(chemical_structure_json, output_path=target, skip_admet_ai=True)
        sp.run.assert_not_called()
        assert "\tN/A\tN/A\tN/A\tN/A\tN/A\tN/A\tN/A\t" in target.read_text(encoding="utf-8")

    def test_non_json_input_raises(self, tmp_path: Path) -> None:
        feature_file = tmp_path / "features.tsv"
        feature_file.write_text("cluster_id\tvalue\nx\t1\n", encoding="utf-8")
        with pytest.raises(ValueError, match="JSON report"):
            predict_bioactivity(feature_file, output_path=tmp_path / "out.tsv")
        assert not (tmp_path / "out.tsv").exists()

    def test_missing_input_raises(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            predict_bioactivity(tmp_path / "missing.json", output_path=tmp_path / "out.tsv")


class TestBioactivityPropertiesCliIntegration:
    """Test CLI parser and command dispatch for Bioactivity & Properties."""

    def test_cli_parser_bioactivity(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["bioactivity-properties", "results/sample"])
        assert args.command == "bioactivity-properties"
        assert args.sample_dir_or_input == "results/sample"
        assert args.skip_admet_ai is False
        args = parser.parse_args(["bioactivity-properties", "results/sample", "--skip-admet-ai"])
        assert args.skip_admet_ai is True

    def test_the_old_command_names_are_gone(self, capsys) -> None:
        """Decision 30 (T251): `bioactivity` and its aliases `predict`, `predict-bioactivity` and `step4` are removed,
        with no alias and no message of their own: argparse refuses each as an invalid choice and nothing runs."""
        parser = build_parser()
        for old in ("bioactivity", "predict", "predict-bioactivity", "step4"):
            with pytest.raises(SystemExit) as stop:
                parser.parse_args([old, "results/sample"])
            assert stop.value.code == 2
            assert f"invalid choice: '{old}'" in capsys.readouterr().err

    def test_cli_parser_admet_ai(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["admet-ai", "--smiles", GLY_ALA_SMILES, "-o", "out.json", "--workdir", "wd", "--num-workers", "0"])
        assert args.command == "admet-ai"
        assert args.smiles == GLY_ALA_SMILES and args.output == "out.json" and args.workdir == "wd" and args.num_workers == 0

    def test_cli_execution_end_to_end_with_admet_ai(self, tmp_path: Path, fake_admet_predict) -> None:
        sample_dir = tmp_path / "test_sample"
        _write_chemical_structure(
            sample_dir,
            [
                {
                    "bgc_id": "BGC_TEST",
                    "consensus_class": "NRPS",
                    "predicted_monomer_sequence": ["Phe"],
                    "predicted_structure_smiles": PHE_SMILES,
                }
            ],
        )

        # Pre-flight is host-dependent (pikachu-chem, admet_predict); it has its own tests.
        with patch("funsuite_bgc_np.cli.ensure_tool_ready") as ready:
            rc = main(["bioactivity-properties", str(sample_dir), "--log-dir", str(tmp_path / "logs")])
        assert rc == 0
        assert [c.args[0] for c in ready.call_args_list] == ["bioactivity_properties", "admet_ai"]
        assert (sample_dir / "bioactivity_properties" / "bioactivity_properties.json").is_file()
        assert (sample_dir / "bioactivity_properties" / "admet_ai" / "admet_ai_predictions.csv").is_file()
        tsv_path = sample_dir / "bioactivity_properties" / "bioactivity_predictions.tsv"
        rows = [line.split("\t") for line in tsv_path.read_text(encoding="utf-8").splitlines()]
        row = dict(zip(rows[0], rows[1], strict=True))
        assert row["predicted_structure_smiles"] == PHE_SMILES
        assert row["molecular_weight"] == "165.19"
        assert row["qed"] == "0.55" and row["tpsa"] == "63.3" and row["lipinski_violations"] == "0"
        assert row["rotatable_bonds"] == "N/A"
        assert row["antibacterial_score"] == "N/A"
        assert row["predicted_targets"] == "N/A"

    def test_cli_skip_admet_ai(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "test_sample_skip"
        _write_chemical_structure(sample_dir, [{"bgc_id": "BGC_TEST", "consensus_class": "NRPS", "predicted_structure_smiles": PHE_SMILES}])
        with patch("funsuite_bgc_np.cli.ensure_tool_ready") as ready, _admet_runs() as sp:
            rc = main(["bioactivity-properties", str(sample_dir), "--skip-admet-ai", "--log-dir", str(tmp_path / "logs")])
        assert rc == 0
        sp.run.assert_not_called()
        assert [c.args[0] for c in ready.call_args_list] == ["bioactivity_properties"]
        rows = [line.split("\t") for line in (sample_dir / "bioactivity_properties" / "bioactivity_predictions.tsv").read_text(encoding="utf-8").splitlines()]
        row = dict(zip(rows[0], rows[1], strict=True))
        assert row["molecular_weight"] == "165.19" and row["qed"] == "N/A" and row["logp"] == "N/A"

    def test_cli_missing_admet_predict_fails_loudly(self, tmp_path: Path, capsys) -> None:
        sample_dir = tmp_path / "test_sample_missing"
        _write_chemical_structure(sample_dir, [{"bgc_id": "BGC_TEST", "consensus_class": "NRPS", "predicted_structure_smiles": PHE_SMILES}])
        with patch("funsuite_bgc_np.cli.ensure_tool_ready"), patch.object(admet_mod, "shutil") as sh:
            sh.which.return_value = None
            rc = main(["bioactivity-properties", str(sample_dir), "--log-dir", str(tmp_path / "logs")])
        assert rc == 1
        assert "admet_ai.yaml" in capsys.readouterr().err
        assert not (sample_dir / "bioactivity_properties" / "bioactivity_properties.json").exists()

    def test_cli_admet_ai_standalone(self, tmp_path: Path, fake_admet_predict, capsys) -> None:
        out = tmp_path / "admet.json"
        with patch("funsuite_bgc_np.cli.ensure_tool_ready") as ready:
            rc = main(
                [
                    "admet-ai",
                    "--smiles",
                    GLY_ALA_SMILES,
                    "-o",
                    str(out),
                    "--workdir",
                    str(tmp_path / "wd"),
                    "--log-dir",
                    str(tmp_path / "logs"),
                ]
            )
        assert rc == 0
        ready.assert_called_once()
        assert ready.call_args.args[0] == "admet_ai"
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["tool"] == "admet-ai" and payload["method"] == ADMET_METHOD
        assert payload["results"][0]["physchem"]["QED"] == 0.4531041896404298
        assert (tmp_path / "wd" / "admet_ai_predictions.csv").is_file()
        assert "Lipinski 4/4" in capsys.readouterr().out

    def test_cli_admet_ai_all_failed_returns_1(self, tmp_path: Path, fake_admet_predict) -> None:
        with patch("funsuite_bgc_np.cli.ensure_tool_ready"):
            rc = main(["admet-ai", "--smiles", "not-a-smiles", "-o", str(tmp_path / "o.json"), "--log-dir", str(tmp_path / "logs")])
        assert rc == 1

    def test_cli_rejects_feature_files(self, tmp_path: Path) -> None:
        """The former placeholder 'feature file' branch is gone: the CLI refuses non-JSON inputs."""
        feature_file = tmp_path / "features.tsv"
        feature_file.write_text("cluster_id\tvalue\n", encoding="utf-8")
        with patch("funsuite_bgc_np.cli.ensure_tool_ready"), pytest.raises(SystemExit) as excinfo:
            main(["bioactivity-properties", str(feature_file), "--log-dir", str(tmp_path / "logs")])
        assert excinfo.value.code == 2
        assert not (tmp_path / "results").exists()


# ------------------------------------------------------------------ partial structures (T113)

FRAGMENT_SMILES = "OC(=O)C[*]"  # RAIChU's SMILES for a BGC whose module no predictor called


def _flag(smiles: str = FRAGMENT_SMILES, toolkit: str = "pikachu") -> dict:
    from funsuite_bgc_np.structure_completeness import assess_structure

    flag = assess_structure(smiles, toolkit=toolkit, unassigned_modules=[1])
    assert flag is not None
    return flag.model_dump()


def _write_chemical_classification(sample_dir: Path, records: list[dict]) -> Path:
    directory = sample_dir / "chemical_classification"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "chemical_classification.json"
    path.write_text(json.dumps({"sample_id": sample_dir.name, "classifications": records}), encoding="utf-8")
    return path


class _RecordingDeepPK(bioactivity_properties.DeepPKClient):
    """A Deep-PK client that records what it is asked and never reaches a network."""

    def __init__(self, tmp_path: Path) -> None:
        def no_network(*_a, **_k):
            raise AssertionError("Deep-PK was contacted")

        super().__init__(bioactivity_properties.DeepPKConfig(cache_dir=tmp_path / "dp"), transport=no_network, sleep=lambda _s: None)
        self.asked: list[list[str]] = []

    def predict_many(self, smiles_iterable, **_options):
        self.asked.append(list(smiles_iterable))
        return {}, []


class TestPartialStructuresInBioactivityProperties:
    """Decision 19: a fragment with a wildcard atom gets no value and is sent to no tool."""

    def _chemical_classification_sample(self, tmp_path: Path) -> Path:
        sample_dir = tmp_path / "sample_partial"
        _write_chemical_classification(
            sample_dir,
            [
                {"bgc_id": "BGC_WHOLE", "predicted_structure_smiles": GLY_ALA_SMILES, "metadata": {"consensus_class": "NRPS"}},
                {
                    "bgc_id": "BGC_FLAGGED",
                    "predicted_structure_smiles": FRAGMENT_SMILES,
                    "structure_completeness": _flag(),
                    "metadata": {"consensus_class": "T1PKS"},
                },
                # a Chemical Classification report older than T113: a wildcard SMILES and no flag at all
                {"bgc_id": "BGC_OLD", "predicted_structure_smiles": "[*]C(=O)O[*]", "metadata": {"consensus_class": "T1PKS"}},
            ],
        )
        return sample_dir

    def test_nothing_is_computed_or_sent_for_a_fragment(self, tmp_path: Path, fake_admet_predict) -> None:
        sample_dir = self._chemical_classification_sample(tmp_path)
        deeppk = _RecordingDeepPK(tmp_path)
        report = BioactivityPropertiesPredictor(deeppk=True, deeppk_client=deeppk).process_sample(sample_dir)

        # ADMET-AI and Deep-PK are asked about the whole structure only
        assert len(fake_admet_predict) == 1
        assert (sample_dir / "bioactivity_properties" / "admet_ai" / "admet_ai_input.csv").read_text(encoding="utf-8").splitlines() == [
            "smiles",
            GLY_ALA_SMILES,
        ]
        assert deeppk.asked == [[GLY_ALA_SMILES]] and deeppk.requests_sent == 0

        whole, flagged, old = report.predictions
        assert whole.qed == 0.4531041896404298 and whole.molecular_weight == 146.15 and "withheld" not in whole.metadata
        assert whole.structure_completeness is not None and whole.structure_completeness.status == "complete"
        for record in (flagged, old):
            assert record.predicted_structure_smiles  # the fragment stays visible
            assert record.molecular_weight is None and record.deeppk is None
            _assert_only_molecular_weight_may_be_filled(record)  # every ADMET-AI field null, not_computed
            assert record.method == METHOD_NOT_COMPUTED and record.metadata["chemoinformatics_engine"] is None
            reason = record.structure_completeness.reason  # type: ignore[union-attr]
            assert reason and reason.startswith("incomplete structure")
            assert record.metadata["withheld"] == {"molecular_weight": reason, "admet_ai": reason, "deeppk": reason}
            assert "molecular_weight_error" not in record.metadata and "admet_ai_error" not in record.metadata
            assert record.metadata["deeppk_requested"] is True and "deeppk_error" not in record.metadata
        # Chemical Structure's flag is copied as written; the older report's record is checked here, with RDKit
        assert flagged.structure_completeness.toolkit.startswith("pikachu-chem@")  # type: ignore[union-attr]
        assert old.structure_completeness.toolkit.startswith("rdkit@")  # type: ignore[union-attr]

    def test_the_report_counts_them_and_records_no_failure(self, tmp_path: Path, fake_admet_predict) -> None:
        sample_dir = self._chemical_classification_sample(tmp_path)
        report = BioactivityPropertiesPredictor(deeppk=True, deeppk_client=_RecordingDeepPK(tmp_path)).process_sample(sample_dir)
        meta = report.metadata
        assert meta["structures_partial"] == 2
        assert meta["molecular_weights_withheld"] == meta["admet_ai_withheld"] == meta["deeppk_withheld"] == 2
        assert meta["raichu_structures_profiled"] == 1 and meta["molecular_weights_computed"] == 1
        assert meta["admet_ai"]["smiles_submitted"] == 1 and meta["admet_ai"]["failures"] == {}
        assert meta["deeppk"]["smiles_submitted"] == 1 and meta["deeppk"]["failures"] == []

        written = json.loads((sample_dir / "bioactivity_properties" / "bioactivity_properties.json").read_text(encoding="utf-8"))
        flagged = next(p for p in written["predictions"] if p["bgc_id"] == "BGC_FLAGGED")
        assert flagged["structure_completeness"]["status"] == "partial"
        assert flagged["metadata"]["withheld"]["molecular_weight"].startswith("incomplete structure")
        rows = [line.split("\t") for line in (sample_dir / "bioactivity_properties" / "bioactivity_predictions.tsv").read_text(encoding="utf-8").splitlines()]
        table = {row[0]: dict(zip(rows[0], row, strict=True)) for row in rows[1:]}
        assert table["BGC_FLAGGED"]["predicted_structure_smiles"] == FRAGMENT_SMILES  # visible
        assert table["BGC_FLAGGED"]["structure_completeness"] == "partial"
        assert table["BGC_FLAGGED"]["molecular_weight"] == table["BGC_FLAGGED"]["qed"] == "N/A"
        assert table["BGC_WHOLE"]["structure_completeness"] == "complete"

    def test_only_the_values_the_run_would_have_computed_are_named_as_withheld(self, tmp_path: Path) -> None:
        sample_dir = self._chemical_classification_sample(tmp_path)
        with _admet_runs() as sp:
            report = BioactivityPropertiesPredictor(skip_admet_ai=True).process_sample(sample_dir)
        sp.run.assert_not_called()
        record = next(p for p in report.predictions if p.bgc_id == "BGC_FLAGGED")
        assert list(record.metadata["withheld"]) == ["molecular_weight"]  # ADMET-AI skipped, Deep-PK not requested
        assert report.metadata["admet_ai_withheld"] == 0 and report.metadata["deeppk_withheld"] == 0

    def test_a_sample_of_only_fragments_runs_no_tool_and_says_why(self, tmp_path: Path, fake_admet_predict) -> None:
        sample_dir = tmp_path / "sample_only_partial"
        _write_chemical_structure(sample_dir, [{"bgc_id": "BGC_P", "consensus_class": "T1PKS", "predicted_structure_smiles": FRAGMENT_SMILES}])
        deeppk = _RecordingDeepPK(tmp_path)
        report = BioactivityPropertiesPredictor(deeppk=True, deeppk_client=deeppk).process_sample(sample_dir)
        assert fake_admet_predict == [] and deeppk.asked == []  # admet_predict never invoked, nothing sent
        assert report.metadata["admet_ai"]["reason"] == "no predicted SMILES to submit (1 partial structure(s) withheld)"
        assert report.metadata["deeppk"]["reason"] == "no predicted SMILES to submit (1 partial structure(s) withheld)"
        assert report.metadata["admet_ai"]["failures"] == {} and report.metadata["structures_partial"] == 1

    def test_predict_for_bgc_checks_the_smiles_itself(self) -> None:
        """No entry point computes a mass for a fragment, flag or no flag."""
        record = BioactivityPropertiesPredictor().predict_for_bgc("BGC_P", "T1PKS", smiles=FRAGMENT_SMILES)
        assert record.molecular_weight is None and record.structure_completeness is not None
        assert record.structure_completeness.status == "partial"
        assert set(record.metadata["withheld"]) == {"molecular_weight", "admet_ai"}
        with pytest.raises(ValueError, match="partial structure"):
            BioactivityPropertiesPredictor().predict_for_bgc(
                "BGC_P", "T1PKS", smiles=FRAGMENT_SMILES, admet=_gly_ala_prediction()
            )

    def test_an_older_chemical_structure_report_is_not_scored_retroactively(self, tmp_path: Path, fake_admet_predict) -> None:
        """T113: a wildcard SMILES in a report with no flag is withheld too, and nothing in the
        input file changes."""
        sample_dir = tmp_path / "sample_old"
        path = _write_chemical_structure(
            sample_dir,
            [
                {"bgc_id": "BGC_1", "consensus_class": "NRPS", "predicted_structure_smiles": GLY_ALA_SMILES},
                {"bgc_id": "BGC_2", "consensus_class": "T1PKS", "predicted_structure_smiles": FRAGMENT_SMILES, "bgc_map_match_score": 0.0196},
            ],
        )
        before = path.read_text(encoding="utf-8")
        report = BioactivityPropertiesPredictor().process_sample(sample_dir)
        assert path.read_text(encoding="utf-8") == before
        fragment = report.predictions[1]
        assert fragment.molecular_weight is None and fragment.qed is None
        assert fragment.structure_completeness is not None and fragment.structure_completeness.status == "partial"
        assert (sample_dir / "bioactivity_properties" / "admet_ai" / "admet_ai_input.csv").read_text(encoding="utf-8").splitlines() == [
            "smiles",
            GLY_ALA_SMILES,
        ]


class TestBioactivityPropertiesLogsEachLineOnce:
    """T119 (35): the Bioactivity & Properties logger writes a record once to the terminal and once to the run's log
    file, whatever the root logger holds (PIKAChU installs a handler there) and however many times
    `process_sample` ran in the process (each call used to add another file handler)."""

    def test_the_file_and_the_terminal_get_each_record_once(self, tmp_path: Path) -> None:
        start = "Executing Bioactivity & Properties"
        sample_dir = tmp_path / "sample"
        _write_chemical_structure(
            sample_dir, [{"bgc_id": "BGC_1", "consensus_class": "NRPS", "predicted_structure_smiles": GLY_ALA_SMILES}]
        )
        first, second = tmp_path / "logs" / "first.log", tmp_path / "logs" / "second.log"
        root_output = io.StringIO()
        root_handler = logging.StreamHandler(root_output)
        logging.getLogger().addHandler(root_handler)
        log = logging.getLogger("funsuite.bioactivity_properties")
        terminals: list[io.StringIO] = []
        try:
            for log_file in (first, first, second):
                bioactivity_properties.setup_logger(log_file)
                (terminal,) = [h for h in log.handlers if type(h) is logging.StreamHandler]
                terminal.setStream(buffer := io.StringIO())
                terminals.append(buffer)
                BioactivityPropertiesPredictor(skip_admet_ai=True).process_sample(sample_dir, log_file=log_file)
        finally:
            logging.getLogger().removeHandler(root_handler)
            bioactivity_properties.setup_logger(None)
        assert log.propagate is False and root_output.getvalue() == ""
        for buffer in terminals:
            lines = [line for line in buffer.getvalue().splitlines() if start in line]
            assert len(lines) == 1 and "[INFO] [Bioactivity & Properties]" in lines[0]
        assert first.read_text(encoding="utf-8").count(start) == 2
        assert second.read_text(encoding="utf-8").count(start) == 1


# ------------------------------------------------------------------ input reports (T136)


def _write_report(path: Path, payload) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(payload if isinstance(payload, str) else json.dumps(payload), encoding="utf-8")
    return path


def _bioactivity_offline(target: Path, tmp_path: Path, *extra: str, logs: str = "logs") -> int:
    """`funsuite bioactivity-properties --skip-admet-ai` with the pre-flight (host assets) patched out.

    ``logs`` names the run-log directory under ``tmp_path`` (two runs of one second in one process
    need two: the run directory is named after the second and the process).
    """
    with patch("funsuite_bgc_np.cli.ensure_tool_ready"):
        return main(["bioactivity-properties", str(target), "--skip-admet-ai", "--log-dir", str(tmp_path / logs), *extra])


def _bioactivity_properties_warnings(tmp_path: Path) -> list[str]:
    """The Bioactivity & Properties WARNING records of the tool logs of every run under ``tmp_path``."""
    return [
        line
        for log_file in sorted(tmp_path.rglob("*.log"))
        for line in log_file.read_text(encoding="utf-8").splitlines()
        if "[WARNING] [Bioactivity & Properties]" in line
    ]


class TestBioactivityPropertiesInputReports:
    """T136: a sample with no report, an unreadable file and JSON of another shape are a clean usage
    error (exit 2, no traceback); a report read while the previous step's is missing is warned about;
    a report of no BGC says so and still exits 0."""

    def test_a_sample_with_no_report_is_a_usage_error_naming_the_files_and_the_command(
        self, tmp_path: Path, capsys
    ) -> None:
        sample = tmp_path / "empty"
        sample.mkdir()
        with pytest.raises(SystemExit) as exit_info:
            _bioactivity_offline(sample, tmp_path)
        assert exit_info.value.code == 2
        err = capsys.readouterr().err
        for fragment in (
            str(sample.resolve()),
            "chemical_classification/chemical_classification.json",
            "chemical_structure/chemical_structure.json",
            "consolidated/fungi_bgc_consolidated.json",
            f"funsuite chemical-classification {sample.resolve()}",
        ):
            assert fragment in err
        assert "Traceback" not in err
        assert not (tmp_path / "logs").exists() and not (sample / "bioactivity_properties").exists()

    @pytest.mark.parametrize(
        ("content", "message"),
        [
            ('{"classifications": [', "as a JSON report"),
            ("[]", "expected a JSON object"),
            ({"sample_id": "x", "total": 3}, "its keys are: sample_id, total"),
            ({"classifications": ["BGC_1"]}, "must be a JSON object"),
        ],
    )
    def test_an_unreadable_or_foreign_report_is_a_usage_error_for_a_directory_and_a_file(
        self, tmp_path: Path, capsys, content, message: str
    ) -> None:
        report = _write_report(tmp_path / "sample" / "chemical_classification" / "chemical_classification.json", content)
        for target in (tmp_path / "sample", report):
            with pytest.raises(SystemExit) as exit_info:
                _bioactivity_offline(target, tmp_path)
            assert exit_info.value.code == 2
            err = capsys.readouterr().err
            assert str(report.resolve()) in err and message in err
            assert "Traceback" not in err
        assert not (tmp_path / "sample" / "bioactivity_properties").exists() and not (tmp_path / "logs").exists()

    def test_a_bgc_mining_report_is_read_with_one_warning_naming_what_is_missing(self, tmp_path: Path, capsys) -> None:
        sample = tmp_path / "only_bgc_mining"
        bgc_mining = _write_report(
            sample / "consolidated" / "fungi_bgc_consolidated.json",
            {"bgcs": [{"consolidated_id": "B1", "consensus_class": "NRPS"}, {"consolidated_id": "B2"}]},
        )
        assert _bioactivity_offline(sample, tmp_path) == 0
        (warning,) = _bioactivity_properties_warnings(tmp_path)
        assert "a BGC Mining report" in warning and str(bgc_mining.resolve()) in warning
        assert str((sample / "chemical_classification" / "chemical_classification.json").resolve()) in warning
        assert f"funsuite chemical-structure {sample.resolve()}`, then `funsuite chemical-classification {sample.resolve()}" in warning
        assert "0 of 2 BGC(s) carry a predicted structure" in warning and "molecular weight" in warning
        out = capsys.readouterr().out
        assert "Bioactivity & Properties complete: 2 BGC(s) processed" in out
        assert "0 of 2 BGC(s) have a predicted structure: PIKAChU had nothing to profile" in out
        report = json.loads((sample / "bioactivity_properties" / "bioactivity_properties.json").read_text(encoding="utf-8"))
        assert report["metadata"]["source_file"] == str(bgc_mining.resolve())

    def test_a_chemical_structure_report_without_a_chemical_classification_report_is_warned_about_and_loses_nothing(
        self, tmp_path: Path
    ) -> None:
        sample = tmp_path / "no_chemical_classification"
        chemical_structure = _write_chemical_structure(sample, [{"bgc_id": "BGC_TEST", "consensus_class": "NRPS", "predicted_structure_smiles": PHE_SMILES}])
        assert _bioactivity_offline(sample, tmp_path) == 0
        (warning,) = _bioactivity_properties_warnings(tmp_path)
        assert "a Chemical Structure report" in warning and str(chemical_structure.resolve()) in warning
        assert f"run `funsuite chemical-classification {sample.resolve()}`" in warning and "values do not change" in warning
        report = json.loads((sample / "bioactivity_properties" / "bioactivity_properties.json").read_text(encoding="utf-8"))
        assert report["predictions"][0]["molecular_weight"] == 165.19

    def test_the_snakemake_call_with_the_chemical_structure_report_and_a_chemical_classification_report_beside_it_is_silent(
        self, tmp_path: Path, capsys
    ) -> None:
        sample = tmp_path / "rule"
        chemical_structure = _write_chemical_structure(sample, [{"bgc_id": "BGC_TEST", "consensus_class": "NRPS", "predicted_structure_smiles": PHE_SMILES}])
        _write_chemical_classification(sample, [{"bgc_id": "BGC_TEST", "predicted_structure_smiles": PHE_SMILES}])
        # `funsuite bioactivity-properties results/<sample>/chemical_structure/chemical_structure.json --output ...`
        (tmp_path / "out").mkdir()
        assert _bioactivity_offline(chemical_structure, tmp_path, "--output", str(tmp_path / "out" / "b.json")) == 0
        assert _bioactivity_offline(sample, tmp_path, logs="logs_dir") == 0
        assert _bioactivity_properties_warnings(tmp_path) == []
        assert "0 of" not in capsys.readouterr().out

    def test_a_report_of_no_bgc_says_so_and_exits_0(self, tmp_path: Path, capsys) -> None:
        sample = tmp_path / "zero"
        chemical_classification = _write_chemical_classification(sample, [])
        assert _bioactivity_offline(sample, tmp_path) == 0
        out = capsys.readouterr().out
        assert f"0 BGCs in {chemical_classification.resolve()}: nothing to profile" in out and "exit status 0" in out
        assert "Bioactivity & Properties complete" not in out
        report = json.loads((sample / "bioactivity_properties" / "bioactivity_properties.json").read_text(encoding="utf-8"))
        assert report["total_evaluated_bgcs"] == 0 and report["predictions"] == []
        assert _bioactivity_properties_warnings(tmp_path) == []

    def test_records_without_a_structure_say_what_had_nothing_to_profile(self, tmp_path: Path, capsys) -> None:
        sample = tmp_path / "no_smiles"
        _write_chemical_classification(sample, [{"bgc_id": "B1"}, {"bgc_id": "B2"}])
        with patch("funsuite_bgc_np.cli.ensure_tool_ready"):
            rc = main(["bioactivity-properties", str(sample), "--log-dir", str(tmp_path / "logs")])
        assert rc == 0
        out = capsys.readouterr().out
        assert "Bioactivity & Properties complete: 2 BGC(s) processed" in out
        assert "0 of 2 BGC(s) have a predicted structure: ADMET-AI and PIKAChU had nothing to profile" in out

    def test_the_report_is_picked_in_the_documented_order(self, tmp_path: Path) -> None:
        sample = tmp_path / "order"
        bgc_mining = _write_report(sample / "consolidated" / "fungi_bgc_consolidated.json", {"bgcs": []})
        assert read_bioactivity_properties_input(sample).source_json == bgc_mining.resolve()
        with_structures = _write_report(sample / "chemical_structure" / "fungi_bgc_consolidated_with_structures.json", {"bgcs": []})
        assert read_bioactivity_properties_input(sample).source_json == with_structures.resolve()
        chemical_structure = _write_report(sample / "chemical_structure" / "chemical_structure.json", {"predictions": []})
        assert read_bioactivity_properties_input(sample).source_json == chemical_structure.resolve()
        chemical_classification = _write_chemical_classification(sample, [])
        chosen = read_bioactivity_properties_input(sample)
        assert chosen.source_json == chemical_classification.resolve() and chosen.sample_dir == sample.resolve()
        assert chosen.kind == "classifications"

    def test_a_missing_report_raises_a_value_error_before_anything_is_written(self, tmp_path: Path) -> None:
        sample = tmp_path / "nothing"
        sample.mkdir()
        with pytest.raises(ReportInputError, match="funsuite chemical-classification") as raised:
            BioactivityPropertiesPredictor(skip_admet_ai=True).process_sample(sample)
        assert isinstance(raised.value, ValueError)
        assert list(sample.iterdir()) == []


# ------------------------------------------------- the Chemical Structure structure route in Bioactivity & Properties (T230)

ROUTES_OF_CHEMICAL_STRUCTURE = ("A_ASSEMBLE", "A_PARTIAL", "B_HOMOLOGY", "B_CLASS", "REVIEW", "SKIP")
ROUTE_NOTHING = "route {}: no structure is predicted for this route"


def _route_reasons(route: str) -> list[dict]:
    return [
        {"code": "tailoring_not_modelled", "gate": None, "core": None, "message": f"tailoring is not modelled ({route})"},
        {"code": "class_route", "gate": None, "core": "g1", "message": f"antiSMASH X -> CLASS: {route}"},
    ]


def _routed(bgc_id: str, route: str | None, smiles: str | None = None, consensus: str = "NRPS", **extra) -> dict:
    """A record of a Chemical Structure report written since T233; ``route=None``: one written before the route existed."""
    record: dict = {"bgc_id": bgc_id, "consensus_class": consensus, "predicted_structure_smiles": smiles}
    if route is not None:
        record.update(
            structure_route=route,
            structure_source="assembled" if smiles else "none",
            route_reasons=_route_reasons(route),
            mixed_locus=False,
        )
    record.update(extra)
    return record


def _mixed_locus_record() -> dict:
    """A Chemical Structure record as the author's demo BGC_007 has it: two NRPS cores (A_ASSEMBLE) listed before a terpene synthase, so the
    locus is B_CLASS and the first entries of ``route_reasons`` are the NRPS facts and the NRPS class line (T240)."""
    nrps = [
        {"code": "integrity_not_assessed", "gate": "G2", "core": None, "message": "catalytic integrity of the NRPS domains is not assessed"},
        {"code": "class_route", "gate": None, "core": "N1", "message": "antiSMASH NRPS -> NRPS_MODULAR: A_ASSEMBLE"},
    ]
    terpene = [{"code": "class_route", "gate": None, "core": "T1", "message": "antiSMASH terpene -> TERPENE_SYNTHASE: B_CLASS"}]
    cores = [
        {"locus_tag": "N1", "structure_route": "A_ASSEMBLE", "route_reasons": nrps},
        {"locus_tag": "T1", "structure_route": "B_CLASS", "route_reasons": terpene},
    ]
    return _routed("BGC_MIXED", "B_CLASS", consensus="Terpene", route_reasons=[*nrps, *terpene], cores=cores, mixed_locus=True)


def _six_routes() -> list[dict]:
    return [
        _routed("BGC_A_ASSEMBLE", "A_ASSEMBLE", GLY_ALA_SMILES),
        *(_routed(f"BGC_{route}", route, consensus="T1PKS") for route in ROUTES_OF_CHEMICAL_STRUCTURE[1:]),
    ]


def _tsv_table(sample_dir: Path) -> tuple[list[str], dict[str, dict[str, str]]]:
    rows = [line.split("\t") for line in (sample_dir / "bioactivity_properties" / "bioactivity_predictions.tsv").read_text(encoding="utf-8").splitlines()]
    return rows[0], {row[0]: dict(zip(rows[0], row, strict=True)) for row in rows[1:]}


class TestStructureRouteInBioactivityProperties:
    """T230, decisions D1 and D14: the record carries the Chemical Structure route and says why a compound-level value is absent."""

    def test_each_record_carries_the_route_and_a_route_without_a_structure_says_why(self, tmp_path: Path, fake_admet_predict) -> None:
        sample_dir = tmp_path / "sample_routed"
        _write_chemical_structure(sample_dir, _six_routes())
        deeppk = _RecordingDeepPK(tmp_path)
        report = BioactivityPropertiesPredictor(deeppk=True, deeppk_client=deeppk).process_sample(sample_dir)

        # the one whole structure is the only thing ADMET-AI and Deep-PK are asked
        assert len(fake_admet_predict) == 1 and deeppk.asked == [[GLY_ALA_SMILES]]
        by_id = {p.bgc_id: p for p in report.predictions}
        assembled = by_id["BGC_A_ASSEMBLE"]
        assert assembled.molecular_weight == 146.15 and assembled.qed == 0.4531041896404298
        assert "withheld" not in assembled.metadata
        for route in ROUTES_OF_CHEMICAL_STRUCTURE[1:]:
            record = by_id[f"BGC_{route}"]
            assert record.predicted_structure_smiles is None
            assert record.molecular_weight is None and record.qed is None and record.deeppk is None
            _assert_only_molecular_weight_may_be_filled(record)
            reason = ROUTE_NOTHING.format(route)
            assert record.metadata["withheld"] == {"molecular_weight": reason, "admet_ai": reason, "deeppk": reason}
            assert "molecular_weight_error" not in record.metadata and "admet_ai_error" not in record.metadata
        for route in ROUTES_OF_CHEMICAL_STRUCTURE:
            record = by_id[f"BGC_{route}"]
            assert record.structure_route == route
            assert record.structure_source == ("assembled" if route == "A_ASSEMBLE" else "none")
            assert record.structure_route_reason is not None
            assert record.structure_route_reason.model_dump() == _route_reasons(route)[1]  # the class line, not the fact before it (T240)
        meta = report.metadata
        assert meta["route_counts"] == dict.fromkeys(ROUTES_OF_CHEMICAL_STRUCTURE, 1)
        assert meta["route_withheld"] == {"molecular_weight": 5, "admet_ai": 5, "deeppk": 5}
        # the older counters keep their meaning (a wildcard atom): the CLI and the web runner print them as such
        assert meta["structures_partial"] == 0
        assert meta["molecular_weights_withheld"] == meta["admet_ai_withheld"] == meta["deeppk_withheld"] == 0
        assert meta["raichu_structures_profiled"] == 1 and meta["molecular_weights_computed"] == 1

    def test_a_mixed_locus_carries_the_class_line_of_its_route_not_the_first_core_s(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "sample_mixed"
        _write_chemical_structure(sample_dir, [_mixed_locus_record()])
        with _admet_runs():
            report = BioactivityPropertiesPredictor(skip_admet_ai=True).process_sample(sample_dir)
        (record,) = report.predictions
        assert record.structure_route == "B_CLASS"
        assert record.structure_route_reason is not None
        assert (record.structure_route_reason.code, record.structure_route_reason.core) == ("class_route", "T1")

    def test_only_the_values_the_run_would_have_computed_are_named(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "sample_routed"
        _write_chemical_structure(sample_dir, [_routed("BGC_SKIP", "SKIP")])
        with _admet_runs() as sp:
            report = BioactivityPropertiesPredictor(skip_admet_ai=True).process_sample(sample_dir)
        sp.run.assert_not_called()
        (record,) = report.predictions
        assert record.metadata["withheld"] == {"molecular_weight": ROUTE_NOTHING.format("SKIP")}  # ADMET-AI skipped, Deep-PK not requested
        assert report.metadata["route_withheld"] == {"molecular_weight": 1, "admet_ai": 0, "deeppk": 0}

    def test_the_tsv_appends_the_route_and_the_source_after_the_columns_of_earlier_versions(self, tmp_path: Path, fake_admet_predict) -> None:
        sample_dir = tmp_path / "sample_routed"
        _write_chemical_structure(sample_dir, _six_routes())
        BioactivityPropertiesPredictor().process_sample(sample_dir)
        header, table = _tsv_table(sample_dir)
        assert header == TSV_HEADERS == [*OLD_TSV_HEADERS, "structure_route", "structure_source", "wildcard_status", "structure_scope", "structure_gene_scope"]
        assert {bgc: (r["structure_route"], r["structure_source"]) for bgc, r in table.items()} == {
            "BGC_A_ASSEMBLE": ("A_ASSEMBLE", "assembled"),
            **{f"BGC_{route}": (route, "none") for route in ROUTES_OF_CHEMICAL_STRUCTURE[1:]},
        }
        assert table["BGC_B_CLASS"]["molecular_weight"] == table["BGC_B_CLASS"]["qed"] == "N/A"
        assert table["BGC_A_ASSEMBLE"]["molecular_weight"] == "146.15"

    def test_an_older_chemical_structure_report_gives_null_and_nothing_withheld(self, tmp_path: Path, fake_admet_predict) -> None:
        sample_dir = tmp_path / "sample_old"
        _write_chemical_structure(sample_dir, [_routed("BGC_WHOLE", None, GLY_ALA_SMILES), _routed("BGC_NONE", None, None, consensus="T1PKS")])
        report = BioactivityPropertiesPredictor().process_sample(sample_dir)
        for record in report.predictions:
            assert record.structure_route is None and record.structure_source is None and record.structure_route_reason is None
            assert "withheld" not in record.metadata  # no route, no invented reason
        assert report.predictions[0].molecular_weight == 146.15
        assert report.metadata["route_counts"] == {"not_recorded": 2}
        assert report.metadata["route_withheld"] == {"molecular_weight": 0, "admet_ai": 0, "deeppk": 0}
        _, table = _tsv_table(sample_dir)
        assert {(r["structure_route"], r["structure_source"]) for r in table.values()} == {("N/A", "N/A")}
        saved = json.loads((sample_dir / "bioactivity_properties" / "bioactivity_properties.json").read_text(encoding="utf-8"))
        assert saved["predictions"][1]["structure_route"] is None

    def test_the_route_adds_and_removes_nothing_that_is_scored(self, tmp_path: Path, fake_admet_predict) -> None:
        records = [
            _routed("BGC_ODD", "B_CLASS", GLY_ALA_SMILES),  # inconsistent report: a SMILES on a route without one
            _routed("BGC_FAILED", "A_ASSEMBLE", None),
            _routed("BGC_FRAGMENT", "A_ASSEMBLE", FRAGMENT_SMILES, structure_completeness=_flag()),
        ]
        sample_dir = tmp_path / "sample_odd"
        _write_chemical_structure(sample_dir, records)
        report = BioactivityPropertiesPredictor().process_sample(sample_dir)
        odd, failed, fragment = report.predictions
        assert odd.molecular_weight == 146.15 and odd.qed == 0.4531041896404298 and "withheld" not in odd.metadata
        assert "withheld" not in failed.metadata  # route A_ASSEMBLE does not explain a missing SMILES
        # a partial structure keeps its own reason (T113), and is counted by the older counters only
        assert fragment.metadata["withheld"]["molecular_weight"].startswith("incomplete structure")
        assert report.metadata["molecular_weights_withheld"] == 1 and report.metadata["structures_partial"] == 1
        assert report.metadata["route_withheld"] == {"molecular_weight": 0, "admet_ai": 0, "deeppk": 0}
        assert len(fake_admet_predict) == 1
        assert (sample_dir / "bioactivity_properties" / "admet_ai" / "admet_ai_input.csv").read_text(encoding="utf-8").splitlines() == [
            "smiles",
            GLY_ALA_SMILES,
        ]

    def test_hint_smiles_and_alternatives_are_never_offered_to_a_tool(self, tmp_path: Path, fake_admet_predict) -> None:
        records = [
            _routed(
                "BGC_ALT", "A_ASSEMBLE", GLY_ALA_SMILES,
                structure_alternatives=[{"rank": 2, "smiles": PHE_SMILES}],
                hint_smiles=[{"smiles": PHE_SMILES, "region": "region001"}],
            ),
            _routed("BGC_HINT", "B_HOMOLOGY", None, hint_smiles=[{"smiles": PHE_SMILES, "region": "region002"}]),
        ]  # fmt: skip
        sample_dir = tmp_path / "sample_alt"
        _write_chemical_structure(sample_dir, records)
        deeppk = _RecordingDeepPK(tmp_path)
        BioactivityPropertiesPredictor(deeppk=True, deeppk_client=deeppk).process_sample(sample_dir)
        assert deeppk.asked == [[GLY_ALA_SMILES]]
        assert (sample_dir / "bioactivity_properties" / "admet_ai" / "admet_ai_input.csv").read_text(encoding="utf-8").splitlines() == [
            "smiles",
            GLY_ALA_SMILES,
        ]

    def test_a_chemical_classification_report_hands_its_record_s_route_on_unchanged(self, tmp_path: Path) -> None:
        reason = _route_reasons("B_CLASS")[1]
        sample_dir = tmp_path / "sample_chemical_classification"
        _write_chemical_classification(
            sample_dir,
            [
                {
                    "bgc_id": "BGC_C", "predicted_structure_smiles": None, "metadata": {"consensus_class": "Terpene"},
                    "structure_route": "B_CLASS", "structure_source": "none", "structure_route_reason": reason,
                },
                {"bgc_id": "BGC_OLD", "predicted_structure_smiles": None, "metadata": {"consensus_class": "T1PKS"}},
            ],
        )  # fmt: skip
        with _admet_runs():
            report = BioactivityPropertiesPredictor(skip_admet_ai=True).process_sample(sample_dir)
        carried, old = report.predictions
        assert (carried.structure_route, carried.structure_source) == ("B_CLASS", "none")
        assert carried.structure_route_reason is not None and carried.structure_route_reason.model_dump() == {**reason}
        assert carried.metadata["withheld"] == {"molecular_weight": ROUTE_NOTHING.format("B_CLASS")}
        assert old.structure_route is None and "withheld" not in old.metadata
        assert report.metadata["route_counts"] == {"B_CLASS": 1, "not_recorded": 1}

    def test_a_bgc_mining_report_with_structures_carries_the_route_of_its_structure_prediction(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "sample_bgc_mining"
        (sample_dir / "consolidated").mkdir(parents=True)
        bgc = {
            "consolidated_id": "BGC_001", "consensus_class": "Terpene",
            "structure_prediction": {
                "predicted_structure_smiles": None, "structure_route": "SKIP", "structure_source": "none",
                "route_reasons": [{"code": "no_core_enzyme", "message": "no routing tool named a core enzyme"}],
            },
        }  # fmt: skip
        (sample_dir / "consolidated" / "fungi_bgc_consolidated.json").write_text(json.dumps({"sample_id": "s", "bgcs": [bgc]}), encoding="utf-8")
        with _admet_runs():
            report = BioactivityPropertiesPredictor(skip_admet_ai=True).process_sample(sample_dir)
        (record,) = report.predictions
        assert (record.structure_route, record.structure_source) == ("SKIP", "none")
        assert record.structure_route_reason is not None and record.structure_route_reason.code == "no_core_enzyme"

    def test_predict_for_bgc_writes_the_three_fields_and_the_route_reason(self) -> None:
        from funsuite_bgc_np.consolidation.models import RouteReason

        reason = RouteReason(code="no_core_enzyme", message="no routing tool named a core enzyme")
        record = BioactivityPropertiesPredictor(skip_admet_ai=True).predict_for_bgc(
            "BGC_S", "Other", structure_route="SKIP", structure_source="none", structure_route_reason=reason
        )
        assert (record.structure_route, record.structure_source, record.structure_route_reason) == ("SKIP", "none", reason)
        assert record.metadata["withheld"] == {"molecular_weight": ROUTE_NOTHING.format("SKIP")}
        # with no route given, nothing is invented (the record of every earlier version)
        bare = BioactivityPropertiesPredictor(skip_admet_ai=True).predict_for_bgc("BGC_S", "Other")
        assert "withheld" not in bare.metadata and bare.structure_route is None



class TestStructureScopeInBioactivityProperties:
    """T454, board decision 56 Q9.2: every value of a record is of the structure it holds, and the record says what that is."""

    def test_a_scoped_step_two_record_gives_its_scope_to_the_profile_and_the_tsv_and_changes_no_value(self, tmp_path: Path, fake_admet_predict) -> None:
        sample_dir = tmp_path / "sample_scope"
        _write_chemical_structure(sample_dir, [_routed("BGC_A", "A_ASSEMBLE", GLY_ALA_SMILES, structure_scope="core_scaffold"), _routed("BGC_B", "B_CLASS", consensus="T1PKS")])
        report = BioactivityPropertiesPredictor().process_sample(sample_dir)
        whole, none = report.predictions
        assert whole.structure_scope == "core_scaffold" and none.structure_scope is None
        assert whole.molecular_weight == 146.15 and whole.qed == 0.4531041896404298  # the scope changes no value
        _, table = _tsv_table(sample_dir)
        assert (table["BGC_A"]["wildcard_status"], table["BGC_A"]["structure_scope"]) == ("no_wildcards", "core_scaffold")
        assert (table["BGC_B"]["wildcard_status"], table["BGC_B"]["structure_scope"]) == ("N/A", "N/A")
        saved = json.loads((sample_dir / "bioactivity_properties" / "bioactivity_properties.json").read_text(encoding="utf-8"))
        assert saved["predictions"][0]["structure_scope"] == "core_scaffold"

    def test_a_report_written_before_t454_gives_no_scope(self, tmp_path: Path, fake_admet_predict) -> None:
        sample_dir = tmp_path / "sample_noscope"
        _write_chemical_structure(sample_dir, [_routed("BGC_A", "A_ASSEMBLE", GLY_ALA_SMILES)])
        (record,) = BioactivityPropertiesPredictor().process_sample(sample_dir).predictions
        assert record.structure_scope is None and record.molecular_weight == 146.15
        assert _tsv_table(sample_dir)[1]["BGC_A"]["structure_scope"] == "N/A"

    def test_the_scope_is_carried_through_a_step_three_record(self, tmp_path: Path, fake_admet_predict) -> None:
        sample_dir = tmp_path / "sample_step3"
        classifications = sample_dir / "chemical_classification"
        classifications.mkdir(parents=True)
        (classifications / "chemical_classification.json").write_text(
            json.dumps({"classifications": [{"bgc_id": "BGC_A", "predicted_structure_smiles": GLY_ALA_SMILES, "structure_route": "A_ASSEMBLE", "structure_source": "assembled", "structure_scope": "core_scaffold"}]}),
            encoding="utf-8",
        )
        (record,) = BioactivityPropertiesPredictor().process_sample(sample_dir).predictions
        assert record.structure_scope == "core_scaffold"

GENE_SCOPE_CORE = {"requested": "core", "used": "core", "genes": 4, "core_rule_version": "1:k2g2b1", "core_status": "defined", "reason": None}


class TestGeneScopeInBioactivityProperties:
    """T470, board decision 84, option B: the record carries the genes the SMILES was made from (the Chemical Structure record's `metadata.gene_scope`), reads no gene itself and changes no value."""

    def test_a_step_two_record_gives_its_gene_scope_to_the_profile_and_the_tsv_and_changes_no_value(self, tmp_path: Path, fake_admet_predict) -> None:
        sample_dir = tmp_path / "sample_gene_scope"
        _write_chemical_structure(
            sample_dir,
            [_routed("BGC_A", "A_ASSEMBLE", GLY_ALA_SMILES, metadata={"gene_scope": GENE_SCOPE_CORE}), _routed("BGC_B", "B_CLASS", consensus="T1PKS")],
        )
        whole, none = BioactivityPropertiesPredictor().process_sample(sample_dir).predictions
        assert whole.structure_gene_scope is not None and whole.structure_gene_scope.model_dump() == GENE_SCOPE_CORE and none.structure_gene_scope is None
        assert whole.molecular_weight == 146.15 and whole.qed == 0.4531041896404298  # the scope changes no value
        _, table = _tsv_table(sample_dir)
        assert (table["BGC_A"]["structure_gene_scope"], table["BGC_B"]["structure_gene_scope"]) == ("core", "N/A")
        saved = json.loads((sample_dir / "bioactivity_properties" / "bioactivity_properties.json").read_text(encoding="utf-8"))
        assert saved["predictions"][0]["structure_gene_scope"] == GENE_SCOPE_CORE and saved["predictions"][1]["structure_gene_scope"] is None

    def test_a_report_written_before_t443_part_b_gives_none(self, tmp_path: Path, fake_admet_predict) -> None:
        sample_dir = tmp_path / "sample_noscope_genes"
        _write_chemical_structure(sample_dir, [_routed("BGC_A", "A_ASSEMBLE", GLY_ALA_SMILES)])
        (record,) = BioactivityPropertiesPredictor().process_sample(sample_dir).predictions
        assert record.structure_gene_scope is None and record.molecular_weight == 146.15
        assert _tsv_table(sample_dir)[1]["BGC_A"]["structure_gene_scope"] == "N/A"

    def test_the_gene_scope_is_carried_through_a_chemical_classification_record(self, tmp_path: Path, fake_admet_predict) -> None:
        sample_dir = tmp_path / "sample_gene_scope_step3"
        classifications = sample_dir / "chemical_classification"
        classifications.mkdir(parents=True)
        (classifications / "chemical_classification.json").write_text(
            json.dumps({"classifications": [
                {"bgc_id": "BGC_A", "predicted_structure_smiles": GLY_ALA_SMILES, "structure_route": "A_ASSEMBLE", "structure_source": "assembled", "structure_gene_scope": GENE_SCOPE_CORE},
                {"bgc_id": "BGC_B", "predicted_structure_smiles": GLY_ALA_SMILES, "structure_route": "A_ASSEMBLE", "structure_source": "assembled", "structure_gene_scope": None},
            ]}),
            encoding="utf-8",
        )
        carried, missing = BioactivityPropertiesPredictor().process_sample(sample_dir).predictions
        assert carried.structure_gene_scope is not None and carried.structure_gene_scope.model_dump() == GENE_SCOPE_CORE
        assert missing.structure_gene_scope is None  # "not recorded" stays that, nothing is read from anywhere else


class _DownDeepPK(bioactivity_properties.DeepPKClient):
    """A Deep-PK client whose transport finds the service unreachable, and the requests it was asked to make."""

    def __init__(self, tmp_path: Path) -> None:
        from funsuite_bgc_np.deeppk import DeepPKUnavailableError

        self.attempts: list[str] = []

        def unreachable(_method, url, *_a, **_k):
            self.attempts.append(url)
            raise DeepPKUnavailableError("URLError: <urlopen error [Errno 61] Connection refused>")

        super().__init__(
            bioactivity_properties.DeepPKConfig(cache_dir=tmp_path / "dp", max_retries=1),
            transport=unreachable,
            sleep=lambda _s: None,
            canonical_fn=lambda smiles: smiles,
        )


class TestAnUnreachableDeepPkDoesNotStopTheStep:
    """T433 (decision 53): a Deep-PK failure is recorded per BGC and the step still writes the PIKAChU and ADMET-AI values."""

    def _sample(self, tmp_path: Path) -> Path:
        sample_dir = tmp_path / "sample_down"
        _write_chemical_structure(
            sample_dir,
            [
                {"bgc_id": "BGC_1", "consensus_class": "NRPS", "predicted_structure_smiles": GLY_ALA_SMILES},
                {"bgc_id": "BGC_2", "consensus_class": "Terpene", "predicted_structure_smiles": None},
                {"bgc_id": "BGC_3", "consensus_class": "NRPS", "predicted_structure_smiles": PHE_SMILES},
            ],
        )
        return sample_dir

    def test_the_report_holds_the_admet_ai_and_pikachu_values_and_the_reason_of_each_bgc(self, tmp_path: Path, fake_admet_predict) -> None:
        sample_dir = self._sample(tmp_path)
        down = _DownDeepPK(tmp_path)
        report = BioactivityPropertiesPredictor(deeppk=True, deeppk_client=down).process_sample(sample_dir)

        first, none, third = report.predictions
        # PIKAChU and ADMET-AI are not affected
        assert first.molecular_weight == 146.15 and first.qed == 0.4531041896404298 and first.method == ADMET_METHOD
        assert third.molecular_weight == 165.19 and third.qed is not None
        # the reason, per BGC with a structure, in the producer's words; no value, no invented answer
        for record in (first, third):
            assert record.deeppk is None and record.metadata["deeppk_requested"] is True
            assert "gave no usable answer" in record.metadata["deeppk_error"]
            assert "Connection refused" in record.metadata["deeppk_error"]
            assert record.metadata["provenance"]["deeppk"] == METHOD_NOT_COMPUTED
        assert none.deeppk is None and "deeppk_error" not in none.metadata
        meta = report.metadata["deeppk"]
        assert meta["enabled"] is True and meta["smiles_submitted"] == 2 and meta["smiles_predicted"] == 0
        assert meta["error"] == first.metadata["deeppk_error"]
        assert sorted(f["smiles"] for f in meta["failures"]) == sorted([GLY_ALA_SMILES, PHE_SMILES])
        assert report.metadata["deeppk_profiles"] == 0
        assert report.metadata["admet_ai_profiles"] == 2 and report.metadata["molecular_weights_computed"] == 2
        # one job tried, once (max_retries 1): nothing hammered
        assert len(down.attempts) == 1

        out_dir = sample_dir / "bioactivity_properties"
        written = json.loads((out_dir / "bioactivity_properties.json").read_text(encoding="utf-8"))
        assert written["metadata"]["deeppk"]["error"] == meta["error"]
        assert BioactivityPropertiesReport.model_validate(written).predictions[0].qed == first.qed
        rows = [line.split("\t") for line in (out_dir / "bioactivity_predictions.tsv").read_text(encoding="utf-8").splitlines()]
        row = dict(zip(rows[0], rows[1], strict=True))
        assert row["molecular_weight"] == "146.15" and row["qed"] == "0.45"

    def test_a_run_that_did_not_ask_for_deeppk_has_no_error_key(self, tmp_path: Path, fake_admet_predict) -> None:
        report = BioactivityPropertiesPredictor(deeppk_client=_DownDeepPK(tmp_path)).process_sample(self._sample(tmp_path))
        assert "error" not in report.metadata["deeppk"]
        assert all("deeppk_error" not in p.metadata for p in report.predictions)


class TestStep5RunsOnTheStructureOfRecord:
    """T602 (board decision 68 D-C1): the predicted scaffold of a BGC whose structure of record is curated is profiled locally (PIKAChU, ADMET-AI) and never sent to Deep-PK."""

    def _sample(self, tmp_path: Path, bases: dict[str, str]) -> Path:
        from test_curated_join import write_join_tree

        sample = write_join_tree(tmp_path / "S1", bases, smiles={"BGC_A": GLY_ALA_SMILES, "BGC_B": PHE_SMILES})
        _write_chemical_classification(
            sample,
            [{"bgc_id": bgc_id, "predicted_structure_smiles": GLY_ALA_SMILES if bgc_id == "BGC_A" else PHE_SMILES, "metadata": {"consensus_class": "NRPS"}} for bgc_id in bases],
        )
        return sample

    def test_a_curated_bgcs_prediction_is_profiled_but_not_sent_to_deeppk(self, tmp_path: Path, fake_admet_predict) -> None:
        sample = self._sample(tmp_path, {"BGC_A": "curated", "BGC_B": "predicted"})
        deeppk = _RecordingDeepPK(tmp_path)
        report = BioactivityPropertiesPredictor(deeppk=True, deeppk_client=deeppk).process_sample(sample)
        assert deeppk.asked == [[PHE_SMILES, "CCO"]], "the predicted BGC's structure and the curated compound leave the machine; the superseded scaffold never does"
        curated, predicted = report.predictions
        assert curated.molecular_weight is None and curated.qed is None, "the superseded scaffold's values are not the BGC's (T604)"
        assert curated.predicted_benchmark is not None and curated.predicted_benchmark.molecular_weight == 146.15 and curated.predicted_benchmark.qed is not None, "profiled locally, benchmark only"
        assert curated.deeppk is None and "never sent to an external service" in curated.metadata["withheld"]["deeppk"]
        assert "deeppk_error" not in curated.metadata and "deeppk" not in predicted.metadata.get("withheld", {})
        assert curated.metadata["structure_of_record"] == {"basis": "curated", "record_id": "R1", "superseded_by_curated": True}
        assert report.metadata["deeppk"]["smiles_submitted"] == 2

    def test_nothing_is_sent_when_every_prediction_is_superseded_and_no_join_changes_nothing(self, tmp_path: Path, fake_admet_predict) -> None:
        sample = self._sample(tmp_path, {"BGC_A": "curated", "BGC_B": "curated_analogue"})
        deeppk = _RecordingDeepPK(tmp_path)
        BioactivityPropertiesPredictor(deeppk=True, deeppk_client=deeppk).process_sample(sample)
        assert deeppk.asked == [["CCO"]], "only the curated compound (one SMILES for both BGCs) is sent"
        bare = self._sample(tmp_path / "bare", {"BGC_A": "curated", "BGC_B": "predicted"})
        (bare / "chemical_structure" / "structure_of_record.json").unlink()
        (bare / "bgc_annotate" / "bgc_annotate.json").unlink()
        again = _RecordingDeepPK(tmp_path)
        BioactivityPropertiesPredictor(deeppk=True, deeppk_client=again).process_sample(bare)
        assert again.asked == [[GLY_ALA_SMILES, PHE_SMILES]]


def _curated_structure(smiles: str, *, name: str = "testoxin", bioactivities: list[tuple[str, bool | None, list[str]]] | None = None):
    from funsuite_bgc_np.consolidation.models import CuratedBioactivity, CuratedStructure

    return CuratedStructure(
        key=name, name=name, smiles=smiles, structure_source="mibig", structure_origin="curated:mibig:BGC9000001", sources=["mibig:BGC9000001"], record_id="R1", label="S1", claim="curated_compound_set",
        bioactivities=[CuratedBioactivity(name=n, observed=o, references=r) for n, o, r in (bioactivities or [])],
    )


class _StubDeepPK(_RecordingDeepPK):
    """Deep-PK from a recorded answer shape: every asked SMILES gets one toxicity endpoint, no network."""

    def predict_many(self, smiles_iterable, **_options):
        from funsuite_bgc_np.deeppk import DeepPKEndpoint, DeepPKResult

        asked = list(smiles_iterable)
        self.asked.append(asked)
        endpoint = DeepPKEndpoint(category="Toxicity", name="Hepatotoxicity", task="classification", prediction="Safe", probability=0.9, interpretation="low risk")
        results = {
            s: DeepPKResult(smiles=s, submitted_smiles=s, endpoints=(endpoint,), pred_type="toxicity", endpoint_url="https://example.invalid", job_id="j1", retrieved_at="2026-10-31T00:00:00+00:00")
            for s in asked
        }
        return results, []


class TestStep5ProfilesTheCuratedCompounds:
    """T604 (board decision 68 D-C1, D-C6 A): one record per curated compound, curated bioactivities as observations, the superseded prediction a local benchmark."""

    def _sample(self, tmp_path: Path, structures: dict[str, list]) -> Path:
        from test_curated_join import write_join_tree

        bases = {"BGC_A": "curated", "BGC_B": "predicted"}
        sample = write_join_tree(tmp_path / "S1", bases, smiles={"BGC_A": GLY_ALA_SMILES, "BGC_B": PHE_SMILES}, structures=structures)
        _write_chemical_classification(
            sample, [{"bgc_id": b, "predicted_structure_smiles": GLY_ALA_SMILES if b == "BGC_A" else PHE_SMILES, "metadata": {"consensus_class": "NRPS"}} for b in bases]
        )
        return sample

    def test_each_compound_is_profiled_once_and_the_prediction_is_only_a_benchmark(self, tmp_path: Path, fake_admet_predict) -> None:
        structures = {"BGC_A": [_curated_structure(PHE_SMILES, bioactivities=[("Antibacterial", True, ["doi:10.1/x"]), ("Antifungal", False, [])])]}
        sample = self._sample(tmp_path, structures)
        deeppk = _StubDeepPK(tmp_path)
        report = BioactivityPropertiesPredictor(deeppk=True, deeppk_client=deeppk).process_sample(sample)
        assert deeppk.asked == [[PHE_SMILES]], "the curated compound and the other BGC's prediction are the same SMILES: sent once; the superseded scaffold is never sent"
        assert len(fake_admet_predict) == 1
        a, b = report.predictions
        assert a.molecular_weight is None and a.logp is None and a.deeppk is None and a.predicted_benchmark is not None
        assert a.predicted_benchmark.smiles == GLY_ALA_SMILES and a.predicted_benchmark.molecular_weight == 146.15 and a.predicted_benchmark.logp == pytest.approx(-1.47, abs=0.01)
        assert "never as the properties of the BGC" in a.metadata["withheld"]["molecular_weight"] and "never sent" in a.metadata["withheld"]["deeppk"]
        assert a.metadata["provenance"]["molecular_weight"] == "not_computed"
        (compound,) = a.curated_compounds
        assert compound.structure_origin == "curated:mibig:BGC9000001" and compound.molecular_weight == 165.19 and compound.qed == pytest.approx(0.55)
        assert compound.method == ADMET_METHOD and compound.metadata["provenance"]["qed"] == ADMET_METHOD
        assert compound.deeppk is not None and compound.deeppk.method.startswith("upstream:deep-pk@")
        assert [(o.name, o.observed, o.references, o.label) for o in compound.curated_bioactivities] == [
            ("Antibacterial", True, ["doi:10.1/x"], "observed (curated)"),
            ("Antifungal", False, [], "observed (curated)"),
        ]
        assert compound.contradicts_curated is None and "no rule maps" in compound.activity_comparison.reason
        assert b.curated_compounds is None and b.predicted_benchmark is None and b.molecular_weight == 165.19 and b.deeppk is not None
        assert report.metadata["curated_compounds"] == {"bgcs": 1, "compounds": 1, "unique_smiles": 1, "with_curated_bioactivities": 1, "contradicting": 0, "predicted_benchmarks": 1}
        assert report.step_status is not None and report.step_status.level == "complete"
        labels = {t.label: t for t in report.step_status.tools}
        assert labels["PIKAChU (curated compounds)"].answered == 1 and labels["Deep-PK (curated compounds)"].answered == 1

    def test_a_fragment_compound_is_listed_and_nothing_is_computed_or_sent(self, tmp_path: Path, fake_admet_predict) -> None:
        sample = self._sample(tmp_path, {"BGC_A": [_curated_structure(FRAGMENT_SMILES, bioactivities=[("Cytotoxic", True, [])])]})
        deeppk = _StubDeepPK(tmp_path)
        report = BioactivityPropertiesPredictor(deeppk=True, deeppk_client=deeppk).process_sample(sample)
        assert deeppk.asked == [[PHE_SMILES]]
        (compound,) = report.predictions[0].curated_compounds
        assert compound.molecular_weight is None and compound.deeppk is None and compound.structure_completeness.status == "partial"
        assert set(compound.metadata["withheld"]) == {"molecular_weight", "admet_ai", "deeppk"}
        assert [o.name for o in compound.curated_bioactivities] == ["Cytotoxic"], "the observations are listed whatever the structure"

    def test_a_run_without_deeppk_still_lists_the_observations_and_says_the_service_was_not_asked(self, tmp_path: Path, fake_admet_predict) -> None:
        sample = self._sample(tmp_path, {"BGC_A": [_curated_structure(PHE_SMILES, bioactivities=[("Antifungal", True, ["pmid:1"])])]})
        report = BioactivityPropertiesPredictor(deeppk=False).process_sample(sample)
        (compound,) = report.predictions[0].curated_compounds
        assert compound.deeppk is None and compound.metadata["deeppk_requested"] is False
        assert compound.activity_comparison.reason is not None and compound.curated_bioactivities[0].references == ["pmid:1"]
        tsv = (sample / "bioactivity_properties" / "curated_compound_properties.tsv").read_text().splitlines()
        assert tsv[0].split("\t")[:3] == ["bgc_id", "compound", "structure_origin"]
        assert "Antifungal=observed [pmid:1]" in tsv[1] and tsv[1].endswith("N/A")

    def test_a_report_written_before_t604_loads(self) -> None:
        from funsuite_bgc_np.consolidation.models import BioactivityPropertiesReport

        old = {"sample_id": "S", "created_at": "t", "predictions": [{"bgc_id": "B", "molecular_weight": 1.0, "metadata": {}}]}
        (p,) = BioactivityPropertiesReport.model_validate(old).predictions
        assert p.curated_compounds is None and p.predicted_benchmark is None


class TestContradictionsAreExplicitRulesOnly:
    def _profile(self, prediction: str):
        from funsuite_bgc_np.consolidation.models import DeepPKProfile

        return DeepPKProfile.model_validate(
            {"method": "upstream:deep-pk@2026-10-31", "submitted_smiles": "C", "pred_type": "toxicity", "job_id": "j", "retrieved_at": "t",
             "endpoints": [{"category": "Toxicity", "name": "Hepatotoxicity", "task": "classification", "prediction": prediction}]}
        )

    def test_the_shipped_table_is_empty_so_nothing_is_compared(self) -> None:
        from funsuite_bgc_np.consolidation.models import CuratedBioactivity
        from funsuite_bgc_np.curated_bioactivity import compare, observations

        contradicts, found, comparison = compare(observations([CuratedBioactivity(name="Toxic", observed=True)]), self._profile("Safe"))
        assert contradicts is None and found == [] and comparison.rules == 0 and comparison.compared == 0

    @pytest.mark.parametrize(("observed", "predicted", "expected"), [(True, "Safe", True), (True, "Toxic", False), (False, "Toxic", True), (False, "Safe", False)])
    def test_a_rule_decides_which_pair_contradicts(self, monkeypatch, observed: bool, predicted: str, expected: bool) -> None:
        from funsuite_bgc_np.consolidation.models import CuratedBioactivity
        from funsuite_bgc_np.curated_bioactivity import compare, observations
        from funsuite_bgc_np.defaults import TOOL_DEFAULTS

        rule = {"curated_name": "toxic", "source": "deeppk", "endpoint": "hepatotoxicity", "expected_when_observed": ["Toxic"]}
        monkeypatch.setitem(TOOL_DEFAULTS["curated_bioactivity"], "contradiction_rules", [rule])
        contradicts, found, comparison = compare(observations([CuratedBioactivity(name="Toxic", observed=observed), CuratedBioactivity(name="Antifungal", observed=True)]), self._profile(predicted))
        assert contradicts is expected and comparison.compared == 1 and len(found) == int(expected)
        if expected:
            assert found[0].curated_name == "Toxic" and found[0].predicted == predicted and "toxic ->" in found[0].rule

    def test_an_unknown_observed_flag_is_never_compared(self, monkeypatch) -> None:
        from funsuite_bgc_np.consolidation.models import CuratedBioactivity
        from funsuite_bgc_np.curated_bioactivity import compare, observations
        from funsuite_bgc_np.defaults import TOOL_DEFAULTS

        monkeypatch.setitem(TOOL_DEFAULTS["curated_bioactivity"], "contradiction_rules", [{"curated_name": "Toxic", "source": "deeppk", "endpoint": "Hepatotoxicity", "expected_when_observed": ["Toxic"]}])
        contradicts, _, comparison = compare(observations([CuratedBioactivity(name="Toxic", observed=None)]), self._profile("Safe"))
        assert contradicts is None and "no rule pairs" in comparison.reason
