import json
import os
import pickle
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import ClassVar
from unittest.mock import MagicMock, patch

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np import corefinder_driver
from funsuite_bgc_np.defaults import THREAD_ENV_VARS, available_cpus
from funsuite_bgc_np.corefinder import (
    COREFINDER_MODEL_REVISION,
    ESM_FILES,
    ESM_REPOSITORY,
    ESM_REVISION,
    MAX_CDS_PER_INPUT,
    annotate_with_corefinder,
    bootstrap_corefinder,
    corefinder_assets_dir,
    corefinder_source_commit,
    esm_snapshot_dir,
    find_corefinder_inputs,
    inspect_corefinder_input,
    locate_corefinder_assets,
    read_corefinder_predictions,
    verify_corefinder_dependencies,
)

FAKE_COMMIT = "873bd128d8defe0efbdf5eabd07101fe1f76f6f4"
UPSTREAM_ESM_LINE = (
    "EsmModel.from_pretrained(embedder_path, output_hidden_states=True).to(device)"
)


def write_genbank(
    path: Path, n_cds: int, *, locus_tags: bool = True, translations: bool = True
) -> list[str]:
    """Write a minimal GenBank with ``n_cds`` CDS features; return their locus tags."""
    features = []
    names = []
    for index in range(n_cds):
        name = f"gene_{index + 1:03d}"
        qualifiers: dict[str, list[str]] = {}
        if locus_tags:
            qualifiers["locus_tag"] = [name]
        if translations:
            qualifiers["translation"] = ["MKTAYIAKQR"]
        features.append(
            SeqFeature(
                FeatureLocation(index * 100, index * 100 + 90),
                type="CDS",
                qualifiers=qualifiers,
            )
        )
        names.append(name)
    record = SeqRecord(
        Seq("A" * (n_cds * 100 + 10)),
        id="scaffold_1",
        name="scaffold_1",
        description="",
        features=features,
    )
    record.annotations["molecule_type"] = "DNA"
    SeqIO.write(record, str(path), "genbank")
    return names


def fake_assets(
    root: Path, monkeypatch: pytest.MonkeyPatch, *, commit: str | None = FAKE_COMMIT
) -> Path:
    """Create the layout ``funsuite setup`` produces and point FUNSUITE_COREFINDER_DIR at it."""
    assets = root / "assets"
    source = assets / "source"
    source.mkdir(parents=True)
    (source / "main.py").touch()
    (source / "annotate.py").write_text(UPSTREAM_ESM_LINE)
    if commit:
        git = source / ".git"
        (git / "refs" / "heads").mkdir(parents=True)
        (git / "HEAD").write_text("ref: refs/heads/main\n")
        (git / "refs" / "heads" / "main").write_text(f"{commit}\n")
    classifier = assets / "model" / "corefinder_model"
    classifier.mkdir(parents=True)
    (classifier / "config.json").write_text("{}")
    (classifier / "pytorch_model.bin").write_bytes(b"\x00")
    snapshot = esm_snapshot_dir(assets)
    snapshot.mkdir(parents=True)
    for name in ESM_FILES:
        (snapshot / name).write_text("x")
    monkeypatch.setenv("FUNSUITE_COREFINDER_DIR", str(assets))
    return assets


def upstream_stub(override: dict | None = None, raw: bytes | None = None):
    """``subprocess.run`` side effect behaving like BGC-Finder: write ``<input>_annotations.pkl``."""
    commands: list[list[str]] = []
    environments: list[dict[str, str]] = []

    def run(command: list[str], env: dict[str, str] | None = None, **_: object) -> None:
        commands.append(command)
        environments.append(env or {})
        source = Path(command[command.index("-i") + 1])
        destination = Path(command[command.index("-o") + 1])
        destination.mkdir(parents=True, exist_ok=True)
        output = destination / f"{source.name}_annotations.pkl"
        if raw is not None:
            output.write_bytes(raw)
            return
        names = [
            feature.qualifiers["locus_tag"][0]
            for record in SeqIO.parse(str(source), "genbank")
            for feature in record.features
            if feature.type == "CDS"
        ]
        labels = ["biosynthetic", "biosynthetic-additional", "regulatory", "transport", "other"]
        preds = {
            "product": "Polyketide",
            "gene_function": [labels[index % len(labels)] for index in range(len(names))],
            "gene_name": names,
        }
        preds.update(override or {})
        with output.open("wb") as handle:
            pickle.dump(preds, handle)

    run.commands = commands  # type: ignore[attr-defined]
    run.environments = environments  # type: ignore[attr-defined]
    return run


