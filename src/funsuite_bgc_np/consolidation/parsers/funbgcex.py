"""Parser for FunBGCeX ``allBGCs.csv`` and its per-protein ``<genome>_analysis.csv`` (https://github.com/ydmatsd/funbgcex).

``method`` (on the BGC and on its ``Similar BGC`` entry) is ``upstream:funbgcex@<version>``
from the ``funbgcex_manifest.json`` the wrapper writes after a run of the pinned package.

The ``Similar BGC`` column names an entry of the FunBGCs database FunBGCeX ships (``FBGC#####``,
``FPROT#####``; upstream's ``HTMLgenerator.py`` links each one to the FunBGCs site), not a MIBiG
cluster. It goes to ``RawBGC.funbgcs_similar_bgc`` and never to ``mibig_top_hit`` (T134): the
MIBiG search then still covers the BGC.

**Core genes are genes (T327).** ``allBGCs.csv``'s ``Core enzymes`` column is the BGC's class label
(``NRPS, chimeric TS``), the ``raw_class`` of the prediction; it names no gene. FunBGCeX 1.0.1 calls its core
proteins one by one in ``results/<genome>_results/CSVs/<genome>_analysis.csv`` (written with ``--csv``, which the
wrapper always passes): one row per CDS of the input that has a ``/translation``, its ``locus_tag`` the CDS's own
``/locus_tag`` (``SeqHandling.CDS_extractor``; ``SeqHandling.AddLocusTag`` names a CDS that has none
``PROTEIN<six digits>``), its ``scaffold`` the GenBank LOCUS name, ``start`` 0-based and ``end`` exclusive, and its
``core`` the classes FunBGCeX gave the protein (``BGfinder.Core_extractor`` and ``CoreAnnotation.Annotation``: a
hmmscan of the protein against FunBGCeX's own core-enzyme profiles, ``data/hmm/core/core.hmm``, and its domain rules;
``RiPP PP`` from ``BGfinder.RiPPppFinder``: a signal-peptide model and a repeat search), ``none`` for the others.
The BGC's ``Core enzymes`` is the list of the ``core`` classes of the CDSs of the BGC's GenBank slice
(``BGfinder.DefineBoundary``: ``seq_record[start_pos:end_pos]``, the CDSs wholly inside the span). The parser applies
the same rule to the analysis file, through the one reader of that file, :func:`read_funbgcex_table` (Chemical
Structure's routing evidence reads it too, T227): ``core_genes`` are the locus tags of the core proteins on the BGC's
scaffold wholly inside its ``Start position`` .. ``End position``, in the file's order, and ``metadata.core_labels``
maps each one to its classes. The classes found are checked against ``Core enzymes``; a mismatch is a note.

A row the parser cannot turn into a prediction, and a core call it cannot record, is never dropped
silently (T166, T327): :meth:`FunBGCeXParser.run_notes` names it, and the consolidation records the
sentences in ``metadata.tool_runs["FunBGCeX"].notes`` beside the number of predictions the run gave.

**FunBGCeX's own RiPP precursor call (T372).** The same file writes, for a protein ``BGfinder.RiPPppFinder`` calls
``RiPP PP``, the repeat it found and its count (``repeated_sequence``, ``repeat_count``), and for every protein of the
windows FunBGCeX inspected its ``Pfam`` names (``AddPfam``) and its closest FunBGCs protein (``AddHomologue``:
``known_homologue full name``, ``known_homologue FBGC or FPROT ID``, ``known_homologue_identity``). The reader keeps
those columns when the file has them (raw, ``None`` when a column is absent) and :func:`funbgcex_ripp_call` turns the
proteins of one cluster into a :class:`~funsuite_bgc_np.consolidation.models.FunbgcexRippCall`, value for value;
Chemical Structure's routing evidence calls it (``routing_evidence.harvest_core_evidence``). Nothing is computed:
no repeat search, no pattern over a protein, no core peptide.
"""

from __future__ import annotations

import csv
import logging
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..models import (
    FunbgcexHomologue,
    FunbgcexRippCall,
    FunbgcexRippPrecursor,
    FunbgcexUstyHomologue,
    FunbgcsSimilarBgc,
    upstream_method,
)
from ..ontology import standardize_scaffold_name
from .base import BaseParser, EvidenceProblem, RawBGC, error_text, integer_field, safe_read_json

logger = logging.getLogger(__name__)

