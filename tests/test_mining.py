from pathlib import Path
from unittest.mock import patch

import pytest

from funsuite_bgc_np.mining import (
    GenomeInputs,
    prepare_antismash,
    resolve_genome_inputs,
    run_antismash,
    setup_antismash,
)


def touch_files(folder: Path, *names: str) -> None:
    for name in names:
        (folder / name).touch()


def test_genbank_takes_priority_over_fasta_and_gff(tmp_path: Path) -> None:
    touch_files(tmp_path, "genome.fna", "genome.gff3", "genome.gbff")

    inputs = resolve_genome_inputs(tmp_path)

    assert inputs == GenomeInputs(tmp_path / "genome.gbff")


@pytest.mark.parametrize("fasta", ["genome.fna", "genome.fasta", "genome.fa"])
@pytest.mark.parametrize("gff", ["genes.gff3", "genes.gff"])
def test_fasta_and_gff_pair_is_selected(tmp_path: Path, fasta: str, gff: str) -> None:
    touch_files(tmp_path, fasta, gff)

    inputs = resolve_genome_inputs(tmp_path)

    assert inputs == GenomeInputs(tmp_path / fasta, tmp_path / gff)


def test_genbank_extension_preference_is_deterministic(tmp_path: Path) -> None:
    touch_files(tmp_path, "genome.gbk", "genome.genbank", "genome.gbff")

    inputs = resolve_genome_inputs(tmp_path)

    assert inputs.genome == tmp_path / "genome.gbff"
    assert inputs.annotation is None


@pytest.mark.parametrize(
    ("files", "error"),
    [
        (("genome.fna",), "must contain"),
        (("genes.gff3",), "must contain"),
        (("genome.txt", "genes.gff3"), "must contain"),
    ],
)
def test_incomplete_folder_is_rejected(
    tmp_path: Path, files: tuple[str, ...], error: str
) -> None:
    touch_files(tmp_path, *files)

    with pytest.raises(FileNotFoundError, match=error):
        resolve_genome_inputs(tmp_path)


def test_file_input_is_rejected(tmp_path: Path) -> None:
    genome = tmp_path / "genome.gbff"
    genome.touch()

    with pytest.raises(ValueError, match="must be a folder"):
        resolve_genome_inputs(genome)


def test_run_antismash_uses_gff3_without_conversion(tmp_path: Path) -> None:
    touch_files(tmp_path, "genome.fna", "genes.gff3")

    with (
        patch("funsuite_bgc_np.mining.shutil.which", return_value="antismash") as which,
        patch("funsuite_bgc_np.mining.subprocess.run") as run,
    ):
        result = run_antismash(tmp_path, output_dir=tmp_path / "results", cpus=4)

    command = run.call_args.args[0]
    assert result == tmp_path / "results" / tmp_path.name
    assert command[1] == str(tmp_path / "genome.fna")
    assert "--genefinding-gff3" in command
    assert str(tmp_path / "genes.gff3") in command
    assert "--genefinding-tool" not in command
    which.assert_called_once_with("antismash")


def test_run_antismash_uses_genbank_without_gff_flags(tmp_path: Path) -> None:
    touch_files(tmp_path, "genome.gbff", "genome.fna", "genes.gff3")

    with (
        patch("funsuite_bgc_np.mining.shutil.which", return_value="antismash"),
        patch("funsuite_bgc_np.mining.subprocess.run") as run,
    ):
        result = run_antismash(tmp_path, output_dir=tmp_path / "results", cpus=4)

    command = run.call_args.args[0]
    assert result == tmp_path / "results" / tmp_path.name
    assert command[1] == str(tmp_path / "genome.gbff")
    assert command[-2:] == ["--genefinding-tool", "none"]
    assert "--genefinding-gff3" not in command


def test_setup_antismash_downloads_databases() -> None:
    with (
        patch(
            "funsuite_bgc_np.mining.shutil.which",
            side_effect=["antismash", "download-antismash-databases"],
        ),
        patch("funsuite_bgc_np.mining.subprocess.run") as run,
    ):
        setup_antismash()

    assert run.call_args[0] == (["download-antismash-databases"],)
    assert run.call_args[1]["check"] is True
    assert "env" in run.call_args[1]


def test_prepare_antismash_does_not_download_during_initialization() -> None:
    with (
        patch(
            "funsuite_bgc_np.mining.shutil.which",
            side_effect=["antismash", "download-antismash-databases"],
        ),
        patch("funsuite_bgc_np.mining.check_antismash_databases", return_value=True),
        patch("funsuite_bgc_np.mining.subprocess.run") as run,
    ):
        prepare_antismash()

    run.assert_not_called()


def test_prepare_antismash_rejects_missing_databases_during_initialization() -> None:
    with (
        patch(
            "funsuite_bgc_np.mining.shutil.which",
            side_effect=["antismash", "download-antismash-databases"],
        ),
        patch("funsuite_bgc_np.mining.check_antismash_databases", return_value=False),
        pytest.raises(
            RuntimeError,
            match="All downloads and configurations must occur during installation",
        ),
    ):
        prepare_antismash()


def test_prepare_antismash_rejects_incomplete_installation() -> None:
    with (
        patch("funsuite_bgc_np.mining.shutil.which", return_value=None),
        pytest.raises(RuntimeError, match="not fully installed"),
    ):
        prepare_antismash()


def test_run_antismash_reuses_complete_output(tmp_path: Path) -> None:
    output = tmp_path / "results" / tmp_path.name
    output.mkdir(parents=True)
    (output / "index.html").touch()
    (output / "sample.region001.gbk").touch()
    touch_files(tmp_path, "genome.gbff")

    with patch("funsuite_bgc_np.mining.subprocess.run") as run:
        result = run_antismash(tmp_path, output_dir=tmp_path / "results", cpus=4)

    assert result == output
    run.assert_not_called()


def test_run_antismash_rejects_incomplete_output(tmp_path: Path) -> None:
    output = tmp_path / "results" / tmp_path.name
    output.mkdir(parents=True)
    (output / "partial.log").touch()
    touch_files(tmp_path, "genome.gbff")

    with pytest.raises(RuntimeError, match="does not contain a complete result"):
        run_antismash(tmp_path, output_dir=tmp_path / "results", cpus=4)
