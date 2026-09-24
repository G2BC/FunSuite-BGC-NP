"""CASSIS and SMIPS: promoter-based fungal SM cluster prediction (upstream Perl CLIs).

Upstream tools: CASSIS (Cluster Assignment by Islands of Sites) and SMIPS (Secondary
Metabolites from InterProScan). Wolf T, Shelest V, Nath N, Shelest E. *CASSIS and SMIPS:
promoter-based prediction of secondary metabolite gene clusters in eukaryotic genomes.*
Bioinformatics 2016, 32(8):1138-1143, DOI 10.1093/bioinformatics/btv713;
https://sbi.hki-jena.de/cassis; https://github.com/lu-p-us/cassis and
https://github.com/lu-p-us/smips (GPL-3.0).

**CASSIS (T32): wrapped.** :func:`run_cassis` shells out to the upstream driver once per
anchor gene, from the tool's output directory::

    perl third_party/cassis/cassis.pl --annotation annotation.tsv --genome genome.fasta \\
        --dir . --anchor <id> --cluster <id> --prediction --meme 1.0e+005 --fimo 0.00006 \\
        --frequency 14 --gap-length 2 --num-cpus <n> --verbose

The wrapper prepares the two upstream inputs — the five-column TAB annotation
(``gene, contig, start, stop, strand``, sorted by contig and position; ``cassis.pl`` lines
504-566 and the clone's ``README``) and the genome multi-FASTA — converts the FunSuite
options to the exact spellings ``cassis.pl`` validates (lines 356-434: MEME E-value as
``d.de±ddd``, FIMO p-value as ``0.ddd``, frequency as an integer percentage 1-99, gap length
0-5), runs the driver and records every invocation in ``<sample>_cassis_runs.json``.
``cassis.pl`` itself runs MEME (``-dna -nostatus -mod anr -nmotifs 1 -minw 6 -maxw 12
-revcomp -evt <e>``) and FIMO, counts binding sites per promoter and delimits the cluster;
its results are the files it writes under ``<cluster>/`` (``CLUSTER/<anchor>_all_predictions
.csv``, ``fimo/<motif>/bs_per_promoter_fimo.csv``) and ``PROMOTERS/all_promoter_positions.csv``.
Nothing in this module scores a motif, counts a binding site or delimits a cluster, and
those files are not parsed yet (T33): no ``cassis_boundaries`` value is derived from them.

**Unverified on this host** (macOS/arm64): bioconda builds MEME < 5 (the only versions whose
FIMO writes the ``fimo.txt`` file ``cassis.pl`` reads, lines 1460-1518) for linux-64 only,
so the driver has never been executed end-to-end here. What was verified: the annotation
and genome files written by this module are accepted by the real ``cassis.pl`` (steps
0-3: settings, annotation, sequence, promoters) in a Perl environment built from
``workflow/envs/cassis.yaml`` (see ``tests/test_cassis.py``); the MEME/FIMO prediction run is
pending a Linux host with ``workflow/envs/meme.yaml``.

**SMIPS (T35): wrapped.** :func:`run_smips` writes the proteome of the genome to
``proteins.fasta`` (one protein per gene ID: the CDS ``/translation``, or the translation
derived from the sequence; the longest isoform; ``*`` stripped as ``smips.pl`` itself does,
lines 933-958) and the CDS outer spans to the five-column ``annotation.tsv``, runs InterProScan
on the proteome::

    interproscan.sh -i proteins.fasta -f tsv -o proteins.fasta.tsv \\
        -appl ProSitePatterns,SUPERFAMILY,Pfam,SMART,NCBIfam -iprlookup -cpu <n> -T <tmp> -dp

(the member databases of ``smips.pl`` line 305 — ``PrositePatterns,SuperFamily,PfamA,SMART,
TIGRFAM``, the names of InterProScan 5.19-5.33 — in the spellings of InterProScan 5.78, where
NCBIfam absorbed TIGRFAM; ``-f tsv`` only, because InterProScan dropped the ``html`` output of
that line and the upstream README calls it optional; ``-dp`` disables the online match lookup
so a run stays local) and then the upstream script on the TSV::

    perl third_party/smips/smips.pl proteins.fasta.tsv

which writes ``proteins.fasta.tsv.anchor_gene_domains.csv`` and
``proteins.fasta.tsv.anchor_genes.csv`` next to it (read by
``consolidation/parsers/smips.py``). A TSV computed elsewhere can be supplied instead of
running InterProScan (``--interproscan-tsv``), which is how ``smips.pl`` itself is normally
used; its rows are restricted to the proteins of this genome so that every anchor can be
placed. The anchor genes of the types the upstream batch script ``smips2cassis.pl`` forwards
to CASSIS are listed in ``<sample>_smips_anchors.txt`` (one ID per line, for ``funsuite cassis
--anchors-file``). :func:`classify_smips_anchor` stays as a reference transliteration of the
decision chain (lines 544-712 of clone ``cfbd7fc``) that only the tests call, to cross-check
the fixture; the anchor types the pipeline consumes come from ``smips.pl``.
``data/cassis/smips_domains.json`` keeps only the InterPro -> domain table of ``smips.pl``
(``%iprs``, lines 72-142).

``smips.pl`` calls ``keys`` on hash references (lines 515, 524-525, 545, 732, 754, 831-846
and 871), a syntax perl 5.24 removed, so it compiles only with perl 5.14-5.22:
``workflow/envs/smips.yaml`` pins ``perl <5.24`` and the pre-flight compiles the script
(``perl -c``). InterProScan is distributed for linux-64 only, so the InterProScan step is
**unverified on this host** (macOS/arm64); what was verified here is the wrapper on a TSV in
the InterProScan layout and the real ``smips.pl`` on it, in a perl 5.22 environment
(``tests/fixtures/smips``, README there).

Mandatory Rule: all downloads and configurations occur during installation and NOT during
initialization or pipeline execution. ``bootstrap_cassis`` (``funsuite setup`` /
``funsuite bootstrap-cassis``) clones the two upstream repositories; the Perl modules come
from ``workflow/envs/cassis.yaml`` / ``workflow/envs/smips.yaml`` (plus their
``*.post-deploy.sh`` for the CPAN-only ones) and the MEME Suite from ``workflow/envs/meme.yaml``
when those environments are created. ``bootstrap_interproscan`` (``funsuite setup``, T34)
installs InterProScan 5.78-109.0 with its data into ``third_party/interproscan-5.78-109.0/`` on
linux-64 (the EBI tarball, about 7.0 GB, md5-pinned) and downloads nothing elsewhere; the Java 11
that ``interproscan.sh`` runs comes from ``workflow/envs/smips.yaml``. The pre-flight
(:func:`check_interproscan`) requires ``interproscan.sh``, its release, the data files of the
member databases SMIPS runs (read from the install's own properties) and Java >= 11. The live
install and an InterProScan run are **unverified on this host** (macOS/arm64).
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import logging
import math
import os
import platform
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqRecord import SeqRecord

from .base import BaseTool, extract_sample_name, registry, resolve_tool_output_dir
from .consolidation.genome_io import (
    create_records_from_fasta_gff,
    derive_cds_translation,
    feature_is_pseudo,
)
from .consolidation.parsers.smips import (
    SMIPS_ANCHOR_DOMAINS_SUFFIX,
    SMIPS_ANCHOR_GENES_SUFFIX,
    read_smips_anchor_genes,
)
from .reporting import PipelineReporter

logger = logging.getLogger(__name__)

# Upstream source repositories (cloned by ``bootstrap_cassis``)
CASSIS_REPO_URL = "https://github.com/lu-p-us/cassis.git"
SMIPS_REPO_URL = "https://github.com/lu-p-us/smips.git"

#: Citation recorded in every run manifest.
CASSIS_CITATION = (
    "Wolf T, Shelest V, Nath N, Shelest E. CASSIS and SMIPS: promoter-based prediction of "
    "secondary metabolite gene clusters in eukaryotic genomes. Bioinformatics. "
    "2016;32(8):1138-1143. doi:10.1093/bioinformatics/btv713"
)

#: Provenance label of everything ``cassis.pl`` writes (an upstream tool, not a heuristic).
CASSIS_METHOD = "cassis"

# Upstream defaults (``cassis.pl`` lines 165-175 and 356-399).
CASSIS_DEFAULT_GAP_LENGTH = 2
CASSIS_DEFAULT_FREQUENCY = 14
CASSIS_DEFAULT_MEME_EVALUE = 1.0e5
CASSIS_DEFAULT_FIMO_PVALUE = 0.00006

#: Non-core Perl modules imported by ``cassis.pl`` (lines 49-63) and ``cassis_meme.pl``
#: (line 16). ``Getopt::Long``, ``File::Path``, ``File::Basename``, ``File::Copy`` and
#: ``File::Compare`` ship with Perl and are not probed.
CASSIS_PERL_MODULES: tuple[str, ...] = (
    "Bio::SeqIO",
    "File::Copy::Recursive",
    "File::Which",
    "IPC::System::Simple",
    "List::AllUtils",
    "Parallel::ForkManager",
    "Roman",
    "Sys::CpuAffinity",
    "Text::Autoformat",
    "Text::CSV",
    "XML::LibXML",
)

#: MEME Suite binaries ``cassis.pl`` resolves with ``File::Which`` (lines 310, 377).
MEME_BINARIES: tuple[str, ...] = ("meme", "fimo")

#: MEME Suite version the CASSIS web server ran (``third_party/cassis/changelog.md``,
#: 2019-03-08) and the one ``workflow/envs/meme.yaml`` pins.
MEME_SUPPORTED_VERSION = "4.12.0"

#: File names of the two upstream inputs inside the tool's output directory.
ANNOTATION_FILE_NAME = "annotation.tsv"
GENOME_FILE_NAME = "genome.fasta"

#: ``<sample>_cassis_runs.json``: one record per ``cassis.pl`` invocation.
RUNS_MANIFEST_SUFFIX = "_cassis_runs.json"

#: Character class ``cassis.pl`` accepts for ``--anchor`` and ``--cluster`` (lines 271, 277).
_CASSIS_ID_RE = re.compile(r"^[-\w.:]+$")

#: Ordinary gene names are not validated upstream (tRNA names such as ``Afu1tD(GUC)1`` pass),
#: but a few characters do break the driver: whitespace (TAB-separated file, ``@$row``
#: checks), ``+`` (joins the two genes of a shared promoter, lines 1287 and 2010) and ``/``
#: (gene names become the ``CLUSTER/<first>_to_<last>/`` directory).
_GENE_ID_BAD_CHARS_RE = re.compile(r"[\s+/]")

#: ``cassis.pl`` writes promoter FASTA headers as ``<gene>__<len>_bp__contig_<contig>`` and
#: recovers the gene from FIMO output by cropping at the first ``__`` (lines 1287, 1556);
#: a gene ID containing ``__`` would be attributed to the wrong promoter.
_CASSIS_ID_FORBIDDEN = "__"

_MEME_EVALUE_RE = re.compile(r"^\d\.\de[+-]\d{3}$")  # cassis.pl line 389
_FIMO_PVALUE_RE = re.compile(r"^0\.\d+$")  # cassis.pl line 364

_GENBANK_SUFFIXES = {".gbk", ".gbff", ".genbank", ".gb"}
_FASTA_SUFFIXES = {".fna", ".fa", ".fasta"}
_GFF_SUFFIXES = {".gff", ".gff3"}
_GENBANK_ID_QUALIFIERS = ("locus_tag", "gene", "ID", "Name", "protein_id")
_GFF_ID_ATTRIBUTES = ("locus_tag", "ID", "Name", "gene")

#: Provenance label of everything ``smips.pl`` writes (an upstream tool, not a heuristic).
SMIPS_METHOD = "smips"

#: Non-core Perl modules imported by ``smips.pl`` (lines 44-56). ``Getopt::Long``,
#: ``List::Util``, ``Scalar::Util``, ``File::Basename`` and ``Data::Dumper`` ship with perl.
SMIPS_PERL_MODULES: tuple[str, ...] = (
    "Bio::SeqIO",
    "File::Which",
    "IPC::System::Simple",
    "Sort::Naturally",
    "Text::Autoformat",
    "Text::CSV",
)

#: First perl release that rejects ``keys $hashref`` (``smips.pl`` lines 515, 524-525, 545,
#: 732, 754, 831-846, 871): the script compiles only with an older perl.
SMIPS_PERL_MAX_VERSION = "5.24"

#: InterProScan entry point: the EBI tarball, the bioconda package and the official image all
#: expose it under this name.
INTERPROSCAN_EXECUTABLE = "interproscan.sh"

#: Member databases ``smips.pl`` runs InterProScan with (line 305: ``PrositePatterns,
#: SuperFamily,PfamA,SMART,TIGRFAM``), spelled as InterProScan 5.78 names them
#: (``NCBIfam`` absorbed TIGRFAM). Unverified against a live InterProScan on this host.
INTERPROSCAN_APPLICATIONS: tuple[str, ...] = (
    "ProSitePatterns",
    "SUPERFAMILY",
    "Pfam",
    "SMART",
    "NCBIfam",
)

#: The only InterProScan output ``smips.pl`` reads (line 259); the ``html`` of line 305 was
#: removed from InterProScan and is optional per the upstream README.
INTERPROSCAN_FORMAT = "tsv"

#: InterProScan release ``bootstrap_interproscan`` installs and the pre-flight requires. "InterProScan
#: 5.78-109.0 is the final release of InterProScan 5" (HowToDownload, read 2026-09-24); it is also
#: the release of ``workflow/containers/interproscan.def`` (T06) and of the ``-appl`` spellings above.
INTERPROSCAN_VERSION = "5.78-109.0"

#: The full EBI tarball (code and data) of https://interproscan-docs.readthedocs.io/en/v5/
#: HowToDownload.html, with its ``Content-Length`` and published md5 (read 2026-09-24). The md5 is
#: pinned here so that a replaced file is refused even when its companion ``.md5`` changed with it.
INTERPROSCAN_TARBALL = f"interproscan-{INTERPROSCAN_VERSION}-64-bit.tar.gz"
INTERPROSCAN_URL = (
    f"https://ftp.ebi.ac.uk/pub/software/unix/iprscan/5/{INTERPROSCAN_VERSION}/{INTERPROSCAN_TARBALL}"
)
INTERPROSCAN_TARBALL_MD5 = "3bb9a0794e9d69a0418a5298cdb04445"
INTERPROSCAN_TARBALL_BYTES = 7_037_746_512

#: ``interproscan.sh`` runs the ``java`` on PATH (``type -p java``) and exits below this major
#: version ("Java version 11 is required to run InterProScan"); InstallationRequirements names
#: Java JDK/JRE 11.
INTERPROSCAN_JAVA_MIN_MAJOR = 11

#: Inside ``interproscan-5.jar``: the Maven record of its release (``version=``) and the built-in
#: property defaults that ``interproscan.properties`` overrides.
_INTERPROSCAN_JAR = "interproscan-5.jar"
_INTERPROSCAN_POM = "META-INF/maven/uk.ac.ebi.interpro.scan/jms-implementation/pom.properties"
_INTERPROSCAN_DEFAULT_PROPERTIES = "application-default.properties"

#: Data files behind each member database of :data:`INTERPROSCAN_APPLICATIONS`: the property keys
#: its job reads (``spring/jobs/job{PrositePatterns,SuperFamily,Pfam,SMART,NCBIfam}-context.xml``
#: of ``interproscan-5.jar`` 5.78-109.0, values in ``application-default.properties``, e.g.
#: ``pfam-a.hmm.path=${data.directory}/pfam/38.2/pfam_a.hmm``).
INTERPROSCAN_APPLICATION_DATA: dict[str, tuple[str, ...]] = {
    "ProSitePatterns": ("prosite.patterns.models.path", "prosite.evaluator.models.path"),
    "SUPERFAMILY": (
        "superfamily.hmm.path",
        "superfamily.self.hits.path",
        "superfamily.cla.path",
        "superfamily.model.tab.path",
        "superfamily.pdbj95d.path",
    ),
    "Pfam": ("pfam-a.hmm.path", "pfam-a.dat.path"),
    "SMART": ("smart.hmm.bin.path",),
    "NCBIfam": ("ncbifam.hmm.path",),
}

#: The upstream ``setup.py`` runs ``hmmpress`` on every ``*hmm.path`` except these and treats an
#: HMM file as ready when these four index files exist (``is_ready``).
_INTERPROSCAN_UNPRESSED_KEYS = frozenset({"binary.tmhmm.path", "funfam.hmm.path", "smart.hmm.path"})
_HMMPRESS_SUFFIXES = (".h3m", ".h3i", ".h3f", ".h3p")

#: File names inside ``results/<sample>/smips/``. ``smips.pl`` names the InterProScan TSV
#: after the FASTA (line 309) and writes its two tables next to the TSV (lines 509, 790).
SMIPS_PROTEINS_FILE = "proteins.fasta"
SMIPS_INTERPROSCAN_TSV = "proteins.fasta.tsv"
SMIPS_INTERPROSCAN_LOG = "interproscan.log"
SMIPS_TEMP_DIR = "interproscan_tmp"
SMIPS_LOG = "smips.log"

#: ``<sample>_smips_runs.json``: the InterProScan and smips.pl invocations of one run.
SMIPS_RUNS_MANIFEST_SUFFIX = "_smips_runs.json"

#: ``<sample>_smips_anchors.txt``: anchor gene IDs of the types ``smips2cassis.pl`` forwards
#: to ``cassis.pl`` (``SMIPS_CASSIS_ANCHOR_TYPES`` of the parser), for ``--anchors-file``.
SMIPS_ANCHORS_FILE_SUFFIX = "_smips_anchors.txt"

#: Domain labels ``smips.pl`` counts as PKS-type when it decides hybrids (``MT`` is
#: commented out upstream and therefore excluded here too).
SMIPS_PKS_DOMAINS: frozenset[str] = frozenset({"KS", "AT", "Cyc", "KR", "DH", "ER"})

#: Domain labels ``smips.pl`` counts as NRPS-type when it decides hybrids.
SMIPS_NRPS_DOMAINS: frozenset[str] = frozenset({"A", "C"})

__all__ = [
    "ANNOTATION_FILE_NAME",
    "CASSIS_CITATION",
    "CASSIS_DEFAULT_FIMO_PVALUE",
    "CASSIS_DEFAULT_FREQUENCY",
    "CASSIS_DEFAULT_GAP_LENGTH",
    "CASSIS_DEFAULT_MEME_EVALUE",
    "CASSIS_METHOD",
    "CASSIS_PERL_MODULES",
    "CASSIS_REPO_URL",
    "GENOME_FILE_NAME",
    "INTERPROSCAN_APPLICATIONS",
    "INTERPROSCAN_APPLICATION_DATA",
    "INTERPROSCAN_EXECUTABLE",
    "INTERPROSCAN_FORMAT",
    "INTERPROSCAN_JAVA_MIN_MAJOR",
    "INTERPROSCAN_TARBALL_BYTES",
    "INTERPROSCAN_TARBALL_MD5",
    "INTERPROSCAN_URL",
    "INTERPROSCAN_VERSION",
    "MEME_BINARIES",
    "MEME_SUPPORTED_VERSION",
    "RUNS_MANIFEST_SUFFIX",
    "SMIPS_ANCHORS_FILE_SUFFIX",
    "SMIPS_INTERPROSCAN_TSV",
    "SMIPS_METHOD",
    "SMIPS_NRPS_DOMAINS",
    "SMIPS_PERL_MAX_VERSION",
    "SMIPS_PERL_MODULES",
    "SMIPS_PKS_DOMAINS",
    "SMIPS_PROTEINS_FILE",
    "SMIPS_REPO_URL",
    "SMIPS_RUNS_MANIFEST_SUFFIX",
    "CASSISTool",
    "CassisGene",
    "CassisInputs",
    "SMIPSTool",
    "SmipsInputs",
    "SmipsProtein",
    "bootstrap_cassis",
    "bootstrap_interproscan",
    "build_cassis_command",
    "build_interproscan_command",
    "build_smips_command",
    "cassis_assets_dir",
    "cassis_manifest_path",
    "check_cassis_assets",
    "check_cassis_perl_modules",
    "check_interproscan",
    "classify_smips_anchor",
    "find_interproscan",
    "find_meme_binaries",
    "format_fimo_pvalue",
    "format_meme_evalue",
    "frequency_cutoff_percent",
    "get_packaged_cassis_dir",
    "interproscan_data_problems",
    "interproscan_dir",
    "interproscan_host_supported",
    "interproscan_installed_version",
    "interproscan_java_problem",
    "interproscan_properties",
    "interproscan_unsupported_host_hint",
    "interproscan_version_problem",
    "is_cassis_complete",
    "is_smips_complete",
    "java_major_version",
    "load_cassis_manifest",
    "load_smips_manifest",
    "managed_interproscan_dir",
    "meme_bin_dir",
    "perl_executable",
    "prepare_cassis",
    "prepare_smips",
    "read_anchors_file",
    "read_cassis_inputs",
    "read_smips_proteins",
    "resolve_anchors",
    "run_cassis",
    "run_smips",
    "smips_manifest_path",
    "smips_options_from_kwargs",
    "smips_pl_compile_error",
    "third_party_dir",
    "upstream_cassis_dir",
    "upstream_cassis_meme_script",
    "upstream_cassis_script",
    "upstream_smips_script",
    "validate_gap_length",
    "verify_cassis_dependencies",
    "verify_smips_dependencies",
    "write_cassis_annotation",
    "write_cassis_genome",
    "write_smips_proteins",
]


# ==============================================================================
# Asset paths (Strict Zero-Download Rules)
# ==============================================================================


def cassis_assets_dir() -> Path:
    """Directory where managed CASSIS/SMIPS assets are stored (``FUNSUITE_CASSIS_DIR``)."""
    override = os.environ.get("FUNSUITE_CASSIS_DIR")
    if override:
        return Path(override).expanduser().resolve()
    return Path.home() / ".funsuite" / "cassis"


def get_packaged_cassis_dir() -> Path | None:
    """Directory of the bundled ``data/cassis`` reference files, if present."""
    pkg_dir = Path(__file__).parent / "data" / "cassis"
    if pkg_dir.is_dir():
        return pkg_dir
    return None


def third_party_dir() -> Path:
    """Repository-level ``third_party/`` directory holding the upstream clones."""
    return Path(__file__).resolve().parents[2] / "third_party"


def upstream_cassis_dir() -> Path:
    """Upstream CASSIS clone (``third_party/cassis``)."""
    return third_party_dir() / "cassis"


def upstream_cassis_script() -> Path | None:
    """Path to the upstream ``cassis.pl``, or ``None``."""
    script = upstream_cassis_dir() / "cassis.pl"
    return script if script.is_file() else None


def upstream_cassis_meme_script() -> Path | None:
    """Path to ``cassis_meme.pl``, which ``cassis.pl`` requires from its own directory."""
    script = upstream_cassis_dir() / "cassis_meme.pl"
    return script if script.is_file() else None


def upstream_smips_script() -> Path | None:
    """Path to the upstream ``smips.pl`` (``third_party/smips``), or ``None``."""
    script = third_party_dir() / "smips" / "smips.pl"
    return script if script.is_file() else None


def check_cassis_assets() -> bool:
    """True when both upstream clones (``cassis.pl`` and ``smips.pl``) are present."""
    return upstream_cassis_script() is not None and upstream_smips_script() is not None


# ==============================================================================
# Binaries: perl (+ modules) and the MEME Suite
# ==============================================================================


def perl_executable() -> str | None:
    """``perl`` on PATH (the one of the activated environment), or ``None``."""
    return shutil.which("perl")


def check_cassis_perl_modules(
    perl: str | None = None, modules: Sequence[str] = CASSIS_PERL_MODULES
) -> list[str]:
    """Return the ``modules`` (default :data:`CASSIS_PERL_MODULES`) that ``perl`` cannot load.

    One ``perl -e`` probe; every module is reported when perl itself is unusable. Nothing is
    installed here: the modules come from ``workflow/envs/cassis.yaml`` / ``smips.yaml``
    (conda packages) and their ``*.post-deploy.sh`` (the CPAN-only ones) at env creation.
    """
    perl = perl or perl_executable()
    if perl is None:
        return list(modules)
    probe = 'for my $m (@ARGV) { eval "require $m; 1" or print "$m\\n" }'
    try:
        proc = subprocess.run(
            [perl, "-e", probe, *modules],
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
    except (OSError, subprocess.SubprocessError):
        return list(modules)
    if proc.returncode != 0:
        return list(modules)
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def smips_pl_compile_error(perl: str | None = None, script: Path | None = None) -> str | None:
    """Compile ``smips.pl`` with ``perl -c``; return the diagnostic, or ``None`` when it compiles.

    ``-c`` stops after compilation (``usage()`` and the InterProScan call are never reached),
    so this catches both a missing module and the perl version: perl >= 5.24 aborts with
    ``Experimental keys on scalar is now forbidden`` (line 515), older perls only warn.
    """
    perl = perl or perl_executable()
    script = script or upstream_smips_script()
    if perl is None:
        return "perl not found on PATH"
    if script is None:
        return f"smips.pl not found ({third_party_dir() / 'smips'})"
    try:
        proc = subprocess.run(
            [perl, "-c", str(script)], capture_output=True, text=True, check=False, timeout=120
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return f"perl -c {script} could not run: {exc}"
    if proc.returncode == 0:
        return None
    lines = [
        line.strip()
        for line in (proc.stderr or proc.stdout).splitlines()
        if line.strip() and "is experimental" not in line
    ]
    return "; ".join(lines[-3:]) or f"perl -c exited with status {proc.returncode}"


def managed_interproscan_dir() -> Path:
    """Where ``bootstrap_interproscan`` unpacks the EBI tarball (``third_party/interproscan-<v>/``)."""
    return third_party_dir() / f"interproscan-{INTERPROSCAN_VERSION}"


def interproscan_dir() -> Path:
    """Directory expected to hold ``interproscan.sh``: ``FUNSUITE_INTERPROSCAN_DIR``, else the
    install of ``funsuite setup`` (:func:`managed_interproscan_dir`)."""
    override = os.environ.get("FUNSUITE_INTERPROSCAN_DIR")
    if override:
        return Path(override).expanduser().resolve()
    return managed_interproscan_dir()


def find_interproscan(explicit: str | Path | None = None) -> str | None:
    """Resolve ``interproscan.sh``: an explicit path, then :func:`interproscan_dir`, then PATH.

    ``explicit`` may name the script or its directory. Nothing is installed here: InterProScan
    and its data are installed by ``funsuite setup`` (:func:`bootstrap_interproscan`).
    """
    if explicit:
        candidate = Path(explicit).expanduser()
        if candidate.is_dir():
            candidate = candidate / INTERPROSCAN_EXECUTABLE
        return str(candidate.resolve()) if candidate.is_file() else None
    directory = interproscan_dir()
    if (directory / INTERPROSCAN_EXECUTABLE).is_file():
        return str(directory / INTERPROSCAN_EXECUTABLE)
    return shutil.which(INTERPROSCAN_EXECUTABLE)


def interproscan_host_supported() -> bool:
    """True on linux-64, the only platform InterProScan 5 ships for (InstallationRequirements:
    64-bit Linux; "There are no versions planned for Windows or Apple (MAC OS X)")."""
    return sys.platform.startswith("linux") and platform.machine().lower() in {"x86_64", "amd64"}


def interproscan_unsupported_host_hint() -> str:
    """What remains on a host InterProScan does not support: nothing is downloaded there."""
    return (
        f"InterProScan is linux-64 only; not installable here ({sys.platform}/{platform.machine()}). "
        "Run SMIPS on a Linux/HPC host, where 'funsuite setup' installs it; through the InterProScan "
        "container route (T76); or on an InterProScan TSV computed elsewhere "
        "(smips.interproscan_tsv / --interproscan-tsv)."
    )


def java_major_version(java: str) -> int | None:
    """Java major version as ``interproscan.sh`` derives it, or ``None`` when java gives none.

    The script runs ``java -Xms32M -Xmx32M -version``, keeps the quoted string of the line that
    contains ``version``, cuts it at ``;`` and at the first ``.``: ``"11.0.23"`` is 11, ``"17"``
    is 17 and ``"1.8.0_392"`` is 1 (below 11, as upstream reads it).
    """
    try:
        proc = subprocess.run(
            [java, "-Xms32M", "-Xmx32M", "-version"],
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    for line in (proc.stderr + proc.stdout).splitlines():
        fields = line.split('"')
        if "version" in line and len(fields) > 2:
            major = fields[1].split(";")[0].split(".")[0]
            return int(major) if major.isdigit() else None
    return None


def interproscan_java_problem() -> str | None:
    """Why the ``java`` on PATH cannot run ``interproscan.sh``, or ``None`` when it can."""
    java = shutil.which("java")
    provider = (
        "It comes from workflow/envs/smips.yaml (openjdk 11, conda env 'funsuite-smips') when "
        "that environment is created; nothing is installed at run time."
    )
    if java is None:
        return (
            f"Required binary 'java' (>= {INTERPROSCAN_JAVA_MIN_MAJOR}) not found on PATH: "
            f"interproscan.sh runs InterProScan with the java on PATH. {provider}"
        )
    major = java_major_version(java)
    if major is None:
        return (
            f"'{java} -version' reports no Java version (no usable Java runtime): interproscan.sh "
            f"needs Java >= {INTERPROSCAN_JAVA_MIN_MAJOR} on PATH. {provider}"
        )
    if major < INTERPROSCAN_JAVA_MIN_MAJOR:
        return (
            f"'{java}' is Java {major}: interproscan.sh requires Java "
            f">= {INTERPROSCAN_JAVA_MIN_MAJOR}. {provider}"
        )
    return None


def _parse_properties(text: str) -> dict[str, str]:
    """``key=value`` lines, read as InterProScan's own ``setup.py`` reads them (``load_properties``)."""
    properties: dict[str, str] = {}
    for line in map(str.strip, text.splitlines()):
        if not line or line[0] == "#":
            continue
        key, sep, value = line.partition("=")
        if sep:
            properties[key.strip()] = value.strip()
    return properties


