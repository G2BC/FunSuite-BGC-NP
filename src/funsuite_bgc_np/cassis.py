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

**CASSIS once per anchor gene (T260, decision 35).** antiSMASH ``--cassis`` (profile ``full``, T258)
delimits every antiSMASH core gene: antiSMASH 8.0.4 seeds its CASSIS with every CDS whose gene function
is ``CORE`` (``get_anchor_gene_names``, ``antismash/detection/cassis/__init__.py``), the ``gene_kind``
``biosynthetic`` of its JSON report. Given the sample's antiSMASH output (``antismash_dir``, named by
``funsuite bgc-mining``, the Snakemake rules and the web job when antiSMASH is part of the run),
:func:`split_anchors_by_antismash`, the one filter of both ``cassis.pl`` callers (``funsuite cassis``
and ``funsuite icsbgc``), keeps such an anchor away from ``cassis.pl``: it is listed under
``skipped_anchors`` of ``<sample>_cassis_runs.json`` with reason ``delimited_by_antismash_cassis``,
whether or not antiSMASH's CASSIS predicted anything for it. A run without ``--cassis``, or no antiSMASH
output, skips nothing.

**An anchor both icsbgc and standalone CASSIS list (T321, decision 42).** When the sample's standalone CASSIS run
(``results/<sample>/cassis/``, opt-in, explicit anchors) already gave an anchor to ``cassis.pl`` on the same input
with the same cut-offs (icsbgc's Fungal_ICSBGCs cut-offs are ``cassis.pl``'s defaults), icsbgc does not run
``cassis.pl`` on it again: :func:`split_anchors_by_standalone_cassis`, applied after the antiSMASH filter, lists it
under ``skipped_anchors`` with reason ``delimited_by_standalone_cassis`` and icsbgc reads that run's
``<anchor>_all_predictions.csv`` (:func:`read_standalone_cassis_run`). icsbgc is given the run only when it is due
before icsbgc (``STEP_TOOL_ORDER`` runs ``cassis`` first in ``funsuite bgc-mining`` and a web job; the Snakemake rule
``icsbgc_mining`` waits for ``cassis_mining``), so a missing or unfinished run is an error, never a second run.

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

