"""The genome panel of T696's resistance calibration and its download (a maintainer helper of ``tests/benchmark/resistance_calibration.py``; never run by a pipeline).

The panel is **proposed**: the PI owes the held-out list T441 and T619 share and may replace this one (``resources/resistance/calibration_panel.yaml`` says so). The choice is made by the
rules below, not by convenience:

* never Af293 (``GCF_000002655.1`` is the project's regression fixture and ``CLAUDE.md`` forbids calibrating on it); *A. fumigatus* A1163 stands in wherever *A. fumigatus* is wanted;
* at least one genome of each Pezizomycotina class whose BUSCO dataset the lean install carries (Eurotiomycetes, Sordariomycetes, Dothideomycetes, Leotiomycetes), so that the lineage-set
  measurement (6) can be made on every class set;
* the documented producers of T693's panel where an annotated assembly exists (so measurements 2 and 3 share genomes), reference-quality assemblies with the assembly's own gene models (no Gene Prediction run);
* medium genomes (28 to 43 Mb), so that the whole panel is hours of one laptop and not days of a cluster.

Genomes are downloaded by a pinned accession (the version is part of it) from NCBI's FTP, checked against the ``md5checksums.txt`` the directory carries, and their sha256 is recorded.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import shutil
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

USER_AGENT = "FunSuite-BGC-NP"
DATASETS = "https://api.ncbi.nlm.nih.gov/datasets/v2/genome/accession/{accession}/dataset_report"
FTP = "https://ftp.ncbi.nlm.nih.gov/genomes/all/{db}/{p1}/{p2}/{p3}/"

#: The panel. ``roles``: m1b (the entries of MIBiG from this strain, measurement 1's full criterion), m2 (a documented producer of T693's panel), m3 (background yield, 4 and 6 follow from its rows),
#: m5 (the clinical markers of A. fumigatus), m6 (the lineage-set choice). ``why`` is the reason for the choice, stated.
PANEL: tuple[dict[str, Any], ...] = (
    {
        "accession": "GCF_000011425.1",
        "roles": ["m1b", "m2", "m3", "m6"],
        "why": "Eurotiomycetes reference strain; the producer of fellutamide B (T693 case PROTEASOME_BETA, MIBiG BGC0001399) and the strain of 22 curated MIBiG entries",
    },
    {
        "accession": "GCF_000149615.1",
        "roles": ["m1b", "m2", "m3", "m6"],
        "why": "Eurotiomycetes; the documented A. terreus producer of aspterric acid, citreoviridin and lovastatin (T693 cases DHAD, F1_ATPASE_BETA, HMGCR) and the strain of 18 curated MIBiG entries",
    },
    {
        "accession": "GCF_000226395.1",
        "roles": ["m1b", "m3", "m6"],
        "why": "Eurotiomycetes (Penicillium); the strain of 5 curated MIBiG entries; a second genus of the class beside Aspergillus",
    },
    {
        "accession": "GCF_000240135.3",
        "roles": ["m1b", "m3", "m6"],
        "why": "Sordariomycetes reference strain (the only Sordariomycetes class set of the lean install); the strain of 8 curated MIBiG entries",
    },
    {
        "accession": "GCF_000219625.1",
        "roles": ["m3", "m6"],
        "why": "Dothideomycetes reference strain at chromosome level (24 contigs); no curated MIBiG entry of its own, so it is a pure background genome",
    },
    {
        "accession": "GCF_000143535.2",
        "roles": ["m1b", "m3", "m6"],
        "why": "Leotiomycetes reference strain at chromosome level (18 contigs); the strain of the botrydial entry of MIBiG",
    },
    {
        "accession": "GCA_000150145.1",
        "roles": ["m1b", "m2", "m3", "m5", "m6"],
        "why": "Aspergillus fumigatus A1163 (CEA10), the clinical-marker genome of measurement 5 and the fumagillin producer (T693 case METAP2); NOT Af293, the project's regression fixture. GenBank only (no RefSeq copy)",
    },
    {
        "accession": "GCF_028827555.1",
        "roles": ["m2", "m3", "m6"],
        "why": "Penicillium brevicompactum, the mycophenolic acid producer (T693 case IMPDH, mpaF; MIBiG BGC0000104); the only annotated assembly with a RefSeq copy",
    },
    {
        "accession": "GCF_028828445.1",
        "roles": ["m2", "m3", "m6"],
        "why": "Penicillium paradoxum, the ligustrone A producer (T693 case RPL10, ligH); RefSeq-annotated, 6 contigs",
    },
    {
        "accession": "GCF_001204775.2",
        "roles": ["m2", "m3", "m6"],
        "why": "Aspergillus nomiae NRRL 13137, the source of the restricticin-cluster CYP51 of UniProt (T693 case CYP51); the only annotated assembly of a restricticin producer",
    },
    {
        "accession": "GCA_056320455.1",
        "roles": ["m2", "m3", "m6"],
        "why": "Cladosporium cladosporioides, the cladosporin producer species (T693 case LYSRS); the only annotated assembly of the species, and a second Dothideomycetes genome",
    },
)

#: Producers of T693's panel for which NO annotated assembly exists on NCBI on 2026-11-05 (the assembly has no gene models; a Gene Prediction would be a different measurement).
NOT_ANNOTATED: tuple[dict[str, str], ...] = (
    {"species": "Pezicula radicicola", "case": "FKS1 (prfks1a)", "assembly": "GCA_003008705.1", "reason": "the only assembly of the species has no gene annotation at NCBI"},
    {"species": "Aspergillus pseudoterreus", "case": "ALS (ptsB)", "assembly": "GCA_002927005.1", "reason": "the only assembly of the species has no gene annotation at NCBI"},
    {"species": "Tolypocladium inflatum", "case": "CYCLOPHILIN", "assembly": "GCA_000421905.1", "reason": "NRRL 8044's assembly (TinflatumV1) has no gene annotation at NCBI; its cyclophilin copies cannot be counted without gene models"},
    {"species": "Aspergillus sclerotiorum", "case": "CYP51 (resB, restricticin)", "assembly": "GCA_025592505.1", "reason": "the assemblies of the species have no gene annotation at NCBI"},
)


def say(message: str) -> None:
    print(message, flush=True)


def _get(url: str, *, retries: int = 4, timeout: int = 120) -> bytes:
    last: Exception | None = None
    for attempt in range(retries):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            last = exc
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"{url}: {last}")


def dataset_report(accession: str) -> dict[str, Any]:
    reports = json.loads(_get(DATASETS.format(accession=accession))).get("reports") or []
    if not reports or reports[0].get("accession") != accession:
        raise RuntimeError(f"NCBI Datasets has no report for exactly {accession}")
    return reports[0]


def ftp_directory(accession: str) -> str:
    """The FTP directory of an accession (``GCF_000011425.1_ASM1142v1``)."""
    db, rest = accession.split("_")
    number = rest.split(".")[0]
    url = FTP.format(db=db, p1=number[0:3], p2=number[3:6], p3=number[6:9])
    listing = _get(url).decode("utf-8", "replace")
    names = sorted({part.split('"')[0].rstrip("/") for part in listing.split('href="')[1:] if part.startswith(accession + "_")})
    if len(names) != 1:
        raise RuntimeError(f"{url}: expected one directory for {accession}, found {names}")
    return url + names[0] + "/"


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def md5_of(path: Path) -> str:
    digest = hashlib.md5()  # noqa: S324 - the integrity check NCBI's md5checksums.txt asks for, not a security use
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch_genome(accession: str, root: Path) -> dict[str, Any]:
    """Download ``accession``'s GenBank flat file into ``root/<accession>/``, check it against NCBI's md5, unpack it and return the record of what was fetched."""
    target = root / accession
    target.mkdir(parents=True, exist_ok=True)
    report = dataset_report(accession)
    directory = ftp_directory(accession)
    name = directory.rstrip("/").rsplit("/", 1)[1]
    checksums = {line.split()[1].lstrip("./"): line.split()[0] for line in _get(directory + "md5checksums.txt").decode().splitlines() if line.strip()}
    gz_name = f"{name}_genomic.gbff.gz"
    if gz_name not in checksums:
        raise RuntimeError(f"{directory} has no {gz_name}")
    gz_path = target / gz_name
    if not gz_path.is_file() or md5_of(gz_path) != checksums[gz_name]:
        say(f"  downloading {directory}{gz_name}")
        gz_path.write_bytes(_get(directory + gz_name, timeout=600))
    md5 = md5_of(gz_path)
    if md5 != checksums[gz_name]:
        raise RuntimeError(f"{gz_path}: md5 {md5} is not the {checksums[gz_name]} of md5checksums.txt")
    gbff = target / f"{accession}.gbff"
    with gzip.open(gz_path, "rb") as source, gbff.open("wb") as sink:
        shutil.copyfileobj(source, sink)
    organism = report.get("organism") or {}
    info = report.get("assembly_info") or {}
    stats = report.get("assembly_stats") or {}
    annotation = report.get("annotation_info") or {}
    return {
        "accession": accession,
        "assembly_name": info.get("assembly_name"),
        "organism": organism.get("organism_name"),
        "strain": (organism.get("infraspecific_names") or {}).get("strain"),
        "taxid": organism.get("tax_id"),
        "assembly_level": info.get("assembly_level"),
        "refseq_category": info.get("refseq_category"),
        "total_length_bp": stats.get("total_sequence_length"),
        "contigs": stats.get("number_of_contigs"),
        "annotation": annotation.get("name"),
        "protein_coding_genes": ((annotation.get("stats") or {}).get("gene_counts") or {}).get("protein_coding"),
        "ftp_directory": directory,
        "file": gz_name,
        "file_bytes": gz_path.stat().st_size,
        "md5": md5,
        "sha256": sha256_of(gz_path),
        "gbff_bytes": gbff.stat().st_size,
        "gbff_sha256": sha256_of(gbff),
    }


def fetch_panel(root: Path, accessions: list[str] | None = None) -> dict[str, dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for entry in PANEL:
        accession = entry["accession"]
        if accessions and accession not in accessions:
            continue
        say(f"{accession}")
        found[accession] = fetch_genome(accession, root)
        say(f"  {found[accession]['organism']} {found[accession]['assembly_name']}: {found[accession]['file_bytes']:,} bytes, md5 {found[accession]['md5']}")
    return found
