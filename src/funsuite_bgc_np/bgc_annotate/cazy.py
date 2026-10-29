"""BGC Annotate (Step 2): CAZyme families and subfamilies with run_dbcan (T272; spec ``docs/bgc_annotate.md`` §3, §4.1,
§5, §7, §8, §9 and §19, "The dbCAN annotator").

The annotator ``dbcan`` runs run_dbcan 5.2.9 with its pinned dbCAN databases (:mod:`funsuite_bgc_np.dbcan`: the helper
env ``funsuite-dbcan``, the databases ``funsuite setup --tools dbcan`` installs) on every protein of the consolidated BGCs
(spec §1; decision 41: the BGC proteins of every BGC Mining tool): ``run_dbcan CAZyme_annotation --mode protein`` with its
three methods, the CAZy DIAMOND search (``diamond``), the dbCAN HMMs (``hmm``) and the dbCAN-sub HMMs (``dbcan_sub``),
upstream's thresholds written out (``TOOL_DEFAULTS["dbcan"]``), no SignalP and no topology (T275 owns them) and no
CAZyme gene clusters. Its rows, all ``upstream:run_dbcan@<version>``, evidence class ``sequence_model_match`` and level
hint ``E3`` (spec §5: a dbCAN family without a verified catalytic site is E3), except the candidate's:

* ``cazy_family``: one row per CAZy family (``GH5``, ``GT2``, ``AA3``, ``CBM1``; a non-CAZy dbCAN model such as
  ``dockerin`` keeps its name) that at least ``min_methods_agree`` of the three methods name on the protein
  (``TOOL_DEFAULTS["dbcan"]``, 2: dbCAN's own recommendation of two tools, which run_dbcan applies to a whole protein in its
  ``#ofTools`` / ``Recommend Results``, applied here to each family). A method's family is run_dbcan's own reading of its
  name: the part before the first ``_`` (``process_dbcan_sub.get_substrates``), so ``GH5_7`` (a dbCAN HMM of a CAZy
  subfamily), ``GH5_e12`` (a dbCAN-sub model) and a DIAMOND subject's ``GH5_7`` (run_dbcan's ``extract_cazy_id`` reading of
  the subject's name, its overview's ``DIAMOND`` column) all name ``GH5``. The row's position, E-value and coverage are
  those of the family's best dbCAN HMM domain (lowest i-Evalue), else its best dbCAN-sub domain, else the DIAMOND
  alignment; every method's hits of the family are in its qualifiers, with the CAZy subfamilies named and run_dbcan's own
  ``#ofTools`` and ``Recommend Results`` for the protein.
* ``cazy_family_candidate`` (T399, decision 46; level hint ``E4``): one row per CAZy family that a dbCAN profile method (the
  dbCAN HMM or dbCAN-sub, never DIAMOND alone) names on the protein and the agreement rule above kept no ``cazy_family``
  row for. It carries the same qualifiers as a family row (``methods`` names the one method, ``methods_agreeing`` is below
  ``min_methods_agree``). It is dbCAN's vote in reconciliation's CAZy consensus (P8) and gives no class alone: its hint is
  below E3 and no class of the class map names it. A family has a ``cazy_family`` row or a candidate, never both.
* ``cazy_subfamily``: one row per dbCAN-sub domain (``feature_id`` the dbCAN-sub model, ``GH5_e12``: an eCAMI group of a
  CAZy family; ``feature_label`` ``eCAMI group GH5_e12 of GH5``, T488) whose family has a ``cazy_family`` row, with the
  substrates, EC numbers and CAZy-subfamily composition run_dbcan derives from the model and its substrate table.

A family of AA1, AA3, AA4 or AA7 (P8's list in ``annotation_policies.yaml``, read by :mod:`.cazy_families`) carries
``sm_overlap`` (P8: CAZy labels never override the SM oxidoreductase classes, spec §6.2). A family only DIAMOND names, and a dbCAN-sub domain whose family has no ``cazy_family`` row, give no row: they stay
in run_dbcan's own tables under ``raw/dbcan/<chunk>/`` and are counted in the summary. The chunks run through the runner's
per-key cache (2,000 proteins a chunk, each with every CPU: run_dbcan loads 5.1 GB of dbCAN-sub models per run); the rows
are made from the chunk's kept tables alone, so a change of this module's reading (:func:`reading_parameters`, T399) makes
the runner read them again (:meth:`Dbcan.reread`) and run run_dbcan on nothing.
"""

from __future__ import annotations

