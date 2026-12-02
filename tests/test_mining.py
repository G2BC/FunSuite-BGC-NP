import inspect
import itertools
import subprocess
from dataclasses import dataclass
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from funsuite_bgc_np.cli import build_parser
from funsuite_bgc_np.reporting import PipelineReporter, TimeLimit, ToolTimeoutError
from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.mining import (
    ANTISMASH_ANALYSIS_TOGGLES,
    ANTISMASH_BACTERIAL_ONLY_TOGGLES,
    ANTISMASH_DB_DIR_VAR,
    ANTISMASH_ENV_VAR,
    ANTISMASH_FULL_PROFILE_TOGGLES,
    ANTISMASH_PROFILES,
    AntiSMASHTool,
    GenomeInputs,
    antismash_binaries_problem,
    antismash_check_prereqs_options,
    antismash_database_dir,
    antismash_databases_complete,
    antismash_executable_paths,
    antismash_meme_problems,
    antismash_profile_flags,
    antismash_python,
    antismash_runs_cassis,
    check_antismash_databases,
    check_nrpys_import,
    discover_bgcs,
    find_antismash_binaries,
    prepare_antismash,
    resolve_genome_inputs,
    run_antismash,
    setup_antismash,
)


def touch_files(folder: Path, *names: str) -> None:
    for name in names:
        (folder / name).touch()


#: antiSMASH 8.0.4's 13 analysis toggles, each listed by `antismash --help-showall` of the locked release, in the
#: order of decision 35 (T258), written out as the oracle.
ALL_ANALYSIS_TOGGLES = [
    "--cb-general",
    "--cb-subclusters",
    "--cb-knownclusters",
    "--cc-mibig",
    "--asf",
    "--clusterhmmer",
    "--fullhmmer",
    "--tigrfam",
    "--pfam2go",
    "--rre",
    "--smcog-trees",
    "--tfbs",
    "--cassis",
]
#: The three whose models or data serve bacterial genomes only, which `full` leaves out (T379, decision 43) and no
#: other profile passes either (T387, decision 44).
BACTERIAL_ONLY_TOGGLES = ["--cb-subclusters", "--rre", "--tfbs"]
#: The options of the `full` profile (T258, decisions 35 and 43), written out as the oracle: the 10 other analysis
#: toggles in the decision's order, then the HMM detection strictness written explicitly (antiSMASH's own default,
#: `relaxed`).
FULL_PROFILE_OPTIONS = [
    "--cb-general",
    "--cb-knownclusters",
    "--cc-mibig",
    "--asf",
    "--clusterhmmer",
    "--fullhmmer",
    "--tigrfam",
    "--pfam2go",
    "--smcog-trees",
    "--cassis",
    "--hmmdetection-strictness",
    "relaxed",
]


def _fake_meme_suite(
    root: Path, monkeypatch: pytest.MonkeyPatch, *, meme: str = "4.11.2", fimo: str = "4.11.2"
) -> Path:
    """A `funsuite-meme` bin/ whose `meme -version` / `fimo --version` print ``meme`` / ``fimo``, named by
    FUNSUITE_MEME_DIR, as `funsuite setup` stores it (T257)."""
    bin_dir = root / "funsuite-meme" / "bin"
    bin_dir.mkdir(parents=True)
    for name, version in (("meme", meme), ("fimo", fimo)):
        (bin_dir / name).write_text(f"#!/bin/sh\necho {version}\n")
        (bin_dir / name).chmod(0o755)
    monkeypatch.setenv("FUNSUITE_MEME_DIR", str(bin_dir))
    return bin_dir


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
        patch("funsuite_bgc_np.mining.run_process") as run,
    ):
        result = run_antismash(tmp_path, output_dir=tmp_path / "results", cpus=4)

    command = run.call_args.args[0]
    assert result == tmp_path / "results" / tmp_path.name / "antismash"
    assert command[1] == str(tmp_path / "genome.fna")
    assert "--genefinding-gff3" in command
    assert str(tmp_path / "genes.gff3") in command
    assert "--genefinding-tool" not in command
    # Every run reads the databases from the root outside every environment.
    assert command[command.index("--databases") + 1] == str(antismash_database_dir())
    assert which.call_args_list[0].args == ("antismash",)


def test_run_antismash_uses_genbank_without_gff_flags(tmp_path: Path) -> None:
    touch_files(tmp_path, "genome.gbff", "genome.fna", "genes.gff3")

    with (
        patch("funsuite_bgc_np.mining.shutil.which", return_value="antismash"),
        patch("funsuite_bgc_np.mining.run_process") as run,
    ):
        result = run_antismash(tmp_path, output_dir=tmp_path / "results", cpus=4)

    command = run.call_args.args[0]
    assert result == tmp_path / "results" / tmp_path.name / "antismash"
    assert command[1] == str(tmp_path / "genome.gbff")
    assert command[-2:] == ["--genefinding-tool", "none"]
    assert "--genefinding-gff3" not in command


def test_setup_antismash_downloads_databases_into_the_database_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_root = tmp_path / "antismash-databases"
    monkeypatch.setenv(ANTISMASH_DB_DIR_VAR, str(db_root))
    with (
        patch(
            "funsuite_bgc_np.mining.shutil.which",
            side_effect=["antismash", "download-antismash-databases"],
        ),
        patch("funsuite_bgc_np.mining.subprocess.run") as run,
    ):
        setup_antismash()

    assert run.call_args[0] == (["download-antismash-databases", "--database-dir", str(db_root)],)
    assert run.call_args[1]["check"] is True
    assert "env" in run.call_args[1]
    assert db_root.is_dir()


def _fake_antismash_env(root: Path, binaries: tuple[str, ...]) -> Path:
    bin_dir = root / "bin"
    bin_dir.mkdir(parents=True)
    for name in binaries:
        exe = bin_dir / name
        exe.write_text("#!/bin/sh\n")
        exe.chmod(0o755)
    return bin_dir


def test_antismash_binaries_come_only_from_the_dedicated_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # antiSMASH on PATH (e.g. an old root env) is ignored once the variable names the env.
    on_path = _fake_antismash_env(tmp_path / "other", ("antismash", "download-antismash-databases"))
    monkeypatch.setenv("PATH", str(on_path))
    env_bin = _fake_antismash_env(tmp_path / "funsuite-antismash", ("antismash",))
    monkeypatch.setenv(ANTISMASH_ENV_VAR, str(env_bin.parent))

    found = find_antismash_binaries()
    assert found == {"antismash": str(env_bin / "antismash"), "download-antismash-databases": None}
    problem = antismash_binaries_problem(found)
    assert problem is not None
    assert ANTISMASH_ENV_VAR in problem and "download-antismash-databases" in problem

    (env_bin / "download-antismash-databases").write_text("#!/bin/sh\n")
    (env_bin / "download-antismash-databases").chmod(0o755)
    assert antismash_binaries_problem() is None


def test_antismash_missing_everywhere_names_the_env_and_setup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setattr("funsuite_bgc_np.mining.sys.prefix", str(tmp_path))
    problem = antismash_binaries_problem()
    assert problem is not None
    assert "funsuite-antismash" in problem and "funsuite setup" in problem
    assert ANTISMASH_ENV_VAR in problem


def test_run_antismash_runs_the_env_binary_with_its_bin_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_bin = _fake_antismash_env(tmp_path / "funsuite-antismash", ("antismash", "download-antismash-databases"))
    monkeypatch.setenv(ANTISMASH_ENV_VAR, str(env_bin.parent))
    monkeypatch.setenv(ANTISMASH_DB_DIR_VAR, str(tmp_path / "db"))
    monkeypatch.setenv("PYTHONPATH", "/root/env/site-packages")
    meme_bin = _fake_meme_suite(tmp_path, monkeypatch)
    genome = tmp_path / "genome"
    genome.mkdir()
    touch_files(genome, "genome.gbff")

    with patch("funsuite_bgc_np.mining.run_process") as run:
        run_antismash(genome, output_dir=tmp_path / "results", cpus=2)

    command, kwargs = run.call_args.args[0], run.call_args.kwargs
    assert command[0] == str(env_bin / "antismash")
    assert command[command.index("--databases") + 1] == str(tmp_path / "db")
    assert kwargs["env"]["PATH"].split(":")[0] == str(env_bin)
    assert "PYTHONPATH" not in kwargs["env"]
    # The default profile (`full`) gives antiSMASH's CASSIS the MEME Suite of FUNSUITE_MEME_DIR, by absolute path;
    # every other program stays the one on the antiSMASH env's PATH (T258).
    paths = command[command.index("--executable-paths") + 1]
    assert paths == f"meme={meme_bin / 'meme'},fimo={meme_bin / 'fimo'}"


def test_check_nrpys_import_probes_antismash_interpreter(tmp_path: Path) -> None:
    python = tmp_path / "python"
    python.write_text("#!/bin/sh\necho 'error: dlopen(nrpys.abi3.so): slice is not valid mach-o file'\n")
    python.chmod(0o755)
    error = check_nrpys_import(python)
    assert error is not None and "cannot be imported" in error and "mach-o" in error
    assert "workflow/envs/antismash.yaml" in error

    python.write_text("#!/bin/sh\necho ok\n")
    assert check_nrpys_import(python) is None
    python.write_text("#!/bin/sh\necho namespace\n")
    assert "namespace" in (check_nrpys_import(python) or "")
    # antismash_python() is the interpreter next to the antismash binary, when there is one.
    assert antismash_python({"antismash": str(tmp_path / "antismash")}) == python
    assert antismash_python({"antismash": None}) is None


def test_check_nrpys_import_accepts_a_real_module() -> None:
    from funsuite_bgc_np.mining import check_nrpys_import

    mock_nrpys = type("MockNrpys", (), {"__file__": "/path/to/nrpys", "run": lambda: None})
    with patch.dict("sys.modules", {"nrpys": mock_nrpys}), patch("subprocess.run") as mock_run:
        assert check_nrpys_import() is None
        mock_run.assert_not_called()


def test_check_nrpys_import_reports_namespace_package_without_installing() -> None:
    from funsuite_bgc_np.mining import check_nrpys_import

    mock_nrpys_namespace = type("MockNrpysNamespace", (), {"__file__": None})
    with patch.dict("sys.modules", {"nrpys": mock_nrpys_namespace}), patch("subprocess.run") as mock_run:
        error = check_nrpys_import()
        assert error is not None and "namespace" in error
        mock_run.assert_not_called()


def test_check_nrpys_import_reports_import_failure_without_installing() -> None:
    from funsuite_bgc_np.mining import check_nrpys_import

    # ``None`` in sys.modules makes ``import nrpys`` raise ImportError, like a broken build.
    with patch.dict("sys.modules", {"nrpys": None}), patch("subprocess.run") as mock_run:
        error = check_nrpys_import()
        assert error is not None and "cannot be imported" in error
        mock_run.assert_not_called()


def test_prepare_antismash_does_not_download_during_initialization() -> None:
    with (
        patch(
            "funsuite_bgc_np.mining.shutil.which",
            side_effect=["antismash", "download-antismash-databases"],
        ),
        patch("funsuite_bgc_np.mining.check_antismash_databases", return_value=True),
        patch("funsuite_bgc_np.mining.antismash_meme_binaries", return_value={"meme": "/m/meme", "fimo": "/m/fimo"}),
        patch("funsuite_bgc_np.mining.antismash_meme_problems", return_value=[]),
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
        patch("funsuite_bgc_np.mining.resolve_binary", return_value=None),
        pytest.raises(RuntimeError, match="not installed in this environment"),
    ):
        prepare_antismash()


