"""BGC Annotate: cytochrome P450 clades, project groups, housekeeping classes and fusions (T278; ``docs/bgc_annotate.md``
§4.1, §5, §7, §8, §9 and §22).

The annotator ``p450`` reads the InterProScan run of the BGC proteins (made earlier in the same BGC Annotate run by
``interproscan_ingest``, decision 41) and, when they ran in the same step run, the rows of ``reference_homology``,
``eggnog_mapper``, ``localization`` and ``catalytic_integrity``. These tests check:

* the housekeeping classes (``resources/p450/housekeeping.yaml``): the KEGG orthologs looked up by name with their
  queries, the characterized references pinned by version, the BGC self-resistance copies of CYP51 with their PubMed
  ids, the gold set's negative controls (T264) among the references and the leakage rule;
* the PANTHER clades on a trimmed real InterProScan 6.0.3.0 run of eight BGC proteins of Af293 chromosome 6
  (``tests/fixtures/annotation/p450/``, README there): families only, as InterProScan 6.0.3.0 gives them, and the
  subfamilies filled in, with no code change, from the PANTHER matches of a real run with upstream's TreeGrafter fix;
  a subfamily is never inferred from a family;
* the housekeeping and secondary-metabolism split and the P450-reductase fusions, on the real rows and on rows built
  in the contract's shape for the cases the genome does not hold;
* the project groups: ids kept stable by the representative table when a protein is added, with MMseqs2's two
  processes stood in for (``FakeMmseqs``) in the unit tier and run for real in the integration test;
* the annotator through the runner (``tests/annotation_interproscan_testkit.py`` stands in for InterProScan's and
  SMIPS's processes; stand-in annotators hand over the real rows of the four annotators it reads), the cache, the
  failures, the MMseqs2 module and the wiring.
"""

from __future__ import annotations

import copy
import csv
import json
import re
import stat
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord
from annotation_interproscan_testkit import FakeInterProScan

from funsuite_bgc_np import mmseqs2 as mm
from funsuite_bgc_np import step_reports
from funsuite_bgc_np.annotation_contract import sequence_key
from funsuite_bgc_np.bgc_annotate import (
    ANNOTATORS,
    Annotator,
    AnnotatorDescription,
    ProteinInput,
    annotator_tools,
    default_annotator_names,
    load_scope,
    resolve_annotators,
    run_bgc_annotate,
)
from funsuite_bgc_np.bgc_annotate import p450
from funsuite_bgc_np.bgc_annotate.interproscan_ingest import InterProScanIngest
from funsuite_bgc_np.bgc_annotate.p450 import (
    ANNOTATOR,
    CYP_CLADE,
    CYP_FUSION,
    CYP_HOUSEKEEPING,
    CYP_PROJECT_GROUP,
    P450,
    ProjectGroupTable,
    candidate_basis,
    clade_rows,
    fusion_rows,
    group_definition,
    housekeeping_classes,
    housekeeping_facts,
    housekeeping_rows,
    read_run,
    thresholds,
)
from funsuite_bgc_np.consolidation.models import AnnotationEvidence, BgcAnnotateReport
from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS
from funsuite_bgc_np.interproscan import RUN_JSON, RUN_MANIFEST_SUFFIX

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "annotation" / "p450"
GOLD = REPO_ROOT / "tests" / "fixtures" / "annotation" / "gold"
HOUSEKEEPING = REPO_ROOT / "src" / "funsuite_bgc_np" / "resources" / "p450" / "housekeeping.yaml"
SAMPLE = "NC_007199.1"
#: The consolidated BGCs of the test tree: the fixture's eight proteins in the BGCs of the real tree they come from.
BGCS: dict[str, list[str]] = {
    "BGC_006": ["AFUA_6G08460"],
    "BGC_007": ["AFUA_6G09610", "AFUA_6G09630", "AFUA_6G09670", "AFUA_6G09730", "AFUA_6G09760"],
    "BGC_009": ["AFUA_6G13940", "AFUA_6G13945"],
}
P450S = ("AFUA_6G08460", "AFUA_6G09670", "AFUA_6G09730", "AFUA_6G09760", "AFUA_6G13940", "AFUA_6G13945")
NOT_P450 = ("AFUA_6G09610", "AFUA_6G09630")
#: What the real reference_homology rows say of each P450 at the P450 identity (spec P1) and the E1 coverage.
SM_CLUSTERS = {
    "AFUA_6G09670": ["FBGC00058"],
    "AFUA_6G09730": ["FBGC00058"],
    "AFUA_6G09760": ["BGC0002162", "FBGC00426"],
    "AFUA_6G13940": ["BGC0000129", "FBGC00001", "FBGC00195"],
    "AFUA_6G13945": ["BGC0000129", "FBGC00001", "FBGC00195"],
}


# --------------------------------------------------------------------------------------------------------------------
# Fixtures


def _proteins() -> dict[str, str]:
    return {record.id: str(record.seq) for record in SeqIO.parse(str(FIXTURE / "interproscan" / "proteins.fasta"), "fasta")}


def _key(tag: str) -> str:
    return sequence_key(_proteins()[tag])


ROWS: dict[str, dict[str, list[dict[str, Any]]]] = json.loads((FIXTURE / "rows.json").read_text(encoding="utf-8"))


def _tree(root: Path, bgcs: dict[str, list[str]] | None = None) -> Path:
    """A BGC Mining report and GenBank of ``bgcs`` (:data:`BGCS`) and no InterProScan run: ``interproscan_ingest`` makes
    it in the same BGC Annotate run. The genes sit at synthetic coordinates (the annotators find a protein by its key)."""
    sample = root / SAMPLE
    (sample / "consolidated").mkdir(parents=True, exist_ok=True)
    bgcs = bgcs or BGCS
    proteins = _proteins()
    tags = sorted({tag for members in bgcs.values() for tag in members})
    where: dict[str, tuple[int, int]] = {}
    features = []
    for number, tag in enumerate(tags):
        start = 100 * number
        where[tag] = (start + 1, start + 30)
        features.append(
            SeqFeature(FeatureLocation(start, start + 30, strand=1), type="CDS", qualifiers={"locus_tag": [tag], "translation": [proteins[tag]]})
        )
    record = SeqRecord(Seq("N" * (100 * len(tags) + 50)), id=SAMPLE, name=SAMPLE, description="test", features=features)
    record.annotations["molecule_type"] = "DNA"
    SeqIO.write([record], str(sample / step_reports.BGC_MINING_GENBANK), "genbank")
    report = {
        "sample_id": SAMPLE,
        "created_at": "2026-10-21T00:00:00Z",
        "bgcs": [
            {
                "consolidated_id": bgc_id,
                "scaffold": SAMPLE,
                "consensus_class": "NRPS",
                "consensus_tier": "Low",
                "max_start": min(where[tag][0] for tag in members),
                "max_end": max(where[tag][1] for tag in members),
                "genes": [{"locus_tag": tag, "start": where[tag][0], "end": where[tag][1], "strand": 1} for tag in members],
                "tool_predictions": [{"tool_name": "FunBGCeX", "original_id": "BGC1", "raw_class": "NRPS", "start": 1, "end": 2}],
                "mobilome": {},
            }
            for bgc_id, members in bgcs.items()
        ],
        "metadata": {"tool_runs": {}},
    }
    (sample / step_reports.BGC_MINING_REPORT).write_text(json.dumps(report), encoding="utf-8")
    return sample


def _json() -> dict[str, Any]:
    return json.loads((FIXTURE / "interproscan" / RUN_JSON).read_text(encoding="utf-8"))


def _fixed_json() -> dict[str, Any]:
    """The fixture's run with the PANTHER matches of the real run with upstream's TreeGrafter fix (cards T326, T343, T344)."""
    data = _json()
    fixed = json.loads((FIXTURE / "panther_treegrafter_fixed.json").read_text(encoding="utf-8"))["matches"]
    for result in data["results"]:
        (tag,) = [x["id"] for x in result["xref"]]
        if tag in fixed:
            result["matches"] = [m for m in result["matches"] if m["signature"]["signatureLibraryRelease"]["library"] != "PANTHER"] + fixed[tag]
    return data


def _fake_ips(data: dict[str, Any] | None = None) -> FakeInterProScan:
    return FakeInterProScan(FIXTURE / "interproscan", data=data, smips_table=None)


