"""BGC Annotate: CUPP groups with the CUPP 2023 release, an opt-in annotator (T339; ``docs/bgc_annotate.md`` §4.1, §5,
§8, §9 and §24; board decision 42, option A).

``funsuite setup --tools cupp`` (:mod:`funsuite_bgc_np.cupp`) downloads the CUPP 2023 release of Zenodo record 23248714,
checks it (size, Zenodo's md5, the pinned sha256) and installs its two Unix binaries, its 2023.1 library and meta file,
readme and licences, each checked against its pinned size and sha256; the annotator ``cupp``
(:mod:`funsuite_bgc_np.bgc_annotate.cupp_groups`), off unless asked for, runs ``cupp`` on every protein of the consolidated
BGCs and writes a ``cupp_group`` row for each annotation CUPP marks significant.

These tests read real data (``tests/fixtures/annotation/cupp/``, README there): CUPP 4.0.0's own table for the thirteen
BGC proteins of ``tests/fixtures/annotation/dbcan/proteins.fasta``. The unit tier runs no CUPP: a small installation is
built from a synthetic archive with the real installer, and its "binary" is a stand-in script that answers ``--version``
and writes the fixture's table where the real one would (``installed``); the integration tests at the end run the real
one.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import platform
import sys
import tarfile
from pathlib import Path
from typing import Any

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np import cupp as cp
from funsuite_bgc_np import step_reports
from funsuite_bgc_np.annotation_contract import sequence_key
from funsuite_bgc_np.bgc_annotate import (
    ANNOTATORS,
    default_annotator_names,
    load_scope,
    opt_in_annotator_names,
    resolve_annotators,
    run_bgc_annotate,
    with_opt_in,
)
from funsuite_bgc_np.bgc_annotate import cupp_groups as annotator
from funsuite_bgc_np.bgc_annotate.cupp_groups import ANNOTATOR, Cupp, compare_with_dbcan, run_cupp_groups
from funsuite_bgc_np.bgc_annotate.runner import NOT_REQUESTED_REASON, OPT_IN_NOT_REQUESTED_REASON
from funsuite_bgc_np.consolidation.models import BgcAnnotateReport
from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS, TOOL_TIMEOUTS_MIN
from funsuite_bgc_np.reporting import TimeLimit

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "annotation" / "cupp"
PROTEINS = REPO_ROOT / "tests" / "fixtures" / "annotation" / "dbcan" / "proteins.fasta"
BGCS_FILE = REPO_ROOT / "tests" / "fixtures" / "annotation" / "dbcan" / "bgcs.json"
TABLE = FIXTURE / cp.TABLE_FILE
SAMPLE = "NC_007199.1"


def fresh_limit() -> TimeLimit:
    """A ten-minute limit that starts now. A limit made when the module is imported starts at collection, so it
    ends ten minutes into the test session whatever the test does."""
    return TimeLimit.fixed("test", 600, "test")


COMMON_SMK = REPO_ROOT / "workflow" / "rules" / "common.smk"

GH75, GT31, GH3, GH16, AA9, GH18, AA7_FMQ, AA7, NO_HIT = (
    "AFUA_6G00500",
    "AFUA_6G00520",
    "AFUA_6G03570",
    "AFUA_6G08510",
    "AFUA_6G09540",
    "AFUA_6G09780",
    "AFUA_6G12070",
    "AFUA_6G14050",
    "AFUA_6G00380",
)


def _proteins() -> dict[str, str]:
    return {r.id: str(r.seq) for r in SeqIO.parse(str(PROTEINS), "fasta")}


def _key(tag: str) -> str:
    return sequence_key(_proteins()[tag])


def _tree(root: Path) -> Path:
    """A BGC Mining report and GenBank of the dbCAN fixture's BGCs (synthetic coordinates; the annotator reads the proteins)."""
    bgcs: dict[str, list[str]] = json.loads(BGCS_FILE.read_text(encoding="utf-8"))
    sample = root / SAMPLE
    (sample / "consolidated").mkdir(parents=True, exist_ok=True)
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


# --------------------------------------------------------------------------------------------------------------------
# A small installation made by the real installer from a synthetic archive, with a stand-in binary

#: The stand-in ``cupp``: ``--version`` answers ``CUPP $FAKE_CUPP_VERSION`` (4.0.0); a run appends its arguments to
#: ``$FAKE_CUPP_CALLS`` and writes ``$FAKE_CUPP_TABLE`` as ``<--cwd>/<query file name>.tsv``, where the real one writes it.
FAKE_BINARY = """#!/bin/sh
if [ "$1" = "--version" ]; then echo "CUPP ${FAKE_CUPP_VERSION:-4.0.0}"; exit 0; fi
echo "$@" >> "$FAKE_CUPP_CALLS"
query=""; out=""
while [ $# -gt 0 ]; do
  case "$1" in
    --query) query="$2"; shift 2;;
    --cwd) out="$2"; shift 2;;
    *) shift;;
  esac
done
cp "$FAKE_CUPP_TABLE" "$out/$(basename "$query").tsv"
echo "### Annotation Complete: $query" > "$out/$(basename "$query").log"
"""


def _keyed_table(path: Path) -> Path:
    """The fixture's table with each locus tag replaced by its protein's sequence key (the annotator's query names)."""
    text = TABLE.read_text(encoding="utf-8")
    for tag in _proteins():
        text = text.replace(f"\t{tag}\t", f"\t{_key(tag)}\t")
    path.write_text(text, encoding="utf-8")
    return path


