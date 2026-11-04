"""Phobius 1.01 from the user's own licensed copy (board decision 77, T306).

Phobius (Käll L, Krogh A, Sonnhammer ELL. *A combined transmembrane topology and signal peptide prediction method.* J Mol
Biol 2004;338(5):1027-1036; https://software.sbc.su.se/phobius.html) predicts transmembrane helices and signal peptides with
one hidden Markov model. It is offered to "academic users only", under the agreement "to use the obtained software only for
private study, education or nonprofit research", and its archive holds no licence file, so FunSuite only installs the copy the
user downloaded (:mod:`funsuite_bgc_np.licensed_tools`): ``funsuite setup --tools phobius --licensed-package phobius=<dir>``
copies the directory ``tar -zxf phobius101_linux.tgz`` makes (``phobius/``: ``phobius.pl``, ``decodeanhmm``,
``decodeanhmm.64bit``, ``phobius.model``, ``phobius.options``, ``README`` and two example sequences) into
``third_party/phobius`` (``FUNSUITE_PHOBIUS_DIR``) with a manifest.

**Who runs it.** Not FunSuite and no environment of its own: InterProScan 6.0.3.0 runs it as its ``phobius`` member
(``modules/phobius/main.nf`` at tag 6.0.3.0), in the image ``interpro/phobius:1.01`` (a container route) or on the host (the
native Linux route of card T656, :mod:`funsuite_bgc_np.interproscan_native`). The process **copies** the directory
``params.appsConfig.phobius.dir`` names (``stageInMode 'copy'``), rewrites ``phobius.pl`` in that copy with
``sed -i 's|/decodeanhmm";|/decodeanhmm.64bit";|'`` and runs it, so the user's installed ``phobius.pl`` is never edited: the
script names the 32-bit decoder (``ELF 32-bit i386, dynamically linked (/lib/ld-linux.so.2)``), which runs on no 64-bit host
without 32-bit libraries (measured in a ``linux/amd64`` container: ``Could not open '/lib/ld-linux.so.2'``), and the archive's
``decodeanhmm.64bit`` is a static x86-64 executable that does. ``funsuite setup --tools interproscan`` writes
``params { appsConfig { phobius { dir = '<installed copy>/phobius' } } }`` into the install's ``licensed.conf``
(:func:`interproscan_app_config`; ``docs/licensed_applications.md`` of the release, whose example names the directory the
archive extracts). InterProScan's parser keeps the sequences with a signal peptide or a transmembrane helix, labels the library
``Phobius 1.01`` whatever the copy states, and the localization annotator of BGC Annotate turns the matches into
``signal_peptide`` and ``tm_topology`` rows (``bgc_annotate/localization.py``, T275).

**On the host (native route).** ``phobius.pl`` starts ``#!/usr/bin/perl -w`` and uses the core modules ``IPC::Open2``,
``Fcntl``, ``POSIX`` and ``FindBin`` (a minimal ``ubuntu:22.04`` has the interpreter from ``perl-base`` and no ``FindBin``:
``Can't locate FindBin.pm in @INC``, measured 2026-11-04); it starts the decoder with its standard error sent to ``/dev/null``, so a decoder that
cannot start shows up only as ``Could not read provided fasta sequence``. :func:`native_runtime_problems` is the pre-flight of
those three facts (a ``/usr/bin/perl`` that runs the modules, a decoder that starts), run before a native run asks for Phobius.
Neither Phobius binary is a macOS executable: on a Mac only the container route runs it (an amd64 image, emulated on Apple
silicon).

**What it cannot take.** InterProScan writes Phobius's FASTA without the sequences that hold ``B``, ``J``, ``O`` or ``Z``
or a character outside the protein alphabet (``WRITE_FASTA`` with ``"BJOZ"``; the release's ``docs/licensed_applications.md``: "Phobius skips sequences containing the
non-standard or ambiguous residues O, B, Z, or J"). A protein with one of them has no Phobius match, which is also what a
protein with neither a signal peptide nor a helix has; a run that includes Phobius records those proteins
(``results.phobius`` of its record, :func:`skipped_proteins`), so the two are told apart.

Phobius is the user's choice at ``funsuite setup`` (T668, decisions 77 and 78): a tool the user did not choose is "not chosen at
setup" and nothing that runs by default needs it; one the user chose is required, and its copy missing or broken fails the pre-flight
naming ``funsuite setup``.
"""