import json
import shutil
import threading
import time
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from .. import dbcan as db
from .. import ec_nomenclature as ecn
from ..annotation_contract import vocabulary
from ..consolidation.models import AnnotationDatabase, upstream_method
from ..defaults import TOOL_DEFAULTS
from ..tool_envs import distribution_version
from .annotator import (
    Annotator,
    AnnotatorContext,
    AnnotatorDescription,
    ProteinInput,
    RowsBySubject,
    register_annotator,
)
from .cazy_families import SM_OVERLAP_FAMILIES, SM_OVERLAP_POLICY, family_of

#: The annotator's id (spec §8).
ANNOTATOR = "dbcan"
FAMILY = "cazy_family"
CANDIDATE = "cazy_family_candidate"
SUBFAMILY = "cazy_subfamily"
FEATURE_TYPES: tuple[str, ...] = (FAMILY, CANDIDATE, SUBFAMILY)
#: The version of the row rules below: in the reading key (:func:`reading_parameters`, T399), not the cache key, so a
#: change makes the runner read every cached chunk's kept tables again and run run_dbcan on nothing.
#: (2: the candidate rows, T399; 3: AA4 is an ``sm_overlap`` family and a ``cazy_subfamily`` row has a label, T488.)
ROWS_VERSION = "3"
LEVEL_HINT = "E3"
#: A candidate counts below E3 (spec §5 E4, "support"): one profile method is less than dbCAN's own recommendation, and E4
#: evidence never sets a role alone (the class map names no candidate either).
CANDIDATE_LEVEL_HINT = "E4"
LEVEL_HINTS: dict[str, str] = {FAMILY: LEVEL_HINT, CANDIDATE: CANDIDATE_LEVEL_HINT, SUBFAMILY: LEVEL_HINT}
DB_NAME = "dbCAN"
#: The three methods in the order a family row takes its position from (module docstring).
METHOD_ORDER: tuple[str, ...] = ("hmm", "dbcan_sub", "diamond")
#: The two profile methods whose family name stands in dbCAN's vote of the CAZy consensus where the agreement rule kept no
#: family row (T399, decision 46, the user's choice of 2026-10-22). DIAMOND is not one: its single top hit transferred GH45
#: to an NRPS (T272), so a family only DIAMOND names is never a vote.
CANDIDATE_METHODS: tuple[str, ...] = ("hmm", "dbcan_sub")
AGREEMENT_RULE = (
    "a family is kept when at least min_methods_agree of run_dbcan's three methods (CAZy DIAMOND, dbCAN HMM, dbCAN-sub "
    "HMM) name it on the protein: dbCAN's own recommendation of two tools, applied per family"
)
CANDIDATE_RULE = (
    "a family that the dbCAN HMM or dbCAN-sub names on the protein and that the agreement rule kept no cazy_family row for is a "
    "candidate: dbCAN's vote in the CAZy consensus of reconciliation (P8), never a class alone; a family only DIAMOND names is none"
)
#: What a ``cazy_family_candidate`` row is for (its qualifier ``vote_only``, as eggNOG-mapper's ``orthology_cazy``).
CANDIDATE_VOTE_ONLY = (
    "dbCAN's vote in the CAZy consensus (at least two of dbCAN, CUPP and eggNOG-mapper name the family) where its own "
    "two-of-three-methods rule kept no cazy_family row; it gives no class alone (spec §6.2 P8)"
)
FAMILY_RULE = "the part of a model or CAZy name before its first '_', run_dbcan's own reading (process_dbcan_sub.get_substrates)"
SUBFAMILY_KIND = "dbCAN-sub model: an eCAMI group of a CAZy family"


def subfamily_label(model: str, family: str) -> str:
    """The ``feature_label`` of a ``cazy_subfamily`` row (T488, comparison row B07): ``eCAMI group GH3_e265 of GH3``. The
    feature type is a dbCAN-sub group (an eCAMI group of a CAZy family), not a CAZy subfamily; the label says so."""
    return f"eCAMI group {model} of {family}"


def min_methods_agree() -> int:
    """How many of the three methods must name a family (``TOOL_DEFAULTS["dbcan"]["min_methods_agree"]``)."""
    return int(TOOL_DEFAULTS["dbcan"]["min_methods_agree"])


def _evidence_class(feature_type: str) -> str:
    return next(e.evidence_class for e in vocabulary().feature_types[feature_type].emitters if e.annotator == ANNOTATOR)


def diamond_names(overview: Mapping[str, str] | None) -> list[str]:
    """The CAZy names run_dbcan read from the DIAMOND subject(s) of a protein (its overview's ``DIAMOND`` column, the
    names of its ``extract_cazy_id`` joined with ``+``); ``-`` is none."""
    raw = ((overview or {}).get("DIAMOND") or "-").strip()
    return [] if raw in ("", "-") else [token.strip() for token in raw.split("+") if token.strip() and token.strip() != "-"]


