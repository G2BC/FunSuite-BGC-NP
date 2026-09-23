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

**SMIPS (T35): still disabled.** :func:`run_smips` performs the pre-flight and raises; the
anchor types consumed by the pipeline will come from ``<input>.anchor_genes.csv`` written by
``smips.pl`` on InterProScan output (T34). :func:`classify_smips_anchor` is a transliteration
of the decision chain of ``smips.pl`` (lines 544-712 of clone ``cfbd7fc``) kept as reference
for the T35 parser tests; nothing here calls it. ``data/cassis/smips_domains.json`` keeps only
the InterPro -> domain table of ``smips.pl`` (``%iprs``, lines 72-142).

Mandatory Rule: all downloads and configurations occur during installation and NOT during
initialization or pipeline execution. ``bootstrap_cassis`` (``funsuite setup`` /
``funsuite bootstrap-cassis``) clones the two upstream repositories; the Perl modules come
from ``workflow/envs/cassis.yaml`` (plus ``cassis.post-deploy.sh`` for the CPAN-only ones)
and the MEME Suite from ``workflow/envs/meme.yaml`` when those environments are created.
"""

from __future__ import annotations

import importlib.util
import json
import logging
import math
import os
import re
import shutil
import subprocess
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from Bio import SeqIO
from Bio.SeqRecord import SeqRecord

from .base import BaseTool, extract_sample_name, registry, resolve_tool_output_dir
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

#: Raised by :func:`run_smips` after the pre-flight succeeds.
SMIPS_NOT_WRAPPED_MESSAGE = (
    "SMIPS wrapper not yet implemented; see docs/remediation/tasks/T35. "
    "The upstream smips.pl (anchor genes from InterProScan domain annotations) is not "
    "wired into FunSuite yet, and the former PyHMMER/Pfam substitute was removed because "
    "it was not SMIPS. Remove 'smips' from the requested tools."
)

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
    "MEME_BINARIES",
    "MEME_SUPPORTED_VERSION",
    "RUNS_MANIFEST_SUFFIX",
    "SMIPS_NOT_WRAPPED_MESSAGE",
    "SMIPS_NRPS_DOMAINS",
    "SMIPS_PKS_DOMAINS",
    "SMIPS_REPO_URL",
    "CASSISTool",
    "CassisGene",
    "CassisInputs",
    "SMIPSTool",
    "bootstrap_cassis",
    "build_cassis_command",
    "cassis_assets_dir",
    "cassis_manifest_path",
    "check_cassis_assets",
    "check_cassis_perl_modules",
    "classify_smips_anchor",
    "find_meme_binaries",
    "format_fimo_pvalue",
    "format_meme_evalue",
    "frequency_cutoff_percent",
    "get_packaged_cassis_dir",
    "is_cassis_complete",
    "load_cassis_manifest",
    "meme_bin_dir",
    "perl_executable",
    "prepare_cassis",
    "prepare_smips",
    "read_anchors_file",
    "read_cassis_inputs",
    "resolve_anchors",
    "run_cassis",
    "run_smips",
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


def check_cassis_perl_modules(perl: str | None = None) -> list[str]:
    """Return the modules of :data:`CASSIS_PERL_MODULES` that ``perl`` cannot load.

    One ``perl -e`` probe; every module is reported when perl itself is unusable. Nothing is
    installed here: the modules come from ``workflow/envs/cassis.yaml`` (conda packages) and
    ``workflow/envs/cassis.post-deploy.sh`` (the four CPAN-only ones) at env creation.
    """
    perl = perl or perl_executable()
    if perl is None:
        return list(CASSIS_PERL_MODULES)
    probe = 'for my $m (@ARGV) { eval "require $m; 1" or print "$m\\n" }'
    try:
        proc = subprocess.run(
            [perl, "-e", probe, *CASSIS_PERL_MODULES],
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
    except (OSError, subprocess.SubprocessError):
        return list(CASSIS_PERL_MODULES)
    if proc.returncode != 0:
        return list(CASSIS_PERL_MODULES)
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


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


def verify_smips_dependencies() -> list[str]:
    """Pre-flight of the (still disabled) SMIPS wrapper: biopython and the ``smips.pl`` clone."""
    missing: list[str] = []
    if importlib.util.find_spec("Bio") is None:
        missing.append(
            "Missing Python package 'biopython' (installed when the environment is created "
            "from environment.yml or workflow/envs/cassis.yaml; nothing is installed at run time)"
        )
    if upstream_smips_script() is None:
        missing.append(
            f"Upstream SMIPS clone missing ({third_party_dir() / 'smips'}). "
            "Run 'funsuite setup' or 'funsuite bootstrap-cassis' during installation."
        )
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


def prepare_smips(reporter: PipelineReporter | None = None) -> None:
    """Pre-flight verification of the disabled SMIPS wrapper (T35)."""
    missing = verify_smips_dependencies()
    if missing:
        _raise_preflight("SMIPS", missing)
    if reporter:
        reporter.initialization(
            f"SMIPS pre-flight verified: smips.pl={upstream_smips_script()}. "
            "The tool is disabled until its wrapper lands (T35)."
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
    **kwargs: Any,
) -> Path:
    """Run the upstream ``cassis.pl`` once per anchor gene and return the output directory.

    Output layout (``<output_dir>/<sample>/cassis/``): ``annotation.tsv`` and
    ``genome.fasta`` (the upstream inputs), ``PROMOTERS/`` (written by cassis.pl, shared by
    all anchors), one ``<anchor>/`` directory per anchor with ``cassis.log`` (stdout/stderr
    of the driver) and the upstream ``meme/``, ``fimo/`` and ``CLUSTER/`` trees, and
    ``<sample>_cassis_runs.json`` describing every invocation. ``max_frequency`` is the
    legacy fraction spelling of ``frequency`` and wins when given.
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


