"""starfish: candidate Starship captains in one genome, via the upstream Gene Finder chain.

Upstream tool: ``starfish`` (Gluck-Thaler & Vogan, *Nucleic Acids Research* 2024,
52(10):5496–5513, DOI 10.1093/nar/gkae327; https://github.com/egluckthaler/starfish;
AGPL-3.0). The conda package ``egluckthaler::starfish`` 1.1.0 (linux-64, python 3.8) provides
``starfish`` and pins ``metaeuk``, ``hmmer`` and ``bedtools`` exactly. FunSuite never installs it
into its own environments: it lives in the helper env ``workflow/envs/starfish_toolkit.yaml`` or
in the image of ``workflow/containers/starfish.def``.

**The toolkit is the latest MetaEuk, HMMER and bedtools (T569, board decision 65, U28: "try to
use the latest version always, step 0 and 1"):** MetaEuk 7.bba0d80, HMMER 3.4 and bedtools 2.31.1,
for Gene Prediction (which runs the same chain on a Starship, see
``gene_prediction/starfish_families.py``) and for BGC Mining. The package pins the older three
(6.a5d39d9, 3.3.2, 2.30.0) exactly, so on every platform the helper env installs the package's
other run requirements with the latest three, and a post-deploy script replays the package
recipe's ``build.sh`` on the commit it packages (``37a0544``): ``starfish_toolkit.yaml`` and
``starfish_toolkit.post-deploy.sh`` on Linux, ``starfish_toolkit_macos.yaml`` and
``starfish_toolkit_macos.post-deploy.sh`` on macOS (osx-64 builds, Rosetta 2 on Apple silicon).
**Measured on 2026-10-30 (macOS, osx-64 under Rosetta 2):** with the latest three the chain ran on
*A. fumigatus* Af293 with its gene models and from the FASTA alone and gave the 15 candidate
captains of ``tests/fixtures/starfish`` with the same names, coordinates, origins, families and
E-values (``annotate``'s ``.filt*`` files and ``sketch``'s BED are identical, up to the line order Perl's hash
order gives; one family bit score differs by 0.1: HMMER 3.4), and on the Starbase Starship SSB000002.1 (MetaEuk 6 and 7 write
byte-identical ``.filt.fas`` and ``.filt.gff``). So the fallback to MetaEuk 6.a5d39d9 that U28
allows is not needed here; if the chain ever fails with the latest, both steps go back to it
(never mixed). Linux (T583, 2026-10-30, a linux/amd64 container): the spec and its post-deploy
script built the toolkit, in the Apptainer image too (``workflow/containers/starfish.def`` builds it from the
same spec), and the chain inside the image gave the same 15 captains as the fixture;
``setup_tools.check_image_health`` refuses an image whose versions are not :data:`STARFISH_TOOLKIT_VERSIONS`.

Toolkit lookup (T79): ``FUNSUITE_STARFISH_ENV`` names that env's prefix or its ``bin/``. When
it is set, the four binaries must all be there (``PATH`` is not searched, so no other
``hmmsearch`` or ``bedtools`` can stand in for the package's pins) and every chain command
runs with that ``bin/`` first on ``PATH``: ``annotate`` calls ``metaeuk``, ``hmmsearch`` and
``bedtools`` by name (``main/annotate:85``) and ``bin/starfish`` is ``#!/usr/bin/env perl``.
Unset, the binaries are looked up on ``PATH``. The variable is what lets the
``starfish_mining`` rule reach the toolkit: its adapter rebuilds ``PATH`` from the rule env.

**Verified in a linux/amd64 container** (Rosetta-emulated on the macOS/arm64 development host;
no native Linux host yet). The command lines, file names and failure modes come from the
upstream source (clone ``37a0544``) and the step-by-step tutorial (wiki commit ``1bc06f1``).
On 2026-09-24 the chain ran with the 1.1.0 package (metaeuk 6.a5d39d9, HMMER 3.3.2, bedtools
2.30.0, the versions the fixture's manifests record) on *A. fumigatus* Af293, once with its gene
models and once from the FASTA alone (``tests/fixtures/starfish``, T31). Every flag was accepted, ``sketch`` accepted annotate's
``.filt.gff`` and every version probe answered. The same day the ``starfish_mining`` rule ran
the chain through ``FUNSUITE_STARFISH_ENV`` in the same kind of container (T79; 15 candidate
captains, as before). The unit tests mock ``run_process``.

Scope: one genome (board decision 7, 2026-09-24). FunSuite has no comparison genomes, and
starfish delimits a *Starship* by finding the same site empty in another genome (``insert``
skips the captain's own genome, ``main/insert:1455-1458``). So only the per-genome steps run:

* **Find** candidate captains: tyrosine-recombinase (YR) genes that metaeuk predicts and the
  starfish YR profile HMMs confirm (``annotate`` → ``consolidate``), grouped by ``sketch``
  into neighbourhoods of genes within ``sketch_merge_bp`` of each other.
* **Classify** them by family: the tutorial's ``hmmsearch`` against the 14 profiles of
  ``YRsuperfams.p1-512.hmm``. The best hit is picked by the parser (T31), not here.
* **Delimit**: nothing. The commands in :data:`STARFISH_NEVER_RUN` compare genomes and are
  never run, so element boundaries stay ``null``. A candidate captain is not proof that an
  element exists (starfish calls a captain without one "unaffiliated"), and a neighbourhood
  is not an element.

Command chain, run from ``results/<sample>/starfish/`` (``{ome}`` = genomeID, ``{db}`` =
:func:`get_starfish_db_dir`)::

    starfish annotate -T {threads} -x {ome}_tyr -a input/ome2assembly.txt -g input/ome2gff.txt
        -p {db}/YRsuperfams.p1-512.hmm -P {db}/YRsuperfamRefs.faa -i tyr -o geneFinder/
    starfish consolidate -o ./ -g input/{ome}.gff3 -G geneFinder/{ome}_tyr.filt_intersect.gff
    starfish sketch -m {sketch_merge_bp} -q geneFinder/{ome}_tyr.filt_intersect.ids
        -g input/ome2consolidatedGFF.txt -i s -x {ome} -o geneFinder/
    hmmsearch --noali --notextw -E 0.001 --max --cpu {threads}
        --tblout geneFinder/{ome}_tyr_vs_YRsuperfams.out {db}/YRsuperfams.p1-512.hmm
        geneFinder/{ome}_tyr.filt_intersect.fas

``annotate`` writes ``.filt_intersect.*`` only when a GFF was given and at least one YR gene
overlapped an existing gene model (``main/annotate:235-240``), ``.filt.*`` otherwise; the
chain uses whichever set exists. A genome without gene models runs ``annotate`` without
``-g``, skips ``consolidate`` and hands ``.filt.gff`` to ``sketch``. With zero candidate
captains ``sketch`` and ``hmmsearch`` are skipped: ``sketch`` stops on a GFF without ``mRNA``
features (``lib/Fishtank/Utils.pm:74``) and ``hmmsearch`` would get an empty FASTA.

``bin/starfish`` runs each subcommand through Perl ``system()`` and discards its status
(``bin/starfish:142-153``), so a subcommand that dies still exits 0. Besides ``check=True``,
every starfish step must therefore print its closing ``[<date>] done`` line (``annotate:253``,
``consolidate:141``, ``sketch:168``) and leave its outputs, or the run fails. ``bin/starfish``
also re-joins its arguments with spaces into a shell command (``bin/starfish:75``), so the
output and database paths must be free of whitespace and shell metacharacters.

The run manifest :data:`STARFISH_MANIFEST` is written last, only after every command
succeeded; :meth:`StarfishTool.is_complete` is true only when it exists.

Assets: the chain reads two files of the upstream ``db/`` directory,
:data:`REQUIRED_STARFISH_ASSETS`. FunSuite does not ship them (they are AGPL-3.0, T65):
``funsuite setup`` clones the upstream repository into :func:`starfish_clone_dir`
(``third_party/starfish``, or ``FUNSUITE_STARFISH_CLONE_DIR``) and copies them
into :func:`starfish_assets_dir` ``/db``, refusing any copy whose sha256 is not the one of clone
``37a0544`` (:data:`STARFISH_ASSET_SHA256`).

Mandatory Rule: all downloads and configurations occur during installation and NOT during
initialization or pipeline execution.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .base import BaseTool, registry, resolve_tool_output_dir
from .results_layout import sample_root_of
from .pipeline_steps import BGC_MINING
from .consolidation.genome_io import (
    FASTA_EXTS,
    GENBANK_EXTS,
    GFF_EXTS,
    GenomeSources,
    load_or_synthesize_genome_records,
)
from .consolidation.models import upstream_method
from .defaults import resolve_cpus
from .reporting import PipelineReporter, TimeLimit, ToolTimeoutError, run_installation, run_process
from .toolchain import write_tool_record
from .tool_assets import HOME, asset_root_hint, tool_asset_root
from .tool_envs import env_bin_dir

logger = logging.getLogger(__name__)

UPSTREAM_STARFISH_REPO = "https://github.com/egluckthaler/starfish.git"
STARFISH_CITATION = (
    "Gluck-Thaler E, Vogan AA (2024) Systematic identification of cargo-mobilizing genetic "
    "elements reveals new dimensions of eukaryotic diversity. Nucleic Acids Research "
    "52(10):5496-5513. doi:10.1093/nar/gkae327"
)

STARFISH_YR_HMM = "YRsuperfams.p1-512.hmm"
STARFISH_YR_REFS = "YRsuperfamRefs.faa"
#: Assets BGC Mining's chain reads (``annotate -p/-P`` and the family ``hmmsearch``): the YR profiles and references. The
#: other files of the upstream ``db/`` (the duf3723, fre, myb, nlr and plp profiles and references) are Gene Prediction's
#: (:data:`STARFISH_FAMILY_ASSETS`, T569): ``funsuite setup`` copies them all and pins them all.
REQUIRED_STARFISH_ASSETS: tuple[str, ...] = (STARFISH_YR_HMM, STARFISH_YR_REFS)
#: Upstream commit whose ``db/`` files the pins below were taken from (release 1.1.0; also the
#: commit the ``egluckthaler::starfish`` 1.1.0 package builds, and upstream HEAD on 2026-09-29).
STARFISH_ASSET_COMMIT = "37a05449a97a1bdf512d4fafe8342df1d5340bbb"
#: sha256 of the required assets at :data:`STARFISH_ASSET_COMMIT` (checked 2026-09-29 against
#: ``https://raw.githubusercontent.com/egluckthaler/starfish/<commit>/db/<file>``, T65).
STARFISH_ASSET_SHA256: dict[str, str] = {
    STARFISH_YR_HMM: "f8758619946a4e61ff3582cc0de85dc7d651021a21450e2a452950a48574e991",
    STARFISH_YR_REFS: "6f9c334f9c327cc7da7344e7ef2d1df02802015a50f2b69c195b5bcd3bbff7c6",
}
#: The profile HMM and reference proteins of each of starfish's five other gene families (``db/`` of clone ``37a0544``; the
#: user's decision of 2026-10-29 that all six families are well predicted in Gene Prediction, T568 S5, T569): DUF3723, the ferric
#: reductase (FRE), the Myb DNA-binding domain (the MYB reference set is the SRG file), the NACHT/HET NLRs and the patatin-like
#: phospholipases. ``annotate -p`` takes the HMM and ``-P`` the proteins. sha256 taken from the clone on 2026-10-30 (the two
#: YR files above are the ones pinned since T65).
STARFISH_FAMILY_ASSET_SHA256: dict[str, str] = {
    "duf3723.hmm": "54fae6b742a2daec7bd84c02e09a515457be1569bcf7e14f9bc1cff94b3d8059",
    "duf3723.mycoDB.faa": "850411ade54957c77e03c2683f28c61b8485b8be92b5706e804505ceb5bc6bbe",
    "fre.hmm": "3ace936ef05d838a84e4d4641dc94d37cc35d65838b6b12b865888df307acf0f",
    "fre.mycoDB.faa": "3d249a394a8c15ccf9a1485b646d82aa058c12e003abd0538cbdffad08a4501c",
    "myb.hmm": "6f13f3ea2db4117cdeb8416a93fde3e9e93e14a20ea84a6636601c50afb7f777",
    "myb.SRG.fa": "aea2496acf0329685fe66dc8c58a6128de02fc3c382c6f297d103cc4fa7b8f85",
    "nlr.hmm": "a192b1558ead98d587767120b3ae22d31d5d50c6cf2d9cf471e72c819d05539b",
    "nlr.mycoDB.faa": "b45cef08ba06f37c6d8ba605e7e21c115f96a1ef3e670163ae65f8d5ec401eb8",
    "plp.hmm": "e6c31da82267365a13fb81a2bc060fb24ddf7996312267391e9a53dd056af411",
    "plp.mycoDB.faa": "2feb0ae68b2b8b5a5a9c5b0f49df46ddee573e539107648e4e57adeeaaace9e3",
}
#: The five families' files, and every file ``funsuite setup`` pins (the YR pair and these).
STARFISH_FAMILY_ASSETS: tuple[str, ...] = tuple(STARFISH_FAMILY_ASSET_SHA256)
STARFISH_ALL_ASSET_SHA256: dict[str, str] = {**STARFISH_ASSET_SHA256, **STARFISH_FAMILY_ASSET_SHA256}
STARFISH_ALL_ASSETS: tuple[str, ...] = tuple(STARFISH_ALL_ASSET_SHA256)
#: The dispatcher plus the binaries ``annotate`` checks for (``main/annotate:85``).
REQUIRED_STARFISH_BINARIES: tuple[str, ...] = ("starfish", "metaeuk", "hmmsearch", "bedtools")
#: What the toolkit holds, by binary (T569, T583; board decision 65, U28): starfish 1.1.0's own scripts, MetaEuk 7.bba0d80, HMMER 3.4 and
#: bedtools 2.31.1, as ``workflow/envs/starfish_toolkit.yaml`` pins them (a test keeps the two equal). The Apptainer image carries the same
#: (``workflow/containers/starfish.def`` builds it from that spec) and ``setup_tools.check_image_health`` refuses a different version, so a
#: run never mixes the image with another toolkit.
STARFISH_TOOLKIT_VERSIONS: dict[str, str] = {
    "starfish": "1.1.0",
    "metaeuk": "7.bba0d80",
    "hmmsearch": "3.4",
    "bedtools": "2.31.1",
}
#: How each binary of :data:`STARFISH_TOOLKIT_VERSIONS` says its version: the arguments and the pattern whose group is the version, read in the
#: text of the first lines the program prints (what :func:`starfish_tool_versions` probes; the image probe reads the same).
STARFISH_VERSION_PROBES: dict[str, tuple[tuple[str, ...], str]] = {
    "starfish": (("version",), r"starfish version (\S+)"),
    "metaeuk": (("version",), r"^\s*(\d\S*)"),
    "hmmsearch": (("-h",), r"#\s*HMMER\s+(\S+)"),
    "bedtools": (("--version",), r"bedtools v?(\S+)"),
}
#: Helper env holding the published package (T79), and the variable naming its prefix or ``bin/``.
STARFISH_TOOLKIT_ENV_FILE = "workflow/envs/starfish_toolkit.yaml"
#: The same env on macOS, where the package has no build: its recipe replayed at env creation.
STARFISH_TOOLKIT_MACOS_ENV_FILE = "workflow/envs/starfish_toolkit_macos.yaml"
STARFISH_TOOLKIT_ENV_NAME = "funsuite-starfish-toolkit"
STARFISH_ENV_VAR = "FUNSUITE_STARFISH_ENV"

#: The only starfish subcommands this wrapper runs.
STARFISH_CHAIN_COMMANDS: tuple[str, ...] = ("annotate", "consolidate", "sketch")
#: Commands that compare genomes or build what only a comparison needs: never run, exposed
#: or imitated (element finder, region finder, similarity/grouping, visualisation, the BLAST
#: database of ``insert``, navis clustering of captains).
STARFISH_NEVER_RUN: tuple[str, ...] = (
    "insert",
    "flank",
    "summarize",
    "extend",
    "dereplicate",
    "dereplicate-hood",
    "sim",
    "group",
    "cargo",
    "pair-viz",
    "locus-viz",
    "genome-viz",
    "makeblastdb",
    "easy-cluster",
)

STARFISH_SCOPE = "single-genome"
STARFISH_ELEMENT_FINDER_NOTE = (
    "not run: starfish delimits elements from empty insertion sites in other genomes; "
    "FunSuite has one genome"
)
#: ``starfish`` separator between genomeID and featureID. The Manual forbids ``:``, ``;``, ``|``.
STARFISH_SEPARATOR = "_"
#: ``annotate -i``: tag of the predicted YR genes (``<genomeID>_tyr<N>``) and of ``-x``.
STARFISH_GENE_TAG = "tyr"
#: ``sketch -i``: neighbourhood tag (``<genomeID>_s<NNNNN>``), as in the tutorial.
STARFISH_NEIGHBOURHOOD_TAG = "s"
#: ``sketch -m`` of the tutorial, in bp.
STARFISH_DEFAULT_SKETCH_MERGE_BP = 10000
#: Options of the family ``hmmsearch`` before ``--cpu`` (tutorial, wiki commit ``1bc06f1``).
STARFISH_FAMILY_HMMSEARCH_OPTIONS: tuple[str, ...] = ("--noali", "--notextw", "-E", "0.001", "--max")

STARFISH_MANIFEST = "funsuite_starfish_run.json"
STARFISH_INPUT_DIR = "input"
STARFISH_GENE_FINDER_DIR = "geneFinder"
STARFISH_LOG = "starfish.log"

#: Qualifiers naming a gene model, in order of preference (same rule as CASSIS/SMIPS).
_GENE_ID_QUALIFIERS: tuple[str, ...] = ("locus_tag", "gene", "ID", "Name", "protein_id")
#: Removed from contig and gene names: the separator, plus what ``starfish format`` strips
#: (Manual § format: ``:`` is reserved by ``annotate``, ``;`` and ``|`` break GFF parsing and
#: system calls), plus whitespace, which ends a FASTA ID.
_FEATURE_ID_DROP = re.compile(r"[_:;|\s]")
#: Characters a path may hold when ``bin/starfish`` re-joins it into a shell command.
_SHELL_SAFE_PATH = re.compile(r"^[A-Za-z0-9_./+@=,-]+$")
#: Closing line of ``annotate``, ``consolidate`` and ``sketch``: ``[<localtime>] done``.
_STARFISH_DONE = re.compile(r"^\[[^\]]*\] done\s*$", re.MULTILINE)
#: What ``annotate`` prints when ``hmmsearch`` cannot read the MetaEuk FASTA (``main/annotate:167``).
_ANNOTATE_HMMSEARCH_DIED = "could not execute hmmsearch on commandline"

__all__ = [
    "REQUIRED_STARFISH_ASSETS",
    "REQUIRED_STARFISH_BINARIES",
    "STARFISH_ALL_ASSETS",
    "STARFISH_ALL_ASSET_SHA256",
    "STARFISH_ASSET_COMMIT",
    "STARFISH_ASSET_SHA256",
    "STARFISH_CHAIN_COMMANDS",
    "STARFISH_DEFAULT_SKETCH_MERGE_BP",
    "STARFISH_ELEMENT_FINDER_NOTE",
    "STARFISH_ENV_VAR",
    "STARFISH_FAMILY_ASSETS",
    "STARFISH_FAMILY_ASSET_SHA256",
    "STARFISH_FAMILY_HMMSEARCH_OPTIONS",
    "STARFISH_MANIFEST",
    "STARFISH_NEVER_RUN",
    "STARFISH_SCOPE",
    "STARFISH_TOOLKIT_ENV_FILE",
    "STARFISH_TOOLKIT_ENV_NAME",
    "STARFISH_TOOLKIT_MACOS_ENV_FILE",
    "STARFISH_TOOLKIT_VERSIONS",
    "STARFISH_VERSION_PROBES",
    "StarfishCommandError",
    "StarfishGenome",
    "StarfishInputs",
    "StarfishNoYrGeneError",
    "StarfishPreconditionError",
    "StarfishTool",
    "bootstrap_starfish",
    "build_starfish_inputs",
    "chain_environment",
    "check_starfish_assets",
    "clear_previous_run",
    "find_starfish_binaries",
    "get_starfish_db_dir",
    "is_starfish_run_complete",
    "load_starfish_manifest",
    "prepare_starfish",
    "require_shell_safe",
    "run_chain_step",
    "run_starfish",
    "select_starfish_genome",
    "starfish_asset_checksum_problems",
    "starfish_assets_dir",
    "starfish_binaries_problem",
    "starfish_clone_dir",
    "starfish_feature_id",
    "starfish_genome_id",
    "starfish_options_from_kwargs",
    "starfish_tool_versions",
    "starfish_toolkit_bin",
    "validate_sketch_merge_bp",
    "verify_starfish_dependencies",
    "write_table",
]


class StarfishPreconditionError(ValueError):
    """The input cannot go through the single-genome chain (FunSuite-side check)."""


class StarfishNoYrGeneError(RuntimeError):
    """``starfish annotate`` stopped because MetaEuk predicted no YR-like gene in the genome.

    Upstream ``annotate`` then runs ``hmmsearch`` on the empty ``<prefix>.fas`` and dies
    (``main/annotate:167``), and ``bin/starfish`` still exits 0. It is a valid answer, not a
    failure: the genome has no candidate captain (T30: "zero YR genes is a valid result").
    """


class StarfishCommandError(subprocess.CalledProcessError):
    """A chain command exited non-zero; ``log`` holds its stdout and stderr."""

    def __init__(self, returncode: int, cmd: Sequence[str], log: Path) -> None:
        super().__init__(returncode, list(cmd))
        self.log = log
        self.log_tail = _log_tail(log)

    def __str__(self) -> str:
        return f"{super().__str__()} Log: {self.log}\n{self.log_tail}"


# ==============================================================================
# Assets and pre-flight (Mandatory Zero-Download Rule)
# ==============================================================================


def starfish_assets_dir() -> Path:
    """Managed starfish assets (the upstream ``db/`` files): ``FUNSUITE_STARFISH_DIR``, else
    ``~/.funsuite/starfish`` (:func:`tool_assets.tool_asset_root`)."""
    return tool_asset_root("starfish", HOME)


def starfish_clone_dir() -> Path:
    """The upstream starfish clone ``funsuite setup`` copies the ``db/`` assets from:
    ``FUNSUITE_STARFISH_CLONE_DIR`` when it is set (strict), else ``third_party/starfish`` of the
    checkout (:func:`tool_assets.tool_asset_root`; T131). Only setup reads it: a run reads the copy
    in :func:`starfish_assets_dir`."""
    return tool_asset_root("starfish_clone", relative="starfish")


def get_starfish_db_dir() -> Path:
    """Return the directory containing the starfish profile HMMs and YR references.

    :func:`starfish_assets_dir` (``FUNSUITE_STARFISH_DIR``, else ``~/.funsuite/starfish``): its
    ``db/`` when that holds the YR profiles, else the directory itself when it does, else its
    ``db/`` (where ``funsuite setup`` copies them). The package ships no copy (T65).
    """
    managed = starfish_assets_dir() / "db"
    if (managed / STARFISH_YR_HMM).is_file():
        return managed

    root_managed = starfish_assets_dir()
    if (root_managed / STARFISH_YR_HMM).is_file():
        return root_managed

    return managed


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def starfish_asset_checksum_problems(db_dir: Path, names: Iterable[str] | None = None) -> list[str]:
    """Assets of ``db_dir`` that are missing or differ from their pins (:data:`STARFISH_ALL_ASSET_SHA256`).

    ``names`` are the files to check; ``None`` checks the two YR files BGC Mining reads (:data:`REQUIRED_STARFISH_ASSETS`),
    :data:`STARFISH_ALL_ASSETS` every pinned file (what ``funsuite setup`` installs and Gene Prediction's gene families read).
    """
    problems = []
    for name in REQUIRED_STARFISH_ASSETS if names is None else names:
        path = db_dir / name
        if not path.is_file():
            problems.append(f"{path} is missing")
            continue
        actual = _sha256(path)
        if actual != STARFISH_ALL_ASSET_SHA256[name]:
            problems.append(
                f"{path} has sha256 {actual}, not the {STARFISH_ALL_ASSET_SHA256[name]} of clone "
                f"{STARFISH_ASSET_COMMIT[:7]}"
            )
    return problems


def check_starfish_assets(families: bool = False) -> bool:
    """Whether the YR profiles and references (``families=False``, BGC Mining) or every pinned file of ``db/`` (``families=True``, Gene Prediction's
    six gene families) are present and non-empty."""
    db_dir = get_starfish_db_dir()
    if not db_dir.is_dir():
        return False
    return all(
        (db_dir / name).is_file() and (db_dir / name).stat().st_size > 0
        for name in (STARFISH_ALL_ASSETS if families else REQUIRED_STARFISH_ASSETS)
    )


def starfish_toolkit_bin() -> Path | None:
    """``bin/`` of the toolkit env named by ``FUNSUITE_STARFISH_ENV``, or ``None`` (PATH lookup).

    The variable may name the environment prefix or its ``bin/`` directory, as
    ``FUNSUITE_MASPR_ENV`` does.
    """
    return env_bin_dir(STARFISH_ENV_VAR)


def find_starfish_binaries() -> dict[str, str | None]:
    """Resolve the chain's binaries in :func:`starfish_toolkit_bin` only when it is set, else on PATH."""
    toolkit = starfish_toolkit_bin()
    if toolkit is None:
        return {binary: shutil.which(binary) for binary in REQUIRED_STARFISH_BINARIES}
    return {binary: shutil.which(binary, path=str(toolkit)) for binary in REQUIRED_STARFISH_BINARIES}


def starfish_binaries_problem(found: dict[str, str | None] | None = None) -> str | None:
    """Pre-flight diagnostic for the chain's binaries (:func:`find_starfish_binaries`), or ``None``."""
    found = find_starfish_binaries() if found is None else found
    missing = [binary for binary, path in found.items() if path is None]
    if not missing:
        return None
    toolkit = starfish_toolkit_bin()
    if toolkit is not None:
        return (
            f"{STARFISH_ENV_VAR} names {toolkit}, which lacks {', '.join(missing)}. Point it at "
            f"the prefix (or bin/) of the conda env '{STARFISH_TOOLKIT_ENV_NAME}' created from "
            f"{STARFISH_TOOLKIT_ENV_FILE} ({STARFISH_TOOLKIT_MACOS_ENV_FILE} on macOS: starfish 1.1.0 "
            "with the latest MetaEuk, HMMER and bedtools), which holds all four, or unset it to "
            "look them up on PATH. Nothing is installed at run time."
        )
    return (
        f"starfish requires {', '.join(missing)} on PATH. They come from the upstream conda "
        f"package egluckthaler::starfish 1.1.0, its recipe replayed with the latest MetaEuk, HMMER and "
        f"bedtools: 'funsuite setup' creates {STARFISH_TOOLKIT_ENV_FILE} ({STARFISH_TOOLKIT_MACOS_ENV_FILE} "
        f"on macOS; conda env '{STARFISH_TOOLKIT_ENV_NAME}') and stores "
        f"{STARFISH_ENV_VAR}; otherwise point {STARFISH_ENV_VAR} at that env, put its bin/ on "
        "PATH, or run the image built from workflow/containers/starfish.def. Nothing is "
        "installed at run time."
    )


def _chain_env(toolkit: Path | None) -> dict[str, str] | None:
    """Environment of the chain commands: ``toolkit`` first on PATH, or ``None`` to inherit."""
    if toolkit is None:
        return None
    env = dict(os.environ)
    env["PATH"] = os.pathsep.join(p for p in (str(toolkit), env.get("PATH", "")) if p)
    return env


def verify_starfish_dependencies(families: bool = False) -> None:
    """Pre-flight: the two YR assets (``families=True``: every pinned file of ``db/``, what Gene Prediction's gene families read, T569) and the
    four binaries of the chain, nothing downloaded.

    Mandatory Rule: all downloads and configurations must occur during installation and
    NOT during initialization. A missing asset or binary halts immediately.
    """
    if not check_starfish_assets(families):
        db_dir = get_starfish_db_dir()
        names = STARFISH_ALL_ASSETS if families else REQUIRED_STARFISH_ASSETS
        raise RuntimeError(
            f"starfish assets ({', '.join(names)}) were not found in {db_dir}."
            f"{asset_root_hint('starfish')}\n\n"
            "Rule: All downloads and configurations must occur during installation and NOT during initialization.\n"
            "Please run 'funsuite setup' or 'funsuite bootstrap-starfish' during installation."
        )
    problem = starfish_binaries_problem()
    if problem:
        raise RuntimeError(problem)


#: The README `funsuite setup` writes beside the twelve pinned files of ``db/`` (T628: the one an older installation left said the five accessory profiles were unused and their ``*.mycoDB.faa`` not bundled).
STARFISH_DB_README = """# starfish db/ files: attribution and use

Every file in this directory is a byte-identical copy of the `db/` directory of the upstream **starfish** repository (https://github.com/egluckthaler/starfish, clone `37a0544`,
release 1.1.0), licensed under the **GNU Affero General Public License v3.0**. `funsuite setup` copies them from the pinned clone (`third_party/starfish`) and checks each against its
pinned sha256; FunSuite ships none of them. They are the authentic starfish assets, not FunSuite-derived models.

| Files | Gene family (`starfish annotate -i`) | Read by |
|---|---|---|
| `YRsuperfams.p1-512.hmm`, `YRsuperfamRefs.faa` | `tyr`: tyrosine recombinases, the Starship captains (14 profiles) | Gene Prediction and BGC Mining |
| `duf3723.hmm`, `duf3723.mycoDB.faa` | `duf3723` | Gene Prediction |
| `fre.hmm`, `fre.mycoDB.faa` | `fre`: ferric reductases | Gene Prediction |
| `myb.hmm`, `myb.SRG.fa` | `myb`: Myb DNA-binding | Gene Prediction |
| `nlr.hmm`, `nlr.mycoDB.faa` | `nlr`: NACHT / HET | Gene Prediction |
| `plp.hmm`, `plp.mycoDB.faa` | `plp`: patatin-like phospholipases | Gene Prediction |

Gene Prediction always runs starfish on all six families (one `starfish annotate` each) and records one Starship component for every family locus; BGC Mining (a genome input, no Gene Prediction)
reads the YR pair alone.

Cite: Gluck-Thaler E., Vogan A. A. (2024). Systematic identification of cargo-carrying genetic elements reveals new dimensions of eukaryotic diversity. *Nucleic Acids Research*
52(10):5496-5513. DOI 10.1093/nar/gkae327.
"""


def bootstrap_starfish(
    reporter: PipelineReporter | None = None,
    assets_dir: str | Path | None = None,
) -> Path:
    """Install the starfish ``db/`` assets from the upstream clone (installation time only).

    Clones the upstream repository into :func:`starfish_clone_dir` (``third_party/starfish``
    unless ``FUNSUITE_STARFISH_CLONE_DIR`` names another) when it is missing and copies
    its ``db/`` files into ``<assets>/db`` (:func:`starfish_assets_dir` unless ``assets_dir`` is
    given). Every asset pinned in :data:`STARFISH_ALL_ASSET_SHA256` (the two YR files BGC Mining reads
    and, since T569, the ten files of the five other gene families Gene Prediction reads) must have the
    sha256 of clone ``37a0544``, in the clone and in ``<assets>/db``: a copy there with
    another checksum is replaced from the clone, and a clone that fails or holds other files
    fails the installation. FunSuite ships no copy of them (AGPL-3.0; T65). The ``starfish``
    binaries come from the conda package or the container, never from here.
    """
    target_dir = (
        Path(assets_dir).expanduser().resolve() if assets_dir else starfish_assets_dir()
    )
    db_target = target_dir / "db"
    db_target.mkdir(parents=True, exist_ok=True)

    if reporter:
        reporter.initialization(f"Bootstrapping starfish assets into {target_dir}")

    starfish_tp = starfish_clone_dir()
    starfish_tp.parent.mkdir(parents=True, exist_ok=True)
    if not starfish_tp.is_dir():
        if reporter:
            reporter.initialization(
                f"Cloning the starfish repository from {UPSTREAM_STARFISH_REPO}..."
            )
        try:
            run_installation(
                ["git", "clone", "--depth", "1", UPSTREAM_STARFISH_REPO, str(starfish_tp)],
                what="The starfish clone",
                check=True,
                capture_output=True,
                text=True,
            )
        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            raise RuntimeError(
                f"Could not clone the starfish repository {UPSTREAM_STARFISH_REPO} into "
                f"{starfish_tp}: {e}. The starfish profile HMMs come only from that clone; "
                "rerun 'funsuite setup --tools starfish' once git and the network are available."
                f"{asset_root_hint('starfish_clone')}"
            ) from e
        if reporter:
            reporter.initialization(f"Cloned starfish into {starfish_tp}")

    source_db = starfish_tp / "db"
    clone_problems = starfish_asset_checksum_problems(source_db, STARFISH_ALL_ASSETS)
    if clone_problems:
        raise RuntimeError(
            f"The starfish clone {starfish_tp} does not hold the pinned db/ assets: "
            f"{'; '.join(clone_problems)}. Remove {starfish_tp} and rerun "
            "'funsuite setup --tools starfish', or review the pins in src/funsuite_bgc_np/starfish.py."
            f"{asset_root_hint('starfish_clone')}"
        )
    for item in source_db.iterdir():
        if not item.is_file():
            continue
        dst = db_target / item.name
        pinned = STARFISH_ALL_ASSET_SHA256.get(item.name)
        if not dst.is_file() or (pinned is not None and _sha256(dst) != pinned):
            shutil.copy2(item, dst)
    problems = starfish_asset_checksum_problems(db_target, STARFISH_ALL_ASSETS)
    if problems:
        raise RuntimeError(f"starfish assets not installed: {'; '.join(problems)}.")
    # an older installation left a README here that called the five accessory profiles unused and their reference proteins "not bundled": both false since T569 (Gene Prediction reads all twelve files)
    (db_target / "README.md").write_text(STARFISH_DB_README, encoding="utf-8")
    if reporter:
        reporter.initialization(
            f"starfish db/ assets installed from {source_db} into {db_target} "
            f"({len(STARFISH_ALL_ASSETS)} pinned files, sha256 of clone {STARFISH_ASSET_COMMIT[:7]} verified)"
        )
    return target_dir


def prepare_starfish(reporter: PipelineReporter | None = None) -> None:
    """Verify that starfish is configured and ready for offline execution."""
    verify_starfish_dependencies()
    if reporter:
        reporter.initialization(
            "starfish pre-flight verification: verified ready (offline mode, single-genome "
            "Gene Finder chain; no element boundaries)."
        )


# ==============================================================================
# Inputs (FunSuite-side formatting only; the Manual's "Formatting requirements")
# ==============================================================================


def starfish_genome_id(sample_name: str) -> str:
    """genomeID: the sample name with every non-alphanumeric character removed.

    ``GCF_000002655.1`` → ``GCF0000026551``; it never contains the separator.
    """
    genome_id = re.sub(r"[^A-Za-z0-9]", "", sample_name)
    if not genome_id:
        raise StarfishPreconditionError(
            f"Sample name {sample_name!r} has no alphanumeric character, so no starfish "
            "genomeID can be derived from it; rename the genome folder."
        )
    return genome_id


def starfish_feature_id(genome_id: str, name: str) -> str:
    """``<genomeID>_<name>`` with the separator, ``:``, ``;``, ``|`` and whitespace removed.

    This is the renaming ``starfish format`` applies (Manual § format; ``Format_name`` in
    ``lib/Fishtank/Utils.pm``), so every header and gene name splits into exactly two
    fields on the separator, which the format checks and the ID lift-over expect.
    """
    feature = _FEATURE_ID_DROP.sub("", name)
    if not feature:
        raise StarfishPreconditionError(
            f"Identifier {name!r} is empty once the characters starfish reserves are removed."
        )
    return f"{genome_id}{STARFISH_SEPARATOR}{feature}"


@dataclass(frozen=True)
class StarfishGenome:
    """The single assembly of a sample and the file holding its gene models, if any."""

    genbank: Path | None = None
    fasta: Path | None = None
    gff: Path | None = None
    ignored: tuple[Path, ...] = ()

    def describe(self) -> dict[str, Any]:
        return {
            "genbank": str(self.genbank) if self.genbank else None,
            "fasta": str(self.fasta) if self.fasta else None,
            "gff": str(self.gff) if self.gff else None,
            "ignored": [str(p) for p in self.ignored],
        }


def select_starfish_genome(input_path: str | Path) -> StarfishGenome:
    """Pick the one genome of a folder: a GenBank file, or a FASTA with an optional GFF3.

    A GenBank file is authoritative and FASTA/GFF3 files next to it are ignored (and
    reported), as for antiSMASH. More than one GenBank file, or without one more than one
    FASTA or GFF3, is refused: FunSuite runs starfish on one genome.
    """
    path = Path(input_path).expanduser().resolve()
    if path.is_file():
        files = [path]
    elif path.is_dir():
        files = sorted(f for f in path.iterdir() if f.is_file() and not f.name.startswith("."))
    else:
        raise FileNotFoundError(f"starfish input not found: {path}")

    def _with(extensions: tuple[str, ...]) -> list[Path]:
        return [f for f in files if f.suffix.lower() in extensions and ".region" not in f.name]

    genbank, fasta, gff = _with(GENBANK_EXTS), _with(FASTA_EXTS), _with(GFF_EXTS)
    if len(genbank) > 1:
        ambiguous = genbank
    elif not genbank and (len(fasta) > 1 or len(gff) > 1):
        ambiguous = fasta + gff
    else:
        ambiguous = []
    if ambiguous:
        raise StarfishPreconditionError(
            f"FunSuite runs starfish on one genome, but {path} holds more than one assembly "
            f"or annotation: {', '.join(f.name for f in ambiguous)}. Keep one genome per folder "
            "(one GenBank file, or one FASTA with at most one GFF3)."
        )
    if genbank:
        return StarfishGenome(genbank=genbank[0], ignored=tuple(fasta + gff))
    if not fasta:
        raise StarfishPreconditionError(
            f"{path} holds no assembly: expected one GenBank file ({', '.join(GENBANK_EXTS)}) "
            f"or one FASTA file ({', '.join(FASTA_EXTS)}) with an optional GFF3 "
            f"({', '.join(GFF_EXTS)})."
        )
    return StarfishGenome(fasta=fasta[0], gff=gff[0] if gff else None)


@dataclass
class StarfishInputs:
    """The files written under ``input/`` in the layout the starfish Manual requires."""

    genome_id: str
    assembly: Path
    ome2assembly: Path
    contig_map: Path
    gene_map: Path
    gff: Path | None = None
    ome2gff: Path | None = None
    contigs: int = 0
    genes: int = 0
    notes: list[str] = field(default_factory=list)

    @property
    def has_gene_models(self) -> bool:
        return self.gff is not None


class _IdMap:
    """Original ID → starfish ID, refusing duplicates and collisions after renaming."""

    def __init__(self, genome_id: str, kind: str) -> None:
        self.genome_id = genome_id
        self.kind = kind
        self.forward: dict[str, str] = {}
        self._reverse: dict[str, str] = {}

    def add(self, original: str) -> str:
        if original in self.forward:
            raise StarfishPreconditionError(f"{self.kind} ID {original!r} occurs twice in the input.")
        new = starfish_feature_id(self.genome_id, original)
        clash = self._reverse.get(new)
        if clash is not None:
            raise StarfishPreconditionError(
                f"{self.kind} IDs {clash!r} and {original!r} both become {new!r} once the "
                "characters starfish reserves are removed; rename one of them."
            )
        self.forward[original] = new
        self._reverse[new] = original
        return new


def _write_renamed_fasta(source: Path, target: Path, contigs: _IdMap) -> None:
    """Copy an assembly FASTA, renaming each header to ``<genomeID>_<contig>``."""
    with open(source, encoding="utf-8", errors="replace") as src, open(
        target, "w", encoding="utf-8"
    ) as dst:
        for line in src:
            if line.startswith(">"):
                fields = line[1:].split(maxsplit=1)
                if not fields:
                    raise StarfishPreconditionError(f"{source} has a FASTA header without an ID.")
                dst.write(f">{contigs.add(fields[0])}\n")
            elif line.strip():
                dst.write(line.strip() + "\n")
    if not contigs.forward:
        raise StarfishPreconditionError(f"{source} holds no FASTA record.")


def _write_records_fasta(records: Sequence[Any], source: Path, target: Path, contigs: _IdMap) -> None:
    """Write the sequences of GenBank / FASTA+GFF3 records as ``<genomeID>_<contig>``."""
    with open(target, "w", encoding="utf-8") as dst:
        for rec in records:
            seq = rec.seq
            if seq is None or len(seq) == 0 or getattr(seq, "defined", True) is False:
                raise StarfishPreconditionError(
                    f"Record {rec.id} of {source} has no sequence (e.g. a GenBank record without "
                    "ORIGIN); starfish annotate needs the assembly."
                )
            dst.write(f">{contigs.add(rec.id)}\n")
            text = str(seq)
            dst.writelines(text[i : i + 80] + "\n" for i in range(0, len(text), 80))
    if not contigs.forward:
        raise StarfishPreconditionError(f"{source} holds no sequence record.")


def _gene_id(qualifiers: dict[str, Any]) -> str | None:
    for key in _GENE_ID_QUALIFIERS:
        values = qualifiers.get(key)
        if isinstance(values, (list, tuple)):
            values = values[0] if values else None
        if values is not None and str(values).strip():
            return str(values).strip()
    return None


def _gene_models(records: Sequence[Any], notes: list[str]) -> list[tuple[str, str, int, int, str]]:
    """One model per gene ID: its contig and the outer CDS span (1-based inclusive)."""
    spans: dict[str, list[Any]] = {}
    contig_order = {rec.id: i for i, rec in enumerate(records)}
    unnamed = elsewhere = 0
    for rec in records:
        for feat in rec.features:
            if feat.type != "CDS":
                continue
            gene_id = _gene_id(feat.qualifiers)
            if gene_id is None:
                unnamed += 1
                continue
            start, end = int(feat.location.start) + 1, int(feat.location.end)
            strand = {1: "+", -1: "-"}.get(feat.location.strand, ".")
            span = spans.get(gene_id)
            if span is None:
                spans[gene_id] = [rec.id, start, end, strand]
            elif span[0] != rec.id:
                elsewhere += 1
            else:
                span[1], span[2] = min(span[1], start), max(span[2], end)
    if unnamed:
        notes.append(f"{unnamed} CDS feature(s) without an identifier were left out of the GFF3")
    if elsewhere:
        notes.append(
            f"{elsewhere} CDS feature(s) reuse a gene ID already seen on another contig; the "
            "first contig was kept"
        )
    rows = [(gene_id, *span) for gene_id, span in spans.items()]
    rows.sort(key=lambda r: (contig_order[r[1]], r[2], r[3], r[0]))
    return rows


def _write_table(path: Path, header: Sequence[str] | None, rows: Iterable[Sequence[Any]]) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        if header:
            handle.write("\t".join(header) + "\n")
        handle.writelines("\t".join(str(v) for v in row) + "\n" for row in rows)


def build_starfish_inputs(genome: StarfishGenome, input_dir: Path, genome_id: str) -> StarfishInputs:
    """Write the assembly, the gene-model GFF3, the control files and the ID maps.

    ``<genomeID>.fasta`` has headers ``<genomeID>_<contig>``; ``<genomeID>.gff3`` has one
    ``mRNA`` line per gene model named ``Name=<genomeID>_<locus_tag>`` (``annotate``,
    ``consolidate`` and ``sketch`` read ``mRNA`` by default); ``ome2assembly.txt`` and
    ``ome2gff.txt`` are the two-column control files; ``contig_map.tsv`` and ``gene_map.tsv``
    map the starfish IDs back to the input's. Gene models are read through
    ``consolidation/genome_io.py``. A genome without any gene model gets no GFF3.
    """
    input_dir.mkdir(parents=True, exist_ok=True)
    assembly = input_dir / f"{genome_id}.fasta"
    contigs = _IdMap(genome_id, "Contig")
    notes: list[str] = []

    if genome.genbank is None and genome.gff is None:
        assert genome.fasta is not None
        _write_renamed_fasta(genome.fasta, assembly, contigs)
        models: list[tuple[str, str, int, int, str]] = []
        notes.append(f"assembly: {genome.fasta.name}; no gene-model file")
    else:
        sources = GenomeSources(
            sample_name=genome_id,
            gbk_path=genome.genbank,
            fasta_path=genome.fasta,
            gff_path=genome.gff,
        )
        by_id, _, _ = load_or_synthesize_genome_records(sources)
        records = list({id(rec): rec for rec in by_id.values()}.values())
        source = genome.genbank or genome.fasta
        assert source is not None
        _write_records_fasta(records, source, assembly, contigs)
        models = _gene_models(records, notes)
        origin = genome.genbank.name if genome.genbank else f"{genome.fasta.name} + {genome.gff.name}"
        notes.append(f"assembly and gene models: {origin}")
    if genome.ignored:
        notes.append(
            "ignored next to the GenBank file: " + ", ".join(p.name for p in genome.ignored)
        )

    genes = _IdMap(genome_id, "Gene")
    gene_rows = [
        (genes.add(gene_id), gene_id, contig, start, end, strand)
        for gene_id, contig, start, end, strand in models
    ]

    contig_map = input_dir / "contig_map.tsv"
    gene_map = input_dir / "gene_map.tsv"
    ome2assembly = input_dir / "ome2assembly.txt"
    _write_table(
        contig_map, ("starfish_contig", "contig"), ((new, old) for old, new in contigs.forward.items())
    )
    _write_table(
        gene_map, ("starfish_gene", "gene_id", "contig", "start", "end", "strand"), gene_rows
    )
    _write_table(ome2assembly, None, [(genome_id, assembly.resolve())])

    inputs = StarfishInputs(
        genome_id=genome_id,
        assembly=assembly,
        ome2assembly=ome2assembly,
        contig_map=contig_map,
        gene_map=gene_map,
        contigs=len(contigs.forward),
        genes=len(gene_rows),
        notes=notes,
    )
    if not gene_rows:
        notes.append("no gene models: annotate runs without -g and consolidate is skipped")
        return inputs

    gff = input_dir / f"{genome_id}.gff3"
    with open(gff, "w", encoding="utf-8") as handle:
        handle.write("##gff-version 3\n")
        for new_id, _, contig, start, end, strand in gene_rows:
            handle.write(
                f"{contigs.forward[contig]}\tinput-annotation\tmRNA\t{start}\t{end}\t.\t{strand}\t."
                f"\tID={new_id};Name={new_id}\n"
            )
    inputs.gff = gff
    inputs.ome2gff = input_dir / "ome2gff.txt"
    _write_table(inputs.ome2gff, None, [(genome_id, gff.resolve())])
    return inputs


# ==============================================================================
# Command chain
# ==============================================================================


def validate_sketch_merge_bp(value: Any) -> int:
    """``sketch -m``: a non-negative integer number of bp (``main/sketch:393``)."""
    if isinstance(value, bool) or (isinstance(value, float) and not value.is_integer()):
        raise ValueError(f"starfish sketch_merge_bp must be an integer >= 0, got {value!r}")
    try:
        merge = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"starfish sketch_merge_bp must be an integer >= 0, got {value!r}") from exc
    if merge < 0:
        raise ValueError(f"starfish sketch_merge_bp must be an integer >= 0, got {value!r}")
    return merge