**SMIPS (T35): wrapped; in the pipeline it runs in BGC Annotate on the InterProScan run of the BGC proteins
(decision 41, T316).** SMIPS is no BGC Mining tool any more and adds no BGC to the consolidation: BGC Annotate's
``interproscan_ingest`` runs InterProScan on the proteins of the consolidated BGCs and then
:func:`run_smips_on_interproscan_run` on each chunk of that run (the rows of SMIPS's five members, ``smips.pl``,
no second InterProScan; decision 35: SMIPS runs once, on the one InterProScan run), and its anchor calls on the BGC
genes are ``miner_core_call`` evidence. ``funsuite smips`` stays a standalone command: with ``interproscan_run``
:func:`run_smips` copies the rows of its five members from the run ``funsuite interproscan`` made for the genome
(:func:`interproscan.run_interproscan`), after checking that run finished on this genome's proteome with those
members, and runs ``smips.pl`` on them. Without it, :func:`run_smips` writes the proteome of the genome to
``proteins.fasta`` (one protein per gene ID: the CDS ``/translation``, or the translation
derived from the sequence; the longest isoform; ``*`` stripped as ``smips.pl`` itself does,
lines 933-958) and the CDS outer spans to the five-column ``annotation.tsv``, runs InterProScan 6
(a Nextflow pipeline; Blum et al. 2026, Bioinform Adv 6(1):vbag141; :mod:`.interproscan`) on the
proteome::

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
and has no offline or download-only option, so ``interproscan.bootstrap_interproscan`` (``funsuite
setup --tools interproscan``, which ``smips`` requires; T80, T255) prepares everything a run would
otherwise fetch, in ``third_party/interproscan-6.0.3.0/`` (or ``FUNSUITE_INTERPROSCAN_DIR``): the
pipeline clone at tag 6.0.3.0, the InterPro 110.0 data of every free member database (SMIPS's five
among them), the member-tool images and the licensed members the user installed. Nextflow and the
Java 17 it runs on come from ``workflow/envs/smips.yaml``. The pre-flight
(``interproscan.check_interproscan`` for SMIPS's applications) checks exactly what the pipeline
would otherwise download: the pipeline release, each data directory ``FIND_DATABASES`` looks for,
every image present at its pinned digest, and Nextflow >= 25.10.4 (whose launcher checks for Java
17-26).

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
2026-09-24 on InterProScan 6.0.2.2: a full ``funsuite smips`` run on the 1248 proteins of Af293
chromosome 6 (InterProScan 551-623 s, no download task, no network lookup;
``tests/fixtures/smips/interproscan6``), re-measured on 6.0.3.0 by T255 (its Outcome). The
Apptainer, Singularity and Podman routes are **unverified** (none is installed here).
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
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqRecord import SeqRecord

from .base import BaseTool, extract_sample_name, registry, resolve_tool_output_dir
from .results_layout import sample_root_of
from .pipeline_steps import BGC_MINING
from .consolidation.genome_io import (
    create_records_from_fasta_gff,
    derive_cds_translation,
    feature_is_pseudo,
)
from .consolidation.parsers.antismash import AntismashCassisAnchors, read_antismash_cassis_anchors
from .consolidation.parsers.cassis import (
    SKIP_DELIMITED_BY_ANTISMASH,
    SKIP_DELIMITED_BY_STANDALONE_CASSIS,
    cassis_method_label,
    skipped_anchor_note,
)
from .consolidation.parsers.smips import (
    SMIPS_ANCHOR_DOMAINS_SUFFIX,
    SMIPS_ANCHOR_GENES_SUFFIX,
    read_smips_anchor_genes,
)
from .defaults import resolve_cpus
from .interproscan import (
    INTERPRO_DATA_VERSION,
    INTERPROSCAN_CITATION,
    INTERPROSCAN_DATA_DIR,
    INTERPROSCAN_PIPELINE_DIR,
    INTERPROSCAN_TOOL,
    INTERPROSCAN_VERSION,
    RUN_TSV,
    build_interproscan_command,
    check_interproscan,
    copy_run_rows,
    find_interproscan,
    find_nextflow,
    interproscan_install_record,
    interproscan_pipeline_version,
    interproscan_run_environment,
    interproscan_run_problems,
    load_interproscan_run,
    member,
    nextflow_version,
    normalise_applications,
    proteome_sha256,
)
from .reporting import PipelineReporter, TimeLimit, ToolTimeoutError, run_installation, run_process
from .tool_assets import asset_dir_variable, asset_root_hint, tool_asset_root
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

#: Member databases ``smips.pl`` runs InterProScan with (line 305: ``PrositePatterns,
#: SuperFamily,PfamA,SMART,TIGRFAM``), spelled as the InterProScan 6 analyses table names them
#: (NCBIFAM "including TIGRFAMs"). InterProScan 6 matches names case-insensitively, ignoring
#: hyphens, underscores and spaces, so the InterProScan 5 spellings resolve to the same entries.
#: InterProScan itself (release, data, images, the full member set) is :mod:`.interproscan`'s (T255).
SMIPS_APPLICATIONS: tuple[str, ...] = (
    "PROSITE-patterns",
    "SUPERFAMILY",
    "Pfam",
    "SMART",
    "NCBIFAM",
)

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
    "MEME_BINARIES",
    "MEME_SUPPORTED_VERSION",
    "MEME_VERSION_FLAGS",
    "RUNS_MANIFEST_SUFFIX",
    "SMIPS_ANCHORS_FILE_SUFFIX",
    "SMIPS_APPLICATIONS",
    "SMIPS_CLONE_DIR_VAR",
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
    "SMIPS_WORK_DIR",
    "UPSTREAM_CLONES",
    "CASSISTool",
    "CassisGene",
    "CassisInputs",
    "SmipsInputs",
    "SmipsProtein",
    "StandaloneCassisRun",
    "bootstrap_cassis",
    "build_cassis_command",
    "build_smips_command",
    "cassis_manifest_path",
    "check_cassis_assets",
    "check_cassis_perl_modules",
    "classify_smips_anchor",
    "find_meme_binaries",
    "format_fimo_pvalue",
    "format_meme_evalue",
    "frequency_cutoff_percent",
    "interproscan_tsv_ids",
    "is_cassis_complete",
    "is_smips_complete",
    "load_cassis_manifest",
    "load_smips_manifest",
    "meme_bin_dir",
    "meme_suite_version_problems",
    "meme_suite_versions",
    "normalise_interproscan_applications",
    "perl_executable",
    "prepare_cassis",
    "prepare_smips",
    "read_anchors_file",
    "read_cassis_inputs",
    "read_smips_proteins",
    "read_standalone_cassis_run",
    "resolve_anchors",
    "run_cassis",
    "run_smips",
    "run_smips_on_interproscan_run",
    "smips_manifest_path",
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
    interproscan_run: bool | str | Path | None = None,
) -> list[str]:
    """Pre-flight of the SMIPS wrapper: :func:`smips_perl_problems` and InterProScan
    (:func:`check_interproscan` for ``applications``: the pipeline release, its data, its images
    and Nextflow), or the TSV supplied in its place, which needs none of it. With
    ``interproscan_run`` SMIPS reads the genome-wide run of ``funsuite interproscan`` (T256; standalone since
    decision 41, T316), which may not exist yet when the pre-flight runs: only ``smips.pl`` and the member names are
    checked here, the run itself when SMIPS starts (:func:`interproscan.interproscan_run_problems`)."""
    missing = smips_perl_problems()
    if interproscan_tsv is not None and interproscan_run:
        missing.append(
            "SMIPS reads one InterProScan output: --interproscan-tsv (a TSV computed elsewhere) or "
            "--interproscan-run (the genome-wide run of funsuite interproscan), not both."
        )
    if interproscan_run:
        unknown = [app for app in normalise_interproscan_applications(applications) if member(app) is None]
        if unknown:
            missing.append(
                f"{', '.join(unknown)}: not an application of InterProScan {INTERPROSCAN_VERSION}; correct "
                "smips.applications / --applications."
            )
    elif interproscan_tsv is not None:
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
    interproscan_run: bool | str | Path | None = None,
) -> None:
    """Pre-flight verification enforcing the Zero-Download rule before ``smips.pl`` runs."""
    missing = verify_smips_dependencies(interproscan, interproscan_tsv, applications, interproscan_run)
    if missing:
        _raise_preflight("SMIPS", missing)
    if reporter:
        if interproscan_run:
            source = "the genome-wide InterProScan run of funsuite interproscan"
        elif interproscan_tsv is not None:
            source = f"TSV supplied ({interproscan_tsv})"
        else:
            source = find_interproscan(interproscan)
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


