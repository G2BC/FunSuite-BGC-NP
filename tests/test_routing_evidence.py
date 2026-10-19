"""T227: the per-core routing evidence Step 2 reads from the files Step 1 already wrote.

The fixtures (``tests/fixtures/routing/``, README there) are trimmed real excerpts: antiSMASH 8.0.4 region GenBank
features, a FunBGCeX 1.0.1 ``<genome>_analysis.csv``, the antiSMASH ``active_site_finder`` module, and the real
consolidated BGC records of three samples (the demo *A. fumigatus* Af293 chromosome 6, ``GCF_000585535.1`` and
``Rickiella_edulis``). The module counts of the approved appendix of ``docs/step_02_structure_routing_impact.md`` are
asserted on them. Nothing here runs a tool, needs ``funsuite setup`` or opens the network.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from Bio import SeqIO
from routing_testkit import called_domains, evidence as evidence_of, core as core_of

from funsuite_bgc_np.consolidation.models import (
    ADomainFeature,
    ConsolidatedBGC,
    CoreEvidence,
    MobilomeContext,
    PredictorCall,
    ChemicalStructureReport,
    TierAStructurePrediction,
    ToolEvidence,
)
from funsuite_bgc_np.routing_evidence import (
    CORE_EVIDENCE_METHOD,
    RegionModule,
    RoutingEvidenceSources,
    count_adjacent_at,
    harvest_core_evidence,
    is_antismash_at_module,
    split_core_labels,
    split_domain_order,
)
from funsuite_bgc_np.chemical_structure import (
    METHOD_NOT_COMPUTED,
    STACHELHAUS_NN_METHOD,
    STACHELHAUS_NN_TOOL,
    AntiSmashHarvester,
    StachelhausNnRunner,
    ChemicalStructurePredictor,
    TractabilityGate,
)

FIXTURES = Path(__file__).parent / "fixtures" / "routing"
DEMO, GCF, RICK = "NC_007199.1", "GCF_000585535.1", "Rickiella_edulis"


def bgc_of(sample: str, prefix: str) -> ConsolidatedBGC:
    """The real consolidated record whose id starts with ``prefix`` (e.g. ``BGC_007``), cut to its routed evidence."""
    excerpt = json.loads((FIXTURES / sample / "consolidated_excerpt.json").read_text(encoding="utf-8"))
    (record,) = [b for b in excerpt["bgcs"] if b["consolidated_id"].startswith(prefix + "_")]
    return ConsolidatedBGC.model_validate(record)


def sources_of(sample: str, antismash: bool = True, funbgcex: bool = True) -> RoutingEvidenceSources:
    return RoutingEvidenceSources(
        antismash_dir=FIXTURES / sample / "antismash" if antismash else None,
        funbgcex_dir=FIXTURES / sample / "funbgcex" if funbgcex else None,
    )


def cores_of(sample: str, prefix: str, **kwargs: bool) -> dict[str, CoreEvidence]:
    harvest = harvest_core_evidence(bgc_of(sample, prefix), sources_of(sample, **kwargs))
    assert harvest.problems == [] and harvest.shared == []
    return {core.locus_tag: core for core in harvest.cores}


def labels(core: CoreEvidence) -> list[str]:
    return [f"{label.tool}:{label.label}" for label in core.source_labels]


def total(cores: dict[str, CoreEvidence], source: str) -> int:
    return sum(getattr(core.module_counts, source) or 0 for core in cores.values())


class TestTheApprovedModuleCounts:
    """The module counts of both sources for the NRPS loci of the approved appendix (D7: the initiation module counts)."""

    @pytest.mark.parametrize(
        ("sample", "bgc", "antismash", "funbgcex"),
        [
            (DEMO, "BGC_007", 3, 3),  # AFUA_6G09610 C-A-T-E and AFUA_6G09660 A-T-C-A-T-C-T (the GliP order)
            (DEMO, "BGC_008", 4, 4),  # AFUA_6G12050 A-T-CT and AFUA_6G12080 A-T-C-A-T-E-C-A-T-CT
            (GCF, "BGC_052", 1, 2),  # the one real disagreement of the 116 BGCs
            (RICK, "BGC_027", 4, 4),
        ],
    )
    def test_both_sources_for_the_nrps_loci(self, sample: str, bgc: str, antismash: int, funbgcex: int) -> None:
        cores = cores_of(sample, bgc)
        assert (total(cores, "antismash"), total(cores, "funbgcex")) == (antismash, funbgcex)

    def test_demo_bgc_007_per_protein(self) -> None:
        cores = cores_of(DEMO, "BGC_007")
        assert [(c.module_counts.antismash, c.module_counts.funbgcex, c.module_counts.agree) for c in
                (cores["AFUA_6G09610"], cores["AFUA_6G09660"])] == [(1, 1, True), (2, 2, True)]
        assert [d.name for d in cores["AFUA_6G09610"].domain_architecture if d.source == "FunBGCeX"] == ["C", "A", "T", "E"]
        assert [d.name for d in cores["AFUA_6G09660"].domain_architecture if d.source == "FunBGCeX"] == [
            "A", "T", "C", "A", "T", "C", "T",
        ]
        # the chimeric terpene synthase is a core of the same BGC, with no domain order and no A-T module
        assert cores["AFUA_6G09770"].module_counts.antismash == 0
        assert cores["AFUA_6G09770"].module_counts.funbgcex is None and cores["AFUA_6G09770"].module_counts.agree is None

    def test_gcf_bgc_052_disagrees_and_says_so(self) -> None:
        (core,) = cores_of(GCF, "BGC_052").values()
        assert core.locus_tag == "A1O5_12947"
        assert (core.module_counts.antismash, core.module_counts.funbgcex, core.module_counts.agree) == (1, 2, False)
        # antiSMASH wrote two nrps modules: the first is A + PP-binding, the second only C + PP-binding (no A)
        assert [(m.complete, m.starter, m.domains) for m in core.modules] == [
            (True, True, ["AMP-binding", "PP-binding"]),
            (False, False, ["Condensation", "PP-binding"]),
        ]
        assert [d.subtype for d in core.domain_architecture if d.name == "Condensation"] == ["Condensation_DCL"] * 2
        assert labels(core) == ["antiSMASH:NRPS", "FunBGCeX:NRPS", "f-BGM:NRPS"]
        assert core.release_domain == "CT"  # FunBGCeX's A-T-C-A-T-CT ends in a terminal condensation domain

    def test_a_reductase_ending_nrps_like_enzyme_counts_its_pks_pp_carrier(self) -> None:
        """antiSMASH names this enzyme's carrier ``PKS_PP``; its own CARRIER_PROTEINS set includes it (module_identification.py)."""
        module = RegionModule("nrps", True, True, False, False, (), (), 1, 2, 1)
        assert is_antismash_at_module(module, ["AMP-binding", "PKS_PP", "NAD_binding_4"])
        assert is_antismash_at_module(module, ["A-OX", "ACP_beta"])
        assert not is_antismash_at_module(module, ["Condensation_DCL", "PP-binding"])  # no adenylation domain
        assert not is_antismash_at_module(module, ["AMP-binding", "NAD_binding_4"])  # no carrier
        assert not is_antismash_at_module(RegionModule("pks", True, False, False, False, (), (), 1, 2, 1), ["AMP-binding", "ACP"])

    def test_the_funbgcex_count_is_the_adjacent_a_t_pairs(self) -> None:
        assert count_adjacent_at(split_domain_order("A-T-C-A-T-E-C-A-T-CT")) == 3
        assert count_adjacent_at(split_domain_order("C-A-T-E")) == 1
        assert count_adjacent_at(split_domain_order("A-C-T")) == 0  # not adjacent
        assert count_adjacent_at(split_domain_order("none")) == 0 and split_domain_order("none") == ()
        assert count_adjacent_at(["KS", "AT", "A", "T", "R/DKC"]) == 1


