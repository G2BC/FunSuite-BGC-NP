"""BGC Annotate: structural neighbours with Baktfold, ProstT5 and Foldseek (T287 split (b), gate G4 decided by the user on 2026-11-12; spec ``docs/bgc_annotate.md`` §34).

The opt-in annotator ``structure_search`` predicts the 3Di structure string of each protein of the scope that is 100 residues or longer with ProstT5 **on the CPU** and searches it with Foldseek against
Baktfold's four databases (Swiss-Prot, AFDBClusters, PDB, CATH), through the functions of split (a) (:func:`funsuite_bgc_np.baktfold.run_baktfold`: ``baktfold proteins-predict --cpu`` and
``baktfold proteins-compare --keep-tmp-files``, offline). It is a search for the neighbours of a protein whose sequence methods found none: a protein with a *label* from the rule of
:mod:`.structure_label` gets one ``structure_hit`` row per winning hit.

**What a label claims, and what it does not.** A row is ``structural_similarity`` evidence at level ``E4`` (policy P2 caps it there): the superfamily units (Pfam clan, CATH, SCOP, InterPro
homologous superfamily) and the family units (Pfam family, InterPro Family, Domain or Repeat entry) of the best informative hit. It gives a protein class (only through the class map's own
Pfam and InterPro identifiers, and only for a gene that has no sequence class) and a name (rung ``N6d`` of policy P18), **never a role, a reaction class or an EC number**. Since T785 the row also
carries ``target_name``, the name Baktfold's own pinned database (``baktfold.db``) gives the target, read offline: reconciliation's review flag ``structure_te_like`` (:mod:`.structure_te_like`) reads it, and
nothing else does (the name rung reads the units). The numbers were chosen
and measured by the study that gate G4 rests on (``resources/structure_search/label_calibration.json``; a test keeps the record equal to ``TOOL_DEFAULTS["structure_search"]``).

**What is cached and what is read again.** The hits Foldseek wrote (``compare/foldseek_results_*.tsv`` at E <= 1e-3, every hit up to 1000 per query) and the 3Di confidences are kept in
``raw/structure_search/<chunk>/``; the rows are made from those files (:meth:`StructureSearch.reread`), so a new constant, a new rule, a new release of the label tables or a changed Gene
Prediction flag (``reading_parameters``) re-reads every chunk in seconds and runs neither ProstT5 nor Foldseek. A chunk is the whole sample for a Starship: the 52 database files cost a fixed
50 s to load on every ``proteins-compare``.

**Scope.** ``all`` (the default) searches every protein of 100 residues or more; ``dark`` only the proteins the ``domain`` rows of ``interproscan_ingest`` in the same step run leave unnamed
(:func:`.structure_label.names_a_protein`). Whether a protein is searched is its *digest* (``AnnotatorDescription.protein_digests``): the scope is not in the cache key, a protein searched
under either scope is served under both, and a protein that this scope does not search is cached as not searched and searched when a scope that includes it asks. Every protein not
searched is counted in the summary with its reason.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
import threading
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from .. import baktfold as _baktfold
from .. import baktfold_labels as _labels
from ..annotation_contract import vocabulary
from ..consolidation.models import AnnotationDatabase, heuristic_method
from ..defaults import TOOL_DEFAULTS
from . import structure_label as sl
from .annotator import (
    Annotator,
    AnnotatorContext,
    AnnotatorDescription,
    ProteinInput,
    RowsBySubject,
    register_annotator,
)

ANNOTATOR = "structure_search"
STRUCTURE_HIT = "structure_hit"
TOOL = _baktfold.BAKTFOLD_TOOL
#: The version of the row rules below: in the reading key, so a change makes the runner read every cached chunk's hit tables again.
ROWS_VERSION = "2"  # 2 (T785): each row also carries `target_name`, the name Baktfold's own database gives the winning hit's target (read offline from baktfold.db)
LEVEL_HINT = "E4"
LABEL_METHOD = heuristic_method(sl.LABEL_METHOD_NAME)
TARGET_UNITS_METHOD = _labels.METHOD
#: The InterProScan annotator whose rows decide which proteins are dark, and the scopes (``TOOL_DEFAULTS["structure_search"]["scopes"]``).
DARK_SOURCE = "interproscan_ingest"
SCOPES: tuple[str, ...] = tuple(TOOL_DEFAULTS["structure_search"]["scopes"])
DEFAULT_SCOPE: str = TOOL_DEFAULTS["structure_search"]["scope"]
#: The options key a caller passes the scope under (``run_bgc_annotate(annotator_options={"structure_search": {"scope": "dark"}})``).
SCOPE_OPTION = "scope"
#: Why a protein is not searched.
BELOW_FLOOR = "below_length_floor"
NOT_DARK = "not_dark"
REASON_WORDS = {
    BELOW_FLOOR: "it is shorter than the length floor",
    NOT_DARK: "an InterProScan domain of the same run already names it (scope dark)",
}
RUN_RECORD = "structure_search_run.json"
CONFIDENCE_FILE = "predict/baktfold_prostT5_3di_mean_probabilities.csv"
THREE_DI_FILE = "predict/baktfold_3di.fasta"
#: What a chunk keeps of Baktfold's output: the hit tables, the 3Di strings and their confidences, the console logs (the rest is Baktfold's database copies and per-residue probabilities).
KEPT_FILES: tuple[str, ...] = (
    *(f"compare/{name}" for name in _baktfold.HIT_FILES.values()),
    CONFIDENCE_FILE,
    THREE_DI_FILE,
    "predict.console.log",
    "compare.console.log",
    "input.faa",
)


class StructureSearchError(RuntimeError):
    """The structure search could not be set up or read."""


def settings() -> sl.Settings:
    return sl.Settings.from_defaults(TOOL_DEFAULTS["structure_search"])


def scope_problem(scope: str, annotator_names: Sequence[str] | None) -> str | None:
    """Why ``scope`` cannot be used with the annotators ``annotator_names`` (``None``: the default list), else ``None``: an unknown scope, or ``dark`` without ``interproscan_ingest`` (whose
    ``domain`` rows decide which proteins are dark). The CLI, the web job and the Snakemake parse call it, so the three paths refuse the same."""
    if scope not in SCOPES:
        return f"the structure search scope {scope!r} is not one of {', '.join(SCOPES)}"
    if scope == "dark":
        from .annotator import default_annotator_names

        names = default_annotator_names() if annotator_names is None else list(annotator_names)
        if DARK_SOURCE not in names:
            return f"the structure search scope 'dark' reads the InterProScan rows of the same run to know which proteins are dark, so it needs the annotator {DARK_SOURCE} in the list"
    return None


def scope_of(options: Mapping[str, Any]) -> str:
    scope = str(options.get(SCOPE_OPTION) or DEFAULT_SCOPE)
    if scope not in SCOPES:
        raise StructureSearchError(f"the structure search scope {scope!r} is not one of {', '.join(SCOPES)}")
    return scope


def _evidence_class() -> str:
    return next(e.evidence_class for e in vocabulary().feature_types[STRUCTURE_HIT].emitters if e.annotator == ANNOTATOR)


# ---------------------------------------------------------------------------------------------
# Which proteins are searched
# ---------------------------------------------------------------------------------------------


def selection(proteins: Mapping[str, ProteinInput], scope: str, rows: Mapping[str, Mapping[str, Sequence[Mapping[str, Any]]]], rules: sl.Settings) -> dict[str, str | None]:
    """For each protein of the scope ``None`` (searched) or the reason it is not: :data:`BELOW_FLOOR` (shorter than ``min_protein_length``) or, under ``dark``, :data:`NOT_DARK` (a ``domain`` row of
    ``interproscan_ingest`` names it, :func:`.structure_label.names_a_protein`). ``rows`` are the rows handed to the annotator by annotator and sequence key."""
    interproscan = rows.get(DARK_SOURCE)
    if scope == "dark" and interproscan is None:
        raise StructureSearchError(
            f"the scope 'dark' needs the rows of {DARK_SOURCE} in the same BGC Annotate run, and none was handed over: list {DARK_SOURCE} and let it finish (nothing is read from an earlier run)"
        )
    chosen: dict[str, str | None] = {}
    for key, protein in proteins.items():
        if len(protein.translation) < rules.min_protein_length:
            chosen[key] = BELOW_FLOOR
        elif scope == "dark" and sl.names_a_protein(interproscan.get(key, ())):  # type: ignore[union-attr]
            chosen[key] = NOT_DARK
        else:
            chosen[key] = None
    return chosen


def digests_of(chosen: Mapping[str, str | None]) -> dict[str, str]:
    """A protein's digest: ``search`` or ``skip``. A cached protein is served only while its digest is the current one, so a protein cached as not searched is searched when a scope (or a floor) now
    includes it, and one searched under another scope is searched again if this scope drops it and then includes it; one searched is served under every scope that searches it."""
    return {key: ("skip" if reason else "search") for key, reason in chosen.items()}


def flags_digest(proteins: Mapping[str, ProteinInput], flags: Mapping[str, tuple[str, ...] | None]) -> str:
    """The sha256 of the Gene Prediction flags of the genes of the scope (sorted by locus tag; ``null`` for a gene whose flags are not recorded): in the reading key, so a changed flag re-reads
    the chunks."""
    tags = sorted({tag for protein in proteins.values() for tag in protein.locus_tags})
    text = json.dumps([[tag, None if flags.get(tag) is None else sorted(flags[tag] or ())] for tag in tags], separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def weak_state(tags: Sequence[str], flags: Mapping[str, tuple[str, ...] | None]) -> tuple[bool | None, list[str]]:
    """The T783 flag of the genes that carry one protein: ``(True, flagged tags)`` when any of them is flagged ``weak_gene_model``, ``(False, [])`` when their flags are recorded and none is,
    ``(None, [])`` when the flags of all of them are not recorded."""
    recorded = [tag for tag in tags if flags.get(tag) is not None]
    if not recorded:
        return None, []
    flagged = [tag for tag in recorded if _WEAK in (flags.get(tag) or ())]
    return (True, flagged) if flagged else (False, [])


_WEAK = "weak_gene_model"


# ---------------------------------------------------------------------------------------------
# Reading the kept tables into rows
# ---------------------------------------------------------------------------------------------


def read_confidences(raw_dir: Path) -> dict[str, float]:
    """ProstT5's mean per-residue confidence of each protein (Baktfold's ``..._mean_probabilities.csv``: ``id,percent``); ``{}`` when the file is not there."""
    path = raw_dir / CONFIDENCE_FILE
    if not path.is_file():
        return {}
    found: dict[str, float] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        cells = line.strip().split(",")
        if len(cells) >= 2:
            try:
                found[cells[0]] = float(cells[1])
            except ValueError:
                continue
    return found


def read_hits(raw_dir: Path, keys: Sequence[str], rules: sl.Settings) -> dict[str, list[sl.Hit]]:
    """The hits of ``keys`` from the tables a chunk kept, trimmed per query and database (:func:`.structure_label.trim`)."""
    order = {key: index for index, key in enumerate(keys)}
    kept: dict[str, list[sl.Hit]] = {}
    for db_index, database in enumerate(rules.databases):
        path = raw_dir / "compare" / _baktfold.HIT_FILES[database]
        if not path.is_file():
            continue
        per_query: dict[str, list[sl.Hit]] = {}
        for cells in _baktfold.read_hit_table(path, order):
            per_query.setdefault(cells[0], []).append(sl.hit_from_row(database, db_index, cells))
        for query, hits in per_query.items():
            kept.setdefault(query, []).extend(sl.trim(hits, rules))
    return kept


def load_labels(targets: set[tuple[str, str]]) -> tuple[dict[tuple[str, str], frozenset[sl.Unit]], dict[str, _labels.UnitInfo], dict[str, str]]:
    """The units of the targets, the table of unit names and the type of each InterPro entry (``Family``, ``Domain`` ...), from the installed label tables, offline (a test replaces this)."""
    labelled = _labels.label_targets(targets)
    return {key: label.units for key, label in labelled.items()}, _labels.load_unit_info(), _labels.load_entry_types()


def load_target_names(targets: set[tuple[str, str]]) -> dict[tuple[str, str], str]:
    """The name Baktfold's database (``baktfold.db``, pinned) gives each target of the winning hits, offline (a test replaces this). A target the database has no name for is absent."""
    return _labels.target_names(targets)


