"""Starship cargo position: the rows of ``context_ingest`` for a gene and for a BGC (T685, board decision 79; ``docs/bgc_annotate.md`` §13.10 and §32.8).

A cargo row is a *position*: ``starship_cargo_position`` (a gene that is not starfish machinery) and ``starship_cargo_bgc`` (a consolidated BGC), both ``genomic_context`` at E5
and both in ``never_informs_level``. starfish delimits no element on a single genome, so a genome input has no row and says why; on a Gene Prediction input the input
record is the element. The unit tests build synthetic reports and a tiny results tree (a Gene Prediction report and a GenBank with a ``Starbase-Data`` comment); the end-to-end cases use
the real consolidation of a 3 kb synthetic Gene Prediction sample (``test_bgc_mining_from_gene_prediction.Step0``) with only the BGC-Finder process stood in for. No tool runs.
"""

from __future__ import annotations

import hashlib
import json
import random
import sys
from pathlib import Path
from typing import Any

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np import step_reports
from funsuite_bgc_np.annotation_contract import vocabulary
from funsuite_bgc_np.bgc_annotate import load_scope, run_bgc_annotate
from funsuite_bgc_np.bgc_annotate import reconcile as rc
from funsuite_bgc_np.bgc_annotate import starship_cargo as cargo
from funsuite_bgc_np.bgc_annotate.annotator import ProteinInput
from funsuite_bgc_np.bgc_annotate.context_ingest import ANNOTATOR, INGEST_VERSION, LEVELS, ContextIngest, _Reader, read_context
from funsuite_bgc_np.consolidation import consolidate_sample
from funsuite_bgc_np.consolidation.consolidator import _placed_captains
from funsuite_bgc_np.consolidation.models import BgcAnnotateReport, ConsolidatedSampleReport, StarfishCaptain, StarshipCaptainCandidate

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_starship_annotation import SEQ, captain_call, component  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
RECORD = "SSB900001.1"
LENGTH = 5000
FORBIDDEN = ("horizontally transferred", "acquired by horizontal transfer", "effector cargo")

COMMENT = {
    "Accession": RECORD,
    "StarshipID": "Prometheus_Test",
    "Family": "Prometheus",
    "Navis": "Prometheus",
    "Haplotype": "not recorded",
    "Host-Assembly": "GCF_001890105.1",
    "Starbase-Release": "0.4.0",
    "Element-Feature-001": f"row 1: NW_1.1:1-{LENGTH}(+); boundaryType=insert; upDR=TACTA; downDR=TACTA; upTIR=not recorded; downTIR=not recorded",
}


# --------------------------------------------------------------------------- a tiny Gene Prediction tree and a report over it


def write_tree(root: Path, *, comment: dict[str, str] | None = COMMENT, captains: tuple[dict, ...] = (), length: int = LENGTH, step0: bool = True) -> tuple[Path, str]:
    """``<root>/S/`` with Gene Prediction's report (the ``input`` block and its starfish captains) and the BGC Mining GenBank carrying a ``Starbase-Data`` comment. Returns the tree and the
    report's sha256."""
    sample = root / "S"
    (sample / "gene_prediction").mkdir(parents=True, exist_ok=True)
    (sample / "consolidated").mkdir(parents=True, exist_ok=True)
    report = {
        "sample_id": "S",
        "input": {"record_id": RECORD, "length_bp": length, "sequence_sha256": "ab" * 32},
        "starfish": {"captains": len(captains)},
        "starfish_captains": list(captains),
    }
    path = sample / step_reports.GENE_PREDICTION_REPORT
    path.write_text(json.dumps(report), encoding="utf-8")
    annotations: dict[str, Any] = {"molecule_type": "DNA"}
    if comment is not None:
        annotations["structured_comment"] = {"Starbase-Data": dict(comment)}
    record = SeqRecord(Seq("N" * 120), id=RECORD, name=RECORD.split(".")[0], description="test", annotations=annotations)
    SeqIO.write([record], str(sample / step_reports.BGC_MINING_GENBANK), "genbank")
    return sample, hashlib.sha256(path.read_bytes()).hexdigest()


def captain(tag: str = "GC", start: int = 100, end: int = 900, strand: int = 1) -> dict[str, Any]:
    return StarfishCaptain.model_validate(captain_call(tag).model_dump() | {"contig": RECORD, "start": start, "end": end, "strand": strand, "neighbourhood_start": 1, "neighbourhood_end": LENGTH}).model_dump(mode="json")


def gene(tag: str, start: int, end: int, strand: int = 1, scaffold: str = RECORD) -> dict[str, Any]:
    return {"locus_tag": tag, "start": start, "end": end, "strand": strand, "scaffold": scaffold}


def bgc(bgc_id: str, start: int, end: int, genes: list[dict[str, Any]], scaffold: str = RECORD, **extra: Any) -> dict[str, Any]:
    return {
        "consolidated_id": bgc_id, "scaffold": scaffold, "consensus_class": "Other", "consensus_tier": "no_detector", "max_start": start, "max_end": end, "mobilome": {},
        "genes": [{k: v for k, v in g.items() if k != "scaffold"} for g in genes], **extra,
    }


#: the genes of the fixture. GC is the captain (machinery), GF a FRE gene, GO another model on its locus, GB a MYB gene below the coverage floor, GP a Pfam captain-family candidate;
#: L1, C1, C2, C3 are cargo; D1 and D2 carry one protein.
GENES = {
    "GC": gene("GC", 100, 900, 1), "GF": gene("GF", 1000, 1500, -1), "GO": gene("GO", 1100, 1300, -1), "GB": gene("GB", 1550, 1590, 1), "GP": gene("GP", 3700, 3800, 1),
    "L1": gene("L1", 10, 50, -1), "C1": gene("C1", 1600, 2000, 1), "C2": gene("C2", 2100, 2500, -1), "C3": gene("C3", 2600, 3000, 1),
    "D1": gene("D1", 3100, 3200, 1), "D2": gene("D2", 3300, 3400, -1),
}
IN_BGC = ("C1", "C2")


