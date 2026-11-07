"""PF05141 anchor-gene scan for isocyanide synthase (ICS) BGCs, delimited by the real CASSIS.

Based on Fungal_ICSBGCs (Nickles, Oestereicher, Keller & Drott, Nucleic Acids Research, 2023,
51(14):7220-7235, DOI: 10.1093/nar/gkad573; https://github.com/gnick18/Fungal_ICSBGCs).
Isocyanide synthases are a chemically distinct natural product family whose core enzyme carries
the PF05141 domain (DIT1_PvcA / isocyanide synthase). antiSMASH 8 detects only some of them as core
genes (its ``isocyanide`` rule needs an ICS–TauD fusion, ``isocyanide-nrp`` an ICS beside NRPS
domains), so the scan below finds every PF05141 anchor.

What this module does
---------------------
* Scans every CDS translation against ``PF05141.hmm`` with pyhmmer (upstream step 1). Each hit
  is an ICS anchor gene; its provenance is ``method = upstream:pyhmmer-PF05141@<pyhmmer version>``
  (:func:`anchor_method_label`).
* Delimits the cluster around every anchor with the upstream ``cassis.pl`` (upstream step 2,
  T36). :func:`delimit_anchors_with_cassis` calls the T32 wrapper
  (:func:`funsuite_bgc_np.cassis.run_cassis`) once for all anchors, with the exact cut-offs of
  upstream's ``GetAnchor_RunCassis.sh`` (``ReproducipleScripts.md``, "Condensed summary of
  parameters used with CASSIS")::

      cassis --dir <dir> --annotation <gff> --genome <fna> --meme 1.0e+005 --anchor <anchor>
          --cluster <anchor> --fimo 0.00006 --frequency 14 --gap-length 2 --prediction
          --num-cpus 1 --verbose

  The driver works in ``results/<sample>/icsbgc/boundaries/`` (its two inputs, ``PROMOTERS/``,
  one ``<anchor>/`` tree per anchor and ``<sample>_cassis_runs.json``). The borders are read
  the way upstream's ``CassisToClusters.py`` reads them (upstream step 3): the **first row** of
  ``<anchor>/CLUSTER/<anchor>_all_predictions.csv`` ("the best hit"), its ``first gene`` /
  ``last gene`` reduced to the outer gene when two divergent genes share one promoter
  (``A+B`` -> ``A`` / ``B``), and the locus running from the first gene's start to the last
  gene's end in the annotation ``cassis.pl`` read. Anchors whose loci coincide are merged into
  one locus (upstream's ``matchingAnchors``). Such loci carry
  ``boundary_method = upstream:cassis@<clone commit>``; nothing here scores a motif, counts a
  binding site or moves a border.
  The first-row rule stays for these rows (T369): whether the most-genes rule the user set for the
  consolidation (decision 42) applies to them as well is card T390's question, because the row with the
  most genes is not the published locus (xanthocillin: 31 genes in row 38 of 83, against the first row's 8).
* Emits every locus as GenBank / FASTA / GFF3 plus a summary TSV/JSON
  (:data:`SUMMARY_FIELDNAMES`), flagging a flanking gene ``/gene_kind="biosynthetic"`` the way upstream
  does (T309): upstream runs its own Pfam search over every protein of the genome (``ReproducipleScripts.md``
  step 2, ``hmmsearch -E 1e-4 --cpu 1 --tblout <genome>_hmmer.out Pfam-A.hmm <genome>_prot.faa``) and its
  ``AddBiosyntheticFlags.py`` flags a CDS when one of its Pfam hits is in ``pfam_biosynthetic.txt``.
  :func:`flank_biosynthetic_pfams` runs the same search with pyhmmer over the flanking genes of the loci,
  against the pressed ``Pfam-A.hmm`` of the antiSMASH databases (:func:`antismash_pfam_hmm`), with ``Z`` the
  number of proteins of the genome so every per-sequence E-value is the one a whole-proteome search gives.
  Nothing is read from the input annotation (decision 34: until T309 the flag came from ``PFxxxxx`` tokens in
  the input's ``/db_xref`` or ``/inference``, so it depended on who had annotated the genome) and nothing is
  inferred from product names. Deviation from upstream: the Pfam release is the antiSMASH databases' (upstream
  does not state the one it used); the run manifest records it (``flank_biosynthetic_flags``).
* **Labels in the region files (T364, decisions 34 and 38).** Upstream's GenBank files are ``seqret``'s conversion of
  the input's own GFF3 lines (``GffFilterer.py`` cuts them by coordinates, ``SeqretLooper.py`` converts, ``GBKEditor.py``
  repairs the header and the locations; ``ReproducipleScripts.md`` Step 3): a CDS carries the ``product`` and ``gene``
  the input gave it and nothing else of the kind, and the only qualifier upstream adds is ``AddBiosyntheticFlags.py``'s
  ``/gene_kind="biosynthetic"``. An anchor is not relabelled (checked on the published ``Cluster_1.zip`` of
  GCA_000001985.1: the PF05141 anchor PMAA_034290 keeps the input's "conserved hypothetical protein"), and a ``gene``
  feature carries ``/locus_tag`` alone unless the input named the gene. The region files here follow it: ``/product``
  and ``/gene`` are written only when the input gave one (:attr:`CDSAnnotation.product`, ``gene_name``: ``None``
  otherwise), so no ``hypothetical protein``, no locus tag as a gene symbol and no ``isocyanide synthase`` product
  (until T364 an anchor's ``/product`` was overwritten with it) is invented. What FunSuite adds to an anchor is its
  own PF05141 call, ``/gene_kind``, ``/gene_functions`` and ``/sec_met_domain`` (the hit's E-value and bit score),
  and the ``region`` feature (``/product="isocyanide"`` with ``/rules``, ``/tool`` and the two method qualifiers):
  FunSuite's own record of the locus, not a label of the input and not something upstream writes (unchanged here).

* **Deviation from Fungal_ICSBGCs (T260, decision 35, the user's answer of 2026-10-19).** CASSIS runs
  once per anchor gene. When the sample's antiSMASH output is given (``antismash_dir``; ``funsuite
  bgc-mining``, the Snakemake rule and the web job give it when antiSMASH is part of the run) and antiSMASH
  ran ``--cassis`` (profile ``full``), an anchor that is an antiSMASH core gene (antiSMASH's ``isocyanide``
  rule anchors ICS–TauD fusions, ``isocyanide-nrp`` ICS–NRPS genes) was already delimited by antiSMASH's
  own CASSIS, so ``cassis.pl`` is not run on it (``skipped_anchors`` of ``boundaries/<sample>_cassis_runs
  .json`` and of the run manifest). Its locus takes antiSMASH's borders instead: of the anchor's predictions
  in the CASSIS module of the antiSMASH JSON, the one with the most genes as antiSMASH counted them, the
  first of equal ones in antiSMASH's ranking (T369, decision 42: the user's rule, recorded as
  ``boundary_selection = funsuite-heuristic:most-genes`` with ``boundary_rank``, the prediction's place in
  antiSMASH's ranking; :func:`antismash_cassis_border`), with
  ``boundary_method = upstream:antismash-cassis@<antiSMASH version>`` and a ``boundary_note`` that says the
  borders come from antiSMASH, which prediction FunSuite kept and why, and that they deviate from
  Fungal_ICSBGCs, which delimits every anchor with ``cassis.pl`` and takes the first row of its table.
  antiSMASH's CASSIS ranks its predictions by border abundance, not by motif score, and is antiSMASH's own
  Python implementation of CASSIS, so the borders can differ from the ones ``cassis.pl`` would give (T258
  observed it on gliotoxin's ``AFUA_6G09660``).

* **An anchor the standalone CASSIS run already delimited (T321, decision 42).** When the sample's standalone
  CASSIS (``funsuite cassis``, opt-in, explicit anchors; ``results/<sample>/cassis/``) also lists an ICS anchor that
  antiSMASH's CASSIS did not delimit, and ran ``cassis.pl`` on it with the same input and the same cut-offs (icsbgc's
  are ``cassis.pl``'s defaults, which standalone CASSIS uses unless told otherwise), icsbgc does not run ``cassis.pl``
  on it a second time: it reads that run's ``<anchor>_all_predictions.csv`` with the same first-row rule
  (``boundary_method`` that run's ``upstream:cassis@<commit>``; no deviation from Fungal_ICSBGCs, so no
  ``boundary_note``) and records the skip (reason ``delimited_by_standalone_cassis``). ``standalone_cassis_dir`` names
  that run (``funsuite bgc-mining`` and the web job after their CASSIS tool, the Snakemake rule's ``cassis`` input,
  ``--standalone-cassis-dir``); a named run that is missing or unfinished is an error, never a second run, and a run
  made with other cut-offs gives no table (icsbgc then runs ``cassis.pl`` itself and records why).

What stays ``boundary_method = not_computed`` (the locus is then the anchor CDS alone and
``boundary_note`` says why): ``--skip-cassis`` (an explicit opt-out; otherwise ``cassis.pl``,
perl and MEME/FIMO are a pre-flight requirement of this tool), an anchor that is not a gene ID
of the ``cassis.pl`` annotation, an anchor for which ``cassis.pl`` wrote no prediction table or
an empty one, and borders that lie on different contigs (upstream concatenates the contigs into
one pseudo-contig, ``ContigsDontMatch``; FunSuite does not); since T260 also an antiSMASH core gene
for which antiSMASH's CASSIS predicted nothing (``cassis.pl`` is not run a second time) or whose
prediction lies on another record or does not hold the anchor CDS.

Not reproduced: upstream step 4 (BiG-SCAPE with ``--anchorfile anchor_domainsNEW.txt``) is not
wired, and the coordinate filtering of upstream's ``GffFilterer.py`` / ``FastaFilterer.py`` is
replaced by the CDS features of the input that lie inside the span.

Strand policy (T183): a CDS has a strand here only when the input gives it one, ``1`` or ``-1``.
A GenBank CDS whose location has no single strand (its parts lie on both strands, as in
``join(complement(10..30),50..90)``, to which Biopython gives ``None``) and a GFF3 CDS whose strand
column is ``.`` or ``?`` are **skipped**: they are neither scanned for PF05141 nor placed in a locus,
because the only way to keep them would be to read them as forward (a GenBank location written
without ``complement`` is forward, and ``SeqFeature.extract`` translates it forward). ``cassis.pl``'s
own gene table leaves such genes out the same way (:mod:`funsuite_bgc_np.cassis`). The skip is never
silent: :attr:`GenomeData.notes` counts them, the run logs the note and
:data:`ICSBGC_RUN_MANIFEST` records it in ``notes`` (the consolidation lists it in
``metadata.tool_runs["icsbgc"].notes``). The locus GFF3 writes ``.`` for any strand that is not
``1`` / ``-1``.

FASTA + GFF3 reading (T402): one CDS per gene model, GFF3 values decoded. Upstream converts the GFF3 with EMBOSS
``seqret`` (``SeqretLooper.py``), which makes the ``CDS`` lines that share an ``ID`` one ``join(...)`` feature, so the
GFF3 reader does the same: the lines of one coding sequence (an NCBI GFF3 writes one per exon) are one
:class:`CDSAnnotation`, with the span of the whole gene model and the protein of its joined exons translated from the
first part's phase. Before T402 every line was a CDS (Af293: 30,114 CDS for 9,823 locus tags), so the PF05141 scan ran
on exon fragments and an anchor's span and bit score were an exon's. The grouping is the FASTA + GFF3 synthesis's
(:func:`funsuite_bgc_np.consolidation.genome_io.read_gff3_gene_models`: one reader for both, never two). Its key is
the ``CDS`` line's ``ID``, else its ``Parent``, else its coordinates (T409, decision 48): the lines that share an ``ID``
are one CDS whatever their ``Parent``, as in the GFF3 specification and ``seqret``; the transcripts that end up with
several CDS (their lines carry different IDs) are counted in the notes. The parts of
one gene model on both strands, a part on neither strand and parts on more than one record are skipped, and a CDS with
no derivable protein (an internal stop codon) is kept but not scanned, each said in :attr:`GenomeData.notes`, never
forced. A GFF3 value is percent-decoded
(``Pfs%2C NACHT`` is ``Pfs, NACHT``; GFF3 v1.26, "Description of the Format"), and the locus GFF3 writes the reserved
characters of a value as ``%XX`` again (:func:`funsuite_bgc_np.consolidation.genome_io.gff3_attribute_value`).

Gene labels from a GFF3 (T402 part 3, decision 47): a ``Name`` is a gene label only on a ``gene`` line, never on a
``CDS`` line, whose ``Name`` is its protein accession in an NCBI GFF3 (``Name=XP_077660621.1``; until T402 part 3 the
region files of the Af293 FASTA + GFF3 run wrote ``/gene="XP_754260.1"`` on 25 genes of the four loci, where the GenBank
route of the same genome wrote none). The label is :func:`funsuite_bgc_np.consolidation.genome_io.gff3_gene_label`
(the ``gene`` attribute, else the ``Name`` of the ``gene`` line the CDS belongs to, unless that only repeats the locus
tag), the FASTA + GFF3 synthesis's rule: one genome gets one label from both readers. The GenBank reader reads ``/gene``
alone (a ``Name`` qualifier on a GenBank CDS is a leftover of a GFF3 conversion, so it is no label either).

Verified against upstream on 2026-09-23: the cut-offs above (``ReproducipleScripts.md`` lines
732 and 804) and the first-row rule (``CassisToClusters.py`` in the same file). The driver runs
``cassis.pl`` from the ``funsuite-cassis`` Perl environment with MEME 4.11.2 (``funsuite-meme``, T257);
there is no container route for it (retired in T103, board decision 18).

Mandatory Rule:
All downloads and configurations must occur during installation and NOT during initialization.
At runtime/initialization, only pre-flight verification is performed; zero downloads occur.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import urllib.request
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from Bio import SeqIO
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from .base import BaseTool, registry, resolve_tool_output_dir
from .results_layout import sample_root_of
from .pipeline_steps import BGC_MINING
from .cassis import (
    ANNOTATION_FILE_NAME,
    CASSIS_ENV_VAR,
    StandaloneCassisRun,
    antismash_cassis_anchors,
    find_meme_binaries,
    load_cassis_manifest,
    perl_executable,
    read_cassis_inputs,
    read_standalone_cassis_run,
    run_cassis,
    upstream_cassis_script,
    verify_cassis_dependencies,
)
from .consolidation.genome_io import (
    derive_cds_translation,
    gff3_attribute_value,
    gff3_cds_location,
    gff3_gene_label,
    read_gff3_gene_models,
)
from .consolidation.models import ANTISMASH_CASSIS_TOOL
from .consolidation.parsers.antismash import AntismashCassisPrediction, antismash_report_files
from .consolidation.parsers.cassis import (
    CASSIS_PREDICTIONS_SUFFIX,
    MOST_GENES_SELECTION,
    SKIP_DELIMITED_BY_STANDALONE_CASSIS,
    CassisAnnotationRow,
    cassis_method_label,
    genes_text,
    most_genes_index,
    read_cassis_annotation,
    read_cassis_predictions,
)
from .consolidation.parsers.icsbgc import ICSBGC_RUN_MANIFEST
from .defaults import TOOL_DEFAULTS, resolve_cpus
from .mining import antismash_database_dir
from .reporting import PipelineReporter, TimeLimit, run_installation
from .toolchain import write_tool_record
from .tool_assets import HOME, asset_root_hint, tool_asset_root

# ``ICSBGC_RUN_MANIFEST`` (imported above) names the run manifest of ``results/<sample>/icsbgc/``,
# written after every other output (T71): the options that produced the loci next to it, so a run in
# the other mode is never answered with them, and the notes of the run (T183). The name lives with the
# parser that reads those notes back (``consolidation/parsers/icsbgc.py``), as the CASSIS constants do.

# Standard constants
PF05141_ACCESSION = "PF05141"

#: Upstream's curated list of biosynthetic Pfam accessions (``BiosyntheticDomains_List/
#: pfam_biosynthetic.txt``), downloaded by ``funsuite setup`` at this commit of
#: gnick18/Fungal_ICSBGCs (HEAD of ``main`` on 2026-09-29; the file is unchanged since
#: ``a03dc79``). The repository declares no licence, so FunSuite does not ship the file (T65).
PFAM_BIOSYNTHETIC_FILE = "pfam_biosynthetic.txt"
PFAM_BIOSYNTHETIC_COMMIT = "dd5d13e9b2d31533a92461d53ea9c19af73fdf27"
PFAM_BIOSYNTHETIC_URL = (
    "https://raw.githubusercontent.com/gnick18/Fungal_ICSBGCs/"
    f"{PFAM_BIOSYNTHETIC_COMMIT}/BiosyntheticDomains_List/{PFAM_BIOSYNTHETIC_FILE}"
)
#: sha256 of that file (2399 lines: the ``Accession`` header and 2398 accessions; 19,194 bytes).
PFAM_BIOSYNTHETIC_SHA256 = "68dc4bcb24c5eef9f3ffda798d68685db808d7da9fe44491e22ffb3b5d5db702"
#: PF05141 E-value cut-off of the anchor scan: ``TOOL_DEFAULTS["icsbgc"]["evalue"]`` (T97).
DEFAULT_EVALUE_THRESHOLD = TOOL_DEFAULTS["icsbgc"]["evalue"]

#: Boundary provenance of a locus that cassis.pl did not delimit (``boundary_note`` says why).
BOUNDARY_NOT_COMPUTED = "not_computed"

#: The start of the ``boundary_method`` of a locus whose borders antiSMASH's own CASSIS predicted (T260):
#: ``upstream:antismash-cassis@<antiSMASH version>``.
ANTISMASH_CASSIS_METHOD_PREFIX = f"upstream:{ANTISMASH_CASSIS_TOOL}@"

#: Working directory of cassis.pl under ``results/<sample>/icsbgc/``. Deliberately not named
#: ``cassis``: consolidation would otherwise read it as a second, standalone CASSIS tool run.
CASSIS_WORK_DIR_NAME = "boundaries"

#: The cassis.pl cut-offs of upstream's ``GetAnchor_RunCassis.sh`` (``--meme 1.0e+005 --fimo
#: 0.00006 --frequency 14 --gap-length 2 --prediction``), passed verbatim; not user options.
ICSBGC_CASSIS_PARAMETERS: dict[str, Any] = {
    "gap_length": 2,
    "frequency": 14,
    "meme_evalue": 1.0e5,
    "fimo_pvalue": 0.00006,
}

#: Upstream's own Pfam search that decides the flanking genes' ``/gene_kind="biosynthetic"`` flag (T309):
#: ``hmmsearch -E 1e-4 --cpu 1 --tblout "$Name"_hmmer.out Pfam-A.hmm "$Name"_prot.faa`` (``ReproducipleScripts.md``,
#: step 2, "Getting protein domain predictions for every genome"), read by ``AddBiosyntheticFlags.py`` (a CDS is
#: flagged when any of its rows names an accession, version cut, of ``pfam_biosynthetic.txt``). The per-sequence
#: reporting threshold, passed verbatim; not a user option, as :data:`ICSBGC_CASSIS_PARAMETERS`.
FLANK_PFAM_EVALUE = 1e-4

#: The four files ``hmmpress`` writes beside a profile database; ``pyhmmer.plan7.HMMPressedFile`` reads them.
PRESSED_SUFFIXES: tuple[str, ...] = (".h3m", ".h3i", ".h3f", ".h3p")

#: Columns of ``<sample>_ics_summary.tsv`` / ``.json`` (one row per locus). Coordinates are
#: 1-based inclusive; list columns are JSON lists and comma-joined in the TSV.
SUMMARY_FIELDNAMES: tuple[str, ...] = (
    "sample",
    "cluster_id",
    "contig",
    "start",
    "end",
    "length_bp",
    "anchor_locus_tag",
    "anchor_protein_id",
    "anchor_score",
    "anchor_evalue",
    "anchor_method",
    "boundary_start_gene",
    "boundary_end_gene",
    "boundary_method",
    "boundary_motif",
    "boundary_motif_score",
    "cassis_predictions",
    "boundary_selection",
    "boundary_rank",
    "boundary_note",
    "co_anchor_locus_tags",
    "gene_count",
    "gene_locus_tags",
    "gbk_file",
)


def anchor_method_label() -> str:
    """Provenance label of the anchor scan: ``upstream:pyhmmer-PF05141@<pyhmmer version>``."""
    import pyhmmer

    return f"upstream:pyhmmer-PF05141@{pyhmmer.__version__}"


def flank_flag_method_label() -> str:
    """Provenance label of the flanking genes' flags (T309): ``upstream:pyhmmer-Pfam-A@<pyhmmer version>``, upstream's
    ``hmmsearch`` of Pfam-A (:data:`FLANK_PFAM_EVALUE`) run with pyhmmer, read by upstream's ``AddBiosyntheticFlags.py`` rule."""
    import pyhmmer

    return f"upstream:pyhmmer-Pfam-A@{pyhmmer.__version__}"


