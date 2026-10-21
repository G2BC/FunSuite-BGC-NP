"""Trim a real ``dbcan`` run to the fixture of the annotator (T272).

Usage (from the repository root, with the funsuite package importable)::

    python tests/fixtures/annotation/dbcan/trim_dbcan_fixture.py <results>/<sample> tests/fixtures/annotation/dbcan

``<results>/<sample>`` holds the BGC Mining report, its GenBank and a ``funsuite bgc-annotate`` run with ``dbcan``
(``bgc_annotate/raw/dbcan/<chunk>/``: run_dbcan's ``overview.tsv``, ``dbCAN_hmm_results.tsv``,
``dbCANsub_hmm_results.tsv`` and ``diamond.out``).

The fixture keeps (README.md says why each one):

* ``proteins.fasta``: the proteins of :data:`KEEP`, named by locus tag, as the BGC Mining GenBank gives them;
* ``bgcs.json``: the consolidated BGCs of those proteins (their ids and members among :data:`KEEP`);
* the four tables, run_dbcan's own rows for those proteins (named by sequence key) under their own headers, unchanged.

Nothing of the dbCAN databases is kept. The same input gives the same bytes.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from funsuite_bgc_np import dbcan as db
from funsuite_bgc_np.bgc_annotate import load_scope

#: BGC proteins of A. fumigatus Af293 chromosome 6 (README.md says what each one shows).
KEEP: tuple[str, ...] = (
    "AFUA_6G00380",
    "AFUA_6G00500",
    "AFUA_6G00520",
    "AFUA_6G03570",
    "AFUA_6G08510",
    "AFUA_6G09540",
    "AFUA_6G09660",
    "AFUA_6G09780",
    "AFUA_6G09790",
    "AFUA_6G12030",
    "AFUA_6G12070",
    "AFUA_6G12080",
    "AFUA_6G14050",
)
TABLES: tuple[str, ...] = (db.OVERVIEW_FILE, db.HMM_FILE, db.SUB_FILE, db.DIAMOND_FILE)


def _rows(path: Path, keys: set[str], key_column: int) -> str:
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    return lines[0] + "".join(line for line in lines[1:] if line.split("\t")[key_column] in keys)


def main(sample: Path, out: Path) -> None:
    scope = load_scope(sample / "consolidated" / "fungi_bgc_consolidated.json")
    keys = {scope.genes[tag].seq_key: tag for tag in KEEP}
    assert None not in keys, "a kept gene has no usable translation"
    chunks = sorted((sample / "bgc_annotate" / "raw" / "dbcan").iterdir())
    if len(chunks) != 1:
        raise SystemExit(f"expected one chunk of the dbcan run, found {len(chunks)}")
    out.mkdir(parents=True, exist_ok=True)
    fasta = "".join(f">{tag}\n{scope.proteins[key].translation}\n" for key, tag in sorted(keys.items(), key=lambda kv: kv[1]))
    (out / "proteins.fasta").write_text(fasta, encoding="utf-8")
    bgcs: dict[str, list[str]] = {}
    for tag in KEEP:
        for bgc in scope.genes[tag].bgc_ids:
            bgcs.setdefault(bgc, []).append(tag)
    (out / "bgcs.json").write_text(json.dumps({k: sorted(v) for k, v in sorted(bgcs.items())}, indent=2) + "\n", encoding="utf-8")
    key_columns = {db.OVERVIEW_FILE: 0, db.HMM_FILE: 2, db.SUB_FILE: 5, db.DIAMOND_FILE: 0}
    for name in TABLES:
        (out / name).write_text(_rows(chunks[0] / name, set(keys), key_columns[name]), encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