# ==============================================================================
# CASSIS once per anchor gene (T260, decision 35)
# ==============================================================================


def antismash_cassis_anchors(antismash_dir: str | Path | None) -> AntismashCassisAnchors | None:
    """antiSMASH's own CASSIS anchors of the sample's antiSMASH output, or ``None`` when no output is named.

    A named directory without a readable antiSMASH JSON report raises (:func:`read_antismash_cassis_anchors`): which
    anchors antiSMASH delimited cannot be guessed.
    """
    if antismash_dir is None or str(antismash_dir) == "":
        return None
    return read_antismash_cassis_anchors(Path(antismash_dir).expanduser().resolve())


def split_anchors_by_antismash(
    anchors: Sequence[str], seeded: AntismashCassisAnchors | None
) -> tuple[list[str], list[dict[str, Any]]]:
    """``(anchors for cassis.pl, skipped anchors)``: decision 35's rule, the one filter of both ``cassis.pl`` callers.

    antiSMASH ``--cassis`` delimits every antiSMASH core gene of the records it analyses, so an anchor that is one of
    them (matched by its locus tag, gene name or protein id) is not given to ``cassis.pl``: a second run would be the
    anchor's second CASSIS run. It is skipped with :data:`SKIP_DELIMITED_BY_ANTISMASH` whether or not antiSMASH's
    CASSIS predicted anything for it, and the entry records which core gene, record and antiSMASH version, and how many
    predictions antiSMASH made and kept. Without an antiSMASH output (``seeded`` ``None``), or from a run without
    ``--cassis`` (no record holds CASSIS results), every anchor goes to ``cassis.pl``: nothing delimited them yet.
    """
    if seeded is None or not seeded.cassis_ran:
        return list(anchors), []
    to_run: list[str] = []
    skipped: list[dict[str, Any]] = []
    for anchor in anchors:
        gene = seeded.core_gene(anchor)
        if gene is None:
            to_run.append(anchor)
            continue
        predictions = seeded.predictions.get(gene.name, [])
        skipped.append(
            {
                "anchor": anchor,
                "reason": SKIP_DELIMITED_BY_ANTISMASH,
                "antismash_core_gene": gene.name,
                "antismash_record": gene.record_id,
                "antismash_method": seeded.method,
                "antismash_predictions": len(predictions),
                "antismash_predictions_kept": sum(p.in_antismash_region for p in predictions),
            }
        )
    return to_run, skipped


def antismash_cassis_record(seeded: AntismashCassisAnchors | None, antismash_dir: str | Path | None) -> dict[str, Any] | None:
    """What a run manifest records about the antiSMASH output the anchor filter read (``None``: none was named)."""
    if seeded is None:
        return None
    return {
        "antismash_dir": str(Path(antismash_dir).expanduser().resolve()) if antismash_dir else None,
        "reports": list(seeded.reports),
        "version": seeded.version,
        "method": seeded.method,
        "cassis_ran": seeded.cassis_ran,
        "cassis_records": len(seeded.cassis_records),
        "core_genes": len(seeded.core_genes),
        "notes": list(seeded.notes),
    }


# ==============================================================================
# CASSIS once per anchor gene: icsbgc reuses the standalone run (T321, decision 42)
# ==============================================================================


@dataclass(frozen=True)
class StandaloneCassisRun:
    """A finished standalone CASSIS run of the sample (``funsuite cassis``, ``results/<sample>/cassis/``), as icsbgc
    reads it (T321, decision 42).

    ``runs`` holds the ``cassis.pl`` invocations of its manifest by anchor (every one exited 0: an unfinished run is
    refused by :func:`read_standalone_cassis_run`); ``input`` and ``parameters`` are what that run gave ``cassis.pl``;
    ``method`` is its ``upstream:cassis@<clone commit>``; ``manifest_sha256`` identifies the run read.
    """

    directory: Path
    manifest_file: Path
    manifest_sha256: str
    method: str
    sample: str | None
    input: str | None
    parameters: dict[str, Any]
    annotation_file: Path | None
    runs: dict[str, dict[str, Any]]

    def predictions_table(self, anchor: str) -> Path | None:
        """The ``<anchor>_all_predictions.csv`` this run's ``cassis.pl`` wrote for ``anchor``, ``None`` when it wrote
        none. A table the manifest records and that is gone raises: the run's result cannot be read."""
        relative = (self.runs.get(anchor) or {}).get("predictions_csv")
        if not relative:
            return None
        path = self.directory / str(relative)
        if not path.is_file():
            raise FileNotFoundError(
                f"the standalone CASSIS run in {self.directory} records the prediction table {relative} for anchor "
                f"{anchor}, but it is gone; run standalone CASSIS on this sample again"
            )
        return path

    def record(self, reused: Sequence[str], not_reused: str | None) -> dict[str, Any]:
        """What a run manifest records about the standalone run read: where, which run (sha256 of its manifest), its
        method and cut-offs, the anchors taken from it and, when none could be, why."""
        return {
            "directory": str(self.directory),
            "manifest": self.manifest_file.name,
            "manifest_sha256": self.manifest_sha256,
            "method": self.method,
            "parameters": dict(self.parameters),
            "reused_anchors": list(reused),
            "not_reused": not_reused,
        }


