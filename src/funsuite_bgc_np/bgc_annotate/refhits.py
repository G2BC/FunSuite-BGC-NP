"""BGC Annotate: characterized references, DIAMOND against MIBiG, MITE, Swiss-Prot Fungi and FunBGCs (T270;
spec ``docs/bgc_annotate.md`` §3, §4.1, §5, §6.2 P1, §8, §9 and §17, "The characterized-reference annotator").

The annotator ``reference_homology`` searches every protein of the consolidated BGCs (spec §1; decision 41: the BGC
proteins of every BGC Mining tool) against the four reference databases ``funsuite setup --tools refhits`` installs
(:mod:`funsuite_bgc_np.refhits_db`), one DIAMOND database per source: ``diamond blastp --ultra-sensitive --evalue
1e-5 --max-target-seqs 25 --max-hsps 1 --query-cover 50 --subject-cover 50`` (the card's options, verified on DIAMOND
2.2.8). Every hit is one ``ref_hit`` row (``upstream:diamond@<version>``: identity, coverages, E-value and bit score are
DIAMOND's own), whose qualifiers carry the reference's metadata as its source records it: database, name, function, EC
numbers, MIBiG accession and gene-function category, MITE reactions, ``taxon_is_fungal``, the claim categories with
experimental evidence (``experimental_claims``) and the evidence of each EC number (``ec_experimental``). Since T490 a Swiss-Prot
reference also carries its EC numbers' own evidence (``ec_evidence``) and its KEGG Orthology cross-references (``kegg_ko``),
which no level reads: they are for reconciliation's EC consensus and KO support (``null`` for the other sources).

**The level and the function that transfers (T468, board decision 61).** E1 is split in two, both made from the reference's
metadata when the rows are read (:func:`reference_evidence`; the rules are ``TOOL_DEFAULTS["bgc_annotate"]``, so changing what
counts needs no database rebuild and no new search):

* **the level**, ``experimental`` of the row: the reference has experimental evidence of its function (Swiss-Prot: an
  experimentally evidenced claim of a category of ``ref_hit_e1_claim_categories`` (T526: an activity, a hedged activity,
  membership of a pathway or a phenotype; a localisation or another statement alone gives no level), or an EC number with evidence
  of its own; MIBiG: a gene function recorded with any evidence
  method; MITE: a reaction evidence code other than inference; FunBGCs: never). A hit to such a reference at the E1 thresholds is
  an E1 candidate (``level_hint`` ``E1``); a reference whose function rests on similarity (``ECO:0000250``, ``305``) never gives E1.
* **the function**, ``experimental_activity`` of the row and ``ec_transferable``: a reaction class, an EC number (the REF family of
  the EC consensus, P17) and a reference product name (P18, rung N3) transfer only from a *shown activity* (Swiss-Prot: an
  experimentally evidenced ``activity`` claim (a CATALYTIC ACTIVITY line with ``ECO:0000269`` is one), whose EC numbers all
  transfer; since T526 an EC number tagged experimental on the description alone transfers nothing, unless
  ``ref_hit_ec_own_evidence_transfers``; MIBiG: a gene function with an activity assay or a heterologous expression; MITE: any experimental reaction code,
  as before). An E1 candidate whose reference shows no activity carries ``function_withheld``, the reason, and the gene's summary
  says it.

**The taxon relation (T437, board decisions 56 and 57, audit C03).** Every row also says how the reference's organism is related to the
genome being annotated: ``taxon_relation`` R0 (the genome's own record) to R5 (another order) or ``not_assessed``, ``taxon_relation_basis``,
``non_independent`` (R0, R1 and R2: hits to the same strain or species count by default but are flagged), the reference's ``ref_taxid`` and
how it was resolved (``ref_taxid_source``), from the pinned NCBI taxonomy and the reviewed ``taxon_synonyms.tsv``
(:mod:`funsuite_bgc_np.taxon_relation`; ``funsuite-heuristic:taxon-relation``). The genome's own taxon is the consolidated report's (``tax_id``,
else ``organism``); a genome that records neither gives every row ``not_assessed`` and the summary says so. The relation is made when the rows
are read (it is in :func:`reading_parameters`), so no database is rebuilt and no search repeated; reconciliation leaves the non-independent
rows out for the second reading that gives ``GeneAnnotation.level_independent``.

Level hints (spec §5, thresholds in ``TOOL_DEFAULTS["bgc_annotate"]``, calibrated by T282): ``E1`` for a hit to an
experimental reference at identity >= 0.50 with query and target coverage >= 0.80 (an **E1 candidate**: it becomes a
gene's E1 only after reconciliation, T279, which checks class consistency and P1's P450 identity, and integrity, T277);
``E3`` at identity >= 0.30; ``E4`` below. The chunks run through the runner's per-key cache like DeepLoc's in
``localization`` (500 proteins a chunk, each with every CPU), and DIAMOND's own tables are kept in
``raw/reference_homology/<chunk>/``. What decides only how those tables are read into rows (the thresholds, the evidence rules, the
rows version, the vocabulary) is the **reading key** (T468, as T333 and T478 for ``interproscan_ingest``, ``dbcan``, ``kofamscan`` and
``eggnog_mapper``): a change of it makes the runner read every cached chunk's kept DIAMOND tables again
(:meth:`ReferenceHomology.reread`) and run DIAMOND on nothing.
"""

from __future__ import annotations

import json
import shutil
import tempfile
import threading
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from ..annotation_contract import NoUsableTranslation, normalize_translation, sequence_key, vocabulary
from ..consolidation.models import AnnotationDatabase, upstream_method
from ..curated_bgc import TOOL as CURATED_BGC_TOOL
from ..defaults import TOOL_DEFAULTS
from .. import ec_nomenclature as ecn
from .. import refhits_claims as claims_mod
from .. import refhits_db as refdb
from .. import taxon_relation as taxrel
from ..taxonomy import TOOL as TAXONOMY_TOOL
from ..taxonomy import Taxonomy
from .annotator import (
    Annotator,
    AnnotatorContext,
    AnnotatorDescription,
    BgcInput,
    ProteinInput,
    RowsBySubject,
    register_annotator,
)
from . import funbgcs_entry_similarity as funbgcs_similarity
from . import mibig_entry_similarity as entry_similarity
from . import reference_holdout as holdout_mod

#: The annotator's id (spec §8) and the tool it runs.
ANNOTATOR = "reference_homology"
TOOL = "DIAMOND"
REF_HIT = "ref_hit"
#: The version of the row rules below (level hints, qualifiers): in the cache key, so a change annotates every protein
#: again.
ROWS_VERSION = "5"  # 5 (T437): the taxon relation of the hit to the genome (``taxon_relation`` and its siblings, ``non_independent``); 4 (T468): the level and the function that transfers (``experimental``, ``experimental_activity``, ``ec_transferable``, ``function_withheld``; no ``e1_withheld``); 3 (T490): the per-EC qualifiers; 2 (T445): the claim-level ``experimental``
LEVEL_NOTE = (
    "E1 is a candidate until reconciliation (class consistency, the P450 identity of P1) and integrity "
    "confirm it (spec §5)"
)


