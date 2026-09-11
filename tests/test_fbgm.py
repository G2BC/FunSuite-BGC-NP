"""Tests for f-BGM integration."""

from pathlib import Path
from unittest.mock import patch

import pytest

from funsuite_bgc_np.fbgm import (
    bootstrap_fbgm,
    fbgm_assets_dir,
    find_fbgm_script,
    is_fbgm_complete,
    run_fbgm,
    verify_fbgm_dependencies,
)


def touch_files(folder: Path, *names: str) -> None:
    for name in names:
        (folder / name).touch()


def test_fbgm_assets_dir_environment_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    custom_dir = tmp_path / "custom_fbgm"
    monkeypatch.setenv("FUNSUITE_FBGM_DIR", str(custom_dir))
    assert fbgm_assets_dir() == custom_dir.resolve()


def test_find_fbgm_script_prefers_explicit(tmp_path: Path) -> None:
    script = tmp_path / "f-bgm.py"
    script.touch()
    assert find_fbgm_script(script) == script.resolve()


def test_find_fbgm_script_environment_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    script = tmp_path / "f-bgm.py"
    script.touch()
    monkeypatch.setenv("FBGM_SCRIPT", str(script))
    assert find_fbgm_script() == script.resolve()


def test_is_fbgm_complete(tmp_path: Path) -> None:
    assert not is_fbgm_complete(tmp_path)

    pred_dir = tmp_path / "prediction_result" / "12345"
    pred_dir.mkdir(parents=True)
    assert not is_fbgm_complete(tmp_path)

    (pred_dir / "putative_BGC.csv").touch()
    assert is_fbgm_complete(tmp_path)


def test_run_fbgm_constructs_genbank_command(tmp_path: Path) -> None:
    touch_files(tmp_path, "sample.gbff")
    script = tmp_path / "f-bgm.py"
    script.touch()
    output_dir = tmp_path / "results"

    def mock_run(command: list[str], **_: object) -> None:
        p_idx = command.index("-p")
        out = Path(command[p_idx + 1])
        csv_dir = out / "prediction_result" / "task1"
        csv_dir.mkdir(parents=True, exist_ok=True)
        (csv_dir / "putative_BGC.csv").touch()

    with patch("funsuite_bgc_np.fbgm.subprocess.run", side_effect=mock_run) as run:
        result = run_fbgm(tmp_path, output_dir=output_dir, fbgm_script=script)

    assert result == (output_dir / tmp_path.name / "fbgm").resolve()
    cmd = run.call_args.args[0]
    assert cmd[1] == str(script.resolve())
    assert "-s" in cmd
    assert str((tmp_path / "sample.gbff").resolve()) in cmd
    assert "-a" not in cmd
    assert "--pred_score_top_ratio" in cmd
    assert "0.01" in cmd


def test_run_fbgm_constructs_fasta_gff_command(tmp_path: Path) -> None:
    touch_files(tmp_path, "sample.fna", "sample.gff3")
    script = tmp_path / "f-bgm.py"
    script.touch()
    output_dir = tmp_path / "results"

    def mock_run(command: list[str], **_: object) -> None:
        p_idx = command.index("-p")
        out = Path(command[p_idx + 1])
        csv_dir = out / "prediction_result" / "task1"
        csv_dir.mkdir(parents=True, exist_ok=True)
        (csv_dir / "putative_BGC.csv").touch()

    with patch("funsuite_bgc_np.fbgm.subprocess.run", side_effect=mock_run) as run:
        result = run_fbgm(
            tmp_path,
            output_dir=output_dir,
            fbgm_script=script,
            pred_score_threshold=0.85,
            n_submodel=8,
        )

    assert result == (output_dir / tmp_path.name / "fbgm").resolve()
    cmd = run.call_args.args[0]
    assert "-s" in cmd
    assert str((tmp_path / "sample.fna").resolve()) in cmd
    assert "-a" in cmd
    assert str((tmp_path / "sample.gff3").resolve()) in cmd
    assert "--pred_score_threshold" in cmd
    assert "0.85" in cmd
    assert "--n_submodel" in cmd
    assert "8" in cmd


def test_run_fbgm_reuses_complete_results(tmp_path: Path) -> None:
    touch_files(tmp_path, "sample.gbff")
    output_dir = tmp_path / "results"
    sample_out = output_dir / tmp_path.name / "fbgm"
    csv_dir = sample_out / "prediction_result" / "task1"
    csv_dir.mkdir(parents=True)
    (csv_dir / "putative_BGC.csv").touch()

    with patch("funsuite_bgc_np.fbgm.subprocess.run") as run:
        result = run_fbgm(
            tmp_path, output_dir=output_dir, fbgm_script=tmp_path / "fake.py"
        )

    assert result == sample_out.resolve()
    run.assert_not_called()


def test_verify_fbgm_dependencies_reports_missing() -> None:
    with (
        patch("importlib.util.find_spec", return_value=None),
        pytest.raises(RuntimeError, match="f-BGM Python dependencies are missing"),
    ):
        verify_fbgm_dependencies()


def test_bootstrap_fbgm_clones_source(tmp_path: Path) -> None:
    source_dir = tmp_path / "source"

    def mock_clone(command: list[str], **_: object) -> None:
        dest = Path(command[-1])
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "f-bgm.py").touch()

    with patch("funsuite_bgc_np.fbgm.subprocess.run", side_effect=mock_clone) as run:
        script, model_dir, ext_dir = bootstrap_fbgm(
            assets_dir=tmp_path, download_models=False
        )

    assert script == source_dir / "f-bgm.py"
    assert model_dir == tmp_path / "model"
    assert ext_dir == tmp_path / "external_file"
    run.assert_called_once()
