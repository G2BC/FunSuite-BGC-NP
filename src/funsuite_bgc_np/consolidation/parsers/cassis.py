"""Parser for the prediction outputs of the upstream ``cassis.pl`` driver (T33).

CASSIS (Cluster Assignment by Islands of Sites; Wolf T, Shelest V, Nath N, Shelest E,
*Bioinformatics* 2016, 32(8):1138-1143, DOI 10.1093/bioinformatics/btv713; GPL-3.0,
https://github.com/lu-p-us/cassis) delimits the gene cluster around one anchor gene from a
promoter motif that MEME finds around the anchor and FIMO locates genome-wide. FunSuite runs
the driver once per anchor (``funsuite_bgc_np.cassis.run_cassis``, T32); this module reads
what the driver wrote and converts each cluster it chose into a :class:`RawBGC`. Nothing here
scores a motif, counts a binding site or moves a border: every value is copied from the files
below, whose columns are pinned to the writer code of clone ``aacb854`` of ``cassis.pl``.

* ``<dir>/<cluster>/CLUSTER/<anchor>_all_predictions.csv`` (lines 1718-1722, 1908-1929):
  Text::CSV with TAB separator (fields containing spaces are quoted), header ``# motif,
  motif score, first promoter, last promoter, first gene, last gene, length``, then one row
  per motif that survived the frequency filters, sorted by motif score (best first).
  ``motif`` names the MEME promoter set ``+<downstream>_-<upstream>``; ``motif score`` is the
  MEME E-value of that set's motif (``cassis_meme.pl`` 251-253; ``-`` for SiTaR input);
  ``first promoter`` / ``last promoter`` are 1-based row numbers of the promoter table;
  ``first gene`` / ``last gene`` are the promoter IDs of those rows, which read ``A+B`` when
  two divergent genes share one promoter (upstream's "special case 9"); ``length`` counts
  promoters, not base pairs.
* ``<dir>/<cluster>/CLUSTER/<first>_to_<last>/`` (lines 2024-2130): the prediction(s) the
  driver reports as its result, i.e. the most abundant upstream and downstream borders over
  all motifs (less abundant borders follow only when every more abundant one is too short
  or spans contigs). A shared promoter name is cut to its outer gene (``^([^+]+)`` for the
  first, ``([^+]+)$`` for the last; lines 2027-2028). Each directory holds one ``<motif>/``
  sub-directory when the same motif set both borders, or ``upstream_border_<motif>/`` and
  ``downstream_border_<motif>/``, each with the MEME and FIMO files and the motif's
  ``bs_per_promoter_fimo.csv``. The results table itself goes to stdout only (the wrapper's
  ``cassis.log``), so these directories are the on-disk record of the final call.
* ``<dir>/PROMOTERS/all_promoter_positions.csv`` (lines 623, 1292): TAB, header ``#,
  promoter, start, end, length, contig``; one row per promoter in annotation order, 1-based
  inclusive positions. Genes whose promoter could not be extracted ("faulty promoters") have
  no row, so promoter numbers are not gene indices.
* ``bs_per_promoter_fimo.csv`` / ``bs_per_promoter_sitar.csv`` (lines 1643-1646): TAB,
  header ``#, promoter, binding sites, lowest p-value, contig`` (FIMO) or ``#, promoter,
  binding sites, highest score, contig`` (SiTaR); the header is sniffed the way ``cassis.pl``
  sniffs FIMO's own file (lines 1528-1543); ``-`` marks a promoter without a site.
* ``<dir>/annotation.tsv``: the five-column upstream *input* (``gene, contig, start, stop,
  strand``; 1-based inclusive; ``#`` comment lines skipped, ``start > stop`` swapped, lines
  530-552) that the wrapper wrote. CASSIS reports clusters as promoter ranges, so this file is
  the only source of the gene coordinates that turn ``<first>_to_<last>`` into base pairs.

A cluster becomes a :class:`RawBGC` spanning from the smallest start to the largest end of
the genes whose promoters lie in ``first promoter .. last promoter`` (equivalently the start
of ``<first>`` and the end of ``<last>``), on the contig those promoters share; ``core_genes``
holds the anchor, ``all_genes`` the genes of that promoter range, ``method`` is
``upstream:cassis@<clone commit>`` read from ``<sample>_cassis_runs.json`` and ``metadata``
keeps every column read (motifs, E-values, promoter numbers, binding sites per promoter and
the full prediction table). ``score`` stays ``None``: the MEME E-value is not a 0-1
confidence. A prediction whose promoter range crosses a contig boundary (upstream itself
flags it as "spanning multiple contigs") cannot be a single interval and is skipped with a
warning; a run whose table has rows but no result directory, a promoter table that does not
match the predictions, or a missing annotation are inconsistent runs and raise. What the parser
reads and does not turn into a :class:`RawBGC` (an anchor whose table holds only its header: no
cluster prediction; a skipped cluster) is also returned by :meth:`CASSISParser.run_notes`, which
the consolidation records in ``metadata.tool_runs.CASSIS.notes`` (T141). Since T260 (CASSIS once per anchor gene,
decision 35) the notes start with one sentence per anchor the run did not give to ``cassis.pl`` because antiSMASH's own
CASSIS had delimited it (the manifest's ``skipped_anchors``, :func:`skipped_anchor_note`), a table an earlier run left
for such an anchor is not read, and a run that skipped every anchor (no table at all) is still detected. The sentence
for an anchor ``funsuite icsbgc`` read from the standalone CASSIS run instead of running ``cassis.pl`` again (T321,
decision 42; reason :data:`SKIP_DELIMITED_BY_STANDALONE_CASSIS`) is written here too, for the icsbgc parser.

**One prediction per anchor: the cluster with the most genes (T369, decision 42).** ``cassis.pl`` can report more than
one cluster for an anchor (two borders of the same abundance give every combination, and a less abundant level follows
when the clusters of the one before are all too short or span contigs). Until T369 each became a :class:`RawBGC`, and the
merger spanned their union. Now the anchor has one :class:`RawBGC`: the cluster with the most genes, counted in the
gene table ``cassis.pl`` read (:func:`annotation_gene_count`), the first of equal ones in the order ``cassis.pl`` lists
them (:func:`rank_cassis_clusters`); the user's rule of 2026-10-21, "keep the largest number of genes in the
consolidation", a FunSuite rule (:data:`MOST_GENES_SELECTION`) recorded in ``metadata.boundary_selection`` with every
cluster, its gene count, abundances and rank. Every cluster stays a ``CassisBoundaryEvidence`` of that record, and a
note names the ones that are evidence only.

Verified against a real run: ``tests/fixtures/cassis`` holds the driver's output for
*Aspergillus fumigatus* Af293 chromosome 6 (anchor ``AFUA_6G09660``, gliotoxin) produced
with MEME Suite 4.12.0 (see the fixture ``README.md``).
"""