#: Said wherever the MIBiG release of the reference search is recorded (T491, decision 56): the KnownClusterBlast route is another
#: reference and keeps antiSMASH's bundled data version on its own rows.
MIBIG_RELEASE_NOTE = (
    "MIBiG 5.0rc1 is a pre-release (the newest MIBiG 5 file; re-pin to 5.0 final when it is published). This is FunSuite's own "
    "reference search; the KnownClusterBlast rows (antiSMASH's KnownClusterBlast data, all taxa) record their own data_version."
)


def mibig_release_record() -> dict[str, Any]:
    """The MIBiG release of the reference search, recorded apart from ``kcb_data_version`` (T491): ``refhits_mibig_release`` and
    ``refhits_mibig_release_status`` in the tool run's parameters and the annotator's summary."""
    return {
        "refhits_mibig_release": refdb.MIBIG_RELEASE,
        "refhits_mibig_release_status": "pre-release",
        "refhits_mibig_release_note": MIBIG_RELEASE_NOTE,
    }


def ref_hit_thresholds() -> dict[str, float]:
    """The level-hint thresholds of a ``ref_hit`` (spec §5): ``TOOL_DEFAULTS["bgc_annotate"]``, calibrated by T282."""
    section = TOOL_DEFAULTS["bgc_annotate"]
    return {
        "e1_min_identity": float(section["ref_hit_e1_min_identity"]),
        "e1_min_coverage": float(section["ref_hit_e1_min_coverage"]),
        "e3_min_identity": float(section["ref_hit_e3_min_identity"]),
    }


#: How a claim category reads in the reason a reference's function does not transfer (T445, T468).
CLAIM_WORDS: Mapping[str, str] = {
    "activity_hedged": "a hedged statement of an activity",
    "pathway_membership": "membership of a pathway or gene cluster",
    "phenotype": "a phenotype",
    "localisation": "its localisation",
    "other": "other statements",
}
#: The EC number of an entry's name with experimental evidence of its own, which transfers nothing unless ``ec_own_evidence_transfers`` (T526).
EC_TAG_WORDS = "an EC number of its name"


def _and(words: Sequence[str]) -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


@dataclass(frozen=True)
class EvidenceRules:
    """What counts as experimental evidence of a reference's function (the level) and as a shown activity (the function that
    transfers), T468, board decision 61: ``TOOL_DEFAULTS["bgc_annotate"]`` ``ref_hit_e1_claim_categories``,
    ``ref_hit_activity_claim_categories``, ``ref_hit_activity_methods`` and (T526) ``ref_hit_ec_own_evidence_transfers``, checked."""

    e1_claim_categories: frozenset[str]
    activity_claim_categories: frozenset[str]
    activity_methods: Mapping[str, frozenset[str]]
    #: T526: whether an EC number with experimental evidence of its own (a description tag) transfers from an entry that claims no activity.
    ec_own_evidence_transfers: bool = False

    @classmethod
    def from_defaults(cls) -> EvidenceRules:
        section = TOOL_DEFAULTS["bgc_annotate"]
        level = tuple(section["ref_hit_e1_claim_categories"])
        activity = tuple(section["ref_hit_activity_claim_categories"])
        for name, categories in (("ref_hit_e1_claim_categories", level), ("ref_hit_activity_claim_categories", activity)):
            unknown = sorted(set(categories) - set(claims_mod.CATEGORIES))
            if unknown:
                raise ValueError(f"{name} names {unknown}, which are no claim category of refhits_claims ({list(claims_mod.CATEGORIES)})")
        if not set(activity) <= set(level):
            raise ValueError("ref_hit_activity_claim_categories lists a category that ref_hit_e1_claim_categories does not: a shown activity is experimental evidence")
        methods = {str(db): frozenset(str(m) for m in found) for db, found in section["ref_hit_activity_methods"].items()}
        own = section.get("ref_hit_ec_own_evidence_transfers", False)
        if not isinstance(own, bool):
            raise ValueError("ref_hit_ec_own_evidence_transfers is true or false")
        return cls(frozenset(level), frozenset(activity), methods, own)

    def record(self) -> dict[str, Any]:
        """The rules as a run records them (and as the reading key holds them): sorted lists."""
        return {
            "e1_claim_categories": sorted(self.e1_claim_categories),
            "activity_claim_categories": sorted(self.activity_claim_categories),
            "activity_methods": {db: sorted(found) for db, found in sorted(self.activity_methods.items())},
            "ec_own_evidence_transfers": self.ec_own_evidence_transfers,
        }


@dataclass(frozen=True)
class ReferenceEvidence:
    """What one reference's metadata gives the rows of its hits (:func:`reference_evidence`)."""

    #: The level: experimental evidence of the function of any kind (what an E1 candidate needs).
    experimental: bool
    #: The function: a shown activity (what a reaction class, an EC number and a product name need).
    experimental_activity: bool
    #: The EC numbers of the reference that may transfer: all of them where an activity is shown, else (only with ``ec_own_evidence_transfers``,
    #: T526) those whose own evidence is experimental.
    ec_transferable: tuple[str, ...]
    #: Why the function does not transfer although the reference is experimental (``None``: it transfers, or nothing is experimental).
    function_withheld: str | None