def _upstream(overview: Mapping[str, str] | None) -> dict[str, Any]:
    """run_dbcan's own summary of the protein: ``#ofTools`` and ``Recommend Results`` (``|``-joined; ``-``: none)."""
    if not overview:
        return {"upstream_tools": 0, "upstream_recommendation": []}
    recommended = (overview.get("Recommend Results") or "-").strip()
    try:
        tools = int(overview.get("#ofTools") or 0)
    except ValueError:
        tools = 0
    return {
        "upstream_tools": tools,
        "upstream_recommendation": [] if recommended in ("", "-") else [part for part in recommended.split("|") if part and part != "-"],
    }


def _coverage(start: int, end: int, length: int) -> float | None:
    return round((end - start + 1) / length, 6) if length > 0 else None


def _hmm_hit(hit: db.HmmHit) -> dict[str, Any]:
    return {
        "model": hit.model,
        "q_start": hit.q_start,
        "q_end": hit.q_end,
        "evalue": hit.evalue,
        "model_from": hit.model_from,
        "model_to": hit.model_to,
        "model_coverage": hit.model_coverage,
    }


def _best(hits: Sequence[db.HmmHit]) -> db.HmmHit:
    return min(hits, key=lambda h: (h.evalue, h.q_start, h.q_end, h.model))


def method_families(
    hmm: Sequence[db.HmmHit], sub: Sequence[db.HmmHit], overview: Mapping[str, str] | None
) -> dict[str, set[str]]:
    """Per method, the families it names on one protein (:func:`family_of` of each name)."""
    return {
        "hmm": {family_of(hit.model) for hit in hmm},
        "dbcan_sub": {family_of(hit.model) for hit in sub},
        "diamond": {family_of(name) for name in diamond_names(overview)},
    }


