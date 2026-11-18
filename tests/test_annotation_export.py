"""T280: BGC Annotate's exports and the one reader of its summaries for the steps after it.

``docs/bgc_annotate.md`` §2.1 and §2.5, ``docs/data_dictionary.md`` §8.K. The exports are written from the report only
(a role is never derived again), each row carries the input ``locus_tag`` / ``protein_id`` and the BGC id unchanged,
the GenBank round-trips through Biopython with the summaries matched by ``/locus_tag`` and every other qualifier as the
consolidation wrote it, and the consolidation's own exports keep their bytes when no summary exists. The reader never
waits and never guesses: ``not_available``, ``no_summary`` and ``stale`` each say why and hold no row.
"""

from __future__ import annotations

import csv
import io
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import CompoundLocation, FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np import step_reports
from funsuite_bgc_np.annotation_contract import vocabulary
from funsuite_bgc_np.bgc_annotate import load_scope, run_bgc_annotate
from funsuite_bgc_np.bgc_annotate import export as ex
from funsuite_bgc_np.bgc_annotate.export import (
    ANNOTATED_GENES_TSV,
    ANNOTATED_GFF3,
    ANNOTATED_TSV,
    ANNOTATION_FEATURE_COLUMNS,
    AnnotationReportError,
    load_annotation_features,
    write_annotation_exports,
)
from funsuite_bgc_np.cli import main
from funsuite_bgc_np.consolidation.etl import ConsolidationEngine
from funsuite_bgc_np.consolidation.genome_io import add_version_aliases, export_consolidated_genbank, gene_models_from_records
from funsuite_bgc_np.consolidation.models import (
    ANNOTATION_RECONCILE_METHOD,
    ANNOTATION_ROLES,
    BGC_ANNOTATION_EXPORT_FIELDS,
    EVIDENCE_LEVELS,
    INTEGRITY_ASSESSED,
    AnnotationConflict,
    AnnotationFlag,
    AnnotationToolRun,
    BgcAnnotateReport,
    BgcAnnotationSummary,
    ConsolidatedSampleReport,
    GeneAnnotation,
)
from funsuite_bgc_np.step_reports import ReportInputError

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "src" / "funsuite_bgc_np"
SAMPLE = "NC_TEST.1"
BGC_1 = "BGC_001_NC_TEST.1"
BGC_2 = "BGC_002_NC_TEST.1"
SPACER = "N" * 20
#: The 22 columns the consolidation's BGC table had before T280 (17, then the captain's five, T195), unchanged.
CONSOLIDATED_TSV_HEADER = (
    "consolidated_id\torganism\tstrain\tscaffold\tstart\tend\tlength_bp\tconsensus_class\tconsensus_tier\tgcf_id\t"
    "tool_count\ttools\tgene_count\tcore_genes\tcassis_refined_bounds\ttop_mibig_hit\tfunbgcs_similar_bgc\t"
    "nearest_captain\tcaptain_distance_bp\tcaptain_side\tcaptain_strand_relation\tcaptain_first_gene"
)
#: Characters a GFF3 attribute value escapes (a comma, a semicolon, an equals sign) in a template summary.
SUMMARY_1 = "Tailoring (E3). Class: P450; one rule=P8, conflict."


# --------------------------------------------------------------------------- a results tree


def _rc(seq: str) -> str:
    return str(Seq(seq).reverse_complement())


def _write_tree(root: Path) -> Path:
    """``root/<SAMPLE>/consolidated/``: the GenBank and the BGC Mining report, with the consolidation's TSV and GFF3.

    TST_0002 is a two-exon gene on the minus strand; TST_0003 lies only in part inside BGC_1's span (an edge gene) and
    whole inside BGC_2's, which lists it too; TST_0004 has a second CDS (another protein id, an isoform the annotation
    was not computed on); TST_0009 is in no BGC.
    """
    sample = root / SAMPLE
    (sample / "consolidated").mkdir(parents=True)
    seq = ""
    features: list[SeqFeature] = []
    where: dict[str, tuple[int, int, int]] = {}

    def cds(tag: str, protein_id: str, nucleotides: str, translation: str, strand: int = 1, note: str | None = None) -> None:
        nonlocal seq
        seq += SPACER
        start = len(seq)
        seq += nucleotides if strand == 1 else _rc(nucleotides)
        location = FeatureLocation(start, len(seq), strand=strand)
        qualifiers = {"locus_tag": [tag], "protein_id": [protein_id], "product": [f"{tag} product"], "translation": [translation]}
        if note:
            qualifiers["note"] = [note]
        features.append(SeqFeature(location, type="gene", qualifiers={"locus_tag": [tag]}))
        features.append(SeqFeature(location, type="CDS", qualifiers=qualifiers))
        where[tag] = (start + 1, len(seq), strand)

    cds("TST_0001", "XP_1.1", "ATGAAACTGCCCTAA", "MKLP")
    # TST_0002: two exons on the minus strand, joined (complement(join(a..b,c..d)))
    seq += SPACER
    first = len(seq)
    exon_2, intron, exon_1 = _rc("TGGTGA"), "GTAAGTTTTTTTTTTTTAG", _rc("ATGGCT")
    seq += exon_2 + intron + exon_1
    location = CompoundLocation(
        [
            FeatureLocation(first + len(exon_2) + len(intron), len(seq), strand=-1),
            FeatureLocation(first, first + len(exon_2), strand=-1),
        ]
    )
    q2 = {"locus_tag": ["TST_0002"], "protein_id": ["XP_2.1"], "translation": ["MAW"], "note": ["translation unavailable: kept by the input"]}
    features.append(SeqFeature(location, type="CDS", qualifiers=q2))
    where["TST_0002"] = (first + 1, len(seq), -1)
    # a note of its own on a gene two BGCs share: each file adds the summary's note once, after it
    cds("TST_0003", "XP_3.1", "ATGTGGTGGCATTAG", "MWWH", note="a note the consolidation kept")
    cds("TST_0004", "XP_4.1", "ATGCCCAAATGA", "MPK")
    s4, e4, _ = where["TST_0004"]
    features.append(
        SeqFeature(FeatureLocation(s4 - 1, s4 + 5, strand=1), type="CDS", qualifiers={"locus_tag": ["TST_0004"], "protein_id": ["XP_4.2"], "translation": ["MP"]})
    )
    cds("TST_0009", "XP_9.1", "ATGAAATAA", "MK")
    seq += SPACER
    features.insert(0, SeqFeature(FeatureLocation(0, len(seq), strand=1), type="source", qualifiers={"organism": ["Testus fungus"]}))
    record = SeqRecord(Seq(seq), id=SAMPLE, name="NC_TEST", description="a test chromosome", features=features)
    record.annotations["molecule_type"] = "DNA"
    record.annotations["organism"] = "Testus fungus"
    SeqIO.write([record], str(sample / step_reports.BGC_MINING_GENBANK), "genbank")

    def gene(tag: str) -> dict[str, Any]:
        start, end, strand = where[tag]
        return {"locus_tag": tag, "start": start, "end": end, "strand": strand, "is_core": tag == "TST_0003"}

    s3, e3, _ = where["TST_0003"]
    report = ConsolidatedSampleReport.model_validate(
        {
            "sample_id": SAMPLE,
            "organism": "Testus fungus",
            "created_at": "2026-10-21T00:00:00Z",
            "bgcs": [
                {
                    "consolidated_id": BGC_1,
                    "scaffold": SAMPLE,
                    "consensus_class": "NRPS",
                    "consensus_tier": "Medium",
                    "max_start": where["TST_0001"][0],
                    "max_end": s3 + 6,  # TST_0003 overlaps BGC_1 only in part
                    "genes": [gene("TST_0001"), gene("TST_0002"), gene("TST_0003")],
                    "mobilome": {},
                },
                {
                    "consolidated_id": BGC_2,
                    "scaffold": SAMPLE,
                    "consensus_class": "NRPS",
                    "consensus_tier": "Low",
                    "max_start": s3,
                    "max_end": e4,
                    "genes": [gene("TST_0003"), gene("TST_0004")],
                    "mobilome": {},
                },
            ],
        }
    )
    (sample / step_reports.BGC_MINING_REPORT).write_text(report.model_dump_json(indent=2), encoding="utf-8")
    engine = ConsolidationEngine()
    engine._export_tsv(report, sample / "consolidated" / "fungi_bgc_consolidated.tsv")
    engine._export_gff3(report, sample / "consolidated" / "fungi_bgc_consolidated.gff3", gene_models_from_records([record]))
    return sample


