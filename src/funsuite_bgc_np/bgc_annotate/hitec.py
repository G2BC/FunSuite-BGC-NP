"""BGC Annotate (Step 2): EC numbers predicted by HIT-EC 2.0.0 (T471; spec ``docs/bgc_annotate.md`` §3, §4.1, §5, §8, §9
and §26, "The EC-predictor annotator"; board decision 58, the user's answer U2).

The annotator ``ec_predictor_hitec`` scores every protein of the consolidated BGCs (spec §1; decision 41: the BGC proteins of
every BGC Mining tool) with HIT-EC (Dumontet et al., *Nat. Commun.* 17:1146, 2026), the hierarchical transformer whose released
weights ``funsuite setup --tools hitec`` installs (:mod:`funsuite_bgc_np.hitec`) and which :mod:`funsuite_bgc_np.hitec_driver`
runs in ``funsuite-hitec``: one sigmoid per EC class at each of the four levels of the EC hierarchy, on a CPU, with no embedding
model and no structure. It is the ML voter of the EC consensus (the first member of its family: CLEAN and DeepECtransformer are
later cards): a model that abstains below its threshold and that independent benchmarks (EC-Bench, EnzymARC) find less reliable
than its own paper does, so it **only votes** and sets no level, no role and no class (the policies' ``never_informs_level``).

**The rule.** The rule is upstream's: ``Demo.ipynb`` takes as candidates the level-4 classes whose sigmoid is strictly above
0.4 (``TOOL_DEFAULTS["bgc_annotate"]["hitec_min_probability"]``). A protein with such a class gets one ``ec_prediction`` row
for each (``feature_id`` ``EC:3.2.1.4``: a **complete** EC, ``depth`` 4). A protein with none gets, from the deepest level that
has a class above the threshold, a **partial** EC (``EC:3.2.1.-``, ``EC:3.2.-.-``, ``EC:3.-.-.-``: ``depth`` 3 to 1), a rule of
FunSuite's (``funsuite-heuristic:hitec-partial-ec`` in the row's qualifiers; the rows' ``method`` is upstream's for the model's
number); a protein with no class above the threshold at any level abstains and has no row ("searched, no hit"). A protein that
does not fit the model's 1,024 positions (more than 1,023 residues) is scored in windows and each class keeps its maximum
probability (``funsuite-heuristic:hitec-windowing``: the row's ``windowed``, ``n_windows`` and ``windowing_method``).

**The row.** ``method`` ``upstream:hit-ec@2.0.0`` (the probability is the model's), evidence class ``ml_prediction``, level hint
``E4`` (spec §5: an ML prediction is at most E4, P3), ``score`` the class's probability (``score_kind`` ``probability``), and
in the qualifiers the probability of each ancestor class down to the row's own (``level_probabilities``), the threshold and its
rule. HIT-EC was trained on UniProt, PDB and KEGG sequences, so a row on a protein those hold is in-sample: the rows carry the
model's probability and nothing about its training data (T441's hold-out modes filter reference *databases*, not a model).

The chunks run through the runner's per-key cache (250 proteins a chunk, each with every CPU: one driver process per chunk, the
checkpoint loaded once in it); the driver's whole answer (every protein's token count, windows and classes above the threshold,
abstentions included) is kept in ``raw/ec_predictor_hitec/<chunk>/hitec_answer.json``, which the summary reads.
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

from .. import ec_nomenclature as ecn
from .. import hitec as ht
from ..annotation_contract import vocabulary
from ..consolidation.models import AnnotationDatabase, heuristic_method
from ..defaults import TOOL_DEFAULTS
from .annotator import (
    Annotator,
    AnnotatorContext,
    AnnotatorDescription,
    AnnotatorSwitch,
    ProteinInput,
    RowsBySubject,
    register_annotator,
)

#: The annotator's id (spec §8), the tool its rows carry and the feature type it writes.
ANNOTATOR = "ec_predictor_hitec"
TOOL = ht.HITEC_TOOL
EC_PREDICTION = "ec_prediction"
#: The version of the row rules below: in the cache key, so a change annotates every protein again.
ROWS_VERSION = "1"
LEVEL_HINT = "E4"
LEVEL_RULE = (
    "E4: an EC number HIT-EC predicts from the sequence alone is an ML prediction (spec §5, P3); it never informs a level and "
    "votes only in the EC consensus"
)
THRESHOLD_RULE = (
    "a class is called when its sigmoid is strictly above the threshold (upstream's Demo.ipynb, probs_l4 > thresh with thresh "
    "0.4, at the four levels); a complete EC from level 4, else a partial EC from the deepest level with a class above it"
)
WINDOWING_METHOD = heuristic_method("hitec-windowing")
PARTIAL_METHOD = heuristic_method("hitec-partial-ec")
#: The model's name in a row (qualifier ``model``).
MODEL_LABEL = f"{ht.HITEC_TOOL} {ht.HITEC_VERSION}"
CHECKPOINT_DATABASE = "HIT-EC checkpoint (model.ckpt)"
#: The file a chunk keeps: the driver's whole answer for the chunk's proteins.
ANSWER_FILE = "hitec_answer.json"


def _evidence_class() -> str:
    return next(e.evidence_class for e in vocabulary().feature_types[EC_PREDICTION].emitters if e.annotator == ANNOTATOR)


def options() -> dict[str, Any]:
    """The constants of every run (``TOOL_DEFAULTS["hitec"]``, a constant of the code) and the threshold, a copy."""
    return {**TOOL_DEFAULTS["hitec"], "min_probability": min_probability()}


def min_probability() -> float:
    """The probability above which a class is called (``TOOL_DEFAULTS["bgc_annotate"]["hitec_min_probability"]``)."""
    return float(TOOL_DEFAULTS["bgc_annotate"]["hitec_min_probability"])


def ec_feature_id(ec: str) -> str:
    """``EC:3.2.1.4`` for a complete class, ``EC:3.2.1.-`` for a class of level 3, ``EC:3.2.-.-`` of level 2, ``EC:3.-.-.-`` of
    level 1 (the class's name has as many numbers as its level)."""
    parts = ec.split(".")
    return "EC:" + ".".join([*parts, *["-"] * (4 - len(parts))])


def protein_rows(entry: Mapping[str, Any], threshold: float, version: str = ht.HITEC_VERSION) -> list[dict[str, Any]]:
    """The ``ec_prediction`` rows of one protein from the driver's entry for it (``[]``: it abstains, or was not scored).

    The classes at the deepest level that has one above ``threshold`` (level 4: complete ECs; otherwise a partial EC), one row
    each, by decreasing probability; a row's ``level_probabilities`` are the probabilities of its ancestor classes (and its own).
    """
    levels = entry.get("levels")
    if not levels:
        return []
    deepest = next((depth for depth in (4, 3, 2, 1) if levels.get(str(depth))), 0)
    if not deepest:
        return []
    n_windows = int(entry.get("n_windows") or 1)
    windowed = n_windows > 1
    rows: list[dict[str, Any]] = []
    for rank, item in enumerate(levels[str(deepest)], start=1):
        chain = [float(value) for value in item["chain"]]
        feature_id = ec_feature_id(str(item["ec"]))
        qualifiers = {
            "ec": feature_id.removeprefix("EC:"),
            "depth": deepest,
            "complete": deepest == 4,
            "rank": rank,
            "level_probabilities": {str(level): round(value, 6) for level, value in enumerate(chain, start=1)},
            "model": MODEL_LABEL,
            "threshold": threshold,
            "threshold_rule": THRESHOLD_RULE,
            "partial_method": None if deepest == 4 else PARTIAL_METHOD,
            "windowed": windowed,
            "n_windows": n_windows,
            "windowing_method": WINDOWING_METHOD if windowed else None,
            "tokens": int(entry.get("tokens") or 0),
            "level_rule": LEVEL_RULE,
        }
        rows.append(
            {
                "tool": TOOL,
                "tool_version": version,
                "method": ht.hitec_method(),
                "db_name": CHECKPOINT_DATABASE,
                "db_version": ht.HITEC_TAG,
                "feature_type": EC_PREDICTION,
                "feature_id": feature_id,
                "feature_label": None,
                "q_start": None,
                "q_end": None,
                "score": round(float(item["probability"]), 6),
                "score_kind": "probability",
                "evalue": None,
                "identity": None,
                "q_coverage": None,
                "t_coverage": None,
                "evidence_class": _evidence_class(),
                "level_hint": LEVEL_HINT,
                "qualifiers": qualifiers,
            }
        )
    return rows


def database_record() -> AnnotationDatabase:
    """The checkpoint a run records (spec §3.4): the release asset and its pinned sha256 (the file states no version)."""
    return AnnotationDatabase(name=CHECKPOINT_DATABASE, version=ht.HITEC_TAG, sha256=ht.HITEC_CHECKPOINT[1], version_source="pinned")


def run_parameters() -> dict[str, Any]:
    """What the rows depend on, which makes the cache key: the threshold, the windowing, the batch size, the checkpoint and
    the upstream code files, and the rules of this module."""
    return {
        **options(),
        "checkpoint_sha256": ht.HITEC_CHECKPOINT[1],
        "code_commit": ht.HITEC_COMMIT,
        "code_files_sha256": {name: digest for name, (_size, digest) in sorted(ht.HITEC_CODE_FILES.items())},
        "rows_version": ROWS_VERSION,
    }


def score_proteins(
    driver: ht.HitecDriver, proteins: Sequence[tuple[str, str]], workdir: Path | None = None
) -> tuple[dict[str, list[dict[str, Any]]], list[dict[str, Any]]]:
    """Score ``proteins`` (``(query id, sequence)``): ``(rows by query, the driver's entries)``. The entries (every protein's
    tokens, windows and classes above the threshold) are written to ``workdir`` when it is given."""
    cfg = TOOL_DEFAULTS["hitec"]
    threshold = min_probability()
    entries = driver.predict(proteins, threshold, int(cfg["max_tokens"]), int(cfg["stride"]), int(cfg["batch_size"]))
    if workdir is not None:
        (workdir / ANSWER_FILE).write_text(
            json.dumps({"version": 1, "min_probability": threshold, "report": driver.report, "proteins": entries}, sort_keys=True)
            + "\n",
            encoding="utf-8",
        )
    return {str(entry["id"]): protein_rows(entry, threshold) for entry in entries}, entries


@register_annotator
class EcPredictorHitec(Annotator):
    """``ec_predictor_hitec`` (T471, spec §8 and §26): HIT-EC 2.0.0's EC numbers, the ML voter of the EC consensus."""

    name = ANNOTATOR
    tool = TOOL
    required_tools = (ht.TOOL, ecn.TOOL)  # the checkpoint and code of funsuite setup --tools hitec and its helper environment; the ENZYME release that checks its ECs
    ec_fields = {EC_PREDICTION: ("feature_id",)}  # T474: each row is one EC (complete or partial), checked against ENZYME by the runner like the other EC sources
    #: T527: the runner words these in the annotator's ``not_requested`` reason.
    switch = AnnotatorSwitch(
        cli="funsuite bgc-annotate --no-hitec",
        config="bgc_annotate.hitec.enabled: false",
        web="a web job's hitec: false (the launcher's \"Predict EC numbers with HIT-EC\" box)",
    )
    chunk_size = 250
    cpus_per_chunk = None
    #: The launcher of the driver (a test replaces it).
    driver_class = ht.HitecDriver

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._seconds = 0.0
        self._scored = 0
        self._reports: list[dict[str, Any]] = []

    def describe(self, context: AnnotatorContext) -> AnnotatorDescription:
        problems = ht.missing_hitec_assets()
        if problems:
            raise ht.HitecError(problems[0])
        with self._lock:
            self._seconds, self._scored, self._reports = 0.0, 0, []
        context.log(
            f"{ANNOTATOR}: HIT-EC {ht.HITEC_VERSION} (checkpoint {ht.HITEC_CHECKPOINT[1][:12]}...), a class is called above "
            f"{min_probability():g}; a protein of more than {TOOL_DEFAULTS['hitec']['max_tokens']} residues is scored in windows"
        )
        return AnnotatorDescription(
            tool_version=ht.HITEC_VERSION,
            version_source="pinned",
            databases=(database_record(),),
            parameters=run_parameters(),
            command=(ht.HITEC_DRIVER_NAME, "<request.json>", "<response.json>"),
        )

    def annotate(self, proteins: Sequence[ProteinInput], workdir: Path, context: AnnotatorContext) -> RowsBySubject:
        if not proteins:
            return {}
        driver = self.driver_class(threads=context.cpus, time_limit=context.limit, on_line=context.log)
        started = time.monotonic()
        rows, _entries = score_proteins(driver, [(p.seq_key, p.translation) for p in proteins], workdir)
        with self._lock:
            self._seconds += time.monotonic() - started
            self._scored += len(proteins)
            self._reports.append(dict(driver.report))
        return {protein.seq_key: rows.get(protein.seq_key, []) for protein in proteins}

    def finish(
        self, description: AnnotatorDescription, rows: Mapping[str, Sequence[Mapping[str, Any]]], context: AnnotatorContext
    ) -> AnnotatorDescription:
        entries, missing_raw = read_raw(context.chunk_dirs, set(context.proteins))
        with self._lock:
            seconds, scored, reports = self._seconds, self._scored, list(self._reports)
        summary = summarize(rows, context.proteins, entries)
        summary["hitec"] = {
            "version": description.tool_version,
            "paper": f"doi:{ht.HITEC_PAPER_DOI}",
            "commit": ht.HITEC_COMMIT,
            "options": options(),
            "proteins_scored_now": scored,
            "proteins_from_cache": len(context.proteins) - scored,
            "driver_runs_now": len(reports),
            "torch": reports[-1].get("torch") if reports else None,
            "wall_time_s": round(seconds, 3),
        }
        notes: tuple[str, ...] = ()
        if missing_raw:
            notes = (
                f"{ANNOTATOR}: the raw answers of {missing_raw} cached chunk(s) are gone, so the summary's counts of proteins "
                "that abstained and of windows leave their proteins out (the rows are complete)",
            )
        context.log(
            f"{ANNOTATOR}: {summary['rows']['gene_rows']} ec_prediction row(s) on {summary['genes_with_row']} of "
            f"{summary['genes']} gene(s); {summary['proteins']['with_complete_ec']} protein(s) with a complete EC, "
            f"{summary['proteins']['with_partial_ec_only']} with a partial EC only; {summary['windowed_proteins']} windowed"
        )
        return replace(description, summary=summary, notes=description.notes + notes)


def read_raw(chunk_dirs: Sequence[Path], keys: set[str]) -> tuple[dict[str, dict[str, Any]], int]:
    """The driver's entries of the scope's proteins from the chunks' own answers, and how many chunk directories lack one."""
    found: dict[str, dict[str, Any]] = {}
    missing = 0
    for directory in chunk_dirs:
        path = directory / ANSWER_FILE
        try:
            answer = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            missing += 1
            continue
        for entry in answer.get("proteins", []):
            if str(entry.get("id")) in keys:
                found[str(entry["id"])] = entry
    return found, missing


def summarize(
    rows: Mapping[str, Sequence[Mapping[str, Any]]], proteins: Mapping[str, ProteinInput], entries: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any]:
    """``metadata.annotator_summaries.ec_predictor_hitec``: the proteins and genes with a complete or a partial EC, the rows per
    depth, the proteins that abstained and the windowed ones.

    ``entries`` are the driver's own entries (from the chunks' kept answers); a protein of the scope with none (its chunk's
    answer is gone) counts by its rows alone and is neither windowed nor abstaining here.
    """

    def tags(key: str) -> tuple[str, ...]:
        return proteins[key].locus_tags if key in proteins else ()

    complete: set[str] = set()
    partial_only: set[str] = set()
    gene_rows = 0
    by_depth: dict[int, int] = {}
    genes_complete: set[str] = set()
    genes_partial: set[str] = set()
    for key, protein_rows_ in rows.items():
        if key not in proteins:
            continue
        depths = {int((row.get("qualifiers") or {}).get("depth") or 0) for row in protein_rows_}
        if not depths:
            continue
        if 4 in depths:
            complete.add(key)
            genes_complete.update(tags(key))
        else:
            partial_only.add(key)
            genes_partial.update(tags(key))
        for row in protein_rows_:
            depth = int((row.get("qualifiers") or {}).get("depth") or 0)
            by_depth[depth] = by_depth.get(depth, 0) + len(tags(key))
            gene_rows += len(tags(key))
    scored = [entry for key, entry in entries.items() if key in proteins and not entry.get("skipped")]
    skipped = [key for key, entry in entries.items() if key in proteins and entry.get("skipped")]
    windowed = sorted(key for key, entry in entries.items() if key in proteins and int(entry.get("n_windows") or 0) > 1)
    ec_counts: dict[str, set[str]] = {}
    for key in complete:
        for row in rows[key]:
            ec_counts.setdefault(str(row["feature_id"]), set()).update(tags(key))
    return {
        "genes": len({tag for protein in proteins.values() for tag in protein.locus_tags}),
        "genes_with_row": len(genes_complete | genes_partial),
        "genes_with_complete_ec": len(genes_complete),
        "genes_with_partial_ec_only": len(genes_partial - genes_complete),
        "proteins": {
            "in_scope": len(proteins),
            "scored": len(scored) if entries else None,
            "skipped_no_known_residue": len(skipped),
            "with_complete_ec": len(complete),
            "with_partial_ec_only": len(partial_only),
            "abstained": (len(scored) - len(complete) - len(partial_only)) if entries else None,
        },
        "windowed_proteins": len(windowed),
        "windows_scored": sum(int(entry.get("n_windows") or 0) for key, entry in entries.items() if key in proteins),
        "rows_by_depth": {str(depth): count for depth, count in sorted(by_depth.items())},
        "genes_by_complete_ec": {ec: len(genes) for ec, genes in sorted(ec_counts.items())},
        "min_probability": min_probability(),
        "level_hint": LEVEL_HINT,
        "rows": {"gene_rows": gene_rows, "genes": len(genes_complete | genes_partial)},
    }


# --------------------------------------------------------------------------------------------------------------------
# The standalone command (`funsuite hitec`)

#: The table `funsuite hitec` writes: one line per row, the query first.
STANDALONE_TABLE = "hitec.tsv"
STANDALONE_RECORD = "hitec.json"
STANDALONE_COLUMNS: tuple[str, ...] = (
    "query",
    "locus_tags",
    "bgc_ids",
    "ec",
    "complete",
    "depth",
    "probability",
    "level_1_probability",
    "level_2_probability",
    "level_3_probability",
    "level_4_probability",
    "windowed",
    "n_windows",
    "tokens",
)


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, tuple)):
        return ";".join(str(item) for item in value)
    return str(value).replace("\t", " ").replace("\n", " ")


