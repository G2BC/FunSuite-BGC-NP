"""Trim the InterProScan 6 run of the BGC proteins to the fixture of the catalytic-integrity annotator (T277).

Usage (from the repository root, with the funsuite package importable)::

    python tests/fixtures/annotation/catalytic_integrity/trim_catalytic_run.py <results>/<sample> \
        tests/fixtures/annotation/catalytic_integrity

``<results>/<sample>/bgc_annotate/interproscan/`` holds the run ``interproscan_ingest`` assembled (decision 41, T316:
``interproscan.json``, ``interproscan.tsv``, ``proteins.fasta``, ``<sample>_interproscan_run.json``). The fixture keeps
the proteins of :data:`KEEP` and, of every kept result, the matches the annotator reads: a Pfam match of a model of the
rules (``resources/catalytic_rules.yaml``) and a match of PIRSR, CDD or SFLD that annotates sites; the GO and pathway
cross-references of a kept match are dropped (the annotator reads none). Every value kept is InterProScan's or the
record's. What changes: the record's ``proteome`` and ``results`` describe the trimmed files (recomputed with the
product's own ``interproscan.tsv_summary``) and every absolute path of the record becomes ``<path>/<its last part>``. The
same input gives the same bytes. README.md says why each protein is kept.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

from funsuite_bgc_np.bgc_annotate.catalytic import SITE_MEMBERS
from funsuite_bgc_np.catalytic_rules import load_rules
from funsuite_bgc_np.interproscan import RUN_JSON, RUN_MANIFEST_SUFFIX, RUN_PROTEOME, RUN_TSV, tsv_summary

#: Nineteen proteins of the consolidated BGCs of A. fumigatus Af293 chromosome 6 (README.md says what each one shows;
#: T334 added AFUA_6G00310, AFUA_6G03375 and AFUA_6G09680, the domains of its three new rules; T365 AFUA_6G08560 and
#: AFUA_6G08610, the domains of its two).
KEEP = (
    "AFUA_6G00290",
    "AFUA_6G00310",
    "AFUA_6G00680",
    "AFUA_6G03375",
    "AFUA_6G03470",
    "AFUA_6G03490",
    "AFUA_6G03520",
    "AFUA_6G08560",
    "AFUA_6G08610",
    "AFUA_6G09520",
    "AFUA_6G09610",
    "AFUA_6G09630",
    "AFUA_6G09670",
    "AFUA_6G09680",
    "AFUA_6G09730",
    "AFUA_6G09770",
    "AFUA_6G12060",
    "AFUA_6G13790",
    "AFUA_6G13970",
)
ABSOLUTE_PATH = re.compile(r"(?<![\w<>.:/])/(?:[^/\s\"',:]+/)+([^/\s\"',:]*)")
DROPPED_KEYS = ("goXRefs", "pathwayXRefs")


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


def _wanted(match: dict, models: set[str]) -> bool:
    signature = match.get("signature") or {}
    library = str((signature.get("signatureLibraryRelease") or {}).get("library") or "")
    if library.casefold() == "pfam":
        return signature.get("accession") in models
    return library.upper() in SITE_MEMBERS and any(location.get("sites") for location in match.get("locations") or [])


def _strip(value):
    if isinstance(value, dict):
        return {key: _strip(item) for key, item in value.items() if key not in DROPPED_KEYS}
    if isinstance(value, list):
        return [_strip(item) for item in value]
    return value


def main(sample_dir: Path, out: Path) -> None:
    run = sample_dir / "bgc_annotate" / "interproscan"
    target = out / "interproscan"
    target.mkdir(parents=True, exist_ok=True)
    models = set(load_rules().by_model)

    data = json.loads((run / RUN_JSON).read_text(encoding="utf-8"))
    kept = []
    for result in data["results"]:
        if not {x["id"] for x in result["xref"]} & set(KEEP):
            continue
        result = dict(result)
        result["matches"] = [_strip(m) for m in result["matches"] if _wanted(m, models)]
        kept.append(result)
    trimmed = {key: value for key, value in data.items() if key != "results"} | {"results": kept}
    (target / RUN_JSON).write_text(json.dumps(trimmed, indent=1) + "\n", encoding="utf-8")

    wanted = {(x["id"], m["signature"]["accession"]) for r in kept for x in r["xref"] for m in r["matches"]}
    lines = [
        line
        for line in (run / RUN_TSV).read_text(encoding="utf-8").splitlines(keepends=True)
        if (line.split("\t")[0], line.split("\t")[4]) in wanted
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
