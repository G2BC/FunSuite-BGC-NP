"""The characterized references BGC Annotate's ``reference_homology`` annotator searches with DIAMOND (T270; spec
``docs/bgc_annotate.md`` §5, §9 and §17).

Four sources, one DIAMOND database each (clean provenance; a derived subset is never a database of its own), every
file pinned by size and sha256 and downloaded only by ``funsuite setup --tools refhits`` (:func:`bootstrap_refhits`)
into the asset root ``FUNSUITE_REFHITS_DIR`` (default ``third_party/refhits``):

* **MIBiG 5.0rc1** (a **pre-release**, flagged as such in every version string; board decision 58, U4; CC BY 4.0), the
  active entries of its JSON archive (``mibig_json_5.0rc1.tar.bz2``, which has no protein FASTA and no GenBank archive) whose
  taxon has Fungi (NCBI taxid 4751) in its lineage, read from the pinned NCBI Taxonomy (:mod:`funsuite_bgc_np.taxonomy`, the
  ``taxdump`` setup tool). An entry whose locus (accession.version and coordinates) is the one MIBiG 4.0 recorded takes its
  proteins from the 4.0 protein FASTA (Zenodo record 14835872, version 4.0.1, the pins of T264's gold set); the others are
  translated from their NCBI nuccore records (:mod:`funsuite_bgc_np.ncbi_nuccore`, fetched at setup only). Each protein
  carries its entry's gene-function categories and their evidence (every method of the gene-function schema is experimental:
  ``Activity assay``, ``Heterologous expression``, ``Knock-out``, ``Other in vivo study``). The content is pinned by the
  committed manifest ``resources/refhits/mibig_5.0rc1_fungi.tsv`` (per entry: its loci, protein count and the sha256 of its
  sorted protein sequences; ``build_mibig5_manifest.py`` writes it) and setup refuses any difference. Pending entries are left
  out; retired ones too until T439 indexes them as ``weak_similarity`` only (both counted in the manifest). The KnownClusterBlast
  route is another reference (antiSMASH's KnownClusterBlast data, all taxa: 4.0 here, 5.0rc1 since T536) and is not changed.
* **MITE 1.32** (Zenodo record 23469341, CC0 1.0): the protein of every active entry, its enzyme description, the
  tailoring reactions with their evidence codes (all but ``Inference from genomic data and chemical structure`` are
  experimental) and the organism's kingdom.
* **Swiss-Prot Fungi**, UniProtKB/Swiss-Prot release 2026_03 (CC BY 4.0), the fungal taxonomic division: every
  reviewed fungal entry with its function (``FUNCTION``), its EC numbers and its experimental evidence **read per claim**
  (T445, :mod:`funsuite_bgc_np.refhits_claims`): the entry's stored ``experimental`` is True only when a FUNCTION sentence of the
  category ``activity`` or a CATALYTIC ACTIVITY line carries ``ECO:0000269``; cluster membership, phenotype and localisation
  claims with experimental evidence are kept as ``experimental_claims``. Since T468 (board decision 61) the annotator reads these
  keys to tell the E1 *level* (any experimentally evidenced claim) from the *function that transfers* (an activity), when the rows
  are made, so this file stays what it was. Since T490 each EC number
  also carries its own evidence codes (``ec_evidence``, ``ec_experimental``: the experimental ECs are those with
  ``ECO:0000269`` on their CATALYTIC ACTIVITY line or their description tag) and the entry's KEGG Orthology cross-references
  (``kegg_ko``: UniProt wrote ``DR   KO;`` lines through release 2020_05 and none from 2020_06 on, so the pinned 2026_03
  file gives every entry an empty list; the manifest counts them). The division file is replaced
  at every UniProt release, so when the current release is no longer 2026_03 the same entries are read from that release's
  archive (``previous_releases``), and the database built from them is checked against the sha256 of the one built from
  the division file. Every row of the table records the version of the claim patterns it was read with, so that sha256 holds
  for one builder version and one patterns version: the pin says which (``ReferenceSource.built_with``), a test fails when
  either moves without it, and setup then stops before it streams the archive.
* **FunBGCs** (the Matsuda group's manually curated fungal BGCs), the protein table ``funbgcex/data/proteins.csv`` of
  the FunBGCeX repository at a pinned commit, under that repository's MIT licence (``LICENSE``, Yudai Matsuda): each
  protein with its curated name, organism, FBGC/FPROT entry and metabolite. FunBGCs records no per-protein evidence, so
  no FunBGCs reference is ``experimental``.

Each source becomes ``<db>.faa`` (the proteins, named by reference id), ``<db>.refs.tsv`` (the reference metadata,
``<ref id>\\t<json>``) and ``<db>.dmnd``. **Benchmark mode** (spec §5 rule 5, §10): setup also builds
``<db>_benchmark.faa`` / ``.dmnd`` without the proteins of the gold set's leakage list (``resources/refhits/leakage.tsv``,
a copy of ``tests/fixtures/annotation/gold/leakage.tsv`` that a test keeps equal) and their >= 95 % identity
neighbours (a DIAMOND search of the leakage proteins against each database); ``benchmark_excluded.tsv`` names each
protein left out and why. ``manifest.json`` records every pin, count and checksum. A run only verifies
(:func:`check_refhits_health`) and searches (:class:`ReferenceSearch`): nothing is downloaded or built at run time.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import tarfile
import tempfile
import time
import urllib.request
import zipfile
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cache
from importlib import resources
from pathlib import Path
from typing import Any, BinaryIO

from . import ncbi_nuccore
from . import refhits_claims as claims_mod
from .annotation_contract import NoUsableTranslation, normalize_translation, sequence_key
from .defaults import available_cpus
from .mibig_blast import MIBIG_BLAST_ENV_FILE, MIBIG_BLAST_ENV_NAME, MIBIG_BLAST_ENV_VAR, diamond_build_problem, resolve_binary
from .reporting import PipelineReporter, TimeLimit, run_process
from .taxonomy import Taxonomy, TaxonomyError
from .tool_assets import asset_root_hint, tool_asset_root
from .tool_envs import env_bin_dir, unset_variable_note

#: The ``funsuite setup`` tool, the pre-flight's name and the asset root's key (``FUNSUITE_REFHITS_DIR``).
TOOL = "refhits"
#: Where ``funsuite refhits`` writes in a sample's results tree when it is given a sample.
REFHITS_DIR = "refhits"
#: The version of the parsing and building rules below: in the manifest and the annotator's cache key, so a change
#: rebuilds the databases (the pre-flight asks for it) and annotates every protein again.
BUILDER_VERSION = "4"  # 4 (T491): the fungal MIBiG 5.0rc1 set; 3 (T490): per-EC evidence, KEGG Orthology cross-references and the taxon scope; 2 (T445): claim-level evidence
USER_AGENT = "FunSuite-BGC-NP"
SETUP_HINT = f"Run 'funsuite setup --tools {TOOL}' (nothing is downloaded or built at run time)."
MANIFEST_FILE = "manifest.json"
BENCHMARK_EXCLUDED_FILE = "benchmark_excluded.tsv"
LEAKAGE_FILE = "leakage.tsv"
#: The suffix of a benchmark database (``<db>_benchmark``).
BENCHMARK_SUFFIX = "_benchmark"
#: The identity at which a reference is a neighbour of a leakage protein (spec §5 rule 5), in percent as DIAMOND writes it.
BENCHMARK_NEIGHBOUR_MIN_PIDENT = 95.0
#: NCBI taxid of Fungi (the scope of the reference proteins: board decision 58, U4 and U5).
FUNGI_TAXID = 4751
#: The taxonomic scope of the reference sets (T490, T491; any change is a data bump, so the builder version moves with it).
#: ``swissprot``: UniProt's fungal taxonomic division, read whole (never narrowed to Ascomycota: U5). ``mibig``: the NCBI
#: taxids a MIBiG 5 entry's taxon must have in its lineage (T491, U4): the fungal MIBiG 5.0rc1 reference set. MITE and FunBGCs
#: are not narrowed (:data:`TAXON_SCOPE_RECORD` says so).
REFERENCE_TAXON_SCOPE: Mapping[str, Any] = {"swissprot": "fungi_division", "mibig": [FUNGI_TAXID]}
#: What the manifest and the annotator's tool run say about each database's taxonomic scope, by source key.
TAXON_SCOPE_RECORD: Mapping[str, str] = {
    "swissprot_fungi": f"Fungi (UniProtKB taxonomic division; NCBI taxid {FUNGI_TAXID})",
    "mibig": (
        f"Fungi (NCBI taxid {FUNGI_TAXID} in the lineage of the entry's taxon, NCBI Taxonomy as the taxdump step pins it); "
        "the active entries of MIBiG 5.0rc1, a pre-release"
    ),
    "mite": "every taxon of MITE 1.32; taxon_is_fungal flags the fungal entries",
    "funbgcs": "the fungal collection FunBGCs (no taxonomic filter applied)",
}

# --------------------------------------------------------------------------------------------------------------------
# DIAMOND: the search options of the card (verified in DIAMOND 2.2.8's `diamond help`, its wiki "3. Command line
# options", read 2026-10-20) and the tabular columns read.

#: The targets DIAMOND keeps per query and database in production (``--max-target-seqs``): the most a ``ref_hit`` table of a run
#: holds for one protein and database. A hold-out may search deeper (:func:`search_options`) and still keeps this many rows.
DEFAULT_SEARCH_DEPTH = 25
#: ``--max-target-seqs 0`` is DIAMOND's "report all targets for which alignments were found" (its wiki): a search that no table
#: of can be full. The value of the option ``--reference-search-depth all``.
ALL_TARGETS = 0
#: ``--ultra-sensitive``: DIAMOND's most sensitive mode; ``--evalue 1e-5``; at most 25 targets per query and database
#: (:data:`DEFAULT_SEARCH_DEPTH`); one HSP per target (DIAMOND's default, written out); the alignment covers at least half of the
#: query and half of the target (``--query-cover`` / ``--subject-cover`` are percentages).
SEARCH_OPTIONS: tuple[str, ...] = (
    "--ultra-sensitive",
    "--evalue",
    "1e-5",
    "--max-target-seqs",
    str(DEFAULT_SEARCH_DEPTH),
    "--max-hsps",
    "1",
    "--query-cover",
    "50",
    "--subject-cover",
    "50",
)


def check_search_depth(value: Any) -> int:
    """The depth of a search as DIAMOND's ``--max-target-seqs`` (an integer of at least :data:`DEFAULT_SEARCH_DEPTH`, or
    :data:`ALL_TARGETS` for the word ``all`` and for ``0``): a digit string is read as the number, anything else (a boolean, a fraction,
    a depth below production's) is a ``ValueError`` that says what is asked."""
    if isinstance(value, bool):
        raise ValueError(f"a search depth is a whole number of at least {DEFAULT_SEARCH_DEPTH}, or 'all', not {value!r}")
    if isinstance(value, str):
        word = value.strip().lower()
        if word == "all":
            return ALL_TARGETS
        if not (word.isascii() and word.isdigit()):
            raise ValueError(f"a search depth is a whole number of at least {DEFAULT_SEARCH_DEPTH}, or 'all', not {value!r}")
        value = int(word)
    if not isinstance(value, int):
        raise ValueError(f"a search depth is a whole number of at least {DEFAULT_SEARCH_DEPTH}, or 'all', not {value!r}")
    if value != ALL_TARGETS and value < DEFAULT_SEARCH_DEPTH:
        raise ValueError(f"a search depth below production's {DEFAULT_SEARCH_DEPTH} would lose rows production has: {value} (or 'all')")
    return value


def search_options(depth: int = DEFAULT_SEARCH_DEPTH) -> tuple[str, ...]:
    """:data:`SEARCH_OPTIONS` with ``--max-target-seqs`` at ``depth`` (:func:`check_search_depth`). The default is the constant, whole:
    the options of production, and so its cache key, are what they were."""
    depth = check_search_depth(depth)
    return tuple(
        str(depth) if index > 0 and SEARCH_OPTIONS[index - 1] == "--max-target-seqs" else option
        for index, option in enumerate(SEARCH_OPTIONS)
    )


#: The neighbour search of benchmark mode: the same options, every target (``--max-target-seqs 0``: "report all
#: targets for which alignments were found", DIAMOND's wiki).
NEIGHBOUR_OPTIONS: tuple[str, ...] = search_options(ALL_TARGETS)
DIAMOND_COLUMNS: tuple[str, ...] = (
    "qseqid",
    "sseqid",
    "pident",
    "length",
    "qlen",
    "slen",
    "qstart",
    "qend",
    "sstart",
    "send",
    "evalue",
    "bitscore",
    "qcovhsp",
    "scovhsp",
)
_INT_COLUMNS = ("length", "qlen", "slen", "qstart", "qend", "sstart", "send")
_FLOAT_COLUMNS = ("pident", "evalue", "bitscore", "qcovhsp", "scovhsp")


# --------------------------------------------------------------------------------------------------------------------
# The sources


@dataclass(frozen=True)
class PinnedFile:
    """One downloaded file: its name in the build, its URL, size and sha256."""

    name: str
    url: str
    size: int
    sha256: str


@dataclass(frozen=True)
class ReferenceSource:
    """One characterized-reference source: one DIAMOND database (``key``, the ``db_name`` of its rows)."""

    key: str
    title: str
    release: str
    licence: str
    citation: str
    files: tuple[PinnedFile, ...]
    #: The sha256 of the ``<db>.faa`` and ``<db>.refs.tsv`` this builder makes from the files: checked when the files
    #: come from another route (Swiss-Prot's release archive).
    built_sha256: Mapping[str, str] = field(default_factory=dict)
    #: What ``built_sha256`` was computed with (``builder_version``, ``claim_patterns_version``). A row of the table
    #: records the version of the claim patterns it was read with, so the checksum holds for one builder version and one
    #: patterns version: when either moves, the checksum is computed again (:func:`built_pin_staleness`; a test fails
    #: until it is).
    built_with: Mapping[str, str] = field(default_factory=dict)


_MIBIG_ZENODO = "https://zenodo.org/records/14835872/files"
#: MIBiG 5.0rc1 is a release candidate, the newest MIBiG 5 file when the pin was set (2026-10-28; the server lists only the
#: JSON archive for it, Last-Modified 2026-09-21). The latest-release rule applies: it is used and every version string says it
#: is a pre-release. Re-pin to 5.0 final when it is published (a data bump: the builder version moves with it).
MIBIG_RELEASE = "5.0rc1"
MIBIG_RELEASE_LABEL = f"{MIBIG_RELEASE} (pre-release)"
MIBIG_JSON_5 = PinnedFile(
    "mibig_json_5.0rc1.tar.bz2",
    "https://dl.secondarymetabolites.org/mibig/mibig_json_5.0rc1.tar.bz2",
    701537,  # md5 6fac5c0887854baca0f459b3e922a3bf (the server's ETag is not an md5), measured 2026-10-28
    "a808260291d8c7f2b097a2facbd085615cea6db17996eac656306c80bc2316fc",
)
#: The 4.0 JSON (which loci each entry had) and protein FASTA (the proteins of the entries whose locus did not change): the
#: pins of T264's gold set, which a test keeps equal.
MIBIG_JSON_4 = PinnedFile(
    "mibig_json_4.0.tar.gz",
    f"{_MIBIG_ZENODO}/mibig_json_4.0.tar.gz?download=1",
    10004480,
    "d02a387c7d62f8e54d7bcdc03984301e513ce56c1782ecbc9ce957a76039444f",
)
MIBIG_FASTA_4 = PinnedFile(
    "mibig_prot_seqs_4.0.fasta",
    f"{_MIBIG_ZENODO}/mibig_prot_seqs_4.0.fasta?download=1",
    31833799,
    "4b196343ed82d49f2b8f3babe89d512b92f0e026040fa50b15eeb97950717e8b",
)
MIBIG = ReferenceSource(
    key="mibig",
    title="MIBiG",
    release=MIBIG_RELEASE_LABEL,
    licence=(
        "CC BY 4.0 (MIBiG's licence for its data, Zenodo record 14835872 metadata and the MIBiG site footer for 4.0; the 5.0rc1 "
        "archive states none of its own: to be confirmed when 5.0 final is published). Proteins translated from NCBI nuccore "
        "records: NCBI places no restriction on the data, the submitters of the original data may claim rights"
    ),
    citation=(
        "Zdouc et al. 2025, Nucleic Acids Res. 53:D678-D690, doi:10.1093/nar/gkae1115 (MIBiG 4.0); MIBiG 5.0rc1 "
        "(https://mibig.secondarymetabolites.org, release candidate of 2026-09-21); MIBiG 4.0.1 Zenodo doi:10.5281/zenodo.14835872"
    ),
    files=(MIBIG_JSON_5, MIBIG_JSON_4, MIBIG_FASTA_4),
)
MITE = ReferenceSource(
    key="mite",
    title="MITE",
    release="1.32",
    licence="CC0 1.0 (Zenodo record 23469341 metadata; LICENSE and README of mite-standard/mite_data)",
    citation="Zdouc et al. 2025, Nucleic Acids Res., doi:10.1093/nar/gkaf969; Zenodo doi:10.5281/zenodo.23469341 (release 1.32)",
    files=(
        PinnedFile(
            "mite_data-1.32.zip",
            "https://zenodo.org/api/records/23469341/files/mite-standard/mite_data-1.32.zip/content",
            1463480,
            "7426f4a0ed7f4c04b6ace2f830a43fb526c07f80f60dd9e1720d59787a072684",
        ),
    ),
)
SWISSPROT_RELEASE = "2026_03"
#: The release archive the Swiss-Prot entries are read from once the division file of the current release has moved on
#: (``uniprot_sprot.dat.gz`` is its first member; checked on release 2026_02's archive).
SWISSPROT_ARCHIVE_URL = (
    "https://ftp.uniprot.org/pub/databases/uniprot/previous_releases/release-{release}/knowledgebase/"
    "uniprot_sprot-only{release}.tar.gz"
)
SWISSPROT_ARCHIVE_MEMBER = "uniprot_sprot.dat.gz"
#: What is streamed from the release archive before its first member has been read (release 2026_03, measured 2026-12-08).
SWISSPROT_ARCHIVE_STREAMED_MB = 700
SWISSPROT_FUNGI = ReferenceSource(
    key="swissprot_fungi",
    title="Swiss-Prot Fungi",
    release=SWISSPROT_RELEASE,
    licence="CC BY 4.0 (https://ftp.uniprot.org/pub/databases/uniprot/LICENSE; the entries' copyright lines)",
    citation="The UniProt Consortium, UniProt: the Universal Protein Knowledgebase in 2025, Nucleic Acids Res. 53:D609-D617, doi:10.1093/nar/gkae1010",
    files=(
        PinnedFile(
            "uniprot_sprot_fungi.dat.gz",
            "https://ftp.uniprot.org/pub/databases/uniprot/current_release/knowledgebase/taxonomic_divisions/"
            "uniprot_sprot_fungi.dat.gz",
            62662468,
            "f48c375043e2fd0aeab3003ec23fe41c42b3f6a7d5fc00d091f62f6cff0c481f",
        ),
    ),
    built_sha256={
        "faa": "6f19c51b44a7d1fd9d34d4bc578c0bd2cf2ec744c2064bb30722408d9eadbf03",
        "refs": "67ba1f715dd791a5c99118cf215502d9265a6f0100f18e1f95177ccb81edc7b7",  # built from the release archive on 2026-12-08; with claim patterns 1.0.0 the same builder gave 234e9de4...
    },
    built_with={"builder_version": "4", "claim_patterns_version": "1.1.0"},
)
FUNBGCS_COMMIT = "654b43f3058b0a260edbc4f9ec5766bc11d1a531"
FUNBGCS = ReferenceSource(
    key="funbgcs",
    title="FunBGCs",
    release=f"2026-10-02+{FUNBGCS_COMMIT[:7]}",
    licence="MIT (LICENSE of ydmatsd/funbgcex, Copyright (c) 2025 Yudai Matsuda; the data repository ydmatsd/funbgcex-data is MIT too)",
    citation="Tang and Matsuda 2024, Nat. Commun. 15:4312, doi:10.1038/s41467-024-48771-7 (FunBGCs and FunBGCeX)",
    files=(
        PinnedFile(
            "proteins.csv",
            f"https://raw.githubusercontent.com/ydmatsd/funbgcex/{FUNBGCS_COMMIT}/funbgcex/data/proteins.csv",
            5394776,
            "5e64a5e1df6133ec80079ae65ee2cb6aefa2269bb10fa42497e00d0766141851",
        ),
        PinnedFile(
            "LICENSE",
            f"https://raw.githubusercontent.com/ydmatsd/funbgcex/{FUNBGCS_COMMIT}/LICENSE",
            1070,
            "e401915ae2d54832f19e90d7863ce3f205d05c1f846917a2d7d2899448da0e9a",
        ),
    ),
)
#: The four sources, in the order the databases are searched and their rows are written.
SOURCES: tuple[ReferenceSource, ...] = (MIBIG, MITE, SWISSPROT_FUNGI, FUNBGCS)
SOURCE_BY_KEY: dict[str, ReferenceSource] = {source.key: source for source in SOURCES}


@dataclass(frozen=True)
class Reference:
    """One protein of a reference database: its id in the database, its normalized sequence, its metadata (the keys
    of :data:`METADATA_KEYS`) and the accessions the leakage list may name it by."""

    ref_id: str
    sequence: str
    meta: Mapping[str, Any]
    accessions: tuple[str, ...] = ()


#: The metadata every reference carries (``None`` / ``[]`` where its source records nothing), the keys a ``ref_hit``
#: row's qualifiers copy (spec §17). ``experimental`` is what the SOURCE'S PARSER found: an experimental record of the
#: reference's own activity (MIBiG: a gene function with evidence; MITE: a reaction evidence code other than inference;
#: Swiss-Prot since T445: an experimentally evidenced ``activity`` claim or CATALYTIC ACTIVITY line). The ROWS of
#: ``reference_homology`` do not copy it for Swiss-Prot: since T468 (board decision 61) they carry the E1 level flag
#: (``experimental``: any experimental evidence of the function) and the function flag (``experimental_activity``: a shown
#: activity), both made from the keys below and ``TOOL_DEFAULTS["bgc_annotate"]`` when the rows are read, so a change of what
#: counts needs no rebuild (``bgc_annotate/refhits.py``, :func:`reference_evidence`). ``experimental_claims`` (Swiss-Prot
#: only, ``None`` for the sources that are not read per claim) lists the claim categories with experimental evidence, and
#: ``activity_claims`` the evidencing activity claims. ``ec_evidence`` (T490; Swiss-Prot only, ``None`` for the other
#: sources, which record no evidence per EC number) maps each EC number of the entry to the ``ECO`` codes written on it,
#: ``ec_experimental`` lists the ECs with ``ECO:0000269`` on their CATALYTIC ACTIVITY line or description tag (a per-EC
#: reading that leaves the entry's ``experimental`` as T445 made it) and ``kegg_ko`` the KEGG Orthology ids of the entry's
#: ``DR   KO;`` cross-references.
METADATA_KEYS: tuple[str, ...] = (
    "database",
    "release",
    "reference_id",
    "accession",
    "name",
    "function",
    "ec",
    "ec_evidence",
    "ec_experimental",
    "kegg_ko",
    "organism",
    "taxon_id",
    "taxon_is_fungal",
    "experimental",
    "experimental_basis",
    "experimental_claims",
    "activity_claims",
    "mibig_accession",
    "mibig_category",
    "mite_accession",
    "mite_reaction",
    "source_details",
)


def _meta(source: ReferenceSource, ref_id: str, **values: Any) -> dict[str, Any]:
    unknown = set(values) - set(METADATA_KEYS)
    if unknown:
        raise ValueError(f"unknown reference metadata {sorted(unknown)}")
    meta: dict[str, Any] = {key: None for key in METADATA_KEYS}
    meta.update({"ec": [], "experimental_basis": [], "mibig_category": [], "mite_reaction": [], "source_details": {}})
    meta.update(values)
    meta["database"], meta["release"], meta["reference_id"] = source.title, source.release, ref_id
    if not isinstance(meta["experimental"], bool):
        raise ValueError(f"{ref_id}: 'experimental' is a boolean")
    return meta


def _bare(accession: str | None) -> str:
    return (accession or "").strip().split(".")[0]


@dataclass
class ParseStats:
    """What a parser read and left out, for the manifest."""

    records: int = 0
    kept: int = 0
    left_out: dict[str, int] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    #: What a source records beyond the counts above (MIBiG: the entries by status, the proteins by route, the taxonomy and the
    #: content manifest it was checked against); left out of the manifest when empty, so the other sources' records are unchanged.
    details: dict[str, Any] = field(default_factory=dict)

    def leave_out(self, reason: str, count: int = 1) -> None:
        self.left_out[reason] = self.left_out.get(reason, 0) + count

    def as_dict(self) -> dict[str, Any]:
        record: dict[str, Any] = {"records": self.records, "kept": self.kept, "left_out": dict(sorted(self.left_out.items())), "notes": list(self.notes)}
        if self.details:
            record["details"] = self.details
        return record


def _usable(sequence: str, stats: ParseStats) -> str | None:
    try:
        sequence_key(sequence)
    except NoUsableTranslation as exc:
        stats.leave_out(f"no usable sequence ({exc})")
        return None
    return normalize_translation(sequence)


def _dedupe(references: Iterable[Reference], stats: ParseStats, source: ReferenceSource) -> list[Reference]:
    """One reference per id, sorted by id: a repeated id with the same sequence is kept once (its metadata merged
    by the parser beforehand), one with another sequence is a build error."""
    by_id: dict[str, Reference] = {}
    for reference in references:
        seen = by_id.get(reference.ref_id)
        if seen is None:
            by_id[reference.ref_id] = reference
        elif seen.sequence == reference.sequence:
            stats.leave_out("repeated record of the same protein")
        else:
            raise ValueError(f"{source.title}: two records named {reference.ref_id} hold different sequences")
    kept = [by_id[key] for key in sorted(by_id)]
    stats.kept = len(kept)
    return kept


# ---- MIBiG

#: The methods of the pinned MIBiG gene-function schema (``mibig-secmet/schema`` 1af03a0, ``gene/function.json``): all
#: four are experimental.
MIBIG_EVIDENCE_METHODS: frozenset[str] = frozenset(
    {"Activity assay", "Heterologous expression", "Knock-out", "Other in vivo study"}
)


def _is_fungal_lineage(lineage: str) -> bool:
    return "Fungi" in [part.strip(" .") for part in lineage.split(";")]


def _tar_members(path: Path, suffix: str) -> Iterator[tuple[str, bytes]]:
    """``(name, bytes)`` of every regular member of ``path`` whose name ends with ``suffix``; nothing is extracted to
    disk (the archive is data, never unpacked)."""
    with tarfile.open(path, mode="r:*") as archive:
        for member in archive:
            if member.isfile() and member.name.endswith(suffix):
                handle = archive.extractfile(member)
                if handle is not None:
                    yield member.name, handle.read()


def _read_fasta(text: Iterable[str]) -> Iterator[tuple[str, str]]:
    header: str | None = None
    chunks: list[str] = []
    for line in text:
        line = line.rstrip("\n").rstrip("\r")
        if line.startswith(">"):
            if header is not None:
                yield header, "".join(chunks)
            header, chunks = line[1:], []
        elif header is not None and line.strip():
            chunks.append(line.strip())
    if header is not None:
        yield header, "".join(chunks)


#: How a MIBiG reference's ``experimental_basis`` words one evidence method of its gene function (T468: the annotator reads the
#: methods back from it, so the builder and the reader share this one string).
MIBIG_EVIDENCE_PREFIX = "MIBiG gene function evidence: "


def mibig_methods(meta: Mapping[str, Any]) -> list[str]:
    """The evidence methods of a MIBiG reference's gene function, read back from its ``experimental_basis`` (T468)."""
    return [str(item).removeprefix(MIBIG_EVIDENCE_PREFIX) for item in meta.get("experimental_basis") or () if str(item).startswith(MIBIG_EVIDENCE_PREFIX)]


def _mibig_function(annotation: Mapping[str, Any]) -> tuple[list[str], list[str], list[str]]:
    """``(categories, statements, evidence methods)`` of a MIBiG gene annotation."""
    categories: list[str] = []
    statements: list[str] = []
    methods: list[str] = []
    for entry in annotation.get("functions") or []:
        function = entry.get("function")
        name, details = (function.get("name", ""), function.get("details", "")) if isinstance(function, dict) else (str(function), "")
        if name and name not in categories:
            categories.append(name)
        statement = f"{name}: {details}" if details else name
        if statement and statement not in statements:
            statements.append(statement)
        for evidence in entry.get("evidence") or []:
            method = (evidence or {}).get("method")
            if method and method not in methods:
                methods.append(method)
    return categories, statements, sorted(methods)



#: The committed content manifest of the fungal MIBiG 5.0rc1 set (package data, written by ``build_mibig5_manifest.py``).
MIBIG_CONTENT_FILE = "mibig_5.0rc1_fungi.tsv"
MIBIG_CONTENT_COLUMNS: tuple[str, ...] = ("entry", "entry_version", "loci", "record", "protein_source", "protein_count", "proteins_sha256")
#: Where an entry's proteins came from (``MibigEntry.protein_source``).
SOURCE_FASTA_4 = "mibig_4.0_fasta"
SOURCE_NUCCORE = "ncbi_nuccore"
#: MIBiG's ``0..0`` locus is "no coordinates given": the whole record.
Locus = tuple[str, int, int]


class MibigContentMismatch(RuntimeError):
    """The entries a build made are not the ones the committed content manifest pins (a source moved, or the taxonomy differs)."""


def mibig_content_path() -> Path:
    return Path(str(resources.files("funsuite_bgc_np") / "resources" / "refhits" / MIBIG_CONTENT_FILE))


@cache
def _sha256_of(path: str) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def mibig_content_sha256() -> str:
    """The sha256 of the committed content manifest: a build records it and the pre-flight compares it."""
    return _sha256_of(str(mibig_content_path()))


def pinned_taxonomy_sha256() -> str:
    """The sha256 of the NCBI taxdump archive the package pins (the ``taxdump`` setup tool's): the MIBiG scope is resolved with
    it, so a build made with another taxonomy is not this package's. Imported here because ``taxdump_db`` imports this module."""
    from .taxdump_db import ARCHIVE

    return ARCHIVE.sha256


@dataclass(frozen=True)
class MibigEntry:
    """One entry of the fungal MIBiG set as the content manifest pins it: its 5.0rc1 version, its loci as the 5.0rc1 JSON names
    them, where its proteins came from (``record``: the accession.version of each NCBI record the proteins were translated
    from, empty for the 4.0 FASTA) and the proteins' normalized sequences."""

    accession: str
    version: str
    loci: tuple[Locus, ...]
    protein_source: str
    record: tuple[str, ...]
    sequences: tuple[str, ...]

    @property
    def proteins_sha256(self) -> str:
        """The sha256 of the UTF-8 sequences sorted and joined by a newline (no trailing newline)."""
        return hashlib.sha256("\n".join(sorted(self.sequences)).encode("utf-8")).hexdigest()

    def row(self) -> dict[str, str]:
        return {
            "entry": self.accession,
            "entry_version": self.version,
            "loci": ";".join(f"{accession}:{start}-{end}" for accession, start, end in self.loci),
            "record": ";".join(self.record) or "-",
            "protein_source": self.protein_source,
            "protein_count": str(len(self.sequences)),
            "proteins_sha256": self.proteins_sha256,
        }


@dataclass
class MibigSelection:
    """The fungal MIBiG 5 reference proteins, what was left out and the entries as the content manifest pins them."""

    references: list[Reference]
    stats: ParseStats
    entries: list[MibigEntry]


def content_manifest_text(entries: Sequence[MibigEntry]) -> str:
    """The text of the content manifest of ``entries``: a header and one tab-separated line per entry, sorted by accession."""
    rows = [dict(zip(MIBIG_CONTENT_COLUMNS, MIBIG_CONTENT_COLUMNS, strict=True))] + [e.row() for e in sorted(entries, key=lambda e: e.accession)]
    return "".join("\t".join(row[column] for column in MIBIG_CONTENT_COLUMNS) + "\n" for row in rows)


def read_content_manifest(path: Path) -> list[dict[str, str]]:
    with Path(path).open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if tuple(reader.fieldnames or ()) != MIBIG_CONTENT_COLUMNS:
            raise ValueError(f"{Path(path).name} does not have the columns {', '.join(MIBIG_CONTENT_COLUMNS)}")
        return list(reader)


def content_differences(entries: Sequence[MibigEntry], committed: Sequence[Mapping[str, str]]) -> list[str]:
    """How the entries a build made differ from the committed content manifest (empty: they are what it pins)."""
    built = {entry.accession: entry.row() for entry in entries}
    pinned = {row["entry"]: dict(row) for row in committed}
    problems = [f"{accession}: built, not in the content manifest" for accession in sorted(set(built) - set(pinned))]
    problems += [f"{accession}: in the content manifest, not built" for accession in sorted(set(pinned) - set(built))]
    for accession in sorted(set(built) & set(pinned)):
        changed = [column for column in MIBIG_CONTENT_COLUMNS if built[accession][column] != pinned[accession].get(column)]
        if changed:
            problems.append(f"{accession}: {', '.join(changed)} differ{'s' if len(changed) == 1 else ''}")
    return problems


def _loci_of(entry: Mapping[str, Any]) -> tuple[Locus, ...]:
    out = []
    for locus in entry.get("loci") or []:
        location = locus.get("location") or {}
        out.append((str(locus["accession"]), int(location.get("from", 0)), int(location.get("to", 0))))
    return tuple(out)


def _locus_span(start: int, end: int) -> tuple[int | None, int | None]:
    """``(seq_start, seq_stop)`` of a MIBiG locus, ``(None, None)`` for the whole record: MIBiG writes ``0..0`` where it gave no
    coordinates, and a start of 0 beside an end (two entries of 5.0rc1) is the first base."""
    if start == 0 and end == 0:
        return None, None
    if end < 1 or start < 0 or end < max(start, 1):
        raise ValueError(f"MIBiG locus coordinates {start}..{end} are not a span of bases")
    return max(start, 1), end


def _in_scope(lineage_taxids: Iterable[int]) -> bool:
    taxids = set(lineage_taxids)
    return any(taxid in taxids for taxid in REFERENCE_TAXON_SCOPE["mibig"])


def _mibig_reference(
    entry: Mapping[str, Any], *, gene_id: str, protein_id: str, product: str | None, sequence: str, route: str
) -> Reference:
    """One protein of a MIBiG 5 entry with its gene function and evidence (the entry's gene annotation that the protein
    matches by gene id, protein id, then either without its version) and its entry's organism."""
    accession = entry["accession"]
    annotation = _matching_annotation(entry, gene_id, protein_id)
    categories, statements, methods = _mibig_function(annotation or {})
    taxonomy = entry.get("taxonomy") or {}
    ref_id = f"{accession}:{protein_id}"
    return Reference(
        ref_id,
        sequence,
        _meta(
            MIBIG,
            ref_id,
            accession=protein_id,
            name=(annotation or {}).get("product") or product or None,
            function="; ".join(statements) or None,
            organism=taxonomy.get("name"),
            taxon_id=str(taxonomy.get("ncbiTaxId")) if taxonomy.get("ncbiTaxId") is not None else None,
            taxon_is_fungal=True,
            experimental=bool(methods),
            experimental_basis=[f"{MIBIG_EVIDENCE_PREFIX}{method}" for method in methods],
            mibig_accession=accession,
            mibig_category=categories,
            source_details={
                "mibig_entry_version": str(entry.get("version", "")),
                "mibig_status": entry.get("status"),
                "protein_source": route,
                "gene_id": gene_id,
                "gene_name": (annotation or {}).get("name"),
                "compounds": [c.get("name", "") for c in entry.get("compounds") or []],
                "function_recorded_without_evidence": bool(categories) and not methods,
            },
        ),
        accessions=tuple(sorted({protein_id, gene_id})),
    )


def read_mibig(
    json5_tar: Path,
    json4_tar: Path,
    fasta4: Path,
    taxonomy: Taxonomy,
    fetch: Callable[[str, int | None, int | None], str] | None,
    pinned_records: Mapping[str, Sequence[str]] | None = None,
) -> MibigSelection:
    """The fungal reference proteins of MIBiG 5.0rc1 (T491, board decision 58 U4).

    Entry selection: status ``active`` and the entry's ``taxonomy.ncbiTaxId`` (merged taxids resolved) with Fungi in its lineage
    in ``taxonomy``; pending entries and retired ones are left out and counted (T439 will index the retired ones as
    ``weak_similarity`` only). Proteins: an entry whose loci (accession.version and coordinates, in order) equal MIBiG 4.0's takes
    them from the 4.0 FASTA; every other entry is translated from the NCBI records of its loci (``fetch(accession, start, stop)``
    returns the GenBank text; ``None`` is refused when an entry needs it) by :func:`ncbi_nuccore.locus_proteins`, which keeps only
    a CDS wholly inside the locus. The gene function and its evidence come from the 5.0rc1 JSON in both routes.

    Some 5.0rc1 entries name an accession with no version (NCBI serves the latest): ``pinned_records`` (entry -> the
    accession.version of each locus' record, as the content manifest records them) makes setup fetch that exact version again,
    so the references do not move when NCBI publishes a newer one; the maintainer script passes none and takes the latest."""
    stats = ParseStats()
    entries5: dict[str, dict[str, Any]] = {}
    for _name, data in _tar_members(json5_tar, ".json"):
        entry = json.loads(data)
        entries5[entry["accession"]] = entry
    entries4: dict[str, tuple[str, tuple[Locus, ...]]] = {}
    for _name, data in _tar_members(json4_tar, ".json"):
        entry = json.loads(data)
        entries4[entry["accession"]] = (str(entry.get("version", "")), _loci_of(entry))
    stats.records = len(entries5)

    status_counts: dict[str, int] = {}
    fungal_status_counts: dict[str, int] = {}
    selected: dict[str, dict[str, Any]] = {}
    for accession in sorted(entries5):
        entry = entries5[accession]
        status = str(entry.get("status"))
        status_counts[status] = status_counts.get(status, 0) + 1
        taxid = (entry.get("taxonomy") or {}).get("ncbiTaxId")
        lineage = taxonomy.lineage(taxid) if taxid is not None else None
        if lineage is None or not lineage.found:
            stats.leave_out(f"entry of a taxon the pinned NCBI Taxonomy does not resolve ({status})")
            continue
        if not _in_scope(node.taxid for node in lineage.nodes):
            stats.leave_out(f"entry of a taxon outside Fungi ({status})")
            continue
        fungal_status_counts[status] = fungal_status_counts.get(status, 0) + 1
        if status == "active":
            selected[accession] = entry
        elif status == "retired":
            stats.leave_out("fungal entry retired in MIBiG 5.0rc1 (not indexed)")
        else:
            stats.leave_out(f"fungal entry {status} in MIBiG 5.0rc1")

    unchanged = {a for a, entry in selected.items() if a in entries4 and entries4[a][1] == _loci_of(entry)}
    references: list[Reference] = []
    from_fasta = 0
    with fasta4.open(encoding="utf-8") as handle:
        for header, raw in _read_fasta(handle):
            fields = header.split("|")
            if len(fields) < 7:
                raise ValueError(f"MIBiG protein FASTA: header {header[:120]!r} does not have the 7 fields of MIBiG 4.0")
            accession, _, version = fields[0].partition(".")
            if accession not in unchanged:
                continue
            if version != entries4[accession][0]:
                raise ValueError(f"MIBiG protein FASTA: {fields[0]} is not the version {entries4[accession][0]} of the 4.0 JSON archive")
            sequence = _usable(raw, stats)
            if sequence is None:
                continue
            gene_id, protein_id = fields[4], fields[-1]
            product = "|".join(fields[5:-1]).replace("_", " ").strip()
            references.append(_mibig_reference(selected[accession], gene_id=gene_id, protein_id=protein_id, product=product, sequence=sequence, route=SOURCE_FASTA_4))
            from_fasta += 1

    records_by_entry: dict[str, list[str]] = {}
    requests = 0
    for accession in sorted(set(selected) - unchanged):
        entry = selected[accession]
        if (entry.get("genes") or {}).get("to_add"):
            raise ValueError(
                f"{accession}: genes.to_add lists genes MIBiG's own record translated, which the NCBI route cannot reproduce; "
                "the entry's proteins need MIBiG's protein FASTA (re-pin when 5.0 final has one)"
            )
        for index, (locus_accession, start_, stop_) in enumerate(_loci_of(entry)):
            if fetch is None:
                raise RuntimeError(f"{accession}: its locus {locus_accession} is not MIBiG 4.0's, so its proteins come from NCBI nuccore, and no fetcher was given")
            start, stop = _locus_span(start_, stop_)
            requests += 1
            asked = locus_accession
            pins = (pinned_records or {}).get(accession) or ()
            if "." not in asked and index < len(pins) and pins[index].partition(".")[0] == asked:
                asked = pins[index]
            found = ncbi_nuccore.locus_proteins(
                fetch(asked, start, stop), asked, None if start is None or stop is None else stop - start + 1
            )
            records_by_entry.setdefault(accession, []).append(found.record_id)
            for reason, count in found.left_out.items():
                stats.leave_out(f"NCBI route: {reason}", count)
            for protein in found.proteins:
                references.append(
                    _mibig_reference(
                        entry,
                        gene_id=protein.gene_id,
                        protein_id=protein.protein_id or protein.gene_id,
                        product=protein.product,
                        sequence=protein.sequence,
                        route=SOURCE_NUCCORE,
                    )
                )
    kept = _dedupe(references, stats, MIBIG)
    sequences: dict[str, list[str]] = {}
    for reference in kept:
        sequences.setdefault(str(reference.meta["mibig_accession"]), []).append(reference.sequence)
    entries = [
        MibigEntry(
            accession,
            str(entry.get("version", "")),
            _loci_of(entry),
            SOURCE_FASTA_4 if accession in unchanged else SOURCE_NUCCORE,
            tuple(records_by_entry.get(accession, ())),
            tuple(sequences.get(accession, ())),
        )
        for accession, entry in selected.items()
    ]
    provenance = taxonomy.provenance()
    stats.details = {
        "release": MIBIG_RELEASE_LABEL,
        "entries_by_status": dict(sorted(status_counts.items())),
        "fungal_entries_by_status": dict(sorted(fungal_status_counts.items())),
        "entries_selected": len(selected),
        "entries_from_mibig_4_fasta": len(unchanged),
        "proteins_from_mibig_4_fasta": sum(len(e.sequences) for e in entries if e.protein_source == SOURCE_FASTA_4),
        "entries_from_ncbi_nuccore": len(selected) - len(unchanged),
        "proteins_from_ncbi_nuccore": sum(len(e.sequences) for e in entries if e.protein_source == SOURCE_NUCCORE),
        "ncbi_requests": requests,
        "entries_without_proteins": sorted(e.accession for e in entries if not e.sequences),
        "taxonomy": {key: provenance.get(key) for key in ("database", "snapshot_date", "source_name", "source_sha256")},
    }
    stats.notes.append(
        f"{len(entries5)} entries of {MIBIG_RELEASE_LABEL}, {len(selected)} active with Fungi in the lineage: "
        f"{len(unchanged)} take their proteins from the MIBiG 4.0 FASTA, {len(selected) - len(unchanged)} from NCBI nuccore"
    )
    return MibigSelection(kept, stats, entries)


def parse_mibig(
    json5_tar: Path,
    json4_tar: Path,
    fasta4: Path,
    taxonomy: Taxonomy,
    fetch: Callable[[str, int | None, int | None], str] | None = None,
    pinned_records: Mapping[str, Sequence[str]] | None = None,
) -> tuple[list[Reference], ParseStats]:
    """:func:`read_mibig` without the entries: the fungal MIBiG 5.0rc1 references and what was left out."""
    selection = read_mibig(json5_tar, json4_tar, fasta4, taxonomy, fetch, pinned_records)
    return selection.references, selection.stats


def _matching_annotation(entry: Mapping[str, Any], gene_id: str, protein_id: str) -> Mapping[str, Any] | None:
    annotations = (entry.get("genes") or {}).get("annotations") or []
    for test in (
        lambda a: a.get("id") == gene_id,
        lambda a: a.get("id") == protein_id,
        lambda a: _bare(a.get("id")) in {_bare(gene_id), _bare(protein_id)},
    ):
        found = [a for a in annotations if test(a)]
        if found:
            return found[0]
    return None


# ---- MITE

#: MITE's evidence codes (``mite_schema`` 1.8.5, ``$defs/evidence``): every one but this is an experiment.
MITE_INFERENCE_CODE = "Inference from genomic data and chemical structure"


def parse_mite(zip_path: Path) -> tuple[list[Reference], ParseStats]:
    """The proteins of MITE's active entries (``mite_data/fasta/<accession>.fasta``), each with its enzyme, its
    reactions (tailoring terms, description, evidence codes) and its organism (``metadata/summary.csv``)."""
    stats = ParseStats()
    references: list[Reference] = []
    with zipfile.ZipFile(zip_path) as archive:
        names = archive.namelist()

        def member(suffix: str) -> str | None:
            found = [name for name in names if name.endswith(suffix)]
            return found[0] if len(found) == 1 else None

        summary_name = member("mite_data/metadata/summary.csv")
        if summary_name is None:
            raise ValueError(f"{zip_path.name}: no mite_data/metadata/summary.csv")
        with archive.open(summary_name) as handle:
            summary = {row["accession"]: row for row in csv.DictReader(io.TextIOWrapper(handle, encoding="utf-8"))}
        for name in sorted(n for n in names if re.search(r"mite_data/data/MITE\d+\.json$", n)):
            stats.records += 1
            entry = json.loads(archive.read(name))
            accession = entry["accession"]
            if entry.get("status") != "active":
                stats.leave_out(f"entry {entry.get('status')}")
                continue
            fasta_name = member(f"mite_data/fasta/{accession}.fasta")
            if fasta_name is None:
                stats.leave_out("active entry with no FASTA")
                continue
            records = list(_read_fasta(archive.read(fasta_name).decode("utf-8").splitlines()))
            if len(records) != 1:
                raise ValueError(f"{fasta_name} holds {len(records)} records, not 1")
            sequence = _usable(records[0][1], stats)
            if sequence is None:
                continue
            enzyme = entry.get("enzyme") or {}
            ids = enzyme.get("databaseIds") or {}
            reactions = []
            codes: list[str] = []
            for reaction in entry.get("reactions") or []:
                evidence = (reaction.get("evidence") or {}).get("evidenceCode") or []
                codes.extend(code for code in evidence if code not in codes)
                reactions.append(
                    {
                        "tailoring": list(reaction.get("tailoring") or []),
                        "description": reaction.get("description"),
                        "evidence": list(evidence),
                    }
                )
            experimental_codes = sorted(code for code in codes if code != MITE_INFERENCE_CODE)
            row = summary.get(accession, {})
            kingdom = row.get("kingdom")
            known = bool(kingdom) and kingdom != "Not found"
            references.append(
                Reference(
                    accession,
                    sequence,
                    _meta(
                        MITE,
                        accession,
                        accession=ids.get("uniprot") or ids.get("genpept"),
                        name=enzyme.get("name"),
                        function=enzyme.get("description"),
                        organism=row.get("organism") or None,
                        taxon_is_fungal=(kingdom == "Fungi") if known else None,
                        experimental=bool(experimental_codes),
                        experimental_basis=[f"MITE reaction evidence: {code}" for code in experimental_codes],
                        mibig_accession=ids.get("mibig"),
                        mite_accession=accession,
                        mite_reaction=reactions,
                        source_details={
                            "uniprot": ids.get("uniprot"),
                            "genpept": ids.get("genpept"),
                            "references": list(enzyme.get("references") or []),
                            "evidence_codes": sorted(codes),
                        },
                    ),
                    accessions=tuple(sorted({a for a in (ids.get("uniprot"), ids.get("genpept"), accession) if a})),
                )
            )
    return _dedupe(references, stats, MITE), stats


# ---- Swiss-Prot

_EVIDENCE_TAG = re.compile(r"\s*\{(ECO:[^}]*)\}")


def _swissprot_entries(lines: Iterable[str]) -> Iterator[dict[str, list[str]]]:
    """The entries of a UniProtKB flat file, each as ``{line code: [line bodies]}``, plus ``"_raw"``."""
    entry: dict[str, list[str]] = {}
    raw: list[str] = []
    for line in lines:
        if line.startswith("//"):
            if entry:
                entry["_raw"] = raw
                yield entry
            entry, raw = {}, []
            continue
        raw.append(line)
        entry.setdefault(line[:2], []).append(line[5:].rstrip("\n"))


_comment_blocks = claims_mod.comment_blocks


def _without_evidence(text: str) -> str:
    return _EVIDENCE_TAG.sub("", text).strip().rstrip(";").strip()


_KO_ID = re.compile(r"K[0-9]{5}")


def _kegg_orthology(entry: Mapping[str, Sequence[str]]) -> list[str]:
    """The KEGG Orthology ids of an entry's ``DR   KO; K13953; -.`` cross-references, in the order written, each once (T490).
    UniProt wrote these lines through release 2020_05 (checked on the entry history of P00330, ADH1_YEAST: its release 2020_05
    has one, 2020_06 none) and has written none from 2020_06 on: the pinned release 2026_03 has no ``DR   KO`` line, so every entry
    of the build has an empty list (the manifest counts them). A line that gives no ``K#####`` id is a build error."""
    found: list[str] = []
    for line in entry.get("DR", []):
        fields = [field.strip() for field in line.rstrip().rstrip(".").split(";")]
        if fields[0] != "KO":
            continue
        if len(fields) < 2 or not _KO_ID.fullmatch(fields[1]):
            raise ValueError(f"a KO cross-reference without a KEGG Orthology id: {line!r}")
        if fields[1] not in found:
            found.append(fields[1])
    return found


def swissprot_reference(entry: Mapping[str, list[str]]) -> Reference | None:
    """One Swiss-Prot entry as a reference (``None`` when it is not fungal)."""
    lineage = " ".join(entry.get("OC", []))
    if not _is_fungal_lineage(lineage):
        return None
    accessions = [a.strip() for line in entry.get("AC", []) for a in line.split(";") if a.strip()]
    primary = accessions[0]
    entry_name = (entry.get("ID", [""])[0].split() or [""])[0]
    de = " ".join(entry.get("DE", []))
    name_match = re.search(r"RecName: Full=([^;{]+)", de)
    blocks = _comment_blocks(entry.get("CC", []))
    functions = [text for topic, text in blocks if topic == "FUNCTION"]
    # T445: the evidence is read per claim. ``experimental`` is an experimentally evidenced activity (a FUNCTION sentence
    # of the category ``activity`` or a CATALYTIC ACTIVITY line with ECO:0000269); an EC number with ECO:0000269 is no
    # activity claim and cluster membership, phenotype and localisation claims are qualifiers (``experimental_claims``).
    claims = claims_mod.claims_of_entry(entry)
    summary = claims_mod.summarize(claims)
    # T490: the EC numbers, each with its own evidence codes (the description's, then the CATALYTIC ACTIVITY lines').
    ec_info = claims_mod.ec_evidence(entry, claims)
    basis = [
        label
        for label, flag in (
            (
                "Swiss-Prot FUNCTION activity sentence with ECO:0000269",
                any(c.section == claims_mod.FUNCTION and c.category == claims_mod.ACTIVITY and c.experimental for c in claims),
            ),
            (
                "Swiss-Prot CATALYTIC ACTIVITY with ECO:0000269",
                any(c.section == claims_mod.CATALYTIC_ACTIVITY and c.experimental for c in claims),
            ),
        )
        if flag
    ]
    pubmed = list(summary.activity_pubmed)
    gene_names = re.findall(r"Name=([^;{]+)", " ".join(entry.get("GN", [])))
    organism = " ".join(entry.get("OS", [])).strip().rstrip(".")
    taxon = re.search(r"NCBI_TaxID=(\d+)", " ".join(entry.get("OX", [])))
    versions = " ".join(entry.get("DT", []))
    entry_version = re.search(r"entry version (\d+)", versions)
    sequence_version = re.search(r"sequence version (\d+)", versions)
    sequence = "".join("".join(line.split()) for line in entry.get("  ", []))
    try:
        sequence_key(sequence)
    except NoUsableTranslation:
        return None
    return Reference(
        primary,
        normalize_translation(sequence),
        _meta(
            SWISSPROT_FUNGI,
            primary,
            accession=primary,
            name=name_match.group(1).strip() if name_match else None,
            function=" ".join(_without_evidence(text) for text in functions) or None,
            ec=list(ec_info.evidence),
            ec_evidence={ec: list(codes) for ec, codes in ec_info.evidence.items()},
            ec_experimental=list(ec_info.experimental),
            kegg_ko=_kegg_orthology(entry),
            organism=organism or None,
            taxon_id=taxon.group(1) if taxon else None,
            taxon_is_fungal=True,
            experimental=summary.experimental,
            experimental_basis=basis,
            experimental_claims=list(summary.experimental_categories),
            activity_claims=list(summary.activity_claims),
            source_details={
                "entry_name": entry_name,
                "secondary_accessions": accessions[1:],
                "entry_version": entry_version.group(1) if entry_version else None,
                "sequence_version": sequence_version.group(1) if sequence_version else None,
                "gene_names": [name.strip() for name in gene_names],
                "experimental_pubmed": pubmed,
                "ec_with_experimental_evidence": bool(ec_info.description_experimental),
                "rhea_experimental": list(summary.rhea_experimental),
                "claims": dict(summary.counts),
            },
        ),
        accessions=tuple(accessions),
    )


def parse_swissprot(dat_gz: Path) -> tuple[list[Reference], ParseStats]:
    """The fungal entries of a UniProtKB/Swiss-Prot flat file (the division file holds only fungal entries; the
    release archive's full file is read through the same lineage rule)."""
    stats = ParseStats()
    references: list[Reference] = []
    with gzip.open(dat_gz, "rt", encoding="utf-8") as handle:
        for entry in _swissprot_entries(handle):
            stats.records += 1
            reference = swissprot_reference(entry)
            if reference is None:
                stats.leave_out("not fungal or no usable sequence")
                continue
            references.append(reference)
    return _dedupe(references, stats, SWISSPROT_FUNGI), stats


def fungal_entries_from_archive(archive: BinaryIO, out: Path, member: str = SWISSPROT_ARCHIVE_MEMBER) -> int:
    """Stream a UniProt release archive (``uniprot_sprot-only<release>.tar.gz``), take its ``member`` (the whole
    Swiss-Prot flat file, gzipped) and write the fungal entries, unchanged, gzipped to ``out``; the number written.
    Nothing is unpacked to disk and reading stops after the member."""
    written = 0
    with tarfile.open(fileobj=archive, mode="r|gz") as tar:
        for item in tar:
            if not (item.isfile() and Path(item.name).name == member):
                continue
            handle = tar.extractfile(item)
            if handle is None:
                break
            with gzip.open(handle, "rt", encoding="utf-8") as text, gzip.open(out, "wt", encoding="utf-8") as sink:
                for entry in _swissprot_entries(text):
                    if _is_fungal_lineage(" ".join(entry.get("OC", []))):
                        sink.write("".join(entry["_raw"]) + "//\n")
                        written += 1
            return written
    raise ValueError(f"the archive holds no {member}")


# ---- FunBGCs

FUNBGCS_COLUMNS: tuple[str, ...] = ("", "protein ID", "protein", "source", "FBGC or FPROT ID", "metabolite", "sequence", "gene number")


def parse_funbgcs(csv_path: Path) -> tuple[list[Reference], ParseStats]:
    """The proteins of FunBGCs (FunBGCeX's ``proteins.csv``): reference id the protein id (``PROT######``), the curated
    protein name, organism, FBGC/FPROT entry and metabolite. No reference is ``experimental``: FunBGCs records no
    per-protein evidence."""
    stats = ParseStats()
    references: list[Reference] = []
    with csv_path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != FUNBGCS_COLUMNS:
            raise ValueError(f"{csv_path.name} does not have the columns {FUNBGCS_COLUMNS}")
        for row in reader:
            stats.records += 1
            sequence = _usable(row["sequence"], stats)
            if sequence is None:
                continue
            protein_id = row["protein ID"].strip()
            references.append(
                Reference(
                    protein_id,
                    sequence,
                    _meta(
                        FUNBGCS,
                        protein_id,
                        accession=protein_id,
                        name=row["protein"].strip() or None,
                        organism=row["source"].strip() or None,
                        taxon_is_fungal=True,
                        experimental=False,
                        source_details={
                            "funbgcs_entry": row["FBGC or FPROT ID"].strip(),
                            "metabolite": row["metabolite"].strip() or None,
                            "experimental_note": "FunBGCs records the BGC's metabolite and a curated protein name, no per-protein evidence",
                        },
                    ),
                    accessions=(protein_id,),
                )
            )
    return _dedupe(references, stats, FUNBGCS), stats


# --------------------------------------------------------------------------------------------------------------------
# The leakage list of the benchmark (package data, a copy of the gold set's)


@dataclass(frozen=True)
class LeakageEntry:
    seq_key: str
    protein_accession: str
    uniprot_accession: str
    mibig_accession: str
    control: str


LEAKAGE_COLUMNS: tuple[str, ...] = ("seq_key", "protein_accession", "uniprot_accession", "mibig_accession", "control", "source")


def leakage_path() -> Path:
    return Path(str(resources.files("funsuite_bgc_np") / "resources" / "refhits" / LEAKAGE_FILE))


@cache
def leakage_sha256() -> str:
    return hashlib.sha256(leakage_path().read_bytes()).hexdigest()


@cache
def load_leakage() -> tuple[LeakageEntry, ...]:
    with leakage_path().open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if tuple(reader.fieldnames or ()) != LEAKAGE_COLUMNS:
            raise ValueError(f"{LEAKAGE_FILE} does not have the columns {', '.join(LEAKAGE_COLUMNS)}")
        return tuple(
            LeakageEntry(row["seq_key"], row["protein_accession"], row["uniprot_accession"], row["mibig_accession"], row["control"])
            for row in reader
        )


def leakage_matches(references: Sequence[Reference], leakage: Sequence[LeakageEntry]) -> dict[str, str]:
    """The references the leakage list names directly, ``ref id -> reason``: the same sequence key, or one of the
    list's accessions (protein or UniProt, compared without their version) among the reference's accessions."""
    keys = {entry.seq_key: entry for entry in leakage}
    accessions: dict[str, LeakageEntry] = {}
    for entry in leakage:
        for accession in (entry.protein_accession, entry.uniprot_accession):
            if accession:
                accessions.setdefault(_bare(accession), entry)
    matched: dict[str, str] = {}
    for reference in references:
        key = sequence_key(reference.sequence)
        if key in keys:
            matched[reference.ref_id] = f"leakage protein (sequence key {key[:12]})"
            continue
        for accession in reference.accessions:
            entry = accessions.get(_bare(accession))
            if entry is not None:
                matched[reference.ref_id] = f"leakage protein (accession {accession})"
                break
    return matched


# --------------------------------------------------------------------------------------------------------------------
# DIAMOND


def diamond_problem() -> str | None:
    """Why DIAMOND cannot run (``None``: it can). It is ``funsuite-mibig-blast``'s, reached through
    ``FUNSUITE_MIBIG_BLAST_ENV`` from any funsuite environment."""
    if resolve_binary("diamond"):
        return None
    env_bin = env_bin_dir(MIBIG_BLAST_ENV_VAR)
    if env_bin is not None:
        return (
            f"{MIBIG_BLAST_ENV_VAR} names {env_bin}, which lacks 'diamond'. Point it at the prefix (or bin/) of the conda "
            f"env '{MIBIG_BLAST_ENV_NAME}' created from {MIBIG_BLAST_ENV_FILE}. Nothing is installed at run time."
        )
    return (
        f"DIAMOND ('diamond') was not found in this environment and {MIBIG_BLAST_ENV_VAR} is not set. The characterized-"
        f"reference search of the reference_homology annotator needs it: DIAMOND lives in the conda env "
        f"'{MIBIG_BLAST_ENV_NAME}' ({MIBIG_BLAST_ENV_FILE}), which 'funsuite setup' creates and stores in "
        f"{MIBIG_BLAST_ENV_VAR}.{unset_variable_note(MIBIG_BLAST_ENV_VAR)} Nothing is installed at run time."
    )


def diamond_binary() -> str:
    binary = resolve_binary("diamond")
    if not binary:
        raise RuntimeError(str(diamond_problem()))
    return binary


def diamond_version(limit: TimeLimit) -> str:
    """DIAMOND's version as ``diamond version`` prints it (``diamond version 2.2.8`` -> ``2.2.8``)."""
    result = run_process([diamond_binary(), "version"], limit=limit, capture_output=True, text=True, check=False)
    found = re.search(r"diamond version (\S+)", f"{result.stdout}\n{result.stderr}")
    if result.returncode != 0 or not found:
        raise RuntimeError(f"'diamond version' gave no version (exit {result.returncode}): {(result.stderr or '').strip()[-300:]}")
    return found.group(1)


def blastp_command(
    binary: str, database: Path, query: Path, out: Path, tmp: Path, threads: int, options: Sequence[str] = SEARCH_OPTIONS
) -> list[str]:
    return [
        binary,
        "blastp",
        "--db",
        str(database),
        "--query",
        str(query),
        "--out",
        str(out),
        "--outfmt",
        "6",
        *DIAMOND_COLUMNS,
        *options,
        "--threads",
        str(max(1, int(threads))),
        "--tmpdir",
        str(tmp),
        "--compress",
        "0",
        "--quiet",
    ]


def parse_hits(text: str) -> list[dict[str, Any]]:
    """The rows of :data:`DIAMOND_COLUMNS` tabular output, typed, in DIAMOND's order."""
    hits = []
    for line in text.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) != len(DIAMOND_COLUMNS):
            raise ValueError(f"DIAMOND wrote {len(parts)} columns, not {len(DIAMOND_COLUMNS)}: {line[:200]!r}")
        hit: dict[str, Any] = dict(zip(DIAMOND_COLUMNS, parts, strict=True))
        for key in _INT_COLUMNS:
            hit[key] = int(hit[key])
        for key in _FLOAT_COLUMNS:
            hit[key] = float(hit[key])
        hits.append(hit)
    return hits


