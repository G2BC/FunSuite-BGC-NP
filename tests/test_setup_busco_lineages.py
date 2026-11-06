"""The BUSCO odb12.2 lineage datasets of ``funsuite setup --tools busco_lineages`` (T691; the eight datasets, the lean install and the kingdom fallback are
T701, decision 80): the pins, the installer and its assertions, the pre-flight, the lineage selection and the wiring. Synthetic datasets only (``tests/busco_lineages_testkit.py``: three to four markers each,
real HMMER3 profiles made by pyhmmer), stand-in downloads, well under a second each; the real archives are an integration matter (the live
check of the card)."""

from __future__ import annotations

import dataclasses
import json
import tarfile
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from busco_lineages_testkit import LINEAGES, SERVER, VERSION, SyntheticRelease, make_release, pack, pins_yaml, write_dataset

from funsuite_bgc_np import busco_lineages as busco
from funsuite_bgc_np.setup_tools import (
    DEEP_SHA256_CHECKS,
    KNOWN_TOOLS,
    SETUP_STEP_BY_TOOL,
    check_tool_health,
    setup_plan,
)
from funsuite_bgc_np.taxonomy import CURRENT, DELETED, UNKNOWN, Lineage, Resolution, TaxNode

REPO = Path(__file__).resolve().parents[1]

#: What the BUSCO data server's file_versions.tsv gave on 2026-11-04 and 2026-11-05 for the eight datasets (version date, md5): the pins must be these.
SERVER_ROWS = {
    "fungi_odb12.2": ("2026-05-13", "402c2efcc56ac17bce6c891d7b4d8aa7"),
    "ascomycota_odb12.2": ("2026-05-13", "523ea0ca03d2d56580206a7f753ecc07"),
    "basidiomycota_odb12.2": ("2026-05-13", "7153be08b7ab78b1b85d3efa97a65fd1"),
    "eurotiomycetes_odb12.2": ("2026-05-13", "4448c3cac41f38aa41246fb0ee7d61ad"),
    "sordariomycetes_odb12.2": ("2026-05-13", "6d0888ea05379d8cbe0187596113524d"),
    "dothideomycetes_odb12.2": ("2026-05-13", "4a4eb2def82636196ab843d87cbd0fb6"),
    "leotiomycetes_odb12.2": ("2026-05-13", "49532d0a45aa2ba61334eb90de1fb011"),
    "agaricales_odb12.2": ("2026-05-13", "99b185119b6be28cfa19f0079d18fff0"),
}
#: The marker counts, reproduced from the datasets themselves (``dataset.cfg`` ``number_of_BUSCOs``, equal to the number of profiles) on 2026-11-04 and 2026-11-05.
MARKERS = {
    "fungi_odb12.2": 1019,
    "ascomycota_odb12.2": 2557,
    "basidiomycota_odb12.2": 1811,
    "eurotiomycetes_odb12.2": 3424,
    "sordariomycetes_odb12.2": 3876,
    "dothideomycetes_odb12.2": 4064,
    "leotiomycetes_odb12.2": 3933,
    "agaricales_odb12.2": 3186,
}
#: The rank of each dataset's taxon in the NCBI Taxonomy.
RANKS = {"fungi_odb12.2": "kingdom", "ascomycota_odb12.2": "phylum", "basidiomycota_odb12.2": "phylum", "agaricales_odb12.2": "order"}


@pytest.fixture
def release(tmp_path: Path) -> SyntheticRelease:
    return make_release(tmp_path / "release")


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    directory = tmp_path / "installed"
    monkeypatch.setenv("FUNSUITE_BUSCO_LINEAGES_DIR", str(directory))
    return directory


@pytest.fixture
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("nothing is downloaded outside funsuite setup")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)


def installed(release: SyntheticRelease, root: Path) -> dict:
    return busco.build_installation(root, release.pins, opener=release.opener())


def node(taxid: int, rank: str, name: str, parent: int = 1) -> TaxNode:
    return TaxNode(taxid, parent, rank, name)


def lineage_of(*nodes: TaxNode, requested: int | None = None) -> Lineage:
    return Lineage(Resolution(requested or nodes[-1].taxid, nodes[-1].taxid, CURRENT), tuple(nodes))


FUNGI = (node(2759, "domain", "Eukaryota"), node(4751, "kingdom", "Fungi"), node(4890, "phylum", "Ascomycota"))
KINGDOM = FUNGI[:2]
EUROTIOMYCETES = (*FUNGI, node(147545, "class", "Eurotiomycetes"), node(5042, "order", "Eurotiales"), node(746128, "species", "Aspergillus fumigatus"))
DOTHIDEOMYCETES = (*FUNGI, node(147541, "class", "Dothideomycetes"), node(5043, "order", "Capnodiales"))
SACCHAROMYCETES = (*FUNGI, node(4891, "class", "Saccharomycetes"), node(4892, "order", "Saccharomycetales"), node(4932, "species", "Saccharomyces cerevisiae"))
BASIDIOMYCOTA = (*KINGDOM, node(5204, "phylum", "Basidiomycota"), node(5206, "species", "Cryptococcus neoformans"))
AGARICALES = (*KINGDOM, node(5204, "phylum", "Basidiomycota"), node(155619, "class", "Agaricomycetes"), node(5338, "order", "Agaricales"), node(5341, "species", "Agaricus bisporus"))
PUCCINIA = (*KINGDOM, node(5204, "phylum", "Basidiomycota"), node(162484, "class", "Pucciniomycetes"), node(5297, "species", "Puccinia graminis"))
RHIZOPUS = (*KINGDOM, node(1913637, "phylum", "Mucoromycota"), node(4827, "order", "Mucorales"), node(936053, "species", "Rhizopus delemar"))
ECOLI = (
    node(131567, "no rank", "cellular organisms"),
    node(2, "superkingdom", "Bacteria"),
    node(1224, "phylum", "Pseudomonadota"),
    node(1236, "class", "Gammaproteobacteria"),
    node(562, "species", "Escherichia coli"),
)


# --------------------------------------------------------------------------------------------------------------------
# The real pins


def test_the_package_pins_are_the_eight_datasets_of_decision_80() -> None:
    pins = busco.load_pins()
    assert {pin.name for pin in pins.lineages} == set(SERVER_ROWS) and len(pins.lineages) == 8
    assert pins.release == "odb12.2" and pins.fallback == "fungi_odb12.2" and pins.fallback_pin.rank == "kingdom" and pins.fallback_pin.taxid == busco.FUNGI_TAXID == 4751
    assert pins.server == "https://busco-data.ezlab.org/v6/data"
    assert {pin.name: pin.markers for pin in pins.lineages} == MARKERS  # the marker counts the datasets themselves give
    for pin in pins.lineages:
        assert (pin.version, pin.md5) == SERVER_ROWS[pin.name], pin.name  # file_versions.tsv's dated version and md5
        assert pin.archive == f"{pin.name}.{pin.version}.tar.gz"
        assert pin.url(pins.server) == f"https://busco-data.ezlab.org/v6/data/lineages/{pin.archive}"
        assert pin.rank == RANKS.get(pin.name, "class"), pin.name
        # lean: the kept files are the markers' profiles and the four small files; the archive holds a great deal more
        assert pin.files == pin.markers + 4 and pin.archive_files > pin.files > pin.markers and pin.archive_bytes > pin.bytes > 0
    assert len({pin.taxid for pin in pins.lineages}) == 8
    assert sum(pin.size for pin in pins.lineages) == 6_056_026_761  # decision 80's 6.06 GB of archives