# --------------------------------------------------------------------------- inputs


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


def test_input_at_the_position_cap_is_accepted(tmp_path: Path) -> None:
    source = tmp_path / "big.gbk"
    write_genbank(source, MAX_CDS_PER_INPUT)

    assert inspect_corefinder_input(source) == 127


def test_input_over_the_position_cap_is_rejected(tmp_path: Path) -> None:
    source = tmp_path / "huge.gbk"
    write_genbank(source, MAX_CDS_PER_INPUT + 1)

    with pytest.raises(RuntimeError, match="128 CDS, above the 127-CDS cap"):
        inspect_corefinder_input(source)


def test_input_without_locus_tag_or_translation_is_rejected(tmp_path: Path) -> None:
    no_tag = tmp_path / "no_tag.gbk"
    write_genbank(no_tag, 2, locus_tags=False)
    no_translation = tmp_path / "no_translation.gbk"
    write_genbank(no_translation, 2, translations=False)
    empty = tmp_path / "empty.gbk"
    write_genbank(empty, 0)

    with pytest.raises(RuntimeError, match="no /locus_tag"):
        inspect_corefinder_input(no_tag)
    with pytest.raises(RuntimeError, match="gene_001 of scaffold_1 has no /translation"):
        inspect_corefinder_input(no_translation)
    with pytest.raises(RuntimeError, match="no CDS feature"):
        inspect_corefinder_input(empty)


# --------------------------------------------------------------------------- assets / preflight


def test_assets_directory_uses_environment_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FUNSUITE_COREFINDER_DIR", str(tmp_path / "assets"))

    assert corefinder_assets_dir() == (tmp_path / "assets").resolve()


def test_locate_assets_reports_every_missing_piece_and_never_downloads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FUNSUITE_COREFINDER_DIR", str(tmp_path / "empty"))

    with (
        patch("funsuite_bgc_np.corefinder.run_installation") as run,
        pytest.raises(RuntimeError) as error,
    ):
        locate_corefinder_assets()

    run.assert_not_called()
    message = str(error.value)
    assert "source/main.py" in message
    assert "corefinder_model/pytorch_model.bin" in message
    assert "model.safetensors" in message
    assert ESM_REVISION in message
    assert "funsuite setup" in message


def test_locate_assets_prefers_explicit_script_and_environment_variable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assets = fake_assets(tmp_path, monkeypatch)
    elsewhere = tmp_path / "elsewhere" / "main.py"
    elsewhere.parent.mkdir()
    elsewhere.touch()

    assert locate_corefinder_assets(elsewhere).script == elsewhere.resolve()
    monkeypatch.setenv("COREFINDER_SCRIPT", str(elsewhere))
    found = locate_corefinder_assets()
    assert found.script == elsewhere.resolve()
    assert found.model_dir == assets / "model"
    assert found.esm_snapshot == esm_snapshot_dir(assets)

    with pytest.raises(RuntimeError, match="entry point not found"):
        locate_corefinder_assets(tmp_path / "nowhere" / "main.py")


def test_corefinder_dependency_check_reports_missing_modules() -> None:
    with (
        patch("importlib.util.find_spec", return_value=None),
        pytest.raises(RuntimeError, match="CoreFinder dependencies are missing") as excinfo,
    ):
        verify_corefinder_dependencies()
    # Without FUNSUITE_COREFINDER_ENV the running env was checked; the message says so (T86).
    assert "FUNSUITE_COREFINDER_ENV is not set" in str(excinfo.value)
    assert "funsuite setup --tools corefinder" in str(excinfo.value)


def test_corefinder_dependency_check_enforces_transformers_pin() -> None:
    with (
        patch("importlib.util.find_spec", return_value=MagicMock()),
        patch("funsuite_bgc_np.corefinder.distribution_version", return_value="5.16.1"),
        pytest.raises(RuntimeError, match="pinned to transformers<5"),
    ):
        verify_corefinder_dependencies()

    with (
        patch("importlib.util.find_spec", return_value=MagicMock()),
        patch("funsuite_bgc_np.corefinder.distribution_version", return_value="4.41.2"),
    ):
        verify_corefinder_dependencies()


def _fake_env(root: Path) -> Path:
    """A conda-env layout whose ``bin/python`` is not this interpreter (never executed here)."""
    python = root / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    python.chmod(0o755)
    return python