def _gene(tag: str, bgc_ids: list[str], **values: Any) -> GeneAnnotation:
    base: dict[str, Any] = {
        "locus_tag": tag,
        "protein_id": f"XP_{int(tag[-4:])}.1",
        "bgc_ids": bgc_ids,
        "method": ANNOTATION_RECONCILE_METHOD,
        "summary": f"{tag} summary.",
    }
    return GeneAnnotation(**{**base, **values})


EVIDENCE = ("0123456789abcdef0001", "0123456789abcdef0002", "0123456789abcdef0003")
RAN = ["catalytic_integrity", "localization", "reference_homology"]


def _genes() -> list[GeneAnnotation]:
    return [
        _gene(
            "TST_0001",
            [BGC_1],
            role="tailoring",
            protein_class="cytochrome_p450",
            level="E3",
            integrity="competent",
            localization="Endoplasmic reticulum; Membrane",
            tm_count=1,
            ec=["EC:1.14.14.1"],
            conflicts=[AnnotationConflict(policy="P8", evidence_ids=[EVIDENCE[0]], note="two families")],
            evidence_ids=list(EVIDENCE[:2]),
            tools_run=RAN,
            summary=SUMMARY_1,
        ),
        # searched by one annotator, no row: E5 / unknown, integrity not run (never written as a verdict)
        _gene("TST_0002", [BGC_1], role="unknown", level="E5", tools_run=["reference_homology"]),
        _gene(
            "TST_0003",
            [BGC_1, BGC_2],
            role="scaffold_biosynthesis",
            protein_class="nonribosomal_peptide_synthetase",
            subclass="two_module",
            reaction_class="peptide bond formation",
            level="E1",
            integrity="competent",
            flags=[AnnotationFlag(flag="core_disagreement", evidence_ids=[EVIDENCE[2]])],
            evidence_ids=[EVIDENCE[2]],
            tools_run=RAN,
        ),
        _gene(
            "TST_0004",
            [BGC_2],
            role="transport",
            protein_class="mfs_transporter",
            level="E3",
            integrity="not_assessed",
            evidence_ids=[EVIDENCE[1]],
            tools_run=RAN,
        ),
    ]


def _bgc(bgc_id: str, genes: list[GeneAnnotation], **values: Any) -> BgcAnnotationSummary:
    assessed = [g.integrity for g in genes if g.integrity in INTEGRITY_ASSESSED]
    unknown = sum(g.role in ("unknown", "unknown_conserved") for g in genes)
    return BgcAnnotationSummary(
        bgc_id=bgc_id,
        locus_tags=[g.locus_tag for g in genes],
        role_counts={role: sum(g.role == role for g in genes) for role in ANNOTATION_ROLES},
        level_counts={level: sum(g.level == level for g in genes) for level in EVIDENCE_LEVELS},
        integrity_fraction=assessed.count("competent") / len(assessed) if assessed else None,
        unknown_fraction=unknown / len(genes) if genes else None,
        tools_run=RAN,
        method=ANNOTATION_RECONCILE_METHOD,
        **values,
    )


def _report(genes: list[GeneAnnotation] | None = None) -> BgcAnnotateReport:
    genes = _genes() if genes is None else genes
    by_tag = {g.locus_tag: g for g in genes}
    runs = [
        AnnotationToolRun(annotator=name, tool="standin", tool_version="1.0", version_source="live", keys_searched=4, keys_with_rows=2, status="done")
        for name in RAN
    ]
    return BgcAnnotateReport(
        sample_id=SAMPLE,
        created_at="2026-10-21T00:00:00Z",
        status="annotated",
        vocabulary_version=vocabulary().version,
        reconciliation_version=f"{'a' * 64}-{'b' * 64}-{vocabulary().version}",
        tool_runs=runs,
        genes=genes,
        bgcs=[
            _bgc(BGC_1, [by_tag[t] for t in ("TST_0001", "TST_0002", "TST_0003")], tailoring_profile={"cytochrome_p450": 1}),
            _bgc(BGC_2, [by_tag[t] for t in ("TST_0003", "TST_0004")], tc_families=["2.A.1"]),
        ],
    )


@pytest.fixture
def sample(tmp_path: Path) -> Path:
    return _write_tree(tmp_path / "results")


