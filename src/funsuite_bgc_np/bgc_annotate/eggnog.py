"""BGC Annotate (Step 2): orthology, KEGG, COG, GO and EC with the latest eggNOG-mapper and eggNOG database (T271,
decision 33; spec ``docs/bgc_annotate.md`` §3, §4.1, §5, §8, §9 and §18, "The eggNOG-mapper annotator").

The annotator ``eggnog_mapper`` runs eggNOG-mapper 3.0.0-beta6 with the eggNOG 7 data (:mod:`funsuite_bgc_np.eggnog`:
the helper env ``funsuite-eggnog``, the data ``funsuite setup --tools eggnog`` installs) on every protein of the
consolidated BGCs (spec §1; decision 41: the BGC proteins of every BGC Mining tool), DIAMOND mode, with the options of
``TOOL_DEFAULTS["eggnog_mapper"]``: **the search is of the Fungi-only DIAMOND database** that setup derives from the installed
eggNOG 7 database (:mod:`funsuite_bgc_np.eggnog_fungi`, T594, the user's decision of 2026-10-30) at DIAMOND's ``default``
sensitivity, and the opt-in ``sensitive`` (``AnnotatorContext.options["sensitive"]``: ``funsuite bgc-annotate --eggnog-sensitive``) is T593's
``sensitive`` search with ``--iterate``, still on that database. No path searches the whole database. What that costs (function
transferred from a non-fungal ortholog is not found; an E-value is that of the smaller database) is stated by every row's
qualifiers (``search_database``, ``dmnd_sensmode``), the run record, the annotator's summary and the log
(:data:`eggnog_fungi.SCOPE_NOTE`). Its rows, one per value of a protein's ``.emapper.annotations`` row, all
``upstream:eggnog-mapper@<version>``, evidence class ``orthology_transfer`` and level hint ``E3`` (spec §5: a family
from orthology):

* ``orthology_og``: one row per orthologous group of ``eggNOG_OGs`` (``feature_id`` the group as eggNOG-mapper writes
  it, ``<cluster>@<taxid>|<clade>`` with an optional ``!`` or ``*``, or ``<cluster>|<subfamily>@<taxid>``), labelled
  with its taxonomic level's name from eggNOG's own taxonomy (``eggnog.taxa.db``); the group(s) whose level lies deepest
  in that taxonomy are the narrowest and are flagged ``primary`` (eggNOG-mapper's own order is not used: a protein with
  domains of two families lists each family's groups in turn);
* ``kegg_ko``: one row per KEGG ortholog of ``KEGG_ko`` (``feature_id`` ``K00001``);
* ``cog_category``: one row per COG functional category: where eggNOG-mapper writes a COG accession (eggNOG 7 gives a
  group either a COG accession or ``S``), each category NCBI's COG 2024 definition gives that COG, labelled with NCBI's
  COG 2024 description. eggNOG 7's ``S`` is **not** NCBI's category S ("Function unknown"): it says only that eggNOG mapped
  the group to no COG (functional groups included), so its row is labelled "no COG assigned (eggNOG 7 'S')", carries
  ``cog_assigned: false`` and informs no level (T478, ``never_informs_level`` of the policies);
* ``go_term``: one row per GO term of ``GOs``, labelled with its name and namespace from the release's own
  ``go-basic.obo`` (the one bundled with the eggNOG data: the tool's label). The runner then checks each term against the
  one pinned Gene Ontology release (``funsuite setup --tools go``, spec §28, T483) and tags a protein's bulk transfer: it adds
  ``go_primary_id``, ``go_status``, ``go_release`` and the over-propagation tags to the row's qualifiers each time it assembles
  the rows, from the cache too (``Annotator.go_terms``, ``go_bulk_transfer``), so this module's rows and reading key are
  unchanged by it;
* ``ec_number``: one row per EC number of ``EC`` (``feature_id`` ``EC:<number>``, eggNOG-mapper's ``ec:`` prefix dropped;
  supporting evidence only, spec §5 rule 3);
* ``pathway``: one row per KEGG pathway of ``KEGG_Pathway`` (``feature_id`` ``map<number>``; eggNOG-mapper writes the
  bare map number, kept as ``value``);
* ``orthology_cazy`` (T395, decision 45): one row per CAZy family of ``CAZy`` (``feature_id`` the family as eggNOG-mapper
  writes it, ``GH3``; ``feature_label`` its description, ``Glycoside Hydrolase Family 3.``). eggNOG-mapper's ``CAZy``
  value is a transfer from the orthologs of the seed ortholog (eggNOG's own ``prots.kegg_cazy`` column, which only 5,649
  proteins of its ``prots`` table carry), so the row is orthology evidence (``orthology_transfer``, E3, spec §5), not a model
  match: it is a vote of reconciliation's CAZy consensus (spec §6.2 P8: a family named by at least two of dbCAN, CUPP
  and eggNOG-mapper gives its class) and **gives no class alone**, which the class map says by naming no
  ``orthology_cazy`` identifier.

The seed ortholog's DIAMOND alignment (``.emapper.seed_orthologs``: positions, E-value, bit score, identity, query and
subject coverage) is the evidence of every row of the protein. The ``PFAMs`` column is not turned into rows
(InterProScan, T268, owns Pfam domains), nor are ``KEGG_Module``, ``KEGG_Reaction``, ``KEGG_rclass``, ``BRITE``,
``KEGG_TC`` and ``BiGG_Reaction`` (no feature type of the vocabulary holds them): they stay in eggNOG-mapper's own table
under ``raw/eggnog_mapper/<chunk>/``. A protein with no seed ortholog, or whose seed gave
no annotation (``.emapper.dropped`` says why), has no row. The chunks run through the runner's per-key cache (5,000
proteins a chunk, each with every CPU: one DIAMOND search of the 23 GB eggNOG database per chunk; T593: a search costs
about 7,000 CPU-s whatever the number of proteins up to a few thousand, so a chunk is as large as DIAMOND's
query-indexed search takes, which also keeps a protein's hits independent of the chunk it is searched in).
"""

from __future__ import annotations

