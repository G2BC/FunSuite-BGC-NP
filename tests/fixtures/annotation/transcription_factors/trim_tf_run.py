"""Trim a genome-wide InterProScan 6 run to the fixture of the transcription-factor annotator (T276).

Usage (from the repository root, with the funsuite package importable)::

    python tests/fixtures/annotation/transcription_factors/trim_tf_run.py <results>/<sample> \
        tests/fixtures/annotation/transcription_factors [<known-regulator DIAMOND table>]

``<results>/<sample>/interproscan/`` holds the run ``funsuite interproscan`` wrote (``interproscan.json``,
``interproscan.tsv``, ``proteins.fasta``, ``<sample>_interproscan_run.json``). The fixture keeps the proteins of
:data:`KEEP` and, of every kept result, the matches the annotator reads: a signature or InterPro entry of the PI's list
(``match_accessions``), a fungal-specific transcription-factor domain, a coiled coil (COILS) and a transposable-element
Pfam family; the GO and pathway cross-references of a kept match are dropped (the annotator reads none). Every value kept
is InterProScan's or the record's. What changes: the record's ``proteome`` and ``results`` describe the trimmed files
(recomputed with the product's own ``interproscan.tsv_summary``) and every absolute path of the record becomes
``<path>/<its last part>``. The optional DIAMOND table (``raw/transcription_factors/<chunk>/diamond_known_regulators.tsv``
of a real ``funsuite bgc-annotate`` run) is cut to the kept proteins. The same input gives the same bytes. README.md
says why each protein is kept.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

from funsuite_bgc_np.annotation_contract import sequence_key
from funsuite_bgc_np.bgc_annotate.tf import COILS_LIBRARY, FUNGAL_SPECIFIC_DOMAINS, load_te_domains, load_tf_list
from funsuite_bgc_np.interproscan import RUN_JSON, RUN_MANIFEST_SUFFIX, RUN_PROTEOME, RUN_TSV, tsv_summary

#: Twelve proteins of A. fumigatus Af293 chromosome 6 (README.md says what each one shows).
KEEP = (
    "AFUA_6G00400",
    "AFUA_6G02690",
    "AFUA_6G03430",
    "AFUA_6G05070",
    "AFUA_6G07230",
    "AFUA_6G07800",
    "AFUA_6G08450",
    "AFUA_6G09530",
    "AFUA_6G09630",
    "AFUA_6G09940",
    "AFUA_6G12150",
    "AFUA_6G12522",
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


def _wanted(match: dict) -> bool:
    signature = match.get("signature") or {}
    accession = signature.get("accession")
    entry = (signature.get("entry") or {}).get("accession")
    library = (signature.get("signatureLibraryRelease") or {}).get("library") or ""
    listed = {accession for item in load_tf_list() for accession in item.match_accessions}
    return bool(
        {accession, entry} & listed
        or accession in FUNGAL_SPECIFIC_DOMAINS
        or entry in FUNGAL_SPECIFIC_DOMAINS.values()
        or library.upper() == COILS_LIBRARY
        or (library.casefold() == "pfam" and accession in load_te_domains())
    )


def _strip(value):
    if isinstance(value, dict):
        return {key: _strip(item) for key, item in value.items() if key not in DROPPED_KEYS}
    if isinstance(value, list):
        return [_strip(item) for item in value]
    return value


def main(sample_dir: Path, out: Path, diamond: Path | None = None) -> None:
    run = sample_dir / "interproscan"
    target = out / "interproscan"
    target.mkdir(parents=True, exist_ok=True)

    data = json.loads((run / RUN_JSON).read_text(encoding="utf-8"))
    kept, keys = [], set()
    for result in data["results"]:
        if not {x["id"] for x in result["xref"]} & set(KEEP):
            continue
        result = dict(result)
        result["matches"] = [_strip(m) for m in result["matches"] if _wanted(m)]
        kept.append(result)
        keys.add(sequence_key(result["sequence"]))
    trimmed = {key: value for key, value in data.items() if key != "results"} | {"results": kept}
    (target / RUN_JSON).write_text(json.dumps(trimmed, indent=1) + "\n", encoding="utf-8")

    # The TSV names an analysis its own way (``ProSiteProfiles``): its rows are kept by protein and signature accession.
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

    if diamond is not None:
        rows = [line for line in diamond.read_text(encoding="utf-8").splitlines(keepends=True) if line.split("\t")[0] in keys]
        (out / "diamond_known_regulators.tsv").write_text("".join(rows), encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]) if len(sys.argv) > 3 else None)
