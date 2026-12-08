"""Write ``primary_metabolism_kos.yaml``, the primary-metabolism KEGG orthologs of BGC Annotate's rule P4 (spec
``docs/bgc_annotate.md`` §6.2 P4 and §23; card T346, board decision 42). A maintainer script: it needs the network, and
nothing else reads what it reads. ``funsuite`` never queries KEGG: not at setup, not at run time; reconciliation reads the
committed file only.

Decision 42 (the user, 2026-10-21, card T346 option A): build the list once from named KEGG "Metabolism" maps (central
carbon, amino-acid, nucleotide, lipid, cofactor and energy metabolism), leaving out 01110 and the secondary-metabolite
maps, record the maps, their KEGG release and every query, and flag the file for decision 13's review. The script reads
KEGG's REST API ("made available only for academic use by academic users", https://www.kegg.jp/kegg/rest/) and KEGG's
release notes page, once each, sending no identifier of the person who runs it (no e-mail, a User-Agent naming the
project only):

* ``https://rest.kegg.jp/info/kegg``: each KEGG database's entry count and last update (it states no release number);
* ``https://www.kegg.jp/kegg/docs/relnote.html``: the release (its first "Release N, Month D, YYYY" line);
* ``https://rest.kegg.jp/get/br:br08901``: KEGG's hierarchy of pathway maps (the category and title of each map);
* ``https://rest.kegg.jp/list/pathway/afm``: the maps KEGG draws for *Aspergillus fumigatus* Af293 (organism ``afm``);
* ``https://rest.kegg.jp/link/ko/pathway``: every map's KEGG orthologs (the ``path:map`` lines are read).

The selection is the curation below, one line of reason per map: a map of a category decision 42 names is listed unless
it is carbohydrate metabolism outside central carbon, KEGG draws no *A. fumigatus* Af293 pathway for it, fungi do not
carry it out (the Calvin cycle), or it holds a
secondary-metabolite step that fungal biosynthetic gene clusters make with their own enzymes (so P4 does not flag a
BGC's own scaffold or tailoring enzyme as primary metabolism); every other category of the Metabolism maps is left out
whole (the overview maps, 01100 and 01110 among them; the secondary-metabolite maps; glycans; xenobiotics; the chemical
structure transformation maps). The script stops when KEGG places a map or a category the curation does not, when the
maps whose reason is that KEGG draws no Af293 pathway are not exactly those ``list/pathway/afm`` lacks, and when a KEGG
fact a reason cites (an ortholog in a map) does not hold. The KO list is the union of the listed maps' orthologs.

The same answers give the same bytes. Run from the repository root::

    python src/funsuite_bgc_np/resources/build_primary_metabolism_kos.py --cache <scratch>/kegg_build_cache

``--check`` compares the answers of today with the file and writes nothing.
"""

from __future__ import annotations

import argparse
import email.utils
import hashlib
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).resolve().parent
OUTPUT = HERE / "primary_metabolism_kos.yaml"
VERSION = "1"
KEGG_REST = "https://rest.kegg.jp/{path}"
RELEASE_NOTES = "https://www.kegg.jp/kegg/docs/relnote.html"
ORGANISM = ("afm", "Aspergillus fumigatus Af293")
USER_AGENT = "FunSuite-BGC-NP (build_primary_metabolism_kos.py)"

#: The categories (KEGG br08901, level B under "Metabolism") decision 42 names, as the decision words them.
NAMED_CATEGORIES: dict[str, str] = {
    "Carbohydrate metabolism": "central carbon (only its central-carbon maps)",
    "Energy metabolism": "energy",
    "Lipid metabolism": "lipid",
    "Nucleotide metabolism": "nucleotide",
    "Amino acid metabolism": "amino-acid",
    "Metabolism of other amino acids": "amino-acid",
    "Metabolism of cofactors and vitamins": "cofactor",
}

