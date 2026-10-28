"""Cut the whole entries tests/test_refhits_claims.py reads from the pinned Swiss-Prot fungal division file.

A maintainer script (nothing imports it). Usage::

    python tests/fixtures/annotation/claims/build_entries_fixture.py <uniprot_sprot_fungi.dat.gz> tests/fixtures/annotation/claims/entries.dat.gz

Each entry is copied unchanged (UniProt's text, CC BY 4.0) in the order of ``ACCESSIONS``; the gzip carries no time stamp, so the
same file gives the same bytes. What each entry is there to show is in ``tests/test_refhits_claims.py`` (``EXPECTED``).
"""

from __future__ import annotations

import gzip
import io
import sys
from pathlib import Path

ACCESSIONS = (
    "P07046",  # 3SHD_NEUCR: inline attributions, an experimental CATALYTIC ACTIVITY with Rhea ids, an EC with ECO:0000269
    "E9RAH5",  # GLIT_ASPFU: a cluster enzyme whose own steps are named by "oxidized by gliT"
    "Q4WMJ5",  # GLIM_ASPFU: the pathway narrative of other enzymes: membership only
    "Q4WR20",  # HELB3_ASPFU: "helB3-mediated oxidation of C-21"
    "E9R876",  # GLIA_ASPFU: an efflux pump whose evidence is a knockout phenotype
    "Q4WIN8",  # CUFA_ASPFU: a transcription factor with phenotype and membership claims
    "Q4WF51",  # MIRD_ASPFU: a transporter "involved in" an uptake
    "A0A194XJX1",  # SCPY_MOLSC: an EC number with ECO:0000269 and no experimental activity claim
    "P52719",  # PEPS_ASPPH: "Removes ... amino acids from the C-terminal position"
    "A0A1U8QWA2",  # ATR12_EMENI: "NRPS-like enzyme with an unusual domain architecture that converts ..."
    "Q52UT1",  # ATO1_OMPOL: the only activity of the protein itself is hedged ("probably catalyzed by ... ato1")
    "Q4WMK0",  # GLIZ_ASPFU: a regulator whose function sentence rests on a knockout
)


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    wanted = set(ACCESSIONS)
    found: dict[str, str] = {}
    entry: list[str] = []
    with gzip.open(argv[1], "rt", encoding="utf-8") as handle:
        for line in handle:
            entry.append(line)
            if line.startswith("//"):
                accession = next((l[5:].split(";")[0].strip() for l in entry if l.startswith("AC   ")), "")
                if accession in wanted:
                    found[accession] = "".join(entry)
                entry = []
    missing = [a for a in ACCESSIONS if a not in found]
    if missing:
        print("not in the file:", missing)
        return 1
    buffer = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buffer, mtime=0) as out:
        out.write("".join(found[a] for a in ACCESSIONS).encode("utf-8"))
    Path(argv[2]).write_bytes(buffer.getvalue())
    print(f"{len(found)} entries, {len(buffer.getvalue())} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