def _archive(contents: dict[str, bytes], path: Path) -> Path:
    with tarfile.open(path, "w:gz") as tar:
        for member, data in contents.items():
            info = tarfile.TarInfo(member)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return path


def _digests(data: bytes) -> tuple[int, str, str]:
    return len(data), hashlib.md5(data).hexdigest(), hashlib.sha256(data).hexdigest()


@pytest.fixture
def pins(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """The pins of a synthetic release: every installed file small, the archive holding them (and one file that is not
    installed), and this host mapped to the macOS binary path."""
    contents = {
        path: (FAKE_BINARY.encode() if path in cp.EXECUTABLES else f"{path} of the test release\n".encode())
        for path in cp.INSTALLED_FILES
    }
    members = {member: contents[path] for path, (member, _size, _sha) in cp.INSTALLED_FILES.items()}
    members["CUPP_2023/examples/protein.faa"] = b">x\nMK\n"
    archive = _archive(members, tmp_path / "release.tar.gz")
    data = archive.read_bytes()
    monkeypatch.setattr(
        cp,
        "INSTALLED_FILES",
        {path: (member, len(contents[path]), hashlib.sha256(contents[path]).hexdigest()) for path, (member, _s, _h) in cp.INSTALLED_FILES.items()},
    )
    monkeypatch.setattr(cp, "ARCHIVE", _digests(data))
    monkeypatch.setitem(cp.BINARIES, (platform.system(), platform.machine()), "bin/x86_64-apple-darwin/cupp")
    root = tmp_path / "assets" / "cupp"
    monkeypatch.setenv("FUNSUITE_CUPP_DIR", str(root))
    return {"archive": archive, "data": data, "root": root, "contents": contents}


@pytest.fixture
def installed(pins, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The synthetic release installed by :func:`cupp.bootstrap_cupp` (the archive placed where setup downloads it), and
    the stand-in binary's table and call log."""
    root = pins["root"]
    root.mkdir(parents=True)
    (root / cp.ARCHIVE_NAME).write_bytes(pins["data"])
    cp.bootstrap_cupp()
    monkeypatch.setenv("FAKE_CUPP_TABLE", str(_keyed_table(tmp_path / "keyed.tsv")))
    monkeypatch.setenv("FAKE_CUPP_CALLS", str(tmp_path / "calls.txt"))
    return root


def _calls(tmp_path: Path) -> list[str]:
    path = tmp_path / "calls.txt"
    return path.read_text(encoding="utf-8").splitlines() if path.is_file() else []


def _run(sample: Path, names: list[str] | None = None, cpus: int = 2) -> BgcAnnotateReport:
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, resolve_annotators(names or [ANNOTATOR]), cpus=cpus)


def _table(sample: Path) -> list[dict[str, Any]]:
    with open(sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR), encoding="utf-8", newline="") as handle:
        return [{**row, "qualifiers": json.loads(row["qualifiers"])} for row in csv.DictReader(handle, delimiter="\t")]


# --------------------------------------------------------------------------------------------------------------------
# The pins


class TestThePins:
    def test_the_release_is_the_2023_zenodo_record_with_its_own_checksum(self):
        # Zenodo record 23248714's metadata (read 2026-10-21): one file, CUPP_2023.tar.gz, 373,084,597 bytes, this md5
        assert (cp.ZENODO_RECORD, cp.ARCHIVE_NAME) == ("23248714", "CUPP_2023.tar.gz")
        assert cp.ARCHIVE[:2] == (373_084_597, "91ab072e9eebac0db6b69dbc67b98d64") and len(cp.ARCHIVE[2]) == 64
        assert cp.ARCHIVE_URL == "https://zenodo.org/api/records/23248714/files/CUPP_2023.tar.gz/content"
        assert (cp.CUPP_VERSION, cp.LIBRARY_VERSION) == ("4.0.0", "2023.1")

    def test_every_installed_file_is_a_member_with_a_pinned_size_and_sha256(self):
        assert set(cp.INSTALLED_FILES) == {
            "bin/x86_64-apple-darwin/cupp",
            "bin/x86_64-unknown-linux-gnu/cupp",
            cp.LIBRARY_FILE,
            cp.META_FILE,
            "readme.md",
            "LICENSE-MIT",
            "LICENSE-APACHE",
            "LICENSE-MPL",
        }
        assert cp.INSTALLED_FILES[cp.LIBRARY_FILE][1] == 1_773_329_978
        for member, size, digest in cp.INSTALLED_FILES.values():
            assert member.startswith("CUPP_2023/") and ".." not in member and size > 0 and len(digest) == 64
        assert cp.EXECUTABLES == {"bin/x86_64-apple-darwin/cupp", "bin/x86_64-unknown-linux-gnu/cupp"}

    def test_each_platform_has_the_x86_64_build_upstream_ships_or_none(self):
        assert cp.platform_binary("Darwin", "arm64") == cp.platform_binary("Darwin", "x86_64") == "bin/x86_64-apple-darwin/cupp"
        assert cp.platform_binary("Linux", "x86_64") == "bin/x86_64-unknown-linux-gnu/cupp"
        assert cp.platform_binary("Linux", "aarch64") is None and cp.platform_binary("Windows", "AMD64") is None

    def test_the_options_are_the_defaults_cupp_help_states_and_a_constant_of_the_code(self):
        # `cupp --help` of the pinned binary: --eratio 0.01, --posthreshold 0.2, --domainmin 16, --overlap 0.4,
        # --cratio 0.5, --cuppconfidence 5.0, --subfamilyconfidence 3.0; TABS writes the table without the FASTA
        assert TOOL_DEFAULTS["cupp"] == {
            "eratio": 0.01,
            "posthreshold": 0.2,
            "domainmin": 16,
            "overlap": 0.4,
            "cratio": 0.5,
            "cuppconfidence": 5.0,
            "subfamilyconfidence": 3.0,
            "output": "TABS",
        }
        assert "cupp" in FIXED_SECTIONS and TOOL_TIMEOUTS_MIN["cupp"] == 1440
        command = cp.cupp_command("cupp", "q.faa", "out", "lib.lib", 3)
        assert command[:7] == ["cupp", "--query", "q.faa", "--library", "lib.lib", "--cwd", "out"]
        assert command[-2:] == ["--nproc", "3"] and command[command.index("--output") + 1] == "TABS"
        assert command[command.index("--cuppconfidence") + 1] == "5" and command[command.index("--domainmin") + 1] == "16"
        assert cp.display_command(2)[cp.display_command(2).index("--library") + 1] == f"<cupp>/{cp.LIBRARY_FILE}"


