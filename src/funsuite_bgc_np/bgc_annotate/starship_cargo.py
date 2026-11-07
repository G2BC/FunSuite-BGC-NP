"""Starship cargo position: where a gene, and where a predicted BGC, lies in the Starship element it is on (T685, board decision 79, the virulence submodule).

``context_ingest`` (T269) writes two context rows from this module's facts, both ``genomic_context`` at **E5, recorded and informing no level and no role**
(``starship_cargo_position`` for a gene, ``starship_cargo_bgc`` for a consolidated BGC; both are in the policies' ``never_informs_level``). A cargo row is a *position*:
it says how the gene or the BGC sits in the element and nothing else. Reading it as a function, a virulence call or an origin is what ``docs/bgc_annotate.md`` §13.10
and §32.8 forbid, with the three points the literature does not establish.

**What FunSuite can delimit.** starfish's element search needs empty insertion sites in other genomes, so a run on one genome delimits no element: ``StarfishCaptain.boundaries``
is ``None`` and the ``sketch`` neighbourhood is never a boundary. Therefore:

* **Gene Prediction input** (``metadata.input_from_step`` ``gene_prediction``): the input record IS the element, as the person gave it. Its identity comes from the
  ``##Starbase-Data##`` comment when the input has one (``starship.parse_starbase_comment``: accession, family, navis, haplotype; every boundary row is kept and none is
  canonical, Starbase OQ-004), else from the record id. The distances are to the record's two ends, and the row says so (``boundary_basis`` ``input_record_ends``). Every gene
  that is not starfish machinery is cargo of it; every consolidated BGC lies in it (``contained``), the whole-sequence BGC of a Gene Prediction run too (``whole_sequence`` true: it is a unit of
  analysis and never a detection).
* **Genome input**: not assessable. No row is written and the annotator's summary says why; the absence of a row is never "not cargo".

**Machinery is not cargo.** A gene that is a starfish captain, a captain-family Pfam candidate, a gene of any of starfish's six family loci (``StarshipComponent``, in whatever
state and at whatever domain coverage), or another model that overlaps such a locus has its own role (``starship_machinery``) or its own unresolved family evidence, and gets no
cargo row. Every position is 1-based inclusive; a distance is the number of bases of the element between the feature and that end.

The module is pure but for :func:`read_input_element`, which reads the two files a Gene Prediction element is made from (Gene Prediction's report and the BGC Mining GenBank's Starbase comment).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..captain_words import reads_step_zero
from ..consolidation.ontology import calculate_interval_overlap
from ..gene_prediction.host_lookup import is_accession, normalise_accession
from ..results_layout import ResultsLayout
from ..starship import captains_of, parse_starbase_comment, starbase_comment_of
from ..step_reports import BGC_MINING_GENBANK, GENE_PREDICTION_REPORT

#: The ``method`` of the two kinds of row: FunSuite's own rule over coordinates the report records (no upstream tool computes a position in an element).
GENE_METHOD = "funsuite-heuristic:starship-cargo-position"
BGC_METHOD = "funsuite-heuristic:starship-cargo-bgc"
#: The version of the rule below (in every row, in the cache key through ``INGEST_VERSION``).
RULE_VERSION = "1"

STEP_0_KIND = "step_0"
GENOME_KIND = "genome"

#: Why a genome input has no cargo row (the annotator's summary and the docs quote it).
GENOME_NOT_ASSESSABLE = (
    "BGC Mining's input is a genome: starfish delimits no Starship element on a single genome (its element search needs empty insertion sites in other genomes), "
    "so the position of a gene or a BGC in an element is not assessable here. No row is written, and the absence of one says nothing about whether a gene is cargo (T685)"
)
#: What the element is on a Gene Prediction input, said in every row.
ELEMENT_BASIS = (
    "the input record of Gene Prediction is the element: it was given as one Starship sequence and FunSuite delimited no boundary; the distances are to the ends of the record, "
    "and Starbase's boundary rows are all kept with none canonical (Starbase OQ-004)"
)
#: The limit of what a position says, in every row (the three points the literature does not establish are in the docs, §13.10).
POSITION_POLICY = (
    "T685, decision 79: a position only, recorded at E5; it changes no role and no level, and says nothing about how the gene arrived or what it does"
)

#: How an element's id was taken.
ID_FROM_STARBASE = "starbase_accession"
ID_FROM_RECORD = "input_record"
BOUNDARY_BASIS = "input_record_ends"

_NOT_RECORDED = {"", "not recorded", "not written", "none", "."}


def _value(text: Any) -> str | None:
    """A Starbase comment value, ``None`` for the words it uses for "nothing here" (``not recorded``)."""
    cleaned = " ".join(str(text if text is not None else "").split())
    return None if cleaned.lower() in _NOT_RECORDED else cleaned


# --------------------------------------------------------------------------- the element


@dataclass(frozen=True)
class StarshipElement:
    """The element of a Gene Prediction input and what anchors a claim about it.

    ``element_id`` is Starbase's accession when the input's comment gives one (``id_source`` ``starbase_accession``), else the record id (``input_record``). ``family`` is the
    comment's ``Family``, never starfish's captain profile (that is a captain's, listed apart as ``captain_families``). ``assembly_accession`` is the accession of the sequence that was
    analysed, the input record (``assembly_accession_basis`` ``input_record``): a claim about cargo is anchored to it and never to the species, because Starships differ among isolates of one
    reference strain. ``host_assembly`` is the comment's ``Host-Assembly`` as recorded, the assembly the Starship was cut from (not analysed here), and ``host_assembly_is_insdc`` says
    whether it is a ``GCA_`` / ``GCF_`` accession. ``start`` / ``end`` are the record's ends (1-based inclusive).
    """

    element_id: str
    id_source: str
    record_id: str
    length_bp: int
    sequence_sha256: str | None
    family: str | None = None
    navis: str | None = None
    haplotype: str | None = None
    starship_id: str | None = None
    starbase_release: str | None = None
    boundary_rows: int = 0
    boundary_row_equals_record: bool = False
    host_assembly: str | None = None
    host_assembly_is_insdc: bool | None = None
    start: int = 1

    @property
    def end(self) -> int:
        return self.start + self.length_bp - 1

    def qualifiers(self) -> dict[str, Any]:
        """What every row says of its element: identity, extent and the basis of the extent, the anchor of the claim and the limit of what it says."""
        return {
            "element_id": self.element_id,
            "element_id_source": self.id_source,
            "element_family": self.family,
            "element_family_source": "starbase_comment" if self.family else "not_recorded",
            "element_navis": self.navis,
            "element_haplotype": self.haplotype,
            "starbase_starship_id": self.starship_id,
            "starbase_release": self.starbase_release,
            "element_start": self.start,
            "element_end": self.end,
            "element_length_bp": self.length_bp,
            "element_basis": ELEMENT_BASIS,
            "boundary_basis": BOUNDARY_BASIS,
            "starbase_boundary_rows": self.boundary_rows,
            "starbase_boundary_row_equals_record": self.boundary_row_equals_record,
            "assembly_accession": self.record_id,
            "assembly_accession_basis": "input_record",
            "input_sequence_sha256": self.sequence_sha256,
            "host_assembly": self.host_assembly,
            "host_assembly_basis": "starbase_comment" if self.host_assembly else "not_recorded",
            "host_assembly_is_insdc": self.host_assembly_is_insdc,
            "rule_version": RULE_VERSION,
            "policy": POSITION_POLICY,
        }


@dataclass(frozen=True)
class InputElementReading:
    """What :func:`read_input_element` found: the ``kind`` of input, the element (``None``: not assessable, and ``why_not`` says why), the captains of the sample (every starfish YR
    call, none "the" captain; ``captains_from`` is ``step0`` or ``bgc_mining`` as ``starship.captains_of`` says), the tree files read and the facts the rows depend on besides the
    consolidated report (in the annotator's cache key)."""

    kind: str
    element: StarshipElement | None = None
    why_not: str | None = None
    captains: tuple[Mapping[str, Any], ...] = ()
    captains_from: str | None = None
    inputs: tuple[str, ...] = ()
    cache_inputs: Mapping[str, Any] = field(default_factory=dict)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _tree_path(path: Path, sample_dir: Path) -> str:
    try:
        return path.resolve().relative_to(sample_dir.resolve()).as_posix()
    except ValueError:
        return str(path)


def read_input_element(
    sample_dir: Path | None,
    metadata: Mapping[str, Any] | None,
    consolidated_captains: Sequence[Mapping[str, Any]] = (),
) -> InputElementReading:
    """The element a sample's input makes, or why there is none.

    A genome input (no ``metadata.input_from_step`` ``gene_prediction``) gives none: the reason is :data:`GENOME_NOT_ASSESSABLE`. A Gene Prediction input needs Gene Prediction's report in the tree (its
    ``input`` block gives the record id, length and sequence hash; its sha256 must be the one BGC Mining recorded, ``metadata.gene_prediction_report_sha256``, or the report is not
    the one the consolidation read) and, when the BGC Mining GenBank carries one, the ``Starbase-Data`` comment. ``consolidated_captains`` are BGC Mining's own starfish calls (the
    fallback ``starship.captains_of`` takes for a Gene Prediction report with no starfish run). Anything unreadable is a reason, never a guess.
    """
    meta = metadata or {}
    if not reads_step_zero(meta):
        return InputElementReading(GENOME_KIND, why_not=GENOME_NOT_ASSESSABLE)
    if sample_dir is None:
        return InputElementReading(STEP_0_KIND, why_not="the input is Gene Prediction's output, but the results tree was not given, so Gene Prediction's report cannot be read for the length of the element")
    layout = ResultsLayout(sample_dir)
    report_path = layout.locate(GENE_PREDICTION_REPORT)
    if not report_path.is_file():
        return InputElementReading(
            STEP_0_KIND,
            why_not=f"Gene Prediction's report ({_tree_path(report_path, sample_dir)}) is not in the results tree, so the length of the element is not known",
        )
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
        if not isinstance(report, dict):
            raise ValueError("the report is not a JSON object")
        block = report.get("input") or {}
        record_id = str(block["record_id"]).strip()
        length = int(block["length_bp"])
        if not record_id or length < 1:
            raise ValueError("the input block names no record or no length")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return InputElementReading(STEP_0_KIND, why_not=f"Gene Prediction's report ({_tree_path(report_path, sample_dir)}) cannot be read for the input record: {exc}")
    report_sha = _sha256_file(report_path)
    recorded = meta.get("gene_prediction_report_sha256")
    if recorded and recorded != report_sha:
        return InputElementReading(
            STEP_0_KIND,
            why_not=(
                f"Gene Prediction's report ({_tree_path(report_path, sample_dir)}) is not the one BGC Mining read (sha256 {report_sha[:12]} against the recorded {str(recorded)[:12]}): "
                "run `funsuite consolidate --from-gene-prediction` again"
            ),
        )
    comment = starbase_comment_of(sample_dir)
    starbase = parse_starbase_comment(comment, length)
    accession = _value((starbase or {}).get("accession"))
    host = _value((starbase or {}).get("host_assembly"))
    rows = (starbase or {}).get("element_features") or []
    element = StarshipElement(
        element_id=accession or record_id,
        id_source=ID_FROM_STARBASE if accession else ID_FROM_RECORD,
        record_id=record_id,
        length_bp=length,
        sequence_sha256=_value(block.get("sequence_sha256")),
        family=_value((starbase or {}).get("family")),
        navis=_value((starbase or {}).get("navis")),
        haplotype=_value((starbase or {}).get("haplotype")),
        starship_id=_value((starbase or {}).get("starship_id")),
        starbase_release=_value((starbase or {}).get("release")),
        boundary_rows=len(rows),
        boundary_row_equals_record=any(row.get("equals_record_length") for row in rows),
        host_assembly=normalise_accession(host) if host and is_accession(host) else host,
        host_assembly_is_insdc=None if not host else is_accession(host),
    )
    captains, captains_from = captains_of(report, [dict(c) for c in consolidated_captains])
    try:
        for call in captains:
            int(call["start"]), int(call["end"]), str(call["contig"])
    except (KeyError, TypeError, ValueError) as exc:
        return InputElementReading(STEP_0_KIND, why_not=f"a starfish captain of {captains_from} has no readable span or record ({exc!r}): the place against the captains cannot be written")
    inputs = [_tree_path(report_path, sample_dir)]
    if comment is not None:
        inputs.append(_tree_path(layout.locate(BGC_MINING_GENBANK), sample_dir))
    cache_inputs = {
        "gene_prediction_report_sha256": report_sha,
        "input_record": record_id,
        "input_length_bp": length,
        "starbase_comment_sha256": hashlib.sha256(json.dumps(starbase, sort_keys=True, default=str).encode("utf-8")).hexdigest() if starbase else None,
        "captains_from": captains_from,
    }
    return InputElementReading(STEP_0_KIND, element, None, tuple(captains), captains_from, tuple(inputs), cache_inputs)


# --------------------------------------------------------------------------- positions


def captain_place(start: int, end: int, captain: Mapping[str, Any]) -> dict[str, Any]:
    """Where the feature ``[start, end]`` lies against one captain, in the words ``CaptainProximity`` uses (consolidation, T77, T192; a test keeps the two equal).

    ``distance_bp`` is ``0`` on overlap or contact, else the gap between the two intervals; ``side`` is ``overlaps`` when they share a base, else ``3prime`` when the feature lies
    downstream of the captain (higher coordinates for a ``+1`` captain, lower for a ``-1`` one) and ``5prime`` otherwise; ``record_side`` is the same fact without the captain's strand
    (``left``, ``right`` or ``overlaps`` on the record).
    """
    c_start, c_end, c_strand = int(captain["start"]), int(captain["end"]), captain.get("strand")
    overlap = calculate_interval_overlap(start, end, c_start, c_end)
    distance = 0 if overlap > 0 else max(start, c_start) - min(end, c_end) - 1
    if overlap > 0:
        side, record_side = "overlaps", "overlaps"
    else:
        downstream = start > c_end if c_strand == 1 else end < c_start
        side = "3prime" if downstream else "5prime"
        record_side = "right" if start > c_end else "left"
    return {"distance_bp": distance, "side": side, "record_side": record_side}


def captain_positions(start: int, end: int, strand: int | None, captains: Sequence[Mapping[str, Any]], contig: str) -> list[dict[str, Any]]:
    """The place of ``[start, end]`` against EVERY captain on ``contig`` (every starfish YR call is a captain and none is the captain), in coordinate order.

    ``strand_relation`` is the feature's strand against the captain's, ``same`` or ``opposite`` from the two recorded strands and ``undetermined`` when either is not recorded (never
    read as forward); ``None`` for a BGC, which has no strand.
    """
    out = []
    for captain in sorted(captains, key=lambda c: (int(c["start"]), int(c["end"]), str(c.get("gene_id")))):
        if captain.get("contig") != contig:
            continue
        place = captain_place(start, end, captain)
        c_strand = captain.get("strand")
        relation: str | None
        if strand is None:  # a BGC has no strand: no relation to a captain's
            relation = None
        elif strand in (1, -1) and c_strand in (1, -1):
            relation = "same" if strand == c_strand else "opposite"
        else:
            relation = "undetermined"
        out.append(
            {
                "captain_gene": captain.get("gene_id"),
                "captain_family": captain.get("captain_family"),
                "captain_start": int(captain["start"]),
                "captain_end": int(captain["end"]),
                "captain_strand": c_strand,
                **place,
                "strand_relation": relation,
            }
        )
    return out


def containment(start: int, end: int, element_start: int, element_end: int) -> tuple[str, int, float] | None:
    """How much of the feature ``[start, end]`` lies in the element: ``("contained", bp, 1.0)`` when all of it, ``("partial", bp, fraction)`` when only a part, ``None`` when none.

    Never rounded to "inside": a feature that crosses an edge is another observation from one the element holds whole, which matters for a BGC whose extent is the union of the
    predictions of several tools. ``fraction`` is the overlapping share of the feature (4 decimals).
    """
    length = end - start + 1
    overlap = calculate_interval_overlap(start, end, element_start, element_end)
    if overlap == 0:
        return None
    return ("contained" if overlap == length else "partial", overlap, round(overlap / length, 4))


def edge_distances(start: int, end: int, element: StarshipElement) -> dict[str, int]:
    """The bases of the element before the feature (``distance_to_element_start_bp``) and after it (``..._end_bp``). Signed: a negative value is how far the feature reaches past that end."""
    return {
        "distance_to_element_start_bp": start - element.start,
        "distance_to_element_end_bp": element.end - end,
    }


def gene_qualifiers(
    element: StarshipElement, contig: str, start: int, end: int, strand: int, captains: Sequence[Mapping[str, Any]], captains_from: str | None
) -> dict[str, Any]:
    """The qualifiers of a ``starship_cargo_position`` row: the element, the gene's place on it, the distances to both ends and the gene's place against every captain.
    The row names its gene by ``locus_tags`` (``context_ingest`` adds it), because a row belongs to a protein and two loci can carry one protein."""
    return {
        **element.qualifiers(),
        "contig": contig,
        "gene_start": start,
        "gene_end": end,
        "gene_strand": strand if strand in (1, -1) else None,
        **edge_distances(start, end, element),
        "captain_positions": captain_positions(start, end, strand, captains, contig),
        "captains_from": captains_from,
        "captain_families": sorted({str(c["captain_family"]) for c in captains if c.get("captain_family")}),
        "machinery": False,
    }


def bgc_qualifiers(
    element: StarshipElement,
    bgc_id: str,
    contig: str,
    start: int,
    end: int,
    whole_sequence: bool,
    captains: Sequence[Mapping[str, Any]],
    captains_from: str | None,
) -> dict[str, Any] | None:
    """The qualifiers of a ``starship_cargo_bgc`` row, or ``None`` when the BGC shares no base with the element.

    ``containment`` is ``contained`` (all of the BGC's extent lies in the element) or ``partial`` with ``overlap_fraction`` and ``overlap_bp``; the extent is the BGC's envelope
    (``max_start`` to ``max_end``, the union of its tools' predictions). ``whole_sequence`` is true for the BGC a Gene Prediction run made of the whole sequence because no tool called one: it is
    trivially contained and is no detection.
    """
    found = containment(start, end, element.start, element.end)
    if found is None:
        return None
    label, overlap_bp, fraction = found
    return {
        **element.qualifiers(),
        "bgc_id": bgc_id,
        "contig": contig,
        "bgc_start": start,
        "bgc_end": end,
        "bgc_extent_basis": "envelope",
        "containment": label,
        "overlap_bp": overlap_bp,
        "overlap_fraction": fraction,
        **edge_distances(start, end, element),
        "captain_positions": captain_positions(start, end, None, captains, contig),
        "captains_from": captains_from,
        "captain_families": sorted({str(c["captain_family"]) for c in captains if c.get("captain_family")}),
        "whole_sequence": whole_sequence,
    }


def element_summary(element: StarshipElement) -> dict[str, Any]:
    """The element as the annotator's summary records it (a short form of :meth:`StarshipElement.qualifiers`)."""
    return {
        "element_id": element.element_id,
        "id_source": element.id_source,
        "family": element.family,
        "navis": element.navis,
        "haplotype": element.haplotype,
        "record_id": element.record_id,
        "length_bp": element.length_bp,
        "boundary_basis": BOUNDARY_BASIS,
        "assembly_accession": element.record_id,
        "assembly_accession_basis": "input_record",
        "host_assembly": element.host_assembly,
        "host_assembly_is_insdc": element.host_assembly_is_insdc,
    }