def picks_of(
    hits: Mapping[str, Sequence[sl.Hit]],
    keys: Sequence[str],
    rules: sl.Settings,
    labels: Mapping[tuple[str, str], frozenset[sl.Unit]],
    info: Mapping[str, _labels.UnitInfo],
) -> dict[str, dict[str, sl.Pick | None]]:
    """The two picks (superfamily, family) of each protein of ``keys``."""
    found: dict[str, dict[str, sl.Pick | None]] = {}
    for key in keys:
        arranged = sl.arrange([sl.with_units(h, labels.get((h.database, h.target), frozenset()), info) for h in hits.get(key, ())], rules)
        found[key] = {level: sl.pick(arranged, level, rules) for level in sl.LEVELS}
    return found


def target_accession(database: str, target: str) -> str | None:
    return _labels.target_accession(database, target)


def hit_rows(
    picks: Mapping[str, sl.Pick | None],
    info: Mapping[str, _labels.UnitInfo],
    entry_types: Mapping[str, str],
    *,
    version: str,
    confidence: float | None,
    weak: bool | None,
    weak_genes: Sequence[str],
    rules: sl.Settings,
    target_names: Mapping[tuple[str, str], str] | None = None,
) -> list[dict[str, Any]]:
    """The ``structure_hit`` rows of one protein: one for each distinct winning hit of the two picks (the superfamily pick's and the family pick's hit are one row when they are the same hit). A row
    carries the units its pick(s) transferred, with their names, the name of the target (``target_names``, T785) and the numbers of the hit."""
    by_hit: dict[tuple[str, str], list[sl.Pick]] = {}
    for level in sl.LEVELS:
        found = picks.get(level)
        if found is not None:
            by_hit.setdefault((found.hit.database, found.hit.target), []).append(found)
    rows: list[dict[str, Any]] = []
    for (database, target), found in sorted(by_hit.items(), key=lambda item: (-item[1][0].hit.bits, item[0])):
        hit = found[0].hit
        levels = {pick.level: pick for pick in found}
        families = levels["family"].units if "family" in levels else ()
        superfamilies = levels["superfamily"].units if "superfamily" in levels else ()
        names = {sl.unit_text(unit): name for unit in (*families, *superfamilies) if (name := sl.unit_name(unit, info))}
        kinds = {sl.unit_text(unit): entry_types[unit[1]] for unit in (*families, *superfamilies) if unit[0] in ("ipf", "isf") and unit[1] in entry_types}
        label = "; ".join(list(dict.fromkeys(names[sl.unit_text(unit)] for unit in (*families, *superfamilies) if sl.unit_text(unit) in names))[:3])
        guard = {
            "identity_floor": rules.guard_identity,
            "bits_floor": rules.guard_bits,
            "applies": hit.identity < rules.guard_identity,
            "passed": True,
        }
        qualifiers: dict[str, Any] = {
            "database": database,
            "target": target,
            "target_accession": target_accession(database, target),
            "target_name": (target_names or {}).get((database, target)),
            "label_levels": [level for level in sl.LEVELS if level in levels],
            "superfamily_units": [sl.unit_text(unit) for unit in superfamilies],
            "family_units": [sl.unit_text(unit) for unit in families],
            "unit_names": names,
            "unit_kinds": kinds,
            "query_length": hit.q_length,
            "target_length": hit.t_length,
            "target_start": hit.t_start,
            "target_end": hit.t_end,
            "identity_guard": guard,
            "prostt5_mean_confidence": confidence,
            "weak_gene_model": weak,
            "label_rule": LABEL_METHOD,
            "label_rule_version": sl.RULE_VERSION,
            "label_units_method": TARGET_UNITS_METHOD,
        }
        if weak_genes:
            qualifiers["genes_weak_gene_model"] = list(weak_genes)
        rows.append(
            {
                "tool": TOOL,
                "tool_version": version,
                "db_name": f"baktfold_{database}",
                "db_version": _baktfold.DATABASE_VERSION,
                "method": _baktfold.baktfold_method(),
                "feature_type": STRUCTURE_HIT,
                "feature_id": f"{database}:{target}",
                "feature_label": label or None,
                "q_start": hit.q_start,
                "q_end": hit.q_end,
                "score": hit.bits,
                "score_kind": "bitscore",
                "evalue": hit.evalue,
                "identity": round(hit.identity, 6),
                "q_coverage": round(min(1.0, hit.q_coverage), 6),
                "t_coverage": round(min(1.0, hit.t_coverage), 6),
                "evidence_class": _evidence_class(),
                "level_hint": LEVEL_HINT,
                "qualifiers": qualifiers,
            }
        )
    return rows