# --------------------------------------------------------------------------------------------------------------------
# The table


class TestTheTable:
    def test_the_fixture_is_read_in_cupps_own_layout(self):
        table = cp.read_table(TABLE)
        assert (table.version, table.library_version, table.meta_version) == ("4.0.0", "2023.1", "2023.1")
        assert len(table.lines) == 10 and sum(line.significant for line in table.lines) == 7
        gh18 = [line for line in table.lines if line.query == GH18]
        assert [(line.group, line.significant, line.start, line.end) for line in gh18] == [
            ("GH18:45.1", True, 221, 442),
            ("GH18:35.1", False, 183, 233),
            ("GH18:58.1", False, 82, 233),
        ]
        assert gh18[0].ec_best == ("GH18:3.2.1.14",) and gh18[0].below == () and gh18[0].length == 969
        assert gh18[1].ec_best == ("GH18:3.2.1.14",) and gh18[1].below == ("CUPP_Group", "EC_Best")
        gh16 = next(line for line in table.lines if line.query == GH16)
        assert (gh16.family, gh16.branch, gh16.score, gh16.subfamily_best, gh16.ec_best, gh16.covered) == (
            "GH16",
            "GH16*0",
            183.329,
            ("GH16_18",),
            (),
            87,
        )
        assert [line.group for line in table.lines if line.query == AA7] == ["AA7:17.1"]
        assert not next(line for line in table.lines if line.query == AA7).significant

    @pytest.mark.parametrize(
        ("value", "parts", "marked"),
        [
            ("", (), False),
            ("GH18:3.2.1.14", ("GH18:3.2.1.14",), False),
            ("GH43:3.2.1.37-GH43:3.2.1.55", ("GH43:3.2.1.37", "GH43:3.2.1.55"), False),
            ("!AA3_2", ("AA3_2",), True),
            ("GH5:3.2.1.--GH5:3.2.1.4", ("GH5:3.2.1.-", "GH5:3.2.1.4"), False),
            ("Unk", ("Unk",), False),
        ],
    )
    def test_a_field_is_split_where_cupp_joins_values(self, value, parts, marked):
        assert cp._split(value) == (parts, marked)

    @pytest.mark.parametrize(
        ("edit", "says"),
        [
            (lambda text: text.replace("#Significant\tAccession", "#Significant\tQuery"), "is not CUPP 4.0.0's"),
            (lambda text: text.replace("\t83\t219\t", "\t83\t"), "a line of 13 columns"),
            (lambda text: text.replace("# Library file version: 2023.1\n", ""), "no '# Library file version:' line"),
            (lambda text: text.replace("\n\tAFUA_6G00500", "\n?\tAFUA_6G00500"), "neither empty nor"),
            (lambda text: text.replace("\t83\t219\t", "\t219\t83\t"), "is not a 1-based range"),
            (lambda text: text.replace("\t83.758\t", "\tmany\t"), "is not a number"),
        ],
    )
    def test_a_table_of_another_layout_is_refused(self, tmp_path, edit, says):
        path = tmp_path / "t.tsv"
        path.write_text(edit(TABLE.read_text(encoding="utf-8")), encoding="utf-8")
        with pytest.raises(cp.CuppError, match=says.replace("(", r"\(").replace(")", r"\)")):
            cp.read_table(path)

    def test_no_table_is_an_error(self, tmp_path):
        with pytest.raises(cp.CuppError, match="CUPP wrote no"):
            cp.read_table(tmp_path / "query.faa.tsv")


# --------------------------------------------------------------------------------------------------------------------
# Setup and pre-flight


