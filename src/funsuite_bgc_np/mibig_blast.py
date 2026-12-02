# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Upstream notice (AGPL-3.0 sections 4 and 5). The scoring below is derived from antiSMASH 8.0.4
# (github.com/antismash/antismash, tag 8-0-4, commit 8ce7163): antismash/modules/clusterblast/core.py
# and data_structures.py, whose headers say "License: GNU Affero General Public License v3 or
# later". Copyright: the antiSMASH development team (setup.py of that release; the two files carry
# no copyright line of their own). Blin et al., Nucleic Acids Research 2025, 53(W1): W32-W38,
# DOI 10.1093/nar/gkaf334.
# Modified by the FunSuite-BGC-NP contributors in 2026: the upstream functions listed in the
# docstring are translated to FunSuite's data model and reduced to the scoring; the search is the
# real DIAMOND binary. FunSuite-BGC-NP is free software under AGPL-3.0-or-later (LICENSE, NOTICE).

"""antiSMASH KnownClusterBlast scoring of candidate BGCs over real DIAMOND hits.

Runs the real DIAMOND blastp, with the options antiSMASH uses, against the
KnownClusterBlast MIBiG database that ``download-antismash-databases`` installs, then
ranks the reference clusters with antiSMASH's own KnownClusterBlast scoring algorithm.
The scoring is ported line by line from antiSMASH 8.0.4
(``antismash/modules/clusterblast/core.py`` and ``data_structures.py``; Blin et al.,
*Nucleic Acids Research*, 2025, 53(W1): W32-W38, DOI 10.1093/nar/gkaf334):

- ``clusters.txt`` columns ``accession, description, cluster_label, type, tags,
  proteins``; ``tags`` holds the reference locus tags that DIAMOND subjects name and
  ``proteins`` the protein ids (``_load_cluster_data``, core.py:86-113).
- DIAMOND search options (``run_diamond_on_all_regions``, core.py:74-79, plus the
  ``--ignore-warnings`` default of ``common/subprocessing/diamond.py:52-60``).
- Subject id layout ``ACCESSION|cN|start-end|strand|locus_tag|annotation|name``, with an
  optional ``linearised<start>-<end>`` field that shifts the later fields by one
  (``parse_subject``, core.py:272-314).
- One hit per query/subject pair, the first DIAMOND reports (``remove_duplicate_hits``,
  core.py:247-269), then the exclusive thresholds ``perc_ident > 45`` and
  ``perc_coverage > 40`` on rounded identity (``parse_all_clusters``, core.py:317-383,
  called with those limits at known.py:119-121).
- ``similarity = int(100 * |reference hits| / |tags|)`` (``parse_clusterblast_dict``,
  core.py:492-541) and the synteny score (``calculate_synteny_score``, core.py:560-595).
- ``score = hits + core_bonus + core_gene_hits + synteny_score`` with ``core_bonus = 3``
  when any core gene hits (``Score.score``, data_structures.py:195-200); a reference
  needs more than one hit unless it holds a single protein; ranking by
  ``(score, blast_score)`` (``score_clusterblast_output``, core.py:598-645).

Only the scoring is reimplemented: the search is the real DIAMOND binary. Every hit
therefore carries ``method: upstream:antismash-kcb-algorithm@8.0.4``, naming the
upstream algorithm it reproduces; hits read from antiSMASH's own JSON carry
``upstream:antiSMASH@<version>`` instead. The query-side core genes are the tool's own
``core_genes`` (antiSMASH: its rule-defining CDSs). ``--evalue`` defaults to
``TOOL_DEFAULTS["mibig_blast"]["evalue"]``, which equals antiSMASH's fixed 1e-5 (``KCB_EVALUE``);
another value makes the search, and hence the ranking, differ from antiSMASH's.

Every summary JSON records the search that made it (``search``: E-value, database content,
query proteins, the shape of its hit records ``record_format``; :func:`mibig_search_record`). Consolidation writes its own summary into its
output directory and reuses the ``mibig_blast`` rule's summary only when that record matches
(:func:`reusable_mibig_rankings`, T98). ``search.diagnostics`` (:func:`mibig_search_diagnostics`,
T109) adds what was queried, what DIAMOND returned and what each filter removed, so that "no hit"
tells "nothing was queried" from "DIAMOND returned nothing" and "everything was filtered"; it is an
output, not part of the reuse key. Its per-BGC rows also say where the query proteins came from
and what could not be used (T114): ``region_gbk_problem`` (a region GenBank that cannot be read,
so another source replaced it) and ``untranslatable_cds`` (each CDS left out for lack of a
translation, with its reason); both are warned once per BGC.

Rule:
All database lookups check local disk only. If the required database files are
missing, fails upfront with diagnostic instructions to run 'funsuite setup'.
"""

from __future__ import annotations

import csv
import hashlib
import json
import logging
import os
import shutil
import sys
import tempfile
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any

from Bio import SeqIO
from Bio.SeqRecord import SeqRecord

from .defaults import TOOL_DEFAULTS, resolve_cpus
from .mining import antismash_database_dir
from .reporting import PipelineReporter, TimeLimit, run_process
from .tool_assets import HOME, default_asset_root
from .tool_envs import env_bin_dir, unset_variable_note

#: The environment that carries DIAMOND for KnownClusterBlast (the root environment does not)
#: and the variable naming its prefix (or ``bin/``).
MIBIG_BLAST_ENV_FILE = "workflow/envs/mibig_blast.yaml"
MIBIG_BLAST_ENV_NAME = "funsuite-mibig-blast"
MIBIG_BLAST_ENV_VAR = "FUNSUITE_MIBIG_BLAST_ENV"

#: antiSMASH release whose KnownClusterBlast scoring this module ports.
KCB_ALGORITHM_VERSION = "8.0.4"
#: Provenance label stamped on every hit scored here (``docs/data_dictionary.md`` §0).
KCB_METHOD = f"upstream:antismash-kcb-algorithm@{KCB_ALGORITHM_VERSION}"
#: Shape of the hit records a summary's ``bgcs`` hold. 2 (T164): every ``synteny_genes`` pair also carries
#: the reference gene's ``target_start`` / ``target_end`` / ``target_strand``; a summary written before has
#: no ``record_format`` and its pairs have none of them. 3 (T479): the record also carries ``ref_genes_total``, the
#: reference cluster's gene count (``len(tags)``, the denominator of ``similarity``), which the one-to-one similarity and
#: the label eligibility of ``consolidation.mibig_label`` need and no pairing gives. It is a reuse field
#: (:data:`MIBIG_REUSE_FIELDS`): the same search made by the older code would give rankings without them.
KCB_RECORD_FORMAT = 3
#: Exclusive lower bounds antiSMASH applies to KnownClusterBlast hits (known.py:119-121).
KCB_MIN_PERC_IDENTITY = 45
KCB_MIN_SEQ_COVERAGE = 40.0
#: antiSMASH's fixed DIAMOND E-value and target limit (core.py:74-79). ``KCB_EVALUE`` is the
#: upstream value, kept as the reference: FunSuite's default is ``TOOL_DEFAULTS["mibig_blast"]
#: ["evalue"]``, which equals it (pinned by ``tests/test_workflow_patterns.py``, T97).
KCB_EVALUE = 1e-5
KCB_MAX_TARGET_SEQS = 10000
#: A multi-protein reference needs at least this many query proteins with a hit to be ranked
#: (:func:`rank_reference_clusters`, the port of ``score_clusterblast_output``); a single-protein
#: reference is exempt.
KCB_MIN_QUERY_HITS = 2
#: Reference clusters kept per BGC in ``metadata["mibig_hits"]``.
KCB_HITS_KEPT = 10
#: Shortest translation (amino acids) FunSuite sends to DIAMOND; shorter proteins are dropped.
MIN_QUERY_PROTEIN_LENGTH = 10
#: Separator between the BGC key and the CDS name in DIAMOND query ids.
QUERY_ID_SEPARATOR = "___"
#: Score columns of the ``<sample>_mibig_blast.tsv`` summary, in order.
KCB_SUMMARY_SCORE_FIELDS = (
    "similarity",
    "score",
    "hits",
    "core_gene_hits",
    "core_bonus",
    "synteny_score",
    "blast_score",
    "data_version",
)
#: Fields of a summary's ``search`` record (:func:`mibig_search_record`) that must equal those of
#: a new search for its rankings to be reused (T98): the scoring, the E-value, the content of the
#: KnownClusterBlast database and the query proteins with their core genes. The database
#: directory and the query count are recorded but not compared; the thread count is neither, and
#: nor is ``only``, the directories the queries were read from (T148): the rankings are a function
#: of the queries, so a summary made from other directories that gave the same queries stands for
#: this search, and one made from the same directories that gave others (a tool run again) does not.
MIBIG_REUSE_FIELDS = (
    "method",
    "evalue",
    "data_version",
    "proteins_dmnd_sha256",
    "clusters_txt_sha256",
    "queries_sha256",
    "record_format",
)

logger = logging.getLogger(__name__)


@dataclass
class MibigClusterDef:
    """One reference cluster of antiSMASH's KnownClusterBlast ``clusters.txt``.

    The file is tab-separated: ``accession``, ``description``, ``cluster_label``,
    ``type``, ``tags`` and ``proteins``. ``tags`` lists the reference locus tags in
    cluster order (the names DIAMOND subjects carry, and the similarity denominator);
    ``proteins`` lists the protein ids.
    """

    accession: str
    description: str
    cluster_label: str
    cluster_type: str
    tags: list[str] = field(default_factory=list)
    proteins: list[str] = field(default_factory=list)

    @property
    def name(self) -> str:
        """antiSMASH's ``ReferenceCluster.get_name()``: ``<accession>_<cluster_label>``."""
        return f"{self.accession}_{self.cluster_label}"