def _standalone_cassis_problem(directory: Path, what: str) -> str:
    return (
        f"standalone CASSIS output {directory} {what}: icsbgc was told that standalone CASSIS ran on this sample "
        "before it, to read the anchors it delimited instead of running cassis.pl on them a second time (CASSIS once "
        "per anchor gene, decision 42); run 'funsuite cassis' on this sample first, or do not name its output"
    )


def read_standalone_cassis_run(directory: str | Path) -> StandaloneCassisRun:
    """The standalone CASSIS run in ``directory`` (``<sample>/cassis``), which icsbgc reads (T321, decision 42).

    The directory is named only when that run is due before icsbgc (``funsuite bgc-mining`` and a web job after the
    run's CASSIS tool, the Snakemake rule's ``cassis`` input, ``funsuite icsbgc --standalone-cassis-dir``), so a missing
    directory or manifest, a manifest that is not ``cassis.pl``'s, or a run that did not finish raises: it is never
    answered by running ``cassis.pl`` again.
    """
    path = Path(directory).expanduser().resolve()
    if not path.is_dir():
        raise FileNotFoundError(_standalone_cassis_problem(path, "does not exist"))
    manifest_files = sorted(path.glob(f"*{RUNS_MANIFEST_SUFFIX}"))
    manifest = load_cassis_manifest(path)
    if not manifest_files or manifest is None:
        raise RuntimeError(
            _standalone_cassis_problem(path, f"holds no readable cassis.pl run manifest (<sample>{RUNS_MANIFEST_SUFFIX})")
        )
    if manifest.get("tool") != CASSIS_METHOD:
        raise RuntimeError(_standalone_cassis_problem(path, f"holds a manifest of {manifest.get('tool')!r}, not of cassis.pl"))
    if not is_cassis_complete(path):
        raise RuntimeError(
            _standalone_cassis_problem(path, "records an unfinished run (a cassis.pl run that failed, or none at all)")
        )
    manifest_file = manifest_files[0]
    annotation = manifest.get("annotation_file")
    runs = {
        str(run.get("anchor")): dict(run)
        for run in manifest.get("runs") or []
        if isinstance(run, dict) and run.get("anchor")
    }
    return StandaloneCassisRun(
        directory=path,
        manifest_file=manifest_file,
        manifest_sha256=hashlib.sha256(manifest_file.read_bytes()).hexdigest(),
        method=cassis_method_label(manifest),
        sample=manifest.get("sample"),
        input=manifest.get("input"),
        parameters=dict(manifest.get("parameters") or {}),
        annotation_file=path / str(annotation) if annotation else None,
        runs=runs,
    )