class TestSetup:
    def test_without_an_installation_the_preflight_names_setup(self, pins):
        health = cp.check_cupp_health()
        assert health["ready"] is False and any("funsuite setup --tools cupp" in error for error in health["errors"])
        assert any("FUNSUITE_CUPP_DIR names this directory" in error for error in health["errors"])

    def test_setup_checks_the_archive_installs_every_file_and_writes_the_manifest(self, installed, pins):
        root = installed
        assert not (root / cp.ARCHIVE_NAME).exists() and cp.asset_problems(root) == []
        for path, (_member, size, digest) in cp.INSTALLED_FILES.items():
            assert (root / path).stat().st_size == size and cp.sha256_of(root / path) == digest
        assert os.access(root / "bin/x86_64-apple-darwin/cupp", os.X_OK) and not os.access(root / "readme.md", os.X_OK)
        assert not (root / "examples").exists() and not list(root.rglob("*.part"))
        manifest = json.loads((root / cp.MANIFEST_FILE).read_text())
        assert manifest == {**cp.pinned_manifest(), "files": manifest["files"]} and set(manifest["files"]) == set(cp.INSTALLED_FILES)
        health = cp.check_cupp_health()
        assert health["ready"] is True and health["version"] == "4.0.0" and health["errors"] == []
        cp.bootstrap_cupp()  # complete: kept, nothing downloaded or written again
        assert not (root / cp.ARCHIVE_NAME).exists()

    def test_setup_downloads_the_archive_when_none_is_there(self, pins, monkeypatch):
        seen: list[str] = []

        def urlopen(request, timeout):
            seen.append(request.full_url)
            return io.BytesIO(pins["data"])

        monkeypatch.setattr(cp.urllib.request, "urlopen", urlopen)
        cp.bootstrap_cupp()
        assert seen == [cp.ARCHIVE_URL] and cp.asset_problems() == []

    @pytest.mark.parametrize("damage", ["truncated", "another"])
    def test_a_download_that_is_not_the_pinned_archive_installs_nothing(self, pins, monkeypatch, damage):
        data = pins["data"][:-10] if damage == "truncated" else pins["data"][:-1] + bytes([pins["data"][-1] ^ 1])
        monkeypatch.setattr(cp.urllib.request, "urlopen", lambda request, timeout: io.BytesIO(data))
        with pytest.raises(cp.CuppError, match="nothing was installed"):
            cp.bootstrap_cupp()
        root = pins["root"]
        assert not (root / cp.MANIFEST_FILE).exists() and not list(root.rglob("*.part")) and not (root / cp.ARCHIVE_NAME).exists()

    def test_a_member_that_is_not_the_pinned_file_fails_and_leaves_nothing_of_it(self, pins, monkeypatch):
        root = pins["root"]
        root.mkdir(parents=True)
        (root / cp.ARCHIVE_NAME).write_bytes(pins["data"])
        files = dict(cp.INSTALLED_FILES)
        member, size, _digest = files["readme.md"]
        files["readme.md"] = (member, size, "0" * 64)
        monkeypatch.setattr(cp, "INSTALLED_FILES", files)
        with pytest.raises(cp.CuppError, match="readme.md of .* has sha256"):
            cp.bootstrap_cupp()
        assert not (root / "readme.md").exists() and not (root / cp.MANIFEST_FILE).exists()

    def test_the_preflight_refuses_another_release_a_short_file_or_another_version(self, installed, monkeypatch):
        root = installed
        manifest = json.loads((root / cp.MANIFEST_FILE).read_text())
        (root / cp.MANIFEST_FILE).write_text(json.dumps({**manifest, "library_version": "2020.1"}))
        assert "another library version" in cp.asset_problems(root)[0]
        (root / cp.MANIFEST_FILE).write_text(json.dumps(manifest))
        (root / cp.META_FILE).write_bytes(b"short")
        assert "not the pinned" in cp.asset_problems(root)[0]
        (root / cp.META_FILE).write_bytes(next(v for k, v in installed_contents(root).items() if k == cp.META_FILE))
        monkeypatch.setenv("FAKE_CUPP_VERSION", "4.1.0")
        health = cp.check_cupp_health()
        assert health["ready"] is False and "CUPP 4.1.0" in health["errors"][0] and "4.0.0 is pinned" in health["errors"][0]

    def test_a_platform_with_no_build_is_named(self, installed, monkeypatch):
        monkeypatch.setattr(cp, "BINARIES", {})
        health = cp.check_cupp_health()
        assert health["ready"] is False and "ships x86_64 builds for macOS and Linux only" in health["errors"][0]
        assert "softwareupdate --install-rosetta" in health["errors"][0]

    def test_the_setup_step_and_the_wiring(self):
        from funsuite_bgc_np.setup_envs import TOOL_ENVS
        from funsuite_bgc_np.setup_tools import KNOWN_TOOLS, SETUP_STEP_BY_TOOL

        step = SETUP_STEP_BY_TOOL["cupp"]
        assert step.requires == () and step.env is None and step.helpers == () and step.licensed is False
        assert "cupp" in KNOWN_TOOLS and "cupp" not in TOOL_ENVS  # a self-contained binary: no conda environment
        assert Cupp.required_tools == ("cupp", "enzyme") and Cupp.reads_rows == ("dbcan",) and Cupp.cpus_per_chunk is None


def installed_contents(root: Path) -> dict[str, bytes]:
    """What the synthetic release installs (the test content of each file)."""
    return {path: (FAKE_BINARY.encode() if path in cp.EXECUTABLES else f"{path} of the test release\n".encode()) for path in cp.INSTALLED_FILES}


# --------------------------------------------------------------------------------------------------------------------
# The rows