from __future__ import annotations

import csv
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..models import CASSIS_PL_TOOL, CassisBoundaryEvidence, upstream_method
from ..ontology import standardize_scaffold_name
from .base import BaseParser, RawBGC, safe_read_json

logger = logging.getLogger(__name__)

#: Upstream tool name used in ``method`` labels (``upstream:cassis@<commit>``).
CASSIS_TOOL = CASSIS_PL_TOOL
#: Suffix of the per-anchor prediction table (``<anchor>_all_predictions.csv``, cassis.pl 1719).
CASSIS_PREDICTIONS_SUFFIX = "_all_predictions.csv"
#: Sub-directory of ``<dir>/<cluster>/`` holding the table and the result directories (1718).
CASSIS_CLUSTER_SUBDIR = "CLUSTER"
#: Genome-wide promoter table written before any anchor-specific step (611, 623).
CASSIS_PROMOTER_POSITIONS = Path("PROMOTERS") / "all_promoter_positions.csv"
#: Binding sites per promoter, FIMO (1630) and SiTaR (1636) spellings.
CASSIS_BS_PER_PROMOTER_FILES = ("bs_per_promoter_fimo.csv", "bs_per_promoter_sitar.csv")
#: The upstream annotation the wrapper writes next to the driver's output (T32).
CASSIS_ANNOTATION_FILE = "annotation.tsv"
#: Run manifest of the wrapper (``<sample>_cassis_runs.json``).
CASSIS_MANIFEST_SUFFIX = "_cassis_runs.json"
#: ``<first>_to_<last>`` result directory name (cassis.pl 2062-2063).
CASSIS_CLUSTER_DIR_SEPARATOR = "_to_"
#: Motif sub-directory prefixes when the two borders come from different motifs (2103, 2120).
CASSIS_UPSTREAM_BORDER_PREFIX = "upstream_border_"
CASSIS_DOWNSTREAM_BORDER_PREFIX = "downstream_border_"

CASSIS_PREDICTIONS_HEADER = (
    "# motif",
    "motif score",
    "first promoter",
    "last promoter",
    "first gene",
    "last gene",
    "length",
)  # cassis.pl 1722
CASSIS_PROMOTER_POSITIONS_HEADER = ("#", "promoter", "start", "end", "length", "contig")  # 623
CASSIS_BS_PER_PROMOTER_HEADERS: dict[tuple[str, ...], str] = {
    ("#", "promoter", "binding sites", "lowest p-value", "contig"): "fimo",  # 1643
    ("#", "promoter", "binding sites", "highest score", "contig"): "sitar",  # 1644
}
CASSIS_ANNOTATION_COLUMNS = ("gene", "contig", "start", "stop", "strand")  # 533-537
#: Value cassis.pl writes when a promoter has no binding site (1622) or SiTaR has no score.
CASSIS_NO_VALUE = "-"

#: Why the wrapper did not give an anchor gene to ``cassis.pl`` (T260, decision 35): the anchor is a core gene of an
#: antiSMASH run with ``--cassis`` on the same sample, and antiSMASH's own CASSIS delimits every core gene, so a
#: ``cassis.pl`` run would be the anchor's second CASSIS run. Recorded per anchor in ``skipped_anchors`` of
#: ``<sample>_cassis_runs.json`` (``funsuite cassis``, and ``boundaries/`` of ``funsuite icsbgc``) whether or not
#: antiSMASH's CASSIS predicted anything for it.
SKIP_DELIMITED_BY_ANTISMASH = "delimited_by_antismash_cassis"

#: Why ``funsuite icsbgc`` did not give an anchor gene to ``cassis.pl`` (T321, decision 42): the standalone CASSIS run
#: of the same sample (``funsuite cassis``, ``results/<sample>/cassis/``) already ran ``cassis.pl`` on it, on the same
#: input and with the same cut-offs, so icsbgc reads that run's ``<anchor>_all_predictions.csv`` (its first-row rule
#: unchanged) instead of running it a second time. Recorded per anchor in ``skipped_anchors`` of
#: ``icsbgc/boundaries/<sample>_cassis_runs.json`` and of the icsbgc run manifest.
SKIP_DELIMITED_BY_STANDALONE_CASSIS = "delimited_by_standalone_cassis"