#: Upstream tool name used in ``method`` labels (``upstream:funbgcex@<version>``).
FUNBGCEX_TOOL = "funbgcex"
FUNBGCEX_MANIFEST_NAME = "funbgcex_manifest.json"

#: ``results/<genome>_results/CSVs/<genome>_analysis.csv`` below a FunBGCeX output directory; the pattern does not
#: match the ``<genome>_analysis_modified.csv`` twin.
FUNBGCEX_ANALYSIS_PATTERN = "results/*/CSVs/*_analysis.csv"
FUNBGCEX_ANALYSIS_COLUMNS = ("locus_tag", "scaffold", "start", "end", "core", "domain_organization")

#: The analysis-file columns of FunBGCeX's RiPP precursor call (T372), read when the file has them (a file without one
#: is still read: T327's fixture was trimmed to fewer). ``FunbgcexRow`` attribute -> FunBGCeX's column name.
FUNBGCEX_RIPP_COLUMNS = {
    "length": "length",
    "repeated_sequence": "repeated_sequence",
    "repeat_count": "repeat_count",
    "pfam": "Pfam",
    "homologue_name": "known_homologue full name",
    "homologue_accession": "known_homologue FBGC or FPROT ID",
    "homologue_identity": "known_homologue_identity",
}

#: The class ``BGfinder.RiPPppFinder`` (funbgcex 1.0.1) gives a RiPP precursor protein.
FUNBGCEX_RIPP_PP = "RiPP PP"

#: FunBGCeX's own UstY test (``BGfinder.DefineBoundary``: ``"UstYa" in Pfam or "PhomB" in Pfam or "VicY" in Pfam``), substring
#: tests on the protein's joined ``Pfam`` value exactly as upstream makes them (``VicY`` is the start of its ``VicYx`` profile).
FUNBGCEX_USTY_PFAM = ("UstYa", "PhomB", "VicY")

#: What FunBGCeX writes in a column it set nothing in (its data frame's default, ``"none"``).
_NOT_SET = {"", "none"}

#: The id ``SeqHandling.AddLocusTag`` (funbgcex 1.0.1) gives a CDS that has no ``/locus_tag``: ``PROTEIN`` and a
#: six-digit counter. The consolidation keys its genes by ``/locus_tag``, so no gene of such a CDS exists.
FUNBGCEX_MADE_PROTEIN_ID = re.compile(r"^PROTEIN\d{6}$")

#: ``ToolEvidence.metadata`` key of a FunBGCeX prediction: each core gene's classes, ``{locus_tag: [class, ...]}``.
CORE_LABELS_KEY = "core_labels"


def funbgcex_method_label(manifest: dict[str, Any]) -> str:
    """``upstream:funbgcex@<version>`` (``unknown`` when the manifest records no version)."""
    version = manifest.get("version")
    return upstream_method(FUNBGCEX_TOOL, str(version) if version else "unknown")


# ---------------------------------------------------------------------------------------------------------------
# FunBGCeX per-protein analysis (the one reader of <genome>_analysis.csv: consolidation and routing evidence)
# ---------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class FunbgcexRow:
    """One protein of ``<genome>_analysis.csv``; ``start`` is 1-based inclusive (the file writes a 0-based start)."""

    locus_tag: str
    scaffold: str
    start: int
    end: int
    labels: tuple[str, ...]  # the classes of ``core`` (``ICS,NRPS-like`` is two); empty for ``none``
    domains: tuple[str, ...]  # the tokens of ``domain_organization`` in order; empty for ``none``
    file: str = ""  # the analysis file's name (T372: the call's source)
    # T372: the raw text of the RiPP-call columns (``FUNBGCEX_RIPP_COLUMNS``); ``None`` when the file has no such column.
    length: str | None = None
    repeated_sequence: str | None = None
    repeat_count: str | None = None
    pfam: str | None = None
    homologue_name: str | None = None
    homologue_accession: str | None = None
    homologue_identity: str | None = None


@dataclass
class FunbgcexTable:
    """Every protein row of the FunBGCeX analysis files of a sample, and what could not be read."""

    rows: list[FunbgcexRow] = field(default_factory=list)
    by_locus: dict[str, list[FunbgcexRow]] = field(default_factory=dict)
    files: list[str] = field(default_factory=list)
    problems: list[EvidenceProblem] = field(default_factory=list)