def _require_shell_safe(path: Path, what: str) -> None:
    if not _SHELL_SAFE_PATH.match(str(path)):
        raise StarfishPreconditionError(
            f"The {what} {path} contains whitespace or a shell metacharacter. bin/starfish "
            "re-joins its arguments with spaces into a shell command, and annotate passes the "
            "assembly path to metaeuk the same way, so the path would be split or expanded. "
            "Use a path made of letters, digits and ._/+@=,- only."
        )


def _assert_in_scope(cmd: Sequence[str]) -> None:
    """Refuse any command outside the single-genome chain (scope guard, decision 7)."""
    program = Path(str(cmd[0])).name
    if program == "starfish" and len(cmd) > 1 and cmd[1] in STARFISH_CHAIN_COMMANDS:
        return
    if program == "hmmsearch":
        return
    raise ValueError(
        f"refusing to run {' '.join(str(c) for c in cmd)!r}: outside the single-genome starfish "
        f"scope (only starfish {'/'.join(STARFISH_CHAIN_COMMANDS)} and the family hmmsearch run)"
    )


def _log_tail(path: Path, lines: int = 15) -> str:
    try:
        content = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    return "\n".join(content[-lines:])


def _annotate_found_no_yr_gene(cmd: Sequence[str], cwd: Path, output: str) -> bool:
    """True when ``annotate`` died only because MetaEuk predicted nothing: the ``-x`` prefix's
    ``.fas`` and ``.gff`` in ``-o`` exist and are empty (the state ``main/annotate:102`` calls
    "not done") and the step printed its own ``hmmsearch`` failure. Any other way to die
    (MetaEuk itself, a bad GFF, no disk) keeps failing the run."""
    try:
        prefix = cmd[cmd.index("-x") + 1]
        outdir = cwd / cmd[cmd.index("-o") + 1]
    except (ValueError, IndexError):
        return False
    if _ANNOTATE_HMMSEARCH_DIED not in output:
        return False
    return all(
        (outdir / f"{prefix}.{ext}").is_file() and (outdir / f"{prefix}.{ext}").stat().st_size == 0
        for ext in ("fas", "gff")
    )