#: How FunSuite keeps one of several CASSIS predictions of one anchor gene (T369, decision 42; the user's answer of
#: 2026-10-21: "keep the largest number of genes in the consolidation"): the prediction with the most genes, counted in
#: the annotation the prediction was made on, and among predictions with as many genes the first in the producer's own
#: order, so nothing changes where the producer's first prediction already has the most genes. It is FunSuite's rule,
#: not the producer's (antiSMASH ranks its predictions by border abundance, ``cassis.pl`` reports its most abundant
#: borders first), and it never makes a border: the prediction kept is one the producer wrote. Applied to antiSMASH's
#: own CASSIS predictions of an ICS anchor (``funsuite icsbgc``) and to the clusters ``cassis.pl`` reports for one anchor
#: (:class:`CASSISParser`).
MOST_GENES_SELECTION = "funsuite-heuristic:most-genes"

#: What a ``cassis.pl`` motif score is (``motif score`` of the prediction table).
MOTIF_SCORE_TYPE = "MEME motif E-value (lower is better)"

#: The order :func:`rank_cassis_clusters` puts the clusters of one anchor in, as the record states it.
CASSIS_RESULT_ORDER = (
    "cassis.pl's results table (step 8): the more abundant upstream border first, then the more abundant downstream "
    "border (abundance: the rows of <anchor>_all_predictions.csv that name the border), then the border an earlier "
    "row of that table names (its rows are sorted by motif score)"
)


def most_genes_index(gene_counts: Sequence[int | None]) -> int | None:
    """The index of the prediction :data:`MOST_GENES_SELECTION` keeps, given one gene count per prediction in the
    producer's order: the largest count, the first of equal ones.

    ``None`` when there is no prediction or a count is not recorded (``None``, or anything but an integer): the rule
    cannot be applied, and no count is guessed.
    """
    counts = list(gene_counts)
    if not counts or any(isinstance(count, bool) or not isinstance(count, int) for count in counts):
        return None
    return counts.index(max(counts))


def genes_text(count: int | None) -> str:
    """``"1 gene"``, ``"8 genes"``: a gene count in a sentence of the record (T369)."""
    return f"{count} gene" if count == 1 else f"{count} genes"


def annotation_gene_count(annotation: dict[str, CassisAnnotationRow], contig: str, start: int, end: int) -> int:
    """The genes of a ``cassis.pl`` gene table (:func:`read_cassis_annotation`) that lie wholly inside ``start``-``end``
    (1-based inclusive) on ``contig``: the genes a ``cassis.pl`` prediction holds, counted in the annotation it was
    made on (T369)."""
    return sum(1 for row in annotation.values() if row.contig == contig and row.start >= start and row.end <= end)


def skipped_anchor_note(entry: dict[str, Any]) -> str:
    """The sentence the consolidation records (``metadata.tool_runs[...].notes``) for one entry of a manifest's
    ``skipped_anchors``, from what the entry records."""
    anchor = entry.get("anchor")
    reason = entry.get("reason")
    if reason == SKIP_DELIMITED_BY_STANDALONE_CASSIS:
        run_dir = Path(str(entry.get("standalone_cassis_dir") or "cassis")).name
        table = entry.get("standalone_predictions_csv")
        read = (
            f"its prediction table {run_dir}/{table} is read instead"
            if table
            else "that run wrote no prediction table for it"
        )
        return (
            f"anchor {anchor}: cassis.pl not run ({reason}): the standalone CASSIS run of this sample "
            f"({run_dir}/, {entry.get('standalone_method')}) already ran cassis.pl on it with the same input and "
            f"cut-offs; {read}; CASSIS runs once per anchor gene"
        )
    if reason != SKIP_DELIMITED_BY_ANTISMASH:
        return f"anchor {anchor}: cassis.pl not run ({reason})"
    predictions = entry.get("antismash_predictions")
    kept = entry.get("antismash_predictions_kept")
    if predictions == 0:
        outcome = "which predicted no subregion for it"
    elif isinstance(predictions, int):
        outcome = f"which made {predictions} prediction(s) for it, {kept} kept in an antiSMASH region"
    else:
        outcome = "whose predictions are not recorded"
    return (
        f"anchor {anchor}: cassis.pl not run ({reason}): it is the antiSMASH core gene "
        f"{entry.get('antismash_core_gene')} of record {entry.get('antismash_record')}, already delimited by "
        f"antiSMASH's own CASSIS ({entry.get('antismash_method')}), {outcome}; CASSIS runs once per anchor gene"
    )


@dataclass(frozen=True)
class CassisPromoter:
    """One row of ``PROMOTERS/all_promoter_positions.csv`` (1-based inclusive positions)."""

    number: int
    promoter_id: str
    start: int
    end: int
    length: int
    contig: str

    @property
    def genes(self) -> tuple[str, ...]:
        """The gene(s) this promoter belongs to (``A+B`` for a shared promoter)."""
        return tuple(part for part in self.promoter_id.split("+") if part)