class TestWhatEachCoreCarries:
    def test_a_protein_with_two_classes_is_one_core_with_both_labels(self) -> None:
        (core,) = cores_of(GCF, "BGC_028").values()
        assert core.locus_tag == "A1O5_05364"
        assert labels(core) == ["antiSMASH:isocyanide-nrp", "FunBGCeX:ICS", "FunBGCeX:NRPS-like"]
        assert [d.name for d in core.domain_architecture if d.source == "FunBGCeX"] == ["A", "T", "Transferase"]
        assert (core.module_counts.antismash, core.module_counts.funbgcex) == (1, 1)

    def test_split_core_labels_keeps_parentheses_whole_and_drops_none(self) -> None:
        assert split_core_labels("ICS,NRPS-like") == ("ICS", "NRPS-like")
        assert split_core_labels("TC (SHC/OSC), PT (UbiA)") == ("TC (SHC/OSC)", "PT (UbiA)")
        assert split_core_labels("none") == () and split_core_labels("") == ()

    def test_the_rules_that_nominated_a_siderophore_nrps_and_its_enzyme(self) -> None:
        cores = cores_of(RICK, "BGC_027")
        assert labels(cores["RICKED_008325"]) == ["antiSMASH:NRP-metallophore", "antiSMASH:NRPS", "FunBGCeX:NRPS"]
        assert labels(cores["RICKED_008327"]) == ["antiSMASH:NRP-metallophore"]
        assert all(label.original_id for core in cores.values() for label in core.source_labels)

    def test_an_hr_pks_has_an_iterative_ks_and_a_failed_dh_check(self) -> None:
        core = cores_of(DEMO, "BGC_009")["AFUA_6G13930"]
        assert labels(core) == ["antiSMASH:T1PKS", "FunBGCeX:HR-PKS", "f-BGM:PKS"]
        assert core.ks_subtype == "Iterative-KS" and (core.has_sat, core.has_pt) == (False, False)
        assert core.strand == -1  # the consolidated gene's
        # protein order on the minus strand: the highest coordinate is the N-terminal KS
        antismash = [d for d in core.domain_architecture if d.source == "antiSMASH"]
        assert [d.name for d in antismash] == ["PKS_KS", "PKS_AT", "PKS_DH", "PKS_KR", "PKS_PP"]
        assert [d.start for d in antismash] == sorted((d.start for d in antismash), reverse=True)
        assert [m.iterative for m in core.modules] == [True] and core.modules[0].type == "pks"
        # active_site_finder: the DH triad was not found (the design's G2 row), recorded with antiSMASH's words
        assert core.integrity.flag == "failed"
        assert [(c.domain, c.findings[0]) for c in core.integrity.checks][:3] == [
            ("PKS_KS", "found active site cysteine: True, scaffold matched GSSS: True"),
            ("PKS_AT", "found active site serine: True, scaffold matched GHGE: True"),
            ("PKS_DH", "catalytic triad H,G,P found: False"),
        ]
        assert core.method == CORE_EVIDENCE_METHOD == "funsuite-heuristic:core-evidence"

    def test_nrps_proteins_are_not_assessed_for_integrity(self) -> None:
        """antiSMASH's active_site_finder covers PKS, thioesterase and p450 only (D16): an ACP check on an NRPS is not a verdict."""
        cores = cores_of(DEMO, "BGC_007")
        assert {c.integrity.flag for c in cores.values()} == {"not_assessed"}
        assert [c.domain for c in cores["AFUA_6G09660"].integrity.checks] == ["ACP"]  # recorded, but no flag from it

    def test_a_terpene_region_has_no_module(self) -> None:
        (core,) = cores_of(DEMO, "BGC_001").values()
        assert labels(core) == ["antiSMASH:terpene", "FunBGCeX:TC (Pyr4)"]
        assert core.modules == [] and core.module_counts.antismash == 0 and core.module_counts.funbgcex is None
        assert (core.region_file, core.contig_edge) == ("NC_007199.1.region001.gbk", False)
        assert core.ks_subtype is None and core.release_domain is None and core.integrity.flag == "not_assessed"

    def test_domain_coordinates_are_scaffold_coordinates(self) -> None:
        """1-based inclusive on the scaffold: the region file's own number plus its ``Orig. start`` (T150)."""
        core = cores_of(DEMO, "BGC_007")["AFUA_6G09610"]
        record = next(SeqIO.parse(FIXTURES / DEMO / "antismash" / "NC_007199.1.region004.gbk", "genbank"))
        origin = int(record.annotations["structured_comment"]["antiSMASH-Data"]["Orig. start"])
        feature = next(f for f in record.features if f.type == "aSDomain" and f.qualifiers["domain_id"] == ["nrpspksdomains_AFUA_6G09610_AMP-binding.1"])
        domain = next(d for d in core.domain_architecture if d.domain_id == "nrpspksdomains_AFUA_6G09610_AMP-binding.1")
        assert (domain.start, domain.end, domain.strand) == (int(feature.location.start) + 1 + origin, int(feature.location.end) + origin, -1)
        assert core.modules[0].start >= origin + 1 and domain.name == "AMP-binding" and domain.subtype is None


