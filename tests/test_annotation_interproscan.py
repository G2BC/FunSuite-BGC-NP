"""BGC Annotate: ingest the genome-wide InterProScan run and the SMIPS anchors (T268; ``docs/bgc_annotate.md`` §3, §4.1,
§5, §7 and §12, "The InterProScan ingest").

The annotator ``interproscan_ingest`` runs no tool: it reads the genome-wide InterProScan 6 run BGC Mining wrote
(``results/<sample>/interproscan/``) and SMIPS's anchor table. These tests read a trimmed real run of InterProScan 6.0.3.0
(every free member plus SignalP 6, ``tests/fixtures/annotation/interproscan_ingest/``, README there) inside a synthetic
results tree whose consolidated BGCs hold its five proteins, and check: one ``domain`` row per member match location
with the member's release, the architecture rule, the GO terms and pathways, SMIPS's anchor type, the localization
members left to T275 with or without the deep-learning members (``--skip-deep-learning``), a protein of the scope that
the run lacks stopping the annotator, one set of rows per sequence reported at every locus tag, a re-ingest that adds
nothing, the JSON read one result at a time, and the workflow and web wiring.
"""

from __future__ import annotations

import copy
import csv
import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np import interproscan, step_reports
from funsuite_bgc_np.annotation_contract import sequence_key, vocabulary
from funsuite_bgc_np.bgc_annotate import ANNOTATORS, annotators_for_bgc_mining, default_annotator_names, load_scope, run_bgc_annotate
from funsuite_bgc_np.bgc_annotate.interproscan_ingest import (
    ANNOTATOR,
    ARCHITECTURE_METHOD,
    MEMBER_USES,
    NOT_A_LOCALIZATION_SOURCE,
    InterProScanIngest,
    member_use,
)
from funsuite_bgc_np.consolidation.models import AnnotationEvidence, BgcAnnotateReport
from funsuite_bgc_np.interproscan import RunJsonError, RunJsonStream, _application_key

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "annotation" / "interproscan_ingest"
SAMPLE = "glio"
RECORD = f"{SAMPLE}_interproscan_run.json"
#: The consolidated BGCs of the test tree and their genes (every protein of the fixture).
BGCS: dict[str, list[str]] = {
    "BGC_A": ["AFUA_6G09530", "AFUA_6G09540", "AFUA_6G09600"],
    "BGC_B": ["AFUA_6G09610", "AFUA_6G09770"],
}
#: InterProScan's library names of the localization and topology members (T275's, spec §4.1).
LOCALIZATION_LIBRARIES = {"SignalP", "DeepTMHMM2", "TMbed", "Phobius", "DeepTMHMM"}
DEEP_LEARNING = ["DeepTMHMM2", "TMbed", "SignalP-Euk"]


def _json() -> dict[str, Any]:
    return json.loads((FIXTURE / "interproscan" / "interproscan.json").read_text(encoding="utf-8"))


def _record() -> dict[str, Any]:
    return json.loads((FIXTURE / "interproscan" / RECORD).read_text(encoding="utf-8"))


def _proteins() -> dict[str, str]:
    return {r.id: str(r.seq) for r in SeqIO.parse(str(FIXTURE / "interproscan" / "proteins.fasta"), "fasta")}


def _write_run(run_dir: Path, data: dict[str, Any], record: dict[str, Any], *, indent: int | None = 1) -> None:
    """The run's JSON and its record, the record's ``json_bytes`` kept equal to the file (as the run writes them)."""
    run_dir.mkdir(parents=True, exist_ok=True)
    path = run_dir / "interproscan.json"
    path.write_text(json.dumps(data, indent=indent) + "\n", encoding="utf-8")
    record = copy.deepcopy(record)
    record["results"]["json_bytes"] = path.stat().st_size
    (run_dir / RECORD).write_text(json.dumps(record, indent=2), encoding="utf-8")


