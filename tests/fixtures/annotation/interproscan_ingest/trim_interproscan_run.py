"""Trim a genome-wide InterProScan 6 run and its SMIPS output to the fixture of the InterProScan ingest (T268).

Usage (from the repository root, with the funsuite package importable)::

    python trim_interproscan_run.py <results>/<sample> tests/fixtures/annotation/interproscan_ingest

``<results>/<sample>`` holds ``interproscan/`` (the run ``funsuite interproscan`` wrote: ``interproscan.json``,
``interproscan.tsv``, ``proteins.fasta``, ``<sample>_interproscan_run.json``) and ``smips/`` (``funsuite smips
--interproscan-run``). The fixture keeps the five proteins of :data:`KEEP` and, of every kept result, every match but
those of :data:`DROPPED_LIBRARIES`; every value kept is InterProScan's, SMIPS's or the record's. What changes: the
record's ``proteome`` and ``results`` describe the trimmed files (recomputed with the product's own functions), SMIPS's
manifest names the trimmed TSV's sha256 and counts the kept anchor, and every absolute path of both records becomes
``<path>/<its last part>``. The same input gives the same bytes. README.md says why each part is kept or dropped.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

from funsuite_bgc_np.interproscan import RUN_JSON, RUN_MANIFEST_SUFFIX, RUN_PROTEOME, RUN_TSV, tsv_summary

#: The five proteins: the SMIPS NRPS anchor, a secreted protein with the localization members' matches, a protein with
#: discontinuous domains, sites, NCBIfam and pathways, one with coiled coils, disorder and SFLD, one with no match.
KEEP = ("AFUA_6G09530", "AFUA_6G09540", "AFUA_6G09600", "AFUA_6G09610", "AFUA_6G09770")
#: Not redistributed in this repository: PROSITE (CC BY-NC-ND 4.0) and SMART (academic use only) match rows (T121,
#: board decision 20), and the predictions of the user's licensed SignalP 6 copy (board decision 40).
DROPPED_LIBRARIES = ("PROSITE patterns", "PROSITE profiles", "SMART", "SignalP")
#: An absolute path of the host that ran the tools (in the two records), replaced by ``<path>/<its last part>``.
ABSOLUTE_PATH = re.compile(r"(?<![\w<>.:/])/(?:[^/\s\"',:]+/)+([^/\s\"',:]*)")
SMIPS_GENES_TABLE = "proteins.fasta.tsv.anchor_genes.csv"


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


def _write_fasta(records: list[tuple[str, str]], path: Path) -> None:
    path.write_text("".join(f">{name}\n{sequence}\n" for name, sequence in records), encoding="utf-8")


def main(sample_dir: Path, out: Path) -> None:
    run, smips = sample_dir / "interproscan", sample_dir / "smips"
    (out / "interproscan").mkdir(parents=True, exist_ok=True)
    (out / "smips").mkdir(parents=True, exist_ok=True)

    data = json.loads((run / RUN_JSON).read_text(encoding="utf-8"))
    kept = []
    for result in data["results"]:
        if not {x["id"] for x in result["xref"]} & set(KEEP):
            continue
        result = dict(result)
        result["matches"] = [
            m for m in result["matches"] if m["signature"]["signatureLibraryRelease"]["library"] not in DROPPED_LIBRARIES
        ]
        kept.append(result)
    trimmed = {key: value for key, value in data.items() if key != "results"} | {"results": kept}
    (out / "interproscan" / RUN_JSON).write_text(json.dumps(trimmed, indent=1) + "\n", encoding="utf-8")

    lines = [
        line
        for line in (run / RUN_TSV).read_text(encoding="utf-8").splitlines(keepends=True)
        if line.split("\t")[0] in KEEP and line.split("\t")[3] not in DROPPED_LIBRARIES
    ]
    tsv = out / "interproscan" / RUN_TSV
    tsv.write_text("".join(lines), encoding="utf-8")

    proteins = [record for record in _fasta(run / RUN_PROTEOME) if record[0] in KEEP]
    _write_fasta(proteins, out / "interproscan" / RUN_PROTEOME)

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
        "json_bytes": (out / "interproscan" / RUN_JSON).stat().st_size,
        **tsv_summary(tsv),
        "tasks_by_label": tasks,
    }
    (out / "interproscan" / manifest_file.name).write_text(json.dumps(_sanitize(manifest), indent=2) + "\n", encoding="utf-8")

    table = (smips / SMIPS_GENES_TABLE).read_text(encoding="utf-8").splitlines(keepends=True)
    kept_rows = [line for line in table if line.startswith("#") or line.split("\t")[0] in KEEP]
    (out / "smips" / SMIPS_GENES_TABLE).write_text("".join(kept_rows), encoding="utf-8")
    _write_fasta([record for record in _fasta(smips / "proteins.fasta") if record[0] in KEEP], out / "smips" / "proteins.fasta")
    smips_manifest_file = next(smips.glob("*_smips_runs.json"))
    smips_manifest = json.loads(smips_manifest_file.read_text(encoding="utf-8"))
    anchors = [line.split("\t") for line in kept_rows if not line.startswith("#")]
    smips_manifest["parameters"]["interproscan"]["tsv_sha256"] = manifest["results"]["tsv_sha256"]
    smips_manifest["results"]["anchor_genes"] = len(anchors)
    smips_manifest["results"]["anchor_types"] = {kind: sum(1 for a in anchors if a[1] == kind) for kind in sorted({a[1] for a in anchors})}
    smips_manifest["results"]["cassis_anchors"] = len(anchors)
    (out / "smips" / smips_manifest_file.name).write_text(
        json.dumps(_sanitize(smips_manifest), indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
