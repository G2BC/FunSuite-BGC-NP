"""T265: BGC Annotate's skeleton: the runner, the command, the strategy, the rule and the pre-flight.

``docs/bgc_annotate.md`` §1-§3 and §8. The runner reads the scope from the BGC Mining report (the genes of every
consolidated BGC), their translations from the GenBank beside it, and runs each annotator once per distinct sequence
key and cache key, in chunks, cached. No annotator is built yet: a run writes a valid report that says no annotator
ran. The annotators below are stand-ins that exist in these tests only (one runs a real subprocess as its "tool").
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
import sys
import threading
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord
from Bio import SeqIO

from funsuite_bgc_np import step_reports
from funsuite_bgc_np.annotation_contract import GENE_EVIDENCE_COLUMNS, sequence_key, vocabulary
from funsuite_bgc_np.bgc_annotate import runner
from funsuite_bgc_np.bgc_annotate import (
    ANNOTATORS,
    Annotator,
    AnnotatorContext,
    AnnotatorDescription,
    BgcInput,
    ToolRunDescription,
    annotator_tools,
    annotators_for_bgc_mining,
    cache_key_of,
    default_annotator_names,
    load_scope,
    opt_in_annotator_names,
    proteins_fasta,
    reading_key_of,
    resolve_annotators,
    run_bgc_annotate,
    with_opt_in,
)
from funsuite_bgc_np.cli import build_parser, main
from funsuite_bgc_np.consolidation.models import BgcAnnotateReport, upstream_method
from funsuite_bgc_np.defaults import TOOL_DEFAULTS, TOOL_TIMEOUTS_MIN
from funsuite_bgc_np.pipeline_steps import BGC_ANNOTATE
from funsuite_bgc_np.reporting import run_process
from funsuite_bgc_np.server import pipeline_runner
from funsuite_bgc_np.setup_tools import required_tools_for_step
from funsuite_bgc_np.step_reports import ReportInputError

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "workflow" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from factory import StrategyFactory  # noqa: E402
from strategies.annotation_strategies import EnsembleAnnotationStrategy  # noqa: E402

SAMPLE = "NC_TEST.1"
BGC_1 = "BGC_001_NC_TEST.1"
BGC_2 = "BGC_002_NC_TEST.1"

# --------------------------------------------------------------------------- a synthetic results tree

#: (locus tag, protein id, CDS nucleotides on the + strand, the /translation qualifier or None, pseudo)
GENES = (
    ("TST_0001", "XP_1.1", "ATGAAACTGCCC" + "TAA", "MKLP", False),
    ("TST_0002", "XP_2.1", "ATGGCTTGG" + "TGA", None, False),  # no /translation: derived from the sequence (MAW)
    ("TST_0003", "XP_3.1", "ATGAAACTGCCC" + "TAA", "mklp*", False),  # the protein of TST_0001: one sequence key
    ("TST_0004", None, "ATGTAAGGG" + "TGA", None, True),  # flagged /pseudo with no translation
    ("TST_0005", "XP_5.1", "ATGTGGTGGCAT" + "TAG", "MWWH", False),
)
SPACER = "N" * 20


def _write_tree(root: Path, genes=GENES, bgcs: dict[str, list[str]] | None = None) -> Path:
    """``root/<SAMPLE>/consolidated/`` with the BGC Mining report and the GenBank beside it."""
    sample = root / SAMPLE
    (sample / "consolidated").mkdir(parents=True, exist_ok=True)
    sequence, features, where = "", [], {}
    for tag, protein_id, nucleotides, translation, pseudo in genes:
        sequence += SPACER
        start = len(sequence)
        sequence += nucleotides
        qualifiers: dict[str, list[Any]] = {"locus_tag": [tag]}
        if protein_id:
            qualifiers["protein_id"] = [protein_id]
        if translation:
            qualifiers["translation"] = [translation]
        if pseudo:
            qualifiers["pseudo"] = [None]
            qualifiers["note"] = ["translation unavailable: internal stop codon"]
        features.append(SeqFeature(FeatureLocation(start, len(sequence), strand=1), type="CDS", qualifiers=qualifiers))
        where[tag] = (start + 1, len(sequence))
    sequence += SPACER
    record = SeqRecord(Seq(sequence), id=SAMPLE, name="NC_TEST", description="test", features=features)
    record.annotations["molecule_type"] = "DNA"
    SeqIO.write([record], str(sample / step_reports.BGC_MINING_GENBANK), "genbank")
    bgcs = bgcs or {BGC_1: ["TST_0001", "TST_0002", "TST_0003"], BGC_2: ["TST_0003", "TST_0004", "TST_0005"]}
    report = {
        "sample_id": SAMPLE,
        "created_at": "2026-10-19T00:00:00Z",
        "bgcs": [
            {
                "consolidated_id": bgc_id,
                "scaffold": SAMPLE,
                "consensus_class": "NRPS",
                "consensus_tier": "Low",
                "max_start": min(where[tag][0] for tag in tags),
                "max_end": max(where[tag][1] for tag in tags),
                "genes": [
                    {"locus_tag": tag, "start": where[tag][0], "end": where[tag][1], "strand": 1} for tag in tags
                ],
                "mobilome": {},
            }
            for bgc_id, tags in bgcs.items()
        ],
    }
    (sample / step_reports.BGC_MINING_REPORT).write_text(json.dumps(report), encoding="utf-8")
    return sample


@pytest.fixture
def sample(tmp_path: Path) -> Path:
    return _write_tree(tmp_path)


@pytest.fixture
def registry():
    """The annotator registry, emptied for the test and restored after it: these tests are about the runner, so the
    stand-ins they register are the only annotators (the built ones, ``antismash_harvest`` since T267, have tests of
    their own, ``test_annotation_antismash_harvest.py``)."""
    saved = dict(ANNOTATORS)
    ANNOTATORS.clear()
    yield ANNOTATORS
    ANNOTATORS.clear()
    ANNOTATORS.update(saved)


def _report(sample: Path) -> BgcAnnotateReport:
    return BgcAnnotateReport.model_validate_json((sample / step_reports.BGC_ANNOTATE_REPORT).read_text(encoding="utf-8"))


def _searched(report: BgcAnnotateReport) -> list:
    """The tool runs of the annotators that write evidence: every report also records reconciliation's own tool run
    (``annotation_reconcile``, T279), which searches nothing."""
    return [run for run in report.tool_runs if run.annotator != "annotation_reconcile"]


def _run(sample: Path, annotators: list[Annotator], cpus: int = 2) -> BgcAnnotateReport:
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, annotators, cpus=cpus)


# --------------------------------------------------------------------------- the scope (§1)


class TestTheScope:
    def test_the_genes_of_every_bgc_their_translations_and_one_key_per_protein(self, sample: Path):
        scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
        assert scope.sample_id == SAMPLE and scope.sample_dir == sample.resolve()
        assert [b.bgc_id for b in scope.bgcs] == [BGC_1, BGC_2]
        assert scope.bgcs[1].locus_tags == ("TST_0003", "TST_0004", "TST_0005")
        assert list(scope.genes) == ["TST_0001", "TST_0002", "TST_0003", "TST_0004", "TST_0005"]
        # a gene two BGCs share names both (§1.5)
        assert scope.genes["TST_0003"].bgc_ids == (BGC_1, BGC_2)
        # the input's /translation, normalized (§1.5), and one derived by genome_io where the input has none
        assert scope.genes["TST_0001"].seq_key == sequence_key("MKLP") == scope.genes["TST_0003"].seq_key
        assert scope.genes["TST_0002"].seq_key == sequence_key("MAW")
        assert scope.genes["TST_0001"].protein_id == "XP_1.1" and scope.genes["TST_0004"].protein_id is None
        # one protein for the two tags that carry it: an annotator runs once on it
        assert len(scope.proteins) == 3
        shared = scope.proteins[sequence_key("MKLP")]
        assert shared.translation == "MKLP" and shared.locus_tags == ("TST_0001", "TST_0003")
        # no usable translation: no key, the reason recorded, no annotator runs on it
        pseudo = scope.genes["TST_0004"]
        assert pseudo.seq_key is None and "internal stop codon" in pseudo.no_key_reason
        described = scope.description()
        assert described["genbank"] == step_reports.BGC_MINING_GENBANK.as_posix()
        assert described["genes_without_usable_translation"] == [{"locus_tag": "TST_0004", "reason": pseudo.no_key_reason}]

    def test_a_gene_the_genbank_does_not_hold_has_no_key_and_says_why(self, tmp_path: Path):
        sample = _write_tree(tmp_path)
        report = json.loads((sample / step_reports.BGC_MINING_REPORT).read_text(encoding="utf-8"))
        report["bgcs"][0]["genes"].append({"locus_tag": "TST_9999", "start": 1, "end": 30, "strand": 1})
        (sample / step_reports.BGC_MINING_REPORT).write_text(json.dumps(report), encoding="utf-8")
        gene = load_scope(sample / step_reports.BGC_MINING_REPORT).genes["TST_9999"]
        assert gene.seq_key is None and "no CDS with locus tag TST_9999" in gene.no_key_reason

    def test_a_missing_report_or_genbank_is_an_input_error(self, tmp_path: Path):
        with pytest.raises(ReportInputError, match="No BGC Mining report"):
            load_scope(tmp_path / "nowhere" / step_reports.BGC_MINING_REPORT)
        sample = _write_tree(tmp_path)
        (sample / step_reports.BGC_MINING_GENBANK).unlink()
        with pytest.raises(ReportInputError, match="fungi_bgc_consolidated.gbk is missing"):
            load_scope(sample / step_reports.BGC_MINING_REPORT)
        (sample / step_reports.BGC_MINING_GENBANK).write_text("not a genbank\n", encoding="utf-8")
        with pytest.raises(ReportInputError, match="holds no GenBank record"):
            load_scope(sample / step_reports.BGC_MINING_REPORT)
        (sample / step_reports.BGC_MINING_REPORT).write_text('{"bgcs": 3}', encoding="utf-8")
        with pytest.raises(ReportInputError, match="is not a BGC Mining report"):
            load_scope(sample / step_reports.BGC_MINING_REPORT)

    def test_a_sample_with_no_bgc_needs_no_genbank(self, tmp_path: Path):
        sample = tmp_path / SAMPLE
        (sample / "consolidated").mkdir(parents=True)
        (sample / step_reports.BGC_MINING_REPORT).write_text(
            json.dumps({"sample_id": SAMPLE, "created_at": "2026-10-19T00:00:00Z", "bgcs": []}), encoding="utf-8"
        )
        scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
        assert scope.genbank is None and not scope.genes and not scope.proteins


# --------------------------------------------------------------------------- no annotator (§8, card step 4)


class TestNoAnnotator:
    def test_the_built_annotators_are_the_defaults_and_what_they_verify(self):
        # T267 built antismash_harvest, T268 interproscan_ingest, T269 context_ingest, T275 localization and T276
        # transcription_factors: default annotators (decision 38). interproscan_ingest runs InterProScan and SMIPS on the BGC
        # proteins (decision 41, T316), whose run localization and transcription_factors read; localization runs DeepLoc
        # 2.1 only when the user's licensed copy is installed, which a fresh checkout has not (conftest);
        # transcription_factors searches the known regulators with DIAMOND (tf_known_regulators); T277's catalytic_integrity
        # reads the same run and the pinned Pfam models of its rules (catalytic_integrity); T270's reference_homology searches
        # the characterized-reference databases with DIAMOND (refhits); T271's eggnog_mapper runs eggNOG-mapper with the
        # eggNOG 7 data (eggnog); T492's kofamscan runs KofamScan with the KOfam profiles (kofamscan); T272's dbcan runs run_dbcan with the dbCAN databases (dbcan); T273's merops searches the
        # MEROPS units with DIAMOND (merops); T274's tcdb searches the TCDB proteins with DIAMOND (tcdb); T278's p450 reads the
        # same run and groups its P450s with MMseqs2 (mmseqs2); T471's ec_predictor_hitec scores the BGC proteins with HIT-EC 2.0.0
        # (hitec); T679's phibase searches the host-track partitions of PHI-base with DIAMOND (phibase) and reads the taxonomy for its genus verdicts. T339's cupp is built and opt-in (decision 38's pattern): not a
        # default, verified only when a run lists it (the CUPP installation, cupp)
        built = [
            "antismash_harvest",
            "interproscan_ingest",
            "context_ingest",
            "reference_homology",
            "eggnog_mapper",
            "kofamscan",
            "dbcan",
            "merops",
            "tcdb",
            "localization",
            "transcription_factors",
            "catalytic_integrity",
            "p450",
            "ec_predictor_hitec",
            "contp",
            "phibase",
            "virulence_families",
            "effector_predict",
            "host_localization",
            "funvfpred",
            "self_resistance",
            "curated_match",
        ]
        assert set(ANNOTATORS) == {*built, "cupp", "structure_search"} and default_annotator_names() == built
        assert opt_in_annotator_names() == ["cupp", "structure_search"]
        assert [annotator.name for annotator in resolve_annotators(None)] == built
        assert [annotator.name for annotator in resolve_annotators(with_opt_in(None, ["cupp"]))] == [*built[:7], "cupp", *built[7:]]
        assert required_tools_for_step(BGC_ANNOTATE, annotators=["cupp"]) == ["cupp", "enzyme"]
        assert "cupp" in required_tools_for_step(BGC_ANNOTATE, annotators=with_opt_in(None, ["cupp"]))
        assert resolve_annotators([]) == []
        assert (
            annotator_tools(None)
            == ["interproscan", "smips", "go", "refhits", "enzyme", "taxdump", "curated_bgc", "eggnog", "kofamscan", "dbcan", "merops", "tcdb", "tf_known_regulators", "catalytic_integrity", "mmseqs2", "hitec", "contp", "phibase", "effectorp", "localizer", "funvfpred", "busco_lineages"]
            == required_tools_for_step(BGC_ANNOTATE)
        )
        assert required_tools_for_step(BGC_ANNOTATE, annotators=[]) == []
        assert required_tools_for_step(BGC_ANNOTATE, annotators=built[:3]) == ["interproscan", "smips", "go"]  # T483: its GO terms are checked against the Gene Ontology
        # T489: its ECs are checked against ENZYME; T437: the taxon relation of each hit reads the NCBI taxonomy index; T598: the BGC-level similarity to FunBGCs reads the curated FunBGCs table
        assert required_tools_for_step(BGC_ANNOTATE, annotators=["reference_homology"]) == ["refhits", "enzyme", "taxdump", "curated_bgc"]
        assert required_tools_for_step(BGC_ANNOTATE, annotators=["eggnog_mapper"]) == ["eggnog", "enzyme", "go"]
        assert required_tools_for_step(BGC_ANNOTATE, annotators=["kofamscan"]) == ["kofamscan", "enzyme"]  # T492: the ECs of a KO's definition
        assert required_tools_for_step(BGC_ANNOTATE, annotators=["dbcan"]) == ["dbcan", "enzyme"]
        assert required_tools_for_step(BGC_ANNOTATE, annotators=["merops"]) == ["merops"]
        assert required_tools_for_step(BGC_ANNOTATE, annotators=["tcdb"]) == ["tcdb"]
        assert required_tools_for_step(BGC_ANNOTATE, annotators=["phibase"]) == ["phibase", "taxdump"]  # T679: the partitions and the taxonomy of the genus verdict
        assert required_tools_for_step(BGC_ANNOTATE, annotators=["curated_match"]) == ["taxdump", "curated_bgc"]  # T600: the taxon relation of each entry and the curated tables
        assert required_tools_for_step(BGC_ANNOTATE, annotators=["self_resistance"]) == ["busco_lineages", "taxdump"]  # T692: the BUSCO odb12.2 datasets and the NCBI taxonomy that picks the one of the sample's lineage
        assert required_tools_for_step(BGC_ANNOTATE, annotators=["antismash_harvest", "context_ingest"]) == []
        # context_ingest needs no BGC Mining tool (every run has its consolidated report), nor do the InterProScan annotators
        # since decision 41 (T316): interproscan_ingest runs InterProScan itself
        assert annotators_for_bgc_mining(["antismash", "fbgm"]) == built
        assert annotators_for_bgc_mining(["ANTISMASH"]) == built
        assert annotators_for_bgc_mining(["funbgcex"]) == [
            "interproscan_ingest",
            "context_ingest",
            "reference_homology",
            "eggnog_mapper",
            "kofamscan",
            "dbcan",
            "merops",
            "tcdb",
            "localization",
            "transcription_factors",
            "catalytic_integrity",
            "p450",
            "ec_predictor_hitec",
            "contp",
            "phibase",
            "virulence_families",
            "effector_predict",
            "host_localization",
            "funvfpred",
            "self_resistance",
            "curated_match",
        ]
        assert annotators_for_bgc_mining(["interproscan", "antismash"]) == built

    def test_with_none_built_the_defaults_are_empty(self, registry):
        assert default_annotator_names() == [] and resolve_annotators(None) == []
        assert annotator_tools(None) == [] and required_tools_for_step(BGC_ANNOTATE) == []

    @pytest.mark.parametrize(
        ("name", "says"),
        [
            ("annotation_reconcile", "is reconciliation"),
            ("blastp", "unknown annotator 'blastp'"),
        ],
    )
    def test_a_name_that_is_not_a_built_annotator_is_refused_saying_why(self, name: str, says: str):
        with pytest.raises(ValueError, match=re.escape(says)):
            resolve_annotators([name])
        with pytest.raises(ValueError, match=re.escape(says)):
            required_tools_for_step(BGC_ANNOTATE, annotators=[name])

    def test_an_annotator_of_the_specification_not_built_yet_is_refused_naming_its_card(self, monkeypatch):
        # every annotator of the specification is built since T278: take one out of the registry
        monkeypatch.delitem(ANNOTATORS, "p450")
        with pytest.raises(ValueError, match=re.escape("not built yet (card T278)")):
            resolve_annotators(["p450"])

    def test_the_report_says_no_annotator_ran_and_holds_no_placeholder(self, sample: Path, registry):
        report = _run(sample, [])
        assert report.status == "no_annotator_run"
        # T279: reconciliation runs on every run; with no annotator every gene is E5 / unknown with no annotator run
        # on it (the gene with no usable translation says why), never a placeholder role
        assert [(run.annotator, run.status) for run in report.tool_runs] == [("annotation_reconcile", "done")]
        assert report.reconciliation_version is not None and report.reconciliation_version.endswith(f"-{vocabulary().version}")
        assert {(gene.role, gene.level, tuple(gene.tools_run), tuple(gene.evidence_ids)) for gene in report.genes} == {
            ("unknown", "E5", (), ())
        }
        assert {gene.locus_tag for gene in report.genes} == {"TST_0001", "TST_0002", "TST_0003", "TST_0004", "TST_0005"}
        no_key = next(gene for gene in report.genes if gene.locus_tag == "TST_0004")
        assert [flag.flag for flag in no_key.flags] == ["no_usable_translation"] and no_key.flags[0].reason
        assert [bgc.bgc_id for bgc in report.bgcs] == [BGC_1, BGC_2] and all(bgc.tools_run == [] for bgc in report.bgcs)
        assert report.bgc_annotate_warnings == []
        assert report.metadata["annotators"] == [] and report.metadata["scope"]["distinct_sequence_keys"] == 3
        assert report.metadata["consolidated_report"] == step_reports.BGC_MINING_REPORT.as_posix()
        assert _report(sample) == report  # the file on disk is the report, valid against the T263 model
        assert not (sample / step_reports.BGC_ANNOTATE_EVIDENCE_DIR).exists()

    def test_the_report_merges_into_the_dataset_and_rewrites_nothing(self, sample: Path):
        _run(sample, [])
        consolidated = sample / step_reports.BGC_MINING_REPORT
        before = consolidated.read_bytes()
        enrichment = pipeline_runner.load_merged_dataset(consolidated)
        assert enrichment.failures == [] and enrichment.warnings == []
        # T279: the E5 summaries of a run with no annotator are attached like any other, on every gene of every BGC
        assert all(bgc["annotation"]["role_counts"]["unknown"] == len(bgc["genes"]) for bgc in enrichment.data["bgcs"])
        assert all(gene["annotation"]["level"] == "E5" for bgc in enrichment.data["bgcs"] for gene in bgc["genes"])
        assert consolidated.read_bytes() == before


# --------------------------------------------------------------------------- a stand-in tool (card steps 1-2)

#: The stand-in "tool": a Python program that reads a FASTA and writes one hit per protein that holds a W, counting
#: its own runs in a file, as a real search tool would be counted by its invocations.
STANDIN_TOOL = r"""
import sys
fasta, out, counter = sys.argv[1:4]
open(counter, "a").write("run\n")
name = None
with open(out, "w") as hits:
    for line in open(fasta):
        line = line.strip()
        if line.startswith(">"):
            name = line[1:]
        elif "W" in line:
            hits.write(f"{name}\tREF_{line.count('W')}\t{line.index('W') + 1}\t{len(line)}\n")