def test_the_class_level_datasets_hold_more_markers_than_the_phylum_set() -> None:
    """The reason for T691: FunARTS ships ascomycota_odb10 (1,706 markers); the class-level odb12.2 sets hold two to three times as many, and the kingdom set fewer."""
    pins = busco.load_pins()
    classes = [pin.markers for pin in pins.lineages if pin.rank == "class"]
    ascomycota = pins.by_name("ascomycota_odb12.2").markers
    assert min(classes) > ascomycota > 1706 and min(classes) / 1706 > 2.0
    assert pins.fallback_pin.markers < ascomycota  # the kingdom set is the coarsest, the one a sample with nothing finer uses


def test_the_pin_file_is_round_trippable_and_validated() -> None:
    pins = busco.load_pins()
    assert busco.parse_pins(pins_yaml(pins)) == pins
    text = pins_yaml(pins)
    with pytest.raises(busco.BuscoLineagesError, match="format 1"):
        busco.parse_pins(text.replace("format: 1", "format: 2"))
    with pytest.raises(busco.BuscoLineagesError, match="malformed md5"):
        busco.parse_pins(text.replace(pins.lineages[0].md5, "xyz", 1))
    with pytest.raises(busco.BuscoLineagesError, match="share a name or a taxid"):
        busco.parse_pins(text.replace(f"taxid: {pins.lineages[1].taxid}", f"taxid: {pins.lineages[0].taxid}", 1))
    with pytest.raises(busco.BuscoLineagesError, match="not one of the pinned"):
        busco.parse_pins(text.replace("fallback: fungi_odb12.2", "fallback: ascomycota_odb99.9"))
    with pytest.raises(busco.BuscoLineagesError, match="needs sha256"):
        busco.parse_pins(text.replace("sha256:", "sha257:", 1))
    with pytest.raises(busco.BuscoLineagesError, match="needs archive_files"):
        busco.parse_pins(text.replace("archive_files:", "archive_file:", 1))


def test_the_licence_and_the_essentiality_caveat_are_recorded() -> None:
    manifest = busco.manifest_record(busco.load_pins())
    assert "CC BY-ND 4.0" in manifest["licence"] and "NoDerivatives" in manifest["licence"] and "byte for byte" in manifest["licence"]
    assert "doi:10.1093/nar/gkae987" in manifest["citation"]
    assert "proxy for essentiality" in manifest["note"] and "not essentiality" in manifest["note"]
    assert manifest["hmmer"] == {"bindings": "pyhmmer", "min_version": "0.12.0", "hmmer": "3.4"}


def test_the_documents_carry_the_licence_and_the_setup_step() -> None:
    licences = (REPO / "docs" / "third_party_licenses.md").read_text(encoding="utf-8")
    notice = (REPO / "NOTICE").read_text(encoding="utf-8")
    assert "third_party/busco_lineages/" in licences and "CC BY-ND 4.0" in licences and "NoDerivatives" in licences
    assert "BUSCO" in notice and "Attribution-NoDerivatives 4.0" in notice and "gkae987" in notice


# --------------------------------------------------------------------------------------------------------------------
# A dataset: what the builder asserts


def test_a_synthetic_dataset_passes_every_assertion(tmp_path: Path) -> None:
    pin = make_release(tmp_path).pins.by_name("eurotiomycetes_odb12.2")
    directory = tmp_path / "unpacked" / pin.name
    assert busco.dataset_problems(directory, pin, read_profiles=True) == []
    assert busco.unpacked_problems(directory, pin) == []
    assert len(busco.marker_ids(directory)) == pin.markers == 3


@pytest.mark.parametrize(
    ("break_it", "expected"),
    [
        (lambda d: (d / "hmms" / "1001at147545.hmm").unlink(), "lists 2 markers, the pin has 3"),
        (lambda d: (d / "scores_cutoff").write_text("1000at147545\t5.0\n1001at147545\t6.0\n1002at147545\t7.0\n1003at147545\t8.0\n"), "scores_cutoff lists 4 markers"),
        (lambda d: (d / "lengths_cutoff").write_text("1000at147545\t5.0\t1.0\n1001at147545\t6.0\t1.0\n9999at147545\t7.0\t1.0\n"), "does not list the markers"),
        (lambda d: (d / "dataset.cfg").write_text((d / "dataset.cfg").read_text().replace("number_of_BUSCOs=3", "number_of_BUSCOs=4")), "number_of_BUSCOs='4'"),
        (lambda d: (d / "dataset.cfg").write_text((d / "dataset.cfg").read_text().replace("ncbi_taxid=147545", "ncbi_taxid=147550")), "ncbi_taxid='147550'"),
        (lambda d: (d / "dataset.cfg").write_text((d / "dataset.cfg").read_text().replace("OrthoDB_version=12.2", "OrthoDB_version=12.1")), "OrthoDB_version='12.1'"),
        (lambda d: (d / "dataset.cfg").write_text((d / "dataset.cfg").read_text().replace("creation_date=2026-05-13", "creation_date=2026-06-12")), "creation_date='2026-06-12'"),
        (lambda d: (d / "hmms" / "1000at147545.hmm").write_text("not a profile\n"), "does not open as a HMMER3 profile"),
        (lambda d: (d / "dataset.cfg").unlink(), "has no dataset.cfg"),
    ],
)
def test_the_builder_refuses_a_dataset_that_is_not_the_pinned_one(tmp_path: Path, break_it, expected: str) -> None:
    pin = make_release(tmp_path).pins.by_name("eurotiomycetes_odb12.2")
    directory = tmp_path / "unpacked" / pin.name
    break_it(directory)
    problems = busco.dataset_problems(directory, pin, read_profiles=True)
    assert problems and any(expected in problem for problem in problems), problems


def test_a_profile_named_for_another_marker_is_refused(tmp_path: Path) -> None:
    from busco_lineages_testkit import profile_text

    pin = make_release(tmp_path).pins.by_name("eurotiomycetes_odb12.2")
    directory = tmp_path / "unpacked" / pin.name
    (directory / "hmms" / "1000at147545.hmm").write_bytes(profile_text("999"))
    problems = busco.dataset_problems(directory, pin, read_profiles=True)
    assert any("named '999'" in problem for problem in problems), problems


