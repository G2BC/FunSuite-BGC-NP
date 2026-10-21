"""Write ``housekeeping.yaml``, the housekeeping P450 classes of BGC Annotate's ``p450`` annotator (T278; spec
``docs/bgc_annotate.md`` §22). A maintainer script: it needs the network, the annotator never runs it.

The card's two housekeeping P450s of fungi are CYP51 (ERG11, sterol 14alpha-demethylase) and CYP61 (ERG5, sterol C-22
desaturase), both of ergosterol biosynthesis. For each, the script records:

* **the KEGG orthologs, looked up by name** with KEGG's REST API (``https://rest.kegg.jp/find/ko/<name>`` and, to
  cross-check, ``/link/ko/ec:<EC>``), every query and every answer line kept; the ortholog the class takes is the one
  the curation below names, and every other ortholog a query returned is listed with why it is left out;
* **the characterized references**: every reviewed UniProtKB/Swiss-Prot entry of Fungi (taxon 4751) with the class's EC
  number (``(ec:<EC>) AND (reviewed:true) AND (taxonomy_id:4751)``), pinned by accession, entry version and sequence
  version, each with its role: ``ergosterol`` (the primary enzyme of the pathway) or ``bgc_self_resistance`` (a copy of
  the enzyme that a biosynthetic gene cluster carries as its self-resistance target). The self-resistance entries are a
  curation (:data:`SELF_RESISTANCE`, each with the PubMed ids that report it), which the script checks against each
  entry's FUNCTION comment: a curated entry must say it is "part of the gene cluster" and a self-resistant CYP51, and
  an entry that says "part of the gene cluster" but is not curated stops the script (a new case to read first);
* the title, journal and year of every PubMed id cited (E-utilities ``esummary``, no e-mail or tool parameter sent).

The same answers give the same bytes. Run from the repository root::

    python src/funsuite_bgc_np/resources/p450/build_housekeeping.py --cache <scratch>/p450_build_cache

``--check`` compares the answers of today with the file and writes nothing.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).resolve().parent
OUTPUT = HERE / "housekeeping.yaml"
VERSION = "1"
READ_ON = "2026-10-21"
FUNGI_TAXON = 4751
KEGG = "https://rest.kegg.jp/{path}"
UNIPROT_SEARCH = "https://rest.uniprot.org/uniprotkb/search"
UNIPROT_FIELDS = "accession,id,gene_names,organism_name,organism_id,ec,version,sequence_version,length,cc_function"
ESUMMARY = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?db=pubmed&retmode=json&id={ids}"

#: The two classes: the name KEGG is searched with, the EC number of UniProt's query and KEGG's cross-check, and the
#: KEGG ortholog the class takes (with why each other ortholog a query returns is left out).
CLASSES: dict[str, dict[str, Any]] = {
    "CYP51": {
        "name": "sterol 14alpha-demethylase",
        "gene": "ERG11",
        "pathway": "ergosterol biosynthesis",
        "ec": "1.14.14.154",
        "kegg_names": ("sterol 14alpha-demethylase", "CYP51"),
        "kegg_ortholog": "K05917",
        "kegg_left_out": {
            "K26422": "a protein of Mimiviridae (a virus), not the fungal enzyme",
            "K21475": "returned by the name search 'CYP51' (CYP5136A3), another P450 family",
        },
    },
    "CYP61": {
        "name": "sterol 22-desaturase",
        "gene": "ERG5",
        "pathway": "ergosterol biosynthesis",
        "ec": "1.14.19.41",
        "kegg_names": ("sterol 22-desaturase", "CYP61"),
        "kegg_ortholog": "K09831",
        "kegg_left_out": {
            "K09832": "CYP710A, the plant sterol 22-desaturase family, not the fungal CYP61",
            "K21293": "returned by the name search 'CYP61' (CYP619), another P450 family",
        },
    },
}

#: The CYP51 entries a biosynthetic gene cluster carries as its self-resistance target, with the PubMed ids of the
#: experimental evidence their FUNCTION comment cites (read on 2026-10-21). Liu et al. 2021 (J Am Chem Soc 143:6043,
#: PMID 33857369) found the restricticin and lanomycin clusters by their "self-resistant CYP51"; Lu et al. 2024 (J Agric
#: Food Chem 72:18520, PMID 39105744) the restricticin cluster of Aspergillus sclerotiorum.
SELF_RESISTANCE: dict[str, tuple[str, ...]] = {
    "A0A0L1JEW4": ("33857369",),
    "P0DXV0": ("33857369",),
    "P0DXU9": ("39105744",),
}


def _get(url: str, cache: Path) -> tuple[bytes, dict[str, str]]:
    """``url``'s body and headers, from ``cache`` when it holds them (a re-run writes the same bytes offline)."""
    cache.mkdir(parents=True, exist_ok=True)
    name = hashlib.sha256(url.encode()).hexdigest()[:24]
    body, head = cache / f"{name}.body", cache / f"{name}.headers.json"
    if body.is_file() and head.is_file():
        return body.read_bytes(), json.loads(head.read_text(encoding="utf-8"))
    request = urllib.request.Request(url, headers={"User-Agent": "FunSuite-BGC-NP (build_housekeeping.py)"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                data = response.read()
                headers = {key.lower(): value for key, value in response.headers.items()}
            break
        except OSError:
            if attempt == 2:
                raise
            time.sleep(5)
    body.write_bytes(data)
    head.write_text(json.dumps(headers, sort_keys=True), encoding="utf-8")
    return data, headers


def kegg_lines(path: str, cache: Path) -> tuple[str, list[str]]:
    url = KEGG.format(path=urllib.parse.quote(path, safe="/:"))
    data, _ = _get(url, cache)
    return url, [line for line in data.decode("utf-8").splitlines() if line.strip()]


def uniprot_entries(ec: str, cache: Path) -> tuple[str, str, list[dict[str, str]]]:
    query = f"(ec:{ec}) AND (reviewed:true) AND (taxonomy_id:{FUNGI_TAXON})"
    url = f"{UNIPROT_SEARCH}?" + urllib.parse.urlencode({"query": query, "fields": UNIPROT_FIELDS, "format": "tsv", "size": "500"})
    data, headers = _get(url, cache)
    lines = data.decode("utf-8").splitlines()
    header = lines[0].split("\t")
    rows = [dict(zip(header, line.split("\t"), strict=True)) for line in lines[1:] if line.strip()]
    return query, headers.get("x-uniprot-release", ""), rows


def pubmed_titles(ids: set[str], cache: Path) -> dict[str, dict[str, str]]:
    if not ids:
        return {}
    data, _ = _get(ESUMMARY.format(ids=",".join(sorted(ids))), cache)
    result = json.loads(data)["result"]
    return {
        uid: {"title": result[uid]["title"].rstrip("."), "journal": result[uid]["source"], "year": result[uid]["pubdate"][:4]}
        for uid in sorted(ids)
    }


def build(cache: Path) -> dict[str, Any]:
    classes: dict[str, Any] = {}
    releases: set[str] = set()
    cited: set[str] = set()
    for name, spec in CLASSES.items():
        queries = []
        returned: set[str] = set()
        for text in spec["kegg_names"]:
            url, lines = kegg_lines(f"find/ko/{text}", cache)
            queries.append({"query": url, "answer": lines})
            returned.update(line.split("\t", 1)[0] for line in lines)
        url, lines = kegg_lines(f"link/ko/ec:{spec['ec']}", cache)
        queries.append({"query": url, "answer": lines})
        linked = {line.split("\t")[1].removeprefix("ko:") for line in lines}
        returned.update(linked)
        ortholog = spec["kegg_ortholog"]
        if ortholog not in linked:
            raise SystemExit(f"{name}: KEGG links EC {spec['ec']} to {sorted(linked)}, not {ortholog}: read KEGG again")
        _, definition_lines = kegg_lines(f"list/{ortholog}", cache)
        definition = definition_lines[0].split("\t", 1)[1]
        unexplained = sorted(returned - {ortholog} - set(spec["kegg_left_out"]))
        if unexplained:
            raise SystemExit(f"{name}: KEGG returned {unexplained}, which the curation does not place")
        query, release, rows = uniprot_entries(spec["ec"], cache)
        releases.add(release)
        references = []
        for row in sorted(rows, key=lambda r: r["Entry"]):
            accession = row["Entry"]
            function = row.get("Function [CC]", "")
            in_cluster = "part of the gene cluster" in function
            if accession in SELF_RESISTANCE:
                if not (in_cluster and "self-resistant" in function):
                    raise SystemExit(f"{accession}: curated as a BGC self-resistance copy, but its FUNCTION does not say so")
                role, pubmed = "bgc_self_resistance", list(SELF_RESISTANCE[accession])
                cited.update(pubmed)
            elif in_cluster:
                raise SystemExit(f"{accession}: its FUNCTION says 'part of the gene cluster' and no curation places it")
            else:
                role, pubmed = "ergosterol", []
            references.append(
                {
                    "accession": accession,
                    "entry_name": row["Entry Name"],
                    "genes": row["Gene Names"],
                    "organism": row["Organism"],
                    "taxon_id": int(row["Organism (ID)"]),
                    "entry_version": int(row["Entry version"]),
                    "sequence_version": int(row["Sequence version"]),
                    "length": int(row["Length"]),
                    "role": role,
                    **({"pubmed": pubmed} if pubmed else {}),
                }
            )
        missing = sorted(set(SELF_RESISTANCE) - {r["accession"] for r in references}) if name == "CYP51" else []
        if missing:
            raise SystemExit(f"{name}: the curated self-resistance entries {missing} are not among UniProt's answer")
        classes[name] = {
            "name": spec["name"],
            "gene": spec["gene"],
            "pathway": spec["pathway"],
            "ec": spec["ec"],
            "kegg_ortholog": {"id": ortholog, "definition": definition},
            "kegg_left_out": [
                {"id": ko, "why": why} for ko, why in sorted(spec["kegg_left_out"].items()) if ko in returned
            ],
            "kegg_queries": queries,
            "uniprot_query": query,
            "references": references,
        }
    if len(releases) != 1:
        raise SystemExit(f"UniProt answered from several releases: {sorted(releases)}")
    return {
        "version": VERSION,
        "read_on": READ_ON,
        "uniprot_release": releases.pop(),
        "roles": {
            "ergosterol": "the primary enzyme of ergosterol biosynthesis (a housekeeping P450)",
            "bgc_self_resistance": (
                "a copy of the enzyme that a biosynthetic gene cluster carries as the self-resistance target of its "
                "product (an inhibitor of the enzyme); a resistance gene of the cluster, not a housekeeping gene"
            ),
        },
        "pubmed_ids_resolved": pubmed_titles(cited, cache),
        "classes": classes,
    }


HEADER = (
    "# The housekeeping P450 classes of BGC Annotate's p450 annotator (T278; docs/bgc_annotate.md §22). Written by\n"
    "# src/funsuite_bgc_np/resources/p450/build_housekeeping.py from KEGG's REST API, UniProt's REST API and PubMed:\n"
    "# edit the script, not this file. The references are identified by accession and version only (UniProtKB, CC BY 4.0);\n"
    "# the KEGG ortholog ids and definitions are KEGG's (Kanehisa Laboratories), recorded with the queries that found them.\n"
)


def render(document: dict[str, Any]) -> str:
    return HEADER + yaml.safe_dump(document, sort_keys=False, allow_unicode=True, width=118)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--cache", type=Path, required=True, help="where the answers are kept (a re-run reads them)")
    parser.add_argument("--check", action="store_true", help="compare with housekeeping.yaml and write nothing")
    args = parser.parse_args(argv)
    text = render(build(args.cache))
    if args.check:
        same = OUTPUT.read_text(encoding="utf-8") == text
        print("housekeeping.yaml is up to date" if same else "housekeeping.yaml differs from today's answers")
        return 0 if same else 1
    OUTPUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUTPUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
