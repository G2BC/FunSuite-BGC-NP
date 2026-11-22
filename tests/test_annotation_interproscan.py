"""BGC Annotate: InterProScan 6 and SMIPS on the proteins of the consolidated BGCs (T268, T316; ``docs/bgc_annotate.md``
§3, §4.1, §5, §7 and §12, "The InterProScan run").

Since decision 41 (T316) the annotator ``interproscan_ingest`` runs InterProScan 6 with every installed member (the
deep-learning ones included), GO terms and pathways, then SMIPS on that run, on the proteins of the consolidated BGCs, in
chunks through the runner's cache, and assembles the run of the scope (``bgc_annotate/interproscan/``) that
``localization`` and ``transcription_factors`` read. The unit tier runs no tool: ``tests/annotation_interproscan_testkit.py``
stands in for Nextflow's and ``smips.pl``'s processes, answering with a trimmed real run of InterProScan 6.0.3.0 (every
free member plus SignalP 6, ``tests/fixtures/annotation/interproscan_ingest/``, README there) and SMIPS's table of it,
while FunSuite's own code (the run, its record, SMIPS's run, the annotator, the runner, the assembly) runs as it does for
real. These tests check: one ``domain`` row per member match location with the member's release, the architecture rule,
the GO terms, the pathways (MetaCyc and the Reactome events of fungal species only, every other cross-reference counted:
decision 41, card T325), SMIPS's anchor type, the localization members left to T275, every installed member asked for,
a run that fails or answers for fewer proteins than it was sent stopping the annotator, the run assembled from its
chunks with the same rows as one run, one set of rows per sequence reported at every locus tag, a cached re-run that runs
nothing, the JSON read one result at a time, and the workflow and web wiring.
"""

from __future__ import annotations

import csv
import json
import re
import shutil
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from funsuite_bgc_np import __version__ as funsuite_version  # the rows FunSuite makes carry the package's own version
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord
from annotation_interproscan_testkit import BUFFER_UNDERFLOW_TEXT, OTHER_ERROR_TEXT, FakeInterProScan, chunk_dirs

from funsuite_bgc_np import interproscan, step_reports
from funsuite_bgc_np.annotation_contract import sequence_key, vocabulary
from funsuite_bgc_np.bgc_annotate import ANNOTATORS, annotators_for_bgc_mining, default_annotator_names, load_scope, run_bgc_annotate
from funsuite_bgc_np.bgc_annotate import interproscan_ingest
from funsuite_bgc_np.bgc_annotate.interproscan_ingest import (
    ANNOTATOR,
    ARCHITECTURE_METHOD,
    FUNGAL_REACTOME_CODES,
    INTERPROSCAN_BATCH_SIZE,
    MEMBER_USES,
    NOT_A_FUNGUS,
    NOT_A_KEPT_DATABASE,
    NOT_A_LOCALIZATION_SOURCE,
    NOT_A_STABLE_ID,
    NOT_IN_THE_SPECIES_TABLE,
    PATHWAY_RULE_METHOD,
    REACTOME_SPECIES,
    SEARCH_SIZE_MEMBERS,
    InterProScanIngest,
    member_use,
    pathway_choice,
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
#: The deep-learning members a run asks for: DeepTMHMM2 and SignalP 6 (TMbed is not run since card T329).
DEEP_LEARNING = ["DeepTMHMM2", "SignalP-Euk"]
#: The source run of the fixture was made before card T329, with TMbed: its record and JSON hold it. The stand-in
#: InterProScan answers only for the members a run asks for, as InterProScan does, so TMbed's matches reach no run.
FIXTURE_DEEP_LEARNING = ["DeepTMHMM2", "TMbed", "SignalP-Euk"]
EVIDENCE = step_reports.bgc_annotate_evidence_table(ANNOTATOR)
#: The oracle of the pathway rule (card T325), written by hand from Reactome's species list (release 97) and NCBI
#: Taxonomy: the Reactome species whose lineage holds Fungi (taxid 4751).
FUNGAL_REACTOME = {"CAL": 5476, "PCH": 5076, "SCE": 4932, "SPO": 4896}
#: The species codes of InterPro 110.0's Reactome cross-references (``data/interpro/110.0/pathways.json`` of the
#: install), which are Reactome's 16 main species (``/data/species/main``).
INTERPRO_110_REACTOME_CODES = {
    "BTA", "CEL", "CFA", "DDI", "DME", "DRE", "GGA", "HSA", "MMU", "MTU", "PFA", "RNO", "SCE", "SPO", "SSC", "XTR"
}
#: The fixture is a real InterProScan 6.0.3.0 run made with the release's TreeGrafter script, which placed none of its 4
#: PANTHER matches (card T326): every run of it carries this note. The stand-in install has no TreeGrafter script, so no
#: cause is named (card T343's fixed script is installed by setup; the fixture predates it).
FIXTURE_PANTHER_NOTE = (
    "PANTHER: TreeGrafter placed none of the 4 PANTHER match(es) (4 sequence(s)) and assigned no subfamily: every "
    "PANTHER match carries its family only."
)


def _other_notes(report: BgcAnnotateReport) -> list[str]:
    """The run's notes but the PANTHER one every run of the fixture carries (card T326)."""
    return [w.message for w in report.bgc_annotate_warnings if not w.message.startswith("PANTHER: ")]


def _group(xref: dict[str, str]) -> tuple[str, bool]:
    """The test's own reading of one pathway cross-reference: its group and whether the rule keeps it."""
    if xref["databaseName"] == "MetaCyc":
        return "MetaCyc", True
    code = re.fullmatch(r"R-([A-Z]{3})-\d+", xref["id"]).group(1)
    return f"Reactome:{code}", code in FUNGAL_REACTOME


def _fixture_pathways() -> dict[str, dict[str, dict[str, str]]]:
    """Per locus tag, every pathway cross-reference of the fixture (``<database>:<id>`` -> the xref)."""
    proteins = {sequence_key(seq): tag for tag, seq in _proteins().items()}
    found: dict[str, dict[str, dict[str, str]]] = {}
    for result in _json()["results"]:
        tag = proteins[sequence_key(result["sequence"])]
        for match in result["matches"]:
            entry = match["signature"].get("entry") or {}
            for xref in entry.get("pathwayXRefs") or []:
                found.setdefault(tag, {})[f"{xref['databaseName']}:{xref['id']}"] = xref
    return found


def _json() -> dict[str, Any]:
    return json.loads((FIXTURE / "interproscan" / "interproscan.json").read_text(encoding="utf-8"))


def _record() -> dict[str, Any]:
    return json.loads((FIXTURE / "interproscan" / RECORD).read_text(encoding="utf-8"))


def _proteins() -> dict[str, str]:
    return {r.id: str(r.seq) for r in SeqIO.parse(str(FIXTURE / "interproscan" / "proteins.fasta"), "fasta")}


def _tree(root: Path, *, extra_genes: dict[str, str] | None = None) -> Path:
    """A results tree: the BGC Mining report and GenBank of :data:`BGCS` (``extra_genes``, locus tag -> translation,
    adds genes to BGC_B), and nothing else: the annotator runs InterProScan and SMIPS itself. The genes sit at synthetic
    coordinates: the run is tied to a protein by its sequence key, never by position."""
    sample = root / SAMPLE
    (sample / "consolidated").mkdir(parents=True, exist_ok=True)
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
        "metadata": {"tool_runs": {}},
    }
    (sample / step_reports.BGC_MINING_REPORT).write_text(json.dumps(report), encoding="utf-8")
    return sample


def _run(sample: Path, fake: FakeInterProScan | None = None, annotator: InterProScanIngest | None = None) -> BgcAnnotateReport:
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    with (fake or FakeInterProScan()).active():
        return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [annotator or InterProScanIngest()], cpus=2)


