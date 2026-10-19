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
Nothing in this module scores a motif, counts a binding site or delimits a cluster; the
cluster ``cassis.pl`` reports is read by ``consolidation/parsers/cassis.py`` (T33).

**One MEME Suite: 4.11.2 (T257, decision 35).** Every CASSIS run uses the MEME Suite of
``workflow/envs/meme.yaml`` (conda env ``funsuite-meme``, reached through ``FUNSUITE_MEME_DIR``),
pinned to 4.11.2 because antiSMASH 8.0.4's CASSIS accepts no other MEME (``check_prereqs`` of
``antismash/detection/cassis/__init__.py``: ``meme -version`` must print exactly 4.11.2, FIMO
4.11.2 or later) and the same ``bin/`` serves it; ``cassis.pl`` reads the ``fimo.txt`` that only
FIMO < 5 writes, in its 4.11 (``#pattern name``) and 4.12 (``# motif_id``) header formats
(lines 1527-1544). The pre-flight runs both version commands (:func:`meme_suite_version_problems`).

**Verified on macOS/arm64.** bioconda builds MEME 4.11.2 for linux-64 and osx-64, not
osx-arm64, so on Apple silicon ``funsuite setup`` creates ``workflow/envs/meme.yaml`` for osx-64
(Rosetta 2). The annotation and genome files written by this module are accepted by the real
``cassis.pl`` (steps 0-3, ``tests/test_cassis.py``), and the full prediction ran with MEME 4.11.2
on 2026-10-20 (T257: the gliotoxin and five other anchors of Af293 chromosome 6, with the same
predictions and borders as MEME 4.12.0, ``docs/bgc_mining.md``). Not yet run on a native Linux
host.

**SMIPS (T35): wrapped.** :func:`run_smips` writes the proteome of the genome to
``proteins.fasta`` (one protein per gene ID: the CDS ``/translation``, or the translation
derived from the sequence; the longest isoform; ``*`` stripped as ``smips.pl`` itself does,
lines 933-958) and the CDS outer spans to the five-column ``annotation.tsv``, runs InterProScan 6
(a Nextflow pipeline; Blum et al. 2026, Bioinform Adv 6(1):vbag141) on the proteome::

    NXF_OFFLINE=true nextflow -log interproscan_nextflow.log run <install>/pipeline/main.nf \\
        -profile <engine> -work-dir interproscan_work --input proteins.fasta \\
        --datadir <install>/data --interpro 110.0 --skip-interpro-version-check \\
        --applications PROSITE-patterns,SUPERFAMILY,Pfam,SMART,NCBIFAM --formats tsv \\
        --outdir . --outprefix proteins.fasta --max-workers <n> --no-matches-api

(the member databases of ``smips.pl`` line 305 — ``PrositePatterns,SuperFamily,PfamA,SMART,
TIGRFAM``, the names of InterProScan 5.19-5.33 — in the spellings of the InterProScan 6 analyses
table, where NCBIFAM includes TIGRFAMs; ``--formats tsv`` only, because the ``html`` output of that
line no longer exists and the upstream README calls it optional; ``--interpro`` pins the data
release and ``--skip-interpro-version-check`` / ``--no-matches-api`` keep the run off the network;
``--max-workers`` is what the InterProScan 6 docs map InterProScan 5 ``-cpu`` to) and then the
upstream script on the TSV::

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
the fixture; the anchor types the pipeline consumes come from ``smips.pl``. FunSuite ships no
copy of ``smips.pl``'s InterPro -> domain table (``%iprs``, lines 72-142): the former
``data/cassis/smips_domains.json`` was deleted in T65 (GPL-3.0-or-later, and nothing read it).

``smips.pl`` calls ``keys`` on hash references (lines 515, 524-525, 545, 732, 754, 831-846
and 871), a syntax perl 5.24 removed, so it compiles only with perl 5.14-5.22:
``workflow/envs/smips.yaml`` pins ``perl <5.24`` and the pre-flight compiles the script
(``perl -c``). ``smips.pl`` reads columns 1, 7, 8, 12 and 13 of the TSV and accepts 11-15
columns (lines 355-391); InterProScan 6 writes the same 15 columns as InterProScan 5, without a
header, and only column 10 changed (the match source instead of ``T``), which ``smips.pl`` never
reads.

Mandatory Rule: all downloads and configurations occur during installation and NOT during
initialization or pipeline execution. ``bootstrap_cassis`` (``funsuite setup`` /
``funsuite bootstrap-cassis``) clones the two upstream repositories into ``third_party/cassis``
and ``third_party/smips`` (or ``FUNSUITE_CASSIS_CLONE_DIR`` / ``FUNSUITE_SMIPS_CLONE_DIR``, T131); the Perl modules come
from ``workflow/envs/cassis.yaml`` / ``workflow/envs/smips.yaml`` (plus their
``*.post-deploy.sh`` for the CPAN-only ones) and the MEME Suite from ``workflow/envs/meme.yaml``
when those environments are created. InterProScan 6 downloads missing data itself at run time
and has no offline or download-only option, so ``bootstrap_interproscan`` (``funsuite setup``,
T80) prepares everything a run would otherwise fetch, in ``third_party/interproscan-6.0.2.2/``
(or ``FUNSUITE_INTERPROSCAN_DIR``): the pipeline clone at tag 6.0.2.2, the InterPro 110.0 data
of the five member databases SMIPS runs (six md5-pinned EBI archives, about 1.9 GB compressed)
and the member-tool images, pulled with the host's container engine. Nextflow and the Java 17
it runs on come from ``workflow/envs/smips.yaml``. The pre-flight (:func:`check_interproscan`)
checks exactly what the pipeline would otherwise download: the pipeline release, each data
directory ``FIND_DATABASES`` looks for, every image locally present, and Nextflow >= 25.10.4
(whose launcher checks for Java 17-26).

Environments. Both wrappers only launch programs: ``perl`` with the modules of its spec and, for
SMIPS, Nextflow on the spec's Java; the Python side (biopython) runs wherever FunSuite runs. The
two perl stacks cannot share an environment (``cassis.pl`` needs perl >= 5.30, ``smips.pl``
perl < 5.24), so ``funsuite setup`` stores ``FUNSUITE_CASSIS_ENV`` and ``FUNSUITE_SMIPS_ENV``
(the prefixes of ``funsuite-cassis`` and ``funsuite-smips``) in every funsuite environment, like
the other ``FUNSUITE_<TOOL>_ENV`` variables (``tool_envs``). When one is set, its ``perl`` (and
``nextflow`` with ``JAVA_HOME``) is used and nothing else: a program missing there is not looked
up on ``PATH``. That lets the root environment (CLI, web runner, Snakemake ``onstart`` gate) run
both tools. Unset, the ``perl`` / ``nextflow`` on ``PATH`` is used, as inside the tool's own
environment or its Snakemake rule environment.

**Verified on the macOS/arm64 development host** with Docker Desktop (amd64 emulation),
2026-09-24: the installer (8.2 GB of data on disk, four images), the pre-flight, and a full
``funsuite smips`` run on the 1248 proteins of Af293 chromosome 6 (InterProScan 551-623 s, no
download task, no network lookup; ``tests/fixtures/smips/interproscan6``). The Apptainer,
Singularity and Podman routes are **unverified** (none is installed here).
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import logging
import math
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqRecord import SeqRecord

from .base import BaseTool, extract_sample_name, registry, resolve_tool_output_dir
from .pipeline_steps import BGC_MINING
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
from .defaults import resolve_cpus
from .reporting import PipelineReporter, TimeLimit, ToolTimeoutError, run_installation, run_process
from .tool_assets import asset_dir_variable, asset_root_hint, default_asset_root, tool_asset_root
from .tool_envs import env_bin_dir, env_prefix, tool_subprocess_env, unset_variable_note

logger = logging.getLogger(__name__)

# Upstream source repositories (cloned by ``bootstrap_cassis``) and the commits the wrappers and
# the consolidation parsers were verified against (consolidation/parsers/cassis.py, smips.py).
CASSIS_REPO_URL = "https://github.com/lu-p-us/cassis.git"
SMIPS_REPO_URL = "https://github.com/lu-p-us/smips.git"
CASSIS_COMMIT = "aacb8540849a90a3fb7040a7bbb6677395337319"
SMIPS_COMMIT = "cfbd7fce69faaf47ae291b3c2fe4d2e37b15f478"
#: ``bootstrap_cassis(clones=...)`` keys: label, repository, pinned commit, directory name.
UPSTREAM_CLONES: dict[str, tuple[str, str, str, str]] = {
    "cassis": ("CASSIS", CASSIS_REPO_URL, CASSIS_COMMIT, "cassis"),
    "smips": ("SMIPS", SMIPS_REPO_URL, SMIPS_COMMIT, "smips"),
}
#: Variables that name a clone's directory (T131): ``<clone key>_clone`` is the asset-root name
#: (:func:`tool_assets.asset_dir_variable`), the directory name above is its default under
#: ``third_party/``. Strict like every asset root: a named directory is never replaced by the default.
CASSIS_CLONE_DIR_VAR = asset_dir_variable("cassis_clone")
SMIPS_CLONE_DIR_VAR = asset_dir_variable("smips_clone")
#: What ``FUNSUITE_CASSIS_DIR`` was until T131: a "managed" directory ``bootstrap_cassis`` created
#: and nothing read (the clones were never in it). Refused when set, never ignored (:func:`retired_cassis_dir_problem`).
RETIRED_CASSIS_DIR_VARIABLE = "FUNSUITE_CASSIS_DIR"

#: Citation recorded in every run manifest.
CASSIS_CITATION = (
    "Wolf T, Shelest V, Nath N, Shelest E. CASSIS and SMIPS: promoter-based prediction of "
    "secondary metabolite gene clusters in eukaryotic genomes. Bioinformatics. "
    "2016;32(8):1138-1143. doi:10.1093/bioinformatics/btv713"
)

#: Provenance label of everything ``cassis.pl`` writes (an upstream tool, not a heuristic).
CASSIS_METHOD = "cassis"

#: The perl environments of the two drivers (module docstring, "Environments"): the spec, the
#: conda env ``funsuite setup`` creates from it, and the variable naming that env's prefix.
CASSIS_ENV_FILE = "workflow/envs/cassis.yaml"
CASSIS_ENV_NAME = "funsuite-cassis"
CASSIS_ENV_VAR = "FUNSUITE_CASSIS_ENV"
SMIPS_ENV_FILE = "workflow/envs/smips.yaml"
SMIPS_ENV_NAME = "funsuite-smips"
SMIPS_ENV_VAR = "FUNSUITE_SMIPS_ENV"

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

#: The helper environment of the MEME Suite (T32, T257): its spec, the conda env ``funsuite setup``
#: creates from it, and the variable naming that env's ``bin/`` (``setup_envs.TOOL_ENVS["meme"]``).
MEME_ENV_FILE = "workflow/envs/meme.yaml"
MEME_ENV_NAME = "funsuite-meme"
MEME_DIR_VAR = "FUNSUITE_MEME_DIR"

#: The one MEME Suite every CASSIS run uses (T257, decision 35), and the one
#: ``workflow/envs/meme.yaml`` pins: antiSMASH 8.0.4's CASSIS requires ``meme -version`` to print
#: exactly this (``expected_memesuite_version = (4, 11, 2)``; "later versions of MEME are broken,
#: e.g. 5.5.2 ignores the `-nmotifs` arg"), and the same ``bin/`` serves ``cassis.pl``.
MEME_SUPPORTED_VERSION = "4.11.2"

#: FIMO versions CASSIS accepts, ``[first, end)``: antiSMASH 8.0.4 takes FIMO 4.11.2 or later, and
#: ``cassis.pl`` reads the ``fimo.txt`` that FIMO writes before 5.0 (lines 1459, 1518).
FIMO_VERSION_RANGE: tuple[tuple[int, ...], tuple[int, ...]] = ((4, 11, 2), (5,))

#: The command-line flag that makes each MEME Suite program print its version and exit
#: (``meme -version`` as antiSMASH's ``run_meme_version`` runs it, ``fimo --version``).
MEME_VERSION_FLAGS: dict[str, str] = {"meme": "-version", "fimo": "--version"}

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

#: InterProScan 6 (Blum M, Hobbs E, Florentino L, Bateman A. *InterProScan 6: a modern
#: large-scale protein function annotation pipeline.* Bioinform Adv 2026;6(1):vbag141,
#: DOI 10.1093/bioadv/vbag141; https://github.com/ebi-pf-team/interproscan6, Apache-2.0), a
#: Nextflow pipeline. "InterProScan 5.78-109.0 is the final release of InterProScan 5. To annotate
#: sequences with future InterPro releases, please upgrade to InterProScan 6."
#: (https://interproscan-docs.readthedocs.io/en/v5/, read 2026-09-24). The release pinned here is
#: 6.0.2.2 (2026-09-09), ``manifest.version`` of its ``nextflow.config``, at this commit.
INTERPROSCAN_VERSION = "6.0.2.2"
INTERPROSCAN_COMMIT = "d431542d5583393669fba1c32dcdf1eac00c9d73"
INTERPROSCAN_REPO_URL = "https://github.com/ebi-pf-team/interproscan6.git"
INTERPROSCAN_CITATION = (
    "Blum M, Hobbs E, Florentino L, Bateman A. InterProScan 6: a modern large-scale protein "
    "function annotation pipeline. Bioinform Adv. 2026;6(1):vbag141. doi:10.1093/bioadv/vbag141"
)

#: InterPro data release passed as ``--interpro``. The upstream README: "we strongly recommend
#: pinning a specific version (e.g. ``--interpro 110.0``) to ensure reproducibility"; 110.0 is the
#: last entry of ``6.0/versions.json`` (read 2026-09-24), i.e. what ``latest`` resolved to.
INTERPRO_DATA_VERSION = "110.0"

#: Where the pipeline's DOWNLOAD process fetches data (``FTP_URL`` of
#: ``lib/uk/ac/ebi/interpro/InterProScan.groovy`` plus the release's major.minor):
#: ``<url>/<archive>/<archive>-<version>.tar.gz`` and its ``.md5``, unpacked with
#: ``tar -C <datadir> -zxf`` (``modules/download/main.nf``), plus the compatible data releases.
INTERPROSCAN_DATA_URL = "https://ftp.ebi.ac.uk/pub/software/unix/iprscan/6/6.0"

#: md5 and ``Content-Length`` (read 2026-09-24) of the archives the SMIPS member databases need
#: under InterPro 110.0, keyed by (archive, version) as DOWNLOAD names them. Pinned so that a
#: replaced archive is refused even when its published ``.md5`` changed with it.
INTERPROSCAN_DATA_ARCHIVES: dict[tuple[str, str], tuple[str, int]] = {
    ("interpro", INTERPRO_DATA_VERSION): ("2e68b544b93c88fac63d9a0fc0ddb401", 11_276_884),
    ("pfam", "38.2"): ("fac570f0b7ec961e0f1fb9e7b7175ab1", 410_171_863),
    ("ncbifam", "20.0"): ("9bf387e1765319519d65c29b3a0cdefc", 432_152_420),
    ("superfamily", "1.75"): ("fb7fd0761f9943872dc7271c23707519", 992_928_467),
    ("smart", "9.0"): ("d6398fe91c79d713e0025b9bc8a96378", 31_852_573),
    ("prosite", "2026_01"): ("5cde09bd09072f9456f2debea5de8015", 7_833_644),
}

#: Member databases ``smips.pl`` runs InterProScan with (line 305: ``PrositePatterns,
#: SuperFamily,PfamA,SMART,TIGRFAM``), spelled as the InterProScan 6 analyses table names them
#: (NCBIFAM "including TIGRFAMs"). InterProScan 6 matches names case-insensitively, ignoring
#: hyphens, underscores and spaces, so the InterProScan 5 spellings resolve to the same entries.
INTERPROSCAN_APPLICATIONS: tuple[str, ...] = (
    "PROSITE-patterns",
    "SUPERFAMILY",
    "Pfam",
    "SMART",
    "NCBIFAM",
)

#: For each application: its ``appsConfig`` key and data ``dir`` (``conf/applications.config``).
#: The key is also the ``databases.json`` name after upstream normalisation, which gives the data
#: version; the pipeline downloads the application's data unless ``<datadir>/<dir>/<version>/``
#: is a directory (``FIND_DATABASES``, ``modules/download/main.nf``).
INTERPROSCAN_APPLICATION_DATA: dict[str, tuple[str, str]] = {
    "PROSITE-patterns": ("prositepatterns", "prosite"),
    "SUPERFAMILY": ("superfamily", "superfamily"),
    "Pfam": ("pfam", "pfam"),
    "SMART": ("smart", "smart"),
    "NCBIFAM": ("ncbifam", "ncbifam"),
}

#: Images the processes of each application run in (``container`` lines of
#: ``modules/{pftools,superfamily,hmmer,smart}/main.nf``), and the image every run needs
#: (``ADD_XREFS`` and ``REPRESENTATIVE_LOCATIONS``). ``interpro/download:1.0`` runs only when data
#: is missing, which the pre-flight rules out. All are published for linux/amd64 only.
INTERPROSCAN_APPLICATION_IMAGES: dict[str, tuple[str, ...]] = {
    "PROSITE-patterns": ("interpro/pftools:3.2.12",),
    "SUPERFAMILY": ("interpro/hmmer:3.3",),
    "Pfam": ("interpro/hmmer:3.3",),
    "SMART": ("interpro/smart:1.0",),
    "NCBIFAM": ("interpro/hmmer:3.3",),
}
INTERPROSCAN_COMMON_IMAGES: tuple[str, ...] = ("interpro/groovy:4.0.27-1",)
INTERPROSCAN_IMAGE_PLATFORM = "linux/amd64"

#: Container engines the pipeline has a profile for, in the order ``funsuite setup`` picks the
#: first usable one. InterProScan 6 can run "bare metal" with every member tool on PATH, which
#: upstream discourages; FunSuite does not support it.
INTERPROSCAN_CONTAINER_ENGINES: tuple[str, ...] = ("docker", "podman", "apptainer", "singularity")

#: ``nextflowVersion = "!>=25.10.4"`` in the pipeline's ``nextflow.config``. Nextflow itself
#: "requires Bash 3.2 (or later) and Java 17 (or later, up to 26)", which its launcher checks.
NEXTFLOW_MIN_VERSION: tuple[int, int, int] = (25, 10, 4)

#: The only InterProScan output ``smips.pl`` reads (line 259); the ``html`` of line 305 no
#: longer exists and is optional per the upstream README.
INTERPROSCAN_FORMAT = "tsv"

#: Inside an install (:func:`interproscan_dir`): the pipeline clone, the ``--datadir``, the
#: Apptainer/Singularity images (``NXF_<ENGINE>_LIBRARYDIR``) and the record ``funsuite setup``
#: writes of what it installed (the container engine in particular).
INTERPROSCAN_PIPELINE_DIR = "pipeline"
INTERPROSCAN_DATA_DIR = "data"
INTERPROSCAN_IMAGES_DIR = "containers"
INTERPROSCAN_INSTALL_RECORD = "funsuite_install.json"

#: File names inside ``results/<sample>/smips/``. ``smips.pl`` names the InterProScan TSV
#: after the FASTA (line 309) and writes its two tables next to the TSV (lines 509, 790).
SMIPS_PROTEINS_FILE = "proteins.fasta"
SMIPS_INTERPROSCAN_TSV = "proteins.fasta.tsv"
SMIPS_INTERPROSCAN_LOG = "interproscan.log"
SMIPS_NEXTFLOW_LOG = "interproscan_nextflow.log"
SMIPS_WORK_DIR = "interproscan_work"
SMIPS_LOG = "smips.log"

#: ``<sample>_smips_runs.json``: the InterProScan and smips.pl invocations of one run.
SMIPS_RUNS_MANIFEST_SUFFIX = "_smips_runs.json"

#: ``<sample>_smips_anchors.txt``: anchor gene IDs of the types ``smips2cassis.pl`` forwards
#: to ``cassis.pl`` (``SMIPS_CASSIS_ANCHOR_TYPES`` of the parser), for ``--anchors-file``.
SMIPS_ANCHORS_FILE_SUFFIX = "_smips_anchors.txt"

#: Domain labels ``smips.pl`` counts as PKS-type when it decides hybrids (``MT`` is
#: commented out upstream and therefore excluded here too). Derived from smips.pl
#: (GPL-3.0-or-later): see the upstream notice above ``classify_smips_anchor``.
SMIPS_PKS_DOMAINS: frozenset[str] = frozenset({"KS", "AT", "Cyc", "KR", "DH", "ER"})

#: Domain labels ``smips.pl`` counts as NRPS-type when it decides hybrids.
SMIPS_NRPS_DOMAINS: frozenset[str] = frozenset({"A", "C"})

__all__ = [
    "ANNOTATION_FILE_NAME",
    "CASSIS_CITATION",
    "CASSIS_COMMIT",
    "CASSIS_DEFAULT_FIMO_PVALUE",
    "CASSIS_DEFAULT_FREQUENCY",
    "CASSIS_DEFAULT_GAP_LENGTH",
    "CASSIS_DEFAULT_MEME_EVALUE",
    "CASSIS_METHOD",
    "CASSIS_PERL_MODULES",
    "CASSIS_REPO_URL",
    "FIMO_VERSION_RANGE",
    "GENOME_FILE_NAME",
    "INTERPROSCAN_APPLICATIONS",
    "INTERPROSCAN_APPLICATION_DATA",
    "INTERPROSCAN_APPLICATION_IMAGES",
    "INTERPROSCAN_CITATION",
    "INTERPROSCAN_COMMIT",
    "INTERPROSCAN_COMMON_IMAGES",
    "INTERPROSCAN_CONTAINER_ENGINES",
    "INTERPROSCAN_DATA_ARCHIVES",
    "INTERPROSCAN_DATA_URL",
    "INTERPROSCAN_FORMAT",
    "INTERPROSCAN_REPO_URL",
    "INTERPROSCAN_VERSION",
    "INTERPRO_DATA_VERSION",
    "MEME_BINARIES",
    "MEME_SUPPORTED_VERSION",
    "MEME_VERSION_FLAGS",
    "NEXTFLOW_MIN_VERSION",
    "RUNS_MANIFEST_SUFFIX",
    "SMIPS_ANCHORS_FILE_SUFFIX",
    "SMIPS_COMMIT",
    "SMIPS_INTERPROSCAN_TSV",
    "SMIPS_METHOD",
    "SMIPS_NRPS_DOMAINS",
    "SMIPS_PERL_MAX_VERSION",
    "SMIPS_PERL_MODULES",
    "SMIPS_PKS_DOMAINS",
    "SMIPS_PROTEINS_FILE",
    "SMIPS_REPO_URL",
    "SMIPS_RUNS_MANIFEST_SUFFIX",
    "SMIPS_CLONE_DIR_VAR",
    "SMIPS_WORK_DIR",
    "UPSTREAM_CLONES",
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
    "canonical_interproscan_application",
    "cassis_manifest_path",
    "check_cassis_assets",
    "check_cassis_perl_modules",
    "check_interproscan",
    "classify_smips_anchor",
    "container_engine_problem",
    "container_engine_problems",
    "container_engine_remedy",
    "detect_container_engine",
    "find_interproscan",
    "find_meme_binaries",
    "format_fimo_pvalue",
    "format_meme_evalue",
    "frequency_cutoff_percent",
    "interproscan_container_problems",
    "interproscan_data_problems",
    "interproscan_dir",
    "interproscan_image_present",
    "interproscan_images",
    "interproscan_install_problems",
    "interproscan_install_record",
    "interproscan_no_engine_hint",
    "interproscan_pipeline_version",
    "interproscan_run_environment",
    "interproscan_setup_hint",
    "interproscan_tsv_ids",
    "is_cassis_complete",
    "is_smips_complete",
    "load_cassis_manifest",
    "load_smips_manifest",
    "managed_interproscan_dir",
    "meme_bin_dir",
    "meme_suite_version_problems",
    "meme_suite_versions",
    "nextflow_image_file",
    "nextflow_problem",
    "nextflow_version",
    "normalise_interproscan_applications",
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


def upstream_cassis_dir() -> Path:
    """Upstream CASSIS clone: ``FUNSUITE_CASSIS_CLONE_DIR`` when it is set (strict), else
    ``third_party/cassis`` of the checkout (:func:`tool_assets.tool_asset_root`). ``funsuite setup``
    clones into it."""
    return tool_asset_root("cassis_clone", relative=UPSTREAM_CLONES["cassis"][3])


def upstream_smips_dir() -> Path:
    """Upstream SMIPS clone: ``FUNSUITE_SMIPS_CLONE_DIR`` when it is set (strict), else
    ``third_party/smips`` of the checkout (:func:`tool_assets.tool_asset_root`). ``funsuite setup``
    clones into it."""
    return tool_asset_root("smips_clone", relative=UPSTREAM_CLONES["smips"][3])


def upstream_clone_dir(key: str) -> Path:
    """The clone of ``key``, a key of :data:`UPSTREAM_CLONES`."""
    return {"cassis": upstream_cassis_dir, "smips": upstream_smips_dir}[key]()


def retired_cassis_dir_problem() -> str | None:
    """Why a set ``FUNSUITE_CASSIS_DIR`` is refused (T131), or ``None`` when it is unset or empty.

    The variable named a "managed" directory that ``bootstrap_cassis`` created and nothing read:
    the clones were never in it. It is not read as an alias of the two clone variables (they name
    different directories), so a run never uses a location you did not name. Every CASSIS, SMIPS
    and ICS BGC pre-flight and ``bootstrap_cassis`` report it.
    """
    if not os.environ.get(RETIRED_CASSIS_DIR_VARIABLE):
        return None
    return (
        f"{RETIRED_CASSIS_DIR_VARIABLE} is no longer read: it named an empty 'managed' directory "
        "that nothing used, and the upstream clones were never in it. To keep a clone somewhere "
        f"other than third_party/, set {CASSIS_CLONE_DIR_VAR} (cassis.pl) and/or "
        f"{SMIPS_CLONE_DIR_VAR} (smips.pl) to the clone's own directory; 'funsuite setup' then "
        f"clones there and every run reads it there. Otherwise unset {RETIRED_CASSIS_DIR_VARIABLE}. "
        "It is refused rather than ignored so that a run never uses a location you did not name."
    )


def upstream_cassis_script() -> Path | None:
    """Path to the upstream ``cassis.pl``, or ``None``."""
    script = upstream_cassis_dir() / "cassis.pl"
    return script if script.is_file() else None


def upstream_cassis_meme_script() -> Path | None:
    """Path to ``cassis_meme.pl``, which ``cassis.pl`` requires from its own directory."""
    script = upstream_cassis_dir() / "cassis_meme.pl"
    return script if script.is_file() else None


def upstream_smips_script() -> Path | None:
    """Path to the upstream ``smips.pl`` (:func:`upstream_smips_dir`), or ``None``."""
    script = upstream_smips_dir() / "smips.pl"
    return script if script.is_file() else None


def check_cassis_assets() -> bool:
    """True when both upstream clones (``cassis.pl`` and ``smips.pl``) are present."""
    return upstream_cassis_script() is not None and upstream_smips_script() is not None


# ==============================================================================
# Binaries: perl (+ modules) and the MEME Suite
# ==============================================================================


def _env_program(variable: str | None, program: str) -> str | None:
    """``program`` in the ``bin/`` of the environment ``variable`` names when it is set (strict:
    no ``PATH`` fallback), else ``program`` on ``PATH``; ``None`` when not found."""
    bin_dir = env_bin_dir(variable) if variable else None
    if bin_dir is None:
        return shutil.which(program)
    candidate = bin_dir / program
    return str(candidate) if candidate.is_file() and os.access(candidate, os.X_OK) else None


def perl_executable(variable: str | None = None) -> str | None:
    """The ``perl`` a driver runs with, or ``None``.

    ``variable`` is :data:`CASSIS_ENV_VAR` or :data:`SMIPS_ENV_VAR`: when it is set, the perl of
    that environment and nothing else; otherwise (or without ``variable``) the ``perl`` on PATH,
    the one of the activated environment.
    """
    return _env_program(variable, "perl")


def _perl_location(variable: str) -> str:
    """Where :func:`perl_executable` looked, for the pre-flight messages."""
    bin_dir = env_bin_dir(variable)
    return f"{bin_dir} (${variable})" if bin_dir is not None else "PATH"


def perl_env_hint(variable: str, env_name: str) -> str:
    """The fix when the perl of ``PATH`` lacks what a driver needs because ``variable`` is unset
    (e.g. the root environment before ``funsuite setup`` stored it); empty when it is set."""
    if env_bin_dir(variable) is not None:
        return ""
    return (
        f" {variable} is not set, so the perl on PATH was used: 'funsuite setup' stores "
        f"{variable}, the prefix of conda env '{env_name}', in every funsuite environment, or run "
        f"inside '{env_name}'.{unset_variable_note(variable)}"
    )


def perl_run_environment(variable: str, base: dict[str, str] | None = None) -> dict[str, str]:
    """Environment of a program run from the environment ``variable`` names.

    Its ``bin/`` leads ``PATH`` (``tool_envs.tool_subprocess_env``) and, when it holds the conda
    openjdk (``lib/jvm``, which that package's activation script exports), ``JAVA_HOME`` points at
    it so the Nextflow launcher starts that Java. Unset, the current environment is returned.
    """
    env = dict(os.environ if base is None else base)
    bin_dir = env_bin_dir(variable)
    if bin_dir is None:
        return env
    env = tool_subprocess_env(bin_dir, env)
    prefix = env_prefix(variable)
    if prefix is not None and (prefix / "lib" / "jvm" / "bin" / "java").is_file():
        env["JAVA_HOME"] = str(prefix / "lib" / "jvm")
    return env


def check_cassis_perl_modules(
    perl: str | None = None, modules: Sequence[str] = CASSIS_PERL_MODULES
) -> list[str]:
    """Return the ``modules`` (default :data:`CASSIS_PERL_MODULES`) that ``perl`` cannot load.

    One ``perl -e`` probe; every module is reported when perl itself is unusable. Nothing is
    installed here: the modules come from ``workflow/envs/cassis.yaml`` / ``smips.yaml``
    (conda packages) and their ``*.post-deploy.sh`` (the CPAN-only ones) at env creation.
    """
    perl = perl or perl_executable(CASSIS_ENV_VAR)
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
    perl = perl or perl_executable(SMIPS_ENV_VAR)
    script = script or upstream_smips_script()
    if perl is None:
        return f"perl not found on {_perl_location(SMIPS_ENV_VAR)}"
    if script is None:
        return f"smips.pl not found ({upstream_smips_dir()})"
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
    """Default InterProScan install of ``bootstrap_interproscan`` (``third_party/interproscan-<v>/``)."""
    return default_asset_root("interproscan", relative=f"interproscan-{INTERPROSCAN_VERSION}")


def interproscan_dir() -> Path:
    """The InterProScan install: ``FUNSUITE_INTERPROSCAN_DIR``, else the install of
    ``funsuite setup`` (:func:`managed_interproscan_dir`; :func:`tool_assets.tool_asset_root`).
    ``funsuite setup`` installs into it."""
    return tool_asset_root("interproscan", relative=f"interproscan-{INTERPROSCAN_VERSION}")


def find_interproscan(explicit: str | Path | None = None) -> str | None:
    """Resolve the InterProScan install: an explicit directory, else :func:`interproscan_dir`.

    An install is a directory holding the pipeline clone (``pipeline/main.nf``), its data and the
    record of ``funsuite setup``. InterProScan 6 has no executable of its own (Nextflow runs it),
    so there is no PATH lookup. Nothing is installed here: :func:`bootstrap_interproscan` does it.
    """
    directory = Path(explicit).expanduser().resolve() if explicit else interproscan_dir()
    if (directory / INTERPROSCAN_PIPELINE_DIR / "main.nf").is_file():
        return str(directory)
    return None


def interproscan_install_record(install_dir: str | Path) -> dict[str, Any] | None:
    """The ``funsuite_install.json`` ``funsuite setup`` wrote into an install, or ``None``."""
    try:
        data = json.loads(
            (Path(install_dir) / INTERPROSCAN_INSTALL_RECORD).read_text(encoding="utf-8")
        )
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def interproscan_pipeline_version(install_dir: str | Path) -> str | None:
    """``manifest.version`` of the clone's ``nextflow.config`` (e.g. ``6.0.2.2``), or ``None``."""
    try:
        text = (Path(install_dir) / INTERPROSCAN_PIPELINE_DIR / "nextflow.config").read_text(
            encoding="utf-8", errors="replace"
        )
    except OSError:
        return None
    block = re.search(r"^manifest\s*\{(.*?)^\}", text, re.DOTALL | re.MULTILINE)
    match = re.search(r'^\s*version\s*=\s*"([^"]+)"', block.group(1), re.MULTILINE) if block else None
    return match.group(1) if match else None


def _application_key(name: str) -> str:
    """InterProScan 6's own normalisation of an ``--applications`` name (``InterProScan.groovy``:
    lower case, hyphens, underscores and whitespace dropped)."""
    return re.sub(r"[-_\s]", "", name.lower())


def canonical_interproscan_application(name: str) -> str | None:
    """The :data:`INTERPROSCAN_APPLICATIONS` entry ``name`` resolves to, or ``None``."""
    key = _application_key(name)
    for application, (config_key, _directory) in INTERPROSCAN_APPLICATION_DATA.items():
        if config_key == key:
            return application
    return None


def interproscan_setup_hint() -> str:
    """The installation step that provides InterProScan (nothing is downloaded at run time)."""
    where = asset_root_hint("interproscan") or " FUNSUITE_INTERPROSCAN_DIR can name another location."
    return (
        f"Run 'funsuite setup' during installation: it installs InterProScan {INTERPROSCAN_VERSION} "
        f"into {interproscan_dir()} with the InterPro {INTERPRO_DATA_VERSION} data of the SMIPS "
        "member databases (about 1.9 GB) and the member-tool images, which InterProScan 6 would "
        "otherwise download at run time. A TSV computed elsewhere (--interproscan-tsv / "
        f"smips.interproscan_tsv) needs no InterProScan.{where}"
    )


def interproscan_data_problems(
    install_dir: str | Path, applications: Sequence[str] = INTERPROSCAN_APPLICATIONS
) -> list[str]:
    """What InterProScan would download for ``applications`` from the data of ``install_dir``.

    Mirrors the pipeline (``subworkflows/init/databases`` and ``FIND_DATABASES``): the InterPro
    release is present when ``interpro/<release>/databases.json`` exists, and an application when
    ``<dir>/<version>/`` is a directory, ``<version>`` being its ``databases.json`` entry.
    """
    data_dir = Path(install_dir) / INTERPROSCAN_DATA_DIR
    databases_json = data_dir / "interpro" / INTERPRO_DATA_VERSION / "databases.json"
    unknown = [app for app in applications if canonical_interproscan_application(app) is None]
    problems: list[str] = []
    if unknown:
        problems.append(
            f"InterProScan application(s) {', '.join(unknown)} are not installed by 'funsuite "
            f"setup', which provides the data and images of the SMIPS set only "
            f"({','.join(INTERPROSCAN_APPLICATIONS)}); InterProScan 6 would download theirs at run "
            "time. Remove them from smips.applications / --applications."
        )
    if not databases_json.is_file():
        missing_release = (
            f"InterPro {INTERPRO_DATA_VERSION} data missing ({databases_json}). "
            f"{interproscan_setup_hint()}"
        )
        return [*problems, missing_release]
    try:
        raw = json.loads(databases_json.read_text(encoding="utf-8"))
        versions = {re.sub(r"[\s\-]+", "", str(k)).lower(): str(v) for k, v in raw.items()}
    except (OSError, ValueError, AttributeError) as exc:
        return [*problems, f"Unreadable {databases_json}: {exc}. {interproscan_setup_hint()}"]
    missing: list[str] = []
    for application in applications:
        canonical = canonical_interproscan_application(application)
        if canonical is None:
            continue
        key, directory = INTERPROSCAN_APPLICATION_DATA[canonical]
        version = versions.get(key)
        if version is None:
            missing.append(f"{canonical}: no entry in {databases_json.name}")
        elif not (data_dir / directory / version).is_dir():
            missing.append(f"{canonical}: {data_dir / directory / version}")
    if missing:
        problems.append(
            f"InterProScan data incomplete in {data_dir}: {'; '.join(missing)}. "
            f"{interproscan_setup_hint()}"
        )
    return problems


def interproscan_images(applications: Sequence[str] = INTERPROSCAN_APPLICATIONS) -> list[str]:
    """Container images a run of ``applications`` uses (unknown names contribute none)."""
    images: dict[str, None] = {}
    for application in applications:
        canonical = canonical_interproscan_application(application)
        for image in INTERPROSCAN_APPLICATION_IMAGES.get(canonical or "", ()):
            images.setdefault(image, None)
    for image in INTERPROSCAN_COMMON_IMAGES:
        images.setdefault(image, None)
    return list(images)


def nextflow_image_file(image: str) -> str:
    """File name Nextflow looks up in ``NXF_<ENGINE>_LIBRARYDIR`` for ``image``
    (``SingularityCache.simpleName``, Nextflow 26.04.3: ``:`` and ``/`` become ``-``, plus ``.img``)."""
    return image.replace(":", "-").replace("/", "-") + ".img"


def _engine_image_reference(engine: str, image: str) -> str:
    # The pipeline's podman profile sets `podman.registry = 'docker.io'`.
    return f"docker.io/{image}" if engine == "podman" else image


def container_engine_problem(engine: str) -> str | None:
    """Why ``engine`` cannot run containers here, or ``None``. Docker and Podman must reach their
    daemon/service (``<engine> info``); Apptainer and Singularity only need to run."""
    executable = shutil.which(engine)
    if executable is None:
        return f"'{engine}' not found on PATH"
    probe = [executable, "info"] if engine in ("docker", "podman") else [executable, "--version"]
    try:
        proc = subprocess.run(probe, capture_output=True, text=True, check=False, timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        return f"'{engine} {probe[1]}' could not run: {exc}"
    if proc.returncode != 0:
        lines = [line.strip() for line in (proc.stderr or proc.stdout).splitlines() if line.strip()]
        detail = lines[-1] if lines else f"exit status {proc.returncode}"
        return f"'{engine} {probe[1]}' failed: {detail}"
    return None


def container_engine_problems() -> dict[str, str | None]:
    """Every engine of :data:`INTERPROSCAN_CONTAINER_ENGINES` with its own
    :func:`container_engine_problem` (``None``: usable), in preference order."""
    return {engine: container_engine_problem(engine) for engine in INTERPROSCAN_CONTAINER_ENGINES}


def detect_container_engine() -> str | None:
    """The first usable engine of :data:`INTERPROSCAN_CONTAINER_ENGINES` (installation time)."""
    for engine in INTERPROSCAN_CONTAINER_ENGINES:
        if container_engine_problem(engine) is None:
            return engine
    return None


def container_engine_remedy(engine: str) -> str:
    """What makes ``engine`` usable again on this platform, as a sentence fragment.

    It tells an engine that is not installed (not on this shell's ``PATH``) from one that is
    installed but does not answer: Docker's daemon (Docker Desktop on macOS), Podman's machine
    (macOS) or service (Linux). Apptainer and SingularityCE have no daemon: they only need to run.
    """
    if shutil.which(engine) is None:
        return f"install {engine} or put it on the PATH of this shell"
    if engine == "docker":
        if sys.platform == "darwin":
            start = "start Docker Desktop (`open -a Docker`)"
        elif sys.platform.startswith("linux"):
            start = "start the Docker daemon (`sudo systemctl start docker`)"
        else:
            start = "start the Docker daemon"
        remedy = f"{start} and wait until `docker info` answers"
        host = os.environ.get("DOCKER_HOST")
        if host:
            remedy += f" (this shell sets DOCKER_HOST={host}: unset it if that is not the daemon to use)"
        return remedy
    if engine == "podman":
        if sys.platform == "darwin":
            return "start the Podman machine (`podman machine start`) and wait until `podman info` answers"
        return (
            "start the Podman service and wait until `podman info` answers "
            "(`systemctl --user start podman.socket` starts the rootless API socket)"
        )
    return f"fix {engine}: `{engine} --version` must run"


def _interproscan_files_problems(install_dir: str | Path) -> list[str]:
    """The part of :func:`interproscan_install_problems` that needs no engine: the pipeline clone
    and its data directories (the images live in the engine and cannot be checked without it)."""
    install = Path(install_dir)
    if not (install / INTERPROSCAN_PIPELINE_DIR / "main.nf").is_file():
        return [f"{install / INTERPROSCAN_PIPELINE_DIR / 'main.nf'} missing"]
    problems: list[str] = []
    version = interproscan_pipeline_version(install)
    if version != INTERPROSCAN_VERSION:
        problems.append(f"pipeline release {version}, not {INTERPROSCAN_VERSION}")
    return problems + interproscan_data_problems(install)


def _interproscan_install_state(install_dir: str | Path) -> str:
    """One sentence on what is on disk when no engine answers (empty: no InterProScan clone yet)."""
    install = Path(install_dir)
    if not (install / INTERPROSCAN_PIPELINE_DIR / "main.nf").is_file():
        return ""
    problems = _interproscan_files_problems(install)
    if problems:
        return f"The InterProScan install in {install} is also incomplete: {' '.join(problems)} "
    recorded = (interproscan_install_record(install) or {}).get("container_engine")
    pulled = ""
    if recorded in INTERPROSCAN_CONTAINER_ENGINES:
        pulled = f"; 'funsuite setup' pulled its images with {recorded}"
    return (
        f"InterProScan {INTERPROSCAN_VERSION} is installed in {install} (its pipeline and data are "
        f"intact{pulled}): only a working container engine is missing, and the images cannot be "
        "checked until one answers. "
    )


def interproscan_no_engine_hint(
    install_dir: str | Path | None = None, problems: Mapping[str, str | None] | None = None
) -> str:
    """What remains on a host without a usable container engine: nothing is downloaded there.

    Every engine is named with its own reason (``problems``, else :func:`container_engine_problems`),
    so "not on PATH" is told from "installed but not answering"; when ``install_dir`` holds an
    InterProScan clone the message says whether it is intact, and the remedy of the engine
    ``funsuite setup`` recorded (else of each installed one that does not answer) closes it.
    """
    found = dict(problems) if problems is not None else container_engine_problems()
    reasons = "; ".join(f"{engine}: {problem or 'usable'}" for engine, problem in found.items())
    record = interproscan_install_record(install_dir) if install_dir else None
    recorded = (record or {}).get("container_engine")
    failing = [engine for engine, problem in found.items() if problem]
    candidates = [recorded] if recorded in failing else []
    candidates += [engine for engine in failing if engine != recorded and shutil.which(engine)]
    if candidates:
        remedy = "; or ".join(container_engine_remedy(engine) for engine in candidates)
    else:
        remedy = "install Docker (Docker Desktop on macOS), Podman, Apptainer or SingularityCE"
    state = _interproscan_install_state(install_dir) if install_dir else ""
    return (
        "InterProScan 6 runs its member tools in linux/amd64 containers and needs Docker, Podman, "
        f"Apptainer or SingularityCE; none is usable here ({reasons}). {state}Nothing was "
        f"downloaded. To fix it, {remedy}, then rerun 'funsuite setup'; or run SMIPS on an "
        "InterProScan TSV computed elsewhere (smips.interproscan_tsv / --interproscan-tsv)."
    )


def interproscan_image_present(engine: str, image: str, install_dir: str | Path) -> bool:
    """True when ``engine`` can start ``image`` without pulling it."""
    if engine in ("apptainer", "singularity"):
        return (Path(install_dir) / INTERPROSCAN_IMAGES_DIR / nextflow_image_file(image)).is_file()
    try:
        proc = subprocess.run(
            [engine, "image", "inspect", _engine_image_reference(engine, image)],
            capture_output=True,
            check=False,
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0


def interproscan_container_problems(
    install_dir: str | Path, applications: Sequence[str] = INTERPROSCAN_APPLICATIONS
) -> list[str]:
    """Why the member-tool containers of ``applications`` cannot start offline, or ``[]``.

    The engine is the one ``funsuite setup`` pulled the images with (its install record); an image
    missing from it would be pulled by Nextflow at run time.
    """
    record = interproscan_install_record(install_dir) or {}
    engine = record.get("container_engine")
    if engine not in INTERPROSCAN_CONTAINER_ENGINES:
        return [
            (
                f"No container engine recorded in {Path(install_dir) / INTERPROSCAN_INSTALL_RECORD}: "
                f"the install was not completed by 'funsuite setup'. {interproscan_setup_hint()}"
            )
        ]
    problem = container_engine_problem(engine)
    if problem:
        remedy = container_engine_remedy(engine)
        return [
            (
                f"InterProScan runs its member tools in {engine} containers ('funsuite setup' "
                f"pulled them with {engine}), but {problem}. "
                f"{remedy[:1].upper()}{remedy[1:]}, or rerun 'funsuite setup' with another engine "
                "available."
            )
        ]
    missing = [
        image
        for image in interproscan_images(applications)
        if not interproscan_image_present(engine, image, install_dir)
    ]
    if missing:
        where = (
            f"{Path(install_dir) / INTERPROSCAN_IMAGES_DIR}"
            if engine in ("apptainer", "singularity")
            else f"the local {engine} images"
        )
        return [
            (
                f"InterProScan images missing from {where}: {', '.join(missing)}. Nextflow would "
                f"pull them at run time. {interproscan_setup_hint()}"
            )
        ]
    return []


def find_nextflow() -> str | None:
    """``nextflow`` of the environment :data:`SMIPS_ENV_VAR` names (strict), else on PATH."""
    return _env_program(SMIPS_ENV_VAR, "nextflow")


def _nextflow_probe(nextflow: str) -> tuple[int, str]:
    """Exit status and output of ``nextflow -version`` run offline (-1 when it cannot start),
    in the environment of a run (:func:`perl_run_environment`: the SMIPS env's Java)."""
    try:
        proc = subprocess.run(
            [nextflow, "-version"],
            capture_output=True,
            text=True,
            check=False,
            timeout=300,
            env={**perl_run_environment(SMIPS_ENV_VAR), "NXF_OFFLINE": "true"},
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return -1, str(exc)
    return proc.returncode, proc.stdout + proc.stderr


def nextflow_version(nextflow: str | None = None) -> str | None:
    """Version of :func:`find_nextflow` as ``major.minor.patch``, or ``None``."""
    nextflow = nextflow or find_nextflow()
    if nextflow is None:
        return None
    returncode, output = _nextflow_probe(nextflow)
    match = re.search(r"version (\d+\.\d+\.\d+)", output)
    return match.group(1) if returncode == 0 and match else None


def nextflow_problem() -> str | None:
    """Why Nextflow cannot run the pipeline here, or ``None``.

    Runs ``nextflow -version`` offline: the launcher resolves and checks Java itself (17 to 26),
    so a missing or unsupported Java is reported in its own words. The pipeline requires
    Nextflow >= 25.10.4 (``nextflowVersion = "!>=25.10.4"``).
    """
    provider = (
        f"Nextflow and the Java 17 it runs on come from {SMIPS_ENV_FILE} (conda env "
        f"'{SMIPS_ENV_NAME}', reached through {SMIPS_ENV_VAR}) when that environment is created; "
        f"nothing is installed at run time.{unset_variable_note(SMIPS_ENV_VAR)}"
    )
    minimum = ".".join(map(str, NEXTFLOW_MIN_VERSION))
    nextflow = find_nextflow()
    if nextflow is None:
        return (
            f"Required binary 'nextflow' (>= {minimum}) not found on "
            f"{_perl_location(SMIPS_ENV_VAR)}: InterProScan 6 is a Nextflow pipeline. {provider}"
        )
    returncode, output = _nextflow_probe(nextflow)
    match = re.search(r"version (\d+)\.(\d+)\.(\d+)", output)
    if returncode != 0 or match is None:
        lines = [line.strip() for line in output.splitlines() if line.strip()]
        return (
            f"'{nextflow} -version' failed (exit status {returncode}): "
            f"{'; '.join(lines[-4:]) or 'no output'}. Nextflow needs Java 17 to 26. {provider}"
        )
    if tuple(int(part) for part in match.groups()) < NEXTFLOW_MIN_VERSION:
        return (
            f"'{nextflow}' is Nextflow {'.'.join(match.groups())}; InterProScan "
            f"{INTERPROSCAN_VERSION} requires >= {minimum}. {provider}"
        )
    return None


def check_interproscan(
    explicit: str | Path | None = None,
    applications: Sequence[str] = INTERPROSCAN_APPLICATIONS,
) -> dict[str, list[str]]:
    """InterProScan pre-flight of SMIPS, one problem list per item (all empty: ready).

    Items: ``interproscan_pipeline`` (the install of :func:`find_interproscan` holds the pinned
    release), ``interproscan_data`` and ``interproscan_containers`` (everything the pipeline would
    otherwise download for ``applications``: :func:`interproscan_data_problems`,
    :func:`interproscan_container_problems`) and ``nextflow`` (:func:`nextflow_problem`). The data
    and images of a missing install are not evaluated. Nothing is downloaded.
    """
    checks: dict[str, list[str]] = {
        "interproscan_pipeline": [],
        "interproscan_data": [],
        "interproscan_containers": [],
        "nextflow": [],
    }
    install = find_interproscan(explicit)
    expected = Path(explicit).expanduser() if explicit else interproscan_dir()
    if install is None:
        checks["interproscan_pipeline"].append(
            f"InterProScan {INTERPROSCAN_VERSION} not installed in {expected} (no "
            f"{INTERPROSCAN_PIPELINE_DIR}/main.nf), so its data and images cannot be checked "
            f"either. {interproscan_setup_hint()}"
        )
    else:
        version = interproscan_pipeline_version(install)
        if version != INTERPROSCAN_VERSION:
            found = f"release {version}" if version else "no readable manifest.version"
            checks["interproscan_pipeline"].append(
                f"The InterProScan pipeline in {Path(install) / INTERPROSCAN_PIPELINE_DIR} has "
                f"{found}; SMIPS requires {INTERPROSCAN_VERSION}, the release its application "
                f"names, data layout and images are pinned to. {interproscan_setup_hint()}"
            )
        checks["interproscan_data"] = interproscan_data_problems(install, applications)
        checks["interproscan_containers"] = interproscan_container_problems(install, applications)
    nextflow = nextflow_problem()
    if nextflow:
        checks["nextflow"].append(nextflow)
    return checks


def meme_bin_dir(explicit: str | Path | None = None) -> Path | None:
    """Directory holding the MEME Suite binaries, or ``None`` for a plain PATH lookup.

    An explicit value (``--meme-bin-dir`` / ``cassis.meme_bin_dir``) beats the
    ``FUNSUITE_MEME_DIR`` environment variable. Both name the ``bin/`` directory of the
    ``funsuite-meme`` environment (``workflow/envs/meme.yaml``, MEME 4.11.2), the one MEME Suite
    of every CASSIS run (T257): ``cassis.pl`` here, and antiSMASH's CASSIS, which is given the
    same ``bin/`` (``--executable-paths``).
    """
    raw = explicit or os.environ.get("FUNSUITE_MEME_DIR")
    if not raw:
        return None
    return Path(raw).expanduser().resolve()


def gate_meme_bin_dir(configured: Mapping[str, object]) -> Path | None:
    """The MEME directory the Snakemake ``onstart`` gate verifies for the active tools (T118).

    ``configured`` maps a config key (``cassis.meme_bin_dir``, ``icsbgc.meme_bin_dir``) of each
    active MEME-using tool to its value; the adapters pass that value to the job as
    ``--meme-bin-dir``, which the ``funsuite`` command exports as ``FUNSUITE_MEME_DIR`` before its
    own pre-flight (``cli._apply_meme_bin_dir``). The gate does the same, so it verifies the
    directory the job will use, resolved the same way (``~`` expanded, absolute). An empty or absent
    value names nothing (``None``: ``FUNSUITE_MEME_DIR`` and ``PATH`` stay as they are).

    The gate verifies one MEME directory (one ``FUNSUITE_MEME_DIR`` for the whole process), so two
    tools that name different ones cannot both be verified: that is refused, naming both keys.

    Raises:
        RuntimeError: when two keys name different directories.
    """
    resolved = {
        key: Path(str(value).strip()).expanduser().resolve()
        for key, value in configured.items()
        if value is not None and str(value).strip()
    }
    if len(set(resolved.values())) > 1:
        named = " and ".join(f"{key} ({directory})" for key, directory in resolved.items())
        raise RuntimeError(
            f"{named} name different MEME Suite directories, but the pre-flight verifies one directory "
            "for every tool that runs cassis.pl (FUNSUITE_MEME_DIR). Set them to the same bin/ (the "
            "funsuite-meme env of workflow/envs/meme.yaml) or leave one empty."
        )
    return next(iter(resolved.values()), None)


def find_meme_binaries(explicit_dir: str | Path | None = None) -> dict[str, str | None]:
    """Resolve ``meme`` and ``fimo`` from :func:`meme_bin_dir` first, then PATH."""
    extra = meme_bin_dir(explicit_dir)
    search = None
    if extra is not None:
        search = os.pathsep.join([str(extra), os.environ.get("PATH", "")])
    return {binary: shutil.which(binary, path=search) for binary in MEME_BINARIES}


def meme_suite_versions(binaries: Mapping[str, str | None]) -> dict[str, str | None]:
    """The version each found MEME Suite program prints (:data:`MEME_VERSION_FLAGS`).

    ``binaries`` is :func:`find_meme_binaries`'s answer. A program that was not found, does not
    start, exits with an error or prints nothing gets ``None``; otherwise its first output line,
    as printed (``4.11.2``). Each probe is bounded (``TimeLimit.probe``).
    """
    versions: dict[str, str | None] = {}
    for name, path in binaries.items():
        flag = MEME_VERSION_FLAGS.get(name)
        if not path or flag is None:
            versions[name] = None
            continue
        try:
            proc = run_process(
                [path, flag], limit=TimeLimit.probe(f"'{path} {flag}'"), capture_output=True, text=True
            )
        except (OSError, ToolTimeoutError):
            versions[name] = None
            continue
        lines = (proc.stdout or proc.stderr or "").strip().splitlines()
        versions[name] = lines[0].strip() if proc.returncode == 0 and lines else None
    return versions


def _version_tuple(text: str) -> tuple[int, ...] | None:
    """``"4.11.2"`` -> ``(4, 11, 2)``; ``None`` for anything that is not dotted integers."""
    if not re.fullmatch(r"\d+(\.\d+)*", text):
        return None
    return tuple(int(part) for part in text.split("."))


def meme_suite_version_problems(
    binaries: Mapping[str, str | None], versions: Mapping[str, str | None]
) -> list[str]:
    """Why the found MEME Suite is not the one CASSIS runs with (T257), or ``[]``.

    ``meme`` must print exactly :data:`MEME_SUPPORTED_VERSION` (antiSMASH 8.0.4's rule) and
    ``fimo`` a version in :data:`FIMO_VERSION_RANGE` (antiSMASH's floor, ``cassis.pl``'s
    ``fimo.txt``). A program that was not found is reported by the caller, not here.
    """
    remedy = (
        f" Every CASSIS run uses MEME Suite {MEME_SUPPORTED_VERSION} ({MEME_ENV_FILE}, conda env "
        f"'{MEME_ENV_NAME}'): 'funsuite setup --tools cassis' rebuilds that env from the spec and "
        f"stores {MEME_DIR_VAR}, its bin/ (an env created by hand, without the spec fingerprint "
        f"setup records, is reused as it is: remove it first with 'conda env remove -n "
        f"{MEME_ENV_NAME}'); a {MEME_DIR_VAR} you set yourself must name the bin/ of a MEME Suite "
        f"{MEME_SUPPORTED_VERSION}."
    )
    first, end = FIMO_VERSION_RANGE
    problems: list[str] = []
    for name in MEME_BINARIES:
        path = binaries.get(name)
        if not path:
            continue
        flag = MEME_VERSION_FLAGS[name]
        version = versions.get(name)
        if not version:
            problems.append(f"'{path} {flag}' printed no version: that MEME Suite does not run here.{remedy}")
        elif name == "meme" and version != MEME_SUPPORTED_VERSION:
            problems.append(
                f"'{path}' is MEME {version}, but CASSIS runs with MEME {MEME_SUPPORTED_VERSION} exactly "
                "(antiSMASH 8.0.4's CASSIS accepts no other: later MEME versions ignore -nmotifs)."
                + remedy
            )
        elif name == "fimo" and not (
            (parsed := _version_tuple(version)) is not None and first <= parsed < end
        ):
            problems.append(
                f"'{path}' is FIMO {version}, but CASSIS needs FIMO {'.'.join(map(str, first))} or later "
                f"(antiSMASH 8.0.4) and before {'.'.join(map(str, end))} (cassis.pl reads the fimo.txt "
                "that only FIMO < 5 writes)."
                + remedy
            )
    return problems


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

    retired = retired_cassis_dir_problem()
    if retired:
        missing.append(retired)

    if importlib.util.find_spec("Bio") is None:
        missing.append(
            "Missing Python package 'biopython' (installed when the environment is created "
            "from environment.yml or workflow/envs/cassis.yaml; nothing is installed at run time)"
        )

    if upstream_cassis_script() is None or upstream_cassis_meme_script() is None:
        missing.append(
            f"Upstream CASSIS clone missing or incomplete ({upstream_cassis_dir()}: cassis.pl "
            "and cassis_meme.pl). Run 'funsuite setup' or 'funsuite bootstrap-cassis' during "
            f"installation.{asset_root_hint('cassis_clone')}"
        )

    perl = perl_executable(CASSIS_ENV_VAR)
    if perl is None:
        missing.append(
            f"Required binary 'perl' not found on {_perl_location(CASSIS_ENV_VAR)}: it comes from "
            f"{CASSIS_ENV_FILE} (conda env '{CASSIS_ENV_NAME}'), which 'funsuite setup' creates "
            f"and stores as {CASSIS_ENV_VAR} in every funsuite environment; nothing is installed "
            "at run time."
        )
    else:
        modules = check_cassis_perl_modules(perl)
        if modules:
            missing.append(
                f"Perl modules required by cassis.pl are missing from {perl}: "
                f"{', '.join(modules)}. They are installed when workflow/envs/cassis.yaml is "
                "created (conda packages, plus workflow/envs/cassis.post-deploy.sh for the "
                "CPAN-only ones); nothing is installed at run time."
                + perl_env_hint(CASSIS_ENV_VAR, CASSIS_ENV_NAME)
            )

    extra = meme_bin_dir(meme_dir)
    where = f"PATH or {extra}" if extra is not None else "PATH"
    binaries = find_meme_binaries(meme_dir)
    for binary, found in binaries.items():
        if found is None:
            missing.append(
                f"Required binary '{binary}' (MEME Suite {MEME_SUPPORTED_VERSION}) not found on "
                f"{where}: create {MEME_ENV_FILE} (conda env '{MEME_ENV_NAME}') during "
                f"installation and point {MEME_DIR_VAR} or --meme-bin-dir at its bin/ "
                "directory."
                + unset_variable_note(MEME_DIR_VAR)
            )
    missing.extend(meme_suite_version_problems(binaries, meme_suite_versions(binaries)))

    return missing


def verify_smips_dependencies(
    interproscan: str | Path | None = None,
    interproscan_tsv: str | Path | None = None,
    applications: Sequence[str] | str | None = None,
) -> list[str]:
    """Pre-flight of the SMIPS wrapper: :func:`smips_perl_problems` and InterProScan
    (:func:`check_interproscan` for ``applications``: the pipeline release, its data, its images
    and Nextflow), or the TSV supplied in its place, which needs none of it."""
    missing = smips_perl_problems()
    if interproscan_tsv is not None:
        tsv = Path(interproscan_tsv).expanduser()
        if not tsv.is_file():
            missing.append(f"InterProScan TSV not found: {tsv}")
    else:
        apps = normalise_interproscan_applications(applications)
        for problems in check_interproscan(interproscan, apps).values():
            missing.extend(problems)
    return missing


def smips_perl_problems() -> list[str]:
    """What ``smips.pl`` itself needs, InterProScan aside: biopython (input preparation), the
    clone, and a perl that loads its modules and compiles it (empty when ready). A run on a
    supplied InterProScan TSV needs exactly this."""
    missing: list[str] = []
    retired = retired_cassis_dir_problem()
    if retired:
        missing.append(retired)
    if importlib.util.find_spec("Bio") is None:
        missing.append(
            "Missing Python package 'biopython' (installed when the environment is created "
            "from environment.yml or workflow/envs/smips.yaml; nothing is installed at run time)"
        )
    script = upstream_smips_script()
    if script is None:
        missing.append(
            f"Upstream SMIPS clone missing ({upstream_smips_dir()}). "
            "Run 'funsuite setup' or 'funsuite bootstrap-cassis' during installation."
            f"{asset_root_hint('smips_clone')}"
        )
    perl = perl_executable(SMIPS_ENV_VAR)
    if perl is None:
        missing.append(
            f"Required binary 'perl' not found on {_perl_location(SMIPS_ENV_VAR)}: it comes from "
            f"{SMIPS_ENV_FILE} (conda env '{SMIPS_ENV_NAME}', perl < {SMIPS_PERL_MAX_VERSION}), "
            f"which 'funsuite setup' creates and stores as {SMIPS_ENV_VAR} in every funsuite "
            "environment; nothing is installed at run time."
        )
    else:
        modules = check_cassis_perl_modules(perl, SMIPS_PERL_MODULES)
        if modules:
            missing.append(
                f"Perl modules required by smips.pl are missing: {', '.join(modules)}. They are "
                "installed when workflow/envs/smips.yaml is created (plus smips.post-deploy.sh "
                "for Text::Autoformat); nothing is installed at run time."
                + perl_env_hint(SMIPS_ENV_VAR, SMIPS_ENV_NAME)
            )
        elif script is not None:
            error = smips_pl_compile_error(perl, script)
            if error:
                missing.append(
                    f"smips.pl does not compile with {perl}: {error}. smips.pl uses "
                    f"'keys $hashref', which perl {SMIPS_PERL_MAX_VERSION}+ rejects; use the "
                    f"perl < {SMIPS_PERL_MAX_VERSION} of {SMIPS_ENV_FILE} (conda env "
                    f"'{SMIPS_ENV_NAME}', {SMIPS_ENV_VAR})."
                    + perl_env_hint(SMIPS_ENV_VAR, SMIPS_ENV_NAME)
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
            f"cassis.pl={upstream_cassis_script()}, perl={perl_executable(CASSIS_ENV_VAR)}, "
            f"meme={binaries['meme']}, fimo={binaries['fimo']}."
        )


def prepare_smips(
    reporter: PipelineReporter | None = None,
    interproscan: str | Path | None = None,
    interproscan_tsv: str | Path | None = None,
    applications: Sequence[str] | str | None = None,
) -> None:
    """Pre-flight verification enforcing the Zero-Download rule before ``smips.pl`` runs."""
    missing = verify_smips_dependencies(interproscan, interproscan_tsv, applications)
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
            f"perl={perl_executable(SMIPS_ENV_VAR)}, interproscan={source}."
        )


def _clone_at_commit(
    label: str, repo_url: str, commit: str, clone_dir: Path, reporter: PipelineReporter | None
) -> None:
    """Clone ``repo_url`` into ``clone_dir`` and check out ``commit`` (installation only).

    An existing clone at ``commit`` is left untouched; one at another commit is moved to it. Any
    git failure raises with git's own message instead of leaving a clone the pre-flight would
    only report as missing.
    """

    def git(*args: str, cwd: Path | None = None) -> str:
        try:
            proc = run_installation(
                ["git", *args], what=f"{label}: git {args[0]}", cwd=cwd, capture_output=True, text=True, check=False
            )
        except OSError as exc:
            raise RuntimeError(f"{label}: cannot run git ({exc}); git is needed at installation.") from exc
        if proc.returncode:
            raise RuntimeError(
                f"{label}: 'git {' '.join(args)}' failed: {proc.stderr.strip() or proc.stdout.strip()}. "
                f"Remove {clone_dir} if it is not a clone of {repo_url} and rerun 'funsuite setup'."
            )
        return proc.stdout.strip()

    if not clone_dir.is_dir():
        _announce(reporter, f"Cloning {label} from {repo_url} into {clone_dir}")
        git("clone", "--depth", "1", repo_url, str(clone_dir))
    if git("rev-parse", "HEAD", cwd=clone_dir) != commit:
        _announce(reporter, f"Checking out the pinned {label} commit {commit[:7]} in {clone_dir}")
        git("fetch", "--quiet", "--depth", "1", "origin", commit, cwd=clone_dir)
        git("checkout", "--quiet", "--detach", commit, cwd=clone_dir)


def bootstrap_cassis(
    reporter: PipelineReporter | None = None,
    clones: Sequence[str] = ("cassis", "smips"),
) -> dict[str, Path]:
    """Clone the upstream CASSIS and/or SMIPS repositories at their pinned commits.

    ``clones`` selects the keys of :data:`UPSTREAM_CLONES` (``funsuite setup`` clones each with
    its own tool; ``funsuite bootstrap-cassis`` clones both). Each goes to :func:`upstream_clone_dir`
    (``FUNSUITE_CASSIS_CLONE_DIR`` / ``FUNSUITE_SMIPS_CLONE_DIR``, else ``third_party/cassis`` /
    ``third_party/smips``) and the clone directories are returned, key to path. Guarantees that
    after completion the pre-flight runs completely offline; a failed clone raises. Nothing else
    is created: the empty "managed" directory ``~/.funsuite/cassis`` that earlier versions made
    here, and nothing read, is gone (T131; an existing one is left alone). Perl modules and the
    MEME Suite are not installed here: they come from ``workflow/envs/cassis.yaml`` (+
    ``cassis.post-deploy.sh``) and ``workflow/envs/meme.yaml``, which ``funsuite setup`` creates.
    """
    retired = retired_cassis_dir_problem()
    if retired:
        raise RuntimeError(f"CASSIS/SMIPS clones were not made: {retired}")

    if reporter:
        reporter.initialization(
            f"Bootstrapping {' & '.join(UPSTREAM_CLONES[key][0] for key in clones)} upstream sources"
        )

    cloned: dict[str, Path] = {}
    for key in clones:
        label, repo_url, commit, _ = UPSTREAM_CLONES[key]
        clone_dir = upstream_clone_dir(key)
        clone_dir.parent.mkdir(parents=True, exist_ok=True)
        _clone_at_commit(label, repo_url, commit, clone_dir, reporter)
        cloned[key] = clone_dir

    if reporter:
        reporter.initialization(
            f"CASSIS/SMIPS bootstrap complete: cassis.pl={upstream_cassis_script()}, "
            f"smips.pl={upstream_smips_script()}"
        )

    return cloned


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


def interproscan_install_problems(install_dir: str | Path) -> list[str]:
    """Why the install in ``install_dir`` would still download something for the SMIPS set
    (empty: complete). Nextflow is not part of the install: it comes with the rule env."""
    install = Path(install_dir)
    if not (install / INTERPROSCAN_PIPELINE_DIR / "main.nf").is_file():
        return [f"{install / INTERPROSCAN_PIPELINE_DIR / 'main.nf'} missing"]
    return _interproscan_files_problems(install) + interproscan_container_problems(install)


def _download_verified(url: str, target: Path, md5: str) -> None:
    """Fetch ``url`` through a ``.part`` file, refusing any md5 but the pinned one; the published
    ``<url>.md5`` must name it too (the check ``modules/download`` makes with ``md5sum -c``)."""
    manual = f"Download {url} (md5 {md5}) by hand into {target.parent} and rerun 'funsuite setup'."
    headers = {"User-Agent": "FunSuite-BGC-NP"}
    try:
        request = urllib.request.Request(f"{url}.md5", headers=headers)
        with urllib.request.urlopen(request, timeout=60) as response:
            published = response.read().decode("utf-8", errors="replace").split()
    except OSError as exc:
        raise RuntimeError(f"Failed to fetch {url}.md5: {exc}. {manual}") from exc
    if not published or published[0] != md5:
        raise RuntimeError(
            f"{url}.md5 publishes {published[:1]}, not the pinned md5 {md5}: the file changed "
            "upstream, so nothing was downloaded. Review the pins in src/funsuite_bgc_np/cassis.py."
        )
    part = target.with_name(target.name + ".part")
    try:
        request = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(request, timeout=60) as response, part.open("wb") as out:
            shutil.copyfileobj(response, out, length=8 * 1024 * 1024)
    except OSError as exc:
        part.unlink(missing_ok=True)
        raise RuntimeError(f"Failed to download {url}: {exc}. {manual}") from exc
    actual = _file_md5(part)
    if actual != md5:
        part.unlink()
        raise RuntimeError(
            f"{target.name} has md5 {actual}, expected {md5}; the download was deleted. {manual}"
        )
    os.replace(part, target)


def _install_interproscan_pipeline(install_dir: Path, reporter: PipelineReporter | None) -> None:
    """Clone the pipeline at its release tag and refuse any commit but the pinned one."""
    pipeline = install_dir / INTERPROSCAN_PIPELINE_DIR
    if not (pipeline / "main.nf").is_file():
        if pipeline.exists():
            raise RuntimeError(
                f"{pipeline} exists but holds no main.nf; remove it and rerun 'funsuite setup'."
            )
        _announce(
            reporter,
            f"Cloning InterProScan {INTERPROSCAN_VERSION} from {INTERPROSCAN_REPO_URL} into {pipeline}",
        )
        run_installation(
            [
                "git",
                "clone",
                "--depth",
                "1",
                "--branch",
                INTERPROSCAN_VERSION,
                INTERPROSCAN_REPO_URL,
                str(pipeline),
            ],
            what=f"The InterProScan {INTERPROSCAN_VERSION} clone",
            check=True,
            capture_output=True,
            text=True,
        )
    commit, reason = _git_commit_or_reason(pipeline)
    if commit != INTERPROSCAN_COMMIT:
        found = f"is at commit {commit}" if commit else f"has no readable commit ({reason})"
        raise RuntimeError(
            f"{pipeline} {found}, not {INTERPROSCAN_COMMIT} (tag "
            f"{INTERPROSCAN_VERSION}): the tag moved upstream or the clone was changed. Nothing "
            "else was installed; remove the clone or review the pin in src/funsuite_bgc_np/cassis.py."
        )


def _check_interpro_data_release() -> None:
    """Refuse a data release the pipeline does not list as compatible (``6.0/versions.json``,
    the check ``--skip-interpro-version-check`` skips at run time because it needs the network)."""
    url = f"{INTERPROSCAN_DATA_URL}/versions.json"
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "FunSuite-BGC-NP"})
        with urllib.request.urlopen(request, timeout=60) as response:
            listed = [str(v) for v in json.loads(response.read().decode("utf-8"))["interpro"]]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise RuntimeError(f"Failed to read {url}: {exc}. Rerun 'funsuite setup' later.") from exc
    if INTERPRO_DATA_VERSION not in listed:
        raise RuntimeError(
            f"{url} lists InterPro {', '.join(listed)}, not the pinned {INTERPRO_DATA_VERSION}: "
            f"InterProScan {INTERPROSCAN_VERSION} no longer supports it, so nothing was "
            "downloaded. Review the pins in src/funsuite_bgc_np/cassis.py."
        )


def _install_data_archive(
    data_dir: Path, archive: str, version: str, reporter: PipelineReporter | None
) -> None:
    """Download one pinned data archive and unpack it as ``DOWNLOAD`` does (``tar -C <datadir>``)."""
    pinned = INTERPROSCAN_DATA_ARCHIVES.get((archive, version))
    if pinned is None:
        raise RuntimeError(
            f"InterPro {INTERPRO_DATA_VERSION} lists {archive} {version}, which is not pinned in "
            "INTERPROSCAN_DATA_ARCHIVES (src/funsuite_bgc_np/cassis.py): the data release changed "
            "upstream, so it was not downloaded. Review the pins."
        )
    md5, size = pinned
    name = f"{archive}-{version}.tar.gz"
    url = f"{INTERPROSCAN_DATA_URL}/{archive}/{name}"
    tarball = data_dir / name
    if tarball.is_file() and _file_md5(tarball) == md5:
        _announce(reporter, f"Reusing the verified {tarball}")
    else:
        _announce(reporter, f"Downloading {name} ({size / 1e6:,.0f} MB) from {url}")
        _download_verified(url, tarball, md5)
    run_installation(
        ["tar", "-C", str(data_dir), "-zxf", str(tarball)], what=f"The extraction of {tarball.name}", check=True
    )
    tarball.unlink()


def _pull_interproscan_image(
    engine: str, image: str, install_dir: Path, reporter: PipelineReporter | None
) -> None:
    """Pull ``image`` where Nextflow will look for it without pulling at run time."""
    if interproscan_image_present(engine, image, install_dir):
        return
    if engine in ("apptainer", "singularity"):
        target = install_dir / INTERPROSCAN_IMAGES_DIR / nextflow_image_file(image)
        target.parent.mkdir(parents=True, exist_ok=True)
        cmd = [engine, "pull", str(target), f"docker://{image}"]
    else:
        cmd = [
            engine,
            "pull",
            "--platform",
            INTERPROSCAN_IMAGE_PLATFORM,
            _engine_image_reference(engine, image),
        ]
    _announce(reporter, f"Pulling {image} ({' '.join(cmd)})")
    run_installation(cmd, what=f"The {engine} pull of {image}", check=True)


def bootstrap_interproscan(reporter: PipelineReporter | None = None) -> Path | None:
    """Install InterProScan :data:`INTERPROSCAN_VERSION` for SMIPS during installation.

    InterProScan 6 fetches the pipeline, its data and its images itself on first use and has no
    offline or download-only option (both removed in 6.0.0-beta), so everything a SMIPS run would
    fetch is prepared here, into :func:`interproscan_dir`:

    - ``pipeline/``: ``git clone --depth 1 --branch 6.0.2.2`` of ebi-pf-team/interproscan6,
      refused unless at :data:`INTERPROSCAN_COMMIT`; runs use it as a local script, so Nextflow
      never contacts GitHub;
    - ``data/``: after checking that ``6.0/versions.json`` lists InterPro 110.0, the InterPro
      archive and one archive per SMIPS member database at the version its ``databases.json``
      names, each md5-checked against :data:`INTERPROSCAN_DATA_ARCHIVES` and the published
      ``.md5``, then unpacked with ``tar -C data -zxf`` as the pipeline's ``DOWNLOAD`` does
      (about 1.9 GB compressed). A directory already present is kept, as the pipeline keeps it;
    - the images of :func:`interproscan_images`, pulled with the first usable engine of
      :data:`INTERPROSCAN_CONTAINER_ENGINES` (Docker/Podman: ``pull --platform linux/amd64``;
      Apptainer/Singularity: ``pull containers/<nextflow name>.img docker://<image>``);
    - ``funsuite_install.json``: what was installed and the engine the runs must use.

    Without a usable container engine nothing is downloaded, the routes that remain are reported
    and ``None`` is returned. A complete install is left untouched. Other member databases are
    not installed: :func:`interproscan_data_problems` refuses them rather than let the pipeline
    download their data at run time.
    """
    target = interproscan_dir()
    recorded = (interproscan_install_record(target) or {}).get("container_engine")
    engine = (
        recorded
        if recorded in INTERPROSCAN_CONTAINER_ENGINES and container_engine_problem(recorded) is None
        else detect_container_engine()
    )
    if engine is None:
        _announce(reporter, interproscan_no_engine_hint(target))
        return None
    if not interproscan_install_problems(target):
        _announce(reporter, f"InterProScan {INTERPROSCAN_VERSION} already installed in {target}")
        return target

    target.mkdir(parents=True, exist_ok=True)
    _install_interproscan_pipeline(target, reporter)
    _check_interpro_data_release()
    data_dir = target / INTERPROSCAN_DATA_DIR
    data_dir.mkdir(exist_ok=True)
    databases_json = data_dir / "interpro" / INTERPRO_DATA_VERSION / "databases.json"
    archives = [f"interpro-{INTERPRO_DATA_VERSION}"]
    if not databases_json.is_file():
        _install_data_archive(data_dir, "interpro", INTERPRO_DATA_VERSION, reporter)
    raw = json.loads(databases_json.read_text(encoding="utf-8"))
    versions = {re.sub(r"[\s\-]+", "", str(k)).lower(): str(v) for k, v in raw.items()}
    for application in INTERPROSCAN_APPLICATIONS:
        key, directory = INTERPROSCAN_APPLICATION_DATA[application]
        if key not in versions:
            raise RuntimeError(f"{databases_json} has no entry for {application}.")
        archives.append(f"{directory}-{versions[key]}")
        if not (data_dir / directory / versions[key]).is_dir():
            _install_data_archive(data_dir, directory, versions[key], reporter)

    images = interproscan_images()
    for image in images:
        _pull_interproscan_image(engine, image, target, reporter)
    record = {
        "interproscan": INTERPROSCAN_VERSION,
        "commit": INTERPROSCAN_COMMIT,
        "interpro": INTERPRO_DATA_VERSION,
        "applications": list(INTERPROSCAN_APPLICATIONS),
        "data_archives": archives,
        "container_engine": engine,
        "images": images,
        "installed": datetime.now(UTC).isoformat(),
        "citation": INTERPROSCAN_CITATION,
    }
    (target / INTERPROSCAN_INSTALL_RECORD).write_text(json.dumps(record, indent=2), encoding="utf-8")

    problems = interproscan_install_problems(target)
    if problems:
        raise RuntimeError(
            f"InterProScan install in {target} incomplete after setup: " + " ".join(problems)
        )
    size = sum(f.stat().st_size for f in data_dir.rglob("*") if f.is_file())
    _announce(
        reporter,
        f"InterProScan {INTERPROSCAN_VERSION} installed in {target} (data {size / 1e9:.1f} GB on "
        f"disk; {len(images)} images in {engine})",
    )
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


def smips_anchors_path(sample_dir: str | Path, sample_name: str) -> Path:
    """``<sample dir>/smips/<sample>_smips_anchors.txt``: the anchors :func:`run_smips` lists
    for ``cassis.pl`` (``smips2cassis.pl`` anchor types), one gene ID per line."""
    return Path(sample_dir) / "smips" / f"{sample_name}{SMIPS_ANCHORS_FILE_SUFFIX}"


def resolve_anchors(
    anchors: Iterable[str] | str | None = None,
    anchors_file: str | Path | None = None,
    smips_anchors_file: str | Path | None = None,
) -> list[str]:
    """Merge explicit anchor IDs (comma-separated allowed), an anchors file and the anchors file
    of a SMIPS run (:func:`smips_anchors_path`), in that order, without duplicates."""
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
    if smips_anchors_file:
        collected.extend(read_anchors_file(smips_anchors_file))
    unique = list(dict.fromkeys(collected))
    if not unique and smips_anchors_file:
        raise ValueError(
            f"CASSIS takes its anchors from SMIPS, but smips.pl listed no anchor gene for "
            f"cassis.pl in {smips_anchors_file} (no PKS, NRPS, hybrid or DMATS anchor in this "
            "genome) and no other anchor was given: cassis.pl has nothing to delimit."
        )
    if not unique:
        raise ValueError(
            "CASSIS needs at least one anchor gene (--anchor / --anchors-file / "
            "--anchors-from-smips): cassis.pl predicts the cluster around one anchor gene per "
            "run and has no genome-wide mode. Anchor genes come from SMIPS (T35) or the icsbgc "
            "PF05141 scan (T36)."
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
    num_cpus: int | None = None,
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
    ``num_cpus`` is ``--num-cpus`` (``None``: every available CPU, T100).
    """
    cpus = resolve_cpus(num_cpus)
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
    return parameters is None or _same_parameters(manifest.get("parameters"), parameters)


#: Manifest parameters that record the CPU count a run used; they are not part of its identity.
_CPU_PARAMETER_KEYS = ("num_cpus", "cpus")


def _same_parameters(recorded: Any, wanted: dict[str, Any]) -> bool:
    """A recorded run is the run wanted when every parameter equals, except the CPU count: the
    results do not depend on it (T100), so a run made with other cores is reused, never redone
    (the count stays in the manifest as what that run used)."""
    if not isinstance(recorded, dict):
        return False

    def identity(parameters: dict[str, Any]) -> dict[str, Any]:
        return {key: value for key, value in parameters.items() if key not in _CPU_PARAMETER_KEYS}

    return identity(recorded) == identity(wanted)


#: A full object name: 40 hex digits (SHA-1 repositories) or 64 (SHA-256 ones).
_GIT_OBJECT_NAME = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
_GIT_TIMEOUT_SECONDS = 30
#: Longest git message kept in a manifest: the Xcode shim's one-line error is about 500 characters.
_GIT_MESSAGE_LIMIT = 600


def _git_commit(directory: Path) -> str | None:
    """The commit the clone in ``directory`` is at, or ``None`` (:func:`_git_commit_or_reason`)."""
    return _git_commit_or_reason(directory)[0]


def _git_commit_or_reason(directory: Path) -> tuple[str | None, str | None]:
    """``(commit, None)``, or ``(None, why the commit could not be read)`` (T139).

    ``git rev-parse HEAD`` answers first. It fails where ``git`` is the Xcode shim and the process
    is x86_64 (the osx-64 rule envs run under Rosetta 2 with a PATH that has no other ``git``), or
    where there is no ``git`` at all; the clone's own ``.git`` is then read without a subprocess
    (:func:`_commit_from_git_directory`). Only a directory that holds its own ``.git`` is a
    checkout: ``git`` alone would answer with the enclosing repository's HEAD (FunSuite's own,
    for a copy of an upstream tree under ``third_party/``).
    """
    if not (directory / ".git").exists():
        return None, f"{directory} is not a git checkout (it has no .git)"
    commit, git_reason = _commit_from_git(directory)
    if commit:
        return commit, None
    commit, file_reason = _commit_from_git_directory(directory)
    if commit:
        return commit, None
    return None, f"{git_reason}; reading .git directly: {file_reason}"


def _commit_from_git(directory: Path) -> tuple[str | None, str]:
    """``(commit, "")`` from ``git rev-parse HEAD``, else ``(None, git's failure)``."""
    try:
        proc = subprocess.run(
            ["git", "-C", str(directory), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
            timeout=_GIT_TIMEOUT_SECONDS,
        )
    except FileNotFoundError:
        return None, "git is not on the PATH"
    except subprocess.TimeoutExpired:
        return None, f"git rev-parse HEAD timed out after {_GIT_TIMEOUT_SECONDS} s"
    except (OSError, subprocess.SubprocessError) as exc:
        return None, f"git could not be run ({exc})"
    if proc.returncode != 0:
        lines = (proc.stderr or proc.stdout).strip().splitlines()
        message = (lines[0] if lines else "no message")[:_GIT_MESSAGE_LIMIT].rstrip(". ")
        return None, f"git rev-parse HEAD exited {proc.returncode}: {message}"
    commit = proc.stdout.strip()
    return (commit, "") if commit else (None, "git rev-parse HEAD printed nothing")


def _commit_from_git_directory(directory: Path) -> tuple[str | None, str]:
    """``(commit, "")`` read from the checkout's own metadata, else ``(None, why not)``.

    Not a reimplementation of git, only a read of what a checkout records: ``HEAD`` holds the
    commit (``funsuite setup`` detaches the clone at its pin) or ``ref: refs/heads/<branch>``,
    which is a loose file under ``refs/`` or a line of ``packed-refs``. ``.git`` may be a file
    ``gitdir: <path>`` (a linked worktree, a submodule); a worktree keeps its refs in the
    directory its ``commondir`` names. Left to git: the reftable ref format, and a tag object a
    ref points at when no peeled line says which commit it is.
    """
    dot_git = directory / ".git"
    try:
        git_dir = dot_git
        if dot_git.is_file():
            pointer = dot_git.read_text(encoding="utf-8", errors="replace").strip()
            if not pointer.startswith("gitdir:"):
                return None, f"{dot_git} is a file without a 'gitdir:' line"
            git_dir = dot_git.parent / pointer[len("gitdir:") :].strip()
        common_dir = git_dir
        if (git_dir / "commondir").is_file():
            common_dir = git_dir / (git_dir / "commondir").read_text(encoding="utf-8").strip()
        head = (git_dir / "HEAD").read_text(encoding="utf-8", errors="replace").strip()
        if _GIT_OBJECT_NAME.fullmatch(head):
            return head, ""
        if not head.startswith("ref:"):
            return None, f"{git_dir / 'HEAD'} holds neither a commit nor a ref"
        return _commit_from_git_ref(head[len("ref:") :].strip(), git_dir, common_dir)
    except OSError as exc:
        return None, f"cannot read {exc.filename or dot_git} ({exc.strerror or exc})"


def _commit_from_git_ref(
    ref: str, git_dir: Path, common_dir: Path, depth: int = 0
) -> tuple[str | None, str]:
    """Resolve ``ref`` through its loose file (the worktree's own directory first), then ``packed-refs``."""
    if depth > 5 or not ref.startswith("refs/") or ".." in ref.split("/"):
        return None, f"HEAD names {ref!r}, which is not a ref this reader follows"
    if (common_dir / "reftable").is_dir():
        return None, "the checkout keeps its refs in git's reftable format, which only git can read"
    is_tag = ref.startswith("refs/tags/")
    for base in dict.fromkeys((git_dir, common_dir)):
        loose = base / ref
        if not loose.is_file():
            continue
        value = loose.read_text(encoding="utf-8", errors="replace").strip()
        if value.startswith("ref:"):
            return _commit_from_git_ref(value[len("ref:") :].strip(), git_dir, common_dir, depth + 1)
        if not _GIT_OBJECT_NAME.fullmatch(value):
            return None, f"{loose} holds neither a commit nor a ref"
        if is_tag:
            return None, f"HEAD is attached to the tag {ref}, which may be a tag object that only git can peel"
        return value, ""
    packed = common_dir / "packed-refs"
    if packed.is_file():
        lines = packed.read_text(encoding="utf-8", errors="replace").splitlines()
        for index, line in enumerate(lines):
            value, _, name = line.partition(" ")
            if name.strip() != ref or not _GIT_OBJECT_NAME.fullmatch(value):
                continue
            # an annotated tag is followed by "^<commit>": the commit, not the tag object
            following = lines[index + 1] if index + 1 < len(lines) else ""
            peeled = following[1:].strip() if following.startswith("^") else ""
            return (peeled if _GIT_OBJECT_NAME.fullmatch(peeled) else value), ""
    return None, f"HEAD names {ref}, which is neither a loose ref nor in packed-refs (a branch with no commit yet?)"


def _commit_record(directory: Path, key: str) -> dict[str, str | None]:
    """``{key: commit, f"{key}_error": None}``, or the commit ``None`` with the reason beside it."""
    commit, reason = _git_commit_or_reason(directory)
    return {key: commit, f"{key}_error": None if commit else reason}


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
    """Record what ran: clone commit, perl and MEME / FIMO versions (informational only; the
    pre-flight has already refused a MEME Suite that is not :data:`MEME_SUPPORTED_VERSION`)."""
    meme_versions = meme_suite_versions(meme_binaries)
    return {
        "cassis_script": str(cassis_script),
        **_commit_record(cassis_script.parent, "cassis_commit"),
        "perl": _command_output([perl, "-e", "print $^V"]),
        "meme": meme_versions.get("meme"),
        "fimo": meme_versions.get("fimo"),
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
    anchors_from_smips: bool = False,
    gap_length: Any = CASSIS_DEFAULT_GAP_LENGTH,
    frequency: Any = CASSIS_DEFAULT_FREQUENCY,
    max_frequency: Any = None,
    meme_evalue: Any = CASSIS_DEFAULT_MEME_EVALUE,
    fimo_pvalue: Any = CASSIS_DEFAULT_FIMO_PVALUE,
    cpus: int | None = None,
    meme_dir: str | Path | None = None,
    sample_name: str | None = None,
    work_dir: str | Path | None = None,
    timeout_min: float | None = None,
    time_limit: TimeLimit | None = None,
    **kwargs: Any,
) -> Path:
    """Run the upstream ``cassis.pl`` once per anchor gene and return the output directory.

    ``timeout_min`` (``--timeout-min``; default ``TOOL_TIMEOUTS_MIN["cassis"]``) bounds all the
    anchors' runs together; past it the running cassis.pl and its MEME/FIMO children are killed
    and the run fails (T88). ``time_limit`` is a budget already running (icsbgc's), used instead.

    Output layout (``<output_dir>/<sample>/cassis/``): ``annotation.tsv`` and
    ``genome.fasta`` (the upstream inputs), ``PROMOTERS/`` (written by cassis.pl, shared by
    all anchors), one ``<anchor>/`` directory per anchor with ``cassis.log`` (stdout/stderr
    of the driver) and the upstream ``meme/``, ``fimo/`` and ``CLUSTER/`` trees, and
    ``<sample>_cassis_runs.json`` describing every invocation. ``max_frequency`` is the
    legacy fraction spelling of ``frequency`` and wins when given. ``work_dir`` names the
    output directory explicitly instead of the ``<output_dir>/<sample>/cassis`` layout (the
    icsbgc boundary calling of T36 writes ``results/<sample>/icsbgc/boundaries/``).
    ``anchors_from_smips`` adds the anchors a SMIPS run of the same sample listed
    (:func:`smips_anchors_path`, next to this tool's directory), so ``smips`` must have run
    first; a missing file is an error, never an empty anchor list.
    """
    prepare_cassis(reporter=None, meme_dir=meme_dir)
    if anchors_from_smips and work_dir is not None:
        raise ValueError("anchors_from_smips needs the <output_dir>/<sample>/cassis layout, not work_dir")

    parameters = {
        "gap_length": validate_gap_length(gap_length),
        "frequency": frequency_cutoff_percent(
            max_frequency if max_frequency is not None else frequency
        ),
        "meme_evalue": format_meme_evalue(meme_evalue),
        "fimo_pvalue": format_fimo_pvalue(fimo_pvalue),
        "num_cpus": resolve_cpus(cpus),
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

    smips_anchors: Path | None = None
    if anchors_from_smips:
        smips_anchors = smips_anchors_path(out_dir.parent, sample)
        if not smips_anchors.is_file():
            raise RuntimeError(
                f"CASSIS takes its anchors from SMIPS, but {smips_anchors} does not exist: run "
                "smips on this sample first (funsuite smips, or 'smips' before 'cassis' in "
                "--tools, which runs it first)."
            )
    anchor_ids = resolve_anchors(anchors, anchors_file, smips_anchors)

    own_tool_lifecycle = False
    if log_file is None and reporter is not None:
        log_file = reporter.start_tool(BGC_MINING, tool_idx, total_tools, display_name)
        own_tool_lifecycle = True

    def _progress(message: str) -> None:
        if reporter:
            reporter.progress(message, log_file=log_file)
        else:
            logger.info(message)

    if is_cassis_complete(out_dir, anchor_ids, parameters):
        _progress(f"Reused completed CASSIS output for {len(anchor_ids)} anchor(s): {out_dir}")
        if reporter and own_tool_lifecycle:
            reporter.complete_tool(BGC_MINING, tool_idx, total_tools, display_name, details=str(out_dir))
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

    perl = perl_executable(CASSIS_ENV_VAR)
    cassis_script = upstream_cassis_script()
    meme_binaries = find_meme_binaries(meme_dir)
    assert perl is not None and cassis_script is not None  # guaranteed by prepare_cassis
    env = perl_run_environment(CASSIS_ENV_VAR)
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
        # Where the anchors came from besides --anchor: the files read, in resolve_anchors order.
        "anchor_sources": {
            "anchors_file": str(Path(anchors_file).resolve()) if anchors_file else None,
            "smips_anchors_file": str(smips_anchors) if smips_anchors is not None else None,
        },
        "runs": [],
    }
    manifest_file = cassis_manifest_path(out_dir, sample)
    limit = time_limit or TimeLimit.start("cassis", timeout_min, tool=display_name)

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
            try:
                proc = run_process(
                    cmd,
                    cwd=out_dir,
                    env=env,
                    stdout=handle,
                    stderr=subprocess.STDOUT,
                    check=False,
                    limit=limit,
                )
            except ToolTimeoutError as exc:
                manifest["runs"].append(
                    {"anchor": anchor, "command": cmd, "returncode": None, "error": str(exc), "started": started}
                )
                manifest_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
                raise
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
        reporter.complete_tool(BGC_MINING, tool_idx, total_tools, display_name, details=str(out_dir))
    return out_dir


def interproscan_run_environment(
    install_dir: str | Path, engine: str, base: dict[str, str] | None = None
) -> dict[str, str]:
    """Environment of a run (``base``, default the current one): ``NXF_OFFLINE`` stops Nextflow
    from contacting remote repositories, and Apptainer/Singularity find the images ``funsuite
    setup`` pulled in their library dir."""
    env = {**(os.environ if base is None else base), "NXF_OFFLINE": "true"}
    if engine in ("apptainer", "singularity"):
        env[f"NXF_{engine.upper()}_LIBRARYDIR"] = str(Path(install_dir) / INTERPROSCAN_IMAGES_DIR)
    return env


def build_interproscan_command(
    install_dir: str | Path,
    proteins_fasta: str | Path,
    output_dir: str | Path,
    *,
    engine: str,
    cpus: int | None = None,
    applications: Sequence[str] | str = INTERPROSCAN_APPLICATIONS,
    work_dir: str | Path | None = None,
    log_file: str | Path | None = None,
    precalc_lookup: bool = False,
    nextflow: str = "nextflow",
) -> list[str]:
    """InterProScan 6 command line of ``smips.pl`` line 305 (options of the InterProScan 6 docs).

    The local clone runs as a script (no GitHub access); ``-profile <engine>`` starts each member
    tool in its container; ``--interpro`` pins the data release and
    ``--skip-interpro-version-check`` skips the compatibility download ``funsuite setup`` already
    made; ``--formats tsv`` with ``--outprefix <fasta name>`` writes ``<output_dir>/<fasta>.tsv``,
    the name ``smips.pl`` itself gives it; ``--max-workers`` bounds the parallel tasks (the
    docs' mapping of InterProScan 5 ``-cpu``); ``--no-matches-api`` keeps every analysis local
    unless ``precalc_lookup`` is set. There is no ``-iprlookup``: InterPro entries are always
    attached from the data directory.
    """
    apps = normalise_interproscan_applications(applications)
    cmd = [str(nextflow)]
    if log_file is not None:
        cmd += ["-log", str(log_file)]
    cmd += [
        "run",
        str(Path(install_dir) / INTERPROSCAN_PIPELINE_DIR / "main.nf"),
        "-profile",
        engine,
    ]
    if work_dir is not None:
        cmd += ["-work-dir", str(work_dir)]
    cmd += [
        "--input",
        str(proteins_fasta),
        "--datadir",
        str(Path(install_dir) / INTERPROSCAN_DATA_DIR),
        "--interpro",
        INTERPRO_DATA_VERSION,
        "--skip-interpro-version-check",
        "--applications",
        ",".join(apps),
        "--formats",
        INTERPROSCAN_FORMAT,
        "--outdir",
        str(output_dir),
        "--outprefix",
        Path(proteins_fasta).name,
        "--max-workers",
        str(resolve_cpus(cpus)),
    ]
    if not precalc_lookup:
        cmd.append("--no-matches-api")
    return cmd


def normalise_interproscan_applications(applications: Sequence[str] | str | None) -> list[str]:
    """Application names as a clean list (a comma-separated string is accepted), each known
    name in its :data:`INTERPROSCAN_APPLICATIONS` spelling; unknown names are kept as given for
    the pre-flight to refuse."""
    if applications is None:
        return list(INTERPROSCAN_APPLICATIONS)
    items = applications.split(",") if isinstance(applications, str) else list(applications)
    apps = [str(item).strip() for item in items if str(item).strip()]
    if not apps:
        raise ValueError("The InterProScan application list (--applications) must not be empty")
    return list(dict.fromkeys(canonical_interproscan_application(app) or app for app in apps))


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
    return parameters is None or _same_parameters(manifest.get("parameters"), parameters)


def _smips_tool_versions(
    perl: str, smips_script: Path, interproscan: str | None
) -> dict[str, Any]:
    """Record what ran: clone commit, perl, and the InterProScan install (pipeline release and
    commit, InterPro data release, member-database versions, engine, Nextflow)."""
    versions: dict[str, Any] = {
        "smips_script": str(smips_script),
        **_commit_record(smips_script.parent, "smips_commit"),
        "perl": _command_output([perl, "-e", "print $^V"]),
        "interproscan_install": interproscan,
        "interproscan": None,
    }
    if interproscan:
        record = interproscan_install_record(interproscan) or {}
        databases = Path(interproscan) / INTERPROSCAN_DATA_DIR / "interpro"
        try:
            members = json.loads(
                (databases / INTERPRO_DATA_VERSION / "databases.json").read_text(encoding="utf-8")
            )
        except (OSError, ValueError):
            members = None
        versions["interproscan"] = interproscan_pipeline_version(interproscan)
        versions.update(_commit_record(Path(interproscan) / INTERPROSCAN_PIPELINE_DIR, "interproscan_commit"))
        versions["interpro"] = INTERPRO_DATA_VERSION
        versions["member_databases"] = members
        versions["container_engine"] = record.get("container_engine")
        versions["nextflow"] = nextflow_version()
        versions["interproscan_citation"] = INTERPROSCAN_CITATION
    return versions


def _run_logged(
    cmd: Sequence[str],
    log_path: Path,
    cwd: Path,
    env: dict[str, str] | None = None,
    *,
    limit: TimeLimit,
) -> tuple[int, str, str]:
    """Run ``cmd`` appending stdout/stderr to ``log_path``; return (exit code, start, end).
    Past ``limit`` its process group is killed and ``ToolTimeoutError`` raised (T88)."""
    started = datetime.now(UTC).isoformat()
    with open(log_path, "a", encoding="utf-8") as handle:
        handle.write(f"$ {' '.join(str(c) for c in cmd)}\n")
        handle.flush()
        proc = run_process(
            [str(c) for c in cmd],
            cwd=cwd,
            stdout=handle,
            stderr=subprocess.STDOUT,
            check=False,
            env=env,
            limit=limit,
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
    cpus: int | None = None,
    sample_name: str | None = None,
    timeout_min: float | None = None,
    **kwargs: Any,
) -> Path:
    """Run InterProScan on the proteome and the upstream ``smips.pl`` on its TSV.

    ``timeout_min`` (``--timeout-min``; default ``TOOL_TIMEOUTS_MIN["smips"]``) bounds the
    InterProScan and smips.pl runs together; past it the running one is stopped with its process
    group (T88). Containers that Nextflow started belong to the container engine: Nextflow
    stops them when it is terminated.

    Output layout (``<output_dir>/<sample>/smips/``): ``proteins.fasta`` and ``annotation.tsv``
    (the inputs the wrapper wrote), ``proteins.fasta.tsv`` (InterProScan's TSV, or the copy of
    the supplied one restricted to this genome's proteins), ``interproscan.log`` (stdout/stderr
    of Nextflow) and ``interproscan_nextflow.log`` (InterProScan run only), ``smips.log``
    (stdout/stderr of ``smips.pl``), the two tables ``smips.pl`` writes next to the TSV,
    ``<sample>_smips_anchors.txt`` and ``<sample>_smips_runs.json``. Nextflow's task directories
    (``interproscan_work/``) are removed after a successful run and kept after a failed one. A
    non-zero exit of either program aborts with the log tail; a directory is reused only when
    its manifest records a successful run with identical parameters (including the InterProScan
    and InterPro releases) and the tables are present.
    """
    prepare_smips(
        reporter=None,
        interproscan=interproscan,
        interproscan_tsv=interproscan_tsv,
        applications=applications,
    )

    apps = normalise_interproscan_applications(applications)
    supplied = Path(interproscan_tsv).expanduser().resolve() if interproscan_tsv else None
    parameters: dict[str, Any] = {
        "applications": apps,
        "cpus": resolve_cpus(cpus),
        "precalc_lookup": bool(precalc_lookup),
        "interproscan": {
            "mode": "supplied" if supplied is not None else "run",
            "tsv": str(supplied) if supplied is not None else None,
            "release": None if supplied is not None else INTERPROSCAN_VERSION,
            "interpro": None if supplied is not None else INTERPRO_DATA_VERSION,
        },
    }

    genome_path = Path(input_path).expanduser().resolve()
    out_dir = resolve_tool_output_dir(genome_path, output_dir, "smips", sample_name=sample_name)
    sample = out_dir.parent.name
    display_name = f"SMIPS ({sample})"

    own_tool_lifecycle = False
    if log_file is None and reporter is not None:
        log_file = reporter.start_tool(BGC_MINING, tool_idx, total_tools, display_name)
        own_tool_lifecycle = True

    def _progress(message: str) -> None:
        if reporter:
            reporter.progress(message, log_file=log_file)
        else:
            logger.info(message)

    if is_smips_complete(out_dir, parameters):
        _progress(f"Reused completed SMIPS output: {out_dir}")
        if reporter and own_tool_lifecycle:
            reporter.complete_tool(BGC_MINING, tool_idx, total_tools, display_name, details=str(out_dir))
        return out_dir

    limit = TimeLimit.start("smips", timeout_min, tool=display_name)
    inputs = read_smips_proteins(genome_path, sample_name=sample)
    proteins_file = write_smips_proteins(inputs.proteins, out_dir / SMIPS_PROTEINS_FILE)
    annotation_file = write_cassis_annotation(inputs.genes, out_dir / ANNOTATION_FILE_NAME)
    _progress(
        f"Wrote {len(inputs.proteins)} proteins on {inputs.contigs} contig(s) -> "
        f"{proteins_file.name}, {annotation_file.name}"
    )
    for note in inputs.notes:
        _progress(f"Proteome note: {note}")

    perl = perl_executable(SMIPS_ENV_VAR)
    smips_script = upstream_smips_script()
    assert perl is not None and smips_script is not None  # guaranteed by prepare_smips
    interproscan_exe = find_interproscan(interproscan) if supplied is None else None
    # perl, Nextflow and its Java come from the SMIPS environment when FUNSUITE_SMIPS_ENV is set.
    run_env = perl_run_environment(SMIPS_ENV_VAR)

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
        engine = (interproscan_install_record(interproscan_exe) or {})["container_engine"]
        work_dir = out_dir / SMIPS_WORK_DIR
        nextflow = find_nextflow()
        assert nextflow is not None  # guaranteed by prepare_smips
        cmd = build_interproscan_command(
            interproscan_exe,
            proteins_file,
            out_dir,
            engine=engine,
            cpus=parameters["cpus"],
            applications=apps,
            work_dir=work_dir,
            log_file=out_dir / SMIPS_NEXTFLOW_LOG,
            precalc_lookup=parameters["precalc_lookup"],
            nextflow=nextflow,
        )
        ipr_log = out_dir / SMIPS_INTERPROSCAN_LOG
        _progress(
            f"InterProScan {INTERPROSCAN_VERSION} ({engine}) on {len(inputs.proteins)} proteins "
            f"({','.join(apps)}; log: {ipr_log})"
        )
        returncode, started, finished = _run_logged(
            cmd,
            ipr_log,
            out_dir,
            env=interproscan_run_environment(interproscan_exe, engine, run_env),
            limit=limit,
        )
        manifest["runs"].append(
            {
                "step": "interproscan",
                "mode": "run",
                "command": cmd,
                "returncode": returncode,
                "started": started,
                "finished": finished,
                "log": ipr_log.name,
                "nextflow_log": SMIPS_NEXTFLOW_LOG,
                "output": tsv_file.name if tsv_file.is_file() else None,
            }
        )
        manifest_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        if returncode != 0 or not tsv_file.is_file():
            raise RuntimeError(
                f"InterProScan failed (exit code {returncode}, TSV "
                f"{'written' if tsv_file.is_file() else 'missing'}).\n"
                f"Command: {' '.join(cmd)}\nLog: {ipr_log} (task directories kept in "
                f"{work_dir})\n{_log_tail(ipr_log)}"
            )
        # Containers may leave root-owned files behind (Docker on Linux): what cannot be
        # removed stays, and is reported.
        shutil.rmtree(work_dir, ignore_errors=True)
        shutil.rmtree(out_dir / ".nextflow", ignore_errors=True)
        if work_dir.exists():
            _progress(f"Could not remove every Nextflow task directory in {work_dir}")
    manifest_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    cmd = build_smips_command(smips_script, tsv_file, perl=perl)
    smips_log = out_dir / SMIPS_LOG
    _progress(f"smips.pl on {tsv_file.name} (log: {smips_log})")
    returncode, started, finished = _run_logged(cmd, smips_log, out_dir, env=run_env, limit=limit)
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
        reporter.complete_tool(BGC_MINING, tool_idx, total_tools, display_name, details=str(out_dir))
    return out_dir


# ==============================================================================
# SMIPS anchor-type decision (reference transliteration of smips.pl:544-712)
# ==============================================================================
#
# Upstream notice (GPL-3.0 sections 4 and 5), for classify_smips_anchor and the two domain sets
# SMIPS_PKS_DOMAINS and SMIPS_NRPS_DOMAINS, which only it uses: derived from smips.pl, lines
# 544-712 (github.com/lu-p-us/smips, commit cfbd7fc).
#   Copyright (C) 2015 Leibniz Institute for Natural Product Research and Infection Biology --
#   Hans-Knoell-Institute (HKI)
#   Licence: GNU General Public License, either version 3 or (at your option) any later version.
# Modified by the FunSuite-BGC-NP contributors in 2026: the Perl decision chain is transliterated
# to Python. This part stays under GPL-3.0-or-later; the rest of this module is
# AGPL-3.0-or-later, and the two are combined under section 13 of both licences (LICENSE, NOTICE).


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
    "anchors_from_smips": "anchors_from_smips",
    "cassis_anchors_from_smips": "anchors_from_smips",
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
    "timeout_min": "timeout_min",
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
    step = BGC_MINING
    step_name = "BGC Identification"
    description = (
        "Promoter-motif & island-gap BGC border prediction with the upstream cassis.pl "
        "(MEME/FIMO) around anchor genes (given, or listed by SMIPS); borders come only from "
        "cassis.pl, read by the consolidation parser (T33)"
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

    run_options = frozenset(_CASSIS_KWARG_MAP)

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
    "timeout_min": "timeout_min",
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
    step = BGC_MINING
    step_name = "BGC Identification"
    description = (
        "Secondary metabolite anchor genes (PKS, NRPS, DMATS and hybrids) from InterProScan "
        "domain annotations with the upstream smips.pl; anchor types come only from smips.pl "
        "(InterProScan 6 needs Nextflow and a container engine, or supply its TSV)"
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
            applications=options.get("applications"),
        )

    run_options = frozenset(_SMIPS_KWARG_MAP)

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
