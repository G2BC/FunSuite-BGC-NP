"""Build the transcription-factor resources of BGC Annotate (T276) from the PI's list. A maintainer script: nothing
imports it and no run reads anything it reads; ``funsuite`` never runs it.

Usage (from the repository root, with the funsuite package importable and the network reachable)::

    python src/funsuite_bgc_np/resources/tf/build_tf_resources.py \
        --pack <the PI's pack>/resources/tf [--interproscan <InterProScan 6 install>] [--cache <dir>] \
        [--shelest-xml <Europe PMC full text of PMC5415576>]

It reads, and never changes:

* the PI's list (``tf_domains.tsv`` of the pack, 189 accessions with the proposed roles, and the workbook
  ``TFs_user_list_20260928.xlsx`` it was made from, kept beside the outputs);
* the InterPro and Pfam releases of the installed InterProScan (``data/interpro/<release>/entries.json``,
  ``data/pfam/<release>/pfam_a.dat``; default: ``interproscan.interproscan_dir()``), the releases the genome-wide run
  of BGC Mining reads;
* UniProtKB (REST search and UniSave, pinned entry versions) for the known regulators;
* optionally, the full text of Shelest 2017 (Europe PMC, PMC5415576), to compare the list with its Table 1.

It writes, beside itself, ``tf_domains.tsv`` (the list with its validation columns and the confirmed roles),
``te_domains.tsv`` (the transposable-element Pfam families of the recorded query) and ``known_regulators.tsv`` (the
pinned UniProtKB entries of the known regulators), and ``docs/tf_list_validation.md``. The same inputs give the same
bytes; the UniProt answers are cached under ``--cache`` (a re-run reads the cache: delete it to query again).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
import urllib.parse
import urllib.request
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from funsuite_bgc_np.annotation_contract import sequence_key
from funsuite_bgc_np.bgc_annotate.tf import (
    DBD,
    ROLES,
    TE_DOMAIN_COLUMNS,
    TF_DOMAIN_COLUMNS,
    read_workbook,
    tf_families,
)
from funsuite_bgc_np.interproscan import INTERPRO_DATA_VERSION, interproscan_dir
from funsuite_bgc_np.tf_known_regulators import KNOWN_REGULATOR_COLUMNS

HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[3]
VALIDATION_DOC = REPOSITORY / "docs" / "tf_list_validation.md"
WORKBOOK = "TFs_user_list_20260928.xlsx"
PACK_TSV = "tf_domains.tsv"
PFAM_RELEASE = "38.2"
#: Decision 39 (2026-10-19): the PI's proposed roles are confirmed as proposed.
CONFIRMED = "confirmed"
CONFIRMED_BY = "board decision 39, the user's answer of 2026-10-19"

# --------------------------------------------------------------------------------------------------------------------
# Deleted InterPro entries: what InterPro itself recorded of each (never from memory)


@dataclass(frozen=True)
class DeletedEntry:
    """An InterPro accession of the list that InterPro 110.0 no longer holds: when it went, its member signatures in its
    last release, and where those were read."""

    accession: str
    removed: str
    former_signatures: tuple[str, ...]
    source: str


INTERPRO_API = "https://www.ebi.ac.uk/interpro/api/entry/interpro/{accession}"
INTERPRO_RELEASES = "https://ftp.ebi.ac.uk/pub/databases/interpro/releases/{release}/{file}"

#: Read on 2026-10-20. The InterPro API answers a deleted entry with HTTP 410 and its history (``deletion_date``,
#: ``history.signatures``); for the two it answers with HTTP 204 (no record) the release files were read: the last
#: release whose ``interpro.xml`` lists the entry, its ``member_list``, and the first release that lists it under
#: ``deleted_entries`` or holds it as another entry's secondary accession (``sec_ac``).
DELETED_ENTRIES: tuple[DeletedEntry, ...] = (
    DeletedEntry(
        "IPR000005",
        "deleted 2010-10-28",
        ("PF00165", "PR00032", "PS01124", "PS00041", "SM00342"),
        "InterPro API, HTTP 410 (deletion_date 2010-10-28, history.signatures)",
    ),
    DeletedEntry(
        "IPR001808",
        "deleted 2015-07-01",
        ("PR00034", "PS00042", "PF00325", "SM00419"),
        "InterPro API, HTTP 410 (deletion_date 2015-07-01, history.signatures)",
    ),
    DeletedEntry(
        "IPR004022",
        "merged into IPR018501 in InterPro 57.0",
        ("PF02791",),
        "InterPro API, HTTP 204 (no record); InterPro 56.0 interpro.xml: IPR004022 with member PF02791, and IPR018501 "
        "holding IPR004022 as a secondary accession (sec_ac); entry.list of 56.0 lists IPR004022, that of 57.0 does not",
    ),
    DeletedEntry(
        "IPR007087",
        "deleted 2017-02-23",
        ("SM00355", "PS00028", "PS50157", "PF00096", "PF16622", "PF13465", "PF13912"),
        "InterPro API, HTTP 410 (deletion_date 2017-02-23, history.signatures)",
    ),
    DeletedEntry(
        "IPR008895",
        "deleted 2024-08-20",
        ("PF05764", "PTHR13275"),
        "InterPro API, HTTP 410 (deletion_date 2024-08-20, history.signatures)",
    ),
    DeletedEntry(
        "IPR012294",
        "deleted in InterPro 35.0",
        ("SSF55945",),
        "InterPro API, HTTP 204 (no record); InterPro 34.0 interpro.xml: IPR012294 with its only member SSF55945; "
        "InterPro 35.0 interpro.xml lists it under deleted_entries (del_ref) and no entry integrates SSF55945",
    ),
)

# --------------------------------------------------------------------------------------------------------------------
# Transposable-element families: the recorded query

#: A Pfam family whose description or identifier names a transposon, an integrase or a reverse transcriptase ...
TE_INCLUDE = re.compile(r"transpos|integrase|reverse transcriptase", re.IGNORECASE)
#: ... unless it is one of these, which name a transposon without being part of one.
TE_EXCLUDE: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"telomerase", re.IGNORECASE), "telomerase reverse transcriptase: a host enzyme, not a transposable element"),
    (
        re.compile(r"regulator of ty1 transposition", re.IGNORECASE),
        "a host protein that regulates Ty1 transposition (RTT105, RTT107), not a transposable element",
    ),
    (
        re.compile(r"conjugative|conjugal", re.IGNORECASE),
        "an accessory protein of bacterial conjugative transposons (conjugation machinery, no transposase or integrase)",
    ),
    (
        re.compile(r"retro-transposon transporting motif", re.IGNORECASE),
        "a nucleoporin motif named after the retrotransposon it binds, not a transposable-element domain",
    ),
)
TE_QUERY = (
    f"Pfam {PFAM_RELEASE} families (pfam_a.dat) whose description (DE) or identifier (ID) matches "
    f"/{TE_INCLUDE.pattern}/i, less those whose description matches "
    + "; ".join(f"/{pattern.pattern}/i ({why})" for pattern, why in TE_EXCLUDE)
)

# --------------------------------------------------------------------------------------------------------------------
# Known regulators: the pack's seed names and the recorded selection rule

UNIPROT_SEARCH = "https://rest.uniprot.org/uniprotkb/search"
UNISAVE_FASTA = "https://rest.uniprot.org/unisave/{accession}?format=fasta&versions={version}"
UNISAVE_JSON = "https://rest.uniprot.org/unisave/{accession}?format=json&versions={version}"
FUNGI_TAXON = 4751
#: What a FUNCTION comment says of a regulator.
REGULATOR_WORDS = re.compile(r"regulat|transcription|coactivator|activator|repressor", re.IGNORECASE)
EXPERIMENTAL = "ECO:0000269"


@dataclass(frozen=True)
class Seed:
    """A seed name of the pack's card B02 (lines 19-24): the gene names queried and the class the card gives it."""

    name: str
    genes: tuple[str, ...]
    regulator_class: str


