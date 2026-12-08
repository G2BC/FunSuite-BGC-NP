"""BGC Annotate: transcription factors from the PI's domain list (T276; ``docs/bgc_annotate.md`` §3, §4.1, §5, P12, §8,
§9 and §15).

The annotator ``transcription_factors`` reads the domain matches of the InterProScan run of the BGC proteins that
``interproscan_ingest`` makes earlier in the same BGC Annotate run (decision 41, T316), applies the PI's list
(``resources/tf/tf_domains.tsv``, roles confirmed by board decision 39) and FunSuite's TF rules, and searches the known
regulators with DIAMOND. These tests run ``interproscan_ingest`` before it with ``tests/annotation_interproscan_testkit.py`` standing
in for InterProScan's and SMIPS's processes, which answer with a trimmed real run of InterProScan 6.0.3.0 on Af293
chromosome 6, and read the real DIAMOND 2.2.8 table of the same twelve proteins
(``tests/fixtures/annotation/transcription_factors/``, README there) inside a synthetic results tree; DIAMOND itself is a
stand-in that answers with that table (the unit tier runs no tool). Three of the twelve proteins lie outside every BGC:
since decision 41 InterProScan is never run on them, so the one counts table is that of the BGC genes (T331; the
table of the whole run, equal to it, was dropped by decision 48, T401).
They check the resources (the list against the PI's workbook, the confirmed roles, the validation columns, the
transposable-element families, the known regulators), every row type, the TE discount, the thresholds, the counts in the
workbook's layout, the cache, the failures, the pre-flight of the known-regulator database and the wiring.
"""

from __future__ import annotations

import csv
import dataclasses
import functools
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path
from typing import Any

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord
from annotation_interproscan_testkit import FakeInterProScan

from funsuite_bgc_np import step_reports
from funsuite_bgc_np import tf_known_regulators as known
from funsuite_bgc_np.annotation_contract import sequence_key
from funsuite_bgc_np.bgc_annotate import (
    ANNOTATORS,
    annotator_tools,
    annotators_for_bgc_mining,
    default_annotator_names,
    load_scope,
    run_bgc_annotate,
)
from funsuite_bgc_np.bgc_annotate import reconcile as rc
from funsuite_bgc_np.bgc_annotate import tf
from funsuite_bgc_np.bgc_annotate.interproscan_ingest import InterProScanIngest
from funsuite_bgc_np.bgc_annotate.tf import (
    ANNOTATOR,
    CANDIDATE_METHOD,
    FAMILY_METHOD,
    SUBTYPE_METHOD,
    TF_DOMAIN_COLUMNS,
    TranscriptionFactors,
    load_te_domains,
    load_tf_list,
    read_workbook,
    tf_families,
)
from funsuite_bgc_np.consolidation.models import AnnotationEvidence, BgcAnnotateReport
from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS
from funsuite_bgc_np.reporting import TimeLimit

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "annotation" / "transcription_factors"
RESOURCES = REPO_ROOT / "src" / "funsuite_bgc_np" / "resources" / "tf"
SAMPLE = "NC_007199.1"
#: The consolidated BGCs of the test tree; the other three proteins of the fixture lie outside every BGC.
BGCS: dict[str, list[str]] = {
    "BGC_A": ["AFUA_6G03430", "AFUA_6G07230", "AFUA_6G09630", "AFUA_6G12150"],
    "BGC_B": ["AFUA_6G00400", "AFUA_6G05070", "AFUA_6G08450", "AFUA_6G09530", "AFUA_6G09940"],
}
OUTSIDE = ["AFUA_6G02690", "AFUA_6G07800", "AFUA_6G12522"]


def _proteins() -> dict[str, str]:
    return {r.id: str(r.seq) for r in SeqIO.parse(str(FIXTURE / "interproscan" / "proteins.fasta"), "fasta")}


def _key(tag: str) -> str:
    return sequence_key(_proteins()[tag])


def _json() -> dict[str, Any]:
    return json.loads((FIXTURE / "interproscan" / "interproscan.json").read_text(encoding="utf-8"))


def _tree(root: Path, *, bgcs: dict[str, list[str]] | None = None, proteins: dict[str, str] | None = None) -> Path:
    """A BGC Mining report and GenBank of ``bgcs`` (:data:`BGCS`), and no InterProScan run: ``interproscan_ingest``
    makes it in the same BGC Annotate run. The genes sit at synthetic coordinates (the annotator finds a protein by its
    sequence key). ``proteins`` (default: the fixture's) names the sequence of each locus tag."""
    sample = root / SAMPLE
    (sample / "consolidated").mkdir(parents=True, exist_ok=True)
    bgcs = bgcs or BGCS
    proteins = proteins or _proteins()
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
        "created_at": "2026-10-20T00:00:00Z",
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


class FixtureSearch:
    """A stand-in for :class:`~funsuite_bgc_np.tf_known_regulators.KnownRegulatorSearch`: it answers with the real
    DIAMOND 2.2.8 table of the fixture (the rows of the chunk's queries), keeps it in the chunk's directory as the real
    search does, and counts its calls."""

    calls: list[int] = []
    table = FIXTURE / "diamond_known_regulators.tsv"

    def version(self, limit: TimeLimit) -> str:
        return "2.2.8"

    def database_record(self) -> dict[str, Any]:
        return {
            "name": known.DATABASE_NAME,
            "list_sha256": known.list_sha256(),
            "fasta_sha256": hashlib.sha256(b"fixture").hexdigest(),
            "entries": len(known.load_known_regulators()),
        }

    def search(self, query: Path, workdir: Path, threads: int, limit: TimeLimit) -> tuple[list[dict[str, Any]], list[str]]:
        keys = {line[1:].strip() for line in query.read_text(encoding="utf-8").splitlines() if line.startswith(">")}
        lines = [line for line in self.table.read_text(encoding="utf-8").splitlines(keepends=True) if line.split("\t")[0] in keys]
        (workdir / "diamond_known_regulators.tsv").write_text("".join(lines), encoding="utf-8")
        type(self).calls.append(len(keys))
        return known.parse_hits("".join(lines)), ["diamond", "blastp", "--query", str(query)]


@pytest.fixture
def fixture_search(monkeypatch: pytest.MonkeyPatch):
    FixtureSearch.calls = []
    monkeypatch.setattr(TranscriptionFactors, "search_class", FixtureSearch)
    return FixtureSearch


def _fake(data: dict[str, Any] | None = None, **kwargs: Any) -> FakeInterProScan:
    """InterProScan and SMIPS answering with the fixture's run (``data`` replaces its JSON)."""
    return FakeInterProScan(FIXTURE / "interproscan", data=data, smips_table=None, **kwargs)


def _run(sample: Path, cpus: int = 2, fake: FakeInterProScan | None = None, maker: bool = True) -> BgcAnnotateReport:
    """``interproscan_ingest`` then the transcription-factor annotator (``maker`` ``False``: the annotator alone)."""
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    annotators = [*([InterProScanIngest()] if maker else []), TranscriptionFactors()]
    with (fake or _fake()).active():
        return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, annotators, cpus=cpus)


def _table(sample: Path) -> list[dict[str, Any]]:
    with open(sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR), encoding="utf-8", newline="") as handle:
        return [{**row, "qualifiers": json.loads(row["qualifiers"])} for row in csv.DictReader(handle, delimiter="\t")]


def _rows(sample: Path, locus_tag: str, feature_type: str | None = None) -> list[dict[str, Any]]:
    return [r for r in _table(sample) if r["locus_tag"] == locus_tag and (feature_type is None or r["feature_type"] == feature_type)]


def _summary(report: BgcAnnotateReport) -> dict[str, Any]:
    return report.metadata["annotator_summaries"][ANNOTATOR]


def _counts(sample: Path, scope: str) -> list[list[str]]:
    path = sample / step_reports.BGC_ANNOTATE_TABLES_DIR / f"{ANNOTATOR}.family_counts.{scope}.tsv"
    return [line.split("\t") for line in path.read_text(encoding="utf-8").splitlines()]


@pytest.fixture
def annotated(tmp_path: Path, fixture_search) -> tuple[Path, BgcAnnotateReport]:
    sample = _tree(tmp_path)
    return sample, _run(sample)


# --------------------------------------------------------------------------------------------------------------------
# The resources


def _interpro_110_resolution() -> dict[str, dict[str, str]]:
    """The InterPro 110.0 state of the accessions the list replaces and of what their rows match through (the fixture, in file order)."""
    with open(FIXTURE / "interpro_110_resolution.tsv", encoding="utf-8", newline="") as handle:
        return {row["accession"]: row for row in csv.DictReader(handle, delimiter="\t")}


#: Card T816 (the user, 2026-11-20): the six accessions of the PI's workbook that InterPro 110.0 no longer holds, and the valid
#: accession each row of the list is written under (IPR012294's by the user's own answer: "Yes" to IPR012295).
RESOLVED = {
    "IPR000005": "IPR018060",
    "IPR001808": "IPR012318",
    "IPR004022": "IPR018501",
    "IPR007087": "IPR013087",
    "IPR008895": "IPR046757",
    "IPR012294": "IPR012295",
}
#: The subfamilies the list leaves out ("only transcription factors", the user, 2026-11-20): nine below the C2H2 zinc finger, four below bHLH.
LEFT_OUT = {
    "IPR013087": {"IPR000690", "IPR003604", "IPR013085", "IPR022755", "IPR034731", "IPR048414", "IPR049009", "IPR054177", "IPR059042"},
    "IPR011598": {"IPR028819", "IPR028822", "IPR056193", "IPR056194"},
    "IPR009071": {"IPR029215", "IPR047443", "IPR048016", "IPR055339"},
}


def _hierarchy() -> tuple[dict[str, list[str]], dict[str, str]]:
    """InterPro 110.0's hierarchy below the entries of the list, from the fixture: ``parent -> children`` and ``child -> parent``."""
    parent_of = {a: row["parent"] for a, row in _interpro_110_resolution().items() if row["parent"]}
    children: dict[str, list[str]] = {}
    for child, parent in parent_of.items():
        children.setdefault(parent, []).append(child)
    return children, parent_of


def _below(accession: str, children: dict[str, list[str]]) -> set[str]:
    found: set[str] = set()
    for child in children.get(accession, ()):
        found |= {child} | _below(child, children)
    return found