def _export(sample: Path, report: BgcAnnotateReport | None = None) -> tuple[Path, dict[str, Any]]:
    exports = sample / step_reports.BGC_ANNOTATE_EXPORTS_DIR
    meta = write_annotation_exports(
        report or _report(), sample / step_reports.BGC_MINING_REPORT, sample / step_reports.BGC_MINING_GENBANK, exports
    )
    return exports, meta


def _tsv(path: Path) -> list[list[str]]:
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.reader(handle, delimiter="\t"))


def _first_cds_segments(lines: list[str]) -> dict[str, dict[str, str]]:
    """The attributes of the first ``CDS`` line of each CDS ID: the gene's summary is written once, on the first segment (T627)."""
    out: dict[str, dict[str, str]] = {}
    for line in lines:
        if "\tCDS\t" in line:
            out.setdefault(_gff3_attributes(line)["ID"], _gff3_attributes(line))
    return out


def _gff3_attributes(line: str) -> dict[str, str]:
    return dict(part.split("=", 1) for part in line.rstrip("\n").split("\t")[8].split(";"))


# --------------------------------------------------------------------------- the consolidation's exports, unchanged


class TestTheConsolidationsExportsWithoutASummary:
    """A report with no summary (every report the consolidation writes) exports exactly what it did before T280."""

    def test_the_bgc_table_and_the_gff3_carry_no_annotation(self, sample: Path):
        tsv = (sample / "consolidated" / "fungi_bgc_consolidated.tsv").read_bytes()
        assert tsv.split(b"\r\n")[0].decode() == CONSOLIDATED_TSV_HEADER  # csv's own CRLF, as before
        gff3 = (sample / "consolidated" / "fungi_bgc_consolidated.gff3").read_text(encoding="utf-8")
        genes = [line for line in gff3.splitlines() if "\tgene\t" in line]
        assert genes[0].endswith(f"ID={BGC_1}_TST_0001;Parent={BGC_1};locus_tag=TST_0001;function=biosynthetic;is_core=False")
        cds = [line.split("\t") for line in gff3.splitlines() if "\tCDS\t" in line]
        assert cds[0][8] == f"ID={BGC_1}_TST_0001.cds;Parent={BGC_1}_TST_0001.mRNA"  # no annotation on the CDS of a report with no summary
        assert not re.search(r"fs_|protein_id=|Note=|annotation_", gff3)

    def test_the_genbank_carries_no_annotation(self, sample: Path, tmp_path: Path):
        report = ConsolidatedSampleReport.model_validate_json((sample / step_reports.BGC_MINING_REPORT).read_text())
        records = add_version_aliases({r.id: r for r in SeqIO.parse(str(sample / step_reports.BGC_MINING_GENBANK), "genbank")})
        export_consolidated_genbank(records, report, tmp_path / "plain.gbk")
        text = (tmp_path / "plain.gbk").read_text()
        assert "/fs_" not in text and "BGC Annotate" not in text and '/cluster="BGC_001_NC_TEST.1"' in text

    def test_with_the_summaries_merged_in_the_genbank_carries_them(self, sample: Path, tmp_path: Path):
        consolidated = ConsolidatedSampleReport.model_validate_json((sample / step_reports.BGC_MINING_REPORT).read_text())
        merged = ex.annotated_consolidated_report(consolidated, _report())
        records = add_version_aliases({r.id: r for r in SeqIO.parse(str(sample / step_reports.BGC_MINING_GENBANK), "genbank")})
        export_consolidated_genbank(records, merged, tmp_path / "annotated.gbk")
        cds = {f.qualifiers["protein_id"][0]: f for f in next(SeqIO.parse(str(tmp_path / "annotated.gbk"), "genbank")).features if f.type == "CDS"}
        # TST_0003 is in two BGCs: one summary, written once
        assert cds["XP_3.1"].qualifiers["fs_role"] == ["scaffold_biosynthesis"]
        assert [n for n in cds["XP_3.1"].qualifiers["note"] if n.startswith("BGC Annotate: ")] == ["BGC Annotate: TST_0003 summary."]
        assert "fs_role" not in cds["XP_9.1"].qualifiers and "fs_role" not in cds["XP_4.2"].qualifiers
        assert consolidated.bgcs[0].genes[0].annotation is None  # the merge works on a copy


# --------------------------------------------------------------------------- the exports


