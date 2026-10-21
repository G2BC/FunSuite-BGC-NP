"""Parser for the Fungal_ICSBGCs (isocyanide synthase) loci written by ``funsuite icsbgc``.

One :class:`RawBGC` per row of ``<sample>_ics_summary.json`` (or ``.tsv``): the PF05141
anchor gene (``core_genes``, plus the co-anchors merged into the same locus) and, when the
upstream ``cassis.pl`` delimited the locus (T36), the CDS features inside upstream's
first/last gene span (``all_genes``) with ``method = boundary_method = upstream:cassis@<clone
commit>``. A locus ``cassis.pl`` did not delimit is the anchor CDS alone:
``boundary_method = not_computed``, ``metadata.boundary_note`` says why and ``method`` is the
anchor scan's own label (``upstream:pyhmmer-PF05141@<version>``). Summary coordinates are
1-based inclusive. Nothing here scores, extends or trims a locus.

A summary the parser cannot read, and a record it cannot turn into a prediction, are never dropped
silently (T166): :meth:`ICSBGCParser.run_notes` names each one, so that a run whose summary could
not be read is told apart from one whose anchor scan found no anchor gene.

What the run itself left out of its input is named there too (T183): ``funsuite icsbgc`` skips a CDS
with no single strand (a GenBank location whose parts lie on both strands, a GFF3 strand column that
is not ``+`` / ``-``) instead of reading it as forward, and writes the count in the ``notes`` of its
run manifest (:data:`ICSBGC_RUN_MANIFEST`), whose sentences :meth:`ICSBGCParser.run_notes` returns.

CASSIS runs once per anchor gene (T260, decision 35): an anchor that is a core gene of the sample's
antiSMASH run with ``--cassis`` is not given to ``cassis.pl``; its locus takes antiSMASH's own CASSIS
borders (``boundary_method = upstream:antismash-cassis@<version>``, ``metadata.boundary_rule``
:data:`BOUNDARY_RULE_ANTISMASH`, ``metadata.boundary_note`` saying it deviates from Fungal_ICSBGCs), and
the run manifest's ``skipped_anchors`` become one note each (:func:`.cassis.skipped_anchor_note`). Of antiSMASH's
predictions for the anchor, the locus takes the one with the most genes (T369, decision 42:
``metadata.boundary_selection`` ``funsuite-heuristic:most-genes``, ``metadata.boundary_rank`` its place in antiSMASH's
ranking, ``metadata.cassis_predictions`` how many there were). An anchor the
sample's standalone CASSIS run already gave to ``cassis.pl`` with the same input and cut-offs (T321, decision 42) is
not run again either: its locus is read from that run's table by the same first-row rule (``boundary_method`` that
run's ``upstream:cassis@<commit>``, :data:`BOUNDARY_RULE`), and its ``skipped_anchors`` entry (reason
``delimited_by_standalone_cassis``) becomes a note the same way.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from ..models import ANTISMASH_CASSIS_TOOL, METHOD_LABEL_PATTERN
from ..ontology import standardize_scaffold_name
from .base import BaseParser, RawBGC, integer_field, read_json_report, read_tabular_report
from .cassis import skipped_anchor_note

logger = logging.getLogger(__name__)

#: The run manifest ``funsuite icsbgc`` writes last into ``results/<sample>/icsbgc/`` (T71): the options
#: that produced the loci and, since T183, the ``notes`` of the run. The producer
#: (:mod:`funsuite_bgc_np.icsbgc`) imports the name from here, as it does the CASSIS constants.
ICSBGC_RUN_MANIFEST = "funsuite_icsbgc_run.json"

#: How ``funsuite icsbgc`` takes the borders from cassis.pl's table (upstream's
#: ``CassisToClusters.py``); recorded in ``metadata.boundary_rule`` of delimited loci.
BOUNDARY_RULE = (
    "Fungal_ICSBGCs CassisToClusters.py: first row of <anchor>_all_predictions.csv (best "
    "motif score); 'A+B' promoter names reduced to the outer gene"
)
#: How ``funsuite icsbgc`` takes the borders of an anchor antiSMASH's own CASSIS delimited (T260, decision 35);
#: recorded in ``metadata.boundary_rule`` of such loci instead of :data:`BOUNDARY_RULE`.
BOUNDARY_RULE_ANTISMASH = (
    "antiSMASH CASSIS: of the anchor's predictions in the CASSIS module of the antiSMASH JSON, the one with the most "
    "genes as antiSMASH counted them (its 'genes' qualifier), the first of equal ones in antiSMASH's ranking (most "
    "abundant first): FunSuite's rule funsuite-heuristic:most-genes (T369, decision 42), because antiSMASH --cassis "
    "already delimited this antiSMASH core gene and CASSIS runs once per anchor gene (decision 35); a deviation from "
    "Fungal_ICSBGCs, which delimits every anchor with cassis.pl"
)
#: What ``boundary_motif_score`` is, by border producer.
MOTIF_SCORE_TYPE = "MEME motif E-value (lower is better)"
MOTIF_SCORE_TYPE_ANTISMASH = (
    "antiSMASH CASSIS motif_score: the sum of the MEME E-values of the two border motifs (lower is better)"
)


def _as_list(value: Any) -> list[str]:
    """A JSON list, or the comma-joined TSV spelling of it."""
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item) for item in value if item]
    return [part for part in str(value).split(",") if part]


def _optional_float(value: Any) -> float | None:
    try:
        return None if value in (None, "") else float(value)
    except (TypeError, ValueError):
        return None


def _optional_int(value: Any) -> int | None:
    try:
        return None if value in (None, "") else int(value)
    except (TypeError, ValueError):
        return None


def _method_label(value: Any) -> str | None:
    text = str(value) if value not in (None, "") else ""
    return text if METHOD_LABEL_PATTERN.match(text) else None


#: How a JSON value that is not a list of loci is named in a note (a ``dict`` is an "object", ...).
_JSON_KINDS = {dict: "object", str: "string", bool: "boolean", int: "number", float: "number", type(None): "null"}


class ICSBGCParser(BaseParser):
    """Parses ICS BGC isocyanide synthase cluster predictions."""

    tool_name = "icsbgc"

    def __init__(self) -> None:
        self._notes: list[str] = []

    def run_notes(self) -> list[str]:
        """What the last :meth:`parse` has to say about a summary that gave no locus or fewer loci
        than it holds (T141, T166): a scan that wrote an empty summary (no PF05141 anchor gene, so
        ``cassis.pl`` had no locus to delimit), a summary that exists and cannot be read (cut or
        corrupt JSON, bad bytes, an empty file, a TSV the same way) and a record that is not a
        prediction (a ``start`` or ``end`` that is not an integer, or missing). One sentence each.
        The sentences of the run manifest come first (T183): what ``funsuite icsbgc`` left out of its
        input, such as the CDS features with no single strand. ``[]`` when the summary was read whole,
        every record became a locus and the run skipped nothing.
        """
        return list(self._notes)

    def can_parse(self, tool_dir: Path) -> bool:
        if not tool_dir.is_dir():
            return False
        return (
            any(tool_dir.glob("*_ics_summary.tsv"))
            or any(tool_dir.glob("*_ics_summary.json"))
        )

    def parse(
        self,
        tool_dir: Path,
        sample_name: str,
        known_scaffolds: set[str] | None = None,
    ) -> list[RawBGC]:
        self._notes = []
        self._manifest_notes(tool_dir)
        json_files = list(tool_dir.glob("*_ics_summary.json"))
        tsv_files = list(tool_dir.glob("*_ics_summary.tsv"))

        if json_files:
            summary = json_files[0]
            records, problem = read_json_report(summary)
            if problem is None and not isinstance(records, list):
                kind = _JSON_KINDS.get(type(records), type(records).__name__)
                problem = f"holds a JSON {kind}, not the list of loci icsbgc writes"
            if problem is None:
                if not records:
                    self._no_locus(summary)
                return self._parse_records(records, summary.name, sample_name, known_scaffolds)
            # Said before the TSV is tried, with what it cost.
            fallback = (
                f"{tsv_files[0].name} is read instead"
                if tsv_files
                else "there is no TSV summary to read instead, so this run's loci are unknown"
            )
            self._problem(f"{summary.name} {problem}; {fallback}")

        if tsv_files:
            summary = tsv_files[0]
            records, problem = read_tabular_report(summary, delimiter="\t")
            if problem is not None:
                self._problem(f"{summary.name} {problem}; this run's loci are unknown")
            elif not records:
                self._no_locus(summary)
            else:
                return self._parse_records(records, summary.name, sample_name, known_scaffolds)

        return []

    def _manifest_notes(self, tool_dir: Path) -> None:
        """The ``notes`` of the run manifest: what the run left out of its input (T183).

        A directory written before T183 (or by hand) has no manifest, or none with ``notes``: that
        is nothing to say. A manifest that exists and cannot be read is said, because the notes it
        holds are then unknown.
        """
        path = tool_dir / ICSBGC_RUN_MANIFEST
        if not path.is_file():
            return
        manifest, problem = read_json_report(path)
        if problem is not None:
            self._problem(f"{path.name} {problem}; what the run left out of its input is unknown")
            return
        notes = manifest.get("notes") if isinstance(manifest, dict) else None
        if isinstance(notes, list):
            self._notes.extend(str(note) for note in notes if note)
        # T260: the anchors cassis.pl was not run for, because antiSMASH's own CASSIS had delimited them; T321: or
        # because the sample's standalone CASSIS run had already run cassis.pl on them.
        skipped = manifest.get("skipped_anchors") if isinstance(manifest, dict) else None
        if isinstance(skipped, list):
            self._notes.extend(skipped_anchor_note(entry) for entry in skipped if isinstance(entry, dict))

    def _no_locus(self, summary: Path) -> None:
        """The scan ran and wrote a summary with no locus: no anchor gene, so nothing to delimit.
        A normal result, so it is a note and not a warning (T141)."""
        self._notes.append(
            f"{summary.name} holds no locus: the PF05141 anchor scan found no anchor "
            "gene, so cassis.pl had no locus to delimit"
        )

    def _problem(self, note: str) -> None:
        """Input the parser could not use: in :meth:`run_notes`, and on this module's logger so that
        a command-line run shows it beside the ``Parsed N prediction(s)`` line (T166)."""
        self._notes.append(note)
        logger.warning("icsbgc: %s", note)

    def _parse_records(
        self,
        records: list[dict[str, Any]],
        summary_name: str,
        sample_name: str,
        known_scaffolds: set[str] | None = None,
    ) -> list[RawBGC]:
        raw_bgcs: list[RawBGC] = []

        for number, rec in enumerate(records, start=1):
            cluster_id = rec.get("cluster_id", "ics_cluster")
            contig = rec.get("contig", sample_name)
            scaffold = standardize_scaffold_name(str(contig), known_scaffolds)

            start, problem = integer_field(rec, "start", 1)
            end = None
            if problem is None:
                end, problem = integer_field(rec, "end", start)
            if problem is not None:
                # A TSV row cut before its cluster_id column has none to name.
                which = cluster_id if cluster_id else f"#{number}"
                self._problem(f"{summary_name} record {which} is not a prediction: {problem}")
                continue

            anchor = rec.get("anchor_locus_tag")
            co_anchors = _as_list(rec.get("co_anchor_locus_tags"))
            core_genes = [str(anchor), *co_anchors] if anchor else co_anchors

            # Delimited loci list every CDS inside the cassis.pl span; anchor-only loci (and
            # summaries written before T36) name the anchor and the two boundary genes.
            all_genes = _as_list(rec.get("gene_locus_tags")) or list(
                dict.fromkeys(
                    str(g)
                    for g in (anchor, rec.get("boundary_start_gene"), rec.get("boundary_end_gene"))
                    if g
                )
            )

            anchor_method = _method_label(rec.get("anchor_method"))
            boundary_method = _method_label(rec.get("boundary_method"))
            delimited = bool(boundary_method and boundary_method.startswith("upstream:"))
            by_antismash = bool(boundary_method and boundary_method.startswith(f"upstream:{ANTISMASH_CASSIS_TOOL}@"))
            metadata: dict[str, Any] = {
                "anchor_method": anchor_method,
                "boundary_method": boundary_method,
                "anchor_evalue": _optional_float(rec.get("anchor_evalue")),
                "boundary_start_gene": rec.get("boundary_start_gene") or None,
                "boundary_end_gene": rec.get("boundary_end_gene") or None,
                "boundary_motif": rec.get("boundary_motif") or None,
                "boundary_motif_score": _optional_float(rec.get("boundary_motif_score")),
                "boundary_motif_score_type": MOTIF_SCORE_TYPE_ANTISMASH if by_antismash else MOTIF_SCORE_TYPE,
                "cassis_predictions": _optional_int(rec.get("cassis_predictions")),
                "boundary_selection": _method_label(rec.get("boundary_selection")),
                "boundary_rank": _optional_int(rec.get("boundary_rank")),
                "boundary_note": rec.get("boundary_note") or None,
                "boundary_rule": (BOUNDARY_RULE_ANTISMASH if by_antismash else BOUNDARY_RULE) if delimited else None,
                "co_anchor_locus_tags": co_anchors,
                "gene_count": _optional_int(rec.get("gene_count")),
            }

            raw_bgcs.append(
                RawBGC(
                    tool_name=self.tool_name,
                    original_id=cluster_id,
                    scaffold=scaffold,
                    start=start,
                    end=end,
                    raw_class="Isocyanide",
                    score=_optional_float(rec.get("anchor_score")),
                    method=boundary_method if delimited else anchor_method,
                    core_genes=core_genes,
                    all_genes=all_genes,
                    metadata=metadata,
                )
            )

        return raw_bgcs