def test_run_antismash_reuses_complete_output(tmp_path: Path) -> None:
    output = tmp_path / "results" / tmp_path.name / "antismash"
    output.mkdir(parents=True)
    (output / "index.html").touch()
    (output / "sample.region001.gbk").touch()
    touch_files(tmp_path, "genome.gbff")

    with patch("funsuite_bgc_np.mining.subprocess.run") as run:
        result = run_antismash(tmp_path, output_dir=tmp_path / "results", cpus=4)

    assert result == output
    run.assert_not_called()


def test_run_antismash_rejects_incomplete_output(tmp_path: Path) -> None:
    output = tmp_path / "results" / tmp_path.name / "antismash"
    output.mkdir(parents=True)
    (output / "partial.log").touch()
    touch_files(tmp_path, "genome.gbff")

    with pytest.raises(RuntimeError, match="does not contain a complete result"):
        run_antismash(tmp_path, output_dir=tmp_path / "results", cpus=4)


def test_run_antismash_comprehensive_profile(tmp_path: Path) -> None:
    touch_files(tmp_path, "genome.gbff")

    with (
        patch("funsuite_bgc_np.mining.shutil.which", return_value="antismash"),
        patch("funsuite_bgc_np.mining.run_process") as run,
    ):
        result = run_antismash(
            tmp_path,
            output_dir=tmp_path / "results",
            cpus=4,
            annotation_profile="comprehensive",
        )

    command = run.call_args.args[0]
    assert result == tmp_path / "results" / tmp_path.name / "antismash"
    # All 8 comprehensive automated annotation flags present, and not the bacterial-only --cb-subclusters (T387)
    assert "--clusterhmmer" in command
    assert "--asf" in command
    assert "--cb-knownclusters" in command
    assert "--cb-subclusters" not in command
    assert "--cb-general" in command
    assert "--pfam2go" in command
    assert "--smcog-trees" in command
    assert "--tigrfam" in command
    assert "--cc-mibig" in command


def test_run_antismash_standard_profile(tmp_path: Path) -> None:
    touch_files(tmp_path, "genome.gbff")

    with (
        patch("funsuite_bgc_np.mining.shutil.which", return_value="antismash"),
        patch("funsuite_bgc_np.mining.run_process") as run,
    ):
        run_antismash(
            tmp_path,
            output_dir=tmp_path / "results",
            cpus=4,
            annotation_profile="standard",
        )

    command = run.call_args.args[0]
    assert "--clusterhmmer" in command
    assert "--cb-knownclusters" in command
    # The bacterial-only SubClusterBlast is left out of every profile (T387, decision 44)
    assert "--cb-subclusters" not in command
    # General 4.7 GB clusterblast should be omitted in standard profile
    assert "--cb-general" not in command


def test_run_antismash_minimal_profile(tmp_path: Path) -> None:
    touch_files(tmp_path, "genome.gbff")

    with (
        patch("funsuite_bgc_np.mining.shutil.which", return_value="antismash"),
        patch("funsuite_bgc_np.mining.run_process") as run,
    ):
        run_antismash(
            tmp_path,
            output_dir=tmp_path / "results",
            cpus=4,
            annotation_profile="minimal",
        )

    command = run.call_args.args[0]
    assert "--clusterhmmer" not in command
    assert "--asf" not in command
    assert "--cb-knownclusters" not in command
    assert "--cb-general" not in command


def test_run_antismash_fullhmmer_flag(tmp_path: Path) -> None:
    touch_files(tmp_path, "genome.gbff")

    with (
        patch("funsuite_bgc_np.mining.shutil.which", return_value="antismash"),
        patch("funsuite_bgc_np.mining.run_process") as run,
    ):
        run_antismash(
            tmp_path,
            output_dir=tmp_path / "results",
            cpus=4,
            annotation_profile="comprehensive",
            fullhmmer=True,
        )

    command = run.call_args.args[0]
    assert "--fullhmmer" in command
    assert "--clusterhmmer" not in command


def test_run_antismash_custom_overrides(tmp_path: Path) -> None:
    touch_files(tmp_path, "genome.gbff")

    with (
        patch("funsuite_bgc_np.mining.shutil.which", return_value="antismash"),
        patch("funsuite_bgc_np.mining.run_process") as run,
    ):
        run_antismash(
            tmp_path,
            output_dir=tmp_path / "results",
            cpus=4,
            annotation_profile="comprehensive",
            clusterblast=False,
            smcog_trees=False,
            extra_args=["--tta-threshold", "0.70"],
        )

    command = run.call_args.args[0]
    assert "--cb-general" not in command
    assert "--smcog-trees" not in command
    assert "--tta-threshold" in command
    assert "0.70" in command


#: find_antismash_binaries() of an installed antiSMASH (patched instead of shutil.which, which the MEME lookup uses too).
_FOUND = {"antismash": "/env/bin/antismash", "download-antismash-databases": "/env/bin/download-antismash-databases"}


def test_full_is_the_default_profile_and_runs_the_10_fungal_toggles_with_relaxed_strictness() -> None:
    """T258, decision 35, amended by decision 43 (T379): the default profile runs every analysis toggle of antiSMASH
    8.0.4 but the three whose models or data are bacterial only, CASSIS included, with --hmmdetection-strictness
    relaxed written explicitly; the three older profiles stay selectable."""
    assert TOOL_DEFAULTS["antismash"]["annotation_profile"] == "full"
    assert ANTISMASH_PROFILES == ("full", "comprehensive", "standard", "minimal")
    assert list(ANTISMASH_ANALYSIS_TOGGLES) == ALL_ANALYSIS_TOGGLES
    assert list(ANTISMASH_BACTERIAL_ONLY_TOGGLES) == BACTERIAL_ONLY_TOGGLES
    assert list(ANTISMASH_FULL_PROFILE_TOGGLES) == FULL_PROFILE_OPTIONS[:10]
    assert [t for t in ALL_ANALYSIS_TOGGLES if t not in BACTERIAL_ONLY_TOGGLES] == FULL_PROFILE_OPTIONS[:10]
    assert antismash_profile_flags() == antismash_profile_flags("full") == FULL_PROFILE_OPTIONS
    assert not set(BACTERIAL_ONLY_TOGGLES) & set(antismash_profile_flags("full"))
    assert antismash_runs_cassis() and antismash_runs_cassis("FULL ")
    assert not any(antismash_runs_cassis(profile) for profile in ("comprehensive", "standard", "minimal"))


def test_the_older_profiles_keep_their_toggles_but_the_bacterial_only_one_and_write_the_strictness_too() -> None:
    """Decision 35 keeps `comprehensive`, `standard` and `minimal` selectable; decision 44 (T387) drops from them the
    one bacterial-only toggle they passed, --cb-subclusters: `comprehensive` runs 8 toggles (9 before T387) and
    `standard` 7 (8 before), in the order they had."""
    strictness = ["--hmmdetection-strictness", "relaxed"]
    comprehensive = [
        "--clusterhmmer",
        "--asf",
        "--cb-knownclusters",
        "--cb-general",
        "--pfam2go",
        "--smcog-trees",
        "--tigrfam",
        "--cc-mibig",
    ]
    assert antismash_profile_flags("comprehensive") == [*comprehensive, *strictness]
    assert antismash_profile_flags("standard") == [*(f for f in comprehensive if f != "--cb-general"), *strictness]
    assert len(comprehensive) == 8
    # `comprehensive` is `full` without --fullhmmer and --cassis, in its own order.
    assert sorted(comprehensive) == sorted(f for f in FULL_PROFILE_OPTIONS[:10] if f not in ("--fullhmmer", "--cassis"))
    assert antismash_profile_flags("minimal") == strictness
    assert antismash_profile_flags("minimal", fullhmmer=True) == ["--fullhmmer", *strictness]
    assert antismash_profile_flags("comprehensive", fullhmmer=True)[0] == "--fullhmmer"


#: The switches of `antismash_profile_flags` (and `run_antismash`), each a toggle a profile passes. `subclusters` went
#: in T387: once no profile passed --cb-subclusters (decision 44) it changed nothing.
PROFILE_SWITCHES = ("fullhmmer", "clusterblast", "knownclusters", "smcog_trees", "asf", "tigrfam", "pfam2go", "cc_mibig")


def test_no_profile_passes_a_bacterial_only_toggle_whatever_the_switches() -> None:
    """Decisions 43 and 44 (T379, T387): no profile passes --cb-subclusters, --rre or --tfbs, under any combination of
    the switches, and there is no switch that could add one back."""
    assert [name for name in inspect.signature(antismash_profile_flags).parameters if name != "profile"] == list(
        PROFILE_SWITCHES
    )
    assert "subclusters" not in inspect.signature(run_antismash).parameters
    assert "subclusters" not in AntiSMASHTool.run_options
    for profile in ANTISMASH_PROFILES:
        for values in itertools.product((True, False), repeat=len(PROFILE_SWITCHES)):
            flags = antismash_profile_flags(profile, **dict(zip(PROFILE_SWITCHES, values, strict=True)))
            assert not set(BACTERIAL_ONLY_TOGGLES) & set(flags), (profile, values)


def test_a_switch_leaves_its_toggle_out_of_full_and_fullhmmer_changes_nothing_there() -> None:
    assert antismash_profile_flags("full", fullhmmer=True) == FULL_PROFILE_OPTIONS
    without = antismash_profile_flags("full", clusterblast=False, smcog_trees=False)
    assert without == [f for f in FULL_PROFILE_OPTIONS if f not in ("--cb-general", "--smcog-trees")]
    # --fullhmmer, --clusterhmmer and --cassis have no switch: `full` always runs them.
    assert {"--fullhmmer", "--clusterhmmer", "--cassis"} <= set(
        antismash_profile_flags(
            "full",
            clusterblast=False,
            knownclusters=False,
            smcog_trees=False,
            asf=False,
            tigrfam=False,
            pfam2go=False,
            cc_mibig=False,
        )
    )