@dataclass(frozen=True)
class CassisPrediction:
    """One row of ``<anchor>_all_predictions.csv``: the cluster one motif implies."""

    motif: str
    motif_score: float | None
    first_promoter: int
    last_promoter: int
    first_gene: str
    last_gene: str
    length: int

    @property
    def first_gene_name(self) -> str:
        """Outer gene of the first border (``m/^([^\\+]+)\\+?/``, cassis.pl 2027)."""
        return self.first_gene.split("+")[0]

    @property
    def last_gene_name(self) -> str:
        """Outer gene of the last border (``m/\\+?([^\\+]+)$/``, cassis.pl 2028)."""
        return self.last_gene.split("+")[-1]

    def as_dict(self) -> dict[str, Any]:
        return {
            "motif": self.motif,
            "motif_score": self.motif_score,
            "first_promoter": self.first_promoter,
            "last_promoter": self.last_promoter,
            "first_gene": self.first_gene,
            "last_gene": self.last_gene,
            "length": self.length,
        }


@dataclass(frozen=True)
class CassisBindingSites:
    """One row of ``bs_per_promoter_fimo.csv`` / ``bs_per_promoter_sitar.csv``."""

    number: int
    promoter_id: str
    binding_sites: int
    score: float | None  # lowest FIMO p-value or highest SiTaR score; None for "-"
    contig: str


@dataclass(frozen=True)
class CassisAnnotationRow:
    """One row of the upstream five-column annotation (1-based inclusive)."""

    gene: str
    contig: str
    start: int
    end: int
    strand: str


@dataclass(frozen=True)
class CassisCluster:
    """A cluster the driver reported, with everything read from its files."""

    anchor: str
    cluster_name: str
    result_dir: Path
    first_gene: str
    last_gene: str
    first_promoter: int
    last_promoter: int
    contig: str
    start: int
    end: int
    genes: tuple[str, ...]
    upstream_border_motif: str | None
    downstream_border_motif: str | None
    motif_scores: dict[str, float | None]
    binding_sites: dict[str, list[CassisBindingSites]]
    binding_sites_kind: dict[str, str]
    predictions: tuple[CassisPrediction, ...]

    @property
    def promoter_count(self) -> int:
        return self.last_promoter - self.first_promoter + 1


# ------------------------------------------------------------------------------
# File readers (one per upstream file, each pinned to its writer)
# ------------------------------------------------------------------------------


def _read_tab_table(path: Path) -> tuple[tuple[str, ...], list[list[str]]]:
    """Read a TAB table written by ``cassis.pl`` (Text::CSV quoting understood by ``csv``)."""
    with open(path, encoding="utf-8", errors="replace", newline="") as handle:
        rows = [
            [cell.strip() for cell in row]
            for row in csv.reader(handle, delimiter="\t")
            if row and any(cell.strip() for cell in row)
        ]
    if not rows:
        raise ValueError(f"CASSIS file is empty: {path}")
    return tuple(rows[0]), rows[1:]


def _expect_header(path: Path, header: tuple[str, ...], expected: tuple[str, ...]) -> None:
    if header != expected:
        raise ValueError(
            f"Unrecognised CASSIS header in {path}: {list(header)!r}; expected "
            f"{list(expected)!r} (cassis.pl clone aacb854). Not parsing an unknown layout."
        )


def _expect_columns(path: Path, row: list[str], count: int) -> None:
    if len(row) != count:
        raise ValueError(f"Malformed CASSIS row in {path}: expected {count} columns, got {row!r}")


def _optional_float(value: str) -> float | None:
    if value in ("", CASSIS_NO_VALUE):
        return None
    return float(value)


def read_cassis_predictions(path: str | Path) -> list[CassisPrediction]:
    """Read ``<anchor>_all_predictions.csv``; a header-only file yields ``[]`` (no cluster)."""
    path = Path(path)
    header, rows = _read_tab_table(path)
    _expect_header(path, header, CASSIS_PREDICTIONS_HEADER)
    predictions: list[CassisPrediction] = []
    for row in rows:
        _expect_columns(path, row, len(CASSIS_PREDICTIONS_HEADER))
        motif, score, first_promoter, last_promoter, first_gene, last_gene, length = row
        predictions.append(
            CassisPrediction(
                motif=motif,
                motif_score=_optional_float(score),
                first_promoter=int(first_promoter),
                last_promoter=int(last_promoter),
                first_gene=first_gene,
                last_gene=last_gene,
                length=int(length),
            )
        )
    return predictions


def read_cassis_promoter_positions(path: str | Path) -> list[CassisPromoter]:
    """Read ``PROMOTERS/all_promoter_positions.csv``; row *n* is promoter number *n*."""
    path = Path(path)
    header, rows = _read_tab_table(path)
    _expect_header(path, header, CASSIS_PROMOTER_POSITIONS_HEADER)
    promoters: list[CassisPromoter] = []
    for index, row in enumerate(rows, start=1):
        _expect_columns(path, row, len(CASSIS_PROMOTER_POSITIONS_HEADER))
        number, promoter_id, start, end, length, contig = row
        promoter = CassisPromoter(
            number=int(number),
            promoter_id=promoter_id,
            start=int(start),
            end=int(end),
            length=int(length),
            contig=contig,
        )
        if promoter.number != index:
            raise ValueError(
                f"Promoter numbering gap in {path}: row {index} is numbered {promoter.number}"
            )
        promoters.append(promoter)
    return promoters