def split_core_labels(core: str) -> tuple[str, ...]:
    """The classes of a FunBGCeX ``core`` value: split on the commas outside parentheses, ``none`` is no class."""
    labels: list[str] = []
    depth, current = 0, ""
    for char in core:
        if char == "(":
            depth += 1
        elif char == ")":
            depth = max(0, depth - 1)
        if char == "," and depth == 0:
            labels.append(current)
            current = ""
        else:
            current += char
    labels.append(current)
    return tuple(label.strip() for label in labels if label.strip() and label.strip().lower() != "none")


def split_domain_order(order: str) -> tuple[str, ...]:
    """The tokens of a FunBGCeX ``domain_organization`` (``A-T-C-A-T-CT``); ``none`` is no order."""
    order = order.strip()
    if not order or order.lower() == "none":
        return ()
    return tuple(token.strip() for token in order.split("-") if token.strip())


def funbgcex_analysis_files(funbgcex_dir: Path) -> list[Path]:
    """The ``<genome>_analysis.csv`` files below a FunBGCeX output directory (the ``_modified.csv`` twin excluded)."""
    return sorted(funbgcex_dir.glob(FUNBGCEX_ANALYSIS_PATTERN))


def read_funbgcex_table(funbgcex_dir: Path | None) -> FunbgcexTable:
    """Read the FunBGCeX analysis files of a sample; no directory or no file is an empty table, not a problem."""
    table = FunbgcexTable()
    if funbgcex_dir is None or not funbgcex_dir.is_dir():
        return table
    for path in funbgcex_analysis_files(funbgcex_dir):
        table.files.append(path.name)
        try:
            skipped = _read_funbgcex_file(path, table)
        except (OSError, ValueError, csv.Error) as exc:
            table.problems.append(
                EvidenceProblem(
                    f"FunBGCeX analysis file {path.name} could not be read ({error_text(exc)}); the per-protein "
                    "core classes and domain orders it holds are missing",
                    file=path.name,
                )
            )
            continue
        if skipped:
            table.problems.append(
                EvidenceProblem(
                    f"FunBGCeX analysis file {path.name}: {len(skipped)} row(s) were read and not kept ("
                    f"{'; '.join(skipped[:3])}{'; ...' if len(skipped) > 3 else ''}); their proteins carry no "
                    "FunBGCeX evidence",
                    file=path.name,
                )
            )
    return table


def _read_funbgcex_file(path: Path, table: FunbgcexTable) -> list[str]:
    """Append the rows of one analysis file to ``table``; the rows that cannot be kept are returned as sentences."""
    skipped: list[str] = []
    with open(path, encoding="utf-8", newline="") as handle:  # strict UTF-8: bytes that are not text are a problem
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError("empty file (no header)")
        missing = [column for column in FUNBGCEX_ANALYSIS_COLUMNS if column not in reader.fieldnames]
        if missing:
            raise ValueError(f"not a FunBGCeX analysis file: the column(s) {', '.join(missing)} are missing")
        ripp_columns = set(reader.fieldnames) & set(FUNBGCEX_RIPP_COLUMNS.values())
        for row in reader:
            cut_at = next((column for column in FUNBGCEX_ANALYSIS_COLUMNS if row.get(column) is None), None)
            if cut_at is not None:
                skipped.append(f"line {reader.line_num} ends before its '{cut_at}' column")
                continue
            try:
                start, end = int(row["start"]) + 1, int(row["end"])  # the file writes a 0-based start
            except ValueError:
                skipped.append(f"line {reader.line_num} has a start or end that is not an integer")
                continue
            parsed = FunbgcexRow(
                locus_tag=row["locus_tag"].strip(),
                scaffold=row["scaffold"].strip(),
                start=start,
                end=end,
                labels=split_core_labels(row["core"]),
                domains=split_domain_order(row["domain_organization"]),
                file=path.name,
                # a column of the header is text (a row cut before it reads as ""), one the header lacks is None
                **{name: (row.get(column) or "") if column in ripp_columns else None for name, column in FUNBGCEX_RIPP_COLUMNS.items()},
            )
            table.rows.append(parsed)
            table.by_locus.setdefault(parsed.locus_tag, []).append(parsed)
    return skipped