def antismash_pfam_hmm() -> Path | None:
    """The pressed ``Pfam-A.hmm`` of the antiSMASH databases (:func:`mining.antismash_database_dir`), or ``None``.

    ``download-antismash-databases`` (``funsuite setup --tools antismash``) puts it, pressed, in
    ``<database root>/pfam/<Pfam release>/``; with several releases there the newest is taken, as for BiG-SCAPE's
    default (``bigscape.default_pfam_candidates``). A release whose four press files (:data:`PRESSED_SUFFIXES`) are
    not all there is passed over. icsbgc reads it to flag the flanking genes of a locus (:func:`flank_biosynthetic_pfams`).
    """
    root = antismash_database_dir() / "pfam"
    if not root.is_dir():
        return None
    for release in sorted((entry for entry in root.iterdir() if entry.is_dir()), reverse=True):
        hmm = release / "Pfam-A.hmm"
        if hmm.is_file() and all(hmm.with_name(hmm.name + suffix).is_file() for suffix in PRESSED_SUFFIXES):
            return hmm
    return None


def icsbgc_assets_dir() -> Path:
    """Managed assets (PF05141.hmm, its press, pfam_biosynthetic.txt): ``FUNSUITE_ICSBGC_DIR``,
    else ``~/.funsuite/icsbgc`` (:func:`tool_assets.tool_asset_root`)."""
    return tool_asset_root("icsbgc", HOME)


