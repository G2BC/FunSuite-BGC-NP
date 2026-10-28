"""Write the MIBiG 5.0rc1 fixture of the refhits tests (card T491) from the real pinned downloads.

Usage (from the repository root)::

    python tests/fixtures/refhits/make_mibig5_fixture.py <cache> tests/fixtures/refhits

``<cache>`` is the ``--cache`` directory of ``src/funsuite_bgc_np/resources/refhits/build_mibig5_manifest.py`` (it holds the
pinned ``mibig_json_5.0rc1.tar.bz2`` and, in ``nuccore/``, the NCBI records that script fetched). The fixture keeps, byte for
byte, six entries of the 5.0rc1 archive (README.md says what each one shows) and the two NCBI records the tests serve as
E-utilities' answers. The archive is written with fixed member times and owners, so the same input gives the same bytes.
"""

from __future__ import annotations

import io
import shutil
import sys
import tarfile
from pathlib import Path

KEEP = ("BGC0000016", "BGC0000355", "BGC0001613", "BGC0003024", "BGC0003175", "BGC0003307")
RECORDS = ("AY838877.1_1_27768.gb", "PV026309_0_0.gb")


def main(cache: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    wanted = {f"mibig-5.0rc1-data/{accession}.json": accession for accession in KEEP}
    members: dict[str, bytes] = {}
    with tarfile.open(cache / "mibig_json_5.0rc1.tar.bz2", mode="r:bz2") as archive:
        for member in archive:
            if member.name in wanted:
                members[member.name] = archive.extractfile(member).read()
    assert sorted(members) == sorted(wanted), "an entry is not in the archive"
    with tarfile.open(out / "mibig_json_5.0rc1.tar.bz2", mode="w:bz2") as target:
        for name in sorted(members):
            info = tarfile.TarInfo(name)
            info.size, info.mtime, info.mode = len(members[name]), 0, 0o644
            target.addfile(info, io.BytesIO(members[name]))
    for record in RECORDS:
        shutil.copyfile(cache / "nuccore" / record, out / record)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