#: The other Metabolism categories, left out whole.
LEFT_OUT_CATEGORIES: dict[str, str] = {
    "Global and overview maps": (
        "overview maps that combine the pathway maps (01100 holds every metabolic map; 01110, Biosynthesis of secondary "
        "metabolites, is left out by decision 42); the list is built from the pathway maps themselves"
    ),
    "Glycan biosynthesis and metabolism": "not among the categories decision 42 names",
    "Metabolism of terpenoids and polyketides": "secondary-metabolite maps (the 009xx maps and their kin), left out by decision 42",
    "Biosynthesis of other secondary metabolites": "secondary-metabolite maps (the 009xx maps and their kin), left out by decision 42",
    "Xenobiotics biodegradation and metabolism": "not among the categories decision 42 names",
    "Chemical structure transformation maps": (
        "chemical overview maps of biosynthesis, most of them of plant secondary metabolites, not pathway maps of the "
        "named categories"
    ),
}

NOT_CENTRAL = "carbohydrate metabolism outside central carbon: decision 42 names central carbon only"
NO_AFM = "KEGG draws no Aspergillus fumigatus Af293 pathway for it (list/pathway/afm): no fungal pathway"

#: Every map of the named categories: ``(True, why)`` lists it, ``(False, why)`` leaves it out. A reason that cites a
#: KEGG fact names it in :data:`CITED_KEGG_FACTS`, which the script checks against KEGG's answer.
CURATION: dict[str, tuple[bool, str]] = {
    # Carbohydrate metabolism: the central-carbon maps only.
    "00010": (True, "central carbon: glycolysis and gluconeogenesis"),
    "00020": (True, "central carbon: the TCA cycle"),
    "00030": (True, "central carbon: the oxidative and non-oxidative pentose phosphate pathway"),
    "00620": (True, "central carbon: pyruvate's links to acetyl-CoA, oxaloacetate and malate between glycolysis and the TCA cycle"),
    "00630": (True, "central carbon: the glyoxylate cycle (isocitrate lyase, malate synthase) of growth on two-carbon sources"),
    "00040": (False, NOT_CENTRAL),
    "00051": (False, NOT_CENTRAL),
    "00052": (False, NOT_CENTRAL),
    "00053": (False, NOT_CENTRAL),
    "00500": (False, NOT_CENTRAL),
    "00640": (False, NOT_CENTRAL),
    "00650": (False, NOT_CENTRAL),
    "00660": (False, NOT_CENTRAL),
    "00562": (False, NOT_CENTRAL),
    "00566": (False, f"{NOT_CENTRAL}; {NO_AFM}"),
    # Energy metabolism.
    "00190": (True, "energy: respiration, the electron transport chain and ATP synthase"),
    "00195": (False, NO_AFM),
    "00196": (False, NO_AFM),
    "00710": (
        False,
        "carbon fixation by the Calvin cycle (ribulose-bisphosphate carboxylase, phosphoribulokinase), which fungi do not "
        "carry out; its glycolytic and pentose phosphate enzymes are listed through 00010 and 00030",
    ),
    "00720": (False, NO_AFM),
    "00680": (
        True,
        "energy: C1 metabolism, the formaldehyde and formate oxidation (glutathione-dependent formaldehyde dehydrogenase, "
        "formate dehydrogenase) and the methanol assimilation of methylotrophic yeasts",
    ),
    "00910": (True, "energy: nitrate and nitrite assimilation, glutamine synthetase and glutamate dehydrogenase"),
    "00920": (True, "energy: sulfate assimilation to sulfide (ATP sulfurylase, APS kinase, PAPS reductase, sulfite reductase)"),
    # Lipid metabolism.
    "00061": (
        False,
        "holds the fatty acid synthase whose own copies fungal BGCs carry for their starter units: the sterigmatocystin "
        "cluster's fatty acid synthase makes its hexanoate (Brown, Adams and Keller 1996, PNAS, PMID 8962148)",
    ),
    "00062": (True, "lipid: fatty acid elongation (the very-long-chain elongase cycle of membrane lipids)"),
    "00071": (True, "lipid: fatty acid beta-oxidation"),
    "00073": (False, NO_AFM),
    "00074": (False, NO_AFM),
    "00100": (
        False,
        "holds the sterol 14alpha-demethylase CYP51 (K05917), whose self-resistance copies BGCs carry (the restricticin and "
        "lanomycin clusters: resources/p450/housekeeping.yaml, PMIDs 33857369 and 39105744), and shares squalene synthase "
        "and squalene monooxygenase (K00801, K00511) with the triterpenoid map 00909; the p450 annotator's housekeeping "
        "classes name CYP51 and CYP61",
    ),
    "00120": (False, NO_AFM),
    "00121": (False, NO_AFM),
    "00140": (False, NO_AFM),
    "00561": (True, "lipid: glycerolipid synthesis and turnover (triacylglycerol, glycerol kinase)"),
    "00564": (True, "lipid: glycerophospholipid synthesis (the membrane phospholipids)"),
    "00565": (True, "lipid: ether lipid metabolism (membrane lipids)"),
    "00600": (True, "lipid: sphingolipid synthesis (serine palmitoyltransferase, ceramide synthase)"),
    "00590": (True, "lipid: arachidonic acid metabolism (membrane-lipid turnover and fatty acid oxygenation)"),
    "00591": (True, "lipid: linoleic acid metabolism (fatty acid oxygenation)"),
    "00592": (True, "lipid: alpha-linolenic acid metabolism (fatty acid oxygenation and beta-oxidation)"),
    "01040": (True, "lipid: fatty acid desaturation and elongation"),
    # Nucleotide metabolism.
    "00230": (True, "nucleotide: purine synthesis, salvage and degradation"),
    "00240": (True, "nucleotide: pyrimidine synthesis, salvage and degradation"),
    # Amino acid metabolism.
    "00250": (True, "amino-acid: alanine, aspartate and glutamate synthesis and interconversion"),
    "00260": (True, "amino-acid: glycine, serine and threonine metabolism"),
    "00270": (True, "amino-acid: cysteine and methionine synthesis and the methyl cycle"),
    "00280": (True, "amino-acid: branched-chain amino acid degradation"),
    "00290": (True, "amino-acid: branched-chain amino acid synthesis"),
    "00300": (True, "amino-acid: lysine synthesis (the fungal alpha-aminoadipate pathway)"),
    "00310": (True, "amino-acid: lysine degradation"),
    "00220": (True, "amino-acid: arginine synthesis"),
    "00330": (True, "amino-acid: arginine and proline metabolism"),
    "00340": (True, "amino-acid: histidine synthesis and degradation"),
    "00350": (True, "amino-acid: tyrosine metabolism and degradation"),
    "00360": (True, "amino-acid: phenylalanine metabolism"),
    "00380": (True, "amino-acid: tryptophan metabolism and degradation"),
    "00400": (True, "amino-acid: the shikimate pathway and aromatic amino acid synthesis"),
    # Metabolism of other amino acids.
    "00410": (True, "amino-acid: beta-alanine synthesis and degradation (the pantothenate precursor)"),
    "00430": (True, "amino-acid: taurine and hypotaurine metabolism (cysteine-derived sulfur compounds)"),
    "00440": (
        False,
        "phosphonate and phosphinate biosynthesis is secondary metabolism: it shares phosphoenolpyruvate mutase and four "
        "other orthologs (K01841, K09459, K12901, K12904, K23999) with the antibiotic map 00998",
    ),
    "00450": (True, "amino-acid: selenocompound metabolism (selenate assimilation beside sulfate's, selenocysteine)"),
    "00460": (
        False,
        "the cyanogenic glycoside metabolism of plants: the orthologs fungi carry in it are beta-glucosidases and other "
        "glycoside hydrolases KEGG also draws in the secondary-metabolite maps 00946 and 00999 (K05349, K05350, K01188)",
    ),
    "00470": (True, "amino-acid: D-amino acid metabolism (D-amino acid oxidase, amino acid racemases)"),
    "00480": (
        False,
        "holds the glutathione conjugation and degradation steps (glutathione S-transferase K00799, gamma-glutamyl "
        "cyclotransferase K00682) that epidithiodioxopiperazine clusters make with their own enzymes: gliotoxin's GliG "
        "bis-glutathionylates its intermediate and GliK removes the gamma-glutamyl moieties (UniProt A4GYZ0, E9R9Y3; "
        "PMIDs 21513890, 21749092, 22903976)",
    ),
    # Metabolism of cofactors and vitamins.
    "00730": (True, "cofactor: thiamine synthesis"),
    "00740": (True, "cofactor: riboflavin, FMN and FAD synthesis"),
    "00750": (True, "cofactor: vitamin B6 synthesis"),
    "00760": (True, "cofactor: NAD synthesis and salvage"),
    "00770": (True, "cofactor: pantothenate and coenzyme A synthesis"),
    "00780": (True, "cofactor: biotin synthesis"),
    "00785": (True, "cofactor: lipoic acid synthesis and protein lipoylation"),
    "00790": (True, "cofactor: folate synthesis"),
    "00670": (True, "cofactor: one-carbon transfers on folate"),
    "00830": (False, NO_AFM),
    "00860": (True, "cofactor: porphyrin and heme synthesis"),
    "00130": (
        False,
        "holds the UbiA-family prenyltransferase (K06125, K03179) and 4-coumarate-CoA ligase (K01904) steps that fungal "
        "meroterpenoid clusters make with their own enzymes: pyripyropene's Pyr6 is a UbiA prenyltransferase and its Pyr1 "
        "a nicotinic acid-CoA ligase (UniProt Q4WLD0, Q4WLD5), to which eggNOG-mapper gives K01904 (AFUA_6G13920)",
    ),
}