#: The pack's seed names, in its order: AflR, AflS/AflJ, GliZ, LovE, Tri6, Tri10, Fum21 (pathway-specific; AflS is a
#: coactivator, the class the pack's column allows and the name UniProt gives it), LaeA, VeA, VelB, CreA, PacC, AreA
#: (global).
SEEDS: tuple[Seed, ...] = (
    Seed("AflR", ("aflR",), "pathway_specific"),
    Seed("AflS/AflJ", ("aflS", "aflJ"), "coactivator"),
    Seed("GliZ", ("gliZ",), "pathway_specific"),
    Seed("LovE", ("lovE",), "pathway_specific"),
    Seed("Tri6", ("TRI6",), "pathway_specific"),
    Seed("Tri10", ("TRI10",), "pathway_specific"),
    Seed("Fum21", ("FUM21",), "pathway_specific"),
    Seed("LaeA", ("laeA",), "global"),
    Seed("VeA", ("veA",), "global"),
    Seed("VelB", ("velB",), "global"),
    Seed("CreA", ("creA",), "global"),
    Seed("PacC", ("pacC",), "global"),
    Seed("AreA", ("areA",), "global"),
)
SELECTION_RULE = (
    "reviewed UniProtKB/Swiss-Prot entries of Fungi (taxon 4751) whose gene names hold the seed's name exactly, kept "
    f"when their FUNCTION comment carries experimental evidence ({EXPERIMENTAL}) and says what a regulator does "
    f"(/{REGULATOR_WORDS.pattern}/i); the citation is the PubMed ids of that experimental evidence"
)


