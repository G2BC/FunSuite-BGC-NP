"""Tests for f-BGM integration."""

import csv
import hashlib
import io
import os
import shutil
import subprocess
import zipfile
from pathlib import Path
from unittest.mock import patch

import pytest

import funsuite_bgc_np.fbgm as fbgm_module
from funsuite_bgc_np.defaults import available_cpus
from funsuite_bgc_np.consolidation.parsers.fbgm import (
    FBGM_CSV_COLUMNS,
    FBGM_NO_BGC_MESSAGE,
    FBGMParser,
    latest_fbgm_run_dir,
)
from funsuite_bgc_np.fbgm import (
    FBGM_COMMIT,
    FBGM_ESM_FILES,
    FBGM_ESM_MODEL,
    FBGM_EXTERNAL_FILES,
    FBGM_MODEL_FILES,
    FBGMTool,
    _download_and_extract_figshare_zip,
    _find_augustus_config_path,
    _link_latest_result,
    _patch_fbgm_compat,
    _pending_fbgm_patches,
    bootstrap_fbgm,
    fbgm_asset_problems,
    fbgm_assets_dir,
    fbgm_esm_problems,
    fetch_fbgm_esm,
    find_fbgm_script,
    is_fbgm_complete,
    run_fbgm,
    verify_fbgm_dependencies,
)

#: One row shaped like the real f-BGM 1d5430b output on Af293 chromosome 1 (numpy 2 repr
#: for the core-enzyme labels, Pfam names in pfam_description).
ROW = [
    "BGC_1",
    "NC_007194.1",
    "1201",
    "9800",
    "3",
    "['g1', 'g2', 'g3']",
    "{'g2': [np.str_('PKS')]}",
    "{'g1': ['MFS_1'], 'g2': ['ketoacyl-synt', 'Ketoacyl-synt_C', 'Acyl_transf_1']}",
    "0.9412",
    "0.9987",
]

UPSTREAM_PRECHECK = (
    "def checkFASTAFile(file,sequence_type):\n"
    "    set_alphabet_nucleotide={'A','C','G','T','a','c','g','t','N'}\n"
    "def checkGenBankFile(file):\n"
    "    set_alphabet_nucleotide={'A','C','G','T','a','c','g','t','N'}\n"
)
UPSTREAM_PFAM = (
    "        for hits in hmmscan(l_query_record,target,E=e_threshold,cpus=n_thread):\n"
    + fbgm_module._PYHMMER_OLD
    + "\n                evalue=hit.evalue\n"
)