def protein_rows(
    length: int,
    hmm: Sequence[db.HmmHit],
    sub: Sequence[db.HmmHit],
    diamond: Sequence[db.DiamondHit],
    overview: Mapping[str, str] | None,
    version: str,
    db_version: str,
    min_methods: int,
) -> list[dict[str, Any]]:
    """The rows of one protein (module docstring): its families first, by name, then its candidates, then its dbCAN-sub
    domains."""
    method = upstream_method(db.METHOD_TOOL, version)
    named = method_families(hmm, sub, overview)
    families = sorted({f for found in named.values() for f in found})
    kept = [f for f in families if sum(f in named[m] for m in METHOD_ORDER) >= min_methods]
    # T399 (decision 46): a family a profile method names and the agreement rule kept no row for; DIAMOND alone never.
    candidates = [f for f in families if f not in kept and any(f in named[m] for m in CANDIDATE_METHODS)]
    upstream = _upstream(overview)
    best_diamond = max(diamond, key=lambda h: (h.bitscore, -h.evalue, h.subject)) if diamond else None
    names = diamond_names(overview)

    def base(feature_type: str, feature_id: str) -> dict[str, Any]:
        return {
            "tool": db.TOOL_NAME,
            "tool_version": version,
            "method": method,
            "db_name": DB_NAME,
            "db_version": db_version,
            "feature_type": feature_type,
            "feature_id": feature_id,
            "feature_label": None,
            "evidence_class": _evidence_class(feature_type),
            "level_hint": LEVEL_HINTS[feature_type],
        }

    def family_row(feature_type: str, family: str) -> dict[str, Any]:
        """A ``cazy_family`` row (a family the agreement rule kept) or a ``cazy_family_candidate`` row (a family a profile
        method names that it kept no row for): the same evidence and qualifiers, the candidate's two more."""
        methods = [m for m in METHOD_ORDER if family in named[m]]
        hmm_hits = sorted((h for h in hmm if family_of(h.model) == family), key=lambda h: (h.q_start, h.q_end, h.model))
        sub_hits = sorted((h for h in sub if family_of(h.model) == family), key=lambda h: (h.q_start, h.q_end, h.model))
        qualifiers: dict[str, Any] = {
            "methods": methods,
            "methods_agreeing": len(methods),
            "min_methods_agree": min_methods,
            "agreement_rule": AGREEMENT_RULE,
            "family_rule": FAMILY_RULE,
        }
        evidence: dict[str, Any]
        if hmm_hits or sub_hits:
            rep = _best(hmm_hits or sub_hits)
            qualifiers["position_from"] = "hmm" if hmm_hits else "dbcan_sub"
            qualifiers["position_model"] = rep.model
            evidence = {
                "q_start": rep.q_start,
                "q_end": rep.q_end,
                "evalue": rep.evalue,
                "q_coverage": _coverage(rep.q_start, rep.q_end, rep.q_length or length),
                "t_coverage": round(rep.model_coverage, 6),
            }
        else:
            if best_diamond is None:  # the overview names a DIAMOND family that diamond.out does not hold
                raise db.DbcanError(f"run_dbcan's overview names the DIAMOND family {family} but diamond.out has no hit for the protein")
            qualifiers["position_from"] = "diamond"
            evidence = {
                "q_start": best_diamond.q_start,
                "q_end": best_diamond.q_end,
                "evalue": best_diamond.evalue,
                "score": best_diamond.bitscore,
                "score_kind": "bitscore",
                "identity": round(best_diamond.identity / 100.0, 6),
                "q_coverage": _coverage(best_diamond.q_start, best_diamond.q_end, length),
            }
        if hmm_hits:
            qualifiers["hmm_hits"] = [_hmm_hit(h) for h in hmm_hits]
        if sub_hits:
            qualifiers["dbcan_sub_hits"] = [{**_hmm_hit(h), "substrates": list(h.substrates)} for h in sub_hits]
        if family in named["diamond"] and best_diamond is not None:
            qualifiers["diamond_hit"] = {
                "subject": best_diamond.subject,
                "cazy_names": [name for name in names if family_of(name) == family],
                "identity": round(best_diamond.identity / 100.0, 6),
                "q_start": best_diamond.q_start,
                "q_end": best_diamond.q_end,
                "s_start": best_diamond.s_start,
                "s_end": best_diamond.s_end,
                "evalue": best_diamond.evalue,
                "bitscore": best_diamond.bitscore,
            }
        subfamilies = sorted(
            {h.model for h in hmm_hits if h.model != family}
            | {name for name in names if family_of(name) == family and name != family}
        )
        if subfamilies:
            qualifiers["cazy_subfamilies"] = subfamilies
        qualifiers.update(upstream)
        if family in SM_OVERLAP_FAMILIES:
            qualifiers["sm_overlap"] = True
            qualifiers["sm_overlap_policy"] = SM_OVERLAP_POLICY
        if feature_type == CANDIDATE:
            qualifiers["candidate_rule"] = CANDIDATE_RULE
            qualifiers["vote_only"] = CANDIDATE_VOTE_ONLY
        return {**base(feature_type, family), **evidence, "qualifiers": qualifiers}

    rows: list[dict[str, Any]] = [family_row(FAMILY, family) for family in kept]
    rows.extend(family_row(CANDIDATE, family) for family in candidates)
    for hit in sorted(sub, key=lambda h: (h.q_start, h.q_end, h.model)):
        family = family_of(hit.model)
        if family not in kept:
            continue
        qualifiers = {
            "family": family,
            "subfamily_kind": SUBFAMILY_KIND,
            "substrates": list(hit.substrates),
            "ec": [{"ec": ec, "count": count} for ec, count in hit.ec],
            "composition": [{"subfamily": name, "count": count} for name, count in hit.composition],
            "model_from": hit.model_from,
            "model_to": hit.model_to,
        }
        if family in SM_OVERLAP_FAMILIES:
            qualifiers["sm_overlap"] = True
            qualifiers["sm_overlap_policy"] = SM_OVERLAP_POLICY
        rows.append(
            {
                **base(SUBFAMILY, hit.model),
                # T488 (comparison row B07): a label only. A dbCAN-sub model is an eCAMI group of a CAZy family, never a CAZy
                # subfamily (SUBFAMILY_KIND), and no class or subclass takes it (the class map's subclass_from is cazy_family).
                "feature_label": subfamily_label(hit.model, family),
                "q_start": hit.q_start,
                "q_end": hit.q_end,
                "evalue": hit.evalue,
                "q_coverage": _coverage(hit.q_start, hit.q_end, hit.q_length or length),
                "t_coverage": round(hit.model_coverage, 6),
                "qualifiers": qualifiers,
            }
        )
    return rows


def rows_from_run(run: db.CazymeRun, lengths: Mapping[str, int], version: str, db_version: str, min_methods: int) -> dict[str, list[dict[str, Any]]]:
    """The rows of every protein of one run, by query id (a protein with no hit has none)."""
    queries = set(run.hmm) | set(run.sub) | set(run.diamond) | set(run.overview)
    return {
        query: protein_rows(
            lengths.get(query, 0),
            run.hmm.get(query, []),
            run.sub.get(query, []),
            run.diamond.get(query, []),
            run.overview.get(query),
            version,
            db_version,
            min_methods,
        )
        for query in sorted(queries)
    }