@dataclass
class KcbSubject:
    """One DIAMOND subject, as antiSMASH's ``parse_subject`` builds it (core.py:272-314)."""

    name: str
    genecluster: str
    start: int
    end: int
    strand: str
    annotation: str
    perc_ident: int
    blastscore: int
    perc_coverage: float
    evalue: float
    locus_tag: str


class KcbQuery:
    """antiSMASH's ``Query`` (data_structures.py:142-164) over FunSuite query ids.

    A query id is ``<bgc_key>___<cds name>``: the BGC key plays the part of antiSMASH's
    region number and the CDS name that of its ``Query.id``.
    """

    def __init__(self, entry: str, index: int) -> None:
        self.bgc_key, self.id = split_query_id(entry)
        self.entry = entry
        self.index = index
        self.subjects: dict[str, KcbSubject] = {}
        self.cluster_name_to_subjects: dict[str, list[KcbSubject]] = {}

    def add_subject(self, subject: KcbSubject) -> None:
        self.subjects[subject.name] = subject
        self.cluster_name_to_subjects.setdefault(subject.genecluster, []).append(subject)

    def get_subjects_by_cluster(self, cluster_name: str) -> list[KcbSubject]:
        return self.cluster_name_to_subjects.get(cluster_name, [])


@dataclass
class KcbScore:
    """antiSMASH's multi-part ``Score`` (data_structures.py:167-206)."""

    hits: int = 0
    core_gene_hits: int = 0
    blast_score: float = 0.0
    synteny_score: int = 0
    similarity: int = -1
    scored_pairings: list[tuple[KcbQuery, KcbSubject]] = field(default_factory=list)

    @property
    def core_bonus(self) -> int:
        return 3 if self.core_gene_hits else 0

    @property
    def score(self) -> int:
        return self.hits + self.core_bonus + self.core_gene_hits + self.synteny_score

    def sort_score(self) -> tuple[int, float]:
        return (self.score, self.blast_score)


@dataclass
class KcbBgcCounts:
    """What the DIAMOND rows and the reference clusters of one BGC went through (T109).

    Filled by :func:`group_hits_by_bgc` and :func:`rank_reference_clusters` while they make the
    ranking, never recomputed: rows ``raw_rows`` = ``duplicate_rows`` + ``removed_by_identity`` +
    ``removed_by_coverage`` + ``removed_by_both`` + ``rows_kept``, and ``references_with_rows`` =
    the three ``references_dropped_*`` + ``references_ranked``.
    """

    raw_rows: int = 0
    queries_with_raw_rows: int = 0
    duplicate_rows: int = 0
    removed_by_identity: int = 0
    removed_by_coverage: int = 0
    removed_by_both: int = 0
    rows_kept: int = 0
    queries_with_rows_kept: int = 0
    references_with_rows: int = 0
    references_dropped_no_scored_pairing: int = 0
    references_dropped_single_query_hit: int = 0
    references_dropped_subject_rule: int = 0
    references_ranked: int = 0


def split_query_id(query_id: str) -> tuple[str, str]:
    """Split a ``<bgc_key>___<cds name>`` DIAMOND query id into its two parts."""
    bgc_key, sep, cds_name = query_id.partition(QUERY_ID_SEPARATOR)
    if not sep:
        raise ValueError(f"DIAMOND query id {query_id!r} lacks the '{QUERY_ID_SEPARATOR}' separator")
    return bgc_key, cds_name


def resolve_binary(binary_name: str) -> str | None:
    """Resolve ``binary_name`` in the ``funsuite-mibig-blast`` env when ``FUNSUITE_MIBIG_BLAST_ENV``
    is set (strict), else in ``sys.prefix/bin`` or on PATH (inside that env or its rule env)."""
    env_bin = env_bin_dir(MIBIG_BLAST_ENV_VAR)
    if env_bin is not None:
        return shutil.which(binary_name, path=str(env_bin))
    bin_dir = Path(sys.prefix) / "bin"
    candidate = bin_dir / binary_name
    if candidate.is_file() and os.access(candidate, os.X_OK):
        return str(candidate)
    return shutil.which(binary_name)


def latest_database_version(database_dir: Path) -> str | None:
    """Newest ``X.Y`` version sub-directory, as antiSMASH's ``find_latest_database_version``.

    Mirrors ``antismash/common/path.py:109-141`` except that names not in version form are
    ignored rather than raised on. Returns ``None`` when there is no version directory.
    """
    versions: list[tuple[tuple[float, ...], str]] = []
    if not database_dir.is_dir():
        return None
    for child in database_dir.iterdir():
        if not child.is_dir() or not any(child.iterdir()):
            continue
        try:
            versions.append((tuple(map(float, child.name.split("."))), child.name))
        except ValueError:
            continue
    return max(versions)[1] if versions else None


def antismash_default_database_dir() -> Path | None:
    """The ``--databases`` root every FunSuite antiSMASH run uses (``mining.antismash_database_dir``).

    It lies outside every environment, so it is found from the ``funsuite-mibig-blast``
    environment too, where antiSMASH is not installed.
    """
    return antismash_database_dir()


def diamond_binary_problem() -> str | None:
    """Pre-flight diagnostic for the ``diamond`` binary (:func:`resolve_binary`), or ``None``."""
    if resolve_binary("diamond"):
        return None
    env_bin = env_bin_dir(MIBIG_BLAST_ENV_VAR)
    if env_bin is not None:
        return (
            f"{MIBIG_BLAST_ENV_VAR} names {env_bin}, which lacks 'diamond'. Point it at the prefix "
            f"(or bin/) of the conda env '{MIBIG_BLAST_ENV_NAME}' created from {MIBIG_BLAST_ENV_FILE}. "
            "Nothing is installed at run time."
        )
    return (
        "DIAMOND ('diamond') was not found in this environment and "
        f"{MIBIG_BLAST_ENV_VAR} is not set. KnownClusterBlast scoring needs it: DIAMOND lives in "
        f"the conda env '{MIBIG_BLAST_ENV_NAME}' ({MIBIG_BLAST_ENV_FILE}), which 'funsuite setup' "
        f"creates and stores in {MIBIG_BLAST_ENV_VAR}.{unset_variable_note(MIBIG_BLAST_ENV_VAR)} "
        "Nothing is installed at run time."
    )


def diamond_build_problem(tool: str, root: Path, recorded: object, runtime: str, setup_hint: str) -> str | None:
    """Why the DIAMOND databases a setup tool installed in ``root`` are not searched by this runtime's DIAMOND (``None``:
    they are; T487, annotation pack of 2026-10-28, comparison row A17).

    ``recorded`` is the ``diamond_version`` the tool's manifest wrote when ``funsuite setup`` built the ``.dmnd`` files with
    the DIAMOND of the ``funsuite-mibig-blast`` env, ``runtime`` the version that env's DIAMOND prints now. The two must be
    equal: a search is reproducible only by the DIAMOND that built its databases, and the runner's cache key records the
    runtime version, so two installs would otherwise search the same references with different releases. The message names
    both versions and the way out (``setup_hint``: the tool's own ``funsuite setup --tools <tool>``, which builds the
    databases again with the DIAMOND installed, or an env whose DIAMOND is the recorded one). A manifest that records no
    version is refused too: nothing says which DIAMOND built it."""
    if isinstance(recorded, str) and recorded.strip() and recorded == runtime:
        return None
    if not isinstance(recorded, str) or not recorded.strip():
        return (
            f"the {tool} DIAMOND databases in {root} record no DIAMOND version of their build, so they cannot be tied to the "
            f"DIAMOND {runtime} of the env '{MIBIG_BLAST_ENV_NAME}'. {setup_hint} Setup builds them again with the DIAMOND now installed."
        )
    return (
        f"the {tool} DIAMOND databases in {root} were built with DIAMOND {recorded}, but the DIAMOND of the env "
        f"'{MIBIG_BLAST_ENV_NAME}' is {runtime}: a search must use the DIAMOND release that built its databases. {setup_hint} "
        f"Setup builds them again with the DIAMOND now installed; or point {MIBIG_BLAST_ENV_VAR} at an env whose DIAMOND is {recorded}."
    )


def _knownclusterblast_dir(candidate: Path) -> Path | None:
    """Directory holding ``proteins.dmnd`` and ``clusters.txt`` under ``candidate``.

    ``candidate`` may be that directory itself, antiSMASH's ``knownclusterblast`` folder
    or an antiSMASH ``--databases`` root; the newest version directory is taken, as
    antiSMASH does (``_get_datafile_path``, known.py:28-40).
    """
    for root in (candidate, candidate / "knownclusterblast"):
        if (root / "proteins.dmnd").is_file() and (root / "clusters.txt").is_file():
            return root
        version = latest_database_version(root)
        if version:
            versioned = root / version
            if (versioned / "proteins.dmnd").is_file() and (versioned / "clusters.txt").is_file():
                return versioned
    return None


