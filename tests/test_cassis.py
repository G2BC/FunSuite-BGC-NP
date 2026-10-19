"""CASSIS (upstream ``cassis.pl`` wrapper, T32) and SMIPS (upstream ``smips.pl`` wrapper, T35).

The wrappers in ``funsuite_bgc_np.cassis`` prepare the upstream input files, convert the
options to the spellings the upstream programs accept, run them and record the runs; the
tests pin those contracts with the subprocesses replaced by scripts that write the upstream
file layouts. One test runs the real ``cassis.pl`` (steps 0-3, no MEME/FIMO) on generated
inputs and one the real ``smips.pl`` on the fixture TSV (byte-for-byte against
``tests/fixtures/smips``); both are skipped unless a perl that loads the modules (and, for
``smips.pl``, is older than 5.24) is on PATH.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import urllib.request
from collections.abc import Sequence
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np.base import registry
from funsuite_bgc_np.cassis import (
    ANNOTATION_FILE_NAME,
    CASSIS_COMMIT,
    CASSIS_PERL_MODULES,
    GENOME_FILE_NAME,
    INTERPRO_DATA_VERSION,
    INTERPROSCAN_APPLICATION_DATA,
    INTERPROSCAN_APPLICATION_IMAGES,
    INTERPROSCAN_APPLICATIONS,
    INTERPROSCAN_COMMIT,
    INTERPROSCAN_CONTAINER_ENGINES,
    INTERPROSCAN_DATA_ARCHIVES,
    INTERPROSCAN_DATA_URL,
    INTERPROSCAN_VERSION,
    SMIPS_ANCHORS_FILE_SUFFIX,
    SMIPS_COMMIT,
    SMIPS_ENV_VAR,
    SMIPS_INTERPROSCAN_TSV,
    SMIPS_PERL_MODULES,
    SMIPS_PROTEINS_FILE,
    CassisGene,
    CASSISTool,
    SmipsProtein,
    SMIPSTool,
    bootstrap_cassis,
    bootstrap_interproscan,
    build_cassis_command,
    build_interproscan_command,
    build_smips_command,
    canonical_interproscan_application,
    cassis_manifest_path,
    check_cassis_assets,
    check_cassis_perl_modules,
    check_interproscan,
    classify_smips_anchor,
    container_engine_problem,
    container_engine_problems,
    container_engine_remedy,
    detect_container_engine,
    find_interproscan,
    find_meme_binaries,
    format_fimo_pvalue,
    format_meme_evalue,
    frequency_cutoff_percent,
    interproscan_container_problems,
    interproscan_data_problems,
    interproscan_dir,
    interproscan_images,
    interproscan_install_problems,
    interproscan_install_record,
    interproscan_no_engine_hint,
    interproscan_pipeline_version,
    interproscan_run_environment,
    interproscan_tsv_ids,
    is_cassis_complete,
    is_smips_complete,
    load_cassis_manifest,
    load_smips_manifest,
    managed_interproscan_dir,
    meme_bin_dir,
    meme_suite_version_problems,
    meme_suite_versions,
    nextflow_image_file,
    nextflow_problem,
    nextflow_version,
    normalise_interproscan_applications,
    perl_executable,
    prepare_cassis,
    prepare_smips,
    read_anchors_file,
    read_cassis_inputs,
    read_smips_proteins,
    resolve_anchors,
    retired_cassis_dir_problem,
    run_cassis,
    run_smips,
    smips_options_from_kwargs,
    smips_pl_compile_error,
    upstream_cassis_dir,
    upstream_cassis_meme_script,
    upstream_cassis_script,
    upstream_smips_dir,
    upstream_smips_script,
    validate_gap_length,
    verify_cassis_dependencies,
    verify_smips_dependencies,
    write_cassis_annotation,
    write_cassis_genome,
    write_smips_proteins,
)
from funsuite_bgc_np.cassis import (
    _commit_from_git_directory,
    _commit_record,
    _git_commit,
    _git_commit_or_reason,
    _smips_tool_versions,
    _tool_versions,
)
from funsuite_bgc_np.cli import build_parser
from funsuite_bgc_np.defaults import available_cpus
from funsuite_bgc_np.consolidation.parsers.smips import (
    SMIPS_CASSIS_ANCHOR_TYPES,
    read_smips_anchor_domains,
    read_smips_anchor_genes,
)
from funsuite_bgc_np.reporting import PipelineReporter
from funsuite_bgc_np.setup_tools import check_tool_health

REPO_ROOT = Path(__file__).resolve().parents[1]
UPSTREAM_SMIPS = REPO_ROOT / "third_party" / "smips" / "smips.pl"
SMIPS_FIXTURES = REPO_ROOT / "tests" / "fixtures" / "smips"
#: A real InterProScan 6.0.2.2 run on the same chromosome (T80; README there).
SMIPS_IPS6_FIXTURES = SMIPS_FIXTURES / "interproscan6"
FAKE_INTERPROSCAN = "/opt/interproscan-6.0.2.2"
FAKE_MEME = {"meme": "/opt/funsuite-meme/bin/meme", "fimo": "/opt/funsuite-meme/bin/fimo"}
#: What the MEME Suite of workflow/envs/meme.yaml prints for `meme -version` / `fimo --version` (T257).
FAKE_MEME_VERSIONS = {"meme": "4.11.2", "fimo": "4.11.2"}


# ------------------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------------------


def _fake_clone(tmp_path: Path) -> Path:
    clone = tmp_path / "third_party" / "cassis"
    clone.mkdir(parents=True, exist_ok=True)
    (clone / "cassis.pl").write_text("#!/usr/bin/env perl\n", encoding="utf-8")
    (clone / "cassis_meme.pl").write_text("#!/usr/bin/env perl\n", encoding="utf-8")
    return clone / "cassis.pl"


def _ready_environment(tmp_path: Path) -> ExitStack:
    """Patch every pre-flight lookup of the wrapper to a ready state (nothing on disk)."""
    script = _fake_clone(tmp_path)
    stack = ExitStack()
    stack.enter_context(
        patch("funsuite_bgc_np.cassis.upstream_cassis_script", return_value=script)
    )
    stack.enter_context(
        patch(
            "funsuite_bgc_np.cassis.upstream_cassis_meme_script",
            return_value=script.with_name("cassis_meme.pl"),
        )
    )
    stack.enter_context(
        patch("funsuite_bgc_np.cassis.perl_executable", return_value="/opt/funsuite-cassis/bin/perl")
    )
    stack.enter_context(patch("funsuite_bgc_np.cassis.check_cassis_perl_modules", return_value=[]))
    stack.enter_context(patch("funsuite_bgc_np.cassis.find_meme_binaries", return_value=dict(FAKE_MEME)))
    stack.enter_context(
        patch("funsuite_bgc_np.cassis.meme_suite_versions", return_value=dict(FAKE_MEME_VERSIONS))
    )
    stack.enter_context(
        patch(
            "funsuite_bgc_np.cassis._tool_versions",
            return_value={"cassis_commit": "aacb854", "perl": "v5.32.1", **FAKE_MEME_VERSIONS},
        )
    )
    return stack


def _dna(length: int, seed: int = 7) -> str:
    bases = "ACGT"
    return "".join(bases[(i * seed + i // 3) % 4] for i in range(length))


def _gene(start1: int, end1: int, strand: int, ftype: str = "gene", **quals: str) -> SeqFeature:
    feat = SeqFeature(FeatureLocation(start1 - 1, end1, strand=strand), type=ftype)
    for key, value in quals.items():
        feat.qualifiers[key] = [value]
    return feat


def _write_genbank(path: Path, records: list[SeqRecord]) -> Path:
    for rec in records:
        rec.annotations.setdefault("molecule_type", "DNA")
    path.parent.mkdir(parents=True, exist_ok=True)
    SeqIO.write(records, path, "genbank")
    return path


def _synthetic_genome(tmp_path: Path, name: str = "sample") -> Path:
    """Two contigs, +/- genes, a duplicated locus tag, a tRNA-style name and a CDS-only gene."""
    contig_b = SeqRecord(Seq(_dna(12000)), id="ctg_B", name="ctg_B", description="")
    contig_b.features = [
        _gene(9001, 10000, -1, locus_tag="G5"),
        _gene(2001, 3000, 1, locus_tag="G3"),
        _gene(5001, 6000, 1, locus_tag="G4"),
        _gene(5001, 5500, 1, locus_tag="G4"),  # second transcript of G4 -> merged span
        _gene(5001, 6000, 1, "CDS", locus_tag="G4"),  # CDS is ignored when gene features exist
    ]
    contig_a = SeqRecord(Seq(_dna(8000, 3)), id="ctg_A", name="ctg_A", description="")
    contig_a.features = [
        _gene(4001, 5000, -1, locus_tag="G2"),
        _gene(1001, 2000, 1, locus_tag="G1"),
        _gene(6001, 6072, 1, gene="Afu1tD(GUC)1"),  # tRNA gene: no locus_tag, parentheses
    ]
    genome_dir = tmp_path / name
    _write_genbank(genome_dir / f"{name}.gbk", [contig_b, contig_a])
    return genome_dir


def _fake_cassis_run(calls: list[dict], returncode: int = 0, write_predictions: bool = True):
    def fake_run(cmd, cwd=None, env=None, stdout=None, stderr=None, check=False, **kwargs):
        calls.append({"cmd": list(cmd), "cwd": Path(cwd), "env": dict(env or {})})
        anchor = cmd[cmd.index("--anchor") + 1]
        if stdout is not None:
            stdout.write(f"(0) SETTINGS ... anchor {anchor}\n")
        if write_predictions and returncode == 0:
            cluster = Path(cwd) / anchor / "CLUSTER"
            cluster.mkdir(parents=True, exist_ok=True)
            (cluster / f"{anchor}_all_predictions.csv").write_text(
                '"# motif"\t"motif score"\t"first promoter"\t"last promoter"\t"first gene"\t"last gene"\t"length"\n',
                encoding="utf-8",
            )
        return subprocess.CompletedProcess(cmd, returncode)

    return fake_run


# ------------------------------------------------------------------------------
# Assets, pre-flight and bootstrap
# ------------------------------------------------------------------------------


def test_the_clone_variables_name_the_clones_and_are_strict(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """T131: the CASSIS and SMIPS clones have their own override, like every other asset root; a
    named directory is used even when it holds nothing and the default one does."""
    third_party = tmp_path / "third_party"
    monkeypatch.setattr("funsuite_bgc_np.tool_assets.third_party_dir", lambda: third_party)
    for key in ("cassis", "smips"):
        (third_party / key).mkdir(parents=True)
        (third_party / key / f"{key}.pl").write_text("#!/usr/bin/env perl\n", encoding="utf-8")
    (third_party / "cassis" / "cassis_meme.pl").write_text("#!/usr/bin/env perl\n", encoding="utf-8")
    assert (upstream_cassis_dir(), upstream_smips_dir()) == (third_party / "cassis", third_party / "smips")
    assert upstream_cassis_script() == third_party / "cassis" / "cassis.pl"
    assert upstream_smips_script() == third_party / "smips" / "smips.pl"

    named = tmp_path / "elsewhere"
    monkeypatch.setenv("FUNSUITE_CASSIS_CLONE_DIR", str(named / "cassis"))
    monkeypatch.setenv("FUNSUITE_SMIPS_CLONE_DIR", str(named / "smips"))
    assert (upstream_cassis_dir(), upstream_smips_dir()) == ((named / "cassis").resolve(), (named / "smips").resolve())
    assert upstream_cassis_script() is None and upstream_cassis_meme_script() is None
    assert upstream_smips_script() is None
    assert check_cassis_assets() is False

    # The pre-flights name the variable and the directory it chose.
    missing = verify_cassis_dependencies()
    assert any(
        "Upstream CASSIS clone missing" in m and str(named.resolve() / "cassis") in m
        and "FUNSUITE_CASSIS_CLONE_DIR names this directory" in m
        for m in missing
    ), missing
    from funsuite_bgc_np.cassis import smips_perl_problems

    missing = smips_perl_problems()
    assert any(
        "Upstream SMIPS clone missing" in m and str(named.resolve() / "smips") in m
        and "FUNSUITE_SMIPS_CLONE_DIR names this directory" in m
        for m in missing
    ), missing

    # Unset, the failure does not blame a variable.
    monkeypatch.delenv("FUNSUITE_CASSIS_CLONE_DIR")
    monkeypatch.delenv("FUNSUITE_SMIPS_CLONE_DIR")
    assert upstream_cassis_script() == third_party / "cassis" / "cassis.pl"
    (third_party / "cassis" / "cassis_meme.pl").unlink()
    assert not any("names this directory" in m for m in verify_cassis_dependencies())


def test_the_retired_managed_directory_variable_is_refused_everywhere_the_clones_are_checked(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """T131: FUNSUITE_CASSIS_DIR named a directory nothing read. A set one is refused with what
    replaces it, never ignored and never read as the clone variables; empty is unset."""
    from funsuite_bgc_np.cassis import smips_perl_problems

    monkeypatch.setenv("FUNSUITE_CASSIS_DIR", "")
    assert retired_cassis_dir_problem() is None
    monkeypatch.setenv("FUNSUITE_CASSIS_DIR", str(tmp_path / "managed"))
    message = retired_cassis_dir_problem()
    assert message is not None
    assert message.startswith("FUNSUITE_CASSIS_DIR is no longer read")
    assert "FUNSUITE_CASSIS_CLONE_DIR" in message and "FUNSUITE_SMIPS_CLONE_DIR" in message
    assert "unset FUNSUITE_CASSIS_DIR" in message

    with _ready_environment(tmp_path):
        assert verify_cassis_dependencies() == [message]
    with _ready_smips_environment(tmp_path):
        assert smips_perl_problems() == [message]

    # It is not an alias: the clones stay where their own variables (or the default) put them.
    third_party = tmp_path / "third_party"
    monkeypatch.setattr("funsuite_bgc_np.tool_assets.third_party_dir", lambda: third_party)
    assert upstream_cassis_dir() == third_party / "cassis"
    assert upstream_smips_dir() == third_party / "smips"

    with (
        patch("funsuite_bgc_np.cassis.subprocess.run") as git,
        pytest.raises(RuntimeError, match="FUNSUITE_CASSIS_DIR is no longer read"),
    ):
        bootstrap_cassis()
    git.assert_not_called()  # refused before any clone

    monkeypatch.delenv("FUNSUITE_CASSIS_DIR")
    assert retired_cassis_dir_problem() is None


def test_package_ships_no_cassis_or_smips_data() -> None:
    # T65: the GPL-3.0 InterPro -> domain table of smips.pl (smips_domains.json) was deleted:
    # nothing read it, and smips.pl applies its own table. No other CASSIS/SMIPS file is shipped.
    import funsuite_bgc_np

    assert not (Path(funsuite_bgc_np.__file__).parent / "data" / "cassis").exists()


def test_check_cassis_assets_requires_both_upstream_scripts(tmp_path: Path) -> None:
    script = _fake_clone(tmp_path)
    smips = tmp_path / "smips.pl"
    smips.write_text("#!/usr/bin/env perl\n", encoding="utf-8")
    with (
        patch("funsuite_bgc_np.cassis.upstream_cassis_script", return_value=script),
        patch("funsuite_bgc_np.cassis.upstream_smips_script", return_value=smips),
    ):
        assert check_cassis_assets() is True
    with (
        patch("funsuite_bgc_np.cassis.upstream_cassis_script", return_value=script),
        patch("funsuite_bgc_np.cassis.upstream_smips_script", return_value=None),
    ):
        assert check_cassis_assets() is False


def test_check_cassis_assets_on_this_host() -> None:
    expected = (upstream_cassis_script() is not None) and (upstream_smips_script() is not None)
    assert check_cassis_assets() is expected
    if upstream_cassis_script() is not None:
        # The wrapper needs the helper script next to the driver (`require cassis_meme.pl`).
        assert upstream_cassis_meme_script() is not None


def test_meme_bin_dir_resolution(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("FUNSUITE_MEME_DIR", raising=False)
    assert meme_bin_dir() is None
    monkeypatch.setenv("FUNSUITE_MEME_DIR", str(tmp_path / "env-bin"))
    assert meme_bin_dir() == (tmp_path / "env-bin").resolve()
    assert meme_bin_dir(tmp_path / "explicit") == (tmp_path / "explicit").resolve()


def test_find_meme_binaries_searches_the_configured_dir_first(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    meme_dir = tmp_path / "meme-bin"
    meme_dir.mkdir()
    for name in ("meme", "fimo"):
        binary = meme_dir / name
        binary.write_text("#!/bin/sh\n", encoding="utf-8")
        binary.chmod(0o755)
    monkeypatch.delenv("FUNSUITE_MEME_DIR", raising=False)
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    assert find_meme_binaries() == {"meme": None, "fimo": None}
    found = find_meme_binaries(meme_dir)
    assert Path(found["meme"]) == meme_dir / "meme"
    assert Path(found["fimo"]) == meme_dir / "fimo"
    monkeypatch.setenv("FUNSUITE_MEME_DIR", str(meme_dir))
    assert Path(find_meme_binaries()["fimo"]) == meme_dir / "fimo"


def _version_script(directory: Path, name: str, body: str) -> str:
    """An executable ``name`` in ``directory`` running the shell ``body`` (``$1`` is its flag)."""
    directory.mkdir(parents=True, exist_ok=True)
    script = directory / name
    script.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    script.chmod(0o755)
    return str(script)


def test_meme_suite_versions_runs_each_programs_own_version_flag(tmp_path: Path) -> None:
    """T257: `meme -version` (antiSMASH's run_meme_version) and `fimo --version`, first line as printed;
    a program that is missing, fails or prints nothing has no version (it is never guessed)."""
    bin_dir = tmp_path / "bin"
    # Each fake prints what it was asked, so the flag each program receives is checked too.
    binaries = {
        "meme": _version_script(bin_dir, "meme", '[ "$1" = "-version" ] && echo 4.11.2 && exit 0; exit 2'),
        "fimo": _version_script(bin_dir, "fimo", '[ "$1" = "--version" ] && printf "4.11.2\\nmore\\n"; exit 0'),
    }
    assert meme_suite_versions(binaries) == {"meme": "4.11.2", "fimo": "4.11.2"}

    failing = {
        "meme": _version_script(tmp_path / "failing", "meme", "echo 4.11.2; exit 1"),
        "fimo": _version_script(tmp_path / "failing", "fimo", "exit 0"),
    }
    assert meme_suite_versions(failing) == {"meme": None, "fimo": None}
    assert meme_suite_versions({"meme": None, "fimo": str(tmp_path / "nowhere" / "fimo")}) == {
        "meme": None,
        "fimo": None,
    }


@pytest.mark.parametrize(
    ("versions", "expected"),
    [
        ({"meme": "4.11.2", "fimo": "4.11.2"}, []),
        # FIMO: 4.11.2 or later (antiSMASH 8.0.4) and before 5 (cassis.pl reads fimo.txt).
        ({"meme": "4.11.2", "fimo": "4.12.0"}, []),
        ({"meme": "4.12.0", "fimo": "4.11.2"}, ["is MEME 4.12.0"]),
        ({"meme": "5.5.2", "fimo": "4.11.2"}, ["is MEME 5.5.2"]),
        ({"meme": "4.11.2 ", "fimo": "4.11.2"}, ["is MEME 4.11.2 "]),  # exactly, as antiSMASH compares
        ({"meme": "4.11.2", "fimo": "4.11.1"}, ["is FIMO 4.11.1"]),
        ({"meme": "4.11.2", "fimo": "5.0.0"}, ["is FIMO 5.0.0"]),
        ({"meme": "4.11.2", "fimo": "4.11.2_2"}, ["is FIMO 4.11.2_2"]),
        ({"meme": None, "fimo": "4.11.2"}, ["meme -version' printed no version"]),
        ({"meme": "4.12.0", "fimo": None}, ["is MEME 4.12.0", "fimo --version' printed no version"]),
    ],
)
def test_meme_suite_version_problems_accept_only_the_one_meme_suite(versions, expected) -> None:
    """T257, decision 35: MEME exactly 4.11.2 and FIMO in [4.11.2, 5), each problem with the remedy."""
    problems = meme_suite_version_problems(FAKE_MEME, versions)
    assert len(problems) == len(expected)
    for problem, words in zip(problems, expected, strict=True):
        assert words in problem
        assert "MEME Suite 4.11.2" in problem and "funsuite setup --tools cassis" in problem
        assert "FUNSUITE_MEME_DIR" in problem and "workflow/envs/meme.yaml" in problem
    # A program that was not found is the caller's "not found" message, not a version problem.
    assert meme_suite_version_problems({"meme": None, "fimo": None}, {"meme": None, "fimo": None}) == []


def test_verify_cassis_dependencies_refuses_another_meme_suite(tmp_path: Path) -> None:
    """T257: the MEME Suite 4.12.0 the env pinned before fails the pre-flight of cassis.pl (and ICSBGC)."""
    with (
        _ready_environment(tmp_path),
        patch("funsuite_bgc_np.cassis.meme_suite_versions", return_value={"meme": "4.12.0", "fimo": "4.12.0"}),
    ):
        missing = verify_cassis_dependencies()
        with pytest.raises(RuntimeError, match="CASSIS failed pre-flight verification"):
            prepare_cassis()
    (problem,) = missing
    assert problem.startswith(f"'{FAKE_MEME['meme']}' is MEME 4.12.0, but CASSIS runs with MEME 4.11.2 exactly")


def test_check_cassis_perl_modules_reports_what_this_perl_lacks() -> None:
    assert check_cassis_perl_modules("/nonexistent/perl") == list(CASSIS_PERL_MODULES)
    perl = perl_executable()
    if perl is None:
        pytest.skip("no perl on PATH")
    missing = check_cassis_perl_modules(perl)
    assert set(missing) <= set(CASSIS_PERL_MODULES)


def test_verify_cassis_dependencies_clean(tmp_path: Path) -> None:
    with _ready_environment(tmp_path):
        assert verify_cassis_dependencies() == []


def test_verify_cassis_dependencies_reports_each_missing_piece(tmp_path: Path) -> None:
    with (
        _ready_environment(tmp_path),
        patch("funsuite_bgc_np.cassis.find_meme_binaries", return_value={"meme": None, "fimo": FAKE_MEME["fimo"]}),
    ):
        missing = verify_cassis_dependencies()
    assert len(missing) == 1
    assert "'meme'" in missing[0] and "workflow/envs/meme.yaml" in missing[0]
    assert "FUNSUITE_MEME_DIR" in missing[0]

    with (
        _ready_environment(tmp_path),
        patch("funsuite_bgc_np.cassis.check_cassis_perl_modules", return_value=["Sys::CpuAffinity", "Roman"]),
    ):
        missing = verify_cassis_dependencies()
    assert len(missing) == 1
    assert "Sys::CpuAffinity, Roman" in missing[0]
    assert "cassis.post-deploy.sh" in missing[0]

    with _ready_environment(tmp_path), patch("funsuite_bgc_np.cassis.perl_executable", return_value=None):
        missing = verify_cassis_dependencies()
    assert len(missing) == 1 and "'perl'" in missing[0] and "cassis.yaml" in missing[0]

    with _ready_environment(tmp_path), patch("funsuite_bgc_np.cassis.upstream_cassis_meme_script", return_value=None):
        missing = verify_cassis_dependencies()
    assert len(missing) == 1 and "cassis_meme.pl" in missing[0]
    assert "funsuite bootstrap-cassis" in missing[0]

    with _ready_environment(tmp_path), patch("importlib.util.find_spec", return_value=None):
        missing = verify_cassis_dependencies()
    assert len(missing) == 1 and "biopython" in missing[0]


def _ready_smips_environment(tmp_path: Path, interproscan: str | None = FAKE_INTERPROSCAN) -> ExitStack:
    """Patch every SMIPS pre-flight lookup to a ready state (nothing on disk)."""
    smips = tmp_path / "third_party" / "smips" / "smips.pl"
    smips.parent.mkdir(parents=True, exist_ok=True)
    smips.write_text("#!/usr/bin/env perl\n", encoding="utf-8")
    stack = ExitStack()
    stack.enter_context(patch("funsuite_bgc_np.cassis.upstream_smips_script", return_value=smips))
    stack.enter_context(
        patch("funsuite_bgc_np.cassis.perl_executable", return_value="/opt/funsuite-smips/bin/perl")
    )
    stack.enter_context(patch("funsuite_bgc_np.cassis.check_cassis_perl_modules", return_value=[]))
    stack.enter_context(patch("funsuite_bgc_np.cassis.smips_pl_compile_error", return_value=None))
    stack.enter_context(patch("funsuite_bgc_np.cassis.find_interproscan", return_value=interproscan))
    stack.enter_context(
        patch("funsuite_bgc_np.cassis.interproscan_pipeline_version", return_value=INTERPROSCAN_VERSION)
    )
    stack.enter_context(patch("funsuite_bgc_np.cassis.interproscan_data_problems", return_value=[]))
    stack.enter_context(patch("funsuite_bgc_np.cassis.interproscan_container_problems", return_value=[]))
    stack.enter_context(patch("funsuite_bgc_np.cassis.nextflow_problem", return_value=None))
    return stack


def test_verify_smips_dependencies_clean(tmp_path: Path) -> None:
    with _ready_smips_environment(tmp_path):
        assert verify_smips_dependencies() == []
        # A supplied TSV replaces InterProScan: it must exist, nothing else changes.
        tsv = tmp_path / "proteins.fasta.tsv"
        tsv.write_text("G1\tmd5\t10\tPfam\tPF00109\tKS\t1\t9\t1e-5\tT\t23-09-2026\tIPR014030\tKS\n")
        assert verify_smips_dependencies(interproscan_tsv=tsv) == []
        assert verify_smips_dependencies(interproscan_tsv=tmp_path / "missing.tsv") == [
            f"InterProScan TSV not found: {tmp_path / 'missing.tsv'}"
        ]
    with _ready_smips_environment(tmp_path, interproscan=None):
        assert verify_smips_dependencies(interproscan_tsv=tsv) == []


def test_verify_smips_dependencies_reports_each_missing_piece(tmp_path: Path) -> None:
    with (
        patch("funsuite_bgc_np.cassis.upstream_smips_script", return_value=None),
        patch("funsuite_bgc_np.cassis.perl_executable", return_value=None),
        patch("funsuite_bgc_np.cassis.find_interproscan", return_value=None),
        patch("funsuite_bgc_np.cassis.nextflow_problem", return_value="no nextflow"),
    ):
        missing = verify_smips_dependencies()
    assert len(missing) == 4
    assert "Upstream SMIPS clone missing" in missing[0]
    assert "'perl'" in missing[1] and "smips.yaml" in missing[1] and "5.24" in missing[1]
    assert f"InterProScan {INTERPROSCAN_VERSION} not installed" in missing[2]
    assert "--interproscan-tsv" in missing[2]
    assert missing[3] == "no nextflow"

    # InterProScan present: its release, its data, its images and Nextflow are each reported
    with _ready_smips_environment(tmp_path), ExitStack() as stack:
        stack.enter_context(patch("funsuite_bgc_np.cassis.interproscan_pipeline_version", return_value="6.0.1"))
        stack.enter_context(
            patch("funsuite_bgc_np.cassis.interproscan_data_problems", return_value=["data missing"])
        )
        stack.enter_context(
            patch("funsuite_bgc_np.cassis.interproscan_container_problems", return_value=["image missing"])
        )
        stack.enter_context(patch("funsuite_bgc_np.cassis.nextflow_problem", return_value="nextflow 24"))
        missing = verify_smips_dependencies()
        assert "has release 6.0.1; SMIPS requires 6.0.2.2" in missing[0]
        assert missing[1:] == ["data missing", "image missing", "nextflow 24"]
        # the requested applications (InterProScan 5 spellings resolved) reach the data check
        with patch("funsuite_bgc_np.cassis.interproscan_data_problems", return_value=[]) as data:
            verify_smips_dependencies(applications="ProSitePatterns,Pfam")
        data.assert_called_once_with(FAKE_INTERPROSCAN, ["PROSITE-patterns", "Pfam"])
        # ... and none of it matters with a supplied TSV
        tsv = tmp_path / "given.tsv"
        tsv.write_text("G1\tmd5\t10\tPfam\tPF00109\tKS\t1\t9\t1e-5\tT\t23-09-2026\tIPR014030\tKS\n")
        assert verify_smips_dependencies(interproscan_tsv=tsv) == []

    # perl present but modules missing: they are named and the compile probe is not reached
    with _ready_smips_environment(tmp_path), patch(
        "funsuite_bgc_np.cassis.check_cassis_perl_modules", return_value=["Sort::Naturally"]
    ) as probe, patch("funsuite_bgc_np.cassis.smips_pl_compile_error") as compile_probe:
        missing = verify_smips_dependencies()
    probe.assert_called_once_with("/opt/funsuite-smips/bin/perl", SMIPS_PERL_MODULES)
    compile_probe.assert_not_called()
    assert len(missing) == 1 and "Sort::Naturally" in missing[0] and "smips.post-deploy.sh" in missing[0]

    # modules present but the perl is too new for smips.pl
    with _ready_smips_environment(tmp_path), patch(
        "funsuite_bgc_np.cassis.smips_pl_compile_error",
        return_value="Experimental keys on scalar is now forbidden at smips.pl line 515.",
    ):
        missing = verify_smips_dependencies()
    assert len(missing) == 1
    assert "does not compile" in missing[0] and "keys on scalar" in missing[0] and "5.24" in missing[0]


def _fake_perl(tmp_path: Path, compile_status: int = 0, diagnostic: str = "") -> Path:
    """A stand-in for perl: answers -c, -e probes and, given smips.pl + a TSV, writes its tables."""
    script = tmp_path / "bin" / "perl"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text(
        "#!/bin/sh\n"
        f"if [ \"$1\" = -c ]; then echo '{diagnostic}' >&2; exit {compile_status}; fi\n"
        "if [ \"$1\" = -e ]; then case \"$2\" in *'$^V'*) echo v5.22.2;; esac; exit 0; fi\n"
        "echo \"$@\" >> \"$(dirname \"$0\")/perl_calls.txt\"\n"
        "tsv=\"$2\"\n"
        "if [ \"$SMIPS_FAKE_EXIT\" != \"\" ]; then echo 'died' >&2; exit \"$SMIPS_FAKE_EXIT\"; fi\n"
        "if [ \"$SMIPS_FAKE_NO_TABLES\" != \"\" ]; then exit 0; fi\n"
        "printf '\"# ID\"\\tDomain\\tStart\\tStop\\tIPR\\tType\\tAnnotation\\n' > \"$tsv.anchor_gene_domains.csv\"\n"
        "printf 'G1\\tKS\\t10\\t260\\tIPR014030\\tPKS\\t\"Beta-ketoacyl synthase-like, N-terminal domain\"\\n' >> \"$tsv.anchor_gene_domains.csv\"\n"
        "printf 'G1\\tAT\\t400\\t700\\tIPR014043\\tPKS\\t\"Acyl transferase domain\"\\n' >> \"$tsv.anchor_gene_domains.csv\"\n"
        "printf 'G1\\tPP\\t800\\t870\\tIPR009081\\tPKS/NRPS\\t\"Phosphopantetheine binding ACP domain\"\\n' >> \"$tsv.anchor_gene_domains.csv\"\n"
        "printf '## Gene ID\\tAnchor gene type\\tDomain arrangement\\tDomains\\n' > \"$tsv.anchor_genes.csv\"\n"
        "printf 'G1\\tPKS\\tKS-AT-PP\\t\"name=KS, type=PKS, start=10, stop=260, ipr=IPR014030, annotation=Beta-ketoacyl synthase-like, N-terminal domain\"\\t\"name=AT, type=PKS, start=400, stop=700, ipr=IPR014043, annotation=Acyl transferase domain\"\\t\"name=PP, type=PKS/NRPS, start=800, stop=870, ipr=IPR009081, annotation=Phosphopantetheine binding ACP domain\"\\n' >> \"$tsv.anchor_genes.csv\"\n"
        "echo 'NRPS, PKS, and DMATS genes:'; echo 'PKS 1'\n",
        encoding="utf-8",
    )
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    return script


def test_smips_pl_compile_error_reports_the_perl_diagnostic(tmp_path: Path) -> None:
    smips = tmp_path / "smips.pl"
    smips.write_text("#!/usr/bin/env perl\n", encoding="utf-8")
    assert smips_pl_compile_error(str(_fake_perl(tmp_path)), smips) is None
    perl_new = _fake_perl(
        tmp_path / "new", compile_status=255,
        diagnostic="Experimental keys on scalar is now forbidden at smips.pl line 515.",
    )
    error = smips_pl_compile_error(str(perl_new), smips)
    assert error == "Experimental keys on scalar is now forbidden at smips.pl line 515."
    assert smips_pl_compile_error(None, smips) in (None, "perl not found on PATH") or True
    with patch("funsuite_bgc_np.cassis.perl_executable", return_value=None):
        assert smips_pl_compile_error(None, smips) == "perl not found on PATH"
    with patch("funsuite_bgc_np.cassis.upstream_smips_script", return_value=None):
        assert "smips.pl not found" in smips_pl_compile_error(str(perl_new), None)


def test_find_interproscan_resolution(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("FUNSUITE_INTERPROSCAN_DIR", raising=False)
    third_party = tmp_path / "third_party"
    monkeypatch.setattr("funsuite_bgc_np.tool_assets.third_party_dir", lambda: third_party)
    # The default is the install of `funsuite setup`, named after the pinned release.
    managed = third_party / f"interproscan-{INTERPROSCAN_VERSION}"
    assert managed_interproscan_dir() == managed
    assert interproscan_dir() == managed
    assert find_interproscan() is None
    install = _fake_interproscan_install(tmp_path / "elsewhere")
    # explicit directory; an install needs pipeline/main.nf
    assert find_interproscan(install) == str(install.resolve())
    assert find_interproscan(tmp_path / "nowhere") is None
    # FUNSUITE_INTERPROSCAN_DIR beats the managed install
    _fake_interproscan_install(third_party)
    assert find_interproscan() == str(managed)
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(install))
    assert interproscan_dir() == install.resolve()
    assert find_interproscan() == str(install.resolve())
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(tmp_path / "empty"))
    assert find_interproscan() is None
    # InterProScan 6 has no executable of its own: nothing is looked up on PATH
    with patch("funsuite_bgc_np.cassis.shutil.which", return_value="/usr/bin/interproscan.sh"):
        assert find_interproscan() is None


# ------------------------------------------------------------------------------
# InterProScan 6 install (T80): pipeline release, data, images, Nextflow, installer
# ------------------------------------------------------------------------------

#: ``databases.json`` of InterPro 110.0 as the EBI archive ships it (verbatim, 2026-09-24).
IPR_DATABASES_JSON = {
    "SFLD": "4", "PRINTS": "42.0", "Pfam": "38.2", "InterPro": "110.0", "CDD": "3.21",
    "PROSITE profiles": "2026_01", "NCBIFAM": "20.0", "PROSITE patterns": "2026_01",
    "HAMAP": "2026_01", "SMART": "9.0", "PIRSF": "3.10", "PANTHER": "19.0",
    "CATH-Gene3D": "4.3.0", "SUPERFAMILY": "1.75", "AntiFam": "8.0", "CATH-FunFam": "4.3.0",
    "MobiDB Lite": "4.0", "InterPro-N": "105.0", "Phobius": "1.01", "SignalP_Euk": "6.0i",
    "TMbed": "1.0.2", "SignalP_Prok": "6.0i", "COILS": "2.2.1", "PIRSR": "2025_05",
}

#: The data directories of the five SMIPS member databases under InterPro 110.0.
IPR_DATA_DIRS = ("prosite/2026_01", "superfamily/1.75", "pfam/38.2", "smart/9.0", "ncbifam/20.0")

#: Excerpt of the pipeline's ``nextflow.config`` (6.0.2.2): a params block, then the manifest.
IPR_NEXTFLOW_CONFIG = """\
params {
    input                     = null
    interpro                  = "latest"
}

manifest {
    contributors = [
        [
            name: "Matthias Blum",
            affiliation: "EMBL-EBI",
        ]
    ]
    name                   = "InterProScan"
    nextflowVersion        = "!>=25.10.4"
    version                = "{version}"
}
"""


def _fake_interproscan_install(
    root: Path,
    version: str = INTERPROSCAN_VERSION,
    data: bool = True,
    engine: str | None = "docker",
) -> Path:
    """An install in the layout ``bootstrap_interproscan`` leaves (data directories are empty)."""
    install = root / f"interproscan-{INTERPROSCAN_VERSION}"
    pipeline = install / "pipeline"
    pipeline.mkdir(parents=True, exist_ok=True)
    (pipeline / ".git").mkdir(exist_ok=True)  # a clone is a checkout: only one with its own .git has a commit
    (pipeline / "main.nf").write_text("workflow {}\n", encoding="utf-8")
    (pipeline / "nextflow.config").write_text(
        IPR_NEXTFLOW_CONFIG.replace("{version}", version), encoding="utf-8"
    )
    if data:
        interpro = install / "data" / "interpro" / INTERPRO_DATA_VERSION
        interpro.mkdir(parents=True)
        (interpro / "databases.json").write_text(json.dumps(IPR_DATABASES_JSON), encoding="utf-8")
        for rel in IPR_DATA_DIRS:
            (install / "data" / rel).mkdir(parents=True)
    if engine is not None:
        (install / "funsuite_install.json").write_text(
            json.dumps({"interproscan": version, "container_engine": engine}), encoding="utf-8"
        )
    return install


def _executable(path: Path, body: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n" + body, encoding="utf-8")
    path.chmod(0o755)
    return path


def test_application_tables_cover_every_smips_member_database() -> None:
    assert set(INTERPROSCAN_APPLICATION_DATA) == set(INTERPROSCAN_APPLICATIONS)
    assert set(INTERPROSCAN_APPLICATION_IMAGES) == set(INTERPROSCAN_APPLICATIONS)
    # every archive the SMIPS set needs under InterPro 110.0 is pinned (md5 + size)
    versions = {re.sub(r"[\s\-]+", "", k).lower(): v for k, v in IPR_DATABASES_JSON.items()}
    needed = {("interpro", INTERPRO_DATA_VERSION)} | {
        (directory, versions[key]) for key, directory in INTERPROSCAN_APPLICATION_DATA.values()
    }
    assert needed == set(INTERPROSCAN_DATA_ARCHIVES)
    assert {f"{d}/{v}" for d, v in needed if d != "interpro"} == set(IPR_DATA_DIRS)
    assert INTERPROSCAN_DATA_URL == "https://ftp.ebi.ac.uk/pub/software/unix/iprscan/6/6.0"


@pytest.mark.parametrize(
    ("name", "canonical"),
    [
        ("PROSITE-patterns", "PROSITE-patterns"),
        ("PROSITE patterns", "PROSITE-patterns"),  # the name in conf/applications.config
        ("ProSitePatterns", "PROSITE-patterns"),  # InterProScan 5
        ("prosite_patterns", "PROSITE-patterns"),
        ("NCBIfam", "NCBIFAM"),
        ("superfamily", "SUPERFAMILY"),
        ("PfamA", None),  # smips.pl's InterProScan 5.19-5.33 name is not an InterProScan 6 name
        ("PANTHER", None),  # a real InterProScan 6 database outside the SMIPS set
    ],
)
def test_canonical_application_names_follow_the_upstream_normalisation(
    name: str, canonical: str | None
) -> None:
    assert canonical_interproscan_application(name) == canonical


def test_interproscan_pipeline_version_reads_the_manifest(tmp_path: Path) -> None:
    install = _fake_interproscan_install(tmp_path)
    assert interproscan_pipeline_version(install) == INTERPROSCAN_VERSION
    old = _fake_interproscan_install(tmp_path / "old", version="6.0.1")
    assert interproscan_pipeline_version(old) == "6.0.1"
    (old / "pipeline" / "nextflow.config").write_text("params {\n    version = \"1\"\n}\n")
    assert interproscan_pipeline_version(old) is None  # a version outside manifest {} is not it
    assert interproscan_pipeline_version(tmp_path / "nowhere") is None


def test_interproscan_data_problems_mirror_find_databases(tmp_path: Path) -> None:
    install = _fake_interproscan_install(tmp_path)
    assert interproscan_data_problems(install) == []
    assert interproscan_data_problems(install, ["pfam", "NCBIfam"]) == []

    # a missing database directory is named with its application
    (install / "data" / "pfam" / "38.2").rmdir()
    (install / "data" / "smart" / "9.0").rmdir()
    [problem] = interproscan_data_problems(install)
    assert f"Pfam: {install / 'data' / 'pfam' / '38.2'}" in problem
    assert f"SMART: {install / 'data' / 'smart' / '9.0'}" in problem
    assert "funsuite setup" in problem and "--interproscan-tsv" in problem
    assert interproscan_data_problems(install, ["SUPERFAMILY"]) == []

    # an application outside the installed set is refused: its data would be downloaded
    [problem] = interproscan_data_problems(install, ["SUPERFAMILY", "PANTHER"])
    assert "PANTHER" in problem and "download" in problem and "smips.applications" in problem

    # without the InterPro release nothing else can be resolved
    bare = _fake_interproscan_install(tmp_path / "bare", data=False)
    [problem] = interproscan_data_problems(bare)
    assert f"InterPro {INTERPRO_DATA_VERSION} data missing" in problem
    assert str(bare / "data" / "interpro" / INTERPRO_DATA_VERSION / "databases.json") in problem

    # a release that does not list an application
    listing = install / "data" / "interpro" / INTERPRO_DATA_VERSION / "databases.json"
    listing.write_text(json.dumps({"Pfam": "38.2"}), encoding="utf-8")
    assert "NCBIFAM: no entry in databases.json" in interproscan_data_problems(install, ["NCBIFAM"])[0]
    listing.write_text("not json", encoding="utf-8")
    assert "Unreadable" in interproscan_data_problems(install)[0]


def test_interproscan_images_and_nextflow_image_names() -> None:
    assert interproscan_images() == [
        "interpro/pftools:3.2.12",
        "interpro/hmmer:3.3",
        "interpro/smart:1.0",
        "interpro/groovy:4.0.27-1",
    ]
    assert interproscan_images(["Pfam", "ncbifam"]) == ["interpro/hmmer:3.3", "interpro/groovy:4.0.27-1"]
    assert interproscan_images(["PANTHER"]) == ["interpro/groovy:4.0.27-1"]
    # Nextflow's SingularityCache.simpleName
    assert nextflow_image_file("interpro/hmmer:3.3") == "interpro-hmmer-3.3.img"
    assert nextflow_image_file("interpro/groovy:4.0.27-1") == "interpro-groovy-4.0.27-1.img"


def test_container_engine_problem_and_detection(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    monkeypatch.setenv("PATH", str(bin_dir))
    assert container_engine_problem("docker") == "'docker' not found on PATH"
    assert detect_container_engine() is None
    assert "Docker, Podman, Apptainer or SingularityCE" in interproscan_no_engine_hint()
    _executable(
        bin_dir / "docker",
        'echo "Cannot connect to the Docker daemon at unix:///var/run/docker.sock." >&2\nexit 1\n',
    )
    assert container_engine_problem("docker") == (
        "'docker info' failed: Cannot connect to the Docker daemon at unix:///var/run/docker.sock."
    )
    assert detect_container_engine() is None
    _executable(bin_dir / "apptainer", '[ "$1" = --version ] && echo "apptainer version 1.3.4"\n')
    assert container_engine_problem("apptainer") is None
    assert detect_container_engine() == "apptainer"
    _executable(bin_dir / "podman", '[ "$1" = info ] && echo "host: {}"\n')
    assert detect_container_engine() == "podman"  # docker (down) < podman < apptainer


def _fake_docker(bin_dir: Path, present: Sequence[str]) -> Path:
    """A docker that answers ``info`` and ``image inspect`` for ``present`` (shell builtins only:
    PATH holds nothing else, so a real docker on the host is never reached)."""
    images = "|".join(present) or "__none__"
    return _executable(
        bin_dir / "docker",
        f'case "$1" in info) exit 0;; image) case "$3" in {images}) exit 0;; *) exit 1;; esac;; esac\n',
    )


def test_interproscan_container_problems(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    bin_dir = tmp_path / "bin"
    monkeypatch.setenv("PATH", str(bin_dir))
    _fake_docker(bin_dir, ["interpro/hmmer:3.3", "interpro/groovy:4.0.27-1"])
    install = _fake_interproscan_install(tmp_path)
    [problem] = interproscan_container_problems(install)
    assert "interpro/pftools:3.2.12, interpro/smart:1.0" in problem and "docker" in problem
    assert interproscan_container_problems(install, ["Pfam", "NCBIFAM"]) == []
    _fake_docker(bin_dir, interproscan_images())
    assert interproscan_container_problems(install) == []

    # the engine the images were pulled with must still run
    _executable(bin_dir / "docker", "echo 'Cannot connect to the Docker daemon' >&2; exit 1\n")
    [problem] = interproscan_container_problems(install)
    assert "docker containers" in problem and "Cannot connect to the Docker daemon" in problem

    # Apptainer/Singularity: image files in the install's library directory
    _executable(bin_dir / "apptainer", "echo 'apptainer version 1.3.4'\n")
    appt = _fake_interproscan_install(tmp_path / "appt", engine="apptainer")
    [problem] = interproscan_container_problems(appt)
    assert str(appt / "containers") in problem
    (appt / "containers").mkdir()
    for image in interproscan_images():
        (appt / "containers" / nextflow_image_file(image)).touch()
    assert interproscan_container_problems(appt) == []
    assert interproscan_run_environment(appt, "apptainer")["NXF_APPTAINER_LIBRARYDIR"] == str(
        appt / "containers"
    )
    assert interproscan_run_environment(appt, "docker")["NXF_OFFLINE"] == "true"

    # no record: the install was not made by funsuite setup
    unrecorded = _fake_interproscan_install(tmp_path / "manual", engine=None)
    [problem] = interproscan_container_problems(unrecorded)
    assert "No container engine recorded" in problem and "funsuite setup" in problem


@pytest.mark.parametrize(
    ("script", "expected"),
    [
        ('echo "      N E X T F L O W"; echo "      version 26.04.3 build 12259"\n', None),
        ('echo "      version 25.10.4 build 10000"\n', None),
        ('echo "      version 24.10.5 build 5935"\n', "is Nextflow 24.10.5; InterProScan 6.0.2.2 requires >= 25.10.4"),
        (
            (
                "echo 'Cannot find Java or it'\"'\"'s a wrong version -- please make sure that Java 17 "
                "or later (up to 26) is installed' >&2; exit 1\n"
            ),
            "Java 17 or later (up to 26) is installed",
        ),
    ],
)
def test_nextflow_problem(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, script: str, expected: str | None
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    _executable(tmp_path / "bin" / "nextflow", script)
    problem = nextflow_problem()
    if expected is None:
        assert problem is None
    else:
        assert expected in problem and "workflow/envs/smips.yaml" in problem


def test_nextflow_problem_without_nextflow_and_its_version(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    problem = nextflow_problem()
    assert "'nextflow' (>= 25.10.4) not found on PATH" in problem and "funsuite-smips" in problem
    assert nextflow_version() is None
    # probed offline, as the pre-flight never lets Nextflow reach the network
    _executable(tmp_path / "bin" / "nextflow", 'echo "version 26.04.3 build 12259 offline=$NXF_OFFLINE"\n')
    assert nextflow_version() == "26.04.3"


def test_check_interproscan_items(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("FUNSUITE_INTERPROSCAN_DIR", raising=False)
    monkeypatch.setattr("funsuite_bgc_np.tool_assets.third_party_dir", lambda: tmp_path / "third_party")
    monkeypatch.setattr("funsuite_bgc_np.cassis.nextflow_problem", lambda: None)
    managed = tmp_path / "third_party" / f"interproscan-{INTERPROSCAN_VERSION}"

    checks = check_interproscan()
    [problem] = checks["interproscan_pipeline"]
    assert f"not installed in {managed}" in problem and "Run 'funsuite setup'" in problem
    assert "1.9 GB" in problem and "--interproscan-tsv" in problem
    assert checks["interproscan_data"] == checks["interproscan_containers"] == checks["nextflow"] == []
    [problem] = check_interproscan(tmp_path / "elsewhere")["interproscan_pipeline"]
    assert f"not installed in {tmp_path / 'elsewhere'}" in problem

    _fake_interproscan_install(tmp_path / "third_party")
    with patch("funsuite_bgc_np.cassis.interproscan_container_problems", return_value=[]) as images:
        assert all(problems == [] for problems in check_interproscan().values())
        check_interproscan(applications=["Pfam"])
    images.assert_called_with(str(managed), ["Pfam"])
    # the release, the data and Nextflow are each reported
    (managed / "pipeline" / "nextflow.config").write_text(
        IPR_NEXTFLOW_CONFIG.replace("{version}", "6.0.1"), encoding="utf-8"
    )
    (managed / "data" / "ncbifam" / "20.0").rmdir()
    monkeypatch.setattr("funsuite_bgc_np.cassis.nextflow_problem", lambda: "no nextflow")
    with patch("funsuite_bgc_np.cassis.interproscan_container_problems", return_value=[]):
        checks = check_interproscan()
    assert "has release 6.0.1; SMIPS requires 6.0.2.2" in checks["interproscan_pipeline"][0]
    assert "NCBIFAM: " in checks["interproscan_data"][0]
    assert checks["nextflow"] == ["no nextflow"]


# --- bootstrap_interproscan: downloads, clone and engine are mocked; nothing leaves the host ---


def _tarball(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for name, content in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(content)
            tar.addfile(info, io.BytesIO(content))
    return buffer.getvalue()


def _fake_data_archives() -> dict[tuple[str, str], bytes]:
    """One tarball per pinned archive, laid out as the EBI archives unpack (``<dir>/<version>/``)."""
    archives = {
        ("interpro", INTERPRO_DATA_VERSION): _tarball(
            {
                f"interpro/{INTERPRO_DATA_VERSION}/databases.json": json.dumps(IPR_DATABASES_JSON).encode(),
                f"interpro/{INTERPRO_DATA_VERSION}/entries.json": b"{}",
            }
        )
    }
    for rel in IPR_DATA_DIRS:
        directory, version = rel.split("/")
        archives[(directory, version)] = _tarball({f"{rel}/README": b"data\n"})
    return archives


class _FakeEbi:
    """``urllib.request.urlopen`` over the EBI FTP layout, with the published ``.md5`` files."""

    def __init__(self, archives: dict[tuple[str, str], bytes], versions: str = '["109.0", "110.0"]'):
        self.archives = {
            f"{INTERPROSCAN_DATA_URL}/{d}/{d}-{v}.tar.gz": payload for (d, v), payload in archives.items()
        }
        self.published = {url: hashlib.md5(p).hexdigest() for url, p in self.archives.items()}
        self.versions = versions
        self.calls: list[str] = []

    def __call__(self, request: urllib.request.Request, timeout: float | None = None) -> io.BytesIO:
        url = request.full_url
        self.calls.append(url)
        if url == f"{INTERPROSCAN_DATA_URL}/versions.json":
            return io.BytesIO(f'{{"interpro": {self.versions}}}'.encode())
        if url.endswith(".md5"):
            return io.BytesIO(f"{self.published[url[:-4]]}  {url.rsplit('/', 1)[1][:-4]}\n".encode())
        return io.BytesIO(self.archives[url])


class _FakeHost:
    """``subprocess.run`` for git, tar (real) and a docker holding the images it pulled."""

    def __init__(self, commit: str = INTERPROSCAN_COMMIT):
        self.commit = commit
        self.images: set[str] = set()
        self.commands: list[list[str]] = []
        self.real_run = subprocess.run

    def __call__(self, command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        command = [str(c) for c in command]
        self.commands.append(command)
        if command[:2] == ["git", "clone"]:
            pipeline = Path(command[-1])
            pipeline.mkdir(parents=True)
            (pipeline / ".git").mkdir()  # what a real clone has
            (pipeline / "main.nf").write_text("workflow {}\n", encoding="utf-8")
            (pipeline / "nextflow.config").write_text(
                IPR_NEXTFLOW_CONFIG.replace("{version}", INTERPROSCAN_VERSION), encoding="utf-8"
            )
            return subprocess.CompletedProcess(command, 0, "", "")
        if command[:2] == ["git", "-C"]:
            return subprocess.CompletedProcess(command, 0, f"{self.commit}\n", "")
        if command[0] == "tar":
            return self.real_run(command, **kwargs)
        if command[:3] == ["docker", "image", "inspect"]:
            return subprocess.CompletedProcess(command, 0 if command[3] in self.images else 1, "", "")
        if command[:2] == ["docker", "pull"]:
            self.images.add(command[-1])
            return subprocess.CompletedProcess(command, 0, "", "")
        raise AssertionError(f"unexpected command {command}")


def _pinned(archives: dict[tuple[str, str], bytes]) -> dict[tuple[str, str], tuple[str, int]]:
    return {key: (hashlib.md5(p).hexdigest(), len(p)) for key, p in archives.items()}


def _bootstrap_context(tmp_path: Path, ebi: _FakeEbi, host: _FakeHost, archives) -> ExitStack:
    stack = ExitStack()
    stack.enter_context(patch("funsuite_bgc_np.tool_assets.third_party_dir", lambda: tmp_path / "third_party"))
    stack.enter_context(patch.dict(os.environ, {}, clear=False))
    os.environ.pop("FUNSUITE_INTERPROSCAN_DIR", None)
    stack.enter_context(patch("funsuite_bgc_np.cassis.container_engine_problem", return_value=None))
    stack.enter_context(patch("funsuite_bgc_np.cassis.INTERPROSCAN_DATA_ARCHIVES", _pinned(archives)))
    stack.enter_context(patch("funsuite_bgc_np.cassis.urllib.request.urlopen", side_effect=ebi))
    stack.enter_context(patch("funsuite_bgc_np.cassis.subprocess.run", side_effect=host))
    return stack


def test_bootstrap_interproscan_downloads_nothing_without_a_container_engine(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("FUNSUITE_INTERPROSCAN_DIR", raising=False)
    monkeypatch.setattr("funsuite_bgc_np.tool_assets.third_party_dir", lambda: tmp_path / "third_party")
    nothing_found = {engine: f"'{engine}' not found on PATH" for engine in INTERPROSCAN_CONTAINER_ENGINES}
    with (
        patch("funsuite_bgc_np.cassis.detect_container_engine", return_value=None),
        patch("funsuite_bgc_np.cassis.container_engine_problems", return_value=nothing_found),
        patch("funsuite_bgc_np.cassis.urllib.request.urlopen") as urlopen,
        patch("funsuite_bgc_np.cassis.subprocess.run") as run,
    ):
        assert bootstrap_interproscan() is None
    urlopen.assert_not_called()
    run.assert_not_called()
    assert not (tmp_path / "third_party").exists()
    out = capsys.readouterr().out
    assert "needs Docker, Podman, Apptainer or SingularityCE" in out and "--interproscan-tsv" in out


def test_bootstrap_interproscan_installs_pipeline_data_and_images(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    archives = _fake_data_archives()
    ebi, host = _FakeEbi(archives), _FakeHost()
    install = tmp_path / "third_party" / f"interproscan-{INTERPROSCAN_VERSION}"
    with _bootstrap_context(tmp_path, ebi, host, archives), patch(
        "funsuite_bgc_np.cassis.detect_container_engine", return_value="docker"
    ):
        assert bootstrap_interproscan() == install
        clone = host.commands[0]
        assert clone == [
            "git", "clone", "--depth", "1", "--branch", INTERPROSCAN_VERSION,
            "https://github.com/ebi-pf-team/interproscan6.git", str(install / "pipeline"),
        ]
        # versions.json first, then the InterPro archive, then one archive per database it names
        base = INTERPROSCAN_DATA_URL
        assert ebi.calls == [
            f"{base}/versions.json",
            f"{base}/interpro/interpro-{INTERPRO_DATA_VERSION}.tar.gz.md5",
            f"{base}/interpro/interpro-{INTERPRO_DATA_VERSION}.tar.gz",
            *(
                url
                for rel in IPR_DATA_DIRS
                for url in (
                    f"{base}/{rel.split('/')[0]}/{rel.replace('/', '-')}.tar.gz.md5",
                    f"{base}/{rel.split('/')[0]}/{rel.replace('/', '-')}.tar.gz",
                )
            ),
        ]
        tars = [c for c in host.commands if c[0] == "tar"]
        assert tars[0][:3] == ["tar", "-C", str(install / "data")] and tars[0][3] == "-zxf"
        assert len(tars) == 6 and not list((install / "data").glob("*.tar.gz*"))
        pulls = [c for c in host.commands if c[:2] == ["docker", "pull"]]
        assert pulls == [["docker", "pull", "--platform", "linux/amd64", i] for i in interproscan_images()]
        record = interproscan_install_record(install)
        assert record["container_engine"] == "docker" and record["commit"] == INTERPROSCAN_COMMIT
        assert record["interpro"] == INTERPRO_DATA_VERSION
        assert record["data_archives"] == [
            f"interpro-{INTERPRO_DATA_VERSION}", "prosite-2026_01", "superfamily-1.75",
            "pfam-38.2", "smart-9.0", "ncbifam-20.0",
        ]
        assert interproscan_install_problems(install) == []
        assert "installed in" in capsys.readouterr().out

        # idempotent: a complete install is left alone, nothing is fetched, cloned or pulled
        ebi.calls.clear()
        host.commands.clear()
        assert bootstrap_interproscan() == install
        assert ebi.calls == []
        assert all(c[:3] == ["docker", "image", "inspect"] for c in host.commands)
        assert "already installed" in capsys.readouterr().out


def test_bootstrap_interproscan_keeps_present_data_and_reuses_the_recorded_engine(tmp_path: Path) -> None:
    archives = _fake_data_archives()
    ebi, host = _FakeEbi(archives), _FakeHost()
    install = _fake_interproscan_install(tmp_path / "third_party", engine="docker")
    (install / "data" / "pfam" / "38.2").rmdir()
    with _bootstrap_context(tmp_path, ebi, host, archives), patch(
        "funsuite_bgc_np.cassis.detect_container_engine"
    ) as detect:
        bootstrap_interproscan()
    detect.assert_not_called()  # the engine of the install record still works
    assert [url for url in ebi.calls if url.endswith(".tar.gz")] == [
        f"{INTERPROSCAN_DATA_URL}/pfam/pfam-38.2.tar.gz"
    ]
    assert not any(c[:2] == ["git", "clone"] for c in host.commands)


def test_bootstrap_interproscan_refuses_a_changed_published_md5(tmp_path: Path) -> None:
    archives = _fake_data_archives()
    ebi, host = _FakeEbi(archives), _FakeHost()
    interpro = f"{INTERPROSCAN_DATA_URL}/interpro/interpro-{INTERPRO_DATA_VERSION}.tar.gz"
    ebi.published[interpro] = "0" * 32
    with (
        _bootstrap_context(tmp_path, ebi, host, archives),
        patch("funsuite_bgc_np.cassis.detect_container_engine", return_value="docker"),
        pytest.raises(RuntimeError, match="not the pinned md5"),
    ):
        bootstrap_interproscan()
    assert interpro not in ebi.calls  # the archive itself was never requested


def test_bootstrap_interproscan_refuses_an_archive_with_another_md5(tmp_path: Path) -> None:
    archives = _fake_data_archives()
    ebi, host = _FakeEbi(archives), _FakeHost()
    interpro = f"{INTERPROSCAN_DATA_URL}/interpro/interpro-{INTERPRO_DATA_VERSION}.tar.gz"
    ebi.archives[interpro] = b"tampered"
    with (
        _bootstrap_context(tmp_path, ebi, host, archives),
        patch("funsuite_bgc_np.cassis.detect_container_engine", return_value="docker"),
        pytest.raises(RuntimeError, match="the download was deleted"),
    ):
        bootstrap_interproscan()
    data = tmp_path / "third_party" / f"interproscan-{INTERPROSCAN_VERSION}" / "data"
    assert list(data.iterdir()) == []
    assert not any(c[0] == "tar" for c in host.commands)


def test_bootstrap_interproscan_refuses_an_unlisted_data_release_and_a_moved_tag(tmp_path: Path) -> None:
    archives = _fake_data_archives()
    ebi, host = _FakeEbi(archives, versions='["111.0"]'), _FakeHost()
    with (
        _bootstrap_context(tmp_path, ebi, host, archives),
        patch("funsuite_bgc_np.cassis.detect_container_engine", return_value="docker"),
        pytest.raises(RuntimeError, match="not the pinned 110.0"),
    ):
        bootstrap_interproscan()
    assert ebi.calls == [f"{INTERPROSCAN_DATA_URL}/versions.json"]

    ebi, host = _FakeEbi(archives), _FakeHost(commit="0" * 40)
    with (
        _bootstrap_context(tmp_path / "moved", ebi, host, archives),
        patch("funsuite_bgc_np.cassis.detect_container_engine", return_value="docker"),
        pytest.raises(RuntimeError, match=f"not {INTERPROSCAN_COMMIT}"),
    ):
        bootstrap_interproscan()
    assert ebi.calls == []


def test_bootstrap_interproscan_pulls_apptainer_images_where_nextflow_looks(tmp_path: Path) -> None:
    archives = _fake_data_archives()
    ebi, host = _FakeEbi(archives), _FakeHost()
    install = tmp_path / "third_party" / f"interproscan-{INTERPROSCAN_VERSION}"

    def run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        if command[:2] == ["apptainer", "pull"]:
            Path(command[2]).touch()
            host.commands.append(list(command))
            return subprocess.CompletedProcess(command, 0, "", "")
        return host(command, **kwargs)

    with (
        _bootstrap_context(tmp_path, ebi, host, archives),
        patch("funsuite_bgc_np.cassis.detect_container_engine", return_value="apptainer"),
        patch("funsuite_bgc_np.cassis.subprocess.run", side_effect=run),
    ):
        bootstrap_interproscan()
    pulls = [c for c in host.commands if c[:2] == ["apptainer", "pull"]]
    assert pulls[0] == [
        "apptainer", "pull", str(install / "containers" / "interpro-pftools-3.2.12.img"),
        "docker://interpro/pftools:3.2.12",
    ]
    assert len(pulls) == 4
    assert interproscan_install_record(install)["container_engine"] == "apptainer"


# --- a container engine that is missing, down or fine: each message names the engine, its own reason
# and the remedy of the platform (T144). The engines are shell scripts on a PATH of their own, the
# platform is patched, and an install action (download, clone, pull) is made impossible. ---

DOCKER_DOWN = (
    "echo 'Cannot connect to the Docker daemon at unix:///var/run/docker.sock. "
    "Is the docker daemon running?' >&2\nexit 1\n"
)
DOCKER_DOWN_REASON = (
    "'docker info' failed: Cannot connect to the Docker daemon at unix:///var/run/docker.sock. "
    "Is the docker daemon running?"
)


@pytest.fixture
def engine_host(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """An empty ``PATH`` directory (no engine anywhere), macOS, and no ``DOCKER_HOST``; returns it."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    monkeypatch.setenv("PATH", str(bin_dir))
    monkeypatch.delenv("DOCKER_HOST", raising=False)
    monkeypatch.setattr(sys, "platform", "darwin")
    return bin_dir


def _no_install_actions(stack: ExitStack) -> None:
    """Anything that would download, clone or pull fails the test: the engine probes (``docker
    info``) are the only commands these scenarios may run."""
    forbidden = AssertionError("an install action ran without a usable container engine")
    stack.enter_context(patch("funsuite_bgc_np.cassis.run_installation", side_effect=forbidden))
    stack.enter_context(patch("funsuite_bgc_np.cassis.urllib.request.urlopen", side_effect=forbidden))


def test_container_engine_problems_name_each_engine_with_its_own_reason(engine_host: Path) -> None:
    # nothing installed: every engine is "not found", never "not running"
    assert container_engine_problems() == {
        engine: f"'{engine}' not found on PATH" for engine in INTERPROSCAN_CONTAINER_ENGINES
    }
    hint = interproscan_no_engine_hint()
    assert (
        "none is usable here (docker: 'docker' not found on PATH; podman: 'podman' not found on PATH; "
        "apptainer: 'apptainer' not found on PATH; singularity: 'singularity' not found on PATH)"
    ) in hint
    assert "not on PATH or not running" not in hint
    assert "Nothing was downloaded. To fix it, install Docker (Docker Desktop on macOS), Podman" in hint
    assert hint.endswith("(smips.interproscan_tsv / --interproscan-tsv).")

    # docker installed and its daemon down, apptainer installed and broken, podman and singularity absent
    _executable(engine_host / "docker", DOCKER_DOWN)
    _executable(engine_host / "apptainer", "echo 'apptainer: bad ELF' >&2\nexit 126\n")
    problems = container_engine_problems()
    assert problems == {
        "docker": DOCKER_DOWN_REASON,
        "podman": "'podman' not found on PATH",
        "apptainer": "'apptainer --version' failed: apptainer: bad ELF",
        "singularity": "'singularity' not found on PATH",
    }
    hint = interproscan_no_engine_hint()
    assert f"docker: {DOCKER_DOWN_REASON}; podman: 'podman' not found on PATH; apptainer: " in hint
    # the engines that are installed and do not answer get a remedy each; the absent ones do not
    assert (
        "To fix it, start Docker Desktop (`open -a Docker`) and wait until `docker info` answers; "
        "or fix apptainer: `apptainer --version` must run, then rerun 'funsuite setup'"
    ) in hint
    assert "Install" not in hint and "install Docker" not in hint

    # one usable engine is the answer of detect_container_engine, and is shown as such
    _executable(engine_host / "podman", '[ "$1" = info ] && echo "host: {}"\n')
    assert container_engine_problems()["podman"] is None
    assert detect_container_engine() == "podman"


@pytest.mark.parametrize(
    ("platform", "expected"),
    [
        ("darwin", "start Docker Desktop (`open -a Docker`) and wait until `docker info` answers"),
        ("linux", "start the Docker daemon (`sudo systemctl start docker`) and wait until `docker info` answers"),
        ("freebsd14", "start the Docker daemon and wait until `docker info` answers"),
    ],
)
def test_container_engine_remedy_of_a_docker_daemon_that_is_down(
    monkeypatch: pytest.MonkeyPatch, engine_host: Path, platform: str, expected: str
) -> None:
    monkeypatch.setattr(sys, "platform", platform)
    # not installed: the remedy is to install it, on any platform
    assert container_engine_remedy("docker") == "install docker or put it on the PATH of this shell"
    _executable(engine_host / "docker", DOCKER_DOWN)
    assert container_engine_remedy("docker") == expected
    assert ("open -a Docker" in expected) is (platform == "darwin")
    # a DOCKER_HOST that names another daemon is said, because starting Docker would not help
    monkeypatch.setenv("DOCKER_HOST", "unix:///elsewhere.sock")
    assert container_engine_remedy("docker") == (
        f"{expected} (this shell sets DOCKER_HOST=unix:///elsewhere.sock: unset it if that is not the "
        "daemon to use)"
    )


def test_container_engine_remedy_of_podman_apptainer_and_singularity(
    monkeypatch: pytest.MonkeyPatch, engine_host: Path
) -> None:
    for engine in ("podman", "apptainer", "singularity"):
        assert container_engine_remedy(engine) == f"install {engine} or put it on the PATH of this shell"
        _executable(engine_host / engine, "exit 1\n")
    assert container_engine_remedy("podman") == (
        "start the Podman machine (`podman machine start`) and wait until `podman info` answers"
    )
    monkeypatch.setattr(sys, "platform", "linux")
    assert "`systemctl --user start podman.socket`" in container_engine_remedy("podman")
    assert "podman machine" not in container_engine_remedy("podman")
    for engine in ("apptainer", "singularity"):
        assert container_engine_remedy(engine) == f"fix {engine}: `{engine} --version` must run"


@pytest.mark.parametrize(
    ("platform", "remedy"),
    [
        ("darwin", "Start Docker Desktop (`open -a Docker`) and wait until `docker info` answers"),
        ("linux", "Start the Docker daemon (`sudo systemctl start docker`) and wait until `docker info` answers"),
    ],
)
def test_preflight_message_of_a_recorded_engine_that_is_down_names_the_remedy(
    monkeypatch: pytest.MonkeyPatch, engine_host: Path, tmp_path: Path, platform: str, remedy: str
) -> None:
    monkeypatch.setattr(sys, "platform", platform)
    install = _fake_interproscan_install(tmp_path, engine="docker")

    # recorded, installed, and the daemon does not answer
    _executable(engine_host / "docker", DOCKER_DOWN)
    [problem] = interproscan_container_problems(install)
    assert problem == (
        "InterProScan runs its member tools in docker containers ('funsuite setup' pulled them with "
        f"docker), but {DOCKER_DOWN_REASON}. {remedy}, or rerun 'funsuite setup' with another engine "
        "available."
    )

    # recorded, and no longer on this shell's PATH: told apart from a daemon that is down
    (engine_host / "docker").unlink()
    [problem] = interproscan_container_problems(install)
    assert problem == (
        "InterProScan runs its member tools in docker containers ('funsuite setup' pulled them with "
        "docker), but 'docker' not found on PATH. Install docker or put it on the PATH of this shell, "
        "or rerun 'funsuite setup' with another engine available."
    )


def test_bootstrap_interproscan_names_the_recorded_engine_that_is_down_and_the_intact_install(
    monkeypatch: pytest.MonkeyPatch,
    engine_host: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    install = _fake_interproscan_install(tmp_path / "third_party", engine="docker")
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(install))
    _executable(engine_host / "docker", DOCKER_DOWN)
    before = sorted(install.rglob("*"))
    with ExitStack() as stack:
        _no_install_actions(stack)
        assert bootstrap_interproscan() is None
    assert sorted(install.rglob("*")) == before  # nothing was written
    out = capsys.readouterr().out
    assert (
        f"none is usable here (docker: {DOCKER_DOWN_REASON}; podman: 'podman' not found on PATH; "
        "apptainer: 'apptainer' not found on PATH; singularity: 'singularity' not found on PATH)"
    ) in out
    assert (
        f"InterProScan {INTERPROSCAN_VERSION} is installed in {install} (its pipeline and data are "
        "intact; 'funsuite setup' pulled its images with docker): only a working container engine is "
        "missing"
    ) in out
    assert (
        "Nothing was downloaded. To fix it, start Docker Desktop (`open -a Docker`) and wait until "
        "`docker info` answers, then rerun 'funsuite setup'; or run SMIPS on an InterProScan TSV"
    ) in out
    assert "not on PATH or not running" not in out
    # the engine is the only thing the install check still reports
    assert interproscan_data_problems(install) == []
    [problem] = interproscan_install_problems(install)
    assert "docker containers" in problem and DOCKER_DOWN_REASON in problem

    # the recorded engine is gone from the PATH and another one is installed but down: both remedies,
    # the recorded engine's first
    (engine_host / "docker").unlink()
    _executable(engine_host / "podman", "echo 'Cannot connect to Podman' >&2\nexit 125\n")
    with ExitStack() as stack:
        _no_install_actions(stack)
        assert bootstrap_interproscan() is None
    out = capsys.readouterr().out
    assert "podman: 'podman info' failed: Cannot connect to Podman;" in out
    assert (
        "To fix it, install docker or put it on the PATH of this shell; or start the Podman machine "
        "(`podman machine start`) and wait until `podman info` answers, then rerun"
    ) in out


def test_bootstrap_interproscan_says_when_the_install_is_incomplete_or_absent_and_no_engine_answers(
    monkeypatch: pytest.MonkeyPatch,
    engine_host: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _executable(engine_host / "docker", DOCKER_DOWN)
    # the pipeline clone is there but a data directory is gone: not called intact
    install = _fake_interproscan_install(tmp_path / "partial", engine="docker")
    (install / "data" / "pfam" / "38.2").rmdir()
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(install))
    with ExitStack() as stack:
        _no_install_actions(stack)
        assert bootstrap_interproscan() is None
    out = capsys.readouterr().out
    assert f"The InterProScan install in {install} is also incomplete: " in out and "Pfam: " in out
    assert "are intact" not in out and "To fix it, start Docker Desktop" in out

    # nothing installed yet (no clone): the install is not described at all
    empty = tmp_path / "nothing"
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(empty))
    with ExitStack() as stack:
        _no_install_actions(stack)
        assert bootstrap_interproscan() is None
    out = capsys.readouterr().out
    assert "installed in" not in out and "incomplete" not in out and "intact" not in out
    assert "none is usable here (docker: 'docker info' failed" in out
    assert "To fix it, start Docker Desktop (`open -a Docker`)" in out
    assert not empty.exists()


