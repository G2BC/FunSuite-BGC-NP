"""Trim a real BGC Annotate tree to the fixture of the P450 annotator (T278).

Usage (from the repository root, with the funsuite package importable)::

    python tests/fixtures/annotation/p450/trim_p450_fixture.py <results>/<sample> <treegrafter-fixed run dir> \
        tests/fixtures/annotation/p450

``<results>/<sample>/bgc_annotate/`` holds the InterProScan run ``interproscan_ingest`` assembled (``interproscan/``,
decision 41) and the runner's cache of ``reference_homology``, ``eggnog_mapper``, ``localization`` and
``catalytic_integrity`` (``cache/<annotator>/chunks/*.json``: the rows of every protein, by sequence key). The fixture
keeps the proteins of :data:`KEEP`:

* ``interproscan/``: of every kept result, the Pfam matches, the matches of a signature integrated in IPR001128 and the
  PANTHER matches (GO and pathway cross-references dropped); the TSV rows of those matches; the proteins; the record with
  its ``proteome`` and ``results`` recomputed for the trimmed files (``interproscan.tsv_summary``) and its absolute paths
  cut to ``<path>/<last part>``;
* ``rows.json``: by locus tag, the rows those four annotators wrote: ``ref_hit`` rows of rank <= 3 in their database,
  ``kegg_ko`` rows, DeepTMHMM2's ``tm_topology`` rows and ``integrity_status`` rows, each unchanged;
* ``panther_treegrafter_fixed.json``: by locus tag, the PANTHER matches of a real InterProScan 6.0.3.0 run with upstream's
  own fix of ``bin/treegrafter.py`` (commit 3c7942b of pull request #360, the file ``funsuite setup`` installs since card
  T343), the only run in which TreeGrafter assigns a subfamily: PANTHER alone on the 177 BGC proteins of the tree (card
  T344), the matches of :data:`KEEP`; each match as InterProScan wrote it.

Every value kept is the tool's or the record's. The same inputs give the same bytes. README.md says why each protein is
kept.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

from funsuite_bgc_np.interproscan import RUN_JSON, RUN_MANIFEST_SUFFIX, RUN_PROTEOME, RUN_TSV, tsv_summary

#: Eight proteins of the consolidated BGCs of A. fumigatus Af293 chromosome 6: the six P450 candidates and two that are
#: not (README.md says what each one shows).
KEEP = (
    "AFUA_6G08460",
    "AFUA_6G09610",
    "AFUA_6G09630",
    "AFUA_6G09670",
    "AFUA_6G09730",
    "AFUA_6G09760",
    "AFUA_6G13940",
    "AFUA_6G13945",
)
ROW_ANNOTATORS = ("reference_homology", "eggnog_mapper", "localization", "catalytic_integrity")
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
    library = str((signature.get("signatureLibraryRelease") or {}).get("library") or "")
    entry = (signature.get("entry") or {}).get("accession")
    return library.casefold() == "pfam" or library.upper() == "PANTHER" or entry == "IPR001128"


def _strip(value):
    if isinstance(value, dict):
        return {key: _strip(item) for key, item in value.items() if key not in DROPPED_KEYS}
    if isinstance(value, list):
        return [_strip(item) for item in value]
    return value


def _kept_row(annotator: str, row: dict) -> bool:
    feature_type = row.get("feature_type")
    if annotator == "reference_homology":
        return feature_type == "ref_hit" and int((row.get("qualifiers") or {}).get("rank") or 99) <= 3
    if annotator == "eggnog_mapper":
        return feature_type == "kegg_ko"
    if annotator == "localization":
        return feature_type == "tm_topology" and row.get("tool") == "DeepTMHMM2"
    return feature_type == "integrity_status"


def main(sample_dir: Path, fixed_run: Path, out: Path) -> None:
    step = sample_dir / "bgc_annotate"
    run = step / "interproscan"
    target = out / "interproscan"
    target.mkdir(parents=True, exist_ok=True)

    data = json.loads((run / RUN_JSON).read_text(encoding="utf-8"))
    kept = []
    keys: dict[str, str] = {}
    for result in data["results"]:
        ids = {x["id"] for x in result["xref"]} & set(KEEP)
        if not ids:
            continue
        sequence = str(result["sequence"]).upper().rstrip("*")
        for name in ids:
            keys[name] = hashlib.sha256(sequence.encode()).hexdigest()
        result = dict(result)
        result["matches"] = [_strip(m) for m in result["matches"] if _wanted(m)]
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

    by_key = {key: name for name, key in keys.items()}
    rows: dict[str, dict[str, list]] = {name: {} for name in sorted(KEEP)}
    for annotator in ROW_ANNOTATORS:
        for chunk in sorted((step / "cache" / annotator / "chunks").glob("*.json")):
            stored = json.loads(chunk.read_text(encoding="utf-8"))
            for key, protein_rows in stored["rows"].items():
                if key in by_key:
                    rows[by_key[key]][annotator] = [row for row in protein_rows if _kept_row(annotator, row)]
    (out / "rows.json").write_text(json.dumps(rows, indent=1, sort_keys=True) + "\n", encoding="utf-8")

    fixed = json.loads((fixed_run / RUN_JSON).read_text(encoding="utf-8"))
    panther: dict[str, list] = {}
    for result in fixed["results"]:
        for xref in result["xref"]:
            if xref["id"] in KEEP:
                panther[xref["id"]] = [
                    _strip(m)
                    for m in result["matches"]
                    if (m.get("signature") or {}).get("signatureLibraryRelease", {}).get("library") == "PANTHER"
                ]
    (out / "panther_treegrafter_fixed.json").write_text(
        json.dumps({"interproscan-version": fixed.get("interproscan-version"), "matches": dict(sorted(panther.items()))}, indent=1)
        + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