def _tree(
    root: Path,
    *,
    run: bool = True,
    smips: bool = True,
    data: dict[str, Any] | None = None,
    record: dict[str, Any] | None = None,
    extra_genes: dict[str, str] | None = None,
    tool_runs: dict[str, Any] | None = None,
) -> Path:
    """A results tree: ``interproscan/`` and ``smips/`` (the fixture's, or ``data`` / ``record``) and the BGC Mining
    report and GenBank of :data:`BGCS`; ``extra_genes`` (locus tag -> translation) adds genes to BGC_B. The genes sit at
    synthetic coordinates: the ingest finds a protein by its sequence key, never by position."""
    sample = root / SAMPLE
    (sample / "consolidated").mkdir(parents=True, exist_ok=True)
    if run:
        shutil.copytree(FIXTURE / "interproscan", sample / "interproscan")
        if data is not None or record is not None:
            _write_run(sample / "interproscan", data if data is not None else _json(), record if record is not None else _record())
    if smips:
        shutil.copytree(FIXTURE / "smips", sample / "smips")
    proteins = {**_proteins(), **(extra_genes or {})}
    bgcs = {name: list(tags) for name, tags in BGCS.items()}
    bgcs["BGC_B"].extend(extra_genes or {})
    where: dict[str, tuple[int, int]] = {}
    features = []
    for number, tag in enumerate(sorted(proteins)):
        start = 100 * number
        where[tag] = (start + 1, start + 30)
        features.append(
            SeqFeature(FeatureLocation(start, start + 30, strand=1), type="CDS", qualifiers={"locus_tag": [tag], "translation": [proteins[tag]]})
        )
    seq_record = SeqRecord(Seq("N" * (100 * len(where) + 50)), id=SAMPLE, name=SAMPLE, description="test", features=features)
    seq_record.annotations["molecule_type"] = "DNA"
    SeqIO.write([seq_record], str(sample / step_reports.BGC_MINING_GENBANK), "genbank")
    report = {
        "sample_id": SAMPLE,
        "created_at": "2026-10-20T00:00:00Z",
        "bgcs": [
            {
                "consolidated_id": bgc_id,
                "scaffold": SAMPLE,
                "consensus_class": "NRPS",
                "consensus_tier": "Low",
                "max_start": min(where[tag][0] for tag in tags),
                "max_end": max(where[tag][1] for tag in tags),
                "genes": [{"locus_tag": tag, "start": where[tag][0], "end": where[tag][1], "strand": 1} for tag in tags],
                "tool_predictions": [{"tool_name": "FunBGCeX", "original_id": "BGC1", "raw_class": "NRPS", "start": 1, "end": 2}],
                "mobilome": {},
            }
            for bgc_id, tags in bgcs.items()
        ],
        "metadata": {"tool_runs": tool_runs if tool_runs is not None else {"SMIPS": {"predictions": 1, "notes": []}}},
    }
    (sample / step_reports.BGC_MINING_REPORT).write_text(json.dumps(report), encoding="utf-8")
    return sample


def _run(sample: Path) -> BgcAnnotateReport:
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [InterProScanIngest()], cpus=2)


def _table(sample: Path) -> list[dict[str, str]]:
    csv.field_size_limit(10**8)
    with open(sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR), encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def _tool_run(report: BgcAnnotateReport):
    return next(run for run in report.tool_runs if run.annotator == ANNOTATOR)


def _summary(report: BgcAnnotateReport) -> dict[str, Any]:
    return report.metadata["annotator_summaries"][ANNOTATOR]


def _rows(sample: Path, locus_tag: str, feature_type: str) -> list[dict[str, Any]]:
    return [
        {**row, "qualifiers": json.loads(row["qualifiers"])}
        for row in _table(sample)
        if row["locus_tag"] == locus_tag and row["feature_type"] == feature_type
    ]