class FakeMmseqs:
    """MMseqs2's two processes stood in for: the identity of two sequences is what :meth:`similar` set (else 0), the
    coverages are 1. ``easy_cluster`` clusters greedily (longest first, then name), as a set cover would on such a graph;
    ``easy_search`` reports every target at the identity. ``calls`` records each call."""

    def __init__(self) -> None:
        self.pairs: dict[frozenset[str], float] = {}
        self.calls: list[tuple[str, int]] = []
        self.version = "18.8cc5c"

    def similar(self, a: str, b: str, identity: float) -> None:
        proteins = _proteins()
        self.pairs[frozenset({proteins[a], proteins[b]})] = identity

    def _identity(self, a: str, b: str) -> float:
        return 1.0 if a == b else self.pairs.get(frozenset({a, b}), 0.0)

    def easy_cluster(self, records, workdir, name, *, min_seq_id, coverage, threads, limit):
        self.calls.append(("cluster", len(records)))
        left = sorted(records, key=lambda r: (-len(r[1]), r[0]))
        pairs: list[tuple[str, str]] = []
        while left:
            rep = left.pop(0)
            members = [r for r in left if self._identity(rep[1], r[1]) >= min_seq_id]
            left = [r for r in left if r not in members]
            pairs.extend((rep[0], member[0]) for member in [rep, *members])
        return pairs, ["mmseqs", "easy-cluster", name]

    def easy_search(self, queries, targets, workdir, name, *, min_seq_id, coverage, threads, limit):
        self.calls.append(("search", len(queries)))
        hits = []
        for query, q_seq in queries:
            for target, t_seq in targets:
                identity = self._identity(q_seq, t_seq)
                if identity >= min_seq_id:
                    hits.append({"query": query, "target": target, "fident": identity, "alnlen": len(q_seq), "qcov": 1.0, "tcov": 1.0, "evalue": 0.0, "bits": 1000 * identity})
        return hits, ["mmseqs", "easy-search", name]


@pytest.fixture
def mmseqs(monkeypatch: pytest.MonkeyPatch) -> FakeMmseqs:
    fake = FakeMmseqs()
    monkeypatch.setattr(mm, "easy_cluster", fake.easy_cluster)
    monkeypatch.setattr(mm, "easy_search", fake.easy_search)
    monkeypatch.setattr(mm, "mmseqs2_version", lambda limit: fake.version)
    return fake


class _RowsStandIn(Annotator):
    """A stand-in for an annotator ``p450`` reads: it hands over that annotator's real rows of each protein, as its run
    on the real tree wrote them (``rows.json``)."""

    tool = "standin"

    def describe(self, context):
        return AnnotatorDescription(tool_version="1.0", version_source="live")

    def annotate(self, proteins, workdir, context):
        return {p.seq_key: copy.deepcopy(ROWS.get(p.locus_tags[0], {}).get(self.name, [])) for p in proteins}


STAND_INS = {
    name: type(f"StandIn_{name}", (_RowsStandIn,), {"name": name})
    for name in ("reference_homology", "eggnog_mapper", "localization", "catalytic_integrity")
}


@pytest.fixture
def registry():
    """The annotators of these runs: the real interproscan_ingest and p450, and stand-ins of the four p450 reads."""
    saved = dict(ANNOTATORS)
    ANNOTATORS.clear()
    ANNOTATORS.update({"interproscan_ingest": InterProScanIngest, ANNOTATOR: P450, **STAND_INS})
    yield ANNOTATORS
    ANNOTATORS.clear()
    ANNOTATORS.update(saved)


def _run(sample: Path, *, readers: tuple[str, ...] = tuple(STAND_INS), data: dict[str, Any] | None = None, maker: bool = True) -> BgcAnnotateReport:
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    annotators = [*([InterProScanIngest()] if maker else []), *(STAND_INS[name]() for name in readers), P450()]
    with _fake_ips(data).active():
        return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, annotators, cpus=2)


def _table(sample: Path) -> list[dict[str, Any]]:
    with open(sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR), encoding="utf-8", newline="") as handle:
        return [{**row, "qualifiers": json.loads(row["qualifiers"])} for row in csv.DictReader(handle, delimiter="\t")]


def _rows(sample: Path, locus_tag: str, feature_type: str | None = None) -> list[dict[str, Any]]:
    return [r for r in _table(sample) if r["locus_tag"] == locus_tag and (feature_type is None or r["feature_type"] == feature_type)]


def _summary(report: BgcAnnotateReport) -> dict[str, Any]:
    return report.metadata["annotator_summaries"][ANNOTATOR]


def _candidates_table(sample: Path) -> dict[str, dict[str, str]]:
    with open(sample / step_reports.BGC_ANNOTATE_TABLES_DIR / p450.CANDIDATE_TABLE, encoding="utf-8", newline="") as handle:
        return {row["locus_tag"]: row for row in csv.DictReader(handle, delimiter="\t")}


@pytest.fixture
def annotated(tmp_path: Path, registry, mmseqs) -> tuple[Path, BgcAnnotateReport]:
    sample = _tree(tmp_path)
    return sample, _run(sample)


def _scope() -> dict[str, ProteinInput]:
    proteins = _proteins()
    return {sequence_key(seq): ProteinInput(sequence_key(seq), seq, (tag,)) for tag, seq in proteins.items()}


def _reading(data: dict[str, Any] | None = None, tmp_path: Path | None = None) -> Any:
    run_dir = FIXTURE / "interproscan"
    if data is not None:
        assert tmp_path is not None
        run_dir = tmp_path / "run"
        run_dir.mkdir()
        (run_dir / RUN_JSON).write_text(json.dumps(data), encoding="utf-8")
    record = json.loads(next((FIXTURE / "interproscan").glob(f"*{RUN_MANIFEST_SUFFIX}")).read_text(encoding="utf-8"))
    return read_run(run_dir, record, _scope())


def _ref_hit(feature_id: str, identity: float, *, coverage: float = 0.95, experimental: bool = True, db: str | None = None, **qualifiers: Any) -> dict[str, Any]:
    """A ``ref_hit`` row in the shape ``reference_homology`` writes (spec §17.5)."""
    database, _, reference = feature_id.partition(":")
    return {
        "tool": "DIAMOND",
        "tool_version": "2.2.8",
        "method": "upstream:diamond@2.2.8",
        "db_name": db or database,
        "db_version": "2026_03",
        "feature_type": "ref_hit",
        "feature_id": feature_id,
        "feature_label": "a reference",
        "q_start": 1,
        "q_end": 500,
        "score": 900.0,
        "score_kind": "bitscore",
        "evalue": 0.0,
        "identity": identity,
        "q_coverage": coverage,
        "t_coverage": coverage,
        "evidence_class": "sequence_similarity",
        "level_hint": "E1",
        "qualifiers": {"accession": reference.split(":")[-1], "reference_id": reference, "experimental": experimental, "name": "a reference", **qualifiers},
    }


def _kegg_ko(ko: str) -> dict[str, Any]:
    return {
        "tool": "eggNOG-mapper",
        "tool_version": "3.0.0-beta6",
        "method": "upstream:eggnog-mapper@3.0.0-beta6",
        "db_name": "eggNOG",
        "db_version": "7.0.0",
        "feature_type": "kegg_ko",
        "feature_id": ko,
        "feature_label": None,
        "q_start": 1,
        "q_end": 500,
        "score": 1000.0,
        "score_kind": "bitscore",
        "evalue": 0.0,
        "identity": 1.0,
        "q_coverage": 1.0,
        "t_coverage": 1.0,
        "evidence_class": "orthology_transfer",
        "level_hint": "E3",
        "qualifiers": {"value": ko},
    }


# --------------------------------------------------------------------------------------------------------------------
# The housekeeping classes


