"""starfish: the single-genome Gene Finder chain (T30) and its toolkit env lookup (T79).

``funsuite_bgc_np.starfish`` formats one genome for starfish and runs ``annotate →
consolidate → sketch`` plus the tutorial's captain-family ``hmmsearch`` through
``run_process`` (its version probes through ``subprocess.run``). These unit tests mock both
with a fake that writes the files each upstream command writes (``main/annotate``, ``main/consolidate``, ``main/sketch``
of clone ``37a0544``); only the integration test at the end runs the real binaries. The T79
tests point ``FUNSUITE_STARFISH_ENV`` at a directory of executable stubs.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from funsuite_bgc_np.base import registry
from funsuite_bgc_np.cli import build_parser, main
from funsuite_bgc_np.consolidation.parsers.starfish import StarfishParser
from funsuite_bgc_np.reporting import PipelineReporter
from funsuite_bgc_np.setup_envs import TOOL_ENVS
from funsuite_bgc_np.setup_tools import (
    SETUP_STEP_BY_TOOL,
    check_tool_health,
    verify_tool,
)
from funsuite_bgc_np.starfish import (
    REQUIRED_STARFISH_ASSETS,
    REQUIRED_STARFISH_BINARIES,
    STARFISH_ASSET_COMMIT,
    STARFISH_ASSET_SHA256,
    STARFISH_ELEMENT_FINDER_NOTE,
    STARFISH_ENV_VAR,
    STARFISH_MANIFEST,
    STARFISH_NEVER_RUN,
    StarfishCommandError,
    StarfishPreconditionError,
    StarfishTool,
    _assert_in_scope,
    bootstrap_starfish,
    build_starfish_inputs,
    check_starfish_assets,
    find_starfish_binaries,
    get_starfish_db_dir,
    load_starfish_manifest,
    prepare_starfish,
    run_starfish,
    select_starfish_genome,
    starfish_asset_checksum_problems,
    starfish_assets_dir,
    starfish_feature_id,
    starfish_genome_id,
    starfish_options_from_kwargs,
    starfish_toolkit_bin,
    validate_sketch_merge_bp,
    verify_starfish_dependencies,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "workflow" / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "workflow" / "scripts"))
from adapters.starfish import StarfishAdapter

SAMPLE = "GCF_000002655.1"
OME = "GCF0000026551"

#: The command lines of the T30 card / module docstring (tutorial, wiki commit 1bc06f1).
DOCUMENTED_CHAIN = """\
starfish annotate -T {threads} -x {ome}_tyr -a input/ome2assembly.txt -g input/ome2gff.txt -p {db}/YRsuperfams.p1-512.hmm -P {db}/YRsuperfamRefs.faa -i tyr -o geneFinder/
starfish consolidate -o ./ -g input/{ome}.gff3 -G geneFinder/{ome}_tyr.filt_intersect.gff
starfish sketch -m {sketch_merge_bp} -q geneFinder/{ome}_tyr.filt_intersect.ids -g input/ome2consolidatedGFF.txt -i s -x {ome} -o geneFinder/
hmmsearch --noali --notextw -E 0.001 --max --cpu {threads} --tblout geneFinder/{ome}_tyr_vs_YRsuperfams.out {db}/YRsuperfams.p1-512.hmm geneFinder/{ome}_tyr.filt_intersect.fas"""

_SEQUENCE = ("ATGAAACCCGGGTTTAAACCCGGGTTTTAG" * 12)[:300]
_GFF = """\
##gff-version 3
NC_000001.1\tRefSeq\tgene\t10\t99\t.\t+\t.\tID=gene-1;locus_tag=AFUA_1G00010
NC_000001.1\tRefSeq\tmRNA\t10\t99\t.\t+\t.\tID=rna-1;Parent=gene-1;locus_tag=AFUA_1G00010
NC_000001.1\tRefSeq\tCDS\t10\t99\t.\t+\t0\tID=cds-1;Parent=rna-1;locus_tag=AFUA_1G00010
NC_000001.1\tRefSeq\tgene\t110\t220\t.\t-\t.\tID=gene-2;locus_tag=AFUA_1G00020
NC_000001.1\tRefSeq\tmRNA\t110\t220\t.\t-\t.\tID=rna-2;Parent=gene-2;locus_tag=AFUA_1G00020
NC_000001.1\tRefSeq\tCDS\t170\t220\t.\t-\t0\tID=cds-2;Parent=rna-2;locus_tag=AFUA_1G00020
NC_000001.1\tRefSeq\tCDS\t110\t150\t.\t-\t0\tID=cds-2;Parent=rna-2;locus_tag=AFUA_1G00020
scaffold_2\tRefSeq\tgene\t5\t94\t.\t+\t.\tID=gene-3;locus_tag=AFUA_2G00010
scaffold_2\tRefSeq\tmRNA\t5\t94\t.\t+\t.\tID=rna-3;Parent=gene-3;locus_tag=AFUA_2G00010
scaffold_2\tRefSeq\tCDS\t5\t94\t.\t+\t0\tID=cds-3;Parent=rna-3;locus_tag=AFUA_2G00010
"""

_VERSION_OUTPUT = {
    ("starfish", "version"): "[Thu Sep 24 10:00:00 2026] starfish version 1.1.0\n",
    ("metaeuk", "version"): "6.a5d39d9\n",
    ("hmmsearch", "-h"): "# hmmsearch :: search profile(s) against a sequence database\n"
    "# HMMER 3.3.2 (Nov 2020); http://hmmer.org/\n",
    ("bedtools", "--version"): "bedtools v2.30.0\n",
}


@pytest.fixture(autouse=True)
def _no_toolkit_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every test starts without FUNSUITE_STARFISH_ENV, whatever the developer's shell exports."""
    monkeypatch.delenv(STARFISH_ENV_VAR, raising=False)


def _write_genome(folder: Path, *, gff: bool = True) -> Path:
    """A two-contig FASTA (+ GFF3 with three genes, one of them two-exon, minus strand)."""
    folder.mkdir(parents=True)
    (folder / "genome.fna").write_text(
        f">NC_000001.1 chromosome 1\n{_SEQUENCE}\n>scaffold_2\n{_SEQUENCE}\n", encoding="utf-8"
    )
    if gff:
        (folder / "genome.gff3").write_text(_GFF, encoding="utf-8")
    return folder