def _read_jar_entry(install_dir: Path, entry: str) -> str | None:
    try:
        with zipfile.ZipFile(install_dir / _INTERPROSCAN_JAR) as jar:
            return jar.read(entry).decode("utf-8", errors="replace")
    except (OSError, KeyError, zipfile.BadZipFile):
        return None


def interproscan_installed_version(install_dir: Path) -> str | None:
    """Release recorded in ``interproscan-5.jar`` (its Maven ``pom.properties``), or ``None``."""
    text = _read_jar_entry(install_dir, _INTERPROSCAN_POM)
    return _parse_properties(text).get("version") if text is not None else None


def interproscan_properties(install_dir: Path) -> dict[str, str]:
    """Runtime properties of the install in ``install_dir``, resolved as InterProScan resolves them.

    ``spring/spring-properties-context.xml`` of ``interproscan-5.jar`` starts from the jar's
    ``application-default.properties`` and overrides it with ``interproscan.properties`` (read
    from the install directory, where ``interproscan.sh`` changes to), then
    ``~/.interproscan-5/interproscan.properties``, then ``$INTERPROSCAN_CONF`` (passed by
    ``interproscan.sh`` as ``-Dsystem.interproscan.properties``). ``${key}`` placeholders are
    expanded; relative paths stay relative to ``install_dir``.
    """
    properties = _parse_properties(_read_jar_entry(install_dir, _INTERPROSCAN_DEFAULT_PROPERTIES) or "")
    overrides = [
        install_dir / "interproscan.properties",
        Path.home() / ".interproscan-5" / "interproscan.properties",
    ]
    if os.environ.get("INTERPROSCAN_CONF"):
        overrides.append(Path(os.environ["INTERPROSCAN_CONF"]).expanduser())
    for path in overrides:
        if path.is_file():
            properties.update(_parse_properties(path.read_text(encoding="utf-8", errors="replace")))

    placeholder = re.compile(r"\$\{([^}]+)\}")

    def expand(value: str) -> str:
        for _ in range(10):  # nested placeholders (bin.directory inside another value)
            expanded = placeholder.sub(lambda m: properties.get(m.group(1), m.group(0)), value)
            if expanded == value:
                break
            value = expanded
        return value

    return {key: expand(value) for key, value in properties.items()}


