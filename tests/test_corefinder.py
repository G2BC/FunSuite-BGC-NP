import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from funsuite_bgc_np.corefinder import (
    annotate_with_corefinder,
    bootstrap_corefinder,
    corefinder_assets_dir,
    find_corefinder_inputs,
    find_corefinder_script,
    verify_corefinder_dependencies,
)


def test_region_files_are_preferred_and_sorted(tmp_path: Path) -> None:
    (tmp_path / "sample.gbk").touch()
    (tmp_path / "sample.region002.gbk").touch()
    (tmp_path / "sample.region001.gbk").touch()

    assert find_corefinder_inputs(tmp_path) == [
        (tmp_path / "sample.region001.gbk").resolve(),
        (tmp_path / "sample.region002.gbk").resolve(),
    ]


def test_non_genbank_file_is_rejected(tmp_path: Path) -> None:
    source = tmp_path / "proteins.fasta"
    source.touch()

    with pytest.raises(ValueError, match="GenBank"):
        find_corefinder_inputs(source)


def test_directory_falls_back_to_sorted_genbank_files(tmp_path: Path) -> None:
    (tmp_path / "zeta.gb").touch()
    (tmp_path / "alpha.gbk").touch()

    assert find_corefinder_inputs(tmp_path) == [
        (tmp_path / "alpha.gbk").resolve(),
        (tmp_path / "zeta.gb").resolve(),
    ]


def test_missing_corefinder_input_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="does not exist"):
        find_corefinder_inputs(tmp_path / "missing")


def test_empty_corefinder_directory_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="No GenBank files"):
        find_corefinder_inputs(tmp_path)


def test_assets_directory_uses_environment_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FUNSUITE_COREFINDER_DIR", str(tmp_path / "assets"))

    assert corefinder_assets_dir() == (tmp_path / "assets").resolve()


def test_script_discovery_prefers_explicit_path(tmp_path: Path) -> None:
    script = tmp_path / "main.py"
    script.touch()

    with patch("funsuite_bgc_np.corefinder.bootstrap_corefinder") as bootstrap:
        assert find_corefinder_script(script) == script.resolve()

    bootstrap.assert_not_called()


def test_script_discovery_uses_environment_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    script = tmp_path / "main.py"
    script.touch()
    monkeypatch.setenv("COREFINDER_SCRIPT", str(script))

    assert find_corefinder_script() == script.resolve()


def test_annotation_writes_manifest_for_each_corefinder_output(tmp_path: Path) -> None:
    source = tmp_path / "sample.region001.gbk"
    source.touch()
    script = tmp_path / "main.py"
    script.touch()
    output = tmp_path / "out"

    def create_upstream_output(command: list[str], **_: object) -> None:
        destination = Path(command[command.index("-o") + 1])
        destination.mkdir(parents=True, exist_ok=True)
        (destination / f"{source.name}_annotations.pkl").touch()

    with (
        patch(
            "funsuite_bgc_np.corefinder.bootstrap_corefinder",
            return_value=(script, tmp_path / "model"),
        ),
        patch(
            "funsuite_bgc_np.corefinder.subprocess.run",
            side_effect=create_upstream_output,
        ) as run,
    ):
        manifest = annotate_with_corefinder(source, output, corefinder_script=script)

    out_dir = manifest.parent
    assert manifest == (out_dir / "manifest.tsv").resolve()
    assert manifest.read_text() == (
        "input_genbank\tannotation_pickle\n"
        f"{source.resolve()}\t{(out_dir / f'{source.name}_annotations.pkl').resolve()}\n"
    )
    command = run.call_args.args[0]
    assert command[1:4] == ["-c", "from main import main; main()", "annotate"]
    assert command[4:6] == ["-i", str(source.resolve())]
    assert command[4:14] == [
        "-i",
        str(source.resolve()),
        "-o",
        str(out_dir.resolve()),
        "-m",
        str(tmp_path / "model"),
        "-p",
        str(out_dir.resolve()),
        "-of",
        str(source.resolve()),
    ]
    assert command[-2:] == ["-gf", str(out_dir.resolve())]