def _run_step(
    step: str,
    cmd: list[str],
    cwd: Path,
    log: Path,
    runs: list[dict[str, Any]],
    expect: Sequence[str] = (),
    env: dict[str, str] | None = None,
    *,
    limit: TimeLimit,
) -> None:
    """Run one chain command with ``check=True``, output appended to ``log``; past ``limit``
    (the budget of the whole chain) its process group is killed (``ToolTimeoutError``, T88).

    A starfish step must also print its closing ``done`` line and every ``expect`` file
    (relative to ``cwd``) must exist: ``bin/starfish`` exits 0 even when the step died.
    ``env`` is :func:`_chain_env` (``None`` inherits the caller's environment).
    """
    _assert_in_scope(cmd)
    log.parent.mkdir(parents=True, exist_ok=True)
    offset = log.stat().st_size if log.is_file() else 0
    started = datetime.now(timezone.utc).isoformat()
    with open(log, "a", encoding="utf-8") as handle:
        handle.write(f"$ {' '.join(cmd)}\n")
        handle.flush()
        try:
            run_process(
                cmd, cwd=cwd, stdout=handle, stderr=subprocess.STDOUT, check=True, env=env, limit=limit
            )
        except subprocess.CalledProcessError as exc:
            handle.flush()
            raise StarfishCommandError(exc.returncode, cmd, log) from exc
    runs.append(
        {
            "step": step,
            "argv": list(cmd),
            "returncode": 0,
            "started": started,
            "finished": datetime.now(timezone.utc).isoformat(),
        }
    )
    problems: list[str] = []
    output = ""
    if cmd[0] == "starfish":
        with open(log, "rb") as handle:
            handle.seek(offset)
            output = handle.read().decode("utf-8", errors="replace")
        if not _STARFISH_DONE.search(output):
            problems.append("it never printed its closing '[<date>] done' line")
    missing = [name for name in expect if not (cwd / name).is_file()]
    if missing:
        problems.append(f"it did not write {', '.join(missing)}")
    if problems and step == "annotate" and _annotate_found_no_yr_gene(cmd, cwd, output):
        raise StarfishNoYrGeneError(
            "MetaEuk found no protein similar to the YR reference set (YRsuperfamRefs.faa) in "
            "this genome: its output FASTA and GFF are empty, so upstream 'starfish annotate' "
            "stopped at its hmmsearch on the empty FASTA (bin/starfish exits 0 anyway)"
        )
    if problems:
        raise RuntimeError(
            f"starfish {step} failed although it exited 0 (bin/starfish does not pass on the "
            f"status of its subcommands): {'; '.join(problems)}.\n"
            f"Command: {' '.join(cmd)}\nLog: {log}\n{_log_tail(log)}"
        )


