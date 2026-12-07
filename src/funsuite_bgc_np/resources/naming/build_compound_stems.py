#!/usr/bin/env python3
"""Write ``mibig_compound_stems.yaml``: the trivial names of the compounds of the curated fungal tables, of KEGG's secondary-metabolite maps and of NPAtlas' fungal compounds (T476, widened by T512 and T735; policy P18).

A protein name that carries a compound's name ("tryprostatin B 6-hydroxylase", "gliotoxin biosynthesis protein") is specific to one
pathway: it is correct for the reference's own cluster and wrong when it is copied to another genome (the *R. edulis* audit's
failure mode, comparison row A15). P18 therefore refuses such a name unless the reference is the gene's own record (rung N3 at R0)
or a close characterised reference supports the complete EC (rung N1, scaffold rule). This script writes the list the refusal
reads. It is run by the maintainer, on the curated BGC tables that ``funsuite setup --tools curated_bgc`` installs (T596, T597), on
the recorded answers of KEGG's REST API and on the pinned NPAtlas download (below); nothing reads them at run time but this committed file.

    python src/funsuite_bgc_np/resources/naming/build_compound_stems.py [<FUNSUITE_CURATED_BGC_DIR>] \\
        --kegg-cache <scratch>/kegg_build_cache --npatlas-tsv <scratch>/np_atlas_2024_03.tsv

**The names** (every one read through the typed reader :mod:`funsuite_bgc_np.curated_bgc` or from a recorded KEGG answer, none typed here):

* ``compounds.tsv``: one row per distinct compound name of MIBiG 5.0rc1's fungal entries (active and retired) and of FunBGCs (T597), its
  ``name`` and its ``synonyms``;
* ``mibig_entries.jsonl``: the fungal entries of every status (active, retired, **pending**: a pending entry is no donor of a label, but its
  compound is still a compound's name), each compound's ``name`` and ``synonyms``, and the names of the products of the entry's
  ``biosynthesis.paths`` (the pathway products MIBiG's curators named, intermediates among them);
* **KEGG COMPOUND** (T735, the user's decision of 2026-11-12): the curated tables name compounds and a few pathway products, not the
  intermediates of a pathway (tryprostatin, versiconal, fumagillol). KEGG names them, but its ``list/compound`` holds 19,689 compounds,
  most of them primary metabolites ("serine", "pyruvate", "glucose"), so the names are narrowed exactly as measured: only a compound whose
  KEGG maps, overview maps aside, are all secondary-metabolite maps (the rule R1 of ``kegg/build_ko_specificity.py`` applied to compounds: the
  52 maps of "Metabolism of terpenoids and polyketides" and "Biosynthesis of other secondary metabolites", less the shared map 00900), and only
  its first name (the synonyms bring ``isopentenyl``, ``phytoene``, ``gaba``). The five REST answers (``info/kegg``, KEGG's release notes,
  ``get/br:br08901``, ``link/compound/pathway``, ``list/compound``) are read with the helpers of ``build_primary_metabolism_kos.py`` into
  ``--kegg-cache`` (the first run queries KEGG, one request at a time; a re-run reads the cache and writes the same bytes). KEGG has no release
  to pin: the list records the KEGG release line, the day and each answer's sha256, size and lines, as ``ko_specificity.tsv`` does, and a run
  weeks later reads other bytes (``br08901`` differs from the bytes of 2026-10-28 under the same release), so only the cache reproduces a build;
* **NPAtlas v2024_03** (T735 part B, the user's decision of 2026-11-12; the Natural Products Atlas data download, Zenodo 10.5281/zenodo.8144459):
  every name (``compound_names``, split at ``; ``) of every compound whose ``origin_type`` is ``Fungus``. The file is pinned by DOI, name, size and
  sha256 (``NPATLAS_*`` below; Zenodo's md5 is checked as well) and given with ``--npatlas-tsv``: the script stops on any other bytes, and nothing
  downloads it at setup or at run time. **Licence:** the maintainer's statement of 2026-11-20 is that this release is under CC BY 4.0, which is what that Zenodo record's
  licence field says (``cc-by-4.0``); the current release, 2024_09 (Zenodo 10.5281/zenodo.13756408), is CC BY-NC 4.0 and is NOT used. CC BY asks
  for attribution: ``NOTICE``, ``docs/third_party_licenses.md``, the list's header and ``source.npatlas`` carry it and the two papers the record cites.

Version 1.0.0 of the list read the 828 compound names of the active fungal entries in ``mibig.refs.tsv`` (404 stems); every one of them is in these
tables, and the script says if a previous stem is lost.

**The rule** (the file records it): a compound name is a *trivial name* when, after its diacritics are folded, it is one word of at
least four letters, optionally followed by one short designator (a letter, a number, a Roman numeral) or the word "acid"; systematic
names (locants, brackets, several numbers) are left out. The stem is that first word, lower case. A short list of words that are
also ordinary biochemical vocabulary is excluded (``GENERIC``). MIBiG is CC BY 4.0 (attribution in ``NOTICE``), FunBGCs' data repository
is MIT. **The KEGG names are KEGG's (Kanehisa Laboratories), committed on the terms of ``primary_metabolism_kos.yaml`` (board decision 42)
and FLAGGED FOR THE AGPL-3.0 PUBLIC-RELEASE REVIEW (board decision 13; ``NOTICE``, ``docs/third_party_licenses.md``).**
"""

