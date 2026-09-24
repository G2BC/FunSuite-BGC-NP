"""Parser for antiSMASH 8.0 outputs."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from Bio import SeqIO
from Bio.SeqRecord import SeqRecord

from ..ontology import standardize_scaffold_name
from .base import BaseParser, RawBGC, safe_read_json

# antiSMASH tags every CDS it classified with a `gene_kind` qualifier in the region
# GenBank file; only "biosynthetic" marks a rule-defining (core) gene. Verified against
# antiSMASH 8.0.4 (`antismash/common/secmet/features/cds_feature.py`, which writes the
# `gene_kind` and `sec_met_domain` qualifiers).
_CORE_GENE_KIND = "biosynthetic"
_TAILORING_GENE_KIND = "biosynthetic-additional"
_KCB_SCORE_FIELDS = ("hits", "core_gene_hits", "core_bonus", "synteny_score", "blast_score")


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
    """Parses antiSMASH 8.0 JSON reports and region GenBank records."""

    tool_name = "antiSMASH_8"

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
        json_files = list(tool_dir.glob("*_sequence.json")) + [
            f for f in tool_dir.glob("*.json") if not f.name.endswith(".region.json")
        ]
        for jf in json_files:
            try:
                res = self._parse_json(jf, sample_name, known_scaffolds)
                if res:
                    return res
            except (OSError, ValueError, KeyError):
                continue

        return self._parse_region_gbks(tool_dir, sample_name, known_scaffolds)

    def _parse_json(
        self,
        json_path: Path,
        sample_name: str,
        known_scaffolds: set[str] | None = None,
    ) -> list[RawBGC]:
        data = safe_read_json(json_path)
        if not data or not isinstance(data, dict):
            return []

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
                gbk_path = self._find_region_gbk(tool_dir, record_id, region_number)
                core_genes, all_genes, domains, gene_annotations = self._read_region_genes(gbk_path)

                # Top MIBiG hit from KnownClusterBlast
                top_mibig: dict[str, Any] | None = None
                if idx < len(kc_results):
                    ranking = kc_results[idx].get("ranking", [])
                    if ranking:
                        top_mibig = _kcb_top_hit(*ranking[0], data_version=kc_version)
                        if mibig_method:
                            top_mibig["method"] = mibig_method

                protoclusters = area.get("protoclusters", {})
                original_id = f"region{region_number:03d}"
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
        expected = f"{record_id}.region{region_number:03d}.gbk"
        for candidate in sorted(tool_dir.glob(f"*.region{region_number:03d}.gbk")):
            if candidate.name == expected:
                return candidate
        return None

    @classmethod
    def _read_region_genes(
        cls, gbk_path: Path | None
    ) -> tuple[list[str], list[str], list[dict[str, Any]], dict[str, dict[str, Any]]]:
        """Read cluster genes, core genes and sec-met domains from a region GenBank."""
        if gbk_path is None:
            return [], [], [], {}
        try:
            records = list(SeqIO.parse(str(gbk_path), "genbank"))
        except (OSError, ValueError, KeyError):
            return [], [], [], {}

        core_genes: list[str] = []
        all_genes: list[str] = []
        domains: list[dict[str, Any]] = []
        gene_annotations: dict[str, dict[str, Any]] = {}
        for rec in records:
            cls._collect_region_genes(rec, core_genes, all_genes, domains, gene_annotations)
        return core_genes, all_genes, domains, gene_annotations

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
    ) -> list[RawBGC]:
        raw_bgcs: list[RawBGC] = []
        region_files = sorted(tool_dir.glob("*.region*.gbk"))

        for r_file in region_files:
            try:
                for rec in SeqIO.parse(str(r_file), "genbank"):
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
                    self._collect_region_genes(
                        rec, core_genes, all_genes, domains, gene_annotations
                    )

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
            except (OSError, ValueError, KeyError):
                continue

        return raw_bgcs