def reading_parameters() -> dict[str, Any]:
    """What this annotator's rows depend on besides run_dbcan's own tables (the runner's reading key, T333, applied to this
    annotator by T399): this module's rows version, the candidate rule and the vocabulary that gives each row its evidence
    class. A change of any of them makes the runner read every cached chunk's kept tables again
    (:meth:`Dbcan.reread`) instead of running run_dbcan; none decides how the tool runs, which is the cache key's
    (``describe``'s ``parameters``)."""
    return {"rows_version": ROWS_VERSION, "candidate_rule": CANDIDATE_RULE, "vocabulary_version": vocabulary().version}


def database_records() -> tuple[AnnotationDatabase, ...]:
    """The four databases of the pinned release, each with its identification and pinned sha256 (no file states a
    release of its own: ``pinned``)."""
    return tuple(
        AnnotationDatabase(
            name=f"{db.DATABASE_IDENTITY[name]['name']} ({name})",
            version=db.DATABASE_IDENTITY[name]["version"],
            sha256=db.DATA_FILES[name][1],
            version_source="pinned",
        )
        for name in db.DATA_FILES
    )


@register_annotator
class Dbcan(Annotator):
    """``dbcan`` (T272, spec §8 and §19): run_dbcan 5.2.9 with the dbCAN databases of its pinned release."""

    name = ANNOTATOR
    tool = db.TOOL_NAME
    required_tools = (db.TOOL, ecn.TOOL)  # the funsuite-dbcan env and the databases of funsuite setup --tools dbcan; the ENZYME release that checks its ECs
    ec_fields = {"cazy_subfamily": ("qualifiers.ec",)}  # T489: the ECs of a dbCAN-sub domain, checked against ENZYME by the runner
    chunk_size = 2000
    cpus_per_chunk = None

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._version = ""
        self._seconds = 0.0
        self._searched = 0

    def describe(self, context: AnnotatorContext) -> AnnotatorDescription:
        problem = db.env_problem()
        if problem:
            raise db.DbcanError(problem)
        bin_dir = db.dbcan_env_bin()
        assert bin_dir is not None
        version = db.dbcan_version(bin_dir, context.limit)
        if version != db.DBCAN_VERSION:
            raise db.DbcanError(f"the run_dbcan environment holds {version}, not the pinned {db.DBCAN_VERSION}. {db.HELPER_ENV_HINT}.")
        root = db.dbcan_root()
        problems = db.asset_problems(root)
        if problems:
            raise db.DbcanError(problems[0])
        dmnd = db.diamond_version(bin_dir, context.limit)
        pyhmmer = distribution_version(bin_dir / "python", "pyhmmer")
        with self._lock:
            self._version = version
            self._seconds, self._searched = 0.0, 0
        context.log(f"{ANNOTATOR}: run_dbcan {version} (DIAMOND {dmnd}, pyhmmer {pyhmmer}) with the dbCAN databases {db.DATABASE_RELEASE} in {root}")
        return AnnotatorDescription(
            tool_version=version,
            version_source="live",
            databases=database_records(),
            parameters={
                "options": db.options(),
                "min_methods_agree": min_methods_agree(),
                "diamond_version": dmnd,
                "pyhmmer_version": pyhmmer,
                "database_release": db.DATABASE_RELEASE,
                "data_files": {name: digest for name, (_size, digest) in db.DATA_FILES.items()},
                "commit": db.DBCAN_COMMIT,
            },
            # What decides only how run_dbcan's tables are read into rows (T399): a change re-reads the chunks' kept tables.
            reading_parameters=reading_parameters(),
            command=tuple(db.display_command(context.cpus)),
        )

    def annotate(self, proteins: Sequence[ProteinInput], workdir: Path, context: AnnotatorContext) -> RowsBySubject:
        with self._lock:
            version = self._version
        assert version, "annotate() before describe()"
        if not proteins:
            return {}
        started = time.monotonic()
        run = db.run_cazyme_annotation([(p.seq_key, p.translation) for p in proteins], workdir, context.cpus, context.limit)
        lengths = {p.seq_key: len(p.translation.rstrip("*")) for p in proteins}
        rows = rows_from_run(run, lengths, version, db.DATABASE_RELEASE, min_methods_agree())
        with self._lock:
            self._seconds += time.monotonic() - started
            self._searched += len(proteins)
        return {protein.seq_key: rows.get(protein.seq_key, []) for protein in proteins}

    def reread(self, proteins: Sequence[ProteinInput], raw_dir: Path, context: AnnotatorContext) -> RowsBySubject:
        """The rows of ``proteins`` made again from a cached chunk's own run_dbcan tables (``raw_dir``: ``overview.tsv``,
        ``dbCAN_hmm_results.tsv``, ``dbCANsub_hmm_results.tsv`` and ``diamond.out``, read and left as they are), by the
        same reading as :meth:`annotate` (T399): the runner calls it when only :func:`reading_parameters` changed, so
        run_dbcan does not run. A table that is not there is :class:`db.DbcanError`, and the chunk stays as it was."""
        with self._lock:
            version = self._version
        assert version, "reread() before describe()"
        run = db.read_run(raw_dir)
        lengths = {p.seq_key: len(p.translation.rstrip("*")) for p in proteins}
        rows = rows_from_run(run, lengths, version, db.DATABASE_RELEASE, min_methods_agree())
        return {protein.seq_key: rows.get(protein.seq_key, []) for protein in proteins}

    def finish(
        self, description: AnnotatorDescription, rows: Mapping[str, Sequence[Mapping[str, Any]]], context: AnnotatorContext
    ) -> AnnotatorDescription:
        raw, missing_raw = read_raw(context.chunk_dirs, set(context.proteins))
        with self._lock:
            seconds, searched = self._seconds, self._searched
        summary = summarize(rows, context.proteins, raw, min_methods_agree())
        summary["dbcan"] = {
            "version": description.tool_version,
            "commit": db.DBCAN_COMMIT,
            "database_release": db.DATABASE_RELEASE,
            "diamond_version": description.parameters.get("diamond_version"),
            "pyhmmer_version": description.parameters.get("pyhmmer_version"),
            "options": db.options(),
            "proteins_searched_now": searched,
            "proteins_from_cache": len(context.proteins) - searched,
            "wall_time_s": round(seconds, 3),
        }
        notes: tuple[str, ...] = ()
        if missing_raw:
            notes = (
                f"{ANNOTATOR}: the raw tables of {missing_raw} cached chunk(s) are gone, so the per-method counts of the summary "
                "leave their proteins out (the rows are complete)",
            )
        context.log(
            f"{ANNOTATOR}: {summary['rows']['gene_rows']} row(s) on {summary['genes_with_row']} of {summary['genes']} gene(s); "
            f"{summary['genes_with'][FAMILY]} with a CAZy family named by at least {summary['min_methods_agree']} methods, "
            f"{summary['genes_with'][CANDIDATE]} with a candidate family (one profile method, a vote of the CAZy consensus), "
            f"{summary['genes_with'][SUBFAMILY]} with a dbCAN-sub subfamily"
        )
        return replace(description, summary=summary, notes=description.notes + notes)


