"""Write ``fungal_a_domain_substrates.tsv`` and its record (card T469 part 2, board decision 56 Q7 and the board review of 2026-11-04).

The table is the per-domain substrate reference behind ``implausible_for_taxon`` (``funsuite_bgc_np.substrate_selection``): for every
substrate name that MIBiG 5.0rc1 (a pre-release) records for an adenylation domain (``biosynthesis.modules[].a_domain.substrates``) of
an ACTIVE entry (a retired or pending entry never decides anything: decision 68, D-C3), how many entries and domains name it, in
entries whose taxon has Fungi in its lineage in the pinned NCBI Taxonomy (``fungal``) and in the others (``other``). A maintainer
script: it reads the tables ``funsuite setup --tools curated_bgc`` installed (``FUNSUITE_CURATED_BGC_DIR``, default
``third_party/curated_bgc``) and needs no network; nothing at run time runs it. The table is committed, not read from the installation
at run time, because ``curated_bgc``'s pre-flight also asks for the KnownClusterBlast 5.0 build, ``refhits`` and the NCBI Taxonomy: a
review marker does not justify those requirements on every Chemical Structure run (card T469). The record pins the table's sha256,
the installed table it was made from and MIBiG's release. Run from the repository root::

    python src/funsuite_bgc_np/resources/chemical_structure/build_fungal_a_domain_substrates.py

``--check`` compares what the installation gives today with the committed files and writes nothing (exit 1 on a difference).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from funsuite_bgc_np import substrate_selection as sel
from funsuite_bgc_np.curated_bgc import (
    MANIFEST_FILE,
    MIBIG_ENTRIES_FILE,
    MibigEntry,
    a_domain_substrates,
    curated_bgc_root,
    iter_mibig_entries,
)

BUILDER_VERSION = "1"
OUTPUT_DIRECTORY = Path(__file__).resolve().parent

RULE = (
    "One row per substrate name MIBiG 5.0rc1 records for an adenylation domain (biosynthesis.modules[].a_domain.substrates) of an ACTIVE "
    "entry whose taxon was resolved in the pinned NCBI Taxonomy, as MIBiG writes the name (stripped of surrounding blanks), split by "
    "taxon_group: fungal when Fungi (taxid 4751) is in the lineage of the entry's taxon, else other. entries = distinct entries, "
    "domains = A-domain records (one domain may name several substrates). Retired and pending entries are counted in the record "
    "(left_out) and not in the table. The names are MIBiG's own words and are compared by spelling at run time "
    "(substrate_selection.substrate_key): no synonym is added here."
)


def build(entries: Iterable[MibigEntry]) -> tuple[list[dict[str, str]], dict[str, Any]]:
    """``(rows, counts)`` of ``entries``: the table's rows in file order and the numbers the record keeps (pure)."""
    names: dict[tuple[str, str], dict[str, Any]] = {}
    entries_with: dict[str, set[str]] = {group: set() for group in sel.FUNGAL_SUBSTRATE_GROUPS}
    domains = dict.fromkeys(sel.FUNGAL_SUBSTRATE_GROUPS, 0)
    left_out: dict[str, dict[str, int]] = {}
    unresolved: set[str] = set()
    unnamed = 0
    for entry in entries:
        found = a_domain_substrates(entry.biosynthesis)
        if not found:
            continue
        group = sel.GROUP_FUNGAL if entry.fungal else sel.GROUP_OTHER
        if not entry.donor:
            bucket = left_out.setdefault(entry.status, {"entries_fungal": 0, "entries_other": 0, "domains": 0})
            bucket[f"entries_{group}"] += 1
            bucket["domains"] += len(found)
            continue
        if entry.taxon.taxid_current is None:
            unresolved.add(entry.accession)  # a taxon the pinned Taxonomy cannot place is neither fungal nor non-fungal
            continue
        counted = False
        for substrate in found:
            name = substrate.name.strip()
            if not name:
                unnamed += 1
                continue
            if "\t" in name or "\n" in name:
                raise ValueError(f"{entry.accession}: the substrate name {name!r} holds a tab or a line break")
            row = names.setdefault((group, name), {"entries": set(), "domains": 0})
            row["entries"].add(entry.accession)
            row["domains"] += 1
            domains[group] += 1
            counted = True
        if counted:
            entries_with[group].add(entry.accession)
    order = {group: index for index, group in enumerate(sel.FUNGAL_SUBSTRATE_GROUPS)}
    rows = [
        {
            "substrate": name,
            "taxon_group": group,
            "entries": str(len(row["entries"])),
            "domains": str(row["domains"]),
            "accessions": ",".join(sorted(row["entries"])) if group == sel.GROUP_FUNGAL else "-",
        }
        for (group, name), row in sorted(names.items(), key=lambda item: (order[item[0][0]], item[0][1].casefold(), item[0][1]))
    ]
    counts = {
        "active_entries_with_substrates": {group: len(entries_with[group]) for group in sel.FUNGAL_SUBSTRATE_GROUPS},
        "domains": domains,
        "substrate_names": {group: sum(1 for key in names if key[0] == group) for group in sel.FUNGAL_SUBSTRATE_GROUPS},
        "left_out": {status: left_out[status] for status in sorted(left_out)},
        "unresolved_taxon_entries": sorted(unresolved),
        "unnamed_substrates": unnamed,
    }
    return rows, counts