#: The KEGG facts the reasons cite: each ortholog must be in each map named.
CITED_KEGG_FACTS: dict[str, tuple[str, ...]] = {
    "K05917": ("00100",),
    "K00801": ("00100", "00909"),
    "K00511": ("00100", "00909"),
    "K01841": ("00440", "00998"),
    "K09459": ("00440", "00998"),
    "K12901": ("00440", "00998"),
    "K12904": ("00440", "00998"),
    "K23999": ("00440", "00998"),
    "K05349": ("00460", "00946", "00999"),
    "K05350": ("00460", "00946", "00999"),
    "K01188": ("00460", "00999"),
    "K00799": ("00480",),
    "K00682": ("00480",),
    "K06125": ("00130",),
    "K03179": ("00130",),
    "K01904": ("00130",),
}


def _get(url: str, cache: Path) -> tuple[bytes, dict[str, str]]:
    """``url``'s body and headers, from ``cache`` when it holds them (a re-run writes the same bytes offline)."""
    cache.mkdir(parents=True, exist_ok=True)
    name = hashlib.sha256(url.encode()).hexdigest()[:24]
    body, head = cache / f"{name}.body", cache / f"{name}.headers.json"
    if body.is_file() and head.is_file():
        return body.read_bytes(), json.loads(head.read_text(encoding="utf-8"))
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=300) as response:
                data = response.read()
                headers = {key.lower(): value for key, value in response.headers.items()}
            break
        except OSError:
            if attempt == 2:
                raise
            time.sleep(5)
    time.sleep(1)  # one query at a time, well under KEGG's rate
    body.write_bytes(data)
    head.write_text(json.dumps(headers, sort_keys=True), encoding="utf-8")
    return data, headers