def core_proteins_in_span(table: FunbgcexTable, scaffold: str, start: int, end: int) -> list[FunbgcexRow]:
    """The core proteins of a FunBGCeX BGC: upstream's rule (``BGfinder.DefineBoundary``), on the analysis table.

    ``scaffold`` is the BGC's ``Scaffold`` as ``allBGCs.csv`` writes it (both files write the LOCUS name), ``start`` /
    ``end`` its 1-based inclusive ``Start position`` / ``End position``. A protein with at least one class whose span
    lies wholly inside them is a core protein of the BGC, in the file's order; a locus tag listed twice (two analysis
    files of one genome) counts once.
    """
    found: dict[str, FunbgcexRow] = {}
    for row in table.rows:
        if row.labels and row.scaffold == scaffold and start <= row.start and row.end <= end:
            found.setdefault(row.locus_tag, row)
    return list(found.values())


# ---------------------------------------------------------------------------------------------------------------
# FunBGCeX's own RiPP precursor call (T372): read from the analysis table, value for value
# ---------------------------------------------------------------------------------------------------------------


def is_usty_homologue(row: FunbgcexRow) -> bool:
    """FunBGCeX's UstY test on one protein (``BGfinder.DefineBoundary``, :data:`FUNBGCEX_USTY_PFAM`); ``False`` without a ``Pfam`` column."""
    return row.pfam is not None and any(name in row.pfam for name in FUNBGCEX_USTY_PFAM)


def _text_value(row: FunbgcexRow, name: str, not_recorded: dict[str, str], key: str | None = None) -> str | None:
    """The text FunBGCeX wrote in the column of ``name``, or ``None`` with the reason under ``key`` (default ``name``)."""
    column, raw = FUNBGCEX_RIPP_COLUMNS[name], getattr(row, name)
    if raw is None:
        not_recorded[key or name] = f"{row.file or 'the analysis file'} has no '{column}' column"
        return None
    value = raw.strip()
    if value.lower() in _NOT_SET:
        not_recorded[key or name] = f"FunBGCeX wrote '{value}' in '{column}'"
        return None
    return value


def _number_value(row: FunbgcexRow, name: str, not_recorded: dict[str, str], *, whole: bool, key: str | None = None) -> int | float | None:
    """A number FunBGCeX wrote (``3``, ``30.0``), or ``None`` with the reason: never rounded, never guessed."""
    value = _text_value(row, name, not_recorded, key)
    if value is None:
        return None
    try:
        return int(value) if whole else float(value)
    except ValueError:
        kind = "a whole number" if whole else "a number"
        not_recorded[key or name] = f"FunBGCeX wrote '{value}' in '{FUNBGCEX_RIPP_COLUMNS[name]}', not {kind}"
        return None


def _precursor(row: FunbgcexRow) -> FunbgcexRippPrecursor:
    not_recorded: dict[str, str] = {}
    return FunbgcexRippPrecursor(
        locus_tag=row.locus_tag,
        length=_number_value(row, "length", not_recorded, whole=True),
        repeated_sequence=_text_value(row, "repeated_sequence", not_recorded),
        repeat_count=_number_value(row, "repeat_count", not_recorded, whole=True),
        not_recorded=not_recorded,
    )


def _usty_homologue(row: FunbgcexRow) -> FunbgcexUstyHomologue:
    not_recorded: dict[str, str] = {}
    profiles = [name.strip() for name in (row.pfam or "").split(",") if name.strip()]  # AddPfam joins the names with ", "
    homologue = None
    name = _text_value(row, "homologue_name", not_recorded, key="homologue")
    if name is not None:
        homologue = FunbgcexHomologue(
            name=name,
            accession=_text_value(row, "homologue_accession", not_recorded, key="homologue.accession"),
            identity=_number_value(row, "homologue_identity", not_recorded, whole=False, key="homologue.identity"),
        )
    return FunbgcexUstyHomologue(locus_tag=row.locus_tag, funbgcex_pfam=profiles, homologue=homologue, not_recorded=not_recorded)