def _get(url: str, cache: Path) -> bytes:
    key = hashlib.sha256(url.encode()).hexdigest()[:24]
    path = cache / key
    if not path.is_file():
        cache.mkdir(parents=True, exist_ok=True)
        print(f"fetching {url}", file=sys.stderr)
        request = urllib.request.Request(url, headers={"User-Agent": "FunSuite-BGC-NP"})
        with urllib.request.urlopen(request, timeout=120) as response:
            path.write_bytes(response.read())
    return path.read_bytes()


def _function_evidence(entry: Mapping) -> tuple[str, list[str]]:
    texts, pubmed = [], []
    for comment in entry.get("comments") or []:
        if comment.get("commentType") != "FUNCTION":
            continue
        for text in comment.get("texts") or []:
            texts.append(text.get("value") or "")
            for evidence in text.get("evidences") or []:
                if evidence.get("evidenceCode") == EXPERIMENTAL and evidence.get("source") == "PubMed":
                    pubmed.append(str(evidence.get("id")))
    return " ".join(texts), sorted(set(pubmed), key=int)


def known_regulator_rows(cache: Path) -> list[dict[str, str]]:
    """Every entry the seeds' queries return, with the rule's choice and its reason; kept ones pinned by entry and
    sequence version and sequence key (UniSave at that entry version)."""
    rows: list[dict[str, str]] = []
    for seed in SEEDS:
        seen: set[str] = set()
        for gene in seed.genes:
            query = f"gene_exact:{gene} AND taxonomy_id:{FUNGI_TAXON} AND reviewed:true"
            url = UNIPROT_SEARCH + "?" + urllib.parse.urlencode({"query": query, "format": "json", "size": "100"})
            for entry in sorted(json.loads(_get(url, cache))["results"], key=lambda e: e["primaryAccession"]):
                accession = entry["primaryAccession"]
                if accession in seen:
                    continue
                seen.add(accession)
                function, pubmed = _function_evidence(entry)
                audit = entry["entryAudit"]
                names = [gene_entry.get("geneName", {}).get("value") for gene_entry in entry.get("genes") or []]
                names += [
                    synonym.get("value") for gene_entry in entry.get("genes") or [] for synonym in gene_entry.get("synonyms") or []
                ]
                description = entry.get("proteinDescription", {}).get("recommendedName", {}).get("fullName", {})
                row = {
                    "seed": seed.name,
                    "regulator_class": seed.regulator_class,
                    "uniprot_acc": accession,
                    "entry_name": entry.get("uniProtkbId", ""),
                    "entry_version": str(audit["entryVersion"]),
                    "sequence_version": str(audit["sequenceVersion"]),
                    "length": str(entry.get("sequence", {}).get("length", "")),
                    "seq_key": "",
                    "gene_names": ";".join(name for name in names if name),
                    "protein_name": description.get("value", ""),
                    "organism": entry["organism"]["scientificName"],
                    "taxon_id": str(entry["organism"]["taxonId"]),
                    "citation": ";".join(f"PMID:{pmid}" for pmid in pubmed),
                    "query": query,
                    "selection": "",
                    "reason": "",
                    "curation_status": "auto",
                }
                if not pubmed:
                    row["selection"], row["reason"] = "excluded", f"its FUNCTION comment carries no experimental evidence ({EXPERIMENTAL})"
                elif not REGULATOR_WORDS.search(function):
                    row["selection"], row["reason"] = "excluded", f"its FUNCTION comment does not describe a regulator: {function[:120]}"
                else:
                    row["selection"], row["reason"] = "included", "the rule (experimental FUNCTION evidence that describes a regulator)"
                    meta = json.loads(_get(UNISAVE_JSON.format(accession=accession, version=row["entry_version"]), cache))
                    versions = {(str(r.get("accession")), str(r.get("entryVersion")), str(r.get("sequenceVersion"))) for r in meta["results"]}
                    if versions != {(accession, row["entry_version"], row["sequence_version"])}:
                        raise SystemExit(f"UniSave {accession} v{row['entry_version']}: {sorted(versions)}, not sequence version {row['sequence_version']}")
                    fasta = _get(UNISAVE_FASTA.format(accession=accession, version=row["entry_version"]), cache).decode()
                    header, *lines = fasta.strip().splitlines()
                    if not header.startswith(">") or f"|{accession}|" not in header:
                        raise SystemExit(f"UniSave {accession} v{row['entry_version']}: unexpected header {header!r}")
                    sequence = "".join(lines)
                    if str(len(sequence)) != row["length"]:
                        raise SystemExit(f"UniSave {accession} v{row['entry_version']}: {len(sequence)} residues, UniProt {row['length']}")
                    row["seq_key"] = sequence_key(sequence)
                rows.append(row)
    return rows