def _run_blastp(database: Path, query: Path, out: Path, threads: int, limit: TimeLimit, options: Sequence[str]) -> list[dict[str, Any]]:
    binary = diamond_binary()
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        command = blastp_command(binary, database, query, out, Path(tmp), threads, options)
        result = run_process(command, limit=limit, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"DIAMOND blastp on {database.name} failed (exit {result.returncode}): {(result.stderr or '').strip()[-500:]}")
    return parse_hits(out.read_text(encoding="utf-8") if out.is_file() else "")


# --------------------------------------------------------------------------------------------------------------------
# The installed databases and the search


def refhits_root() -> Path:
    """The asset root (``FUNSUITE_REFHITS_DIR``, else ``third_party/refhits``)."""
    return tool_asset_root("refhits")


def database_files(key: str, benchmark: bool = False) -> dict[str, str]:
    """The file names of a database: its FASTA and DIAMOND database (``<db>_benchmark`` in benchmark mode) and the
    reference metadata, which the benchmark database shares."""
    name = f"{key}{BENCHMARK_SUFFIX}" if benchmark else key
    return {"faa": f"{name}.faa", "dmnd": f"{name}.dmnd", "refs": f"{key}.refs.tsv"}


def read_references(path: Path, wanted: Iterable[str] | None = None) -> dict[str, dict[str, Any]]:
    """The metadata of ``<db>.refs.tsv`` (``<ref id>\\t<json>``), only the ids ``wanted`` (``None``: all)."""
    want = None if wanted is None else set(wanted)
    found: dict[str, dict[str, Any]] = {}
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            ref_id, _, data = line.rstrip("\n").partition("\t")
            if want is None or ref_id in want:
                found[ref_id] = json.loads(data)
    return found


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


