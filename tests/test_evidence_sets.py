"""T562: Gene Prediction's protein evidence sets: the OrthoDB v13.0 Pezizomycotina partition, the light set and the MetaEuk target database.

Everything here runs on synthetic OrthoDB-like archives and a stand-in ``metaeuk`` program, with the network closed: the selection rule is
compared with the reference script's logic (``tomasbruna/orthodb-clades`` ``selectClade.py``), the build is run end to end through both
routes (the stream and ``--keep-source``) against a local opener, and every way the pinned partition can fail (md5, counts, a broken
stream, a full disk, a wrong ``--from-file``) is shown to leave nothing behind. The one test that reads the real installation is
``integration``.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
import stat
import zlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

from funsuite_bgc_np import cli, setup_tools
from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.gene_prediction import evidence_sets as es
from funsuite_bgc_np.gene_prediction import metaeuk as mk
from funsuite_bgc_np.setup_envs import TOOL_ENVS
from funsuite_bgc_np.taxonomy import Lineage, Resolution, TaxNode

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _a_disk_with_room(monkeypatch):
    """The builds of these tests write a few kilobytes, but the free-disk checks before them (``disk_problem``, ``evidence_disk_problem``) ask for
    the real partition, MetaEuk database and margin, about 14 GiB: a CI runner has about 11 GiB free, so the tests read the host's disk and failed
    there. Every test here sees a disk with room; the refusal itself is tested below with a disk that has none."""
    monkeypatch.setattr(es, "free_bytes", lambda path: 1 << 50)


def test_too_little_disk_is_refused_before_anything_is_written(tmp_path, monkeypatch):
    monkeypatch.setattr(es, "free_bytes", lambda path: 1)
    assert es.disk_problem(tmp_path, keep_source=False).startswith("Not enough free disk space under")
    assert "--keep-source" in es.disk_problem(tmp_path, keep_source=True)
    assert es.evidence_disk_problem(tmp_path).startswith("Not enough free disk space under")
    monkeypatch.setattr(es, "free_bytes", lambda path: 1 << 50)
    assert es.disk_problem(tmp_path, keep_source=True) is None and es.evidence_disk_problem(tmp_path) is None

# --------------------------------------------------------------------------------------------------------------------
# A synthetic OrthoDB archive


ORGANISMS = ["10_0", "20_0", "30_0", "40_0"]
WANTED = ["10_0", "30_0"]


def fasta_text(*, wrap: bool = False, final_newline: bool = True) -> str:
    records: list[tuple[str, str, str]] = [
        ("10_0:000001", "10_0", "MKTAYIAKQRQISFVKSHFSRQ"),
        ("10_0:000002", "10_0", "MXXAYIBKQRQISFJKSHFZRQ"),  # X, B, J, Z
        ("20_0:000001", "20_0", "MAAAAAAAAAAAAAAAAAAAAA"),
        ("30_0:000001", "30_0", "MGSSHHHHHHSSGLVPRGSHMU"),  # U
        ("40_0:000001", "40_0", "MWWWWWWWWWWWWWWWWWWWWW"),
        ("30_0:000002", "30_0", "MKKLLPTAAAGLLLLAAGWPGAGPXX"),
        ("10_0:000003", "10_0", "MSTNPKPQRKTKRNTNRRPQDVKFPGG"),
    ]
    lines: list[str] = []
    for name, organism, sequence in records:
        lines.append(f">{name}\t{organism}")
        if wrap:
            lines.extend(sequence[i : i + 10] for i in range(0, len(sequence), 10))
        else:
            lines.append(sequence)
    return "\n".join(lines) + ("\n" if final_newline else "")


def reference_selection(text: str, organisms: list[str]) -> str:
    """The logic of ``selectProteins`` in selectClade.py at commit 3163c23 (text mode, ``line.split()[1]``)."""
    out: list[str] = []
    selected = False
    for line in io.StringIO(text):
        if line[0] == ">":
            selected = line.split()[1] in organisms
            if selected:
                out.append(line)
        elif selected:
            out.append(line)
    return "".join(out)


def chunks_of(data: bytes, size: int):
    for start in range(0, len(data), size):
        yield data[start : start + size]


class TestTheOrganismList:
    def test_the_list_is_the_pinned_one(self) -> None:
        organisms = es.read_organism_list()
        assert len(organisms) == len(set(organisms)) == 1_425 == es.PARTITION.organisms
        assert list(organisms) == sorted(organisms)
        assert all(organism.rpartition("_")[0].isdigit() and organism.rpartition("_")[2].isdigit() for organism in organisms)
        assert hashlib.sha256(es.organism_resource(es.ORGANISM_LIST_FILE)).hexdigest() == es.ORGANISM_LIST_SHA256

    def test_a_changed_list_is_refused(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(es, "ORGANISM_LIST_SHA256", "0" * 64)
        with pytest.raises(es.EvidenceSetError, match="pinned"):
            es.read_organism_list()

    def test_the_lineage_table_has_the_same_organisms(self) -> None:
        rows = es.organism_lineage_rows()
        assert sorted(row["org_id"] for row in rows) == list(es.read_organism_list())  # the table is in taxonomic order, the list is sorted
        assert {row["subphylum"] for row in rows} == {"Pezizomycotina"}
        assert {"class", "order", "family", "genus", "species_taxid", "genus_taxid", "order_taxid"} <= set(rows[0])

    def test_the_package_resource_readme_carries_the_attribution(self) -> None:
        readme = (REPO_ROOT / "src" / "funsuite_bgc_np" / "resources" / "gene_prediction" / "README.md").read_text(encoding="utf-8")
        assert "CC-BY-4.0" in readme and "Tegenfeldt" in readme and "10.1093/nar/gkae987" in readme
        assert es.ORGANISM_LIST_SHA256 in readme and es.ORGANISM_LINEAGE_SHA256 in readme
        assert "does not re-select" in readme or "never re-selects" in readme


# --------------------------------------------------------------------------------------------------------------------
# The selection


class TestTheSelection:
    @pytest.mark.parametrize("wrap", [False, True])
    @pytest.mark.parametrize("final_newline", [True, False])
    @pytest.mark.parametrize("chunk", [1, 7, 4093, 1 << 20])
    def test_it_equals_the_reference_script_for_any_chunking(self, wrap: bool, final_newline: bool, chunk: int) -> None:
        text = fasta_text(wrap=wrap, final_newline=final_newline)
        out = io.BytesIO()
        result = es.select_from_stream(chunks_of(gzip.compress(text.encode()), chunk), WANTED, out)
        expected = reference_selection(text, WANTED)
        if not final_newline:
            expected += "" if expected.endswith("\n") else "\n"  # the reference prints the last line as it is; FunSuite ends a file with one
        assert out.getvalue().decode() == expected
        assert result.records == 5 and result.organisms == 2 and result.records_scanned == 7
        assert result.md5 == hashlib.md5(out.getvalue()).hexdigest() and result.sha256 == hashlib.sha256(out.getvalue()).hexdigest()
        assert result.bytes_written == len(out.getvalue())

    def test_headers_and_sequences_are_copied_verbatim(self) -> None:
        text = fasta_text()
        out = io.BytesIO()
        es.select_from_stream([gzip.compress(text.encode())], WANTED, out)
        assert b">10_0:000002\t10_0\nMXXAYIBKQRQISFJKSHFZRQ\n" in out.getvalue()
        assert b"20_0" not in out.getvalue() and b"40_0" not in out.getvalue()

    def test_the_organism_is_the_second_field_whatever_the_white_space(self) -> None:
        text = ">a:1 10_0 extra\nMKK\n>b:1\t30_0\nMLL\n>c:1  20_0\nMGG\n"
        out = io.BytesIO()
        es.select_from_stream([gzip.compress(text.encode())], WANTED, out)
        assert out.getvalue() == b">a:1 10_0 extra\nMKK\n>b:1\t30_0\nMLL\n"

    def test_a_header_with_no_organism_field_is_an_error(self) -> None:
        with pytest.raises(es.EvidenceSetError, match="no organism field"):
            es.select_from_stream([gzip.compress(b">only_one_field\nMKK\n")], WANTED, io.BytesIO())

    def test_lines_before_the_first_header_are_dropped_like_the_reference(self) -> None:
        text = "MKKK\n>a:1\t10_0\nMLL\n"
        out = io.BytesIO()
        es.select_from_stream([gzip.compress(text.encode())], WANTED, out)
        assert out.getvalue() == b">a:1\t10_0\nMLL\n"

    def test_the_census_counts_records_not_residues_and_names_every_nonstandard_code(self) -> None:
        out = io.BytesIO()
        result = es.select_from_stream([gzip.compress(fasta_text().encode())], WANTED, out)
        # 10_0:000002 holds X (twice), B, J, Z; 30_0:000001 holds U; 30_0:000002 holds X (twice)
        assert result.records_with == {"X": 2, "B": 1, "J": 1, "Z": 1, "U": 1}
        assert result.residues == sum(len(line) for line in out.getvalue().decode().splitlines() if not line.startswith(">"))

    def test_a_record_split_over_lines_is_counted_once(self) -> None:
        text = ">a:1\t10_0\nMKX\nXXK\nBBK\n"
        result = es.select_from_stream([gzip.compress(text.encode())], WANTED, io.BytesIO())
        assert result.records_with == {"X": 1, "B": 1}

    def test_gzip_members_and_trailing_zeros(self) -> None:
        text = fasta_text().encode()
        half = text.index(b">30_0:000001")
        data = gzip.compress(text[:half]) + gzip.compress(text[half:]) + b"\x00" * 16
        out = io.BytesIO()
        result = es.select_from_stream(chunks_of(data, 11), WANTED, out)
        assert result.gzip_members == 2 and out.getvalue().decode() == reference_selection(text.decode(), WANTED)

    def test_a_truncated_stream_is_a_stream_error_that_can_start_again(self) -> None:
        data = gzip.compress(fasta_text().encode())
        with pytest.raises(es.StreamError):
            es.select_from_stream([data[: len(data) // 2]], WANTED, io.BytesIO())
        with pytest.raises(es.StreamError):
            es.select_from_stream([], WANTED, io.BytesIO())

    def test_garbage_is_a_zlib_error(self) -> None:
        with pytest.raises(zlib.error):
            es.select_from_stream([b"this is not gzip data at all"], WANTED, io.BytesIO())

    def test_the_progress_callback_sees_the_compressed_and_selected_bytes(self) -> None:
        seen: list[tuple[int, int]] = []
        data = gzip.compress(fasta_text().encode())
        es.select_from_stream(chunks_of(data, 50), WANTED, io.BytesIO(), on_chunk=lambda compressed, selected: seen.append((compressed, selected)))
        assert seen[-1][0] == len(data) and [c for c, _ in seen] == sorted(c for c, _ in seen)


class TestThePinnedNumbers:
    def test_the_card_numbers(self) -> None:
        pin = es.PARTITION
        assert (pin.records, pin.organisms, pin.residues, pin.size) == (16_547_483, 1_425, 7_815_867_604, 8_269_117_541)
        assert pin.md5 == "b5c7a3ed8ab185401e76dc6c11089494" and pin.source_records == 164_066_413
        assert dict(pin.records_with) == {"X": 40_929, "B": 238, "J": 156, "Z": 85}
        assert (es.SOURCE_FASTA.size, es.SOURCE_FASTA.md5) == (39_201_798_719, "845271a4638ac3ca784c568af19a8e21")
        assert {f.name: (f.size, f.md5) for f in es.SMALL_FILES} == {
            "odb13v0_levels.tab.gz": (15_904, "ac4b09d17eb004448fcb143795f94b85"),
            "odb13v0_level2species.tab.gz": (245_246, "252399ef8a288daf9a7714bc0342b2f6"),
            "odb13v0_species.tab.gz": (827_322, "3ff52b9ca398d5749c248c617be353a6"),
            "README.txt": (3_519, "ef566ab09cd88d0bb6ba33ec87ab5318"),
        }
        assert es.SOURCE_FASTA.url == "https://data.orthodb.org/v13/download/odb_data_dump/odb13v0_aa_fasta.gz"

    def test_the_sha256_of_the_reproduced_partition_is_pinned(self) -> None:
        assert len(es.PARTITION_SHA256) == 64 and set(es.PARTITION_SHA256) <= set("0123456789abcdef")

    def test_each_difference_is_named(self) -> None:
        good = es.SelectionResult(
            records_scanned=es.PARTITION.source_records,
            records=es.PARTITION.records,
            organisms=es.PARTITION.organisms,
            residues=es.PARTITION.residues,
            bytes_written=es.PARTITION.size,
            md5=es.PARTITION.md5,
            records_with=dict(es.PARTITION.records_with),
        )
        assert es.selection_problems(good) == []
        bad = es.SelectionResult(**{**good.__dict__, "records": good.records - 1, "md5": "0" * 32, "records_with": {"X": 1, "B": 238, "J": 156, "Z": 85}})
        found = " | ".join(es.selection_problems(bad))
        assert "selected records" in found and "md5" in found and "records with X" in found
        assert "organisms" not in found and "residues" not in found


# --------------------------------------------------------------------------------------------------------------------
# The build, end to end, on a synthetic release


class Release:
    """A synthetic OrthoDB release: an archive, its small files, and the pins that make it the pinned one."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, members: int = 1) -> None:
        text = fasta_text()
        parts = [text] if members == 1 else [text[: text.index(">30_0:000001")], text[text.index(">30_0:000001") :]]
        self.archive = b"".join(gzip.compress(part.encode()) for part in parts)
        self.expected = io.BytesIO()
        result = es.select_from_stream([self.archive], WANTED, self.expected)
        self.result = result
        species = "".join(f"{org.split('_')[0]}\t{org}\tName {org}\tGCA_{org}\t5\t5\tC\n" for org in ORGANISMS)
        self.files: dict[str, bytes] = {
            "odb13v0_aa_fasta.gz": self.archive,
            "odb13v0_species.tab.gz": gzip.compress(species.encode()),
            "odb13v0_levels.tab.gz": gzip.compress(b"1\tlevel\t1\t1\t1\n"),
            "odb13v0_level2species.tab.gz": gzip.compress(b"2\t10_0\t3\t{2}\n"),
            "README.txt": b"synthetic README\n",
        }
        monkeypatch.setattr(
            es,
            "PARTITION",
            es.PartitionPin(
                "Pezizomycotina_odb13.fa",
                result.records,
                result.organisms,
                result.residues,
                result.bytes_written,
                result.md5,
                result.records_scanned,
                dict(result.records_with),
            ),
        )
        md5 = lambda data: hashlib.md5(data).hexdigest()  # noqa: E731, S324
        monkeypatch.setattr(es, "SOURCE_FASTA", es.OrthodbFile("odb13v0_aa_fasta.gz", len(self.archive), md5(self.archive)))
        monkeypatch.setattr(
            es,
            "SMALL_FILES",
            tuple(es.OrthodbFile(name, len(data), md5(data)) for name, data in self.files.items() if name != "odb13v0_aa_fasta.gz"),
        )
        monkeypatch.setattr(es, "read_organism_list", lambda: tuple(WANTED))
        self.calls: list[tuple[str, int]] = []
        self.fail_plan: list[int | None] = []  # per call of the archive: serve this many bytes, then reset the connection

    def opener(self, url: str, start: int = 0) -> Any:
        name = url.rsplit("/", 1)[1]
        self.calls.append((name, start))
        data = self.files[name]
        fail_after = self.fail_plan.pop(0) if name == "odb13v0_aa_fasta.gz" and self.fail_plan else None

        class Response(io.BytesIO):
            def __init__(self) -> None:
                super().__init__(data[start:])
                self.status = 206 if start else 200
                self.headers = {"Content-Range": f"bytes {start}-{len(data) - 1}/{len(data)}"} if start else {}
                self.served = 0

            def read(self, size: int = -1) -> bytes:
                if fail_after is not None and self.served >= fail_after:
                    raise ConnectionResetError("the server closed the connection")
                chunk = super().read(min(size, fail_after - self.served) if fail_after is not None and size > 0 else size)
                self.served += len(chunk)
                return chunk

        return Response()