class FakeChain:
    """Stand-in for ``run_process`` (and ``subprocess.run`` for the version probes) writing
    the outputs of each upstream command.

    ``intersect``: annotate writes ``.filt_intersect.*`` when given ``-g`` (a YR gene
    overlapped an existing gene model); ``captains``: rows of the ``.ids`` file; ``fail``:
    the step exits non-zero; ``silent``: the step exits 0 without its ``done`` line (what
    ``bin/starfish`` does when the subcommand died); ``annotate_writes``: False leaves no
    ``.filt*`` set at all; ``no_prediction``: MetaEuk predicts nothing, so annotate leaves an
    empty ``<prefix>.fas`` / ``.gff`` and dies at its hmmsearch (``main/annotate:167``) without
    its ``done`` line, still exiting 0 through ``bin/starfish``; ``hmmsearch_message``: False
    leaves that hmmsearch failure line out (an empty output for some other reason).
    """

    def __init__(
        self,
        *,
        intersect: bool = True,
        captains: int = 2,
        fail: str | None = None,
        silent: str | None = None,
        annotate_writes: bool = True,
        no_prediction: bool = False,
        hmmsearch_message: bool = True,
    ) -> None:
        self.intersect = intersect
        self.captains = captains
        self.fail = fail
        self.silent = silent
        self.annotate_writes = annotate_writes
        self.no_prediction = no_prediction
        self.hmmsearch_message = hmmsearch_message
        self.calls: list[tuple[list[str], dict[str, Any]]] = []

    @property
    def chain(self) -> list[tuple[list[str], dict[str, Any]]]:
        """The chain commands (version probes excluded)."""
        return [(cmd, kw) for cmd, kw in self.calls if not kw.get("capture_output")]

    def __call__(self, cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess:
        cmd = [str(c) for c in cmd]
        self.calls.append((cmd, kwargs))
        if kwargs.get("capture_output"):
            return subprocess.CompletedProcess(
                cmd, 0, stdout=_VERSION_OUTPUT.get(tuple(cmd[:2]), ""), stderr=""
            )
        cwd, out = Path(kwargs["cwd"]), kwargs["stdout"]
        step = cmd[1] if cmd[0] == "starfish" else cmd[0]
        out.write(f"[Thu Sep 24 10:00:00 2026] executing command: {' '.join(cmd)}\n")
        if step == self.fail:
            out.write(f"[Thu Sep 24 10:00:01 2026] error: simulated {step} failure\n")
            raise subprocess.CalledProcessError(1, cmd)
        getattr(self, f"_{step}")(cmd, cwd)
        if step == "annotate" and self.no_prediction:
            out.write("[Thu Sep 24 10:00:01 2026] running hmmsearch on metaeuk annotations..\n")
            if self.hmmsearch_message:
                out.write("\nError: Sequence file geneFinder//x_tyr.fas is empty or misformatted\n")
                out.write(
                    "\n\n[Thu Sep 24 10:00:01 2026] error: could not execute hmmsearch on commandline, exiting..\n"
                )
        elif cmd[0] == "starfish" and step != self.silent:
            out.write("[Thu Sep 24 10:00:02 2026] done\n")
        return subprocess.CompletedProcess(cmd, 0)

    def _annotate(self, cmd: list[str], cwd: Path) -> None:
        if self.no_prediction:
            prefix = cmd[cmd.index("-x") + 1]
            for ext in ("fas", "gff"):
                (cwd / "geneFinder" / f"{prefix}.{ext}").write_text("")
            return
        if not self.annotate_writes:
            return
        prefix = cmd[cmd.index("-x") + 1]
        ome = prefix.rsplit("_", 1)[0]
        names = [f"{ome}_tyr{i}" for i in range(1, self.captains + 1)]
        sets = ["filt"] + (["filt_intersect"] if self.intersect and "-g" in cmd else [])
        for suffix in sets:
            base = cwd / "geneFinder" / f"{prefix}.{suffix}"
            base.with_name(base.name + ".gff").write_text(
                "".join(
                    f"{ome}_NC000001.1\tMetaEuk\tmRNA\t{20 * i}\t{20 * i + 9}\t9\t+\t.\t"
                    f"Target_ID=ref;Name={name}\n"
                    for i, name in enumerate(names, 1)
                )
            )
            base.with_name(base.name + ".fas").write_text("".join(f">{n}\nMKVL\n" for n in names))
            base.with_name(base.name + ".ids").write_text("".join(f"{n}\ttyr\n" for n in names))

    def _consolidate(self, cmd: list[str], cwd: Path) -> None:
        new_gff = Path(cmd[cmd.index("-G") + 1])
        (cwd / f"{new_gff.name[: -len('.gff')]}.consolidated.gff").write_text("consolidated\n")

    def _sketch(self, cmd: list[str], cwd: Path) -> None:
        ome = cmd[cmd.index("-x") + 1]
        (cwd / "geneFinder" / f"{ome}.bed").write_text("bed\n")
        (cwd / "geneFinder" / f"{ome}.mat").write_text("neighborhoodID\ttyr\n")

    def _hmmsearch(self, cmd: list[str], cwd: Path) -> None:
        (cwd / cmd[cmd.index("--tblout") + 1]).write_text("# tblout\n")


@contextmanager
def _fake_commands(fake: FakeChain) -> Iterator[FakeChain]:
    """The chain steps (``run_process``) and the version probes (``subprocess.run``) go to
    ``fake``."""
    with (
        patch("funsuite_bgc_np.starfish.run_process", side_effect=fake),
        patch("funsuite_bgc_np.starfish.subprocess.run", side_effect=fake),
    ):
        yield fake


@contextmanager
def _chain(fake: FakeChain) -> Iterator[FakeChain]:
    """Every chain binary "on PATH" and every command replaced by ``fake``."""
    with (
        patch("funsuite_bgc_np.starfish.shutil.which", side_effect=lambda b: f"/opt/sf/bin/{b}"),
        _fake_commands(fake),
    ):
        yield fake


def _run(tmp_path: Path, fake: FakeChain, *, gff: bool = True, **kwargs: Any) -> Path:
    genome = tmp_path / "genomes" / SAMPLE
    if not genome.exists():
        _write_genome(genome, gff=gff)
    with _chain(fake):
        return run_starfish(genome, output_dir=tmp_path / "results", **kwargs)


# ------------------------------------------------------------------------------
# Command chain
# ------------------------------------------------------------------------------


def test_chain_runs_the_documented_command_lines_in_order(tmp_path: Path) -> None:
    fake = FakeChain()
    out = _run(tmp_path, fake, threads=8)

    db = get_starfish_db_dir()
    expected = [
        line.split()
        for line in DOCUMENTED_CHAIN.format(threads=8, ome=OME, db=db, sketch_merge_bp=10000).splitlines()
    ]
    assert [cmd for cmd, _ in fake.chain] == expected
    assert out == (tmp_path / "results" / SAMPLE / "starfish").resolve()
    for _, kwargs in fake.chain:
        assert kwargs["check"] is True
        assert Path(kwargs["cwd"]) == out
        assert kwargs["stderr"] == subprocess.STDOUT
        assert kwargs["env"] is None  # no FUNSUITE_STARFISH_ENV: PATH is inherited (T30)
    # sketch reads the consolidated GFF through a two-column control file.
    table = (out / "input" / "ome2consolidatedGFF.txt").read_text().split("\t")
    assert table == [OME, f"{out / f'{OME}_tyr.filt_intersect.consolidated.gff'}\n"]


def test_sketch_merge_bp_and_threads_reach_the_argv(tmp_path: Path) -> None:
    fake = FakeChain()
    _run(tmp_path, fake, threads=3, sketch_merge_bp=2500)
    annotate, _, sketch, family = (cmd for cmd, _ in fake.chain)
    assert annotate[annotate.index("-T") + 1] == "3"
    assert sketch[sketch.index("-m") + 1] == "2500"
    assert family[family.index("--cpu") + 1] == "3"


def test_filt_set_is_used_when_no_yr_gene_overlapped_a_gene_model(tmp_path: Path) -> None:
    fake = FakeChain(intersect=False)
    out = _run(tmp_path, fake)
    _, consolidate, sketch, family = (cmd for cmd, _ in fake.chain)
    assert consolidate[-1] == f"geneFinder/{OME}_tyr.filt.gff"
    assert sketch[sketch.index("-q") + 1] == f"geneFinder/{OME}_tyr.filt.ids"
    assert family[-1] == f"geneFinder/{OME}_tyr.filt.fas"
    manifest = load_starfish_manifest(out)
    assert manifest["outputs"]["annotate_set"] == "filt"
    assert manifest["outputs"]["consolidated_gff"] == f"{OME}_tyr.filt.consolidated.gff"


def test_neither_annotate_set_fails_loudly(tmp_path: Path) -> None:
    fake = FakeChain(annotate_writes=False)
    with pytest.raises(RuntimeError, match=r"wrote neither .*filt_intersect.*nor .*\.filt\."):
        _run(tmp_path, fake)
    out = tmp_path / "results" / SAMPLE / "starfish"
    assert not (out / STARFISH_MANIFEST).exists()
    assert [cmd[1] for cmd, _ in fake.chain] == ["annotate"]


def test_genome_without_gene_models_skips_consolidate(tmp_path: Path) -> None:
    fake = FakeChain()
    out = _run(tmp_path, fake, gff=False)
    annotate, sketch, family = (cmd for cmd, _ in fake.chain)
    assert "-g" not in annotate
    assert sketch[sketch.index("-q") + 1] == f"geneFinder/{OME}_tyr.filt.ids"
    assert sketch[sketch.index("-g") + 1] == "input/ome2filtGFF.txt"
    assert family[-1] == f"geneFinder/{OME}_tyr.filt.fas"
    assert (out / "input" / "ome2filtGFF.txt").read_text() == (
        f"{OME}\t{out / 'geneFinder' / f'{OME}_tyr.filt.gff'}\n"
    )
    manifest = load_starfish_manifest(out)
    assert manifest["annotation"]["gene_models"] is False
    assert manifest["files"]["gff"] is None
    assert {"step": "consolidate", "reason": "the genome has no gene models"} in manifest["skipped"]


def test_sketch_rejecting_metaeuk_gff_asks_for_an_annotated_genome(tmp_path: Path) -> None:
    fake = FakeChain(silent="sketch")
    with pytest.raises(StarfishPreconditionError, match="Provide an annotated genome"):
        _run(tmp_path, fake, gff=False)
    assert not (tmp_path / "results" / SAMPLE / "starfish" / STARFISH_MANIFEST).exists()


def test_zero_candidate_captains_is_a_valid_result(tmp_path: Path) -> None:
    fake = FakeChain(captains=0, intersect=False)
    out = _run(tmp_path, fake)
    assert [cmd[1] for cmd, _ in fake.chain] == ["annotate", "consolidate"]
    manifest = load_starfish_manifest(out)
    assert manifest["candidate_captains"] == 0
    assert [s["step"] for s in manifest["skipped"]] == ["sketch", "hmmsearch"]
    assert manifest["outputs"]["sketch_bed"] is None
    assert manifest["outputs"]["family_tblout"] is None


def test_metaeuk_without_a_prediction_is_zero_captains_not_a_failure(tmp_path: Path) -> None:
    # Found live on a 120 kb slice of NC_007199.1 (37 genes, no YR-like protein): MetaEuk writes an
    # empty FASTA, upstream annotate dies at its hmmsearch and bin/starfish still exits 0.
    fake = FakeChain(no_prediction=True)
    out = _run(tmp_path, fake)
    assert [cmd[1] for cmd, _ in fake.chain] == ["annotate"]
    manifest = load_starfish_manifest(out)
    assert manifest is not None
    assert manifest["candidate_captains"] == 0
    assert manifest["outputs"]["annotate_set"] is None
    assert manifest["outputs"]["ids"] is None
    assert manifest["outputs"]["sketch_bed"] is None
    assert manifest["files"]["sketch_gff_table"] is None
    assert [s["step"] for s in manifest["skipped"]] == ["consolidate", "sketch", "hmmsearch"]
    assert len(manifest["warnings"]) == 1
    assert "no protein similar to the YR reference" in manifest["warnings"][0]
    assert [c["step"] for c in manifest["commands"]] == ["annotate"]
    assert registry.get("starfish").is_complete(out) is True
    # Consolidation reads it as a run with no candidate captain, never as an error.
    parser = StarfishParser()
    assert parser.can_parse(out) is True
    assert parser.parse_candidate_captains(out, SAMPLE) == []
    assert parser.parse(out, SAMPLE) == []


def test_empty_metaeuk_output_without_the_hmmsearch_failure_still_fails(tmp_path: Path) -> None:
    # Empty files alone are not enough: annotate must have died at ITS hmmsearch on them.
    fake = FakeChain(no_prediction=True, hmmsearch_message=False)
    with pytest.raises(RuntimeError, match=r"starfish annotate failed although it exited 0"):
        _run(tmp_path, fake)
    assert not (tmp_path / "results" / SAMPLE / "starfish" / STARFISH_MANIFEST).exists()


def test_zero_captains_manifest_without_a_gene_set_needs_the_zero_count(tmp_path: Path) -> None:
    out = _run(tmp_path, FakeChain(no_prediction=True))
    manifest = json.loads((out / STARFISH_MANIFEST).read_text())
    manifest["candidate_captains"] = 3  # a manifest that names no .ids for captains is broken
    (out / STARFISH_MANIFEST).write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match=r"names no annotate \.ids file"):
        StarfishParser().parse_candidate_captains(out, SAMPLE)