class TestTheHousekeepingClasses:
    def test_two_classes_with_the_kegg_orthologs_found_by_name_and_their_queries(self):
        data = yaml.safe_load(HOUSEKEEPING.read_text(encoding="utf-8"))
        classes = housekeeping_classes()
        assert set(classes) == {"CYP51", "CYP61"}
        assert (classes["CYP51"].kegg_ortholog, classes["CYP61"].kegg_ortholog) == ("K05917", "K09831")
        assert (classes["CYP51"].ec, classes["CYP61"].ec) == ("1.14.14.154", "1.14.19.41")
        for name, entry in data["classes"].items():
            ortholog = entry["kegg_ortholog"]["id"]
            finds = [q for q in entry["kegg_queries"] if "/find/ko/" in q["query"]]
            links = [q for q in entry["kegg_queries"] if "/link/ko/ec:" in q["query"]]
            # looked up by name, the query and every answer line recorded; the EC link agrees
            assert finds and all(any(line.startswith(f"{ortholog}\t") for line in q["answer"]) for q in finds), name
            assert links and any(line.endswith(f"ko:{ortholog}") for line in links[0]["answer"]), name
            returned = {line.split("\t")[0].removeprefix("ec:").split("\t")[0] for q in finds for line in q["answer"]}
            returned |= {line.split("\t")[1].removeprefix("ko:") for line in links[0]["answer"]}
            assert returned == {ortholog} | {left["id"] for left in entry["kegg_left_out"]}, name  # every other one says why
            assert all(left["why"] for left in entry["kegg_left_out"])
        assert data["uniprot_release"] == "2026_03" and data["read_on"] == "2026-10-21"

    def test_the_references_are_pinned_reviewed_fungal_entries_with_a_role(self):
        data = yaml.safe_load(HOUSEKEEPING.read_text(encoding="utf-8"))
        for name, entry in data["classes"].items():
            assert entry["uniprot_query"] == f"(ec:{entry['ec']}) AND (reviewed:true) AND (taxonomy_id:4751)"
            assert entry["references"], name
            for ref in entry["references"]:
                assert re.fullmatch(r"[A-Z0-9]{6,10}", ref["accession"]) and ref["entry_version"] > 0 and ref["sequence_version"] > 0
                assert ref["role"] in data["roles"]
        assert len(data["classes"]["CYP51"]["references"]) == 21 and len(data["classes"]["CYP61"]["references"]) == 6

    def test_the_bgc_self_resistance_copies_of_cyp51_are_curated_and_cited(self):
        data = yaml.safe_load(HOUSEKEEPING.read_text(encoding="utf-8"))
        resistance = {r["accession"]: r["pubmed"] for c in data["classes"].values() for r in c["references"] if r["role"] == "bgc_self_resistance"}
        assert resistance == {"A0A0L1JEW4": ["33857369"], "P0DXV0": ["33857369"], "P0DXU9": ["39105744"]}
        assert set(data["pubmed_ids_resolved"]) == {"33857369", "39105744"}
        assert data["pubmed_ids_resolved"]["33857369"]["title"].startswith("Targeted Genome Mining Reveals the Biosynthetic Gene Clusters")
        assert all(r["role"] == "ergosterol" for r in data["classes"]["CYP61"]["references"])

    def test_the_gold_negative_controls_are_references_and_the_leakage_rule_leaves_others(self):
        """T264's negative controls CYP51 (cyp51B E9QY26, and Q4WNT5 its query returned) and CYP61 (erg5 Q4WK25) of Af293
        are references of their class; benchmark mode (spec §5 rule 5) leaves the gold proteins out of the reference
        databases, so each class keeps references that are not on the leakage list."""
        with open(GOLD / "gold_expected.tsv", encoding="utf-8", newline="") as handle:
            controls = {row["uniprot_accession"]: row["selection"] for row in csv.DictReader(handle, delimiter="\t") if row["control"] == "negative"}
        assert controls["E9QY26"].endswith("CYP51 (sterol 14-alpha demethylase)") and controls["Q4WK25"].endswith("CYP61 (C-22 sterol desaturase, ERG5)")
        classes = housekeeping_classes()
        assert {"E9QY26", "Q4WNT5"} <= set(classes["CYP51"].references) and "Q4WK25" in classes["CYP61"].references
        with open(GOLD / "leakage.tsv", encoding="utf-8", newline="") as handle:
            leaked = {row["uniprot_accession"] for row in csv.DictReader(handle, delimiter="\t") if row["uniprot_accession"]}
        assert {"E9QY26", "Q4WK25"} <= leaked
        for cls in classes.values():
            assert any(acc not in leaked and ref["role"] == "ergosterol" for acc, ref in cls.references.items()), cls.name

    def test_the_file_is_what_its_build_script_renders(self):
        from funsuite_bgc_np.resources.p450 import build_housekeeping

        text = HOUSEKEEPING.read_text(encoding="utf-8")
        assert text.startswith(build_housekeeping.HEADER)
        assert build_housekeeping.render(yaml.safe_load(text)) == text

    def test_the_thresholds_are_fixed_defaults(self):
        section = TOOL_DEFAULTS["bgc_annotate"]
        assert "bgc_annotate" in FIXED_SECTIONS
        assert section["p450_reference_min_identity"] == 0.70  # spec P1's P450 identity
        assert section["p450_reference_min_coverage"] == section["ref_hit_e1_min_coverage"] == 0.80
        assert section["p450_project_group_identities"] == [0.40, 0.55] and section["p450_project_group_min_coverage"] == 0.80
        assert thresholds()["project_group_identities"] == [0.4, 0.55]


# --------------------------------------------------------------------------------------------------------------------
# Candidates and PANTHER clades


class TestTheCladesOfTheRealRun:
    def test_the_candidates_are_the_six_p450s(self):
        reading = _reading()
        by_tag = {tag: reading.candidates.get(_key(tag)) for tag in _proteins()}
        assert {tag for tag, c in by_tag.items() if c} == set(P450S)
        assert by_tag["AFUA_6G08460"].candidate_by == ["PRINTS:PR00385", "Pfam:PF00067"]
        assert by_tag["AFUA_6G09730"].candidate_by == ["Pfam:PF00067"]
        assert reading.panther_release == "19.0" and reading.version == "6.0.3.0"

    def test_interproscan_6_0_3_0_gives_families_only_and_each_row_says_why(self):
        reading = _reading()
        families = {
            "AFUA_6G08460": "PTHR24287",
            "AFUA_6G09670": "PTHR24303",
            "AFUA_6G09730": "PTHR46206",
            "AFUA_6G09760": "PTHR24305",
            "AFUA_6G13940": "PTHR46206",
            "AFUA_6G13945": "PTHR46206",
        }
        for tag, family in families.items():
            (row,) = clade_rows(reading.candidates[_key(tag)], reading)
            q = row["qualifiers"]
            assert row["feature_type"] == CYP_CLADE and row["feature_id"] == family and q["rank"] == "family" and q["subfamily"] is None
            assert row["method"] == "upstream:InterProScan@6.0.3.0" and (row["db_name"], row["db_version"]) == ("PANTHER", "19.0")
            assert row["level_hint"] == "E3" and row["evidence_class"] == "sequence_model_match" and row["score_kind"] == "bitscore"
            assert q["subfamily_reason"].endswith("did not place this match: the run gives its family only")
            assert "not a CYP family of the nomenclature" in q["not_a_cyp_name"]

    def test_the_subfamilies_fill_in_once_treegrafter_assigns_them(self, tmp_path):
        """The PANTHER matches of the real run with upstream's TreeGrafter fix (a PANTHER-only run of the 177 BGC proteins
        with the script setup installs, card T344): the same code writes the subfamily it assigned to each of the six
        P450s, with its graft point and ancestral node."""
        reading = _reading(_fixed_json(), tmp_path)
        expected = {
            "AFUA_6G08460": ("PTHR24287:SF5", "AN49", "PTN002800988"),
            "AFUA_6G09670": ("PTHR24303:SF31", "AN0", "PTN007792746"),
            "AFUA_6G09730": ("PTHR46206:SF6", "AN7", "PTN002920933"),
            "AFUA_6G09760": ("PTHR24305:SF162", "AN157", "PTN002802355"),
            "AFUA_6G13940": ("PTHR46206:SF10", "AN52", "PTN002920944"),
            "AFUA_6G13945": ("PTHR46206:SF3", "AN48", "PTN002920941"),
        }
        for tag, (subfamily, node, graft_point) in expected.items():
            (row,) = clade_rows(reading.candidates[_key(tag)], reading)
            q = row["qualifiers"]
            assert row["feature_id"] == subfamily and q["rank"] == "subfamily" and q["subfamily"] == subfamily, tag
            assert q["family"] == subfamily.split(":")[0] and (q["ancestral_node"], q["graft_point"]) == (node, graft_point), tag
            assert "subfamily_reason" not in q and "subfamily_known_cause" not in q, tag
            assert row["method"] == "upstream:InterProScan@6.0.3.0" and row["level_hint"] == "E3", tag

    def test_a_p450_treegrafter_did_not_place_keeps_its_family_beside_the_placed_ones(self, tmp_path):
        """One P450 with the match the release's script wrote (a family, no node: TreeGrafter did not place it) among
        five the fixed run placed: its row is the family and says why, the others keep their subfamily."""
        data = _fixed_json()
        release = {r["xref"][0]["id"]: [m for m in r["matches"] if m["signature"]["signatureLibraryRelease"]["library"] == "PANTHER"] for r in _json()["results"]}
        for result in data["results"]:
            if result["xref"][0]["id"] == "AFUA_6G13945":
                result["matches"] = [m for m in result["matches"] if m["signature"]["signatureLibraryRelease"]["library"] != "PANTHER"] + release["AFUA_6G13945"]
        reading = _reading(data, tmp_path)
        (row,) = clade_rows(reading.candidates[_key("AFUA_6G13945")], reading)
        assert row["feature_id"] == "PTHR46206" and row["qualifiers"]["rank"] == "family"
        assert row["qualifiers"]["subfamily_reason"].endswith("did not place this match: the run gives its family only")
        (other,) = clade_rows(reading.candidates[_key("AFUA_6G13940")], reading)
        assert other["feature_id"] == "PTHR46206:SF10" and other["qualifiers"]["rank"] == "subfamily"

    def test_a_subfamily_is_never_inferred_from_a_family(self, tmp_path):
        data = _fixed_json()
        for result in data["results"]:
            for match in result["matches"]:
                if match["signature"]["signatureLibraryRelease"]["library"] == "PANTHER" and match.get("ancestralNode") == "AN52":
                    match["model-ac"] = "PTHR99999:SF1"  # a subfamily of another family: not this match's
        reading = _reading(data, tmp_path)
        (row,) = clade_rows(reading.candidates[_key("AFUA_6G13940")], reading)
        assert row["feature_id"] == "PTHR46206" and row["qualifiers"]["subfamily"] is None
        assert row["qualifiers"]["subfamily_reason"] == "InterProScan's TreeGrafter placed this match at a node with no subfamily"