@pytest.fixture
def release(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Release:
    monkeypatch.setattr(es, "read_chunks", lambda handle, size=64: iter(lambda: handle.read(size), b""))
    return Release(tmp_path, monkeypatch)


def partition_files(root: Path) -> list[str]:
    return sorted(path.name for path in es.release_dir(root).iterdir())


class TestTheBuild:
    def test_the_stream_route_writes_the_partition_and_never_the_archive(self, release: Release, tmp_path: Path) -> None:
        root = tmp_path / "orthodb"
        record = es.build_partition(root, open_stream=release.opener, min_free_bytes=0)
        assert es.partition_path(root).read_bytes() == release.expected.getvalue()
        assert "odb13v0_aa_fasta.gz" not in partition_files(root) and not any(name.endswith(".part") for name in partition_files(root))
        assert record["build"]["route"] == "stream" and record["build"]["source_kept"] is False
        assert record["partition"]["md5"] == es.PARTITION.md5 and record["partition"]["organisms"] == 2
        assert record["partition"]["source_md5"] == es.SOURCE_FASTA.md5 and record["partition"]["gzip_members"] == 1
        assert all(f"https://data.orthodb.org/v13/download/odb_data_dump/{name}" in {s["url"] for s in record["source_files"].values()} for name in release.files)
        assert record["selection"]["organism_list"]["sha256"] == es.ORGANISM_LIST_SHA256
        assert {name for name, _ in release.calls} == set(release.files)

    def test_the_small_files_are_kept_beside_the_partition(self, release: Release, tmp_path: Path) -> None:
        root = tmp_path / "orthodb"
        es.build_partition(root, open_stream=release.opener, min_free_bytes=0)
        assert partition_files(root) == sorted(["Pezizomycotina_odb13.fa", *[n for n in release.files if n != "odb13v0_aa_fasta.gz"]])

    def test_keep_source_stores_the_archive_and_selects_from_it(self, release: Release, tmp_path: Path) -> None:
        root = tmp_path / "orthodb"
        record = es.build_partition(root, keep_source=True, open_stream=release.opener, min_free_bytes=0)
        assert es.source_path(root).read_bytes() == release.archive
        assert es.partition_path(root).read_bytes() == release.expected.getvalue()
        assert record["build"]["route"] == "stored_source" and record["build"]["source_kept"] is True

    def test_both_routes_make_the_same_bytes(self, release: Release, tmp_path: Path) -> None:
        a, b = tmp_path / "a", tmp_path / "b"
        es.build_partition(a, open_stream=release.opener, min_free_bytes=0)
        es.build_partition(b, keep_source=True, open_stream=release.opener, min_free_bytes=0)
        assert es.partition_path(a).read_bytes() == es.partition_path(b).read_bytes()

    def test_a_multi_member_archive_is_the_same_selection(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(es, "read_chunks", lambda handle, size=64: iter(lambda: handle.read(size), b""))
        release = Release(tmp_path, monkeypatch, members=2)
        assert release.result.gzip_members == 2
        es.build_partition(tmp_path / "orthodb", open_stream=release.opener, min_free_bytes=0)
        assert es.partition_path(tmp_path / "orthodb").read_bytes() == release.expected.getvalue()

    def test_a_broken_stream_starts_again_and_succeeds(self, release: Release, tmp_path: Path) -> None:
        release.fail_plan = [len(release.archive) // 2, None]
        root = tmp_path / "orthodb"
        es.build_partition(root, open_stream=release.opener, min_free_bytes=0)
        assert [call for call in release.calls if call[0] == "odb13v0_aa_fasta.gz"] == [("odb13v0_aa_fasta.gz", 0), ("odb13v0_aa_fasta.gz", 0)]
        assert es.partition_path(root).read_bytes() == release.expected.getvalue()
        assert not any(name.endswith(".part") for name in partition_files(root))

    def test_a_stream_that_always_breaks_fails_loudly_and_leaves_nothing(self, release: Release, tmp_path: Path) -> None:
        attempts = TOOL_DEFAULTS["gene_prediction"]["orthodb_stream_attempts"]
        release.fail_plan = [len(release.archive) // 3] * attempts
        root = tmp_path / "orthodb"
        with pytest.raises(es.EvidenceSetError, match=f"failed {attempts} times"):
            es.build_partition(root, open_stream=release.opener, min_free_bytes=0)
        assert not es.partition_path(root).exists() and not any(name.endswith(".part") for name in partition_files(root))

    def test_a_wrong_archive_md5_deletes_the_partition_and_fails(self, release: Release, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(es, "SOURCE_FASTA", es.OrthodbFile("odb13v0_aa_fasta.gz", len(release.archive), "0" * 32))
        root = tmp_path / "orthodb"
        with pytest.raises(es.EvidenceSetError, match="not the pinned one.*deleted and nothing was installed"):
            es.build_partition(root, open_stream=release.opener, min_free_bytes=0)
        assert not es.partition_path(root).exists() and not any(name.endswith(".part") for name in partition_files(root))

    def test_a_wrong_partition_md5_deletes_the_partition_and_fails(self, release: Release, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        pin = es.PARTITION
        monkeypatch.setattr(es, "PARTITION", es.PartitionPin(pin.file_name, pin.records, pin.organisms, pin.residues, pin.size, "1" * 32, pin.source_records, dict(pin.records_with)))
        root = tmp_path / "orthodb"
        with pytest.raises(es.EvidenceSetError, match="md5"):
            es.build_partition(root, open_stream=release.opener, min_free_bytes=0)
        assert not es.partition_path(root).exists() and not any(name.endswith(".part") for name in partition_files(root))

    def test_a_wrong_record_count_is_refused(self, release: Release, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        pin = es.PARTITION
        monkeypatch.setattr(es, "PARTITION", es.PartitionPin(pin.file_name, pin.records + 1, pin.organisms, pin.residues, pin.size, pin.md5, pin.source_records, dict(pin.records_with)))
        with pytest.raises(es.EvidenceSetError, match="selected records"):
            es.build_partition(tmp_path / "orthodb", open_stream=release.opener, min_free_bytes=0)

    def test_an_organism_the_release_does_not_know_stops_before_the_big_download(self, release: Release, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(es, "read_organism_list", lambda: ("10_0", "99999_0"))
        with pytest.raises(es.EvidenceSetError, match="not in odb13v0_species.tab.gz: 99999_0"):
            es.build_partition(tmp_path / "orthodb", open_stream=release.opener, min_free_bytes=0)
        assert ("odb13v0_aa_fasta.gz", 0) not in release.calls

    def test_a_small_file_with_another_md5_is_refused(self, release: Release, tmp_path: Path) -> None:
        release.files["README.txt"] = b"changed\n"
        with pytest.raises(es.EvidenceSetError, match="README.txt"):
            es.build_partition(tmp_path / "orthodb", open_stream=release.opener, min_free_bytes=0)
        assert ("odb13v0_aa_fasta.gz", 0) not in release.calls

    def test_a_full_disk_stops_the_build_and_deletes_the_part(self, release: Release, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        free = iter([10**12])  # enough for the check before the download, then nothing
        monkeypatch.setattr(es, "free_bytes", lambda path: next(free, 100))
        root = tmp_path / "orthodb"
        with pytest.raises(es.EvidenceSetError, match="Free disk space.*fell to"):
            es.build_partition(root, open_stream=release.opener, min_free_bytes=1_000)
        assert not es.partition_path(root).exists() and not any(name.endswith(".part") for name in partition_files(root))
        assert len([call for call in release.calls if call[0] == "odb13v0_aa_fasta.gz"]) == 1  # a full disk is not retried

    def test_the_check_before_the_download_names_the_numbers(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(es, "free_bytes", lambda path: 10 * 1024**3)
        problem = es.disk_problem(tmp_path, keep_source=False)
        assert problem and "Not enough free disk space" in problem and "GiB free" in problem and "FUNSUITE_ORTHODB_DIR" in problem
        assert es.disk_problem(tmp_path, keep_source=True) and "--keep-source" in (es.disk_problem(tmp_path, keep_source=True) or "")
        monkeypatch.setattr(es, "free_bytes", lambda path: es.required_bytes(keep_source=False))
        assert es.disk_problem(tmp_path, keep_source=False) is None
        assert es.disk_problem(tmp_path, keep_source=True) is not None

    def test_without_keep_source_the_archive_is_not_in_the_disk_budget(self) -> None:
        stream, stored = es.required_bytes(keep_source=False), es.required_bytes(keep_source=True)
        assert stored - stream == es.SOURCE_FASTA.size
        # the partition (8.27 GB), the MetaEuk database estimate and the margin, and no 39.2 GB
        assert stream < es.SOURCE_FASTA.size and stream > es.PARTITION.size

    def test_a_build_that_cannot_start_for_lack_of_room_downloads_nothing(self, release: Release, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(es, "free_bytes", lambda path: 0)
        with pytest.raises(es.EvidenceSetError, match="Not enough free disk space"):
            es.build_partition(tmp_path / "orthodb", open_stream=release.opener)
        assert release.calls == []


class TestKeepSourceResumes:
    def test_a_stored_archive_resumes_from_its_part(self, release: Release, tmp_path: Path) -> None:
        root = tmp_path / "orthodb"
        release.fail_plan = [len(release.archive) // 2]
        attempts = TOOL_DEFAULTS["gene_prediction"]["orthodb_stream_attempts"]
        es.download_source(es.SOURCE_FASTA.url, es.source_path(root), es.SOURCE_FASTA.size, es.SOURCE_FASTA.md5, attempts=attempts, open_stream=release.opener)
        starts = [start for name, start in release.calls if name == "odb13v0_aa_fasta.gz"]
        assert starts[0] == 0 and len(starts) == 2 and 0 < starts[1] < len(release.archive)  # the second request is a Range request
        assert es.source_path(root).read_bytes() == release.archive and not es.source_path(root).with_name("odb13v0_aa_fasta.gz.part").exists()

    def test_an_interrupted_download_keeps_its_part_for_the_next_run(self, release: Release, tmp_path: Path) -> None:
        root = tmp_path / "orthodb"
        release.fail_plan = [len(release.archive) // 2, len(release.archive) // 2]
        with pytest.raises(es.EvidenceSetError, match="rerun.*--keep-source.*resume"):
            es.download_source(es.SOURCE_FASTA.url, es.source_path(root), es.SOURCE_FASTA.size, es.SOURCE_FASTA.md5, attempts=2, open_stream=release.opener)
        part = es.source_path(root).with_name("odb13v0_aa_fasta.gz.part")
        assert part.exists() and 0 < part.stat().st_size < len(release.archive)
        es.download_source(es.SOURCE_FASTA.url, es.source_path(root), es.SOURCE_FASTA.size, es.SOURCE_FASTA.md5, attempts=2, open_stream=release.opener)
        assert es.source_path(root).read_bytes() == release.archive

    def test_a_complete_part_with_the_wrong_md5_is_deleted(self, release: Release, tmp_path: Path) -> None:
        root = tmp_path / "orthodb"
        with pytest.raises(es.EvidenceSetError, match="deleted"):
            es.download_source(es.SOURCE_FASTA.url, es.source_path(root), es.SOURCE_FASTA.size, "f" * 32, attempts=1, open_stream=release.opener)
        assert not es.source_path(root).exists() and not es.source_path(root).with_name("odb13v0_aa_fasta.gz.part").exists()

    def test_a_server_that_ignores_range_restarts_from_byte_zero(self, release: Release, tmp_path: Path) -> None:
        root = tmp_path / "orthodb"
        es.source_path(root).parent.mkdir(parents=True)
        part = es.source_path(root).with_name("odb13v0_aa_fasta.gz.part")
        part.write_bytes(release.archive[:10])

        def ignoring_range(url: str, start: int = 0) -> Any:
            return release.opener(url, 0)  # a 200 with the whole body

        es.download_source(es.SOURCE_FASTA.url, es.source_path(root), es.SOURCE_FASTA.size, es.SOURCE_FASTA.md5, attempts=1, open_stream=ignoring_range)
        assert es.source_path(root).read_bytes() == release.archive


# --------------------------------------------------------------------------------------------------------------------
# --from-file


def synthetic_partition(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str = "my_partition.fa") -> Path:
    data = b">a:1\t10_0\nMKKK\n>b:1\t30_0\nMLLL\n"
    path = tmp_path / name
    path.write_bytes(data)
    monkeypatch.setattr(
        es,
        "PARTITION",
        es.PartitionPin("Pezizomycotina_odb13.fa", 2, 2, 8, len(data), hashlib.md5(data).hexdigest(), 5, {}),  # noqa: S324
    )
    monkeypatch.setattr(es, "PARTITION_SHA256", hashlib.sha256(data).hexdigest())
    return path


class TestFromFile:
    def test_a_file_with_the_pinned_md5_is_registered_without_a_download(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        path = synthetic_partition(tmp_path, monkeypatch)
        monkeypatch.setattr(es, "open_url", lambda *a, **k: pytest.fail("--from-file downloads nothing"))
        root = tmp_path / "orthodb"
        es.bootstrap_orthodb_pezizomycotina(from_file=path, target_dir=root)
        assert es.partition_path(root).read_bytes() == path.read_bytes()
        manifest = es.read_manifest(root)
        assert manifest and manifest["build"]["route"] == "from_file" and manifest["registered_from"] == str(path)
        assert manifest["partition"]["md5"] == es.PARTITION.md5 and len(manifest["partition"]["sha256"]) == 64
        assert os.path.samefile(path, es.partition_path(root))  # hard-linked on one disk: no second copy
        assert manifest["registered_how"] == "hard-linked"

    def test_a_file_with_any_other_md5_is_refused_and_nothing_is_installed(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        path = synthetic_partition(tmp_path, monkeypatch)
        other = tmp_path / "other.fa"
        other.write_bytes(b">a:1\t10_0\nMKKX\n>b:1\t30_0\nMLLL\n")  # the same size, other bytes
        assert other.stat().st_size == path.stat().st_size
        root = tmp_path / "orthodb"
        with pytest.raises(es.EvidenceSetError, match="not the pinned"):
            es.bootstrap_orthodb_pezizomycotina(from_file=other, target_dir=root)
        assert not es.partition_path(root).exists() and es.read_manifest(root) is None

    def test_a_file_of_another_size_is_refused_before_it_is_read(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        synthetic_partition(tmp_path, monkeypatch)
        other = tmp_path / "short.fa"
        other.write_bytes(b">a\n")
        with pytest.raises(es.EvidenceSetError, match="bytes, not the pinned"):
            es.register_partition(tmp_path / "orthodb", other)

    def test_a_missing_file_is_refused(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        synthetic_partition(tmp_path, monkeypatch)
        with pytest.raises(es.EvidenceSetError, match="is not a file"):
            es.register_partition(tmp_path / "orthodb", tmp_path / "absent.fa")

    def test_the_file_is_copied_where_a_link_is_impossible(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        path = synthetic_partition(tmp_path, monkeypatch)
        monkeypatch.setattr(os, "link", lambda *a, **k: (_ for _ in ()).throw(OSError("cross-device link")))
        record = es.register_partition(tmp_path / "orthodb", path)
        assert record["registered_how"] == "copied" and not os.path.samefile(path, es.partition_path(tmp_path / "orthodb"))

    def test_a_partition_already_in_place_is_left_where_it_is(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        path = synthetic_partition(tmp_path, monkeypatch)
        target = es.partition_path(tmp_path / "orthodb")
        target.parent.mkdir(parents=True)
        os.link(path, target)
        assert es.register_partition(tmp_path / "orthodb", target)["registered_how"] == "in place"

    def test_setup_refuses_the_options_it_cannot_honour(self) -> None:
        with pytest.raises(ValueError, match="cannot be combined with --check-only"):
            setup_tools.setup_all_tools(check_only=True, tools=["orthodb_pezizomycotina"], orthodb_from_file="x.fa")
        with pytest.raises(ValueError, match="belong to the 'orthodb_pezizomycotina' tool"):
            setup_tools.setup_all_tools(tools=["go"], keep_source=True)
        with pytest.raises(ValueError, match="has nothing to keep"):
            setup_tools.setup_all_tools(tools=["orthodb_pezizomycotina"], orthodb_from_file="x.fa", keep_source=True)


# --------------------------------------------------------------------------------------------------------------------
# The pre-flight


@pytest.fixture
def installed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = synthetic_partition(tmp_path, monkeypatch)
    root = tmp_path / "orthodb"
    es.bootstrap_orthodb_pezizomycotina(from_file=path, target_dir=root)
    monkeypatch.setenv("FUNSUITE_ORTHODB_DIR", str(root))
    return root


class TestThePreflight:
    def test_an_installation_is_ready(self, installed: Path) -> None:
        assert es.orthodb_problems(installed) == [] and es.orthodb_problems(installed, deep=True) == []
        health = es.check_orthodb_health()
        assert health["ready"] is True and health["name"] == "orthodb_pezizomycotina" and health["release"] == "v13.0"

    def test_a_second_bootstrap_is_a_no_op(self, installed: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(es, "build_partition", lambda *a, **k: pytest.fail("an intact installation is not built again"))
        monkeypatch.setattr(es, "register_partition", lambda *a, **k: pytest.fail("nor registered again"))
        es.bootstrap_orthodb_pezizomycotina(target_dir=installed)

    def test_nothing_installed_names_the_setup_command_and_the_variable(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("FUNSUITE_ORTHODB_DIR", str(tmp_path / "empty"))
        health = es.check_orthodb_health()
        assert health["ready"] is False
        message = " ".join(health["errors"])
        assert "funsuite setup --tools orthodb_pezizomycotina" in message and "FUNSUITE_ORTHODB_DIR" in message

    def test_a_missing_partition_file_is_named(self, installed: Path) -> None:
        es.partition_path(installed).unlink()
        assert any("missing or changed" in p for p in es.orthodb_problems(installed))

    def test_a_changed_size_fails_the_run_preflight(self, installed: Path) -> None:
        with es.partition_path(installed).open("ab") as handle:
            handle.write(b"x")
        assert es.orthodb_problems(installed)

    def test_a_flipped_byte_passes_the_size_check_and_fails_setup_and_check_only(self, installed: Path) -> None:
        path = es.partition_path(installed)
        data = bytearray(path.read_bytes())
        data[10] ^= 1
        path.write_bytes(bytes(data))
        assert es.orthodb_problems(installed) == []
        assert any("pinned md5" in p for p in es.orthodb_problems(installed, deep=True))
        assert setup_tools.DEEP_SHA256_CHECKS["orthodb_pezizomycotina"]() != []

    def test_a_partition_selected_with_another_organism_list_is_refused(self, installed: Path) -> None:
        manifest = es.read_manifest(installed)
        assert manifest
        manifest["selection"]["organism_list"]["sha256"] = "0" * 64
        es.install_manifest(installed, manifest)
        assert any("another organism list" in p for p in es.orthodb_problems(installed))

    def test_a_manifest_of_another_release_is_refused(self, installed: Path) -> None:
        manifest = es.read_manifest(installed)
        assert manifest
        manifest["release"] = "v12.0"
        es.install_manifest(installed, manifest)
        assert any("another release" in p for p in es.orthodb_problems(installed))

    def test_a_run_downloads_and_reads_nothing_of_the_archive(self, installed: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(es, "open_url", lambda *a, **k: pytest.fail("the pre-flight downloads nothing"))
        monkeypatch.setattr(es, "md5_of", lambda *a, **k: pytest.fail("the run's pre-flight sizes the file, it does not hash it"))
        assert es.check_orthodb_health()["ready"] is True


# --------------------------------------------------------------------------------------------------------------------
# The light set


def lineage_for(*names_ranks: tuple[int, str, str]) -> Lineage:
    nodes = tuple(TaxNode(taxid, 1 if i == 0 else names_ranks[i - 1][0], rank, name) for i, (taxid, rank, name) in enumerate(names_ranks))
    return Lineage(Resolution(nodes[-1].taxid, nodes[-1].taxid, "current"), nodes)


ASCOMYCOTA_LINEAGE = (
    (2759, "superkingdom", "Eukaryota"),
    (4751, "kingdom", "Fungi"),
    (4890, "phylum", "Ascomycota"),
)
LINEAGES: dict[int, Lineage] = {
    5059: lineage_for(*ASCOMYCOTA_LINEAGE, (5052, "genus", "Aspergillus"), (5059, "species", "Aspergillus flavus")),
    5270: lineage_for((2759, "superkingdom", "Eukaryota"), (4751, "kingdom", "Fungi"), (5204, "phylum", "Basidiomycota"), (5270, "species", "Ustilago maydis")),
    5518: lineage_for(*ASCOMYCOTA_LINEAGE, (5506, "genus", "Fusarium"), (5518, "species", "Fusarium graminearum")),
}
#: The 3-entry fixture: an Aspergillus entry (two proteins), a Basidiomycete (one) and a Fusarium entry (one).
MIBIG_REFS: dict[str, dict[str, Any]] = {
    "BGC0000001:AAA11.1": {"taxon_id": "5059", "organism": "Aspergillus flavus", "mibig_accession": "BGC0000001"},
    "BGC0000001:AAA12.1": {"taxon_id": "5059", "organism": "Aspergillus flavus", "mibig_accession": "BGC0000001"},
    "BGC0000002:BBB21.1": {"taxon_id": "5270", "organism": "Ustilago maydis", "mibig_accession": "BGC0000002"},
    "BGC0000003:CCC31.1": {"taxon_id": "5518", "organism": "Fusarium graminearum", "mibig_accession": "BGC0000003"},
}


class TestTheMibigAscomycotaFilter:
    def test_three_entries_keep_the_two_ascomycetes_and_leave_the_basidiomycete(self) -> None:
        selection = es.select_mibig_ascomycota(MIBIG_REFS, lambda taxid: LINEAGES[taxid])
        assert selection.kept == ["BGC0000001:AAA11.1", "BGC0000001:AAA12.1", "BGC0000003:CCC31.1"]
        assert selection.left_out == ["BGC0000002:BBB21.1"]
        assert (selection.entries_kept, selection.entries_left_out, selection.taxa_kept, selection.taxa_left_out) == (2, 1, 2, 1)
        assert selection.left_out_by_phylum == {"Basidiomycota": 1}

    def test_the_filter_reads_the_lineage_not_the_name(self) -> None:
        lineages = {**LINEAGES, 5059: lineage_for((2759, "superkingdom", "Eukaryota"), (4751, "kingdom", "Fungi"), (4890, "phylum", "not called Ascomycota here"), (5059, "species", "x"))}
        assert "BGC0000001:AAA11.1" in es.select_mibig_ascomycota(MIBIG_REFS, lambda taxid: lineages[taxid]).kept

    def test_an_entry_with_no_taxon_stops_the_build_and_is_never_inferred(self) -> None:
        refs = {**MIBIG_REFS, "BGC0000004:DDD41.1": {"taxon_id": None, "organism": "Aspergillus niger"}}
        with pytest.raises(es.EvidenceSetError, match="carry no taxon id.*never infers"):
            es.select_mibig_ascomycota(refs, lambda taxid: LINEAGES[taxid])

    def test_a_taxon_the_pinned_taxonomy_cannot_resolve_stops_the_build(self) -> None:
        deleted = Lineage(Resolution(777, None, "deleted"), ())
        refs = {**MIBIG_REFS, "BGC0000005:EEE51.1": {"taxon_id": "777", "organism": "gone"}}
        with pytest.raises(es.EvidenceSetError, match="777 \\(deleted\\)"):
            es.select_mibig_ascomycota(refs, lambda taxid: deleted if taxid == 777 else LINEAGES[taxid])


class TestTheLightSetFiles:
    def swissprot(self) -> tuple[list[tuple[str, str]], dict[str, dict[str, Any]]]:
        records = [("P00001", "MKKKK"), ("P00002", "MLLLL")]
        refs = {"P00001": {"taxon_id": "5059", "organism": "Aspergillus flavus"}, "P00002": {"taxon_id": "5270", "organism": "Ustilago maydis"}}
        return records, refs

    def test_swissprot_is_whole_and_mibig_is_filtered(self, tmp_path: Path) -> None:
        swiss, swiss_refs = self.swissprot()
        mibig = [(ref_id, "MGG" + str(i)) for i, ref_id in enumerate(MIBIG_REFS)]
        keep = {"BGC0000001:AAA11.1", "BGC0000003:CCC31.1"}
        written = es.write_light_set(tmp_path, swiss, swiss_refs, mibig, MIBIG_REFS, keep, {"swissprot_fungi": "2026_03", "mibig": "5.0rc1 (pre-release)"})
        names = [name for name, _ in es.read_fasta_records(es.light_set_path(tmp_path))]
        assert names == ["P00001", "P00002", "BGC0000001:AAA11.1", "BGC0000003:CCC31.1"]
        assert written["records"] == 4 and written["records_by_source"] == {"swissprot_fungi": 2, "mibig": 2}
        rows = [line.split("\t") for line in es.light_table_path(tmp_path).read_text(encoding="utf-8").splitlines()]
        assert rows[0] == list(es.LIGHT_TABLE_COLUMNS)
        assert rows[1] == ["P00001", "swissprot_fungi", "2026_03", "5059", "Aspergillus flavus", ""]
        assert rows[3] == ["BGC0000001:AAA11.1", "mibig", "5.0rc1 (pre-release)", "5059", "Aspergillus flavus", "BGC0000001"]
        assert not list(tmp_path.glob("*.part"))

    def test_the_files_end_with_a_newline_and_hold_one_line_a_sequence(self, tmp_path: Path) -> None:
        swiss, swiss_refs = self.swissprot()
        es.write_light_set(tmp_path, swiss, swiss_refs, [], {}, set(), {"swissprot_fungi": "2026_03", "mibig": "x"})
        assert es.light_set_path(tmp_path).read_text(encoding="utf-8") == ">P00001\nMKKKK\n>P00002\nMLLLL\n"

    def test_a_duplicate_id_is_refused_and_leaves_no_part(self, tmp_path: Path) -> None:
        with pytest.raises(es.EvidenceSetError, match="twice"):
            es.write_light_set(tmp_path, [("P1", "MK"), ("P1", "ML")], {}, [], {}, set(), {"swissprot_fungi": "x", "mibig": "y"})
        assert not list(tmp_path.glob("*"))

    def test_a_multi_line_fasta_is_read_whole(self, tmp_path: Path) -> None:
        path = tmp_path / "x.faa"
        path.write_text(">a desc\nMKK\nLLL\n>b\nMGG\n", encoding="utf-8")
        assert list(es.read_fasta_records(path)) == [("a", "MKKLLL"), ("b", "MGG")]


# --------------------------------------------------------------------------------------------------------------------
# MetaEuk


FAKE_METAEUK = """#!/bin/sh
if [ "$1" = "version" ]; then echo "{version}"; exit 0; fi
if [ "$1" = "createdb" ]; then
  shift
  args=""
  while [ $# -gt 0 ]; do
    case "$1" in
      -*) break ;;
      *) args="$args $1"; shift ;;
    esac
  done
  set -- $args
  for last; do :; done
  for suffix in "" .dbtype .index .lookup .source _h _h.dbtype _h.index; do echo "$args" > "${{last}}${{suffix}}"; done
  exit 0
fi
echo "unexpected: $*" >&2
exit 2
"""


@pytest.fixture
def fake_metaeuk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[..., Path]:
    def make(version: str = mk.METAEUK_VERSION, script: str | None = None) -> Path:
        bin_dir = tmp_path / "metaeuk_env" / "bin"
        bin_dir.mkdir(parents=True, exist_ok=True)
        binary = bin_dir / "metaeuk"
        binary.write_text(script or FAKE_METAEUK.format(version=version), encoding="utf-8")
        binary.chmod(binary.stat().st_mode | stat.S_IXUSR)
        monkeypatch.setenv(mk.METAEUK_ENV_VAR, str(bin_dir.parent))
        return bin_dir

    return make


class TestMetaeuk:
    def test_the_pins_and_the_spec_agree(self) -> None:
        env = yaml.safe_load((REPO_ROOT / mk.METAEUK_ENV_FILE).read_text(encoding="utf-8"))
        assert env["name"] == mk.METAEUK_ENV_NAME == "funsuite-metaeuk"
        assert env["dependencies"] == [f"metaeuk={mk.METAEUK_VERSION}"] and env["channels"] == ["conda-forge", "bioconda"]
        assert mk.METAEUK_TAG.replace("-", ".") == mk.METAEUK_VERSION and mk.METAEUK_COMMIT.startswith("bba0d80")
        spec = TOOL_ENVS["metaeuk"]
        assert (spec.name, spec.file, spec.variable, spec.carries_funsuite) == ("funsuite-metaeuk", "workflow/envs/metaeuk.yaml", "FUNSUITE_METAEUK_ENV", False)
        assert mk.metaeuk_method() == "upstream:metaeuk@7.bba0d80"

    def test_unset_environment_names_setup_and_the_variable(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv(mk.METAEUK_ENV_VAR, raising=False)
        health = mk.check_metaeuk_health()
        assert health["ready"] is False and "funsuite setup --tools metaeuk" in health["errors"][0] and "FUNSUITE_METAEUK_ENV" in health["errors"][0]

    def test_an_environment_without_the_binary_is_named(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        (tmp_path / "bare" / "bin").mkdir(parents=True)
        monkeypatch.setenv(mk.METAEUK_ENV_VAR, str(tmp_path / "bare"))
        assert "lacks 'metaeuk'" in mk.check_metaeuk_health()["errors"][0]

    def test_the_pinned_version_is_ready(self, fake_metaeuk: Callable[..., Path]) -> None:
        fake_metaeuk()
        assert mk.check_metaeuk_health() == {
            "name": "metaeuk", "ready": True, "binaries": {"metaeuk": True}, "packages": {}, "assets": {}, "errors": [], "version": "7.bba0d80",
        }

    def test_another_version_is_refused(self, fake_metaeuk: Callable[..., Path]) -> None:
        fake_metaeuk("6.a5d39d9")
        health = mk.check_metaeuk_health()
        assert health["ready"] is False and "6.a5d39d9" in health["errors"][0] and "7.bba0d80 is pinned" in health["errors"][0]

    def test_createdb_names_the_option_set_and_the_input_order(self, fake_metaeuk: Callable[..., Path], tmp_path: Path) -> None:
        fake_metaeuk()
        command = mk.createdb_command([tmp_path / "light.faa", tmp_path / "part.fa"], tmp_path / "db" / "targetDB")
        assert command[1:] == ["createdb", str(tmp_path / "light.faa"), str(tmp_path / "part.fa"), str(tmp_path / "db" / "targetDB"), "--dbtype", "1", "-v", "2"]
        assert "--shuffle" not in command and "--threads" not in command  # MMseqs2's default shuffle; createdb has no thread option

    def test_create_database_renames_into_place_and_records_the_files(self, fake_metaeuk: Callable[..., Path], tmp_path: Path) -> None:
        fake_metaeuk()
        a, b = tmp_path / "light.faa", tmp_path / "part.fa"
        a.write_text(">x\nM\n"), b.write_text(">y\nM\n")
        record = mk.create_database([a, b], tmp_path / "metaeuk" / "targetDB", seconds=60)
        assert sorted(path.name for path in (tmp_path / "metaeuk").iterdir()) == sorted(f"targetDB{suffix}" for suffix in mk.DATABASE_SUFFIXES)
        assert record["metaeuk_version"] == "7.bba0d80" and record["bytes"] == sum(record["files"].values()) > 0
        assert record["argv"][:2] == ["metaeuk", "createdb"] and record["method"] == "upstream:metaeuk@7.bba0d80"

    def test_a_failed_createdb_leaves_nothing(self, fake_metaeuk: Callable[..., Path], tmp_path: Path) -> None:
        fake_metaeuk(script="#!/bin/sh\nif [ \"$1\" = version ]; then echo 7.bba0d80; exit 0; fi\ntouch \"$3\" \"$3.index\"\necho 'out of memory' >&2\nexit 1\n")
        a = tmp_path / "light.faa"
        a.write_text(">x\nM\n")
        with pytest.raises(mk.MetaeukError, match="out of memory"):
            mk.create_database([a], tmp_path / "metaeuk" / "targetDB", seconds=60)
        assert list((tmp_path / "metaeuk").glob("*")) == []  # the half-written files of the temporary prefix are gone

    def test_a_missing_input_is_refused(self, fake_metaeuk: Callable[..., Path], tmp_path: Path) -> None:
        fake_metaeuk()
        with pytest.raises(mk.MetaeukError, match="does not exist"):
            mk.create_database([tmp_path / "absent.faa"], tmp_path / "db", seconds=60)


# --------------------------------------------------------------------------------------------------------------------
# The gene_evidence step end to end (stand-in metaeuk, fake refhits)


@pytest.fixture
def evidence_world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_metaeuk: Callable[..., Path]) -> dict[str, Path]:
    """An installed partition, a fake refhits installation (Swiss-Prot Fungi + the 3-entry MIBiG fixture), a fake taxonomy and a stand-in
    ``metaeuk``: everything ``bootstrap_gene_evidence`` reads."""
    from funsuite_bgc_np import refhits_db, taxonomy

    partition = synthetic_partition(tmp_path, monkeypatch)
    orthodb = tmp_path / "orthodb"
    es.bootstrap_orthodb_pezizomycotina(from_file=partition, target_dir=orthodb)
    monkeypatch.setenv("FUNSUITE_ORTHODB_DIR", str(orthodb))
    fake_metaeuk()

    refhits = tmp_path / "refhits"
    refhits.mkdir()
    monkeypatch.setenv("FUNSUITE_REFHITS_DIR", str(refhits))
    swiss_refs = {"P00001": {"taxon_id": "5059", "organism": "Aspergillus flavus"}, "P00002": {"taxon_id": "5270", "organism": "Ustilago maydis"}}
    (refhits / "swissprot_fungi.faa").write_text(">P00001\nMKKKK\n>P00002\nMLLLL\n", encoding="utf-8")
    (refhits / "swissprot_fungi.refs.tsv").write_text("".join(f"{k}\t{json.dumps(v)}\n" for k, v in swiss_refs.items()), encoding="utf-8")
    (refhits / "mibig.faa").write_text("".join(f">{k}\nMGG{i}\n" for i, k in enumerate(MIBIG_REFS)), encoding="utf-8")
    (refhits / "mibig.refs.tsv").write_text("".join(f"{k}\t{json.dumps(v)}\n" for k, v in MIBIG_REFS.items()), encoding="utf-8")
    manifest = {
        "builder_version": "4",
        "databases": {
            "swissprot_fungi": {"release": "2026_03", "fasta_sha256": "a" * 64, "entries": 2},
            "mibig": {"release": "5.0rc1 (pre-release)", "fasta_sha256": "b" * 64, "entries": 4},
        },
    }
    (refhits / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(refhits_db, "check_refhits_health", lambda: {"ready": True, "errors": []})

    class FakeTaxonomy:
        @classmethod
        def open_installed(cls) -> FakeTaxonomy:
            return cls()

        def __enter__(self) -> FakeTaxonomy:
            return self

        def __exit__(self, *exc_info: object) -> None:
            return None

        def lineage(self, taxid: Any) -> Lineage:
            return LINEAGES[int(taxid)]

        def provenance(self) -> dict[str, str]:
            return {"source_name": "taxdmp_fake.zip", "source_sha256": "c" * 64, "snapshot_date": "2026-10-01"}

    monkeypatch.setattr(taxonomy, "Taxonomy", FakeTaxonomy)
    evidence = tmp_path / "gene_evidence"
    monkeypatch.setenv("FUNSUITE_GENE_EVIDENCE_DIR", str(evidence))
    return {"orthodb": orthodb, "refhits": refhits, "evidence": evidence}


class TestTheGeneEvidenceStep:
    def test_it_exports_the_light_set_and_builds_the_database(self, evidence_world: dict[str, Path]) -> None:
        root = evidence_world["evidence"]
        es.bootstrap_gene_evidence(target_dir=root)
        names = [name for name, _ in es.read_fasta_records(es.light_set_path(root))]
        assert names == ["P00001", "P00002", "BGC0000001:AAA11.1", "BGC0000001:AAA12.1", "BGC0000003:CCC31.1"]  # the Basidiomycete is left out
        manifest = es.read_evidence_manifest(root)
        assert manifest
        assert manifest["light_set"]["mibig"] == {
            "release": "5.0rc1 (pre-release)", "proteins_in_build": 4, "proteins_kept": 3, "proteins_left_out": 1, "entries_kept": 2,
            "entries_left_out": 1, "taxa_kept": 2, "taxa_left_out": 1, "left_out_by_phylum": {"Basidiomycota": 1}, "proteins_without_taxon": 0,
        }
        assert manifest["light_set"]["swissprot_fungi"] == {"proteins": 2, "release": "2026_03"}
        assert manifest["light_set"]["taxonomy"]["source_sha256"] == "c" * 64
        assert manifest["light_set"]["rule"] == es.LIGHT_SET_RULE and manifest["light_set"]["ascomycota_taxid"] == 4890
        assert manifest["orthodb_partition"]["md5"] == es.PARTITION.md5 and manifest["policy_version"] == TOOL_DEFAULTS["gene_prediction"]["policy_version"]
        database = manifest["metaeuk_database"]
        assert database["metaeuk_version"] == "7.bba0d80" and database["inputs"] == ["light_set.faa", "v13.0/Pezizomycotina_odb13.fa"]
        assert set(database["files"]) == {f"targetDB{suffix}" for suffix in mk.DATABASE_SUFFIXES}
        assert es.evidence_problems(root) == [] and es.evidence_problems(root, deep=True) == []
        assert es.check_gene_evidence_health()["ready"] is True

    def test_the_report_gets_three_records_of_provenance(self, evidence_world: dict[str, Path]) -> None:
        from funsuite_bgc_np.consolidation.models import EvidenceSetRecord

        es.bootstrap_gene_evidence(target_dir=evidence_world["evidence"])
        records = es.evidence_records()
        assert [r.name for r in records] == ["OrthoDB Pezizomycotina partition", "Light set", "MetaEuk database"]
        assert all(isinstance(r, EvidenceSetRecord) for r in records)
        orthodb, light, database = records
        assert orthodb.release == "v13.0" and orthodb.licence == "CC-BY-4.0" and orthodb.record_count == es.PARTITION.records
        assert {f.name: f.md5 for f in orthodb.files}["v13.0/Pezizomycotina_odb13.fa"] == es.PARTITION.md5
        assert {f.name for f in orthodb.files} >= {"odb13v0_aa_fasta.gz", "odb13v0_species.tab.gz", "README.txt", es.ORGANISM_LIST_FILE}
        assert orthodb.details["organism_list_sha256"] == es.ORGANISM_LIST_SHA256 and "selectClade" in (orthodb.filter or "")
        assert light.release == "Swiss-Prot Fungi 2026_03; MIBiG 5.0rc1 (pre-release)" and light.record_count == 5
        assert "Ascomycota" in (light.filter or "") and light.details["mibig"]["proteins_left_out"] == 1
        assert database.release == "MetaEuk 7.bba0d80" and database.record_count == 5 + es.PARTITION.records
        assert database.details["build_seconds"] >= 0 and database.details["bytes"] == sum(f.size_bytes or 0 for f in database.files)
        assert database.details["argv"][:2] == ["metaeuk", "createdb"]

    def test_the_records_need_the_installation(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("FUNSUITE_ORTHODB_DIR", str(tmp_path / "o"))
        monkeypatch.setenv("FUNSUITE_GENE_EVIDENCE_DIR", str(tmp_path / "g"))
        with pytest.raises(es.EvidenceSetError, match="not installed"):
            es.evidence_records()

    def test_a_second_bootstrap_does_nothing(self, evidence_world: dict[str, Path], monkeypatch: pytest.MonkeyPatch) -> None:
        root = evidence_world["evidence"]
        es.bootstrap_gene_evidence(target_dir=root)
        monkeypatch.setattr(es, "export_light_set", lambda *a, **k: pytest.fail("an intact installation is not exported again"))
        es.bootstrap_gene_evidence(target_dir=root)

    def test_it_needs_the_partition_and_metaeuk(self, evidence_world: dict[str, Path], monkeypatch: pytest.MonkeyPatch) -> None:
        es.partition_path(evidence_world["orthodb"]).unlink()
        with pytest.raises(es.EvidenceSetError, match="orthodb_pezizomycotina is not ready"):
            es.bootstrap_gene_evidence(target_dir=evidence_world["evidence"])
        monkeypatch.delenv(mk.METAEUK_ENV_VAR)
        es.bootstrap_orthodb_pezizomycotina(from_file=evidence_world["orthodb"].parent / "my_partition.fa", target_dir=evidence_world["orthodb"])
        with pytest.raises(es.EvidenceSetError, match="metaeuk is not ready"):
            es.bootstrap_gene_evidence(target_dir=evidence_world["evidence"])

    def test_a_missing_database_file_is_named(self, evidence_world: dict[str, Path]) -> None:
        root = evidence_world["evidence"]
        es.bootstrap_gene_evidence(target_dir=root)
        es.metaeuk_database_prefix(root).with_name("targetDB.lookup").unlink()
        assert any("targetDB.lookup" in p for p in es.evidence_problems(root))

    def test_a_changed_light_set_passes_the_size_check_and_fails_the_deep_check(self, evidence_world: dict[str, Path]) -> None:
        root = evidence_world["evidence"]
        es.bootstrap_gene_evidence(target_dir=root)
        path = es.light_set_path(root)
        data = bytearray(path.read_bytes())
        data[3] ^= 1
        path.write_bytes(bytes(data))
        assert es.evidence_problems(root) == [] and any("sha256" in p for p in es.evidence_problems(root, deep=True))
        assert setup_tools.DEEP_SHA256_CHECKS["gene_evidence"]() != []

    def test_rebuilt_refhits_databases_invalidate_the_light_set(self, evidence_world: dict[str, Path]) -> None:
        root = evidence_world["evidence"]
        es.bootstrap_gene_evidence(target_dir=root)
        manifest_file = evidence_world["refhits"] / "manifest.json"
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        manifest["databases"]["mibig"]["fasta_sha256"] = "d" * 64
        manifest_file.write_text(json.dumps(manifest), encoding="utf-8")
        assert any("other refhits databases" in p for p in es.evidence_problems(root))

    def test_a_database_built_over_another_partition_is_refused(self, evidence_world: dict[str, Path]) -> None:
        root = evidence_world["evidence"]
        es.bootstrap_gene_evidence(target_dir=root)
        manifest = es.read_evidence_manifest(root)
        assert manifest
        manifest["orthodb_partition"]["md5"] = "0" * 32
        es.write_manifest(root, es.EVIDENCE_MANIFEST, manifest)
        assert any("another OrthoDB partition" in p for p in es.evidence_problems(root))

    def test_a_database_built_by_another_metaeuk_is_refused(self, evidence_world: dict[str, Path]) -> None:
        root = evidence_world["evidence"]
        es.bootstrap_gene_evidence(target_dir=root)
        manifest = es.read_evidence_manifest(root)
        assert manifest
        manifest["metaeuk_database"]["metaeuk_version"] = "6.a5d39d9"
        es.write_manifest(root, es.EVIDENCE_MANIFEST, manifest)
        assert any("MetaEuk 6.a5d39d9" in p and "7.bba0d80" in p for p in es.evidence_problems(root))

    def test_nothing_installed_names_the_setup_command(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("FUNSUITE_GENE_EVIDENCE_DIR", str(tmp_path / "none"))
        health = es.check_gene_evidence_health()
        assert health["ready"] is False and "funsuite setup --tools gene_evidence" in health["errors"][0] and "FUNSUITE_GENE_EVIDENCE_DIR" in health["errors"][0]

    def test_a_full_disk_is_named_before_the_export(self, evidence_world: dict[str, Path], monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(es, "free_bytes", lambda path: 1)
        monkeypatch.setattr(es, "export_light_set", lambda *a, **k: pytest.fail("no export without room"))
        with pytest.raises(es.EvidenceSetError, match="Not enough free disk space"):
            es.bootstrap_gene_evidence(target_dir=evidence_world["evidence"])


# --------------------------------------------------------------------------------------------------------------------
# Setup, CLI, defaults, documentation


class TestSetupWiring:
    def test_the_three_steps_and_their_requirements(self) -> None:
        by_tool = setup_tools.SETUP_STEP_BY_TOOL
        assert by_tool["metaeuk"].helpers == ("metaeuk",)
        assert by_tool["orthodb_pezizomycotina"].requires == ()
        assert set(by_tool["gene_evidence"].requires) == {"orthodb_pezizomycotina", "refhits", "taxdump", "metaeuk"}
        assert {"metaeuk", "orthodb_pezizomycotina", "gene_evidence"} <= setup_tools.KNOWN_TOOLS
        order = [step.tool for step in setup_tools.setup_plan(["gene_evidence"])]
        assert order.index("taxdump") < order.index("refhits") < order.index("gene_evidence") and order.index("orthodb_pezizomycotina") < order.index("gene_evidence")

    def test_a_dash_is_an_underscore_in_tool_names(self) -> None:
        assert [step.tool for step in setup_tools.setup_plan(["orthodb-pezizomycotina"])] == ["orthodb_pezizomycotina"]

    def test_the_tool_health_dispatch(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        monkeypatch.setenv("FUNSUITE_ORTHODB_DIR", str(tmp_path / "o"))
        monkeypatch.setenv("FUNSUITE_GENE_EVIDENCE_DIR", str(tmp_path / "g"))
        monkeypatch.delenv(mk.METAEUK_ENV_VAR, raising=False)
        for name in ("metaeuk", "orthodb_pezizomycotina", "gene_evidence"):
            health = setup_tools.check_tool_health(name)
            assert health["name"] == name and health["ready"] is False and health["errors"]

    def test_bootstrap_tool_passes_the_orthodb_options_through(self, monkeypatch: pytest.MonkeyPatch) -> None:
        seen: dict[str, Any] = {}
        monkeypatch.setattr(setup_tools, "bootstrap_orthodb_pezizomycotina", lambda **kwargs: seen.update(kwargs))
        assert setup_tools.bootstrap_tool("orthodb-pezizomycotina", orthodb_from_file="p.fa", keep_source=False)
        assert seen["from_file"] == "p.fa" and seen["keep_source"] is False

    def test_setup_passes_the_options_only_to_the_orthodb_step(self, monkeypatch: pytest.MonkeyPatch) -> None:
        calls: list[tuple[str, dict[str, Any]]] = []
        monkeypatch.setattr(setup_tools, "bootstrap_tool", lambda tool, **kwargs: calls.append((tool, kwargs)) or True)
        steps = [setup_tools.SETUP_STEP_BY_TOOL["go"], setup_tools.SETUP_STEP_BY_TOOL["orthodb_pezizomycotina"]]
        report = setup_tools.SetupReport(outcomes={step.tool: setup_tools.ToolOutcome(step.tool) for step in steps})
        setup_tools._install_assets(steps, report, None, orthodb={"from_file": "p.fa", "keep_source": False})
        assert dict(calls)["go"] == {"reporter": None}
        assert dict(calls)["orthodb_pezizomycotina"] == {"reporter": None, "orthodb_from_file": "p.fa", "keep_source": False}

    def test_the_setup_command_takes_from_file_and_keep_source(self) -> None:
        parser = cli.build_parser()
        args = parser.parse_args(["setup", "--tools", "orthodb-pezizomycotina", "--from-file", "/x/p.fa"])
        assert args.orthodb_from_file == "/x/p.fa" and args.keep_source is False
        assert parser.parse_args(["setup", "--keep-source"]).keep_source is True
        standalone = parser.parse_args(["bootstrap-orthodb-pezizomycotina", "--from-file", "p.fa"])
        assert standalone.command == "bootstrap-orthodb-pezizomycotina" and standalone.from_file == "p.fa"

    def test_the_standalone_command_refuses_both_options(self, capsys: pytest.CaptureFixture[str]) -> None:
        with pytest.raises(SystemExit):
            cli.main(["bootstrap-orthodb-pezizomycotina", "--from-file", "p.fa", "--keep-source"])
        assert "nothing to keep" in capsys.readouterr().err

    def test_the_standalone_command_registers_a_file(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        path = synthetic_partition(tmp_path, monkeypatch)
        monkeypatch.setenv("FUNSUITE_ORTHODB_DIR", str(tmp_path / "orthodb"))
        assert cli.main(["bootstrap-orthodb-pezizomycotina", "--from-file", str(path), "--log-dir", str(tmp_path / "logs")]) in (0, None)
        assert es.orthodb_problems(tmp_path / "orthodb", deep=True) == []


class TestDefaults:
    def test_the_step_0_numbers_and_the_policy_version(self) -> None:
        defaults = TOOL_DEFAULTS["gene_prediction"]
        # T562 adds the evidence sets: a rule moves the version (1.1.0); each later card that adds a rule moves it again (T551: 1.2.0)
        major, minor, _patch = (int(part) for part in defaults["policy_version"].split("."))
        assert (major, minor) >= (1, 1)
        assert defaults["orthodb_stream_attempts"] == 3
        assert defaults["orthodb_min_free_bytes"] > 0 and defaults["orthodb_free_space_margin_bytes"] > 0
        assert defaults["metaeuk_database_bytes_estimate"] > es.PARTITION.size

    def test_the_estimate_of_the_database_is_the_measured_size_within_a_margin(self) -> None:
        measured = 9_483_113_338  # the database built over the light set and the partition on 2026-10-29 (see the Outcome of T562)
        estimate = TOOL_DEFAULTS["gene_prediction"]["metaeuk_database_bytes_estimate"]
        assert measured <= estimate <= 2 * measured


class TestDocumentation:
    def test_notice_and_the_licence_table_attribute_the_data(self) -> None:
        notice = (REPO_ROOT / "NOTICE").read_text(encoding="utf-8")
        licences = (REPO_ROOT / "docs" / "third_party_licenses.md").read_text(encoding="utf-8")
        for text in (notice, licences):
            assert "OrthoDB" in text and "Tegenfeldt" in text and "gkae987" in text and "CC-BY-4.0" in text
            assert "MetaEuk" in text and "GPL-3.0" in text
        assert "selectClade" in licences or "orthodb-clades" in licences

    def test_the_specification_describes_the_sets(self) -> None:
        spec = (REPO_ROOT / "docs" / "gene_prediction.md").read_text(encoding="utf-8")
        for needle in ("odb13v0_aa_fasta.gz", es.PARTITION.md5, "--keep-source", "--from-file", "light set", "targetDB", "B, J, Z"):
            assert needle in spec, needle

    def test_the_new_variables_have_a_row_in_the_docs_and_claude(self) -> None:
        documents = (("docs/installation.md", "docs/setup_assets.md"), ("CLAUDE.md",))
        for name in ("ORTHODB", "GENE_EVIDENCE"):
            for document in documents:
                assert f"FUNSUITE_{name}_DIR" in "".join((REPO_ROOT / d).read_text(encoding="utf-8") for d in document), (name, document)
        for document in documents:
            assert "FUNSUITE_METAEUK_ENV" in "".join((REPO_ROOT / d).read_text(encoding="utf-8") for d in document)


@pytest.mark.integration
def test_the_installed_partition_is_the_pinned_one() -> None:
    """Reads a real installation named by ``FUNSUITE_ORTHODB_DIR`` (built by ``funsuite setup --tools orthodb_pezizomycotina``)."""
    if not os.environ.get("FUNSUITE_ORTHODB_DIR"):
        pytest.skip("FUNSUITE_ORTHODB_DIR names no installed OrthoDB partition")
    assert es.orthodb_problems(deep=True) == []
