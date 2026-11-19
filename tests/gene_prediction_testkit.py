"""Builders of Gene Prediction reports for the tests (T547): the contract tests, the status tests and the web's golden file.

**Nothing here is real data and no tool wrote it.** The input is an invented 80,000 bp record with checksums of fixed text, the
proteins are invented strings (the models do not translate), and the tools' versions and parameters are the ones the specification
names (``docs/gene_prediction.md`` §4), written by hand. The point is the shape of the contract and the status each case gives, through
the same functions a producer uses (:func:`funsuite_bgc_np.gene_prediction.report.finalize_report`).

:func:`scenarios` builds the four reports that ``web/src/tests/genePrediction.report.json`` holds (a complete combined run with every part
of the record, a degraded one, one with zero genes and a failed single-predictor one). ``tests/test_gene_prediction_report.py`` fails when
the committed file differs from what this module builds; ``python tests/gene_prediction_testkit.py`` rewrites it.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from funsuite_bgc_np.annotation_contract import sequence_key
from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.consolidation.models import (
    CurationRecord,
    EvidenceFile,
    EvidenceSetRecord,
    FamilyCandidateScore,
    FamilyChoice,
    FamilyDomainRecord,
    FamilyLocusRecord,
    GenePredictionInput,
    GenePredictionMember,
    GenePredictionReport,
    GenePredictionSegment,
    GenePredictorRun,
    HostAnnotation,
    HostFetch,
    HostIdentityCheck,
    HostLookupAttempt,
    HostModelsRecord,
    HostPlacement,
    HostValidation,
    LesionLocus,
    PredictedGene,
    PredictedGeneFamily,
    PredictedGeneSource,
    PredictedGeneSupport,
    ProjectedFrom,
    PfamDomainLocus,
    PfamScanRecord,
    RejectedModel,
    RelatedSpeciesFallback,
    RelatedSpeciesRecord,
    StarfishCaptain,
    StarfishFamilyLocus,
    StarfishStepRecord,
    StepStatusReason,
    UncuratedDomain,
    UnsupportedCandidate,
)
from funsuite_bgc_np.gene_prediction.report import finalize_report
from funsuite_bgc_np.gene_prediction.genes_per_tool import GENES_PER_TOOL_KEY, stamp_runs
from funsuite_bgc_np.gene_prediction.genes_per_tool import rule_record as genes_per_tool_record

#: The Gene Prediction policy version of the day (T562 moves it with the evidence sets): the test reports follow the defaults, never a literal.
POLICY_VERSION = TOOL_DEFAULTS["gene_prediction"]["policy_version"]


GOLDEN = Path(__file__).resolve().parents[1] / "web" / "src" / "tests" / "genePrediction.report.json"
#: The summaries the server's merge puts in the dataset for the same four reports (T553): what the web's Gene Prediction page is tested against.
SUMMARY_GOLDEN = Path(__file__).resolve().parents[1] / "web" / "src" / "tests" / "genePrediction.summary.json"

CREATED_AT = "2026-10-29T12:00:00+00:00"
RECORD_ID = "SYN000001.1"
LENGTH_BP = 80_000


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def key(protein: str) -> str:
    return sequence_key(protein)


def input_block(record_id: str = RECORD_ID, length: int = LENGTH_BP) -> GenePredictionInput:
    return GenePredictionInput(
        path=f"/data/synthetic/{record_id}.gbk",
        file_format="genbank",
        record_id=record_id,
        length_bp=length,
        file_sha256=sha("synthetic input file"),
        sequence_sha256=sha("synthetic input sequence"),
        non_acgt_bp=12,
        organism="synthetic construct",
        taxonomy=["other sequences", "artificial sequences"],
        tax_id="taxon:32630",
    )


def member(tool: str, label: str, role: str = "predictor", **flags: bool) -> GenePredictionMember:
    """A strategy member that is installed and ran, unless ``flags`` say otherwise."""
    return GenePredictionMember(tool=tool, label=label, role=role, **{"installed": True, "run": True, **flags})  # type: ignore[arg-type]


def opted_out(tool: str, label: str) -> GenePredictionMember:
    return member(tool, label, installed=False, run=False, opted_out=True)


def run(tool: str, label: str, role: str = "predictor", state: str = "answered", **fields: Any) -> GenePredictorRun:
    return GenePredictorRun(tool=tool, label=label, role=role, state=state, **fields)  # type: ignore[arg-type]


def failure(reason: str) -> list[StepStatusReason]:
    return [StepStatusReason(reason=reason, count=1)]


def gene(tag: str, start: int, end: int, strand: int, protein: str, *parts: tuple[int, int, int | None], **fields: Any) -> PredictedGene:
    """A kept gene; ``parts`` are its CDS segments as ``(start, end, phase)`` (one segment spanning the gene by default)."""
    segments = [GenePredictionSegment(start=a, end=b, phase=p) for a, b, p in (parts or ((start, end, 0),))]  # type: ignore[arg-type]
    return PredictedGene(
        locus_tag=tag, start=start, end=end, strand=strand, segments=segments, protein_key=key(protein), **fields  # type: ignore[arg-type]
    )


#: The protein a ``homology_projected`` gene of the complete report was projected from (T566): a fetched RefSeq protein of an annotated assembly of the input's genus.
PROJECTED = ProjectedFrom(
    protein="XP_000000001.1", organism="Synthetica relativa SYN 2", taxon_id="9000002", source="ncbi", assembly_accession="GCF_000000002.1", rank="same_genus",
    identity=0.8123, query_coverage=0.9871, references=2, alignment_id="XP_000000001.1:1",
)


def complete_report() -> GenePredictionReport:
    """A combined run in which every tool answered but ANNEVO, which the user opted out of at setup, with a record of every part."""
    sources = [
        PredictedGeneSource(tool="geneml", method="upstream:geneml@1.3.2", candidate_id="geneml_g1.t1"),
        PredictedGeneSource(tool="tiberius", method="upstream:tiberius@2.0.9", candidate_id="tiberius.1"),
    ]
    genes = [
        gene(
            "SYN000001.1_g00010", 1, 420, 1, "MSTNPKPQRKTKRNTNRRPQDVKFPGGGQIVTCDQRF", (1, 420, 1),
            codon_start=2, partial_5=True, flags=["boundary_partial"], sources=sources[:1],
            support=PredictedGeneSupport(predictors_agreeing=1, protein_alignments_intact=0, protein_alignments_lesion=0),
            family=PredictedGeneFamily(families=["tyr"], domain_coverage=0.97, profile="prometheusFam", choice="kept", site="FC001"),
        ),
        gene(
            "SYN000001.1_g00020", 1200, 2100, -1, "MAHLLIGVSGSGKSTLAQLLAEEYGWKQLSAGDLLRAEVNA",
            (1200, 1500, 0), (1600, 2100, 1), sources=sources,
            support=PredictedGeneSupport(predictors_agreeing=2, protein_alignments_intact=3, protein_alignments_lesion=0),
        ),
        gene(
            "SYN000001.1_g00030", 5000, 5900, 1, "MKXLVVAGTDRASNFGARQ", sources=sources, flags=["ambiguous_residues"],
            support=PredictedGeneSupport(predictors_agreeing=2, protein_alignments_intact=1, protein_alignments_lesion=1),
        ),
        gene(
            "SYN000001.1_g00040", 79_400, 80_000, 1, "MTKPQILEHARLQ", partial_3=True, flags=["boundary_partial"], sources=sources[1:],
            support=PredictedGeneSupport(predictors_agreeing=1),
        ),
        gene(
            "SYN000001.1_g00050", 60_600, 61_200, 1, "MTSDQRTLAAEFRKIVPHGE", sources=[PredictedGeneSource(tool="homology_projected", method="upstream:miniprot@0.18-r281", candidate_id="proj:XP_000000001.1:1")],
            support=PredictedGeneSupport(predictors_agreeing=0, protein_alignments_intact=2), curation="homology_projected", projected_from=PROJECTED,
        ),
    ]
    report = GenePredictionReport(
        sample_id="SYN000001",
        created_at=CREATED_AT,
        input=input_block(),
        max_sequence_bp_used=1_192_580,
        strategy="combined",
        policy_version=POLICY_VERSION,
        strategy_members=[
            member("geneml", "geneML"),
            member("tiberius", "Tiberius"),
            opted_out("annevo", "ANNEVO"),
            member("metaeuk", "MetaEuk", "protein_evidence"),
            member("miniprot", "miniprot", "protein_evidence"),
            member("tsebra", "TSEBRA", "consensus"),
            member("projection", "Related-species projection", "projection"),
            member("starfish", "starfish (gene families)", "family_finder"),
            member("pfam", "Pfam domain scan", "domain_scan"),
        ],
        predictors=[
            run(
                "geneml", "geneML", method="upstream:geneml@1.3.2", version="1.3.2", model_sha256=sha("geneml model"), argv=["geneml", "--input", "input.fasta"],
                parameters={"threshold_mode": "fixed 0.5 (<100 kb)", "threshold": 0.5}, genes_called=4, wall_time_s=41.5, raw_dir="raw/geneml",
            ),
            run(
                "tiberius", "Tiberius", method="upstream:tiberius@2.0.9", version="2.0.9", model_name="fungi", model_sha256=sha("tiberius fungi"),
                parameters={"chunk_length": 100_080, "gzip_input": True}, genes_called=3, wall_time_s=88.0, raw_dir="raw/tiberius",
            ),
            # evidence only: a MetaEuk model is never a gene, so it proposes no count (T563); its run record holds the number of models it made (``predictions``, T790)
            run("metaeuk", "MetaEuk", "protein_evidence", method="upstream:metaeuk@7-bba0d80", version="7-bba0d80", parameters={"threads": 3, "predictions": 12}),
            run("miniprot", "miniprot", "protein_evidence", method="upstream:miniprot@0.18-r281", version="0.18-r281", parameters={"threads": 3, "candidates": 9}),
            run(
                "tsebra", "TSEBRA", "consensus", required=True, method="upstream:tsebra@1.1.2.5", version="1.1.2.5",
                note="2 predictors combined; 1 candidate without support set aside",
            ),
            run(
                "projection", "Related-species projection", "projection", method="funsuite-heuristic:related-species-projection", genes_called=1, wall_time_s=95.0,
                note="closeness ranked; 7 complete intact projected model(s): 5 overlap a kept model (protein evidence only), 0 rejected by the gate, 1 lost to a better projection, 1 adopted; NCBI fallback used",
            ),
            run(
                "starfish", "starfish (gene families)", "family_finder", method="upstream:starfish@1.1.0", version="1.1.0", raw_dir="starfish",
                note="2 family locus/loci; 1 candidate captain(s) on 1 Gene Prediction gene(s) and 0 empty locus/loci; no starfish model is written as a gene",
                parameters={"families": ["tyr", "duf3723", "fre", "myb", "nlr", "plp"], "consolidate": "never run in Gene Prediction"},
            ),
            run(
                "pfam", "Pfam domain scan", "domain_scan", method="upstream:pyhmmer@0.12.3", version="0.12.3",
                note="1,204 six-frame segment(s) of at least 30 aa (71,800 residues); 4 domain(s) at the gathering thresholds",
                parameters={"pfam": {"min_segment_aa": 30, "merge_gap_bp": 1000, "bit_cutoffs": "gathering", "release": "38.2", "transl_table": 1}}, wall_time_s=41.2,
            ),
        ],
        genes=genes,
        rejected=[
            RejectedModel(
                tool="tiberius", start=30_000, end=31_200, strand=-1, rule="internal_stop",
                reason="an internal stop codon in the reading frame", value="stop at codon 57", candidate_id="tiberius.2",
            )
        ],
        deferred_lesion_loci=[
            LesionLocus(start=40_000, end=41_500, strand=1, alignments=3, signals=["frameshift"], tool="miniprot", reason="no intact model in the locus")
        ],
        unsupported_candidates=[
            UnsupportedCandidate(tool="geneml", start=60_000, end=60_300, strand=1, reason="overlaps a kept gene of another structure", overlaps_locus_tag="SYN000001.1_g00030")
        ],
        evidence=[
            EvidenceSetRecord(
                name="OrthoDB Pezizomycotina partition", release="v13.0", licence="CC-BY-4.0", filter="Pezizomycotina (NCBI taxid 147545)",
                record_count=16_547_483, files=[EvidenceFile(name="odb13v0_aa_fasta.gz", md5="0" * 32, sha256=sha("orthodb"), size_bytes=39_200_000_000)],
            ),
            EvidenceSetRecord(name="MetaEuk database", details={"bytes": 8_270_000_000, "build_seconds": 3600}),
        ],
        host_models=HostModelsRecord(
            source="ncbi", status="used", annotation_source="refseq", assembly_accession="GCF_000000000.1", annotation_release="2017-10-03",
            accessions=["NW_000000000.1"],
            placement=HostPlacement(
                route="contig", identity=0.998, accession="NW_000000000.1", start=1_200_000, end=1_280_000, strand=-1, alternate_placements=0,
                method="upstream:minimap2@2.31", aligner="2.31-r1302", parameters=["-x", "asm5", "-c", "--eqx", "--cs", "-N", "50", "--secondary=yes"],
                mismatches=12, inserted_bp=0, deleted_bp=7,
            ),
            fetches=[
                HostFetch(
                    url="https://api.ncbi.nlm.nih.gov/datasets/v2/genome/accession/GCF_000000000.1/dataset_report", retrieved_at=CREATED_AT,
                    size_bytes=3_525, sha256=sha("fetch"), cached=False, accession="GCF_000000000.1", kind="dataset_report",
                ),
                HostFetch(
                    url="https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=nuccore&id=NW_000000000.1&rettype=fasta&retmode=text&tool=FunSuite-BGC-NP",
                    retrieved_at=CREATED_AT, size_bytes=60_224, sha256=sha("contig"), cached=True, accession="NW_000000000.1", kind="contig_fasta",
                ),
            ],
            models_lifted=5, models_intact=4, defects_by_reason={"internal_stop": 1},
            requested="GCF_000000000.1", identified_by="dblink",
            lookup=[
                HostLookupAttempt(source="option", outcome="not_given", reason="nothing named"),
                HostLookupAttempt(
                    source="dblink", value="GCF_000000000.1", outcome="used", reason="placed by the contig route at identity 0.9980",
                    identity=HostIdentityCheck(
                        verdict="same_species_and_strain",
                        reason="Synthetica fungus SYN 1 (taxon 1000001) is of the input's species (taxon 1000000) and its strain 'SYN 1' is the input's 'SYN 1'",
                        input_organism="Synthetica fungus", input_taxon_id=1000000, input_taxon_source="record", input_species_taxid=1000000, input_strain="SYN 1",
                        assembly_organism="Synthetica fungus SYN 1", assembly_taxon_id=1000001, assembly_species_taxid=1000000, assembly_strains=["SYN 1"], matched_strain="SYN 1",
                    ),
                ),
            ],
            annotation=HostAnnotation(
                source="refseq", assembly_accession="GCF_000000000.1", assembly_name="Syn1", organism="Synthetica fungus", strain="SYN 1",
                name="Annotation submitted by Example Institute", provider="Example Institute", pipeline="NCBI Eukaryotic Annotation Propagation Pipeline",
                status="Full annotation", release_date="2017-10-03", paired_accession="GCA_000000000.1",
            ),
            offline=False, models_in_span=5, models_clipped=1, models_indel_affected=0, translations_checked=4, translation_mismatches=0,
            validation=HostValidation(tool="gt gff3validator", version="1.6.6", ok=True, method="upstream:genometools@1.6.6"),
        ),
        curation=[
            CurationRecord(kind="host_recovered", start=1200, end=2100, strand=-1, locus_tag="SYN000001.1_g00020", host_source="refseq", intact_alignments=3),
            CurationRecord(
                kind="homology_projected", start=60_600, end=61_200, strand=1, locus_tag="SYN000001.1_g00050", intact_alignments=2, projected_from=PROJECTED,
                reason="A locus that no model of the run holds; adopted by the related-species projection, closest relative first.",
                method="funsuite-heuristic:related-species-projection",
            ),
        ],
        related_species=RelatedSpeciesRecord(
            state="applied", input_taxon_id=9000001, taxon_source="record_taxid", closeness="ranked", input_species="Synthetica fungus", input_genus="Synthetica",
            input_family="Syntheticaceae", partition_by_rank={"same_species": 0, "same_genus": 0, "same_family": 3, "other": 1_422}, partition_genus_present=False,
            ncbi_fallback="used",
            fallbacks=[
                RelatedSpeciesFallback(
                    accession="GCF_000000002.1", organism="Synthetica relativa SYN 2", taxon_id="9000002", annotation_source="refseq", annotation_release="2018-05-01",
                    refseq_category="reference genome", rank="same_genus", proteins=9_800, duplicates=0,
                )
            ],
            fetches=[
                HostFetch(
                    url="https://api.ncbi.nlm.nih.gov/datasets/v2/genome/accession/GCF_000000002.1/download?include_annotation_type=PROT_FASTA&hydrated=FULLY_HYDRATED&filename=GCF_000000002.1.proteins.zip",
                    retrieved_at=CREATED_AT, size_bytes=4_200_000, sha256=sha("protein package"), cached=False, accession="GCF_000000002.1", kind="protein_package",
                )
            ],
            candidates=7, candidates_by_rank={"same_genus": 4, "same_family": 3}, evidence_only=5, gate_rejected=0, empty_loci=2, adopted=1, adopted_by_rank={"same_genus": 1},
            lost_to_adopted=1, offline=False,
            parameters={"ncbi_max_assemblies": 3, "ncbi_levels": ["genus", "family"], "adoption_order": ["closeness_rank", "identity_desc", "cds_length_desc", "start_asc"]},
        ),
        starfish=StarfishStepRecord(
            genome_id="SYN0000011", run_dir="starfish", manifest_sha256=sha("starfish manifest"),
            input_file_sha256=sha("synthetic input file"), input_sequence_sha256=sha("synthetic input sequence"),
            families={"tyr": 1, "duf3723": 0, "fre": 0, "myb": 0, "nlr": 1, "plp": 0},
            loci=[
                StarfishFamilyLocus(
                    family="tyr", starfish_gene="SYN0000011_tyr1", contig=RECORD_ID, start=1, end=420, strand=1, metaeuk_bitscore=264.0, profile="prometheusFam",
                    evalue=1.6e-33, bitscore=102.1, models=["SYN000001.1_g00010"], link="kept_model", method="upstream:starfish@1.1.0",
                ),
                StarfishFamilyLocus(
                    family="nlr", starfish_gene="SYN0000011_nlr1", contig=RECORD_ID, start=3000, end=3800, strand=-1, metaeuk_bitscore=210.0, profile="NACHT",
                    evalue=2.2e-8, bitscore=20.3, models=[], link="no_kept_model", method="upstream:starfish@1.1.0",
                ),
            ],
            captains=1, sketch_merge_bp=10_000, family_hmmsearch_options=["--noali", "--notextw", "-E", "0.001", "--max"],
            tool_version={"starfish": "1.1.0", "metaeuk": "7.bba0d80", "hmmer": "3.4", "bedtools": "2.31.1"}, method="upstream:starfish@1.1.0",
            notes=["no starfish model is written as a gene and starfish consolidate is never run in Gene Prediction"],
        ),
        starfish_captains=[
            StarfishCaptain(
                gene_id="SYN000001.1_g00010", contig=RECORD_ID, start=1, end=420, strand=1, neighbourhood_id="s00001", neighbourhood_start=1, neighbourhood_end=420,
                gene_origin="existing", captain_family="prometheusFam", family_evalue=1.6e-33, family_bitscore=102.1, method="upstream:starfish@1.1.0",
            )
        ],
        pfam_scan=PfamScanRecord(
            state="applied", release="38.2", database_file="Pfam-A.hmm", database_size=2_246_909_846, database_sha256="4b0da6399b97d2b23329de82190b2e5705bde1dea4cb2d028a52712d5966739e",
            method="upstream:pyhmmer@0.12.3", parameters={"min_segment_aa": 30, "merge_gap_bp": 1000, "bit_cutoffs": "gathering"}, segments=1_204, residues=71_800, hits=4, loci=3,
            covered=1, uncurated=1, domain_only=1, mobile_element_like=1, uncurated_by_family={"duf3723": 1},
            mobile_list={"file": "pfam_mobile_element_families.tsv", "sha256": sha("mobile list"), "families": 188}, starfish_list={"file": "pfam_starfish_families.tsv", "sha256": sha("starfish list"), "families": 8},
            cpus=4, wall_time_s=41.2,
            loci_list=[
                PfamDomainLocus(
                    locus_id="DL001", accession="PF11917.14", name="DUF3435", description="Protein of unknown function (DUF3435)", strand=1, start=60, end=380, hits=2, frames=[1, 2],
                    best_bitscore=88.4, best_i_evalue=2.1e-25, starfish_family="tyr", models=["SYN000001.1_g00010"], status="covered", method="upstream:pyhmmer@0.12.3",
                ),
                PfamDomainLocus(
                    locus_id="DL002", accession="PF12520.15", name="DUF3723", description="Protein of unknown function (DUF3723) central domain", strand=-1, start=62_000, end=62_600, hits=1,
                    frames=[-2], best_bitscore=61.9, best_i_evalue=4.4e-18, starfish_family="duf3723", status="uncurated", method="upstream:pyhmmer@0.12.3",
                ),
                PfamDomainLocus(
                    locus_id="DL003", accession="PF05699.20", name="Dimer_Tnp_hAT", description="hAT family C-terminal dimerisation region", strand=1, start=70_100, end=70_260, hits=1, frames=[3],
                    best_bitscore=31.0, best_i_evalue=1.7e-7, mobile_element_like=True, status="domain_only", method="upstream:pyhmmer@0.12.3",
                ),
            ],
        ),
        family_domain=FamilyDomainRecord(
            state="applied",
            parameters={"coverage_tolerance": 0.05, "min_adopt_coverage": 0.5, "hmm_evalue": 0.001, "z": 1000, "repair_max_extension_nt": 3000, "merge_gap_bp": 1000},
            hmm={"starfish_db": "starfish/db", "pfam_release": "38.2", "pyhmmer": "0.12.3"},
            loci=[
                FamilyLocusRecord(
                    locus_id="FL001", strand=1, start=1, end=420, families=["tyr"], starfish_genes=["SYN0000011_tyr1"], pfam_accessions=["PF11917.14"], pfam_hits=2, state="covered",
                    models=["SYN000001.1_g00010"],
                ),
                FamilyLocusRecord(locus_id="FL002", strand=-1, start=62_000, end=62_600, families=["duf3723"], pfam_accessions=["PF12520.15"], pfam_hits=1, state="empty"),
            ],
            choices=[
                FamilyChoice(
                    site="FC001", locus_id="FL001", families=["tyr"], start=1, end=420, strand=1, outcome="kept", kept_tool="geneml", kept_candidate_id="geneml_g1.t1",
                    chosen_tool="geneml", chosen_candidate_id="geneml_g1.t1", chosen_source="predictor", locus_tag="SYN000001.1_g00010", best_coverage=0.97, chosen_coverage=0.97,
                    reason="no candidate has a more complete domain; the combination's model stays", candidates_total=2,
                    candidates=[
                        FamilyCandidateScore(tool="geneml", candidate_id="geneml_g1.t1", source="predictor", start=1, end=420, strand=1, coverage=0.97, profile="prometheusFam", predictors_sharing=1, chosen=True),
                        FamilyCandidateScore(tool="tiberius", candidate_id="tiberius.1", source="predictor", start=1, end=390, strand=1, coverage=0.71, profile="prometheusFam", predictors_sharing=1),
                    ],
                ),
                FamilyChoice(
                    site="FC002", locus_id="FL002", families=["duf3723"], start=62_000, end=62_600, strand=-1, outcome="left_empty", best_coverage=0.31,
                    reason="no candidate reaches the adoption coverage 0.50 (best 0.31): the locus stays empty and its domains are registered uncurated", candidates_total=1,
                    candidates=[FamilyCandidateScore(tool="helixer", candidate_id="helixer.7", source="predictor", start=62_000, end=62_300, strand=-1, coverage=0.31, profile="duf3723", predictors_sharing=1)],
                ),
            ],
            uncurated=[
                UncuratedDomain(
                    feature_id="UD001", kind="pfam_domain", family="duf3723", accession="PF12520.15", name="DUF3723", start=62_000, end=62_600, strand=-1, frame=-2, bitscore=61.9, i_evalue=4.4e-18,
                    pfam_locus_id="DL002", captain_family_state="not_applicable", method="upstream:pyhmmer@0.12.3",
                ),
            ],
            repair={"method": "funsuite-heuristic:orf-extension", "references_aligned": 120, "alignments": 14, "intact_alignments": 14, "extended": 9, "unrepairable": 2, "kept_by_gate": 7},
        ),
        metadata={"cpus": 4},
    )
    # T766: the producer stamps the run records with the counts of the kept genes (finish_step); the other three reports are left as an older report is (the summary derives)
    stamped = report.model_copy(
        update={
            "predictors": stamp_runs(report.predictors, report.genes, report.host_models.status if report.host_models else None),
            "metadata": {**report.metadata, GENES_PER_TOOL_KEY: genes_per_tool_record()},
        }
    )
    return finalize_report(stamped)


def degraded_report() -> GenePredictionReport:
    """geneML answered; Tiberius failed with a reason; the combination still made a model."""
    return finalize_report(
        GenePredictionReport(
            sample_id="SYN000002",
            created_at=CREATED_AT,
            input=input_block("SYN000002.1", 25_000),
            max_sequence_bp_used=1_192_580,
            strategy="combined",
            policy_version=POLICY_VERSION,
            strategy_members=[member("geneml", "geneML"), member("tiberius", "Tiberius")],
            predictors=[
                run("geneml", "geneML", method="upstream:geneml@1.3.2", version="1.3.2", genes_called=1),
                run("tiberius", "Tiberius", state="failed", method="upstream:tiberius@2.0.9", version="2.0.9", reasons=failure("tiberius exited with status 1: out of memory")),
            ],
            genes=[gene("SYN000002.1_g00010", 2000, 3500, 1, "MSTNPKPQRKTKRNT", sources=[PredictedGeneSource(tool="geneml", method="upstream:geneml@1.3.2")])],
        )
    )


def zero_genes_report() -> GenePredictionReport:
    """One predictor, which answered and proposed nothing: a result, flagged ``no_gene_predicted``, complete."""
    return finalize_report(
        GenePredictionReport(
            sample_id="SYN000003",
            created_at=CREATED_AT,
            input=input_block("SYN000003.1", 5_000),
            max_sequence_bp_used=1_192_580,
            strategy="geneml",
            policy_version=POLICY_VERSION,
            strategy_members=[member("geneml", "geneML")],
            predictors=[run("geneml", "geneML", required=True, method="upstream:geneml@1.3.2", version="1.3.2", genes_called=0)],
        )
    )


def failed_report() -> GenePredictionReport:
    """The one predictor of a single-predictor strategy failed: the step failed, and no gene flag says otherwise."""
    return finalize_report(
        GenePredictionReport(
            sample_id="SYN000004",
            created_at=CREATED_AT,
            input=input_block("SYN000004.1", 5_000),
            max_sequence_bp_used=1_192_580,
            strategy="tiberius",
            policy_version=POLICY_VERSION,
            strategy_members=[member("tiberius", "Tiberius")],
            predictors=[run("tiberius", "Tiberius", state="failed", required=True, version="2.0.9", reasons=failure("the model clamped the chunk length (a gzip input was expected)"))],
        )
    )


def scenarios() -> dict[str, dict[str, Any]]:
    """The four reports as JSON, by name (the file ``web/src/tests/genePrediction.report.json``)."""
    reports = {
        "complete": complete_report(),
        "degraded": degraded_report(),
        "zero_genes": zero_genes_report(),
        "failed": failed_report(),
    }
    return {name: report.model_dump(mode="json") for name, report in reports.items()}


def golden_text() -> str:
    return json.dumps(scenarios(), indent=2, ensure_ascii=False) + "\n"


def summary_scenarios() -> dict[str, dict[str, Any]]:
    """The summaries of the four reports as the dataset carries them (``metadata.gene_prediction``), by name: what the merge writes for a dataset whose
    BGC Mining read the report (``read_by_bgc_mining`` true)."""
    from funsuite_bgc_np.gene_prediction.report import gene_prediction_summary

    reports = {"complete": complete_report(), "degraded": degraded_report(), "zero_genes": zero_genes_report(), "failed": failed_report()}
    return {name: gene_prediction_summary(report, read_by_bgc_mining=True).model_dump(mode="json") for name, report in reports.items()}


def summary_golden_text() -> str:
    return json.dumps(summary_scenarios(), indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    # the unit tier builds the goldens with the code's provenance unread (``tests/conftest.py``: ``not_available``); do the same here, or the files would name this checkout's commit
    from funsuite_bgc_np import __version__, provenance

    _unavailable = provenance.Provenance(
        provenance.NOT_AVAILABLE, None, None, __version__, provenance.NOT_AVAILABLE, "unit tests do not read the git checkout they run from"
    )
    provenance.current_provenance = lambda: _unavailable  # type: ignore[assignment]
    GOLDEN.write_text(golden_text(), encoding="utf-8")
    print(f"wrote {GOLDEN}")
    SUMMARY_GOLDEN.write_text(summary_golden_text(), encoding="utf-8")
    print(f"wrote {SUMMARY_GOLDEN}")