def funbgcex_ripp_call(funbgcex_bgc: str, cluster_rows: Sequence[FunbgcexRow], method: str) -> FunbgcexRippCall | None:
    """FunBGCeX's own RiPP precursor call for one of its clusters, or ``None`` when no protein of it is a ``RiPP PP``.

    ``cluster_rows`` are the analysis-file proteins of the cluster ``funbgcex_bgc`` (``allBGCs.csv``'s ``BGC no.``), in
    the file's order: the caller picks them (on the cluster's scaffold, inside its span). The precursors are the ones
    with the class :data:`FUNBGCEX_RIPP_PP`, the UstY homologues the ones :func:`is_usty_homologue` passes; a locus tag
    listed twice counts once. ``method`` is the cluster's ``upstream:funbgcex@<version>``. Every value is the file's
    (``models.FunbgcexRippPrecursor``); a value it does not hold is ``None`` with the reason.
    """
    seen: dict[str, FunbgcexRow] = {}
    for row in cluster_rows:
        seen.setdefault(row.locus_tag, row)
    rows = list(seen.values())
    precursors = [row for row in rows if FUNBGCEX_RIPP_PP in row.labels]
    if not precursors:
        return None
    source_file = precursors[0].file
    not_recorded: dict[str, str] = {}
    if precursors[0].pfam is None:
        not_recorded["usty_homologues"] = (
            f"{source_file or 'the analysis file'} has no 'Pfam' column, so FunBGCeX's UstY homologues cannot be read"
        )
    return FunbgcexRippCall(
        funbgcex_bgc=funbgcex_bgc,
        precursors=[_precursor(row) for row in precursors],
        usty_homologues=[_usty_homologue(row) for row in rows if is_usty_homologue(row)],
        not_recorded=not_recorded,
        source_file=source_file,
        method=method,
    )