def table_text(rows: Iterable[dict[str, str]]) -> str:
    """The table as the file holds it: a header and one tab-separated line per row, ``\\n`` line ends, no trailing blank."""
    lines = ["\t".join(sel.FUNGAL_SUBSTRATE_COLUMNS)]
    lines += ["\t".join(row[column] for column in sel.FUNGAL_SUBSTRATE_COLUMNS) for row in rows]
    return "\n".join(lines) + "\n"


def record_text(table: bytes, counts: dict[str, Any], manifest: dict[str, Any], installed_sha256: str) -> str:
    """The record as the file holds it (sorted keys, two-space indent): the table's sha256, the installed table it was made from and
    MIBiG's release, as ``funsuite setup --tools curated_bgc`` recorded them."""
    mibig = (manifest.get("sources") or {}).get("mibig") or {}
    archive = mibig.get("file") or {}
    record = {
        "format": sel.FUNGAL_SUBSTRATE_FORMAT,
        "builder_version": BUILDER_VERSION,
        "method": "funsuite-heuristic:substrate-selection",
        "table": sel.FUNGAL_SUBSTRATE_TABLE,
        "table_sha256": hashlib.sha256(table).hexdigest(),
        "columns": list(sel.FUNGAL_SUBSTRATE_COLUMNS),
        "source": {
            "database": "MIBiG",
            "release": mibig.get("release"),
            "archive": archive.get("name"),
            "archive_sha256": archive.get("sha256"),
            "installed_table": MIBIG_ENTRIES_FILE,
            "installed_table_sha256": installed_sha256,
            "curated_bgc_builder_version": manifest.get("builder_version"),
            "curated_bgc_schema_version": manifest.get("schema_version"),
            "licence": mibig.get("licence"),
        },
        "rule": RULE,
        "counts": counts,
    }
    return json.dumps(record, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def installed_manifest(root: Path) -> tuple[dict[str, Any], str]:
    """``(manifest, sha256 of the entries table)`` of the installation in ``root``, refusing an entries table that is not the one the
    manifest recorded (a half-installed or edited tree)."""
    manifest_file = root / MANIFEST_FILE
    if not manifest_file.is_file():
        raise SystemExit(f"{manifest_file} is missing: run 'funsuite setup --tools curated_bgc' (or set FUNSUITE_CURATED_BGC_DIR)")
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    if manifest.get("tool") != "curated_bgc":
        raise SystemExit(f"{manifest_file} is not the manifest of the curated_bgc tables")
    digest = hashlib.sha256((root / MIBIG_ENTRIES_FILE).read_bytes()).hexdigest()
    recorded = ((manifest.get("outputs") or {}).get(MIBIG_ENTRIES_FILE) or {}).get("sha256")
    if digest != recorded:
        raise SystemExit(f"{root / MIBIG_ENTRIES_FILE} (sha256 {digest}) is not the table its manifest recorded ({recorded})")
    return manifest, digest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--curated-bgc-dir", type=Path, default=None, help="the installed curated_bgc tables (default: FUNSUITE_CURATED_BGC_DIR, else third_party/curated_bgc)")
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIRECTORY, help=f"where the table and its record are (default {OUTPUT_DIRECTORY})")
    parser.add_argument("--check", action="store_true", help="compare with the committed files and write nothing")
    args = parser.parse_args(argv)
    root = args.curated_bgc_dir or curated_bgc_root()
    manifest, installed_sha256 = installed_manifest(root)
    rows, counts = build(iter_mibig_entries(root))
    table = table_text(rows).encode("utf-8")
    record = record_text(table, counts, manifest, installed_sha256)
    print(
        f"{len(rows)} rows from {counts['active_entries_with_substrates']['fungal']} fungal and {counts['active_entries_with_substrates']['other']} other active entries "
        f"({counts['domains']['fungal']} and {counts['domains']['other']} A-domain records); left out: {json.dumps(counts['left_out'], sort_keys=True)}"
    )
    table_path = args.output_dir / sel.FUNGAL_SUBSTRATE_TABLE
    record_path = args.output_dir / sel.FUNGAL_SUBSTRATE_RECORD
    if args.check:
        differs = [
            path.name
            for path, content in ((table_path, table), (record_path, record.encode("utf-8")))
            if not path.is_file() or path.read_bytes() != content
        ]
        if differs:
            print(f"{', '.join(differs)} differ from what the installed tables give today", file=sys.stderr)
            return 1
        print("the committed files are what the installed tables give today")
        return 0
    table_path.write_bytes(table)
    record_path.write_text(record, encoding="utf-8")
    print(f"wrote {table_path} and {record_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