import json
import re
import shutil
import threading
import time
from collections.abc import Collection, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from ..annotation_contract import vocabulary
from ..consolidation.models import AnnotationDatabase, upstream_method
from ..defaults import TOOL_DEFAULTS
from .. import ec_nomenclature as ecn
from .. import eggnog as eg
from .. import eggnog_fungi as fungi
from .. import go_ontology as gon
from .annotator import (
    Annotator,
    AnnotatorContext,
    AnnotatorDescription,
    ProteinInput,
    RowsBySubject,
    register_annotator,
)
from . import ko_evidence as ko_ev
from .cazy_families import family_of, sm_overlap_qualifiers

#: The annotator's id (spec §8).
ANNOTATOR = "eggnog_mapper"
#: The feature types it writes, in the order of the rows of one protein.
FEATURE_TYPES: tuple[str, ...] = ("orthology_og", "kegg_ko", "cog_category", "go_term", "ec_number", "pathway", "orthology_cazy")
#: The version of the row rules below: in the reading key (:func:`reading_parameters`, T478), not the cache key, so a
#: change makes the runner read every cached chunk's kept files again and run eggNOG-mapper on nothing (2: the ``CAZy``
#: column became rows, T395; 3: eggNOG 7's ``S`` is "no COG assigned", T478; before 3 it was in the cache key, whence a
#: cache written with rows version 2 is re-read, never searched again; 4: AA4 is an ``sm_overlap`` family, T488; 5: every row carries the
#: database and sensitivity of the search that made it, ``search_database`` ... ``dmnd_iterate``, T594: the cache key changed with the
#: same card, so no chunk of version 4 is served).
ROWS_VERSION = "5"
LEVEL_HINT = "E3"
DB_NAME = "eggNOG"
#: Which group is the narrowest: the one whose taxonomic level lies deepest in eggNOG's NCBI taxonomy. eggNOG-mapper's
#: own order of ``eggNOG_OGs`` is not used: a protein with domains of two families lists each family's groups in turn,
#: not from the broadest level to the deepest (measured, spec §18.5).
NARROWEST_RULE = "deepest taxonomic level in eggnog.taxa.db (lineage length); every group at that level is primary"
#: Where a ``cog_category`` letter comes from: the letter eggNOG-mapper writes, or NCBI's categories of the COG it names.
COG_FROM_EGGNOG = "eggnog_category"
COG_FROM_NCBI = "ncbi_cog_definition"
#: eggNOG 7 writes ``S`` for every orthologous group it maps to no COG (functional groups included: 3,056,542 of the
#: 3,182,553 groups of ``eggnog.db``; spec §18 item 5, *R. edulis* methods report §14). It is not NCBI's category S.
NO_COG_VALUE = "S"
NO_COG_LABEL = "no COG assigned (eggNOG 7 'S')"
#: What an ``orthology_cazy`` row is for (its qualifier ``vote_only``): reconciliation reads it as one vote of the CAZy
#: consensus and never as a class of its own (spec §6.2 P8).
CAZY_VOTE_ONLY = "a vote of the CAZy consensus (at least two of dbCAN, CUPP and eggNOG-mapper name the family); it gives no class alone (spec §6.2 P8)"
#: What the alignment numbers of every row are: the seed ortholog's DIAMOND alignment (``.emapper.seed_orthologs``).
SEED_EVIDENCE = "seed_ortholog_alignment"
#: How the seed-identity distributions of the summary are made (T487, comparison rows A21 and A16): a value FunSuite computes from
#: the upstream alignment identities, so it carries a ``funsuite-heuristic`` method of its own.
SEED_IDENTITY_METHOD = "funsuite-heuristic:seed-identity-distribution"
SEED_IDENTITY_BASIS = (
    "the seed ortholog's DIAMOND identity (pident / 100 of .emapper.seed_orthologs), the identity every eggNOG-mapper row of a "
    "protein carries; one value per gene (a gene's rows share its protein's seed) or per gene row where the statistic counts rows"
)
#: The ``.emapper.annotations`` columns not turned into rows, and why.
COLUMNS_NOT_ROWS: dict[str, str] = {
    "PFAMs": "InterProScan owns Pfam domains (T268)",
    "KEGG_Module": "no feature type of the vocabulary",
    "KEGG_Reaction": "no feature type of the vocabulary",
    "KEGG_rclass": "no feature type of the vocabulary",
    "BRITE": "no feature type of the vocabulary",
    "KEGG_TC": "no feature type of the vocabulary (TCDB, T274, owns transporter classes)",
    "BiGG_Reaction": "no feature type of the vocabulary",
}


def _evidence_class(feature_type: str) -> str:
    return next(e.evidence_class for e in vocabulary().feature_types[feature_type].emitters if e.annotator == ANNOTATOR)


_OG_NAME = re.compile(r"^(?P<cluster>.*)@(?P<taxid>\d+)(?:\|(?P<clade>.*?))?(?P<mark>[!*]?)$")


def og_parts(og: str) -> dict[str, str | None]:
    """The parts of an eggNOG 7 group name as eggNOG-mapper writes it: ``<cluster>@<taxid>|<clade>`` with an optional
    trailing ``!`` or ``*`` (part of the group's name in ``eggnog.db``; its meaning is not documented upstream, so it
    is kept as ``mark`` and never read), or ``<cluster>|<subfamily>@<taxid>``. ``None`` where a part is absent."""
    found = _OG_NAME.match(og)
    if not found:
        return {"cluster": None, "taxid": None, "clade": None, "mark": None}
    return {key: (value or None) for key, value in found.groupdict().items()}


def cog_rows_values(value: str, categories: Mapping[str, str], cogs: Mapping[str, Mapping[str, Any]]) -> list[tuple[str, str | None, dict[str, Any]]]:
    """``(letter, label, qualifiers)`` of a ``COG_category`` value: for a COG accession, each category NCBI's COG 2024
    definition gives that COG (in its order of importance); for eggNOG 7's ``S``, one row labelled
    :data:`NO_COG_LABEL` with ``cog_assigned: false`` (T478: it says that no COG was assigned, not that the function is
    unknown); for any other letters, each letter eggNOG-mapper writes, as written."""
    value = value.strip()
    if value in ("", "-"):
        return []
    if re.fullmatch(r"COG\d{4}", value):
        definition = cogs.get(value)
        if not definition:
            return []
        return [
            (
                letter,
                categories.get(letter),
                {"value": value, "from": COG_FROM_NCBI, "cog_name": definition.get("name"), "cog_gene": definition.get("gene"), "rank": rank},
            )
            for rank, letter in enumerate(dict.fromkeys(definition["categories"]), start=1)
        ]
    if value == NO_COG_VALUE:
        return [(NO_COG_VALUE, NO_COG_LABEL, {"value": value, "from": COG_FROM_EGGNOG, "cog_assigned": False})]
    return [(letter, categories.get(letter), {"value": value, "from": COG_FROM_EGGNOG}) for letter in dict.fromkeys(value) if letter.isalpha()]


