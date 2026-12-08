"""BGC Annotate: characterized references, DIAMOND against MIBiG, MITE, Swiss-Prot Fungi and FunBGCs (T270;
``docs/bgc_annotate.md`` §3, §4.1, §5, P1, §8, §9 and §17).

``funsuite setup --tools refhits`` (:mod:`funsuite_bgc_np.refhits_db`) downloads four pinned sources, parses them into one
reference database each (FASTA, metadata, DIAMOND database) and a benchmark copy without the gold set's leakage
proteins and their >= 95 % neighbours; the annotator ``reference_homology`` (:mod:`funsuite_bgc_np.bgc_annotate.refhits`)
searches every protein of the consolidated BGCs against them and writes one ``ref_hit`` row per DIAMOND hit.

These tests read real data (``tests/fixtures/annotation/reference_homology/``, README there): a few records of each
pinned source in its own layout (``sources/``), and DIAMOND 2.2.8's real tables for nine BGC proteins of A. fumigatus
Af293 chromosome 6 against the installed databases with the metadata of every reference they name. The unit tier runs
no DIAMOND: the build's ``makedb`` and neighbour search are stand-ins, and the search answers with the fixture's real
tables (``FixtureSearch``); the two integration tests at the end run the real DIAMOND.
"""

from __future__ import annotations

import csv
import dataclasses
import functools
import gzip
import hashlib
import importlib.util
import io
import json
import sys
import tarfile
from pathlib import Path
from typing import Any

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np import refhits_db as refdb
from funsuite_bgc_np import step_reports
from funsuite_bgc_np import taxonomy as tx
from funsuite_bgc_np.annotation_contract import sequence_key
from funsuite_bgc_np.bgc_annotate import (
    ANNOTATORS,
    annotator_tools,
    annotators_for_bgc_mining,
    default_annotator_names,
    load_scope,
    run_bgc_annotate,
)
from funsuite_bgc_np.bgc_annotate import refhits
from funsuite_bgc_np.bgc_annotate.refhits import ANNOTATOR, ReferenceHomology, hit_rows, level_hint, read_query_fasta, run_refhits
from funsuite_bgc_np.consolidation.models import BgcAnnotateReport
from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS, TOOL_TIMEOUTS_MIN
from funsuite_bgc_np.reporting import TimeLimit
import taxon_testkit
from refhits_mibig_testkit import ARCHIVE_SHA, CONTENT, Ncbi, build_taxonomy_index

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "annotation" / "reference_homology"
SOURCES = FIXTURE / "sources"
FIXTURE_5 = REPO_ROOT / "tests" / "fixtures" / "refhits"  # T491: the MIBiG 5.0rc1 entries, the NCBI records and the content manifest
SAMPLE = "NC_007199.1"
#: The consolidated BGCs of the test tree (README.md says what each protein shows).
BGCS: dict[str, list[str]] = {
    "BGC_A": ["AFUA_6G00330", "AFUA_6G00400", "AFUA_6G03520", "AFUA_6G08560"],
    "BGC_B": ["AFUA_6G09630", "AFUA_6G09760", "AFUA_6G12080", "AFUA_6G13950", "AFUA_6G14030"],
}


def fresh_limit() -> TimeLimit:
    """A ten-minute limit that starts now. A limit made when the module is imported starts at collection, so it
    ends ten minutes into the test session whatever the test does."""
    return TimeLimit.fixed("test", 600, "test")


def _proteins() -> dict[str, str]:
    return {r.id: str(r.seq) for r in SeqIO.parse(str(FIXTURE / "proteins.fasta"), "fasta")}


def _key(tag: str) -> str:
    return sequence_key(_proteins()[tag])


def _tree(root: Path, taxon: dict[str, str] | None = None) -> Path:
    """A BGC Mining report and GenBank of :data:`BGCS` (synthetic coordinates; the annotator reads the proteins). ``taxon`` is what the
    report records of the genome's taxon (``tax_id``, ``organism``, ``strain``; T437): none by default."""
    sample = root / SAMPLE
    (sample / "consolidated").mkdir(parents=True, exist_ok=True)
    proteins = _proteins()
    tags = sorted({tag for members in BGCS.values() for tag in members})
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
            for bgc_id, members in BGCS.items()
        ],
        "metadata": {"tool_runs": {}},
        **(taxon or {}),
    }
    (sample / step_reports.BGC_MINING_REPORT).write_text(json.dumps(report), encoding="utf-8")
    return sample


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _fixture_manifest() -> dict[str, Any]:
    databases = {}
    for source in refdb.SOURCES:
        refs = FIXTURE / "refs" / f"{source.key}.refs.tsv"
        entries = sum(1 for _ in refs.open(encoding="utf-8"))
        databases[source.key] = {
            "release": source.release,
            "refs_sha256": _sha(refs),
            "fasta_sha256": hashlib.sha256(f"fixture {source.key}".encode()).hexdigest(),
            "entries": entries,
            "benchmark": {"fasta_sha256": hashlib.sha256(f"benchmark {source.key}".encode()).hexdigest(), "entries": entries},
        }
    return {"builder_version": refdb.BUILDER_VERSION, "databases": databases}


class FixtureSearch(refdb.ReferenceSearch):
    """A stand-in for DIAMOND: it answers a search with the fixture's real DIAMOND 2.2.8 tables (the rows of the
    queries asked) and reads the references from the fixture's real metadata; it keeps each table in the chunk's
    directory as the real search does and counts its calls."""

    calls: list[int] = []
    #: The depth (``--max-target-seqs``) each search was asked at: a stand-in cannot search deeper than its tables, but it shows that the annotator asked.
    depths: list[int] = []

    def __init__(self, root: Path | None = None, benchmark: bool = False, depth: int = refdb.DEFAULT_SEARCH_DEPTH) -> None:
        super().__init__(root=FIXTURE / "refs", benchmark=benchmark, depth=depth)
        self._manifest = _fixture_manifest()

    def version(self, limit: TimeLimit) -> str:
        return "2.2.8"

    def search(self, query: Path, workdir: Path, threads: int, limit: TimeLimit):
        keys = {line[1:].strip() for line in query.read_text(encoding="utf-8").splitlines() if line.startswith(">")}
        hits, commands = {}, []
        for source in refdb.SOURCES:
            lines = [
                line
                for line in (FIXTURE / f"diamond_{source.key}.tsv").read_text(encoding="utf-8").splitlines(keepends=True)
                if line.split("\t")[0] in keys
            ]
            (workdir / f"diamond_{source.key}.tsv").write_text("".join(lines), encoding="utf-8")
            hits[source.key] = refdb.parse_hits("".join(lines))
            commands.append(refdb.display_command(f"{source.key}.dmnd", threads))
        type(self).calls.append(len(keys))
        type(self).depths.append(self.depth)
        return hits, commands


@pytest.fixture
def fixture_search(monkeypatch: pytest.MonkeyPatch):
    FixtureSearch.calls = []
    FixtureSearch.depths = []
    monkeypatch.setattr(ReferenceHomology, "search_class", FixtureSearch)
    return FixtureSearch


def _run(sample: Path, cpus: int = 2) -> BgcAnnotateReport:
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [ReferenceHomology()], cpus=cpus)


def _table(sample: Path) -> list[dict[str, Any]]:
    with open(sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR), encoding="utf-8", newline="") as handle:
        return [{**row, "qualifiers": json.loads(row["qualifiers"])} for row in csv.DictReader(handle, delimiter="\t")]


def _rows(sample: Path, locus_tag: str) -> list[dict[str, Any]]:
    return [r for r in _table(sample) if r["locus_tag"] == locus_tag]


@pytest.fixture
def annotated(tmp_path: Path, fixture_search) -> tuple[Path, BgcAnnotateReport]:
    sample = _tree(tmp_path)
    return sample, _run(sample)


def _fixture_rows() -> int:
    return sum(sum(1 for _ in (FIXTURE / f"diamond_{s.key}.tsv").open(encoding="utf-8")) for s in refdb.SOURCES)


# --------------------------------------------------------------------------------------------------------------------
# The sources and their parsers