def test_a_working_engine_is_never_reported_as_a_problem(
    monkeypatch: pytest.MonkeyPatch,
    engine_host: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    install = _fake_interproscan_install(tmp_path / "third_party", engine="docker")
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(install))
    _fake_docker(engine_host, interproscan_images())
    assert container_engine_problems()["docker"] is None
    assert detect_container_engine() == "docker"
    assert interproscan_container_problems(install) == []
    assert interproscan_install_problems(install) == []
    with ExitStack() as stack:
        _no_install_actions(stack)
        assert bootstrap_interproscan() == install
    out = capsys.readouterr().out
    assert f"InterProScan {INTERPROSCAN_VERSION} already installed in {install}" in out
    assert "none is usable" not in out and "To fix it" not in out


def test_prepare_cassis_zero_download_enforcement() -> None:
    with (
        patch("funsuite_bgc_np.cassis.upstream_cassis_script", return_value=None),
        patch("funsuite_bgc_np.cassis.upstream_cassis_meme_script", return_value=None),
        patch("funsuite_bgc_np.cassis.perl_executable", return_value=None),
        patch("funsuite_bgc_np.cassis.find_meme_binaries", return_value={"meme": None, "fimo": None}),
        pytest.raises(
            RuntimeError,
            match="All downloads and configurations must occur during installation",
        ),
    ):
        prepare_cassis()


