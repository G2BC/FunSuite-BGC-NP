"""Tests for BGC Mining Consensus Merging and Consolidation Engine."""

from __future__ import annotations

import csv
import inspect
import itertools
import json
import logging
import os
import pickle
import random
import re
import shutil
import sqlite3
import subprocess
import sys
import urllib.parse
from contextlib import closing
from datetime import datetime, timedelta
from io import StringIO
from pathlib import Path
from types import SimpleNamespace

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import CompoundLocation, FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np.bigscape import parse_bigscape_results
from funsuite_bgc_np.cli import build_parser
from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.reporting import PipelineReporter
from funsuite_bgc_np.consolidation import (
    METHOD_NOT_COMPUTED,
    SYNTHETIC_PLACEHOLDER_NOTE,
    TRANSLATION_UNAVAILABLE_NOTE,
    AntiSMASHParser,
    BioactivityProperties,
    CASSISParser,
    ChemicalClassification,
    ConsensusMerger,
    ConsolidatedBGC,
    ConsolidatedSampleReport,
    ConsolidationEngine,
    CoreFinderParser,
    FBGMParser,
    FunBGCeXParser,
    GeneFeature,
    MobilomeContext,
    RawBGC,
    StarfishParser,
    TierAStructurePrediction,
    ToolEvidence,
    calculate_interval_overlap,
    consolidate_sample,
    create_records_from_fasta_gff,
    derive_cds_translation,
    export_cluster_genbanks,
    export_consolidated_genbank,
    extract_gene_identity,
    extract_taxonomic_metadata,
    genome_io,
    heuristic_method,
    keep_identity_qualifiers,
    mark_translation_unavailable,
    resolve_sample_genome_sources,
    standardize_product_class,
    standardize_scaffold_name,
    synthesize_consensus_class,
    upstream_method,
)
from funsuite_bgc_np.consolidation.consolidator import CAPTAIN_PROXIMITY_METHOD
from funsuite_bgc_np.consolidation.core_extent import core_extent_metadata
from funsuite_bgc_np.consolidation.evidence_tier import evidence_tier_metadata
from funsuite_bgc_np.consolidation.mibig_label import mibig_label_rule_metadata
from funsuite_bgc_np.consolidation.split import split_rule_metadata
from funsuite_bgc_np.consolidation.detector_support import GENE_SUPPORT_RULE_VERSION, MEMBERSHIP_RULE
from funsuite_bgc_np.consolidation.etl import (
    BIGSCAPE_SKIPPED_REASON,
    MIBIG_SKIPPED_REASON,
    gff3_attribute_value,
    mibig_blast_record,
    write_consolidated_gff3,
)
from funsuite_bgc_np.consolidation.merger import gene_kind_after_label, rollup_mibig_search
from funsuite_bgc_np.consolidation.models import (
    CAPTAIN_EXPORT_FIELDS,
    CORE_EXPORT_FIELDS,
    TIER_EXPORT_FIELDS,
    BigscapeMetadata,
    CaptainProximity,
    CassisBoundaryEvidence,
    CorefinderMetadata,
    FunbgcsSimilarBgc,
    MibigBlastMetadata,
    MibigPredictionSearch,
    StarfishCaptain,
    captain_export_facts,
    is_funbgcs_accession,
)
from funsuite_bgc_np.consolidation.parsers.base import BaseParser, RawStarfishCaptain
from funsuite_bgc_np.consolidation.parsers.cassis import (
    annotation_gene_count,
    genes_text,
    most_genes_index,
    read_cassis_annotation,
    read_cassis_binding_sites,
    read_cassis_predictions,
    read_cassis_promoter_positions,
)
from funsuite_bgc_np.consolidation.parsers.icsbgc import ICSBGCParser
from funsuite_bgc_np.consolidation.parsers.smips import (
    SMIPS_ANCHOR_DOMAINS_HEADER,
    SMIPSParser,
    parse_smips_domain_cell,
    read_smips_anchor_domains,
    read_smips_anchor_genes,
)

ANTISMASH_FIXTURES = Path(__file__).parent / "fixtures" / "antismash"
ANTISMASH_CASSIS_FIXTURES = Path(__file__).parent / "fixtures" / "antismash_cassis"
BIGSCAPE_FIXTURES = Path(__file__).parent / "fixtures" / "bigscape"
CASSIS_FIXTURES = Path(__file__).parent / "fixtures" / "cassis"
FUNBGCEX_FIXTURES = Path(__file__).parent / "fixtures" / "funbgcex"
ICSBGC_FIXTURES = Path(__file__).parent / "fixtures" / "icsbgc"
SMIPS_FIXTURES = Path(__file__).parent / "fixtures" / "smips"
STARFISH_FIXTURES = Path(__file__).parent / "fixtures" / "starfish"


def _random_dna(length: int, seed: int) -> str:
    rng = random.Random(seed)
    return "".join(rng.choice("ACGT") for _ in range(length))


def _genbank_text(locus: str, seq: str, features: str) -> str:
    """GenBank record text: Biopython writes header and ORIGIN, the feature table is spliced in verbatim.

    Keeping the feature table as text lets the tests feed INSDC location strings such as
    ``complement(join(...))`` to Biopython's own parser.
    """
    rec = SeqRecord(Seq(seq), id=locus, name=locus, description=".", annotations={"molecule_type": "DNA"})
    out = StringIO()
    SeqIO.write([rec], out, "genbank")
    marker = "FEATURES             Location/Qualifiers\n"
    return out.getvalue().replace(marker, marker + features.rstrip("\n") + "\n")


def _region_gbk_text(locus: str = "scaffold_1", length: int = 1000) -> str:
    """antiSMASH-like region record whose CDS carry upstream translations."""
    features = (
        "     source          1..1000\n"
        "     region          1..1000\n"
        '                     /product="terpene"\n'
        "     CDS             100..400\n"
        '                     /locus_tag="GENE_A"\n'
        '                     /translation="MAAAAAAAA"\n'
        "     CDS             500..800\n"
        '                     /locus_tag="GENE_B"\n'
        '                     /translation="MEEEEEEEE"'
    )
    return _genbank_text(locus, "a" * length, features)


def _ncbi_record(accession: str, version: int | None, length: int) -> SeqRecord:
    """An NCBI-style record: ``id`` is ``accession.version``, ``name`` (the LOCUS name) is not versioned."""
    rec_id = accession if version is None else f"{accession}.{version}"
    rec = SeqRecord(Seq("a" * length), id=rec_id, name=accession, description=".")
    rec.annotations["molecule_type"] = "DNA"
    return rec


class TestModels:
    """Test strict Pydantic schemas and serialization."""

    def test_tool_evidence(self):
        ev = ToolEvidence(
            tool_name="antismash",
            original_id="region01",
            raw_class="NRPS",
            start=1000,
            end=25000,
            score=0.95,
            metadata={"candidate": 1},
        )
        assert ev.tool_name == "antismash"
        assert ev.start == 1000
        assert ev.end == 25000
        data = ev.model_dump()
        assert data["original_id"] == "region01"
        # Provenance is optional: records written before the field existed load with None.
        assert ev.method is None
        assert data["method"] is None

    @pytest.mark.parametrize(
        "label",
        [
            "upstream:antiSMASH@8.0.1",
            "upstream:BiG-SCAPE@2.0.0-beta.1",
            "funsuite-heuristic:consensus-sweep",
            "not_computed",
        ],
    )
    def test_method_label_vocabulary_accepted(self, label):
        base = {"tool_name": "t", "original_id": "x", "raw_class": "NRPS", "start": 1, "end": 10}
        assert ToolEvidence(**base, method=label).method == label
        assert RawBGC(**base, scaffold="s1", method=label).to_evidence().method == label
        assert TierAStructurePrediction(bgc_id="b", consensus_class="NRPS", status="ok", method=label).method == label
        assert ChemicalClassification(bgc_id="b", method=label).method == label
        assert BioactivityProperties(bgc_id="b", method=label).method == label
        bgc = ConsolidatedBGC(
            consolidated_id="BGC_001_s1",
            scaffold="s1",
            consensus_class="NRPS",
            consensus_tier="Low",
            max_start=1,
            max_end=10,
            mobilome=MobilomeContext(),
            method=label,
            mibig_top_hit={"accession": "BGC0000001", "method": label},
        )
        assert bgc.method == label
        assert bgc.mibig_top_hit["method"] == label

    @pytest.mark.parametrize(
        "label",
        ["", "antiSMASH", "upstream:antiSMASH", "upstream:@8.0", "heuristic:x", "not computed", "upstream:a b@1"],
    )
    def test_method_label_vocabulary_rejected(self, label):
        base = {"tool_name": "t", "original_id": "x", "raw_class": "NRPS", "start": 1, "end": 10}
        with pytest.raises(ValueError, match="invalid method label"):
            ToolEvidence(**base, method=label)
        with pytest.raises(ValueError, match="invalid method label"):
            ConsolidatedBGC(
                consolidated_id="BGC_001_s1",
                scaffold="s1",
                consensus_class="NRPS",
                consensus_tier="Low",
                max_start=1,
                max_end=10,
                mobilome=MobilomeContext(),
                mibig_top_hit={"accession": "BGC0000001", "method": label},
            )

    def test_method_label_helpers(self):
        assert upstream_method("antiSMASH", "8.0.1") == "upstream:antiSMASH@8.0.1"
        assert heuristic_method("consensus-sweep") == "funsuite-heuristic:consensus-sweep"
        assert METHOD_NOT_COMPUTED == "not_computed"
        with pytest.raises(ValueError, match="invalid method label"):
            upstream_method("antiSMASH", "")
        with pytest.raises(ValueError, match="invalid method label"):
            heuristic_method("has space")

    def test_raw_bgc_to_evidence_copies_method(self):
        raw = RawBGC(
            tool_name="antismash",
            original_id="r1",
            scaffold="s1",
            start=1,
            end=10,
            raw_class="NRPS",
            method="upstream:antiSMASH@8.0.1",
        )
        assert raw.to_evidence().method == "upstream:antiSMASH@8.0.1"
        assert RawBGC(tool_name="t", original_id="r", scaffold="s", start=1, end=2, raw_class="A").to_evidence().method is None

    def test_gene_feature(self):
        gene = GeneFeature(
            locus_tag="GENE_001",
            start=1000,
            end=3000,
            strand=1,
            function="biosynthetic",
            is_core=True,
            domains=[{"id": "PF00501", "name": "Pfam:PF00501"}],
            origins=[
                ToolEvidence(
                    tool_name="corefinder",
                    original_id="GENE_001",
                    raw_class="PKS",
                    start=1000,
                    end=3000,
                )
            ],
        )
        assert gene.locus_tag == "GENE_001"
        assert gene.is_core is True
        assert len(gene.origins) == 1

    def test_mobilome_context(self):
        # T127: the context is a distance to a candidate captain and nothing else; a single-genome run
        # delimits no element, so there is no field to say one is linked.
        # T632: and the same facts for every captain on the contig; `None` is "not recorded"
        assert set(MobilomeContext.model_fields) == {"nearest_captain", "captains"}
        assert MobilomeContext().nearest_captain is None
        assert MobilomeContext().captains is None
        prox = CaptainProximity(
            gene_id="cap_01",
            contig="scaffold_1",
            distance_bp=1200,
            bgc_side="3prime",
            method=CAPTAIN_PROXIMITY_METHOD,
        )
        assert MobilomeContext(nearest_captain=prox).model_dump()["nearest_captain"]["distance_bp"] == 1200

    def test_consolidated_bgc_and_report_serialization(self):
        bgc = ConsolidatedBGC(
            consolidated_id="BGC_001_scaffold_1",
            scaffold="scaffold_1",
            consensus_class="Hybrid PKS-NRPS",
            consensus_tier="High",
            max_start=1000,
            max_end=50000,
            cassis_boundaries=(1200, 48000),
            genes=[],
            tool_predictions=[
                ToolEvidence(
                    tool_name="antismash",
                    original_id="r1",
                    raw_class="NRPS",
                    start=1000,
                    end=45000,
                ),
                ToolEvidence(
                    tool_name="fbgm",
                    original_id="f1",
                    raw_class="PKS",
                    start=1500,
                    end=50000,
                ),
            ],
            mobilome=MobilomeContext(),
        )
        report = ConsolidatedSampleReport(
            sample_id="SAMPLE_A",
            assembly_id="scaffold_1",
            created_at="2026-09-11T12:00:00Z",
            tools_detected=["antismash", "fbgm"],
            total_consolidated_bgcs=1,
            tier_summary={"High": 1, "Medium": 0, "Low": 0},
            class_summary={"Hybrid PKS-NRPS": 1},
            bgcs=[bgc],
        )
        json_str = report.model_dump_json()
        restored = ConsolidatedSampleReport.model_validate_json(json_str)
        assert restored.sample_id == "SAMPLE_A"
        assert len(restored.bgcs) == 1
        assert restored.bgcs[0].consensus_tier == "High"


class TestBigscapeMetadata:
    """``metadata.bigscape`` is typed (T64): the GCF network reads its cutoff and edges."""

    RUN_C07 = "funsuite_candidates_2026-09-24_11-15-34"

    @staticmethod
    def _report(bigscape: object) -> dict:
        return {"sample_id": "S", "created_at": "2026-09-28T00:00:00Z", "metadata": {"bigscape": bigscape}}

    def _completed(self) -> dict:
        # Real BiG-SCAPE 2.0.3 edges of the committed fixture (cutoff 0.7, bins other + terpene).
        _, edges = parse_bigscape_results(BIGSCAPE_FIXTURES, cutoff=0.7, run_label=self.RUN_C07)
        return {
            "status": "completed",
            "method": "upstream:big-scape@2.0.3",
            "run_label": self.RUN_C07,
            "cutoff": 0.7,
            "gcf_count": 3,
            "edges": [{**edge, "source_bgc": None, "target_bgc": None} for edge in edges],
        }

    def test_real_run_record_validates_and_is_kept_as_written(self):
        meta = self._completed()
        report = ConsolidatedSampleReport.model_validate(self._report(meta))
        assert report.metadata["bigscape"] == meta
        parsed = BigscapeMetadata.model_validate(meta)
        assert {e.bin for e in parsed.edges} == {"other", "terpene"}
        # BiG-SCAPE keeps distance < cutoff on the unrounded value and writes two decimals.
        assert all(0.0 <= e.distance <= parsed.cutoff for e in parsed.edges)

    def test_skipped_run_and_reports_without_a_run_load(self):
        skipped = {"status": "skipped", "reason": "no candidate BGCs to cluster"}
        assert BigscapeMetadata.model_validate(skipped).edges == []
        assert ConsolidatedSampleReport.model_validate(self._report(skipped)).metadata["bigscape"] == skipped
        pre_t48 = {"sample_id": "S", "created_at": "2026-09-28T00:00:00Z", "metadata": {"total_starships": 0}}
        assert "bigscape" not in ConsolidatedSampleReport.model_validate(pre_t48).metadata

    @pytest.mark.parametrize(
        "change, message",
        [
            ({"cutoff": None}, "needs cutoff"),
            ({"method": None, "run_label": None}, "needs method, run_label"),
            ({"method": "big-scape 2.0.3"}, "invalid method label"),
            ({"status": "failed"}, "status"),
            ({"status": "skipped", "reason": None}, "needs a reason"),
            ({"status": "skipped", "reason": "x"}, "has no edges"),
        ],
    )
    def test_malformed_run_records_are_rejected(self, change: dict, message: str):
        with pytest.raises(ValueError, match=message):
            ConsolidatedSampleReport.model_validate(self._report({**self._completed(), **change}))

    def test_malformed_edge_is_rejected(self):
        meta = self._completed()
        meta["edges"][0] = {**meta["edges"][0], "distance": "close"}
        with pytest.raises(ValueError, match="distance"):
            ConsolidatedSampleReport.model_validate(self._report(meta))


class TestMibigBlastMetadata:
    """``metadata.mibig_blast`` (T431): the search ran or was skipped, and why, so a BGC with no hit is not read as novel when no search was made."""

    @staticmethod
    def _report(record: object) -> dict:
        return {"sample_id": "S", "created_at": "2026-10-23T00:00:00Z", "metadata": {"mibig_blast": record}}

    @staticmethod
    def _diagnostics() -> dict:
        from dataclasses import asdict

        from funsuite_bgc_np.mibig_blast import KcbBgcCounts, mibig_search_diagnostics

        rows = [
            {"bgc_key": "k1", "status": "searched", "query_proteins": 12, "dropped_no_translation": 0, "dropped_too_short": 1, "dropped_duplicate_name": 0},
            {"bgc_key": "k2", "status": "no_query_proteins", "query_proteins": 0, "dropped_no_translation": 0, "dropped_too_short": 0, "dropped_duplicate_name": 0},
            {"bgc_key": "k3", "status": "skipped_parser_hit", "query_proteins": None, "dropped_no_translation": None, "dropped_too_short": None, "dropped_duplicate_name": None},
        ]
        counts = {"k1": asdict(KcbBgcCounts(raw_rows=40, rows_kept=12, references_with_rows=3, references_ranked=1))}
        return mibig_search_diagnostics(rows, 0.01, counts, 1)

    def test_a_search_that_ran_is_recorded_with_the_run_logs_own_sentence_and_the_counts(self):
        from funsuite_bgc_np.mibig_blast import KCB_METHOD, describe_mibig_search

        diagnostics = self._diagnostics()
        record = mibig_blast_record(diagnostics, 1)
        assert record["status"] == "completed" and record["method"] == KCB_METHOD
        assert record["summary"] == describe_mibig_search(diagnostics)
        assert record["outcome"] == "ranked"
        assert (record["bgcs_seen"], record["bgcs_searched"], record["bgcs_ranked"]) == (3, 1, 1)
        assert (record["bgcs_skipped_parser_hit"], record["bgcs_no_query_proteins"], record["query_proteins"]) == (1, 1, 12)
        assert MibigBlastMetadata.model_validate(record).bgcs_ranked == 1
        assert ConsolidatedSampleReport.model_validate(self._report(record)).metadata["mibig_blast"] == record

    def test_a_search_that_returned_no_block_is_recorded_without_invented_counts(self):
        record = mibig_blast_record({}, 4)
        assert record["outcome"] == "not_recorded" and record["bgcs_ranked"] == 4
        assert record["summary"] == "MIBiG search: 4 candidate BGC(s) ranked by antiSMASH KnownClusterBlast scoring"
        assert "bgcs_searched" not in record and "query_proteins" not in record
        MibigBlastMetadata.model_validate(record)

    def test_skipped_records_and_reports_written_before_it_load(self):
        skipped = {"status": "skipped", "reason": MIBIG_SKIPPED_REASON}
        assert ConsolidatedSampleReport.model_validate(self._report(skipped)).metadata["mibig_blast"] == skipped
        assert "mibig_blast" not in ConsolidatedSampleReport.model_validate({"sample_id": "S", "created_at": "2026-09-28T00:00:00Z"}).metadata

    @pytest.mark.parametrize(
        "record, message",
        [
            ({"status": "skipped"}, "needs a reason"),
            ({"status": "completed", "summary": "x", "outcome": "ranked"}, "needs method"),
            ({"status": "failed", "reason": "x"}, "status"),
        ],
    )
    def test_malformed_records_are_rejected(self, record: dict, message: str):
        with pytest.raises(ValueError, match=message):
            ConsolidatedSampleReport.model_validate(self._report(record))

    def test_the_consolidation_records_what_it_was_asked_for(self, tmp_path, monkeypatch):
        sample = TestStarfishCaptainReport()._sample_dir(tmp_path)
        asked = consolidate_sample(sample_dir=sample, run_mibig_blast=False, run_bigscape=False)
        assert asked.metadata["mibig_blast"] == {"status": "skipped", "reason": MIBIG_SKIPPED_REASON}
        assert asked.metadata["bigscape"] == {"status": "skipped", "reason": BIGSCAPE_SKIPPED_REASON}
        assert "--skip-mibig-blast" in MIBIG_SKIPPED_REASON and "--skip-bigscape" in BIGSCAPE_SKIPPED_REASON

        # a search that ran: the real record of the run, from the diagnostics block the search fills
        def search(raw_bgcs, diagnostics=None, **kwargs):
            diagnostics.update(self._diagnostics())
            return 1

        monkeypatch.setattr("funsuite_bgc_np.consolidation.etl.annotate_raw_bgcs_with_mibig", search)
        ran = consolidate_sample(sample_dir=sample, run_mibig_blast=True, run_bigscape=False)
        assert ran.metadata["mibig_blast"]["status"] == "completed"
        assert ran.metadata["mibig_blast"]["bgcs_searched"] == 1
        json_file = sample / "consolidated" / "fungi_bgc_consolidated.json"
        assert json.loads(json_file.read_text(encoding="utf-8"))["metadata"]["mibig_blast"] == ran.metadata["mibig_blast"]

    @staticmethod
    def _prediction(status: str, **fields) -> MibigPredictionSearch:
        return MibigPredictionSearch(bgc_key=f"tool_s_{status}", tool_name="tool", original_id=status, status=status, **fields)

    def test_a_bgcs_search_status_rolls_up_its_predictions_without_inventing_one(self):
        """T444: searched wins, then skipped_parser_hit, then no_query_proteins (with the first reason); no record is "not recorded", not "not searched"."""
        reason = "no protein to search: neither its region GenBank nor the assembly holds a CDS inside its span"
        searched = self._prediction("searched", query_proteins=3, protein_source="assembly")
        skipped = self._prediction("skipped_parser_hit", parser_hit_accession="BGC0000001.5")
        hopeless = self._prediction("no_query_proteins", query_proteins=0, reason=reason)

        def raw(search) -> RawBGC:
            return RawBGC(tool_name="tool", original_id="x", scaffold="s", start=1, end=9, raw_class="PKS", mibig_search=search)

        assert rollup_mibig_search([raw(None)]) is None and rollup_mibig_search([]) is None
        assert rollup_mibig_search([raw(hopeless), raw(searched), raw(skipped)]).status == "searched"
        assert rollup_mibig_search([raw(hopeless), raw(skipped)]).status == "skipped_parser_hit"
        rolled = rollup_mibig_search([raw(None), raw(hopeless)])
        assert (rolled.status, rolled.reason, rolled.method) == ("no_query_proteins", reason, "funsuite-heuristic:mibig-search-status")
        assert [p.status for p in rollup_mibig_search([raw(hopeless), raw(searched), raw(skipped)]).predictions] == [
            "no_query_proteins", "searched", "skipped_parser_hit",
        ]  # every prediction's own record is kept, in order

    def test_the_consolidation_writes_each_bgcs_search_status_and_an_older_report_loads_without_it(self, tmp_path, monkeypatch):
        sample = TestStarfishCaptainReport()._sample_dir(tmp_path)
        reason = "no protein to search: 1 CDS without a derivable translation (first: G1, no /translation and none can be derived: internal stop codon)"

        def search(raw_bgcs, diagnostics=None, **kwargs):
            for raw in raw_bgcs:  # the gliotoxin locus is searched, the other BGC has nothing to send
                if raw.scaffold == "NC_007199.1":
                    raw.mibig_search = self._prediction("searched", query_proteins=5, protein_source="assembly")
                else:
                    raw.mibig_search = self._prediction("no_query_proteins", query_proteins=0, reason=reason)
            diagnostics.update(self._diagnostics())
            return 0

        monkeypatch.setattr("funsuite_bgc_np.consolidation.etl.annotate_raw_bgcs_with_mibig", search)
        report = consolidate_sample(sample_dir=sample, run_mibig_blast=True, run_bigscape=False)
        by_scaffold = {bgc.scaffold: bgc.mibig_search for bgc in report.bgcs}
        assert by_scaffold["NC_007199.1"].status == "searched" and by_scaffold["NC_007199.1"].reason is None
        assert (by_scaffold["NC_007195.1"].status, by_scaffold["NC_007195.1"].reason) == ("no_query_proteins", reason)
        # the evidence of the tool prediction does not carry the status twice
        assert all("mibig_search" not in evidence.metadata for bgc in report.bgcs for evidence in bgc.tool_predictions)
        raw = json.loads((sample / "consolidated" / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))
        assert ConsolidatedSampleReport.model_validate(raw).model_dump(mode="json") == raw
        written = {b["scaffold"]: b["mibig_search"] for b in raw["bgcs"]}
        assert written["NC_007195.1"]["status"] == "no_query_proteins" and written["NC_007195.1"]["predictions"][0]["reason"] == reason

        # a search that was not made, and a report written before T444, record nothing: "not recorded", never "not searched"
        skipped = consolidate_sample(sample_dir=sample, run_mibig_blast=False, run_bigscape=False)
        assert all(bgc.mibig_search is None for bgc in skipped.bgcs)
        older = {key: value for key, value in raw["bgcs"][0].items() if key != "mibig_search"}
        assert ConsolidatedBGC.model_validate(older).mibig_search is None

    def test_a_sample_with_no_candidate_says_there_was_nothing_to_search(self, tmp_path):
        sample_dir = tmp_path / "EMPTY"
        sample_dir.mkdir()
        rec = SeqRecord(Seq("ATGAAAGGGTTTCCC" * 10), id="scaffold_1", name="scaffold_1")
        rec.annotations["molecule_type"] = "DNA"
        genome = sample_dir / "genome.gbk"
        SeqIO.write(rec, str(genome), "genbank")
        report = consolidate_sample(sample_dir=sample_dir, assembly_path=genome, run_mibig_blast=True, run_bigscape=True)
        assert report.metadata["mibig_blast"] == {"status": "skipped", "reason": "no candidate BGCs to search"}
        assert report.metadata["bigscape"] == {"status": "skipped", "reason": "no candidate BGCs to cluster"}


class TestCorefinderMetadata:
    """``metadata.corefinder`` is typed (T431): the three records the consolidation writes load, a malformed one is refused."""

    @staticmethod
    def _report(record: object) -> dict:
        return {"sample_id": "S", "created_at": "2026-10-23T00:00:00Z", "metadata": {"corefinder": record}}

    @pytest.mark.parametrize(
        "record",
        [
            {"status": "completed", "reused": True, "reused_from": "r/consolidated/corefinder", "output_dir": "r/consolidated/corefinder", "bgcs_enriched": 9},
            {"status": "completed", "reused": False, "reused_from": None, "output_dir": "r/consolidated/corefinder", "bgcs_enriched": 0},
            {"status": "skipped", "reason": "no cluster GenBank carries a CDS with a translation"},
            {"status": "failed", "output_dir": "r/consolidated/corefinder", "error": "CoreFinder exited with status 1"},
        ],
    )
    def test_the_records_the_consolidation_writes_load_and_are_kept_as_written(self, record: dict):
        loaded = ConsolidatedSampleReport.model_validate(self._report(record))
        assert loaded.metadata["corefinder"] == record
        assert CorefinderMetadata.model_validate(record).status == record["status"]

    @pytest.mark.parametrize("record", [{"status": "running"}, {"status": "completed", "bgcs_enriched": "many"}, {"reason": "x"}])
    def test_a_malformed_record_is_refused(self, record: dict):
        with pytest.raises(ValueError):
            ConsolidatedSampleReport.model_validate(self._report(record))

    def test_the_consolidation_writes_the_failure_it_records(self, tmp_path):
        """A failed CoreFinder run (the tool stood in for by a call that raises) is recorded by the consolidation's own code and validates."""
        from funsuite_bgc_np.consolidation import etl

        report = ConsolidatedSampleReport.model_validate({"sample_id": "S", "created_at": "2026-10-23T00:00:00Z"})
        etl._record_corefinder_failure(report, tmp_path / "corefinder", RuntimeError("boom"), None, None)
        assert report.metadata["corefinder"]["status"] == "failed" and "boom" in report.metadata["corefinder"]["error"]
        CorefinderMetadata.model_validate(report.metadata["corefinder"])


class TestOntologyAndUtils:
    """Test product class ontology and coordinate utilities."""

    @pytest.mark.parametrize(
        "raw,expected",
        [
            ("t1pks", "PKS"),
            ("PKS-like", "PKS"),
            ("t3pks", "PKS"),
            ("nrps", "NRPS"),
            ("NRPS-like", "NRPS"),
            ("hybrid pks-nrps", "Hybrid PKS-NRPS"),
            ("pks-nrps", "Hybrid PKS-NRPS"),
            ("terpene", "Terpene"),
            ("ripp", "RiPP"),
            ("lanthipeptide", "RiPP"),
            ("isocyanide", "Isocyanide"),
            ("indole", "Alkaloid"),
            ("saccharide", "Saccharide"),
            ("unknown_class_xyz", "Other"),
        ],
    )
    def test_standardize_product_class(self, raw, expected):
        assert standardize_product_class(raw) == expected

    def test_synthesize_consensus_class(self):
        # Hybrid overrides separate PKS and NRPS
        cls = synthesize_consensus_class(["PKS", "NRPS"])
        assert cls == "Hybrid PKS-NRPS"

        # Direct Hybrid
        cls = synthesize_consensus_class(["Hybrid PKS-NRPS", "PKS"])
        assert cls == "Hybrid PKS-NRPS"

        # Majority rule
        cls = synthesize_consensus_class(["Terpene", "Terpene", "RiPP"])
        assert cls == "Terpene"

        # Empty fallback
        cls = synthesize_consensus_class([])
        assert cls == "Other"

    def test_standardize_scaffold_name(self, tmp_path):
        # The set production resolves against: the record ids of what
        # load_or_synthesize_genome_records returns for a versioned GenBank, whose dictionary
        # also holds each record's unversioned alias (T107).
        gbk = tmp_path / "assembly.gbk"
        SeqIO.write([_ncbi_record("NC_007194", 1, 500), _ncbi_record("NC_007195", 1, 500)], gbk, "genbank")
        records, _, _ = genome_io.load_or_synthesize_genome_records(
            genome_io.GenomeSources(sample_name="AF293", gbk_path=gbk)
        )
        assert set(records) == {"NC_007194.1", "NC_007194", "NC_007195.1", "NC_007195"}  # aliases included
        known = genome_io.assembly_record_ids(records)
        assert known == {"NC_007194.1", "NC_007195.1"}

        assert standardize_scaffold_name("NC_007194", known) == "NC_007194.1"
        assert standardize_scaffold_name(" NC_007194 ", known) == "NC_007194.1"
        assert standardize_scaffold_name("NC_007194.1", known) == "NC_007194.1"
        assert standardize_scaffold_name("unknown_scaffold", known) == "unknown_scaffold"
        assert standardize_scaffold_name("NC_007194", None) == "NC_007194"
        # The dictionary's keys are not scaffold names: with the alias "known", the unversioned
        # spelling stays as it is and antiSMASH's versioned one stays apart from it.
        assert standardize_scaffold_name("NC_007194", set(records)) == "NC_007194"

    def test_standardize_scaffold_name_without_versions_behaves_as_before(self):
        known = {"scaffold_1", "scaffold_10"}
        assert standardize_scaffold_name("scaffold_1", known) == "scaffold_1"
        assert standardize_scaffold_name("scaffold_10", known) == "scaffold_10"
        assert standardize_scaffold_name("scaffold_", known) == "scaffold_"

    def test_ambiguous_scaffold_alias_is_kept_and_warned_about(self, caplog):
        known = {"NC_AMBIG01.1", "NC_AMBIG01.2", "NC_007194.1"}
        with caplog.at_level(logging.WARNING, logger="funsuite_bgc_np.consolidation.ontology"):
            assert standardize_scaffold_name("NC_AMBIG01", known) == "NC_AMBIG01"
            assert standardize_scaffold_name("NC_AMBIG01", known) == "NC_AMBIG01"
            assert standardize_scaffold_name("NC_AMBIG01.3", known) == "NC_AMBIG01.3"
        warned = [r.getMessage() for r in caplog.records if "NC_AMBIG01.1, NC_AMBIG01.2" in r.getMessage()]
        assert len(warned) == 2, "one warning per distinct name, not one per BGC"
        assert "'NC_AMBIG01'" in warned[0] and "'NC_AMBIG01.3'" in warned[1]
        # an exact record id is never ambiguous
        assert standardize_scaffold_name("NC_AMBIG01.2", known) == "NC_AMBIG01.2"

    def test_version_aliases_are_lookup_keys_only_and_never_ambiguous(self):
        made = [
            _ncbi_record("NC_007194", 1, 50),
            _ncbi_record("NC_009999", 1, 50),
            _ncbi_record("NC_009999", 2, 50),
            _ncbi_record("chrA", None, 50),
            _ncbi_record("chrA", 1, 50),
        ]
        recs = {r.id: r for r in made}
        genome_io.add_version_aliases(recs)
        # unambiguous: the unversioned name finds the record
        assert recs["NC_007194"] is recs["NC_007194.1"]
        # NC_009999.1 and NC_009999.2 share a name: no alias, so no lookup can pick one
        assert "NC_009999" not in recs
        # an existing record is never replaced by another record's alias
        assert recs["chrA"].id == "chrA" and recs["chrA.1"].id == "chrA.1"
        assert genome_io.assembly_record_ids(recs) == {"NC_007194.1", "NC_009999.1", "NC_009999.2", "chrA", "chrA.1"}

    def test_calculate_interval_overlap(self):
        # Disjoint
        assert calculate_interval_overlap(100, 200, 300, 400) == 0

        # Partial overlap (150..200 = 51 bp)
        assert calculate_interval_overlap(100, 200, 150, 250) == 51

        # Identical
        assert calculate_interval_overlap(100, 200, 100, 200) == 101


class TestParsers:
    """Test parser behavior with synthetic mocks."""

    def test_antismash_parser_reads_real_json_report(self):
        """The JSON path against a real antiSMASH 8.0.4 report (see fixtures README)."""
        parser = AntiSMASHParser()
        assert parser.can_parse(ANTISMASH_FIXTURES) is True
        results = parser.parse(ANTISMASH_FIXTURES, "AF293")

        assert len(results) == 1
        bgc = results[0]
        assert bgc.tool_name == "antiSMASH_8"
        assert bgc.original_id == "region001"
        assert bgc.scaffold == "NC_007199.1"
        # antiSMASH reports the area as 0-based [9537, 110042); FunSuite stores 1-based
        # inclusive coordinates, so it is 9538..110042 -- exactly the 100505 bp the region
        # GenBank file holds.
        assert (bgc.start, bgc.end) == (9538, 110042)
        assert bgc.end - bgc.start + 1 == 100505
        assert bgc.raw_class == "NRPS, terpene"
        assert bgc.metadata["protoclusters_count"] == 2
        assert bgc.metadata["products"] == ["NRPS", "terpene"]

        # Core genes are not in the JSON at all; they come from the region GenBank.
        assert bgc.gbk_path == ANTISMASH_FIXTURES / "NC_007199.1.region001.gbk"
        assert bgc.core_genes == ["AFUA_6G09610", "AFUA_6G09660", "AFUA_6G09770"]
        assert len(bgc.all_genes) == 32
        assert set(bgc.core_genes) <= set(bgc.all_genes)
        assert bgc.gene_annotations["AFUA_6G09660"] == {
            "is_core": True,
            "is_tailoring": False,
            "function": "biosynthetic",
        }
        assert bgc.gene_annotations["AFUA_6G09590"]["is_tailoring"] is True

        # sec_met_domain hits, carried through verbatim and attributed to antiSMASH.
        assert bgc.domains
        assert {d["source"] for d in bgc.domains} == {"antiSMASH"}
        assert any(
            d["locus_tag"] == "AFUA_6G09660" and d["domain"].startswith("Condensation ")
            for d in bgc.domains
        )

        # KnownClusterBlast top hit, labelled with the version antiSMASH stamped itself; the
        # score parts are antiSMASH's serialised values, `score` its Score.score formula.
        description = "sesterfisherol/sesterfisheric acid/compound 6/compound 7a/compound 5/compound 8"
        assert bgc.mibig_top_hit == {
            "accession": "BGC0002162.3",
            "cluster_label": "c1",
            "description": description,
            "compound": description,
            "cluster_type": "terpene",
            "similarity": 100,
            # T479: the reference cluster's gene count, the JSON's `tags` (the denominator of `similarity`)
            "ref_genes_total": 2,
            "hits": 2,
            "core_gene_hits": 1,
            "core_bonus": 3,
            "synteny_score": 2,
            "blast_score": 2059.0,
            "score": 8,
            # Each pair also carries the reference gene's position in its reference cluster
            # (T164): antiSMASH's `subject.start` / `end` and its `"+"` / `"-"` as 1 / -1.
            "synteny_genes": [
                {
                    "source_locus": "AFUA_6G09760",
                    "target_locus": "NFIA_055490",
                    "identity": 76,
                    "target_start": 1,
                    "target_end": 1829,
                    "target_strand": -1,
                },
                {
                    "source_locus": "AFUA_6G09770",
                    "target_locus": "NFIA_055500",
                    "identity": 87,
                    "target_start": 2989,
                    "target_end": 5465,
                    "target_strand": 1,
                },
            ],
            "data_version": "4.0",
            "method": "upstream:antiSMASH@8.0.4",
        }

    def test_an_older_antismash_json_without_the_reference_tags_records_no_size(self):
        """T479: ``ref_genes_total`` is ``len(tags)``; a ranking entry without them is not given a size."""
        from funsuite_bgc_np.consolidation.parsers.antismash import _kcb_top_hit

        reference = {"accession": "BGC0000001.1", "cluster_label": "c1", "description": "x", "cluster_type": "PKS"}
        scoring = {"hits": 1, "core_gene_hits": 0, "core_bonus": 0, "synteny_score": 0, "blast_score": 10.0, "similarity": 50, "pairings": []}
        assert _kcb_top_hit(reference, scoring)["ref_genes_total"] is None
        assert _kcb_top_hit({**reference, "tags": ["a", "b", "c"]}, scoring)["ref_genes_total"] == 3

    def test_antismash_similarity_zero_is_not_replaced_by_blast_score(self):
        """A 0 % similarity is a value, not a gap to fill with the cumulative bit score."""
        from funsuite_bgc_np.consolidation.parsers.antismash import _kcb_top_hit

        hit = _kcb_top_hit(
            {"accession": "BGC0000001.5", "cluster_label": "c1", "description": "x", "cluster_type": "PKS"},
            {"hits": 1, "core_gene_hits": 0, "core_bonus": 0, "synteny_score": 0,
             "blast_score": 1929.0, "similarity": 0, "pairings": []},
        )
        assert hit["similarity"] == 0
        assert hit["blast_score"] == 1929.0

    def test_antismash_pairs_record_the_subject_position_and_never_invent_one(self):
        """T164: `target_start` / `target_end` / `target_strand` are the subject's own `start` / `end` /
        `strand` (`"+"` is 1, `"-"` is -1); a subject that lacks one, or spells it differently, gives
        `None` for it, never a guess."""
        from funsuite_bgc_np.consolidation.parsers.antismash import _kcb_top_hit

        def pair(**subject) -> dict:
            hit = _kcb_top_hit(
                {"accession": "BGC0000001.5", "cluster_label": "c1", "description": "x", "cluster_type": "PKS"},
                {
                    "hits": 1,
                    "core_gene_hits": 0,
                    "core_bonus": 0,
                    "synteny_score": 0,
                    "blast_score": 10.0,
                    "similarity": 50,
                    "pairings": [["in|c1|1-9|+|G1|prod", 0, {"name": "R1", "perc_ident": 80, **subject}]],
                },
            )
            (only,) = hit["synteny_genes"]
            return only

        assert pair(start=10, end=20, strand="+") == {
            "source_locus": "G1",
            "target_locus": "R1",
            "identity": 80,
            "target_start": 10,
            "target_end": 20,
            "target_strand": 1,
        }
        assert pair(start=10, end=20, strand="-")["target_strand"] == -1
        missing = pair()
        assert (missing["target_start"], missing["target_end"], missing["target_strand"]) == (None, None, None)
        odd = pair(start="10", end=True, strand="?")
        assert (odd["target_start"], odd["target_end"], odd["target_strand"]) == (None, None, None)

    def test_antismash_json_protoclusters_hold_no_core_genes(self):
        """antiSMASH 8 never serialises gene membership into the JSON areas.

        `gather_record_areas` (antismash/common/serialiser.py) writes protoclusters as
        category/start/end/core_start/core_end/product/tool. Reading `core_genes` from
        there always yielded an empty list, which is why the parser uses the region GenBank.
        """
        data = json.loads(
            (ANTISMASH_FIXTURES / "NC_007199.1_gliotoxin_slice.json").read_text(encoding="utf-8")
        )
        protoclusters = data["records"][0]["areas"][0]["protoclusters"]
        assert isinstance(protoclusters, dict)
        assert set(protoclusters) == {"0", "1"}
        for proto in protoclusters.values():
            assert "core_genes" not in proto
            assert set(proto) == {
                "category",
                "start",
                "end",
                "core_start",
                "core_end",
                "product",
                "tool",
            }

    def test_antismash_parser_region_gbk_without_json(self, tmp_path):
        """The GenBank-only fallback reads Orig. start/end from the structured comment.

        Biopython parses the `##antiSMASH-Data##` block into
        `annotations['structured_comment']`, never into `annotations['comment']`.
        """
        as_dir = tmp_path / "antismash"
        as_dir.mkdir()
        region_gbk = ANTISMASH_FIXTURES / "NC_007199.1.region001.gbk"
        shutil.copy(region_gbk, as_dir / region_gbk.name)

        rec = next(SeqIO.parse(str(region_gbk), "genbank"))
        assert "Orig. start" not in rec.annotations.get("comment", "")
        assert rec.annotations["structured_comment"]["antiSMASH-Data"]["Orig. start"] == "9537"

        results = AntiSMASHParser().parse(as_dir, "AF293")
        assert len(results) == 1
        bgc = results[0]
        assert bgc.original_id == "NC_007199.1.region001"
        assert (bgc.start, bgc.end) == (9538, 110042)
        assert bgc.raw_class == "NRPS"
        assert bgc.core_genes == ["AFUA_6G09610", "AFUA_6G09660", "AFUA_6G09770"]
        assert bgc.gbk_path == as_dir / region_gbk.name

    def test_antismash_parser_region_gbk_without_antismash_comment(self, tmp_path):
        """A region record with no antiSMASH comment spans the whole record, 1-based."""
        as_dir = tmp_path / "antismash"
        as_dir.mkdir()
        (as_dir / "scaffold_1.region001.gbk").write_text(_region_gbk_text())

        results = AntiSMASHParser().parse(as_dir, "sample")
        assert len(results) == 1
        assert (results[0].start, results[0].end) == (1, 1000)

    def test_corefinder_parser(self, tmp_path):
        cf_dir = tmp_path / "corefinder"
        cf_dir.mkdir()
        tsv_content = (
            "Gene\tStart\tEnd\tStrand\tRole\tProduct\tScore\tPfam\n"
            "gene_01\t1000\t3000\t+\tCore\tPKS\t0.98\tPF00109\n"
            "gene_02\t3500\t4500\t-\tTailoring\tMethyltransferase\t0.85\tPF08241\n"
        )
        (cf_dir / "sample_corefinder_summary.tsv").write_text(tsv_content, encoding="utf-8")
        parser = CoreFinderParser()
        assert parser.can_parse(cf_dir) is True
        results = parser.parse(cf_dir, "sample")
        assert len(results) == 1
        assert results[0].tool_name == "CoreFinder"
        assert "gene_01" in results[0].core_genes
        assert "gene_02" in results[0].all_genes

    def test_fbgm_parser(self, tmp_path):
        fbgm_dir = tmp_path / "fbgm"
        run_dir = fbgm_dir / "prediction_result" / "1790000000"
        run_dir.mkdir(parents=True)
        csv_content = (
            "BGC_id,contig,start,end,#pep,pep_id,putative_core_enzyme,pfam_description,"
            "confidence_score (mean),confidence_score (max)\n"
            "BGC_1,contig_1,5000,25000,1,['gene_t1'],\"{'gene_t1': [np.str_('TC')]}\",{},0.92,0.97\n"
        )
        (run_dir / "putative_BGC.csv").write_text(csv_content, encoding="utf-8")
        parser = FBGMParser()
        assert parser.can_parse(fbgm_dir) is True
        results = parser.parse(fbgm_dir, "sample")
        assert len(results) == 1
        assert results[0].tool_name == "f-BGM"
        assert results[0].raw_class == "TC"
        assert results[0].core_genes == ["gene_t1"]
        assert results[0].score == 0.92
        assert results[0].method == "upstream:f-bgm@unknown"  # no wrapper manifest here

    def test_starfish_parser_ignores_legacy_heuristic_outputs(self, tmp_path):
        # starfish_elements.tsv / starfish_summary.json were written by the Python
        # reimplementation removed in T17, not by starfish: never recognised again.
        sf_dir = tmp_path / "starfish"
        sf_dir.mkdir()
        (sf_dir / "starfish_elements.tsv").write_text(
            "element_id\tcontig\tstart\tend\tcaptain_locus\tbgc_classes\n"
            "ship_01\tscaffold_1\t10000\t45000\tcapt_01\tNRPS\n",
            encoding="utf-8",
        )
        (sf_dir / "starfish_summary.json").write_text(
            json.dumps(
                {
                    "elements": [
                        {
                            "element_id": "ship_json_01",
                            "contig_id": "scaffold_1",
                            "start": 10000,
                            "end": 45000,
                            "captain": {"locus_tag": "capt_json", "family": "galacticaFam"},
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        (sf_dir / "sample_starship_001.gbk").write_text("LOCUS stale\n//\n", encoding="utf-8")
        parser = StarfishParser()
        assert parser.can_parse(sf_dir) is False
        assert parser.parse(sf_dir, "sample") == []
        assert parser.parse_candidate_captains(sf_dir, "sample") == []

    def test_starfish_element_files_are_outside_the_single_genome_scope(self, tmp_path):
        # `starfish summarize` element files need comparison genomes (decision 7): without a
        # single-genome run manifest they stop consolidation instead of being skipped.
        sf_dir = tmp_path / "starfish"
        sf_dir.mkdir()
        (sf_dir / "sample.elements.bed").write_text(
            "scaffold_1\t9999\t45000\tship_01\n", encoding="utf-8"
        )
        (sf_dir / "sample.elements.feat").write_text("", encoding="utf-8")
        parser = StarfishParser()
        scope = "multi-genome starfish element calls are outside FunSuite's single-genome scope"
        with pytest.raises(ValueError, match=scope):
            parser.can_parse(sf_dir)
        with pytest.raises(ValueError, match=scope):
            parser.parse(sf_dir, "sample")
        with pytest.raises(ValueError, match=scope):
            parser.parse_candidate_captains(sf_dir, "sample")
        with pytest.raises(ValueError, match=scope):
            consolidate_sample(sample_dir=tmp_path, run_mibig_blast=False, run_bigscape=False)

    def test_merge_evidence_tiers(self):
        """T443 part d: the tier counts detector TYPES, not tools (a BGC without gene records reads the types of its predictions)."""
        merger = ConsensusMerger(min_overlap_bp=1)
        raw_bgcs = [
            # antiSMASH (rule_hmm), f-BGM (learned) and FunBGCeX (curated_homology) overlapping on scaffold_1 -> three types -> multi_evidence.
            # SMIPS is no BGC Mining detector (decision 41): it has no type and counts nowhere.
            RawBGC(tool_name="antismash", original_id="as1", scaffold="scaffold_1", start=1000, end=30000, raw_class="NRPS"),
            RawBGC(tool_name="f-BGM", original_id="f1", scaffold="scaffold_1", start=5000, end=32000, raw_class="NRPS"),
            RawBGC(tool_name="SMIPS", original_id="s1", scaffold="scaffold_1", start=8000, end=28000, raw_class="NRPS"),
            RawBGC(tool_name="FunBGCeX", original_id="c1", scaffold="scaffold_1", start=10000, end=25000, raw_class="NRPS"),
            # CoreFinder annotates, it does not detect (T447): it is no type, and alone it would not lift the tier
            RawBGC(tool_name="CoreFinder", original_id="c2", scaffold="scaffold_1", start=10000, end=25000, raw_class="NRPS"),
            # 2 types overlapping -> multi_evidence
            RawBGC(tool_name="antismash", original_id="as2", scaffold="scaffold_1", start=60000, end=80000, raw_class="Terpene"),
            RawBGC(tool_name="FunBGCeX", original_id="fb1", scaffold="scaffold_1", start=65000, end=85000, raw_class="Terpene"),
            # an icsbgc anchor gene and nothing else -> anchor_only
            RawBGC(tool_name="ICSBGC", original_id="i1", scaffold="scaffold_1", start=110000, end=130000, raw_class="Isocyanide"),
            # one type -> single_evidence; antiSMASH and the CASSIS it seeds are ONE type (CASSIS folded into rule_hmm, decision 56)
            RawBGC(tool_name="antismash", original_id="as3", scaffold="scaffold_1", start=200000, end=210000, raw_class="NRPS"),
            RawBGC(tool_name="antismash", original_id="as4", scaffold="scaffold_1", start=300000, end=310000, raw_class="NRPS"),
            RawBGC(tool_name="CASSIS", original_id="ca4", scaffold="scaffold_1", start=301000, end=309000, raw_class="NRPS"),
            # a cassis.pl window alone is a promoter type and nothing else -> anchor_only
            RawBGC(tool_name="CASSIS", original_id="ca5", scaffold="scaffold_1", start=400000, end=410000, raw_class="NRPS"),
        ]
        merged = merger.merge(raw_bgcs)
        assert len(merged) == 6
        assert all(m.method == "funsuite-heuristic:consensus-sweep" for m in merged)

        tiers = {m.max_start: m.consensus_tier for m in merged}
        assert tiers[1000] == "multi_evidence"
        assert tiers[60000] == "multi_evidence"
        assert tiers[110000] == "anchor_only"
        assert tiers[200000] == "single_evidence"
        assert tiers[300000] == "single_evidence"  # antiSMASH + CASSIS: one type once folded
        assert tiers[400000] == "anchor_only"
        three = next(m for m in merged if m.max_start == 1000)
        assert three.tier_basis.scope == "predictions" and three.tier_basis.types == ["rule_hmm", "curated_homology", "learned"]
        assert three.tier_rule_version == "1:m2:aanchor+promoter"


#: The Starship element keys that every ``mobilome`` object of a report written before T127 holds, with the
#: constants the retired producer always wrote (a single-genome run delimits no element). The model has no
#: field for them any more; ``extra="ignore"`` lets such a report load. The TSV columns (two of them under the
#: names ``starship_element`` and ``starship_distance``), the GFF3 attribute and the GenBank qualifiers carried
#: the same constants.
RETIRED_MOBILOME_KEYS = {
    "is_starship_linked": False,
    "element_id": None,
    "captain_gene": None,
    "distance_to_bgc": -1,
    "tir_boundaries": None,
}
RETIRED_EXPORT_NAMES = {*RETIRED_MOBILOME_KEYS, "starship_element", "starship_distance", "starship_linked"}


def names_retired_export_word(text: str) -> list[str]:
    """The retired names ``text`` holds as a whole word: ``captain_gene`` is retired, ``starship_captain_genes`` (the core
    extent's flag, T443 part b) is another name and does not count."""
    return [word for word in RETIRED_EXPORT_NAMES if re.search(rf"(?<![A-Za-z0-9_]){re.escape(word)}(?![A-Za-z0-9_])", text)]


class TestStarfishCaptainReport:
    """Single-genome starfish records in the consolidated report (T77), from the real T31 fixture.

    ``tests/fixtures/starfish`` is a real ``funsuite starfish`` run on Af293 (README there). The
    f-BGM table next to it is synthetic and only places BGCs for the proximity check: one on the
    gliotoxin locus of chromosome 6 in genome coordinates (the antiSMASH fixture's region
    ``9538..110042`` of the slice starting at 2,300,000), one on ``NC_007195.1``, the chromosome
    without a candidate captain.
    """

    SAMPLE = "GCF_000002655.1"
    GLIOTOXIN = ("NC_007199.1", 2309538, 2410042)
    NO_CAPTAIN = ("NC_007195.1", 100000, 150000)

    def _sample_dir(self, tmp_path: Path) -> Path:
        sample_dir = tmp_path / self.SAMPLE
        shutil.copytree(
            STARFISH_FIXTURES, sample_dir / "starfish", ignore=shutil.ignore_patterns("no_gene_models")
        )
        run_dir = sample_dir / "fbgm" / "prediction_result" / "1790000000"
        run_dir.mkdir(parents=True)
        header = (
            "BGC_id,contig,start,end,#pep,pep_id,putative_core_enzyme,pfam_description,"
            "confidence_score (mean),confidence_score (max)\n"
        )
        rows = "".join(
            f"BGC_{i},{contig},{start},{end},1,['g{i}'],\"{{'g{i}': [np.str_('NRPS')]}}\",{{}},0.9,0.9\n"
            for i, (contig, start, end) in enumerate((self.GLIOTOXIN, self.NO_CAPTAIN), 1)
        )
        (run_dir / "putative_BGC.csv").write_text(header + rows, encoding="utf-8")
        return sample_dir

    def test_report_json_round_trips_the_candidate_captains(self, tmp_path):
        sample_dir = self._sample_dir(tmp_path)
        report = consolidate_sample(sample_dir=sample_dir, run_mibig_blast=False, run_bigscape=False)

        json_file = sample_dir / "consolidated" / "fungi_bgc_consolidated.json"
        raw = json.loads(json_file.read_text(encoding="utf-8"))
        loaded = ConsolidatedSampleReport.model_validate(raw)
        assert loaded.model_dump(mode="json") == raw == report.model_dump(mode="json")

        assert "starfish" in loaded.tools_detected
        # the written report holds the model's fields and nothing else: no element list (T90)
        assert set(raw) == set(ConsolidatedSampleReport.model_fields) - {"genes_outside_bgcs"}  # written only for a Gene Prediction input (T614)
        expected = StarfishParser().parse_candidate_captains(STARFISH_FIXTURES, self.SAMPLE)
        assert expected, "the T31 fixture holds candidate captains"
        # T448: the command records what it was asked for (tests/test_run_record.py reads it); the rest of the metadata is what it was
        assert raw["metadata"].pop("parameters")["source"] == "funsuite-cli"
        # T651: and the code that wrote the report (tests/test_step_provenance.py reads it; the conftest makes it `not_available`)
        assert [raw["metadata"].pop(key) for key in ("funsuite_commit", "funsuite_dirty", "funsuite_dirty_files")] == ["not_available", None, None]
        # T141: starfish ran and called no BGC (its normal result); the note says what it did read.
        assert raw["metadata"] == {
            "total_raw_predictions": 2,
            # the threshold the nearest captains were kept under (T192), whichever path ran
            "captain_max_distance_bp": 1000,
            "tool_runs": {
                "f-BGM": {"predictions": 2, "notes": []},
                "starfish": {
                    "predictions": 0,
                    "notes": [
                        f"{len(expected)} candidate captain(s) read (a single-genome run delimits no "
                        "Starship element and calls no BGC)"
                    ],
                },
            },
            # T431: the two searches this call did not ask for are recorded as skipped, with the reason
            "bigscape": {"status": "skipped", "reason": BIGSCAPE_SKIPPED_REASON},
            "mibig_blast": {"status": "skipped", "reason": MIBIG_SKIPPED_REASON},
            # T443 a: the rule the genes' detector_support followed, with the type of each detector merged (here f-BGM)
            "gene_support": {
                "rule_version": GENE_SUPPORT_RULE_VERSION,
                "method": "funsuite-heuristic:gene-detector-support",
                "detector_types": {"f-BGM": "learned"},
                "tier_fold": {"promoter": "rule_hmm"},
                "membership": MEMBERSHIP_RULE,
            },
            # T443 b: the rule the BGCs' core extents followed, with the constants it ran with
            "core_extent": core_extent_metadata().model_dump(mode="json"),
            # T443 d: the rule the BGCs' evidence tier followed, with the constants it ran with
            "tier_rule": evidence_tier_metadata().model_dump(mode="json"),
            # T443 c: the rule the BGCs' split followed; none of this sample's BGCs holds two anchors, so no decision is recorded
            "split_rule": split_rule_metadata().model_dump(mode="json"),
            # T479: the rule that decides which MIBiG hit may name a BGC, with the numbers it ran with
            "mibig_label_rule": mibig_label_rule_metadata(),
        }
        assert [c.model_dump() for c in loaded.starfish_captains] == [c.model_dump() for c in expected]
        for captain in raw["starfish_captains"]:
            assert captain["method"] == "upstream:starfish@1.1.0"
            assert captain["boundaries"] is None
            assert captain["boundary_method"] == "not_computed"
            assert captain["scope"] == "single-genome"

    def test_bgcs_get_the_nearest_captain_and_no_starship_link(self, tmp_path):
        # a threshold no contig reaches: the nearest captain at any distance, as before T192
        report = consolidate_sample(
            sample_dir=self._sample_dir(tmp_path),
            run_mibig_blast=False,
            run_bigscape=False,
            captain_max_distance_bp=10**9,
        )
        by_scaffold = {b.scaffold: b for b in report.bgcs}
        assert set(by_scaffold) == {self.GLIOTOXIN[0], self.NO_CAPTAIN[0]}

        contig, start, end = self.GLIOTOXIN
        on_contig = [c for c in report.starfish_captains if c.contig == contig]
        # none of them overlaps the locus, so each distance is the plain 1-based gap
        gaps = {c.gene_id: max(start, c.start) - min(end, c.end) - 1 for c in on_contig}
        assert all(
            gap >= 0 for gap in gaps.values()
        ), "fixture captains on chromosome 6 lie outside the gliotoxin locus"
        nearest = min(on_contig, key=lambda c: gaps[c.gene_id])
        downstream = start > nearest.end if nearest.strand == 1 else end < nearest.start

        prox = by_scaffold[contig].mobilome.nearest_captain
        assert prox is not None
        assert prox.method == CAPTAIN_PROXIMITY_METHOD == "funsuite-heuristic:captain-proximity"
        assert (prox.gene_id, prox.contig, prox.captain_family) == (
            nearest.gene_id,
            contig,
            nearest.captain_family,
        )
        assert prox.distance_bp == gaps[nearest.gene_id]
        assert prox.bgc_side == ("3prime" if downstream else "5prime")

        assert by_scaffold[self.NO_CAPTAIN[0]].mobilome.nearest_captain is None
        for bgc in report.bgcs:
            assert set(bgc.mobilome.model_dump()) == {"nearest_captain", "captains"}  # no element field (T127)
        # T632: the list holds EVERY captain of the contig in coordinate order, the nearest one's record among them
        listed = by_scaffold[contig].mobilome.captains
        assert [c.gene_id for c in listed] == [c.gene_id for c in sorted(on_contig, key=lambda c: (c.start, c.end, c.gene_id))]
        assert {c.gene_id: c.distance_bp for c in listed} == gaps
        assert prox in listed
        assert by_scaffold[self.NO_CAPTAIN[0]].mobilome.captains == []  # recorded: none on that contig
        # the sample has no genome record, so no BGC gene to orient the captain against (T192)
        assert (prox.captain_strand, prox.first_gene_id, prox.first_gene_strand) == (nearest.strand, None, None)
        assert prox.strand_relation == "undetermined"
        assert report.metadata["captain_max_distance_bp"] == 10**9

    def test_the_default_threshold_keeps_no_captain_beyond_1000_bp_and_the_boundary_is_inclusive(self, tmp_path):
        """T192, on the real starfish fixture: no captain of chromosome 6 lies within 1000 bp of the
        gliotoxin locus, so the default drops it; a threshold of exactly its distance keeps it, one
        base less drops it, and the report records the threshold in force."""
        sample_dir = self._sample_dir(tmp_path)
        default = consolidate_sample(sample_dir=sample_dir, run_mibig_blast=False, run_bigscape=False)
        assert [b.mobilome.nearest_captain for b in default.bgcs] == [None, None]
        assert default.metadata["captain_max_distance_bp"] == TOOL_DEFAULTS["consolidation"]["captain_max_distance_bp"] == 1000
        # every captain is still in the report: the threshold only decides who is a BGC's nearest
        assert default.starfish_captains
        # no BGC keeps a captain, so the exports carry none: empty cells, no attribute (T195)
        out = sample_dir / "consolidated"
        with open(out / "fungi_bgc_consolidated.tsv", encoding="utf-8", newline="") as fh:
            rows = list(csv.reader(fh, delimiter="\t"))
        assert len(rows) == 3 and {len(row) for row in rows} == {22 + len(CORE_EXPORT_FIELDS) + len(TIER_EXPORT_FIELDS)}
        assert [row[17:22] for row in rows[1:]] == [[""] * 5] * 2
        gff3 = (out / "fungi_bgc_consolidated.gff3").read_text(encoding="utf-8")
        assert "captain" not in gff3

        contig, start, end = self.GLIOTOXIN
        gap = min(max(start, c.start) - min(end, c.end) - 1 for c in default.starfish_captains if c.contig == contig)
        assert gap > 1000, "the fixture's nearest captain is farther than the default threshold"
        at_gap = consolidate_sample(
            sample_dir=sample_dir, run_mibig_blast=False, run_bigscape=False, captain_max_distance_bp=gap
        )
        kept = {b.scaffold: b.mobilome.nearest_captain for b in at_gap.bgcs}
        assert kept[contig] is not None and kept[contig].distance_bp == gap
        assert kept[self.NO_CAPTAIN[0]] is None
        below = consolidate_sample(
            sample_dir=sample_dir, run_mibig_blast=False, run_bigscape=False, captain_max_distance_bp=gap - 1
        )
        assert all(b.mobilome.nearest_captain is None for b in below.bgcs)
        written = json.loads((sample_dir / "consolidated" / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))
        assert written["metadata"]["captain_max_distance_bp"] == gap - 1

    @pytest.mark.parametrize("bad", [-1, 1.5, "1000", None])
    def test_a_wrong_threshold_stops_the_consolidation_before_it_reads_anything(self, tmp_path, bad):
        with pytest.raises(ValueError, match="captain_max_distance_bp"):
            consolidate_sample(sample_dir=tmp_path / "absent", captain_max_distance_bp=bad)

    def test_reports_written_before_the_field_existed_still_load(self):
        report = ConsolidatedSampleReport.model_validate(
            {"sample_id": "old", "created_at": "2026-01-01T00:00:00+00:00", "bgcs": []}
        )
        assert report.starfish_captains == []
        assert MobilomeContext.model_validate({}).nearest_captain is None

    def test_reports_with_the_retired_element_list_still_load(self):
        # Reports written before T90 carry the always-empty Starship element list (and those of
        # the engine deleted in T17 could fill it). The report model ignores unknown keys, so
        # they load; the list is not kept, so a reloaded report is written back without it.
        retired = "mobilome_elements"
        legacy = {
            "sample_id": "old",
            "created_at": "2026-09-24T00:00:00+00:00",
            "bgcs": [],
            retired: [{"element_id": "ship_1", "scaffold": "scaffold_1", "start": 1, "end": 9}],
            "starfish_captains": [],
            "metadata": {"total_raw_predictions": 0, "total_starships": 1},
        }
        report = ConsolidatedSampleReport.model_validate(legacy)
        dumped = report.model_dump(mode="json")
        assert set(legacy) - set(dumped) == {retired}
        assert set(dumped) == set(ConsolidatedSampleReport.model_fields) - {"genes_outside_bgcs"}  # written only for a Gene Prediction input (T614)
        assert dumped["metadata"] == legacy["metadata"]  # free-form provenance is kept as written
        assert ConsolidatedSampleReport.model_validate(dumped).model_dump(mode="json") == dumped

    def test_reports_with_the_retired_mobilome_element_keys_still_load(self, tmp_path):
        """T127: a report written before the five constant element fields were removed still loads.

        ``MobilomeContext`` ignores the keys, ``nearest_captain`` is read as written, and what is written
        back (JSON, TSV, GFF3) no longer carries them.
        """
        captain = {
            "gene_id": "AFUA_6G09800",
            "captain_family": "tardis",
            "contig": "NC_007199.1",
            "distance_bp": 0,
            "bgc_side": "overlaps",
            "method": CAPTAIN_PROXIMITY_METHOD,
        }

        def old_bgc(index: int, mobilome: dict) -> dict:
            return {
                "consolidated_id": f"BGC_{index:03d}_NC_007199.1",
                "scaffold": "NC_007199.1",
                "consensus_class": "NRPS",
                "consensus_tier": "Low",
                "max_start": 9700 + index,
                "max_end": 109000,
                "mobilome": mobilome,
                "tool_predictions": [
                    {"tool_name": "antiSMASH_8", "original_id": "region001", "raw_class": "NRPS", "start": 9700, "end": 109000}
                ],
            }

        old = {
            "sample_id": "old",
            "created_at": "2026-09-29T00:00:00+00:00",
            "bgcs": [
                old_bgc(1, {**RETIRED_MOBILOME_KEYS, "nearest_captain": captain}),
                old_bgc(2, dict(RETIRED_MOBILOME_KEYS)),
            ],
            "starfish_captains": [],
        }
        report = ConsolidatedSampleReport.model_validate_json(json.dumps(old))
        assert report == ConsolidatedSampleReport.model_validate(old)
        near, none = (bgc.mobilome.nearest_captain for bgc in report.bgcs)
        assert (near.gene_id, near.captain_family, near.distance_bp, near.bgc_side) == ("AFUA_6G09800", "tardis", 0, "overlaps")
        assert none is None
        assert set(MobilomeContext.model_fields) == {"nearest_captain", "captains"}
        # T632: a report written before it records no per-captain list: "not recorded", never inferred
        assert [bgc.mobilome.captains for bgc in report.bgcs] == [None, None]

        written = report.model_dump_json()
        assert not [name for name in RETIRED_MOBILOME_KEYS if name in written]
        assert [set(b["mobilome"]) for b in json.loads(written)["bgcs"]] == [{"nearest_captain", "captains"}] * 2
        assert ConsolidatedSampleReport.model_validate_json(written) == report

        engine = ConsolidationEngine()
        engine._export_tsv(report, tmp_path / "old.tsv")
        engine._export_gff3(report, tmp_path / "old.gff3")
        for exported in (tmp_path / "old.tsv", tmp_path / "old.gff3"):
            text = exported.read_text(encoding="utf-8")
            assert not names_retired_export_word(text), exported.name

    def test_parser_record_is_the_report_record(self):
        assert issubclass(RawStarfishCaptain, StarfishCaptain)
        assert RawStarfishCaptain.model_fields.keys() == StarfishCaptain.model_fields.keys()
        captain = StarfishParser().parse_candidate_captains(STARFISH_FIXTURES, self.SAMPLE)[0]
        with pytest.raises(ValueError):
            RawStarfishCaptain.model_validate({**captain.model_dump(), "element_id": "ship_1"})
        with pytest.raises(ValueError):
            StarfishCaptain.model_validate({**captain.model_dump(), "boundaries": [1, 2]})


class TestOneLocusOneScaffoldSpelling:
    """Tools that spell one record differently report one locus once (T107).

    FunBGCeX writes the GenBank LOCUS name (``NC_007199``, upstream ``SeqHandling.py`` takes
    ``record.name``) where antiSMASH writes the record id (``NC_007199.1``). The antiSMASH side is
    the real 8.0.4 JSON of ``tests/fixtures/antismash`` (gliotoxin region, ``9538..110042`` of the
    slice) and the captains are the real starfish run of ``tests/fixtures/starfish``; the
    ``allBGCs.csv`` row has the columns upstream's BGCeXtractor writes.
    """

    SAMPLE = "GCF_000002655.1"
    RECORD = "NC_007199.1"
    LOCUS_NAME = "NC_007199"
    #: header of upstream's BGCeXtractor allBGCs.csv (pandas index column first)
    ALLBGCS_HEADER = (
        ",Fungus,BGC no.,Scaffold,Start position,End position,Locus tag start,Locus tag end,"
        "Number of genes,Core enzymes,Duplicated fungal proteins,Duplicated human homologues,"
        "Similar BGC,Similarity score,Metabolite from similar BGC,Pfam domains\n"
    )

    def _assembly(self, tmp_path: Path) -> Path:
        """The assembly's GenBank file: record ``NC_007199.1`` whose LOCUS name is unversioned."""
        gbk = tmp_path / f"{self.RECORD}.gbk"
        SeqIO.write([_ncbi_record(self.LOCUS_NAME, 1, 120_000)], gbk, "genbank")
        return gbk

    def _sample_dir(self, tmp_path: Path, funbgcex_scaffold: str) -> Path:
        sample_dir = tmp_path / "results" / self.SAMPLE
        shutil.copytree(ANTISMASH_FIXTURES, sample_dir / "antismash")
        shutil.copytree(STARFISH_FIXTURES, sample_dir / "starfish", ignore=shutil.ignore_patterns("no_gene_models"))
        fun_dir = sample_dir / "funbgcex"
        fun_dir.mkdir()
        (fun_dir / "funbgcex_manifest.json").write_text('{"version": "1.0.1"}', encoding="utf-8")
        row = (
            f"0,Aspergillus fumigatus Af293,1,{funbgcex_scaffold},9700,109000,AFUA_6G09570,AFUA_6G09930,"
            '20,NRPS,none,none,FBGC00058,80,gliotoxin,"[AFUA_6G09610: Condensation]"\n'
        )
        (fun_dir / "allBGCs.csv").write_text(self.ALLBGCS_HEADER + row, encoding="utf-8")
        return sample_dir

    def test_the_real_index_carries_the_alias_but_the_known_set_does_not(self, tmp_path):
        records, _, _ = genome_io.load_or_synthesize_genome_records(
            genome_io.GenomeSources(sample_name=self.SAMPLE, gbk_path=self._assembly(tmp_path))
        )
        assert set(records) == {self.RECORD, self.LOCUS_NAME}
        assert genome_io.assembly_record_ids(records) == {self.RECORD}

    def test_every_parser_output_names_the_record_by_its_id(self, tmp_path):
        sample_dir = self._sample_dir(tmp_path, funbgcex_scaffold=self.LOCUS_NAME)
        records, _, _ = genome_io.load_or_synthesize_genome_records(
            genome_io.GenomeSources(sample_name=self.SAMPLE, gbk_path=self._assembly(tmp_path))
        )
        known = genome_io.assembly_record_ids(records)

        [fun] = FunBGCeXParser().parse(sample_dir / "funbgcex", self.SAMPLE, known_scaffolds=known)
        assert fun.scaffold == self.RECORD, "FunBGCeX's unversioned name resolves to the record id"
        [anti] = AntiSMASHParser().parse(sample_dir / "antismash", self.SAMPLE, known_scaffolds=known)
        assert anti.scaffold == self.RECORD

        raw_bgcs, captains, tools = ConsolidationEngine().extract_predictions(sample_dir, self.SAMPLE, known)
        assert {b.scaffold for b in raw_bgcs} == {self.RECORD}
        assert {b.tool_name for b in raw_bgcs} == {"antiSMASH_8", "FunBGCeX"}
        assert {"antiSMASH_8", "FunBGCeX", "starfish"} <= set(tools)
        assert self.RECORD in {c.contig for c in captains}, "the fixture's captains on chromosome 6 keep their contig"

    def test_extraction_resolves_whatever_a_parser_wrote(self, tmp_path):
        """The invariant lives in extract_predictions, not only in each parser."""

        class UnawareParser(BaseParser):
            """A parser that ignores ``known_scaffolds`` (as a future one might)."""

            tool_name = "unaware"

            def can_parse(self, tool_dir: Path) -> bool:
                return True

            def parse(self, tool_dir, sample_name, known_scaffolds=None):
                names = ("NC_007199", "NC_007199.1", " NC_007199 ", "ctg_unrelated")
                return [
                    RawBGC(tool_name="unaware", original_id=f"u{i}", scaffold=name, start=10, end=99, raw_class="PKS")
                    for i, name in enumerate(names)
                ]

        sample_dir = tmp_path / "s"
        (sample_dir / "unaware").mkdir(parents=True)
        engine = ConsolidationEngine()
        engine.parsers = [UnawareParser()]
        raw_bgcs, _, _ = engine.extract_predictions(sample_dir, "s", {self.RECORD})
        assert [b.scaffold for b in raw_bgcs] == [self.RECORD, self.RECORD, self.RECORD, "ctg_unrelated"]

    @pytest.mark.parametrize("funbgcex_scaffold", ["NC_007199", "NC_007199.1"])
    def test_one_consolidated_bgc_with_both_tools_and_its_nearest_captain(self, tmp_path, funbgcex_scaffold):
        sample_dir = self._sample_dir(tmp_path, funbgcex_scaffold=funbgcex_scaffold)
        report = consolidate_sample(
            sample_dir=sample_dir,
            assembly_path=self._assembly(tmp_path),
            run_mibig_blast=False,
            run_bigscape=False,
            captain_max_distance_bp=10**9,  # the captains of this fixture lie far from the locus (T192)
        )

        [bgc] = report.bgcs  # one locus, one BGC (two before T107 for the unversioned spelling)
        assert bgc.scaffold == self.RECORD
        assert bgc.consolidated_id == f"BGC_001_{self.RECORD}"
        assert {ev.tool_name for ev in bgc.tool_predictions} == {"antiSMASH_8", "FunBGCeX"}
        assert bgc.consensus_tier == "multi_evidence"  # antiSMASH and FunBGCeX: two detector types
        assert (bgc.max_start, bgc.max_end) == (9538, 110042)
        assert report.total_consolidated_bgcs == 1

        # FunBGCeX's "Similar BGC" is a FunBGCs entry (T134): carried in its own field, never in
        # `mibig_top_hit`, which holds antiSMASH's MIBiG hit (a 100 % hit that a FunBGCs entry at
        # 80 % never competed with).
        assert bgc.mibig_top_hit["accession"] == "BGC0002162.3"
        assert bgc.mibig_top_hit["method"] == "upstream:antiSMASH@8.0.4"
        assert bgc.funbgcs_similar_bgc == FunbgcsSimilarBgc(
            accession="FBGC00058", description="gliotoxin", similarity=80.0, method="upstream:funbgcex@1.0.1"
        )
        fun_evidence = next(ev for ev in bgc.tool_predictions if ev.tool_name == "FunBGCeX")
        assert fun_evidence.metadata["similar_bgc"] == "FBGC00058"  # the raw columns stay in the evidence

        # The T77 lookup only counts captains on the BGC's own contig: it works across spellings.
        on_contig = [c for c in report.starfish_captains if c.contig == self.RECORD]
        assert on_contig, "the real starfish fixture has candidate captains on chromosome 6"
        gaps = {c.gene_id: max(bgc.max_start, c.start) - min(bgc.max_end, c.end) - 1 for c in on_contig}
        nearest = min(on_contig, key=lambda c: (max(gaps[c.gene_id], 0), c.start, c.end, c.gene_id))
        prox = bgc.mobilome.nearest_captain
        assert prox is not None
        assert (prox.gene_id, prox.contig) == (nearest.gene_id, self.RECORD)
        assert prox.distance_bp == max(gaps[nearest.gene_id], 0)

        # written report: only record ids, and it loads back
        raw = json.loads((sample_dir / "consolidated" / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))
        assert {b["scaffold"] for b in raw["bgcs"]} == {self.RECORD}
        assert ConsolidatedSampleReport.model_validate(raw).model_dump(mode="json") == raw

    #: ``fungi_bgc_consolidated.tsv``: the original 17 columns, in their order (T127: it had 20 until then, three
    #: constant element columns stood between ``core_genes`` and ``cassis_refined_bounds``), then the nearest
    #: captain's five (T195), appended so that nobody who reads by position shifts
    TSV_ORIGINAL_COLUMNS = [
        "consolidated_id",
        "organism",
        "strain",
        "scaffold",
        "start",
        "end",
        "length_bp",
        "consensus_class",
        "consensus_tier",
        "gcf_id",
        "tool_count",
        "tools",
        "gene_count",
        "core_genes",
        "cassis_refined_bounds",
        "top_mibig_hit",
        "funbgcs_similar_bgc",
    ]
    TSV_CAPTAIN_COLUMNS = [
        "nearest_captain",
        "captain_distance_bp",
        "captain_side",
        "captain_strand_relation",
        "captain_first_gene",
    ]
    #: the core extent's six (T443 part b), after the captain's five
    TSV_CORE_COLUMNS = [
        "core_status",
        "core_start",
        "core_end",
        "core_gene_count",
        "core_runs",
        "core_rule_version",
    ]
    #: the evidence tier's two (T443 part d), after the core's
    TSV_TIER_COLUMNS = ["tier_types", "tier_rule_version"]
    TSV_COLUMNS = [*TSV_ORIGINAL_COLUMNS, *TSV_CAPTAIN_COLUMNS, *TSV_CORE_COLUMNS, *TSV_TIER_COLUMNS]

    def test_no_export_carries_a_starship_element_field(self, tmp_path):
        """T127: the JSON, TSV, GFF3 and GenBank a run writes name none of the five retired element fields.

        The BGC does have a nearest candidate captain, which since T195 the TSV, GFF3 and GenBank carry as
        a distance, a side and an orientation (``TestCaptainFactsInTheExports``), so the absence is not a
        missing captain.
        """
        sample_dir = self._sample_dir(tmp_path, funbgcex_scaffold=self.RECORD)
        report = consolidate_sample(
            sample_dir=sample_dir,
            assembly_path=self._assembly(tmp_path),
            run_mibig_blast=False,
            run_bigscape=False,
            captain_max_distance_bp=10**9,
        )
        [bgc] = report.bgcs
        assert bgc.mobilome.nearest_captain is not None

        out = sample_dir / "consolidated"
        raw = json.loads((out / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))
        assert set(raw["bgcs"][0]["mobilome"]) == {"nearest_captain", "captains"}
        assert ConsolidatedSampleReport.model_validate(raw).model_dump(mode="json") == raw

        tsv_lines = (out / "fungi_bgc_consolidated.tsv").read_text(encoding="utf-8").splitlines()
        assert tsv_lines[0].split("\t") == self.TSV_COLUMNS
        assert len(tsv_lines) == 2 and len(tsv_lines[1].split("\t")) == len(self.TSV_COLUMNS)
        for name in ("json", "tsv", "gff3", "gbk"):
            text = (out / f"fungi_bgc_consolidated.{name}").read_text(encoding="utf-8")
            assert not names_retired_export_word(text), name
        [exported] = list(SeqIO.parse(str(out / "fungi_bgc_consolidated.gbk"), "genbank"))
        [region] = [f for f in exported.features if f.type == "region"]
        assert not [key for key in region.qualifiers if key.startswith("starship")]
        # what the exports do carry of the captain is the recorded distance, side and orientation (T195)
        prox = bgc.mobilome.nearest_captain
        with open(out / "fungi_bgc_consolidated.tsv", encoding="utf-8", newline="") as fh:
            [row] = list(csv.DictReader(fh, delimiter="\t"))
        assert (row["nearest_captain"], row["captain_distance_bp"], row["captain_side"]) == (
            prox.gene_id,
            str(prox.distance_bp),
            prox.bgc_side,
        )
        # the fixture's sample has no gene records, so the first gene is unknown and the orientation says so
        assert (row["captain_strand_relation"], row["captain_first_gene"]) == ("undetermined", "")
        assert region.qualifiers["nearest_captain"] == [prox.gene_id]
        assert region.qualifiers["captain_distance_bp"] == [str(prox.distance_bp)]
        assert "captain_first_gene" not in region.qualifiers

    def test_a_funbgcex_only_locus_has_no_mibig_hit_and_keeps_its_funbgcs_entry(self, tmp_path):
        """T134: without antiSMASH nothing sets a MIBiG hit, and FunBGCeX's entry is not one."""
        sample_dir = self._sample_dir(tmp_path, funbgcex_scaffold=self.RECORD)
        shutil.rmtree(sample_dir / "antismash")
        report = consolidate_sample(
            sample_dir=sample_dir,
            assembly_path=self._assembly(tmp_path),
            run_mibig_blast=False,
            run_bigscape=False,
        )
        [bgc] = report.bgcs
        assert bgc.mibig_top_hit is None
        assert bgc.funbgcs_similar_bgc.accession == "FBGC00058"

        out = sample_dir / "consolidated"
        with open(out / "fungi_bgc_consolidated.tsv", encoding="utf-8", newline="") as fh:
            [row] = list(csv.DictReader(fh, delimiter="\t"))
        assert row["top_mibig_hit"] == "None"
        assert row["funbgcs_similar_bgc"] == "FBGC00058: gliotoxin"
        gff3 = (out / "fungi_bgc_consolidated.gff3").read_text(encoding="utf-8")
        assert "funbgcs_similar_bgc=FBGC00058" in gff3 and "mibig_hit=" not in gff3
        [exported] = list(SeqIO.parse(str(out / "fungi_bgc_consolidated.gbk"), "genbank"))
        [region] = [f for f in exported.features if f.type == "region"]
        assert region.qualifiers["funbgcs_similar_bgc"] == ["FBGC00058: gliotoxin"]
        assert "mibig_hit" not in region.qualifiers
        raw = json.loads((out / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))
        assert raw["bgcs"][0]["mibig_top_hit"] is None
        assert raw["bgcs"][0]["funbgcs_similar_bgc"] == {
            "accession": "FBGC00058",
            "description": "gliotoxin",
            "similarity": 80.0,
            "method": "upstream:funbgcex@1.0.1",
        }

    def test_a_report_written_before_t134_loads_with_its_funbgcs_entry_where_it_was_stored(self, tmp_path):
        """Old reports hold FunBGCeX's `FBGC#####` in `mibig_top_hit`. It is read as written (no
        silent move to the new field) and `is_funbgcs_accession` is how a consumer recognises it."""
        old = {
            "sample_id": self.SAMPLE,
            "created_at": "2026-09-01T00:00:00+00:00",
            "bgcs": [
                {
                    "consolidated_id": f"BGC_001_{self.RECORD}",
                    "scaffold": self.RECORD,
                    "consensus_class": "NRPS",
                    "consensus_tier": "Low",
                    "max_start": 9700,
                    "max_end": 109000,
                    "mobilome": {},
                    "mibig_top_hit": {
                        "accession": "FBGC00058",
                        "description": "gliotoxin",
                        "similarity": 80.0,
                        "method": "upstream:funbgcex@1.0.1",
                    },
                    "tool_predictions": [
                        {"tool_name": "FunBGCeX", "original_id": "1", "raw_class": "NRPS", "start": 9700, "end": 109000}
                    ],
                }
            ],
        }
        report = ConsolidatedSampleReport.model_validate(old)
        [bgc] = report.bgcs
        assert bgc.funbgcs_similar_bgc is None
        assert bgc.mibig_top_hit["accession"] == "FBGC00058"
        assert is_funbgcs_accession(bgc.mibig_top_hit["accession"])
        assert json.loads(report.model_dump_json())["bgcs"][0]["mibig_top_hit"]["accession"] == "FBGC00058"

    @pytest.mark.parametrize(
        ("accession", "expected"),
        [
            ("FBGC00058", True),
            ("FPROT00001", True),
            ("BGC0002162.3", False),  # a MIBiG accession
            ("FBGC", False),
            ("fbgc00058", False),
            ("XFBGC00058", False),
            ("FBGC00058.1", False),
            (None, False),
            (58, False),
        ],
    )
    def test_funbgcs_accessions_are_told_apart_from_mibig_ones(self, accession, expected):
        assert is_funbgcs_accession(accession) is expected

    def test_reports_written_before_the_fix_still_load_and_export(self, tmp_path):
        """Old reports hold both spellings; the scaffold is a free string and the alias still finds the record."""
        old = {
            "sample_id": self.SAMPLE,
            "created_at": "2026-09-01T00:00:00+00:00",
            "bgcs": [
                {
                    "consolidated_id": f"BGC_001_{self.LOCUS_NAME}",
                    "scaffold": self.LOCUS_NAME,
                    "consensus_class": "NRPS",
                    "consensus_tier": "Low",
                    "max_start": 9700,
                    "max_end": 109000,
                    "mobilome": {},
                    "tool_predictions": [
                        {"tool_name": "FunBGCeX", "original_id": "1", "raw_class": "NRPS", "start": 9700, "end": 109000}
                    ],
                },
                {
                    "consolidated_id": f"BGC_002_{self.RECORD}",
                    "scaffold": self.RECORD,
                    "consensus_class": "NRPS",
                    "consensus_tier": "Low",
                    "max_start": 9538,
                    "max_end": 110042,
                    "mobilome": {},
                    "tool_predictions": [
                        {"tool_name": "antiSMASH_8", "original_id": "region001", "raw_class": "NRPS", "start": 9538, "end": 110042}
                    ],
                },
            ],
        }
        report = ConsolidatedSampleReport.model_validate(old)
        assert [b.scaffold for b in report.bgcs] == [self.LOCUS_NAME, self.RECORD]
        assert json.loads(report.model_dump_json())["bgcs"][0]["scaffold"] == self.LOCUS_NAME

        records, _, _ = genome_io.load_or_synthesize_genome_records(
            genome_io.GenomeSources(sample_name=self.SAMPLE, gbk_path=self._assembly(tmp_path))
        )
        out = export_consolidated_genbank(records, report, tmp_path / "old.gbk")
        [exported] = list(SeqIO.parse(str(out), "genbank"))
        regions = [f.qualifiers["region_id"][0] for f in exported.features if f.type == "region"]
        assert sorted(regions) == [f"BGC_001_{self.LOCUS_NAME}", f"BGC_002_{self.RECORD}"]

    def test_ambiguous_unversioned_name_is_not_guessed_anywhere(self, tmp_path):
        """Two versions of one record: the bare name resolves to neither, in extraction or in lookups."""
        gbk = tmp_path / "two_versions.gbk"
        SeqIO.write([_ncbi_record("NC_AMBIG02", 1, 2000), _ncbi_record("NC_AMBIG02", 2, 2000)], gbk, "genbank")
        records, _, _ = genome_io.load_or_synthesize_genome_records(
            genome_io.GenomeSources(sample_name="amb", gbk_path=gbk)
        )
        assert set(records) == {"NC_AMBIG02.1", "NC_AMBIG02.2"}, "no alias for an ambiguous name"
        known = genome_io.assembly_record_ids(records)

        sample_dir = tmp_path / "amb"
        (sample_dir / "funbgcex").mkdir(parents=True)
        (sample_dir / "funbgcex" / "allBGCs.csv").write_text(
            self.ALLBGCS_HEADER
            + '0,Fungus,1,NC_AMBIG02,100,900,G1,G2,3,PKS,none,none,-,-,-,"[G1: KAsynt]"\n'
            + '1,Fungus,2,NC_AMBIG02.2,1000,1900,G3,G4,3,PKS,none,none,-,-,-,"[G3: KAsynt]"\n',
            encoding="utf-8",
        )
        raw_bgcs, _, _ = ConsolidationEngine().extract_predictions(sample_dir, "amb", known)
        assert [b.scaffold for b in raw_bgcs] == ["NC_AMBIG02", "NC_AMBIG02.2"]

        # genes are not taken from an arbitrary version of the record either
        genes = ConsensusMerger()._consolidate_genes("NC_AMBIG02", 100, 900, raw_bgcs[:1], records, [])
        assert genes == []
        assert ConsensusMerger._unique_alias_record("NC_AMBIG02", records.values()) is None
        assert ConsensusMerger._unique_alias_record("NC_AMBIG02.1", records.values()) is None  # not an alias
        assert ConsensusMerger._unique_alias_record("NC_AMBIG02.9", records.values()) is None


@pytest.mark.integration
class TestIntegrationRealData:
    """Integration test against real multi-tool results from NC_007194.1."""

    def test_consolidate_sample_real_dataset(self, tmp_path):
        sample_dir = Path("results/NC_007194.1")
        if not sample_dir.is_dir() or not any(f.is_file() for f in sample_dir.glob("**/*")):
            pytest.skip("results/NC_007194.1 does not contain tool outputs in test environment")

        out_dir = tmp_path / "consolidated"
        report = consolidate_sample(
            sample_dir=sample_dir,
            output_dir=out_dir,
            assembly_path="data/genomes/NC_007194.1/NC_007194.1_sequence.gbk",
            skip_bigscape=True,
            skip_corefinder=True,
            skip_mibig_blast=True,
        )

        assert report.sample_id == "NC_007194.1"
        assert report.total_consolidated_bgcs > 0
        assert len(report.tools_detected) >= 4

        # Check serialized files
        json_file = out_dir / "fungi_bgc_consolidated.json"
        tsv_file = out_dir / "fungi_bgc_consolidated.tsv"
        gff_file = out_dir / "fungi_bgc_consolidated.gff3"

        assert json_file.is_file()
        assert tsv_file.is_file()
        assert gff_file.is_file()

        # Validate JSON content against Pydantic
        with open(json_file, encoding="utf-8") as fh:
            raw_data = json.load(fh)
        validated = ConsolidatedSampleReport.model_validate(raw_data)
        assert validated.sample_id == report.sample_id
        assert len(validated.bgcs) == len(report.bgcs)

        # Check tier distribution
        assert "High" in validated.tier_summary
        assert "Medium" in validated.tier_summary
        assert "Low" in validated.tier_summary

        # Check TSV content
        tsv_lines = tsv_file.read_text(encoding="utf-8").strip().splitlines()
        assert len(tsv_lines) == len(validated.bgcs) + 1  # header + rows

        # Check GFF3 content
        gff_lines = gff_file.read_text(encoding="utf-8").strip().splitlines()
        assert gff_lines[0] == "##gff-version 3"
        assert any("biosynthetic_gene_cluster" in line for line in gff_lines)


class TestCliIntegration:
    """Test CLI parsing for consolidate subcommands and flags."""

    def test_cli_mine_consolidate_args(self):
        parser = build_parser()
        args = parser.parse_args(["mine-consolidate", "results/NC_007194.1", "--output-dir", "custom/out"])
        assert args.command == "mine-consolidate"
        assert args.sample_dir == "results/NC_007194.1"
        assert args.output_dir == "custom/out"
        assert args.min_overlap_bp == 1

    def test_cli_consolidate_alias(self):
        parser = build_parser()
        args = parser.parse_args(["consolidate", "results/NC_007194.1"])
        assert args.command == "consolidate"
        assert args.sample_dir == "results/NC_007194.1"

    def test_cli_mine_no_consolidate_flag(self):
        parser = build_parser()
        args = parser.parse_args(["bgc-mining", "data/genomes/NC_007194.1", "--no-consolidate"])
        assert args.command == "bgc-mining"
        assert args.no_consolidate is True

    @pytest.mark.parametrize("command", [["consolidate", "results/S1"], ["bgc-mining", "data/genomes/S1"]])
    def test_the_captain_distance_threshold_defaults_to_the_table_and_refuses_what_is_not_whole_bp(
        self, command, capsys
    ):
        """T192: `--captain-max-distance-bp BP` on `consolidate` and `bgc-mining`; 1000 unless given."""
        parser = build_parser()
        default = TOOL_DEFAULTS["consolidation"]["captain_max_distance_bp"]
        assert default == 1000
        assert parser.parse_args(command).captain_max_distance_bp == default
        assert parser.parse_args([*command, "--captain-max-distance-bp", "0"]).captain_max_distance_bp == 0
        assert parser.parse_args([*command, "--captain-max-distance-bp", "250000"]).captain_max_distance_bp == 250000
        for bad in ("-1", "1.5", "1e3", "abc", ""):
            with pytest.raises(SystemExit):
                parser.parse_args([*command, "--captain-max-distance-bp", bad])
        assert "must be a whole number of bp, 0 or more" in capsys.readouterr().err

    def test_consolidate_passes_the_captain_distance_threshold_to_the_consolidation(self, tmp_path):
        from types import SimpleNamespace
        from unittest.mock import patch

        from funsuite_bgc_np import cli

        seen = {}

        def fake_consolidate(**kwargs):
            seen.update(kwargs)
            return SimpleNamespace(bgcs=[], tools_detected=[])

        sample = tmp_path / "S1"
        (sample / "antismash").mkdir(parents=True)
        base = ["consolidate", str(sample), "--skip-bigscape", "--skip-mibig-blast"]
        with patch.object(cli, "consolidate_sample", side_effect=fake_consolidate), patch.object(cli, "ensure_tool_ready"):
            assert cli.main([*base, "--log-dir", str(tmp_path / "l1")]) == 0
            assert seen["captain_max_distance_bp"] == 1000
            assert cli.main([*base, "--captain-max-distance-bp", "60000", "--log-dir", str(tmp_path / "l2")]) == 0
            assert seen["captain_max_distance_bp"] == 60000

    def test_mine_passes_the_captain_distance_threshold_to_discover_bgcs(self, tmp_path, monkeypatch):
        from unittest.mock import patch

        from funsuite_bgc_np import cli

        monkeypatch.chdir(tmp_path)  # the run logs go to ./logs
        seen = {}
        genome = tmp_path / "genome"
        genome.mkdir()
        with (
            patch.object(cli, "discover_bgcs", side_effect=lambda *a, **k: seen.update(k)),
            patch.object(cli, "ensure_tool_ready"),
            patch.object(cli, "prepare_antismash"),
        ):
            assert cli.main(["bgc-mining", str(genome), "--captain-max-distance-bp", "5000", "--log-dir", "l1"]) == 0
            assert seen["captain_max_distance_bp"] == 5000
            assert cli.main(["bgc-mining", str(genome), "--log-dir", "l2"]) == 0
            assert seen["captain_max_distance_bp"] == 1000

    def test_the_option_reaches_consolidate_sample_through_discover_bgcs(self):
        """`discover_bgcs` forwards the consolidation's own options, so the threshold is one of them."""
        from funsuite_bgc_np.consolidation.etl import CONSOLIDATE_SAMPLE_OPTIONS
        from funsuite_bgc_np.mining import bgc_mining_option_names

        assert "captain_max_distance_bp" in CONSOLIDATE_SAMPLE_OPTIONS
        assert "captain_max_distance_bp" in bgc_mining_option_names()

    def test_cli_view_args(self):
        parser = build_parser()
        args = parser.parse_args(["view", "results/Palbidus_MPD161", "--port", "9090", "--no-browser"])
        assert args.command == "view"
        assert args.results_path == "results/Palbidus_MPD161"
        assert args.port == 9090
        assert args.no_browser is True


class TestInputFilesGiveIdentityOnly:
    """Decision 34 (T261): an input annotation file gives identifiers, coordinates, strand, gene models, translations
    and the ``gene`` / ``product`` labels only. Its functional notes (InterPro, Pfam, KEGG, eggNOG, COG, GO, EC,
    BUSCO, secreted, membrane, MEROPS, CAZy, ``db_xref``) reach no gene, report or export."""

    #: The ``GeneFeature`` fields the consolidation filled from the input's notes until T261.
    REMOVED = (
        "ec_numbers", "busco", "pfam", "interpro", "kegg", "eggnog", "cog", "go_terms",
        "secreted", "membrane", "protease", "cazyme", "db_xrefs",
    )
    #: A funannotate-style CDS: every kind of note the removed extractor read, plus the identity.
    NOTES = (
        "BUSCO:EOG092R0510; CAZy:GT22; COG:S; EggNog:S8B5R0; KEGG:K06963; "
        "GO_component: GO:0016586 (nucleus); GO_function: GO:0003682 (chromatin binding); "
        "MEROPS:MER0045095; SECRETED:SignalP(1-21); TransMembrane:1 (i12-30o); custom_tag:special"
    )

    @classmethod
    def _annotated_cds(cls, start: int = 100, end: int = 2000, strand: int = 1) -> SeqFeature:
        return SeqFeature(
            FeatureLocation(start, end, strand=strand),
            type="CDS",
            qualifiers={
                "locus_tag": ["PKS_1"],
                "gene": ["pksA"],
                "product": ["polyketide synthase"],
                "protein_id": ["XP_000001.1"],
                "codon_start": ["1"],
                "EC_number": ["2.3.1.225"],
                "db_xref": ["PFAM:PF00109", "InterPro:IPR001234", "GeneID:42"],
                "Ontology_term": ["GO:0008150"],
                "inference": ["protein motif:PFAM:PF00109"],
                "function": ["polyketide biosynthesis"],
                "KEGG": ["K06963"],
                "note": [cls.NOTES],
            },
        )

    def test_the_gene_feature_has_no_field_for_an_input_annotation(self):
        assert not set(self.REMOVED) & set(GeneFeature.model_fields)
        gene = GeneFeature(locus_tag="G", start=1, end=30, strand=1, **{field: ["x"] for field in self.REMOVED})
        dumped = gene.model_dump()
        assert not set(self.REMOVED) & set(dumped)
        assert dumped["annotations"] == {}

    def test_identity_is_the_locus_tag_the_labels_the_coordinates_and_the_strand(self):
        assert extract_gene_identity(self._annotated_cds()) == {
            "locus_tag": "PKS_1",
            "gene_name": "pksA",
            "product": "polyketide synthase",
            "start": 101,
            "end": 2000,
            "strand": 1,
        }
        cds = self._annotated_cds()
        cds.location = CompoundLocation([FeatureLocation(10, 30, strand=-1), FeatureLocation(50, 90, strand=1)])
        assert extract_gene_identity(cds)["strand"] == 0  # no single strand: not recorded, never forward (T176)

    def test_the_labels_come_from_the_gene_feature_when_the_cds_has_none(self):
        gene_feat = SeqFeature(
            FeatureLocation(100, 2000, strand=1), type="gene",
            qualifiers={"locus_tag": ["NRPS_1"], "gene": ["nrps1"], "note": ["COG:Q"], "db_xref": ["InterPro:IPR000873"]},
        )
        cds_feat = SeqFeature(
            FeatureLocation(100, 2000, strand=1), type="CDS",
            qualifiers={"locus_tag": ["NRPS_1"], "product": ["nonribosomal peptide synthetase"]},
        )
        identity = extract_gene_identity(cds_feat, related_gene_feat=gene_feat)
        assert (identity["gene_name"], identity["product"]) == ("nrps1", "nonribosomal peptide synthetase")

    def test_a_function_or_a_note_is_never_a_label(self):
        """``/function`` is INSDC's functional annotation, not the product label: a CDS with no ``/product`` has none."""
        cds = SeqFeature(
            FeatureLocation(0, 300, strand=1), type="CDS",
            qualifiers={"locus_tag": ["X"], "function": ["oxidoreductase"], "note": ["EggNog:ENOG1"]},
        )
        identity = extract_gene_identity(cds)
        assert (identity["gene_name"], identity["product"]) == (None, None)
        gff_cds = SeqFeature(
            FeatureLocation(0, 300, strand=1), type="CDS",
            qualifiers={"locus_tag": ["Y"], "Name": ["XP_000001.1"], "description": ["ABC transporter"]},
        )
        # a GFF3 description is the product label; the Name of a CDS is its protein accession, never a gene label (T402)
        assert extract_gene_identity(gff_cds)["gene_name"] is None
        assert extract_gene_identity(gff_cds)["product"] == "ABC transporter"

    def test_a_name_is_a_gene_label_only_on_the_gene_feature(self):
        """Decision 47 (T402 part 3): the `Name` of a gene feature is a label, the `Name` of a CDS never is."""

        def identity(cds_quals, gene_quals=None):
            cds = SeqFeature(FeatureLocation(0, 300, strand=1), type="CDS", qualifiers={"locus_tag": ["L1"], **cds_quals})
            gene = SeqFeature(FeatureLocation(0, 300, strand=1), type="gene", qualifiers=gene_quals) if gene_quals else None
            return extract_gene_identity(cds, related_gene_feat=gene)["gene_name"]

        assert identity({"Name": ["XP_000001.1"]}, {"locus_tag": ["L1"], "Name": ["pksA"]}) == "pksA"
        assert identity({"Name": ["XP_000001.1"]}) is None
        assert identity({"Name": ["XP_000001.1"]}, {"locus_tag": ["L1"]}) is None
        # `gene` still comes first, on the CDS or on the gene feature; a CDS Name does not hide a later label
        assert identity({"Name": ["XP_000001.1"], "gene": ["xanB"]}, {"Name": ["pksA"]}) == "xanB"
        assert identity({"Name": ["XP_000001.1"], "gene_synonym": ["syn1"]}) == "syn1"
        # a gene Name that only repeats the locus tag or the gene's own ID is the identifier again, not a label
        assert identity({}, {"locus_tag": ["L1"], "Name": ["L1"]}) is None
        assert identity({}, {"locus_tag": ["G1"], "ID": ["gene-L1"], "Name": ["gene-L1"]}) is None
        assert identity({}, {"locus_tag": ["G1"], "Name": ["G1"]}) is None
        assert identity({}, {"locus_tag": ["G1"], "Name": ["G1"], "gene_synonym": ["syn1"]}) == "syn1"

    def test_the_consolidated_gene_carries_its_identity_and_no_input_note(self):
        rec = SeqRecord(Seq("ATG" + "GCC" * 700 + "TAA"), id="scaf")
        rec.features.append(self._annotated_cds(0, 2106))
        raw = RawBGC(tool_name="antiSMASH", original_id="r1", scaffold="scaf", start=1, end=2106, raw_class="T1PKS",
                     core_genes=["PKS_1"], all_genes=["PKS_1"])
        (gene,) = ConsensusMerger()._consolidate_genes("scaf", 1, 2106, [raw], {"scaf": rec}, [])
        dumped = gene.model_dump()
        assert (gene.locus_tag, gene.gene_name, gene.product) == ("PKS_1", "pksA", "polyketide synthase")
        assert (gene.start, gene.end, gene.strand, gene.is_core) == (1, 2106, 1, True)
        assert not set(self.REMOVED) & set(dumped)
        assert dumped["annotations"] == {}  # the input's qualifiers are not copied
        text = json.dumps(dumped)
        for token in ("PF00109", "IPR001234", "GeneID", "2.3.1.225", "EOG092R0510", "GT22", "K06963", "GO:", "MER0045"):
            assert token not in text, token

    def test_a_gene_model_keeps_its_identity_and_the_notes_this_module_wrote(self):
        cds = self._annotated_cds()
        cds.qualifiers["translation"] = ["MAAA"]
        mark_translation_unavailable(cds, "internal stop codon")  # FunSuite's own note and /pseudo
        keep_identity_qualifiers(cds)
        assert set(cds.qualifiers) == {"locus_tag", "gene", "product", "protein_id", "codon_start", "pseudo", "note"}
        assert cds.qualifiers["note"] == [f"{TRANSLATION_UNAVAILABLE_NOTE}: internal stop codon"]
        assert set(cds.qualifiers) <= genome_io.IDENTITY_QUALIFIERS | {"note"}
        for kind in ("source", "tRNA", "assembly_gap"):  # not a gene model: copied as the input wrote it
            other = SeqFeature(FeatureLocation(0, 10, strand=1), type=kind, qualifiers={"db_xref": ["taxon:1"], "note": ["x"]})
            keep_identity_qualifiers(other)
            assert other.qualifiers == {"db_xref": ["taxon:1"], "note": ["x"]}

    def _record_and_report(self) -> tuple[dict[str, SeqRecord], ConsolidatedSampleReport]:
        rec = SeqRecord(Seq("ATG" + "GCC" * 700 + "TAA" + "A" * 300), id="scaf", name="scaf")
        rec.annotations["molecule_type"] = "DNA"
        source = SeqFeature(FeatureLocation(0, len(rec.seq), strand=1), type="source",
                            qualifiers={"organism": ["Fungus sp."], "db_xref": ["taxon:5052"]})
        gene = SeqFeature(FeatureLocation(0, 2106, strand=1), type="gene",
                          qualifiers={"locus_tag": ["PKS_1"], "gene": ["pksA"], "db_xref": ["GeneID:42"]})
        mrna = SeqFeature(FeatureLocation(0, 2106, strand=1), type="mRNA",
                          qualifiers={"locus_tag": ["PKS_1"], "product": ["polyketide synthase"], "note": ["EggNog:S8B5R0"]})
        cds = self._annotated_cds(0, 2106)
        cds.qualifiers["translation"] = [str(Seq("ATG" + "GCC" * 700).translate())]
        rec.features = [source, gene, mrna, cds]
        raw = RawBGC(tool_name="antiSMASH", original_id="r1", scaffold="scaf", start=1, end=2106, raw_class="T1PKS",
                     core_genes=["PKS_1"], all_genes=["PKS_1"])
        # the gene as the consolidation makes it from this record, as a run writes it to every export
        genes = ConsensusMerger()._consolidate_genes("scaf", 1, 2106, [raw], {"scaf": rec}, [])
        bgc = ConsolidatedBGC(
            consolidated_id="BGC_001", scaffold="scaf", consensus_class="PKS", consensus_tier="High",
            max_start=1, max_end=2106,
            genes=genes,
            tool_predictions=[ToolEvidence(tool_name="antiSMASH", original_id="r1", raw_class="T1PKS", start=1, end=2106)],
            mobilome=MobilomeContext(),
        )
        report = ConsolidatedSampleReport(
            sample_id="S", assembly_id="scaf", created_at="2026-10-20T00:00:00Z", tools_detected=["antiSMASH"],
            total_consolidated_bgcs=1, tier_summary={"High": 1}, class_summary={"PKS": 1}, bgcs=[bgc],
        )
        return {"scaf": rec}, report

    def _assert_identity_only(self, record: SeqRecord, added: set[str], whole_record: bool = True) -> None:
        models = [f for f in record.features if f.type in genome_io.GENE_MODEL_FEATURE_TYPES]
        assert {f.type for f in models} == {"gene", "mRNA", "CDS"}
        for feat in models:
            assert set(feat.qualifiers) <= genome_io.IDENTITY_QUALIFIERS | added, (feat.type, set(feat.qualifiers))
        text = "\n".join(str(v) for f in models for vals in f.qualifiers.values() for v in vals)
        for token in ("PF00109", "IPR001234", "GeneID", "2.3.1.225", "EOG092R0510", "S8B5R0", "K06963", "GO:", "MER0045"):
            assert token not in text, token
        (cds,) = [f for f in models if f.type == "CDS"]
        assert cds.qualifiers["translation"][0].startswith("MAAA")  # the protein BGC Annotate reads is kept
        assert (cds.qualifiers["gene"], cds.qualifiers["product"], cds.qualifiers["protein_id"]) == (
            ["pksA"], ["polyketide synthase"], ["XP_000001.1"]
        )
        if whole_record:  # a slice holds only the features lying wholly inside it: not the record's source
            (source,) = [f for f in record.features if f.type == "source"]
            assert source.qualifiers["db_xref"] == ["taxon:5052"]  # the organism's identity, not a gene annotation

    def test_the_consolidated_genbank_exports_the_gene_models_with_their_identity_only(self, tmp_path):
        records, report = self._record_and_report()
        out = export_consolidated_genbank(records, report, tmp_path / "fungi_bgc_consolidated.gbk")
        (exported,) = SeqIO.parse(str(out), "genbank")
        self._assert_identity_only(exported, {"cluster", "core_gene", "gene_kind", "tool_evidence"})
        assert "db_xref" in records["scaf"].features[3].qualifiers  # the loaded record itself is left as it was

    def test_the_cluster_genbank_carries_the_gene_models_with_their_identity_only(self, tmp_path):
        records, report = self._record_and_report()
        result = export_cluster_genbanks(records, report.bgcs, tmp_path)
        (path,) = result.usable
        (sliced,) = SeqIO.parse(str(path), "genbank")
        self._assert_identity_only(sliced, set(), whole_record=False)

    def test_the_gff3_export_writes_no_input_annotation(self, tmp_path):
        records, report = self._record_and_report()
        ConsolidationEngine()._export_gff3(report, tmp_path / "x.gff3", genome_io.gene_models_from_records(records.values()))
        lines = (tmp_path / "x.gff3").read_text().splitlines()
        (gene_line,) = [line for line in lines if "\tgene\t" in line]
        (cds_line,) = [line for line in lines if "\tCDS\t" in line]
        attributes = dict(item.split("=", 1) for item in gene_line.split("\t")[8].split(";"))
        assert set(attributes) == {"ID", "Parent", "locus_tag", "function", "is_core"}
        assert set(dict(item.split("=", 1) for item in cds_line.split("\t")[8].split(";"))) == {"ID", "Parent"}  # T627: a phased CDS, no annotation
        assert cds_line.split("\t")[7] == "0"


class TestTaxonomicMetadata:
    """Organism, lineage, strain and taxon id of a sample."""

    def test_extract_taxonomic_metadata(self):
        rec = SeqRecord(
            Seq("ATGCATGC"),
            id="scaffold_1",
            annotations={
                "organism": "Penicillium ucsense",
                "taxonomy": ["Eukaryota", "Fungi", "Ascomycota", "Eurotiomycetes", "Penicillium"],
            },
        )
        source_feat = SeqFeature(
            FeatureLocation(0, 8),
            type="source",
            qualifiers={
                "organism": ["Penicillium ucsense"],
                "strain": ["S1M29"],
                "db_xref": ["taxon:2839758"],
            },
        )
        rec.features.append(source_feat)

        meta = extract_taxonomic_metadata({"scaffold_1": rec})
        assert meta["organism"] == "Penicillium ucsense"
        assert meta["strain"] == "S1M29"
        assert meta["tax_id"] == "taxon:2839758"
        assert "Penicillium" in meta["taxonomy"]

    def test_sample_metadata_overrides_genbank_fields_and_is_normalised(self):
        rec = SeqRecord(Seq("ATGCATGC"), id="s1", annotations={"organism": "Penicillium ucsense"})
        rec.features.append(
            SeqFeature(FeatureLocation(0, 8), type="source", qualifiers={"strain": ["S1M29"]})
        )
        meta = extract_taxonomic_metadata(
            {"s1": rec},
            sample_metadata={
                "organism": " Aspergillus fumigatus ",
                "taxonomy": "Eukaryota; Fungi;Dikarya",
                "tax_id": 746128,
                "strain": float("nan"),  # blank sample-sheet cell (pandas NaN)
            },
        )
        assert meta["organism"] == "Aspergillus fumigatus"
        assert meta["taxonomy"] == ["Eukaryota", "Fungi", "Dikarya"]
        assert meta["tax_id"] == "taxon:746128"
        # blank explicit cell falls back to the GenBank source feature
        assert meta["strain"] == "S1M29"

    def test_taxonomy_is_never_scraped_from_free_text(self, tmp_path):
        rec = SeqRecord(
            Seq("ATGCATGC"),
            id="s1",
            description="s1 [organism=Penicillium ucsense] [strain=S1M29] taxon:2839758",
        )
        meta = extract_taxonomic_metadata({"s1": rec})
        assert meta == {"organism": None, "taxonomy": [], "strain": None, "tax_id": None}
        # the old GFF-pragma / assembly-report scraping entry points are gone
        assert "gff_path" not in inspect.signature(extract_taxonomic_metadata).parameters


class TestGff3Values:
    """The GFF3 reader the FASTA + GFF3 synthesis and `funsuite icsbgc` share (T402): percent-decoding, grouping."""

    @pytest.mark.parametrize(
        ("written", "text"),
        [
            ("Pfs%2C NACHT", "Pfs, NACHT"),
            ("a%3Bb%3Dc%26d", "a;b=c&d"),
            ("100%25", "100%"),
            ("n%C3%A9", "n\u00e9"),  # the UTF-8 bytes of one character
            ("tab%09new%0Aline%0D", "tab\tnew\nline\r"),
            ("50% pure", "50% pure"),  # a % that starts no escape
            ("%2", "%2"),
            ("bad%FF", "bad%FF"),  # not UTF-8: left as the file wrote it
            ("%41%FF", "%41%FF"),  # a run is decoded whole or not at all
            ("%2c", ","),  # hexadecimal digits of either case
            ("plain", "plain"),
            ("", ""),
        ],
    )
    def test_decode(self, written, text):
        assert genome_io.gff3_decode_value(written) == text

    @pytest.mark.parametrize(
        "text",
        ["Pfs, NACHT; a=b & c", "100%", "%41 is not an A", "n\u00e9", "tab\there\nnewline", "\x01\x7f", ""],
    )
    def test_the_writer_and_the_reader_are_inverse(self, text):
        assert genome_io.gff3_decode_value(gff3_attribute_value(text)) == text

    def test_values_are_split_before_they_are_decoded(self):
        attrs = genome_io.parse_gff3_attributes(
            "ID=cds1;Parent=a%2Cb, c;start_range=.,216;product=Pfs%2C NACHT;empty=;noequals;=novalue;flag"
        )
        assert attrs["ID"] == ["cds1"]
        assert attrs["Parent"] == ["a,b", "c"]  # an escaped comma is text, an unescaped one separates
        assert attrs["start_range"] == [".", "216"]  # NCBI's two-value attribute, as the synthesis always read it
        assert attrs["product"] == ["Pfs, NACHT"]
        assert attrs["empty"] == [""] and "noequals" not in attrs and "flag" not in attrs

    def test_a_label_is_read_whole_even_when_its_comma_is_not_escaped(self):
        texts = genome_io.parse_gff3_attribute_texts("product=Pfs, NACHT and Ankyrin;gene=g%3Bx;Parent=a,b;ID=cds1")
        assert texts == {"product": "Pfs, NACHT and Ankyrin", "gene": "g;x", "Parent": "a,b", "ID": "cds1"}

    @staticmethod
    def _groups(tmp_path, body: str) -> tuple[genome_io.Gff3GeneModels, dict[str, list[tuple[int, int]]]]:
        gff = tmp_path / "g.gff3"
        gff.write_text("##gff-version 3\n" + body, encoding="utf-8")
        models = genome_io.read_gff3_gene_models(gff)
        return models, {key: [(p.start, p.end) for p in parts] for key, parts in models.cds_groups.items()}

    def test_the_cds_lines_are_grouped_by_id_then_parent_then_coordinates(self, tmp_path):
        """T409, decision 48: the key is the line's ID (GFF3 v1.26 and seqret: "All lines that share an ID must
        collectively represent a single feature"), else its Parent transcript, else its coordinates."""
        models, groups = self._groups(
            tmp_path,
            "s\tt\tgene\t1\t90\t.\t+\t.\tID=g1\n"
            "s\tt\tmRNA\t1\t90\t.\t+\t.\tID=t1;Parent=g1\n"
            "s\tt\tCDS\t1\t30\t.\t+\t0\tID=c1;Parent=t1\n"
            "s\tt\tCDS\t61\t90\t.\t+\t0\tID=c1;Parent=t1\n"  # the same ID: one CDS
            "s\tt\tCDS\t100\t120\t.\t+\t0\tID=same;locus_tag=a\n"  # an ID and no Parent
            "s\tt\tCDS\t130\t150\t.\t+\t0\tID=same;locus_tag=a\n"
            "s\tt\tCDS\t160\t170\t.\t+\t0\tParent=t2\n"  # no ID: the Parent transcript
            "s\tt\tCDS\t180\t190\t.\t+\t0\tParent=t2\n"
            "s\tt\tCDS\t200\t220\t.\t-\t0\tlocus_tag=alone\n"  # neither: the coordinates
            "too\tfew\tcolumns\n"
            "s\tt\tCDS\tx\t5\t.\t+\t0\tID=bad\n",
        )
        assert groups == {
            "c1": [(1, 30), (61, 90)],
            "same": [(100, 120), (130, 150)],
            "t2": [(160, 170), (180, 190)],
            "s_200_220": [(200, 220)],
        }
        assert sorted(models.parents) == ["g1", "t1"]

    def test_a_transcript_with_an_id_per_exon_has_one_cds_per_exon(self, tmp_path):
        """The Phytozome layout (`ID=T.CDS.1`, `ID=T.CDS.2` under one Parent) is two CDS since T409; by the old key
        (Parent first) it was one. A FunSuite user sees two fragments, each translated alone, which is why
        `transcripts_with_several_cds` exists: `funsuite icsbgc` counts those transcripts in its notes."""
        models, groups = self._groups(
            tmp_path,
            "s\tt\tmRNA\t1\t90\t.\t+\t.\tID=t1;Parent=g1\n"
            "s\tt\tCDS\t1\t30\t.\t+\t0\tID=t1.CDS.1;Parent=t1\n"
            "s\tt\tCDS\t61\t90\t.\t+\t0\tID=t1.CDS.2;Parent=t1\n"
            "s\tt\tCDS\t200\t220\t.\t+\t0\tID=u1.CDS.1;Parent=u1\n",
        )
        assert groups == {"t1.CDS.1": [(1, 30)], "t1.CDS.2": [(61, 90)], "u1.CDS.1": [(200, 220)]}
        assert models.transcripts_with_several_cds() == ["t1"]

    def test_the_lines_of_one_id_are_one_cds_whatever_their_parent(self, tmp_path):
        """One ID on two Parents (a CDS shared by two transcripts, a writer that repeats an ID): one CDS, labelled by its
        first line (seqret takes the first line as the feature and hangs it under that line's Parent). By the old key it was
        two CDS, one per Parent."""
        models, groups = self._groups(
            tmp_path,
            "s\tt\tCDS\t1\t30\t.\t+\t0\tID=c1;Parent=t1;product=first\n"
            "s\tt\tCDS\t61\t90\t.\t+\t0\tID=c1;Parent=t2;product=second\n"
            "s\tt\tCDS\t121\t150\t.\t+\t0\tID=c2;Parent=t1,t2\n",
        )
        assert groups == {"c1": [(1, 30), (61, 90)], "c2": [(121, 150)]}
        assert models.cds_groups["c1"][0].texts["product"] == "first"
        assert models.transcripts_with_several_cds() == ["t1"]  # t1 has c1 and c2

    def test_a_cds_with_an_id_and_one_without_under_one_transcript_are_two_cds(self, tmp_path):
        models, groups = self._groups(
            tmp_path,
            "s\tt\tCDS\t1\t30\t.\t+\t0\tID=c1;Parent=t1\n"
            "s\tt\tCDS\t61\t90\t.\t+\t0\tParent=t1\n"
            "s\tt\tCDS\t121\t150\t.\t+\t0\tParent=t1\n",
        )
        assert groups == {"c1": [(1, 30)], "t1": [(61, 90), (121, 150)]}
        assert models.transcripts_with_several_cds() == ["t1"]

    #: Figure 1 of the GFF3 specification (v1.26, "The Canonical Gene"): the gene EDEN with three transcripts, five exons
    #: shared between them and four CDS, `cds00003` and `cds00004` being two translation starts of the one mRNA00003.
    SPEC_CANONICAL_GENE = (
        "ctg123\t.\tgene\t1000\t9000\t.\t+\t.\tID=gene00001;Name=EDEN\n"
        "ctg123\t.\tTF_binding_site\t1000\t1012\t.\t+\t.\tID=tfbs00001;Parent=gene00001\n"
        "ctg123\t.\tmRNA\t1050\t9000\t.\t+\t.\tID=mRNA00001;Parent=gene00001;Name=EDEN.1\n"
        "ctg123\t.\tmRNA\t1050\t9000\t.\t+\t.\tID=mRNA00002;Parent=gene00001;Name=EDEN.2\n"
        "ctg123\t.\tmRNA\t1300\t9000\t.\t+\t.\tID=mRNA00003;Parent=gene00001;Name=EDEN.3\n"
        "ctg123\t.\texon\t1300\t1500\t.\t+\t.\tID=exon00001;Parent=mRNA00003\n"
        "ctg123\t.\texon\t1050\t1500\t.\t+\t.\tID=exon00002;Parent=mRNA00001,mRNA00002\n"
        "ctg123\t.\texon\t3000\t3902\t.\t+\t.\tID=exon00003;Parent=mRNA00001,mRNA00003\n"
        "ctg123\t.\texon\t5000\t5500\t.\t+\t.\tID=exon00004;Parent=mRNA00001,mRNA00002,mRNA00003\n"
        "ctg123\t.\texon\t7000\t9000\t.\t+\t.\tID=exon00005;Parent=mRNA00001,mRNA00002,mRNA00003\n"
        "ctg123\t.\tCDS\t1201\t1500\t.\t+\t0\tID=cds00001;Parent=mRNA00001;Name=edenprotein.1\n"
        "ctg123\t.\tCDS\t3000\t3902\t.\t+\t0\tID=cds00001;Parent=mRNA00001;Name=edenprotein.1\n"
        "ctg123\t.\tCDS\t5000\t5500\t.\t+\t0\tID=cds00001;Parent=mRNA00001;Name=edenprotein.1\n"
        "ctg123\t.\tCDS\t7000\t7600\t.\t+\t0\tID=cds00001;Parent=mRNA00001;Name=edenprotein.1\n"
        "ctg123\t.\tCDS\t1201\t1500\t.\t+\t0\tID=cds00002;Parent=mRNA00002;Name=edenprotein.2\n"
        "ctg123\t.\tCDS\t5000\t5500\t.\t+\t0\tID=cds00002;Parent=mRNA00002;Name=edenprotein.2\n"
        "ctg123\t.\tCDS\t7000\t7600\t.\t+\t0\tID=cds00002;Parent=mRNA00002;Name=edenprotein.2\n"
        "ctg123\t.\tCDS\t3301\t3902\t.\t+\t0\tID=cds00003;Parent=mRNA00003;Name=edenprotein.3\n"
        "ctg123\t.\tCDS\t5000\t5500\t.\t+\t1\tID=cds00003;Parent=mRNA00003;Name=edenprotein.3\n"
        "ctg123\t.\tCDS\t7000\t7600\t.\t+\t1\tID=cds00003;Parent=mRNA00003;Name=edenprotein.3\n"
        "ctg123\t.\tCDS\t3391\t3902\t.\t+\t0\tID=cds00004;Parent=mRNA00003;Name=edenprotein.4\n"
        "ctg123\t.\tCDS\t5000\t5500\t.\t+\t1\tID=cds00004;Parent=mRNA00003;Name=edenprotein.4\n"
        "ctg123\t.\tCDS\t7000\t7600\t.\t+\t1\tID=cds00004;Parent=mRNA00003;Name=edenprotein.4\n"
    )

    def test_the_canonical_gene_of_the_specification_has_four_cds(self, tmp_path):
        """GFF3 v1.26 Figure 1 / lines 12-24: "four CDSs ... cds00003 and cds00004, which correspond to alternative start
        codons, belong to the same mRNA". By the old key (Parent first) the six lines of mRNA00003 were ONE CDS, a chimera
        of two overlapping reading frames (3 CDS for this gene); by the ID there are the four of the figure. A FunSuite
        user sees two proteins for mRNA00003, the long one and the one that starts 30 codons later."""
        models, groups = self._groups(tmp_path, self.SPEC_CANONICAL_GENE)
        assert groups == {
            "cds00001": [(1201, 1500), (3000, 3902), (5000, 5500), (7000, 7600)],
            "cds00002": [(1201, 1500), (5000, 5500), (7000, 7600)],
            "cds00003": [(3301, 3902), (5000, 5500), (7000, 7600)],
            "cds00004": [(3391, 3902), (5000, 5500), (7000, 7600)],
        }
        assert sorted(models.parents) == ["gene00001", "mRNA00001", "mRNA00002", "mRNA00003"]  # the TF site is no parent
        assert models.transcripts_with_several_cds() == ["mRNA00003"]
        # the lines of one ID are the parts of one location, in transcript order
        location, phase = genome_io.gff3_cds_location(models.cds_groups["cds00003"])
        assert [(int(p.start) + 1, int(p.end)) for p in location.parts] == groups["cds00003"] and phase == 0

    def test_the_synthesis_makes_the_two_proteins_of_the_canonical_gene_apart(self, tmp_path):
        genome = list(_random_dna(9100, seed=11))
        # mRNA00003's longer reading frame: M then alanines over the 1,704 nt of cds00003 (3301..3902, 5000..5500, 7000..7600)
        coding = "ATG" + "GCC" * 566 + "TAA"
        assert len(coding) == 602 + 501 + 601
        for (start, end), piece in zip(
            [(3301, 3902), (5000, 5500), (7000, 7600)], [coding[:602], coding[602:1103], coding[1103:]], strict=True
        ):
            genome[start - 1 : end] = list(piece)
        (tmp_path / "g.fasta").write_text(">ctg123\n" + "".join(genome) + "\n", encoding="utf-8")
        (tmp_path / "g.gff3").write_text("##gff-version 3\n" + self.SPEC_CANONICAL_GENE, encoding="utf-8")
        record = create_records_from_fasta_gff(tmp_path / "g.fasta", tmp_path / "g.gff3")["ctg123"]
        cds = [f for f in record.features if f.type == "CDS"]
        assert len(cds) == 4
        by_parts = {tuple((int(p.start) + 1, int(p.end)) for p in f.location.parts): f for f in cds}
        assert sorted(by_parts) == [
            ((1201, 1500), (3000, 3902), (5000, 5500), (7000, 7600)),
            ((1201, 1500), (5000, 5500), (7000, 7600)),
            ((3301, 3902), (5000, 5500), (7000, 7600)),
            ((3391, 3902), (5000, 5500), (7000, 7600)),
        ]
        long_frame = by_parts[((3301, 3902), (5000, 5500), (7000, 7600))]
        short_frame = by_parts[((3391, 3902), (5000, 5500), (7000, 7600))]
        assert long_frame.qualifiers["translation"] == ["M" + "A" * 566]
        assert short_frame.qualifiers["translation"] == ["A" * 537]  # the same frame, 30 codons later
        # The proteins of one gene share its locus tag, and those of one mRNA its ID too: the synthesis merges the
        # mRNA's attributes over the CDS line's and takes the locus tag from the mRNA's Parent, as it always did for the
        # isoforms of a gene. The two are told apart by their location and protein.
        assert {f.qualifiers["locus_tag"][0] for f in cds} == {"gene00001"}
        assert long_frame.qualifiers["ID"] == short_frame.qualifiers["ID"] == ["mRNA00003"]

    def test_the_synthesis_decodes_the_values_it_copies(self, tmp_path):
        (tmp_path / "g.fasta").write_text(">s\n" + "ATG" + "GCC" * 20 + "TAA\n", encoding="utf-8")
        (tmp_path / "g.gff3").write_text(
            "##gff-version 3\n"
            "s\tt\tgene\t1\t66\t.\t+\t.\tID=g1;Name=pks%3BA\n"
            "s\tt\tmRNA\t1\t66\t.\t+\t.\tID=t1;Parent=g1;product=Pfs%2C NACHT and Ankyrin domain protein\n"
            "s\tt\tCDS\t1\t66\t.\t+\t0\tID=c1;Parent=t1;start_range=.,216\n",
            encoding="utf-8",
        )
        record = create_records_from_fasta_gff(tmp_path / "g.fasta", tmp_path / "g.gff3")["s"]
        cds = next(f for f in record.features if f.type == "CDS")
        assert cds.qualifiers["product"] == ["Pfs, NACHT and Ankyrin domain protein"]
        assert cds.qualifiers["gene"] == ["pks;A"]
        assert cds.qualifiers["start_range"] == [".", "216"]


class TestGff3GeneLabel:
    """T402 part 3, decision 47: a GFF3 `Name` is a gene label only on a `gene` line, never a CDS's or an mRNA's."""

    @staticmethod
    def _label(tmp_path, lines: list[str], locus_tag: str | None = None):
        gff = tmp_path / "g.gff3"
        gff.write_text("##gff-version 3\n" + "".join(f"s\tt\t{line}\n" for line in lines), encoding="utf-8")
        models = genome_io.read_gff3_gene_models(gff)
        (parts,) = models.cds_groups.values()
        return genome_io.gff3_gene_label(models, parts, locus_tag)

    NCBI_CDS = "CDS\t1\t60\t.\t+\t0\tID=cds-XP_1.1;Parent=rna-XM_1.1;Name=XP_1.1;locus_tag=L1;protein_id=XP_1.1"
    NCBI_MRNA = "mRNA\t1\t60\t.\t+\t.\tID=rna-XM_1.1;Parent=gene-L1;Name=XM_1.1;locus_tag=L1"

    def test_the_name_of_a_cds_or_an_mrna_is_an_accession_not_a_label(self, tmp_path):
        assert self._label(tmp_path, [self.NCBI_CDS]) is None
        assert self._label(tmp_path, [self.NCBI_MRNA, self.NCBI_CDS]) is None
        # ... even when the gene line is there but has no Name of its own
        gene_without_name = "gene\t1\t60\t.\t+\t.\tID=gene-L1;locus_tag=L1"
        assert self._label(tmp_path, [gene_without_name, self.NCBI_MRNA, self.NCBI_CDS]) is None

    def test_the_name_of_the_gene_line_is_the_label(self, tmp_path):
        gene = "gene\t1\t60\t.\t+\t.\tID=gene-L1;Name=pksA;locus_tag=L1"
        assert self._label(tmp_path, [gene, self.NCBI_MRNA, self.NCBI_CDS]) == "pksA"
        # a CDS whose Parent is the gene itself (no mRNA line) belongs to the gene as well
        direct = "CDS\t1\t60\t.\t+\t0\tID=c1;Parent=gene-L1;Name=XP_1.1"
        assert self._label(tmp_path, [gene, direct]) == "pksA"
        assert self._label(tmp_path, [gene.replace("Name=pksA", "Name=pks%3BA"), self.NCBI_MRNA, self.NCBI_CDS]) == "pks;A"

    @pytest.mark.parametrize(
        "gene_line",
        [
            "gene\t1\t60\t.\t+\t.\tID=gene-L1;Name=L1;locus_tag=L1",  # NCBI: the locus tag is the Name of a gene with no symbol
            "gene\t1\t60\t.\t+\t.\tID=g1;Name=g1",  # the gene's own ID
            "gene\t1\t60\t.\t+\t.\tID=gene-L1;Name=L1",  # the CDS's locus tag
        ],
    )
    def test_a_name_that_only_repeats_an_identifier_is_no_label(self, tmp_path, gene_line):
        assert self._label(tmp_path, [gene_line, self.NCBI_MRNA, self.NCBI_CDS], locus_tag="L1") is None

    def test_the_gene_attribute_comes_first_and_from_the_nearest_line(self, tmp_path):
        gene = "gene\t1\t60\t.\t+\t.\tID=gene-L1;Name=other;gene=geneAttr;locus_tag=L1"
        mrna = "mRNA\t1\t60\t.\t+\t.\tID=rna-XM_1.1;Parent=gene-L1;gene=mrnaAttr;Name=XM_1.1"
        cds = "CDS\t1\t60\t.\t+\t0\tID=cds-XP_1.1;Parent=rna-XM_1.1;gene=cdsAttr;Name=XP_1.1"
        assert self._label(tmp_path, [gene, mrna, cds]) == "cdsAttr"
        assert self._label(tmp_path, [gene, mrna, cds.replace("gene=cdsAttr;", "")]) == "mrnaAttr"
        assert self._label(tmp_path, [gene, mrna.replace("gene=mrnaAttr;", ""), cds.replace("gene=cdsAttr;", "")]) == "geneAttr"

    def test_a_broken_parent_chain_ends(self, tmp_path):
        loop = "mRNA\t1\t60\t.\t+\t.\tID=rna-XM_1.1;Parent=rna-XM_1.1;Name=XM_1.1"
        assert self._label(tmp_path, [loop, self.NCBI_CDS]) is None
        assert self._label(tmp_path, [self.NCBI_CDS.replace("Parent=rna-XM_1.1", "Parent=absent")]) is None

    def test_the_synthesis_gives_the_cds_and_its_gene_the_gene_label_and_no_accession(self, tmp_path):
        """An NCBI-shaped GFF3: the CDS gets no /gene from its own Name, nor from the mRNA's (it did, XM_ then XP_)."""
        (tmp_path / "g.fasta").write_text(">s\n" + ("ATG" + "GCC" * 18 + "TAA") * 4 + "\n", encoding="utf-8")
        lines = ["##gff-version 3\n"]
        for index, gene_attrs in enumerate(["Name=L1;locus_tag=L1", "Name=pksA;gene=pksA;locus_tag=L2", "Name=symB;locus_tag=L3", ""]):
            tag, start = f"L{index + 1}", index * 60 + 1
            if gene_attrs:
                lines.append(f"s\tRefSeq\tgene\t{start}\t{start + 59}\t.\t+\t.\tID=gene-{tag};{gene_attrs}\n")
            lines.append(f"s\tRefSeq\tmRNA\t{start}\t{start + 59}\t.\t+\t.\tID=rna-{tag};Parent=gene-{tag};Name=XM_{tag};locus_tag={tag}\n")
            gene_attr = ";gene=pksA" if tag == "L2" else ""
            lines.append(
                f"s\tRefSeq\tCDS\t{start}\t{start + 59}\t.\t+\t0\t"
                f"ID=cds-{tag};Parent=rna-{tag};Name=XP_{tag};locus_tag={tag};protein_id=XP_{tag}{gene_attr}\n"
            )
        (tmp_path / "g.gff3").write_text("".join(lines), encoding="utf-8")
        record = create_records_from_fasta_gff(tmp_path / "g.fasta", tmp_path / "g.gff3")["s"]
        cds = {f.qualifiers["locus_tag"][0]: f for f in record.features if f.type == "CDS"}
        genes = {f.qualifiers["locus_tag"][0]: f for f in record.features if f.type == "gene"}
        expected = {"L1": None, "L2": ["pksA"], "L3": ["symB"], "L4": None}
        assert {tag: f.qualifiers.get("gene") for tag, f in cds.items()} == expected
        assert {tag: f.qualifiers.get("gene") for tag, f in genes.items()} == expected
        assert all("Name" not in f.qualifiers for f in cds.values())  # an accession is nobody's label
        # and the consolidation reads the same labels back from those records
        assert {tag: extract_gene_identity(f, related_gene_feat=genes[tag])["gene_name"] for tag, f in cds.items()} == {
            "L1": None, "L2": "pksA", "L3": "symB", "L4": None
        }


class TestFastaGffSynthesis:
    """Test GenBank record synthesis from FASTA + GFF3 files."""

    def test_create_records_from_fasta_gff_basic(self, tmp_path):
        fasta_file = tmp_path / "genome.fasta"
        # 60 bp coding sequence: ATGGCA...TAA -> Met Ala ... Stop
        seq = "ATGGCCGCTGCAGCCGCCGCTGCAGCCGCCGCTGCAGCCGCCGCTGCAGCCGCCGCTTAA"
        fasta_file.write_text(f">scaffold_01\n{seq}\n", encoding="utf-8")

        gff_file = tmp_path / "genome.gff3"
        gff_content = (
            "##gff-version 3\n"
            "scaffold_01\ttest\tgene\t1\t60\t.\t+\t.\tID=gene01;Name=synthA\n"
            "scaffold_01\ttest\tmRNA\t1\t60\t.\t+\t.\tID=rna01;Parent=gene01;product=test enzyme;EC_number=1.2.3.4;Dbxref=InterPro:IPR00001,PFAM:PF00001;Ontology_term=GO:0008150;note=BUSCO:EOG092R0001;KEGG=K06963;EggNog=S8B5R0;gene_kind=biosynthetic;protein_id=prot01\n"
            "scaffold_01\ttest\tCDS\t1\t60\t.\t+\t0\tID=cds01;Parent=rna01\n"
        )
        gff_file.write_text(gff_content, encoding="utf-8")

        records = create_records_from_fasta_gff(fasta_file, gff_file, sample_name="test_sample")
        assert "scaffold_01" in records
        rec = records["scaffold_01"]
        assert rec.annotations.get("molecule_type") == "DNA"

        cds_feats = [f for f in rec.features if f.type == "CDS"]
        assert len(cds_feats) == 1
        cds = cds_feats[0]
        assert "translation" in cds.qualifiers
        assert cds.qualifiers["product"] == ["test enzyme"]
        assert cds.qualifiers["gene"] == ["synthA"]
        assert cds.qualifiers["protein_id"] == ["prot01"]
        assert cds.qualifiers["codon_start"] == ["1"]
        assert cds.qualifiers["translation"] == [str(Seq(seq).translate()).rstrip("*")]
        # Identity only (decision 34, T309): the GFF3's functional attributes reach no tool through the synthesis.
        # (no `Name`: it is the gene line's label, written as `gene`, and never a qualifier of the CDS: T402 part 3)
        assert sorted(cds.qualifiers) == [
            "ID", "Parent", "codon_start", "gene", "locus_tag", "product", "protein_id", "translation"
        ]

    @staticmethod
    def _synthesize(tmp_path, seq: str, gff_body: str):
        (tmp_path / "g.fasta").write_text(f">scaf\n{seq}\n", encoding="utf-8")
        (tmp_path / "g.gff3").write_text("##gff-version 3\n" + gff_body, encoding="utf-8")
        records = create_records_from_fasta_gff(tmp_path / "g.fasta", tmp_path / "g.gff3")
        return records["scaf"]

    @staticmethod
    def _minus_strand_two_exon_genome() -> tuple[str, str]:
        """``(genome, coding sequence)`` of a minus-strand gene of two exons, genomic 401..460 then 101..190."""
        genome = list(_random_dna(600, seed=7))
        # Transcript: exon 2 (genomic 401..460) is read first, then exon 1 (genomic 101..190).
        coding = "ATG" + "AAA" * 19 + "TGG" * 27 + "GGT" * 3 + "TAA"  # 153 nt, 50 codons + stop (the exons hold 150 nt)
        # Place the blocks so that reverse-complementing the genomic strand yields `coding`:
        # genomic 401..460 holds rc(coding[0:60]) and genomic 101..190 holds rc(coding[60:150]).
        genome[400:460] = list(str(Seq(coding[0:60]).reverse_complement()))
        genome[100:190] = list(str(Seq(coding[60:150]).reverse_complement()))
        return "".join(genome), coding

    def test_minus_strand_two_exon_cds_matches_biopython(self, tmp_path):
        """Exon order on the minus strand: descending parts, identical to a parsed complement(join())."""
        seq, coding = self._minus_strand_two_exon_genome()
        gff = (
            "scaf\ttest\tgene\t101\t460\t.\t-\t.\tID=g1;Name=minusA\n"
            "scaf\ttest\tmRNA\t101\t460\t.\t-\t.\tID=t1;Parent=g1;product=two-exon enzyme\n"
            "scaf\ttest\tCDS\t101\t190\t.\t-\t0\tID=c1;Parent=t1\n"
            "scaf\ttest\tCDS\t401\t460\t.\t-\t0\tID=c1;Parent=t1\n"  # one ID: the exons of one CDS (T409)
        )
        rec = self._synthesize(tmp_path, seq, gff)
        cds_feat = next(f for f in rec.features if f.type == "CDS")
        expected = str(Seq(coding).translate()).rstrip("*")
        assert cds_feat.qualifiers["translation"] == [expected]
        assert "pseudo" not in cds_feat.qualifiers
        # parts stored in transcript order (descending coordinates on the minus strand)
        assert [(int(p.start), int(p.end)) for p in cds_feat.location.parts] == [(400, 460), (100, 190)]
        # Biopython's own reference: parse the INSDC notation and translate the feature
        ref_text = _genbank_text(
            "scaf", seq, "     CDS             complement(join(101..190,401..460))\n                     /codon_start=1"
        )
        ref_rec = SeqIO.read(StringIO(ref_text), "genbank")
        ref_feat = ref_rec.features[0]
        assert str(ref_feat.translate(ref_rec.seq, cds=False)).rstrip("*") == expected
        assert ref_feat.location == cds_feat.location
        # written GenBank uses the standard complement(join(low..high,low..high)) form
        out = StringIO()
        SeqIO.write([rec], out, "genbank")
        assert "complement(join(101..190,401..460))" in out.getvalue()

    def test_minus_strand_exons_with_an_id_each_are_two_cds_fragments(self, tmp_path):
        """T409, decision 48: the two exon lines carry a different ID (`c1`, `c2`) under one Parent, which the old key
        (Parent first) read as one gene and the ID key (GFF3 v1.26, seqret) reads as two CDS. A FunSuite user sees two
        proteins, each exon translated alone: the first 20 residues and the last 30 of what is one 50-residue protein."""
        seq, coding = self._minus_strand_two_exon_genome()
        gff = (
            "scaf\ttest\tgene\t101\t460\t.\t-\t.\tID=g1\n"
            "scaf\ttest\tmRNA\t101\t460\t.\t-\t.\tID=t1;Parent=g1\n"
            "scaf\ttest\tCDS\t101\t190\t.\t-\t0\tID=c1;Parent=t1\n"
            "scaf\ttest\tCDS\t401\t460\t.\t-\t0\tID=c2;Parent=t1\n"
        )
        rec = self._synthesize(tmp_path, seq, gff)
        cds = sorted((f for f in rec.features if f.type == "CDS"), key=lambda f: int(f.location.start))
        assert [(int(f.location.start) + 1, int(f.location.end)) for f in cds] == [(101, 190), (401, 460)]
        assert [f.qualifiers["translation"][0] for f in cds] == ["W" * 27 + "G" * 3, "M" + "K" * 19]
        assert "".join(f.qualifiers["translation"][0] for f in reversed(cds)) == str(Seq(coding).translate()).rstrip("*")

    def test_phase_one_cds_applies_codon_start(self, tmp_path):
        coding = "ATG" + "GCC" * 10 + "TAA"
        seq = "GG" + coding + _random_dna(40, seed=3)  # two leading bases: GFF3 phase 2
        gff = f"scaf\ttest\tCDS\t1\t{2 + len(coding)}\t.\t+\t2\tID=c1\n"
        rec = self._synthesize(tmp_path, seq, gff)
        cds_feat = next(f for f in rec.features if f.type == "CDS")
        assert cds_feat.qualifiers["codon_start"] == ["3"]
        expected = str(Seq(coding).translate()).rstrip("*")
        assert cds_feat.qualifiers["translation"] == [expected]
        assert str(cds_feat.translate(rec.seq, cds=False)).rstrip("*") == expected

    def test_untranslatable_cds_is_flagged_pseudo_not_fabricated(self, tmp_path):
        internal_stop = "ATG" + "GCC" * 5 + "TAA" + "GCC" * 5 + "TAA"
        seq = internal_stop + "N" * 60
        gff = (
            f"scaf\ttest\tCDS\t1\t{len(internal_stop)}\t.\t+\t0\tID=stop;Name=stopA\n"
            f"scaf\ttest\tCDS\t{len(internal_stop) + 1}\t{len(seq)}\t.\t+\t0\tID=nnn;Name=ambiguousA\n"
        )
        rec = self._synthesize(tmp_path, seq, gff)
        by_tag = {f.qualifiers["locus_tag"][0]: f for f in rec.features if f.type == "CDS"}
        for tag, reason in (("stop", "internal stop codon"), ("nnn", "entirely ambiguous")):
            feat = by_tag[tag]
            assert "translation" not in feat.qualifiers
            assert feat.qualifiers["pseudo"] == [None]
            assert any(n.startswith(TRANSLATION_UNAVAILABLE_NOTE) and reason in n for n in feat.qualifiers["note"])
        # the flag survives a GenBank round trip as a bare /pseudo qualifier
        out = StringIO()
        SeqIO.write([rec], out, "genbank")
        assert "/pseudo\n" in out.getvalue()

    def test_derive_cds_translation_undefined_sequence(self):
        feat = SeqFeature(FeatureLocation(0, 9, strand=1), type="CDS")
        protein, reason = derive_cds_translation(feat, Seq(None, length=9))
        assert protein is None and "no nucleotide sequence" in reason
        protein, reason = derive_cds_translation(feat, Seq("ATGAAATAA"))
        assert (protein, reason) == ("MK", None)

    def test_module_never_fabricates_poly_alanine(self):
        source = inspect.getsource(genome_io)
        assert '"M" + "A"' not in source
        assert '"A" *' not in source


class TestUnknownGeneStrand:
    """T176: a strand the source does not give is ``0`` in the report and ``.`` in the GFF3, never forward."""

    CODING = "ATG" + "GCC" * 10 + "TAA"
    PROTEIN = str(Seq(CODING).translate()).rstrip("*")

    @staticmethod
    def _mixed_strand_record() -> SeqRecord:
        """One CDS per case of the card: two on both strands (Biopython gives them no strand), three plain."""
        features = (
            "     source          1..1000\n"
            "     CDS             join(complement(10..30),50..90)\n"
            '                     /locus_tag="MIXED_JOIN"\n'
            "     CDS             order(100..130,complement(150..190))\n"
            '                     /locus_tag="MIXED_ORDER"\n'
            "     CDS             200..290\n"
            '                     /locus_tag="PLUS"\n'
            "     CDS             complement(300..390)\n"
            '                     /locus_tag="MINUS"\n'
            "     CDS             complement(join(400..420,440..470))\n"
            '                     /locus_tag="MINUS_JOIN"\n'
        )
        return SeqIO.read(StringIO(_genbank_text("scaf", "a" * 1000, features)), "genbank")

    @staticmethod
    def _raw(end: int) -> RawBGC:
        return RawBGC(tool_name="antismash", original_id="r1", scaffold="scaf", start=1, end=end, raw_class="NRPS")

    def test_a_cds_with_no_single_strand_is_written_unknown_not_forward(self):
        rec = self._mixed_strand_record()
        rec.features.append(  # a location Biopython itself calls "not stranded"
            SeqFeature(FeatureLocation(600, 690, strand=0), type="CDS", qualifiers={"locus_tag": ["ZERO"]})
        )
        by_tag = {f.qualifiers["locus_tag"][0]: f for f in rec.features if f.type == "CDS"}
        assert by_tag["MIXED_JOIN"].location.strand is None and by_tag["MIXED_ORDER"].location.strand is None

        genes = ConsensusMerger()._consolidate_genes("scaf", 1, 1000, [self._raw(1000)], {"scaf": rec}, [])

        assert {g.locus_tag: g.strand for g in genes} == {
            "MIXED_JOIN": 0,
            "MIXED_ORDER": 0,
            "PLUS": 1,
            "MINUS": -1,
            "MINUS_JOIN": -1,
            "ZERO": 0,
        }
        assert {g.locus_tag: (g.start, g.end) for g in genes}["MIXED_JOIN"] == (10, 90), "the span is kept whole"
        # a report that records 0 is a report like any other: it round-trips and loads
        report = ConsolidatedSampleReport(
            sample_id="s",
            created_at="2026-10-02T00:00:00+00:00",
            bgcs=[
                ConsolidatedBGC(
                    consolidated_id="BGC_001",
                    scaffold="scaf",
                    max_start=1,
                    max_end=1000,
                    consensus_class="NRPS",
                    consensus_tier="High",
                    genes=genes,
                    mobilome=MobilomeContext(),
                )
            ],
        )
        again = ConsolidatedSampleReport.model_validate_json(report.model_dump_json())
        assert [g.strand for g in again.bgcs[0].genes] == [0, 0, 1, -1, -1, 0]

    def test_a_mixed_strand_cds_is_still_translated_part_by_part(self):
        """Not a reason to refuse: each part is read on its own strand, as upstream's feature table says."""
        coding = "ATGAAGGTCCTCGTTCTAGGCTCGGGAGGCATCGGAAGCCGTTGA"  # MKVLVLGSGGIGSR*
        seq = Seq(coding[:21] + "A" * 27 + str(Seq(coding[21:]).reverse_complement()))
        both = CompoundLocation([FeatureLocation(0, 21, strand=1), FeatureLocation(48, 72, strand=-1)])
        assert both.strand is None and derive_cds_translation(SeqFeature(both, type="CDS"), seq) == (
            "MKVLVLGSGGIGSR",
            None,
        )

    @pytest.mark.parametrize(
        "location",
        [
            FeatureLocation(0, 12, strand=0),
            FeatureLocation(0, 12, strand=None),
            CompoundLocation([FeatureLocation(0, 6, strand=0), FeatureLocation(12, 18, strand=0)]),
            CompoundLocation([FeatureLocation(0, 6, strand=1), FeatureLocation(12, 18, strand=None)]),
        ],
        ids=["strand-0", "strand-None", "parts-0", "one-part-None"],
    )
    def test_a_cds_with_a_part_on_neither_strand_has_no_derivable_translation(self, location):
        seq = Seq("ATGGCCAAATAAGGGCCCTTTAAACCCGGG")
        protein, reason = derive_cds_translation(SeqFeature(location, type="CDS"), seq)
        assert protein is None and reason is not None and reason.startswith("strand unknown")
        assert genome_io.location_strand_unknown(location)

    def _gff3_record(self, tmp_path) -> tuple[SeqRecord, int]:
        gap = "GGG" * 5
        minus = str(Seq(self.CODING).reverse_complement())
        seq = self.CODING + gap + self.CODING + gap + self.CODING + gap + minus + gap
        step = len(self.CODING) + len(gap)
        (tmp_path / "g.fasta").write_text(f">scaf\n{seq}\n", encoding="utf-8")
        body = "##gff-version 3\n"
        for n, (name, sign) in enumerate((("DOT", "."), ("QMARK", "?"), ("PLUS", "+"), ("MINUS", "-"))):
            first = 1 + n * step
            body += f"scaf\ttest\tCDS\t{first}\t{first + len(self.CODING) - 1}\t.\t{sign}\t0\tID={name};Name={name}\n"
        (tmp_path / "g.gff3").write_text(body, encoding="utf-8")
        return create_records_from_fasta_gff(tmp_path / "g.fasta", tmp_path / "g.gff3")["scaf"], len(seq)

    def test_a_gff3_strand_that_is_not_plus_or_minus_is_not_recorded_and_not_translated(self, tmp_path):
        rec, length = self._gff3_record(tmp_path)

        by_tag = {f.type + ":" + f.qualifiers["locus_tag"][0]: f for f in rec.features}
        for tag in ("DOT", "QMARK"):
            cds, gene = by_tag[f"CDS:{tag}"], by_tag[f"gene:{tag}"]
            assert (cds.location.strand, gene.location.strand) == (0, 0), tag
            assert "translation" not in cds.qualifiers and cds.qualifiers["pseudo"] == [None], tag
            note = cds.qualifiers["note"][0]
            assert note.startswith(TRANSLATION_UNAVAILABLE_NOTE) and "strand unknown" in note, tag
        for tag, strand in (("PLUS", 1), ("MINUS", -1)):  # a stranded gene reads exactly as before
            assert by_tag[f"CDS:{tag}"].location.strand == strand == by_tag[f"gene:{tag}"].location.strand
            assert by_tag[f"CDS:{tag}"].qualifiers["translation"] == [self.PROTEIN], tag

        genes = ConsensusMerger()._consolidate_genes("scaf", 1, length, [self._raw(length)], {"scaf": rec}, [])
        assert {g.locus_tag: g.strand for g in genes} == {"DOT": 0, "QMARK": 0, "PLUS": 1, "MINUS": -1}

        # the unknown-strand genes are left out of the tools' protein inputs, with the reason, and not read forward
        bgc = ConsolidatedBGC(
            consolidated_id="BGC_001",
            scaffold="scaf",
            max_start=1,
            max_end=length,
            consensus_class="NRPS",
            consensus_tier="High",
            genes=genes,
            mobilome=MobilomeContext(),
        )
        result = export_cluster_genbanks({"scaf": rec}, [bgc], tmp_path / "out")
        assert [d.split(":")[0] for d in result.dropped_cds["BGC_001"]] == ["DOT", "QMARK"]
        assert all("strand unknown" in d for d in result.dropped_cds["BGC_001"])
        written = SeqIO.read(result.usable[0], "genbank")
        assert [f.qualifiers["locus_tag"][0] for f in written.features if f.type == "CDS"] == ["PLUS", "MINUS"]

    def test_the_gff3_export_writes_a_dot_for_a_gene_whose_strand_is_not_recorded(self, tmp_path):
        genes = [
            GeneFeature(locus_tag=tag, start=start, end=start + 80, strand=strand)
            for tag, start, strand in (("PLUS", 1, 1), ("MINUS", 101, -1), ("ZERO", 201, 0), ("TWO", 301, 2), ("M3", 401, -3))
        ]
        report = ConsolidatedSampleReport(
            sample_id="s",
            created_at="2026-10-02T00:00:00+00:00",
            bgcs=[
                ConsolidatedBGC(
                    consolidated_id="BGC_001",
                    scaffold="scaf",
                    max_start=1,
                    max_end=500,
                    consensus_class="NRPS",
                    consensus_tier="High",
                    genes=genes,
                    mobilome=MobilomeContext(),
                )
            ],
        )
        out = tmp_path / "w.gff3"
        ConsolidationEngine()._export_gff3(report, out)
        columns = [line.split("\t") for line in out.read_text(encoding="utf-8").splitlines() if "\tgene\t" in line]
        assert {c[8].split(";")[2].removeprefix("locus_tag="): c[6] for c in columns} == {
            "PLUS": "+",
            "MINUS": "-",
            "ZERO": ".",
            "TWO": ".",
            "M3": ".",
        }


class TestGenbankExport:
    """Test GenBank export with consensus regions, tool predictions, and mobilome context."""

    def test_export_consolidated_genbank(self, tmp_path):
        seq = Seq("ATGGCCGCTGCAGCCGCCGCTGCAGCCGCCGCTGCAGCCGCCGCTGCAGCCGCCGCTTAA" * 50)
        rec = SeqRecord(seq, id="scaffold_01", name="scaffold_01", description="Test Scaffold")
        rec.annotations["molecule_type"] = "DNA"

        # Existing CDS feature
        cds = SeqFeature(
            FeatureLocation(100, 1000, strand=1),
            type="CDS",
            qualifiers={"locus_tag": ["GENE_001"], "product": ["core synthetase"]},
        )
        rec.features.append(cds)
        records_dict = {"scaffold_01": rec}

        # Mock report
        bgc = ConsolidatedBGC(
            consolidated_id="BGC_001_scaffold_01",
            scaffold="scaffold_01",
            consensus_class="PKS",
            consensus_tier="High",
            max_start=50,
            max_end=1500,
            cassis_boundaries=(80, 1200),
            genes=[
                GeneFeature(
                    locus_tag="GENE_001",
                    start=100,
                    end=1000,
                    strand=1,
                    is_core=True,
                )
            ],
            tool_predictions=[
                ToolEvidence(
                    tool_name="antismash",
                    original_id="r1",
                    raw_class="t1pks",
                    start=50,
                    end=1400,
                ),
                ToolEvidence(
                    tool_name="CoreFinder",
                    original_id="cf1",
                    raw_class="PKS",
                    start=100,
                    end=1000,
                ),
            ],
            mobilome=MobilomeContext(
                nearest_captain=CaptainProximity(
                    gene_id="capt_01",
                    contig="scaffold_01",
                    distance_bp=500,
                    bgc_side="3prime",
                    method=CAPTAIN_PROXIMITY_METHOD,
                )
            ),
        )

        report = ConsolidatedSampleReport(
            sample_id="SAMPLE_X",
            assembly_id="scaffold_01",
            created_at="2026-09-11T12:00:00Z",
            tools_detected=["antismash", "CoreFinder"],
            total_consolidated_bgcs=1,
            tier_summary={"High": 1},
            class_summary={"PKS": 1},
            bgcs=[bgc],
        )

        out_gbk = tmp_path / "fungi_bgc_consolidated.gbk"
        exported_path = export_consolidated_genbank(records_dict, report, out_gbk)
        assert exported_path.is_file()

        # Parse back with SeqIO to ensure validity
        loaded_recs = list(SeqIO.parse(str(exported_path), "genbank"))
        assert len(loaded_recs) == 1
        loaded_rec = loaded_recs[0]

        feature_types = [f.type for f in loaded_rec.features]
        assert "region" in feature_types
        assert "cand_cluster" in feature_types
        assert "mobile_element" not in feature_types  # no Starship element records (T90)

        # Check region attributes
        reg = next(f for f in loaded_rec.features if f.type == "region")
        assert reg.qualifiers["product"] == ["PKS"]
        assert reg.qualifiers["consensus_tier"] == ["High"]
        # No Starship qualifier (T127). The captain's recorded facts are qualifiers of the region (T195); this
        # record has none of the T192 strand fields, so the orientation is absent, not "undetermined".
        assert not [key for key in reg.qualifiers if key.startswith("starship")]
        assert {k: v for k, v in reg.qualifiers.items() if k == "nearest_captain" or k.startswith("captain_")} == {
            "nearest_captain": ["capt_01"],
            "captain_distance_bp": ["500"],
            "captain_side": ["3prime"],
        }

        # Check CDS enrichment
        loaded_cds = next(f for f in loaded_rec.features if f.type == "CDS")
        assert loaded_cds.qualifiers.get("core_gene") == ["true"]
        assert loaded_cds.qualifiers.get("gene_kind") == ["biosynthetic"]

    @pytest.mark.filterwarnings("ignore:Annotation .* too long for:Bio.BiopythonWarning")  # a 120-character record id is longer than the ACCESSION and VERSION lines
    @pytest.mark.parametrize("length", [20, 41, 43, 120])
    def test_a_long_consolidated_id_is_read_back_as_it_was_written(self, tmp_path, length):
        """T217 (board decision 84, option A): a SPAdes-style scaffold gives a long ``BGC_<n>_<scaffold>`` ID, and Biopython's writer cut it in the
        middle of the token at column 80 (from 43 characters in ``/standard_name``), so every reader got it back with a blank in it. Every
        qualifier that holds the ID (``/region_id``, ``/standard_name``, the ``cand_cluster``'s ``/parent_cluster``, the CDS's ``/cluster``)
        is read back unchanged at 20, 41, 43 and 120 characters."""
        scaffold = ("NODE_12_length_123456_cov_45.678901" + "_x" * 60)[: length - len("BGC_001_")]
        identifier = f"BGC_001_{scaffold}"
        assert len(identifier) == length
        rec = SeqRecord(Seq("ATGGCCGCTGCAGCCGCCGCTGCAGCCGCCGCTTAA" * 60), id=scaffold, name=scaffold, description="Test Scaffold")
        rec.annotations["molecule_type"] = "DNA"
        rec.features.append(
            SeqFeature(FeatureLocation(100, 1000, strand=1), type="CDS", qualifiers={"locus_tag": ["GENE_001"], "product": ["core synthetase"]})
        )
        bgc = ConsolidatedBGC(
            consolidated_id=identifier,
            scaffold=scaffold,
            consensus_class="PKS",
            consensus_tier="High",
            max_start=50,
            max_end=1500,
            genes=[GeneFeature(locus_tag="GENE_001", start=101, end=1000, strand=1, is_core=True)],
            tool_predictions=[ToolEvidence(tool_name="antismash", original_id="r1", raw_class="t1pks", start=50, end=1400)],
            mobilome=MobilomeContext(),
        )
        report = ConsolidatedSampleReport(
            sample_id="S", assembly_id=scaffold, created_at="2026-11-07T00:00:00Z", tools_detected=["antismash"], total_consolidated_bgcs=1, bgcs=[bgc]
        )
        path = export_consolidated_genbank({scaffold: rec}, report, tmp_path / "x.gbk")
        [loaded] = list(SeqIO.parse(str(path), "genbank"))
        region = next(f for f in loaded.features if f.type == "region")
        candidate = next(f for f in loaded.features if f.type == "cand_cluster")
        cds = next(f for f in loaded.features if f.type == "CDS")
        assert region.qualifiers["region_id"] == [identifier] and region.qualifiers["standard_name"] == [identifier]
        assert candidate.qualifiers["parent_cluster"] == [identifier]
        assert cds.qualifiers["cluster"] == [identifier]
        # a long token is on one line, longer than 80 columns, and no line of the file ends in a cut token: the file holds the ID whole
        text = path.read_text(encoding="utf-8")
        assert f'/standard_name="{identifier}"' in text


class TestCaptainFactsInTheExports:
    """T195: the TSV, the GFF3 and the GenBank carry what ``mobilome.nearest_captain`` records, and nothing else.

    Four BGCs on one scaffold: a captain with its first gene (opposite), an overlapping captain whose BGC has
    no gene record, a captain of a report written before T192 (no strand field), and no captain at all. Each
    export shows exactly the recorded values (a distance of ``0`` is a real overlap) and shows nothing for the
    fourth BGC and for the facts a record does not hold; the original 17 TSV columns keep their order.
    """

    SCAFFOLD = "scaffold_01"

    @staticmethod
    def _captain(**fields) -> CaptainProximity:
        return CaptainProximity.model_validate(
            {"contig": "scaffold_01", "method": CAPTAIN_PROXIMITY_METHOD, "captain_family": "tardis", **fields}
        )

    def _report(self, captains: list[CaptainProximity | None]) -> ConsolidatedSampleReport:
        bgcs = []
        for number, captain in enumerate(captains, 1):
            start = number * 1000 + 101
            bgcs.append(
                ConsolidatedBGC(
                    consolidated_id=f"BGC_{number:03d}_{self.SCAFFOLD}",
                    scaffold=self.SCAFFOLD,
                    consensus_class="PKS",
                    consensus_tier="Low",
                    max_start=start,
                    max_end=start + 799,
                    genes=[GeneFeature(locus_tag=f"G{number}", start=start, end=start + 99, strand=-1)],
                    tool_predictions=[
                        ToolEvidence(
                            tool_name="antismash", original_id=f"r{number}", raw_class="t1pks", start=start, end=start + 799
                        )
                    ],
                    mobilome=MobilomeContext(nearest_captain=captain),
                )
            )
        return ConsolidatedSampleReport(
            sample_id="S", assembly_id=self.SCAFFOLD, created_at="2026-10-07T00:00:00Z", bgcs=bgcs
        )

    def _four(self) -> ConsolidatedSampleReport:
        return self._report(
            [
                self._captain(
                    gene_id="AFUA_6G09300",
                    distance_bp=56506,
                    bgc_side="3prime",
                    captain_strand=1,
                    first_gene_id="AFUA_6G09420",
                    first_gene_strand=-1,
                    strand_relation="opposite",
                ),
                self._captain(gene_id="tyr1", distance_bp=0, bgc_side="overlaps", captain_strand=-1),
                # a record written before T192: no captain_strand, first_gene_id, first_gene_strand, strand_relation
                CaptainProximity.model_validate(
                    {
                        "gene_id": "AFUA_5G15040",
                        "captain_family": None,
                        "contig": self.SCAFFOLD,
                        "distance_bp": 12,
                        "bgc_side": "5prime",
                        "method": CAPTAIN_PROXIMITY_METHOD,
                    }
                ),
                None,
            ]
        )

    @staticmethod
    def _tsv(report: ConsolidatedSampleReport, tmp_path: Path) -> list[list[str]]:
        path = tmp_path / "x.tsv"
        ConsolidationEngine()._export_tsv(report, path)
        with open(path, encoding="utf-8", newline="") as fh:
            return list(csv.reader(fh, delimiter="\t"))

    @staticmethod
    def _gff3_clusters(report: ConsolidatedSampleReport, tmp_path: Path) -> list[list[str]]:
        path = tmp_path / "x.gff3"
        ConsolidationEngine()._export_gff3(report, path)
        lines = path.read_text(encoding="utf-8").splitlines()
        return [line.split("\t") for line in lines if "\tbiosynthetic_gene_cluster\t" in line]

    @staticmethod
    def _attributes(column9: str) -> dict[str, str]:
        """Column 9 read the way the GFF3 specification says: ``key=value`` pairs split on ``;``, values unescaped."""
        out = {}
        for pair in column9.split(";"):
            key, sep, value = pair.partition("=")
            assert sep == "=" and key, f"not a key=value attribute: {pair!r}"
            out[key] = urllib.parse.unquote(value)
        return out

    def _genbank_regions(self, report: ConsolidatedSampleReport, tmp_path: Path) -> list[SeqFeature]:
        rec = SeqRecord(Seq("a" * 6000), id=self.SCAFFOLD, name=self.SCAFFOLD, description=".")
        rec.annotations["molecule_type"] = "DNA"
        path = export_consolidated_genbank({self.SCAFFOLD: rec}, report, tmp_path / "x.gbk")
        [loaded] = list(SeqIO.parse(str(path), "genbank"))  # Biopython's own parser reads what it wrote
        return [f for f in loaded.features if f.type == "region"]

    def test_the_names_and_their_order_are_pinned(self):
        assert CAPTAIN_EXPORT_FIELDS == tuple(TestOneLocusOneScaffoldSpelling.TSV_CAPTAIN_COLUMNS)
        assert CAPTAIN_EXPORT_FIELDS == (
            "nearest_captain",
            "captain_distance_bp",
            "captain_side",
            "captain_strand_relation",
            "captain_first_gene",
        )

    def test_the_facts_are_what_the_record_holds_and_only_that(self):
        full, overlapping, old, none = self._four().bgcs
        assert captain_export_facts(full.mobilome.nearest_captain) == {
            "nearest_captain": "AFUA_6G09300",
            "captain_distance_bp": "56506",
            "captain_side": "3prime",
            "captain_strand_relation": "opposite",
            "captain_first_gene": "AFUA_6G09420",
        }
        # an overlap is a real distance of 0; the captain's BGC has no first gene, but its orientation is recorded
        assert captain_export_facts(overlapping.mobilome.nearest_captain) == {
            "nearest_captain": "tyr1",
            "captain_distance_bp": "0",
            "captain_side": "overlaps",
            "captain_strand_relation": "undetermined",
        }
        # a record written before T192 holds no orientation: its default "undetermined" is not exported
        assert captain_export_facts(old.mobilome.nearest_captain) == {
            "nearest_captain": "AFUA_5G15040",
            "captain_distance_bp": "12",
            "captain_side": "5prime",
        }
        assert captain_export_facts(none.mobilome.nearest_captain) == {}
        assert captain_export_facts(None) == {}

    def test_tsv_appends_five_columns_after_the_original_seventeen(self, tmp_path):
        header, *rows = self._tsv(self._four(), tmp_path)
        # no BGC of these hand-made reports records a core extent, so the six core columns (T443 part b) are not written
        assert header == [*TestOneLocusOneScaffoldSpelling.TSV_ORIGINAL_COLUMNS, *TestOneLocusOneScaffoldSpelling.TSV_CAPTAIN_COLUMNS]
        assert len(header) == 22
        assert header[:17] == TestOneLocusOneScaffoldSpelling.TSV_ORIGINAL_COLUMNS
        assert [len(row) for row in rows] == [22] * 4
        assert [row[17:] for row in rows] == [
            ["AFUA_6G09300", "56506", "3prime", "opposite", "AFUA_6G09420"],
            ["tyr1", "0", "overlaps", "undetermined", ""],
            ["AFUA_5G15040", "12", "5prime", "", ""],
            ["", "", "", "", ""],  # no captain within the threshold: empty cells, never 0 or None
        ]
        # the original columns do not depend on the captain
        assert rows[3][:17] == [
            "BGC_004_scaffold_01", "None", "None", "scaffold_01", "4101", "4900", "800", "PKS", "Low", "None", "1",
            "antismash", "1", "None", "None", "None", "None",
        ]  # fmt: skip

    def test_gff3_adds_key_value_attributes_to_the_gene_cluster_line_only_when_there_is_a_captain(self, tmp_path):
        report = self._four()
        lines = self._gff3_clusters(report, tmp_path)
        assert [len(columns) for columns in lines] == [9] * 4
        attrs = [self._attributes(columns[8]) for columns in lines]
        captain_keys = [{k: v for k, v in a.items() if k in CAPTAIN_EXPORT_FIELDS} for a in attrs]
        assert captain_keys == [
            {
                "nearest_captain": "AFUA_6G09300",
                "captain_distance_bp": "56506",
                "captain_side": "3prime",
                "captain_strand_relation": "opposite",
                "captain_first_gene": "AFUA_6G09420",
            },
            {
                "nearest_captain": "tyr1",
                "captain_distance_bp": "0",
                "captain_side": "overlaps",
                "captain_strand_relation": "undetermined",
            },
            {"nearest_captain": "AFUA_5G15040", "captain_distance_bp": "12", "captain_side": "5prime"},
            {},
        ]
        # the captain attributes come last and nothing else of the line moved: the same report without
        # any captain writes the same line up to them
        bare = self._gff3_clusters(self._report([None] * 4), tmp_path)
        for columns, plain in zip(lines, bare, strict=True):
            assert columns[:8] == plain[:8] and columns[8].startswith(plain[8])
        # a captain is not an element: no new feature line, and the strand column stays "+" for the BGC itself
        text = (tmp_path / "x.gff3").read_text(encoding="utf-8")
        assert {line.split("\t")[2] for line in text.splitlines() if not line.startswith("#")} == {"biosynthetic_gene_cluster", "gene", "mRNA"}

    def test_gff3_escapes_a_captain_id_the_way_the_specification_asks(self, tmp_path):
        weird = "tyr;1=a&b,c%d\te"
        report = self._report([self._captain(gene_id=weird, distance_bp=3, bgc_side="5prime", captain_strand=1)])
        [columns] = self._gff3_clusters(report, tmp_path)
        assert len(columns) == 9, "an escaped tab does not add a column"
        assert "nearest_captain=tyr%3B1%3Da%26b%2Cc%25d%09e;" in columns[8]
        assert self._attributes(columns[8])["nearest_captain"] == weird
        assert gff3_attribute_value("AFUA_6G09300") == "AFUA_6G09300"
        assert gff3_attribute_value("a\nb\x7f") == "a%0Ab%7F"

    def test_genbank_region_carries_the_same_facts_as_qualifiers_and_re_reads_cleanly(self, tmp_path):
        report = self._four()
        regions = self._genbank_regions(report, tmp_path)
        assert len(regions) == 4
        got = [
            {k: v for k, v in region.qualifiers.items() if k in CAPTAIN_EXPORT_FIELDS} for region in regions
        ]
        assert got == [
            {
                "nearest_captain": ["AFUA_6G09300"],
                "captain_distance_bp": ["56506"],
                "captain_side": ["3prime"],
                "captain_strand_relation": ["opposite"],
                "captain_first_gene": ["AFUA_6G09420"],
            },
            {
                "nearest_captain": ["tyr1"],
                "captain_distance_bp": ["0"],
                "captain_side": ["overlaps"],
                "captain_strand_relation": ["undetermined"],
            },
            {"nearest_captain": ["AFUA_5G15040"], "captain_distance_bp": ["12"], "captain_side": ["5prime"]},
            {},
        ]
        # the region's own qualifiers are untouched, and the file holds no Starship wording
        assert regions[3].qualifiers["region_id"] == ["BGC_004_scaffold_01"]
        assert not [key for r in regions for key in r.qualifiers if key.startswith("starship")]
        text = (tmp_path / "x.gbk").read_text(encoding="utf-8")
        assert '/nearest_captain="AFUA_6G09300"' in text and '/captain_distance_bp="56506"' in text

    def test_genbank_qualifier_keeps_a_quote_and_a_semicolon_intact(self, tmp_path):
        odd = 'tyr "1"; a=b,c'
        report = self._report([self._captain(gene_id=odd, distance_bp=1, bgc_side="3prime", captain_strand=1)])
        [region] = self._genbank_regions(report, tmp_path)
        assert region.qualifiers["nearest_captain"] == [odd]


class TestMibigKnownClusterInTheExports:
    """T503 (board decision 61): the exports say whether the MIBiG hit named beside a BGC may name it.

    ``mibig_hit`` / ``top_mibig_hit`` keep naming the best hit **as evidence**; ``mibig_known_cluster`` (a TSV column, a GFF3 attribute,
    a GenBank qualifier) says ``curated_match`` (it may name the BGC) or ``weak_similarity`` (it names nothing). A hit that records no
    status (a report written before T479, or one the rule could not assess) and a BGC with no hit write nothing, never a guess.
    """

    SCAFFOLD = "scaffold_01"

    def _report(self, hits: list[dict | None]) -> ConsolidatedSampleReport:
        bgcs = []
        for number, hit in enumerate(hits, 1):
            start = number * 1000 + 101
            bgcs.append(
                ConsolidatedBGC(
                    consolidated_id=f"BGC_{number:03d}_{self.SCAFFOLD}",
                    scaffold=self.SCAFFOLD,
                    consensus_class="PKS",
                    consensus_tier="Low",
                    max_start=start,
                    max_end=start + 799,
                    genes=[GeneFeature(locus_tag=f"G{number}", start=start, end=start + 99, strand=1)],
                    tool_predictions=[ToolEvidence(tool_name="antismash", original_id=f"r{number}", raw_class="t1pks", start=start, end=start + 799)],
                    mobilome=MobilomeContext(),
                    mibig_top_hit=hit,
                )
            )
        return ConsolidatedSampleReport(sample_id="S", assembly_id=self.SCAFFOLD, created_at="2026-10-29T00:00:00Z", bgcs=bgcs)

    def _four(self) -> ConsolidatedSampleReport:
        return self._report(
            [
                {"accession": "BGC0000355.5", "description": "fumiquinazoline A", "label_eligible": True, "known_cluster": "curated_match"},
                {"accession": "BGC0002162.3", "description": "sesterfisherol", "label_eligible": False, "known_cluster": "weak_similarity"},
                {"accession": "BGC0001067.5", "description": "fumagillin"},  # a report written before T479
                None,
            ]
        )

    def test_the_tsv_has_one_more_column_only_when_a_hit_records_a_status(self, tmp_path):
        path = tmp_path / "x.tsv"
        ConsolidationEngine()._export_tsv(self._four(), path)
        with open(path, encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh, delimiter="\t"))
        assert list(rows[0])[-1] == "mibig_known_cluster"
        assert [row["mibig_known_cluster"] for row in rows] == ["curated_match", "weak_similarity", "", ""]
        # the hit is still named, as evidence, in the column it always was in
        assert [row["top_mibig_hit"] for row in rows] == ["BGC0000355.5: fumiquinazoline A", "BGC0002162.3: sesterfisherol", "BGC0001067.5: fumagillin", "None"]
        # a report whose hits record no status writes the same columns as before
        old = self._report([{"accession": "BGC0001067.5", "description": "fumagillin"}, None])
        ConsolidationEngine()._export_tsv(old, path)
        header = path.read_text(encoding="utf-8").splitlines()[0].split("\t")
        assert header == [*TestOneLocusOneScaffoldSpelling.TSV_ORIGINAL_COLUMNS, *TestOneLocusOneScaffoldSpelling.TSV_CAPTAIN_COLUMNS]

    def test_the_gff3_attribute_follows_mibig_hit_on_the_cluster_line(self, tmp_path):
        path = tmp_path / "x.gff3"
        ConsolidationEngine()._export_gff3(self._four(), path)
        lines = [line.split("\t")[8] for line in path.read_text(encoding="utf-8").splitlines() if "\tbiosynthetic_gene_cluster\t" in line]
        attrs = [dict(pair.split("=", 1) for pair in line.split(";")) for line in lines]
        assert [(a.get("mibig_hit"), a.get("mibig_known_cluster")) for a in attrs] == [
            ("BGC0000355.5", "curated_match"), ("BGC0002162.3", "weak_similarity"), ("BGC0001067.5", None), (None, None),
        ]

    def test_the_genbank_region_carries_the_status_as_a_qualifier(self, tmp_path):
        rec = SeqRecord(Seq("a" * 6000), id=self.SCAFFOLD, name=self.SCAFFOLD, description=".")
        rec.annotations["molecule_type"] = "DNA"
        path = export_consolidated_genbank({self.SCAFFOLD: rec}, self._four(), tmp_path / "x.gbk")
        [loaded] = list(SeqIO.parse(str(path), "genbank"))
        regions = [f for f in loaded.features if f.type == "region"]
        assert [r.qualifiers.get("mibig_known_cluster") for r in regions] == [["curated_match"], ["weak_similarity"], None, None]
        assert regions[1].qualifiers["mibig_hit"] == ["BGC0002162.3: sesterfisherol"]


class TestGenomeSourcesResolution:
    """Test resolution of genome input sources."""

    def test_resolve_sources_gbk(self, tmp_path):
        sample_dir = tmp_path / "results" / "SAMPLE_1"
        sample_dir.mkdir(parents=True)
        gbk_file = sample_dir / "my_genome.gbk"
        gbk_file.write_text("LOCUS scaffold 100 bp DNA linear\n//\n", encoding="utf-8")

        sources = resolve_sample_genome_sources(sample_dir)
        assert sources.gbk_path == gbk_file
        assert sources.original_stem == "my_genome"

    def test_resolve_sources_fasta_gff(self, tmp_path):
        sample_dir = tmp_path / "results" / "SAMPLE_2"
        sample_dir.mkdir(parents=True)
        fa_file = sample_dir / "my_genome.fna"
        fa_file.write_text(">scaffold_1\nACGT\n", encoding="utf-8")
        gff_file = sample_dir / "my_genome.gff3"
        gff_file.write_text("##gff-version 3\n", encoding="utf-8")

        sources = resolve_sample_genome_sources(sample_dir)
        assert sources.fasta_path == fa_file
        assert sources.gff_path == gff_file


def _fake_corefinder_assets(root: Path, monkeypatch) -> Path:
    """Managed CoreFinder asset layout (source, classifier, ESM-2 snapshot) under ``root``."""
    from funsuite_bgc_np.corefinder import ESM_FILES, esm_snapshot_dir

    monkeypatch.setattr("funsuite_bgc_np.corefinder.verify_corefinder_dependencies", lambda: None)
    monkeypatch.setattr("funsuite_bgc_np.corefinder.corefinder_assets_dir", lambda: root)
    (root / "source").mkdir(parents=True, exist_ok=True)
    (root / "source" / "main.py").touch()
    classifier = root / "model" / "corefinder_model"
    classifier.mkdir(parents=True, exist_ok=True)
    (classifier / "config.json").touch()
    (classifier / "pytorch_model.bin").touch()
    snapshot = esm_snapshot_dir(root)
    snapshot.mkdir(parents=True, exist_ok=True)
    for name in ESM_FILES:
        (snapshot / name).touch()
    return root


class TestPostConsolidationCoreFinder:
    """Test slicing cluster GenBanks and integrating CoreFinder post-consolidation."""

    def test_export_cluster_genbanks(self, tmp_path):
        seq_str = "ATG" + "A" * 900 + "TAA"
        rec = SeqRecord(Seq(seq_str), id="scaffold_1", name="scaffold_1")
        cds1 = SeqFeature(
            FeatureLocation(0, 300, strand=1),
            type="CDS",
            qualifiers={"locus_tag": ["gene_01"], "product": ["polyketide synthase"]},
        )
        cds2 = SeqFeature(
            FeatureLocation(400, 700, strand=-1),
            type="CDS",
            qualifiers={"locus_tag": ["gene_02"], "product": ["oxygenase"]},
        )
        rec.features = [cds1, cds2]
        records_dict = {"scaffold_1": rec}

        bgc = ConsolidatedBGC(
            consolidated_id="TEST_SAMPLE_BGC001",
            scaffold="scaffold_1",
            consensus_class="PKS",
            consensus_tier="High",
            max_start=1,
            max_end=800,
            genes=[
                GeneFeature(
                    locus_tag="gene_01",
                    start=1,
                    end=300,
                    strand=1,
                    product="polyketide synthase",
                ),
                GeneFeature(
                    locus_tag="gene_02",
                    start=401,
                    end=700,
                    strand=-1,
                    product="oxygenase",
                ),
            ],
            tool_predictions=[
                ToolEvidence(
                    tool_name="antiSMASH",
                    original_id="reg1",
                    raw_class="T1PKS",
                    start=1,
                    end=800,
                )
            ],
            mobilome=MobilomeContext(),
        )

        export = export_cluster_genbanks(records_dict, [bgc], tmp_path)
        assert export.excluded == {} and export.dropped_cds == {}
        cluster_files = export.usable
        assert len(cluster_files) == 1
        cluster_file = cluster_files[0]
        assert cluster_file.is_file()
        assert cluster_file.name == "TEST_SAMPLE_BGC001.gbk"

        # Verify parsed sliced record
        parsed = SeqIO.read(str(cluster_file), "genbank")
        assert len(parsed.seq) == 800
        cds_feats = [f for f in parsed.features if f.type == "CDS"]
        assert len(cds_feats) == 2
        for f in cds_feats:
            assert "locus_tag" in f.qualifiers
            assert "translation" in f.qualifiers
            assert "pseudo" not in f.qualifiers
            # derived exactly as Biopython would translate the feature (minus-strand included)
            assert f.qualifiers["translation"] == [str(f.translate(parsed.seq, cds=False)).rstrip("*")]

    @staticmethod
    def _bgc(scaffold: str = "scaffold_1", genes: list[GeneFeature] | None = None) -> ConsolidatedBGC:
        return ConsolidatedBGC(
            consolidated_id="TEST_SAMPLE_BGC001",
            scaffold=scaffold,
            consensus_class="PKS",
            consensus_tier="High",
            max_start=1,
            max_end=800,
            genes=genes or [GeneFeature(locus_tag="gene_01", start=1, end=300, strand=1)],
            tool_predictions=[ToolEvidence(tool_name="antiSMASH", original_id="r1", raw_class="T1PKS", start=1, end=800)],
            mobilome=MobilomeContext(),
        )

    def test_missing_scaffold_yields_excluded_placeholder(self, tmp_path):
        export = export_cluster_genbanks({}, [self._bgc(scaffold="absent")], tmp_path)
        assert export.usable == []
        assert list((tmp_path / "clusters").glob("*.gbk")) == []
        (placeholder, reason), = export.excluded.items()
        assert placeholder.parent == tmp_path / "clusters_excluded" and "absent" in reason
        rec = SeqIO.read(str(placeholder), "genbank")
        assert set(str(rec.seq)) == {"N"}
        source = next(f for f in rec.features if f.type == "source")
        assert source.qualifiers["note"][0].startswith(SYNTHETIC_PLACEHOLDER_NOTE)
        cds = next(f for f in rec.features if f.type == "CDS")
        assert "translation" not in cds.qualifiers and "pseudo" in cds.qualifiers

    def test_sequence_less_genbank_record_is_excluded(self, tmp_path):
        rec = SeqRecord(Seq(None, length=1000), id="scaffold_1", name="scaffold_1")
        rec.annotations["molecule_type"] = "DNA"
        rec.features = [SeqFeature(FeatureLocation(0, 300, strand=1), type="CDS", qualifiers={"locus_tag": ["gene_01"]})]
        export = export_cluster_genbanks({"scaffold_1": rec}, [self._bgc()], tmp_path)
        assert export.usable == []
        (_, reason), = export.excluded.items()
        assert "no nucleotide sequence" in reason

    def test_cds_without_derivable_translation_is_dropped_and_listed(self, tmp_path):
        clean = "ATG" + "GCC" * 98 + "TAA"  # 300 nt, translates cleanly
        broken = "ATG" + "GCC" * 40 + "TAA" + "GCC" * 57 + "TAA"  # internal stop
        seq = clean + _random_dna(100, seed=1) + broken + _random_dna(100, seed=2)
        rec = SeqRecord(Seq(seq), id="scaffold_1", name="scaffold_1")
        rec.annotations["molecule_type"] = "DNA"
        rec.features = [
            SeqFeature(FeatureLocation(0, 300, strand=1), type="CDS", qualifiers={"locus_tag": ["good"]}),
            SeqFeature(FeatureLocation(400, 700, strand=1), type="CDS", qualifiers={"locus_tag": ["bad"]}),
            SeqFeature(FeatureLocation(700, 760, strand=1), type="CDS", qualifiers={"locus_tag": ["kept"], "translation": ["UPSTREAMPROTEIN"]}),
        ]
        export = export_cluster_genbanks({"scaffold_1": rec}, [self._bgc()], tmp_path)
        assert len(export.usable) == 1 and export.excluded == {}
        assert export.dropped_cds == {"TEST_SAMPLE_BGC001": ["bad: internal stop codon"]}
        parsed = SeqIO.read(str(export.usable[0]), "genbank")
        tags = {f.qualifiers["locus_tag"][0]: f for f in parsed.features if f.type == "CDS"}
        assert set(tags) == {"good", "kept"}
        assert tags["good"].qualifiers["translation"] == [str(Seq(clean).translate()).rstrip("*")]
        assert tags["kept"].qualifiers["translation"] == ["UPSTREAMPROTEIN"]  # upstream value untouched
        assert "bad: internal stop codon" in parsed.annotations["comment"]

    def test_cluster_with_no_translatable_cds_is_excluded(self, tmp_path):
        seq = "ATG" + "GCC" * 40 + "TAA" + "GCC" * 57 + "TAA" + _random_dna(500, seed=4)
        rec = SeqRecord(Seq(seq), id="scaffold_1", name="scaffold_1")
        rec.annotations["molecule_type"] = "DNA"
        rec.features = [SeqFeature(FeatureLocation(0, 300, strand=1), type="CDS", qualifiers={"locus_tag": ["bad"]})]
        export = export_cluster_genbanks({"scaffold_1": rec}, [self._bgc()], tmp_path)
        assert export.usable == [] and list(export.excluded.values()) == ["no CDS feature with a derivable translation"]
        assert export.dropped_cds == {"TEST_SAMPLE_BGC001": ["bad: internal stop codon"]}

    def test_a_rebuilt_cds_carries_the_gene_s_own_product_or_none(self, tmp_path):
        # T310: a window with no CDS annotation is rebuilt from the consolidated genes; a gene the input gave no product
        # gets no /product (it was "hypothetical protein", a label no input recorded), a labelled gene keeps its label
        clean = "ATG" + "GCC" * 98 + "TAA"  # 300 nt, translates cleanly in frame 1
        seq = clean + _random_dna(100, seed=5) + clean + _random_dna(100, seed=6)
        rec = SeqRecord(Seq(seq), id="scaffold_1", name="scaffold_1")
        rec.annotations["molecule_type"] = "DNA"
        genes = [
            GeneFeature(locus_tag="labelled", start=1, end=300, strand=1, product="polyketide synthase"),
            GeneFeature(locus_tag="unlabelled", start=401, end=700, strand=1),
            GeneFeature(locus_tag="empty", start=401, end=700, strand=1, product=""),
        ]
        export = export_cluster_genbanks({"scaffold_1": rec}, [self._bgc(genes=genes)], tmp_path)
        (path,) = export.usable
        text = path.read_text()
        assert "hypothetical" not in text
        written = {f.qualifiers["locus_tag"][0]: f for f in SeqIO.read(str(path), "genbank").features if f.type == "CDS"}
        assert set(written) == {"labelled", "unlabelled", "empty"}
        assert written["labelled"].qualifiers["product"] == ["polyketide synthase"]
        for tag in ("unlabelled", "empty"):
            assert "product" not in written[tag].qualifiers, tag
        for feature in written.values():  # nothing else about the rebuilt CDS changes
            assert feature.qualifiers["codon_start"] == ["1"]
            assert "exon structure and phase unknown" in feature.qualifiers["note"][0]
            assert feature.qualifiers["translation"] == [str(Seq(clean).translate()).rstrip("*")]
        # the labelled gene's qualifiers keep their order, so its lines read as before
        assert list(written["labelled"].qualifiers)[:4] == ["locus_tag", "product", "codon_start", "note"]

        # the all-N stand-in of a scaffold the assembly does not hold rebuilds its CDS the same way
        export = export_cluster_genbanks({}, [self._bgc(scaffold="absent", genes=genes)], tmp_path / "placeholder")
        (placeholder,) = export.excluded
        assert "hypothetical" not in placeholder.read_text()
        cds = {f.qualifiers["locus_tag"][0]: f for f in SeqIO.read(str(placeholder), "genbank").features if f.type == "CDS"}
        assert cds["labelled"].qualifiers["product"] == ["polyketide synthase"]
        assert "product" not in cds["unlabelled"].qualifiers and "product" not in cds["empty"].qualifiers

    def test_integrate_corefinder_results(self):
        engine = ConsolidationEngine()
        bgc = ConsolidatedBGC(
            consolidated_id="TEST_BGC001",
            scaffold="scaffold_1",
            consensus_class="Other",
            consensus_tier="Low",
            max_start=100,
            max_end=2000,
            genes=[
                GeneFeature(locus_tag="g1", start=100, end=800, strand=1),
                GeneFeature(locus_tag="g2", start=900, end=1500, strand=1),
            ],
            tool_predictions=[
                ToolEvidence(
                    tool_name="f-BGM",
                    original_id="fbgm_01",
                    raw_class="Other",
                    start=100,
                    end=2000,
                )
            ],
            mobilome=MobilomeContext(),
        )
        report = ConsolidatedSampleReport(
            sample_id="SAMPLE_X",
            created_at="2026-09-12T00:00:00Z",
            tools_detected=["f-BGM"],
            total_consolidated_bgcs=1,
            tier_summary={"Low": 1},
            class_summary={"Other": 1},
            bgcs=[bgc],
        )

        mock_cf_data = {
            "regions": {
                "TEST_BGC001": {
                    "product": "Polyketide",
                    "core_genes": ["g1"],
                    "tailoring_genes": ["g2"],
                    "genes": [
                        {"locus_tag": "g1", "gene_function": "biosynthetic", "is_core": True, "is_tailoring": False},
                        {"locus_tag": "g2", "gene_function": "biosynthetic-additional", "is_core": False, "is_tailoring": True},
                    ],
                }
            }
        }

        enriched = engine.integrate_corefinder_results(report, mock_cf_data)
        assert enriched == 1
        assert "CoreFinder" in report.tools_detected

        # Check that CoreFinder was added to tool_predictions
        cf_preds = [p for p in bgc.tool_predictions if p.tool_name == "CoreFinder"]
        assert len(cf_preds) == 1
        assert cf_preds[0].raw_class == "Polyketide"
        assert cf_preds[0].metadata["core_genes"] == ["g1"]
        assert cf_preds[0].metadata["tailoring_genes"] == ["g2"]

        # Check GeneFeature updates
        g1 = next(g for g in bgc.genes if g.locus_tag == "g1")
        assert g1.is_core is True
        assert g1.function == "biosynthetic"
        assert g1.annotations["corefinder_role"] == "biosynthetic"

        g2 = next(g for g in bgc.genes if g.locus_tag == "g2")
        assert g2.is_tailoring is True
        assert g2.annotations["corefinder_role"] == "biosynthetic-additional"
        # the gene kind too, by the merger's rule (T358)
        assert (g2.is_core, g2.function) == (False, "biosynthetic-additional")

        # Check consensus class was updated from Other to PKS / Polyketide
        assert bgc.consensus_class in ("PKS", "Polyketide")

    @staticmethod
    def _report_with_one_bgc() -> ConsolidatedSampleReport:
        bgc = ConsolidatedBGC(
            consolidated_id="TEST_BGC001",
            scaffold="scaffold_1",
            consensus_class="Other",
            consensus_tier="Low",
            max_start=100,
            max_end=2000,
            genes=[
                GeneFeature(locus_tag="g1", start=100, end=800, strand=1),
                GeneFeature(locus_tag="g2", start=900, end=1500, strand=1),
            ],
            tool_predictions=[
                ToolEvidence(tool_name="f-BGM", original_id="fbgm_01", raw_class="Other", start=100, end=2000)
            ],
            mobilome=MobilomeContext(),
        )
        return ConsolidatedSampleReport(
            sample_id="SAMPLE_X",
            created_at="2026-09-12T00:00:00Z",
            tools_detected=["f-BGM"],
            total_consolidated_bgcs=1,
            tier_summary={"Low": 1},
            class_summary={"Other": 1},
            bgcs=[bgc],
        )

    @staticmethod
    def _good_summary_json() -> dict:
        return {
            "sample": "SAMPLE_X",
            "method": "upstream:bgc-finder@0123456789ab",
            "regions": {
                "TEST_BGC001": {
                    "product": "Polyketide",
                    "core_genes": ["g1"],
                    "tailoring_genes": ["g2"],
                    "genes": [
                        {"locus_tag": "g1", "gene_function": "biosynthetic", "is_core": True, "is_tailoring": False},
                        {"locus_tag": "g2", "gene_function": "biosynthetic-additional", "is_core": False, "is_tailoring": True},
                    ],
                }
            },
        }

    TSV_HEADER = "sample\tregion\tproduct\tlocus_tag\tgene_function\tis_core\tis_tailoring\n"
    TSV_ROWS = (
        "SAMPLE_X\tTEST_BGC001\tPolyketide\tg1\tbiosynthetic\tTrue\tFalse\n"
        "SAMPLE_X\tTEST_BGC001\tPolyketide\tg2\tbiosynthetic-additional\tFalse\tTrue\n"
    )

    def test_integrate_corefinder_results_reads_a_json_a_tsv_and_a_directory_of_either(self, tmp_path, caplog):
        good_json = json.dumps(self._good_summary_json())
        (tmp_path / "s.json").write_text(good_json, encoding="utf-8")
        (tmp_path / "s.tsv").write_text(self.TSV_HEADER + self.TSV_ROWS, encoding="utf-8")
        only_tsv = tmp_path / "only_tsv"
        only_tsv.mkdir()
        (only_tsv / "SAMPLE_X_corefinder_summary.tsv").write_text(self.TSV_HEADER + self.TSV_ROWS, encoding="utf-8")
        with_json = tmp_path / "with_json"
        with_json.mkdir()
        (with_json / "SAMPLE_X_corefinder_summary.json").write_text(good_json, encoding="utf-8")

        for source in (tmp_path / "s.json", tmp_path / "s.tsv", only_tsv, with_json):
            report = self._report_with_one_bgc()
            assert ConsolidationEngine().integrate_corefinder_results(report, source) == 1, source
            (evidence,) = [p for p in report.bgcs[0].tool_predictions if p.tool_name == "CoreFinder"]
            assert (evidence.raw_class, evidence.metadata["core_genes"]) == ("Polyketide", ["g1"]), source
            assert evidence.method == ("upstream:bgc-finder@0123456789ab" if "json" in source.name or source == with_json else None)

    def test_integrate_corefinder_results_reads_a_directory_of_upstream_pickles(self, tmp_path):
        with (tmp_path / "TEST_BGC001.gbk_annotations.pkl").open("wb") as fh:
            pickle.dump({"product": "Terpene", "gene_function": ["biosynthetic", "other"], "gene_name": ["g1", "g2"]}, fh)
        report = self._report_with_one_bgc()
        assert ConsolidationEngine().integrate_corefinder_results(report, tmp_path) == 1
        (evidence,) = [p for p in report.bgcs[0].tool_predictions if p.tool_name == "CoreFinder"]
        assert (evidence.raw_class, evidence.metadata["core_genes"], evidence.metadata["tailoring_genes"]) == ("Terpene", ["g1"], [])

    @pytest.mark.parametrize(
        ("name", "content", "reason"),
        [
            (
                "truncated.json",
                json.dumps({"sample": "SAMPLE_X", "regions": {"TEST_BGC001": {"product": "Polyketide", "genes": [{"locus_tag": "g1"}]}}})[:70],
                "Unterminated string",
            ),
            ("empty.json", "", "Expecting value"),
            ("list.json", "[1, 2]", "holds no 'regions' object"),
            ("no_regions.json", json.dumps({"sample": "SAMPLE_X"}), "holds no 'regions' object"),
            ("bad_bytes.json", b"\xff\xfe{}", "codec can't decode"),
            ("empty.tsv", "", "its header lacks region, locus_tag, is_core, is_tailoring"),
            ("old_format.tsv", "Gene\tStart\tEnd\n", "its header lacks region, locus_tag, is_core, is_tailoring"),
            ("cut_row.tsv", None, "line 3 does not have the header's 7 columns"),
            ("notes.txt", "x", "is not a summary: expected a .json or .tsv file"),
        ],
    )
    def test_integrate_corefinder_results_refuses_a_summary_it_cannot_read(self, tmp_path, name, content, reason):
        """T114: a summary that exists and cannot be read is an error naming the file, never "0 enriched"."""
        from funsuite_bgc_np.consolidation.etl import CoreFinderSummaryError

        path = tmp_path / name
        if content is None:  # a TSV cut in the middle of its last row
            content = self.TSV_HEADER + self.TSV_ROWS.splitlines()[0] + "\n" + "SAMPLE_X\tTEST_BGC001\tPolyk"
        path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
        report = self._report_with_one_bgc()

        with pytest.raises(CoreFinderSummaryError, match=re.escape(str(path))) as error:
            ConsolidationEngine().integrate_corefinder_results(report, path)

        assert isinstance(error.value, ValueError) and reason in str(error.value)
        assert all(p.tool_name != "CoreFinder" for p in report.bgcs[0].tool_predictions)
        assert "CoreFinder" not in report.tools_detected

    def test_integrate_corefinder_results_refuses_a_corrupt_summary_in_a_directory(self, tmp_path):
        """No fallback to the next file: a corrupt JSON next to a good TSV is still an error."""
        from funsuite_bgc_np.consolidation.etl import CoreFinderSummaryError

        (tmp_path / "SAMPLE_X_corefinder_summary.json").write_text('{"regions": {"TEST_BGC001": {"genes": [', encoding="utf-8")
        (tmp_path / "SAMPLE_X_corefinder_summary.tsv").write_text(self.TSV_HEADER + self.TSV_ROWS, encoding="utf-8")
        with pytest.raises(CoreFinderSummaryError, match=r"SAMPLE_X_corefinder_summary\.json cannot be read"):
            ConsolidationEngine().integrate_corefinder_results(self._report_with_one_bgc(), tmp_path)

    def test_integrate_corefinder_results_refuses_a_corrupt_pickle(self, tmp_path):
        from funsuite_bgc_np.consolidation.etl import CoreFinderSummaryError

        whole = pickle.dumps({"product": "Terpene", "gene_function": ["biosynthetic"], "gene_name": ["g1"]})
        (tmp_path / "TEST_BGC001.gbk_annotations.pkl").write_bytes(whole[: len(whole) // 2])  # a killed write
        with pytest.raises(CoreFinderSummaryError, match=r"TEST_BGC001\.gbk_annotations\.pkl"):
            ConsolidationEngine().integrate_corefinder_results(self._report_with_one_bgc(), tmp_path)

    def test_integrate_corefinder_results_refuses_a_path_that_does_not_exist(self, tmp_path):
        from funsuite_bgc_np.consolidation.etl import CoreFinderSummaryError

        with pytest.raises(CoreFinderSummaryError, match="does not exist"):
            ConsolidationEngine().integrate_corefinder_results(self._report_with_one_bgc(), tmp_path / "gone.json")

    def test_integrate_corefinder_results_says_why_there_is_nothing_to_integrate(self, tmp_path, caplog):
        """A directory with no summary, and a summary that lists no region, return 0 with the reason."""
        (tmp_path / "unrelated.txt").write_text("x", encoding="utf-8")
        empty_summary = tmp_path / "empty_regions.json"
        empty_summary.write_text(json.dumps({"sample": "SAMPLE_X", "regions": {}}), encoding="utf-8")
        engine = ConsolidationEngine()

        with caplog.at_level("WARNING", logger="funsuite_bgc_np.consolidation.etl"):
            assert engine.integrate_corefinder_results(self._report_with_one_bgc(), tmp_path) == 0
            assert engine.integrate_corefinder_results(self._report_with_one_bgc(), empty_summary) == 0

        assert (
            f"nothing to integrate from {tmp_path.resolve()}: it holds no *_corefinder_summary.json / .tsv and no *_annotations.pkl"
        ) in caplog.text
        assert f"nothing to integrate from {empty_summary.resolve()}: it lists no region" in caplog.text

    # T328: twelve genes in genome order whose locus tags are not in alphabetical order, so the order written is
    # told apart from a sort of the tags; enough tags that two hash seeds order a set of them differently.
    GENOME_ORDER = ("cds_k", "cds_c", "cds_h", "cds_a", "cds_l", "cds_f", "cds_b", "cds_j", "cds_e", "cds_i", "cds_d", "cds_g")

    @classmethod
    def _report_with_twelve_genes(cls, *, with_corefinder_evidence: bool = False) -> ConsolidatedSampleReport:
        report = cls._report_with_one_bgc()
        bgc = report.bgcs[0]
        bgc.genes = [
            GeneFeature(locus_tag=tag, start=100 + 150 * i, end=200 + 150 * i, strand=1)
            for i, tag in enumerate(cls.GENOME_ORDER)
        ]
        if with_corefinder_evidence:
            bgc.tool_predictions.append(
                ToolEvidence(
                    tool_name="CoreFinder",
                    original_id="TEST_BGC001",
                    raw_class="Other",
                    start=100,
                    end=2000,
                    metadata={"core_genes": ["stale"], "tailoring_genes": []},
                )
            )
        return report

    @classmethod
    def _scrambled_summary(cls) -> dict:
        """CoreFinder's lists out of genome order, one tag twice, and two tags that name no gene of the BGC."""
        core = ["cds_g", "cds_a", "zz_elsewhere", "cds_l", "cds_k", "cds_a", "cds_e"]
        tailoring = ["cds_i", "aa_elsewhere", "cds_c", "cds_j", "cds_b", "cds_h"]
        return {
            "sample": "SAMPLE_X",
            "method": "upstream:bgc-finder@0123456789ab",
            "regions": {
                "TEST_BGC001": {
                    "product": "Polyketide",
                    "core_genes": core,
                    "tailoring_genes": tailoring,
                    "genes": [
                        {"locus_tag": tag, "gene_function": function, "is_core": function == "biosynthetic", "is_tailoring": function != "biosynthetic"}
                        for tags, function in ((core, "biosynthetic"), (tailoring, "biosynthetic-additional"))
                        for tag in dict.fromkeys(tags)
                    ],
                }
            },
        }

    @pytest.mark.parametrize("with_corefinder_evidence", [False, True])
    def test_integrate_corefinder_results_writes_the_gene_lists_in_the_bgc_s_gene_order(self, with_corefinder_evidence):
        """Both lists follow ``bgc.genes`` (genome order); a tag the BGC does not hold goes last, by locus tag (T328)."""
        report = self._report_with_twelve_genes(with_corefinder_evidence=with_corefinder_evidence)
        assert ConsolidationEngine().integrate_corefinder_results(report, self._scrambled_summary()) == 1
        (evidence,) = [p for p in report.bgcs[0].tool_predictions if p.tool_name == "CoreFinder"]
        assert evidence.metadata["core_genes"] == ["cds_k", "cds_a", "cds_l", "cds_e", "cds_g", "zz_elsewhere"]
        assert evidence.metadata["tailoring_genes"] == ["cds_c", "cds_h", "cds_b", "cds_j", "cds_i", "aa_elsewhere"]
        # Only the order is chosen: the content is the summary's, each tag once.
        summary = self._scrambled_summary()["regions"]["TEST_BGC001"]
        assert set(evidence.metadata["core_genes"]) == set(summary["core_genes"])
        assert set(evidence.metadata["tailoring_genes"]) == set(summary["tailoring_genes"])
        assert len(evidence.metadata["core_genes"]) == len(set(evidence.metadata["core_genes"]))

    def test_two_integrations_under_two_hash_seeds_write_the_same_json_bytes(self, tmp_path):
        """The consolidated JSON does not follow ``PYTHONHASHSEED`` (T328: the lists were written in set order).

        Each process loads the same report, integrates the same CoreFinder summary and writes the JSON the way the
        consolidation does (``_export_json``); with sets of twelve tags two seeds order them differently.
        """
        import funsuite_bgc_np.consolidation as consolidation_package

        report_path = tmp_path / "report.json"
        report_path.write_text(self._report_with_twelve_genes().model_dump_json(), encoding="utf-8")
        summary_path = tmp_path / "SAMPLE_X_corefinder_summary.json"
        summary_path.write_text(json.dumps(self._scrambled_summary()), encoding="utf-8")
        code = (
            "import sys\n"
            "from pathlib import Path\n"
            "from funsuite_bgc_np.consolidation import ConsolidatedSampleReport, ConsolidationEngine\n"
            "report = ConsolidatedSampleReport.model_validate_json(Path(sys.argv[1]).read_text(encoding='utf-8'))\n"
            "engine = ConsolidationEngine()\n"
            "assert engine.integrate_corefinder_results(report, Path(sys.argv[2])) == 1\n"
            "engine._export_json(report, Path(sys.argv[3]))\n"
        )
        # The code this test imported, whichever checkout or worktree it is.
        package_root = Path(consolidation_package.__file__).resolve().parents[2]
        written = {}
        for seed in ("1", "2", "3"):
            env = {
                **os.environ,
                "PYTHONHASHSEED": seed,
                "PYTHONPATH": os.pathsep.join([str(package_root), os.environ.get("PYTHONPATH", "")]),
            }
            out = tmp_path / f"seed_{seed}.json"
            subprocess.run(
                [sys.executable, "-c", code, str(report_path), str(summary_path), str(out)],
                check=True,
                env=env,
                timeout=120,
            )
            written[seed] = out.read_bytes()
        assert written["1"] == written["2"] == written["3"]
        (bgc,) = json.loads(written["1"])["bgcs"]
        (evidence,) = [p for p in bgc["tool_predictions"] if p["tool_name"] == "CoreFinder"]
        assert evidence["metadata"]["core_genes"] == ["cds_k", "cds_a", "cds_l", "cds_e", "cds_g", "zz_elsewhere"]

    def test_consolidate_sample_runs_and_integrates_corefinder(self, tmp_path, monkeypatch):
        sample_dir = tmp_path / "SAMPLE_Z"
        sample_dir.mkdir()
        as_dir = sample_dir / "antismash"
        as_dir.mkdir()

        # Dummy antiSMASH region (full-length sequence so the cluster slice is real)
        gbk_text = _region_gbk_text()
        (as_dir / "scaffold_1.region001.gbk").write_text(gbk_text)
        (sample_dir / "genome.gbk").write_text(gbk_text)

        # Mock annotate_with_corefinder: consolidation passes its output directory (consolidated/),
        # which the real function resolves to consolidated/corefinder/ (T105).
        def mock_annotate(input_dir, output_dir, **kwargs):
            assert kwargs["reuse_completed"] is False  # consolidation decided on reuse itself
            out_p = Path(output_dir) / "corefinder"
            out_p.mkdir(parents=True, exist_ok=True)
            (out_p / "manifest.tsv").write_text("input\toutput\n")
            summary_json = out_p / "SAMPLE_Z_corefinder_summary.json"
            # Find cluster file in input_dir
            cluster_files = list(Path(input_dir).glob("*.gbk"))
            reg_name = cluster_files[0].stem if cluster_files else "scaffold_1_region001"
            data = {
                "sample": "SAMPLE_Z",
                "regions": {
                    reg_name: {
                        "product": "Terpene",
                        "core_genes": ["GENE_A"],
                        "tailoring_genes": ["GENE_B"],
                        "genes": [
                            {"locus_tag": "GENE_A", "gene_function": "biosynthetic", "is_core": True, "is_tailoring": False},
                            {"locus_tag": "GENE_B", "gene_function": "biosynthetic-additional", "is_core": False, "is_tailoring": True},
                        ],
                    }
                },
            }
            summary_json.write_text(json.dumps(data))
            return out_p / "manifest.tsv"

        _fake_corefinder_assets(tmp_path, monkeypatch)

        monkeypatch.setattr("funsuite_bgc_np.corefinder.annotate_with_corefinder", mock_annotate)

        # skip_bigscape: this test is about CoreFinder; the BiG-SCAPE run has its own tests
        report = consolidate_sample(
            sample_dir=sample_dir,
            assembly_path=sample_dir / "genome.gbk",
            run_corefinder=True,
            run_mibig_blast=False,
            skip_bigscape=True,
        )

        assert report.total_consolidated_bgcs == 1
        assert "CoreFinder" in report.tools_detected
        assert report.metadata["corefinder"] == {
            "status": "completed",
            "reused": False,
            "reused_from": None,
            "output_dir": str((sample_dir / "consolidated" / "corefinder").resolve()),
            "bgcs_enriched": 1,
        }
        assert not (sample_dir / "corefinder").exists()
        # the CoreFinder input kept the two upstream translations verbatim
        cluster_rec = SeqIO.read(str(next((sample_dir / "consolidated" / "clusters").glob("*.gbk"))), "genbank")
        assert sorted(f.qualifiers["translation"][0] for f in cluster_rec.features if f.type == "CDS") == ["MAAAAAAAA", "MEEEEEEEE"]
        bgc = report.bgcs[0]
        cf_preds = [p for p in bgc.tool_predictions if p.tool_name == "CoreFinder"]
        assert len(cf_preds) == 1
        assert cf_preds[0].raw_class == "Terpene"

        # Check clusters directory created
        clusters_dir = sample_dir / "consolidated" / "clusters"
        assert clusters_dir.is_dir()
        assert len(list(clusters_dir.glob("*.gbk"))) == 1

    def test_consolidate_sample_records_corefinder_failure(self, tmp_path, monkeypatch):
        """A failing upstream run is recorded as metadata.corefinder.status == failed, never hidden."""
        sample_dir = tmp_path / "SAMPLE_F"
        sample_dir.mkdir()
        as_dir = sample_dir / "antismash"
        as_dir.mkdir()
        gbk_text = _region_gbk_text()
        (as_dir / "scaffold_1.region001.gbk").write_text(gbk_text)
        (sample_dir / "genome.gbk").write_text(gbk_text)
        _fake_corefinder_assets(tmp_path, monkeypatch)

        def failing_annotate(input_dir, output_dir, **kwargs):
            raise RuntimeError("CoreFinder output x.pkl does not match the upstream contract")

        monkeypatch.setattr("funsuite_bgc_np.corefinder.annotate_with_corefinder", failing_annotate)

        report = consolidate_sample(
            sample_dir=sample_dir,
            assembly_path=sample_dir / "genome.gbk",
            run_corefinder=True,
            run_mibig_blast=False,
            skip_bigscape=True,
        )

        assert report.total_consolidated_bgcs == 1
        assert report.metadata["corefinder"]["status"] == "failed"
        assert report.metadata["corefinder"]["output_dir"] == str((sample_dir / "consolidated" / "corefinder").resolve())
        assert "upstream contract" in report.metadata["corefinder"]["error"]
        assert "CoreFinder" not in report.tools_detected
        assert all(
            p.tool_name != "CoreFinder" for bgc in report.bgcs for p in bgc.tool_predictions
        )

    @pytest.mark.parametrize("damage", ["truncated", "empty", "not_a_summary"])
    def test_consolidate_sample_records_an_unreadable_corefinder_summary_as_failed(self, tmp_path, monkeypatch, damage):
        """T114: CoreFinder ran and its summary JSON is cut short (a killed write): the run is ``failed`` with
        the file and the parse error, not ``completed`` with ``bgcs_enriched: 0``."""
        sample_dir = tmp_path / "SAMPLE_T"
        (sample_dir / "antismash").mkdir(parents=True)
        gbk_text = _region_gbk_text()
        (sample_dir / "antismash" / "scaffold_1.region001.gbk").write_text(gbk_text)
        (sample_dir / "genome.gbk").write_text(gbk_text)
        _fake_corefinder_assets(tmp_path, monkeypatch)
        good = json.dumps({"sample": "SAMPLE_T", "regions": {"scaffold_1_region001": {"product": "Terpene", "genes": []}}})
        written = {"truncated": good[: len(good) // 2], "empty": "", "not_a_summary": "[]"}[damage]

        def annotate_then_cut_short(input_dir, output_dir, **kwargs):
            out_p = Path(output_dir) / "corefinder"
            out_p.mkdir(parents=True, exist_ok=True)
            (out_p / "manifest.tsv").write_text("input\toutput\n")
            (out_p / "SAMPLE_T_corefinder_summary.json").write_text(written)
            return out_p / "manifest.tsv"

        monkeypatch.setattr("funsuite_bgc_np.corefinder.annotate_with_corefinder", annotate_then_cut_short)
        warnings: list[str] = []

        class _Reporter:
            """What consolidate_sample calls on a reporter: warnings, progress and, since T153, the
            start and end of each stage it runs (a PipelineReporter has all four)."""

            def warning(self, message, log_file=None):
                warnings.append(message)

            def progress(self, *args, **kwargs):
                pass

            def start_tool(self, *args, **kwargs):
                return None

            def complete_tool(self, *args, **kwargs):
                pass

        report = consolidate_sample(
            sample_dir=sample_dir,
            assembly_path=sample_dir / "genome.gbk",
            run_corefinder=True,
            run_mibig_blast=False,
            skip_bigscape=True,
            reporter=_Reporter(),
        )

        summary = sample_dir / "consolidated" / "corefinder" / "SAMPLE_T_corefinder_summary.json"
        record = report.metadata["corefinder"]
        assert record["status"] == "failed" and "bgcs_enriched" not in record
        assert record["output_dir"] == str(summary.parent.resolve())
        assert f"CoreFinder summary {summary.resolve()} cannot be read: " in record["error"]
        assert any("CoreFinder failed; consolidated output written without CoreFinder evidence" in w for w in warnings)
        assert "CoreFinder" not in report.tools_detected
        assert report.total_consolidated_bgcs == 1

    def test_consolidate_sample_fails_upfront_when_corefinder_assets_are_missing(
        self, tmp_path, monkeypatch
    ):
        """Missing assets are a pre-flight failure (no download, no swallowed exception)."""
        sample_dir = tmp_path / "SAMPLE_M"
        sample_dir.mkdir()
        as_dir = sample_dir / "antismash"
        as_dir.mkdir()
        gbk_text = _region_gbk_text()
        (as_dir / "scaffold_1.region001.gbk").write_text(gbk_text)
        (sample_dir / "genome.gbk").write_text(gbk_text)
        monkeypatch.setattr("funsuite_bgc_np.corefinder.verify_corefinder_dependencies", lambda: None)
        monkeypatch.setattr("funsuite_bgc_np.corefinder.corefinder_assets_dir", lambda: tmp_path / "no-assets")
        calls: list[int] = []
        monkeypatch.setattr(
            "funsuite_bgc_np.corefinder.annotate_with_corefinder", lambda *a, **k: calls.append(1)
        )

        with pytest.raises(RuntimeError, match="(?s)CoreFinder assets are incomplete.*funsuite setup"):
            consolidate_sample(
                sample_dir=sample_dir,
                assembly_path=sample_dir / "genome.gbk",
                run_corefinder=True,
                run_mibig_blast=False,
                skip_bigscape=True,
            )
        assert calls == []

    def test_consolidate_sample_skips_corefinder_by_default(self, tmp_path, monkeypatch):
        """Verify that CoreFinder is an optional tool and is NOT executed by default."""
        sample_dir = tmp_path / "SAMPLE_NO_CF"
        sample_dir.mkdir()
        as_dir = sample_dir / "antismash"
        as_dir.mkdir()

        gbk_text = _region_gbk_text()
        (as_dir / "scaffold_1.region001.gbk").write_text(gbk_text)
        (sample_dir / "genome.gbk").write_text(gbk_text)

        # Do NOT mock CoreFinder - if called it should fail or record nothing
        report = consolidate_sample(
            sample_dir=sample_dir,
            assembly_path=sample_dir / "genome.gbk",
            sample_metadata={"organism": "Aspergillus niger", "strain": "TEST-01", "tax_id": "5061"},
            run_mibig_blast=False,
            skip_bigscape=True,
        )

        assert report.total_consolidated_bgcs == 1
        assert "CoreFinder" not in report.tools_detected
        assert not (sample_dir / "corefinder").exists()
        # explicit sample metadata reaches the report (the fixture GenBank declares no organism)
        assert (report.organism, report.strain, report.tax_id) == ("Aspergillus niger", "TEST-01", "taxon:5061")
        assert report.bgcs[0].organism == "Aspergillus niger"

    def test_consolidation_with_bigscape_and_mibig(self, tmp_path: Path, monkeypatch):
        """Verify that pre-consolidation BiG-SCAPE and MIBiG hits enrich ConsolidatedBGC and exports."""
        sample_dir = tmp_path / "SAMPLE_ENRICH"
        sample_dir.mkdir(parents=True)

        seq = Seq("ATGAAGGTCCTCGTTCTAGGCTCGGGAGGCATCGGAAGCCGTTGATAG" * 20)
        rec = SeqRecord(seq, id="scaffold_1", name="scaffold_1")
        rec.annotations["molecule_type"] = "DNA"
        rec.features.append(
            SeqFeature(
                FeatureLocation(0, 60, strand=1),
                type="CDS",
                qualifiers={"locus_tag": ["GENE_E1"], "translation": ["MKVLVLGSGGIGSR"]},
            )
        )
        genome_gbk = sample_dir / "genome.gbk"
        SeqIO.write(rec, str(genome_gbk), "genbank")

        # Mock tool output (antiSMASH)
        as_dir = sample_dir / "antismash"
        as_dir.mkdir()
        as_bgc = SeqRecord(seq[:100], id="as_bgc1", name="as_bgc1")
        as_bgc.annotations["molecule_type"] = "DNA"
        as_bgc.features.append(
            SeqFeature(FeatureLocation(0, 100), type="region", qualifiers={"product": ["NRPS"]})
        )
        as_bgc.features.append(
            SeqFeature(FeatureLocation(0, 60), type="CDS", qualifiers={"locus_tag": ["GENE_E1"]})
        )
        SeqIO.write(as_bgc, str(as_dir / "sample.region001.gbk"), "genbank")

        # Mock MIBiG annotation
        def mock_mibig(raw_bgcs, **kwargs):
            for b in raw_bgcs:
                b.mibig_top_hit = {
                    "accession": "BGC0000001",
                    "description": "Aflatoxin B1",
                    "cluster_type": "Polyketide",
                    "similarity": 75,
                    "hits": 2,
                    "blast_score": 450.0,
                    "method": "upstream:antismash-kcb-algorithm@8.0.4",
                }
            return len(raw_bgcs)

        monkeypatch.setattr("funsuite_bgc_np.consolidation.etl.annotate_raw_bgcs_with_mibig", mock_mibig)

        # Mock BiG-SCAPE clustering
        def mock_bigscape(self_engine, raw_bgcs, **kwargs):
            for b in raw_bgcs:
                b.metadata["gcf_id"] = "FAM_00777"
            # The run record must follow BigscapeMetadata, which the consolidation checks (T64).
            return {
                "status": "completed",
                "method": "upstream:big-scape@2.0.3",
                "run_label": "funsuite_candidates_2026-09-28_12-00-00",
                "cutoff": 0.3,
                "gcf_count": 1,
                "edges": [],
            }

        monkeypatch.setattr(ConsolidationEngine, "run_and_integrate_bigscape", mock_bigscape)

        report = consolidate_sample(
            sample_dir=sample_dir,
            assembly_path=genome_gbk,
            run_corefinder=False,
            run_bigscape=True,
            run_mibig_blast=True,
        )

        assert report.total_consolidated_bgcs == 1
        bgc = report.bgcs[0]
        assert bgc.gcf_id == "FAM_00777"
        assert bgc.mibig_top_hit is not None
        assert bgc.mibig_top_hit["accession"] == "BGC0000001"
        assert bgc.mibig_top_hit["similarity"] == 75.0

        # Check JSON export
        json_file = sample_dir / "consolidated" / "fungi_bgc_consolidated.json"
        assert json_file.is_file()
        with open(json_file, encoding="utf-8") as fh:
            data = json.load(fh)
        assert data["bgcs"][0]["gcf_id"] == "FAM_00777"
        assert data["bgcs"][0]["mibig_top_hit"]["accession"] == "BGC0000001"

        # Check TSV export contains gcf_id
        tsv_file = sample_dir / "consolidated" / "fungi_bgc_consolidated.tsv"
        assert tsv_file.is_file()
        tsv_content = tsv_file.read_text(encoding="utf-8")
        assert "gcf_id" in tsv_content
        assert "FAM_00777" in tsv_content

        # Check GFF3 export contains gcf_id
        gff_file = sample_dir / "consolidated" / "fungi_bgc_consolidated.gff3"
        assert gff_file.is_file()
        gff_content = gff_file.read_text(encoding="utf-8")
        assert "gcf_id=FAM_00777" in gff_content

        # Check GenBank export contains gcf_id qualifier
        gbk_file = sample_dir / "consolidated" / "fungi_bgc_consolidated.gbk"
        assert gbk_file.is_file()
        gbk_recs = list(SeqIO.parse(str(gbk_file), "genbank"))
        assert len(gbk_recs) == 1
        reg_feats = [f for f in gbk_recs[0].features if f.type == "region"]
        assert len(reg_feats) >= 1
        assert reg_feats[0].qualifiers.get("gcf_id") == ["FAM_00777"]


# ------------------------------------------------------------------------------
# T105: consolidation's BiG-SCAPE and CoreFinder runs stay out of the rules' outputs
# ------------------------------------------------------------------------------

BGC_MINING_RULES = Path(__file__).resolve().parents[1] / "workflow" / "rules" / "bgc_mining.smk"


def _bgc_mining_rule_outputs() -> set[str]:
    """The ``results/{sample}/<name>`` directories the BGC Mining rules declare as their output."""
    text = BGC_MINING_RULES.read_text(encoding="utf-8")
    return set(re.findall(r'directory\(L\("results/\{sample\}/([^"/]+)"\)\)', text))


def _snapshot(root: Path) -> dict[str, tuple[bytes, int]]:
    """Every file under ``root`` with its bytes and mtime: proves a directory was left alone."""
    return {
        str(p.relative_to(root)): (p.read_bytes(), p.stat().st_mtime_ns)
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


class _FakeBigscapeProcess:
    """Stands in for ``bigscape.run_process``: writes what BiG-SCAPE 2.0.3 writes for one run
    (the run's cutoff directory with one bin holding every input record in one family, and the
    ``run`` row of ``<out>/<out name>.db``)."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []
        self._clock = datetime(2026, 9, 29, 12, 0, 0)

    def __call__(self, cmd, *args, **kwargs):
        self.calls.append(list(cmd))
        in_dir, out = Path(cmd[cmd.index("-i") + 1]), Path(cmd[cmd.index("-o") + 1])
        self._clock += timedelta(seconds=1)
        run_label = f"{cmd[cmd.index('--label') + 1]}_{self._clock:%Y-%m-%d_%H-%M-%S}"
        cutoff = float(cmd[cmd.index("--gcf-cutoffs") + 1])
        bin_dir = out / "output_files" / f"{run_label}_c{cutoff}" / "Others"
        bin_dir.mkdir(parents=True)
        rows = ["Record\tGBK\tRecord_Type\tRecord_Number\tCC\tFamily"] + [
            f"{p.stem}\t{p.stem}\tregion\t1\t1\tFAM_00001" for p in sorted(in_dir.rglob("*.gbk"))
        ]
        (bin_dir / f"Others_clustering_c{cutoff}.tsv").write_text("\n".join(rows) + "\n", encoding="utf-8")
        with closing(sqlite3.connect(out / f"{out.name}.db")) as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS run (id INTEGER PRIMARY KEY AUTOINCREMENT, label TEXT, end_time TEXT)")
            conn.execute("INSERT INTO run (label, end_time) VALUES (?, ?)", (run_label, str(self._clock)))
            conn.commit()
        return SimpleNamespace(returncode=0, stdout="", stderr="")


def _corefinder_stub(commands: list[list[str]]):
    """Stands in for ``corefinder.run_process``: BGC-Finder's ``<input>_annotations.pkl``."""

    def run(command, **_kwargs):
        commands.append(list(command))
        source = Path(command[command.index("-i") + 1])
        destination = Path(command[command.index("-o") + 1])
        names = [
            f.qualifiers["locus_tag"][0]
            for rec in SeqIO.parse(str(source), "genbank")
            for f in rec.features
            if f.type == "CDS"
        ]
        labels = ["biosynthetic"] + ["other"] * (len(names) - 1)
        with (destination / f"{source.name}_annotations.pkl").open("wb") as fh:
            pickle.dump({"product": "Terpene", "gene_function": labels, "gene_name": names}, fh)

    return run


def _consolidation_env(tmp_path: Path, monkeypatch, sample_name: str) -> SimpleNamespace:
    """A sample with one antiSMASH region and its genome, a fake BiG-SCAPE process and a stubbed BGC-Finder."""
    from funsuite_bgc_np import bigscape

    pfam = tmp_path / "Pfam-A.hmm"
    pfam.write_text("HMMER3/f", encoding="utf-8")
    monkeypatch.setattr(bigscape, "verify_bigscape_dependencies", lambda **_: None)
    monkeypatch.setattr(bigscape, "bigscape_version", lambda: "2.0.3")
    monkeypatch.setattr(bigscape, "bigscape_python", lambda: Path(sys.executable))
    monkeypatch.setattr(bigscape, "find_bigscape_reference_dir", lambda *a, **k: None)
    monkeypatch.setattr(bigscape, "find_pfam_database", lambda *a, **k: pfam)
    fake_bigscape = _FakeBigscapeProcess()
    monkeypatch.setattr(bigscape, "run_process", fake_bigscape)

    _fake_corefinder_assets(tmp_path / "corefinder_assets", monkeypatch)
    corefinder_calls: list[list[str]] = []
    monkeypatch.setattr("funsuite_bgc_np.corefinder.run_process", _corefinder_stub(corefinder_calls))

    sample = tmp_path / "results" / sample_name
    (sample / "antismash").mkdir(parents=True)
    gbk_text = _region_gbk_text()
    (sample / "antismash" / "scaffold_1.region001.gbk").write_text(gbk_text, encoding="utf-8")
    (sample / "genome.gbk").write_text(gbk_text, encoding="utf-8")
    return SimpleNamespace(sample=sample.resolve(), bigscape=fake_bigscape, corefinder=corefinder_calls)


class TestConsolidationKeepsOutOfTheBigscapeAndCorefinderOutputs:
    """T105: consolidation stages and runs BiG-SCAPE and runs CoreFinder under consolidated/,
    never in <sample>/bigscape/ or <sample>/corefinder/ (the bigscape_clustering and
    corefinder_annotation rules' outputs), and reuses a run only when its record matches."""

    SAMPLE = "SAMPLE_T105"

    @pytest.fixture
    def env(self, tmp_path: Path, monkeypatch) -> SimpleNamespace:
        return _consolidation_env(tmp_path, monkeypatch, self.SAMPLE)

    @staticmethod
    def _consolidate(sample: Path, **kwargs):
        return consolidate_sample(
            sample_dir=sample,
            assembly_path=sample / "genome.gbk",
            run_mibig_blast=False,
            run_corefinder=True,
            **kwargs,
        )

    def test_its_runs_go_under_consolidated_and_no_rule_output_is_created(self, env):
        report = self._consolidate(env.sample)

        rule_outputs = _bgc_mining_rule_outputs()
        assert {"antismash", "bigscape", "corefinder", "mibig_blast"} <= rule_outputs
        assert sorted(p.name for p in env.sample.iterdir()) == ["antismash", "consolidated", "genome.gbk"]
        out = env.sample / "consolidated"
        assert [p.name.endswith("_scaffold_1_scaffold_1.region001.gbk") for p in (out / "predicted_bgcs").glob("*.gbk")] == [True]
        assert (out / "bigscape" / "bigscape.db").is_file()
        assert (out / "corefinder" / "manifest.tsv").is_file()

        bigscape_meta = report.metadata["bigscape"]
        assert bigscape_meta["output_dir"] == str(out / "bigscape")
        assert bigscape_meta["run_label"].startswith("funsuite_candidates_") and bigscape_meta["reused"] is False
        (cmd,) = env.bigscape.calls
        assert (cmd[cmd.index("-i") + 1], cmd[cmd.index("-o") + 1]) == (str(out / "predicted_bgcs"), str(out / "bigscape"))
        # T451 (decision 56): one genome, so no gcf_id; the run compared with the pinned MIBiG set
        assert cmd[cmd.index("--mibig-version") + 1] == "4.0"
        assert report.bgcs[0].gcf_id is None and bigscape_meta["gcf_reported"] is False and bigscape_meta["genomes"] == 1
        assert report.metadata["corefinder"] == {
            "status": "completed",
            "reused": False,
            "reused_from": None,
            "output_dir": str(out / "corefinder"),
            "bgcs_enriched": 1,
        }
        assert "CoreFinder" in report.tools_detected

    def test_a_second_consolidation_reuses_its_own_runs(self, env):
        self._consolidate(env.sample)
        out = env.sample / "consolidated"
        runs = _snapshot(out / "bigscape"), _snapshot(out / "corefinder")

        report = self._consolidate(env.sample)

        assert (len(env.bigscape.calls), len(env.corefinder)) == (1, 1)
        assert (_snapshot(out / "bigscape"), _snapshot(out / "corefinder")) == runs
        assert report.metadata["bigscape"]["reused"] is True
        assert report.metadata["corefinder"]["reused_from"] == str(out / "corefinder")
        assert report.metadata["corefinder"]["bgcs_enriched"] == 1

    def test_the_rule_outputs_are_left_alone_and_a_run_of_other_files_is_not_reused(self, env, caplog):
        """A `funsuite bigscape` / `funsuite corefinder results/<sample>` run (what the rules
        run) in the rules' outputs: consolidation neither changes nor reuses them."""
        from funsuite_bgc_np.bigscape import run_bigscape
        from funsuite_bgc_np.corefinder import annotate_with_corefinder

        run_bigscape(env.sample, env.sample / "bigscape")
        annotate_with_corefinder(env.sample, output_dir=env.sample.parent)
        rule_runs = _snapshot(env.sample / "bigscape"), _snapshot(env.sample / "corefinder")
        assert (len(env.bigscape.calls), len(env.corefinder)) == (1, 1)

        with caplog.at_level("WARNING", logger="funsuite_bgc_np.consolidation.etl"):
            report = self._consolidate(env.sample)

        assert (_snapshot(env.sample / "bigscape"), _snapshot(env.sample / "corefinder")) == rule_runs
        assert (len(env.bigscape.calls), len(env.corefinder)) == (2, 2)  # its own runs
        out = env.sample / "consolidated"
        assert report.metadata["bigscape"]["output_dir"] == str(out / "bigscape")
        assert (report.metadata["corefinder"]["reused"], report.metadata["corefinder"]["output_dir"]) == (
            False,
            str(out / "corefinder"),
        )
        assert (
            f"Not reusing the CoreFinder run in {env.sample / 'corefinder'}: its run differs in inputs "
            "(it read 1 GenBank file(s), 0 of them identical to the 1 read here)"
        ) in caplog.text

    def test_a_rule_run_written_before_t105_is_not_reused(self, env, caplog):
        """The pre-T105 layout: a completed run in <sample>/corefinder/ with no run record."""
        from funsuite_bgc_np.corefinder import annotate_with_corefinder

        annotate_with_corefinder(env.sample, output_dir=env.sample.parent)
        summary = env.sample / "corefinder" / f"{self.SAMPLE}_corefinder_summary.json"
        legacy = json.loads(summary.read_text(encoding="utf-8"))
        del legacy["run"]
        summary.write_text(json.dumps(legacy), encoding="utf-8")
        before = _snapshot(env.sample / "corefinder")

        with caplog.at_level("WARNING", logger="funsuite_bgc_np.consolidation.etl"):
            report = self._consolidate(env.sample, skip_bigscape=True)

        assert "it records no run (written by an earlier version)" in caplog.text
        assert report.metadata["corefinder"]["reused"] is False and len(env.corefinder) == 2
        assert _snapshot(env.sample / "corefinder") == before

    def test_a_rule_run_of_the_same_clusters_is_reused_and_only_read(self, env):
        """Only a run that records the very cluster files consolidation would give CoreFinder
        (name and SHA-256) and the same revisions stands for its own run."""
        from funsuite_bgc_np.corefinder import annotate_with_corefinder

        first = self._consolidate(env.sample, skip_bigscape=True)
        out = env.sample / "consolidated"
        # `funsuite corefinder` over those very cluster files, into the sample's corefinder/
        annotate_with_corefinder(out / "clusters", output_dir=env.sample, sample_name=self.SAMPLE)
        shutil.rmtree(out / "corefinder")
        before = _snapshot(env.sample / "corefinder")
        calls = len(env.corefinder)

        report = ConsolidatedSampleReport.model_validate_json(
            (out / "fungi_bgc_consolidated.json").read_text(encoding="utf-8")
        )
        records = SeqIO.to_dict(SeqIO.parse(str(env.sample / "genome.gbk"), "genbank"))
        ConsolidationEngine().run_and_integrate_corefinder(report, records, env.sample, out, self.SAMPLE)

        assert len(env.corefinder) == calls and _snapshot(env.sample / "corefinder") == before
        assert not (out / "corefinder").exists()
        assert report.metadata["corefinder"] == {
            "status": "completed",
            "reused": True,
            "reused_from": str(env.sample / "corefinder"),
            "output_dir": str(env.sample / "corefinder"),
            "bgcs_enriched": first.metadata["corefinder"]["bgcs_enriched"],
        }


# ------------------------------------------------------------------------------
# T153: each stage of a consolidation is a tool of the reporter while it runs
# ------------------------------------------------------------------------------


class _StageRecorder(PipelineReporter):
    """A reporter that also lists the ``start_tool`` / ``complete_tool`` calls it receives."""

    def __init__(self, root: Path) -> None:
        super().__init__(root)
        self.events: list[tuple[str, int, int, str]] = []

    def start_tool(self, step, tool, tool_count, name):
        self.events.append(("start", tool, tool_count, name))
        return super().start_tool(step, tool, tool_count, name)

    def complete_tool(self, step, tool, tool_count, name, details=None):
        self.events.append(("complete", tool, tool_count, name))
        super().complete_tool(step, tool, tool_count, name, details=details)


class TestConsolidationReportsItsStages:
    """T153: the MIBiG search, BiG-SCAPE, the consensus merge and CoreFinder are started and completed
    on the reporter as they run, so the web job's cards turn running and completed with their own
    stage, not all at the end of BGC Mining. A stage that does not run, or that fails, is never completed."""

    SAMPLE = "SAMPLE_T153"
    MIBIG = "MIBiG DIAMOND search (KnownClusterBlast scoring)"
    BIGSCAPE = "BiG-SCAPE Clustering"
    MERGE = "FunSuite consensus merge"
    COREFINDER = "CoreFinder"

    @pytest.fixture
    def env(self, tmp_path: Path, monkeypatch) -> SimpleNamespace:
        env = _consolidation_env(tmp_path, monkeypatch, self.SAMPLE)
        env.searched = []

        def mibig(raw_bgcs, **kwargs):
            env.searched.append(len(raw_bgcs))
            return len(raw_bgcs)

        monkeypatch.setattr("funsuite_bgc_np.consolidation.etl.annotate_raw_bgcs_with_mibig", mibig)
        env.reporter = _StageRecorder(tmp_path / "logs")
        # With a reporter and a log the upstream CoreFinder command runs through reporter.run_command,
        # not corefinder.run_process: the same stub stands in for it.
        stub = _corefinder_stub(env.corefinder)
        monkeypatch.setattr(env.reporter, "run_command", lambda command, **kwargs: stub(command))
        return env

    def _consolidate(self, env, **kwargs):
        return consolidate_sample(
            sample_dir=env.sample,
            assembly_path=env.sample / "genome.gbk",
            reporter=env.reporter,
            **kwargs,
        )

    def test_every_stage_that_runs_is_started_then_completed_in_the_order_it_runs(self, env):
        report = self._consolidate(env, run_corefinder=True)
        assert report.metadata["corefinder"]["status"] == "completed"
        assert env.searched == [1]
        assert env.reporter.events == [
            ("start", 1, 4, self.MIBIG),
            ("complete", 1, 4, self.MIBIG),
            ("start", 2, 4, self.BIGSCAPE),
            ("complete", 2, 4, self.BIGSCAPE),
            ("start", 3, 4, self.MERGE),
            ("complete", 3, 4, self.MERGE),
            ("start", 4, 4, self.COREFINDER),
            ("complete", 4, 4, self.COREFINDER),
        ]

    def test_the_numbers_continue_after_the_tools_the_caller_already_ran(self, env):
        """T168: `discover_bgcs` passes how many mining tools it ran, so a `funsuite bgc-mining` run prints
        `Tool 1/1: ANTISMASH` and then `Tool 2/5: MIBiG...` instead of starting again at 1; the stage logs
        are numbered the same way. The reporter is asked for nothing new: only the numbers change."""
        self._consolidate(env, run_corefinder=True, tools_before=1)
        assert env.reporter.events == [
            ("start", 2, 5, self.MIBIG),
            ("complete", 2, 5, self.MIBIG),
            ("start", 3, 5, self.BIGSCAPE),
            ("complete", 3, 5, self.BIGSCAPE),
            ("start", 4, 5, self.MERGE),
            ("complete", 4, 5, self.MERGE),
            ("start", 5, 5, self.COREFINDER),
            ("complete", 5, 5, self.COREFINDER),
        ]
        bgc_mining = env.reporter.run_dir / "bgc_mining"
        assert sorted(f.name for f in bgc_mining.glob("tool_*.log")) == [
            "tool_02_mibig_diamond_search_knownclusterblast_scoring.log",
            "tool_03_big-scape_clustering.log",
            "tool_04_funsuite_consensus_merge.log",
            "tool_05_corefinder.log",
        ]

    def test_without_tools_before_a_consolidation_numbers_its_own_stages_from_one(self, env):
        """`funsuite consolidate` and the Snakemake rule (which calls it) pass nothing: unchanged numbers."""
        self._consolidate(env, skip_bigscape=True, skip_mibig_blast=True)
        assert env.reporter.events == [("start", 1, 1, self.MERGE), ("complete", 1, 1, self.MERGE)]

    def test_tools_before_is_a_keyword_of_the_caller_not_a_number_below_zero(self, env):
        from funsuite_bgc_np.consolidation.etl import ConsolidationStages

        with pytest.raises(ValueError, match="tools_before must be 0 or more"):
            ConsolidationStages(env.reporter, [], tools_before=-1)

    def test_corefinder_is_one_tool_not_two(self, env):
        """`annotate_with_corefinder` starts a "CoreFinder (<sample>)" tool of its own when it is given no
        log; consolidation gives it the stage's, so the card is started and ended once."""
        self._consolidate(env, run_corefinder=True, skip_bigscape=True, skip_mibig_blast=True)
        assert [name for kind, _, _, name in env.reporter.events if kind == "start"] == [self.MERGE, self.COREFINDER]
        assert (env.sample / "consolidated" / "corefinder" / f"{self.SAMPLE}_corefinder_summary.json").is_file()
        bgc_mining = env.reporter.run_dir / "bgc_mining"
        assert sorted(f.name for f in bgc_mining.glob("tool_*.log")) == [
            "tool_01_funsuite_consensus_merge.log",
            "tool_02_corefinder.log",
        ]
        assert "CoreFinder: annotated 1 BGC cluster(s)" in (bgc_mining / "tool_02_corefinder.log").read_text()

    def test_a_stage_the_options_skip_is_not_reported(self, env):
        self._consolidate(env, skip_bigscape=True, skip_mibig_blast=True)
        assert env.reporter.events == [("start", 1, 1, self.MERGE), ("complete", 1, 1, self.MERGE)]
        assert env.searched == [] and env.bigscape.calls == []

    def test_a_corefinder_run_that_is_reused_is_not_started(self, env):
        self._consolidate(env, run_corefinder=True, skip_bigscape=True, skip_mibig_blast=True)
        env.reporter.events.clear()
        report = self._consolidate(env, run_corefinder=True, skip_bigscape=True, skip_mibig_blast=True)
        assert report.metadata["corefinder"]["reused"] is True
        assert [name for _, _, _, name in env.reporter.events] == [self.MERGE, self.MERGE]

    def test_a_corefinder_failure_that_is_recorded_is_not_reported_as_completed(self, env, monkeypatch):
        def fails(input_dir, output_dir, **kwargs):
            raise RuntimeError("CoreFinder output x.pkl does not match the upstream contract")

        monkeypatch.setattr("funsuite_bgc_np.corefinder.annotate_with_corefinder", fails)
        report = self._consolidate(env, run_corefinder=True, skip_bigscape=True, skip_mibig_blast=True)
        assert report.metadata["corefinder"]["status"] == "failed"
        assert env.reporter.events == [
            ("start", 1, 2, self.MERGE),
            ("complete", 1, 2, self.MERGE),
            ("start", 2, 2, self.COREFINDER),
        ]

    def test_a_bigscape_failure_is_not_reported_as_completed_and_ends_the_consolidation(self, env, monkeypatch):
        from funsuite_bgc_np import bigscape

        monkeypatch.setattr(
            bigscape, "run_process", lambda *a, **k: SimpleNamespace(returncode=1, stdout="", stderr="boom")
        )
        with pytest.raises(RuntimeError, match="BiG-SCAPE execution failed"):
            self._consolidate(env, skip_mibig_blast=True)
        assert env.reporter.events == [("start", 1, 2, self.BIGSCAPE)]



# ------------------------------------------------------------------------------
# T108: the rule-made CoreFinder output is an annotation, never a candidate BGC
# ------------------------------------------------------------------------------


class TestCorefinderRuleOutputIsNotACandidate:
    """``<sample>/corefinder/`` (the ``corefinder_annotation`` rule's output) labels the genes of the
    antiSMASH regions and locates nothing: it sets gene roles and adds no candidate BGC (T108)."""

    SAMPLE = "SAMPLE_T108"

    @pytest.fixture
    def env(self, tmp_path: Path, monkeypatch) -> SimpleNamespace:
        return _consolidation_env(tmp_path, monkeypatch, self.SAMPLE)

    @staticmethod
    def _run_the_rule(env: SimpleNamespace) -> Path:
        """What the rule runs: ``funsuite corefinder results/<sample>`` (stubbed BGC-Finder)."""
        from funsuite_bgc_np.corefinder import annotate_with_corefinder

        annotate_with_corefinder(env.sample, output_dir=env.sample.parent)
        return env.sample / "corefinder"

    @staticmethod
    def _consolidate(sample: Path, **kwargs):
        return consolidate_sample(
            sample_dir=sample, assembly_path=sample / "genome.gbk", run_mibig_blast=False, **kwargs
        )

    def test_the_shared_names_are_the_directories_of_other_steps_and_consolidation(self):
        from funsuite_bgc_np.base import NON_MINING_RESULT_DIRS

        assert NON_MINING_RESULT_DIRS == {
            "consolidated",
            "predicted_bgcs",
            "bigscape",
            "mibig_blast",
            "corefinder",
            "interproscan",  # a standalone `funsuite interproscan` run (T256): protein annotations, no BGC
            "smips",  # a standalone `funsuite smips` run: SMIPS is no BGC Mining tool since decision 41 (T316)
            "logs",
            "gene_prediction",  # opt-in Gene Prediction (T547): its GenBank is BGC Mining's input when asked, never a mining tool's output
            "bgc_annotate",
            "chemical_structure",
            "chemical_classification",
            "bioactivity_properties",
            # the last three before the five-step renumbering (T252): a tree re-run in place keeps them on disk
            "structures",
            "classification",
            "bioactivity",
        }
        # every directory the BGC Mining annotation rules write is one of them, the mining rules' are not
        rules = _bgc_mining_rule_outputs()
        assert {"corefinder", "mibig_blast", "bigscape"} <= NON_MINING_RESULT_DIRS
        assert not ({"antismash", "fbgm", "funbgcex", "icsbgc", "cassis", "starfish"} & NON_MINING_RESULT_DIRS)
        # decision 41 (T316): SMIPS and InterProScan are no BGC Mining tools; a standalone run's directory is never read
        assert {"smips", "interproscan"} <= NON_MINING_RESULT_DIRS
        assert {"antismash", "corefinder", "bigscape", "mibig_blast"} <= rules

    def test_extract_predictions_does_not_read_the_rule_output(self, env):
        rule_dir = self._run_the_rule(env)
        known = {"scaffold_1"}

        raw_bgcs, _captains, tools = ConsolidationEngine().extract_predictions(env.sample, self.SAMPLE, known)

        assert [(b.tool_name, b.original_id) for b in raw_bgcs] == [("antiSMASH_8", "scaffold_1.region001")]
        assert "CoreFinder" not in tools
        assert all(b.has_span for b in raw_bgcs)
        # its records are spanless annotations, read only through the explicit path
        records = CoreFinderParser().parse(rule_dir, self.SAMPLE, known_scaffolds=known)
        assert [(r.start, r.end, r.has_span) for r in records] == [(0, 0, False)]
        annotations = ConsolidationEngine().extract_corefinder_annotations(env.sample, self.SAMPLE, known)
        assert [(r.tool_name, r.original_id) for r in annotations] == [("CoreFinder", "scaffold_1_region001")]

    def test_the_same_candidates_with_and_without_the_rule_output_and_only_gene_roles_differ(self, env):
        self._run_the_rule(env)
        with_rule = self._consolidate(env.sample, skip_bigscape=True)
        shutil.rmtree(env.sample / "corefinder")
        shutil.rmtree(env.sample / "consolidated")
        without_rule = self._consolidate(env.sample, skip_bigscape=True)

        def candidates(report: ConsolidatedSampleReport):
            return [
                (b.consolidated_id, b.scaffold, b.max_start, b.max_end, sorted(e.tool_name for e in b.tool_predictions))
                for b in report.bgcs
            ]

        assert candidates(with_rule) == candidates(without_rule) == [("BGC_001_scaffold_1", "scaffold_1", 1, 1000, ["antiSMASH_8"])]
        assert with_rule.metadata["total_raw_predictions"] == without_rule.metadata["total_raw_predictions"] == 1
        # no CoreFinder evidence on the BGC, only on the gene whose role BGC-Finder labelled
        assert all(e.tool_name != "CoreFinder" for e in with_rule.bgcs[0].tool_predictions)
        gene_a = next(g for g in with_rule.bgcs[0].genes if g.locus_tag == "GENE_A")
        assert (gene_a.is_core, gene_a.function) == (True, "biosynthetic")
        assert "CoreFinder" in {o.tool_name for o in gene_a.origins}
        assert "CoreFinder" in with_rule.tools_detected
        gene_a_without = next(g for g in without_rule.bgcs[0].genes if g.locus_tag == "GENE_A")
        assert not any(o.tool_name == "CoreFinder" for o in gene_a_without.origins)
        assert "CoreFinder" not in without_rule.tools_detected

    def test_no_corefinder_record_is_staged_for_bigscape_or_searched_against_mibig(self, env, monkeypatch):
        """Before T108 the record became ``predicted_bgcs/CoreFinder_scaffold_1_..._region001.gbk``
        sliced from ``[0:0]`` and its genes were MIBiG query proteins."""
        from funsuite_bgc_np.consolidation import etl

        self._run_the_rule(env)
        searched: list[list[tuple[str, str]]] = []

        def spy(raw_bgcs, **_kwargs):
            searched.append([(b.tool_name, b.original_id) for b in raw_bgcs])
            return 0

        monkeypatch.setattr(etl, "annotate_raw_bgcs_with_mibig", spy)
        report = consolidate_sample(sample_dir=env.sample, assembly_path=env.sample / "genome.gbk")

        assert searched == [[("antiSMASH_8", "scaffold_1.region001")]]
        staged = sorted(p.name for p in (env.sample / "consolidated" / "predicted_bgcs").glob("*.gbk"))
        assert len(staged) == 1 and staged[0].startswith("antiSMASH_8_") and not any("CoreFinder" in n for n in staged)
        (cmd,) = env.bigscape.calls
        assert not any("CoreFinder" in n for n in {p.name for p in Path(cmd[cmd.index("-i") + 1]).rglob("*.gbk")})
        assert report.metadata["bigscape"]["records_staged"] == 1
        assert report.metadata["total_raw_predictions"] == 1

    def test_a_rule_output_made_from_other_region_files_is_stale_and_not_read(self, env, caplog):
        rule_dir = self._run_the_rule(env)
        region = env.sample / "antismash" / "scaffold_1.region001.gbk"
        region.write_text(region.read_text(encoding="utf-8").replace("GENE_B", "GENE_C"), encoding="utf-8")
        before = _snapshot(rule_dir)

        with caplog.at_level("WARNING", logger="funsuite_bgc_np.consolidation.etl"):
            report = self._consolidate(env.sample, skip_bigscape=True)

        assert (
            f"Not reading the CoreFinder annotation in {rule_dir}: its run differs in inputs "
            "(it read 1 GenBank file(s), 0 of them identical to the 1 read here)"
        ) in caplog.text
        gene_a = next(g for g in report.bgcs[0].genes if g.locus_tag == "GENE_A")
        assert gene_a.is_core is False and "CoreFinder" not in report.tools_detected
        assert _snapshot(rule_dir) == before  # only read, never changed

    def test_a_rule_output_written_before_t105_records_no_run_and_is_not_read(self, env, caplog):
        rule_dir = self._run_the_rule(env)
        summary = rule_dir / f"{self.SAMPLE}_corefinder_summary.json"
        legacy = json.loads(summary.read_text(encoding="utf-8"))
        del legacy["run"]
        summary.write_text(json.dumps(legacy), encoding="utf-8")

        with caplog.at_level("WARNING", logger="funsuite_bgc_np.consolidation.etl"):
            report = self._consolidate(env.sample, skip_bigscape=True)

        assert "it records no run (written by an earlier version)" in caplog.text
        assert "CoreFinder" not in report.tools_detected

    def test_a_rule_output_whose_regions_are_gone_is_stale(self, env, caplog):
        rule_dir = self._run_the_rule(env)
        (env.sample / "antismash" / "scaffold_1.region001.gbk").unlink()
        (env.sample / "antismash" / "scaffold_1.gbk").write_text(_region_gbk_text(), encoding="utf-8")  # not a region file

        with caplog.at_level("WARNING", logger="funsuite_bgc_np.consolidation.etl"):
            records = ConsolidationEngine().extract_corefinder_annotations(env.sample, self.SAMPLE, {"scaffold_1"})

        assert records == []
        assert f"Not reading the CoreFinder annotation in {rule_dir}: " in caplog.text

    def test_a_prediction_without_a_span_is_never_a_candidate(self, env, monkeypatch, caplog):
        """A candidate parser that reports 0..0 does not get its record searched, staged or merged."""
        from funsuite_bgc_np.consolidation import etl

        class SpanlessParser(BaseParser):
            tool_name = "Spanless"

            def can_parse(self, tool_dir):
                return True

            def parse(self, tool_dir, sample_name, known_scaffolds=None):
                return [
                    RawBGC(tool_name="Spanless", original_id="x1", scaffold="scaffold_1", start=0, end=0, raw_class="NRPS")
                ]

        (env.sample / "spanless").mkdir()
        engine = ConsolidationEngine()
        engine.parsers = [AntiSMASHParser(), SpanlessParser()]
        searched: list[list[str]] = []
        monkeypatch.setattr(
            etl, "annotate_raw_bgcs_with_mibig", lambda raw_bgcs, **_: searched.append([b.tool_name for b in raw_bgcs]) or 0
        )

        with caplog.at_level("WARNING", logger="funsuite_bgc_np.consolidation.etl"):
            report = engine.consolidate_sample(env.sample, assembly_path=env.sample / "genome.gbk", skip_bigscape=True)

        assert searched == [["antiSMASH_8"]]
        assert "1 prediction(s) carry no span and are not candidate BGCs" in caplog.text and "Spanless:x1" in caplog.text
        assert report.total_consolidated_bgcs == 1 and report.metadata["total_raw_predictions"] == 1


class TestRecordsWithoutASpan:
    @pytest.mark.parametrize(
        ("start", "end", "placed"), [(1, 1, True), (100, 900, True), (0, 0, False), (0, 50, False), (-5, 50, False), (90, 10, False)]
    )
    def test_has_span(self, start, end, placed):
        bgc = RawBGC(tool_name="T", original_id="x", scaffold="s", start=start, end=end, raw_class="NRPS")
        assert bgc.has_span is placed

    def test_the_merger_takes_annotations_as_gene_roles_only(self):
        gene_map_record = SeqRecord(Seq("a" * 2000), id="s1", name="s1")
        gene_map_record.annotations["molecule_type"] = "DNA"
        gene_map_record.features = [
            SeqFeature(FeatureLocation(99, 400, strand=1), type="CDS", qualifiers={"locus_tag": ["G1"]}),
            SeqFeature(FeatureLocation(499, 800, strand=1), type="CDS", qualifiers={"locus_tag": ["G2"]}),
        ]
        placed = RawBGC(tool_name="antiSMASH_8", original_id="r1", scaffold="s1", start=1, end=1000, raw_class="NRPS")
        annotation = RawBGC(
            tool_name="CoreFinder",
            original_id="r1_region",
            scaffold="s1",
            start=0,
            end=0,
            raw_class="NRP",
            gene_annotations={"G1": {"is_core": True, "is_tailoring": False, "function": "biosynthetic"}},
        )

        merged = ConsensusMerger().merge([placed], gene_map_record, annotations=[annotation])

        assert len(merged) == 1
        assert [e.tool_name for e in merged[0].tool_predictions] == ["antiSMASH_8"]
        assert merged[0].consensus_tier == "single_evidence"
        g1 = next(g for g in merged[0].genes if g.locus_tag == "G1")
        assert (g1.is_core, [o.tool_name for o in g1.origins]) == (True, ["CoreFinder"])
        # annotations alone never make a BGC
        assert ConsensusMerger().merge([], gene_map_record, annotations=[annotation]) == []


# ------------------------------------------------------------------------------
# T358: one rule writes the gene kind, whichever way CoreFinder's labels reach the gene
# ------------------------------------------------------------------------------


class TestCoreFinderGeneKindsReachTheGeneFunction:
    """The merger (CoreFinder's summary read from ``corefinder/``) and ``--run-corefinder`` write ``function`` alike."""

    @pytest.mark.parametrize(
        ("before", "label", "after"),
        [
            # (function, is_core) before; the label's (is_core, is_tailoring, kind); (is_core, function) after
            (("other", False), (True, False, "biosynthetic"), (True, "biosynthetic")),
            (("regulatory", False), (True, False, "biosynthetic"), (True, "biosynthetic")),
            (("other", False), (False, True, "biosynthetic-additional"), (False, "biosynthetic-additional")),
            (("regulatory", False), (False, True, "biosynthetic-additional"), (False, "biosynthetic-additional")),
            (("biosynthetic", True), (False, True, "biosynthetic-additional"), (True, "biosynthetic")),
            (("biosynthetic", True), (False, False, "transport"), (True, "biosynthetic")),
            (("other", False), (False, False, "transport"), (False, "transport")),
            (("biosynthetic-additional", False), (False, False, "regulatory"), (False, "regulatory")),
            (("transport", False), (False, False, "other"), (False, "transport")),
            (("transport", False), (False, False, "resistance"), (False, "transport")),
            (("other", False), (False, False, None), (False, "other")),
            (("other", False), (False, False, ""), (False, "other")),
        ],
    )
    def test_the_rule(self, before, label, after):
        function, is_core = before
        label_is_core, label_is_tailoring, kind = label
        assert (
            gene_kind_after_label(
                function, is_core, label_is_core=label_is_core, label_is_tailoring=label_is_tailoring, label_kind=kind
            )
            == after
        )

    #: antiSMASH's ``gene_kind`` of the region's genes, read first.
    ANTISMASH_KINDS = {"G1": "biosynthetic", "G5": "regulatory", "G6": "transport", "G7": "biosynthetic-additional"}
    #: CoreFinder's ``gene_function`` of every gene, read after antiSMASH's.
    COREFINDER_KINDS = {
        "G1": "biosynthetic-additional",
        "G2": "biosynthetic",
        "G3": "biosynthetic-additional",
        "G4": "transport",
        "G5": "biosynthetic-additional",
        "G6": "other",
        "G7": "regulatory",
        "G8": "other",
        "G9": "regulatory",
    }
    #: (is_core, function) of each gene once both are read.
    EXPECTED = {
        "G1": (True, "biosynthetic"),  # a core gene stays core against CoreFinder's tailoring call
        "G2": (True, "biosynthetic"),
        "G3": (False, "biosynthetic-additional"),
        "G4": (False, "transport"),
        "G5": (False, "biosynthetic-additional"),  # CoreFinder's tailoring call replaces antiSMASH's regulatory
        "G6": (False, "transport"),  # CoreFinder's "other" replaces nothing
        "G7": (False, "regulatory"),  # the later kind replaces antiSMASH's tailoring
        "G8": (False, "other"),
        "G9": (False, "regulatory"),
    }

    def _record(self) -> SeqRecord:
        record = SeqRecord(Seq("a" * 3000), id="s1", name="s1")
        record.annotations["molecule_type"] = "DNA"
        record.features = [
            SeqFeature(FeatureLocation(300 * i, 300 * i + 240, strand=1), type="CDS", qualifiers={"locus_tag": [f"G{i + 1}"]})
            for i in range(9)
        ]
        return record

    def _antismash(self) -> RawBGC:
        return RawBGC(
            tool_name="antiSMASH_8",
            original_id="r1",
            scaffold="s1",
            start=1,
            end=2700,
            raw_class="NRPS",
            core_genes=["G1"],
            all_genes=[f"G{i}" for i in range(1, 10)],
            gene_annotations={
                locus: {"is_core": kind == "biosynthetic", "is_tailoring": kind == "biosynthetic-additional", "function": kind}
                for locus, kind in self.ANTISMASH_KINDS.items()
            },
        )

    def _summary(self, directory: Path) -> Path:
        genes = [
            {"locus_tag": locus, "gene_function": kind, "is_core": kind == "biosynthetic", "is_tailoring": kind == "biosynthetic-additional"}
            for locus, kind in self.COREFINDER_KINDS.items()
        ]
        summary = {
            "sample": "s1",
            "method": "upstream:bgc-finder@0123456789ab",
            "regions": {
                "r1": {
                    "product": "NRP",
                    "core_genes": [g["locus_tag"] for g in genes if g["is_core"]],
                    "tailoring_genes": [g["locus_tag"] for g in genes if g["is_tailoring"]],
                    "genes": genes,
                }
            },
        }
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / "s1_corefinder_summary.json"
        path.write_text(json.dumps(summary), encoding="utf-8")
        return path

    @staticmethod
    def _kinds(bgc: ConsolidatedBGC) -> dict[str, tuple[bool, str]]:
        return {g.locus_tag: (g.is_core, g.function) for g in bgc.genes}

    def test_both_routes_write_the_same_gene_kinds(self, tmp_path):
        summary = self._summary(tmp_path / "corefinder")

        # route 1: the corefinder_annotation rule's summary, read by the merger as gene roles
        annotations = CoreFinderParser().parse(tmp_path / "corefinder", "s1", known_scaffolds={"s1"})
        (merged,) = ConsensusMerger().merge([self._antismash()], self._record(), annotations=annotations)

        # route 2: funsuite consolidate --run-corefinder integrates the same summary after the merge
        (bgc,) = ConsensusMerger().merge([self._antismash()], self._record())
        report = ConsolidatedSampleReport(
            sample_id="s1",
            created_at="2026-10-21T00:00:00Z",
            tools_detected=["antiSMASH_8"],
            total_consolidated_bgcs=1,
            tier_summary={bgc.consensus_tier: 1},
            class_summary={bgc.consensus_class: 1},
            bgcs=[bgc],
        )
        assert ConsolidationEngine().integrate_corefinder_results(report, summary) == 1

        assert self._kinds(merged) == self.EXPECTED
        assert self._kinds(report.bgcs[0]) == self.EXPECTED

        # route 2 keeps what it recorded besides the kind: is_tailoring for each tailoring call, the labels as given
        genes = {g.locus_tag: g for g in report.bgcs[0].genes}
        assert sorted(lt for lt, g in genes.items() if g.is_tailoring) == ["G1", "G3", "G5"]
        assert {lt: g.annotations.get("corefinder_function") for lt, g in genes.items()} == self.COREFINDER_KINDS
        assert genes["G1"].annotations["corefinder_role"] == "biosynthetic-additional"
        assert "corefinder_role" not in genes["G4"].annotations

        # and the GFF3 export writes the same kind
        write_consolidated_gff3(report, tmp_path / "out.gff3")
        written = {
            attrs["locus_tag"]: attrs["function"]
            for line in (tmp_path / "out.gff3").read_text(encoding="utf-8").splitlines()
            if "\tgene\t" in line
            for attrs in [dict(field.split("=", 1) for field in line.split("\t")[8].split(";"))]
        }
        assert written == {lt: kind for lt, (_core, kind) in self.EXPECTED.items()}

    def test_a_gene_corefinder_does_not_name_keeps_its_kind(self, tmp_path):
        summary = self._summary(tmp_path / "corefinder")
        (bgc,) = ConsensusMerger().merge([self._antismash()], self._record())
        report = ConsolidatedSampleReport(
            sample_id="s1",
            created_at="2026-10-21T00:00:00Z",
            tools_detected=["antiSMASH_8"],
            total_consolidated_bgcs=1,
            tier_summary={bgc.consensus_tier: 1},
            class_summary={bgc.consensus_class: 1},
            bgcs=[bgc],
        )
        data = json.loads(summary.read_text(encoding="utf-8"))
        region = data["regions"]["r1"]
        region["genes"] = [g for g in region["genes"] if g["locus_tag"] not in {"G5", "G6", "G7"}]
        region["tailoring_genes"] = [lt for lt in region["tailoring_genes"] if lt != "G5"]
        ConsolidationEngine().integrate_corefinder_results(report, data)
        kinds = self._kinds(report.bgcs[0])
        assert {lt: kinds[lt] for lt in ("G5", "G6", "G7")} == {
            "G5": (False, "regulatory"),
            "G6": (False, "transport"),
            "G7": (False, "biosynthetic-additional"),
        }
        assert all(not report.bgcs[0].genes[i].annotations for i in (4, 5, 6))


# ------------------------------------------------------------------------------
# T108: clusters/ and clusters_excluded/ hold exactly the last export, and name their BGC
# ------------------------------------------------------------------------------


def _slice_assembly(scaffold: str = "scaffold_1", length: int = 3000) -> dict[str, SeqRecord]:
    """A scaffold with one CDS (declared translation) in each of three 1000-bp windows."""
    rec = SeqRecord(Seq("a" * length), id=scaffold, name=scaffold)
    rec.annotations["molecule_type"] = "DNA"
    rec.features = [
        SeqFeature(
            FeatureLocation(100 + 1000 * i, 400 + 1000 * i, strand=1),
            type="CDS",
            qualifiers={"locus_tag": [f"{scaffold}_G{i}"], "translation": ["M" * 99]},
        )
        for i in range(3)
    ]
    return {scaffold: rec}


def _slice_bgc(number: int, scaffold: str = "scaffold_1", start: int = 1, end: int = 1000) -> ConsolidatedBGC:
    return ConsolidatedBGC(
        consolidated_id=f"BGC_{number:03d}_{scaffold}",
        scaffold=scaffold,
        consensus_class="PKS",
        consensus_tier="Medium",
        max_start=start,
        max_end=end,
        mobilome=MobilomeContext(),
    )


class TestClusterDirectoriesHoldTheLastExport:
    THREE = [_slice_bgc(1, start=1, end=1000), _slice_bgc(2, start=1001, end=2000), _slice_bgc(3, start=2001, end=3000)]

    def test_a_second_export_with_fewer_bgcs_leaves_exactly_its_files(self, tmp_path):
        export_cluster_genbanks(_slice_assembly(), self.THREE, tmp_path)
        assert sorted(p.name for p in (tmp_path / "clusters").glob("*.gbk")) == [
            "BGC_001_scaffold_1.gbk",
            "BGC_002_scaffold_1.gbk",
            "BGC_003_scaffold_1.gbk",
        ]

        # BGC_003 is gone and BGC_002 now sits elsewhere: renumbered ids, as on every run
        second = export_cluster_genbanks(
            _slice_assembly(), [_slice_bgc(1, start=1, end=1000), _slice_bgc(2, start=2001, end=3000)], tmp_path
        )

        assert sorted(p.name for p in (tmp_path / "clusters").glob("*.gbk")) == [
            "BGC_001_scaffold_1.gbk",
            "BGC_002_scaffold_1.gbk",
        ]
        assert sorted(p.name for p in second.usable) == ["BGC_001_scaffold_1.gbk", "BGC_002_scaffold_1.gbk"]
        moved = SeqIO.read(str(tmp_path / "clusters" / "BGC_002_scaffold_1.gbk"), "genbank")
        assert "scaffold_1:2001-3000" in moved.description

    def test_clusters_excluded_is_cleared_too(self, tmp_path):
        first = export_cluster_genbanks({}, [_slice_bgc(1, scaffold="absent")], tmp_path)
        assert [p.name for p in first.excluded] == ["BGC_001_absent.gbk"]
        assert (tmp_path / "clusters_excluded" / "BGC_001_absent.gbk").is_file()

        second = export_cluster_genbanks(_slice_assembly(), [_slice_bgc(1)], tmp_path)

        assert second.excluded == {}
        assert list((tmp_path / "clusters_excluded").glob("*.gbk")) == []
        assert [p.name for p in (tmp_path / "clusters").glob("*.gbk")] == ["BGC_001_scaffold_1.gbk"]

    def test_only_gbk_files_directly_in_those_two_directories_are_removed(self, tmp_path):
        clusters, excluded = tmp_path / "clusters", tmp_path / "clusters_excluded"
        (clusters / "nested").mkdir(parents=True)
        excluded.mkdir()
        keep = {
            clusters / "notes.txt": "kept",
            clusters / "nested" / "BGC_009_x.gbk": "kept",
            tmp_path / "BGC_001_scaffold_1.gbk": "kept",  # beside clusters/, not in it
            tmp_path / "user.gbk": "kept",
            excluded / "readme.md": "kept",
        }
        for path, text in keep.items():
            path.write_text(text, encoding="utf-8")
        for stale in (clusters / "BGC_014_scaffold_1.gbk", excluded / "BGC_015_scaffold_1.gbk"):
            stale.write_text("stale", encoding="utf-8")

        export_cluster_genbanks(_slice_assembly(), [_slice_bgc(1)], tmp_path)

        assert all(path.read_text(encoding="utf-8") == "kept" for path in keep)
        assert not (clusters / "BGC_014_scaffold_1.gbk").exists()
        assert not (excluded / "BGC_015_scaffold_1.gbk").exists()

    def test_the_clusters_directory_name_is_the_constant_the_writer_and_chemical_classification_share(self, tmp_path):
        from funsuite_bgc_np.chemical_classification import CLUSTER_SLICES_DIR

        assert (genome_io.CLUSTERS_DIR, genome_io.CLUSTERS_EXCLUDED_DIR) == ("clusters", "clusters_excluded")
        assert CLUSTER_SLICES_DIR == Path("consolidated") / genome_io.CLUSTERS_DIR
        export_cluster_genbanks(_slice_assembly(), [_slice_bgc(1)], tmp_path / "consolidated")
        assert (tmp_path / CLUSTER_SLICES_DIR / "BGC_001_scaffold_1.gbk").is_file()


class TestClusterSliceSaysWhichBgcItIs:
    """``cluster_slice_mismatch`` reads back what ``export_cluster_genbanks`` wrote (T108)."""

    @pytest.mark.filterwarnings("ignore::Bio.BiopythonWarning")  # Biopython says a 90-character id is too long
    @pytest.mark.parametrize(
        "scaffold",
        ["scaffold_1", "NC_007199.1", "Very_Long_Scaffold_Name_With_Many_Characters_And_Underscores_0123456789_v2.1"],
    )
    def test_the_written_file_matches_its_own_bgc_and_no_other(self, tmp_path, scaffold):
        bgc = _slice_bgc(12, scaffold=scaffold, start=1001, end=2000)
        export = export_cluster_genbanks(_slice_assembly(scaffold), [bgc], tmp_path)
        (written,) = export.usable
        assert written.stem == bgc.consolidated_id

        assert genome_io.cluster_slice_mismatch(written, bgc.consolidated_id, scaffold, 1001, 2000) is None
        assert "BGC_013" in genome_io.cluster_slice_mismatch(written, "BGC_013_" + scaffold, scaffold, 1001, 2000)
        assert "on scaffold_2:1001-2000" in genome_io.cluster_slice_mismatch(
            written, bgc.consolidated_id, "scaffold_2", 1001, 2000
        )
        reason = genome_io.cluster_slice_mismatch(written, bgc.consolidated_id, scaffold, 1001, 2500)
        assert f"its DEFINITION says {bgc.consolidated_id} on {scaffold}:1001-2000, this BGC is " in reason
        assert reason.endswith(f"on {scaffold}:1001-2500")

    def test_a_file_that_does_not_name_its_bgc_or_cannot_be_read_is_refused(self, tmp_path):
        other = tmp_path / "other.gbk"
        other.write_text("LOCUS       x   4 bp DNA UNK 01-JAN-1980\nDEFINITION  Aspergillus region.\nORIGIN\n//\n")
        assert "does not say which BGC it was cut for" in genome_io.cluster_slice_mismatch(other, "BGC_001_s", "s", 1, 4)
        bare = tmp_path / "bare.gbk"
        bare.write_text("LOCUS x\n", encoding="utf-8")
        assert genome_io.cluster_slice_mismatch(bare, "BGC_001_s", "s", 1, 4) == (
            "it has no DEFINITION saying which BGC it was cut for"
        )
        assert genome_io.cluster_slice_mismatch(tmp_path / "missing.gbk", "b", "s", 1, 4).startswith("it cannot be read")


# ------------------------------------------------------------------------------
# CASSIS: outputs of the upstream cassis.pl driver (T33)
# ------------------------------------------------------------------------------

# Header lines exactly as cassis.pl (clone aacb854) writes them: Text::CSV quotes the
# prediction header fields that contain a space (line 1722); the other tables are plain TAB.
CASSIS_PREDICTIONS_HEADER_LINE = (
    '"# motif"\t"motif score"\t"first promoter"\t"last promoter"\t"first gene"\t"last gene"\tlength\n'
)
CASSIS_PROMOTER_HEADER_LINE = "#\tpromoter\tstart\tend\tlength\tcontig\n"  # line 623
CASSIS_FIMO_HEADER_LINE = "#\tpromoter\tbinding sites\tlowest p-value\tcontig\n"  # line 1643
CASSIS_SITAR_HEADER_LINE = "#\tpromoter\tbinding sites\thighest score\tcontig\n"  # line 1644


def _tsv(*rows: tuple) -> str:
    return "".join("\t".join(str(cell) for cell in row) + "\n" for row in rows)


def _cassis_tool_dir(
    tmp_path: Path,
    *,
    annotation: str,
    promoters: str,
    predictions: str,
    anchor: str = "G3",
    result_dirs: dict[str, dict[str, str | None]] | None = None,
    manifest: dict | None = None,
) -> Path:
    """Write a cassis.pl-shaped tool directory: annotation, PROMOTERS/, <anchor>/CLUSTER/."""
    tool_dir = tmp_path / "cassis"
    (tool_dir / "PROMOTERS").mkdir(parents=True)
    (tool_dir / "annotation.tsv").write_text("# gene\tcontig\tstart\tstop\tstrand\n" + annotation)
    (tool_dir / "PROMOTERS" / "all_promoter_positions.csv").write_text(
        CASSIS_PROMOTER_HEADER_LINE + promoters
    )
    cluster = tool_dir / anchor / "CLUSTER"
    cluster.mkdir(parents=True)
    (cluster / f"{anchor}_all_predictions.csv").write_text(
        CASSIS_PREDICTIONS_HEADER_LINE + predictions
    )
    for name, motif_dirs in (result_dirs or {}).items():
        for motif_dir, binding_sites in motif_dirs.items():
            target = cluster / name / motif_dir
            target.mkdir(parents=True)
            if binding_sites is not None:
                (target / "bs_per_promoter_fimo.csv").write_text(binding_sites)
    if manifest is not None:
        (tool_dir / "sample_cassis_runs.json").write_text(json.dumps(manifest))
    return tool_dir


# Seven genes on two contigs; G2 (minus) and G3 (plus) share one promoter (upstream's
# "special case 9"), so the promoter table has six rows for seven genes.
SYNTHETIC_ANNOTATION = _tsv(
    ("G1", "ctg1", 1001, 2000, "+"),
    ("G2", "ctg1", 3001, 4000, "-"),
    ("G3", "ctg1", 4501, 5500, "+"),
    ("G4", "ctg1", 7001, 8000, "+"),
    ("G5", "ctg1", 9001, 9800, "-"),
    ("G6", "ctg2", 501, 1500, "+"),
    ("G7", "ctg2", 2001, 3000, "+"),
)
SYNTHETIC_PROMOTERS = _tsv(
    (1, "G1", 1, 1051, 1051, "ctg1"),
    (2, "G2+G3", 4001, 4500, 500, "ctg1"),
    (3, "G4", 6001, 7051, 1051, "ctg1"),
    (4, "G5", 9751, 10800, 1050, "ctg1"),
    (5, "G6", 1, 551, 551, "ctg2"),
    (6, "G7", 1501, 2051, 551, "ctg2"),
)
GLIOTOXIN_CLUSTER_GENES = [
    "AFUA_6G09630",
    "AFUA_6G09640",
    "AFUA_6G09650",
    "AFUA_6G09660",
    "AFUA_6G09670",
    "AFUA_6G09680",
    "AFUA_6G09690",
    "AFUA_6G09700",
    "AFUA_6G09710",
    "AFUA_6G09720",
    "AFUA_6G09730",
    "AFUA_6G09740",
    "AFUA_6G09745",
    "AFUA_6G09760",
    "AFUA_6G09770",
    "AFUA_6G09780",
    "AFUA_6G09785",
]


class TestCASSISParser:
    """The cassis.pl output parser, first against the real run in fixtures/cassis (README there)."""

    def test_reads_the_real_gliotoxin_run(self):
        parser = CASSISParser()
        assert parser.can_parse(CASSIS_FIXTURES) is True
        # The per-anchor directory holds a CLUSTER/ tree too but is not the tool directory.
        assert parser.can_parse(CASSIS_FIXTURES / "AFUA_6G09660") is False

        results = parser.parse(CASSIS_FIXTURES, "NC_007199.1", known_scaffolds={"NC_007199.1"})
        assert len(results) == 1
        bgc = results[0]
        assert bgc.tool_name == "CASSIS"
        assert bgc.original_id == "AFUA_6G09660:AFUA_6G09630_to_AFUA_6G09785"
        assert bgc.scaffold == "NC_007199.1"
        # annotation.tsv: AFUA_6G09630 2346513-2348455 (+), AFUA_6G09785 2405447-2406212 (+).
        assert (bgc.start, bgc.end) == (2346513, 2406212)
        assert bgc.end - bgc.start + 1 == 59700
        assert bgc.method == "upstream:cassis@aacb854"
        # CASSIS assigns no product class and its motif score is an E-value, not a confidence.
        assert (bgc.raw_class, bgc.standardized_class, bgc.score) == ("", "Other", None)
        assert bgc.core_genes == ["AFUA_6G09660"]
        assert bgc.all_genes == GLIOTOXIN_CLUSTER_GENES

        meta = bgc.metadata
        assert (meta["anchor"], meta["cluster"]) == ("AFUA_6G09660", "AFUA_6G09660")
        assert meta["result_dir"] == "AFUA_6G09630_to_AFUA_6G09785"
        assert (meta["first_gene"], meta["last_gene"]) == ("AFUA_6G09630", "AFUA_6G09785")
        assert (meta["first_promoter"], meta["last_promoter"], meta["promoter_count"]) == (
            588,
            599,
            12,
        )
        assert (meta["upstream_border_motif"], meta["downstream_border_motif"]) == (
            "+4_-0",
            "+10_-1",
        )
        assert meta["motif_scores"] == {"+10_-1": 7.7e-4, "+4_-0": 8.5e-2}
        assert meta["predictions_total"] == 79 and len(meta["predictions"]) == 79
        assert meta["predictions"][0] == {
            "motif": "+10_-1",
            "motif_score": 7.7e-4,
            "first_promoter": 589,
            "last_promoter": 599,
            "first_gene": "AFUA_6G09640+AFUA_6G09650",
            "last_gene": "AFUA_6G09785",
            "length": 11,
        }
        sites = meta["binding_sites_per_promoter"]
        assert set(sites) == {"+4_-0", "+10_-1"}
        assert [site["promoter"] for site in sites["+4_-0"]] == list(range(588, 600))
        assert sites["+4_-0"][0] == {
            "promoter": 588,
            "promoter_id": "AFUA_6G09630",
            "binding_sites": 1,
            "lowest_p_value": 5.08e-05,
        }
        assert sites["+4_-0"][1] == {
            "promoter": 589,
            "promoter_id": "AFUA_6G09640+AFUA_6G09650",
            "binding_sites": 0,
            "lowest_p_value": None,
        }
        assert meta["parameters"] == {
            "gap_length": 2,
            "frequency": 14,
            "meme_evalue": "1.0e+005",
            "fimo_pvalue": "0.00006",
            "num_cpus": 8,
        }
        assert meta["tool_version"]["meme"] == "4.12.0"
        assert meta["tool_version"]["cassis_commit"].startswith("aacb854")
        assert "10.1093/bioinformatics/btv713" in meta["citation"]

    def test_matches_the_results_table_cassis_pl_printed(self):
        """The parsed cluster is the one line of the driver's own results table (step 8)."""
        log = (CASSIS_FIXTURES / "AFUA_6G09660" / "cassis.log").read_text(encoding="utf-8")
        lines = log.splitlines()
        header = "gene names   promoter numbers   length   motif scores*   abundances**"
        table = lines[lines.index(header) + 2 :]  # skip the header and its dashed underline
        rows = list(itertools.takewhile(lambda line: line.strip(), table))  # ends at the blank line
        assert len(rows) == 1
        genes, promoters, length, scores, abundances = rows[0].split("   ")
        first_gene, last_gene = genes.split(" - ")
        first_promoter, last_promoter = (int(n) for n in promoters.split(" - "))
        left_score, right_score = (float(s) for s in scores.split("/"))
        left_abundance, right_abundance, _, total = abundances.replace("/", " ").split()

        [bgc] = CASSISParser().parse(CASSIS_FIXTURES, "NC_007199.1")
        meta = bgc.metadata
        assert (meta["first_gene"], meta["last_gene"]) == (first_gene, last_gene)
        assert (meta["first_promoter"], meta["last_promoter"]) == (first_promoter, last_promoter)
        assert meta["promoter_count"] == int(length)
        assert meta["motif_scores"][meta["upstream_border_motif"]] == left_score
        assert meta["motif_scores"][meta["downstream_border_motif"]] == right_score

        # "abundances": how many of the 79 motifs agree on each border; the border motif the
        # driver copied is the best-scoring one among them (cassis.pl 1978-1990).
        predictions = meta["predictions"]
        assert len(predictions) == int(total)
        firsts = [p for p in predictions if p["first_gene"].split("+")[0] == first_gene]
        lasts = [p for p in predictions if p["last_gene"].split("+")[-1] == last_gene]
        assert (len(firsts), len(lasts)) == (int(left_abundance), int(right_abundance))
        assert min(p["motif_score"] for p in firsts) == left_score
        assert min(p["motif_score"] for p in lasts) == right_score
        # The abundances the parser reads back to order cassis.pl's clusters (T369) are the printed ones.
        [candidate] = meta["boundary_selection"]["candidates"]
        assert candidate["abundance"] == [int(left_abundance), int(right_abundance)]
        assert (meta["boundary_selection"]["kept_rank"], meta["boundary_selection"]["kept_genes"]) == (1, 17)

    def test_merger_records_cassis_boundaries_from_the_evidence(self):
        [bgc] = CASSISParser().parse(CASSIS_FIXTURES, "NC_007199.1")
        [merged] = ConsensusMerger().merge([bgc])
        assert merged.cassis_boundaries == (2346513, 2406212)
        assert (merged.max_start, merged.max_end) == (2346513, 2406212)
        assert merged.consensus_class == "Other"
        [evidence] = merged.tool_predictions
        assert (evidence.tool_name, evidence.method) == ("CASSIS", "upstream:cassis@aacb854")
        assert evidence.score is None
        # The same cluster as CASSIS boundary evidence (T259), the kind antiSMASH's own CASSIS predictions become.
        [boundary] = merged.cassis_boundary_evidence
        assert boundary.model_dump(exclude={"metadata"}) == {
            "anchor": "AFUA_6G09660",
            "start": 2346513,
            "end": 2406212,
            "first_gene": "AFUA_6G09630",
            "last_gene": "AFUA_6G09785",
            "method": "upstream:cassis@aacb854",
            "source_tool": "CASSIS",
            "source_id": "AFUA_6G09660:AFUA_6G09630_to_AFUA_6G09785",
            "in_antismash_region": None,
        }
        assert boundary.metadata["result_dir"] == "AFUA_6G09630_to_AFUA_6G09785"
        assert (boundary.metadata["first_promoter"], boundary.metadata["last_promoter"]) == (588, 599)
        assert boundary.metadata["motif_scores"] == {"+10_-1": 7.7e-4, "+4_-0": 8.5e-2}
        # It is not part of the tool prediction's own record, which keeps everything else.
        assert "cassis_boundary_evidence" not in evidence.metadata
        assert evidence.metadata["core_genes"] == ["AFUA_6G09660"]
        assert evidence.metadata["all_genes"] == GLIOTOXIN_CLUSTER_GENES
        ConsolidatedBGC.model_validate_json(merged.model_dump_json())

    def test_readers_pin_the_upstream_headers(self, tmp_path):
        table = tmp_path / "A_all_predictions.csv"
        table.write_text(CASSIS_PREDICTIONS_HEADER_LINE)
        assert read_cassis_predictions(table) == []
        # Quoted (Text::CSV) and bare headers both read; "-" is SiTaR's "no motif score".
        table.write_text(
            CASSIS_PREDICTIONS_HEADER_LINE.replace('"', "")
            + _tsv(("+1_-2", "3.4e-002", 5, 9, "A+B", "C", 5), ("m1", "-", 5, 8, "A+B", "C+D", 4))
        )
        rows = read_cassis_predictions(table)
        assert [
            (r.motif, r.motif_score, r.first_promoter, r.last_promoter, r.first_gene_name, r.last_gene_name, r.length)
            for r in rows
        ] == [("+1_-2", 0.034, 5, 9, "A", "C", 5), ("m1", None, 5, 8, "A", "D", 4)]
        table.write_text("motif\tscore\n+1_-2\t1\n")
        with pytest.raises(ValueError, match="Unrecognised CASSIS header"):
            read_cassis_predictions(table)

        # Binding sites per promoter: the header says FIMO or SiTaR; anything else is refused.
        sites_file = tmp_path / "bs_per_promoter_fimo.csv"
        sites_file.write_text(
            CASSIS_FIMO_HEADER_LINE + _tsv((1, "A+B", 2, "5.83e-06", "ctg1"), (2, "C", 0, "-", "ctg1"))
        )
        kind, sites = read_cassis_binding_sites(sites_file)
        assert kind == "fimo"
        assert [(s.number, s.promoter_id, s.binding_sites, s.score, s.contig) for s in sites] == [
            (1, "A+B", 2, 5.83e-06, "ctg1"),
            (2, "C", 0, None, "ctg1"),
        ]
        sites_file.write_text(CASSIS_SITAR_HEADER_LINE + _tsv((1, "A", 1, "12.5", "ctg1")))
        assert read_cassis_binding_sites(sites_file)[0] == "sitar"
        sites_file.write_text("#pattern name\tsequence name\tstart\tstop\n")
        with pytest.raises(ValueError, match="Unrecognised CASSIS header"):
            read_cassis_binding_sites(sites_file)

        # Promoter table: row n is promoter n; shared promoters list both genes.
        promoters = tmp_path / "all_promoter_positions.csv"
        promoters.write_text(
            CASSIS_PROMOTER_HEADER_LINE + _tsv((1, "A", 1, 100, 100, "ctg1"), (3, "B", 200, 300, 101, "ctg1"))
        )
        with pytest.raises(ValueError, match="numbering gap"):
            read_cassis_promoter_positions(promoters)
        promoters.write_text(CASSIS_PROMOTER_HEADER_LINE + _tsv((1, "A+B", 1, 100, 100, "ctg1")))
        assert read_cassis_promoter_positions(promoters)[0].genes == ("A", "B")

        # Annotation: '#' / '!' comments skipped and start > stop swapped, as cassis.pl does.
        annotation = tmp_path / "annotation.tsv"
        annotation.write_text("# gene\tcontig\tstart\tstop\tstrand\n! note\nA\tctg1\t900\t100\t-\n")
        row = read_cassis_annotation(annotation)["A"]
        assert (row.contig, row.start, row.end, row.strand) == ("ctg1", 100, 900, "-")

    def test_shared_promoters_and_two_border_motifs(self, tmp_path):
        predictions = _tsv(
            ("+1_-1", "2.0e-003", 2, 3, "G2+G3", "G4", 2),
            ("+2_-0", "5.0e-002", 2, 4, "G2+G3", "G5", 3),
            ("+0_-1", "9.0e-002", 1, 3, "G1", "G4", 3),
        )
        fimo = CASSIS_FIMO_HEADER_LINE + _tsv(
            (1, "G1", 0, "-", "ctg1"),
            (2, "G2+G3", 3, "1.0e-05", "ctg1"),
            (3, "G4", 1, "4.0e-05", "ctg1"),
            (4, "G5", 0, "-", "ctg1"),
            (5, "G6", 0, "-", "ctg2"),
            (6, "G7", 0, "-", "ctg2"),
        )
        tool_dir = _cassis_tool_dir(
            tmp_path,
            annotation=SYNTHETIC_ANNOTATION,
            promoters=SYNTHETIC_PROMOTERS,
            predictions=predictions,
            result_dirs={"G2_to_G4": {"upstream_border_+1_-1": fimo, "downstream_border_+0_-1": fimo}},
            manifest={
                "tool_version": {"cassis_commit": "0123456789abcdef"},
                "annotation_file": "annotation.tsv",
                "parameters": {"frequency": 14},
            },
        )
        [bgc] = CASSISParser().parse(tool_dir, "sample", known_scaffolds={"ctg1", "ctg2"})
        # First border "G2+G3" is cut to its outer gene G2 (3001-4000, minus strand); last is G4.
        assert (bgc.scaffold, bgc.start, bgc.end) == ("ctg1", 3001, 8000)
        assert (bgc.all_genes, bgc.core_genes) == (["G2", "G3", "G4"], ["G3"])
        assert bgc.method == "upstream:cassis@0123456"
        assert bgc.original_id == "G3:G2_to_G4"
        meta = bgc.metadata
        assert (meta["first_promoter"], meta["last_promoter"], meta["promoter_count"]) == (2, 3, 2)
        assert (meta["upstream_border_motif"], meta["downstream_border_motif"]) == ("+1_-1", "+0_-1")
        assert meta["motif_scores"] == {"+0_-1": 0.09, "+1_-1": 0.002}
        assert meta["binding_sites_per_promoter"]["+1_-1"] == [
            {"promoter": 2, "promoter_id": "G2+G3", "binding_sites": 3, "lowest_p_value": 1e-05},
            {"promoter": 3, "promoter_id": "G4", "binding_sites": 1, "lowest_p_value": 4e-05},
        ]
        assert meta["parameters"] == {"frequency": 14}

    def test_same_motif_result_dir_and_no_manifest(self, tmp_path):
        tool_dir = _cassis_tool_dir(
            tmp_path,
            annotation=SYNTHETIC_ANNOTATION,
            promoters=SYNTHETIC_PROMOTERS,
            predictions=_tsv(("+0_-1", "9.0e-002", 1, 3, "G1", "G4", 3)),
            result_dirs={"G1_to_G4": {"+0_-1": None}},
        )
        [bgc] = CASSISParser().parse(tool_dir, "sample")
        assert (bgc.start, bgc.end, bgc.all_genes) == (1001, 8000, ["G1", "G2", "G3", "G4"])
        assert bgc.method == "upstream:cassis@unknown"
        meta = bgc.metadata
        assert (meta["upstream_border_motif"], meta["downstream_border_motif"]) == ("+0_-1", "+0_-1")
        assert meta["binding_sites_per_promoter"] == {}

    def test_header_only_table_means_no_cluster(self, tmp_path):
        tool_dir = _cassis_tool_dir(
            tmp_path, annotation=SYNTHETIC_ANNOTATION, promoters=SYNTHETIC_PROMOTERS, predictions=""
        )
        assert CASSISParser().can_parse(tool_dir) is True
        assert CASSISParser().parse(tool_dir, "sample") == []

    def test_header_only_table_is_a_note_naming_the_anchor_and_its_log(self, tmp_path):
        """T141: an anchor that gave no cluster is said, not only logged at INFO."""
        tool_dir = _cassis_tool_dir(
            tmp_path, annotation=SYNTHETIC_ANNOTATION, promoters=SYNTHETIC_PROMOTERS, predictions=""
        )
        parser = CASSISParser()
        assert parser.run_notes() == []  # nothing parsed yet
        assert parser.parse(tool_dir, "sample") == []
        assert parser.run_notes() == [
            "anchor G3: no cluster prediction (G3_all_predictions.csv has no rows); the run's own log, "
            "G3/cassis.log, says why (no motif, small contig, ...)"
        ]
        # The notes are those of the last parse: a directory CASSIS does not own clears them.
        assert parser.parse(tmp_path / "nowhere", "sample") == [] and parser.run_notes() == []

    def test_cluster_spanning_contigs_is_skipped(self, tmp_path, caplog):
        tool_dir = _cassis_tool_dir(
            tmp_path,
            annotation=SYNTHETIC_ANNOTATION,
            promoters=SYNTHETIC_PROMOTERS,
            predictions=_tsv(("+1_-1", "1.0e-003", 4, 5, "G5", "G6", 2)),
            result_dirs={"G5_to_G6": {"+1_-1": None}},
        )
        parser = CASSISParser()
        with caplog.at_level(logging.WARNING):
            assert parser.parse(tool_dir, "sample") == []
        assert "spans contigs ctg1, ctg2" in caplog.text
        assert parser.run_notes() == [
            "anchor G3: cluster G5_to_G6 skipped, its promoters span contigs ctg1, ctg2 (no single interval)"
        ]

    @pytest.mark.parametrize(
        ("predictions", "result_dirs", "order", "genes", "kept"),
        [
            # cassis.pl's first cluster (most abundant borders, 2/2) is too short, so it reported the next level too:
            # the less abundant one has more genes and is kept.
            (
                [
                    ("+1_-1", "1.0e-003", 2, 3, "G2+G3", "G4", 2),
                    ("+2_-0", "2.0e-003", 2, 3, "G2+G3", "G4", 2),
                    ("+0_-1", "3.0e-003", 1, 4, "G1", "G5", 4),
                ],
                ("G2_to_G4", "G1_to_G5"),
                ["G2_to_G4", "G1_to_G5"],
                [3, 5],
                "G1_to_G5",
            ),
            # Equal gene counts: cassis.pl's first (G2_to_G5, 2/2), although its name sorts second.
            (
                [
                    ("+1_-1", "1.0e-003", 2, 4, "G2+G3", "G5", 3),
                    ("+2_-0", "2.0e-003", 2, 4, "G2+G3", "G5", 3),
                    ("+3_-0", "3.0e-003", 1, 3, "G1", "G4", 3),
                ],
                ("G1_to_G4", "G2_to_G5"),
                ["G2_to_G5", "G1_to_G4"],
                [4, 4],
                "G2_to_G5",
            ),
            # Two first borders of one abundance (1/2 each): cassis.pl lists first the one an earlier row names.
            (
                [
                    ("+1_-1", "1.0e-003", 2, 3, "G2+G3", "G4", 2),
                    ("+2_-0", "2.0e-003", 1, 3, "G1", "G4", 3),
                ],
                ("G1_to_G4", "G2_to_G4"),
                ["G2_to_G4", "G1_to_G4"],
                [3, 4],
                "G1_to_G4",
            ),
        ],
        ids=["less-abundant-has-more-genes", "tie-keeps-cassis-order", "same-abundance-table-order"],
    )
    def test_an_anchor_with_several_clusters_keeps_the_one_with_the_most_genes(
        self, tmp_path, predictions, result_dirs, order, genes, kept
    ):
        """T369 (decision 42): one CASSIS prediction per anchor, the cluster with the most genes, the first of equal
        ones in cassis.pl's order; every cluster stays boundary evidence and the others are named in a note."""
        tool_dir = _cassis_tool_dir(
            tmp_path,
            annotation=SYNTHETIC_ANNOTATION,
            promoters=SYNTHETIC_PROMOTERS,
            predictions=_tsv(*predictions),
            result_dirs={name: {"+1_-1": None} for name in result_dirs},
            manifest={"tool_version": {"cassis_commit": "0123456789abcdef"}, "annotation_file": "annotation.tsv"},
        )
        parser = CASSISParser()
        [bgc] = parser.parse(tool_dir, "sample")
        rank = order.index(kept) + 1
        assert bgc.original_id == f"G3:{kept}" and bgc.metadata["result_dir"] == kept
        selection = bgc.metadata["boundary_selection"]
        assert (selection["method"], selection["kept"], selection["kept_rank"], selection["result_dirs"]) == (
            "funsuite-heuristic:most-genes",
            kept,
            rank,
            2,
        )
        assert selection["kept_genes"] == max(genes)
        assert [c["result_dir"] for c in selection["candidates"]] == order
        assert [c["genes"] for c in selection["candidates"]] == genes
        assert len(bgc.all_genes) == max(genes)
        # Both clusters are evidence of the one prediction, in cassis.pl's order.
        assert [e.metadata["result_dir"] for e in bgc.cassis_boundary_evidence] == order
        assert {e.source_id for e in bgc.cassis_boundary_evidence} == {f"G3:{kept}"}
        [other] = [name for name in order if name != kept]
        assert parser.run_notes() == [
            f"anchor G3: cassis.pl reported 2 clusters; the one with the most genes, {kept} ({max(genes)} genes, rank "
            f"{rank} in cassis.pl's order), is its CASSIS prediction; the other(s) stay boundary evidence only: {other} "
            f"({min(genes)} genes, rank {order.index(other) + 1}) (funsuite-heuristic:most-genes)"
        ]

        [merged] = ConsensusMerger().merge([bgc])
        assert merged.cassis_boundaries == (bgc.start, bgc.end) == (merged.max_start, merged.max_end)
        assert [p.tool_name for p in merged.tool_predictions] == ["CASSIS"]
        assert len(merged.cassis_boundary_evidence) == 2
        ConsolidatedBGC.model_validate_json(merged.model_dump_json())

    def test_the_most_genes_rule_needs_every_count(self):
        assert most_genes_index([]) is None
        assert most_genes_index([3]) == 0
        assert most_genes_index([2, 5, 5]) == 1
        assert most_genes_index([5, None]) is None
        assert most_genes_index([True, 1]) is None
        assert (genes_text(1), genes_text(2)) == ("1 gene", "2 genes")

    def test_a_cluster_is_counted_in_the_gene_table_cassis_pl_read(self, tmp_path):
        annotation_file = tmp_path / "annotation.tsv"
        annotation_file.write_text("# gene\tcontig\tstart\tstop\tstrand\n" + SYNTHETIC_ANNOTATION)
        annotation = read_cassis_annotation(annotation_file)
        assert annotation_gene_count(annotation, "ctg1", 1001, 9800) == 5  # G1..G5
        assert annotation_gene_count(annotation, "ctg1", 3001, 8000) == 3  # G2, G3, G4
        assert annotation_gene_count(annotation, "ctg1", 3002, 8000) == 2  # G2 is not wholly inside
        assert annotation_gene_count(annotation, "ctg2", 1001, 9800) == 1  # G7 only: G6 starts before

    @pytest.mark.parametrize(
        ("mutate", "message"),
        [
            (lambda d: None, "no CLUSTER/<first>_to_<last>/ result directory"),
            (lambda d: (d / "G3" / "CLUSTER" / "G9_to_G4").mkdir(), "does not match any border"),
            (
                lambda d: ((d / "G3" / "CLUSTER" / "G1_to_G4").mkdir(), (d / "annotation.tsv").unlink()),
                "annotation missing",
            ),
            (
                lambda d: (
                    (d / "G3" / "CLUSTER" / "G1_to_G4").mkdir(),
                    (d / "PROMOTERS" / "all_promoter_positions.csv").write_text(
                        CASSIS_PROMOTER_HEADER_LINE
                        + _tsv((1, "X", 1, 10, 10, "ctg1"), (2, "Y", 11, 20, 10, "ctg1"), (3, "Z", 21, 30, 10, "ctg1"))
                    ),
                ),
                "promoter table does not match",
            ),
        ],
        ids=["no-result-dir", "unknown-result-dir", "no-annotation", "foreign-promoter-table"],
    )
    def test_inconsistent_runs_fail_loudly(self, tmp_path, mutate, message):
        tool_dir = _cassis_tool_dir(
            tmp_path,
            annotation=SYNTHETIC_ANNOTATION,
            promoters=SYNTHETIC_PROMOTERS,
            predictions=_tsv(("+0_-1", "9.0e-002", 1, 3, "G1", "G4", 3)),
        )
        mutate(tool_dir)
        with pytest.raises(ValueError, match=message):
            CASSISParser().parse(tool_dir, "sample")


#: antiSMASH's own CASSIS predictions in tests/fixtures/antismash_cassis (README there): per region, the
#: (anchor, 1-based start, end, first gene, last gene, kept in the region) of each, in the module's order.
ANTISMASH_CASSIS_PREDICTIONS = {
    "region001": [("AFUA_6G00460", 75194, 124652, "AFUA_6G00250", "AFUA_6G00500", True)],
    "region002": [
        ("AFUA_6G03480", 748327, 753617, "AFUA_6G03480", "AFUA_6G03480", False),
        ("AFUA_6G03480", 748327, 761190, "AFUA_6G03480", "AFUA_6G03510", True),
    ],
    "region003": [("AFUA_6G08560", 1971541, 2026507, "AFUA_6G08420", "AFUA_6G08560", True)],
    "region004": [
        ("AFUA_6G09610", 2273973, 2361541, "AFUA_6G09420", "AFUA_6G09670", True),
        ("AFUA_6G09660", 2327495, 2367679, "AFUA_6G09560", "AFUA_6G09710", True),
        ("AFUA_6G09770", 2389601, 2406212, "AFUA_6G09760", "AFUA_6G09785", True),
    ],
    "region005": [
        ("AFUA_6G12050", 3001362, 3056265, "AFUA_6G12000", "AFUA_6G12150", True),
        ("AFUA_6G12080", 3001362, 3056265, "AFUA_6G12000", "AFUA_6G12150", True),
    ],
    "region006": [
        ("AFUA_6G13930", 3551060, 3566752, "AFUA_6G13930", "AFUA_6G13970", True),
        ("AFUA_6G13950", 3542110, 3566752, "AFUA_6G13880", "AFUA_6G13970", True),
    ],
}
#: The 1-based spans of the six antiSMASH regions of that run (three of them widened by CASSIS, T258).
ANTISMASH_CASSIS_REGIONS = {
    "region001": (75194, 133698),
    "region002": (718395, 783511),
    "region003": (1971541, 2056507),
    "region004": (2273973, 2410042),
    "region005": (2983593, 3065305),
    "region006": (3521104, 3588495),
}
ANTISMASH_CASSIS_METHOD = "upstream:antismash-cassis@8.0.4"


def _cassis_rows(bgc: RawBGC | ConsolidatedBGC) -> list[tuple]:
    return [
        (e.anchor, e.start, e.end, e.first_gene, e.last_gene, e.in_antismash_region)
        for e in bgc.cassis_boundary_evidence
    ]


class TestAntiSMASHCassisSubregions:
    """antiSMASH's own CASSIS predictions read as boundary evidence (T259), against the real ``full``-profile run of
    ``tests/fixtures/antismash_cassis`` (Af293 chromosome 6, README there) and, beside it, the ``cassis.pl`` run of
    ``tests/fixtures/cassis`` on the same chromosome."""

    @pytest.fixture
    def as_dir(self, tmp_path: Path) -> Path:
        target = tmp_path / "antismash"
        shutil.copytree(ANTISMASH_CASSIS_FIXTURES, target, ignore=shutil.ignore_patterns("README.md"))
        return target

    @staticmethod
    def _json(as_dir: Path) -> dict:
        return json.loads((as_dir / "NC_007199.1.json").read_text(encoding="utf-8"))

    def test_every_prediction_of_the_cassis_module_is_evidence_of_its_region(self):
        parser = AntiSMASHParser()
        bgcs = parser.parse(ANTISMASH_CASSIS_FIXTURES, "NC_007199.1", known_scaffolds={"NC_007199.1"})
        assert parser.run_notes() == []
        assert {b.original_id: (b.start, b.end) for b in bgcs} == ANTISMASH_CASSIS_REGIONS
        assert {b.original_id: _cassis_rows(b) for b in bgcs} == ANTISMASH_CASSIS_PREDICTIONS
        evidence = [e for b in bgcs for e in b.cassis_boundary_evidence]
        assert len(evidence) == 11 and sum(e.in_antismash_region for e in evidence) == 10
        for bgc in bgcs:
            for e in bgc.cassis_boundary_evidence:
                assert (e.method, e.source_tool, e.source_id) == (ANTISMASH_CASSIS_METHOD, "antiSMASH_8", bgc.original_id)
                # Each prediction lies inside the antiSMASH region that holds it: CASSIS widened the region over it.
                assert bgc.start <= e.start <= e.end <= bgc.end
                # The record's ToolEvidence does not repeat it.
                assert "cassis_boundary_evidence" not in bgc.to_evidence().metadata

    def test_the_location_is_converted_once_and_kept_as_antismash_wrote_it(self):
        [region001, *_] = AntiSMASHParser().parse(ANTISMASH_CASSIS_FIXTURES, "NC_007199.1")
        [e] = region001.cassis_boundary_evidence
        # [<75193:>124652](+): 0-based start, end exclusive, partial markers of the border genes' features.
        assert e.metadata["location"] == "[<75193:>124652](+)"
        assert (e.start, e.end) == (75194, 124652)
        # Every qualifier antiSMASH wrote, one-element lists unwrapped, numbers as numbers.
        assert e.metadata["aStool"] == "cassis"
        assert (e.metadata["label"], e.metadata["gene_left"], e.metadata["gene_right"]) == (
            "AFUA_6G00460",
            "AFUA_6G00250",
            "AFUA_6G00500",
        )
        assert (e.metadata["abundance"], e.metadata["genes"], e.metadata["promoters"]) == (29, 25, 20)
        assert (e.metadata["motif_left"], e.metadata["motif_score"]) == ("+04_-14", "1.6e+03")
        assert e.metadata["note"] == "best prediction (most abundant) for anchor gene AFUA_6G00460"
        assert e.metadata["subregion_number"] == "1"

    def test_kept_is_what_the_areas_list_and_what_antismash_numbered(self, as_dir):
        """``in_antismash_region`` is the area's own list, and a kept prediction is the one antiSMASH numbered."""
        data = self._json(as_dir)
        bgcs = AntiSMASHParser().parse(as_dir, "NC_007199.1")
        for area, bgc in zip(data["records"][0]["areas"], bgcs, strict=True):
            listed = {(s["start"] + 1, s["end"], s["label"]) for s in area["subregions"] if s["tool"] == "cassis"}
            kept = {(e.start, e.end, e.anchor) for e in bgc.cassis_boundary_evidence if e.in_antismash_region}
            assert kept == listed
            for e in bgc.cassis_boundary_evidence:
                assert e.in_antismash_region is ("subregion_number" in e.metadata)
        # The one dropped: the best prediction for AFUA_6G03480 lies inside its alternative prediction.
        [dropped] = [e for b in bgcs for e in b.cassis_boundary_evidence if not e.in_antismash_region]
        assert dropped.metadata["note"] == "best prediction (most abundant) for anchor gene AFUA_6G03480"
        [container] = [e for e in bgcs[1].cassis_boundary_evidence if e.in_antismash_region]
        assert container.start <= dropped.start <= dropped.end <= container.end

    def test_without_cassis_the_parser_records_no_boundary(self):
        """The ``--minimal`` run of tests/fixtures/antismash has no CASSIS module: no evidence, no note."""
        parser = AntiSMASHParser()
        [bgc] = parser.parse(ANTISMASH_FIXTURES, "AF293")
        assert bgc.cassis_boundary_evidence == [] and parser.run_notes() == []

    def test_the_region_genbanks_give_the_kept_predictions_when_the_json_cannot_be_read(self, as_dir):
        from_json = {b.original_id: b for b in AntiSMASHParser().parse(as_dir, "NC_007199.1")}
        (as_dir / "NC_007199.1.json").unlink()
        parser = AntiSMASHParser()
        from_gbk = parser.parse(as_dir, "NC_007199.1")
        assert len(from_gbk) == 6
        for bgc in from_gbk:
            region = bgc.original_id.removeprefix("NC_007199.1.")
            # The region's span from `Orig. start :: <2273972` too: the fuzzy marker is not part of the number.
            assert (bgc.start, bgc.end) == ANTISMASH_CASSIS_REGIONS[region]
            kept = [row for row in _cassis_rows(from_json[region]) if row[-1]]
            assert sorted(_cassis_rows(bgc)) == sorted(kept)
            for e in bgc.cassis_boundary_evidence:
                assert (e.method, e.source_tool, e.source_id) == (ANTISMASH_CASSIS_METHOD, "antiSMASH_8", bgc.original_id)
                assert "location" not in e.metadata  # a region GenBank locates the feature on the region record
        assert parser.run_notes() == [
            "the 10 CASSIS prediction(s) were read from the region GenBank files, which hold only the subregions "
            "antiSMASH kept in its regions: a prediction its containment filter dropped (one lying wholly inside a "
            "larger one for the same anchor) is in the antiSMASH JSON alone"
        ]

    def test_a_fuzzy_orig_start_is_read_as_its_number(self):
        """Region 4 starts at a partial gene feature (`Orig. start :: <2273972`); until T259 the marker made the
        number unreadable and the GenBank-only route placed the region at 1-2410042."""
        records = list(SeqIO.parse(ANTISMASH_CASSIS_FIXTURES / "NC_007199.1.region004.gbk", "genbank"))
        assert records[0].annotations["structured_comment"]["antiSMASH-Data"]["Orig. start"] == "<2273972"
        assert AntiSMASHParser._region_span(records[0]) == (2273973, 2410042)

    def test_merger_lists_the_evidence_and_counts_no_new_tool(self):
        raw = AntiSMASHParser().parse(ANTISMASH_CASSIS_FIXTURES, "NC_007199.1", known_scaffolds={"NC_007199.1"})
        merged = ConsensusMerger().merge(raw)
        assert len(merged) == 6
        for bgc, region in zip(merged, ANTISMASH_CASSIS_REGIONS, strict=True):
            # The span is the antiSMASH region's (CASSIS already widened it); no tool is added for CASSIS.
            assert (bgc.max_start, bgc.max_end) == ANTISMASH_CASSIS_REGIONS[region]
            assert bgc.metadata["tools"] == ["antiSMASH_8"] and bgc.consensus_tier == "single_evidence"
            assert [p.tool_name for p in bgc.tool_predictions] == ["antiSMASH_8"]
            # Sorted by start, end, anchor, method; the cassis.pl span stays empty.
            assert _cassis_rows(bgc) == sorted(ANTISMASH_CASSIS_PREDICTIONS[region], key=lambda r: (r[1], r[2], r[0]))
            assert bgc.cassis_boundaries is None

    def test_both_implementations_are_listed_for_one_anchor_and_none_is_chosen(self):
        """antiSMASH's CASSIS and cassis.pl delimit AFUA_6G09660 differently on this chromosome; both are kept."""
        raw = AntiSMASHParser().parse(ANTISMASH_CASSIS_FIXTURES, "NC_007199.1", known_scaffolds={"NC_007199.1"})
        raw += CASSISParser().parse(CASSIS_FIXTURES, "NC_007199.1", known_scaffolds={"NC_007199.1"})
        merged = ConsensusMerger().merge(raw)
        assert len(merged) == 6
        [gliotoxin] = [b for b in merged if b.max_start == 2273973]
        assert gliotoxin.metadata["tools"] == ["CASSIS", "antiSMASH_8"]
        assert (gliotoxin.max_start, gliotoxin.max_end) == (2273973, 2410042)
        assert gliotoxin.cassis_boundaries == (2346513, 2406212)
        assert [(e.anchor, e.start, e.end, e.first_gene, e.last_gene, e.method) for e in gliotoxin.cassis_boundary_evidence] == [
            ("AFUA_6G09610", 2273973, 2361541, "AFUA_6G09420", "AFUA_6G09670", ANTISMASH_CASSIS_METHOD),
            ("AFUA_6G09660", 2327495, 2367679, "AFUA_6G09560", "AFUA_6G09710", ANTISMASH_CASSIS_METHOD),
            ("AFUA_6G09660", 2346513, 2406212, "AFUA_6G09630", "AFUA_6G09785", "upstream:cassis@aacb854"),
            ("AFUA_6G09770", 2389601, 2406212, "AFUA_6G09760", "AFUA_6G09785", ANTISMASH_CASSIS_METHOD),
        ]
        sources = {(e.source_tool, e.source_id) for e in gliotoxin.cassis_boundary_evidence}
        assert sources == {("antiSMASH_8", "region004"), ("CASSIS", "AFUA_6G09660:AFUA_6G09630_to_AFUA_6G09785")}
        # The report round-trips through its JSON.
        again = ConsolidatedBGC.model_validate_json(gliotoxin.model_dump_json())
        assert again.cassis_boundary_evidence == gliotoxin.cassis_boundary_evidence

    @pytest.mark.parametrize(
        ("mutate", "note"),
        [
            (
                lambda module, areas: module["subregions"][0]["qualifiers"].pop("label"),
                "NC_007199.1.json: CASSIS prediction 1 of record NC_007199.1 at [<75193:>124652](+) names no anchor "
                "gene (no label qualifier), so it is not recorded as boundary evidence",
            ),
            (
                lambda module, areas: module["subregions"][0].update(location="join{[1:5](+), [9:20](+)}"),
                "NC_007199.1.json: CASSIS prediction 1 of record NC_007199.1 has no single-interval location "
                "('join{[1:5](+), [9:20](+)}'), so it is not recorded as boundary evidence",
            ),
            (
                lambda module, areas: module["subregions"][0]["qualifiers"].pop("gene_right"),
                "NC_007199.1.json: CASSIS prediction 1 of record NC_007199.1 of anchor AFUA_6G00460 names no border "
                "gene (gene_left / gene_right), so it is not recorded as boundary evidence",
            ),
            (
                lambda module, areas: module["subregions"][0].update(location="[10:20](+)"),
                "NC_007199.1.json: CASSIS prediction 1 of record NC_007199.1 (anchor AFUA_6G00460, 11-20) lies in no "
                "antiSMASH region, so it is not recorded as boundary evidence",
            ),
        ],
        ids=["no-anchor", "compound-location", "no-border-gene", "outside-every-region"],
    )
    def test_a_prediction_it_cannot_use_is_named(self, as_dir, mutate, note):
        data = self._json(as_dir)
        record = data["records"][0]
        mutate(record["modules"]["antismash.detection.cassis"], record["areas"])
        (as_dir / "NC_007199.1.json").write_text(json.dumps(data), encoding="utf-8")
        parser = AntiSMASHParser()
        bgcs = parser.parse(as_dir, "NC_007199.1")
        notes = parser.run_notes()
        assert note in notes
        # region001's area still lists the prediction the module no longer gives: that is named too.
        assert any(n.startswith("NC_007199.1.json: region001 of record NC_007199.1 lists a CASSIS subregion of anchor AFUA_6G00460") for n in notes)
        assert bgcs[0].cassis_boundary_evidence == []
        assert sum(len(b.cassis_boundary_evidence) for b in bgcs) == 10

    def test_a_listed_subregion_the_module_does_not_hold_is_named(self, as_dir):
        data = self._json(as_dir)
        data["records"][0]["areas"][3]["subregions"].append(
            {"start": 2300000, "end": 2310000, "label": "AFUA_6G09999", "tool": "cassis"}
        )
        (as_dir / "NC_007199.1.json").write_text(json.dumps(data), encoding="utf-8")
        parser = AntiSMASHParser()
        bgcs = parser.parse(as_dir, "NC_007199.1")
        assert parser.run_notes() == [
            "NC_007199.1.json: region004 of record NC_007199.1 lists a CASSIS subregion of anchor AFUA_6G09999 "
            "(2300001-2310000) that the CASSIS module does not hold, so it is not recorded as boundary evidence "
            "(its border genes are not known)"
        ]
        assert sum(len(b.cassis_boundary_evidence) for b in bgcs) == 11

    @pytest.mark.parametrize(
        ("change", "message"),
        [
            ({"method": "upstream:antiSMASH@8.0.4"}, "CASSIS boundary's method"),
            ({"method": "funsuite-heuristic:cassis"}, "CASSIS boundary's method"),
            ({"method": "upstream:cassis"}, "invalid method label"),
            ({"start": 20, "end": 10}, "start 20 > end 10"),
            ({"start": 0}, "greater than or equal to 1"),
            ({"source_tool": "FunBGCeX"}, "source_tool"),
            ({"extra": 1}, "Extra inputs are not permitted"),
        ],
    )
    def test_the_model_refuses_what_no_cassis_wrote(self, change, message):
        record = {
            "anchor": "A",
            "start": 10,
            "end": 20,
            "first_gene": "A",
            "last_gene": "B",
            "method": ANTISMASH_CASSIS_METHOD,
            "source_tool": "antiSMASH_8",
            "source_id": "region001",
        }
        CassisBoundaryEvidence.model_validate(record)
        with pytest.raises(ValueError, match=message):
            CassisBoundaryEvidence.model_validate({**record, **change})


#: The six anchor genes of the real run in fixtures/smips, in smips.pl's natural sort order.
SMIPS_REAL_ANCHORS = ["AFUA_6G03480", "AFUA_6G09610", "AFUA_6G09660", "AFUA_6G12050", "AFUA_6G12080", "AFUA_6G13930"]


class TestSMIPSParser:
    """The smips.pl output parser against the real runs in fixtures/smips (README there)."""

    def test_reads_the_real_chromosome_6_run(self):
        parser = SMIPSParser()
        assert parser.can_parse(SMIPS_FIXTURES) is True
        assert parser.can_parse(SMIPS_FIXTURES / "upstream_types") is True
        assert parser.can_parse(CASSIS_FIXTURES) is False

        results = parser.parse(SMIPS_FIXTURES, "NC_007199.1", known_scaffolds={"NC_007199.1"})
        assert [bgc.original_id for bgc in results] == SMIPS_REAL_ANCHORS  # smips.pl's natural sort
        by_id = {bgc.original_id: bgc for bgc in results}

        glip = by_id["AFUA_6G09660"]
        assert glip.tool_name == "SMIPS"
        # annotation.tsv: the CDS outer span of gliP, minus strand.
        assert (glip.scaffold, glip.start, glip.end) == ("NC_007199.1", 2352620, 2359124)
        assert glip.method == "upstream:smips@cfbd7fc"
        # The anchor type is the upstream label verbatim; SMIPS reports no score.
        assert (glip.raw_class, glip.standardized_class, glip.score) == ("NRPS", "NRPS", None)
        assert glip.core_genes == ["AFUA_6G09660"] and glip.all_genes == ["AFUA_6G09660"]
        assert [d["name"] for d in glip.domains] == ["A", "PP", "C", "A", "PP", "C"]
        assert glip.domains[0] == {
            "name": "A",
            "type": "NRPS",
            "start": 45,
            "stop": 555,
            "ipr": ["IPR000873", "IPR010071", "IPR020845", "IPR025110"],
            "annotation": [
                "AMP-binding enzyme, C-terminal domain",
                "AMP-binding, conserved site",
                "AMP-dependent synthetase/ligase domain",
                "Amino acid adenylation domain",
            ],
        }
        meta = glip.metadata
        assert (meta["anchor"], meta["anchor_type"], meta["domain_arrangement"]) == (
            "AFUA_6G09660",
            "NRPS",
            "A-PP-C-A-PP-C",
        )
        assert (meta["strand"], meta["domain_count"]) == (-1, 6)
        assert len(meta["domain_instances"]) == 12  # the unmerged hits of the domains table
        assert meta["domain_instances"][0] == {
            "domain": "A",
            "start": 45,
            "stop": 470,
            "ipr": "IPR010071",
            "type": "NRPS",
            "annotation": "Amino acid adenylation domain",
        }
        assert meta["boundary_method"] == "not_computed"
        assert meta["cassis_anchor_candidate"] is True
        assert meta["source_file"] == "proteins.fasta.tsv.anchor_genes.csv"
        assert meta["interproscan"]["mode"] == "supplied"
        assert meta["tool_version"]["smips_commit"].startswith("cfbd7fc")
        assert meta["tool_version"]["perl"] == "v5.22.2"
        assert "10.1093/bioinformatics/btv713" in meta["citation"]

        pks = by_id["AFUA_6G13930"]
        assert (pks.raw_class, pks.standardized_class) == ("PKS", "PKS")
        assert (pks.start, pks.end, pks.metadata["strand"]) == (3551104, 3558495, -1)
        assert pks.metadata["domain_arrangement"] == "KS-AT-PP-PP-TE"
        assert pks.domains[0]["ipr"] == ["IPR014030", "IPR014031", "IPR020841"]  # three hits merged
        assert (pks.domains[0]["start"], pks.domains[0]["stop"]) == (375, 935)
        assert pks.domains[1]["ipr"] == ["IPR014043", "IPR016036"]
        assert [(d["name"], d["start"]) for d in pks.domains[2:4]] == [("PP", 1620), ("PP", 1720)]
        assert len(pks.metadata["domain_instances"]) == 10

        fsqf = by_id["AFUA_6G03480"]
        assert (fsqf.raw_class, fsqf.standardized_class) == ("NRPS-like*", "NRPS")
        assert fsqf.metadata["domain_arrangement"] == "A:PP-TE"  # overlapping A and PP
        assert (fsqf.start, fsqf.end, fsqf.metadata["strand"]) == (748395, 753511, 1)
        assert by_id["AFUA_6G09610"].raw_class == "NRPS-like"
        assert by_id["AFUA_6G12050"].raw_class == "NRPS-like*"
        assert by_id["AFUA_6G12080"].metadata["domain_arrangement"] == "A-PP-C-A-PP-C-A-PP-C"
        # gliM carries an MT domain but no anchor type: domains table only, no record.
        assert "AFUA_6G09680" not in by_id

        # Every evidence record keeps the anchor and its domains.
        evidence = glip.to_evidence()
        assert evidence.method == "upstream:smips@cfbd7fc" and evidence.metadata["core_genes"] == ["AFUA_6G09660"]

    @pytest.mark.integration
    def test_reads_the_real_interproscan6_run(self, interproscan6_fixture):
        """InterProScan 6 + smips.pl on the same chromosome (fixtures/smips/interproscan6, T80; 6.0.3.0 since T255).

        The run's TSV and tables are not tracked (T121: PROSITE and SMART rows), so this runs on a
        host that has them; the tracked runs above are the unit-tier coverage of the parser."""
        fixture = interproscan6_fixture
        results = SMIPSParser().parse(fixture, "NC_007199.1", known_scaffolds={"NC_007199.1"})
        assert [bgc.original_id for bgc in results] == [
            "AFUA_6G03480", "AFUA_6G07240", "AFUA_6G08560", "AFUA_6G09610", "AFUA_6G09660",
            "AFUA_6G12050", "AFUA_6G12080", "AFUA_6G13820", "AFUA_6G13930", "AFUA_6G13980",
        ]
        by_id = {bgc.original_id: bgc for bgc in results}
        glip = by_id["AFUA_6G09660"]
        assert (glip.scaffold, glip.start, glip.end) == ("NC_007199.1", 2352620, 2359124)
        assert (glip.raw_class, glip.method, glip.score) == ("NRPS", "upstream:smips@cfbd7fc", None)
        assert glip.metadata["domain_arrangement"] == "A-PP-C-A-PP-C-PP"
        assert glip.domains[0]["ipr"] == ["IPR000873", "IPR020845"]
        # The InterProScan release and data behind the anchor travel with every record.
        assert glip.metadata["interproscan"] == {
            "mode": "run", "tsv": None, "release": "6.0.3.0", "interpro": "110.0",
        }
        assert glip.metadata["tool_version"]["interproscan"] == "6.0.3.0"
        assert glip.metadata["tool_version"]["member_databases"]["SMART"] == "9.0"
        pyr2 = by_id["AFUA_6G13930"]
        assert (pyr2.raw_class, pyr2.metadata["domain_arrangement"]) == ("PKS", "KS-AT-DH-MT-KR-PP")
        assert (by_id["AFUA_6G13980"].raw_class, by_id["AFUA_6G13980"].standardized_class) == ("DMATS", "Alkaloid")
        trans_at = by_id["AFUA_6G13820"]
        assert (trans_at.raw_class, trans_at.metadata["cassis_anchor_candidate"]) == ("trans-AT", False)

    def test_matches_the_wrapper_manifest_and_anchors_file(self):
        results = SMIPSParser().parse(SMIPS_FIXTURES, "NC_007199.1")
        manifest = json.loads((SMIPS_FIXTURES / "NC_007199.1_smips_runs.json").read_text(encoding="utf-8"))
        counts = {}
        for bgc in results:
            counts[bgc.raw_class] = counts.get(bgc.raw_class, 0) + 1
        assert counts == manifest["results"]["anchor_types"]
        assert len(results) == manifest["results"]["anchor_genes"]
        listed = (SMIPS_FIXTURES / "NC_007199.1_smips_anchors.txt").read_text(encoding="utf-8").split()
        assert listed == [bgc.original_id for bgc in results if bgc.metadata["cassis_anchor_candidate"]]
        assert len(listed) == manifest["results"]["cassis_anchors"]

    def test_reads_every_upstream_anchor_type(self, caplog):
        with caplog.at_level(logging.WARNING, logger="funsuite_bgc_np.consolidation.parsers.smips"):
            results = SMIPSParser().parse(SMIPS_FIXTURES / "upstream_types", "synthetic")
        assert {bgc.original_id: bgc.raw_class for bgc in results} == {
            "g01": "NRPS-PKS hybrid",
            "g02": "KS-only",
            "g03": "C-only",
            "g04": "trans-AT",
            "g05": "DMATS",
            "g06": "PKS-like",
            "g07": "NRPS-PKS hybrid-like",
            "g08": "NRPS-PKS hybrid-like*",
            "g09": "PKS-like*",
        }
        by_id = {bgc.original_id: bgc for bgc in results}
        assert by_id["g01"].standardized_class == "Hybrid PKS-NRPS"
        assert by_id["g05"].standardized_class == "Alkaloid"
        assert by_id["g02"].standardized_class == "Other"
        assert {gid for gid, bgc in by_id.items() if bgc.metadata["cassis_anchor_candidate"]} == {
            "g01", "g05", "g06", "g08", "g09"
        }
        assert (by_id["g01"].scaffold, by_id["g01"].start, by_id["g01"].end) == ("ctg1", 1000, 7002)
        assert by_id["g02"].metadata["strand"] == -1
        assert by_id["g01"].metadata["domain_arrangement"] == "KS-AT-PP-C-A-PP"
        # No run manifest: the label carries no commit and the parser says so.
        assert all(bgc.method == "upstream:smips@unknown" for bgc in results)
        assert all(bgc.metadata["tool_version"] is None for bgc in results)
        assert "no _smips_runs.json manifest" in caplog.text
        # g10 (Prenyltransferase + KR) is in the domains table but gets no type upstream.
        instances = read_smips_anchor_domains(
            SMIPS_FIXTURES / "upstream_types" / "proteins.fasta.tsv.anchor_gene_domains.csv"
        )
        assert set(instances) == {f"g{i:02d}" for i in range(1, 11)}
        assert "g10" not in by_id

    def test_domain_cells_keep_the_commas_of_annotations(self):
        cell = (
            "name=KS, type=PKS, start=375, stop=935, ipr=IPR014030|IPR014031|IPR020841, "
            "annotation=Beta-ketoacyl synthase, C-terminal domain | Beta-ketoacyl synthase-like, "
            "N-terminal domain | Polyketide synthase, beta-ketoacyl synthase domain"
        )
        domain = parse_smips_domain_cell(cell)
        assert (domain.name, domain.domain_type, domain.start, domain.stop) == ("KS", "PKS", 375, 935)
        assert domain.iprs == ("IPR014030", "IPR014031", "IPR020841")
        assert domain.annotations == (
            "Beta-ketoacyl synthase, C-terminal domain",
            "Beta-ketoacyl synthase-like, N-terminal domain",
            "Polyketide synthase, beta-ketoacyl synthase domain",
        )
        with pytest.raises(ValueError, match="unrecognised smips.pl domain cell"):
            parse_smips_domain_cell("name=KS type=PKS")
        anchors = read_smips_anchor_genes(SMIPS_FIXTURES / "proteins.fasta.tsv.anchor_genes.csv")
        assert [a.gene_id for a in anchors] == SMIPS_REAL_ANCHORS
        assert anchors[0].domain_arrangement == "A:PP-TE"

    def test_a_strand_that_is_not_plus_or_minus_is_not_recorded_never_forward(self, tmp_path):
        """T183: the parser read `-1 if strand == "-" else 1`. The wrapper writes `+` / `-` only (it leaves a gene
        with no strand out of annotation.tsv), so a real run is unchanged; any other column is 0."""
        tool_dir = tmp_path / "smips"
        shutil.copytree(SMIPS_FIXTURES / "upstream_types", tool_dir)
        lines = (tool_dir / "annotation.tsv").read_text(encoding="utf-8").splitlines()
        lines[1] = lines[1][:-1] + "."  # g01: `+` -> `.`
        lines[2] = lines[2][:-1] + "?"  # g02: `-` -> `?`
        (tool_dir / "annotation.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")
        by_id = {bgc.original_id: bgc for bgc in SMIPSParser().parse(tool_dir, "synthetic")}
        assert (by_id["g01"].metadata["strand"], by_id["g02"].metadata["strand"]) == (0, 0)
        assert (by_id["g04"].metadata["strand"], by_id["g05"].metadata["strand"]) == (-1, 1)  # `-` and `+` as before

    def test_inconsistent_directories_fail_loudly(self, tmp_path):
        tool_dir = tmp_path / "smips"
        tool_dir.mkdir()
        assert SMIPSParser().can_parse(tool_dir) is False
        assert SMIPSParser().parse(tool_dir, "sample") == []
        for name in ("proteins.fasta.tsv.anchor_genes.csv", "proteins.fasta.tsv.anchor_gene_domains.csv"):
            shutil.copy(SMIPS_FIXTURES / "upstream_types" / name, tool_dir / name)
        assert SMIPSParser().can_parse(tool_dir) is True
        with pytest.raises(FileNotFoundError, match="no annotation.tsv"):
            SMIPSParser().parse(tool_dir, "sample")
        (tool_dir / "annotation.tsv").write_text("# gene\tcontig\tstart\tstop\tstrand\ng01\tctg1\t1\t900\t+\n")
        with pytest.raises(ValueError, match="'g02' .* is not listed in annotation.tsv"):
            SMIPSParser().parse(tool_dir, "sample")
        (tool_dir / "proteins.fasta.tsv.anchor_gene_domains.csv").write_text(
            "ID\tDomain\tStart\tStop\tIPR\tType\tAnnotation\ng01\tKS\t1\t2\tIPR014030\tPKS\tx\n"
        )
        with pytest.raises(ValueError, match="is not the smips.pl header"):
            read_smips_anchor_domains(tool_dir / "proteins.fasta.tsv.anchor_gene_domains.csv")
        assert SMIPS_ANCHOR_DOMAINS_HEADER[0] == "# ID"


# ------------------------------------------------------------------------------
# T141: metadata.tool_runs, what every parser that ran produced
# ------------------------------------------------------------------------------


class TestToolRuns:
    """``metadata.tool_runs`` is ``{tool: {"predictions": n, "notes": [...]}}`` for every parser
    that found its output: a tool that ran and called nothing is no longer only a name in
    ``tools_detected``. The real parsers run on real or CASSIS-shaped files."""

    SAMPLE = "SAMPLE_T141"
    NO_CLUSTER_NOTE = (
        "anchor G3: no cluster prediction (G3_all_predictions.csv has no rows); the run's own log, "
        "G3/cassis.log, says why (no motif, small contig, ...)"
    )

    @pytest.fixture
    def env(self, tmp_path: Path, monkeypatch) -> SimpleNamespace:
        return _consolidation_env(tmp_path, monkeypatch, self.SAMPLE)

    @staticmethod
    def _extract(sample: Path, name: str, known: set[str]) -> dict:
        runs: dict = {}
        ConsolidationEngine().extract_predictions(sample, name, known, tool_runs=runs)
        return runs

    def test_the_real_cassis_run_is_one_prediction_and_no_note(self, tmp_path):
        sample = tmp_path / "NC_007199.1"
        shutil.copytree(CASSIS_FIXTURES, sample / "cassis")
        runs = self._extract(sample, "NC_007199.1", {"NC_007199.1"})
        assert runs == {"CASSIS": {"predictions": 1, "notes": []}}

    def test_an_anchor_without_a_cluster_is_a_note_beside_the_anchor_that_gave_one(self, tmp_path):
        sample = tmp_path / "NC_007199.1"
        shutil.copytree(CASSIS_FIXTURES, sample / "cassis")
        quiet = sample / "cassis" / "AFUA_6G03480" / "CLUSTER"
        quiet.mkdir(parents=True)
        (quiet / "AFUA_6G03480_all_predictions.csv").write_text(CASSIS_PREDICTIONS_HEADER_LINE, encoding="utf-8")
        runs = self._extract(sample, "NC_007199.1", {"NC_007199.1"})
        assert runs == {
            "CASSIS": {
                "predictions": 1,
                "notes": [
                    "anchor AFUA_6G03480: no cluster prediction (AFUA_6G03480_all_predictions.csv has no rows); "
                    "the run's own log, AFUA_6G03480/cassis.log, says why (no motif, small contig, ...)"
                ],
            }
        }

    def test_a_tool_that_ran_and_called_nothing_is_listed_with_zero_predictions(self, env):
        _cassis_tool_dir(
            env.sample, annotation=SYNTHETIC_ANNOTATION, promoters=SYNTHETIC_PROMOTERS, predictions=""
        )
        report = consolidate_sample(
            sample_dir=env.sample, assembly_path=env.sample / "genome.gbk", run_mibig_blast=False
        )
        assert report.tools_detected == ["CASSIS", "antiSMASH_8"]  # the name alone could not say it called nothing
        assert report.metadata["tool_runs"] == {
            "antiSMASH_8": {"predictions": 1, "notes": []},
            "CASSIS": {"predictions": 0, "notes": [self.NO_CLUSTER_NOTE]},
        }
        assert report.metadata["total_raw_predictions"] == 1
        on_disk = json.loads((env.sample / "consolidated" / "fungi_bgc_consolidated.json").read_text("utf-8"))
        assert on_disk["metadata"]["tool_runs"] == report.metadata["tool_runs"]
        loaded = ConsolidatedSampleReport.model_validate(on_disk)  # the report still loads and round-trips
        assert loaded.metadata["tool_runs"]["CASSIS"]["predictions"] == 0

    def test_only_the_directories_that_were_read_are_listed(self, env):
        _cassis_tool_dir(
            env.sample, annotation=SYNTHETIC_ANNOTATION, promoters=SYNTHETIC_PROMOTERS, predictions=""
        )
        report = consolidate_sample(
            sample_dir=env.sample, assembly_path=env.sample / "genome.gbk", run_mibig_blast=False,
            only=["antismash"],
        )
        assert report.metadata["tool_runs"] == {"antiSMASH_8": {"predictions": 1, "notes": []}}

    def test_an_icsbgc_scan_that_found_no_anchor_is_zero_predictions_with_its_reason(self, tmp_path):
        """The real default run on NC_007199.1 (Af293 chromosome 6) wrote ``[]``: icsbgc ran, 0 anchors."""
        sample = tmp_path / "NC_007199.1"
        (sample / "icsbgc").mkdir(parents=True)
        (sample / "icsbgc" / "NC_007199.1_ics_summary.json").write_text("[]", encoding="utf-8")
        (sample / "icsbgc" / "NC_007199.1_ics_summary.tsv").write_text("cluster_id\tcontig\n", encoding="utf-8")
        runs = self._extract(sample, "NC_007199.1", {"NC_007199.1"})
        assert runs == {
            "icsbgc": {
                "predictions": 0,
                "notes": [
                    "NC_007199.1_ics_summary.json holds no locus: the PF05141 anchor scan found no anchor "
                    "gene, so cassis.pl had no locus to delimit"
                ],
            }
        }
        # A summary with a locus has no note.
        (sample / "icsbgc" / "NC_007199.1_ics_summary.json").write_text(
            json.dumps([{"cluster_id": "ics_001", "contig": "NC_007199.1", "start": 100, "end": 400, "anchor_locus_tag": "G"}]),
            encoding="utf-8",
        )
        assert self._extract(sample, "NC_007199.1", {"NC_007199.1"}) == {"icsbgc": {"predictions": 1, "notes": []}}

    def test_a_sample_with_no_tool_output_has_an_empty_record_not_a_missing_one(self, tmp_path):
        sample = tmp_path / "EMPTY"
        sample.mkdir()
        assert self._extract(sample, "EMPTY", {"EMPTY"}) == {}

    def test_the_default_call_changes_nothing_for_callers_that_do_not_ask(self, tmp_path):
        sample = tmp_path / "NC_007199.1"
        shutil.copytree(CASSIS_FIXTURES, sample / "cassis")
        raw_bgcs, captains, tools = ConsolidationEngine().extract_predictions(sample, "NC_007199.1", {"NC_007199.1"})
        assert (len(raw_bgcs), captains, tools) == (1, [], ["CASSIS"])

    def test_a_report_written_before_t141_has_no_tool_runs_and_still_loads(self, env):
        report = consolidate_sample(
            sample_dir=env.sample, assembly_path=env.sample / "genome.gbk", run_mibig_blast=False
        )
        raw = json.loads((env.sample / "consolidated" / "fungi_bgc_consolidated.json").read_text("utf-8"))
        del raw["metadata"]["tool_runs"]
        assert "tool_runs" not in ConsolidatedSampleReport.model_validate(raw).metadata
        assert report.metadata["tool_runs"] == {"antiSMASH_8": {"predictions": 1, "notes": []}}


# ------------------------------------------------------------------------------
# T149: the antiSMASH parser names the files it could not read
# ------------------------------------------------------------------------------


class TestAntiSMASHParserNamesTheFilesItCouldNotRead:
    """A region GenBank or a JSON report that cannot be read used to vanish: the BGC was kept with
    no genes, or the region was not a BGC at all, and ``Parsed N prediction(s)`` could be read as
    "every region". ``AntiSMASHParser.run_notes()`` now names each file with the error, and says what
    it cost; the consolidation records the sentences in ``metadata.tool_runs`` (T141). Truncated
    inputs are cut from the real antiSMASH 8.0.4 files of ``tests/fixtures/antismash``: a cut inside
    the feature table is what Biopython rejects (``ValueError``), an empty file it silently yields no
    record for."""

    GBK = "NC_007199.1.region001.gbk"
    JSON = "NC_007199.1_gliotoxin_slice.json"
    LOST = "region001 keeps the coordinates and class the antiSMASH JSON gives, but its genes, core genes and domains are missing"

    @staticmethod
    def _cut(path: Path, fraction: float) -> None:
        data = path.read_bytes()
        path.write_bytes(data[: int(len(data) * fraction)])

    @pytest.fixture
    def as_dir(self, tmp_path: Path) -> Path:
        """The real report and region GenBank, copied."""
        target = tmp_path / "antismash"
        shutil.copytree(ANTISMASH_FIXTURES, target, ignore=shutil.ignore_patterns("README.md"))
        return target

    def test_the_real_output_parses_with_no_note_and_no_warning(self, as_dir, caplog):
        parser = AntiSMASHParser()
        with caplog.at_level(logging.WARNING):
            [bgc] = parser.parse(as_dir, "AF293")
            assert parser.run_notes() == []
            (as_dir / self.JSON).unlink()  # the GenBank-only route of the same output
            [from_gbk] = parser.parse(as_dir, "AF293")
        assert parser.run_notes() == []
        assert bgc.core_genes == from_gbk.core_genes == ["AFUA_6G09610", "AFUA_6G09660", "AFUA_6G09770"]
        assert [r for r in caplog.records if r.name == "funsuite_bgc_np.consolidation.parsers.antismash"] == []

    def test_a_truncated_region_genbank_with_its_json_keeps_the_bgc_and_says_it_has_no_genes(self, as_dir, caplog):
        self._cut(as_dir / self.GBK, 0.33)
        parser = AntiSMASHParser()
        with caplog.at_level(logging.WARNING):
            [bgc] = parser.parse(as_dir, "AF293")
        assert (bgc.original_id, bgc.start, bgc.end, bgc.raw_class) == ("region001", 9538, 110042, "NRPS, terpene")
        assert (bgc.core_genes, bgc.all_genes, bgc.domains, bgc.gene_annotations) == ([], [], [], {})
        assert bgc.mibig_top_hit is not None  # what the JSON holds is kept
        assert bgc.gbk_path == as_dir / self.GBK  # so MIBiG and BiG-SCAPE report the file (T114)
        [note] = parser.run_notes()
        assert note.startswith(f"{self.GBK} cannot be parsed (ValueError: ")
        assert note.endswith(f": {self.LOST}")
        assert "\n" not in note
        # the same sentence reaches a command-line reader through the module's logger, once
        assert [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING] == [f"antiSMASH: {note}"]
        # the notes are those of the last parse
        shutil.copy(ANTISMASH_FIXTURES / self.GBK, as_dir / self.GBK)
        assert parser.parse(as_dir, "AF293")[0].core_genes and parser.run_notes() == []

    @pytest.mark.parametrize(
        "content, why",
        [(b"", "holds no GenBank record (it is empty or not a GenBank file)"), (b"not a genbank file\n", "holds no GenBank record")],
    )
    def test_an_empty_or_non_genbank_region_file_is_named_too(self, as_dir, content, why):
        (as_dir / self.GBK).write_bytes(content)
        parser = AntiSMASHParser()
        [bgc] = parser.parse(as_dir, "AF293")
        assert bgc.core_genes == [] and (bgc.start, bgc.end) == (9538, 110042)
        [note] = parser.run_notes()
        assert note.startswith(f"{self.GBK} {why}") and note.endswith(self.LOST)

    def test_a_region_genbank_the_json_lists_but_the_directory_lacks_is_named_too(self, as_dir):
        (as_dir / self.GBK).unlink()
        parser = AntiSMASHParser()
        [bgc] = parser.parse(as_dir, "AF293")
        assert bgc.gbk_path is None and bgc.all_genes == []
        assert parser.run_notes() == [f"{self.GBK} is not next to {self.JSON}: {self.LOST}"]

    def test_a_region_nothing_else_lists_is_named_as_dropped_and_the_others_are_unchanged(self, as_dir):
        (as_dir / self.JSON).unlink()
        second = as_dir / "NC_007199.1.region002.gbk"
        shutil.copy(as_dir / self.GBK, second)
        self._cut(second, 0.33)
        parser = AntiSMASHParser()
        results = parser.parse(as_dir, "AF293")
        assert [b.original_id for b in results] == ["NC_007199.1.region001"]  # the count of the silent version
        assert results[0].core_genes == ["AFUA_6G09610", "AFUA_6G09660", "AFUA_6G09770"]
        [note] = parser.run_notes()
        assert note.startswith("NC_007199.1.region002.gbk cannot be parsed (ValueError: ")
        assert note.endswith(": the region is dropped, as no readable antiSMASH JSON lists it")

    def test_a_truncated_json_is_named_and_the_fallback_to_the_region_genbanks_says_so(self, as_dir):
        self._cut(as_dir / self.JSON, 0.33)
        parser = AntiSMASHParser()
        [bgc] = parser.parse(as_dir, "AF293")
        assert bgc.original_id == "NC_007199.1.region001"  # read from the GenBank: named after its file
        assert bgc.core_genes == ["AFUA_6G09610", "AFUA_6G09660", "AFUA_6G09770"] and bgc.mibig_top_hit is None
        notes = parser.run_notes()
        assert len(notes) == 2
        assert notes[0].startswith(f"{self.JSON} cannot be read (JSONDecodeError: ")
        assert notes[1].startswith("the antiSMASH JSON above could not be read, so the 1 region GenBank file(s) were read instead")
        assert "KnownClusterBlast hit that only the JSON holds are missing" in notes[1]

    def test_an_empty_json_is_named_as_empty(self, as_dir):
        (as_dir / self.JSON).write_bytes(b"")
        parser = AntiSMASHParser()
        assert len(parser.parse(as_dir, "AF293")) == 1
        assert parser.run_notes()[0] == f"{self.JSON} is empty (0 bytes)"

    def test_a_truncated_json_beside_no_region_genbank_says_that_no_region_was_read(self, as_dir):
        self._cut(as_dir / self.JSON, 0.33)
        (as_dir / self.GBK).unlink()
        parser = AntiSMASHParser()
        assert parser.parse(as_dir, "AF293") == []
        notes = parser.run_notes()
        assert notes[0].startswith(f"{self.JSON} cannot be read (JSONDecodeError: ")
        assert notes[1] == "the antiSMASH JSON above could not be read and no region GenBank file is beside it, so no region was read"

    def test_a_report_that_parses_but_holds_a_malformed_area_is_named_and_its_region_notes_are_dropped(self, as_dir):
        report = json.loads((as_dir / self.JSON).read_text("utf-8"))
        report["records"][0]["areas"][0]["start"] = "not-a-number"
        (as_dir / self.JSON).write_text(json.dumps(report), encoding="utf-8")
        self._cut(as_dir / self.GBK, 0.33)  # the JSON path would have noted this file as kept without genes
        parser = AntiSMASHParser()
        assert parser.parse(as_dir, "AF293") == []  # the cut region GenBank is dropped: nothing else lists it
        notes = parser.run_notes()
        assert notes[0].startswith(f"{self.JSON} is not a readable antiSMASH report (ValueError: invalid literal for int()")
        assert notes[1].startswith("the antiSMASH JSON above could not be read, so the 1 region GenBank")
        assert notes[2].endswith("the region is dropped, as no readable antiSMASH JSON lists it")
        assert not any(self.LOST in n for n in notes)

    @pytest.mark.filterwarnings("ignore::Bio.BiopythonParserWarning")
    def test_a_region_cut_inside_its_sequence_keeps_every_gene_and_needs_no_note(self, as_dir):
        """Biopython still parses it (a ``BiopythonParserWarning`` only) and every feature precedes
        the sequence: nothing this parser reads is lost, so there is nothing to name."""
        intact = AntiSMASHParser().parse(as_dir, "AF293")[0]
        self._cut(as_dir / self.GBK, 0.95)
        parser = AntiSMASHParser()
        [cut] = parser.parse(as_dir, "AF293")
        assert (cut.core_genes, cut.all_genes, cut.domains) == (intact.core_genes, intact.all_genes, intact.domains)
        assert parser.run_notes() == []

    def test_the_notes_reach_the_report_beside_the_count(self, as_dir, tmp_path):
        """``Parsed 1 prediction(s)`` is no longer all the report says: the tool run carries the note."""
        sample = tmp_path / "NC_007199.1"
        sample.mkdir()
        shutil.move(as_dir, sample / "antismash")
        self._cut(sample / "antismash" / self.GBK, 0.33)
        runs: dict = {}
        _bgcs, _captains, tools = ConsolidationEngine().extract_predictions(
            sample, "NC_007199.1", {"NC_007199.1"}, tool_runs=runs
        )
        assert tools == ["antiSMASH_8"]
        assert runs["antiSMASH_8"]["predictions"] == 1
        [note] = runs["antiSMASH_8"]["notes"]
        assert note.startswith(f"{self.GBK} cannot be parsed (ValueError: ") and note.endswith(self.LOST)


# ------------------------------------------------------------------------------
# T166: the FunBGCeX and icsbgc parsers name the rows and summaries they could not read
# ------------------------------------------------------------------------------


class TestFunBGCeXParserNamesTheRowsItDrops:
    """A row of ``allBGCs.csv`` whose position is not an integer used to vanish: three rows with a bad
    second one gave two predictions, no note and ``Parsed 2 prediction(s)``. ``FunBGCeXParser.run_notes()``
    now names the row and the field; the consolidation records the sentence in
    ``metadata.tool_runs["FunBGCeX"].notes`` (T141). The intact file is the real FunBGCeX 1.0.1 output of
    ``tests/fixtures/funbgcex``; its header is the one every spoiled file here is built on. Each tool directory also
    holds the fixture's trimmed real ``<genome>_analysis.csv`` (T327), and a synthetic row has the span and the class of
    the real ``BGC7`` (one NRPS core protein, ``AFUA_6G09610``), so its core call is a real one and only the spoiled
    field makes a note."""

    REAL = FUNBGCEX_FIXTURES / "allBGCs.csv"
    HEADER = REAL.read_text(encoding="utf-8").splitlines()[0] + "\n"
    LOGGER = "funsuite_bgc_np.consolidation.parsers.funbgcex"

    @classmethod
    def _row(cls, number: int, start: str = "2334637", end: str = "2344096") -> str:
        return (
            f"{number - 1},Aspergillus fumigatus Af293,B{number},NC_007199,{start},{end},L1,L2,3,NRPS,-,-,-,-,-,"
            '"[L1: none]"\n'
        )

    @staticmethod
    def _tool_dir(tmp_path: Path, csv_text: str) -> Path:
        tool_dir = tmp_path / "funbgcex"
        tool_dir.mkdir()
        (tool_dir / "funbgcex_manifest.json").write_text('{"version": "1.0.1"}', encoding="utf-8")
        (tool_dir / "allBGCs.csv").write_text(csv_text, encoding="utf-8")
        shutil.copytree(FUNBGCEX_FIXTURES / "results", tool_dir / "results")
        return tool_dir

    def test_the_real_output_parses_whole_with_no_note_and_no_warning(self, tmp_path, caplog):
        tool_dir = self._tool_dir(tmp_path, self.REAL.read_text(encoding="utf-8"))
        parser = FunBGCeXParser()
        with caplog.at_level(logging.WARNING):
            bgcs = parser.parse(tool_dir, "NC_007199.1")
        assert [b.original_id for b in bgcs] == [f"BGC{n}" for n in range(1, 11)]
        assert (bgcs[3].start, bgcs[3].end) == (1459745, 1472829)
        assert parser.run_notes() == []
        assert [r for r in caplog.records if r.name == self.LOGGER] == []

    def test_three_rows_with_a_bad_second_one_give_two_predictions_and_a_note_naming_it(self, tmp_path, caplog):
        tool_dir = self._tool_dir(tmp_path, self.HEADER + self._row(1) + self._row(2, start="abc") + self._row(3))
        parser = FunBGCeXParser()
        assert parser.run_notes() == []  # nothing parsed yet
        with caplog.at_level(logging.WARNING):
            bgcs = parser.parse(tool_dir, "s")
        assert [b.original_id for b in bgcs] == ["B1", "B3"]
        assert parser.run_notes() == ["allBGCs.csv row B2 is not a prediction: Start position 'abc' is not an integer"]
        # the same sentence on the logger, beside the run's "Parsed N prediction(s)" line
        assert [r.getMessage() for r in caplog.records if r.name == self.LOGGER] == [
            f"FunBGCeX: {parser.run_notes()[0]}"
        ]

    @pytest.mark.parametrize(
        ("start", "end", "field", "value"),
        [
            ("1000", "x9", "End position", "'x9'"),
            ("", "9000", "Start position", "''"),
            ("1000.0", "9000", "Start position", "'1000.0'"),
            ("1e3", "9000", "Start position", "'1e3'"),
        ],
    )
    def test_the_note_names_the_field_and_its_value(self, tmp_path, start, end, field, value):
        tool_dir = self._tool_dir(tmp_path, self.HEADER + self._row(1) + self._row(2, start, end))
        parser = FunBGCeXParser()
        assert [b.original_id for b in parser.parse(tool_dir, "s")] == ["B1"]
        assert parser.run_notes() == [f"allBGCs.csv row B2 is not a prediction: {field} {value} is not an integer"]

    def test_the_real_file_with_one_position_spoiled_keeps_every_other_row_as_it_was(self, tmp_path):
        real_text = self.REAL.read_text(encoding="utf-8")
        intact = FunBGCeXParser().parse(self._tool_dir(tmp_path, real_text), "s")
        spoiled_text = real_text.replace(",BGC4,NC_007199,1459745,", ",BGC4,NC_007199,abc,")
        assert spoiled_text != real_text
        spoiled_dir = tmp_path / "spoiled"
        spoiled_dir.mkdir()
        parser = FunBGCeXParser()
        spoiled = parser.parse(self._tool_dir(spoiled_dir, spoiled_text), "s")
        assert spoiled == [b for b in intact if b.original_id != "BGC4"]
        assert parser.run_notes() == ["allBGCs.csv row BGC4 is not a prediction: Start position 'abc' is not an integer"]

    def test_two_bad_rows_are_two_notes_in_file_order_and_a_second_parse_starts_clean(self, tmp_path):
        bad = self._tool_dir(tmp_path, self.HEADER + self._row(1, start="a") + self._row(2) + self._row(3, end="b"))
        parser = FunBGCeXParser()
        assert [b.original_id for b in parser.parse(bad, "s")] == ["B2"]
        assert parser.run_notes() == [
            "allBGCs.csv row B1 is not a prediction: Start position 'a' is not an integer",
            "allBGCs.csv row B3 is not a prediction: End position 'b' is not an integer",
        ]
        good_dir = tmp_path / "good"
        good_dir.mkdir()
        good = self._tool_dir(good_dir, self.HEADER + self._row(1))
        assert len(parser.parse(good, "s")) == 1 and parser.run_notes() == []

    @pytest.mark.parametrize(
        ("cut_row", "first_missing"),
        [
            ("1,Aspergillus fumigatus Af293,B2,NC_007199", "Start position"),
            ("1,Aspergillus fumigatus Af293,B2,NC_007199,1000", "End position"),
            ("1,Aspergillus fumigatus Af293,B2,NC_007199,1000,9000", "Locus tag start"),
            ("1,Aspergillus fumigatus Af293,B2,NC_007199,1000,9000,L1,L2,3", "Core enzymes"),
        ],
    )
    def test_a_row_cut_short_is_named_not_a_crash(self, tmp_path, cut_row, first_missing):
        """``csv.DictReader`` gives ``None`` for the columns a short row lacks; ``int(None)`` and
        ``None.strip()`` raised ``TypeError`` / ``AttributeError`` and stopped the whole consolidation."""
        tool_dir = self._tool_dir(tmp_path, self.HEADER + self._row(1) + cut_row)
        parser = FunBGCeXParser()
        assert [b.original_id for b in parser.parse(tool_dir, "s")] == ["B1"]
        assert parser.run_notes() == [
            f'allBGCs.csv row B2 is not a prediction: the row ends before its "{first_missing}" column'
        ]

    def test_the_note_reaches_the_report_beside_the_count(self, tmp_path):
        sample = tmp_path / "NC_007199.1"
        sample.mkdir()
        self._tool_dir(sample, self.HEADER + self._row(1) + self._row(2, start="abc") + self._row(3))
        runs: dict = {}
        _bgcs, _captains, tools = ConsolidationEngine().extract_predictions(
            sample, "NC_007199.1", {"NC_007199.1"}, tool_runs=runs
        )
        assert tools == ["FunBGCeX"]
        assert runs == {
            "FunBGCeX": {
                "predictions": 2,
                "notes": ["allBGCs.csv row B2 is not a prediction: Start position 'abc' is not an integer"],
            }
        }



# ------------------------------------------------------------------------------
# T327: FunBGCeX's core genes are the proteins it calls core, not its class label
# ------------------------------------------------------------------------------


class TestFunBGCeXCoreGenesAreGenes:
    """Before T327 the parser wrote ``core_genes = [<Core enzymes>]``: the BGC's class label (``NRPS, chimeric TS``),
    which no gene carries, so the report held no FunBGCeX core gene. FunBGCeX 1.0.1 calls its core proteins one by one in
    ``results/<genome>_results/CSVs/<genome>_analysis.csv``; the parser now gives each BGC the core proteins of that file
    inside its span (upstream's ``BGfinder.DefineBoundary`` rule) and keeps the label in ``raw_class``. The intact files
    are the real FunBGCeX 1.0.1 output of ``tests/fixtures/funbgcex`` (A. fumigatus Af293 chromosome 6; the analysis file
    trimmed to the proteins of the ten spans and their neighbours, README there)."""

    #: The core proteins of each BGC of the real run, as its analysis file calls them (every one of the 14 the file calls
    #: core lies in a BGC), with the classes FunBGCeX wrote: they make up each row's ``Core enzymes`` exactly.
    EXPECTED = {
        "BGC1": {"AFUA_6G00460": ["TC (Pyr4)"]},
        "BGC2": {"AFUA_6G00690": ["RiPP PP"]},
        "BGC3": {"AFUA_6G03480": ["NRPS-like"]},
        "BGC4": {"AFUA_6G06710": ["TC (SHC/OSC)"]},
        "BGC5": {"AFUA_6G07240": ["PT (UbiA)"]},
        "BGC6": {"AFUA_6G08560": ["NRPS-like"]},
        "BGC7": {"AFUA_6G09610": ["NRPS"]},
        "BGC8": {"AFUA_6G09660": ["NRPS"], "AFUA_6G09770": ["chimeric TS"]},
        "BGC9": {"AFUA_6G12050": ["NRPS"], "AFUA_6G12080": ["NRPS"]},
        "BGC10": {"AFUA_6G13930": ["HR-PKS"], "AFUA_6G13950": ["TC (Pyr4)"], "AFUA_6G13980": ["PT (UbiA)"]},
    }
    ANALYSIS = Path("results") / "NC_007199.1_results" / "CSVs" / "NC_007199.1_analysis.csv"

    def _tool_dir(self, tmp_path: Path, allbgcs: str | None = None, analysis: str | None | bool = None) -> Path:
        """A copy of the real output; ``allbgcs`` / ``analysis`` replace a file's text (``analysis=False``: no file)."""
        tool_dir = tmp_path / "funbgcex"
        shutil.copytree(FUNBGCEX_FIXTURES, tool_dir, ignore=shutil.ignore_patterns("*.md", "*.py"))
        (tool_dir / "funbgcex_manifest.json").write_text('{"version": "1.0.1"}', encoding="utf-8")
        if allbgcs is not None:
            (tool_dir / "allBGCs.csv").write_text(allbgcs, encoding="utf-8")
        if analysis is False:
            shutil.rmtree(tool_dir / "results")
        elif analysis is not None:
            (tool_dir / self.ANALYSIS).write_text(analysis, encoding="utf-8")
        return tool_dir

    def _analysis_text(self) -> str:
        return (FUNBGCEX_FIXTURES / self.ANALYSIS).read_text(encoding="utf-8")

    def test_each_bgc_names_its_core_proteins_and_keeps_its_class_label(self, tmp_path):
        parser = FunBGCeXParser()
        bgcs = parser.parse(self._tool_dir(tmp_path), "NC_007199.1", known_scaffolds={"NC_007199.1"})
        assert {b.original_id: b.metadata["core_labels"] for b in bgcs} == self.EXPECTED
        for bgc in bgcs:
            assert bgc.core_genes == list(self.EXPECTED[bgc.original_id]), "the file's order: genome order"
            evidence = bgc.to_evidence()
            assert evidence.metadata["core_genes"] == bgc.core_genes and evidence.raw_class == bgc.raw_class
        assert next(b for b in bgcs if b.original_id == "BGC8").raw_class == "NRPS, chimeric TS"
        assert parser.run_notes() == []

    def test_the_classes_found_are_the_core_enzymes_of_every_row(self, tmp_path):
        """Upstream builds a row's ``Core enzymes`` from the ``core`` of the CDSs of its GenBank slice: the parser's rule
        reproduces every row of the real run, duplicates included (``NRPS, NRPS``)."""
        from collections import Counter

        from funsuite_bgc_np.consolidation.parsers.funbgcex import split_core_labels

        for bgc in FunBGCeXParser().parse(self._tool_dir(tmp_path), "s"):
            found = [label for labels in bgc.metadata["core_labels"].values() for label in labels]
            assert Counter(found) == Counter(split_core_labels(bgc.raw_class)), bgc.original_id

    def test_without_the_analysis_file_no_core_gene_and_a_note(self, tmp_path):
        parser = FunBGCeXParser()
        bgcs = parser.parse(self._tool_dir(tmp_path, analysis=False), "s")
        assert len(bgcs) == 10 and all(b.core_genes == [] and "core_labels" not in b.metadata for b in bgcs)
        assert all("core_genes" not in b.to_evidence().metadata for b in bgcs), "never the class label again"
        assert parser.run_notes() == [
            "no <genome>_analysis.csv below funbgcex/results (FunBGCeX writes it with --csv): the core genes of its 10 "
            "BGC(s) are not recorded; each keeps its 'Core enzymes' class in raw_class"
        ]

    def test_a_protein_that_crosses_the_span_is_not_a_core_gene_and_the_mismatch_is_said(self, tmp_path):
        """AFUA_6G09610 ends at 2343356; a BGC7 that ends before it does not hold it (Biopython's slice keeps only the
        features wholly inside, so upstream would not have counted it either)."""
        allbgcs = (FUNBGCEX_FIXTURES / "allBGCs.csv").read_text(encoding="utf-8")
        spoiled = allbgcs.replace(",BGC7,NC_007199,2334637,2344096,", ",BGC7,NC_007199,2334637,2343355,")
        assert spoiled != allbgcs
        parser = FunBGCeXParser()
        bgcs = {b.original_id: b for b in parser.parse(self._tool_dir(tmp_path, allbgcs=spoiled), "s")}
        assert bgcs["BGC7"].core_genes == [] and bgcs["BGC7"].metadata["core_labels"] == {}
        assert {k: b.metadata["core_labels"] for k, b in bgcs.items() if k != "BGC7"} == {
            k: v for k, v in self.EXPECTED.items() if k != "BGC7"
        }
        assert parser.run_notes() == [
            "allBGCs.csv row BGC7 names the core enzymes 'NRPS', but the core proteins of NC_007199.1_analysis.csv "
            "inside its span give 'none': its core genes are recorded as the analysis file gives them"
        ]

    def test_a_class_the_analysis_file_changes_is_recorded_as_the_file_gives_it(self, tmp_path):
        text = self._analysis_text()
        spoiled = text.replace(",AFUA_6G00460,NC_007199,117858,118698,249,1,TC (Pyr4),", ",AFUA_6G00460,NC_007199,117858,118698,249,1,TC (UbiA),")
        assert spoiled != text
        parser = FunBGCeXParser()
        bgcs = {b.original_id: b for b in parser.parse(self._tool_dir(tmp_path, analysis=spoiled), "s")}
        assert bgcs["BGC1"].metadata["core_labels"] == {"AFUA_6G00460": ["TC (UbiA)"]}
        assert parser.run_notes() == [
            "allBGCs.csv row BGC1 names the core enzymes 'TC (Pyr4)', but the core proteins of NC_007199.1_analysis.csv "
            "inside its span give 'TC (UbiA)': its core genes are recorded as the analysis file gives them"
        ]

    def test_a_protein_on_another_scaffold_is_not_a_core_gene(self, tmp_path):
        """The span is a span on the BGC's scaffold: the same coordinates on another record hold none of its proteins."""
        text = self._analysis_text()
        spoiled = text.replace(",AFUA_6G00460,NC_007199,", ",AFUA_6G00460,NC_007198,")
        assert spoiled != text
        parser = FunBGCeXParser()
        bgcs = {b.original_id: b for b in parser.parse(self._tool_dir(tmp_path, analysis=spoiled), "s")}
        assert bgcs["BGC1"].core_genes == []
        assert parser.run_notes() == [
            "allBGCs.csv row BGC1 names the core enzymes 'TC (Pyr4)', but the core proteins of NC_007199.1_analysis.csv "
            "inside its span give 'none': its core genes are recorded as the analysis file gives them"
        ]

    def test_a_core_protein_funbgcex_named_itself_is_said(self, tmp_path):
        """``SeqHandling.AddLocusTag`` names a CDS without a ``/locus_tag`` ``PROTEIN`` + six digits; the consolidation keys
        genes by ``/locus_tag``, so the call reaches no gene unless the input names a CDS so: a note, the id kept."""
        text = self._analysis_text().replace("AFUA_6G00690", "PROTEIN000012")
        parser = FunBGCeXParser()
        bgcs = {b.original_id: b for b in parser.parse(self._tool_dir(tmp_path, analysis=text), "s")}
        assert bgcs["BGC2"].core_genes == ["PROTEIN000012"]
        assert parser.run_notes() == [
            "core protein PROTEIN000012 (RiPP PP) of BGC2 has the id FunBGCeX gives a CDS without a /locus_tag "
            "(SeqHandling.AddLocusTag); the consolidation keys its genes by /locus_tag, so unless the input names a CDS "
            "so, no gene carries this call"
        ]

    def test_an_unreadable_analysis_file_is_named_not_a_crash(self, tmp_path):
        header, *rows = self._analysis_text().splitlines(keepends=True)
        no_core = header.replace(",core,", ",kern,")
        parser = FunBGCeXParser()
        bgcs = parser.parse(self._tool_dir(tmp_path, analysis=no_core + "".join(rows)), "s")
        assert len(bgcs) == 10 and all(b.core_genes == [] for b in bgcs)
        assert parser.run_notes()[0] == (
            "FunBGCeX analysis file NC_007199.1_analysis.csv could not be read (ValueError: not a FunBGCeX analysis "
            "file: the column(s) core are missing); the per-protein core classes and domain orders it holds are missing"
        )
        # every BGC then misses its classes, and says so
        assert len(parser.run_notes()) == 11 and all("give 'none'" in note for note in parser.run_notes()[1:])

    def test_the_core_genes_reach_the_consolidated_genes(self, tmp_path):
        """Through the merger, as every miner's core genes do: ``is_core``, a ``core_enzyme`` origin with FunBGCeX's method;
        a gene of the span FunBGCeX does not call core keeps no FunBGCeX core origin."""
        bgcs = FunBGCeXParser().parse(self._tool_dir(tmp_path), "NC_007199.1", known_scaffolds={"NC_007199.1"})
        with open(FUNBGCEX_FIXTURES / self.ANALYSIS, encoding="utf-8", newline="") as handle:
            proteins = list(csv.DictReader(handle))
        record = _ncbi_record("NC_007199", 1, max(int(p["end"]) for p in proteins) + 10)
        record.features = [
            SeqFeature(FeatureLocation(int(p["start"]), int(p["end"]), strand=1), type="CDS", qualifiers={"locus_tag": [p["locus_tag"]]})
            for p in proteins
        ]
        merged = ConsensusMerger().merge(raw_bgcs=bgcs, assembly_record={"NC_007199.1": record})
        core = {tag for labels in self.EXPECTED.values() for tag in labels}
        seen: set[str] = set()
        for bgc in merged:
            for gene in bgc.genes:
                fun = [o for o in gene.origins if o.tool_name == "FunBGCeX" and o.metadata.get("role") == "core_enzyme"]
                if gene.locus_tag in core:
                    seen.add(gene.locus_tag)
                    assert gene.is_core and [o.method for o in fun] == ["upstream:funbgcex@1.0.1"], gene.locus_tag
                else:
                    assert not fun and not gene.is_core, gene.locus_tag
        assert seen == core



# ------------------------------------------------------------------------------
# T372: FunBGCeX's own RiPP precursor call, read from its analysis file value for value
# ------------------------------------------------------------------------------


class TestFunBGCeXRippPrecursorCall:
    """FunBGCeX 1.0.1 calls a protein ``RiPP PP`` (``BGfinder.RiPPppFinder``) and writes, in the same
    ``<genome>_analysis.csv`` consolidation reads its core calls from (T327), the repeat it found with its count, and for
    every protein its ``Pfam`` names and closest FunBGCs protein. ``funbgcex_ripp_call`` turns the proteins of one cluster
    into the call a RiPP record without an antiSMASH region carries (decision 42): the precursor, its repeat and count,
    the cluster's UstY homologues (FunBGCeX's own ``withUstY`` test), nothing computed. The intact file is the real run
    of ``tests/fixtures/funbgcex`` (BGC2 of Af293 chromosome 6 is FunBGCeX's RiPP cluster)."""

    ANALYSIS = TestFunBGCeXCoreGenesAreGenes.ANALYSIS
    METHOD = "upstream:funbgcex@1.0.1"
    BGC2 = ("NC_007199", 173570, 176207)  # allBGCs.csv: Scaffold, Start position, End position

    #: What the real file writes for BGC2, as a reader of the CSV sees it (checked against the raw rows below).
    EXPECTED_BGC2 = {
        "funbgcex_bgc": "BGC2",
        "precursors": [
            {
                "locus_tag": "AFUA_6G00690",
                "length": 213,
                "repeated_sequence": "DEEPSPTTTCTETETPTPANYGDYGDYGNYGQYGDYGHYKR",
                "repeat_count": 3,
                "not_recorded": {},
            }
        ],
        "usty_homologues": [
            {
                "locus_tag": "AFUA_6G00680",
                "funbgcex_pfam": ["UstYa"],
                "homologue": {"name": "DUF3328 protein ApgYe", "accession": "FBGC00813", "identity": 30.0},
                "not_recorded": {},
            }
        ],
        "not_recorded": {},
        "source_file": "NC_007199.1_analysis.csv",
        "method": "upstream:funbgcex@1.0.1",
    }

    def _table(self, tmp_path: Path, text: str | None = None):
        from funsuite_bgc_np.consolidation.parsers.funbgcex import read_funbgcex_table

        tool_dir = tmp_path / f"funbgcex{len(list(tmp_path.glob('funbgcex*')))}"  # one copy per call
        shutil.copytree(FUNBGCEX_FIXTURES, tool_dir, ignore=shutil.ignore_patterns("*.md", "*.py"))
        if text is not None:
            (tool_dir / self.ANALYSIS).write_text(text, encoding="utf-8")
        return read_funbgcex_table(tool_dir)

    def _call(self, table, span=BGC2, name="BGC2"):
        from funsuite_bgc_np.consolidation.parsers.funbgcex import funbgcex_ripp_call

        scaffold, start, end = span
        rows = [r for r in table.rows if r.scaffold == scaffold and start <= r.start and r.end <= end]
        return funbgcex_ripp_call(name, rows, self.METHOD)

    def _text(self) -> str:
        return (FUNBGCEX_FIXTURES / self.ANALYSIS).read_text(encoding="utf-8")

    def test_the_real_ripp_cluster_gives_the_precursor_its_repeat_and_its_usty_homologue(self, tmp_path):
        table = self._table(tmp_path)
        assert table.problems == []
        assert self._call(table).model_dump() == self.EXPECTED_BGC2

    def test_every_value_is_the_one_the_file_writes(self, tmp_path):
        """An independent read of the two rows with the csv module: nothing is reworded, rounded or recomputed."""
        with open(FUNBGCEX_FIXTURES / self.ANALYSIS, encoding="utf-8", newline="") as handle:
            rows = {row["locus_tag"]: row for row in csv.DictReader(handle)}
        call = self._call(self._table(tmp_path))
        (precursor,) = call.precursors
        raw = rows[precursor.locus_tag]
        assert raw["core"] == "RiPP PP"
        assert (str(precursor.length), precursor.repeated_sequence, str(precursor.repeat_count)) == (
            raw["length"], raw["repeated_sequence"], raw["repeat_count"]
        )
        (usty,) = call.usty_homologues
        raw = rows[usty.locus_tag]
        assert ", ".join(usty.funbgcex_pfam) == raw["Pfam"]
        assert (usty.homologue.name, usty.homologue.accession, str(usty.homologue.identity)) == (
            raw["known_homologue full name"], raw["known_homologue FBGC or FPROT ID"], raw["known_homologue_identity"]
        )

    def test_no_other_cluster_of_the_real_run_has_a_call(self, tmp_path):
        """Only BGC2 holds a ``RiPP PP`` protein; every other cluster's call is ``None`` (its UstY-free proteins are not read)."""
        table = self._table(tmp_path)
        with open(FUNBGCEX_FIXTURES / "allBGCs.csv", encoding="utf-8", newline="") as handle:
            spans = {r["BGC no."]: (r["Scaffold"], int(r["Start position"]), int(r["End position"])) for r in csv.DictReader(handle)}
        calls = {name: self._call(table, span, name) for name, span in spans.items()}
        assert [name for name, call in calls.items() if call is not None] == ["BGC2"]

    def test_a_precursor_funbgcex_reset_is_no_precursor(self, tmp_path):
        """``DefineBoundary`` sets ``core`` back to ``none`` for a ``RiPP PP`` without a UstY homologue and leaves its repeat in
        the file: only the class makes a precursor, never a repeat left behind."""
        text = self._text()
        spoiled = text.replace(",213,1,RiPP PP,none,DEEPS", ",213,1,none,none,DEEPS")
        assert spoiled != text
        assert self._call(self._table(tmp_path, spoiled)) is None

    def test_funbgcex_s_usty_test_is_its_own(self, tmp_path):
        """``"UstYa" in Pfam or "PhomB" in Pfam or "VicY" in Pfam`` on the joined value: a PhomB or a VicYx profile counts, as
        it does for FunBGCeX, and a protein whose Pfam names none of them is not a UstY homologue."""
        from dataclasses import replace

        from funsuite_bgc_np.consolidation.parsers.funbgcex import FUNBGCEX_USTY_PFAM, is_usty_homologue

        assert FUNBGCEX_USTY_PFAM == ("UstYa", "PhomB", "VicY")
        (row,) = [r for r in self._table(tmp_path).rows if r.locus_tag == "AFUA_6G00680"]
        for pfam, expected in (("UstYa", True), ("PhomB", True), ("VicYx", True), ("Tannase, UstYa", True), ("Tannase", False), ("none", False)):
            assert is_usty_homologue(replace(row, pfam=pfam)) is expected, pfam
        assert is_usty_homologue(replace(row, pfam=None)) is False

    def test_a_value_the_file_does_not_hold_is_null_with_the_reason(self, tmp_path):
        text = self._text()
        spoiled = text.replace(",RiPP PP,none,DEEPSPTTTCTETETPTPANYGDYGDYGNYGQYGDYGHYKR,3,", ",RiPP PP,none,none,three,").replace(
            ",UstYa,30.0,DUF3328 protein ApgYe,FBGC00813", ",UstYa,none,DUF3328 protein ApgYe,none"
        )
        assert spoiled.count("three") == 1 and "FBGC00813" not in spoiled
        call = self._call(self._table(tmp_path, spoiled))
        (precursor,) = call.precursors
        assert (precursor.length, precursor.repeated_sequence, precursor.repeat_count) == (213, None, None)
        assert precursor.not_recorded == {
            "repeated_sequence": "FunBGCeX wrote 'none' in 'repeated_sequence'",
            "repeat_count": "FunBGCeX wrote 'three' in 'repeat_count', not a whole number",
        }
        (usty,) = call.usty_homologues
        assert usty.homologue.model_dump() == {"name": "DUF3328 protein ApgYe", "accession": None, "identity": None}
        assert usty.not_recorded == {
            "homologue.accession": "FunBGCeX wrote 'none' in 'known_homologue FBGC or FPROT ID'",
            "homologue.identity": "FunBGCeX wrote 'none' in 'known_homologue_identity'",
        }
        no_hit = self._call(self._table(tmp_path, text.replace(",UstYa,30.0,DUF3328 protein ApgYe,FBGC00813", ",UstYa,none,none,none")))
        (usty,) = no_hit.usty_homologues
        assert usty.homologue is None and usty.not_recorded == {"homologue": "FunBGCeX wrote 'none' in 'known_homologue full name'"}

    def test_a_number_is_read_as_written_never_rounded(self, tmp_path):
        """A count that is not a whole number is no count (never truncated to one), and an identity keeps every decimal written."""
        text = self._text()
        spoiled = text.replace("YGDYGHYKR,3,", "YGDYGHYKR,3.5,").replace(",UstYa,30.0,", ",UstYa,27.35,")
        assert spoiled.count("3.5") == 1 and "27.35" in spoiled
        call = self._call(self._table(tmp_path, spoiled))
        (precursor,) = call.precursors
        assert precursor.repeat_count is None
        assert precursor.not_recorded == {"repeat_count": "FunBGCeX wrote '3.5' in 'repeat_count', not a whole number"}
        assert call.usty_homologues[0].homologue.identity == 27.35

    def test_a_file_without_the_ripp_columns_says_which_it_lacks(self, tmp_path):
        """A file trimmed to T327's columns (no repeat, no homologue, no Pfam) still gives the precursor, and every value it
        cannot give is null with the column it lacks: the T327 reader's columns stay the only required ones."""
        with open(FUNBGCEX_FIXTURES / self.ANALYSIS, encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        kept = ["", "locus_tag", "scaffold", "start", "end", "core", "domain_organization"]
        out = StringIO()
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(kept)
        writer.writerows([[row[c] for c in kept] for row in rows])
        table = self._table(tmp_path, out.getvalue())
        assert table.problems == []
        call = self._call(table)
        (precursor,) = call.precursors
        missing = "NC_007199.1_analysis.csv has no '{}' column"
        assert precursor.model_dump() == {
            "locus_tag": "AFUA_6G00690",
            "length": None,
            "repeated_sequence": None,
            "repeat_count": None,
            "not_recorded": {name: missing.format(name) for name in ("length", "repeated_sequence", "repeat_count")},
        }
        assert call.usty_homologues == []
        assert call.not_recorded == {
            "usty_homologues": "NC_007199.1_analysis.csv has no 'Pfam' column, so FunBGCeX's UstY homologues cannot be read"
        }

    def test_a_protein_listed_twice_counts_once(self, tmp_path):
        """Two analysis files of one genome list a protein twice; the call names it once (the core-gene rule, T327)."""
        table = self._table(tmp_path)
        rows = [r for r in table.rows if r.scaffold == "NC_007199" and 173570 <= r.start and r.end <= 176207]
        from funsuite_bgc_np.consolidation.parsers.funbgcex import funbgcex_ripp_call

        assert funbgcex_ripp_call("BGC2", rows + rows, self.METHOD).model_dump() == self.EXPECTED_BGC2

    def test_the_parser_s_core_genes_are_unchanged(self, tmp_path):
        """The T327 reading of the same file is what it was: the new columns change no core gene and add no note."""
        tool_dir = tmp_path / "parse"
        shutil.copytree(FUNBGCEX_FIXTURES, tool_dir, ignore=shutil.ignore_patterns("*.md", "*.py"))
        (tool_dir / "funbgcex_manifest.json").write_text('{"version": "1.0.1"}', encoding="utf-8")
        parser = FunBGCeXParser()
        bgcs = parser.parse(tool_dir, "NC_007199.1", known_scaffolds={"NC_007199.1"})
        assert {b.original_id: b.metadata["core_labels"] for b in bgcs} == TestFunBGCeXCoreGenesAreGenes.EXPECTED
        assert parser.run_notes() == []


class TestICSBGCParserNamesWhatItCouldNotRead:
    """A summary that exists and cannot be read gave ``0 predictions`` with no note, indistinguishable from
    the real run whose anchor scan found no anchor gene (T141's note), and a record whose ``start`` is not an
    integer vanished. ``ICSBGCParser.run_notes()`` now names each one, so the report says which it was.
    The intact summaries are the real ones of ``tests/fixtures/icsbgc`` (Af293 chromosome 5: one
    ``cassis.pl``-delimited locus; chromosome 6: no anchor gene)."""

    LOCUS = "NC_007198.1"
    EMPTY = "NC_007199.1"
    LOGGER = "funsuite_bgc_np.consolidation.parsers.icsbgc"
    NO_LOCUS = (
        "{name} holds no locus: the PF05141 anchor scan found no anchor gene, so cassis.pl had no locus to delimit"
    )

    def _tool_dir(self, tmp_path: Path, sample: str | None = None, *, json_bytes=None, tsv_bytes=None) -> Path:
        """A copy of the real summaries of ``sample`` (default: the locus), with either file replaced
        (``json_bytes`` / ``tsv_bytes``: its new content, or ``False`` to remove it)."""
        sample = sample or self.LOCUS
        tool_dir = tmp_path / "icsbgc"
        shutil.copytree(ICSBGC_FIXTURES / sample, tool_dir)
        for suffix, replacement in (("json", json_bytes), ("tsv", tsv_bytes)):
            target = tool_dir / f"{sample}_ics_summary.{suffix}"
            if replacement is False:
                target.unlink()
            elif replacement is not None:
                target.write_bytes(replacement)
        return tool_dir

    def _real(self, suffix: str) -> bytes:
        return (ICSBGC_FIXTURES / self.LOCUS / f"{self.LOCUS}_ics_summary.{suffix}").read_bytes()

    def test_the_real_summaries_parse_whole_json_or_tsv_with_no_note_and_no_warning(self, tmp_path, caplog):
        parser = ICSBGCParser()
        with caplog.at_level(logging.WARNING):
            [from_json] = parser.parse(self._tool_dir(tmp_path), "s")
            assert parser.run_notes() == []
            [from_tsv] = parser.parse(self._tool_dir(tmp_path / "t", json_bytes=False), "s")
            assert parser.run_notes() == []
        for locus in (from_json, from_tsv):
            assert (locus.original_id, locus.start, locus.end) == ("ics_cluster_01", 685654, 700845)
            assert locus.method == "upstream:cassis@aacb854" and locus.core_genes == ["AFUA_5G02660"]
        assert [r for r in caplog.records if r.name == self.LOGGER] == []

    def test_the_real_empty_summary_is_zero_predictions_with_the_no_anchor_note_only(self, tmp_path, caplog):
        parser = ICSBGCParser()
        with caplog.at_level(logging.WARNING):
            assert parser.parse(self._tool_dir(tmp_path, self.EMPTY), self.EMPTY) == []
        assert parser.run_notes() == [self.NO_LOCUS.format(name=f"{self.EMPTY}_ics_summary.json")]
        # a normal result is a note, not a warning
        assert [r for r in caplog.records if r.name == self.LOGGER] == []
        # the TSV alone says the same: its header and no row
        tsv_only = ICSBGCParser()
        assert tsv_only.parse(self._tool_dir(tmp_path / "t", self.EMPTY, json_bytes=False), self.EMPTY) == []
        assert tsv_only.run_notes() == [self.NO_LOCUS.format(name=f"{self.EMPTY}_ics_summary.tsv")]

    @pytest.mark.parametrize(
        ("what", "content", "why"),
        [
            ("cut", None, "cannot be read (JSONDecodeError: "),
            ("empty", b"", "is empty (0 bytes)"),
            ("bad bytes", b"\xff\xfe\x00", "cannot be read (UnicodeDecodeError: "),
            ("object", b'{"cluster_id": "x"}', "holds a JSON object, not the list of loci icsbgc writes"),
            ("null", b"null", "holds a JSON null, not the list of loci icsbgc writes"),
        ],
    )
    def test_an_unreadable_json_with_no_tsv_is_zero_predictions_and_a_note_naming_file_and_error(
        self, tmp_path, caplog, what, content, why
    ):
        cut = self._real("json")[:300]
        tool_dir = self._tool_dir(tmp_path, json_bytes=cut if content is None else content, tsv_bytes=False)
        parser = ICSBGCParser()
        with caplog.at_level(logging.WARNING):
            assert parser.parse(tool_dir, "s") == []
        [note] = parser.run_notes()
        assert note.startswith(f"{self.LOCUS}_ics_summary.json {why}"), what
        assert note.endswith("; there is no TSV summary to read instead, so this run's loci are unknown")
        assert [r.getMessage() for r in caplog.records if r.name == self.LOGGER] == [f"icsbgc: {note}"]

    def test_an_unreadable_json_with_a_good_tsv_gives_the_tsv_loci_and_still_names_the_json(self, tmp_path):
        parser = ICSBGCParser()
        [locus] = parser.parse(self._tool_dir(tmp_path, json_bytes=self._real("json")[:300]), "s")
        assert (locus.original_id, locus.start, locus.end) == ("ics_cluster_01", 685654, 700845)
        [note] = parser.run_notes()
        assert note.startswith(f"{self.LOCUS}_ics_summary.json cannot be read (JSONDecodeError: Unterminated string")
        assert note.endswith(f"); {self.LOCUS}_ics_summary.tsv is read instead")

    def test_a_json_and_a_tsv_that_both_cannot_be_read_are_two_notes(self, tmp_path):
        parser = ICSBGCParser()
        tool_dir = self._tool_dir(tmp_path, json_bytes=b"", tsv_bytes=b"")
        assert parser.parse(tool_dir, "s") == []
        assert parser.run_notes() == [
            f"{self.LOCUS}_ics_summary.json is empty (0 bytes); {self.LOCUS}_ics_summary.tsv is read instead",
            f"{self.LOCUS}_ics_summary.tsv is empty (0 bytes); this run's loci are unknown",
        ]

    def test_a_tsv_alone_that_cannot_be_read_is_named(self, tmp_path):
        parser = ICSBGCParser()
        assert parser.parse(self._tool_dir(tmp_path, json_bytes=False, tsv_bytes=b""), "s") == []
        assert parser.run_notes() == [f"{self.LOCUS}_ics_summary.tsv is empty (0 bytes); this run's loci are unknown"]

    @pytest.mark.parametrize("route", ["json", "tsv"])
    def test_a_record_with_a_non_integer_position_is_named_and_the_others_are_kept(self, tmp_path, route):
        if route == "json":
            records = json.loads(self._real("json"))
            records = [records[0], {**records[0], "cluster_id": "ics_cluster_02", "start": "abc"}]
            records.append({**records[0], "cluster_id": "ics_cluster_03", "end": float("inf")})
            kwargs = {"json_bytes": json.dumps(records).encode(), "tsv_bytes": False}
            name = f"{self.LOCUS}_ics_summary.json"
            bad_end = "end inf is not an integer"
        else:
            lines = self._real("tsv").decode().splitlines()
            fields = lines[1].split("\t")
            second, third = list(fields), list(fields)
            second[1], second[3] = "ics_cluster_02", "abc"
            third[1], third[4] = "ics_cluster_03", "70O845"
            kwargs = {
                "json_bytes": False,
                "tsv_bytes": "\n".join([*lines, "\t".join(second), "\t".join(third)]).encode(),
            }
            name = f"{self.LOCUS}_ics_summary.tsv"
            bad_end = "end '70O845' is not an integer"
        parser = ICSBGCParser()
        loci = parser.parse(self._tool_dir(tmp_path, **kwargs), "s")
        assert [b.original_id for b in loci] == ["ics_cluster_01"]
        bad_start = "start 'abc' is not an integer"
        assert parser.run_notes() == [
            f"{name} record ics_cluster_02 is not a prediction: {bad_start}",
            f"{name} record ics_cluster_03 is not a prediction: {bad_end}",
        ]

    def test_a_tsv_row_cut_short_is_named_not_a_crash(self, tmp_path):
        """``int(None)`` of the column a short row lacks raised ``TypeError`` and stopped the consolidation."""
        real = self._real("tsv").decode().rstrip("\n")
        cut = f"{real}\nNC_007198.1\tics_cluster_02\tNC_007198.1"
        parser = ICSBGCParser()
        loci = parser.parse(self._tool_dir(tmp_path, json_bytes=False, tsv_bytes=cut.encode()), "s")
        assert [b.original_id for b in loci] == ["ics_cluster_01"]
        assert parser.run_notes() == [
            f"{self.LOCUS}_ics_summary.tsv record ics_cluster_02 is not a prediction: start is missing"
        ]
        # a row cut before its cluster_id has none to name: its place in the file does
        parser.parse(self._tool_dir(tmp_path / "t", json_bytes=False, tsv_bytes=f"{real}\nNC_007198.1".encode()), "s")
        assert parser.run_notes() == [f"{self.LOCUS}_ics_summary.tsv record #2 is not a prediction: start is missing"]

    def test_the_notes_reach_the_report_beside_the_count(self, tmp_path):
        sample = tmp_path / self.LOCUS
        sample.mkdir()
        shutil.move(self._tool_dir(tmp_path / "src", json_bytes=self._real("json")[:300], tsv_bytes=False), sample / "icsbgc")
        runs: dict = {}
        _bgcs, _captains, tools = ConsolidationEngine().extract_predictions(
            sample, self.LOCUS, {self.LOCUS}, tool_runs=runs
        )
        assert tools == ["icsbgc"]
        assert runs["icsbgc"]["predictions"] == 0
        [note] = runs["icsbgc"]["notes"]
        assert note.startswith(f"{self.LOCUS}_ics_summary.json cannot be read (JSONDecodeError: ")
        assert note.endswith("; there is no TSV summary to read instead, so this run's loci are unknown")
        # the intact summary: the locus and no note
        shutil.rmtree(sample / "icsbgc")
        shutil.copytree(ICSBGC_FIXTURES / self.LOCUS, sample / "icsbgc")
        runs.clear()
        ConsolidationEngine().extract_predictions(sample, self.LOCUS, {self.LOCUS}, tool_runs=runs)
        assert runs == {"icsbgc": {"predictions": 1, "notes": []}}


# ------------------------------------------------------------------------------
# T146: `funsuite consolidate --only`, the directories the bgc_consolidation rule declares
# ------------------------------------------------------------------------------


class TestConsolidationReadsOnlyTheDirectoriesItIsGiven:
    """``consolidate --only DIR[,DIR...]`` limits the predictions that are read to the directories
    it names, as ``funsuite bigscape --only`` does (T133): a tool directory an earlier run left
    under the sample and the rule does not declare is not read as a current result. Without
    ``--only`` (``funsuite consolidate <dir>``, ``funsuite bgc-mining``, the web runner) every tool
    directory present is read, as before. The real parsers run on real files here."""

    SAMPLE = "SAMPLE_T146"

    @pytest.fixture
    def env(self, tmp_path: Path, monkeypatch) -> SimpleNamespace:
        """antiSMASH's region file and an icsBGC summary left by an earlier run (the rule's
        ``tools.bgc_mining`` lists antismash only): the isocyanide locus overlaps the region."""
        env = _consolidation_env(tmp_path, monkeypatch, self.SAMPLE)
        leftover = env.sample / "icsbgc"
        leftover.mkdir()
        (leftover / f"{self.SAMPLE}_ics_summary.json").write_text(
            json.dumps(
                [
                    {
                        "cluster_id": "ics_001",
                        "contig": "scaffold_1",
                        "start": 100,
                        "end": 400,
                        "anchor_locus_tag": "GENE_A",
                    }
                ]
            ),
            encoding="utf-8",
        )
        return env

    @staticmethod
    def _extract(env: SimpleNamespace, **kwargs):
        raw_bgcs, _captains, tools = ConsolidationEngine().extract_predictions(
            env.sample, TestConsolidationReadsOnlyTheDirectoriesItIsGiven.SAMPLE, {"scaffold_1"}, **kwargs
        )
        return sorted((b.tool_name, b.original_id) for b in raw_bgcs), sorted(tools)

    ANTISMASH = ("antiSMASH_8", "scaffold_1.region001")
    ICSBGC = ("icsbgc", "ics_001")

    def test_without_only_every_tool_directory_present_is_read(self, env):
        predictions, tools = self._extract(env)
        assert predictions == sorted([self.ANTISMASH, self.ICSBGC])
        assert tools == ["antiSMASH_8", "icsbgc"]

    def test_only_reads_the_named_directories_and_leaves_a_leftover_one_out(self, env):
        assert self._extract(env, only=["antismash"])[0] == [self.ANTISMASH]
        assert self._extract(env, only=["icsbgc"])[0] == [self.ICSBGC]
        assert self._extract(env, only=["antismash", "icsbgc"])[0] == sorted([self.ANTISMASH, self.ICSBGC])
        # the tools detected are the ones read, not the ones present
        assert self._extract(env, only=["antismash"])[1] == ["antiSMASH_8"]

    def test_only_takes_names_relative_paths_and_absolute_paths_below_the_sample(self, env):
        assert self._extract(env, only=[" antismash "])[0] == [self.ANTISMASH]
        assert self._extract(env, only=[str(env.sample / "antismash")])[0] == [self.ANTISMASH]
        assert self._extract(env, only=["antismash/../antismash"])[0] == [self.ANTISMASH]
        # a nested layout (<sample>/<subfolder>/<tool>) is still found through its subfolder
        nested = env.sample / "runs"
        nested.mkdir()
        shutil.move(str(env.sample / "antismash"), str(nested / "antismash"))
        assert self._extract(env, only=["runs"])[0] == [self.ANTISMASH]
        assert self._extract(env, only=["runs/antismash"])[0] == [self.ANTISMASH]
        assert self._extract(env, only=["icsbgc"])[0] == [self.ICSBGC]

    def test_the_directories_of_other_steps_stay_excluded_even_when_they_are_named(self, env):
        """T108's exclusions hold: naming ``corefinder`` (whose records are annotations, no span),
        ``mibig_blast`` or ``bigscape`` adds no candidate, which is how the rule can pass every
        directory it declares."""
        TestCorefinderRuleOutputIsNotACandidate._run_the_rule(env)
        for name in ("mibig_blast", "bigscape", "consolidated", "predicted_bgcs"):
            (env.sample / name).mkdir()
        declared = ["antismash", "corefinder", "mibig_blast", "bigscape", "consolidated", "predicted_bgcs"]

        predictions, tools = self._extract(env, only=declared)

        assert predictions == [self.ANTISMASH]
        assert "CoreFinder" not in tools
        assert self._extract(env, only=["corefinder"]) == ([], [])

    @pytest.mark.parametrize(
        ("only", "error", "message"),
        [
            (["antismash", "fbgm"], FileNotFoundError, "consolidate --only: 'fbgm' is not a directory under"),
            (["genome.gbk"], FileNotFoundError, "'genome.gbk' is not a directory under"),
            (["../elsewhere"], ValueError, "'../elsewhere' is not below the input directory"),
            ([], ValueError, "consolidate --only names no directory below"),
            (["", " "], ValueError, "consolidate --only names no directory below"),
        ],
    )
    def test_a_wrong_only_fails_naming_the_directory_before_any_work(
        self, env, monkeypatch, only, error, message
    ):
        from funsuite_bgc_np.consolidation import etl

        (env.sample.parent / "elsewhere").mkdir(exist_ok=True)
        monkeypatch.setattr(etl, "annotate_raw_bgcs_with_mibig", lambda *a, **k: pytest.fail("MIBiG search ran"))
        before = sorted(p.name for p in env.sample.iterdir())

        with pytest.raises(error, match=message):
            ConsolidationEngine().extract_predictions(env.sample, self.SAMPLE, {"scaffold_1"}, only=only)
        with pytest.raises(error, match=message):
            consolidate_sample(sample_dir=env.sample, assembly_path=env.sample / "genome.gbk", only=only)

        assert sorted(p.name for p in env.sample.iterdir()) == before  # nothing was written
        assert env.bigscape.calls == []

    @staticmethod
    def _consolidate(env: SimpleNamespace, **kwargs):
        return consolidate_sample(
            sample_dir=env.sample, assembly_path=env.sample / "genome.gbk", run_mibig_blast=False, **kwargs
        )

    def test_the_consolidated_report_of_a_run_without_only_reads_the_leftover_and_records_no_scope(self, env):
        report = self._consolidate(env)

        assert report.tools_detected == ["antiSMASH_8", "icsbgc"]
        assert [sorted(e.tool_name for e in b.tool_predictions) for b in report.bgcs] == [["antiSMASH_8", "icsbgc"]]
        assert report.metadata["total_raw_predictions"] == 2
        assert "only" not in report.metadata  # what a report written before T146 looks like too
        on_disk = json.loads((env.sample / "consolidated" / "fungi_bgc_consolidated.json").read_text("utf-8"))
        assert "only" not in on_disk["metadata"]

    def test_the_consolidated_report_of_a_run_with_only_says_which_directories_it_read(self, env):
        report = self._consolidate(env, only=["antismash"])

        assert report.tools_detected == ["antiSMASH_8"]
        assert [sorted(e.tool_name for e in b.tool_predictions) for b in report.bgcs] == [["antiSMASH_8"]]
        assert report.metadata["total_raw_predictions"] == 1
        assert report.metadata["only"] == ["antismash"]
        # the leftover's candidate is not staged for BiG-SCAPE either
        staged = sorted(p.name for p in (env.sample / "consolidated" / "predicted_bgcs").glob("*.gbk"))
        assert len(staged) == 1 and staged[0].startswith("antiSMASH_8_")
        # the scope survives the JSON round trip, and a report without it still loads
        path = env.sample / "consolidated" / "fungi_bgc_consolidated.json"
        loaded = ConsolidatedSampleReport.model_validate_json(path.read_text(encoding="utf-8"))
        assert loaded.metadata["only"] == ["antismash"]
        raw = json.loads(path.read_text(encoding="utf-8"))
        del raw["metadata"]["only"]
        assert "only" not in ConsolidatedSampleReport.model_validate(raw).metadata

    def test_only_with_every_declared_directory_gives_the_same_consolidation_as_no_only(self, env):
        """The rule declares its tools' directories: naming them all is the run without ``--only``
        (and what a sample with no leftover gives), apart from the recorded scope."""
        without = self._consolidate(env)
        shutil.rmtree(env.sample / "consolidated")
        declared = self._consolidate(env, only=["antismash", "icsbgc"])

        def content(report: ConsolidatedSampleReport):
            data = report.model_dump(mode="json")
            data.pop("created_at")
            data["metadata"] = {k: v for k, v in data["metadata"].items() if k not in ("only", "bigscape")}
            return data

        assert content(declared) == content(without)
        assert declared.metadata["only"] == ["antismash", "icsbgc"]

    def test_the_cli_passes_only_and_refuses_a_wrong_one_before_any_work(self, env, capsys, monkeypatch, tmp_path):
        from funsuite_bgc_np import cli

        runs = itertools.count()  # a log directory per run: they are named by the second and the pid
        verified: list[str] = []  # the search pre-flight (T118) is not under test here
        monkeypatch.setattr(cli, "ensure_tool_ready", lambda tool, **k: verified.append(tool))

        def command(*extra: str) -> list[str]:
            return [
                "consolidate",
                str(env.sample),
                "--assembly",
                str(env.sample / "genome.gbk"),
                "--skip-mibig-blast",
                "--log-dir",
                str(tmp_path / f"logs{next(runs)}"),
                *extra,
            ]

        args = build_parser().parse_args(command("--only", "antismash, icsbgc"))
        assert args.only == "antismash, icsbgc"
        assert build_parser().parse_args(command()).only is None

        def run(*extra: str) -> ConsolidatedSampleReport:
            cli.main(command(*extra))
            path = env.sample / "consolidated" / "fungi_bgc_consolidated.json"
            report = ConsolidatedSampleReport.model_validate_json(path.read_text(encoding="utf-8"))
            shutil.rmtree(env.sample / "consolidated")
            return report

        limited = run("--only", "antismash")
        assert (limited.metadata["only"], limited.tools_detected) == (["antismash"], ["antiSMASH_8"])
        everything = run()
        assert "only" not in everything.metadata and everything.tools_detected == ["antiSMASH_8", "icsbgc"]
        assert verified == ["bigscape", "bigscape"]  # --skip-mibig-blast: only the search that runs is verified

        # a wrong --only is a usage error naming the directory, before the reporter, logs or output
        monkeypatch.setattr(cli, "PipelineReporter", lambda *a, **k: pytest.fail("a reporter was created"))
        for only in ("fbgm", ""):
            with pytest.raises(SystemExit) as exit_info:
                cli.main(command("--only", only))
            assert exit_info.value.code == 2
        err = capsys.readouterr().err
        assert "consolidate --only: 'fbgm' is not a directory under" in err
        assert "consolidate --only names no directory below" in err
        assert not (env.sample / "consolidated").exists()

    def test_the_other_paths_still_read_every_directory(self):
        """``funsuite bgc-mining`` and the web runner (``discover_bgcs``) give ``consolidate_sample`` no
        ``only``: reading every directory present is the default the card leaves alone."""
        parser = build_parser()
        with pytest.raises(SystemExit):
            parser.parse_args(["bgc-mining", "genome.gbk", "--only", "antismash"])
        signature = inspect.signature(consolidate_sample)
        assert signature.parameters["only"].default is None