def _query(url: str, cache: Path, queries: list[dict[str, Any]]) -> tuple[str, dict[str, str]]:
    data, headers = _get(url, cache)
    text = data.decode("utf-8")
    queries.append({"url": url, "sha256": hashlib.sha256(data).hexdigest(), "lines": len(text.splitlines())})
    return text, headers


def kegg_url(path: str) -> str:
    return KEGG_REST.format(path=urllib.parse.quote(path, safe="/:"))


def map_hierarchy(text: str) -> dict[str, tuple[str, str, str]]:
    """br08901 -> ``{map id: (level A, level B, title)}``."""
    found: dict[str, tuple[str, str, str]] = {}
    level_a = level_b = ""
    for line in text.splitlines():
        if line.startswith("A"):
            level_a = line[1:].strip()
        elif line.startswith("B  "):
            level_b = line[3:].strip()
        elif line.startswith("C    "):
            number, title = line[5:].split("  ", 1)
            found[number.strip()] = (level_a, level_b, title.strip())
    if not found:
        raise SystemExit("br08901 lists no map: read KEGG's answer again")
    return found


def release_line(html: str) -> str:
    match = re.search(r"Release (\d+\.\d+), ([A-Z][a-z]+ \d{1,2}, \d{4})", html)
    if match is None:
        raise SystemExit(f"{RELEASE_NOTES} names no release: read the page again")
    return f"KEGG Release {match.group(1)}, {match.group(2)}"