from __future__ import annotations

import argparse
import csv
import email.utils
import hashlib
import importlib.util
import io
import json
import re
import sys
import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

import yaml

VERSION = "1.3.1"
#: Words that are compound names in the tables and ordinary vocabulary of protein names ("choline kinase", "biotin carboxylase",
#: "antibiotic biosynthesis monooxygenase": MIBiG's "Antibiotic C" is a designation, not a compound's name). T735 added the four words
#: KEGG's secondary-metabolite maps bring that are ordinary vocabulary too: "amino" (the compound "Amino acid": "aromatic-L-amino-acid
#: decarboxylase", "amino acid/polyamine transporter"), "amine" ("copper amine oxidase"), "hydroxyurea" ("suppressor of hydroxyurea
#: sensitivity protein") and "methylmalonyl" ("methylmalonyl-CoA mutase": primary propionate metabolism). Measured on the 368-Starship batch,
#: without the first two 22 predicted names changed for the worse. T735 part B added the five words NPAtlas' fungal names bring that are ordinary
#: vocabulary of protein names, not compounds: "peptide" ("nonribosomal peptide synthetase", "glutaminyl-peptide cyclotransferase": it also fails the test
#: that no name a table writes carries a stem), "structure" ("structure-specific endonuclease subunit SLX4"), "orotidine" ("orotidine-5'-phosphate
#: decarboxylase": primary pyrimidine metabolism, the one harmful change measured on the batch), "ceramide" ("ceramide glucosyltransferase", "ceramide
#: synthase") and "resorcinol" ("resorcinol 4-hydroxylase"). The user then added nine more of the words B's footprint showed (2026-11-20, "ok. add them"), in
#: three groups: protein-family homonyms of a fungal compound ("striatin": the STRIPAK component "Striatin Pro11"; "plastin": "plastin-1"; "emerin": "Lap-Emerin-Man
#: domain protein 2"), primary metabolism ("cerebroside": "cerebroside-sulfatase"; "wyosine": the tRNA(Phe) wyosine-modifying enzymes; "pyrrolysine":
#: "pyrrolysine--tRNA(Pyl) ligase") and substrates that name degradation enzymes ("naphthalene": "naphthalene 1,2-dioxygenase"; "styrene": "styrene monooxygenase";
#: "pyrogallol": "pyrogallol 1,2-oxygenase").
GENERIC = (
    "amine",
    "amino",
    "antibiotic",
    "biotin",
    "butyrolactone",
    "ceramide",
    "cerebroside",
    "choline",
    "chromane",
    "compound",
    "emerin",
    "hydroxyurea",
    "isoindolinone",
    "methylmalonyl",
    "naphthalene",
    "naphthopyrone",
    "orotidine",
    "peptide",
    "plastin",
    "prenylhydroquinone",
    "pyrogallol",
    "pyrrolysine",
    "resorcinol",
    "striatin",
    "structure",
    "styrene",
    "wyosine",
)
_TRIVIAL = re.compile(r"^([A-Za-z]{4,})(?:[ -]?(?:[A-Za-z0-9]{1,3}|acid))?$")
OUTPUT = Path(__file__).with_name("mibig_compound_stems.yaml")
#: The curated tables the names are read from, and the label each name carries in the list's accounts.
COMPOUNDS_TABLE = "compounds.tsv"
ENTRIES_TABLE = "mibig_entries.jsonl"
SOURCE_COMPOUNDS = COMPOUNDS_TABLE
SOURCE_ENTRY_COMPOUND = f"{ENTRIES_TABLE}:compound"
SOURCE_PATH_PRODUCT = f"{ENTRIES_TABLE}:path_product"
#: KEGG COMPOUND (T735): the first name of each compound that sits only on KEGG's secondary-metabolite maps.
SOURCE_KEGG = "kegg:list/compound"
#: NPAtlas v2024_03 (T735 part B): every name of every fungal compound of the pinned download.
SOURCE_NPATLAS = "npatlas:v2024_03:compound_names"
SOURCES = (SOURCE_COMPOUNDS, SOURCE_ENTRY_COMPOUND, SOURCE_PATH_PRODUCT, SOURCE_KEGG, SOURCE_NPATLAS)
#: The pinned NPAtlas download. Zenodo record 10.5281/zenodo.8144459 (version v2024_03, 2024; creators Jeffrey A. van Santen, Roger G. Linington, NP Atlas
#: Contributors; licence field ``cc-by-4.0``); the size and the md5 are the record's, the sha256 was computed on the file the maintainer downloaded.
NPATLAS_RELEASE = "v2024_03"
NPATLAS_TITLE = "The Natural Products Atlas - data download"
NPATLAS_DOI = "10.5281/zenodo.8144459"
NPATLAS_CONCEPT_DOI = "10.5281/zenodo.3530792"
NPATLAS_RECORD = "https://zenodo.org/records/8144459"
NPATLAS_FILE = "np_atlas_2024_03.tsv"
NPATLAS_URL = f"{NPATLAS_RECORD}/files/{NPATLAS_FILE}"
NPATLAS_BYTES = 33_253_716
NPATLAS_MD5 = "c3095777d62acb660298a0c589437de7"
NPATLAS_SHA256 = "c3075b3c4f1ea9e6774540a37798809dbcdc55e6487ad787e0bc4b7311de4b3e"
NPATLAS_NAMES_COLUMN = "compound_names"
NPATLAS_ORIGIN_COLUMN = "origin_type"
NPATLAS_FUNGAL_ORIGIN = "Fungus"
#: The papers the Zenodo record asks to cite (Crossref checked 2026-11-20: title, journal, volume, pages and DOI).
NPATLAS_CITATIONS = (
    "van Santen, J. A.; Poynton, E. F.; Iskakova, D.; McMann, E.; Alsup, T. A.; Clark, T. N.; Fergusson, C. H.; Fewer, D. P.; Hughes, A. H.; McCadden, C. A.; "
    "Parra Villalobos, J.; Soldatou, S.; Rudolf, J. D.; Janssen, E. M.-L.; Duncan, K. R.; Linington, R. G. The Natural Products Atlas 2.0: a database of "
    "microbially-derived natural products. Nucleic Acids Research 2022, 50 (D1), D1317-D1323. doi:10.1093/nar/gkab941",
    "van Santen, J. A.; Jacob, G.; Leen Singh, A.; et al.; Linington, R. G. The Natural Products Atlas: An Open Access Knowledge Base for Microbial Natural "
    "Products Discovery. ACS Central Science 2019, 5 (11), 1824-1833. doi:10.1021/acscentsci.9b00806",
)
#: The intermediates the card T735 names, which no curated table names: KEGG must give each as a stem, or the build stops.
CITED_STEMS = ("tryprostatin", "versiconal", "fumagillol")
USER_AGENT = "FunSuite-BGC-NP (build_compound_stems.py)"
RESOURCES = Path(__file__).resolve().parent.parent
PRIMARY_SCRIPT = RESOURCES / "build_primary_metabolism_kos.py"
SPECIFICITY_SCRIPT = RESOURCES / "kegg" / "build_ko_specificity.py"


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