#: Public names for the pieces Gene Prediction's gene-family finder reuses (T569): the chain environment (the toolkit's ``bin/`` first on
#: ``PATH``) and the step runner with its closing-"done"-line, expected-output and no-YR-gene checks, so Gene Prediction repeats none of them.
chain_environment = _chain_env
run_chain_step = _run_step


def _annotate_output_set(gene_finder: Path, prefix: str) -> str:
    """``filt_intersect`` when that trio exists, else ``filt``; neither is a failure."""
    for suffix in ("filt_intersect", "filt"):
        if all((gene_finder / f"{prefix}.{suffix}.{ext}").is_file() for ext in ("gff", "fas", "ids")):
            return suffix
    raise RuntimeError(
        f"starfish annotate wrote neither {prefix}.filt_intersect.{{gff,fas,ids}} nor "
        f"{prefix}.filt.{{gff,fas,ids}} in {gene_finder}; see the log for the metaeuk, hmmsearch "
        "or bedtools step that failed."
    )


def _count_ids(path: Path) -> int:
    with open(path, encoding="utf-8", errors="replace") as handle:
        return sum(1 for line in handle if line.strip() and not line.startswith("#"))


def _probe(
    cmd: Sequence[str], pattern: str | None = None, env: dict[str, str] | None = None
) -> str | None:
    """Informational version probe: never fails the run."""
    try:
        proc = subprocess.run(
            list(cmd), capture_output=True, text=True, check=False, timeout=60, env=env
        )
    except (OSError, subprocess.SubprocessError):
        return None
    text = f"{proc.stdout or ''}\n{proc.stderr or ''}"
    if pattern:
        match = re.search(pattern, text)
        return match.group(1) if match else None
    return next((line.strip() for line in text.splitlines() if line.strip()), None)