# ------------------------------------------------------------------------------
# Failures: nothing is marked complete
# ------------------------------------------------------------------------------


@pytest.mark.parametrize("step", ["annotate", "consolidate", "sketch", "hmmsearch"])
def test_failing_command_propagates_with_the_log_and_writes_no_manifest(
    tmp_path: Path, step: str
) -> None:
    fake = FakeChain(fail=step)
    with pytest.raises(subprocess.CalledProcessError) as excinfo:
        _run(tmp_path, fake)
    out = tmp_path / "results" / SAMPLE / "starfish"
    error = excinfo.value
    assert isinstance(error, StarfishCommandError)
    assert error.log == out / "starfish.log"
    assert str(out / "starfish.log") in str(error)
    assert f"simulated {step} failure" in str(error)
    assert not (out / STARFISH_MANIFEST).exists()
    assert registry.get("starfish").is_complete(out) is False


@pytest.mark.parametrize("step", ["annotate", "consolidate", "sketch"])
def test_starfish_step_exiting_zero_without_done_line_fails(tmp_path: Path, step: str) -> None:
    # bin/starfish discards the status of its subcommands, so a step that died exits 0.
    fake = FakeChain(silent=step)
    with pytest.raises(RuntimeError, match=rf"starfish {step} failed although it exited 0"):
        _run(tmp_path, fake)
    assert not (tmp_path / "results" / SAMPLE / "starfish" / STARFISH_MANIFEST).exists()


def test_preflight_failure_comes_first_and_writes_nothing(tmp_path: Path) -> None:
    genome = _write_genome(tmp_path / SAMPLE)
    with (
        patch("funsuite_bgc_np.starfish.shutil.which", return_value=None),
        pytest.raises(RuntimeError, match="starfish requires starfish, metaeuk, hmmsearch, bedtools"),
    ):
        run_starfish(genome, output_dir=tmp_path / "results")
    assert not (tmp_path / "results").exists()


def test_shell_unsafe_output_path_is_refused(tmp_path: Path) -> None:
    genome = _write_genome(tmp_path / SAMPLE)
    with _chain(FakeChain()) as fake, pytest.raises(StarfishPreconditionError, match="shell"):
        run_starfish(genome, output_dir=tmp_path / "my results")
    assert fake.chain == []


# ------------------------------------------------------------------------------
# Manifest and completeness
# ------------------------------------------------------------------------------


def test_manifest_records_scope_reason_argv_and_versions(tmp_path: Path) -> None:
    fake = FakeChain()
    out = _run(tmp_path, fake)
    manifest = json.loads((out / STARFISH_MANIFEST).read_text())
    assert manifest["scope"] == "single-genome"
    assert manifest["element_finder"] == STARFISH_ELEMENT_FINDER_NOTE
    assert manifest["element_finder"].startswith("not run: starfish delimits elements")
    assert [c["argv"] for c in manifest["commands"]] == [cmd for cmd, _ in fake.chain]
    assert [c["step"] for c in manifest["commands"]] == ["annotate", "consolidate", "sketch", "hmmsearch"]
    assert manifest["genome_id"] == OME
    assert manifest["candidate_captains"] == 2
    for key in ("contig_map", "gene_map", "ome2assembly", "ome2gff", "assembly", "gff"):
        assert (out / manifest["files"][key]).is_file(), key
    assert manifest["tool_version"]["starfish"] == "1.1.0"
    assert manifest["tool_version"]["hmmer"] == "3.3.2"
    assert manifest["tool_version"]["bedtools"] == "2.30.0"
    assert manifest["method"] == "upstream:starfish@1.1.0"
    assert manifest["parameters"] == {"sketch_merge_bp": 10000}
    assert manifest["toolkit"] == {"source": "PATH", "bin": "/opt/sf/bin"}