class TestTheList:
    def test_the_list_is_the_pis_workbook_with_its_roles_confirmed(self):
        all_entries = load_tf_list()
        workbook = read_workbook(RESOURCES / tf.WORKBOOK_FILE)
        # the workbook's 189 accessions come first, in its order; the 19 entries and signatures of card T779 follow
        entries = all_entries[: len(workbook)]
        # T816: a row keeps the workbook's place and name; six are written under the valid accession and name the workbook's in `replaces`
        assert [(w.accession, w.name) for w in workbook] == [(e.workbook_accession, e.name_user) for e in entries]
        assert {e.replaces: e.accession for e in all_entries if e.replaces} == RESOLVED
        assert all(e.workbook_accession == e.accession for e in all_entries if not e.replaces)
        assert [w.sheet for w in workbook] == [tf.SHEETS[e.source] for e in entries] == [tf.sheet_of(e) for e in entries]
        assert len(entries) == 189 and len(all_entries) == 235 and sum(e.source == "Shelest2017" for e in entries) == 79
        # decision 42 (T331, question 2): IPR012340 is the PI's own addition to the Shelest sheet, not Shelest 2017's
        assert [e.accession for e in entries if e.source == "PI"] == ["IPR012340"] and tf.SHEETS["PI"] == "(Shelest, 2017)"
        assert [e.accession for e in all_entries[189:]] == list(ADDED)
        assert {e.source for e in all_entries[189:]} == {"PI"} and {tf.sheet_of(e) for e in all_entries[189:]} == {tf.ADDITIONS_SHEET}
        assert sum(e.source == "MycoCosm" for e in all_entries) == 109
        with open(RESOURCES / tf.TF_DOMAINS_FILE, encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle, delimiter="\t"))
        assert tuple(rows[0]) == TF_DOMAIN_COLUMNS
        # decision 39: the PI's proposed roles, confirmed as proposed
        assert all(row["tf_role"] == row["tf_role_proposed"] and row["curation_status"] == "confirmed" for row in rows)
        roles = lambda subset: {role: sum(row["tf_role"] == role for row in subset) for role in tf.ROLES}  # noqa: E731
        assert roles(rows[:189]) == {"dbd": 86, "coregulator": 55, "conditional": 48}
        assert roles(rows) == {"dbd": 132, "coregulator": 55, "conditional": 48}

    def test_every_accession_was_validated_and_nothing_was_dropped(self):
        with open(RESOURCES / tf.TF_DOMAINS_FILE, encoding="utf-8", newline="") as handle:
            rows = {row["accession"]: row for row in csv.DictReader(handle, delimiter="\t")}
        assert {row["interpro_release"] for row in rows.values()} == {"110.0"}
        # T816: the list names valid accessions only; the six the release no longer holds are resolved, none is listed
        assert {row["status"] for row in rows.values()} == {"current"} == {tf.CURRENT_STATUS}
        assert not set(RESOLVED) & set(rows)
        resolved = {row["replaces"]: row for row in rows.values() if row["replaces"]}
        assert {old: row["accession"] for old, row in resolved.items()} == RESOLVED
        assert all("obsolete_resolved" in row["issues"].split(";") for row in resolved.values())
        assert not any("obsolete_resolved" in row["issues"] for row in rows.values() if not row["replaces"])
        # a resolved row matches through its own accession first, then what the obsolete entry's former signatures are in now
        assert rows["IPR018501"]["match_accessions"] == "IPR018501" and rows["IPR018501"]["current_name"] == "DDT domain"
        assert rows["IPR018060"]["match_accessions"].split(";") == ["IPR018060", "IPR018062", "IPR020449"]
        assert rows["IPR012318"]["match_accessions"].split(";") == ["IPR012318", "IPR018335"]
        assert rows["IPR046757"]["match_accessions"].split(";") == ["IPR046757", "PTHR13275"]
        c2h2 = rows["IPR013087"]
        assert c2h2["current_name"] == "Zinc finger C2H2-type" and c2h2["name_user"] == "Zinc finger, C2H2-type" and c2h2["tf_role"] == "dbd"
        subfamilies = c2h2["subfamilies"].split(";")
        # ... and through the subfamilies of those entries ("IPR013087 is valid with the subfamilies"), the transcription factors only
        assert c2h2["match_accessions"].split(";") == ["IPR013087", "IPR041697", "PF13465", *subfamilies]
        assert len(subfamilies) == 19 == len(set(subfamilies)) and subfamilies == sorted(subfamilies) and not set(subfamilies) & LEFT_OUT["IPR013087"]
        assert {"IPR048420", "IPR059009", "IPR059095", "IPR060750", "IPR056438"} <= set(subfamilies)  # Zap1, the fungal C2H2 pair, Tri6, CTCF
        assert c2h2["issues"].split(";") == ["obsolete_resolved", "subfamilies_left_out"]
        # the user's "yes": every InterPro entry of the list matches through the entries below it, 19 rows in all
        with_subfamilies = {a: row["subfamilies"].split(";") for a, row in rows.items() if row["subfamilies"]}
        assert len(with_subfamilies) == 20 and sum(map(len, with_subfamilies.values())) == 105
        assert {a: len(v) for a, v in with_subfamilies.items() if len(v) > 5} == {"IPR001766": 24, "IPR013087": 19, "IPR011598": 25}
        assert with_subfamilies["IPR001138"] == ["IPR020448"] and with_subfamilies["IPR039355"] == ["IPR016374", "IPR016375"]  # an entry added by T779 too
        assert {"IPR057071", "IPR057072", "IPR047206", "IPR040106"} <= set(with_subfamilies["IPR011598"])  # INO2, INO4, CBF1-like, Esc1: fungal bHLH domains
        assert {rows[a]["db"] for a in with_subfamilies} == {"InterPro"}
        assert with_subfamilies["IPR009071"] == ["IPR049523", "IPR058607"]  # T817: the HMG box entry, its two transcription-factor subfamilies
        assert {a for a, row in rows.items() if "subfamilies_left_out" in row["issues"].split(";")} == set(LEFT_OUT)
        # IPR012294: no entry integrates its one former signature; the user's "Yes" names the row IPR012295, and SSF55945 is still matched
        tbp = rows["IPR012295"]
        assert (tbp["db"], tbp["match_accessions"], tbp["entry_type"], tbp["current_name"]) == ("InterPro", "IPR012295;SSF55945", "Homologous_superfamily", "TBP domain superfamily")
        assert tbp["issues"].split(";") == ["obsolete_resolved", "valid_accession_decided", "homologous_superfamily"] and tbp["tf_role"] == "conditional"
        assert [a for a, row in rows.items() if "valid_accession_decided" in row["issues"]] == ["IPR012295"]
        assert not any("no_successor_entry" in row["issues"] for row in rows.values()) and "SSF55945" not in rows
        # the PI's rationale is kept and the decision is said after it
        assert c2h2["rationale"].startswith("C2H2 zinc finger; the valid accession for IPR007087") and "card T816" in c2h2["rationale"]
        for accession, row in rows.items():
            assert row["match_accessions"].split(";")[0] == accession and row["current_name"] and row["entry_type"], accession
            if not row["replaces"]:
                assert row["match_accessions"].split(";") == [accession, *filter(None, row["subfamilies"].split(";"))], accession
        superfamilies = {a for a, row in rows.items() if row["entry_type"] == "Homologous_superfamily"}
        # 14 of the workbook, IPR012295 that stands for its IPR012294, IPR036864, IPR046347, the seven of T817 and the copper fist of group D
        assert len(superfamilies) == 25 and all("homologous_superfamily" in rows[a]["issues"] for a in superfamilies)
        assert rows["PF00172"]["integrated_in"] == "IPR001138" and rows["PF00172"]["pfam_release"] == "38.2"

    def test_every_entry_below_an_entry_of_the_list_is_matched_or_left_out_with_a_reason(self):
        """T816, the user's answers of 2026-11-20 ("yes" to the subfamilies of every entry, "only transcription factors"): the fixture
        holds InterPro 110.0's hierarchy below the entries of the list. Each row matches through exactly the entries below its own
        that the build script does not leave out; only a `dbd` row leaves any out, each with its reason; an entry below one that
        is left out is left out too; and the kept ones whose function InterPro does not state are named for the PI."""
        builder = _builder()
        children, parent_of = _hierarchy()
        with open(RESOURCES / tf.TF_DOMAINS_FILE, encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle, delimiter="\t"))
        left_out: dict[str, set[str]] = {}
        for row in rows:
            kept = [a for a in row["subfamilies"].split(";") if a]
            homes = [a for a in row["match_accessions"].split(";") if a not in kept]
            below = set().union(*(_below(home, children) for home in homes))
            assert set(kept) <= below and kept == sorted(kept), row["accession"]
            if below - set(kept):
                left_out[row["accession"]] = below - set(kept)
                assert row["tf_role"] == "dbd", f"{row['accession']}: only a dbd row was judged"
            assert ("subfamilies_left_out" in row["issues"].split(";")) == bool(below - set(kept)), row["accession"]
        assert left_out == LEFT_OUT and set().union(*left_out.values()) == set(builder.SUBFAMILIES_LEFT_OUT)
        assert all(reason and "\t" not in reason for reason in builder.SUBFAMILIES_LEFT_OUT.values())
        for accession in builder.SUBFAMILIES_LEFT_OUT:
            assert _below(accession, children) <= set(builder.SUBFAMILIES_LEFT_OUT), f"an entry below {accession} is matched"
        kept_of_dbd = {a for row in rows if row["tf_role"] == "dbd" for a in row["subfamilies"].split(";") if a}
        assert set(builder.SUBFAMILIES_FUNCTION_NOT_STATED) <= kept_of_dbd and not set(builder.SUBFAMILIES_FUNCTION_NOT_STATED) & set(builder.SUBFAMILIES_LEFT_OUT)
        assert {"IPR059009", "IPR059095"} <= set(builder.SUBFAMILIES_FUNCTION_NOT_STATED)
        # the list holds no row for a subfamily: a subfamily takes its row's role
        assert not {a for row in rows for a in row["subfamilies"].split(";") if a} & {row["accession"] for row in rows}

    def test_the_build_refuses_a_subfamily_table_that_does_not_fit_the_hierarchy(self, monkeypatch):
        builder = _builder()
        entry = {"database": "InterPro"}
        entries = {a: entry for a in ("IPR900001", "IPR900002", "IPR900003", "IPR900004")}
        tree = {"IPR900001": ["IPR900002", "IPR900004"], "IPR900002": ["IPR900003"]}
        assert builder.subfamilies_of(["IPR900001"], entries, tree) == (("IPR900002", "IPR900003", "IPR900004"), ())
        monkeypatch.setattr(builder, "SUBFAMILIES_LEFT_OUT", {"IPR900002": "not a transcription factor", "IPR900003": "below it"})
        assert builder.subfamilies_of(["IPR900001"], entries, tree) == (("IPR900004",), ("IPR900002", "IPR900003"))
        assert builder.subfamilies_of(["PF90001"], {**entries, "PF90001": {"database": "Pfam"}}, tree) == ((), ())
        with pytest.raises(SystemExit, match="whose role makes no transcription-factor call"):
            builder.subfamilies_of(["IPR900001"], entries, tree, judged=False)
        monkeypatch.setattr(builder, "SUBFAMILIES_LEFT_OUT", {"IPR900002": "not a transcription factor"})
        with pytest.raises(SystemExit, match="IPR900003 lies below IPR900002, which SUBFAMILIES_LEFT_OUT leaves out"):
            builder.subfamilies_of(["IPR900001"], entries, tree)
        with pytest.raises(SystemExit, match="is no InterPro entry of 110.0"):
            builder.subfamilies_of(["IPR900001"], {"IPR900001": entry}, {"IPR900001": ["IPR900009"]})

    def test_the_loader_refuses_an_obsolete_accession(self, tmp_path, monkeypatch):
        """T816: an accession the release no longer holds is resolved by the build script, never listed with another status."""
        text = (RESOURCES / tf.TF_DOMAINS_FILE).read_text(encoding="utf-8")
        line = next(line for line in text.splitlines() if line.startswith("IPR013087\t"))
        (tmp_path / tf.TF_DOMAINS_FILE).write_text(text.replace(line, line.replace("\tcurrent\t", "\tdeleted\t")), encoding="utf-8")
        monkeypatch.setattr(tf, "_resource", lambda name: tmp_path / name)
        tf.load_tf_list.cache_clear()
        try:
            with pytest.raises(ValueError, match="IPR013087 has the status 'deleted'"):
                tf.load_tf_list()
        finally:
            tf.load_tf_list.cache_clear()

    def test_each_obsolete_accession_is_resolved_to_a_valid_interpro_110_entry_or_signature(self):
        """T488 (comparison row B26) and T816: the PI's workbook names six accessions InterPro 110.0 no longer holds. The list
        writes each under a valid accession and matches through the entries and signatures the release holds now
        (``match_accessions``): the release's own state of every one, and its parent in InterPro's hierarchy, is the fixture
        ``interpro_110_resolution.tsv`` (the catalogue InterProScan installs and the release's hierarchy file; no network and
        no install here), so a row named by an accession the release does not hold, by the obsolete one or by another
        obsolete one would fail, and so would a subfamily that is not below an entry of its row."""
        resolution = _interpro_110_resolution()
        builder = _builder()
        former = {entry.accession: entry.former_signatures for entry in builder.DELETED_ENTRIES}
        with open(RESOURCES / tf.TF_DOMAINS_FILE, encoding="utf-8", newline="") as handle:
            rows = {row["accession"]: row for row in csv.DictReader(handle, delimiter="\t")}
        resolved = {row["replaces"]: row for row in rows.values() if row["replaces"]}
        assert set(resolved) == set(RESOLVED) == set(former)
        for obsolete, row in resolved.items():
            assert resolution[obsolete]["in_interpro_110"] == "no", f"{obsolete} is in InterPro 110.0: it is not obsolete"
            through = row["match_accessions"].split(";")
            subfamilies = [a for a in row["subfamilies"].split(";") if a]
            assert through[0] == row["accession"] and obsolete not in through and len(set(through)) == len(through), obsolete
            for target in through:
                state = resolution[target]
                assert state["in_interpro_110"] == "yes" and state["database"] and state["type"], f"{obsolete} -> {target}: not in 110.0"
                assert target not in resolved  # an obsolete accession never resolves to another obsolete one
                # an InterPro entry is `IPR` and of the database InterPro; anything else is a member signature of another one
                assert (state["database"] == "InterPro") == target.startswith("IPR"), f"{obsolete} -> {target}"
            valid = resolution[row["accession"]]
            assert (row["db"], row["current_name"], row["entry_type"]) == (valid["database"], valid["description"], valid["type"])
            # the homes of its former signatures are the row's own accession and the others it also matches through ...
            homes = [a for a in through if a not in subfamilies]
            assert set(subfamilies) < set(through) and homes == [row["accession"], *sorted(homes[1:])]
            # ... and each subfamily lies below one of those entries in InterPro's own hierarchy
            for subfamily in subfamilies:
                chain, node = [], subfamily
                while resolution.get(node, {}).get("parent"):
                    node = resolution[node]["parent"]
                    chain.append(node)
                assert set(chain) & set(homes), f"{subfamily} is not below an entry of {row['accession']} ({chain})"
            # no entry of the row has a parent of its own that the row leaves out
            assert all(not resolution[home]["parent"] for home in homes), obsolete
            # the list says it has no successor entry exactly when only member signatures are left
            has_entry = any(t.startswith("IPR") for t in through)
            assert ("no_successor_entry" in row["issues"].split(";")) == (not has_entry), obsolete
            assert row["accession"].startswith("IPR") == has_entry
        # the fixture holds nothing but the obsolete accessions, what their rows match through, and each row of the list that has
        # entries below it with all of those entries (matched or left out)
        children, _ = _hierarchy()
        listed = set(resolved) | {t for row in resolved.values() for t in row["match_accessions"].split(";")}
        for row in rows.values():
            homes = [a for a in row["match_accessions"].split(";") if a not in row["subfamilies"].split(";")]
            below = set().union(*(_below(home, children) for home in homes))
            if below:
                listed |= set(homes) | below
        assert set(resolution) == listed and len(resolution) == 160

    def test_the_valid_accession_is_the_entry_with_the_most_former_signatures(self):
        """T816, the rule of ``build_tf_resources.resolve_obsolete`` on a small catalogue: the entry that integrates the most former
        signatures names the row, the others and an unintegrated signature are matched through, the entries below them are the
        subfamilies; a tie and several unintegrated signatures with no entry stop the build."""
        builder = _builder()
        entry = lambda database="InterPro", integrated=None: {"database": database, "integrated": integrated, "type": "Domain", "description": "x"}  # noqa: E731
        entries = {
            "IPR900001": entry(), "IPR900002": entry(), "IPR900003": entry(), "IPR900004": entry(), "IPR900005": entry(),
            "PF90001": entry("Pfam", "IPR900001"), "PF90002": entry("Pfam", "IPR900001"), "PF90003": entry("Pfam", "IPR900002"),
            "PF90004": entry("Pfam"), "SSF90001": entry("SUPERFAMILY"),
        }  # fmt: skip
        tree = builder.parse_interpro_tree("IPR900001::a::\n--IPR900003::b::\n----IPR900004::c::\nIPR900002::d::\n--IPR900005::e::\nIPR900009::f::\n")
        assert tree == {"IPR900001": ["IPR900003"], "IPR900003": ["IPR900004"], "IPR900002": ["IPR900005"]}
        assert builder.descendants("IPR900001", tree) == ["IPR900003", "IPR900004"] and builder.descendants("IPR900004", tree) == []
        gone = builder.DeletedEntry("IPR800001", "deleted", ("PF90003", "PF90001", "PF90004", "PF90002"), "test")
        found = builder.resolve_obsolete(gone, entries, tree)
        assert (found.obsolete, found.valid, found.also, found.has_entry) == ("IPR800001", "IPR900001", ("IPR900002", "PF90004"), True)
        assert found.subfamilies == ("IPR900003", "IPR900004", "IPR900005")
        assert found.match_accessions == ("IPR900001", "IPR900002", "PF90004", "IPR900003", "IPR900004", "IPR900005")
        alone = builder.resolve_obsolete(builder.DeletedEntry("IPR800002", "deleted", ("SSF90001",), "test"), entries, tree)
        assert (alone.valid, alone.also, alone.subfamilies, alone.has_entry) == ("SSF90001", (), (), False)
        with pytest.raises(SystemExit, match="IPR900001, IPR900002 each integrate 1 of its former signatures"):
            builder.resolve_obsolete(builder.DeletedEntry("IPR800003", "deleted", ("PF90001", "PF90003"), "test"), entries, tree)
        with pytest.raises(SystemExit, match="no entry integrates its former signatures PF90004, SSF90001"):
            builder.resolve_obsolete(builder.DeletedEntry("IPR800004", "deleted", ("PF90004", "SSF90001"), "test"), entries, tree)
        with pytest.raises(SystemExit, match="PF99999, a former signature of IPR800005, is not in InterPro"):
            builder.resolve_obsolete(builder.DeletedEntry("IPR800005", "deleted", ("PF99999",), "test"), entries, tree)
        # a person's decision names the entry where the rule names none (or another); the former signature is still matched through
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(builder, "VALID_ACCESSION_DECISIONS", {"IPR800002": ("IPR900002", "decided"), "IPR800001": ("IPR900001", "what the rule says")})
            decided = builder.resolve_obsolete(builder.DeletedEntry("IPR800002", "deleted", ("SSF90001",), "test"), entries, tree)
            assert (decided.valid, decided.also, decided.subfamilies, decided.has_entry, decided.decided) == ("IPR900002", ("SSF90001",), ("IPR900005",), True, True)
            with pytest.raises(SystemExit, match="the rule names IPR900001 by itself"):
                builder.resolve_obsolete(gone, entries, tree)
            patch.setattr(builder, "VALID_ACCESSION_DECISIONS", {"IPR800002": ("PF90004", "no entry")})
            with pytest.raises(SystemExit, match="names PF90004, which is no InterPro entry"):
                builder.resolve_obsolete(builder.DeletedEntry("IPR800002", "deleted", ("SSF90001",), "test"), entries, tree)
        assert set(builder.VALID_ACCESSION_DECISIONS) == {"IPR012294"} and builder.VALID_ACCESSION_DECISIONS["IPR012294"][0] == "IPR012295"
        # the six of the list follow the rule on the release's own state (the fixture)
        resolution = _interpro_110_resolution()
        catalogue = {a: {"database": r["database"], "integrated": r["integrated_in"] or None} for a, r in resolution.items() if r["in_interpro_110"] == "yes"}
        integrated = {  # InterPro 110.0 entries.json: where each former signature is now (the validation document's table)
            "PF00165": "IPR018060", "PS01124": "IPR018060", "SM00342": "IPR018060", "PS00041": "IPR018062", "PR00032": "IPR020449",
            "PF00325": "IPR012318", "PR00034": "IPR012318", "SM00419": "IPR012318", "PS00042": "IPR018335", "PF02791": "IPR018501",
            "SM00355": "IPR013087", "PS00028": "IPR013087", "PS50157": "IPR013087", "PF00096": "IPR013087", "PF13912": "IPR013087",
            "PF16622": "IPR041697", "PF05764": "IPR046757",
        }  # fmt: skip
        catalogue.update({signature: {"database": "member", "integrated": home} for signature, home in integrated.items()})
        real_tree: dict[str, list[str]] = {}
        for accession, row in resolution.items():
            if row["parent"]:
                real_tree.setdefault(row["parent"], []).append(accession)
        with open(RESOURCES / tf.TF_DOMAINS_FILE, encoding="utf-8", newline="") as handle:
            rows = {row["replaces"]: row for row in csv.DictReader(handle, delimiter="\t") if row["replaces"]}
        for gone in builder.DELETED_ENTRIES:
            found = builder.resolve_obsolete(gone, catalogue, real_tree)
            assert found.valid == RESOLVED[gone.accession] and ";".join(found.match_accessions) == rows[gone.accession]["match_accessions"]
            assert ";".join(found.subfamilies) == rows[gone.accession]["subfamilies"]
            assert set(found.left_out) == LEFT_OUT.get(found.valid, set()) and found.decided == (gone.accession == "IPR012294") and found.has_entry

    def test_the_hierarchy_file_is_pinned_and_a_line_that_is_not_its_format_stops_the_build(self):
        builder = _builder()
        assert set(builder.INTERPRO_TREE_PINS) == {"110.0"}
        with pytest.raises(SystemExit, match="is not the pinned file of InterPro 110.0"):
            builder.read_interpro_tree(b"IPR000008::C2 domain::\n")
        for text in ("-IPR000008::odd dashes::\n", "----IPR000008::deeper than its parent::\n", "PF00001::not an entry::\n"):
            with pytest.raises(SystemExit, match="not a line of InterPro's hierarchy"):
                builder.parse_interpro_tree(text)

    def test_the_validation_document_names_what_each_obsolete_accession_is_resolved_to(self):
        builder = _builder()
        text = (REPO_ROOT / "docs" / "tf_list_validation.md").read_text(encoding="utf-8")
        section = text.split("## Obsolete accessions of the workbook, resolved to InterPro 110.0 (6)", 1)[1].split("\n## ", 1)[0]
        assert "## Accessions InterPro 110.0 no longer holds" not in text and "**No successor entry:**" not in text
        with open(RESOURCES / tf.TF_DOMAINS_FILE, encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle, delimiter="\t"))
        for row in (row for row in rows if row["replaces"]):
            (line,) = [line for line in section.splitlines() if line.startswith(f"| {row['replaces']} |")]
            subfamilies = [a for a in row["subfamilies"].split(";") if a]
            assert f"| {row['accession']} ({row['current_name']}; {row['db']}, {row['entry_type']}) |" in line, row["replaces"]
            assert f"| {len(subfamilies) or '-'} |" in line
            for accession in row["match_accessions"].split(";")[1:]:
                if accession not in subfamilies:
                    assert f"{accession} (" in line, (row["replaces"], accession)
        assert "IPR007087 is obsolete and IPR013087 is valid with the subfamilies" in " ".join(section.split())
        assert "**Named by choice: IPR012294.**" in section and "IPR012295, \"TBP domain superfamily\"" in section and "and it is matched" in section
        # every entry below an entry of the list has one line: matched, or left out with the script's reason
        below = text.split("## Subfamilies: the entries below an entry of the list (105 matched, 17 left out)", 1)[1].split("\n## ", 1)[0]
        assert "**Only transcription factors.**" in below and "never by that entry's parent" in below
        for row in rows:
            for subfamily in filter(None, row["subfamilies"].split(";")):
                (line,) = [line for line in below.splitlines() if line.startswith(f"| {subfamily} |")]
                assert line.endswith(f"| {row['accession']} | matched |") or f"| {row['accession']} | matched; *function not stated*:" in line, subfamily
        for accession, reason in builder.SUBFAMILIES_LEFT_OUT.items():
            (line,) = [line for line in below.splitlines() if line.startswith(f"| {accession} |")]
            assert f"**left out**: {reason}" in line, accession
        assert "| IPR013085 | U1-C, C2H2-type zinc finger | Domain | IPR000690 | PF06220 | IPR013087 | **left out**: splicing" in below
        assert "| IPR060750 | Tri6-like, C2H2 zinc finger domain | Domain | IPR013087 | PF27716 | IPR013087 | matched |" in below
        assert "| IPR013087 (Zinc finger C2H2-type) | dbd | 19 | IPR000690, IPR003604, IPR013085, IPR022755, IPR034731, IPR048414, IPR049009, IPR054177, IPR059042 |" in below

    def test_the_validation_document_names_every_issue(self):
        text = (REPO_ROOT / "docs" / "tf_list_validation.md").read_text(encoding="utf-8")
        with open(RESOURCES / tf.TF_DOMAINS_FILE, encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle, delimiter="\t"))
        for row in rows:
            if row["issues"] or row["tf_role"] == "conditional":
                assert row["accession"] in text, row["accession"]
        # IPR012340 is not in Shelest 2017's Table 1 and is the maintainers' own addition; the six answers are said
        assert "IPR012340" in text and "the maintainers' own addition, kept, source `PI`" in text and "not verified" not in text
        assert "## The six questions and what was decided" in text
        assert "LovE" in text and "Q9Y7D3 (added)" in text  # the known regulator the rule could not source, added
        # the TE families are confirmed, the rule's regulators stay `auto`, the duplicate counts table is dropped
        assert "`curation_status` is `confirmed` on every" in text and "stays as built" in text
        assert "stays `proposed`" not in text and "not decided" not in text and "kept as built" not in text

    def test_families_join_the_two_lists(self):
        families = {family[0].accession: [e.accession for e in family] for family in tf_families(load_tf_list())}
        assert families["IPR001138"] == ["IPR001138", "PF00172"]
        assert families["IPR004827"] == ["IPR004827", "PF00170", "PF07716"]
        # T816: the C2H2 family is named by the valid IPR013087. PF12171 stays a family of its own: the subfamily that integrates it,
        # IPR022755 (double-stranded RNA binding), is left out. PF05920 joins the homeodomain: its entry IPR008422 is a subfamily.
        assert "IPR007087" not in families
        assert families["IPR013087"] == ["IPR013087", "PF00096", "PF12874", "PF13894", "PF13912"] and families["PF12171"] == ["PF12171"]
        assert families["IPR001356"] == ["IPR001356", "PF00046", "PF05920"]
        assert families["IPR018501"] == ["IPR018501", "PF02791"] and families["IPR046757"] == ["IPR046757", "PF05764"]
        assert all(families[a] == [a] for a in ("IPR018060", "IPR012318", "IPR012295"))
        assert sum(len(f) for f in families.values()) == 235
        # T817: the HMG box entry joins the family of the two Pfam rows it integrates (one family, keyed PF00505 until then); the other 18 are families of their own
        assert families["IPR009071"] == ["IPR009071", "PF00505", "PF09011"] and "PF00505" not in families
        assert all(families[a] == [a] for a in REVIEW if a != "IPR009071")
        # 148 families of the workbook (149 until PF05920 joined the homeodomain family), the four signatures of T778 (one each), group A
        # (four InterPro entries with their PANTHER families, four PANTHER families alone), the two superfamilies, the AflR region, the review, the
        # literature check and group D (two InterPro entries with their PANTHER families, one entry alone and the copper-fist superfamily)
        assert len(families) == 148 - 1 + 4 + 8 + 2 + 1 + 19 + 2 + 4 == 187 and all(families[a] == [a] for a in (*SIGNATURES_OF_T778, "IPR036864", "IPR046347"))
        assert all(families[a] == [a] for a in FAMILY_REVIEW)  # the two regulator families of the literature check are families of their own
        assert families["IPR051059"] == ["IPR051059", "PTHR40626"] and families["IPR039355"] == ["IPR039355", "PTHR10071"]
        assert all(families[a] == [a] for a in ("PTHR37012", "PTHR40618", "PTHR37540", "PTHR23235"))
        assert families["IPR050815"] == ["IPR050815", "PTHR47338"] and families["IPR000837"] == ["IPR000837", "PTHR23351"]
        assert families["IPR002112"] == ["IPR002112"] and families["IPR036395"] == ["IPR036395"]

    def test_the_transposable_element_families_come_from_the_recorded_query(self):
        with open(RESOURCES / tf.TE_DOMAINS_FILE, encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle, delimiter="\t"))
        assert len(rows) == len(load_te_domains()) == 147
        # decision 48 (T401): decision 42's "stays as the query built it" stands for the PI's confirmation
        assert all(re.fullmatch(r"PF\d{5}", row["accession"]) and row["curation_status"] == "confirmed" for row in rows)
        assert all(re.search(r"transpos|integrase|reverse transcriptase", row["description"] + " " + row["pfam_id"], re.I) for row in rows)
        assert not any(re.search(r"telomerase|conjugative", row["description"], re.I) for row in rows)
        assert "PF03221" in load_te_domains()  # Tc5 transposase DNA-binding domain

    def test_the_known_regulators_are_pinned_and_cited(self):
        with open(RESOURCES / known.REGULATORS_FILE, encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle, delimiter="\t"))
        assert tuple(rows[0]) == known.KNOWN_REGULATOR_COLUMNS
        included = [row for row in rows if row["selection"] == "included"]
        assert len(included) == len(known.load_known_regulators()) == 60  # 59 by the rule, LovE added by a decision
        for row in included:
            assert re.fullmatch(r"[0-9a-f]{64}", row["seq_key"]) and row["citation"].startswith("PMID:"), row["uniprot_acc"]
            assert row["entry_version"].isdigit() and row["sequence_version"].isdigit()
        seeds = {row["seed"] for row in included}
        assert seeds == {"AflR", "AflS/AflJ", "GliZ", "LovE", "Tri6", "Tri10", "Fum21", "LaeA", "VeA", "VelB", "CreA", "PacC", "AreA"}
        # LovE: no entry carries experimental FUNCTION evidence, so the rule keeps none; a decision adds Q9Y7D3 with a citation
        (love,) = [row for row in included if row["seed"] == "LovE"]
        assert love["uniprot_acc"] == "Q9Y7D3" and love["organism"] == "Aspergillus terreus" and love["curation_status"] == "confirmed"
        assert love["citation"] == "PMID:10334994;PMID:19781329" and "board decision 42" in love["reason"]
        assert (love["entry_version"], love["sequence_version"], love["length"]) == ("78", "1", "503")
        assert next(row for row in rows if row["uniprot_acc"] == "Q0C8L8")["selection"] == "excluded"  # the other Swiss-Prot entry
        # the rule's own rows are `reviewed` (the table was read seed by seed); only LovE's row, added by a decision, is confirmed
        assert {row["curation_status"] for row in rows if row is not love} == {"reviewed"}
        assert sum(row["curation_status"] == "reviewed" for row in included) == 59
        gliz = next(row for row in included if row["seed"] == "GliZ")
        assert gliz["uniprot_acc"] == "Q4WMK0" and gliz["seq_key"] == _key("AFUA_6G09630")  # Af293's own GliZ
        # an esterase also named aflJ is not the coactivator
        assert next(row for row in rows if row["uniprot_acc"] == "Q6UEG5")["selection"] == "excluded"

    def test_the_thresholds_are_fixed_defaults(self):
        assert TOOL_DEFAULTS["bgc_annotate"] == {
            "tf_known_ortholog_min_identity": 0.40,
            "tf_known_ortholog_min_coverage": 0.60,
            "starship_min_domain_coverage": 0.5,  # T621
            "tf_superfamily_only_counts_as_dbd": True,  # T484
            "integrity_min_model_coverage": 0.70,  # T277
            "ref_hit_e1_min_identity": 0.50,  # T270
            "ref_hit_e1_min_coverage": 0.80,
            "ref_hit_e3_min_identity": 0.30,
            "ref_hit_e1_claim_categories": ["activity", "activity_hedged", "pathway_membership", "phenotype"],  # T468 (decision 61), T526: no localisation, no other
            "ref_hit_activity_claim_categories": ["activity"],
            "ref_hit_activity_methods": {"MIBiG": ["Activity assay", "Heterologous expression"]},
            "ref_hit_ec_own_evidence_transfers": False,  # T526
            "ec_ref_require_shown_activity": False,  # T526 (decision 61)
            "tcdb_family_min_identity": 0.20,  # T274, calibrated by T538
            "tcdb_family_min_q_coverage": 0.40,  # T538
            "tcdb_family_min_t_coverage": 0.40,  # T485
            "tcdb_family_coverage_waiver": True,  # T539 (resources/tcdb/transport_call_calibration.json)
            "tcdb_family_coverage_waiver_min_identity": 0.30,  # T539
            "tcdb_subfamily_min_identity": 0.40,
            "tcdb_subfamily_min_coverage": 0.70,
            "tcdb_substrate_min_identity": 0.60,
            "tcdb_substrate_min_coverage": 0.80,
            "p450_reference_min_identity": 0.70,  # T278
            "p450_reference_min_coverage": 0.80,
            "p450_project_group_identities": [0.40, 0.55],
            "p450_project_group_min_coverage": 0.80,
            "eggnog_seed_identity_edges": [0.30, 0.50, 0.70, 0.90, 0.99],  # T487
            "hitec_min_probability": 0.4,  # T471, decision 58
            "contp_max_distance": 0.55,  # T540 (the user's answers of 2026-10-29), provisional until T282 / T538
            "contp_substrate_min_probability": 0.034,  # T540: upstream's multi-label threshold
            "phibase": TOOL_DEFAULTS["bgc_annotate"]["phibase"],  # T679, T688: the measured floors, pinned against their record by tests/test_virulence_calibration.py
            "ko_support_min_score_ratio": 0.5,  # T493, decisions 58 and 59
            "ec_consensus_min_families": 2,
            "ec_consensus_min_depth": 3,
            "ec_consensus_block_on_degraded": True,
            "ec_ml_min_probability": 0.4,
            "ec_ref_min_coverage": 0.80,
            "ec_depth_default_relation": "R4",
            "ec_depth_by_relation": {
                "R0": [[0.98, 4]],
                "R1": [[0.80, 4], [0.60, 3]],
                "R2": [[0.70, 4], [0.50, 3], [0.40, 2]],
                "R3": [[0.70, 4], [0.50, 3], [0.40, 2]],
                "R4": [[0.60, 3], [0.40, 2]],
            },
            "product_ref_min_identity_by_relation": {"R0": 0.80, "R1": 0.80, "R2": 0.70, "R3": 0.70, "not_assessed": 0.80},  # T476 (policy P18)
            "product_ref_min_coverage": 0.80,
            "product_own_record_min_identity": 0.98,
            "product_own_record_min_coverage": 0.95,
            "product_family_min_coverage": 0.60,
            "product_enzyme_max_ecs": 2,
            "product_max_inferences": 4,
            "syntenic_min_pair_identity": 0.3,
            "characterized_min_identity": 0.95,
            "characterized_min_coverage": 0.8,
            "characterized_relations": ["R0", "R1", "R2"],
            "taxon_own_record_min_identity": 0.98,  # T437 (the taxon relation of a reference hit)
            "taxon_own_record_min_coverage": 0.95,
            "reference_non_independent_relations": ["R0", "R1", "R2"],
            # T479 (decisions 56 and 58): the rule that lets a MIBiG KnownClusterBlast hit name its BGC (consolidation.mibig_label)
            "mibig_label_min_ref_genes": 3,
            "mibig_label_require_core_match": True,
            "mibig_label_min_query_coverage": 0.20,
            "mibig_label_query_coverage_basis": "core",  # T503 (decision 61)
            "mibig_label_min_similarity_one_to_one": 0.50,
            "mibig_entry_min_identity": 0.30,  # T480 (annotation pack, decision 58)
            "mibig_entry_min_matched_genes": 2,  # T523 (decision 61)
            "mibig_entry_min_query_coverage": 0.25,
            "mibig_entry_query_coverage_basis": "core",
            "funbgcs_entry_min_identity": 0.30,  # T598 (curated pack 2026-10-30, decision 68): the FunBGCs side of the same rule
            "funbgcs_entry_min_matched_genes": 2,
            "funbgcs_entry_min_query_coverage": 0.25,
            "funbgcs_entry_query_coverage_basis": "core",
            "curated_collinearity_min_pairs": 3,  # T599
            "deeptmhmm2_min_engine_memory_mb": 15360,  # T482 (annotation pack, decision 58), doubled by T760
            "signalp6_mode": "fast",  # T482
            "go_bulk_transfer_max_terms": 50,  # T483 (annotation pack, decision 58)
            "go_enrichment": {"alpha": 0.05, "min_genes_genome": 3, "min_genes_sequence": 2, "slim_subset": "goslim_yeast", "lowest_listed": 6},  # T792
            "localization_partial_min_fraction": 0.5,  # T481 (annotation pack, decision 58)
            "gpi_proxy_min_ppv": 0.80,  # T481
            # T279: the decision cards' switches, at the spec's behaviour until a card is decided
            "reconcile_merops_min_unit_coverage": 0.5,  # T340, decision 42
            "reconcile_class_from_capped_rows": False,  # T477 (annotation pack, decision 58)
            "reconcile_p7_family_level": True,  # T342, decision 42
            "reconcile_p7_require_tm_source": True,  # T485
            "reconcile_transport_requires_tcdb_and_tm": True,  # T522 (decision 61)
            "reconcile_ignored_reference_databases": [],
            "reconcile_ignored_annotators": [],
            "reconcile_ignored_interproscan_members": [],
        }
        assert "bgc_annotate" in FIXED_SECTIONS
        assert tf.ortholog_thresholds() == {"min_identity": 0.4, "min_coverage": 0.6}