def starfish_tool_versions(env: dict[str, str] | None = None) -> dict[str, Any]:
    """Versions of the programs the chain runs (probes checked against the 1.1.0 package, T31).

    ``starfish_package`` is read from ``conda-meta/starfish-*.json`` of the environment that
    holds ``starfish``; ``starfish`` is what ``starfish version`` prints (``bin/starfish:69``).
    ``env`` is the chain's :func:`_chain_env`, so the probes run what the chain runs.
    """
    executables = find_starfish_binaries()
    package_version = None
    if executables["starfish"]:
        conda_meta = Path(executables["starfish"]).parent.parent / "conda-meta"
        for meta in sorted(conda_meta.glob("starfish-*.json")):
            try:
                data = json.loads(meta.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if data.get("name") == "starfish":
                package_version = data.get("version")
                break
    return {
        "starfish_package": package_version,
        "starfish": _probe(["starfish", "version"], r"starfish version (\S+)", env),
        "metaeuk": _probe(["metaeuk", "version"], env=env),
        "hmmer": _probe(["hmmsearch", "-h"], r"#\s*HMMER\s+(\S+)", env),
        "bedtools": _probe(["bedtools", "--version"], r"bedtools v?(\S+)", env),
        "executables": executables,
    }


def load_starfish_manifest(result_dir: str | Path) -> dict[str, Any] | None:
    """The run manifest of a completed single-genome run, or ``None``."""
    path = Path(result_dir) / STARFISH_MANIFEST
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("scope") != STARFISH_SCOPE:
        return None
    return data


def is_starfish_run_complete(result_dir: str | Path, parameters: dict[str, Any] | None = None) -> bool:
    """True only when the run manifest exists (and records ``parameters``, when given)."""
    manifest = load_starfish_manifest(result_dir)
    if manifest is None:
        return False
    return parameters is None or manifest.get("parameters") == parameters


def _clear_previous_run(out_dir: Path) -> None:
    """Remove what an earlier run left: ``annotate`` skips steps whose outputs exist."""
    (out_dir / STARFISH_MANIFEST).unlink(missing_ok=True)
    (out_dir / STARFISH_LOG).unlink(missing_ok=True)
    for name in (STARFISH_INPUT_DIR, STARFISH_GENE_FINDER_DIR):
        shutil.rmtree(out_dir / name, ignore_errors=True)
    for stale in out_dir.glob("*.consolidated.gff"):
        stale.unlink()


clear_previous_run = _clear_previous_run
require_shell_safe = _require_shell_safe
write_table = _write_table


def run_starfish(
    input_path: str | Path,
    output_dir: str | Path = "results",
    reporter: PipelineReporter | None = None,
    log_file: Path | None = None,
    tool_idx: int = 1,
    total_tools: int = 1,
    *,
    threads: int | None = None,
    sketch_merge_bp: int = STARFISH_DEFAULT_SKETCH_MERGE_BP,
    sample_name: str | None = None,
    timeout_min: float | None = None,
) -> Path:
    """Run ``annotate → consolidate → sketch`` and the family ``hmmsearch`` on one genome.

    ``timeout_min`` (``--timeout-min``; default ``TOOL_TIMEOUTS_MIN["starfish"]``) bounds the
    whole chain; past it the running step and its children are killed (T88).

    Output layout (``<output_dir>/<sample>/starfish/``): ``input/`` (the formatted assembly,
    GFF3, control files and ID maps), ``geneFinder/`` (``annotate``, ``sketch`` and
    ``hmmsearch`` outputs), ``<genomeID>_tyr.<set>.consolidated.gff`` and
    :data:`STARFISH_MANIFEST`. Command output is appended to ``log_file`` (the reporter's
    tool log) or to ``starfish.log`` in the output directory. A directory is reused only when
    its manifest records the same ``sketch_merge_bp``.
    """
    verify_starfish_dependencies()
    merge = validate_sketch_merge_bp(sketch_merge_bp)
    threads = resolve_cpus(threads)
    genome_path = Path(input_path).expanduser().resolve()
    genome = select_starfish_genome(genome_path)

    out_dir = resolve_tool_output_dir(genome_path, output_dir, "starfish", sample_name=sample_name)
    sample = sample_root_of(out_dir).name
    genome_id = starfish_genome_id(sample)
    db_dir = get_starfish_db_dir()
    _require_shell_safe(out_dir, "starfish output directory")
    _require_shell_safe(db_dir, "starfish database directory")
    parameters = {"sketch_merge_bp": merge}
    display_name = f"starfish ({sample})"

    own_tool_lifecycle = False
    if log_file is None and reporter is not None:
        log_file = reporter.start_tool(BGC_MINING, tool_idx, total_tools, display_name)
        own_tool_lifecycle = True

    def _progress(message: str) -> None:
        if reporter:
            reporter.progress(message, log_file=log_file)
        else:
            logger.info(message)

    if is_starfish_run_complete(out_dir, parameters):
        _progress(f"Reused completed starfish output: {out_dir}")
        if reporter and own_tool_lifecycle:
            reporter.complete_tool(BGC_MINING, tool_idx, total_tools, display_name, details=str(out_dir))
        return out_dir

    _clear_previous_run(out_dir)
    command_log = log_file if log_file is not None else out_dir / STARFISH_LOG
    inputs = build_starfish_inputs(genome, out_dir / STARFISH_INPUT_DIR, genome_id)
    _progress(
        f"starfish input: genomeID {genome_id}, {inputs.contigs} contig(s), {inputs.genes} gene "
        f"model(s) (log: {command_log})"
    )
    toolkit = starfish_toolkit_bin()
    env = _chain_env(toolkit)
    versions = starfish_tool_versions(env)

    gene_finder = out_dir / STARFISH_GENE_FINDER_DIR
    gene_finder.mkdir(parents=True, exist_ok=True)  # annotate/sketch -o must exist
    ome = genome_id
    prefix = f"{ome}_{STARFISH_GENE_TAG}"
    yr_hmm = str(db_dir / STARFISH_YR_HMM)
    runs: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    limit = TimeLimit.start("starfish", timeout_min, tool=display_name)

    annotate = ["starfish", "annotate", "-T", str(threads), "-x", prefix]
    annotate += ["-a", f"{STARFISH_INPUT_DIR}/ome2assembly.txt"]
    if inputs.has_gene_models:
        annotate += ["-g", f"{STARFISH_INPUT_DIR}/ome2gff.txt"]
    annotate += ["-p", yr_hmm, "-P", str(db_dir / STARFISH_YR_REFS)]
    annotate += ["-i", STARFISH_GENE_TAG, "-o", f"{STARFISH_GENE_FINDER_DIR}/"]
    _progress("starfish annotate (metaeuk → hmmsearch → bedtools)")
    warnings: list[str] = []
    gene_set: str | None
    try:
        _run_step("annotate", annotate, out_dir, command_log, runs, env=env, limit=limit)
        gene_set = _annotate_output_set(gene_finder, prefix)
        gene_set_prefix = f"{STARFISH_GENE_FINDER_DIR}/{prefix}.{gene_set}"
    except StarfishNoYrGeneError as exc:
        # A valid answer (T30): no candidate captain, so nothing for the later steps to read.
        gene_set = None
        gene_set_prefix = ""
        warnings.append(str(exc))
        _progress(f"0 candidate captains: {exc}")

    consolidated = None
    sketch_gff_table: Path | None = None
    if gene_set is None:
        reason = "0 candidate captains: MetaEuk predicted no YR gene, so annotate wrote no gene set"
        skipped += [
            {"step": step, "reason": reason} for step in ("consolidate", "sketch", "hmmsearch")
        ]
    elif inputs.has_gene_models:
        consolidated = f"{prefix}.{gene_set}.consolidated.gff"
        _progress("starfish consolidate")
        consolidate = ["starfish", "consolidate", "-o", "./"]
        consolidate += ["-g", f"{STARFISH_INPUT_DIR}/{ome}.gff3", "-G", f"{gene_set_prefix}.gff"]
        _run_step(
            "consolidate",
            consolidate,
            out_dir,
            command_log,
            runs,
            expect=(consolidated,),
            env=env,
            limit=limit,
        )
        sketch_gff_table = out_dir / STARFISH_INPUT_DIR / "ome2consolidatedGFF.txt"
        _write_table(sketch_gff_table, None, [(ome, (out_dir / consolidated).resolve())])
    else:
        skipped.append({"step": "consolidate", "reason": "the genome has no gene models"})
        sketch_gff_table = out_dir / STARFISH_INPUT_DIR / "ome2filtGFF.txt"
        _write_table(sketch_gff_table, None, [(ome, (out_dir / f"{gene_set_prefix}.gff").resolve())])

    captains = 0 if gene_set is None else _count_ids(out_dir / f"{gene_set_prefix}.ids")
    bed = mat = tblout = None
    if gene_set is None:
        pass  # the steps were recorded as skipped above
    elif captains == 0:
        reason = "0 candidate captains: annotate confirmed no YR gene"
        skipped += [{"step": "sketch", "reason": reason}, {"step": "hmmsearch", "reason": reason}]
        _progress("0 candidate captains; sketch and the family hmmsearch are skipped")
    else:
        bed = f"{STARFISH_GENE_FINDER_DIR}/{ome}.bed"
        mat = f"{STARFISH_GENE_FINDER_DIR}/{ome}.mat"
        sketch = ["starfish", "sketch", "-m", str(merge), "-q", f"{gene_set_prefix}.ids"]
        sketch += ["-g", f"{STARFISH_INPUT_DIR}/{sketch_gff_table.name}"]
        sketch += ["-i", STARFISH_NEIGHBOURHOOD_TAG, "-x", ome, "-o", f"{STARFISH_GENE_FINDER_DIR}/"]
        _progress(f"starfish sketch on {captains} candidate captain(s) (-m {merge})")
        try:
            _run_step("sketch", sketch, out_dir, command_log, runs, expect=(bed, mat), env=env, limit=limit)
        except ToolTimeoutError:
            raise  # a stopped run says so; it is not a refused GFF
        except (RuntimeError, subprocess.CalledProcessError) as exc:
            if inputs.has_gene_models:
                raise
            raise StarfishPreconditionError(
                "starfish sketch did not accept the GFF that annotate wrote for this genome, "
                "which has no gene models (it did for Af293 with starfish 1.1.0). "
                "Provide an annotated genome: a GenBank file with CDS features, or a FASTA with "
                f"a GFF3 of its gene models.\n{exc}"
            ) from exc

        tblout = f"{STARFISH_GENE_FINDER_DIR}/{prefix}_vs_YRsuperfams.out"
        family = ["hmmsearch", *STARFISH_FAMILY_HMMSEARCH_OPTIONS, "--cpu", str(threads)]
        family += ["--tblout", tblout, yr_hmm, f"{gene_set_prefix}.fas"]
        _progress("hmmsearch of the candidate captains against the YR family profiles")
        _run_step("hmmsearch", family, out_dir, command_log, runs, expect=(tblout,), env=env, limit=limit)

    version = versions.get("starfish_package") or versions.get("starfish") or "unknown"
    manifest = {
        "tool": "starfish",
        "method": upstream_method("starfish", str(version)),
        "citation": STARFISH_CITATION,
        "scope": STARFISH_SCOPE,
        "element_finder": STARFISH_ELEMENT_FINDER_NOTE,
        "sample": sample,
        "genome_id": ome,
        "separator": STARFISH_SEPARATOR,
        "input": genome.describe(),
        "annotation": {
            "gene_models": inputs.has_gene_models,
            "contigs": inputs.contigs,
            "genes": inputs.genes,
            "notes": inputs.notes,
        },
        "files": {
            "assembly": f"{STARFISH_INPUT_DIR}/{inputs.assembly.name}",
            "gff": f"{STARFISH_INPUT_DIR}/{inputs.gff.name}" if inputs.gff else None,
            "ome2assembly": f"{STARFISH_INPUT_DIR}/{inputs.ome2assembly.name}",
            "ome2gff": f"{STARFISH_INPUT_DIR}/{inputs.ome2gff.name}" if inputs.ome2gff else None,
            "sketch_gff_table": (
                f"{STARFISH_INPUT_DIR}/{sketch_gff_table.name}" if sketch_gff_table else None
            ),
            "contig_map": f"{STARFISH_INPUT_DIR}/{inputs.contig_map.name}",
            "gene_map": f"{STARFISH_INPUT_DIR}/{inputs.gene_map.name}",
        },
        "parameters": parameters,
        "threads": threads,
        "db_dir": str(db_dir),
        # Where the chain's binaries came from: the FUNSUITE_STARFISH_ENV toolkit or PATH.
        "toolkit": {
            "source": STARFISH_ENV_VAR if toolkit is not None else "PATH",
            "bin": str(toolkit or Path(str(versions["executables"]["starfish"])).parent),
        },
        "tool_version": versions,
        "commands": runs,
        "skipped": skipped,
        "outputs": {
            "annotate_set": gene_set,
            "gff": f"{gene_set_prefix}.gff" if gene_set else None,
            "fas": f"{gene_set_prefix}.fas" if gene_set else None,
            "ids": f"{gene_set_prefix}.ids" if gene_set else None,
            "consolidated_gff": consolidated,
            "sketch_bed": bed,
            "sketch_mat": mat,
            "family_tblout": tblout,
        },
        "candidate_captains": captains,
        "warnings": warnings,
        "log": str(command_log),
    }
    # ``geneFinder/metaeukData/`` holds the files ``annotate`` copies to ``<ome>_tyr.fas`` / ``.gff`` (MetaEuk's input, nothing reads it again: the next run clears
    # ``geneFinder/``): working data, moved to z_work/ in a layout-2 tree (T626).
    from .results_layout import stash_tool_copies

    manifest["working_data"] = stash_tool_copies(out_dir, "starfish")
    # MetaEuk's tmp folder was ``geneFinder/``: it deleted ``<random number>/`` and left the relative ``latest`` link to it (T627); only a link to nothing is removed
    from .results_layout import remove_dangling_latest_links

    manifest["removed_dangling_links"] = remove_dangling_latest_links(out_dir)
    (out_dir / STARFISH_MANIFEST).write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    write_tool_record(out_dir, "starfish")  # T748: what this run's pre-flight verified, for the consolidation to record
    _progress(f"{captains} candidate captain(s); manifest {out_dir / STARFISH_MANIFEST}")

    if reporter and own_tool_lifecycle:
        reporter.complete_tool(BGC_MINING, tool_idx, total_tools, display_name, details=str(out_dir))
    return out_dir


# ==============================================================================
# BaseTool Registry Integration
# ==============================================================================


#: The ``discover_bgcs`` options ``starfish_options_from_kwargs`` reads.
STARFISH_RUN_OPTIONS: frozenset[str] = frozenset(
    {"starfish_sketch_merge_bp", "threads", "cpus", "sample_name", "timeout_min"}
)


def starfish_options_from_kwargs(kwargs: dict[str, Any]) -> dict[str, Any]:
    """The ``run_starfish`` options among the tool-agnostic kwargs of ``discover_bgcs``.

    Other tools' options are ignored; an unknown ``starfish_*`` option (for instance the
    removed ``starfish_evalue`` / ``starfish_window_size`` / ``starfish_min_dr`` /
    ``starfish_max_dr``) raises instead of being dropped silently.
    """
    unknown = sorted(k for k in kwargs if k.startswith("starfish_") and k != "starfish_sketch_merge_bp")
    if unknown:
        raise TypeError(
            f"unknown starfish option(s) {', '.join(unknown)}: the single-genome wrapper accepts "
            "only starfish_sketch_merge_bp (and the thread count)"
        )
    options: dict[str, Any] = {}
    if kwargs.get("starfish_sketch_merge_bp") is not None:
        options["sketch_merge_bp"] = kwargs["starfish_sketch_merge_bp"]
    threads = kwargs.get("threads", kwargs.get("cpus"))
    if threads is not None:
        options["threads"] = threads
    if kwargs.get("sample_name"):
        options["sample_name"] = kwargs["sample_name"]
    if kwargs.get("timeout_min") is not None:
        options["timeout_min"] = kwargs["timeout_min"]
    return options


class StarfishTool(BaseTool):
    """Candidate Starship captains in one genome with the upstream starfish Gene Finder chain."""

    name = "starfish"
    step = BGC_MINING
    step_name = "BGC Identification"
    description = (
        "Candidate Starship captains (YR genes), their family and sketch neighbourhoods in one "
        "genome with the upstream starfish Gene Finder chain (annotate → consolidate → sketch "
        "+ family hmmsearch); no element boundaries"
    )

    def check_dependencies(self) -> bool:
        verify_starfish_dependencies()
        return True

    def bootstrap(self, reporter: PipelineReporter | None = None) -> None:
        bootstrap_starfish(reporter=reporter)

    run_options = STARFISH_RUN_OPTIONS

    def run(
        self,
        input_path: str | Path,
        output_dir: str | Path = "results",
        reporter: PipelineReporter | None = None,
        log_file: Path | None = None,
        tool_idx: int = 1,
        total_tools: int = 1,
        **kwargs: Any,
    ) -> Path:
        return run_starfish(
            input_path=input_path,
            output_dir=output_dir,
            reporter=reporter,
            log_file=log_file,
            tool_idx=tool_idx,
            total_tools=total_tools,
            **starfish_options_from_kwargs(kwargs),
        )

    def is_complete(self, result_dir: str | Path) -> bool:
        # Only a run manifest counts: files left by the removed heuristic engine
        # (starfish_elements.tsv, starfish_summary.json) never do.
        return is_starfish_run_complete(result_dir)


registry.register(StarfishTool())
