"""Write ``antismash_substrate_names.tsv`` and its record (card T733, split from T469 part 2).

antiSMASH's NRPSPredictor writes a substrate as its own short code (``4clBza``); MIBiG writes the full name (``4-chlorobenzoic acid``), and no
spelling key unified the two, so ``implausible_for_taxon`` (``funsuite_bgc_np.substrate_selection``) was silent for 251 of the 282 substrates
antiSMASH 8.0.4 can call. antiSMASH's own ``antismash/modules/nrps_pks/name_mappings.py`` holds the pairs: 282
``SubstrateName(long, short, norine)`` entries. This maintainer script copies them, unchanged and in antiSMASH's order, into a small table
committed with the package:

* the file is read with ``ast`` and **never imported** (the root environment cannot import antiSMASH, and a read of the source cannot run anything
  in it): the list ``KNOWN_SUBSTRATES`` must be literally ``SubstrateName("...", "...", "...")`` calls, else the script stops;
* the record pins the table's sha256 (the runtime refuses another table), antiSMASH's version, the source file's sha256 and the counts: 282 short
  codes, the NORINE abbreviations that name one substrate (aliases) and those that name several (ambiguous, left out, never guessed);
* two different long names that share one short code, or a short code that is another substrate's long name, stop the script
  (``substrate_selection.antismash_alias_table``).

The pairs are antiSMASH's own (AGPL-3.0-or-later, the file's header, the licence of this package). The aliases are applied when a reference is read
(``substrate_key``), so ``fungal_a_domain_substrates.tsv`` does not change. A maintainer script: it reads the installed antiSMASH and needs no
network; nothing at run time runs it. Run from the repository root::

    python src/funsuite_bgc_np/resources/chemical_structure/build_antismash_substrate_names.py

``--antismash-env`` is the prefix of the ``funsuite-antismash`` environment (default ``FUNSUITE_ANTISMASH_ENV``). ``--check`` compares what the installation
gives today with the committed files and writes nothing (exit 1 on a difference).
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import sys
from pathlib import Path

from funsuite_bgc_np import substrate_selection as sel

BUILDER_VERSION = "1"
OUTPUT_DIRECTORY = Path(__file__).resolve().parent
NAME_MAPPINGS = "antismash/modules/nrps_pks/name_mappings.py"
LIST_NAME = "KNOWN_SUBSTRATES"
CLASS_NAME = "SubstrateName"

RULE = (
    "One row per SubstrateName(long, short, norine) of antiSMASH's KNOWN_SUBSTRATES, as antiSMASH writes it, in its order. At run time the case-folded short "
    "code of a row, and its NORINE abbreviation when that names one substrate only (not X, not shared with another substrate, not also a short code or a long "
    "name), are aliases of its long name: substrate_key gives a spelling RAIChU does not name the key of the long name. No pair is added, no spelling is "
    "guessed, and a NORINE abbreviation several substrates share is left out."
)


def read_substrate_names(source: str) -> list[tuple[str, str, str]]:
    """The ``(long, short, norine)`` triples of ``KNOWN_SUBSTRATES`` in the source text of antiSMASH's ``name_mappings.py``, in file order (pure: ``ast.parse``,
    nothing is imported or run). Any other form than a list of ``SubstrateName("..", "..", "..")`` calls is a ``ValueError``."""
    tree = ast.parse(source)
    found: list[ast.expr] = []
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == LIST_NAME and node.value is not None:
            found.append(node.value)
        elif isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == LIST_NAME for target in node.targets):
            found.append(node.value)
    if len(found) != 1 or not isinstance(found[0], ast.List):
        raise ValueError(f"{LIST_NAME} is not assigned exactly once, as a list literal")
    triples: list[tuple[str, str, str]] = []
    for element in found[0].elts:
        if not (isinstance(element, ast.Call) and isinstance(element.func, ast.Name) and element.func.id == CLASS_NAME and not element.keywords and len(element.args) == 3):
            raise ValueError(f"{LIST_NAME} holds an element that is not {CLASS_NAME}(long, short, norine) (line {getattr(element, 'lineno', '?')})")
        values = [arg.value for arg in element.args if isinstance(arg, ast.Constant) and isinstance(arg.value, str)]
        if len(values) != 3:
            raise ValueError(f"{CLASS_NAME} at line {element.lineno} has an argument that is not a string literal")
        for value in values:
            if "\t" in value or "\n" in value:
                raise ValueError(f"{CLASS_NAME} at line {element.lineno}: {value!r} holds a tab or a line break")
        triples.append((values[0], values[1], values[2]))
    if not triples:
        raise ValueError(f"{LIST_NAME} is empty")
    return triples


def table_text(triples: list[tuple[str, str, str]]) -> str:
    """The table as the file holds it: a header and one tab-separated line per substrate, ``\\n`` line ends, no trailing blank."""
    return "\n".join(["\t".join(sel.ANTISMASH_NAMES_COLUMNS), *("\t".join(triple) for triple in triples)]) + "\n"


def record_text(table: bytes, triples: list[tuple[str, str, str]], source: bytes, antismash_version: str) -> str:
    """The record as the file holds it (sorted keys, two-space indent). Raises ``ValueError`` for a pair set the alias rule refuses."""
    rows = [dict(zip(sel.ANTISMASH_NAMES_COLUMNS, triple, strict=True)) for triple in triples]
    _aliases, details = sel.antismash_alias_table(rows)
    record = {
        "format": sel.ANTISMASH_NAMES_FORMAT,
        "builder_version": BUILDER_VERSION,
        "method": "funsuite-heuristic:substrate-selection",
        "table": sel.ANTISMASH_NAMES_TABLE,
        "table_sha256": hashlib.sha256(table).hexdigest(),
        "columns": list(sel.ANTISMASH_NAMES_COLUMNS),
        "source": {
            "tool": "antiSMASH",
            "version": antismash_version,
            "file": NAME_MAPPINGS,
            "file_sha256": hashlib.sha256(source).hexdigest(),
            "read_with": "ast.parse of the source text; the module is never imported",
            "licence": "AGPL-3.0-or-later (the header of the file)",
        },
        "rule": RULE,
        "counts": {"substrates": len(rows), **details},
    }
    return json.dumps(record, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def locate(prefix: Path) -> tuple[Path, str]:
    """``(name_mappings.py, antiSMASH's version)`` in the environment ``prefix`` (the version is that of its ``antismash-<version>.dist-info``)."""
    matches = sorted({path.resolve() for path in prefix.glob(f"lib/python3*/site-packages/{NAME_MAPPINGS}")})  # lib/python3.1 is a link to lib/python3.11
    if len(matches) != 1:
        raise SystemExit(f"{prefix}: expected one lib/python3*/site-packages/{NAME_MAPPINGS}, found {len(matches)}")
    site_packages = matches[0].parents[3]
    versions = sorted(
        match.group(1)
        for path in site_packages.glob("antismash-*.dist-info")
        if (match := re.fullmatch(r"antismash-(.+)\.dist-info", path.name))
    )
    if len(versions) != 1:
        raise SystemExit(f"{site_packages}: expected one antismash-<version>.dist-info, found {versions}")
    return matches[0], versions[0]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--antismash-env", type=Path, default=None, help="the prefix of the funsuite-antismash environment (default: FUNSUITE_ANTISMASH_ENV)")
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIRECTORY, help=f"where the table and its record are (default {OUTPUT_DIRECTORY})")
    parser.add_argument("--check", action="store_true", help="compare with the committed files and write nothing")
    args = parser.parse_args(argv)
    prefix = args.antismash_env or (Path(os.environ["FUNSUITE_ANTISMASH_ENV"]) if os.environ.get("FUNSUITE_ANTISMASH_ENV") else None)
    if prefix is None:
        raise SystemExit("give --antismash-env, or set FUNSUITE_ANTISMASH_ENV to the funsuite-antismash environment")
    path, version = locate(prefix.expanduser().resolve())
    source = path.read_bytes()
    triples = read_substrate_names(source.decode("utf-8"))
    table = table_text(triples).encode("utf-8")
    record = record_text(table, triples, source, version)
    counts = json.loads(record)["counts"]
    print(
        f"antiSMASH {version}: {counts['substrates']} substrates, {counts['short_codes']} short codes, {counts['norine_aliases']} unambiguous NORINE abbreviations, "
        f"{len(counts['norine_ambiguous'])} ambiguous and {len(counts['norine_shadowed'])} shadowed left out"
    )
    table_path = args.output_dir / sel.ANTISMASH_NAMES_TABLE
    record_path = args.output_dir / sel.ANTISMASH_NAMES_RECORD
    if args.check:
        differs = [
            file.name
            for file, content in ((table_path, table), (record_path, record.encode("utf-8")))
            if not file.is_file() or file.read_bytes() != content
        ]
        if differs:
            print(f"{', '.join(differs)} differ from what the installed antiSMASH gives today", file=sys.stderr)
            return 1
        print("the committed files are what the installed antiSMASH gives today")
        return 0
    table_path.write_bytes(table)
    record_path.write_text(record, encoding="utf-8")
    print(f"wrote {table_path} and {record_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