@pytest.fixture(autouse=True)
def _esm_weights_present(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """The 593 MB ESM-2 weights are not in a unit test's hermetic home: the run and pre-flight tests see them as installed.

    The tests of the check itself (``test_esm_*``) use the real function with files of the pinned sizes in a temporary hub cache.
    """
    if request.node.name.startswith("test_esm_"):
        return
    monkeypatch.setattr(fbgm_module, "fbgm_esm_problems", lambda *_a, **_k: [])


def touch_files(folder: Path, *names: str) -> None:
    for name in names:
        (folder / name).touch()


def write_run(tool_dir: Path, stamp: str, rows: list[list[str]] | None = None, header=None) -> Path:
    """A prediction_result/<stamp>/ run; rows=None leaves it without putative_BGC.csv."""
    run_dir = tool_dir / "prediction_result" / stamp
    (run_dir / "putative_BGC_detail").mkdir(parents=True, exist_ok=True)
    if rows is not None:
        with (run_dir / "putative_BGC.csv").open("w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(header or FBGM_CSV_COLUMNS)
            writer.writerows(rows)
    return run_dir


def make_source(source_dir: Path) -> Path:
    """A pinned-looking f-BGM checkout with upstream text and Figshare files beside it."""
    (source_dir / "src" / "input_processing").mkdir(parents=True)
    (source_dir / "f-bgm.py").touch()
    (source_dir / "src" / "input_processing" / "precheck.py").write_text(UPSTREAM_PRECHECK)
    (source_dir / "src" / "input_processing" / "generate_pfam_annotation.py").write_text(
        UPSTREAM_PFAM
    )
    model = source_dir / "model" / "f-BGM"
    model.mkdir(parents=True)
    touch_files(model, *FBGM_MODEL_FILES)
    for index in range(16):
        (model / str(index)).mkdir()
    external = source_dir / "external_file"
    external.mkdir()
    touch_files(external, *FBGM_EXTERNAL_FILES)
    return source_dir / "f-bgm.py"


def fake_fbgm(stdout: str = "", write_csv: bool = True, stamp: str = "1790000000"):
    """subprocess.run stand-in for f-bgm.py: writes one timestamped run, exits 0."""

    def run(command: list[str], **_: object) -> subprocess.CompletedProcess:
        out = Path(command[command.index("-p") + 1])
        write_run(out, stamp, [ROW] if write_csv else None)
        return subprocess.CompletedProcess(command, 0, stdout=stdout, stderr="")

    return run


# ---------------------------------------------------------------------------------------------
# Locating the script: no runtime clone
# ---------------------------------------------------------------------------------------------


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


def test_find_fbgm_script_never_clones(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FUNSUITE_FBGM_DIR", str(tmp_path / "empty"))
    monkeypatch.delenv("FBGM_SCRIPT", raising=False)
    with (
        patch("funsuite_bgc_np.fbgm.subprocess.run") as run,
        pytest.raises(RuntimeError, match="funsuite setup"),
    ):
        find_fbgm_script()
    run.assert_not_called()
    assert not (tmp_path / "empty" / "source").exists()


def test_find_fbgm_script_rejects_missing_explicit_path(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="does not exist"):
        find_fbgm_script(tmp_path / "nowhere" / "f-bgm.py")


# ---------------------------------------------------------------------------------------------
# Newest-run semantics
# ---------------------------------------------------------------------------------------------


def test_is_fbgm_complete_reads_only_the_newest_run(tmp_path: Path) -> None:
    assert not is_fbgm_complete(tmp_path)
    write_run(tmp_path, "1700000000", [ROW])
    assert is_fbgm_complete(tmp_path)
    # A newer run that failed (upstream exits 0) must not be masked by the older CSV.
    write_run(tmp_path, "1800000000", None)
    assert not is_fbgm_complete(tmp_path)
    # Numeric, not lexicographic, order; non-numeric entries are not runs.
    write_run(tmp_path, "999999999", [ROW])
    (tmp_path / "prediction_result" / "notes").mkdir()
    assert latest_fbgm_run_dir(tmp_path).name == "1800000000"


# ---------------------------------------------------------------------------------------------
# run_fbgm
# ---------------------------------------------------------------------------------------------


def test_run_fbgm_never_opens_a_browser(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """T654: f-BGM's Bokeh charts opened in the user's browser for every contig with a putative BGC; its process runs with BOKEH_BROWSER=none,
    whatever the caller's environment says."""
    monkeypatch.setenv("BOKEH_BROWSER", "safari")
    touch_files(tmp_path, "sample.gbff")
    script = tmp_path / "f-bgm.py"
    script.touch()
    with patch("funsuite_bgc_np.fbgm.run_process", side_effect=fake_fbgm()) as run:
        run_fbgm(tmp_path, output_dir=tmp_path / "results", fbgm_script=script, threads=2)
    assert run.call_args.kwargs["env"]["BOKEH_BROWSER"] == "none"


def test_run_fbgm_constructs_genbank_command(tmp_path: Path) -> None:
    touch_files(tmp_path, "sample.gbff")
    script = tmp_path / "f-bgm.py"
    script.touch()
    output_dir = tmp_path / "results"

    with patch("funsuite_bgc_np.fbgm.run_process", side_effect=fake_fbgm()) as run:
        result = run_fbgm(tmp_path, output_dir=output_dir, fbgm_script=script, threads=6)

    assert result == (output_dir / tmp_path.name / "fbgm").resolve()
    cmd = run.call_args.args[0]
    assert cmd[1] == str(script.resolve())
    assert cmd[cmd.index("-s") + 1] == str((tmp_path / "sample.gbff").resolve())
    assert "-a" not in cmd
    assert cmd[cmd.index("--pred_score_top_ratio") + 1] == "0.01"
    assert cmd[cmd.index("--n_thread_hmmer") + 1] == "6"
    assert cmd[cmd.index("--n_thread_augustus") + 1] == "6"


def test_run_fbgm_constructs_fasta_gff_command(tmp_path: Path) -> None:
    touch_files(tmp_path, "sample.fna", "sample.gff3")
    script = tmp_path / "f-bgm.py"
    script.touch()
    output_dir = tmp_path / "results"

    with patch("funsuite_bgc_np.fbgm.run_process", side_effect=fake_fbgm()) as run:
        result = run_fbgm(
            tmp_path,
            output_dir=output_dir,
            fbgm_script=script,
            pred_score_threshold=0.85,
            n_submodel=8,
        )

    assert result == (output_dir / tmp_path.name / "fbgm").resolve()
    cmd = run.call_args.args[0]
    assert cmd[cmd.index("-s") + 1] == str((tmp_path / "sample.fna").resolve())
    assert cmd[cmd.index("-a") + 1] == str((tmp_path / "sample.gff3").resolve())
    assert cmd[cmd.index("--pred_score_threshold") + 1] == "0.85"
    assert "--pred_score_top_ratio" not in cmd
    assert cmd[cmd.index("--n_submodel") + 1] == "8"
    # No thread count given: every available CPU (T100), for HMMER and AUGUSTUS alike.
    assert cmd[cmd.index("--n_thread_hmmer") + 1] == str(available_cpus())
    assert cmd[cmd.index("--n_thread_augustus") + 1] == str(available_cpus())


def test_run_fbgm_rejects_suffix_upstream_refuses(tmp_path: Path) -> None:
    # resolve_genome_inputs accepts .genbank; f-bgm.py only gbk/gb/gbff (src/static.py).
    touch_files(tmp_path, "sample.genbank")
    script = tmp_path / "f-bgm.py"
    script.touch()
    with (
        patch("funsuite_bgc_np.fbgm.subprocess.run") as run,
        pytest.raises(ValueError, match="does not accept sample.genbank"),
    ):
        run_fbgm(tmp_path, output_dir=tmp_path / "results", fbgm_script=script)
    run.assert_not_called()


def test_run_fbgm_leaves_what_its_pre_flight_verified_beside_the_manifest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """T748: under Snakemake the consolidating process cannot see f-BGM's pre-flight, so the run that verified it writes the record next to its results (and only that run)."""
    from funsuite_bgc_np import toolchain

    def run(workdir: Path) -> Path:
        workdir.mkdir()
        touch_files(workdir, "sample.gbk")
        script = workdir / "f-bgm.py"
        script.touch()
        with (
            patch("funsuite_bgc_np.fbgm.run_process", side_effect=fake_fbgm(stamp="1790000000")),
            patch("funsuite_bgc_np.fbgm.fbgm_source_commit", return_value=FBGM_COMMIT),
        ):
            run_fbgm(workdir, output_dir=workdir / "results", fbgm_script=script, threads=1)
        return (workdir / "results" / workdir.name / "fbgm").resolve()

    unverified = run(tmp_path / "unverified")  # this process verified nothing
    assert (unverified / "fbgm_manifest.json").is_file() and not (unverified / toolchain.TOOL_RECORD_FILE).exists()
    entry = {"tool": "fbgm", "environments": [{"variable": "FUNSUITE_FBGM_ENV", "prefix": "/envs/funsuite-fbgm", "spec_sha256": "f" * 64, "spec_file": None}], "databases": [], "versions": None}
    monkeypatch.setitem(toolchain._verified, "fbgm", entry)
    verified = run(tmp_path / "verified")
    assert toolchain.read_tool_record(verified) == entry


def test_run_fbgm_writes_manifest_and_links_newest_run(tmp_path: Path) -> None:
    touch_files(tmp_path, "sample.gbk")
    script = tmp_path / "f-bgm.py"
    script.touch()
    output_dir = tmp_path / "results"
    sample_out = (output_dir / tmp_path.name / "fbgm").resolve()
    # An older, failed run is left behind by upstream; the new run is newer.
    write_run(sample_out, "1700000000", None)

    with (
        patch("funsuite_bgc_np.fbgm.run_process", side_effect=fake_fbgm(stamp="1790000000")),
        patch("funsuite_bgc_np.fbgm.fbgm_source_commit", return_value=FBGM_COMMIT),
    ):
        run_fbgm(tmp_path, output_dir=output_dir, fbgm_script=script, threads=3)

    import json

    manifest = json.loads((sample_out / "fbgm_manifest.json").read_text())
    assert manifest["tool"] == "f-bgm"
    assert manifest["source_commit"] == FBGM_COMMIT
    assert manifest["run_dir"] == "prediction_result/1790000000"
    assert manifest["parameters"]["n_thread_hmmer"] == 3
    assert manifest["putative_bgc_count"] == 1
    assert manifest["figshare_md5"]["model.zip"] == "845fc143111f71503a3e7e3f8e2cc499"
    top = sample_out / "putative_BGC.csv"
    assert top.resolve() == (sample_out / "prediction_result" / "1790000000" / "putative_BGC.csv")
    # Relative links (T138): a copied or moved tree keeps them working.
    assert os.readlink(top) == "prediction_result/1790000000/putative_BGC.csv"
    assert os.readlink(sample_out / "putative_BGC_detail") == "prediction_result/1790000000/putative_BGC_detail"


def test_the_links_of_the_newest_run_are_relative_and_survive_moving_the_tree(tmp_path: Path) -> None:
    sample = tmp_path / "a" / "fbgm"
    old_run = write_run(sample, "1700000000", [ROW])
    run = write_run(sample, "1790000000", [ROW, ROW])
    (old_run / "putative_BGC_detail" / "old.txt").write_text("old\n")
    (run / "putative_BGC_detail" / "BGC_1.txt").write_text("detail\n")

    _link_latest_result(sample, old_run)
    _link_latest_result(sample, run)  # a re-run replaces the links of the earlier one

    for name, expected in (
        ("putative_BGC.csv", "prediction_result/1790000000/putative_BGC.csv"),
        ("putative_BGC_detail", "prediction_result/1790000000/putative_BGC_detail"),
    ):
        link = sample / name
        assert link.is_symlink()
        assert os.readlink(link) == expected and not os.path.isabs(os.readlink(link))
    assert (sample / "putative_BGC_detail").is_dir()

    (tmp_path / "a").rename(tmp_path / "b")  # the tree moves: the links do not dangle
    moved = tmp_path / "b" / "fbgm"
    assert moved.joinpath("putative_BGC.csv").read_text().count("\n") == 3
    assert (moved / "putative_BGC_detail" / "BGC_1.txt").read_text() == "detail\n"
    assert not (moved / "putative_BGC_detail" / "old.txt").exists()

    copied = tmp_path / "copy"
    shutil.copytree(tmp_path / "b", copied, symlinks=True)  # cp -a: links are kept as they are
    assert (copied / "fbgm" / "putative_BGC.csv").read_text() == moved.joinpath("putative_BGC.csv").read_text()
    assert os.readlink(copied / "fbgm" / "putative_BGC.csv") == "prediction_result/1790000000/putative_BGC.csv"


def test_the_links_fall_back_to_copies_where_a_link_cannot_be_made(tmp_path: Path) -> None:
    sample = tmp_path / "fbgm"
    run = write_run(sample, "1790000000", [ROW])
    (run / "putative_BGC_detail" / "BGC_1.txt").write_text("detail\n")

    with patch.object(Path, "symlink_to", side_effect=OSError("symlinks are not allowed here")):
        _link_latest_result(sample, run)

    assert not (sample / "putative_BGC.csv").is_symlink()
    assert (sample / "putative_BGC.csv").read_text() == (run / "putative_BGC.csv").read_text()
    assert not (sample / "putative_BGC_detail").is_symlink()
    assert (sample / "putative_BGC_detail" / "BGC_1.txt").read_text() == "detail\n"


def test_run_fbgm_fails_when_upstream_swallowed_an_exception(tmp_path: Path) -> None:
    # An abbreviated "No BGC identified." is not upstream's message: only the exact sentence is an answer (T589).
    touch_files(tmp_path, "sample.gbk")
    script = tmp_path / "f-bgm.py"
    script.touch()
    output_dir = tmp_path / "results"
    sample_out = (output_dir / tmp_path.name / "fbgm").resolve()
    write_run(sample_out, "1700000000", [ROW])  # stale success: must not be reused
    (sample_out / "prediction_result" / "1700000000" / "putative_BGC.csv").rename(
        sample_out / "old.csv"
    )

    fake = fake_fbgm(stdout="Exception: No BGC identified.\n", write_csv=False)
    with (
        patch("funsuite_bgc_np.fbgm.run_process", side_effect=fake),
        pytest.raises(RuntimeError, match="No BGC identified"),
    ):
        run_fbgm(tmp_path, output_dir=output_dir, fbgm_script=script)


NO_BGC_STDOUT = f"Performing BGC prediction...\n\nException: {FBGM_NO_BGC_MESSAGE}\n\n"


def _run_no_bgc(tmp_path: Path, stdout: str = NO_BGC_STDOUT, stamp: str = "1790000000"):
    touch_files(tmp_path, "sample.gbk")
    script = tmp_path / "f-bgm.py"
    script.touch()
    output_dir = tmp_path / "results"
    with (
        patch("funsuite_bgc_np.fbgm.run_process", side_effect=fake_fbgm(stdout=stdout, write_csv=False, stamp=stamp)),
        patch("funsuite_bgc_np.fbgm.fbgm_source_commit", return_value=FBGM_COMMIT),
    ):
        result = run_fbgm(tmp_path, output_dir=output_dir, fbgm_script=script)
    return result


def test_the_pinned_message_is_the_one_upstream_raises() -> None:
    # The pinned clone is installed on the author's host only; the integration twin reads it, the unit test pins the text.
    assert FBGM_NO_BGC_MESSAGE == (
        "No BGC identified. Please try to adjust the prediction score threshold for more possible results."
    )


def test_run_fbgm_no_bgc_identified_is_an_empty_answer_not_a_failure(tmp_path: Path) -> None:
    import json

    sample_out = _run_no_bgc(tmp_path)  # does not raise
    manifest = json.loads((sample_out / "fbgm_manifest.json").read_text())
    assert manifest["result"] == "no_bgc_identified"
    assert manifest["upstream_message"] == FBGM_NO_BGC_MESSAGE
    assert manifest["putative_bgc_count"] == 0
    assert manifest["run_dir"] == "prediction_result/1790000000"
    assert not (sample_out / "prediction_result" / "1790000000" / "putative_BGC.csv").exists()  # no CSV is made up
    assert is_fbgm_complete(sample_out)  # a re-run reuses the answer
    with patch("funsuite_bgc_np.fbgm.run_process") as again:
        run_fbgm(tmp_path, output_dir=tmp_path / "results", fbgm_script=tmp_path / "f-bgm.py")
    again.assert_not_called()


@pytest.mark.parametrize(
    "stdout",
    [
        "Exception: No BGC identified.\n",
        f"Exception: {FBGM_NO_BGC_MESSAGE} Extra words.\n",
        f"Exception: {FBGM_NO_BGC_MESSAGE}\nException: [Errno 2] No such file or directory\n",
        "Exception: [Errno 2] No such file or directory\n",
        "no exception line at all\n",
    ],
)
def test_run_fbgm_only_the_exact_message_is_an_answer(tmp_path: Path, stdout: str) -> None:
    with pytest.raises(RuntimeError, match="f-BGM failed"):
        _run_no_bgc(tmp_path, stdout=stdout)


def test_a_manifest_that_does_not_say_no_bgc_is_not_an_answer(tmp_path: Path) -> None:
    import json

    sample_out = _run_no_bgc(tmp_path)
    manifest_path = sample_out / "fbgm_manifest.json"
    manifest = json.loads(manifest_path.read_text())
    for change in ({"result": "something_else"}, {"upstream_message": "No BGC identified."}, {"run_dir": "prediction_result/1"}):
        manifest_path.write_text(json.dumps({**manifest, **change}))
        assert not is_fbgm_complete(sample_out), change
        with pytest.raises(FileNotFoundError, match="newest f-BGM run"):
            FBGMParser().parse(sample_out, "sample")


def test_a_no_bgc_record_does_not_cover_a_newer_failed_run(tmp_path: Path) -> None:
    sample_out = _run_no_bgc(tmp_path)
    assert is_fbgm_complete(sample_out)
    write_run(sample_out, "1800000000", None)  # a newer run that failed: the older answer is not reused
    assert not is_fbgm_complete(sample_out)
    with pytest.raises(FileNotFoundError, match="newest f-BGM run"):
        FBGMParser().parse(sample_out, "sample")


def test_parser_reads_a_no_bgc_run_as_zero_predictions_with_the_message(tmp_path: Path) -> None:
    sample_out = _run_no_bgc(tmp_path)
    parser = FBGMParser()
    assert parser.can_parse(sample_out)
    assert parser.parse(sample_out, "sample") == []
    [note] = parser.run_notes()
    assert FBGM_NO_BGC_MESSAGE in note and "not a failed run" in note
    # The notes are the last parse's: a parser with a CSV has none.
    write_run(tmp_path / "other", "1790000000", [ROW])
    assert len(parser.parse(tmp_path / "other", "sample")) == 1 and parser.run_notes() == []


def test_run_fbgm_fails_on_exception_even_with_a_csv(tmp_path: Path) -> None:
    # genPredictionDetail runs after the CSV is written; its failure is still a failure.
    touch_files(tmp_path, "sample.gbk")
    script = tmp_path / "f-bgm.py"
    script.touch()
    fake = fake_fbgm(stdout="Exception: [Errno 2] No such file or directory\n")
    with (
        patch("funsuite_bgc_np.fbgm.run_process", side_effect=fake),
        pytest.raises(RuntimeError, match="Errno 2"),
    ):
        run_fbgm(tmp_path, output_dir=tmp_path / "results", fbgm_script=script)


def test_run_fbgm_reuses_complete_results(tmp_path: Path) -> None:
    touch_files(tmp_path, "sample.gbff")
    output_dir = tmp_path / "results"
    sample_out = output_dir / tmp_path.name / "fbgm"
    write_run(sample_out, "1700000000", [ROW])

    with patch("funsuite_bgc_np.fbgm.subprocess.run") as run:
        result = run_fbgm(
            tmp_path, output_dir=output_dir, fbgm_script=tmp_path / "fake.py"
        )

    assert result == sample_out.resolve()
    run.assert_not_called()


def test_fbgm_tool_passes_cpus_as_threads(tmp_path: Path) -> None:
    with patch("funsuite_bgc_np.fbgm.run_fbgm") as run:
        FBGMTool().run(tmp_path, output_dir=tmp_path, cpus=12, n_submodel=4)
    assert run.call_args.kwargs["threads"] == 12
    assert run.call_args.kwargs["n_submodel"] == 4
    assert "cpus" not in run.call_args.kwargs


# ---------------------------------------------------------------------------------------------
# Pre-flight
# ---------------------------------------------------------------------------------------------


def _esm_cache(hub: Path, *, skip: str | None = None) -> None:
    """Files of the pinned sizes (sparse: 593 MB would otherwise be written)."""
    hub.mkdir(parents=True, exist_ok=True)
    for name, (_url, size, _digest) in FBGM_ESM_FILES.items():
        if name == skip:
            continue
        with (hub / name).open("wb") as handle:
            handle.truncate(size)


def test_esm_weights_are_checked_in_torch_hub_cache(tmp_path: Path) -> None:
    hub = tmp_path / "hub"
    problems = fbgm_esm_problems(hub)
    assert len(problems) == 2 and all("funsuite setup --tools fbgm" in p for p in problems)
    _esm_cache(hub)
    assert fbgm_esm_problems(hub) == []
    (hub / f"{FBGM_ESM_MODEL}.pt").write_bytes(b"truncated")
    assert "missing or truncated" in fbgm_esm_problems(hub)[0]


def test_esm_weights_deep_check_compares_the_sha256(tmp_path: Path) -> None:
    hub = tmp_path / "hub"
    _esm_cache(hub)  # right sizes, zero bytes: the sizes pass, the sha256 does not
    assert fbgm_esm_problems(hub) == []
    assert any("does not match the pinned sha256" in p for p in fbgm_esm_problems(hub, deep=True))


def test_esm_weights_follow_torch_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TORCH_HOME", str(tmp_path / "torch"))
    assert str(tmp_path / "torch" / "hub" / "checkpoints") in fbgm_esm_problems()[0]


def test_esm_model_named_by_the_figshare_config_must_be_the_pinned_one(tmp_path: Path) -> None:
    hub = tmp_path / "hub"
    _esm_cache(hub)
    model_dir = tmp_path / "model" / "f-BGM"
    model_dir.mkdir(parents=True)
    (model_dir / "esm_config.json").write_text(f'{{"pretrained_model_name": "{FBGM_ESM_MODEL}"}}')
    assert fbgm_esm_problems(hub, model_dir=model_dir) == []
    (model_dir / "esm_config.json").write_text('{"pretrained_model_name": "esm2_t33_650M_UR50D"}')
    [problem] = fbgm_esm_problems(hub, model_dir=model_dir)
    assert "esm2_t33_650M_UR50D" in problem and "would download" in problem


def test_esm_pins_are_the_files_fair_esm_reads() -> None:
    # fair-esm 2.0.0 esm.pretrained: checkpoint under models/, regression head under regression/, both in the hub cache.
    names = set(FBGM_ESM_FILES)
    assert names == {f"{FBGM_ESM_MODEL}.pt", f"{FBGM_ESM_MODEL}-contact-regression.pt"}
    for name, (url, size, digest) in FBGM_ESM_FILES.items():
        assert url.startswith("https://dl.fbaipublicfiles.com/fair-esm/") and url.endswith(name)
        assert size > 0 and len(digest) == 64


def test_esm_fetch_installs_verified_files_and_removes_bad_downloads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    payloads = {name: name.encode() * 3 for name in FBGM_ESM_FILES}
    pins = {
        name: (f"https://example.invalid/{name}", len(data), hashlib.sha256(data).hexdigest())
        for name, data in payloads.items()
    }
    monkeypatch.setattr(fbgm_module, "FBGM_ESM_FILES", pins)
    seen: list[str] = []

    def fake_urlopen(request, timeout=0):
        seen.append(request.full_url)
        return io.BytesIO(payloads[request.full_url.rsplit("/", 1)[1]])

    hub = tmp_path / "hub"
    with patch("funsuite_bgc_np.fbgm.urllib.request.urlopen", side_effect=fake_urlopen):
        fetch_fbgm_esm(hub)
        assert fbgm_esm_problems(hub, deep=True) == [] and len(seen) == 2
        fetch_fbgm_esm(hub)  # intact files are left alone: no second download
        assert len(seen) == 2
        name = next(iter(pins))
        (hub / name).write_bytes(b"x")  # corrupt: fetched again
        fetch_fbgm_esm(hub)
        assert len(seen) == 3
    # A download that does not match the pin installs nothing.
    bad = tmp_path / "bad"
    with (
        patch("funsuite_bgc_np.fbgm.urllib.request.urlopen", return_value=io.BytesIO(b"wrong")),
        pytest.raises(RuntimeError, match="has "),
    ):
        fetch_fbgm_esm(bad)
    assert not list(bad.glob("*"))


def test_run_fbgm_without_the_esm_weights_stops_before_running(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    touch_files(tmp_path, "sample.gbk")
    script = tmp_path / "f-bgm.py"
    script.touch()
    monkeypatch.setattr(fbgm_module, "fbgm_esm_problems", lambda *_a, **_k: ["ESM-2 missing. Run 'funsuite setup --tools fbgm'"])
    with (
        patch("funsuite_bgc_np.fbgm.run_process") as run,
        pytest.raises(RuntimeError, match="funsuite setup --tools fbgm"),
    ):
        run_fbgm(tmp_path, output_dir=tmp_path / "results", fbgm_script=script)
    run.assert_not_called()


def test_prepare_fbgm_names_the_missing_esm_weights(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    script = make_source(tmp_path / "source")
    _patch_fbgm_compat(script.parent)
    monkeypatch.setattr(fbgm_module, "verify_fbgm_dependencies", lambda: None)
    monkeypatch.setattr(fbgm_module, "fbgm_source_commit", lambda _d: FBGM_COMMIT)
    monkeypatch.setattr(fbgm_module, "_find_augustus_config_path", lambda: "/aug/config")
    monkeypatch.setattr(fbgm_module, "fbgm_esm_problems", lambda *_a, **_k: ["ESM-2 150M weights missing. Run 'funsuite setup --tools fbgm'"])
    with pytest.raises(RuntimeError, match="ESM-2 150M weights missing"):
        fbgm_module.prepare_fbgm(script=script)


def test_verify_fbgm_dependencies_reports_missing() -> None:
    with (
        patch("importlib.util.find_spec", return_value=None),
        pytest.raises(RuntimeError, match="f-BGM Python dependencies are missing"),
    ):
        verify_fbgm_dependencies()


def test_asset_problems_ready_checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    script = make_source(tmp_path / "source")
    _patch_fbgm_compat(script.parent)
    monkeypatch.setattr(fbgm_module, "fbgm_source_commit", lambda _d: FBGM_COMMIT)
    monkeypatch.setattr(fbgm_module, "_find_augustus_config_path", lambda: "/aug/config")
    assert fbgm_asset_problems(script) == {
        "source": [],
        "model": [],
        "external_file": [],
        "esm2_150M": [],
        "augustus_config": [],
    }


def test_asset_problems_report_commit_edits_and_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    script = make_source(tmp_path / "source")
    (script.parent / "model" / "f-BGM" / "esm.pkl").unlink()
    (script.parent / "external_file" / "Pfam-A.hmm.h3m").unlink()
    monkeypatch.setattr(fbgm_module, "fbgm_source_commit", lambda _d: "0" * 40)
    monkeypatch.setattr(fbgm_module, "_find_augustus_config_path", lambda: None)
    problems = fbgm_asset_problems(script)
    assert "not the pinned" in problems["source"][0]
    assert "compatibility edits are not applied" in problems["source"][1]
    assert "esm.pkl" in problems["model"][0]
    assert "Pfam-A.hmm.h3m" in problems["external_file"][0]
    assert "AUGUSTUS" in problems["augustus_config"][0]


def test_prepare_fbgm_fails_before_any_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fbgm_module, "verify_fbgm_dependencies", lambda: None)
    monkeypatch.setenv("FUNSUITE_FBGM_DIR", str(tmp_path))
    monkeypatch.delenv("FBGM_SCRIPT", raising=False)
    with pytest.raises(RuntimeError, match="f-BGM is not ready"):
        fbgm_module.prepare_fbgm()


def test_augustus_config_has_no_fallback_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FUNSUITE_FBGM_DIR", str(tmp_path / "assets"))
    monkeypatch.setattr(fbgm_module.sys, "prefix", str(tmp_path / "prefix"))
    monkeypatch.delenv("AUGUSTUS_CONFIG_PATH", raising=False)
    assert _find_augustus_config_path() is None
    assert not (tmp_path / "assets").exists()

    monkeypatch.setenv("AUGUSTUS_CONFIG_PATH", str(tmp_path / "not-a-config"))
    assert _find_augustus_config_path() is None

    config = tmp_path / "prefix" / "config"
    (config / "species").mkdir(parents=True)
    monkeypatch.delenv("AUGUSTUS_CONFIG_PATH")
    assert _find_augustus_config_path() == str(config)


# ---------------------------------------------------------------------------------------------
# Installation: pinned clone, compatibility edits, md5-verified Figshare files
# ---------------------------------------------------------------------------------------------


def test_patch_fbgm_compat_applies_both_edits(tmp_path: Path) -> None:
    script = make_source(tmp_path / "source")
    assert len(_pending_fbgm_patches(script.parent)) == 2
    _patch_fbgm_compat(script.parent)
    assert _pending_fbgm_patches(script.parent) == []
    precheck = (script.parent / "src" / "input_processing" / "precheck.py").read_text()
    assert precheck.count("'R','Y','S','W'") == 2
    _patch_fbgm_compat(script.parent)  # idempotent
    assert _pending_fbgm_patches(script.parent) == []


def test_patch_fbgm_compat_refuses_changed_upstream_text(tmp_path: Path) -> None:
    script = make_source(tmp_path / "source")
    (script.parent / "src" / "input_processing" / "precheck.py").write_text("rewritten\n")
    with pytest.raises(RuntimeError, match="no longer applies"):
        _patch_fbgm_compat(script.parent)


def test_bootstrap_fbgm_clones_and_pins_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    commits = iter([None, FBGM_COMMIT])
    monkeypatch.setattr(fbgm_module, "fbgm_source_commit", lambda _d: next(commits))
    calls: list[list[str]] = []

    def mock_git(command: list[str], **_: object) -> None:
        calls.append(command)
        if command[1] == "clone":
            make_source(Path(command[-1]))

    with patch("funsuite_bgc_np.fbgm.subprocess.run", side_effect=mock_git):
        script, model_dir, ext_dir = bootstrap_fbgm(assets_dir=tmp_path, download_models=False)

    assert script == tmp_path / "source" / "f-bgm.py"
    assert model_dir == tmp_path / "model"
    assert ext_dir == tmp_path / "external_file"
    assert calls[0][:2] == ["git", "clone"]
    assert calls[-1][-3:] == ["--quiet", "--detach", FBGM_COMMIT]
    assert _pending_fbgm_patches(tmp_path / "source") == []


def test_esm_bootstrap_installs_the_weights_with_the_models(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``funsuite setup --tools fbgm`` fetches the ESM-2 150M weights that f-bgm.py would otherwise download during a run (T589)."""
    make_source(tmp_path / "source")
    monkeypatch.setattr(fbgm_module, "fbgm_source_commit", lambda _d: FBGM_COMMIT)
    monkeypatch.setenv("TORCH_HOME", str(tmp_path / "torch"))
    fetched: list[object] = []

    def fetch(*a, **k):
        fetched.append((a, k))
        _esm_cache(tmp_path / "torch" / "hub" / "checkpoints")  # what the real fetch leaves

    monkeypatch.setattr(fbgm_module, "fetch_fbgm_esm", fetch)

    def figshare(zip_name: str, target: Path, reporter=None) -> None:
        # the Figshare model archive also carries esm_config.json, which names the protein language model
        (target / "f-BGM").mkdir(parents=True, exist_ok=True)
        for name in FBGM_MODEL_FILES:
            (target / "f-BGM" / name).write_text(f'{{"pretrained_model_name": "{FBGM_ESM_MODEL}"}}')
        for index in range(16):
            (target / "f-BGM" / str(index)).mkdir(exist_ok=True)
        for name in FBGM_EXTERNAL_FILES:
            target.mkdir(parents=True, exist_ok=True)
            (target / name).touch()

    monkeypatch.setattr(fbgm_module, "_download_and_extract_figshare_zip", figshare)
    # the clone's own model/ and external_file/ are replaced by the links to the managed assets
    shutil.rmtree(tmp_path / "source" / "model")
    shutil.rmtree(tmp_path / "source" / "external_file")
    with patch("funsuite_bgc_np.fbgm.subprocess.run"):
        bootstrap_fbgm(assets_dir=tmp_path, download_models=True)
    assert len(fetched) == 1
    # and a Figshare model that names another ESM model is an installation failure, not a silent download at run time
    (tmp_path / "model" / "f-BGM" / "esm_config.json").write_text('{"pretrained_model_name": "esm2_t33_650M_UR50D"}')
    with patch("funsuite_bgc_np.fbgm.subprocess.run"), pytest.raises(RuntimeError, match="esm2_t33_650M_UR50D"):
        bootstrap_fbgm(assets_dir=tmp_path, download_models=True)


def test_bootstrap_fbgm_refuses_unpinned_checkout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_source(tmp_path / "source")
    monkeypatch.setattr(fbgm_module, "fbgm_source_commit", lambda _d: "f" * 40)
    with (
        patch("funsuite_bgc_np.fbgm.subprocess.run"),
        pytest.raises(RuntimeError, match="not the pinned"),
    ):
        bootstrap_fbgm(assets_dir=tmp_path, download_models=False)


def _zip_bytes() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("external_file/Pfam-A.hmm.dat", "# STOCKHOLM 1.0\n")
    return buffer.getvalue()


def test_figshare_download_verifies_md5(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    payload = _zip_bytes()
    target = tmp_path / "external_file"
    monkeypatch.setattr(
        fbgm_module,
        "FBGM_FIGSHARE_FILES",
        {"external_file.zip": ("https://example.invalid/1", hashlib.md5(payload).hexdigest())},
    )
    with patch("funsuite_bgc_np.fbgm.urllib.request.urlopen", return_value=io.BytesIO(payload)):
        _download_and_extract_figshare_zip("external_file.zip", target)
    assert (target / "Pfam-A.hmm.dat").is_file()  # nested root folder flattened
    assert not (tmp_path / "external_file.zip.part").exists()


def test_figshare_download_rejects_md5_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "external_file"
    monkeypatch.setattr(
        fbgm_module,
        "FBGM_FIGSHARE_FILES",
        {"external_file.zip": ("https://example.invalid/1", "7537632b8fa5d3a6cdee9b37552200e0")},
    )
    with (
        patch("funsuite_bgc_np.fbgm.urllib.request.urlopen", return_value=io.BytesIO(_zip_bytes())),
        pytest.raises(RuntimeError, match="expected 7537632b8fa5d3a6cdee9b37552200e0"),
    ):
        _download_and_extract_figshare_zip("external_file.zip", target)
    assert not target.exists()
    assert not (tmp_path / "external_file.zip.part").exists()


def test_figshare_md5s_match_the_published_record() -> None:
    # Values published by https://api.figshare.com/v2/articles/29396423 (v1).
    assert fbgm_module.FBGM_FIGSHARE_FILES["model.zip"][1] == "845fc143111f71503a3e7e3f8e2cc499"
    assert (
        fbgm_module.FBGM_FIGSHARE_FILES["external_file.zip"][1]
        == "7537632b8fa5d3a6cdee9b37552200e0"
    )


# ---------------------------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------------------------


def test_parser_reads_newest_run_with_upstream_method(tmp_path: Path) -> None:
    write_run(tmp_path, "1700000000", [["BGC_9", "old", "1", "2", "1", "['x']", "{}", "{}", "0.5", "0.5"]])
    write_run(tmp_path, "1790000000", [ROW])
    (tmp_path / "fbgm_manifest.json").write_text(f'{{"source_commit": "{FBGM_COMMIT}"}}')

    parser = FBGMParser()
    assert parser.can_parse(tmp_path)
    [bgc] = parser.parse(tmp_path, "sample")

    assert bgc.original_id == "BGC_1"
    assert (bgc.start, bgc.end) == (1201, 9800)
    assert bgc.method == "upstream:f-bgm@1d5430b"
    assert bgc.score == 0.9412
    assert bgc.metadata["confidence_score_max"] == 0.9987
    assert bgc.metadata["run_dir"] == "prediction_result/1790000000"
    assert bgc.core_genes == ["g2"]
    assert bgc.raw_class == "PKS"
    assert bgc.all_genes == ["g1", "g2", "g3"]
    assert [(d["locus_tag"], d["domain"]) for d in bgc.domains] == [
        ("g1", "MFS_1"),
        ("g2", "ketoacyl-synt"),
        ("g2", "Ketoacyl-synt_C"),
        ("g2", "Acyl_transf_1"),
    ]


def test_parser_without_manifest_labels_unknown_commit(tmp_path: Path) -> None:
    write_run(tmp_path, "1790000000", [ROW])
    [bgc] = FBGMParser().parse(tmp_path, "sample")
    assert bgc.method == "upstream:f-bgm@unknown"


def test_parser_fails_on_unexpected_header(tmp_path: Path) -> None:
    header = ["BGC_id", "contig", "start", "end", "classes", "confidence_score"]
    write_run(tmp_path, "1790000000", [ROW[:6]], header=header)
    with pytest.raises(ValueError, match="unexpected f-BGM header"):
        FBGMParser().parse(tmp_path, "sample")


def test_parser_does_not_fall_back_to_an_older_run(tmp_path: Path) -> None:
    write_run(tmp_path, "1700000000", [ROW])
    write_run(tmp_path, "1790000000", None)
    with pytest.raises(FileNotFoundError, match="newest f-BGM run"):
        FBGMParser().parse(tmp_path, "sample")


def test_parser_fails_on_malformed_cell(tmp_path: Path) -> None:
    write_run(tmp_path, "1790000000", [ROW[:5] + ["[g1, g2"] + ROW[6:]])
    with pytest.raises(ValueError, match="Python literal"):
        FBGMParser().parse(tmp_path, "sample")


def test_parser_fails_on_cell_of_the_wrong_type(tmp_path: Path) -> None:
    write_run(tmp_path, "1790000000", [ROW[:5] + ["{'g1': 1}"] + ROW[6:]])
    with pytest.raises(TypeError, match="expected a list"):
        FBGMParser().parse(tmp_path, "sample")


def test_parser_ignores_loose_top_level_csv(tmp_path: Path) -> None:
    (tmp_path / "putative_BGC.csv").write_text("BGC_id,contig\n")
    parser = FBGMParser()
    assert not parser.can_parse(tmp_path)
    assert parser.parse(tmp_path, "sample") == []


def test_the_fbgm_environment_keeps_pkg_resources_and_the_preflight_looks_for_it():
    # T666: pygustus imports pkg_resources when f-bgm.py starts; setuptools 82 and later ship none, and an unpinned linux-64 build took one,
    # so every f-BGM run exited 1 while the pre-flight (find_spec, which imports nothing) found pygustus and passed.
    import yaml

    from funsuite_bgc_np import fbgm, setup_tools

    spec = yaml.safe_load((Path(__file__).resolve().parents[1] / "workflow" / "envs" / "fbgm.yaml").read_text(encoding="utf-8"))
    assert "setuptools<81" in spec["dependencies"]
    assert fbgm.FBGM_RUNTIME_MODULES["pkg_resources"].startswith("setuptools<81")
    assert "\"pkg_resources\": \"setuptools<81" in Path(setup_tools.__file__).read_text(encoding="utf-8")
    problem = fbgm.fbgm_packages_problem({**{pip: True for pip in fbgm.FBGM_RUNTIME_MODULES.values()}, fbgm.FBGM_RUNTIME_MODULES["pkg_resources"]: False})
    assert problem is not None and "setuptools<81 (pkg_resources, which pygustus imports)" in problem
