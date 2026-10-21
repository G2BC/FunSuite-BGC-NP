"""Trim a real BGC Mining consolidated report to the fixture of ``context_ingest`` (T269; README beside this file).

Usage (from the repository root, with the funsuite package importable)::

    python tests/fixtures/annotation/context_ingest/trim_consolidated_report.py \
        <results>/<sample> tests/fixtures/annotation/context_ingest BGC_ID [BGC_ID ...]

It reads ``<results>/<sample>/consolidated/fungi_bgc_consolidated.json`` and the GenBank written beside it, and writes:

* ``fungi_bgc_consolidated.json``: the report with only the BGCs named, every value as consolidation wrote it except
  what the trim drops: each gene's ``domains`` (no reader of this fixture uses them), each tool prediction's
  ``metadata.mibig_hits`` past the first two, the BiG-SCAPE edges that touch no kept BGC; ``total_consolidated_bgcs``,
  ``tier_summary`` and ``class_summary`` are counted again on the kept BGCs, and an absolute path inside the results
  tree becomes a path relative to it (``metadata.bigscape.output_dir``, ``metadata.corefinder.output_dir``), one in
  another results tree ``<results>/<sample>/...`` (SMIPS's ``metadata.interproscan.run``) and any other
  ``<path>/<its last part>``, so the fixture names no directory of the host that made it;
* ``proteins.fasta``: the ``/translation`` of every gene of the kept BGCs, by locus tag, from that GenBank.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from Bio import SeqIO

MIBIG_HITS_KEPT = 2


def _relative(value: Any, root: str) -> Any:
    """``value`` with every absolute path made host-free (recursively): relative to ``root`` when inside it,
    ``<results>/...`` when inside another results tree, else ``<path>/<its last part>``."""
    if isinstance(value, str) and value.startswith("/") and " " not in value:
        if value.startswith(root):
            return value[len(root) :].lstrip("/") or "."
        if "/results/" in value:
            return "<results>/" + value.split("/results/", 1)[1]
        return "<path>/" + value.rstrip("/").rsplit("/", 1)[-1]
    if isinstance(value, dict):
        return {key: _relative(item, root) for key, item in value.items()}
    if isinstance(value, list):
        return [_relative(item, root) for item in value]
    return value


def trim(sample_dir: Path, out_dir: Path, keep: list[str]) -> None:
    report_path = sample_dir / "consolidated" / "fungi_bgc_consolidated.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    by_id = {bgc["consolidated_id"]: bgc for bgc in report["bgcs"]}
    missing = [bgc_id for bgc_id in keep if bgc_id not in by_id]
    if missing:
        raise SystemExit(f"not in the report: {', '.join(missing)}")
    bgcs = [by_id[bgc_id] for bgc_id in keep]
    for bgc in bgcs:
        for gene in bgc.get("genes") or []:
            gene.pop("domains", None)
        for prediction in bgc.get("tool_predictions") or []:
            hits = (prediction.get("metadata") or {}).get("mibig_hits")
            if isinstance(hits, list):
                prediction["metadata"]["mibig_hits"] = hits[:MIBIG_HITS_KEPT]
    report["bgcs"] = bgcs
    report["total_consolidated_bgcs"] = len(bgcs)
    report["tier_summary"] = {tier: sum(1 for b in bgcs if b["consensus_tier"] == tier) for tier in ("High", "Medium", "Low")}
    classes: dict[str, int] = {}
    for bgc in bgcs:
        classes[bgc["consensus_class"]] = classes.get(bgc["consensus_class"], 0) + 1
    report["class_summary"] = classes
    bigscape = (report.get("metadata") or {}).get("bigscape")
    if isinstance(bigscape, dict) and isinstance(bigscape.get("edges"), list):
        bigscape["edges"] = [
            edge for edge in bigscape["edges"] if edge.get("source_bgc") in keep or edge.get("target_bgc") in keep
        ]
    report = _relative(report, str(sample_dir.resolve()))
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "fungi_bgc_consolidated.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")

    wanted = {gene["locus_tag"] for bgc in bgcs for gene in bgc.get("genes") or []}
    translations: dict[str, str] = {}
    for record in SeqIO.parse(str(report_path.with_suffix(".gbk")), "genbank"):
        for feature in record.features:
            tag = (feature.qualifiers.get("locus_tag") or [None])[0]
            if feature.type == "CDS" and tag in wanted and tag not in translations and feature.qualifiers.get("translation"):
                translations[tag] = feature.qualifiers["translation"][0]
    lacking = sorted(wanted - set(translations))
    if lacking:
        raise SystemExit(f"no /translation in the GenBank for: {', '.join(lacking)}")
    with open(out_dir / "proteins.fasta", "w", encoding="utf-8") as handle:
        for tag in sorted(translations):
            handle.write(f">{tag}\n{translations[tag]}\n")
    print(f"kept {len(bgcs)} BGC(s), {len(wanted)} gene(s), {len(report.get('starfish_captains') or [])} captain(s)")


if __name__ == "__main__":
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    trim(Path(sys.argv[1]).resolve(), Path(sys.argv[2]), sys.argv[3:])
