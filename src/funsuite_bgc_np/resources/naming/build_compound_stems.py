#!/usr/bin/env python3
"""Write ``mibig_compound_stems.yaml``: the trivial names of the compounds of the curated fungal tables (T476, widened by T512; policy P18).

A protein name that carries a compound's name ("tryprostatin B 6-hydroxylase", "gliotoxin biosynthesis protein") is specific to one
pathway: it is correct for the reference's own cluster and wrong when it is copied to another genome (the *R. edulis* audit's
failure mode, comparison row A15). P18 therefore refuses such a name unless the reference is the gene's own record (rung N3 at R0)
or a close characterised reference supports the complete EC (rung N1, scaffold rule). This script writes the list the refusal
reads. It is run by the maintainer, on the curated BGC tables that ``funsuite setup --tools curated_bgc`` installs (T596, T597); nothing
reads them at run time but this committed file.

    python src/funsuite_bgc_np/resources/naming/build_compound_stems.py [<FUNSUITE_CURATED_BGC_DIR>]

**The names** (every one read through the typed reader :mod:`funsuite_bgc_np.curated_bgc`, none typed here):

* ``compounds.tsv``: one row per distinct compound name of MIBiG 5.0rc1's fungal entries (active and retired) and of FunBGCs (T597), its
  ``name`` and its ``synonyms``;
* ``mibig_entries.jsonl``: the fungal entries of every status (active, retired, **pending**: a pending entry is no donor of a label, but its
  compound is still a compound's name), each compound's ``name`` and ``synonyms``, and the names of the products of the entry's
  ``biosynthesis.paths`` (the pathway products MIBiG's curators named, intermediates among them).

Version 1.0.0 of the list read the 828 compound names of the active fungal entries in ``mibig.refs.tsv`` (404 stems); every one of them is in these
tables, and the script says if a previous stem is lost.

**The rule** (the file records it): a compound name is a *trivial name* when, after its diacritics are folded, it is one word of at
least four letters, optionally followed by one short designator (a letter, a number, a Roman numeral) or the word "acid"; systematic
names (locants, brackets, several numbers) are left out. The stem is that first word, lower case. A short list of words that are
also ordinary biochemical vocabulary is excluded (``GENERIC``). MIBiG is CC BY 4.0 (attribution in ``NOTICE``), FunBGCs' data repository
is MIT.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Mapping
from pathlib import Path

import yaml

VERSION = "1.1.0"
#: Words that are compound names in the tables and ordinary vocabulary of protein names ("choline kinase", "biotin carboxylase",
#: "antibiotic biosynthesis monooxygenase": MIBiG's "Antibiotic C" is a designation, not a compound's name).
GENERIC = ("antibiotic", "biotin", "butyrolactone", "choline", "chromane", "compound", "isoindolinone", "naphthopyrone", "prenylhydroquinone")
_TRIVIAL = re.compile(r"^([A-Za-z]{4,})(?:[ -]?(?:[A-Za-z0-9]{1,3}|acid))?$")
OUTPUT = Path(__file__).with_name("mibig_compound_stems.yaml")
#: The curated tables the names are read from, and the label each name carries in the list's accounts.
COMPOUNDS_TABLE = "compounds.tsv"
ENTRIES_TABLE = "mibig_entries.jsonl"
SOURCE_COMPOUNDS = COMPOUNDS_TABLE
SOURCE_ENTRY_COMPOUND = f"{ENTRIES_TABLE}:compound"
SOURCE_PATH_PRODUCT = f"{ENTRIES_TABLE}:path_product"
SOURCES = (SOURCE_COMPOUNDS, SOURCE_ENTRY_COMPOUND, SOURCE_PATH_PRODUCT)


def fold(text: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch))


def names_of(compounds: Iterable, entries: Iterable) -> dict[str, set[str]]:
    """``{compound name: {source labels}}`` of the curated tables: ``compounds`` are :class:`~funsuite_bgc_np.curated_bgc.CuratedCompound` (a name and its synonyms),
    ``entries`` :class:`~funsuite_bgc_np.curated_bgc.MibigEntry` (only the fungal ones are read: their compounds with synonyms, and the products of their pathways)."""
    names: dict[str, set[str]] = defaultdict(set)
    for compound in compounds:
        for name in (compound.name, *compound.synonyms):
            if name and name.strip():
                names[name].add(SOURCE_COMPOUNDS)
    for entry in entries:
        if not entry.taxon.fungal:
            continue
        for compound in entry.compounds:
            for name in (compound.name, *compound.synonyms):
                if name and name.strip():
                    names[name].add(SOURCE_ENTRY_COMPOUND)
        for path in entry.biosynthesis.paths:
            for product in path.get("products") or ():
                name = product.get("name") if isinstance(product, Mapping) else None
                if isinstance(name, str) and name.strip():
                    names[name].add(SOURCE_PATH_PRODUCT)
    return dict(names)


def stems_of(compounds: dict[str, set[str]]) -> dict[str, list[str]]:
    stems: dict[str, set[str]] = defaultdict(set)
    for name in compounds:
        folded = fold(name).strip()
        found = _TRIVIAL.match(folded)
        if found is None or re.search(r"\d.*\d", folded):
            continue
        stem = found.group(1).lower()
        if stem not in GENERIC:
            stems[stem].add(name)
    return {stem: sorted(names) for stem, names in sorted(stems.items())}


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def accounts(names: dict[str, set[str]], stems: dict[str, list[str]]) -> dict[str, dict[str, int]]:
    """For each source: its names, the stems it gives, and the stems only it gives (what the list would lose without it)."""
    by_source = {source: stems_of({name: {source} for name, found in names.items() if source in found}) for source in SOURCES}
    out: dict[str, dict[str, int]] = {}
    for source in SOURCES:
        others = set().union(*(set(found) for other, found in by_source.items() if other != source))
        out[source] = {
            "names": sum(1 for found in names.values() if source in found),
            "stems": len(by_source[source]),
            "stems_only_here": len(set(by_source[source]) - others),
        }
    return out


def previous_stems(path: Path) -> set[str]:
    if not path.is_file():
        return set()
    return set((yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("stems") or ())


def render(names: dict[str, set[str]], root: Path, manifest: dict, release: str) -> str:
    stems = stems_of(names)
    tables = {table: {"sha256": sha256_of(root / table), "bytes": (root / table).stat().st_size} for table in (COMPOUNDS_TABLE, ENTRIES_TABLE)}
    funbgcs = (manifest.get("sources") or {}).get("funbgcs", {}).get("data_repo", {})
    database = f"MIBiG {release} and FunBGCs (the curated BGC tables of funsuite setup --tools curated_bgc, builder {manifest.get('builder_version')})"
    lines = [
        "# The trivial names of the compounds of the fungal entries of MIBiG and FunBGCs (T476, widened by T512; policy P18; docs/bgc_annotate.md section 29).",
        "# Written by src/funsuite_bgc_np/resources/naming/build_compound_stems.py from the curated BGC tables `funsuite setup --tools curated_bgc` builds",
        "# (compounds.tsv and mibig_entries.jsonl, read through funsuite_bgc_np.curated_bgc): edit the script, not this file. Reconciliation reads it to",
        "# refuse a protein name that carries a compound's name (a name specific to one pathway) unless the reference is the gene's own record or a",
        "# close characterised reference supports the complete EC. MIBiG (https://mibig.secondarymetabolites.org): CC BY 4.0, attribution in NOTICE;",
        f"# FunBGCs' data repository ({funbgcs.get('repository', 'ydmatsd/funbgcex-data')}): {funbgcs.get('licence', 'MIT')}.",
        "# curation_status: auto. The principal investigator reviews the list with the other naming tables.",
        f"version: {json.dumps(VERSION)}",
        "method: funsuite-heuristic:compound-stems",
        "curation_status: auto",
        "source:",
        f"  database: {json.dumps(database)}",
        f"  tables: {json.dumps(tables, sort_keys=True)}",
        f"  curated_bgc_builder: {json.dumps(manifest.get('builder_version'))}",
        f"  funbgcs_data_commit: {json.dumps(funbgcs.get('commit'))}",
        f"  compound_names: {len(names)}",
        f"  by_source: {json.dumps(accounts(names, stems), sort_keys=True)}",
        f"  excluded_generic: {json.dumps(list(GENERIC))}",
        "rule: >-",
        "  A compound name is a trivial name when, with its diacritics folded, it is one word of at least four letters, optionally",
        "  followed by one short designator (a letter, a number or a Roman numeral) or the word 'acid'; a systematic name (locants,",
        "  brackets, two or more numbers) is left out. The stem is that first word in lower case.",
        "stems:",
    ]
    lines.extend(f"  {stem}: {json.dumps(found, ensure_ascii=False)}" for stem, found in stems.items())
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    if len(argv) > 2 or (len(argv) == 2 and argv[1] in ("-h", "--help")):
        print(__doc__)
        return 2
    from funsuite_bgc_np.curated_bgc import curated_bgc_root, iter_mibig_entries, load_compounds, load_manifest

    root = Path(argv[1]) if len(argv) == 2 else curated_bgc_root()
    manifest = load_manifest(root)
    recorded = {name: record["sha256"] for name, record in manifest["outputs"].items()}
    for table in (COMPOUNDS_TABLE, ENTRIES_TABLE):
        if sha256_of(root / table) != recorded[table]:
            print(f"{root / table} is not the file the manifest records ({recorded[table][:12]}...): run funsuite setup --tools curated_bgc again")
            return 1
    names = names_of(load_compounds(root).values(), iter_mibig_entries(root))
    before = previous_stems(OUTPUT)
    text = render(names, root, manifest, str(manifest["sources"]["mibig"]["release"]))
    OUTPUT.write_text(text, encoding="utf-8")
    now = set(stems_of(names))
    by_source = ", ".join(f"{source} {account['names']}" for source, account in accounts(names, stems_of(names)).items())
    print(f"{len(now)} stems from {len(names)} compound names ({by_source}) -> {OUTPUT}")
    if before:
        print(f"previous list: {len(before)} stems; kept {len(before & now)}, added {len(now - before)}, lost {sorted(before - now) or 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