def test_dependency_check_probes_the_interpreter_of_funsuite_corefinder_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """T86: the packages and the transformers pin are checked in FUNSUITE_COREFINDER_ENV's python."""
    python = _fake_env(tmp_path / "funsuite-corefinder")
    monkeypatch.setenv("FUNSUITE_COREFINDER_ENV", str(python.parent.parent))
    probed: list[Path] = []

    def status(interpreter: Path, modules: dict[str, str]) -> dict[str, bool]:
        probed.append(interpreter)
        return {pip: True for pip in modules.values()}

    with (
        patch("funsuite_bgc_np.corefinder.module_status", side_effect=status),
        patch("funsuite_bgc_np.corefinder.distribution_version", return_value="4.41.2") as version,
    ):
        verify_corefinder_dependencies()
    assert probed == [python]
    version.assert_called_once_with(python, "transformers")

    # Strict: a variable naming a directory without an interpreter fails, never falls back.
    monkeypatch.setenv("FUNSUITE_COREFINDER_ENV", str(tmp_path / "missing-env"))
    with pytest.raises(RuntimeError, match="FUNSUITE_COREFINDER_ENV names") as excinfo:
        verify_corefinder_dependencies()
    assert "transformers" in str(excinfo.value)


def test_annotation_runs_the_driver_with_the_funsuite_corefinder_env_interpreter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """T86: from the root environment the driver runs in funsuite-corefinder, bin/ first."""
    fake_assets(tmp_path, monkeypatch)
    python = _fake_env(tmp_path / "funsuite-corefinder")
    monkeypatch.setenv("FUNSUITE_COREFINDER_ENV", str(python.parent.parent))
    monkeypatch.setenv("PYTHONPATH", "/root-env/leak")
    source = tmp_path / "sample.region001.gbk"
    write_genbank(source, 2)
    stub = upstream_stub()

    with patch("funsuite_bgc_np.corefinder.run_process", side_effect=stub):
        annotate_with_corefinder(source, tmp_path / "out")

    [command] = stub.commands
    assert command[:3] == [str(python), "-m", "funsuite_bgc_np.corefinder_driver"]
    [env] = stub.environments
    assert env["PATH"].split(os.pathsep)[0] == str(python.parent)
    assert "PYTHONPATH" not in env
    assert env["HF_HUB_OFFLINE"] == "1" and env["TRANSFORMERS_OFFLINE"] == "1"
    # T100: torch/OpenMP/BLAS run with the job's allocation, every available CPU when none is given
    assert {env[name] for name in THREAD_ENV_VARS} == {str(available_cpus())}

    stub = upstream_stub()
    with patch("funsuite_bgc_np.corefinder.run_process", side_effect=stub):
        annotate_with_corefinder(source, tmp_path / "out3", threads=3)
    [env] = stub.environments
    assert {env[name] for name in THREAD_ENV_VARS} == {"3"}


def test_source_commit_is_read_without_git(tmp_path: Path) -> None:
    git = tmp_path / "checkout" / ".git"
    (git / "refs" / "heads").mkdir(parents=True)
    (git / "HEAD").write_text("ref: refs/heads/main\n")
    (git / "refs" / "heads" / "main").write_text(f"{FAKE_COMMIT}\n")
    assert corefinder_source_commit(tmp_path / "checkout") == FAKE_COMMIT

    (git / "refs" / "heads" / "main").unlink()
    (git / "packed-refs").write_text(f"# pack-refs\n{FAKE_COMMIT} refs/heads/main\n")
    assert corefinder_source_commit(tmp_path / "checkout") == FAKE_COMMIT

    (git / "HEAD").write_text(f"{FAKE_COMMIT}\n")
    assert corefinder_source_commit(tmp_path / "checkout") == FAKE_COMMIT

    assert corefinder_source_commit(tmp_path / "no-checkout") is None


# --------------------------------------------------------------------------- annotation