@pytest.fixture
def annotated(tmp_path: Path, installed) -> tuple[Path, BgcAnnotateReport]:
    sample = _tree(tmp_path)
    return sample, _run(sample)


class TestTheRows:
    def test_a_significant_annotation_is_a_cupp_group_row_with_cupps_values(self, annotated):
        sample, report = annotated
        rows = _table(sample)
        assert sorted(r["locus_tag"] for r in rows) == sorted([GH75, GT31, GH3, GH16, AA9, GH18, AA7_FMQ])
        gh18 = next(r for r in rows if r["locus_tag"] == GH18)
        assert (gh18["feature_type"], gh18["feature_id"], gh18["q_start"], gh18["q_end"]) == ("cupp_group", "GH18:45.1", "221", "442")
        assert (gh18["tool"], gh18["tool_version"], gh18["method"]) == ("CUPP", "4.0.0", "upstream:cupp@4.0.0")
        assert (gh18["db_name"], gh18["db_version"], gh18["evidence_class"], gh18["level_hint"]) == ("CUPP library", "2023.1", "sequence_model_match", "E3")
        assert (gh18["score"], gh18["score_kind"], gh18["q_coverage"]) == ("69.129", "cupp_score", str(round(222 / 969, 6)))
        stamps = {"ec_status", "ec_normalised", "ec_reason", "enzyme_release", "ec_check_method"}  # T489: the runner's EC check, apart
        assert {k: v for k, v in gh18["qualifiers"].items() if k not in stamps} == {
            "family": "GH18",
            "branch": "GH18*0",
            "ec_best": ["GH18:3.2.1.14"],
            "ec_full": ["GH18:3.2.1.14"],
            "subfamily_best": [],
            "subfamily_full": [],
            "covered_positions": 91,
            "protein_length": 969,
            "significance_rule": annotator.SIGNIFICANCE_RULE,
        }
        # the synthetic release of the unit tests holds no 3.2.1.14: the check says so and drops nothing
        assert gh18["qualifiers"]["ec_status"] == {"3.2.1.14": "unknown"} and gh18["qualifiers"]["ec_normalised"] == {"3.2.1.14": None}
        gh16 = next(r for r in rows if r["locus_tag"] == GH16)
        assert gh16["qualifiers"]["subfamily_best"] == ["GH16_18"] and gh16["qualifiers"]["ec_best"] == []

    def test_an_aa1_aa3_or_aa7_group_carries_the_sm_overlap_of_p8_as_dbcans_row_does(self, annotated):
        """Decision 45 (card T395): P8's label reaches the consensus through the rows; an AA7 group is one it concerns."""
        sample, _report = annotated
        by_tag = {r["locus_tag"]: r for r in _table(sample)}
        assert by_tag[AA7_FMQ]["qualifiers"]["sm_overlap"] is True
        assert by_tag[AA7_FMQ]["qualifiers"]["sm_overlap_policy"].startswith("P8: CAZy labels never override")
        assert all("sm_overlap" not in by_tag[tag]["qualifiers"] for tag in (GH75, GT31, GH3, GH16, AA9, GH18))  # AA9 is no overlap

    def test_an_annotation_cupp_marks_not_significant_gives_no_row_and_is_counted(self, annotated):
        sample, report = annotated
        assert not [r for r in _table(sample) if r["locus_tag"] == AA7]
        assert [r["feature_id"] for r in _table(sample) if r["locus_tag"] == GH18] == ["GH18:45.1"]
        summary = report.metadata["annotator_summaries"][ANNOTATOR]
        assert summary["annotations"] == {"significant": 7, "not_significant": 3}
        assert summary["not_significant_by_family"] == {"AA7": 1, "GH18": 1}
        assert summary["families"] == {"AA7": 1, "AA9": 1, "GH16": 1, "GH18": 1, "GH3": 1, "GH75": 1, "GT31": 1}
        assert summary["subfamilies"] == {"GH16_18": 1} and summary["rows"] == {"gene_rows": 7, "genes": 7}
        assert summary["dbcan_comparison"] == {"status": "not_compared", "reason": "dbcan did not finish in this BGC Annotate run"}
        assert summary["cupp"]["version"] == "4.0.0" and summary["cupp"]["proteins_searched_now"] == 13

    def test_the_tool_run_records_the_live_version_the_library_and_the_command(self, annotated, tmp_path):
        _sample, report = annotated
        run = next(run for run in report.tool_runs if run.annotator == ANNOTATOR)
        assert (run.status, run.tool, run.tool_version, run.version_source) == ("done", "CUPP", "4.0.0", "live")
        assert (run.keys_searched, run.keys_with_rows) == (13, 7)
        assert [(db.version, db.sha256, db.version_source) for db in run.databases] == [
            ("2023.1", cp.INSTALLED_FILES[cp.LIBRARY_FILE][2], "live"),
            ("2023.1", cp.INSTALLED_FILES[cp.META_FILE][2], "live"),
        ]
        assert run.command[run.command.index("--nproc") + 1] == "2"
        [call] = _calls(tmp_path)
        assert "--cuppconfidence 5 --subfamilyconfidence 3 --output TABS --nproc 2" in call

    def test_a_cupp_row_is_family_evidence_at_e3_and_gives_no_class_alone(self, annotated):
        """Reconciliation's class map names no ``cupp_group`` feature (decision 45, card T395): CUPP's family gives a
        class only in the CAZy consensus, with dbCAN or eggNOG-mapper naming the same family. A gene CUPP alone
        annotates is ``unknown_conserved`` at E3, a gene with only annotations CUPP marked not significant has no row and
        stays E5."""
        _sample, report = annotated
        genes = {gene.locus_tag: gene for gene in report.genes}
        assert (genes[GT31].role, genes[GT31].level, genes[GT31].protein_class) == ("unknown_conserved", "E3", None)
        assert (genes[AA7].role, genes[AA7].level) == ("unknown", "E5")
        assert ANNOTATOR in genes[AA7].tools_run

    def test_a_rerun_reads_the_cache_and_writes_the_same_bytes(self, annotated, tmp_path):
        sample, _report = annotated
        table = sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)
        before = table.read_bytes()
        report = _run(sample)
        assert table.read_bytes() == before and len(_calls(tmp_path)) == 1
        assert report.metadata["annotator_summaries"][ANNOTATOR]["cupp"]["proteins_from_cache"] == 13
        assert report.metadata["annotator_summaries"][ANNOTATOR]["annotations"] == {"significant": 7, "not_significant": 3}

    def test_a_line_about_a_protein_not_asked_for_fails_the_run(self, tmp_path, installed):
        with pytest.raises(cp.CuppError, match="which this run did not ask about"):
            cp.run_cupp([(_key(GH3), _proteins()[GH3])], tmp_path / "chunk", 1, fresh_limit())

    def test_a_table_of_another_release_fails_the_run(self, tmp_path, installed, monkeypatch):
        keyed = Path(os.environ["FAKE_CUPP_TABLE"])
        keyed.write_text(keyed.read_text().replace("# Library file version: 2023.1", "# Library file version: 2022.1"))
        proteins = [(_key(tag), seq) for tag, seq in _proteins().items()]
        with pytest.raises(cp.CuppError, match="not the pinned 4.0.0 / 2023.1"):
            cp.run_cupp(proteins, tmp_path / "chunk", 1, fresh_limit())