def test_annotation_processes_region_files_in_order_and_sets_hf_home(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source_dir = tmp_path / "regions"
    source_dir.mkdir()
    sources = [source_dir / "sample.region002.gbk", source_dir / "sample.region001.gbk"]
    for source in sources:
        source.touch()
    script = tmp_path / "main.py"
    script.touch()
    output = tmp_path / "out"
    commands: list[list[str]] = []

    def create_upstream_output(
        command: list[str], env: dict[str, str], **_: object
    ) -> None:
        commands.append(command)
        destination = Path(command[command.index("-o") + 1])
        source = Path(command[command.index("-i") + 1])
        destination.mkdir(parents=True, exist_ok=True)
        (destination / f"{source.name}_annotations.pkl").touch()
        assert env["HF_HOME"] == str(corefinder_assets_dir() / "huggingface")
        assert env["KMP_DUPLICATE_LIB_OK"] == "TRUE"

    with (
        patch(
            "funsuite_bgc_np.corefinder.bootstrap_corefinder",
            return_value=(script, tmp_path / "model"),
        ),
        patch(
            "funsuite_bgc_np.corefinder.subprocess.run",
            side_effect=create_upstream_output,
        ),
    ):
        manifest = annotate_with_corefinder(
            source_dir, output, corefinder_script=script
        )

    assert len(commands) == 2
    assert [command[command.index("-i") + 1] for command in commands] == [
        str(path.resolve()) for path in sorted(sources)
    ]
    assert len(manifest.read_text().splitlines()) == 3


def test_annotation_rejects_missing_upstream_output(tmp_path: Path) -> None:
    source = tmp_path / "sample.region001.gbk"
    source.touch()
    script = tmp_path / "main.py"
    script.touch()

    with (
        patch("funsuite_bgc_np.corefinder.subprocess.run"),
        pytest.raises(RuntimeError, match="without creating"),
    ):
        annotate_with_corefinder(
            source,
            tmp_path / "out",
            corefinder_script=script,
            model_dir=tmp_path / "model",
        )


def test_bootstrap_downloads_source_and_model_once(tmp_path: Path) -> None:
    source = tmp_path / "source"
    model = tmp_path / "model" / "corefinder_model"

    def clone_source(command: list[str], **_: object) -> None:
        (Path(command[-1]) / "main.py").parent.mkdir(parents=True, exist_ok=True)
        (Path(command[-1]) / "main.py").touch()
        (Path(command[-1]) / "annotate.py").write_text(
            "EsmModel.from_pretrained(embedder_path, output_hidden_states=True).to(device)"
        )

    def download_model(**_: object) -> None:
        model.mkdir(parents=True, exist_ok=True)
        (model / "config.json").touch()

    with (
        patch(
            "funsuite_bgc_np.corefinder.subprocess.run", side_effect=clone_source
        ) as clone,
        patch.dict(
            sys.modules,
            {
                "huggingface_hub": SimpleNamespace(
                    disable_progress_bars=lambda: None, snapshot_download=download_model
                )
            },
        ),
    ):
        script, model_dir = bootstrap_corefinder(tmp_path)
        bootstrap_corefinder(tmp_path)

    assert script == source / "main.py"
    assert model_dir == tmp_path / "model"
    clone.assert_called_once()


def test_bootstrap_rejects_incomplete_source_directory(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "README.md").touch()

    with pytest.raises(RuntimeError, match="Incomplete CoreFinder source"):
        bootstrap_corefinder(tmp_path)


def test_bootstrap_reports_missing_huggingface_dependency(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "main.py").touch()

    with (
        patch.dict("sys.modules", {"huggingface_hub": None}),
        pytest.raises(RuntimeError, match="huggingface-hub"),
    ):
        bootstrap_corefinder(tmp_path)


def test_corefinder_dependency_check_reports_missing_modules() -> None:
    with (
        patch("funsuite_bgc_np.corefinder.importlib.util.find_spec", return_value=None),
        pytest.raises(RuntimeError, match="CoreFinder dependencies are missing"),
    ):
        verify_corefinder_dependencies()


def test_find_corefinder_inputs_prefers_antismash_candidates(tmp_path: Path) -> None:
    sample_dir = tmp_path / "sample_01"
    sample_dir.mkdir()
    (sample_dir / "sample_01_sequence.gbk").touch()

    antismash_dir = tmp_path / "results" / "antismash" / "sample_01"
    antismash_dir.mkdir(parents=True)
    r1 = antismash_dir / "sample_01.region001.gbk"
    r2 = antismash_dir / "sample_01.region002.gbk"
    r1.touch()
    r2.touch()

    inputs = find_corefinder_inputs(sample_dir, antismash_dir=antismash_dir)
    assert inputs == [r1.resolve(), r2.resolve()]


def test_annotation_exports_standard_summary_tsv_and_json(tmp_path: Path) -> None:
    import json
    import pickle

    source = tmp_path / "sample.region001.gbk"
    source.touch()
    script = tmp_path / "main.py"
    script.touch()
    output = tmp_path / "out"

    def create_mock_pkl(command: list[str], **_: object) -> None:
        destination = Path(command[command.index("-o") + 1])
        destination.mkdir(parents=True, exist_ok=True)
        pkl_path = destination / f"{source.name}_annotations.pkl"
        mock_data = {
            "product": "Polyketide",
            "gene_function": ["biosynthetic", "biosynthetic-additional", "regulatory"],
            "gene_name": ["gene_01", "gene_02", "gene_03"],
        }
        with pkl_path.open("wb") as handle:
            pickle.dump(mock_data, handle)

    with (
        patch(
            "funsuite_bgc_np.corefinder.bootstrap_corefinder",
            return_value=(script, tmp_path / "model"),
        ),
        patch(
            "funsuite_bgc_np.corefinder.subprocess.run",
            side_effect=create_mock_pkl,
        ),
    ):
        manifest = annotate_with_corefinder(source, output, corefinder_script=script)

    assert manifest.is_file()
    out_dir = manifest.parent

    # Verify summary TSV
    sample_name = source.stem.split(".region")[0]
    tsv_path = out_dir / f"{sample_name}_corefinder_summary.tsv"
    assert tsv_path.is_file()
    lines = tsv_path.read_text().splitlines()
    assert lines[0] == "sample\tregion\tproduct\tlocus_tag\tgene_function\tis_core\tis_tailoring"
    assert len(lines) == 4  # Header + 3 genes
    assert "gene_01\tbiosynthetic\tTrue\tFalse" in lines[1]
    assert "gene_02\tbiosynthetic-additional\tFalse\tTrue" in lines[2]
    assert "gene_03\tregulatory\tFalse\tFalse" in lines[3]

    # Verify summary JSON
    json_path = out_dir / f"{sample_name}_corefinder_summary.json"
    assert json_path.is_file()
    data = json.loads(json_path.read_text())
    assert "sample" in data
    region_key = source.stem.replace(".region", "_region")
    assert region_key in data["regions"]
    region_info = data["regions"][region_key]
    assert region_info["product"] == "Polyketide"
    assert region_info["core_genes"] == ["gene_01"]
    assert region_info["tailoring_genes"] == ["gene_02"]
    assert region_info["regulatory_genes"] == ["gene_03"]


def test_corefinder_tool_run_and_is_complete(tmp_path: Path) -> None:
    from funsuite_bgc_np.corefinder import CoreFinderTool

    source = tmp_path / "sample.region001.gbk"
    source.touch()
    script = tmp_path / "main.py"
    script.touch()
    output = tmp_path / "results" / "corefinder"

    def create_mock_pkl(command: list[str], **_: object) -> None:
        destination = Path(command[command.index("-o") + 1])
        destination.mkdir(parents=True, exist_ok=True)
        (destination / f"{source.name}_annotations.pkl").touch()

    tool = CoreFinderTool()
    assert tool.step == 1
    assert tool.step_name == "BGC Identification"

    with (
        patch(
            "funsuite_bgc_np.corefinder.bootstrap_corefinder",
            return_value=(script, tmp_path / "model"),
        ),
        patch(
            "funsuite_bgc_np.corefinder.subprocess.run",
            side_effect=create_mock_pkl,
        ),
    ):
        result_dir = tool.run(source, output_dir=output, corefinder_script=script)

    assert result_dir.is_dir()
    assert tool.is_complete(result_dir) is True


def test_corefinder_reuses_completed_output(tmp_path: Path) -> None:
    from funsuite_bgc_np.corefinder import (
        annotate_with_corefinder,
        is_corefinder_complete,
    )
    from funsuite_bgc_np.reporting import PipelineReporter

    out_dir = tmp_path / "results" / "sample" / "corefinder"
    out_dir.mkdir(parents=True)
    (out_dir / "manifest.tsv").write_text("input\toutput\n", encoding="utf-8")
    (out_dir / "sample_corefinder_summary.tsv").write_text("sample\n", encoding="utf-8")

    assert is_corefinder_complete(out_dir, "sample") is True

    reporter = PipelineReporter(tmp_path / "logs")
    log_file = reporter.start_tool(1, 1, 1, "CoreFinder (sample)")

    with patch("funsuite_bgc_np.corefinder.bootstrap_corefinder") as mock_boot:
        manifest = annotate_with_corefinder(
            tmp_path / "sample",
            output_dir=out_dir,
            reporter=reporter,
            log_file=log_file,
        )
        assert manifest == out_dir / "manifest.tsv"
        mock_boot.assert_not_called()

    reporter.complete_tool(1, 1, 1, "CoreFinder (sample)")
    reporter.close()

    log_content = log_file.read_text(encoding="utf-8")
    assert "Reused completed CoreFinder output:" in log_content