def _pathway_groups(values: Sequence[str]) -> dict[str, list[str]]:
    """KEGG pathway identifiers grouped by pathway: ``ko00230`` and ``map00230`` are one pathway, ``map00230``."""
    groups: dict[str, list[str]] = {}
    for value in values:
        number = value[len(value.rstrip("0123456789")) :]
        key = f"map{number}" if number else value
        groups.setdefault(key, [])
        if value not in groups[key]:
            groups[key].append(value)
    return groups


_CAZY_VALUE = re.compile(r"^(?P<family>[A-Za-z]+[0-9]+(?:_[0-9A-Za-z]+)?)\|(?P<label>.+)$")


def cazy_values(annotation: eg.Annotation) -> list[tuple[str, str, str]]:
    """``(family, label, value)`` of each CAZy family of a protein's ``CAZy`` column, which eggNOG-mapper writes as
    ``<family>|<description>`` joined with commas (``CBM14|Carbohydrate-Binding Module Family 14.,GH18|Glycoside
    Hydrolase Family 18.``: the 239 distinct values of ``eggnog.db``'s ``prots.kegg_cazy`` all read so, 2026-10-22). A
    value of another form is an error naming it, never skipped; a family listed twice gives one row."""
    found: dict[str, tuple[str, str, str]] = {}
    for value in annotation.items("CAZy"):
        parts = _CAZY_VALUE.match(value)
        if parts is None:
            raise eg.EggnogError(f"eggNOG-mapper's CAZy value {value!r} of {annotation.query} is not '<family>|<description>'")
        found.setdefault(parts["family"], (parts["family"], parts["label"], value))
    return list(found.values())