# --------------------------------------------------------------------------------------------------------------------
# The rows


class TestTheRows:
    def test_gliz_is_a_tf_with_its_zn2cys6_subtype_and_its_known_ortholog(self, annotated):
        sample, report = annotated
        rows = {r["feature_type"]: r for r in _rows(sample, "AFUA_6G09630")}
        assert set(rows) == {"tf_dbd_family", "tf_candidate", "tf_subtype", "tf_known_ortholog"}
        family = rows["tf_dbd_family"]
        assert family["feature_id"] == "IPR001138" and family["level_hint"] == "E3" and family["method"] == FAMILY_METHOD
        assert family["tool"] == "funsuite" and family["evidence_class"] == "rule_based_inference"
        assert [e["accession"] for e in family["qualifiers"]["list_entries"]] == ["IPR001138", "PF00172"]
        assert {e["list"] for e in family["qualifiers"]["list_entries"]} == {"Shelest2017", "MycoCosm"}
        assert "Pfam:PF00172" in family["qualifiers"]["member_signatures"]
        candidate = rows["tf_candidate"]
        assert candidate["feature_id"] == "tf" and candidate["level_hint"] == "E3" and candidate["method"] == CANDIDATE_METHOD
        assert candidate["qualifiers"]["dbd_families"] == ["IPR001138"]
        subtype = rows["tf_subtype"]
        assert subtype["feature_id"] == "Zn2Cys6:N-terminal:no_fungal_specific_domain" and subtype["method"] == SUBTYPE_METHOD
        spacing = subtype["qualifiers"]["cysteine_spacing"]
        assert spacing["canonical"] is True and spacing["motifs"][0]["motif"] == "CDACHRSKTRCSGGNPCTRCHEYMSPC"
        assert (spacing["motifs"][0]["start"], spacing["motifs"][0]["end"]) == (47, 73)
        assert _proteins()["AFUA_6G09630"][46:73] == spacing["motifs"][0]["motif"]  # 1-based inclusive on the protein
        ortholog = rows["tf_known_ortholog"]
        assert ortholog["feature_id"] == "UniProt:Q4WMK0" and ortholog["level_hint"] == "E3"
        assert ortholog["tool"] == "DIAMOND" and ortholog["method"] == "upstream:diamond@2.2.8"
        assert float(ortholog["identity"]) == 1.0 and float(ortholog["q_coverage"]) == float(ortholog["t_coverage"]) == 1.0
        assert ortholog["evidence_class"] == "sequence_similarity" and ortholog["db_name"] == known.DATABASE_NAME
        assert ortholog["qualifiers"]["seed"] == "GliZ" and ortholog["qualifiers"]["citation"].startswith("PMID:")

    def test_zn2cys6_with_a_fungal_specific_domain_and_one_whose_spacing_is_not_canonical(self, annotated):
        sample, _ = annotated
        (with_fsd,) = _rows(sample, "AFUA_6G07230", "tf_subtype")
        assert with_fsd["feature_id"] == "Zn2Cys6:N-terminal:fungal_specific_domain"
        assert [d["signature"] for d in with_fsd["qualifiers"]["fungal_specific_domain"]] == ["Pfam:PF04082"]
        (odd,) = _rows(sample, "AFUA_6G03430", "tf_subtype")
        assert odd["qualifiers"]["cysteine_spacing"] == {"pattern": tf.ZN2CYS6_SPACING_TEXT, "canonical": False, "motifs": []}
        assert "not canonical" in odd["feature_label"]
        # IPR001138 through CDD and PROSITE only: the Shelest entry matches, the MycoCosm Pfam family does not
        (family,) = _rows(sample, "AFUA_6G03430", "tf_dbd_family")
        assert [e["accession"] for e in family["qualifiers"]["list_entries"]] == ["IPR001138"]
        assert not any(s.startswith("Pfam:") for s in family["qualifiers"]["member_signatures"])

    def test_one_family_from_both_lists_is_one_row(self, annotated):
        sample, _ = annotated
        (family,) = _rows(sample, "AFUA_6G12150", "tf_dbd_family")
        assert family["feature_id"] == "IPR004827"
        assert [e["accession"] for e in family["qualifiers"]["list_entries"]] == ["IPR004827", "PF00170"]

    def test_a_family_takes_its_strongest_role(self, annotated):
        sample, _ = annotated
        (family,) = _rows(sample, "AFUA_6G05070", "tf_dbd_family")
        roles = {e["accession"]: e["tf_role"] for e in family["qualifiers"]["list_entries"]}
        assert roles == {"IPR013087": "dbd", "PF12874": "conditional"}
        assert family["qualifiers"]["tf_role"] == "dbd" and family["level_hint"] == "E3"
        # T816: the family is named by the valid accession and its release name; the entry says which workbook accession it stands for
        assert (family["feature_id"], family["feature_label"]) == ("IPR013087", "Zinc finger C2H2-type")
        entry = next(e for e in family["qualifiers"]["list_entries"] if e["accession"] == "IPR013087")
        assert entry["replaces"] == "IPR007087" and entry["name"] == "Zinc finger, C2H2-type" and "status" not in entry
        assert all("replaces" not in e for e in family["qualifiers"]["list_entries"] if e["accession"] != "IPR013087")

    def test_a_fungal_specific_domain_alone_is_a_dbd_entry_of_the_list(self, annotated):
        sample, _ = annotated
        assert [r["feature_id"] for r in _rows(sample, "AFUA_6G00400", "tf_candidate")] == ["tf"]
        assert not _rows(sample, "AFUA_6G00400", "tf_subtype")

    def test_conditional_entries_alone_are_no_tf_call(self, annotated):
        sample, _ = annotated
        (candidate,) = _rows(sample, "AFUA_6G08450", "tf_candidate")
        assert candidate["feature_id"] == "conditional_only" and candidate["level_hint"] == "E4"
        (family,) = _rows(sample, "AFUA_6G08450", "tf_dbd_family")
        assert family["feature_id"] == "PF14608" and family["level_hint"] == "E4"

    def test_a_te_confusable_dbd_with_a_transposon_domain_does_not_count(self, annotated):
        sample, _ = annotated
        (candidate,) = _rows(sample, "AFUA_6G09940", "tf_candidate")
        assert candidate["feature_id"] == "conditional_only"
        assert candidate["qualifiers"]["discounted_dbd_families"] == ["IPR007889"]
        assert candidate["qualifiers"]["te_domains"] == ["Pfam:PF03221"]
        family = next(r for r in _rows(sample, "AFUA_6G09940", "tf_dbd_family") if r["feature_id"] == "IPR007889")
        assert family["level_hint"] == "E4" and "discounted" in family["qualifiers"]

    def test_the_same_dbd_without_the_transposon_domain_counts(self, tmp_path, fixture_search):
        data = _json()
        for result in data["results"]:
            result["matches"] = [m for m in result["matches"] if m["signature"]["accession"] != "PF03221"]
        sample = _tree(tmp_path)
        _run(sample, fake=_fake(data))
        (candidate,) = _rows(sample, "AFUA_6G09940", "tf_candidate")
        assert candidate["feature_id"] == "tf" and "discounted_dbd_families" not in candidate["qualifiers"]

    def test_a_protein_with_no_match_has_no_row_and_was_searched(self, annotated):
        sample, report = annotated
        assert not _rows(sample, "AFUA_6G09530")
        runs = {run.tool: run for run in report.tool_runs if run.annotator == ANNOTATOR}
        assert runs["funsuite"].keys_searched == 9 and runs["funsuite"].keys_with_rows == 8
        assert runs["DIAMOND"].keys_with_rows == 1 and runs["DIAMOND"].status == "done"

    def test_hits_under_the_thresholds_give_no_row(self, annotated):
        sample, _ = annotated
        table = (FIXTURE / "diamond_known_regulators.tsv").read_text(encoding="utf-8")
        assert "Q01981" in table and "W7LKW1" in table  # CreA over 31 residues, Fum21 at 35 % identity
        assert [r["locus_tag"] for r in _table(sample) if r["feature_type"] == "tf_known_ortholog"] == ["AFUA_6G09630"]

    @pytest.mark.parametrize(
        ("pident", "qspan", "sspan", "row"),
        [
            (40.0, (1, 60), (1, 60), True),  # identity 0.40, both coverages 0.60: at the thresholds
            (39.9, (1, 100), (1, 100), False),  # identity under 0.40
            (90.0, (1, 59), (1, 100), False),  # query coverage under 0.60
            (90.0, (1, 100), (42, 100), False),  # target coverage 0.59
        ],
    )
    def test_the_known_ortholog_thresholds(self, pident, qspan, sspan, row):
        regulators = known.regulators_by_accession()
        hit = {
            "qseqid": "k" * 64, "sseqid": "Q4WMK0", "pident": pident, "length": 60, "qlen": 100, "slen": 100,
            "qstart": qspan[0], "qend": qspan[1], "sstart": sspan[0], "send": sspan[1], "evalue": 1e-20, "bitscore": 80.0,
        }
        rows = tf.ortholog_rows([hit], regulators, "2.2.8", "x" * 16, tf.ortholog_thresholds())
        assert bool(rows) is row

    def test_the_best_entry_of_a_seed_is_one_row_and_the_others_are_listed(self):
        regulators = known.regulators_by_accession()
        laea = [r.accession for r in regulators.values() if r.seed == "LaeA"][:3]
        base = {"qseqid": "k" * 64, "pident": 50.0, "length": 300, "qlen": 300, "slen": 300, "qstart": 1, "qend": 300,
                "sstart": 1, "send": 300, "evalue": 1e-50}
        hits = [{**base, "sseqid": acc, "bitscore": score} for acc, score in zip(laea, (100.0, 300.0, 200.0), strict=True)]
        (row,) = tf.ortholog_rows(hits, regulators, "2.2.8", "x" * 16, tf.ortholog_thresholds())["k" * 64]
        assert row["feature_id"] == f"UniProt:{laea[1]}" and row["score"] == 300.0
        assert [e["uniprot_acc"] for e in row["qualifiers"]["other_entries"]] == [laea[2], laea[0]]
        with pytest.raises(ValueError, match="not a known regulator"):
            tf.ortholog_rows([{**base, "sseqid": "P99999", "bitscore": 1.0}], regulators, "2.2.8", "x" * 16, tf.ortholog_thresholds())

    def test_bacterial_type_dbds_are_flagged_for_review(self):
        entries = {e.accession: e for e in load_tf_list()}
        families = tf_families(load_tf_list())
        hits = tf._ProteinHits(length=300, entries={list(entries).index("IPR000835"): [tf._Location("Pfam", "PF01047", "IPR000835", 10, 70, 1e-10)]})
        rows = tf.rule_rows(hits, "M" * 300, load_tf_list(), families)
        family = next(r for r in rows if r["feature_type"] == "tf_dbd_family")
        assert family["qualifiers"]["review"] == tf.BACTERIAL_REVIEW
        candidate = next(r for r in rows if r["feature_type"] == "tf_candidate")
        assert candidate["feature_id"] == "tf" and candidate["qualifiers"]["bacterial_type_families"] == ["IPR000835"]

    def test_a_coregulator_without_dbd(self):
        entries = list(load_tf_list())
        position = next(i for i, e in enumerate(entries) if e.accession == "PF00176")
        hits = tf._ProteinHits(length=900, entries={position: [tf._Location("Pfam", "PF00176", "IPR000330", 100, 400, None)]})
        rows = tf.rule_rows(hits, "M" * 900, entries, tf_families(entries))
        candidate = next(r for r in rows if r["feature_type"] == "tf_candidate")
        assert candidate["feature_id"] == "tf_coregulator" and candidate["level_hint"] == "E4"

    def test_a_c_terminal_zn2cys6_domain(self):
        entries = list(load_tf_list())
        position = next(i for i, e in enumerate(entries) if e.accession == "PF00172")
        motif = "CDACHRSKTRCSGGNPCTRCHEYMSPC"
        sequence = "A" * 400 + motif + "A" * 20
        hits = tf._ProteinHits(length=len(sequence), entries={position: [tf._Location("Pfam", "PF00172", "IPR001138", 398, 430, None)]})
        subtype = next(r for r in tf.rule_rows(hits, sequence, entries, tf_families(entries)) if r["feature_type"] == "tf_subtype")
        assert subtype["feature_id"] == "Zn2Cys6:C-terminal:no_fungal_specific_domain"
        assert subtype["qualifiers"]["cysteine_spacing"]["motifs"] == [{"motif": motif, "start": 401, "end": 427}]


