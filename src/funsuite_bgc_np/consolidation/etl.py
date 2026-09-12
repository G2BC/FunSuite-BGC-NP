"""BGC-Merge-ETL Engine: Extract, Transform, Merge, and Load."""

from __future__ import annotations

import csv
from datetime import datetime, timezone
from pathlib import Path

from ..base import extract_sample_name
from ..reporting import PipelineReporter
from .genome_io import (
    export_consolidated_genbank,
    load_or_synthesize_genome_records,
    resolve_sample_genome_sources,
)
from .merger import ConsensusMerger
from .models import ConsolidatedSampleReport
from .parsers import (
    AntiSMASHParser,
    CASSISParser,
    CoreFinderParser,
    FBGMParser,
    FunBGCeXParser,
    ICSBGCParser,
    RawBGC,
    RawStarship,
    SMIPSParser,
    StarfishParser,
    TOUCANParser,
)


class ConsolidationEngine:
    """End-to-end BGC Data Consolidation Engine for FungiBGC-View."""

    def __init__(
        self,
        min_overlap_bp: int = 1,
        min_overlap_fraction: float = 0.0,
        starship_distance_cutoff: int = 50000,
    ) -> None:
        self.merger = ConsensusMerger(
            min_overlap_bp=min_overlap_bp,
            min_overlap_fraction=min_overlap_fraction,
            starship_distance_cutoff=starship_distance_cutoff,
        )
        self.parsers = [
            AntiSMASHParser(),
            CoreFinderParser(),
            FBGMParser(),
            TOUCANParser(),
            FunBGCeXParser(),
            SMIPSParser(),
            CASSISParser(),
            ICSBGCParser(),
            StarfishParser(),
        ]

    def consolidate_sample(
        self,
        sample_results_dir: str | Path,
        output_dir: str | Path | None = None,
        assembly_path: str | Path | None = None,
        fasta_path: str | Path | None = None,
        gff_path: str | Path | None = None,
        reporter: PipelineReporter | None = None,
        log_file: Path | None = None,
    ) -> ConsolidatedSampleReport:
        """Execute consensus merging ETL across all available tool results for a sample."""
        sample_dir = Path(sample_results_dir).expanduser().resolve()
        sample_name = extract_sample_name(sample_dir)

        if output_dir is None:
            target_out = sample_dir / "consolidated"
        else:
            out_p = Path(output_dir).expanduser().resolve()
            target_out = out_p if out_p.name == "consolidated" else out_p / "consolidated"

        target_out.mkdir(parents=True, exist_ok=True)

        if reporter:
            reporter.progress(
                f"Starting Step 1 BGC Consensus Merging for sample {sample_name}...",
                log_file=log_file,
            )

        # 1. Locate primary assembly / GenBank for scaffold and gene models, or synthesize from FASTA + GFF3
        sources = resolve_sample_genome_sources(
            sample_dir=sample_dir,
            sample_name=sample_name,
            assembly_path=assembly_path,
            fasta_path=fasta_path,
            gff_path=gff_path,
        )
        assembly_recs, _orig_name, was_synthesized = load_or_synthesize_genome_records(sources)
        primary_scaffolds = set(assembly_recs.keys()) if assembly_recs else set()
        known_scaffolds = primary_scaffolds if primary_scaffolds else {sample_name}

        if was_synthesized and reporter:
            reporter.progress(
                f"GenBank missing from input: synthesized new GenBank collection from {sources.fasta_path.name if sources.fasta_path else 'FASTA'} and {sources.gff_path.name if sources.gff_path else 'GFF3'}",
                log_file=log_file,
            )
        elif sources.gbk_path and reporter:
            reporter.progress(
                f"Loaded primary genomic assembly from {sources.gbk_path.name}",
                log_file=log_file,
            )

        # 2. Extract: parse all tool predictions
        raw_bgcs: list[RawBGC] = []
        starships: list[RawStarship] = []
        tools_detected: list[str] = []

        # Find tool directories under sample_dir
        # Can be sample_dir/<tool>/ or sample_dir itself if tools are subfolders
        tool_folders = [d for d in sample_dir.iterdir() if d.is_dir() and d.name != "consolidated"]

        for parser in self.parsers:
            # Check candidate directories
            matching_dirs = [d for d in tool_folders if parser.tool_name.lower() in d.name.lower() or d.name.lower() in parser.tool_name.lower()]
            if not matching_dirs:
                # Also check direct folder name mapping
                p_slug = parser.tool_name.lower().replace("-", "").replace("_", "")
                matching_dirs = [d for d in tool_folders if p_slug in d.name.lower().replace("-", "").replace("_", "")]

            for d in matching_dirs:
                if parser.can_parse(d):
                    tools_detected.append(parser.tool_name)
                    parsed = parser.parse(d, sample_name, known_scaffolds=known_scaffolds)
                    raw_bgcs.extend(parsed)

                    if isinstance(parser, StarfishParser):
                        starships.extend(parser.parse_starships(d, sample_name, known_scaffolds=known_scaffolds))

                    if reporter:
                        reporter.progress(
                            f"Parsed {len(parsed)} prediction(s) from {parser.tool_name}",
                            log_file=log_file,
                        )

        # 3. Transform & Merge: comBGC consensus algorithm
        consolidated = self.merger.merge(
            raw_bgcs=raw_bgcs,
            starships=starships,
            assembly_record=assembly_recs,
        )

        # 4. Summary metrics
        tier_counts = {"High": 0, "Medium": 0, "Low": 0}
        class_counts: dict[str, int] = {}
        for bgc in consolidated:
            tier_counts[bgc.consensus_tier] = tier_counts.get(bgc.consensus_tier, 0) + 1
            class_counts[bgc.consensus_class] = class_counts.get(bgc.consensus_class, 0) + 1

        primary_assembly_id = next(iter(assembly_recs.keys())) if assembly_recs else sample_name

        report = ConsolidatedSampleReport(
            sample_id=sample_name,
            assembly_id=primary_assembly_id,
            created_at=datetime.now(timezone.utc).isoformat(),
            tools_detected=sorted(set(tools_detected)),
            total_consolidated_bgcs=len(consolidated),
            tier_summary=tier_counts,
            class_summary=class_counts,
            bgcs=consolidated,
            mobilome_elements=[s.model_dump() for s in starships],
            metadata={
                "total_raw_predictions": len(raw_bgcs),
                "total_starships": len(starships),
            },
        )

        # 5. Load / Serialize: JSON, TSV, GFF3, and GenBank outputs
        self._export_json(report, target_out / "fungi_bgc_consolidated.json")
        self._export_tsv(report, target_out / "fungi_bgc_consolidated.tsv")
        self._export_gff3(report, target_out / "fungi_bgc_consolidated.gff3")

        if assembly_recs:
            gbk_out = target_out / "fungi_bgc_consolidated.gbk"
            export_consolidated_genbank(assembly_recs, report, gbk_out)
            if sources.original_stem and sources.original_stem != "fungi_bgc_consolidated":
                alt_gbk = target_out / f"{sources.original_stem}_consolidated.gbk"
                import shutil
                shutil.copyfile(gbk_out, alt_gbk)
            if reporter:
                reporter.progress(
                    f"Exported augmented GenBank assembly with Step 1 annotations to {gbk_out.name}",
                    log_file=log_file,
                )

        if reporter:
            reporter.progress(
                f"Consolidated {len(consolidated)} consensus BGC(s) ({tier_counts['High']} High, "
                f"{tier_counts['Medium']} Medium, {tier_counts['Low']} Low) in {target_out}",
                log_file=log_file,
            )

        return report

    def _export_json(self, report: ConsolidatedSampleReport, output_file: Path) -> None:
        """Write validated JSON database strictly matching schema."""
        with open(output_file, "w", encoding="utf-8") as fh:
            fh.write(report.model_dump_json(indent=2))

    def _export_tsv(self, report: ConsolidatedSampleReport, output_file: Path) -> None:
        """Write tabular summary of consolidated BGCs."""
        headers = [
            "consolidated_id",
            "scaffold",
            "start",
            "end",
            "length_bp",
            "consensus_class",
            "consensus_tier",
            "tool_count",
            "tools",
            "gene_count",
            "core_genes",
            "is_starship_linked",
            "starship_element",
            "starship_distance",
            "cassis_refined_bounds",
            "top_mibig_hit",
        ]
        with open(output_file, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh, delimiter="\t")
            writer.writerow(headers)
            for b in report.bgcs:
                tools = sorted({ev.tool_name for ev in b.tool_predictions})
                core_genes = [g.locus_tag for g in b.genes if g.is_core]
                cassis_str = f"{b.cassis_boundaries[0]}-{b.cassis_boundaries[1]}" if b.cassis_boundaries else "None"
                mibig_desc = (
                    f"{b.mibig_top_hit.get('accession')}: {b.mibig_top_hit.get('description')}"
                    if b.mibig_top_hit
                    else "None"
                )
                writer.writerow(
                    [
                        b.consolidated_id,
                        b.scaffold,
                        b.max_start,
                        b.max_end,
                        b.max_end - b.max_start + 1,
                        b.consensus_class,
                        b.consensus_tier,
                        len(tools),
                        ",".join(tools),
                        len(b.genes),
                        ",".join(core_genes) if core_genes else "None",
                        b.mobilome.is_starship_linked,
                        b.mobilome.element_id or "None",
                        b.mobilome.distance_to_bgc,
                        cassis_str,
                        mibig_desc,
                    ]
                )

    def _export_gff3(self, report: ConsolidatedSampleReport, output_file: Path) -> None:
        """Write GFF3 feature track for genome browsers."""
        with open(output_file, "w", encoding="utf-8") as fh:
            fh.write("##gff-version 3\n")
            for b in report.bgcs:
                tools_str = ",".join(sorted({ev.tool_name for ev in b.tool_predictions}))
                attrs = [
                    f"ID={b.consolidated_id}",
                    f"Name={b.consolidated_id}",
                    f"consensus_class={b.consensus_class}",
                    f"consensus_tier={b.consensus_tier}",
                    f"tools={tools_str}",
                    f"is_starship_linked={b.mobilome.is_starship_linked}",
                ]
                if b.mibig_top_hit:
                    attrs.append(f"mibig_hit={b.mibig_top_hit.get('accession', '')}")
                fh.write(
                    f"{b.scaffold}\tFungiBGC-Consolidate\tgene_cluster\t{b.max_start}\t{b.max_end}\t.\t+\t.\t{';'.join(attrs)}\n"
                )
                for g in b.genes:
                    g_strand = "+" if g.strand >= 0 else "-"
                    g_attrs = [
                        f"ID={b.consolidated_id}_{g.locus_tag}",
                        f"Parent={b.consolidated_id}",
                        f"locus_tag={g.locus_tag}",
                        f"function={g.function}",
                        f"is_core={g.is_core}",
                    ]
                    fh.write(
                        f"{b.scaffold}\tFungiBGC-Consolidate\tCDS\t{g.start}\t{g.end}\t.\t{g_strand}\t.\t{';'.join(g_attrs)}\n"
                    )


def consolidate_sample(
    sample_dir: str | Path,
    output_dir: str | Path | None = None,
    assembly_path: str | Path | None = None,
    fasta_path: str | Path | None = None,
    gff_path: str | Path | None = None,
    reporter: PipelineReporter | None = None,
    log_file: Path | None = None,
    min_overlap_bp: int = 1,
    min_overlap_fraction: float = 0.0,
) -> ConsolidatedSampleReport:
    """Convenience functional interface for sample consolidation."""
    engine = ConsolidationEngine(
        min_overlap_bp=min_overlap_bp,
        min_overlap_fraction=min_overlap_fraction,
    )
    return engine.consolidate_sample(
        sample_results_dir=sample_dir,
        output_dir=output_dir,
        assembly_path=assembly_path,
        fasta_path=fasta_path,
        gff_path=gff_path,
        reporter=reporter,
        log_file=log_file,
    )