def reference_evidence(meta: Mapping[str, Any], rules: EvidenceRules) -> ReferenceEvidence:
    """The level flag, the function flag, the transferable EC numbers and the reason a function is withheld, from the metadata of
    a reference as ``<db>.refs.tsv`` records it and the rules. Swiss-Prot Fungi is read from the claim categories with
    experimental evidence (``experimental_claims``) and the ECs with experimental evidence of their own (``ec_experimental``),
    MIBiG from the evidence methods of its gene function, MITE from its stored flag (every experimental reaction code shows a
    reaction, as before), any other source (FunBGCs) has none."""
    database = meta.get("database")
    ecs = tuple(str(ec) for ec in meta.get("ec") or ())
    if database == refdb.SWISSPROT_FUNGI.title:
        claims = set(meta.get("experimental_claims") or ())
        experimental_ecs = {str(ec) for ec in meta.get("ec_experimental") or ()}
        activity = bool(claims & rules.activity_claim_categories)
        # T526: an EC tagged experimental on the description of an entry that claims no activity transfers only if the rules say so; an
        # EC of a CATALYTIC ACTIVITY line with that evidence makes the entry an activity (an ``activity`` claim), so all its ECs transfer
        transferable = ecs if activity else tuple(ec for ec in ecs if ec in experimental_ecs and rules.ec_own_evidence_transfers)
        level = activity or bool(claims & rules.e1_claim_categories) or bool(experimental_ecs)
        withheld = None
        if level and not activity and not transferable:
            named = [c for c in claims_mod.CATEGORIES if c in claims and c in rules.e1_claim_categories]
            named = [c for c in named if c != "other"] or named
            words = [CLAIM_WORDS.get(c, c) for c in named] + ([EC_TAG_WORDS] if experimental_ecs else [])
            withheld = "its Swiss-Prot entry has experimental evidence of " + _and(words) + ", not of an activity"
        return ReferenceEvidence(level, activity, transferable, withheld)
    if database == refdb.MIBIG.title:
        methods = refdb.mibig_methods(meta)
        level = bool(meta.get("experimental"))
        shown = rules.activity_methods.get(refdb.MIBIG.title, frozenset())
        activity = bool(set(methods) & shown)
        withheld = None
        if level and not activity:
            withheld = f"its MIBiG gene function is recorded with {_and(methods)}, not with {' or '.join(sorted(shown)) or 'an activity assay'}"
        return ReferenceEvidence(level, activity, (), withheld)
    if database == refdb.MITE.title:
        level = bool(meta.get("experimental"))
        return ReferenceEvidence(level, level, (), None)
    return ReferenceEvidence(False, False, (), None)


def level_hint(identity: float, q_coverage: float, t_coverage: float, experimental: bool, thresholds: Mapping[str, float]) -> str:
    """Spec §5: ``E1`` (a candidate) for an experimental reference at the E1 identity and both coverages, ``E3`` at the
    E3 identity, ``E4`` below it."""
    if experimental and identity >= thresholds["e1_min_identity"] and min(q_coverage, t_coverage) >= thresholds["e1_min_coverage"]:
        return "E1"
    if identity >= thresholds["e3_min_identity"]:
        return "E3"
    return "E4"


def level_rule(thresholds: Mapping[str, float]) -> str:
    return (
        f"E1 candidate: a reference with experimental evidence of its function at identity >= {thresholds['e1_min_identity']:g} and query "
        f"and target coverage >= {thresholds['e1_min_coverage']:g} (a reaction class, an EC number and a name transfer only from a shown "
        f"activity); E3: identity >= {thresholds['e3_min_identity']:g}; E4: below it"
    )


def _evidence_class() -> str:
    return next(e.evidence_class for e in vocabulary().feature_types[REF_HIT].emitters if e.annotator == ANNOTATOR)


def _label(meta: Mapping[str, Any], ref_id: str) -> str:
    name = meta.get("name") or ref_id
    organism = meta.get("organism")
    return f"{name} ({organism})" if organism else str(name)