def test_annotation_runs_the_driver_offline_and_records_provenance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assets = fake_assets(tmp_path, monkeypatch)
    # scikit-learn exports KMP_DUPLICATE_LIB_OK=True at import (macOS libomp guard); a test
    # that imported it earlier in this process would otherwise leak into the driver's
    # setdefault below and change the asserted value (test isolation, not driver behaviour).
    monkeypatch.delenv("KMP_DUPLICATE_LIB_OK", raising=False)
    source = tmp_path / "sample.region001.gbk"
    names = write_genbank(source, 3)
    output = tmp_path / "out"
    stub = upstream_stub()

    with patch("funsuite_bgc_np.corefinder.run_process", side_effect=stub):
        manifest = annotate_with_corefinder(source, output)

    out_dir = manifest.parent
    assert manifest == (out_dir / "manifest.tsv").resolve()
    assert manifest.read_text() == (
        "input_genbank\tannotation_pickle\n"
        f"{source.resolve()}\t{(out_dir / f'{source.name}_annotations.pkl').resolve()}\n"
    )
    [command] = stub.commands
    assert command[:5] == [
        sys.executable,
        "-m",
        "funsuite_bgc_np.corefinder_driver",
        str(assets / "source"),
        "annotate",
    ]
    assert command[5:15] == [
        "-i",
        str(source.resolve()),
        "-o",
        str(out_dir.resolve()),
        "-m",
        str(assets / "model"),
        "-p",
        str(out_dir.resolve()),
        "-of",
        str(source.resolve()),
    ]
    assert command[-2:] == ["-gf", str(out_dir.resolve())]
    [env] = stub.environments
    assert env["HF_HOME"] == str(assets / "huggingface")
    assert env["HF_HUB_OFFLINE"] == "1"
    assert env["TRANSFORMERS_OFFLINE"] == "1"
    assert env["KMP_DUPLICATE_LIB_OK"] == "TRUE"
    # the upstream checkout is not rewritten any more
    assert (assets / "source" / "annotate.py").read_text() == UPSTREAM_ESM_LINE

    summary = json.loads((out_dir / "sample_corefinder_summary.json").read_text())
    assert summary["method"] == f"upstream:bgc-finder@{FAKE_COMMIT}"
    assert summary["source_commit"] == FAKE_COMMIT
    assert summary["model_repository"] == "KangHuggingface/BGC-Finder"
    assert summary["model_revision"] == COREFINDER_MODEL_REVISION
    assert summary["esm_repository"] == ESM_REPOSITORY
    assert summary["esm_revision"] == ESM_REVISION
    assert summary["max_cds_per_input"] == 127
    region = summary["regions"]["sample_region001"]
    assert region["product"] == "Polyketide"
    assert region["cds_count"] == 3
    assert region["core_genes"] == [names[0]]
    assert region["tailoring_genes"] == [names[1]]
    assert region["regulatory_genes"] == [names[2]]

    lines = (out_dir / "sample_corefinder_summary.tsv").read_text().splitlines()
    assert lines[0] == "sample\tregion\tproduct\tlocus_tag\tgene_function\tis_core\tis_tailoring"
    assert lines[1:] == [
        f"sample\tsample_region001\tPolyketide\t{names[0]}\tbiosynthetic\tTrue\tFalse",
        f"sample\tsample_region001\tPolyketide\t{names[1]}\tbiosynthetic-additional\tFalse\tTrue",
        f"sample\tsample_region001\tPolyketide\t{names[2]}\tregulatory\tFalse\tFalse",
    ]