def split_anchors_by_standalone_cassis(
    anchors: Sequence[str],
    standalone: StandaloneCassisRun | None,
    *,
    parameters: dict[str, Any],
    input_path: str | Path,
) -> tuple[list[str], list[dict[str, Any]], str | None]:
    """``(anchors for cassis.pl, anchors taken from the standalone run, why none could be)``: decision 42's rule.

    An anchor icsbgc lists that the standalone CASSIS run of the same sample already gave to ``cassis.pl`` (its
    manifest records the invocation) is not given to ``cassis.pl`` again when that run read the same input with the
    same cut-offs (the CPU count aside, T100): the entry (reason :data:`SKIP_DELIMITED_BY_STANDALONE_CASSIS`) names
    that run and its prediction table, which icsbgc reads instead. A standalone run made on another input is not this
    sample's and raises. A run made with other cut-offs answered another question: no anchor is taken from it, and
    the third value says why (recorded and logged by :func:`run_cassis`). An anchor the standalone run did not list,
    or skipped itself, goes to ``cassis.pl``.
    """
    if standalone is None:
        return list(anchors), [], None
    wanted_input = str(Path(input_path).expanduser().resolve())
    if standalone.input != wanted_input:
        raise ValueError(
            f"the standalone CASSIS run in {standalone.directory} read {standalone.input}, not {wanted_input}: it is "
            "not this sample's run, so its predictions cannot stand for this one"
        )
    if not _same_parameters(standalone.parameters, parameters):
        recorded = {key: value for key, value in standalone.parameters.items() if key not in _CPU_PARAMETER_KEYS}
        wanted = {key: value for key, value in parameters.items() if key not in _CPU_PARAMETER_KEYS}
        return (
            list(anchors),
            [],
            f"its cut-offs {recorded} are not these {wanted}: cassis.pl answered another question there, so it runs "
            "here on every anchor",
        )
    to_run: list[str] = []
    reused: list[dict[str, Any]] = []
    for anchor in anchors:
        run = standalone.runs.get(anchor)
        if run is None:
            to_run.append(anchor)
            continue
        reused.append(
            {
                "anchor": anchor,
                "reason": SKIP_DELIMITED_BY_STANDALONE_CASSIS,
                "standalone_cassis_dir": str(standalone.directory),
                "standalone_manifest": standalone.manifest_file.name,
                "standalone_method": standalone.method,
                "standalone_predictions_csv": run.get("predictions_csv"),
                "standalone_log": run.get("log"),
            }
        )
    return to_run, reused, None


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
    skipped: Iterable[str] | None = None,
) -> bool:
    """True when a manifest records a successful ``cassis.pl`` run for every anchor.

    Directories written by the removed heuristic engine (``<sample>_cassis_summary.tsv``)
    have no manifest and are never reused. With ``anchors`` / ``parameters`` the run is
    complete only for those anchors and with identical upstream options. With ``skipped`` (T260)
    it is complete only when it skipped exactly those anchors, as antiSMASH-delimited, and ran
    ``cassis.pl`` on none of them: a run made before antiSMASH's CASSIS was consulted, or with
    another antiSMASH output, is run again. A run that skipped every anchor has no ``runs``.
    """
    manifest = load_cassis_manifest(out_dir)
    if not manifest or manifest.get("tool") != CASSIS_METHOD:
        return False
    runs = manifest.get("runs") or []
    recorded_skips = {
        entry.get("anchor") for entry in manifest.get("skipped_anchors") or [] if isinstance(entry, dict)
    }
    if (not runs and not recorded_skips) or any(run.get("returncode") != 0 for run in runs):
        return False
    done = {run.get("anchor") for run in runs}
    if anchors is not None and not set(anchors) <= done:
        return False
    if skipped is not None:
        wanted = set(skipped)
        if recorded_skips != wanted or done & wanted:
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
    antismash_dir: str | Path | None = None,
    antismash_anchors: AntismashCassisAnchors | None = None,
    standalone_cassis: StandaloneCassisRun | None = None,
    **kwargs: Any,
) -> Path:
    """Run the upstream ``cassis.pl`` once per anchor gene and return the output directory.

    CASSIS runs once per anchor gene (T260, decision 35): with ``antismash_dir`` (the sample's antiSMASH output; or
    ``antismash_anchors``, the same already read) an anchor that is an antiSMASH core gene of a run with
    ``--cassis`` is not given to ``cassis.pl`` (:func:`split_anchors_by_antismash`); the manifest records it under
    ``skipped_anchors`` with reason :data:`SKIP_DELIMITED_BY_ANTISMASH`, and ``antismash_cassis`` says which output
    was read. When every anchor is skipped ``cassis.pl`` does not run and the manifest has no ``runs``. Without an
    antiSMASH output every anchor runs, as before.

    ``standalone_cassis`` (T321, decision 42; only icsbgc passes it: :func:`read_standalone_cassis_run` of the sample's
    ``cassis/``) is the standalone CASSIS run of the same sample: an anchor it already gave to ``cassis.pl`` on the same
    input with the same cut-offs is not given to ``cassis.pl`` again (:func:`split_anchors_by_standalone_cassis`, after
    the antiSMASH filter); the manifest records it under ``skipped_anchors`` with reason
    :data:`SKIP_DELIMITED_BY_STANDALONE_CASSIS`, and ``standalone_cassis`` says which run was read and, when it gave
    nothing because its cut-offs differ, why. The caller reads that run's tables.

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
    ``anchors_from_smips`` (``funsuite cassis --anchors-from-smips``, standalone only since decision 41: SMIPS no
    longer runs in BGC Mining) adds the anchors a standalone ``funsuite smips`` run of the same sample listed
    (:func:`smips_anchors_path`, next to this tool's directory), so it must have run first; a missing file is an
    error, never an empty anchor list.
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
        sample = sample_root_of(out_dir).name
    display_name = f"CASSIS ({sample})"

    smips_anchors: Path | None = None
    if anchors_from_smips:
        smips_anchors = smips_anchors_path(sample_root_of(out_dir), sample)
        if not smips_anchors.is_file():
            raise RuntimeError(
                f"CASSIS takes its anchors from SMIPS, but {smips_anchors} does not exist: run "
                "'funsuite smips' on this sample first (SMIPS is no BGC Mining tool since decision 41)."
            )
    anchor_ids = resolve_anchors(anchors, anchors_file, smips_anchors)
    seeded = antismash_anchors if antismash_anchors is not None else antismash_cassis_anchors(antismash_dir)
    to_run, skipped = split_anchors_by_antismash(anchor_ids, seeded)
    standalone_record: dict[str, Any] | None = None
    not_reused: str | None = None
    if standalone_cassis is not None:
        if standalone_cassis.directory == out_dir:
            raise ValueError(f"{out_dir} is this CASSIS run's own directory: a run cannot stand for itself")
        to_run, reused, not_reused = split_anchors_by_standalone_cassis(
            to_run, standalone_cassis, parameters=parameters, input_path=genome_path
        )
        skipped = sorted(skipped + reused, key=lambda entry: anchor_ids.index(entry["anchor"]))
        standalone_record = standalone_cassis.record([entry["anchor"] for entry in reused], not_reused)

    own_tool_lifecycle = False
    if log_file is None and reporter is not None:
        log_file = reporter.start_tool(BGC_MINING, tool_idx, total_tools, display_name)
        own_tool_lifecycle = True

    def _progress(message: str) -> None:
        if reporter:
            reporter.progress(message, log_file=log_file)
        else:
            logger.info(message)

    if seeded is not None and not seeded.cassis_ran:
        _progress(
            f"antiSMASH output {', '.join(seeded.reports)} ran no CASSIS (a profile without --cassis): "
            f"cassis.pl delimits every anchor"
        )
    if not_reused is not None and standalone_cassis is not None:
        _progress(f"Not reading the standalone CASSIS run in {standalone_cassis.directory}: {not_reused}")
    for entry in skipped:
        _progress(f"cassis.pl skips {skipped_anchor_note(entry)}")

    if is_cassis_complete(out_dir, to_run, parameters, skipped=[entry["anchor"] for entry in skipped]):
        if _refresh_skips(out_dir, skipped, standalone_record, standalone_cassis is not None):
            _progress(f"Recorded the skipped anchors of this run in the reused manifest of {out_dir}")
        _progress(
            f"Reused completed CASSIS output for {len(to_run)} anchor(s)"
            + (f" ({_skip_summary(skipped)})" if skipped else "")
            + f": {out_dir}"
        )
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

    annotation_file: Path | None = None
    genome_file: Path | None = None
    if to_run:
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
        # None when cassis.pl ran for no anchor (every one was delimited by antiSMASH's CASSIS, T260).
        "annotation_file": annotation_file.name if annotation_file is not None else None,
        "genome_file": genome_file.name if genome_file is not None else None,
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
        # CASSIS once per anchor gene (T260, decision 35): the antiSMASH output read (None: none was named) and the
        # anchors cassis.pl was not run for, each with its reason; `runs` holds the others.
        "antismash_cassis": antismash_cassis_record(seeded, antismash_dir),
        # T321 (decision 42): the standalone CASSIS run icsbgc read (only icsbgc names one), with the anchors taken
        # from it, which `skipped_anchors` lists with reason delimited_by_standalone_cassis.
        "standalone_cassis": standalone_record,
        "skipped_anchors": skipped,
        "runs": [],
    }
    if standalone_cassis is None:
        del manifest["standalone_cassis"]
    manifest_file = cassis_manifest_path(out_dir, sample)
    limit = time_limit or TimeLimit.start("cassis", timeout_min, tool=display_name)
    if not to_run:
        manifest_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        _progress(
            f"cassis.pl ran for no anchor: all {len(skipped)} were delimited already ({_skip_summary(skipped)}; "
            f"recorded in {manifest_file.name})"
        )
        if reporter and own_tool_lifecycle:
            reporter.complete_tool(BGC_MINING, tool_idx, total_tools, display_name, details=str(out_dir))
        return out_dir

    for index, anchor in enumerate(to_run, start=1):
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
        _progress(f"cassis.pl anchor {index}/{len(to_run)}: {anchor} (log: {anchor_log})")
        started = datetime.now(timezone.utc).isoformat()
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
            "finished": datetime.now(timezone.utc).isoformat(),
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

    _progress(
        f"CASSIS runs recorded in {manifest_file.name} ({len(to_run)} anchor(s)"
        + (f"; {len(skipped)} skipped: {_skip_summary(skipped)}" if skipped else "")
        + ")"
    )
    if reporter and own_tool_lifecycle:
        reporter.complete_tool(BGC_MINING, tool_idx, total_tools, display_name, details=str(out_dir))
    return out_dir


def _skip_summary(skipped: Sequence[dict[str, Any]]) -> str:
    """How many anchors were delimited already, and by what: ``2 delimited by antiSMASH's CASSIS, 1 by the standalone
    CASSIS run``."""
    by_antismash = sum(entry.get("reason") == SKIP_DELIMITED_BY_ANTISMASH for entry in skipped)
    by_standalone = sum(entry.get("reason") == SKIP_DELIMITED_BY_STANDALONE_CASSIS for entry in skipped)
    parts = []
    if by_antismash:
        parts.append(f"{by_antismash} delimited by antiSMASH's CASSIS")
    if by_standalone:
        parts.append(f"{by_standalone} {'by' if parts else 'delimited by'} the standalone CASSIS run")
    other = len(skipped) - by_antismash - by_standalone
    if other:
        parts.append(f"{other} skipped for another recorded reason")
    return ", ".join(parts)


def _refresh_skips(
    out_dir: Path, skipped: list[dict[str, Any]], standalone_record: dict[str, Any] | None, standalone_named: bool
) -> bool:
    """Write this run's ``skipped_anchors`` (and ``standalone_cassis``, T321) into the manifest of a reused output when
    they changed: :func:`is_cassis_complete` compares the anchors skipped, not what each entry records (another
    standalone CASSIS run of the same anchors and cut-offs, for one). ``True`` when the manifest was rewritten."""
    files = sorted(Path(out_dir).glob(f"*{RUNS_MANIFEST_SUFFIX}"))
    manifest = load_cassis_manifest(out_dir)
    if not files or manifest is None:
        return False
    if not standalone_named and "standalone_cassis" not in manifest:
        return False  # neither run read a standalone one: the manifest stays as written (T260's reuse)
    changed = False
    if manifest.get("skipped_anchors") != skipped:
        manifest["skipped_anchors"] = skipped
        changed = True
    if manifest.get("standalone_cassis") != standalone_record or ("standalone_cassis" in manifest) != standalone_named:
        if standalone_named:
            manifest["standalone_cassis"] = standalone_record
        else:
            manifest.pop("standalone_cassis", None)
        changed = True
    if changed:
        files[0].write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return changed


def normalise_interproscan_applications(applications: Sequence[str] | str | None) -> list[str]:
    """SMIPS's InterProScan application names as a clean list (:func:`interproscan.normalise_applications`;
    ``None`` is :data:`SMIPS_APPLICATIONS`)."""
    return normalise_applications(applications, default=SMIPS_APPLICATIONS)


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
    started = datetime.now(timezone.utc).isoformat()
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
    return proc.returncode, started, datetime.now(timezone.utc).isoformat()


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
    interproscan_run: bool | str | Path | None = None,
    applications: Sequence[str] | str | None = None,
    precalc_lookup: bool = False,
    cpus: int | None = None,
    sample_name: str | None = None,
    timeout_min: float | None = None,
    **kwargs: Any,
) -> Path:
    """Run the upstream ``smips.pl`` on InterProScan's TSV of a genome (standalone ``funsuite smips``; since decision 41,
    T316, the pipeline runs SMIPS in BGC Annotate, :func:`run_smips_on_interproscan_run`): the genome-wide run of
    ``funsuite interproscan``, a TSV computed elsewhere, or InterProScan run here on the proteome.

    ``interproscan_run`` (T256) reads the genome-wide run of
    ``funsuite interproscan``: ``True`` is this sample's (``<output_dir>/<sample>/interproscan/``), a path
    names another run directory. The run must have finished, have asked for every member of
    ``applications`` (default the five of ``smips.pl`` line 305) and have been made on this genome's
    proteome (the same proteins, identifiers and order: its recorded sha256); SMIPS then copies the rows
    of those members for this genome's proteins, so ``smips.pl`` reads what InterProScan run with its own
    members alone would have written, and starts no InterProScan. Without it and without
    ``interproscan_tsv`` InterProScan runs here with ``applications`` (standalone ``funsuite smips``).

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
        interproscan_run=interproscan_run,
    )

    apps = normalise_interproscan_applications(applications)
    supplied = Path(interproscan_tsv).expanduser().resolve() if interproscan_tsv else None
    genome_path = Path(input_path).expanduser().resolve()
    out_dir = resolve_tool_output_dir(genome_path, output_dir, "smips", sample_name=sample_name)
    sample = sample_root_of(out_dir).name
    run_dir: Path | None = None
    run_manifest: dict[str, Any] = {}
    if interproscan_run:
        run_dir = (
            sample_root_of(out_dir) / INTERPROSCAN_TOOL
            if interproscan_run is True
            else Path(interproscan_run).expanduser().resolve()
        )
        run_manifest = load_interproscan_run(run_dir) or {}
    if run_dir is not None:
        source = {
            "mode": "genome_wide_run",
            "run": str(run_dir),
            "tsv_sha256": (run_manifest.get("results") or {}).get("tsv_sha256"),
            "release": (run_manifest.get("tool_version") or {}).get("interproscan"),
            "interpro": (run_manifest.get("tool_version") or {}).get("interpro"),
        }
    elif supplied is not None:
        source = {"mode": "supplied", "tsv": str(supplied), "release": None, "interpro": None}
    else:
        source = {"mode": "run", "tsv": None, "release": INTERPROSCAN_VERSION, "interpro": INTERPRO_DATA_VERSION}
    parameters: dict[str, Any] = {
        "applications": apps,
        "cpus": resolve_cpus(cpus),
        "precalc_lookup": bool(precalc_lookup) if run_dir is None else None,
        "interproscan": source,
    }
    display_name = f"SMIPS ({sample})"

    own_tool_lifecycle = False
    if log_file is None and reporter is not None:
        # A standalone command since decision 41 (SMIPS reads BGC Annotate's InterProScan run in the pipeline).
        log_file = reporter.start_tool(None, tool_idx, total_tools, display_name)
        own_tool_lifecycle = True

    def _progress(message: str) -> None:
        if reporter:
            reporter.progress(message, log_file=log_file)
        else:
            logger.info(message)

    if is_smips_complete(out_dir, parameters):
        _progress(f"Reused completed SMIPS output: {out_dir}")
        if reporter and own_tool_lifecycle:
            reporter.complete_tool(None, tool_idx, total_tools, display_name, details=str(out_dir))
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

    if run_dir is not None:
        problems = interproscan_run_problems(
            run_dir, applications=apps, proteome_digest=proteome_sha256(inputs.proteins)
        )
        if problems:
            raise RuntimeError(
                "SMIPS cannot read the genome-wide InterProScan run:\n  - " + "\n  - ".join(problems)
            )

    perl = perl_executable(SMIPS_ENV_VAR)
    smips_script = upstream_smips_script()
    assert perl is not None and smips_script is not None  # guaranteed by prepare_smips
    interproscan_exe = find_interproscan(interproscan) if supplied is None and run_dir is None else None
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
        "tool_version": {
            **_smips_tool_versions(perl, smips_script, interproscan_exe),
            **({"interproscan_run": run_manifest.get("tool_version")} if run_dir is not None else {}),
        },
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

    if run_dir is not None:
        # The genome-wide run asked for more members than smips.pl's own call (line 305); smips.pl reads
        # every row it is given (columns 1, 7, 8, 12, 13), so only the rows of its members are copied.
        counts = copy_run_rows(run_dir / RUN_TSV, tsv_file, inputs.gene_ids, apps)
        manifest["runs"].append(
            {
                "step": "interproscan",
                "mode": "genome_wide_run",
                "source": str(run_dir / RUN_TSV),
                "run_manifest": str(run_dir),
                "returncode": 0,
                **counts,
                "applications": apps,
                "output": tsv_file.name,
            }
        )
        _progress(
            f"Using the genome-wide InterProScan run ({run_dir}): {counts['rows']} rows of "
            f"{', '.join(apps)} for {counts['proteins']} proteins ({counts['rows_other_members']} rows of the "
            "other members left out)"
        )
    elif supplied is not None:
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
        reporter.complete_tool(None, tool_idx, total_tools, display_name, details=str(out_dir))
    return out_dir