# --------------------------------------------------------------------------- KEGG COMPOUND (T735)


def _load(name: str, path: Path) -> Any:
    """A maintainer script loaded by path (they sit in a data directory, not in the package)."""
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _kegg() -> Any:
    """The helpers of ``build_primary_metabolism_kos.py`` (cached queries, KEGG's map hierarchy, release and info lines), with this script's client name."""
    module = _load("_t735_build_primary_metabolism_kos", PRIMARY_SCRIPT)
    module.USER_AGENT = USER_AGENT
    return module


def parse_compound_list(text: str) -> dict[str, list[str]]:
    """``list/compound`` -> ``{compound id: [names in KEGG's order]}`` (``C00001<TAB>H2O; Water``)."""
    found: dict[str, list[str]] = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        compound, _, rest = line.partition("\t")
        names = [name.strip() for name in rest.split(";") if name.strip()]
        if not re.fullmatch(r"C\d{5}", compound) or not names:
            raise SystemExit(f"list/compound has a line that is no 'C#####<TAB>name; ...': {line[:80]!r}")
        found[compound] = names
    if not found:
        raise SystemExit("list/compound lists no compound: read KEGG's answer again")
    return found


def parse_compound_links(text: str) -> dict[str, set[str]]:
    """``link/compound/pathway`` -> ``{compound id: {map number}}`` (the ``path:map`` lines; ``path:map00010<TAB>cpd:C00022``)."""
    found: dict[str, set[str]] = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        pathway, _, compound = line.partition("\t")
        if pathway.startswith("path:map") and compound.startswith("cpd:"):
            found.setdefault(compound.removeprefix("cpd:"), set()).add(pathway.removeprefix("path:map"))
    if not found:
        raise SystemExit("link/compound/pathway links no compound to a map: read KEGG's answer again")
    return found


