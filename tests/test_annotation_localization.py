"""BGC Annotate: localization and topology (T275; ``docs/bgc_annotate.md`` §3, §4.1, §5, §8, §9 and §14).

The annotator ``localization`` reads the localization members (SignalP 6, DeepTMHMM2, Phobius; never runs them) of the
InterProScan run of the BGC proteins that ``interproscan_ingest`` makes earlier in the same BGC Annotate run (decision
41, T316), applies FunSuite's PTS1/PTS2 rules and, when the user's licensed copy is installed, runs DeepLoc 2.1 on the
proteins of the scope. These tests run ``interproscan_ingest`` before it with ``tests/annotation_interproscan_testkit.py`` standing
in for InterProScan's and SMIPS's processes, which answer with a trimmed real run of InterProScan 6.0.3.0 on Af293
chromosome 6 (DeepTMHMM2's and TMbed's matches of seven BGC genes, ``tests/fixtures/annotation/localization/``, README
there; made before card T329, which took TMbed out of the run: the stand-in serves only the members a run asks for)
inside a synthetic results tree, and check the rows of each source, the tool runs (one per tool, a tool that did
not run is ``not_requested`` with its reason and gives no row), TMbed not run (and, in a JSON that holds it, counted
without a row), a licensed member not
installed, no run to read, DeepLoc 2.1 not installed, and DeepLoc 2.1 installed through a stand-in driver whose table is
synthetic (DeepLoc's academic licence forbids redistributing its output, README there), its chunks and its cache, the
pre-flight and the wiring. SignalP 6's and Phobius's matches are synthetic too (licensed; Phobius is not installed on any
host that wrote a fixture): each is built here and says so.
"""

from __future__ import annotations

import copy
import csv
import json
import re
import shutil
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from funsuite_bgc_np import __version__ as funsuite_version  # the rows FunSuite makes carry the package's own version
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord
from annotation_interproscan_testkit import FakeInterProScan

from funsuite_bgc_np import cli, deeploc2, interproscan, step_reports
from funsuite_bgc_np.annotation_contract import sequence_key, vocabulary
from funsuite_bgc_np.bgc_annotate import (
    ANNOTATORS,
    annotator_tools,
    annotators_for_bgc_mining,
    default_annotator_names,
    load_scope,
    run_bgc_annotate,
    unrequested_licensed_tools,
)
from funsuite_bgc_np.bgc_annotate import annotator as annotator_module
from funsuite_bgc_np.bgc_annotate import localization
from funsuite_bgc_np.bgc_annotate.interproscan_ingest import LOCALIZATION_SOURCE_MEMBERS, NOT_A_LOCALIZATION_SOURCE, InterProScanIngest
from funsuite_bgc_np.bgc_annotate.localization import (
    ANNOTATOR,
    ER_RETENTION_METHOD,
    MEMBER_SOURCES,
    NOT_APPLICABLE_NOTE,
    PTS1_METHOD,
    PTS2_METHOD,
    TOPOLOGY_CHECK_METHOD,
    DeepLocSetup,
    Localization,
    er_retention_rows,
    peroxisomal_signal_rows,
    topology_failures,
    topology_notes,
)
from funsuite_bgc_np.consolidation.models import AnnotationEvidence, BgcAnnotateReport
from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.licensed_tools import NOT_CHOSEN

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "annotation" / "localization"
SAMPLE = "NC_007199.1"
RECORD = f"{SAMPLE}_interproscan_run.json"
#: The consolidated BGCs of the test tree and their genes (every protein of the fixture).
BGCS: dict[str, list[str]] = {
    "BGC_A": ["AFUA_6G00360", "AFUA_6G03480", "AFUA_6G03540", "AFUA_6G08480"],
    "BGC_B": ["AFUA_6G09530", "AFUA_6G13780", "AFUA_6G14060"],
}
#: The deep-learning members a run asks for (TMbed is not run since card T329) and those of the fixture's source run,
#: made before it.
DEEP_LEARNING = ["DeepTMHMM2", "SignalP-Euk"]
FIXTURE_DEEP_LEARNING = ["DeepTMHMM2", "TMbed", "SignalP-Euk"]
#: The run of the BGC proteins, as the readers are handed it (T316).
RUN_DIR = "bgc_annotate/interproscan"


def _json() -> dict[str, Any]:
    return json.loads((FIXTURE / "interproscan" / "interproscan.json").read_text(encoding="utf-8"))


def _record() -> dict[str, Any]:
    return json.loads((FIXTURE / "interproscan" / RECORD).read_text(encoding="utf-8"))


def _proteins() -> dict[str, str]:
    return {r.id: str(r.seq) for r in SeqIO.parse(str(FIXTURE / "interproscan" / "proteins.fasta"), "fasta")}


def _key(tag: str) -> str:
    return sequence_key(_proteins()[tag])


def _tree(root: Path, *, extra_genes: dict[str, str] | None = None) -> Path:
    """A results tree: the BGC Mining report and GenBank of :data:`BGCS` (``extra_genes`` adds genes to BGC_B), and no
    InterProScan run: ``interproscan_ingest`` makes it in the same BGC Annotate run. The genes sit at synthetic
    coordinates: the annotator finds a protein by its sequence key, never by position."""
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


def _without(sample: Path, *tags: str) -> None:
    """The BGC Mining report of ``sample`` with the genes ``tags`` left out of every BGC (none: every gene again), as a
    BGC Mining run that no longer calls them writes it; the GenBank is left as it is."""
    full = sample.parent / f"{sample.name}.full_report.json"
    if not full.exists():
        shutil.copyfile(sample / step_reports.BGC_MINING_REPORT, full)
    report = json.loads(full.read_text(encoding="utf-8"))
    for bgc in report["bgcs"]:
        bgc["genes"] = [gene for gene in bgc["genes"] if gene["locus_tag"] not in tags]
    (sample / step_reports.BGC_MINING_REPORT).write_text(json.dumps(report), encoding="utf-8")


def _fake(data: dict[str, Any] | None = None, record: dict[str, Any] | None = None, **kwargs: Any) -> FakeInterProScan:
    """InterProScan and SMIPS answering with the fixture's run (``data`` / ``record`` replace its JSON or record)."""
    return FakeInterProScan(FIXTURE / "interproscan", data=data, record=record, smips_table=None, **kwargs)


def _run(sample: Path, annotator: Localization | None = None, cpus: int = 2, fake: FakeInterProScan | None = None,
         maker: bool = True) -> BgcAnnotateReport:
    """``interproscan_ingest`` then the localization annotator (``maker`` ``False``: the annotator alone)."""
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    annotators = [*([InterProScanIngest()] if maker else []), annotator or Localization()]
    with (fake or _fake()).active():
        return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, annotators, cpus=cpus)


def _table(sample: Path) -> list[dict[str, Any]]:
    with open(sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR), encoding="utf-8", newline="") as handle:
        return [{**row, "qualifiers": json.loads(row["qualifiers"])} for row in csv.DictReader(handle, delimiter="\t")]


def _rows(sample: Path, locus_tag: str | None = None, feature_type: str | None = None, tool: str | None = None) -> list[dict[str, Any]]:
    return [
        row
        for row in _table(sample)
        if (locus_tag is None or row["locus_tag"] == locus_tag)
        and (feature_type is None or row["feature_type"] == feature_type)
        and (tool is None or row["tool"] == tool)
    ]


def _runs(report: BgcAnnotateReport) -> dict[str, Any]:
    return {run.tool: run for run in report.tool_runs if run.annotator == ANNOTATOR}


def _summary(report: BgcAnnotateReport) -> dict[str, Any]:
    return report.metadata["annotator_summaries"][ANNOTATOR]


def _synthetic_match(library: str, version: str, accession: str, name: str | None, model: str,
                     locations: list[tuple[int, int, float | None]]) -> dict[str, Any]:
    """A SYNTHETIC InterProScan match, in the shape of InterProScan 6.0.3.0's PARSE_SIGNALP / PARSE_PHOBIUS output (no
    licensed tool's prediction is redistributed in the fixture)."""
    return {
        "signature": {
            "accession": accession,
            "name": name,
            "description": None,
            "type": "Region",
            "signatureLibraryRelease": {"library": library, "version": version},
            "entry": None,
        },
        "model-ac": model,
        "source": library,
        "locations": [
            {"start": start, "end": end, "representative": False, **({"score": score} if score is not None else {}),
             "location-fragments": [{"start": start, "end": end, "dc-status": "CONTINUOUS"}]}
            for start, end, score in locations
        ],
    }


