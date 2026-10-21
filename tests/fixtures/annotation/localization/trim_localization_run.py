"""Trim a genome-wide InterProScan 6 run to the fixture of the localization annotator (T275).

Usage (from the repository root, with the funsuite package importable)::

    python tests/fixtures/annotation/localization/trim_localization_run.py <results>/<sample> \
        tests/fixtures/annotation/localization

``<results>/<sample>/interproscan/`` holds the run ``funsuite interproscan`` wrote (``interproscan.json``,
``interproscan.tsv``, ``proteins.fasta``, ``<sample>_interproscan_run.json``). The fixture keeps the proteins of
:data:`KEEP` and, of every kept result, the matches of :data:`KEPT_LIBRARIES` only: the localization annotator reads no
other member, and SignalP 6's predictions (the user's licensed copy, board decision 40) are not redistributed. Every
value kept is InterProScan's or the record's. What changes: the record's ``proteome`` and ``results`` describe the
trimmed files (recomputed with the product's own ``interproscan.tsv_summary``) and every absolute path of the record
becomes ``<path>/<its last part>``. The same input gives the same bytes. README.md says why each protein is kept.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

from funsuite_bgc_np.interproscan import RUN_JSON, RUN_MANIFEST_SUFFIX, RUN_PROTEOME, RUN_TSV, tsv_summary

#: Seven genes of the consolidated BGCs of A. fumigatus Af293 chromosome 6 (README.md says what each one shows).
KEEP = (
    "AFUA_6G00360",
    "AFUA_6G03480",
    "AFUA_6G03540",
    "AFUA_6G08480",
    "AFUA_6G09530",
    "AFUA_6G13780",
    "AFUA_6G14060",
)
#: The members whose matches are kept: DeepTMHMM2 (a source of the annotator) and TMbed (counted, no row).
KEPT_LIBRARIES = ("DeepTMHMM2", "TMbed")
ABSOLUTE_PATH = re.compile(r"(?<![\w<>.:/])/(?:[^/\s\"',:]+/)+([^/\s\"',:]*)")


def _sanitize(value):
    if isinstance(value, str):
        return ABSOLUTE_PATH.sub(lambda m: f"<path>/{m.group(1)}", value)
    if isinstance(value, list):
        return [_sanitize(item) for item in value]
    if isinstance(value, dict):
        return {key: _sanitize(item) for key, item in value.items()}
    return value


def _fasta(path: Path) -> list[tuple[str, str]]:
    records: list[tuple[str, list[str]]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith(">"):
            records.append((line[1:].split()[0], []))
        elif records:
            records[-1][1].append(line.strip())
    return [(name, "".join(parts)) for name, parts in records]


def main(sample_dir: Path, out: Path) -> None:
    run = sample_dir / "interproscan"
    target = out / "interproscan"
    target.mkdir(parents=True, exist_ok=True)

    data = json.loads((run / RUN_JSON).read_text(encoding="utf-8"))
    kept = []
    for result in data["results"]:
        if not {x["id"] for x in result["xref"]} & set(KEEP):
            continue
        result = dict(result)
        result["matches"] = [
            m for m in result["matches"] if m["signature"]["signatureLibraryRelease"]["library"] in KEPT_LIBRARIES
        ]
        kept.append(result)
    trimmed = {key: value for key, value in data.items() if key != "results"} | {"results": kept}
    (target / RUN_JSON).write_text(json.dumps(trimmed, indent=1) + "\n", encoding="utf-8")

    lines = [
        line
        for line in (run / RUN_TSV).read_text(encoding="utf-8").splitlines(keepends=True)
        if line.split("\t")[0] in KEEP and line.split("\t")[3] in KEPT_LIBRARIES
    ]
    tsv = target / RUN_TSV
    tsv.write_text("".join(lines), encoding="utf-8")

    proteins = [record for record in _fasta(run / RUN_PROTEOME) if record[0] in KEEP]
    (target / RUN_PROTEOME).write_text("".join(f">{n}\n{s}\n" for n, s in proteins), encoding="utf-8")

    manifest_file = next(run.glob(f"*{RUN_MANIFEST_SUFFIX}"))
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    digest = hashlib.sha256()
    for name, sequence in proteins:
        digest.update(f">{name}\n{sequence}\n".encode())
    manifest["proteome"].update(
        {"proteins": len(proteins), "residues": sum(len(s) for _, s in proteins), "sha256": digest.hexdigest()}
    )
    tasks = (manifest.get("results") or {}).get("tasks_by_label")
    manifest["results"] = {
        "tsv": RUN_TSV,
        "json": RUN_JSON,
        "tsv_sha256": hashlib.sha256(tsv.read_bytes()).hexdigest(),
        "tsv_bytes": tsv.stat().st_size,
        "json_bytes": (target / RUN_JSON).stat().st_size,
        **tsv_summary(tsv),
        "tasks_by_label": tasks,
    }
    (target / manifest_file.name).write_text(json.dumps(_sanitize(manifest), indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