def test_the_readers_give_the_cutoffs_and_descriptions(tmp_path: Path) -> None:
    pin = make_release(tmp_path).pins.by_name("sordariomycetes_odb12.2")
    directory = tmp_path / "unpacked" / pin.name
    assert busco.marker_ids(directory) == ["1000at147550", "1001at147550", "1002at147550", "1003at147550"]
    assert busco.read_scores_cutoff(directory) == {"1000at147550": 50.0, "1001at147550": 60.5, "1002at147550": 71.0, "1003at147550": 81.5}
    assert busco.read_lengths_cutoff(directory)["1002at147550"] == (202.0, 12.5)
    assert busco.read_marker_descriptions(directory)["1001at147550"] == "synthetic group 1"
    assert busco.read_dataset_cfg(directory)["number_of_BUSCOs"] == "4"
    assert busco.hmm_path(directory, "1001at147550").is_file()
    (directory / "scores_cutoff").write_text("1000at147550\n", encoding="utf-8")
    with pytest.raises(busco.BuscoLineagesError, match="needs 2 tab-separated fields"):
        busco.read_scores_cutoff(directory)


def test_a_dataset_profile_is_searchable_in_process_by_pyhmmer(tmp_path: Path) -> None:
    """The reason pyhmmer is the choice: the profile of a dataset opens and searches in process, and the marker's cutoff is the caller's to apply."""
    import pyhmmer
    from pyhmmer.easel import Alphabet, TextSequence
    from pyhmmer.plan7 import HMMFile

    pin = make_release(tmp_path).pins.by_name("ascomycota_odb12.2")
    directory = tmp_path / "unpacked" / pin.name
    marker = busco.marker_ids(directory)[0]
    with HMMFile(busco.hmm_path(directory, marker)) as handle:
        profiles = list(handle)
    assert [profile.name for profile in profiles] == [marker.split("at")[0]]
    query = TextSequence(name=b"q", sequence="MKVLAAGIVGLLLAQPSEA").digitize(Alphabet.amino())
    (top,) = pyhmmer.hmmsearch(profiles, [query])
    assert len(top) == 1 and top[0].score > busco.read_scores_cutoff(directory)[marker] - 50.0 and top[0].score > 0


def test_pyhmmer_problem_names_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    import pyhmmer

    assert busco.pyhmmer_problem() is None  # the root environment provides it
    monkeypatch.setattr(pyhmmer, "__version__", "0.11.0")
    assert "older than 0.12.0" in (busco.pyhmmer_problem() or "") and "environment.yml" in (busco.pyhmmer_problem() or "")
    monkeypatch.setattr(pyhmmer, "__version__", "0.12.3")
    assert busco.pyhmmer_problem() is None


# --------------------------------------------------------------------------------------------------------------------
# The installer


def test_install_writes_the_datasets_then_the_manifest_last(release: SyntheticRelease, root: Path) -> None:
    requests: list = []
    manifest = busco.build_installation(root, release.pins, opener=release.opener(requests))
    assert [request.full_url for request in requests] == [pin.url(SERVER) for pin in release.pins.lineages]
    assert all(request.get_header("User-agent") == "FunSuite-BGC-NP" for request in requests)
    assert sorted(path.name for path in (root / "lineages").iterdir()) == sorted(pin.name for pin in release.pins.lineages)
    assert json.loads((root / "manifest.json").read_text(encoding="utf-8")) == manifest
    assert manifest["lineages"] == [{**pin.record(), "read": "2026-11-04"} for pin in release.pins.lineages]
    for row in manifest["lineages"]:  # the card: per dataset the lineage name, the dated version, the md5, the marker count and the date read
        assert {"name", "version", "md5", "markers", "read"} <= set(row)
    assert manifest["release"] == "odb12.2" and manifest["builder_version"] == busco.BUILDER_VERSION
    # the archives and the staging directories are gone, the datasets are byte for byte what the archive held
    assert not (root / ".downloads").exists() and not list(root.glob(".*.unpack"))
    for pin in release.pins.lineages:
        assert busco.tree_digests(busco.lineage_dir(pin.name, root), content=True).content_sha256 == pin.content_sha256
    assert busco.installation_problems(root, release.pins, deep=True) == []


def test_the_preflight_is_ready_after_an_install_and_makes_no_request(release: SyntheticRelease, root: Path, monkeypatch: pytest.MonkeyPatch, no_network: None) -> None:
    installed(release, root)
    monkeypatch.setattr(busco, "load_pins", lambda: release.pins)
    health = busco.check_busco_lineages_health(release.pins)
    assert health["ready"] is True and health["errors"] == []
    assert health["packages"] == {"pyhmmer": True} and health["assets"]["manifest"] is True
    assert health["lineages"] == [pin.name for pin in release.pins.lineages]
    assert busco.deep_problems() == []


def test_a_second_install_keeps_what_is_there_and_downloads_nothing(release: SyntheticRelease, root: Path) -> None:
    installed(release, root)
    before = busco.tree_digests(root / "lineages", content=True)
    requests: list = []
    busco.build_installation(root, release.pins, opener=release.opener(requests))
    assert requests == [] and busco.tree_digests(root / "lineages", content=True) == before


def test_an_install_repairs_only_the_dataset_that_differs(release: SyntheticRelease, root: Path) -> None:
    installed(release, root)
    damaged = busco.lineage_dir("sordariomycetes_odb12.2", root)
    (damaged / "hmms" / "1000at147550.hmm").write_bytes(b"x" * 10)
    requests: list = []
    busco.build_installation(root, release.pins, opener=release.opener(requests))
    assert [request.full_url for request in requests] == [release.pins.by_name("sordariomycetes_odb12.2").url(SERVER)]
    assert busco.installation_problems(root, release.pins, deep=True) == []


def test_a_wrong_download_is_refused_and_nothing_is_installed(release: SyntheticRelease, root: Path, tmp_path: Path) -> None:
    pin = release.pins.lineages[0]  # the first to be fetched
    other = release.archives[release.pins.by_name("ascomycota_odb12.2").url(SERVER)]
    # Another dataset's archive cut or padded to exactly one byte more than the pin, so the size differs from the pin on every platform.
    # Served as it comes, two synthetic archives can have the same size (gzip's output depends on the zlib build), and a fixed padding can
    # land on the pin's size too (one byte did, on the Linux runner); the refusal would then be the md5's, which the digest test covers.
    wrong_archive = tmp_path / f"wrong-{pin.archive}"
    wrong_archive.write_bytes((other.read_bytes() + b"\0" * (pin.size + 1))[: pin.size + 1])
    assert wrong_archive.stat().st_size != pin.size
    swapped = {**release.archives, pin.url(SERVER): wrong_archive}
    wrong = dataclasses.replace(release, archives=swapped)
    with pytest.raises(busco.PinMismatch, match=r"has \d+ bytes, not the pinned"):
        busco.build_installation(root, release.pins, opener=wrong.opener())
    assert not (root / "manifest.json").exists() and not (root / "lineages").exists()
    assert not list((root / ".downloads").glob("*")) if (root / ".downloads").exists() else True