def secondary_only_compounds(maps: Mapping[str, set[str]], secondary_maps: set[str], overview_maps: set[str]) -> set[str]:
    """The compounds whose maps, the overview maps aside, are all secondary-metabolite maps, and that have one (``flags_of``'s R1 of ``build_ko_specificity.py``, applied to compounds)."""
    return {compound for compound, found in maps.items() if (own := found - overview_maps) and own <= secondary_maps}


def kegg_names(names: Mapping[str, list[str]], compounds: Iterable[str]) -> dict[str, set[str]]:
    """``{name: {SOURCE_KEGG}}``: the FIRST name of each compound (the synonyms bring ordinary words, ``isopentenyl``, ``phytoene``, ``gaba``)."""
    return {names[compound][0]: {SOURCE_KEGG} for compound in sorted(compounds) if names.get(compound)}


def kegg_answers(cache: Path) -> tuple[dict[str, set[str]], dict[str, Any]]:
    """The KEGG names and the record of what they rest on (release, day, each answer's sha256, size and lines, the counts), from KEGG's answers kept in ``cache``."""
    base = _kegg()
    ko_script = _load("_t735_build_ko_specificity", SPECIFICITY_SCRIPT)
    queries: list[dict[str, Any]] = []

    def answer(url: str) -> tuple[str, dict[str, str]]:
        data, headers = base._get(url, cache)
        text = data.decode("utf-8")
        queries.append({"url": url, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data), "lines": len(text.splitlines())})
        return text, headers

    info, info_headers = answer(base.kegg_url("info/kegg"))
    notes, _ = answer(base.RELEASE_NOTES)
    hierarchy_text, _ = answer(base.kegg_url("get/br:br08901"))
    links_text, _ = answer(base.kegg_url("link/compound/pathway"))
    list_text, _ = answer(base.kegg_url("list/compound"))

    hierarchy = base.map_hierarchy(hierarchy_text)
    secondary_maps, overview_maps = ko_script.secondary_metabolite_maps(hierarchy)
    categories = {entry[1] for entry in hierarchy.values() if entry[0] == "Metabolism"}
    missing = sorted((set(ko_script.SECONDARY_MAP_CATEGORIES) | set(ko_script.OVERVIEW_CATEGORIES)) - categories)
    if missing:
        raise SystemExit(f"KEGG's map hierarchy no longer has the categories {missing}")
    missing = sorted(set(ko_script.SHARED_MAPS) - set(hierarchy))
    if missing:
        raise SystemExit(f"KEGG's map hierarchy no longer has the maps {missing}")
    maps = parse_compound_links(links_text)
    unplaced = sorted({number for found in maps.values() for number in found} - set(hierarchy))
    if unplaced:
        raise SystemExit(f"KEGG links compounds to maps its hierarchy does not place: {unplaced[:10]}")
    listed = parse_compound_list(list_text)
    unknown = sorted(set(maps) - set(listed))
    if unknown:
        raise SystemExit(f"KEGG links compounds to maps that list/compound does not list: {unknown[:10]}")
    chosen = secondary_only_compounds(maps, secondary_maps, overview_maps)
    names = kegg_names(listed, chosen)
    record = {
        "release": base.release_line(notes),
        "read_on": email.utils.parsedate_to_datetime(info_headers["date"]).date().isoformat(),
        "info_kegg": base.info_lines(info, ("compound", "pathway")),
        "rule": (
            "the first name of each compound whose KEGG maps, overview maps aside, are all secondary-metabolite maps "
            f"(br08901's {' and '.join(repr(c) for c in ko_script.SECONDARY_MAP_CATEGORIES)}, less the shared map "
            f"{', '.join(sorted(ko_script.SHARED_MAPS))}) and that has at least one"
        ),
        "counts": {
            "compounds_in_kegg": len(listed),
            "compounds_on_a_map": len(maps),
            "secondary_metabolite_maps": len(secondary_maps),
            "overview_maps": len(overview_maps),
            "compounds_on_secondary_maps_only": len(chosen),
            "names": len(names),
        },
        "queries": queries,
    }
    return names, record