class TestTheSources:
    def test_four_sources_one_database_each_pinned_with_their_licences(self):
        assert [s.key for s in refdb.SOURCES] == ["mibig", "mite", "swissprot_fungi", "funbgcs"]
        assert [s.title for s in refdb.SOURCES] == ["MIBiG", "MITE", "Swiss-Prot Fungi", "FunBGCs"]
        for source in refdb.SOURCES:
            assert source.files and source.licence and source.citation
            for pinned in source.files:
                assert pinned.url.startswith("https://") and pinned.size > 0 and len(pinned.sha256) == 64
        licences = {s.key: s.licence.split(" (")[0] for s in refdb.SOURCES}
        assert licences == {"mibig": "CC BY 4.0", "mite": "CC0 1.0", "swissprot_fungi": "CC BY 4.0", "funbgcs": "MIT"}
        # the FunBGCs table is pinned at a commit, beside the repository's MIT licence
        assert all(refdb.FUNBGCS_COMMIT in p.url for p in refdb.FUNBGCS.files) and refdb.FUNBGCS.files[1].name == "LICENSE"

    def test_mibig_4_0_files_are_pinned_as_the_gold_set_pins_them(self):
        """T491: MIBiG itself is the 5.0rc1 pre-release (``tests/test_refhits_db.py`` pins it); the 4.0 JSON (the loci each entry had)
        and the 4.0 protein FASTA (the proteins of the entries whose loci did not change) are the gold set's pins."""
        spec = importlib.util.spec_from_file_location("make_gold_set", REPO_ROOT / "tests" / "fixtures" / "annotation" / "make_gold_set.py")
        assert spec and spec.loader
        gold = importlib.util.module_from_spec(spec)
        sys.modules["make_gold_set"] = gold
        try:
            spec.loader.exec_module(gold)
        finally:
            sys.modules.pop("make_gold_set", None)
        pins = {p.name: (p.name, p.url, p.size, p.sha256) for p in gold.MIBIG_FILES}
        for pinned in (refdb.MIBIG_JSON_4, refdb.MIBIG_FASTA_4):
            assert (pinned.name, pinned.url, pinned.size, pinned.sha256) == pins[pinned.name]
        assert refdb.MIBIG.release == "5.0rc1 (pre-release)"

    def test_the_search_options_are_the_cards(self):
        assert refdb.SEARCH_OPTIONS == (
            "--ultra-sensitive", "--evalue", "1e-5", "--max-target-seqs", "25", "--max-hsps", "1",
            "--query-cover", "50", "--subject-cover", "50",
        )
        # the neighbour search of benchmark mode differs only by reporting every target
        assert [o for o in refdb.NEIGHBOUR_OPTIONS] == [o if o != "25" else "0" for o in refdb.SEARCH_OPTIONS]
        command = refdb.blastp_command("diamond", Path("db.dmnd"), Path("q.faa"), Path("o.tsv"), Path("t"), 3)
        assert command[:2] == ["diamond", "blastp"] and command[command.index("--threads") + 1] == "3"
        assert command[command.index("--outfmt") + 1 : command.index("--outfmt") + 2 + len(refdb.DIAMOND_COLUMNS)] == ["6", *refdb.DIAMOND_COLUMNS]

    def test_the_search_depth_changes_only_max_target_seqs_and_production_s_options_are_the_constant(self):
        assert refdb.search_options() == refdb.search_options(25) == refdb.SEARCH_OPTIONS and refdb.DEFAULT_SEARCH_DEPTH == 25
        deeper = refdb.search_options(100)
        assert [o for o in deeper] == [o if o != "25" else "100" for o in refdb.SEARCH_OPTIONS] and refdb.SEARCH_OPTIONS[refdb.SEARCH_OPTIONS.index("--max-target-seqs") + 1] == "25"
        assert refdb.search_options("all") == refdb.search_options(0) == refdb.NEIGHBOUR_OPTIONS and refdb.search_options("120") == refdb.search_options(120)
        assert refdb.check_search_depth(" ALL ") == 0  # the word, whatever its case and spaces
        for bad in (24, 1, -1, True, False, "x", "1.5", "", 25.0, None):
            with pytest.raises(ValueError, match="search depth"):
                refdb.check_search_depth(bad)
        # the search carries its depth to DIAMOND and to the command a record shows
        search = refdb.ReferenceSearch(Path("/nowhere"), depth=200)
        assert search.depth == 200 and search.options == refdb.search_options(200)
        shown = refdb.display_command("mibig.dmnd", 3, search.options)
        assert shown[shown.index("--max-target-seqs") + 1] == "200" and refdb.display_command("mibig.dmnd", 3) == refdb.display_command("mibig.dmnd", 3, refdb.SEARCH_OPTIONS)
        assert refdb.ReferenceSearch(Path("/nowhere")).options == refdb.SEARCH_OPTIONS
        with pytest.raises(ValueError, match="search depth"):
            refdb.ReferenceSearch(Path("/nowhere"), depth=10)

    def test_mite_keeps_the_active_entries_and_reads_their_evidence_codes(self):
        references, stats = refdb.parse_mite(SOURCES / "mite_data-1.32.zip")
        assert stats.left_out == {"entry retired": 1} and [r.ref_id for r in references] == ["MITE0000001", "MITE0000011", "MITE0000511"]
        by_id = {r.ref_id: r.meta for r in references}
        avig2 = by_id["MITE0000001"]
        assert avig2["name"] == "AviG2" and avig2["mibig_accession"] == "BGC0000026" and avig2["taxon_is_fungal"] is False
        assert avig2["experimental"] is True and avig2["mite_reaction"][0]["tailoring"] == ["Methylation"]
        assert avig2["mite_reaction"][0]["evidence"] == ["Knock-out studies"]
        assert by_id["MITE0000011"]["taxon_is_fungal"] is True
        # PaAT-1: inference from genomic data only, so no experiment
        paat = by_id["MITE0000511"]
        assert paat["experimental"] is False and paat["source_details"]["evidence_codes"] == [refdb.MITE_INFERENCE_CODE]

    def test_swissprot_reads_function_ec_and_the_experimental_evidence_per_claim(self):
        references, stats = refdb.parse_swissprot(SOURCES / "uniprot_sprot_fungi.dat.gz")
        assert stats.records == 3 and stats.kept == 3
        by_id = {r.ref_id: r.meta for r in references}
        gliz = by_id["Q4WMK0"]
        # T445: GliZ's FUNCTION ("regulates gliotoxin production and contributes to virulence") has ECO:0000269, but what the
        # experiments show is a regulator's knockout phenotype, not an activity: the entry is no longer an E1 reference
        assert gliz["name"] == "C6 finger domain transcription factor gliZ" and gliz["experimental"] is False
        assert gliz["experimental_basis"] == [] and gliz["experimental_claims"] == ["phenotype"] and gliz["activity_claims"] == []
        assert gliz["function"] and "{ECO:" not in gliz["function"] and gliz["taxon_is_fungal"] is True
        assert gliz["source_details"]["gene_names"] == ["gliZ"] and gliz["source_details"]["experimental_pubmed"] == []
        assert by_id["Q4WMK2"]["experimental"] is False and by_id["Q4WMK2"]["experimental_basis"] == []
        (third,) = [m for key, m in by_id.items() if key not in ("Q4WMK0", "Q4WMK2")]
        # the first entry of the division whose only experimental evidence is its EC number or catalytic activity: its
        # CATALYTIC ACTIVITY line has ECO:0000269 (an EC number alone would not be enough)
        assert third["experimental"] is True and third["experimental_basis"] == ["Swiss-Prot CATALYTIC ACTIVITY with ECO:0000269"]
        assert third["ec"] and third["experimental_claims"] == ["activity"] and third["activity_claims"][0]["section"] == "CATALYTIC ACTIVITY"
        assert third["source_details"]["rhea_experimental"] == ["RHEA:28767"]

    def test_funbgcs_keeps_every_usable_protein_and_none_is_experimental(self):
        references, stats = refdb.parse_funbgcs(SOURCES / "proteins.csv")
        assert stats.records == 5 and stats.kept == 4
        assert list(stats.left_out) == ["no usable sequence (the translation holds an internal stop (*) at residue 64)"]
        by_id = {r.ref_id: r.meta for r in references}
        pyr2 = by_id["PROT000002"]
        assert pyr2["name"] == "polyketide synthase Pyr2" and pyr2["taxon_is_fungal"] is True and pyr2["experimental"] is False
        assert pyr2["source_details"]["funbgcs_entry"] == "FBGC00001" and pyr2["source_details"]["metabolite"] == "pyripyropene A"
        assert (SOURCES / "LICENSE").read_text(encoding="utf-8").startswith("MIT License")

    def test_a_record_named_twice_with_two_sequences_is_refused(self):
        stats = refdb.ParseStats()
        one = refdb.Reference("X", "MKV", {})
        assert refdb._dedupe([one, refdb.Reference("X", "MKV", {})], stats, refdb.MITE) == [one]
        with pytest.raises(ValueError, match="two records named X hold different sequences"):
            refdb._dedupe([one, refdb.Reference("X", "MKW", {})], refdb.ParseStats(), refdb.MITE)