# --------------------------------------------------------------------------------------------------------------------
# The InterPro and Pfam releases


def read_pfam_dat(path: Path) -> dict[str, dict[str, str]]:
    """``pfam_a.dat``: every family by accession without its version (``ID``, ``AC``, ``DE``, ``TP``, ``CL``)."""
    families: dict[str, dict[str, str]] = {}
    current: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("#=GF "):
            current[line[5:7]] = line[10:].strip()
        elif line.startswith("//"):
            if "AC" in current:
                families[current["AC"].split(".")[0]] = current
            current = {}
    return families


def _same_name(user: str, current: str) -> bool:
    return user.strip().rstrip("*").strip().casefold() == current.strip().casefold()


def validate(
    pack_rows: Sequence[Mapping[str, str]], entries: Mapping[str, Mapping], pfam: Mapping[str, Mapping[str, str]]
) -> list[dict[str, str]]:
    """The list with its validation columns (``tf.TF_DOMAIN_COLUMNS``). Nothing is dropped."""
    deleted = {entry.accession: entry for entry in DELETED_ENTRIES}
    out = []
    for row in pack_rows:
        accession, issues = row["accession"], []
        record = entries.get(accession)
        if record is None and accession not in deleted:
            raise SystemExit(f"{accession} is in neither InterPro {INTERPRO_DATA_VERSION} nor the deleted-entry table")
        status, current_name, entry_type, integrated, clan = "current", "", "", "", ""
        if record is not None:
            current_name, entry_type = record.get("description") or "", record.get("type") or ""
            integrated = record.get("integrated") or ""
            match = [accession]
            if not _same_name(row["name_user"], current_name):
                issues.append("name_differs")
            if entry_type == "Homologous_superfamily":
                issues.append("homologous_superfamily")
                if row["tf_role_proposed"] != "conditional":
                    issues.append(f"superfamily_role_kept_{row['tf_role_proposed']}")
            if row["db"] == "Pfam":
                family = pfam.get(accession)
                if family is None:
                    raise SystemExit(f"{accession} is not in Pfam {PFAM_RELEASE}")
                clan = family.get("CL", "")
                if family.get("DE", "") != current_name:
                    issues.append("pfam_dat_name_differs")
        else:
            gone = deleted[accession]
            status = "deleted"
            successors = []
            for signature in gone.former_signatures:
                signature_record = entries.get(signature)
                if signature_record is None:
                    raise SystemExit(f"{signature}, a former signature of {accession}, is not in InterPro {INTERPRO_DATA_VERSION}")
                successors.append(signature_record.get("integrated") or signature)
            match = sorted(set(successors))
            issues.append("deleted")
            if all(not entries[s].get("integrated") for s in gone.former_signatures):
                issues.append("no_successor_entry")
        roles = row["tf_role_proposed"]
        if roles not in ROLES:
            raise SystemExit(f"{accession}: unknown role {roles!r}")
        out.append(
            {
                "accession": accession,
                "db": row["db"],
                "source": row["source"],
                "name_user": row["name_user"],
                "tf_role_proposed": row["tf_role_proposed"],
                "tf_role": row["tf_role_proposed"],
                "flags": row["flags"],
                "rationale": row["rationale"],
                "curation_status": CONFIRMED,
                "interpro_release": INTERPRO_DATA_VERSION,
                "pfam_release": PFAM_RELEASE if row["db"] == "Pfam" else "",
                "status": status,
                "current_name": current_name,
                "entry_type": entry_type,
                "integrated_in": integrated,
                "pfam_clan": clan,
                "match_accessions": ";".join(match),
                "issues": ";".join(issues),
            }
        )
    return out