def test_the_families_are_compared_with_dbcans_gene_by_gene():
    """The summary's comparison (spec §24.6): the measured NC_007199.1 cases, CUPP's GT31 that dbCAN keeps no row for,
    dbCAN's AA7 that CUPP marks not significant, and a family both name."""
    from funsuite_bgc_np.bgc_annotate.annotator import ProteinInput

    proteins = {key: ProteinInput(key, "M", (tag,)) for key, tag in (("k1", GT31), ("k2", AA7), ("k3", GH3), ("k4", NO_HIT), ("k5", GH16))}
    cupp_rows = {
        "k1": [{"feature_type": "cupp_group", "feature_id": "GT31:36.1", "qualifiers": {"family": "GT31"}}],
        "k3": [{"feature_type": "cupp_group", "feature_id": "GH3:3.1", "qualifiers": {"family": "GH3"}}],
        "k5": [{"feature_type": "cupp_group", "feature_id": "GH16:21.3", "qualifiers": {"family": "GH16"}}],
    }
    dbcan_rows = {
        "k2": [{"feature_type": "cazy_family", "feature_id": "AA7"}, {"feature_type": "cazy_subfamily", "feature_id": "AA7_e8"}],
        "k3": [{"feature_type": "cazy_family", "feature_id": "GH3"}],
        "k5": [{"feature_type": "cazy_family", "feature_id": "GH16"}, {"feature_type": "cazy_family", "feature_id": "CBM18"}],
    }
    assert compare_with_dbcan(cupp_rows, proteins, dbcan_rows) == {
        "status": "compared",
        "genes_same_families": 1,
        "genes_different_families": {GH16: {"cupp": ["GH16"], "dbcan": ["CBM18", "GH16"]}},
        "genes_cupp_only": {GT31: ["GT31"]},
        "genes_dbcan_only": {AA7: ["AA7"]},
    }


# --------------------------------------------------------------------------------------------------------------------
# Opt-in on the three paths