def default_database_candidates() -> list[Path]:
    """Where the KnownClusterBlast database is looked for when none is named, in order:
    ``~/.funsuite/mibig`` (:func:`tool_assets.default_asset_root`; T131), then the antiSMASH
    database root ``funsuite setup`` fills, when there is one."""
    candidates = [default_asset_root("mibig", HOME)]
    antismash_root = antismash_default_database_dir()
    if antismash_root:
        candidates.append(antismash_root)
    return candidates


def find_mibig_database(custom_dir: Path | None = None) -> tuple[Path, Path, Path]:
    """Locate the KnownClusterBlast DIAMOND database, FASTA and cluster definitions.

    An explicit directory is used alone, never replaced by a default: ``custom_dir``
    (``--mibig-dir``), else ``FUNSUITE_MIBIG_DIR`` / ``MIBIG_DB_DIR`` (which the
    ``mibig_blast.database_dir`` workflow key sets). Without one, ``~/.funsuite/mibig`` and then
    the antiSMASH database root that ``funsuite setup`` fills (``FUNSUITE_ANTISMASH_DIR``, else
    ``third_party/antismash/databases``) are searched. Each may name the KnownClusterBlast
    version directory or an antiSMASH ``--databases`` root.

    Returns:
        tuple[Path, Path, Path]: (proteins.dmnd, proteins.fasta, clusters.txt)

    Raises:
        FileNotFoundError: If database files are missing.
    """
    explicit = custom_dir or os.environ.get("FUNSUITE_MIBIG_DIR") or os.environ.get("MIBIG_DB_DIR")
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit).expanduser())
    else:
        candidates.extend(default_database_candidates())

    for candidate in candidates:
        kcb_dir = _knownclusterblast_dir(candidate)
        if kcb_dir:
            return kcb_dir / "proteins.dmnd", kcb_dir / "proteins.fasta", kcb_dir / "clusters.txt"

    if explicit:
        raise FileNotFoundError(
            f"MIBiG KnownClusterBlast database not found in {candidates[0]}, the directory named "
            "by --mibig-dir, FUNSUITE_MIBIG_DIR / MIBIG_DB_DIR or the mibig_blast.database_dir "
            "workflow key: it holds neither proteins.dmnd + clusters.txt nor an antiSMASH "
            "database root with knownclusterblast/<version>. An explicit directory is never "
            "replaced by the default one. Point it at the antiSMASH databases 'funsuite setup' "
            f"downloaded ({antismash_default_database_dir()}), or unset it."
        )
    searched = ", ".join(str(c) for c in candidates)
    raise FileNotFoundError(
        "MIBiG KnownClusterBlast database not found on local disk "
        f"(searched: {searched}). FunSuite enforces that all databases must be configured "
        "during installation.\nPlease run 'funsuite setup', which downloads the antiSMASH "
        "databases with KnownClusterBlast, or point --mibig-dir, FUNSUITE_MIBIG_DIR or "
        "FUNSUITE_ANTISMASH_DIR at an existing antiSMASH database root (antiSMASH's --databases)."
    )


def kcb_data_version(clusters_file: Path) -> str | None:
    """KnownClusterBlast database version, e.g. ``"4.0"`` (antiSMASH's own, the name of its directory) or, for the data
    ``funsuite setup --tools kcb_mibig5`` builds from MIBiG 5.0rc1 (T536), the release its manifest says,
    ``"5.0rc1 (pre-release)"``: the directory is named ``5.0`` because antiSMASH reads only numbers, and the label is never
    guessed from that number."""
    directory = Path(clusters_file).parent
    try:
        tuple(map(float, directory.name.split(".")))
    except ValueError:
        return None
    from .kcb_mibig5 import release_label

    return release_label(directory) or directory.name


def parse_mibig_clusters_txt(clusters_file: Path) -> dict[str, MibigClusterDef]:
    """Parse ``clusters.txt`` as antiSMASH's ``_load_cluster_data`` (core.py:86-113).

    Keyed by ``<accession>_<cluster_label>``, the name DIAMOND subjects resolve to.
    """
    clusters: dict[str, MibigClusterDef] = {}
    text = Path(clusters_file).read_text(encoding="utf-8")
    for line in text.splitlines():
        if "\t" not in line:
            continue
        tabs = line.split("\t")
        if len(tabs) < 6:
            raise ValueError(f"{clusters_file}: expected 6 tab-separated columns, got {len(tabs)}: {line!r}")
        proteins = tabs[5].split(";")
        if not proteins[-1]:
            proteins.pop(-1)
        cdef = MibigClusterDef(
            accession=tabs[0],
            description=tabs[1],
            cluster_label=tabs[2],
            cluster_type=tabs[3],
            tags=tabs[4].split(";"),
            proteins=proteins,
        )
        clusters[cdef.name] = cdef
    return clusters


@dataclass
class ExtractedProteins:
    """The query proteins of one BGC and the CDS that were not sent (T109, T114).

    ``source`` is where they came from: ``region_gbk`` (the region's own GenBank file) or
    ``assembly`` (the CDS overlapping the span in the assembly); ``None`` when nothing was found.
    There is no third source (T366): the parsers' ``RawBGC.gene_annotations`` hold gene roles, no
    protein. The three ``dropped_*`` counters cover every source tried for the BGC.
    ``untranslatable`` lists the CDS behind ``dropped_no_translation`` (``cds``, the ``source`` it
    was read from and the ``reason``). ``region_gbk_problem`` says why the region's GenBank file
    could not be used (``"<file>: <error>"``) when the BGC has one, so the proteins come from
    another source.
    """

    proteins: list[tuple[str, str]] = field(default_factory=list)
    source: str | None = None
    dropped_no_translation: int = 0
    dropped_too_short: int = 0
    dropped_duplicate_name: int = 0
    untranslatable: list[dict[str, str]] = field(default_factory=list)
    region_gbk_problem: str | None = None


def _feature_translation(feat: Any, sequence: Any) -> tuple[str, str]:
    """``(protein, "")`` of a CDS: its ``/translation``, else the one :func:`derive_cds_translation` derives from its nucleotides.

    The fallback is the package's one translator (T444): Biopython's own translation of the CDS in transcript order, honouring the
    feature's ``/codon_start`` and ``/transl_table`` (the standard table from the first base was read before, so a CDS with a
    ``/codon_start`` of 2 or 3, or a non-standard table, sent DIAMOND a wrong protein). It invents nothing: a trailing partial codon is
    dropped, one terminal stop is stripped, and a CDS with an internal stop codon, an invalid ``/codon_start``, a codon that is no
    nucleotide triplet, a location on another sequence or on no strand has no protein. ``("", reason)`` then; the reason is recorded
    for the BGC (``ExtractedProteins.untranslatable``), never dropped silently. A CDS flagged ``/pseudo`` or ``/pseudogene`` with no
    ``/translation`` has none either (BGC Annotate's loader makes the same decision).
    """
    declared = feat.qualifiers.get("translation", [None])[0]
    if declared:
        return declared, ""
    if not feat.location:
        return "", "no /translation and no location to translate"
    # Imported here: consolidation.etl imports this module at import time.
    from .consolidation.genome_io import derive_cds_translation, feature_is_pseudo

    if feature_is_pseudo(feat):
        return "", "no /translation and the CDS is flagged /pseudo or /pseudogene"
    protein, reason = derive_cds_translation(feat, sequence)
    if protein is None:
        return "", f"no /translation and none can be derived: {reason}"
    return protein, ""


def collect_bgc_cds_proteins(
    bgc_id: str,
    raw_bgc: Any,
    assembly_records: dict[str, SeqRecord] | None = None,
) -> ExtractedProteins:
    """The (query_id, translation) tuples of all CDS in a candidate BGC, with what was dropped.

    CDS names follow antiSMASH's ``CDSFeature.get_name()`` order (locus_tag, gene,
    protein_id) so that they match the tools' ``core_genes``; a name seen twice in one
    BGC is kept once. A CDS without a translation (none in the record and none from its
    nucleotides), a protein shorter than :data:`MIN_QUERY_PROTEIN_LENGTH` and a repeated name are
    dropped, and counted in the result; the CDS without a translation are listed with their
    reason (``untranslatable``).

    A region GenBank file the BGC names that cannot be read (missing, malformed, or holding no CDS)
    is not silently replaced: ``region_gbk_problem`` holds the file and the error, and the
    proteins come from the next source (T114). Nothing from a file that failed part-way is kept.

    The proteins come from the region's own GenBank file, else from the CDS of the assembly that
    overlap the span; a BGC that has neither has no query protein. ``RawBGC.gene_annotations`` is
    not a source (T366): the antiSMASH and CoreFinder parsers fill it with gene roles only
    (``is_core``, ``is_tailoring``, ``function``), never a translation.
    """
    found = ExtractedProteins()
    cds_list = found.proteins
    seen: set[str] = set()

    def _add(name: str, translation: str, source: str, why: str = "") -> None:
        query_id = f"{bgc_id}{QUERY_ID_SEPARATOR}{name}"
        if not translation:
            found.dropped_no_translation += 1
            found.untranslatable.append({"cds": name, "source": source, "reason": why or "no translation"})
        elif len(translation) < MIN_QUERY_PROTEIN_LENGTH:
            found.dropped_too_short += 1
        elif query_id in seen:
            found.dropped_duplicate_name += 1
        else:
            seen.add(query_id)
            cds_list.append((query_id, translation))

    def _cds_name(feat: Any) -> str | None:
        for key in ("locus_tag", "gene", "protein_id"):
            value = feat.qualifiers.get(key, [None])[0]
            if value:
                return value
        return None

    # 1. If raw_bgc has an associated .gbk file, read features directly
    gbk_path = getattr(raw_bgc, "gbk_path", None)
    if gbk_path:
        region_cds: list[tuple[str | None, str, str]] = []
        try:
            for rec in SeqIO.parse(str(gbk_path), "genbank"):
                for feat in rec.features:
                    if feat.type == "CDS":
                        translation, why = _feature_translation(feat, rec.seq)
                        region_cds.append((_cds_name(feat), translation, why))
        except (OSError, ValueError) as exc:  # a missing file; Biopython's parse errors and UnicodeDecodeError
            region_cds = []
            found.region_gbk_problem = f"{gbk_path}: {type(exc).__name__}: {exc}"
        else:
            if not region_cds:
                found.region_gbk_problem = f"{gbk_path}: it holds no CDS feature (empty, not GenBank, or no genes)"
        for name, translation, why in region_cds:
            _add(name or f"{bgc_id}_cds_{len(cds_list)+1}", translation, "region_gbk", why)
        if cds_list:
            found.source = "region_gbk"
            return found

    # 2. If assembly record is available, slice CDS within [start, end]
    scaffold = getattr(raw_bgc, "scaffold", "")
    start = int(getattr(raw_bgc, "start", 1))
    end = int(getattr(raw_bgc, "end", start))
    if assembly_records and scaffold in assembly_records:
        rec = assembly_records[scaffold]
        for feat in rec.features:
            if feat.type == "CDS" and feat.location:
                f_start = int(feat.location.start) + 1
                f_end = int(feat.location.end)
                if f_start <= end and f_end >= start:
                    lt = _cds_name(feat) or f"{scaffold}_{f_start}_{f_end}"
                    translation, why = _feature_translation(feat, rec.seq)
                    _add(lt, translation, "assembly", why)
        if cds_list:
            found.source = "assembly"
    return found