@dataclass(frozen=True)
class InstalledDatabase:
    """One installed database as a run records it."""

    key: str
    title: str
    release: str
    dmnd: Path
    refs: Path
    fasta_sha256: str
    refs_sha256: str
    entries: int


class ReferenceSearch:
    """DIAMOND blastp of a chunk's proteins against each installed reference database (``benchmark``: the
    ``<db>_benchmark`` databases, without the gold set's leakage proteins and their neighbours). ``depth`` is the targets DIAMOND keeps
    per query and database (``--max-target-seqs``, :func:`search_options`): production's :data:`DEFAULT_SEARCH_DEPTH`, or deeper for a hold-out."""

    def __init__(self, root: Path | None = None, benchmark: bool = False, depth: int = DEFAULT_SEARCH_DEPTH) -> None:
        self.root = root or refhits_root()
        self.benchmark = benchmark
        self.depth = check_search_depth(depth)
        self.options = search_options(self.depth)
        self._manifest: dict[str, Any] | None = None

    @property
    def manifest(self) -> dict[str, Any]:
        if self._manifest is None:
            self._manifest = json.loads((self.root / MANIFEST_FILE).read_text(encoding="utf-8"))
        return self._manifest

    def version(self, limit: TimeLimit) -> str:
        return diamond_version(limit)

    def databases(self) -> list[InstalledDatabase]:
        """The databases searched, in :data:`SOURCES` order."""
        found = []
        for source in SOURCES:
            record = self.manifest["databases"][source.key]
            files = database_files(source.key, self.benchmark)
            entry = record["benchmark"] if self.benchmark else record
            found.append(
                InstalledDatabase(
                    key=source.key,
                    title=source.title,
                    release=record["release"],
                    dmnd=self.root / files["dmnd"],
                    refs=self.root / files["refs"],
                    fasta_sha256=entry["fasta_sha256"],
                    refs_sha256=record["refs_sha256"],
                    entries=int(entry["entries"]),
                )
            )
        return found

    def search(
        self, query: Path, workdir: Path, threads: int, limit: TimeLimit
    ) -> tuple[dict[str, list[dict[str, Any]]], list[list[str]]]:
        """Run DIAMOND on ``query`` (FASTA named by query id) against every database; each table is kept in
        ``workdir`` as ``diamond_<db>.tsv``. Returns the hits by database and the command lines with the chunk's own
        files named by placeholders (the record does not depend on where the chunk ran)."""
        hits: dict[str, list[dict[str, Any]]] = {}
        shown: list[list[str]] = []
        for database in self.databases():
            out = workdir / f"diamond_{database.key}.tsv"
            hits[database.key] = _run_blastp(database.dmnd, query, out, threads, limit, self.options)
            shown.append(display_command(database.dmnd.name, threads, self.options))
        return hits, shown

    def references(self, key: str, ids: Iterable[str]) -> dict[str, dict[str, Any]]:
        files = database_files(key)
        return read_references(self.root / files["refs"], ids)