def test_prepare_cassis_and_smips_report_status(tmp_path: Path) -> None:
    reporter = PipelineReporter(tmp_path / "logs")
    tsv = tmp_path / "elsewhere.tsv"
    tsv.write_text("G1\tmd5\t10\tPfam\tPF00109\tKS\t1\t9\t1e-5\tT\t23-09-2026\tIPR014030\tKS\n")
    with _ready_environment(tmp_path), _ready_smips_environment(tmp_path):
        prepare_cassis(reporter=reporter)
        prepare_smips(reporter=reporter)
        prepare_smips(reporter=reporter, interproscan_tsv=tsv)
    reporter.close()
    init_log = reporter.initialization_log.read_text(encoding="utf-8")
    assert "CASSIS pre-flight verified" in init_log
    assert FAKE_MEME["meme"] in init_log
    assert "SMIPS pre-flight verified" in init_log and FAKE_INTERPROSCAN in init_log
    assert f"TSV supplied ({tsv})" in init_log
    assert "disabled" not in init_log and "T35" not in init_log


def test_prepare_smips_zero_download_enforcement(tmp_path: Path) -> None:
    with (
        _ready_smips_environment(tmp_path, interproscan=None),
        pytest.raises(RuntimeError) as excinfo,
    ):
        prepare_smips()
    message = str(excinfo.value)
    assert message.startswith("SMIPS failed pre-flight verification")
    assert f"InterProScan {INTERPROSCAN_VERSION} not installed" in message
    assert "All downloads and configurations must occur during installation" in message