def protein_rows(
    annotation: eg.Annotation,
    seed: Mapping[str, Any] | None,
    labels: Mapping[str, Any],
    version: str,
    db_version: str,
    settings: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """The rows of one protein's ``.emapper.annotations`` row (module docstring), in :data:`FEATURE_TYPES` order. Each carries the
    search that made it (``settings``: :func:`eggnog.options`; none: the default search): the database (``fungi``, a FunSuite
    derivation of the eggNOG 7 database, ``funsuite-heuristic:eggnog-fungi-subset``) and DIAMOND's sensitivity and ``--iterate``."""
    method = upstream_method(eg.METHOD_TOOL, version)
    settings = eg.options() if settings is None else settings
    seed_display = annotation.values.get("seed_ortholog") or None
    evidence: dict[str, Any] = {
        "score": float(seed["bitscore"]) if seed else float(annotation.values["score"]),
        "score_kind": "bitscore",
        "evalue": float(seed["evalue"]) if seed else float(annotation.values["evalue"]),
    }
    if seed:
        evidence.update(
            q_start=int(seed["qstart"]),
            q_end=int(seed["qend"]),
            identity=round(float(seed["pident"]) / 100.0, 6),
            q_coverage=round(float(seed["qcov"]) / 100.0, 6),
            t_coverage=round(float(seed["scov"]) / 100.0, 6),
        )
    context = {
        "seed_ortholog": seed_display,
        "tax_ceiling": annotation.values.get("tax_ceiling") if annotation.values.get("tax_ceiling") not in (None, "-") else None,
        "basis": SEED_EVIDENCE,
        "search_database": settings["database_scope"],
        "search_database_method": fungi.METHOD,
        "dmnd_sensmode": settings["dmnd_sensmode"],
        "dmnd_iterate": settings["dmnd_iterate"],
    }
    if seed:
        context["seed_s_start"], context["seed_s_end"] = int(seed["sstart"]), int(seed["send"])

    def row(feature_type: str, feature_id: str, label: str | None, qualifiers: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "tool": eg.TOOL_NAME,
            "tool_version": version,
            "method": method,
            "db_name": DB_NAME,
            "db_version": db_version,
            "feature_type": feature_type,
            "feature_id": feature_id,
            "feature_label": label,
            **evidence,
            "evidence_class": _evidence_class(feature_type),
            "level_hint": LEVEL_HINT,
            "qualifiers": {**context, **{k: v for k, v in qualifiers.items() if v is not None}},
        }

    rows: list[dict[str, Any]] = []
    levels: Mapping[str, Mapping[str, Any]] = labels.get("levels") or {}
    ogs = annotation.items("eggNOG_OGs")
    parts = [og_parts(og) for og in ogs]
    depths = [(levels.get(str(part["taxid"])) or {}).get("depth") for part in parts]
    deepest = max((depth for depth in depths if depth is not None), default=None)
    for position, (og, part, depth) in enumerate(zip(ogs, parts, depths, strict=True), start=1):
        level = levels.get(str(part["taxid"])) or {}
        primary = deepest is not None and depth == deepest
        extra: dict[str, Any] = {
            **part,
            "level_name": level.get("name"),
            "level_rank": level.get("rank"),
            "level_depth": depth,
            "position": position,
            "groups": len(ogs),
            "primary": primary,
        }
        if primary:
            extra["narrowest_rule"] = NARROWEST_RULE
            extra["preferred_name"] = annotation.items("Preferred_name")[0] if annotation.items("Preferred_name") else None
            extra["preferred_name_confidence"] = annotation.confidence.get("Preferred_name")
            lineage = annotation.values.get("farthest_donor_lineage")
            extra["farthest_donor_lineage"] = lineage if lineage not in (None, "-") else None
        rows.append(row("orthology_og", og, level.get("name"), extra))
    for value in annotation.items("KEGG_ko"):
        ko = value.split(":", 1)[1] if value.startswith("ko:") else value
        rows.append(row("kegg_ko", ko, None, {"value": value, "confidence": annotation.confidence.get("KEGG_ko")}))
    for letter, label, qualifiers in cog_rows_values(annotation.values.get("COG_category") or "-", labels.get("cog_categories") or {}, labels.get("cogs") or {}):
        rows.append(row("cog_category", letter, label, qualifiers))
    go_terms: Mapping[str, Mapping[str, str]] = labels.get("go_terms") or {}
    for go in annotation.items("GOs"):
        term = go_terms.get(go) or {}
        rows.append(
            row(
                "go_term",
                go,
                term.get("name") or None,
                {
                    "namespace": term.get("namespace") or None,
                    "obo_primary_id": term.get("id") if term.get("id") and term.get("id") != go else None,
                    "confidence": annotation.confidence.get("GOs"),
                },
            )
        )
    for ec in annotation.items("EC"):
        number = ec.split(":", 1)[1] if ec.lower().startswith("ec:") else ec
        rows.append(
            row(
                "ec_number",
                f"EC:{number}",
                None,
                {"value": ec, "confidence": annotation.confidence.get("EC"), "supporting_only": "an EC number alone never raises a level (spec §5 rule 3)"},
            )
        )
    for pathway, values in _pathway_groups(annotation.items("KEGG_Pathway")).items():
        rows.append(row("pathway", pathway, None, {"database": "KEGG", "kegg_ids": values, "confidence": annotation.confidence.get("KEGG_Pathway")}))
    for family, label, value in cazy_values(annotation):
        qualifiers: dict[str, Any] = {
            "family": family_of(family),
            "value": value,
            "confidence": annotation.confidence.get("CAZy"),
            "vote_only": CAZY_VOTE_ONLY,
        }
        rows.append(row("orthology_cazy", family, label, {**qualifiers, **sm_overlap_qualifiers(family)}))
    return rows


def labels_for(annotations: Mapping[str, eg.Annotation], root: Path) -> dict[str, Any]:
    """What the rows of ``annotations`` are labelled with, read from the installed data: the GO terms (the release's
    ``go-basic.obo``), the taxonomic levels of the groups (``eggnog.taxa.db``) and NCBI's COG 2024 tables."""
    go_ids = {go for annotation in annotations.values() for go in annotation.items("GOs")}
    taxids = {og_parts(og)["taxid"] for annotation in annotations.values() for og in annotation.items("eggNOG_OGs")}
    cog_ids = {(annotation.values.get("COG_category") or "").strip() for annotation in annotations.values()}
    categories, cogs = eg.read_cog_tables(root, {value for value in cog_ids if re.fullmatch(r"COG\d{4}", value)})
    return {
        "go_terms": eg.read_go_terms(root / eg.GO_OBO, go_ids),
        "levels": eg.read_levels(root, {taxid for taxid in taxids if taxid}),
        "cog_categories": categories,
        "cogs": cogs,
    }


def rows_from_run(
    run: eg.EmapperRun,
    version: str,
    db_version: str,
    root: Path,
    wanted: Collection[str] | None = None,
    settings: Mapping[str, Any] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """The rows of every annotated query of one run (of the queries ``wanted`` only, when given), by query id."""
    annotations = {query: annotation for query, annotation in run.annotations.items() if wanted is None or query in wanted}
    labels = labels_for(annotations, root)
    return {
        query: protein_rows(annotation, run.seeds.get(query), labels, version, db_version, settings) for query, annotation in annotations.items()
    }


def search_record(settings: Mapping[str, Any], database: Mapping[str, Any]) -> dict[str, Any]:
    """What the summary and the standalone record say of the search (T594): its mode (``default``, or ``sensitive`` for the opt-in),
    DIAMOND's sensitivity and ``--iterate``, the database it ran on (the Fungi-only subset of the installed eggNOG 7 database,
    ``funsuite-heuristic:eggnog-fungi-subset``, with its counts and the sha256 of its FASTA), that the whole database was not
    searched, and what that costs in words (:data:`eggnog_fungi.SCOPE_NOTE`)."""
    return {
        "mode": eg.search_mode(settings),
        "dmnd_sensmode": settings["dmnd_sensmode"],
        "dmnd_iterate": settings["dmnd_iterate"],
        "database_scope": settings["database_scope"],
        "database_taxid": settings["database_taxid"],
        "database": {
            "file": database.get("file"),
            "method": database.get("method"),
            "proteins": database.get("proteins"),
            "whole_database_proteins": database.get("whole_database_proteins"),
            "letters": database.get("letters"),
            "fasta_sha256": database.get("fasta_sha256"),
            "derived_from": sorted((database.get("source") or {})),
            "diamond_version": database.get("diamond_version"),
        },
        "whole_database_searched": False,
        "cost": fungi.SCOPE_NOTE,
    }


def reading_parameters() -> dict[str, Any]:
    """What this annotator's rows depend on besides eggNOG-mapper's own files (the runner's reading key, T333, applied to
    this annotator by T478): this module's rows version and the vocabulary that gives each row its evidence class. A change
    of either makes the runner read every cached chunk's kept files again (:meth:`EggnogMapper.reread`) instead of
    running eggNOG-mapper (a DIAMOND search of the 23 GB eggNOG database per chunk); neither decides how the tool runs,
    which is the cache key's (``describe``'s ``parameters``)."""
    return {"rows_version": ROWS_VERSION, "vocabulary_version": vocabulary().version}


@register_annotator
class EggnogMapper(Annotator):
    """``eggnog_mapper`` (T271, spec §8 and §18): eggNOG-mapper 3.0.0-beta6 with the eggNOG 7 data."""

    name = ANNOTATOR
    tool = eg.TOOL_NAME
    # the funsuite-eggnog env and the data of funsuite setup --tools eggnog; the ENZYME release that checks its ECs; the Gene Ontology
    # release that checks its GO terms
    required_tools = (eg.TOOL, ecn.TOOL, gon.TOOL)
    ec_fields = {"ec_number": ("feature_id",)}  # T489: each row is one EC, checked against ENZYME by the runner
    # T483: each go_term row is one GO term, checked against the pinned Gene Ontology and tagged by the runner; eggNOG-mapper
    # transfers its terms from orthologs, so a protein with a bulk of them has them tagged
    go_terms = ("go_term",)
    go_bulk_transfer = True
    # T593: 5,000 proteins. DIAMOND's search costs the same up to a few thousand proteins (measured against the whole 21.6 G-letter
    # database at `sensitive`: about 7,000 CPU-s for 27 proteins, 7,025 for 1,065 and 9,136 for 5,000; the same hits for a protein in a
    # chunk of 5,000 as alone), so a larger chunk saves whole searches; emapper picks DIAMOND's query-indexed algorithm for a query file
    # under 5 MB (5,000 proteins of 500 residues: 2.6 MB), its double-indexed one above. Since T594 the search is of the 3.15 G-letter
    # Fungi-only database (about 1,200 CPU-s at `sensitive` for 27 or 1,065 proteins, T594's measurement), and the same reasoning holds.
    chunk_size = 5000
    cpus_per_chunk = None

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._version = ""
        self._db_version = ""
        self._settings: dict[str, Any] = eg.options()
        self._seconds = 0.0
        self._searched = 0

    def describe(self, context: AnnotatorContext) -> AnnotatorDescription:
        problem = eg.env_problem()
        if problem:
            raise eg.EggnogError(problem)
        bin_dir = eg.eggnog_env_bin()
        assert bin_dir is not None
        version, target = eg.emapper_version(bin_dir / "python", bin_dir, context.limit)
        if version != eg.EMAPPER_VERSION or target != eg.EGGNOG_DB_VERSION:
            raise eg.EggnogError(
                f"the eggNOG-mapper environment holds {version} for eggNOG {target}, not the pinned {eg.EMAPPER_VERSION} for "
                f"{eg.EGGNOG_DB_VERSION}. {eg.HELPER_ENV_HINT}."
            )
        root = eg.eggnog_root()
        problems = eg.asset_problems(root)
        if problems:
            raise eg.EggnogError(problems[0])
        db_version = eg.database_version(root)
        dmnd = eg.diamond_version(bin_dir, context.limit)
        # The search (T594): DIAMOND's `default` sensitivity on the Fungi-only database, or, asked for, T593's `sensitive` one on the
        # same database. Both are in the cache key (the options, and the database's record below), so no run serves the other's chunks.
        settings = eg.options(sensitive=bool(context.options.get("sensitive")))
        mode = eg.search_mode(settings)
        database = eg.fungi_database_record(root)
        with self._lock:
            self._version, self._db_version, self._settings = version, db_version, settings
            self._seconds, self._searched = 0.0, 0
        records = (
            AnnotationDatabase(name=DB_NAME, version=db_version, sha256=eg.DATA_FILES[eg.ANNOTATION_DB][1], version_source="live"),
            AnnotationDatabase(
                name=f"{DB_NAME} proteins (DIAMOND, Fungi only, {eg.SEARCH_DB})",
                version=eg.EGGNOG_DB_VERSION,
                sha256=str(database["fasta_sha256"]),
                version_source="pinned",
            ),
        )
        context.log(
            f"{ANNOTATOR}: eggNOG-mapper {eg.release_label(version)} (DIAMOND {dmnd}) with the eggNOG {db_version} data of release "
            f"emapper-{eg.DATA_RELEASE} in {root}; search: DIAMOND {settings['dmnd_sensmode']} sensitivity"
            f"{' (--sensitive, the opt-in)' if mode == 'sensitive' else ''}, iterated, on the Fungi-only database "
            f"({database['proteins']:,} of {database['whole_database_proteins']:,} proteins). {fungi.SCOPE_NOTE}"
        )
        return AnnotatorDescription(
            tool_version=version,
            tool_version_label=eg.release_label(version),  # T457: the run record says it is a pre-release; the cache key and the rows keep the bare version
            version_source="live",
            databases=records,
            parameters={
                "options": settings,
                "diamond_version": dmnd,
                "data_release": eg.DATA_RELEASE,
                "data_files": {name: digest for name, (_size, digest) in eg.DATA_FILES.items()},
                "commit": eg.EMAPPER_COMMIT,
            },
            # What decides only how eggNOG-mapper's files are read into rows (T478): a change re-reads the chunks' kept files.
            reading_parameters=reading_parameters(),
            command=tuple(eg.display_command(context.cpus, settings)),
        )

    def annotate(self, proteins: Sequence[ProteinInput], workdir: Path, context: AnnotatorContext) -> RowsBySubject:
        with self._lock:
            version, db_version, settings = self._version, self._db_version, self._settings
        assert version, "annotate() before describe()"
        if not proteins:
            return {}
        started = time.monotonic()
        run = eg.run_emapper([(p.seq_key, p.translation) for p in proteins], workdir, context.cpus, context.limit, settings=settings)
        rows = rows_from_run(run, version, db_version, eg.eggnog_root(), settings=settings)
        with self._lock:
            self._seconds += time.monotonic() - started
            self._searched += len(proteins)
        return {protein.seq_key: rows.get(protein.seq_key, []) for protein in proteins}

    def reread(self, proteins: Sequence[ProteinInput], raw_dir: Path, context: AnnotatorContext) -> RowsBySubject:
        """The rows of ``proteins`` made again from a cached chunk's own eggNOG-mapper files (``raw_dir``:
        ``emapper.emapper.annotations``, ``.seed_orthologs`` and ``.dropped``, read and left as they are), by the same
        reading as :meth:`annotate` (T478): the runner calls it when only :func:`reading_parameters` changed, so
        eggNOG-mapper does not run. A file that is not there is :class:`eg.EggnogError`, and the chunk stays as it was."""
        with self._lock:
            version, db_version, settings = self._version, self._db_version, self._settings
        assert version, "reread() before describe()"
        run = eg.read_run(raw_dir, context.cpus, settings)
        rows = rows_from_run(run, version, db_version, eg.eggnog_root(), {p.seq_key for p in proteins}, settings)
        return {protein.seq_key: rows.get(protein.seq_key, []) for protein in proteins}

    def finish(
        self, description: AnnotatorDescription, rows: Mapping[str, Sequence[Mapping[str, Any]]], context: AnnotatorContext
    ) -> AnnotatorDescription:
        seeds, dropped, missing_raw = read_raw(context.chunk_dirs, set(context.proteins))
        with self._lock:
            seconds, searched = self._seconds, self._searched
        summary = summarize(rows, context.proteins, seeds, dropped)
        summary["eggnog_mapper"] = {
            "version": description.tool_version,
            "version_label": description.recorded_version,  # T457: beside the bare version, which the rows' method names
            "commit": eg.EMAPPER_COMMIT,
            "data_release": eg.DATA_RELEASE,
            "database_release": next((db.version for db in description.databases if db.name == DB_NAME), None),
            "diamond_version": description.parameters.get("diamond_version"),
            # T487 (row A16): why DIAMOND is not the newest release, the one exception to decisions 33 and 37
            "diamond_pin": dict(eg.DIAMOND_PIN_EXCEPTION),
            "options": dict(description.parameters["options"]),
            # T594: the search that made every row (the opt-in `sensitive` or the default), the database it ran on and what that costs
            "search": search_record(description.parameters["options"], eg.fungi_database_record()),
            "proteins_searched_now": searched,
            "proteins_from_cache": len(context.proteins) - searched,
            "wall_time_s": round(seconds, 3),
        }
        summary["columns_not_rows"] = dict(COLUMNS_NOT_ROWS)
        notes: tuple[str, ...] = ()
        if missing_raw:
            notes = (
                f"{ANNOTATOR}: the raw files of {missing_raw} cached chunk(s) are gone, so the seed and dropped counts of the "
                "summary leave their proteins out (the rows are complete)",
            )
        context.log(
            f"{ANNOTATOR}: {summary['rows']['gene_rows']} row(s) on {summary['genes_with_row']} of {summary['genes']} gene(s); "
            f"{summary['genes_with']['kegg_ko']} with a KEGG ortholog, {summary['genes_with']['cog_category']} with a COG "
            f"category row ({summary['genes_no_cog_assigned']} of them eggNOG 7's 'S': no COG assigned), "
            f"{summary['genes_with']['ec_number']} with an EC number, {summary['genes_with']['go_term']} with a GO term, "
            f"{summary['genes_with']['orthology_cazy']} with a CAZy family"
        )
        ko_identity = summary["seed_identity"]["genes_with_kegg_ko"]
        p4_identity = summary["seed_identity"]["genes_with_p4_kegg_ko"]
        context.log(
            f"{ANNOTATOR}: seed identity (T487; Af293-like best cases are near 1.0): the {ko_identity['n']} gene(s) with a KEGG "
            f"ortholog have a median of {ko_identity['median']} and {ko_identity['at_or_above_self_hit']} at or above "
            f"{summary['seed_identity']['self_hit_identity']:g}; the {p4_identity['n']} with a KEGG ortholog of P4's list, "
            f"{p4_identity['median']} and {p4_identity['at_or_above_self_hit']}"
        )
        return replace(description, summary=summary, notes=description.notes + notes)


def read_raw(chunk_dirs: Sequence[Path], keys: set[str]) -> tuple[dict[str, dict[str, Any]], dict[str, str], int]:
    """The seed hits and dropped queries of the scope's proteins from the chunks' own files, and how many chunk
    directories are gone (a cache whose raw files were removed)."""
    seeds: dict[str, dict[str, Any]] = {}
    dropped: dict[str, str] = {}
    missing = 0
    for directory in chunk_dirs:
        if not directory.is_dir():
            missing += 1
            continue
        for query, hit in eg.read_seed_orthologs(directory / f"{eg.OUTPUT_PREFIX}{eg.SEED_ORTHOLOGS_SUFFIX}").items():
            if query in keys:
                seeds[query] = hit
        for query, reason in eg.read_dropped(directory / f"{eg.OUTPUT_PREFIX}{eg.DROPPED_SUFFIX}").items():
            if query in keys:
                dropped[query] = reason
    return seeds, dropped, missing


def summarize(
    rows: Mapping[str, Sequence[Mapping[str, Any]]],
    proteins: Mapping[str, ProteinInput],
    seeds: Mapping[str, Mapping[str, Any]],
    dropped: Mapping[str, str],
    *,
    primary_kos: Collection[str] | None = None,
    edges: Sequence[float] | None = None,
) -> dict[str, Any]:
    """``metadata.annotator_summaries.eggnog_mapper``: the genes with a seed ortholog and with a row, per feature type the
    rows and the genes, the dropped proteins by reason, how often each level is the narrowest group's and each COG
    category is given, and (T487) the seed-identity distribution beside every KEGG-ortholog and P4 statistic
    (:func:`seed_identity_summary`; ``primary_kos`` is P4's list and ``edges`` the bands, both read from the package when
    not given)."""
    def tags(key: str) -> tuple[str, ...]:
        return proteins[key].locus_tags if key in proteins else ()

    per_type: dict[str, dict[str, Any]] = {ft: {"gene_rows": 0, "genes": set()} for ft in FEATURE_TYPES}
    genes_with_row: set[str] = set()
    narrowest: dict[str, int] = {}
    cazy: dict[str, set[str]] = {}
    cog: dict[str, int] = {}
    cog_from: dict[str, set[str]] = {COG_FROM_EGGNOG: set(), COG_FROM_NCBI: set()}
    no_cog: set[str] = set()
    gene_rows = 0
    for key, protein_rows_ in rows.items():
        for row in protein_rows_:
            entry = per_type[row["feature_type"]]
            entry["gene_rows"] += len(tags(key))
            entry["genes"].update(tags(key))
            gene_rows += len(tags(key))
            genes_with_row.update(tags(key))
            qualifiers = row.get("qualifiers") or {}
            if row["feature_type"] == "orthology_og" and qualifiers.get("primary"):
                level = f"{qualifiers.get('taxid')} {qualifiers.get('level_name')}"
                narrowest[level] = narrowest.get(level, 0) + len(tags(key))
            if row["feature_type"] == "orthology_cazy":
                cazy.setdefault(row["feature_id"], set()).update(tags(key))
            if row["feature_type"] == "cog_category":
                cog[row["feature_id"]] = cog.get(row["feature_id"], 0) + len(tags(key))
                cog_from.setdefault(str(qualifiers.get("from")), set()).update(tags(key))
                if qualifiers.get("cog_assigned") is False:
                    no_cog.update(tags(key))
    reasons: dict[str, int] = {}
    for key, reason in dropped.items():
        reasons[reason] = reasons.get(reason, 0) + len(tags(key))
    return {
        "genes": len({tag for protein in proteins.values() for tag in protein.locus_tags}),
        "genes_with_seed_ortholog": len({tag for key in seeds for tag in tags(key)}),
        "genes_with_row": len(genes_with_row),
        "genes_dropped": dict(sorted(reasons.items())),
        "rows_by_feature_type": {ft: per_type[ft]["gene_rows"] for ft in FEATURE_TYPES},
        "genes_with": {ft: len(per_type[ft]["genes"]) for ft in FEATURE_TYPES},
        "narrowest_group_level": dict(sorted(narrowest.items(), key=lambda item: (-item[1], item[0]))),
        "cazy_families": {family: len(genes) for family, genes in sorted(cazy.items())},
        "cog_categories": dict(sorted(cog.items())),
        "genes_with_cog_category_from": {source: len(genes) for source, genes in sorted(cog_from.items())},
        "genes_no_cog_assigned": len(no_cog),
        "seed_identity": seed_identity_summary(
            rows,
            proteins,
            ko_ev.primary_metabolism_kos() if primary_kos is None else primary_kos,
            list(TOOL_DEFAULTS["bgc_annotate"]["eggnog_seed_identity_edges"]) if edges is None else edges,
        ),
        "level_hint": LEVEL_HINT,
        "rows": {"gene_rows": gene_rows, "genes": len(genes_with_row)},
    }


def _quantile(ordered: Sequence[float], fraction: float) -> float:
    """The ``fraction`` quantile of sorted ``ordered`` by linear interpolation between neighbours (numpy's default)."""
    position = (len(ordered) - 1) * fraction
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def band_labels(edges: Sequence[float]) -> list[str]:
    """The labels of the bands ``edges`` cut: ``<0.3``, ``0.3-0.5`` ..., ``>=0.99`` (an identity at an edge is in the band above)."""
    return [f"<{edges[0]:g}", *(f"{low:g}-{high:g}" for low, high in zip(edges, edges[1:], strict=False)), f">={edges[-1]:g}"]


def identity_distribution(values: Sequence[float | None], edges: Sequence[float]) -> dict[str, Any]:
    """The distribution of seed identities (0-1): how many values there are (``n``) and how many have no identity recorded
    (``no_identity``: counted apart, never as 0), the minimum, quartiles, median, maximum and mean of the recorded ones, the count
    in each band of ``edges`` and the share at or above the last edge, the self-hit identity (comparison row A21). The
    statistics are ``None`` when no value has an identity."""
    known = sorted(value for value in values if value is not None)
    labels = band_labels(edges)
    bands = dict.fromkeys(labels, 0)
    for value in known:
        index = sum(1 for edge in edges if value >= edge)  # 0 below the first edge ... len(edges) at or above the last
        bands[labels[index]] += 1
    self_hits = bands[labels[-1]]
    return {
        "n": len(values),
        "no_identity": len(values) - len(known),
        "min": round(known[0], 6) if known else None,
        "q1": round(_quantile(known, 0.25), 6) if known else None,
        "median": round(_quantile(known, 0.5), 6) if known else None,
        "q3": round(_quantile(known, 0.75), 6) if known else None,
        "max": round(known[-1], 6) if known else None,
        "mean": round(sum(known) / len(known), 6) if known else None,
        "bands": bands,
        "at_or_above_self_hit": self_hits,
        "self_hit_fraction": round(self_hits / len(known), 6) if known else None,
    }


def seed_identity_summary(
    rows: Mapping[str, Sequence[Mapping[str, Any]]],
    proteins: Mapping[str, ProteinInput],
    primary_kos: Collection[str],
    edges: Sequence[float],
) -> dict[str, Any]:
    """The seed-identity distribution beside every KEGG-ortholog and P4 statistic of the summary (T487, comparison rows A21 and
    A16): the Af293 statistics are best cases (most of its proteins are eggNOG seeds themselves: the median seed identity of its P4 KO rows is 1.0),
    so each number that rests on eggNOG's KEGG orthologs says how close its seeds are.

    One distribution each for ``genes_with_row`` (the baseline: every gene eggNOG-mapper gave a row), ``genes_with_kegg_ko``
    (beside ``genes_with.kegg_ko``), ``kegg_ko_rows`` (beside ``rows_by_feature_type.kegg_ko``, one value per gene row),
    ``genes_with_p4_kegg_ko`` and ``p4_kegg_ko_rows`` (the same for the KEGG orthologs of P4's primary-metabolism list,
    ``primary_kos``: the pool P4 flags from; whether P4 then flags or moves a gene is reconciliation's, which also needs a
    KofamScan row and a BGC edge, so these are the candidates P4 may flag, not the genes it did). The identity of a row is the
    seed ortholog's, read from the row itself (every row of a protein carries it), so the numbers are made from the cached rows and
    need no raw file."""
    listed = frozenset(primary_kos)
    genes: dict[str, dict[str, float | None]] = {"genes_with_row": {}, "genes_with_kegg_ko": {}, "genes_with_p4_kegg_ko": {}}
    ko_rows: list[float | None] = []
    p4_rows: list[float | None] = []
    for key, protein_rows in rows.items():
        if not protein_rows or key not in proteins:
            continue
        tags = proteins[key].locus_tags
        identity = next((float(row["identity"]) for row in protein_rows if row.get("identity") is not None), None)
        kegg = [row for row in protein_rows if row["feature_type"] == "kegg_ko"]
        p4 = [row for row in kegg if row["feature_id"] in listed]
        for tag in tags:
            genes["genes_with_row"][tag] = identity
            if kegg:
                genes["genes_with_kegg_ko"][tag] = identity
            if p4:
                genes["genes_with_p4_kegg_ko"][tag] = identity
        ko_rows.extend(identity for _row in kegg for _tag in tags)
        p4_rows.extend(identity for _row in p4 for _tag in tags)
    distributions = {name: identity_distribution(list(found.values()), edges) for name, found in genes.items()}
    distributions["kegg_ko_rows"] = identity_distribution(ko_rows, edges)
    distributions["p4_kegg_ko_rows"] = identity_distribution(p4_rows, edges)
    return {
        "method": SEED_IDENTITY_METHOD,
        "basis": SEED_IDENTITY_BASIS,
        "edges": list(edges),
        "self_hit_identity": edges[-1],
        "p4_kos_listed": len(listed),
        "genes_with_row": distributions["genes_with_row"],
        "genes_with_kegg_ko": distributions["genes_with_kegg_ko"],
        "kegg_ko_rows": distributions["kegg_ko_rows"],
        "genes_with_p4_kegg_ko": distributions["genes_with_p4_kegg_ko"],
        "p4_kegg_ko_rows": distributions["p4_kegg_ko_rows"],
        "note": (
            "A seed at or above the self-hit identity is the protein's own entry in eggNOG's database or a near-identical "
            "copy, so a KEGG ortholog transferred from it says nothing about how far the transfer reaches: read every "
            "KEGG-ortholog and P4 count of this summary with these distributions (most of Af293's proteins are eggNOG seeds "
            "themselves). P4's own flags and moves, with KofamScan's support, are metadata.reconciliation.ko_evidence"
        ),
    }


# --------------------------------------------------------------------------------------------------------------------
# The standalone command (`funsuite eggnog`)

#: The table `funsuite eggnog` writes: one line per protein, the query first.
STANDALONE_TABLE = "eggnog.tsv"
STANDALONE_RECORD = "eggnog.json"
STANDALONE_COLUMNS: tuple[str, ...] = (
    "query",
    "locus_tags",
    "bgc_ids",
    "seed_ortholog",
    "evalue",
    "bitscore",
    "identity",
    "q_coverage",
    "t_coverage",
    "narrowest_og",
    "eggnog_ogs",
    "tax_ceiling",
    "preferred_name",
    "cog_category",
    "kegg_ko",
    "ec",
    "go_terms",
    "kegg_pathways",
    "cazy",
    "dropped",
)


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, tuple)):
        return ";".join(str(item) for item in value)
    return str(value).replace("\t", " ").replace("\n", " ")