from __future__ import annotations

import os
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from . import licensed_tools
from .licensed_tools import PHOBIUS, package_health
from .reporting import TimeLimit, ToolTimeoutError, run_process

#: The InterProScan 6 application that runs Phobius (``appsConfig`` key; ``conf/applications.config`` names it ``Phobius``).
PHOBIUS_IPS_APPLICATION = "phobius"
#: The container InterProScan 6.0.3.0 runs it in (``modules/phobius/main.nf``).
PHOBIUS_IPS_CONTAINER = "interpro/phobius:1.01"
#: The directory the archive extracts, which InterProScan's ``appsConfig.phobius.dir`` names (below the installed root).
PHOBIUS_PROGRAM_DIR = "phobius"
#: The decoder InterProScan's rewrite of ``phobius.pl`` points at (a static x86-64 executable) and the banner it prints
#: (``decodeanhmm 1.2211d``, read from the user's copy on 2026-11-04) when started without a model.
PHOBIUS_DECODER = "decodeanhmm.64bit"
PHOBIUS_DECODER_VERSION = "1.2211d"
_DECODER_BANNER = re.compile(r"^decodeanhmm (\S+)", re.MULTILINE)
#: ``phobius.pl``'s interpreter (its first line) and the core Perl modules it loads (the ``use`` lines of the script).
PHOBIUS_PERL = "/usr/bin/perl"
PHOBIUS_PERL_MODULES: tuple[str, ...] = ("IPC::Open2", "Fcntl", "POSIX", "FindBin")
#: Residues InterProScan's ``WRITE_FASTA`` removes a sequence for when it writes Phobius's input (``modules/phobius/main.nf``) and the
#: protein alphabet it accepts otherwise (``FastaFile.PROTEIN_ALPHABET``, ``lib/uk/ac/ebi/interpro/FastaFile.groovy``: the 20 amino
#: acids, U, O, X, B, Z and J): a sequence with a residue outside ``ACDEFGHIKLMNPQRSTVWYUX`` is not given to Phobius.
PHOBIUS_FORBIDDEN_RESIDUES = "BJOZ"
PHOBIUS_ALPHABET = frozenset("ACDEFGHIKLMNPQRSTVWYUOXBZJ") - frozenset(PHOBIUS_FORBIDDEN_RESIDUES)


def phobius_dir() -> Path:
    """The installed copy (``FUNSUITE_PHOBIUS_DIR`` or ``third_party/phobius``): the root that holds the manifest and ``phobius/``.
    It may not exist: check :func:`check_phobius_health` first."""
    return licensed_tools.package_root(PHOBIUS.tool)


def phobius_program_dir() -> Path:
    """The directory InterProScan's ``appsConfig.phobius.dir`` must name: ``phobius/`` of the installed copy, the one that holds
    ``phobius.pl`` (the directory ``tar -zxf phobius101_linux.tgz`` makes)."""
    return phobius_dir() / PHOBIUS_PROGRAM_DIR


def interproscan_app_config() -> dict[str, dict[str, str]]:
    """``{"phobius": {"dir": <installed phobius/>}}``: the ``params.appsConfig`` entry of InterProScan's ``licensed.conf`` for this copy
    (``interproscan.bootstrap_interproscan`` writes the file; nothing is written here). Phobius has no mode."""
    return {PHOBIUS_IPS_APPLICATION: {"dir": str(phobius_program_dir())}}


def check_phobius_health(*, deep: bool = False) -> dict[str, Any]:
    """Health record of ``phobius`` (the ``check_tool_health`` shape).

    The installed copy: its manifest, the files InterProScan runs (``phobius.pl``, ``decodeanhmm.64bit``, the model and the options,
    the first two executable, ``phobius.pl`` unedited) and the size of every file the manifest lists; ``deep`` (``funsuite setup``,
    ``--check-only``) also compares every sha256. A tool the user did not choose at setup (T668): ``optional`` and "not chosen at setup"; one the user chose
    that is not installed is a failure. Nothing runs and nothing is downloaded; the container that runs it is InterProScan's and is verified with
    InterProScan, and the host side of a native run is :func:`native_runtime_problems`.
    """
    status = package_health(PHOBIUS.tool, deep=deep)
    if status["installed"] and not status["optional"]:
        status["assets"]["decoder_64bit"] = (phobius_program_dir() / PHOBIUS_DECODER).is_file()
    return status