def display_command(database_name: str, threads: int, options: Sequence[str] = SEARCH_OPTIONS) -> list[str]:
    """A search's command line as a record shows it: the installed database under ``<refhits>``, the chunk's files
    under placeholders."""
    return blastp_command(
        "diamond",
        Path("<refhits>") / database_name,
        Path("<query>.faa"),
        Path(f"<chunk>/diamond_{Path(database_name).stem}.tsv"),
        Path("<tmpdir>"),
        threads,
        options,
    )


# --------------------------------------------------------------------------------------------------------------------
# Setup


def _say(message: str, reporter: PipelineReporter | None) -> None:
    if reporter is not None:
        reporter.initialization(message)
    else:
        print(message)


def download(url: str, target: Path, timeout_s: float = 600.0) -> tuple[int, str]:
    """Stream ``url`` to ``target``; its size and sha256."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    digest = hashlib.sha256()
    size = 0
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response, target.open("wb") as sink:
            for block in iter(lambda: response.read(1 << 20), b""):
                sink.write(block)
                digest.update(block)
                size += len(block)
    except OSError as exc:
        target.unlink(missing_ok=True)
        raise RuntimeError(f"Failed to download {url}: {exc}") from exc
    return size, digest.hexdigest()


def fetch_pinned(pinned: PinnedFile, directory: Path, fetch: Callable[[str, Path], tuple[int, str]] = download) -> Path:
    """The pinned file in ``directory``, downloaded and refused when its size or sha256 is not the pinned one."""
    target = directory / pinned.name
    size, digest = fetch(pinned.url, target)
    if size != pinned.size or digest != pinned.sha256:
        target.unlink(missing_ok=True)
        raise PinMismatch(f"{pinned.url}: size {size} sha256 {digest}, pinned {pinned.size} {pinned.sha256}")
    return target


class PinMismatch(RuntimeError):
    """A download that is not the pinned file (the source moved on, or the transfer was corrupted)."""


def _write_database(references: Sequence[Reference], directory: Path, name: str) -> tuple[Path, Path]:
    faa = directory / f"{name}.faa"
    with faa.open("w", encoding="utf-8") as handle:
        for reference in references:
            handle.write(f">{reference.ref_id}\n{reference.sequence}\n")
    refs = directory / f"{name}.refs.tsv"
    with refs.open("w", encoding="utf-8") as handle:
        for reference in references:
            data = json.dumps(dict(reference.meta), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
            handle.write(f"{reference.ref_id}\t{data}\n")
    return faa, refs


def _makedb(faa: Path, prefix: Path, threads: int) -> None:
    limit = TimeLimit.fixed("diamond makedb", 3600, f"fixed (funsuite setup --tools {TOOL})")
    command = [diamond_binary(), "makedb", "--in", str(faa), "--db", str(prefix), "--threads", str(threads), "--quiet"]
    result = run_process(command, limit=limit, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"diamond makedb {faa.name} failed (exit {result.returncode}): {(result.stderr or '').strip()[-500:]}")


def open_url(url: str, timeout_s: float = 600.0) -> BinaryIO:
    """A binary stream of ``url`` (``file://`` too), read as it arrives."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        return urllib.request.urlopen(request, timeout=timeout_s)
    except OSError as exc:
        raise RuntimeError(f"Failed to open {url}: {exc}") from exc


def _swissprot_files(
    source: ReferenceSource,
    staging: Path,
    fetch: Callable[[str, Path], tuple[int, str]],
    opener: Callable[[str], BinaryIO],
    reporter: PipelineReporter | None,
) -> tuple[Path, str]:
    """The Swiss-Prot fungal flat file and the route it came from: the pinned division file, else the fungal entries of
    the release's archive, streamed (only its first member is read; the database built from them is then checked
    against the pinned sha256 of the one the division file gives)."""
    pinned = source.files[0]
    try:
        return fetch_pinned(pinned, staging, fetch), "division"
    except PinMismatch as exc:
        stale = built_pin_staleness(source)
        if stale:
            raise RuntimeError(
                f"{exc}, and the entries of release {source.release} cannot be taken from its archive: {stale}, so a database built "
                f"from the archive cannot be checked. Nothing was read from the archive and nothing was installed. This is a defect of "
                f"this version of FunSuite, not of your installation: no setup option repairs it; use a version whose pin was computed again."
            ) from exc
        _say(
            f"{TOOL}: {exc}; reading release {source.release} from its archive instead (about {SWISSPROT_ARCHIVE_STREAMED_MB} MB are "
            f"streamed, which takes ten to twenty minutes; nothing of the archive is kept)",
            reporter,
        )
    url = SWISSPROT_ARCHIVE_URL.format(release=source.release)
    out = staging / pinned.name
    with opener(url) as stream:
        written = fungal_entries_from_archive(stream, out)
    _say(f"{TOOL}: {written} fungal entries read from {url}", reporter)
    return out, "release_archive"


@dataclass
class MibigInputs:
    """What the MIBiG build needs besides its pinned files: the NCBI Taxonomy that scopes it (the installed one by default), the
    fetcher of NCBI nuccore records (``None``: the E-utilities client of :mod:`ncbi_nuccore`, made only when an entry needs it), the
    committed content manifest it must equal (``None``: the package's) and the sha256 of the taxonomy archive it must have been
    built from (``None``: the package's pin). A test gives its own."""

    taxonomy: Callable[[], Taxonomy] = Taxonomy.open_installed
    fetch: Callable[[str, int | None, int | None], str] | None = None
    content: Path | None = None
    taxonomy_sha256: str | None = None


def _parse_mibig_source(paths: Sequence[Path], inputs: MibigInputs, reporter: PipelineReporter | None) -> tuple[list[Reference], ParseStats]:
    """The fungal MIBiG 5.0rc1 set from the three pinned files, checked against the content manifest (a difference stops the
    build: nothing is installed)."""
    by_name = {path.name: path for path in paths}
    try:
        taxonomy = inputs.taxonomy()
    except TaxonomyError as exc:
        raise RuntimeError(
            f"{TOOL} scopes MIBiG to Fungi with the NCBI Taxonomy, which is not usable: {exc} "
            f"'funsuite setup --tools {TOOL}' installs the taxdump tool first."
        ) from exc
    with taxonomy:
        pinned = inputs.taxonomy_sha256 or pinned_taxonomy_sha256()
        found = taxonomy.provenance().get("source_sha256")
        if found != pinned:
            raise RuntimeError(
                f"the installed NCBI Taxonomy was built from an archive with sha256 {found}, not the pinned {pinned}; "
                f"run 'funsuite setup --tools taxdump' (the MIBiG fungal scope is resolved with the pinned archive)."
            )
        fetcher = inputs.fetch
        if fetcher is None:
            client: dict[str, ncbi_nuccore.NuccoreClient] = {}

            def fetcher(accession: str, start: int | None, stop: int | None) -> str:
                if "client" not in client:
                    client["client"] = ncbi_nuccore.client_from_environment()
                    _say(f"{TOOL}: fetching the NCBI nuccore records of the MIBiG entries MIBiG 4.0's FASTA does not cover (at most 3 requests a second)", reporter)
                return client["client"].fetch(accession, start, stop)

        content = Path(inputs.content) if inputs.content is not None else mibig_content_path()
        committed = read_content_manifest(content)
        pinned_records = {row["entry"]: row["record"].split(";") for row in committed if row["record"] not in ("", "-")}
        selection = read_mibig(
            by_name[MIBIG_JSON_5.name], by_name[MIBIG_JSON_4.name], by_name[MIBIG_FASTA_4.name], taxonomy, fetcher, pinned_records
        )
    differences = content_differences(selection.entries, committed)
    if differences:
        shown = "; ".join(differences[:10]) + (f"; and {len(differences) - 10} more" if len(differences) > 10 else "")
        raise MibigContentMismatch(
            f"the fungal MIBiG {MIBIG_RELEASE_LABEL} set built here is not the one {content.name} pins ({len(differences)} difference(s): "
            f"{shown}). A source or the taxonomy moved; nothing was installed. A maintainer reviews the change with "
            f"'build_mibig5_manifest.py --check' and re-pins it."
        )
    selection.stats.details["content_manifest"] = {
        "file": f"src/funsuite_bgc_np/resources/refhits/{MIBIG_CONTENT_FILE}",
        "sha256": hashlib.sha256(content.read_bytes()).hexdigest(),
        "entries": len(selection.entries),
    }
    return selection.references, selection.stats


def build_databases(
    root: Path,
    reporter: PipelineReporter | None = None,
    fetch: Callable[[str, Path], tuple[int, str]] = download,
    threads: int | None = None,
    sources: Sequence[ReferenceSource] = SOURCES,
    opener: Callable[[str], BinaryIO] = open_url,
    mibig: MibigInputs | None = None,
) -> dict[str, Any]:
    """Download every source, build its database and its benchmark database, write the manifest; the files land in
    ``root`` only once all of them are built (a failure leaves ``root`` as it was). Returns the manifest."""
    threads = threads or available_cpus()
    mibig = mibig or MibigInputs()
    version = diamond_version(TimeLimit.fixed("diamond version", 60, "fixed (probe)"))
    root.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(dir=root, prefix=".build-") as tmp:
        staging = Path(tmp)
        downloads = staging / "downloads"
        downloads.mkdir()
        parsed: dict[str, tuple[list[Reference], ParseStats, str, list[dict[str, Any]]]] = {}
        for source in sources:
            _say(f"{TOOL}: {source.title} {source.release}: downloading the pinned file(s)", reporter)
            route = "pinned"
            if source.key == SWISSPROT_FUNGI.key:
                path, route = _swissprot_files(source, downloads, fetch, opener, reporter)
                paths = [path]
            else:
                paths = [fetch_pinned(pinned, downloads, fetch) for pinned in source.files]
            references, stats = _parse_mibig_source(paths, mibig, reporter) if source.key == MIBIG.key else _parse(source, paths)
            files = [{"name": p.name, "url": p.url, "size": p.size, "sha256": p.sha256} for p in source.files]
            parsed[source.key] = (references, stats, route, files)
            for path in paths:
                path.unlink(missing_ok=True)
            _say(f"{TOOL}: {source.title}: {stats.kept} reference protein(s) from {stats.records} record(s)", reporter)

        databases: dict[str, Any] = {}
        for source in sources:
            references, stats, route, files = parsed[source.key]
            faa, refs = _write_database(references, staging, source.key)
            built = {"faa": _sha256(faa), "refs": _sha256(refs)}
            expected = dict(source.built_sha256)
            if route == "release_archive" and expected and expected != built:
                raise RuntimeError(
                    f"{source.title} {source.release} from the release archive is not the database the pinned division file "
                    f"gives (sha256 {built}, pinned {expected}): the release was not read as pinned; nothing was installed."
                )
            _makedb(faa, staging / source.key, threads)
            databases[source.key] = {
                "title": source.title,
                "release": source.release,
                "licence": source.licence,
                "citation": source.citation,
                "files": files,
                "route": route,
                "parse": stats.as_dict(),
                "entries": len(references),
                "fungal": sum(1 for r in references if r.meta.get("taxon_is_fungal") is True),
                "experimental": sum(1 for r in references if r.meta.get("experimental") is True),
                "fasta_sha256": built["faa"],
                "refs_sha256": built["refs"],
                "taxon_scope": TAXON_SCOPE_RECORD[source.key],
            }
            if source.key == SWISSPROT_FUNGI.key:
                databases[source.key]["claim_patterns"] = claim_patterns_record()
                databases[source.key]["ec_and_ko"] = ec_and_ko_record(references)
        benchmark = _build_benchmark(staging, parsed, databases, threads, version, reporter)
        manifest = {
            "tool": TOOL,
            "builder_version": BUILDER_VERSION,
            "diamond_version": version,
            "search_options": list(SEARCH_OPTIONS),
            "reference_taxon_scope": dict(REFERENCE_TAXON_SCOPE),
            "databases": databases,
            "benchmark": benchmark,
            "build_seconds": round(time.monotonic() - started, 1),
        }
        for source in sources:
            for name in (*database_files(source.key).values(), *database_files(source.key, True).values()):
                path = staging / name
                record = databases[source.key]["benchmark"] if BENCHMARK_SUFFIX in name else databases[source.key]
                record.setdefault("sizes", {})[name] = path.stat().st_size
        (staging / MANIFEST_FILE).write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        shutil.rmtree(downloads)
        for path in sorted(staging.iterdir()):
            os.replace(path, root / path.name)
    return manifest


def ec_and_ko_record(references: Sequence[Reference]) -> dict[str, Any]:
    """What the Swiss-Prot references carry per EC number and of the KEGG Orthology (T490), as the manifest records it:
    the entries with an EC, with an experimental EC (``ECO:0000269`` on the EC's own CATALYTIC ACTIVITY line or description
    tag), those whose only experimental evidence is such an EC (the entry's ``experimental`` is False: T445's reading of
    an activity), and the entries and distinct ids of the ``kegg_ko`` cross-references (none on UniProt 2020_06 and later)."""
    metas = [reference.meta for reference in references]
    kegg = [ko for meta in metas for ko in meta.get("kegg_ko") or ()]
    return {
        "entries_with_ec": sum(1 for meta in metas if meta.get("ec")),
        "entries_with_experimental_ec": sum(1 for meta in metas if meta.get("ec_experimental")),
        "entries_with_experimental_ec_and_no_experimental_activity": sum(
            1 for meta in metas if meta.get("ec_experimental") and not meta.get("experimental")
        ),
        "entries_with_kegg_ko": sum(1 for meta in metas if meta.get("kegg_ko")),
        "kegg_ko_ids": len(set(kegg)),
        "kegg_ko_note": "UniProt writes no DR KO cross-reference since release 2020_06; an empty kegg_ko is what the source gives",
    }


def built_pin_staleness(source: ReferenceSource) -> str | None:
    """Why the pinned checksum of the database ``source`` gives cannot be compared with one built here, or ``None`` when it
    can: the pin says what it was computed with (``built_with``), and a builder or a claim-patterns file of another version
    writes another table from the same entries."""
    if not source.built_sha256 or not source.built_with:
        return None
    here = {"builder_version": BUILDER_VERSION, "claim_patterns_version": claim_patterns_record()["version"]}
    moved = [key for key, value in source.built_with.items() if here.get(key) != value]
    if not moved:
        return None
    pinned = ", ".join(f"{key} {source.built_with[key]}" for key in moved)
    found = ", ".join(f"{key} {here.get(key)}" for key in moved)
    return f"the pinned checksum of the {source.title} {source.release} database was computed with {pinned} and this version has {found}"


def claim_patterns_record() -> dict[str, str]:
    """The patterns file the Swiss-Prot claims were read with (T445), as the manifest records it."""
    patterns = claims_mod.load_patterns()
    return {
        "file": f"src/funsuite_bgc_np/resources/refhits/{claims_mod.PATTERNS_FILE}",
        "version": patterns.version,
        "sha256": patterns.sha256,
        "curation_status": patterns.curation_status,
    }


def _parse(source: ReferenceSource, paths: Sequence[Path]) -> tuple[list[Reference], ParseStats]:
    by_name = {path.name: path for path in paths}
    if source.key == MITE.key:
        return parse_mite(by_name["mite_data-1.32.zip"])
    if source.key == SWISSPROT_FUNGI.key:
        return parse_swissprot(by_name["uniprot_sprot_fungi.dat.gz"])
    if source.key == FUNBGCS.key:
        return parse_funbgcs(by_name["proteins.csv"])
    raise ValueError(f"no parser for {source.key}")


def _build_benchmark(
    staging: Path,
    parsed: Mapping[str, tuple[list[Reference], ParseStats, str, list[dict[str, Any]]]],
    databases: dict[str, Any],
    threads: int,
    version: str,
    reporter: PipelineReporter | None,
) -> dict[str, Any]:
    """Benchmark mode (spec §5 rule 5): every database without the leakage list's proteins and their >= 95 %
    identity neighbours. The leakage proteins are the references the list names (sequence key or accession); their
    sequences are searched against every database with the search's own options and every target, and a target at
    >= 95 % identity is a neighbour."""
    leakage = load_leakage()
    direct: dict[str, dict[str, str]] = {key: leakage_matches(refs, leakage) for key, (refs, *_rest) in parsed.items()}
    queries: dict[str, str] = {}
    for key, (refs, *_rest) in parsed.items():
        for reference in refs:
            if reference.ref_id in direct[key]:
                queries.setdefault(sequence_key(reference.sequence), reference.sequence)
    found_keys = set(queries)
    found_accessions = {
        _bare(accession) for key, (refs, *_rest) in parsed.items() for r in refs if r.ref_id in direct[key] for accession in r.accessions
    }
    not_found = sorted(
        entry.seq_key
        for entry in leakage
        if entry.seq_key not in found_keys
        and _bare(entry.protein_accession) not in found_accessions
        and _bare(entry.uniprot_accession) not in found_accessions
    )
    query = staging / "leakage_queries.faa"
    query.write_text("".join(f">{key}\n{queries[key]}\n" for key in sorted(queries)), encoding="utf-8")
    limit = TimeLimit.fixed("diamond blastp (benchmark neighbours)", 7200, f"fixed (funsuite setup --tools {TOOL})")
    excluded_rows: list[tuple[str, str, str]] = []
    for key, (refs, *_rest) in parsed.items():
        excluded = dict(direct[key])
        if queries:
            hits = _run_blastp(staging / f"{key}.dmnd", query, staging / f"neighbours_{key}.tsv", threads, limit, NEIGHBOUR_OPTIONS)
            for hit in sorted(hits, key=lambda h: (h["sseqid"], -h["pident"], h["qseqid"])):
                if hit["pident"] >= BENCHMARK_NEIGHBOUR_MIN_PIDENT and hit["sseqid"] not in excluded:
                    excluded[hit["sseqid"]] = f"neighbour at {hit['pident']:.1f} % identity of leakage protein {hit['qseqid'][:12]}"
            (staging / f"neighbours_{key}.tsv").unlink(missing_ok=True)
        kept = [r for r in refs if r.ref_id not in excluded]
        name = f"{key}{BENCHMARK_SUFFIX}"
        faa = staging / f"{name}.faa"
        with faa.open("w", encoding="utf-8") as handle:
            for reference in kept:
                handle.write(f">{reference.ref_id}\n{reference.sequence}\n")
        _makedb(faa, staging / name, threads)
        databases[key]["benchmark"] = {
            "entries": len(kept),
            "excluded_leakage": sum(1 for reason in excluded.values() if reason.startswith("leakage")),
            "excluded_neighbours": sum(1 for reason in excluded.values() if reason.startswith("neighbour")),
            "fasta_sha256": _sha256(faa),
        }
        excluded_rows.extend((key, ref_id, excluded[ref_id]) for ref_id in sorted(excluded))
        _say(
            f"{TOOL}: {databases[key]['title']} benchmark: {len(kept)} of {len(refs)} kept "
            f"({databases[key]['benchmark']['excluded_leakage']} leakage, {databases[key]['benchmark']['excluded_neighbours']} neighbours left out)",
            reporter,
        )
    query.unlink()
    lines = ["database\treference_id\treason"] + ["\t".join(row) for row in excluded_rows]
    (staging / BENCHMARK_EXCLUDED_FILE).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {
        "leakage_file": f"src/funsuite_bgc_np/resources/refhits/{LEAKAGE_FILE}",
        "leakage_sha256": leakage_sha256(),
        "leakage_proteins": len(leakage),
        "leakage_sequences_searched": len(queries),
        "leakage_not_found": not_found,
        "neighbour_rule": (
            f"a reference that DIAMOND {version} aligns to a leakage protein at >= {BENCHMARK_NEIGHBOUR_MIN_PIDENT:g} % identity "
            f"with the search's options and every target ({' '.join(NEIGHBOUR_OPTIONS)})"
        ),
        "excluded_file": BENCHMARK_EXCLUDED_FILE,
    }


def bootstrap_refhits(reporter: PipelineReporter | None = None) -> Path:
    """``funsuite setup --tools refhits``: download the pinned sources, build the four databases and their benchmark
    databases, write the manifest. An installation that is already complete for these pins is kept. The fungal MIBiG 5.0rc1 set
    is scoped with the NCBI Taxonomy (the ``taxdump`` setup tool, which setup installs first) and fetches the NCBI records of
    the entries MIBiG 4.0's FASTA does not cover (a few dozen requests, at most 3 a second): setup only."""
    root = refhits_root()
    health = check_refhits_health()
    if health.get("ready"):
        _say(f"{TOOL}: present in {root} ({health.get('entries')} reference proteins)", reporter)
        return root
    diamond_binary()
    _say(
        f"{TOOL}: building the characterized-reference databases in {root}: "
        + ", ".join(f"{s.title} {s.release}" for s in SOURCES)
        + f" (about {sum(f.size for s in SOURCES for f in s.files) // 1_000_000} MB to download, and the NCBI nuccore records of "
        f"the MIBiG entries MIBiG 4.0's FASTA does not cover; when UniProt's current release is no longer {SWISSPROT_RELEASE}, about "
        f"{SWISSPROT_ARCHIVE_STREAMED_MB} MB more are streamed from that release's archive, ten to twenty minutes)",
        reporter,
    )
    manifest = build_databases(root, reporter)
    total = sum(record["entries"] for record in manifest["databases"].values())
    _say(f"{TOOL}: {total} reference proteins in {len(manifest['databases'])} DIAMOND databases built in {root} (DIAMOND {manifest['diamond_version']})", reporter)
    return root


def check_refhits_health() -> dict[str, Any]:
    """The pre-flight of the characterized-reference search: DIAMOND, and an installation built by this builder from
    these pins (its manifest: the builder version, every source's release and sha256, the leakage list's sha256) whose
    files are all there at the sizes recorded, with the DIAMOND that is installed (T487: the manifest's ``diamond_version`` is
    the runtime's ``diamond version``). Nothing is downloaded or built; the one process is that version probe."""
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    problem = diamond_problem()
    status["binaries"]["diamond"] = problem is None
    if problem:
        status["ready"] = False
        status["errors"].append(problem)
    root = refhits_root()
    manifest_file = root / MANIFEST_FILE
    status["assets"]["manifest"] = manifest_file.is_file()
    if not manifest_file.is_file():
        status["ready"] = False
        status["errors"].append(f"The characterized-reference databases are not installed ({manifest_file} missing). {SETUP_HINT}{asset_root_hint(TOOL)}")
        return status
    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        status["ready"] = False
        status["errors"].append(f"{manifest_file} cannot be read ({exc}). {SETUP_HINT}")
        return status
    errors = manifest_problems(manifest, root)
    if errors:
        status["ready"] = False
        status["errors"].append("; ".join(errors) + f". {SETUP_HINT}{asset_root_hint(TOOL)}")
    # T487 (comparison row A17): the DIAMOND that searches is the DIAMOND that built these databases
    if problem is None:
        try:
            runtime = diamond_version(TimeLimit.probe("'diamond version' of the characterized-reference pre-flight"))
        except (RuntimeError, OSError) as exc:
            status["ready"] = False
            status["errors"].append(str(exc))
        else:
            status["diamond_version"] = runtime
            mismatch = diamond_build_problem(TOOL, root, manifest.get("diamond_version"), runtime, SETUP_HINT)
            if mismatch:
                status["ready"] = False
                status["errors"].append(mismatch + asset_root_hint(TOOL))
    databases = manifest.get("databases") or {}
    status["entries"] = sum(int((databases.get(s.key) or {}).get("entries") or 0) for s in SOURCES)
    status["diamond_version_at_build"] = manifest.get("diamond_version")
    return status


def manifest_problems(manifest: Mapping[str, Any], root: Path) -> list[str]:
    """What makes an installation not the one these pins build (empty: it is)."""
    errors: list[str] = []
    if manifest.get("builder_version") != BUILDER_VERSION:
        errors.append(f"{root} was built by builder version {manifest.get('builder_version')}, this package's is {BUILDER_VERSION}")
    databases = manifest.get("databases") or {}
    for source in SOURCES:
        record = databases.get(source.key)
        if not record:
            errors.append(f"{root} holds no {source.title} database")
            continue
        pinned = [{"name": p.name, "url": p.url, "size": p.size, "sha256": p.sha256} for p in source.files]
        if record.get("release") != source.release or record.get("files") != pinned:
            errors.append(f"{source.title} in {root} is not release {source.release} as pinned")
        sizes = {**(record.get("sizes") or {}), **((record.get("benchmark") or {}).get("sizes") or {})}
        expected = [*database_files(source.key).values(), *database_files(source.key, True).values()]
        for name in expected:
            path = root / name
            if not path.is_file():
                errors.append(f"{path} is missing")
            elif sizes.get(name) != path.stat().st_size:
                errors.append(f"{path} is not the file its manifest records")
    for source in SOURCES:
        scope = (databases.get(source.key) or {}).get("taxon_scope")
        if scope != TAXON_SCOPE_RECORD[source.key]:
            errors.append(f"the {source.title} database of {root} was built for another taxonomic scope than the package's")
    if manifest.get("reference_taxon_scope") != dict(REFERENCE_TAXON_SCOPE):
        errors.append(f"{root} was built for another reference taxon scope than the package's {dict(REFERENCE_TAXON_SCOPE)}")
    details = (((databases.get(MIBIG.key) or {}).get("parse") or {}).get("details")) or {}
    if (details.get("content_manifest") or {}).get("sha256") != mibig_content_sha256():
        errors.append(f"the MIBiG database of {root} was built against another content manifest than the package's {MIBIG_CONTENT_FILE}")
    if (details.get("taxonomy") or {}).get("source_sha256") != pinned_taxonomy_sha256():
        errors.append(f"the MIBiG database of {root} had its fungal entries chosen with another NCBI Taxonomy than the package's pinned archive")
    recorded = ((databases.get(SWISSPROT_FUNGI.key) or {}).get("claim_patterns") or {}).get("sha256")
    if recorded != claims_mod.load_patterns().sha256:
        errors.append(
            f"the Swiss-Prot claims of {root} were read with other claim patterns than the package's {claims_mod.PATTERNS_FILE}"
        )
    benchmark = manifest.get("benchmark") or {}
    if benchmark.get("leakage_sha256") != leakage_sha256():
        errors.append(f"the benchmark databases of {root} were built from another leakage list than the package's {LEAKAGE_FILE}")
    if not (root / BENCHMARK_EXCLUDED_FILE).is_file():
        errors.append(f"{root / BENCHMARK_EXCLUDED_FILE} is missing")
    return errors
