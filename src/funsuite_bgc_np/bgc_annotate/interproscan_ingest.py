"""BGC Annotate (Step 2): InterProScan and SMIPS on the proteins of the consolidated BGCs (T268, T316; spec §3, §4.1,
§5, §7 and §12, "The InterProScan run").

The annotator ``interproscan_ingest`` runs InterProScan 6 on the proteins of the consolidated BGCs (decision 41: the
union of every BGC Mining tool's BGCs, BGC Annotate's scope, spec §1; there is no genome-wide InterProScan run any
more), through the runner's per-key cache and chunks: each chunk of proteins is one run of
:func:`~funsuite_bgc_np.interproscan.run_interproscan_on_proteins` with every member ``funsuite setup`` installed (the
deep-learning members included), GO terms and pathways, one FASTA record per locus tag of each sequence key, and then
one ``smips.pl`` on that run's rows of SMIPS's five members
(:func:`~funsuite_bgc_np.cassis.run_smips_on_interproscan_run`); InterProScan's and SMIPS's files are kept under
``bgc_annotate/raw/interproscan_ingest/<chunk>/``. A re-run with nothing changed starts no InterProScan, a scope
that gained proteins runs InterProScan on those alone, and a change of this module's reading alone
(:func:`reading_parameters`, the runner's reading key, card T333) re-reads each cached chunk's kept files
(:meth:`InterProScanIngest.reread`) and runs neither InterProScan nor ``smips.pl``. Its gene rows:

* ``domain``: one row per location of every member's signature match (``feature_id`` the member's accession; the member,
  its release, the InterPro entry, the signature's type, the model coverage, discontinuous fragments, sites and
  InterProScan's own ``representative`` flag in the qualifiers; a PIRSF or PIRSR row also ``search_proteins``, the
  number of sequences of the chunk's run, which those members' E-values scale with: card T332, :func:`search_size`);
* ``domain_architecture``: one row per protein with a Pfam or NCBIfam match, the ordered non-overlapping Pfam and NCBIfam
  matches (a FunSuite rule, :data:`ARCHITECTURE_METHOD`: Pfam first, NCBIfam where no Pfam location lies, the lowest
  E-value first within a member, ordered by start);
* ``go_term``: one row per GO term and source of the protein (InterPro2GO through the matched InterPro entries; PANTHER's
  own terms when its TreeGrafter step assigned a subfamily). The runner then checks each term against the one pinned Gene
  Ontology release (``funsuite setup --tools go``, spec §28, T483), adding ``go_primary_id``, ``go_status``, ``go_release``,
  the over-propagation tags and, for PANTHER's, ``go_basis`` to the row's qualifiers each time it assembles the rows, from the
  cache too (``Annotator.go_terms``): this module's rows and reading key are unchanged by it;
* ``pathway``: one row per MetaCyc pathway and per Reactome event of a fungal species the matched InterPro entries
  cross-reference (decision 41, card T325, :data:`PATHWAY_RULE_TEXT`); the Reactome events of the other species, which
  InterPro lists for every species Reactome projects an event to, are counted in the summary (``pathways``), not
  written;
* ``miner_core_call``: SMIPS's anchor type of an anchor gene (``SMIPS:<anchor type>``), read from ``smips.pl``'s own
  table through ``consolidation.parsers.smips``. SMIPS no longer runs in BGC Mining (decision 41): its calls on the
  BGC genes are this evidence, and it adds no BGC to the consolidation.

Once every chunk is done, :meth:`InterProScanIngest.finish` assembles the run of the scope's proteins in
``bgc_annotate/interproscan/`` (:func:`assemble_run`: the results of the scope's sequence keys from the chunks'
``interproscan.json`` and ``.tsv``, unchanged, and a record in the layout of ``funsuite interproscan``'s), which the
runner hands to the annotators that read it in the same step run (``Annotator.reads_runs``: ``localization``,
``transcription_factors``, ``catalytic_integrity``).

The localization and topology members (SignalP, DeepTMHMM2, Phobius) are the localization annotator's (T275, spec
§4.1 ``signal_peptide`` / ``tm_topology``; it writes their rows): their matches are counted here, per member, and
written as no row, so no localization row is ever made up. TMbed, InterProScan's other topology member, is not run
(decision 41, card T329: ``interproscan.NOT_OFFERED``); a TMbed match in a run's JSON would be counted, never a row.
Which members the run had, and why the others did not run, is the record's (``members``), repeated in the run's
summary.

PANTHER subfamilies (cards T326, T343): a ``domain`` row of PANTHER carries ``subfamily``, ``protein_class``,
``graft_point`` and ``ancestral_node`` only when InterProScan's TreeGrafter step gave them. The release's own script
gives none (``interproscan.TREEGRAFTER_DEFECT``); ``funsuite setup`` puts upstream's fix in its place and the
pre-flight refuses any other (card T343), and the script's sha256 is in the cache key, so no chunk made with the
release's script is served. What TreeGrafter gave the run of the scope is the record's ``results.panther``
(:func:`assemble_run`), repeated in the summary (``panther_subfamilies``) and, when it placed no match, said in a note of
the run, so a reader of subfamilies is never left to infer it from absent qualifiers.

A protein of the scope is tied to its result by its sequence key (spec §1.5), computed from the sequence InterProScan
read: one set of rows per sequence, reported by the runner at every locus tag that carries it. A protein InterProScan
wrote no result for fails its chunk. InterProScan's JSON is read one result at a time
(:class:`~funsuite_bgc_np.interproscan.RunJsonStream`); the TSV is not read here (the JSON has every value the TSV has,
and the scores, E-values, model bounds, sites, entry types and pathway names the TSV does not; SMIPS reads the TSV).
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import threading
import time
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, NamedTuple

from Bio import SeqIO

from .. import __version__ as FUNSUITE_VERSION
from ..annotation_contract import NoUsableTranslation, sequence_key, vocabulary
from ..consolidation.models import AnnotationDatabase, heuristic_method, upstream_method
from ..consolidation.parsers.base import safe_read_json
from ..consolidation.parsers.smips import (
    SMIPS_ANCHOR_GENES_SUFFIX,
    SMIPS_MANIFEST_SUFFIX,
    SmipsAnchor,
    read_smips_anchor_genes,
    smips_method_label,
)
from ..interproscan import (
    DEEPTMHMM2_PREDICTIONS,
    INTERPRO_DATA_VERSION,
    INTERPROSCAN_CITATION,
    INTERPROSCAN_IMAGE_DIGESTS,
    INTERPROSCAN_METHOD,
    INTERPROSCAN_TOOL,
    RUN_JSON,
    RUN_MANIFEST_SUFFIX,
    RUN_PROTEOME,
    RUN_TSV,
    PantherSubfamilies,
    RunJsonError,
    RunJsonStream,
    _application_key,
    build_interproscan_command,
    check_deeptmhmm2_topologies,
    expected_applications,
    find_interproscan,
    interproscan_images,
    interproscan_install_record,
    interproscan_pipeline_version,
    interproscan_run_manifest_path,
    interproscan_run_problems,
    left_out_members,
    licensed_member_settings,
    load_interproscan_run,
    panther_ran,
    prepare_interproscan,
    run_interproscan_on_proteins,
    run_parameters,
    scheduling_settings,
    sequence_md5,
    treegrafter_patch,
    treegrafter_script_commit,
    treegrafter_script_sha256,
    tsv_summary,
    underflow_retry_words,
)
from ..interproscan_native import run_engine
from .annotator import (
    Annotator,
    AnnotatorContext,
    AnnotatorDescription,
    ProteinInput,
    RowsBySubject,
    ToolRunDescription,
    register_annotator,
)

#: The annotator's id (spec §8) and the upstream tool it runs.
ANNOTATOR = "interproscan_ingest"
TOOL = "InterProScan"
SMIPS_TOOL = "SMIPS"
#: The run of the scope's proteins this annotator makes for the annotators after it (``Annotator.provides_run``): the
#: directory of that name under the step's directory (``bgc_annotate/interproscan/``).
INTERPROSCAN_RUN = INTERPROSCAN_TOOL
#: Under a chunk's raw directory: SMIPS's files (its TSV, its two tables, its log and record).
SMIPS_DIR = "smips"
#: The protein FASTA of a run (``interproscan.RUN_PROTEOME``), which ties SMIPS's gene IDs to sequences.
SMIPS_PROTEINS = RUN_PROTEOME
#: How a chunk names the proteins it sends (the run's ``proteome.identifiers``).
RUN_IDENTIFIERS = (
    "the locus tags of the genes of the consolidated BGCs (BGC Annotate's scope, decision 41): one record per locus tag "
    "of each sequence key, its normalized translation (spec §1.5); InterProScan computes each distinct sequence once"
)
#: What the run covers (its record's ``scope``).
RUN_SCOPE = {
    "proteins": "the proteins of the consolidated BGCs (BGC Annotate's scope, decision 41)",
    "annotator": ANNOTATOR,
}
#: The version of this module's reading of a chunk's runs: raise it with any change to the rows made from the same
#: InterProScan and SMIPS run. It is in the reading key (:func:`reading_parameters`, card T333), not the cache key, so a
#: change re-reads every cached chunk's kept raw files (:meth:`InterProScanIngest.reread`) and runs no tool; until T333
#: it was in the one cache key and a change ran InterProScan again on every protein. 2 (T316): InterProScan runs here,
#: on the BGC proteins, and SMIPS on that run. 3 (T325): the ``pathway`` rows keep MetaCyc and the Reactome events of
#: fungal species only (:data:`PATHWAY_RULE_TEXT`). T326 left it at 3: it changed no row (the summary's
#: ``panther_subfamilies`` and its note are made by :meth:`InterProScanIngest.finish` from the run of the scope on every
#: run, cached or not). 4 (T332): a PIRSF or PIRSR ``domain`` row records the size of the search that scored it
#: (:data:`SEARCH_SIZE_MEMBERS`), so a chunk made before it, whose rows lack it, is never served: it is re-read, and the
#: size comes from the chunk's own ``proteins.fasta``.
#: T343 leaves it at 4: the TreeGrafter script it changes is the tool's, so it is a parameter of the cache key
#: (``treegrafter_script`` in :meth:`describe`): a chunk made with another script runs InterProScan again.
INGEST_VERSION = "4"
#: The members whose E-values scale with the number of sequences one InterProScan run searches (card T332, decision 42),
#: as :func:`~funsuite_bgc_np.interproscan._application_key` names them: InterProScan 6.0.3.0 runs their ``hmmsearch``
#: with the run's sequences as the target database and no ``-Z`` (``modules/pirsf/main.nf`` ``SEARCH_PIRSF`` and
#: ``subworkflows/pirsr/main.nf``: ``-E 0.01 --acc``), so an E-value is a probability times that number, where Pfam,
#: NCBIfam, PANTHER, CATH-Gene3D and SFLD fix the database size with ``-Z``. Each of their ``domain`` rows carries
#: ``search_proteins``, the number (:func:`search_size`), so a reader can rescale or discount the E-values.
SEARCH_SIZE_MEMBERS = ("pirsf", "pirsr")
#: InterProScan 6.0.3.0's ``params.batchSize`` (``nextflow.config``; FunSuite passes no ``--batchSize``): a run searches
#: its distinct sequences in batches of this many, each batch alone. A chunk of this annotator holds at most
#: :attr:`InterProScanIngest.chunk_size` sequences (1,000), fewer than a batch, so one chunk is one search.
INTERPROSCAN_BATCH_SIZE = 5000
#: The FunSuite rule that makes ``domain_architecture`` rows.
ARCHITECTURE_RULE = "domain-architecture"
ARCHITECTURE_METHOD = heuristic_method(ARCHITECTURE_RULE)
ARCHITECTURE_RULE_TEXT = (
    "Pfam locations first, then NCBIFAM locations that overlap no location kept; within a member the lowest E-value "
    "first (then the highest score, the start, the accession); a location that shares a residue with one kept (its "
    "fragments, for a discontinuous domain) is left out; the kept ones ordered by start"
)
#: The members whose locations make the architecture (InterProScan's library names), in the order they are taken.
ARCHITECTURE_MEMBERS = ("Pfam", "NCBIFAM")
#: The localization annotator owns these members' facts (spec §4.1, §8: ``signal_peptide``, ``tm_topology``).
LOCALIZATION_CARD = "T275"
#: The localization members spec §4.1 names as the sources of those facts; the localization annotator writes their rows.
#: Any other localization member found in a run's JSON (TMbed, DeepTMHMM 1.0, SignalP-Prok: FunSuite runs none of them,
#: ``interproscan.NOT_OFFERED``; TMbed since card T329) gives no row there either: it is counted.
LOCALIZATION_SOURCE_MEMBERS = ("SignalP-Euk", "DeepTMHMM2", "Phobius")
NOT_A_LOCALIZATION_SOURCE = (
    "none: not a localization source of spec §4.1 (SignalP 6, DeepTMHMM2 and Phobius); the localization annotator "
    f"({LOCALIZATION_CARD}) counts it and writes no row (FunSuite does not run it: interproscan.NOT_OFFERED)"
)


class ReactomeSpecies(NamedTuple):
    """A species of Reactome, as its Content Service names it, and whether NCBI Taxonomy places it under Fungi."""

    name: str
    ncbi_taxon: int
    fungal: bool


#: Where :data:`REACTOME_SPECIES` comes from (spec §12.3, card T325). Reactome's FAQ "Explain the identifiers associated
#: with entities and events" (https://reactome.org/documentation/faq/37-general-website/201-identifiers): a stable id is
#: ``R-<three-letter species code>-<DB_ID>``; the code of a manually annotated event is the species in which it occurs,
#: that of a computationally inferred event the model organism's (its DB_ID being the human event's).
REACTOME_SPECIES_SOURCE = (
    "Reactome Content Service, release 97, read 2026-10-20: /data/species/main (the 16 species of Reactome's events, "
    "human curated and 15 inferred by orthology; InterPro 110.0's pathway cross-references use exactly these codes) and "
    "the fungal species of /data/species/all (CAL, PCH: no event in release 97); fungal: the species' NCBI Taxonomy "
    "lineage holds Fungi (taxid 4751), read from NCBI Taxonomy the same day"
)
#: Reactome's species codes (the ``<code>`` of ``R-<code>-<number>``), pinned from :data:`REACTOME_SPECIES_SOURCE`.
#: Reactome's data is CC0 (https://reactome.org/license). A code not here is not known to be fungal: its events are left
#: out like another species', and the run says so in a note (a later Reactome or InterPro release may need the table).
REACTOME_SPECIES: dict[str, ReactomeSpecies] = {
    "BTA": ReactomeSpecies("Bos taurus", 9913, False),
    "CAL": ReactomeSpecies("Candida albicans", 5476, True),
    "CEL": ReactomeSpecies("Caenorhabditis elegans", 6239, False),
    "CFA": ReactomeSpecies("Canis familiaris", 9615, False),
    "DDI": ReactomeSpecies("Dictyostelium discoideum", 44689, False),
    "DME": ReactomeSpecies("Drosophila melanogaster", 7227, False),
    "DRE": ReactomeSpecies("Danio rerio", 7955, False),
    "GGA": ReactomeSpecies("Gallus gallus", 9031, False),
    "HSA": ReactomeSpecies("Homo sapiens", 9606, False),
    "MMU": ReactomeSpecies("Mus musculus", 10090, False),
    "MTU": ReactomeSpecies("Mycobacterium tuberculosis", 1773, False),
    "PCH": ReactomeSpecies("Penicillium chrysogenum", 5076, True),
    "PFA": ReactomeSpecies("Plasmodium falciparum", 5833, False),
    "RNO": ReactomeSpecies("Rattus norvegicus", 10116, False),
    "SCE": ReactomeSpecies("Saccharomyces cerevisiae", 4932, True),
    "SPO": ReactomeSpecies("Schizosaccharomyces pombe", 4896, True),
    "SSC": ReactomeSpecies("Sus scrofa", 9823, False),
    "XTR": ReactomeSpecies("Xenopus tropicalis", 8364, False),
}
#: The codes whose events become rows.
FUNGAL_REACTOME_CODES = tuple(code for code, species in REACTOME_SPECIES.items() if species.fungal)
#: A Reactome stable id (the FAQ's form; InterPro gives it without the ``.version`` suffix).
REACTOME_STABLE_ID = re.compile(r"R-([A-Za-z]+)-[0-9]+(?:\.[0-9]+)?")
#: The FunSuite rule that chooses the ``pathway`` rows among InterPro's cross-references (decision 41, card T325). The
#: rows it keeps are InterPro's facts, unchanged (``upstream:InterProScan@<version>``); the rule is named in their
#: qualifiers (``selected_by``) and in the summary.
PATHWAY_RULE = "fungal-pathways"
PATHWAY_RULE_METHOD = heuristic_method(PATHWAY_RULE)
PATHWAY_RULE_TEXT = (
    "a pathway row for every MetaCyc pathway and for every Reactome event whose stable id (R-<species code>-<number>) "
    f"names a fungal species ({', '.join(FUNGAL_REACTOME_CODES)}); every other cross-reference (the Reactome events of "
    "the other species, a species code the table does not hold, an id that is no Reactome stable id, another database) "
    "is counted in the summary, not written"
)
METACYC = "MetaCyc"
REACTOME = "Reactome"
#: Why a cross-reference is no row (:func:`pathway_choice`). Only the first is the rule at work; each of the others is
#: also a note of the run, since the rule could not place the cross-reference.
NOT_A_FUNGUS = "the Reactome event of a species that is not a fungus"
NOT_IN_THE_SPECIES_TABLE = "a species code FunSuite's table of Reactome species does not hold"
NOT_A_STABLE_ID = "not a Reactome stable id (R-<species code>-<number>): its species cannot be read"
NOT_A_KEPT_DATABASE = "a pathway database the rule does not keep (it keeps MetaCyc and fungal Reactome events)"


def pathway_choice(database: str, identifier: str) -> tuple[str, bool, str | None]:
    """How :data:`PATHWAY_RULE_TEXT` treats one pathway cross-reference: its group (``MetaCyc``, ``Reactome:<species
    code>``, ``Reactome:?`` for an id that is no Reactome stable id, or the database's own name), whether it becomes a
    row, and why not."""
    if database.casefold() == METACYC.casefold():
        return METACYC, True, None
    if database.casefold() != REACTOME.casefold():
        return database, False, NOT_A_KEPT_DATABASE
    found = REACTOME_STABLE_ID.fullmatch(identifier)
    if found is None:
        return f"{REACTOME}:?", False, NOT_A_STABLE_ID
    code = found.group(1)
    species = REACTOME_SPECIES.get(code)
    if species is None:
        return f"{REACTOME}:{code}", False, NOT_IN_THE_SPECIES_TABLE
    if not species.fungal:
        return f"{REACTOME}:{code}", False, NOT_A_FUNGUS
    return f"{REACTOME}:{code}", True, None


@dataclass(frozen=True)
class MemberUse:
    """How the matches of one InterProScan analysis become rows: ``domain`` rows at ``level_hint``, or none
    (``localization``: T275's). ``score_kind`` names what the location's ``score`` is (``None``: the member writes none,
    or a value this module does not name, kept in the qualifiers)."""

    kind: str
    level_hint: str | None
    score_kind: str | None


_MODEL = "sequence_model"
_ML_MODEL = "ml_model"
_NOT_A_FAMILY = "not_a_family"
_LOCALIZATION = "localization"
#: Every analysis of InterProScan 6.0.3.0 (``docs/analyses.md`` of the release), keyed by InterProScan's own name
#: normalisation (``interproscan._application_key``: ``PROSITE patterns`` and ``PROSITE-patterns`` are one key).
#: Spec §5: a domain or family assignment from a sequence model is E3; one from an ML-based member is E4 (card T268);
#: a region that is no domain or family assignment (a coiled coil, a disordered region, AntiFam's "likely spurious
#: ORF") never informs a role, E5. The scores: HMMER's and RPS-BLAST's domain bit score (``modules/hmmer``,
#: ``modules/cdd``), pfsearch's normalised score (``modules/pftools``, ``-o 7`` column 8) and FingerPRINTScan's
#: motif identity score (``modules/prints``, ``3TBH`` ``IdScore``).
MEMBER_USES: dict[str, MemberUse] = {
    "antifam": MemberUse(_NOT_A_FAMILY, "E5", "bitscore"),
    "cathgene3d": MemberUse(_MODEL, "E3", "bitscore"),
    "cathfunfam": MemberUse(_MODEL, "E3", "bitscore"),
    "cdd": MemberUse(_MODEL, "E3", "bitscore"),
    "coils": MemberUse(_NOT_A_FAMILY, "E5", None),
    "hamap": MemberUse(_MODEL, "E3", "normalized_score"),
    "mobidblite": MemberUse(_NOT_A_FAMILY, "E5", None),
    "ncbifam": MemberUse(_MODEL, "E3", "bitscore"),
    "panther": MemberUse(_MODEL, "E3", "bitscore"),
    "pfam": MemberUse(_MODEL, "E3", "bitscore"),
    "pirsf": MemberUse(_MODEL, "E3", "bitscore"),
    "pirsr": MemberUse(_MODEL, "E3", "bitscore"),
    "prints": MemberUse(_MODEL, "E3", "motif_id_score"),
    "prositepatterns": MemberUse(_MODEL, "E3", None),
    "prositeprofiles": MemberUse(_MODEL, "E3", "normalized_score"),
    "sfld": MemberUse(_MODEL, "E3", "bitscore"),
    "smart": MemberUse(_MODEL, "E3", "bitscore"),
    "superfamily": MemberUse(_MODEL, "E3", None),
    # InterPro-N: InterProScan's deep-learning domain predictor; FunSuite never runs it (interproscan.NOT_OFFERED).
    "interpron": MemberUse(_ML_MODEL, "E4", None),
    # The localization and topology predictors (InterProScan's library names; SignalP writes "SignalP").
    "signalp": MemberUse(_LOCALIZATION, None, None),
    "signalpeuk": MemberUse(_LOCALIZATION, None, None),
    "signalpprok": MemberUse(_LOCALIZATION, None, None),
    "deeptmhmm": MemberUse(_LOCALIZATION, None, None),
    "deeptmhmm2": MemberUse(_LOCALIZATION, None, None),
    # TMbed: not run since card T329 (interproscan.NOT_OFFERED); kept here so a TMbed match is never a domain row.
    "tmbed": MemberUse(_LOCALIZATION, None, None),
    "phobius": MemberUse(_LOCALIZATION, None, None),
}
#: A member this table does not know (a later release's): its matches are ``domain`` rows at E3, with a warning.
UNKNOWN_MEMBER_USE = MemberUse(_MODEL, "E3", None)


class InterProScanRunMissing(FileNotFoundError):
    """No InterProScan run of the scope's proteins to read in this step run: ``interproscan_ingest``, which makes it,
    failed (its tool run says why) or was not part of the run. The message says which and what to do."""


class InterProScanRunUnusable(ValueError):
    """The run cannot be read as it is (unfinished, changed after it ran, or missing a protein of the scope). The
    message names the problem."""


def _evidence_class(feature_type: str) -> str:
    """The evidence class the vocabulary gives ``feature_type`` from this annotator (spec §4.1)."""
    return next(e.evidence_class for e in vocabulary().feature_types[feature_type].emitters if e.annotator == ANNOTATOR)


def member_use(library: str) -> MemberUse | None:
    """The use of an InterProScan library name (``None``: one :data:`MEMBER_USES` does not know)."""
    return MEMBER_USES.get(_application_key(library))


# --------------------------------------------------------------------------- small helpers


def _clean(text: Any) -> str:
    """One line of text: a run of whitespace (tabs and line breaks included) is one space."""
    return " ".join(str(text if text is not None else "").split())


def _float(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _jsonable(value: Any) -> Any:
    return json.loads(json.dumps(value, sort_keys=True, default=str))


def _overlap(a: Sequence[tuple[int, int]], b: Sequence[tuple[int, int]]) -> bool:
    """Two sets of 1-based inclusive spans overlap when two of their spans share a residue (``min(ends) -
    max(starts) + 1 > 0``): a discontinuous domain (InterProScan's location fragments) and a domain inserted in its
    gap do not overlap."""
    return any(min(x[1], y[1]) - max(x[0], y[0]) + 1 > 0 for x in a for y in b)


# --------------------------------------------------------------------------- one protein's rows


@dataclass
class _Location:
    """One location of a member match, as the architecture rule reads it."""

    library: str
    accession: str
    name: str | None
    start: int
    end: int
    evalue: float | None
    score: float | None
    fragments: tuple[tuple[int, int], ...] = ()

    @property
    def spans(self) -> tuple[tuple[int, int], ...]:
        """The residues the location covers: its fragments, else its span."""
        return self.fragments or ((self.start, self.end),)


@dataclass
class _Term:
    """A GO term or a pathway of one protein, with what carries it (``release``: the release of the source's data)."""

    label: str | None
    release: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)
    entries: set[str] = field(default_factory=set)
    signatures: set[str] = field(default_factory=set)
    #: The source's own identifier (a pathway's ``id``, without the ``<database>:`` of the row's ``feature_id``).
    identifier: str = ""


@dataclass
class ProteinRows:
    """What one result of the run gives: the rows, the locations per library (for the summary), the libraries
    :data:`MEMBER_USES` does not know, and every pathway cross-reference of the protein (``<database>:<id>``) with its
    group and why :data:`PATHWAY_RULE_TEXT` made it no row (``None``: it is a row; :func:`pathway_choice`), for the
    summary."""

    rows: list[dict[str, Any]]
    locations: dict[str, int]
    unknown_libraries: set[str]
    pathways: dict[str, tuple[str, str | None]] = field(default_factory=dict)


class _RowMaker:
    """Turns one InterProScan result object into the rows of :data:`~funsuite_bgc_np.bgc_annotate.annotator.ROW_FIELDS`."""

    def __init__(
        self,
        version: str,
        interpro_version: str,
        member_data: Mapping[str, Any] | None = None,
        search_proteins: int | None = None,
    ) -> None:
        self.version = version
        self.method = upstream_method(TOOL, version)
        self.interpro_version = interpro_version
        #: The sequences the run searched (:func:`search_size`), written on the rows of :data:`SEARCH_SIZE_MEMBERS`.
        self.search_proteins = search_proteins
        #: The member releases the run's record names (``tool_version.member_data``), for a match whose JSON gives none.
        self.member_data = {_application_key(str(k)): str(v) for k, v in (member_data or {}).items() if v}
        self.evidence_class = {
            name: _evidence_class(name) for name in ("domain", "domain_architecture", "go_term", "pathway")
        }

    def _row(self, feature_type: str, **fields: Any) -> dict[str, Any]:
        row = {
            "tool": TOOL,
            "tool_version": self.version,
            "method": self.method,
            "db_name": None,
            "db_version": None,
            "feature_type": feature_type,
            "feature_label": None,
            "q_start": None,
            "q_end": None,
            "score": None,
            "score_kind": None,
            "evalue": None,
            "identity": None,
            "q_coverage": None,
            "t_coverage": None,
            "evidence_class": self.evidence_class[feature_type],
            "qualifiers": {},
        }
        row.update(fields)
        row["qualifiers"] = _jsonable(row["qualifiers"])
        return row

    def rows(self, result: Mapping[str, Any]) -> ProteinRows:
        """Every row of one result: its ``domain`` rows, its architecture, its GO terms and pathways."""
        domains: dict[tuple[str, str, int, int], dict[str, Any]] = {}
        architecture: list[_Location] = []
        go_terms: dict[tuple[str, str], _Term] = {}
        pathways: dict[str, _Term] = {}
        locations: dict[str, int] = {}
        unknown: set[str] = set()
        for match in result.get("matches") or []:
            signature = match.get("signature") or {}
            release = signature.get("signatureLibraryRelease") or {}
            library = str(release.get("library") or match.get("source") or "")
            library_version = str(release.get("version") or "")
            accession = _clean(signature.get("accession"))
            match_locations = match.get("locations") or []
            locations[library] = locations.get(library, 0) + len(match_locations)
            use = member_use(library)
            if use is None:
                unknown.add(library)
                use = UNKNOWN_MEMBER_USE
            if use.kind == _LOCALIZATION or not accession:
                continue
            entry = signature.get("entry") or None
            signature_ref = f"{library}:{accession}"
            if entry:
                self._terms(entry, signature_ref, go_terms, pathways, source="InterPro")
            if _application_key(library) == "panther" and match.get("goXRefs"):
                subfamily = _clean(match.get("model-ac")) or accession
                self._go(
                    match.get("goXRefs") or [],
                    f"PANTHER:{subfamily}",
                    go_terms,
                    source="PANTHER",
                    entry=None,
                    release=self._release(library, library_version),
                )
            for location in match_locations:
                row = self._domain_row(match, signature, entry, library, library_version, accession, location, use)
                if row is None:
                    continue
                key = (library, accession, row["q_start"], row["q_end"])
                if key in domains:
                    self._fold(domains[key], row)
                else:
                    domains[key] = row
                if library in ARCHITECTURE_MEMBERS:
                    architecture.append(
                        _Location(
                            library,
                            accession,
                            _clean(signature.get("name")) or None,
                            row["q_start"],
                            row["q_end"],
                            row["evalue"],
                            row["score"],
                            tuple(
                                (fragment["start"], fragment["end"])
                                for fragment in row["qualifiers"].get("fragments", [])
                                if isinstance(fragment.get("start"), int) and isinstance(fragment.get("end"), int)
                            ),
                        )
                    )
        rows = [domains[key] for key in sorted(domains, key=lambda k: (k[2], k[3], k[0], k[1]))]
        arch = self._architecture(architecture, result)
        if arch is not None:
            rows.append(arch)
        rows.extend(self._go_rows(go_terms))
        choices = {identifier: pathway_choice(term.extra["database"], term.identifier) for identifier, term in pathways.items()}
        rows.extend(self._pathway_rows({k: t for k, t in pathways.items() if choices[k][1]}))
        return ProteinRows(rows, locations, unknown, {k: (group, why) for k, (group, _kept, why) in choices.items()})

    def _domain_row(
        self,
        match: Mapping[str, Any],
        signature: Mapping[str, Any],
        entry: Mapping[str, Any] | None,
        library: str,
        library_version: str,
        accession: str,
        location: Mapping[str, Any],
        use: MemberUse,
    ) -> dict[str, Any] | None:
        start, end = _int(location.get("start")), _int(location.get("end"))
        if start is None or end is None or start < 1 or end < start:
            return None
        score = _float(location.get("score"))
        score_kind = use.score_kind if score is not None else None
        qualifiers: dict[str, Any] = {
            "member": library,
            "signature_type": signature.get("type"),
            "representative": bool(location.get("representative")),
            "interproscan_model": match.get("model-ac"),
        }
        if score is not None and score_kind is None:
            qualifiers["score"] = score  # a score whose kind this module does not name: kept, never guessed
            score = None
        if signature.get("name"):
            qualifiers["signature_name"] = signature.get("name")
        if entry:
            qualifiers.update(
                {
                    "interpro": entry.get("accession"),
                    "interpro_name": entry.get("name"),
                    "interpro_description": entry.get("description"),
                    "interpro_type": entry.get("type"),
                }
            )
        for source, target in (("evalue", "match_evalue"), ("score", "match_score"), ("graphscan", "graphscan")):
            if match.get(source) is not None:
                qualifiers[target] = match.get(source)
        if _application_key(library) in SEARCH_SIZE_MEMBERS:
            # The size of the search the E-values above scale with (card T332): None (no row kept) writes nothing.
            qualifiers["search_proteins"] = self.search_proteins
        model = _clean(match.get("model-ac"))
        if _application_key(library) == "panther" and model and model != accession:
            qualifiers["subfamily"] = model  # TreeGrafter's subfamily (InterProScan writes the family otherwise)
            if match.get("name"):
                qualifiers["subfamily_name"] = match.get("name")
        for source, target in (("proteinClass", "protein_class"), ("graftPoint", "graft_point"), ("ancestralNode", "ancestral_node")):
            if match.get(source):
                qualifiers[target] = match.get(source)
        hmm_start, hmm_end, hmm_length = (_int(location.get(k)) for k in ("hmmStart", "hmmEnd", "hmmLength"))
        t_coverage = None
        if hmm_start is not None and hmm_end is not None and hmm_length:
            t_coverage = round(min(1.0, max(0.0, (hmm_end - hmm_start + 1) / hmm_length)), 6)
        for source, target in (
            ("hmmStart", "hmm_start"),
            ("hmmEnd", "hmm_end"),
            ("hmmLength", "hmm_length"),
            ("hmmBounds", "hmm_bounds"),
            ("envelopeStart", "envelope_start"),
            ("envelopeEnd", "envelope_end"),
            ("pvalue", "pvalue"),
            ("motifNumber", "motif_number"),
            ("level", "level"),
        ):
            if location.get(source) is not None:
                qualifiers[target] = location.get(source)
        fragments = location.get("location-fragments") or []
        if len(fragments) > 1:
            qualifiers["fragments"] = [
                {"start": f.get("start"), "end": f.get("end"), "dc_status": f.get("dc-status")} for f in fragments
            ]
        if location.get("sequence-feature"):
            qualifiers["sequence_features"] = [location.get("sequence-feature")]
        sites = location.get("sites") or []
        if sites:
            qualifiers["sites"] = [
                {
                    "description": site.get("description"),
                    "residues": [
                        {"start": s.get("start"), "end": s.get("end"), "residue": s.get("residue")}
                        for s in site.get("siteLocations") or []
                    ],
                }
                for site in sites
            ]
        release = self._release(library, library_version)
        return self._row(
            "domain",
            db_name=library if release else None,
            db_version=release,
            feature_id=accession,
            feature_label=_clean(signature.get("description") or signature.get("name")) or None,
            q_start=start,
            q_end=end,
            score=score,
            score_kind=score_kind,
            evalue=_float(location.get("evalue")),
            t_coverage=t_coverage,
            level_hint=use.level_hint,
            qualifiers={k: v for k, v in qualifiers.items() if v is not None},
        )

    def _release(self, library: str, library_version: str) -> str | None:
        """The release of a member's data: the JSON's ``signatureLibraryRelease``, else the run's record."""
        return library_version or self.member_data.get(_application_key(library)) or None

    @staticmethod
    def _fold(kept: dict[str, Any], other: dict[str, Any]) -> None:
        """Two locations of one signature at the same positions are one row (MobiDB-lite writes its consensus region and
        a sub-feature of the same span): the sub-features become a sorted list, the counts add up, the rest is the
        first's."""
        mine = kept["qualifiers"]
        theirs = other["qualifiers"]
        features = sorted({*mine.get("sequence_features", []), *theirs.get("sequence_features", [])})
        if features:
            mine["sequence_features"] = features
        mine["locations"] = int(mine.get("locations", 1)) + int(theirs.get("locations", 1))

    def _terms(
        self,
        entry: Mapping[str, Any],
        signature_ref: str,
        go_terms: dict[tuple[str, str], _Term],
        pathways: dict[str, _Term],
        *,
        source: str,
    ) -> None:
        accession = _clean(entry.get("accession"))
        self._go(
            entry.get("goXRefs") or [], signature_ref, go_terms, source=source, entry=accession or None, release=self.interpro_version
        )
        for xref in entry.get("pathwayXRefs") or []:
            database, identifier = _clean(xref.get("databaseName")), _clean(xref.get("id"))
            if not database or not identifier:
                continue
            term = pathways.setdefault(
                f"{database}:{identifier}",
                _Term(_clean(xref.get("name")) or None, self.interpro_version, {"database": database}, identifier=identifier),
            )
            if accession:
                term.entries.add(accession)
            term.signatures.add(signature_ref)

    @staticmethod
    def _go(
        xrefs: Iterable[Mapping[str, Any]],
        signature_ref: str,
        go_terms: dict[tuple[str, str], _Term],
        *,
        source: str,
        entry: str | None,
        release: str | None,
    ) -> None:
        for xref in xrefs:
            identifier = _clean(xref.get("id"))
            if not identifier:
                continue
            term = go_terms.setdefault(
                (source, identifier),
                _Term(_clean(xref.get("name")) or None, release, {"category": xref.get("category"), "source": source}),
            )
            if entry:
                term.entries.add(entry)
            term.signatures.add(signature_ref)

    def _go_rows(self, go_terms: Mapping[tuple[str, str], _Term]) -> list[dict[str, Any]]:
        rows = []
        for (source, identifier), term in sorted(go_terms.items()):
            qualifiers = {**term.extra, "signatures": sorted(term.signatures)}
            if term.entries:
                qualifiers["interpro"] = sorted(term.entries)
            rows.append(
                self._row(
                    "go_term",
                    db_name=source if term.release else None,
                    db_version=term.release or None,
                    feature_id=identifier,
                    feature_label=term.label,
                    level_hint="E3",
                    qualifiers={k: v for k, v in qualifiers.items() if v is not None},
                )
            )
        return rows

    def _pathway_rows(self, pathways: Mapping[str, _Term]) -> list[dict[str, Any]]:
        """The rows of the cross-references :data:`PATHWAY_RULE_TEXT` keeps: InterPro's facts, unchanged, with the rule
        that chose them (``selected_by``) and, for a Reactome event, the species its stable id names."""
        rows = []
        for identifier, term in sorted(pathways.items()):
            qualifiers: dict[str, Any] = {**term.extra, "interpro": sorted(term.entries), "signatures": sorted(term.signatures)}
            group, _kept, _why = pathway_choice(term.extra["database"], term.identifier)
            if group.startswith(f"{REACTOME}:"):
                code = group.split(":", 1)[1]
                species = REACTOME_SPECIES[code]
                qualifiers.update(species_code=code, species=species.name, ncbi_taxon=species.ncbi_taxon)
            qualifiers["selected_by"] = PATHWAY_RULE_METHOD
            rows.append(
                self._row(
                    "pathway",
                    db_name="InterPro",
                    db_version=self.interpro_version,
                    feature_id=identifier,
                    feature_label=term.label,
                    level_hint="E3",
                    qualifiers=qualifiers,
                )
            )
        return rows

    def _architecture(self, locations: Sequence[_Location], result: Mapping[str, Any]) -> dict[str, Any] | None:
        """The ``domain_architecture`` row (:data:`ARCHITECTURE_RULE_TEXT`), or ``None`` without a Pfam or NCBIfam
        location."""
        if not locations:
            return None
        kept: list[_Location] = []
        left_out: list[dict[str, Any]] = []
        for library in ARCHITECTURE_MEMBERS:
            candidates = sorted(
                (loc for loc in locations if loc.library == library),
                key=lambda loc: (
                    loc.evalue if loc.evalue is not None else math.inf,
                    -(loc.score if loc.score is not None else -math.inf),
                    loc.start,
                    loc.end,
                    loc.accession,
                ),
            )
            for loc in candidates:
                blocker = next((other for other in kept if _overlap(loc.spans, other.spans)), None)
                if blocker is None:
                    kept.append(loc)
                else:
                    left_out.append(
                        {"member": loc.library, "accession": loc.accession, "start": loc.start, "end": loc.end, "overlaps": blocker.accession}
                    )
        kept.sort(key=lambda loc: (loc.start, loc.end, loc.accession))
        releases = {}
        for match in result.get("matches") or []:
            release = (match.get("signature") or {}).get("signatureLibraryRelease") or {}
            if release.get("library") in ARCHITECTURE_MEMBERS:
                releases[str(release.get("library"))] = str(release.get("version"))
        return {
            "tool": "funsuite",
            "tool_version": FUNSUITE_VERSION,
            "method": ARCHITECTURE_METHOD,
            "db_name": None,
            "db_version": None,
            "feature_type": "domain_architecture",
            "feature_id": "-".join(loc.accession for loc in kept),
            "feature_label": ", ".join(loc.name or loc.accession for loc in kept),
            "q_start": None,
            "q_end": None,
            "score": None,
            "score_kind": None,
            "evalue": None,
            "identity": None,
            "q_coverage": None,
            "t_coverage": None,
            "evidence_class": self.evidence_class["domain_architecture"],
            "level_hint": "E3",
            "qualifiers": _jsonable(
                {
                    "domains": [
                        {
                            "member": loc.library,
                            "accession": loc.accession,
                            "name": loc.name,
                            "start": loc.start,
                            "end": loc.end,
                            "evalue": loc.evalue,
                            **({"fragments": [list(span) for span in loc.fragments]} if loc.fragments else {}),
                        }
                        for loc in kept
                    ],
                    "left_out": sorted(left_out, key=lambda d: (d["start"], d["end"], d["accession"])),
                    "rule": ARCHITECTURE_RULE_TEXT,
                    "releases": dict(sorted(releases.items())),
                    "interproscan_version": self.version,
                }
            ),
        }


# --------------------------------------------------------------------------- SMIPS


@dataclass
class SmipsReading:
    """What one SMIPS run on a chunk gives: the anchors by sequence key, and what its table held."""

    rows_by_key: dict[str, list[dict[str, Any]]]
    anchors: int
    anchor_types: dict[str, int]
    method: str


def _fasta_keys(path: Path) -> dict[str, str]:
    """``identifier -> sequence key`` of a protein FASTA (a sequence that gives no key is left out)."""
    keys: dict[str, str] = {}
    for record in SeqIO.parse(str(path), "fasta"):
        try:
            keys[record.id] = sequence_key(str(record.seq))
        except NoUsableTranslation:
            continue
    return keys


def read_smips(smips_dir: Path, id_keys: Mapping[str, str], scope: Mapping[str, ProteinInput]) -> SmipsReading:
    """SMIPS's anchors (``smips.pl``'s ``*.anchor_genes.csv`` in ``smips_dir``, ``consolidation.parsers.smips``) as
    ``miner_core_call`` rows by sequence key. A gene ID of the table is tied to its sequence through ``id_keys`` (the
    FASTA of the InterProScan run SMIPS read); an anchor that names a gene the run was not given is a ``ValueError``."""
    tables = sorted(p for p in smips_dir.iterdir() if p.name.endswith(SMIPS_ANCHOR_GENES_SUFFIX)) if smips_dir.is_dir() else []
    if not tables:
        raise ValueError(f"{smips_dir} holds no *{SMIPS_ANCHOR_GENES_SUFFIX} table: SMIPS did not finish")
    manifests = sorted(smips_dir.glob(f"*{SMIPS_MANIFEST_SUFFIX}"))
    manifest = (safe_read_json(manifests[0]) if manifests else None) or {}
    method = smips_method_label(manifest)
    version = method.split("@", 1)[1]
    anchors: list[tuple[Path, SmipsAnchor]] = []
    for table in tables:
        anchors.extend((table, anchor) for anchor in read_smips_anchor_genes(table))
    facts: dict[str, dict[tuple[str, str], dict[str, Any]]] = {}
    types: dict[str, int] = {}
    for table, anchor in anchors:
        types[anchor.anchor_type] = types.get(anchor.anchor_type, 0) + 1
        key = id_keys.get(anchor.gene_id)
        if key is None:
            raise ValueError(f"SMIPS names {anchor.gene_id}, a gene the InterProScan run it read was not given")
        if key not in scope:
            continue
        feature_id = f"{SMIPS_TOOL}:{anchor.anchor_type}"
        fact = facts.setdefault(key, {}).get((feature_id, anchor.domain_arrangement))
        if fact is not None:
            fact["qualifiers"]["smips_genes"] = sorted({*fact["qualifiers"]["smips_genes"], anchor.gene_id})
            continue
        facts[key][(feature_id, anchor.domain_arrangement)] = {
            "tool": SMIPS_TOOL,
            "tool_version": version,
            "method": method,
            "db_name": None,
            "db_version": None,
            "feature_type": "miner_core_call",
            "feature_id": feature_id,
            "feature_label": _clean(f"{anchor.anchor_type} ({anchor.domain_arrangement})"),
            "q_start": None,
            "q_end": None,
            "score": None,
            "score_kind": None,
            "evalue": None,
            "identity": None,
            "q_coverage": None,
            "t_coverage": None,
            "evidence_class": _evidence_class("miner_core_call"),
            "level_hint": "E3",
            "qualifiers": _jsonable(
                {
                    "anchor_type": anchor.anchor_type,
                    "domain_arrangement": anchor.domain_arrangement,
                    "domains": [domain.to_dict() for domain in anchor.domains],
                    "cassis_anchor_candidate": anchor.cassis_candidate,
                    "smips_genes": [anchor.gene_id],
                    "source_file": table.name,
                }
            ),
        }
    rows_by_key = {key: [facts[key][k] for k in sorted(facts[key])] for key in facts}
    return SmipsReading(rows_by_key, len(anchors), dict(sorted(types.items())), method)


# --------------------------------------------------------------------------- reading a run


@dataclass
class _Ingest:
    """What :func:`ingest_run` read."""

    rows_by_key: dict[str, list[dict[str, Any]]]
    version: str
    interpro_version: str
    json_sha256: str
    json_bytes: int
    results: int
    largest_result_chars: int
    run_keys: dict[str, str]
    locations_on_scope: dict[str, int]
    proteins_on_scope: dict[str, set[str]]
    unknown_libraries: set[str]
    keys_found: set[str]
    keys_with_matches: set[str]
    #: Per sequence key of the scope, every pathway cross-reference with its group and why it is no row
    #: (:attr:`ProteinRows.pathways`).
    pathways_by_key: dict[str, dict[str, tuple[str, str | None]]] = field(default_factory=dict)


def search_size(run_dir: Path) -> int:
    """The number of sequences one InterProScan run searched (card T332): the distinct sequences of the
    ``proteins.fasta`` it was given (InterProScan searches each distinct sequence once, a locus tag sharing another's
    sequence adds none), read from the run's own file, so a reading of a kept run gives it again. The searches of
    :data:`SEARCH_SIZE_MEMBERS` take exactly these sequences as their target database while they are one InterProScan
    batch (:data:`INTERPROSCAN_BATCH_SIZE`); more would be split into searches of their own, an
    :class:`InterProScanRunUnusable`, never a size that is not the search's."""
    sequences = len(set(_fasta_keys(run_dir / RUN_PROTEOME).values()))
    if sequences > INTERPROSCAN_BATCH_SIZE:
        raise InterProScanRunUnusable(
            f"{run_dir / RUN_PROTEOME} holds {sequences} distinct sequences, more than the {INTERPROSCAN_BATCH_SIZE} "
            "InterProScan searches together: its PIRSF and PIRSR E-values come from searches of other sizes than the "
            f"run's (card T332). A chunk of {ANNOTATOR} holds at most {InterProScanIngest.chunk_size}."
        )
    return sequences


def ingest_run(
    run_dir: Path,
    record: Mapping[str, Any],
    scope: Mapping[str, ProteinInput],
    *,
    make_rows: bool = True,
    search_proteins: int | None = None,
) -> _Ingest:
    """Stream the run's JSON once: its sha256, every identifier's sequence key, and the rows of the scope's proteins
    (``make_rows`` ``False``: only what the summary counts, the locations per member and the pathway cross-references of
    the scope's proteins, from the rows the same code makes and does not keep). ``search_proteins`` is the size of the
    run's search (:func:`search_size` of a chunk's run), which every row of :data:`SEARCH_SIZE_MEMBERS` records; the
    assembled run of the scope is no one search, and its rows are never kept."""
    json_file = run_dir / RUN_JSON
    stream = RunJsonStream(json_file)
    maker: _RowMaker | None = None
    rows_by_key: dict[str, list[dict[str, Any]]] = {}
    pathways_by_key: dict[str, dict[str, tuple[str, str | None]]] = {}
    run_keys: dict[str, str] = {}
    locations_on_scope: dict[str, int] = {}
    proteins_on_scope: dict[str, set[str]] = {}
    unknown: set[str] = set()
    found: set[str] = set()
    matched: set[str] = set()
    recorded_version = str((record.get("tool_version") or {}).get("interproscan") or "")
    recorded_interpro = str((record.get("tool_version") or {}).get("interpro") or "")
    try:
        for result in stream:
            try:
                key = sequence_key(str(result.get("sequence") or ""))
            except NoUsableTranslation:
                continue
            for xref in result.get("xref") or []:
                if xref.get("id"):
                    run_keys[str(xref["id"])] = key
            if key not in scope:
                continue
            if maker is None:
                version = stream.header.get("interproscan-version") or recorded_version
                interpro = stream.header.get("interpro-version") or recorded_interpro
                maker = _RowMaker(version, interpro, (record.get("tool_version") or {}).get("member_data"), search_proteins)
            made = maker.rows(result)
            if make_rows:
                rows_by_key[key] = made.rows
            pathways_by_key[key] = made.pathways
            locations, libraries = made.locations, made.unknown_libraries
            found.add(key)
            if any(locations.values()):
                matched.add(key)
            unknown |= libraries
            for library, count in locations.items():
                locations_on_scope[library] = locations_on_scope.get(library, 0) + count
                proteins_on_scope.setdefault(library, set()).add(key)
    except (OSError, RunJsonError) as exc:
        raise InterProScanRunUnusable(f"The run's JSON {json_file} cannot be read: {exc}") from exc
    version = stream.header.get("interproscan-version") or ""
    interpro = stream.header.get("interpro-version") or ""
    if (recorded_version and version != recorded_version) or (recorded_interpro and interpro != recorded_interpro):
        raise InterProScanRunUnusable(
            f"{json_file} was written by InterProScan {version or '?'} on InterPro {interpro or '?'}, but the run's record "
            f"says {recorded_version} on {recorded_interpro}: the JSON is not this run's."
        )
    return _Ingest(
        rows_by_key=rows_by_key,
        version=version or recorded_version,
        interpro_version=interpro or recorded_interpro,
        json_sha256=stream.sha256 or "",
        json_bytes=stream.bytes,
        results=stream.results,
        largest_result_chars=stream.largest_result_chars,
        run_keys=run_keys,
        locations_on_scope=locations_on_scope,
        proteins_on_scope=proteins_on_scope,
        unknown_libraries=unknown,
        keys_found=found,
        keys_with_matches=matched,
        pathways_by_key=pathways_by_key,
    )


def _tree_path(path: Path, sample_dir: Path) -> str:
    try:
        return path.resolve().relative_to(sample_dir.resolve()).as_posix()
    except ValueError:
        return str(path)


def _record_path(run_dir: Path) -> Path | None:
    """The record :func:`~funsuite_bgc_np.interproscan.load_interproscan_run` reads (the first that parses)."""
    for candidate in sorted(run_dir.glob(f"*{RUN_MANIFEST_SUFFIX}")):
        data = safe_read_json(candidate)
        if isinstance(data, dict) and data.get("tool") == INTERPROSCAN_TOOL:
            return candidate
    return None


def readable_run(run_dir: Path | None, reader: str) -> tuple[Path, dict[str, Any]]:
    """The run of the scope's proteins a reader of this step run is handed (``AnnotatorContext.runs``), checked as the
    readers check it (spec §12.1): a record of a finished run with its JSON and TSV, the JSON the size the record gives
    it. ``None``: ``interproscan_ingest`` did not make it in this step run, a :class:`InterProScanRunMissing`."""
    if run_dir is None:
        raise InterProScanRunMissing(
            f"{reader} reads the InterProScan run of the BGC proteins that {ANNOTATOR} makes earlier in the same BGC "
            f"Annotate run (decision 41), and {ANNOTATOR} did not make it in this run: its tool run says why. Fix that "
            "and run funsuite bgc-annotate again (the proteins InterProScan already searched are cached)."
        )
    record = load_interproscan_run(run_dir)
    if record is None:
        raise InterProScanRunMissing(f"{run_dir} holds no *{RUN_MANIFEST_SUFFIX}: the InterProScan run of the BGC proteins is gone")
    problems = interproscan_run_problems(run_dir)
    if problems:
        raise InterProScanRunUnusable(" ".join(problems))
    json_file = run_dir / RUN_JSON
    recorded_bytes = (record.get("results") or {}).get("json_bytes")
    if isinstance(recorded_bytes, int) and json_file.stat().st_size != recorded_bytes:
        raise InterProScanRunUnusable(
            f"{json_file} holds {json_file.stat().st_size} bytes, the run's record {recorded_bytes}: the JSON was "
            "changed after the run."
        )
    return run_dir, record


def missing_proteins_error(
    missing: Iterable[str], scope: Mapping[str, ProteinInput], run_dir: Path, sample_dir: Path, results: int
) -> InterProScanRunUnusable:
    """A protein of the scope the run holds no result for (spec §12.1), naming its genes."""
    tags = sorted(tag for key in missing for tag in scope[key].locus_tags)
    return InterProScanRunUnusable(
        f"{len(tags)} gene(s) of the consolidated BGCs have no result in the InterProScan run "
        f"{_tree_path(run_dir, sample_dir)} ({results} sequences): {', '.join(tags[:30])}. Run funsuite bgc-annotate "
        f"again: {ANNOTATOR} searches the proteins its cache does not hold."
    )


# --------------------------------------------------------------------------- the run of the scope


def _check_same_release(records: Sequence[Mapping[str, Any]], chunk_dirs: Sequence[Path]) -> None:
    """The chunks of one run share the release, the data and the members (the runner's cache key holds them)."""
    def identity(record: Mapping[str, Any]) -> tuple[Any, ...]:
        version = record.get("tool_version") or {}
        return (
            version.get("interproscan"),
            version.get("interpro"),
            json.dumps(version.get("member_data"), sort_keys=True),
            tuple((record.get("members") or {}).get("run") or ()),
        )

    first = identity(records[0])
    for record, directory in zip(records[1:], chunk_dirs[1:], strict=True):
        if identity(record) != first:
            raise InterProScanRunUnusable(
                f"The InterProScan chunk {directory} was run with another release, data or member set than "
                f"{chunk_dirs[0]}: they are not one run."
            )


def _json_header(json_file: Path) -> dict[str, str]:
    """The release keys of a run's JSON (``interproscan-version``, ``interpro-version``), read with its first result."""
    stream = RunJsonStream(json_file)
    try:
        next(iter(stream), None)
    except RunJsonError as exc:
        raise InterProScanRunUnusable(f"The run's JSON {json_file} cannot be read: {exc}") from exc
    return dict(stream.header)


#: How many proteins ``results.deeptmhmm2.not_full_length`` of the run's record names with their genes; the others are
#: ``not_full_length_rest`` (T501), so the record holds every protein the check failed (``not_full_length_total`` counts them).
TOPOLOGY_LISTED = 200


def _assembled_topology(
    chunk_dirs: Sequence[Path],
    records: Sequence[Mapping[str, Any]],
    taken: Mapping[str, str],
    seen: Mapping[str, tuple[str, int]],
    scope: Mapping[str, ProteinInput],
) -> dict[str, Any]:
    """``results.deeptmhmm2`` of the run of the scope (card T482, comparison row C21): whether every protein of the scope
    has a full-length DeepTMHMM2 topology, from the predictions each chunk kept
    (:data:`~funsuite_bgc_np.interproscan.DEEPTMHMM2_PREDICTIONS`) checked against the proteins this scope took from it
    (:func:`~funsuite_bgc_np.interproscan.check_deeptmhmm2_topologies`; a protein of a chunk that is no longer in the
    scope is not judged). ``status``: ``full_length``; ``not_full_length`` (``not_full_length`` names the first
    :data:`TOPOLOGY_LISTED` proteins, longest first, with their genes, and ``not_full_length_rest`` the others: ``md5``,
    ``length`` and ``problem`` only, so that ``localization`` makes a ``tm_topology_check`` row for every one, card T501);
    ``partly_checked`` (some chunk kept no predictions); ``not_recorded`` (no chunk did: a chunk run before card T482 keeps
    none, and its proteins read as before, which is not a pass); ``not_run`` (DeepTMHMM2 was not part of the run).
    ``chunks`` says what each chunk gave."""
    chunk_states: list[dict[str, Any]] = []
    checked = unchecked = full_length = failing_total = 0
    failing: list[dict[str, Any]] = []
    longest: dict[str, Any] | None = None
    ran_anywhere = False
    for record, directory in zip(records, chunk_dirs, strict=True):
        ran = "DeepTMHMM2" in ((record.get("members") or {}).get("run") or [])
        keys = [key for key, name in taken.items() if name == directory.name]
        if not ran:
            chunk_states.append({"chunk": directory.name, "state": "not_run"})
            continue
        ran_anywhere = True
        entry = (record.get("results") or {}).get("deeptmhmm2")
        if not isinstance(entry, Mapping):
            chunk_states.append({"chunk": directory.name, "state": "not_recorded", "reason": "the chunk was run before card T482"})
            unchecked += len(keys)
            continue
        if not entry.get("checked"):
            chunk_states.append({"chunk": directory.name, "state": "could_not_check", "reason": entry.get("reason")})
            unchecked += len(keys)
            continue
        predictions = safe_read_json(directory / str(entry.get("predictions") or DEEPTMHMM2_PREDICTIONS))
        if not isinstance(predictions, list):
            chunk_states.append(
                {"chunk": directory.name, "state": "could_not_check", "reason": f"{DEEPTMHMM2_PREDICTIONS} is missing or unreadable"}
            )
            unchecked += len(keys)
            continue
        expected: dict[str, tuple[int, list[str]]] = {}
        for key in keys:
            md5, length = seen[key]
            genes = expected.setdefault(md5, (length, []))[1]
            genes.extend(scope[key].locus_tags)
        verdict = check_deeptmhmm2_topologies(
            expected,
            {str(item["id"]): item for item in predictions if isinstance(item, Mapping) and "id" in item},
            listed=None,  # every failing protein: the record names the first TOPOLOGY_LISTED and keeps the rest apart (T501)
        )
        chunk_states.append({"chunk": directory.name, "state": "checked", "sequences": verdict["sequences"]})
        checked += verdict["sequences"]
        full_length += verdict["full_length"]
        failing_total += verdict["not_full_length_total"]
        failing.extend(verdict["not_full_length"])
        candidate = verdict["longest"]
        if candidate is not None and (longest is None or (candidate["length"], candidate["md5"]) > (longest["length"], longest["md5"])):
            longest = candidate
    failing.sort(key=lambda item: (-item["length"], item["md5"]))
    if not ran_anywhere:
        status = "not_run"
    elif failing_total:
        status = "not_full_length"
    elif checked and unchecked:
        status = "partly_checked"
    elif unchecked or not checked:
        status = "not_recorded"
    else:
        status = "full_length"
    return {
        "ran": ran_anywhere,
        "status": status,
        "checked_sequences": checked,
        "unchecked_sequences": unchecked,
        "full_length": full_length,
        "not_full_length_total": failing_total,
        "not_full_length": failing[:TOPOLOGY_LISTED],
        "not_full_length_rest": [
            {"md5": item["md5"], "length": item["length"], "problem": item["problem"]} for item in failing[TOPOLOGY_LISTED:]
        ],
        "longest": longest,
        "chunks": chunk_states,
    }


def assemble_run(
    chunk_dirs: Sequence[Path],
    target: Path,
    scope: Mapping[str, ProteinInput],
    sample: str,
    *,
    release: Mapping[str, str],
) -> dict[str, Any]:
    """The InterProScan run of the scope's proteins, written to ``target`` from the chunks' runs (``chunk_dirs``, each a
    finished :func:`~funsuite_bgc_np.interproscan.run_interproscan_on_proteins` directory).

    ``interproscan.json`` holds InterProScan's own result objects, unchanged, for the sequence keys of ``scope`` (the
    chunks in the order given, each chunk's results in its own order, a key once) under the first chunk's release keys
    (``release``, ``{"interproscan-version": ..., "interpro-version": ...}``, when no chunk was run: an empty scope);
    ``interproscan.tsv`` the chunks' TSV rows of those proteins, in the same order; ``proteins.fasta`` the records the
    chunks sent for them; and ``<sample>_interproscan_run.json`` a record in the layout of a run's: the release, data,
    images, members and parameters the chunks share, the proteins, every chunk's run, what the outputs hold, and
    ``chunks``, the directories it was assembled from. Every file is written whole or not at all (a temporary file, then
    a rename), the record last, so a reader never sees half a run. A scope protein no chunk holds is a
    :class:`InterProScanRunUnusable`. Returns the record."""
    target.mkdir(parents=True, exist_ok=True)
    for stale in target.glob(f"*{RUN_MANIFEST_SUFFIX}"):
        stale.unlink()
    records: list[dict[str, Any]] = []
    for directory in chunk_dirs:
        problems = interproscan_run_problems(directory)
        if problems:
            raise InterProScanRunUnusable(" ".join(problems))
        records.append(load_interproscan_run(directory) or {})
    if records:
        _check_same_release(records, chunk_dirs)
    header = _json_header(chunk_dirs[0] / RUN_JSON) if chunk_dirs else dict(release)
    taken: dict[str, str] = {}
    seen: dict[str, tuple[str, int]] = {}  # the sequence key -> the MD5 InterProScan gave the result and its length
    sent: dict[str, str] = {}
    chunk_entries: list[dict[str, Any]] = []
    panther = PantherSubfamilies()
    temporaries = {name: target / f".{name}.{os.getpid()}.tmp" for name in (RUN_JSON, RUN_TSV, RUN_PROTEOME)}
    results = rows = 0
    try:
        with open(temporaries[RUN_JSON], "w", encoding="utf-8") as out:
            out.write("{\n")
            for name, value in header.items():
                out.write(f"  {json.dumps(name)}: {json.dumps(value)},\n")
            out.write('  "results": [')
            for directory in chunk_dirs:
                kept = 0
                try:
                    for result in RunJsonStream(directory / RUN_JSON):
                        try:
                            key = sequence_key(str(result.get("sequence") or ""))
                        except NoUsableTranslation:
                            continue
                        if key not in scope or key in taken:
                            continue
                        taken[key] = directory.name
                        sequence = str(result.get("sequence") or "")
                        seen[key] = (str(result.get("md5") or sequence_md5(sequence)).upper(), len(sequence))
                        out.write(("\n" if results == 0 else ",\n") + "    " + json.dumps(result, ensure_ascii=False))
                        panther.add(result)
                        results += 1
                        kept += 1
                except RunJsonError as exc:
                    raise InterProScanRunUnusable(f"The run's JSON {directory / RUN_JSON} cannot be read: {exc}") from exc
                chunk_entries.append({"chunk": directory.name, "results_taken": kept})
            out.write("\n  ]\n}\n")
        missing = sorted(set(scope) - set(taken))
        if missing:
            tags = sorted(tag for key in missing for tag in scope[key].locus_tags)
            raise InterProScanRunUnusable(
                f"No InterProScan chunk of {ANNOTATOR} holds the result of {len(tags)} gene(s) of the scope: "
                f"{', '.join(tags[:30])}"
            )
        with (
            open(temporaries[RUN_TSV], "w", encoding="utf-8") as tsv_out,
            open(temporaries[RUN_PROTEOME], "w", encoding="utf-8") as fasta_out,
        ):
            for directory in chunk_dirs:
                ids = _fasta_keys(directory / RUN_PROTEOME)
                wanted = {identifier for identifier, key in ids.items() if taken.get(key) == directory.name}
                for record in SeqIO.parse(str(directory / RUN_PROTEOME), "fasta"):
                    if record.id in wanted:
                        sent[record.id] = ids[record.id]
                        fasta_out.write(f">{record.id}\n{record.seq}\n")
                with open(directory / RUN_TSV, encoding="utf-8", errors="replace") as source:
                    for line in source:
                        if line.strip() and not line.startswith("#") and line.split("\t", 1)[0].strip() in wanted:
                            tsv_out.write(line if line.endswith("\n") else line + "\n")
                            rows += 1
        for name, temporary in temporaries.items():
            os.replace(temporary, target / name)
    finally:
        for temporary in temporaries.values():
            temporary.unlink(missing_ok=True)
    first = records[0] if records else {}
    tsv = target / RUN_TSV
    keys = set(sent.values())
    record = {
        "tool": INTERPROSCAN_TOOL,
        "method": INTERPROSCAN_METHOD,
        "citation": INTERPROSCAN_CITATION,
        "tool_version": first.get("tool_version")
        or {"interproscan": header.get("interproscan-version"), "interpro": header.get("interpro-version")},
        "sample": sample,
        "input": f"the proteins of the consolidated BGCs of {sample}",
        "scope": dict(RUN_SCOPE),
        "proteome": {
            "file": RUN_PROTEOME,
            "proteins": len(sent),
            "sequence_keys": len(keys),
            "residues": sum(len(scope[key].translation) for key in keys),
            "contigs": None,
            "identifiers": RUN_IDENTIFIERS,
            "sha256": hashlib.sha256((target / RUN_PROTEOME).read_bytes()).hexdigest(),
            "notes": [],
        },
        "parameters": first.get("parameters") or {},
        "members": first.get("members") or {},
        "scheduling": first.get("scheduling") or {},
        "runs": [
            {**run, "chunk": directory.name}
            for chunk_record, directory in zip(records, chunk_dirs, strict=True)
            for run in chunk_record.get("runs") or []
        ],
        # A chunk's run that Nextflow stopped with `Buffer underflow` and that was started again (card T726): the failed attempts, with their
        # chunk. Written only when there was one, so the record of every other run is what it was.
        **(
            {
                "retries": [
                    {**retry, "chunk": directory.name}
                    for chunk_record, directory in zip(records, chunk_dirs, strict=True)
                    for retry in chunk_record.get("retries") or []
                ]
            }
            if any(chunk_record.get("retries") for chunk_record in records)
            else {}
        ),
        "results": {
            "tsv": RUN_TSV,
            "json": RUN_JSON,
            "tsv_sha256": hashlib.sha256(tsv.read_bytes()).hexdigest(),
            "tsv_bytes": tsv.stat().st_size,
            "json_bytes": (target / RUN_JSON).stat().st_size,
            "json_results": results,
            **tsv_summary(tsv),
            "tasks_by_chunk": {
                directory.name: (chunk_record.get("results") or {}).get("tasks_by_label") or {}
                for chunk_record, directory in zip(records, chunk_dirs, strict=True)
            },
            # What TreeGrafter gave the PANTHER matches of the scope's results (card T326), counted on the results
            # written above; the script is the one the chunks' records name (a chunk run before T326 names none).
            "panther": panther.record(
                ran=panther_ran((first.get("members") or {}).get("run") or []),
                treegrafter_sha256=(first.get("tool_version") or {}).get("treegrafter_script_sha256"),
            ),
            # Whether DeepTMHMM2 gave every protein of the scope a full-length topology (card T482).
            "deeptmhmm2": _assembled_topology(chunk_dirs, records, taken, seen, scope),
        },
        "chunks": chunk_entries,
    }
    manifest = interproscan_run_manifest_path(target, sample)
    temporary = manifest.with_name(f".{manifest.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(record, indent=2), encoding="utf-8")
    os.replace(temporary, manifest)
    return record


def _retry_summary(retries: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The failed attempts of the run's chunks as the annotator's summary lists them (the full entries, with the log tail, are in the
    run's record): the chunk, the attempt, why, the line Nextflow printed, where it said the error was and how long the attempt ran."""
    return [
        {
            "chunk": retry.get("chunk"),
            "attempt": retry.get("attempt"),
            "reason": retry.get("reason"),
            "signature": retry.get("signature"),
            "check_script": retry.get("check_script"),
            "join_mismatch": retry.get("join_mismatch"),
            "seconds": retry.get("seconds"),
        }
        for retry in retries
    ]


def _retry_note(retries: Sequence[Mapping[str, Any]]) -> str:
    chunks = sorted({str(retry.get("chunk")) for retry in retries})
    return (
        f"InterProScan {underflow_retry_words(retries)} in {len(chunks)} chunk(s) ({', '.join(chunks)}): the members that split the same FASTA "
        "raced on Nextflow's cache marker file (card T726); each failed attempt is in 'retries' of the run's record and the run was "
        "started again in a new Nextflow session"
    )


def _members(record: Mapping[str, Any], ingest: _Ingest) -> dict[str, Any]:
    """Per analysis: whether the run had it (and why not, from the record), whether it is a deep-learning member, what
    this annotator makes of its matches, and the locations and proteins of the scope it matched."""
    members = record.get("members") or {}
    ran = [str(name) for name in members.get("run") or []]
    deep = {str(name) for name in members.get("deep_learning") or []}
    not_run = {str(name): str(why) for name, why in (members.get("not_run") or {}).items()}
    by_key: dict[str, str] = {}
    for library in ingest.locations_on_scope:
        by_key.setdefault(_application_key(library), library)
    entries: dict[str, Any] = {}
    for name in [*ran, *sorted(not_run)]:
        use = member_use(name) or UNKNOWN_MEMBER_USE
        library = by_key.pop(_application_key(name), None)
        if library is None and _application_key(name).startswith("signalp"):
            library = by_key.pop("signalp", None)  # InterProScan writes SignalP-Euk's matches as library "SignalP"
        entry: dict[str, Any] = {"status": "run" if name in ran else "not_run"}
        if name in not_run:
            entry["why"] = not_run[name]
        entry["deep_learning"] = name in deep
        if name not in ran:
            entry["rows"] = "none: the run did not have this member"
        elif use.kind == _LOCALIZATION:
            entry["rows"] = (
                f"none here: left to the localization annotator ({LOCALIZATION_CARD})"
                if _application_key(name) in {_application_key(m) for m in LOCALIZATION_SOURCE_MEMBERS}
                else NOT_A_LOCALIZATION_SOURCE
            )
        else:
            entry["rows"] = f"domain rows at {use.level_hint}"
            if _application_key(name) in {_application_key(m) for m in ARCHITECTURE_MEMBERS}:
                entry["rows"] += ", and the domain architecture"
        entry["locations_on_scope_proteins"] = ingest.locations_on_scope.get(library, 0) if library else 0
        entry["scope_proteins_matched"] = len(ingest.proteins_on_scope.get(library, ())) if library else 0
        if library and library != name:
            entry["library_in_the_json"] = library
        entries[name] = entry
    for library in sorted(by_key.values()):
        entries[library] = {
            "status": "in the JSON, not in the run's record",
            "locations_on_scope_proteins": ingest.locations_on_scope[library],
            "scope_proteins_matched": len(ingest.proteins_on_scope[library]),
        }
    return entries


def _pathway_summary(coverage: _Ingest, proteins: Mapping[str, ProteinInput]) -> dict[str, Any]:
    """What :data:`PATHWAY_RULE_TEXT` did with the pathway cross-references of the scope's proteins (spec §12.5), read
    from the run of the scope, so a cached run says the same: per group (``MetaCyc``, ``Reactome:<species code>`` ...),
    whether it became rows, the species, the cross-references and genes as the tables count rows (once per locus tag
    that carries the protein), and why the others are no row. Nothing InterPro gives is left uncounted:
    ``cross_references`` is ``kept`` plus ``left_out``."""
    groups: dict[str, dict[str, Any]] = {}
    genes_with: set[str] = set()
    genes_kept: set[str] = set()
    for key, xrefs in coverage.pathways_by_key.items():
        tags = proteins[key].locus_tags
        for group, why in xrefs.values():
            entry = groups.setdefault(group, {"kept": why is None, "cross_references": 0, "genes": set(), "why": why})
            entry["cross_references"] += len(tags)
            entry["genes"].update(tags)
            genes_with.update(tags)
            if why is None:
                genes_kept.update(tags)
    by_group: dict[str, Any] = {}
    for group in sorted(groups, key=lambda g: (not groups[g]["kept"], -groups[g]["cross_references"], g)):
        entry = groups[group]
        out: dict[str, Any] = {"kept": entry["kept"]}
        database, _, code = group.partition(":")
        if database == REACTOME and code in REACTOME_SPECIES:
            species = REACTOME_SPECIES[code]
            out.update(species=species.name, ncbi_taxon=species.ncbi_taxon, fungal=species.fungal)
        out.update(cross_references=entry["cross_references"], genes=len(entry["genes"]))
        if entry["why"] is not None:
            out["why"] = entry["why"]
        by_group[group] = out
    kept = sum(entry["cross_references"] for entry in by_group.values() if entry["kept"])
    total = sum(entry["cross_references"] for entry in by_group.values())
    return {
        "rule": PATHWAY_RULE_TEXT,
        "method": PATHWAY_RULE_METHOD,
        "reactome_species": REACTOME_SPECIES_SOURCE,
        "fungal_reactome_species": {code: REACTOME_SPECIES[code].name for code in FUNGAL_REACTOME_CODES},
        "cross_references": total,
        "kept": kept,
        "left_out": total - kept,
        "genes_with_cross_references": len(genes_with),
        "genes_with_rows": len(genes_kept),
        "by_group": by_group,
    }


# --------------------------------------------------------------------------- the annotator


def reading_parameters() -> dict[str, Any]:
    """What this annotator's rows depend on besides its chunks' InterProScan and SMIPS runs (the runner's reading key,
    card T333, decision 42): this module's reading version, the architecture and pathway rules with the fungal species
    codes (card T325), and the vocabulary that gives each row its evidence class. A change of any of them re-reads the
    chunks' kept raw files; none decides how a tool runs, which is the cache key's (``describe``'s ``parameters``)."""
    return {
        "ingest_version": INGEST_VERSION,
        "architecture_rule": ARCHITECTURE_RULE_TEXT,
        "pathway_rule": PATHWAY_RULE_TEXT,
        "fungal_reactome_codes": list(FUNGAL_REACTOME_CODES),
        "vocabulary_version": vocabulary().version,
    }


def _smips_commit() -> str:
    """The SMIPS clone's commit, as SMIPS's record names it (``upstream:smips@<7 digits>``; ``unknown`` without one)."""
    from ..cassis import upstream_smips_dir
    from ..provenance import commit_record  # the one git reader of the clones (T645 moved it out of cassis.py)

    commit = commit_record(upstream_smips_dir(), "smips_commit").get("smips_commit")
    return str(commit)[:7] if commit else "unknown"


@register_annotator
class InterProScanIngest(Annotator):
    """``interproscan_ingest`` (T268, T316; spec §8, §12): InterProScan 6 and SMIPS on the proteins of the consolidated
    BGCs, as evidence rows, and the run the localization and transcription-factor annotators read. :meth:`describe`
    reads the install (what the rows depend on: the release, data, images and members); :meth:`annotate` runs
    InterProScan and SMIPS on a chunk and makes its rows; :meth:`finish` assembles the run of the scope
    (``bgc_annotate/interproscan/``) and summarises it."""

    name = ANNOTATOR
    tool = TOOL
    # Verified before any work: InterProScan (the install, every member's data and images, licensed.conf, Nextflow and
    # the container engine, which must answer) and SMIPS (its clone, its perl and InterProScan's five members).
    required_tools = (INTERPROSCAN_TOOL, "smips", "go")
    # T668: the licensed members of the run, SignalP 6 and Phobius, are the user's choice at `funsuite setup`: verified when the user chose
    # them (a chosen tool must work), said "not chosen at setup" otherwise.
    optional_licensed_tools = ("signalp6", "phobius")
    # T483: each go_term row (InterPro2GO's or PANTHER's) is one GO term, checked against the pinned Gene Ontology by the runner
    go_terms = ("go_term",)
    provides_run = INTERPROSCAN_RUN
    # One InterProScan run per chunk: each run has a fixed start-up (the HMM members' database loads, the deep-learning
    # images), so a chunk is large; chunks run one after the other, each with every CPU of the step. At most
    # INTERPROSCAN_BATCH_SIZE, so a chunk is one InterProScan search (search_size, card T332).
    chunk_size = 1000
    cpus_per_chunk = None

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._applications: list[str] = []
        self._left_out: dict[str, str] = {}
        self._interproscan_seconds = 0.0
        self._smips_seconds = 0.0
        self._chunks_run = 0

    def describe(self, context: AnnotatorContext) -> AnnotatorDescription:
        install = find_interproscan()
        if install is None:
            raise InterProScanRunUnusable(
                "InterProScan is not installed (funsuite setup --tools interproscan): the pre-flight should have said so"
            )
        installed = interproscan_install_record(install) or {}
        licensed = licensed_member_settings()
        # T655 (the user's decision of 2026-11-01): `funsuite bgc-annotate --no-deeptmhmm2`, `bgc_annotate.deeptmhmm2.enabled: false` and a web job's
        # `deeptmhmm2: false` ask this annotator (`AnnotatorContext.options["deeptmhmm2"]`, true when absent) for the run without DeepTMHMM2, the
        # critical path of a run on an engine that emulates its image. The application list is in the cache key below, so the chunks of the other run
        # are never served and neither run reads the other's.
        deeptmhmm2 = bool(context.options.get("deeptmhmm2", True))
        left_out = left_out_members(deeptmhmm2)
        applications = expected_applications(licensed, deeptmhmm2=deeptmhmm2)
        version = interproscan_pipeline_version(install) or "unknown"
        member_data = {str(k): str(v) for k, v in sorted((installed.get("member_data") or {}).items()) if v}
        treegrafter_sha256 = treegrafter_script_sha256(install)
        smips_version = _smips_commit()
        with self._lock:
            self._applications = applications
            self._left_out = left_out
            self._interproscan_seconds = self._smips_seconds = 0.0
            self._chunks_run = 0
        databases = (
            AnnotationDatabase(name="InterPro", version=INTERPRO_DATA_VERSION, version_source="live"),
            *(AnnotationDatabase(name=name, version=release, version_source="live") for name, release in member_data.items()),
        )
        # How the run is scheduled (card T591): speed only, so it is in the recorded command and in no cache key.
        schedule = scheduling_settings(context.cpus)
        command = tuple(
            build_interproscan_command(
                install,
                Path("<chunk>") / RUN_PROTEOME,
                Path("<chunk>"),
                engine=run_engine(installed) or "<engine>",
                cpus=schedule["task_cpus"],
                max_workers=schedule["workers"],
                sub_batch_size=schedule["sub_batch_size"],
                applications=applications,
                work_dir=Path("<chunk>") / "interproscan_work",
                nextflow="nextflow",
                formats=("json", "tsv"),
                outprefix="interproscan",
                goterms=True,
                pathways=True,
            )
        )
        tool_runs = (
            ToolRunDescription(tool=TOOL, tool_version=version, version_source="live", databases=databases, command=command),
            ToolRunDescription(
                tool=SMIPS_TOOL,
                tool_version=smips_version,
                version_source="live",
                command=("perl", "smips.pl", f"<chunk>/{SMIPS_DIR}/proteins.fasta.tsv"),
            ),
            ToolRunDescription(tool="funsuite", tool_version=FUNSUITE_VERSION, version_source="live"),
        )
        context.log(
            f"{ANNOTATOR}: InterProScan {version} (InterPro {INTERPRO_DATA_VERSION}) with {len(applications)} member(s) "
            f"({', '.join(applications)}), GO terms and pathways, then SMIPS ({smips_version}), on the proteins of the "
            "consolidated BGCs the cache does not hold"
            + "".join(f"; {name} {why.split(' (', 1)[0]}" for name, why in left_out.items())
        )
        return AnnotatorDescription(
            tool_version=version,
            version_source="live",
            databases=databases,
            # What decides the tool run (the cache key): a change runs InterProScan and SMIPS again on every protein.
            parameters={
                "applications": applications,
                "goterms": True,
                "pathways": True,
                "precalc_lookup": False,
                "interproscan_commit": installed.get("commit"),
                "member_data": member_data,
                "images": {image: INTERPROSCAN_IMAGE_DIGESTS.get(image) for image in interproscan_images(applications)},
                # PANTHER's TreeGrafter script (card T343, board decision 42): setup puts upstream's fix in place of the
                # release's, with which no match gets a subfamily (card T326), so a chunk made with another script is
                # never served (each tree runs InterProScan once more on every BGC protein).
                "treegrafter_script": {"sha256": treegrafter_sha256, "commit": treegrafter_script_commit(treegrafter_sha256)},
                "licensed": {name: settings.get("mode") for name, settings in sorted(licensed.items())},
                "smips": {"commit": smips_version, "applications": "the five of smips.pl line 305"},
                # FunSuite runs the two tools (the command, the run's configuration, SMIPS's input): another release is
                # another tool run, never a reading of this one.
                "funsuite_version": FUNSUITE_VERSION,
                # Card T591: the schedule is speed only (`--max-workers`, `--cpus`, the threads of DeepTMHMM2 and MobiDB-lite) and in
                # no key, and `--subBatchSize` gave identical results on 27 proteins (it is None by default, the pipeline's 500). A
                # sub-batch that is set changes which proteins a PANTHER, CATH, SUPERFAMILY, MobiDB-lite, PRINTS or DeepTMHMM2 task
                # searches together, so it is in the key when set (the default adds nothing: no cached tree is run again for T591).
                **({"sub_batch_size": schedule["sub_batch_size"]} if schedule["sub_batch_size"] is not None else {}),
            },
            # What decides only how the chunks' kept raw files are read (the reading key, card T333): a change re-reads
            # every chunk's raw files (reread), InterProScan and SMIPS not run, so rows of another reading are never
            # served and no tool run is spent on them.
            reading_parameters=reading_parameters(),
            command=(),
            inputs=(),
            tool_runs=tool_runs,
        )

    def reread(self, proteins: Sequence[ProteinInput], raw_dir: Path, context: AnnotatorContext) -> RowsBySubject:
        """The rows of ``proteins`` made again from a cached chunk's own InterProScan and SMIPS runs (``raw_dir``: its
        record, ``interproscan.json``, ``proteins.fasta`` and ``smips/``, read and left as they are), by the same
        reading as :meth:`annotate` (card T333): the runner calls it when only :func:`reading_parameters` changed, so
        neither InterProScan nor ``smips.pl`` runs. The search size of a PIRSF or PIRSR row is read from the chunk's own
        ``proteins.fasta`` (:func:`search_size`), so a chunk made before card T332 gains it."""
        record = load_interproscan_run(raw_dir)
        if record is None:
            raise InterProScanRunUnusable(f"{raw_dir} holds no *{RUN_MANIFEST_SUFFIX}: the chunk's InterProScan run is not there")
        return self._rows_of_run(proteins, raw_dir, record, context)

    def _rows_of_run(
        self, proteins: Sequence[ProteinInput], run_dir: Path, record: Mapping[str, Any], context: AnnotatorContext
    ) -> RowsBySubject:
        """The rows of ``proteins`` from one chunk's InterProScan run (``run_dir`` and its ``record``) and SMIPS's run on
        it (``run_dir/smips``): the one reading of :meth:`annotate` and :meth:`reread`."""
        chunk = {protein.seq_key: protein for protein in proteins}
        ingest = ingest_run(run_dir, record, chunk, search_proteins=search_size(run_dir))
        missing = sorted(set(chunk) - ingest.keys_found)
        if missing:
            raise missing_proteins_error(missing, chunk, run_dir, context.sample_dir, ingest.results)
        smips = read_smips(run_dir / SMIPS_DIR, _fasta_keys(run_dir / RUN_PROTEOME), chunk)
        return {key: [*ingest.rows_by_key.get(key, []), *smips.rows_by_key.get(key, [])] for key in chunk}

    def annotate(self, proteins: Sequence[ProteinInput], workdir: Path, context: AnnotatorContext) -> RowsBySubject:
        from ..cassis import SmipsProtein, run_smips_on_interproscan_run

        with self._lock:
            applications = list(self._applications)
            left_out = dict(self._left_out)
        # The members of describe()'s cache key, the container engine (it must answer) and Nextflow; nothing downloads.
        prepare_interproscan(None, applications)
        sent = [SmipsProtein(tag, protein.translation) for protein in proteins for tag in protein.locus_tags]
        started = time.monotonic()
        record = run_interproscan_on_proteins(
            sent,
            workdir,
            sample=context.sample_id,
            parameters=run_parameters(applications, cpus=context.cpus, left_out=left_out),
            limit=context.limit,
            input_label=f"{len(proteins)} protein(s) of the consolidated BGCs of {context.sample_id}",
            identifiers=RUN_IDENTIFIERS,
            scope=RUN_SCOPE,
            progress=lambda message: context.log(f"{ANNOTATOR}: {message}"),
        )
        interproscan_seconds = time.monotonic() - started
        started = time.monotonic()
        run_smips_on_interproscan_run(
            workdir,
            workdir / SMIPS_DIR,
            sample=context.sample_id,
            limit=context.limit,
            progress=lambda message: context.log(f"{ANNOTATOR}: {message}"),
        )
        smips_seconds = time.monotonic() - started
        rows = self._rows_of_run(proteins, workdir, record, context)
        with self._lock:
            self._interproscan_seconds += interproscan_seconds
            self._smips_seconds += smips_seconds
            self._chunks_run += 1
        return rows

    def finish(
        self, description: AnnotatorDescription, rows: Mapping[str, Sequence[Mapping[str, Any]]], context: AnnotatorContext
    ) -> AnnotatorDescription:
        if context.step_dir is None:
            raise ValueError(f"{ANNOTATOR} writes its run under the step's directory, which the runner did not give")
        target = context.step_dir / INTERPROSCAN_RUN
        record = assemble_run(
            context.chunk_dirs,
            target,
            context.proteins,
            context.sample_id,
            release={"interproscan-version": description.tool_version, "interpro-version": INTERPRO_DATA_VERSION},
        )
        coverage = ingest_run(target, record, context.proteins, make_rows=False)
        with self._lock:
            seconds = {TOOL: self._interproscan_seconds, SMIPS_TOOL: self._smips_seconds}
            chunks_run = self._chunks_run
        # The command stays describe()'s, with <chunk> for each chunk's directory: every chunk's own command, with its
        # paths, is in its run's record (``runs`` of the assembled record), and a cached re-run reports the same one.
        tool_runs = tuple(
            replace(entry, wall_time_s=round(seconds[entry.tool], 3)) if entry.tool in seconds else entry
            for entry in description.tool_runs
        )
        notes = []
        if coverage.unknown_libraries:
            notes.append(
                f"InterProScan matches of {', '.join(sorted(coverage.unknown_libraries))}, a member FunSuite's table of "
                "InterProScan 6.0.3.0 does not know, are domain rows at E3"
            )
        summary = self._summary(record, coverage, rows, context, target, chunks_run)
        retries = record.get("retries") or []
        if retries:
            # Never silent (card T726): a chunk whose Nextflow run died of the splitFasta cache race was run again, and its record says so.
            # The step's log says it, never a report warning (the user, 2026-11-07: "only log"): a retried run that then completed is no problem.
            context.log(f"{ANNOTATOR}: {_retry_note(retries)}")
        panther = summary["panther_subfamilies"]
        if panther["status"] in ("none_placed", "no_subfamily"):
            # Never silent (card T326): the PANTHER rows carry families only, and a reader of subfamilies is told why.
            notes.append(f"PANTHER: {panther['statement']}" + (f" {panther['known_cause']}" if panther["known_cause"] else ""))
        pathways = summary["pathways"]
        unplaced = {
            group: entry["cross_references"]
            for group, entry in pathways["by_group"].items()
            if not entry["kept"] and entry.get("why") != NOT_A_FUNGUS
        }
        if unplaced:
            notes.append(
                "InterPro cross-references pathways the pathway rule (card T325) cannot place: "
                + ", ".join(f"{group} ({count})" for group, count in unplaced.items())
                + "; they are left out and counted in metadata.annotator_summaries.interproscan_ingest.pathways (a later "
                "Reactome or InterPro release may need FunSuite's table of Reactome species)"
            )
        context.log(
            f"{ANNOTATOR}: InterProScan {coverage.version} (InterPro {coverage.interpro_version}) run of "
            f"{summary['run']['proteins']} protein(s) of the consolidated BGCs, {len(summary['run']['members_run'])} "
            f"member(s); {chunks_run} chunk(s) run now; {summary['rows']['gene_rows']} gene row(s) on "
            f"{summary['rows']['genes']} gene(s); SMIPS {summary['smips']['anchor_genes']} anchor gene(s); pathway "
            f"cross-references: {pathways['kept']} kept as rows (MetaCyc and fungal Reactome events), "
            f"{pathways['left_out']} left out and counted; PANTHER subfamilies: {panther['with_subfamily']} of "
            f"{panther['matches']} match(es)"
            + (f"; {summary['unreleased_patch']['statement']}" if summary["unreleased_patch"] else "")
        )
        return replace(description, tool_runs=tool_runs, notes=tuple(notes), summary=summary)

    def _summary(
        self,
        record: Mapping[str, Any],
        coverage: _Ingest,
        rows: Mapping[str, Sequence[Mapping[str, Any]]],
        context: AnnotatorContext,
        run_dir: Path,
        chunks_run: int,
    ) -> dict[str, Any]:
        """The run's summary (``metadata.annotator_summaries.interproscan_ingest``): the run and its members, the
        coverage of the scope, the rows per feature type and per member as the tables hold them (once per locus tag that
        carries the protein), and SMIPS's anchors."""
        by_type: dict[str, dict[str, int]] = {}
        by_member: dict[str, int] = {}
        genes_with: dict[str, set[str]] = {}
        anchor_types: dict[str, int] = {}
        anchor_genes: set[str] = set()
        smips_methods: set[str] = set()
        for key, protein_rows in rows.items():
            tags = context.proteins[key].locus_tags
            for row in protein_rows:
                entry = by_type.setdefault(row["feature_type"], {"gene_rows": 0, "genes": 0})
                entry["gene_rows"] += len(tags)
                genes_with.setdefault(row["feature_type"], set()).update(tags)
                if row["feature_type"] == "domain":
                    member = row["qualifiers"].get("member") or "?"
                    by_member[member] = by_member.get(member, 0) + len(tags)
                elif row["feature_type"] == "miner_core_call":
                    anchor = str(row["qualifiers"].get("anchor_type"))
                    anchor_types[anchor] = anchor_types.get(anchor, 0) + len(tags)
                    anchor_genes.update(tags)
                    smips_methods.add(str(row["method"]))
        for feature_type, tags in genes_with.items():
            by_type[feature_type]["genes"] = len(tags)
        members = record.get("members") or {}
        results = record.get("results") or {}
        with_rows = sum(1 for key in context.proteins if any(r["tool"] != SMIPS_TOOL for r in rows.get(key, ())))
        return {
            "interproscan_version": coverage.version,
            "interpro_version": coverage.interpro_version,
            "run": {
                "dir": _tree_path(run_dir, context.sample_dir),
                "scope": "the proteins of the consolidated BGCs (decision 41)",
                "proteins": (record.get("proteome") or {}).get("proteins"),
                "sequence_keys": (record.get("proteome") or {}).get("sequence_keys"),
                "chunks": len(record.get("chunks") or []),
                "chunks_run_now": chunks_run,
                "seconds_of_the_chunks": round(sum(float(run.get("seconds") or 0) for run in record.get("runs") or []), 1),
                "json_results": coverage.results,
                "json_bytes": coverage.json_bytes,
                "largest_result_chars": coverage.largest_result_chars,
                "tsv_rows": results.get("rows"),
                "read": "interproscan.json, streamed one result at a time (SMIPS reads the TSV)",
                "members_run": list(members.get("run") or []),
                "deep_learning_members_run": list(members.get("deep_learning") or []),
                **({"retries": _retry_summary(record.get("retries") or [])} if record.get("retries") else {}),
            },
            "members": _members(record, coverage),
            "scope": {
                "proteins": len(context.proteins),
                "found_in_the_run": len(coverage.keys_found),
                "with_a_match": len(coverage.keys_with_matches),
                "with_interproscan_rows": with_rows,
                "no_match": len(coverage.keys_found) - len(coverage.keys_with_matches),
            },
            "rows_by_feature_type": dict(sorted(by_type.items())),
            "domain_rows_by_member": dict(sorted(by_member.items())),
            "pathways": _pathway_summary(coverage, context.proteins),
            # What TreeGrafter gave the PANTHER matches of the run of the scope (card T326; ``assemble_run``).
            "panther_subfamilies": dict(results.get("panther") or {}),
            # The one file of the install that is not the release's: said in the report's text (card T488), from the run's record.
            "unreleased_patch": treegrafter_patch(record.get("tool_version")),
            "rows": {
                "gene_rows": sum(entry["gene_rows"] for entry in by_type.values()),
                "genes": len({tag for tags in genes_with.values() for tag in tags}),
            },
            "smips": {
                "method": sorted(smips_methods),
                "read": f"smips.pl on the rows of its five members of each chunk's run ({SMIPS_DIR}/ of the chunk)",
                "anchor_genes": len(anchor_genes),
                "anchor_types": dict(sorted(anchor_types.items())),
                "genes_with_rows": sorted(anchor_genes),
            },
        }