def _with_matches(extra: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    data = _json()
    for result in data["results"]:
        result["matches"].extend(extra.get(result["xref"][0]["id"], []))
    return data


@pytest.fixture(scope="module")
def annotated(tmp_path_factory) -> tuple[Path, BgcAnnotateReport]:
    """The fixture's run, DeepLoc 2.1 not installed (as on a fresh checkout: conftest hides the host's copy from this module fixture too)."""
    sample = _tree(tmp_path_factory.mktemp("localization"))
    return sample, _run(sample)


# --------------------------------------------------------------------------- the vocabulary and the sources


class TestTheContract:
    def test_it_owns_the_six_localization_types_of_the_vocabulary(self):
        vocab = vocabulary()
        owned = {
            name: emitter.evidence_class
            for name, entry in vocab.feature_types.items()
            for emitter in entry.emitters
            if emitter.annotator == ANNOTATOR
        }
        assert owned == {
            "signal_peptide": "ml_prediction",
            "tm_topology": "ml_prediction",
            "subcellular_location": "ml_prediction",
            "peroxisomal_signal": "rule_based_inference",
            # T481: the ER-retention rule and the rows of T482's full-length check
            "er_retention_signal": "rule_based_inference",
            "tm_topology_check": "rule_based_inference",
        }
        assert vocab.annotators[ANNOTATOR]["default"] is True and vocab.annotators[ANNOTATOR]["card"] == "T275"

    def test_the_sources_are_spec_4_1s_and_the_ingest_agrees(self):
        assert tuple(source.member for source in MEMBER_SOURCES) == LOCALIZATION_SOURCE_MEMBERS == ("SignalP-Euk", "DeepTMHMM2", "Phobius")
        assert localization.NOT_A_SOURCE == NOT_A_LOCALIZATION_SOURCE
        # every segment InterProScan 6.0.3.0's parsers write for the three (modules/{signalp,deeptmhmm2,phobius}/main.nf)
        deeptmhmm2, phobius = MEMBER_SOURCES[1], MEMBER_SOURCES[2]
        assert {a for a, t in deeptmhmm2.feature_types.items() if t == "signal_peptide"} == {"SIGNAL_PEPTIDE"}
        assert set(deeptmhmm2.feature_types) == {
            "SIGNAL_PEPTIDE", "TRANSIT_PEPTIDE", "TM_HELIX", "TM_BETA", "REENTRANT", "INTERFACIAL", "INSIDE", "OUTSIDE"
        }
        assert {a for a, t in phobius.feature_types.items() if t == "tm_topology"} == {
            "TRANSMEMBRANE", "CYTOPLASMIC_DOMAIN", "NON_CYTOPLASMIC_DOMAIN"
        }
        for accession in ("SignalP-Sec-SPI", "SignalP-Sec-SPII", "SignalP-Tat-SPI", "SignalP-Tat-SPII", "SignalP-Sec-SPIII"):
            assert MEMBER_SOURCES[0].feature_type(accession) == "signal_peptide"
        assert MEMBER_SOURCES[0].feature_type("TM_HELIX") is None

    def test_the_fixture_is_the_run_its_record_describes(self):
        record = _record()
        assert interproscan.interproscan_run_problems(FIXTURE / "interproscan") == []
        assert record["results"]["json_bytes"] == (FIXTURE / "interproscan" / "interproscan.json").stat().st_size
        assert record["members"]["deep_learning"] == FIXTURE_DEEP_LEARNING and "SignalP-Euk" in record["members"]["run"]
        libraries = {m["signature"]["signatureLibraryRelease"]["library"] for r in _json()["results"] for m in r["matches"]}
        assert libraries == {"DeepTMHMM2", "TMbed"}  # SignalP 6's predictions are not redistributed (README)
        assert set(_proteins()) == {tag for tags in BGCS.values() for tag in tags}


# --------------------------------------------------------------------------- the peroxisomal-signal rules


class TestThePeroxisomalSignalRules:
    @pytest.mark.parametrize(
        ("sequence", "expected"),
        [
            ("MAAAAASKL", [("PTS1:SKL", 7, 9)]),
            ("MAAAAACRL", [("PTS1:CRL", 7, 9)]),
            ("MAAAAAAHM", []),  # Met at the last position: the extension T275 added, no verified source: not written (T330, option B)
            ("MAAAASKLA", []),  # not C-terminal
            ("MAAAAATKL", []),  # Thr at -3: Gould et al. (1989) found it inactive
            ("MAAAAASKI", []),  # Ile at -1: inactive in the same paper
        ],
    )
    def test_pts1_is_the_c_terminal_tripeptide_of_the_classical_consensus(self, sequence, expected):
        rows = peroxisomal_signal_rows(sequence)
        assert [(r["feature_id"], r["q_start"], r["q_end"]) for r in rows] == expected
        for row in rows:
            assert (row["tool"], row["method"], row["evidence_class"], row["level_hint"]) == ("funsuite", PTS1_METHOD, "rule_based_inference", "E4")
            assert "classical_consensus" not in row["qualifiers"] and row["qualifiers"]["rule"] == "C-terminal tripeptide [SAC][KRH]L"

    def test_pts2_lies_wholly_within_the_first_30_residues(self):
        motif = "RLQVVLGHL"  # rat thiolase B's PTS2 (Swinkels et al. 1991)
        inside = "M" * 21 + motif + "A" * 20  # residues 22-30
        outside = "M" * 22 + motif + "A" * 20  # residues 23-31: past the window
        [row] = peroxisomal_signal_rows(inside)
        assert (row["feature_id"], row["q_start"], row["q_end"], row["method"]) == (f"PTS2:{motif}", 22, 30, PTS2_METHOD)
        assert row["qualifiers"]["window"] == 30 and "classical_consensus" not in row["qualifiers"]
        assert row["qualifiers"]["rule"] == "nonapeptide [RK][LVI].{5}[HQ][LA] wholly within the first 30 residues"
        assert peroxisomal_signal_rows(outside) == []
        assert peroxisomal_signal_rows("M" + "KIAAAAAQF" + "A" * 30) == []  # Phe last: beyond the canonical (L/A), not written (T330, option B)
        assert len(peroxisomal_signal_rows("RLAAAAAHLRLAAAAAHL" + "A" * 30)) == 2  # two motifs, two rows

    def test_the_real_genes_with_a_signal(self, annotated):
        sample, report = annotated
        [pts1] = _rows(sample, "AFUA_6G03540", "peroxisomal_signal")
        assert pts1["feature_id"] == "PTS1:SKL" and "classical_consensus" not in pts1["qualifiers"]
        [pts2] = _rows(sample, "AFUA_6G03480", "peroxisomal_signal")
        assert pts2["feature_id"].startswith("PTS2:") and int(pts2["q_end"]) <= 30
        assert {row["locus_tag"] for row in _rows(sample, feature_type="peroxisomal_signal")} == {"AFUA_6G03540", "AFUA_6G03480"}
        signals = _summary(report)["peroxisomal_signals"]
        assert (signals["PTS1"]["genes"], signals["PTS1"]["rows"], signals["PTS2"]["rows"]) == (["AFUA_6G03540"], 1, 1)
        assert signals["rules"] == {"PTS1": "C-terminal tripeptide [SAC][KRH]L", "PTS2": "nonapeptide [RK][LVI].{5}[HQ][LA] wholly within the first 30 residues"}

    def test_the_rules_are_the_reading_and_not_the_tool_run(self, tmp_path):
        # T330: the rules are in the reading key, so a new rule re-reads the cached chunks (`reread`) and runs neither DeepLoc nor TargetP
        sample = _tree(tmp_path)
        report = _run(sample)
        cache = report.metadata["cache"][ANNOTATOR]
        manifest = json.loads((sample / step_reports.BGC_ANNOTATE_CACHE_DIR / ANNOTATOR / "manifest.json").read_text(encoding="utf-8"))
        assert set(manifest["reading_parameters"]) == {"pts_rules", "pts_rows_version"} and manifest["reading_parameters"]["pts_rows_version"] == localization.PTS_ROWS_VERSION
        assert "pts_rules" not in manifest["parameters"] and manifest["reading_key"] == cache["reading_key"]
        assert "classical_consensus" not in json.dumps(manifest)
        for chunk in (sample / step_reports.BGC_ANNOTATE_CACHE_DIR / ANNOTATOR / "chunks").glob("*.json"):
            assert json.loads(chunk.read_text(encoding="utf-8"))["reading_key"] == cache["reading_key"]


def _as_before_t330(patch: pytest.MonkeyPatch) -> None:
    """``localization`` as it was before card T330: the extended rules (PTS1 ``[SAC][KRH][LM]``, PTS2 ``...[HQ][LAF]``) and one cache key that
    holds the rules' texts among the parameters, so the runner writes the cache main wrote (no reading key)."""
    patch.setattr(localization, "PTS1_RULE", re.compile(r"[SAC][KRH][LM]$"))
    patch.setattr(localization, "PTS2_RULE", re.compile(r"(?=([RK][LVI].{5}[HQ][LAF]))"))
    describe = Localization.describe

    def one_key(self, context):
        description = describe(self, context)
        before = {"PTS1": "C-terminal tripeptide [SAC][KRH][LM]", "PTS2": "nonapeptide [RK][LVI].{5}[HQ][LAF] wholly within the first 30 residues"}
        return replace(description, parameters={**description.parameters, "pts_rules": before}, reading_parameters={})

    patch.setattr(Localization, "describe", one_key)


# --------------------------------------------------------------------------- the InterProScan members


class TestTheInterProScanMembers:
    def test_one_row_per_deeptmhmm2_location_by_its_segment(self, annotated):
        sample, _report = annotated
        data = _json()
        expected = 0
        for result in data["results"]:
            for match in result["matches"]:
                if match["signature"]["signatureLibraryRelease"]["library"] == "DeepTMHMM2":
                    expected += len(match["locations"])
        rows = _rows(sample, tool="DeepTMHMM2")
        assert len(rows) == expected
        for row in rows:
            assert row["feature_id"].startswith("DeepTMHMM2:")
            assert (row["tool_version"], row["method"], row["level_hint"], row["evidence_class"]) == (
                "0.1.0", "upstream:deeptmhmm2@0.1.0", "E3", "ml_prediction"
            )
            assert row["qualifiers"]["source"] == "interproscan6" and row["qualifiers"]["interproscan_version"] == "6.0.3.0"
            assert row["qualifiers"]["member"] == "DeepTMHMM2"
        helices = _rows(sample, "AFUA_6G13780", "tm_topology")
        assert sum(r["feature_id"] == "DeepTMHMM2:TM_HELIX" for r in helices) >= 6
        assert {r["feature_id"] for r in helices} >= {"DeepTMHMM2:INSIDE", "DeepTMHMM2:OUTSIDE", "DeepTMHMM2:INTERFACIAL"}
        assert any(r["feature_id"] == "DeepTMHMM2:REENTRANT" for r in _rows(sample, "AFUA_6G08480", "tm_topology"))
        [signal] = _rows(sample, "AFUA_6G14060", "signal_peptide")
        assert signal["feature_id"] == "DeepTMHMM2:SIGNAL_PEPTIDE" and signal["q_start"] == "1"
        # a transit peptide is a segment of DeepTMHMM2's topology (its README names no organelle)
        [transit] = _rows(sample, "AFUA_6G00360")
        assert (transit["feature_type"], transit["feature_id"]) == ("tm_topology", "DeepTMHMM2:TRANSIT_PEPTIDE")

    def test_tmbed_is_not_run(self, annotated):
        # Decision 41, card T329: TMbed's output is a near subset of DeepTMHMM2's (spec §14.8), so the run never asks
        # for it: no row, nothing counted, and the run's record says why
        sample, report = annotated
        assert not any(row["tool"] == "TMbed" for row in _table(sample))
        assert _summary(report)["other_localization_members"] == {}
        assert "TMbed" not in _summary(report)["interproscan"]["members_run"]
        assert _summary(report)["interproscan"]["deep_learning_members_run"] == ["DeepTMHMM2", "SignalP-Euk"]
        record = interproscan.load_interproscan_run(sample / RUN_DIR)
        assert record["members"]["not_run"]["TMbed"].startswith("not run by FunSuite: TMbed 1.0.2")

    def test_a_tmbed_match_in_the_json_is_counted_and_gives_no_row(self, tmp_path, annotated):
        # A run's JSON that holds TMbed's matches (InterProScan asked for it, as before card T329): counted, never a row
        sample = _tree(tmp_path)
        report = _run(sample, fake=_fake(serve_unasked=True))
        assert not any(row["tool"] == "TMbed" for row in _table(sample))
        tmbed = _summary(report)["other_localization_members"]["TMbed"]
        assert tmbed["rows"] == NOT_A_LOCALIZATION_SOURCE and tmbed["status"] == "in the JSON"
        assert tmbed["locations_on_scope_proteins"] > 0 and tmbed["scope_proteins_matched"] >= 2
        full, _ = annotated
        assert _table(full) == _table(sample)  # the same rows with or without TMbed's matches

    def test_one_tool_run_per_tool(self, annotated):
        _sample, report = annotated
        runs = _runs(report)
        assert list(runs) == ["SignalP", "DeepTMHMM2", "Phobius", "funsuite", "DeepLoc", "TargetP"]
        assert (runs["DeepTMHMM2"].status, runs["DeepTMHMM2"].tool_version, runs["DeepTMHMM2"].version_source) == ("done", "0.1.0", "live")
        assert runs["DeepTMHMM2"].keys_searched == 7 and runs["DeepTMHMM2"].keys_with_rows == 4
        assert runs["DeepTMHMM2"].inputs == [f"{RUN_DIR}/{RECORD}", f"{RUN_DIR}/interproscan.json"]  # interproscan_ingest's run
        # SignalP-Euk ran (the record says so) and its predictions are not in the fixture: searched, no hit; its
        # version comes from the image the record pinned
        assert (runs["SignalP"].status, runs["SignalP"].keys_with_rows) == ("done", 0)
        assert (runs["SignalP"].tool_version, runs["SignalP"].version_source) == ("6.0i", "pinned")
        assert runs["Phobius"].status == "not_requested" and "not chosen at setup" in runs["Phobius"].reason
        assert runs["Phobius"].reason.startswith("Phobius was not part of the InterProScan run: Phobius: not chosen at setup")
        assert (runs["funsuite"].status, runs["funsuite"].keys_with_rows) == ("done", 2)
        assert runs["DeepLoc"].status == "not_requested" and runs["DeepLoc"].reason.startswith(NOT_CHOSEN)
        assert runs["TargetP"].status == "not_requested" and runs["TargetP"].reason.startswith(NOT_CHOSEN)  # T681
        assert report.status == "annotated" and BgcAnnotateReport.model_validate(report.model_dump())

    def test_every_row_is_a_valid_evidence_row_and_the_summary_counts_them(self, annotated):
        sample, report = annotated
        table = _table(sample)
        for row in table:
            AnnotationEvidence.create(
                **{k: (None if v == "" else v) for k, v in row.items() if k not in ("evidence_id", "bgc_ids", "qualifiers")},
                bgc_ids=row["bgc_ids"].split(";"),
                qualifiers=row["qualifiers"],
            )
        summary = _summary(report)
        assert summary["rows"]["gene_rows"] == len(table)
        assert sum(entry["gene_rows"] for entry in summary["rows_by_tool"].values()) == len(table)
        assert summary["sources"]["DeepTMHMM2"]["status"] == "run" and summary["sources"]["Phobius"]["status"] == "not_run"
        assert summary["deeploc"] == {"status": NOT_CHOSEN, "why": summary["deeploc"]["why"]}
        assert "funsuite setup --tools deeploc2 --licensed-package" in summary["deeploc"]["why"]
        assert summary["scope"] == {"proteins": 7, "with_a_row": 6}  # AFUA_6G09530: searched, no row

    def test_signalp_6_rows_carry_its_probability(self, tmp_path):
        # SYNTHETIC SignalP-Euk match (the user's licensed copy is not redistributed), as PARSE_SIGNALP writes one
        match = _synthetic_match("SignalP", "6.0i", "SignalP-Sec-SPI", "Sec/SPI", "SignalP_fast_eukarya", [(1, 18, 0.9997)])
        sample = _tree(tmp_path)
        report = _run(sample, fake=_fake(_with_matches({"AFUA_6G14060": [match]})))
        [row] = _rows(sample, "AFUA_6G14060", "signal_peptide", tool="SignalP")
        assert (row["feature_id"], row["score"], row["score_kind"], row["method"]) == (
            "SignalP:SignalP-Sec-SPI", "0.9997", "probability", "upstream:signalp@6.0i"
        )
        assert row["qualifiers"]["model"] == "SignalP_fast_eukarya" and row["qualifiers"]["member"] == "SignalP-Euk"
        signalp = _runs(report)["SignalP"]
        assert (signalp.keys_with_rows, signalp.tool_version, signalp.version_source) == (1, "6.0i", "live")

    def test_phobius_rows_when_the_run_had_it(self, tmp_path):
        # SYNTHETIC Phobius matches (no host that wrote a fixture has Phobius), as PARSE_PHOBIUS writes them
        matches = [
            _synthetic_match("Phobius", "1.01", "SIGNAL_PEPTIDE", "Signal Peptide", "SIGNAL_PEPTIDE", [(1, 20, None)]),
            _synthetic_match("Phobius", "1.01", "SIGNAL_PEPTIDE_H_REGION", "Signal peptide H-region", "SIGNAL_PEPTIDE_H_REGION", [(6, 14, None)]),
            _synthetic_match("Phobius", "1.01", "TRANSMEMBRANE", "Transmembrane region", "TRANSMEMBRANE", [(40, 60, None)]),
        ]
        record = _record()
        record["tool_version"]["licensed"]["Phobius"] = {"key": "phobius", "tool": "phobius", "dir": "<path>/phobius"}  # installed
        sample = _tree(tmp_path)
        fake = _fake(_with_matches({"AFUA_6G14060": matches}), record)
        report = _run(sample, fake=fake)
        assert "Phobius" in fake.applications[0]
        rows = _rows(sample, "AFUA_6G14060", tool="Phobius")
        assert [(r["feature_type"], r["feature_id"]) for r in rows] == [
            ("signal_peptide", "Phobius:SIGNAL_PEPTIDE"),
            ("signal_peptide", "Phobius:SIGNAL_PEPTIDE_H_REGION"),
            ("tm_topology", "Phobius:TRANSMEMBRANE"),
        ]
        assert all(r["method"] == "upstream:phobius@1.01" for r in rows)
        assert (_runs(report)["Phobius"].status, _runs(report)["Phobius"].keys_with_rows) == ("done", 1)

    def test_an_accession_the_table_does_not_map_gives_no_row_and_a_warning(self, tmp_path):
        match = _synthetic_match("DeepTMHMM2", "0.1.0", "NEW_SEGMENT", "New", "NEW_SEGMENT", [(5, 9, None)])
        sample = _tree(tmp_path)
        report = _run(sample, fake=_fake(_with_matches({"AFUA_6G09530": [match]})))
        assert _rows(sample, "AFUA_6G09530") == []
        assert _summary(report)["unknown_accessions"] == {"DeepTMHMM2": ["NEW_SEGMENT"]}
        assert any("NEW_SEGMENT" in w.message for w in report.bgc_annotate_warnings)

    def test_a_licensed_member_not_installed_invents_no_row(self, tmp_path, annotated):
        record = _record()
        record["tool_version"]["licensed"] = {}  # the user installed no SignalP 6: interproscan_ingest does not ask for it
        sample = _tree(tmp_path)
        fake = _fake(record=record)
        report = _run(sample, fake=fake)
        assert "SignalP-Euk" not in fake.applications[0] and set(DEEP_LEARNING) - {"SignalP-Euk"} <= set(fake.applications[0])
        assert "TMbed" not in fake.applications[0]
        runs = _runs(report)
        assert runs["SignalP"].status == "not_requested" and runs["SignalP"].keys_searched is None
        assert runs["SignalP"].reason.startswith("SignalP-Euk was not part of the InterProScan run: ")
        assert runs["DeepTMHMM2"].status == "done"
        full, _ = annotated
        assert _table(full) == _table(sample)  # the fixture holds no SignalP 6 prediction: the same rows


class TestTheContainerAndTheTopologyCheck:
    """Card T482 (comparison rows C03, C21 and C02): the summary says how the members ran (the engine, its memory and
    architecture, whether the images ran emulated, SignalP's mode), the tool runs say which command InterProScan ran for
    them, and DeepTMHMM2's topologies are checked, protein by protein, against what was sent."""

    def test_the_summary_says_whether_the_members_ran_emulated_and_in_which_mode(self, tmp_path, monkeypatch):
        monkeypatch.setattr("funsuite_bgc_np.interproscan.engine_architecture", lambda engine: "arm64")
        monkeypatch.setattr("funsuite_bgc_np.interproscan.image_platform", lambda engine, image: "linux/amd64")
        sample = _tree(tmp_path)
        report = _run(sample)
        summary = _summary(report)
        container = summary["interproscan"]["container"]
        assert container["recorded"] is True and container["engine"] == "docker"
        assert (container["engine_architecture"], container["emulated"]) == ("arm64", True)
        assert container["engine_memory_bytes"] == 16 * 1024**3 and container["executor_memory_mb"] == 16384
        assert (container["executor_memory_floored"], container["engine_memory_required_mb"]) == (False, 15360)
        deeptmhmm2, signalp = summary["sources"]["DeepTMHMM2"], summary["sources"]["SignalP-Euk"]
        assert (deeptmhmm2["image"], deeptmhmm2["image_platform"], deeptmhmm2["emulated"]) == (
            "interpro/deeptmhmm2:0.1.0-ffccb76", "linux/amd64", True
        )
        assert (signalp["image"], signalp["emulated"], signalp["mode"]) == ("interpro/signalp:6.0i", True, "fast")
        assert "mode" not in deeptmhmm2 and "full_length_check" not in signalp
        assert "emulated" not in summary["sources"]["Phobius"]  # a member the run did not have says nothing of how it ran
        # an engine whose architecture is the images' is native
        monkeypatch.setattr("funsuite_bgc_np.interproscan.engine_architecture", lambda engine: "amd64")
        native = _summary(_run(_tree(tmp_path / "native")))
        assert native["interproscan"]["container"]["emulated"] is False and native["sources"]["DeepTMHMM2"]["emulated"] is False

    def test_the_tool_runs_record_the_command_interproscan_ran_for_the_members(self, tmp_path):
        runs = _runs(_run(_tree(tmp_path)))
        signalp, deeptmhmm2 = runs["SignalP"].command, runs["DeepTMHMM2"].command
        assert signalp[:3] == ["python", "-m", "signalp.predict"] and signalp[signalp.index("--mode") + 1] == "fast"
        assert signalp[signalp.index("--organism") + 1] == "eukarya"  # modules/signalp/main.nf at 6.0.3.0
        assert deeptmhmm2[0] == "dtm2" and "--simplify-io" in deeptmhmm2 and deeptmhmm2[deeptmhmm2.index("--threads") + 1] == "2"
        assert runs["Phobius"].command == [] and runs["funsuite"].command == []  # not run / a FunSuite rule
        # the mode is the run's, read from its record: another mode is another tool run
        record = _record()
        record["tool_version"]["licensed"]["SignalP-Euk"]["mode"] = "slow-sequential"
        slow = _runs(_run(_tree(tmp_path / "slow"), fake=_fake(record=record)))["SignalP"]
        assert slow.command[slow.command.index("--mode") + 1] == "slow-sequential"

    def test_every_protein_with_a_full_length_topology_is_said_so_and_nothing_is_warned(self, tmp_path):
        report = _run(_tree(tmp_path))
        check = _summary(report)["sources"]["DeepTMHMM2"]["full_length_check"]
        assert (check["status"], check["checked_sequences"], check["unchecked_sequences"]) == ("full_length", 7, 0)
        assert (check["full_length"], check["not_full_length_total"], check["not_full_length"]) == (7, 0, [])
        assert check["longest"]["full_length"] is True and check["longest"]["length"] == max(len(s) for s in _proteins().values())
        assert [chunk["state"] for chunk in check["chunks"]] == ["checked"]
        assert not [w for w in report.bgc_annotate_warnings if "DeepTMHMM2" in w.message]
        # the predictions are kept with the chunk's raw files, for whoever wants to read DeepTMHMM2's own topology
        kept = list((tmp_path / SAMPLE / "bgc_annotate" / "raw" / "interproscan_ingest").glob("*/deeptmhmm2_predictions.json"))
        assert len(kept) == 1 and len(json.loads(kept[0].read_text(encoding="utf-8"))) == 7

    def test_a_missing_and_a_truncated_topology_are_named_and_warned_and_change_no_row(self, tmp_path):
        full_sample = _tree(tmp_path / "full")
        _run(full_sample)
        sample = _tree(tmp_path / "broken")
        report = _run(sample, fake=_fake(topology_drop=["AFUA_6G03480"], topology_truncate=["AFUA_6G08480"]))
        check = _summary(report)["sources"]["DeepTMHMM2"]["full_length_check"]
        assert (check["status"], check["checked_sequences"], check["full_length"], check["not_full_length_total"]) == ("not_full_length", 7, 5, 2)
        by_gene = {tuple(item["genes"]): item["problem"] for item in check["not_full_length"]}
        assert by_gene[("AFUA_6G03480",)] == "DeepTMHMM2 wrote no prediction for it"
        assert by_gene[("AFUA_6G08480",)].startswith("its topology string has ") and by_gene[("AFUA_6G08480",)].endswith(
            f"residues, the protein {len(_proteins()['AFUA_6G08480'])}"
        )
        [note] = [w.message for w in report.bgc_annotate_warnings if "no full-length topology" in w.message]
        assert note.startswith("DeepTMHMM2 gave no full-length topology for 2 protein(s) of the scope")
        assert "AFUA_6G03480" in note and "AFUA_6G08480" in note and "card T501" not in note
        # the check judges and records; DeepTMHMM2's own matches are unchanged, and each protein it named has one tm_topology_check row
        # (T481), the problem in its qualifiers, which reconciliation reads as "not assessed"
        checks = [row for row in _table(sample) if row["feature_type"] == "tm_topology_check"]
        assert sorted(row["locus_tag"] for row in checks) == ["AFUA_6G03480", "AFUA_6G08480"]
        assert {(r["feature_id"], r["level_hint"], r["method"], r["tool"]) for r in checks} == {
            ("funsuite:DEEPTMHMM2_NO_FULL_LENGTH_TOPOLOGY", "E5", "funsuite-heuristic:deeptmhmm2-full-length-check", "funsuite")
        }
        by_tag = {row["locus_tag"]: row["qualifiers"]["problem"] for row in checks}
        assert by_tag["AFUA_6G03480"] == "DeepTMHMM2 wrote no prediction for it" and by_tag["AFUA_6G08480"].startswith("its topology string")
        assert [row for row in _table(sample) if row["feature_type"] != "tm_topology_check"] == _table(full_sample)
        assert not [row for row in _table(full_sample) if row["feature_type"] == "tm_topology_check"]
        assert _runs(report)["DeepTMHMM2"].status == "done" and report.status == "annotated"
        # the run of the scope carries the same verdict for readers that look at the record
        run = json.loads((sample / "bgc_annotate" / "interproscan" / RECORD).read_text(encoding="utf-8"))
        assert run["results"]["deeptmhmm2"]["status"] == "not_full_length"
        assert run["results"]["deeptmhmm2"]["longest"]["length"] == max(len(s) for s in _proteins().values())

    def test_a_run_that_could_not_be_checked_says_so_and_a_run_before_the_check_is_not_a_pass(self, tmp_path):
        report = _run(_tree(tmp_path), fake=_fake(topology=False))  # DeepTMHMM2's task left nothing in the work directory
        check = _summary(report)["sources"]["DeepTMHMM2"]["full_length_check"]
        assert (check["status"], check["checked_sequences"], check["unchecked_sequences"]) == ("not_recorded", 0, 7)
        assert check["chunks"][0]["state"] == "could_not_check" and "no readable deeptmhmm2.json" in check["chunks"][0]["reason"]
        [note] = [w.message for w in report.bgc_annotate_warnings if "could not be made" in w.message]
        assert note.startswith("DeepTMHMM2's full-length topology check could not be made for the InterProScan chunk")
        # a record from before card T482 has no results.deeptmhmm2: summarised as not recorded, with no warning (an old tree
        # is not a failure, and it is not full-length either)
        assert localization._topology_summary(None) == {
            "status": "not_recorded",
            "why": "the run's record has no results.deeptmhmm2: it was made before that check was recorded",
        }
        assert localization.topology_notes(None) == []

    def test_the_run_of_the_scope_judges_only_the_proteins_it_took_from_each_chunk(self, tmp_path):
        from funsuite_bgc_np.bgc_annotate import interproscan_ingest as ingest
        from funsuite_bgc_np.interproscan import DEEPTMHMM2_PREDICTIONS, sequence_md5

        def chunk(name, record_results, predictions=None, ran=True):
            directory = tmp_path / name
            directory.mkdir()
            if predictions is not None:
                (directory / DEEPTMHMM2_PREDICTIONS).write_text(json.dumps(predictions), encoding="utf-8")
            return directory, {"members": {"run": ["DeepTMHMM2"] if ran else ["Pfam"]}, "results": record_results}

        sequence = "M" * 30
        md5 = sequence_md5(sequence)
        scope = {"K1": SimpleNamespace(locus_tags=["G1"]), "K2": SimpleNamespace(locus_tags=["G2"])}
        seen = {"K1": (md5, 30), "K2": (sequence_md5("A" * 50), 50)}
        good = {"id": md5, "segments": [["inside", 1, 30]]}
        entry = {"ran": True, "checked": True, "predictions": DEEPTMHMM2_PREDICTIONS}
        (c1, r1), (c2, r2) = chunk("c1", {"deeptmhmm2": entry}, [good]), chunk("c2", {})  # c2: made before card T482
        taken = {"K1": "c1", "K2": "c2"}
        mixed = ingest._assembled_topology([c1, c2], [r1, r2], taken, seen, scope)
        assert (mixed["status"], mixed["checked_sequences"], mixed["unchecked_sequences"], mixed["full_length"]) == ("partly_checked", 1, 1, 1)
        assert [state["state"] for state in mixed["chunks"]] == ["checked", "not_recorded"]
        # a chunk's protein that is no longer in the scope is not judged; the one that stays is
        taken_one = {"K1": "c1"}
        only = ingest._assembled_topology([c1, c2], [r1, r2], taken_one, seen, scope)
        assert (only["status"], only["checked_sequences"], only["unchecked_sequences"]) == ("full_length", 1, 0)
        # nothing recorded anywhere, no DeepTMHMM2 anywhere, a failing protein among the checked ones
        assert ingest._assembled_topology([c2], [r2], {"K2": "c2"}, seen, scope)["status"] == "not_recorded"
        c3, r3 = chunk("c3", {}, ran=False)
        assert ingest._assembled_topology([c3], [r3], {"K1": "c3"}, seen, scope)["status"] == "not_run"
        c4, r4 = chunk("c4", {"deeptmhmm2": entry}, [{"id": md5, "segments": [["inside", 1, 12]]}])
        assert ingest._assembled_topology([c4, c2], [r4, r2], taken | {"K1": "c4"}, seen, scope)["status"] == "not_full_length"
        c5, r5 = chunk("c5", {"deeptmhmm2": entry})  # the file the record names is gone
        gone = ingest._assembled_topology([c5], [r5], {"K1": "c5"}, seen, scope)
        assert gone["status"] == "not_recorded" and "is missing or unreadable" in gone["chunks"][0]["reason"]


def _with_protein(tag: str, sequence: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
    """The fixture's run (``data``: or this run) with one more protein, SYNTHETIC and with no match: InterProScan answers a result for it."""
    data = data if data is not None else _json()
    result = copy.deepcopy(data["results"][0])
    result.update(sequence=sequence, md5=interproscan.sequence_md5(sequence), xref=[{"name": tag, "id": tag}], matches=[])
    data["results"].append(result)
    return data


class TestTheErRetentionRule:
    """T481 (comparison row C07): the C-terminal [HKR]DEL, and PROSITE PS00014's broader pattern as a reporting flag."""

    def test_the_classical_tetrapeptide_at_the_c_terminus_is_a_row_at_e4(self):
        for motif in ("HDEL", "KDEL", "RDEL"):
            [row] = er_retention_rows("MKTAAAA" + motif)
            assert (row["feature_id"], row["q_start"], row["q_end"], row["level_hint"]) == (f"ER_retention:{motif}", 8, 11, "E4")
            assert (row["method"], row["tool"], row["feature_type"]) == (ER_RETENTION_METHOD, "funsuite", "er_retention_signal")
            assert row["qualifiers"]["classical_basis"] is True and row["qualifiers"]["ps00014_broad"] is True
            assert "Munro and Pelham 1987" in row["qualifiers"]["consensus"] and row["evidence_class"] == "rule_based_inference"
        assert ER_RETENTION_METHOD == "funsuite-heuristic:er-retention"

    def test_a_terminal_star_is_dropped_and_the_tetrapeptide_must_be_last(self):
        assert er_retention_rows("MKTAAAAHDEL*")[0]["q_end"] == 11
        assert er_retention_rows("MKTHDELAAAA") == [] and er_retention_rows("MKTAAAAHDE") == [] and er_retention_rows("") == []
        assert er_retention_rows("MKTAAAAHDELL") == [] and er_retention_rows("MKTAAAAHEEL") != []  # HEEL: PS00014's [DENQ] includes E

    def test_the_broad_pattern_without_the_classical_rule_is_a_reporting_flag_at_e5(self):
        for motif in ("QDEL", "SNEL", "AEEL", "KQEL"):
            [row] = er_retention_rows("MKTAAAA" + motif)
            assert (row["level_hint"], row["qualifiers"]["classical_basis"], row["qualifiers"]["ps00014_broad"]) == ("E5", False, True)
            assert "PS00014" in row["feature_label"]
        assert er_retention_rows("MKTAAAAGDEL") == [] and er_retention_rows("MKTAAAAHDQL") == []  # neither pattern

    def test_a_protein_ending_in_hdel_has_the_row_and_a_rule_change_annotates_it_alone(self, tmp_path, installed, monkeypatch):
        tag, sequence = "ZZ_HDEL", "MKT" + "A" * 40 + "HDEL"
        data = _with_protein(tag, sequence)
        sample = _tree(tmp_path / "tree", extra_genes={tag: sequence})
        report = _run(sample, fake=_fake(data))
        [row] = _rows(sample, tag, "er_retention_signal")
        assert (row["feature_id"], row["q_start"], row["q_end"], row["level_hint"]) == ("ER_retention:HDEL", str(len(sequence) - 3), str(len(sequence)), "E4")
        assert (row["method"], row["tool"], row["tool_version"]) == (ER_RETENTION_METHOD, "funsuite", funsuite_version)
        assert [r["locus_tag"] for r in _table(sample) if r["feature_type"] == "er_retention_signal"] == [tag]  # no other protein
        er = _summary(report)["er_retention"]
        assert er["classical_genes"] == [tag] and er["broad_only_genes"] == [] and "PS00014" in er["broad_pattern"]
        assert _runs(report)["funsuite"].keys_with_rows == 1 + sum(1 for tag_ in _proteins() if peroxisomal_signal_rows(_proteins()[tag_]))
        # a re-run reads the caches
        calls = len(installed.calls)
        _run(sample, fake=_fake(data))
        assert len(installed.calls) == calls
        # the rule changes (T345's digest): the protein whose rows change is annotated again, alone, and no other
        monkeypatch.setattr(localization, "er_retention_rows", lambda translation: [])
        changed = _run(sample, fake=_fake(data))
        assert installed.calls[calls:] == [[sequence_key(sequence)]]
        assert _rows(sample, tag, "er_retention_signal") == []
        assert _summary(changed)["deeploc"]["proteins_predicted_now"] == 1
        # the tables are those of a run on the same rule from nothing
        fresh = _tree(tmp_path / "fresh", extra_genes={tag: sequence})
        _run(fresh, fake=_fake(data))
        assert _table(fresh) == _table(sample)

    def test_the_rule_adds_no_parameter_to_the_cache_key(self, tmp_path):
        # the rows ride with the run's rows and the protein's digest: a tree cached before the card keeps its DeepLoc rows
        sample = _tree(tmp_path)
        report = _run(sample)
        key = report.metadata["cache"][ANNOTATOR]["cache_key"]
        manifest = json.loads((sample / step_reports.BGC_ANNOTATE_CACHE_DIR / ANNOTATOR / "manifest.json").read_text(encoding="utf-8"))
        assert manifest["cache_key"] == key and "er_retention" not in json.dumps(manifest["parameters"])
        assert manifest["parameters"]["localization_version"] == "1"


class TestTheTopologyCheckRows:
    def test_a_protein_t482s_check_names_has_a_row_and_the_others_have_none(self, tmp_path):
        sample = _tree(tmp_path)
        _run(sample, fake=_fake(topology_drop=["AFUA_6G03480"]))
        [row] = [r for r in _table(sample) if r["feature_type"] == "tm_topology_check"]
        assert (row["locus_tag"], row["feature_id"], row["level_hint"], row["method"]) == (
            "AFUA_6G03480", "funsuite:DEEPTMHMM2_NO_FULL_LENGTH_TOPOLOGY", "E5", TOPOLOGY_CHECK_METHOD
        )
        q = row["qualifiers"]
        assert q["member"] == "DeepTMHMM2" and q["problem"] == "DeepTMHMM2 wrote no prediction for it"
        assert q["sequence_length"] == len(_proteins()["AFUA_6G03480"]) and q["sequence_md5"] == interproscan.sequence_md5(_proteins()["AFUA_6G03480"])
        assert _summary(_run(_tree(tmp_path / "again"), fake=_fake(topology_drop=["AFUA_6G03480"])))["topology_check"]["genes"] == ["AFUA_6G03480"]

    def test_reconciliation_reads_the_row_so_the_gene_has_no_count_and_a_flag_and_the_others_keep_theirs(self, tmp_path):
        """T501, end to end: the run of the annotator, the evidence table and reconciliation's summaries of the genes."""
        report = _run(_tree(tmp_path), fake=_fake(topology_drop=["AFUA_6G03480"]))
        genes = {gene.locus_tag: gene for gene in report.genes}
        gene = genes["AFUA_6G03480"]
        assert gene.tm_count is None and gene.flag_names == {"tm_topology_not_assessed"} and "localization" in gene.tools_run
        (flag,) = gene.flags
        assert flag.reason.endswith("so its transmembrane segments are not assessed (P7)") and "DeepTMHMM2 wrote no prediction for it" in flag.reason
        assert len(flag.evidence_ids) == 1 and flag.evidence_ids[0] in gene.evidence_ids
        assert all(other.tm_count is not None and "tm_topology_not_assessed" not in other.flag_names for tag, other in genes.items() if tag != "AFUA_6G03480")
        # a full-length run: every gene has a count and none is flagged
        full = {gene.locus_tag: gene for gene in _run(_tree(tmp_path / "full")).genes}
        assert all(gene.tm_count is not None and not gene.flags for gene in full.values())
        assert {tag: gene.tm_count for tag, gene in full.items() if tag != "AFUA_6G03480"} == {
            tag: gene.tm_count for tag, gene in genes.items() if tag != "AFUA_6G03480"
        }

    def test_a_run_before_the_check_or_a_full_length_run_has_no_row(self, tmp_path):
        assert not [r for r in _table(_run_to(tmp_path / "full")) if r["feature_type"] == "tm_topology_check"]
        record = _record()
        for entry in (record.get("results") or {},):
            entry.pop("deeptmhmm2", None)  # a record from before card T482
        sample = _tree(tmp_path / "old")
        _run(sample, fake=_fake(record=record, topology=False))
        assert not [r for r in _table(sample) if r["feature_type"] == "tm_topology_check"]


class TestEveryProteinTheCheckNamesHasARow:
    """T501: the run's record lists 200 proteins with their genes, and the others apart (``not_full_length_rest``); every one is a row."""

    def _record(self, tmp_path, count: int):
        from funsuite_bgc_np.bgc_annotate import interproscan_ingest as ingest
        from funsuite_bgc_np.interproscan import DEEPTMHMM2_PREDICTIONS, sequence_md5

        directory = tmp_path / "c1"
        directory.mkdir()
        sequences = {f"K{index}": "M" * (30 + index) for index in range(count)}
        # DeepTMHMM2 wrote a truncated prediction for every protein but the first two
        predictions = [
            {"id": sequence_md5(sequence), "segments": [["inside", 1, 12]]}
            for index, sequence in enumerate(sequences.values())
            if index >= 2
        ] + [{"id": sequence_md5(sequence), "segments": [["inside", 1, len(sequence)]]} for sequence in list(sequences.values())[:2]]
        (directory / DEEPTMHMM2_PREDICTIONS).write_text(json.dumps(predictions), encoding="utf-8")
        scope = {key: SimpleNamespace(locus_tags=[f"G_{key}"]) for key in sequences}
        seen = {key: (sequence_md5(sequence), len(sequence)) for key, sequence in sequences.items()}
        entry = {"ran": True, "checked": True, "predictions": DEEPTMHMM2_PREDICTIONS}
        record = {"members": {"run": ["DeepTMHMM2"]}, "results": {"deeptmhmm2": entry}}
        return ingest._assembled_topology([directory], [record], dict.fromkeys(sequences, "c1"), seen, scope), sequences

    def test_a_check_that_fails_more_proteins_than_the_record_lists_keeps_the_others_apart(self, tmp_path):
        from funsuite_bgc_np.interproscan import sequence_md5

        check, sequences = self._record(tmp_path, 207)
        assert (check["status"], check["not_full_length_total"], check["full_length"]) == ("not_full_length", 205, 2)
        assert len(check["not_full_length"]) == 200 and len(check["not_full_length_rest"]) == 5
        assert set(check["not_full_length"][0]) == {"md5", "length", "genes", "problem"} and set(check["not_full_length_rest"][0]) == {"md5", "length", "problem"}
        # longest first, the rest after the 200
        lengths = [item["length"] for item in [*check["not_full_length"], *check["not_full_length_rest"]]]
        assert lengths == sorted(lengths, reverse=True) and len(lengths) == 205
        named, total = topology_failures({"results": {"deeptmhmm2": check}})
        assert total == 205 and len(named) == 205 and sequence_md5(sequences["K206"]) in named and sequence_md5(sequences["K0"]) not in named
        assert named[sequence_md5(sequences["K206"])]["problem"] == "its segments cover 12 of 236 residues"
        # nothing is left unnamed, so the note does not say that something is
        notes = topology_notes(check)
        assert len(notes) == 1 and notes[0].startswith("DeepTMHMM2 gave no full-length topology for 205 protein(s) of the scope")
        assert "names" not in notes[0]

    def test_a_record_made_before_the_card_names_200_at_most_and_the_note_says_so(self, tmp_path):
        check, _ = self._record(tmp_path, 207)
        old = {key: value for key, value in check.items() if key != "not_full_length_rest"}
        named, total = topology_failures({"results": {"deeptmhmm2": old}})
        assert total == 205 and len(named) == 200
        first, second = topology_notes(old)
        assert second.startswith("the run's record names 200 of the 205 proteins DeepTMHMM2 gave no full-length topology")

    def test_the_note_states_what_the_card_does(self, tmp_path):
        check, _ = self._record(tmp_path, 4)
        (note,) = topology_notes(check)
        assert "not assessed (null, or Phobius's where Phobius ran)" in note and "tm_topology_not_assessed" in note and "card T501" not in note
        assert "still counts it as none" not in note


def _run_to(root: Path) -> Path:
    sample = _tree(root)
    _run(sample)
    return sample


class TestThePeroxisomeConcordanceAndThePartialSequence:
    def test_the_rule_and_deeloc_agree_or_not_gene_by_gene(self, tmp_path, installed):
        # C08: AFUA_6G03540 has the PTS1 rule row and a (stand-in) DeepLoc Peroxisome call, AFUA_6G03480 a PTS2 rule row only
        report = _run(_tree(tmp_path))
        assert _summary(report)["peroxisomal_signals"]["concordance"] == {
            "deeploc": "run",
            "rule_only": 1,
            "deeploc_only": 0,
            "both": 1,
            "note": "genes by locus tag: a PTS1 or PTS2 rule row against DeepLoc 2.1's Peroxisome localization call",
        }

    def test_without_deeploc_only_the_rules_genes_are_known(self, annotated):
        _, report = annotated
        assert _summary(report)["peroxisomal_signals"]["concordance"] == {
            "deeploc": NOT_CHOSEN, "rule_only": 2, "deeploc_only": None, "both": None
        }

    def test_the_summary_counts_the_genes_whose_call_rests_on_part_of_the_sequence(self, tmp_path, installed, monkeypatch):
        deeploc_summary = _summary(_run(_tree(tmp_path / "default")))["deeploc"]
        assert (deeploc_summary["partial_sequence_genes"], deeploc_summary["partial_sequence_min_fraction"]) == (0, 0.5)
        assert deeploc_summary["least_fraction_read"] == round(1022 / 1675, 3)  # AFUA_6G03480, the one protein over 1,022 residues
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "localization_partial_min_fraction", 0.7)
        higher = _summary(_run(_tree(tmp_path / "higher"), annotator=Localization()))["deeploc"]
        assert (higher["partial_sequence_genes"], higher["partial_sequence_min_fraction"]) == (1, 0.7)


class TestTheInput:
    def test_no_run_fails_the_annotator_saying_what_to_do(self, tmp_path):
        report = _run(_tree(tmp_path), maker=False)
        [run] = [r for r in report.tool_runs if r.annotator == ANNOTATOR]
        assert run.status == "failed" and "interproscan_ingest makes earlier in the same BGC Annotate run" in run.reason
        assert not (tmp_path / SAMPLE / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).exists()

    def test_a_run_interproscan_ingest_could_not_make_fails_it_too(self, tmp_path):
        sample = _tree(tmp_path)
        report = _run(sample, fake=_fake(drop=["AFUA_6G09530"]))
        # the maker failed (InterProScan answered nothing for a gene of the scope): no run, so nothing for the reader
        [failed] = [r for r in report.tool_runs if r.annotator == ANNOTATOR]
        assert (failed.tool, failed.status) == ("InterProScan", "failed")
        assert "did not make it in this run" in failed.reason
        assert not (sample / RUN_DIR).exists()

    def test_a_run_changed_after_it_was_made_is_refused(self, tmp_path, monkeypatch):
        from funsuite_bgc_np.bgc_annotate import interproscan_ingest

        real = interproscan_ingest.assemble_run

        def assemble_and_change(*args, **kwargs):
            record = real(*args, **kwargs)
            with open(args[1] / "interproscan.json", "a", encoding="utf-8") as handle:
                handle.write(" ")
            return record

        monkeypatch.setattr(interproscan_ingest, "assemble_run", assemble_and_change)
        report = _run(_tree(tmp_path))
        [failed] = [r for r in report.tool_runs if r.annotator == ANNOTATOR]
        assert failed.status == "failed" and "changed after the run" in failed.reason


# --------------------------------------------------------------------------- DeepLoc 2.1


def _deeploc_answer(sequence: str) -> tuple[list[str], list[str], list[str]]:
    """The SYNTHETIC calls the stand-in DeepLoc gives a sequence (made-up, never DeepLoc's: README)."""
    if sequence.endswith("SKL"):
        return ["Peroxisome"], ["Peroxisomal targeting signal"], ["Soluble"]
    if sequence == _proteins()["AFUA_6G00360"]:
        return ["Plastid", "Mitochondrion"], ["Chloroplast transit peptide"], ["Soluble"]
    if sequence == _proteins()["AFUA_6G13780"]:
        return ["Cell membrane"], ["Transmembrane domain"], ["Transmembrane"]
    return ["Cytoplasm"], [], ["Soluble"]


def _deeploc_table(proteins: list[tuple[str, str]]) -> str:
    lines = [",".join(deeploc2.UPSTREAM_HEADER)]
    for name, sequence in proteins:
        locs, signals, mems = _deeploc_answer(sequence)
        numbers = [0.9 if label in locs else 0.1 for label in deeploc2.LOCALIZATIONS]
        numbers += [0.8 if label in mems else 0.2 for label in deeploc2.MEMBRANE_TYPES]
        lines.append(",".join([name, "|".join(locs), "|".join(signals), "|".join(mems), *map(str, numbers)]))
    return "\n".join(lines) + "\n"


class FakeDriver:
    """Stands in for :class:`deeploc2.DeepLoc2Driver`: answers a synthetic table and records every call."""

    calls: list[list[str]] = []
    fail_on: str | None = None

    def __init__(self, root=None, threads=None, time_limit=None, on_line=None, **_kwargs) -> None:
        self.threads, self.time_limit, self.runs, self.answer = threads, time_limit, 0, {}

    def predict(self, proteins: deeploc2.DeepLoc2Input) -> str:
        names = [name for name, _ in proteins.proteins]
        type(self).calls.append(names)
        if type(self).fail_on is not None and type(self).fail_on in names:
            raise deeploc2.DeepLoc2DriverError("stand-in crash")
        self.runs += 1
        self.answer = {"versions": {"torch": "2.5.1"}}
        return _deeploc_table(proteins.proteins)


@pytest.fixture
def installed(monkeypatch, tmp_path) -> type[FakeDriver]:
    """DeepLoc 2.1 'installed': the setup says so and the driver is the stand-in."""
    monkeypatch.setattr(
        localization,
        "deeploc_setup",
        lambda: DeepLocSetup(installed=True, root=tmp_path / "copy", version="2.1", manifest_sha256="a" * 64),
    )
    FakeDriver.calls, FakeDriver.fail_on = [], None
    monkeypatch.setattr(Localization, "driver_class", FakeDriver)
    return FakeDriver


class TestDeepLoc:
    def test_one_row_per_localization_and_membrane_type_upstream_called(self, tmp_path, installed):
        sample = _tree(tmp_path)
        report = _run(sample)
        assert len(installed.calls) == 1 and len(installed.calls[0]) == 7  # one driver process for the chunk
        [peroxisome, soluble] = _rows(sample, "AFUA_6G03540", "subcellular_location")
        assert (peroxisome["feature_id"], peroxisome["feature_label"], peroxisome["score"], peroxisome["level_hint"]) == (
            "DeepLoc:Peroxisome", "Peroxisome", "0.9", "E4"
        )
        assert (peroxisome["tool"], peroxisome["tool_version"], peroxisome["method"]) == ("DeepLoc", "2.1", "upstream:deeploc@2.1")
        assert peroxisome["qualifiers"]["signals"] == ["Peroxisomal targeting signal"] and peroxisome["qualifiers"]["call"] == "localization"
        assert set(peroxisome["qualifiers"]["localization_probabilities"]) == set(deeploc2.LOCALIZATIONS)
        assert (soluble["feature_id"], soluble["feature_label"], soluble["qualifiers"]["call"]) == (
            "DeepLoc:membrane_type:Soluble", "membrane type: Soluble", "membrane_type"
        )
        runs = _runs(report)
        assert (runs["DeepLoc"].status, runs["DeepLoc"].tool_version, runs["DeepLoc"].version_source) == ("done", "2.1", "pinned")
        assert runs["DeepLoc"].keys_with_rows == 7 and runs["DeepLoc"].wall_time_s is not None
        summary = _summary(report)["deeploc"]
        assert summary["status"] == "run" and summary["proteins_predicted_now"] == 7 and summary["driver_runs"] == 1
        assert summary["localization_calls"]["Cytoplasm"] == 4 and summary["membrane_type_calls"]["Soluble"] == 6

    def test_a_plastid_is_kept_as_called_and_marked_not_applicable_on_fungi(self, tmp_path, installed):
        sample = _tree(tmp_path)
        report = _run(sample)
        rows = {r["feature_id"]: r for r in _rows(sample, "AFUA_6G00360", "subcellular_location")}
        assert rows["DeepLoc:Plastid"]["level_hint"] == "E5"
        assert rows["DeepLoc:Plastid"]["qualifiers"]["fungal_applicability"] == NOT_APPLICABLE_NOTE
        assert rows["DeepLoc:Mitochondrion"]["level_hint"] == "E4" and "fungal_applicability" not in rows["DeepLoc:Mitochondrion"]["qualifiers"]
        assert rows["DeepLoc:Plastid"]["qualifiers"]["signals_not_applicable_on_fungi"] == ["Chloroplast transit peptide"]
        assert _summary(report)["deeploc"]["not_applicable_on_fungi"] == {
            "Chloroplast transit peptide": ["AFUA_6G00360"], "Plastid": ["AFUA_6G00360"]
        }

    def test_a_long_protein_says_the_fast_model_read_its_ends(self, tmp_path, installed):
        sample = _tree(tmp_path)
        _run(sample)
        [row, _membrane] = _rows(sample, "AFUA_6G03480", "subcellular_location")
        assert row["qualifiers"]["sequence_length"] == 1675 and row["qualifiers"]["residues_read"] == 1022
        assert "first and last 511" in row["qualifiers"]["clipped"]
        [short, _] = _rows(sample, "AFUA_6G03540", "subcellular_location")
        assert "clipped" not in short["qualifiers"]

    def test_upstreams_table_is_kept_unchanged_beside_its_chunk(self, tmp_path, installed):
        sample = _tree(tmp_path)
        _run(sample)
        [table] = list((sample / step_reports.BGC_ANNOTATE_RAW_DIR / ANNOTATOR).glob("*/deeploc2_results.csv"))
        scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
        assert table.read_text() == _deeploc_table([(p.seq_key, p.translation) for p in scope.proteins.values()])

    def test_a_rerun_reads_the_cache_and_writes_the_same_bytes(self, tmp_path, installed):
        sample = _tree(tmp_path)
        _run(sample)
        first = (sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes()
        report = _run(sample)
        assert len(installed.calls) == 1  # no second driver process
        assert (sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes() == first
        summary = _summary(report)["deeploc"]
        assert (summary["proteins_predicted_now"], summary["proteins_from_cache"], summary["driver_runs"]) == (0, 7, 0)
        assert _runs(report)["DeepLoc"].keys_with_rows == 7

    def test_a_failed_chunk_keeps_the_others_and_the_next_run_redoes_it(self, tmp_path, installed, monkeypatch):
        monkeypatch.setattr(Localization, "chunk_size", 3)
        sample = _tree(tmp_path)
        installed.fail_on = _key("AFUA_6G13780")
        report = _run(sample)
        failed = [r for r in report.tool_runs if r.annotator == ANNOTATOR and r.status == "failed"]
        assert {r.tool for r in failed} == {"SignalP", "DeepTMHMM2", "funsuite", "DeepLoc"} and "stand-in crash" in failed[0].reason
        assert _runs(report)["Phobius"].status == "not_requested"
        assert not (sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).exists()
        assert len(installed.calls) == 3
        installed.fail_on, installed.calls = None, []
        report = _run(sample)
        assert len(installed.calls) == 1 and _key("AFUA_6G13780") in installed.calls[0]  # only the chunk that failed
        assert _runs(report)["DeepLoc"].status == "done" and _summary(report)["deeploc"]["proteins_from_cache"] == 4

    def test_a_change_of_the_scope_runs_deeploc_on_the_protein_it_adds_alone(self, tmp_path, installed):
        # T345: the run of the scope is written again for every scope (T316), a kept protein's own result in it is not:
        # DeepLoc reads only the protein the scope gains, and the table is the bytes a run on that scope from nothing
        # writes. The gene carries the run's only SignalP 6 match (SYNTHETIC), so SignalP's release leaves the run with it.
        gained = "AFUA_6G14060"
        signalp = _synthetic_match("SignalP", "6.0i", "SignalP-Sec-SPI", "Sec/SPI", "SignalP_fast_eukarya", [(1, 18, 0.9997)])
        data = _with_matches({gained: [signalp]})
        sample = _tree(tmp_path / "tree")
        table = sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)
        _without(sample, gained)
        _run(sample, fake=_fake(data))
        without = table.read_bytes()
        kept = sorted(_key(tag) for tags in BGCS.values() for tag in tags if tag != gained)
        assert [sorted(call) for call in installed.calls] == [kept]
        _without(sample)  # the whole scope again
        report = _run(sample, fake=_fake(data))
        assert installed.calls[1:] == [[_key(gained)]]  # one driver process, on the one protein the scope gained
        summary = _summary(report)["deeploc"]
        assert (summary["proteins_predicted_now"], summary["proteins_from_cache"], summary["driver_runs"]) == (1, 6, 1)
        cache = report.metadata["cache"][ANNOTATOR]
        assert (cache["proteins_searched_now"], cache["proteins_from_cache"], cache["chunks_reused"]) == (1, 6, 1)
        [row] = _rows(sample, gained, "signal_peptide", tool="SignalP")  # its rows from the run are the run's
        assert row["method"] == "upstream:signalp@6.0i"
        whole = table.read_bytes()
        _without(sample, gained)
        _run(sample, fake=_fake(data))
        assert len(installed.calls) == 2 and table.read_bytes() == without  # nothing to predict: the chunks hold all
        # the same bytes as a run on each scope from nothing
        fresh = _tree(tmp_path / "fresh")
        _run(fresh, fake=_fake(data))
        assert (fresh / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes() == whole
        fresh_without = _tree(tmp_path / "fresh_without")
        _without(fresh_without, gained)
        _run(fresh_without, fake=_fake(data))
        assert (fresh_without / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes() == without

    def test_a_proteins_rows_from_the_run_follow_the_run(self, tmp_path, installed):
        # T345: the digest of what a protein's rows read of the run is kept with its chunk, so when the run gives a protein
        # other rows (InterProScan run again, answering a SYNTHETIC SignalP 6 match for one gene) that protein alone is
        # annotated again, DeepLoc included, and the table is a fresh run's
        changed = "AFUA_6G09530"
        sample = _tree(tmp_path / "tree")
        _run(sample)
        assert _rows(sample, changed, "signal_peptide") == [] and len(installed.calls) == 1
        shutil.rmtree(sample / step_reports.BGC_ANNOTATE_CACHE_DIR / "interproscan_ingest")  # InterProScan runs again
        signalp = _synthetic_match("SignalP", "6.0i", "SignalP-Sec-SPI", "Sec/SPI", "SignalP_fast_eukarya", [(1, 22, 0.98)])
        data = _with_matches({changed: [signalp]})
        report = _run(sample, fake=_fake(data))
        assert installed.calls[1:] == [[_key(changed)]]
        assert [row["feature_id"] for row in _rows(sample, changed, "signal_peptide")] == ["SignalP:SignalP-Sec-SPI"]
        assert _runs(report)["SignalP"].keys_with_rows == 1
        fresh = _tree(tmp_path / "fresh")
        _run(fresh, fake=_fake(data))
        assert (fresh / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes() == (
            sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)
        ).read_bytes()

    def test_installing_deeploc_changes_the_cache_key(self, tmp_path, installed, monkeypatch):
        sample = _tree(tmp_path)
        with_deeploc = json.loads((_run(sample) and (sample / "bgc_annotate" / "bgc_annotate.json")).read_text())
        monkeypatch.setattr(localization, "deeploc_setup", lambda: DeepLocSetup(installed=False, note=f"{NOT_CHOSEN}: x"))
        without = json.loads((_run(sample) and (sample / "bgc_annotate" / "bgc_annotate.json")).read_text())
        assert with_deeploc["metadata"]["cache"][ANNOTATOR]["cache_key"] != without["metadata"]["cache"][ANNOTATOR]["cache_key"]
        assert not any(row["tool"] == "DeepLoc" for row in _table(sample))

    def test_an_installed_copy_that_is_not_ready_fails_loudly(self, monkeypatch):
        monkeypatch.setattr(localization, "is_requested", lambda tool: True)
        monkeypatch.setattr(localization, "check_deeploc2_health", lambda: {"ready": False, "errors": ["ESM-1b file missing"]})
        with pytest.raises(RuntimeError, match="was chosen at setup but is not ready: ESM-1b file missing"):
            localization.deeploc_setup()
        monkeypatch.setattr(localization, "is_requested", lambda tool: False)
        assert localization.deeploc_setup().installed is False and localization.deeploc_setup().note.startswith(NOT_CHOSEN)


FAKE_DRIVER_SCRIPT = r'''
import json, os, sys
from pathlib import Path

request = json.loads(Path(sys.argv[1]).read_text())
Path(os.environ["T275_PROBE"]).write_text(json.dumps({"threads": request["threads"], "model": request["model"],
                                                       "fasta": Path(request["fasta"]).read_text()}))
out = Path(request["output_dir"])
out.mkdir(parents=True)
(out / "results_20260101-000000.csv").write_text(Path(os.environ["T275_TABLE"]).read_text())
Path(sys.argv[2]).write_text(json.dumps({"version": 1, "model": "Fast", "results_csv": "results_20260101-000000.csv",
                                         "versions": {"torch": "2.5.1"}, "torch_threads": request["threads"]}))
'''


class TestARuleChangeRereadsTheCacheAndRunsNoDeepLoc:
    """T330 (option B): a tree annotated under the extended PTS rules is read again under the classical ones from the files its chunks kept,
    never by running DeepLoc again."""

    MET = ("ZZ_MET", "MKT" + "A" * 40 + "AHM")  # PTS1 Met: a row under the extended rule only
    PHE = ("ZZ_PHE", "M" + "KIAAAAAQF" + "A" * 30)  # PTS2 Phe: the same
    TREE = {MET[0]: MET[1], PHE[0]: PHE[1]}

    def _data(self) -> dict[str, Any]:
        data = _with_protein(*self.MET)
        return _with_protein(*self.PHE, data=data)

    def _stored(self, sample: Path) -> dict[str, dict[str, Any]]:
        chunks = sample / step_reports.BGC_ANNOTATE_CACHE_DIR / ANNOTATOR / "chunks"
        return {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in sorted(chunks.glob("*.json"))}

    def test_a_cache_stored_under_the_extended_rules_is_re_read_with_no_deeploc_process(self, tmp_path, installed):
        sample = _tree(tmp_path / "tree", extra_genes=self.TREE)
        with pytest.MonkeyPatch.context() as before:
            _as_before_t330(before)
            first = _run(sample, fake=_fake(self._data()))
        assert [r["feature_id"] for r in _rows(sample, self.MET[0], "peroxisomal_signal")] == ["PTS1:AHM"]
        assert [r["feature_id"] for r in _rows(sample, self.PHE[0], "peroxisomal_signal")] == ["PTS2:KIAAAAAQF"]
        manifest = sample / step_reports.BGC_ANNOTATE_CACHE_DIR / ANNOTATOR / "manifest.json"
        assert "reading_key" not in json.loads(manifest.read_text(encoding="utf-8")) and "pts_rules" in json.loads(manifest.read_text(encoding="utf-8"))["parameters"]
        old_ids, old_raw = set(self._stored(sample)), {p.name for p in (sample / step_reports.BGC_ANNOTATE_RAW_DIR / ANNOTATOR).iterdir()}
        calls = len(installed.calls)
        assert calls == 1
        second = _run(sample, fake=_fake(self._data()))
        assert len(installed.calls) == calls  # DeepLoc ran for nobody
        cache = second.metadata["cache"][ANNOTATOR]
        assert cache["cache_key"] != first.metadata["cache"][ANNOTATOR]["cache_key"] and cache["reading_key"]
        assert (cache["chunks_run"], cache["chunks_reused"], cache["chunks_reread"], cache["proteins_reread"], cache["proteins_searched_now"]) == (0, 0, 1, 9, 0)
        assert _rows(sample, self.MET[0], "peroxisomal_signal") == [] and _rows(sample, self.PHE[0], "peroxisomal_signal") == []
        assert [r["feature_id"] for r in _rows(sample, "AFUA_6G03540", "peroxisomal_signal")] == ["PTS1:SKL"]  # the classical signals stay
        assert _summary(second)["deeploc"]["proteins_predicted_now"] == 0
        # peroxisomal_signal informs no level (never_informs_level): the rows that went change no gene's role, class, level or flag
        def facts(report: BgcAnnotateReport) -> dict[str, tuple[Any, ...]]:
            return {g.locus_tag: (g.role, g.protein_class, g.level, g.integrity, tuple(g.flags)) for g in report.genes}

        assert facts(second) == facts(first) and self.MET[0] in facts(first) and self.PHE[0] in facts(first)
        # the cache is the new reading's: chunk files and raw files moved under the ids of this cache key, then served
        stored = self._stored(sample)
        assert not set(stored) & old_ids and all(c["cache_key"] == cache["cache_key"] and c["reading_key"] == cache["reading_key"] for c in stored.values())
        assert {p.name for p in (sample / step_reports.BGC_ANNOTATE_RAW_DIR / ANNOTATOR).iterdir()} == set(stored) and not set(stored) & old_raw
        # the rows are those of a run on the new rules from nothing (which does run DeepLoc), byte for byte
        fresh = _tree(tmp_path / "fresh", extra_genes=self.TREE)
        _run(fresh, fake=_fake(self._data()))
        assert len(installed.calls) == calls + 1
        assert (fresh / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes() == (sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes()
        third = _run(sample, fake=_fake(self._data())).metadata["cache"][ANNOTATOR]
        assert (third["chunks_reused"], third["chunks_reread"]) == (1, 0) and len(installed.calls) == calls + 1

    def test_a_new_rule_version_re_reads_the_chunks_of_the_same_tool_run(self, tmp_path, installed, monkeypatch):
        sample = _tree(tmp_path)
        first = _run(sample)
        before = (sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes()
        monkeypatch.setattr(localization, "PTS_ROWS_VERSION", "3")
        second = _run(sample).metadata["cache"][ANNOTATOR]
        assert len(installed.calls) == 1 and second["cache_key"] == first.metadata["cache"][ANNOTATOR]["cache_key"]
        assert second["reading_key"] != first.metadata["cache"][ANNOTATOR]["reading_key"] and (second["chunks_reread"], second["chunks_run"]) == (1, 0)
        assert (sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes() == before

    def test_a_chunk_that_lost_its_deeploc_table_is_not_re_read_and_keeps_its_files(self, tmp_path, installed, monkeypatch):
        sample = _tree(tmp_path)
        _run(sample)
        [table] = list((sample / step_reports.BGC_ANNOTATE_RAW_DIR / ANNOTATOR).glob("*/deeploc2_results.csv"))
        table.unlink()
        monkeypatch.setattr(localization, "PTS_ROWS_VERSION", "3")
        report = _run(sample)
        run = _runs(report)["DeepLoc"]
        assert run.status == "failed" and "could not be re-read from its raw files" in run.reason and "deeploc2_results.csv is not in the chunk" in run.reason
        assert len(installed.calls) == 1 and table.parent.is_dir()  # nothing was run instead, the chunk is kept for the next run


def test_the_real_driver_class_runs_a_stand_in_driver_process(tmp_path, monkeypatch):
    """The annotator through :class:`deeploc2.DeepLoc2Driver` itself: a process of the helper environment's interpreter
    (here a stand-in driver script, synthetic table), the run's CPUs, its time limit, upstream's table kept."""
    sample = _tree(tmp_path / "tree")
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    table = tmp_path / "table.csv"
    table.write_text(_deeploc_table([(p.seq_key, p.translation) for p in scope.proteins.values()]))
    script = tmp_path / "fake_driver.py"
    script.write_text(FAKE_DRIVER_SCRIPT)
    prefix = tmp_path / "envs" / "funsuite-deeploc2"
    (prefix / "bin").mkdir(parents=True)
    (prefix / "bin" / "python").symlink_to(sys.executable)
    monkeypatch.setenv(deeploc2.DEEPLOC2_ENV_VAR, str(prefix))
    monkeypatch.setenv("T275_TABLE", str(table))
    monkeypatch.setenv("T275_PROBE", str(tmp_path / "probe.json"))
    monkeypatch.setattr(deeploc2, "DEEPLOC2_DRIVER_SCRIPT", script)
    monkeypatch.setattr(
        localization, "deeploc_setup", lambda: DeepLocSetup(installed=True, root=tmp_path / "copy", version="2.1")
    )
    report = _run(sample, cpus=3)
    probe = json.loads((tmp_path / "probe.json").read_text())
    assert probe["threads"] == 3 and probe["model"] == "Fast" and probe["fasta"].count(">") == 7
    assert _runs(report)["DeepLoc"].status == "done" and _runs(report)["DeepLoc"].keys_with_rows == 7
    [kept] = list((sample / step_reports.BGC_ANNOTATE_RAW_DIR / ANNOTATOR).glob("*/deeploc2_results.csv"))
    assert kept.read_text() == table.read_text()


# --------------------------------------------------------------------------- pre-flight and wiring


class TestThePreflightAndTheWiring:
    def test_it_is_built_default_and_reads_interproscan_ingests_run(self):
        assert ANNOTATORS[ANNOTATOR] is Localization and ANNOTATOR in default_annotator_names()
        assert Localization.required_tools == () and Localization.reads_bgc_mining_tools == ()
        assert Localization.reads_runs == ("interproscan",) and Localization.optional_licensed_tools == ("deeploc2", "targetp")
        assert ANNOTATOR in annotators_for_bgc_mining([]) and ANNOTATOR in annotators_for_bgc_mining(["antismash"])

    def test_listing_it_without_interproscan_ingest_is_refused(self):
        from funsuite_bgc_np.bgc_annotate import resolve_annotators

        with pytest.raises(ValueError, match="list interproscan_ingest too"):
            resolve_annotators([ANNOTATOR])
        assert [a.name for a in resolve_annotators([ANNOTATOR, "interproscan_ingest"])] == ["interproscan_ingest", ANNOTATOR]

    def test_the_licensed_tools_are_verified_only_when_the_user_chose_them(self, monkeypatch):
        # a fresh checkout (conftest hides the host's licensed copies, no choice recorded): nothing to verify, said "not chosen at setup" (T668)
        listed = ["interproscan_ingest", ANNOTATOR]  # it reads interproscan_ingest's run: the two are listed together
        assert annotator_tools(listed) == ["interproscan", "smips", "go"]
        assert unrequested_licensed_tools(listed) == ["signalp6", "phobius", "deeploc2", "targetp"]
        assert unrequested_licensed_tools(["context_ingest"]) == []
        monkeypatch.setattr(annotator_module, "is_requested", lambda tool: tool == "deeploc2")
        assert annotator_tools(listed) == ["interproscan", "smips", "go", "deeploc2"]
        assert unrequested_licensed_tools(listed) == ["signalp6", "phobius", "targetp"]
        monkeypatch.setattr(annotator_module, "is_requested", lambda tool: True)
        assert annotator_tools(listed) == ["interproscan", "smips", "go", "signalp6", "phobius", "deeploc2", "targetp"]
        assert unrequested_licensed_tools(listed) == []

    def test_the_cli_says_deeploc_was_not_chosen_and_runs_without_it(self, tmp_path, capsys, monkeypatch):
        sample = _tree(tmp_path)
        verified: list[str] = []
        monkeypatch.setattr(cli, "ensure_tool_ready", lambda tool, **_kwargs: verified.append(tool))
        with _fake().active():
            assert cli.main(["bgc-annotate", str(sample), "--annotators", f"interproscan_ingest,{ANNOTATOR}", "--cpus", "1"]) in (None, 0)
        assert verified == ["interproscan", "smips", "go"]  # the InterProScan install and the container engine, SMIPS and the Gene Ontology (T483)
        out = capsys.readouterr().out
        assert "deeploc2: not chosen at setup" in out and "signalp6: not chosen at setup" in out and "phobius: not chosen at setup" in out
        assert "localization (DeepLoc): not run: not chosen at setup" in out
        assert "not installed (licensed" not in out
        assert "localization (DeepTMHMM2 0.1.0): 4 of 7 protein(s) with at least one row." in out

    def test_listing_it_without_interproscan_ingest_stops_the_parse(self):
        from test_annotation_runner import _WorkflowError, _parse_common

        with pytest.raises(_WorkflowError, match="add interproscan_ingest to tools.bgc_annotate"):
            _parse_common({"tools": {"bgc_mining": ["antismash", "consolidate"], "bgc_annotate": [ANNOTATOR]}})

    def test_the_rule_declares_no_run_it_reads(self):
        from types import SimpleNamespace

        from test_annotation_runner import _parse_common

        listed = _parse_common({"tools": {"bgc_mining": ["consolidate"], "bgc_annotate": ["interproscan_ingest", ANNOTATOR]}})
        assert listed["get_bgc_annotate_bgc_mining_inputs"](SimpleNamespace(sample="s1")) == []
        common = _parse_common({})
        assert ANNOTATOR in common["BGC_ANNOTATE_ANNOTATORS"] and ANNOTATOR in common["BGC_ANNOTATE_DEFAULT_ANNOTATORS"]
        assert ANNOTATOR not in common["BGC_ANNOTATE_READS_BGC_MINING"]
        assert common["BGC_ANNOTATE_READS_RUNS"][ANNOTATOR] == ("interproscan",)

    def test_the_web_card_names_each_tool_of_the_annotator(self, annotated):
        from funsuite_bgc_np.server.pipeline_runner import bgc_annotate_card

        _sample, report = annotated
        line = bgc_annotate_card(report)
        # T432: a tool that did not run says the WHOLE reason the report records for it (the text before its first colon was all it said)
        runs = {run.tool: run for run in report.tool_runs if run.annotator == ANNOTATOR}
        assert "localization: SignalP 0 of 7, DeepTMHMM2 4 of 7, " in line, line
        for tool in ("Phobius", "DeepLoc"):
            assert runs[tool].status == "not_requested" and runs[tool].reason
            assert f"{tool} not run ({runs[tool].reason})" in line, line
        assert ", funsuite 2 of 7, " in line, line