def candidate(tag: str, coverage: float | None = 0.8) -> StarshipCaptainCandidate:
    return StarshipCaptainCandidate(
        locus_tag=tag, start=GENES[tag]["start"], end=GENES[tag]["end"], strand=1, source="family_domain", label="captain-family domain", profile="DUF3435", domain_coverage=coverage,
        pfam_release="38.2", method="upstream:pyhmmer@0.11.0", pfam_hits=[{"accession": "PF11917.14", "bit_score": 31.0, "i_evalue": "1e-5"}],
    )


def make_report(sha: str | None, *, bgcs: list[dict[str, Any]] | None = None, step0: bool = True, components: Any = "default", meta: dict[str, Any] | None = None, outside: bool = True) -> ConsolidatedSampleReport:
    pfam_only = [{"source": "pfam", "name": "Myb_DNA-bind_6", "accession": "PF13921.11", "bitscore": 30.0, "evalue": 1e-6, "hits": 1, "method": "upstream:pyhmmer@0.11.0"}]
    if components == "default":
        components = [
            component("tyr", "GC", component_id="SC001"),
            component("fre", "GF", component_id="SC002").model_copy(update={"other_models": ["GO"]}),
            component("myb", "GB", component_id="SC003", profiles=pfam_only, coverage=0.3, state="truncated"),
        ]
    taken = {t for b in bgcs or [] for t in (g["locus_tag"] for g in b["genes"])}
    default_bgcs = [bgc("BGC_001", 1600, 2500, [GENES[t] for t in IN_BGC])]
    taken = taken or set(IN_BGC)
    metadata = {**({"input_from_step": "gene_prediction", "gene_prediction_report_sha256": sha} if step0 else {}), **(meta or {})}
    return ConsolidatedSampleReport.model_validate(
        {
            "sample_id": "S", "created_at": "now", "assembly_id": RECORD, "bgcs": bgcs if bgcs is not None else default_bgcs,
            "genes_outside_bgcs": [g for t, g in GENES.items() if t not in taken] if outside else None,
            "starfish_captains": [captain()], "starship_captain_candidates": [candidate("GP").model_dump()], "starship_components": components, "metadata": metadata,
        }
    )


def proteins_for(report: ConsolidatedSampleReport) -> dict[str, ProteinInput]:
    """One protein for each gene, but D1 and D2: one protein, two loci (identical sequences share a sequence key)."""
    tags = [g.locus_tag for b in report.bgcs for g in b.genes] + [g.locus_tag for g in report.genes_outside_bgcs or []]
    out: dict[str, ProteinInput] = {}
    for tag in tags:
        key = "dup" if tag in ("D1", "D2") else f"key_{tag}"
        loci = tuple(sorted({*out[key].locus_tags, tag})) if key in out else (tag,)
        out[key] = ProteinInput(key, SEQ + ("A" if key == "dup" else tag), loci)
    return out


@pytest.fixture
def step0_tree(tmp_path):
    sample, sha = write_tree(tmp_path, captains=(captain(),))
    return sample, sha


def rows(reading, feature_type: str) -> list[dict[str, Any]]:
    gene_rows = [row for rs in reading.gene_rows.values() for row in rs if row["feature_type"] == feature_type]
    bgc_rows = [{**row, "bgc_id": b} for b, rs in reading.bgc_rows.items() for row in rs if row["feature_type"] == feature_type]
    return gene_rows + bgc_rows


def cargo_of(reading) -> dict[str, dict[str, Any]]:
    """The cargo rows of the genes, by locus tag (a protein's row names its loci in ``locus_tags``)."""
    out: dict[str, dict[str, Any]] = {}
    for row in rows(reading, "starship_cargo_position"):
        for tag in row["qualifiers"]["locus_tags"]:
            assert tag not in out, f"{tag} has two cargo rows"
            out[tag] = row
    return out