class TestOptIn:
    def test_cupp_is_built_and_opt_in(self):
        assert ANNOTATOR in ANNOTATORS and ANNOTATOR not in default_annotator_names()
        assert opt_in_annotator_names() == [ANNOTATOR, "structure_search"]
        assert with_opt_in(None, []) is None and with_opt_in(["dbcan"], []) == ["dbcan"]
        assert with_opt_in(["merops", "dbcan"], ["cupp"]) == ["dbcan", "cupp", "merops"]
        assert with_opt_in(["cupp"], ["cupp"]) == ["cupp"]
        with pytest.raises(ValueError, match="dbcan is no opt-in annotator"):
            with_opt_in(None, ["dbcan"])

    def test_a_run_that_does_not_ask_for_it_records_it_not_requested(self, tmp_path):
        sample = _tree(tmp_path)
        report = _run(sample, names=["context_ingest"])
        runs = {run.annotator: run for run in report.tool_runs}
        assert runs[ANNOTATOR].status == "not_requested" and runs[ANNOTATOR].reason == OPT_IN_NOT_REQUESTED_REASON.format(name="cupp")
        assert "funsuite bgc-annotate --cupp" in runs[ANNOTATOR].reason
        assert runs["dbcan"].status == "not_requested" and runs["dbcan"].reason == NOT_REQUESTED_REASON
        assert not (sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).exists()

    def test_the_cli_flag_adds_it_to_the_annotators(self, tmp_path, installed, monkeypatch):
        from funsuite_bgc_np.cli import build_parser, main

        assert build_parser().parse_args(["bgc-annotate", "x"]).cupp is False
        from enzyme_testkit import install_for_unit_tests

        install_for_unit_tests(monkeypatch, tmp_path / "enzyme")  # the pre-flight also verifies the ENZYME release (T489)
        sample = _tree(tmp_path)
        assert main(["bgc-annotate", str(sample), "--annotators=", "--cupp", "--cpus", "2", "--log-dir", str(tmp_path / "logs")]) in (0, None)
        report = json.loads((sample / step_reports.BGC_ANNOTATE_REPORT).read_text())
        assert report["metadata"]["annotators"] == ["cupp"]

    def test_the_cli_verifies_cupp_before_any_work_when_asked(self, tmp_path, monkeypatch):
        from funsuite_bgc_np.cli import main

        sample = _tree(tmp_path)
        monkeypatch.setenv("FUNSUITE_CUPP_DIR", str(tmp_path / "no-cupp"))
        with pytest.raises(RuntimeError, match="Tool 'cupp' failed pre-flight verification") as stop:
            main(["bgc-annotate", str(sample), "--annotators=", "--cupp", "--log-dir", str(tmp_path / "logs")])
        assert "funsuite setup --tools cupp" in str(stop.value)
        assert not (sample / step_reports.BGC_ANNOTATE_REPORT).exists()

    @pytest.mark.parametrize(
        ("section", "added"),
        [
            ({}, False),
            ({"cupp": {"enabled": False}}, False),
            ({"cupp": {"enabled": True}}, True),
            ({"cupp": {"enabled": "yes"}}, True),
            ({"cupp": {"enabled": " TRUE "}}, True),
            ({"cupp": {"enabled": 1}}, False),
            ({"cupp": {"enabled": None}}, False),
            ({"cupp": {}}, False),
        ],
    )
    def test_the_workflow_adds_it_when_its_switch_is_on(self, section, added):
        common = _parse_common({"bgc_annotate": section})
        listed = common["_bgc_annotate_annotators"]()
        assert listed == default_annotator_names() + (["cupp"] if added else [])
        explicit = _parse_common({"tools": {"bgc_annotate": ["cupp", "dbcan"]}, "bgc_annotate": section})
        assert explicit["_bgc_annotate_annotators"]() == ["cupp", "dbcan"]  # named in the list: there once

    def test_the_workflow_reads_the_switch_as_the_package_does(self):
        from funsuite_bgc_np.setup_tools import _setting_is_true

        common = _parse_common({})
        assert common["BGC_ANNOTATE_OPT_IN_ANNOTATORS"] == tuple(opt_in_annotator_names())
        for value in (True, False, None, 1, 0, "1", "true", "True", " yes ", "on", "no", "off", "0", "", [], {}, "enabled"):
            assert common["_opt_in_enabled"](value) == _setting_is_true(value), value

    def test_the_web_job_record_and_the_server_take_it(self):
        from funsuite_bgc_np.server import pipeline_runner

        options = {
            "mining_tools": ["antismash", "consolidate"],
            "cpus": 2,
            "skip_corefinder": True,
            "skip_bigscape": False,
            "skip_mibig_blast": False,
            "starfish_sketch_merge_bp": pipeline_runner.STARFISH_DEFAULT_SKETCH_MERGE_BP,
            "icsbgc_skip_cassis": False,
            "deeppk": False,
            "chamois": False,
        }
        assert ANNOTATOR not in pipeline_runner.job_parameters(**options)["bgc_annotate"]["annotators"]
        assert ANNOTATOR in pipeline_runner.job_parameters(**options, cupp=True)["bgc_annotate"]["annotators"]


def _parse_common(config: dict) -> dict:
    class _WorkflowError(Exception):
        pass

    text = COMMON_SMK.read_text(encoding="utf-8")
    namespace = {"config": config, "WorkflowError": _WorkflowError}
    exec(compile(text[text.index("BGC_MINING_MINING_TOOLS = [") :], str(COMMON_SMK), "exec"), namespace)
    return namespace


# --------------------------------------------------------------------------------------------------------------------
# The standalone command and the adapter


def test_funsuite_cupp_writes_its_table_and_record(tmp_path, installed):
    proteins = [(_key(tag), seq) for tag, seq in _proteins().items()]
    record = run_cupp_groups(proteins, tmp_path / "out", 2, fresh_limit())
    assert (record["queries"], record["queries_with_annotation"], record["queries_with_row"], record["rows"], record["not_significant"]) == (13, 8, 7, 7, 3)
    assert record["method"] == "upstream:cupp@4.0.0" and record["library_version"] == "2023.1"
    rows = list(csv.DictReader((tmp_path / "out" / annotator.STANDALONE_TABLE).open(), delimiter="\t"))
    assert len(rows) == 13 and list(rows[0]) == list(annotator.STANDALONE_COLUMNS)
    gh18 = next(r for r in rows if r["query"] == _key(GH18))
    assert (gh18["cupp_groups"], gh18["families"], gh18["ec_best"], gh18["positions"]) == ("GH18:45.1", "GH18", "GH18:3.2.1.14", "GH18:45.1(221-442)")
    assert gh18["not_significant"] == "GH18:35.1(183-233);GH18:58.1(82-233)"
    assert next(r for r in rows if r["query"] == _key(AA7))["cupp_groups"] == ""
    assert sorted(p.name for p in (tmp_path / "out" / "raw").iterdir()) == [cp.LOG_FILE, cp.TABLE_FILE]
    assert json.loads((tmp_path / "out" / annotator.STANDALONE_RECORD).read_text()) == record


