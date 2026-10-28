"""Write ``ko_specificity.tsv``, the KEGG orthologs whose eggNOG-mapper transfer BGC Annotate does not trust alone (spec
``docs/bgc_annotate.md`` §6.2 P4, §18.8 and §23; card T493, board decisions 58 and 59). A maintainer script: it needs the
network, and nothing else reads what it reads. ``funsuite`` never queries KEGG: not at setup, not at run time; reconciliation
reads the committed table only.

The table follows the *R. edulis* annotation's four rules (Methods Report v2 §13). A KO carries a flag when:

* **R1**: every one of its KEGG maps that is not an overview map is a secondary-metabolite map (the maps of the categories
  "Metabolism of terpenoids and polyketides" and "Biosynthesis of other secondary metabolites" of KEGG's map hierarchy
  ``br08901``, less the maps in :data:`SHARED_MAPS`) and it has at least one;
* **R2**: it is a member of BRITE ``ko01008``, "Polyketide biosynthesis proteins" (the PKS, NRPS and PKS-NRPS hybrid
  synthases and their tailoring proteins);
* **R3**: its definition names the compound one pathway makes (``ko_specificity_patterns.yaml``: a versioned pattern list,
  *proposed*, for the principal investigator's review);
* **R4**: it belongs to at least one KEGG module and every module is a secondary-metabolite module (the module
  categories "Biosynthesis of terpenoids and polyketides" and "Biosynthesis of other secondary metabolites" of the module
  hierarchy ``ko00002``, less the classes in :data:`SHARED_MODULE_CLASSES`).

Only the KOs with at least one flag are written (a KO the table lacks has none). The script reads KEGG's REST API ("made
available only for academic use by academic users", https://www.kegg.jp/kegg/rest/) and KEGG's release notes page, once
each, sending no identifier of the person who runs it (no e-mail, a User-Agent naming the project only), with the same
helpers as ``build_primary_metabolism_kos.py`` (card T346), whose recording it keeps: every query and the sha256 of its
answer, the KEGG release and the date, in the table's header:

* ``https://rest.kegg.jp/info/kegg``: each KEGG database's entry count and last update (it states no release number);
* ``https://www.kegg.jp/kegg/docs/relnote.html``: the release (its first "Release N, Month D, YYYY" line);
* ``https://rest.kegg.jp/list/ko``: every KO and its definition;
* ``https://rest.kegg.jp/get/br:br08901``: KEGG's hierarchy of pathway maps (the category of each map);
* ``https://rest.kegg.jp/link/ko/pathway``: every map's KEGG orthologs (the ``path:map`` lines are read);
* ``https://rest.kegg.jp/get/br:ko00002``: KEGG's hierarchy of modules (the category of each module);
* ``https://rest.kegg.jp/link/module/ko``: every KO's modules;
* ``https://rest.kegg.jp/get/br:ko01008``: the members of BRITE ``ko01008``.

FLAGGED FOR THE AGPL-3.0 PUBLIC-RELEASE REVIEW (board decision 13; ``NOTICE``, ``docs/third_party_licenses.md``): the KO
identifiers, definitions and the flags KEGG's classification gives are KEGG data (Kanehisa Laboratories), committed on the
terms of card T346 (the user's decision 42, option A, for ``primary_metabolism_kos.yaml``), whose silence about
redistribution this table accepts too.

The script stops when KEGG places a map, a module or a category the curation does not, when a fact the card cites does not
hold (:data:`CITED_FLAGS`: LovB is R1, R2 and R4, the helvolic acid P450s R3, ACE1 R2), and when the same answers give other
bytes. The same answers give the same bytes. Run from the repository root::

    python src/funsuite_bgc_np/resources/kegg/build_ko_specificity.py --cache <scratch>/kegg_build_cache

``--check`` compares the answers of today with the table and writes nothing.
"""

from __future__ import annotations