# --------------------------------------------------------------------------------------------------------------------
# T484 (annotation pack of 2026-10-28, decision 58 U7; comparison rows B23, B24, B27): what a TF call rests on


def _hits_for(*accessions: str, length: int = 400, te: bool = False) -> tf._ProteinHits:
    """The matches of a synthetic protein: each accession of the list at its own span (Pfam signatures for Pfam entries, the
    entry itself for an InterPro one), the list's positions as ``read_run`` would give them."""
    entries = list(load_tf_list())
    hits = tf._ProteinHits(length=length)
    for i, accession in enumerate(accessions):
        position = next(n for n, entry in enumerate(entries) if entry.accession == accession)
        library = "Pfam" if accession.startswith("PF") else "CDD"
        hits.entries[position] = [tf._Location(library, accession, accession if accession.startswith("IPR") else None, 10 + 60 * i, 60 + 60 * i, None)]
    if te:
        hits.te.append(tf._Location("Pfam", "PF03221", None, 300, 380, None))
    return hits


def _candidate(*accessions: str, switch: bool | None = None, **kwargs: Any) -> dict[str, Any]:
    entries = list(load_tf_list())
    rows = tf.rule_rows(_hits_for(*accessions, **kwargs), "A" * 400, entries, tf_families(entries), switch)
    (candidate,) = [row for row in rows if row["feature_type"] == "tf_candidate"]
    return candidate


class TestWhatATfCallRestsOn:
    def test_the_list_knows_the_type_of_each_interpro_entry(self):
        entries = {entry.accession: entry for entry in load_tf_list()}
        superfamilies = sorted(
            entry.accession for entry in entries.values() if entry.tf_role == "dbd" and entry.entry_type == tf.HOMOLOGOUS_SUPERFAMILY
        )
        assert superfamilies == sorted(
            ["IPR008917", "IPR008967", "IPR010919", "IPR016032", "IPR025659", "IPR036864", "IPR046347", *REVIEW_SUPERFAMILIES, *GROUP_D_SUPERFAMILY]
        )
        assert entries["IPR001138"].entry_type == "Domain" and entries["PF00172"].entry_type == "Domain"
        assert tf.TF_SPECIFIC_NON_DBD in entries["PF04082"].flags and tf.TF_SPECIFIC_NON_DBD in entries["PF11951"].flags
        # the two fungal-specific TF domains of Pfam and, since T779, the CDD middle homology region and the PANTHER family
        assert [e.accession for e in entries.values() if tf.TF_SPECIFIC_NON_DBD in e.flags] == [
            "PF04082", "PF11951", *SIGNATURES_OF_T778[2:], *GROUP_A, *AFLR, *REVIEW_FAMILIES, *FAMILY_REVIEW, *GROUP_D_FAMILIES
        ]

    @pytest.mark.parametrize("fungal_specific", ["PF04082", "PF11951"])
    def test_a_fungal_specific_tf_domain_alone_is_a_tf_call_without_a_dna_binding_domain(self, fungal_specific):
        candidate = _candidate(fungal_specific)
        # the call is what it was: tf at E3 (decision 58 U7: D3 not done)
        assert candidate["feature_id"] == "tf" and candidate["level_hint"] == "E3"
        assert candidate["qualifiers"]["tf_basis"] == "tf_specific_non_dbd" and candidate["qualifiers"]["dbd_detected"] is False
        assert candidate["qualifiers"]["dbd_families"] == [fungal_specific] and "zn2cys6_only_dbd" not in candidate["qualifiers"]

    def test_both_fungal_specific_domains_together_are_still_without_a_dna_binding_domain(self):
        candidate = _candidate("PF04082", "PF11951")
        assert candidate["qualifiers"]["tf_basis"] == "tf_specific_non_dbd" and candidate["qualifiers"]["dbd_detected"] is False

    def test_a_dna_binding_domain_beside_the_fungal_specific_domain_is_a_dbd_basis(self):
        candidate = _candidate("IPR001138", "PF04082")
        assert candidate["qualifiers"]["tf_basis"] == "dbd" and candidate["qualifiers"]["dbd_detected"] is True
        assert candidate["qualifiers"]["zn2cys6_only_dbd"] is True  # the MHR is not a DNA-binding domain: Zn2Cys6 is the only one

    def test_zn2cys6_only_dbd_is_false_beside_another_dna_binding_family(self):
        assert _candidate("IPR001138")["qualifiers"]["zn2cys6_only_dbd"] is True
        assert _candidate("PF00172")["qualifiers"]["zn2cys6_only_dbd"] is True
        assert _candidate("IPR001138", "IPR004827")["qualifiers"]["zn2cys6_only_dbd"] is False  # a bZIP beside it
        assert _candidate("IPR004827")["qualifiers"]["zn2cys6_only_dbd"] is False

    def test_the_other_classes_say_so_and_have_no_dna_binding_domain(self):
        coregulator = _candidate("PF00176")
        assert coregulator["feature_id"] == "tf_coregulator"
        assert (coregulator["qualifiers"]["tf_basis"], coregulator["qualifiers"]["dbd_detected"]) == ("coregulator", False)
        conditional = _candidate("PF12874")
        assert conditional["feature_id"] == "conditional_only"
        assert (conditional["qualifiers"]["tf_basis"], conditional["qualifiers"]["dbd_detected"]) == ("conditional", False)

    def test_a_discounted_dbd_is_no_detected_dbd(self):
        candidate = _candidate("IPR007889", te=True)  # a te_confusable Psq domain beside a transposon domain
        assert candidate["feature_id"] == "conditional_only"
        assert (candidate["qualifiers"]["tf_basis"], candidate["qualifiers"]["dbd_detected"]) == ("conditional", False)

    def test_the_candidate_class_and_level_still_follow_the_roles_of_the_list(self):
        """The basis is evidence about the call: the class and level are the roles' (E3 for tf, E4 for the others)."""
        for accessions in (("PF04082",), ("IPR001138", "PF04082"), ("PF00176",), ("PF12874",), ("IPR008967",), ("IPR004827",)):
            candidate = _candidate(*accessions)
            assert candidate["feature_id"] in ("tf", "tf_coregulator", "conditional_only")
            assert candidate["level_hint"] == ("E3" if candidate["feature_id"] == "tf" else "E4")

    def test_the_real_fixture_proteins(self, annotated):
        sample, _ = annotated
        (mhr_only,) = _rows(sample, "AFUA_6G00400", "tf_candidate")  # PF11951 alone
        assert mhr_only["feature_id"] == "tf" and mhr_only["qualifiers"]["tf_basis"] == "tf_specific_non_dbd"
        assert mhr_only["qualifiers"]["dbd_detected"] is False
        (zn2cys6,) = _rows(sample, "AFUA_6G09630", "tf_candidate")  # GliZ
        assert zn2cys6["qualifiers"]["tf_basis"] == "dbd" and zn2cys6["qualifiers"]["zn2cys6_only_dbd"] is True
        (with_mhr,) = _rows(sample, "AFUA_6G07230", "tf_candidate")
        assert with_mhr["qualifiers"]["tf_basis"] == "dbd" and with_mhr["qualifiers"]["zn2cys6_only_dbd"] is True
        (bzip,) = _rows(sample, "AFUA_6G12150", "tf_candidate")
        assert bzip["qualifiers"]["tf_basis"] == "dbd" and bzip["qualifiers"]["zn2cys6_only_dbd"] is False
        # the Zn2Cys6 protein whose six cysteines are not at the canonical spacing is a Zn2Cys6-only call all the same
        (odd,) = _rows(sample, "AFUA_6G03430", "tf_candidate")
        assert odd["qualifiers"]["zn2cys6_only_dbd"] is True
        (conditional,) = _rows(sample, "AFUA_6G08450", "tf_candidate")
        assert conditional["qualifiers"]["tf_basis"] == "conditional"

    def test_the_summary_lists_the_genes_of_each_basis_and_the_switch(self, annotated):
        _, report = annotated
        summary = _summary(report)
        assert summary["superfamily_only_counts_as_dbd"] is True
        assert summary["tf_basis"]["tf_specific_non_dbd"] == ["AFUA_6G00400"]
        assert sum(len(genes) for genes in summary["tf_basis"].values()) == summary["candidates"]["tf"]


class TestTheSuperfamilySwitch:
    """B24: a DNA-binding family whose list entries are all homologous superfamilies counts alone (the switch is True, today's
    behaviour, decision 42) or only beside another DNA-binding family (False). The PI decides, so the default stays True."""

    def test_the_default_is_todays_behaviour(self):
        assert TOOL_DEFAULTS["bgc_annotate"]["tf_superfamily_only_counts_as_dbd"] is True
        assert tf.superfamily_counts_as_dbd() is True

    @pytest.mark.parametrize("superfamily", ["IPR008967", "IPR025659", "IPR008917", "IPR010919", "IPR016032", "IPR036864", "IPR046347"])
    def test_with_the_switch_on_a_superfamily_alone_is_a_tf_call(self, superfamily):
        candidate = _candidate(superfamily, switch=True)
        assert candidate["feature_id"] == "tf" and candidate["level_hint"] == "E3"
        assert candidate["qualifiers"]["tf_basis"] == "homologous_superfamily" and candidate["qualifiers"]["dbd_detected"] is True
        assert candidate["qualifiers"]["homologous_superfamily_families"] == [superfamily]
        assert "held_back_dbd_families" not in candidate["qualifiers"]

    @pytest.mark.parametrize("superfamily", ["IPR008967", "IPR025659", "IPR036864", "IPR046347"])
    def test_with_the_switch_off_a_superfamily_alone_is_held_back_to_a_conditional_family(self, superfamily):
        entries = list(load_tf_list())
        rows = tf.rule_rows(_hits_for(superfamily), "A" * 400, entries, tf_families(entries), False)
        candidate = next(r for r in rows if r["feature_type"] == "tf_candidate")
        assert candidate["feature_id"] == "conditional_only" and candidate["level_hint"] == "E4"
        assert candidate["qualifiers"]["held_back_dbd_families"] == [superfamily]
        assert candidate["qualifiers"]["conditional_families"] == [superfamily] and candidate["qualifiers"]["dbd_families"] == []
        assert (candidate["qualifiers"]["tf_basis"], candidate["qualifiers"]["dbd_detected"]) == ("conditional", False)
        family = next(r for r in rows if r["feature_type"] == "tf_dbd_family")
        assert family["level_hint"] == "E4" and family["qualifiers"]["held_back"] == tf.SUPERFAMILY_HELD_BACK
        assert family["qualifiers"]["homologous_superfamily_only"] is True

    def test_with_the_switch_off_it_counts_beside_another_dna_binding_family(self):
        candidate = _candidate("IPR008967", "IPR001138", switch=False)
        assert candidate["feature_id"] == "tf" and candidate["qualifiers"]["dbd_families"] == ["IPR001138", "IPR008967"]
        assert "held_back_dbd_families" not in candidate["qualifiers"]
        # two superfamilies are each beside another DNA-binding family
        assert _candidate("IPR008967", "IPR025659", switch=False)["feature_id"] == "tf"

    def test_with_the_switch_off_only_a_superfamily_only_family_is_held_back(self):
        # the Zn2Cys6 domain and the fungal-specific domains are domains, not superfamilies: they count alone, switch off too
        assert _candidate("IPR001138", switch=False)["feature_id"] == "tf"
        assert _candidate("PF04082", switch=False)["feature_id"] == "tf"
        # the list gives a fungal-specific domain the role dbd, so it is "another DNA-binding family" of a superfamily; the basis
        # then says what the DNA-binding evidence is (the superfamily), not the MHR
        beside_mhr = _candidate("IPR008967", "PF04082", switch=False)
        assert beside_mhr["feature_id"] == "tf" and beside_mhr["qualifiers"]["tf_basis"] == "homologous_superfamily"

    def test_the_switch_is_part_of_the_cache_key(self, tmp_path, fixture_search, monkeypatch):
        sample = _tree(tmp_path)
        first = _run(sample).metadata["cache"][ANNOTATOR]["cache_key"]
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "tf_superfamily_only_counts_as_dbd", False)
        second = _run(sample).metadata["cache"][ANNOTATOR]["cache_key"]
        assert first != second


# --------------------------------------------------------------------------------------------------------------------
# Card T779 (the user, 2026-11-11): the CDD and PANTHER transcription-factor signatures join the list

SIGNATURES = FIXTURE / "signatures"
#: The list's entries after the workbook, in order (card T779): the four signatures of T778's question 4, then the user's picks of
#: the mined candidates (2026-11-11): group A, whole-protein TF families, and group B, DNA-binding homologous superfamilies.
SIGNATURES_OF_T778 = ("cd14688", "cd14686", "cd12148", "PTHR47785")
GROUP_A = (
    "IPR051059", "PTHR40626", "IPR040167", "PTHR11037", "IPR039355", "PTHR10071",
    "IPR050987", "PTHR46910", "PTHR37012", "PTHR40618", "PTHR37540", "PTHR23235",
)  # fmt: skip
GROUP_B = ("IPR036864", "IPR046347")
AFLR = ("IPR013700",)  # the AflR region (the Pfam family PF08493 is integrated in it and has no row), the user's decision of the same day
#: Card T817 (the user, 2026-11-20, "add them to the list"): the domains the review suggested. DNA-binding domain entries (no flag), family entries and
#: regulatory regions (tf_specific_non_dbd), DNA-binding homologous superfamilies (superfamily_suspected). The MADS-box superfamily IPR036879 is not among them.
#: Two whole-protein regulator families added after a check of the literature (references in each row's rationale): the Upc2/Ecm22 sterol regulatory family and the secondary-metabolite biosynthesis regulator family.
FAMILY_REVIEW = ("IPR053157", "IPR052635")
REVIEW_DOMAINS = ("IPR009071", "IPR037525", "IPR057962")
REVIEW_FAMILIES = ("IPR021740", "IPR018608", "IPR014842", "IPR007147", "IPR052973", "IPR060413", "IPR053175", "IPR053261", "PTHR45093")
REVIEW_SUPERFAMILIES = ("IPR036887", "IPR013088", "IPR036910", "IPR036638", "IPR036236", "IPR037141", "IPR038491")
REVIEW = (*REVIEW_DOMAINS, *REVIEW_FAMILIES, *REVIEW_SUPERFAMILIES)
#: Group D (2026-12-08): the nine mined candidates that were deferred because they moved no gene of the batch, decided on what they are. Three whole-protein
#: families with their PANTHER member families (the treatment of group A; IPR002112's PRINTS member is carried by the entry) and the copper-fist DNA-binding
#: superfamily (the treatment of group B; its two members are carried by the entry).
GROUP_D_FAMILIES = ("IPR050815", "PTHR47338", "IPR000837", "PTHR23351", "IPR002112")
GROUP_D_SUPERFAMILY = ("IPR036395",)
GROUP_D = (*GROUP_D_FAMILIES, *GROUP_D_SUPERFAMILY)
ADDED = (*SIGNATURES_OF_T778, *GROUP_A, *GROUP_B, *AFLR, *REVIEW_DOMAINS, *REVIEW_FAMILIES, *FAMILY_REVIEW, *REVIEW_SUPERFAMILIES, *GROUP_D)
#: The eight proteins of ``signatures/interproscan.json`` (real results of the curated-Starship batch; README.md says what each shows).
BZIP_YAP, BZIP, BZIP_BESIDE_PFAM, MHR, PANTHER, PANTHER_AND_MHR, ZN2CYS6_AND_MHR, F_BOX = (
    "SSB000034.1_g00060",
    "SSB000568.1_g00040",
    "SSB000369.1_g00210",
    "SSB000322.1_g00320",
    "SSB000145.1_g00660",
    "SSB000318.1_g00120",
    "SSB000331.1_g00070",
    "SSB0005206.1_g00870",
)
RECORD_OF_THE_RUN = {"tool_version": {"interproscan": "6.0.3.0", "interpro": "110.0"}}


@functools.cache
def _signature_json() -> dict[str, Any]:
    return json.loads((SIGNATURES / "interproscan.json").read_text(encoding="utf-8"))


def _signature_proteins() -> dict[str, str]:
    return {result["xref"][0]["id"]: result["sequence"] for result in _signature_json()["results"]}


def _signature_rows(tag: str) -> list[dict[str, Any]]:
    """The rule rows of one protein of the fixture, from ``read_run`` on InterProScan's own JSON (the list's matching, not a stand-in)."""
    entries = list(load_tf_list())
    proteins = _signature_proteins()
    reading = tf.read_run(SIGNATURES, RECORD_OF_THE_RUN, {sequence_key(sequence): None for sequence in proteins.values()}, entries)
    return tf.rule_rows(reading.hits_by_key[sequence_key(proteins[tag])], proteins[tag], entries, tf_families(entries))


def _signature_run(tmp_path: Path, *, fake: FakeInterProScan | None = None) -> tuple[Path, BgcAnnotateReport]:
    # one BGC for each gene, so that no gene has a neighbour (P12's possible_split_tf reads the adjacent gene of a BGC)
    sample = _tree(tmp_path, bgcs={f"BGC_{n}": [tag] for n, tag in enumerate(sorted(_signature_proteins()))}, proteins=_signature_proteins())
    return sample, _run(sample, fake=fake or _fake(data=_signature_json()))