def hit_rows(
    hits_by_db: Mapping[str, Sequence[Mapping[str, Any]]],
    references_by_db: Mapping[str, Mapping[str, Mapping[str, Any]]],
    databases: Sequence[refdb.InstalledDatabase],
    version: str,
    thresholds: Mapping[str, float],
    rules: EvidenceRules | None = None,
    relations: taxrel.RelationContext | None = None,
    holdout: holdout_mod.HoldoutFilter | None = None,
    tally: holdout_mod.HoldoutTally | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """``ref_hit`` rows by query (sequence key or FASTA id): every DIAMOND hit, database by database in
    :data:`~funsuite_bgc_np.refhits_db.SOURCES` order, best first (bit score, then E-value, then reference id), each
    with its rank in its database and the reference's metadata. ``experimental`` of a row is the E1 level flag and
    ``experimental_activity`` the function flag (:func:`reference_evidence`, T468). ``relations`` (T437) gives every row the taxon relation of
    its reference to the genome (:meth:`~funsuite_bgc_np.taxon_relation.RelationContext.qualifiers`); ``None`` (the standalone command on a
    FASTA, which has no genome) writes none of those qualifiers: "not recorded", read as ``not_assessed``. ``holdout`` (T441 part (a), :mod:`~funsuite_bgc_np.bgc_annotate.reference_holdout`)
    leaves out the hits a hold-out mode removes BEFORE the rows are ranked (``tally`` counts them); ``None`` is production: every hit is a row."""
    if holdout is not None:
        hits_by_db = holdout.apply(hits_by_db, references_by_db, tally=tally)
    method = upstream_method("diamond", version)
    evidence_class = _evidence_class()
    rule = level_rule(thresholds)
    rules = rules or EvidenceRules.from_defaults()
    out: dict[str, list[dict[str, Any]]] = {}
    for database in databases:
        by_query: dict[str, list[Mapping[str, Any]]] = {}
        for hit in hits_by_db.get(database.key) or []:
            by_query.setdefault(str(hit["qseqid"]), []).append(hit)
        references = references_by_db.get(database.key) or {}
        for query in sorted(by_query):
            ordered = sorted(by_query[query], key=lambda h: (-float(h["bitscore"]), float(h["evalue"]), str(h["sseqid"])))
            for rank, hit in enumerate(ordered, start=1):
                ref_id = str(hit["sseqid"])
                meta = references.get(ref_id)
                if meta is None:
                    raise ValueError(f"DIAMOND named the subject {ref_id!r}, which is not a reference of {database.key}")
                identity = round(float(hit["pident"]) / 100.0, 6)
                q_coverage = round(float(hit["qcovhsp"]) / 100.0, 6)
                t_coverage = round(float(hit["scovhsp"]) / 100.0, 6)
                evidence = reference_evidence(meta, rules)
                level = level_hint(identity, q_coverage, t_coverage, evidence.experimental, thresholds)
                qualifiers = {
                    **{key: meta.get(key) for key in refdb.METADATA_KEYS},
                    # T468: the level and the function that transfers, made from the metadata above and the rules
                    "experimental": evidence.experimental,
                    "experimental_activity": evidence.experimental_activity,
                    "ec_transferable": list(evidence.ec_transferable),
                    "rank": rank,
                    "s_start": int(hit["sstart"]),
                    "s_end": int(hit["send"]),
                    "q_length": int(hit["qlen"]),
                    "s_length": int(hit["slen"]),
                    "alignment_length": int(hit["length"]),
                    "e1_candidate": level == "E1",
                    "level_rule": rule,
                    "level_note": LEVEL_NOTE,
                }
                if relations is not None:
                    qualifiers.update(relations.qualifiers(meta, identity, q_coverage, t_coverage))
                if level == "E1" and evidence.function_withheld:
                    qualifiers["function_withheld"] = evidence.function_withheld
                out.setdefault(query, []).append(
                    {
                        "tool": TOOL,
                        "tool_version": version,
                        "method": method,
                        "db_name": database.key,
                        "db_version": database.release,
                        "feature_type": REF_HIT,
                        "feature_id": f"{database.key}:{ref_id}",
                        "feature_label": _label(meta, ref_id),
                        "q_start": int(hit["qstart"]),
                        "q_end": int(hit["qend"]),
                        "score": float(hit["bitscore"]),
                        "score_kind": "bitscore",
                        "evalue": float(hit["evalue"]),
                        "identity": identity,
                        "q_coverage": q_coverage,
                        "t_coverage": t_coverage,
                        "evidence_class": evidence_class,
                        "level_hint": level,
                        "qualifiers": qualifiers,
                    }
                )
    return out


def search_rows(
    search: refdb.ReferenceSearch,
    proteins: Sequence[tuple[str, str]],
    workdir: Path,
    threads: int,
    limit: Any,
    version: str,
    relations: taxrel.RelationContext | None = None,
    holdout: holdout_mod.HoldoutFilter | None = None,
    tally: holdout_mod.HoldoutTally | None = None,
) -> tuple[dict[str, list[dict[str, Any]]], int, list[list[str]]]:
    """Search ``proteins`` (``(query id, sequence)``) and build their rows: ``(rows by query, hits, commands)``. The
    query FASTA is written outside ``workdir``, which keeps only DIAMOND's tables (whole: a hold-out is applied to the rows, never to the kept tables)."""
    with tempfile.TemporaryDirectory() as tmp:
        query = Path(tmp) / "query.faa"
        query.write_text("".join(f">{name}\n{sequence}\n" for name, sequence in proteins), encoding="utf-8")
        hits, commands = search.search(query, workdir, threads, limit)
    wanted = {name for name, _ in proteins}
    for key, found in hits.items():
        stray = sorted({str(hit["qseqid"]) for hit in found} - wanted)
        if stray:
            raise ValueError(f"DIAMOND named the query {stray[0]!r} in {key}, which this search did not ask about")
    databases = search.databases()
    references = {db.key: search.references(db.key, {str(hit["sseqid"]) for hit in hits.get(db.key) or []}) for db in databases}
    rows = hit_rows(hits, references, databases, version, ref_hit_thresholds(), EvidenceRules.from_defaults(), relations, holdout, tally)
    return rows, sum(len(found) for found in hits.values()), commands


def reading_parameters(relations: taxrel.RelationContext | None = None, holdout: holdout_mod.HoldoutRequest | None = None) -> dict[str, Any]:
    """What this annotator's rows depend on besides DIAMOND's own tables (the runner's reading key, T333, applied to this
    annotator by T468): the level-hint thresholds, the rules that say what counts as experimental evidence and as a shown
    activity, this module's rows version and the vocabulary that gives each row its evidence class. A change of any of them makes the
    runner read every cached chunk's kept tables again (:meth:`ReferenceHomology.reread`) instead of running DIAMOND again; none of
    them decides how DIAMOND runs, which is the cache key's (``describe``'s ``parameters``: its options, the databases, their
    builder). **Since T437** it also holds the taxon relation's inputs (``relations``: the genome's taxon, the pinned taxonomy, the synonym table
    and the relation rules), so a different genome taxon, a new taxonomy pin or an edited synonym table re-reads the chunks and runs no search. **Since T441 (a)** a hold-out
    (``holdout``: :class:`~funsuite_bgc_np.bgc_annotate.reference_holdout.HoldoutRequest`) is in it too, under ``holdout``, **only when one is asked for**: a production run's key is
    what it was, and a change of the mode re-reads the kept DIAMOND tables and searches nothing."""
    parameters = {
        "thresholds": ref_hit_thresholds(),
        "evidence_rules": EvidenceRules.from_defaults().record(),
        "rows_version": ROWS_VERSION,
        "vocabulary_version": vocabulary().version,
        "taxon_relation": relations.record() if relations is not None else None,
    }
    record = holdout.reading_record() if holdout is not None else None
    if record is not None:
        parameters["holdout"] = record
    return parameters


@register_annotator
class ReferenceHomology(Annotator):
    """``reference_homology`` (T270, spec §8 and §17): DIAMOND against the four characterized-reference databases."""

    name = ANNOTATOR
    tool = TOOL
    # DIAMOND (funsuite-mibig-blast) and the databases of funsuite setup --tools refhits; the ENZYME release that checks the references' ECs;
    # the pinned NCBI taxonomy index that gives each reference hit its taxon relation (T437); the curated FunBGCs table of funsuite setup --tools
    # curated_bgc (T598: each FunBGCs entry's genes and positions, the denominator of the BGC-level similarity to FunBGCs: a missing table is a
    # pre-flight failure naming the setup command, never a run without the rows)
    required_tools = (refdb.TOOL, ecn.TOOL, TAXONOMY_TOOL, CURATED_BGC_TOOL)
    ec_fields = {"ref_hit": ("qualifiers.ec",)}  # T489: the reference's EC numbers as its source records them, checked against ENZYME by the runner
    chunk_size = 500
    cpus_per_chunk = None
    #: T480: the BGC rows ``mibig_entry_similarity`` are a function of this annotator's own ``ref_hit`` rows and the scope: the
    #: runner makes them again on every run (never cached), so they can never be older than the rows they are made from. T598: so are the
    #: ``funbgcs_entry_similarity`` rows, from the same ``ref_hit`` rows, the scope and the curated FunBGCs table.
    derives_bgc_rows = True
    #: The search (a test replaces it) and whether it reads the benchmark databases (benchmark mode, spec §5 rule 5;
    #: T282 drives it, the step itself never sets it).
    search_class = refdb.ReferenceSearch
    benchmark = False

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._search: refdb.ReferenceSearch | None = None
        self._version = ""
        self._seconds = 0.0
        self._searched = 0
        self._hits = 0
        self._entry_summary: dict[str, Any] | None = None
        self._funbgcs_summary: dict[str, Any] | None = None
        self._relations: taxrel.RelationContext | None = None
        self._taxonomy: Taxonomy | None = None
        self._holdout: holdout_mod.HoldoutFilter | None = None
        self._depth = refdb.DEFAULT_SEARCH_DEPTH

    def describe(self, context: AnnotatorContext) -> AnnotatorDescription:
        # a hold-out the caller asked for (never one in production), and the depth of the search it reads (production's 25 unless the hold-out asks for more)
        request = (context.options or {}).get(holdout_mod.REFERENCE_HOLDOUT_OPTION) or holdout_mod.HoldoutRequest()
        depth = request.search_depth
        search = self.search_class(benchmark=self.benchmark, depth=depth)
        version = search.version(context.limit)
        databases = search.databases()
        manifest = search.manifest
        # T437: the genome's taxon and the pinned taxonomy, once per run (a missing index is the pre-flight's failure; nothing downloads here)
        taxonomy = Taxonomy.open_installed()
        relations = taxrel.RelationContext.build(taxonomy, context.sample_taxon)
        # a hold-out is refused when it cannot be run as asked (a taxid the taxonomy does not know, a genome with no taxon)
        try:
            holdout = holdout_mod.HoldoutFilter(request, relations, taxonomy) if request.active else None
        except holdout_mod.HoldoutError:
            taxonomy.close()
            raise
        with self._lock:
            if self._taxonomy is not None:
                self._taxonomy.close()
            self._taxonomy, self._relations, self._holdout = taxonomy, relations, holdout
            self._search, self._version, self._depth = search, version, depth
            self._seconds, self._searched, self._hits = 0.0, 0, 0
        genome = relations.sample
        context.log(
            f"{ANNOTATOR}: taxon relation of every hit to the genome: "
            + (
                f"{genome.name} (taxid {genome.taxid}, {genome.rank}; {genome.source})"
                if genome.resolved
                else f"not assessed ({genome.reason})"
            )
        )
        records = tuple(
            AnnotationDatabase(
                name=f"{db.key}{refdb.BENCHMARK_SUFFIX}" if self.benchmark else db.key,
                version=db.release,
                sha256=db.fasta_sha256,
                version_source="pinned",
            )
            for db in databases
        )
        if holdout is not None:
            context.log(f"{ANNOTATOR}: HOLD-OUT {request.mode}: {request.words(holdout.record()['excluded_taxa'])} are left out of the rows when the kept DIAMOND tables are read")
            if request.deeper:
                context.log(
                    f"{ANNOTATOR}: the search keeps {holdout_mod.depth_words(depth)} per query and database (--reference-search-depth); the rows are the "
                    f"{holdout_mod.max_targets()} best hits that stay once the hold-out is applied"
                )
        context.log(
            f"{ANNOTATOR}: DIAMOND {version} against "
            + ", ".join(f"{db.title} {db.release} ({db.entries} proteins)" for db in databases)
            + (" [benchmark databases]" if self.benchmark else "")
        )
        return AnnotatorDescription(
            tool_version=version,
            version_source="live",
            databases=records,
            parameters={
                "diamond_options": list(refdb.search_options(depth)),
                "databases": {
                    db.key: {"release": db.release, "fasta_sha256": db.fasta_sha256, "refs_sha256": db.refs_sha256, "entries": db.entries}
                    for db in databases
                },
                "benchmark": self.benchmark,
                "builder_version": manifest.get("builder_version"),
                "taxon_scope": {db.key: manifest["databases"][db.key].get("taxon_scope") for db in databases},
                **mibig_release_record(),
            },
            # What decides only how DIAMOND's kept tables are read into rows (T468): a change re-reads the cached chunks.
            reading_parameters=reading_parameters(relations, request if holdout is not None else None),
            command=tuple(
                refdb.blastp_command(
                    "diamond",
                    Path("<refhits>/<db>.dmnd"),
                    Path("<query>.faa"),
                    Path("<chunk>/diamond_<db>.tsv"),
                    Path("<tmpdir>"),
                    context.cpus,
                    refdb.search_options(depth),
                )
            ),
        )

    def annotate(self, proteins: Sequence[ProteinInput], workdir: Path, context: AnnotatorContext) -> RowsBySubject:
        with self._lock:
            search, version, relations, holdout = self._search, self._version, self._relations, self._holdout
        assert search is not None, "annotate() before describe()"
        if not proteins:
            return {}
        started = time.monotonic()
        rows, hits, _commands = search_rows(
            search, [(p.seq_key, p.translation) for p in proteins], workdir, context.cpus, context.limit, version, relations, holdout
        )
        elapsed = time.monotonic() - started
        with self._lock:
            self._seconds += elapsed
            self._searched += len(proteins)
            self._hits += hits
        return {protein.seq_key: rows.get(protein.seq_key, []) for protein in proteins}

    def reread(self, proteins: Sequence[ProteinInput], raw_dir: Path, context: AnnotatorContext) -> RowsBySubject:
        """The rows of ``proteins`` made again from a cached chunk's own DIAMOND tables (``raw_dir``: ``diamond_<db>.tsv`` of
        every database, read and left as they are), by the same reading as :meth:`annotate` (T468): the runner calls it when only
        :func:`reading_parameters` changed, so DIAMOND does not run. A table that is not there is an error, and the chunk stays as it was."""
        with self._lock:
            search, version, relations, holdout = self._search, self._version, self._relations, self._holdout
        assert search is not None, "reread() before describe()"
        wanted = {p.seq_key for p in proteins}
        databases = search.databases()
        hits: dict[str, list[dict[str, Any]]] = {}
        for database in databases:
            table = raw_dir / f"diamond_{database.key}.tsv"
            if not table.is_file():
                raise FileNotFoundError(f"{table.name} is not in {raw_dir}")
            hits[database.key] = [hit for hit in refdb.parse_hits(table.read_text(encoding="utf-8")) if str(hit["qseqid"]) in wanted]
        references = {db.key: search.references(db.key, {str(hit["sseqid"]) for hit in hits[db.key]}) for db in databases}
        rows = hit_rows(hits, references, databases, version, ref_hit_thresholds(), EvidenceRules.from_defaults(), relations, holdout)
        return {protein.seq_key: rows.get(protein.seq_key, []) for protein in proteins}

    def holdout_tally(self, context: AnnotatorContext) -> holdout_mod.HoldoutTally:
        """What the hold-out removes from the scope's proteins, counted from the kept DIAMOND tables of the chunks (``context.chunk_dirs``) with the same filter that read the rows, so a
        chunk served from the cache is counted as one read now. A chunk whose tables are gone is counted in ``chunks_without_tables``."""
        with self._lock:
            search, holdout = self._search, self._holdout
        assert search is not None and holdout is not None, "holdout_tally() without a hold-out"
        databases = search.databases()
        wanted = set(context.proteins)
        tables: dict[str, list[dict[str, Any]]] = {db.key: [] for db in databases}
        tally = holdout_mod.HoldoutTally()
        for chunk in context.chunk_dirs:
            files = [chunk / f"diamond_{db.key}.tsv" for db in databases]
            if not all(file.is_file() for file in files):
                tally.chunks_without_tables += 1
                continue
            for db, file in zip(databases, files, strict=True):
                tables[db.key].extend(hit for hit in refdb.parse_hits(file.read_text(encoding="utf-8")) if str(hit["qseqid"]) in wanted)
        references = {db.key: search.references(db.key, {str(hit["sseqid"]) for hit in tables[db.key]}) for db in databases}
        holdout.apply(tables, references, tally=tally)
        return tally

    def derive_bgc_rows(
        self, rows: Mapping[str, Sequence[Mapping[str, Any]]], bgcs: Sequence[BgcInput], context: AnnotatorContext
    ) -> RowsBySubject:
        """T480, T598: each BGC's similarity to the fungal entries of MIBiG 5.0rc1 (the ``ref_hit`` rows of the ``mibig`` database;
        :mod:`~funsuite_bgc_np.bgc_annotate.mibig_entry_similarity`) and to the entries of FunBGCs (the ``ref_hit`` rows of the ``funbgcs`` database and the curated FunBGCs
        table of ``funsuite setup --tools curated_bgc``; :mod:`~funsuite_bgc_np.bgc_annotate.funbgcs_entry_similarity`), no search. Benchmark mode (the gold set's leakage
        proteins are out of the databases) writes none: a BGC-level similarity over references with proteins removed is no similarity. The two kinds of row are made again on
        every run, so a new number of ``TOOL_DEFAULTS`` or a new curated table costs no search and no re-read."""
        if self.benchmark:
            reason = (
                "benchmark mode searches the databases without the gold set's leakage proteins and their neighbours: no BGC-level similarity is made from it"
            )
            self._entry_summary = {"derived": False, "reason": reason}
            self._funbgcs_summary = {"derived": False, "reason": reason}
            return {}
        derived, summary = entry_similarity.derive_rows(
            bgcs,
            context.proteins,
            rows,
            entry_similarity.reference_gene_counts(),
            entry_similarity.EntryRule.from_defaults(),
            entry_similarity.load_entry_genes(),
        )
        self._entry_summary = {"derived": True, **summary}
        curated = funbgcs_similarity.load_curated_funbgcs()
        funbgcs_rows, funbgcs_summary = funbgcs_similarity.derive_rows(
            bgcs,
            context.proteins,
            rows,
            curated,
            funbgcs_similarity.FunbgcsRule.from_defaults(),
            provenance=funbgcs_similarity.tables_provenance(),
        )
        self._funbgcs_summary = {"derived": True, **funbgcs_summary}
        return {bgc.bgc_id: [*derived.get(bgc.bgc_id, []), *funbgcs_rows.get(bgc.bgc_id, [])] for bgc in bgcs}

    def finish(
        self, description: AnnotatorDescription, rows: Mapping[str, Sequence[Mapping[str, Any]]], context: AnnotatorContext
    ) -> AnnotatorDescription:
        with self._lock:
            seconds, searched, hits, search = self._seconds, self._searched, self._hits, self._search
        assert search is not None, "finish() before describe()"
        databases = search.databases()
        summary = summarize(rows, context.proteins, databases, self.benchmark)
        relations = self._relations
        if relations is not None:
            summary["taxon_relation"] = {**relations.record(), **summary["taxon_relation"]}
        # T490: the taxonomic scope each database was built for (the manifest's record), as the run read it.
        summary["taxon_scope"] = {db.key: search.manifest["databases"][db.key].get("taxon_scope") for db in databases}
        summary.update(mibig_release_record())
        summary["evidence_rules"] = EvidenceRules.from_defaults().record()
        if self._holdout is not None:
            # T441 (a): what was asked, how it was read, what it removed from the scope's hits (counted from the kept tables) and what it did not touch
            tally = self.holdout_tally(context)
            summary["holdout"] = self._holdout.record(tally)
            context.log(
                f"{ANNOTATOR}: hold-out {self._holdout.request.mode}: {tally.hits_removed} of {tally.hits_read} hit(s) left out "
                f"({', '.join(f'{count} {reason}' for reason, count in tally.removed.items())}); {tally.kept_taxon_not_assessed} kept for want of a taxon; "
                + (
                    f"exact: no table was full once the hold-out was applied (the search keeps {holdout_mod.depth_words(self._depth)} per query and database)"
                    if not tally.queries_possibly_depleted
                    else f"{len(tally.queries_possibly_depleted)} protein(s) may have lost a reference that would now rank "
                    f"(the kept tables hold {holdout_mod.depth_words(self._depth)} per query and database; --reference-search-depth searches deeper)"
                )
            )
        if self._entry_summary is not None:
            summary["mibig_entry_similarity"] = self._entry_summary
        if self._funbgcs_summary is not None:
            summary["funbgcs_entry_similarity"] = self._funbgcs_summary
        summary["diamond"] = {
            "version": self._version,
            "options": list(refdb.search_options(self._depth)),
            "proteins_searched_now": searched,
            "proteins_from_cache": len(context.proteins) - searched,
            "hits_now": hits,
            "wall_time_s": round(seconds, 3),
        }
        context.log(
            f"{ANNOTATOR}: {summary['rows']['gene_rows']} ref_hit row(s) on {summary['genes_with_hit']} gene(s); "
            f"{summary['genes_with_experimental_hit']} with an experimental reference, {summary['genes_with_e1_candidate']} "
            f"with an E1 candidate ({summary['genes_with_e1_function_withheld']} of them with no shown activity: the level is E1 and no "
            f"reaction class, EC number or name transfers)"
        )
        tr = summary["taxon_relation"]
        context.log(
            f"{ANNOTATOR}: E1 candidates {tr['e1_candidate_genes']}; with a donor of another species {tr['e1_candidate_genes_with_independent_donor']}, "
            f"only same-strain or same-species donors {tr['e1_candidate_genes_only_non_independent_donors']}, relation not assessed "
            f"{tr['e1_candidate_genes_relation_not_assessed']} (both are shown)"
        )
        entry = self._entry_summary
        if entry and entry.get("derived"):
            floor = entry["floor"]
            context.log(
                f"{ANNOTATOR}: {entry['rows']} mibig_entry_similarity row(s) for {entry['bgcs_with_a_row']} BGC(s); {floor['rows_left_out']} more "
                f"left out because fewer than {floor['mibig_entry_min_matched_genes']} genes of the BGC are matched one to one to the entry's genes"
            )
        funbgcs = self._funbgcs_summary
        if funbgcs and funbgcs.get("derived"):
            floor = funbgcs["floor"]
            comparison = funbgcs["funbgcex_comparison"]
            context.log(
                f"{ANNOTATOR}: {funbgcs['rows']} funbgcs_entry_similarity row(s) for {funbgcs['bgcs_with_a_row']} BGC(s); {floor['rows_left_out']} more "
                f"left out below {floor['funbgcs_entry_min_matched_genes']} matched genes; of {comparison['bgcs_with_a_funbgcex_call']} BGC(s) with a FunBGCeX call the best row "
                f"is FunBGCeX's entry for {comparison['bgcs_where_the_best_row_is_the_funbgcex_entry']} and another entry for {comparison['bgcs_where_the_best_row_is_another_entry']}"
            )
        return replace(description, summary=summary)


def summarize(
    rows: Mapping[str, Sequence[Mapping[str, Any]]],
    proteins: Mapping[str, ProteinInput],
    databases: Sequence[refdb.InstalledDatabase],
    benchmark: bool,
) -> dict[str, Any]:
    """``metadata.annotator_summaries.reference_homology``: per database the rows and the genes with a hit, the genes
    with a hit to a reference with experimental evidence (the level) and to one that shows an activity (the function), the
    genes with an E1 candidate and those among them none of whose E1 candidates shows an activity (T468: the level is E1 and no
    reaction class, EC number or name transfers), the level hints and the rows."""
    per_db: dict[str, dict[str, Any]] = {
        db.key: {"title": db.title, "release": db.release, "entries": db.entries, "gene_rows": 0, "genes": set(), "experimental_genes": set()}
        for db in databases
    }
    genes: set[str] = set()
    experimental: set[str] = set()
    activity: set[str] = set()
    e1: set[str] = set()
    e1_activity: set[str] = set()
    fungal: set[str] = set()
    levels: dict[str, int] = {}
    gene_rows = 0
    by_relation: dict[str, int] = {}
    non_independent: set[str] = set()
    e1_independent: set[str] = set()
    e1_unassessed: set[str] = set()
    for key, protein_rows in rows.items():
        tags = proteins[key].locus_tags if key in proteins else ()
        for row in protein_rows:
            qualifiers = row.get("qualifiers") or {}
            entry = per_db[row["db_name"]]
            entry["gene_rows"] += len(tags)
            entry["genes"].update(tags)
            gene_rows += len(tags)
            genes.update(tags)
            levels[row["level_hint"]] = levels.get(row["level_hint"], 0) + len(tags)
            relation = qualifiers.get("taxon_relation") or "not_recorded"
            by_relation[relation] = by_relation.get(relation, 0) + len(tags)
            if qualifiers.get("non_independent") is True:
                non_independent.update(tags)
            if row["level_hint"] == "E1":
                if relation in (taxrel.NOT_ASSESSED, "not_recorded"):
                    e1_unassessed.update(tags)
                elif qualifiers.get("non_independent") is not True:
                    e1_independent.update(tags)
            if qualifiers.get("experimental"):
                experimental.update(tags)
                entry["experimental_genes"].update(tags)
            if qualifiers.get("experimental_activity"):
                activity.update(tags)
            if qualifiers.get("taxon_is_fungal") is True:
                fungal.update(tags)
            if row["level_hint"] == "E1":
                e1.update(tags)
                if qualifiers.get("experimental_activity") or qualifiers.get("ec_transferable"):
                    e1_activity.update(tags)
    return {
        "benchmark": benchmark,
        "databases": {
            key: {
                "title": entry["title"],
                "release": entry["release"],
                "entries": entry["entries"],
                "gene_rows": entry["gene_rows"],
                "genes_with_hit": len(entry["genes"]),
                "genes_with_experimental_hit": len(entry["experimental_genes"]),
            }
            for key, entry in per_db.items()
        },
        "genes": len({tag for protein in proteins.values() for tag in protein.locus_tags}),
        "genes_with_hit": len(genes),
        "genes_with_fungal_hit": len(fungal),
        "genes_with_experimental_hit": len(experimental),
        "genes_with_experimental_activity_hit": len(activity),
        "genes_with_e1_candidate": len(e1),
        "e1_candidate_genes": sorted(e1),
        "genes_with_e1_function_withheld": len(e1 - e1_activity),
        "e1_function_withheld_genes": sorted(e1 - e1_activity),
        "level_hints": dict(sorted(levels.items())),
        "thresholds": ref_hit_thresholds(),
        "rows": {"gene_rows": gene_rows, "genes": len(genes)},
        # T437 (decision 56: count them, show both): the E1 candidates with and without the same-strain and same-species donors.
        "taxon_relation": {
            "gene_rows_by_relation": {code: by_relation[code] for code in (*taxrel.RELATIONS, taxrel.NOT_ASSESSED, "not_recorded") if code in by_relation},
            "genes_with_non_independent_hit": len(non_independent),
            "e1_candidate_genes": len(e1),
            "e1_candidate_genes_with_independent_donor": len(e1_independent),
            "e1_candidate_genes_only_non_independent_donors": len(e1 - e1_independent - e1_unassessed),
            "e1_candidate_genes_relation_not_assessed": len(e1_unassessed - e1_independent),
        },
    }


# --------------------------------------------------------------------------------------------------------------------
# The standalone command (`funsuite refhits`)

#: The table `funsuite refhits` writes: one line per hit, the query first.
STANDALONE_TABLE = "refhits.tsv"
STANDALONE_RECORD = "refhits.json"
#: The columns of the standalone table that are the taxon relation of a hit (the ``ref_hit`` qualifiers of :meth:`~funsuite_bgc_np.taxon_relation.RelationContext.qualifiers`, T437), appended after
#: the others: the relation (``R0`` to ``R5`` or ``not_assessed``), its name and basis, ``non_independent``, and the reference's taxid, how it was resolved and its name.
RELATION_COLUMNS: tuple[str, ...] = (
    "taxon_relation",
    "taxon_relation_name",
    "taxon_relation_basis",
    "non_independent",
    "ref_taxid",
    "ref_taxid_source",
    "ref_taxon_name",
)
STANDALONE_COLUMNS: tuple[str, ...] = (
    "query",
    "locus_tags",
    "bgc_ids",
    "database",
    "release",
    "reference_id",
    "rank",
    "identity",
    "q_coverage",
    "t_coverage",
    "evalue",
    "bitscore",
    "q_start",
    "q_end",
    "level_hint",
    "e1_candidate",
    "experimental",
    "experimental_activity",
    "experimental_claims",
    "function_withheld",
    "taxon_is_fungal",
    "name",
    "function",
    "ec",
    "ec_transferable",
    "ec_experimental",
    "organism",
    "mibig_accession",
    "mibig_category",
    "mite_accession",
    "mite_reaction",
    # T535 item 5: the taxon relation of the reference's organism to the genome (a sample's taxon, or --tax-id of a FASTA); empty cells where no genome taxon is known (not recorded)
    *RELATION_COLUMNS,
)


def read_query_fasta(path: Path) -> tuple[list[tuple[str, str]], list[str]]:
    """The proteins of a FASTA as ``(id, normalized sequence)`` (the id is the header's first word), and why any was
    skipped (spec §1.5: a protein with no usable sequence is searched by nothing). A repeated id is a ``ValueError``."""
    proteins: list[tuple[str, str]] = []
    skipped: list[str] = []
    seen: set[str] = set()
    with Path(path).open(encoding="utf-8") as handle:
        for header, sequence in refdb._read_fasta(handle):
            words = header.split()
            if not words:
                raise ValueError(f"{path}: a FASTA record has no identifier")
            name = words[0]
            if name in seen:
                raise ValueError(f"{path}: the identifier {name} is used twice")
            seen.add(name)
            try:
                sequence_key(sequence)
            except NoUsableTranslation as exc:
                skipped.append(f"{name}: {exc}")
                continue
            proteins.append((name, normalize_translation(sequence)))
    if not proteins:
        raise ValueError(f"{path} holds no protein to search")
    return proteins, skipped


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, dict)):
        if not value:
            return ""
        if isinstance(value, list) and all(isinstance(item, str) for item in value):
            return ";".join(value)
        return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return str(value).replace("\t", " ").replace("\n", " ")