"""


class StandInSearch(Annotator):
    """A stand-in sequence annotator: ``reference_homology`` (one of the vocabulary's ids, used in tests only), whose
    "tool" is :data:`STANDIN_TOOL` run with ``reporting.run_process``."""

    name = "reference_homology"
    tool = "standin"
    required_tools = ("standin_tool",)
    chunk_size = 1
    counter: Path
    version = "1.0"
    fail_on: str | None = None

    def describe(self, context: AnnotatorContext) -> AnnotatorDescription:
        return AnnotatorDescription(tool_version=self.version, version_source="live", parameters={"min_w": 1})

    def annotate(self, proteins, workdir: Path, context: AnnotatorContext):
        if self.fail_on and any(p.seq_key == self.fail_on for p in proteins):
            (workdir / "partial.txt").write_text("half written", encoding="utf-8")
            raise RuntimeError(f"the stand-in tool crashed (log: {workdir / 'partial.txt'})")
        fasta = workdir / "query.faa"
        fasta.write_text(proteins_fasta(proteins), encoding="utf-8")
        hits = workdir / "hits.tsv"
        run_process([sys.executable, "-c", STANDIN_TOOL, fasta, hits, self.counter], limit=context.limit, check=True)
        rows: dict[str, list[dict[str, Any]]] = {}
        for line in hits.read_text(encoding="utf-8").splitlines():
            key, ref, start, end = line.split("\t")
            rows.setdefault(key, []).append(
                {
                    "tool": self.tool,
                    "tool_version": self.version,
                    "method": upstream_method(self.tool, self.version),
                    "feature_type": "ref_hit",
                    "feature_id": ref,
                    "q_start": int(start),
                    "q_end": int(end),
                    "evidence_class": "sequence_similarity",
                    "level_hint": "E4",
                }
            )
        return rows


class StandInContext(Annotator):
    """A stand-in BGC-row annotator (``context_ingest``'s id, in tests only) that runs no tool."""

    name = "context_ingest"
    tool = "standin"
    bgc_rows = True
    calls: list[str]

    def describe(self, context):
        return AnnotatorDescription(tool_version="1.0", version_source="pinned")

    def annotate(self, proteins, workdir, context):
        self.calls.append("genes")
        return {}

    def annotate_bgcs(self, bgcs: list[BgcInput], workdir, context):
        self.calls.append("bgcs")
        return {
            bgc.bgc_id: [
                {
                    "tool": self.tool,
                    "tool_version": "1.0",
                    "method": upstream_method(self.tool, "1.0"),
                    "feature_type": "gcf_membership",
                    "feature_id": f"FAM_{bgc.bgc_id[-1]}",
                    "evidence_class": "imported_tool_output",
                    "level_hint": "E4",
                }
            ]
            for bgc in bgcs
        }


def _search(registry: dict, tmp_path: Path, **attributes: Any) -> StandInSearch:
    cls = type("Search", (StandInSearch,), {"counter": tmp_path / "runs.txt", **attributes})
    registry[cls.name] = cls
    return cls()


def _runs(tmp_path: Path) -> int:
    counter = tmp_path / "runs.txt"
    return len(counter.read_text(encoding="utf-8").splitlines()) if counter.exists() else 0


class TestTheRunner:
    def test_a_tool_runs_once_per_key_and_its_rows_reach_every_locus_tag(self, sample: Path, tmp_path: Path, registry):
        search = _search(registry, tmp_path)
        report = _run(sample, [search])
        assert _runs(tmp_path) == 3  # three distinct keys in chunks of one: TST_0001 and TST_0003 share one run
        assert report.status == "annotated"
        (run,) = _searched(report)
        assert (run.annotator, run.status, run.tool_version, run.version_source) == ("reference_homology", "done", "1.0", "live")
        assert (run.keys_searched, run.keys_with_rows) == (3, 2)  # MAW and MWWH hit; MKLP was searched, no hit
        table = (sample / step_reports.bgc_annotate_evidence_table("reference_homology")).read_text(encoding="utf-8")
        lines = table.splitlines()
        assert lines[0].split("\t") == list(GENE_EVIDENCE_COLUMNS)
        tags = [line.split("\t")[0] for line in lines[1:]]
        assert tags == ["TST_0002", "TST_0005"]  # locus_tag first, sorted; no row for a protein with no hit (§3.3)
        assert report.metadata["cache"]["reference_homology"]["chunks_run"] == 3
        # the no-hit protein is recorded as searched in the cache, with no row
        chunks = sorted((sample / "bgc_annotate" / "cache" / "reference_homology" / "chunks").glob("*.json"))
        stored = [json.loads(path.read_text(encoding="utf-8")) for path in chunks]
        assert {key: rows for chunk in stored for key, rows in chunk["rows"].items()}[sequence_key("MKLP")] == []
        manifest = json.loads((sample / "bgc_annotate/cache/reference_homology/manifest.json").read_text(encoding="utf-8"))
        assert manifest["tool_version"] == "1.0" and manifest["parameters"] == {"min_w": 1} and len(manifest["chunks"]) == 3
        # the tool's own files are kept per chunk (§2.1)
        assert len(list((sample / step_reports.BGC_ANNOTATE_RAW_DIR / "reference_homology").glob("*/hits.tsv"))) == 3

    def test_a_protein_two_tags_carry_is_reported_at_both(self, tmp_path: Path, registry):
        shared = {"TST_0001": ("XP_1.1", "MWWP"), "TST_0003": ("XP_3.1", "mwwp*")}  # one protein, as two tags carry it
        genes = [
            (tag, shared[tag][0], "ATGTGGTGGCCC" + "TAA", shared[tag][1], False) if tag in shared else (tag, *rest)
            for tag, *rest in GENES
        ]
        sample = _write_tree(tmp_path / "shared", genes=genes)
        search = _search(registry, tmp_path)
        report = _run(sample, [search])
        rows = (sample / step_reports.bgc_annotate_evidence_table("reference_homology")).read_text(encoding="utf-8").splitlines()[1:]
        by_tag = {line.split("\t")[0]: line.split("\t") for line in rows}
        assert {"TST_0001", "TST_0003"} <= set(by_tag)
        column = {name: index for index, name in enumerate(GENE_EVIDENCE_COLUMNS)}
        first, third = by_tag["TST_0001"], by_tag["TST_0003"]
        assert first[column["evidence_id"]] == third[column["evidence_id"]]  # one fact, computed once
        assert first[column["bgc_ids"]] == BGC_1 and third[column["bgc_ids"]] == f"{BGC_1};{BGC_2}"
        assert first[column["protein_id"]] == "XP_1.1" and third[column["protein_id"]] == "XP_3.1"
        assert report.tool_runs[0].keys_searched == 3

    def test_a_rerun_with_nothing_changed_runs_no_tool_and_writes_the_same_bytes(self, sample: Path, tmp_path: Path, registry):
        search = _search(registry, tmp_path)
        _run(sample, [search])
        table = sample / step_reports.bgc_annotate_evidence_table("reference_homology")
        before = table.read_bytes()
        report = _run(sample, [search])
        assert _runs(tmp_path) == 3  # no new run
        assert table.read_bytes() == before
        assert report.metadata["cache"]["reference_homology"]["chunks_run"] == 0
        assert report.metadata["cache"]["reference_homology"]["proteins_from_cache"] == 3

    def test_a_new_version_or_parameter_runs_every_protein_again(self, sample: Path, tmp_path: Path, registry):
        _run(sample, [_search(registry, tmp_path)])
        _run(sample, [_search(registry, tmp_path, version="1.1")])
        assert _runs(tmp_path) == 6
        chunks = list((sample / "bgc_annotate/cache/reference_homology/chunks").glob("*.json"))
        assert len(chunks) == 3  # the chunks of the old cache key are gone, and their raw files with them
        assert len(list((sample / step_reports.BGC_ANNOTATE_RAW_DIR / "reference_homology").iterdir())) == 3

    def test_a_new_protein_in_the_scope_is_the_only_one_searched(self, tmp_path: Path, registry):
        search = _search(registry, tmp_path)
        sample = _write_tree(tmp_path, bgcs={BGC_1: ["TST_0001", "TST_0002"]})
        _run(sample, [search])
        assert _runs(tmp_path) == 2
        _write_tree(tmp_path, bgcs={BGC_1: ["TST_0001", "TST_0002"], BGC_2: ["TST_0005"]})
        _run(sample, [search])
        assert _runs(tmp_path) == 3

    def test_a_failed_chunk_leaves_no_cache_entry_keeps_its_files_and_the_rerun_retries_only_it(self, sample: Path, tmp_path: Path, registry):
        failing = _search(registry, tmp_path, fail_on=sequence_key("MWWH"))
        report = _run(sample, [failing], cpus=1)
        (run,) = _searched(report)
        assert run.status == "failed" and "the stand-in tool crashed" in run.reason
        assert run.keys_searched is None
        assert report.status == "no_annotator_run"  # no annotator that writes evidence is done
        assert [w.annotator for w in report.bgc_annotate_warnings] == ["reference_homology"]
        assert not (sample / step_reports.bgc_annotate_evidence_table("reference_homology")).exists()
        raw = sample / step_reports.BGC_ANNOTATE_RAW_DIR / "reference_homology"
        # T761: no partial output becomes a chunk, but the failed chunk's files are kept apart, and the reason points at them
        assert not list(raw.glob(".tmp-*")) and [path.parent.name for path in raw.glob("*/partial.txt")] == [
            path.name for path in raw.glob(f"{runner.FAILED_WORK_PREFIX}*")
        ]
        (kept,) = raw.glob(f"{runner.FAILED_WORK_PREFIX}*")
        assert (kept / "partial.txt").read_text(encoding="utf-8") == "half written"
        assert f"(log: {kept / 'partial.txt'})" in run.reason and ".tmp-" not in run.reason
        assert f"the chunk's files are kept in {kept} until the next run of this annotator" in run.reason
        assert run.reason.count("RuntimeError: the stand-in tool crashed") == 1  # worded once, its type kept
        assert _runs(tmp_path) == 2  # the two other chunks ran and are cached
        fixed = _search(registry, tmp_path)
        report = _run(sample, [fixed])
        assert report.tool_runs[0].status == "done" and _runs(tmp_path) == 3  # only the failed chunk ran again
        assert not kept.exists() and not list(raw.glob("*/partial.txt"))  # the next run of the annotator removed the kept files
        cache = report.metadata["cache"]["reference_homology"]
        assert (cache["chunks_run"], cache["chunks_reused"], cache["proteins_searched_now"]) == (1, 2, 1)

    def test_a_chunk_stopped_by_the_job_keeps_no_files(self, sample: Path, tmp_path: Path, registry):
        """T761: only a chunk that failed keeps its files; one the job stopped (a cancel, the other branch's failure) has nothing to explain."""
        from funsuite_bgc_np.reporting import CommandStopped

        def stopped(self, proteins, workdir, context):
            (workdir / "partial.txt").write_text("half written", encoding="utf-8")
            raise CommandStopped("the job was cancelled", ["standin", "--run"])

        report = _run(sample, [_search(registry, tmp_path, annotate=stopped)], cpus=1)
        (run,) = _searched(report)
        assert run.status == "failed" and "CommandStopped: stopped because the job was cancelled" in run.reason and "files are kept in" not in run.reason
        raw = sample / step_reports.BGC_ANNOTATE_RAW_DIR / "reference_homology"
        assert not list(raw.glob(f"{runner.FAILED_WORK_PREFIX}*")) and not list(raw.glob(".tmp-*"))

    def test_a_table_of_an_annotator_that_did_not_run_is_removed(self, sample: Path, tmp_path: Path, registry):
        search = _search(registry, tmp_path)
        _run(sample, [search])
        report = _run(sample, [])
        assert not (sample / step_reports.bgc_annotate_evidence_table("reference_homology")).exists()
        # a built annotator left out is "not requested", never silently absent (§3.4)
        (run,) = _searched(report)
        assert run.status == "not_requested" and "tools.bgc_annotate" in run.reason
        assert report.status == "no_annotator_run"
        # its cache stays for a later run that lists it again
        _run(sample, [search])
        assert _runs(tmp_path) == 3

    def test_chunks_of_a_one_cpu_tool_run_side_by_side(self, sample: Path, tmp_path: Path, registry):
        state = {"now": 0, "most": 0}
        lock = threading.Lock()

        class OneCpu(StandInSearch):
            counter = tmp_path / "runs.txt"
            cpus_per_chunk = 1

            def annotate(self, proteins, workdir, context):
                assert context.cpus == 1
                with lock:
                    state["now"] += 1
                    state["most"] = max(state["most"], state["now"])
                time.sleep(0.3)
                with lock:
                    state["now"] -= 1
                return {}

        registry[OneCpu.name] = OneCpu
        _run(sample, [OneCpu()], cpus=3)
        assert state["most"] >= 2

    def test_a_chunk_of_a_tool_with_its_own_threads_gets_every_cpu(self, sample: Path, tmp_path: Path, registry):
        seen: list[int] = []

        class AllCpus(StandInSearch):
            counter = tmp_path / "runs.txt"

            def annotate(self, proteins, workdir, context):
                seen.append(context.cpus)
                return {}

        registry[AllCpus.name] = AllCpus
        _run(sample, [AllCpus()], cpus=4)
        assert seen == [4, 4, 4]

    def test_bgc_rows_are_written_and_cached(self, sample: Path, registry):
        cls = type("Context", (StandInContext,), {"calls": []})
        registry[cls.name] = cls
        report = _run(sample, [cls()])
        table = (sample / step_reports.bgc_annotate_evidence_table("context_ingest", bgc=True)).read_text(encoding="utf-8")
        assert [line.split("\t")[0] for line in table.splitlines()[1:]] == [BGC_1, BGC_2]  # bgc_id first (§3.2)
        assert report.status == "annotated" and cls.calls.count("bgcs") == 1
        _run(sample, [cls()])
        assert cls.calls.count("bgcs") == 1  # the BGC rows come from the cache

    @pytest.mark.parametrize(
        ("row", "says"),
        [
            ({"locus_tag": "TST_0001"}, "which the runner sets"),
            ({"feature_type": "orthology_og", "evidence_class": "orthology_transfer"}, "belongs to eggnog_mapper"),
            ({"feature_label": "a\tlabel"}, "a tab or a line break"),
        ],
    )
    def test_a_row_that_breaks_the_contract_fails_its_chunk(self, sample: Path, tmp_path: Path, registry, row, says):
        class Broken(StandInSearch):
            counter = tmp_path / "runs.txt"

            def annotate(self, proteins, workdir, context):
                good = {
                    "tool": "standin",
                    "tool_version": "1.0",
                    "method": upstream_method("standin", "1.0"),
                    "feature_type": "ref_hit",
                    "feature_id": "REF",
                    "evidence_class": "sequence_similarity",
                    "level_hint": "E4",
                }
                return {proteins[0].seq_key: [{**good, **row}]}

        registry[Broken.name] = Broken
        report = _run(sample, [Broken()])
        assert report.tool_runs[0].status == "failed" and says in report.tool_runs[0].reason
        assert not list((sample / "bgc_annotate/cache/reference_homology/chunks").glob("*.json"))

    def test_the_pre_flight_lists_the_tools_of_the_annotators_named(self, tmp_path: Path, registry):
        _search(registry, tmp_path)
        assert required_tools_for_step(BGC_ANNOTATE, annotators=["reference_homology"]) == ["standin_tool"]
        assert required_tools_for_step(BGC_ANNOTATE, annotators=[]) == []
        # the vocabulary marks reference_homology as a default annotator (decision 38): once built, it runs by default
        assert default_annotator_names() == ["reference_homology"]
        assert required_tools_for_step(BGC_ANNOTATE) == ["standin_tool"]


# --------------------------------------------------------------------------- the command


class TestReconciliationInTheRunner:
    """T279: the runner reconciles the rows of the annotators that finished, last, and writes the summaries in the
    report with reconciliation's own tool run; a reconciliation that fails leaves the report without summaries."""

    def test_every_gene_and_bgc_gets_its_summary_and_a_rerun_writes_the_same(self, sample: Path, tmp_path: Path, registry):
        search = _search(registry, tmp_path)
        context = type("Context", (StandInContext,), {"calls": []})
        registry[context.name] = context
        report = _run(sample, [search, context()])
        genes = {gene.locus_tag: gene for gene in report.genes}
        assert sorted(genes) == ["TST_0001", "TST_0002", "TST_0003", "TST_0004", "TST_0005"]
        # E4 references (identity under the E3 threshold) give a level, never a role; a searched protein with no row is E5
        assert (genes["TST_0002"].level, genes["TST_0002"].role) == ("E4", "unknown_conserved")
        assert (genes["TST_0001"].level, genes["TST_0001"].role) == ("E5", "unknown")
        assert genes["TST_0001"].tools_run == ["context_ingest", "reference_homology"]
        assert genes["TST_0004"].tools_run == [] and genes["TST_0004"].flags[0].flag == "no_usable_translation"
        bgc = next(b for b in report.bgcs if b.bgc_id == BGC_1)
        assert [row.feature_type for row in bgc.context_rows.values()] == ["gcf_membership"]
        (reconcile_run,) = [run for run in report.tool_runs if run.annotator == "annotation_reconcile"]
        assert reconcile_run.status == "done" and reconcile_run.tool == "funsuite"
        assert [db.name for db in reconcile_run.databases] == [
            "annotation_policies.yaml",
            "annotation_class_map.yaml",
            "primary_metabolism_kos.yaml",
            "kegg/ko_specificity.tsv",  # T493
            "naming/uninformative_products.yaml",  # T475: the list of input products FunSuite does not keep, part of the version
            "refhits/reference_name_to_class.tsv",  # T534: the PI's table of reference entries and their class, part of the version
            "naming/name_rules.yaml",  # T476: the four naming tables of policy P18, part of the reconciliation version
            "naming/core_architecture_names.yaml",
            "naming/family_name_templates.yaml",
            "naming/mibig_compound_stems.yaml",
            "naming/starship_component_names.yaml",  # T628: the names of the Starship components (rung N0)
            "naming/superfamily_names.tsv",  # T778: the PI's signed tables of the protein-signature rungs N6a and N6b
            "naming/cdd_panther_names.tsv",
            "tcdb/transport_calls.yaml",  # T539: which TCDB calls count as transport, part of the reconciliation version
            "structure_search/te_like_units.tsv",  # T785: the list of P2's review flag structure_te_like, part of the reconciliation version
            "localization/gpi_proxy_calibration.json",  # T481: the GPI proxy's measurement, part of the reconciliation version
        ]
        assert report.reconciliation_version == report.metadata["reconciliation"]["version"]
        p4 = report.metadata["reconciliation"]["p4"]
        assert p4["status"] == "listed" and p4["kos"] > 0 and p4["decision_card"] == "T346"  # decision 42: the KEGG map list
        again = _run(sample, [search, context()])
        assert [g.model_dump() for g in again.genes] == [g.model_dump() for g in report.genes]
        assert [b.model_dump() for b in again.bgcs] == [b.model_dump() for b in report.bgcs]

    def test_a_reconciliation_that_fails_is_a_failed_run_and_no_summary(self, sample: Path, tmp_path: Path, registry, monkeypatch):

        def broken(*args, **kwargs):
            raise ValueError("a class map that breaks its rules")

        monkeypatch.setattr(runner, "reconcile", broken)
        report = _run(sample, [_search(registry, tmp_path)])
        assert report.genes == [] and report.bgcs == [] and report.reconciliation_version is None
        (failed,) = [run for run in report.tool_runs if run.annotator == "annotation_reconcile"]
        assert failed.status == "failed" and "a class map that breaks its rules" in failed.reason
        assert any(w.annotator == "annotation_reconcile" for w in report.bgc_annotate_warnings)
        assert report.status == "annotated" and _report(sample) == report  # the annotators' work stands
        assert pipeline_runner.bgc_annotate_card(report).endswith(
            "reconciliation failed, no gene or BGC summary (reconciliation failed: ValueError: a class map that breaks its rules)"
        )


class TestAnAnnotatorOfSeveralTools:
    """T275: an annotator that runs several tools records one tool run per tool, each counting the proteins with a row
    that names it; a tool that did not run in the sample is ``not_requested`` with its reason (data dictionary §8.F)."""

    @staticmethod
    def _several(registry: dict, tmp_path: Path, tool_runs, finish=None) -> StandInSearch:
        entries = tuple(tool_runs)

        def describe(self, context):
            return AnnotatorDescription(tool_version="1.0", version_source="live", parameters={"min_w": 1}, tool_runs=entries)

        attributes: dict[str, Any] = {"describe": describe}
        if finish is not None:
            attributes["finish"] = finish
        return _search(registry, tmp_path, **attributes)

    def test_one_tool_run_per_tool_and_a_licensed_tool_not_installed(self, sample: Path, tmp_path: Path, registry):
        search = self._several(
            registry,
            tmp_path,
            [
                ToolRunDescription(tool="standin", tool_version="1.0", version_source="live", wall_time_s=0.5),
                ToolRunDescription(tool="licensed", not_run_reason="not installed (licensed, optional)"),
            ],
        )
        report = _run(sample, [search])
        assert [(run.tool, run.status) for run in _searched(report)] == [("standin", "done"), ("licensed", "not_requested")]
        done, absent = _searched(report)
        assert (done.keys_searched, done.keys_with_rows, done.wall_time_s) == (3, 2, 0.5)
        assert absent.reason == "not installed (licensed, optional)" and absent.keys_searched is None
        assert report.status == "annotated" and BgcAnnotateReport.model_validate(report.model_dump())

    @pytest.mark.parametrize(
        ("tool_runs", "says"),
        [
            ([ToolRunDescription(tool="other", tool_version="1.0", version_source="live")], "wrote rows of standin"),
            ([ToolRunDescription(tool="standin", not_run_reason="left out")], "standin did not run, yet"),
            (
                [ToolRunDescription(tool="standin", tool_version="1.0", version_source="live")] * 2,
                "names a tool twice",
            ),
        ],
    )
    def test_rows_that_no_tool_run_explains_fail_the_annotator(self, sample: Path, tmp_path: Path, registry, tool_runs, says):
        report = _run(sample, [self._several(registry, tmp_path, tool_runs)])
        assert {run.status for run in _searched(report)} <= {"failed", "not_requested"}
        assert any(run.status == "failed" and says in (run.reason or "") for run in _searched(report))
        assert report.status == "no_annotator_run"
        assert not (sample / step_reports.bgc_annotate_evidence_table("reference_homology")).exists()

    def test_finish_sees_every_row_from_the_run_and_the_cache(self, sample: Path, tmp_path: Path, registry):
        seen: list[int] = []

        def finish(self, description, rows, context):
            seen.append(sum(len(r) for r in rows.values()))
            assert set(rows) == set(context.proteins)  # every protein of the scope, "no hit" ones as []
            return replace(description, summary={"rows": seen[-1]}, notes=("counted",))

        search = self._several(
            registry, tmp_path, [ToolRunDescription(tool="standin", tool_version="1.0", version_source="live")], finish
        )
        first = _run(sample, [search])
        second = _run(sample, [search])
        assert seen == [2, 2] and _runs(tmp_path) == 3  # the second run read the cache: no tool ran, finish saw its rows
        assert first.metadata["annotator_summaries"]["reference_homology"] == {"rows": 2} == second.metadata["annotator_summaries"]["reference_homology"]
        assert any(w.message == "counted" for w in second.bgc_annotate_warnings)


class StandInDigests(StandInSearch):
    """A stand-in whose rows also read something of each protein besides its sequence that the cache key does not hold
    (as ``localization`` reads the protein's own result in the step's InterProScan run, T345): ``digests`` gives that
    digest by translation (``"0"`` when it names none), and ``searched`` lists the translations each chunk was given."""

    chunk_size = 3
    digests: dict[str, str] = {}
    searched: list[list[str]]

    def describe(self, context):
        return replace(
            super().describe(context),
            protein_digests={key: self.digests.get(protein.translation, "0") for key, protein in context.proteins.items()},
        )

    def annotate(self, proteins, workdir, context):
        self.searched.append(sorted(protein.translation for protein in proteins))
        return super().annotate(proteins, workdir, context)


class TestADigestPerProtein:
    """T345: an annotator that gives a digest per protein (``AnnotatorDescription.protein_digests``) has a protein
    searched again, alone, when its digest changes; the others, and every other annotator's cache, are served as before."""

    @staticmethod
    def _digests(registry: dict, tmp_path: Path, searched: list[list[str]], **digests: str) -> StandInDigests:
        cls = type("Digests", (StandInDigests,), {"counter": tmp_path / "runs.txt", "digests": digests, "searched": searched})
        registry[cls.name] = cls
        return cls()

    @staticmethod
    def _stored(sample: Path) -> list[dict[str, Any]]:
        chunks = sorted((sample / "bgc_annotate/cache/reference_homology/chunks").glob("*.json"))
        return [json.loads(path.read_text(encoding="utf-8")) for path in chunks]

    def test_only_a_protein_whose_digest_changed_is_searched_again(self, sample: Path, tmp_path: Path, registry):
        searched: list[list[str]] = []
        table = sample / step_reports.bgc_annotate_evidence_table("reference_homology")
        _run(sample, [self._digests(registry, tmp_path, searched)])
        first = table.read_bytes()
        assert searched == [["MAW", "MKLP", "MWWH"]]
        [stored] = self._stored(sample)
        assert stored["digests"] == {sequence_key(t): "0" for t in ("MAW", "MKLP", "MWWH")}  # kept with the chunk
        report = _run(sample, [self._digests(registry, tmp_path, searched, MWWH="1")])
        assert searched[1:] == [["MWWH"]]  # the one protein whose digest changed, alone; the cache key is the same
        cache = report.metadata["cache"]["reference_homology"]
        assert (cache["chunks_run"], cache["chunks_reused"], cache["proteins_searched_now"], cache["proteins_from_cache"]) == (1, 1, 1, 2)
        assert table.read_bytes() == first  # the stand-in's rows read the sequence only: the same rows
        assert len(self._stored(sample)) == 2  # the first chunk still serves the two others, its file unchanged
        _run(sample, [self._digests(registry, tmp_path, searched, MWWH="1")])
        assert len(searched) == 2 and table.read_bytes() == first  # nothing changed: nothing searched
        # back to the first digest: the first chunk holds it again, the second chunk serves no protein and goes
        _run(sample, [self._digests(registry, tmp_path, searched)])
        assert len(searched) == 2 and table.read_bytes() == first
        [stored] = self._stored(sample)
        assert len(stored["subjects"]) == 3
        assert len(list((sample / step_reports.BGC_ANNOTATE_RAW_DIR / "reference_homology").iterdir())) == 1

    def test_a_chunk_that_holds_no_digest_is_searched_again(self, sample: Path, tmp_path: Path, registry):
        _run(sample, [_search(registry, tmp_path)])  # the same cache key, chunks of one protein, no digest
        stored = self._stored(sample)
        assert len(stored) == 3 and not any("digests" in chunk for chunk in stored)  # the file it always wrote
        searched: list[list[str]] = []
        _run(sample, [self._digests(registry, tmp_path, searched)])
        assert searched == [["MAW", "MKLP", "MWWH"]]  # a protein whose digest a chunk does not hold is not served
        [stored] = self._stored(sample)  # the chunks that served nothing are gone, with their raw files
        assert set(stored["digests"]) == {sequence_key(t) for t in ("MAW", "MKLP", "MWWH")}
        assert len(list((sample / step_reports.BGC_ANNOTATE_RAW_DIR / "reference_homology").iterdir())) == 1


class StandInReading(StandInSearch):
    """A stand-in whose rows read its tool's kept output by a rule apart from the tool run (T333, decision 42):
    ``label``, its reading parameter, is each row's ``feature_label``; :meth:`reread` makes the rows from a chunk's kept
    ``hits.tsv`` exactly as :meth:`annotate` does, and records the proteins (translations) of each chunk it re-read.
    ``one_key`` puts the label in the cache key's parameters instead, as every annotator did before T333."""

    label = "first"
    min_w = 1
    one_key = False
    fail_reread = False
    reread_calls: list[list[str]]

    def describe(self, context):
        if self.one_key:
            return AnnotatorDescription(tool_version=self.version, version_source="live", parameters={"min_w": self.min_w, "label": self.label})
        return AnnotatorDescription(
            tool_version=self.version, version_source="live", parameters={"min_w": self.min_w}, reading_parameters={"label": self.label}
        )

    def _read(self, directory: Path, proteins) -> dict[str, list[dict[str, Any]]]:
        wanted = {protein.seq_key for protein in proteins}
        rows: dict[str, list[dict[str, Any]]] = {}
        for line in (directory / "hits.tsv").read_text(encoding="utf-8").splitlines():
            key, ref, start, end = line.split("\t")
            if key in wanted:
                rows.setdefault(key, []).append(
                    {
                        "tool": self.tool,
                        "tool_version": self.version,
                        "method": upstream_method(self.tool, self.version),
                        "feature_type": "ref_hit",
                        "feature_id": ref,
                        "feature_label": self.label,
                        "q_start": int(start),
                        "q_end": int(end),
                        "evidence_class": "sequence_similarity",
                        "level_hint": "E4",
                    }
                )
        return rows

    def annotate(self, proteins, workdir, context):
        super().annotate(proteins, workdir, context)  # the tool runs and writes hits.tsv in the chunk's directory
        return self._read(workdir, proteins)

    def reread(self, proteins, raw_dir, context):
        type(self).reread_calls.append(sorted(protein.translation for protein in proteins))
        if self.fail_reread:
            raise ValueError("the kept hits.tsv cannot be read")
        return self._read(raw_dir, proteins)


class StandInReadingNoReread(StandInReading):
    """A stand-in with a reading key that cannot re-read (it does not override :meth:`Annotator.reread`)."""

    reread = Annotator.reread


class TestAReadingKey:
    """T333 (decision 42, option B): an annotator whose rows are made from its kept raw files gives what decides only
    its reading apart (``reading_parameters``); a change of it re-reads every cached chunk's raw files and runs no tool,
    a change of the tool run still runs it, a chunk whose raw files are gone runs again, and rows of another reading are
    never served. Every other annotator's key, chunk files and manifest are as before."""

    TABLE = step_reports.bgc_annotate_evidence_table("reference_homology")
    CHUNKS = "bgc_annotate/cache/reference_homology/chunks"
    MANIFEST = "bgc_annotate/cache/reference_homology/manifest.json"

    @staticmethod
    def _reading(registry: dict, tmp_path: Path, calls: list, base: type = StandInReading, **attributes: Any) -> StandInReading:
        cls = type("Reading", (base,), {"counter": tmp_path / "runs.txt", "reread_calls": calls, **attributes})
        registry[cls.name] = cls
        return cls()

    def _labels(self, sample: Path) -> set[str]:
        column = GENE_EVIDENCE_COLUMNS.index("feature_label")
        return {line.split("\t")[column] for line in (sample / self.TABLE).read_text(encoding="utf-8").splitlines()[1:]}

    def _stored(self, sample: Path) -> dict[str, dict[str, Any]]:
        return {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in sorted((sample / self.CHUNKS).glob("*.json"))}

    @staticmethod
    def _raw(sample: Path) -> dict[str, bytes]:
        raw = sample / step_reports.BGC_ANNOTATE_RAW_DIR / "reference_homology"
        return {path.relative_to(raw).as_posix(): path.read_bytes() for path in sorted(raw.rglob("*")) if path.is_file()}

    def test_a_reading_change_re_reads_the_kept_raw_files_and_runs_no_tool(self, sample: Path, tmp_path: Path, registry):
        calls: list[list[str]] = []
        first = _run(sample, [self._reading(registry, tmp_path, calls)])
        assert _runs(tmp_path) == 3 and calls == [] and self._labels(sample) == {"first"}
        raw = self._raw(sample)
        second = _run(sample, [self._reading(registry, tmp_path, calls, label="second")])
        assert _runs(tmp_path) == 3  # no tool ran: the three chunks were re-read from their raw files
        assert sorted(calls) == [["MAW"], ["MKLP"], ["MWWH"]]
        assert self._labels(sample) == {"second"}  # no row of the first reading is served
        before, after = first.metadata["cache"]["reference_homology"], second.metadata["cache"]["reference_homology"]
        assert after["cache_key"] == before["cache_key"] and after["reading_key"] != before["reading_key"]
        assert {name: after[name] for name in ("chunks_run", "chunks_reused", "chunks_reread", "proteins_reread", "proteins_searched_now", "proteins_from_cache")} == {
            "chunks_run": 0, "chunks_reused": 0, "chunks_reread": 3, "proteins_reread": 3, "proteins_searched_now": 0, "proteins_from_cache": 3
        }
        assert self._raw(sample) == raw  # the raw files stay as the tool wrote them, under the same chunk ids
        stored = self._stored(sample)
        assert len(stored) == 3 and {chunk["reading_key"] for chunk in stored.values()} == {after["reading_key"]}
        manifest = json.loads((sample / self.MANIFEST).read_text(encoding="utf-8"))
        assert (manifest["parameters"], manifest["reading_parameters"], manifest["reading_key"]) == ({"min_w": 1}, {"label": "second"}, after["reading_key"])
        assert manifest["cache_key"] == after["cache_key"]
        # the rows a run of the tool with the second reading makes, byte for byte
        fresh = _write_tree(tmp_path / "fresh")
        _run(fresh, [self._reading(registry, tmp_path / "fresh", [], label="second")])
        assert (sample / self.TABLE).read_bytes() == (fresh / self.TABLE).read_bytes()
        # a re-run with nothing changed serves the re-read chunks: nothing runs, nothing is read again
        third = _run(sample, [self._reading(registry, tmp_path, calls, label="second")])
        assert _runs(tmp_path) == 3 and len(calls) == 3
        cache = third.metadata["cache"]["reference_homology"]
        assert (cache["chunks_reused"], cache["chunks_reread"], cache["chunks_run"]) == (3, 0, 0)

    def test_a_change_of_the_tool_run_still_runs_the_tool(self, sample: Path, tmp_path: Path, registry):
        calls: list[list[str]] = []
        _run(sample, [self._reading(registry, tmp_path, calls)])
        report = _run(sample, [self._reading(registry, tmp_path, calls, version="1.1", label="second")])
        assert _runs(tmp_path) == 6 and calls == []  # the tool's version is the cache key's: every protein again
        cache = report.metadata["cache"]["reference_homology"]
        assert (cache["chunks_run"], cache["chunks_reread"]) == (3, 0) and self._labels(sample) == {"second"}

    def test_a_chunk_whose_raw_files_are_gone_runs_again_and_the_log_says_so(self, sample: Path, tmp_path: Path, registry):
        calls: list[list[str]] = []
        _run(sample, [self._reading(registry, tmp_path, calls)])
        raw = sample / step_reports.BGC_ANNOTATE_RAW_DIR / "reference_homology"
        gone = sorted(raw.iterdir())[0]
        for path in gone.iterdir():
            path.unlink()
        gone.rmdir()
        lines: list[str] = []
        scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
        report = run_bgc_annotate(
            scope, sample / step_reports.BGC_ANNOTATE_REPORT, [self._reading(registry, tmp_path, calls, label="second")], cpus=1, log=lines.append
        )
        assert _runs(tmp_path) == 4 and len(calls) == 2  # one chunk ran, the two others were re-read
        cache = report.metadata["cache"]["reference_homology"]
        assert (cache["chunks_run"], cache["chunks_reread"], cache["proteins_searched_now"]) == (1, 2, 1)
        assert any("1 cached chunk(s) were read by another reading and their raw files are gone: their 1 protein(s) are searched again" in line for line in lines)
        assert self._labels(sample) == {"second"}

    def test_a_re_read_that_fails_keeps_the_chunk_and_runs_no_tool(self, sample: Path, tmp_path: Path, registry):
        calls: list[list[str]] = []
        _run(sample, [self._reading(registry, tmp_path, calls)])
        stored, raw = self._stored(sample), self._raw(sample)
        report = _run(sample, [self._reading(registry, tmp_path, calls, label="second", fail_reread=True)])
        (run,) = _searched(report)
        assert run.status == "failed" and "could not be re-read from its raw files" in run.reason
        assert "the next run reads them again" in run.reason and "the kept hits.tsv cannot be read" in run.reason
        assert _runs(tmp_path) == 3 and not (sample / self.TABLE).exists()  # the tool did not run instead
        assert self._stored(sample) == stored and self._raw(sample) == raw  # nothing of the cache was lost
        fixed = _run(sample, [self._reading(registry, tmp_path, calls, label="second")])
        assert _searched(fixed)[0].status == "done" and _runs(tmp_path) == 3 and self._labels(sample) == {"second"}

    def test_an_annotator_that_cannot_re_read_runs_again_as_before(self, sample: Path, tmp_path: Path, registry):
        calls: list[list[str]] = []
        _run(sample, [self._reading(registry, tmp_path, calls, base=StandInReadingNoReread)])
        lines: list[str] = []
        scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
        annotator = self._reading(registry, tmp_path, calls, base=StandInReadingNoReread, label="second")
        run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [annotator], cpus=2, log=lines.append)
        assert _runs(tmp_path) == 6 and calls == [] and self._labels(sample) == {"second"}
        assert any("cannot re-read raw files: their 3 protein(s) are searched again" in line for line in lines)

    def test_a_chunk_whose_proteins_left_the_scope_is_re_read_for_those_it_still_holds(self, tmp_path: Path, registry):
        calls: list[list[str]] = []
        sample = _write_tree(tmp_path)
        _run(sample, [self._reading(registry, tmp_path, calls, chunk_size=3)])
        [(old_id, _chunk)] = self._stored(sample).items()
        _write_tree(tmp_path, bgcs={BGC_1: ["TST_0001", "TST_0002", "TST_0003"]})  # MWWH (TST_0005) leaves the scope
        report = _run(sample, [self._reading(registry, tmp_path, calls, chunk_size=3, label="second")])
        assert _runs(tmp_path) == 1 and calls == [["MAW", "MKLP"]]
        [(new_id, chunk)] = self._stored(sample).items()
        assert new_id != old_id and sorted(chunk["subjects"]) == sorted(sequence_key(t) for t in ("MAW", "MKLP"))
        raw = sample / step_reports.BGC_ANNOTATE_RAW_DIR / "reference_homology"
        assert [path.name for path in raw.iterdir()] == [new_id]  # the raw files moved to the chunk's new id
        assert report.metadata["cache"]["reference_homology"]["proteins_reread"] == 2 and self._labels(sample) == {"second"}

    def test_a_cache_stored_before_the_reading_key_is_re_read_when_its_tool_run_is_this_one(self, sample: Path, tmp_path: Path, registry):
        calls: list[list[str]] = []
        first = _run(sample, [self._reading(registry, tmp_path, calls, one_key=True)])  # one key, as before T333
        old_ids = set(self._stored(sample))
        assert not any("reading_key" in chunk for chunk in self._stored(sample).values())
        assert "reading_key" not in json.loads((sample / self.MANIFEST).read_text(encoding="utf-8"))
        report = _run(sample, [self._reading(registry, tmp_path, calls, label="second")])
        assert _runs(tmp_path) == 3 and len(calls) == 3  # the tool run is this one: re-read, never run again
        cache = report.metadata["cache"]["reference_homology"]
        assert cache["cache_key"] != first.metadata["cache"]["reference_homology"]["cache_key"] and cache["chunks_reread"] == 3
        stored = self._stored(sample)
        assert not set(stored) & old_ids and all(chunk["cache_key"] == cache["cache_key"] for chunk in stored.values())
        raw = sample / step_reports.BGC_ANNOTATE_RAW_DIR / "reference_homology"
        assert sorted(path.name for path in raw.iterdir()) == sorted(stored)  # moved under the ids of this cache key
        assert self._labels(sample) == {"second"}
        assert json.loads((sample / self.MANIFEST).read_text(encoding="utf-8"))["reading_key"] == cache["reading_key"]
        _run(sample, [self._reading(registry, tmp_path, calls, label="second")])
        assert _runs(tmp_path) == 3 and len(calls) == 3  # served from now on

    def test_a_cache_stored_before_the_reading_key_that_fails_its_re_read_keeps_its_manifest(self, sample: Path, tmp_path: Path, registry):
        calls: list[list[str]] = []
        _run(sample, [self._reading(registry, tmp_path, calls, one_key=True)])
        manifest, stored, raw = (sample / self.MANIFEST).read_bytes(), self._stored(sample), self._raw(sample)
        report = _run(sample, [self._reading(registry, tmp_path, calls, label="second", fail_reread=True)])
        assert _searched(report)[0].status == "failed" and _runs(tmp_path) == 3
        # the manifest is what shows the next run that this cache's tool run is its own: it stays, with the chunks
        assert (sample / self.MANIFEST).read_bytes() == manifest and self._stored(sample) == stored and self._raw(sample) == raw
        fixed = _run(sample, [self._reading(registry, tmp_path, calls, label="second")])
        assert _searched(fixed)[0].status == "done" and _runs(tmp_path) == 3 and self._labels(sample) == {"second"}

    @pytest.mark.parametrize(
        "change",
        [
            pytest.param("version", id="another tool version"),
            pytest.param("parameter", id="another tool parameter"),
            pytest.param("manifest", id="a manifest that does not give its key"),
            pytest.param("no manifest", id="no manifest"),
        ],
    )
    def test_a_cache_stored_before_the_reading_key_of_another_tool_run_runs_again(self, sample: Path, tmp_path: Path, registry, change: str):
        calls: list[list[str]] = []
        one_key = {"version": "0.9"} if change == "version" else {"min_w": 2} if change == "parameter" else {}
        _run(sample, [self._reading(registry, tmp_path, calls, one_key=True, **one_key)])
        manifest_path = sample / self.MANIFEST
        if change == "manifest":
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["parameters"]["label"] = "another"  # the recorded key is no longer the key of its values
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        elif change == "no manifest":
            manifest_path.unlink()
        assert len(self._raw(sample)) == 6  # every chunk kept its raw files: what decides is the tool run alone
        _run(sample, [self._reading(registry, tmp_path, calls, label="second")])
        assert _runs(tmp_path) == 6 and calls == [] and self._labels(sample) == {"second"}

    def test_an_annotator_without_a_reading_key_keeps_its_key_and_files(self, sample: Path, tmp_path: Path, registry):
        search = _search(registry, tmp_path)
        report = _run(sample, [search])
        cache = report.metadata["cache"]["reference_homology"]
        assert set(cache) == {"cache_key", "chunks_run", "chunks_reused", "proteins_searched_now", "proteins_from_cache"}
        payload = {"annotator": "reference_homology", "tool": "standin", "tool_version": "1.0", "databases": [], "parameters": {"min_w": 1}}
        text = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        assert cache["cache_key"] == hashlib.sha256(text.encode("utf-8")).hexdigest()  # the formula of T265, unchanged
        description = search.describe(None)
        assert cache_key_of(search, description) == cache["cache_key"] and reading_key_of(search, description) is None
        assert all(set(chunk) == {"cache_key", "chunk_id", "subjects", "rows"} for chunk in self._stored(sample).values())
        manifest = json.loads((sample / self.MANIFEST).read_text(encoding="utf-8"))
        assert set(manifest) == {"annotator", "tool", "cache_key", "tool_version", "version_source", "databases", "parameters", "chunks", "bgc_chunk"}


class StandInMaker(Annotator):
    """A stand-in maker of a run (``interproscan_ingest``'s id, in tests only): each chunk writes its keys to its raw
    directory, and :meth:`finish` writes the run of the scope from the chunks it is given (T316)."""

    name = "interproscan_ingest"
    tool = "standin"
    provides_run = "toyrun"
    chunk_size = 2
    write_run = True
    chunk_dirs_seen: list[list[str]]
    annotated: list[int]

    def describe(self, context):
        return AnnotatorDescription(tool_version="1.0", version_source="live")

    def annotate(self, proteins, workdir, context):
        type(self).annotated.append(len(proteins))
        (workdir / "keys.txt").write_text("".join(f"{p.seq_key}\n" for p in proteins), encoding="utf-8")
        return {}

    def finish(self, description, rows, context):
        type(self).chunk_dirs_seen.append([d.name for d in context.chunk_dirs])
        if self.write_run:
            target = context.step_dir / self.provides_run
            target.mkdir(parents=True, exist_ok=True)
            (target / "keys.txt").write_text("".join((d / "keys.txt").read_text(encoding="utf-8") for d in context.chunk_dirs))
        return description


class StandInReader(Annotator):
    """A stand-in reader of the run (``localization``'s id, in tests only): it records the runs it was handed."""

    name = "localization"
    tool = "standin"
    reads_runs = ("toyrun",)
    handed: list[dict[str, Path]]

    def describe(self, context):
        type(self).handed.append(dict(context.runs))
        if "toyrun" not in context.runs:
            raise FileNotFoundError("the toy run was not made in this step run")
        keys = (context.runs["toyrun"] / "keys.txt").read_text(encoding="utf-8").split()
        return AnnotatorDescription(tool_version="1.0", version_source="live", parameters={"keys": len(keys)})

    def annotate(self, proteins, workdir, context):
        return {}


class TestARunMadeForTheAnnotatorsAfterIt:
    """T316: an annotator that makes a run (``provides_run``) for annotators after it (``reads_runs``), as
    ``interproscan_ingest`` makes the InterProScan run of the BGC proteins that ``localization`` and
    ``transcription_factors`` read (decision 41)."""

    @staticmethod
    def _pair(registry: dict, **maker: Any) -> tuple[StandInMaker, StandInReader]:
        maker_cls = type("Maker", (StandInMaker,), {"chunk_dirs_seen": [], "annotated": [], **maker})
        reader_cls = type("Reader", (StandInReader,), {"handed": []})
        registry[maker_cls.name] = maker_cls
        registry[reader_cls.name] = reader_cls
        return maker_cls(), reader_cls()

    def test_the_maker_runs_first_and_the_reader_is_handed_its_run(self, sample: Path, registry):
        maker, reader = self._pair(registry)
        report = _run(sample, [reader, maker])  # given in any order: the vocabulary's order runs the maker first
        run_dir = sample / "bgc_annotate" / "toyrun"
        assert type(reader).handed == [{"toyrun": run_dir}]
        assert len((run_dir / "keys.txt").read_text().split()) == 3  # every key of the scope
        assert [len(names) for names in type(maker).chunk_dirs_seen] == [2]  # two chunks (of 2 and 1), sorted
        assert type(maker).chunk_dirs_seen[0] == sorted(type(maker).chunk_dirs_seen[0])
        assert {run.annotator: run.status for run in _searched(report)} == {"interproscan_ingest": "done", "localization": "done"}

    def test_a_reader_without_its_maker_is_refused_and_alone_is_handed_nothing(self, sample: Path, registry):
        maker, reader = self._pair(registry)
        with pytest.raises(ValueError, match="list interproscan_ingest too"):
            resolve_annotators(["localization"])
        assert [a.name for a in resolve_annotators(["localization", "interproscan_ingest"])] == ["interproscan_ingest", "localization"]
        (sample / "bgc_annotate" / "toyrun").mkdir(parents=True)  # an earlier step run's: never handed over
        report = _run(sample, [reader])
        assert type(reader).handed == [{}]
        runs = {run.annotator: run for run in report.tool_runs}
        assert runs["localization"].status == "failed" and "not made in this step run" in runs["localization"].reason
        assert runs["interproscan_ingest"].status == "not_requested"
        assert not (sample / "bgc_annotate" / "toyrun").exists()  # nothing stale stays to be read

    def test_a_maker_that_writes_no_run_fails_and_its_reader_gets_none(self, sample: Path, registry):
        maker, reader = self._pair(registry, write_run=False)
        report = _run(sample, [maker, reader])
        runs = {run.annotator: run for run in report.tool_runs}
        assert runs["interproscan_ingest"].status == "failed" and "finished without writing its toyrun run" in runs["interproscan_ingest"].reason
        assert type(reader).handed == [{}] and runs["localization"].status == "failed"

    def test_a_cached_chunk_whose_raw_files_are_gone_runs_again(self, sample: Path, registry):
        maker, reader = self._pair(registry)
        _run(sample, [maker, reader])
        assert type(maker).annotated == [2, 1]
        second = _run(sample, [maker, reader])
        assert type(maker).annotated == [2, 1] and second.metadata["cache"]["interproscan_ingest"]["chunks_reused"] == 2
        raw = sample / step_reports.BGC_ANNOTATE_RAW_DIR / "interproscan_ingest"
        gone = sorted(d for d in raw.iterdir() if d.is_dir())[0]
        (gone / "keys.txt").unlink()
        gone.rmdir()
        third = _run(sample, [maker, reader])
        assert len(type(maker).annotated) == 3 and third.metadata["cache"]["interproscan_ingest"]["chunks_run"] == 1
        assert len((sample / "bgc_annotate" / "toyrun" / "keys.txt").read_text().split()) == 3


class StandInRowProvider(Annotator):
    """A stand-in annotator whose rows a later one reads (``reference_homology``'s id, in tests only): one ``ref_hit``-like
    row per protein, unless ``fail``."""

    name = "reference_homology"
    tool = "standin"
    fail = False

    def describe(self, context):
        if self.fail:
            raise RuntimeError("the stand-in provider fails")
        return AnnotatorDescription(tool_version="1.0", version_source="live")

    def annotate(self, proteins, workdir, context):
        return {
            p.seq_key: [
                {
                    "tool": "standin",
                    "tool_version": "1.0",
                    "method": upstream_method("standin", "1.0"),
                    "db_name": "refs",
                    "db_version": "1",
                    "feature_type": "ref_hit",
                    "feature_id": f"refs:{p.translation}",
                    "evidence_class": "sequence_similarity",
                    "level_hint": "E3",
                    "qualifiers": {},
                }
            ]
            for p in proteins
        }


class StandInRowReader(Annotator):
    """A stand-in reader of another annotator's rows (``p450``'s id, in tests only): it records what it was handed."""

    name = "p450"
    tool = "standin"
    reads_rows = ("reference_homology", "eggnog_mapper")
    handed: list[dict[str, Any]]

    def describe(self, context):
        type(self).handed.append({name: {key: [r["feature_id"] for r in rows] for key, rows in by_key.items()} for name, by_key in context.rows.items()})
        return AnnotatorDescription(tool_version="1.0", version_source="live")

    def annotate(self, proteins, workdir, context):
        return {}


class TestTheRowsOfAnEarlierAnnotator:
    """T278: an annotator that reads the rows of annotators before it in the vocabulary's order (``reads_rows``), as
    ``p450`` reads ``reference_homology``'s and ``eggnog_mapper``'s; optional: the runner hands over the rows of those
    that finished in the same step run, never a table an earlier run left."""

    @staticmethod
    def _pair(registry: dict, **provider: Any) -> tuple[StandInRowProvider, StandInRowReader]:
        provider_cls = type("Provider", (StandInRowProvider,), dict(provider))
        reader_cls = type("Reader", (StandInRowReader,), {"handed": []})
        registry[provider_cls.name] = provider_cls
        registry[reader_cls.name] = reader_cls
        return provider_cls(), reader_cls()

    def test_the_reader_is_handed_the_rows_by_sequence_key(self, sample: Path, registry):
        provider, reader = self._pair(registry)
        _run(sample, [reader, provider])
        (handed,) = type(reader).handed
        assert set(handed) == {"reference_homology"}  # eggnog_mapper did not run: absent, not empty
        assert handed["reference_homology"] == {
            sequence_key("MKLP"): ["refs:MKLP"],
            sequence_key("MAW"): ["refs:MAW"],
            sequence_key("MWWH"): ["refs:MWWH"],
        }
        # the provider's rows come from its cache on a second run, and are handed over the same
        _run(sample, [reader, provider])
        assert type(reader).handed[1] == handed

    def test_alone_or_after_a_failed_provider_the_reader_gets_nothing(self, sample: Path, registry):
        provider, reader = self._pair(registry)
        _run(sample, [provider, reader])
        assert (sample / step_reports.bgc_annotate_evidence_table("reference_homology")).is_file()
        report = _run(sample, [reader])  # the provider's table of the earlier run is not read
        assert type(reader).handed[-1] == {} and {r.annotator: r.status for r in report.tool_runs}["p450"] == "done"
        failing, reader = self._pair(registry, fail=True)
        _run(sample, [failing, reader])
        assert type(reader).handed[-1] == {}

    def test_an_annotator_cannot_read_one_that_runs_after_it(self, registry):
        from funsuite_bgc_np.bgc_annotate import register_annotator

        late = type("Late", (StandInRowProvider,), {"name": "reference_homology", "reads_rows": ("tcdb",)})
        with pytest.raises(ValueError, match="reads the rows of tcdb, which runs after it"):
            register_annotator(late)
        odd = type("Odd", (StandInRowProvider,), {"name": "tcdb", "reads_rows": ("annotation_reconcile",)})
        with pytest.raises(ValueError, match="no annotator that writes evidence"):
            register_annotator(odd)


class StandInEcSearch(StandInSearch):
    """``reference_homology``'s stand-in that, like the real one, writes the EC numbers of its reference in each row's
    qualifiers (T489: ``ec_fields``, so the runner checks them against ENZYME)."""

    required_tools = ("standin_tool", "enzyme")
    ec_fields = {"ref_hit": ("qualifiers.ec",)}

    def annotate(self, proteins, workdir: Path, context: AnnotatorContext):
        rows = super().annotate(proteins, workdir, context)
        for key_rows in rows.values():
            for row in key_rows:
                row["qualifiers"] = {"name": "a reference", "ec": ["1.1.1.32", "1.1.1.5", "3.2.1.-"]}
        return rows


def _ec_search(registry: dict, tmp_path: Path) -> StandInEcSearch:
    cls = type("EcSearch", (StandInEcSearch,), {"counter": tmp_path / "runs.txt"})
    registry[cls.name] = cls
    return cls()


def _table_rows(sample: Path, annotator: str = "reference_homology") -> list[dict[str, Any]]:
    import csv

    with (sample / step_reports.bgc_annotate_evidence_table(annotator)).open(encoding="utf-8", newline="") as handle:
        return [{**row, "qualifiers": json.loads(row["qualifiers"])} for row in csv.DictReader(handle, delimiter="\t")]


class TestTheEcChecks:
    """T489: the runner checks the ECs of an annotator's rows against the pinned ENZYME release each time it assembles them,
    from the cache too, and writes nothing of it into the cache."""

    def test_the_rows_carry_the_check_and_the_cache_holds_what_the_tool_said(self, sample: Path, tmp_path: Path, registry, monkeypatch):
        from enzyme_testkit import RELEASE, install_for_unit_tests

        install_for_unit_tests(monkeypatch, tmp_path / "enzyme")
        search = _ec_search(registry, tmp_path)
        report = _run(sample, [search])
        assert report.status == "annotated" and _runs(tmp_path) == 3
        rows = _table_rows(sample)
        assert len(rows) == 2
        for row in rows:
            q = row["qualifiers"]
            assert q["ec"] == ["1.1.1.32", "1.1.1.5", "3.2.1.-"]  # as the source wrote them
            assert q["ec_status"] == {"1.1.1.32": "transferred", "1.1.1.5": "transferred", "3.2.1.-": "partial"}
            assert q["ec_normalised"] == {"1.1.1.32": "1.1.1.1", "1.1.1.5": None, "3.2.1.-": "3.2.1.-"}
            assert q["ec_reason"] == {"1.1.1.32": "transferred", "1.1.1.5": "ambiguous_transfer"}
            assert q["enzyme_release"] == RELEASE and q["ec_check_method"] == "funsuite-heuristic:enzyme-ec-normalise"
        summary = report.metadata["annotator_summaries"]["reference_homology"]["ec_nomenclature"]
        assert (summary["release"], summary["rows_with_ec"], summary["distinct_ecs"]) == (RELEASE, 2, 3)
        assert summary["distinct_ecs_by_status"]["transferred"] == 2 and summary["distinct_ecs_by_status"]["partial"] == 1
        assert [c["ec"] for c in summary["changed"]] == ["1.1.1.32", "1.1.1.5"] and len(summary["enzyme_dat_sha256"]) == 64
        # the cache is what the tool said: no stamp in it
        for chunk in (sample / "bgc_annotate/cache/reference_homology/chunks").glob("*.json"):
            text = chunk.read_text(encoding="utf-8")
            assert "ec_status" not in text and "enzyme_release" not in text

    def test_a_new_release_restamps_the_cached_rows_and_no_tool_runs(self, sample: Path, tmp_path: Path, registry, monkeypatch):
        from enzyme_testkit import ENTRIES, entries_text, install_for_unit_tests

        root = install_for_unit_tests(monkeypatch, tmp_path / "enzyme")
        search = _ec_search(registry, tmp_path)
        _run(sample, [search])
        assert _runs(tmp_path) == 3 and _table_rows(sample)[0]["qualifiers"]["ec_status"]["1.1.1.32"] == "transferred"
        # ExPASy releases again: 1.1.1.32 is now deleted and the header says another day
        changed = tuple((ec, ("Deleted entry.",) if ec == "1.1.1.32" else de) for ec, de in ENTRIES)
        (root / "enzyme.dat").write_text(entries_text(changed).replace("04-Nov-2026", "01-Dec-2026"), encoding="utf-8")
        (root / "enzclass.txt").write_text((root / "enzclass.txt").read_text(encoding="utf-8").replace("04-Nov-2026", "01-Dec-2026"), encoding="utf-8")
        report = _run(sample, [_ec_search(registry, tmp_path)])
        assert _runs(tmp_path) == 3  # nothing was searched again
        assert report.metadata["cache"]["reference_homology"]["proteins_searched_now"] == 0
        q = _table_rows(sample)[0]["qualifiers"]
        assert q["ec_status"]["1.1.1.32"] == "deleted" and q["ec_normalised"]["1.1.1.32"] is None and q["enzyme_release"] == "2026-12-01"

    def test_without_the_nomenclature_the_annotator_fails_naming_the_setup_command_and_keeps_its_cache(
        self, sample: Path, tmp_path: Path, registry, monkeypatch
    ):
        monkeypatch.setenv("FUNSUITE_ENZYME_DIR", str(tmp_path / "not-installed"))
        search = _ec_search(registry, tmp_path)
        report = _run(sample, [search])
        (run,) = _searched(report)
        assert run.status == "failed" and "could not be checked against ENZYME" in run.reason and "funsuite setup --tools enzyme" in run.reason
        assert _runs(tmp_path) == 3 and len(list((sample / "bgc_annotate/cache/reference_homology/chunks").glob("*.json"))) == 3
        assert not (sample / step_reports.bgc_annotate_evidence_table("reference_homology")).exists()
        # installed afterwards: the cached answers are checked and written, no tool runs
        from enzyme_testkit import install_for_unit_tests

        install_for_unit_tests(monkeypatch, tmp_path / "enzyme")
        report = _run(sample, [_ec_search(registry, tmp_path)])
        assert report.status == "annotated" and _runs(tmp_path) == 3 and len(_table_rows(sample)) == 2

    def test_an_annotator_that_declares_no_ec_is_untouched_and_reads_no_release(self, sample: Path, tmp_path: Path, registry, monkeypatch):
        monkeypatch.setenv("FUNSUITE_ENZYME_DIR", str(tmp_path / "not-installed"))
        report = _run(sample, [_search(registry, tmp_path)])
        assert report.status == "annotated"
        assert "ec_nomenclature" not in (report.metadata["annotator_summaries"].get("reference_homology") or {})
        assert all("ec_status" not in row["qualifiers"] for row in _table_rows(sample))

    def test_a_run_with_no_row_that_names_an_ec_needs_no_release(self, sample: Path, tmp_path: Path, registry, monkeypatch):
        monkeypatch.setenv("FUNSUITE_ENZYME_DIR", str(tmp_path / "not-installed"))

        class NoEc(StandInEcSearch):
            def annotate(self, proteins, workdir, context):
                return StandInSearch.annotate(self, proteins, workdir, context)  # rows with no qualifiers

        cls = type("NoEcSearch", (NoEc,), {"counter": tmp_path / "runs.txt"})
        registry[cls.name] = cls
        report = _run(sample, [cls()])
        assert report.status == "annotated" and "ec_nomenclature" not in (report.metadata["annotator_summaries"].get("reference_homology") or {})


class StandInGoSearch(StandInSearch):
    """``eggnog_mapper``'s stand-in that, like the real one, writes one ``go_term`` row per GO term of a protein and transfers them by
    orthology (T483: ``go_terms``, ``go_bulk_transfer``, so the runner checks them against the pinned Gene Ontology and tags them)."""

    name = "eggnog_mapper"
    required_tools = ("standin_tool", "go")
    go_terms = ("go_term",)
    go_bulk_transfer = True
    #: current, an alt_id of a current term, obsolete with one replacement, do-not-annotate, compound-specific
    terms = ("GO:0016787", "GO:0000946", "GO:0006268", "GO:0009058", "GO:1900812")

    def annotate(self, proteins, workdir: Path, context: AnnotatorContext):
        with self.counter.open("a", encoding="utf-8") as handle:
            handle.write(f"{len(proteins)}\n")
        return {
            protein.seq_key: [
                {
                    "tool": self.tool,
                    "tool_version": self.version,
                    "method": upstream_method(self.tool, self.version),
                    "feature_type": "go_term",
                    "feature_id": term,
                    "feature_label": f"the tool's name of {term}",
                    "evidence_class": "orthology_transfer",
                    "level_hint": "E3",
                    "qualifiers": {"confidence": "l"},
                }
                for term in self.terms
            ]
            for protein in proteins
        }


def _go_search(registry: dict, tmp_path: Path) -> StandInGoSearch:
    cls = type("GoSearch", (StandInGoSearch,), {"counter": tmp_path / "runs.txt"})
    registry[cls.name] = cls
    return cls()


class TestTheGoChecks:
    """T483: the runner checks the GO terms of an annotator's rows against the pinned Gene Ontology release each time it assembles
    them, from the cache too, tags them by the over-propagation rules and writes nothing of it into the cache."""

    def test_the_rows_carry_the_check_and_the_cache_holds_what_the_tool_said(self, sample: Path, tmp_path: Path, registry, monkeypatch):
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "go_bulk_transfer_max_terms", 100)
        report = _run(sample, [_go_search(registry, tmp_path)])
        assert report.status == "annotated" and _runs(tmp_path) == 3
        rows = _table_rows(sample, "eggnog_mapper")
        assert len(rows) == 5 * 4  # five terms on each of the genes of the three distinct proteins (TST_0001 and TST_0003 share one)
        by_term = {row["feature_id"]: row for row in rows if row["locus_tag"] == "TST_0002"}
        assert set(by_term) == set(StandInGoSearch.terms)
        expected = {
            "GO:0016787": ("GO:0016787", "current"),
            "GO:0000946": ("GO:0000049", "current"),  # the alt_id, resolved
            "GO:0006268": ("GO:0006268", "obsolete_replaced_by:GO:0006260"),
            "GO:0009058": ("GO:0009058", "do_not_annotate"),
            "GO:1900812": ("GO:1900812", "current"),
        }
        for term, (primary, status) in expected.items():
            q = by_term[term]["qualifiers"]
            assert (q["go_primary_id"], q["go_status"], q["go_release"]) == (primary, status, "2026-08-05")
            assert q["go_check_method"] == "funsuite-heuristic:go-hygiene" and q["confidence"] == "l"  # the tool's own qualifier stays
            assert by_term[term]["feature_label"] == f"the tool's name of {term}"  # as the tool wrote it
        assert by_term["GO:1900812"]["qualifiers"]["go_tags"] == ["go_compound_specific"]
        assert all("go_tags" not in by_term[t]["qualifiers"] for t in expected if t != "GO:1900812")
        summary = report.metadata["annotator_summaries"]["eggnog_mapper"]["go_hygiene"]
        assert (summary["release"], summary["data_version"], summary["rows_with_go"], summary["distinct_terms"]) == ("2026-08-05", "releases/2026-07-26", 15, 5)
        assert summary["rows_by_status"] == {"current": 9, "obsolete": 0, "obsolete_replaced_by": 3, "do_not_annotate": 3, "not_in_release": 0}
        assert summary["rows_with_alt_id"] == 3 and summary["rows_by_tag"]["go_compound_specific"] == 3 and summary["bulk_transfer"] == {"max_terms": 100, "proteins": 0}
        # the cache is what the tool said: no stamp in it
        for chunk in (sample / "bgc_annotate/cache/eggnog_mapper/chunks").glob("*.json"):
            text = chunk.read_text(encoding="utf-8")
            assert "go_status" not in text and "go_release" not in text and "go_tags" not in text

    def test_a_protein_with_more_non_redundant_terms_than_the_maximum_has_all_its_rows_tagged(self, sample: Path, tmp_path: Path, registry, monkeypatch):
        # three current terms are non-redundant (the obsolete and the do-not-annotate one do not count): a maximum of 2 is exceeded
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "go_bulk_transfer_max_terms", 2)
        report = _run(sample, [_go_search(registry, tmp_path)])
        rows = _table_rows(sample, "eggnog_mapper")
        assert all("go_bulk_transfer" in row["qualifiers"]["go_tags"] and row["qualifiers"]["go_bulk_transfer_terms"] == 3 for row in rows)
        assert report.metadata["annotator_summaries"]["eggnog_mapper"]["go_hygiene"]["bulk_transfer"] == {"max_terms": 2, "proteins": 3}
        # the same rows with a maximum of 3: not a bulk (the maximum itself is allowed)
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "go_bulk_transfer_max_terms", 3)
        report = _run(sample, [_go_search(registry, tmp_path)])
        assert _runs(tmp_path) == 3  # re-stamped from the cache
        assert not any("go_bulk_transfer" in row["qualifiers"].get("go_tags", []) for row in _table_rows(sample, "eggnog_mapper"))
        assert report.metadata["annotator_summaries"]["eggnog_mapper"]["go_hygiene"]["bulk_transfer"]["proteins"] == 0

    def test_a_new_release_restamps_the_cached_rows_and_no_tool_runs(self, sample: Path, tmp_path: Path, registry, monkeypatch):
        from go_testkit import excerpt_text, install_for_unit_tests

        root = install_for_unit_tests(monkeypatch, tmp_path / "go")
        _run(sample, [_go_search(registry, tmp_path)])
        assert _runs(tmp_path) == 3
        assert {r["qualifiers"]["go_status"] for r in _table_rows(sample, "eggnog_mapper") if r["feature_id"] == "GO:0016787"} == {"current"}
        # GO releases again: hydrolase activity is now obsolete (replaced by catalytic activity), and the manifest says another day
        changed = excerpt_text().replace("id: GO:0016787\n", "id: GO:0016787\nis_obsolete: true\nreplaced_by: GO:0003824\n", 1)
        (root / "go-basic.obo").write_text(changed, encoding="utf-8")
        (root / "manifest.json").write_text(json.dumps({"release": "2027-01-01"}), encoding="utf-8")
        report = _run(sample, [_go_search(registry, tmp_path)])
        assert _runs(tmp_path) == 3  # nothing was searched again
        assert report.metadata["cache"]["eggnog_mapper"]["proteins_searched_now"] == 0
        q = next(r["qualifiers"] for r in _table_rows(sample, "eggnog_mapper") if r["feature_id"] == "GO:0016787")
        assert q["go_status"] == "obsolete_replaced_by:GO:0003824" and q["go_release"] == "2027-01-01"
        assert report.metadata["annotator_summaries"]["eggnog_mapper"]["go_hygiene"]["release"] == "2027-01-01"

    def test_without_the_ontology_the_annotator_fails_naming_the_setup_command_and_keeps_its_cache(
        self, sample: Path, tmp_path: Path, registry, monkeypatch
    ):
        monkeypatch.setenv("FUNSUITE_GO_DIR", str(tmp_path / "not-installed"))
        report = _run(sample, [_go_search(registry, tmp_path)])
        (run,) = _searched(report)
        assert run.status == "failed" and "could not be checked against the Gene Ontology" in run.reason and "funsuite setup --tools go" in run.reason
        assert _runs(tmp_path) == 3 and len(list((sample / "bgc_annotate/cache/eggnog_mapper/chunks").glob("*.json"))) == 3
        assert not (sample / step_reports.bgc_annotate_evidence_table("eggnog_mapper")).exists()
        # installed afterwards: the cached answers are checked and written, no tool runs
        from go_testkit import install_for_unit_tests

        install_for_unit_tests(monkeypatch, tmp_path / "go")
        report = _run(sample, [_go_search(registry, tmp_path)])
        assert report.status == "annotated" and _runs(tmp_path) == 3 and len(_table_rows(sample, "eggnog_mapper")) == 20

    def test_rules_that_do_not_fit_the_installed_release_fail_the_annotator_and_name_the_term(self, sample: Path, tmp_path: Path, registry, monkeypatch):
        from go_testkit import excerpt_text, install_for_unit_tests

        install_for_unit_tests(monkeypatch, tmp_path / "go", excerpt_text().replace("name: gliotoxin", "name: gliotoxin", 1).replace("name: polyketide metabolic process", "name: polyketide processing", 1))
        report = _run(sample, [_go_search(registry, tmp_path)])
        (run,) = _searched(report)
        assert run.status == "failed" and "GO:0030638" in run.reason and "polyketide processing" in run.reason

    def test_an_annotator_that_declares_no_go_is_untouched_and_reads_no_release(self, sample: Path, tmp_path: Path, registry, monkeypatch):
        monkeypatch.setenv("FUNSUITE_GO_DIR", str(tmp_path / "not-installed"))
        report = _run(sample, [_search(registry, tmp_path)])
        assert report.status == "annotated" and "go_hygiene" not in (report.metadata["annotator_summaries"].get("reference_homology") or {})
        assert all("go_status" not in row["qualifiers"] for row in _table_rows(sample))

    def test_a_run_with_no_go_row_needs_no_release(self, sample: Path, tmp_path: Path, registry, monkeypatch):
        monkeypatch.setenv("FUNSUITE_GO_DIR", str(tmp_path / "not-installed"))

        class NoGo(StandInGoSearch):
            terms = ()

        cls = type("NoGoSearch", (NoGo,), {"counter": tmp_path / "runs.txt"})
        registry[cls.name] = cls
        report = _run(sample, [cls()])
        assert report.status == "annotated" and "go_hygiene" not in (report.metadata["annotator_summaries"].get("eggnog_mapper") or {})

    def test_the_stamps_reach_reconciliation_an_obsolete_term_informs_nothing(self, sample: Path, tmp_path: Path, registry):
        class OnlyObsolete(StandInGoSearch):
            terms = ("GO:0006268", "GO:0009058")

        cls = type("OnlyObsoleteSearch", (OnlyObsolete,), {"counter": tmp_path / "runs.txt"})
        registry[cls.name] = cls
        report = _run(sample, [cls()])
        assert report.status == "annotated" and {gene.level for gene in report.genes} == {"E5"}  # the obsolete and do-not-annotate rows inform no level