class TestWhoIsACore:
    def test_a_bgc_without_an_antismash_region_says_so(self) -> None:
        cores = cores_of(DEMO, "BGC_001", antismash=False)
        (core,) = cores.values()
        assert labels(core) == ["FunBGCeX:TC (Pyr4)"]  # the union rule: one tool is enough
        assert (core.region_file, core.contig_edge) == (None, None)
        assert core.module_counts.antismash is None and core.modules == []

    def test_a_funbgcex_core_outside_its_clusters_is_not_attached(self) -> None:
        """FunBGCeX drops a cluster that is one PPPS gene, but the protein stays in ``<genome>_analysis.csv``."""
        harvest = harvest_core_evidence(bgc_of(RICK, "BGC_008"), sources_of(RICK))
        (core,) = harvest.cores
        assert core.locus_tag == "RICKED_001141" and labels(core) == ["antiSMASH:terpene-precursor"]
        rows = sources_of(RICK).funbgcex().by_locus["RICKED_001141"]
        assert [r.labels for r in rows] == [("PPPS",)]  # the row is in the file, inside the BGC, and is not a nomination here

    def test_a_funbgcex_row_inside_a_cluster_of_the_bgc_is_attached_by_span_or_end_locus_tag(self) -> None:
        bgc = bgc_of(DEMO, "BGC_001")
        (cluster,) = [e for e in bgc.tool_predictions if e.tool_name == "FunBGCeX"]
        moved = bgc.model_copy(update={"tool_predictions": [
            *[e for e in bgc.tool_predictions if e.tool_name != "FunBGCeX"],
            cluster.model_copy(update={"start": 1, "end": 2, "metadata": {**cluster.metadata, "all_genes": []}}),
        ]})
        # the cluster's span no longer holds the protein: FunBGCeX's label goes, antiSMASH's stays
        (core,) = harvest_core_evidence(moved, sources_of(DEMO)).cores
        assert labels(core) == ["antiSMASH:terpene"]
        by_locus = moved.model_copy(update={"tool_predictions": [
            *[e for e in moved.tool_predictions if e.tool_name != "FunBGCeX"],
            cluster.model_copy(update={"start": 1, "end": 2, "metadata": {**cluster.metadata, "all_genes": ["AFUA_6G00460"]}}),
        ]})
        (core,) = harvest_core_evidence(by_locus, sources_of(DEMO)).cores
        assert labels(core) == ["antiSMASH:terpene", "FunBGCeX:TC (Pyr4)"]

    def test_f_bgm_other_is_not_a_core(self) -> None:
        bgc = bgc_of(DEMO, "BGC_001")
        fbgm = ToolEvidence(
            tool_name="f-BGM", original_id="BGC_9", raw_class="Other", start=1, end=2,
            metadata={"putative_core_enzyme": {"AFUA_X": ["Other"], "AFUA_6G00450": ["PT", "Other"]}},
        )
        harvest = harvest_core_evidence(bgc.model_copy(update={"tool_predictions": [*bgc.tool_predictions, fbgm]}), sources_of(DEMO))
        by_locus = {c.locus_tag: c for c in harvest.cores}
        assert sorted(by_locus) == ["AFUA_6G00450", "AFUA_6G00460"]  # `Other` named no core; `PT` named AFUA_6G00450
        # not a gene of the (cut) record: its span comes from the FunBGCeX row, which records no strand
        assert labels(by_locus["AFUA_6G00450"]) == ["f-BGM:PT"]
        assert (by_locus["AFUA_6G00450"].start, by_locus["AFUA_6G00450"].strand) == (115693, 0)

    def test_a_strand_nobody_recorded_is_zero_never_forward(self, tmp_path: Path) -> None:
        """A gene with strand 0 stays 0; an ``aSDomain`` whose parts lie on both strands has no strand (T176, T183)."""
        antismash = tmp_path / "antismash"
        shutil.copytree(FIXTURES / DEMO / "antismash", antismash)
        region = antismash / "NC_007199.1.region001.gbk"
        text = region.read_text(encoding="utf-8")
        extra = (
            "     aSDomain        join(15000..15100,complement(15200..15300))\n"
            '                     /aSDomain="Thioesterase"\n'
            '                     /aSTool="nrps_pks_domains"\n'
            '                     /domain_id="nrpspksdomains_AFUA_6G00460_Thioesterase.1"\n'
            '                     /locus_tag="AFUA_6G00460"\n'
        )
        region.write_text(text.replace("ORIGIN", extra + "ORIGIN", 1), encoding="utf-8")
        bgc = bgc_of(DEMO, "BGC_001")
        bgc = bgc.model_copy(update={"genes": [g.model_copy(update={"strand": 0}) for g in bgc.genes]})
        harvest = harvest_core_evidence(bgc, RoutingEvidenceSources(antismash, FIXTURES / DEMO / "funbgcex"))
        (core,) = harvest.cores
        assert harvest.problems == [] and core.strand == 0
        (domain,) = [d for d in core.domain_architecture if d.name == "Thioesterase"]
        assert domain.strand == 0 and core.release_domain == "Thioesterase"


