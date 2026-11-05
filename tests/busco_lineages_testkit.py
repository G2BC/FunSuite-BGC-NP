"""Synthetic BUSCO lineage datasets for the unit tests of ``funsuite_bgc_np.busco_lineages`` (T691).

A dataset here has the layout of a real odb12.2 archive (``dataset.cfg``, ``hmms/``, ``prfl/``, ``scores_cutoff``, ``lengths_cutoff``,
``links_to_ODB12.2.txt``, ``refseq_db.faa.gz``, ``ancestral``, ``ancestral_variants``, ``info/``) with three to four markers, and each
``hmms/*.hmm`` is a real HMMER3 profile that pyhmmer builds from a four-line alignment (so a dataset can be searched, not just listed). No
real BUSCO file is in the tests: the datasets are CC BY-ND 4.0 and the pins are the only thing of them the package carries. The pins of a
synthetic dataset are computed from the archive made here with the module's own functions, so a test of the builder exercises its
assertions against bytes it did not choose. The pins describe the files a lean install keeps (``busco.is_kept``); ``archive_files`` and
``archive_bytes`` are the whole archive (T701).
"""

from __future__ import annotations

import gzip
import io
import tarfile
import urllib.error
import urllib.request
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from funsuite_bgc_np import busco_lineages as busco

SERVER = "https://busco.test/v6/data"
VERSION = "2026-05-13"
ODB = "12.2"

#: The lineages of the synthetic set: (name, NCBI taxon, taxid, rank, markers). The fallback is the kingdom, as in the real pins (decision 80, T701).
LINEAGES: tuple[tuple[str, str, int, str, int], ...] = (
    ("fungi_odb12.2", "Fungi", 4751, "kingdom", 3),
    ("ascomycota_odb12.2", "Ascomycota", 4890, "phylum", 3),
    ("eurotiomycetes_odb12.2", "Eurotiomycetes", 147545, "class", 3),
    ("sordariomycetes_odb12.2", "Sordariomycetes", 147550, "class", 4),
    ("agaricales_odb12.2", "Agaricales", 5338, "order", 3),
)

_ALIGNMENT = ("MKVLAAGIVGLLLAQPSEA", "MKVLAAGIVGLLLAQPTEA", "MKILAAGIVGLLMAQPSEA", "MKVLAAGLVGLLLAQPSEA")


def profile_text(number: str, variant: int = 0) -> bytes:
    """A real HMMER3 profile named ``number``, built by pyhmmer (HMMER 3.4's code) from four aligned sequences."""
    from pyhmmer.easel import Alphabet, TextMSA, TextSequence
    from pyhmmer.plan7 import Background, Builder

    alphabet = Alphabet.amino()
    sequences = [seq[variant:] + seq[:variant] for seq in _ALIGNMENT]
    msa = TextMSA(name=number.encode(), sequences=[TextSequence(name=f"s{i}".encode(), sequence=seq) for i, seq in enumerate(sequences)]).digitize(alphabet)
    hmm, _, _ = Builder(alphabet).build_msa(msa, Background(alphabet))
    buffer = io.BytesIO()
    hmm.write(buffer)
    return buffer.getvalue()


def write_dataset(parent: Path, name: str, taxid: int, markers: int, *, version: str = VERSION, number_of_buscos: int | None = None) -> Path:
    """One unpacked dataset ``<parent>/<name>/`` with ``markers`` markers (``dataset.cfg`` may be made to claim another count)."""
    root = parent / name
    (root / "hmms").mkdir(parents=True)
    (root / "prfl").mkdir()
    (root / "info").mkdir()
    ids = [f"{1000 + index}at{taxid}" for index in range(markers)]
    for index, marker in enumerate(ids):
        (root / "hmms" / f"{marker}.hmm").write_bytes(profile_text(marker.split("at")[0], index))
        (root / "prfl" / f"{marker}.prfl").write_text(f"[name]\nunknown\n# marker {marker}\n", encoding="utf-8")
    (root / "scores_cutoff").write_text("".join(f"{marker}\t{50 + index * 10.5}\n" for index, marker in enumerate(ids)), encoding="utf-8")
    (root / "lengths_cutoff").write_text("".join(f"{marker}\t{200 + index}.0\t{10 + index}.5\n" for index, marker in enumerate(ids)), encoding="utf-8")
    (root / f"links_to_ODB{ODB}.txt").write_text(
        "".join(f"{marker}\tsynthetic group {index}\thttps://v12-2.orthodb.org/?query={marker}\n" for index, marker in enumerate(ids)), encoding="utf-8"
    )
    (root / "refseq_db.faa.gz").write_bytes(gzip.compress(b">x\nMKVLAAGIV\n", mtime=0))
    (root / "ancestral").write_text(">anc\nMKV\n", encoding="utf-8")
    (root / "ancestral_variants").write_text(">anc_v\nMKV\n", encoding="utf-8")
    (root / "info" / "species.info").write_text("species\t1\n", encoding="utf-8")
    (root / "info" / "ogs.id.info").write_text("og\t1\n", encoding="utf-8")
    config = {
        "name": name,
        "domain": "eukaryota",
        "creation_date": version,
        "number_of_BUSCOs": markers if number_of_buscos is None else number_of_buscos,
        "number_of_species": 2,
        "ncbi_taxid": taxid,
        "OrthoDB_version": ODB,
        "dataset_version": "01",
    }
    (root / "dataset.cfg").write_text("".join(f"{key}={value}\n" for key, value in config.items()), encoding="utf-8")
    return root