def _taxon_relation_record(relations: taxrel.RelationContext | None, rows: Mapping[str, Sequence[Mapping[str, Any]]]) -> dict[str, Any]:
    """``taxon_relation`` of ``refhits.json`` (T535 item 5): the genome's taxon, the taxonomy, the synonym table and the rules (:meth:`~funsuite_bgc_np.taxon_relation.RelationContext.record`) and
    the hits written by relation and by independence; or, with no genome taxon (a FASTA without ``--tax-id``), ``assessed`` false and why: the relation columns are then empty, not ``R5``."""
    if relations is None:
        return {
            "assessed": False,
            "reason": "the proteins come from a FASTA and no genome taxon was given (--tax-id): the relation columns of refhits.tsv are empty (not recorded)",
            "method": taxrel.RELATION_METHOD,
        }
    by_relation: dict[str, int] = {}
    non_independent = 0
    for hits in rows.values():
        for row in hits:
            qualifiers = row["qualifiers"]
            code = str(qualifiers.get("taxon_relation") or "not_recorded")
            by_relation[code] = by_relation.get(code, 0) + 1
            non_independent += 1 if qualifiers.get("non_independent") is True else 0
    return {
        "assessed": relations.sample.resolved,
        **relations.record(),
        "hits_by_relation": dict(sorted(by_relation.items())),
        "hits_non_independent": non_independent,
        "method": taxrel.RELATION_METHOD,
    }