class TestTheCddAndPantherSignatures:
    def test_the_list_holds_the_four_signatures_the_user_chose_and_not_the_f_box(self):
        entries = {entry.accession: entry for entry in load_tf_list()}
        with open(RESOURCES / tf.TF_DOMAINS_FILE, encoding="utf-8", newline="") as handle:
            rows = {row["accession"]: row for row in csv.DictReader(handle, delimiter="\t")}
        expected = {
            "cd14688": ("CDD", (), "Domain"),
            "cd14686": ("CDD", (), "Domain"),
            "cd12148": ("CDD", ("tf_specific_non_dbd",), "Domain"),
            "PTHR47785": ("PANTHER", ("tf_specific_non_dbd",), "Family"),
        }
        for accession, (db, flags, kind) in expected.items():
            entry, row = entries[accession], rows[accession]
            assert (entry.db, entry.source, entry.tf_role, entry.flags, entry.entry_type) == (db, "PI", "dbd", flags, kind), accession
            assert (row["curation_status"], row["status"], row["interpro_release"], row["integrated_in"]) == ("confirmed", "current", "110.0", "")
            assert row["match_accessions"] == accession and row["current_name"] == row["name_user"] and not row["issues"]
            # the decision, the card and the member release are the row's rationale
            assert "the user's decision of 2026-11-11 (card T779" in row["rationale"]
            assert f"{db} {'3.21' if db == 'CDD' else '19.0'}" in row["rationale"]
        # the F-box signature (CDD cd09917) was named and then removed by the user; neither it nor the F-box Pfam / InterPro entries are listed
        assert not {"cd09917", "PF00646", "PF12937", "IPR001810"} & set(entries)

    def test_the_validation_document_records_the_signatures_their_releases_and_the_f_box(self):
        text = (REPO_ROOT / "docs" / "tf_list_validation.md").read_text(encoding="utf-8")
        section = text.split("## The signatures added after the workbook", 1)[1].split("\n## ", 1)[0]
        for accession in ("cd14688", "cd14686", "cd12148", "PTHR47785"):
            (line,) = [line for line in section.splitlines() if line.startswith(f"| {accession} |")]
            assert ("CDD (3.21)" if accession.startswith("cd") else "PANTHER (19.0)") in line
        assert "cd09917" in section and "**not** added" in section and "SCF E3 ubiquitin ligases" in section

    @pytest.mark.parametrize(
        ("tag", "families", "basis", "dbd_detected"),
        [
            (BZIP_YAP, ["cd14688"], "dbd", True),
            (BZIP, ["cd14686"], "dbd", True),
            (BZIP_BESIDE_PFAM, ["IPR004827", "cd14686"], "dbd", True),  # the Pfam / InterPro bZIP and the CDD one are two families
            (MHR, ["cd12148"], "tf_specific_non_dbd", False),
            (PANTHER, ["PTHR47785"], "tf_specific_non_dbd", False),
            (PANTHER_AND_MHR, ["cd12148", "PTHR47785"], "tf_specific_non_dbd", False),
            (ZN2CYS6_AND_MHR, ["IPR001138", "cd12148"], "dbd", True),
        ],
    )
    def test_real_interproscan_matches_make_a_tf_call(self, tag, families, basis, dbd_detected):
        rows = _signature_rows(tag)
        family_rows = [row for row in rows if row["feature_type"] == "tf_dbd_family"]
        assert [row["feature_id"] for row in family_rows] == families
        (candidate,) = [row for row in rows if row["feature_type"] == "tf_candidate"]
        assert candidate["feature_id"] == "tf" and candidate["level_hint"] == "E3" and candidate["method"] == CANDIDATE_METHOD
        assert candidate["qualifiers"]["tf_basis"] == basis and candidate["qualifiers"]["dbd_detected"] is dbd_detected
        assert all(row["level_hint"] == "E3" and row["qualifiers"]["tf_role"] == "dbd" for row in family_rows)

    def test_each_signature_is_matched_on_its_own_accession_and_listed_as_the_pis(self):
        for tag, signature in ((BZIP_YAP, "CDD:cd14688"), (BZIP, "CDD:cd14686"), (MHR, "CDD:cd12148"), (PANTHER, "PANTHER:PTHR47785")):
            (family,) = [row for row in _signature_rows(tag) if row["feature_type"] == "tf_dbd_family"]
            assert family["qualifiers"]["member_signatures"] == [signature]
            (entry,) = family["qualifiers"]["list_entries"]
            assert entry["list"] == "PI" and entry["accession"] == family["feature_id"] and entry["tf_role"] == "dbd"
            assert [location["signature"] for location in family["qualifiers"]["locations"]] == [signature]

    def test_a_panther_match_is_the_family_whichever_subfamily_model_scored(self):
        """InterProScan 6 writes the family in ``signature.accession`` and the model in ``model-ac``: the family alone is
        matched, whether the model is the family (``PTHR47785``) or one of its subfamilies (``PTHR47785:SF4``)."""
        models = {
            result["xref"][0]["id"]: sorted(m["model-ac"] for m in result["matches"] if m["signature"]["accession"] == "PTHR47785")
            for result in _signature_json()["results"]
        }
        assert models[PANTHER] == ["PTHR47785"] and models[PANTHER_AND_MHR] == ["PTHR47785:SF4"]
        for tag in (PANTHER, PANTHER_AND_MHR):
            assert "PTHR47785" in [row["feature_id"] for row in _signature_rows(tag) if row["feature_type"] == "tf_dbd_family"]
        # the list names the family and no subfamily: a subfamily accession is never in a row's match_accessions
        assert not any(":SF" in accession for entry in load_tf_list() for accession in entry.match_accessions)

    def test_the_f_box_signature_alone_is_no_tf_call(self):
        assert _signature_rows(F_BOX) == []
        (result,) = [r for r in _signature_json()["results"] if r["xref"][0]["id"] == F_BOX]
        assert [m["signature"]["accession"] for m in result["matches"]] == ["cd09917"]  # the fixture does hold the F-box match

    def test_a_run_gives_the_role_regulation_and_the_review_flag_only_where_no_dna_binding_domain_was_found(self, tmp_path, fixture_search):
        sample, report = _signature_run(tmp_path)
        genes = {gene.locus_tag: gene for gene in report.genes}
        flagged = {MHR, PANTHER, PANTHER_AND_MHR}
        for tag in (BZIP_YAP, BZIP, BZIP_BESIDE_PFAM, MHR, PANTHER, PANTHER_AND_MHR, ZN2CYS6_AND_MHR):
            gene = genes[tag]
            assert (gene.role, gene.level, gene.protein_class) == ("regulation", "E3", "transcription_factor"), tag
            assert {flag.flag for flag in gene.flags} == ({"tf_without_dbd_check_gene_model"} if tag in flagged else set()), tag
        # the F-box protein: no TF row, no TF call, no regulation
        assert not _rows(sample, F_BOX) or {r["feature_type"] for r in _rows(sample, F_BOX)}.isdisjoint({"tf_dbd_family", "tf_candidate"})
        assert genes[F_BOX].role != "regulation" and genes[F_BOX].protein_class != "transcription_factor"
        summary = _summary(report)
        assert summary["candidates"] == {"tf": 7}
        assert summary["tf_basis"] == {"dbd": sorted([BZIP_YAP, BZIP, BZIP_BESIDE_PFAM, ZN2CYS6_AND_MHR]), "tf_specific_non_dbd": sorted(flagged)}
        assert summary["tf_list"]["entries"] == 235 and summary["tf_list"]["roles"]["dbd"] == 132

    def test_the_counts_table_lists_the_signatures_on_a_sheet_of_their_own(self, tmp_path, fixture_search):
        sample, _ = _signature_run(tmp_path)
        table = {row[1]: row for row in _counts(sample, "bgc_genes")[1:]}
        assert [table[a][0] for a in ("cd14688", "cd14686", "cd12148", "PTHR47785")] == [tf.ADDITIONS_SHEET] * 4
        assert [int(table[a][3]) for a in ("cd14688", "cd14686", "cd12148", "PTHR47785")] == [1, 2, 3, 2]
        assert "cd09917" not in table

    def test_a_new_list_re_reads_the_kept_run_and_searches_again_but_never_runs_interproscan_again(self, tmp_path, fixture_search, monkeypatch):
        """The list's sha256 is in the annotator's cache key (``tf_domains_sha256``): a tree annotated before the signatures were
        added runs this annotator again (its reading of the kept run and its DIAMOND search) and nothing of InterProScan's."""
        sample, first = _signature_run(tmp_path)
        key = first.metadata["cache"][ANNOTATOR]["cache_key"]
        searched = list(FixtureSearch.calls)
        real = tf._file_sha256
        monkeypatch.setattr(tf, "_file_sha256", lambda name: "0" * 64 if name == tf.TF_DOMAINS_FILE else real(name))
        fake = _fake(data=_signature_json())
        second = _run(sample, fake=fake)
        assert second.metadata["cache"][ANNOTATOR]["cache_key"] != key
        assert second.metadata["cache"][ANNOTATOR]["proteins_from_cache"] == 0
        assert len(FixtureSearch.calls) == len(searched) + 1  # DIAMOND ran again
        assert fake.chunks == [] and fake.smips_runs == 0  # InterProScan did not
        assert second.metadata["cache"]["interproscan_ingest"]["proteins_from_cache"] == len(_signature_proteins())
        assert {gene.locus_tag: gene.role for gene in second.genes} == {gene.locus_tag: gene.role for gene in first.genes}


# --------------------------------------------------------------------------------------------------------------------
# Card T779, third part (the user, 2026-11-11, on the mined candidates): whole-protein TF families (group A), DNA-binding
# homologous superfamilies (group B), a rejected candidate, and cd12148 as a fungal-specific domain of the Zn(2)Cys(6) subtype

GATA, ZN2CYS6_AND_SUPERFAMILY, ZN2CYS6_SUPERFAMILY, BZIP_SUPERFAMILY, BTB = (
    "SSB002298.1_g00550",
    "SSB000034.1_g00030",
    "SSB000621.1_g00310",
    "SSB000508.1_g00050",
    "SSB000251.1_g00430",
)


@functools.cache
def _groups_json() -> dict[str, Any]:
    return json.loads((SIGNATURES / "interproscan.groups.json").read_text(encoding="utf-8"))


def _both_json() -> dict[str, Any]:
    """The two fixture files as one InterProScan run (the first commit's eight proteins and the third commit's five)."""
    return {**_signature_json(), "results": [*_signature_json()["results"], *_groups_json()["results"]]}


def _rows_of(data: dict[str, Any], tag: str, tmp_path: Path) -> list[dict[str, Any]]:
    """The rule rows of one protein of ``data`` (``read_run`` on a run directory holding it)."""
    (tmp_path / "interproscan.json").write_text(json.dumps(data), encoding="utf-8")
    proteins = {result["xref"][0]["id"]: result["sequence"] for result in data["results"]}
    entries = list(load_tf_list())
    reading = tf.read_run(tmp_path, RECORD_OF_THE_RUN, {sequence_key(sequence): None for sequence in proteins.values()}, entries)
    return tf.rule_rows(reading.hits_by_key[sequence_key(proteins[tag])], proteins[tag], entries, tf_families(entries))


def _candidate_of(rows: list[dict[str, Any]]) -> dict[str, Any]:
    (candidate,) = [row for row in rows if row["feature_type"] == "tf_candidate"]
    return candidate


class TestTheMinedFamiliesAndSuperfamilies:
    def test_a_whole_protein_tf_family_is_a_tf_call_that_finds_no_dna_binding_domain(self, tmp_path):
        """Group A. The GATA gene's only list match is PTHR10071, whose model is the subfamily PTHR10071:SF281 and whose InterPro
        entry is IPR039355: the two list rows are one family, and the call rests on a family that is TF-specific and not DNA-binding."""
        rows = _rows_of(_groups_json(), GATA, tmp_path)
        (family,) = [row for row in rows if row["feature_type"] == "tf_dbd_family"]
        assert family["feature_id"] == "IPR039355" and family["level_hint"] == "E3"
        assert [e["accession"] for e in family["qualifiers"]["list_entries"]] == ["IPR039355", "PTHR10071"]
        assert {e["list"] for e in family["qualifiers"]["list_entries"]} == {"PI"} and family["qualifiers"]["member_signatures"] == ["PANTHER:PTHR10071"]
        candidate = _candidate_of(rows)
        assert candidate["feature_id"] == "tf" and candidate["level_hint"] == "E3"
        assert (candidate["qualifiers"]["tf_basis"], candidate["qualifiers"]["dbd_detected"]) == ("tf_specific_non_dbd", False)

    def test_a_dna_binding_superfamily_alone_is_a_tf_call_with_a_dna_binding_domain(self, tmp_path):
        """Group B, with decision 61 (a DNA-binding superfamily counts by itself). The Zn(2)-C6 superfamily is the Zn(2)Cys(6) fold, so the
        call is a Zn(2)Cys(6)-only one (it has no IPR001138 or PF00172, so no subtype row and no cysteine-spacing review); the bZIP
        superfamily is not."""
        for tag, entry, zn2cys6 in ((ZN2CYS6_SUPERFAMILY, "IPR036864", True), (BZIP_SUPERFAMILY, "IPR046347", False)):
            rows = _rows_of(_groups_json(), tag, tmp_path)
            (family,) = [row for row in rows if row["feature_type"] == "tf_dbd_family"]
            assert family["feature_id"] == entry and family["level_hint"] == "E3" and family["qualifiers"]["homologous_superfamily_only"] is True
            candidate = _candidate_of(rows)
            assert candidate["feature_id"] == "tf" and candidate["qualifiers"]["tf_basis"] == "homologous_superfamily"
            assert candidate["qualifiers"]["dbd_detected"] is True and candidate["qualifiers"]["zn2cys6_only_dbd"] is zn2cys6
            assert not [row for row in rows if row["feature_type"] == "tf_subtype"]

    def test_the_zn2cys6_superfamily_beside_the_domain_changes_neither_the_subtype_nor_the_zn2cys6_only_call(self, tmp_path):
        """Every Zn(2)Cys(6) protein also carries the superfamily (SSF57701, G3DSA:4.10.240.10): a second DNA-binding family, which must
        not turn ``zn2cys6_only_dbd`` off (that would silence P12's dbd_motif_noncanonical) nor widen the domain the subtype reads."""
        rows = _rows_of(_groups_json(), ZN2CYS6_AND_SUPERFAMILY, tmp_path)
        assert [row["feature_id"] for row in rows if row["feature_type"] == "tf_dbd_family"] == ["IPR001138", "IPR036864"]
        candidate = _candidate_of(rows)
        assert candidate["qualifiers"]["zn2cys6_only_dbd"] is True and candidate["qualifiers"]["tf_basis"] == "dbd"
        assert candidate["qualifiers"]["homologous_superfamily_families"] == ["IPR036864"]
        (subtype,) = [row for row in rows if row["feature_type"] == "tf_subtype"]
        assert subtype["qualifiers"]["dbd"]["signatures"] == ["CDD:cd00067", "PROSITE patterns:PS00463", "PROSITE profiles:PS50048", "Pfam:PF00172", "SMART:SM00066"]

    def test_a_rejected_candidate_gets_no_call(self, tmp_path):
        """The BTB domain (CDD cd18186) is a protein-interaction domain: rejected by the user, so not in the list; the protein's one list
        entry is the BTB/POZ domain of the workbook, a conditional one."""
        assert "cd18186" not in {e.accession for e in load_tf_list()} and all("cd18186" not in e.match_accessions for e in load_tf_list())
        rows = _rows_of(_groups_json(), BTB, tmp_path)
        assert "cd18186" not in {row["feature_id"] for row in rows}
        assert _candidate_of(rows)["feature_id"] == "conditional_only"

    def test_a_run_gives_regulation_to_the_families_and_superfamilies_and_the_review_flag_to_the_families_alone(self, tmp_path, fixture_search):
        data = _groups_json()
        proteins = {result["xref"][0]["id"]: result["sequence"] for result in data["results"]}
        sample = _tree(tmp_path, bgcs={f"BGC_{n}": [tag] for n, tag in enumerate(sorted(proteins))}, proteins=proteins)
        genes = {gene.locus_tag: gene for gene in _run(sample, fake=_fake(data=data)).genes}
        for tag in (GATA, ZN2CYS6_AND_SUPERFAMILY, ZN2CYS6_SUPERFAMILY, BZIP_SUPERFAMILY):
            assert (genes[tag].role, genes[tag].level, genes[tag].protein_class) == ("regulation", "E3", "transcription_factor"), tag
        assert {flag.flag for flag in genes[GATA].flags} == {"tf_without_dbd_check_gene_model"}
        assert not {flag.flag for flag in genes[ZN2CYS6_SUPERFAMILY].flags} & {"tf_without_dbd_check_gene_model", "dbd_motif_noncanonical"}
        assert not {flag.flag for flag in genes[BZIP_SUPERFAMILY].flags} & {"tf_without_dbd_check_gene_model"}
        assert genes[BTB].role != "regulation" and genes[BTB].protein_class != "transcription_factor"


#: The protein of ``signatures/interproscan.subfamilies.json`` (a real result of the curated-Starship batch, card T816): its only matches of the
#: list are PF26177 and PF26176, integrated in IPR059009 and IPR059095, two entries below IPR013087 in InterPro 110.0's hierarchy.
C2H2_SUBFAMILIES_ONLY = "SSB000343.1_g00370"


@functools.cache
def _subfamilies_json() -> dict[str, Any]:
    return json.loads((SIGNATURES / "interproscan.subfamilies.json").read_text(encoding="utf-8"))