# --------------------------------------------------------------------------------------------------------------------
# Swiss-Prot's release archive (the route once the division file has moved on)


def _archive(tmp_path: Path, member: str = refdb.SWISSPROT_ARCHIVE_MEMBER) -> Path:
    fungal = gzip.decompress((SOURCES / "uniprot_sprot_fungi.dat.gz").read_bytes()).decode("utf-8")
    human = (
        "ID   TEST_HUMAN              Reviewed;          10 AA.\nAC   P99999;\nDE   RecName: Full=Test protein;\n"
        "OS   Homo sapiens (Human).\nOC   Eukaryota; Metazoa; Chordata; Craniata; Vertebrata; Mammalia.\n"
        "SQ   SEQUENCE   10 AA;  1111 MW;  0 CRC64;\n     MKVLAAGIVG\n//\n"
    )
    inner = gzip.compress((human + fungal).encode("utf-8"), mtime=0)
    path = tmp_path / "uniprot_sprot-only.tar.gz"
    with tarfile.open(path, "w:gz") as tar:
        info = tarfile.TarInfo(member)
        info.size = len(inner)
        tar.addfile(info, io.BytesIO(inner))
    return path


def test_the_archive_route_keeps_the_fungal_entries_unchanged(tmp_path: Path):
    out = tmp_path / "fungi.dat.gz"
    with _archive(tmp_path).open("rb") as handle:
        assert refdb.fungal_entries_from_archive(handle, out) == 3
    assert gzip.decompress(out.read_bytes()) == gzip.decompress((SOURCES / "uniprot_sprot_fungi.dat.gz").read_bytes())
    other = tmp_path / "other"
    other.mkdir()
    with _archive(other, member="other.dat.gz").open("rb") as handle:
        with pytest.raises(ValueError, match="holds no uniprot_sprot.dat.gz"):
            refdb.fungal_entries_from_archive(handle, tmp_path / "none.dat.gz")