def extract_bgc_cds_proteins(
    bgc_id: str,
    raw_bgc: Any,
    assembly_records: dict[str, SeqRecord] | None = None,
) -> list[tuple[str, str]]:
    """Extract (query_id, translation_seq) tuples for all CDS in a candidate BGC.

    The proteins of :func:`collect_bgc_cds_proteins`, without its drop counts.
    """
    return collect_bgc_cds_proteins(bgc_id, raw_bgc, assembly_records).proteins


def diamond_command(
    diamond_bin: str,
    query_fasta: Path,
    dmnd_path: Path,
    out_path: Path,
    tmp_dir: Path,
    evalue: float = TOOL_DEFAULTS["mibig_blast"]["evalue"],
    threads: int | None = None,
) -> list[str]:
    """The DIAMOND blastp invocation antiSMASH's KnownClusterBlast makes (core.py:74-82).

    ``--outfmt 6`` is BLAST tabular output with its 12 default columns; ``--out`` and
    ``--quiet`` only redirect output.
    """
    return [
        diamond_bin,
        "blastp",
        "--db",
        str(dmnd_path),
        "--query",
        str(query_fasta),
        "--compress",
        "0",
        "--max-target-seqs",
        str(KCB_MAX_TARGET_SEQS),
        "--evalue",
        str(evalue),
        "--outfmt",
        "6",
        "--threads",
        str(resolve_cpus(threads)),
        "--tmpdir",
        str(tmp_dir),
        "--ignore-warnings",
        "--out",
        str(out_path),
        "--quiet",
    ]


def run_diamond_search(
    query_fasta: Path,
    dmnd_path: Path,
    evalue: float = TOOL_DEFAULTS["mibig_blast"]["evalue"],
    threads: int | None = None,
    time_limit: TimeLimit | None = None,
) -> list[dict[str, Any]]:
    """Run DIAMOND blastp against the KnownClusterBlast database; hits in output order.

    ``time_limit`` bounds the run (default: a fresh ``TOOL_TIMEOUTS_MIN["mibig_blast"]``
    budget); past it DIAMOND is killed and ``ToolTimeoutError`` raised (T88).

    Raises:
        RuntimeError: If ``diamond`` is not installed or exits with an error. There is no
            NCBI blastp fallback: antiSMASH searches with DIAMOND, and another aligner would
            yield other hits.
    """
    diamond_bin = resolve_binary("diamond")
    if not diamond_bin:
        raise RuntimeError(str(diamond_binary_problem()))
    with tempfile.TemporaryDirectory() as tmp:
        out_path = Path(tmp) / "hits.m8"
        cmd = diamond_command(
            diamond_bin, query_fasta, dmnd_path, out_path, Path(tmp), evalue=evalue, threads=threads
        )
        limit = time_limit or TimeLimit.start("mibig_blast", tool="DIAMOND (MIBiG search)")
        result = run_process(cmd, capture_output=True, text=True, check=False, limit=limit)
        if result.returncode != 0:
            raise RuntimeError(
                f"DIAMOND blastp failed (exit {result.returncode}): {result.stderr.strip()[-500:]}"
            )
        return parse_blast_tabular(out_path)


def parse_blast_tabular(tsv_path: Path) -> list[dict[str, Any]]:
    """Parse standard blast outfmt 6 tabular records."""
    hits: list[dict[str, Any]] = []
    if not tsv_path.is_file():
        return hits

    with open(tsv_path, encoding="utf-8") as fh:
        for line in fh:
            parts = line.strip().split("\t")
            if len(parts) < 12:
                continue
            hits.append(
                {
                    "qseqid": parts[0],
                    "sseqid": parts[1],
                    "pident": float(parts[2]),
                    "length": int(parts[3]),
                    "mismatch": int(parts[4]),
                    "gapopen": int(parts[5]),
                    "qstart": int(parts[6]),
                    "qend": int(parts[7]),
                    "sstart": int(parts[8]),
                    "send": int(parts[9]),
                    "evalue": float(parts[10]),
                    "bitscore": float(parts[11]),
                }
            )
    return hits


def parse_kcb_subject(hit: dict[str, Any], query_length: int) -> KcbSubject:
    """Build a :class:`KcbSubject` from one DIAMOND row (``parse_subject``, core.py:272-314).

    Identity and bit score are rounded half up to integers; coverage is the alignment
    length over the query length. The subject id splits on every ``|``, so an annotation
    that itself contains ``|`` shifts the trailing name exactly as it does in antiSMASH.
    """
    subject_parts = str(hit["sseqid"]).split("|")
    shift = 1 if subject_parts[4].startswith("linearised") else 0
    subject = subject_parts[4 + shift]
    if subject == "no_locus_tag":
        subject = subject_parts[6 + shift]
    locus_tag = subject_parts[6 + shift] if len(subject_parts) > 6 + shift else ""
    start, end = subject_parts[2].split("-")[:2]
    return KcbSubject(
        name=subject,
        genecluster=f"{subject_parts[0]}_{subject_parts[1]}",
        start=int(start),
        end=int(end),
        strand=subject_parts[3],
        annotation=subject_parts[5 + shift],
        perc_ident=int(float(hit["pident"]) + 0.5),
        blastscore=int(float(hit["bitscore"]) + 0.5),
        perc_coverage=(float(hit["length"]) / query_length) * 100,
        evalue=float(hit["evalue"]),
        locus_tag=locus_tag,
    )