# --------------------------------------------------------------------------- NPAtlas (T735 part B)


def npatlas_names(path: Path) -> tuple[dict[str, set[str]], dict[str, Any]]:
    """The names of NPAtlas' fungal compounds and the record of the file they were read from.

    ``path`` must be the pinned download (``NPATLAS_BYTES`` bytes, ``NPATLAS_SHA256``, and Zenodo's ``NPATLAS_MD5``): any other file stops the build, because the
    list's record is only true of those bytes. The names are the ``compound_names`` cell of each row whose ``origin_type`` is ``Fungus``, split at ``;``."""
    if not path.is_file():
        raise SystemExit(f"{path} is not a file: download {NPATLAS_URL} (Zenodo {NPATLAS_DOI}, {NPATLAS_BYTES:,} bytes) and pass it with --npatlas-tsv")
    data = path.read_bytes()
    sha256, md5 = hashlib.sha256(data).hexdigest(), hashlib.md5(data, usedforsecurity=False).hexdigest()
    if len(data) != NPATLAS_BYTES or (sha256, md5) != (NPATLAS_SHA256, NPATLAS_MD5):
        raise SystemExit(
            f"{path} is not NPAtlas {NPATLAS_RELEASE} ({NPATLAS_FILE}): {len(data):,} bytes, sha256 {sha256[:12]}..., md5 {md5[:12]}...; "
            f"the pin is {NPATLAS_BYTES:,} bytes, sha256 {NPATLAS_SHA256[:12]}..., md5 {NPATLAS_MD5[:12]}... (Zenodo {NPATLAS_DOI})"
        )
    csv.field_size_limit(2**30)
    reader = csv.DictReader(io.StringIO(data.decode("utf-8"), newline=""), delimiter="\t")
    missing = [column for column in (NPATLAS_NAMES_COLUMN, NPATLAS_ORIGIN_COLUMN) if column not in (reader.fieldnames or ())]
    if missing:
        raise SystemExit(f"the NPAtlas table has no column {missing}: it is not the {NPATLAS_FILE} of Zenodo {NPATLAS_DOI}")
    names: dict[str, set[str]] = {}
    compounds = fungal = 0
    for row in reader:
        compounds += 1
        if row[NPATLAS_ORIGIN_COLUMN] != NPATLAS_FUNGAL_ORIGIN:
            continue
        fungal += 1
        for name in re.split(r"; ?", row[NPATLAS_NAMES_COLUMN] or ""):
            if name.strip():
                names[name.strip()] = {SOURCE_NPATLAS}
    if not fungal:
        raise SystemExit(f"the NPAtlas table has no compound whose {NPATLAS_ORIGIN_COLUMN} is {NPATLAS_FUNGAL_ORIGIN!r}")
    record = {
        "release": NPATLAS_RELEASE,
        "title": NPATLAS_TITLE,
        "doi": NPATLAS_DOI,
        "concept_doi": NPATLAS_CONCEPT_DOI,
        "record": NPATLAS_RECORD,
        "file": NPATLAS_FILE,
        "url": NPATLAS_URL,
        "bytes": len(data),
        "lines": data.count(b"\n"),
        "sha256": sha256,
        "md5": md5,
        "licence": "CC BY 4.0",
        "licence_basis": (
            "the maintainer's statement of 2026-11-20 that this release is under CC BY 4.0, which is what the licence field of the Zenodo record says (cc-by-4.0); "
            "the current release, 2024_09 (Zenodo 10.5281/zenodo.13756408), is CC BY-NC 4.0 and is not used"
        ),
        "rule": f"every name of the {NPATLAS_NAMES_COLUMN} cell (split at '; ') of every compound whose {NPATLAS_ORIGIN_COLUMN} is {NPATLAS_FUNGAL_ORIGIN}",
        "counts": {"compounds": compounds, "fungal_compounds": fungal, "names": len(names)},
        "citations": list(NPATLAS_CITATIONS),
    }
    return names, record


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