def native_runtime_problems() -> list[str]:
    """Why a native run (no containers, Linux x86_64) of InterProScan's Phobius member would fail, from the host (``[]``: it would not):
    ``/usr/bin/perl`` is the interpreter of ``phobius.pl`` and must run the modules the script loads, and the installed
    ``decodeanhmm.64bit`` must start (a static x86-64 executable: not a noexec directory, not another architecture). The probes run
    nothing of Phobius's analysis and touch nothing but the files they read."""
    problems: list[str] = []
    perl = Path(PHOBIUS_PERL)
    if not (perl.is_file() and os.access(perl, os.X_OK)):
        problems.append(
            f"Phobius: {PHOBIUS_PERL} not found. phobius.pl starts with '#!{PHOBIUS_PERL} -w' and FunSuite never edits your copy; "
            "install the system Perl or leave Phobius out (funsuite interproscan --applications <members>)."
        )
    else:
        modules = "; ".join(f"use {name}" for name in PHOBIUS_PERL_MODULES)
        try:
            result = run_process(
                [PHOBIUS_PERL, "-e", f"{modules}; print qq(ok\\n)"],
                limit=TimeLimit.probe(f"the Perl modules {PHOBIUS_PERL} loads for phobius.pl"),
                capture_output=True,
                text=True,
                env=_perl_clean_env(),
            )
        except (OSError, ToolTimeoutError) as exc:
            problems.append(f"Phobius: the probe of {PHOBIUS_PERL} failed: {exc}")
        else:
            if result.returncode != 0 or "ok" not in result.stdout:
                lines = (result.stderr or result.stdout).strip().splitlines()
                problems.append(
                    f"Phobius: {PHOBIUS_PERL} cannot load {', '.join(PHOBIUS_PERL_MODULES)} (phobius.pl uses them): "
                    f"{lines[0] if lines else 'no message'}. Install the full system Perl (Debian and Ubuntu: the package 'perl', not only "
                    "'perl-base', which lacks FindBin: measured on ubuntu:22.04, 2026-11-04)."
                )
    decoder = phobius_program_dir() / PHOBIUS_DECODER
    if not decoder.is_file():
        problems.append(f"Phobius: {decoder} not found. {licensed_tools.install_hint(PHOBIUS.tool)}.")
        return problems
    try:
        result = run_process(
            [str(decoder)],
            limit=TimeLimit.probe(f"the Phobius decoder {decoder}"),
            capture_output=True,
            text=True,
            cwd=str(decoder.parent),
        )
    except (OSError, ToolTimeoutError) as exc:
        problems.append(
            f"Phobius: {decoder} does not start ({exc}). phobius.pl sends the decoder's standard error to /dev/null, so a run would end "
            "with 'Could not read provided fasta sequence'. It is a static x86-64 Linux executable: check that the directory is not "
            "mounted noexec and that this host is x86-64."
        )
        return problems
    found = _DECODER_BANNER.search(f"{result.stdout}\n{result.stderr}")
    if found is None:
        problems.append(
            f"Phobius: {decoder} started but states no 'decodeanhmm <version>' banner: it is not the decoder of Phobius 1.01 "
            f"(expected decodeanhmm {PHOBIUS_DECODER_VERSION})."
        )
    elif found.group(1) != PHOBIUS_DECODER_VERSION:
        problems.append(f"Phobius: {decoder} is decodeanhmm {found.group(1)}, not the {PHOBIUS_DECODER_VERSION} of Phobius 1.01.")
    return problems


def _perl_clean_env() -> dict[str, str]:
    """The calling environment without the Perl library variables that would change which modules ``/usr/bin/perl`` loads."""
    drop = {"PERL5LIB", "PERLLIB", "PERL5OPT", "PERL_LOCAL_LIB_ROOT", "PERL_MB_OPT", "PERL_MM_OPT"}
    return {key: value for key, value in os.environ.items() if key not in drop}


def skipped_proteins(proteins: Iterable[Any]) -> list[str]:
    """The ids (``gene_id``) of the proteins InterProScan does not give Phobius: those whose sequence (upper-cased, as InterProScan does)
    holds ``B``, ``J``, ``O`` or ``Z`` or a character outside the protein alphabet (:data:`PHOBIUS_ALPHABET`)."""
    return [str(protein.gene_id) for protein in proteins if not set(str(protein.sequence).upper()) <= PHOBIUS_ALPHABET]