class TestTheExports:
    def test_the_directory_holds_one_runs_files_and_says_so(self, sample: Path):
        consolidated = {p: p.read_bytes() for p in (sample / "consolidated").iterdir()}
        exports, meta = _export(sample)
        assert meta == {
            "status": "written",
            "files": [
                f"clusters/{BGC_1}.gbk",
                f"clusters/{BGC_2}.gbk",
                ANNOTATED_GFF3,
                ANNOTATED_TSV,
                ANNOTATED_GENES_TSV,
                "fungi_bgc_curated_compounds.tsv",
            ],
            "bgcs": 2,
            "gene_rows": 5,
            "curated_compound_rows": 0,  # T601: no curated match in this report: the header alone
            "genbank_files": 2,
            "genbank_cds_annotated": 5,  # 3 + 2: the isoform of TST_0004 is not
            "genbank_not_written": {},
        }
        assert {p: p.read_bytes() for p in (sample / "consolidated").iterdir()} == consolidated  # never rewritten
        assert not list(exports.parent.glob(".*partial*"))
        before = {p.relative_to(exports): p.read_bytes() for p in exports.rglob("*") if p.is_file()}
        (exports / "stale.txt").write_text("from an older run", encoding="utf-8")
        _export(sample)
        assert {p.relative_to(exports): p.read_bytes() for p in exports.rglob("*") if p.is_file()} == before  # same bytes

    def test_the_bgc_table_is_the_consolidations_then_each_bgcs_summary(self, sample: Path):
        exports, _ = _export(sample)
        rows = _tsv(exports / ANNOTATED_TSV)
        consolidated = _tsv(sample / "consolidated" / "fungi_bgc_consolidated.tsv")
        assert [row[: len(consolidated[0])] for row in rows] == consolidated
        assert rows[0][len(consolidated[0]) :] == list(BGC_ANNOTATION_EXPORT_FIELDS)
        cells = [dict(zip(rows[0], row, strict=True)) for row in rows[1:]]
        assert cells[0]["consolidated_id"] == BGC_1
        assert (cells[0]["annotation_role_tailoring"], cells[0]["annotation_role_unknown"], cells[0]["annotation_role_transport"]) == ("1", "1", "0")
        assert (cells[0]["annotation_level_E1"], cells[0]["annotation_level_E3"], cells[0]["annotation_level_E5"]) == ("1", "1", "1")
        assert cells[0]["annotation_integrity_fraction"] == "1.0"
        assert cells[0]["annotation_unknown_fraction"] == str(1 / 3)
        assert cells[0]["annotation_tailoring_profile"] == "cytochrome_p450=1" and cells[0]["annotation_tc_families"] == ""
        assert cells[1]["annotation_tc_families"] == "2.A.1" and cells[1]["annotation_integrity_fraction"] == "1.0"
        assert {c["annotation_method"] for c in cells} == {ANNOTATION_RECONCILE_METHOD}

    def test_the_gff3_puts_each_genes_summary_on_its_cds_line(self, sample: Path):
        exports, _ = _export(sample)
        lines = (exports / ANNOTATED_GFF3).read_text(encoding="utf-8").splitlines()
        plain = (sample / "consolidated" / "fungi_bgc_consolidated.gff3").read_text(encoding="utf-8").splitlines()
        strip = re.compile(r";(protein_id|fs_[a-z]+|Note)=[^;]*")
        assert [strip.sub("", line) for line in lines] == plain
        cds = _first_cds_segments(lines)
        first = cds[f"{BGC_1}_TST_0001.cds"]
        assert {k: v for k, v in first.items() if k.startswith(("fs_", "protein_id"))} == {
            "protein_id": "XP_1.1",
            "fs_role": "tailoring",
            "fs_class": "cytochrome_p450",
            "fs_level": "E3",
            "fs_integrity": "competent",
            "fs_method": ANNOTATION_RECONCILE_METHOD,
        }
        assert first["Note"] == "BGC Annotate: Tailoring (E3). Class: P450%3B one rule%3DP8%2C conflict."
        # no class, no integrity run: nothing is written for either, never a placeholder
        second = cds[f"{BGC_1}_TST_0002.cds"]
        assert (second["fs_role"], second["fs_level"]) == ("unknown", "E5")
        assert "fs_class" not in second and "fs_integrity" not in second
        # the minus-strand gene of two exons (TST_0002) has one phased CDS line per segment, the summary on the first only (T627)
        segments = [line.split("\t") for line in lines if "\tCDS\t" in line and f"ID={BGC_1}_TST_0002.cds" in line]
        assert [(c[6], c[7]) for c in segments] == [("-", "0"), ("-", "0")] and int(segments[0][3]) > int(segments[1][3])
        assert "fs_role" in segments[0][8] and "fs_role" not in segments[1][8]
        # a gene of two BGCs: one CDS line in each, the same summary
        shared = [cds[f"{bgc}_TST_0003.cds"] for bgc in (BGC_1, BGC_2)]
        assert shared[0]["fs_subclass"] == "two_module" and {k: v for k, v in shared[0].items() if k not in ("ID", "Parent")} == {
            k: v for k, v in shared[1].items() if k not in ("ID", "Parent")
        }

    def test_the_gene_table_leads_with_the_inputs_identity(self, sample: Path):
        exports, _ = _export(sample)
        raw = (exports / ANNOTATED_GENES_TSV).read_bytes()
        assert b"\r" not in raw
        rows = _tsv(exports / ANNOTATED_GENES_TSV)
        assert tuple(rows[0]) == ANNOTATION_FEATURE_COLUMNS
        assert rows[0][:4] == ["sample_id", "bgc_id", "locus_tag", "protein_id"]
        assert [row[:4] for row in rows[1:]] == [
            [SAMPLE, BGC_1, "TST_0001", "XP_1.1"],
            [SAMPLE, BGC_1, "TST_0002", "XP_2.1"],
            [SAMPLE, BGC_1, "TST_0003", "XP_3.1"],
            [SAMPLE, BGC_2, "TST_0003", "XP_3.1"],
            [SAMPLE, BGC_2, "TST_0004", "XP_4.1"],
        ]
        first = dict(zip(rows[0], rows[1], strict=True))
        assert first["localization"] == "Endoplasmic reticulum; Membrane" and first["tm_count"] == "1"
        assert first["ec"] == "EC:1.14.14.1" and first["conflicts"] == "P8" and first["flags"] == ""
        assert first["tools_run"] == ";".join(RAN) and first["evidence_ids"] == ";".join(EVIDENCE[:2])
        assert first["summary"] == SUMMARY_1 and first["reaction_class"] == "" and first["subclass"] == ""
        third = dict(zip(rows[0], rows[3], strict=True))
        assert (third["level"], third["reaction_class"], third["flags"]) == ("E1", "peptide bond formation", "core_disagreement")

    def test_each_bgcs_genbank_round_trips_with_the_summaries_by_locus_tag(self, sample: Path, tmp_path: Path):
        exports, _ = _export(sample)
        whole = next(SeqIO.parse(str(sample / step_reports.BGC_MINING_GENBANK), "genbank"))
        own = {(f.qualifiers["locus_tag"][0], f.qualifiers["protein_id"][0]): f.qualifiers for f in whole.features if f.type == "CDS"}
        summaries = {g.locus_tag: g for g in _report().genes}
        for bgc_id, tags in ((BGC_1, ["TST_0001", "TST_0002", "TST_0003"]), (BGC_2, ["TST_0003", "TST_0004", "TST_0004"])):
            path = exports / "clusters" / f"{bgc_id}.gbk"
            record = SeqIO.read(str(path), "genbank")
            assert record.id == bgc_id and f"BGC Annotate export of Consolidated BGC {bgc_id}" in record.description
            cds = [f for f in record.features if f.type == "CDS"]
            # every gene of the BGC is whole in the file, the edge gene TST_0003 of BGC_1 included
            assert [f.qualifiers["locus_tag"][0] for f in cds] == tags
            for feature in cds:
                tag, protein_id = feature.qualifiers["locus_tag"][0], feature.qualifiers["protein_id"][0]
                kept = {k: v for k, v in feature.qualifiers.items() if not k.startswith("fs_")}
                if protein_id == "XP_4.2":  # another protein of TST_0004: left as it was
                    assert kept == own[(tag, protein_id)] and "fs_role" not in feature.qualifiers
                    continue
                notes = kept.pop("note")
                assert notes[-1] == f"BGC Annotate: {summaries[tag].summary}"
                if notes[:-1]:
                    kept["note"] = notes[:-1]  # a note the CDS had keeps its place, first
                assert kept == own[(tag, protein_id)]
                assert feature.qualifiers["fs_role"] == [summaries[tag].role]
                assert feature.qualifiers["fs_level"] == [summaries[tag].level]
                assert feature.qualifiers["fs_method"] == [ANNOTATION_RECONCILE_METHOD]
            # the minus-strand two-exon gene keeps its location
            if bgc_id == BGC_1:
                assert cds[1].location.strand == -1 and len(cds[1].location.parts) == 2
            # Biopython writes it and reads it back unchanged
            again = tmp_path / f"{bgc_id}.again.gbk"
            SeqIO.write([record], str(again), "genbank")
            back = SeqIO.read(str(again), "genbank")
            assert [dict(f.qualifiers) for f in back.features] == [dict(f.qualifiers) for f in record.features]
            assert [str(f.location) for f in back.features] == [str(f.location) for f in record.features]
            assert str(back.seq) == str(record.seq)

    def test_a_report_for_other_bgcs_writes_nothing(self, sample: Path):
        genes = _genes()
        report = _report(genes)
        other = report.model_copy(update={"sample_id": "ANOTHER"})
        with pytest.raises(ValueError, match="another BGC Mining result"):
            _export(sample, other)
        assert not (sample / step_reports.BGC_ANNOTATE_EXPORTS_DIR).exists()