def read_raw(chunk_dirs: Sequence[Path], keys: set[str]) -> tuple[db.CazymeRun, int]:
    """run_dbcan's tables of the scope's proteins from the chunks' own files, and how many chunk directories are gone
    (a cache whose raw files were removed)."""
    hmm: dict[str, list[db.HmmHit]] = {}
    sub: dict[str, list[db.HmmHit]] = {}
    diamond: dict[str, list[db.DiamondHit]] = {}
    overview: dict[str, dict[str, str]] = {}
    missing = 0
    for directory in chunk_dirs:
        if not directory.is_dir():
            missing += 1
            continue
        run = db.read_run(directory)
        for target, found in ((hmm, run.hmm), (sub, run.sub), (diamond, run.diamond), (overview, run.overview)):
            for key, value in found.items():
                if key in keys:
                    target[key] = value
    return db.CazymeRun(hmm=hmm, sub=sub, diamond=diamond, overview=overview, command=[]), missing


def summarize(
    rows: Mapping[str, Sequence[Mapping[str, Any]]],
    proteins: Mapping[str, ProteinInput],
    raw: db.CazymeRun,
    min_methods: int,
) -> dict[str, Any]:
    """``metadata.annotator_summaries.dbcan``: per method the genes it gave a hit and its hits (the rows of its own
    table), the families kept per combination of methods and the candidates (T399) per combination, the names a method gave
    that were not kept, the genes per family, candidate, subfamily and substrate, the genes run_dbcan itself recommends
    (``#ofTools`` >= 2) and the ``sm_overlap`` genes."""

    def tags(key: str) -> tuple[str, ...]:
        return proteins[key].locus_tags if key in proteins else ()

    per_type: dict[str, dict[str, Any]] = {ft: {"gene_rows": 0, "genes": set()} for ft in FEATURE_TYPES}
    genes_with_row: set[str] = set()
    families: dict[str, set[str]] = {}
    candidates: dict[str, set[str]] = {}
    subfamilies: dict[str, set[str]] = {}
    substrates: dict[str, set[str]] = {}
    combinations: dict[str, int] = {}
    candidate_combinations: dict[str, int] = {}
    sm_overlap: set[str] = set()
    gene_rows = 0
    for key, protein_rows_ in rows.items():
        for row in protein_rows_:
            entry = per_type[row["feature_type"]]
            entry["gene_rows"] += len(tags(key))
            entry["genes"].update(tags(key))
            gene_rows += len(tags(key))
            genes_with_row.update(tags(key))
            qualifiers = row.get("qualifiers") or {}
            if row["feature_type"] == FAMILY:
                families.setdefault(row["feature_id"], set()).update(tags(key))
                combination = "+".join(qualifiers.get("methods") or [])
                combinations[combination] = combinations.get(combination, 0) + len(tags(key))
            elif row["feature_type"] == CANDIDATE:
                candidates.setdefault(row["feature_id"], set()).update(tags(key))
                combination = "+".join(qualifiers.get("methods") or [])
                candidate_combinations[combination] = candidate_combinations.get(combination, 0) + len(tags(key))
            else:
                subfamilies.setdefault(row["feature_id"], set()).update(tags(key))
                for substrate in qualifiers.get("substrates") or []:
                    substrates.setdefault(substrate, set()).update(tags(key))
            if qualifiers.get("sm_overlap"):
                sm_overlap.update(tags(key))
    method_genes: dict[str, set[str]] = {m: set() for m in METHOD_ORDER}
    method_hits = {"hmm": 0, "dbcan_sub": 0, "diamond": 0}
    single: dict[str, int] = {m: 0 for m in METHOD_ORDER}
    sub_left_out = 0
    recommended: set[str] = set()
    for key in proteins:
        hmm, sub, diamond = raw.hmm.get(key, []), raw.sub.get(key, []), raw.diamond.get(key, [])
        n = len(tags(key))
        for method, hits in (("hmm", hmm), ("dbcan_sub", sub), ("diamond", diamond)):
            if hits:
                method_genes[method].update(tags(key))
                method_hits[method] += len(hits) * n
        named = method_families(hmm, sub, raw.overview.get(key))
        kept = {f for f in set().union(*named.values()) if sum(f in named[m] for m in METHOD_ORDER) >= min_methods}
        for method in METHOD_ORDER:
            single[method] += sum(1 for f in named[method] - kept) * n
        sub_left_out += sum(1 for h in sub if family_of(h.model) not in kept) * n
        if _upstream(raw.overview.get(key))["upstream_tools"] >= 2:
            recommended.update(tags(key))
    return {
        "genes": len({tag for protein in proteins.values() for tag in protein.locus_tags}),
        "genes_with_row": len(genes_with_row),
        "rows_by_feature_type": {ft: per_type[ft]["gene_rows"] for ft in FEATURE_TYPES},
        "genes_with": {ft: len(per_type[ft]["genes"]) for ft in FEATURE_TYPES},
        "methods": {m: {"genes_with_hit": len(method_genes[m]), "gene_hits": method_hits[m]} for m in METHOD_ORDER},
        "families_by_methods": dict(sorted(combinations.items())),
        "candidates_by_methods": dict(sorted(candidate_combinations.items())),
        "families_named_by_one_method_only": single,
        "dbcan_sub_hits_left_out": sub_left_out,
        "genes_upstream_recommends": len(recommended),
        "families": {f: len(genes) for f, genes in sorted(families.items())},
        "candidates": {f: len(genes) for f, genes in sorted(candidates.items())},
        "subfamilies": {s: len(genes) for s, genes in sorted(subfamilies.items())},
        "substrates": {s: len(genes) for s, genes in sorted(substrates.items())},
        "genes_with_sm_overlap": len(sm_overlap),
        "min_methods_agree": min_methods,
        "agreement_rule": AGREEMENT_RULE,
        "candidate_rule": CANDIDATE_RULE,
        "level_hint": LEVEL_HINT,
        "candidate_level_hint": CANDIDATE_LEVEL_HINT,
        "rows": {"gene_rows": gene_rows, "genes": len(genes_with_row)},
    }