class TestTheCommand:
    def test_the_step_command_exists_with_its_options(self):
        parser = build_parser()
        args = parser.parse_args(["bgc-annotate", "results/S"])
        assert args.timeout_min == TOOL_TIMEOUTS_MIN[BGC_ANNOTATE] and args.cpus >= 1 and args.annotators is None

    def test_it_writes_the_report_beside_the_consolidated_one(self, sample: Path, tmp_path: Path, capsys, registry):
        assert main(["bgc-annotate", str(sample), "--log-dir", str(tmp_path / "logs")]) == 0
        out = capsys.readouterr().out
        assert "Step 2/5 — BGC Annotate" in out and "No annotator runs: none is built" in out
        assert _report(sample).status == "no_annotator_run"
        assert {p.parent.name for p in (tmp_path / "logs").rglob("tool_*.log")} == {BGC_ANNOTATE}

    def test_a_named_annotator_that_is_not_built_is_a_usage_error(self, sample: Path, tmp_path: Path, capsys, monkeypatch):
        monkeypatch.delitem(ANNOTATORS, "p450")  # every annotator of the specification is built since T278
        with pytest.raises(SystemExit) as stop:
            main(["bgc-annotate", str(sample), "--annotators", "p450", "--log-dir", str(tmp_path / "logs")])
        assert stop.value.code == 2 and "not built yet (card T278)" in capsys.readouterr().err
        assert not (tmp_path / "logs").exists() and not (sample / step_reports.BGC_ANNOTATE_REPORT).exists()

    def test_a_missing_genbank_is_a_usage_error_before_any_work(self, sample: Path, tmp_path: Path, capsys):
        (sample / step_reports.BGC_MINING_GENBANK).unlink()
        with pytest.raises(SystemExit) as stop:
            main(["bgc-annotate", str(sample), "--log-dir", str(tmp_path / "logs")])
        assert stop.value.code == 2 and "fungi_bgc_consolidated.gbk is missing" in capsys.readouterr().err
        assert not (tmp_path / "logs").exists()

    def test_a_failed_annotator_exits_1_after_writing_the_report(self, sample: Path, tmp_path: Path, registry, monkeypatch):
        _search(registry, tmp_path, fail_on=sequence_key("MAW"))
        monkeypatch.setattr("funsuite_bgc_np.cli.ensure_tool_ready", lambda *a, **k: None)
        code = main(["bgc-annotate", str(sample), "--annotators", "reference_homology", "--log-dir", str(tmp_path / "logs")])
        assert code == 1 and _report(sample).tool_runs[0].status == "failed"

    def test_the_pre_flight_runs_before_any_work(self, sample: Path, tmp_path: Path, registry, monkeypatch):
        _search(registry, tmp_path)
        asked: list[str] = []
        monkeypatch.setattr("funsuite_bgc_np.cli.ensure_tool_ready", lambda tool, **k: asked.append(tool))
        assert main(["bgc-annotate", str(sample), "--annotators", "reference_homology", "--log-dir", str(tmp_path / "l")]) == 0
        assert asked == ["standin_tool"]