def read_cassis_binding_sites(path: str | Path) -> tuple[str, list[CassisBindingSites]]:
    """Read a ``bs_per_promoter_*.csv``; returns ``("fimo" | "sitar", rows)`` after header sniffing."""
    path = Path(path)
    header, rows = _read_tab_table(path)
    kind = CASSIS_BS_PER_PROMOTER_HEADERS.get(header)
    if kind is None:
        raise ValueError(
            f"Unrecognised CASSIS header in {path}: {list(header)!r}; expected one of "
            f"{[list(h) for h in CASSIS_BS_PER_PROMOTER_HEADERS]!r} (cassis.pl 1643-1644)."
        )
    sites: list[CassisBindingSites] = []
    for row in rows:
        _expect_columns(path, row, len(header))
        number, promoter_id, binding_sites, score, contig = row
        sites.append(
            CassisBindingSites(
                number=int(number),
                promoter_id=promoter_id,
                binding_sites=int(binding_sites),
                score=_optional_float(score),
                contig=contig,
            )
        )
    return kind, sites


def read_cassis_annotation(path: str | Path) -> dict[str, CassisAnnotationRow]:
    """Read the upstream five-column annotation into ``{gene: row}`` (cassis.pl 523-556)."""
    path = Path(path)
    rows: dict[str, CassisAnnotationRow] = {}
    with open(path, encoding="utf-8", errors="replace", newline="") as handle:
        for row in csv.reader(handle, delimiter="\t"):
            cells = [cell.strip() for cell in row]
            if not cells or not any(cells) or cells[0][:1] in ("#", "!"):
                continue
            if len(cells) < len(CASSIS_ANNOTATION_COLUMNS):
                raise ValueError(f"Malformed annotation row in {path}: {row!r}")
            gene, contig, start, stop, strand = cells[: len(CASSIS_ANNOTATION_COLUMNS)]
            first, last = int(start), int(stop)
            if first > last:
                first, last = last, first
            rows[gene] = CassisAnnotationRow(gene, contig, first, last, strand)
    if not rows:
        raise ValueError(f"CASSIS annotation holds no gene rows: {path}")
    return rows


# ------------------------------------------------------------------------------
# Assembling the driver's result from its files
# ------------------------------------------------------------------------------


def _border_motifs(result_dir: Path) -> tuple[str | None, str | None]:
    """Motif directory name(s) inside ``<first>_to_<last>/`` (cassis.pl 2058-2130)."""
    upstream: str | None = None
    downstream: str | None = None
    for entry in sorted(result_dir.iterdir()):
        if not entry.is_dir():
            continue
        if entry.name.startswith(CASSIS_UPSTREAM_BORDER_PREFIX):
            upstream = entry.name[len(CASSIS_UPSTREAM_BORDER_PREFIX) :]
        elif entry.name.startswith(CASSIS_DOWNSTREAM_BORDER_PREFIX):
            downstream = entry.name[len(CASSIS_DOWNSTREAM_BORDER_PREFIX) :]
        else:
            upstream = downstream = entry.name
    return upstream, downstream


def _binding_sites_for(result_dir: Path, motifs: set[str]) -> tuple[dict[str, list[CassisBindingSites]], dict[str, str]]:
    sites: dict[str, list[CassisBindingSites]] = {}
    kinds: dict[str, str] = {}
    for motif in sorted(motifs):
        candidates = [
            result_dir / prefix / name
            for prefix in (motif, CASSIS_UPSTREAM_BORDER_PREFIX + motif, CASSIS_DOWNSTREAM_BORDER_PREFIX + motif)
            for name in CASSIS_BS_PER_PROMOTER_FILES
        ]
        for candidate in candidates:
            if candidate.is_file():
                kinds[motif], sites[motif] = read_cassis_binding_sites(candidate)
                break
    return sites, kinds


def _match_result_dir(
    result_dir: Path, predictions: list[CassisPrediction]
) -> tuple[str, str] | None:
    """The ``(first gene, last gene)`` a ``<first>_to_<last>`` directory stands for.

    Upstream picks the most abundant upstream and downstream borders independently, so the
    pair need not appear in one prediction row; both names must appear as a border though.
    """
    firsts = {p.first_gene_name for p in predictions}
    lasts = {p.last_gene_name for p in predictions}
    for first in sorted(firsts, key=len, reverse=True):
        prefix = first + CASSIS_CLUSTER_DIR_SEPARATOR
        if result_dir.name.startswith(prefix) and result_dir.name[len(prefix) :] in lasts:
            return first, result_dir.name[len(prefix) :]
    return None