# --------------------------------------------------------------------------- the reader


def _write_report(sample: Path, report: BgcAnnotateReport) -> None:
    path = sample / step_reports.BGC_ANNOTATE_REPORT
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report.model_dump_json(indent=2), encoding="utf-8")


class TestTheReader:
    def test_without_the_report_it_is_not_available_at_once(self, sample: Path):
        features = load_annotation_features(sample)
        assert (features.status, features.available, features.genes, features.bgcs) == ("not_available", False, (), ())
        assert "may still be running" in features.reason and "No annotation is read in its place" in features.reason
        assert features.gene("TST_0001") is None and features.for_bgc(BGC_1) == ()

    def test_the_summaries_as_typed_rows(self, sample: Path):
        _write_report(sample, _report())
        features = load_annotation_features(sample)
        assert features.status == "available" and features.reason is None and features.report_status == "annotated"
        assert [(g.bgc_id, g.locus_tag) for g in features.genes] == [
            (BGC_1, "TST_0001"),
            (BGC_1, "TST_0002"),
            (BGC_1, "TST_0003"),
            (BGC_2, "TST_0003"),
            (BGC_2, "TST_0004"),
        ]
        first = features.gene("TST_0001")
        assert (first.role, first.level, first.protein_class, first.integrity, first.ec) == (
            "tailoring", "E3", "cytochrome_p450", "competent", ("EC:1.14.14.1",)
        )
        assert features.gene("TST_0002").integrity is None and features.gene("TST_0002").tools_run == ("reference_homology",)
        assert features.gene("TST_0003", BGC_2).bgc_id == BGC_2 and features.gene("TST_0003").bgc_id == BGC_1
        assert [g.locus_tag for g in features.for_bgc(BGC_2)] == ["TST_0003", "TST_0004"]
        bgc = features.bgc(BGC_1)
        assert bgc.role_counts["tailoring"] == 1 and list(bgc.level_counts) == list(EVIDENCE_LEVELS)
        assert bgc.unknown_fraction == 1 / 3 and features.bgc("BGC_404") is None
        # the gene table's rows are the reader's rows
        assert [row.cells() for row in features.genes] == [tuple(r) for r in _tsv(_export(sample)[0] / ANNOTATED_GENES_TSV)[1:]]

    def test_a_report_without_summaries_is_no_summary(self, sample: Path):
        report = _report().model_copy(
            update={"reconciliation_version": None, "genes": [], "bgcs": [], "metadata": {"reconciliation": {"status": "failed", "reason": "reconciliation failed: X"}}}
        )
        _write_report(sample, report)
        features = load_annotation_features(sample)
        assert features.status == "no_summary" and features.genes == () and "reconciliation failed: X" in features.reason

    @pytest.mark.parametrize(
        "change, says",
        [
            (lambda data: data["bgcs"][1]["genes"].pop(), f"its summary of {BGC_2} lists other genes"),
            (lambda data: data["bgcs"].pop(), f"it summarises {BGC_2}, which the BGC Mining report does not hold"),
            (lambda data: data["bgcs"][0].update(consolidated_id="BGC_009_NC_TEST.1"), "it has no summary of BGC_009_NC_TEST.1"),
            (lambda data: data.update(sample_id="OTHER"), "its sample is NC_TEST.1, the BGC Mining report's is OTHER"),
        ],
    )
    def test_a_report_for_another_bgc_mining_result_is_stale(self, sample: Path, change, says: str):
        _write_report(sample, _report())
        path = sample / step_reports.BGC_MINING_REPORT
        data = json.loads(path.read_text())
        change(data)
        path.write_text(json.dumps(data), encoding="utf-8")
        features = load_annotation_features(sample)
        assert features.status == "stale" and features.genes == () and features.bgcs == ()
        assert says in features.reason and "re-run BGC Annotate" in features.reason

    def test_a_report_that_cannot_be_read_is_an_error(self, sample: Path):
        path = sample / step_reports.BGC_ANNOTATE_REPORT
        path.parent.mkdir(parents=True)
        path.write_text('{"sample_id": "NC_TEST.1"}', encoding="utf-8")
        with pytest.raises(AnnotationReportError, match="cannot be read as a BGC Annotate report"):
            load_annotation_features(sample)
        assert issubclass(AnnotationReportError, ReportInputError)

    def test_without_the_bgc_mining_report_it_is_an_input_error(self, sample: Path):
        _write_report(sample, _report())
        (sample / step_reports.BGC_MINING_REPORT).unlink()
        with pytest.raises(ReportInputError, match="No BGC Mining report"):
            load_annotation_features(sample)


# --------------------------------------------------------------------------- the runner and the command


def _run(sample: Path) -> BgcAnnotateReport:
    return run_bgc_annotate(load_scope(sample / step_reports.BGC_MINING_REPORT), sample / step_reports.BGC_ANNOTATE_REPORT, [], cpus=1)