def run_eggnog(
    proteins: Sequence[tuple[str, str]],
    out_dir: Path,
    threads: int,
    limit: Any,
    identities: Mapping[str, tuple[Sequence[str], Sequence[str]]] | None = None,
    sensitive: bool = False,
) -> dict[str, Any]:
    """``funsuite eggnog``: run eggNOG-mapper on ``proteins`` and write :data:`STANDALONE_TABLE`,
    :data:`STANDALONE_RECORD` and eggNOG-mapper's own files (``raw/``) in ``out_dir``. The values are the annotator's
    rows. ``identities`` maps a query (a sequence key) to its locus tags and BGC ids, for a sample's BGC proteins. The search is
    the annotator's (T594): the Fungi-only database at DIAMOND's ``default`` sensitivity, or, with ``sensitive``, at ``sensitive``;
    the record names it. Returns the record."""
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = out_dir / "raw"
    if raw.exists():
        shutil.rmtree(raw)
    python_problem = eg.env_problem()
    if python_problem:
        raise eg.EggnogError(python_problem)
    bin_dir = eg.eggnog_env_bin()
    assert bin_dir is not None
    version, _target = eg.emapper_version(bin_dir / "python", bin_dir, limit)
    root = eg.eggnog_root()
    db_version = eg.database_version(root)
    dmnd = eg.diamond_version(bin_dir, limit)
    settings = eg.options(sensitive=sensitive)
    started = time.monotonic()
    run = eg.run_emapper(list(proteins), raw, threads, limit, root, settings)
    seconds = round(time.monotonic() - started, 3)
    rows = rows_from_run(run, version, db_version, root, settings=settings)
    lines = ["\t".join(STANDALONE_COLUMNS)]
    counts = {ft: 0 for ft in FEATURE_TYPES}
    for query, _sequence in proteins:
        tags, bgcs = (identities or {}).get(query, ((), ()))
        annotation = run.annotations.get(query)
        seed = run.seeds.get(query)
        query_rows = rows.get(query, [])
        for row in query_rows:
            counts[row["feature_type"]] += 1

        def ids(feature_type: str, rows_: Sequence[Mapping[str, Any]] = query_rows) -> list[str]:
            return [str(r["feature_id"]) for r in rows_ if r["feature_type"] == feature_type]

        primary = next((r for r in query_rows if r["feature_type"] == "orthology_og" and r["qualifiers"].get("primary")), None)
        values = {
            "query": query,
            "locus_tags": list(tags),
            "bgc_ids": list(bgcs),
            "seed_ortholog": annotation.values.get("seed_ortholog") if annotation else (seed or {}).get("sseqid"),
            "evalue": (seed or {}).get("evalue"),
            "bitscore": (seed or {}).get("bitscore"),
            "identity": round(float(seed["pident"]) / 100.0, 6) if seed else None,
            "q_coverage": round(float(seed["qcov"]) / 100.0, 6) if seed else None,
            "t_coverage": round(float(seed["scov"]) / 100.0, 6) if seed else None,
            "narrowest_og": primary["feature_id"] if primary else None,
            "eggnog_ogs": ids("orthology_og"),
            "tax_ceiling": (primary or {}).get("qualifiers", {}).get("tax_ceiling") if primary else None,
            "preferred_name": (primary or {}).get("qualifiers", {}).get("preferred_name") if primary else None,
            "cog_category": "".join(ids("cog_category")) or None,
            "kegg_ko": ids("kegg_ko"),
            "ec": [i.removeprefix("EC:") for i in ids("ec_number")],
            "go_terms": ids("go_term"),
            "kegg_pathways": ids("pathway"),
            "cazy": ids("orthology_cazy"),
            "dropped": run.dropped.get(query),
        }
        lines.append("\t".join(_cell(values[column]) for column in STANDALONE_COLUMNS))
    (out_dir / STANDALONE_TABLE).write_text("\n".join(lines) + "\n", encoding="utf-8")
    record = {
        "tool": eg.TOOL_NAME,
        "tool_version": version,
        "tool_version_label": eg.release_label(version),  # T457
        "method": upstream_method(eg.METHOD_TOOL, version),
        "commit": eg.EMAPPER_COMMIT,
        "diamond_version": dmnd,
        "database_release": db_version,
        "data_release": eg.DATA_RELEASE,
        "data_files": {name: digest for name, (_size, digest) in eg.DATA_FILES.items()},
        "options": settings,
        "search": search_record(settings, eg.fungi_database_record(root)),
        "command": run.command,
        "queries": len(proteins),
        "queries_with_seed_ortholog": sum(1 for query, _ in proteins if query in run.seeds),
        "queries_annotated": sum(1 for query, _ in proteins if rows.get(query)),
        "queries_dropped": dict(sorted({reason: sum(1 for r in run.dropped.values() if r == reason) for reason in set(run.dropped.values())}.items())),
        "values_by_feature_type": counts,
        "wall_time_s": seconds,
        "table": STANDALONE_TABLE,
    }
    (out_dir / STANDALONE_RECORD).write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return record