def read_cassis_anchor_results(
    predictions_csv: str | Path,
    promoters: list[CassisPromoter],
    annotation: dict[str, CassisAnnotationRow],
    notes: list[str] | None = None,
) -> list[CassisCluster]:
    """Assemble the cluster(s) ``cassis.pl`` reported for one anchor from its ``CLUSTER/`` tree.

    ``notes``, when given, receives one sentence for each anchor that gave no cluster (an empty
    prediction table) and for each cluster skipped because it spans contigs (T141): what the
    parser did not turn into a :class:`RawBGC`, so that the report can say it.
    """
    predictions_csv = Path(predictions_csv)
    anchor = predictions_csv.name[: -len(CASSIS_PREDICTIONS_SUFFIX)]
    cluster_dir = predictions_csv.parent
    cluster_name = cluster_dir.parent.name
    predictions = read_cassis_predictions(predictions_csv)
    if not predictions:
        logger.info("CASSIS: no cluster prediction for anchor %s (%s)", anchor, predictions_csv)
        if notes is not None:
            notes.append(
                f"anchor {anchor}: no cluster prediction ({predictions_csv.name} has no rows); the "
                f"run's own log, {cluster_name}/cassis.log, says why (no motif, small contig, ...)"
            )
        return []

    result_dirs = sorted(entry for entry in cluster_dir.iterdir() if entry.is_dir())
    if not result_dirs:
        raise ValueError(
            f"CASSIS run for anchor {anchor!r} lists {len(predictions)} prediction(s) in "
            f"{predictions_csv} but has no CLUSTER/<first>_to_<last>/ result directory: the "
            "cassis.pl results step did not complete. Re-run the anchor."
        )

    scores = {p.motif: p.motif_score for p in predictions}
    clusters: list[CassisCluster] = []
    for result_dir in result_dirs:
        borders = _match_result_dir(result_dir, predictions)
        if borders is None:
            raise ValueError(
                f"CASSIS result directory {result_dir} does not match any border of "
                f"{predictions_csv.name}; the CLUSTER/ tree and the table disagree."
            )
        first_gene, last_gene = borders
        first_rows = [p for p in predictions if p.first_gene_name == first_gene]
        last_rows = [p for p in predictions if p.last_gene_name == last_gene]
        first_promoter = first_rows[0].first_promoter
        last_promoter = last_rows[0].last_promoter
        if not 1 <= first_promoter <= last_promoter <= len(promoters):
            raise ValueError(
                f"CASSIS promoters {first_promoter}-{last_promoter} of anchor {anchor!r} are "
                f"outside the {len(promoters)}-row promoter table."
            )
        span = promoters[first_promoter - 1 : last_promoter]
        if span[0].promoter_id != first_rows[0].first_gene or span[-1].promoter_id != last_rows[0].last_gene:
            raise ValueError(
                f"CASSIS promoter table does not match {predictions_csv.name}: promoters "
                f"{first_promoter}/{last_promoter} are {span[0].promoter_id!r}/"
                f"{span[-1].promoter_id!r}, the table names {first_rows[0].first_gene!r}/"
                f"{last_rows[0].last_gene!r}. Promoter table and predictions come from "
                "different runs."
            )
        contigs = {p.contig for p in span}
        if len(contigs) != 1:
            logger.warning(
                "CASSIS: skipping cluster %s of anchor %s, it spans contigs %s",
                result_dir.name,
                anchor,
                ", ".join(sorted(contigs)),
            )
            if notes is not None:
                notes.append(
                    f"anchor {anchor}: cluster {result_dir.name} skipped, its promoters span "
                    f"contigs {', '.join(sorted(contigs))} (no single interval)"
                )
            continue
        genes = tuple(dict.fromkeys(gene for promoter in span for gene in promoter.genes))
        missing = [gene for gene in genes if gene not in annotation]
        if missing:
            raise ValueError(
                f"CASSIS cluster {result_dir.name} names gene(s) absent from the annotation: "
                f"{', '.join(missing[:5])}"
            )
        upstream_motif, downstream_motif = _border_motifs(result_dir)
        motifs = {m for m in (upstream_motif, downstream_motif) if m}
        sites, kinds = _binding_sites_for(result_dir, motifs)
        clusters.append(
            CassisCluster(
                anchor=anchor,
                cluster_name=cluster_name,
                result_dir=result_dir,
                first_gene=first_gene,
                last_gene=last_gene,
                first_promoter=first_promoter,
                last_promoter=last_promoter,
                contig=contigs.pop(),
                start=min(annotation[g].start for g in genes),
                end=max(annotation[g].end for g in genes),
                genes=genes,
                upstream_border_motif=upstream_motif,
                downstream_border_motif=downstream_motif,
                motif_scores={m: scores.get(m) for m in sorted(motifs)},
                binding_sites=sites,
                binding_sites_kind=kinds,
                predictions=tuple(predictions),
            )
        )
    return clusters


def cassis_cluster_abundance(cluster: CassisCluster) -> tuple[int, int]:
    """How many rows of the anchor's prediction table name each border of ``cluster`` (its first promoter as the first
    promoter of a row, its last promoter as the last): the abundances ``cassis.pl`` prints for it in its results table
    (``5/12 of 14``; ``%count_first_number`` / ``%count_last_number``, lines 1975-1993)."""
    rows = cluster.predictions
    return (
        sum(1 for row in rows if row.first_promoter == cluster.first_promoter),
        sum(1 for row in rows if row.last_promoter == cluster.last_promoter),
    )


def _result_order_key(cluster: CassisCluster) -> tuple[int, int, int, int, str]:
    rows = cluster.predictions
    first_abundance, last_abundance = cassis_cluster_abundance(cluster)
    first_row = next((i for i, row in enumerate(rows) if row.first_promoter == cluster.first_promoter), len(rows))
    last_row = next((i for i, row in enumerate(rows) if row.last_promoter == cluster.last_promoter), len(rows))
    return (-first_abundance, -last_abundance, first_row, last_row, cluster.result_dir.name)


def rank_cassis_clusters(clusters: Sequence[CassisCluster]) -> list[CassisCluster]:
    """The clusters ``cassis.pl`` reported for one anchor, in the order its results table lists them (step 8, lines
    1996-2240; :data:`CASSIS_RESULT_ORDER`).

    ``cassis.pl`` takes the most abundant upstream and downstream borders first (a less abundant level only when every
    cluster of the level before is too short or spans contigs), and within one abundance the borders by the motif score
    of the first prediction that names them; its predictions are sorted by motif score, so that is the earlier row of
    ``<anchor>_all_predictions.csv``. The results table itself goes to stdout only (``cassis.log``), so the order is
    read back from the prediction table: the abundance of each border (:func:`cassis_cluster_abundance`), then the first
    row naming it. Nothing is scored here; the order only says which cluster ``cassis.pl`` lists first.
    """
    return sorted(clusters, key=_result_order_key)


