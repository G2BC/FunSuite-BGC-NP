"""Record the PubChem PUG-REST answers the unit tests of the compound structure table (T597) replay.

Maintainer script, NOT run by a test and never by the package (nothing at run time reads the network): it asks PubChem, at most five
requests a second, for the names and CIDs below with the package's own client (:mod:`funsuite_bgc_np.curated_bgc.pubchem`) and writes
each raw answer, exactly as the setup step keeps it, to ``tests/fixtures/curated_bgc/pubchem/``. The tests replay those files through
the real client (``tests/curated_bgc_testkit.recorded_opener``), so what is tested is the code that reads a real PubChem answer.

    python tests/fixtures/curated_bgc/record_pubchem.py tests/fixtures/curated_bgc/pubchem

Re-recording changes the files (PubChem moves); the tests that name a number (a formula, an InChIKey) then tell what moved.
"""

from __future__ import annotations

import sys
from pathlib import Path

from funsuite_bgc_np.curated_bgc import pubchem

#: ``(name or CID, why the tests need it)``.
NAMES = {
    "Gliotoxin": "BGC0003307's compound (the fixture entry): one compound; PubChem's stereochemistry differs from MIBiG's at one centre",
    "fumiquinazoline A": "BGC0000355: a name with two stereoisomer records of one skeleton",
    "fumiquinazoline C": "BGC0000355",
    "fumiquinazoline D": "BGC0000355",
    "Omphalotin": "BGC0003175: a name PubChem lists as two records of one skeleton",
    "harzianum B": "BGC0001613 (retired; MIBiG records no structure): PubChem finds one compound under the name",
    "phomopsin A": "MIBiG's SMILES is C18H24O5; the compound PubChem holds under the name is C36H45ClN6O12",
    "compactin": "MIBiG's SMILES is an opened lactone: a different skeleton from PubChem's",
    "agnestin B": "a name PubChem lists as two records of two skeletons (ambiguous)",
    "fusicoccin A": "a name PubChem lists as five stereoisomer records of one skeleton",
    "prelucilactaene A": "a name PubChem does not know (HTTP 404)",
    "TAFC": "the PI's synonym for triacetylfusarinine C: PubChem holds it only as the iron(III) complex",
}
CIDS = {
    "6223": "gliotoxin (the CID MIBiG records for BGC0003307)",
    "11247802": "fumiquinazoline A (BGC0000355)",
    "10003515": "fumiquinazoline C (BGC0000355)",
    "9980845": "fumiquinazoline D (BGC0000355)",
    "64715": "compactin: used for a compound that MIBiG gives only a CID",
}


def main(target: str) -> int:
    cache = pubchem.PubchemCache(Path(target))
    requests = [pubchem.PubchemRequest(pubchem.KIND_NAME, name) for name in NAMES] + [pubchem.PubchemRequest(pubchem.KIND_CID, cid) for cid in CIDS]
    result = pubchem.retrieve(requests, cache, pubchem.PubchemClient())
    print(f"{len(requests)} requests, {result.sent} sent, {result.cached} already in {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