#: RREFinder's 28 profile HMMs in antiSMASH 8.0.4 (``modules/rrefinder/data/RREFam.hmm``): each the RiPP recognition
#: element of a bacterial RiPP class (its ``DESC`` names the class's cluster), read on 2026-10-21 (T379).
RREFAM_MODELS = (
    "Bottromycin_Methyltransferase_RRE", "Cyanobactin_D_RRE", "Cytolysin_C_RRE", "Goadsporin_CD_RRE",
    "Heterocycloanthracin_C_RRE", "Lanthipeptide_LanB_RRE", "Lasso_Fused_RRE", "Mycofactocin_RRE", "NHLP_CD_RRE",
    "Other_Sactipeptide_rSAM_RRE", "Pantocin_Microcin_RRE", "Plantazolicin_C_RRE", "PlpY_RRE", "PqqD_RRE",
    "Proteusin_Epimerase_RRE", "Proteusin_Methyltransferase_RRE", "Quinohemoprotein_rSAM_RRE",
    "Ranthipeptide_rSAM_RRE", "Stand_Alone_Lasso_RRE", "Streptide_RRE", "Subtilosin_rSAM_RRE", "Thiaglutamate_B_RRE",
    "Thiaglutamate_G_RRE", "Thiaglutamate_I_RRE", "Thiopeptide_F_RRE", "Thuricin_rSAM_RRE", "Thurincin_rSAM_RRE",
    "Trifolitoxin_RRE",
)
#: The genera of the MIBiG 4.0 entries that hold the proteins of 51 of the 67 GenBank records behind SubClusterBlast's
#: 126 subclusters (T379); the other 16 records are not in MIBiG 4.0 by their proteins, and NCBI names 15 of them as
#: Streptomyces, Nocardia, Lentzea, Amycolatopsis, Salinispora, Bacillus and Photorhabdus records (the 16th,
#: GY241466, is the patent sequence of the everninomicin cluster of Micromonospora carbonacea).
SUBCLUSTER_GENERA = {
    "Actinomadura", "Actinoplanes", "Actinosynnema", "Aeromicrobium", "Amycolatopsis", "Bacillus",
    "Cylindrospermopsis", "Micromonospora", "Nonomuraea", "Nostoc", "Pseudomonas", "Saccharopolyspora",
    "Salinispora", "Streptomyces",
}
SUBCLUSTER_RECORDS_NOT_IN_MIBIG = {
    "AB032523", "AB116234", "AB253364", "AB264550", "AB360380", "AF127374", "AF187532", "AJ414559", "AJ862840",
    "AP012495", "BX571869", "FN563137", "GU233672", "GY241466", "HE589771", "NC_009380",
}


def _installed_antismash_package() -> Path:
    """The ``antismash`` package of the env ``FUNSUITE_ANTISMASH_ENV`` names (read, never imported: antiSMASH cannot
    be imported inside pytest)."""
    import os

    raw = os.environ.get("FUNSUITE_ANTISMASH_ENV")
    if not raw:
        pytest.skip("FUNSUITE_ANTISMASH_ENV is not set (a funsuite setup environment is needed)")
    prefix = Path(raw).expanduser()
    prefix = prefix.parent if prefix.name == "bin" else prefix
    mains = sorted(prefix.glob("lib/python3*/site-packages/antismash/main.py"))
    if not mains:
        pytest.skip(f"no antismash package below {prefix}")
    return mains[-1].parent