# ---------------------------------------------------------------------------------------------
# The annotator
# ---------------------------------------------------------------------------------------------


def label_table_record() -> dict[str, Any]:
    """The identity of the label tables a run reads: their rule version and the content hashes their manifest records."""
    manifest = _labels.read_manifest(_labels.labels_root()) or {}
    outputs = manifest.get("outputs") or {}
    return {
        "rule_version": manifest.get("rule_version"),
        "interpro": manifest.get("interpro_release"),
        "pfam": manifest.get("pfam_release"),
        "target_units_sha256": (outputs.get(_labels.TARGET_UNITS_FILE) or {}).get("content_sha256"),
        "units_sha256": (outputs.get(_labels.UNITS_FILE) or {}).get("content_sha256"),
        #: the pinned baktfold.db the target names are read from (T785)
        "target_names_source_sha256": _labels.baktfold_db_pin().sha256,
    }


def reading_settings() -> dict[str, Any]:
    """The numbers of the label rule that decide how the kept tables are read (every key of ``TOOL_DEFAULTS["structure_search"]`` but the scope and the length floor, which decide WHICH proteins are searched)."""
    return {key: value for key, value in TOOL_DEFAULTS["structure_search"].items() if key not in ("scope", "scopes", "min_protein_length")}


@dataclass
class _Run:
    """What this process searched (the summary's account of the run)."""

    chunks: int = 0
    proteins: int = 0
    residues: int = 0
    predict_s: float = 0.0
    compare_s: float = 0.0
    wall_s: float = 0.0