@pytest.mark.parametrize("field", ["md5", "sha256"])
def test_an_archive_with_the_right_size_but_another_digest_is_refused(release: SyntheticRelease, root: Path, field: str) -> None:
    pin = release.pins.lineages[0]
    bent = dataclasses.replace(pin, **{field: "0" * (32 if field == "md5" else 64)})
    pins = dataclasses.replace(release.pins, lineages=(bent, *release.pins.lineages[1:]))
    with pytest.raises(busco.PinMismatch, match=("md5 " if field == "md5" else "sha256 ")):
        busco.build_installation(root, pins, opener=release.opener())
    assert not (root / "manifest.json").exists()


def test_a_partial_download_is_resumed_with_a_range_request(release: SyntheticRelease, root: Path) -> None:
    pin = release.pins.by_name("sordariomycetes_odb12.2")
    archive = release.archives[pin.url(SERVER)]
    part = root / ".downloads" / f"{pin.archive}.part"
    part.parent.mkdir(parents=True)
    part.write_bytes(archive.read_bytes()[: pin.size // 3])
    requests: list = []
    subset = dataclasses.replace(release.pins, lineages=(pin,), fallback=pin.name)
    busco.build_installation(root, subset, opener=release.opener(requests))
    (request,) = requests
    assert request.get_header("Range") == f"bytes={pin.size // 3}-"
    assert busco.installation_problems(root, subset, deep=True) == []


def test_a_server_that_ignores_the_range_header_restarts_the_download(release: SyntheticRelease, root: Path) -> None:
    pin = release.pins.by_name("sordariomycetes_odb12.2")
    part = root / ".downloads" / f"{pin.archive}.part"
    part.parent.mkdir(parents=True)
    part.write_bytes(release.archives[pin.url(SERVER)].read_bytes()[:50])
    inner = release.opener()

    def ignores_range(request: urllib.request.Request, timeout: float = 0.0):
        request.headers.pop("Range", None)
        return inner(request, timeout)

    subset = dataclasses.replace(release.pins, lineages=(pin,), fallback=pin.name)
    busco.build_installation(root, subset, opener=ignores_range)
    assert busco.installation_problems(root, subset, deep=True) == []


def test_a_failed_transfer_keeps_the_partial_file_for_the_next_setup(release: SyntheticRelease, root: Path) -> None:
    pin = release.pins.by_name("ascomycota_odb12.2")

    def fails(request: urllib.request.Request, timeout: float = 0.0):
        raise urllib.error.URLError("connection reset")

    with pytest.raises(busco.BuscoLineagesError, match=f"Failed to download {pin.url(SERVER)}.*connection reset.*by hand"):
        busco.download_archive(pin, SERVER, root / pin.archive, opener=fails)


def test_an_archive_member_outside_the_dataset_is_refused(release: SyntheticRelease, tmp_path: Path) -> None:
    pin = release.pins.by_name("eurotiomycetes_odb12.2")
    dataset = release.directory / "unpacked" / pin.name
    for label, info in {
        "link": _tarinfo(f"{pin.name}/hmms/evil.hmm", tarfile.SYMTYPE, "/etc/passwd"),
        "link in a member the lean install would leave out": _tarinfo(f"{pin.name}/prfl/evil.prfl", tarfile.SYMTYPE, "/etc/passwd"),
        "traversal": _tarinfo(f"{pin.name}/../escape.txt"),
        "absolute": _tarinfo("/tmp/escape.txt"),
        "other top level": _tarinfo("another_odb12.2/dataset.cfg"),
    }.items():
        archive = pack(dataset, tmp_path / f"bad-{label.replace(' ', '-')}", extra=[info])
        with pytest.raises(busco.BuscoLineagesError, match="not under|not a regular file"):
            busco.unpack_dataset(archive, tmp_path / f"out-{label.replace(' ', '-')}", pin)
        assert not (tmp_path / f"out-{label.replace(' ', '-')}").exists()


def _tarinfo(name: str, kind: bytes = tarfile.REGTYPE, link: str = "") -> tarfile.TarInfo:
    info = tarfile.TarInfo(name)
    info.type = kind
    info.linkname = link
    return info


def test_an_install_that_unpacks_to_other_markers_than_pinned_fails_loudly(tmp_path: Path, root: Path) -> None:
    """The silent-upstream-change case: the pinned archive bytes are right, but the pin's marker count is not what the dataset says."""
    release = make_release(tmp_path / "r")
    pin = release.pins.lineages[0]
    pins = dataclasses.replace(release.pins, lineages=(dataclasses.replace(pin, markers=pin.markers + 1), *release.pins.lineages[1:]))
    with pytest.raises(busco.BuscoLineagesError, match=r"number_of_BUSCOs='3'|lists 3 markers, the pin has 4"):
        busco.build_installation(root, pins, opener=release.opener())
    assert not (root / "manifest.json").exists() and not (root / "lineages" / pin.name).exists()


def test_an_install_refuses_when_the_disk_cannot_hold_the_archive_and_its_tree(release: SyntheticRelease, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import collections

    usage = collections.namedtuple("usage", "total used free")
    monkeypatch.setattr(busco.shutil, "disk_usage", lambda path: usage(10, 9, 1))
    with pytest.raises(busco.BuscoLineagesError, match="needs .* GB at once.*FUNSUITE_BUSCO_LINEAGES_DIR"):
        busco.build_installation(root, release.pins, opener=release.opener())
    assert not (root / "manifest.json").exists()


def test_the_builder_needs_pyhmmer(release: SyntheticRelease, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(busco, "pyhmmer_problem", lambda: "pyhmmer is not importable")
    with pytest.raises(busco.BuscoLineagesError, match="pyhmmer is not importable"):
        busco.build_installation(root, release.pins, opener=release.opener())


def test_bootstrap_installs_once_and_then_keeps_the_installation(release: SyntheticRelease, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(busco, "load_pins", lambda: release.pins)
    messages: list[str] = []
    monkeypatch.setattr(busco, "_say", lambda message, reporter: messages.append(message))
    assert busco.bootstrap_busco_lineages(opener=release.opener()) == root
    assert any("installing the BUSCO odb12.2 datasets" in message for message in messages)
    messages.clear()
    requests: list = []
    assert busco.bootstrap_busco_lineages(opener=release.opener(requests)) == root
    assert requests == [] and any(message.startswith("busco_lineages: present in") for message in messages)


# --------------------------------------------------------------------------------------------------------------------
# The lean install (T701, decision 80)


def _files_of(directory: Path) -> list[str]:
    return sorted(path.relative_to(directory).as_posix() for path in directory.rglob("*") if path.is_file())


def test_is_kept_names_exactly_the_members_the_package_reads() -> None:
    for name in ("dataset.cfg", "scores_cutoff", "lengths_cutoff", "links_to_ODB12.2.txt", "hmms/1000at4890.hmm"):
        assert busco.is_kept(name), name
    for name in (
        "prfl/1000at4890.prfl", "refseq_db.faa.gz", "ancestral", "ancestral_variants", "info/species.info", "info/ogs.id.info",
        "hmms/sub/1000at4890.hmm", "hmms/1000at4890.txt", "hmms", "other/dataset.cfg", "links_to_ODB12.2.tsv", "links_to_ODB12.2.txt/x", "scores_cutoff.bak",
    ):
        assert not busco.is_kept(name), name
    assert set(busco.LEFT_OUT) == {"prfl/", "refseq_db.faa.gz", "ancestral", "ancestral_variants", "info/"}


def test_the_kept_members_are_the_ones_the_annotators_dataset_has(tmp_path: Path) -> None:
    """``self_resistance_testkit.write_dataset`` writes only what the annotator reads, and the annotator's tests run on it: so what it reads is what ``is_kept`` keeps."""
    import self_resistance_testkit as kit

    kit.write_dataset(tmp_path, "x_odb12.2", 1, 3)
    names = _files_of(tmp_path / "lineages" / "x_odb12.2")
    assert all(busco.is_kept(name) for name in names) and len(names) == 3 + 4  # three profiles, scores_cutoff, lengths_cutoff, the links file, dataset.cfg


def test_a_lean_install_keeps_exactly_the_files_the_package_reads_and_writes_them_unchanged(release: SyntheticRelease, root: Path) -> None:
    installed(release, root)
    for pin in release.pins.lineages:
        directory, source = busco.lineage_dir(pin.name, root), release.directory / "unpacked" / pin.name
        expected = [name for name in _files_of(source) if busco.is_kept(name)]
        assert _files_of(directory) == expected and len(expected) == pin.files == pin.markers + 4, pin.name
        for name in expected:  # each kept member is the archive's member, byte for byte
            assert (directory / name).read_bytes() == (source / name).read_bytes(), name
        for left_out in ("prfl", "info", "refseq_db.faa.gz", "ancestral", "ancestral_variants"):
            assert not (directory / left_out).exists(), (pin.name, left_out)
        on_disk = sum((directory / name).stat().st_size for name in expected)
        assert on_disk == pin.bytes < pin.archive_bytes and len(_files_of(source)) == pin.archive_files
    assert busco.installation_problems(root, release.pins, deep=True) == []
    assert busco.check_busco_lineages_health(release.pins)["ready"] is True
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["builder_version"] == "2" and manifest["kept"]["left_out"] == list(busco.LEFT_OUT) and "hmms/*.hmm" in manifest["kept"]["members"]


def test_the_whole_archive_is_checked_before_a_member_is_read_and_what_it_holds_is_pinned(release: SyntheticRelease, root: Path) -> None:
    pin = release.pins.lineages[0]
    bent = dataclasses.replace(pin, archive_files=pin.archive_files + 1)
    pins = dataclasses.replace(release.pins, lineages=(bent, *release.pins.lineages[1:]))
    with pytest.raises(busco.BuscoLineagesError, match=rf"holds {pin.archive_files} files / {pin.archive_bytes} bytes, the pinned {pin.name} has {pin.archive_files + 1} /"):
        busco.build_installation(root, pins, opener=release.opener())
    assert not (root / "manifest.json").exists() and not (root / "lineages" / pin.name).exists()
    # the digest check comes first: a download that is not the pinned archive never reaches a member
    other = release.archives[release.pins.by_name("ascomycota_odb12.2").url(SERVER)]
    wrong = dataclasses.replace(release, archives={**release.archives, pin.url(SERVER): other})
    with pytest.raises(busco.PinMismatch):
        busco.build_installation(root.parent / "second", release.pins, opener=wrong.opener())
    assert not (root.parent / "second" / "lineages").exists()


def test_a_whole_dataset_of_the_first_installation_is_kept_and_only_the_new_datasets_are_downloaded(
    release: SyntheticRelease, root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A host that installed T691's datasets whole (builder version 1): the pre-flight asks for setup, setup fetches only what is missing and leaves the rest as it is."""
    import shutil

    first = ("eurotiomycetes_odb12.2", "sordariomycetes_odb12.2")
    for name in first:
        shutil.copytree(release.directory / "unpacked" / name, busco.lineage_dir(name, root))
    old_rows = [{**release.pins.by_name(name).record(), "files": 999, "bytes": 12345, "read": "2026-11-04"} for name in first]
    (root / "manifest.json").write_text(
        json.dumps({"tool": "busco_lineages", "builder_version": "1", "release": "odb12.2", "fallback": "ascomycota_odb12.2", "lineages": old_rows}), encoding="utf-8"
    )
    whole_before = {name: busco.tree_digests(busco.lineage_dir(name, root), content=True) for name in first}
    assert (busco.lineage_dir(first[0], root) / "prfl").is_dir()
    # the whole datasets already pass the checks of the lean pins (the pins describe the kept members), but the installation is not complete
    assert busco.installation_problems(root, dataclasses.replace(release.pins, lineages=tuple(release.pins.by_name(n) for n in first)), deep=True) == []
    health = busco.check_busco_lineages_health(release.pins)
    assert health["ready"] is False and "funsuite setup --tools busco_lineages" in health["errors"][0] and "installed by builder version 1" in health["errors"][0]
    messages: list[str] = []
    monkeypatch.setattr(busco, "load_pins", lambda: release.pins)
    monkeypatch.setattr(busco, "_say", lambda message, reporter: messages.append(message))
    requests: list = []
    busco.bootstrap_busco_lineages(opener=release.opener(requests))
    missing = [pin for pin in release.pins.lineages if pin.name not in first]
    assert [request.full_url for request in requests] == [pin.url(SERVER) for pin in missing]  # nothing is fetched for the datasets that are there
    announcement = next(message for message in messages if "installing the BUSCO" in message)
    assert f"{len(missing)} of {len(release.pins.lineages)} datasets" in announcement and all(pin.name in announcement for pin in missing)
    assert not any(name in announcement for name in first)
    for name in first:  # left as they were: still whole, byte for byte
        assert busco.tree_digests(busco.lineage_dir(name, root), content=True) == whole_before[name] and (busco.lineage_dir(name, root) / "prfl").is_dir()
    assert not (busco.lineage_dir(missing[0].name, root) / "prfl").exists()  # the new ones are lean
    assert busco.check_busco_lineages_health(release.pins)["ready"] is True and busco.deep_problems() == []


def test_a_pin_that_moved_is_installed_again_over_a_whole_dataset(release: SyntheticRelease, root: Path) -> None:
    import shutil

    name = "sordariomycetes_odb12.2"
    shutil.copytree(release.directory / "unpacked" / name, busco.lineage_dir(name, root))
    (busco.lineage_dir(name, root) / "scores_cutoff").write_text("1000at147550\t1.0\n", encoding="utf-8")  # the pin has moved under it: a kept file differs
    requests: list = []
    busco.build_installation(root, release.pins, opener=release.opener(requests))
    assert release.pins.by_name(name).url(SERVER) in [request.full_url for request in requests]
    assert not (busco.lineage_dir(name, root) / "prfl").exists() and busco.installation_problems(root, release.pins, deep=True) == []


def test_the_tree_digests_of_a_lean_and_a_whole_tree_agree_on_the_kept_files(release: SyntheticRelease, root: Path) -> None:
    installed(release, root)
    name = "agaricales_odb12.2"
    whole = release.directory / "unpacked" / name
    assert busco.tree_digests(whole, content=True, keep=busco.is_kept) == busco.tree_digests(busco.lineage_dir(name, root), content=True, keep=busco.is_kept)
    assert busco.tree_digests(whole, content=False).files == release.pins.by_name(name).archive_files > busco.tree_digests(busco.lineage_dir(name, root), content=False).files


# --------------------------------------------------------------------------------------------------------------------
# The pre-flight: sizes on a run, checksums in setup and --check-only


def test_a_missing_installation_names_setup_and_the_variable(release: SyntheticRelease, root: Path, no_network: None) -> None:
    health = busco.check_busco_lineages_health(release.pins)
    assert health["ready"] is False
    (error,) = health["errors"]
    assert "not installed" in error and "funsuite setup --tools busco_lineages" in error and "FUNSUITE_BUSCO_LINEAGES_DIR names this directory" in error
    assert busco.deep_problems() == []  # nothing installed: nothing to compare


def test_a_wrong_asset_dir_override_is_named_and_never_replaced_by_the_default(release: SyntheticRelease, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FUNSUITE_BUSCO_LINEAGES_DIR", str(tmp_path / "not-an-installation"))
    health = check_tool_health("busco_lineages")
    assert health["ready"] is False
    assert any(str(tmp_path / "not-an-installation") in error and "FUNSUITE_BUSCO_LINEAGES_DIR names this directory" in error for error in health["errors"])
    monkeypatch.delenv("FUNSUITE_BUSCO_LINEAGES_DIR")
    assert not any("FUNSUITE_BUSCO_LINEAGES_DIR names this directory" in error for error in check_tool_health("busco_lineages")["errors"])


@pytest.mark.parametrize(
    ("damage", "expected"),
    [
        (lambda d: (d / "hmms" / "1000at147545.hmm").write_bytes(b"short"), "of the files this package reads /"),
        (lambda d: (d / "links_to_ODB12.2.txt").rename(d / "links_to_ODB12.3.txt"), "names or sizes of its files differ"),
        (lambda d: (d / "hmms" / "1000at147545.hmm").unlink(), "holds"),
        (lambda d: (d / "hmms" / "extra.hmm").write_text("x"), "holds"),
        (lambda d: (d / "dataset.cfg").write_text((d / "dataset.cfg").read_text().replace("name=eurotiomycetes_odb12.2", "name=eurotiomycetes_odb12.3")), "name="),
    ],
)
def test_a_corrupted_dataset_is_a_loud_preflight_failure(release: SyntheticRelease, root: Path, damage, expected: str) -> None:
    installed(release, root)
    damage(busco.lineage_dir("eurotiomycetes_odb12.2", root))
    health = busco.check_busco_lineages_health(release.pins)
    assert health["ready"] is False
    (error,) = health["errors"]
    assert "eurotiomycetes_odb12.2" in error and expected in error and "funsuite setup --tools busco_lineages" in error


def test_same_size_corruption_is_found_by_the_sha256_check_of_setup_and_check_only(release: SyntheticRelease, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    installed(release, root)
    target = busco.lineage_dir("ascomycota_odb12.2", root) / "hmms" / "1000at4890.hmm"
    data = bytearray(target.read_bytes())
    data[-5] ^= 0x01  # one flipped bit: same name, same size
    target.write_bytes(bytes(data))
    monkeypatch.setattr(busco, "load_pins", lambda: release.pins)
    assert busco.check_busco_lineages_health(release.pins)["ready"] is True  # a run sizes only
    (problem,) = busco.deep_problems()
    assert "ascomycota_odb12.2" in problem and "content differs (sha256)" in problem


def test_a_link_inside_a_dataset_is_a_difference(release: SyntheticRelease, root: Path) -> None:
    installed(release, root)
    directory = busco.lineage_dir("ascomycota_odb12.2", root)
    victim = directory / "lengths_cutoff"  # a file the package reads
    victim.unlink()
    victim.symlink_to(directory / "scores_cutoff")
    assert busco.check_busco_lineages_health(release.pins)["ready"] is False


def test_a_manifest_of_other_pins_or_another_builder_is_refused(release: SyntheticRelease, root: Path) -> None:
    manifest = installed(release, root)
    path = root / "manifest.json"
    path.write_text(json.dumps({**manifest, "builder_version": "0"}), encoding="utf-8")
    assert "installed by builder version 0" in busco.check_busco_lineages_health(release.pins)["errors"][0]
    other = dict(manifest, lineages=[{**manifest["lineages"][0], "md5": "1" * 32}, *manifest["lineages"][1:]])
    path.write_text(json.dumps(other), encoding="utf-8")
    assert f"does not record the pinned {manifest['lineages'][0]['name']}" in busco.check_busco_lineages_health(release.pins)["errors"][0]
    path.write_text("{not json", encoding="utf-8")
    assert "cannot be read" in busco.check_busco_lineages_health(release.pins)["errors"][0]


# --------------------------------------------------------------------------------------------------------------------
# Choosing the dataset


def test_a_class_with_an_installed_dataset_selects_it(release: SyntheticRelease) -> None:
    choice = busco.select_lineage(lineage_of(*EUROTIOMYCETES), pins=release.pins)
    assert choice.dataset == "eurotiomycetes_odb12.2" and choice.status == busco.LINEAGE_MATCH and not choice.fallback and choice.in_fungi
    assert choice.taxid == 147545 and choice.rank == "class" and choice.version == VERSION
    assert choice.sample_taxon == "Aspergillus fumigatus" and choice.sample_taxid == 746128 and choice.matched_taxon == "Eurotiomycetes"
    assert "most specific installed dataset" in choice.reason and "Eurotiomycetes" in choice.reason and "an ancestor of Aspergillus fumigatus" in choice.reason
    assert ("class", "Eurotiomycetes") in choice.ancestors and ("species", "Aspergillus fumigatus") in choice.ancestors
    record = choice.record()
    assert record["dataset"] == "eurotiomycetes_odb12.2" and record["fallback"] is False and record["status"] == busco.LINEAGE_MATCH and record["in_fungi"] is True
    assert "in_ascomycota" not in record


def test_the_sample_may_be_the_class_itself(release: SyntheticRelease) -> None:
    choice = busco.select_lineage(lineage_of(*EUROTIOMYCETES[:4]), pins=release.pins)
    assert choice.dataset == "eurotiomycetes_odb12.2" and "is the sample" in choice.reason


def test_a_class_without_an_installed_set_takes_the_phylum_set_which_is_its_own_lineage_and_no_fallback(release: SyntheticRelease) -> None:
    """Saccharomycetes has no class set, but its phylum has one: a match of the sample's own lineage (rank phylum), not a fallback."""
    choice = busco.select_lineage(lineage_of(*SACCHAROMYCETES), pins=release.pins)
    assert choice.dataset == "ascomycota_odb12.2" and choice.status == busco.LINEAGE_MATCH and not choice.fallback and choice.in_fungi and choice.rank == "phylum"
    assert "Ascomycota" in choice.reason and "Saccharomyces cerevisiae" in choice.reason


def test_a_class_whose_dataset_is_not_installed_takes_the_next_finer_installed_one(release: SyntheticRelease) -> None:
    choice = busco.select_lineage(lineage_of(*EUROTIOMYCETES), available={"ascomycota_odb12.2", "sordariomycetes_odb12.2", "fungi_odb12.2"}, pins=release.pins)
    assert choice.dataset == "ascomycota_odb12.2" and choice.status == busco.LINEAGE_MATCH
    nothing = busco.select_lineage(lineage_of(*EUROTIOMYCETES), available={"fungi_odb12.2"}, pins=release.pins)
    assert nothing.dataset == "fungi_odb12.2" and nothing.status == busco.FALLBACK_KINGDOM_SET and nothing.in_fungi


def test_the_most_specific_installed_set_wins_and_a_finer_pin_needs_no_code(release: SyntheticRelease) -> None:
    finer = busco.LineagePin("eurotiales_odb12.2", "Eurotiales", 5042, "order", VERSION, "1" * 32, 1, "2" * 64, 5, 9, 9, 8, 1, "3" * 64, "4" * 64)
    pins = dataclasses.replace(release.pins, lineages=(*release.pins.lineages, finer))
    assert busco.select_lineage(lineage_of(*EUROTIOMYCETES), pins=pins).dataset == "eurotiales_odb12.2"
    assert busco.select_lineage(lineage_of(*EUROTIOMYCETES), available={"eurotiomycetes_odb12.2", "ascomycota_odb12.2"}, pins=pins).dataset == "eurotiomycetes_odb12.2"
    assert busco.select_lineage(lineage_of(*DOTHIDEOMYCETES), pins=pins).dataset == "ascomycota_odb12.2"  # dothideomycetes is not in the synthetic set


def test_a_fungus_with_no_finer_set_on_its_lineage_takes_the_kingdom_set_without_naming_a_phylum(release: SyntheticRelease) -> None:
    choice = busco.select_lineage(lineage_of(*RHIZOPUS), pins=release.pins)
    assert choice.dataset == "fungi_odb12.2" and choice.status == busco.FALLBACK_KINGDOM_SET and choice.fallback and choice.in_fungi and choice.rank == "kingdom"
    assert "Mucoromycota" in choice.reason and "fungi_odb12.2" in choice.reason and "ascomycota" not in (choice.reason + choice.status).lower()


def test_a_sample_outside_fungi_uses_the_kingdom_set_out_of_scope_and_says_so(release: SyntheticRelease) -> None:
    choice = busco.select_lineage(lineage_of(*ECOLI), pins=release.pins)
    assert choice.dataset == "fungi_odb12.2" and choice.status == busco.FALLBACK_OUTSIDE_FUNGI and choice.fallback and choice.in_fungi is False
    assert "not a fungus" in choice.reason and "outside their declared scope" in choice.reason and "Escherichia coli" in choice.reason
    assert "ascomycota" not in (choice.reason + choice.status).lower()


@pytest.mark.parametrize(
    ("lineage", "words"),
    [
        (None, "no NCBI taxid was given"),
        (Lineage(Resolution(99999999, None, UNKNOWN), ()), "99999999) is unknown"),
        (Lineage(Resolution(12345, None, DELETED), ()), "12345) is deleted"),
    ],
)
def test_an_unresolved_taxid_uses_the_kingdom_set_and_says_why(release: SyntheticRelease, lineage, words: str) -> None:
    choice = busco.select_lineage(lineage, pins=release.pins)
    assert choice.dataset == "fungi_odb12.2" and choice.status == busco.FALLBACK_NO_LINEAGE and choice.in_fungi is False
    assert words in choice.reason and choice.sample_taxon is None and "ascomycota" not in (choice.reason + choice.status).lower()


def test_select_lineage_for_taxid_uses_the_given_taxonomy(release: SyntheticRelease) -> None:
    class FakeTaxonomy:
        def lineage(self, taxid: int) -> Lineage:
            return lineage_of(*DOTHIDEOMYCETES, requested=taxid)

    choice = busco.select_lineage_for_taxid(5043, FakeTaxonomy(), pins=release.pins)
    assert choice.dataset == "ascomycota_odb12.2" and choice.sample_taxid == 5043  # dothideomycetes is not in the synthetic set
    assert busco.select_lineage_for_taxid(None, pins=release.pins).status == busco.FALLBACK_NO_LINEAGE


def test_the_real_pins_choose_the_datasets_decision_80_names() -> None:
    """The nine lineages of the card's live check, against the real pins and fake lineages: the most specific installed dataset of each."""
    cases = {
        "Aspergillus fumigatus": (EUROTIOMYCETES, "eurotiomycetes_odb12.2", busco.LINEAGE_MATCH),
        "Dothideomycetes": (DOTHIDEOMYCETES, "dothideomycetes_odb12.2", busco.LINEAGE_MATCH),
        "Hypocreales": ((*FUNGI, node(147550, "class", "Sordariomycetes"), node(5125, "order", "Hypocreales")), "sordariomycetes_odb12.2", busco.LINEAGE_MATCH),
        "Leotiomycetes": ((*FUNGI, node(147548, "class", "Leotiomycetes")), "leotiomycetes_odb12.2", busco.LINEAGE_MATCH),
        "Saccharomyces": (SACCHAROMYCETES, "ascomycota_odb12.2", busco.LINEAGE_MATCH),
        "Agaricus": (AGARICALES, "agaricales_odb12.2", busco.LINEAGE_MATCH),  # the order beats its phylum
        "Puccinia": (PUCCINIA, "basidiomycota_odb12.2", busco.LINEAGE_MATCH),
        "Cryptococcus": (BASIDIOMYCOTA, "basidiomycota_odb12.2", busco.LINEAGE_MATCH),
        "Rhizopus": (RHIZOPUS, "fungi_odb12.2", busco.FALLBACK_KINGDOM_SET),
        "Escherichia": (ECOLI, "fungi_odb12.2", busco.FALLBACK_OUTSIDE_FUNGI),
    }
    for label, (nodes, dataset, status) in cases.items():
        choice = busco.select_lineage(lineage_of(*nodes))
        assert (choice.dataset, choice.status) == (dataset, status), label
        if not any(node.taxid == 4890 for node in nodes):  # no status or reason names Ascomycota for a sample that is not in it
            assert "ascomycota" not in (choice.reason + choice.status).lower(), label
    assert busco.select_lineage(None).status == busco.FALLBACK_NO_LINEAGE
    assert set(busco.FALLBACK_STATUSES) == {busco.FALLBACK_KINGDOM_SET, busco.FALLBACK_OUTSIDE_FUNGI, busco.FALLBACK_NO_LINEAGE}
    assert not any("ascomycota" in status for status in (busco.LINEAGE_MATCH, *busco.FALLBACK_STATUSES))


# --------------------------------------------------------------------------------------------------------------------
# The wiring


def test_the_setup_step_is_wired_without_an_environment_or_a_helper() -> None:
    step = SETUP_STEP_BY_TOOL["busco_lineages"]
    assert "busco_lineages" in KNOWN_TOOLS
    assert (step.env, step.helpers, step.requires, step.after, step.licensed) == (None, (), (), (), False)
    assert "busco_lineages" in [s.tool for s in setup_plan()] and [s.tool for s in setup_plan(["busco_lineages"])] == ["busco_lineages"]
    assert [s.tool for s in setup_plan(["busco-lineages"])] == ["busco_lineages"]
    assert DEEP_SHA256_CHECKS["busco_lineages"] is busco.deep_problems


def test_hmmer_is_pyhmmer_in_the_root_environment_and_no_new_environment_exists() -> None:
    """The choice recorded in the module docstring: no helper environment, no variable for one."""
    from funsuite_bgc_np.setup_envs import TOOL_ENVS

    assert not any("busco" in key or "self_resistance" in key for key in TOOL_ENVS)
    assert not (REPO / "workflow" / "envs" / "self_resistance.yaml").exists()
    environment = (REPO / "environment.yml").read_text(encoding="utf-8")
    assert "pyhmmer>=0.12" in environment
    assert busco.HMMER_VERSION == "3.4" and busco.PYHMMER_MIN_VERSION == (0, 12, 0)


def test_the_preflight_goes_through_check_tool_health(release: SyntheticRelease, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    installed(release, root)
    monkeypatch.setattr(busco, "load_pins", lambda: release.pins)
    health = check_tool_health("busco_lineages")
    assert health["ready"] is True and health["name"] == "busco_lineages"


def test_nothing_in_the_module_downloads_outside_the_setup_functions() -> None:
    """Static: the only urllib use is the download function the setup passes its opener to; the pre-flight, the readers and the selection import none."""
    import ast

    source = (REPO / "src" / "funsuite_bgc_np" / "busco_lineages.py").read_text(encoding="utf-8")
    callers = {
        function.name
        for function in ast.walk(ast.parse(source))
        if isinstance(function, ast.FunctionDef) and any(isinstance(n, ast.Attribute) and n.attr in {"urlopen", "Request"} for n in ast.walk(function))
    }
    assert callers == {"download_archive"}


def test_the_asset_root_default_is_third_party(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from funsuite_bgc_np import tool_assets

    monkeypatch.delenv("FUNSUITE_BUSCO_LINEAGES_DIR", raising=False)
    monkeypatch.setattr(tool_assets, "third_party_dir", lambda: tmp_path / "third_party")
    assert busco.busco_lineages_root() == (tmp_path / "third_party" / "busco_lineages").resolve()
    assert tool_assets.asset_dir_variable("busco_lineages") == "FUNSUITE_BUSCO_LINEAGES_DIR"


def test_write_dataset_and_pack_make_the_layout_of_a_real_archive(tmp_path: Path) -> None:
    dataset = write_dataset(tmp_path, "x_odb12.2", 1, 2)
    archive = pack(dataset, tmp_path / "a")
    with tarfile.open(archive) as tar:
        names = tar.getnames()
    for member in ("dataset.cfg", "hmms/1000at1.hmm", "prfl/1000at1.prfl", "scores_cutoff", "lengths_cutoff", "links_to_ODB12.2.txt", "refseq_db.faa.gz", "info/species.info"):
        assert f"x_odb12.2/{member}" in names, member
    assert LINEAGES  # the synthetic lineages the other tests build on


# --------------------------------------------------------------------------------------------------------------------
# Integration: the pinned taxids are the NCBI taxa they name (needs `funsuite setup --tools taxdump`)


@pytest.mark.integration
def test_the_pinned_taxids_are_the_ncbi_taxa_they_name_and_a_real_lineage_selects_its_class() -> None:
    from funsuite_bgc_np.taxonomy import Taxonomy, TaxonomyError, taxdump_root

    try:
        taxonomy = Taxonomy.open_installed()
    except TaxonomyError as exc:
        pytest.skip(f"the NCBI taxonomy is not installed at {taxdump_root()} (run 'funsuite setup --tools taxdump'): {exc}")
    with taxonomy:
        for pin in busco.load_pins().lineages:
            found = taxonomy.node(pin.taxid)
            assert found is not None and (found.name, found.rank) == (pin.taxon, pin.rank), pin.name
        assert busco.select_lineage_for_taxid(330879, taxonomy).dataset == "eurotiomycetes_odb12.2"  # Aspergillus fumigatus Af293
        assert busco.select_lineage_for_taxid(5507, taxonomy).dataset == "sordariomycetes_odb12.2"  # Fusarium
        assert busco.select_lineage_for_taxid(40559, taxonomy).dataset == "leotiomycetes_odb12.2"  # Botrytis
        assert busco.select_lineage_for_taxid(1047171, taxonomy).dataset == "dothideomycetes_odb12.2"  # Zymoseptoria tritici
        assert busco.select_lineage_for_taxid(5341, taxonomy).dataset == "agaricales_odb12.2"  # Agaricus bisporus
        assert busco.select_lineage_for_taxid(5297, taxonomy).dataset == "basidiomycota_odb12.2"  # Puccinia graminis
        assert busco.select_lineage_for_taxid(4932, taxonomy).dataset == "ascomycota_odb12.2"  # Saccharomyces cerevisiae
        assert busco.select_lineage_for_taxid(4842, taxonomy).status == busco.FALLBACK_KINGDOM_SET  # Rhizopus: Fungi, outside Dikarya
        assert busco.select_lineage_for_taxid(562, taxonomy).status == busco.FALLBACK_OUTSIDE_FUNGI  # Escherichia coli