# ------------------------------------------------------------------------------
# Parser
# ------------------------------------------------------------------------------


def _load_manifest(tool_dir: Path) -> dict[str, Any]:
    for candidate in sorted(tool_dir.glob(f"*{CASSIS_MANIFEST_SUFFIX}")):
        data = safe_read_json(candidate)
        if isinstance(data, dict):
            return data
    return {}


def cassis_method_label(manifest: dict[str, Any]) -> str:
    """``upstream:cassis@<clone commit>`` (``unknown`` when the manifest lacks the commit)."""
    version = manifest.get("tool_version") or {}
    commit = version.get("cassis_commit") if isinstance(version, dict) else None
    return upstream_method(CASSIS_TOOL, str(commit)[:7] if commit else "unknown")


class CASSISParser(BaseParser):
    """Reads the clusters ``cassis.pl`` reported under ``results/<sample>/cassis/``."""

    tool_name = "CASSIS"

    def __init__(self) -> None:
        self._notes: list[str] = []

    def run_notes(self) -> list[str]:
        """The anchors ``cassis.pl`` was not run for because antiSMASH's own CASSIS delimited them (T260), then the
        anchors that gave no cluster and the clusters skipped by the last :meth:`parse` (T141), and the clusters that
        are boundary evidence only because another cluster of their anchor has more genes (T369)."""
        return list(self._notes)

    def can_parse(self, tool_dir: Path) -> bool:
        """A directory with a ``cassis.pl`` prediction table, or whose manifest records anchors it skipped (T260: a
        run whose every anchor antiSMASH's CASSIS had delimited ran ``cassis.pl`` on none, and says so)."""
        if not tool_dir.is_dir():
            return False
        if any(
            entry.is_file()
            for entry in tool_dir.glob(f"*/{CASSIS_CLUSTER_SUBDIR}/*{CASSIS_PREDICTIONS_SUFFIX}")
        ):
            return True
        return bool(_load_manifest(tool_dir).get("skipped_anchors"))

    @staticmethod
    def _prediction_tables(tool_dir: Path, manifest: dict[str, Any]) -> list[Path]:
        """The ``<anchor>/CLUSTER/<anchor>_all_predictions.csv`` tables of the directory, less those of the anchors
        the manifest says this run skipped (T260): such a table was left by an earlier run that gave the anchor to
        ``cassis.pl``, and reading it would count the anchor's CASSIS twice (antiSMASH's and that one)."""
        tables = sorted(tool_dir.glob(f"*/{CASSIS_CLUSTER_SUBDIR}/*{CASSIS_PREDICTIONS_SUFFIX}"))
        skipped = manifest.get("skipped_anchors")
        excluded = {
            str(entry.get("anchor")) for entry in (skipped if isinstance(skipped, list) else []) if isinstance(entry, dict)
        }
        return [table for table in tables if table.parent.parent.name not in excluded]

    def parse(
        self,
        tool_dir: Path,
        sample_name: str,
        known_scaffolds: set[str] | None = None,
    ) -> list[RawBGC]:
        self._notes = []
        if not self.can_parse(tool_dir):
            return []
        manifest = _load_manifest(tool_dir)
        skipped = manifest.get("skipped_anchors")
        self._notes.extend(
            skipped_anchor_note(entry) for entry in (skipped if isinstance(skipped, list) else []) if isinstance(entry, dict)
        )
        tables = self._prediction_tables(tool_dir, manifest)
        if not tables:
            return []
        annotation_file = tool_dir / str(manifest.get("annotation_file") or CASSIS_ANNOTATION_FILE)
        promoter_file = tool_dir / CASSIS_PROMOTER_POSITIONS
        for required, what in ((annotation_file, "annotation"), (promoter_file, "promoter table")):
            if not required.is_file():
                raise ValueError(
                    f"CASSIS {what} missing: {required}. The parser needs the upstream inputs "
                    "and PROMOTERS/ table next to the <cluster>/CLUSTER/ trees, as "
                    "`funsuite cassis` writes them."
                )
        annotation = read_cassis_annotation(annotation_file)
        promoters = read_cassis_promoter_positions(promoter_file)
        method = cassis_method_label(manifest)

        raw_bgcs: list[RawBGC] = []
        for predictions_csv in tables:
            clusters = read_cassis_anchor_results(predictions_csv, promoters, annotation, self._notes)
            if clusters:
                raw_bgcs.append(self._anchor_record(clusters, annotation, manifest, method, known_scaffolds))
        return raw_bgcs

    def _anchor_record(
        self,
        clusters: list[CassisCluster],
        annotation: dict[str, CassisAnnotationRow],
        manifest: dict[str, Any],
        method: str,
        known_scaffolds: set[str] | None,
    ) -> RawBGC:
        """The one ``CASSIS`` prediction of an anchor (T369, decision 42): of the clusters ``cassis.pl`` reported for it,
        the one with the most genes (:data:`MOST_GENES_SELECTION`, counted in the gene table ``cassis.pl`` read,
        :func:`annotation_gene_count`), the first of equal ones in ``cassis.pl``'s order (:func:`rank_cassis_clusters`).
        Every cluster stays boundary evidence of that prediction, and a note names the ones that are evidence only."""
        ranked = rank_cassis_clusters(clusters)
        gene_counts = [annotation_gene_count(annotation, c.contig, c.start, c.end) for c in ranked]
        index = most_genes_index(gene_counts)
        if index is None:  # every count is an integer; kept for the type checker
            raise ValueError(f"CASSIS clusters of anchor {ranked[0].anchor!r} have no gene count")
        kept = ranked[index]
        original_id = f"{kept.cluster_name}:{kept.result_dir.name}"
        selection = {
            "method": MOST_GENES_SELECTION,
            "kept": kept.result_dir.name,
            "kept_rank": index + 1,
            "kept_genes": gene_counts[index],
            "result_dirs": len(ranked),
            "order": CASSIS_RESULT_ORDER,
            "candidates": [
                {
                    "result_dir": cluster.result_dir.name,
                    "first_gene": cluster.first_gene,
                    "last_gene": cluster.last_gene,
                    "start": cluster.start,
                    "end": cluster.end,
                    "genes": count,
                    "abundance": list(cassis_cluster_abundance(cluster)),
                }
                for cluster, count in zip(ranked, gene_counts, strict=True)
            ],
        }
        if len(ranked) > 1:
            others = ", ".join(
                f"{cluster.result_dir.name} ({genes_text(count)}, rank {rank})"
                for rank, (cluster, count) in enumerate(zip(ranked, gene_counts, strict=True), start=1)
                if cluster is not kept
            )
            self._notes.append(
                f"anchor {kept.anchor}: cassis.pl reported {len(ranked)} clusters; the one with the most genes, "
                f"{kept.result_dir.name} ({genes_text(gene_counts[index])}, rank {index + 1} in cassis.pl's order), is its "
                f"CASSIS prediction; the other(s) stay boundary evidence only: {others} "
                f"({MOST_GENES_SELECTION}, decision 42)"
            )
        evidence = [self._boundary(cluster, method, original_id) for cluster in ranked]
        return self._to_raw_bgc(kept, manifest, method, known_scaffolds, original_id, selection, evidence)

    @staticmethod
    def _boundary(cluster: CassisCluster, method: str, source_id: str) -> CassisBoundaryEvidence:
        """One cluster as boundary evidence (T259): the kind of record antiSMASH's own CASSIS predictions become
        (``parsers/antismash.py``), so a reader of ``ConsolidatedBGC.cassis_boundary_evidence`` meets both, told apart
        by ``method``. ``source_id`` is the ``CASSIS`` prediction it comes with: the cluster itself, or for a cluster
        that is evidence only, the anchor's prediction (T369). The metadata are what ``cassis.pl`` wrote."""
        return CassisBoundaryEvidence(
            anchor=cluster.anchor,
            start=cluster.start,
            end=cluster.end,
            first_gene=cluster.first_gene,
            last_gene=cluster.last_gene,
            method=method,
            source_tool="CASSIS",
            source_id=source_id,
            metadata={
                "cluster": cluster.cluster_name,
                "result_dir": cluster.result_dir.name,
                "first_promoter": cluster.first_promoter,
                "last_promoter": cluster.last_promoter,
                "promoter_count": cluster.promoter_count,
                "upstream_border_motif": cluster.upstream_border_motif,
                "downstream_border_motif": cluster.downstream_border_motif,
                "motif_scores": cluster.motif_scores,
                "motif_score_type": MOTIF_SCORE_TYPE,
            },
        )

    def _to_raw_bgc(
        self,
        cluster: CassisCluster,
        manifest: dict[str, Any],
        method: str,
        known_scaffolds: set[str] | None,
        original_id: str,
        selection: dict[str, Any],
        evidence: list[CassisBoundaryEvidence],
    ) -> RawBGC:
        in_range = range(cluster.first_promoter, cluster.last_promoter + 1)
        binding_sites = {
            motif: [
                {
                    "promoter": site.number,
                    "promoter_id": site.promoter_id,
                    "binding_sites": site.binding_sites,
                    ("lowest_p_value" if cluster.binding_sites_kind[motif] == "fimo" else "highest_score"): site.score,
                }
                for site in sites
                if site.number in in_range
            ]
            for motif, sites in cluster.binding_sites.items()
        }
        metadata: dict[str, Any] = {
            "anchor": cluster.anchor,
            "cluster": cluster.cluster_name,
            "result_dir": cluster.result_dir.name,
            "first_gene": cluster.first_gene,
            "last_gene": cluster.last_gene,
            "first_promoter": cluster.first_promoter,
            "last_promoter": cluster.last_promoter,
            "promoter_count": cluster.promoter_count,
            "upstream_border_motif": cluster.upstream_border_motif,
            "downstream_border_motif": cluster.downstream_border_motif,
            "motif_scores": cluster.motif_scores,
            "motif_score_type": MOTIF_SCORE_TYPE,
            "binding_sites_per_promoter": binding_sites,
            "predictions_total": len(cluster.predictions),
            "predictions": [p.as_dict() for p in cluster.predictions],
            "boundary_selection": selection,
            "parameters": manifest.get("parameters"),
            "tool_version": manifest.get("tool_version"),
            "citation": manifest.get("citation"),
        }
        return RawBGC(
            tool_name=self.tool_name,
            original_id=original_id,
            scaffold=standardize_scaffold_name(cluster.contig, known_scaffolds),
            start=cluster.start,
            end=cluster.end,
            raw_class="",
            score=None,
            method=method,
            core_genes=[cluster.anchor] if cluster.anchor in cluster.genes else [],
            all_genes=list(cluster.genes),
            cassis_boundary_evidence=evidence,
            metadata=metadata,
        )
