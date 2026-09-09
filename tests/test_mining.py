from pathlib import Path
from unittest.mock import patch

import pytest

from funsuite_bgc_np.mining import GenomeInputs, resolve_genome_inputs, run_antismash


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
def test_incomplete_folder_is_rejected(tmp_path: Path, files: tuple[str, ...], error: str) -> None:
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