class TestTheRunnerWritesTheExports:
    def test_every_run_writes_them_and_records_them(self, sample: Path):
        report = _run(sample)
        exports = report.metadata["exports"]
        assert exports["status"] == "written" and exports["dir"] == step_reports.BGC_ANNOTATE_EXPORTS_DIR.as_posix()
        assert exports["gene_rows"] == 5 and exports["genbank_files"] == 2 and exports["genbank_cds_annotated"] == 5
        disk = BgcAnnotateReport.model_validate_json((sample / step_reports.BGC_ANNOTATE_REPORT).read_text())
        assert disk == report
        genes = _tsv(sample / step_reports.BGC_ANNOTATE_EXPORTS_DIR / ANNOTATED_GENES_TSV)
        # a run with no annotator: every gene E5 / unknown, written as such, nothing invented
        column = {name: index for index, name in enumerate(genes[0])}
        assert {(row[column["role"]], row[column["level"]], row[column["localization_fraction_read"]]) for row in genes[1:]} == {
            ("unknown", "E5", "")
        }
        assert load_annotation_features(sample).report_status == "no_annotator_run"

    def test_no_summary_no_exports(self, sample: Path, monkeypatch):
        from funsuite_bgc_np.bgc_annotate import runner

        _run(sample)
        assert (sample / step_reports.BGC_ANNOTATE_EXPORTS_DIR).is_dir()

        def broken(*args, **kwargs):
            raise ValueError("a class map that breaks its rules")

        monkeypatch.setattr(runner, "reconcile", broken)
        report = _run(sample)
        assert report.metadata["exports"]["status"] == "not_written"
        assert not (sample / step_reports.BGC_ANNOTATE_EXPORTS_DIR).exists()  # an older run's exports are not left

    def test_a_failed_export_is_recorded_and_the_command_exits_1(self, sample: Path, tmp_path: Path, monkeypatch, capsys):
        from funsuite_bgc_np.bgc_annotate import runner

        def broken(*args, **kwargs):
            raise OSError("no space left on device")

        monkeypatch.setattr(runner, "write_annotation_exports", broken)
        assert main(["bgc-annotate", str(sample), "--annotators", "", "--log-dir", str(tmp_path / "logs")]) == 1
        report = BgcAnnotateReport.model_validate_json((sample / step_reports.BGC_ANNOTATE_REPORT).read_text())
        assert report.metadata["exports"]["status"] == "failed" and report.genes  # the summaries stand
        assert any(w.annotator is None and "no space left on device" in w.message for w in report.bgc_annotate_warnings)
        assert "exports not written: OSError: no space left on device" in capsys.readouterr().out

    def test_the_command_says_where_they_are(self, sample: Path, tmp_path: Path, capsys):
        assert main(["bgc-annotate", str(sample), "--annotators", "", "--log-dir", str(tmp_path / "logs")]) == 0
        out = capsys.readouterr().out
        assert "Exports: " in out and "2 GenBank file(s) in exports/clusters/, 5 gene row(s)" in out


# --------------------------------------------------------------------------- Chemical Structure, Chemical Classification and Bioactivity & Properties: one reader, not called yet


STEP_MODULES = {
    "chemical_structure": ["chemical_structure.py", "routing_evidence.py", "structure_routing.py", "assembly_alternatives.py"],
    "chemical_classification": ["chemical_classification.py"],
    "bioactivity_properties": ["bioactivity_properties.py"],
}
#: What reads BGC Annotate's outputs other than the reader: its tables, its tools' own files, its report.
DIRECT_READS = re.compile(
    r"BGC_ANNOTATE_(EVIDENCE|RAW|TABLES|CACHE|EXPORTS)_DIR|bgc_annotate_evidence_table|BGC_ANNOTATE_REPORT|"
    r"bgc_annotate\.json|bgc_annotate/|BgcAnnotateReport"
)


class TestStepsThreeToFive:
    @pytest.mark.parametrize("step", sorted(STEP_MODULES))
    def test_no_step_reads_bgc_annotates_outputs_but_through_the_reader(self, step: str):
        for name in STEP_MODULES[step]:
            text = (SRC / name).read_text(encoding="utf-8")
            assert not DIRECT_READS.search(text), f"{name} reads BGC Annotate's outputs directly"
            if step == "chemical_structure":
                # decision 30: Chemical Structure runs beside BGC Annotate and does not read it at all
                assert "load_annotation_features" not in text and "bgc_annotate" not in text, name

    def test_no_step_rule_takes_its_report_but_through_the_join(self):
        """Card T349 asked whether Chemical Classification and Bioactivity & Properties wait for BGC Annotate. The user decided on 2026-10-31 ("join after both", T602): ONE rule, ``curated_join``, takes BGC Annotate's report
        beside Chemical Structure's, and Chemical Classification waits for the join, never for the report. Chemical Structure's rule has no edge to BGC Annotate (decision 30), and neither
        has Bioactivity & Properties (it waits for Chemical Classification)."""
        rules = REPO_ROOT / "workflow" / "rules"
        for rule in ("chemical_structure.smk", "chemical_classification.smk", "bioactivity_properties.smk"):
            assert "bgc_annotate" not in (rules / rule).read_text(encoding="utf-8"), rule
        join = (rules / "curated_join.smk").read_text(encoding="utf-8")
        assert 'structures=L("results/{sample}/chemical_structure/chemical_structure.json")' in join
        assert 'annotation=L("results/{sample}/bgc_annotate/bgc_annotate.json")' in join
        # the new edge is deliberate: Chemical Classification waits for the join, hence for both steps
        assert 'join=L("results/{sample}/chemical_structure/structure_of_record.json")' in (rules / "chemical_classification.smk").read_text(encoding="utf-8")

    def test_the_reader_is_documented_with_its_columns(self):
        dictionary = (REPO_ROOT / "docs" / "data_dictionary.md").read_text(encoding="utf-8")
        section = dictionary.split("## 8. BGC Annotate Entities", 1)[1].split("\n### K. ", 1)[1].split("\n## ", 1)[0]
        for column in ANNOTATION_FEATURE_COLUMNS:
            assert f"| `{column}` |" in section, column
        assert "load_annotation_features" in section and "not_available" in section and "stale" in section


# --------------------------------------------------------------------------- clinker (integration)