def test_is_complete_only_with_a_manifest(tmp_path: Path) -> None:
    tool = registry.get("starfish")
    stale = tmp_path / "results" / SAMPLE / "starfish"
    stale.mkdir(parents=True)
    # Files of the heuristic engine removed in T17 never count as a completed run.
    (stale / "starfish_elements.tsv").write_text("sample\telement_id\n", encoding="utf-8")
    (stale / "starfish_summary.json").write_text("{}", encoding="utf-8")
    assert tool.is_complete(stale) is False

    out = _run(tmp_path, FakeChain())
    assert out == stale.resolve()
    assert tool.is_complete(out) is True


def test_completed_run_is_reused_only_with_the_same_parameters(tmp_path: Path) -> None:
    _run(tmp_path, FakeChain())
    again = FakeChain()
    _run(tmp_path, again)
    assert again.calls == []

    changed = FakeChain()
    out = _run(tmp_path, changed, sketch_merge_bp=5000)
    assert [cmd[1] for cmd, _ in changed.chain][:3] == ["annotate", "consolidate", "sketch"]
    assert load_starfish_manifest(out)["parameters"] == {"sketch_merge_bp": 5000}


# ------------------------------------------------------------------------------
# Scope guard (decision 7)
# ------------------------------------------------------------------------------


def test_full_run_never_invokes_an_out_of_scope_command(tmp_path: Path) -> None:
    fake = FakeChain()
    _run(tmp_path, fake, gff=True)
    fake_unannotated = FakeChain()
    _run(tmp_path / "unannotated", fake_unannotated, gff=False)
    for cmd, _ in fake.calls + fake_unannotated.calls:
        assert not set(cmd) & set(STARFISH_NEVER_RUN), cmd
        assert Path(cmd[0]).name in REQUIRED_STARFISH_BINARIES, cmd
        assert "--noCheck" not in cmd and "--nocheck" not in cmd, cmd


@pytest.mark.parametrize("command", [c for c in STARFISH_NEVER_RUN if c not in ("makeblastdb", "easy-cluster")])
def test_out_of_scope_starfish_commands_are_refused(command: str) -> None:
    with pytest.raises(ValueError, match="outside the single-genome starfish scope"):
        _assert_in_scope(["starfish", command, "-h"])


@pytest.mark.parametrize(
    "cmd", [["makeblastdb", "-in", "x.fna"], ["mmseqs", "easy-cluster", "a", "b", "tmp"], ["starfish", "format"]]
)
def test_comparison_helpers_are_refused(cmd: list[str]) -> None:
    with pytest.raises(ValueError, match="outside the single-genome starfish scope"):
        _assert_in_scope(cmd)


def _subparser(name: str) -> argparse.ArgumentParser:
    parser = build_parser()
    action = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    return action.choices[name]


def _option_strings(parser: argparse.ArgumentParser) -> set[str]:
    return {s for action in parser._actions for s in action.option_strings}


_FORBIDDEN_FLAG = re.compile(
    r"blast|genomes|insert|flank|summar|element|extend|dereplicate|navis|haplotype|evalue|window|-dr\b",
    re.IGNORECASE,
)


