"""Check ``self_resistance_targets.yaml`` against the services it cites and write the record of the check (T693; spec ``docs/bgc_annotate.md`` §33.8).

A maintainer script: it needs the network, the annotator never runs it and no unit test calls the services (the tests read the record it writes, shape only). The panel is
curated by hand, case by case; this script is its build-time gate, in the style of ``resources/p450/build_housekeeping.py`` (which refuses a CYP51 entry whose UniProt FUNCTION
comment does not say what the curation says). It **refuses an entry whose cited reference does not support it**:

* **Every DOI resolves** (Crossref ``works/<doi>``) to the title and year the panel records (letters and digits only, case ignored).
* **Every PubMed id resolves** (E-utilities ``esummary``) to a record whose title is the panel's, whose DOI is the panel's DOI, and whose year is within one of it (print against
  online date).
* **Every reference supports its case** (``check`` of the reference): each term of ``must_mention`` must be in the text of the reference, ``abstract`` (the PubMed title and abstract)
  or ``full_text`` (the PubMed Central article behind the PubMed id, fetched with ``efetch db=pmc``). A term is matched case-insensitively with the dashes and spaces normalised. A
  reference whose text cannot be read, or lacks a term, fails: the case does not stay in the panel on the strength of a title.
* **Every InterPro accession exists** (InterPro REST API ``entry/interpro/<IPR>``) and is recorded with its name and type; every Pfam accession is integrated in one of the family's
  InterPro entries.
* **Every EC number is an active ENZYME entry** (``--enzyme-dir``: the ExPASy ENZYME files ``funsuite setup --tools enzyme`` installs, read-only).
* **The CYP51 cases that point at ``resources/p450/housekeeping.yaml``** are read in UniProt again (``--no-uniprot`` leaves it out): the entry's FUNCTION comment must say the protein is a
  self-resistant CYP51 that is part of the cluster of the case's compound (the check ``build_housekeeping.py`` makes), and the evidence codes of the comment are recorded.

With ``--write`` and no problem it writes ``self_resistance_targets.verification.json`` beside the panel: per reference the Crossref and PubMed title, year, PubMed Central id, the text
searched, each term found and where, and the sha256 of the panel it checked. ``tests/test_annotation_self_resistance_targets.py`` fails when that sha256 is not the panel's, so an edit
of the panel is followed by a new run of this script. Run from the repository root (``--mailto`` joins Crossref's polite pool; ``--cache`` keeps every answer so a re-run is offline)::

    python src/funsuite_bgc_np/resources/resistance/build_self_resistance_targets.py --mailto you@example.org \\
        --enzyme-dir third_party/enzyme --cache <scratch>/t693_cache --write

Exit code 0: everything checks out; 1: at least one problem (printed, nothing written); 2: a service could not be reached.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
PANEL = HERE / "self_resistance_targets.yaml"
RECORD = HERE / "self_resistance_targets.verification.json"
CROSSREF = "https://api.crossref.org/works/{doi}"
ESUMMARY = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?db=pubmed&retmode=json&id={pmid}"
EFETCH_PUBMED = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pubmed&retmode=xml&id={pmid}"
EFETCH_PMC = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&retmode=xml&id={pmcid}"
INTERPRO = "https://www.ebi.ac.uk/interpro/api/entry/{database}/{accession}"
UNIPROT = "https://rest.uniprot.org/uniprotkb/{accession}.json"
TIMEOUT_S = 60
RETRIES = 4
BACKOFF_S = 5.0
PAUSE_S = 0.4  # NCBI allows three requests a second without a key

Fetch = Callable[[str], bytes]


class ServiceUnavailable(RuntimeError):
    """A service did not answer: not a verdict on the panel."""


def make_fetch(mailto: str | None, cache: Path | None) -> Fetch:
    agent = "funsuite-bgc-np build_self_resistance_targets" + (f" (mailto:{mailto})" if mailto else "")

    def fetch(url: str) -> bytes:
        name = hashlib.sha256(url.encode()).hexdigest()[:24]
        if cache is not None and (cache / f"{name}.body").is_file():
            return (cache / f"{name}.body").read_bytes()
        request = urllib.request.Request(url, headers={"User-Agent": agent, "Accept": "application/json, application/xml;q=0.9, */*;q=0.1"})
        for attempt in range(RETRIES + 1):
            time.sleep(PAUSE_S)
            try:
                with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:  # noqa: S310 - fixed https hosts
                    data = response.read()
                break
            except urllib.error.HTTPError as error:
                if error.code == 404:
                    raise
                if error.code not in (429, 500, 502, 503, 504) or attempt == RETRIES:
                    raise ServiceUnavailable(f"{url}: HTTP {error.code}") from error
                time.sleep(float(error.headers.get("Retry-After") or BACKOFF_S))
            except OSError as error:
                if attempt == RETRIES:
                    raise ServiceUnavailable(f"{url}: {error}") from error
                time.sleep(BACKOFF_S)
        if cache is not None:
            cache.mkdir(parents=True, exist_ok=True)
            (cache / f"{name}.body").write_bytes(data)
        return data

    return fetch


# --------------------------------------------------------------------------------------------------------------------
# Text


def words(text: str) -> str:
    """The letters and digits of ``text`` in lower case: titles are compared without markup, punctuation, dashes and case."""
    return re.sub(r"[^0-9a-z]+", "", re.sub(r"<[^>]+>", "", str(text)).casefold())


def normalise(text: str) -> str:
    """Text for the term search: the dash variants one hyphen, the spaces one space, case folded."""
    text = re.sub(r"[‐‑‒–—−]", "-", text)
    return re.sub(r"\s+", " ", text).casefold()


def _itertext(element: ET.Element) -> str:
    return " ".join(element.itertext())


def pubmed_text(xml: bytes) -> tuple[str, str]:
    """``(title, abstract)`` of a PubMed record's XML."""
    root = ET.fromstring(xml)
    article = root.find(".//PubmedArticle")
    if article is None:
        return "", ""
    title_element = article.find(".//ArticleTitle")
    title = _itertext(title_element) if title_element is not None else ""
    abstract = " ".join(_itertext(part) for part in article.findall(".//Abstract/AbstractText"))
    return title, abstract