def _install_path(install_dir: Path, value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else install_dir / path


def interproscan_version_problem(install_dir: Path) -> str | None:
    """Why the install in ``install_dir`` is not :data:`INTERPROSCAN_VERSION`, or ``None``."""
    version = interproscan_installed_version(install_dir)
    if version == INTERPROSCAN_VERSION:
        return None
    found = (
        f"release {version}"
        if version
        else f"no readable release ({_INTERPROSCAN_JAR} missing or without {_INTERPROSCAN_POM})"
    )
    return (
        f"InterProScan in {install_dir} is {found}; SMIPS requires {INTERPROSCAN_VERSION}, the "
        "release its member-database names and data layout are pinned to. Run 'funsuite setup' "
        f"on linux-64 (installs it into {managed_interproscan_dir()}) or point "
        f"FUNSUITE_INTERPROSCAN_DIR / smips.interproscan at a {INTERPROSCAN_VERSION} install."
    )


def interproscan_data_problems(
    install_dir: Path, applications: Sequence[str] = INTERPROSCAN_APPLICATIONS
) -> list[str]:
    """What is missing from the data directory of the install in ``install_dir``.

    Checks, for each member database in ``applications``, the files its job reads
    (:data:`INTERPROSCAN_APPLICATION_DATA`, resolved through :func:`interproscan_properties`),
    and the ``hmmpress`` indices the upstream ``setup.py`` writes next to the HMM files.
    """
    properties = interproscan_properties(install_dir)
    data_dir = _install_path(install_dir, properties.get("data.directory", "data"))
    reinstall = (
        "Its data comes with the full EBI tarball: run 'funsuite setup' on linux-64 (or reinstall "
        "that install with its data) during installation; a TSV computed elsewhere "
        "(--interproscan-tsv / smips.interproscan_tsv) needs no InterProScan."
    )
    if not data_dir.is_dir():
        problem = (
            f"InterProScan data directory missing: {data_dir} (data.directory of "
            f"{install_dir / INTERPROSCAN_EXECUTABLE}). {reinstall}"
        )
        return [problem]
    by_name = {name.lower(): name for name in INTERPROSCAN_APPLICATION_DATA}
    missing: list[str] = []
    unindexed: list[str] = []
    for application in applications:
        name = by_name.get(application.lower())
        for key in INTERPROSCAN_APPLICATION_DATA.get(name or "", ()):
            value = properties.get(key)
            if not value:
                missing.append(f"{name}: property '{key}' is not set")
                continue
            path = _install_path(install_dir, value)
            if not path.exists():
                missing.append(f"{name}: {path}")
            elif (
                "hmm.path" in key
                and key not in _INTERPROSCAN_UNPRESSED_KEYS
                and path.is_file()
                and not all(Path(f"{path}{suffix}").is_file() for suffix in _HMMPRESS_SUFFIXES)
            ):
                unindexed.append(str(path))
    problems: list[str] = []
    if missing:
        problems.append(
            f"InterProScan data incomplete in {data_dir}: {'; '.join(missing)}. {reinstall}"
        )
    if unindexed:
        problems.append(
            f"InterProScan HMM databases not indexed (no {'/'.join(_HMMPRESS_SUFFIXES)} files): "
            f"{', '.join(unindexed)}. Run 'python3 setup.py -f interproscan.properties' in "
            f"{install_dir} during installation ('funsuite setup' does)."
        )
    return problems


def check_interproscan(explicit: str | Path | None = None) -> dict[str, list[str]]:
    """InterProScan pre-flight of SMIPS, one problem list per item (all empty: ready).

    Items: ``interproscan.sh`` (resolved by :func:`find_interproscan`), ``interproscan_version``
    and ``interproscan_data`` of the install it belongs to (its own directory after symlinks,
    which is where ``interproscan.sh`` changes to), and ``java`` (>= 11 on PATH). The version and
    data of a missing install are not evaluated. Nothing is downloaded.
    """
    checks: dict[str, list[str]] = {
        INTERPROSCAN_EXECUTABLE: [],
        "interproscan_version": [],
        "interproscan_data": [],
        "java": [],
    }
    executable = find_interproscan(explicit)
    if executable is None:
        expected = Path(explicit).expanduser() if explicit else interproscan_dir()
        if expected.name == INTERPROSCAN_EXECUTABLE:
            expected = expected.parent
        where = (
            f"at {explicit}"
            if explicit
            else f"in {expected} (FUNSUITE_INTERPROSCAN_DIR, else the 'funsuite setup' install) or on PATH"
        )
        action = (
            interproscan_unsupported_host_hint()
            if not interproscan_host_supported()
            else (
                f"Run 'funsuite setup' during installation (downloads about 7.0 GB and installs it "
                f"into {managed_interproscan_dir()}), or point FUNSUITE_INTERPROSCAN_DIR / "
                "smips.interproscan / --interproscan at an install; a TSV computed elsewhere "
                "(--interproscan-tsv / smips.interproscan_tsv) needs no InterProScan."
            )
        )
        checks[INTERPROSCAN_EXECUTABLE].append(
            f"InterProScan {INTERPROSCAN_VERSION} ('{INTERPROSCAN_EXECUTABLE}') not found {where}, "
            f"so its data directory ({expected / 'data'}) cannot be checked either. {action}"
        )
    else:
        install_dir = Path(executable).resolve().parent
        version_problem = interproscan_version_problem(install_dir)
        if version_problem:
            checks["interproscan_version"].append(version_problem)
        checks["interproscan_data"] = interproscan_data_problems(install_dir)
    java_problem = interproscan_java_problem()
    if java_problem:
        checks["java"].append(java_problem)
    return checks


def meme_bin_dir(explicit: str | Path | None = None) -> Path | None:
    """Directory holding the MEME Suite binaries, or ``None`` for a plain PATH lookup.

    An explicit value (``--meme-bin-dir`` / ``cassis.meme_bin_dir``) beats the
    ``FUNSUITE_MEME_DIR`` environment variable. Both name the ``bin/`` directory of the
    ``funsuite-meme`` environment (``workflow/envs/meme.yaml``), which cannot be merged into
    the rule environment: bioconda builds MEME 4.12.0 against Python 3.6 / Perl 5.26.
    """
    raw = explicit or os.environ.get("FUNSUITE_MEME_DIR")
    if not raw:
        return None
    return Path(raw).expanduser().resolve()


def find_meme_binaries(explicit_dir: str | Path | None = None) -> dict[str, str | None]:
    """Resolve ``meme`` and ``fimo`` from :func:`meme_bin_dir` first, then PATH."""
    extra = meme_bin_dir(explicit_dir)
    search = None
    if extra is not None:
        search = os.pathsep.join([str(extra), os.environ.get("PATH", "")])
    return {binary: shutil.which(binary, path=search) for binary in MEME_BINARIES}


# ==============================================================================
# Pre-flight (zero downloads)
# ==============================================================================


def verify_cassis_dependencies(meme_dir: str | Path | None = None) -> list[str]:
    """Inspect the environment for everything ``run_cassis`` needs; nothing is downloaded.

    Returns human-readable problems (empty when ready): biopython (input preparation), the
    upstream clone with ``cassis.pl`` and ``cassis_meme.pl``, ``perl`` with the modules the
    scripts import, and the ``meme`` / ``fimo`` binaries.
    """
    missing: list[str] = []

    if importlib.util.find_spec("Bio") is None:
        missing.append(
            "Missing Python package 'biopython' (installed when the environment is created "
            "from environment.yml or workflow/envs/cassis.yaml; nothing is installed at run time)"
        )

    if upstream_cassis_script() is None or upstream_cassis_meme_script() is None:
        missing.append(
            f"Upstream CASSIS clone missing or incomplete ({upstream_cassis_dir()}: cassis.pl "
            "and cassis_meme.pl). Run 'funsuite setup' or 'funsuite bootstrap-cassis' during "
            "installation."
        )

    perl = perl_executable()
    if perl is None:
        missing.append(
            "Required binary 'perl' not found on PATH: it is installed when the environment is "
            "created from workflow/envs/cassis.yaml (conda env 'funsuite-cassis'); nothing is "
            "installed at run time."
        )
    else:
        modules = check_cassis_perl_modules(perl)
        if modules:
            missing.append(
                f"Perl modules required by cassis.pl are missing from {perl}: "
                f"{', '.join(modules)}. They are installed when workflow/envs/cassis.yaml is "
                "created (conda packages, plus workflow/envs/cassis.post-deploy.sh for the "
                "CPAN-only ones); nothing is installed at run time."
            )

    extra = meme_bin_dir(meme_dir)
    where = f"PATH or {extra}" if extra is not None else "PATH"
    for binary, found in find_meme_binaries(meme_dir).items():
        if found is None:
            missing.append(
                f"Required binary '{binary}' (MEME Suite {MEME_SUPPORTED_VERSION}) not found on "
                f"{where}: create workflow/envs/meme.yaml (conda env 'funsuite-meme') during "
                "installation and point FUNSUITE_MEME_DIR or --meme-bin-dir at its bin/ "
                "directory. cassis.pl needs MEME < 5 (FIMO must write fimo.txt)."
            )

    return missing


def verify_smips_dependencies(
    interproscan: str | Path | None = None,
    interproscan_tsv: str | Path | None = None,
) -> list[str]:
    """Pre-flight of the SMIPS wrapper: biopython, the ``smips.pl`` clone, a perl that loads
    its modules and compiles it, and InterProScan (:func:`check_interproscan`: the script, its
    release, its data and Java >= 11), or the TSV supplied in its place, which needs none of it."""
    missing: list[str] = []
    if importlib.util.find_spec("Bio") is None:
        missing.append(
            "Missing Python package 'biopython' (installed when the environment is created "
            "from environment.yml or workflow/envs/smips.yaml; nothing is installed at run time)"
        )
    script = upstream_smips_script()
    if script is None:
        missing.append(
            f"Upstream SMIPS clone missing ({third_party_dir() / 'smips'}). "
            "Run 'funsuite setup' or 'funsuite bootstrap-cassis' during installation."
        )
    perl = perl_executable()
    if perl is None:
        missing.append(
            "Required binary 'perl' not found on PATH: create workflow/envs/smips.yaml (conda "
            f"env 'funsuite-smips', perl < {SMIPS_PERL_MAX_VERSION}) during installation and "
            "rerun inside it."
        )
    else:
        modules = check_cassis_perl_modules(perl, SMIPS_PERL_MODULES)
        if modules:
            missing.append(
                f"Perl modules required by smips.pl are missing: {', '.join(modules)}. They are "
                "installed when workflow/envs/smips.yaml is created (plus smips.post-deploy.sh "
                "for Text::Autoformat); nothing is installed at run time."
            )
        elif script is not None:
            error = smips_pl_compile_error(perl, script)
            if error:
                missing.append(
                    f"smips.pl does not compile with {perl}: {error}. smips.pl uses "
                    f"'keys $hashref', which perl {SMIPS_PERL_MAX_VERSION}+ rejects; use the "
                    f"perl < {SMIPS_PERL_MAX_VERSION} of workflow/envs/smips.yaml (conda env "
                    "'funsuite-smips')."
                )
    if interproscan_tsv is not None:
        tsv = Path(interproscan_tsv).expanduser()
        if not tsv.is_file():
            missing.append(f"InterProScan TSV not found: {tsv}")
    else:
        for problems in check_interproscan(interproscan).values():
            missing.extend(problems)
    return missing


def _raise_preflight(label: str, missing: list[str]) -> None:
    err_str = "\n  - ".join(missing)
    raise RuntimeError(
        f"{label} failed pre-flight verification:\n  - {err_str}\n\n"
        "Rule: All downloads and configurations must occur during installation and NOT during initialization.\n"
        "Please run 'funsuite setup' or 'funsuite bootstrap-cassis' during installation."
    )


def prepare_cassis(
    reporter: PipelineReporter | None = None,
    meme_dir: str | Path | None = None,
) -> None:
    """Pre-flight verification enforcing the Zero-Download rule before ``cassis.pl`` runs."""
    missing = verify_cassis_dependencies(meme_dir)
    if missing:
        _raise_preflight("CASSIS", missing)

    if reporter:
        binaries = find_meme_binaries(meme_dir)
        reporter.initialization(
            "CASSIS pre-flight verified: "
            f"cassis.pl={upstream_cassis_script()}, perl={perl_executable()}, "
            f"meme={binaries['meme']}, fimo={binaries['fimo']}."
        )


def prepare_smips(
    reporter: PipelineReporter | None = None,
    interproscan: str | Path | None = None,
    interproscan_tsv: str | Path | None = None,
) -> None:
    """Pre-flight verification enforcing the Zero-Download rule before ``smips.pl`` runs."""
    missing = verify_smips_dependencies(interproscan, interproscan_tsv)
    if missing:
        _raise_preflight("SMIPS", missing)
    if reporter:
        source = (
            f"TSV supplied ({interproscan_tsv})"
            if interproscan_tsv is not None
            else find_interproscan(interproscan)
        )
        reporter.initialization(
            f"SMIPS pre-flight verified: smips.pl={upstream_smips_script()}, "
            f"perl={perl_executable()}, interproscan={source}."
        )


def bootstrap_cassis(
    reporter: PipelineReporter | None = None,
    assets_dir: str | Path | None = None,
) -> Path:
    """Clone the upstream CASSIS and SMIPS repositories during installation.

    Guarantees that after completion the pre-flight runs completely offline. The managed
    assets directory is created; nothing is copied into it. Perl modules and the MEME Suite
    are not installed here: they come from ``workflow/envs/cassis.yaml`` (+
    ``cassis.post-deploy.sh``) and ``workflow/envs/meme.yaml`` when those envs are created.
    """
    target_dir = (
        Path(assets_dir).expanduser().resolve() if assets_dir else cassis_assets_dir()
    )
    target_dir.mkdir(parents=True, exist_ok=True)

    if reporter:
        reporter.initialization(
            f"Bootstrapping CASSIS & SMIPS upstream sources (managed dir: {target_dir})"
        )

    tp_dir = third_party_dir()
    tp_dir.mkdir(exist_ok=True)

    for label, repo_url, clone_dir in (
        ("CASSIS", CASSIS_REPO_URL, tp_dir / "cassis"),
        ("SMIPS", SMIPS_REPO_URL, tp_dir / "smips"),
    ):
        if clone_dir.is_dir():
            continue
        if reporter:
            reporter.initialization(
                f"Cloning {label} upstream repository from {repo_url}..."
            )
        try:
            subprocess.run(
                ["git", "clone", "--depth", "1", repo_url, str(clone_dir)],
                check=True,
                capture_output=True,
                text=True,
            )
        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            logger.warning("Could not clone %s repository: %s", label, e)

    if reporter:
        reporter.initialization(
            f"CASSIS/SMIPS bootstrap complete: cassis.pl={upstream_cassis_script()}, "
            f"smips.pl={upstream_smips_script()}"
        )

    return target_dir


def _announce(reporter: PipelineReporter | None, message: str) -> None:
    if reporter:
        reporter.initialization(message)
    else:
        print(f"  ➜ {message}")


def _file_md5(path: Path, chunk_size: int = 8 * 1024 * 1024) -> str:
    digest = hashlib.md5()  # integrity against the published EBI md5, not security
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _managed_install_problems(install_dir: Path) -> list[str]:
    """Why ``install_dir`` is not a complete :data:`INTERPROSCAN_VERSION` install (empty: complete)."""
    if not (install_dir / INTERPROSCAN_EXECUTABLE).is_file():
        return [f"{install_dir / INTERPROSCAN_EXECUTABLE} missing"]
    version_problem = interproscan_version_problem(install_dir)
    return ([version_problem] if version_problem else []) + interproscan_data_problems(install_dir)


def _download_interproscan_tarball(tarball: Path) -> None:
    """Fetch the pinned tarball through a ``.part`` file; refuse any md5 but the pinned one."""
    manual = (
        f"Download {INTERPROSCAN_URL} (md5 {INTERPROSCAN_TARBALL_MD5}) by hand into "
        f"{tarball.parent} and re-run 'funsuite setup'."
    )
    headers = {"User-Agent": "FunSuite-BGC-NP"}
    try:
        request = urllib.request.Request(f"{INTERPROSCAN_URL}.md5", headers=headers)
        with urllib.request.urlopen(request, timeout=60) as response:
            published = response.read().decode("utf-8", errors="replace").split()
    except OSError as exc:
        raise RuntimeError(f"Failed to fetch {INTERPROSCAN_URL}.md5: {exc}. {manual}") from exc
    if not published or published[0] != INTERPROSCAN_TARBALL_MD5:
        raise RuntimeError(
            f"{INTERPROSCAN_URL}.md5 publishes {published[:1]}, not the pinned md5 "
            f"{INTERPROSCAN_TARBALL_MD5}: the release file changed upstream, so nothing was "
            "downloaded. Review the pin in src/funsuite_bgc_np/cassis.py."
        )

    part = tarball.with_name(tarball.name + ".part")
    try:
        request = urllib.request.Request(INTERPROSCAN_URL, headers=headers)
        with urllib.request.urlopen(request, timeout=60) as response, part.open("wb") as out:
            shutil.copyfileobj(response, out, length=8 * 1024 * 1024)
    except OSError as exc:
        part.unlink(missing_ok=True)
        raise RuntimeError(f"Failed to download {INTERPROSCAN_URL}: {exc}. {manual}") from exc
    actual = _file_md5(part)
    if actual != INTERPROSCAN_TARBALL_MD5:
        part.unlink()
        raise RuntimeError(
            f"{INTERPROSCAN_TARBALL} has md5 {actual}, expected {INTERPROSCAN_TARBALL_MD5}; the "
            f"download was deleted and nothing was extracted. {manual}"
        )
    os.replace(part, tarball)


def bootstrap_interproscan(reporter: PipelineReporter | None = None) -> Path | None:
    """Install InterProScan :data:`INTERPROSCAN_VERSION` with its data during installation.

    The upstream sequence (https://interproscan-docs.readthedocs.io/en/v5/HowToDownload.html):
    download ``interproscan-5.78-109.0-64-bit.tar.gz`` and check its md5 (here against the md5
    pinned in :data:`INTERPROSCAN_TARBALL_MD5` as well as the published ``.md5``), ``tar -pxzf``
    it into ``third_party/`` (it unpacks to ``interproscan-5.78-109.0/``), then run
    ``python3 setup.py -f interproscan.properties`` there, which ``hmmpress``-es the HMM
    databases. The tarball is deleted afterwards. A complete install is left untouched; a
    downloaded tarball that passes the md5 is reused after an interrupted extraction.

    InterProScan ships for linux-64 only: on any other host nothing is downloaded, the routes
    that remain are reported and ``None`` is returned. The live install is unverified on the
    macOS/arm64 development host. The local precalculated-match lookup service (">1TB"
    uncompressed) is never downloaded: runs pass ``-dp`` unless ``smips.precalc_lookup``.
    """
    target = managed_interproscan_dir()
    if not interproscan_host_supported():
        _announce(reporter, interproscan_unsupported_host_hint())
        return None
    if not _managed_install_problems(target):
        _announce(reporter, f"InterProScan {INTERPROSCAN_VERSION} already installed in {target}")
        return target

    tp_dir = third_party_dir()
    tp_dir.mkdir(exist_ok=True)
    tarball = tp_dir / INTERPROSCAN_TARBALL
    if tarball.is_file() and _file_md5(tarball) == INTERPROSCAN_TARBALL_MD5:
        _announce(reporter, f"Reusing the verified {tarball}")
    else:
        _announce(
            reporter,
            f"Downloading InterProScan {INTERPROSCAN_VERSION} with its data: about 7.0 GB "
            f"({INTERPROSCAN_TARBALL_BYTES:,} bytes) from {INTERPROSCAN_URL}. The size once "
            "extracted and indexed is unverified; keep several times that free in "
            f"{tp_dir}.",
        )
        _download_interproscan_tarball(tarball)

    _announce(reporter, f"md5 {INTERPROSCAN_TARBALL_MD5} verified; extracting into {tp_dir}")
    subprocess.run(["tar", "-pxzf", str(tarball), "-C", str(tp_dir)], check=True)
    if not (target / "setup.py").is_file():
        raise RuntimeError(
            f"{INTERPROSCAN_TARBALL} did not unpack to {target} (no setup.py there); the "
            f"tarball was kept at {tarball}."
        )
    # `python3 setup.py -f interproscan.properties` from the install directory, with this
    # interpreter (setup.py needs Python >= 3.8 and the standard library only).
    _announce(reporter, "Indexing the HMM databases: python3 setup.py -f interproscan.properties")
    subprocess.run(
        [sys.executable, "setup.py", "-f", "interproscan.properties"], cwd=target, check=True
    )
    tarball.unlink()

    problems = _managed_install_problems(target)
    if problems:
        raise RuntimeError(
            f"InterProScan install in {target} incomplete after setup: " + " ".join(problems)
        )
    _announce(reporter, f"InterProScan {INTERPROSCAN_VERSION} installed in {target}")
    return target


# ==============================================================================
# Upstream input files: five-column TAB annotation + genome multi-FASTA
# ==============================================================================


@dataclass(frozen=True)
class CassisGene:
    """One row of the ``cassis.pl`` annotation file (1-based inclusive coordinates)."""

    gene_id: str
    contig: str
    start: int
    end: int
    strand: str  # "+" or "-"

    def annotation_row(self) -> str:
        return "\t".join(
            (self.gene_id, self.contig, str(self.start), str(self.end), self.strand)
        )


@dataclass
class CassisInputs:
    """Genome records and gene table prepared for ``cassis.pl``."""

    sample_name: str
    records: list[SeqRecord]
    genes: list[CassisGene]
    feature_type: str
    notes: list[str] = field(default_factory=list)

    @property
    def gene_ids(self) -> set[str]:
        return {gene.gene_id for gene in self.genes}


def _input_files(input_path: Path) -> list[Path]:
    if input_path.is_file():
        return [input_path]
    if input_path.is_dir():
        return sorted(
            f for f in input_path.iterdir() if f.is_file() and not f.name.startswith(".")
        )
    raise FileNotFoundError(f"CASSIS input not found: {input_path}")


def _first_qualifier(qualifiers: dict[str, Any], keys: Iterable[str]) -> str | None:
    for key in keys:
        values = qualifiers.get(key)
        if isinstance(values, (list, tuple)):
            values = values[0] if values else None
        if values is None:
            continue
        text = str(values).strip()
        if text:
            return text
    return None


def _genes_from_genbank(
    records: list[SeqRecord], notes: list[str]
) -> tuple[str, list[tuple[str, str, int, int, str]]]:
    """``gene`` features (the upstream annotation unit); ``CDS`` when the file has none."""
    feature_type = "gene"
    if not any(f.type == "gene" for rec in records for f in rec.features):
        feature_type = "CDS"
        notes.append("no 'gene' features in the GenBank input: CDS features were used")

    rows: list[tuple[str, str, int, int, str]] = []
    unnamed = 0
    unstranded = 0
    for rec in records:
        for feat in rec.features:
            if feat.type != feature_type:
                continue
            gene_id = _first_qualifier(feat.qualifiers, _GENBANK_ID_QUALIFIERS)
            if gene_id is None:
                unnamed += 1
                continue
            strand_value = feat.location.strand
            if strand_value == 1:
                strand = "+"
            elif strand_value == -1:
                strand = "-"
            else:
                unstranded += 1
                continue
            rows.append(
                (gene_id, rec.id, int(feat.location.start) + 1, int(feat.location.end), strand)
            )
    if unnamed:
        notes.append(f"{unnamed} {feature_type} feature(s) without an identifier were skipped")
    if unstranded:
        notes.append(f"{unstranded} {feature_type} feature(s) without a strand were skipped")
    return feature_type, rows


def _gff_attributes(text: str) -> dict[str, str]:
    attrs: dict[str, str] = {}
    for item in text.split(";"):
        if "=" in item:
            key, value = item.split("=", 1)
            attrs[key.strip()] = value.strip()
    return attrs


def _genes_from_gff(
    gff_path: Path, contig_ids: set[str], notes: list[str]
) -> tuple[str, list[tuple[str, str, int, int, str]]]:
    """``gene`` lines of a GFF3 (``CDS`` when it has none) restricted to FASTA contigs."""
    parsed: dict[str, list[tuple[str, str, int, int, str]]] = {"gene": [], "CDS": []}
    unknown_contig = 0
    unnamed = 0
    unstranded = 0
    with open(gff_path, encoding="utf-8") as handle:
        for line in handle:
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 9 or parts[2] not in parsed:
                continue
            seq_id, _source, ftype, start_s, end_s, _score, strand, _phase, attr_s = parts[:9]
            if seq_id not in contig_ids:
                unknown_contig += 1
                continue
            attrs = _gff_attributes(attr_s)
            gene_id = _first_qualifier(attrs, _GFF_ID_ATTRIBUTES)
            if gene_id is None:
                unnamed += 1
                continue
            if strand not in ("+", "-"):
                unstranded += 1
                continue
            parsed[ftype].append((gene_id, seq_id, int(start_s), int(end_s), strand))
    feature_type = "gene" if parsed["gene"] else "CDS"
    if feature_type == "CDS":
        notes.append("no 'gene' lines in the GFF input: CDS lines were used")
    if unknown_contig:
        notes.append(f"{unknown_contig} GFF line(s) on contigs absent from the FASTA were skipped")
    if unnamed:
        notes.append(f"{unnamed} GFF {feature_type} line(s) without an identifier were skipped")
    if unstranded:
        notes.append(f"{unstranded} GFF {feature_type} line(s) without a strand were skipped")
    return feature_type, parsed[feature_type]


def _finalise_genes(
    rows: list[tuple[str, str, int, int, str]],
    contig_order: list[str],
    notes: list[str],
) -> list[CassisGene]:
    """Merge duplicate IDs, drop degenerate spans, validate IDs, sort as cassis.pl expects."""
    merged: dict[tuple[str, str], list[Any]] = {}
    duplicates: list[str] = []
    for gene_id, contig, start, end, strand in rows:
        key = (contig, gene_id)
        if key in merged:
            entry = merged[key]
            entry[2] = min(entry[2], start)
            entry[3] = max(entry[3], end)
            duplicates.append(gene_id)
        else:
            merged[key] = [gene_id, contig, start, end, strand]
    if duplicates:
        unique_dups = list(dict.fromkeys(duplicates))
        notes.append(
            f"{len(unique_dups)} gene ID(s) annotated more than once were merged into their "
            f"outer span (e.g. {', '.join(unique_dups[:5])})"
        )

    bad_ids = sorted(
        {
            gene_id
            for gene_id, *_ in merged.values()
            if _GENE_ID_BAD_CHARS_RE.search(gene_id) or _CASSIS_ID_FORBIDDEN in gene_id
        }
    )
    if bad_ids:
        raise ValueError(
            "Gene identifiers unusable as cassis.pl gene names (whitespace, '+', '/' and "
            f"'__' are not allowed): {', '.join(bad_ids[:10])}"
            + (" ..." if len(bad_ids) > 10 else "")
        )
    bad_contigs = sorted({contig for _, contig, *_ in merged.values() if " " in contig})
    if bad_contigs:
        raise ValueError(
            f"Contig names with whitespace are rejected by cassis.pl: {', '.join(bad_contigs[:10])}"
        )

    degenerate = 0
    genes: list[CassisGene] = []
    for gene_id, contig, start, end, strand in merged.values():
        if start >= end:
            degenerate += 1  # cassis.pl dies on start == stop (line 549)
            continue
        genes.append(CassisGene(gene_id, contig, start, end, strand))
    if degenerate:
        notes.append(f"{degenerate} feature(s) with start >= stop were skipped")

    order = {contig: index for index, contig in enumerate(contig_order)}
    genes.sort(key=lambda g: (order.get(g.contig, len(order)), g.start, g.end))
    return genes


def read_cassis_inputs(
    input_path: str | Path, sample_name: str | None = None
) -> CassisInputs:
    """Read a genome folder (GenBank, or FASTA + GFF3) into the two ``cassis.pl`` inputs.

    Coordinates are 1-based inclusive (GenBank/GFF convention, which ``cassis.pl`` expects);
    Biopython's 0-based starts are shifted by one here and nowhere else.
    """
    path = Path(input_path).expanduser().resolve()
    files = _input_files(path)
    gbk_files = [f for f in files if f.suffix.lower() in _GENBANK_SUFFIXES]
    fasta_files = [f for f in files if f.suffix.lower() in _FASTA_SUFFIXES]
    gff_files = [f for f in files if f.suffix.lower() in _GFF_SUFFIXES]
    notes: list[str] = []

    if gbk_files:
        records = list(SeqIO.parse(gbk_files[0], "genbank"))
        feature_type, rows = _genes_from_genbank(records, notes)
    elif fasta_files and gff_files:
        records = list(SeqIO.parse(fasta_files[0], "fasta"))
        feature_type, rows = _genes_from_gff(gff_files[0], {r.id for r in records}, notes)
    else:
        raise ValueError(
            f"'{path}' must contain either a GenBank (.gbk/.gbff) file, or a FASTA "
            "(.fna/.fa/.fasta) and a GFF3 (.gff/.gff3) file."
        )
    if not records:
        raise ValueError(f"No sequence records found in {path}")

    genes = _finalise_genes(rows, [r.id for r in records], notes)
    if not genes:
        raise ValueError(f"No {feature_type} features usable by cassis.pl found in {path}")

    return CassisInputs(
        sample_name=sample_name or extract_sample_name(path),
        records=records,
        genes=genes,
        feature_type=feature_type,
        notes=notes,
    )


def write_cassis_annotation(genes: Sequence[CassisGene], path: str | Path) -> Path:
    """Write the upstream five-column TAB annotation (a ``#`` header line is skipped by cassis.pl)."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("# gene\tcontig\tstart\tstop\tstrand\n")
        handle.writelines(gene.annotation_row() + "\n" for gene in genes)
    return target


def write_cassis_genome(records: Sequence[SeqRecord], path: str | Path) -> Path:
    """Write the genome multi-FASTA with bare record IDs (they must match the annotation)."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        for rec in records:
            try:
                sequence = str(rec.seq)
            except Exception as exc:  # Bio.Seq.UndefinedSequenceError and friends
                raise ValueError(
                    f"Record {rec.id} has no sequence (CON record without ORIGIN?): "
                    "cassis.pl needs the genomic sequence of every contig."
                ) from exc
            handle.write(f">{rec.id}\n")
            handle.writelines(
                sequence[offset : offset + 60] + "\n" for offset in range(0, len(sequence), 60)
            )
    return target


# ==============================================================================
# SMIPS inputs: the proteome FASTA and the CDS annotation
# ==============================================================================


@dataclass(frozen=True)
class SmipsProtein:
    """One protein sent to InterProScan; its FASTA ID is the gene ID of ``annotation.tsv``."""

    gene_id: str
    sequence: str


@dataclass
class SmipsInputs:
    """Proteome and gene table prepared for InterProScan and ``smips.pl``."""

    sample_name: str
    genes: list[CassisGene]
    proteins: list[SmipsProtein]
    contigs: int
    notes: list[str] = field(default_factory=list)

    @property
    def gene_ids(self) -> set[str]:
        return {gene.gene_id for gene in self.genes}


def _records_from_genome(path: Path) -> tuple[list[SeqRecord], str]:
    files = _input_files(path)
    gbk_files = [f for f in files if f.suffix.lower() in _GENBANK_SUFFIXES]
    fasta_files = [f for f in files if f.suffix.lower() in _FASTA_SUFFIXES]
    gff_files = [f for f in files if f.suffix.lower() in _GFF_SUFFIXES]
    if gbk_files:
        records = list(SeqIO.parse(gbk_files[0], "genbank"))
        origin = f"GenBank CDS features of {gbk_files[0].name}"
    elif fasta_files and gff_files:
        by_id = create_records_from_fasta_gff(fasta_files[0], gff_files[0], sample_name=path.name)
        records = list({id(rec): rec for rec in by_id.values()}.values())
        origin = f"CDS lines of {gff_files[0].name} translated from {fasta_files[0].name}"
    else:
        raise ValueError(
            f"'{path}' must contain either a GenBank (.gbk/.gbff) file, or a FASTA "
            "(.fna/.fa/.fasta) and a GFF3 (.gff/.gff3) file."
        )
    if not records:
        raise ValueError(f"No sequence records found in {path}")
    return records, origin


def _proteins_from_records(
    records: list[SeqRecord], notes: list[str]
) -> tuple[list[tuple[str, str, int, int, str]], dict[str, str]]:
    """CDS rows for the annotation and the longest translation per gene ID."""
    rows: list[tuple[str, str, int, int, str]] = []
    proteins: dict[str, str] = {}
    unnamed = unstranded = pseudo = untranslatable = isoforms = 0
    for rec in records:
        for feat in rec.features:
            if feat.type != "CDS":
                continue
            gene_id = _first_qualifier(feat.qualifiers, _GENBANK_ID_QUALIFIERS)
            if gene_id is None:
                unnamed += 1
                continue
            strand_value = feat.location.strand
            if strand_value == 1:
                strand = "+"
            elif strand_value == -1:
                strand = "-"
            else:
                unstranded += 1
                continue
            if feature_is_pseudo(feat):
                pseudo += 1
                continue
            translation = _first_qualifier(feat.qualifiers, ("translation",))
            if translation is None:
                translation, _reason = derive_cds_translation(feat, rec.seq)
                if translation is None:
                    untranslatable += 1
                    continue
            # smips.pl strips '*' before calling InterProScan (lines 933-958), which rejects it.
            translation = translation.replace("*", "").strip().upper()
            if not translation:
                untranslatable += 1
                continue
            rows.append(
                (gene_id, rec.id, int(feat.location.start) + 1, int(feat.location.end), strand)
            )
            if gene_id in proteins:
                isoforms += 1
                if len(translation) > len(proteins[gene_id]):
                    proteins[gene_id] = translation
            else:
                proteins[gene_id] = translation
    if unnamed:
        notes.append(f"{unnamed} CDS feature(s) without an identifier were skipped")
    if unstranded:
        notes.append(f"{unstranded} CDS feature(s) without a strand were skipped")
    if pseudo:
        notes.append(f"{pseudo} CDS feature(s) flagged /pseudo were skipped")
    if untranslatable:
        notes.append(f"{untranslatable} CDS feature(s) without a usable translation were skipped")
    if isoforms:
        notes.append(
            f"{isoforms} additional isoform(s) were dropped: the longest translation per gene "
            "ID is sent to InterProScan"
        )
    return rows, proteins


def read_smips_proteins(input_path: str | Path, sample_name: str | None = None) -> SmipsInputs:
    """Read a genome folder (GenBank, or FASTA + GFF3) into the proteome and gene table.

    One protein per gene ID (``locus_tag``, ``gene``, ``ID``, ``Name`` or ``protein_id``, the
    same rule as the CASSIS annotation, so that SMIPS anchors are valid ``cassis.pl``
    anchors); coordinates are the CDS outer span, 1-based inclusive, sorted by contig and
    position; genes with an unusable ID raise as they do for CASSIS.
    """
    path = Path(input_path).expanduser().resolve()
    records, origin = _records_from_genome(path)
    notes: list[str] = [f"proteins: {origin}"]
    rows, proteins_by_id = _proteins_from_records(records, notes)
    genes: list[CassisGene] = []
    seen: set[str] = set()
    for gene in _finalise_genes(rows, [r.id for r in records], notes):
        if gene.gene_id in seen:
            notes.append(f"gene ID {gene.gene_id} occurs on more than one contig; first kept")
            continue
        seen.add(gene.gene_id)
        genes.append(gene)
    proteins = [SmipsProtein(gene.gene_id, proteins_by_id[gene.gene_id]) for gene in genes]
    if not proteins:
        raise ValueError(f"No CDS feature with a usable translation found in {path}")
    return SmipsInputs(
        sample_name=sample_name or extract_sample_name(path),
        genes=genes,
        proteins=proteins,
        contigs=len(records),
        notes=notes,
    )


def write_smips_proteins(proteins: Sequence[SmipsProtein], path: str | Path) -> Path:
    """Write the proteome FASTA with bare gene IDs (InterProScan keeps the ID up to a space)."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    records = [SeqRecord(Seq(p.sequence), id=p.gene_id, description="") for p in proteins]
    SeqIO.write(records, str(target), "fasta")
    return target


def interproscan_tsv_ids(path: str | Path) -> list[str]:
    """Distinct protein IDs (column 1) of an InterProScan TSV, in order of first appearance."""
    ids: dict[str, None] = {}
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if not line.strip() or line.startswith("#"):
                continue
            ids.setdefault(line.split("\t", 1)[0].strip(), None)
    return list(ids)


# ==============================================================================
# Options in the exact spellings cassis.pl validates
# ==============================================================================


def validate_gap_length(value: Any) -> int:
    """``--gap-length``: 0-5 promoters without binding sites inside a cluster (line 421)."""
    if isinstance(value, float) and not value.is_integer():
        raise ValueError(f"CASSIS gap length must be an integer 0-5, got {value!r}")
    try:
        gap = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"CASSIS gap length must be an integer 0-5, got {value!r}") from exc
    if not 0 <= gap <= 5:
        raise ValueError(f"CASSIS gap length must be 0, 1, 2, 3, 4 or 5, got {gap}")
    return gap


def frequency_cutoff_percent(value: Any) -> int:
    """``--frequency``: integer percentage of promoters with binding sites, 1-99 (line 405).

    The legacy ``max_frequency`` spelling of the removed engine was a fraction (``0.01``);
    a value in (0, 1) is therefore converted with ``round(value * 100)``.
    """
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"CASSIS frequency cut-off must be an integer percentage 1-99, got {value!r}"
        ) from exc
    if not math.isfinite(number):
        raise ValueError(f"CASSIS frequency cut-off must be finite, got {value!r}")
    if 0 < number < 1:
        percent = round(number * 100)
    elif number.is_integer():
        percent = int(number)
    else:
        raise ValueError(
            "CASSIS frequency cut-off must be an integer percentage 1-99 (or a fraction in "
            f"(0, 1) for the legacy max_frequency spelling), got {value!r}"
        )
    if not 1 <= percent <= 99:
        raise ValueError(
            f"CASSIS frequency cut-off must be between 1 and 99 percent, got {value!r} -> {percent}"
        )
    return percent


def format_meme_evalue(value: Any) -> str:
    """``--meme``: MEME E-value cut-off as ``d.de[+-]ddd`` (cassis.pl line 389, e.g. ``1.0e+005``)."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"MEME E-value cut-off must be a positive number, got {value!r}") from exc
    if not (math.isfinite(number) and number > 0):
        raise ValueError(f"MEME E-value cut-off must be a positive number, got {value!r}")
    mantissa, exponent = f"{number:.1e}".split("e")
    text = f"{mantissa}e{exponent[0]}{int(exponent[1:]):03d}"
    if not _MEME_EVALUE_RE.match(text):
        raise ValueError(f"MEME E-value cut-off {value!r} cannot be written as d.de+ddd")
    return text


def format_fimo_pvalue(value: Any) -> str:
    """``--fimo``: FIMO p-value cut-off as a plain decimal ``0.ddd`` (cassis.pl line 364)."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"FIMO p-value cut-off must be in (0, 1), got {value!r}") from exc
    if not 0 < number < 1:
        raise ValueError(f"FIMO p-value cut-off must be in (0, 1), got {value!r}")
    text = format(Decimal(repr(number)), "f")
    if not _FIMO_PVALUE_RE.match(text):
        raise ValueError(f"FIMO p-value cut-off {value!r} cannot be written as 0.ddd")
    return text


def _validate_anchor_ids(anchors: Iterable[str], what: str) -> list[str]:
    ids = list(anchors)
    bad = [a for a in ids if not _CASSIS_ID_RE.match(a) or _CASSIS_ID_FORBIDDEN in a]
    if bad:
        raise ValueError(
            f"{what} rejected by cassis.pl --anchor (allowed: letters, digits, '_', '-', '.', "
            f"':', never '__'): {', '.join(bad[:10])}"
        )
    return ids


def read_anchors_file(path: str | Path) -> list[str]:
    """Anchor gene IDs from a text file: first field of each non-comment line."""
    anchors: list[str] = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            text = line.strip()
            if not text or text.startswith("#"):
                continue
            first = re.split(r"[\t,;\s]+", text, maxsplit=1)[0]
            if first:
                anchors.append(first)
    return anchors


def resolve_anchors(
    anchors: Iterable[str] | str | None = None,
    anchors_file: str | Path | None = None,
) -> list[str]:
    """Merge explicit anchor IDs (comma-separated allowed) and an anchors file, in order."""
    collected: list[str] = []
    if isinstance(anchors, str):
        anchors = [anchors]
    for item in anchors or []:
        for part in str(item).split(","):
            part = part.strip()
            if part:
                collected.append(part)
    if anchors_file:
        collected.extend(read_anchors_file(anchors_file))
    unique = list(dict.fromkeys(collected))
    if not unique:
        raise ValueError(
            "CASSIS needs at least one anchor gene (--anchor / --anchors-file): cassis.pl "
            "predicts the cluster around one anchor gene per run and has no genome-wide "
            "mode. Anchor genes come from SMIPS (T35) or the icsbgc PF05141 scan (T36)."
        )
    return _validate_anchor_ids(unique, "Anchor gene ID(s)")


def build_cassis_command(
    cassis_script: str | Path,
    anchor: str,
    *,
    gap_length: Any = CASSIS_DEFAULT_GAP_LENGTH,
    frequency: Any = CASSIS_DEFAULT_FREQUENCY,
    meme_evalue: Any = CASSIS_DEFAULT_MEME_EVALUE,
    fimo_pvalue: Any = CASSIS_DEFAULT_FIMO_PVALUE,
    num_cpus: int = 1,
    cluster: str | None = None,
    annotation: str = ANNOTATION_FILE_NAME,
    genome: str = GENOME_FILE_NAME,
    workdir: str = ".",
    perl: str = "perl",
    prediction: bool = True,
    verbose: bool = True,
) -> list[str]:
    """The ``cassis.pl`` command line for one anchor (relative paths: run it from ``workdir``).

    ``--dir``, ``--annotation`` and ``--genome`` must match ``^[-\\w./+]+$`` upstream (lines
    213-252); running from the output directory with bare file names keeps any output path
    (spaces, unicode) acceptable. ``--cluster`` defaults to the anchor ID, as upstream does.
    """
    cpus = int(num_cpus)
    if cpus < 1:
        raise ValueError(f"CASSIS --num-cpus must be >= 1, got {num_cpus!r}")
    _validate_anchor_ids([anchor], "Anchor gene ID")
    cluster_name = cluster or anchor
    _validate_anchor_ids([cluster_name], "Cluster name")
    cmd = [
        perl,
        str(cassis_script),
        "--annotation",
        annotation,
        "--genome",
        genome,
        "--dir",
        workdir,
        "--anchor",
        anchor,
        "--cluster",
        cluster_name,
    ]
    if prediction:
        cmd += [
            "--prediction",
            "--meme",
            format_meme_evalue(meme_evalue),
            "--fimo",
            format_fimo_pvalue(fimo_pvalue),
            "--frequency",
            str(frequency_cutoff_percent(frequency)),
            "--gap-length",
            str(validate_gap_length(gap_length)),
            "--num-cpus",
            str(cpus),
        ]
    if verbose:
        cmd.append("--verbose")
    return cmd


# ==============================================================================
# Run manifest and completion check
# ==============================================================================


def cassis_manifest_path(out_dir: str | Path, sample_name: str) -> Path:
    return Path(out_dir) / f"{sample_name}{RUNS_MANIFEST_SUFFIX}"


def load_cassis_manifest(out_dir: str | Path) -> dict[str, Any] | None:
    """The ``<sample>_cassis_runs.json`` of a tool directory, or ``None``."""
    out = Path(out_dir)
    if not out.is_dir():
        return None
    for candidate in sorted(out.glob(f"*{RUNS_MANIFEST_SUFFIX}")):
        try:
            data = json.loads(candidate.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) else None
    return None


def is_cassis_complete(
    out_dir: str | Path,
    anchors: Iterable[str] | None = None,
    parameters: dict[str, Any] | None = None,
) -> bool:
    """True when a manifest records a successful ``cassis.pl`` run for every anchor.

    Directories written by the removed heuristic engine (``<sample>_cassis_summary.tsv``)
    have no manifest and are never reused. With ``anchors`` / ``parameters`` the run is
    complete only for those anchors and with identical upstream options.
    """
    manifest = load_cassis_manifest(out_dir)
    if not manifest or manifest.get("tool") != CASSIS_METHOD:
        return False
    runs = manifest.get("runs") or []
    if not runs or any(run.get("returncode") != 0 for run in runs):
        return False
    if anchors is not None:
        done = {run.get("anchor") for run in runs}
        if not set(anchors) <= done:
            return False
    return parameters is None or manifest.get("parameters") == parameters


def _git_commit(directory: Path) -> str | None:
    try:
        proc = subprocess.run(
            ["git", "-C", str(directory), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return proc.stdout.strip() or None if proc.returncode == 0 else None


def _command_output(command: Sequence[str]) -> str | None:
    try:
        proc = subprocess.run(
            list(command), capture_output=True, text=True, check=False, timeout=60
        )
    except (OSError, subprocess.SubprocessError):
        return None
    text = (proc.stdout or proc.stderr).strip()
    return text.splitlines()[0] if text else None


def _tool_versions(
    perl: str, cassis_script: Path, meme_binaries: dict[str, str | None]
) -> dict[str, str | None]:
    """Record what ran: clone commit, perl and MEME versions (informational only)."""
    meme = meme_binaries.get("meme")
    return {
        "cassis_script": str(cassis_script),
        "cassis_commit": _git_commit(cassis_script.parent),
        "perl": _command_output([perl, "-e", "print $^V"]),
        "meme": _command_output([meme, "-version"]) if meme else None,
        "meme_supported": MEME_SUPPORTED_VERSION,
    }


def _log_tail(path: Path, lines: int = 15) -> str:
    try:
        content = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    return "\n".join(content[-lines:])


# ==============================================================================
# Pipeline runners
# ==============================================================================


def run_cassis(
    input_path: str | Path,
    output_dir: str | Path = "results",
    reporter: PipelineReporter | None = None,
    log_file: Path | None = None,
    tool_idx: int = 1,
    total_tools: int = 1,
    *,
    anchors: Iterable[str] | str | None = None,
    anchors_file: str | Path | None = None,
    gap_length: Any = CASSIS_DEFAULT_GAP_LENGTH,
    frequency: Any = CASSIS_DEFAULT_FREQUENCY,
    max_frequency: Any = None,
    meme_evalue: Any = CASSIS_DEFAULT_MEME_EVALUE,
    fimo_pvalue: Any = CASSIS_DEFAULT_FIMO_PVALUE,
    cpus: int = 1,
    meme_dir: str | Path | None = None,
    sample_name: str | None = None,
    work_dir: str | Path | None = None,
    **kwargs: Any,
) -> Path:
    """Run the upstream ``cassis.pl`` once per anchor gene and return the output directory.

    Output layout (``<output_dir>/<sample>/cassis/``): ``annotation.tsv`` and
    ``genome.fasta`` (the upstream inputs), ``PROMOTERS/`` (written by cassis.pl, shared by
    all anchors), one ``<anchor>/`` directory per anchor with ``cassis.log`` (stdout/stderr
    of the driver) and the upstream ``meme/``, ``fimo/`` and ``CLUSTER/`` trees, and
    ``<sample>_cassis_runs.json`` describing every invocation. ``max_frequency`` is the
    legacy fraction spelling of ``frequency`` and wins when given. ``work_dir`` names the
    output directory explicitly instead of the ``<output_dir>/<sample>/cassis`` layout (the
    icsbgc boundary calling of T36 writes ``results/<sample>/icsbgc/boundaries/``).
    """
    prepare_cassis(reporter=None, meme_dir=meme_dir)

    anchor_ids = resolve_anchors(anchors, anchors_file)
    parameters = {
        "gap_length": validate_gap_length(gap_length),
        "frequency": frequency_cutoff_percent(
            max_frequency if max_frequency is not None else frequency
        ),
        "meme_evalue": format_meme_evalue(meme_evalue),
        "fimo_pvalue": format_fimo_pvalue(fimo_pvalue),
        "num_cpus": max(1, int(cpus)),
    }

    genome_path = Path(input_path).expanduser().resolve()
    if work_dir is not None:
        out_dir = Path(work_dir).expanduser().resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        sample = sample_name or extract_sample_name(genome_path)
    else:
        out_dir = resolve_tool_output_dir(genome_path, output_dir, "cassis", sample_name=sample_name)
        sample = out_dir.parent.name
    display_name = f"CASSIS ({sample})"

    own_tool_lifecycle = False
    if log_file is None and reporter is not None:
        log_file = reporter.start_tool(1, tool_idx, total_tools, display_name)
        own_tool_lifecycle = True

    def _progress(message: str) -> None:
        if reporter:
            reporter.progress(message, log_file=log_file)
        else:
            logger.info(message)

    if is_cassis_complete(out_dir, anchor_ids, parameters):
        _progress(f"Reused completed CASSIS output for {len(anchor_ids)} anchor(s): {out_dir}")
        if reporter and own_tool_lifecycle:
            reporter.complete_tool(1, tool_idx, total_tools, display_name, details=str(out_dir))
        return out_dir

    inputs = read_cassis_inputs(genome_path, sample_name=sample)
    unknown = [a for a in anchor_ids if a not in inputs.gene_ids]
    if unknown:
        raise ValueError(
            f"Anchor gene(s) not found among the {len(inputs.genes)} {inputs.feature_type} "
            f"features of {genome_path}: {', '.join(unknown)}. cassis.pl matches --anchor "
            "against the gene column of the annotation (locus_tag / gene / ID)."
        )

    annotation_file = write_cassis_annotation(inputs.genes, out_dir / ANNOTATION_FILE_NAME)
    genome_file = write_cassis_genome(inputs.records, out_dir / GENOME_FILE_NAME)
    _progress(
        f"Wrote cassis.pl inputs: {len(inputs.genes)} {inputs.feature_type} features on "
        f"{len(inputs.records)} contig(s) -> {annotation_file.name}, {genome_file.name}"
    )
    for note in inputs.notes:
        _progress(f"Annotation note: {note}")

    perl = perl_executable()
    cassis_script = upstream_cassis_script()
    meme_binaries = find_meme_binaries(meme_dir)
    assert perl is not None and cassis_script is not None  # guaranteed by prepare_cassis
    env = dict(os.environ)
    meme_path = meme_binaries.get("meme")
    if meme_path:
        # cassis.pl locates meme/fimo with File::Which and rebuilds PATH from their
        # directories (lines 310, 377, 470-491): the resolved directory must be on PATH.
        env["PATH"] = os.pathsep.join([str(Path(meme_path).parent), env.get("PATH", "")])

    manifest: dict[str, Any] = {
        "tool": CASSIS_METHOD,
        "method": CASSIS_METHOD,
        "citation": CASSIS_CITATION,
        "tool_version": _tool_versions(perl, cassis_script, meme_binaries),
        "sample": sample,
        "input": str(genome_path),
        "annotation_file": annotation_file.name,
        "genome_file": genome_file.name,
        "annotation": {
            "feature_type": inputs.feature_type,
            "features": len(inputs.genes),
            "contigs": len(inputs.records),
            "notes": list(inputs.notes),
        },
        "parameters": parameters,
        "runs": [],
    }
    manifest_file = cassis_manifest_path(out_dir, sample)

    for index, anchor in enumerate(anchor_ids, start=1):
        cluster_dir = out_dir / anchor
        cluster_dir.mkdir(parents=True, exist_ok=True)
        anchor_log = cluster_dir / "cassis.log"
        cmd = build_cassis_command(
            cassis_script,
            anchor,
            gap_length=parameters["gap_length"],
            frequency=parameters["frequency"],
            meme_evalue=parameters["meme_evalue"],
            fimo_pvalue=parameters["fimo_pvalue"],
            num_cpus=parameters["num_cpus"],
            perl=perl,
        )
        _progress(f"cassis.pl anchor {index}/{len(anchor_ids)}: {anchor} (log: {anchor_log})")
        started = datetime.now(UTC).isoformat()
        with open(anchor_log, "a", encoding="utf-8") as handle:
            handle.write(f"$ {' '.join(cmd)}\n")
            handle.flush()
            proc = subprocess.run(
                cmd,
                cwd=out_dir,
                env=env,
                stdout=handle,
                stderr=subprocess.STDOUT,
                check=False,
            )
        predictions = cluster_dir / "CLUSTER" / f"{anchor}_all_predictions.csv"
        record = {
            "anchor": anchor,
            "cluster": anchor,
            "command": cmd,
            "returncode": proc.returncode,
            "started": started,
            "finished": datetime.now(UTC).isoformat(),
            "log": str(anchor_log.relative_to(out_dir)),
            "cluster_dir": str(cluster_dir.relative_to(out_dir)),
            "predictions_csv": (
                str(predictions.relative_to(out_dir)) if predictions.is_file() else None
            ),
        }
        manifest["runs"].append(record)
        manifest_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        if proc.returncode != 0:
            raise RuntimeError(
                f"cassis.pl failed for anchor '{anchor}' (exit code {proc.returncode}).\n"
                f"Command: {' '.join(cmd)}\nLog: {anchor_log}\n{_log_tail(anchor_log)}"
            )
        _progress(
            f"cassis.pl finished for {anchor}: "
            + (
                f"predictions in {record['predictions_csv']}"
                if record["predictions_csv"]
                else "no cluster prediction written (see the log: no motif, small contig, ...)"
            )
        )

    _progress(f"CASSIS runs recorded in {manifest_file.name} ({len(anchor_ids)} anchor(s))")
    if reporter and own_tool_lifecycle:
        reporter.complete_tool(1, tool_idx, total_tools, display_name, details=str(out_dir))
    return out_dir


def build_interproscan_command(
    interproscan: str | Path,
    proteins_fasta: str | Path,
    output_tsv: str | Path,
    *,
    cpus: int = 1,
    applications: Sequence[str] | str = INTERPROSCAN_APPLICATIONS,
    temp_dir: str | Path | None = None,
    precalc_lookup: bool = False,
) -> list[str]:
    """InterProScan command line of ``smips.pl`` line 305 in the option spellings of InterProScan 5.

    ``-o`` names the single output file (allowed with one format; ``-b`` would refuse to
    overwrite), ``-T`` keeps the temporary files inside the tool directory, ``-dp`` disables
    the online precalculated-match lookup unless ``precalc_lookup`` is set.
    """
    apps = normalise_interproscan_applications(applications)
    cmd = [
        str(interproscan),
        "-i",
        str(proteins_fasta),
        "-f",
        INTERPROSCAN_FORMAT,
        "-o",
        str(output_tsv),
        "-appl",
        ",".join(apps),
        "-iprlookup",
        "-cpu",
        str(max(1, int(cpus))),
    ]
    if temp_dir is not None:
        cmd += ["-T", str(temp_dir)]
    if not precalc_lookup:
        cmd.append("-dp")
    return cmd


def normalise_interproscan_applications(applications: Sequence[str] | str | None) -> list[str]:
    """Application names as a clean list (a comma-separated string is accepted)."""
    if applications is None:
        return list(INTERPROSCAN_APPLICATIONS)
    items = applications.split(",") if isinstance(applications, str) else list(applications)
    apps = [str(item).strip() for item in items if str(item).strip()]
    if not apps:
        raise ValueError("The InterProScan application list (-appl) must not be empty")
    return apps


def build_smips_command(
    smips_script: str | Path, interproscan_tsv: str | Path, perl: str = "perl"
) -> list[str]:
    """``perl smips.pl <interproscan.tsv>``: the TSV mode of the upstream script (line 259)."""
    return [str(perl), str(smips_script), str(interproscan_tsv)]


def smips_manifest_path(out_dir: str | Path, sample_name: str) -> Path:
    return Path(out_dir) / f"{sample_name}{SMIPS_RUNS_MANIFEST_SUFFIX}"


def load_smips_manifest(out_dir: str | Path) -> dict[str, Any] | None:
    """The ``<sample>_smips_runs.json`` of a tool directory, or ``None``."""
    directory = Path(out_dir)
    if not directory.is_dir():
        return None
    for candidate in sorted(directory.glob(f"*{SMIPS_RUNS_MANIFEST_SUFFIX}")):
        try:
            data = json.loads(candidate.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict):
            return data
    return None


def is_smips_complete(
    result_dir: str | Path, parameters: dict[str, Any] | None = None
) -> bool:
    """True when the manifest records a successful run whose tables are still present.

    Directories of the removed PyHMMER/Pfam substitute have no manifest and never qualify.
    """
    manifest = load_smips_manifest(result_dir)
    if not manifest or manifest.get("tool") != SMIPS_METHOD:
        return False
    runs = manifest.get("runs") or []
    if not runs or any(run.get("returncode") != 0 for run in runs):
        return False
    tables = (manifest.get("results") or {}).get("tables") or []
    if not tables or not all((Path(result_dir) / table).is_file() for table in tables):
        return False
    return parameters is None or manifest.get("parameters") == parameters


def _smips_tool_versions(
    perl: str, smips_script: Path, interproscan: str | None
) -> dict[str, str | None]:
    """Record what ran: clone commit, perl and InterProScan versions (informational only)."""
    return {
        "smips_script": str(smips_script),
        "smips_commit": _git_commit(smips_script.parent),
        "perl": _command_output([perl, "-e", "print $^V"]),
        "interproscan_executable": interproscan,
        "interproscan": _command_output([interproscan, "--version"]) if interproscan else None,
    }


def _run_logged(cmd: Sequence[str], log_path: Path, cwd: Path) -> tuple[int, str, str]:
    """Run ``cmd`` appending stdout/stderr to ``log_path``; return (exit code, start, end)."""
    started = datetime.now(UTC).isoformat()
    with open(log_path, "a", encoding="utf-8") as handle:
        handle.write(f"$ {' '.join(str(c) for c in cmd)}\n")
        handle.flush()
        proc = subprocess.run(
            [str(c) for c in cmd],
            cwd=cwd,
            stdout=handle,
            stderr=subprocess.STDOUT,
            check=False,
        )
    return proc.returncode, started, datetime.now(UTC).isoformat()


def run_smips(
    input_path: str | Path,
    output_dir: str | Path = "results",
    reporter: PipelineReporter | None = None,
    log_file: Path | None = None,
    tool_idx: int = 1,
    total_tools: int = 1,
    *,
    interproscan: str | Path | None = None,
    interproscan_tsv: str | Path | None = None,
    applications: Sequence[str] | str | None = None,
    precalc_lookup: bool = False,
    cpus: int = 1,
    sample_name: str | None = None,
    **kwargs: Any,
) -> Path:
    """Run InterProScan on the proteome and the upstream ``smips.pl`` on its TSV.

    Output layout (``<output_dir>/<sample>/smips/``): ``proteins.fasta`` and ``annotation.tsv``
    (the inputs the wrapper wrote), ``proteins.fasta.tsv`` (InterProScan's TSV, or the copy of
    the supplied one restricted to this genome's proteins), ``interproscan.log`` and
    ``interproscan_tmp/`` (InterProScan run only), ``smips.log`` (stdout/stderr of
    ``smips.pl``), the two tables ``smips.pl`` writes next to the TSV,
    ``<sample>_smips_anchors.txt`` and ``<sample>_smips_runs.json``. A non-zero exit of either
    program aborts with the log tail; a directory is reused only when its manifest records a
    successful run with identical parameters and the tables are present.
    """
    prepare_smips(reporter=None, interproscan=interproscan, interproscan_tsv=interproscan_tsv)

    apps = normalise_interproscan_applications(applications)
    supplied = Path(interproscan_tsv).expanduser().resolve() if interproscan_tsv else None
    parameters: dict[str, Any] = {
        "applications": apps,
        "cpus": max(1, int(cpus)),
        "precalc_lookup": bool(precalc_lookup),
        "interproscan": {
            "mode": "supplied" if supplied is not None else "run",
            "tsv": str(supplied) if supplied is not None else None,
        },
    }

    genome_path = Path(input_path).expanduser().resolve()
    out_dir = resolve_tool_output_dir(genome_path, output_dir, "smips", sample_name=sample_name)
    sample = out_dir.parent.name
    display_name = f"SMIPS ({sample})"

    own_tool_lifecycle = False
    if log_file is None and reporter is not None:
        log_file = reporter.start_tool(1, tool_idx, total_tools, display_name)
        own_tool_lifecycle = True

    def _progress(message: str) -> None:
        if reporter:
            reporter.progress(message, log_file=log_file)
        else:
            logger.info(message)

    if is_smips_complete(out_dir, parameters):
        _progress(f"Reused completed SMIPS output: {out_dir}")
        if reporter and own_tool_lifecycle:
            reporter.complete_tool(1, tool_idx, total_tools, display_name, details=str(out_dir))
        return out_dir

    inputs = read_smips_proteins(genome_path, sample_name=sample)
    proteins_file = write_smips_proteins(inputs.proteins, out_dir / SMIPS_PROTEINS_FILE)
    annotation_file = write_cassis_annotation(inputs.genes, out_dir / ANNOTATION_FILE_NAME)
    _progress(
        f"Wrote {len(inputs.proteins)} proteins on {inputs.contigs} contig(s) -> "
        f"{proteins_file.name}, {annotation_file.name}"
    )
    for note in inputs.notes:
        _progress(f"Proteome note: {note}")

    perl = perl_executable()
    smips_script = upstream_smips_script()
    assert perl is not None and smips_script is not None  # guaranteed by prepare_smips
    interproscan_exe = find_interproscan(interproscan) if supplied is None else None

    tsv_file = out_dir / SMIPS_INTERPROSCAN_TSV
    tables = [
        f"{SMIPS_INTERPROSCAN_TSV}{SMIPS_ANCHOR_DOMAINS_SUFFIX}",
        f"{SMIPS_INTERPROSCAN_TSV}{SMIPS_ANCHOR_GENES_SUFFIX}",
    ]
    for stale in (tsv_file, *(out_dir / table for table in tables)):
        stale.unlink(missing_ok=True)

    manifest: dict[str, Any] = {
        "tool": SMIPS_METHOD,
        "method": SMIPS_METHOD,
        "citation": CASSIS_CITATION,
        "tool_version": _smips_tool_versions(perl, smips_script, interproscan_exe),
        "sample": sample,
        "input": str(genome_path),
        "proteins_file": proteins_file.name,
        "annotation_file": annotation_file.name,
        "interproscan_tsv": tsv_file.name,
        "annotation": {
            "feature_type": "CDS",
            "features": len(inputs.genes),
            "proteins": len(inputs.proteins),
            "contigs": inputs.contigs,
            "notes": list(inputs.notes),
        },
        "parameters": parameters,
        "runs": [],
        "results": None,
    }
    manifest_file = smips_manifest_path(out_dir, sample)
    manifest_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    if supplied is not None:
        # smips.pl reports protein IDs only: rows of proteins that are not CDS of this genome
        # could never be placed, so the copy is restricted to the genome's gene IDs.
        gene_ids = inputs.gene_ids
        tsv_ids = interproscan_tsv_ids(supplied)
        shared = [tsv_id for tsv_id in tsv_ids if tsv_id in gene_ids]
        if not shared:
            raise ValueError(
                f"None of the {len(tsv_ids)} protein IDs of {supplied} matches a CDS ID of "
                f"{genome_path} ({len(gene_ids)} genes, e.g. "
                f"{', '.join(sorted(gene_ids)[:3])}): the TSV was not computed from this "
                "genome's proteins (funsuite smips writes them to proteins.fasta)."
            )
        kept = dropped = 0
        with (
            open(supplied, encoding="utf-8", errors="replace") as source,
            open(tsv_file, "w", encoding="utf-8", newline="") as target,
        ):
            for line in source:
                if not line.strip() or line.startswith("#"):
                    continue
                if line.split("\t", 1)[0].strip() in gene_ids:
                    target.write(line if line.endswith("\n") else line + "\n")
                    kept += 1
                else:
                    dropped += 1
        manifest["runs"].append(
            {
                "step": "interproscan",
                "mode": "supplied",
                "source": str(supplied),
                "returncode": 0,
                "rows": kept,
                "rows_dropped": dropped,
                "proteins": len(shared),
                "output": tsv_file.name,
            }
        )
        _progress(
            f"Using the supplied InterProScan TSV {supplied.name}: {kept} rows for "
            f"{len(shared)} of {len(gene_ids)} proteins"
            + (f" ({dropped} rows of other proteins dropped)" if dropped else "")
        )
    else:
        assert interproscan_exe is not None  # guaranteed by prepare_smips
        temp_dir = out_dir / SMIPS_TEMP_DIR
        temp_dir.mkdir(parents=True, exist_ok=True)
        cmd = build_interproscan_command(
            interproscan_exe,
            proteins_file,
            tsv_file,
            cpus=parameters["cpus"],
            applications=apps,
            temp_dir=temp_dir,
            precalc_lookup=parameters["precalc_lookup"],
        )
        ipr_log = out_dir / SMIPS_INTERPROSCAN_LOG
        _progress(
            f"InterProScan on {len(inputs.proteins)} proteins ({','.join(apps)}; log: {ipr_log})"
        )
        returncode, started, finished = _run_logged(cmd, ipr_log, out_dir)
        manifest["runs"].append(
            {
                "step": "interproscan",
                "mode": "run",
                "command": cmd,
                "returncode": returncode,
                "started": started,
                "finished": finished,
                "log": ipr_log.name,
                "output": tsv_file.name if tsv_file.is_file() else None,
            }
        )
        manifest_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        if returncode != 0 or not tsv_file.is_file():
            raise RuntimeError(
                f"InterProScan failed (exit code {returncode}, TSV "
                f"{'written' if tsv_file.is_file() else 'missing'}).\n"
                f"Command: {' '.join(cmd)}\nLog: {ipr_log}\n{_log_tail(ipr_log)}"
            )
    manifest_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    cmd = build_smips_command(smips_script, tsv_file, perl=perl)
    smips_log = out_dir / SMIPS_LOG
    _progress(f"smips.pl on {tsv_file.name} (log: {smips_log})")
    returncode, started, finished = _run_logged(cmd, smips_log, out_dir)
    written = [table for table in tables if (out_dir / table).is_file()]
    manifest["runs"].append(
        {
            "step": "smips",
            "command": cmd,
            "returncode": returncode,
            "started": started,
            "finished": finished,
            "log": smips_log.name,
            "outputs": written,
        }
    )
    manifest_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    if returncode != 0:
        raise RuntimeError(
            f"smips.pl failed (exit code {returncode}).\nCommand: {' '.join(cmd)}\n"
            f"Log: {smips_log}\n{_log_tail(smips_log)}"
        )
    if len(written) != len(tables):
        raise RuntimeError(
            f"smips.pl exited 0 but did not write {', '.join(t for t in tables if t not in written)} "
            f"in {out_dir}.\nLog: {smips_log}\n{_log_tail(smips_log)}"
        )

    anchors = read_smips_anchor_genes(out_dir / tables[1])
    counts = Counter(anchor.anchor_type for anchor in anchors)
    cassis_anchors = [anchor.gene_id for anchor in anchors if anchor.cassis_candidate]
    anchors_file = out_dir / f"{sample}{SMIPS_ANCHORS_FILE_SUFFIX}"
    anchors_file.write_text(
        "".join(f"{gene_id}\n" for gene_id in cassis_anchors), encoding="utf-8"
    )
    manifest["results"] = {
        "anchor_genes": len(anchors),
        "anchor_types": dict(sorted(counts.items())),
        "cassis_anchors": len(cassis_anchors),
        "anchors_file": anchors_file.name,
        "tables": tables,
    }
    manifest_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    summary = ", ".join(f"{kind} {n}" for kind, n in sorted(counts.items())) or "none"
    _progress(
        f"smips.pl reported {len(anchors)} anchor gene(s) ({summary}); "
        f"{len(cassis_anchors)} listed in {anchors_file.name} for cassis.pl"
    )
    if reporter and own_tool_lifecycle:
        reporter.complete_tool(1, tool_idx, total_tools, display_name, details=str(out_dir))
    return out_dir


# ==============================================================================
# SMIPS anchor-type decision (reference transliteration of smips.pl:544-712)
# ==============================================================================


def classify_smips_anchor(domains: set[str]) -> str | None:
    """Return the SMIPS anchor type for a gene's domain labels, or ``None``.

    Transliteration of the decision chain of ``smips.pl`` lines 544–712 (clone
    ``cfbd7fc``) in the **upstream branch order**, with the upstream labels (including the
    ``*`` suffix of the SMURF-like classes). Domain labels are those of the upstream
    InterPro table (``KS``, ``AT``, ``PP``, ``A``, ``C``, ``Cyc``, ``KR``, ``DH``, ``ER``,
    ``MT``, ``TE``, ``Prenyltransferase``, ``xPKS``, ``xNRPS``).

    Two consequences of the upstream order are reproduced deliberately: a gene with a KS or
    C domain is settled by the KS / C branches (3, 4) before the DMATS branch (7) is reached,
    and any gene with two or more domains is settled by the SMURF-like branch (5) first, so
    ``DMATS`` is only assigned to a gene whose sole domain is ``Prenyltransferase`` and the
    ``DMATS-… hybrid`` labels of branch 7 are unreachable — exactly as in ``smips.pl``.
    This function is reference code that only the tests call (to cross-check the fixture);
    the anchor types the pipeline consumes come from ``<input>.anchor_genes.csv`` written by
    ``smips.pl`` itself.
    """
    doms = set(domains)
    has_pks = bool(doms & SMIPS_PKS_DOMAINS)
    has_nrps = bool(doms & SMIPS_NRPS_DOMAINS)

    # (1) pure PKS, or NRPS-PKS hybrid                               smips.pl:547-562
    if {"KS", "AT", "PP"} <= doms:
        return "NRPS-PKS hybrid" if has_nrps else "PKS"

    # (2) pure NRPS, or NRPS-PKS hybrid                              smips.pl:564-585
    if {"A", "PP", "C"} <= doms:
        return "NRPS-PKS hybrid" if has_pks else "NRPS"

    # (3) KS present: KS-only, PKS-like or NRPS-PKS hybrid-like      smips.pl:587-608
    if "KS" in doms:
        if doms - {"KS"}:
            return "NRPS-PKS hybrid-like" if has_nrps else "PKS-like"
        return "KS-only"

    # (4) C present: C-only, NRPS-like or NRPS-PKS hybrid-like       smips.pl:610-637
    if "C" in doms:
        if doms - {"C"}:
            return "NRPS-PKS hybrid-like" if has_pks else "NRPS-like"
        return "C-only"

    # (5) SMURF-like classes: at least two domains                   smips.pl:639-659
    if len(doms) >= 2:
        if has_pks and has_nrps:
            return "NRPS-PKS hybrid-like*"
        if len(doms & (SMIPS_PKS_DOMAINS | {"PP"})) >= 2:
            return "PKS-like*"
        if len(doms & (SMIPS_NRPS_DOMAINS | {"PP"})) >= 2:
            return "NRPS-like*"
        return None

    # (6) trans-AT: exactly one domain, and it is AT                 smips.pl:662-666
    if doms == {"AT"}:
        return "trans-AT"

    # (7) pure DMATS and its hybrids (hybrids unreachable, see above) smips.pl:668-711
    if "Prenyltransferase" in doms:
        if has_pks and has_nrps:
            return "DMATS-NRPS-PKS hybrid"
        if has_pks:
            return "DMATS-PKS hybrid"
        if has_nrps:
            return "DMATS-NRPS hybrid"
        return "DMATS"

    return None


# ==============================================================================
# BaseTool Registrations
# ==============================================================================

#: ``discover_bgcs`` forwards every CLI option to every tool; these are the CASSIS ones.
_CASSIS_KWARG_MAP: dict[str, str] = {
    "anchors": "anchors",
    "cassis_anchors": "anchors",
    "anchors_file": "anchors_file",
    "cassis_anchors_file": "anchors_file",
    "gap_length": "gap_length",
    "cassis_gap_length": "gap_length",
    "frequency": "frequency",
    "cassis_frequency": "frequency",
    "max_frequency": "max_frequency",
    "cassis_max_frequency": "max_frequency",
    "meme_evalue": "meme_evalue",
    "cassis_meme_evalue": "meme_evalue",
    "fimo_pvalue": "fimo_pvalue",
    "cassis_fimo_pvalue": "fimo_pvalue",
    "meme_dir": "meme_dir",
    "meme_bin_dir": "meme_dir",
    "cassis_meme_bin_dir": "meme_dir",
    "cpus": "cpus",
    "sample_name": "sample_name",
}


def cassis_options_from_kwargs(kwargs: dict[str, Any]) -> dict[str, Any]:
    """Pick the CASSIS options out of the mixed keyword arguments of ``discover_bgcs``."""
    options: dict[str, Any] = {}
    for key, target in _CASSIS_KWARG_MAP.items():
        if key in kwargs and kwargs[key] is not None:
            options[target] = kwargs[key]
    return options


class CASSISTool(BaseTool):
    """Promoter-motif BGC border prediction with the upstream ``cassis.pl`` (T32)."""

    name = "cassis"
    step = 1
    step_name = "BGC Identification"
    description = (
        "Promoter-motif & island-gap BGC border prediction with the upstream cassis.pl "
        "(MEME/FIMO) around user-supplied anchor genes; borders come only from cassis.pl "
        "(output parser pending, docs/remediation/tasks/T33)"
    )

    def check_dependencies(self) -> bool:
        missing = verify_cassis_dependencies()
        if missing:
            raise RuntimeError(
                "CASSIS dependencies or upstream sources are missing:\n  - "
                + "\n  - ".join(missing)
            )
        return True

    def bootstrap(self, reporter: PipelineReporter | None = None) -> Any:
        return bootstrap_cassis(reporter=reporter)

    def prepare(self, reporter: PipelineReporter | None = None) -> None:
        prepare_cassis(reporter=reporter)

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
        return run_cassis(
            input_path=input_path,
            output_dir=output_dir,
            reporter=reporter,
            log_file=log_file,
            tool_idx=tool_idx,
            total_tools=total_tools,
            **cassis_options_from_kwargs(kwargs),
        )

    def is_complete(self, result_dir: str | Path) -> bool:
        return is_cassis_complete(result_dir)


#: ``discover_bgcs`` forwards every CLI option to every tool; these are the SMIPS ones.
_SMIPS_KWARG_MAP: dict[str, str] = {
    "interproscan": "interproscan",
    "smips_interproscan": "interproscan",
    "interproscan_tsv": "interproscan_tsv",
    "smips_interproscan_tsv": "interproscan_tsv",
    "applications": "applications",
    "smips_applications": "applications",
    "precalc_lookup": "precalc_lookup",
    "smips_precalc_lookup": "precalc_lookup",
    "cpus": "cpus",
    "sample_name": "sample_name",
}


def smips_options_from_kwargs(kwargs: dict[str, Any]) -> dict[str, Any]:
    """Pick the SMIPS options out of the mixed keyword arguments of ``discover_bgcs``."""
    options: dict[str, Any] = {}
    for key, target in _SMIPS_KWARG_MAP.items():
        if key in kwargs and kwargs[key] is not None:
            options[target] = kwargs[key]
    return options


class SMIPSTool(BaseTool):
    """Secondary metabolite anchor-gene prediction with the upstream ``smips.pl`` (T35)."""

    name = "smips"
    step = 1
    step_name = "BGC Identification"
    description = (
        "Secondary metabolite anchor genes (PKS, NRPS, DMATS and hybrids) from InterProScan "
        "domain annotations with the upstream smips.pl; anchor types come only from smips.pl "
        "(InterProScan is linux-64 only, or supply its TSV)"
    )

    def check_dependencies(self) -> bool:
        missing = verify_smips_dependencies()
        if missing:
            raise RuntimeError(
                "SMIPS dependencies or upstream sources are missing:\n  - "
                + "\n  - ".join(missing)
            )
        return True

    def bootstrap(self, reporter: PipelineReporter | None = None) -> Any:
        return bootstrap_cassis(reporter=reporter)

    def prepare(self, reporter: PipelineReporter | None = None, **kwargs: Any) -> None:
        options = smips_options_from_kwargs(kwargs)
        prepare_smips(
            reporter=reporter,
            interproscan=options.get("interproscan"),
            interproscan_tsv=options.get("interproscan_tsv"),
        )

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
        return run_smips(
            input_path=input_path,
            output_dir=output_dir,
            reporter=reporter,
            log_file=log_file,
            tool_idx=tool_idx,
            total_tools=total_tools,
            **smips_options_from_kwargs(kwargs),
        )

    def is_complete(self, result_dir: str | Path) -> bool:
        # Directories of the removed PyHMMER/Pfam substitute have no manifest: never reused.
        return is_smips_complete(result_dir)


# Register tools automatically with ToolRegistry
registry.register(CASSISTool())
registry.register(SMIPSTool())