class FunBGCeXParser(BaseParser):
    """Parses FunBGCeX allBGCs.csv reports and the per-protein core calls of its analysis file."""

    tool_name = "FunBGCeX"

    def __init__(self) -> None:
        self._notes: list[str] = []

    def run_notes(self) -> list[str]:
        """The rows of the last :meth:`parse` that were read and not turned into a prediction (T166),
        one sentence per row: a row whose ``Start position`` or ``End position`` is not an integer, or
        that ends before its last column (a cut file). Such a row is not in the predictions. Then what
        stops a core call reaching a gene (T327): no analysis file, an analysis file or rows of it that
        cannot be read, a BGC whose core proteins do not give its ``Core enzymes``, a core protein FunBGCeX
        named itself because its CDS has no ``/locus_tag``. ``[]`` when every row of ``allBGCs.csv``
        became one and every core call was recorded.
        """
        return list(self._notes)

    def can_parse(self, tool_dir: Path) -> bool:
        if not tool_dir.is_dir():
            return False
        return (tool_dir / "allBGCs.csv").is_file()

    def parse(
        self,
        tool_dir: Path,
        sample_name: str,
        known_scaffolds: set[str] | None = None,
    ) -> list[RawBGC]:
        self._notes = []
        csv_file = tool_dir / "allBGCs.csv"
        if not csv_file.is_file() or csv_file.stat().st_size == 0:
            return []

        manifest = safe_read_json(tool_dir / FUNBGCEX_MANIFEST_NAME)
        if not isinstance(manifest, dict):
            logger.warning(
                "%s: no %s found; the method label carries no FunBGCeX version",
                tool_dir,
                FUNBGCEX_MANIFEST_NAME,
            )
            manifest = {}
        method = funbgcex_method_label(manifest)

        raw_bgcs: list[RawBGC] = []
        upstream_scaffolds: list[str] = []
        with open(csv_file, encoding="utf-8", errors="replace") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                bgc_no = row.get("BGC no.", "FunBGC")
                # `csv.DictReader` gives None for the columns a short row lacks.
                cut_at = next((column for column, value in row.items() if value is None), None)
                if cut_at is not None:
                    self._skip_row(
                        csv_file, bgc_no, reader.line_num, f'the row ends before its "{cut_at}" column'
                    )
                    continue
                scaffold_raw = row.get("Scaffold", sample_name)
                scaffold = standardize_scaffold_name(scaffold_raw, known_scaffolds)

                start, problem = integer_field(row, "Start position", 1)
                end = None
                if problem is None:
                    end, problem = integer_field(row, "End position", start)
                if problem is not None:
                    self._skip_row(csv_file, bgc_no, reader.line_num, problem)
                    continue

                # The BGC's class label; its core genes come from the analysis file (T327).
                raw_class = row.get("Core enzymes", "Other").strip()

                start_locus = row.get("Locus tag start", "").strip()
                end_locus = row.get("Locus tag end", "").strip()
                all_genes = [g for g in (start_locus, end_locus) if g and g != "-"]

                similar_bgc = row.get("Similar BGC", "").strip()
                sim_score_str = row.get("Similarity score", "").strip()
                metabolite = row.get("Metabolite from similar BGC", "").strip()

                funbgcs_entry: FunbgcsSimilarBgc | None = None
                if similar_bgc and similar_bgc != "-":
                    try:
                        score_val = float(sim_score_str)
                    except ValueError:
                        score_val = None
                    funbgcs_entry = FunbgcsSimilarBgc(
                        accession=similar_bgc,
                        description=metabolite if metabolite != "-" else "",
                        similarity=score_val,
                        method=method,
                    )

                domains_raw = row.get("Pfam domains", "")
                domains = self._parse_funbgcex_domains(domains_raw)

                raw_bgcs.append(
                    RawBGC(
                        tool_name=self.tool_name,
                        original_id=bgc_no,
                        scaffold=scaffold,
                        start=start,
                        end=end,
                        raw_class=raw_class,
                        method=method,
                        all_genes=all_genes,
                        domains=domains,
                        funbgcs_similar_bgc=funbgcs_entry,
                        metadata={
                            "similar_bgc": similar_bgc,
                            "metabolite": metabolite,
                            "similarity_score": sim_score_str,
                        },
                    )
                )
                upstream_scaffolds.append((scaffold_raw or "").strip())

        self._attach_core_genes(tool_dir, raw_bgcs, upstream_scaffolds)
        return raw_bgcs

    def _attach_core_genes(self, tool_dir: Path, raw_bgcs: list[RawBGC], upstream_scaffolds: list[str]) -> None:
        """Give each BGC the core proteins of the analysis file inside its span (T327; module docstring)."""
        if not raw_bgcs:
            return
        table = read_funbgcex_table(tool_dir)
        for problem in table.problems:
            self._note(problem.message)
        if not table.files:
            self._note(
                f"no <genome>_analysis.csv below {tool_dir.name}/results (FunBGCeX writes it with --csv): the core "
                f"genes of its {len(raw_bgcs)} BGC(s) are not recorded; each keeps its 'Core enzymes' class in raw_class"
            )
            return
        source = ", ".join(table.files)
        for bgc, scaffold in zip(raw_bgcs, upstream_scaffolds, strict=True):
            proteins = core_proteins_in_span(table, scaffold, bgc.start, bgc.end)
            bgc.core_genes = [protein.locus_tag for protein in proteins]
            bgc.metadata[CORE_LABELS_KEY] = {protein.locus_tag: list(protein.labels) for protein in proteins}
            found = [label for protein in proteins for label in protein.labels]
            if Counter(found) != Counter(split_core_labels(bgc.raw_class)):
                self._note(
                    f"allBGCs.csv row {bgc.original_id} names the core enzymes '{bgc.raw_class}', but the core "
                    f"proteins of {source} inside its span give '{', '.join(found) or 'none'}': its core genes are "
                    "recorded as the analysis file gives them"
                )
            for protein in proteins:
                if FUNBGCEX_MADE_PROTEIN_ID.match(protein.locus_tag):
                    self._note(
                        f"core protein {protein.locus_tag} ({', '.join(protein.labels)}) of {bgc.original_id} has the "
                        "id FunBGCeX gives a CDS without a /locus_tag (SeqHandling.AddLocusTag); the consolidation "
                        "keys its genes by /locus_tag, so unless the input names a CDS so, no gene carries this call"
                    )

    def _note(self, note: str) -> None:
        self._notes.append(note)
        logger.warning("FunBGCeX: %s", note)

    def _skip_row(self, csv_file: Path, bgc_no: str | None, line: int, why: str) -> None:
        """Say that a row is not a prediction: in :meth:`run_notes`, and on this module's logger so
        that a command-line run shows it beside the ``Parsed N prediction(s)`` line (T166)."""
        name = bgc_no if bgc_no else f"on line {line}"
        self._note(f"{csv_file.name} row {name} is not a prediction: {why}")

    def _parse_funbgcex_domains(self, raw_str: str) -> list[dict[str, Any]]:
        domains: list[dict[str, Any]] = []
        # Format: [AFUA_1G00960: none],[AFUA_1G00970: MFS_1],[AFUA_1G00980: FAD_binding_4, BBE]
        matches = re.findall(r"\[([\w\.\-]+):\s*([^\]]+)\]", raw_str)
        for locus, d_list_str in matches:
            if d_list_str.strip().lower() != "none":
                for d in d_list_str.split(","):
                    d_clean = d.strip()
                    if d_clean:
                        domains.append(
                            {"locus_tag": locus, "domain": d_clean, "source": "FunBGCeX"}
                        )
        return domains