@pytest.mark.parametrize("command", ["starfish", "bgc-mining"])
def test_help_exposes_no_comparison_or_element_finder_flag(
    command: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main([command, "-h"])
    assert excinfo.value.code == 0
    flags = set(re.findall(r"(?<![\w-])--[a-z][a-z0-9-]*", capsys.readouterr().out))
    starfish_flags = flags if command == "starfish" else {f for f in flags if "starfish" in f}
    assert not {f for f in starfish_flags if _FORBIDDEN_FLAG.search(f)}


def test_cli_options_are_exactly_the_single_genome_ones() -> None:
    assert _option_strings(_subparser("starfish")) == {
        "-h",
        "--help",
        "--output-dir",
        "--threads",
        "--cpus",  # the same option, spelled like every other command's (T100)
        "--sketch-merge-bp",
        "--log-dir",
        "--timeout-min",  # the chain's time limit (T88)
    }
    assert {s for s in _option_strings(_subparser("bgc-mining")) if "starfish" in s} == {
        "--starfish-sketch-merge-bp"
    }
    args = build_parser().parse_args(
        ["starfish", "data/genomes/GCF_000002655.1", "--threads", "8", "--sketch-merge-bp", "20000"]
    )
    assert (args.genome_folder, args.threads, args.sketch_merge_bp) == (
        "data/genomes/GCF_000002655.1",
        8,
        20000,
    )
    mine = build_parser().parse_args(["bgc-mining", "data/genomes/X", "--tools", "starfish"])
    assert mine.starfish_sketch_merge_bp == 10000


def test_genome_folder_with_two_assemblies_is_refused(tmp_path: Path) -> None:
    two_gbk = tmp_path / "two_gbk"
    two_gbk.mkdir()
    (two_gbk / "a.gbff").write_text("")
    (two_gbk / "b.gbk").write_text("")
    two_fasta = tmp_path / "two_fasta"
    two_fasta.mkdir()
    (two_fasta / "a.fna").write_text(">c1\nACGT\n")
    (two_fasta / "b.fasta").write_text(">c1\nACGT\n")
    for folder in (two_gbk, two_fasta):
        with pytest.raises(StarfishPreconditionError, match="FunSuite runs starfish on one genome"):
            select_starfish_genome(folder)
        with _chain(FakeChain()) as fake, pytest.raises(StarfishPreconditionError):
            run_starfish(folder, output_dir=tmp_path / "results")
        assert fake.chain == []
    assert not (tmp_path / "results").exists()


def test_legacy_and_unknown_starfish_options_are_refused(tmp_path: Path) -> None:
    assert starfish_options_from_kwargs(
        {"cpus": 8, "starfish_sketch_merge_bp": 5000, "cassis_anchors": ["X"], "funbgcex_mode": "all"}
    ) == {"threads": 8, "sketch_merge_bp": 5000}
    for legacy in ("starfish_evalue", "starfish_window_size", "starfish_min_dr", "starfish_max_dr"):
        with pytest.raises(TypeError, match="unknown starfish option"):
            StarfishTool().run(tmp_path, output_dir=tmp_path / "results", **{legacy: 1})
    for value in (-1, 1.5, True, "ten"):
        with pytest.raises(ValueError, match="sketch_merge_bp"):
            validate_sketch_merge_bp(value)
    assert validate_sketch_merge_bp(0) == 0


def test_adapter_builds_the_single_genome_command(tmp_path: Path) -> None:
    adapter = StarfishAdapter()
    captured: dict[str, Any] = {}
    output_dir = tmp_path / "results" / SAMPLE / "starfish"
    with patch.object(adapter, "_execute_command", side_effect=lambda cmd, log_file=None: captured.update(cmd=cmd)):
        result = adapter.run(
            Path("data/genomes") / SAMPLE,
            output_dir,
            config={"sketch_merge_bp": 20000, "threads": 6, "mem_mb": 8000, "time_min": 120},
            threads=6,
        )
    assert result == output_dir
    assert captured["cmd"] == [
        "funsuite",
        "starfish",
        f"data/genomes/{SAMPLE}",
        "--output-dir",
        str(output_dir.parent),
        "--threads",
        "6",
        "--sketch-merge-bp",
        "20000",
    ]
    for legacy in ("evalue", "window_size", "min_dr", "max_dr", "genomes", "blast_db"):
        with pytest.raises(ValueError, match="Unknown starfish config key"):
            adapter.run(Path("g"), output_dir, config={legacy: 1})


# ------------------------------------------------------------------------------
# Input builder (FunSuite-side formatting only)
# ------------------------------------------------------------------------------


def test_genome_id_and_feature_ids_follow_the_formatting_requirements() -> None:
    assert starfish_genome_id("GCF_000002655.1") == "GCF0000026551"
    assert "_" not in starfish_genome_id("Palbidus_MPD161")
    assert starfish_feature_id(OME, "NC_007194.1") == f"{OME}_NC007194.1"
    assert starfish_feature_id(OME, "AFUA_1G00010") == f"{OME}_AFUA1G00010"
    assert starfish_feature_id(OME, "a|b:c;d") == f"{OME}_abcd"
    with pytest.raises(StarfishPreconditionError):
        starfish_genome_id("___")
    with pytest.raises(StarfishPreconditionError):
        starfish_feature_id(OME, "_:|")


def _read_map(path: Path) -> dict[str, list[str]]:
    lines = path.read_text().splitlines()
    return {row.split("\t")[0]: row.split("\t")[1:] for row in lines[1:]}


def test_inputs_carry_the_genome_prefix_and_maps_round_trip(tmp_path: Path) -> None:
    genome = select_starfish_genome(_write_genome(tmp_path / SAMPLE))
    inputs = build_starfish_inputs(genome, tmp_path / "input", starfish_genome_id(SAMPLE))

    headers = [l[1:] for l in inputs.assembly.read_text().splitlines() if l.startswith(">")]
    assert headers == [f"{OME}_NC000001.1", f"{OME}_scaffold2"]
    gff_rows = [l.split("\t") for l in inputs.gff.read_text().splitlines() if not l.startswith("#")]
    names = [re.search(r"Name=([^;]+)", row[8]).group(1) for row in gff_rows]
    assert {row[2] for row in gff_rows} == {"mRNA"}
    for identifier in headers + names + [row[0] for row in gff_rows]:
        # exactly <genomeID><separator><featureID>, which the upstream format checks require
        assert identifier.split("_")[0] == OME and len(identifier.split("_")) == 2, identifier

    contigs = _read_map(inputs.contig_map)
    assert {new: old[0] for new, old in contigs.items()} == {
        f"{OME}_NC000001.1": "NC_000001.1",
        f"{OME}_scaffold2": "scaffold_2",
    }
    genes = _read_map(inputs.gene_map)
    assert {name: genes[name][0] for name in names} == {
        f"{OME}_AFUA1G00010": "AFUA_1G00010",
        f"{OME}_AFUA1G00020": "AFUA_1G00020",
        f"{OME}_AFUA2G00010": "AFUA_2G00010",
    }
    for new, (old, contig, _start, _end, _strand) in genes.items():
        assert starfish_feature_id(OME, old) == new
        assert contig in {c[0] for c in contigs.values()}
    # The two-exon minus-strand gene spans its outer CDS coordinates (1-based inclusive).
    assert genes[f"{OME}_AFUA1G00020"][2:] == ["110", "220", "-"]
    assert gff_rows[1][:7] == [f"{OME}_NC000001.1", "input-annotation", "mRNA", "110", "220", ".", "-"]
    assert inputs.ome2assembly.read_text() == f"{OME}\t{inputs.assembly.resolve()}\n"
    assert inputs.ome2gff.read_text() == f"{OME}\t{inputs.gff.resolve()}\n"


def test_genbank_is_authoritative_and_side_files_are_reported(tmp_path: Path) -> None:
    from Bio import SeqIO
    from Bio.Seq import Seq
    from Bio.SeqFeature import FeatureLocation, SeqFeature
    from Bio.SeqRecord import SeqRecord

    folder = _write_genome(tmp_path / SAMPLE)  # same assembly as FASTA + GFF3 next to it
    record = SeqRecord(Seq(_SEQUENCE), id="NC_000001.1", name="NC_000001", description="chr1")
    record.annotations["molecule_type"] = "DNA"
    record.features = [
        SeqFeature(FeatureLocation(9, 99, strand=1), type="CDS", qualifiers={"locus_tag": ["AFUA_1G00010"]})
    ]
    SeqIO.write([record], folder / f"{SAMPLE}.gbff", "genbank")

    genome = select_starfish_genome(folder)
    assert genome.genbank == (folder / f"{SAMPLE}.gbff").resolve()
    assert {p.name for p in genome.ignored} == {"genome.fna", "genome.gff3"}
    inputs = build_starfish_inputs(genome, tmp_path / "input", OME)
    assert (inputs.contigs, inputs.genes) == (1, 1)
    assert any("ignored next to the GenBank file" in note for note in inputs.notes)


def test_id_collisions_after_renaming_are_refused(tmp_path: Path) -> None:
    folder = tmp_path / SAMPLE
    folder.mkdir()
    (folder / "genome.fna").write_text(f">chr_1\n{_SEQUENCE}\n>chr1\n{_SEQUENCE}\n")
    with pytest.raises(StarfishPreconditionError, match="both become"):
        build_starfish_inputs(select_starfish_genome(folder), tmp_path / "input", OME)


# ------------------------------------------------------------------------------
# Pre-flight, assets and bootstrap (installation-time plumbing)
# ------------------------------------------------------------------------------


@pytest.mark.parametrize("missing", REQUIRED_STARFISH_BINARIES)
def test_preflight_requires_every_chain_binary(missing: str) -> None:
    def which(binary: str) -> str | None:
        return None if binary == missing else f"/usr/bin/{binary}"

    with patch("funsuite_bgc_np.setup_tools.shutil.which", side_effect=which):
        health = check_tool_health("starfish")
    assert health["ready"] is False
    assert health["binaries"][missing] is False
    assert any(f"starfish requires {missing} on PATH" in err for err in health["errors"])


@pytest.mark.parametrize("absent", ["cnef", "blastn"])
def test_out_of_scope_binaries_do_not_change_readiness(absent: str) -> None:
    def which(binary: str) -> str | None:
        return None if binary == absent else f"/usr/bin/{binary}"

    with patch("funsuite_bgc_np.setup_tools.shutil.which", side_effect=which):
        health = check_tool_health("starfish")
    assert health["ready"] is True
    assert absent not in health["binaries"]
    assert set(health["binaries"]) == set(REQUIRED_STARFISH_BINARIES)
    assert set(health["packages"]) == {"biopython"}
    assert health["assets"]["models_and_databases"] is True


def test_starfish_assets_dir_environment_override(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    custom_dir = tmp_path / "custom_starfish"
    monkeypatch.setenv("FUNSUITE_STARFISH_DIR", str(custom_dir))
    assert starfish_assets_dir() == custom_dir.resolve()


def _db_files(db: Path, contents: dict[str, bytes]) -> dict[str, str]:
    """Write ``contents`` into ``db`` and return the sha256 pins that match them."""
    import hashlib

    db.mkdir(parents=True, exist_ok=True)
    for name, data in contents.items():
        (db / name).write_bytes(data)
    return {name: hashlib.sha256(data).hexdigest() for name, data in contents.items()}


def test_package_ships_no_starfish_assets() -> None:
    # T65: the AGPL-3.0 db/ files come from the upstream clone at setup, never from the package.
    import funsuite_bgc_np

    assert not (Path(funsuite_bgc_np.__file__).parent / "data" / "starfish").exists()
    assert REQUIRED_STARFISH_ASSETS == ("YRsuperfams.p1-512.hmm", "YRsuperfamRefs.faa")
    assert set(STARFISH_ASSET_SHA256) == set(REQUIRED_STARFISH_ASSETS)
    assert STARFISH_ASSET_COMMIT.startswith("37a0544")
    assert all(len(digest) == 64 for digest in STARFISH_ASSET_SHA256.values())


def test_check_starfish_assets_returns_true_when_present(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _db_files(tmp_path / "db", {name: b"profile" for name in REQUIRED_STARFISH_ASSETS})
    monkeypatch.setenv("FUNSUITE_STARFISH_DIR", str(tmp_path))
    assert check_starfish_assets()


def test_check_starfish_assets_returns_false_when_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    empty_dir = tmp_path / "empty_starfish"
    empty_dir.mkdir()
    monkeypatch.setenv("FUNSUITE_STARFISH_DIR", str(empty_dir))
    assert not check_starfish_assets()


def test_verify_starfish_dependencies_raises_when_assets_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    empty_dir = tmp_path / "empty_starfish"
    empty_dir.mkdir()
    monkeypatch.setenv("FUNSUITE_STARFISH_DIR", str(empty_dir))
    with pytest.raises(
        RuntimeError,
        match="Rule: All downloads and configurations must occur during installation",
    ):
        verify_starfish_dependencies()


def test_verify_starfish_dependencies_names_missing_binaries() -> None:
    with (
        patch("funsuite_bgc_np.starfish.shutil.which", side_effect=lambda b: None if b == "metaeuk" else b),
        pytest.raises(RuntimeError, match=r"starfish requires metaeuk on PATH.*egluckthaler::starfish 1\.1\.0"),
    ):
        verify_starfish_dependencies()


# bootstrap_starfish clones the upstream repository into third_party/ when it is absent (network).
@pytest.mark.integration
def test_bootstrap_starfish_copies_assets(tmp_path: Path) -> None:
    target = tmp_path / "bootstrapped_starfish"
    out_dir = bootstrap_starfish(assets_dir=target)
    assert out_dir == target
    for name in REQUIRED_STARFISH_ASSETS:
        assert (target / "db" / name).is_file()


def test_bootstrap_starfish_no_longer_builds_cnefinder() -> None:
    import inspect

    import funsuite_bgc_np.starfish as starfish_module

    source = inspect.getsource(starfish_module.bootstrap_starfish)
    assert "CNEFinder" not in source and "cnef" not in source


def test_get_starfish_db_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    custom_assets = tmp_path / "custom_assets"
    monkeypatch.setenv("FUNSUITE_STARFISH_DIR", str(custom_assets))
    # Nothing installed yet: <root>/db, where setup copies the files (the pre-flight names it).
    assert get_starfish_db_dir() == custom_assets.resolve() / "db"

    # Profiles directly in the root.
    custom_assets.mkdir()
    (custom_assets / "YRsuperfams.p1-512.hmm").touch()
    assert get_starfish_db_dir() == custom_assets.resolve()

    # <root>/db wins when it holds them.
    managed_db = custom_assets / "db"
    managed_db.mkdir()
    (managed_db / "YRsuperfams.p1-512.hmm").touch()
    assert get_starfish_db_dir() == managed_db.resolve()


def _fake_clone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, contents: dict[str, bytes]) -> Path:
    """A ``third_party/starfish`` clone whose ``db/`` holds ``contents``; the pins follow it."""
    import funsuite_bgc_np.starfish as starfish_module
    from funsuite_bgc_np import tool_assets

    third_party = tmp_path / "third_party"
    pins = _db_files(third_party / "starfish" / "db", contents)
    monkeypatch.setattr(tool_assets, "third_party_dir", lambda: third_party)
    monkeypatch.setattr(starfish_module, "STARFISH_ASSET_SHA256", {n: pins[n] for n in REQUIRED_STARFISH_ASSETS})
    # T569: setup pins every file of db/ (the YR pair and the five other gene families), so the fake clone pins the files it holds that are pinned by name
    all_pins = {name: pins[name] for name in starfish_module.STARFISH_ALL_ASSETS if name in contents}
    monkeypatch.setattr(starfish_module, "STARFISH_ALL_ASSET_SHA256", all_pins)
    monkeypatch.setattr(starfish_module, "STARFISH_ALL_ASSETS", tuple(all_pins))
    return third_party / "starfish"


def test_bootstrap_starfish_copies_the_pinned_assets_from_the_clone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    contents = {name: f"upstream {name}".encode() for name in REQUIRED_STARFISH_ASSETS} | {"fre.hmm": b"fre"}
    _fake_clone(tmp_path, monkeypatch, contents)
    target = tmp_path / "assets"
    (target / "db").mkdir(parents=True)
    (target / "db" / "YRsuperfams.p1-512.hmm").write_bytes(b"an edited copy")  # replaced
    with patch("funsuite_bgc_np.starfish.run_installation") as clone:
        assert bootstrap_starfish(assets_dir=target) == target.resolve()
    clone.assert_not_called()  # the clone exists
    for name, data in contents.items():
        assert (target / "db" / name).read_bytes() == data
    assert starfish_asset_checksum_problems(target / "db") == []
    # T628: the README beside them is rewritten (an older one called the five accessory profiles unused and their reference proteins not bundled)
    readme = (target / "db" / "README.md").read_text(encoding="utf-8")
    assert all(name in readme for name in ("YRsuperfams.p1-512.hmm", "duf3723.hmm", "fre.hmm", "myb.hmm", "nlr.hmm", "plp.hmm", "plp.mycoDB.faa")) and "Gene Prediction always runs starfish on all six families" in readme
    assert "unused" not in readme and "not bundled" not in readme


def test_bootstrap_starfish_refuses_a_clone_with_other_assets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone = _fake_clone(tmp_path, monkeypatch, {name: b"x" for name in REQUIRED_STARFISH_ASSETS})
    (clone / "db" / "YRsuperfamRefs.faa").write_bytes(b"another release")
    target = tmp_path / "assets"
    with pytest.raises(RuntimeError, match="does not hold the pinned db/ assets") as excinfo:
        bootstrap_starfish(assets_dir=target)
    assert "YRsuperfamRefs.faa has sha256" in str(excinfo.value)
    assert not any((target / "db").iterdir())


def test_bootstrap_starfish_fails_when_the_clone_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from funsuite_bgc_np import tool_assets

    monkeypatch.setattr(tool_assets, "third_party_dir", lambda: tmp_path / "third_party")
    failure = subprocess.CalledProcessError(128, ["git", "clone"])
    with (
        patch("funsuite_bgc_np.starfish.run_installation", side_effect=failure),
        pytest.raises(RuntimeError, match="Could not clone the starfish repository") as excinfo,
    ):
        bootstrap_starfish(assets_dir=tmp_path / "assets")
    assert "names this directory" not in str(excinfo.value)  # the default clone place blames no variable


def test_the_starfish_clone_variable_names_where_setup_clones_and_is_strict(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """T131: the clone has its own override, so a relocated ``third_party/`` is not the only way to
    keep it elsewhere; a named directory holding other files fails, naming the variable, and is not
    swapped for ``third_party/starfish``."""
    from funsuite_bgc_np import tool_assets
    from funsuite_bgc_np.starfish import starfish_clone_dir

    third_party = tmp_path / "third_party"
    monkeypatch.setattr(tool_assets, "third_party_dir", lambda: third_party)
    assert starfish_clone_dir() == third_party / "starfish"

    named = tmp_path / "disk" / "starfish-clone"
    monkeypatch.setenv("FUNSUITE_STARFISH_CLONE_DIR", str(named))
    assert starfish_clone_dir() == named.resolve()

    # Missing: setup clones into it (its parent is made), never into third_party/starfish.
    failure = subprocess.CalledProcessError(128, ["git", "clone"])
    with (
        patch("funsuite_bgc_np.starfish.run_installation", side_effect=failure) as clone,
        pytest.raises(RuntimeError, match="Could not clone the starfish repository") as excinfo,
    ):
        bootstrap_starfish(assets_dir=tmp_path / "assets")
    assert clone.call_args.args[0][-1] == str(named.resolve())
    assert named.parent.is_dir() and not third_party.exists()
    assert "FUNSUITE_STARFISH_CLONE_DIR names this directory" in str(excinfo.value)

    # Present with other files: refused, naming the variable.
    named.mkdir()
    with pytest.raises(RuntimeError, match="does not hold the pinned db/ assets") as excinfo:
        bootstrap_starfish(assets_dir=tmp_path / "assets")
    assert "FUNSUITE_STARFISH_CLONE_DIR names this directory" in str(excinfo.value)


def test_prepare_starfish(tmp_path: Path) -> None:
    with patch("funsuite_bgc_np.starfish.shutil.which", side_effect=lambda b: f"/opt/sf/bin/{b}"):
        prepare_starfish()
        reporter = PipelineReporter(tmp_path)
        prepare_starfish(reporter=reporter)


@pytest.mark.integration
def test_pinned_checksums_match_the_upstream_clone() -> None:
    upstream_db = REPO_ROOT / "third_party" / "starfish" / "db"
    if not upstream_db.is_dir():
        pytest.skip("third_party/starfish clone not present (run `funsuite bootstrap-starfish`)")
    assert starfish_asset_checksum_problems(upstream_db) == []


def test_starfish_tool_registry() -> None:
    tool = registry.get("starfish")
    assert isinstance(tool, StarfishTool)
    assert tool.name == "starfish"
    assert tool.step == "bgc_mining"
    assert tool.step_name == "BGC Identification"
    assert "no element boundaries" in tool.description
    assert "disabled" not in tool.description
    with patch("funsuite_bgc_np.starfish.shutil.which", side_effect=lambda b: f"/opt/sf/bin/{b}"):
        assert tool.check_dependencies() is True


def test_heuristic_engine_removed() -> None:
    import funsuite_bgc_np.starfish as starfish_module

    removed = (
        "predict_starships",
        "detect_starship_captains",
        "detect_accessory_genes",
        "detect_flanking_repeats",
        "classify_biosynthetic_cargo",
        "export_starship_clusters",
        "parse_genome_inputs",
        "is_starfish_complete",
        "BIOSYNTHETIC_KEYWORDS",
        "CDSAnnotation",
        "GenomeData",
        "StarshipCaptain",
        "StarshipAccessory",
        "StarshipRepeat",
        "StarshipElement",
    )
    for name in removed:
        assert not hasattr(starfish_module, name), name
        assert name not in starfish_module.__all__, name

    # The shell performs no HMM search or sequence handling of its own.
    source = Path(starfish_module.__file__).read_text(encoding="utf-8")
    assert "import pyhmmer" not in source
    assert "from Bio" not in source


# ------------------------------------------------------------------------------
# Toolkit env: FUNSUITE_STARFISH_ENV (T79)
# ------------------------------------------------------------------------------


def _toolkit(root: Path, binaries: Sequence[str] = REQUIRED_STARFISH_BINARIES) -> Path:
    """A conda-like prefix whose ``bin/`` holds executable stubs of ``binaries``."""
    bin_dir = root / "bin"
    bin_dir.mkdir(parents=True)
    for binary in binaries:
        stub = bin_dir / binary
        stub.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        stub.chmod(0o755)
    return root


def _empty_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """PATH reduced to one empty directory: nothing of the chain can come from it."""
    empty = tmp_path / "empty_path"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    return empty


@pytest.mark.parametrize("point_at", ["prefix", "bin"])
def test_toolkit_env_alone_passes_preflight_and_leads_every_chain_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, point_at: str
) -> None:
    bin_dir = _toolkit(tmp_path / "env") / "bin"
    empty = _empty_path(tmp_path, monkeypatch)
    monkeypatch.setenv(STARFISH_ENV_VAR, str(bin_dir.parent if point_at == "prefix" else bin_dir))
    assert starfish_toolkit_bin() == bin_dir

    fake = FakeChain()
    genome = _write_genome(tmp_path / "genomes" / SAMPLE)
    with _fake_commands(fake):
        out = run_starfish(genome, output_dir=tmp_path / "results")

    assert [cmd[1] if cmd[0] == "starfish" else cmd[0] for cmd, _ in fake.chain] == [
        "annotate",
        "consolidate",
        "sketch",
        "hmmsearch",
    ]
    # annotate calls metaeuk/hmmsearch/bedtools by name and bin/starfish is
    # `#!/usr/bin/env perl`: the toolkit bin/ comes first for the chain and the probes alike.
    for cmd, kwargs in fake.calls:
        assert kwargs["env"]["PATH"].split(os.pathsep) == [str(bin_dir), str(empty)], cmd
    manifest = load_starfish_manifest(out)
    assert manifest["toolkit"] == {"source": STARFISH_ENV_VAR, "bin": str(bin_dir)}
    assert manifest["tool_version"]["executables"] == {
        binary: str(bin_dir / binary) for binary in REQUIRED_STARFISH_BINARIES
    }
    assert manifest["tool_version"]["starfish"] == "1.1.0"


@pytest.mark.parametrize("toolkit", ["empty", "partial"])
def test_toolkit_env_without_the_binaries_fails_and_names_the_variable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, toolkit: str
) -> None:
    present = ("starfish", "metaeuk") if toolkit == "partial" else ()
    if toolkit == "empty":
        named = tmp_path / "env"
        named.mkdir()
    else:
        named = _toolkit(tmp_path / "env", present) / "bin"
    missing = [binary for binary in REQUIRED_STARFISH_BINARIES if binary not in present]
    # The four binaries on PATH are no fallback: the variable names the only toolkit.
    monkeypatch.setenv("PATH", str(_toolkit(tmp_path / "host") / "bin"))
    monkeypatch.setenv(STARFISH_ENV_VAR, str(tmp_path / "env"))

    fake = FakeChain()
    genome = _write_genome(tmp_path / "genomes" / SAMPLE)
    with (
        _fake_commands(fake),
        pytest.raises(RuntimeError) as excinfo,
    ):
        run_starfish(genome, output_dir=tmp_path / "results")
    assert str(excinfo.value).startswith(
        f"{STARFISH_ENV_VAR} names {named}, which lacks {', '.join(missing)}."
    )
    assert "workflow/envs/starfish_toolkit.yaml" in str(excinfo.value)
    assert fake.calls == []
    assert not (tmp_path / "results").exists()

    health = check_tool_health("starfish")
    assert health["ready"] is False
    assert health["binaries"] == {b: b in present for b in REQUIRED_STARFISH_BINARIES}
    assert any(err.startswith(f"{STARFISH_ENV_VAR} names {named}") for err in health["errors"])


def test_health_is_ready_from_the_toolkit_env_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _empty_path(tmp_path, monkeypatch)
    monkeypatch.setenv(STARFISH_ENV_VAR, str(_toolkit(tmp_path / "env")))
    health = check_tool_health("starfish")
    assert health["ready"] is True, health["errors"]
    assert health["binaries"] == dict.fromkeys(REQUIRED_STARFISH_BINARIES, True)
    prepare_starfish()  # the CLI/web pre-flight agrees


def test_setup_creates_the_toolkit_helper_env_and_verifies_starfish_here() -> None:
    toolkit = TOOL_ENVS["starfish_toolkit"]
    # The package on Linux; on macOS, where it has no build, its recipe replayed (same env name).
    spec_file = (
        "workflow/envs/starfish_toolkit_macos.yaml"
        if sys.platform == "darwin"
        else "workflow/envs/starfish_toolkit.yaml"
    )
    assert (toolkit.file, toolkit.name, toolkit.variable) == (
        spec_file,
        "funsuite-starfish-toolkit",
        "FUNSUITE_STARFISH_ENV",
    )
    assert toolkit.carries_funsuite is False and toolkit.variable_names_bin is False
    step = SETUP_STEP_BY_TOOL["starfish"]
    assert step.helpers == ("starfish_toolkit",) and step.env is None
    # The wrapper runs in the root env: `funsuite setup` checks it there, with the variable it set.
    with patch("funsuite_bgc_np.setup_tools.check_tool_health", return_value={"ready": True}) as here:
        assert verify_tool(step) == {"ready": True}
    here.assert_called_once_with("starfish")
    # A toolkit env that could not be created is the reason, not a probe.
    health = verify_tool(step, {"starfish_toolkit": "conda env 'funsuite-starfish-toolkit' could not be created"})
    assert health["ready"] is False and "could not be created" in health["errors"][0]


def test_toolkit_env_file_holds_the_package_recipe_with_the_latest_metaeuk_hmmer_and_bedtools() -> None:
    """T569 (U28): the published package pins metaeuk 6.a5d39d9, hmmer 3.3.2 and bedtools 2.30.0 exactly, so the Linux toolkit replays its recipe
    (as macOS always did) with metaeuk 7.bba0d80, hmmer 3.4 and bedtools 2.31.1; the chain ran with them (tests/fixtures/starfish README)."""
    import yaml

    spec = yaml.safe_load((REPO_ROOT / "workflow" / "envs" / "starfish_toolkit.yaml").read_text())
    assert spec["name"] == "funsuite-starfish-toolkit"
    assert spec["channels"] == ["conda-forge", "bioconda"]
    deps = spec["dependencies"]
    # No pip section, no funsuite package (python 3.8 cannot hold it), and not the package whose exact pins forbid the latest.
    assert all(isinstance(dep, str) for dep in deps) and not any(dep.startswith("starfish") for dep in deps)
    assert {"metaeuk=7.bba0d80", "hmmer=3.4", "bedtools=2.31.1", "python=3.8"} <= set(deps)
    assert not any(dep in deps for dep in ("metaeuk=6.a5d39d9", "hmmer=3.3.2", "bedtools=2.30.0"))
    assert (REPO_ROOT / "workflow" / "envs" / "starfish_toolkit.post-deploy.sh").is_file()
    definition = (REPO_ROOT / "workflow" / "containers" / "starfish.def").read_text()
    environment = definition.split("%environment", 1)[1].split("%labels", 1)[0]
    assert "export FUNSUITE_STARFISH_ENV=/opt/conda/envs/starfish" in environment


def test_toolkit_versions_constant_equals_the_spec_the_macos_spec_and_the_image() -> None:
    """T583: one toolkit. The constant the image probe enforces equals the pins of both specs, and the image is built from the
    host's spec and post-deploy script (no second recipe), so the image and the host cannot drift (board decision 65, U28)."""
    import yaml

    from funsuite_bgc_np.starfish import STARFISH_TOOLKIT_VERSIONS, STARFISH_VERSION_PROBES

    assert set(STARFISH_TOOLKIT_VERSIONS) == set(STARFISH_VERSION_PROBES) == {"starfish", "metaeuk", "hmmsearch", "bedtools"}
    for name in ("starfish_toolkit.yaml", "starfish_toolkit_macos.yaml"):
        deps = set(yaml.safe_load((REPO_ROOT / "workflow" / "envs" / name).read_text())["dependencies"])
        assert {
            f"metaeuk={STARFISH_TOOLKIT_VERSIONS['metaeuk']}",
            f"hmmer={STARFISH_TOOLKIT_VERSIONS['hmmsearch']}",
            f"bedtools={STARFISH_TOOLKIT_VERSIONS['bedtools']}",
        } <= deps
    post_deploy = (REPO_ROOT / "workflow" / "envs" / "starfish_toolkit.post-deploy.sh").read_text()
    assert f"starfish version {STARFISH_TOOLKIT_VERSIONS['starfish']}" in post_deploy
    definition = (REPO_ROOT / "workflow" / "containers" / "starfish.def").read_text()
    files = definition.split("\n%files\n", 1)[1].split("\n%post\n", 1)[0]
    assert "workflow/envs/starfish_toolkit.yaml " in files and "workflow/envs/starfish_toolkit.post-deploy.sh " in files
    post = definition.split("\n%post\n", 1)[1].split("\n%environment\n", 1)[0]
    assert "conda env create" in post and "starfish_toolkit.yaml" in post and "starfish_toolkit.post-deploy.sh" in post
    # The package pins the older three exactly: the image never installs it.
    assert not any(
        "starfish=1.1.0" in line or "-c egluckthaler" in line for line in post.splitlines() if not line.lstrip().startswith("#")
    )
    for label, tool in (("Toolkit_MetaEuk", "metaeuk"), ("Toolkit_HMMER", "hmmsearch"), ("Toolkit_bedtools", "bedtools")):
        assert f"{label} {STARFISH_TOOLKIT_VERSIONS[tool]}" in definition


def test_rule_adapter_passes_the_variable_through_its_path_rebuild(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The rule's adapter rebuilds PATH from the rule env, which drops the toolkit; the
    # variable survives, and `funsuite starfish` puts the toolkit bin/ back in front.
    monkeypatch.setenv(STARFISH_ENV_VAR, "/opt/conda/envs/starfish")
    captured: dict[str, Any] = {}

    def fake_run(cmd: list[str], **kwargs: Any) -> int:
        captured.update(cmd=cmd, env=kwargs["env"])
        return 0

    with patch("adapters.base.run_logged_command", side_effect=fake_run):
        StarfishAdapter().run(Path("data/genomes") / SAMPLE, tmp_path / SAMPLE / "starfish")
    assert captured["cmd"][:2] == ["funsuite", "starfish"]
    assert captured["env"][STARFISH_ENV_VAR] == "/opt/conda/envs/starfish"
    assert "/opt/conda/envs/starfish" not in captured["env"]["PATH"]


# ------------------------------------------------------------------------------
# The real chain (Linux x86-64 with egluckthaler::starfish 1.1.0 in FUNSUITE_STARFISH_ENV or on PATH)
# ------------------------------------------------------------------------------


@pytest.mark.integration
def test_real_starfish_chain_on_a_small_genome(tmp_path: Path) -> None:
    missing = [b for b, path in find_starfish_binaries().items() if path is None]
    if missing:
        where = starfish_toolkit_bin() or "PATH"
        pytest.skip(
            f"not in {where}: {', '.join(missing)} (egluckthaler::starfish 1.1.0, linux-64 only)"
        )
    genome = REPO_ROOT / "data" / "genomes" / "NC_007194.1"
    if not genome.is_dir():
        pytest.skip("data/genomes/NC_007194.1 is not present")
    out = run_starfish(genome, output_dir=tmp_path / "results", threads=4)
    manifest = load_starfish_manifest(out)
    assert manifest is not None
    assert manifest["scope"] == "single-genome"
    assert manifest["commands"][0]["step"] == "annotate"
    for command in manifest["commands"]:
        assert not set(command["argv"]) & set(STARFISH_NEVER_RUN)
    if manifest["candidate_captains"]:
        assert (out / manifest["outputs"]["sketch_bed"]).is_file()
        assert (out / manifest["outputs"]["family_tblout"]).is_file()