def pack(dataset: Path, destination: Path, version: str = VERSION, *, extra: Sequence[tarfile.TarInfo] = ()) -> Path:
    """``<destination>/<name>.<version>.tar.gz`` of an unpacked dataset (members in sorted order, mtime 0)."""
    archive = destination / f"{dataset.name}.{version}.tar.gz"
    destination.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(dataset, arcname=dataset.name, recursive=False)
        for path in sorted(dataset.rglob("*")):
            tar.add(path, arcname=f"{dataset.name}/{path.relative_to(dataset).as_posix()}", recursive=False)
        for info in extra:
            tar.addfile(info)
    return archive


@dataclass(frozen=True)
class SyntheticRelease:
    """A set of synthetic archives, the pins that describe them and a server that serves them."""

    pins: busco.Pins
    archives: dict[str, Path]  # by URL
    directory: Path

    def opener(self, requests: list[Any] | None = None):
        """A ``urlopen`` stand-in: serves the archive of a URL, honours ``Range: bytes=N-`` (206) and records each request."""

        def open_url(request: urllib.request.Request, timeout: float = 0.0):
            if requests is not None:
                requests.append(request)
            path = self.archives.get(request.full_url)
            if path is None:
                raise urllib.error.HTTPError(request.full_url, 404, "not found", None, None)  # type: ignore[arg-type]
            data = path.read_bytes()
            range_header = request.get_header("Range")
            status = 200
            if range_header:
                data = data[int(range_header.removeprefix("bytes=").rstrip("-")) :]
                status = 206
            response = _Response(data)
            response.status = status
            return response

        return open_url


class _Response(io.BytesIO):
    status = 200

    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()


def make_release(
    directory: Path,
    lineages: Sequence[tuple[str, str, int, str, int]] = LINEAGES,
    *,
    fallback: str = "fungi_odb12.2",
) -> SyntheticRelease:
    """Build the datasets and archives of ``lineages`` under ``directory`` and the pins that describe them (md5, size, sha256 and the tree
    digests computed from the bytes made here)."""
    unpacked = directory / "unpacked"
    pins: list[busco.LineagePin] = []
    archives: dict[str, Path] = {}
    for name, taxon, taxid, rank, markers in lineages:
        dataset = write_dataset(unpacked, name, taxid, markers)
        archive = pack(dataset, directory / "archives")
        md5, sha = busco.file_digests(archive)
        whole = busco.tree_digests(dataset, content=False)
        digests = busco.tree_digests(dataset, content=True, keep=busco.is_kept)
        pin = busco.LineagePin(
            name, taxon, taxid, rank, VERSION, md5, archive.stat().st_size, sha, markers, whole.files, whole.bytes,
            digests.files, digests.bytes, digests.listing_sha256, digests.content_sha256 or "",
        )
        pins.append(pin)
        archives[pin.url(SERVER)] = archive
    release = busco.Pins("odb12.2", "OrthoDB v12.2", SERVER, f"{SERVER}/file_versions.tsv", "0" * 32, "2026-11-04", fallback, tuple(pins))
    return SyntheticRelease(release, archives, directory)


def pins_yaml(pins: busco.Pins) -> str:
    """The ``lineages.yaml`` text of ``pins`` (what ``parse_pins`` reads)."""
    import yaml

    return yaml.safe_dump({"format": 1, **pins.record()}, sort_keys=False)