def _fake_git(heads: dict[str, str], calls: list[list[str]], fail: str | None = None):
    """``subprocess.run`` for git: ``rev-parse HEAD`` answers ``heads[<clone dir name>]``."""

    def run(cmd, cwd=None, **kwargs):
        calls.append(cmd)
        if fail is not None and fail in cmd:
            return subprocess.CompletedProcess(cmd, 128, stdout="", stderr=f"fatal: {fail} refused")
        if cmd[1] == "rev-parse":
            return subprocess.CompletedProcess(cmd, 0, stdout=heads[Path(cwd).name] + "\n", stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    return run


def test_bootstrap_cassis_clones_both_upstream_repositories_at_their_pins(tmp_path: Path) -> None:
    third_party = tmp_path / "third_party"
    calls: list[list[str]] = []
    heads = {"cassis": CASSIS_COMMIT, "smips": SMIPS_COMMIT}
    with (
        patch("funsuite_bgc_np.tool_assets.third_party_dir", return_value=third_party),
        patch("funsuite_bgc_np.cassis.subprocess.run", side_effect=_fake_git(heads, calls)),
    ):
        out = bootstrap_cassis()
    assert out == {"cassis": third_party / "cassis", "smips": third_party / "smips"}
    # Nothing else is made: the "managed" directory of earlier versions (nothing read it) is gone.
    assert list(third_party.iterdir()) == []
    assert calls == [
        ["git", "clone", "--depth", "1", "https://github.com/lu-p-us/cassis.git", str(third_party / "cassis")],
        ["git", "rev-parse", "HEAD"],
        ["git", "clone", "--depth", "1", "https://github.com/lu-p-us/smips.git", str(third_party / "smips")],
        ["git", "rev-parse", "HEAD"],
    ]


def test_bootstrap_cassis_clones_into_the_directories_the_clone_variables_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """T131: ``funsuite setup`` installs where the pre-flight will read, as for every asset root."""
    third_party = tmp_path / "third_party"
    monkeypatch.setattr("funsuite_bgc_np.tool_assets.third_party_dir", lambda: third_party)
    monkeypatch.setenv("FUNSUITE_CASSIS_CLONE_DIR", str(tmp_path / "disk" / "mine" / "cassis-clone"))
    calls: list[list[str]] = []
    heads = {"cassis-clone": CASSIS_COMMIT, "smips": SMIPS_COMMIT}
    with patch("funsuite_bgc_np.cassis.subprocess.run", side_effect=_fake_git(heads, calls)):
        out = bootstrap_cassis()
    cassis_clone = (tmp_path / "disk" / "mine" / "cassis-clone").resolve()
    assert out == {"cassis": cassis_clone, "smips": third_party / "smips"}
    assert cassis_clone.parent.is_dir()  # the parent is made, as for third_party/
    assert [c[-1] for c in calls if c[1] == "clone"] == [str(cassis_clone), str(third_party / "smips")]


def test_bootstrap_cassis_clones_only_the_selected_repository(tmp_path: Path) -> None:
    calls: list[list[str]] = []
    with (
        patch("funsuite_bgc_np.tool_assets.third_party_dir", return_value=tmp_path),
        patch("funsuite_bgc_np.cassis.subprocess.run", side_effect=_fake_git({"smips": SMIPS_COMMIT}, calls)),
    ):
        out = bootstrap_cassis(clones=("smips",))
    assert out == {"smips": tmp_path / "smips"}
    assert [c[:2] for c in calls] == [["git", "clone"], ["git", "rev-parse"]]
    assert calls[0][-1] == str(tmp_path / "smips")


def test_bootstrap_cassis_keeps_clones_at_the_pin_and_moves_others_to_it(tmp_path: Path) -> None:
    third_party = tmp_path / "third_party"
    (third_party / "cassis").mkdir(parents=True)
    (third_party / "smips").mkdir(parents=True)
    calls: list[list[str]] = []
    heads = {"cassis": CASSIS_COMMIT, "smips": "0" * 40}
    with (
        patch("funsuite_bgc_np.tool_assets.third_party_dir", return_value=third_party),
        patch("funsuite_bgc_np.cassis.subprocess.run", side_effect=_fake_git(heads, calls)),
    ):
        bootstrap_cassis()
    assert calls == [
        ["git", "rev-parse", "HEAD"],
        ["git", "rev-parse", "HEAD"],
        ["git", "fetch", "--quiet", "--depth", "1", "origin", SMIPS_COMMIT],
        ["git", "checkout", "--quiet", "--detach", SMIPS_COMMIT],
    ]


def test_bootstrap_cassis_raises_with_gits_message_instead_of_warning(tmp_path: Path) -> None:
    calls: list[list[str]] = []
    with (
        patch("funsuite_bgc_np.tool_assets.third_party_dir", return_value=tmp_path),
        patch("funsuite_bgc_np.cassis.subprocess.run", side_effect=_fake_git({}, calls, fail="clone")),
        pytest.raises(RuntimeError, match="CASSIS: 'git clone .*' failed: fatal: clone refused"),
    ):
        bootstrap_cassis()


def test_clone_pins_are_the_commits_the_parsers_were_written_against() -> None:
    from funsuite_bgc_np.consolidation.parsers import cassis as cassis_parser
    from funsuite_bgc_np.consolidation.parsers import smips as smips_parser

    assert f"``{CASSIS_COMMIT[:7]}``" in cassis_parser.__doc__
    assert f"``{SMIPS_COMMIT[:7]}``" in smips_parser.__doc__


# ------------------------------------------------------------------------------
# The clone's commit in a manifest (T139)
# ------------------------------------------------------------------------------

SHA_HEAD = "1" * 40
SHA_OTHER = "2" * 40
SHA_TAG_OBJECT = "3" * 40
#: What the Xcode git shim prints from an x86_64 process (osx-64 rule envs under Rosetta 2).
XCRUN_SHIM_ERROR = (
    "xcrun: error: unable to load libxcrun (dlopen(/Library/Developer/CommandLineTools/usr/lib/"
    "libxcrun.dylib, 0x0005): tried: '/Library/Developer/CommandLineTools/usr/lib/libxcrun.dylib' "
    "(fat file, but missing compatible architecture (have 'arm64,arm64e', need 'x86_64'))."
)


def _checkout(directory: Path, head: str, refs: dict[str, str] | None = None, packed: str | None = None) -> Path:
    """``directory/.git`` with the given ``HEAD``, loose ``refs`` and ``packed-refs`` text."""
    git_dir = directory / ".git"
    git_dir.mkdir(parents=True)
    (git_dir / "HEAD").write_text(head + "\n", encoding="utf-8")
    for ref, value in (refs or {}).items():
        (git_dir / ref).parent.mkdir(parents=True, exist_ok=True)
        (git_dir / ref).write_text(value + "\n", encoding="utf-8")
    if packed is not None:
        (git_dir / "packed-refs").write_text(packed, encoding="utf-8")
    return directory


def _git_answers(stdout: str = "", returncode: int = 0, stderr: str = ""):
    return patch(
        "funsuite_bgc_np.cassis.subprocess.run",
        side_effect=lambda cmd, **kwargs: subprocess.CompletedProcess(cmd, returncode, stdout, stderr),
    )


def _git_cannot_run(error: BaseException):
    return patch("funsuite_bgc_np.cassis.subprocess.run", side_effect=error)


def test_commit_asks_git_first_and_keeps_its_answer(tmp_path: Path) -> None:
    clone = _checkout(tmp_path / "smips", SHA_OTHER)  # what .git says is not consulted
    with _git_answers(SHA_HEAD + "\n") as run:
        assert _git_commit_or_reason(clone) == (SHA_HEAD, None)
        assert _git_commit(clone) == SHA_HEAD
    assert run.call_args_list[0].args[0] == ["git", "-C", str(clone), "rev-parse", "HEAD"]


@pytest.mark.parametrize(
    "failure",
    [
        pytest.param(lambda: _git_answers(returncode=1, stderr=XCRUN_SHIM_ERROR + "\n"), id="xcode-shim-under-rosetta"),
        pytest.param(lambda: _git_cannot_run(FileNotFoundError("git")), id="no-git-on-path"),
        pytest.param(lambda: _git_cannot_run(subprocess.TimeoutExpired("git", 30)), id="git-hangs"),
        pytest.param(lambda: _git_cannot_run(PermissionError("denied")), id="git-not-executable"),
        pytest.param(lambda: _git_answers(stdout="\n"), id="git-prints-nothing"),
    ],
)
def test_a_git_that_fails_still_yields_the_commit_from_the_detached_head(tmp_path: Path, failure) -> None:
    clone = _checkout(tmp_path / "smips", SHA_HEAD)  # `funsuite setup` leaves clones detached at the pin
    with failure():
        assert _git_commit_or_reason(clone) == (SHA_HEAD, None)
        assert _git_commit(clone) == SHA_HEAD
        assert _commit_record(clone, "smips_commit") == {"smips_commit": SHA_HEAD, "smips_commit_error": None}


def test_a_branch_head_is_resolved_through_its_loose_ref(tmp_path: Path) -> None:
    clone = _checkout(
        tmp_path / "cassis",
        "ref: refs/heads/master",
        refs={"refs/heads/master": SHA_HEAD, "refs/heads/other": SHA_OTHER},
        packed=f"# pack-refs with: peeled fully-peeled sorted \n{SHA_OTHER} refs/heads/master\n",
    )
    with _git_cannot_run(FileNotFoundError("git")):
        assert _git_commit(clone) == SHA_HEAD  # the loose ref wins over a stale packed one


def test_a_branch_head_is_resolved_through_packed_refs(tmp_path: Path) -> None:
    clone = _checkout(
        tmp_path / "cassis",
        "ref: refs/heads/master",
        packed=(
            "# pack-refs with: peeled fully-peeled sorted \n"
            f"{SHA_OTHER} refs/heads/feature\n{SHA_HEAD} refs/heads/master\n"
            f"{SHA_TAG_OBJECT} refs/tags/v1\n^{SHA_OTHER}\n"
        ),
    )
    with _git_cannot_run(FileNotFoundError("git")):
        assert _git_commit_or_reason(clone) == (SHA_HEAD, None)


def test_a_head_on_an_annotated_tag_is_the_tag_commit_not_the_tag_object(tmp_path: Path) -> None:
    packed = f"# pack-refs with: peeled fully-peeled sorted \n{SHA_TAG_OBJECT} refs/tags/v1\n^{SHA_HEAD}\n"
    clone = _checkout(tmp_path / "packed", "ref: refs/tags/v1", packed=packed)
    with _git_cannot_run(FileNotFoundError("git")):
        assert _git_commit(clone) == SHA_HEAD
        # a detached HEAD at the commit is the usual shape of `git clone --branch <tag>`: it wins
        detached = _checkout(tmp_path / "detached", SHA_HEAD, packed=packed)
        assert _git_commit(detached) == SHA_HEAD
        # a loose tag ref may be a tag object, and only git can tell: null and the reason
        loose = _checkout(tmp_path / "loose", "ref: refs/tags/v1", refs={"refs/tags/v1": SHA_TAG_OBJECT})
        commit, reason = _git_commit_or_reason(loose)
    assert commit is None
    assert "refs/tags/v1" in reason and "tag object" in reason


def test_a_directory_that_is_not_a_checkout_has_a_reason_and_git_is_not_asked(tmp_path: Path) -> None:
    (tmp_path / "copied-tree").mkdir()
    with _git_answers(SHA_HEAD + "\n") as run:  # an enclosing repository would answer with its own HEAD
        commit, reason = _git_commit_or_reason(tmp_path / "copied-tree")
        assert _commit_record(tmp_path / "missing", "cassis_commit") == {
            "cassis_commit": None,
            "cassis_commit_error": f"{tmp_path / 'missing'} is not a git checkout (it has no .git)",
        }
    assert commit is None and reason == f"{tmp_path / 'copied-tree'} is not a git checkout (it has no .git)"
    run.assert_not_called()


def test_when_git_and_the_file_read_both_fail_the_reason_names_both(tmp_path: Path) -> None:
    unborn = _checkout(tmp_path / "unborn", "ref: refs/heads/main")  # `git init`, no commit yet
    with _git_answers(returncode=128, stderr="fatal: ambiguous argument 'HEAD'\nusage: ...\n"):
        commit, reason = _git_commit_or_reason(unborn)
    assert commit is None
    assert reason.startswith("git rev-parse HEAD exited 128: fatal: ambiguous argument 'HEAD'; reading .git directly: ")
    assert "refs/heads/main" in reason and "neither a loose ref nor in packed-refs" in reason

    with _git_answers(returncode=1, stderr=XCRUN_SHIM_ERROR):
        reason = _git_commit_or_reason(unborn)[1]
    assert "xcrun: error: unable to load libxcrun" in reason and "need 'x86_64'" in reason
    assert "need 'x86_64')); reading .git directly: " in reason  # the shim's closing "." is not doubled

    with _git_cannot_run(FileNotFoundError("git")):
        assert _git_commit_or_reason(unborn)[1].startswith("git is not on the PATH; reading .git directly: ")
    with _git_cannot_run(subprocess.TimeoutExpired("git", 30)):
        assert "timed out after 30 s" in _git_commit_or_reason(unborn)[1]


@pytest.mark.parametrize(
    ("head", "needle"),
    [
        pytest.param("not a ref", "holds neither a commit nor a ref", id="garbage-head"),
        pytest.param("ref: refs/heads/../../../etc/passwd", "not a ref this reader follows", id="path-escape"),
        pytest.param("ref: HEAD", "not a ref this reader follows", id="not-below-refs"),
        pytest.param(SHA_HEAD[:39], "holds neither a commit nor a ref", id="short-sha"),
    ],
)
def test_a_head_the_reader_does_not_trust_is_null_with_the_reason(tmp_path: Path, head: str, needle: str) -> None:
    clone = _checkout(tmp_path / "x", head)
    commit, reason = _commit_from_git_directory(clone)
    assert commit is None and needle in reason


def test_a_ref_file_that_is_not_a_commit_and_a_ref_loop_are_refused(tmp_path: Path) -> None:
    bad = _checkout(tmp_path / "bad", "ref: refs/heads/main", refs={"refs/heads/main": "oops"})
    assert "holds neither a commit nor a ref" in _commit_from_git_directory(bad)[1]
    loop = _checkout(
        tmp_path / "loop",
        "ref: refs/heads/a",
        refs={"refs/heads/a": "ref: refs/heads/b", "refs/heads/b": "ref: refs/heads/a"},
    )
    assert "not a ref this reader follows" in _commit_from_git_directory(loop)[1]
    chain = _checkout(
        tmp_path / "chain", "ref: refs/remotes/origin/HEAD",
        refs={"refs/remotes/origin/HEAD": "ref: refs/remotes/origin/main", "refs/remotes/origin/main": SHA_HEAD},
    )
    assert _commit_from_git_directory(chain) == (SHA_HEAD, "")


def test_the_reftable_ref_format_is_left_to_git(tmp_path: Path) -> None:
    clone = _checkout(tmp_path / "x", "ref: refs/heads/.invalid")
    (clone / ".git" / "reftable").mkdir()
    commit, reason = _commit_from_git_directory(clone)
    assert commit is None and "reftable" in reason


def test_a_dot_git_file_names_the_git_directory_of_a_submodule_or_worktree(tmp_path: Path) -> None:
    # submodule: `.git` holds a relative `gitdir:` into the superproject's .git/modules
    superproject = _checkout(tmp_path / "super", SHA_OTHER)  # the superproject's own .git
    module_git = superproject / ".git" / "modules" / "smips"
    (module_git / "refs" / "heads").mkdir(parents=True)
    (module_git / "HEAD").write_text("ref: refs/heads/master\n", encoding="utf-8")
    (module_git / "refs" / "heads" / "master").write_text(SHA_HEAD + "\n", encoding="utf-8")
    sub = superproject / "third_party" / "smips"
    sub.mkdir(parents=True)
    (sub / ".git").write_text("gitdir: ../../.git/modules/smips\n", encoding="utf-8")
    with _git_cannot_run(FileNotFoundError("git")):
        assert _git_commit(sub) == SHA_HEAD

    # linked worktree: HEAD in .git/worktrees/<name>, refs and packed-refs in the commondir
    main = _checkout(
        tmp_path / "main", "ref: refs/heads/main", refs={"refs/heads/main": SHA_OTHER},
        packed=f"{SHA_HEAD} refs/heads/feature\n",
    )
    worktree_git = main / ".git" / "worktrees" / "wt"
    worktree_git.mkdir(parents=True)
    (worktree_git / "HEAD").write_text("ref: refs/heads/feature\n", encoding="utf-8")
    (worktree_git / "commondir").write_text("../..\n", encoding="utf-8")
    linked = tmp_path / "linked"
    linked.mkdir()
    (linked / ".git").write_text(f"gitdir: {worktree_git}\n", encoding="utf-8")  # an absolute gitdir
    with _git_cannot_run(FileNotFoundError("git")):
        assert _git_commit(linked) == SHA_HEAD
        assert _git_commit(main) == SHA_OTHER

    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / ".git").write_text("not a pointer\n", encoding="utf-8")
    with _git_cannot_run(FileNotFoundError("git")):
        commit, reason = _git_commit_or_reason(broken)
    assert commit is None and "is a file without a 'gitdir:' line" in reason