def check_icsbgc_assets() -> bool:
    """Check whether required assets (PF05141.hmm, pfam_biosynthetic.txt) are present on disk."""
    assets = icsbgc_assets_dir()
    hmm_file = assets / "PF05141.hmm"
    biosyn_file = assets / PFAM_BIOSYNTHETIC_FILE

    has_hmm = hmm_file.is_file() and hmm_file.stat().st_size > 0
    has_biosyn = biosyn_file.is_file() and biosyn_file.stat().st_size > 0
    return has_hmm and has_biosyn


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def install_pfam_biosynthetic(target: Path, reporter: PipelineReporter | None = None) -> str:
    """Put upstream's ``pfam_biosynthetic.txt`` at ``target`` (installation time only).

    A file already there with :data:`PFAM_BIOSYNTHETIC_SHA256` is kept (``"present"``);
    otherwise :data:`PFAM_BIOSYNTHETIC_URL` is fetched through a ``.part`` file and installed
    (``"downloaded"``). A download with any other sha256 is deleted and raises, so nothing
    unverified is installed.
    """
    if target.is_file() and _file_sha256(target) == PFAM_BIOSYNTHETIC_SHA256:
        return "present"
    if target.exists() and reporter:
        reporter.initialization(f"{target} does not have the pinned sha256: downloading it again")
    manual = (
        f"Download {PFAM_BIOSYNTHETIC_URL} (sha256 {PFAM_BIOSYNTHETIC_SHA256}) by hand into "
        f"{target.parent}, or rerun 'funsuite setup --tools icsbgc'."
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    if reporter:
        reporter.initialization(f"Downloading {PFAM_BIOSYNTHETIC_URL} -> {target}")
    try:
        request = urllib.request.Request(PFAM_BIOSYNTHETIC_URL, headers={"User-Agent": "FunSuite-BGC-NP"})
        with urllib.request.urlopen(request, timeout=60) as response, part.open("wb") as out:
            shutil.copyfileobj(response, out)
    except OSError as exc:
        part.unlink(missing_ok=True)
        raise RuntimeError(f"Failed to download {PFAM_BIOSYNTHETIC_URL}: {exc}. {manual}") from exc
    actual = _file_sha256(part)
    if actual != PFAM_BIOSYNTHETIC_SHA256:
        part.unlink()
        raise RuntimeError(
            f"{PFAM_BIOSYNTHETIC_URL} has sha256 {actual}, not the pinned "
            f"{PFAM_BIOSYNTHETIC_SHA256}; the download was deleted and nothing was installed. "
            "Review the pin in src/funsuite_bgc_np/icsbgc.py."
        )
    os.replace(part, target)
    return "downloaded"


def verify_icsbgc_dependencies(
    skip_cassis: bool = False, meme_dir: str | Path | None = None
) -> list[str]:
    """Inspect environment for required Python modules, asset files and the CASSIS stack.

    Returns a list of error strings; empty if fully satisfied. Unless ``skip_cassis`` is set,
    everything ``cassis.pl`` needs (the upstream clone, perl with its modules, ``meme`` and
    ``fimo``) is required as well, because the cluster boundaries come from it, and so is the pressed
    ``Pfam-A.hmm`` of the antiSMASH databases (:func:`antismash_pfam_hmm`), whose search flags the flanking
    genes of a delimited locus (T309); with ``skip_cassis`` a locus is its anchor alone and has none.
    """
    missing: list[str] = []
    required_modules = {
        "pyhmmer": "pyhmmer",
        "Bio": "biopython",
        "pandas": "pandas",
        "numpy": "numpy",
    }
    for mod, pkg in required_modules.items():
        if importlib.util.find_spec(mod) is None:
            missing.append(
                f"Missing Python package '{pkg}' (installed when the environment is created "
                "from environment.yml or workflow/envs/icsbgc.yaml; nothing is installed at run time)"
            )

    if not check_icsbgc_assets():
        assets = icsbgc_assets_dir()
        missing.append(
            f"ICS BGC assets (PF05141.hmm / pfam_biosynthetic.txt) are missing in {assets}."
            f"{asset_root_hint('icsbgc')}\n"
            "Run 'funsuite setup' or 'funsuite bootstrap-icsbgc' during installation."
        )

    if not skip_cassis:
        missing.extend(
            f"CASSIS boundary calling: {problem}"
            for problem in verify_cassis_dependencies(meme_dir)
        )
        problem = flank_pfam_problem()
        if problem:
            missing.append(problem)

    return missing


def flank_pfam_problem() -> str | None:
    """Why the flanking genes cannot be flagged (no pressed ``Pfam-A.hmm`` in the antiSMASH databases), or ``None``."""
    if antismash_pfam_hmm() is not None:
        return None
    return (
        "Flanking-gene flags: upstream flags a flanking gene of an ICS locus biosynthetic from its own Pfam-A search "
        f"(hmmsearch -E {FLANK_PFAM_EVALUE:g}); icsbgc runs it on the pressed Pfam-A.hmm of the antiSMASH databases, "
        f"which is not in {antismash_database_dir() / 'pfam'} (a <release>/Pfam-A.hmm with its .h3m/.h3i/.h3f/.h3p "
        f"files).{asset_root_hint('antismash')} Run 'funsuite setup --tools antismash' during installation."
    )


def prepare_icsbgc(
    reporter: PipelineReporter | None = None,
    skip_cassis: bool = False,
    meme_dir: str | Path | None = None,
) -> None:
    """Pre-flight verification for ICS BGC miner.

    Strict rule: no background downloads during initialization or runtime.
    """
    missing = verify_icsbgc_dependencies(skip_cassis=skip_cassis, meme_dir=meme_dir)
    if missing:
        errors = "\n  - ".join(missing)
        raise RuntimeError(
            f"Tool 'icsbgc' failed pre-flight verification:\n  - {errors}\n\n"
            "Rule: All downloads and configurations must occur during installation and NOT during initialization.\n"
            "Please run 'funsuite setup' or 'funsuite bootstrap-icsbgc' before starting the pipeline"
            + (
                "; --skip-cassis emits anchor-only loci without cluster boundaries "
                f"(boundary_method={BOUNDARY_NOT_COMPUTED})."
                if not skip_cassis
                else "."
            )
        )

    if reporter:
        reporter.initialization(f"icsbgc: verified assets at {icsbgc_assets_dir()}")
        if skip_cassis:
            reporter.initialization(
                "icsbgc: --skip-cassis: cluster boundaries will not be computed "
                f"(boundary_method={BOUNDARY_NOT_COMPUTED}); every locus is its anchor CDS"
            )
        else:
            binaries = find_meme_binaries(meme_dir)
            reporter.initialization(
                "icsbgc: CASSIS boundary calling verified: "
                f"cassis.pl={upstream_cassis_script()}, perl={perl_executable(CASSIS_ENV_VAR)}, "
                f"meme={binaries['meme']}, fimo={binaries['fimo']}"
            )
            reporter.initialization(f"icsbgc: flanking-gene Pfam search verified: {antismash_pfam_hmm()}")


def bootstrap_icsbgc(
    reporter: PipelineReporter | None = None,
    assets_dir: Path | None = None,
) -> Path:
    """Download and configure ICS BGC assets during the installation phase.

    Extracts PF05141.hmm from the antiSMASH databases (``mining.antismash_database_dir``) if
    present, or downloads it from InterPro/EBI, and installs upstream's pfam_biosynthetic.txt
    at the pinned commit with its sha256 checked (:func:`install_pfam_biosynthetic`).
    """
    assets = assets_dir or icsbgc_assets_dir()
    assets.mkdir(parents=True, exist_ok=True)
    target_hmm = assets / "PF05141.hmm"
    target_biosyn = assets / PFAM_BIOSYNTHETIC_FILE

    msg = f"Configuring ICS BGC assets in {assets}"
    if reporter:
        reporter.initialization(msg)
    else:
        print(f"  ➜ {msg}")

    # 1. Setup pfam_biosynthetic.txt (pinned commit, sha256-checked; never shipped, T65)
    state = install_pfam_biosynthetic(target_biosyn, reporter)
    if reporter:
        reporter.initialization(
            f"{PFAM_BIOSYNTHETIC_FILE} {state}: {target_biosyn} "
            f"(Fungal_ICSBGCs {PFAM_BIOSYNTHETIC_COMMIT[:7]}, sha256 {PFAM_BIOSYNTHETIC_SHA256[:12]}...)"
        )

    # 2. Setup PF05141.hmm
    if not (target_hmm.is_file() and target_hmm.stat().st_size > 0):
        extracted = False
        # Try extracting from the antiSMASH Pfam database `funsuite setup` downloads
        try:
            import pyhmmer

            db_root = antismash_database_dir() / "pfam"
            pfam_hmm_files = list(db_root.glob("**/Pfam-A.hmm"))
            if pfam_hmm_files:
                source_hmm = pfam_hmm_files[0]
                if reporter:
                    reporter.initialization(
                        f"Extracting PF05141 from local antiSMASH database: {source_hmm}"
                    )
                with pyhmmer.plan7.HMMFile(source_hmm) as hmm_file:
                    for hmm in hmm_file:
                        if hmm.accession and PF05141_ACCESSION in hmm.accession:
                            with open(target_hmm, "wb") as out_f:
                                hmm.write(out_f)
                            extracted = True
                            break
        except (ImportError, OSError, ValueError, RuntimeError):
            extracted = False

        if not extracted:
            # Download PF05141 HMM directly from InterPro / EBI API
            url = f"https://www.ebi.ac.uk/interpro/wwwapi//entry/pfam/{PF05141_ACCESSION}?annotation=hmm"
            if reporter:
                reporter.initialization(
                    f"Downloading {PF05141_ACCESSION}.hmm from InterPro API"
                )
            req = urllib.request.Request(
                url, headers={"User-Agent": "FunSuite-BGC-NP/1.0"}
            )
            with urllib.request.urlopen(req) as resp:
                data = resp.read()
                # InterPro returns gzip compressed content
                if data[:2] == b"\x1f\x8b":
                    data = gzip.decompress(data)
                with open(target_hmm, "wb") as out_f:
                    out_f.write(data)

    # 3. Optionally run hmmpress if hmmpress binary is available
    hmmpress_bin = shutil.which("hmmpress")
    if hmmpress_bin and target_hmm.is_file():
        for ext in [".h3i", ".h3f", ".h3m", ".h3p"]:
            idx_file = target_hmm.with_suffix(".hmm" + ext)
            if idx_file.is_file():
                idx_file.unlink()
        try:
            run_installation(
                [hmmpress_bin, "-f", str(target_hmm)], what="hmmpress of the PF05141 profile", check=True, capture_output=True
            )
        except (subprocess.SubprocessError, OSError):
            pass

    if not check_icsbgc_assets():
        raise RuntimeError(
            f"ICS BGC asset bootstrap failed. Assets in {assets} are incomplete."
        )

    return assets


def load_biosynthetic_pfams() -> set[str]:
    """Load the set of curated biosynthetic Pfam accessions from disk."""
    biosyn_file = icsbgc_assets_dir() / PFAM_BIOSYNTHETIC_FILE
    if not biosyn_file.is_file():
        return set()

    accessions: set[str] = set()
    with open(biosyn_file, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line and not line.startswith("#") and line.lower() != "accession":
                base_acc = line.split(".")[0].strip()
                accessions.add(base_acc)
    return accessions


@dataclass
class CDSAnnotation:
    """Container for parsed CDS feature information.

    ``gene_name`` and ``product`` are the labels the input gave the CDS (decisions 34 and 38: identity labels),
    ``None`` when it gave none (T364): nothing stands in for a label the input did not write, neither the locus tag
    nor "hypothetical protein", and the region files write ``/gene`` and ``/product`` only when there is one.
    """

    contig_id: str
    locus_tag: str
    protein_id: str
    gene_name: str | None
    product: str | None
    start: int  # 0-based inclusive
    end: int  # 0-based exclusive
    strand: int  # 1 for forward, -1 for reverse; a CDS with no single strand is not read (T183)
    protein_seq: str
    feature: SeqFeature


@dataclass
class GenomeData:
    """Parsed contig sequences and CDS annotations for an input genome.

    ``notes`` says what the reader left out, one sentence each (T183): the CDS features with no
    single strand, which are not in ``all_cds`` / ``cds_by_contig``.
    """

    sample_name: str
    records: dict[str, SeqRecord]
    cds_by_contig: dict[str, list[CDSAnnotation]]
    all_cds: list[CDSAnnotation]
    notes: list[str] = field(default_factory=list)


@dataclass
class ICSAnchorHit:
    """An isocyanide synthase anchor gene hit."""

    cds: CDSAnnotation
    score: float
    evalue: float
    domain: str = PF05141_ACCESSION


@dataclass(frozen=True)
class CassisBoundary:
    """The borders upstream takes from one ``<anchor>_all_predictions.csv`` (its first row).

    ``method`` and ``annotation`` are set for a table of the sample's standalone CASSIS run (T321, decision 42): that
    run's ``upstream:cassis@<commit>`` and the gene table its ``cassis.pl`` read, whose names the table's borders are.
    ``None``: the table is icsbgc's own run's (:class:`CassisBoundaries` ``method`` and ``annotation``).
    """

    anchor: str
    first_gene: str
    last_gene: str
    motif: str
    motif_score: float | None  # MEME motif E-value, lower is better
    predictions_total: int
    method: str | None = None
    annotation: dict[str, CassisAnnotationRow] | None = None


@dataclass(frozen=True)
class AntismashCassisBorder:
    """The borders of an anchor antiSMASH's own CASSIS delimited (T260, decision 35): of its ``predictions_total``
    predictions for the anchor, the one with the most genes (:func:`antismash_cassis_border`, T369); ``method`` is
    ``upstream:antismash-cassis@<version>``.

    ``rank`` is the prediction's place in antiSMASH's order (1 is its best, most abundant one) and ``gene_count`` the
    number of genes antiSMASH counted in it (its ``genes`` qualifier). ``problem`` says why no prediction could be kept
    (antiSMASH recorded no gene count for one of them): the locus is then the anchor CDS alone, and ``prediction`` is
    antiSMASH's first, kept for the record."""

    prediction: AntismashCassisPrediction
    predictions_total: int
    method: str
    rank: int = 1
    gene_count: int | None = None
    problem: str | None = None


@dataclass
class CassisBoundaries:
    """What one ``cassis.pl`` run over the anchors of a genome yielded.

    ``annotation`` is the gene table ``cassis.pl`` read (1-based inclusive), ``boundaries``
    the anchors with a prediction, ``notes`` the anchors without one and why. ``antismash`` (T260)
    holds the anchors ``cassis.pl`` was not run for because antiSMASH's CASSIS had delimited them,
    with antiSMASH's borders, and ``skipped`` the manifest's ``skipped_anchors`` entries. An anchor the
    sample's standalone CASSIS run already delimited (T321) is in ``boundaries`` (or ``notes``) from that
    run's table, and ``standalone_cassis`` records the run read (``None``: none was named).
    """

    work_dir: Path
    method: str  # upstream:cassis@<clone commit>
    annotation: dict[str, CassisAnnotationRow]
    boundaries: dict[str, CassisBoundary]
    notes: dict[str, str]
    antismash: dict[str, AntismashCassisBorder] = field(default_factory=dict)
    skipped: list[dict[str, Any]] = field(default_factory=list)
    antismash_cassis: dict[str, Any] | None = None
    standalone_cassis: dict[str, Any] | None = None


@dataclass
class PredictedCluster:
    """An ICS locus: one PF05141 anchor (plus ``co_anchors`` sharing the same borders).

    ``method`` is the provenance of the anchor detection (:func:`anchor_method_label`);
    ``boundary_method`` that of the borders: ``upstream:cassis@<commit>`` when ``cassis.pl``
    delimited the locus (``start_gene`` / ``end_gene`` are then upstream's first / last gene,
    ``boundary_motif`` the MEME promoter set that predicted them and ``cassis_predictions``
    the number of rows of its table), or ``BOUNDARY_NOT_COMPUTED`` with the reason in
    ``boundary_note`` (the locus is then the anchor CDS alone). ``boundary_rank`` is the place, in the producer's own
    order, of the prediction the borders come from (1 for ``cassis.pl``'s first row), and ``boundary_selection`` the
    FunSuite rule that chose it when one did (:data:`MOST_GENES_SELECTION` for antiSMASH's CASSIS, T369), ``None`` when
    the producer's own rule did.
    """

    cluster_id: str
    anchor: ICSAnchorHit
    contig_id: str
    cluster_start: int  # 0-based coordinate on contig
    cluster_end: int  # 0-based coordinate on contig
    start_gene: str
    end_gene: str
    method: str
    boundary_method: str
    genes: list[CDSAnnotation] = field(default_factory=list)
    boundary_motif: str | None = None
    boundary_motif_score: float | None = None
    cassis_predictions: int | None = None
    boundary_selection: str | None = None
    boundary_rank: int | None = None
    boundary_note: str | None = None
    co_anchors: list[ICSAnchorHit] = field(default_factory=list)

    @property
    def anchor_locus_tags(self) -> list[str]:
        """The anchor and every co-anchor merged into this locus."""
        return [self.anchor.cds.locus_tag, *(h.cds.locus_tag for h in self.co_anchors)]

    @property
    def contig(self) -> str:
        """Alias for contig_id."""
        return self.contig_id

    @property
    def start(self) -> int:
        """Alias for cluster_start."""
        return self.cluster_start

    @property
    def end(self) -> int:
        """Alias for cluster_end."""
        return self.cluster_end

    @property
    def cds_features(self) -> list[CDSAnnotation]:
        """Alias for genes."""
        return self.genes


def _clean_str(val: Any, default: str = "") -> str:
    """Recursively unpack and sanitize string from qualifiers."""
    if isinstance(val, (list, tuple)):
        return _clean_str(val[0], default) if val else default
    if val is None:
        return default
    return str(val).strip()


def _input_label(val: Any) -> str | None:
    """A label the input wrote (a qualifier value or a GFF3 attribute), ``None`` when it wrote none or an empty one."""
    return _clean_str(val) or None


def _strand_note(unstranded: int, source: str) -> str:
    """The note of ``unstranded`` CDS features the reader of ``source`` skipped (T183)."""
    return (
        f"{unstranded} CDS feature(s) with no single strand ({source}) were skipped: they are not "
        "scanned for PF05141 and not placed in a locus, because their orientation would have to be "
        "invented (read as forward)"
    )


def parse_genome_inputs(input_path: Path) -> GenomeData:
    """Parse genome files (GenBank or FASTA + GFF) into standardized GenomeData.

    A CDS keeps the strand the input gives it, ``1`` or ``-1``. One with no single strand (a GenBank
    location whose parts lie on both strands, a GFF3 strand column that is neither ``+`` nor ``-``)
    is skipped and counted in :attr:`GenomeData.notes`, never read as forward (T183). A GFF3 CDS is a gene model, the
    ``CDS`` lines of one transcript joined in transcript order, and its values are percent-decoded (T402).
    """
    input_path = input_path.resolve()
    target_files: list[Path] = []
    if input_path.is_file():
        target_files = [input_path]
        sample_name = input_path.stem
    else:
        target_files = [
            f
            for f in input_path.iterdir()
            if f.is_file() and not f.name.startswith(".")
        ]
        sample_name = input_path.name

    gbk_files = [
        f for f in target_files if f.suffix.lower() in [".gbk", ".gbff", ".genbank"]
    ]
    fasta_files = [
        f for f in target_files if f.suffix.lower() in [".fna", ".fa", ".fasta"]
    ]
    gff_files = [f for f in target_files if f.suffix.lower() in [".gff", ".gff3"]]

    records: dict[str, SeqRecord] = {}
    cds_by_contig: dict[str, list[CDSAnnotation]] = {}
    all_cds: list[CDSAnnotation] = []
    notes: list[str] = []
    unstranded = 0

    if gbk_files:
        gbk_file = gbk_files[0]
        if not sample_name:
            sample_name = gbk_file.stem
        for rec in SeqIO.parse(gbk_file, "genbank"):
            records[rec.id] = rec
            cds_by_contig[rec.id] = []
            for feat in rec.features:
                if feat.type == "CDS":
                    if feat.location.strand not in (1, -1):
                        unstranded += 1
                        continue
                    quals = feat.qualifiers
                    locus_tag = _clean_str(
                        quals.get("locus_tag") or quals.get("ID") or f"{rec.id}_cds"
                    )
                    protein_id = _clean_str(quals.get("protein_id") or locus_tag)
                    gene_name = _input_label(quals.get("gene"))
                    product = _input_label(quals.get("product"))
                    strand = int(feat.location.strand)
                    start = int(feat.location.start)
                    end = int(feat.location.end)

                    translation = quals.get("translation", [None])[0]
                    if not translation:
                        try:
                            sub_seq = feat.extract(rec.seq)
                            translation = str(sub_seq.translate(table=1, to_stop=True))
                        except (ValueError, KeyError, AttributeError):
                            translation = ""

                    cds_item = CDSAnnotation(
                        contig_id=rec.id,
                        locus_tag=locus_tag,
                        protein_id=protein_id,
                        gene_name=gene_name,
                        product=product,
                        start=start,
                        end=end,
                        strand=strand,
                        protein_seq=translation or "",
                        feature=feat,
                    )
                    cds_by_contig[rec.id].append(cds_item)
                    all_cds.append(cds_item)
        if unstranded:
            notes.append(
                _strand_note(unstranded, "a location whose parts lie on both strands, or on none")
            )
    elif fasta_files and gff_files:
        fasta_file = fasta_files[0]
        gff_file = gff_files[0]
        if not sample_name:
            sample_name = fasta_file.stem

        for rec in SeqIO.parse(fasta_file, "fasta"):
            records[rec.id] = rec
            cds_by_contig[rec.id] = []

        # One CDS per gene model, as upstream's `seqret` makes it (T402): the CDS lines of one ID are the exons of
        # one protein, so they are one `join(...)` CDS with the protein of the joined sequence, not one CDS (and one
        # translation) per exon. The reader is the FASTA + GFF3 synthesis's (`read_gff3_gene_models`, T409: by ID).
        mixed_strands = 0
        across_records = 0
        underived: Counter[str] = Counter()
        gene_models = read_gff3_gene_models(gff_file)
        for parts in gene_models.cds_groups.values():
            if not any(part.seqid in records for part in parts):
                continue  # a CDS of a record the FASTA does not hold
            if len({part.seqid for part in parts}) > 1:
                across_records += 1
                continue
            seq_id = parts[0].seqid
            strands = {part.strand for part in parts}
            if 0 in strands:  # '.' (not stranded), '?' (unknown) in a strand column
                unstranded += 1
                continue
            if len(strands) > 1:  # the parts of one CDS on both strands: said, never forced to one
                mixed_strands += 1
                continue
            strand = strands.pop()

            location, first_phase = gff3_cds_location(parts)
            start = int(location.start)
            end = int(location.end)

            # The labels and identifiers of the CDS are its first line's (every exon line of an NCBI gene repeats them).
            texts = parts[0].texts
            locus_tag = texts.get("locus_tag") or texts.get("ID") or texts.get("Name") or f"{seq_id}_{start}_{end}"
            protein_id = texts.get("protein_id") or locus_tag
            # The gene label is the `gene` attribute, else the `Name` of the gene line, never the CDS line's `Name`: an
            # accession in an NCBI GFF3 (decision 47, T402 part 3). The synthesis reads it the same way.
            gene_name = _input_label(gff3_gene_label(gene_models, parts, locus_tag))
            product = _input_label(texts.get("product"))

            feat = SeqFeature(location, type="CDS")
            feat.qualifiers["locus_tag"] = [locus_tag]
            feat.qualifiers["protein_id"] = [protein_id]
            if product:
                feat.qualifiers["product"] = [product]
            feat.qualifiers["codon_start"] = [str(first_phase + 1)]

            protein, reason = derive_cds_translation(feat, records[seq_id].seq)
            if protein is None:
                underived[(reason or "unknown").split(" (")[0]] += 1

            cds_item = CDSAnnotation(
                contig_id=seq_id,
                locus_tag=locus_tag,
                protein_id=protein_id,
                gene_name=gene_name,
                product=product,
                start=start,
                end=end,
                strand=strand,
                protein_seq=protein or "",
                feature=feat,
            )
            cds_by_contig[seq_id].append(cds_item)
            all_cds.append(cds_item)
        several_cds = gene_models.transcripts_with_several_cds()
        if several_cds:
            notes.append(
                f"{len(several_cds)} transcript(s) of the GFF3 have CDS lines with more than one ID (first: "
                f"{several_cds[0]}): each ID was read as one CDS, as GFF3 v1.26 and upstream's seqret read it, so "
                "two reading frames of one mRNA are two proteins; if those IDs only number the exons of one protein, "
                "the CDS lines of a protein must share one ID"
            )
        if mixed_strands:
            notes.append(_strand_note(mixed_strands, "the CDS lines of one gene model on both strands"))
        if across_records:
            notes.append(
                f"{across_records} CDS feature(s) whose CDS lines lie on more than one record of the FASTA were "
                "skipped: they are not scanned for PF05141 and not placed in a locus, because a locus lies on "
                "one record"
            )
        if underived:
            notes.append(
                f"{sum(underived.values())} CDS feature(s) with no protein derivable from the FASTA and the GFF3 "
                f"({', '.join(f'{n} {why}' for why, n in underived.most_common())}) were not scanned for PF05141"
            )
        if unstranded:
            notes.append(_strand_note(unstranded, "a GFF3 strand column that is not '+' or '-'"))
    else:
        raise ValueError(
            f"Directory '{input_path}' must contain either a GenBank (.gbk/.gbff) file, "
            "or a FASTA (.fna/.fa) and GFF3 (.gff/.gff3) file."
        )

    for cds_list in cds_by_contig.values():
        cds_list.sort(key=lambda x: x.start)

    return GenomeData(
        sample_name=sample_name,
        records=records,
        cds_by_contig=cds_by_contig,
        all_cds=all_cds,
        notes=notes,
    )


def _digitized_proteome(genome_data: GenomeData) -> list[tuple[str, CDSAnnotation, Any]]:
    """``(key, cds, digital sequence)`` of every CDS protein of the genome that pyhmmer can read, in input order.

    The proteome both searches read: the PF05141 anchor scan (:func:`find_ics_anchors`) and, as ``Z``, the flanking
    genes' Pfam search (:func:`flank_biosynthetic_pfams`). A stop codon inside the translation becomes ``X``; a CDS
    without a protein, or with one Easel does not accept, is not part of it.
    """
    import pyhmmer

    alphabet = pyhmmer.easel.Alphabet.amino()
    proteome: list[tuple[str, CDSAnnotation, Any]] = []
    for idx, cds in enumerate(genome_data.all_cds):
        if not cds.protein_seq:
            continue
        key = f"seq_{idx}_{cds.locus_tag}"
        clean_seq = cds.protein_seq.rstrip("*").replace("*", "X")
        if not clean_seq:
            continue
        try:
            dseq = pyhmmer.easel.TextSequence(name=key.encode("utf-8"), sequence=clean_seq).digitize(alphabet)
        except (ValueError, TypeError, AttributeError):
            continue
        proteome.append((key, cds, dseq))
    return proteome


def _text(value: Any) -> str:
    """A pyhmmer name or accession as text (``bytes`` in older pyhmmer releases, ``str`` in newer ones)."""
    return value.decode("utf-8") if isinstance(value, bytes) else str(value or "")


@dataclass(frozen=True)
class FlankPfamHit:
    """A biosynthetic Pfam hit of a flanking gene: the accession of ``pfam_biosynthetic.txt`` (version cut, as upstream
    matches it), the profile's own versioned accession, and the hit's per-sequence E-value and bit score."""

    accession: str
    pfam_accession: str
    evalue: float
    score: float


@dataclass
class FlankPfamSearch:
    """What :func:`flank_biosynthetic_pfams` searched and found (recorded in the run manifest).

    ``hits`` maps a flanking CDS (:func:`cds_key`) to its biosynthetic Pfam hits, best first; a CDS without one is
    absent. ``z`` is the number of proteins of the genome, the database size the E-values are computed for.
    """

    pfam_hmm: Path
    z: int
    searched: int
    hits: dict[tuple[str, int, int, int, str], list[FlankPfamHit]] = field(default_factory=dict)

    def manifest(self) -> dict[str, Any]:
        return {
            "method": flank_flag_method_label(),
            "rule": "AddBiosyntheticFlags.py: a Pfam hit listed in pfam_biosynthetic.txt",
            "pfam_hmm": str(self.pfam_hmm),
            "pfam_release": self.pfam_hmm.parent.name,
            "evalue": FLANK_PFAM_EVALUE,
            "z": self.z,
            "genes_searched": self.searched,
            "genes_flagged": len(self.hits),
        }


def cds_key(cds: CDSAnnotation) -> tuple[str, int, int, int, str]:
    """One CDS of the genome: contig, 0-based start and end, strand and locus tag (isoforms can share a locus tag)."""
    return (cds.contig_id, cds.start, cds.end, cds.strand, cds.locus_tag)


def flank_biosynthetic_pfams(
    clusters: Sequence[PredictedCluster],
    genome_data: GenomeData,
    biosynthetic_pfams: set[str],
    pfam_hmm: Path,
    cpus: int | None = None,
) -> FlankPfamSearch:
    """Upstream's flanking-gene flag (T309): the biosynthetic Pfam hits of every gene of ``clusters`` that is not an anchor.

    Upstream searches every protein of the genome with ``hmmsearch -E 1e-4`` against ``Pfam-A.hmm`` and flags a CDS
    whose hits include an accession of ``pfam_biosynthetic.txt`` (``ReproducipleScripts.md`` step 2 and
    ``AddBiosyntheticFlags.py``). Only the flanking genes are searched here, with ``Z`` set to the number of proteins
    of the genome (:func:`_digitized_proteome`): a per-sequence E-value is ``P x Z``, so each gene gets the E-value a
    whole-proteome search gives it, and only the profiles of ``pfam_biosynthetic.txt`` are searched, which leaves every
    hit of those profiles unchanged (``hmmsearch`` scores each profile on its own). A hit counts when HMMER reports it
    at :data:`FLANK_PFAM_EVALUE`. The anchors are not searched: the PF05141 scan already flags them.
    """
    import pyhmmer

    proteome = _digitized_proteome(genome_data)
    by_key = {cds_key(cds): (name, dseq) for name, cds, dseq in proteome}
    anchors = {cds_key(hit.cds) for cluster in clusters for hit in (cluster.anchor, *cluster.co_anchors)}
    # {proteome name of the sequence: (CDS key, digital sequence)}, each flanking CDS once.
    targets: dict[str, tuple[tuple[str, int, int, int, str], Any]] = {}
    for cluster in clusters:
        for cds in cluster.genes:
            key = cds_key(cds)
            if key in anchors or key not in by_key:
                continue
            name, dseq = by_key[key]
            targets.setdefault(name, (key, dseq))
    search = FlankPfamSearch(pfam_hmm=pfam_hmm, z=len(proteome), searched=len(targets))
    if not targets or not biosynthetic_pfams:
        return search

    alphabet = pyhmmer.easel.Alphabet.amino()
    block = pyhmmer.easel.DigitalSequenceBlock(alphabet, [dseq for _, dseq in targets.values()])
    found: dict[tuple[str, int, int, int, str], list[FlankPfamHit]] = {}
    with pyhmmer.plan7.HMMPressedFile(pfam_hmm) as profiles:
        listed = [p for p in profiles if _text(p.accession).split(".")[0] in biosynthetic_pfams]
    for hits in pyhmmer.hmmsearch(listed, block, cpus=resolve_cpus(cpus), E=FLANK_PFAM_EVALUE, Z=len(proteome)):
        # pyhmmer >= 0.10 names the query on `TopHits.query`; older releases (icsbgc.yaml allows >= 0.8.1) on
        # `TopHits.query_accession`.
        query = getattr(hits, "query", None)
        pfam_accession = _text(query.accession if query is not None else hits.query_accession)
        for hit in hits:
            if not hit.reported:
                continue
            key = targets[_text(hit.name)][0]
            found.setdefault(key, []).append(
                FlankPfamHit(
                    accession=pfam_accession.split(".")[0],
                    pfam_accession=pfam_accession,
                    evalue=float(hit.evalue),
                    score=float(hit.score),
                )
            )
    search.hits = {key: sorted(found[key], key=lambda h: (h.evalue, h.accession)) for key in found}
    return search


def find_ics_anchors(
    genome_data: GenomeData,
    hmm_path: Path,
    evalue_threshold: float = DEFAULT_EVALUE_THRESHOLD,
) -> list[ICSAnchorHit]:
    """Scan all genome protein translations against PF05141 HMM to find ICS anchor genes."""
    import pyhmmer

    proteome = _digitized_proteome(genome_data)
    if not proteome:
        return []
    cds_map = {key: cds for key, cds, _ in proteome}
    alphabet = pyhmmer.easel.Alphabet.amino()
    block = pyhmmer.easel.DigitalSequenceBlock(alphabet, [dseq for _, _, dseq in proteome])
    hits: list[ICSAnchorHit] = []
    with pyhmmer.plan7.HMMFile(hmm_path) as hmm_file:
        hmm = hmm_file.read()
        pipeline = pyhmmer.plan7.Pipeline(alphabet=alphabet, E=evalue_threshold)
        search_results = pipeline.search_hmm(hmm, block)

        for top_hit in search_results:
            if top_hit.evalue <= evalue_threshold:
                target_key = (
                    top_hit.name
                    if isinstance(top_hit.name, str)
                    else top_hit.name.decode("utf-8")
                )
                if target_key in cds_map:
                    hits.append(
                        ICSAnchorHit(
                            cds=cds_map[target_key],
                            score=float(top_hit.score),
                            evalue=float(top_hit.evalue),
                        )
                    )

    hits.sort(key=lambda h: h.evalue)
    return hits


def cassis_boundary_from_predictions(
    predictions_csv: str | Path,
    method: str | None = None,
    annotation: dict[str, CassisAnnotationRow] | None = None,
) -> CassisBoundary | None:
    """Upstream's border rule (``CassisToClusters.py``): the first row of the table is the best hit.

    ``first gene`` / ``last gene`` read ``A+B`` when two divergent genes share one promoter;
    upstream keeps the outer gene (``split('+')[0]`` / ``split('+')[-1]``). A header-only
    table (no motif passed the frequency filter) yields ``None``. The table itself is read by
    the T33 reader, pinned to the writer code of ``cassis.pl``. T369 left this rule as it is: each row is the cluster of
    one motif, and whether the most-genes rule of decision 42 replaces the first row here is card T390's question.
    """
    path = Path(predictions_csv)
    predictions = read_cassis_predictions(path)
    if not predictions:
        return None
    best = predictions[0]
    return CassisBoundary(
        anchor=path.name[: -len(CASSIS_PREDICTIONS_SUFFIX)],
        first_gene=best.first_gene_name,
        last_gene=best.last_gene_name,
        motif=best.motif,
        motif_score=best.motif_score,
        predictions_total=len(predictions),
        method=method,
        annotation=annotation,
    )


def delimit_anchors_with_cassis(
    genome_path: Path,
    anchors: Sequence[str],
    work_dir: Path,
    sample_name: str,
    cpus: int | None = None,
    meme_dir: str | Path | None = None,
    reporter: PipelineReporter | None = None,
    log_file: Path | None = None,
    time_limit: TimeLimit | None = None,
    antismash_dir: str | Path | None = None,
    standalone_cassis: StandaloneCassisRun | None = None,
) -> CassisBoundaries:
    """Run the upstream ``cassis.pl`` for the anchors (T32 wrapper) and read upstream's borders.

    One driver invocation per anchor with upstream's cut-offs
    (:data:`ICSBGC_CASSIS_PARAMETERS`), all in ``work_dir``
    (``results/<sample>/icsbgc/boundaries/``). Anchors that are not gene IDs of the
    ``cassis.pl`` annotation (``gene`` features, or ``CDS`` when the input has none) are not
    run and get a note, as do anchors for which the driver wrote no prediction table or an
    empty one. A driver failure raises (the wrapper reports the exit code and log tail).

    CASSIS runs once per anchor gene (T260, decision 35): with ``antismash_dir`` (the sample's antiSMASH
    output) an anchor that is an antiSMASH core gene of a run with ``--cassis`` is not given to ``cassis.pl``
    (the wrapper's filter, :func:`funsuite_bgc_np.cassis.split_anchors_by_antismash`, records it in the
    manifest's ``skipped_anchors``) and takes antiSMASH's own CASSIS borders instead
    (:func:`antismash_cassis_border`, its prediction with the most genes, T369), or keeps the anchor-only locus with a
    note when antiSMASH's CASSIS predicted nothing for it. Fungal_ICSBGCs delimits every anchor with ``cassis.pl``:
    such a locus deviates from it, and says so (``boundary_method``, ``boundary_note``).

    With ``standalone_cassis`` (T321, decision 42: the sample's standalone CASSIS run,
    :func:`funsuite_bgc_np.cassis.read_standalone_cassis_run`) an anchor that run already gave to ``cassis.pl`` on the
    same input with the same cut-offs, Fungal_ICSBGCs' (``cassis.pl``'s defaults), is not run again: the wrapper
    records it in ``skipped_anchors`` (reason ``delimited_by_standalone_cassis``) and its borders are read from that
    run's ``<anchor>_all_predictions.csv`` by the same first-row rule, with that run's method and gene table. Nothing
    deviates from Fungal_ICSBGCs there: it is the same ``cassis.pl`` question, asked once.
    """
    inputs = read_cassis_inputs(genome_path, sample_name=sample_name)
    notes: dict[str, str] = {
        anchor: (
            f"anchor {anchor} is not a gene ID of the cassis.pl annotation "
            f"({inputs.feature_type} features: locus_tag/gene/ID/Name/protein_id); "
            "cassis.pl was not run for it"
        )
        for anchor in anchors
        if anchor not in inputs.gene_ids
    }
    known = [anchor for anchor in anchors if anchor in inputs.gene_ids]
    if not known:
        return CassisBoundaries(work_dir, BOUNDARY_NOT_COMPUTED, {}, {}, notes)

    seeded = antismash_cassis_anchors(antismash_dir)
    run_cassis(
        genome_path,
        reporter=reporter,
        log_file=log_file,
        anchors=known,
        cpus=cpus,
        meme_dir=meme_dir,
        sample_name=sample_name,
        work_dir=work_dir,
        time_limit=time_limit or TimeLimit.start("icsbgc", tool=f"icsBGC cassis.pl ({sample_name})"),
        antismash_dir=antismash_dir,
        antismash_anchors=seeded,
        standalone_cassis=standalone_cassis,
        **ICSBGC_CASSIS_PARAMETERS,
    )
    manifest = load_cassis_manifest(work_dir)
    if not manifest:
        raise RuntimeError(f"cassis.pl run manifest missing after the run: {work_dir}")
    skipped = [entry for entry in manifest.get("skipped_anchors") or [] if isinstance(entry, dict)]
    antismash: dict[str, AntismashCassisBorder] = {}
    boundaries: dict[str, CassisBoundary] = {}
    standalone_annotation: dict[str, CassisAnnotationRow] | None = None
    for entry in skipped:
        anchor = str(entry.get("anchor"))
        if entry.get("reason") == SKIP_DELIMITED_BY_STANDALONE_CASSIS:
            # T321: the standalone CASSIS run of this sample already ran cassis.pl on it; read that run's table.
            if standalone_cassis is None:
                raise RuntimeError(
                    f"{work_dir} records anchor {anchor} as delimited by a standalone CASSIS run, but none was named"
                )
            table = standalone_cassis.predictions_table(anchor)
            where = f"the standalone CASSIS run {standalone_cassis.directory.name}/"
            if table is None:
                notes[anchor] = (
                    f"cassis.pl wrote no prediction table for {anchor} in {where} (no motif or promoter set; see "
                    f"{standalone_cassis.directory.name}/{(standalone_cassis.runs.get(anchor) or {}).get('log')}); it "
                    "is not run a second time (CASSIS once per anchor gene, decision 42)"
                )
                continue
            if standalone_annotation is None:
                if standalone_cassis.annotation_file is None:
                    raise RuntimeError(f"{where} records no annotation file, so its borders cannot be placed")
                standalone_annotation = read_cassis_annotation(standalone_cassis.annotation_file)
            boundary = cassis_boundary_from_predictions(table, standalone_cassis.method, standalone_annotation)
            if boundary is None:
                notes[anchor] = (
                    f"cassis.pl reported no cluster prediction for {anchor} in {where} ({table.name} has no rows); "
                    "it is not run a second time (CASSIS once per anchor gene, decision 42)"
                )
            else:
                boundaries[anchor] = boundary
            continue
        predictions = seeded.predictions.get(str(entry.get("antismash_core_gene")), []) if seeded else []
        if predictions:
            antismash[anchor] = antismash_cassis_border(predictions, str(entry.get("antismash_method")))
        else:
            notes[anchor] = (
                f"antiSMASH's own CASSIS ({entry.get('antismash_method')}) analysed anchor {anchor}, an antiSMASH "
                "core gene, and predicted no subregion for it; cassis.pl is not run on it a second time "
                "(CASSIS once per anchor gene, decision 35), so the anchor-only locus is kept"
            )
    runs = {run.get("anchor"): run for run in manifest.get("runs") or []}
    for anchor in known:
        if anchor in antismash or anchor in notes or anchor in boundaries:
            continue
        run = runs.get(anchor) or {}
        predictions_rel = run.get("predictions_csv")
        if not predictions_rel:
            notes[anchor] = (
                f"cassis.pl wrote no prediction table for {anchor} (no motif or promoter "
                f"set; see {work_dir.name}/{run.get('log', anchor + '/cassis.log')})"
            )
            continue
        boundary = cassis_boundary_from_predictions(work_dir / predictions_rel)
        if boundary is None:
            notes[anchor] = (
                f"cassis.pl reported no cluster prediction for {anchor} "
                f"({Path(predictions_rel).name} has no rows)"
            )
        else:
            boundaries[anchor] = boundary
    annotation_file = manifest.get("annotation_file")
    return CassisBoundaries(
        work_dir=work_dir,
        method=cassis_method_label(manifest) if runs else BOUNDARY_NOT_COMPUTED,
        annotation=read_cassis_annotation(work_dir / str(annotation_file)) if annotation_file else {},
        boundaries=boundaries,
        notes=notes,
        antismash=antismash,
        skipped=skipped,
        antismash_cassis=manifest.get("antismash_cassis"),
        standalone_cassis=manifest.get("standalone_cassis"),
    )


def _antismash_gene_count(prediction: AntismashCassisPrediction) -> int | None:
    """The genes antiSMASH counted in one of its CASSIS predictions: its ``genes`` qualifier (``ClusterPrediction.genes``
    of ``antismash/detection/cassis/cluster_prediction.py``, the genes of antiSMASH's record from the left border gene
    to the right one), ``None`` when it is missing or not a whole number."""
    value = prediction.metadata.get("genes")
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    text = str(value).strip() if isinstance(value, str) else ""
    return int(text) if text.isdigit() else None


def antismash_cassis_border(predictions: Sequence[AntismashCassisPrediction], method: str) -> AntismashCassisBorder:
    """antiSMASH's own borders for one anchor: its prediction with the most genes, the first of equal ones in
    antiSMASH's order (its best, most abundant one first); :data:`MOST_GENES_SELECTION` (T369, decision 42).

    The genes are counted by antiSMASH, in its record (the ``genes`` qualifier, :func:`_antismash_gene_count`). The rule
    is the user's ("keep the largest number of genes in the consolidation", 2026-10-21), not antiSMASH's ranking: its
    "best" prediction can be smaller than another, and on Af293 chromosome 5 the best one for the xanthocillin anchor
    ``AFUA_5G02660`` is the two genes ``AFUA_5G02660``-``AFUA_5G02670``, where its alternative ``AFUA_5G02610``-
    ``AFUA_5G02670`` has 8. antiSMASH keeps in its region every prediction no larger one of the same anchor contains
    (``filter_subregions``), so the prediction with the most genes is one it kept (on that chromosome and on chromosome 6
    it is the very prediction T260 took, the first one kept). A prediction without a gene count leaves the rule nothing
    to compare: ``problem`` says so and the locus stays the anchor CDS alone.
    """
    counts = [_antismash_gene_count(prediction) for prediction in predictions]
    index = most_genes_index(counts)
    if index is None:
        missing = [str(number) for number, count in enumerate(counts, start=1) if count is None]
        return AntismashCassisBorder(
            predictions[0],
            len(predictions),
            method,
            problem=(
                f"antiSMASH's CASSIS ({method}) records no gene count (its 'genes' qualifier) for prediction(s) "
                f"{', '.join(missing)} of the {len(predictions)} it made for this anchor, so the one with the most genes "
                f"({MOST_GENES_SELECTION}) cannot be told; cassis.pl is not run on it a second time (decision 35), so "
                "the anchor-only locus is kept"
            ),
        )
    return AntismashCassisBorder(predictions[index], len(predictions), method, rank=index + 1, gene_count=counts[index])


def antismash_border_note(border: AntismashCassisBorder) -> str:
    """The ``boundary_note`` of a locus delimited by antiSMASH's CASSIS (T260, T369): where its borders come from, which
    prediction was kept and why, and why this deviates from Fungal_ICSBGCs."""
    kept = (
        "kept in antiSMASH's region"
        if border.prediction.in_antismash_region
        else "not kept in antiSMASH's region"
    )
    rank = "its best (most abundant)" if border.rank == 1 else f"rank {border.rank} in antiSMASH's order"
    return (
        f"borders from antiSMASH's own CASSIS ({border.method}): of its {border.predictions_total} prediction(s) for this "
        f"antiSMASH core gene, the one with the most genes ({genes_text(border.gene_count)}; {rank}; {kept}), kept by "
        f"FunSuite's rule {MOST_GENES_SELECTION} (decision 42), not by antiSMASH's ranking; CASSIS runs once per anchor "
        "gene and antiSMASH --cassis already delimited it, so cassis.pl is not run on it (decision 35); Fungal_ICSBGCs "
        "delimits every anchor with cassis.pl and takes the first row of its table, so these borders deviate from it"
    )


def _optional_number(value: Any) -> float | None:
    try:
        return None if value in (None, "") else float(value)
    except (TypeError, ValueError):
        return None


def _apply_antismash_boundary(locus: PredictedCluster, genome_data: GenomeData, border: AntismashCassisBorder) -> None:
    """Replace the anchor-only span of ``locus`` by antiSMASH's CASSIS borders (T260), as antiSMASH wrote them: the
    span of the prediction :func:`antismash_cassis_border` kept (1-based inclusive), its left and right genes and its
    motif names and score."""
    anchor_tag = locus.anchor.cds.locus_tag
    prediction = border.prediction
    locus.cassis_predictions = border.predictions_total
    if border.problem is not None:
        locus.boundary_note = border.problem
        return
    if prediction.record_id != locus.contig_id:
        locus.boundary_note = (
            f"antiSMASH's CASSIS borders of anchor {anchor_tag} lie on record {prediction.record_id}, not on "
            f"{locus.contig_id}; cassis.pl is not run on it a second time (decision 35), so the anchor-only locus "
            "is kept"
        )
        return
    start0, end = prediction.start - 1, prediction.end
    genes = [
        cds
        for cds in genome_data.cds_by_contig.get(locus.contig_id, [])
        if cds.start >= start0 and cds.end <= end
    ]
    if not any(cds is locus.anchor.cds for cds in genes):
        locus.boundary_note = (
            f"antiSMASH's CASSIS prediction {prediction.start}-{prediction.end} of anchor {anchor_tag} does not hold "
            f"its CDS ({locus.anchor.cds.start + 1}-{locus.anchor.cds.end}) in the input; cassis.pl is not run on it a "
            "second time (decision 35), so the anchor-only locus is kept"
        )
        return
    left = prediction.metadata.get("motif_left")
    right = prediction.metadata.get("motif_right")
    locus.cluster_start, locus.cluster_end = start0, end
    locus.start_gene, locus.end_gene = prediction.first_gene, prediction.last_gene
    locus.genes = genes
    locus.boundary_method = border.method
    locus.boundary_motif = (str(left) if left == right else f"{left}/{right}") if left or right else None
    locus.boundary_motif_score = _optional_number(prediction.metadata.get("motif_score"))
    locus.boundary_selection = MOST_GENES_SELECTION
    locus.boundary_rank = border.rank
    locus.boundary_note = antismash_border_note(border)


def _apply_cassis_boundary(
    locus: PredictedCluster, genome_data: GenomeData, cassis: CassisBoundaries
) -> None:
    """Replace the anchor-only span of ``locus`` by upstream's borders, when it has some: ``cassis.pl``'s, or for an
    anchor antiSMASH's CASSIS delimited, antiSMASH's (T260)."""
    anchor_tag = locus.anchor.cds.locus_tag
    seeded = cassis.antismash.get(anchor_tag)
    if seeded is not None:
        _apply_antismash_boundary(locus, genome_data, seeded)
        return
    boundary = cassis.boundaries.get(anchor_tag)
    if boundary is None:
        locus.boundary_note = cassis.notes.get(anchor_tag, f"no CASSIS result for {anchor_tag}")
        return
    locus.cassis_predictions = boundary.predictions_total
    border_genes = (boundary.first_gene, boundary.last_gene)
    # T321: a table of the standalone CASSIS run names the genes of the table that run's cassis.pl read.
    annotation = boundary.annotation if boundary.annotation is not None else cassis.annotation
    rows = [annotation.get(g) for g in border_genes]
    if rows[0] is None or rows[1] is None:
        missing = [g for g, row in zip(border_genes, rows, strict=True) if row is None]
        source = (
            cassis.work_dir / ANNOTATION_FILE_NAME
            if boundary.annotation is None
            else f"the {ANNOTATION_FILE_NAME} of the standalone CASSIS run it comes from"
        )
        raise ValueError(
            f"{boundary.anchor}{CASSIS_PREDICTIONS_SUFFIX} names gene(s) absent from {source}: {', '.join(missing)}"
        )
    first, last = rows
    if len({first.contig, last.contig, locus.contig_id}) != 1:
        locus.boundary_note = (
            f"CASSIS borders {boundary.first_gene} ({first.contig}) and {boundary.last_gene} "
            f"({last.contig}) of anchor {anchor_tag} ({locus.contig_id}) lie on different "
            "contigs; upstream concatenates the contigs (CassisToClusters.py "
            "ContigsDontMatch), FunSuite keeps the anchor-only locus"
        )
        return
    start0 = min(first.start, last.start) - 1
    end = max(first.end, last.end)
    genes = [
        cds
        for cds in genome_data.cds_by_contig.get(locus.contig_id, [])
        if cds.start >= start0 and cds.end <= end
    ]
    if not any(cds is locus.anchor.cds for cds in genes):
        raise ValueError(
            f"anchor CDS {anchor_tag} ({locus.anchor.cds.start + 1}-{locus.anchor.cds.end}) "
            f"lies outside the CASSIS span {start0 + 1}-{end} of {boundary.first_gene}.."
            f"{boundary.last_gene}: the CDS and gene annotations of the input disagree"
        )
    locus.cluster_start, locus.cluster_end = start0, end
    locus.start_gene, locus.end_gene = boundary.first_gene, boundary.last_gene
    locus.genes = genes
    locus.boundary_method = boundary.method or cassis.method
    locus.boundary_motif = boundary.motif
    locus.boundary_motif_score = boundary.motif_score
    locus.boundary_rank = 1  # upstream's first row (CassisToClusters.py); no FunSuite rule chose it
    locus.boundary_note = None


def _merge_identical_loci(loci: list[PredictedCluster]) -> list[PredictedCluster]:
    """Upstream merges anchors whose clusters share contig, start and end (``matchingAnchors``)."""
    merged: list[PredictedCluster] = []
    by_span: dict[tuple[str, int, int], PredictedCluster] = {}
    for locus in loci:
        key = (locus.contig_id, locus.cluster_start, locus.cluster_end)
        delimited = locus.boundary_method != BOUNDARY_NOT_COMPUTED
        if delimited and key in by_span:
            by_span[key].co_anchors.append(locus.anchor)
            continue
        merged.append(locus)
        if delimited:
            by_span[key] = locus
    return merged


def predict_ics_clusters(
    genome_data: GenomeData,
    hits: list[ICSAnchorHit],
    cassis: CassisBoundaries | None = None,
    boundary_note: str | None = None,
) -> list[PredictedCluster]:
    """One locus per PF05141 anchor hit, delimited by ``cassis.pl`` when ``cassis`` holds borders.

    Without ``cassis`` (``--skip-cassis``) every locus is the anchor CDS alone with
    ``boundary_method = BOUNDARY_NOT_COMPUTED`` and ``boundary_note``. With it, upstream's
    rule is applied (:func:`cassis_boundary_from_predictions`): the locus runs from the first
    gene's start to the last gene's end of the annotation ``cassis.pl`` read, holds the CDS
    features of the input inside that span, and anchors whose loci coincide are merged. An
    anchor without a usable prediction keeps the anchor-only locus and the reason.
    """
    method = anchor_method_label()
    loci: list[PredictedCluster] = []
    seen_anchors: set[str] = set()
    for hit in hits:
        anchor_tag = hit.cds.locus_tag
        if anchor_tag in seen_anchors or hit.cds.contig_id not in genome_data.records:
            continue
        seen_anchors.add(anchor_tag)
        locus = PredictedCluster(
            cluster_id="",
            anchor=hit,
            contig_id=hit.cds.contig_id,
            cluster_start=hit.cds.start,
            cluster_end=hit.cds.end,
            start_gene=anchor_tag,
            end_gene=anchor_tag,
            method=method,
            boundary_method=BOUNDARY_NOT_COMPUTED,
            genes=[hit.cds],
            boundary_note=boundary_note,
        )
        if cassis is not None:
            _apply_cassis_boundary(locus, genome_data, cassis)
        loci.append(locus)

    clusters = _merge_identical_loci(loci)
    for index, locus in enumerate(clusters, start=1):
        locus.cluster_id = f"ics_cluster_{index:02d}"
    return clusters


def export_cluster_artifacts(
    clusters: list[PredictedCluster],
    genome_data: GenomeData,
    output_dir: Path,
    flank_pfams: FlankPfamSearch | None = None,
) -> list[Path]:
    """Export standard GenBank (.gbk), FASTA (.fna), GFF3 (.gff), and summary TSV/JSON for clusters.

    An anchor CDS carries the PF05141 hit of the anchor scan; a flanking CDS is flagged ``/gene_kind="biosynthetic"``
    only when ``flank_pfams`` (:func:`flank_biosynthetic_pfams`, upstream's own Pfam search) found a biosynthetic Pfam
    on it (T309). The input's qualifiers are never read for it (decision 34): every exported CDS carries its locus tag,
    protein id, translation and, when the input gave them, its gene name and product (T364: an absent label is left
    off, and an anchor keeps the product the input gave it) only.
    """
    flagged = flank_pfams.hits if flank_pfams is not None else {}
    output_dir.mkdir(parents=True, exist_ok=True)
    generated_files: list[Path] = []
    summary_rows: list[dict[str, Any]] = []

    for cluster in clusters:
        contig_rec = genome_data.records[cluster.contig_id]
        cluster_slice_seq = contig_rec.seq[cluster.cluster_start : cluster.cluster_end]
        record_id = f"{genome_data.sample_name}_{cluster.cluster_id}"

        anchor_hits = {h.cds.locus_tag: h for h in (cluster.anchor, *cluster.co_anchors)}
        cluster_gbk_rec = SeqRecord(
            cluster_slice_seq,
            id=record_id,
            name=cluster.cluster_id[:16],
            description=(
                f"{genome_data.sample_name} ICS locus {cluster.cluster_id} "
                f"(anchor {', '.join(anchor_hits)}); boundary_method={cluster.boundary_method}"
            ),
        )
        cluster_gbk_rec.annotations["molecule_type"] = "DNA"
        cluster_gbk_rec.annotations["topology"] = "linear"
        cluster_gbk_rec.annotations["source"] = (
            "FunSuite-BGC-NP icsbgc (Fungal_ICSBGCs; Nickles et al., 2023, doi:10.1093/nar/gkad573)"
        )
        cluster_gbk_rec.annotations["organism"] = genome_data.sample_name

        src_feat = SeqFeature(
            FeatureLocation(0, len(cluster_slice_seq), strand=1),
            type="source",
            qualifiers={
                "organism": [genome_data.sample_name],
                "mol_type": ["genomic DNA"],
            },
        )
        cluster_gbk_rec.features.append(src_feat)

        region_feat = SeqFeature(
            FeatureLocation(0, len(cluster_slice_seq), strand=1),
            type="region",
            qualifiers={
                "product": ["isocyanide"],
                "region_number": [str(cluster.cluster_id)],
                "tool": ["icsbgc"],
                "rules": [f"isocyanide:{PF05141_ACCESSION}"],
                "anchor_method": [cluster.method],
                "boundary_method": [cluster.boundary_method],
            },
        )
        if cluster.boundary_motif is not None:
            region_feat.qualifiers["boundary_motif"] = [cluster.boundary_motif]
        if cluster.boundary_note:
            region_feat.qualifiers["boundary_note"] = [cluster.boundary_note]
        cluster_gbk_rec.features.append(region_feat)

        for cds in cluster.genes:
            rel_start = cds.start - cluster.cluster_start
            rel_end = cds.end - cluster.cluster_start

            loc = FeatureLocation(rel_start, rel_end, strand=cds.strand)
            gene_quals: dict[str, list[str]] = {"locus_tag": [cds.locus_tag]}
            if cds.gene_name:
                gene_quals["gene"] = [cds.gene_name]
            gene_feat = SeqFeature(loc, type="gene", qualifiers=gene_quals)
            cluster_gbk_rec.features.append(gene_feat)

            cds_quals: dict[str, list[str]] = {
                "locus_tag": [cds.locus_tag],
                "protein_id": [cds.protein_id],
            }
            # /product is the input's own label for this CDS, an anchor's included (T364): the PF05141 call is
            # carried by /gene_kind, /gene_functions and /sec_met_domain below, never by a relabelled product.
            if cds.product:
                cds_quals["product"] = [cds.product]
            cds_quals["translation"] = [cds.protein_seq]

            if cds.locus_tag in anchor_hits:
                hit = anchor_hits[cds.locus_tag]
                cds_quals["gene_kind"] = ["biosynthetic"]
                cds_quals["gene_functions"] = [
                    f"biosynthetic (rule-based-clusters) isocyanide: {PF05141_ACCESSION}"
                ]
                cds_quals["sec_met_domain"] = [
                    f"{PF05141_ACCESSION} (E-value: {hit.evalue:.2e}, bitscore: {hit.score:.1f})"
                ]
            elif flagged.get(cds_key(cds)):
                cds_quals["gene_kind"] = ["biosynthetic"]
                cds_quals["gene_functions"] = [
                    f"biosynthetic-additional (pfam_biosynthetic.txt) {hit.accession} "
                    f"(E-value: {hit.evalue:.2e}, bitscore: {hit.score:.1f})"
                    for hit in flagged[cds_key(cds)]
                ]

            cds_feat = SeqFeature(loc, type="CDS", qualifiers=cds_quals)
            cluster_gbk_rec.features.append(cds_feat)

        gbk_out = output_dir / f"{record_id}.gbk"
        with open(gbk_out, "w", encoding="utf-8") as fh:
            SeqIO.write(cluster_gbk_rec, fh, "genbank")
        generated_files.append(gbk_out)

        fna_out = output_dir / f"{record_id}.fna"
        with open(fna_out, "w", encoding="utf-8") as fh:
            SeqIO.write(cluster_gbk_rec, fh, "fasta")
        generated_files.append(fna_out)

        gff_out = output_dir / f"{record_id}.gff"
        with open(gff_out, "w", encoding="utf-8") as fh:
            fh.write("##gff-version 3\n")
            fh.write(f"##sequence-region {record_id} 1 {len(cluster_slice_seq)}\n")
            for feat in cluster_gbk_rec.features:
                if feat.type in ["source", "region"]:
                    continue
                start_1 = int(feat.location.start) + 1
                end_1 = int(feat.location.end)
                strand_c = {1: "+", -1: "-"}.get(feat.location.strand, ".")
                attr_tokens: list[str] = []
                for k, v in feat.qualifiers.items():
                    # Each value percent-encoded as the GFF3 specification says (T402): the `%` itself, `;`, `=`, `&`,
                    # `,` (the separator of the values of one attribute) and the tab, newline and control characters.
                    if isinstance(v, (list, tuple)):
                        flat_v = ",".join(gff3_attribute_value(str(item)) for item in v)
                    else:
                        flat_v = gff3_attribute_value(str(v))
                    attr_tokens.append(f"{k}={flat_v}")
                attrs_str = ";".join(attr_tokens)
                fh.write(
                    f"{record_id}\ticsbgc\t{feat.type}\t{start_1}\t{end_1}\t.\t{strand_c}\t0\t{attrs_str}\n"
                )
        generated_files.append(gff_out)

        summary_rows.append(
            {
                "sample": genome_data.sample_name,
                "cluster_id": cluster.cluster_id,
                "contig": cluster.contig_id,
                "start": cluster.cluster_start + 1,  # 1-based inclusive (data contract)
                "end": cluster.cluster_end,
                "length_bp": cluster.cluster_end - cluster.cluster_start,
                "anchor_locus_tag": cluster.anchor.cds.locus_tag,
                "anchor_protein_id": cluster.anchor.cds.protein_id,
                "anchor_score": cluster.anchor.score,
                "anchor_evalue": cluster.anchor.evalue,
                "anchor_method": cluster.method,
                "boundary_start_gene": cluster.start_gene,
                "boundary_end_gene": cluster.end_gene,
                "boundary_method": cluster.boundary_method,
                "boundary_motif": cluster.boundary_motif,
                "boundary_motif_score": cluster.boundary_motif_score,
                "cassis_predictions": cluster.cassis_predictions,
                "boundary_selection": cluster.boundary_selection,
                "boundary_rank": cluster.boundary_rank,
                "boundary_note": cluster.boundary_note,
                "co_anchor_locus_tags": [h.cds.locus_tag for h in cluster.co_anchors],
                "gene_count": len(cluster.genes),
                "gene_locus_tags": [cds.locus_tag for cds in cluster.genes],
                "gbk_file": gbk_out.name,
            }
        )

    tsv_out = output_dir / f"{genome_data.sample_name}_ics_summary.tsv"
    with open(tsv_out, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(SUMMARY_FIELDNAMES), delimiter="\t")
        writer.writeheader()
        writer.writerows(
            {
                key: ",".join(value) if isinstance(value, list) else ("" if value is None else value)
                for key, value in row.items()
            }
            for row in summary_rows
        )
    generated_files.append(tsv_out)

    json_out = output_dir / f"{genome_data.sample_name}_ics_summary.json"
    with open(json_out, "w", encoding="utf-8") as fh:
        json.dump(summary_rows, fh, indent=2)
    generated_files.append(json_out)

    return generated_files


def icsbgc_run_options(
    *,
    skip_cassis: bool,
    evalue_threshold: float,
    antismash_reports: dict[str, str] | None = None,
    standalone_cassis: StandaloneCassisRun | None = None,
) -> dict[str, Any]:
    """The options that decide which loci ``run_icsbgc`` writes, as its run manifest records them.

    ``skip_cassis`` is the mode (anchor scan only, or every anchor delimited by ``cassis.pl`` with
    :data:`ICSBGC_CASSIS_PARAMETERS`); ``evalue_threshold`` decides which genes are anchors.
    ``antismash_reports`` (T260) names the antiSMASH output whose CASSIS decides which anchors ``cassis.pl``
    skips, as ``{report name: sha256}`` (:func:`antismash_report_digests`), ``None`` when none was named: an
    output made with another antiSMASH run, or without one, is not reused.
    ``flank_pfam_search`` (T309) is the search that flags the flanking genes (the Pfam release of the antiSMASH
    databases and :data:`FLANK_PFAM_EVALUE`; ``None`` with ``skip_cassis``, whose loci have no flanking gene): an
    output whose flags came from the input annotation (before T309), or from another Pfam release, is not reused.
    ``standalone_cassis`` (T321) is the sample's standalone CASSIS run whose tables icsbgc reads for the anchors it
    already delimited: the key ``standalone_cassis_run`` (``{manifest name: sha256}``) is written only when one is
    named, so an output read from another standalone run, or from none, is not reused (and an output of a run that
    names none keeps its options). ``antismash_cassis_selection`` (T369) is the rule that keeps one of antiSMASH's
    CASSIS predictions of an anchor (:data:`MOST_GENES_SELECTION`), written only when an antiSMASH output is named:
    an output made with the rule before it (T260's first prediction antiSMASH kept) is not reused, and an output of a
    run that reads no antiSMASH output keeps its options.
    """
    pfam_hmm = None if skip_cassis else antismash_pfam_hmm()
    options = {
        "skip_cassis": bool(skip_cassis),
        "evalue_threshold": float(evalue_threshold),
        "cassis_parameters": None if skip_cassis else dict(ICSBGC_CASSIS_PARAMETERS),
        "antismash_cassis_reports": None if skip_cassis else antismash_reports,
        "flank_pfam_search": None
        if skip_cassis
        else {"pfam_release": pfam_hmm.parent.name if pfam_hmm else None, "evalue": FLANK_PFAM_EVALUE},
    }
    if antismash_reports is not None and not skip_cassis:
        options["antismash_cassis_selection"] = MOST_GENES_SELECTION
    if standalone_cassis is not None and not skip_cassis:
        options["standalone_cassis_run"] = {standalone_cassis.manifest_file.name: standalone_cassis.manifest_sha256}
    return options


def antismash_report_digests(antismash_dir: str | Path) -> dict[str, str]:
    """``{report name: sha256}`` of the antiSMASH JSON reports of ``antismash_dir`` (T260); a directory without one
    raises, because the anchors antiSMASH's CASSIS delimited could not be read from it."""
    directory = Path(antismash_dir).expanduser().resolve()
    reports = antismash_report_files(directory) if directory.is_dir() else []
    if not reports:
        raise FileNotFoundError(
            f"no antiSMASH JSON report in {directory}: icsbgc reads it to skip, in cassis.pl, the anchors "
            "antiSMASH's CASSIS already delimited (run antiSMASH on this sample first)"
        )
    return {path.name: _file_sha256(path) for path in reports}


def load_icsbgc_manifest(output_dir: str | Path) -> dict[str, Any] | None:
    """The :data:`ICSBGC_RUN_MANIFEST` of an icsbgc output directory, or ``None``."""
    path = Path(output_dir) / ICSBGC_RUN_MANIFEST
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _clear_previous_run(output_dir: Path) -> None:
    """Remove what an earlier run left in ``output_dir`` before a fresh run writes its own.

    The manifest goes first, so an interrupted run never looks complete; then the summaries and
    the per-locus GenBank/FASTA/GFF3 files, whose number differs between the two modes (anchors
    merge into one locus only when ``cassis.pl`` gives them the same borders). ``boundaries/`` is
    kept: it is ``cassis.pl``'s own working directory, whose runs ``run_cassis`` reuses only for
    the same anchors and cut-offs.
    """
    (output_dir / ICSBGC_RUN_MANIFEST).unlink(missing_ok=True)
    for pattern in ("*_ics_summary.tsv", "*_ics_summary.json", "*_ics_cluster_*.gbk",
                    "*_ics_cluster_*.fna", "*_ics_cluster_*.gff"):
        for stale in output_dir.glob(pattern):
            if stale.is_file():
                stale.unlink()


def _describe_mode(options: dict[str, Any] | None) -> str:
    if not options:
        return "an unrecorded mode (written before the run manifest existed)"
    mode = "anchor scan only (--skip-cassis)" if options.get("skip_cassis") else "cassis.pl boundaries"
    if not options.get("skip_cassis") and options.get("antismash_cassis_reports"):
        mode += " except the anchors antiSMASH's CASSIS delimited (" + ", ".join(options["antismash_cassis_reports"]) + ")"
    if not options.get("skip_cassis") and options.get("standalone_cassis_run"):
        mode += (
            ", reading the anchors the standalone CASSIS run delimited ("
            + ", ".join(options["standalone_cassis_run"])
            + ")"
        )
    return f"{mode}, PF05141 E <= {options.get('evalue_threshold')}"


def is_icsbgc_complete(
    output_dir: Path,
    sample_name: str | None = None,
    options: dict[str, Any] | None = None,
) -> bool:
    """Check if ICS BGC output directory contains complete results.

    Returns True if the output directory exists and contains a non-empty summary TSV file.
    With ``options`` (:func:`icsbgc_run_options`) the output is complete only when its run
    manifest (:data:`ICSBGC_RUN_MANIFEST`) records the same options and names that summary
    (T71): the loci of the other mode, or of another anchor cut-off, are never reused, and an
    output written before the manifest existed is run again.
    """
    if not output_dir.is_dir():
        return False
    if options is not None:
        manifest = load_icsbgc_manifest(output_dir)
        if manifest is None or manifest.get("options") != options:
            return False
        summary_name = manifest.get("summary_tsv")
        if not isinstance(summary_name, str) or not summary_name:
            return False
        summary = output_dir / Path(summary_name).name
        return summary.is_file() and summary.stat().st_size > 0
    if sample_name:
        tsv = output_dir / f"{sample_name}_ics_summary.tsv"
        return tsv.is_file() and tsv.stat().st_size > 0
    tsv_files = list(output_dir.glob("*_ics_summary.tsv"))
    return bool(tsv_files and any(f.stat().st_size > 0 for f in tsv_files))


def _write_run_manifest(
    output_dir: Path,
    genome_sample: str,
    options: dict[str, Any],
    clusters: Sequence[PredictedCluster],
    notes: Sequence[str] = (),
    cassis: CassisBoundaries | None = None,
    flank_pfams: FlankPfamSearch | None = None,
) -> Path:
    """Write :data:`ICSBGC_RUN_MANIFEST` last, once every other output of the run exists.

    ``notes`` is what the run left out of its input (:attr:`GenomeData.notes`, T183), one sentence
    each; ``[]`` when it read every CDS feature. With ``cassis`` (T260) the manifest also records the
    antiSMASH output the anchor filter read (``antismash_cassis``, ``null`` when none was named) and
    the anchors ``cassis.pl`` was not run for (``skipped_anchors``, as ``boundaries/`` records them; since T321
    also those the sample's standalone CASSIS run delimited, whose run ``standalone_cassis`` names, ``null`` when
    none was named), and ``loci_by_boundary_method`` counts the loci per border producer. ``flank_biosynthetic_flags``
    (T309) records the search that flagged the flanking genes (:meth:`FlankPfamSearch.manifest`), ``null``
    when none ran (``--skip-cassis``, or no anchor).
    """
    delimited = sum(c.boundary_method != BOUNDARY_NOT_COMPUTED for c in clusters)
    by_method: dict[str, int] = {}
    for cluster in clusters:
        by_method[cluster.boundary_method] = by_method.get(cluster.boundary_method, 0) + 1
    manifest = {
        "tool": "icsbgc",
        "options": options,
        "summary_tsv": f"{genome_sample}_ics_summary.tsv",
        "summary_json": f"{genome_sample}_ics_summary.json",
        "anchor_method": anchor_method_label(),
        "loci": len(clusters),
        "loci_delimited": delimited,
        "loci_not_computed": len(clusters) - delimited,
        "loci_by_boundary_method": dict(sorted(by_method.items())),
        "antismash_cassis": cassis.antismash_cassis if cassis is not None else None,
        "standalone_cassis": cassis.standalone_cassis if cassis is not None else None,
        "skipped_anchors": list(cassis.skipped) if cassis is not None else [],
        "flank_biosynthetic_flags": flank_pfams.manifest() if flank_pfams is not None else None,
        "notes": list(notes),
    }
    path = output_dir / ICSBGC_RUN_MANIFEST
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    write_tool_record(output_dir, "icsbgc")  # T748: what this run's pre-flight verified, for the consolidation to record (the manifest is the run's last file)
    return path


def run_icsbgc(
    genome_folder: str | Path,
    output_dir: str | Path = "results/icsbgc",
    evalue_threshold: float = DEFAULT_EVALUE_THRESHOLD,
    reporter: PipelineReporter | None = None,
    log_file: Path | None = None,
    tool_idx: int = 1,
    total_tools: int = 1,
    *,
    skip_cassis: bool = False,
    cpus: int | None = None,
    meme_dir: str | Path | None = None,
    timeout_min: float | None = None,
    antismash_dir: str | Path | None = None,
    standalone_cassis_dir: str | Path | None = None,
    **kwargs: Any,
) -> Path:
    """Execute the ICS BGC mining pipeline on an input genome folder.

    ``timeout_min`` (``--timeout-min``; default ``TOOL_TIMEOUTS_MIN["icsbgc"]``) bounds all the
    cassis.pl runs of the sample together (T88).

    ``antismash_dir`` (``--antismash-dir``; named by ``funsuite bgc-mining``, the Snakemake rule and the
    web job when antiSMASH is part of the run, T260) is the sample's antiSMASH output: an anchor that is
    an antiSMASH core gene of a run with ``--cassis`` is not given to ``cassis.pl`` and takes antiSMASH's
    CASSIS borders (decision 35; :func:`delimit_anchors_with_cassis`). Not read with ``skip_cassis``.

    ``standalone_cassis_dir`` (``--standalone-cassis-dir``; named by ``funsuite bgc-mining`` and the web job after
    the run's standalone CASSIS, and by the Snakemake rule's ``cassis`` input, T321, decision 42) is the sample's
    standalone CASSIS output: an anchor that run already gave to ``cassis.pl`` with the same input and cut-offs is not
    run again, and its locus is read from that run's table. A named directory without a finished run raises. Not
    read with ``skip_cassis``.

    1. Reuses a complete earlier output only when its run manifest records the same mode and
       anchor cut-off (:func:`icsbgc_run_options`, T71); an output of the other mode is rerun.
    2. Performs pre-flight verification (zero network downloads).
    3. Parses genome contigs and annotations; a CDS with no single strand is skipped and noted
       (:attr:`GenomeData.notes`, T183), never read as forward.
    4. Detects PF05141 isocyanide synthase anchor genes (pyhmmer).
    5. Delimits every anchor with the upstream ``cassis.pl``
       (:func:`delimit_anchors_with_cassis`, ``boundaries/``) unless ``skip_cassis`` is set,
       in which case each locus is its anchor CDS with ``boundary_method = not_computed``.
    6. Flags the flanking genes of the delimited loci as upstream does, from its own Pfam-A search
       (:func:`flank_biosynthetic_pfams`, T309), never from the input annotation.
    7. Exports standard GenBank (.gbk), FASTA (.fna), GFF3, and summary files, then the run
       manifest (:data:`ICSBGC_RUN_MANIFEST`, with the ``notes`` of step 3).
    """
    genome_path = Path(genome_folder).expanduser().resolve()
    sample_out = resolve_tool_output_dir(
        genome_path, output_dir, "icsbgc", sample_name=kwargs.get("sample_name")
    )
    sample_name = sample_root_of(sample_out).name
    display_name = f"ICS-BGC ({sample_name})"
    seeded_dir = Path(antismash_dir).expanduser().resolve() if antismash_dir and not skip_cassis else None
    # T321: the sample's standalone CASSIS run, read before anything else: a named run that is missing or did not
    # finish stops icsbgc here, and is never replaced by a second cassis.pl run.
    standalone = (
        read_standalone_cassis_run(standalone_cassis_dir) if standalone_cassis_dir and not skip_cassis else None
    )
    options = icsbgc_run_options(
        skip_cassis=skip_cassis,
        evalue_threshold=evalue_threshold,
        antismash_reports=antismash_report_digests(seeded_dir) if seeded_dir is not None else None,
        standalone_cassis=standalone,
    )

    own_tool_lifecycle = False
    if log_file is None and reporter is not None:
        log_file = reporter.start_tool(BGC_MINING, tool_idx, total_tools, display_name)
        own_tool_lifecycle = True

    # Idempotent re-run guard: reuse a completed output of the same mode and cut-off only.
    if is_icsbgc_complete(sample_out, sample_name, options):
        if reporter and log_file:
            reporter.progress(
                f"Reused completed ICS-BGC output ({_describe_mode(options)}): {sample_out}",
                log_file=log_file,
            )
            if own_tool_lifecycle:
                reporter.complete_tool(
                    BGC_MINING,
                    tool_idx,
                    total_tools,
                    display_name,
                    details=str(sample_out),
                )
        return sample_out

    sample_out.mkdir(parents=True, exist_ok=True)
    prepare_icsbgc(reporter=None, skip_cassis=skip_cassis, meme_dir=meme_dir)

    if is_icsbgc_complete(sample_out):
        previous = load_icsbgc_manifest(sample_out)
        if reporter and log_file:
            reporter.progress(
                f"Not reusing the ICS-BGC output in {sample_out}: it was written with "
                f"{_describe_mode(previous.get('options') if previous else None)}, this run "
                f"asks for {_describe_mode(options)}",
                log_file=log_file,
            )
    _clear_previous_run(sample_out)

    assets = icsbgc_assets_dir()
    hmm_path = assets / "PF05141.hmm"

    genome_data = parse_genome_inputs(genome_path)

    if reporter and log_file:
        reporter.progress(
            f"Input: {len(genome_data.records)} contig(s), {len(genome_data.all_cds)} CDS features",
            log_file=log_file,
        )
        for note in genome_data.notes:
            reporter.progress(f"Note: {note}", log_file=log_file)
        reporter.progress(
            f"Scanning against {PF05141_ACCESSION} HMM (E <= {evalue_threshold})...",
            log_file=log_file,
        )

    hits = find_ics_anchors(
        genome_data, hmm_path=hmm_path, evalue_threshold=evalue_threshold
    )

    if not hits:
        # Header-only summary TSV and an empty JSON list.
        export_cluster_artifacts(clusters=[], genome_data=genome_data, output_dir=sample_out)
        _write_run_manifest(sample_out, genome_data.sample_name, options, [], genome_data.notes)
        if reporter and log_file:
            reporter.progress(
                "0 isocyanide synthase (ICS) anchor genes detected",
                log_file=log_file,
            )
            if own_tool_lifecycle:
                reporter.complete_tool(
                    BGC_MINING,
                    tool_idx,
                    total_tools,
                    display_name,
                    details=str(sample_out),
                )
        return sample_out

    if reporter and log_file:
        for h in hits:
            reporter.record(
                log_file,
                f"ICS anchor hit: locus_tag={h.cds.locus_tag}, protein_id={h.cds.protein_id}, "
                f"contig={h.cds.contig_id}, score={h.score:.1f}, evalue={h.evalue:.2e}",
            )

    anchors = list(dict.fromkeys(h.cds.locus_tag for h in hits))
    if skip_cassis:
        cassis = None
        note: str | None = "CASSIS boundary calling skipped (--skip-cassis)"
        if reporter and log_file:
            reporter.progress(
                f"Detected {len(hits)} ICS anchor gene(s); --skip-cassis: emitting anchor-only "
                f"loci (boundary_method={BOUNDARY_NOT_COMPUTED})",
                log_file=log_file,
            )
    else:
        note = None
        if reporter and log_file:
            flags = " ".join(f"{k}={v}" for k, v in ICSBGC_CASSIS_PARAMETERS.items())
            reporter.progress(
                f"Detected {len(hits)} ICS anchor gene(s); delimiting each with the upstream "
                f"cassis.pl ({flags}) in {CASSIS_WORK_DIR_NAME}/"
                + (
                    f", except the antiSMASH core genes antiSMASH's CASSIS already delimited ({seeded_dir})"
                    if seeded_dir is not None
                    else ""
                )
                + (
                    f", except the anchors the standalone CASSIS run already delimited ({standalone.directory})"
                    if standalone is not None
                    else ""
                ),
                log_file=log_file,
            )
        cassis = delimit_anchors_with_cassis(
            genome_path,
            anchors,
            sample_out / CASSIS_WORK_DIR_NAME,
            sample_name,
            cpus=cpus,
            meme_dir=meme_dir,
            reporter=reporter,
            log_file=log_file,
            time_limit=TimeLimit.start("icsbgc", timeout_min, tool=f"icsBGC cassis.pl ({sample_name})"),
            antismash_dir=seeded_dir,
            standalone_cassis=standalone,
        )

    clusters = predict_ics_clusters(genome_data, hits=hits, cassis=cassis, boundary_note=note)

    # Upstream's flanking-gene flags (T309): its own Pfam-A search, never the input annotation. A locus of
    # --skip-cassis is its anchor alone, so nothing is searched then.
    flank_pfams: FlankPfamSearch | None = None
    if not skip_cassis:
        pfam_hmm = antismash_pfam_hmm()
        if pfam_hmm is None:  # verified by the pre-flight; a database removed since then is not worked around
            raise RuntimeError(flank_pfam_problem() or "the antiSMASH Pfam-A.hmm is missing")
        flank_pfams = flank_biosynthetic_pfams(clusters, genome_data, load_biosynthetic_pfams(), pfam_hmm, cpus=cpus)
        if reporter and log_file:
            reporter.progress(
                f"Flanking-gene flags: {len(flank_pfams.hits)} of {flank_pfams.searched} flanking gene(s) carry a "
                f"biosynthetic Pfam (pfam_biosynthetic.txt; hmmsearch E <= {FLANK_PFAM_EVALUE:g} against {pfam_hmm}, "
                f"Z = {flank_pfams.z} proteins)",
                log_file=log_file,
            )

    export_cluster_artifacts(
        clusters=clusters,
        genome_data=genome_data,
        output_dir=sample_out,
        flank_pfams=flank_pfams,
    )
    _write_run_manifest(
        sample_out, genome_data.sample_name, options, clusters, genome_data.notes, cassis, flank_pfams
    )

    if reporter and log_file:
        for c in clusters:
            reporter.record(
                log_file,
                f"ICS locus: id={c.cluster_id}, contig={c.contig}, span={c.start + 1}-{c.end}, "
                f"anchors={','.join(c.anchor_locus_tags)}, anchor_method={c.method}, "
                f"boundary_method={c.boundary_method}, genes={len(c.cds_features)}"
                + (f", note={c.boundary_note}" if c.boundary_note else ""),
            )
        delimited = sum(c.boundary_method != BOUNDARY_NOT_COMPUTED for c in clusters)
        by_antismash = sum(c.boundary_method.startswith(ANTISMASH_CASSIS_METHOD_PREFIX) for c in clusters)
        reporter.progress(
            f"ICS-BGC: exported {len(clusters)} locus artifact(s): {delimited - by_antismash} delimited by "
            f"cassis.pl, {by_antismash} by antiSMASH's CASSIS, {len(clusters) - delimited} anchor-only "
            f"(boundary_method={BOUNDARY_NOT_COMPUTED})",
            log_file=log_file,
        )
        reporter.progress(
            f"Exported cluster artifacts to {sample_out}",
            log_file=log_file,
        )
        if own_tool_lifecycle:
            reporter.complete_tool(
                BGC_MINING,
                tool_idx,
                total_tools,
                display_name,
                details=str(sample_out),
            )

    return sample_out


#: ``discover_bgcs`` forwards every CLI option to every tool; these are the icsbgc ones.
_ICSBGC_KWARG_MAP: dict[str, str] = {
    "evalue_threshold": "evalue_threshold",
    "evalue": "evalue_threshold",
    "icsbgc_evalue": "evalue_threshold",
    "skip_cassis": "skip_cassis",
    "icsbgc_skip_cassis": "skip_cassis",
    "meme_dir": "meme_dir",
    "meme_bin_dir": "meme_dir",
    "cassis_meme_bin_dir": "meme_dir",
    "icsbgc_meme_bin_dir": "meme_dir",
    "cpus": "cpus",
    "sample_name": "sample_name",
    "timeout_min": "timeout_min",
    # The sample's antiSMASH output (T260): `discover_bgcs` names it when antiSMASH is in the run.
    "antismash_dir": "antismash_dir",
    # The sample's standalone CASSIS output (T321): `discover_bgcs` names it after the run's CASSIS tool.
    "standalone_cassis_dir": "standalone_cassis_dir",
}


def icsbgc_options_from_kwargs(kwargs: dict[str, Any]) -> dict[str, Any]:
    """Pick the icsbgc options out of the mixed keyword arguments of ``discover_bgcs``."""
    options: dict[str, Any] = {}
    for key, target in _ICSBGC_KWARG_MAP.items():
        if key in kwargs and kwargs[key] is not None:
            options[target] = kwargs[key]
    return options


class ICSBGCTool(BaseTool):
    """BGC Mining tool wrapper: PF05141 anchor scan + cassis.pl borders for ICS BGCs (Fungal_ICSBGCs)."""

    name = "icsbgc"
    step = BGC_MINING
    step_name = "BGC Identification"
    description = (
        "Anchor-gene scan for isocyanide synthases (PF05141, pyhmmer) with cluster "
        "boundaries from the upstream cassis.pl run once per anchor, as Fungal_ICSBGCs does"
    )

    def check_dependencies(self) -> bool:
        missing = verify_icsbgc_dependencies()
        if missing:
            raise RuntimeError(
                "ICS BGC tool dependencies or assets are missing:\n  - "
                + "\n  - ".join(missing)
            )
        return True

    def bootstrap(self, reporter: PipelineReporter | None = None) -> Any:
        return bootstrap_icsbgc(reporter=reporter)

    def prepare(self, reporter: PipelineReporter | None = None) -> None:
        prepare_icsbgc(reporter=reporter)

    run_options = frozenset(_ICSBGC_KWARG_MAP)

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
        return run_icsbgc(
            input_path,
            output_dir=output_dir,
            reporter=reporter,
            log_file=log_file,
            tool_idx=tool_idx,
            total_tools=total_tools,
            **icsbgc_options_from_kwargs(kwargs),
        )

    def is_complete(self, result_dir: str | Path) -> bool:
        return is_icsbgc_complete(Path(result_dir))


registry.register(ICSBGCTool())