def test_a_moved_division_file_is_read_from_the_release_archive(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    archive = _archive(tmp_path)
    monkeypatch.setattr(refdb, "SWISSPROT_ARCHIVE_URL", archive.as_uri())
    staging = tmp_path / "staging"
    staging.mkdir()
    moved = lambda url, target: (1, "0" * 64)  # noqa: E731 - the division file of another release
    path, route = refdb._swissprot_files(refdb.SWISSPROT_FUNGI, staging, moved, refdb.open_url, None)
    assert route == "release_archive" and path.name == "uniprot_sprot_fungi.dat.gz"
    assert gzip.decompress(path.read_bytes()) == gzip.decompress((SOURCES / "uniprot_sprot_fungi.dat.gz").read_bytes())


def test_the_pinned_checksum_of_the_swissprot_table_was_computed_with_this_builder_and_these_patterns():
    """Every row of the Swiss-Prot Fungi table records the version of the claim patterns it was read with, so the pinned checksum
    of the table holds for one builder version and one patterns version. Setup compares a table built from the release archive
    with that checksum, and a checksum computed with other patterns refuses every such build: when this test fails, build the
    table again from the pinned release and record the new checksum and what it was computed with (``built_sha256``,
    ``built_with`` of ``SWISSPROT_FUNGI``)."""
    here = {"builder_version": refdb.BUILDER_VERSION, "claim_patterns_version": refdb.claim_patterns_record()["version"]}
    assert dict(refdb.SWISSPROT_FUNGI.built_with) == here
    assert set(refdb.SWISSPROT_FUNGI.built_sha256) == {"faa", "refs"}
    assert refdb.built_pin_staleness(refdb.SWISSPROT_FUNGI) is None
    for source in refdb.SOURCES:
        assert bool(source.built_sha256) == bool(source.built_with), f"{source.key}: a pinned checksum says what it was computed with"


def test_a_checksum_computed_with_other_patterns_stops_setup_before_the_archive_is_read(tmp_path: Path):
    other = dataclasses.replace(refdb.SWISSPROT_FUNGI, built_with={"builder_version": refdb.BUILDER_VERSION, "claim_patterns_version": "0.9.0"})
    stale = refdb.built_pin_staleness(other)
    assert stale is not None and "was computed with claim_patterns_version 0.9.0 and this version has claim_patterns_version" in stale
    assert "builder_version" not in stale, "only what moved is named"
    staging = tmp_path / "staging"
    staging.mkdir()
    moved = lambda url, target: (1, "0" * 64)  # noqa: E731 - the division file of another release

    def never(url: str):
        raise AssertionError("the archive is not opened when the database it gives cannot be checked")

    with pytest.raises(RuntimeError, match="cannot be taken from its archive.*claim_patterns_version 0.9.0.*Nothing was read from the archive"):
        refdb._swissprot_files(other, staging, moved, never, None)
    assert list(staging.iterdir()) == []
    assert refdb.built_pin_staleness(dataclasses.replace(other, built_sha256={})) is None, "a source with no pinned checksum has nothing to compare"


# --------------------------------------------------------------------------------------------------------------------
# The leakage list of the benchmark


def test_the_leakage_list_is_the_gold_sets():
    assert refdb.leakage_path().read_bytes() == (REPO_ROOT / "tests" / "fixtures" / "annotation" / "gold" / "leakage.tsv").read_bytes()
    entries = refdb.load_leakage()
    assert len(entries) == 250 and {e.control for e in entries} == {"positive", "negative", "class_exemplar"}


def test_a_reference_is_leakage_by_its_sequence_or_one_of_its_accessions():
    leakage = [refdb.LeakageEntry(sequence_key("MKVLA"), "EAL00001.2", "", "BGC0000001", "positive"),
               refdb.LeakageEntry("0" * 64, "", "Q4WMK0", "", "negative")]
    references = [
        refdb.Reference("a", "MKVLA", {}, ("XYZ",)),
        refdb.Reference("b", "MSTTT", {}, ("EAL00001.1",)),  # another version of the same accession
        refdb.Reference("c", "MAAAA", {}, ("Q4WMK0", "B0XYZ1")),
        refdb.Reference("d", "MCCCC", {}, ("P12345",)),
    ]
    matched = refdb.leakage_matches(references, leakage)
    assert sorted(matched) == ["a", "b", "c"] and matched["a"].startswith("leakage protein (sequence key")


# --------------------------------------------------------------------------------------------------------------------
# Setup: the build, the benchmark databases and the pre-flight (DIAMOND stood in for)


def _fixture_sources() -> tuple[refdb.ReferenceSource, ...]:
    """The four sources with their files replaced by the fixture's (pinned by their own size and sha256, fetched
    through ``file://``)."""
    out = []
    for source in refdb.SOURCES:
        paths = [FIXTURE_5 / p.name if (FIXTURE_5 / p.name).is_file() else SOURCES / p.name for p in source.files]
        files = tuple(refdb.PinnedFile(p.name, path.as_uri(), path.stat().st_size, _sha(path)) for p, path in zip(source.files, paths, strict=True))
        out.append(dataclasses.replace(source, files=files, built_sha256={}))
    return tuple(out)


def _with_mibig_inputs(monkeypatch: pytest.MonkeyPatch, directory: Path) -> None:
    """T491: the MIBiG build scopes its entries with the NCBI Taxonomy and fetches the NCBI records of the entries MIBiG 4.0 does not
    cover; the tests give it a small taxonomy and the recorded E-utilities answers (``refhits_mibig_testkit``), and the fixture's
    content manifest in place of the package's."""
    index = build_taxonomy_index(directory)
    inputs = refdb.MibigInputs(taxonomy=lambda: tx.Taxonomy(index), fetch=Ncbi(), content=CONTENT, taxonomy_sha256=ARCHIVE_SHA)
    monkeypatch.setattr(refdb, "build_databases", functools.partial(refdb.build_databases, mibig=inputs))
    monkeypatch.setattr(refdb, "mibig_content_path", lambda: CONTENT)
    monkeypatch.setattr(refdb, "pinned_taxonomy_sha256", lambda: ARCHIVE_SHA)


@pytest.fixture
def fake_diamond(monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory):
    """``makedb`` writes the FASTA's bytes as the database; the neighbour search answers every leakage query with the
    reference ``PROT000002`` at 96 % identity and ``PROT000001`` at 94.9 %."""
    _with_mibig_inputs(monkeypatch, tmp_path_factory.mktemp("taxonomy"))
    monkeypatch.setattr(refdb, "diamond_version", lambda limit: "2.2.8")
    monkeypatch.setattr(refdb, "diamond_binary", lambda: "diamond")
    monkeypatch.setattr(refdb, "diamond_problem", lambda: None)

    def makedb(faa: Path, prefix: Path, threads: int) -> None:
        prefix.with_suffix(".dmnd").write_bytes(faa.read_bytes())

    def blastp(database, query, out, threads, limit, options):
        assert options == refdb.NEIGHBOUR_OPTIONS
        keys = [line[1:].strip() for line in query.read_text().splitlines() if line.startswith(">")]
        if database.stem != "funbgcs":
            return []
        return [
            {"qseqid": key, "sseqid": sseqid, "pident": pident}
            for key in keys
            for sseqid, pident in (("PROT000002", 96.0), ("PROT000001", 94.9))
        ]

    monkeypatch.setattr(refdb, "_makedb", makedb)
    monkeypatch.setattr(refdb, "_run_blastp", blastp)
    leakage = (
        refdb.LeakageEntry(_sha_key_of_gliz(), "", "Q4WMK0", "", "negative"),
        refdb.LeakageEntry("1" * 64, "EAL89049.1", "", "BGC0000355", "positive"),
        refdb.LeakageEntry("2" * 64, "NOTHING.1", "", "", "positive"),
    )
    monkeypatch.setattr(refdb, "load_leakage", lambda: leakage)
    sources = _fixture_sources()
    monkeypatch.setattr(refdb, "SOURCES", sources)
    return sources


def _sha_key_of_gliz() -> str:
    references, _ = refdb.parse_swissprot(SOURCES / "uniprot_sprot_fungi.dat.gz")
    return sequence_key(next(r.sequence for r in references if r.ref_id == "Q4WMK0"))


@pytest.fixture
def built(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_diamond) -> tuple[Path, dict[str, Any]]:
    root = tmp_path / "refhits"
    monkeypatch.setenv("FUNSUITE_REFHITS_DIR", str(root))
    manifest = refdb.build_databases(root, threads=2, sources=fake_diamond)
    return root, manifest


class TestTheBuild:
    def test_one_database_per_source_with_its_metadata_and_a_manifest(self, built):
        root, manifest = built
        names = sorted(path.name for path in root.iterdir())
        for source in refdb.SOURCES:
            for name in (*refdb.database_files(source.key).values(), *refdb.database_files(source.key, True).values()):
                assert name in names
        assert refdb.MANIFEST_FILE in names and refdb.BENCHMARK_EXCLUDED_FILE in names
        assert not [name for name in names if name.startswith(".build-")]  # nothing staged is left
        databases = manifest["databases"]
        assert {key: record["entries"] for key, record in databases.items()} == {"mibig": 27, "mite": 3, "swissprot_fungi": 3, "funbgcs": 4}
        assert databases["swissprot_fungi"]["route"] == "division" and databases["mibig"]["route"] == "pinned"
        assert manifest["builder_version"] == refdb.BUILDER_VERSION and manifest["search_options"] == list(refdb.SEARCH_OPTIONS)
        refs = refdb.read_references(root / "mite.refs.tsv")
        assert list(refs) == ["MITE0000001", "MITE0000011", "MITE0000511"] and refs["MITE0000001"]["database"] == "MITE"
        faa = (root / "mite.faa").read_text().splitlines()
        assert faa[0] == ">MITE0000001" and len(faa) == 6

    def test_the_benchmark_databases_leave_out_the_leakage_proteins_and_their_neighbours(self, built):
        root, manifest = built
        benchmark = manifest["benchmark"]
        assert benchmark["leakage_proteins"] == 3 and benchmark["leakage_not_found"] == ["2" * 64]
        assert benchmark["leakage_sequences_searched"] == 2 and benchmark["leakage_sha256"] == refdb.leakage_sha256()
        excluded = list(csv.DictReader((root / refdb.BENCHMARK_EXCLUDED_FILE).open(), delimiter="\t"))
        assert [(row["database"], row["reference_id"]) for row in excluded] == [
            ("mibig", "BGC0000355:EAL89049.1"),
            ("swissprot_fungi", "Q4WMK0"),
            ("funbgcs", "PROT000002"),
        ]
        assert excluded[2]["reason"].startswith("neighbour at 96.0 % identity")  # 94.9 % is no neighbour
        assert ">Q4WMK0\n" not in (root / "swissprot_fungi_benchmark.faa").read_text()
        assert ">Q4WMK0\n" in (root / "swissprot_fungi.faa").read_text()
        assert manifest["databases"]["funbgcs"]["benchmark"] == {
            **manifest["databases"]["funbgcs"]["benchmark"],
            "entries": 3,
            "excluded_leakage": 0,
            "excluded_neighbours": 1,
        }

    def test_the_preflight_accepts_the_installation_and_names_what_is_wrong(self, built):
        root, manifest = built
        health = refdb.check_refhits_health()
        assert health["ready"] is True and health["entries"] == 37 and health["diamond_version_at_build"] == "2.2.8"
        # bootstrap keeps a complete installation: it downloads nothing
        refdb.bootstrap_refhits()
        assert json.loads((root / refdb.MANIFEST_FILE).read_text()) == manifest
        (root / "mite.dmnd").write_bytes(b"other")
        assert "is not the file its manifest records" in refdb.check_refhits_health()["errors"][0]
        (root / "mite.dmnd").unlink()
        error = refdb.check_refhits_health()["errors"][0]
        assert "mite.dmnd is missing" in error and "funsuite setup --tools refhits" in error
        assert "FUNSUITE_REFHITS_DIR names this directory" in error

    def test_setup_builds_the_databases_again_when_only_the_diamond_differs(self, built, monkeypatch):
        """T487 (row A17): an installation complete for every pin is kept (setup downloads and builds nothing), but one whose
        manifest records another DIAMOND than the runtime's is not ready, so ``funsuite setup --tools refhits`` builds it again."""
        root, manifest = built
        rebuilt: list[Path] = []
        monkeypatch.setattr(refdb, "build_databases", lambda path, reporter=None: rebuilt.append(path) or manifest)
        assert refdb.check_refhits_health()["ready"] and refdb.bootstrap_refhits() == root and rebuilt == []
        monkeypatch.setattr(refdb, "diamond_version", lambda limit: "2.2.9")
        health = refdb.check_refhits_health()
        assert not health["ready"] and health["diamond_version"] == "2.2.9" and health["diamond_version_at_build"] == "2.2.8"
        assert "built with DIAMOND 2.2.8" in health["errors"][0] and "is 2.2.9" in health["errors"][0]
        assert refdb.bootstrap_refhits() == root and rebuilt == [root]

    def test_an_installation_of_other_pins_or_another_leakage_list_is_refused(self, built, monkeypatch):
        root, manifest = built
        original = refdb.SOURCES
        current = refdb.BUILDER_VERSION
        monkeypatch.setattr(refdb, "BUILDER_VERSION", "99")
        assert f"builder version {current}" in refdb.check_refhits_health()["errors"][0]
        monkeypatch.setattr(refdb, "BUILDER_VERSION", current)
        monkeypatch.setattr(refdb, "SOURCES", tuple(dataclasses.replace(s, release="9.9") if s.key == "mite" else s for s in original))
        error = refdb.check_refhits_health()["errors"][0]
        assert "MITE in" in error and "is not release 9.9 as pinned" in error
        monkeypatch.setattr(refdb, "SOURCES", original)
        assert refdb.check_refhits_health()["ready"]
        monkeypatch.setattr(refdb, "leakage_sha256", lambda: "f" * 64)
        assert "another leakage list" in refdb.check_refhits_health()["errors"][0]

    def test_nothing_installed_or_no_diamond_is_a_preflight_failure(self, tmp_path, monkeypatch):
        monkeypatch.setenv("FUNSUITE_REFHITS_DIR", str(tmp_path / "none"))
        health = refdb.check_refhits_health()
        assert health["ready"] is False and health["binaries"]["diamond"] is False
        assert "FUNSUITE_MIBIG_BLAST_ENV is not set" in health["errors"][0]
        assert "characterized-reference databases are not installed" in health["errors"][1]

    def test_a_download_that_is_not_the_pinned_file_installs_nothing(self, tmp_path, monkeypatch, fake_diamond):
        root = tmp_path / "refhits"
        broken = tuple(
            dataclasses.replace(s, files=(dataclasses.replace(s.files[0], sha256="0" * 64), *s.files[1:])) if s.key == "mite" else s
            for s in fake_diamond
        )
        with pytest.raises(refdb.PinMismatch, match="mite_data-1.32.zip: size"):
            refdb.build_databases(root, threads=1, sources=broken)
        assert [p.name for p in root.iterdir()] == []

    def test_the_archive_route_must_give_the_database_the_division_file_gives(self, tmp_path, monkeypatch, fake_diamond):
        archive = _archive(tmp_path)
        monkeypatch.setattr(refdb, "SWISSPROT_ARCHIVE_URL", archive.as_uri())
        swissprot = next(s for s in fake_diamond if s.key == "swissprot_fungi")
        moved = dataclasses.replace(
            swissprot, files=(dataclasses.replace(swissprot.files[0], sha256="0" * 64),), built_sha256={"faa": "1" * 64, "refs": "2" * 64}
        )
        sources = tuple(moved if s.key == "swissprot_fungi" else s for s in fake_diamond)
        with pytest.raises(RuntimeError, match="from the release archive is not the database the pinned division file gives"):
            refdb.build_databases(tmp_path / "refhits", threads=1, sources=sources)
        # with the pinned sha256 of the division file's database, the archive's entries are accepted
        root = tmp_path / "ok"
        reference = refdb.build_databases(tmp_path / "division", threads=1, sources=fake_diamond)["databases"]["swissprot_fungi"]
        good = dataclasses.replace(moved, built_sha256={"faa": reference["fasta_sha256"], "refs": reference["refs_sha256"]})
        manifest = refdb.build_databases(root, threads=1, sources=tuple(good if s.key == "swissprot_fungi" else s for s in fake_diamond))
        assert manifest["databases"]["swissprot_fungi"]["route"] == "release_archive"
        assert manifest["databases"]["swissprot_fungi"]["fasta_sha256"] == reference["fasta_sha256"]


# --------------------------------------------------------------------------------------------------------------------
# The rows


class TestTheRows:
    def test_the_level_hints(self):
        t = refhits.ref_hit_thresholds()
        assert t == {"e1_min_identity": 0.5, "e1_min_coverage": 0.8, "e3_min_identity": 0.3}
        assert level_hint(0.50, 0.80, 0.80, True, t) == "E1"
        assert level_hint(0.50, 0.80, 0.79, True, t) == "E3"  # both coverages
        assert level_hint(0.99, 1.0, 1.0, False, t) == "E3"  # only an experimental reference is an E1 candidate
        assert level_hint(0.30, 0.5, 0.5, True, t) == "E3"
        assert level_hint(0.299, 1.0, 1.0, True, t) == "E4"
        assert "bgc_annotate" in FIXED_SECTIONS and TOOL_DEFAULTS["bgc_annotate"]["ref_hit_e1_min_identity"] == 0.50

    def test_gliz_finds_itself_in_swiss_prot_and_is_e1_but_a_regulator_s_phenotype_transfers_no_function(self, annotated):
        sample, _report = annotated
        rows = [r for r in _rows(sample, "AFUA_6G09630") if r["db_name"] == "swissprot_fungi"]
        top = rows[0]
        assert top["feature_id"] == "swissprot_fungi:Q4WMK0" and top["feature_type"] == "ref_hit"
        assert top["tool"] == "DIAMOND" and top["method"] == "upstream:diamond@2.2.8" and top["db_version"] == "2026_03"
        assert float(top["identity"]) == 1.0 and top["evidence_class"] == "sequence_similarity"
        q = top["qualifiers"]
        # T468 (board decision 61): its FUNCTION says it regulates gliotoxin production and contributes to virulence, experiments of a
        # phenotype and no activity (T445). The hit at identity 1.0 is an E1 candidate again, as before T445: the LEVEL is any
        # experimental evidence. The FUNCTION does not transfer: no activity is shown and the entry states no EC, and the row says why.
        assert top["level_hint"] == "E1" and q["e1_candidate"] is True and q["experimental"] is True and q["experimental_activity"] is False
        assert q["experimental_claims"] == ["phenotype"] and q["ec_transferable"] == []
        assert q["function_withheld"] == "its Swiss-Prot entry has experimental evidence of a phenotype, not of an activity" and "e1_withheld" not in q
        assert q["rank"] == 1 and q["taxon_is_fungal"] is True
        assert q["name"] == "C6 finger domain transcription factor gliZ" and q["database"] == "Swiss-Prot Fungi"
        assert set(refdb.METADATA_KEYS) <= set(q) and q["level_note"] == refhits.LEVEL_NOTE
        assert [r["qualifiers"]["rank"] for r in rows] == list(range(1, len(rows) + 1))
        assert [float(r["score"]) for r in rows] == sorted((float(r["score"]) for r in rows), reverse=True)

    def test_pyr4_finds_itself_in_swiss_prot_as_an_e1_candidate_through_an_activity_claim(self, annotated):
        sample, _report = annotated
        (top,) = [r for r in _rows(sample, "AFUA_6G13950") if r["feature_id"] == "swissprot_fungi:Q4WLD2"]
        q = top["qualifiers"]
        assert float(top["identity"]) == 1.0 and top["level_hint"] == "E1" and q["e1_candidate"] is True and q["experimental"] is True
        assert q["experimental_activity"] is True and q["ec_transferable"] == q["ec"] and q["ec"]
        assert q["experimental_claims"][0] == "activity" and q["activity_claims"] and "function_withheld" not in q
        # a weaker neighbour (Terpene cyclase penB, identity 0.53) has only membership claims: the E1 thresholds are met and the level is E1,
        # and no function transfers from it
        (weak,) = [r for r in _rows(sample, "AFUA_6G13950") if r["feature_id"] == "swissprot_fungi:A0A0E3D8M2"]
        assert weak["level_hint"] == "E1" and weak["qualifiers"]["experimental"] is True and weak["qualifiers"]["experimental_activity"] is False
        assert weak["qualifiers"]["ec_transferable"] == [] and "not of an activity" in weak["qualifiers"]["function_withheld"]

    def test_the_fumiquinazoline_nrps_finds_its_mibig_entry_with_its_category(self, annotated):
        sample, _report = annotated
        (row,) = [r for r in _rows(sample, "AFUA_6G12080") if r["feature_id"] == "mibig:BGC0000355:EAL89049.1"]
        q = row["qualifiers"]
        assert row["level_hint"] == "E1" and q["mibig_accession"] == "BGC0000355" and q["mibig_category"] == ["Scaffold biosynthesis"]
        assert q["experimental"] is True and q["experimental_basis"]

    def test_an_inferred_mite_reaction_is_no_e1_and_its_reactions_are_carried(self, annotated):
        sample, _report = annotated
        (row,) = [r for r in _rows(sample, "AFUA_6G14030") if r["db_name"] == "mite"]
        q = row["qualifiers"]
        assert q["mite_accession"] == "MITE0000511" and q["experimental"] is False and row["level_hint"] in ("E3", "E4")
        assert q["mite_reaction"][0]["evidence"] == [refdb.MITE_INFERENCE_CODE]
        # an organism MITE could not resolve leaves taxon_is_fungal unknown, never false
        unresolved = [r for r in _rows(sample, "AFUA_6G09760") if r["db_name"] == "mite" and r["qualifiers"]["organism"] == "Not found"]
        assert unresolved and all(r["qualifiers"]["taxon_is_fungal"] is None for r in unresolved)

    def test_funbgcs_hits_are_never_e1(self, annotated):
        sample, _report = annotated
        rows = [r for r in _table(sample) if r["db_name"] == "funbgcs"]
        assert rows and {r["level_hint"] for r in rows} <= {"E3", "E4"}
        assert all(r["qualifiers"]["experimental"] is False and r["qualifiers"]["source_details"]["funbgcs_entry"] for r in rows)

    def test_a_protein_with_no_hit_is_searched_and_has_no_row(self, annotated):
        sample, report = annotated
        assert _rows(sample, "AFUA_6G00330") == []
        (run,) = [r for r in report.tool_runs if r.annotator == ANNOTATOR]
        assert run.status == "done" and run.keys_searched == 9 and run.keys_with_rows == 8 and run.tool == "DIAMOND"
        assert [db.name for db in run.databases] == ["mibig", "mite", "swissprot_fungi", "funbgcs"]
        assert [db.version for db in run.databases] == ["5.0rc1 (pre-release)", "1.32", "2026_03", refdb.FUNBGCS.release]

    def test_every_hit_is_one_row_and_the_rows_are_diamonds_numbers(self, annotated):
        sample, _report = annotated
        table = _table(sample)
        assert len(table) == _fixture_rows()
        hits = {
            (row.split("\t")[0], row.split("\t")[1]): row.split("\t")
            for s in refdb.SOURCES
            for row in (FIXTURE / f"diamond_{s.key}.tsv").read_text().splitlines()
        }
        for row in table:
            raw = hits[(row["seq_key"], row["feature_id"].split(":", 1)[1])]
            assert float(row["identity"]) == round(float(raw[2]) / 100, 6)
            assert float(row["q_coverage"]) == round(float(raw[12]) / 100, 6) and float(row["t_coverage"]) == round(float(raw[13]) / 100, 6)
            assert (int(row["q_start"]), int(row["q_end"])) == (int(raw[6]), int(raw[7])) and float(row["evalue"]) == float(raw[10])

    def test_a_subject_with_no_metadata_fails_the_chunk(self):
        database = refdb.InstalledDatabase("mite", "MITE", "1.32", Path("x"), Path("y"), "0" * 64, "0" * 64, 1)
        hit = {"qseqid": "q", "sseqid": "MITE9", "pident": 50.0, "qcovhsp": 90.0, "scovhsp": 90.0, "bitscore": 1.0, "evalue": 1e-9,
               "qstart": 1, "qend": 2, "sstart": 1, "send": 2, "qlen": 2, "slen": 2, "length": 2}
        with pytest.raises(ValueError, match="not a reference of mite"):
            hit_rows({"mite": [hit]}, {"mite": {}}, [database], "2.2.8", refhits.ref_hit_thresholds())


# --------------------------------------------------------------------------------------------------------------------
# The annotator in the runner: summary, cache, chunks, raw files


class TestTheAnnotator:
    def test_the_summary_counts_the_hits_per_database_and_the_e1_candidates(self, annotated):
        _sample, report = annotated
        summary = report.metadata["annotator_summaries"][ANNOTATOR]
        assert summary["genes"] == 9 and summary["genes_with_hit"] == 8 and summary["benchmark"] is False
        assert summary["databases"]["funbgcs"]["genes_with_experimental_hit"] == 0
        assert "AFUA_6G13950" in summary["e1_candidate_genes"] and "AFUA_6G12080" in summary["e1_candidate_genes"]
        assert "AFUA_6G09630" in summary["e1_candidate_genes"]  # gliZ: an experiment of a phenotype is the level E1 again (T468)
        # ... and transfers no function: none of its E1 candidates shows an activity; Pyr4's does
        assert "AFUA_6G09630" in summary["e1_function_withheld_genes"] and "AFUA_6G13950" not in summary["e1_function_withheld_genes"]
        assert summary["genes_with_e1_function_withheld"] == len(summary["e1_function_withheld_genes"])
        assert "e1_withheld_genes" not in summary and summary["genes_with_experimental_activity_hit"] <= summary["genes_with_experimental_hit"]
        assert summary["evidence_rules"]["activity_claim_categories"] == ["activity"]
        assert summary["rows"]["gene_rows"] == _fixture_rows() and sum(summary["level_hints"].values()) == _fixture_rows()
        assert summary["diamond"]["proteins_searched_now"] == 9 and summary["diamond"]["hits_now"] == _fixture_rows()
        # T491: the MIBiG release of this search is recorded apart from KnownClusterBlast's data version, flagged as a pre-release
        assert summary["refhits_mibig_release"] == "5.0rc1" and summary["refhits_mibig_release_status"] == "pre-release"
        assert summary["databases"]["mibig"]["release"] == "5.0rc1 (pre-release)"

    def test_a_rerun_reads_the_cache_and_writes_the_same_bytes(self, annotated):
        sample, _report = annotated
        table = sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)
        first = table.read_bytes()
        raw = sorted(p.name for p in (sample / "bgc_annotate" / "raw" / ANNOTATOR).glob("*/*"))
        assert raw == [f"diamond_{s.key}.tsv" for s in sorted(refdb.SOURCES, key=lambda s: s.key)]
        report = _run(sample)
        assert FixtureSearch.calls == [9] and table.read_bytes() == first
        assert report.metadata["annotator_summaries"][ANNOTATOR]["diamond"]["proteins_from_cache"] == 9

    def test_a_change_of_what_counts_as_experimental_re_reads_the_kept_tables_and_runs_no_search(self, tmp_path, fixture_search, monkeypatch):
        """T468: the thresholds, the evidence rules, the rows version and the vocabulary are the READING key: a change makes the runner read
        each cached chunk's DIAMOND tables again (``ReferenceHomology.reread``), DIAMOND runs on nothing, and the cache key (the tool run)
        is the same."""
        sample = _tree(tmp_path)
        _run(sample)
        manifest = lambda: json.loads((sample / "bgc_annotate" / "cache" / ANNOTATOR / "manifest.json").read_text())  # noqa: E731
        first = manifest()
        gliz = lambda: next(r for r in _rows(sample, "AFUA_6G09630") if r["feature_id"] == "swissprot_fungi:Q4WMK0")  # noqa: E731
        assert gliz()["level_hint"] == "E1" and "reading_key" in first and "thresholds" not in first["parameters"] and "rows_version" not in first["parameters"]
        assert set(first["reading_parameters"]) == {"thresholds", "evidence_rules", "rows_version", "vocabulary_version", "taxon_relation"}
        table = (sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes()
        # the PI narrows the level: a phenotype no longer makes a reference an E1 reference
        section = dict(TOOL_DEFAULTS["bgc_annotate"])
        monkeypatch.setitem(
            TOOL_DEFAULTS, "bgc_annotate", {**section, "ref_hit_e1_claim_categories": ["activity", "activity_hedged", "pathway_membership", "localisation", "other"]}
        )
        report = _run(sample)
        again = manifest()
        assert FixtureSearch.calls == [9], "DIAMOND ran again"
        assert again["cache_key"] == first["cache_key"] and again["reading_key"] != first["reading_key"]
        assert gliz()["level_hint"] == "E3" and gliz()["qualifiers"]["experimental"] is False and "function_withheld" not in gliz()["qualifiers"]
        cache = report.metadata["cache"][ANNOTATOR]
        assert (cache["chunks_reread"], cache["chunks_run"], cache["proteins_reread"]) == (1, 0, 9)
        assert (sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes() != table
        # and back: the same rules give the same bytes again
        monkeypatch.setitem(TOOL_DEFAULTS, "bgc_annotate", section)
        _run(sample)
        assert FixtureSearch.calls == [9] and (sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes() == table

    # Af293 and its species, as the NCBI taxonomy has them (taxids 330879 and 746128): the fixture's Swiss-Prot entry of GliZ is Af293's own
    AF293 = ((746128, 17, "species", "Aspergillus fumigatus"), (330879, 746128, "strain", "Aspergillus fumigatus Af293"))

    def test_every_hit_says_how_its_organism_is_related_to_the_genome_t437(self, tmp_path, fixture_search, monkeypatch):
        """T437 (decision 56, audit C03): the relation of each reference's organism to the genome, from the pinned taxonomy. GliZ's own Swiss-Prot
        entry is Af293's (R0 at identity 1.0), a reference whose taxid the taxonomy does not know is ``not_assessed`` (never guessed), and the
        summary counts both."""
        taxon_testkit.install_for_unit_tests(monkeypatch, tmp_path / "taxonomy", self.AF293)
        sample = _tree(tmp_path / "t", {"tax_id": "taxon:330879", "organism": "Aspergillus fumigatus Af293", "strain": "Af293"})
        report = _run(sample)
        (top,) = [r for r in _rows(sample, "AFUA_6G09630") if r["feature_id"] == "swissprot_fungi:Q4WMK0"]
        q = top["qualifiers"]
        assert (q["taxon_relation"], q["taxon_relation_name"], q["taxon_relation_basis"], q["non_independent"]) == ("R0", "own_record", "same_taxid_own_record", True)
        assert (q["ref_taxid"], q["ref_taxid_source"], q["ref_taxon_name"], q["ref_species"]) == (330879, "reference_record", "Aspergillus fumigatus Af293", "Aspergillus fumigatus")
        assert q["taxon_relation_method"] == "funsuite-heuristic:taxon-relation" and q["taxonomy_snapshot"] == "2000-01-01"
        assert top["method"] == "upstream:diamond@2.2.8"  # the relation is a FunSuite rule beside DIAMOND's own numbers, never instead of them
        unknown = [r["qualifiers"] for r in _table(sample) if r["qualifiers"]["ref_taxid_source"] == "unresolved"]
        assert unknown and all(u["taxon_relation"] == "not_assessed" and u["non_independent"] is False and u["ref_taxid"] is None for u in unknown)
        summary = report.metadata["annotator_summaries"][ANNOTATOR]["taxon_relation"]
        assert summary["genome_taxon"]["taxid"] == 330879 and summary["genome_taxon"]["source"] == "sample_tax_id"
        assert summary["gene_rows_by_relation"]["R0"] >= 1 and summary["gene_rows_by_relation"]["not_assessed"] >= 1
        assert summary["e1_candidate_genes"] == summary["e1_candidate_genes_with_independent_donor"] + summary["e1_candidate_genes_only_non_independent_donors"] + summary["e1_candidate_genes_relation_not_assessed"]
        assert summary["synonym_table"]["curation_status"] == "reviewed" and summary["rules"]["non_independent_relations"] == ["R0", "R1", "R2"]

    def test_a_genome_that_records_no_taxon_gives_every_row_not_assessed_and_the_summary_says_why(self, tmp_path, fixture_search, monkeypatch):
        taxon_testkit.install_for_unit_tests(monkeypatch, tmp_path / "taxonomy", self.AF293)
        sample = _tree(tmp_path / "t")
        report = _run(sample)
        assert {r["qualifiers"]["taxon_relation"] for r in _table(sample)} == {"not_assessed"}
        assert {r["qualifiers"]["taxon_relation_basis"] for r in _table(sample)} == {"genome_taxon_not_recorded"}
        assert all(r["qualifiers"]["non_independent"] is False for r in _table(sample))
        summary = report.metadata["annotator_summaries"][ANNOTATOR]["taxon_relation"]
        assert summary["genome_taxon"]["taxid"] is None and "neither an NCBI taxid nor an organism" in summary["genome_taxon"]["reason"]
        assert set(summary["gene_rows_by_relation"]) == {"not_assessed"} and summary["e1_candidate_genes_relation_not_assessed"] == summary["e1_candidate_genes"]

    def test_another_genome_taxon_re_reads_the_kept_tables_and_runs_no_search_t437(self, tmp_path, fixture_search, monkeypatch):
        """The genome's taxon is part of the READING key (``taxon_relation`` of ``reading_parameters``): the same proteins of a genome at the species
        rank read again from DIAMOND's kept tables, with the species relation instead of the strain's own record."""
        taxon_testkit.install_for_unit_tests(monkeypatch, tmp_path / "taxonomy", self.AF293)
        sample = _tree(tmp_path / "t", {"tax_id": "taxon:330879"})
        _run(sample)
        key = lambda: json.loads((sample / "bgc_annotate" / "cache" / ANNOTATOR / "manifest.json").read_text())  # noqa: E731
        first = key()
        relation = lambda: next(r for r in _rows(sample, "AFUA_6G09630") if r["feature_id"] == "swissprot_fungi:Q4WMK0")["qualifiers"]["taxon_relation"]  # noqa: E731
        assert relation() == "R0"
        report_path = sample / step_reports.BGC_MINING_REPORT
        data = json.loads(report_path.read_text())
        data["tax_id"] = "taxon:746128"  # the species: the strain of a record is not known
        report_path.write_text(json.dumps(data), encoding="utf-8")
        _run(sample)
        again = key()
        assert FixtureSearch.calls == [9], "DIAMOND ran again"
        assert again["cache_key"] == first["cache_key"] and again["reading_key"] != first["reading_key"]
        assert relation() == "R2"

    def test_a_chunk_whose_tables_are_gone_runs_again_and_a_missing_table_fails_the_re_read(self, tmp_path, fixture_search, monkeypatch):
        sample = _tree(tmp_path)
        _run(sample)
        raw = sample / "bgc_annotate" / "raw" / ANNOTATOR
        (chunk,) = list(raw.iterdir())
        monkeypatch.setattr(refhits, "ROWS_VERSION", "test-next")
        (chunk / "diamond_mite.tsv").unlink()
        report = _run(sample)  # the re-read fails on the missing table: recorded, the chunk and its other tables stay
        (run,) = [r for r in report.tool_runs if r.annotator == ANNOTATOR]
        assert run.status != "done" and "diamond_mite.tsv" in json.dumps(run.model_dump(mode="json")) and FixtureSearch.calls == [9]
        assert (chunk / "diamond_mibig.tsv").is_file()

    def test_chunks_give_the_rows_one_search_gives(self, tmp_path, fixture_search, monkeypatch):
        whole = _tree(tmp_path / "one")
        _run(whole)
        monkeypatch.setattr(ReferenceHomology, "chunk_size", 4)
        split = _tree(tmp_path / "three")
        _run(split)
        assert sorted(FixtureSearch.calls) == [1, 4, 4, 9]
        read = lambda s: (s / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes()  # noqa: E731
        assert read(whole) == read(split)

    def test_benchmark_mode_names_the_benchmark_databases_and_another_cache(self, tmp_path, fixture_search, monkeypatch):
        sample = _tree(tmp_path)
        report = _run(sample)
        key = json.loads((sample / "bgc_annotate" / "cache" / ANNOTATOR / "manifest.json").read_text())["cache_key"]
        monkeypatch.setattr(ReferenceHomology, "benchmark", True)
        bench = _run(sample)
        (run,) = [r for r in bench.tool_runs if r.annotator == ANNOTATOR]
        assert [db.name for db in run.databases] == ["mibig_benchmark", "mite_benchmark", "swissprot_fungi_benchmark", "funbgcs_benchmark"]
        assert json.loads((sample / "bgc_annotate" / "cache" / ANNOTATOR / "manifest.json").read_text())["cache_key"] != key
        assert report.metadata["annotator_summaries"][ANNOTATOR]["benchmark"] is False
        assert bench.metadata["annotator_summaries"][ANNOTATOR]["benchmark"] is True


# --------------------------------------------------------------------------------------------------------------------
# The standalone command


def test_funsuite_refhits_writes_its_table_and_record(tmp_path):
    query = tmp_path / "q.faa"
    query.write_text("".join(f">{sequence_key(seq)} {tag}\n{seq}\n" for tag, seq in _proteins().items()), encoding="utf-8")
    proteins, skipped = read_query_fasta(query)
    assert len(proteins) == 9 and skipped == []
    record = run_refhits(proteins, tmp_path / "out", 2, fresh_limit(), search=FixtureSearch())
    assert record["hits"] == _fixture_rows() and record["queries"] == 9 and record["queries_with_hit"] == 8
    assert record["method"] == "upstream:diamond@2.2.8" and [db["name"] for db in record["databases"]] == ["mibig", "mite", "swissprot_fungi", "funbgcs"]
    rows = list(csv.DictReader((tmp_path / "out" / refhits.STANDALONE_TABLE).open(), delimiter="\t"))
    assert len(rows) == _fixture_rows() and list(rows[0]) == list(refhits.STANDALONE_COLUMNS)
    gliz = next(r for r in rows if r["query"] == _key("AFUA_6G09630") and r["reference_id"] == "Q4WMK0")
    assert gliz["level_hint"] == "E1" and gliz["experimental"] == "true" and gliz["database"] == "Swiss-Prot Fungi"
    assert gliz["experimental_claims"] == "phenotype" and "not of an activity" in gliz["function_withheld"] and gliz["experimental_activity"] == "false"
    pyr4 = next(r for r in rows if r["query"] == _key("AFUA_6G13950") and r["reference_id"] == "Q4WLD2")
    assert pyr4["level_hint"] == "E1" and pyr4["experimental"] == "true" and pyr4["function_withheld"] == ""
    assert pyr4["experimental_activity"] == "true" and pyr4["ec_transferable"] == pyr4["ec"] != ""
    assert sorted(p.name for p in (tmp_path / "out" / "raw").iterdir()) == [f"diamond_{s.key}.tsv" for s in sorted(refdb.SOURCES, key=lambda s: s.key)]
    assert json.loads((tmp_path / "out" / refhits.STANDALONE_RECORD).read_text()) == record


def test_a_query_fasta_with_a_repeated_identifier_or_no_protein_is_refused(tmp_path):
    path = tmp_path / "q.faa"
    path.write_text(">a\nMKV\n>a\nMKW\n")
    with pytest.raises(ValueError, match="the identifier a is used twice"):
        read_query_fasta(path)
    path.write_text(">a\nMK*V\n")
    with pytest.raises(ValueError, match="holds no protein to search"):
        read_query_fasta(path)
    path.write_text(">a\nMK*V\n>b\nMKV*\n")
    assert read_query_fasta(path) == ([("b", "MKV")], ["a: the translation holds an internal stop (*) at residue 3"])


@pytest.mark.parametrize(
    "argv, says",
    [
        (["refhits"], "one of the two"),
        (["refhits", "results/S", "--fasta", "x.faa"], "one of the two"),
        (["refhits", "--fasta", "x.faa"], "--fasta needs --output"),
    ],
)
def test_the_command_asks_for_one_input(argv, says, capsys):
    from funsuite_bgc_np.cli import main

    with pytest.raises(SystemExit) as stop:
        main(argv)
    assert stop.value.code == 2 and says in capsys.readouterr().err


def test_the_adapter_runs_the_command(tmp_path, monkeypatch):
    sys.path.insert(0, str(REPO_ROOT / "workflow" / "scripts"))
    try:
        from factory import ToolAdapterFactory
    finally:
        sys.path.remove(str(REPO_ROOT / "workflow" / "scripts"))
    adapter = ToolAdapterFactory.get_adapter("refhits", timeout_min=30)
    seen: list[list[str]] = []
    monkeypatch.setattr(adapter, "_execute_command", lambda cmd, log_file=None: seen.append(cmd))
    assert adapter.run(tmp_path / "S1", tmp_path / "out", threads=3).name == "refhits.json"
    assert adapter.run(tmp_path / "p.faa", tmp_path / "out", config={"benchmark": True}, threads=3)
    assert seen[0][:3] == ["funsuite", "refhits", str(tmp_path / "S1")] and "--benchmark" not in seen[0]
    assert seen[1][:4] == ["funsuite", "refhits", "--fasta", str(tmp_path / "p.faa")] and "--benchmark" in seen[1]
    assert seen[1][seen[1].index("--cpus") + 1] == "3" and seen[1][seen[1].index("--timeout-min") + 1] == "30"


# --------------------------------------------------------------------------------------------------------------------
# The wiring


def test_the_annotator_is_a_default_that_needs_the_reference_databases():
    from funsuite_bgc_np.setup_tools import KNOWN_TOOLS, SETUP_STEP_BY_TOOL

    assert ANNOTATORS[ANNOTATOR] is ReferenceHomology and ANNOTATOR in default_annotator_names()
    assert ReferenceHomology.reads_bgc_mining_tools == () and ReferenceHomology.reads_runs == ()
    assert ANNOTATOR in annotators_for_bgc_mining(["funbgcex"]) and "refhits" in annotator_tools(None)
    assert ReferenceHomology.chunk_size == 500 and ReferenceHomology.cpus_per_chunk is None
    assert "refhits" in KNOWN_TOOLS and SETUP_STEP_BY_TOOL["refhits"].helpers == ("mibig_blast",)
    assert TOOL_TIMEOUTS_MIN["refhits"] == 1440
    for config in ("config/config.yaml", ".tests/integration/config/config.yaml"):
        text = (REPO_ROOT / config).read_text(encoding="utf-8")
        assert '    - "reference_homology"' in text


# --------------------------------------------------------------------------------------------------------------------
# Integration: the real DIAMOND


def _diamond_or_skip() -> None:
    if refdb.diamond_problem():
        pytest.skip(f"DIAMOND is not reachable: {refdb.diamond_problem()}")


@pytest.mark.integration
def test_the_real_build_and_search_on_the_fixture_sources(tmp_path, monkeypatch):
    """DIAMOND 2.2.8 (``FUNSUITE_MIBIG_BLAST_ENV``) builds the four databases from the fixture's sources and finds GliZ
    and FmqA as themselves; the benchmark databases built from the package's leakage list keep neither copy of a
    leakage protein."""
    _diamond_or_skip()
    _with_mibig_inputs(monkeypatch, tmp_path / "taxonomy")
    monkeypatch.setattr(refdb, "SOURCES", _fixture_sources())
    root = tmp_path / "refhits"
    monkeypatch.setenv("FUNSUITE_REFHITS_DIR", str(root))
    manifest = refdb.build_databases(root, threads=2, sources=refdb.SOURCES)
    assert refdb.check_refhits_health()["ready"]
    proteins = [(sequence_key(seq), seq) for seq in _proteins().values()]
    record = run_refhits(proteins, tmp_path / "out", 2, fresh_limit(), search=refdb.ReferenceSearch(root))
    rows = list(csv.DictReader((tmp_path / "out" / refhits.STANDALONE_TABLE).open(), delimiter="\t"))
    found = {(r["query"], r["reference_id"]): r for r in rows}
    assert found[(_key("AFUA_6G09630"), "Q4WMK0")]["identity"] == "1.0"
    assert found[(_key("AFUA_6G12080"), "BGC0000355:EAL89049.1")]["level_hint"] == "E1"
    assert record["hits"] == len(rows)
    # the benchmark copy of each database holds exactly what the excluded table does not name
    excluded = {(row["database"], row["reference_id"]) for row in csv.DictReader((root / refdb.BENCHMARK_EXCLUDED_FILE).open(), delimiter="\t")}
    for source in refdb.SOURCES:
        full = {line[1:].strip() for line in (root / f"{source.key}.faa").open() if line.startswith(">")}
        bench = {line[1:].strip() for line in (root / f"{source.key}_benchmark.faa").open() if line.startswith(">")}
        assert bench == {ref for ref in full if (source.key, ref) not in excluded}
        assert manifest["databases"][source.key]["benchmark"]["entries"] == len(bench)


@pytest.mark.integration
def test_the_installed_databases_answer_like_the_fixture(tmp_path):
    """With ``funsuite setup --tools refhits`` run and DIAMOND reachable, the real search of the fixture's proteins gives
    the fixture's tables."""
    health = refdb.check_refhits_health()
    if not health["ready"]:
        pytest.skip("the characterized-reference databases are not installed: " + "; ".join(health["errors"]))
    query = tmp_path / "query.faa"
    query.write_text("".join(f">{sequence_key(seq)}\n{seq}\n" for seq in _proteins().values()), encoding="utf-8")
    hits, _ = refdb.ReferenceSearch().search(query, tmp_path, 2, fresh_limit())
    key = lambda h: (h["qseqid"], h["sseqid"])  # noqa: E731
    for source in refdb.SOURCES:
        expected = refdb.parse_hits((FIXTURE / f"diamond_{source.key}.tsv").read_text(encoding="utf-8"))
        assert sorted(hits[source.key], key=key) == sorted(expected, key=key), source.key