# --------------------------------------------------------------------------- Snakemake: strategy, rule, gate


COMMON_SMK = REPO_ROOT / "workflow" / "rules" / "common.smk"
SNAKEFILE = REPO_ROOT / "workflow" / "Snakefile"
RULE = REPO_ROOT / "workflow" / "rules" / "bgc_annotate.smk"


class _WorkflowError(Exception):
    pass


def _parse_common(config: dict) -> dict:
    text = COMMON_SMK.read_text(encoding="utf-8")
    namespace = {"config": config, "WorkflowError": _WorkflowError}
    exec(compile(text[text.index("BGC_MINING_MINING_TOOLS = [") :], str(COMMON_SMK), "exec"), namespace)
    return namespace


def _tuple_of(source: str, name: str) -> tuple:
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == name:
            return tuple(ast.literal_eval(node.value))
    raise AssertionError(name)


class TestTheWorkflow:
    def test_the_strategy_is_registered_and_common_smk_lists_the_same_names(self):
        assert StrategyFactory.list_annotate_strategies() == ["ensemble"]
        assert isinstance(StrategyFactory.get_annotate_strategy("ensemble"), EnsembleAnnotationStrategy)
        common = _parse_common({})
        assert list(common["BGC_ANNOTATE_STRATEGIES"]) == StrategyFactory.list_annotate_strategies()
        assert tuple(sorted(common["BGC_ANNOTATE_ANNOTATORS"])) == tuple(sorted(ANNOTATORS))
        with pytest.raises(ValueError, match="bgc_annotate.strategy"):
            StrategyFactory.get_annotate_strategy("consensus")

    def test_the_snakefile_default_list_is_the_package_default(self):
        text = SNAKEFILE.read_text(encoding="utf-8")
        for config, expected in (
            # the Snakefile's default BGC Mining list holds antiSMASH; the InterProScan annotators need no BGC Mining tool
            # since decision 41 (T316), context_ingest none either
            ({}, default_annotator_names()),
            ({"tools": {"bgc_mining": ["antismash", "consolidate"]}}, default_annotator_names()),
            (  # no antiSMASH: no antismash_harvest
                {"tools": {"bgc_mining": ["funbgcex", "consolidate"]}},
                [
                    "interproscan_ingest",
                    "context_ingest",
                    "reference_homology",
                    "eggnog_mapper",
                    "kofamscan",
                    "dbcan",
                    "merops",
                    "tcdb",
                    "localization",
                    "transcription_factors",
                    "catalytic_integrity",
                    "p450",
                    "ec_predictor_hitec",
                    "contp",
                    "phibase",
                    "virulence_families",
                    "effector_predict",
                    "host_localization",
                    "funvfpred",
                    "self_resistance",
                    "curated_match",
                ],
            ),
            ({"tools": {"bgc_mining": ["antismash"], "bgc_annotate": []}}, []),
        ):
            namespace = _parse_common(config)
            exec(compile(text[text.index("ENABLED_TOOLS = ") : text.index("# Build pipeline target list")], "Snakefile", "exec"), namespace)
            assert namespace["BGC_ANNOTATE_TOOLS"] == expected, config
        assert list(_parse_common({})["BGC_ANNOTATE_DEFAULT_ANNOTATORS"]) == default_annotator_names()

    def test_the_strategy_passes_exactly_the_listed_annotators(self, tmp_path: Path, monkeypatch):
        seen: dict[str, Any] = {}

        def record(cmd, **kwargs):
            seen["cmd"], seen["kwargs"] = cmd, kwargs

        monkeypatch.setattr("strategies.annotation_strategies.run_step_command", record)
        out = tmp_path / "s" / "bgc_annotate" / "bgc_annotate.json"
        EnsembleAnnotationStrategy().annotate(tmp_path / "c.json", out, [], config={"timeout_min": 5}, threads=3)
        assert seen["cmd"] == ["funsuite", "bgc-annotate", str(tmp_path / "c.json"), "--output", str(out), "--annotators="]
        assert seen["kwargs"]["timeout_key"] == "bgc_annotate" and seen["kwargs"]["threads"] == 3
        # the command reads "--annotators=" as an empty list, never as its default list
        args = build_parser().parse_args(["bgc-annotate", "x", "--annotators="])
        assert args.annotators == ""

    def test_the_rule_reads_the_consolidated_report_and_declares_the_report(self):
        text = RULE.read_text(encoding="utf-8")
        assert 'consolidated_json=L("results/{sample}/consolidated/fungi_bgc_consolidated.json")' in text
        assert f'report_json=L("results/{{sample}}/{step_reports.BGC_ANNOTATE_REPORT.as_posix()}")' in text
        assert 'rule_cpus("bgc_annotate")' in text and "../scripts/run_bgc_annotate.py" in text
        assert "chemical_structure" not in text.split("rule bgc_annotate:")[1]  # no edge to Chemical Structure
        snakefile = SNAKEFILE.read_text(encoding="utf-8")
        assert 'include: "rules/bgc_annotate.smk"' in snakefile
        assert 'expand(L("results/{sample}/bgc_annotate/bgc_annotate.json"), sample=GENOMES)' in snakefile
        assert '"bgc_annotate": bgc_annotate_gate,' in snakefile

    def test_the_rule_script_is_dual_mode_and_passes_the_time_limit(self):
        text = (SCRIPTS_DIR / "run_bgc_annotate.py").read_text(encoding="utf-8")
        assert 'if "snakemake" in globals():' in text and "def main_cli()" in text
        assert 'rule_timeout_min(smk, "bgc_annotate")' in text
        assert "from __future__" not in text

    @pytest.mark.parametrize(
        ("config", "says"),
        [
            ({"tools": {"bgc_annotate": ["blastp"]}}, "Unknown BGC Annotate annotator(s) in tools.bgc_annotate: blastp"),
            ({"tools": {"bgc_annotate": "antismash_harvest"}}, "must be a list of annotators"),
            ({"bgc_annotate": {"strategy": "consensus"}}, "config key 'bgc_annotate.strategy'"),
            ({"bgc_annotate": {"engine": "ensemble"}}, "Unknown key(s) in the 'bgc_annotate' config section: engine"),
            ({"timeouts": {"bgc_annotat": 10}}, "Unknown key(s) in the 'timeouts' config section: bgc_annotat"),
        ],
    )
    def test_a_wrong_bgc_annotate_setting_stops_the_parse(self, config: dict, says: str):
        with pytest.raises(_WorkflowError) as error:
            _parse_common(config)
        assert says in str(error.value)

    def test_the_shipped_settings_parse(self):
        import yaml

        for path in (REPO_ROOT / "config" / "config.yaml", REPO_ROOT / ".tests" / "integration" / "config" / "config.yaml"):
            config = yaml.safe_load(path.read_text(encoding="utf-8"))
            _parse_common(config)
            assert config["tools"]["bgc_annotate"] == [
                "antismash_harvest",
                "interproscan_ingest",
                "context_ingest",
                "reference_homology",
                "eggnog_mapper",
                "kofamscan",
                "dbcan",
                "merops",
                "tcdb",
                "localization",
                "transcription_factors",
                "catalytic_integrity",
                "p450",
                "ec_predictor_hitec",
                "contp",
                "phibase",
                "virulence_families",
                "effector_predict",
                "host_localization",
                "funvfpred",
                "self_resistance",
                "curated_match",
            ]
            assert config["bgc_annotate"]["strategy"] == "ensemble"
        assert yaml.safe_load((REPO_ROOT / "config" / "config.yaml").read_text())["timeouts"]["bgc_annotate"] == TOOL_TIMEOUTS_MIN[BGC_ANNOTATE]
        assert "bgc_annotate" in _tuple_of(COMMON_SMK.read_text(encoding="utf-8"), "TIMEOUT_CONFIG_KEYS")