@pytest.mark.integration
def test_clinker_reads_the_genbank_exports(sample: Path, tmp_path: Path):
    """A smoke run of clinker on the exported GenBank files: it parses every BGC and aligns them."""
    clinker = shutil.which("clinker")
    if clinker is None:
        pytest.skip("clinker is not on PATH (pip install clinker; the T280 check ran clinker 0.0.32 through uvx)")
    exports, _ = _export(sample)
    files = sorted((exports / "clusters").glob("*.gbk"))
    done = subprocess.run(
        [clinker, *map(str, files), "-o", str(tmp_path / "alignments.txt")], capture_output=True, text=True, timeout=300, check=False
    )
    assert done.returncode == 0, done.stderr
    log = io.StringIO(done.stdout + done.stderr).read()
    assert all(path.name in log for path in files)
    assert f"{BGC_1} vs {BGC_2}" in (tmp_path / "alignments.txt").read_text()


# --------------------------------------------------------------------------- the EC consensus in the exports (T474)


class TestTheEcConsensusInTheExports:
    """P17 (T474): the gene table's ``ec`` holds the accepted ECs and ``ec_support`` the families behind each; the GFF3 and the
    GenBank carry ``fs_ec`` and ``fs_ec_support`` for a gene whose summary holds a consensus; a summary written before it exports
    no EC attribute (its ``ec`` is the unfiltered union)."""

    @staticmethod
    def _with_consensus() -> BgcAnnotateReport:
        from funsuite_bgc_np.consolidation.models import EcVote, EcVoteSource

        def source(family: str, annotator: str, number: int, ec: str) -> EcVoteSource:
            return EcVoteSource(family=family, annotator=annotator, evidence_id=EVIDENCE[number], ec=ec)

        votes = [
            EcVote(ec="EC:1.14.14.-", depth=3, families=["ORTH", "ML"], sources=[source("ORTH", "eggnog_mapper", 0, "EC:1.14.14.1"), source("ML", "ec_predictor_hitec", 1, "EC:1.14.14.-")], status="accepted"),
            EcVote(ec="EC:3.2.1.4", depth=4, families=["FAM", "REF"], sources=[source("REF", "reference_homology", 1, "EC:3.2.1.-"), source("FAM", "dbcan", 0, "EC:3.2.1.4")], status="accepted"),
            EcVote(ec="EC:1.14.14.1", depth=4, families=["ORTH"], sources=[source("ORTH", "eggnog_mapper", 0, "EC:1.14.14.1")], status="single_family"),
        ]
        genes = _genes()
        genes[0] = GeneAnnotation.model_validate(
            {**genes[0].model_dump(), "ec": ["EC:1.14.14.-", "EC:3.2.1.4"], "ec_votes": [v.model_dump() for v in votes], "ec_rule_version": "1"}
        )
        return _report(genes)

    def test_the_gene_table_has_the_accepted_ecs_and_their_families(self, sample: Path):
        exports, _ = _export(sample, self._with_consensus())
        rows = _tsv(exports / ANNOTATED_GENES_TSV)
        first = dict(zip(rows[0], rows[1], strict=True))
        assert first["ec"] == "EC:1.14.14.-;EC:3.2.1.4" and first["ec_support"] == "EC:1.14.14.-[ORTH+ML];EC:3.2.1.4[FAM+REF]"
        assert "EC:1.14.14.1" not in first["ec"]  # the single-family vote stays out of the table's ec
        assert rows[0].index("ec_support") == rows[0].index("ec") + 1
        second = dict(zip(rows[0], rows[2], strict=True))
        assert second["ec"] == "" and second["ec_support"] == ""

    def test_the_gff3_and_the_genbank_carry_the_accepted_ecs_only(self, sample: Path, tmp_path: Path):
        from urllib.parse import unquote

        exports, _ = _export(sample, self._with_consensus())
        lines = (exports / ANNOTATED_GFF3).read_text(encoding="utf-8").splitlines()
        cds = _first_cds_segments(lines)
        first = cds[f"{BGC_1}_TST_0001.cds"]
        assert unquote(first["fs_ec"]) == "EC:1.14.14.-,EC:3.2.1.4" and unquote(first["fs_ec_support"]) == "EC:1.14.14.-[ORTH+ML],EC:3.2.1.4[FAM+REF]"
        assert "fs_ec" not in cds[f"{BGC_1}_TST_0002.cds"]
        genbank = next(SeqIO.parse(str(exports / "clusters" / f"{BGC_1}.gbk"), "genbank"))
        qualifiers = {f.qualifiers["protein_id"][0]: f.qualifiers for f in genbank.features if f.type == "CDS" and "protein_id" in f.qualifiers}
        assert qualifiers["XP_1.1"]["fs_ec"] == ["EC:1.14.14.-,EC:3.2.1.4"]

    def test_a_summary_written_before_the_consensus_exports_no_ec_attribute(self, sample: Path):
        exports, _ = _export(sample)  # TST_0001 has ec EC:1.14.14.1 and no ec_rule_version: the old union
        lines = (exports / ANNOTATED_GFF3).read_text(encoding="utf-8").splitlines()
        assert not any("fs_ec" in line for line in lines)
        rows = _tsv(exports / ANNOTATED_GENES_TSV)
        first = dict(zip(rows[0], rows[1], strict=True))
        assert first["ec"] == "EC:1.14.14.1" and first["ec_support"] == ""


# --------------------------------------------------------------------------- every CAZy family of a gene in the exports (T811)