def strings(value: Any):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from strings(k)
            yield from strings(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from strings(v)


# --------------------------------------------------------------------------- the pure rule


class TestPositions:
    @pytest.mark.parametrize(
        "start,end,expected",
        [
            (1, 5000, ("contained", 5000, 1.0)),
            (100, 200, ("contained", 101, 1.0)),
            (4900, 5300, ("partial", 101, 0.2519)),  # crosses the right edge
            (-199, 100, ("partial", 100, 0.3333)),  # crosses the left edge
            (-100, 6000, ("partial", 5000, 0.8195)),  # holds the whole element
            (5001, 5200, None),
            (-50, 0, None),
        ],
    )
    def test_containment_is_contained_partial_with_its_fraction_or_none(self, start, end, expected):
        assert cargo.containment(start, end, 1, 5000) == expected

    def test_a_distance_is_the_bases_of_the_element_before_and_after_and_signed(self):
        element = cargo.StarshipElement("E", "input_record", RECORD, 5000, None)
        assert cargo.edge_distances(451, 3294, element) == {"distance_to_element_start_bp": 450, "distance_to_element_end_bp": 1706}
        assert cargo.edge_distances(1, 5000, element) == {"distance_to_element_start_bp": 0, "distance_to_element_end_bp": 0}
        assert cargo.edge_distances(4900, 5300, element) == {"distance_to_element_start_bp": 4899, "distance_to_element_end_bp": -300}  # reaches 300 bp past the end

    def test_the_place_against_a_captain_is_what_consolidation_says_of_a_bgc(self):
        """`captain_place` and `consolidator._placed_captains` are two spellings of one convention (CaptainProximity.bgc_side): they agree on random intervals and strands."""
        rng = random.Random(685)
        for _ in range(400):
            c_start = rng.randint(1, 900)
            c = {"gene_id": "C", "contig": "k", "start": c_start, "end": c_start + rng.randint(0, 200), "strand": rng.choice((1, -1))}
            start = rng.randint(1, 1100)
            end = start + rng.randint(0, 150)
            (placed,) = _placed_captains("k", start, end, [StarfishCaptain.model_validate({
                **captain_call("C").model_dump(), "contig": "k", "start": c["start"], "end": c["end"], "strand": c["strand"], "neighbourhood_start": 1, "neighbourhood_end": 2000})])
            key, _captain, side = placed
            mine = cargo.captain_place(start, end, c)
            assert (mine["distance_bp"], mine["side"]) == (key[0], side), (start, end, c)

    def test_every_captain_is_listed_in_coordinate_order_and_none_is_the_captain(self):
        a, b = captain("A", 3000, 3300, -1), captain("B", 100, 400, 1)
        found = cargo.captain_positions(1000, 1200, 1, [a, b], RECORD)
        assert [p["captain_gene"] for p in found] == ["B", "A"]
        assert found[0] | {} == {**found[0], "distance_bp": 599, "side": "3prime", "record_side": "right", "strand_relation": "same"}
        assert (found[1]["distance_bp"], found[1]["side"], found[1]["record_side"], found[1]["strand_relation"]) == (1799, "3prime", "left", "opposite")
        assert cargo.captain_positions(1000, 1200, 0, [a], RECORD)[0]["strand_relation"] == "undetermined"  # a strand that is not recorded is never forward
        assert cargo.captain_positions(1000, 1200, None, [a], RECORD)[0]["strand_relation"] is None  # a BGC has no strand
        assert cargo.captain_positions(1000, 1200, 1, [a], "elsewhere") == []


# --------------------------------------------------------------------------- the element


class TestTheElement:
    def test_a_step_0_input_is_the_element_with_the_identity_the_starbase_comment_gives(self, step0_tree):
        sample, sha = step0_tree
        reading = cargo.read_input_element(sample, {"input_from_step": "gene_prediction", "gene_prediction_report_sha256": sha}, [])
        element = reading.element
        assert reading.kind == "step_0" and reading.why_not is None and element is not None
        assert (element.element_id, element.id_source, element.family, element.navis) == (RECORD, "starbase_accession", "Prometheus", "Prometheus")
        assert element.haplotype is None  # Starbase's "not recorded" is no value
        assert (element.start, element.end, element.length_bp, element.boundary_rows, element.boundary_row_equals_record) == (1, LENGTH, LENGTH, 1, True)
        q = element.qualifiers()
        assert q["boundary_basis"] == "input_record_ends" and "no boundary" in q["element_basis"] and "OQ-004" in q["element_basis"]
        # which is which: the analysed sequence is the record, the assembly the Starship was cut from is the comment's Host-Assembly
        assert (q["assembly_accession"], q["assembly_accession_basis"]) == (RECORD, "input_record")
        assert (q["host_assembly"], q["host_assembly_basis"], q["host_assembly_is_insdc"]) == ("GCF_001890105.1", "starbase_comment", True)
        assert reading.captains_from == "step0" and [c["gene_id"] for c in reading.captains] == ["GC"] and reading.cache_inputs["gene_prediction_report_sha256"] == sha
        assert reading.inputs == (step_reports.GENE_PREDICTION_REPORT.as_posix(), step_reports.BGC_MINING_GENBANK.as_posix())

    @pytest.mark.layout2
    def test_a_layout_2_tree_is_read_where_its_step_folders_are(self, tmp_path):
        """T623: a fresh run writes layout 2 (`b_step0_gene_prediction/`, `c_step1_bgc_mining/`); the element is read where the tree has its files."""
        from funsuite_bgc_np.results_layout import write_path

        sample = tmp_path / "S"
        report = write_path(sample, step_reports.GENE_PREDICTION_REPORT)
        genbank = write_path(sample, step_reports.BGC_MINING_GENBANK)
        report.parent.mkdir(parents=True)
        genbank.parent.mkdir(parents=True)
        report.write_text(json.dumps({"input": {"record_id": RECORD, "length_bp": LENGTH, "sequence_sha256": "ab" * 32}, "starfish_captains": [captain()]}), encoding="utf-8")
        SeqIO.write([SeqRecord(Seq("N" * 120), id=RECORD, name="X", description="t", annotations={"molecule_type": "DNA", "structured_comment": {"Starbase-Data": dict(COMMENT)}})], str(genbank), "genbank")
        assert report.parent.name == "b_step0_gene_prediction" and genbank.parent.name == "c_step1_bgc_mining"
        reading = cargo.read_input_element(sample, {"input_from_step": "gene_prediction", "gene_prediction_report_sha256": hashlib.sha256(report.read_bytes()).hexdigest()})
        assert reading.element is not None and (reading.element.family, reading.element.length_bp) == ("Prometheus", LENGTH)
        assert reading.inputs == ("b_step0_gene_prediction/gene_prediction.json", "c_step1_bgc_mining/bgc_mining.gbk")

    def test_without_a_starbase_comment_the_record_is_the_identity_and_nothing_is_invented(self, tmp_path):
        sample, sha = write_tree(tmp_path, comment=None)
        element = cargo.read_input_element(sample, {"input_from_step": "gene_prediction", "gene_prediction_report_sha256": sha}).element
        assert element is not None and (element.element_id, element.id_source, element.family) == (RECORD, "input_record", None)
        q = element.qualifiers()
        assert (q["element_family_source"], q["host_assembly"], q["host_assembly_basis"], q["host_assembly_is_insdc"]) == ("not_recorded", None, "not_recorded", None)

    def test_a_host_that_is_no_ncbi_assembly_is_kept_as_recorded_and_said(self, tmp_path):
        sample, sha = write_tree(tmp_path, comment={**COMMENT, "Host-Assembly": "Pzon1_AssemblyScaffolds"})
        element = cargo.read_input_element(sample, {"input_from_step": "gene_prediction", "gene_prediction_report_sha256": sha}).element
        assert element is not None and (element.host_assembly, element.host_assembly_is_insdc) == ("Pzon1_AssemblyScaffolds", False)

    @pytest.mark.parametrize("meta", [None, {}, {"input_from_step": None}, {"input_from_step": "bgc_mining"}, {"starfish_from_step": "gene_prediction"}])
    def test_a_genome_input_has_no_element_and_the_reason_is_the_one_sentence(self, step0_tree, meta):
        sample, _sha = step0_tree
        reading = cargo.read_input_element(sample, meta, [])
        assert (reading.kind, reading.element, reading.why_not) == ("genome", None, cargo.GENOME_NOT_ASSESSABLE)
        assert "delimits no Starship element on a single genome" in cargo.GENOME_NOT_ASSESSABLE and "empty insertion sites in other genomes" in cargo.GENOME_NOT_ASSESSABLE
        assert reading.inputs == () and not reading.cache_inputs  # a genome input reads no file of the tree

    def test_a_step_0_input_whose_report_cannot_be_trusted_gives_no_element_and_says_why(self, tmp_path, step0_tree):
        sample, sha = step0_tree
        meta = {"input_from_step": "gene_prediction", "gene_prediction_report_sha256": sha}
        assert "not the one BGC Mining read" in cargo.read_input_element(sample, {**meta, "gene_prediction_report_sha256": "0" * 64}).why_not
        assert "results tree was not given" in cargo.read_input_element(None, meta).why_not
        (sample / step_reports.GENE_PREDICTION_REPORT).write_text("{not json", encoding="utf-8")
        assert "cannot be read for the input record" in cargo.read_input_element(sample, {"input_from_step": "gene_prediction"}).why_not
        (sample / step_reports.GENE_PREDICTION_REPORT).unlink()
        assert "is not in the results tree" in cargo.read_input_element(sample, meta).why_not

    def test_a_captain_with_no_span_is_a_reason_and_never_a_crash(self, tmp_path):
        sample, sha = write_tree(tmp_path, captains=({"gene_id": "X", "gene_origin": "existing"},))
        reading = cargo.read_input_element(sample, {"input_from_step": "gene_prediction", "gene_prediction_report_sha256": sha})
        assert reading.element is None and "no readable span" in reading.why_not

    def test_step_0s_own_captains_are_preferred_and_bgc_minings_are_the_fallback(self, tmp_path):
        mined = [captain("MINED")]
        own_sample, own_sha = write_tree(tmp_path / "own", captains=(captain("OWN"),))
        none_sample, none_sha = write_tree(tmp_path / "none", captains=())
        (none_sample / step_reports.GENE_PREDICTION_REPORT).write_text(json.dumps({"input": {"record_id": RECORD, "length_bp": LENGTH}}), encoding="utf-8")
        own = cargo.read_input_element(own_sample, {"input_from_step": "gene_prediction"}, mined)
        fallback = cargo.read_input_element(none_sample, {"input_from_step": "gene_prediction"}, mined)
        assert (own.captains_from, [c["gene_id"] for c in own.captains]) == ("step0", ["OWN"])
        assert (fallback.captains_from, [c["gene_id"] for c in fallback.captains]) == ("bgc_mining", ["MINED"])


# --------------------------------------------------------------------------- the rows


class TestTheRows:
    def test_every_gene_that_is_not_machinery_has_one_e5_row_with_the_element_the_anchor_and_the_distances(self, step0_tree):
        sample, sha = step0_tree
        report = make_report(sha)
        reading = read_context(report, proteins_for(report), sample)
        found = cargo_of(reading)
        assert sorted(found) == ["C1", "C2", "C3", "D1", "D2", "L1"]
        for tag, row in found.items():
            assert (row["level_hint"], row["evidence_class"], row["method"], row["tool"]) == ("E5", "genomic_context", cargo.GENE_METHOD, "funsuite")
            assert row["feature_id"] == f"cargo:{RECORD}:{tag}" and row["feature_label"] == f"position in Starship element {RECORD} (Prometheus)"
            q = row["qualifiers"]
            assert (q["element_id"], q["element_family"], q["assembly_accession"], q["assembly_accession_basis"], q["host_assembly"]) == (RECORD, "Prometheus", RECORD, "input_record", "GCF_001890105.1")
            assert (q["element_start"], q["element_end"], q["boundary_basis"], q["machinery"]) == (1, LENGTH, "input_record_ends", False)
            g = GENES[tag]
            assert (q["gene_start"], q["gene_end"], q["gene_strand"]) == (g["start"], g["end"], g["strand"])
            assert (q["distance_to_element_start_bp"], q["distance_to_element_end_bp"]) == (g["start"] - 1, LENGTH - g["end"])
            assert q["locus_tags"] == [tag] and q["rule_version"] == "1" and q["captains_from"] == "step0" and q["captain_families"] == ["prometheusFam"]
        # the gene's place against the one captain (GC, 100-900, +)
        right, left = found["C1"]["qualifiers"]["captain_positions"], found["L1"]["qualifiers"]["captain_positions"]
        assert [(p["captain_gene"], p["distance_bp"], p["side"], p["record_side"], p["strand_relation"]) for p in right] == [("GC", 699, "3prime", "right", "same")]
        assert [(p["distance_bp"], p["side"], p["record_side"], p["strand_relation"]) for p in left] == [(49, "5prime", "left", "opposite")]

    def test_machinery_genes_get_no_cargo_row_and_the_summary_says_which_were_left_out_and_why(self, step0_tree):
        sample, sha = step0_tree
        report = make_report(sha)
        reading = read_context(report, proteins_for(report), sample)
        found = cargo_of(reading)
        for tag in ("GC", "GF", "GO", "GB", "GP"):
            assert tag not in found, tag
        summary = reading.summary["starship_cargo"]
        assert summary["status"] == "ingested" and summary["cargo_genes"] == 6
        assert summary["machinery_genes_left_out"] == {
            "captain_call": ["GC"], "captain_family_domain": ["GP"], "family_component": ["GB", "GF"], "other_model_on_family_locus": ["GO"],
        }
        # GB has family evidence below the coverage floor: no machinery row (no role) and no cargo row either; GO overlaps a family locus
        assert summary["machinery_evidence_without_a_machinery_row"] == ["GB", "GO"]
        machinery = {row["qualifiers"]["locus_tags"][0] for row in rows(reading, "starship_captain") + rows(reading, "starship_family_gene")}
        assert machinery and not machinery & set(found), "a gene with a machinery row never has a cargo row"

    def test_a_bgc_that_lies_in_the_element_is_contained_with_the_element_and_the_distances(self, step0_tree):
        sample, sha = step0_tree
        report = make_report(sha)
        (row,) = rows(read_context(report, proteins_for(report), sample), "starship_cargo_bgc")
        assert (row["bgc_id"], row["level_hint"], row["evidence_class"], row["method"], row["feature_id"]) == ("BGC_001", "E5", "genomic_context", cargo.BGC_METHOD, f"cargo:{RECORD}")
        q = row["qualifiers"]
        assert (q["containment"], q["overlap_fraction"], q["overlap_bp"], q["whole_sequence"]) == ("contained", 1.0, 901, False)
        assert (q["bgc_start"], q["bgc_end"], q["bgc_extent_basis"]) == (1600, 2500, "envelope")
        assert (q["distance_to_element_start_bp"], q["distance_to_element_end_bp"]) == (1599, 2500)
        assert (q["element_id"], q["element_family"], q["assembly_accession"]) == (RECORD, "Prometheus", RECORD)
        (place,) = q["captain_positions"]
        assert (place["captain_gene"], place["distance_bp"], place["side"], place["strand_relation"]) == ("GC", 699, "3prime", None)

    def test_a_bgc_that_crosses_an_edge_is_partial_with_the_overlapping_fraction_and_never_rounded_to_inside(self, step0_tree):
        sample, sha = step0_tree
        report = make_report(sha, bgcs=[bgc("BGC_002", 4900, 5300, [GENES["C3"]])])
        (row,) = rows(read_context(report, proteins_for(report), sample), "starship_cargo_bgc")
        q = row["qualifiers"]
        assert (q["containment"], q["overlap_bp"], q["overlap_fraction"]) == ("partial", 101, 0.2519)
        assert (q["distance_to_element_start_bp"], q["distance_to_element_end_bp"]) == (4899, -300)

    def test_the_whole_sequence_bgc_of_a_step_0_run_has_its_row_marked_and_is_contained(self, step0_tree):
        sample, sha = step0_tree
        whole = {"rule_version": "1", "reason": "no BGC Mining tool called a BGC", "input_from_step": "gene_prediction", "start": 1, "end": LENGTH, "gene_count": 3}
        report = make_report(sha, bgcs=[bgc("BGC_001", 1, LENGTH, [GENES[t] for t in ("C1", "C2", "C3")], whole_sequence=whole)])
        (row,) = rows(read_context(report, proteins_for(report), sample), "starship_cargo_bgc")
        q = row["qualifiers"]
        assert (q["whole_sequence"], q["containment"], q["overlap_fraction"]) == (True, "contained", 1.0)
        assert (q["distance_to_element_start_bp"], q["distance_to_element_end_bp"]) == (0, 0)

    def test_a_bgc_on_another_record_has_no_row_and_the_summary_names_it(self, step0_tree):
        sample, sha = step0_tree
        report = make_report(sha, bgcs=[bgc("BGC_001", 1600, 2500, [GENES["C1"]]), bgc("BGC_X", 1, 100, [], scaffold="elsewhere")])
        reading = read_context(report, proteins_for(report), sample)
        assert [r["bgc_id"] for r in rows(reading, "starship_cargo_bgc")] == ["BGC_001"] and reading.summary["starship_cargo"]["bgcs_off_the_element"] == ["BGC_X"]

    def test_a_gene_on_another_record_has_no_row_and_the_summary_names_it(self, step0_tree):
        sample, sha = step0_tree
        report = make_report(sha, bgcs=[bgc("BGC_001", 1600, 2500, [GENES["C1"]])])
        moved = next(g for g in report.genes_outside_bgcs if g.locus_tag == "C3")
        moved.scaffold = "elsewhere"
        reading = read_context(report, proteins_for(report), sample)
        assert "C3" not in cargo_of(reading) and reading.summary["starship_cargo"]["genes_off_the_input_record"] == ["C3"]

    def test_two_loci_that_carry_one_protein_each_have_their_own_row_and_position(self, step0_tree):
        """A row belongs to a protein, so it names its locus in `locus_tags`: D1 and D2 share a sequence key and must not share a position."""
        sample, sha = step0_tree
        report = make_report(sha)
        proteins = proteins_for(report)
        assert proteins["dup"].locus_tags == ("D1", "D2")
        found = cargo_of(read_context(report, proteins, sample))
        assert found["D1"]["feature_id"] != found["D2"]["feature_id"]
        assert [(found[t]["qualifiers"]["gene_start"], found[t]["qualifiers"]["gene_strand"]) for t in ("D1", "D2")] == [(3100, 1), (3300, -1)]

    def test_a_gene_whose_strand_is_not_recorded_has_no_strand_and_no_relation_to_a_captain(self, step0_tree):
        sample, sha = step0_tree
        report = make_report(sha)
        next(g for g in report.genes_outside_bgcs if g.locus_tag == "C3").strand = 0
        q = cargo_of(read_context(report, proteins_for(report), sample))["C3"]["qualifiers"]
        assert q["gene_strand"] is None and q["captain_positions"][0]["strand_relation"] == "undetermined"

    def test_a_report_that_records_no_outside_genes_gives_rows_to_the_genes_of_the_bgcs_and_says_so(self, step0_tree):
        sample, sha = step0_tree
        report = make_report(sha, outside=False)
        reading = read_context(report, proteins_for(report), sample)
        assert sorted(cargo_of(reading)) == ["C1", "C2"] and "predates T614" in reading.summary["starship_cargo"]["genes_outside_bgcs"]

    def test_a_genome_input_writes_no_row_and_the_summary_says_why_without_a_warning(self, step0_tree):
        sample, _sha = step0_tree
        report = make_report(None, step0=False)
        reading = read_context(report, proteins_for(report), sample)
        assert rows(reading, "starship_cargo_position") == [] and rows(reading, "starship_cargo_bgc") == []
        summary = reading.summary["starship_cargo"]
        assert (summary["status"], summary["input"], summary["why"]) == ("not_assessable", "genome", cargo.GENOME_NOT_ASSESSABLE)
        assert not any("starship_cargo" in note for note in reading.notes), "a genome input is a property of the input, not a problem of the run"
        assert reading.parameters == {} and reading.inputs == ()

    def test_a_step_0_input_whose_report_is_missing_writes_no_row_and_warns(self, tmp_path):
        sample, sha = write_tree(tmp_path)
        (sample / step_reports.GENE_PREDICTION_REPORT).unlink()
        report = make_report(sha)
        reading = read_context(report, proteins_for(report), sample)
        assert rows(reading, "starship_cargo_position") == [] and reading.summary["starship_cargo"]["status"] == "not_assessable"
        assert any(note.startswith("starship_cargo: Gene Prediction's report") for note in reading.notes)

    def test_the_levels_and_the_vocabulary_agree(self):
        assert LEVELS["starship_cargo_position"] == LEVELS["starship_cargo_bgc"] == "E5"
        for name in ("starship_cargo_position", "starship_cargo_bgc"):
            entry = vocabulary().feature_types[name]
            assert [(e.annotator, e.evidence_class) for e in entry.emitters] == [("context_ingest", "genomic_context")]
        assert cargo.GENE_METHOD != cargo.BGC_METHOD and cargo.GENE_METHOD.startswith("funsuite-heuristic:") and cargo.BGC_METHOD.startswith("funsuite-heuristic:")


# --------------------------------------------------------------------------- what a position may not say


def source_text(*roots: Path, suffixes: tuple[str, ...]) -> dict[Path, str]:
    return {p: p.read_text(encoding="utf-8") for root in roots for p in sorted(root.rglob("*")) if p.is_file() and p.suffix in suffixes and "node_modules" not in p.parts and "tests" not in p.parts}


class TestWhatAPositionMayNotSay:
    def test_no_string_a_cargo_row_or_the_module_writes_holds_a_forbidden_phrase(self, step0_tree):
        """Single-sample run: the three phrases of the review (effector_review.md §9.2) are never written. The scan covers every qualifier and label of every row, the summary,
        the module's constants and the notes."""
        sample, sha = step0_tree
        report = make_report(sha)
        reading = read_context(report, proteins_for(report), sample)
        generated = list(strings([rows(reading, "starship_cargo_position"), rows(reading, "starship_cargo_bgc"), reading.summary["starship_cargo"], reading.notes]))
        generated += [v for name, v in vars(cargo).items() if isinstance(v, str) and name.isupper()]
        assert len(generated) > 100
        for text in generated:
            for phrase in FORBIDDEN:
                assert phrase not in text.lower(), (phrase, text)

    def test_no_source_file_of_the_package_or_the_web_writes_a_forbidden_phrase(self):
        """A guard for the cards that follow (T686 reconciliation, T687 the web): the phrases are never in the code, the resources or the web strings."""
        files = source_text(REPO_ROOT / "src", REPO_ROOT / "web" / "src", suffixes=(".py", ".yaml", ".yml", ".ts", ".tsx", ".json"))
        assert len(files) > 200
        for path, text in files.items():
            lowered = text.lower()
            for phrase in FORBIDDEN:
                assert phrase not in lowered, f"{path.relative_to(REPO_ROOT)} writes {phrase!r}"

    def test_the_limits_say_it_is_a_position_and_that_it_changes_no_role_and_no_level(self):
        assert "a position only" in cargo.POSITION_POLICY and "no role and no level" in cargo.POSITION_POLICY
        res = rc.load_resources()
        assert {"starship_cargo_position", "starship_cargo_bgc"} <= set(res.policies["never_informs_level"]["feature_types"])
        class_map = (REPO_ROOT / "src" / "funsuite_bgc_np" / "resources" / "annotation_class_map.yaml").read_text(encoding="utf-8")
        assert "starship_cargo" not in class_map, "a class of the class map names a cargo row: it could give a role"


# --------------------------------------------------------------------------- the run: no role, no level, a cache that follows the element


def gene_state(report: BgcAnnotateReport) -> dict[str, dict[str, Any]]:
    """Everything reconciliation decides about a gene, but the ids of the rows it lists (a cargo row is listed as evidence and decides nothing) and the virulence block (T686), which RECORDS the
    position beside the decisions and is the one field the rows are meant to change."""
    keep = {"evidence_ids", "predicted_product_evidence_ids", "virulence"}
    return {g.locus_tag: {k: v for k, v in g.model_dump(mode="json").items() if k not in keep} for g in report.genes}


def bgc_state(report: BgcAnnotateReport) -> dict[str, dict[str, Any]]:
    return {b.bgc_id: {k: v for k, v in b.model_dump(mode="json").items() if k not in ("evidence_ids", "context_rows", "starship_cargo")} for b in report.bgcs}


class TestEndToEnd:
    @pytest.fixture
    def tree(self, tmp_path):
        """A results tree a runner can read: the fixture's report and a GenBank of its genes (translations, the `Starbase-Data` comment) at layout 1."""
        sample, sha = write_tree(tmp_path, captains=(captain(),))
        report = make_report(sha)
        proteins = proteins_for(report)
        by_tag = {tag: p.translation for p in proteins.values() for tag in p.locus_tags}
        record = next(SeqIO.parse(str(sample / step_reports.BGC_MINING_GENBANK), "genbank"))
        from Bio.SeqFeature import FeatureLocation, SeqFeature

        record.seq = Seq("N" * LENGTH)
        for tag, sequence in by_tag.items():
            g = GENES[tag]
            record.features.append(SeqFeature(FeatureLocation(g["start"] - 1, g["end"], strand=g["strand"]), type="CDS", qualifiers={"locus_tag": [tag], "translation": [sequence]}))
        SeqIO.write([record], str(sample / step_reports.BGC_MINING_GENBANK), "genbank")
        (sample / step_reports.BGC_MINING_REPORT).write_text(report.model_dump_json(), encoding="utf-8")
        return sample

    def annotate(self, sample: Path) -> BgcAnnotateReport:
        scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
        return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [ContextIngest()], cpus=2)

    def table(self, sample: Path, bgc: bool = False) -> list[dict[str, Any]]:
        import csv

        with open(sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR, bgc=bgc), encoding="utf-8", newline="") as handle:
            found = list(csv.DictReader(handle, delimiter="\t"))
        for row in found:
            row["qualifiers"] = json.loads(row["qualifiers"])
        return found

    def test_the_rows_reach_the_evidence_tables_valid_and_at_e5(self, tree):
        report = self.annotate(tree)
        assert next(r for r in report.tool_runs if r.annotator == ANNOTATOR).status == "done"
        every = [r for r in self.table(tree) if r["feature_type"] == "starship_cargo_position"]
        # a row belongs to a protein and is listed at every locus that carries it (spec §1.5): D1 and D2 carry one protein, so the table lists both of their rows at both loci,
        # and a reader takes a gene's own row by `locus_tags` (docs/bgc_annotate.md §32.8)
        assert len(every) == 8 and sorted(r["locus_tag"] for r in every) == ["C1", "C2", "C3", "D1", "D1", "D2", "D2", "L1"]
        genes = [r for r in every if r["locus_tag"] in r["qualifiers"]["locus_tags"]]
        assert sorted(r["locus_tag"] for r in genes) == ["C1", "C2", "C3", "D1", "D2", "L1"]
        assert {r["level_hint"] for r in genes} == {"E5"} and all(r["bgc_ids"] == ("BGC_001" if r["locus_tag"] in IN_BGC else "") for r in genes)
        assert {r["qualifiers"]["gene_start"] for r in genes if r["locus_tag"] in ("D1", "D2")} == {3100, 3300}
        (bgc_row,) = [r for r in self.table(tree, bgc=True) if r["feature_type"] == "starship_cargo_bgc"]
        assert bgc_row["qualifiers"]["containment"] == "contained" and bgc_row["level_hint"] == "E5"
        summary = report.metadata["annotator_summaries"][ANNOTATOR]
        assert summary["sources"]["starship_cargo"]["cargo_genes"] == 6 and summary["rows_by_feature_type"]["starship_cargo_position"]["genes"] == 6
        assert summary["rows_by_feature_type"]["starship_cargo_bgc"]["bgcs"] == 1

    def test_adding_the_rows_changes_no_role_no_level_no_class_no_flag_and_no_conflict_of_any_gene(self, tree, monkeypatch):
        """The contract of decision 79 (D1): cargo position is not a reason of any decision. Same tree, once with the rows and once with the reader leaving them out."""
        with_rows = self.annotate(tree)
        assert any(r["feature_type"] == "starship_cargo_position" for r in self.table(tree))
        # a gene's decision lists the rows it rests on, and a cargo row rests nothing (docs/bgc_annotate.md §32.8): no gene lists one; a BGC's rows are all in its `context_rows`
        gene_cargo_ids = {r["evidence_id"] for r in self.table(tree) if r["feature_type"] == "starship_cargo_position"}
        assert len(gene_cargo_ids) == 6 and not gene_cargo_ids & {i for g in with_rows.genes for i in g.evidence_ids}
        (summary,) = with_rows.bgcs
        assert [row.feature_type for row in summary.context_rows.values()].count("starship_cargo_bgc") == 1
        monkeypatch.setattr(_Reader, "starship_cargo", lambda self: {"status": "not_assessable", "input": "genome", "why": "test"})
        import shutil

        shutil.rmtree(tree / "bgc_annotate")
        without = self.annotate(tree)
        assert not any(r["feature_type"] == "starship_cargo_position" for r in self.table(tree))
        assert gene_state(with_rows) == gene_state(without)
        # the BGC summaries, but for the ids of the rows and the rows themselves
        assert bgc_state(with_rows) == bgc_state(without)
        assert {g.role for g in with_rows.genes} >= {"starship_machinery", "unknown"}
        # T686: the position IS recorded beside the decisions, as a position only (no virulence annotator ran here, so the axis is not assessed), and only with the rows
        blocks = {g.locus_tag: g.virulence for g in with_rows.genes if g.virulence is not None}
        assert sorted(blocks) == ["C1", "C2", "C3", "D1", "D2", "L1"] and all(b.association is None and b.evidence_kinds == ["cargo_position"] for b in blocks.values())
        assert all(g.virulence is None for g in without.genes)
        assert with_rows.bgcs[0].starship_cargo is not None and with_rows.bgcs[0].starship_cargo.containment == "contained" and without.bgcs[0].starship_cargo is None
        # and no decision's text cites a cargo row
        decisions = json.dumps([[g.role, g.summary, [c.model_dump(mode="json") for c in g.conflicts], [f.model_dump(mode="json") for f in g.flags]] for g in with_rows.genes])
        assert "cargo" not in decisions.lower()

    def test_the_cache_follows_the_element_a_new_report_of_step_0_is_read_again(self, tree):
        first = self.annotate(tree)
        second = self.annotate(tree)  # nothing changed: the cache serves it
        assert gene_state(first) == gene_state(second) and INGEST_VERSION == "5"
        rows_before = [r["qualifiers"]["element_length_bp"] for r in self.table(tree) if r["feature_type"] == "starship_cargo_position"]
        assert set(rows_before) == {LENGTH}
        # Gene Prediction's report changes (a longer record): the consolidated report is byte-identical, yet the rows must follow
        path = tree / step_reports.GENE_PREDICTION_REPORT
        data = json.loads(path.read_text(encoding="utf-8"))
        data["input"]["length_bp"] = LENGTH + 700
        path.write_text(json.dumps(data), encoding="utf-8")
        meta = json.loads((tree / step_reports.BGC_MINING_REPORT).read_text(encoding="utf-8"))
        meta["metadata"]["gene_prediction_report_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()  # BGC Mining read this report
        (tree / step_reports.BGC_MINING_REPORT).write_text(json.dumps(meta), encoding="utf-8")
        self.annotate(tree)
        assert {r["qualifiers"]["element_length_bp"] for r in self.table(tree) if r["feature_type"] == "starship_cargo_position"} == {LENGTH + 700}

    def test_a_changed_starbase_comment_is_read_again(self, tree):
        self.annotate(tree)
        assert {r["qualifiers"]["element_family"] for r in self.table(tree) if r["feature_type"] == "starship_cargo_position"} == {"Prometheus"}
        record = next(SeqIO.parse(str(tree / step_reports.BGC_MINING_GENBANK), "genbank"))
        record.annotations["structured_comment"] = {"Starbase-Data": {**COMMENT, "Family": "Tardis"}}
        SeqIO.write([record], str(tree / step_reports.BGC_MINING_GENBANK), "genbank")
        self.annotate(tree)
        assert {r["qualifiers"]["element_family"] for r in self.table(tree) if r["feature_type"] == "starship_cargo_position"} == {"Tardis"}

    def test_the_tool_run_names_the_files_it_read(self, tree):
        report = self.annotate(tree)
        run = next(r for r in report.tool_runs if r.annotator == ANNOTATOR)
        assert step_reports.GENE_PREDICTION_REPORT.as_posix() in run.inputs and step_reports.BGC_MINING_GENBANK.as_posix() in run.inputs


# --------------------------------------------------------------------------- the real consolidation of a Gene Prediction sample

from test_bgc_mining_from_gene_prediction import Step0, step_record_id  # noqa: E402
from test_whole_starship_bgc import OPTIONS, STEP_0, write_fbgm_call  # noqa: E402


class TestOnARealStep0Consolidation:
    pytestmark = pytest.mark.usefixtures("corefinder_stand_in")

    def consolidated(self, step, **kwargs):
        return consolidate_sample(sample_dir=step.sample_dir, assembly_path=step.genbank, input_from_step=kwargs.pop("input_from_step", STEP_0), **OPTIONS, **kwargs)

    def annotate(self, step) -> BgcAnnotateReport:
        scope = load_scope(step.sample_dir / step_reports.BGC_MINING_REPORT)
        return run_bgc_annotate(scope, step.sample_dir / step_reports.BGC_ANNOTATE_REPORT, [ContextIngest()], cpus=2)

    def rows(self, step, feature_type: str, bgc: bool = False) -> list[dict[str, str]]:
        import csv

        with open(step.sample_dir / step_reports.bgc_annotate_evidence_table(ANNOTATOR, bgc=bgc), encoding="utf-8", newline="") as handle:
            return [row for row in csv.DictReader(handle, delimiter="\t") if row["feature_type"] == feature_type]

    def test_a_detected_bgc_and_a_gene_outside_it_are_both_in_the_element(self, tmp_path):
        step = Step0(tmp_path)
        write_fbgm_call(step)
        self.consolidated(step, asked_tools=["fbgm"])
        report = self.annotate(step)
        record = step_record_id()
        genes = {r["locus_tag"]: json.loads(r["qualifiers"]) for r in self.rows(step, "starship_cargo_position")}
        assert sorted(genes) == [f"{record}_g00010", f"{record}_g00020"]
        assert all(q["element_id"] == record and q["assembly_accession"] == record and q["boundary_basis"] == "input_record_ends" for q in genes.values())
        (bgc_row,) = self.rows(step, "starship_cargo_bgc", bgc=True)
        q = json.loads(bgc_row["qualifiers"])
        assert (q["containment"], q["whole_sequence"], q["element_end"]) == ("contained", False, 3000)
        assert report.metadata["annotator_summaries"][ANNOTATOR]["sources"]["starship_cargo"]["status"] == "ingested"

    def test_the_whole_sequence_bgc_has_its_row_marked(self, tmp_path):
        step = Step0(tmp_path)
        self.consolidated(step, asked_tools=["antismash", "fbgm"])
        self.annotate(step)
        (row,) = self.rows(step, "starship_cargo_bgc", bgc=True)
        q = json.loads(row["qualifiers"])
        assert (q["whole_sequence"], q["containment"], q["distance_to_element_start_bp"], q["distance_to_element_end_bp"]) == (True, "contained", 0, 0)
        assert len(self.rows(step, "starship_cargo_position")) == 2

    def test_the_comment_of_the_input_names_the_element(self, tmp_path, monkeypatch):
        import test_bgc_mining_from_gene_prediction as kit

        write = kit.write_inputs

        def with_starbase_data(directory, genome, **kwargs):
            path = write(directory, genome, **kwargs)
            record = next(SeqIO.parse(str(path), "genbank"))
            record.annotations["structured_comment"] = {**record.annotations["structured_comment"], "Starbase-Data": {**COMMENT, "Accession": record.id}}
            SeqIO.write([record], str(path), "genbank")
            return path

        monkeypatch.setattr(kit, "write_inputs", with_starbase_data)
        step = Step0(tmp_path)
        self.consolidated(step)
        self.annotate(step)
        found = {json.loads(r["qualifiers"])["element_family"] for r in self.rows(step, "starship_cargo_position")}
        assert found == {"Prometheus"}
        (row,) = self.rows(step, "starship_cargo_bgc", bgc=True)
        q = json.loads(row["qualifiers"])
        assert (q["element_id"], q["element_id_source"], q["host_assembly"]) == (step_record_id(), "starbase_accession", "GCF_001890105.1")

    def test_a_genome_input_has_no_row_and_the_summary_says_why(self, tmp_path):
        step = Step0(tmp_path)
        write_fbgm_call(step)
        self.consolidated(step, asked_tools=["fbgm"], input_from_step=None)  # the same GenBank, read as a genome
        report = self.annotate(step)
        assert self.rows(step, "starship_cargo_position") == [] and self.rows(step, "starship_cargo_bgc", bgc=True) == []
        summary = report.metadata["annotator_summaries"][ANNOTATOR]["sources"]["starship_cargo"]
        assert (summary["status"], summary["why"]) == ("not_assessable", cargo.GENOME_NOT_ASSESSABLE)
        assert not [w for w in report.bgc_annotate_warnings if "starship_cargo" in w.message]