def remove_duplicate_hits(blast_hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep the first row of every query/subject pair (``remove_duplicate_hits``, core.py:247-269)."""
    seen: set[tuple[str, str]] = set()
    deduplicated = []
    for hit in blast_hits:
        pair = (hit["qseqid"], hit["sseqid"])
        if pair not in seen:
            seen.add(pair)
            deduplicated.append(hit)
    return deduplicated


def group_hits_by_bgc(
    blast_hits: list[dict[str, Any]],
    query_lengths: dict[str, int],
    min_perc_identity: float = KCB_MIN_PERC_IDENTITY,
    min_seq_coverage: float = KCB_MIN_SEQ_COVERAGE,
    counts: dict[str, KcbBgcCounts] | None = None,
) -> dict[str, dict[str, list[KcbQuery]]]:
    """Group filtered hits per BGC and reference cluster (``parse_all_clusters``, core.py:317-383).

    Query indices count the queries with a passing hit, from 0 within each BGC, in
    DIAMOND output order; the synteny score is computed over these indices. A query is
    appended to a reference cluster's list once per subject it hits there, as upstream.

    ``counts`` (T109), when given, receives per BGC key how many rows DIAMOND reported, how many
    of them repeated a query/subject pair and how many each threshold removed. It changes nothing
    else.
    """
    queries: dict[str, KcbQuery] = {}
    clusters: dict[str, list[KcbQuery]] = {}
    current_query: KcbQuery | None = None
    clusters_by_bgc: dict[str, dict[str, list[KcbQuery]]] = {}

    if counts is not None:
        queries_with_rows: set[str] = set()
        for hit in blast_hits:
            tally = counts.setdefault(split_query_id(hit["qseqid"])[0], KcbBgcCounts())
            tally.raw_rows += 1
            if hit["qseqid"] not in queries_with_rows:
                queries_with_rows.add(hit["qseqid"])
                tally.queries_with_raw_rows += 1

    for hit in remove_duplicate_hits(blast_hits):
        query = hit["qseqid"]
        if query not in query_lengths:
            raise KeyError(f"DIAMOND reported query {query!r}, which was not in the query FASTA")
        subject = parse_kcb_subject(hit, query_lengths[query])
        low_identity = subject.perc_ident <= min_perc_identity
        low_coverage = subject.perc_coverage <= min_seq_coverage
        if low_identity or low_coverage:
            if counts is not None:
                tally = counts[split_query_id(query)[0]]
                if low_identity and low_coverage:
                    tally.removed_by_both += 1
                elif low_identity:
                    tally.removed_by_identity += 1
                else:
                    tally.removed_by_coverage += 1
            continue
        if counts is not None:
            counts[split_query_id(query)[0]].rows_kept += 1

        if query not in queries:
            current_query = KcbQuery(query, len(queries))
            if current_query.bgc_key not in clusters_by_bgc:
                queries = {}
                clusters = {}
                current_query.index = 0
                clusters_by_bgc[current_query.bgc_key] = clusters
            queries[query] = current_query
            if counts is not None:
                counts[current_query.bgc_key].queries_with_rows_kept += 1

        assert current_query is not None
        clusters.setdefault(subject.genecluster, []).append(current_query)
        current_query.add_subject(subject)

    if counts is not None:
        for tally in counts.values():
            tally.duplicate_rows = tally.raw_rows - (
                tally.removed_by_identity + tally.removed_by_coverage + tally.removed_by_both + tally.rows_kept
            )
    return clusters_by_bgc


def score_reference_cluster(
    queries: list[KcbQuery],
    reference: MibigClusterDef,
    core_genes: set[str],
) -> tuple[KcbScore, list[tuple[int, int]], list[bool]]:
    """Score one reference cluster (``parse_clusterblast_dict``, core.py:492-541)."""
    result = KcbScore()
    hitpositions: list[tuple[int, int]] = []
    hitposcorelist: list[bool] = []
    cluster_locii = reference.tags
    reference_hits: set[str] = set()
    for query in queries:
        querynrhits = 0
        for subject in query.get_subjects_by_cluster(reference.name):
            reference_hits.add(subject.name)
            if subject.name not in cluster_locii:
                continue
            index_pair = (query.index, cluster_locii.index(subject.name))
            if index_pair in hitpositions:
                continue
            querynrhits += 1
            result.blast_score += subject.blastscore
            result.scored_pairings.append((query, subject))
            hitpositions.append(index_pair)
        if querynrhits:
            result.hits += 1
            hit_value = False
            if query.id in core_genes:
                result.core_gene_hits += 1
                hit_value = True
            hitposcorelist.extend([hit_value] * querynrhits)
    similarity = int(100 * len(reference_hits) / len(cluster_locii))
    if not 0 <= similarity <= 100:
        raise ValueError(f"Similarity ({similarity}) out of bounds (0-100) for {reference.name}")
    result.similarity = similarity
    return result, hitpositions, hitposcorelist


def calculate_synteny_score(
    hitgroups: dict[int, list[int]],
    hitpositions: list[tuple[int, int]],
    core_genes_found: list[bool],
) -> int:
    """Synteny score of one ranking (``calculate_synteny_score``, core.py:560-595).

    Each consecutive pair of scored hits whose query and subject indices both step by the
    same distance (< 2) adds 1, and 1 more when either hit is a core gene; each query and
    each subject is scored at most once.
    """
    scored_queries: set[int] = set()
    scored_hits: set[int] = set()
    synteny_score = 0
    for i, pos in enumerate(hitpositions[:-1]):
        query, subject = pos
        next_query, next_subject = hitpositions[i + 1]
        if subject in hitgroups[next_query] or query in scored_queries or subject in scored_hits:
            continue
        if (abs(query - next_query) < 2) and abs(query - next_query) == abs(subject - next_subject):
            synteny_score += 1
            if core_genes_found[i] or core_genes_found[i + 1]:
                synteny_score += 1
            scored_queries.add(query)
            scored_hits.add(subject)
    return synteny_score


def rank_reference_clusters(
    clusters: dict[str, MibigClusterDef],
    core_genes: set[str],
    cluster_names_to_queries: dict[str, list[KcbQuery]],
    counts: KcbBgcCounts | None = None,
) -> list[tuple[MibigClusterDef, KcbScore]]:
    """Rank the reference clusters one BGC hit (``score_clusterblast_output``, core.py:598-645).

    A reference needs at least :data:`KCB_MIN_QUERY_HITS` hits and two distinct subjects, unless
    it holds a single protein. Sorted by ``(score, blast_score)`` descending; ties keep the order
    in which DIAMOND first reported the reference, as upstream's stable sort does.

    ``counts`` (T109), when given, receives how many references had a row and which rule dropped
    the ones that were not ranked. It changes nothing else.
    """
    results: dict[str, tuple[MibigClusterDef, KcbScore]] = {}
    for cluster_label, queries in cluster_names_to_queries.items():
        reference = clusters.get(cluster_label)
        if reference is None:
            raise ValueError(
                f"DIAMOND subject cluster {cluster_label!r} is absent from clusters.txt: "
                "proteins.dmnd and clusters.txt come from different database versions."
            )
        if counts is not None:
            counts.references_with_rows += 1
        single_gene_reference = len(reference.proteins) == 1
        result, hitpositions, hitposcorelist = score_reference_cluster(queries, reference, core_genes)
        if not result.hits:
            if counts is not None:
                counts.references_dropped_no_scored_pairing += 1
            continue
        if not single_gene_reference and result.hits < KCB_MIN_QUERY_HITS:
            if counts is not None:
                counts.references_dropped_single_query_hit += 1
            continue
        hitgroups: dict[int, list[int]] = defaultdict(list)
        for query_index, subject_index in hitpositions:
            hitgroups[query_index].append(subject_index)
        result.synteny_score = calculate_synteny_score(hitgroups, hitpositions, hitposcorelist)
        initial = hitpositions[0][1]
        if single_gene_reference and len(hitpositions) == 1:
            results[cluster_label] = (reference, result)
        for _, subject in hitpositions[1:]:
            if subject != initial:
                results[cluster_label] = (reference, result)
                break
        if counts is not None:
            if cluster_label in results:
                counts.references_ranked += 1
            else:
                counts.references_dropped_subject_rule += 1
    return sorted(results.values(), reverse=True, key=lambda pair: pair[1].sort_score())


def reference_strand(strand: object) -> int | None:
    """A reference gene's strand as the report writes it: ``1`` or ``-1``.

    The KnownClusterBlast database spells it ``+`` / ``-`` (the fourth field of a subject id, and
    ``subject.strand`` of antiSMASH's JSON, which stores ``str(strand)``); this is the one place that
    converts it. Anything else is ``None``: no strand is invented.
    """
    return {"+": 1, "-": -1}.get(strand) if isinstance(strand, str) else None


def _position(value: object) -> int | None:
    """An integer position as upstream wrote it, or ``None``."""
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def kcb_pair_record(
    source_locus: str,
    target_locus: str | None,
    identity: int | None,
    start: object,
    end: object,
    strand: object,
) -> dict[str, Any]:
    """One ``MibigHit.synteny_genes`` pair (docs/data_dictionary.md §5), from upstream's own values.

    ``target_start`` / ``target_end`` are the reference gene's first and last base, **1-based inclusive,
    in the reference cluster's own frame** (the KnownClusterBlast database rebases each reference cluster
    to its MIBiG locus, position 1 being the locus start (the first gene starts there in most entries, not all: BGC0003307's starts at 1211); they are not MIBiG GenBank record coordinates) and
    ``target_strand`` is ``1`` / ``-1`` (:func:`reference_strand`). Both producers, this module's DIAMOND
    scoring and the antiSMASH parser, build the pair here so that the two records are the same.
    """
    return {
        "source_locus": source_locus,
        "target_locus": target_locus,
        "identity": identity,
        "target_start": _position(start),
        "target_end": _position(end),
        "target_strand": reference_strand(strand),
    }


def kcb_hit_record(
    reference: MibigClusterDef, score: KcbScore, data_version: str | None = None
) -> dict[str, Any]:
    """Serialise one ranked reference as a ``MibigHit`` record (docs/data_dictionary.md §5)."""
    return {
        "accession": reference.accession,
        "cluster_label": reference.cluster_label,
        "description": reference.description,
        "compound": reference.description,
        "cluster_type": reference.cluster_type,
        "similarity": score.similarity,
        "ref_genes_total": len(reference.tags),
        "score": score.score,
        "hits": score.hits,
        "core_gene_hits": score.core_gene_hits,
        "core_bonus": score.core_bonus,
        "synteny_score": score.synteny_score,
        "blast_score": score.blast_score,
        "synteny_genes": [
            kcb_pair_record(
                query.id, subject.name, subject.perc_ident, subject.start, subject.end, subject.strand
            )
            for query, subject in score.scored_pairings
        ],
        "data_version": data_version,
        "method": KCB_METHOD,
    }


def score_knownclusterblast_hits(
    blast_hits: list[dict[str, Any]],
    clusters: dict[str, MibigClusterDef],
    query_lengths: dict[str, int],
    core_genes: dict[str, set[str]] | None = None,
    data_version: str | None = None,
    counts: dict[str, KcbBgcCounts] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Rank MIBiG reference clusters per candidate BGC with antiSMASH's KnownClusterBlast scoring.

    Args:
        blast_hits: DIAMOND outfmt 6 rows in output order (:func:`parse_blast_tabular`).
        clusters: ``clusters.txt`` keyed by ``<accession>_<cluster_label>``.
        query_lengths: translation length of every query id, for the coverage filter.
        core_genes: per BGC key, the CDS names the tool reports as core genes.
        data_version: KnownClusterBlast database version, recorded in every hit.
        counts: when given, receives per BGC key what its rows and references went through
            (:class:`KcbBgcCounts`, T109).

    Returns:
        dict[bgc_key, list[hit_dict]] in antiSMASH's ranking order.
    """
    core_genes = core_genes or {}
    ranked: dict[str, list[dict[str, Any]]] = {}
    grouped = group_hits_by_bgc(blast_hits, query_lengths, counts=counts)
    for bgc_key, cluster_names_to_queries in grouped.items():
        ranking = rank_reference_clusters(
            clusters,
            core_genes.get(bgc_key, set()),
            cluster_names_to_queries,
            counts=counts[bgc_key] if counts is not None else None,
        )
        if ranking:
            ranked[bgc_key] = [kcb_hit_record(ref, score, data_version) for ref, score in ranking]
    return ranked


def bgc_query_key(bgc: Any, index: int, taken: set[str] | dict[str, Any]) -> str:
    """A key naming one candidate BGC in DIAMOND query ids, unique within a run.

    ``<tool>_<scaffold>_<original id>``: antiSMASH numbers regions per record, so the
    original id alone repeats across scaffolds.
    """
    tool_name = getattr(bgc, "tool_name", "tool")
    scaffold = getattr(bgc, "scaffold", "")
    orig_id = getattr(bgc, "original_id", f"bgc_{index + 1}")
    key = "_".join(p for p in (tool_name, scaffold, orig_id) if p)
    key = "".join(c if not c.isspace() else "_" for c in key).replace(QUERY_ID_SEPARATOR, "__")
    return key if key not in taken else f"{key}_{index + 1}"


def mibig_summary_paths(output_dir: Path, sample_name: str) -> tuple[Path, Path]:
    """The ``<sample>_mibig_blast.tsv`` / ``.json`` summary files, directly in ``output_dir``."""
    out_p = Path(output_dir)
    return out_p / f"{sample_name}_mibig_blast.tsv", out_p / f"{sample_name}_mibig_blast.json"


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def mibig_search_record(
    dmnd_path: Path,
    clusters_path: Path,
    evalue: float,
    queries: list[tuple[str, str]],
    core_genes: Mapping[str, set[str]],
) -> dict[str, Any]:
    """What a MIBiG search is made from: the ``search`` record of its summary JSON (T98).

    ``queries_sha256`` identifies the DIAMOND queries (query id, i.e. BGC key and CDS name, and
    translation of every protein, in search order) together with each BGC's core genes, which
    the scoring reads; the database is identified by the SHA-256 of ``proteins.dmnd`` and
    ``clusters.txt``. :data:`MIBIG_REUSE_FIELDS` are the fields two searches must share for
    one's rankings to stand for the other's.
    """
    canonical = json.dumps(
        {
            "queries": [[qid, seq] for qid, seq in queries],
            "core_genes": {key: sorted(genes) for key, genes in sorted(core_genes.items())},
        },
        separators=(",", ":"),
    )
    return {
        "method": KCB_METHOD,
        "record_format": KCB_RECORD_FORMAT,
        "evalue": float(evalue),
        "database_dir": str(Path(dmnd_path).parent),
        "data_version": kcb_data_version(clusters_path),
        "proteins_dmnd_sha256": _file_sha256(Path(dmnd_path)),
        "clusters_txt_sha256": _file_sha256(Path(clusters_path)),
        "query_proteins": len(queries),
        "queries_sha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
    }


def reusable_mibig_rankings(
    summary_json: Path, search: Mapping[str, Any]
) -> tuple[dict[str, list[dict[str, Any]]] | None, str]:
    """The rankings of an earlier summary when it records the same search as ``search`` (T98).

    Returns ``(rankings, "")`` when every :data:`MIBIG_REUSE_FIELDS` value of the summary's
    ``search`` record equals the one in ``search``, else ``(None, reason)``. A summary written
    before T98 records no search and is never reused.

    The ``only`` a summary records (``funsuite mibig-blast --only``, T148) is provenance, not a
    reuse field: the decision reads the queries (``queries_sha256``), which the directories a run
    read decide, so a summary without ``only`` (written before T148, or by a run without
    ``--only``) is reused exactly when its queries, database and E-value match. When it is not
    reused because its queries differ, the reason names the ``only`` it records.
    """
    try:
        summary = json.loads(Path(summary_json).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, f"it cannot be read ({exc})"
    recorded = summary.get("search") if isinstance(summary, dict) else None
    if not isinstance(recorded, dict):
        return None, "it records no search (written by an earlier version)"
    differing = [name for name in MIBIG_REUSE_FIELDS if recorded.get(name) != search.get(name)]
    if differing:
        reason = "its search differs in " + ", ".join(differing)
        if "record_format" in differing and recorded.get("record_format") is None:
            reason += " (written by an earlier version: its gene pairs hold no reference gene positions)"
        scope = recorded.get("only")
        if "queries_sha256" in differing and isinstance(scope, list) and scope:
            reason += f" (it searched the predictions of --only {','.join(str(name) for name in scope)})"
        return None, reason
    rankings = summary.get("bgcs")
    if not isinstance(rankings, dict):
        return None, "it holds no rankings"
    return rankings, ""


#: Names of the per-BGC counters of :class:`KcbBgcCounts`, in the order the summary lists them.
KCB_COUNT_FIELDS = tuple(f.name for f in fields(KcbBgcCounts))


def recorded_diamond_counts(
    summary_json: Path, searched_keys: Iterable[str]
) -> dict[str, dict[str, int]] | None:
    """The per-BGC DIAMOND counts an earlier summary recorded for ``searched_keys`` (T109).

    ``None`` when the summary holds no ``search.diagnostics`` (it was written before T109) or
    lacks the counts of one of the BGCs. Only used after :func:`reusable_mibig_rankings` accepted
    the summary: the same queries, database and E-value give the same DIAMOND rows, so its counts
    are those of the search being reused.
    """
    try:
        summary = json.loads(Path(summary_json).read_text(encoding="utf-8"))
        rows = summary["search"]["diagnostics"]["per_bgc"]
        recorded = {row["bgc_key"]: row["diamond"] for row in rows}
    except (OSError, ValueError, KeyError, TypeError):
        return None
    wanted = list(searched_keys)
    for key in wanted:
        counts = recorded.get(key)
        if not isinstance(counts, dict) or not all(isinstance(counts.get(name), int) for name in KCB_COUNT_FIELDS):
            return None
    return {key: {name: recorded[key][name] for name in KCB_COUNT_FIELDS} for key in wanted}


def mibig_search_diagnostics(
    bgc_rows: list[dict[str, Any]],
    evalue: float,
    diamond_counts: Mapping[str, Mapping[str, int]] | None,
    bgcs_ranked: int,
) -> dict[str, Any]:
    """The ``search.diagnostics`` block of a MIBiG summary (T109): what was queried, what DIAMOND
    returned and what each filter removed, so that "no hit" is never ambiguous.

    ``bgc_rows`` are the per-BGC records :func:`annotate_raw_bgcs_with_mibig` builds (``status``
    is ``searched``, ``skipped_parser_hit`` or ``no_query_proteins``); ``diamond_counts`` maps the
    key of every searched BGC to its :class:`KcbBgcCounts` as a dict, or is ``None`` when they
    were not recorded (a reused summary written before T109). ``outcome`` names the stage that
    ended the search: ``nothing_queried``, ``diamond_returned_no_rows``, ``all_rows_filtered``
    (identity/coverage), ``all_references_dropped`` (the hit-count and subject rules), ``ranked``
    or ``not_recorded``.
    """
    skipped = [row["bgc_key"] for row in bgc_rows if row["status"] == "skipped_parser_hit"]
    empty = [row["bgc_key"] for row in bgc_rows if row["status"] == "no_query_proteins"]
    unreadable = [row["bgc_key"] for row in bgc_rows if row.get("region_gbk_problem")]
    searched = [row["bgc_key"] for row in bgc_rows if row["status"] == "searched"]
    queried = sum(row["query_proteins"] or 0 for row in bgc_rows)

    per_bgc = []
    for row in bgc_rows:
        counts = diamond_counts.get(row["bgc_key"]) if diamond_counts is not None else None
        per_bgc.append({**row, "diamond": dict(counts) if counts is not None else None})

    diamond: dict[str, Any]
    if not queried:
        diamond = {"status": "nothing_queried"}
        outcome = "nothing_queried"
    elif diamond_counts is None:
        diamond = {"status": "not_recorded"}
        outcome = "not_recorded"
    else:
        diamond = {"status": "ran"}
        for name in KCB_COUNT_FIELDS:
            diamond[name] = sum(diamond_counts[key][name] for key in searched)
        if not diamond["raw_rows"]:
            outcome = "diamond_returned_no_rows"
        elif not diamond["rows_kept"]:
            outcome = "all_rows_filtered"
        elif not diamond["references_ranked"]:
            outcome = "all_references_dropped"
        else:
            outcome = "ranked"

    return {
        "outcome": outcome,
        "thresholds": {
            "evalue": float(evalue),
            "max_target_seqs": KCB_MAX_TARGET_SEQS,
            "min_perc_identity_exclusive": KCB_MIN_PERC_IDENTITY,
            "min_seq_coverage_exclusive": KCB_MIN_SEQ_COVERAGE,
            "min_query_hits_multi_gene_reference": KCB_MIN_QUERY_HITS,
            "min_query_protein_length": MIN_QUERY_PROTEIN_LENGTH,
            "reference_hits_kept_per_bgc": KCB_HITS_KEPT,
        },
        "bgcs": {
            "seen": len(bgc_rows),
            "skipped_parser_hit": {"count": len(skipped), "ids": skipped},
            "no_query_proteins": {"count": len(empty), "ids": empty},
            "region_gbk_unreadable": {"count": len(unreadable), "ids": unreadable},
            "searched": len(searched),
            "ranked": bgcs_ranked,
        },
        "query_proteins": {
            "queried": queried,
            "dropped_no_translation": sum(row["dropped_no_translation"] or 0 for row in bgc_rows),
            "dropped_too_short": sum(row["dropped_too_short"] or 0 for row in bgc_rows),
            "dropped_duplicate_name": sum(row["dropped_duplicate_name"] or 0 for row in bgc_rows),
        },
        "diamond": diamond,
        "per_bgc": per_bgc,
    }


def describe_mibig_search(diagnostics: Mapping[str, Any]) -> str:
    """One sentence saying what a MIBiG search covered and where it ended (for the run log, T109)."""
    bgcs, proteins, diamond = diagnostics["bgcs"], diagnostics["query_proteins"], diagnostics["diamond"]
    head = (
        f"MIBiG search: {bgcs['ranked']} BGC(s) ranked, {bgcs['searched']} searched "
        f"({proteins['queried']} protein(s)), {bgcs['skipped_parser_hit']['count']} skipped because a "
        "parser had already set a MIBiG hit"
    )
    if bgcs["no_query_proteins"]["count"]:
        head += f", {bgcs['no_query_proteins']['count']} without query proteins"
    if bgcs["region_gbk_unreadable"]["count"]:
        head += (
            f", {bgcs['region_gbk_unreadable']['count']} whose region GenBank could not be read "
            "(proteins from another source)"
        )
    status = diamond["status"]
    if status == "nothing_queried":
        return head + "; nothing was queried, so DIAMOND was not run"
    if status == "not_recorded":
        return head + "; the DIAMOND counts were not recorded (reused summary written by an earlier version)"
    return (
        head
        + f"; DIAMOND returned {diamond['raw_rows']} row(s), {diamond['rows_kept']} left after the "
        f"identity/coverage filter, {diamond['references_with_rows']} reference(s) with a row, "
        f"{diamond['references_ranked']} ranked"
    )


def _note(reporter: PipelineReporter | None, message: str, *, warning: bool = False) -> None:
    """``message`` on the reporter, or on this module's logger when there is none (Snakemake)."""
    if reporter:
        (reporter.warning if warning else reporter.progress)(message)
    elif warning:
        logger.warning(message)
    else:
        logger.info(message)


def _warn_about_extraction(bgc_key: str, found: ExtractedProteins, reporter: PipelineReporter | None) -> None:
    """At most two warnings per BGC (T114): an unusable region GenBank and the CDS that were not searched.

    The full lists are in the summary (``search.diagnostics.per_bgc``: ``region_gbk_problem``,
    ``untranslatable_cds``); the message names the first few.
    """
    if found.region_gbk_problem:
        # The assembly is the one source after the region GenBank (T366).
        replacement = (
            "the query proteins come from the CDS of the assembly that overlap its span instead"
            if found.source == "assembly"
            else "no other source gave a protein, so nothing is searched for it"
        )
        _note(
            reporter,
            f"{bgc_key}: its region GenBank cannot be used ({found.region_gbk_problem}); {replacement}",
            warning=True,
        )
    if found.untranslatable:
        shown = "; ".join(f"{item['cds']} ({item['reason']})" for item in found.untranslatable[:3])
        more = len(found.untranslatable) - 3
        _note(
            reporter,
            f"{bgc_key}: {len(found.untranslatable)} CDS without a derivable translation not searched: "
            f"{shown}{f'; and {more} more' if more > 0 else ''} "
            "(all listed in the summary, search.diagnostics.per_bgc)",
            warning=True,
        )


def no_query_proteins_reason(found: ExtractedProteins) -> str:
    """Why a BGC has no protein to search (T444), in one sentence: what each source gave and what it lost.

    Names an unusable region GenBank, the CDS without a derivable translation (the first with its reason; all of them are in
    ``ExtractedProteins.untranslatable``), the proteins under the length floor and the repeated names. A BGC whose sources held no CDS
    at all says so.
    """
    parts: list[str] = []
    if found.region_gbk_problem:
        parts.append(f"its region GenBank cannot be used ({found.region_gbk_problem})")
    if found.untranslatable:
        first = found.untranslatable[0]
        more = len(found.untranslatable) - 1
        parts.append(
            f"{len(found.untranslatable)} CDS without a derivable translation (first: {first['cds']}, {first['reason']}"
            f"{f'; and {more} more' if more else ''})"
        )
    if found.dropped_too_short:
        parts.append(f"{found.dropped_too_short} protein(s) shorter than {MIN_QUERY_PROTEIN_LENGTH} residues")
    if found.dropped_duplicate_name:
        parts.append(f"{found.dropped_duplicate_name} CDS whose name repeats one already kept")
    if not parts:
        parts.append("neither its region GenBank nor the assembly holds a CDS inside its span")
    return "no protein to search: " + "; ".join(parts)


def prediction_search_record(bgc: Any, row: Mapping[str, Any]) -> Any:
    """The :class:`~funsuite_bgc_np.consolidation.models.MibigPredictionSearch` of one candidate BGC from its ``per_bgc`` row (T444).

    ``row`` is the record :func:`annotate_raw_bgcs_with_mibig` builds for the BGC; the counts and the CDS left out are the ones the
    summary's ``search.diagnostics.per_bgc`` lists. The report's field is the same record, so the status that reaches
    ``ConsolidatedBGC.mibig_search`` is the one the summary holds.
    """
    # Imported here: consolidation.etl imports this module at import time.
    from .consolidation.models import MibigPredictionSearch

    return MibigPredictionSearch(
        bgc_key=row["bgc_key"],
        tool_name=str(getattr(bgc, "tool_name", "") or ""),
        original_id=str(getattr(bgc, "original_id", "") or ""),
        status=row["status"],
        reason=row.get("reason"),
        protein_source=row.get("protein_source"),
        query_proteins=row.get("query_proteins"),
        dropped_no_translation=row.get("dropped_no_translation"),
        dropped_too_short=row.get("dropped_too_short"),
        dropped_duplicate_name=row.get("dropped_duplicate_name"),
        untranslatable_cds=row.get("untranslatable_cds") or [],
        region_gbk_problem=row.get("region_gbk_problem"),
        parser_hit_accession=row.get("parser_hit_accession"),
    )


def annotate_raw_bgcs_with_mibig(
    raw_bgcs: list[Any],
    assembly_records: dict[str, SeqRecord] | None = None,
    output_dir: Path | None = None,
    sample_name: str = "sample",
    reporter: PipelineReporter | None = None,
    custom_db_dir: Path | None = None,
    evalue: float = TOOL_DEFAULTS["mibig_blast"]["evalue"],
    threads: int | None = None,
    time_limit: TimeLimit | None = None,
    reuse_summary: Path | None = None,
    diagnostics: dict[str, Any] | None = None,
    only: Iterable[str] | None = None,
) -> int:
    """Run DIAMOND against MIBiG for all candidate BGCs and decorate RawBGC instances.

    ``time_limit`` bounds the DIAMOND run (T88): the ``mibig_blast`` or ``consolidation``
    budget of the command that asked for the search.

    ``evalue`` and ``threads`` are forwarded to DIAMOND (``threads=None``: every available CPU,
    T100); ``custom_db_dir`` overrides the
    database discovery of :func:`find_mibig_database`. All three are exposed as
    ``funsuite mibig-blast --evalue / --cpus / --mibig-dir``. A BGC whose ``mibig_top_hit`` is
    already set (a MIBiG hit from its own tool: antiSMASH's KnownClusterBlast) is not searched
    again; every other BGC is, including a FunBGCeX one: its "Similar BGC" is an entry of the
    FunBGCs database, kept in ``funbgcs_similar_bgc``, not a MIBiG hit (T134).

    ``reuse_summary`` names an earlier summary JSON (consolidation passes the ``mibig_blast``
    rule's, T98). When it exists and records the same search (:func:`reusable_mibig_rankings`),
    its rankings decorate the BGCs and DIAMOND is not run; when it exists but records another
    search, the reason is reported and the search runs. It is only read, never written.

    With ``output_dir`` the summary (:func:`mibig_summary_paths`) is written into that very
    directory, also when no BGC was searched; its ``search`` record (:func:`mibig_search_record`)
    says what the rankings were made from and ``reused_from`` which summary they were read from
    (``null`` after a search). Every error propagates: a missing database or ``diamond``, a
    failed search or an unknown reference cluster is never a skipped search.

    ``only`` (``funsuite mibig-blast --only``, T148) is the list of directories of the sample the
    candidate BGCs were read from; it is recorded as ``search["only"]`` when it is given and left
    out otherwise, and it is not part of the reuse key (:func:`reusable_mibig_rankings`).

    The ``search`` record also holds ``diagnostics`` (:func:`mibig_search_diagnostics`, T109): the
    BGCs seen, skipped and searched, the query proteins and those dropped, the DIAMOND rows and
    what each filter removed. It is written by the run that makes the ranking (a reused search
    keeps the DIAMOND counts of the summary it reuses) and is not part of the reuse key. When
    ``diagnostics`` is a dict it is cleared and filled with the same block (for the run log).
    A BGC whose region GenBank cannot be read, and the CDS of a BGC without a derivable
    translation, are warned once per BGC and recorded in its ``per_bgc`` row (T114).

    Every candidate seen also gets ``mibig_search`` (T444, :func:`prediction_search_record`): the same row as a
    :class:`~funsuite_bgc_np.consolidation.models.MibigPredictionSearch` (``searched``, ``no_query_proteins`` with its
    ``reason``, ``skipped_parser_hit``), which the merger rolls up into ``ConsolidatedBGC.mibig_search``; it is made by this
    run's extraction, also when the rankings are those of a reused search.

    Returns:
        int: Number of candidate BGCs annotated with MIBiG hits.
    """
    threads = resolve_cpus(threads)
    dmnd_path, _fasta_path, clusters_path = find_mibig_database(custom_db_dir)
    clusters = parse_mibig_clusters_txt(clusters_path)
    data_version = kcb_data_version(clusters_path)

    # 1. Collect all CDS proteins across candidate BGCs
    all_queries: list[tuple[str, str]] = []
    bgc_id_map: dict[str, Any] = {}
    core_genes: dict[str, set[str]] = {}
    bgc_rows: list[dict[str, Any]] = []

    for idx, bgc in enumerate(raw_bgcs):
        bgc_key = bgc_query_key(bgc, idx, bgc_id_map)
        bgc_id_map[bgc_key] = bgc
        row: dict[str, Any] = {
            "bgc_key": bgc_key,
            "tool": getattr(bgc, "tool_name", ""),
            "scaffold": getattr(bgc, "scaffold", ""),
            "start": getattr(bgc, "start", 0),
            "end": getattr(bgc, "end", 0),
        }

        # A MIBiG hit is already set (antiSMASH's KnownClusterBlast): keep it, do not search. Only
        # MIBiG hits are ever stored in ``mibig_top_hit`` (T134), so this is the whole rule.
        existing_hit = getattr(bgc, "mibig_top_hit", None)
        if existing_hit and isinstance(existing_hit, dict) and existing_hit.get("accession"):
            bgc_rows.append(
                {
                    **row,
                    "status": "skipped_parser_hit",
                    "reason": None,
                    "parser_hit_accession": existing_hit["accession"],
                    "protein_source": None,
                    "query_proteins": None,
                    "dropped_no_translation": None,
                    "dropped_too_short": None,
                    "dropped_duplicate_name": None,
                    "untranslatable_cds": None,
                    "region_gbk_problem": None,
                }
            )
            continue

        found = collect_bgc_cds_proteins(bgc_key, bgc, assembly_records)
        _warn_about_extraction(bgc_key, found, reporter)
        all_queries.extend(found.proteins)
        core_genes[bgc_key] = set(getattr(bgc, "core_genes", None) or [])
        bgc_rows.append(
            {
                **row,
                "status": "searched" if found.proteins else "no_query_proteins",
                "reason": None if found.proteins else no_query_proteins_reason(found),
                "parser_hit_accession": None,
                "protein_source": found.source,
                "query_proteins": len(found.proteins),
                "dropped_no_translation": found.dropped_no_translation,
                "dropped_too_short": found.dropped_too_short,
                "dropped_duplicate_name": found.dropped_duplicate_name,
                "untranslatable_cds": found.untranslatable,
                "region_gbk_problem": found.region_gbk_problem,
            }
        )

    search = mibig_search_record(dmnd_path, clusters_path, evalue, all_queries, core_genes)
    if only is not None:
        search["only"] = [str(name) for name in only]  # provenance of the queries, not a reuse field

    # 2. The rankings of an earlier identical search (T98), else a DIAMOND search of the
    # collected proteins ranked with KnownClusterBlast scoring
    ranked_results: dict[str, list[dict[str, Any]]] = {}
    reused_from: Path | None = None
    searched_keys = [row["bgc_key"] for row in bgc_rows if row["status"] == "searched"]
    diamond_counts: dict[str, dict[str, int]] | None = {}
    if reuse_summary is not None and Path(reuse_summary).is_file():
        earlier, why = reusable_mibig_rankings(Path(reuse_summary), search)
        if earlier is not None:
            ranked_results, reused_from = earlier, Path(reuse_summary)
            # The same search has the same DIAMOND counts; None when the summary records none.
            diamond_counts = recorded_diamond_counts(reused_from, searched_keys) if searched_keys else {}
            _note(
                reporter,
                f"Reused the MIBiG search of {reuse_summary}: same {len(all_queries)} query "
                f"proteins, KnownClusterBlast database {data_version or 'unversioned'} and "
                f"E-value {evalue}; DIAMOND not run again",
            )
        else:
            _note(
                reporter,
                f"Not reusing the MIBiG search of {reuse_summary}: {why}; the rankings come "
                "from the search made here.",
                warning=True,
            )
    if all_queries and reused_from is None:
        if reporter:
            reporter.progress(
                f"Running DIAMOND against MIBiG for {len(all_queries)} proteins across candidate BGCs "
                f"(E-value {evalue}, {threads} thread(s); antiSMASH KnownClusterBlast scoring, "
                f"database {data_version or 'unversioned'})..."
            )

        with tempfile.NamedTemporaryFile("w", suffix=".faa", delete=False) as qf:
            query_fasta = Path(qf.name)
            for qid, seq in all_queries:
                qf.write(f">{qid}\n{seq}\n")

        try:
            blast_hits = run_diamond_search(
                query_fasta, dmnd_path, evalue=evalue, threads=threads, time_limit=time_limit
            )
            counts: dict[str, KcbBgcCounts] = {}
            ranked_results = score_knownclusterblast_hits(
                blast_hits,
                clusters,
                {qid: len(seq) for qid, seq in all_queries},
                core_genes=core_genes,
                data_version=data_version,
                counts=counts,
            )
            # A searched BGC that DIAMOND gave no row has no entry in ``counts``: all zeros.
            diamond_counts = {key: asdict(counts.get(key) or KcbBgcCounts()) for key in searched_keys}
        finally:
            if query_fasta.is_file():
                query_fasta.unlink()

    # 3. Decorate RawBGC instances. Every candidate seen carries what the search did for it (T444), so a BGC with no hit is told apart from
    # one that was not searched; the status is made by this run's extraction, also when the rankings are those of a reused search.
    annotated_count = 0
    all_summary_rows: list[dict[str, Any]] = []
    rows_by_key = {row["bgc_key"]: row for row in bgc_rows}
    for bgc_key, bgc in bgc_id_map.items():
        bgc.mibig_search = prediction_search_record(bgc, rows_by_key[bgc_key])

    for bgc_key, bgc in bgc_id_map.items():
        ranking = ranked_results.get(bgc_key, [])
        if ranking:
            top_hit = ranking[0]
            bgc.mibig_top_hit = dict(top_hit)
            bgc.metadata["mibig_hits"] = ranking[:KCB_HITS_KEPT]
            annotated_count += 1

            all_summary_rows.append(
                {
                    "bgc_key": bgc_key,
                    "tool": getattr(bgc, "tool_name", ""),
                    "scaffold": getattr(bgc, "scaffold", ""),
                    "start": getattr(bgc, "start", 0),
                    "end": getattr(bgc, "end", 0),
                    "top_mibig_accession": top_hit["accession"],
                    "top_mibig_compound": top_hit["description"],
                    "top_mibig_type": top_hit["cluster_type"],
                    **{key: top_hit[key] for key in KCB_SUMMARY_SCORE_FIELDS},
                    "method": KCB_METHOD,
                }
            )

    # 4. What was queried, returned and filtered, recorded by the run that made the ranking (T109)
    search["diagnostics"] = mibig_search_diagnostics(bgc_rows, evalue, diamond_counts, annotated_count)
    if diagnostics is not None:
        diagnostics.clear()
        diagnostics.update(search["diagnostics"])

    # 5. Save the summary into output_dir itself
    if output_dir is not None:
        summary_tsv, summary_json = mibig_summary_paths(output_dir, sample_name)
        summary_tsv.parent.mkdir(parents=True, exist_ok=True)
        with open(summary_tsv, "w", newline="", encoding="utf-8") as fh:
            fieldnames = [
                "bgc_key",
                "tool",
                "scaffold",
                "start",
                "end",
                "top_mibig_accession",
                "top_mibig_compound",
                "top_mibig_type",
                *KCB_SUMMARY_SCORE_FIELDS,
                "method",
            ]
            writer = csv.DictWriter(fh, fieldnames=fieldnames, delimiter="\t", extrasaction="ignore")
            writer.writeheader()
            for row in all_summary_rows:
                writer.writerow(row)

        with open(summary_json, "w", encoding="utf-8") as fh:
            json.dump(
                {
                    "sample": sample_name,
                    "method": KCB_METHOD,
                    "data_version": data_version,
                    "search": search,
                    "reused_from": str(reused_from) if reused_from else None,
                    "bgcs": ranked_results,
                },
                fh,
                indent=2,
            )

    if not all_queries:
        return sum(1 for b in raw_bgcs if getattr(b, "mibig_top_hit", None))
    return annotated_count