class TestTheSubfamiliesOfAResolvedEntry:
    """Card T816 (the user, 2026-11-20): "IPR007087 is obsolete, IPR013087 is valid with the subfamilies". InterProScan names a match by
    the entry that integrates its signature, never by that entry's parent, so an InterPro entry of the list also matches through the
    entries below it: every entry of the list ("yes"), and only the subfamilies that are transcription factors."""

    def test_a_protein_that_matches_only_a_subfamily_is_in_the_family_of_the_valid_entry(self, tmp_path):
        result = _subfamilies_json()["results"][0]
        named = {(m["signature"]["accession"], m["signature"]["entry"]["accession"]) for m in result["matches"]}
        assert named == {("PF26177", "IPR059009"), ("PF26176", "IPR059095")}  # no signature of IPR013087 itself
        rows = _rows_of(_subfamilies_json(), C2H2_SUBFAMILIES_ONLY, tmp_path)
        (family,) = [row for row in rows if row["feature_type"] == "tf_dbd_family"]
        assert (family["feature_id"], family["feature_label"], family["level_hint"]) == ("IPR013087", "Zinc finger C2H2-type", "E3")
        (entry,) = family["qualifiers"]["list_entries"]
        assert (entry["accession"], entry["replaces"], entry["tf_role"]) == ("IPR013087", "IPR007087", "dbd")
        assert family["qualifiers"]["member_signatures"] == ["Pfam:PF26176", "Pfam:PF26177"]
        assert {location["interpro"] for location in family["qualifiers"]["locations"]} == {"IPR059009", "IPR059095"}
        candidate = _candidate_of(rows)
        assert candidate["feature_id"] == "tf" and candidate["qualifiers"]["dbd_families"] == ["IPR013087"]
        assert (candidate["qualifiers"]["tf_basis"], candidate["qualifiers"]["dbd_detected"]) == ("dbd", True)

    def test_without_the_subfamilies_the_list_does_not_find_it(self, tmp_path):
        """What the list did until T816: the row matched through IPR013087, IPR041697 and PF13465 alone."""
        (tmp_path / "interproscan.json").write_text(json.dumps(_subfamilies_json()), encoding="utf-8")
        sequence = _subfamilies_json()["results"][0]["sequence"]
        before = [
            dataclasses.replace(e, match_accessions=tuple(a for a in e.match_accessions if a not in e.subfamilies), subfamilies=()) for e in load_tf_list()
        ]
        assert next(e for e in before if e.accession == "IPR013087").match_accessions == ("IPR013087", "IPR041697", "PF13465")
        reading = tf.read_run(tmp_path, RECORD_OF_THE_RUN, {sequence_key(sequence): None}, before)
        assert tf.rule_rows(reading.hits_by_key[sequence_key(sequence)], sequence, before, tf_families(before)) == []

    @staticmethod
    def _rows_for(tmp_path: Path, *matches: tuple[str, str, str | None]) -> list[dict[str, Any]]:
        """The rule rows of a protein whose InterProScan matches are ``(library, signature, InterPro entry or None)``, through ``read_run``:
        the real result of the fixture with the accessions of its matches replaced (InterProScan's own JSON shape)."""
        template = _subfamilies_json()
        result = json.loads(json.dumps(template["results"][0]))
        match = result["matches"][0]
        result["matches"] = []
        for number, (library, signature, entry) in enumerate(matches):
            one = json.loads(json.dumps(match))
            one["signature"]["accession"], one["model-ac"] = signature, signature
            one["signature"]["signatureLibraryRelease"]["library"] = library
            one["signature"]["entry"] = {"accession": entry, "name": entry, "description": entry, "type": "Domain"} if entry else None
            one["locations"][0]["start"], one["locations"][0]["end"] = 10 + 40 * number, 40 + 40 * number
            result["matches"].append(one)
        return _rows_of({**template, "results": [result]}, C2H2_SUBFAMILIES_ONLY, tmp_path)

    def test_a_subfamily_that_is_no_transcription_factor_is_left_out(self, tmp_path):
        """ "only transcription factors" (the user, 2026-11-20). PF12171 (the list: ``conditional``, ``rna_binding``) is integrated in
        IPR022755, the double-stranded RNA binding zinc finger below IPR013087: the C2H2 row leaves that entry out, so the protein has
        the PF12171 family alone and no TF call, as before T816. The U1-C zinc finger (splicing) matches nothing of the list."""
        rows = self._rows_for(tmp_path, ("Pfam", "PF12171", "IPR022755"))
        (family,) = [row for row in rows if row["feature_type"] == "tf_dbd_family"]
        assert (family["feature_id"], family["qualifiers"]["tf_role"], family["level_hint"]) == ("PF12171", "conditional", "E4")
        assert _candidate_of(rows)["feature_id"] == "conditional_only"
        assert self._rows_for(tmp_path, ("Pfam", "PF06220", "IPR013085"), ("SMART", "SM00451", "IPR003604"), ("PROSITE profiles", "PS50171", "IPR000690")) == []
        assert self._rows_for(tmp_path, ("Pfam", "PF23208", "IPR059042")) == []  # the E3 ubiquitin ligase ZNF598
        # beside a signature of IPR013087 itself the family is the C2H2 one, with PF12874's `conditional` entry in it as always
        beside = self._rows_for(tmp_path, ("Pfam", "PF12874", "IPR013087"))
        (family,) = [row for row in beside if row["feature_type"] == "tf_dbd_family"]
        assert family["feature_id"] == "IPR013087" and {e["accession"]: e["tf_role"] for e in family["qualifiers"]["list_entries"]} == {"IPR013087": "dbd", "PF12874": "conditional"}
        text = (REPO_ROOT / "docs" / "tf_list_validation.md").read_text(encoding="utf-8")
        assert "| IPR013087 | IPR013087 (dbd), PF00096 (dbd), PF12874 (conditional), PF13894 (dbd), PF13912 (dbd) |" in text

    def test_every_interpro_entry_of_the_list_matches_through_its_subfamilies(self, tmp_path):
        """The user's "yes" (2026-11-20) to the other entries of the list. The INO2 and INO4 bHLH domains of yeast are entries below the
        bHLH domain: a protein with only that match is in the bHLH family; the bHLH domain of the nuclear receptor coactivators, below the
        same entry, is left out (a coactivator). The KN homeodomain's Pfam family is a row of the list and now of the homeodomain family."""
        for signature, entry in (("PF23179", "IPR057071"), ("PF23181", "IPR057072")):
            rows = self._rows_for(tmp_path, ("Pfam", signature, entry))
            (family,) = [row for row in rows if row["feature_type"] == "tf_dbd_family"]
            assert (family["feature_id"], family["feature_label"], family["level_hint"]) == ("IPR011598", "Myc-type, basic helix-loop-helix (bHLH) domain", "E3")
            assert [e["accession"] for e in family["qualifiers"]["list_entries"]] == ["IPR011598"] and _candidate_of(rows)["feature_id"] == "tf"
        assert self._rows_for(tmp_path, ("Pfam", "PF23172", "IPR056193"), ("CDD", "cd18948", "IPR028819")) == []
        rows = self._rows_for(tmp_path, ("Pfam", "PF05920", "IPR008422"))
        (family,) = [row for row in rows if row["feature_type"] == "tf_dbd_family"]
        assert family["feature_id"] == "IPR001356" and [e["accession"] for e in family["qualifiers"]["list_entries"]] == ["IPR001356", "PF05920"]
        # a subfamily of a `conditional` row takes that role: a CCCH zinc finger of an E3 ligase is no TF call
        rows = self._rows_for(tmp_path, ("Pfam", "PF18044", "IPR041367"))
        (family,) = [row for row in rows if row["feature_type"] == "tf_dbd_family"]
        assert (family["feature_id"], family["qualifiers"]["tf_role"]) == ("IPR000571", "conditional") and _candidate_of(rows)["feature_id"] == "conditional_only"

    @pytest.mark.parametrize(
        ("matches", "family", "basis"),
        [
            ((("SMART", "SM00398", "IPR009071"),), "IPR009071", "dbd"),  # an HMG box SMART alone finds: the entry, not only its Pfam models
            ((("Pfam", "PF00505", "IPR009071"),), "IPR009071", "dbd"),  # the Pfam row is now in the entry's family
            ((("Pfam", "PF11754", "IPR037525"),), "IPR037525", "dbd"),  # the velvet domain
            ((("Pfam", "PF25603", "IPR057962"),), "IPR057962", "dbd"),  # the SPT23/MGA2 DNA-binding domain
            ((("Pfam", "PF09729", "IPR018608"),), "IPR018608", "tf_specific_non_dbd"),  # the WOPR family
            ((("PANTHER", "PTHR45093", None),), "PTHR45093", "tf_specific_non_dbd"),  # Mss11/Flo8, a PANTHER family no entry integrates
            ((("CATH-Gene3D", "G3DSA:3.10.260.10", "IPR036887"),), "IPR036887", "homologous_superfamily"),  # the APSES fold
            ((("SMART", "SM00398", "IPR049523"),), "IPR009071", "dbd"),  # a transcription-factor subfamily of the HMG box (BBX)
        ],
    )
    def test_the_domains_of_the_review_make_a_tf_call(self, tmp_path, matches, family, basis):
        """Card T817 (the user, 2026-11-20, "add them to the list"), on InterProScan's own match shape."""
        rows = self._rows_for(tmp_path, *matches)
        (row,) = [r for r in rows if r["feature_type"] == "tf_dbd_family"]
        assert (row["feature_id"], row["level_hint"]) == (family, "E3")
        candidate = _candidate_of(rows)
        assert (candidate["feature_id"], candidate["qualifiers"]["tf_basis"]) == ("tf", basis)

    def test_what_the_review_held_back_or_left_out_makes_no_call(self, tmp_path):
        """The MADS-box superfamily (IPR036879) is not in the list; the HMG boxes of a replication factor and of an enzyme are left out."""
        assert self._rows_for(tmp_path, ("SUPERFAMILY", "SSF55455", "IPR036879")) == []
        assert self._rows_for(tmp_path, ("SMART", "SM00398", "IPR055339"), ("SMART", "SM00398", "IPR047443")) == []

    def test_the_tbp_fold_is_one_conditional_family_named_by_ipr012295(self, tmp_path):
        """The workbook's IPR012294 (the user's "Yes" of 2026-11-20): the row is IPR012295, the TBP domain superfamily, and still matches
        the SUPERFAMILY signature the obsolete entry had; both are one `conditional` family, never a TF call by itself."""
        for matches in (
            (("CATH-Gene3D", "G3DSA:3.30.310.10", "IPR012295"),),
            (("SUPERFAMILY", "SSF55945", None),),
            (("CATH-Gene3D", "G3DSA:3.30.310.10", "IPR012295"), ("SUPERFAMILY", "SSF55945", None)),
        ):
            rows = self._rows_for(tmp_path, *matches)
            (family,) = [row for row in rows if row["feature_type"] == "tf_dbd_family"]
            assert (family["feature_id"], family["feature_label"], family["qualifiers"]["tf_role"]) == ("IPR012295", "TBP domain superfamily", "conditional")
            (entry,) = family["qualifiers"]["list_entries"]
            assert entry["replaces"] == "IPR012294" and _candidate_of(rows)["feature_id"] == "conditional_only"

    def test_a_run_gives_it_the_role_regulation_and_the_family_s_product_name(self, tmp_path, fixture_search):
        data = _subfamilies_json()
        proteins = {result["xref"][0]["id"]: result["sequence"] for result in data["results"]}
        sample = _tree(tmp_path, bgcs={"BGC_A": sorted(proteins)}, proteins=proteins)
        report = _run(sample, fake=_fake(data=data))
        (gene,) = report.genes
        assert (gene.role, gene.level, gene.protein_class, gene.subclass) == ("regulation", "E3", "transcription_factor", "IPR013087")
        # the product-name template is keyed by the valid accession too (resources/naming/family_name_templates.yaml)
        assert gene.predicted_product == "C2H2-type zinc finger transcription factor"
        assert report.bgcs[0].tf_families == ["IPR013087"]
        (named,) = [e for e in report.metadata["reconciliation"]["family_names"]["families"] if e["kind"] == "tf_family"]
        assert (named["id"], named["name"], named["status"], named["release"]) == ("IPR013087", "Zinc finger C2H2-type", "current", "110.0")
        counts = {row[1]: int(row[3]) for row in _counts(sample, "bgc_genes")[1:]}
        assert counts["IPR013087"] == 1 and "IPR007087" not in counts


class TestTheMiddleHomologyRegionOfTheSubtype:
    def test_cd12148_is_a_fungal_specific_domain_of_the_zn2cys6_subtype(self, tmp_path, monkeypatch):
        assert tf.FUNGAL_SPECIFIC_SIGNATURES == {"PF04082", "PF11951", "cd12148"}
        (subtype,) = [row for row in _rows_of(_both_json(), ZN2CYS6_AND_MHR, tmp_path) if row["feature_type"] == "tf_subtype"]
        assert subtype["feature_id"] == "Zn2Cys6:N-terminal:fungal_specific_domain"
        assert [d["signature"] for d in subtype["qualifiers"]["fungal_specific_domain"]] == ["CDD:cd12148"]
        # the rule before T779 read PF04082 and PF11951 alone
        monkeypatch.setattr(tf, "FUNGAL_SPECIFIC_SIGNATURES", frozenset({"PF04082", "PF11951"}))
        (old,) = [row for row in _rows_of(_both_json(), ZN2CYS6_AND_MHR, tmp_path) if row["feature_type"] == "tf_subtype"]
        assert old["feature_id"] == "Zn2Cys6:N-terminal:no_fungal_specific_domain" and old["qualifiers"]["fungal_specific_domain"] == []

    @staticmethod
    def _neighbours(tmp_path, first, second):
        data = _both_json()
        proteins = {result["xref"][0]["id"]: result["sequence"] for result in data["results"]}
        sample = _tree(tmp_path, bgcs={"BGC_S": [first, second]}, proteins={tag: proteins[tag] for tag in (first, second)})
        return {gene.locus_tag: gene for gene in _run(sample, fake=_fake(data=data)).genes}[first]

    def test_a_gene_with_only_the_middle_homology_region_is_no_split_gene_beside_a_zn2cys6_protein_that_has_one(self, tmp_path, fixture_search):
        """MHR-only gene beside a Zn(2)Cys(6) protein that carries cd12148: the neighbour has the fungal-specific domain, so the two are
        not one gene split by the gene model."""
        gene = self._neighbours(tmp_path, MHR, ZN2CYS6_AND_MHR)
        assert {flag.flag for flag in gene.flags} == {"tf_without_dbd_check_gene_model"}

    def test_and_it_is_one_beside_a_zn2cys6_protein_that_has_none(self, tmp_path, fixture_search):
        gene = self._neighbours(tmp_path, MHR, ZN2CYS6_AND_SUPERFAMILY)
        assert {flag.flag for flag in gene.flags} == {"tf_without_dbd_check_gene_model", "possible_split_tf"}


class TestTheAflrRegionAndTheFamilyLabel:
    """The user's decisions of 2026-11-11 on the last two points: the AflR region (IPR013700, with the Pfam family PF08493 it integrates)
    joins the list as a TF-specific region, and the label of a TF call prefers a domain or family row to a homologous-superfamily one."""

    AFLR_ALONE, ZN2CYS6_AND_AFLR, BZIP_AND_SUPERFAMILY = "SSB0005258.1_g00750", "SSB0005216.1_g01630", "SSB000142.1_g00190"

    def test_an_aflr_only_protein_is_a_tf_call_that_finds_no_dna_binding_domain(self, tmp_path, fixture_search):
        rows = _rows_of(_groups_json(), self.AFLR_ALONE, tmp_path)
        (family,) = [row for row in rows if row["feature_type"] == "tf_dbd_family"]
        assert family["feature_id"] == "IPR013700" and family["level_hint"] == "E3" and family["qualifiers"]["member_signatures"] == ["Pfam:PF08493"]
        assert [(e["accession"], e["list"], e["tf_role"], e["flags"]) for e in family["qualifiers"]["list_entries"]] == [("IPR013700", "PI", "dbd", ["tf_specific_non_dbd"])]
        candidate = _candidate_of(rows)
        assert candidate["feature_id"] == "tf" and (candidate["qualifiers"]["tf_basis"], candidate["qualifiers"]["dbd_detected"]) == ("tf_specific_non_dbd", False)
        data = _groups_json()
        proteins = {result["xref"][0]["id"]: result["sequence"] for result in data["results"]}
        sample = _tree(tmp_path, bgcs={"BGC_0": [self.AFLR_ALONE]}, proteins={self.AFLR_ALONE: proteins[self.AFLR_ALONE]})
        (gene,) = [g for g in _run(sample, fake=_fake(data=data)).genes if g.locus_tag == self.AFLR_ALONE]
        assert (gene.role, gene.level, gene.protein_class) == ("regulation", "E3", "transcription_factor")
        assert {flag.flag for flag in gene.flags} == {"tf_without_dbd_check_gene_model"}

    def test_the_aflr_region_beside_the_zn2cys6_domain_changes_nothing_of_the_subtype(self, tmp_path):
        """InterPro describes IPR013700 as a domain "found in the aflatoxin regulatory protein (AflR) and related fungal sequences", and the
        middle homology region (IPR007219) as present "in the large family of fungal zinc cluster transcription factors": only the second is
        read as the fungal-specific domain of the Zn(2)Cys(6) subtype."""
        assert not {"IPR013700", "PF08493"} & (tf.FUNGAL_SPECIFIC_SIGNATURES | tf.FUNGAL_SPECIFIC_ENTRIES)
        rows = _rows_of(_groups_json(), self.ZN2CYS6_AND_AFLR, tmp_path)
        assert [row["feature_id"] for row in rows if row["feature_type"] == "tf_dbd_family"] == ["IPR001138", "IPR036864", "IPR013700"]
        candidate = _candidate_of(rows)
        assert candidate["qualifiers"]["tf_basis"] == "dbd" and candidate["qualifiers"]["zn2cys6_only_dbd"] is True  # the AflR region is a non-DNA-binding family: not a DNA-binding family beside the Zn(2)Cys(6) one
        (subtype,) = [row for row in rows if row["feature_type"] == "tf_subtype"]
        assert subtype["feature_id"] == "Zn2Cys6:N-terminal:no_fungal_specific_domain"

    def _label_rows(self, tmp_path):
        rows = _rows_of(_groups_json(), self.BZIP_AND_SUPERFAMILY, tmp_path)
        proteins = {result["xref"][0]["id"]: result["sequence"] for result in _groups_json()["results"]}
        key = sequence_key(proteins[self.BZIP_AND_SUPERFAMILY])
        evidence = [
            AnnotationEvidence.create(**row, locus_tag="G1", bgc_ids=["B1"], seq_key=key, annotator=ANNOTATOR)
            for row in rows
            if row["feature_type"] in ("tf_dbd_family", "tf_candidate")
        ]
        return [rc.Row.of(e) for e in evidence]

    def test_the_label_of_a_bzip_protein_is_the_specific_row_not_the_superfamily(self, tmp_path, fixture_search):
        """cd14688 and the bZIP superfamily IPR046347 (the longer id, which won the label before this decision)."""
        rows = self._label_rows(tmp_path)
        families = {row.feature_id: row.qualifiers.get("homologous_superfamily_only") for row in rows if row.feature_type == "tf_dbd_family"}
        assert families == {"cd14688": None, "IPR046347": True}
        klass = next(k for k in rc.load_resources().classes if k.id == "transcription_factor")
        assert klass.subclass_prefer == (("homologous_superfamily_only", (None,)),)
        assert rc._subclass(rows, klass) == "cd14688"
        # the mutant: without the preference the longest id is the label (IPR046347, as before)
        assert rc._subclass(rows, dataclasses.replace(klass, subclass_prefer=())) == "IPR046347"
        # a whole run says the same
        data = _groups_json()
        proteins = {result["xref"][0]["id"]: result["sequence"] for result in data["results"]}
        sample = _tree(tmp_path, bgcs={"BGC_0": [self.BZIP_AND_SUPERFAMILY]}, proteins={self.BZIP_AND_SUPERFAMILY: proteins[self.BZIP_AND_SUPERFAMILY]})
        (gene,) = [g for g in _run(sample, fake=_fake(data=data)).genes if g.locus_tag == self.BZIP_AND_SUPERFAMILY]
        assert (gene.role, gene.subclass) == ("regulation", "cd14688")

    def test_a_superfamily_alone_is_still_the_label(self, tmp_path):
        """The preference is not a filter: with no domain or family row the superfamily names the subclass."""
        rows = [r for r in self._label_rows(tmp_path) if r.feature_id != "cd14688"]
        klass = next(k for k in rc.load_resources().classes if k.id == "transcription_factor")
        assert rc._subclass(rows, klass) == "IPR046347"


def _member_install(root: Path, *, cdd: str = "3.21", panther: str = "19.0", short_name: str = "bZIP_YAP", panther_files: bool = True) -> Path:
    """A synthetic InterProScan install holding what the signature check reads: the install record, CDD's ``cddid.tbl`` and PANTHER's
    PAINT annotation and tree of one family."""
    root.mkdir(parents=True, exist_ok=True)
    (root / "funsuite_install.json").write_text(json.dumps({"member_data": {"CDD": cdd, "PANTHER": panther}}), encoding="utf-8")
    table = root / "data" / "cdd" / cdd / "data" / "cddid.tbl"
    table.parent.mkdir(parents=True, exist_ok=True)
    table.write_text(f"269836\tcd14688\t{short_name}\tBasic leucine zipper (bZIP) domain of YAP: a DNA-binding domain. More text.\t63\n", encoding="utf-8")
    if panther_files:
        for folder, name in (("PAINT_Annotations", "PTHR47785.json"), ("Tree_MSF", "PTHR47785.tree")):
            target = root / "data" / "panther" / panther / folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("{}", encoding="utf-8")
    return root


ENTRIES = {
    "cd14688": {"name": "bZIP_YAP", "description": "Basic leucine zipper (bZIP) domain of YAP: a DNA-binding domain", "type": "Domain", "integrated": None, "database": "CDD"},
    "PTHR47785": {"name": None, "description": "ZN(II)2CYS6 TRANSCRIPTION FACTOR", "type": "Family", "integrated": None, "database": "PANTHER"},
    "PTHR47785:SF4": {"name": None, "description": "ZN(II)2CYS6 TRANSCRIPTION FACTOR", "type": "Family", "integrated": None, "database": "PANTHER"},
}