def _table(sample: Path) -> list[dict[str, str]]:
    csv.field_size_limit(10**8)
    with open(sample / EVIDENCE, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def _tool_runs(report: BgcAnnotateReport) -> dict[str, Any]:
    return {run.tool: run for run in report.tool_runs if run.annotator == ANNOTATOR}


def _tool_run(report: BgcAnnotateReport):
    return _tool_runs(report)["InterProScan"]


def _summary(report: BgcAnnotateReport) -> dict[str, Any]:
    return report.metadata["annotator_summaries"][ANNOTATOR]


def _rows(sample: Path, locus_tag: str, feature_type: str) -> list[dict[str, Any]]:
    return [
        {**row, "qualifiers": json.loads(row["qualifiers"])}
        for row in _table(sample)
        if row["locus_tag"] == locus_tag and row["feature_type"] == feature_type
    ]


def _assembled(sample: Path) -> Path:
    return sample / "bgc_annotate" / "interproscan"


def _sized_rows(sample: Path) -> list[dict[str, Any]]:
    """The rows of the table that record a search size (card T332), qualifiers parsed."""
    rows = [{**row, "qualifiers": json.loads(row["qualifiers"])} for row in _table(sample)]
    return [row for row in rows if "search_proteins" in row["qualifiers"]]


def _without_search_size(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    """The table's rows with ``search_proteins`` taken out of their qualifiers: the one value that depends on the
    chunk a protein was searched in (card T332)."""
    stripped = []
    for row in rows:
        qualifiers = json.loads(row["qualifiers"])
        qualifiers.pop("search_proteins", None)
        stripped.append({**row, "qualifiers": qualifiers})
    return stripped


def _search_sizes(fake: FakeInterProScan, proteins: dict[str, str]) -> dict[str, int]:
    """Per locus tag, the distinct sequences of the InterProScan run it was sent in: the test's own count, from the
    identifiers each run of the stand-in received (``proteins``: locus tag -> translation)."""
    return {tag: len({sequence_key(proteins[sent]) for sent in chunk}) for chunk in fake.chunks for tag in chunk}


def _as_before_t333(monkeypatch, ingest_version: str = "3") -> None:
    """Make ``interproscan_ingest`` describe itself as it did before card T333 (main before card T332: ingest version
    3): one cache key for the tool run and its reading, the reading's values among the parameters (the vocabulary was
    in neither), so the runner writes the cache main wrote."""
    describe = InterProScanIngest.describe

    def one_key(self, context):
        description = describe(self, context)
        reading = {name: value for name, value in description.reading_parameters.items() if name != "vocabulary_version"}
        return replace(
            description, parameters={**description.parameters, **reading, "ingest_version": ingest_version}, reading_parameters={}
        )

    monkeypatch.setattr(InterProScanIngest, "describe", one_key)


def _raw_files(chunk: Path) -> dict[str, bytes]:
    return {path.relative_to(chunk).as_posix(): path.read_bytes() for path in sorted(chunk.rglob("*")) if path.is_file()}


@pytest.fixture(scope="module")
def ingested(tmp_path_factory, synthetic_go_dir) -> tuple[Path, BgcAnnotateReport, FakeInterProScan]:
    sample = _tree(tmp_path_factory.mktemp("ingest"))
    fake = FakeInterProScan()
    with pytest.MonkeyPatch.context() as patch:  # a module fixture runs before the autouse one: the GO terms are checked against the small release (T483)
        patch.setenv("FUNSUITE_GO_DIR", str(synthetic_go_dir))
        return sample, _run(sample, fake), fake


# --------------------------------------------------------------------------- the fixture and the member table


class TestTheFixtureAndTheMembers:
    def test_the_fixture_is_the_run_its_record_describes(self):
        record = _record()
        assert interproscan.interproscan_run_problems(FIXTURE / "interproscan") == []
        assert record["results"]["json_bytes"] == (FIXTURE / "interproscan" / "interproscan.json").stat().st_size
        assert record["members"]["run"] == [*interproscan.DEFAULT_APPLICATIONS, "TMbed", "SignalP-Euk"]  # before T329
        assert record["members"]["deep_learning"] == FIXTURE_DEEP_LEARNING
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
    def test_it_runs_interproscan_and_smips_on_the_scope_and_records_the_runs(self, ingested):
        sample, report, fake = ingested
        assert report.status == "annotated"
        runs = _tool_runs(report)
        assert set(runs) == {"InterProScan", "SMIPS", "funsuite"}
        run = runs["InterProScan"]
        assert (run.annotator, run.tool_version, run.version_source, run.status) == (ANNOTATOR, "6.0.3.0", "live", "done")
        assert (run.keys_searched, run.keys_with_rows) == (5, 4)  # AFUA_6G09530 has no match: searched, no row
        # the command with <chunk> for each chunk's directory (every chunk's own is in its record), GO terms and pathways
        assert "--goterms" in run.command and "--pathways" in run.command and "--no-matches-api" in run.command
        assert run.command[run.command.index("--input") + 1] == "<chunk>/proteins.fasta"
        databases = {database.name: database.version for database in run.databases}
        assert databases["InterPro"] == "110.0" and databases["Pfam"] == "38.2" and databases["PANTHER"] == "19.0"
        assert (runs["SMIPS"].tool_version, runs["SMIPS"].status, runs["SMIPS"].keys_with_rows) == ("cfbd7fc", "done", 1)
        # one InterProScan run and one SMIPS run, on the five proteins of the consolidated BGCs and nothing else
        assert sorted(fake.chunks[0]) == sorted(tag for tags in BGCS.values() for tag in tags) and len(fake.chunks) == 1
        assert fake.smips_runs == 1

    def test_every_installed_member_is_asked_for_the_deep_learning_ones_included(self, ingested):
        _sample, _report, fake = ingested
        (asked,) = fake.applications
        assert asked == interproscan.expected_applications(fake.licensed())
        # the source run's members (made before card T329) but TMbed
        assert asked == [app for app in fake.record["parameters"]["applications"] if app != "TMbed"]
        assert set(DEEP_LEARNING) <= set(asked) and "TMbed" not in asked  # card T329: TMbed is never asked for

    def test_the_run_of_the_scope_is_assembled_for_the_annotators_after_it(self, ingested):
        sample, report, _fake = ingested
        run_dir = _assembled(sample)
        assert interproscan.interproscan_run_problems(run_dir) == []
        record = interproscan.load_interproscan_run(run_dir)
        assert record["scope"] == {"proteins": "the proteins of the consolidated BGCs (BGC Annotate's scope, decision 41)", "annotator": ANNOTATOR}
        assert (record["proteome"]["proteins"], record["proteome"]["sequence_keys"], record["results"]["json_results"]) == (5, 5, 5)
        assert record["members"]["run"] == [*interproscan.DEFAULT_APPLICATIONS, "SignalP-Euk"]
        assert record["members"]["deep_learning"] == DEEP_LEARNING
        assert record["members"]["not_run"]["TMbed"].startswith("not run by FunSuite: TMbed 1.0.2")  # card T329
        (chunk,) = chunk_dirs(sample)
        assert record["chunks"] == [{"chunk": chunk.name, "results_taken": 5}] and [r["chunk"] for r in record["runs"]] == [chunk.name]
        assert record["results"]["json_bytes"] == (run_dir / "interproscan.json").stat().st_size
        # InterProScan's own result objects, unchanged: the source run's for the five sequences, the matches of the
        # members the run asked for (the source run's TMbed match, made before card T329, is not among them)
        assembled = {sequence_key(r["sequence"]): r for r in RunJsonStream(run_dir / "interproscan.json")}
        for result in _json()["results"]:
            asked = [m for m in result["matches"] if m["signature"]["signatureLibraryRelease"]["library"] != "TMbed"]
            assert assembled[sequence_key(result["sequence"])]["matches"] == asked
        assert _summary(report)["run"]["dir"] == "bgc_annotate/interproscan"
        assert (_summary(report)["run"]["chunks"], _summary(report)["run"]["chunks_run_now"]) == (1, 1)

    def test_one_domain_row_per_location_of_every_member_but_the_localization_ones(self, ingested):
        sample, _report, _fake = ingested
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
        sample, _report, _fake = ingested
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
        sample, _report, _fake = ingested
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
        sample, _report, _fake = ingested
        (row,) = _rows(sample, "AFUA_6G09600", "domain_architecture")
        # PF07687 (M20_dimer, 205-298) sits in the gap of the discontinuous PF01546 (80-204, 299-372): both are kept;
        # TIGR01891 (NCBIfam, 26-371) overlaps PF01546 and is left out
        assert row["feature_id"] == "PF01546-PF07687" and row["feature_label"] == "Peptidase_M20, M20_dimer"
        assert (row["tool"], row["tool_version"], row["method"], row["level_hint"]) == ("funsuite", funsuite_version, ARCHITECTURE_METHOD, "E3")
        assert row["db_name"] == row["db_version"] == "" and row["q_start"] == ""
        assert [d["accession"] for d in row["qualifiers"]["left_out"]] == ["TIGR01891"]
        assert row["qualifiers"]["releases"] == {"NCBIFAM": "20.0", "Pfam": "38.2"}
        assert _rows(sample, "AFUA_6G09530", "domain_architecture") == []  # no Pfam or NCBIfam match, no row
        nrps = _rows(sample, "AFUA_6G09610", "domain_architecture")[0]["feature_id"].split("-")
        assert nrps[0] == "PF00501"  # AMP-binding first

    def test_go_terms_and_pathways_are_one_row_per_term_with_what_carries_it(self, ingested):
        sample, _report, _fake = ingested
        proteins = {sequence_key(seq): tag for tag, seq in _proteins().items()}
        go: dict[str, set[str]] = {}
        for result in _json()["results"]:
            tag = proteins[sequence_key(result["sequence"])]
            for match in result["matches"]:
                entry = match["signature"].get("entry") or {}
                go.setdefault(tag, set()).update(x["id"] for x in entry.get("goXRefs") or [])
        # the pathway rows are MetaCyc's and the fungal Reactome events of the cross-references (card T325)
        pathways = {tag: {k for k, x in xrefs.items() if _group(x)[1]} for tag, xrefs in _fixture_pathways().items()}
        for tag in _proteins():
            assert {r["feature_id"] for r in _rows(sample, tag, "go_term")} == go.get(tag, set()), tag
            assert {r["feature_id"] for r in _rows(sample, tag, "pathway")} == pathways.get(tag, set()), tag
        assert sum(len(ids) for ids in pathways.values()) == 36 and len(_fixture_pathways()["AFUA_6G09610"]) == 209
        (hydrolase,) = [r for r in _rows(sample, "AFUA_6G09600", "go_term") if r["feature_id"] == "GO:0016787"]
        assert (hydrolase["db_name"], hydrolase["db_version"], hydrolase["level_hint"]) == ("InterPro", "110.0", "E3")
        assert hydrolase["feature_label"] == "hydrolase activity"
        assert hydrolase["qualifiers"] == {
            "category": "MOLECULAR_FUNCTION",
            "interpro": ["IPR002933", "IPR017439"],
            "signatures": ["NCBIFAM:TIGR01891", "PANTHER:PTHR11014", "PIRSF:PIRSF005962", "Pfam:PF01546"],
            "source": "InterPro",
            # the runner's GO check (T483): the term against the pinned release (here the small one of tests/go_testkit.py)
            "go_primary_id": "GO:0016787",
            "go_name": "hydrolase activity",
            "go_status": "current",
            "go_release": "2026-08-05",
            "go_check_method": "funsuite-heuristic:go-hygiene",
        }
        (lysine,) = [r for r in _rows(sample, "AFUA_6G09600", "pathway") if r["feature_id"] == "MetaCyc:PWY-2941"]
        assert lysine["feature_label"] == "L-lysine biosynthesis II" and lysine["qualifiers"]["database"] == "MetaCyc"
        assert lysine["qualifiers"]["selected_by"] == PATHWAY_RULE_METHOD == "funsuite-heuristic:fungal-pathways"
        assert "species_code" not in lysine["qualifiers"]

    def test_smips_gives_the_anchor_type_of_its_anchor_gene(self, ingested):
        sample, report, _fake = ingested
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
        assert (smips["anchor_genes"], smips["anchor_types"], smips["genes_with_rows"]) == (1, {"NRPS": 1}, ["AFUA_6G09610"])
        assert smips["method"] == ["upstream:smips@cfbd7fc"]
        assert [w.message for w in report.bgc_annotate_warnings] == [FIXTURE_PANTHER_NOTE]
        # SMIPS read the chunk's run: the rows of its five members, copied from the run's TSV
        (chunk,) = chunk_dirs(sample)
        smips_record = json.loads((chunk / "smips" / f"{SAMPLE}_smips_runs.json").read_text())
        assert smips_record["parameters"]["interproscan"]["mode"] == "run"
        assert smips_record["runs"][0]["rows"] > 0 and smips_record["runs"][0]["rows_other_members"] > 0

    def test_every_row_is_a_valid_evidence_row_of_a_type_the_vocabulary_gives_the_ingest(self, ingested):
        sample, _report, _fake = ingested
        owned = {name for name, entry in vocabulary().feature_types.items() if any(e.annotator == ANNOTATOR for e in entry.emitters)}
        rows = _table(sample)
        assert {r["feature_type"] for r in rows} == owned == {"domain", "domain_architecture", "go_term", "pathway", "miner_core_call"}
        for row in rows[:50]:
            AnnotationEvidence.create(
                **{k: (None if v == "" else v) for k, v in row.items() if k not in ("evidence_id", "bgc_ids", "qualifiers")},
                bgc_ids=row["bgc_ids"].split(";"),
                qualifiers=json.loads(row["qualifiers"]),
            )


# --------------------------------------------------------------------------- the pathway rule (card T325)


class TestThePathwayRule:
    """Decision 41 (card T325): a ``pathway`` row for a MetaCyc pathway and for a Reactome event of a fungal species,
    the species read from the event's stable id; every other cross-reference InterPro gives is counted, never a row."""

    @pytest.mark.parametrize(
        ("database", "identifier", "expected"),
        [
            ("MetaCyc", "PWY-2941", ("MetaCyc", True, None)),
            ("Reactome", "R-SCE-5423646", ("Reactome:SCE", True, None)),
            ("Reactome", "R-SPO-181430", ("Reactome:SPO", True, None)),
            ("Reactome", "R-SCE-5423646.3", ("Reactome:SCE", True, None)),  # the FAQ's optional version
            ("reactome", "R-CAL-1", ("Reactome:CAL", True, None)),  # a fungus with no event in release 97
            ("Reactome", "R-HSA-5423646", ("Reactome:HSA", False, NOT_A_FUNGUS)),
            ("Reactome", "R-DDI-9673163", ("Reactome:DDI", False, NOT_A_FUNGUS)),  # an amoeba, not a fungus
            ("Reactome", "R-XYZ-1", ("Reactome:XYZ", False, NOT_IN_THE_SPECIES_TABLE)),
            ("Reactome", "R-HSA", ("Reactome:?", False, NOT_A_STABLE_ID)),
            ("Reactome", "5423646", ("Reactome:?", False, NOT_A_STABLE_ID)),
            ("KEGG", "00010", ("KEGG", False, NOT_A_KEPT_DATABASE)),
        ],
    )
    def test_the_rule_reads_the_species_from_the_stable_id(self, database, identifier, expected):
        assert pathway_choice(database, identifier) == expected

    def test_the_species_table_holds_interpros_codes_and_the_fungi_ncbi_places_under_fungi(self):
        assert {code: s.ncbi_taxon for code, s in REACTOME_SPECIES.items() if s.fungal} == FUNGAL_REACTOME
        assert set(FUNGAL_REACTOME_CODES) == set(FUNGAL_REACTOME)
        assert INTERPRO_110_REACTOME_CODES <= set(REACTOME_SPECIES)
        assert set(REACTOME_SPECIES) == INTERPRO_110_REACTOME_CODES | set(FUNGAL_REACTOME)
        assert (REACTOME_SPECIES["SCE"].name, REACTOME_SPECIES["SPO"].name) == ("Saccharomyces cerevisiae", "Schizosaccharomyces pombe")
        assert all(re.fullmatch(r"[A-Z]{3}", code) for code in REACTOME_SPECIES)

    def test_a_reactome_row_names_its_species_and_the_rule(self, ingested):
        sample, _report, _fake = ingested
        rows = _rows(sample, "AFUA_6G09610", "pathway")
        assert rows and {r["qualifiers"]["species_code"] for r in rows} == {"SCE", "SPO"}
        sce = next(r for r in rows if r["qualifiers"]["species_code"] == "SCE")
        assert sce["feature_id"].startswith("Reactome:R-SCE-") and sce["qualifiers"]["database"] == "Reactome"
        assert (sce["qualifiers"]["species"], sce["qualifiers"]["ncbi_taxon"]) == ("Saccharomyces cerevisiae", 4932)
        assert sce["qualifiers"]["selected_by"] == PATHWAY_RULE_METHOD
        # the row stays InterPro's fact: the rule chose it, the method is upstream's
        assert (sce["method"], sce["db_name"], sce["db_version"], sce["level_hint"]) == ("upstream:InterProScan@6.0.3.0", "InterPro", "110.0", "E3")

    def test_every_cross_reference_is_a_row_or_counted_in_the_summary(self, ingested):
        sample, report, _fake = ingested
        expected: dict[str, dict[str, Any]] = {}
        for tag, xrefs in _fixture_pathways().items():
            for xref in xrefs.values():
                group, kept = _group(xref)
                entry = expected.setdefault(group, {"kept": kept, "cross_references": 0, "genes": set()})
                entry["cross_references"] += 1
                entry["genes"].add(tag)
        pathways = _summary(report)["pathways"]
        assert {g: (e["kept"], e["cross_references"], e["genes"]) for g, e in pathways["by_group"].items()} == {
            g: (e["kept"], e["cross_references"], len(e["genes"])) for g, e in expected.items()
        }
        assert pathways["cross_references"] == 255 == pathways["kept"] + pathways["left_out"]
        rows = [r for r in _table(sample) if r["feature_type"] == "pathway"]
        assert pathways["kept"] == len(rows) == 36 == _summary(report)["rows_by_feature_type"]["pathway"]["gene_rows"]
        assert (pathways["genes_with_cross_references"], pathways["genes_with_rows"]) == (3, 3)
        human = pathways["by_group"]["Reactome:HSA"]
        assert (human["species"], human["ncbi_taxon"], human["fungal"], human["why"]) == ("Homo sapiens", 9606, False, NOT_A_FUNGUS)
        assert "why" not in pathways["by_group"]["MetaCyc"] and pathways["by_group"]["Reactome:SPO"]["fungal"] is True
        assert pathways["method"] == PATHWAY_RULE_METHOD and pathways["fungal_reactome_species"]["SCE"] == "Saccharomyces cerevisiae"
        assert "release 97" in pathways["reactome_species"] and "Fungi (taxid 4751)" in pathways["reactome_species"]
        # the kept groups first, then the others by count
        assert list(pathways["by_group"])[:3] == ["Reactome:SCE", "Reactome:SPO", "MetaCyc"]
        assert _other_notes(report) == []  # every cross-reference of a real run is placed: no pathway note

    def test_a_cross_reference_the_rule_cannot_place_is_counted_and_noted(self, tmp_path):
        data = _json()
        result = next(r for r in data["results"] if r["xref"][0]["id"] == "AFUA_6G09770")
        entry = next(m["signature"]["entry"] for m in result["matches"] if (m["signature"].get("entry") or {}).get("pathwayXRefs"))
        entry["pathwayXRefs"] += [
            {"name": "A new species' event", "databaseName": "Reactome", "id": "R-XYZ-1"},
            {"name": "No stable id", "databaseName": "Reactome", "id": "1234"},
            {"name": "Glycolysis", "databaseName": "KEGG", "id": "00010"},
        ]
        sample = _tree(tmp_path)
        report = _run(sample, FakeInterProScan(data=data))
        ids = {r["feature_id"] for r in _rows(sample, "AFUA_6G09770", "pathway")}
        assert not ids & {"Reactome:R-XYZ-1", "Reactome:1234", "KEGG:00010"}
        groups = _summary(report)["pathways"]["by_group"]
        assert (groups["Reactome:XYZ"]["why"], groups["Reactome:XYZ"]["cross_references"]) == (NOT_IN_THE_SPECIES_TABLE, 1)
        assert "species" not in groups["Reactome:XYZ"]
        assert groups["Reactome:?"]["why"] == NOT_A_STABLE_ID and groups["KEGG"]["why"] == NOT_A_KEPT_DATABASE
        (note,) = _other_notes(report)
        assert "cannot place: KEGG (1), Reactome:? (1), Reactome:XYZ (1); they are left out and counted" in note
        assert "Reactome:HSA" not in note  # the rule at work is no note

    def test_rows_of_another_pathway_rule_are_never_served_and_the_kept_run_is_read_again(self, tmp_path, monkeypatch):
        sample = _tree(tmp_path)
        first = _run(sample)
        before = first.metadata["cache"][ANNOTATOR]
        manifest = json.loads((sample / "bgc_annotate" / "cache" / ANNOTATOR / "manifest.json").read_text())
        reading = manifest["reading_parameters"]
        assert reading == interproscan_ingest.reading_parameters() and manifest["reading_key"] == before["reading_key"]
        assert reading["pathway_rule"] == interproscan_ingest.PATHWAY_RULE_TEXT
        assert reading["fungal_reactome_codes"] == list(FUNGAL_REACTOME_CODES)
        assert (reading["ingest_version"], reading["vocabulary_version"]) == ("4", vocabulary().version)
        assert not set(manifest["parameters"]) & set(reading)  # the cache key holds the tool run alone (card T333)
        (chunk,) = chunk_dirs(sample)
        raw = _raw_files(chunk)
        run_files = {name: (_assembled(sample) / name).read_bytes() for name in ("interproscan.json", "interproscan.tsv", "proteins.fasta", RECORD)}
        # the same tool run, read by another rule (here: human events kept too): the same cache key, another reading
        # key, so the chunk's kept InterProScan and SMIPS runs are read again and neither tool runs (card T333)
        species = {**REACTOME_SPECIES, "HSA": REACTOME_SPECIES["HSA"]._replace(fungal=True)}
        monkeypatch.setattr(interproscan_ingest, "REACTOME_SPECIES", species)
        monkeypatch.setattr(interproscan_ingest, "FUNGAL_REACTOME_CODES", (*FUNGAL_REACTOME_CODES, "HSA"))
        monkeypatch.setattr(interproscan_ingest, "PATHWAY_RULE_TEXT", interproscan_ingest.PATHWAY_RULE_TEXT + " (and HSA)")
        fake = FakeInterProScan()
        second = _run(sample, fake)
        cache = second.metadata["cache"][ANNOTATOR]
        assert fake.chunks == [] and fake.smips_runs == 0
        assert cache["cache_key"] == before["cache_key"] and cache["reading_key"] != before["reading_key"]
        assert (cache["chunks_run"], cache["chunks_reused"], cache["chunks_reread"], cache["proteins_reread"]) == (0, 0, 1, 5)
        assert any(r["qualifiers"]["species_code"] == "HSA" for r in _rows(sample, "AFUA_6G09610", "pathway"))
        assert chunk_dirs(sample) == [chunk] and _raw_files(chunk) == raw  # read, never rewritten
        assert {name: (_assembled(sample) / name).read_bytes() for name in run_files} == run_files
        # the rows a run of InterProScan read by that rule makes, byte for byte
        fresh = _tree(tmp_path / "fresh")
        _run(fresh)
        assert (sample / EVIDENCE).read_bytes() == (fresh / EVIDENCE).read_bytes()


# --------------------------------------------------------------------------- the members the run had (T316 open)


class TestTheMembers:
    def test_the_localization_members_are_counted_and_left_to_t275(self, ingested):
        _sample, report, _fake = ingested
        members = _summary(report)["members"]
        assert members["DeepTMHMM2"]["status"] == "run" and members["DeepTMHMM2"]["deep_learning"] is True
        assert members["DeepTMHMM2"]["locations_on_scope_proteins"] == 1  # AFUA_6G09540's signal peptide
        # DeepTMHMM2 is a source of the localization annotator (spec §4.1)
        assert members["DeepTMHMM2"]["rows"] == "none here: left to the localization annotator"
        # TMbed is not run (decision 41, card T329): the summary says why, and nothing of it reaches the run
        tmbed = members["TMbed"]
        assert tmbed["status"] == "not_run" and tmbed["why"].startswith("not run by FunSuite: TMbed 1.0.2")
        assert tmbed["locations_on_scope_proteins"] == 0
        # a localization member found in a JSON that spec §4.1 does not name is counted, never a row (FunSuite runs none)
        assert NOT_A_LOCALIZATION_SOURCE.startswith("none: not a localization source of spec §4.1")
        assert "interproscan.NOT_OFFERED" in NOT_A_LOCALIZATION_SOURCE
        # the fixture holds no SignalP 6 prediction (the user's licensed copy, README): it ran and matched nothing here
        assert members["SignalP-Euk"]["status"] == "run" and members["SignalP-Euk"]["locations_on_scope_proteins"] == 0
        assert members["Phobius"]["status"] == "not_run" and "not chosen at setup" in members["Phobius"]["why"]
        assert members["Pfam"]["rows"] == "domain rows at E3, and the domain architecture"
        assert _summary(report)["run"]["deep_learning_members_run"] == DEEP_LEARNING
        assert _summary(report)["scope"] == {"proteins": 5, "found_in_the_run": 5, "with_a_match": 4, "with_interproscan_rows": 4, "no_match": 1}

    def test_a_licensed_member_not_installed_is_not_asked_for_and_says_why(self, tmp_path, ingested):
        full_sample, _report, _fake = ingested
        record = _record()
        record["tool_version"]["licensed"] = {}  # the user installed no SignalP 6
        fake = FakeInterProScan(record=record)
        sample = _tree(tmp_path)
        report = _run(sample, fake)
        assert _tool_run(report).status == "done" and "SignalP-Euk" not in fake.applications[0]
        assert (sample / EVIDENCE).read_bytes() == (full_sample / EVIDENCE).read_bytes()  # no localization row either way
        signalp = _summary(report)["members"]["SignalP-Euk"]
        assert signalp["status"] == "not_run" and signalp["rows"] == "none: the run did not have this member" and signalp["why"]
        assert _summary(report)["run"]["deep_learning_members_run"] == ["DeepTMHMM2"]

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
        sample = _tree(tmp_path)
        report = _run(sample, FakeInterProScan(data=data))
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
        sample = _tree(tmp_path)
        # InterPro-N is no member FunSuite runs: the stand-in serves its match anyway, as a run's JSON that holds it
        _run(sample, FakeInterProScan(data=data, serve_unasked=True))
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
        sample = _tree(tmp_path)
        _run(sample, FakeInterProScan(data=data))
        (row,) = [r for r in _rows(sample, "AFUA_6G09600", "domain") if r["db_name"] == "PANTHER"]
        assert row["feature_id"] == "PTHR11014" and row["qualifiers"]["subfamily"] == "PTHR11014:SF63"
        (go,) = [r for r in _rows(sample, "AFUA_6G09600", "go_term") if r["feature_id"] == "GO:0008152"]
        assert (go["db_name"], go["db_version"], go["qualifiers"]["source"], go["qualifiers"]["signatures"]) == (
            "PANTHER",
            "19.0",
            "PANTHER",
            ["PANTHER:PTHR11014:SF63"],
        )


# --------------------------------------------------------------------------- PANTHER subfamilies (card T326)


class TestPantherSubfamilies:
    """Card T326: InterProScan 6.0.3.0's TreeGrafter step assigns no PANTHER subfamily (``interproscan.TREEGRAFTER_DEFECT``).
    The run of the scope records what TreeGrafter gave its PANTHER matches, the summary repeats it, and a run that placed
    none says so in a note: a reader of subfamilies is never left to infer it from qualifiers that are absent."""

    FIXTURE_PANTHER = {
        "ran": True,
        "matches": 4,
        "sequences": 4,
        "placed_by_treegrafter": 0,
        "with_subfamily": 0,
        "distinct_subfamilies": 0,
        "status": "none_placed",
        "statement": FIXTURE_PANTHER_NOTE.removeprefix("PANTHER: "),
        "known_cause": None,
    }

    def test_the_fixture_run_placed_nothing_and_says_so(self, ingested):
        sample, report, _fake = ingested
        # the oracle: the fixture's own JSON, a real 6.0.3.0 run, read by the test
        panther = [
            m for r in _json()["results"] for m in r["matches"] if m["signature"]["signatureLibraryRelease"]["library"] == "PANTHER"
        ]
        assert len(panther) == 4
        assert all(m["model-ac"] == m["signature"]["accession"] and not m.get("ancestralNode") for m in panther)
        assert _summary(report)["panther_subfamilies"] == self.FIXTURE_PANTHER
        assert interproscan.load_interproscan_run(_assembled(sample))["results"]["panther"] == self.FIXTURE_PANTHER
        (chunk,) = chunk_dirs(sample)
        chunk_record = interproscan.load_interproscan_run(chunk)
        assert chunk_record["results"]["panther"] == self.FIXTURE_PANTHER
        assert chunk_record["tool_version"]["treegrafter_script_sha256"] is None  # the stand-in install has no script
        rows = [json.loads(r["qualifiers"]) for r in _table(sample) if r["feature_type"] == "domain" and r["db_name"] == "PANTHER"]
        assert len(rows) == 4 and not any(k in q for q in rows for k in ("subfamily", "ancestral_node", "graft_point", "protein_class"))
        assert [w.message for w in report.bgc_annotate_warnings] == [FIXTURE_PANTHER_NOTE]

    def test_the_script_known_to_place_nothing_is_named_as_the_cause(self, tmp_path, monkeypatch):
        monkeypatch.setattr(interproscan, "treegrafter_script_sha256", lambda install: interproscan.TREEGRAFTER_DEFECT_SHA256)
        sample = _tree(tmp_path)
        report = _run(sample)
        panther = _summary(report)["panther_subfamilies"]
        assert panther == {**self.FIXTURE_PANTHER, "known_cause": interproscan.TREEGRAFTER_DEFECT}
        assert [w.message for w in report.bgc_annotate_warnings] == [f"{FIXTURE_PANTHER_NOTE} {interproscan.TREEGRAFTER_DEFECT}"]
        (chunk,) = chunk_dirs(sample)
        sha = interproscan.load_interproscan_run(chunk)["tool_version"]["treegrafter_script_sha256"]
        assert sha == interproscan.TREEGRAFTER_DEFECT_SHA256
        assert interproscan.load_interproscan_run(_assembled(sample))["tool_version"]["treegrafter_script_sha256"] == sha

    def test_subfamilies_treegrafter_assigned_are_counted_and_need_no_note(self, tmp_path):
        data = _json()
        result = next(r for r in data["results"] if r["xref"][0]["id"] == "AFUA_6G09600")
        panther = next(m for m in result["matches"] if m["signature"]["signatureLibraryRelease"]["library"] == "PANTHER")
        panther.update(
            {
                "model-ac": "PTHR11014:SF63",
                "name": "A SUBFAMILY",
                "ancestralNode": "PTN000123456",
                "graftPoint": "PTN000123456",
                "proteinClass": "PC00121",
            }
        )
        sample = _tree(tmp_path)
        report = _run(sample, FakeInterProScan(data=data))
        summary = _summary(report)["panther_subfamilies"]
        assert (summary["status"], summary["with_subfamily"], summary["placed_by_treegrafter"], summary["matches"]) == ("assigned", 1, 1, 4)
        assert summary["statement"] == (
            "TreeGrafter assigned a subfamily to 1 of the 4 PANTHER match(es) (1 distinct subfamily(ies); 1 placed)."
        )
        assert report.bgc_annotate_warnings == []
        (row,) = [r for r in _rows(sample, "AFUA_6G09600", "domain") if r["db_name"] == "PANTHER"]
        q = row["qualifiers"]
        assert (q["subfamily"], q["subfamily_name"], q["ancestral_node"], q["graft_point"], q["protein_class"]) == (
            "PTHR11014:SF63",
            "A SUBFAMILY",
            "PTN000123456",
            "PTN000123456",
            "PC00121",
        )

    def test_a_cached_re_run_says_the_same_without_running_interproscan(self, tmp_path):
        sample = _tree(tmp_path)
        first = _run(sample)
        fake = FakeInterProScan()
        second = _run(sample, fake)
        assert fake.chunks == []
        assert _summary(second)["panther_subfamilies"] == _summary(first)["panther_subfamilies"] == self.FIXTURE_PANTHER
        assert [w.message for w in second.bgc_annotate_warnings] == [FIXTURE_PANTHER_NOTE]

    def test_a_chunk_recorded_before_t326_is_served_and_counted_from_its_results(self, tmp_path):
        # T326 changed no row, so it left the cache key as T325's: a chunk whose record lacks ``results.panther`` and the
        # script's sha256 is served under its key, and the run of the scope counts its PANTHER matches itself. (Card T343
        # then put the script in the key: the next test.)
        sample = _tree(tmp_path)
        first = _run(sample)
        (chunk,) = chunk_dirs(sample)
        path = interproscan.interproscan_run_manifest_path(chunk, SAMPLE)
        record = json.loads(path.read_text())
        del record["results"]["panther"], record["tool_version"]["treegrafter_script_sha256"]
        path.write_text(json.dumps(record, indent=2))
        fake = FakeInterProScan()
        second = _run(sample, fake)
        assert fake.chunks == [] and second.metadata["cache"][ANNOTATOR]["cache_key"] == first.metadata["cache"][ANNOTATOR]["cache_key"]
        assert _summary(second)["panther_subfamilies"] == self.FIXTURE_PANTHER

    def test_the_treegrafter_script_is_in_the_cache_key(self, tmp_path, monkeypatch):
        """Card T343 (board decision 42): ``funsuite setup`` puts upstream's fixed TreeGrafter script in place of the
        release's, and the script's sha256 (with its commit) is in the cache key, so no chunk made with the release's
        script is served: InterProScan runs once more on every protein, and the chunk's record names the fix."""
        release, fixed = interproscan.TREEGRAFTER_DEFECT_SHA256, interproscan.TREEGRAFTER_FIX_SHA256

        def script(digest: str) -> None:
            # the install's script, as describe() (the key) and the run's record read it
            monkeypatch.setattr(interproscan_ingest, "treegrafter_script_sha256", lambda install: digest)
            monkeypatch.setattr(interproscan, "treegrafter_script_sha256", lambda install: digest)

        sample = _tree(tmp_path)
        manifest = sample / "bgc_annotate" / "cache" / ANNOTATOR / "manifest.json"
        script(release)
        first = _run(sample)
        stored = json.loads(manifest.read_text())
        assert stored["parameters"]["treegrafter_script"] == {
            "sha256": release,
            "commit": interproscan.INTERPROSCAN_COMMIT,
        }
        # the script changes the tool's output, so it is in the tool run's key (card T333's cache key), never in the
        # reading key: a reading of the kept raw files cannot stand for a run with another script
        assert "treegrafter_script" not in stored["reading_parameters"]
        assert "treegrafter_script" not in interproscan_ingest.reading_parameters()
        assert _summary(first)["panther_subfamilies"]["known_cause"] == interproscan.TREEGRAFTER_DEFECT
        assert _summary(first)["unreleased_patch"] is None  # the release's own script: nothing patched
        script(fixed)
        fake = FakeInterProScan()
        second = _run(sample, fake)
        cache = second.metadata["cache"][ANNOTATOR]
        assert cache["cache_key"] != first.metadata["cache"][ANNOTATOR]["cache_key"]
        assert cache["reading_key"] == first.metadata["cache"][ANNOTATOR]["reading_key"]
        assert (cache["chunks_run"], cache["chunks_reused"], cache["chunks_reread"], len(fake.chunks)) == (1, 0, 0, 1)
        assert sorted(fake.chunks[0]) == sorted(_proteins())  # every protein of the scope, searched again
        assert json.loads(manifest.read_text())["parameters"]["treegrafter_script"] == {
            "sha256": fixed,
            "commit": "3c7942bd927886987d52f1dec06bf46a03521366",
        }
        chunk = next(d for d in chunk_dirs(sample) if interproscan.load_interproscan_run(d)["tool_version"]["treegrafter_script_sha256"] == fixed)
        assert interproscan.load_interproscan_run(chunk)["tool_version"]["treegrafter_script_commit"] == interproscan.TREEGRAFTER_FIX_COMMIT
        # the fixture's run placed nothing (a real 6.0.3.0 run): said, with no cause named for the fix
        assert _summary(second)["panther_subfamilies"] == self.FIXTURE_PANTHER
        # T488 (comparison row A01): the report names the patch as an unreleased upstream patch on 6.0.3.0
        patch = _summary(second)["unreleased_patch"]
        assert patch == interproscan.treegrafter_patch({"treegrafter_script_sha256": fixed})
        assert (patch["base_release"], patch["status"], patch["file"]) == ("6.0.3.0", "unreleased upstream patch", "bin/treegrafter.py")
        assert patch["commit"].startswith("3c7942b") and patch["pull_request"].endswith("/pull/360")
        assert "unreleased upstream patch" in patch["statement"] and "3c7942b" in patch["statement"] and "6.0.3.0" in patch["statement"]
        # and the same script again: served
        fake = FakeInterProScan()
        third = _run(sample, fake)
        assert fake.chunks == [] and third.metadata["cache"][ANNOTATOR]["cache_key"] == cache["cache_key"]


# --------------------------------------------------------------------------- a run that cannot be ingested stops it


class TestTheInput:
    def test_a_protein_the_run_answers_nothing_for_stops_the_annotator(self, tmp_path):
        sample = _tree(tmp_path)
        report = _run(sample, FakeInterProScan(drop=["AFUA_6G09770"]))
        run = _tool_run(report)
        assert report.status == "no_annotator_run" and run.status == "failed"
        assert "1 gene(s) of the consolidated BGCs have no result in the InterProScan run" in run.reason
        assert "AFUA_6G09770" in run.reason and "Run funsuite bgc-annotate again" in run.reason
        assert not (sample / EVIDENCE).exists() and not _assembled(sample).exists()

    def test_no_install_says_what_to_do(self, tmp_path):
        run = _tool_run(_run(_tree(tmp_path), FakeInterProScan(installed=False)))
        assert run.status == "failed" and "InterProScan is not installed (funsuite setup --tools interproscan)" in run.reason

    def test_a_failed_run_fails_the_annotator_and_no_run_is_left_to_read(self, tmp_path):
        sample = _tree(tmp_path)
        stale = _assembled(sample)
        stale.mkdir(parents=True)
        (stale / RECORD).write_text(json.dumps(_record()))  # an earlier step run's: never read
        report = _run(sample, FakeInterProScan(fail=True))
        run = _tool_run(report)
        assert run.status == "failed" and "InterProScan failed (exit code 1" in run.reason
        assert not stale.exists()

    def test_a_json_of_another_release_is_refused(self, tmp_path):
        data = _json()
        data["interproscan-version"] = "6.0.2.2"
        run = _tool_run(_run(_tree(tmp_path), FakeInterProScan(data=data)))
        assert run.status == "failed" and "not this run's" in run.reason

    def test_a_failed_smips_run_fails_the_annotator(self, tmp_path):
        sample = _tree(tmp_path)
        fake = FakeInterProScan(smips_fail=True)
        report = _run(sample, fake)
        assert _tool_run(report).status == "failed" and "smips.pl failed (exit code 2)" in _tool_run(report).reason
        assert len(fake.chunks) == 1 and not _assembled(sample).exists()

    def test_a_smips_anchor_of_a_gene_the_run_was_not_given_is_refused(self, tmp_path):
        rows = (FIXTURE / "smips" / "proteins.fasta.tsv.anchor_genes.csv").read_text().splitlines(keepends=True)
        fake = FakeInterProScan()
        sample = _tree(tmp_path)
        original = fake._smips_process

        def answer_for_another_gene(cmd, log_path, cwd, env=None, *, limit):
            returned = original(cmd, log_path, cwd, env, limit=limit)
            anchors = Path(f"{cmd[-1]}.anchor_genes.csv")
            anchors.write_text(anchors.read_text() + rows[-1].replace("AFUA_6G09610", "AFUA_6G09611"))
            return returned

        fake._smips_process = answer_for_another_gene
        run = _tool_run(_run(sample, fake))
        assert run.status == "failed" and "SMIPS names AFUA_6G09611, a gene the InterProScan run it read was not given" in run.reason


# --------------------------------------------------------------------------- a run Nextflow's splitFasta race killed (card T726)


class TestARunThatDiedOfNextflowsBufferUnderflow:
    """Card T726: five InterProScan members call ``splitFasta(by: batch_size, file: true)`` on the same FASTA in one Nextflow session and
    share one cache marker file that Nextflow writes and reads without a lock, so a run can die of ``ERROR ~ Buffer underflow.``. The
    chunk is run again once in a new session, and only for that error. The stand-in Nextflow prints the lines of a real failed log
    (the curated-batch Starship SSB000288.1) and leaves a failed session's work directory, ``-log`` file and ``.nextflow``; no real
    InterProScan run could be made, because the race cannot be triggered on demand."""

    def test_the_chunk_is_run_again_once_and_the_rows_are_those_of_a_clean_run(self, tmp_path):
        clean_sample = _tree(tmp_path / "clean")
        clean = _run(clean_sample, FakeInterProScan())
        sample = _tree(tmp_path / "retried")
        fake = FakeInterProScan(fail_first=1)
        report = _run(sample, fake)
        assert _tool_run(report).status == "done" and len(fake.chunks) == 2 and fake.chunks[0] == fake.chunks[1]  # the same proteins, twice
        assert _table(sample) == _table(clean_sample)  # rows identical to a clean run's
        assert report.metadata["cache"][ANNOTATOR]["cache_key"] == clean.metadata["cache"][ANNOTATOR]["cache_key"]  # the retry is in no key
        [chunk] = chunk_dirs(sample)
        record = json.loads(next(chunk.glob(f"*{RECORD[len(SAMPLE):]}")).read_text(encoding="utf-8"))
        [retry] = record["retries"]
        assert (retry["attempt"], retry["reason"], retry["signature"]) == (1, "nextflow_buffer_underflow", "ERROR ~ Buffer underflow.")
        assert "subworkflows/cath/main.nf' at line: 18" in retry["check_script"] and retry["join_mismatch"] is True and retry["returncode"] == 1
        assert retry["log"] == "interproscan.log" and "ERROR ~ Buffer underflow." in retry["log_tail"]
        assert retry["nextflow_log"] == "interproscan_nextflow.attempt1.log" and (chunk / retry["nextflow_log"]).read_text() == "nextflow log of attempt 1\n"
        [run] = record["runs"]
        assert (run["returncode"], run["attempt"]) == (0, 2) and "reason" not in run
        assert interproscan.interproscan_run_problems(chunk) == []  # a failed attempt is no run of the record
        log = (chunk / "interproscan.log").read_text(encoding="utf-8")
        assert sum(line.startswith("$ ") for line in log.splitlines()) == 2 and "ERROR ~ Buffer underflow." in log and "attempt 1 died of Nextflow's Buffer underflow" in log
        assert not (chunk / "interproscan_work").exists() and not (chunk / ".nextflow").exists()  # nothing of the failed session is left or reused
        assert not fake.work_dirs[0].exists()

    def test_it_is_said_in_the_summary_the_log_and_the_assembled_run(self, tmp_path):
        sample = _tree(tmp_path)
        lines: list[str] = []
        scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
        with FakeInterProScan(fail_first=1).active():
            report = run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [InterProScanIngest()], cpus=2, log=lines.append)
        [chunk] = chunk_dirs(sample)
        retries = _summary(report)["run"]["retries"]
        assert [(r["chunk"], r["attempt"], r["reason"]) for r in retries] == [(chunk.name, 1, "nextflow_buffer_underflow")]
        assert retries[0]["signature"] == "ERROR ~ Buffer underflow." and retries[0]["join_mismatch"] is True
        assert "log_tail" not in retries[0]  # the full entry, with the log, is in the run's record
        assert _other_notes(report) == []  # the log says it, never a report warning (the user, 2026-11-07: "only log")
        [line] = [line for line in lines if "after Nextflow's Buffer underflow in" in line]
        assert line.startswith(f"{ANNOTATOR}: InterProScan retried once after Nextflow's Buffer underflow in 1 chunk(s)") and chunk.name in line
        assembled = json.loads((_assembled(sample) / RECORD).read_text(encoding="utf-8"))
        assert [(r["chunk"], r["attempt"], r["nextflow_log"]) for r in assembled["retries"]] == [
            (chunk.name, 1, "interproscan_nextflow.attempt1.log")
        ]

    def test_a_run_without_a_retry_records_none(self, tmp_path):
        sample = _tree(tmp_path)
        report = _run(sample, FakeInterProScan())
        [chunk] = chunk_dirs(sample)
        assert "retries" not in _summary(report)["run"] and "retries" not in json.loads((_assembled(sample) / RECORD).read_text("utf-8"))
        assert "retries" not in json.loads(next(chunk.glob("*_interproscan_run.json")).read_text("utf-8")) and _other_notes(report) == []

    def test_a_cached_chunk_that_was_retried_still_says_so(self, tmp_path):
        sample = _tree(tmp_path)
        _run(sample, FakeInterProScan(fail_first=1))
        fake = FakeInterProScan()
        again = _run(sample, fake)
        assert fake.chunks == []  # served from the cache: nothing ran
        assert [r["attempt"] for r in _summary(again)["run"]["retries"]] == [1]

    def test_another_error_is_not_run_again(self, tmp_path):
        sample = _tree(tmp_path)
        fake = FakeInterProScan(fail_first=1, fail_text=OTHER_ERROR_TEXT)
        run = _tool_run(_run(sample, fake))
        assert len(fake.chunks) == 1 and run.status == "failed"  # not retried
        assert "InterProScan failed (exit code 1" in run.reason and "started again" not in run.reason and "Buffer underflow" not in run.reason

    def test_a_failure_with_no_message_is_not_run_again(self, tmp_path):
        fake = FakeInterProScan(fail=True)
        assert _tool_run(_run(_tree(tmp_path), fake)).status == "failed" and len(fake.chunks) == 1

    def test_two_failures_of_it_fail_and_both_attempts_are_named(self, tmp_path):
        sample = _tree(tmp_path)
        fake = FakeInterProScan(fail_first=2)
        report = _run(sample, fake)
        run = _tool_run(report)
        assert len(fake.chunks) == 2 and run.status == "failed"  # one retry only
        assert "InterProScan failed (exit code 1" in run.reason and "This was attempt 2" in run.reason
        assert "started again once after Nextflow's Buffer underflow" in run.reason and "this attempt died of Nextflow's Buffer underflow as well" in run.reason
        assert not _assembled(sample).exists()

    def test_a_retry_that_fails_otherwise_says_both(self, tmp_path):
        sample = _tree(tmp_path)
        fake = FakeInterProScan(fail_first=1)
        original = fake._failed_session

        def second_attempt_fails_with_another_error(cmd, kwargs):
            original(cmd, {**kwargs, "stdout": None})
            kwargs["stdout"].write(BUFFER_UNDERFLOW_TEXT if len(fake.chunks) == 1 else OTHER_ERROR_TEXT)
            kwargs["stdout"].flush()

        fake._failed_session = second_attempt_fails_with_another_error
        fake.fail_first = 2
        run = _tool_run(_run(sample, fake))
        assert len(fake.chunks) == 2 and "This was attempt 2" in run.reason and "started again once" in run.reason
        assert "died of Nextflow's Buffer underflow as well" not in run.reason

    def test_the_number_of_retries_is_a_constant_of_the_code_and_zero_turns_it_off(self, tmp_path, monkeypatch):
        from funsuite_bgc_np.defaults import TOOL_DEFAULTS

        assert TOOL_DEFAULTS["interproscan_schedule"]["buffer_underflow_retries"] == 1 == interproscan.buffer_underflow_retries()
        monkeypatch.setitem(TOOL_DEFAULTS["interproscan_schedule"], "buffer_underflow_retries", 0)
        fake = FakeInterProScan(fail_first=1)
        assert _tool_run(_run(_tree(tmp_path), fake)).status == "failed" and len(fake.chunks) == 1


# --------------------------------------------------------------------------- one sequence, every locus tag; re-ingest


class TestSequencesAndTheCache:
    def test_one_set_of_rows_per_sequence_is_reported_at_both_locus_tags(self, tmp_path):
        twin = _proteins()["AFUA_6G09600"]
        sample = _tree(tmp_path, extra_genes={"AFUA_6G09600_COPY": twin})
        fake = FakeInterProScan()
        report = _run(sample, fake)
        assert _tool_run(report).status == "done" and (_tool_run(report).keys_searched, _tool_run(report).keys_with_rows) == (5, 4)
        original = [r for r in _table(sample) if r["locus_tag"] == "AFUA_6G09600"]
        copied = [r for r in _table(sample) if r["locus_tag"] == "AFUA_6G09600_COPY"]
        assert original and [r["evidence_id"] for r in original] == [r["evidence_id"] for r in copied]
        assert {r["bgc_ids"] for r in copied} == {"BGC_B"} and {r["bgc_ids"] for r in original} == {"BGC_A"}
        assert _summary(report)["rows_by_feature_type"]["domain_architecture"] == {"gene_rows": 5, "genes": 5}
        # both locus tags are sent and InterProScan names the one sequence by both: the run of the scope holds both
        assert {"AFUA_6G09600", "AFUA_6G09600_COPY"} <= set(fake.chunks[0])
        (result,) = [r for r in RunJsonStream(_assembled(sample) / "interproscan.json") if sequence_key(r["sequence"]) == sequence_key(twin)]
        assert sorted(x["id"] for x in result["xref"]) == ["AFUA_6G09600", "AFUA_6G09600_COPY"]
        proteome = interproscan.load_interproscan_run(_assembled(sample))["proteome"]
        assert (proteome["proteins"], proteome["sequence_keys"]) == (6, 5)
        # InterProScan searched 5 sequences, not the 6 records it was sent (card T332)
        assert {(r["locus_tag"], r["qualifiers"]["search_proteins"]) for r in _sized_rows(sample) if r["db_name"] == "PIRSF"} == {
            ("AFUA_6G09600", 5),
            ("AFUA_6G09600_COPY", 5),
        }

    def test_a_cached_re_run_runs_nothing_and_writes_the_same_bytes(self, tmp_path):
        sample = _tree(tmp_path)
        first = _run(sample)
        table = (sample / EVIDENCE).read_bytes()
        run_files = {name: (_assembled(sample) / name).read_bytes() for name in ("interproscan.json", "interproscan.tsv", "proteins.fasta", RECORD)}
        fake = FakeInterProScan()
        second = _run(sample, fake)
        assert fake.chunks == [] and fake.smips_runs == 0  # no InterProScan task, no smips.pl
        assert (sample / EVIDENCE).read_bytes() == table
        assert {name: (_assembled(sample) / name).read_bytes() for name in run_files} == run_files
        cache = second.metadata["cache"][ANNOTATOR]
        assert (cache["chunks_run"], cache["chunks_reused"], cache["proteins_searched_now"]) == (0, 1, 0)
        assert cache["cache_key"] == first.metadata["cache"][ANNOTATOR]["cache_key"]
        assert _summary(second)["run"]["chunks_run_now"] == 0
        assert {**_summary(second), "run": {**_summary(second)["run"], "chunks_run_now": 1}} == _summary(first)
        assert [r.command for r in second.tool_runs] == [r.command for r in first.tool_runs]

    def test_a_cached_chunk_whose_run_is_gone_runs_again(self, tmp_path):
        sample = _tree(tmp_path)
        _run(sample)
        (chunk,) = chunk_dirs(sample)
        for path in sorted(chunk.rglob("*"), reverse=True):
            path.unlink() if path.is_file() else path.rmdir()
        chunk.rmdir()
        fake = FakeInterProScan()
        report = _run(sample, fake)
        assert len(fake.chunks) == 1 and _tool_run(report).status == "done"
        assert report.metadata["cache"][ANNOTATOR]["chunks_run"] == 1

    def test_a_chunk_made_while_tmbed_was_a_member_is_never_served(self, tmp_path, monkeypatch, synthetic_go_dir):
        # Card T329: the members asked for, and their images, are in the cache key, so a chunk a run made while TMbed
        # was in the set (its JSON holding TMbed's matches) is never read by a run without it: InterProScan runs again.
        sample = _tree(tmp_path)
        with_tmbed = [*interproscan.DEFAULT_APPLICATIONS, "TMbed"]
        monkeypatch.setattr(interproscan_ingest, "expected_applications", lambda licensed=None, **_options: [*with_tmbed, *sorted(licensed or {})])
        old = FakeInterProScan(serve_unasked=True)
        first = _run(sample, old)
        old_key = first.metadata["cache"][ANNOTATOR]["cache_key"]

        def tmbed_matches() -> int:
            return sum(
                m["signature"]["signatureLibraryRelease"]["library"] == "TMbed"
                for r in RunJsonStream(_assembled(sample) / "interproscan.json")
                for m in r["matches"]
            )

        assert "TMbed" in old.applications[0] and tmbed_matches() == 1  # the source run's TMbed match (AFUA_6G09540)
        monkeypatch.undo()
        monkeypatch.setenv("FUNSUITE_GO_DIR", str(synthetic_go_dir))  # undo() also took the autouse fixtures' variable back (T483)
        fake = FakeInterProScan()
        second = _run(sample, fake)
        cache = second.metadata["cache"][ANNOTATOR]
        assert cache["cache_key"] != old_key and cache["chunks_run"] == 1 and len(fake.chunks) == 1
        assert "TMbed" not in fake.applications[0] and tmbed_matches() == 0
        assert _summary(second)["members"]["TMbed"]["status"] == "not_run"

    def test_a_chunk_cached_before_the_reading_key_by_another_install_runs_again(self, tmp_path, monkeypatch, synthetic_go_dir):
        # Card T333: a cache main wrote (one key) is read again only when its tool run is this one; another member's
        # data is another tool run, so InterProScan runs.
        sample = _tree(tmp_path)
        _as_before_t333(monkeypatch)
        record = _record()
        record["tool_version"]["member_data"]["Pfam"] = "39.0"
        _run(sample, FakeInterProScan(record=record))
        monkeypatch.undo()
        monkeypatch.setenv("FUNSUITE_GO_DIR", str(synthetic_go_dir))  # undo() also took the autouse fixtures' variable back (T483)
        fake = FakeInterProScan()
        cache = _run(sample, fake).metadata["cache"][ANNOTATOR]
        assert len(fake.chunks) == 1 and (cache["chunks_run"], cache["chunks_reread"]) == (1, 0)

    def test_a_reading_change_whose_chunk_lost_its_raw_files_runs_interproscan(self, tmp_path, monkeypatch):
        sample = _tree(tmp_path)
        _run(sample)
        (chunk,) = chunk_dirs(sample)
        shutil.rmtree(chunk)
        monkeypatch.setattr(interproscan_ingest, "INGEST_VERSION", "5")
        fake = FakeInterProScan()
        report = _run(sample, fake)
        cache = report.metadata["cache"][ANNOTATOR]
        assert len(fake.chunks) == 1 and (cache["chunks_run"], cache["chunks_reread"]) == (1, 0)
        assert _tool_run(report).status == "done"

    def test_another_install_changes_the_cache_key(self, tmp_path):
        sample = _tree(tmp_path)
        first = _run(sample).metadata["cache"][ANNOTATOR]["cache_key"]
        record = _record()
        record["tool_version"]["member_data"]["Pfam"] = "39.0"
        fake = FakeInterProScan(record=record)
        second = _run(sample, fake).metadata["cache"][ANNOTATOR]
        assert second["cache_key"] != first and second["chunks_run"] == 1 and len(fake.chunks) == 1

    def test_the_schedule_is_in_no_cache_key_but_a_set_sub_batch_is(self, tmp_path, monkeypatch):
        """T591: the threads and the tasks at once are speed only: another CPU count gives the same key, a chunk is served and
        InterProScan is not run again. A sub-batch (None by default) changes which proteins a task searches together, so a set one
        is in the key; the default adds nothing, so no tree cached before T591 runs InterProScan again."""
        from funsuite_bgc_np.defaults import TOOL_DEFAULTS

        sample = _tree(tmp_path)
        first = _run(sample).metadata["cache"][ANNOTATOR]["cache_key"]
        monkeypatch.setitem(TOOL_DEFAULTS["interproscan_schedule"], "task_cpus", 2)
        monkeypatch.setitem(TOOL_DEFAULTS["interproscan_schedule"], "threaded_processes", {"RUN_DEEPTMHMM2_CPU": 1})
        fake = FakeInterProScan()
        again = _run(sample, fake).metadata["cache"][ANNOTATOR]
        assert again["cache_key"] == first and fake.chunks == []
        monkeypatch.setitem(TOOL_DEFAULTS["interproscan_schedule"], "sub_batch_size", 20)
        fake = FakeInterProScan()
        changed = _run(sample, fake).metadata["cache"][ANNOTATOR]
        assert changed["cache_key"] != first and len(fake.chunks) == 1

    def test_chunks_assemble_into_the_run_one_chunk_gives(self, tmp_path, ingested):
        """Three chunks of two, two and one protein: three InterProScan and SMIPS runs, one run of the scope, the same
        rows as one chunk (the stand-in's result for a sequence is its own; spec §12.8 explains the E-values of a real
        run, which a batch can change) but the size of the search each PIRSF and PIRSR row records (card T332)."""
        full_sample, full_report, _fake = ingested

        class SmallChunks(InterProScanIngest):
            chunk_size = 2

        sample = _tree(tmp_path)
        fake = FakeInterProScan()
        report = _run(sample, fake, SmallChunks())
        assert sorted(len(chunk) for chunk in fake.chunks) == [1, 2, 2] and fake.smips_runs == 3
        assert _without_search_size(_table(sample)) == _without_search_size(_table(full_sample))
        sizes = _search_sizes(fake, _proteins())
        assert {(r["locus_tag"], r["qualifiers"]["search_proteins"]) for r in _sized_rows(sample)} == {
            (tag, sizes[tag]) for tag in ("AFUA_6G09600", "AFUA_6G09610")
        }
        record = interproscan.load_interproscan_run(_assembled(sample))
        assert len(record["chunks"]) == 3 and sum(c["results_taken"] for c in record["chunks"]) == 5
        assert record["proteome"]["proteins"] == 5 and len(record["runs"]) == 3
        assert interproscan.interproscan_run_problems(_assembled(sample)) == []
        assert _summary(report)["smips"] == _summary(full_report)["smips"]
        assert _summary(report)["scope"] == _summary(full_report)["scope"]


# --------------------------------------------------------------------------- the size of the search (card T332)


class TestTheSearchSize:
    """Card T332 (decision 42, option A): PIRSF's and PIRSR's E-values scale with the sequences one InterProScan run
    searches, so each of their rows records that number (``search_proteins``) and the rows stay as InterProScan wrote
    them."""

    def test_every_pirsf_and_pirsr_row_and_no_other_records_the_sequences_its_run_searched(self, ingested):
        sample, _report, fake = ingested
        proteins = {sequence_key(seq): tag for tag, seq in _proteins().items()}
        expected = {
            (proteins[sequence_key(result["sequence"])], match["signature"]["signatureLibraryRelease"]["library"], match["signature"]["accession"], location["start"], location["end"])
            for result in _json()["results"]
            for match in result["matches"]
            if match["signature"]["signatureLibraryRelease"]["library"] in ("PIRSF", "PIRSR")
            for location in match["locations"]
        }
        sized = _sized_rows(sample)
        assert {(r["locus_tag"], r["db_name"], r["feature_id"], int(r["q_start"]), int(r["q_end"])) for r in sized} == expected
        assert len(sized) == len(expected) and {r["db_name"] for r in sized} == {"PIRSF", "PIRSR"}  # the fixture has both
        assert {r["feature_type"] for r in sized} == {"domain"}
        assert [r["db_name"] for r in _table(sample) if r["db_name"] in ("PIRSF", "PIRSR")] == [r["db_name"] for r in sized]
        (chunk,) = fake.chunks
        assert {r["qualifiers"]["search_proteins"] for r in sized} == {len({sequence_key(_proteins()[tag]) for tag in chunk})} == {5}
        assert all(type(r["qualifiers"]["search_proteins"]) is int for r in sized)
        assert sorted(SEARCH_SIZE_MEMBERS) == sorted(_application_key(name) for name in ("PIRSF", "PIRSR"))

    def test_two_chunks_of_different_sizes_each_record_their_own(self, tmp_path, ingested):
        """Runs of three and two sequences: a PIRSF or PIRSR row records the sequences of the run that searched its
        protein, and every other value of every row is the one-chunk run's."""
        full_sample, _report, _fake = ingested

        class ThreeAChunk(InterProScanIngest):
            chunk_size = 3

        sample = _tree(tmp_path)
        fake = FakeInterProScan()
        report = _run(sample, fake, ThreeAChunk())
        assert _tool_run(report).status == "done" and sorted(len(chunk) for chunk in fake.chunks) == [2, 3]
        sizes = _search_sizes(fake, _proteins())
        sized = {(r["locus_tag"], r["db_name"], r["feature_id"], r["qualifiers"]["search_proteins"]) for r in _sized_rows(sample)}
        assert all(size == sizes[tag] for tag, _db, _id, size in sized)
        # the two members' proteins fell in the two chunks (the runner orders proteins by sequence key)
        assert {(tag, size) for tag, _db, _id, size in sized} == {("AFUA_6G09600", 3), ("AFUA_6G09610", 2)}
        assert _without_search_size(_table(sample)) == _without_search_size(_table(full_sample))
        assert {r["qualifiers"]["search_proteins"] for r in _sized_rows(full_sample)} == {5}

    def test_a_chunk_cached_before_the_search_size_is_read_again_and_gains_it(self, tmp_path, monkeypatch, ingested, synthetic_go_dir):
        """A chunk made before cards T332 and T333 (ingest version 3, one cache key for the tool run and its reading,
        rows without ``search_proteins``: the cache main wrote) is never served. Its tool run is this one, so its kept
        files are read again (card T333) and every PIRSF and PIRSR row gains its size, read from the chunk's own
        ``proteins.fasta``; no InterProScan task and no ``smips.pl`` run."""
        full_sample, _report, _fake = ingested
        sample = _tree(tmp_path)
        _as_before_t333(monkeypatch)
        first = _run(sample)
        monkeypatch.undo()
        monkeypatch.setenv("FUNSUITE_GO_DIR", str(synthetic_go_dir))  # undo() also took the autouse fixtures' variable back (T483)
        cache_dir = sample / "bgc_annotate" / "cache" / ANNOTATOR
        assert "reading_key" not in json.loads((cache_dir / "manifest.json").read_text(encoding="utf-8"))
        for path in (cache_dir / "chunks").glob("*.json"):  # the rows ingest version 3 made
            chunk = json.loads(path.read_text(encoding="utf-8"))
            assert "reading_key" not in chunk
            for rows in chunk["rows"].values():
                for row in rows:
                    row["qualifiers"].pop("search_proteins", None)
            path.write_text(json.dumps(chunk), encoding="utf-8")
        (old_chunk,) = chunk_dirs(sample)
        raw = _raw_files(old_chunk)
        fake = FakeInterProScan()
        second = _run(sample, fake)
        cache = second.metadata["cache"][ANNOTATOR]
        assert fake.chunks == [] and fake.smips_runs == 0
        assert cache["cache_key"] != first.metadata["cache"][ANNOTATOR]["cache_key"]
        assert (cache["chunks_run"], cache["chunks_reused"], cache["chunks_reread"], cache["proteins_reread"]) == (0, 0, 1, 5)
        assert (sample / EVIDENCE).read_bytes() == (full_sample / EVIDENCE).read_bytes()  # a run's rows, sizes included
        assert len(_sized_rows(sample)) == 3 and {r["qualifiers"]["search_proteins"] for r in _sized_rows(sample)} == {5}
        (chunk,) = chunk_dirs(sample)
        assert chunk.name != old_chunk.name and _raw_files(chunk) == raw  # moved under the tool run's chunk id
        stored = json.loads((cache_dir / "chunks" / f"{chunk.name}.json").read_text(encoding="utf-8"))
        assert (stored["cache_key"], stored["reading_key"]) == (cache["cache_key"], cache["reading_key"])
        assert sorted(path.stem for path in (cache_dir / "chunks").glob("*.json")) == [chunk.name]
        fake = FakeInterProScan()
        third = _run(sample, fake).metadata["cache"][ANNOTATOR]
        assert fake.chunks == [] and (third["chunks_reused"], third["chunks_reread"]) == (1, 0)

    def test_a_chunk_is_one_interproscan_search(self):
        # InterProScan 6.0.3.0 searches its distinct sequences in batches of params.batchSize (5000; checked against the
        # install by the integration test below): a chunk of at most chunk_size sequences is one PIRSF/PIRSR search.
        assert InterProScanIngest.chunk_size <= INTERPROSCAN_BATCH_SIZE == 5000

    def test_a_run_of_more_sequences_than_one_batch_is_refused_not_given_a_wrong_size(self, tmp_path, monkeypatch):
        monkeypatch.setattr(interproscan_ingest, "INTERPROSCAN_BATCH_SIZE", 4)
        sample = _tree(tmp_path)
        report = _run(sample)
        run = _tool_run(report)
        assert run.status == "failed" and "holds 5 distinct sequences, more than the 4 InterProScan searches together" in run.reason
        assert "PIRSF and PIRSR E-values come from searches of other sizes" in run.reason and "card T332" not in run.reason and not (sample / EVIDENCE).exists()


@pytest.mark.integration
def test_the_installed_release_searches_pirsf_and_pirsr_against_the_runs_own_sequences():
    """What the search size rests on (card T332), read from the installed InterProScan's own pipeline: a batch holds
    :data:`INTERPROSCAN_BATCH_SIZE` distinct sequences, PIRSF's and PIRSR's ``hmmsearch`` fix no database size, and
    Pfam's, NCBIfam's, PANTHER's, CATH-Gene3D's and SFLD's do (``-Z``)."""
    install = interproscan.find_interproscan()
    if install is None:
        pytest.skip("InterProScan is not installed (funsuite setup --tools interproscan)")
    pipeline = Path(install) / "pipeline"
    config = (pipeline / "nextflow.config").read_text(encoding="utf-8")
    assert re.search(r"^\s*batchSize\s*=\s*(\d+)\s*$", config, re.MULTILINE).group(1) == str(INTERPROSCAN_BATCH_SIZE)
    pirsf = (pipeline / "modules" / "pirsf" / "main.nf").read_text(encoding="utf-8")
    search_pirsf = pirsf.split("process SEARCH_PIRSF", 1)[1].split("process ", 1)[0]
    assert "hmmsearch" in search_pirsf and "-Z" not in search_pirsf
    pirsr = (pipeline / "subworkflows" / "pirsr" / "main.nf").read_text(encoding="utf-8")
    assert "RUN_HMMER as SEARCH_PIRSR" in pirsr and '"-E 0.01 --acc"' in pirsr and "-Z" not in pirsr
    hmmer = (pipeline / "modules" / "hmmer" / "main.nf").read_text(encoding="utf-8")
    assert "hmmsearch \\\n        ${options} \\" in hmmer  # RUN_HMMER adds nothing to the options it is given
    fixed = {
        "subworkflows/pfam/main.nf": "-Z 61295632",
        "subworkflows/ncbifam/main.nf": "-Z 61295632",
        "modules/panther/main.nf": "-Z 65000000",
        "modules/cath/main.nf": "-Z 65245",
        "modules/sfld/main.nf": "-Z 378",
    }
    assert all(flag in (pipeline / path).read_text(encoding="utf-8") for path, flag in fixed.items())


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


@pytest.mark.integration
def test_the_installed_interpro_release_uses_only_reactome_species_the_table_holds():
    """The Reactome cross-references of the installed InterPro release (``data/interpro/<release>/pathways.json``: id ->
    [database code, name], ``r`` for Reactome) carry only species codes of the pinned table (card T325), so the rule
    places every one of them."""
    install = interproscan.find_interproscan()
    if install is None:
        pytest.skip("InterProScan is not installed (funsuite setup --tools interproscan)")
    pathways = json.loads(
        (Path(install) / "data" / "interpro" / interproscan.INTERPRO_DATA_VERSION / "pathways.json").read_text(encoding="utf-8")
    )
    reactome = [identifier for identifier, (database, _name) in pathways.items() if database == "r"]
    groups = {pathway_choice("Reactome", identifier)[0] for identifier in reactome}
    assert all(pathway_choice("Reactome", identifier)[2] in (None, NOT_A_FUNGUS) for identifier in reactome)
    assert {group.split(":", 1)[1] for group in groups} == INTERPRO_110_REACTOME_CODES


class TestTheWiring:
    def test_it_is_built_default_and_needs_no_bgc_mining_tool(self):
        assert ANNOTATORS[ANNOTATOR] is InterProScanIngest and ANNOTATOR in default_annotator_names()
        assert InterProScanIngest.required_tools == ("interproscan", "smips", "go") and InterProScanIngest.go_terms == ("go_term",) and InterProScanIngest.reads_bgc_mining_tools == ()
        assert InterProScanIngest.provides_run == "interproscan"
        assert ANNOTATOR in annotators_for_bgc_mining([]) and ANNOTATOR in annotators_for_bgc_mining(["antismash"])

    def test_listing_it_needs_no_interproscan_in_bgc_mining(self):
        from test_annotation_runner import _parse_common, _WorkflowError

        _parse_common({"tools": {"bgc_mining": ["antismash", "consolidate"], "bgc_annotate": ["interproscan_ingest"]}})
        with pytest.raises(_WorkflowError, match="no longer run in BGC Mining"):
            _parse_common({"tools": {"bgc_mining": ["interproscan", "consolidate"], "bgc_annotate": ["interproscan_ingest"]}})

    def test_the_rule_declares_no_interproscan_run(self):
        from types import SimpleNamespace

        from test_annotation_runner import _parse_common

        inputs = _parse_common({"tools": {"bgc_mining": ["antismash", "consolidate"]}})["get_bgc_annotate_bgc_mining_inputs"]
        assert inputs(SimpleNamespace(sample="s1")) == ["results/s1/antismash"]
        listed = _parse_common({"tools": {"bgc_mining": ["consolidate"], "bgc_annotate": ["interproscan_ingest"]}})
        assert listed["get_bgc_annotate_bgc_mining_inputs"](SimpleNamespace(sample="s1")) == []