# --------------------------------------------------------------------------- the KEGG ortholog qualifiers (T493)


class StandInKo(Annotator):
    """A stand-in of ``eggnog_mapper`` and of ``kofamscan`` (their ids, in tests only): one KEGG ortholog row per protein,
    as ``rows`` (``{translation: [(feature_type, KO, score_ratio)]}``) says; KofamScan's carry a score and a ratio."""

    tool = "standin"
    rows: dict[str, list[tuple[str, str, float | None]]]

    def describe(self, context):
        return AnnotatorDescription(tool_version="1.0", version_source="pinned")

    def annotate(self, proteins, workdir, context):
        found: dict[str, list[dict[str, Any]]] = {}
        for protein in proteins:
            for feature_type, ko, ratio in self.rows.get(protein.translation, []):
                row = {
                    "tool": self.tool,
                    "tool_version": "1.0",
                    "method": upstream_method(self.tool, "1.0"),
                    "feature_type": feature_type,
                    "feature_id": ko,
                    "evidence_class": "orthology_transfer" if self.name == "eggnog_mapper" else "sequence_model_match",
                    "level_hint": "E4" if feature_type == "kegg_ko_candidate" else "E3",
                    "qualifiers": {},
                }
                if self.name == "kofamscan":
                    row.update(score=100.0, score_kind="bitscore")
                    row["qualifiers"] = {"assigned": feature_type == "kegg_ko", "threshold": None if ratio is None else round(100.0 / ratio, 2), "score_ratio": ratio}
                found.setdefault(protein.seq_key, []).append(row)
        return found