import argparse
import email.utils
import hashlib
import importlib.util
import re
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).resolve().parent
OUTPUT = HERE / "ko_specificity.tsv"
PATTERNS = HERE / "ko_specificity_patterns.yaml"
PRIMARY_SCRIPT = HERE.parent / "build_primary_metabolism_kos.py"
VERSION = "1"
DECISION_CARD = "T493"
FLAGS = ("R1", "R2", "R3", "R4")
USER_AGENT = "FunSuite-BGC-NP (build_ko_specificity.py)"
BRITE_PKS = "ko01008"

#: The map categories (KEGG br08901, level B) that are overview maps (a map every metabolic map is drawn on, or a chemical
#: structure transformation map): a KO's overview maps are not counted by R1, they hold nearly every enzyme.
OVERVIEW_CATEGORIES = ("Global and overview maps", "Chemical structure transformation maps")
#: The categories of the secondary-metabolite maps.
SECONDARY_MAP_CATEGORIES = ("Metabolism of terpenoids and polyketides", "Biosynthesis of other secondary metabolites")
#: A map of those categories that fungi also use for their primary metabolism, so it is not a secondary-metabolite map.
SHARED_MAPS: dict[str, str] = {
    "00900": (
        "Terpenoid backbone biosynthesis: the mevalonate pathway makes the isoprenoid precursors of sterols, ubiquinone and "
        "dolichols as well as those of terpenoids"
    ),
}
#: The module categories (KEGG ko00002, level B) of the secondary-metabolite modules.
SECONDARY_MODULE_CATEGORIES = ("Biosynthesis of terpenoids and polyketides", "Biosynthesis of other secondary metabolites")
#: A module class (level C) of those categories that is not secondary-metabolite specific.
SHARED_MODULE_CLASSES: dict[str, str] = {
    "Terpenoid backbone biosynthesis": "the mevalonate and non-mevalonate isoprenoid precursor modules every cell with isoprenoids has",
}
#: Facts the card cites (the *R. edulis* audit's examples and spec §23): a KO and the flags it must carry in KEGG's answers.
CITED_FLAGS: dict[str, frozenset[str]] = {
    "K20981": frozenset({"R1", "R2", "R4"}),  # LovB, lovastatin nonaketide synthase
    "K15394": frozenset({"R2"}),  # ACE1, hybrid PKS-NRPS
    "K15390": frozenset({"R2"}),  # PsoA
    "K15391": frozenset({"R2"}),  # CpaA
    "K21445": frozenset({"R3"}),  # HelB1, helvolic acid biosynthesis cytochrome P450 monooxygenase
    "K22726": frozenset({"R3"}),  # HelB2
    "K22727": frozenset({"R3"}),  # HelB4
    "K22728": frozenset({"R3"}),  # HelB3
}
#: KOs the card says KEGG treats as primary metabolism (spec §23 item 10): none may be flagged.
CITED_UNFLAGGED: tuple[str, ...] = ("K00002", "K01593", "K01113", "K01915")