def _skip_deep_learning(data: dict[str, Any], record: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """The same run as ``--skip-deep-learning`` writes it: no match of a deep-learning member, and the record says so
    (``interproscan.members_not_run``'s reason)."""
    data = copy.deepcopy(data)
    for result in data["results"]:
        result["matches"] = [
            m for m in result["matches"] if m["signature"]["signatureLibraryRelease"]["library"] not in {"DeepTMHMM2", "TMbed", "SignalP"}
        ]
    record = copy.deepcopy(record)
    record["parameters"]["skip_deep_learning"] = True
    record["parameters"]["applications"] = [a for a in record["parameters"]["applications"] if a not in DEEP_LEARNING]
    record["members"]["run"] = [a for a in record["members"]["run"] if a not in DEEP_LEARNING]
    record["members"]["deep_learning"] = []
    for name in DEEP_LEARNING:
        record["members"]["not_run"][name] = "deep-learning member left out (--skip-deep-learning / interproscan.skip_deep_learning)"
    return data, record


@pytest.fixture(scope="module")
def ingested(tmp_path_factory) -> tuple[Path, BgcAnnotateReport]:
    sample = _tree(tmp_path_factory.mktemp("ingest"))
    return sample, _run(sample)


# --------------------------------------------------------------------------- the fixture and the member table


class TestTheFixtureAndTheMembers:
    def test_the_fixture_is_the_run_its_record_describes(self):
        record = _record()
        assert interproscan.interproscan_run_problems(FIXTURE / "interproscan") == []
        assert record["results"]["json_bytes"] == (FIXTURE / "interproscan" / "interproscan.json").stat().st_size
        assert record["members"]["run"] == [*interproscan.DEFAULT_APPLICATIONS, "SignalP-Euk"]
        assert record["members"]["deep_learning"] == DEEP_LEARNING
        assert {r.id for r in SeqIO.parse(str(FIXTURE / "interproscan" / "proteins.fasta"), "fasta")} == {t for tags in BGCS.values() for t in tags}

    def test_every_analysis_of_the_release_has_a_use_and_the_deep_learning_ones_are_localization(self):
        names = [m.name for m in (*interproscan.MEMBERS, *interproscan.LICENSED_MEMBERS)] + list(interproscan.NOT_OFFERED)
        assert all(member_use(name) is not None for name in names), [n for n in names if member_use(n) is None]
        assert {name for name in names if member_use(name).kind == "localization"} == {
            "DeepTMHMM2", "TMbed", "SignalP-Euk", "SignalP-Prok", "Phobius", "DeepTMHMM"
        }
        assert all(member_use(name).kind == "localization" for name in interproscan.deep_learning_members())
        # the library names InterProScan writes in its JSON resolve too
        for library in ("PROSITE patterns", "PROSITE profiles", "NCBIFAM", "SignalP", "CATH-Gene3D", "MobiDB-lite"):
            assert member_use(library) is not None, library
        assert set(MEMBER_USES) == {_application_key(name) for name in names} | {"signalp"}

    def test_the_levels_follow_spec_section_5(self):
        for name in ("Pfam", "NCBIFAM", "PANTHER", "CDD", "CATH-Gene3D", "CATH-FunFam", "SUPERFAMILY", "PIRSF", "PIRSR", "SFLD", "HAMAP", "PRINTS", "SMART"):
            assert member_use(name).level_hint == "E3", name  # a domain or family assignment
        for name in ("COILS", "MobiDB-lite", "AntiFam"):
            assert member_use(name).level_hint == "E5", name  # a region that never informs a role
        assert member_use("InterPro-N").level_hint == "E4"  # an ML-based member's domain prediction (card T268)
        assert all(member_use(name).level_hint is None for name in ("DeepTMHMM2", "TMbed", "SignalP-Euk", "Phobius"))


# --------------------------------------------------------------------------- the rows of the real run


class TestTheRows:
    def test_it_runs_no_tool_and_records_the_run(self, ingested):
        sample, report = ingested
        assert report.status == "annotated"
        run = _tool_run(report)
        assert (run.annotator, run.tool, run.tool_version, run.version_source, run.status) == (ANNOTATOR, "InterProScan", "6.0.3.0", "live", "done")
        assert run.command == []
        assert run.inputs == [
            f"interproscan/{RECORD}",
            "interproscan/interproscan.json",
            "smips/proteins.fasta.tsv.anchor_genes.csv",
            "smips/proteins.fasta",
        ]
        assert (run.keys_searched, run.keys_with_rows) == (5, 4)  # AFUA_6G09530 has no match: searched, no row
        databases = {database.name: database.version for database in run.databases}
        assert databases["InterPro"] == "110.0" and databases["Pfam"] == "38.2" and databases["PANTHER"] == "19.0"

    def test_one_domain_row_per_location_of_every_member_but_the_localization_ones(self, ingested):
        sample, _ = ingested
        proteins = {sequence_key(seq): tag for tag, seq in _proteins().items()}
        expected: set[tuple[str, str, str, int, int, str]] = set()
        for result in _json()["results"]:
            tag = proteins[sequence_key(result["sequence"])]
            for match in result["matches"]:
                release = match["signature"]["signatureLibraryRelease"]
                if release["library"] in LOCALIZATION_LIBRARIES:
                    continue
                for location in match["locations"]:
                    expected.add((tag, release["library"], match["signature"]["accession"], location["start"], location["end"], release["version"]))
        rows = [row for row in _table(sample) if row["feature_type"] == "domain"]
        got = {(r["locus_tag"], r["db_name"], r["feature_id"], int(r["q_start"]), int(r["q_end"]), r["db_version"]) for r in rows}
        assert got == expected and len(rows) == len(expected)  # MobiDB-lite's region and its sub-feature are one row
        assert {r["method"] for r in rows} == {"upstream:InterProScan@6.0.3.0"}
        assert {r["evidence_class"] for r in rows} == {"sequence_model_match"}
        assert not {r["db_name"] for r in rows} & LOCALIZATION_LIBRARIES

    def test_a_domain_row_carries_the_member_the_entry_the_scores_and_the_model_coverage(self, ingested):
        sample, _ = ingested
        pfam = {r["feature_id"]: r for r in _rows(sample, "AFUA_6G09600", "domain") if r["db_name"] == "Pfam"}
        m20 = pfam["PF01546"]
        assert (m20["q_start"], m20["q_end"], m20["score"], m20["score_kind"], m20["evalue"]) == ("80", "372", "107.0", "bitscore", "3.9e-27")
        assert m20["level_hint"] == "E3" and m20["feature_label"] == "Peptidase family M20/M25/M40"
        assert float(m20["t_coverage"]) == pytest.approx((177 - 1 + 1) / 206, abs=1e-6)  # hmmStart 1, hmmEnd 177, hmmLength 206
        q = m20["qualifiers"]
        assert (q["member"], q["interpro"], q["interpro_type"], q["signature_type"]) == ("Pfam", "IPR002933", "Family", "Family")
        assert q["fragments"] == [
            {"start": 80, "end": 204, "dc_status": "C_TERMINAL_DISC"},
            {"start": 299, "end": 372, "dc_status": "N_TERMINAL_DISC"},
        ]
        pirsr = next(r for r in _rows(sample, "AFUA_6G09600", "domain") if r["db_name"] == "PIRSR")
        assert pirsr["qualifiers"]["sites"][0]["description"] == "BINDING: Mn(2+)"
        assert [s["residue"] for s in pirsr["qualifiers"]["sites"][0]["residues"]] == ["C", "H", "E", "H"]
        coil = next(r for r in _rows(sample, "AFUA_6G09770", "domain") if r["db_name"] == "COILS")
        assert coil["level_hint"] == "E5" and coil["score"] == "" and coil["evalue"] == ""
        assert all(r["level_hint"] == "E5" for r in _rows(sample, "AFUA_6G09770", "domain") if r["db_name"] == "MobiDB-lite")

    def test_mobidb_lite_sub_features_of_one_span_are_one_row(self, ingested):
        sample, _ = ingested
        spans: dict[tuple[str, str], list[str | None]] = {}
        for result in _json()["results"]:
            for match in result["matches"]:
                if match["signature"]["signatureLibraryRelease"]["library"] != "MobiDB-lite":
                    continue
                for location in match["locations"]:
                    spans.setdefault((str(location["start"]), str(location["end"])), []).append(location.get("sequence-feature"))
        rows = [r for r in _table(sample) if r["db_name"] == "MobiDB-lite"]
        assert len(rows) == len(spans)
        for row in rows:
            qualifiers = json.loads(row["qualifiers"])
            features = spans[(row["q_start"], row["q_end"])]
            assert qualifiers.get("sequence_features", []) == sorted({f for f in features if f})
            assert qualifiers.get("locations", 1) == len(features)
        assert any(len(features) > 1 for features in spans.values())  # the fixture has such a span

    def test_the_architecture_is_ordered_non_overlapping_pfam_then_ncbifam(self, ingested):
        sample, _ = ingested
        (row,) = _rows(sample, "AFUA_6G09600", "domain_architecture")
        # PF07687 (M20_dimer, 205-298) sits in the gap of the discontinuous PF01546 (80-204, 299-372): both are kept;
        # TIGR01891 (NCBIfam, 26-371) overlaps PF01546 and is left out
        assert row["feature_id"] == "PF01546-PF07687" and row["feature_label"] == "Peptidase_M20, M20_dimer"
        assert (row["tool"], row["tool_version"], row["method"], row["level_hint"]) == ("funsuite", "0.1.0", ARCHITECTURE_METHOD, "E3")
        assert row["db_name"] == row["db_version"] == "" and row["q_start"] == ""
        assert [d["accession"] for d in row["qualifiers"]["left_out"]] == ["TIGR01891"]
        assert row["qualifiers"]["releases"] == {"NCBIFAM": "20.0", "Pfam": "38.2"}
        assert _rows(sample, "AFUA_6G09530", "domain_architecture") == []  # no Pfam or NCBIfam match, no row
        nrps = _rows(sample, "AFUA_6G09610", "domain_architecture")[0]["feature_id"].split("-")
        assert nrps[0] == "PF00501"  # AMP-binding first

    def test_go_terms_and_pathways_are_one_row_per_term_with_what_carries_it(self, ingested):
        sample, _ = ingested
        proteins = {sequence_key(seq): tag for tag, seq in _proteins().items()}
        go: dict[str, set[str]] = {}
        pathways: dict[str, set[str]] = {}
        for result in _json()["results"]:
            tag = proteins[sequence_key(result["sequence"])]
            for match in result["matches"]:
                entry = match["signature"].get("entry") or {}
                go.setdefault(tag, set()).update(x["id"] for x in entry.get("goXRefs") or [])
                pathways.setdefault(tag, set()).update(f"{x['databaseName']}:{x['id']}" for x in entry.get("pathwayXRefs") or [])
        for tag in _proteins():
            assert {r["feature_id"] for r in _rows(sample, tag, "go_term")} == go.get(tag, set()), tag
            assert {r["feature_id"] for r in _rows(sample, tag, "pathway")} == pathways.get(tag, set()), tag
        (hydrolase,) = [r for r in _rows(sample, "AFUA_6G09600", "go_term") if r["feature_id"] == "GO:0016787"]
        assert (hydrolase["db_name"], hydrolase["db_version"], hydrolase["level_hint"]) == ("InterPro", "110.0", "E3")
        assert hydrolase["feature_label"] == "hydrolase activity"
        assert hydrolase["qualifiers"] == {
            "category": "MOLECULAR_FUNCTION",
            "interpro": ["IPR002933", "IPR017439"],
            "signatures": ["NCBIFAM:TIGR01891", "PANTHER:PTHR11014", "PIRSF:PIRSF005962", "Pfam:PF01546"],
            "source": "InterPro",
        }
        (lysine,) = [r for r in _rows(sample, "AFUA_6G09600", "pathway") if r["feature_id"] == "MetaCyc:PWY-2941"]
        assert lysine["feature_label"] == "L-lysine biosynthesis II" and lysine["qualifiers"]["database"] == "MetaCyc"

    def test_smips_gives_the_anchor_type_of_its_anchor_gene(self, ingested):
        sample, report = ingested
        (row,) = _rows(sample, "AFUA_6G09610", "miner_core_call")
        assert (row["feature_id"], row["tool"], row["tool_version"], row["method"]) == ("SMIPS:NRPS", "SMIPS", "cfbd7fc", "upstream:smips@cfbd7fc")
        assert (row["evidence_class"], row["level_hint"]) == ("imported_tool_output", "E3")
        q = row["qualifiers"]
        assert (q["domain_arrangement"], q["cassis_anchor_candidate"], q["smips_genes"]) == ("A-PP-C-C", True, ["AFUA_6G09610"])
        assert [d["name"] for d in q["domains"]] == ["A", "PP", "C", "C"]
        assert [r for r in _table(sample) if r["feature_type"] == "miner_core_call"] == [
            r for r in _table(sample) if r["locus_tag"] == "AFUA_6G09610" and r["feature_type"] == "miner_core_call"
        ]
        smips = _summary(report)["smips"]
        assert (smips["status"], smips["anchor_genes"], smips["anchors_in_scope"]) == ("ingested", 1, 1)
        assert report.bgc_annotate_warnings == []  # SMIPS read this run's TSV

    def test_every_row_is_a_valid_evidence_row_of_a_type_the_vocabulary_gives_the_ingest(self, ingested):
        sample, _ = ingested
        owned = {name for name, entry in vocabulary().feature_types.items() if any(e.annotator == ANNOTATOR for e in entry.emitters)}
        rows = _table(sample)
        assert {r["feature_type"] for r in rows} == owned == {"domain", "domain_architecture", "go_term", "pathway", "miner_core_call"}
        for row in rows[:50]:
            AnnotationEvidence.create(
                **{k: (None if v == "" else v) for k, v in row.items() if k not in ("evidence_id", "bgc_ids", "qualifiers")},
                bgc_ids=row["bgc_ids"].split(";"),
                qualifiers=json.loads(row["qualifiers"]),
            )


# --------------------------------------------------------------------------- the members the run had (T316 open)


class TestTheMembers:
    def test_the_localization_members_are_counted_and_left_to_t275(self, ingested):
        _sample, report = ingested
        members = _summary(report)["members"]
        for name in ("DeepTMHMM2", "TMbed"):
            assert members[name]["status"] == "run" and members[name]["deep_learning"] is True
            assert members[name]["locations_on_scope_proteins"] == 1  # AFUA_6G09540's signal peptide
        # DeepTMHMM2 is a source of the localization annotator (spec §4.1); TMbed is not and gives no row there either
        assert members["DeepTMHMM2"]["rows"] == "none here: left to the localization annotator (T275)"
        assert members["TMbed"]["rows"] == NOT_A_LOCALIZATION_SOURCE and "card T329" in NOT_A_LOCALIZATION_SOURCE
        # the fixture holds no SignalP 6 prediction (the user's licensed copy, README): it ran and matched nothing here
        assert members["SignalP-Euk"]["status"] == "run" and members["SignalP-Euk"]["locations_on_scope_proteins"] == 0
        assert members["Phobius"]["status"] == "not_run" and "not installed" in members["Phobius"]["why"]
        assert members["Pfam"]["rows"] == "domain rows at E3, and the domain architecture"
        run = _summary(report)["run"]
        assert run["skip_deep_learning"] is False and run["deep_learning_members_run"] == DEEP_LEARNING
        assert _summary(report)["scope"] == {
            "proteins": 5,
            "found_in_the_run": 5,
            "with_a_match": 4,
            "with_interproscan_rows": 4,
            "no_match": 1,
            "proteins_of_the_run_outside_the_scope": 0,
        }

    def test_a_run_without_the_deep_learning_members_gives_the_same_rows_and_says_why(self, tmp_path, ingested):
        full_sample, _ = ingested
        data, record = _skip_deep_learning(_json(), _record())
        sample = _tree(tmp_path, data=data, record=record)
        report = _run(sample)
        assert _tool_run(report).status == "done"
        evidence = step_reports.bgc_annotate_evidence_table(ANNOTATOR)
        assert (sample / evidence).read_bytes() == (full_sample / evidence).read_bytes()  # no localization row either way
        summary = _summary(report)
        assert summary["run"]["skip_deep_learning"] is True and summary["run"]["deep_learning_members_run"] == []
        for name in DEEP_LEARNING:
            assert summary["members"][name]["status"] == "not_run"
            assert summary["members"][name]["why"].startswith("deep-learning member left out")
            assert summary["members"][name]["locations_on_scope_proteins"] == 0
        assert summary["scope"]["with_a_match"] == 4  # AFUA_6G09540 keeps its other matches

    def test_a_member_the_table_does_not_know_is_ingested_at_e3_with_a_warning(self, tmp_path):
        data = _json()
        result = next(r for r in data["results"] if r["xref"][0]["id"] == "AFUA_6G09770")
        result["matches"].append(
            {
                "signature": {"accession": "NEW0001", "type": "Domain", "signatureLibraryRelease": {"library": "NewDB", "version": "1"}, "entry": None},
                "model-ac": "NEW0001",
                "locations": [{"start": 5, "end": 50, "representative": False, "score": 12.5}],
            }
        )
        sample = _tree(tmp_path, data=data)
        report = _run(sample)
        (row,) = [r for r in _rows(sample, "AFUA_6G09770", "domain") if r["db_name"] == "NewDB"]
        assert row["level_hint"] == "E3" and row["score"] == "" and row["qualifiers"]["score"] == 12.5  # a score of no known kind
        assert any("NewDB" in w.message for w in report.bgc_annotate_warnings)

    def test_an_ml_member_domain_is_e4_and_scores_are_named_by_member(self, tmp_path):
        data = _json()
        result = next(r for r in data["results"] if r["xref"][0]["id"] == "AFUA_6G09770")
        result["matches"] += [
            {
                "signature": {"accession": "IPRN0001", "type": "Domain", "signatureLibraryRelease": {"library": "InterPro-N", "version": "1.0"}},
                "model-ac": "IPRN0001",
                "locations": [{"start": 10, "end": 90, "representative": False}],
            },
            {
                "signature": {"accession": "PS99999", "type": "Domain", "signatureLibraryRelease": {"library": "PROSITE profiles", "version": "2026_01"}},
                "model-ac": "PS99999",
                "locations": [{"start": 100, "end": 160, "representative": False, "score": 14.25}],
            },
        ]
        sample = _tree(tmp_path, data=data)
        _run(sample)
        rows = {r["db_name"]: r for r in _rows(sample, "AFUA_6G09770", "domain")}
        assert rows["InterPro-N"]["level_hint"] == "E4"
        assert (rows["PROSITE profiles"]["score"], rows["PROSITE profiles"]["score_kind"]) == ("14.25", "normalized_score")

    def test_a_panther_subfamily_and_its_go_terms_are_kept(self, tmp_path):
        data = _json()
        result = next(r for r in data["results"] if r["xref"][0]["id"] == "AFUA_6G09600")
        panther = next(m for m in result["matches"] if m["signature"]["signatureLibraryRelease"]["library"] == "PANTHER")
        panther.update(
            {"model-ac": "PTHR11014:SF63", "name": "A SUBFAMILY", "goXRefs": [{"id": "GO:0008152", "name": "metabolic process", "category": "BIOLOGICAL_PROCESS"}]}
        )
        sample = _tree(tmp_path, data=data)
        _run(sample)
        (row,) = [r for r in _rows(sample, "AFUA_6G09600", "domain") if r["db_name"] == "PANTHER"]
        assert row["feature_id"] == "PTHR11014" and row["qualifiers"]["subfamily"] == "PTHR11014:SF63"
        (go,) = [r for r in _rows(sample, "AFUA_6G09600", "go_term") if r["feature_id"] == "GO:0008152"]
        assert (go["db_name"], go["db_version"], go["qualifiers"]["source"], go["qualifiers"]["signatures"]) == (
            "PANTHER",
            "19.0",
            "PANTHER",
            ["PANTHER:PTHR11014:SF63"],
        )


# --------------------------------------------------------------------------- a run that cannot be ingested stops it


class TestTheInput:
    def test_a_gene_the_run_lacks_is_a_bgc_mining_defect_that_stops_the_annotator(self, tmp_path):
        sample = _tree(tmp_path, extra_genes={"AFUA_6G09999": "MKLPQRSTVWY"})
        report = _run(sample)
        run = _tool_run(report)
        assert report.status == "no_annotator_run" and run.status == "failed"
        assert "1 gene(s) of the consolidated BGCs have no result in the genome-wide InterProScan run" in run.reason
        assert "AFUA_6G09999" in run.reason and "BGC Mining defect" in run.reason and "never runs InterProScan" in run.reason
        assert not (sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).exists()

    def test_a_gene_whose_translation_differs_from_the_run_names_the_isoform_case(self, tmp_path):
        sample = _tree(tmp_path)
        report = json.loads((sample / step_reports.BGC_MINING_REPORT).read_text())
        gbk = list(SeqIO.parse(str(sample / step_reports.BGC_MINING_GENBANK), "genbank"))
        for feature in gbk[0].features:
            if feature.qualifiers["locus_tag"] == ["AFUA_6G09600"]:
                feature.qualifiers["translation"] = ["MKLPQRSTVWY"]
        SeqIO.write(gbk, str(sample / step_reports.BGC_MINING_GENBANK), "genbank")
        (sample / step_reports.BGC_MINING_REPORT).write_text(json.dumps(report))
        run = _tool_run(_run(sample))
        assert run.status == "failed" and "in the run under the same identifier with another sequence" in run.reason

    def test_no_run_says_what_to_do(self, tmp_path):
        run = _tool_run(_run(_tree(tmp_path, run=False)))
        assert run.status == "failed" and "BGC Mining wrote no genome-wide InterProScan run" in run.reason
        assert "leave interproscan_ingest out" in run.reason

    def test_an_unfinished_run_is_refused(self, tmp_path):
        record = _record()
        record["runs"][-1]["returncode"] = 1
        run = _tool_run(_run(_tree(tmp_path, record=record)))
        assert run.status == "failed" and "did not finish" in run.reason

    def test_a_json_changed_after_the_run_is_refused(self, tmp_path):
        sample = _tree(tmp_path)
        with open(sample / "interproscan" / "interproscan.json", "a", encoding="utf-8") as handle:
            handle.write(" ")
        run = _tool_run(_run(sample))
        assert run.status == "failed" and "changed after the run" in run.reason

    def test_a_json_of_another_release_is_refused(self, tmp_path):
        data = _json()
        data["interproscan-version"] = "6.0.2.2"
        run = _tool_run(_run(_tree(tmp_path, data=data)))
        assert run.status == "failed" and "not this run's" in run.reason

    def test_without_smips_the_run_is_ingested_and_the_summary_says_smips_did_not_run(self, tmp_path):
        sample = _tree(tmp_path, smips=False, tool_runs={})
        report = _run(sample)
        assert _tool_run(report).status == "done" and _summary(report)["smips"]["status"] == "not_run"
        assert not [r for r in _table(sample) if r["feature_type"] == "miner_core_call"]

    def test_a_smips_run_the_report_records_without_its_table_is_refused(self, tmp_path):
        run = _tool_run(_run(_tree(tmp_path, smips=False)))
        assert run.status == "failed" and "records a SMIPS run" in run.reason

    def test_smips_that_read_another_tsv_is_ingested_with_a_warning(self, tmp_path):
        sample = _tree(tmp_path)
        manifest = sample / "smips" / f"{SAMPLE}_smips_runs.json"
        data = json.loads(manifest.read_text())
        data["parameters"]["interproscan"]["tsv_sha256"] = "0" * 64
        manifest.write_text(json.dumps(data))
        report = _run(sample)
        assert _tool_run(report).status == "done" and _rows(sample, "AFUA_6G09610", "miner_core_call")
        assert any("SMIPS read another InterProScan TSV" in w.message for w in report.bgc_annotate_warnings)


# --------------------------------------------------------------------------- one sequence, every locus tag; re-ingest


class TestSequencesAndTheCache:
    def test_one_set_of_rows_per_sequence_is_reported_at_both_locus_tags(self, tmp_path):
        twin = _proteins()["AFUA_6G09600"]
        sample = _tree(tmp_path, extra_genes={"AFUA_6G09600_COPY": twin})
        report = _run(sample)
        assert _tool_run(report).status == "done" and (_tool_run(report).keys_searched, _tool_run(report).keys_with_rows) == (5, 4)
        original = [r for r in _table(sample) if r["locus_tag"] == "AFUA_6G09600"]
        copied = [r for r in _table(sample) if r["locus_tag"] == "AFUA_6G09600_COPY"]
        assert original and [r["evidence_id"] for r in original] == [r["evidence_id"] for r in copied]
        assert {r["bgc_ids"] for r in copied} == {"BGC_B"} and {r["bgc_ids"] for r in original} == {"BGC_A"}
        assert _summary(report)["rows_by_feature_type"]["domain_architecture"] == {"gene_rows": 5, "genes": 5}

    def test_two_identifiers_of_one_sequence_in_the_run_give_the_same_rows(self, tmp_path, ingested):
        full_sample, _ = ingested
        data = _json()
        result = next(r for r in data["results"] if r["xref"][0]["id"] == "AFUA_6G09600")
        result["xref"].append({"name": "AFUA_6G09600_PARALOG", "id": "AFUA_6G09600_PARALOG"})
        sample = _tree(tmp_path, data=data)
        assert _tool_run(_run(sample)).status == "done"
        evidence = step_reports.bgc_annotate_evidence_table(ANNOTATOR)
        assert (sample / evidence).read_bytes() == (full_sample / evidence).read_bytes()

    def test_a_re_ingest_adds_nothing(self, tmp_path):
        sample = _tree(tmp_path)
        first = _run(sample)
        table = (sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes()
        second = _run(sample)
        assert (sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes() == table
        cache = second.metadata["cache"][ANNOTATOR]
        assert (cache["chunks_run"], cache["chunks_reused"], cache["proteins_searched_now"]) == (0, 1, 0)
        assert cache["cache_key"] == first.metadata["cache"][ANNOTATOR]["cache_key"]
        assert _summary(second) == _summary(first)

    def test_another_run_changes_the_cache_key(self, tmp_path):
        sample = _tree(tmp_path)
        first = _run(sample).metadata["cache"][ANNOTATOR]["cache_key"]
        data = _json()
        next(r for r in data["results"] if r["xref"][0]["id"] == "AFUA_6G09770")["matches"].pop()
        _write_run(sample / "interproscan", data, _record())
        second = _run(sample).metadata["cache"][ANNOTATOR]
        assert second["cache_key"] != first and second["chunks_run"] == 1


# --------------------------------------------------------------------------- the JSON, one result at a time


class TestTheStream:
    @pytest.mark.parametrize("indent", [None, 1, 4])
    @pytest.mark.parametrize("chunk_bytes", [1024, 7000, 1 << 20])
    def test_it_yields_every_result_whatever_the_layout_and_the_chunk(self, tmp_path, indent, chunk_bytes):
        data = _json()
        path = tmp_path / "interproscan.json"
        path.write_text(json.dumps(data, indent=indent), encoding="utf-8")
        stream = RunJsonStream(path, chunk_bytes=chunk_bytes)
        assert list(stream) == data["results"]
        assert stream.header == {"interproscan-version": "6.0.3.0", "interpro-version": "110.0"}
        assert stream.results == 5 and stream.bytes == path.stat().st_size
        import hashlib

        assert stream.sha256 == hashlib.sha256(path.read_bytes()).hexdigest()
        assert stream.largest_result_chars >= max(len(json.dumps(r, separators=(",", ":"))) for r in data["results"])

    def test_non_ascii_text_split_across_chunks_is_read(self, tmp_path):
        data = {"interproscan-version": "6.0.3.0", "results": [{"sequence": "MA", "xref": [{"id": "é" * 3000}], "matches": []}]}
        path = tmp_path / "x.json"
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        assert list(RunJsonStream(path, chunk_bytes=1025)) == data["results"]

    @pytest.mark.parametrize(
        ("text", "says"),
        [
            ('{"interproscan-version": "6.0.3.0"}', "holds no"),
            ('{"results": [{"sequence": "MA"}, {"seq', "cannot be decoded"),
            ('{"results": [{"sequence": "MA"} {"sequence": "MB"}]}', "expected ','"),
            ('{"results": [1]}', "not an object"),
            ('{"results": [{"sequence": "MA"}]', "does not end"),
            ('{"results": [{"sequence": "MA"},', "truncated"),
        ],
    )
    def test_a_broken_json_is_refused(self, tmp_path, text: str, says: str):
        path = tmp_path / "x.json"
        path.write_text(text, encoding="utf-8")
        with pytest.raises(RunJsonError, match=says):
            list(RunJsonStream(path))


# --------------------------------------------------------------------------- wiring


class TestTheWiring:
    def test_it_is_built_default_and_needs_interproscan_in_bgc_mining(self):
        assert ANNOTATORS[ANNOTATOR] is InterProScanIngest and ANNOTATOR in default_annotator_names()
        assert InterProScanIngest.required_tools == () and InterProScanIngest.reads_bgc_mining_tools == ("interproscan",)
        assert ANNOTATOR in annotators_for_bgc_mining(["interproscan", "smips"])
        assert ANNOTATOR not in annotators_for_bgc_mining(["antismash", "smips"])

    def test_listing_it_without_interproscan_stops_the_parse(self):
        from test_annotation_runner import _parse_common, _WorkflowError

        with pytest.raises(_WorkflowError, match="interproscan_ingest reads the output of interproscan"):
            _parse_common({"tools": {"bgc_mining": ["antismash", "consolidate"], "bgc_annotate": ["interproscan_ingest"]}})

    def test_the_rule_declares_the_run_it_reads(self):
        from types import SimpleNamespace

        from test_annotation_runner import _parse_common

        inputs = _parse_common({"tools": {"bgc_mining": ["interproscan", "antismash", "smips", "consolidate"]}})["get_bgc_annotate_bgc_mining_inputs"]
        assert inputs(SimpleNamespace(sample="s1")) == ["results/s1/antismash", "results/s1/interproscan"]
        listed = _parse_common({"tools": {"bgc_mining": ["interproscan", "consolidate"], "bgc_annotate": ["interproscan_ingest"]}})
        assert listed["get_bgc_annotate_bgc_mining_inputs"](SimpleNamespace(sample="s1")) == ["results/s1/interproscan"]