def _ko_pair(registry: dict) -> tuple[Annotator, Annotator]:
    """eggNOG-mapper gives LovB's K20981 (a PKS KO, flagged, KOfam gives it no threshold) to MKLP, ACE1's K15394 (flagged) to MAW and
    K00002 (not flagged) to MWWH; KofamScan has a hit at 0.6 of K15394's threshold on MAW and assigns K00002 on MWWH."""
    egg = type("Egg", (StandInKo,), {"name": "eggnog_mapper", "rows": {"MKLP": [("kegg_ko", "K20981", None)], "MAW": [("kegg_ko", "K15394", None)], "MWWH": [("kegg_ko", "K00002", None)]}})
    kofam = type("Kofam", (StandInKo,), {"name": "kofamscan", "rows": {"MKLP": [("kegg_ko_candidate", "K20981", None)], "MAW": [("kegg_ko_candidate", "K15394", 0.6)], "MWWH": [("kegg_ko", "K00002", 1.5)]}})
    registry[egg.name], registry[kofam.name] = egg, kofam
    return egg(), kofam()


class TestTheKoQualifiers:
    """T493 (decisions 58 and 59): the runner writes the KO specificity and support qualifiers on the ``kegg_ko`` rows it is about
    to write, once every annotator is done (a row of eggNOG-mapper is supported by a row of KofamScan), and stores nothing of them
    in the annotators' caches; reconciliation computes the same facts."""

    def test_the_tables_carry_the_flags_the_support_and_the_reason(self, sample: Path, registry):
        egg, kofam = _ko_pair(registry)
        report = _run(sample, [egg, kofam])
        rows = {(r["locus_tag"], r["feature_id"]): r["qualifiers"] for r in _table_rows(sample, "eggnog_mapper")}
        lovb = rows[("TST_0001", "K20981")]
        assert lovb["ko_specificity"] == ["R1", "R2", "R4"] and lovb["ko_support"] == "none" and lovb["ko_withheld"] is True
        assert lovb["ko_support_reason"] == "KofamScan has a hit for K20981, but KOfam gives the KO no threshold, so KofamScan cannot judge it"
        assert "ko_support_evidence_id" not in lovb
        assert rows[("TST_0003", "K20981")] == lovb  # the other locus tag of the protein: the same fact
        ace1 = rows[("TST_0002", "K15394")]
        assert (ace1["ko_specificity"], ace1["ko_support"], ace1["ko_withheld"]) == (["R2"], "kofamscan_score_ratio", False)
        assert ace1["ko_support_evidence_id"] in {r["evidence_id"] for r in _table_rows(sample, "kofamscan")}
        plain = rows[("TST_0005", "K00002")]
        assert (plain["ko_specificity"], plain["ko_support"], plain["ko_withheld"]) == ([], "kofamscan_assigned", False)
        # KofamScan's own rows: the assigned KO carries its flags and no support; a candidate carries nothing of it
        kofam_rows = {(r["locus_tag"], r["feature_id"]): r["qualifiers"] for r in _table_rows(sample, "kofamscan")}
        assert kofam_rows[("TST_0005", "K00002")]["ko_specificity"] == [] and "ko_support" not in kofam_rows[("TST_0005", "K00002")]
        assert "ko_specificity" not in kofam_rows[("TST_0002", "K15394")]
        # reconciliation: the withheld KO leaves MKLP's genes at E5, the other two at E3
        genes = {gene.locus_tag: gene for gene in report.genes}
        assert (genes["TST_0001"].level, genes["TST_0003"].level) == ("E5", "E5") and genes["TST_0002"].level == genes["TST_0005"].level == "E3"
        assert "is not read by the orthology vote or the naming" in genes["TST_0001"].summary and "card T" not in genes["TST_0001"].summary
        assert report.metadata["reconciliation"]["ko_evidence"]["ko_rows_withheld"] == 2  # per gene: TST_0001 and TST_0003

    def test_nothing_of_them_is_stored_in_the_cache_and_a_rerun_writes_the_same_tables(self, sample: Path, registry):
        egg, kofam = _ko_pair(registry)
        _run(sample, [egg, kofam])
        first = (sample / step_reports.bgc_annotate_evidence_table("eggnog_mapper")).read_text(encoding="utf-8")
        cache = sample / "bgc_annotate" / "cache"
        assert not any("ko_support" in path.read_text(encoding="utf-8") or "ko_specificity" in path.read_text(encoding="utf-8") for path in cache.rglob("*.json"))
        again = _run(sample, [egg, kofam])
        assert (sample / step_reports.bgc_annotate_evidence_table("eggnog_mapper")).read_text(encoding="utf-8") == first
        assert again.metadata["cache"]["eggnog_mapper"]["chunks_run"] == 0  # served from the cache, qualifiers and all

    def test_without_kofamscan_in_the_run_every_eggnog_ko_is_unsupported_and_says_why(self, sample: Path, registry):
        egg, _kofam = _ko_pair(registry)
        report = _run(sample, [egg])
        for row in _table_rows(sample, "eggnog_mapper"):
            q = row["qualifiers"]
            assert q["ko_support"] == "none" and q["ko_support_reason"] == "kofamscan did not run in this step run, so no KO is supported"
        withheld = {r["feature_id"] for r in _table_rows(sample, "eggnog_mapper") if r["qualifiers"]["ko_withheld"]}
        assert withheld == {"K20981", "K15394"}  # the flagged ones; K00002 is not flagged
        assert report.metadata["reconciliation"]["ko_evidence"]["ko_rows_by_support"]["none"] == 4

    def test_a_run_with_no_ko_row_writes_no_qualifier_and_says_nothing(self, sample: Path, tmp_path: Path, registry):
        search = _search(registry, tmp_path)
        report = _run(sample, [search])
        assert report.status == "annotated"
        assert "ko_specificity" not in (sample / step_reports.bgc_annotate_evidence_table("reference_homology")).read_text(encoding="utf-8")