# --------------------------------------------------------------------------------------------------------------------
# Fusions


def _with_pfam(tmp_path: Path, tag: str, extra: list[tuple[str, str, int, int]]) -> Any:
    """The real run with Pfam matches added to ``tag`` (accession, name, start, end), each in InterProScan's shape."""
    data = _json()
    for result in data["results"]:
        if result["xref"][0]["id"] == tag:
            template = next(m for m in result["matches"] if m["signature"]["accession"] == "PF00067")
            for accession, name, start, end in extra:
                match = copy.deepcopy(template)
                match["signature"].update({"accession": accession, "name": name, "entry": None})
                match["locations"] = [{**template["locations"][0], "start": start, "end": end}]
                result["matches"].append(match)
    return _reading(data, tmp_path)


class TestTheFusions:
    def test_a_p450_with_the_three_reductase_domains(self, tmp_path):
        reading = _with_pfam(tmp_path, "AFUA_6G08460", [("PF00258", "Flavodoxin_1", 560, 600), ("PF00667", "FAD_binding_1", 610, 700), ("PF00175", "NAD_binding_1", 710, 760)])
        (row,) = fusion_rows(reading.candidates[_key("AFUA_6G08460")])
        q = row["qualifiers"]
        assert row["feature_type"] == CYP_FUSION and row["feature_id"] == "PF00067-PF00258-PF00667-PF00175"
        assert row["method"] == "funsuite-heuristic:p450-reductase-fusion" and row["tool"] == "funsuite" and row["level_hint"] == "E3"
        assert q["complete_reductase_module"] and q["order"] == "p450_first" and q["partners_missing"] == []
        assert [c["pubmed"] for c in q["citations"]] == ["3086309", "8830036"]
        assert (row["q_start"], row["q_end"]) == (122, 760)

    def test_one_partner_is_a_fusion_and_none_is_not(self, tmp_path):
        reading = _with_pfam(tmp_path, "AFUA_6G09670", [("PF00175", "NAD_binding_1", 470, 520)])
        (row,) = fusion_rows(reading.candidates[_key("AFUA_6G09670")])
        assert row["qualifiers"]["partners_found"] == ["PF00175"] and not row["qualifiers"]["complete_reductase_module"]
        assert all(fusion_rows(c) == [] for key, c in _reading().candidates.items())  # none of the real P450s

    def test_a_partner_domain_without_pf00067_makes_no_fusion(self, tmp_path):
        reading = _with_pfam(tmp_path, "AFUA_6G09730", [("PF00667", "FAD_binding_1", 600, 700)])
        candidate = reading.candidates[_key("AFUA_6G09730")]
        candidate.pfam = [d for d in candidate.pfam if d.accession != "PF00067"]
        assert fusion_rows(candidate) == []


# --------------------------------------------------------------------------------------------------------------------
# A candidate no Pfam p450 match supports (T488, comparison row B18)


def _without_pfam_p450(tag: str) -> dict[str, Any]:
    """The real run with ``tag``'s Pfam PF00067 match removed: its PRINTS fingerprint PR00385 (integrated in IPR001128) stays."""
    data = _json()
    for result in data["results"]:
        if result["xref"][0]["id"] == tag:
            result["matches"] = [
                m for m in result["matches"] if not (m["signature"]["signatureLibraryRelease"]["library"] == "Pfam" and m["signature"]["accession"] == "PF00067")
            ]
    return data


class TestAPrintsOnlyCandidate:
    def test_the_basis_is_none_with_a_pfam_match_and_names_what_else_there_is_without_one(self):
        assert candidate_basis(["Pfam:PF00067"]) is None and candidate_basis(["PRINTS:PR00385", "Pfam:PF00067"]) is None
        assert candidate_basis(["PRINTS:PR00385"]) == "PRINTS fingerprint only, no PF00067 match" == p450.PRINTS_ONLY_BASIS
        assert candidate_basis(["PIRSF:PIRSF000000"]) == "PIRSF:PIRSF000000 only, no PF00067 match"
        assert candidate_basis([]) == "no signature only, no PF00067 match"

    def test_the_real_run_has_none_so_no_row_changes(self, annotated):
        """R. edulis: 59 proteins with IPR001128, 59 with PF00067, 0 PRINTS-only. Af293's six P450s all have the Pfam match."""
        sample, report = annotated
        assert all(candidate_basis(c.candidate_by) is None for c in _reading().candidates.values())
        assert not [r for r in _table(sample) if "candidate_basis" in r["qualifiers"]]
        assert _summary(report)["candidates"]["without_pf00067"] == {"statement": "every candidate has a Pfam PF00067 match", "proteins": 0, "genes": []}

    def test_a_protein_with_the_fingerprint_alone_is_a_candidate_and_says_so_on_every_row_and_in_the_summary(self, tmp_path, registry, mmseqs):
        by_print = [tag for tag in P450S if "PRINTS:PR00385" in _reading().candidates[_key(tag)].candidate_by]
        assert by_print, "the fixture holds PR00385 on three P450s"
        tag = by_print[0]
        sample = _tree(tmp_path)
        report = _run(sample, data=_without_pfam_p450(tag))
        say = "PRINTS fingerprint only, no PF00067 match"
        rows = _rows(sample, tag)
        assert rows, "the protein is still a P450 candidate"
        assert all(r["qualifiers"]["candidate_by"] == ["PRINTS:PR00385"] and r["qualifiers"]["candidate_basis"] == say for r in rows)
        assert {r["feature_type"] for r in rows} >= {CYP_CLADE, CYP_PROJECT_GROUP}
        # the other P450s are untouched
        assert not [r for r in _table(sample) if r["locus_tag"] != tag and "candidate_basis" in r["qualifiers"]]
        candidates = _summary(report)["candidates"]
        assert candidates["without_pf00067"] == {
            "statement": say,
            "proteins": 1,
            "genes": [{"locus_tag": tag, "candidate_by": ["PRINTS:PR00385"], "basis": say}],
        }
        assert candidates["genes"] == 6 and candidates["by_signature"] == {"PRINTS:PR00385": 3, "Pfam:PF00067": 5}
        assert not [r for r in rows if r["feature_type"] == CYP_FUSION]  # a fusion needs the Pfam p450 domain


# --------------------------------------------------------------------------------------------------------------------
# Housekeeping and secondary metabolism