class TestTheCazyFamiliesInTheExports:
    """T811: ``GeneAnnotation.cazy_families`` (T810: the catalytic families first, then the carbohydrate-binding modules) is a column of the gene table and ``fs_cazy_families`` in the GFF3 and the GenBank,
    comma separated in the recorded order, beside ``subclass`` / ``fs_subclass`` (the catalytic family alone). A gene with none (``[]``) and a summary written before T810 (``null``) write no value."""

    FAMILIES = ["GH55", "CBM50"]

    @classmethod
    def _with_families(cls) -> BgcAnnotateReport:
        """TST_0001 carries a catalytic family and a module (subclass the catalytic one), TST_0002 none (``[]``: assessed), TST_0003 and TST_0004 are from a report written before T810 (``null``)."""
        genes = _genes()
        genes[0] = GeneAnnotation.model_validate({**genes[0].model_dump(), "protein_class": "carbohydrate_active_enzyme", "subclass": "GH55", "cazy_families": cls.FAMILIES})
        genes[1] = GeneAnnotation.model_validate({**genes[1].model_dump(), "cazy_families": []})
        assert genes[2].cazy_families is None and genes[3].cazy_families is None
        return _report(genes)

    def test_the_field_is_named_once_in_the_three_lists_and_stays_next_to_the_subclass(self):
        from funsuite_bgc_np.consolidation.models import GENE_ANNOTATION_EXPORT_FIELDS, cazy_families_text
        from funsuite_bgc_np.final_output import GENE_COLUMNS

        assert GENE_ANNOTATION_EXPORT_FIELDS[GENE_ANNOTATION_EXPORT_FIELDS.index("fs_subclass") + 1] == "fs_cazy_families"
        assert ANNOTATION_FEATURE_COLUMNS[ANNOTATION_FEATURE_COLUMNS.index("subclass") + 1] == "cazy_families"
        assert "cazy_families" in GENE_COLUMNS
        assert [cazy_families_text(v) for v in (["GH55", "CBM50"], ["CBM13"], [], None)] == ["GH55,CBM50", "CBM13", "", ""]

    def test_the_gene_table_has_every_family_in_the_recorded_order(self, sample: Path):
        exports, _ = _export(sample, self._with_families())
        rows = _tsv(exports / ANNOTATED_GENES_TSV)
        by_tag = {row[2]: dict(zip(rows[0], row, strict=True)) for row in rows[1:]}
        assert (by_tag["TST_0001"]["subclass"], by_tag["TST_0001"]["cazy_families"]) == ("GH55", "GH55,CBM50")
        assert by_tag["TST_0002"]["cazy_families"] == "" and by_tag["TST_0003"]["cazy_families"] == "" and by_tag["TST_0004"]["cazy_families"] == ""
        assert by_tag["TST_0003"]["subclass"] == "two_module"  # another class's subclass is untouched

    def test_the_reader_tells_none_from_not_assessed(self):
        from funsuite_bgc_np.bgc_annotate.export import AnnotationFeature

        report = self._with_families()
        rows = {g.locus_tag: AnnotationFeature.of(SAMPLE, BGC_1, g) for g in report.genes}
        assert rows["TST_0001"].cazy_families == ("GH55", "CBM50") and rows["TST_0002"].cazy_families == () and rows["TST_0003"].cazy_families is None

    def test_the_gff3_has_the_attribute_on_the_genes_that_carry_a_family_only(self, sample: Path):
        from urllib.parse import unquote

        exports, _ = _export(sample, self._with_families())
        cds = _first_cds_segments((exports / ANNOTATED_GFF3).read_text(encoding="utf-8").splitlines())
        first = cds[f"{BGC_1}_TST_0001.cds"]
        assert unquote(first["fs_cazy_families"]) == "GH55,CBM50" and first["fs_subclass"] == "GH55"
        assert list(first).index("fs_cazy_families") == list(first).index("fs_subclass") + 1
        for tag in ("TST_0002", "TST_0003", "TST_0004"):
            assert not any("fs_cazy_families" in key for key in cds[f"{BGC_1 if tag != 'TST_0004' else BGC_2}_{tag}.cds"]), tag

    def test_the_genbank_has_the_qualifier_on_the_genes_that_carry_a_family_only(self, sample: Path):
        exports, _ = _export(sample, self._with_families())
        genbank = next(SeqIO.parse(str(exports / "clusters" / f"{BGC_1}.gbk"), "genbank"))
        qualifiers = {f.qualifiers["protein_id"][0]: f.qualifiers for f in genbank.features if f.type == "CDS" and "protein_id" in f.qualifiers}
        assert qualifiers["XP_1.1"]["fs_cazy_families"] == ["GH55,CBM50"] and qualifiers["XP_1.1"]["fs_subclass"] == ["GH55"]
        assert "fs_cazy_families" not in qualifiers["XP_2.1"] and "fs_cazy_families" not in qualifiers["XP_3.1"]

    def test_the_exports_change_only_by_the_new_column_attribute_and_qualifier(self, sample: Path, tmp_path: Path):
        """The same report with ``cazy_families`` unrecorded everywhere (``null``, a report written before T810) is the base: every file of the new exports equals it but for the field."""
        base_genes = [GeneAnnotation.model_validate({**g.model_dump(), "cazy_families": None}) for g in self._with_families().genes]
        base_exports, _ = _export(sample, _report(base_genes))
        base = {
            "table": _tsv(base_exports / ANNOTATED_GENES_TSV),
            "gff3": (base_exports / ANNOTATED_GFF3).read_text(encoding="utf-8"),
            "bgc_table": (base_exports / ANNOTATED_TSV).read_bytes(),
            "genbank": (base_exports / "clusters" / f"{BGC_1}.gbk").read_text(encoding="utf-8"),
        }
        shutil.rmtree(base_exports)
        new_exports, _ = _export(sample, self._with_families())
        table = _tsv(new_exports / ANNOTATED_GENES_TSV)
        column = table[0].index("cazy_families")
        def without(rows: list[list[str]]) -> list[list[str]]:  # the column is in both tables: the base has it empty
            return [row[:column] + row[column + 1 :] for row in rows]

        assert without(table) == without(base["table"]) and [r[column] for r in base["table"][1:]] == [""] * 5
        # the GFF3: the attribute is the only addition (the other changes of the report, the class and subclass of TST_0001, are in both)
        gff3 = (new_exports / ANNOTATED_GFF3).read_text(encoding="utf-8")
        assert re.sub(r";fs_cazy_families=[^;\n\t]*", "", gff3) == base["gff3"]
        assert (new_exports / ANNOTATED_TSV).read_bytes() == base["bgc_table"]
        genbank = (new_exports / "clusters" / f"{BGC_1}.gbk").read_text(encoding="utf-8")
        assert re.sub(r'\n {21}/fs_cazy_families="[^"\n]*"', "", genbank) == base["genbank"]

    @pytest.mark.integration
    def test_gt_gff3validator_accepts_the_annotated_gff3(self, sample: Path):
        import os

        env = os.environ.get("FUNSUITE_MINIMAP2_ENV")
        gt = shutil.which("gt", path=str(Path(env) / "bin")) if env else None
        if gt is None:
            pytest.skip("GenomeTools' gt (the funsuite-minimap2 environment, FUNSUITE_MINIMAP2_ENV) is not installed")
        exports, _ = _export(sample, self._with_families())
        done = subprocess.run([gt, "gff3validator", str(exports / ANNOTATED_GFF3)], capture_output=True, text=True, check=False)
        assert done.returncode == 0, done.stderr