def te_rows(pfam: Mapping[str, Mapping[str, str]]) -> tuple[list[dict[str, str]], list[tuple[str, str, str]]]:
    kept, excluded = [], []
    for accession, family in sorted(pfam.items()):
        text = f"{family.get('DE', '')} {family.get('ID', '')}"
        if not TE_INCLUDE.search(text):
            continue
        why = next((reason for pattern, reason in TE_EXCLUDE if pattern.search(family.get("DE", ""))), None)
        if why:
            excluded.append((accession, family.get("DE", ""), why))
            continue
        kept.append(
            {
                "accession": accession,
                "pfam_id": family.get("ID", ""),
                "description": family.get("DE", ""),
                "pfam_type": family.get("TP", ""),
                "pfam_clan": family.get("CL", ""),
                "pfam_release": PFAM_RELEASE,
                "curation_status": "proposed",
            }
        )
    return kept, excluded


def write_tsv(path: Path, columns: Sequence[str], rows: Iterable[Mapping[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, columns, delimiter="\t", lineterminator="\n", extrasaction="raise")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


# --------------------------------------------------------------------------------------------------------------------
# The workbook and Shelest 2017's Table 1


def check_workbook(pack_rows: Sequence[Mapping[str, str]], workbook: Path) -> None:
    """The pack's TSV is the workbook: the same accessions and names, in the same order, in its two sheets."""
    sheets = read_workbook(workbook)
    from_workbook = [(entry.accession, entry.name) for entry in sheets]
    from_tsv = [(row["accession"], row["name_user"]) for row in pack_rows]
    if from_workbook != from_tsv:
        raise SystemExit("the pack's tf_domains.tsv is not the workbook's list (accessions, names or order differ)")


def shelest_table_1(xml: Path) -> list[tuple[str, str]]:
    text = xml.read_text(encoding="utf-8")
    table = re.search(r'<table-wrap id="T1".*?</table-wrap>', text, re.S)
    if table is None:
        raise SystemExit(f"{xml} holds no Table 1")
    rows = []
    for row in re.findall(r"<tr>(.*?)</tr>", table.group(0), re.S):
        cells = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", cell)).strip() for cell in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S)]
        if cells and re.fullmatch(r"IPR\d{6}", cells[0]):
            rows.append((cells[0], cells[1]))
    return rows


def shelest_text_mentions(xml: Path, accession: str) -> bool:
    return accession in xml.read_text(encoding="utf-8")


# --------------------------------------------------------------------------------------------------------------------
# The validation document


def _md(text: str) -> str:
    return str(text).replace("|", "\\|")


def validation_doc(
    rows: Sequence[Mapping[str, str]],
    table_1: Sequence[tuple[str, str]] | None,
    in_text: Mapping[str, bool],
    te_kept: Sequence[Mapping[str, str]],
    te_excluded: Sequence[tuple[str, str, str]],
    regulators: Sequence[Mapping[str, str]],
) -> str:
    by_role = {role: sum(1 for row in rows if row["tf_role"] == role) for role in ROLES}
    by_source = {source: sum(1 for row in rows if row["source"] == source) for source in ("Shelest2017", "MycoCosm")}
    lines = [
        "# The PI's transcription-factor list: validation (T276)",
        "",
        "Written by `src/funsuite_bgc_np/resources/tf/build_tf_resources.py` (card T276; board decision 39 asks for every",
        "validation issue to be written here). It checks the PI's list (`TFs_user_list_20260928.xlsx`, 189 accessions with",
        "the proposed roles of the annotation pack's `tf_domains.tsv`) against the InterPro and Pfam releases the genome-wide",
        f"InterProScan run of BGC Mining reads (InterPro {INTERPRO_DATA_VERSION}, Pfam {PFAM_RELEASE}: InterProScan 6.0.3.0's",
        "`entries.json` and `pfam_a.dat`). **Nothing was dropped**: every accession is in",
        "`src/funsuite_bgc_np/resources/tf/tf_domains.tsv` with the columns this page summarises. The transcription-factor",
        "annotator and `docs/bgc_annotate.md` §15 say how the list is used.",
        "",
        "## Roles",
        "",
        f"The roles are the PI's proposed ones, **confirmed as proposed** ({CONFIRMED_BY}): `tf_role` equals",
        "`tf_role_proposed` on every row and `curation_status` is `confirmed`.",
        "",
        "| | `dbd` | `coregulator` | `conditional` | all |",
        "|---|---|---|---|---|",
    ]
    for source, total in by_source.items():
        counts = [sum(1 for row in rows if row["source"] == source and row["tf_role"] == role) for role in ROLES]
        lines.append(f"| {source} | {' | '.join(map(str, counts))} | {total} |")
    lines.append(f"| all | {' | '.join(str(by_role[r]) for r in ROLES)} | {len(rows)} |")
    lines += ["", "Every `conditional` entry (it never makes a protein a transcription factor on its own):", ""]
    lines += ["| accession | list | name (the list's) | flags |", "|---|---|---|---|"]
    lines += [
        f"| {row['accession']} | {row['source']} | {_md(row['name_user'])} | {row['flags'] or '-'} |"
        for row in rows
        if row["tf_role"] == "conditional"
    ]
    deleted = [row for row in rows if row["status"] == "deleted"]
    lines += [
        "",
        f"## Accessions InterPro {INTERPRO_DATA_VERSION} no longer holds ({len(deleted)})",
        "",
        "Each was looked up in InterPro's own history (never from memory). A deleted entry matches through the",
        f"InterPro {INTERPRO_DATA_VERSION} entries that now integrate the member signatures it had, and through any of",
        "those signatures that no entry integrates (`match_accessions`); its role is the list's.",
        "",
        "| accession | the list's name | what happened | former signatures | matched through (`match_accessions`) | source |",
        "|---|---|---|---|---|---|",
    ]
    by_accession = {entry.accession: entry for entry in DELETED_ENTRIES}
    for row in deleted:
        gone = by_accession[row["accession"]]
        lines.append(
            f"| {row['accession']} | {_md(row['name_user'])} | {gone.removed} | {', '.join(gone.former_signatures)} | "
            f"{row['match_accessions'].replace(';', ', ')} | {_md(gone.source)} |"
        )
    no_successor = [row["accession"] for row in deleted if "no_successor_entry" in row["issues"].split(";")]
    if no_successor:
        lines += [
            "",
            f"**No successor entry:** {', '.join(no_successor)}. No InterPro {INTERPRO_DATA_VERSION} entry integrates its",
            "former signature, so the list entry matches that signature itself (a SUPERFAMILY model). This is the one",
            "reading of the list that is not an InterPro entry's; it is flagged here for the PI.",
        ]
    superfamilies = [row for row in rows if "homologous_superfamily" in row["issues"].split(";")]
    lines += [
        "",
        f"## Homologous superfamilies ({len(superfamilies)})",
        "",
        "The card makes a homologous-superfamily entry `conditional` by default; decision 39 confirmed the proposed roles,",
        "so each keeps its role. Those whose confirmed role is not `conditional` are flagged for the PI.",
        "",
        "| accession | current name | confirmed role | flags |",
        "|---|---|---|---|",
    ]
    lines += [
        f"| {row['accession']} | {_md(row['current_name'])} | {row['tf_role']}{' (flagged)' if row['tf_role'] != 'conditional' else ''} | {row['flags'] or '-'} |"
        for row in superfamilies
    ]
    renamed = [row for row in rows if "name_differs" in row["issues"].split(";")]
    lines += [
        "",
        f"## Names that differ from the current release ({len(renamed)})",
        "",
        "The list's name (`name_user`, kept verbatim) and the release's (`current_name`). A difference of case or of",
        "a trailing `*` is not one. The accession is what is matched; the names are for reading.",
        "",
        "| accession | the list's name | current name |",
        "|---|---|---|",
    ]
    lines += [f"| {row['accession']} | {_md(row['name_user'])} | {_md(row['current_name'])} |" for row in renamed]
    types: dict[tuple[str, str], int] = {}
    for row in rows:
        if row["status"] == "current":
            types[(row["db"], row["entry_type"])] = types.get((row["db"], row["entry_type"]), 0) + 1
    lines += [
        "",
        "## Entry types and Pfam clans",
        "",
        "| database | type | entries |",
        "|---|---|---|",
    ]
    lines += [f"| {db} | {kind} | {count} |" for (db, kind), count in sorted(types.items())]
    pfam_rows = [row for row in rows if row["db"] == "Pfam"]
    with_clan = [row for row in pfam_rows if row["pfam_clan"]]
    integrated_in_list = sorted(
        {row["accession"] for row in pfam_rows if row["integrated_in"] and any(r["accession"] == row["integrated_in"] for r in rows)}
    )
    pfam_renamed = sum(1 for row in pfam_rows if "name_differs" in row["issues"].split(";"))
    lines += [
        "",
        f"All {len(pfam_rows)} Pfam accessions are Pfam {PFAM_RELEASE} families; the description of {len(pfam_rows) - pfam_renamed}",
        f"is the list's name (case aside); {len(with_clan)} belong to a clan (`pfam_clan`, the clan accession of `pfam_a.dat`: the clan names",
        f"are not in the install). {len(integrated_in_list)} are integrated in an InterPro entry of the list (`integrated_in`):",
        "the annotator counts such a pair as one family on a protein and lists both entries.",
    ]
    families = tf_families(rows)
    mixed = [family for family in families if len({member["tf_role"] for member in family}) > 1]
    lines += ["", f"## One family, several roles ({len(mixed)})", ""]
    if mixed:
        lines += [
            "List entries the release ties into one family (a Pfam family integrated in a listed InterPro entry, or in the",
            "successor of a deleted one) whose roles differ. On a protein the family's role is the strongest role among the",
            "entries that matched it (`dbd`, then `coregulator`, then `conditional`); each entry keeps its own count.",
            "",
            "| family | entries (role) |",
            "|---|---|",
        ]
        for family in mixed:
            lines.append(
                f"| {family[0]['accession']} | " + ", ".join(f"{m['accession']} ({m['tf_role']})" for m in family) + " |"
            )
    else:
        lines.append("None.")
    lines += ["", "## The list and its sources", ""]
    if table_1 is not None:
        listed = {row["accession"]: row for row in rows if row["source"] == "Shelest2017"}
        in_table = dict(table_1)
        missing = [accession for accession in listed if accession not in in_table]
        absent = [accession for accession in in_table if accession not in listed]
        differs = [(a, in_table[a], listed[a]["name_user"]) for a in listed if a in in_table and in_table[a] != listed[a]["name_user"]]
        order = [a for a in listed if a in in_table] == [a for a in in_table if a in listed]
        lines += [
            "Shelest 2017 (Front. Genet. 8:53, doi:10.3389/fgene.2017.00053, PMID 28523015, CC BY), Table 1 \"TF-type",
            f"DNA-binding domains typically found in fungal species\": {len(table_1)} accessions; the list's Shelest2017",
            f"sheet holds {len(listed)}{', in the table' + chr(39) + 's order' if order else ', in another order'}.",
            "",
            f"- In the list and not in Table 1: {', '.join(missing) or 'none'}"
            + "".join(
                f" ({accession}: the paper's full text {'names it elsewhere' if in_text.get(accession) else 'does not name it'};"
                " its Table S9, \"List of DNA-binding domains used for the definition of TFs\", could not be fetched here, so"
                " the source of this entry is not verified)"
                for accession in missing
            ),
            f"- In Table 1 and not in the list: {', '.join(absent) or 'none'}",
            f"- Names the PI expanded or shortened ({len(differs)}): "
            + "; ".join(f"{a} \"{_md(t)}\" -> \"{_md(u)}\"" for a, t, u in differs),
        ]
    lines += [
        "- MycoCosm sheet: 109 Pfam families of MycoCosm's \"Transcription Factors\" view (JGI). The page the PI read was",
        "  not reached here (MycoCosm needs a login); every name is Pfam's own description, and Pfam is CC0.",
        "",
        "## Transposable-element families (`te_domains.tsv`)",
        "",
        "A `te_confusable` DBD does not make a protein a transcription factor when the protein also matches one of these",
        f"families. They are chosen by a recorded query, not by hand: {_md(TE_QUERY)}.",
        f"{len(te_kept)} families are kept; `curation_status` is `proposed` (the PI reviews the list). Left out by the",
        f"query's exclusions ({len(te_excluded)}):",
        "",
        "| accession | description | why |",
        "|---|---|---|",
    ]
    lines += [f"| {a} | {_md(d)} | {_md(w)} |" for a, d, w in te_excluded]
    included = [row for row in regulators if row["selection"] == "included"]
    excluded = [row for row in regulators if row["selection"] == "excluded"]
    lines += [
        "",
        "## Known regulators (`known_regulators.tsv`)",
        "",
        f"From the pack's seed names (card B02, lines 19-24), by a recorded rule: {_md(SELECTION_RULE)}. Each kept entry is",
        "pinned by accession, entry version, sequence version and sequence key (UniSave at that entry version);",
        "`funsuite setup --tools tf_known_regulators` downloads exactly those sequences and builds the DIAMOND database.",
        "",
        "| seed | class | kept | left out |",
        "|---|---|---|---|",
    ]
    for seed in SEEDS:
        kept = [row["uniprot_acc"] for row in included if row["seed"] == seed.name]
        out = [row["uniprot_acc"] for row in excluded if row["seed"] == seed.name]
        lines.append(f"| {seed.name} | {seed.regulator_class} | {len(kept)} ({', '.join(kept) or '-'}) | {len(out)} |")
    unsourced = [seed.name for seed in SEEDS if not any(row["seed"] == seed.name for row in included)]
    lines += [
        "",
        f"**Not sourced by the rule:** {', '.join(unsourced) or 'none'}. "
        + (
            "No reviewed entry carries experimental evidence in its FUNCTION comment: UniProt describes the protein as "
            "a regulator from other evidence. It is left out rather than added by hand; the PI may add it with a citation."
            if unsourced
            else ""
        ),
        "",
        "Left out, with the reason:",
        "",
        "| seed | accession | organism | reason |",
        "|---|---|---|---|",
    ]
    lines += [f"| {r['seed']} | {r['uniprot_acc']} | {_md(r['organism'])} | {_md(r['reason'])} |" for r in excluded]
    lines += [
        "",
        "## Licences",
        "",
        "Shelest 2017 is CC BY (Europe PMC's licence field of PMC5415576 and the article's licence statement). Pfam is",
        "CC0 (Pfam 38.0 release notes). InterPro's names and types are copied under InterPro's terms (\"This manual and",
        "the accompanying database may be copied and redistributed freely, without advance permission, provided that",
        "this Copyright statement is reproduced with each copy\", InterPro 110.0 release notes; the statement is in the",
        "resources' README). UniProtKB is CC BY 4.0; only accessions, versions, names and sequence keys are committed,",
        "never a sequence. The PI's workbook is project data.",
        "",
    ]
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--pack", required=True, type=Path, help="the pack's resources/tf directory")
    parser.add_argument("--interproscan", type=Path, default=None, help="the InterProScan 6 install (default: the managed one)")
    parser.add_argument("--cache", type=Path, default=Path("tf_build_cache"), help="where the UniProt answers are cached")
    parser.add_argument("--shelest-xml", type=Path, default=None, help="Europe PMC full text of PMC5415576 (optional)")
    args = parser.parse_args(argv)

    install = args.interproscan or interproscan_dir()
    entries = json.loads((install / "data" / "interpro" / INTERPRO_DATA_VERSION / "entries.json").read_text(encoding="utf-8"))
    pfam = read_pfam_dat(install / "data" / "pfam" / PFAM_RELEASE / "pfam_a.dat")
    with (args.pack / PACK_TSV).open(encoding="utf-8") as handle:
        pack_rows = list(csv.DictReader(handle, delimiter="\t"))
    workbook = HERE / WORKBOOK
    if hashlib.sha256(workbook.read_bytes()).digest() != hashlib.sha256((args.pack / WORKBOOK).read_bytes()).digest():
        raise SystemExit(f"{workbook} is not the pack's workbook")
    check_workbook(pack_rows, workbook)

    rows = validate(pack_rows, entries, pfam)
    if sum(1 for row in rows if row["tf_role"] == DBD) != 86 or len(rows) != 189:
        raise SystemExit("the list no longer has its 189 accessions and 86 dbd entries")
    write_tsv(HERE / "tf_domains.tsv", TF_DOMAIN_COLUMNS, rows)
    te_kept, te_excluded = te_rows(pfam)
    write_tsv(HERE / "te_domains.tsv", TE_DOMAIN_COLUMNS, te_kept)
    regulators = known_regulator_rows(args.cache)
    write_tsv(HERE / "known_regulators.tsv", KNOWN_REGULATOR_COLUMNS, regulators)
    table_1 = shelest_table_1(args.shelest_xml) if args.shelest_xml else None
    in_text = {row["accession"]: shelest_text_mentions(args.shelest_xml, row["accession"]) for row in rows} if args.shelest_xml else {}
    VALIDATION_DOC.write_text(validation_doc(rows, table_1, in_text, te_kept, te_excluded, regulators), encoding="utf-8")
    print(f"tf_domains.tsv {len(rows)} rows; te_domains.tsv {len(te_kept)}; known_regulators.tsv {len(regulators)} "
          f"({sum(1 for r in regulators if r['selection'] == 'included')} included)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