KEGG_TERMS = (
    "# KEGG COMPOUND (Kanehisa Laboratories; https://www.kegg.jp/): the first name of each compound that sits only on KEGG's secondary-metabolite maps",
    "# (T735, the user's decision of 2026-11-12), as KEGG's REST API answered the queries listed under `source.kegg.queries`; nothing else of KEGG is",
    "# copied. KEGG's terms, read 2026-11-11 and unchanged since 2026-10-21:",
    '#   https://www.kegg.jp/kegg/legal.html: "KEGG is an original database product, copyright Kanehisa Laboratories." "Academic users may freely',
    '#   use the KEGG website"; "Non-academic use of KEGG requires a commercial license." The page says nothing about copying or redistributing KEGG data.',
    '#   https://www.kegg.jp/kegg/rest/: "KEGG API at rest.kegg.jp is made available only for academic use by academic users."',
    "# As for primary_metabolism_kos.yaml and ko_specificity.tsv (board decision 42, card T346), the names are committed on the terms' silence: FLAGGED FOR",
    "# THE AGPL-3.0 PUBLIC-RELEASE REVIEW (board decision 13; NOTICE, docs/third_party_licenses.md). The maintainer queried KEGG once (one request every",
    "# 2 s, a generic client name, no personal data) and the script read those answers; nothing queries KEGG at setup or at run time.",
)