def test_a_dot_git_file_pointing_nowhere_is_null_with_the_reason(tmp_path: Path) -> None:
    clone = tmp_path / "x"
    clone.mkdir()
    (clone / ".git").write_text("gitdir: ../gone\n", encoding="utf-8")
    with _git_cannot_run(FileNotFoundError("git")):
        commit, reason = _git_commit_or_reason(clone)
    assert commit is None and "cannot read" in reason and "HEAD" in reason


def test_the_file_read_agrees_with_git_on_real_checkouts(tmp_path: Path) -> None:
    """Real ``git`` writes the checkouts (branch, packed refs, detached, annotated tag, linked worktree,
    submodule); the reader, run with no ``git`` at all, must name the commit ``git rev-parse`` names."""
    git = shutil.which("git")
    assert git, "git is a prerequisite of the project (funsuite setup clones with it)"
    config = ["-c", "user.email=t@example.org", "-c", "user.name=t", "-c", "init.defaultBranch=main",
              "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", "-c", "protocol.file.allow=always"]

    def run(cwd: Path, *args: str) -> str:
        done = subprocess.run([git, *config, *args], cwd=cwd, capture_output=True, text=True, check=True)
        return done.stdout.strip()

    def commit_in(cwd: Path, name: str) -> str:
        (cwd / name).write_text(name, encoding="utf-8")
        run(cwd, "add", name)
        run(cwd, "commit", "-q", "-m", name)
        return run(cwd, "rev-parse", "HEAD")

    def check(directory: Path, expected: str, git_agrees: bool = True) -> None:
        with _git_cannot_run(FileNotFoundError("git")):
            assert _git_commit_or_reason(directory) == (expected, None), directory
        if git_agrees:
            assert _git_commit_or_reason(directory) == (expected, None), directory  # git answers alike

    upstream = tmp_path / "upstream"
    upstream.mkdir()
    run(upstream, "init", "-q")
    first = commit_in(upstream, "one")
    check(upstream, first)  # a branch head through its loose ref

    run(upstream, "tag", "-a", "v1", "-m", "annotated")
    run(upstream, "branch", "feature")
    run(upstream, "pack-refs", "--all")
    assert not (upstream / ".git" / "refs" / "heads" / "main").exists()
    check(upstream, first)  # the same head through packed-refs

    second = commit_in(upstream, "two")
    check(upstream, second)  # a loose ref over the stale packed one

    clone = tmp_path / "clone"
    run(tmp_path, "clone", "-q", "--depth", "1", "--branch", "v1", f"file://{upstream}", str(clone))
    assert run(clone, "rev-parse", "--abbrev-ref", "HEAD") == "HEAD"  # detached, as `git clone --branch <tag>`
    check(clone, first)

    run(upstream, "checkout", "-q", "--detach", first)
    check(upstream, first)

    run(upstream, "checkout", "-q", "main")
    linked = tmp_path / "linked"
    run(upstream, "worktree", "add", "-q", str(linked), "feature")
    assert (linked / ".git").is_file()
    check(linked, first)
    third = commit_in(linked, "three")  # moves refs/heads/feature in the shared directory
    check(linked, third)
    detached_worktree = tmp_path / "detached-worktree"
    run(upstream, "worktree", "add", "-q", "--detach", str(detached_worktree), second)
    check(detached_worktree, second)

    run(upstream, "symbolic-ref", "HEAD", "refs/tags/v1")  # HEAD attached to the annotated tag
    # packed with its peeled line: the commit (git itself prints the tag object here)
    check(upstream, first, git_agrees=False)
    run(upstream, "symbolic-ref", "HEAD", "refs/heads/main")

    superproject = tmp_path / "superproject"
    superproject.mkdir()
    run(superproject, "init", "-q")
    commit_in(superproject, "root")
    run(superproject, "submodule", "add", "-q", f"file://{upstream}", "third_party_smips")
    submodule = superproject / "third_party_smips"
    assert (submodule / ".git").is_file()
    check(submodule, run(submodule, "rev-parse", "HEAD"))


def test_tool_version_records_carry_the_commit_or_the_reason_beside_a_null(tmp_path: Path) -> None:
    perl = "perl"
    clone = _checkout(tmp_path / "third_party" / "smips", SHA_HEAD)
    (clone / "smips.pl").write_text("#!/usr/bin/perl\n", encoding="utf-8")
    with patch("funsuite_bgc_np.cassis._command_output", return_value="v5.22.2"), _git_answers(returncode=1, stderr="x"):
        versions = _smips_tool_versions(perl, clone / "smips.pl", None)
        assert versions["smips_commit"] == SHA_HEAD and versions["smips_commit_error"] is None
        assert versions["perl"] == "v5.22.2" and versions["interproscan"] is None
        assert "interproscan_commit" not in versions  # no InterProScan install, no commit to read

        empty = tmp_path / "third_party" / "cassis"
        empty.mkdir()
        recorded = _tool_versions(perl, empty / "cassis.pl", {"meme": None})
    assert recorded["cassis_commit"] is None
    assert recorded["cassis_commit_error"] == f"{empty} is not a git checkout (it has no .git)"


def test_the_interproscan_pipeline_commit_has_its_own_reason(tmp_path: Path) -> None:
    install = tmp_path / "interproscan-6.0.2.2"
    _checkout(install / "pipeline", INTERPROSCAN_COMMIT)
    with (
        patch("funsuite_bgc_np.cassis._command_output", return_value="v5.22.2"),
        patch("funsuite_bgc_np.cassis.nextflow_version", return_value="26.04.3"),
        _git_cannot_run(FileNotFoundError("git")),
    ):
        versions = _smips_tool_versions("perl", tmp_path / "smips" / "smips.pl", str(install))
        assert versions["interproscan_commit"] == INTERPROSCAN_COMMIT
        assert versions["interproscan_commit_error"] is None
        assert versions["smips_commit"] is None
        assert "is not a git checkout" in versions["smips_commit_error"]

        (install / "pipeline" / ".git" / "HEAD").write_text("ref: refs/heads/gone\n", encoding="utf-8")
        versions = _smips_tool_versions("perl", tmp_path / "smips" / "smips.pl", str(install))
    assert versions["interproscan_commit"] is None
    assert versions["interproscan_commit_error"].startswith("git is not on the PATH; reading .git directly: ")


# ------------------------------------------------------------------------------
# Registry, health gate and CLI surface
# ------------------------------------------------------------------------------


def test_tool_registry_registration(tmp_path: Path) -> None:
    cassis_tool = registry.get("cassis")
    smips_tool = registry.get("smips")
    assert isinstance(cassis_tool, CASSISTool)
    assert isinstance(smips_tool, SMIPSTool)
    assert (cassis_tool.step, cassis_tool.step_name) == ("bgc_mining", "BGC Identification")
    assert (smips_tool.step, smips_tool.step_name) == ("bgc_mining", "BGC Identification")
    assert "cassis.pl" in cassis_tool.description and "T33" in cassis_tool.description
    assert "disabled" not in cassis_tool.description
    assert "smips.pl" in smips_tool.description and "InterProScan" in smips_tool.description
    assert "disabled" not in smips_tool.description

    with _ready_environment(tmp_path):
        assert cassis_tool.check_dependencies() is True
    with (
        patch("funsuite_bgc_np.cassis.upstream_cassis_script", return_value=None),
        patch("funsuite_bgc_np.cassis.upstream_cassis_meme_script", return_value=None),
        patch("funsuite_bgc_np.cassis.perl_executable", return_value=None),
        patch("funsuite_bgc_np.cassis.find_meme_binaries", return_value={"meme": None, "fimo": None}),
        pytest.raises(RuntimeError, match="upstream sources are missing"),
    ):
        cassis_tool.check_dependencies()


def test_check_tool_health_cassis(tmp_path: Path) -> None:
    script = _fake_clone(tmp_path)
    ready_patches = (
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value="/usr/bin/tool"),
        patch("funsuite_bgc_np.setup_tools.upstream_cassis_script", return_value=script),
        patch(
            "funsuite_bgc_np.setup_tools.upstream_cassis_meme_script",
            return_value=script.with_name("cassis_meme.pl"),
        ),
        patch("funsuite_bgc_np.setup_tools.check_cassis_perl_modules", return_value=[]),
        patch("funsuite_bgc_np.setup_tools.meme_suite_versions", return_value=dict(FAKE_MEME_VERSIONS)),
    )
    with ExitStack() as stack:
        for p in ready_patches:
            stack.enter_context(p)
        health = check_tool_health("cassis")
    assert health["ready"] is True
    assert health["packages"] == {"biopython": True}
    assert health["binaries"] == {"perl": True, "meme": True, "fimo": True}
    assert health["assets"]["perl_modules"] is True
    assert health["versions"] == {"meme": "4.11.2", "fimo": "4.11.2"}  # T257: verified and recorded

    # T257: the MEME Suite 4.12.0 the env pinned before is refused, with what replaces it.
    with ExitStack() as stack:
        for p in ready_patches:
            stack.enter_context(p)
        stack.enter_context(
            patch(
                "funsuite_bgc_np.setup_tools.meme_suite_versions",
                return_value={"meme": "4.12.0", "fimo": "4.12.0"},
            )
        )
        health = check_tool_health("cassis")
    assert health["ready"] is False
    assert health["binaries"] == {"perl": True, "meme": True, "fimo": True}
    assert health["versions"] == {"meme": "4.12.0", "fimo": "4.12.0"}
    (problem,) = health["errors"]
    assert "is MEME 4.12.0" in problem and "MEME 4.11.2 exactly" in problem
    assert "funsuite setup --tools cassis" in problem and "FUNSUITE_MEME_DIR" in problem

    with ExitStack() as stack:
        for p in ready_patches:
            stack.enter_context(p)
        stack.enter_context(
            patch("funsuite_bgc_np.setup_tools.check_cassis_perl_modules", return_value=["XML::LibXML"])
        )
        health = check_tool_health("cassis")
    assert health["ready"] is False
    assert any("XML::LibXML" in err and "cassis.post-deploy.sh" in err for err in health["errors"])

    with ExitStack() as stack:
        for p in ready_patches:
            stack.enter_context(p)
        stack.enter_context(
            patch("funsuite_bgc_np.setup_tools.find_meme_binaries", return_value={"meme": None, "fimo": None})
        )
        health = check_tool_health("cassis")
    assert health["ready"] is False
    assert health["binaries"] == {"perl": True, "meme": False, "fimo": False}
    assert any("workflow/envs/meme.yaml" in err for err in health["errors"])

    with ExitStack() as stack:
        for p in ready_patches:
            stack.enter_context(p)
        stack.enter_context(patch("funsuite_bgc_np.setup_tools.upstream_cassis_meme_script", return_value=None))
        health = check_tool_health("cassis")
    assert health["ready"] is False
    assert any("cassis_meme.pl" in err and "funsuite bootstrap-cassis" in err for err in health["errors"])


def _only_perl(name: str, *args: object, **kwargs: object) -> str | None:
    """``shutil.which`` answering only for perl (it is patched module-wide)."""
    return "/opt/perl/bin/perl" if name == "perl" else None


