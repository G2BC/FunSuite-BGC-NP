from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from funsuite_bgc_np.funbgcex import (
    bootstrap_funbgcex,
    find_funbgcex_executable,
    funbgcex_assets_dir,
    is_funbgcex_complete,
    run_funbgcex,
    stage_genbank_inputs,
    verify_funbgcex_dependencies,
)


def test_funbgcex_assets_dir_environment_override(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    target = tmp_path / "custom_funbgcex"
    monkeypatch.setenv("FUNSUITE_FUNBGCEX_DIR", str(target))
    assert funbgcex_assets_dir() == target


def test_find_funbgcex_executable_prefers_explicit(tmp_path: Path):
    script = tmp_path / "custom_funbgcex.py"
    script.write_text("print('hello')", encoding="utf-8")
    cmd = find_funbgcex_executable(explicit_path=script)
    assert cmd[-1] == str(script.resolve())


def test_find_funbgcex_executable_uses_env(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    script = tmp_path / "env_funbgcex.py"
    script.write_text("print('env')", encoding="utf-8")
    monkeypatch.setenv("FUNSUITE_FUNBGCEX_SCRIPT", str(script))
    cmd = find_funbgcex_executable()
    assert cmd[-1] == str(script.resolve())


def test_find_funbgcex_executable_missing_raises():
    with (
        pytest.raises(FileNotFoundError, match="Could not locate FunBGCeX executable"),
        patch("shutil.which", return_value=None),
        patch(
            "funsuite_bgc_np.funbgcex.funbgcex_assets_dir",
            return_value=Path("/nonexistent"),
        ),
        patch("importlib.util.find_spec", return_value=None),
    ):
        find_funbgcex_executable()


def test_is_funbgcex_complete(tmp_path: Path):
    out_dir = tmp_path / "sample_out"
    assert not is_funbgcex_complete(out_dir)

    out_dir.mkdir()
    assert not is_funbgcex_complete(out_dir)

    csv_file = out_dir / "allBGCs.csv"
    csv_file.write_text("Fungus,BGC no.\n", encoding="utf-8")
    assert is_funbgcex_complete(out_dir)


def test_stage_genbank_inputs_filters_extraneous_files(tmp_path: Path):
    genome_dir = tmp_path / "genome"
    genome_dir.mkdir()
    gbff = genome_dir / "sample.gbff"
    gbff.write_text("LOCUS       sample 1000 bp DNA linear\n//\n", encoding="utf-8")
    (genome_dir / "sample.fna").write_text(">sample\nATCG\n", encoding="utf-8")
    (genome_dir / "sample.gff").write_text("##gff-version 3\n", encoding="utf-8")
    (genome_dir / ".DS_Store").write_bytes(b"\x00")

    stage_dir = tmp_path / "staged"
    with stage_genbank_inputs(genome_dir, stage_dir) as clean_dir:
        staged_files = list(clean_dir.iterdir())
        assert len(staged_files) == 1
        assert staged_files[0].name == "sample.gbff"

    # Stage directory cleaned up
    assert not stage_dir.exists()


def test_stage_genbank_inputs_rejects_non_genbank(tmp_path: Path):
    genome_dir = tmp_path / "fasta_only"
    genome_dir.mkdir()
    (genome_dir / "sample.fna").write_text(">sample\nATCG\n", encoding="utf-8")
    (genome_dir / "sample.gff3").write_text("##gff-version 3\n", encoding="utf-8")

    stage_dir = tmp_path / "staged"
    with (
        pytest.raises(ValueError, match="FunBGCeX requires an annotated GenBank file"),
        stage_genbank_inputs(genome_dir, stage_dir),
    ):
        pass


def test_verify_funbgcex_dependencies_reports_missing():
    with (
        patch("shutil.which", return_value=None),
        patch("importlib.util.find_spec", return_value=None),
        patch("funsuite_bgc_np.funbgcex.check_funbgcex_assets", return_value=False),
    ):
        missing = verify_funbgcex_dependencies()
        assert any("diamond" in m for m in missing)
        assert any("hmmscan" in m for m in missing)
        assert any("biopython" in m for m in missing)
        assert any("database assets missing" in m for m in missing)


def test_run_funbgcex_constructs_command(tmp_path: Path):
    genome_dir = tmp_path / "genome"
    genome_dir.mkdir()
    (genome_dir / "test.gbk").write_text(
        "LOCUS       test 1000 bp DNA linear\n//\n", encoding="utf-8"
    )

    out_dir = tmp_path / "results" / "genome" / "funbgcex"
    mock_run = MagicMock()

    with (
        patch("funsuite_bgc_np.funbgcex.prepare_funbgcex", return_value=["funbgcex"]),
        patch("subprocess.run", mock_run),
    ):
        # Simulate output creation by writing allBGCs.csv during execution
        def fake_run(cmd, **kwargs):
            (out_dir / "allBGCs.csv").write_text("dummy", encoding="utf-8")
            return MagicMock(returncode=0)

        mock_run.side_effect = fake_run

        res = run_funbgcex(
            genome_dir,
            output_dir=tmp_path / "results",
            mode="all",
            gap=3000,
            bgc_gap=12000,
            min_length=150,
            workers=2,
        )
        assert res == out_dir
        assert mock_run.called
        called_cmd = mock_run.call_args[0][0]
        assert called_cmd[0] == "funbgcex"
        assert "-m" in called_cmd and called_cmd[called_cmd.index("-m") + 1] == "all"
        assert "-g" in called_cmd and called_cmd[called_cmd.index("-g") + 1] == "3000"
        assert (
            "-bg" in called_cmd and called_cmd[called_cmd.index("-bg") + 1] == "12000"
        )
        assert "-ml" in called_cmd and called_cmd[called_cmd.index("-ml") + 1] == "150"
        assert "-w" in called_cmd and called_cmd[called_cmd.index("-w") + 1] == "2"


def test_run_funbgcex_reuses_complete_results(tmp_path: Path):
    genome_dir = tmp_path / "genome"
    genome_dir.mkdir()
    out_dir = tmp_path / "out" / "genome" / "funbgcex"
    out_dir.mkdir(parents=True)
    (out_dir / "allBGCs.csv").write_text("Fungus,BGC no.\n", encoding="utf-8")

    with patch("subprocess.run") as mock_run:
        res = run_funbgcex(genome_dir, output_dir=tmp_path / "out")
        assert res == out_dir
        mock_run.assert_not_called()


def test_bootstrap_funbgcex_clones_source(tmp_path: Path):
    target = tmp_path / "funbgcex_assets"
    with (
        patch("subprocess.run") as mock_run,
        patch("importlib.util.find_spec", return_value=MagicMock()),
    ):
        bootstrap_funbgcex(assets_dir=target, clone_repo=True)
        assert mock_run.call_count == 1  # the clone only: the package is never pip-installed (T05)
        clone_cmd = mock_run.call_args[0][0]
        assert clone_cmd[0] == "git"
        assert clone_cmd[1] == "clone"
        assert str(target / "source") in clone_cmd