def info_lines(text: str, databases: tuple[str, ...]) -> dict[str, str]:
    found: dict[str, str] = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[0] in databases:
            found[parts[0]] = f"{parts[1]} entries, last update {parts[2]}"
    missing = sorted(set(databases) - set(found))
    if missing:
        raise SystemExit(f"/info/kegg states nothing for {missing}: read KEGG's answer again")
    return {name: found[name] for name in databases}


def build(cache: Path) -> dict[str, Any]:
    queries: list[dict[str, Any]] = []
    info, info_headers = _query(kegg_url("info/kegg"), cache, queries)
    notes, _ = _query(RELEASE_NOTES, cache, queries)
    hierarchy_text, _ = _query(kegg_url("get/br:br08901"), cache, queries)
    organism_text, _ = _query(kegg_url(f"list/pathway/{ORGANISM[0]}"), cache, queries)
    links_text, _ = _query(kegg_url("link/ko/pathway"), cache, queries)

    read_on = email.utils.parsedate_to_datetime(info_headers["date"]).date().isoformat()
    hierarchy = map_hierarchy(hierarchy_text)
    drawn = {
        line.split("\t", 1)[0].removeprefix("path:").removeprefix(ORGANISM[0]) for line in organism_text.splitlines() if line
    }
    kos_of: dict[str, set[str]] = {}
    for line in links_text.splitlines():
        pathway, ko = line.split("\t")
        if pathway.startswith("path:map"):
            kos_of.setdefault(pathway.removeprefix("path:map"), set()).add(ko.removeprefix("ko:"))

    metabolism = {number: entry for number, entry in hierarchy.items() if entry[0] == "Metabolism"}
    categories = {entry[1] for entry in metabolism.values()}
    unplaced = sorted(categories - set(NAMED_CATEGORIES) - set(LEFT_OUT_CATEGORIES))
    if unplaced:
        raise SystemExit(f"KEGG has Metabolism categories the curation does not place: {unplaced}")
    named = [number for number, entry in metabolism.items() if entry[1] in NAMED_CATEGORIES]
    unplaced = sorted(set(named) - set(CURATION))
    gone = sorted(set(CURATION) - set(named))
    if unplaced or gone:
        raise SystemExit(f"the curation and KEGG's maps differ: not placed {unplaced}, no longer in a named category {gone}")
    for number, (listed, why) in CURATION.items():
        if (NO_AFM in why) == (number in drawn):
            raise SystemExit(f"map{number}: the curation says KEGG draws {'no' if NO_AFM in why else 'an'} Af293 pathway for it")
        if listed and not kos_of.get(number):
            raise SystemExit(f"map{number}: KEGG links no ortholog to it")
    for ko, maps in CITED_KEGG_FACTS.items():
        for number in maps:
            if ko not in kos_of.get(number, set()):
                raise SystemExit(f"a reason cites {ko} in map{number}, which KEGG no longer links")

    included, left_out = [], []
    for number in named:  # KEGG's own order
        listed, why = CURATION[number]
        entry = {"id": f"map{number}", "title": metabolism[number][2], "category": metabolism[number][1], "why": why}
        if listed:
            included.append({**entry, "kos": sorted(kos_of[number])})
        else:
            left_out.append(entry)
    kos = sorted(set().union(*(set(entry["kos"]) for entry in included)))
    return {
        "version": VERSION,
        "status": "listed",
        "curation_status": "reviewed",
        "decision": "the KEGG orthologs of the named primary-metabolism maps flag a gene as a housekeeping candidate",
        "read_on": read_on,
        "release": {
            "kegg": release_line(notes),
            "info_kegg": info_lines(info, ("pathway", "brite", "ko")),
            "organism": f"{ORGANISM[0]} ({ORGANISM[1]})",
        },
        "queries": queries,
        "categories_named": dict(NAMED_CATEGORIES),
        "categories_left_out": [
            {
                "category": category,
                "why": why,
                "maps": [f"map{number}" for number, entry in metabolism.items() if entry[1] == category],
            }
            for category, why in LEFT_OUT_CATEGORIES.items()
        ],
        "maps": included,
        "maps_left_out": left_out,
        "kos": kos,
    }