def _facts(tag: str, rows: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    return housekeeping_facts(_key(tag), {name: {_key(tag): items} for name, items in rows.items()}, thresholds())


class TestTheHousekeepingSplit:
    def test_the_real_p450s_are_no_housekeeping_class_and_five_belong_to_characterized_clusters(self):
        for tag in P450S:
            facts = _facts(tag, ROWS[tag])
            assert facts["classes"] == {}, tag
            rows = housekeeping_rows(facts, {"reference_homology": True, "eggnog_mapper": True}, thresholds())
            if tag not in SM_CLUSTERS:
                assert rows == [], tag
                continue
            (row,) = rows
            assert row["feature_id"] == "secondary_metabolism" and row["qualifiers"]["clusters"] == SM_CLUSTERS[tag], tag
            assert all(float(s["identity"]) >= 0.70 for s in row["qualifiers"]["supports"])

    def test_a_cyp51_kegg_ortholog_is_the_housekeeping_class(self):
        facts = _facts("AFUA_6G08460", {"eggnog_mapper": [_kegg_ko("K05917"), _kegg_ko("K17826")]})
        (row,) = housekeeping_rows(facts, {"eggnog_mapper": True, "reference_homology": False}, thresholds())
        q = row["qualifiers"]
        assert row["feature_type"] == CYP_HOUSEKEEPING and row["feature_id"] == "CYP51" and q["status"] == "housekeeping"
        assert row["method"] == "funsuite-heuristic:p450-housekeeping-class" and row["evidence_class"] == "rule_based_inference"
        assert q["closest_ergosterol_reference"] is None and q["closest_self_resistance_reference"] is None
        assert q["kegg_ortholog"] == "K05917" and "self-resistance target" in q["self_resistance_note"]
        (support,) = q["supports"]
        # the support names the eggNOG row it rests on by the row's own evidence id
        expected = AnnotationEvidence.create(
            **_kegg_ko("K05917"), locus_tag="X", bgc_ids=["B"], seq_key=_key("AFUA_6G08460"), annotator="eggnog_mapper"
        ).evidence_id
        assert support["evidence_id"] == expected and support["feature_id"] == "K05917"
        (cyp61,) = housekeeping_rows(_facts("AFUA_6G08460", {"eggnog_mapper": [_kegg_ko("K09831")]}), {}, thresholds())
        assert cyp61["feature_id"] == "CYP61"

    def test_a_characterized_reference_at_the_p450_identity_names_the_class(self):
        facts = _facts("AFUA_6G08460", {"reference_homology": [_ref_hit("swissprot_fungi:P10614", 0.72)]})
        (row,) = housekeeping_rows(facts, {}, thresholds())
        assert row["feature_id"] == "CYP51" and row["qualifiers"]["status"] == "housekeeping"
        assert row["identity"] == 0.72 and row["qualifiers"]["closest_ergosterol_reference"]["accession"] == "P10614"
        # benchmark mode's database (spec §5 rule 5) is the same source
        benchmark = _facts("AFUA_6G08460", {"reference_homology": [_ref_hit("swissprot_fungi:P10614", 0.72, db="swissprot_fungi_benchmark")]})
        assert set(benchmark["classes"]) == {"CYP51"}

    @pytest.mark.parametrize(
        ("identity", "coverage", "experimental"),
        [(0.69, 0.95, True), (0.90, 0.79, True), (0.90, 0.95, False)],
    )
    def test_a_reference_below_the_p450_identity_or_coverage_or_not_experimental_names_nothing(self, identity, coverage, experimental):
        facts = _facts("AFUA_6G08460", {"reference_homology": [_ref_hit("swissprot_fungi:P10614", identity, coverage=coverage, experimental=experimental)]})
        assert facts == {"classes": {}, "secondary_metabolism": []}

    @pytest.mark.parametrize(
        ("resistance", "primary", "status"),
        [(0.91, 0.74, "bgc_self_resistance"), (0.74, 0.91, "housekeeping"), (0.786, 0.786, "undetermined"), (0.80, None, "bgc_self_resistance")],
    )
    def test_a_cluster_self_resistance_copy_of_cyp51(self, resistance, primary, status):
        references = [_ref_hit("swissprot_fungi:A0A0L1JEW4", resistance)] + ([_ref_hit("swissprot_fungi:Q4WNT5", primary)] if primary else [])
        facts = _facts("AFUA_6G08460", {"reference_homology": references, "eggnog_mapper": [_kegg_ko("K05917")]})
        (row,) = housekeeping_rows(facts, {}, thresholds())
        q = row["qualifiers"]
        assert row["feature_id"] == "CYP51" and q["status"] == status
        assert q["closest_self_resistance_reference"]["accession"] == "A0A0L1JEW4" and q["closest_self_resistance_reference"]["pubmed"] == ["33857369"]
        assert row["identity"] == (resistance if status == "bgc_self_resistance" else primary)
        assert {s["annotator"] for s in q["supports"]} == {"eggnog_mapper", "reference_homology"}

    def test_a_reference_of_a_characterized_cluster_is_the_other_side_of_the_split(self):
        facts = _facts(
            "AFUA_6G08460",
            {"reference_homology": [_ref_hit("mite:MITE0000001", 0.8, mibig_accession="BGC0000001", mite_accession="MITE0000001")]},
        )
        (row,) = housekeeping_rows(facts, {}, thresholds())
        assert row["feature_id"] == "secondary_metabolism" and row["qualifiers"]["clusters"] == ["BGC0000001"]
        assert row["feature_label"].endswith("not a housekeeping class")

    def test_nothing_read_gives_no_row(self):
        assert housekeeping_rows(_facts("AFUA_6G08460", {}), {}, thresholds()) == []


CONTROLS = json.loads((FIXTURE / "controls_rows.json").read_text(encoding="utf-8"))


def _control_rows(name: str, mode: str = "full", *, drop: tuple[str, ...] = ()) -> list[dict[str, Any]]:
    facts = housekeeping_facts(
        name,
        {
            "reference_homology": {name: [r for r in CONTROLS["reference_homology"][mode].get(name, []) if r["feature_id"] not in drop]},
            "eggnog_mapper": {name: CONTROLS["eggnog_mapper"].get(name, [])},
        },
        thresholds(),
    )
    return housekeeping_rows(facts, {"reference_homology": True, "eggnog_mapper": True}, thresholds())


class TestTheGoldControlsWithTheRealTools:
    """The gold set's housekeeping controls (T264) through the rows the real tools made for them
    (``controls_rows.json``: ``funsuite refhits`` against the full and the leakage-free benchmark databases, and
    ``funsuite eggnog``, made into rows by the annotators' own functions; README there)."""

    def test_cyp51b_and_cyp61_are_housekeeping_classes_by_both_routes_and_in_benchmark_mode(self):
        (cyp51b,) = _control_rows("E9QY26")
        assert (cyp51b["feature_id"], cyp51b["qualifiers"]["status"]) == ("CYP51", "housekeeping")
        assert {s["feature_id"] for s in cyp51b["qualifiers"]["supports"]} >= {"K05917", "swissprot_fungi:E9QY26", "swissprot_fungi:B8NFL5"}
        # benchmark mode leaves cyp51B's own entry out (a leakage protein): A. flavus cyp51B, 84.5 % identical, names it
        (benchmark,) = _control_rows("E9QY26", "benchmark")
        assert benchmark["qualifiers"]["closest_ergosterol_reference"]["accession"] == "B8NFL5" and benchmark["identity"] == 0.845
        # erg5's Swiss-Prot entry has no experimental evidence ("Probable"): only eggNOG's K09831 names CYP61
        (cyp61,) = _control_rows("Q4WK25")
        assert (cyp61["feature_id"], cyp61["qualifiers"]["status"]) == ("CYP61", "housekeeping")
        assert [s["feature_id"] for s in cyp61["qualifiers"]["supports"]] == ["K09831"]

    def test_cyp51a_is_housekeeping_and_also_hits_a_cluster_copy_and_a_tie_is_undetermined(self):
        rows = {row["feature_id"]: row for row in _control_rows("Q4WNT5")}
        assert set(rows) == {"CYP51", "secondary_metabolism"}
        q = rows["CYP51"]["qualifiers"]
        assert q["status"] == "housekeeping" and q["closest_ergosterol_reference"]["accession"] == "Q4WNT5"
        assert q["closest_self_resistance_reference"]["accession"] == "A0A0L1JEW4" and q["closest_self_resistance_reference"]["identity"] == 0.786
        assert q["secondary_metabolism_too"] and rows["secondary_metabolism"]["qualifiers"]["housekeeping_classes_too"] == ["CYP51"]
        # the cluster copy is the restricticin cluster's Rstn2 in FunBGCs (FBGC00529): both rows stand, each naming the other
        assert rows["secondary_metabolism"]["qualifiers"]["clusters"] == ["FBGC00529"]
        assert rows["secondary_metabolism"]["qualifiers"]["supports"][0]["compounds"] == ["restricticin"]
        # without its own entry (as for a CYP51A of a genome Swiss-Prot does not hold), A. flavus cyp51C and Rstn2 are both
        # at 78.6 %: identity does not tell the primary enzyme from the cluster's copy
        (tie,) = [r for r in _control_rows("Q4WNT5", drop=("swissprot_fungi:Q4WNT5",)) if r["feature_id"] == "CYP51"]
        assert tie["qualifiers"]["status"] == "undetermined"

    def test_glic_is_no_housekeeping_class(self):
        (row,) = _control_rows("AFUA_6G09670")
        assert row["feature_id"] == "secondary_metabolism" and row["qualifiers"]["clusters"] == ["FBGC00058"]
        assert CONTROLS["eggnog_mapper"]["AFUA_6G09670"][0]["feature_id"] == "K21294"


# --------------------------------------------------------------------------------------------------------------------
# Project groups


def _inputs(*tags: str) -> list[ProteinInput]:
    proteins = _proteins()
    return [ProteinInput(sequence_key(proteins[t]), proteins[t], (t,)) for t in tags]


def _assign(table: ProjectGroupTable, tags: tuple[str, ...], tmp_path: Path) -> None:
    for identity in table.definition["identities"]:
        table.assign(p450.level_key(identity), _inputs(*tags), tmp_path, version="18.8cc5c", threads=1, limit=None, commands=[])
    table.save()


def _groups(table: ProjectGroupTable, level: str = "40") -> dict[str, str]:
    by_key = {sequence_key(seq): tag for tag, seq in _proteins().items()}
    return {by_key[key]: member["group"] for key, member in table.levels[level]["members"].items()}


class TestTheProjectGroups:
    def test_ids_are_numbered_by_representative_and_kept_when_a_protein_is_added(self, tmp_path, mmseqs):
        mmseqs.similar("AFUA_6G13940", "AFUA_6G13945", 0.60)  # one group at 40 % and 55 %
        mmseqs.similar("AFUA_6G09730", "AFUA_6G13940", 0.45)  # at 40 % only
        definition = group_definition(thresholds())
        table = ProjectGroupTable(tmp_path / "groups.json", definition)
        _assign(table, ("AFUA_6G08460", "AFUA_6G09670", "AFUA_6G13940", "AFUA_6G13945"), tmp_path)
        first40, first55 = _groups(table, "40"), _groups(table, "55")
        assert first40["AFUA_6G13940"] == first40["AFUA_6G13945"] and len(set(first40.values())) == 3
        assert first55["AFUA_6G13940"] == first55["AFUA_6G13945"]
        # a later run with one protein more: every earlier id is kept, and the new one joins the group of the representative
        # it matches (40 %) or opens the next group (55 %)
        again = ProjectGroupTable(tmp_path / "groups.json", definition)
        assert again.reset_reason is None
        _assign(again, ("AFUA_6G08460", "AFUA_6G09670", "AFUA_6G09730", "AFUA_6G13940", "AFUA_6G13945"), tmp_path)
        second40, second55 = _groups(again, "40"), _groups(again, "55")
        assert {tag: second40[tag] for tag in first40} == first40 and {tag: second55[tag] for tag in first55} == first55
        added = again.levels["40"]["members"][_key("AFUA_6G09730")]
        assert added["assignment"] == "representative_match" and added["identity"] == 0.45
        assert second40["AFUA_6G09730"] == second40["AFUA_6G13940"]  # 45 % to Pyr3's group's representative
        assert second55["AFUA_6G09730"] == f"{len(set(first55.values())) + 1:04d}"  # under 55 %: the next group
        assert again.levels["55"]["members"][_key("AFUA_6G09730")]["assignment"] == "representative"
        assert ("search", 1) in mmseqs.calls

    def test_a_protein_the_table_holds_runs_no_mmseqs2_and_keeps_its_row(self, tmp_path, mmseqs):
        definition = group_definition(thresholds())
        table = ProjectGroupTable(tmp_path / "groups.json", definition)
        _assign(table, P450S, tmp_path)
        rows = {tag: p450.group_rows(_key(tag), table) for tag in P450S}
        calls = len(mmseqs.calls)
        again = ProjectGroupTable(tmp_path / "groups.json", definition)
        _assign(again, ("AFUA_6G13945", "AFUA_6G08460"), tmp_path)
        assert len(mmseqs.calls) == calls  # recorded: nothing to search or cluster
        assert {tag: p450.group_rows(_key(tag), again) for tag in P450S} == rows
        (low, high) = rows["AFUA_6G08460"]
        assert low["feature_type"] == CYP_PROJECT_GROUP and low["feature_id"].startswith("id40:") and high["feature_id"].startswith("id55:")
        assert low["level_hint"] == "E5" and low["evidence_class"] == "sequence_similarity"
        assert low["method"] == "funsuite-heuristic:p450-project-group" and low["qualifiers"]["assigned_with"] == "upstream:mmseqs2@18.8cc5c"
        assert "not a family" in low["qualifiers"]["not_a_family"]

    def test_another_definition_starts_the_table_again(self, tmp_path, mmseqs):
        table = ProjectGroupTable(tmp_path / "groups.json", group_definition(thresholds()))
        _assign(table, P450S, tmp_path)
        other = dict(thresholds(), project_group_min_coverage=0.5)
        fresh = ProjectGroupTable(tmp_path / "groups.json", group_definition(other))
        assert "another definition" in fresh.reset_reason and all(not level["members"] for level in fresh.levels.values())


# --------------------------------------------------------------------------------------------------------------------
# The annotator through the runner


class TestTheRun:
    def test_the_rows_of_the_real_p450s(self, annotated):
        sample, report = annotated
        table = _table(sample)
        assert {r["locus_tag"] for r in table} == set(P450S)
        for tag in P450S:
            types = sorted(r["feature_type"] for r in _rows(sample, tag))
            expected = [CYP_CLADE, *([CYP_HOUSEKEEPING] if tag in SM_CLUSTERS else []), CYP_PROJECT_GROUP, CYP_PROJECT_GROUP]
            assert types == sorted(expected), tag
        assert all(r["bgc_ids"] for r in table)
        (run_p450,) = [r for r in report.tool_runs if r.annotator == ANNOTATOR and r.tool == "funsuite"]
        assert run_p450.status == "done" and run_p450.keys_with_rows == 6
        tools = {r.tool: r for r in report.tool_runs if r.annotator == ANNOTATOR}
        assert set(tools) == {"InterProScan", "MMseqs2", "funsuite"} and tools["MMseqs2"].tool_version == "18.8cc5c"
        assert tools["InterProScan"].keys_with_rows == 6 and tools["InterProScan"].databases[0].name == "PANTHER"

    def test_the_summary(self, annotated):
        _, report = annotated
        summary = _summary(report)
        assert summary["candidates"]["genes"] == 6 and summary["candidates"]["by_signature"] == {"PRINTS:PR00385": 3, "Pfam:PF00067": 6}
        assert summary["panther"]["subfamilies"]["status"] == "none_placed" and summary["panther"]["rows_by_rank"] == {"family": 6, "subfamily": 0}
        assert summary["panther"]["genes_by_family"] == {"PTHR24287": 1, "PTHR24303": 1, "PTHR24305": 1, "PTHR46206": 3}
        assert summary["housekeeping"]["genes_by_status"] == {"secondary_metabolism": 5} and summary["housekeeping"]["candidates_without_either"] == ["AFUA_6G08460"]
        assert summary["fusions"]["genes"] == 0
        assert {name: entry["read"] for name, entry in summary["rows_read"].items()} == dict.fromkeys(STAND_INS, True)
        assert summary["project_groups"]["groups"] == {"40": 6, "55": 6}  # FakeMmseqs: no two are similar
        assert summary["rows_by_feature_type"][CYP_PROJECT_GROUP] == {"gene_rows": 12, "genes": 6}

    def test_the_candidate_table(self, annotated):
        sample, _ = annotated
        table = _candidates_table(sample)
        assert set(table) == set(P450S)
        row = table["AFUA_6G08460"]
        assert row["panther_family"] == "PTHR24287" and row["panther_subfamily_status"] == "none_placed"
        assert row["integrity"] == "competent" and row["tm_helices"] == "1" and row["first_tm_helix"] == "35-49"
        assert row["characterized_reference"] == "" and row["bgc_ids"] == "BGC_006"
        assert table["AFUA_6G09730"]["integrity"] == "truncated_model"
        assert table["AFUA_6G09670"]["characterized_reference"].startswith("swissprot_fungi:E9RCR4 Cytochrome P450 monooxygenase gliC")
        assert table["AFUA_6G13940"]["secondary_metabolism"] == "BGC0000129;FBGC00001;FBGC00195"

    def test_a_protein_with_no_full_length_topology_has_its_helices_not_assessed_never_zero(self, tmp_path, registry, mmseqs, monkeypatch):
        """T501: DeepTMHMM2 writes a record only for the proteins it calls membrane proteins, so a protein the full-length check
        names (a ``tm_topology_check`` row of localization) has no helix recorded and is not a protein with none."""
        from funsuite_bgc_np.bgc_annotate.localization import topology_check_row

        rows = copy.deepcopy(ROWS)
        sequence = _proteins()["AFUA_6G09730"]
        rows["AFUA_6G09730"]["localization"] = [*rows["AFUA_6G09730"].get("localization", []), topology_check_row("DeepTMHMM2 wrote no prediction for it", len(sequence), "A" * 32)]
        monkeypatch.setattr(sys.modules[__name__], "ROWS", rows)
        sample = _tree(tmp_path)
        _run(sample)
        table = _candidates_table(sample)
        assert table["AFUA_6G09730"]["tm_helices"] == p450.TM_NOT_ASSESSED == "not assessed (no full-length DeepTMHMM2 topology)"
        assert table["AFUA_6G09730"]["first_tm_helix"] == ""
        assert table["AFUA_6G08460"]["tm_helices"] == "1" and table["AFUA_6G08460"]["first_tm_helix"] == "35-49"  # a predicted protein is unchanged

    def test_the_subfamilies_fill_in_through_the_runner(self, tmp_path, registry, mmseqs):
        sample = _tree(tmp_path)
        report = _run(sample, data=_fixed_json())
        panther = _summary(report)["panther"]
        assert panther["subfamilies"]["status"] == "assigned" and panther["rows_by_rank"] == {"family": 0, "subfamily": 6}
        assert panther["genes_by_family"] == {"PTHR24287": 1, "PTHR24303": 1, "PTHR24305": 1, "PTHR46206": 3}
        assert panther["genes_by_subfamily"] == {
            "PTHR24287:SF5": 1,
            "PTHR24303:SF31": 1,
            "PTHR24305:SF162": 1,
            "PTHR46206:SF10": 1,
            "PTHR46206:SF3": 1,
            "PTHR46206:SF6": 1,
        }
        assert _rows(sample, "AFUA_6G13940", CYP_CLADE)[0]["feature_id"] == "PTHR46206:SF10"
        assert _rows(sample, "AFUA_6G13945", CYP_CLADE)[0]["feature_id"] == "PTHR46206:SF3"
        assert {tag: r["panther_subfamily_status"] for tag, r in _candidates_table(sample).items()} == dict.fromkeys(P450S, "assigned")

    def test_each_chunk_keeps_its_assignments(self, annotated):
        sample, _ = annotated
        (chunk,) = [p for p in (sample / step_reports.BGC_ANNOTATE_RAW_DIR / ANNOTATOR).iterdir() if p.is_dir()]
        with open(chunk / p450.ASSIGNMENTS_FILE, encoding="utf-8", newline="") as handle:
            lines = list(csv.DictReader(handle, delimiter="\t"))
        assert len(lines) == 12 and {line["level"] for line in lines} == {"40", "55"}
        assert all(line["assignment"] == "representative" and line["assigned_with"] == "upstream:mmseqs2@18.8cc5c" for line in lines)

    def test_a_rerun_writes_the_same_bytes_and_a_third_reads_the_cache(self, tmp_path, registry, mmseqs):
        sample = _tree(tmp_path)
        _run(sample)
        evidence = (sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes()
        candidates = (sample / step_reports.BGC_ANNOTATE_TABLES_DIR / p450.CANDIDATE_TABLE).read_bytes()
        calls = len(mmseqs.calls)
        second = _run(sample)
        assert len(mmseqs.calls) == calls  # every P450 is in the representative table: no MMseqs2
        third = _run(sample)
        assert third.metadata["cache"][ANNOTATOR]["chunks_reused"] == 1 and third.metadata["cache"][ANNOTATOR]["proteins_from_cache"] == 8
        for report in (second, third):
            assert report.metadata["annotator_summaries"][ANNOTATOR]["project_groups"]["groups"] == {"40": 6, "55": 6}
        assert (sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes() == evidence
        assert (sample / step_reports.BGC_ANNOTATE_TABLES_DIR / p450.CANDIDATE_TABLE).read_bytes() == candidates

    def test_a_rerun_with_one_sequence_added_keeps_every_id(self, tmp_path, registry, mmseqs):
        """The card's "Done when": stable across a re-run with one sequence added."""
        without = {bgc: [t for t in tags if t != "AFUA_6G13945"] for bgc, tags in BGCS.items()}
        sample = _tree(tmp_path, without)
        _run(sample)
        before = {(r["locus_tag"], r["feature_id"]) for r in _table(sample) if r["feature_type"] == CYP_PROJECT_GROUP}
        _tree(tmp_path)  # the same tree with the BGC's last gene back
        _run(sample)
        after = {(r["locus_tag"], r["feature_id"]) for r in _table(sample) if r["feature_type"] == CYP_PROJECT_GROUP}
        assert before < after and {pair for pair in after if pair[0] == "AFUA_6G13945"} == {("AFUA_6G13945", "id40:0006"), ("AFUA_6G13945", "id55:0006")}
        stable = [r for r in _table(sample) if r["locus_tag"] != "AFUA_6G13945"]
        assert all(r["qualifiers"]["assignment"] == "representative" for r in stable if r["feature_type"] == CYP_PROJECT_GROUP)

    def test_without_the_annotators_it_reads_no_housekeeping_row_and_says_so(self, tmp_path, registry, mmseqs):
        sample = _tree(tmp_path)
        report = _run(sample, readers=())
        assert {r["feature_type"] for r in _table(sample)} == {CYP_CLADE, CYP_PROJECT_GROUP}
        summary = _summary(report)
        assert {name: entry["read"] for name, entry in summary["rows_read"].items()} == dict.fromkeys(STAND_INS, False)
        row = _candidates_table(sample)["AFUA_6G08460"]
        assert (row["integrity"], row["tm_helices"], row["characterized_reference"]) == ("catalytic_integrity not run", "localization not run", "reference_homology not run")

    def test_it_reads_the_run_interproscan_ingest_makes(self, tmp_path, registry, mmseqs):
        with pytest.raises(ValueError, match="reads the interproscan run that interproscan_ingest makes"):
            resolve_annotators(["p450"])
        sample = _tree(tmp_path)
        report = _run(sample, maker=False)
        (run,) = [r for r in report.tool_runs if r.annotator == ANNOTATOR]
        assert run.status == "failed" and "interproscan_ingest makes earlier in the same BGC Annotate run" in run.reason

    def test_without_mmseqs2_it_fails_naming_setup(self, tmp_path, registry, monkeypatch):
        monkeypatch.delenv(mm.MMSEQS2_ENV_VAR, raising=False)
        sample = _tree(tmp_path)
        report = _run(sample)
        (run,) = [r for r in report.tool_runs if r.annotator == ANNOTATOR]
        assert run.status == "failed" and "funsuite setup --tools mmseqs2" in run.reason
        assert not (sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).exists()


# --------------------------------------------------------------------------------------------------------------------
# The MMseqs2 module


def _fake_mmseqs_bin(root: Path, version: str = "18.8cc5c") -> Path:
    """An env ``bin/`` whose ``mmseqs`` stands in for MMseqs2's process: ``version`` prints ``version``;
    ``easy-cluster`` writes ``<prefix>_cluster.tsv`` with each sequence its own representative; ``easy-search`` writes one
    hit of every query on the first target."""
    bin_dir = root / "env" / "bin"
    bin_dir.mkdir(parents=True)
    script = bin_dir / "mmseqs"
    script.write_text(
        "#!/bin/sh\n"
        f'if [ "$1" = version ]; then echo {version}; exit 0; fi\n'
        'echo "$@" > "$(dirname "$0")/last_args"\n'
        'if [ "$1" = easy-cluster ]; then\n'
        "  grep '^>' \"$2\" | sed 's/^>//' | awk '{print $1\"\\t\"$1}' > \"$3_cluster.tsv\"; exit 0; fi\n"
        'if [ "$1" = easy-search ]; then\n'
        "  t=$(grep '^>' \"$3\" | head -1 | sed 's/^>//')\n"
        "  grep '^>' \"$2\" | sed 's/^>//' | awk -v t=\"$t\" '{print $1\"\\t\"t\"\\t0.612\\t480\\t0.95\\t0.91\\t1e-120\\t655\"}' > \"$4\"; exit 0; fi\n"
        "exit 3\n",
        encoding="utf-8",
    )
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    return bin_dir


class TestTheMmseqs2Module:
    def test_unset_it_names_the_setup_command(self, monkeypatch):
        monkeypatch.delenv(mm.MMSEQS2_ENV_VAR, raising=False)
        problem = mm.env_problem()
        assert "funsuite setup --tools mmseqs2" in problem and mm.MMSEQS2_ENV_VAR in problem
        health = mm.check_mmseqs2_health()
        assert not health["ready"] and health["errors"] == [problem]

    def test_the_health_check_reads_the_pinned_version(self, tmp_path, monkeypatch):
        monkeypatch.setenv(mm.MMSEQS2_ENV_VAR, str(_fake_mmseqs_bin(tmp_path).parent))
        assert mm.check_mmseqs2_health() == {"name": "mmseqs2", "ready": True, "binaries": {"mmseqs": True}, "packages": {}, "assets": {}, "errors": [], "version": "18.8cc5c"}

    def test_another_version_is_not_ready(self, tmp_path, monkeypatch):
        monkeypatch.setenv(mm.MMSEQS2_ENV_VAR, str(_fake_mmseqs_bin(tmp_path, "17.b804f").parent))
        health = mm.check_mmseqs2_health()
        assert not health["ready"] and "18.8cc5c is pinned" in health["errors"][0]

    def test_the_two_runs_and_what_they_read(self, tmp_path, monkeypatch):
        from funsuite_bgc_np.reporting import TimeLimit

        bin_dir = _fake_mmseqs_bin(tmp_path)
        monkeypatch.setenv(mm.MMSEQS2_ENV_VAR, str(bin_dir.parent))
        limit = TimeLimit.probe("test")
        records = [("a", "MKV"), ("b", "MKL")]
        pairs, command = mm.easy_cluster(records, tmp_path, "cluster_40", min_seq_id=0.4, coverage=0.8, threads=3, limit=limit)
        assert pairs == [("a", "a"), ("b", "b")]
        assert command[1:3] == ["easy-cluster", str(tmp_path / "cluster_40.fasta")]
        assert " ".join(command[4:]).endswith("--min-seq-id 0.4 -c 0.8 --cov-mode 0 --cluster-reassign 1 --threads 3 -v 1")
        hits, command = mm.easy_search(records, [("0001", "MKV")], tmp_path, "search_40", min_seq_id=0.4, coverage=0.8, threads=1, limit=limit)
        assert hits[0] == {"query": "a", "target": "0001", "fident": 0.612, "alnlen": 480, "qcov": 0.95, "tcov": 0.91, "evalue": 1e-120, "bits": 655.0}
        assert "--alignment-mode 3 --format-output query,target,fident,alnlen,qcov,tcov,evalue,bits" in " ".join(command)
        assert not (tmp_path / "cluster_40.tmp").exists() and not (tmp_path / "search_40.tmp").exists()

    def test_a_cluster_table_that_misses_a_sequence_is_refused(self, tmp_path, monkeypatch):
        from funsuite_bgc_np.reporting import TimeLimit

        bin_dir = _fake_mmseqs_bin(tmp_path)
        monkeypatch.setenv(mm.MMSEQS2_ENV_VAR, str(bin_dir.parent))
        (bin_dir / "mmseqs").write_text("#!/bin/sh\n: > \"$3_cluster.tsv\"\n", encoding="utf-8")
        with pytest.raises(mm.Mmseqs2Error, match="does not hold each of the 1 sequence"):
            mm.easy_cluster([("a", "MKV")], tmp_path, "c", min_seq_id=0.4, coverage=0.8, threads=1, limit=TimeLimit.probe("test"))


# --------------------------------------------------------------------------------------------------------------------
# Wiring


def test_the_annotator_is_built_default_and_reads_the_run_and_four_annotators_rows():
    assert ANNOTATORS[ANNOTATOR] is P450 and ANNOTATOR in default_annotator_names()
    assert P450.reads_runs == ("interproscan",) and P450.reads_bgc_mining_tools == ()
    assert P450.reads_rows == ("reference_homology", "eggnog_mapper", "localization", "catalytic_integrity")
    assert P450.required_tools == ("mmseqs2",) and "mmseqs2" in annotator_tools(None)


def test_the_setup_step_env_and_preflight_are_wired():
    from funsuite_bgc_np.setup_envs import TOOL_ENVS
    from funsuite_bgc_np.setup_tools import KNOWN_TOOLS, SETUP_STEP_BY_TOOL

    assert "mmseqs2" in KNOWN_TOOLS and SETUP_STEP_BY_TOOL["mmseqs2"].helpers == ("mmseqs2",)
    spec = TOOL_ENVS["mmseqs2"]
    assert (spec.name, spec.file, spec.variable) == ("funsuite-mmseqs2", "workflow/envs/mmseqs2.yaml", "FUNSUITE_MMSEQS2_ENV")
    assert not spec.carries_funsuite and not spec.rosetta and spec.post_deploy is None
    env = yaml.safe_load((REPO_ROOT / spec.file).read_text(encoding="utf-8"))
    assert env["name"] == "funsuite-mmseqs2" and env["dependencies"] == [f"mmseqs2={mm.MMSEQS2_VERSION}"]


def test_the_workflow_lists_the_annotator():
    common = (REPO_ROOT / "workflow" / "rules" / "common.smk").read_text(encoding="utf-8")
    assert '"p450": ("interproscan",),' in common
    for config in ("config/config.yaml", ".tests/integration/config/config.yaml"):
        assert '- "p450"' in (REPO_ROOT / config).read_text(encoding="utf-8"), config


# --------------------------------------------------------------------------------------------------------------------
# Integration: the real MMseqs2


@pytest.mark.integration
def test_the_real_mmseqs2_groups_the_p450s_and_keeps_the_ids(tmp_path):
    """With ``funsuite-mmseqs2`` (``funsuite setup --tools mmseqs2``, FUNSUITE_MMSEQS2_ENV): the six P450s of the fixture
    are six groups at 40 % and 55 % identity (measured on NC_007199.1), whatever the thread count, and a protein added
    later leaves every earlier id as it was."""
    if mm.env_problem():
        pytest.skip(f"MMseqs2 is not installed: {mm.env_problem()}")
    from funsuite_bgc_np.reporting import TimeLimit

    limit = TimeLimit.probe("test", 600)
    definition = group_definition(thresholds())
    results = []
    for threads in (1, 4):
        table = ProjectGroupTable(tmp_path / f"t{threads}" / "groups.json", definition)
        work = tmp_path / f"w{threads}"
        work.mkdir()
        for identity in definition["identities"]:
            table.assign(p450.level_key(identity), _inputs(*P450S[:5]), work, version=mm.mmseqs2_version(limit), threads=threads, limit=limit, commands=[])
        table.save()
        before = {level: _groups(table, level) for level in ("40", "55")}
        for identity in definition["identities"]:
            table.assign(p450.level_key(identity), _inputs(*P450S), work, version=mm.mmseqs2_version(limit), threads=threads, limit=limit, commands=[])
        after = {level: _groups(table, level) for level in ("40", "55")}
        for level in ("40", "55"):
            assert {tag: after[level][tag] for tag in before[level]} == before[level]
            assert len(set(after[level].values())) == 6
        results.append(after)
    assert results[0] == results[1]