def test_annotation_records_unknown_commit_for_a_checkout_without_git(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_assets(tmp_path, monkeypatch, commit=None)
    source = tmp_path / "sample.region001.gbk"
    write_genbank(source, 1)

    with patch("funsuite_bgc_np.corefinder.run_process", side_effect=upstream_stub()):
        manifest = annotate_with_corefinder(source, tmp_path / "out")

    summary = json.loads((manifest.parent / "sample_corefinder_summary.json").read_text())
    assert summary["method"] == "upstream:bgc-finder@unknown"
    assert summary["source_commit"] is None


def test_annotation_uses_the_explicit_sample_name_for_the_summary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_assets(tmp_path, monkeypatch)
    clusters = tmp_path / "SAMPLE_X" / "consolidated" / "clusters"
    clusters.mkdir(parents=True)
    write_genbank(clusters / "SAMPLE_X_BGC001.gbk", 2)

    with patch("funsuite_bgc_np.corefinder.run_process", side_effect=upstream_stub()):
        manifest = annotate_with_corefinder(
            clusters, tmp_path / "SAMPLE_X" / "corefinder", sample_name="SAMPLE_X"
        )

    assert (manifest.parent / "SAMPLE_X_corefinder_summary.tsv").is_file()
    assert (manifest.parent / "SAMPLE_X_corefinder_summary.json").is_file()


def test_annotation_processes_region_files_in_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_assets(tmp_path, monkeypatch)
    source_dir = tmp_path / "regions"
    source_dir.mkdir()
    sources = [source_dir / "sample.region002.gbk", source_dir / "sample.region001.gbk"]
    for source in sources:
        write_genbank(source, 2)
    stub = upstream_stub()

    with patch("funsuite_bgc_np.corefinder.run_process", side_effect=stub):
        manifest = annotate_with_corefinder(source_dir, tmp_path / "out")

    assert [command[command.index("-i") + 1] for command in stub.commands] == [
        str(path.resolve()) for path in sorted(sources)
    ]
    assert len(manifest.read_text().splitlines()) == 3


def test_annotation_rejects_missing_upstream_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_assets(tmp_path, monkeypatch)
    source = tmp_path / "sample.region001.gbk"
    write_genbank(source, 1)

    with (
        patch("funsuite_bgc_np.corefinder.run_process"),
        pytest.raises(RuntimeError, match="without creating"),
    ):
        annotate_with_corefinder(source, tmp_path / "out")


@pytest.mark.parametrize(
    ("stub", "message"),
    [
        (upstream_stub(raw=b"not a pickle"), "not a readable pickle"),
        (upstream_stub(override={"product": "Unknown"}), "not one of the upstream labels"),
        (upstream_stub(override={"gene_function": ["biosynthetic"]}), "1 gene_function label\\(s\\) for 2 gene_name"),
        (upstream_stub(override={"gene_name": ["a", "b", "c"], "gene_function": ["other"] * 3}), "3 gene_name\\(s\\) for the 2 CDS"),
        (upstream_stub(override={"gene_function": ["core", "other"]}), "outside the upstream vocabulary: core"),
    ],
)
def test_annotation_rejects_outputs_outside_the_upstream_contract(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stub, message: str
) -> None:
    fake_assets(tmp_path, monkeypatch)
    source = tmp_path / "sample.region001.gbk"
    write_genbank(source, 2)

    with (
        patch("funsuite_bgc_np.corefinder.run_process", side_effect=stub),
        pytest.raises(RuntimeError, match=message),
    ):
        annotate_with_corefinder(source, tmp_path / "out")
    assert not list((tmp_path / "out").rglob("*_corefinder_summary.json"))


def test_read_predictions_rejects_non_dict_payloads(tmp_path: Path) -> None:
    pkl = tmp_path / "x.pkl"
    with pkl.open("wb") as handle:
        pickle.dump(["not", "a", "dict"], handle)

    with pytest.raises(RuntimeError, match="expected a dict"):
        read_corefinder_predictions(pkl)
    with pytest.raises(RuntimeError, match="without creating"):
        read_corefinder_predictions(tmp_path / "missing.pkl")


def test_annotation_rejects_oversized_input_before_running_upstream(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_assets(tmp_path, monkeypatch)
    source = tmp_path / "sample.region001.gbk"
    write_genbank(source, MAX_CDS_PER_INPUT + 1)

    with (
        patch("funsuite_bgc_np.corefinder.run_process") as run,
        pytest.raises(RuntimeError, match="127-CDS cap"),
    ):
        annotate_with_corefinder(source, tmp_path / "out")
    run.assert_not_called()


def test_annotation_fails_loudly_when_assets_are_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FUNSUITE_COREFINDER_DIR", str(tmp_path / "nothing"))
    source = tmp_path / "sample.region001.gbk"
    write_genbank(source, 1)

    with (
        patch("funsuite_bgc_np.corefinder.run_process") as run,
        pytest.raises(RuntimeError, match="funsuite setup"),
    ):
        annotate_with_corefinder(source, tmp_path / "out")
    run.assert_not_called()


# --------------------------------------------------------------------------- bootstrap


def test_bootstrap_downloads_source_model_and_esm_once(tmp_path: Path) -> None:
    source = tmp_path / "source"
    downloads: list[dict[str, object]] = []

    def clone_source(command: list[str], **_: object) -> None:
        destination = Path(command[-1])
        destination.mkdir(parents=True, exist_ok=True)
        (destination / "main.py").touch()
        (destination / "annotate.py").write_text(UPSTREAM_ESM_LINE)

    def download(**kwargs: object) -> None:
        downloads.append(kwargs)
        if kwargs["repo_id"] == ESM_REPOSITORY:
            snapshot = (
                Path(str(kwargs["cache_dir"]))
                / "models--facebook--esm2_t33_650M_UR50D"
                / "snapshots"
                / str(kwargs["revision"])
            )
            snapshot.mkdir(parents=True, exist_ok=True)
            for name in kwargs["allow_patterns"]:  # type: ignore[union-attr]
                (snapshot / str(name)).write_text("x")
        else:
            local_dir = Path(str(kwargs["local_dir"]))
            local_dir.mkdir(parents=True, exist_ok=True)
            for name in kwargs["allow_patterns"]:  # type: ignore[union-attr]
                (local_dir / str(name)).write_text("x")

    with (
        patch(
            "funsuite_bgc_np.corefinder.run_installation", side_effect=clone_source
        ) as clone,
        patch.dict(
            sys.modules,
            {
                "huggingface_hub": SimpleNamespace(
                    disable_progress_bars=lambda: None, snapshot_download=download
                )
            },
        ),
    ):
        script, model_dir = bootstrap_corefinder(tmp_path)
        bootstrap_corefinder(tmp_path)

    assert script == source / "main.py"
    assert model_dir == tmp_path / "model"
    clone.assert_called_once()
    assert [d["repo_id"] for d in downloads] == ["KangHuggingface/BGC-Finder", ESM_REPOSITORY]
    model_call, esm_call = downloads
    assert model_call["revision"] == COREFINDER_MODEL_REVISION
    assert model_call["local_dir"] == str(tmp_path / "model" / "corefinder_model")
    assert model_call["allow_patterns"] == ["config.json", "pytorch_model.bin"]
    assert esm_call["revision"] == ESM_REVISION
    assert esm_call["cache_dir"] == str(tmp_path / "huggingface" / "hub")
    assert esm_call["allow_patterns"] == list(ESM_FILES)
    # the checkout is left as cloned: no in-place patch of annotate.py
    assert (source / "annotate.py").read_text() == UPSTREAM_ESM_LINE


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


# --------------------------------------------------------------------------- tool wrapper


def test_corefinder_tool_run_and_is_complete(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from funsuite_bgc_np.corefinder import CoreFinderTool

    fake_assets(tmp_path, monkeypatch)
    source = tmp_path / "sample.region001.gbk"
    write_genbank(source, 2)
    output = tmp_path / "results" / "corefinder"

    tool = CoreFinderTool()
    assert tool.step == "bgc_mining"
    assert tool.step_name == "BGC Identification"

    with patch("funsuite_bgc_np.corefinder.run_process", side_effect=upstream_stub()):
        result_dir = tool.run(source, output_dir=output)

    assert result_dir.is_dir()
    assert tool.is_complete(result_dir) is True


def test_is_corefinder_complete_reads_file_names_only(tmp_path: Path) -> None:
    from funsuite_bgc_np.corefinder import is_corefinder_complete

    out_dir = tmp_path / "results" / "sample" / "corefinder"
    out_dir.mkdir(parents=True)
    assert is_corefinder_complete(out_dir, "sample") is False
    (out_dir / "manifest.tsv").write_text("input\toutput\n", encoding="utf-8")
    (out_dir / "sample_corefinder_summary.tsv").write_text("sample\n", encoding="utf-8")
    assert is_corefinder_complete(out_dir, "sample") is True


class TestRunRecordReuse:
    """T105: a completed run is reused only when its summary records the same run (GenBank files
    read by name and SHA-256, BGC-Finder commit, classifier and ESM-2 revisions), never because
    its manifest and summary files exist."""

    @pytest.fixture
    def region(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
        fake_assets(tmp_path, monkeypatch)
        sample = tmp_path / "results" / "sample"
        sample.mkdir(parents=True)
        source = sample / "sample.region001.gbk"
        write_genbank(source, 3)
        return source

    @staticmethod
    def _annotate(source: Path, stub, **kwargs) -> Path:
        with patch("funsuite_bgc_np.corefinder.run_process", side_effect=stub):
            return annotate_with_corefinder(source, source.parent, sample_name="sample", **kwargs)

    def test_the_summary_records_what_the_run_read(self, region: Path) -> None:
        from funsuite_bgc_np.corefinder import COREFINDER_REUSE_FIELDS, _sha256_file

        manifest = self._annotate(region, upstream_stub())
        run = json.loads((manifest.parent / "sample_corefinder_summary.json").read_text())["run"]
        assert set(COREFINDER_REUSE_FIELDS) <= set(run)
        assert run["inputs"] == [{"genbank": region.name, "sha256": _sha256_file(region)}]
        assert run["method"] == f"upstream:bgc-finder@{FAKE_COMMIT}"
        assert (run["model_revision"], run["esm_revision"]) == (COREFINDER_MODEL_REVISION, ESM_REVISION)

    def test_a_run_of_the_same_inputs_is_reused(self, region: Path, tmp_path: Path) -> None:
        from funsuite_bgc_np.reporting import PipelineReporter

        first = upstream_stub()
        manifest = self._annotate(region, first)
        before = {p.name: p.stat().st_mtime_ns for p in manifest.parent.iterdir()}

        reporter = PipelineReporter(tmp_path / "logs")
        log_file = reporter.start_tool("bgc_mining", 1, 1, "CoreFinder (sample)")
        again = upstream_stub()
        assert self._annotate(region, again, reporter=reporter, log_file=log_file) == manifest
        reporter.complete_tool("bgc_mining", 1, 1, "CoreFinder (sample)")
        reporter.close()

        assert (len(first.commands), len(again.commands)) == (1, 0)
        assert {p.name: p.stat().st_mtime_ns for p in manifest.parent.iterdir()} == before
        assert "Reused completed CoreFinder output:" in log_file.read_text(encoding="utf-8")

    def test_a_run_of_other_inputs_runs_again_with_the_reason(self, region: Path, caplog) -> None:
        manifest = self._annotate(region, upstream_stub())
        write_genbank(region, 4)  # the same file name, other content

        again = upstream_stub()
        with caplog.at_level("WARNING", logger="funsuite_bgc_np.corefinder"):
            self._annotate(region, again)
        assert len(again.commands) == 1
        assert (
            "its run differs in inputs (it read 1 GenBank file(s), 0 of them identical to the 1 read here)"
            in caplog.text
        )
        summary = json.loads((manifest.parent / "sample_corefinder_summary.json").read_text())
        assert summary["regions"]["sample_region001"]["cds_count"] == 4

    def test_a_run_written_before_t105_is_not_reused(self, region: Path, caplog) -> None:
        manifest = self._annotate(region, upstream_stub())
        summary_path = manifest.parent / "sample_corefinder_summary.json"
        legacy = json.loads(summary_path.read_text())
        del legacy["run"]
        summary_path.write_text(json.dumps(legacy))

        again = upstream_stub()
        with caplog.at_level("WARNING", logger="funsuite_bgc_np.corefinder"):
            self._annotate(region, again)
        assert len(again.commands) == 1
        assert "it records no run (written by an earlier version)" in caplog.text
        assert "run" in json.loads(summary_path.read_text())

    def test_another_classifier_is_not_reused(self, region: Path, tmp_path: Path) -> None:
        from funsuite_bgc_np.corefinder import (
            corefinder_run_record,
            locate_corefinder_assets,
            reusable_corefinder_run,
        )

        manifest = self._annotate(region, upstream_stub())
        custom = tmp_path / "custom_model"
        (custom / "corefinder_model").mkdir(parents=True)
        for name in ("config.json", "pytorch_model.bin"):
            (custom / "corefinder_model" / name).write_text("x")
        record = corefinder_run_record([region], locate_corefinder_assets(model_dir=custom))
        summary, why = reusable_corefinder_run(manifest.parent, "sample", record)
        assert summary is None and why == "its run differs in model_revision, model_dir"

    def test_reuse_can_be_turned_off(self, region: Path) -> None:
        self._annotate(region, upstream_stub())
        again = upstream_stub()
        self._annotate(region, again, reuse_completed=False)
        assert len(again.commands) == 1


def test_cli_on_a_consolidated_sample_writes_only_its_own_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """T105: `funsuite corefinder results/<sample>` (what the corefinder_annotation rule runs)
    annotates the sample's antiSMASH regions into results/<sample>/corefinder/ also when the
    sample holds a consolidation, whose consolidated/ it leaves as it was; it used to run the
    whole consolidation again (BiG-SCAPE, MIBiG and CoreFinder) into consolidated/."""
    from funsuite_bgc_np import cli
    from funsuite_bgc_np.reporting import PipelineReporter

    fake_assets(tmp_path, monkeypatch)
    monkeypatch.setattr(cli, "ensure_tool_ready", lambda *a, **k: None)
    monkeypatch.setattr(cli, "prepare_corefinder", lambda *a, **k: None)
    stub = upstream_stub()
    monkeypatch.setattr(PipelineReporter, "run_command", lambda self, command, **kw: stub(command, **kw))
    sample = tmp_path / "results" / "sample"
    (sample / "antismash").mkdir(parents=True)
    write_genbank(sample / "antismash" / "sample.region001.gbk", 2)
    consolidated = sample / "consolidated"
    (consolidated / "clusters").mkdir(parents=True)
    (consolidated / "fungi_bgc_consolidated.json").write_text("{}")
    write_genbank(consolidated / "clusters" / "BGC_001_scaffold_1.gbk", 3)
    before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in consolidated.rglob("*") if p.is_file()}

    argv = ["corefinder", str(sample), "--output-dir", str(tmp_path / "results")]
    assert cli.main([*argv, "--log-dir", str(tmp_path / "logs")]) == 0

    assert [Path(c[c.index("-i") + 1]).name for c in stub.commands] == ["sample.region001.gbk"]
    summary = json.loads((sample / "corefinder" / "sample_corefinder_summary.json").read_text())
    assert [item["genbank"] for item in summary["run"]["inputs"]] == ["sample.region001.gbk"]
    assert {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in consolidated.rglob("*") if p.is_file()} == before
    assert not (consolidated / "corefinder").exists()


# --------------------------------------------------------------------------- driver


def test_loading_report_errors_flag_every_deviation() -> None:
    info = {
        "missing_keys": ["esm.pooler.dense.weight"],
        "unexpected_keys": ["lm_head.bias", "esm.extra.weight"],
        "mismatched_keys": [("classifier.weight", (12, 1280), (7, 1280))],
        "error_msgs": [],
    }
    errors = corefinder_driver.loading_report_errors("EsmModel", info, ("lm_head.",))
    assert len(errors) == 3
    assert "randomly initialised: esm.pooler.dense.weight" in errors[0]
    assert "not consumed by the network: esm.extra.weight" in errors[1]
    assert "lm_head.bias" not in errors[1]
    assert "shape mismatch: classifier.weight" in errors[2]

    clean = {"missing_keys": [], "unexpected_keys": ["lm_head.bias"], "mismatched_keys": []}
    assert corefinder_driver.loading_report_errors("EsmModel", clean, ("lm_head.",)) == []
    assert corefinder_driver.loading_report_errors("Roberta", clean) == [
        "Roberta: 1 checkpoint weight(s) not consumed by the network: lm_head.bias"
    ]
    with pytest.raises(RuntimeError, match="executed network would not equal"):
        corefinder_driver.check_loading_report("Roberta", clean)


def _fake_loader(info: dict) -> type:
    class Fake:
        calls: ClassVar[list[tuple[str, dict]]] = []
        report = info

        @classmethod
        def from_pretrained(cls, name: str, *args: object, **kwargs: object):
            cls.calls.append((name, dict(kwargs)))
            model = SimpleNamespace(name=name)
            if kwargs.get("output_loading_info"):
                return model, cls.report
            return model

    return Fake


def test_strict_loading_injects_kwargs_and_checks_reports() -> None:
    esm = _fake_loader({"missing_keys": [], "unexpected_keys": ["lm_head.bias"], "mismatched_keys": []})
    tokenizer = _fake_loader({})
    classifier = _fake_loader({"missing_keys": [], "unexpected_keys": [], "mismatched_keys": []})
    corefinder_driver.install_strict_loading((esm, tokenizer, classifier), esm_revision="abc123")
    corefinder_driver.install_strict_loading((esm, tokenizer, classifier), esm_revision="abc123")

    model = esm.from_pretrained("facebook/esm2_t33_650M_UR50D", output_hidden_states=True)
    assert model.name == "facebook/esm2_t33_650M_UR50D"
    [(_, kwargs)] = esm.calls
    assert kwargs == {
        "output_hidden_states": True,
        "add_pooling_layer": False,
        "revision": "abc123",
        "output_loading_info": True,
    }

    tokenizer.from_pretrained("facebook/esm2_t33_650M_UR50D")
    assert tokenizer.calls == [("facebook/esm2_t33_650M_UR50D", {"revision": "abc123"})]

    classifier.from_pretrained("/model/corefinder_model")
    assert classifier.calls[-1][1] == {"output_loading_info": True}

    classifier.report = {"missing_keys": ["classifier.bias"], "unexpected_keys": [], "mismatched_keys": []}
    with pytest.raises(RuntimeError, match="classifier.bias"):
        classifier.from_pretrained("/model/corefinder_model")


def test_driver_main_runs_upstream_with_strict_loading(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    (source_dir / "main.py").write_text(
        "import json, sys\n"
        "def main():\n"
        "    open('argv.json', 'w').write(json.dumps(sys.argv))\n"
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.delitem(sys.modules, "main", raising=False)
    installed: list[bool] = []
    monkeypatch.setattr(corefinder_driver, "install_strict_loading", lambda: installed.append(True))

    code = corefinder_driver.main([str(source_dir), "annotate", "-i", "in.gbk", "-o", "out"])

    assert code == 0
    assert installed == [True]
    assert json.loads((tmp_path / "argv.json").read_text()) == [
        str(source_dir / "main.py"), "annotate", "-i", "in.gbk", "-o", "out"
    ]
    monkeypatch.delitem(sys.modules, "main", raising=False)
    sys.path.remove(str(source_dir))

    assert corefinder_driver.main([]) == 2
    assert corefinder_driver.main([str(tmp_path / "missing")]) == 2