def run_hitec(
    proteins: Sequence[tuple[str, str]],
    out_dir: Path,
    threads: int,
    limit: Any,
    identities: Mapping[str, tuple[Sequence[str], Sequence[str]]] | None = None,
    driver: ht.HitecDriver | None = None,
) -> dict[str, Any]:
    """``funsuite hitec``: score ``proteins`` and write :data:`STANDALONE_TABLE`, :data:`STANDALONE_RECORD` and the driver's whole
    answer (``raw/``) in ``out_dir``. The values are the annotator's rows. ``identities`` maps a query (a sequence key) to its
    locus tags and BGC ids, for a sample's BGC proteins. Returns the record."""
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = out_dir / "raw"
    if raw.exists():
        shutil.rmtree(raw)
    raw.mkdir()
    driver = driver or ht.HitecDriver(threads=threads, time_limit=limit)
    started = time.monotonic()
    rows, entries = score_proteins(driver, list(proteins), raw)
    seconds = round(time.monotonic() - started, 3)
    lines = ["\t".join(STANDALONE_COLUMNS)]
    for query, _sequence in proteins:
        tags, bgcs = (identities or {}).get(query, ((), ()))
        for row in rows.get(query, []):
            qualifiers = row["qualifiers"]
            probabilities = qualifiers["level_probabilities"]
            values = {
                "query": query,
                "locus_tags": list(tags),
                "bgc_ids": list(bgcs),
                "ec": qualifiers["ec"],
                "complete": qualifiers["complete"],
                "depth": qualifiers["depth"],
                "probability": row["score"],
                **{f"level_{level}_probability": probabilities.get(str(level)) for level in (1, 2, 3, 4)},
                "windowed": qualifiers["windowed"],
                "n_windows": qualifiers["n_windows"],
                "tokens": qualifiers["tokens"],
            }
            lines.append("\t".join(_cell(values[column]) for column in STANDALONE_COLUMNS))
    (out_dir / STANDALONE_TABLE).write_text("\n".join(lines) + "\n", encoding="utf-8")
    complete = sum(1 for query, _ in proteins if any(r["qualifiers"]["complete"] for r in rows.get(query, [])))
    with_rows = sum(1 for query, _ in proteins if rows.get(query))
    record = {
        "tool": TOOL,
        "tool_version": ht.HITEC_VERSION,
        "method": ht.hitec_method(),
        "windowing_method": WINDOWING_METHOD,
        "partial_method": PARTIAL_METHOD,
        "paper": f"doi:{ht.HITEC_PAPER_DOI}",
        "commit": ht.HITEC_COMMIT,
        "checkpoint_sha256": ht.HITEC_CHECKPOINT[1],
        "options": options(),
        "threshold_rule": THRESHOLD_RULE,
        "queries": len(proteins),
        "queries_scored": sum(1 for entry in entries if not entry.get("skipped")),
        "queries_with_complete_ec": complete,
        "queries_with_partial_ec_only": with_rows - complete,
        "windowed_queries": sum(1 for entry in entries if int(entry.get("n_windows") or 0) > 1),
        "windows": sum(int(entry.get("n_windows") or 0) for entry in entries),
        "level_hint": LEVEL_HINT,
        "driver": dict(driver.report),
        "wall_time_s": seconds,
        "table": STANDALONE_TABLE,
    }
    (out_dir / STANDALONE_RECORD).write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return record
