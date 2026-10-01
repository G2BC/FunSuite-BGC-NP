"""Parser for antiSMASH 8.0 outputs."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from Bio import SeqIO
from Bio.SeqRecord import SeqRecord

from ..ontology import standardize_scaffold_name
from .base import BaseParser, RawBGC

logger = logging.getLogger(__name__)

# antiSMASH tags every CDS it classified with a `gene_kind` qualifier in the region
# GenBank file; only "biosynthetic" marks a rule-defining (core) gene. Verified against
# antiSMASH 8.0.4 (`antismash/common/secmet/features/cds_feature.py`, which writes the
# `gene_kind` and `sec_met_domain` qualifiers).
_CORE_GENE_KIND = "biosynthetic"
_TAILORING_GENE_KIND = "biosynthetic-additional"
_KCB_SCORE_FIELDS = ("hits", "core_gene_hits", "core_bonus", "synteny_score", "blast_score")
# A Biopython parse error quotes the feature it stopped in, which can run to many lines.
_MAX_ERROR_CHARS = 200


def _error_text(exc: BaseException) -> str:
    """``<type>: <message>`` on one line and at most ``_MAX_ERROR_CHARS`` long (T149)."""
    message = " ".join(str(exc).split())
    if len(message) > _MAX_ERROR_CHARS:
        message = message[: _MAX_ERROR_CHARS - 3].rstrip() + "..."
    return f"{type(exc).__name__}: {message}"


def _region_gbk_name(record_id: str, region_number: int) -> str:
    """The name antiSMASH gives a region GenBank: ``<record.id>.region<NNN>.gbk``
    (`antismash/common/secmet/features/region/structures.py:write_to_genbank`)."""
    return f"{record_id}.region{region_number:03d}.gbk"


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
    }
    record.update({key: parts.get(key) for key in _KCB_SCORE_FIELDS})
    score_parts = [parts.get(k) for k in ("hits", "core_bonus", "core_gene_hits", "synteny_score")]
    record["score"] = sum(score_parts) if all(isinstance(v, int) for v in score_parts) else None
    # Each pairing is (query entry "input|c<N>|<loc>|<strand>|<cds name>|<product>",
    # query index, subject fields).
    record["synteny_genes"] = [
        {
            "source_locus": str(entry).split("|")[4],
            "target_locus": subject.get("name"),
            "identity": subject.get("perc_ident"),
        }
        for entry, _index, subject in parts.get("pairings", [])
        if len(str(entry).split("|")) > 4 and isinstance(subject, dict)
    ]
    record["data_version"] = data_version
    return record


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
        sequence_reports = sorted(tool_dir.glob("*_sequence.json"))
        other_reports = sorted(
            f
            for f in tool_dir.glob("*.json")
            if not f.name.endswith(".region.json") and f not in sequence_reports
        )
        report_unreadable = False
        for jf in sequence_reports + other_reports:
            data, problem = self._read_report(jf)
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
                self._notes.append(f"{jf.name} is not a readable antiSMASH report ({_error_text(exc)})")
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

    @staticmethod
    def _read_report(json_path: Path) -> tuple[Any, str | None]:
        """``(data, None)``, or ``(None, "<why>")`` for a report that cannot be read.

        ``json.load`` raises ``JSONDecodeError`` for a cut or corrupt file and ``UnicodeDecodeError``
        for bad bytes (both are ``ValueError``), ``OSError`` for an unreadable one; an empty file
        is a ``JSONDecodeError`` too, but is named as what it is.
        """
        try:
            if json_path.stat().st_size == 0:
                return None, "is empty (0 bytes)"
            with open(json_path, encoding="utf-8") as fh:
                return json.load(fh), None
        except (OSError, ValueError) as exc:
            return None, f"cannot be read ({_error_text(exc)})"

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

        for record in records:
            record_id = str(record.get("id") or sample_name)
            scaffold = standardize_scaffold_name(record_id, known_scaffolds)
            modules = record.get("modules", {})
            knowncluster = modules.get("antismash.modules.clusterblast", {}).get("knowncluster", {})
            kc_results = knowncluster.get("results", [])
            kc_version = knowncluster.get("data_version")

            areas = record.get("areas", [])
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
                original_id = f"region{region_number:03d}"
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
                        gbk_path=gbk_path,
                        metadata={
                            "protoclusters_count": len(protoclusters),
                            "products": products,
                        },
                    )
                )

        return raw_bgcs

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
            return [], f"cannot be parsed ({_error_text(exc)})"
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
    def _region_span(rec: SeqRecord) -> tuple[int, int]:
        """Return the region's 1-based inclusive span in the parent record.

        antiSMASH records the offsets in the `##antiSMASH-Data##` structured comment
        (`antismash/common/secmet/features/region/helpers.py:_build_annotations`), using
        the same Biopython convention as the JSON: `Orig. start` is 0-based inclusive and
        `Orig. end` is exclusive. Biopython parses that block into
        `annotations['structured_comment']['antiSMASH-Data']`, never into `comment`.
        A record without the block is a whole record, so it spans 1..len(rec).
        """
        structured = rec.annotations.get("structured_comment") or {}
        as_data = structured.get("antiSMASH-Data") or {}

        def _read(key: str) -> int | None:
            value = as_data.get(key)
            if value is None:
                return None
            try:
                return int(str(value).strip())
            except ValueError:
                return None

        orig_start = _read("Orig. start")
        orig_end = _read("Orig. end")
        if orig_start is None and orig_end is None:
            return 1, len(rec)
        start = (orig_start or 0) + 1
        end = orig_end if orig_end is not None else (orig_start or 0) + len(rec)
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

                orig_start, orig_end = self._region_span(rec)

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
                        gbk_path=r_file,
                    )
                )

        return raw_bgcs
