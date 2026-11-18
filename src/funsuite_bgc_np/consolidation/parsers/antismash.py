"""Parser for antiSMASH 8.0 outputs."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from Bio import SeqIO
from Bio.SeqRecord import SeqRecord

from ...antismash_region_comment import AntismashRegionCommentError, read_region_bounds
from ...mibig_blast import kcb_pair_record
from ..models import (
    ANTISMASH_CASSIS_TOOL,
    AntismashCandidate,
    AntismashDonor,
    AntismashProtocluster,
    AntismashStructure,
    CassisBoundaryEvidence,
    upstream_method,
)
from ..ontology import standardize_scaffold_name
from .base import BaseParser, RawBGC, error_text, read_json_report

logger = logging.getLogger(__name__)

# antiSMASH tags every CDS it classified with a `gene_kind` qualifier in the region
# GenBank file; only "biosynthetic" marks a rule-defining (core) gene. Verified against
# antiSMASH 8.0.4 (`antismash/common/secmet/features/cds_feature.py`, which writes the
# `gene_kind` and `sec_met_domain` qualifiers).
_CORE_GENE_KIND = "biosynthetic"
_TAILORING_GENE_KIND = "biosynthetic-additional"
_KCB_SCORE_FIELDS = ("hits", "core_gene_hits", "core_bonus", "synteny_score", "blast_score")

#: The JSON key of antiSMASH's own CASSIS results (``--cassis``, T258): ``CassisResults.to_json`` writes
#: ``{"record_id", "subregions", "promoters", "max_percentage", "max_gap_length"}``
#: (``antismash/detection/cassis/__init__.py``, 8.0.4). ``subregions`` holds every prediction CASSIS made, one
#: ``feature_to_json`` of a ``SubRegion`` each; ``records[].areas[].subregions`` holds only the ones antiSMASH kept in
#: a region after ``filter_subregions`` dropped each prediction lying wholly inside a larger one for the same anchor.
CASSIS_MODULE = "antismash.detection.cassis"
#: The ``aStool`` qualifier antiSMASH gives a CASSIS subregion (``create_subregions``), and the ``tool`` of its entry
#: in ``areas[].subregions``.
_CASSIS_AS_TOOL = "cassis"
#: A location as antiSMASH serialises it, Biopython's ``str(FeatureLocation)``: ``[<start>:<end>](<strand>)``, the
#: start 0-based, the end exclusive, ``<`` / ``>`` marking a fuzzy end taken from a partial gene feature
#: (``"[<75193:>124652](+)"``). A CASSIS subregion is one such interval (``FeatureLocation(left.start, right.end)``).
_SIMPLE_LOCATION = re.compile(r"^\[[<>]?(\d+):[<>]?(\d+)\](?:\([+\-?.]\))?$")


def _region_id(region_number: int) -> str:
    """The ``original_id`` of a region read from the JSON: ``region<NNN>``, numbered per record from 1."""
    return f"region{region_number:03d}"


def _region_gbk_name(record_id: str, region_number: int) -> str:
    """The name antiSMASH gives a region GenBank: ``<record.id>.region<NNN>.gbk``
    (`antismash/common/secmet/features/region/structures.py:write_to_genbank`)."""
    return f"{record_id}.region{region_number:03d}.gbk"


def _kcb_release(data_version: Any) -> Any:
    """The release a KnownClusterBlast ``data_version`` names: antiSMASH writes the directory it read (``5.0``), and where that is
    the MIBiG 5.0rc1 build ``funsuite setup --tools kcb_mibig5`` installed (T536) its manifest says ``5.0rc1 (pre-release)``; any
    other value (antiSMASH's own ``4.0``, none) is kept as recorded."""
    if not isinstance(data_version, str) or not data_version:
        return data_version
    from ...kcb_mibig5 import data_version_label

    return data_version_label(data_version)


def _kcb_top_hit(
    reference: dict[str, Any], scoring: Any, data_version: str | None = None
) -> dict[str, Any]:
    """A ``MibigHit`` record from one antiSMASH KnownClusterBlast ranking entry.

    antiSMASH 8 serialises each entry as ``(reference cluster, score parts)``, the parts
    being ``hits``, ``core_gene_hits``, ``blast_score``, ``synteny_score``,
    ``core_bonus``, ``similarity`` and ``pairings`` (``RegionResult.to_json``,
    ``antismash/modules/clusterblast/results.py:120-133``). They are carried through
    verbatim, in the shape ``mibig_blast.py`` emits; ``score`` is not serialised, so it is
    rebuilt with antiSMASH's formula (``Score.score``, ``data_structures.py:195-200``).
    """
    parts = scoring if isinstance(scoring, dict) else {}
    record: dict[str, Any] = {
        "accession": reference.get("accession"),
        "cluster_label": reference.get("cluster_label"),
        "description": reference.get("description"),
        "compound": reference.get("description"),
        "cluster_type": reference.get("cluster_type"),
        "similarity": parts.get("similarity"),
        # The reference cluster's gene count: the JSON's ``tags`` are the reference locus tags KnownClusterBlast's similarity
        # divides by (``clusters[label].tags``, core.py:517). Absent from an older JSON, then ``None`` (T479).
        "ref_genes_total": len(reference["tags"]) if isinstance(reference.get("tags"), list) else None,
    }
    record.update({key: parts.get(key) for key in _KCB_SCORE_FIELDS})
    score_parts = [parts.get(k) for k in ("hits", "core_bonus", "core_gene_hits", "synteny_score")]
    record["score"] = sum(score_parts) if all(isinstance(v, int) for v in score_parts) else None
    # Each pairing is (query entry "input|c<N>|<loc>|<strand>|<cds name>|<product>",
    # query index, subject fields). The subject's start, end and strand ("+" / "-") are the
    # reference gene's position in its reference cluster (T164); `kcb_pair_record` writes them
    # as `target_start` / `target_end` / `target_strand` (1 / -1), the same as `mibig_blast.py`.
    record["synteny_genes"] = [
        kcb_pair_record(
            str(entry).split("|")[4],
            subject.get("name"),
            subject.get("perc_ident"),
            subject.get("start"),
            subject.get("end"),
            subject.get("strand"),
        )
        for entry, _index, subject in parts.get("pairings", [])
        if len(str(entry).split("|")) > 4 and isinstance(subject, dict)
    ]
    record["data_version"] = data_version
    return record


def _qualifier_values(qualifiers: dict[str, Any]) -> dict[str, Any]:
    """antiSMASH's qualifiers as written, each one-element list unwrapped (``["AFUA_6G09610"]`` -> ``"AFUA_6G09610"``;
    an integer stays an integer, a longer list stays a list)."""
    return {
        str(key): value[0] if isinstance(value, list) and len(value) == 1 else value
        for key, value in qualifiers.items()
    }


def _qualifier_text(qualifiers: dict[str, Any], key: str) -> str | None:
    """The one value of a qualifier as text, or ``None`` when it is missing, empty or not a single value."""
    value = qualifiers.get(key)
    if isinstance(value, list):
        value = value[0] if len(value) == 1 else None
    text = str(value).strip() if value is not None else ""
    return text or None


@dataclass(frozen=True)
class _CassisPrediction:
    """One CASSIS subregion of an antiSMASH run, before it is tied to the region that holds it."""

    start_0: int  # 0-based start, as antiSMASH writes it
    end_0: int  # exclusive end
    anchor: str
    first_gene: str
    last_gene: str
    metadata: dict[str, Any]

    def evidence(self, method: str, region_id: str, in_region: bool) -> CassisBoundaryEvidence:
        """The boundary evidence, in 1-based inclusive coordinates (the one conversion of this record)."""
        return CassisBoundaryEvidence(
            anchor=self.anchor,
            start=self.start_0 + 1,
            end=self.end_0,
            first_gene=self.first_gene,
            last_gene=self.last_gene,
            method=method,
            source_tool="antiSMASH_8",
            source_id=region_id,
            in_antismash_region=in_region,
            metadata=self.metadata,
        )


def _cassis_prediction(feature: Any) -> tuple[_CassisPrediction | None, str | None]:
    """``(prediction, None)`` for one entry of the CASSIS module's ``subregions``, or ``(None, "<why>")``."""
    if not isinstance(feature, dict):
        return None, "is not a feature record"
    qualifiers = feature.get("qualifiers") if isinstance(feature.get("qualifiers"), dict) else {}
    location = str(feature.get("location") or "")
    match = _SIMPLE_LOCATION.match(location)
    if not match:
        return None, f"has no single-interval location ({location!r})"
    start_0, end_0 = int(match.group(1)), int(match.group(2))
    if end_0 <= start_0:
        return None, f"has an empty location ({location!r})"
    anchor = _qualifier_text(qualifiers, "label")
    first_gene = _qualifier_text(qualifiers, "gene_left")
    last_gene = _qualifier_text(qualifiers, "gene_right")
    if not anchor:
        return None, f"at {location} names no anchor gene (no label qualifier)"
    if not first_gene or not last_gene:
        return None, f"of anchor {anchor} names no border gene (gene_left / gene_right)"
    metadata = {"location": location, **_qualifier_values(qualifiers)}
    return _CassisPrediction(start_0, end_0, anchor, first_gene, last_gene, metadata), None


# ------------------------------------------------------------------------------
# antiSMASH's own CASSIS anchors (T260, decision 35)
# ------------------------------------------------------------------------------


@dataclass(frozen=True)
class AntismashCoreGene:
    """A core gene of a record antiSMASH's CASSIS analysed: one of its anchors.

    antiSMASH 8.0.4 seeds CASSIS with every CDS whose gene function is ``CORE`` (``get_anchor_gene_names`` of
    ``antismash/detection/cassis/__init__.py``), which only the rule-based detection (``hmm_detection``, run in the
    stage before CASSIS) sets; the CDS carries it in its ``gene_kind`` qualifier as ``biosynthetic``
    (``GeneFunction.__str__``). ``name`` is the anchor's name in antiSMASH's output (``CDSFeature.get_name``: the
    locus tag, else the gene name, else the protein id; the ``label`` of its CASSIS predictions), ``identifiers`` every
    one of those three the CDS has.
    """

    name: str
    record_id: str
    identifiers: tuple[str, ...]


@dataclass(frozen=True)
class AntismashCassisPrediction:
    """One prediction of antiSMASH's CASSIS, in 1-based inclusive coordinates (``start`` is antiSMASH's 0-based start
    plus 1; its exclusive end is the inclusive end). ``in_antismash_region`` says whether an area of the record lists
    it (antiSMASH keeps a prediction in a region unless a larger one of the same anchor contains it); ``metadata``
    holds the location as written and every qualifier, the ``note`` ("best prediction (most abundant) ...",
    "alternative prediction (n) ...") among them."""

    record_id: str
    anchor: str
    start: int
    end: int
    first_gene: str
    last_gene: str
    in_antismash_region: bool
    metadata: dict[str, Any]


@dataclass
class AntismashCassisAnchors:
    """What an antiSMASH output says about its own CASSIS run (T260): which records CASSIS analysed, their core genes
    (CASSIS's anchors, :class:`AntismashCoreGene`) and every prediction by anchor name, in antiSMASH's order (the best,
    most abundant one first: ``create_subregions``). ``cassis_records`` is empty for a run without ``--cassis`` (the
    module is then absent from every record). ``notes`` names what could not be read."""

    reports: list[str]
    version: str | None
    method: str
    cassis_records: list[str]
    core_genes: list[AntismashCoreGene]
    predictions: dict[str, list[AntismashCassisPrediction]]
    notes: list[str]

    @property
    def cassis_ran(self) -> bool:
        return bool(self.cassis_records)

    def core_gene(self, gene_id: str) -> AntismashCoreGene | None:
        """The core gene ``gene_id`` names (its locus tag, gene name or protein id), or ``None``."""
        for gene in self.core_genes:
            if gene_id in gene.identifiers:
                return gene
        return None


def antismash_report_files(antismash_dir: Path) -> list[Path]:
    """The antiSMASH run reports of an output directory: its ``*.json`` files, by name (antiSMASH writes one per run,
    ``<input name>.json``; the region and ``regions.js`` files are not JSON reports)."""
    return sorted(path for path in Path(antismash_dir).glob("*.json") if path.is_file())


def read_antismash_cassis_anchors(antismash_dir: str | Path) -> AntismashCassisAnchors:
    """Read antiSMASH's own CASSIS anchors and predictions from the JSON report(s) of an antiSMASH output directory.

    Raises ``FileNotFoundError`` when the directory holds no ``*.json`` report and ``ValueError`` when a report cannot
    be read or is not an antiSMASH result: the caller (``cassis.pl``'s anchor filter) cannot tell which anchors
    antiSMASH delimited without it, and guessing either way would run CASSIS twice or not at all. A CASSIS prediction
    that cannot be read is a note.
    """
    directory = Path(antismash_dir)
    reports = antismash_report_files(directory) if directory.is_dir() else []
    if not reports:
        raise FileNotFoundError(
            f"no antiSMASH JSON report in {directory}: the anchors antiSMASH's CASSIS delimited cannot be read "
            "(run antiSMASH on this sample first, or leave the antiSMASH output out)"
        )
    anchors = AntismashCassisAnchors(
        reports=[path.name for path in reports],
        version=None,
        method=upstream_method(ANTISMASH_CASSIS_TOOL, "unknown"),
        cassis_records=[],
        core_genes=[],
        predictions={},
        notes=[],
    )
    for path in reports:
        data, problem = read_json_report(path)
        if problem is None and not (isinstance(data, dict) and isinstance(data.get("records"), list)):
            problem = "is not an antiSMASH result (no top-level 'records' list)"
        if problem is not None:
            raise ValueError(f"{path} {problem}: the anchors antiSMASH's CASSIS delimited cannot be read")
        version = str(data.get("version") or "").strip() or None
        if version and anchors.version is None:
            anchors.version = version
            anchors.method = upstream_method(ANTISMASH_CASSIS_TOOL, version)
        for record in data["records"]:
            if not isinstance(record, dict):
                raise ValueError(f"{path} is not an antiSMASH result (a record is not an object)")
            modules = record.get("modules")
            module = modules.get(CASSIS_MODULE) if isinstance(modules, dict) else None
            if not isinstance(module, dict):
                continue  # antiSMASH ran no CASSIS on this record (a profile without --cassis, a skipped record)
            record_id = str(record.get("id") or "")
            anchors.cassis_records.append(record_id)
            anchors.core_genes.extend(_record_core_genes(record_id, record.get("features")))
            listed = _listed_subregions(record.get("areas"))
            for number, feature in enumerate(module.get("subregions") or [], start=1):
                prediction, why = _cassis_prediction(feature)
                if prediction is None:
                    anchors.notes.append(f"{path.name}: CASSIS prediction {number} of record {record_id} {why}")
                    continue
                key = (prediction.start_0, prediction.end_0, prediction.anchor)
                anchors.predictions.setdefault(prediction.anchor, []).append(
                    AntismashCassisPrediction(
                        record_id=record_id,
                        anchor=prediction.anchor,
                        start=prediction.start_0 + 1,
                        end=prediction.end_0,
                        first_gene=prediction.first_gene,
                        last_gene=prediction.last_gene,
                        in_antismash_region=key in listed,
                        metadata=prediction.metadata,
                    )
                )
    return anchors


def _record_core_genes(record_id: str, features: Any) -> list[AntismashCoreGene]:
    """The CDS features of one record whose ``gene_kind`` is ``biosynthetic`` (antiSMASH's core genes)."""
    genes: list[AntismashCoreGene] = []
    for feature in features if isinstance(features, list) else []:
        if not isinstance(feature, dict) or feature.get("type") != "CDS":
            continue
        qualifiers = feature.get("qualifiers") if isinstance(feature.get("qualifiers"), dict) else {}
        if _qualifier_text(qualifiers, "gene_kind") != _CORE_GENE_KIND:
            continue
        identifiers = tuple(
            dict.fromkeys(
                text for key in ("locus_tag", "gene", "protein_id") if (text := _qualifier_text(qualifiers, key))
            )
        )
        if identifiers:
            genes.append(AntismashCoreGene(name=identifiers[0], record_id=record_id, identifiers=identifiers))
    return genes


def _listed_subregions(areas: Any) -> set[tuple[int, int, str]]:
    """``(start, end, anchor)`` of every CASSIS subregion the areas of one record list (antiSMASH's kept ones)."""
    listed: set[tuple[int, int, str]] = set()
    for area in areas if isinstance(areas, list) else []:
        for sub in (area.get("subregions") or []) if isinstance(area, dict) else []:
            if isinstance(sub, dict) and sub.get("tool") == _CASSIS_AS_TOOL:
                try:
                    listed.add((int(sub["start"]), int(sub["end"]), str(sub["label"])))
                except (KeyError, TypeError, ValueError):
                    continue
    return listed


def _int_or_none(value: Any) -> int | None:
    """``value`` as an int, or ``None`` (a bool, a float with a fraction, text that is not a whole number)."""
    if isinstance(value, bool):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number == value or isinstance(value, str) else None


def area_structure(
    region_id: str,
    area: dict[str, Any],
    ranking: Any,
    *,
    method: str | None,
    data_version: str | None,
    notes: list[str],
) -> AntismashStructure:
    """The structure antiSMASH's JSON gives one region (T443 part c): its protoclusters, candidate clusters and KnownClusterBlast donors.

    ``area`` is one entry of ``records[].areas``: ``protoclusters`` is a dict keyed by the protocluster's number in the area, each
    ``{category, start, end, core_start, core_end, product, tool}``, and ``candidates`` a list of ``{start, end, kind,
    protoclusters}`` whose ``protoclusters`` are those keys (``gather_record_areas``, ``antismash/common/serialiser.py``, 8.0.4).
    Every start is 0-based and every end exclusive, so a 1-based inclusive coordinate is the start plus 1 and the end as it is.
    ``ranking`` is the region's ``knowncluster`` ranking, ``(reference cluster, score parts)`` pairs whose ``pairings`` are
    ``(query entry "input|c<N>|<location>|<strand>|<CDS name>|<product>", index, subject)``; each reference that paired a gene
    is a donor, its genes the CDS names (index 4, as :func:`_kcb_top_hit` reads them) and its ``hit`` the entry as :func:`_kcb_top_hit` makes it
    (T473). An entry that cannot be read is a note in
    ``notes`` naming the region, never dropped silently.
    """
    protoclusters: list[AntismashProtocluster] = []
    raw = area.get("protoclusters")
    for key, entry in sorted((raw or {}).items(), key=lambda item: str(item[0])) if isinstance(raw, dict) else []:
        index = _int_or_none(key)
        values = [_int_or_none(entry.get(name)) if isinstance(entry, dict) else None for name in ("start", "end", "core_start", "core_end")]
        if index is None or index < 0 or not isinstance(entry, dict) or None in values or not entry.get("product"):
            notes.append(f"{region_id}: protocluster {key!r} of the antiSMASH JSON cannot be read, so the split rule does not know it")
            continue
        start, end, core_start, core_end = values
        if end <= start or core_end <= core_start:
            notes.append(f"{region_id}: protocluster {key!r} has an empty location, so the split rule does not know it")
            continue
        protoclusters.append(
            AntismashProtocluster(
                region=region_id, index=index, product=str(entry["product"]), category=str(entry["category"]) if entry.get("category") else None,
                start=start + 1, end=end, core_start=core_start + 1, core_end=core_end,
            )
        )
    protoclusters.sort(key=lambda p: p.index)
    candidates: list[AntismashCandidate] = []
    for number, entry in enumerate(area.get("candidates") or [], start=1):
        start, end = (_int_or_none(entry.get(name)) if isinstance(entry, dict) else None for name in ("start", "end"))
        members = [_int_or_none(k) for k in entry.get("protoclusters") or []] if isinstance(entry, dict) else []
        if not isinstance(entry, dict) or not entry.get("kind") or start is None or end is None or end <= start or None in members:
            notes.append(f"{region_id}: candidate cluster {number} of the antiSMASH JSON cannot be read, so the split rule does not know it")
            continue
        candidates.append(AntismashCandidate(region=region_id, kind=str(entry["kind"]), protoclusters=sorted(members), start=start + 1, end=end))
    donors: list[AntismashDonor] = []
    for item in ranking if isinstance(ranking, list) else []:
        try:
            reference, scoring = item
            genes = list(
                dict.fromkeys(
                    parts[4] for pairing in scoring.get("pairings", []) if len(parts := str(pairing[0]).split("|")) > 4 and parts[4]
                )
            )
            accession = str(reference["accession"])
        except (TypeError, ValueError, KeyError, IndexError, AttributeError):
            notes.append(f"{region_id}: a KnownClusterBlast ranking entry cannot be read, so the split rule does not know it")
            continue
        if not genes:
            continue
        similarity = scoring.get("similarity")
        hit = _kcb_top_hit(reference, scoring, data_version=data_version)
        if method:
            hit["method"] = method
        donors.append(
            AntismashDonor(
                region=region_id, accession=accession, description=reference.get("description") or None,
                similarity=float(similarity) if isinstance(similarity, int | float) and not isinstance(similarity, bool) else None,
                genes=genes, data_version=data_version, hit=hit,
            )
        )
    return AntismashStructure(method=method, protoclusters=protoclusters, candidates=candidates, donors=donors)


class AntiSMASHParser(BaseParser):
    """Parses antiSMASH 8.0 JSON reports and region GenBank records.

    A file the parser cannot read is never dropped silently (T149): :meth:`run_notes` names it
    with the error and says what it cost, and the consolidation records the sentences in
    ``metadata.tool_runs["antiSMASH_8"].notes``, beside the number of predictions the run gave.
    """

    tool_name = "antiSMASH_8"

    def __init__(self) -> None:
        self._notes: list[str] = []

    def run_notes(self) -> list[str]:
        """The files of the last :meth:`parse` that could not be read, each with its error and
        what was lost: a JSON report (the region GenBanks were read instead), a region GenBank of a
        region the JSON lists (the BGC is kept without genes and domains) or one nothing else lists
        (the region is dropped). ``[]`` for output that was read whole.
        """
        return list(self._notes)

    def can_parse(self, tool_dir: Path) -> bool:
        if not tool_dir.is_dir():
            return False
        has_json = any(tool_dir.glob("*.json"))
        has_gbk = any(tool_dir.glob("*.region*.gbk"))
        return has_json or has_gbk

    def parse(
        self,
        tool_dir: Path,
        sample_name: str,
        known_scaffolds: set[str] | None = None,
    ) -> list[RawBGC]:
        self._notes = []
        # The records FunSuite left out of antiSMASH's input (a circular record when CASSIS runs): said in the run's
        # notes, so that "no antiSMASH region" on such a record is never read as antiSMASH having looked at it.
        from ...mining import read_left_out_records

        for record in read_left_out_records(tool_dir):
            length = "" if record.length_bp is None else f", {record.length_bp:,} bp"
            self._notes.append(f"antiSMASH did not analyse record {record.name}{length}: {record.reason}")
        sequence_reports = sorted(tool_dir.glob("*_sequence.json"))
        other_reports = sorted(
            f
            for f in tool_dir.glob("*.json")
            if not f.name.endswith(".region.json") and f not in sequence_reports
        )
        report_unreadable = False
        for jf in sequence_reports + other_reports:
            data, problem = read_json_report(jf)
            if problem:
                self._notes.append(f"{jf.name} {problem}")
                report_unreadable = True
                continue
            if not data or not isinstance(data, dict):
                continue
            region_notes: list[str] = []
            try:
                res = self._parse_json(data, jf, sample_name, known_scaffolds, region_notes)
            except ValueError as exc:  # int() of a malformed coordinate; pydantic's ValidationError
                self._notes.append(f"{jf.name} is not a readable antiSMASH report ({error_text(exc)})")
                report_unreadable = True
                continue
            if res:
                self._notes.extend(region_notes)
                self._log_notes()
                return res

        raw_bgcs = self._parse_region_gbks(
            tool_dir, sample_name, known_scaffolds, after_unreadable_report=report_unreadable
        )
        self._log_notes()
        return raw_bgcs

    def _log_notes(self) -> None:
        """Each note on this module's logger too, so a command-line run shows it beside the
        ``Parsed N prediction(s)`` line (the report holds the same sentences)."""
        for note in self._notes:
            logger.warning("antiSMASH: %s", note)

    def _parse_json(
        self,
        data: dict[str, Any],
        json_path: Path,
        sample_name: str,
        known_scaffolds: set[str] | None,
        notes: list[str],
    ) -> list[RawBGC]:
        """The BGCs of one antiSMASH report; ``notes`` collects what its region GenBanks cost."""
        tool_dir = json_path.parent
        raw_bgcs: list[RawBGC] = []
        records = data.get("records", [])

        # antiSMASH stamps its own version at the top of the JSON; it is the only place a
        # genuine `upstream:antiSMASH@<version>` provenance label can come from. Without it
        # the hits below stay unlabelled rather than claim a version we did not read.
        as_version = str(data.get("version") or "").strip()
        mibig_method = f"upstream:antiSMASH@{as_version}" if as_version else None
        cassis_method = upstream_method(ANTISMASH_CASSIS_TOOL, as_version or "unknown")

        for record in records:
            record_id = str(record.get("id") or sample_name)
            scaffold = standardize_scaffold_name(record_id, known_scaffolds)
            modules = record.get("modules", {})
            knowncluster = modules.get("antismash.modules.clusterblast", {}).get("knowncluster", {})
            kc_results = knowncluster.get("results", [])
            kc_version = _kcb_release(knowncluster.get("data_version"))

            areas = record.get("areas", [])
            cassis_by_area = self._cassis_by_area(record_id, modules, areas, json_path.name, cassis_method, notes)
            for idx, area in enumerate(areas):
                # antiSMASH serialises areas straight from Biopython locations: the start is
                # 0-based inclusive and the end is exclusive. FunSuite stores 1-based
                # inclusive coordinates, so the start gains 1 and the exclusive end already
                # is the 1-based inclusive end.
                start_0 = int(area.get("start", 0))
                end_0 = int(area.get("end", start_0))
                start = start_0 + 1
                end = max(end_0, start)
                products = area.get("products", ["Other"])
                raw_class = ", ".join(products) if isinstance(products, list) else str(products)

                # The JSON areas carry no gene membership at all: antiSMASH 8 serialises
                # protoclusters as category/start/end/core_start/core_end/product/tool only
                # (`antismash/common/serialiser.py:gather_record_areas`). Core genes,
                # cluster genes and secondary-metabolite domains live in the per-region
                # GenBank file, so they are read from there.
                region_number = idx + 1
                original_id = _region_id(region_number)
                gbk_path = self._find_region_gbk(tool_dir, record_id, region_number)
                core_genes: list[str] = []
                all_genes: list[str] = []
                domains: list[dict[str, Any]] = []
                gene_annotations: dict[str, dict[str, Any]] = {}
                if gbk_path is None:
                    problem = f"is not next to {json_path.name}"
                else:
                    gbk_records, problem = self._read_region_records(gbk_path)
                    for rec in gbk_records:
                        self._collect_region_genes(rec, core_genes, all_genes, domains, gene_annotations)
                if problem:
                    # The BGC is real (the JSON lists it): it stays, and says what it lacks.
                    notes.append(
                        f"{_region_gbk_name(record_id, region_number)} {problem}: {original_id} keeps the "
                        "coordinates and class the antiSMASH JSON gives, but its genes, core genes and "
                        "domains are missing"
                    )

                # Top MIBiG hit from KnownClusterBlast
                top_mibig: dict[str, Any] | None = None
                if idx < len(kc_results):
                    ranking = kc_results[idx].get("ranking", [])
                    if ranking:
                        top_mibig = _kcb_top_hit(*ranking[0], data_version=kc_version)
                        if mibig_method:
                            top_mibig["method"] = mibig_method

                protoclusters = area.get("protoclusters", {})
                structure = area_structure(
                    original_id,
                    area,
                    kc_results[idx].get("ranking", []) if idx < len(kc_results) else [],
                    method=mibig_method,
                    data_version=kc_version,
                    notes=notes,
                )
                raw_bgcs.append(
                    RawBGC(
                        tool_name=self.tool_name,
                        original_id=original_id,
                        scaffold=scaffold,
                        start=start,
                        end=end,
                        raw_class=raw_class,
                        core_genes=core_genes,
                        all_genes=all_genes,
                        domains=domains,
                        gene_annotations=gene_annotations,
                        mibig_top_hit=top_mibig,
                        cassis_boundary_evidence=cassis_by_area.get(idx, []),
                        antismash_structure=structure,
                        gbk_path=gbk_path,
                        metadata={
                            "protoclusters_count": len(protoclusters),
                            "products": products,
                        },
                    )
                )

        return raw_bgcs

    @staticmethod
    def _cassis_by_area(
        record_id: str,
        modules: Any,
        areas: list[Any],
        report_name: str,
        method: str,
        notes: list[str],
    ) -> dict[int, list[CassisBoundaryEvidence]]:
        """Each CASSIS prediction of one record as boundary evidence of the region that holds it (T259), by area index.

        The predictions are read from the CASSIS module (:data:`CASSIS_MODULE`), which keeps every one with its
        qualifiers (the border genes, abundances, motifs, the "best" or "alternative" note), rather than from
        ``areas[].subregions``, which lists only the ones antiSMASH kept in a region and only their start, end and
        anchor: a prediction is ``in_antismash_region`` when the area it belongs to lists it (same start, end and
        anchor). It belongs to the region whose span it overlaps: a CASSIS subregion contains its anchor, a core gene
        of that region, and antiSMASH grows a region over every subregion that overlaps it, so there is one. A
        prediction that cannot be read or tied to one region, and an area entry the module does not hold, is a note,
        never dropped silently. ``{}`` for a run without ``--cassis``.
        """
        module = modules.get(CASSIS_MODULE) if isinstance(modules, dict) else None
        if not isinstance(module, dict):
            return {}
        spans: list[tuple[int, int]] = []
        listed: list[set[tuple[int, int, str]]] = []
        for area in areas:
            start_0 = int(area.get("start", 0))
            spans.append((start_0, int(area.get("end", start_0))))
            keys: set[tuple[int, int, str]] = set()
            for sub in area.get("subregions") or []:
                if isinstance(sub, dict) and sub.get("tool") == _CASSIS_AS_TOOL:
                    try:
                        keys.add((int(sub["start"]), int(sub["end"]), str(sub["label"])))
                    except (KeyError, TypeError, ValueError):
                        continue  # not a CASSIS entry antiSMASH writes; nothing of it can be matched
            listed.append(keys)

        by_area: dict[int, list[CassisBoundaryEvidence]] = {}
        held: set[tuple[int, tuple[int, int, str]]] = set()
        for number, feature in enumerate(module.get("subregions") or [], start=1):
            prediction, problem = _cassis_prediction(feature)
            if prediction is None:
                notes.append(
                    f"{report_name}: CASSIS prediction {number} of record {record_id} {problem}, so it is not "
                    "recorded as boundary evidence"
                )
                continue
            key = (prediction.start_0, prediction.end_0, prediction.anchor)
            overlapping = [i for i, (a, b) in enumerate(spans) if prediction.start_0 < b and prediction.end_0 > a]
            listing = [i for i in overlapping if key in listed[i]]
            region = listing[0] if listing else (overlapping[0] if len(overlapping) == 1 else None)
            if region is None:
                where = (
                    "lies in no antiSMASH region"
                    if not overlapping
                    else "overlaps " + ", ".join(_region_id(i + 1) for i in overlapping)
                )
                notes.append(
                    f"{report_name}: CASSIS prediction {number} of record {record_id} (anchor {prediction.anchor}, "
                    f"{prediction.start_0 + 1}-{prediction.end_0}) {where}, so it is not recorded as boundary evidence"
                )
                continue
            by_area.setdefault(region, []).append(
                prediction.evidence(method, _region_id(region + 1), key in listed[region])
            )
            held.add((region, key))
        for region, keys in enumerate(listed):
            for start_0, end_0, anchor in sorted(keys - {key for r, key in held if r == region}):
                notes.append(
                    f"{report_name}: {_region_id(region + 1)} of record {record_id} lists a CASSIS subregion of anchor "
                    f"{anchor} ({start_0 + 1}-{end_0}) that the CASSIS module does not hold, so it is not recorded "
                    "as boundary evidence (its border genes are not known)"
                )
        return by_area

    @staticmethod
    def _find_region_gbk(tool_dir: Path, record_id: str, region_number: int) -> Path | None:
        """Locate the region GenBank antiSMASH wrote for this record and region number.

        antiSMASH names it `<record.id>.region<NNN>.gbk`
        (`antismash/common/secmet/features/region/structures.py:write_to_genbank`).
        The name is matched against a directory listing rather than probed with
        `Path.is_file()`, so a case-insensitive filesystem cannot pass off a
        differently-cased record id as a match.
        """
        expected = _region_gbk_name(record_id, region_number)
        for candidate in sorted(tool_dir.glob(f"*.region{region_number:03d}.gbk")):
            if candidate.name == expected:
                return candidate
        return None

    @staticmethod
    def _read_region_records(gbk_path: Path) -> tuple[list[SeqRecord], str | None]:
        """``(records, None)``, or ``([], "<why>")`` for a region GenBank that cannot be used.

        ``SeqIO.parse`` raises ``ValueError`` for a file cut inside its header or feature table
        ("Premature end of line during features table", "Problem with '<type>' feature") and for
        bad bytes (``UnicodeDecodeError``), ``OSError`` for an unreadable path; it yields no record
        and no error for an empty or non-GenBank file, so that case is checked here. A file cut
        inside the sequence still parses with every feature, which is all that is read from it.
        """
        try:
            records = list(SeqIO.parse(str(gbk_path), "genbank"))
        except (OSError, ValueError) as exc:
            return [], f"cannot be parsed ({error_text(exc)})"
        if not records:
            return [], "holds no GenBank record (it is empty or not a GenBank file)"
        return records, None

    @staticmethod
    def _collect_region_genes(
        rec: SeqRecord,
        core_genes: list[str],
        all_genes: list[str],
        domains: list[dict[str, Any]],
        gene_annotations: dict[str, dict[str, Any]],
    ) -> None:
        """Accumulate gene membership and domains from one region GenBank record."""
        for feat in rec.features:
            if feat.type != "CDS":
                continue
            locus = feat.qualifiers.get("locus_tag", [None])[0]
            if not locus:
                continue
            if locus not in all_genes:
                all_genes.append(locus)
            gene_kind = feat.qualifiers.get("gene_kind", [""])[0]
            if gene_kind == _CORE_GENE_KIND and locus not in core_genes:
                core_genes.append(locus)
            if gene_kind:
                gene_annotations[locus] = {
                    "is_core": gene_kind == _CORE_GENE_KIND,
                    "is_tailoring": gene_kind == _TAILORING_GENE_KIND,
                    "function": gene_kind,
                }
            # `sec_met_domain` holds the rule-detection profile hits antiSMASH found
            # in this CDS, as free text ("<name> (E-value: ..., bitscore: ..., ...)").
            for hit in feat.qualifiers.get("sec_met_domain", []):
                domains.append(
                    {
                        "locus_tag": locus,
                        "domain": " ".join(str(hit).split()),
                        "source": "antiSMASH",
                    }
                )

    @staticmethod
    def _region_span(rec: SeqRecord, source: Path | str | None = None) -> tuple[int, int]:
        """Return the region's 1-based inclusive span in the parent record.

        antiSMASH records the offsets in the `##antiSMASH-Data##` structured comment
        (`antismash/common/secmet/features/region/helpers.py:_build_annotations`), using
        the same Biopython convention as the JSON: `Orig. start` is 0-based inclusive and
        `Orig. end` is exclusive. Biopython parses that block into
        `annotations['structured_comment']['antiSMASH-Data']`, never into `comment`.
        A record without the block is a whole record, so it spans 1..len(rec). A bound antiSMASH wrote
        fuzzy (`Orig. start :: <2273972`, T259) is the number without its marker; a comment that cannot be
        read raises `AntismashRegionCommentError` naming `source` (T442, `antismash_region_comment.py`).
        """
        bounds = read_region_bounds(rec, source)  # fuzzy `<2273972` read, anything unreadable raises (T442)
        if bounds is None:
            return 1, len(rec)
        start, end = bounds.span
        return start, max(end, start)

    def _parse_region_gbks(
        self,
        tool_dir: Path,
        sample_name: str,
        known_scaffolds: set[str] | None = None,
        after_unreadable_report: bool = False,
    ) -> list[RawBGC]:
        """One BGC per region GenBank, for an output no readable JSON describes (T149).

        ``after_unreadable_report`` is True when the JSON reports of ``tool_dir`` could not be read,
        which a note says once: the GenBank carries neither the products beyond the first nor the
        KnownClusterBlast hit nor the protocluster count. A region GenBank that cannot be read is a
        region nothing else lists, so it is dropped and a note names the file and the error.
        """
        raw_bgcs: list[RawBGC] = []
        region_files = sorted(tool_dir.glob("*.region*.gbk"))
        if after_unreadable_report and not region_files:
            self._notes.append(
                "the antiSMASH JSON above could not be read and no region GenBank file is beside it, so "
                "no region was read"
            )
        elif after_unreadable_report:
            self._notes.append(
                f"the antiSMASH JSON above could not be read, so the {len(region_files)} region GenBank "
                "file(s) were read instead: each BGC is named after its file (<record>.regionNNN), its "
                "class is the first product the GenBank records, and the products beyond the first, the "
                "protocluster count and the KnownClusterBlast hit that only the JSON holds are missing"
            )

        cassis_read = 0
        for r_file in region_files:
            records, problem = self._read_region_records(r_file)
            if problem:
                self._notes.append(
                    f"{r_file.name} {problem}: the region is dropped, as no readable antiSMASH JSON lists it"
                )
                continue
            for rec in records:
                candidate_scaff = (
                    r_file.name.split(".region")[0] if ".region" in r_file.name else sample_name
                )
                if known_scaffolds:
                    if candidate_scaff in known_scaffolds:
                        scaffold = candidate_scaff
                    elif rec.id in known_scaffolds:
                        scaffold = rec.id
                    elif len(known_scaffolds) == 1:
                        scaffold = next(iter(known_scaffolds))
                    else:
                        scaffold = standardize_scaffold_name(candidate_scaff, known_scaffolds)
                else:
                    scaffold = candidate_scaff

                try:
                    orig_start, orig_end = self._region_span(rec, r_file)
                except AntismashRegionCommentError as exc:
                    self._notes.append(f"{exc}: the region is dropped, not read from an origin of 0")
                    continue

                raw_class = "Other"
                for feat in rec.features:
                    if feat.type in ("region", "cand_cluster", "protocluster"):
                        prod = feat.qualifiers.get("product", [])
                        if prod:
                            raw_class = prod[0]
                            break

                core_genes: list[str] = []
                all_genes: list[str] = []
                domains: list[dict[str, Any]] = []
                gene_annotations: dict[str, dict[str, Any]] = {}
                self._collect_region_genes(rec, core_genes, all_genes, domains, gene_annotations)
                cassis = self._region_cassis(rec, orig_start, r_file.name, r_file.stem)
                cassis_read += len(cassis)

                raw_bgcs.append(
                    RawBGC(
                        tool_name=self.tool_name,
                        original_id=r_file.stem,
                        scaffold=scaffold,
                        start=orig_start,
                        end=orig_end,
                        raw_class=raw_class,
                        core_genes=core_genes,
                        all_genes=all_genes,
                        domains=domains,
                        gene_annotations=gene_annotations,
                        cassis_boundary_evidence=cassis,
                        gbk_path=r_file,
                    )
                )

        if cassis_read:
            self._notes.append(
                f"the {cassis_read} CASSIS prediction(s) were read from the region GenBank files, which hold only the "
                "subregions antiSMASH kept in its regions: a prediction its containment filter dropped (one lying "
                "wholly inside a larger one for the same anchor) is in the antiSMASH JSON alone"
            )
        return raw_bgcs

    def _region_cassis(
        self, rec: SeqRecord, region_start: int, file_name: str, region_id: str
    ) -> list[CassisBoundaryEvidence]:
        """The CASSIS ``subregion`` features of one region GenBank as boundary evidence (T259), for the fallback.

        A region GenBank holds the subregions antiSMASH kept in that region, each a ``subregion`` feature with
        ``/aStool="cassis"`` and the qualifiers of the JSON's prediction, located on the region record: the
        position in the genome adds the region's ``Orig. start`` (``region_start`` is its 1-based start), and the
        1-based inclusive start of a feature at 0-based ``s`` is ``region_start + s``. The method names the
        antiSMASH version of the file's ``##antiSMASH-Data##`` block. A feature without an anchor or a border gene
        is a note.
        """
        structured = rec.annotations.get("structured_comment") or {}
        version = str((structured.get("antiSMASH-Data") or {}).get("Version") or "").strip()
        method = upstream_method(ANTISMASH_CASSIS_TOOL, version or "unknown")
        evidence: list[CassisBoundaryEvidence] = []
        for feat in rec.features:
            if feat.type != "subregion" or _qualifier_text(feat.qualifiers, "aStool") != _CASSIS_AS_TOOL:
                continue
            anchor = _qualifier_text(feat.qualifiers, "label")
            first_gene = _qualifier_text(feat.qualifiers, "gene_left")
            last_gene = _qualifier_text(feat.qualifiers, "gene_right")
            if not anchor or not first_gene or not last_gene:
                self._notes.append(
                    f"{file_name}: a CASSIS subregion at {int(feat.location.start) + 1}-{int(feat.location.end)} of "
                    "the region names no anchor or border gene (label, gene_left, gene_right), so it is not "
                    "recorded as boundary evidence"
                )
                continue
            try:
                evidence.append(
                    CassisBoundaryEvidence(
                        anchor=anchor,
                        start=region_start + int(feat.location.start),
                        end=region_start - 1 + int(feat.location.end),
                        first_gene=first_gene,
                        last_gene=last_gene,
                        method=method,
                        source_tool="antiSMASH_8",
                        source_id=region_id,
                        in_antismash_region=True,
                        metadata=_qualifier_values(feat.qualifiers),
                    )
                )
            except ValueError as exc:  # pydantic's ValidationError: an empty span
                self._notes.append(
                    f"{file_name}: the CASSIS subregion of anchor {anchor} is not recorded as boundary evidence "
                    f"({error_text(exc)})"
                )
        return evidence