def test_funsuite_cupp_on_a_sample_names_the_locus_tags_and_bgcs(tmp_path, installed, capsys):
    from funsuite_bgc_np.cli import main

    sample = _tree(tmp_path)
    assert main(["cupp", str(sample), "--cpus", "2", "--log-dir", str(tmp_path / "logs")]) in (0, None)
    rows = list(csv.DictReader((sample / cp.CUPP_DIR / annotator.STANDALONE_TABLE).open(), delimiter="\t"))
    gt31 = next(r for r in rows if r["query"] == _key(GT31))
    assert gt31["locus_tags"] == GT31 and gt31["bgc_ids"] == "BGC_001_NC_007199.1" and gt31["cupp_groups"] == "GT31:36.1"
    assert "7 of 13 protein(s) with a significant CUPP group" in capsys.readouterr().out


@pytest.mark.parametrize(
    "argv, says",
    [
        (["cupp"], "one of the two"),
        (["cupp", "results/S", "--fasta", "x.faa"], "one of the two"),
        (["cupp", "--fasta", "x.faa"], "--fasta needs --output"),
    ],
)
def test_the_command_asks_for_one_input(argv, says, capsys):
    from funsuite_bgc_np.cli import main

    with pytest.raises(SystemExit) as stop:
        main(argv)
    assert stop.value.code == 2 and says in capsys.readouterr().err


def test_the_command_verifies_the_tool_before_any_work(tmp_path, monkeypatch):
    from funsuite_bgc_np.cli import main

    sample = _tree(tmp_path)
    monkeypatch.setenv("FUNSUITE_CUPP_DIR", str(tmp_path / "no-cupp"))
    with pytest.raises(RuntimeError, match="Tool 'cupp' failed pre-flight verification") as stop:
        main(["cupp", str(sample), "--log-dir", str(tmp_path / "logs")])
    assert "funsuite setup --tools cupp" in str(stop.value)
    assert not (sample / cp.CUPP_DIR).exists()


def test_the_adapter_runs_the_command(tmp_path, monkeypatch):
    sys.path.insert(0, str(REPO_ROOT / "workflow" / "scripts"))
    try:
        from factory import ToolAdapterFactory
    finally:
        sys.path.remove(str(REPO_ROOT / "workflow" / "scripts"))
    adapter = ToolAdapterFactory.get_adapter("cupp", timeout_min=30)
    seen: list[list[str]] = []
    monkeypatch.setattr(adapter, "_execute_command", lambda cmd, log_file=None: seen.append(cmd))
    assert adapter.run(tmp_path / "S1", tmp_path / "out", threads=3).name == "cupp.json"
    assert adapter.run(tmp_path / "p.faa", tmp_path / "out", threads=3)
    assert seen[0][:3] == ["funsuite", "cupp", str(tmp_path / "S1")]
    assert seen[1][:4] == ["funsuite", "cupp", "--fasta", str(tmp_path / "p.faa")]
    assert seen[1][seen[1].index("--cpus") + 1] == "3" and seen[1][seen[1].index("--timeout-min") + 1] == "30"


# --------------------------------------------------------------------------------------------------------------------
# Integration: the real CUPP (the files of `funsuite setup --tools cupp` in FUNSUITE_CUPP_DIR or third_party/cupp)


@pytest.mark.integration
def test_every_option_is_a_flag_of_the_installed_cupp():
    """Each flag FunSuite passes is one the installed ``cupp`` declares (its ``--help``), and it says it is 4.0.0."""
    problem = next(iter(cp.asset_problems()), None) or cp.binary_problem()
    if problem:
        pytest.skip(f"CUPP is not installed: {problem}")
    binary = cp.cupp_binary()
    limit = TimeLimit.fixed("cupp --help", 300, "test")
    result = cp.run_process([str(binary), "--help"], limit=limit, capture_output=True, text=True)
    assert result.returncode == 0
    flags = {word for word in cp.cupp_command("c", "q", "o", "l", 1) if word.startswith("--")}
    assert flags and not sorted(flag for flag in flags if flag not in result.stdout)
    assert cp.cupp_version(binary, limit) == cp.CUPP_VERSION


@pytest.mark.integration
def test_the_installed_cupp_answers_like_the_fixture(tmp_path):
    """The installed CUPP on the fixture's thirteen proteins writes the fixture's lines (in the order its threads finish:
    compared sorted). About 40 s and 11 GB of memory: the library is loaded once."""
    problem = next(iter(cp.asset_problems()), None) or cp.binary_problem()
    if problem:
        pytest.skip(f"CUPP is not installed: {problem}")
    run = cp.run_cupp(list(_proteins().items()), tmp_path / "chunk", 2, TimeLimit.fixed("cupp", 1800, "test"))
    assert (run.table.version, run.table.library_version) == (cp.CUPP_VERSION, cp.LIBRARY_VERSION)
    lines = lambda path: sorted(line for line in path.read_text().splitlines() if line and not line.startswith("#"))  # noqa: E731
    assert lines(tmp_path / "chunk" / cp.TABLE_FILE) == lines(TABLE)