class TestTheSignatureCheck:
    """The maintainer script checks each added signature against the install's CDD and PANTHER releases before it writes a row."""

    def test_a_signature_the_install_holds_gets_its_row_and_its_check(self, tmp_path):
        module = _builder()
        install = _member_install(tmp_path / "ips")
        rows, checks = module.signature_rows(install, ENTRIES, [a for a in module.SIGNATURE_ADDITIONS if a.accession in ("cd14688", "PTHR47785")])
        assert [(r["accession"], r["db"], r["source"], r["tf_role"], r["flags"]) for r in rows] == [
            ("cd14688", "CDD", "PI", "dbd", ""),
            ("PTHR47785", "PANTHER", "PI", "dbd", "tf_specific_non_dbd"),
        ]
        assert tuple(rows[0]) == TF_DOMAIN_COLUMNS and rows[0]["curation_status"] == "confirmed" and rows[0]["match_accessions"] == "cd14688"
        assert [(c.accession, c.release) for c in checks] == [("cd14688", "3.21"), ("PTHR47785", "19.0")]
        assert "short name bZIP_YAP, 63 positions" in checks[0].evidence and "1 subfamily models" in checks[1].evidence

    @pytest.mark.parametrize(
        ("install_args", "entries", "message"),
        [
            ({"cdd": "3.20"}, ENTRIES, r"CDD is release '3\.20', not 3\.21"),
            ({}, {**ENTRIES, "cd14688": {**ENTRIES["cd14688"], "database": "Pfam"}}, r"not a CDD entry"),
            ({}, {k: v for k, v in ENTRIES.items() if k != "cd14688"}, r"not a CDD entry"),
            ({}, {**ENTRIES, "cd14688": {**ENTRIES["cd14688"], "integrated": "IPR004827"}}, r"integrated in IPR004827"),
            ({"short_name": "other"}, ENTRIES, r"cddid\.tbl says 'other'"),
        ],
    )
    def test_a_signature_the_install_does_not_hold_at_the_pinned_release_stops_the_build(self, tmp_path, install_args, entries, message):
        module = _builder()
        install = _member_install(tmp_path / "ips", **install_args)
        with pytest.raises(SystemExit, match=message):
            module.signature_rows(install, entries, [a for a in module.SIGNATURE_ADDITIONS if a.accession == "cd14688"])

    def test_a_panther_family_without_its_files_stops_the_build(self, tmp_path):
        module = _builder()
        install = _member_install(tmp_path / "ips", panther_files=False)
        with pytest.raises(SystemExit, match=r"PANTHER 19\.0 lacks"):
            module.signature_rows(install, ENTRIES, [a for a in module.SIGNATURE_ADDITIONS if a.accession == "PTHR47785"])

    def test_the_additions_are_what_the_user_chose(self):
        module = _builder()
        flags = {a.accession: a.flags for a in module.SIGNATURE_ADDITIONS}
        assert [a.accession for a in module.SIGNATURE_ADDITIONS] == list(ADDED)
        assert [(a.accession, a.db, a.role, a.origin) for a in module.SIGNATURE_ADDITIONS[:4]] == [
            ("cd14688", "CDD", "dbd", "T778 question 4"),
            ("cd14686", "CDD", "dbd", "T778 question 4"),
            ("cd12148", "CDD", "dbd", "T778 question 4"),
            ("PTHR47785", "PANTHER", "dbd", "T778 question 4"),
        ]
        assert flags["cd14688"] == flags["cd14686"] == () and flags["cd12148"] == flags["PTHR47785"] == ("tf_specific_non_dbd",)
        assert all(flags[a] == ("tf_specific_non_dbd",) for a in GROUP_A)  # whole-protein families, the treatment of PTHR47785
        assert all(flags[a] == ("superfamily_suspected",) for a in GROUP_B)  # the flag the list's superfamily dbd entries carry
        assert {a.db for a in module.SIGNATURE_ADDITIONS if a.accession in GROUP_B} == {"InterPro"}
        # a PANTHER family an InterPro entry integrates names that entry, so the two are one family on a protein
        assert {a.accession: a.integrated_in for a in module.SIGNATURE_ADDITIONS if a.integrated_in} == {
            "PTHR40626": "IPR051059", "PTHR11037": "IPR040167", "PTHR10071": "IPR039355", "PTHR46910": "IPR050987",
            "PTHR47338": "IPR050815", "PTHR23351": "IPR000837",
        }
        assert all(a.decision == module.MINED_DECISION for a in module.SIGNATURE_ADDITIONS if a.accession in (*GROUP_A, *GROUP_B))
        # the AflR region: the treatment of the middle homology region; PF08493 is integrated in the entry, so only the entry has a row
        (aflr,) = [a for a in module.SIGNATURE_ADDITIONS if a.accession == "IPR013700"]
        assert (aflr.db, aflr.role, aflr.flags, aflr.origin, aflr.decision) == ("InterPro", "dbd", ("tf_specific_non_dbd",), "mined, AflR region", module.AFLR_DECISION)
        assert "PF08493" not in {a.accession for a in module.SIGNATURE_ADDITIONS}
        # T817: the review's domains; the MADS-box superfamily it held back is not added
        review = [a for a in module.SIGNATURE_ADDITIONS if a.decision == module.REVIEW_DECISION]
        assert [a.accession for a in review] == list(REVIEW) and "IPR036879" not in {a.accession for a in module.SIGNATURE_ADDITIONS}
        assert all(flags[a] == () for a in REVIEW_DOMAINS) and all(flags[a] == ("tf_specific_non_dbd",) for a in REVIEW_FAMILIES)
        # two whole-protein regulator families added after a check of the literature: the treatment of group A, the references in the rationale
        family_review = [a for a in module.SIGNATURE_ADDITIONS if a.decision == module.FAMILY_REVIEW_DECISION]
        assert [(a.accession, a.db, a.role, a.flags, a.origin) for a in family_review] == [(a, "InterPro", "dbd", ("tf_specific_non_dbd",), "family review") for a in FAMILY_REVIEW]
        assert all("doi:10." in a.rationale for a in family_review)
        assert all(flags[a] == ("superfamily_suspected",) for a in REVIEW_SUPERFAMILIES)
        assert {a.db for a in review} == {"InterPro", "PANTHER"} and [a.accession for a in review if a.db == "PANTHER"] == ["PTHR45093"]
        assert module.MEMBER_RELEASES == {"CDD": "3.21", "PANTHER": "19.0"}
        # group D: the treatments of groups A and B, one decision; no member that an entry carries has a row of its own
        group_d = [a for a in module.SIGNATURE_ADDITIONS if a.decision == module.DEFERRED_DECISION]
        assert [a.accession for a in group_d] == list(GROUP_D) and {a.origin for a in group_d} == {module.ORIGIN_GROUP_D} == {"mined, group D"}
        assert all(flags[a] == ("tf_specific_non_dbd",) for a in GROUP_D_FAMILIES) and flags["IPR036395"] == ("superfamily_suspected",)
        assert not {"PR00043", "PR00042", "G3DSA:3.90.430.10", "SSF57879"} & {a.accession for a in module.SIGNATURE_ADDITIONS}

    def test_an_interpro_entry_is_checked_against_the_catalogue_and_a_member_against_the_entry_it_names(self, tmp_path):
        module = _builder()
        install = _member_install(tmp_path / "ips")
        meta = json.loads((install / "funsuite_install.json").read_text(encoding="utf-8"))
        (install / "funsuite_install.json").write_text(json.dumps({**meta, "interpro": "110.0"}), encoding="utf-8")
        entries = {
            "IPR036864": {"name": "Zn2Cys6_DnaBD_SF", "description": "Zn(2)-C6 fungal-type DNA-binding domain superfamily", "type": "Homologous_superfamily", "integrated": None, "database": "InterPro"},
            "SSF57701": {"name": None, "description": "Zn2/Cys6 DNA-binding domain", "type": "Homologous_superfamily", "integrated": "IPR036864", "database": "SUPERFAMILY"},
            "PTHR47785": ENTRIES["PTHR47785"],
        }
        pick = lambda *accessions: [a for a in module.SIGNATURE_ADDITIONS if a.accession in accessions]  # noqa: E731
        rows, checks = module.signature_rows(install, entries, pick("IPR036864"))
        (row,) = rows
        assert (row["db"], row["source"], row["tf_role"], row["flags"], row["entry_type"]) == ("InterPro", "PI", "dbd", "superfamily_suspected", "Homologous_superfamily")
        assert row["issues"] == "homologous_superfamily;superfamily_role_kept_dbd" and row["pfam_release"] == "" and row["integrated_in"] == ""
        assert "an InterPro 110.0 entry" in row["rationale"] and "mined candidates" in row["rationale"] and checks[0].origin == "mined, group B"
        assert "member signatures: SSF57701" in checks[0].evidence
        # a PANTHER family InterPro integrates in another entry than the one the addition names stops the build, and so does one the
        # install does not hold at all
        wrong = [a for a in module.SIGNATURE_ADDITIONS if a.accession == "PTHR47785"]
        with pytest.raises(SystemExit, match=r"integrated in IPR000001"):
            module.signature_rows(install, {**entries, "PTHR47785": {**entries["PTHR47785"], "integrated": "IPR000001"}}, wrong)
        with pytest.raises(SystemExit, match=r"not a InterPro entry"):
            module.signature_rows(install, {}, pick("IPR036864"))

    def test_the_committed_known_regulators_can_be_reused_without_asking_uniprot(self):
        module = _builder()
        rows = module.committed_regulator_rows()
        assert len(rows) == 93 and sum(r["selection"] == "included" for r in rows) == 60

# --------------------------------------------------------------------------------------------------------------------
# The maintainer script's two decisions of card T331 (board decision 42), with the network replaced by canned answers


@functools.cache
def _builder():
    """``build_tf_resources.py`` loaded by path (a maintainer script nothing imports; the tests answer its network).
    Listed in ``sys.modules`` while it runs its body: its dataclasses read their module there."""
    name = "build_tf_resources_under_test"
    spec = importlib.util.spec_from_file_location(name, RESOURCES / "build_tf_resources.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


LOVE_SEQUENCE = "MSTQPLKRVLAS"


def _uniprot_love(accession: str, *, evidence: str) -> dict[str, Any]:
    """A UniProt search answer for a LovE entry whose FUNCTION comment carries ``evidence`` (an ECO code) from PubMed."""
    return {
        "primaryAccession": accession,
        "uniProtkbId": "LOVE_" + accession,
        "entryAudit": {"entryVersion": 78, "sequenceVersion": 1},
        "sequence": {"length": len(LOVE_SEQUENCE)},
        "genes": [{"geneName": {"value": "lovE"}}],
        "proteinDescription": {"recommendedName": {"fullName": {"value": "Transcriptional regulator LovE"}}},
        "organism": {"scientificName": "Aspergillus terreus", "taxonId": 33178},
        "comments": [
            {
                "commentType": "FUNCTION",
                "texts": [{"value": "Transcription factor that regulates the lov cluster", "evidences": [{"evidenceCode": evidence, "source": "PubMed", "id": "18414850"}]}],
            }
        ],
    }


@pytest.fixture
def love_builder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """The builder with the seed list cut to LovE and UniProt answering two entries without experimental evidence."""
    module = _builder()
    monkeypatch.setattr(module, "SEEDS", (module.Seed("LovE", ("lovE",), "pathway_specific"),))
    state = {"entries": [_uniprot_love("Q0C8L8", evidence="ECO:0000305"), _uniprot_love("Q9Y7D3", evidence="ECO:0000305")]}

    def answer(url: str, cache: Path) -> bytes:
        if url.startswith(module.UNIPROT_SEARCH):
            return json.dumps({"results": state["entries"]}).encode()
        accession = re.search(r"unisave/(\w+)\?", url).group(1)
        if "format=json" in url:
            return json.dumps({"results": [{"accession": accession, "entryVersion": 78, "sequenceVersion": 1}]}).encode()
        return f">sp|{accession}|LOVE\n{LOVE_SEQUENCE}\n".encode()

    monkeypatch.setattr(module, "_get", answer)
    return module, state, tmp_path


class TestTheBuilder:
    def test_the_decision_adds_love_with_its_citation_and_the_rule_leaves_the_other_entry_out(self, love_builder):
        module, _, cache = love_builder
        rows = {row["uniprot_acc"]: row for row in module.known_regulator_rows(cache)}
        assert rows["Q0C8L8"]["selection"] == "excluded" and rows["Q0C8L8"]["curation_status"] == "reviewed"
        love = rows["Q9Y7D3"]
        assert love["selection"] == "included" and love["curation_status"] == "confirmed"
        assert love["citation"] == "PMID:10334994;PMID:19781329" and "board decision 42" in love["reason"]
        assert love["seq_key"] == sequence_key(LOVE_SEQUENCE)  # pinned like a rule-kept entry
        assert love["entry_version"] == "78" and love["sequence_version"] == "1"

    def test_an_entry_the_rule_keeps_by_itself_is_not_overridden(self, love_builder, capsys):
        module, state, cache = love_builder
        state["entries"] = [_uniprot_love("Q9Y7D3", evidence="ECO:0000269")]
        (row,) = module.known_regulator_rows(cache)
        assert row["selection"] == "included" and row["curation_status"] == "reviewed"
        assert row["citation"] == "PMID:18414850" and row["reason"].startswith("the rule")
        assert "no longer adds it" in capsys.readouterr().err

    def test_an_addition_that_no_query_returns_stops_the_build(self, love_builder):
        module, state, cache = love_builder
        state["entries"] = [_uniprot_love("Q0C8L8", evidence="ECO:0000305")]
        with pytest.raises(SystemExit, match=r"Q9Y7D3"):
            module.known_regulator_rows(cache)

    def test_the_te_families_are_confirmed_and_the_rules_regulators_are_reviewed(self, love_builder):
        module, _, cache = love_builder
        pfam = {
            "PF00665": {"ID": "rve", "DE": "Integrase core domain", "TP": "Domain", "CL": "CL0219"},
            "PF03221": {"ID": "HTH_Tnp_Tc5", "DE": "Tc5 transposase DNA-binding domain", "TP": "Domain", "CL": ""},
            "PF11474": {"ID": "Telomerase_TEN", "DE": "Telomerase reverse transcriptase, TEN domain", "TP": "Domain", "CL": ""},
            "PF00096": {"ID": "zf-C2H2", "DE": "Zinc finger, C2H2 type", "TP": "Domain", "CL": ""},
        }
        kept, excluded = module.te_rows(pfam)
        assert [row["accession"] for row in kept] == ["PF00665", "PF03221"] and [a for a, _, _ in excluded] == ["PF11474"]
        assert {row["curation_status"] for row in kept} == {"confirmed"} == {module.TE_STATUS}
        assert module.RULE_REGULATOR_STATUS == "reviewed"
        # a row the rule judged is `reviewed` (kept or left out); only the row a decision added is confirmed
        regulators = module.known_regulator_rows(cache)
        assert {row["curation_status"] for row in regulators} == {"reviewed", "confirmed"}
        assert [row["uniprot_acc"] for row in regulators if row["curation_status"] == "confirmed"] == ["Q9Y7D3"]

    def test_ipr012340_is_the_pis_own_addition_and_only_it(self):
        module = _builder()
        row = {
            "accession": "IPR012340", "db": "InterPro", "source": "Shelest2017", "name_user": "Nucleic acid-binding, OB-fold",
            "tf_role_proposed": "conditional", "flags": "superfamily_suspected;enzyme_fold", "rationale": "OB-fold",
        }
        other = {**row, "accession": "IPR001138", "name_user": "Zn_cluster", "tf_role_proposed": "dbd", "flags": ""}
        entries = {
            "IPR012340": {"description": "Nucleic acid-binding, OB-fold", "type": "Homologous_superfamily", "integrated": ""},
            "IPR001138": {"description": "Zn(2)Cys(6) fungal-type DNA-binding domain", "type": "Domain", "integrated": ""},
        }
        out = {r["accession"]: r for r in module.validate([row, other], entries, {}, {})}
        assert out["IPR012340"]["source"] == "PI" and out["IPR001138"]["source"] == "Shelest2017"
        assert out["IPR012340"]["tf_role"] == "conditional" and out["IPR012340"]["curation_status"] == "confirmed"
        assert tuple(out["IPR001138"]) == TF_DOMAIN_COLUMNS and (out["IPR001138"]["replaces"], out["IPR001138"]["subfamilies"]) == ("", "")
        with pytest.raises(SystemExit, match="review PI_OWN_ADDITIONS"):
            module.validate([{**row, "source": "MycoCosm"}], entries, {}, {})

    def test_an_obsolete_row_is_written_under_its_valid_accession_in_the_workbooks_place(self):
        """T816: ``validate`` on a two-row workbook whose first accession the release no longer holds (the real IPR007087)."""
        module = _builder()
        pack = [
            {"accession": "IPR007087", "db": "InterPro", "source": "Shelest2017", "name_user": "Zinc finger, C2H2-type", "tf_role_proposed": "dbd", "flags": "", "rationale": "C2H2 zinc finger"},
            {"accession": "IPR001138", "db": "InterPro", "source": "Shelest2017", "name_user": "Zn_cluster", "tf_role_proposed": "dbd", "flags": "", "rationale": "Zn2Cys6"},
        ]  # fmt: skip
        entry = lambda description, database="InterPro", integrated="": {"description": description, "type": "Domain", "integrated": integrated, "database": database}  # noqa: E731
        entries = {
            "IPR001138": entry("Zn(2)Cys(6) fungal-type DNA-binding domain"), "IPR013087": entry("Zinc finger C2H2-type"),
            "IPR041697": entry("Zinc-finger C2H2-type 11"), "IPR022755": entry("Zinc finger, double-stranded RNA binding"),
            "IPR060750": entry("Tri6-like, C2H2 zinc finger domain"), "IPR020448": entry("Maltose fermentation regulatory protein, DNA-binding domain"),
            "PF13465": entry("Zinc-finger double domain", "Pfam"), "PF16622": entry("zinc-finger C2H2-type", "Pfam", "IPR041697"),
            **{signature: entry("member", "member", "IPR013087") for signature in ("SM00355", "PS00028", "PS50157", "PF00096", "PF13912")},
        }  # fmt: skip
        tree = {"IPR013087": ["IPR022755", "IPR060750"], "IPR001138": ["IPR020448"]}
        rows = module.validate(pack, entries, {}, tree)
        assert [(r["accession"], r["replaces"]) for r in rows] == [("IPR013087", "IPR007087"), ("IPR001138", "")]
        first = rows[0]
        assert (first["db"], first["status"], first["name_user"], first["current_name"]) == ("InterPro", "current", "Zinc finger, C2H2-type", "Zinc finger C2H2-type")
        # the Tri6-like finger is matched; the double-stranded RNA binding finger is left out (SUBFAMILIES_LEFT_OUT)
        assert first["match_accessions"] == "IPR013087;IPR041697;PF13465;IPR060750" and first["subfamilies"] == "IPR060750"
        assert first["issues"] == "obsolete_resolved;subfamilies_left_out" and first["tf_role"] == "dbd" and first["curation_status"] == "confirmed"
        # a row of the workbook that InterPro still holds matches through the entries below it too
        assert (rows[1]["match_accessions"], rows[1]["subfamilies"], rows[1]["issues"]) == ("IPR001138;IPR020448", "IPR020448", "name_differs")
        # a row that makes no transcription-factor call was not judged: a table that leaves one of its subfamilies out stops the build
        with pytest.raises(SystemExit, match="whose role makes no transcription-factor call"):
            module.validate([{**pack[0], "tf_role_proposed": "conditional"}], entries, {}, tree)
        assert first["rationale"] == "C2H2 zinc finger; the valid accession for IPR007087, which InterPro no longer holds (deleted 2017-02-23): the user's decision of 2026-11-20 (card T816)"
        # an accession the release holds again is no longer obsolete, and a valid accession that is already a row is not written twice
        with pytest.raises(SystemExit, match="IPR007087 is in InterPro 110.0: it is not deleted"):
            module.validate(pack, {**entries, "IPR007087": entry("back")}, {}, {})
        with pytest.raises(SystemExit, match="would name IPR013087 twice"):
            module.validate([*pack, {**pack[1], "accession": "IPR013087"}], entries, {}, {})


# --------------------------------------------------------------------------------------------------------------------
# Counts, tool runs, cache, failures


class TestTheRun:
    def test_the_counts_are_in_the_workbooks_layout(self, annotated):
        sample, _ = annotated
        workbook = read_workbook(RESOURCES / tf.WORKBOOK_FILE)
        table = _counts(sample, "bgc_genes")
        assert table[0] == ["list", "accession", "name", SAMPLE]
        # the workbook's 189 rows in its layout, then the 19 entries and signatures added after it (T779) on a sheet of their own;
        # T816: a row whose workbook accession InterPro no longer holds keeps its place and name and shows the valid accession
        assert [(row[0], row[1], row[2]) for row in table[1 : 1 + len(workbook)]] == [(w.sheet, RESOLVED.get(w.accession, w.accession), w.name) for w in workbook]
        assert not {row[1] for row in table[1:]} & set(RESOLVED)
        assert [row[:2] for row in table[1 + len(workbook) :]] == [[tf.ADDITIONS_SHEET, accession] for accession in ADDED]
        bgc = {row[1]: int(row[3]) for row in table[1:]}
        # the BGC genes: GliZ, AFUA_6G07230 and AFUA_6G03430 carry IPR001138
        assert bgc["IPR001138"] == 3 and bgc["PF00172"] == 2
        assert bgc["IPR000232"] == 0  # the HSF of AFUA_6G12522 lies outside the BGCs
        assert bgc["IPR007889"] == 1  # a discounted DBD still carries its entry
        # decision 41 (T316): InterProScan runs on the BGC proteins only (the three proteins outside the BGCs,
        # AFUA_6G07800's IPR001138 among them, are never searched), so a table of the run's genes would equal this one:
        # decision 48 (T401) dropped it, and a tree that still holds one loses it on its next run
        tables = sample / step_reports.BGC_ANNOTATE_TABLES_DIR
        assert [path.name for path in tables.iterdir()] == [f"{ANNOTATOR}.family_counts.bgc_genes.tsv"]
        assert not (tables / f"{ANNOTATOR}.family_counts.interproscan_run.tsv").exists()

    def test_a_table_of_an_earlier_run_goes_with_the_next_run(self, tmp_path, fixture_search):
        sample = _tree(tmp_path)
        _run(sample)
        stale = sample / step_reports.BGC_ANNOTATE_TABLES_DIR / f"{ANNOTATOR}.family_counts.interproscan_run.tsv"
        stale.write_text("list\taccession\tname\t" + SAMPLE + "\n", encoding="utf-8")  # what T276 to T331 wrote
        _run(sample)
        assert not stale.exists()
        assert (sample / step_reports.BGC_ANNOTATE_TABLES_DIR / f"{ANNOTATOR}.family_counts.bgc_genes.tsv").is_file()

    def test_interproscan_is_run_on_the_bgc_proteins_only(self, tmp_path, fixture_search):
        sample = _tree(tmp_path)
        fake = _fake()
        _run(sample, fake=fake)
        assert sorted(fake.chunks[0]) == sorted(tag for tags in BGCS.values() for tag in tags)
        assert not set(OUTSIDE) & set(fake.chunks[0])  # in the fixture's genome-wide run, never sent since decision 41

    def test_the_summary_says_what_was_called_and_found(self, annotated):
        sample, report = annotated
        summary = _summary(report)
        assert summary["candidates"] == {"conditional_only": 2, "tf": 6}
        assert summary["known_regulators"]["found"] == {"GliZ": ["AFUA_6G09630"]}
        assert summary["te_discounted"] == ["AFUA_6G09940"]
        assert summary["interproscan"]["genes_in_run"] == 9 and summary["interproscan"]["interpro_version"] == "110.0"
        # one counts table (decision 48, T401): the genes of the BGCs, not a second count of the run's
        carried = sum(1 for row in _counts(sample, "bgc_genes")[1:] if int(row[3]))
        assert summary["counts"] == {
            "bgc_genes": {"genes": 9, "entries_found": carried},
            "tables": [f"tables/{ANNOTATOR}.family_counts.bgc_genes.tsv"],
        }
        assert carried == 11  # the list's entries that carry a gene of the fixture's BGCs
        assert summary["rows_by_feature_type"]["tf_known_ortholog"] == {"gene_rows": 1, "genes": 1}

    def test_a_rerun_reads_the_cache_and_writes_the_same_bytes(self, tmp_path, fixture_search):
        sample = _tree(tmp_path)
        _run(sample)
        written = {
            path.name: path.read_bytes()
            for directory in (step_reports.BGC_ANNOTATE_EVIDENCE_DIR, step_reports.BGC_ANNOTATE_TABLES_DIR)
            for path in (sample / directory).iterdir()
        }
        assert FixtureSearch.calls == [9]
        fake = _fake()
        report = _run(sample, fake=fake)
        assert FixtureSearch.calls == [9]  # no DIAMOND run the second time
        assert fake.chunks == [] and fake.smips_runs == 0  # nor any InterProScan task
        assert report.metadata["cache"][ANNOTATOR]["proteins_from_cache"] == 9
        again = {
            path.name: path.read_bytes()
            for directory in (step_reports.BGC_ANNOTATE_EVIDENCE_DIR, step_reports.BGC_ANNOTATE_TABLES_DIR)
            for path in (sample / directory).iterdir()
        }
        assert again == written and len(written) == 3  # the two evidence tables (interproscan_ingest's too), the counts
        assert (sample / step_reports.BGC_ANNOTATE_RAW_DIR / ANNOTATOR).is_dir()

    def test_the_tables_go_when_the_annotator_is_not_run(self, tmp_path, fixture_search):
        sample = _tree(tmp_path)
        _run(sample)
        scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
        run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [], cpus=1)
        assert not list((sample / step_reports.BGC_ANNOTATE_TABLES_DIR).iterdir())

    def test_a_protein_the_run_lacks_fails_the_annotator(self, tmp_path, fixture_search):
        sample = _tree(tmp_path)
        report = _run(sample, fake=_fake(drop=["AFUA_6G12150"]))
        maker = next(run for run in report.tool_runs if run.annotator == "interproscan_ingest")
        assert maker.status == "failed" and "AFUA_6G12150" in maker.reason
        runs = [run for run in report.tool_runs if run.annotator == ANNOTATOR]
        assert {run.status for run in runs} == {"failed"} and "did not make it in this run" in runs[0].reason
        assert not (sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).exists()
        assert not (sample / step_reports.BGC_ANNOTATE_TABLES_DIR).exists() or not list((sample / step_reports.BGC_ANNOTATE_TABLES_DIR).iterdir())

    def test_no_interproscan_run(self, tmp_path, fixture_search):
        sample = _tree(tmp_path)
        report = _run(sample, maker=False)
        (run,) = [run for run in report.tool_runs if run.annotator == ANNOTATOR]
        assert run.status == "failed" and "interproscan_ingest makes earlier in the same BGC Annotate run" in run.reason

    def test_a_list_change_is_a_new_cache_key(self, tmp_path, fixture_search, monkeypatch):
        sample = _tree(tmp_path)
        first = _run(sample).metadata["cache"][ANNOTATOR]["cache_key"]
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "tf_known_ortholog_min_identity", 0.5)
        second = _run(sample).metadata["cache"][ANNOTATOR]["cache_key"]
        assert first != second