def run_smips(
    input_path: str | Path,
    output_dir: str | Path = "results",
    reporter: PipelineReporter | None = None,
    log_file: Path | None = None,
    tool_idx: int = 1,
    total_tools: int = 1,
    **kwargs: Any,
) -> Path:
    """Run the pre-flight, then fail: the upstream ``smips.pl`` is not wrapped yet (T35).

    No output directory is created and no file is written. The legacy keyword arguments of
    the deleted substitute scan (``evalue`` / ``evalue_threshold`` / ``cassis_evalue``) are
    accepted and ignored so that ``funsuite smips``, ``funsuite mine`` and the Snakemake
    adapter keep parsing until T35 replaces them with the real InterProScan/SMIPS options.
    """
    prepare_smips(reporter=None)
    raise RuntimeError(
        f"{SMIPS_NOT_WRAPPED_MESSAGE} Input {Path(input_path)} was not processed; "
        f"no output was written under {Path(output_dir)}."
    )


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
    This function is reference code for the T35 parser tests; the anchor types consumed by
    the pipeline will come from ``<input>.anchor_genes.csv`` written by ``smips.pl`` itself.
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


class SMIPSTool(BaseTool):
    """Secondary metabolite anchor-gene prediction with the upstream ``smips.pl``.

    Disabled: ``run`` raises after the pre-flight because the real CLI is not yet wrapped
    (``docs/remediation/tasks/T35``). ``is_complete`` is always ``False`` so that output
    directories left behind by the deleted PyHMMER/Pfam substitute are never reused.
    """

    name = "smips"
    step = 1
    step_name = "BGC Identification"
    description = (
        "Secondary metabolite anchor-gene prediction from InterProScan domains with the "
        "upstream smips.pl — disabled: the real CLI is not yet wrapped "
        "(docs/remediation/tasks/T35)"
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

    def prepare(self, reporter: PipelineReporter | None = None) -> None:
        prepare_smips(reporter=reporter)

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
            **kwargs,
        )

    def is_complete(self, result_dir: str | Path) -> bool:
        # Never reuse: any existing results/<sample>/smips/ directory was written by the
        # deleted PyHMMER/Pfam substitute, not by smips.pl.
        return False


# Register tools automatically with ToolRegistry
registry.register(CASSISTool())
registry.register(SMIPSTool())