# --------------------------------------------------------------------------------------------------------------------
# The standalone command (`funsuite cazy`)

#: The table `funsuite cazy` writes: one line per protein, the query first.
STANDALONE_TABLE = "cazy.tsv"
STANDALONE_RECORD = "cazy.json"
STANDALONE_COLUMNS: tuple[str, ...] = (
    "query",
    "locus_tags",
    "bgc_ids",
    "cazy_families",
    "cazy_family_candidates",
    "dbcan_subfamilies",
    "substrates",
    "ec",
    "hmm",
    "dbcan_sub",
    "diamond",
    "methods_by_family",
    "upstream_tools",
    "upstream_recommendation",
    "sm_overlap",
)


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, tuple)):
        return ";".join(str(item) for item in value)
    return str(value).replace("\t", " ").replace("\n", " ")


def run_cazy(
    proteins: Sequence[tuple[str, str]],
    out_dir: Path,
    threads: int,
    limit: Any,
    identities: Mapping[str, tuple[Sequence[str], Sequence[str]]] | None = None,
) -> dict[str, Any]:
    """``funsuite cazy``: run run_dbcan on ``proteins`` and write :data:`STANDALONE_TABLE`, :data:`STANDALONE_RECORD` and
    run_dbcan's own tables (``raw/``) in ``out_dir``. The values are the annotator's rows. ``identities`` maps a query (a
    sequence key) to its locus tags and BGC ids, for a sample's BGC proteins. Returns the record."""
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = out_dir / "raw"
    if raw.exists():
        shutil.rmtree(raw)
    problem = db.env_problem()
    if problem:
        raise db.DbcanError(problem)
    bin_dir = db.dbcan_env_bin()
    assert bin_dir is not None
    version = db.dbcan_version(bin_dir, limit)
    dmnd = db.diamond_version(bin_dir, limit)
    root = db.dbcan_root()
    started = time.monotonic()
    run = db.run_cazyme_annotation(list(proteins), raw, threads, limit, root)
    seconds = round(time.monotonic() - started, 3)
    lengths = {name: len(sequence.rstrip("*")) for name, sequence in proteins}
    minimum = min_methods_agree()
    rows = rows_from_run(run, lengths, version, db.DATABASE_RELEASE, minimum)
    lines = ["\t".join(STANDALONE_COLUMNS)]
    counts = {ft: 0 for ft in FEATURE_TYPES}
    with_family = 0
    for query, _sequence in proteins:
        tags, bgcs = (identities or {}).get(query, ((), ()))
        query_rows = rows.get(query, [])
        for row in query_rows:
            counts[row["feature_type"]] += 1
        family_rows = [r for r in query_rows if r["feature_type"] == FAMILY]
        candidate_rows = [r for r in query_rows if r["feature_type"] == CANDIDATE]
        sub_rows = [r for r in query_rows if r["feature_type"] == SUBFAMILY]
        with_family += bool(family_rows)
        upstream = _upstream(run.overview.get(query))
        values = {
            "query": query,
            "locus_tags": list(tags),
            "bgc_ids": list(bgcs),
            "cazy_families": [r["feature_id"] for r in family_rows],
            "cazy_family_candidates": [f"{r['feature_id']}:{'+'.join(r['qualifiers']['methods'])}" for r in candidate_rows],
            "dbcan_subfamilies": [r["feature_id"] for r in sub_rows],
            "substrates": sorted({s for r in sub_rows for s in r["qualifiers"]["substrates"]}),
            "ec": sorted({e["ec"] for r in sub_rows for e in r["qualifiers"]["ec"]}),
            "hmm": [f"{h.model}({h.q_start}-{h.q_end})" for h in run.hmm.get(query, [])],
            "dbcan_sub": [f"{h.model}({h.q_start}-{h.q_end})" for h in run.sub.get(query, [])],
            "diamond": diamond_names(run.overview.get(query)),
            "methods_by_family": [f"{r['feature_id']}:{'+'.join(r['qualifiers']['methods'])}" for r in family_rows],
            "upstream_tools": upstream["upstream_tools"],
            "upstream_recommendation": upstream["upstream_recommendation"],
            "sm_overlap": any(r["qualifiers"].get("sm_overlap") for r in family_rows),
        }
        lines.append("\t".join(_cell(values[column]) for column in STANDALONE_COLUMNS))
    (out_dir / STANDALONE_TABLE).write_text("\n".join(lines) + "\n", encoding="utf-8")
    record = {
        "tool": db.TOOL_NAME,
        "tool_version": version,
        "method": upstream_method(db.METHOD_TOOL, version),
        "commit": db.DBCAN_COMMIT,
        "diamond_version": dmnd,
        "database_release": db.DATABASE_RELEASE,
        "databases": {name: {**db.DATABASE_IDENTITY[name], "sha256": db.DATA_FILES[name][1]} for name in db.DATA_FILES},
        "options": db.options(),
        "min_methods_agree": minimum,
        "agreement_rule": AGREEMENT_RULE,
        "candidate_rule": CANDIDATE_RULE,
        "command": run.command,
        "queries": len(proteins),
        "queries_with_hit": sum(1 for query, _ in proteins if query in run.overview),
        "queries_with_family": with_family,
        "queries_with_candidate": sum(1 for query, _ in proteins if any(r["feature_type"] == CANDIDATE for r in rows.get(query, []))),
        "values_by_feature_type": counts,
        "wall_time_s": seconds,
        "table": STANDALONE_TABLE,
    }
    (out_dir / STANDALONE_RECORD).write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return record