@register_annotator
class StructureSearch(Annotator):
    """``structure_search`` (T287 split (b), opt-in): Baktfold 0.4.0 (ProstT5 on the CPU, Foldseek 10.941cd33) against Swiss-Prot, AFDBClusters, PDB and CATH."""

    name = ANNOTATOR
    tool = TOOL
    #: The Baktfold database, ProstT5 and the helper environment (`funsuite setup --tools baktfold`), and the label tables (`funsuite setup --tools baktfold_labels`, which requires the first).
    required_tools = (_baktfold.TOOL, _labels.TOOL)
    reads_rows = (DARK_SOURCE,)
    #: One chunk for a Starship: the 52 database files cost 50 s to load on every `proteins-compare`, whatever the number of queries.
    chunk_size = 1000
    cpus_per_chunk = None

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._version = ""
        self._scope = DEFAULT_SCOPE
        self._chosen: dict[str, str | None] = {}
        self._run = _Run()
        self._flags: Mapping[str, tuple[str, ...] | None] = {}

    # ---- the run record
    def describe(self, context: AnnotatorContext) -> AnnotatorDescription:
        health = _baktfold.check_baktfold_health()
        if not health["ready"]:
            raise StructureSearchError("Baktfold is not ready: " + " | ".join(health["errors"]))
        problems = _labels.asset_problems()
        if problems:
            raise StructureSearchError(problems[0])
        rules = settings()
        scope = scope_of(context.options)
        chosen = selection(context.proteins, scope, context.rows, rules)
        versions = _baktfold.installed_versions()
        manifest = _baktfold.read_manifest(_baktfold.baktfold_root()) or {}
        with self._lock:
            self._version = _baktfold.BAKTFOLD_VERSION
            self._scope, self._chosen, self._run = scope, chosen, _Run()
            self._flags = dict(context.gene_prediction_flags)
        searched = sum(1 for reason in chosen.values() if reason is None)
        context.log(
            f"{ANNOTATOR}: Baktfold {_baktfold.BAKTFOLD_VERSION} (ProstT5 on the CPU, Foldseek {versions.get('foldseek')}) against Swiss-Prot, AFDBClusters, PDB and CATH; scope {scope}: "
            f"{searched} of {len(chosen)} protein(s) to search"
        )
        return AnnotatorDescription(
            tool_version=_baktfold.BAKTFOLD_VERSION,
            version_source="live",
            databases=(
                AnnotationDatabase(
                    name="Baktfold database (Swiss-Prot, AFDBClusters, PDB, CATH)",
                    version=_baktfold.DATABASE_VERSION,
                    sha256=manifest.get("files_table_sha256"),
                    version_source="pinned",
                ),
                AnnotationDatabase(
                    name=f"ProstT5 ({_baktfold.PROSTT5_MODEL})",
                    version=_baktfold.PROSTT5_COMMIT,
                    sha256=next((pin.sha256 for pin in _baktfold.prostt5_pins().values() if pin.upstream_name == "pytorch_model.bin"), None),
                    version_source="pinned",
                ),
            ),
            parameters={
                "baktfold_options": _baktfold.options(),
                "versions": {key: versions.get(key) for key in sorted(versions)},
                "device": "cpu",
            },
            # What decides only how the kept hit tables are read into rows: a change re-reads the chunks, the tools not run.
            reading_parameters={
                "rows_version": ROWS_VERSION,
                "label_rule_version": sl.RULE_VERSION,
                "settings": reading_settings(),
                "label_tables": label_table_record(),
                "gene_prediction_flags_sha256": flags_digest(context.proteins, context.gene_prediction_flags),
                "vocabulary_version": vocabulary().version,
            },
            protein_digests=digests_of(chosen),
            command=("baktfold proteins-predict --cpu", "baktfold proteins-compare --keep-tmp-files"),
        )

    # ---- the tool run
    def _selected(self, proteins: Sequence[ProteinInput]) -> list[ProteinInput]:
        with self._lock:
            chosen = self._chosen
        return [protein for protein in proteins if chosen.get(protein.seq_key) is None and protein.seq_key in chosen]

    def annotate(self, proteins: Sequence[ProteinInput], workdir: Path, context: AnnotatorContext) -> RowsBySubject:
        with self._lock:
            version = self._version
        assert version, "annotate() before describe()"
        selected = self._selected(proteins)
        record: dict[str, Any] = {"searched": [p.seq_key for p in selected], "not_searched": [p.seq_key for p in proteins if p not in selected]}
        started = time.monotonic()
        if selected:
            run = _baktfold.run_baktfold([(p.seq_key, p.translation) for p in selected], workdir, context.limit, threads=context.cpus)
            record.update(
                versions=_baktfold.installed_versions(),
                device=run.device,
                residues=run.residues,
                seconds=run.seconds,
                commands=run.commands,
                queries=run.queries,
            )
            _prune(workdir)
            with self._lock:
                self._run.chunks += 1
                self._run.proteins += len(selected)
                self._run.residues += run.residues
                self._run.predict_s += run.seconds.get("proteins-predict", 0.0)
                self._run.compare_s += run.seconds.get("proteins-compare", 0.0)
                self._run.wall_s += time.monotonic() - started
        (workdir / RUN_RECORD).write_text(json.dumps(record, indent=1, sort_keys=True, default=str) + "\n", encoding="utf-8")
        return self._rows(proteins, workdir, context)

    def reread(self, proteins: Sequence[ProteinInput], raw_dir: Path, context: AnnotatorContext) -> RowsBySubject:
        """The rows of ``proteins`` made again from the tables a chunk kept (the 3Di confidences and the Foldseek hits), by the reading ``describe`` states; Baktfold is not run."""
        with self._lock:
            version = self._version
        assert version, "reread() before describe()"
        if not (raw_dir / RUN_RECORD).is_file():
            raise StructureSearchError(f"{raw_dir} holds no {RUN_RECORD}: it is not a chunk of this annotator")
        return self._rows(proteins, raw_dir, context)

    def _rows(self, proteins: Sequence[ProteinInput], raw_dir: Path, context: AnnotatorContext) -> RowsBySubject:
        with self._lock:
            version, chosen, flags = self._version, self._chosen, self._flags
        rules = settings()
        keys = [p.seq_key for p in proteins if chosen.get(p.seq_key) is None and p.seq_key in chosen]
        rows: dict[str, list[dict[str, Any]]] = {p.seq_key: [] for p in proteins}
        if not keys:
            return rows
        hits = read_hits(raw_dir, keys, rules)
        targets = {(h.database, h.target) for found in hits.values() for h in found}
        labels, info, entry_types = load_labels(targets)
        picks = picks_of(hits, keys, rules, labels, info)
        won = {(pick.hit.database, pick.hit.target) for per_level in picks.values() for pick in per_level.values() if pick is not None}
        target_names = load_target_names(won)
        confidence = read_confidences(raw_dir)
        by_key = {p.seq_key: p for p in proteins}
        for key in keys:
            weak, weak_genes = weak_state(by_key[key].locus_tags, flags)
            rows[key] = hit_rows(picks[key], info, entry_types, version=version, confidence=confidence.get(key), weak=weak, weak_genes=weak_genes, rules=rules, target_names=target_names)
        return rows

    # ---- the account of the run
    def finish(self, description: AnnotatorDescription, rows: Mapping[str, Sequence[Mapping[str, Any]]], context: AnnotatorContext) -> AnnotatorDescription:
        with self._lock:
            chosen, scope, run, flags = dict(self._chosen), self._scope, self._run, dict(self._flags)
        summary = summarize(rows, context.proteins, chosen, scope, flags)
        summary["baktfold"] = {
            "version": description.tool_version,
            "database_release": _baktfold.DATABASE_VERSION,
            "device": "cpu",
            "chunks_run_now": run.chunks,
            "proteins_searched_now": run.proteins,
            "proteins_from_cache": summary["proteins"]["searched"] - run.proteins,
            "residues_now": run.residues,
            "prostt5_seconds_now": round(run.predict_s, 3),
            "foldseek_seconds_now": round(run.compare_s, 3),
            "wall_time_s": round(run.wall_s, 3),
        }
        summary["settings"] = reading_settings()
        summary["label_tables"] = description.reading_parameters.get("label_tables")
        context.log(
            f"{ANNOTATOR}: {summary['proteins']['searched']} protein(s) searched, {summary['labelled']['proteins']} labelled "
            f"({summary['labelled']['genes']} gene(s)); not searched: {summary['proteins']['not_searched']}"
        )
        return replace(description, summary=summary)