# --------------------------------------------------------------------------------------------------------------------
# The known-regulator database


def _install(root: Path, monkeypatch: pytest.MonkeyPatch, *, sequences: dict[str, str] | None = None) -> None:
    """A synthetic installation of the database: the manifest, a FASTA of ``sequences`` (default: made-up sequences
    whose keys are written into a patched list) and a stand-in .dmnd file."""
    monkeypatch.setenv("FUNSUITE_TF_KNOWN_REGULATORS_DIR", str(root))
    monkeypatch.setattr(known, "diamond_version", lambda limit: "2.2.8")  # T487: the pre-flight probes the runtime's version
    root.mkdir(parents=True, exist_ok=True)
    regulators = known.load_known_regulators()
    sequences = sequences or {r.accession: f"M{'A' * (10 + i)}K" for i, r in enumerate(regulators)}
    patched = tuple(
        known.KnownRegulator(**{**r.__dict__, "seq_key": sequence_key(sequences[r.accession])}) for r in regulators
    )
    monkeypatch.setattr(known, "load_known_regulators", lambda: patched)
    fasta = root / known.FASTA_FILE
    fasta.write_text("".join(f">{acc}\n{seq}\n" for acc, seq in sequences.items()), encoding="utf-8")
    (root / known.DATABASE_FILE).write_bytes(b"stand-in")
    manifest = {
        "list_sha256": known.list_sha256(),
        "fasta_sha256": hashlib.sha256(fasta.read_bytes()).hexdigest(),
        "database_sha256": hashlib.sha256(b"stand-in").hexdigest(),
        "entries": len(regulators),
        "diamond_version": "2.2.8",
    }
    (root / known.MANIFEST_FILE).write_text(json.dumps(manifest), encoding="utf-8")


class TestTheDatabase:
    def test_not_installed_says_what_to_run(self, tmp_path, monkeypatch):
        monkeypatch.setenv("FUNSUITE_TF_KNOWN_REGULATORS_DIR", str(tmp_path / "none"))
        monkeypatch.setattr(known, "diamond_problem", lambda: None)
        health = known.check_tf_known_regulators_health()
        assert health["ready"] is False and "funsuite setup --tools tf_known_regulators" in health["errors"][0]
        assert "FUNSUITE_TF_KNOWN_REGULATORS_DIR names this directory" in health["errors"][0]

    def test_an_installation_of_this_list_is_ready(self, tmp_path, monkeypatch):
        monkeypatch.setattr(known, "diamond_problem", lambda: None)
        _install(tmp_path / "db", monkeypatch)
        health = known.check_tf_known_regulators_health()
        assert health["ready"] is True and health["errors"] == [] and health["entries"] == 60

    def test_a_runtime_diamond_other_than_the_one_that_built_the_database_is_refused(self, tmp_path, monkeypatch):
        """T487 (row A17): the manifest's ``diamond_version`` must be the version the runtime prints."""
        monkeypatch.setattr(known, "diamond_problem", lambda: None)
        _install(tmp_path / "db", monkeypatch)
        monkeypatch.setattr(known, "diamond_version", lambda limit: "2.2.9")
        health = known.check_tf_known_regulators_health()
        error = next(e for e in health["errors"] if "DIAMOND" in e)
        assert not health["ready"] and "built with DIAMOND 2.2.8" in error and "is 2.2.9" in error
        assert "funsuite setup --tools tf_known_regulators" in error
        monkeypatch.setattr(known, "diamond_version", lambda limit: "2.2.8")
        path = tmp_path / "db" / known.MANIFEST_FILE
        path.write_text(json.dumps({k: v for k, v in json.loads(path.read_text()).items() if k != "diamond_version"}))
        assert "record no DIAMOND version" in " ".join(known.check_tf_known_regulators_health()["errors"])

    def test_a_changed_file_or_another_list_is_refused(self, tmp_path, monkeypatch):
        monkeypatch.setattr(known, "diamond_problem", lambda: None)
        _install(tmp_path / "db", monkeypatch)
        fasta = tmp_path / "db" / known.FASTA_FILE
        fasta.write_text(fasta.read_text() + ">EXTRA\nMKV\n", encoding="utf-8")
        assert "is not the file its manifest records" in known.check_tf_known_regulators_health()["errors"][0]
        _install(tmp_path / "db2", monkeypatch)
        manifest = json.loads((tmp_path / "db2" / known.MANIFEST_FILE).read_text())
        manifest["list_sha256"] = "0" * 64
        (tmp_path / "db2" / known.MANIFEST_FILE).write_text(json.dumps(manifest))
        assert "another list of known regulators" in known.check_tf_known_regulators_health()["errors"][0]

    def test_a_fasta_that_holds_other_sequences_than_the_pinned_ones_is_refused(self, tmp_path, monkeypatch):
        monkeypatch.setattr(known, "diamond_problem", lambda: None)
        _install(tmp_path / "db", monkeypatch)  # the manifest agrees with the files ...
        pinned = known.load_known_regulators()
        other = tuple(known.KnownRegulator(**{**r.__dict__, "seq_key": "0" * 64}) for r in pinned)
        monkeypatch.setattr(known, "load_known_regulators", lambda: other)  # ... but the list pins other sequences
        errors = known.check_tf_known_regulators_health()["errors"]
        assert "does not hold exactly the 60 pinned sequences" in errors[0]

    def test_no_diamond_is_a_preflight_failure(self, tmp_path, monkeypatch):
        _install(tmp_path / "db", monkeypatch)
        monkeypatch.delenv("FUNSUITE_MIBIG_BLAST_ENV", raising=False)
        monkeypatch.setattr(known, "resolve_binary", lambda name: None)
        health = known.check_tf_known_regulators_health()
        assert health["ready"] is False and "FUNSUITE_MIBIG_BLAST_ENV" in health["errors"][0]

    def test_a_download_whose_sequence_is_not_the_pinned_one_is_refused(self, monkeypatch):
        regulator = known.load_known_regulators()[0]

        class Answer:
            def __init__(self, text: str) -> None:
                self.text = text

            def read(self) -> bytes:
                return self.text.encode()

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        monkeypatch.setattr(known.urllib.request, "urlopen", lambda request, timeout: Answer(f">sp|{regulator.accession}|X\nMKVLAAG\n"))
        with pytest.raises(RuntimeError, match="sequence key .* the list pins"):
            known._download_entry(regulator)
        monkeypatch.setattr(known.urllib.request, "urlopen", lambda request, timeout: Answer(">sp|P00000|X\nMKV\n"))
        with pytest.raises(RuntimeError, match="did not answer with the FASTA"):
            known._download_entry(regulator)

    def test_the_diamond_command_and_its_table(self, tmp_path):
        command = known.blastp_command("diamond", tmp_path / "db.dmnd", tmp_path / "q.faa", tmp_path / "out.tsv", tmp_path, 3)
        assert command[:2] == ["diamond", "blastp"] and "--very-sensitive" in command
        assert command[command.index("--max-target-seqs") + 1] == "0" and command[command.index("--threads") + 1] == "3"
        assert command[command.index("--outfmt") + 1 : command.index("--outfmt") + 2 + len(known.DIAMOND_COLUMNS)] == ["6", *known.DIAMOND_COLUMNS]
        hits = known.parse_hits((FIXTURE / "diamond_known_regulators.tsv").read_text(encoding="utf-8"))
        assert len(hits) == 3 and {h["sseqid"] for h in hits} == {"Q4WMK0", "Q01981", "W7LKW1"}
        with pytest.raises(ValueError, match="columns"):
            known.parse_hits("a\tb\n")


# --------------------------------------------------------------------------------------------------------------------
# Wiring


def test_the_annotator_is_built_default_and_reads_interproscan_ingests_run():
    assert ANNOTATORS[ANNOTATOR] is TranscriptionFactors
    assert ANNOTATOR in default_annotator_names()
    assert TranscriptionFactors.reads_bgc_mining_tools == () and TranscriptionFactors.reads_runs == ("interproscan",)
    assert annotators_for_bgc_mining(["antismash"]) == default_annotator_names()
    assert annotators_for_bgc_mining([]) == [name for name in default_annotator_names() if name != "antismash_harvest"]
    assert "tf_known_regulators" in annotator_tools(None)


def test_the_workflow_lists_the_annotator():
    common = (REPO_ROOT / "workflow" / "rules" / "common.smk").read_text(encoding="utf-8")
    assert '"transcription_factors": ("interproscan",),' in common
    for config in ("config/config.yaml", ".tests/integration/config/config.yaml"):
        assert '- "transcription_factors"' in (REPO_ROOT / config).read_text(encoding="utf-8"), config


def test_setup_installs_and_verifies_the_known_regulators():
    from funsuite_bgc_np.setup_tools import KNOWN_TOOLS, SETUP_STEP_BY_TOOL

    assert "tf_known_regulators" in KNOWN_TOOLS
    assert SETUP_STEP_BY_TOOL["tf_known_regulators"].helpers == ("mibig_blast",)


@pytest.mark.integration
def test_the_installed_interpro_110_agrees_with_the_resolution_fixture():
    """With InterProScan 6.0.3.0 installed (``funsuite setup --tools interproscan``), its InterPro 110.0 catalogue gives the
    catalogue's columns of ``interpro_110_resolution.tsv``, so the unit test above reads the release itself. The ``parent``
    column is the release's hierarchy file, which no install holds: the build script pins that file by size and sha256."""
    from funsuite_bgc_np.interproscan import interproscan_dir

    entries_file = interproscan_dir() / "data" / "interpro" / "110.0" / "entries.json"
    if not entries_file.is_file():
        pytest.skip(f"InterPro 110.0 is not installed ({entries_file}): funsuite setup --tools interproscan")
    spec = importlib.util.spec_from_file_location("trim_interpro_resolution", FIXTURE / "trim_interpro_resolution.py")
    assert spec and spec.loader
    trim = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(trim)
    fixture = _interpro_110_resolution()
    obsolete, through = trim.wanted(RESOURCES / tf.TF_DOMAINS_FILE, {a: row["parent"] for a, row in fixture.items() if row["parent"]})
    assert len(obsolete) == 6 and [*obsolete, *through] == list(fixture)  # the fixture's own hierarchy gives the fixture's accessions again
    expected = trim.rows_for(json.loads(entries_file.read_text(encoding="utf-8")), obsolete, through)
    assert expected == [{column: row[column] for column in trim.CATALOGUE_COLUMNS} for row in fixture.values()]


@pytest.mark.integration
def test_the_installed_member_releases_hold_the_four_signatures_of_the_list():
    """With InterProScan 6.0.3.0 installed, the maintainer script's check of the four CDD and PANTHER signatures passes on it and
    gives the committed rows (a different CDD or PANTHER release, or InterPro catalogue, fails here and in the script)."""
    from funsuite_bgc_np.interproscan import interproscan_dir

    install = interproscan_dir()
    entries_file = install / "data" / "interpro" / "110.0" / "entries.json"
    if not entries_file.is_file() or not (install / "funsuite_install.json").is_file():
        pytest.skip(f"InterProScan 6.0.3.0 is not installed ({install}): funsuite setup --tools interproscan")
    module = _builder()
    # the hierarchy below the entries of the list is the fixture's (the install holds none): an added InterPro entry matches through its subfamilies (T816)
    rows, _ = module.signature_rows(install, json.loads(entries_file.read_text(encoding="utf-8")), tree=_hierarchy()[0])
    with open(RESOURCES / tf.TF_DOMAINS_FILE, encoding="utf-8", newline="") as handle:
        committed = [row for row in csv.DictReader(handle, delimiter="\t")][189:]
    assert rows == committed and [row["subfamilies"] for row in rows if row["subfamilies"]] == ["IPR016374;IPR016375", "IPR049523;IPR058607"]


@pytest.mark.integration
def test_the_real_database_answers_like_the_fixture(tmp_path):
    """With the database installed (``funsuite setup --tools tf_known_regulators``) and DIAMOND reachable, the real
    search of the fixture's proteins gives the fixture's table."""
    health = known.check_tf_known_regulators_health()
    if not health["ready"]:
        pytest.skip("the known-regulator database is not installed: " + "; ".join(health["errors"]))
    query = tmp_path / "query.faa"
    query.write_text("".join(f">{sequence_key(seq)}\n{seq}\n" for seq in _proteins().values()), encoding="utf-8")
    hits, _ = known.KnownRegulatorSearch().search(query, tmp_path, 2, TimeLimit.fixed("diamond", 300, "test"))
    expected = known.parse_hits((FIXTURE / "diamond_known_regulators.tsv").read_text(encoding="utf-8"))
    key = lambda h: (h["qseqid"], h["sseqid"])  # noqa: E731
    assert sorted(hits, key=key) == sorted(expected, key=key)