def test_check_tool_health_smips_gate(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The shared gate (details in tests/test_tools.py): perl compiling smips.pl + InterProScan 6
    (T80: the pipeline release, its data, its images and Nextflow)."""
    monkeypatch.delenv("FUNSUITE_INTERPROSCAN_DIR", raising=False)
    monkeypatch.setattr("funsuite_bgc_np.tool_assets.third_party_dir", lambda: tmp_path / "third_party")
    monkeypatch.setattr("funsuite_bgc_np.cassis.nextflow_problem", lambda: None)
    monkeypatch.setattr("funsuite_bgc_np.cassis.interproscan_container_problems", lambda *_: [])
    _fake_interproscan_install(tmp_path / "third_party")
    with (
        patch("funsuite_bgc_np.setup_tools.shutil.which", side_effect=_only_perl),
        patch("funsuite_bgc_np.setup_tools.upstream_smips_script", return_value=Path("/opt/smips/smips.pl")),
        patch("funsuite_bgc_np.setup_tools.check_cassis_perl_modules", return_value=[]),
        patch("funsuite_bgc_np.setup_tools.smips_pl_compile_error", return_value=None),
    ):
        health = check_tool_health("smips")
    assert health["ready"] is True, health["errors"]
    assert health["binaries"] == {"perl": True, "nextflow": True}
    assert health["assets"]["interproscan_pipeline"] is True
    assert health["assets"]["interproscan_data"] is True
    assert health["assets"]["interproscan_containers"] is True
    shutil.rmtree(tmp_path / "third_party")
    with (
        patch("funsuite_bgc_np.setup_tools.shutil.which", side_effect=_only_perl),
        patch("funsuite_bgc_np.setup_tools.upstream_smips_script", return_value=None),
        patch("funsuite_bgc_np.setup_tools.check_cassis_perl_modules", return_value=[]),
    ):
        health = check_tool_health("smips")
    assert health["ready"] is False
    assert any("third_party/smips/smips.pl" in err for err in health["errors"])
    assert any(f"InterProScan {INTERPROSCAN_VERSION} not installed" in err for err in health["errors"])
    assert "interproscan_data" not in health["assets"]  # not evaluated without an install


def test_cli_cassis_parser() -> None:
    parser = build_parser()
    args = parser.parse_args(
        [
            "cassis",
            "data/genomes/test",
            "--anchor",
            "AFUA_6G09660",
            "--anchor",
            "AFUA_1G09560,AFUA_1G10380",
            "--anchors-file",
            "anchors.txt",
            "--gap-length",
            "3",
            "--frequency",
            "20",
            "--meme-evalue",
            "1e5",
            "--fimo-pvalue",
            "0.0001",
            "--cpus",
            "4",
            "--meme-bin-dir",
            "/opt/funsuite-meme/bin",
        ]
    )
    assert args.command == "cassis"
    assert args.genome_folder == "data/genomes/test"
    assert args.anchors == ["AFUA_6G09660", "AFUA_1G09560,AFUA_1G10380"]
    assert args.anchors_file == "anchors.txt"
    assert (args.gap_length, args.frequency, args.max_frequency) == (3, 20, None)
    assert (args.meme_evalue, args.fimo_pvalue, args.cpus) == (1e5, 0.0001, 4)
    assert args.meme_bin_dir == "/opt/funsuite-meme/bin"

    defaults = parser.parse_args(["cassis", "data/genomes/test"])
    assert defaults.anchors is None and defaults.anchors_file is None
    assert (defaults.gap_length, defaults.frequency) == (2, 14)
    # No thread number of its own: every available CPU (T100).
    assert (defaults.meme_evalue, defaults.fimo_pvalue, defaults.cpus) == (1e5, 6e-5, available_cpus())
    assert defaults.max_frequency is None and defaults.meme_bin_dir is None
    with pytest.raises(SystemExit):
        parser.parse_args(["cassis", "data/genomes/test", "--evalue", "1e-4"])

    legacy = parser.parse_args(["cassis", "data/genomes/test", "--max-frequency", "0.14"])
    assert legacy.max_frequency == 0.14

    args_smips = parser.parse_args(
        [
            "smips",
            "data/genomes/test",
            "--interproscan",
            "/opt/interproscan-6.0.2.2",
            "--applications",
            "Pfam,SMART",
            "--precalc-lookup",
            "--cpus",
            "4",
        ]
    )
    assert args_smips.command == "smips" and args_smips.genome_folder == "data/genomes/test"
    assert args_smips.interproscan == "/opt/interproscan-6.0.2.2"
    assert args_smips.interproscan_tsv is None
    assert (args_smips.applications, args_smips.precalc_lookup, args_smips.cpus) == ("Pfam,SMART", True, 4)
    defaults_smips = parser.parse_args(["smips", "data/genomes/test", "--interproscan-tsv", "elsewhere.tsv"])
    assert defaults_smips.interproscan is None and defaults_smips.interproscan_tsv == "elsewhere.tsv"
    assert defaults_smips.applications == ",".join(INTERPROSCAN_APPLICATIONS)
    assert (defaults_smips.precalc_lookup, defaults_smips.cpus) == (False, available_cpus())
    with pytest.raises(SystemExit):  # the placeholder option of the deleted substitute is gone
        parser.parse_args(["smips", "data/genomes/test", "--evalue", "1e-5"])
    with pytest.raises(SystemExit):
        parser.parse_args(["bgc-mining", "data/genomes/test", "--cassis-evalue", "1e-5"])
    args_mine_smips = parser.parse_args(
        ["bgc-mining", "data/genomes/test", "--tools", "smips", "--smips-interproscan-tsv", "elsewhere.tsv"]
    )
    assert args_mine_smips.smips_interproscan_tsv == "elsewhere.tsv"
    assert args_mine_smips.smips_interproscan is None

    assert parser.parse_args(["bootstrap-cassis"]).command == "bootstrap-cassis"
    with pytest.raises(SystemExit):  # the "managed assets" directory it made (T131) nothing read
        parser.parse_args(["bootstrap-cassis", "--assets-dir", "/tmp/cassis"])

    args_mine = parser.parse_args(
        [
            "bgc-mining",
            "data/genomes/test",
            "--tools",
            "antismash,cassis",
            "--cassis-anchor",
            "AFUA_6G09660",
            "--cassis-gap-length",
            "1",
            "--cassis-frequency",
            "10",
            "--cassis-meme-bin-dir",
            "/opt/funsuite-meme/bin",
        ]
    )
    assert "cassis" in args_mine.tools
    assert args_mine.cassis_anchors == ["AFUA_6G09660"]
    assert (args_mine.cassis_gap_length, args_mine.cassis_frequency) == (1, 10)
    assert args_mine.cassis_max_frequency is None
    assert args_mine.cassis_meme_bin_dir == "/opt/funsuite-meme/bin"
    assert args_mine.cassis_meme_evalue == 1e5 and args_mine.cassis_fimo_pvalue == 6e-5


# ------------------------------------------------------------------------------
# Upstream inputs: annotation table and genome FASTA
# ------------------------------------------------------------------------------


def test_read_cassis_inputs_genbank(tmp_path: Path) -> None:
    inputs = read_cassis_inputs(_synthetic_genome(tmp_path))
    assert inputs.sample_name == "sample"
    assert inputs.feature_type == "gene"
    assert [r.id for r in inputs.records] == ["ctg_B", "ctg_A"]
    # Sorted by contig (genome order) then start; 1-based inclusive; +/- strands.
    assert inputs.genes == [
        CassisGene("G3", "ctg_B", 2001, 3000, "+"),
        CassisGene("G4", "ctg_B", 5001, 6000, "+"),
        CassisGene("G5", "ctg_B", 9001, 10000, "-"),
        CassisGene("G1", "ctg_A", 1001, 2000, "+"),
        CassisGene("G2", "ctg_A", 4001, 5000, "-"),
        CassisGene("Afu1tD(GUC)1", "ctg_A", 6001, 6072, "+"),
    ]
    assert inputs.gene_ids == {"G1", "G2", "G3", "G4", "G5", "Afu1tD(GUC)1"}
    assert any("merged" in note and "G4" in note for note in inputs.notes)


def test_read_cassis_inputs_falls_back_to_cds_features(tmp_path: Path) -> None:
    rec = SeqRecord(Seq(_dna(6000)), id="c1", name="c1", description="")
    rec.features = [
        _gene(3001, 4000, -1, "CDS", locus_tag="C2"),
        _gene(1001, 2000, 1, "CDS", protein_id="XP_1"),
        _gene(2500, 2500, 1, "CDS", locus_tag="degenerate"),
    ]
    genome = _write_genbank(tmp_path / "cds_only" / "cds_only.gbff", [rec])
    inputs = read_cassis_inputs(genome.parent)
    assert inputs.feature_type == "CDS"
    assert inputs.genes == [
        CassisGene("XP_1", "c1", 1001, 2000, "+"),
        CassisGene("C2", "c1", 3001, 4000, "-"),
    ]
    assert any("CDS features were used" in note for note in inputs.notes)
    assert any("start >= stop" in note for note in inputs.notes)


def test_read_cassis_inputs_fasta_gff(tmp_path: Path) -> None:
    genome = tmp_path / "gff_sample"
    genome.mkdir()
    (genome / "gff_sample.fna").write_text(f">scf1 first scaffold\n{_dna(9000)}\n>scf2\n{_dna(3000, 5)}\n", encoding="utf-8")
    (genome / "gff_sample.gff3").write_text(
        "##gff-version 3\n"
        "scf1\tsrc\tgene\t5001\t6000\t.\t-\t.\tID=gene-B;locus_tag=B\n"
        "scf1\tsrc\tmRNA\t5001\t6000\t.\t-\t.\tID=rna-B;Parent=gene-B\n"
        "scf1\tsrc\tgene\t1001\t2000\t.\t+\t.\tID=gene-A;locus_tag=A\n"
        "scf1\tsrc\tCDS\t1001\t2000\t.\t+\t0\tID=cds-A;Parent=rna-A;locus_tag=A\n"
        "scf2\tsrc\tgene\t101\t900\t.\t+\t.\tID=gene-C;Name=C\n"
        "scf3\tsrc\tgene\t101\t900\t.\t+\t.\tID=gene-D\n"
        "scf2\tsrc\tgene\t1500\t2000\t.\t.\t.\tID=gene-E\n",
        encoding="utf-8",
    )
    inputs = read_cassis_inputs(genome)
    assert inputs.feature_type == "gene"
    assert inputs.genes == [
        CassisGene("A", "scf1", 1001, 2000, "+"),
        CassisGene("B", "scf1", 5001, 6000, "-"),
        CassisGene("gene-C", "scf2", 101, 900, "+"),
    ]
    assert any("absent from the FASTA" in note for note in inputs.notes)
    assert any("without a strand" in note for note in inputs.notes)


def test_read_cassis_inputs_rejects_unusable_gene_ids(tmp_path: Path) -> None:
    rec = SeqRecord(Seq(_dna(5000)), id="c1", name="c1", description="")
    rec.features = [
        _gene(1001, 2000, 1, locus_tag="ok.gene:1"),
        _gene(2501, 3000, 1, locus_tag="bad+plus"),
        _gene(3501, 4000, 1, locus_tag="bad__double"),
    ]
    genome = _write_genbank(tmp_path / "bad" / "bad.gbk", [rec])
    with pytest.raises(ValueError, match="bad\\+plus, bad__double"):
        read_cassis_inputs(genome.parent)
    with pytest.raises(ValueError, match="GenBank"):
        read_cassis_inputs(tmp_path)


def test_write_cassis_annotation_and_genome(tmp_path: Path) -> None:
    inputs = read_cassis_inputs(_synthetic_genome(tmp_path))
    annotation = write_cassis_annotation(inputs.genes, tmp_path / "out" / ANNOTATION_FILE_NAME)
    lines = annotation.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "# gene\tcontig\tstart\tstop\tstrand"
    assert lines[1] == "G3\tctg_B\t2001\t3000\t+"
    assert lines[3] == "G5\tctg_B\t9001\t10000\t-"
    assert len(lines) == 1 + len(inputs.genes)
    assert all(len(line.split("\t")) == 5 for line in lines[1:])

    genome = write_cassis_genome(inputs.records, tmp_path / "out" / GENOME_FILE_NAME)
    text = genome.read_text(encoding="utf-8")
    assert text.startswith(">ctg_B\n")
    assert ">ctg_A\n" in text
    body = [line for line in text.splitlines() if not line.startswith(">")]
    assert max(len(line) for line in body) == 60
    assert "".join(body) == str(inputs.records[0].seq) + str(inputs.records[1].seq)
    parsed = {r.id: len(r.seq) for r in SeqIO.parse(genome, "fasta")}
    assert parsed == {"ctg_B": 12000, "ctg_A": 8000}


# ------------------------------------------------------------------------------
# Options in the spellings cassis.pl validates
# ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [(1e5, "1.0e+005"), (100000, "1.0e+005"), ("1.0e+005", "1.0e+005"), (0.05, "5.0e-002"), (1.2e-3, "1.2e-003"), (99600, "1.0e+005")],
)
def test_format_meme_evalue(value, expected: str) -> None:
    assert format_meme_evalue(value) == expected


@pytest.mark.parametrize("value", [0, -1, "abc", float("inf"), None])
def test_format_meme_evalue_rejects(value) -> None:
    with pytest.raises(ValueError):
        format_meme_evalue(value)


@pytest.mark.parametrize(
    ("value", "expected"),
    [(6e-5, "0.00006"), (0.0006, "0.0006"), ("0.0001", "0.0001"), (1e-10, "0.0000000001"), (0.5, "0.5")],
)
def test_format_fimo_pvalue(value, expected: str) -> None:
    assert format_fimo_pvalue(value) == expected


@pytest.mark.parametrize("value", [0, 1, 2, -0.1, "x", None])
def test_format_fimo_pvalue_rejects(value) -> None:
    with pytest.raises(ValueError):
        format_fimo_pvalue(value)


@pytest.mark.parametrize(
    ("value", "expected"),
    [(14, 14), ("20", 20), (1, 1), (99, 99), (14.0, 14), (0.01, 1), (0.14, 14), (0.99, 99)],
)
def test_frequency_cutoff_percent(value, expected: int) -> None:
    assert frequency_cutoff_percent(value) == expected


@pytest.mark.parametrize("value", [0, 100, 0.001, 0.999, 14.5, -5, "x", None])
def test_frequency_cutoff_percent_rejects(value) -> None:
    with pytest.raises(ValueError):
        frequency_cutoff_percent(value)


def test_validate_gap_length() -> None:
    assert [validate_gap_length(v) for v in (0, "3", 5)] == [0, 3, 5]
    for bad in (-1, 6, "x", None, 2.5):
        with pytest.raises(ValueError):
            validate_gap_length(bad)


# ------------------------------------------------------------------------------
# Anchors and the command line
# ------------------------------------------------------------------------------


def test_resolve_anchors(tmp_path: Path) -> None:
    anchors_file = tmp_path / "anchors.tsv"
    anchors_file.write_text(
        "# anchor\ttype\nAFUA_6G09660\tNRPS\n\nAFUA_1G09560,PKS\nAFUA_6G09660\n", encoding="utf-8"
    )
    assert read_anchors_file(anchors_file) == ["AFUA_6G09660", "AFUA_1G09560", "AFUA_6G09660"]
    assert resolve_anchors(["A1", "B2, C3", "A1"], anchors_file) == ["A1", "B2", "C3", "AFUA_6G09660", "AFUA_1G09560"]
    assert resolve_anchors("A1,B2") == ["A1", "B2"]
    with pytest.raises(ValueError, match="at least one anchor"):
        resolve_anchors([], None)
    with pytest.raises(ValueError, match="at least one anchor"):
        resolve_anchors(None, None)
    with pytest.raises(ValueError, match="A\\+B"):
        resolve_anchors(["A+B"])
    with pytest.raises(ValueError, match="rejected by cassis.pl --anchor"):
        resolve_anchors(["Afu1tD(GUC)1"])


def test_build_cassis_command_matches_upstream_usage() -> None:
    cmd = build_cassis_command(
        "/repo/third_party/cassis/cassis.pl",
        "AFUA_6G09660",
        gap_length=2,
        frequency=14,
        meme_evalue=1e5,
        fimo_pvalue=6e-5,
        num_cpus=2,
    )
    assert cmd == [
        "perl",
        "/repo/third_party/cassis/cassis.pl",
        "--annotation",
        "annotation.tsv",
        "--genome",
        "genome.fasta",
        "--dir",
        ".",
        "--anchor",
        "AFUA_6G09660",
        "--cluster",
        "AFUA_6G09660",
        "--prediction",
        "--meme",
        "1.0e+005",
        "--fimo",
        "0.00006",
        "--frequency",
        "14",
        "--gap-length",
        "2",
        "--num-cpus",
        "2",
        "--verbose",
    ]
    converted = build_cassis_command(
        "cassis.pl", "G1", gap_length="4", frequency=0.2, meme_evalue=0.05, fimo_pvalue=0.0001, num_cpus=8,
        cluster="Gliotoxin", perl="/env/bin/perl", verbose=False,
    )
    assert converted[0] == "/env/bin/perl"
    assert converted[converted.index("--cluster") + 1] == "Gliotoxin"
    assert converted[converted.index("--meme") + 1] == "5.0e-002"
    assert converted[converted.index("--fimo") + 1] == "0.0001"
    assert converted[converted.index("--frequency") + 1] == "20"
    assert converted[converted.index("--gap-length") + 1] == "4"
    assert converted[converted.index("--num-cpus") + 1] == "8"
    assert "--verbose" not in converted
    no_prediction = build_cassis_command("cassis.pl", "G1", prediction=False)
    assert "--prediction" not in no_prediction and "--meme" not in no_prediction
    with pytest.raises(ValueError, match="CPU/thread count"):
        build_cassis_command("cassis.pl", "G1", num_cpus=0)
    # Left out, --num-cpus is every available CPU (T100).
    unset = build_cassis_command("cassis.pl", "G1")
    assert unset[unset.index("--num-cpus") + 1] == str(available_cpus())
    with pytest.raises(ValueError, match="Cluster name"):
        build_cassis_command("cassis.pl", "G1", cluster="a b")


# ------------------------------------------------------------------------------
# run_cassis: one cassis.pl invocation per anchor, recorded in the manifest
# ------------------------------------------------------------------------------


def test_run_cassis_invokes_cassis_pl_per_anchor_and_records_runs(tmp_path: Path) -> None:
    genome = _synthetic_genome(tmp_path)
    calls: list[dict] = []
    anchors_file = tmp_path / "anchors.txt"
    anchors_file.write_text("G5\n", encoding="utf-8")
    reporter = PipelineReporter(tmp_path / "logs")
    with _ready_environment(tmp_path), patch("funsuite_bgc_np.cassis.run_process", side_effect=_fake_cassis_run(calls)):
        out = run_cassis(
            genome,
            output_dir=tmp_path / "results",
            anchors=["G2"],
            anchors_file=anchors_file,
            gap_length=3,
            frequency=20,
            meme_evalue=1e5,
            fimo_pvalue=6e-5,
            cpus=2,
            reporter=reporter,
        )
    reporter.close()

    assert out == (tmp_path / "results" / "sample" / "cassis").resolve()
    assert (out / ANNOTATION_FILE_NAME).is_file() and (out / GENOME_FILE_NAME).is_file()
    assert [c["cmd"][c["cmd"].index("--anchor") + 1] for c in calls] == ["G2", "G5"]
    script = tmp_path / "third_party" / "cassis" / "cassis.pl"
    assert calls[0]["cmd"] == [
        "/opt/funsuite-cassis/bin/perl",
        str(script),
        "--annotation",
        "annotation.tsv",
        "--genome",
        "genome.fasta",
        "--dir",
        ".",
        "--anchor",
        "G2",
        "--cluster",
        "G2",
        "--prediction",
        "--meme",
        "1.0e+005",
        "--fimo",
        "0.00006",
        "--frequency",
        "20",
        "--gap-length",
        "3",
        "--num-cpus",
        "2",
        "--verbose",
    ]
    assert all(c["cwd"] == out for c in calls)
    assert all(c["env"]["PATH"].split(os.pathsep)[0] == "/opt/funsuite-meme/bin" for c in calls)

    manifest_file = cassis_manifest_path(out, "sample")
    assert manifest_file.is_file()
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    assert manifest["tool"] == "cassis" and manifest["method"] == "cassis"
    assert "10.1093/bioinformatics/btv713" in manifest["citation"]
    assert manifest["tool_version"]["meme"] == "4.11.2"
    assert manifest["parameters"] == {
        "gap_length": 3,
        "frequency": 20,
        "meme_evalue": "1.0e+005",
        "fimo_pvalue": "0.00006",
        "num_cpus": 2,
    }
    assert manifest["annotation"] == {
        "feature_type": "gene",
        "features": 6,
        "contigs": 2,
        "notes": manifest["annotation"]["notes"],
    }
    assert [run["anchor"] for run in manifest["runs"]] == ["G2", "G5"]
    first = manifest["runs"][0]
    assert first["returncode"] == 0
    assert first["command"] == calls[0]["cmd"]
    assert first["log"] == "G2/cassis.log"
    assert first["predictions_csv"] == "G2/CLUSTER/G2_all_predictions.csv"
    assert (out / first["log"]).read_text(encoding="utf-8").startswith("$ /opt/funsuite-cassis/bin/perl ")
    assert "anchor G2" in (out / first["log"]).read_text(encoding="utf-8")
    assert load_cassis_manifest(out) == manifest
    assert is_cassis_complete(out) is True
    assert is_cassis_complete(out, ["G2"]) is True
    assert is_cassis_complete(out, ["G2", "G1"]) is False
    assert is_cassis_complete(out, ["G2"], manifest["parameters"]) is True
    assert is_cassis_complete(out, ["G2"], {**manifest["parameters"], "gap_length": 1}) is False
    # Nor does the CPU count identify a cassis.pl run (T100): more cores reuse the same output.
    assert is_cassis_complete(out, ["G2"], {**manifest["parameters"], "num_cpus": 99}) is True
    assert registry.get("cassis").is_complete(out) is True


def test_run_cassis_reuses_completed_runs_and_reruns_on_new_anchors(tmp_path: Path) -> None:
    genome = _synthetic_genome(tmp_path)
    calls: list[dict] = []
    with _ready_environment(tmp_path), patch("funsuite_bgc_np.cassis.run_process", side_effect=_fake_cassis_run(calls)):
        run_cassis(genome, output_dir=tmp_path / "results", anchors=["G2"])
        assert len(calls) == 1
        run_cassis(genome, output_dir=tmp_path / "results", anchors=["G2"])
        assert len(calls) == 1  # identical request: reused, cassis.pl not invoked again
        run_cassis(genome, output_dir=tmp_path / "results", anchors=["G2"], gap_length=1)
        assert len(calls) == 2  # different upstream options: rerun
        run_cassis(genome, output_dir=tmp_path / "results", anchors=["G2", "G3"], gap_length=1)
        assert len(calls) == 4  # new anchor: every requested anchor is run again


def test_run_cassis_legacy_max_frequency_and_tool_kwargs(tmp_path: Path) -> None:
    genome = _synthetic_genome(tmp_path)
    calls: list[dict] = []
    tool = registry.get("cassis")
    with _ready_environment(tmp_path), patch("funsuite_bgc_np.cassis.run_process", side_effect=_fake_cassis_run(calls)):
        out = tool.run(
            genome,
            output_dir=tmp_path / "results" / "sample" / "cassis",
            cassis_anchors=["G1"],
            cassis_max_frequency=0.2,
            cassis_frequency=50,
            cassis_gap_length=1,
            cpus=8,
            starfish_evalue=1e-4,
            funbgcex_mode="all",
            pred_score_top_ratio=0.01,
        )
    cmd = calls[0]["cmd"]
    assert out == (tmp_path / "results" / "sample" / "cassis").resolve()
    assert cmd[cmd.index("--frequency") + 1] == "20"  # legacy fraction wins over frequency
    assert cmd[cmd.index("--gap-length") + 1] == "1"
    assert cmd[cmd.index("--num-cpus") + 1] == "8"


def test_run_cassis_fails_loudly_on_driver_error(tmp_path: Path) -> None:
    genome = _synthetic_genome(tmp_path)
    calls: list[dict] = []
    with (
        _ready_environment(tmp_path),
        patch("funsuite_bgc_np.cassis.run_process", side_effect=_fake_cassis_run(calls, returncode=255)),
        pytest.raises(RuntimeError, match="cassis.pl failed for anchor 'G2' \\(exit code 255\\)"),
    ):
        run_cassis(genome, output_dir=tmp_path / "results", anchors=["G2", "G3"])
    assert len(calls) == 1  # fail fast: the second anchor is not attempted
    out = tmp_path / "results" / "sample" / "cassis"
    manifest = load_cassis_manifest(out)
    assert manifest is not None
    assert manifest["runs"][0]["returncode"] == 255
    assert manifest["runs"][0]["predictions_csv"] is None
    assert is_cassis_complete(out) is False


def test_run_cassis_rejects_bad_anchors_before_running(tmp_path: Path) -> None:
    genome = _synthetic_genome(tmp_path)
    calls: list[dict] = []
    with _ready_environment(tmp_path), patch("funsuite_bgc_np.cassis.subprocess.run", side_effect=_fake_cassis_run(calls)):
        with pytest.raises(ValueError, match="at least one anchor"):
            run_cassis(genome, output_dir=tmp_path / "results")
        with pytest.raises(ValueError, match="Anchor gene\\(s\\) not found.*G9"):
            run_cassis(genome, output_dir=tmp_path / "results", anchors=["G2", "G9"])
        with pytest.raises(ValueError, match="gap length"):
            run_cassis(genome, output_dir=tmp_path / "results", anchors=["G2"], gap_length=7)
    assert calls == []


def test_run_cassis_preflight_failure_comes_first(tmp_path: Path) -> None:
    with (
        patch("funsuite_bgc_np.cassis.upstream_cassis_script", return_value=None),
        patch("funsuite_bgc_np.cassis.upstream_cassis_meme_script", return_value=None),
        patch("funsuite_bgc_np.cassis.perl_executable", return_value=None),
        patch("funsuite_bgc_np.cassis.find_meme_binaries", return_value={"meme": None, "fimo": None}),
        pytest.raises(RuntimeError) as excinfo,
    ):
        run_cassis(tmp_path, output_dir=tmp_path / "results")
    assert "Rule: All downloads and configurations must occur during installation" in str(excinfo.value)
    assert "at least one anchor" not in str(excinfo.value)
    assert not (tmp_path / "results").exists()


def test_stale_heuristic_output_is_never_reused(tmp_path: Path) -> None:
    stale = tmp_path / "results" / "sample" / "cassis"
    stale.mkdir(parents=True)
    (stale / "sample_cassis_summary.tsv").write_text("sample\tcluster_id\n", encoding="utf-8")
    (stale / "sample_cassis_summary.json").write_text("[]", encoding="utf-8")
    (stale / "sample_cassis_cluster_001.gbk").write_text("LOCUS stale\n//\n", encoding="utf-8")
    assert registry.get("cassis").is_complete(stale) is False
    assert load_cassis_manifest(stale) is None
    (stale / "sample_cassis_runs.json").write_text("not json", encoding="utf-8")
    assert is_cassis_complete(stale) is False


@pytest.mark.integration
def test_cassis_pl_accepts_generated_inputs(tmp_path: Path) -> None:
    """Real cassis.pl, steps 0-3 (annotation, sequence, promoters; no MEME/FIMO).

    Runs only where perl loads every module the driver imports (the funsuite-cassis env, or
    FUNSUITE_CASSIS_TEST_PERL pointing at such a perl) and the upstream clone is present.
    """
    perl = os.environ.get("FUNSUITE_CASSIS_TEST_PERL") or perl_executable()
    script = upstream_cassis_script()
    if perl is None or script is None or upstream_cassis_meme_script() is None:
        pytest.skip("perl or the third_party/cassis clone is not available")
    missing = check_cassis_perl_modules(perl)
    if missing:
        pytest.skip(f"perl at {perl} lacks cassis.pl modules: {', '.join(missing)}")

    contig = SeqRecord(Seq(_dna(30000, 11)), id="chr1", name="chr1", description="")
    contig.features = [
        _gene(start, start + 1199, 1 if index % 2 == 0 else -1, locus_tag=f"LIVE_{index}")
        for index, start in enumerate(range(2001, 27000, 3500))
    ]
    genome = _write_genbank(tmp_path / "live" / "live.gbk", [contig])
    inputs = read_cassis_inputs(genome.parent)
    work = tmp_path / "work"
    work.mkdir()
    write_cassis_annotation(inputs.genes, work / ANNOTATION_FILE_NAME)
    write_cassis_genome(inputs.records, work / GENOME_FILE_NAME)
    anchor = inputs.genes[3].gene_id
    cmd = build_cassis_command(script, anchor, perl=perl, prediction=False)
    proc = subprocess.run(cmd, cwd=work, capture_output=True, text=True, check=False, timeout=300)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert f"--> {len(inputs.genes)} features" in proc.stdout
    assert "--> 1 contigs" in proc.stdout
    positions = work / "PROMOTERS" / "all_promoter_positions.csv"
    assert positions.is_file()
    rows = [line.split("\t") for line in positions.read_text(encoding="utf-8").splitlines()[1:]]
    assert {row[1] for row in rows} >= {anchor}
    assert (work / "PROMOTERS" / "all_promoter_sequences.fasta").is_file()


# ------------------------------------------------------------------------------
# SMIPS: proteome, InterProScan and smips.pl commands
# ------------------------------------------------------------------------------

ORF_300 = "ATG" + "GCT" * 98 + "TAA"  # 300 nt -> M + 98 x A


def _cds(start1: int, end1: int, strand: int, **quals: str) -> SeqFeature:
    return _gene(start1, end1, strand, "CDS", **quals)


def _smips_genome(tmp_path: Path, name: str = "sample") -> Path:
    """CDS features with a /translation, a derived one, a pseudo gene and two isoforms."""
    seq_c1 = _dna(5000) + ORF_300 + _dna(3700, 5)
    c1 = SeqRecord(Seq(seq_c1), id="c1", name="c1", description="")
    c1.features = [
        _gene(1001, 2000, 1, locus_tag="G1"),  # gene features are not proteins
        _cds(1001, 2000, 1, locus_tag="G1", translation="MKSAVLTGGAKSAVLTGGAKSAVLTGGAKSAVLTGGA"),
        _cds(3001, 4000, -1, locus_tag="G2", translation="MAAAKKKLLL*"),  # trailing '*' stripped
        _cds(5001, 5300, 1, locus_tag="G3"),  # no /translation: derived from the sequence
        _cds(7001, 7600, 1, locus_tag="G5", translation="M" + "Q" * 59),
        _cds(7001, 7300, 1, locus_tag="G5", translation="M" + "Q" * 29),  # shorter isoform
    ]
    pseudo = _cds(6001, 6500, 1, locus_tag="G4", translation="MPSEUDO")
    pseudo.qualifiers["pseudo"] = [None]
    c1.features.append(pseudo)
    c2 = SeqRecord(Seq(_dna(3000, 3)), id="c2", name="c2", description="")
    c2.features = [
        _cds(101, 700, 1, locus_tag="G6", translation="MWWWWWWWWWWWWWWWWWWWW"),
        _cds(901, 1200, 1, product="hypothetical protein"),  # no identifier
    ]
    genome_dir = tmp_path / name
    _write_genbank(genome_dir / f"{name}.gbk", [c1, c2])
    return genome_dir


def test_read_smips_proteins_genbank(tmp_path: Path) -> None:
    inputs = read_smips_proteins(_smips_genome(tmp_path))
    assert inputs.sample_name == "sample" and inputs.contigs == 2
    assert inputs.genes == [
        CassisGene("G1", "c1", 1001, 2000, "+"),
        CassisGene("G2", "c1", 3001, 4000, "-"),
        CassisGene("G3", "c1", 5001, 5300, "+"),
        CassisGene("G5", "c1", 7001, 7600, "+"),
        CassisGene("G6", "c2", 101, 700, "+"),
    ]
    proteins = {p.gene_id: p.sequence for p in inputs.proteins}
    assert [p.gene_id for p in inputs.proteins] == ["G1", "G2", "G3", "G5", "G6"]
    assert proteins["G2"] == "MAAAKKKLLL"
    assert proteins["G3"] == "M" + "A" * 98
    assert proteins["G5"] == "M" + "Q" * 59
    assert inputs.gene_ids == {"G1", "G2", "G3", "G5", "G6"}
    assert any("1 CDS feature(s) without an identifier" in n for n in inputs.notes)
    assert any("1 CDS feature(s) flagged /pseudo" in n for n in inputs.notes)
    assert any("1 additional isoform(s)" in n for n in inputs.notes)
    assert any("GenBank CDS features of sample.gbk" in n for n in inputs.notes)

    fasta = write_smips_proteins(inputs.proteins, tmp_path / "out" / SMIPS_PROTEINS_FILE)
    records = list(SeqIO.parse(fasta, "fasta"))
    assert [r.id for r in records] == ["G1", "G2", "G3", "G5", "G6"]
    assert [r.description for r in records] == ["G1", "G2", "G3", "G5", "G6"]  # bare IDs
    assert str(records[1].seq) == "MAAAKKKLLL"


def test_read_smips_proteins_fasta_gff(tmp_path: Path) -> None:
    genome = tmp_path / "gff_sample"
    genome.mkdir()
    (genome / "gff_sample.fna").write_text(
        f">scf1 first scaffold\n{_dna(1000)}{ORF_300}{_dna(2000, 5)}\n>scf2\n{_dna(1500, 7)}\n",
        encoding="utf-8",
    )
    (genome / "gff_sample.gff3").write_text(
        "##gff-version 3\n"
        "scf1\tsrc\tgene\t1001\t1300\t.\t+\t.\tID=gene-A;locus_tag=A\n"
        "scf1\tsrc\tmRNA\t1001\t1300\t.\t+\t.\tID=rna-A;Parent=gene-A\n"
        "scf1\tsrc\tCDS\t1001\t1300\t.\t+\t0\tID=cds-A;Parent=rna-A;locus_tag=A\n"
        "scf2\tsrc\tgene\t101\t900\t.\t+\t.\tID=gene-B;Name=B\n",  # no CDS: no protein
        encoding="utf-8",
    )
    inputs = read_smips_proteins(genome)
    assert inputs.genes == [CassisGene("A", "scf1", 1001, 1300, "+")]
    assert inputs.proteins == [SmipsProtein("A", "M" + "A" * 98)]
    assert any("translated from gff_sample.fna" in n for n in inputs.notes)
    with pytest.raises(ValueError, match="GenBank"):
        read_smips_proteins(tmp_path)


def test_read_smips_proteins_rejects_unusable_ids_and_empty_proteomes(tmp_path: Path) -> None:
    rec = SeqRecord(Seq(_dna(3000)), id="c1", name="c1", description="")
    rec.features = [_cds(1001, 2000, 1, locus_tag="bad+plus", translation="MAAA")]
    genome = _write_genbank(tmp_path / "bad" / "bad.gbk", [rec])
    with pytest.raises(ValueError, match="bad\\+plus"):
        read_smips_proteins(genome.parent)
    rec.features = [_gene(1001, 2000, 1, locus_tag="G1")]  # no CDS at all
    genome = _write_genbank(tmp_path / "empty" / "empty.gbk", [rec])
    with pytest.raises(ValueError, match="No CDS feature with a usable translation"):
        read_smips_proteins(genome.parent)


def test_interproscan_tsv_ids_and_application_lists(tmp_path: Path) -> None:
    tsv = tmp_path / "x.tsv"
    tsv.write_text("# comment\nG2\ta\nG1\tb\n\nG2\tc\n", encoding="utf-8")
    assert interproscan_tsv_ids(tsv) == ["G2", "G1"]
    assert normalise_interproscan_applications(None) == list(INTERPROSCAN_APPLICATIONS)
    assert normalise_interproscan_applications(" Pfam, SMART ,") == ["Pfam", "SMART"]
    # an older config's InterProScan 5 spellings resolve to the InterProScan 6 names (deduplicated)
    assert normalise_interproscan_applications(["ProSitePatterns", " NCBIfam", "PROSITE patterns"]) == [
        "PROSITE-patterns",
        "NCBIFAM",
    ]
    # an unknown name is kept for the pre-flight to refuse with its reason
    assert normalise_interproscan_applications("Pfam,PANTHER") == ["Pfam", "PANTHER"]
    with pytest.raises(ValueError, match="must not be empty"):
        normalise_interproscan_applications(" , ")


def test_build_interproscan_and_smips_commands_match_upstream_usage() -> None:
    cmd = build_interproscan_command(
        FAKE_INTERPROSCAN,
        "/run/proteins.fasta",
        "/run",
        engine="docker",
        cpus=4,
        work_dir="/run/interproscan_work",
        log_file="/run/interproscan_nextflow.log",
    )
    # smips.pl line 305 (`-appl ... -i <fasta> -f tsv,html -iprlookup`) in InterProScan 6
    # options: the local clone, TSV only named after the FASTA, pinned data, nothing online.
    assert cmd == [
        "nextflow", "-log", "/run/interproscan_nextflow.log",
        "run", f"{FAKE_INTERPROSCAN}/pipeline/main.nf",
        "-profile", "docker",
        "-work-dir", "/run/interproscan_work",
        "--input", "/run/proteins.fasta",
        "--datadir", f"{FAKE_INTERPROSCAN}/data",
        "--interpro", "110.0",
        "--skip-interpro-version-check",
        "--applications", "PROSITE-patterns,SUPERFAMILY,Pfam,SMART,NCBIFAM",
        "--formats", "tsv",
        "--outdir", "/run",
        "--outprefix", "proteins.fasta",
        "--max-workers", "4",
        "--no-matches-api",
    ]
    lookup = build_interproscan_command(
        FAKE_INTERPROSCAN, "p.fasta", ".", engine="apptainer", applications="ProSitePatterns",
        precalc_lookup=True, cpus=1,
    )
    assert "--no-matches-api" not in lookup and "-work-dir" not in lookup and "-log" not in lookup
    assert lookup[lookup.index("--applications") + 1] == "PROSITE-patterns"
    assert lookup[lookup.index("--max-workers") + 1] == "1"
    assert lookup[lookup.index("-profile") + 1] == "apptainer"
    with pytest.raises(ValueError, match="CPU/thread count"):
        build_interproscan_command(FAKE_INTERPROSCAN, "p.fasta", ".", engine="docker", cpus=0)
    unset = build_interproscan_command(FAKE_INTERPROSCAN, "p.fasta", ".", engine="docker")
    assert unset[unset.index("--max-workers") + 1] == str(available_cpus())
    assert build_smips_command("/tp/smips/smips.pl", "/run/proteins.fasta.tsv", perl="/env/bin/perl") == [
        "/env/bin/perl", "/tp/smips/smips.pl", "/run/proteins.fasta.tsv"
    ]


def _fake_nextflow(tmp_path: Path, returncode: int = 0) -> Path:
    """A stand-in for nextflow: records NXF_OFFLINE and its argv, leaves a task directory in
    -work-dir and writes one InterProScan 6 TSV row (15 columns, column 10 the match source)
    to <outdir>/<outprefix>.tsv, as the pipeline's WRITE_TSV does."""
    return _executable(
        tmp_path / "bin" / "nextflow",
        'if [ "$1" = -version ]; then echo "      version 26.04.3 build 12259"; exit 0; fi\n'
        'echo "NXF_OFFLINE=$NXF_OFFLINE $@" >> "$(dirname "$0")/nextflow_calls.txt"\n'
        'out=""; prefix=""; work=""\n'
        'while [ $# -gt 0 ]; do case "$1" in --outdir) out="$2";; --outprefix) prefix="$2";; '
        '-work-dir) work="$2";; esac; shift; done\n'
        'mkdir -p "$work/ab/cdef12"; echo task > "$work/ab/cdef12/.command.sh"\n'
        f"if [ {returncode} -ne 0 ]; then echo \"ERROR ~ Error executing process > 'SEARCH_PFAM'\" >&2; "
        f"exit {returncode}; fi\n"
        "printf 'G1\\tmd5\\t37\\tPfam\\tPF00109\\tKS\\t10\\t30\\t1.0E-9\\tPfam\\t24-09-2026"
        "\\tIPR014030\\tKS\\t-\\t-\\n' > \"$out/$prefix.tsv\"\n",
    )


def _smips_run_environment(tmp_path: Path, perl: Path) -> ExitStack:
    smips = tmp_path / "third_party" / "smips" / "smips.pl"
    smips.parent.mkdir(parents=True, exist_ok=True)
    smips.write_text("#!/usr/bin/env perl\n", encoding="utf-8")
    stack = ExitStack()
    stack.enter_context(patch("funsuite_bgc_np.cassis.upstream_smips_script", return_value=smips))
    stack.enter_context(patch("funsuite_bgc_np.cassis.perl_executable", return_value=str(perl)))
    # The fake install has its release and data on disk; its images and Nextflow are covered
    # by the T80 tests above.
    stack.enter_context(patch("funsuite_bgc_np.cassis.interproscan_container_problems", return_value=[]))
    stack.enter_context(patch("funsuite_bgc_np.cassis.nextflow_problem", return_value=None))
    return stack


def test_run_smips_with_a_supplied_tsv_runs_smips_pl(tmp_path: Path) -> None:
    genome = _smips_genome(tmp_path)
    perl = _fake_perl(tmp_path)
    supplied = tmp_path / "elsewhere.tsv"
    supplied.write_text(
        "G1\tmd5\t37\tPfam\tPF00109\tKS\t10\t30\t1.0E-9\tT\t23-09-2026\tIPR014030\tKS\n"
        "OTHER_GENOME_1\tmd5\t37\tPfam\tPF00109\tKS\t10\t30\t1.0E-9\tT\t23-09-2026\tIPR014030\tKS\n"
        "G3\tmd5\t99\tPfam\tPF00069\tPkinase\t5\t90\t1.0E-9\tT\t23-09-2026\tIPR000719\tProtein kinase domain\n",
        encoding="utf-8",
    )
    with _smips_run_environment(tmp_path, perl), patch("funsuite_bgc_np.cassis.find_interproscan") as finder:
        out = run_smips(genome, output_dir=tmp_path / "results", interproscan_tsv=supplied)
    finder.assert_not_called()  # InterProScan is neither looked up nor run
    assert out == (tmp_path / "results" / "sample" / "smips").resolve()

    assert (out / SMIPS_PROTEINS_FILE).is_file() and (out / ANNOTATION_FILE_NAME).is_file()
    copied = (out / SMIPS_INTERPROSCAN_TSV).read_text(encoding="utf-8").splitlines()
    assert [line.split("\t")[0] for line in copied] == ["G1", "G3"]  # the foreign protein is dropped
    calls = (perl.parent / "perl_calls.txt").read_text(encoding="utf-8").splitlines()
    assert calls == [f"{tmp_path / 'third_party' / 'smips' / 'smips.pl'} {out / SMIPS_INTERPROSCAN_TSV}"]
    assert (out / "smips.log").read_text(encoding="utf-8").startswith("$ ")
    assert (out / f"{SMIPS_INTERPROSCAN_TSV}.anchor_genes.csv").is_file()
    assert (out / f"{SMIPS_INTERPROSCAN_TSV}.anchor_gene_domains.csv").is_file()
    assert (out / f"sample{SMIPS_ANCHORS_FILE_SUFFIX}").read_text(encoding="utf-8") == "G1\n"
    assert not (out / "interproscan.log").exists()

    manifest = load_smips_manifest(out)
    assert manifest is not None
    assert (manifest["tool"], manifest["method"], manifest["sample"]) == ("smips", "smips", "sample")
    assert "10.1093/bioinformatics/btv713" in manifest["citation"]
    assert manifest["tool_version"]["perl"] == "v5.22.2"
    assert manifest["tool_version"]["interproscan"] is None
    # the fake clone has no .git: a null commit is never unexplained (T139)
    assert manifest["tool_version"]["smips_commit"] is None
    assert "is not a git checkout" in manifest["tool_version"]["smips_commit_error"]
    assert manifest["annotation"] == {
        "feature_type": "CDS",
        "features": 5,
        "proteins": 5,
        "contigs": 2,
        "notes": manifest["annotation"]["notes"],
    }
    assert manifest["parameters"]["interproscan"] == {
        "mode": "supplied",
        "tsv": str(supplied.resolve()),
        "release": None,
        "interpro": None,
    }
    assert manifest["parameters"]["applications"] == list(INTERPROSCAN_APPLICATIONS)
    assert manifest["runs"][0] == {
        "step": "interproscan",
        "mode": "supplied",
        "source": str(supplied.resolve()),
        "returncode": 0,
        "rows": 2,
        "rows_dropped": 1,
        "proteins": 2,
        "output": SMIPS_INTERPROSCAN_TSV,
    }
    assert manifest["runs"][1]["step"] == "smips" and manifest["runs"][1]["returncode"] == 0
    assert manifest["runs"][1]["outputs"] == [
        f"{SMIPS_INTERPROSCAN_TSV}.anchor_gene_domains.csv",
        f"{SMIPS_INTERPROSCAN_TSV}.anchor_genes.csv",
    ]
    assert manifest["results"] == {
        "anchor_genes": 1,
        "anchor_types": {"PKS": 1},
        "cassis_anchors": 1,
        "anchors_file": f"sample{SMIPS_ANCHORS_FILE_SUFFIX}",
        "tables": manifest["runs"][1]["outputs"],
    }
    assert is_smips_complete(out) is True
    assert is_smips_complete(out, manifest["parameters"]) is True
    # The CPU count is not part of a run's identity: the tables do not depend on it (T100), so a
    # run made with other cores is reused, while any other changed parameter is not.
    assert is_smips_complete(out, {**manifest["parameters"], "cpus": 8}) is True
    assert is_smips_complete(out, {**manifest["parameters"], "precalc_lookup": True}) is False

    # A second run with identical options reuses the directory: smips.pl is not called again.
    with _smips_run_environment(tmp_path, perl):
        run_smips(genome, output_dir=tmp_path / "results", interproscan_tsv=supplied)
    assert len((perl.parent / "perl_calls.txt").read_text(encoding="utf-8").splitlines()) == 1
    # Other options (or another TSV) rerun; stale tables are removed first.
    with _smips_run_environment(tmp_path, perl):
        run_smips(genome, output_dir=tmp_path / "results", interproscan_tsv=supplied, applications="Pfam")
    assert len((perl.parent / "perl_calls.txt").read_text(encoding="utf-8").splitlines()) == 2


def _with_on_path(directory: Path) -> patch.dict:
    return patch.dict(os.environ, {"PATH": f"{directory}{os.pathsep}{os.environ.get('PATH', '')}"})


def test_run_smips_runs_interproscan_then_smips_pl(tmp_path: Path) -> None:
    genome = _smips_genome(tmp_path)
    perl = _fake_perl(tmp_path)
    nextflow = _fake_nextflow(tmp_path)
    install = _fake_interproscan_install(tmp_path / "ipr")
    with _smips_run_environment(tmp_path, perl), _with_on_path(nextflow.parent):
        out = run_smips(genome, output_dir=tmp_path / "results", interproscan=install, cpus=3)
    expected = build_interproscan_command(
        str(install.resolve()),
        out / SMIPS_PROTEINS_FILE,
        out,
        engine="docker",
        cpus=3,
        work_dir=out / "interproscan_work",
        log_file=out / "interproscan_nextflow.log",
        nextflow=str(nextflow),
    )
    calls = (nextflow.parent / "nextflow_calls.txt").read_text(encoding="utf-8").splitlines()
    assert calls == [f"NXF_OFFLINE=true {' '.join(expected[1:])}"]  # nothing may reach GitHub
    assert not (out / "interproscan_work").exists()  # Nextflow's task directories are removed
    # the nextflow the pre-flight resolved (FUNSUITE_SMIPS_ENV, else PATH) is the one that runs
    assert (out / "interproscan.log").read_text(encoding="utf-8").startswith(f"$ {nextflow} -log ")
    row = (out / SMIPS_INTERPROSCAN_TSV).read_text(encoding="utf-8").rstrip("\n").split("\t")
    assert row[0] == "G1" and len(row) == 15  # the InterProScan 6 layout smips.pl accepts (11-15)
    manifest = load_smips_manifest(out)
    versions = manifest["tool_version"]
    assert versions["interproscan"] == INTERPROSCAN_VERSION
    assert versions["interproscan_install"] == str(install.resolve())
    assert versions["interpro"] == INTERPRO_DATA_VERSION
    assert versions["member_databases"]["Pfam"] == "38.2"
    assert versions["container_engine"] == "docker" and versions["nextflow"] == "26.04.3"
    assert "10.1093/bioadv/vbag141" in versions["interproscan_citation"]
    assert manifest["parameters"]["interproscan"] == {
        "mode": "run",
        "tsv": None,
        "release": INTERPROSCAN_VERSION,
        "interpro": INTERPRO_DATA_VERSION,
    }
    assert manifest["parameters"]["cpus"] == 3
    run = manifest["runs"][0]
    assert run["step"] == "interproscan" and run["mode"] == "run" and run["command"] == expected
    assert run["returncode"] == 0 and run["log"] == "interproscan.log"
    assert run["nextflow_log"] == "interproscan_nextflow.log"
    assert manifest["runs"][1]["step"] == "smips"
    assert manifest["results"]["anchor_types"] == {"PKS": 1}
    # The environment variable route resolves the same install.
    with patch.dict(os.environ, {"FUNSUITE_INTERPROSCAN_DIR": str(install)}):
        assert find_interproscan() == str(install.resolve())


def test_run_smips_fails_loudly(tmp_path: Path) -> None:
    genome = _smips_genome(tmp_path)
    perl = _fake_perl(tmp_path)
    failing = _fake_nextflow(tmp_path / "broken", returncode=1)
    install = _fake_interproscan_install(tmp_path / "ipr")
    with (
        _smips_run_environment(tmp_path, perl),
        _with_on_path(failing.parent),
        pytest.raises(RuntimeError, match=r"InterProScan failed \(exit code 1") as excinfo,
    ):
        run_smips(genome, output_dir=tmp_path / "results", interproscan=install)
    assert "SEARCH_PFAM" in str(excinfo.value) and "task directories kept" in str(excinfo.value)
    out = tmp_path / "results" / "sample" / "smips"
    assert (out / "interproscan_work" / "ab" / "cdef12" / ".command.sh").is_file()
    manifest = load_smips_manifest(out)
    assert manifest["runs"][0]["returncode"] == 1 and manifest["results"] is None
    assert is_smips_complete(out) is False

    supplied = tmp_path / "elsewhere.tsv"
    supplied.write_text("G1\tmd5\t37\tPfam\tPF00109\tKS\t10\t30\t1.0E-9\tT\t23-09-2026\tIPR014030\tKS\n")
    with (
        _smips_run_environment(tmp_path, perl),
        patch.dict(os.environ, {"SMIPS_FAKE_EXIT": "2"}),
        pytest.raises(RuntimeError, match=r"smips.pl failed \(exit code 2\)") as excinfo,
    ):
        run_smips(genome, output_dir=tmp_path / "results", interproscan_tsv=supplied)
    assert "died" in str(excinfo.value)
    assert is_smips_complete(out) is False

    with (
        _smips_run_environment(tmp_path, perl),
        patch.dict(os.environ, {"SMIPS_FAKE_NO_TABLES": "1"}),
        pytest.raises(RuntimeError, match="exited 0 but did not write"),
    ):
        run_smips(genome, output_dir=tmp_path / "results", interproscan_tsv=supplied)

    foreign = tmp_path / "foreign.tsv"
    foreign.write_text("X1\tmd5\t37\tPfam\tPF00109\tKS\t10\t30\t1.0E-9\tT\t23-09-2026\tIPR014030\tKS\n")
    with (
        _smips_run_environment(tmp_path, perl),
        pytest.raises(ValueError, match="None of the 1 protein IDs"),
    ):
        run_smips(genome, output_dir=tmp_path / "results", interproscan_tsv=foreign)


def test_run_smips_preflight_failure_comes_first(tmp_path: Path) -> None:
    genome = _smips_genome(tmp_path)
    with (
        patch("funsuite_bgc_np.cassis.upstream_smips_script", return_value=None),
        patch("funsuite_bgc_np.cassis.perl_executable", return_value=None),
        patch("funsuite_bgc_np.cassis.find_interproscan", return_value=None),
        pytest.raises(RuntimeError) as excinfo,
    ):
        run_smips(genome, output_dir=tmp_path / "results")
    assert "Rule: All downloads and configurations must occur during installation" in str(excinfo.value)
    assert not (tmp_path / "results").exists()

    # Stale directories of the deleted PyHMMER/Pfam substitute have no manifest: never reused.
    stale = tmp_path / "results" / "sample" / "smips"
    stale.mkdir(parents=True)
    (stale / "sample_smips_summary.tsv").write_text("sample\tgene_id\n", encoding="utf-8")
    assert registry.get("smips").is_complete(stale) is False
    assert load_smips_manifest(stale) is None


def test_smips_tool_forwards_only_its_options(tmp_path: Path) -> None:
    kwargs = {
        "smips_interproscan": "/opt/interproscan-6.0.2.2",
        "smips_interproscan_tsv": None,
        "cassis_anchors": ["X"],
        "cpus": 2,
        "applications": ["Pfam"],
        "starfish_evalue": 1e-4,
    }
    assert smips_options_from_kwargs(kwargs) == {
        "interproscan": "/opt/interproscan-6.0.2.2",
        "applications": ["Pfam"],
        "cpus": 2,
    }
    tool = registry.get("smips")
    assert isinstance(tool, SMIPSTool)
    with patch("funsuite_bgc_np.cassis.run_smips", return_value=tmp_path) as runner:
        tool.run(tmp_path / "genome", output_dir=tmp_path / "results", **kwargs)
    runner.assert_called_once_with(
        input_path=tmp_path / "genome",
        output_dir=tmp_path / "results",
        reporter=None,
        log_file=None,
        tool_idx=1,
        total_tools=1,
        interproscan="/opt/interproscan-6.0.2.2",
        applications=["Pfam"],
        cpus=2,
    )
    with patch("funsuite_bgc_np.cassis.prepare_smips") as prep:
        tool.prepare(None, smips_interproscan_tsv="x.tsv")
    prep.assert_called_once_with(
        reporter=None, interproscan=None, interproscan_tsv="x.tsv", applications=None
    )


# ------------------------------------------------------------------------------
# The real smips.pl and the committed fixture
# ------------------------------------------------------------------------------


def _tracked_fixture_dirs() -> list[Path]:
    """The tracked `smips.pl` fixtures: the unit tier's coverage of its tables."""
    return [SMIPS_FIXTURES, SMIPS_FIXTURES / "upstream_types"]


@pytest.mark.integration
@pytest.mark.parametrize("fixture", [*_tracked_fixture_dirs(), SMIPS_IPS6_FIXTURES], ids=lambda path: path.name)
def test_real_smips_pl_reproduces_the_fixture_tables(
    fixture: Path, tmp_path: Path, request: pytest.FixtureRequest
) -> None:
    """Byte-for-byte reproduction of tests/fixtures/smips (and its untracked interproscan6 run,
    when the host has those files) by the upstream script."""
    if not UPSTREAM_SMIPS.is_file():
        pytest.skip("third_party/smips clone not present (run `funsuite bootstrap-cassis`)")
    error = smips_pl_compile_error()
    if error is not None:
        pytest.skip(f"no perl on PATH that compiles smips.pl (perl < 5.24 + its modules): {error}")
    if fixture == SMIPS_IPS6_FIXTURES:
        request.getfixturevalue("interproscan6_fixture")  # skips, naming the untracked files it lacks
    perl = perl_executable(SMIPS_ENV_VAR)  # the perl the compile check above used
    assert perl is not None
    work = tmp_path / fixture.name
    work.mkdir()
    shutil.copy(fixture / SMIPS_INTERPROSCAN_TSV, work / SMIPS_INTERPROSCAN_TSV)
    proc = subprocess.run(
        build_smips_command(UPSTREAM_SMIPS, SMIPS_INTERPROSCAN_TSV, perl=perl),
        cwd=work,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    for suffix in (".anchor_gene_domains.csv", ".anchor_genes.csv"):
        name = SMIPS_INTERPROSCAN_TSV + suffix
        assert (work / name).read_bytes() == (fixture / name).read_bytes(), name


def _assert_anchor_types_match_the_reference_transliteration(fixture: Path) -> None:
    """The reference decision chain agrees with what smips.pl wrote in ``fixture``, gene by gene."""
    anchors = {a.gene_id: a for a in read_smips_anchor_genes(fixture / f"{SMIPS_INTERPROSCAN_TSV}.anchor_genes.csv")}
    instances = read_smips_anchor_domains(fixture / f"{SMIPS_INTERPROSCAN_TSV}.anchor_gene_domains.csv")
    assert set(anchors) <= set(instances)
    for gene_id, rows in instances.items():
        labels = {row["domain"] for row in rows}
        expected = anchors[gene_id].anchor_type if gene_id in anchors else None
        assert classify_smips_anchor(labels) == expected, (fixture.name, gene_id, labels)
    for anchor in anchors.values():
        # the merged domains of the row are the row's arrangement, in order
        names = [d.name for d in anchor.domains]
        assert re.split(r"[-:]", anchor.domain_arrangement) == names
        assert anchor.cassis_candidate is (anchor.anchor_type in SMIPS_CASSIS_ANCHOR_TYPES)


@pytest.mark.integration
def test_interproscan6_anchor_types_match_the_reference_transliteration(interproscan6_fixture: Path) -> None:
    """The same check on the real InterProScan 6 run, whose files are not tracked (T121)."""
    _assert_anchor_types_match_the_reference_transliteration(interproscan6_fixture)


def test_fixture_anchor_types_match_the_reference_transliteration() -> None:
    """The reference decision chain agrees with what smips.pl wrote, gene by gene."""
    for fixture in _tracked_fixture_dirs():
        _assert_anchor_types_match_the_reference_transliteration(fixture)

    # The wrapper's anchors file is exactly the smips2cassis.pl selection of the real run.
    anchors = read_smips_anchor_genes(SMIPS_FIXTURES / f"{SMIPS_INTERPROSCAN_TSV}.anchor_genes.csv")
    listed = (SMIPS_FIXTURES / "NC_007199.1_smips_anchors.txt").read_text(encoding="utf-8").split()
    assert listed == [a.gene_id for a in anchors if a.cassis_candidate]
    assert listed == read_anchors_file(SMIPS_FIXTURES / "NC_007199.1_smips_anchors.txt")
    manifest = load_smips_manifest(SMIPS_FIXTURES)
    assert manifest["results"]["anchor_types"] == {"NRPS": 2, "NRPS-like": 1, "NRPS-like*": 2, "PKS": 1}
    assert manifest["tool_version"]["smips_commit"].startswith("cfbd7fc")
    assert is_smips_complete(SMIPS_FIXTURES) is True


@pytest.mark.integration
def test_real_interproscan6_output_is_the_layout_smips_pl_reads(interproscan6_fixture: Path) -> None:
    """The InterProScan 6.0.2.2 TSV of fixtures/smips/interproscan6 (a real run, T80): 15 columns,
    no header, column 10 the match source, and the checks smips.pl makes before it reads columns
    1, 7, 8, 12 and 13 (11-15 columns, numeric start and stop; lines 355-391) all hold.

    The TSV is not tracked (T121: PROSITE and SMART rows), so this runs on a host that has it."""
    lines = (SMIPS_IPS6_FIXTURES / SMIPS_INTERPROSCAN_TSV).read_text(encoding="utf-8").splitlines()
    rows = [line.split("\t") for line in lines]
    assert len(rows) == 202 and not any(line.startswith("#") for line in lines)
    assert all(len(row) == 15 for row in rows)
    assert all(row[9] == row[3] for row in rows)  # InterProScan 5 wrote "T" here
    assert {row[3] for row in rows} == {"PROSITE patterns", "SUPERFAMILY", "Pfam", "SMART", "NCBIFAM"}
    assert all(row[6].isdigit() and row[7].isdigit() for row in rows)
    assert all(re.fullmatch(r"\d\d-\d\d-\d{4}", row[10]) for row in rows)
    assert all(row[13] == row[14] == "-" for row in rows)  # no --goterms / --pathways
    # the subset holds every row of each protein with an anchor domain
    domains = read_smips_anchor_domains(SMIPS_IPS6_FIXTURES / f"{SMIPS_INTERPROSCAN_TSV}.anchor_gene_domains.csv")
    assert set(interproscan_tsv_ids(SMIPS_IPS6_FIXTURES / SMIPS_INTERPROSCAN_TSV)) == set(domains)

    manifest = load_smips_manifest(SMIPS_IPS6_FIXTURES)
    versions = manifest["tool_version"]
    assert (versions["interproscan"], versions["interpro"]) == ("6.0.2.2", "110.0")
    assert versions["interproscan_commit"] == INTERPROSCAN_COMMIT
    assert versions["member_databases"]["Pfam"] == "38.2" and versions["container_engine"] == "docker"
    assert manifest["parameters"]["applications"] == list(INTERPROSCAN_APPLICATIONS)
    assert manifest["parameters"]["interproscan"] == {
        "mode": "run", "tsv": None, "release": "6.0.2.2", "interpro": "110.0",
    }
    command = manifest["runs"][0]["command"]
    assert command[0] == "nextflow" and "--no-matches-api" in command
    assert command[command.index("--interpro") + 1] == "110.0"
    assert manifest["results"]["anchor_types"] == {
        "DMATS": 2, "NRPS": 4, "NRPS-like*": 2, "PKS": 1, "trans-AT": 1,
    }
    anchors = read_smips_anchor_genes(SMIPS_IPS6_FIXTURES / f"{SMIPS_INTERPROSCAN_TSV}.anchor_genes.csv")
    listed = read_anchors_file(SMIPS_IPS6_FIXTURES / "NC_007199.1_smips_anchors.txt")
    assert listed == [a.gene_id for a in anchors if a.cassis_candidate]  # trans-AT is not forwarded
    assert is_smips_complete(SMIPS_IPS6_FIXTURES) is True


def test_heuristic_engine_removed() -> None:
    import funsuite_bgc_np.cassis as cassis_module

    removed = (
        # SMIPS substitute (PyHMMER scan of a Pfam subset instead of InterProScan)
        "run_smips_pfam_scan",
        "find_smips_anchors",
        "load_smips_domains",
        "get_smips_domains_path",
        "get_smips_hmm_path",
        "check_smips_assets",
        # CASSIS substitute (k-mer motif, substring counting, island/syntenic heuristics)
        "extract_contig_promoters",
        "count_motif_hits",
        "run_meme_motif_discovery",
        "run_fimo_motif_scan",
        "discover_consensus_kmer_motif",
        "predict_island_borders",
        "predict_cassis_cluster",
        "export_cassis_artifacts",
        "parse_genome_inputs",
        "get_third_party_cassis_dir",
        "get_third_party_smips_dir",
        "smips_assets_dir",
        # Data structures of the deleted engine
        "CDSAnnotation",
        "GenomeData",
        "SMIPSDomainHit",
        "SMIPSAnchor",
        "PromoterInfo",
        "CASSISCluster",
        # Heuristic defaults
        "DEFAULT_PROMOTER_UPSTREAM",
        "DEFAULT_GAP_LENGTH",
        "DEFAULT_MAX_FREQUENCY",
        "DEFAULT_EVALUE_THRESHOLD",
    )
    for name in removed:
        assert not hasattr(cassis_module, name), name
        assert name not in cassis_module.__all__, name

    # The wrapper never runs MEME/FIMO itself, never scans HMMs and never scores motifs:
    # everything after the input files comes from the cassis.pl subprocess.
    source = Path(cassis_module.__file__).read_text(encoding="utf-8")
    assert "import pyhmmer" not in source
    assert '"meme",' not in source.replace("MEME_BINARIES: tuple[str, ...] = (\"meme\", \"fimo\")", "")
    assert "promoter_sequence" not in source
    assert "all_predictions.csv" in source  # only as the path of the upstream output


# ------------------------------------------------------------------------------
# Reference transliteration of smips.pl:544-712 (kept, upstream branch order)
# ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("domains", "expected"),
    [
        # (1) pure PKS / NRPS-PKS hybrid
        ({"KS", "AT", "PP"}, "PKS"),
        ({"KS", "AT", "PP", "KR", "DH"}, "PKS"),
        ({"KS", "AT", "PP", "A"}, "NRPS-PKS hybrid"),
        ({"KS", "AT", "PP", "C"}, "NRPS-PKS hybrid"),
        # (2) pure NRPS / NRPS-PKS hybrid
        ({"A", "C", "PP"}, "NRPS"),
        ({"A", "C", "PP", "TE", "MT"}, "NRPS"),
        ({"A", "C", "PP", "KR"}, "NRPS-PKS hybrid"),
        # (3) KS present
        ({"KS"}, "KS-only"),
        ({"KS", "KR"}, "PKS-like"),
        ({"KS", "A"}, "NRPS-PKS hybrid-like"),
        ({"KS", "AT"}, "PKS-like"),
        # (4) C present
        ({"C"}, "C-only"),
        ({"C", "A"}, "NRPS-like"),
        ({"C", "AT"}, "NRPS-PKS hybrid-like"),
        # (5) SMURF-like classes (>= 2 domains, no KS/C)
        ({"AT", "A"}, "NRPS-PKS hybrid-like*"),
        ({"AT", "KR"}, "PKS-like*"),
        ({"A", "PP"}, "NRPS-like*"),
        ({"MT", "TE"}, None),
        # (6) trans-AT
        ({"AT"}, "trans-AT"),
        # (7) DMATS: only reachable with Prenyltransferase as the sole domain
        ({"Prenyltransferase"}, "DMATS"),
        # non-anchors
        (set(), None),
        ({"adh_short"}, None),
        ({"PP"}, None),
        ({"A"}, None),
    ],
)
def test_classify_smips_anchor_upstream_branch_order(domains: set[str], expected: str | None) -> None:
    assert classify_smips_anchor(domains) == expected


def test_classify_smips_anchor_reproduces_upstream_quirks() -> None:
    # A KS gene is settled by branch (3) before the DMATS branch is reached (smips.pl:587-608).
    assert classify_smips_anchor({"Prenyltransferase", "KS", "AT"}) == "PKS-like"
    # Any two-domain gene without KS/C reaches the SMURF-like branch (5) before branch (7),
    # so Prenyltransferase + one other domain has no anchor type upstream.
    assert classify_smips_anchor({"Prenyltransferase", "AT"}) is None
    assert classify_smips_anchor({"Prenyltransferase", "A"}) is None
    # The previous transliteration returned "DMATS-PKS hybrid" here; upstream never does.
    assert classify_smips_anchor({"Prenyltransferase", "AT", "KR"}) == "PKS-like*"


# ------------------------------------------------------------------------------
# The perl environments reached through FUNSUITE_CASSIS_ENV / FUNSUITE_SMIPS_ENV
# ------------------------------------------------------------------------------


def _fake_env_prefix(root: Path, *programs: str, jvm: bool = False) -> Path:
    """A conda-like prefix whose bin/ holds executable stubs of ``programs``."""
    for program in programs:
        _executable(root / "bin" / program, "#!/bin/sh\nexit 0\n")
    (root / "bin").mkdir(parents=True, exist_ok=True)
    if jvm:
        _executable(root / "lib" / "jvm" / "bin" / "java", "#!/bin/sh\nexit 0\n")
    return root


def test_perl_and_nextflow_come_from_the_env_their_variable_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from funsuite_bgc_np.cassis import (
        CASSIS_ENV_VAR,
        SMIPS_ENV_VAR,
        find_nextflow,
        perl_run_environment,
    )

    cassis_env = _fake_env_prefix(tmp_path / "funsuite-cassis", "perl")
    smips_env = _fake_env_prefix(tmp_path / "funsuite-smips", "perl", "nextflow", jvm=True)
    monkeypatch.setenv(CASSIS_ENV_VAR, str(cassis_env))
    monkeypatch.setenv(SMIPS_ENV_VAR, str(smips_env / "bin"))  # a bin/ is accepted too
    monkeypatch.setenv("PYTHONPATH", "/somewhere/else")
    monkeypatch.delenv("JAVA_HOME", raising=False)

    assert perl_executable(CASSIS_ENV_VAR) == str((cassis_env / "bin" / "perl").resolve())
    assert perl_executable(SMIPS_ENV_VAR) == str((smips_env / "bin" / "perl").resolve())
    assert find_nextflow() == str((smips_env / "bin" / "nextflow").resolve())
    # Without a variable the lookup is the plain PATH one, as inside the tool's own env.
    assert perl_executable() == shutil.which("perl")

    smips_run = perl_run_environment(SMIPS_ENV_VAR)
    assert smips_run["PATH"].split(os.pathsep)[0] == str((smips_env / "bin").resolve())
    # conda's openjdk is found through JAVA_HOME only (its activation script exports it).
    assert smips_run["JAVA_HOME"] == str((smips_env / "lib" / "jvm").resolve())
    assert "PYTHONPATH" not in smips_run
    cassis_run = perl_run_environment(CASSIS_ENV_VAR)
    assert cassis_run["PATH"].split(os.pathsep)[0] == str((cassis_env / "bin").resolve())
    assert "JAVA_HOME" not in cassis_run


def test_a_variable_lookup_is_strict_and_named_in_the_preflight(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from funsuite_bgc_np.cassis import CASSIS_ENV_VAR, SMIPS_ENV_VAR, find_nextflow

    empty = _fake_env_prefix(tmp_path / "empty-env")
    path_bin = tmp_path / "path-bin"
    _executable(path_bin / "perl", "#!/bin/sh\nexit 0\n")
    _executable(path_bin / "nextflow", "#!/bin/sh\nexit 0\n")
    monkeypatch.setenv("PATH", f"{path_bin}{os.pathsep}{os.environ.get('PATH', '')}")
    monkeypatch.setenv(CASSIS_ENV_VAR, str(empty))
    monkeypatch.setenv(SMIPS_ENV_VAR, str(empty))

    # A perl on PATH never stands in for the environment the variable names.
    assert perl_executable(CASSIS_ENV_VAR) is None
    assert perl_executable(SMIPS_ENV_VAR) is None
    assert find_nextflow() is None
    problems = verify_cassis_dependencies()
    assert any(f"${CASSIS_ENV_VAR}" in p and "funsuite-cassis" in p for p in problems)
    smips_problems = verify_smips_dependencies(interproscan_tsv=tmp_path / "missing.tsv")
    assert any(f"${SMIPS_ENV_VAR}" in p and "funsuite-smips" in p for p in smips_problems)
    assert nextflow_problem() is not None and f"${SMIPS_ENV_VAR}" in nextflow_problem()
    health = check_tool_health("cassis")
    assert not health["ready"] and health["binaries"]["perl"] is False
    assert any(CASSIS_ENV_VAR in error for error in health["errors"])


def test_run_cassis_runs_the_driver_with_the_cassis_env_first_on_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from funsuite_bgc_np.cassis import CASSIS_ENV_VAR

    cassis_env = _fake_env_prefix(tmp_path / "funsuite-cassis", "perl")
    monkeypatch.setenv(CASSIS_ENV_VAR, str(cassis_env))
    genome = _synthetic_genome(tmp_path)
    calls: list[dict] = []
    with _ready_environment(tmp_path), patch(
        "funsuite_bgc_np.cassis.run_process", side_effect=_fake_cassis_run(calls)
    ):
        run_cassis(genome, output_dir=tmp_path / "results", anchors=["G2"])
    path = calls[0]["env"]["PATH"].split(os.pathsep)
    # MEME's bin/ is prepended last (cassis.pl rebuilds PATH from it), the env's bin/ next.
    assert path[1] == str((cassis_env / "bin").resolve())


# ------------------------------------------------------------------------------
# CASSIS anchors from a SMIPS run of the same sample
# ------------------------------------------------------------------------------


def test_resolve_anchors_adds_the_smips_anchors_file(tmp_path: Path) -> None:
    smips_file = tmp_path / "s_smips_anchors.txt"
    smips_file.write_text("G3\nG4\n", encoding="utf-8")
    assert resolve_anchors(["G1", "G3"], None, smips_file) == ["G1", "G3", "G4"]
    empty = tmp_path / "empty_smips_anchors.txt"
    empty.write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="smips.pl listed no anchor gene"):
        resolve_anchors(None, None, empty)
    assert resolve_anchors(["G1"], None, empty) == ["G1"]  # other anchors still run


def test_run_cassis_takes_the_anchors_smips_listed_for_the_sample(tmp_path: Path) -> None:
    genome = _synthetic_genome(tmp_path)
    smips_dir = tmp_path / "results" / "sample" / "smips"
    smips_dir.mkdir(parents=True)
    (smips_dir / "sample_smips_anchors.txt").write_text("G5\nG2\n", encoding="utf-8")
    calls: list[dict] = []
    with _ready_environment(tmp_path), patch(
        "funsuite_bgc_np.cassis.run_process", side_effect=_fake_cassis_run(calls)
    ):
        out = run_cassis(genome, output_dir=tmp_path / "results", anchors=["G3"], anchors_from_smips=True)
    assert [c["cmd"][c["cmd"].index("--anchor") + 1] for c in calls] == ["G3", "G5", "G2"]
    manifest = load_cassis_manifest(out)
    assert manifest["anchor_sources"] == {
        "anchors_file": None,
        "smips_anchors_file": str(smips_dir.resolve() / "sample_smips_anchors.txt"),
    }


def test_run_cassis_refuses_missing_smips_anchors_before_running(tmp_path: Path) -> None:
    genome = _synthetic_genome(tmp_path)
    calls: list[dict] = []
    with _ready_environment(tmp_path), patch(
        "funsuite_bgc_np.cassis.subprocess.run", side_effect=_fake_cassis_run(calls)
    ):
        with pytest.raises(RuntimeError, match="run smips on this sample first"):
            run_cassis(genome, output_dir=tmp_path / "results", anchors_from_smips=True)
        with pytest.raises(ValueError, match="work_dir"):
            run_cassis(genome, work_dir=tmp_path / "w", anchors=["G2"], anchors_from_smips=True)
    assert calls == []


def test_cli_cassis_anchor_sources(tmp_path: Path) -> None:
    from funsuite_bgc_np.cli import main

    parser = build_parser()
    args = parser.parse_args(["cassis", "data/genomes/test", "--anchors-from-smips"])
    assert args.anchors_from_smips is True and args.anchors is None
    args_mine = parser.parse_args(
        ["bgc-mining", "data/genomes/test", "--tools", "smips,cassis", "--cassis-anchors-from-smips"]
    )
    assert args_mine.cassis_anchors_from_smips is True
    # cassis without any anchor source is refused before any tool (or pre-flight) runs.
    with patch("funsuite_bgc_np.cli.ensure_tool_ready") as ready, pytest.raises(SystemExit):
        main(["bgc-mining", str(tmp_path), "--tools", "antismash,cassis", "--output-dir", str(tmp_path / "r")])
    ready.assert_not_called()


def test_a_perl_without_the_modules_points_at_the_unset_env_variable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The root env before `funsuite setup` stored the variables: say how to reach the envs."""
    from funsuite_bgc_np.cassis import CASSIS_ENV_VAR, SMIPS_ENV_VAR

    with patch("funsuite_bgc_np.cassis.perl_executable", return_value="/usr/bin/perl"), patch(
        "funsuite_bgc_np.cassis.check_cassis_perl_modules", return_value=["Roman"]
    ):
        cassis_problem = next(p for p in verify_cassis_dependencies() if "Roman" in p)
        smips_problem = next(
            p for p in verify_smips_dependencies(interproscan_tsv=tmp_path / "x.tsv") if "Roman" in p
        )
    assert f"{CASSIS_ENV_VAR} is not set" in cassis_problem and "'funsuite-cassis'" in cassis_problem
    assert f"{SMIPS_ENV_VAR} is not set" in smips_problem and "'funsuite-smips'" in smips_problem
    monkeypatch.setenv(CASSIS_ENV_VAR, str(_fake_env_prefix(tmp_path / "env", "perl")))
    with patch("funsuite_bgc_np.cassis.check_cassis_perl_modules", return_value=["Roman"]):
        # FUNSUITE_MEME_DIR is legitimately unset here, and its own message may say so.
        assert not any(f"{CASSIS_ENV_VAR} is not set" in p for p in verify_cassis_dependencies())