def run_refhits(
    proteins: Sequence[tuple[str, str]],
    out_dir: Path,
    threads: int,
    limit: Any,
    benchmark: bool = False,
    identities: Mapping[str, tuple[Sequence[str], Sequence[str]]] | None = None,
    search: refdb.ReferenceSearch | None = None,
    holdout: holdout_mod.HoldoutFilter | None = None,
    relations: taxrel.RelationContext | None = None,
) -> dict[str, Any]:
    """``funsuite refhits``: search ``proteins`` against the four databases (``benchmark``: their benchmark copies) and
    write :data:`STANDALONE_TABLE`, :data:`STANDALONE_RECORD` and DIAMOND's tables (``raw/``, whole) in ``out_dir``. The
    rows and level hints are the annotator's. ``identities`` maps a query (a sequence key) to its locus tags and BGC
    ids, for a sample's BGC proteins. ``holdout`` (T441 part (a), ``--holdout`` / ``--exclude-reference-taxon``) leaves out of the table the hits a hold-out mode removes, as the annotator
    does, and the record says what it removed; ``None`` is production. ``relations`` (T535 item 5) gives every hit the taxon relation of its reference to the genome the proteins come from
    (a sample's taxon, or ``--tax-id`` of a FASTA: :class:`~funsuite_bgc_np.taxon_relation.RelationContext`), written in the table's relation columns and in the record's
    ``taxon_relation``; ``None`` (a FASTA with no genome taxon) writes none, and the record says so. A hold-out's own relations are the same object. Returns the record."""
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = out_dir / "raw"
    if raw.exists():
        shutil.rmtree(raw)
    raw.mkdir()
    search = search or refdb.ReferenceSearch(benchmark=benchmark, depth=holdout.request.search_depth if holdout is not None else refdb.DEFAULT_SEARCH_DEPTH)
    version = search.version(limit)
    started = time.monotonic()
    tally = holdout_mod.HoldoutTally() if holdout is not None else None
    if relations is None and holdout is not None:
        relations = holdout.relations
    rows, hits, commands = search_rows(search, list(proteins), raw, threads, limit, version, relations, holdout, tally)
    seconds = round(time.monotonic() - started, 3)
    if tally is not None:
        hits -= tally.hits_removed + tally.hits_beyond_rows_limit  # `hits` is the hits that stay (the table's lines); DIAMOND's own count is `holdout.tally.hits_read`
    lines = ["\t".join(STANDALONE_COLUMNS)]
    levels: dict[str, int] = {}
    for query, _sequence in proteins:
        tags, bgcs = (identities or {}).get(query, ((), ()))
        for row in rows.get(query, []):
            qualifiers = row["qualifiers"]
            levels[row["level_hint"]] = levels.get(row["level_hint"], 0) + 1
            values = {
                "query": query,
                "locus_tags": list(tags),
                "bgc_ids": list(bgcs),
                "database": row["db_name"],
                "release": row["db_version"],
                "reference_id": qualifiers["reference_id"],
                "rank": qualifiers["rank"],
                "identity": row["identity"],
                "q_coverage": row["q_coverage"],
                "t_coverage": row["t_coverage"],
                "evalue": row["evalue"],
                "bitscore": row["score"],
                "q_start": row["q_start"],
                "q_end": row["q_end"],
                "level_hint": row["level_hint"],
                "e1_candidate": qualifiers["e1_candidate"],
                "function_withheld": qualifiers.get("function_withheld"),
                "experimental_activity": qualifiers.get("experimental_activity"),
                "ec_transferable": qualifiers.get("ec_transferable"),
                **{key: qualifiers.get(key) for key in STANDALONE_COLUMNS if key in refdb.METADATA_KEYS},
                **{key: qualifiers.get(key) for key in RELATION_COLUMNS},
            }
            lines.append("\t".join(_cell(values[column]) for column in STANDALONE_COLUMNS))
    (out_dir / STANDALONE_TABLE).write_text("\n".join(lines) + "\n", encoding="utf-8")
    databases = search.databases()
    record = {
        "tool": TOOL,
        "tool_version": version,
        "method": upstream_method("diamond", version),
        "benchmark": benchmark,
        "options": list(search.options),
        "commands": commands,
        "databases": [
            {"name": db.key, "title": db.title, "release": db.release, "entries": db.entries, "fasta_sha256": db.fasta_sha256}
            for db in databases
        ],
        "thresholds": ref_hit_thresholds(),
        "queries": len(proteins),
        "queries_with_hit": sum(1 for query, _ in proteins if rows.get(query)),
        "hits": hits,
        "level_hints": dict(sorted(levels.items())),
        "wall_time_s": seconds,
        "table": STANDALONE_TABLE,
        "taxon_relation": _taxon_relation_record(relations, rows),
        **({"holdout": holdout.record(tally)} if holdout is not None else {}),
    }
    (out_dir / STANDALONE_RECORD).write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return record