HEADER = (
    "# The primary-metabolism KEGG orthologs of BGC Annotate's rule P4 (docs/bgc_annotate.md §6.2 P4, §23).\n"
    "# Written by src/funsuite_bgc_np/resources/build_primary_metabolism_kos.py from KEGG's REST API and release notes:\n"
    "# edit the script, not this file. Reconciliation (bgc_annotate/reconcile.py) reads `kos`: a gene whose eggNOG KEGG\n"
    "# ortholog (eggnog_mapper's kegg_ko rows) is listed, and that no miner calls a core gene, is a housekeeping_candidate,\n"
    "# and housekeeping_likely at a BGC edge unless its own class gives it a role or it is the candidate captain.\n"
    "# The sha256 of this file is part of the reconciliation version (§6.1 rule 2).\n"
    "#\n"
    "# The map ids, titles and KEGG Orthology identifiers below are KEGG's (Kanehisa Laboratories), copied as KEGG's REST\n"
    "# API answered the queries listed under `queries`; nothing else of KEGG is copied. KEGG's terms, read 2026-10-21:\n"
    '#   https://www.kegg.jp/kegg/legal.html: "KEGG is an original database product, copyright Kanehisa Laboratories."\n'
    '#   "Academic users may freely use the KEGG website"; "Non-academic use of KEGG requires a commercial license." The\n'
    "#   page says nothing about copying, committing or redistributing KEGG data or identifiers.\n"
    '#   https://www.kegg.jp/kegg/rest/: "KEGG API at rest.kegg.jp is made available only for academic use by academic\n'
    '#   users."\n'
    "# The list is committed on the terms' silence about copying, without a permission of Kanehisa Laboratories\n"
    "# (NOTICE, docs/third_party_licenses.md section 4). The script queried KEGG once, run by the maintainer; nothing\n"
    "# queries KEGG at setup or at run time.\n"
    "#\n"
    "# CURATION STATUS: REVIEWED. The 49 maps kept and the 26 maps and 6 categories left out were read: no\n"
    "# secondary-metabolite map is on the list, and several primary categories are not (glycan biosynthesis, the\n"
    "# carbohydrate maps outside central carbon), so the list under-flags rather than over-flags. Three kept maps hold\n"
    "# enzymes whose fungal products are signalling oxylipins (linoleic and alpha-linolenic acid metabolism, and\n"
    "# arachidonic acid metabolism): a gene whose only KEGG ortholog is one of them is a housekeeping_candidate, and\n"
    "# housekeeping_likely only at a cluster edge where its own class gives it no role.\n"
)


class _Dumper(yaml.SafeDumper):
    """Block style, except a list of identifiers (KEGG orthologs, map ids), which is written as one wrapped flow list."""


def _represent_list(dumper: yaml.SafeDumper, data: list[Any]) -> yaml.Node:
    flow = bool(data) and all(isinstance(item, str) and re.fullmatch(r"(K|map)\d+", item) for item in data)
    return dumper.represent_sequence("tag:yaml.org,2002:seq", data, flow_style=flow)


_Dumper.add_representer(list, _represent_list)


def render(document: dict[str, Any]) -> str:
    return HEADER + yaml.dump(document, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=118, default_flow_style=False)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--cache", type=Path, required=True, help="where the answers are kept (a re-run reads them)")
    parser.add_argument("--check", action="store_true", help="compare with primary_metabolism_kos.yaml and write nothing")
    args = parser.parse_args(argv)
    text = render(build(args.cache))
    if args.check:
        same = OUTPUT.read_text(encoding="utf-8") == text
        print("primary_metabolism_kos.yaml is up to date" if same else "primary_metabolism_kos.yaml differs from today's answers")
        return 0 if same else 1
    OUTPUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUTPUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