def run_smips_on_interproscan_run(
    run_dir: str | Path,
    out_dir: str | Path,
    *,
    sample: str,
    limit: TimeLimit,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """``smips.pl`` on an InterProScan run FunSuite made (:func:`interproscan.run_interproscan_on_proteins`): BGC
    Annotate's run on the proteins of the consolidated BGCs (decision 41, T316; ``bgc_annotate.interproscan_ingest``
    runs it on each chunk of its run), where SMIPS reads the run's rows and starts no InterProScan.

    The run must have finished and asked for SMIPS's five members (:data:`SMIPS_APPLICATIONS`); the rows of those
    members for every protein of the run (its ``proteins.fasta``) are copied to ``<out_dir>/proteins.fasta.tsv``
    (:func:`interproscan.copy_run_rows`), so ``smips.pl`` reads what InterProScan run with its own members alone would
    have written, and ``smips.pl`` writes its two tables beside it; ``smips.log`` holds its output and
    ``<sample>_smips_runs.json`` the record (the clone's commit, perl, the run read, the command, its exit status and
    the anchors). ``smips.pl`` classifies each gene from that gene's rows alone (``%all_backbones`` keyed by the gene
    ID, lines 349-536), so a run split in chunks gives each gene the anchor type one run over every protein gives.
    ``limit`` bounds ``smips.pl``. Returns the record; a failure raises ``RuntimeError`` with the log's tail.
    """
    missing = smips_perl_problems()
    if missing:
        _raise_preflight("SMIPS", missing)
    run_dir = Path(run_dir)
    out_dir = Path(out_dir)
    problems = interproscan_run_problems(run_dir, applications=SMIPS_APPLICATIONS)
    if problems:
        raise RuntimeError("SMIPS cannot read the InterProScan run:\n  - " + "\n  - ".join(problems))
    run_manifest = load_interproscan_run(run_dir) or {}
    out_dir.mkdir(parents=True, exist_ok=True)
    perl = perl_executable(SMIPS_ENV_VAR)
    smips_script = upstream_smips_script()
    assert perl is not None and smips_script is not None  # guaranteed by smips_perl_problems
    proteins = run_dir / str((run_manifest.get("proteome") or {}).get("file") or SMIPS_PROTEINS_FILE)
    gene_ids = {record.id for record in SeqIO.parse(str(proteins), "fasta")}
    tsv_file = out_dir / SMIPS_INTERPROSCAN_TSV
    tables = [
        f"{SMIPS_INTERPROSCAN_TSV}{SMIPS_ANCHOR_DOMAINS_SUFFIX}",
        f"{SMIPS_INTERPROSCAN_TSV}{SMIPS_ANCHOR_GENES_SUFFIX}",
    ]
    for stale in (tsv_file, *(out_dir / table for table in tables)):
        stale.unlink(missing_ok=True)
    counts = copy_run_rows(run_dir / RUN_TSV, tsv_file, gene_ids, SMIPS_APPLICATIONS)
    manifest: dict[str, Any] = {
        "tool": SMIPS_METHOD,
        "method": SMIPS_METHOD,
        "citation": CASSIS_CITATION,
        "tool_version": {
            **_smips_tool_versions(perl, smips_script, None),
            "interproscan_run": run_manifest.get("tool_version"),
        },
        "sample": sample,
        "input": str(run_dir),
        "interproscan_tsv": tsv_file.name,
        "parameters": {
            "applications": list(SMIPS_APPLICATIONS),
            "interproscan": {
                "mode": "run",
                "run": str(run_dir),
                "tsv_sha256": (run_manifest.get("results") or {}).get("tsv_sha256"),
                "release": (run_manifest.get("tool_version") or {}).get("interproscan"),
                "interpro": (run_manifest.get("tool_version") or {}).get("interpro"),
            },
        },
        "runs": [
            {
                "step": "interproscan",
                "mode": "run",
                "source": str(run_dir / RUN_TSV),
                "returncode": 0,
                **counts,
                "applications": list(SMIPS_APPLICATIONS),
                "output": tsv_file.name,
            }
        ],
        "results": None,
    }
    manifest_file = smips_manifest_path(out_dir, sample)
    manifest_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    cmd = build_smips_command(smips_script, tsv_file, perl=perl)
    smips_log = out_dir / SMIPS_LOG
    if progress is not None:
        progress(
            f"smips.pl on {counts['rows']} rows of {', '.join(SMIPS_APPLICATIONS)} for {counts['proteins']} of "
            f"{len(gene_ids)} proteins ({counts['rows_other_members']} rows of the other members left out)"
        )
    returncode, started, finished = _run_logged(
        cmd, smips_log, out_dir, env=perl_run_environment(SMIPS_ENV_VAR), limit=limit
    )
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
    types = Counter(anchor.anchor_type for anchor in anchors)
    manifest["results"] = {
        "anchor_genes": len(anchors),
        "anchor_types": dict(sorted(types.items())),
        "cassis_anchors": sum(1 for anchor in anchors if anchor.cassis_candidate),
        "tables": tables,
    }
    manifest_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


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
    # The sample's antiSMASH output (T260): `discover_bgcs` names it when antiSMASH is in the run.
    "antismash_dir": "antismash_dir",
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
        "(MEME/FIMO) around the anchor genes given; borders come only from cassis.pl, read by the "
        "consolidation parser (T33)"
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


# Register tools automatically with ToolRegistry
registry.register(CASSISTool())