NPATLAS_TERMS = (
    f"# The Natural Products Atlas (NPAtlas), release {NPATLAS_RELEASE}: Zenodo {NPATLAS_DOI}, file {NPATLAS_FILE} ({NPATLAS_BYTES:,} bytes, sha256 recorded under `source.npatlas`).",
    "# Every name of every fungal compound of that file is read; nothing else of NPAtlas is copied (T735 part B, the user's decision of 2026-11-12).",
    "# LICENCE: CC BY 4.0, on the maintainer's statement of 2026-11-20 (\"it is CC BY 4.0\"), which is what the licence field of that Zenodo record says (cc-by-4.0).",
    "# The current release, 2024_09 (Zenodo 10.5281/zenodo.13756408), is CC BY-NC 4.0 and is NOT used. Attribution (CC BY 4.0), as the record asks:",
    *(f"#   {citation}" for citation in NPATLAS_CITATIONS),
    f"#   The Natural Products Atlas - data download, {NPATLAS_RELEASE}, Zenodo, doi:{NPATLAS_DOI} (van Santen, J. A.; Linington, R. G.; NP Atlas Contributors). https://www.npatlas.org/",
)


def render(names: dict[str, set[str]], root: Path, manifest: dict, release: str, kegg: Mapping[str, Any], npatlas: Mapping[str, Any]) -> str:
    stems = stems_of(names)
    tables = {table: {"sha256": sha256_of(root / table), "bytes": (root / table).stat().st_size} for table in (COMPOUNDS_TABLE, ENTRIES_TABLE)}
    funbgcs = (manifest.get("sources") or {}).get("funbgcs", {}).get("data_repo", {})
    database = (
        f"MIBiG {release} and FunBGCs (the curated BGC tables of funsuite setup --tools curated_bgc, builder {manifest.get('builder_version')}) "
        f"and KEGG COMPOUND ({kegg['release']}, read {kegg['read_on']}) and NPAtlas {npatlas['release']} (Zenodo {npatlas['doi']}, {npatlas['licence']})"
    )
    kegg_block = yaml.safe_dump(dict(kegg), sort_keys=False, allow_unicode=True, width=118, default_flow_style=False)
    npatlas_block = yaml.safe_dump(dict(npatlas), sort_keys=False, allow_unicode=True, width=118, default_flow_style=False)
    lines = [
        "# The trivial names of the compounds of the fungal entries of MIBiG and FunBGCs, of KEGG's secondary-metabolite maps and of NPAtlas' fungal compounds (T476, widened by T512 and T735; policy P18; docs/bgc_annotate.md section 29).",
        "# Written by src/funsuite_bgc_np/resources/naming/build_compound_stems.py from the curated BGC tables `funsuite setup --tools curated_bgc` builds",
        "# (compounds.tsv and mibig_entries.jsonl, read through funsuite_bgc_np.curated_bgc), from the recorded answers of KEGG's REST API and from the pinned NPAtlas download: edit the",
        "# script, not this file. Reconciliation reads it to refuse a protein name that carries a compound's name (a name specific to one pathway) unless",
        "# the reference is the gene's own record or a close characterised reference supports the complete EC. MIBiG (https://mibig.secondarymetabolites.org):",
        f"# CC BY 4.0, attribution in NOTICE; FunBGCs' data repository ({funbgcs.get('repository', 'ydmatsd/funbgcex-data')}): {funbgcs.get('licence', 'MIT')}.",
        *KEGG_TERMS,
        *NPATLAS_TERMS,
        "# curation_status: reviewed (2026-12-07): the rule that builds the list was reviewed with the other naming tables; the stems are not read one by one.",
        f"version: {json.dumps(VERSION)}",
        "method: funsuite-heuristic:compound-stems",
        "curation_status: reviewed",
        "source:",
        f"  database: {json.dumps(database)}",
        f"  tables: {json.dumps(tables, sort_keys=True)}",
        f"  curated_bgc_builder: {json.dumps(manifest.get('builder_version'))}",
        f"  funbgcs_data_commit: {json.dumps(funbgcs.get('commit'))}",
        f"  compound_names: {len(names)}",
        f"  by_source: {json.dumps(accounts(names, stems), sort_keys=True)}",
        f"  excluded_generic: {json.dumps(list(GENERIC))}",
        "  kegg:",
        *(f"    {line}" for line in kegg_block.splitlines()),
        "  npatlas:",
        *(f"    {line}" for line in npatlas_block.splitlines()),
        "rule: >-",
        "  A compound name is a trivial name when, with its diacritics folded, it is one word of at least four letters, optionally",
        "  followed by one short designator (a letter, a number or a Roman numeral) or the word 'acid'; a systematic name (locants,",
        "  brackets, two or more numbers) is left out. The stem is that first word in lower case.",
        "stems:",
    ]
    lines.extend(f"  {stem}: {json.dumps(found, ensure_ascii=False)}" for stem, found in stems.items())
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog=Path(argv[0]).name, description=__doc__.split("\n\n")[0])
    parser.add_argument("curated_root", nargs="?", type=Path, help="the curated BGC tables (default: FUNSUITE_CURATED_BGC_DIR or third_party/curated_bgc)")
    parser.add_argument("--kegg-cache", type=Path, required=True, help="where KEGG's answers are kept (the first run queries KEGG; a re-run reads them offline)")
    parser.add_argument("--npatlas-tsv", type=Path, required=True, help=f"the pinned NPAtlas download, {NPATLAS_FILE} of Zenodo {NPATLAS_DOI} ({NPATLAS_URL}); any other file is refused")
    args = parser.parse_args(argv[1:])
    from funsuite_bgc_np.curated_bgc import curated_bgc_root, iter_mibig_entries, load_compounds, load_manifest

    root = args.curated_root if args.curated_root is not None else curated_bgc_root()
    manifest = load_manifest(root)
    recorded = {name: record["sha256"] for name, record in manifest["outputs"].items()}
    for table in (COMPOUNDS_TABLE, ENTRIES_TABLE):
        if sha256_of(root / table) != recorded[table]:
            print(f"{root / table} is not the file the manifest records ({recorded[table][:12]}...): run funsuite setup --tools curated_bgc again")
            return 1
    names = names_of(load_compounds(root).values(), iter_mibig_entries(root))
    from_kegg, kegg = kegg_answers(args.kegg_cache)
    from_npatlas, npatlas = npatlas_names(args.npatlas_tsv)
    for found in (from_kegg, from_npatlas):
        for name, sources in found.items():
            names.setdefault(name, set()).update(sources)
    stems = stems_of(names)
    absent = [stem for stem in CITED_STEMS if stem not in stems_of(from_kegg)]
    if absent:
        raise SystemExit(f"KEGG's answers no longer give the stems the card T735 cites: {absent}")
    before = previous_stems(OUTPUT)
    text = render(names, root, manifest, str(manifest["sources"]["mibig"]["release"]), kegg, npatlas)
    OUTPUT.write_text(text, encoding="utf-8")
    now = set(stems)
    by_source = ", ".join(f"{source} {account['names']}" for source, account in accounts(names, stems).items())
    print(f"{len(now)} stems from {len(names)} compound names ({by_source}) -> {OUTPUT}")
    if before:
        print(f"previous list: {len(before)} stems; kept {len(before & now)}, added {len(now - before)}, lost {sorted(before - now) or 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
