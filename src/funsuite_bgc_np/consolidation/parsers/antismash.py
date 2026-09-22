"""Parser for antiSMASH 8.0 outputs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from Bio import SeqIO

from ..ontology import standardize_scaffold_name
from .base import BaseParser, RawBGC, safe_read_json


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

        raw_bgcs: list[RawBGC] = []
        records = data.get("records", [])

        # antiSMASH stamps its own version at the top of the JSON; it is the only place a
        # genuine `upstream:antiSMASH@<version>` provenance label can come from. Without it
        # the hits below stay unlabelled rather than claim a version we did not read.
        as_version = str(data.get("version") or "").strip()
        mibig_method = f"upstream:antiSMASH@{as_version}" if as_version else None

        for record in records:
            scaffold = standardize_scaffold_name(record.get("id", sample_name), known_scaffolds)
            modules = record.get("modules", {})
            kc_results = (
                modules.get("antismash.modules.clusterblast", {})
                .get("knowncluster", {})
                .get("results", [])
            )

            areas = record.get("areas", [])
            for idx, area in enumerate(areas):
                start = int(area.get("start", 1))
                end = int(area.get("end", start))
                products = area.get("products", ["Other"])
                raw_class = ", ".join(products) if isinstance(products, list) else str(products)

                # Determine core and cluster genes
                core_genes: list[str] = []
                all_genes: list[str] = []
                gene_annotations: dict[str, dict[str, Any]] = {}
                domains: list[dict[str, Any]] = []

                protoclusters = area.get("protoclusters", [])
                proto_items = protoclusters.values() if isinstance(protoclusters, dict) else protoclusters
                for proto in proto_items:
                    if isinstance(proto, dict):
                        for cg in proto.get("core_genes", []):
                            if cg not in core_genes:
                                core_genes.append(cg)

                # Top MIBiG hit from KnownClusterBlast
                top_mibig: dict[str, Any] | None = None
                if idx < len(kc_results):
                    res = kc_results[idx]
                    ranking = res.get("ranking", [])
                    if ranking:
                        top_hit_data, _score = ranking[0]
                        sim_val = None
                        if isinstance(_score, dict):
                            sim_val = _score.get("similarity") or _score.get("blast_score")
                        elif _score is not None:
                            try:
                                sim_val = float(_score)
                            except (ValueError, TypeError):
                                sim_val = None

                        # antiSMASH's own KnownClusterBlast similarity, carried through
                        # verbatim. Never mixed with the FunSuite `funsuite_synteny_score`
                        # produced by mibig_blast.py.
                        top_mibig = {
                            "accession": top_hit_data.get("accession"),
                            "description": top_hit_data.get("description"),
                            "cluster_type": top_hit_data.get("cluster_type"),
                            "similarity": float(sim_val) if sim_val is not None else None,
                        }
                        if mibig_method:
                            top_mibig["method"] = mibig_method

                original_id = f"region{idx + 1:03d}"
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
                        metadata={
                            "protoclusters_count": len(protoclusters),
                            "products": products,
                        },
                    )
                )

        return raw_bgcs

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
                    orig_start = 1
                    orig_end = len(rec)
                    candidate_scaff = r_file.name.split(".region")[0] if ".region" in r_file.name else sample_name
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

                    # Extract Orig. start and Orig. end from record comments
                    for comment in rec.annotations.get("comment", "").split("\n"):
                        if "Orig. start" in comment:
                            try:
                                orig_start = int(comment.split("::")[-1].strip())
                            except ValueError:
                                pass
                        elif "Orig. end" in comment:
                            try:
                                orig_end = int(comment.split("::")[-1].strip())
                            except ValueError:
                                pass

                    raw_class = "Other"
                    core_genes: list[str] = []
                    all_genes: list[str] = []
                    domains: list[dict[str, Any]] = []

                    for feat in rec.features:
                        if feat.type in ("region", "cand_cluster", "protocluster"):
                            prod = feat.qualifiers.get("product", [])
                            if prod:
                                raw_class = prod[0]
                        elif feat.type == "CDS":
                            locus = feat.qualifiers.get("locus_tag", [None])[0]
                            if locus:
                                if locus not in all_genes:
                                    all_genes.append(locus)
                                gene_kind = feat.qualifiers.get("gene_kind", [""])[0]
                                if gene_kind == "biosynthetic" and locus not in core_genes:
                                    core_genes.append(locus)
                                # Pfam domains
                                for pfam in feat.qualifiers.get("sec_met_domain", []):
                                    domains.append(
                                        {"locus_tag": locus, "domain": pfam, "source": "antiSMASH"}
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
                            gbk_path=r_file,
                        )
                    )
            except (OSError, ValueError, KeyError):
                continue

        return raw_bgcs