def pmc_text(xml: bytes) -> str:
    """The text of a PubMed Central article (abstract and body) from ``efetch db=pmc``."""
    root = ET.fromstring(xml)
    parts = [element for tag in ("front", "body") for element in root.iter(tag)]
    return _itertext(parts[0]) + " " + " ".join(_itertext(p) for p in parts[1:]) if parts else _itertext(root)


def missing_terms(text: str, terms: list[str]) -> list[str]:
    haystack = normalise(text)
    return [term for term in terms if normalise(term) not in haystack]


# --------------------------------------------------------------------------------------------------------------------
# The checks


def check_reference(reference: Any, fetch: Fetch, cache_texts: dict[str, dict[str, Any]]) -> tuple[dict[str, Any], list[str]]:
    """One reference: its Crossref and PubMed records and the terms in its text. ``(record, problems)``."""
    where = f"{reference.doi} (PubMed {reference.pmid})"
    problems: list[str] = []
    record: dict[str, Any] = {"doi": reference.doi, "pmid": reference.pmid, "text_source": reference.text_source}
    try:
        crossref = json.loads(fetch(CROSSREF.format(doi=urllib.parse.quote(reference.doi, safe="/()"))))["message"]
    except urllib.error.HTTPError:
        return record, [f"{where}: the DOI does not resolve (Crossref HTTP 404)"]
    title = " ".join(crossref.get("title") or [""])
    year = ((crossref.get("issued") or {}).get("date-parts") or [[None]])[0][0]
    record["crossref"] = {"title": re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", title)).strip(), "year": year}
    if words(title) != words(reference.title):
        problems.append(f"{where}: Crossref title differs: {record['crossref']['title']!r}")
    if year != reference.year:
        problems.append(f"{where}: Crossref year is {year}, the panel says {reference.year}")
    try:
        summary = json.loads(fetch(ESUMMARY.format(pmid=reference.pmid)))["result"].get(reference.pmid)
    except urllib.error.HTTPError:
        summary = None
    if not summary or "error" in summary:
        problems.append(f"{where}: the PubMed id does not resolve")
        return record, problems
    ids = {item["idtype"]: item["value"] for item in summary.get("articleids", [])}
    pubmed_year = int(str(summary.get("pubdate") or summary.get("epubdate") or "0")[:4] or 0)
    record["pubmed"] = {"title": re.sub(r"\s+", " ", summary["title"]).strip(), "year": pubmed_year, "doi": ids.get("doi"), "pmcid": ids.get("pmc"), "journal": summary.get("source")}
    if words(summary["title"]) != words(reference.title):
        problems.append(f"{where}: PubMed title differs: {summary['title']!r}")
    if (ids.get("doi") or "").lower() != reference.doi.lower():
        problems.append(f"{where}: PubMed says the DOI of this id is {ids.get('doi')!r}")
    if abs(pubmed_year - reference.year) > 1:
        problems.append(f"{where}: PubMed year is {pubmed_year}, the panel says {reference.year}")
    # the text the case rests on
    key = f"{reference.pmid}:{reference.text_source}"
    if key not in cache_texts:
        _, abstract = pubmed_text(fetch(EFETCH_PUBMED.format(pmid=reference.pmid)))
        if reference.text_source == "abstract":
            cache_texts[key] = {"text": f"{summary['title']} {abstract}", "searched": "PubMed title and abstract"}
        elif not ids.get("pmc"):
            cache_texts[key] = {"text": "", "searched": "no PubMed Central article"}
        else:
            cache_texts[key] = {"text": pmc_text(fetch(EFETCH_PMC.format(pmcid=ids["pmc"]))), "searched": f"PubMed Central {ids['pmc']} (abstract and body)"}
    text = cache_texts[key]
    record["searched"] = text["searched"]
    record["text_characters"] = len(text["text"])
    absent = missing_terms(text["text"], list(reference.must_mention))
    record["terms"] = {term: term not in absent for term in reference.must_mention}
    if not text["text"].strip():
        problems.append(f"{where}: the {reference.text_source} text cannot be read ({text['searched']})")
    elif absent:
        problems.append(f"{where}: {text['searched']} lacks {absent}: the reference does not support its case as the panel words it")
    return record, problems


def check_interpro(panel: Any, fetch: Fetch) -> tuple[dict[str, Any], list[str]]:
    problems: list[str] = []
    record: dict[str, Any] = {}
    for family in panel.families:
        for accession in family.interpro:
            try:
                metadata = json.loads(fetch(INTERPRO.format(database="interpro", accession=accession)))["metadata"]
            except urllib.error.HTTPError:
                problems.append(f"{family.id} {accession}: no such InterPro entry")
                continue
            name = metadata["name"]["name"] if isinstance(metadata["name"], dict) else metadata["name"]
            record[accession] = {"name": name, "type": metadata["type"], "protein_matches": (metadata.get("counters") or {}).get("matches")}
        for accession in family.pfam:
            try:
                metadata = json.loads(fetch(INTERPRO.format(database="pfam", accession=accession)))["metadata"]
            except urllib.error.HTTPError:
                problems.append(f"{family.id} {accession}: no such Pfam entry")
                continue
            integrated = metadata.get("integrated")
            name = metadata["name"]["name"] if isinstance(metadata["name"], dict) else metadata["name"]
            record[accession] = {"name": name, "type": metadata["type"], "integrated": integrated}
            if integrated not in family.interpro:
                problems.append(f"{family.id} {accession}: Pfam is integrated in {integrated}, which is not one of the family's InterPro entries {list(family.interpro)}")
    return record, problems


def check_ec(panel: Any, enzyme_dir: Path | None) -> tuple[dict[str, Any], list[str]]:
    from funsuite_bgc_np import ec_nomenclature as enzyme

    if enzyme_dir is None:
        return {}, ["EC numbers were not checked: pass --enzyme-dir (the ENZYME files `funsuite setup --tools enzyme` installs)"]
    nomenclature = enzyme.Nomenclature.from_files(enzyme_dir)
    record: dict[str, Any] = {}
    problems: list[str] = []
    for family in panel.families:
        for ec in family.ec:
            status = nomenclature.status(ec)
            name = nomenclature.accepted_name(ec)
            record[ec] = {"accepted_name": name, "status": str(status)}
            if name is None:
                problems.append(f"{family.id} EC {ec}: not an active ENZYME entry ({status})")
    return record, problems


def check_uniprot(panel: Any, fetch: Fetch) -> tuple[dict[str, Any], list[str]]:
    """The cases that point at housekeeping.yaml: UniProt's FUNCTION comment must still say what the curation says."""
    record: dict[str, Any] = {}
    problems: list[str] = []
    for family in panel.families:
        for case in family.cases:
            if not case.housekeeping_accession:
                continue
            accession = case.housekeeping_accession
            entry = json.loads(fetch(UNIPROT.format(accession=accession)))
            function = next((c for c in entry.get("comments", []) if c.get("commentType") == "FUNCTION"), None)
            text = " ".join(t["value"] for t in (function or {}).get("texts", []))
            codes = sorted({e.get("evidenceCode", "") for t in (function or {}).get("texts", []) for e in t.get("evidences", [])})
            record[accession] = {"organism": entry["organism"]["scientificName"], "function_says_self_resistant": "self-resistant" in text, "evidence_codes": codes, "entry_version": entry["entryAudit"]["entryVersion"]}
            if "part of the gene cluster" not in text or "self-resistant" not in text or case.compound.lower() not in text.lower():
                problems.append(f"{accession}: UniProt's FUNCTION no longer says a self-resistant CYP51 that is part of the cluster of {case.compound}")
            if case.evidence_type == "experimental_self_resistance" and "ECO:0000269" not in codes:
                problems.append(f"{accession}: the case is experimental_self_resistance but UniProt's FUNCTION carries no experimental evidence code (ECO:0000269): {codes}")
    return record, problems


def run(fetch: Fetch, enzyme_dir: Path | None, *, uniprot: bool = True) -> tuple[dict[str, Any], list[str]]:
    sys.path.insert(0, str(HERE.parents[2]))
    import yaml

    from funsuite_bgc_np.bgc_annotate import self_resistance_panel as panel_module

    text = PANEL.read_text(encoding="utf-8")
    sha256 = hashlib.sha256(text.encode("utf-8")).hexdigest()
    panel = panel_module.parse_panel(yaml.safe_load(text), sha256)
    problems: list[str] = []
    texts: dict[str, dict[str, Any]] = {}
    references: dict[str, Any] = {}
    for reference in panel.all_references():
        record, found = check_reference(reference, fetch, texts)
        references[reference.doi] = record
        problems.extend(found)
    interpro, found = check_interpro(panel, fetch)
    problems.extend(found)
    ec, found = check_ec(panel, enzyme_dir)
    problems.extend(found)
    uniprot_record, found = check_uniprot(panel, fetch) if uniprot else ({}, [])
    problems.extend(found)
    record = {
        "resource": "self_resistance_targets",
        "panel_version": panel.version,
        "panel_sha256": sha256,
        "checked_on": datetime.date.today().isoformat(),
        "services": {
            "crossref": "api.crossref.org works/<doi>",
            "pubmed": "eutils.ncbi.nlm.nih.gov esummary + efetch (pubmed, pmc)",
            "interpro": "www.ebi.ac.uk/interpro/api",
            "enzyme": "ExPASy ENZYME files given by --enzyme-dir" if enzyme_dir else None,
            "uniprot": "rest.uniprot.org (housekeeping cases)" if uniprot else None,
        },
        "references": references,
        "interpro": interpro,
        "ec": ec,
        "uniprot": uniprot_record,
    }
    return record, problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mailto", default=None, help="e-mail for Crossref's polite pool (sent in the User-Agent only)")
    parser.add_argument("--cache", type=Path, default=None, help="keep every answer here (a re-run is offline)")
    parser.add_argument("--enzyme-dir", type=Path, default=None, help="the installed ExPASy ENZYME files (read-only), to check the EC numbers")
    parser.add_argument("--no-uniprot", action="store_true", help="leave out the UniProt check of the housekeeping cases")
    parser.add_argument("--write", action="store_true", help=f"write {RECORD.name} when there is no problem")
    args = parser.parse_args(argv)
    try:
        record, problems = run(make_fetch(args.mailto, args.cache), args.enzyme_dir, uniprot=not args.no_uniprot)
    except ServiceUnavailable as error:
        print(f"a service could not be reached: {error}", file=sys.stderr)
        return 2
    for line in problems:
        print(f"PROBLEM {line}")
    references = record["references"]
    print(f"{len(references)} reference(s), {len(record['interpro'])} InterPro/Pfam accession(s), {len(record['ec'])} EC number(s): {len(problems)} problem(s)")
    if problems:
        return 1
    if args.write:
        RECORD.write_text(json.dumps(record, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"wrote {RECORD}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