@pytest.mark.integration
def test_the_toggles_full_leaves_out_read_bacterial_only_data_in_the_installed_antismash() -> None:
    """T379, decision 43: what the classification rests on, in antiSMASH 8.0.4's own package. RREFinder's models are
    the RREs of bacterial RiPP classes; SubClusterBlast's one reference set is 126 subclusters of 67 GenBank records
    (T370's test reads the TFBS finder's matrices). And ``--taxon fungi`` turns no analysis toggle off: no module of
    the 13 reads the taxon but CASSIS, which refuses any other."""
    import re

    package = _installed_antismash_package()
    assert '__version__ = "8.0.4"' in (package / "main.py").read_text(encoding="utf-8")
    rrefam = (package / "modules/rrefinder/data/RREFam.hmm").read_text(encoding="utf-8")
    assert sorted(re.findall(r"^NAME\s+(\S+)", rrefam, flags=re.M)) == sorted(RREFAM_MODELS)
    assert "bacterial RiPP classes" in (package / "modules/rrefinder/__init__.py").read_text(encoding="utf-8")
    rows = [
        line.split("\t")
        for line in (package / "modules/clusterblast/data/sub/clusters.txt").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(rows) == 126 and len({row[0] for row in rows}) == 67
    modules = ("modules/clusterblast", "modules/cluster_compare", "modules/active_site_finder", "detection/cluster_hmmer",
               "detection/full_hmmer", "detection/tigrfam", "modules/pfam2go", "modules/rrefinder", "modules/smcog_trees",
               "modules/tfbs_finder", "detection/cassis")
    reads_taxon = sorted(
        str(source.relative_to(package))
        for module in modules
        for source in (package / module).glob("*.py")
        if "taxon" in source.read_text(encoding="utf-8")
    )
    assert reads_taxon == ["detection/cassis/__init__.py"]


@pytest.mark.integration
def test_every_subcluster_found_in_mibig_is_a_bacterial_one() -> None:
    """T379: the subclusters' proteins, looked up in the MIBiG 4.0 that ``funsuite setup`` downloads into antiSMASH's
    database tree (KnownClusterBlast's proteins, ClusterCompare's organisms): every entry they belong to is a
    bacterium's, and the records not found there are the 16 the card checked at NCBI."""
    import json

    package = _installed_antismash_package()
    databases = antismash_database_dir()
    proteins = databases / "knownclusterblast/4.0/proteins.fasta"
    entries = databases / "clustercompare/mibig/4.0/data.json"
    if not (proteins.is_file() and entries.is_file()):
        pytest.skip(f"no MIBiG 4.0 KnownClusterBlast / ClusterCompare data below {databases}")
    entry_of: dict[str, str] = {}
    with proteins.open(encoding="utf-8") as handle:
        for line in handle:
            if line.startswith(">"):
                fields = line[1:].rstrip("\n").split("|")
                for accession in (fields[4], fields[-1]):
                    entry_of.setdefault(accession.split(".")[0], fields[0])
    organism = {
        entry: (data.get("regions") or [{}])[0].get("organism")
        for entry, data in json.loads(entries.read_text(encoding="utf-8")).items()
    }
    genera: set[str] = set()
    not_found: set[str] = set()
    for line in (package / "modules/clusterblast/data/sub/clusters.txt").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record, *_middle, members = line.split("\t")
        found = {entry_of.get(member.split(".")[0]) for member in members.split(";")} - {None}
        if not found:
            not_found.add(record)
        genera |= {str(organism.get(entry) or "?").split()[0] for entry in found}
    assert not_found == SUBCLUSTER_RECORDS_NOT_IN_MIBIG
    assert genera == SUBCLUSTER_GENERA


def test_run_antismash_full_profile_command(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    meme_bin = _fake_meme_suite(tmp_path, monkeypatch)
    genome = tmp_path / "genome"
    genome.mkdir()
    touch_files(genome, "genome.gbff")

    with (
        patch("funsuite_bgc_np.mining.find_antismash_binaries", return_value=_FOUND),
        patch("funsuite_bgc_np.mining.run_process") as run,
    ):
        run_antismash(genome, output_dir=tmp_path / "results", cpus=4)

    command = run.call_args.args[0]
    start = command.index("--cb-general")
    assert command[start : start + len(FULL_PROFILE_OPTIONS)] == FULL_PROFILE_OPTIONS
    # T379, decision 43: the command holds none of the bacterial-only toggles.
    assert not set(BACTERIAL_ONLY_TOGGLES) & set(command)
    assert command.count("--hmmdetection-strictness") == 1
    assert command[start + len(FULL_PROFILE_OPTIONS) :][:2] == [
        "--executable-paths",
        f"meme={meme_bin / 'meme'},fimo={meme_bin / 'fimo'}",
    ]
    assert command[-2:] == ["--genefinding-tool", "none"]
    # antiSMASH leads its own process group, not a session: its CASSIS calls os.setpgid(0, 0) (T258).
    assert run.call_args.kwargs["new_session"] is False


def test_run_antismash_with_a_reporter_runs_it_in_its_own_process_group(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fake_meme_suite(tmp_path, monkeypatch)
    touch_files(tmp_path, "genome.gbff")
    reporter = MagicMock()
    with patch("funsuite_bgc_np.mining.find_antismash_binaries", return_value=_FOUND):
        run_antismash(tmp_path, output_dir=tmp_path / "results", reporter=reporter, log_file=tmp_path / "a.log")
    assert reporter.run_command.call_args.kwargs["new_session"] is False


#: The last lines antiSMASH 8.0.4 wrote when it refused two RefSeq files (a *Botrytis cinerea* B05.10 record and a *Penicillium rubens* Wisconsin 54-1255 record), as the run's log kept them.
ANTISMASH_REPEATED_LOCATION_OUTPUT = (
    "ERROR    02/12 14:24:51   Multiple CDS features have the same location: join{[198917:204108](+), [204158:205270](+)}\n"
    "ERROR: Multiple CDS features have the same location: join{[198917:204108](+), [204158:205270](+)}\n"
)
ANTISMASH_LONG_TRANSLATION_OUTPUT = (
    "ERROR    02/12 14:30:20   translation longer than location allows: 999 > 757: Pc21g00390\n"
    "ERROR: translation longer than location allows: 999 > 757: Pc21g00390\n"
)


def test_a_refused_annotation_is_said_in_plain_words_with_what_to_do() -> None:
    from funsuite_bgc_np.mining import ANTISMASH_INPUT_SCRIPT, antismash_input_problem

    repeated = antismash_input_problem(ANTISMASH_REPEATED_LOCATION_OUTPUT, "/data/GCF_000143535.2/GCF_000143535.2.gbff")
    assert repeated is not None
    assert "antiSMASH refused GCF_000143535.2.gbff" in repeated and "/data/" not in repeated  # the file's name, not its path
    assert "join{[198917:204108](+), [204158:205270](+)}" in repeated and "the same location" in repeated and "alternative transcript" in repeated
    assert "stops at the first it meets" in repeated and "may hold more" in repeated
    assert "FunSuite does not change an input" in repeated and ANTISMASH_INPUT_SCRIPT in repeated and "first CDS feature of each location" in repeated
    long = antismash_input_problem(ANTISMASH_LONG_TRANSLATION_OUTPUT, "GCF_000226395.1.gbff")
    assert long is not None
    assert "Pc21g00390" in long and "needs 999 bases" in long and "location holds 757" in long and "reasons given in citation" in long
    assert "FunSuite does not change an input" in long and ANTISMASH_INPUT_SCRIPT in long and "loses those genes" in long
    # a translation fault that names no gene still reads
    assert "the CDS feature has a /translation that needs 30 bases" in antismash_input_problem("translation longer than location allows: 30 > 12\n", "x.gbk")
    # nothing else is explained away: other failures, and no output at all, are the caller's own
    assert antismash_input_problem("ERROR: cannot read the databases\n", "x.gbk") is None and antismash_input_problem("", "x.gbk") is None


def test_run_antismash_raises_the_plain_reason_when_antismash_refuses_the_annotation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from funsuite_bgc_np.mining import AntismashInputError

    _fake_meme_suite(tmp_path, monkeypatch)
    touch_files(tmp_path, "genome.gbff")
    for output, words in ((ANTISMASH_REPEATED_LOCATION_OUTPUT, "the same location"), (ANTISMASH_LONG_TRANSLATION_OUTPUT, "translation")):
        reporter = MagicMock()
        reporter.run_command.side_effect = subprocess.CalledProcessError(1, ["antismash"], output=output)
        with patch("funsuite_bgc_np.mining.find_antismash_binaries", return_value=_FOUND):
            with pytest.raises(AntismashInputError, match="FunSuite does not change an input") as raised:
                run_antismash(tmp_path, output_dir=tmp_path / "results", reporter=reporter, log_file=tmp_path / "a.log")
        assert words in str(raised.value) and isinstance(raised.value.__cause__, subprocess.CalledProcessError)
        reporter.record.assert_called_once_with(tmp_path / "a.log", str(raised.value))  # the tool's own log says it too
    # a failure that is none of the two stays what it was: antiSMASH's exit status, with the command
    reporter = MagicMock()
    reporter.run_command.side_effect = subprocess.CalledProcessError(1, ["antismash"], output="ERROR: something else\n")
    with patch("funsuite_bgc_np.mining.find_antismash_binaries", return_value=_FOUND), pytest.raises(subprocess.CalledProcessError):
        run_antismash(tmp_path, output_dir=tmp_path / "results", reporter=reporter, log_file=tmp_path / "a.log")


@pytest.mark.parametrize("profile", ["comprehensive", "standard", "minimal"])
def test_a_profile_without_cassis_needs_no_meme(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, profile: str) -> None:
    monkeypatch.setenv("PATH", str(tmp_path / "nothing-here"))
    touch_files(tmp_path, "genome.gbff")

    with (
        patch("funsuite_bgc_np.mining.find_antismash_binaries", return_value=_FOUND),
        patch("funsuite_bgc_np.mining.run_process") as run,
    ):
        run_antismash(tmp_path, output_dir=tmp_path / "results", cpus=4, annotation_profile=profile)

    command = run.call_args.args[0]
    assert "--cassis" not in command and "--executable-paths" not in command
    assert command[command.index("--hmmdetection-strictness") + 1] == "relaxed"


def test_full_without_a_meme_suite_stops_before_antismash_writes_anything(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path / "nothing-here"))
    touch_files(tmp_path, "genome.gbff")

    with (
        patch("funsuite_bgc_np.mining.find_antismash_binaries", return_value=_FOUND),
        patch("funsuite_bgc_np.mining.run_process") as run,
        pytest.raises(RuntimeError, match=r"antiSMASH's CASSIS \(--cassis\) cannot be given the MEME Suite"),
    ):
        run_antismash(tmp_path, output_dir=tmp_path / "results", cpus=4)

    run.assert_not_called()
    # Nothing is written: the empty directory the run starts with does not stop a later run.
    assert not any((tmp_path / "results" / tmp_path.name / "antismash").iterdir())


def test_an_unknown_profile_is_refused_before_antismash_writes_anything(tmp_path: Path) -> None:
    touch_files(tmp_path, "genome.gbff")
    with (
        patch("funsuite_bgc_np.mining.find_antismash_binaries", return_value=_FOUND),
        patch("funsuite_bgc_np.mining.run_process") as run,
        pytest.raises(ValueError, match="Choose from: 'full', 'comprehensive', 'standard', 'minimal'"),
    ):
        run_antismash(tmp_path, output_dir=tmp_path / "results", annotation_profile="everything")
    run.assert_not_called()
    # Nothing is written: the empty directory the run starts with does not stop a later run.
    assert not any((tmp_path / "results" / tmp_path.name / "antismash").iterdir())


def test_the_meme_of_antismash_cassis_is_held_to_antismash_s_own_rule(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """T258: the same MEME 4.11.2 rule as cassis.pl (T257), on the binaries FUNSUITE_MEME_DIR names."""
    _fake_meme_suite(tmp_path / "good", monkeypatch)
    assert antismash_meme_problems() == []

    _fake_meme_suite(tmp_path / "old", monkeypatch, meme="4.12.0")
    problems = antismash_meme_problems()
    assert len(problems) == 1 and "is MEME 4.12.0, but CASSIS runs with MEME 4.11.2 exactly" in problems[0]

    monkeypatch.delenv("FUNSUITE_MEME_DIR")
    monkeypatch.setenv("PATH", str(tmp_path / "nothing-here"))
    problems = antismash_meme_problems()
    assert len(problems) == 2
    assert all("FUNSUITE_MEME_DIR" in problem and "workflow/envs/meme.yaml" in problem for problem in problems)
    assert all("comprehensive, standard and minimal do not run CASSIS" in problem for problem in problems)


def test_a_meme_path_executable_paths_cannot_carry_is_refused(tmp_path: Path) -> None:
    """antiSMASH splits --executable-paths on ',' and '=' (`get_executable_paths`, 8.0.4)."""
    for odd in ("a,b", "a=b"):
        binaries = {"meme": f"/x/{odd}/bin/meme", "fimo": "/x/bin/fimo"}
        assert any("cannot carry the path" in problem for problem in antismash_meme_problems(binaries, {"meme": "4.11.2", "fimo": "4.11.2"}))
        with pytest.raises(RuntimeError, match="cannot be given the MEME Suite"):
            antismash_executable_paths(binaries)
    assert antismash_executable_paths({"meme": "/m/bin/meme", "fimo": "/m/bin/fimo"}) == [
        "--executable-paths",
        "meme=/m/bin/meme,fimo=/m/bin/fimo",
    ]


def test_prepare_antismash_verifies_the_meme_only_for_a_profile_that_runs_cassis(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fake_meme_suite(tmp_path, monkeypatch, meme="4.12.0")
    with (
        patch("funsuite_bgc_np.mining.find_antismash_binaries", return_value={"antismash": "a", "download-antismash-databases": "d"}),
        patch("funsuite_bgc_np.mining.check_antismash_databases", return_value=True),
    ):
        with pytest.raises(RuntimeError, match="antiSMASH failed pre-flight verification:\n  - .* is MEME 4.12.0"):
            prepare_antismash()
        with pytest.raises(RuntimeError, match="is MEME 4.12.0"):
            prepare_antismash(annotation_profile="full")
        for profile in ("comprehensive", "standard", "minimal"):
            prepare_antismash(annotation_profile=profile)


def test_check_antismash_databases_comprehensive(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # The databases live in their own root, never inside an environment's antismash package.
    db_dir = tmp_path / "databases"
    monkeypatch.setenv(ANTISMASH_DB_DIR_VAR, str(db_dir))
    assert antismash_database_dir() == db_dir
    assert check_antismash_databases() is False
    db_dir.mkdir()
    # Incomplete databases
    assert check_antismash_databases() is False

    # Add only pfam
    (db_dir / "pfam").mkdir()
    assert check_antismash_databases() is False

    # Add all required
    (db_dir / "knownclusterblast").mkdir()
    (db_dir / "clusterblast").mkdir()
    (db_dir / "tigrfam").mkdir()
    (db_dir / "nrps_pks").mkdir()
    assert check_antismash_databases() is True


def test_antismash_cli_annotation_options() -> None:
    parser = build_parser()
    args_anti = parser.parse_args(
        [
            "antismash",
            "data/genomes/NC_007194.1",
            "--annotation-profile",
            "standard",
            "--fullhmmer",
            "--no-clusterblast",
            "--no-smcog-trees",
        ]
    )
    assert args_anti.command == "antismash"
    assert args_anti.annotation_profile == "standard"
    assert parser.parse_args(["antismash", "genome"]).annotation_profile == "full"
    assert parser.parse_args(["bgc-mining", "genome"]).antismash_annotation_profile == "full"
    assert parser.parse_args(["antismash", "genome", "--annotation-profile", "full"]).annotation_profile == "full"
    with pytest.raises(SystemExit):
        parser.parse_args(["antismash", "genome", "--annotation-profile", "everything"])
    assert args_anti.fullhmmer is True
    assert args_anti.clusterblast is False
    assert args_anti.smcog_trees is False

    args_mine = parser.parse_args(
        [
            "bgc-mining",
            "data/genomes/NC_007194.1",
            "--tools",
            "antismash",
            "--antismash-annotation-profile",
            "minimal",
            "--antismash-fullhmmer",
            "--antismash-no-clusterblast",
        ]
    )
    assert args_mine.command == "bgc-mining"
    assert args_mine.antismash_annotation_profile == "minimal"
    assert args_mine.antismash_fullhmmer is True
    assert args_mine.antismash_no_clusterblast is True


def test_run_antismash_accepts_arbitrary_kwargs(tmp_path: Path) -> None:
    touch_files(tmp_path, "genome.gbff")

    with (
        patch("funsuite_bgc_np.mining.shutil.which", return_value="antismash"),
        patch("funsuite_bgc_np.mining.run_process") as run,
    ):
        # Should not raise TypeError when tool-agnostic or other tool kwargs are passed
        result = run_antismash(
            tmp_path,
            output_dir=tmp_path / "results",
            cpus=4,
            cassis_gap_length=2,
            cassis_max_frequency=0.01,
            starfish_evalue=1e-4,
            funbgcex_mode="all",
        )

    assert result == tmp_path / "results" / tmp_path.name / "antismash"
    run.assert_called_once()


def test_discover_bgcs_forwards_tool_kwargs(tmp_path: Path) -> None:
    sample_dir = tmp_path / "sample_01"
    sample_dir.mkdir()
    touch_files(sample_dir, "genome.gbff")

    with (
        patch("funsuite_bgc_np.mining.shutil.which", return_value="antismash"),
        patch("funsuite_bgc_np.mining.run_process") as run,
    ):
        discover_bgcs(
            [sample_dir],
            output_dir=tmp_path / "results",
            cpus=4,
            tools=["antismash"],
            cassis_gap_length=2,
            cassis_max_frequency=0.01,
            starfish_sketch_merge_bp=5000,
            mode="all",
        )

    run.assert_called_once()


def test_discover_bgcs_multi_tool_reporting_and_log_isolation(tmp_path: Path) -> None:
    sample_dir = tmp_path / "sample_01"
    sample_dir.mkdir()
    touch_files(sample_dir, "genome.gbff")

    from funsuite_bgc_np.base import BaseTool, registry
    from funsuite_bgc_np.reporting import PipelineReporter

    class MockToolA(BaseTool):
        name = "mocka"
        step = "bgc_mining"
        step_name = "BGC Identification"
        description = "Mock Tool A"

        def check_dependencies(self) -> bool:
            return True

        def bootstrap(self, reporter=None):
            pass

        def run(self, input_path, output_dir, reporter=None, log_file=None, **kwargs):
            if reporter and log_file:
                reporter.progress("MockToolA analyzed contigs", log_file=log_file)
            out = Path(output_dir) / Path(input_path).name
            out.mkdir(parents=True, exist_ok=True)
            return out

    class MockToolB(BaseTool):
        name = "mockb"
        step = "bgc_mining"
        step_name = "BGC Identification"
        description = "Mock Tool B"

        def check_dependencies(self) -> bool:
            return True

        def bootstrap(self, reporter=None):
            pass

        def run(self, input_path, output_dir, reporter=None, log_file=None, **kwargs):
            if reporter and log_file:
                reporter.progress("MockToolB detected anchors", log_file=log_file)
            out = Path(output_dir) / Path(input_path).name
            out.mkdir(parents=True, exist_ok=True)
            return out

    registry.register(MockToolA())
    registry.register(MockToolB())

    reporter = PipelineReporter(tmp_path / "logs")
    reporter.initialization("Verified mock tools")
    reporter.complete_initialization()

    res = discover_bgcs(
        [sample_dir],
        output_dir=tmp_path / "results",
        tools=["mocka", "mockb"],
        reporter=reporter,
    )

    reporter.complete_step("bgc_mining")
    reporter.close()

    assert "mocka" in res
    assert "mockb" in res

    # Check that initialization log has NO tool progress
    init_content = reporter.initialization_log.read_text()
    assert "Verified mock tools" in init_content
    assert "MockToolA analyzed contigs" not in init_content
    assert "MockToolB detected anchors" not in init_content

    # Check that tool log files were created separately
    bgc_mining_dir = reporter.run_dir / "bgc_mining"
    assert bgc_mining_dir.is_dir()
    tool_logs = list(bgc_mining_dir.glob("tool_*.log"))
    # One log per mining tool, and the consolidation's own: it reports each stage it runs as a tool
    # (here only the consensus merge: no candidate to search or cluster, T153), with a log of its own.
    assert sorted(f.name for f in tool_logs if "mock" in f.name) == [
        "tool_01_mocka_sample_01.log",
        "tool_02_mockb_sample_01.log",
    ]
    # ... numbered after the mining tools, not from 1 again (T168).
    assert [f.name for f in tool_logs if "mock" not in f.name] == ["tool_03_funsuite_consensus_merge.log"]

    log_a = next(f for f in tool_logs if "mocka" in f.name)
    log_b = next(f for f in tool_logs if "mockb" in f.name)

    assert "MockToolA analyzed contigs" in log_a.read_text()
    assert "MockToolB detected anchors" not in log_a.read_text()

    assert "MockToolB detected anchors" in log_b.read_text()
    assert "MockToolA analyzed contigs" not in log_b.read_text()

    # Clean up mock tools from singleton registry
    registry._tools.pop("mocka", None)
    registry._tools.pop("mockb", None)


def test_discover_bgcs_numbers_the_consolidation_stages_after_the_mining_tools(tmp_path: Path) -> None:
    """T168: `funsuite bgc-mining` printed `Tool 1/1: ANTISMASH` and then `Tool 1/4: MIBiG ...`, as if it started
    again. The consolidation's stages continue the numbers of the mining tools, and the reporter is asked for
    nothing new (a reporter that only knows start_tool / complete_tool keeps working)."""
    from funsuite_bgc_np.base import BaseTool, registry
    from funsuite_bgc_np.reporting import PipelineReporter

    sample_dir = tmp_path / "sample_01"
    sample_dir.mkdir()
    touch_files(sample_dir, "genome.gbff")

    class MockNumbered(BaseTool):
        name = "mocknum"
        step = "bgc_mining"
        step_name = "BGC Identification"
        description = "Mock tool"

        def check_dependencies(self) -> bool:
            return True

        def bootstrap(self, reporter=None):
            pass

        def run(self, input_path, output_dir, reporter=None, log_file=None, **kwargs):
            out = Path(output_dir) / Path(input_path).name
            out.mkdir(parents=True, exist_ok=True)
            return out

    class Recorder(PipelineReporter):
        def __init__(self, root: Path) -> None:
            super().__init__(root)
            self.events: list[tuple[str, int, int, str]] = []

        def start_tool(self, step, tool, tool_count, name):
            self.events.append(("start", tool, tool_count, name))
            return super().start_tool(step, tool, tool_count, name)

        def complete_tool(self, step, tool, tool_count, name, details=None):
            self.events.append(("complete", tool, tool_count, name))
            super().complete_tool(step, tool, tool_count, name, details=details)

    registry.register(MockNumbered())
    try:
        reporter = Recorder(tmp_path / "logs")
        discover_bgcs([sample_dir], output_dir=tmp_path / "results", tools=["mocknum"], reporter=reporter)
        reporter.close()
    finally:
        registry._tools.pop("mocknum", None)

    # No candidate to search or cluster: the consolidation reports its merge only, as the tool after the mining one.
    assert reporter.events == [
        ("start", 1, 1, "MOCKNUM"),
        ("complete", 1, 1, "MOCKNUM"),
        ("start", 2, 2, "FunSuite consensus merge"),
        ("complete", 2, 2, "FunSuite consensus merge"),
    ]


def test_tools_before_is_set_by_discover_bgcs_and_is_no_option_of_mine(capsys: pytest.CaptureFixture[str]) -> None:
    """The number of mining tools reaches the consolidation as a reserved keyword, never as an option: `bgc-mining`
    (and a direct `discover_bgcs` call) refuse it by name, like `reporter` and `log_file`."""
    from funsuite_bgc_np.mining import CONSOLIDATION_ARGUMENTS, check_bgc_mining_options, bgc_mining_option_names

    assert "tools_before" in CONSOLIDATION_ARGUMENTS
    assert "tools_before" not in bgc_mining_option_names()
    with pytest.raises(TypeError, match="sets tools_before itself"):
        check_bgc_mining_options({"tools_before": 3})
    with pytest.raises(SystemExit):
        build_parser().parse_args(["bgc-mining", "genome.gbk", "--tools-before", "3"])
    assert "--tools-before" not in build_parser().format_help()
    capsys.readouterr()


def test_discover_bgcs_filters_non_mining_tools(tmp_path: Path) -> None:
    """Verify that discover_bgcs safely strips non-mining tools (bigscape, consensus) without KeyError."""
    from funsuite_bgc_np.base import registry, BaseTool

    sample_dir = tmp_path / "sample"
    sample_dir.mkdir()
    touch_files(sample_dir, "genome.fna", "genes.gff3")

    class MockMiningTool(BaseTool):
        name = "mockmining"
        step = "bgc_mining"
        step_name = "BGC Identification"
        description = "Mock Mining Tool"

        def check_dependencies(self) -> bool:
            return True

        def bootstrap(self, reporter=None):
            pass

        def run(self, input_path, output_dir, reporter=None, log_file=None, **kwargs):
            out = Path(output_dir) / Path(input_path).name
            out.mkdir(parents=True, exist_ok=True)
            return out

    registry.register(MockMiningTool())

    try:
        # Pass non-mining tools like bigscape and consensus along with mockmining
        # When 1 mining tool is executed, discover_bgcs returns results[tool_name] (list of Paths)
        res = discover_bgcs(
            [sample_dir],
            output_dir=tmp_path / "results",
            tools=["mockmining", "bigscape", "consensus"],
            consolidate=False,
        )
        assert isinstance(res, list)
        assert len(res) == 1
        assert res[0].name == "sample"
    finally:
        registry._tools.pop("mockmining", None)




def _fake_antismash_run(self, genome, output_dir, **kwargs):
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    return out


def test_discover_bgcs_raises_when_consolidation_fails(tmp_path: Path) -> None:
    """A consolidation error (here BiG-SCAPE) fails the run instead of ending as a warning."""
    sample_dir = tmp_path / "sample_01"
    sample_dir.mkdir()
    touch_files(sample_dir, "genome.gbff")
    reporter = MagicMock()

    with (
        patch.object(AntiSMASHTool, "run", _fake_antismash_run),
        patch(
            "funsuite_bgc_np.consolidation.consolidate_sample",
            side_effect=RuntimeError("BiG-SCAPE exited with status 1"),
        ),
        pytest.raises(RuntimeError, match="sample sample_01: BiG-SCAPE exited with status 1"),
    ):
        discover_bgcs(
            [sample_dir], output_dir=tmp_path / "results", tools=["antismash"], reporter=reporter
        )

    reporter.warn.assert_called_once()
    assert "sample_01" in reporter.warn.call_args.args[0]


def test_discover_bgcs_consolidates_every_genome_before_raising(tmp_path: Path) -> None:
    """Every genome is still consolidated; the error then names all failed samples."""
    genomes = []
    for name in ("sample_a", "sample_b"):
        genome_dir = tmp_path / name
        genome_dir.mkdir()
        touch_files(genome_dir, "genome.gbff")
        genomes.append(genome_dir)

    def fail(sample_dir, **kwargs):
        raise ValueError(f"unparseable output in {Path(sample_dir).name}")

    with (
        patch.object(AntiSMASHTool, "run", _fake_antismash_run),
        patch("funsuite_bgc_np.consolidation.consolidate_sample", side_effect=fail) as consolidate,
        pytest.raises(RuntimeError) as excinfo,
    ):
        discover_bgcs(genomes, output_dir=tmp_path / "results", tools=["antismash"])

    assert consolidate.call_count == 2
    message = str(excinfo.value)
    assert "sample sample_a: unparseable output in sample_a" in message
    assert "sample sample_b: unparseable output in sample_b" in message
    assert isinstance(excinfo.value.__cause__, ValueError)


def test_discover_bgcs_reads_every_tool_directory_present_when_it_consolidates(tmp_path: Path) -> None:
    """T146: ``funsuite bgc-mining`` and the web runner give the consolidation no ``only``, so it reads every
    tool directory of the sample (incremental use: mine with one tool, later with another, consolidate
    both). Only the ``bgc_consolidation`` rule restricts it, through ``funsuite consolidate --only``."""
    sample_dir = tmp_path / "sample_01"
    sample_dir.mkdir()
    touch_files(sample_dir, "genome.gbff")

    with (
        patch.object(AntiSMASHTool, "run", _fake_antismash_run),
        patch("funsuite_bgc_np.consolidation.consolidate_sample") as consolidate,
    ):
        discover_bgcs([sample_dir], output_dir=tmp_path / "results", tools=["antismash"])

    consolidate.assert_called_once()
    assert "only" not in consolidate.call_args.kwargs


# ------------------------------------------------------------------------------
# T104: every option discover_bgcs takes belongs to a BGC Mining tool or the consolidation, and
# the consolidation gets each keyword once (the `funsuite bgc-mining` regression found in T98).
# ------------------------------------------------------------------------------


def _recording_consolidation(calls: list[dict]):
    """A stand-in for ``consolidate_sample`` that records the call bound to the real signature."""
    from funsuite_bgc_np.consolidation import etl

    signature = inspect.signature(etl.consolidate_sample)

    def record(*args, **kwargs):
        calls.append(dict(signature.bind(*args, **kwargs).arguments))

    return record


@pytest.mark.parametrize(
    ("flags", "run_corefinder"),
    [
        ([], False),
        (["--run-corefinder"], True),
        (["--skip-corefinder"], False),
        (["--run-corefinder", "--skip-corefinder"], False),
        (["--tools", "antismash,corefinder"], True),
    ],
)
def test_mine_reaches_the_consolidation_with_each_option_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, flags: list[str], run_corefinder: bool
) -> None:
    """The real `funsuite bgc-mining` argument path down to consolidate_sample. It used to pass both
    run_corefinder and skip_corefinder, and discover_bgcs forwarded the second one again:
    `consolidate_sample() got multiple values for keyword argument 'skip_corefinder'`."""
    from funsuite_bgc_np import cli

    monkeypatch.setattr(cli, "ensure_tool_ready", lambda *a, **k: None)
    monkeypatch.setattr(cli, "prepare_antismash", lambda *a, **k: None)
    monkeypatch.setattr(cli, "prepare_corefinder", lambda *a, **k: None)
    calls: list[dict] = []
    monkeypatch.setattr("funsuite_bgc_np.consolidation.consolidate_sample", _recording_consolidation(calls))
    monkeypatch.setattr(AntiSMASHTool, "run", _fake_antismash_run)
    genome = tmp_path / "NC_000001.1"
    genome.mkdir()
    touch_files(genome, "genome.gbff")
    argv = ["bgc-mining", str(genome), "--output-dir", str(tmp_path / "results"), "--log-dir", str(tmp_path / "logs")]
    argv += ["--cpus", "3", "--skip-bigscape", "--mibig-evalue", "1e-7", *flags]

    assert cli.main(argv) == 0

    assert len(calls) == 1
    call = calls[0]
    assert call["sample_dir"] == (tmp_path / "results" / "NC_000001.1").resolve()
    assert call["run_corefinder"] is run_corefinder and call["skip_corefinder"] is not run_corefinder
    assert call["run_bigscape"] is False and call["skip_bigscape"] is True
    assert call["run_mibig_blast"] is True and call["skip_mibig_blast"] is False
    assert call["mibig_evalue"] == 1e-7
    assert call["mibig_threads"] == 3 and call["bigscape_cores"] == 3


@pytest.mark.parametrize(("flags", "expected"), [(["--timeout-min", "7"], 7.0), ([], None)])
def test_mine_timeout_min_reaches_every_tool_and_the_consolidation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, flags: list[str], expected: float | None
) -> None:
    """T117: `funsuite bgc-mining --timeout-min N` is one limit per tool run: the BGC Mining tools and the
    consolidation all get N; left out, `None` reaches them and each keeps its own
    TOOL_TIMEOUTS_MIN limit (antiSMASH 2880, f-BGM 1440, ...), as before the option existed."""
    from funsuite_bgc_np import cli

    monkeypatch.setattr(cli, "ensure_tool_ready", lambda *a, **k: None)
    monkeypatch.setattr(cli, "prepare_antismash", lambda *a, **k: None)
    calls: list[dict] = []
    monkeypatch.setattr("funsuite_bgc_np.consolidation.consolidate_sample", _recording_consolidation(calls))
    tool_options: list[dict] = []

    def antismash_run(self, genome, output_dir, **kwargs):
        tool_options.append(kwargs)
        return _fake_antismash_run(self, genome, output_dir)

    monkeypatch.setattr(AntiSMASHTool, "run", antismash_run)
    genome = tmp_path / "NC_000001.1"
    genome.mkdir()
    touch_files(genome, "genome.gbff")
    argv = ["bgc-mining", str(genome), "--output-dir", str(tmp_path / "results"), "--log-dir", str(tmp_path / "logs")]

    assert cli.main([*argv, *flags]) == 0

    assert [options["timeout_min"] for options in tool_options] == [expected]
    assert [call["timeout_min"] for call in calls] == [expected]


def test_every_bgc_mining_tool_takes_the_timeout_that_mine_passes_on() -> None:
    """`discover_bgcs(timeout_min=N)` gives N to each tool only if the tool names it."""
    from funsuite_bgc_np.base import registry
    from funsuite_bgc_np.consolidation.etl import CONSOLIDATE_SAMPLE_OPTIONS
    from funsuite_bgc_np.mining import register_bgc_mining_tools

    register_bgc_mining_tools()
    tools = registry.list_tools(step="bgc_mining")
    assert {tool.name for tool in tools} >= {"antismash", "fbgm", "funbgcex", "icsbgc", "cassis", "starfish"}
    assert not {"smips", "interproscan"} & {tool.name for tool in tools}  # decision 41 (T316)
    assert [tool.name for tool in tools if "timeout_min" not in tool.run_options] == []
    assert "timeout_min" in CONSOLIDATE_SAMPLE_OPTIONS


def test_mine_timeout_min_is_validated_and_says_what_it_bounds(capsys: pytest.CaptureFixture[str]) -> None:
    parser = build_parser()
    assert parser.parse_args(["bgc-mining", "g"]).timeout_min is None  # no limit of its own: each tool keeps its own
    assert parser.parse_args(["bgc-mining", "g", "--timeout-min", "90"]).timeout_min == 90.0
    for bad in ("0", "-5", "soon"):
        with pytest.raises(SystemExit):
            parser.parse_args(["bgc-mining", "g", "--timeout-min", bad])
    capsys.readouterr()
    with pytest.raises(SystemExit):
        parser.parse_args(["bgc-mining", "--help"])
    help_text = " ".join(capsys.readouterr().out.split())
    assert "--timeout-min" in help_text
    assert "each BGC Mining tool run" in help_text and "not one limit for the whole command" in help_text
    assert "default: each tool's own limit" in help_text


def test_mine_refuses_a_bad_funbgcex_pfam_name_before_any_tool_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """T117: a FunBGCeX name upstream would prompt about fails in the pre-flight of `funsuite
    mine`, not after the tools that run before FunBGCeX."""
    from funsuite_bgc_np import cli

    monkeypatch.setattr(cli, "ensure_tool_ready", lambda *a, **k: None)
    monkeypatch.setattr(cli, "prepare_antismash", lambda *a, **k: None)
    launcher = ["python", "-m", "funsuite_bgc_np.funbgcex_launcher"]
    monkeypatch.setattr(cli, "prepare_funbgcex", lambda *a, **k: launcher)
    package = tmp_path / "funbgcex"
    hmm = package / "data" / "hmm" / "fungalSM" / "fungalSM.hmm"
    hmm.parent.mkdir(parents=True)
    hmm.write_text("NAME  PKS_AT\nNAME  PKS_KS\n", encoding="utf-8")
    monkeypatch.setattr("funsuite_bgc_np.funbgcex.module_location", lambda *a, **k: package)
    ran = MagicMock()
    monkeypatch.setattr(AntiSMASHTool, "run", ran)
    genome = tmp_path / "NC_000001.1"
    genome.mkdir()
    touch_files(genome, "genome.gbff")
    argv = ["bgc-mining", str(genome), "--tools", "antismash,funbgcex", "--output-dir", str(tmp_path / "results")]
    argv += ["--log-dir", str(tmp_path / "logs"), "--funbgcex-mode", "pfam"]

    with pytest.raises(ValueError, match="Closest names: PKS_KS"):
        cli.main([*argv, "--funbgcex-pfam", "PKS_K"])
    ran.assert_not_called()


def test_mine_icsbgc_evalue_reaches_the_anchor_scan(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`funsuite bgc-mining --icsbgc-evalue` is the PF05141 threshold of `funsuite icsbgc --evalue`;
    left out, the scan runs on TOOL_DEFAULTS["icsbgc"]["evalue"]."""
    from funsuite_bgc_np import cli, icsbgc
    from funsuite_bgc_np.defaults import TOOL_DEFAULTS

    monkeypatch.setattr(cli, "ensure_tool_ready", lambda *a, **k: None)
    monkeypatch.setattr(cli, "prepare_icsbgc", lambda *a, **k: None)
    scans: list[dict] = []

    def fake_run_icsbgc(genome, output_dir, **kwargs):
        scans.append(kwargs)
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        return Path(output_dir)

    monkeypatch.setattr(icsbgc, "run_icsbgc", fake_run_icsbgc)
    genome = tmp_path / "NC_000001.1"
    genome.mkdir()
    touch_files(genome, "genome.gbff")
    argv = ["bgc-mining", str(genome), "--tools", "icsbgc", "--icsbgc-skip-cassis", "--no-consolidate"]
    argv += ["--output-dir", str(tmp_path / "results")]

    assert cli.main([*argv, "--log-dir", str(tmp_path / "logs1"), "--icsbgc-evalue", "1e-3"]) == 0
    assert cli.main([*argv, "--log-dir", str(tmp_path / "logs2")]) == 0

    assert [scan["evalue_threshold"] for scan in scans] == [1e-3, TOOL_DEFAULTS["icsbgc"]["evalue"]]
    assert all(scan["skip_cassis"] is True for scan in scans)


@pytest.mark.parametrize(
    ("option", "hint"),
    [
        ("pred_score_top_rato", "did you mean 'pred_score_top_ratio'?"),
        ("funbgcex_mode", "'funbgcex_mode'"),  # FunBGCeX's option is `mode`
        ("starfish_evalue", "'starfish_evalue'"),  # removed with the heuristic engine (T30)
        ("bigscape_cutof", "did you mean 'bigscape_cutoff'?"),
    ],
)
def test_discover_bgcs_refuses_an_unknown_option_before_any_tool_runs(
    tmp_path: Path, option: str, hint: str
) -> None:
    sample_dir = tmp_path / "sample_01"
    sample_dir.mkdir()
    touch_files(sample_dir, "genome.gbff")
    tool_run = MagicMock()

    with patch.object(AntiSMASHTool, "run", tool_run), pytest.raises(TypeError) as excinfo:
        discover_bgcs([sample_dir], output_dir=tmp_path / "results", tools="antismash,fbgm", **{option: 0.1})

    assert repr(option) in str(excinfo.value) and hint in str(excinfo.value)
    tool_run.assert_not_called()
    assert not (tmp_path / "results").exists()


@pytest.mark.parametrize("option", ["log_file", "assembly_path", "sample_dir", "tool_idx"])
def test_discover_bgcs_refuses_what_it_sets_itself(tmp_path: Path, option: str) -> None:
    tool_run = MagicMock()
    with patch.object(AntiSMASHTool, "run", tool_run), pytest.raises(TypeError, match=f"sets {option} itself"):
        discover_bgcs([tmp_path], output_dir=tmp_path / "results", tools="antismash", **{option: "x"})
    tool_run.assert_not_called()


@pytest.mark.parametrize(
    ("switches", "expected"),
    [
        ({}, {"mibig_blast": True, "bigscape": True, "corefinder": False}),
        ({"skip_corefinder": False}, {"mibig_blast": True, "bigscape": True, "corefinder": True}),
        ({"run_corefinder": True, "skip_corefinder": False}, {"mibig_blast": True, "bigscape": True, "corefinder": True}),
        ({"run_bigscape": False, "skip_mibig_blast": True}, {"mibig_blast": False, "bigscape": False, "corefinder": False}),
        ({"run_mibig_blast": False, "skip_mibig_blast": True}, {"mibig_blast": False, "bigscape": True, "corefinder": False}),
    ],
)
def test_discover_bgcs_resolves_each_consolidation_switch_once(
    tmp_path: Path, switches: dict, expected: dict
) -> None:
    sample_dir = tmp_path / "sample_01"
    sample_dir.mkdir()
    touch_files(sample_dir, "genome.gbff")
    calls: list[dict] = []
    with (
        patch.object(AntiSMASHTool, "run", _fake_antismash_run),
        patch("funsuite_bgc_np.consolidation.consolidate_sample", _recording_consolidation(calls)),
    ):
        discover_bgcs([sample_dir], output_dir=tmp_path / "results", tools="antismash", **switches)

    for stage, runs in expected.items():
        assert calls[0][f"run_{stage}"] is runs, stage
        assert calls[0][f"skip_{stage}"] is not runs, stage


def test_discover_bgcs_refuses_contradicting_switches_before_any_tool_runs(tmp_path: Path) -> None:
    tool_run = MagicMock()
    with (
        patch.object(AntiSMASHTool, "run", tool_run),
        pytest.raises(ValueError, match="run_corefinder=True contradicts skip_corefinder=True"),
    ):
        discover_bgcs([tmp_path], output_dir=tmp_path / "results", run_corefinder=True, skip_corefinder=True)
    tool_run.assert_not_called()


def test_every_bgc_mining_tool_declares_the_options_its_run_takes() -> None:
    """Each BGC Mining tool names the options it picks out of discover_bgcs's shared bag; a picked
    name is one its run function takes, and every run takes the time limit (T88)."""
    from funsuite_bgc_np import cassis, corefinder, fbgm, funbgcex, icsbgc, mining, starfish
    from funsuite_bgc_np.base import TOOL_RUN_ARGUMENTS, registry

    mining.register_bgc_mining_tools()
    tools = {tool.name: tool for tool in registry.list_tools(step="bgc_mining")}
    assert set(mining.BGC_MINING_TOOL_MODULES) | {"antismash"} <= set(tools)
    assert "smips" not in tools and "interproscan" not in tools  # decision 41 (T316)
    runs = {
        "antismash": mining.run_antismash,
        "fbgm": fbgm.run_fbgm,
        "funbgcex": funbgcex.run_funbgcex,
        "icsbgc": icsbgc.run_icsbgc,
        "cassis": cassis.run_cassis,
        "starfish": starfish.run_starfish,
        "corefinder": corefinder.annotate_with_corefinder,
    }
    for name, run in runs.items():
        options = tools[name].run_options
        assert "timeout_min" in options, name
        assert not options & TOOL_RUN_ARGUMENTS, name
        assert "timeout_min" in inspect.signature(run).parameters, name
    for kwarg_map, run in (
        (icsbgc._ICSBGC_KWARG_MAP, icsbgc.run_icsbgc),
        (cassis._CASSIS_KWARG_MAP, cassis.run_cassis),
    ):
        # run_icsbgc reads sample_name from its **kwargs; every other target is a named parameter.
        assert set(kwarg_map.values()) - {"sample_name"} <= set(inspect.signature(run).parameters), run.__name__
    assert starfish.starfish_options_from_kwargs({"timeout_min": 5.0, "cpus": 2}) == {"threads": 2, "timeout_min": 5.0}
    assert "timeout_min" in icsbgc.icsbgc_options_from_kwargs({"timeout_min": 5.0})


# ---------------------------------------------------------------------------
# setup_antismash skips the downloader on a complete database (T137)
# ---------------------------------------------------------------------------

#: What the stub ``antismash --check-prereqs`` prints and returns when everything is in place.
_PREREQS_OK = 'echo "All prerequisites satisfied"'
#: antiSMASH's own words for a failed check (``main.py``: stdout line, status 1; the module's
#: error goes to the log, i.e. standard error, with upstream's spelling "preqrequisite").
_PREREQS_FAILED = (
    'echo "ERROR 01/10 antismash.modules.nrps_pks: preqrequisite failure: Failed to locate svm" >&2\n'
    'echo "Some module prerequisites not satisfied"\n'
    "exit 1"
)


@dataclass
class StubAntismash:
    """A fake ``funsuite-antismash`` env: its three programs append what they were asked to a log."""

    db: Path
    log: Path
    prefix: Path

    def calls(self) -> list[str]:
        return self.log.read_text().splitlines() if self.log.exists() else []

    @property
    def downloads(self) -> list[str]:
        return [call for call in self.calls() if call.startswith("download ")]

    @property
    def checks(self) -> list[str]:
        return [call for call in self.calls() if call.startswith("antismash ")]


def _stub_antismash(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    check: str = _PREREQS_OK,
    js: str = "echo found",
    filled: bool = True,
    downloader: str = "",
) -> StubAntismash:
    """``antismash``, ``download-antismash-databases`` and the env's ``python`` as shell scripts.

    ``check`` is the body of ``antismash --check-prereqs``, ``js`` the answer of the
    ``antismash.js`` lookup that runs in the env's interpreter, ``downloader`` the rest of the
    body of ``download-antismash-databases`` (e.g. a failure, as offline). ``filled`` puts a file
    under the database root, so it is neither absent nor empty.
    """
    log = tmp_path / "calls.log"
    env_bin = tmp_path / "funsuite-antismash" / "bin"
    env_bin.mkdir(parents=True)
    scripts = {
        "antismash": f'#!/bin/sh\necho "antismash $*" >> "{log}"\n{check}\n',
        "download-antismash-databases": f'#!/bin/sh\necho "download $*" >> "{log}"\n{downloader}\n',
        "python": f'#!/bin/sh\necho "probe $3" >> "{log}"\n{js}\n',
    }
    for name, body in scripts.items():
        (env_bin / name).write_text(body)
        (env_bin / name).chmod(0o755)
    db = tmp_path / "antismash-databases"
    if filled:
        (db / "pfam").mkdir(parents=True)
        (db / "pfam" / "Pfam-A.hmm").write_text("HMMER3/f\n")
    monkeypatch.setenv(ANTISMASH_ENV_VAR, str(env_bin.parent))
    monkeypatch.setenv(ANTISMASH_DB_DIR_VAR, str(db))
    return StubAntismash(db=db, log=log, prefix=env_bin.parent)


def test_complete_databases_skip_the_downloader_and_say_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    stub = _stub_antismash(tmp_path, monkeypatch)
    meme_bin = _fake_meme_suite(tmp_path, monkeypatch)

    setup_antismash()

    # upstream's own check with the options of a default run (T258: the `full` profile, CASSIS with the MEME Suite
    # of FUNSUITE_MEME_DIR), then upstream's own lookup of antismash.js; the downloader never ran
    check = " ".join(
        [
            "antismash --check-prereqs --databases",
            str(stub.db),
            "--taxon fungi",
            *FULL_PROFILE_OPTIONS,
            f"--executable-paths meme={meme_bin / 'meme'},fimo={meme_bin / 'fimo'}",
        ]
    )
    assert stub.calls() == [check, f"probe {stub.db}"]
    out = capsys.readouterr().out
    assert f"antiSMASH databases complete in {stub.db}" in out
    assert "the options of a default run, CASSIS with MEME" in out
    assert "All prerequisites satisfied" in out
    assert "nothing to download" in out


@pytest.mark.parametrize(("meme", "why"), [(None, "not on PATH"), ("4.12.0", "is MEME 4.12.0")])
def test_a_meme_that_cannot_run_is_left_out_of_the_check_and_never_downloads(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    meme: str | None,
    why: str,
) -> None:
    """T258: a MEME Suite antiSMASH's CASSIS cannot run with is no database problem. The check runs without
    --cassis, so a complete database tree is still called complete and the downloader (which cannot repair a MEME)
    is not run; the antiSMASH health check is what reports the MEME."""
    stub = _stub_antismash(tmp_path, monkeypatch)
    if meme is None:
        monkeypatch.setenv("PATH", str(tmp_path / "nothing-here"))
    else:
        _fake_meme_suite(tmp_path, monkeypatch, meme=meme)
    assert any(why in problem for problem in antismash_meme_problems())

    setup_antismash()

    without_cassis = [option for option in FULL_PROFILE_OPTIONS if option != "--cassis"]
    assert stub.checks == [" ".join(["antismash --check-prereqs --databases", str(stub.db), "--taxon fungi", *without_cassis])]
    assert stub.downloads == []
    assert "without --cassis: its MEME Suite is not usable here" in capsys.readouterr().out


def test_complete_databases_are_reported_to_the_installation_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub = _stub_antismash(tmp_path, monkeypatch)
    reporter = PipelineReporter(tmp_path / "logs", stage="Installation")

    setup_antismash(reporter=reporter)

    assert stub.downloads == []
    assert "nothing to download" in reporter.initialization_log.read_text()


def test_incomplete_databases_run_the_downloader_and_name_why(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    stub = _stub_antismash(tmp_path, monkeypatch, check=_PREREQS_FAILED)

    setup_antismash()

    assert stub.downloads == [f"download --database-dir {stub.db}"]
    assert len(stub.checks) == 1 and stub.checks[0].startswith(f"antismash --check-prereqs --databases {stub.db} --taxon fungi ")
    out = capsys.readouterr().out
    assert "not confirmed complete" in out and "exited 1" in out
    assert "Some module prerequisites not satisfied" in out and "Failed to locate svm" in out
    assert "running download-antismash-databases" in out
    assert "nothing to download" not in out


def test_a_check_that_crashes_on_a_missing_database_runs_the_downloader(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # antiSMASH 8.0.4 dies with a traceback (status 1, nothing on stdout) when the mite, clusterblast
    # or knownclusterblast directory is gone: that is "incomplete", the downloader is the repair.
    crash = (
        'echo "Traceback (most recent call last):" >&2\n'
        'echo "ValueError: No matching database in location /db/mite" >&2\n'
        "exit 1"
    )
    stub = _stub_antismash(tmp_path, monkeypatch, check=crash)

    setup_antismash()

    assert len(stub.downloads) == 1
    assert "ValueError: No matching database in location /db/mite" in capsys.readouterr().out


@pytest.mark.parametrize("filled", [False, True])
def test_an_absent_or_empty_database_root_downloads_without_running_the_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], filled: bool
) -> None:
    # The fresh-machine path: exactly what ran before T137 (no antiSMASH process besides the
    # downloader). An empty root is the same case as an absent one.
    stub = _stub_antismash(tmp_path, monkeypatch, filled=False)
    if filled:
        stub.db.mkdir()

    setup_antismash()

    assert stub.calls() == [f"download --database-dir {stub.db}"]
    assert stub.db.is_dir()
    assert f"no antiSMASH database in {stub.db}" in capsys.readouterr().out


def test_complete_databases_without_antismash_js_run_the_downloader(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # --check-prereqs never looks at antismash.js (html's check_prereqs only builds the CSS):
    # upstream's own lookup of it says "missing", and the downloader, which fetches it, runs.
    stub = _stub_antismash(tmp_path, monkeypatch, js="echo missing")

    setup_antismash()

    assert len(stub.downloads) == 1
    out = capsys.readouterr().out
    assert "passed, but antiSMASH's own lookup finds no antismash.js" in out
    assert f"{stub.db}/as-js" in out


def test_a_check_that_fails_for_another_reason_is_reported_not_skipped_nor_silent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # e.g. an antiSMASH whose command line refuses the option (status 2): the databases are
    # unconfirmed, so nothing is skipped, and the reason is printed before the downloader runs.
    usage = (
        'echo "usage: antismash [options]" >&2\n'
        'echo "antismash: error: unrecognized arguments: --check-prereqs" >&2\n'
        "exit 2"
    )
    stub = _stub_antismash(tmp_path, monkeypatch, check=usage)

    setup_antismash()

    assert len(stub.downloads) == 1
    out = capsys.readouterr().out
    assert "exited 2" in out and "unrecognized arguments: --check-prereqs" in out
    assert "not confirmed complete" in out and "nothing to download" not in out


def test_a_check_that_cannot_be_started_is_reported_and_the_downloader_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    stub = _stub_antismash(tmp_path, monkeypatch)
    (tmp_path / "funsuite-antismash" / "bin" / "antismash").write_text("#!/nonexistent/interpreter\n")

    setup_antismash()

    assert len(stub.downloads) == 1
    out = capsys.readouterr().out
    assert "could not be started" in out and "not confirmed complete" in out


def test_a_check_past_its_time_limit_raises_and_downloads_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub = _stub_antismash(tmp_path, monkeypatch)
    limit = TimeLimit.installation("the antiSMASH database check")

    with (
        patch("funsuite_bgc_np.mining.run_process", side_effect=ToolTimeoutError(limit, ["antismash"])),
        pytest.raises(ToolTimeoutError, match="time limit"),
    ):
        setup_antismash()

    assert stub.downloads == []


def test_force_runs_the_downloader_even_on_complete_databases(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    stub = _stub_antismash(tmp_path, monkeypatch)

    setup_antismash(force=True)

    # no check at all: the downloader is what is asked for
    assert stub.calls() == [f"download --database-dir {stub.db}"]
    assert "named in --tools" in capsys.readouterr().out


def test_the_check_is_run_with_the_antismash_env_first_and_no_inherited_python(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub = _stub_antismash(tmp_path, monkeypatch)
    monkeypatch.setenv("PYTHONPATH", "/root/env/site-packages")
    seen: list[tuple[list[str], dict[str, str]]] = []
    real = subprocess.Popen

    def spy(args, **kwargs):  # noqa: ANN001, ANN003
        seen.append((list(args), dict(kwargs["env"])))
        return real(args, **kwargs)

    with patch("funsuite_bgc_np.reporting.subprocess.Popen", side_effect=spy):
        complete, detail = antismash_databases_complete(find_antismash_binaries())

    assert complete and "All prerequisites satisfied" in detail
    bin_dir = str(tmp_path / "funsuite-antismash" / "bin")
    assert [args[0] for args, _ in seen] == [f"{bin_dir}/antismash", f"{bin_dir}/python"]
    assert seen[0][0][1:4] == ["--check-prereqs", "--databases", str(stub.db)]
    assert seen[0][0][4:] == antismash_check_prereqs_options()[0]
    for _, env in seen:
        assert env["PATH"].split(":")[0] == bin_dir
        assert "PYTHONPATH" not in env


def test_the_check_is_never_part_of_the_pre_flight(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # --check-prereqs may rebuild derived files (a DIAMOND index, a pressed HMM): installation only.
    stub = _stub_antismash(tmp_path, monkeypatch)
    _fake_meme_suite(tmp_path, monkeypatch)
    for db in ("pfam", "knownclusterblast", "clusterblast", "tigrfam", "nrps_pks"):
        (stub.db / db).mkdir(exist_ok=True)

    prepare_antismash()
    check_antismash_databases()

    assert stub.calls() == []


#: ``download-antismash-databases`` with no network: upstream's first request fails
#: (``download_databases.py``: "File not found on server. Please check your internet connection.").
_OFFLINE_DOWNLOADER = 'echo "ERROR: File not found on server. Please check your internet connection." >&2\nexit 1'


def _run_setup_of_mibig_blast(stub: StubAntismash):
    """``funsuite setup --tools mibig_blast`` (which installs ``antismash`` first, as its
    requirement): the real ``bootstrap_tool`` and ``setup_antismash``, the conda and Snakemake
    phases stubbed out."""
    from funsuite_bgc_np.setup_tools import setup_all_tools

    def ready(step, env_problems=None):  # noqa: ANN001
        return {"name": step.tool, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}

    def ensure_env(spec, reporter=None):  # noqa: ANN001
        return stub.prefix if spec.key == "antismash" else Path(f"/envs/{spec.name}")

    with (
        patch("funsuite_bgc_np.setup_tools.ensure_tool_env", side_effect=ensure_env),
        patch("funsuite_bgc_np.setup_tools.find_env_prefix", return_value=None),
        patch("funsuite_bgc_np.setup_tools._store_helper_variables"),
        patch("funsuite_bgc_np.setup_tools.verify_tool", side_effect=ready),
    ):
        return setup_all_tools(tools=["mibig_blast"], snakemake_envs=False)


def test_an_offline_rerun_on_complete_databases_no_longer_blocks_mibig_blast(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from funsuite_bgc_np.setup_tools import BLOCKED, FAILED

    stub = _stub_antismash(tmp_path, monkeypatch, downloader=_OFFLINE_DOWNLOADER)

    report = _run_setup_of_mibig_blast(stub)

    assert report.ok
    assert report.outcomes["antismash"].ready and report.outcomes["mibig_blast"].ready
    assert BLOCKED not in {o.state for o in report.outcomes.values()}
    assert FAILED not in {o.state for o in report.outcomes.values()}
    assert stub.downloads == []  # `antismash` was pulled in as a requirement, not named


def test_an_offline_rerun_on_incomplete_databases_still_fails_and_blocks_as_before(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from funsuite_bgc_np.setup_tools import BLOCKED, FAILED

    stub = _stub_antismash(
        tmp_path, monkeypatch, check=_PREREQS_FAILED, downloader=_OFFLINE_DOWNLOADER
    )

    report = _run_setup_of_mibig_blast(stub)

    assert not report.ok
    assert report.outcomes["antismash"].state == FAILED
    assert report.outcomes["mibig_blast"].state == BLOCKED
    assert len(stub.downloads) == 1


# ----- circular records and antiSMASH's CASSIS (2026-11-18) ----------------------------------------------------------------
# antiSMASH 8.0.4's CASSIS raises "CASSIS cannot be used on circular genomes" on a circular record and stops the whole run,
# hours in (the web jobs of GCF_017499595.1 and R. edulis NMJ514: the mitochondrion). The user chose to leave such a record
# out of antiSMASH's input and keep CASSIS for the others.


def _genbank_block(name: str, topology: str) -> str:
    return (
        f"LOCUS       {name:<16} 12 bp    DNA     {topology:<8} PLN 18-NOV-2026\n"
        f"DEFINITION  {name}.\n"
        "FEATURES             Location/Qualifiers\n"
        "     source          1..12\n"
        "ORIGIN\n"
        "        1 acgtacgtac gt\n"
        "//\n"
    )


def _write_genome(path: Path, *records: tuple[str, str]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(_genbank_block(name, topology) for name, topology in records), encoding="utf-8")
    return path


def test_circular_records_are_read_from_the_locus_line(tmp_path: Path) -> None:
    from funsuite_bgc_np.mining import genbank_circular_records

    genome = _write_genome(tmp_path / "g.gbff", ("chr1", "linear"), ("mt01", "circular"), ("chr2", "linear"))
    assert [(r.name, r.length_bp) for r in genbank_circular_records(genome)] == [("mt01", 12)]


def test_a_genome_with_no_circular_record_is_antismash_input_as_it_is(tmp_path: Path) -> None:
    from funsuite_bgc_np.mining import stage_antismash_input

    genome = _write_genome(tmp_path / "g.gbff", ("chr1", "linear"), ("chr2", "linear"))
    staged, left_out = stage_antismash_input(genome, tmp_path / "staging")
    assert staged == genome and left_out == []
    assert not (tmp_path / "staging").exists()


def test_a_circular_record_is_left_out_and_the_others_are_copied_byte_for_byte(tmp_path: Path) -> None:
    from funsuite_bgc_np.mining import CIRCULAR_RECORD_REASON, stage_antismash_input

    genome = _write_genome(tmp_path / "g.gbff", ("chr1", "linear"), ("mt01", "circular"), ("chr2", "linear"))
    staged, left_out = stage_antismash_input(genome, tmp_path / "staging")
    assert staged == tmp_path / "staging" / "g.gbff"  # antiSMASH names its report after its input
    assert staged.read_bytes() == (_genbank_block("chr1", "linear") + _genbank_block("chr2", "linear")).encode()
    assert [(r.name, r.reason) for r in left_out] == [("mt01", CIRCULAR_RECORD_REASON)]


def test_a_genome_whose_every_record_is_circular_is_refused_before_antismash(tmp_path: Path) -> None:
    from funsuite_bgc_np.mining import stage_antismash_input

    genome = _write_genome(tmp_path / "g.gbff", ("mt01", "circular"))
    with pytest.raises(RuntimeError, match=r"every record of it is circular \(mt01\)"):
        stage_antismash_input(genome, tmp_path / "staging")
    assert not (tmp_path / "staging" / "g.gbff").exists()


def test_run_antismash_with_cassis_leaves_the_circular_record_out_and_says_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from funsuite_bgc_np.mining import ANTISMASH_LEFT_OUT_RECORDS, read_left_out_records

    _fake_meme_suite(tmp_path, monkeypatch)
    _write_genome(tmp_path / "genome" / "genome.gbff", ("chr1", "linear"), ("mt01", "circular"))
    seen: dict[str, bytes] = {}

    def fake_run(command, **kwargs):  # what antiSMASH would read, while it runs
        seen["input"] = Path(command[1]).read_bytes()
        seen["path"] = command[1]

    with (
        patch("funsuite_bgc_np.mining.find_antismash_binaries", return_value=_FOUND),
        patch("funsuite_bgc_np.mining.run_process", side_effect=fake_run) as run,
    ):
        output = run_antismash(tmp_path / "genome", output_dir=tmp_path / "results", cpus=2)

    command = run.call_args.args[0]
    assert "--cassis" in command
    assert seen["input"] == _genbank_block("chr1", "linear").encode()
    assert Path(seen["path"]).name == "genome.gbff" and "z_work" in Path(seen["path"]).parts
    assert not Path(seen["path"]).exists()  # the staged copy is removed once antiSMASH ended
    assert (output / ANTISMASH_LEFT_OUT_RECORDS).is_file()
    assert [r.name for r in read_left_out_records(output)] == ["mt01"]


def test_the_staged_copy_is_removed_when_antismash_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_meme_suite(tmp_path, monkeypatch)
    _write_genome(tmp_path / "genome" / "genome.gbff", ("chr1", "linear"), ("mt01", "circular"))
    staged: list[Path] = []

    def failing_run(command, **kwargs):
        staged.append(Path(command[1]))
        raise subprocess.CalledProcessError(1, command)

    with (
        patch("funsuite_bgc_np.mining.find_antismash_binaries", return_value=_FOUND),
        patch("funsuite_bgc_np.mining.run_process", side_effect=failing_run),
        pytest.raises(subprocess.CalledProcessError),
    ):
        run_antismash(tmp_path / "genome", output_dir=tmp_path / "results", cpus=2)
    assert staged and not staged[0].exists()


@pytest.mark.parametrize("profile", ["comprehensive", "standard", "minimal"])
def test_a_profile_without_cassis_gives_antismash_the_whole_input(tmp_path: Path, profile: str) -> None:
    from funsuite_bgc_np.mining import ANTISMASH_LEFT_OUT_RECORDS

    genome = _write_genome(tmp_path / "genome" / "genome.gbff", ("chr1", "linear"), ("mt01", "circular"))
    with (
        patch("funsuite_bgc_np.mining.find_antismash_binaries", return_value=_FOUND),
        patch("funsuite_bgc_np.mining.run_process") as run,
    ):
        output = run_antismash(tmp_path / "genome", output_dir=tmp_path / "results", annotation_profile=profile)
    assert run.call_args.args[0][1] == str(genome)
    assert not (output / ANTISMASH_LEFT_OUT_RECORDS).exists()


def test_the_antismash_parser_names_a_left_out_record_in_its_run_notes(tmp_path: Path) -> None:
    from funsuite_bgc_np.consolidation.parsers.antismash import AntiSMASHParser
    from funsuite_bgc_np.mining import LeftOutRecord, CIRCULAR_RECORD_REASON, write_left_out_records

    tool_dir = tmp_path / "antismash"
    tool_dir.mkdir()
    write_left_out_records(tool_dir, [LeftOutRecord("Redu_mt01", 304236, CIRCULAR_RECORD_REASON)])
    parser = AntiSMASHParser()
    parser.parse(tool_dir, "sample")
    assert f"antiSMASH did not analyse record Redu_mt01, 304,236 bp: {CIRCULAR_RECORD_REASON}" in parser.run_notes()