class TestUnreadableIsAProblemMissingIsNot:
    def test_a_missing_file_leaves_the_evidence_empty_without_a_problem(self, tmp_path: Path) -> None:
        bgc = bgc_of(DEMO, "BGC_009")
        # no antiSMASH directory, no FunBGCeX directory: only f-BGM's map names a core
        harvest = harvest_core_evidence(bgc, RoutingEvidenceSources(None, None))
        assert harvest.problems == [] and harvest.shared == []
        assert sorted(c.locus_tag for c in harvest.cores) == ["AFUA_6G13930", "AFUA_6G13950"]
        # an antiSMASH directory with the region files but no JSON: the integrity checks are simply absent
        antismash = tmp_path / "antismash"
        shutil.copytree(FIXTURES / DEMO / "antismash", antismash)
        (antismash / "NC_007199.1.json").unlink()
        harvest = harvest_core_evidence(bgc, RoutingEvidenceSources(antismash, None))
        assert harvest.problems == [] and harvest.shared == []
        pks = next(c for c in harvest.cores if c.locus_tag == "AFUA_6G13930")
        assert pks.integrity.flag == "not_assessed" and pks.integrity.checks == []

    def test_a_region_file_the_bgc_evidence_promises_and_the_directory_lacks_is_a_problem(self, tmp_path: Path) -> None:
        antismash = tmp_path / "antismash"
        antismash.mkdir()
        harvest = harvest_core_evidence(bgc_of(DEMO, "BGC_001"), RoutingEvidenceSources(antismash, FIXTURES / DEMO / "funbgcex"))
        assert [p.file for p in harvest.problems] == [None]
        assert "no antiSMASH region file was found for BGC_001_NC_007199.1" in harvest.problems[0].message
        (core,) = harvest.cores  # FunBGCeX still names the protein
        assert (core.region_file, labels(core)) == (None, ["FunBGCeX:TC (Pyr4)"])

    @pytest.mark.parametrize("damage", ["cut", "empty", "not-utf8"])
    def test_an_unreadable_region_genbank_is_a_problem_and_the_other_sources_stay(self, tmp_path: Path, damage: str) -> None:
        antismash = tmp_path / "antismash"
        shutil.copytree(FIXTURES / DEMO / "antismash", antismash)
        region = antismash / "NC_007199.1.region001.gbk"
        original = region.read_bytes()
        region.write_bytes({"cut": original[: len(original) // 2], "empty": b"", "not-utf8": b"LOCUS       x\n\xff\xfe\xfa" + original}[damage])
        harvest = harvest_core_evidence(bgc_of(DEMO, "BGC_001"), RoutingEvidenceSources(antismash, FIXTURES / DEMO / "funbgcex"))
        assert [p.file for p in harvest.problems] == ["NC_007199.1.region001.gbk"]
        assert "could not be read for the routing evidence" in harvest.problems[0].message
        (core,) = harvest.cores
        assert labels(core) == ["FunBGCeX:TC (Pyr4)"]  # antiSMASH's evidence is absent, FunBGCeX's is kept
        assert (core.region_file, core.contig_edge, core.module_counts.antismash) == ("NC_007199.1.region001.gbk", None, None)

    def test_an_unreadable_funbgcex_table_is_a_shared_problem(self, tmp_path: Path) -> None:
        funbgcex = tmp_path / "funbgcex"
        shutil.copytree(FIXTURES / DEMO / "funbgcex", funbgcex)
        analysis = next(funbgcex.glob("results/*/CSVs/*_analysis.csv"))
        (funbgcex / "results" / "other_results" / "CSVs").mkdir(parents=True)
        (funbgcex / "results" / "other_results" / "CSVs" / "other_analysis.csv").write_bytes(b"locus_tag,scaffold\n\xff\xfe\n")
        analysis.write_bytes(analysis.read_bytes() + b"AFUA_9,NC_007199\n")  # a row cut before its start column
        sources = RoutingEvidenceSources(FIXTURES / DEMO / "antismash", funbgcex)
        harvest = harvest_core_evidence(bgc_of(DEMO, "BGC_001"), sources)
        assert harvest.problems == []
        assert sorted((p.file or "") for p in harvest.shared) == ["NC_007199.1_analysis.csv", "other_analysis.csv"]
        by_file = {p.file: p.message for p in harvest.shared}
        assert "could not be read" in by_file["other_analysis.csv"]
        assert "1 row(s) were read and not kept (line 14 ends before its 'scaffold' column)" in by_file["NC_007199.1_analysis.csv"]
        (core,) = harvest.cores
        assert labels(core) == ["antiSMASH:terpene", "FunBGCeX:TC (Pyr4)"]  # its row came before the cut

    def test_a_file_that_is_not_a_funbgcex_analysis_is_a_problem(self, tmp_path: Path) -> None:
        funbgcex = tmp_path / "funbgcex" / "results" / "x_results" / "CSVs"
        funbgcex.mkdir(parents=True)
        (funbgcex / "x_analysis.csv").write_text("locus_tag,scaffold\nA,B\n", encoding="utf-8")
        empty = funbgcex.parent.parent / "y_results" / "CSVs"
        empty.mkdir(parents=True)
        (empty / "y_analysis.csv").write_bytes(b"")
        harvest = harvest_core_evidence(bgc_of(DEMO, "BGC_001"), RoutingEvidenceSources(None, tmp_path / "funbgcex"))
        assert sorted(p.message.split(" could not")[0] for p in harvest.shared) == [
            "FunBGCeX analysis file x_analysis.csv", "FunBGCeX analysis file y_analysis.csv",
        ]
        by_file = {p.file: p.message for p in harvest.shared}
        assert "the column(s) start, end, core, domain_organization are missing" in by_file["x_analysis.csv"]
        assert "empty file (no header)" in by_file["y_analysis.csv"]

    def test_an_unreadable_antismash_json_is_a_shared_problem_and_the_checks_are_absent(self, tmp_path: Path) -> None:
        antismash = tmp_path / "antismash"
        shutil.copytree(FIXTURES / DEMO / "antismash", antismash)
        (antismash / "NC_007199.1.json").write_text('{"records": [', encoding="utf-8")
        harvest = harvest_core_evidence(bgc_of(DEMO, "BGC_009"), RoutingEvidenceSources(antismash, FIXTURES / DEMO / "funbgcex"))
        (problem,) = harvest.shared
        assert problem.file == "NC_007199.1.json" and "active-site checks" in problem.message
        pks = next(c for c in harvest.cores if c.locus_tag == "AFUA_6G13930")
        assert pks.integrity.flag == "not_assessed" and pks.ks_subtype == "Iterative-KS"

    def test_a_json_that_is_not_an_antismash_result_is_a_problem(self, tmp_path: Path) -> None:
        antismash = tmp_path / "antismash"
        shutil.copytree(FIXTURES / DEMO / "antismash", antismash)
        (antismash / "NC_007199.1.json").write_text(json.dumps({"records": [{"modules": {
            "antismash.modules.active_site_finder": {"pairings": [["only-one-item"]]}}}]}), encoding="utf-8")
        harvest = harvest_core_evidence(bgc_of(DEMO, "BGC_009"), RoutingEvidenceSources(antismash, None))
        assert [p.file for p in harvest.shared] == ["NC_007199.1.json"]

    def test_several_antismash_regions_on_one_bgc_are_said_not_hidden(self) -> None:
        bgc = bgc_of(DEMO, "BGC_001")
        (region,) = [e for e in bgc.tool_predictions if e.tool_name.startswith("antiSMASH")]
        second = region.model_copy(update={"original_id": "region009"})
        harvest = harvest_core_evidence(
            bgc.model_copy(update={"tool_predictions": [*bgc.tool_predictions, second]}), sources_of(DEMO)
        )
        (problem,) = harvest.problems
        assert "merges 2 antiSMASH regions" in problem.message and "NC_007199.1.region001.gbk" in problem.message


class TestTheRecordCarriesTheEvidence:
    """``predict_bgc`` records ``cores`` on every record, whatever the gate decides, and nothing else changes."""

    @staticmethod
    def _predict(bgc: ConsolidatedBGC, sample: str = DEMO, **kwargs: Any) -> TierAStructurePrediction:
        return ChemicalStructurePredictor().predict_bgc(
            bgc,
            antismash_dir=FIXTURES / sample / "antismash",
            routing_sources=sources_of(sample),
            skip_raichu=True,
            skip_bgc_map=True,
            **kwargs,
        )

    def test_a_tier_a_a_bypassed_and_a_ripp_record_each_carry_their_cores(self, monkeypatch: pytest.MonkeyPatch) -> None:
        # the substrate calls of antiSMASH's JSON (not in the trimmed fixture) that gate G5 reads for the assembled NRPS
        monkeypatch.setattr(
            ChemicalStructurePredictor, "_specificity_domains", lambda self, *a, **k: called_domains("AFUA_6G12050", "AFUA_6G12080")
        )
        collinear = self._predict(bgc_of(DEMO, "BGC_008"))
        assert (collinear.tractability_tier, [c.locus_tag for c in collinear.cores or []]) == (
            "Tier A", ["AFUA_6G12050", "AFUA_6G12080"],
        )
        bypassed = self._predict(bgc_of(DEMO, "BGC_009"))
        assert bypassed.tractability_tier == "Bypassed"
        assert [c.locus_tag for c in bypassed.cores or []] == ["AFUA_6G13930", "AFUA_6G13950", "AFUA_6G13980"]
        # a RiPP is Tier A (A_PARTIAL) with a precursor ORF: FunBGCeX's `RiPP PP` on a protein of the BGC (item 28)
        ripp_bgc = bgc_of(DEMO, "BGC_001").model_copy(update={"consensus_class": "RiPP"})
        monkeypatch.setattr(
            ChemicalStructurePredictor,
            "_routing_evidence",
            lambda self, bgc, *a, **k: evidence_of([
                core_of("AFUA_6G00460", "FB:RiPP PP"),
            ]),
        )
        ripp = self._predict(ripp_bgc)
        assert (ripp.status, ripp.tractability_tier) == (TractabilityGate.STATUS_RIPP, "Tier A")
        assert [c.locus_tag for c in ripp.cores or []] == ["AFUA_6G00460"]

    def test_the_route_decides_the_engines_and_the_cores_change_no_other_field(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """T233: with the cores the record is routed; what the route does not touch is the same with or without them."""
        monkeypatch.setattr(
            ChemicalStructurePredictor, "_specificity_domains", lambda self, *a, **k: called_domains("AFUA_6G12050", "AFUA_6G12080")
        )
        bgc = bgc_of(DEMO, "BGC_008")
        routed_record = self._predict(bgc)
        assert routed_record.structure_route == "A_ASSEMBLE" and routed_record.a_domains
        # no evidence at all (no antiSMASH directory, no sources): no core, so SKIP, no engine and the same identity fields
        bare = ChemicalStructurePredictor().predict_bgc(bgc.model_copy(), skip_raichu=True, skip_bgc_map=True)
        assert bare.structure_route == "SKIP" and bare.a_domains == [] and bare.tractability_tier == "Bypassed"
        identity = {"bgc_id", "consensus_class"}
        assert bare.model_dump(include=identity) == routed_record.model_dump(include=identity)

    def test_a_lone_call_without_sources_reads_the_antismash_directory(self) -> None:
        record = ChemicalStructurePredictor().predict_bgc(
            bgc_of(DEMO, "BGC_001"), antismash_dir=FIXTURES / DEMO / "antismash", skip_raichu=True, skip_bgc_map=True
        )
        (core,) = record.cores or []
        assert labels(core) == ["antiSMASH:terpene"] and core.region_file == "NC_007199.1.region001.gbk"

    def test_an_unreadable_file_is_a_routing_evidence_warning_of_the_record_and_of_the_report(self, tmp_path: Path) -> None:
        antismash = tmp_path / "antismash"
        shutil.copytree(FIXTURES / DEMO / "antismash", antismash)
        (antismash / "NC_007199.1.region001.gbk").write_bytes(b"")
        funbgcex = tmp_path / "funbgcex"
        shutil.copytree(FIXTURES / DEMO / "funbgcex", funbgcex)
        next(funbgcex.glob("results/*/CSVs/*_analysis.csv")).write_bytes(b"\xff\xfe\xfa")
        predictor = ChemicalStructurePredictor()
        sources = RoutingEvidenceSources(antismash, funbgcex)
        records = [
            predictor.predict_bgc(bgc_of(DEMO, prefix), antismash_dir=antismash, routing_sources=sources, skip_raichu=True, skip_bgc_map=True)
            for prefix in ("BGC_001", "BGC_009")
        ]
        stages = [(w["stage"], w["bgc_id"], w["file"]) for w in records[0].metadata["step2_warnings"]]
        assert ("routing-evidence", "BGC_001_NC_007199.1", "NC_007199.1.region001.gbk") in stages  # its own region
        assert ("routing-evidence", "BGC_001_NC_007199.1", "NC_007199.1_analysis.csv") in stages  # the shared table, copied
        assert [w["bgc_id"] for w in predictor.step2_warnings if w["file"] == "NC_007199.1_analysis.csv"] == [None]  # listed once
        assert {w["stage"] for w in records[1].metadata["step2_warnings"]} == {"routing-evidence"}  # BGC_009 only has the shared table
        assert all(r.cores is not None for r in records)

    def test_a_problem_the_antismash_harvest_reported_is_not_reported_twice(self, tmp_path: Path) -> None:
        antismash = tmp_path / "antismash"
        shutil.copytree(FIXTURES / DEMO / "antismash", antismash)
        (antismash / "NC_007199.1.region001.gbk").write_bytes(b"")
        harvest = AntiSmashHarvester.harvest_domains(antismash)
        assert [p["stage"] for p in harvest.problems] == ["antismash-gbk"]
        record = ChemicalStructurePredictor().predict_bgc(
            bgc_of(DEMO, "BGC_001"), antismash_data=harvest, antismash_dir=antismash,
            routing_sources=RoutingEvidenceSources(antismash, None), skip_raichu=True, skip_bgc_map=True,
        )
        assert "step2_warnings" not in record.metadata or "routing-evidence" not in {w["stage"] for w in record.metadata["step2_warnings"]}


class TestOlderReportsLoad:
    def test_a_report_written_before_t227_loads_with_defaults_and_resaves_what_it_held(self) -> None:
        stored = json.loads((FIXTURES / DEMO / "step2_prediction_before_T227.json").read_text(encoding="utf-8"))
        assert "cores" not in stored and all("predictor_calls" not in d for d in stored["a_domains"])
        record = TierAStructurePrediction.model_validate(stored)
        assert record.cores is None  # "not harvested", not "no core": a consumer never infers a route from it
        assert all(d.predictor_calls == [] for d in record.a_domains)
        again = json.loads(record.model_dump_json())
        # everything the old report held is written back unchanged; the only additions are the new keys' defaults
        assert {k: v for k, v in again.items() if k in stored and k != "a_domains"} == {k: v for k, v in stored.items() if k != "a_domains"}
        for old, new in zip(stored["a_domains"], again["a_domains"], strict=True):
            assert {k: v for k, v in new.items() if k in old} == old
            assert set(new) - set(old) <= {"predictor_calls", "gene_name", "metadata", "method", "alternative_substrates"}
        assert set(again) - set(stored) <= {
            "cores", "structure_completeness", "predicted_structure_cyclic_smiles", "raichu_details", "metadata", "method",
            "structure_route", "route_reasons", "mixed_locus", "tailoring_modelled", "route_method",  # T228, all at their defaults
            "analog_hit", "hint_smiles",  # T229, both empty
            "structure_source",  # T233, null: nothing is recomputed on load
            "structure_alternatives", "alternatives_search",  # T234, empty and null: nothing is searched on load
        }
        assert again["cores"] is None

    def test_a_report_written_by_this_version_round_trips_its_cores(self) -> None:
        record = TierAStructurePrediction(
            bgc_id="B", consensus_class="NRPS", status="x", cores=list(cores_of(DEMO, "BGC_008").values())
        )
        report = ChemicalStructureReport(sample_id="s", created_at="now", predictions=[record])
        assert ChemicalStructureReport.model_validate_json(report.model_dump_json()) == report


class TestPredictorCalls:
    """``ADomainFeature.predictor_calls``: every predictor that called the domain; the headline fields are unchanged."""

    @staticmethod
    def _domain(**overrides: Any) -> ADomainFeature:
        base: dict[str, Any] = {
            "domain_id": "L_A1", "locus_tag": "L", "domain_type": "A", "start": 100, "end": 1500, "strand": 1,
            "tool": "antiSMASH_NRPSPredictor", "predicted_substrate": "Leu", "confidence": 1.0,
            "signature_code": "DGWTGAILSK", "metadata": {"consensus": "Leu"},
        }
        return ADomainFeature(**(base | overrides))

    @staticmethod
    def _calls(domain: ADomainFeature, engine: str = "ensemble", **kwargs: Any) -> list[tuple[int, str, str | None, str, float | None]]:
        bgc = ConsolidatedBGC(consolidated_id="B", scaffold="s", consensus_class="NRPS", consensus_tier="High",
                              max_start=1, max_end=9, mobilome=MobilomeContext())
        (out,) = StachelhausNnRunner().predict(bgc, [domain], engine=engine, **kwargs)
        return [(c.rank, c.tool, c.method, c.substrate, c.confidence) for c in out.predictor_calls]

    def test_ensemble_lists_antismash_then_the_stachelhaus_second_opinion(self) -> None:
        # the synthetic reference table of tests/conftest.py maps DGWTGAILSK to Phe
        assert self._calls(self._domain()) == [
            (1, "antiSMASH_NRPSPredictor", None, "Leu", 1.0),
            (2, STACHELHAUS_NN_TOOL, STACHELHAUS_NN_METHOD, "Phe", 1.0),
        ]
        bgc = ConsolidatedBGC(consolidated_id="B", scaffold="s", consensus_class="NRPS", consensus_tier="High",
                              max_start=1, max_end=9, mobilome=MobilomeContext())
        (out,) = StachelhausNnRunner().predict(bgc, [self._domain()], engine="ensemble")
        assert (out.predicted_substrate, out.tool, out.method, out.confidence) == ("Leu", "antiSMASH_NRPSPredictor", None, 1.0)

    def test_a_domain_antismash_did_not_call_has_the_stachelhaus_call_alone(self) -> None:
        domain = self._domain(predicted_substrate="Unassigned", metadata={"consensus": "X"})
        assert self._calls(domain) == [(1, STACHELHAUS_NN_TOOL, STACHELHAUS_NN_METHOD, "Phe", 1.0)]

    def test_a_domain_nobody_called_has_none(self) -> None:
        domain = self._domain(predicted_substrate=None, signature_code="N/A", metadata={})
        assert self._calls(domain) == []

    def test_engine_antismash_asks_antismash_alone_and_maspr_asks_nobody_here(self) -> None:
        assert self._calls(self._domain(), engine="antismash") == [(1, "antiSMASH_NRPSPredictor", None, "Leu", 1.0)]
        assert self._calls(self._domain(), engine="maspr") == []  # MASPR's runner labels A domains after this one
        at = self._domain(domain_id="L_AT1", domain_type="AT", tool="antiSMASH_PKSPredictor", predicted_substrate="mal",
                          confidence=0.9, metadata={"consensus": "mal"})
        assert self._calls(at, engine="maspr") == [(1, "antiSMASH_PKSPredictor", None, "mal", 0.9)]

    def test_an_external_file_comes_first_and_the_other_predictors_follow(self, tmp_path: Path) -> None:
        external = tmp_path / "maspr.json"
        external.write_text(json.dumps({"predictions": [
            {"domain_id": "L_A1", "substrate": "Orn", "confidence": None, "tool": "MASPR", "method": "upstream:maspr@abc123"}
        ]}), encoding="utf-8")
        assert self._calls(self._domain(), precomputed_file=external) == [
            (1, "MASPR", "upstream:maspr@abc123", "Orn", None),
            (2, "antiSMASH_NRPSPredictor", None, "Leu", 1.0),
            (3, STACHELHAUS_NN_TOOL, STACHELHAUS_NN_METHOD, "Phe", 1.0),
        ]

    def test_a_predictor_call_needs_a_substrate_and_a_rank(self) -> None:
        with pytest.raises(ValueError):
            PredictorCall(tool="x", substrate="Leu", rank=0)
        assert PredictorCall(tool="x", substrate="Leu", rank=1).confidence is None
        # a domain no predictor called keeps `not_computed` as its headline `method` and has no call
        domain = self._domain(predicted_substrate=None, signature_code="N/A", metadata={})
        bgc = ConsolidatedBGC(consolidated_id="B", scaffold="s", consensus_class="NRPS", consensus_tier="High",
                              max_start=1, max_end=9, mobilome=MobilomeContext())
        (out,) = StachelhausNnRunner().predict(bgc, [domain], engine="ensemble")
        assert (out.method, out.predictor_calls) == (METHOD_NOT_COMPUTED, [])