def _prune(workdir: Path) -> None:
    """Keep of Baktfold's output only :data:`KEPT_FILES`: its database copies, query database and per-residue probabilities are large and nothing reads them. Foldseek's temporary directory holds a
    symbolic link (``temp_db/latest``) to a directory it also holds: the walk never follows a link, and removes it."""
    keep = {workdir / name for name in KEPT_FILES}
    for root, dirs, files in os.walk(workdir, topdown=False, followlinks=False):
        for name in (*files, *dirs):
            path = Path(root) / name
            if path.is_symlink():
                path.unlink()
            elif path.is_file() and path not in keep:
                path.unlink()
            elif path.is_dir():
                with contextlib.suppress(OSError):
                    path.rmdir()  # only an empty directory goes: one that still holds a kept file stays
    shutil.rmtree(workdir / "scratch", ignore_errors=True)


def _genes(keys: Sequence[str], proteins: Mapping[str, ProteinInput]) -> set[str]:
    return {tag for key in keys if key in proteins for tag in proteins[key].locus_tags}


def summarize(
    rows: Mapping[str, Sequence[Mapping[str, Any]]],
    proteins: Mapping[str, ProteinInput],
    chosen: Mapping[str, str | None],
    scope: str,
    flags: Mapping[str, tuple[str, ...] | None],
) -> dict[str, Any]:
    """``metadata.annotator_summaries.structure_search``: the scope, the proteins and genes searched and not searched (each reason counted), the proteins and genes labelled (at each level, by the
    database of the winning hit), and the Gene Prediction flag ``weak_gene_model`` over the searched and the labelled genes."""
    searched = [key for key in proteins if chosen.get(key) is None]
    reasons: dict[str, list[str]] = {}
    for key in proteins:
        if chosen.get(key) is not None:
            reasons.setdefault(str(chosen[key]), []).append(key)
    labelled = [key for key in searched if rows.get(key)]
    levels = {level: [key for key in labelled if any(level in (row.get("qualifiers") or {}).get("label_levels", ()) for row in rows[key])] for level in sl.LEVELS}
    by_database: dict[str, int] = {}
    for key in labelled:
        for database in {str((row.get("qualifiers") or {}).get("database")) for row in rows[key]}:
            by_database[database] = by_database.get(database, 0) + 1

    def weak_counts(keys: Sequence[str]) -> dict[str, int]:
        flagged = unflagged = unrecorded = 0
        for tag in _genes(keys, proteins):
            if flags.get(tag) is None:
                unrecorded += 1
            elif _WEAK in (flags.get(tag) or ()):
                flagged += 1
            else:
                unflagged += 1
        return {"weak_gene_model": flagged, "not_weak_gene_model": unflagged, "not_recorded": unrecorded}

    return {
        "scope": scope,
        "proteins": {
            "in_scope": len(proteins),
            "searched": len(searched),
            "not_searched": {reason: len(keys) for reason, keys in sorted(reasons.items())},
            "min_length": TOOL_DEFAULTS["structure_search"]["min_protein_length"],
        },
        "genes": {
            "in_scope": len(_genes(list(proteins), proteins)),
            "searched": len(_genes(searched, proteins)),
            "not_searched": {reason: len(_genes(keys, proteins)) for reason, keys in sorted(reasons.items())},
        },
        "labelled": {
            "proteins": len(labelled),
            "genes": len(_genes(labelled, proteins)),
            "superfamily_proteins": len(levels["superfamily"]),
            "family_proteins": len(levels["family"]),
            "by_database": dict(sorted(by_database.items())),
        },
        "weak_gene_model": {"searched_genes": weak_counts(searched), "labelled_genes": weak_counts(labelled)},
        "level_hint": LEVEL_HINT,
        "rows": {"gene_rows": sum(len(proteins[key].locus_tags) * len(rows[key]) for key in labelled if key in proteins), "proteins": len(labelled)},
    }