def _primary() -> Any:
    """The helpers of ``build_primary_metabolism_kos.py`` (cached queries, KEGG's hierarchy and release lines), loaded by path:
    the maintainer scripts sit in a data directory, not in the package."""
    spec = importlib.util.spec_from_file_location("_build_primary_metabolism_kos", PRIMARY_SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.USER_AGENT = USER_AGENT
    return module


# --------------------------------------------------------------------------- KEGG's answers, parsed


def parse_ko_list(text: str) -> dict[str, str]:
    """``list/ko`` -> ``{KO: definition}`` (``K00001<TAB>ADH; alcohol dehydrogenase [EC:1.1.1.1]``)."""
    found: dict[str, str] = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        ko, _, definition = line.partition("\t")
        if not re.fullmatch(r"K\d{5}", ko) or not definition:
            raise SystemExit(f"list/ko has a line that is no 'K#####<TAB>definition': {line[:80]!r}")
        found[ko] = definition.strip()
    if not found:
        raise SystemExit("list/ko lists no KO: read KEGG's answer again")
    return found


def parse_pathway_links(text: str) -> dict[str, set[str]]:
    """``link/ko/pathway`` -> ``{KO: {map number}}`` (the ``path:map`` lines; the ``path:ko`` lines repeat them)."""
    found: dict[str, set[str]] = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        pathway, _, ko = line.partition("\t")
        if pathway.startswith("path:map") and ko.startswith("ko:"):
            found.setdefault(ko.removeprefix("ko:"), set()).add(pathway.removeprefix("path:map"))
    if not found:
        raise SystemExit("link/ko/pathway links no KO to a map: read KEGG's answer again")
    return found


def parse_module_links(text: str) -> dict[str, set[str]]:
    """``link/module/ko`` -> ``{KO: {module id}}`` (``ko:K00844<TAB>md:M00001``)."""
    found: dict[str, set[str]] = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        ko, _, module = line.partition("\t")
        if ko.startswith("ko:") and module.startswith("md:"):
            found.setdefault(ko.removeprefix("ko:"), set()).add(module.removeprefix("md:"))
    if not found:
        raise SystemExit("link/module/ko links no KO to a module: read KEGG's answer again")
    return found


def module_hierarchy(text: str) -> dict[str, tuple[str, str]]:
    """``get/br:ko00002`` -> ``{module id: (level B, level C)}`` (the modules of the "Pathway modules" half: level D lines
    ``D      M00001  Glycolysis ... [PATH:...]``)."""
    found: dict[str, tuple[str, str]] = {}
    level_b = level_c = ""
    for line in text.splitlines():
        if line.startswith("B  "):
            level_b = line[3:].strip()
        elif line.startswith("C    "):
            level_c = line[5:].strip()
        elif line.startswith("D      M"):
            module = line[7:].split(None, 1)[0]
            found[module] = (level_b, level_c)
    if not found:
        raise SystemExit("ko00002 lists no module: read KEGG's answer again")
    return found


def brite_members(text: str) -> set[str]:
    """``get/br:ko01008`` -> the KOs listed in the hierarchy (``D      K15390  PSOA; pseurotin A synthetase``)."""
    found = set(re.findall(r"^[A-F]\s+(K\d{5})\s", text, re.M))
    if not found:
        raise SystemExit("ko01008 lists no KO: read KEGG's answer again")
    return found


def definition_body(definition: str) -> str:
    """The definition without KEGG's gene symbols: ``CYP5081A1, HELB1; helvolic acid biosynthesis ...`` -> ``helvolic acid
    biosynthesis ...`` (the symbols are comma-separated words with no space, before the first ``;``)."""
    head, sep, rest = definition.partition(";")
    if sep and head.strip() and " " not in head.replace(", ", ",").strip():
        return rest.strip()
    return definition.strip()


# --------------------------------------------------------------------------- the four flags


class Patterns:
    """``ko_specificity_patterns.yaml``: R3's template and the products it leaves out."""

    def __init__(self, text: str) -> None:
        document = yaml.safe_load(text)
        template = document["template"]
        self.version = str(document["version"])
        self.curation_status = str(document["curation_status"])
        self.template = re.compile(template["regex"])
        self.exclusions = [(re.compile(entry["regex"], re.IGNORECASE), str(entry["why"])) for entry in document["not_compound_specific"]]
        self.sha256 = hashlib.sha256(text.encode("utf-8")).hexdigest()

    def compound(self, definition: str) -> str | None:
        """The compound a definition names (R3), or ``None``: it reads "<product> biosynthesis ..." and the product is not
        one of the cells' own structures or cofactors."""
        match = self.template.match(definition_body(definition))
        if match is None:
            return None
        product = match.group("product")
        return None if any(pattern.fullmatch(product) for pattern, _ in self.exclusions) else product


def secondary_metabolite_maps(hierarchy: Mapping[str, tuple[str, str, str]]) -> tuple[set[str], set[str]]:
    """The secondary-metabolite map numbers and the overview map numbers of KEGG's map hierarchy (``map_hierarchy``)."""
    secondary = {n for n, (_a, b, _t) in hierarchy.items() if b in SECONDARY_MAP_CATEGORIES and n not in SHARED_MAPS}
    overview = {n for n, (_a, b, _t) in hierarchy.items() if b in OVERVIEW_CATEGORIES}
    return secondary, overview


def secondary_metabolite_modules(hierarchy: Mapping[str, tuple[str, str]]) -> set[str]:
    return {m for m, (b, c) in hierarchy.items() if b in SECONDARY_MODULE_CATEGORIES and c not in SHARED_MODULE_CLASSES}


def flags_of(
    ko: str,
    definition: str,
    *,
    maps: Mapping[str, set[str]],
    secondary_maps: set[str],
    overview_maps: set[str],
    modules: Mapping[str, set[str]],
    secondary_modules: set[str],
    pks_members: set[str],
    patterns: Patterns,
) -> tuple[str, ...]:
    """The flags a KO carries (``R1`` .. ``R4``, in that order)."""
    found: list[str] = []
    own_maps = maps.get(ko, set()) - overview_maps
    if own_maps and own_maps <= secondary_maps:
        found.append("R1")
    if ko in pks_members:
        found.append("R2")
    if patterns.compound(definition) is not None:
        found.append("R3")
    own_modules = modules.get(ko, set())
    if own_modules and own_modules <= secondary_modules:
        found.append("R4")
    return tuple(found)


# --------------------------------------------------------------------------- the build


def build(cache: Path) -> tuple[dict[str, Any], list[tuple[str, str, tuple[str, ...]]]]:
    """The header document and the rows (KO, definition, flags) of the table, from KEGG's answers (kept in ``cache``)."""
    base = _primary()
    patterns = Patterns(PATTERNS.read_text(encoding="utf-8"))
    queries: list[dict[str, Any]] = []
    info, info_headers = base._query(base.kegg_url("info/kegg"), cache, queries)
    notes, _ = base._query(base.RELEASE_NOTES, cache, queries)
    ko_text, _ = base._query(base.kegg_url("list/ko"), cache, queries)
    hierarchy_text, _ = base._query(base.kegg_url("get/br:br08901"), cache, queries)
    links_text, _ = base._query(base.kegg_url("link/ko/pathway"), cache, queries)
    modules_text, _ = base._query(base.kegg_url("get/br:ko00002"), cache, queries)
    module_links_text, _ = base._query(base.kegg_url("link/module/ko"), cache, queries)
    brite_text, _ = base._query(base.kegg_url(f"get/br:{BRITE_PKS}"), cache, queries)

    read_on = email.utils.parsedate_to_datetime(info_headers["date"]).date().isoformat()
    definitions = parse_ko_list(ko_text)
    hierarchy = base.map_hierarchy(hierarchy_text)
    maps = parse_pathway_links(links_text)
    secondary_maps, overview_maps = secondary_metabolite_maps(hierarchy)
    module_classes = module_hierarchy(modules_text)
    modules = parse_module_links(module_links_text)
    secondary_modules = secondary_metabolite_modules(module_classes)
    pks_members = brite_members(brite_text)

    categories = {entry[1] for entry in hierarchy.values() if entry[0] == "Metabolism"}
    missing = sorted((set(SECONDARY_MAP_CATEGORIES) | set(OVERVIEW_CATEGORIES)) - categories)
    if missing:
        raise SystemExit(f"KEGG's map hierarchy no longer has the categories {missing}")
    module_categories = {b for b, _c in module_classes.values()}
    missing = sorted(set(SECONDARY_MODULE_CATEGORIES) - module_categories)
    if missing:
        raise SystemExit(f"KEGG's module hierarchy no longer has the categories {missing}")
    shared_classes = {c for _b, c in module_classes.values()}
    missing = sorted(set(SHARED_MODULE_CLASSES) - shared_classes)
    if missing:
        raise SystemExit(f"KEGG's module hierarchy no longer has the classes {missing}")
    missing = sorted(set(SHARED_MAPS) - set(hierarchy))
    if missing:
        raise SystemExit(f"KEGG's map hierarchy no longer has the maps {missing}")
    unplaced_maps = sorted({m for found in maps.values() for m in found} - set(hierarchy))
    if unplaced_maps:
        raise SystemExit(f"KEGG links KOs to maps its hierarchy does not place: {unplaced_maps[:10]}")
    unplaced_modules = sorted({m for found in modules.values() for m in found} - set(module_classes))
    if unplaced_modules:
        raise SystemExit(f"KEGG links KOs to modules its hierarchy does not place: {unplaced_modules[:10]}")

    rows: list[tuple[str, str, tuple[str, ...]]] = []
    for ko in sorted(definitions):
        flags = flags_of(
            ko,
            definitions[ko],
            maps=maps,
            secondary_maps=secondary_maps,
            overview_maps=overview_maps,
            modules=modules,
            secondary_modules=secondary_modules,
            pks_members=pks_members,
            patterns=patterns,
        )
        if flags:
            rows.append((ko, definitions[ko], flags))
    by_ko = {ko: set(flags) for ko, _d, flags in rows}
    for ko, expected in CITED_FLAGS.items():
        if ko not in definitions:
            raise SystemExit(f"{ko} is no longer a KEGG ortholog")
        if by_ko.get(ko, set()) != expected:
            raise SystemExit(f"{ko}: the card cites the flags {sorted(expected)}, the table has {sorted(by_ko.get(ko, set()))}")
    for ko in CITED_UNFLAGGED:
        if ko in by_ko:
            raise SystemExit(f"{ko} is primary metabolism (spec §23 item 10) and carries the flags {sorted(by_ko[ko])}")

    header = {
        "version": VERSION,
        "status": "listed",
        "curation_status": "proposed",
        "decision": "board decision 58 (the annotation pack of 2026-10-28), card T493",
        "decision_card": DECISION_CARD,
        "read_on": read_on,
        "release": {"kegg": base.release_line(notes), "info_kegg": base.info_lines(info, ("pathway", "brite", "module", "ko"))},
        "queries": queries,
        "rows": "the KOs with at least one flag, in KO order (a KO the table does not list carries none)",
        "flags": {
            "R1": "every KEGG map of the KO that is not an overview map is a secondary-metabolite map, and it has one",
            "R2": f"member of BRITE {BRITE_PKS}, polyketide biosynthesis proteins",
            "R3": "the definition names the compound one pathway makes (ko_specificity_patterns.yaml)",
            "R4": "member of at least one KEGG module, all of them secondary-metabolite modules",
        },
        "overview_map_categories": list(OVERVIEW_CATEGORIES),
        "secondary_metabolite_map_categories": list(SECONDARY_MAP_CATEGORIES),
        "shared_maps": {f"map{number}": why for number, why in SHARED_MAPS.items()},
        "secondary_metabolite_module_categories": list(SECONDARY_MODULE_CATEGORIES),
        "shared_module_classes": dict(SHARED_MODULE_CLASSES),
        "r3_patterns": {"file": PATTERNS.name, "version": patterns.version, "curation_status": patterns.curation_status, "sha256": patterns.sha256},
        "counts": {
            "kos_in_kegg": len(definitions),
            "kos_flagged": len(rows),
            **{flag: sum(1 for _k, _d, flags in rows if flag in flags) for flag in FLAGS},
            "secondary_metabolite_maps": len(secondary_maps),
            "overview_maps": len(overview_maps),
            "secondary_metabolite_modules": len(secondary_modules),
            "ko01008_members": len(pks_members),
        },
    }
    return header, rows


COLUMNS = ("ko", "definition", *FLAGS)

HEADER_TEXT = (
    "The KEGG orthologs of BGC Annotate's KO specificity (docs/bgc_annotate.md §6.2 P4, §18.8; card T493, board decision 58).\n"
    "Written by src/funsuite_bgc_np/resources/kegg/build_ko_specificity.py from KEGG's REST API and release notes: edit the\n"
    "script and ko_specificity_patterns.yaml, not this file. Reconciliation (bgc_annotate/reconcile.py) reads it: an eggNOG-mapper\n"
    "kegg_ko row whose KO carries a flag and that KofamScan does not support never informs a gene's level (card T493). The\n"
    "sha256 of this file is part of the reconciliation version (§6.1 rule 2). The lines after the line '#---' are YAML.\n"
    "\n"
    "The KO identifiers, definitions and the flags KEGG's classification gives are KEGG's (Kanehisa Laboratories), copied as\n"
    "KEGG's REST API answered the queries listed under `queries`; nothing else of KEGG is copied. KEGG's terms, read 2026-10-21\n"
    "for card T346 and unchanged for this table:\n"
    '  https://www.kegg.jp/kegg/legal.html: "KEGG is an original database product, copyright Kanehisa Laboratories."\n'
    '  "Academic users may freely use the KEGG website"; "Non-academic use of KEGG requires a commercial license." The page\n'
    "  says nothing about copying, committing or redistributing KEGG data or identifiers.\n"
    '  https://www.kegg.jp/kegg/rest/: "KEGG API at rest.kegg.jp is made available only for academic use by academic users."\n'
    "As for primary_metabolism_kos.yaml (board decision 42, card T346 option A), the table is committed on the terms' silence:\n"
    "FLAGGED FOR THE AGPL-3.0 PUBLIC-RELEASE REVIEW (board decision 13; NOTICE, docs/third_party_licenses.md). The script queried\n"
    "KEGG once, run by the maintainer; nothing queries KEGG at setup or at run time. CURATION STATUS: PROPOSED (the R3 patterns\n"
    "and the secondary-metabolite classes await the principal investigator's review).\n"
)
#: The line that ends the prose of the header and opens its YAML (ko_evidence.parse_specificity reads what follows).
HEADER_YAML_MARKER = "#---"


def render(header: Mapping[str, Any], rows: Sequence[tuple[str, str, tuple[str, ...]]]) -> str:
    block = yaml.safe_dump(dict(header), sort_keys=False, allow_unicode=True, width=118, default_flow_style=False)
    lines = [
        *(f"# {line}".rstrip() for line in HEADER_TEXT.splitlines()),
        HEADER_YAML_MARKER,
        *(f"# {line}".rstrip() for line in block.splitlines()),
    ]
    body = ["\t".join(COLUMNS)]
    for ko, definition, flags in rows:
        if "\t" in definition or "\n" in definition:
            raise SystemExit(f"{ko}: the definition holds a tab or a line break")
        body.append("\t".join([ko, definition, *("1" if flag in flags else "0" for flag in FLAGS)]))
    return "\n".join([*lines, *body]) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--cache", type=Path, required=True, help="where the answers are kept (a re-run reads them)")
    parser.add_argument("--check", action="store_true", help="compare with ko_specificity.tsv and write nothing")
    args = parser.parse_args(argv)
    header, rows = build(args.cache)
    text = render(header, rows)
    if args.check:
        same = OUTPUT.read_text(encoding="utf-8") == text
        print("ko_specificity.tsv is up to date" if same else "ko_specificity.tsv differs from today's answers")
        return 0 if same else 1
    OUTPUT.write_text(text, encoding="utf-8")
    counts = header["counts"]
    print(f"wrote {OUTPUT}: {counts['kos_flagged']} of {counts['kos_in_kegg']} KOs flagged (" + ", ".join(f"{f} {counts[f]}" for f in FLAGS) + ")")
    return 0


if __name__ == "__main__":
    sys.exit(main())
