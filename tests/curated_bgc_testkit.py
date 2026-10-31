"""What the tests of the curated BGC reference tables share (T596): a small SYNTHETIC FunBGCs data repository (GenBank files written with
Biopython, a spreadsheet written as an xlsx zip, ``proteins.csv``), a stand-in for the installed ``refhits`` databases and a stand-in for
the DIAMOND process, which finds the proteins that are the same sequence.

The MIBiG side is the REAL fixture of T491 (``tests/fixtures/refhits/``: six entries of the 5.0rc1 archive) and its small NCBI Taxonomy
(``refhits_mibig_testkit``). Nothing here opens the network or needs ``funsuite setup``.

The synthetic world (proteins are invented sequences)::

    FBGC00001  3 genes (PA PB PC), GenBank, taxon 330879     <-> BGC0003307  (PA PB PC)            same_locus
    FBGC00002  2 genes (PC PD),    GenBank, no taxon      <-> BGC0000355 (PD PE), BGC0003307    overlapping_locus (x2, a tie)
    FBGC00003  2 genes (PX PY),    no GenBank record      no counterpart
    FBGC00004  2 genes, one with an internal stop in both the GenBank record and proteins.csv
    FPROT00001 one protein (an FPROT row is not a cluster)
"""

from __future__ import annotations

import csv
import email.message
import email.utils
import hashlib
import io
import json
import shutil
import tarfile
import urllib.error
import urllib.parse
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import CompoundLocation, FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np.annotation_contract import NoUsableTranslation, sequence_key
from funsuite_bgc_np.curated_bgc import funbgcs, pubchem
from funsuite_bgc_np.curated_bgc.records import FunbgcsCluster, MibigEntry
from funsuite_bgc_np.refhits_db import PinnedFile

PA = "MKLVAAGTPQRSTNDEFGHIKLMNPQRSTVWYAC" * 2
PB = "MSTNQPRLKVAGGHEDCYWFIMNKTSRQPLAVVG" * 2
PC = "MAAAGGGPPPLLLKKKRRRSSSTTTNNNQQQEEEDD" * 2
PD = "MHHHKKKRRRDDDEEECCCWWWYYYFFFIIILLLVVV" * 2
PE = "MPEPTIDEPEPTIDEQWERTYIPASDFGHKLCVBNM" * 2
PX = "MQQWWEERRTTYYUUIIOOPPAASSDDFFGGHHJJKK" * 2
PY = "MVVLLIIKKRRSSTTNNQQEEDDGGAAPPCCFFYYWW" * 2
PZ_STOP = "MKLVAAGTPQ*RSTNDEFGHIKLMNPQRSTVWYAC"
#: Two other proteins that FBGC00004 and the divergence test use.
PQ = "MRRRKKKLLLNNNDDDEEEQQQTTTSSSPPPAAAGGG" * 2
PQ2 = "MTTTSSSPPPAAAGGGRRRKKKLLLNNNDDDEEEQQQ" * 2


def write_genbank(path: Path, entry: str, length: int, genes: list[dict[str, Any]], taxid: int | None = None, organism: str = "Fictomyces alpha") -> None:
    """A GenBank record written by Biopython: ``genes`` are dicts with ``exons`` (0-based half-open parts), ``strand``, ``translation`` and
    optional ``gene``, ``label``, ``locus_tag``, ``product``, ``protein_id``, ``pseudogene``."""
    record = SeqRecord(Seq("A" * length), id=entry, name=entry, description="synthetic", annotations={"molecule_type": "DNA"})
    source_qualifiers: dict[str, Any] = {"organism": [organism], "mol_type": ["genomic DNA"]}
    if taxid is not None:
        source_qualifiers["db_xref"] = [f"taxon:{taxid}"]
    record.features.append(SeqFeature(FeatureLocation(0, length, strand=1), type="source", qualifiers=source_qualifiers))
    for gene in genes:
        strand = gene["strand"]
        parts = [FeatureLocation(a, b, strand=strand) for a, b in gene["exons"]]
        location = parts[0] if len(parts) == 1 else CompoundLocation(parts if strand == 1 else parts[::-1])
        qualifiers: dict[str, Any] = {"translation": [gene["translation"]], "codon_start": ["1"]}
        for key in ("gene", "label", "locus_tag", "product", "protein_id"):
            if gene.get(key):
                qualifiers[key] = [gene[key]]
        if gene.get("pseudogene"):
            qualifiers["pseudogene"] = ["unitary"]
        record.features.append(SeqFeature(location, type="CDS", qualifiers=qualifiers))
    with path.open("w", encoding="utf-8") as handle:
        SeqIO.write(record, handle, "genbank")


def write_xlsx(path: Path, rows: list[tuple[str, str, str, str, str]]) -> None:
    """A minimal ``fungal_BGCs.xlsx`` in the layout the pinned file has: two header rows, then ``(entry, metabolite, organism,
    PubMed id, DOI)`` rows (shared strings, one sheet)."""
    strings: list[str] = []

    def string(text: str) -> int:
        if text not in strings:
            strings.append(text)
        return strings.index(text)

    def row(number: int, cells: dict[str, str | None]) -> str:
        inner = "".join(f'<c r="{column}{number}" t="s"><v>{string(text)}</v></c>' for column, text in cells.items() if text)
        return f'<row r="{number}">{inner}</row>'

    sheet_rows = [
        row(1, {"A": "FBGC/FPROT no.", "B": "Representative metabolite", "C": "Organism", "D": "Primary reference"}),
        row(2, {"D": "PubMed ID", "E": "DOI"}),
    ]
    sheet_rows += [row(3 + i, dict(zip("ABCDE", values, strict=True))) for i, values in enumerate(rows)]
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    sheet = f'<?xml version="1.0"?><worksheet xmlns="{main}"><sheetData>{"".join(sheet_rows)}</sheetData></worksheet>'
    items = "".join("<si><t>" + s + '</t><phoneticPr fontId="1"/></si>' for s in strings)
    shared = f'<?xml version="1.0"?><sst xmlns="{main}">{items}</sst>'
    workbook = f'<?xml version="1.0"?><workbook xmlns="{main}"><sheets><sheet name="Sheet1" sheetId="1"/></sheets></workbook>'
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("xl/workbook.xml", workbook)
        archive.writestr("xl/sharedStrings.xml", shared)
        archive.writestr("xl/worksheets/sheet1.xml", sheet)


def write_proteins_csv(path: Path, rows: list[tuple[str, str, str, str, str, str]]) -> None:
    """``proteins.csv`` in the pinned layout: ``(PROT id, protein name, organism, entry, metabolite, sequence)``; the gene number is the
    entry's row count, written as a float as the pinned file does."""
    counts: dict[str, int] = {}
    for row in rows:
        counts[row[3]] = counts.get(row[3], 0) + 1
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(funbgcs.PROTEINS_COLUMNS)
        for index, (prot, name, organism, entry, metabolite, sequence) in enumerate(rows):
            writer.writerow([index, prot, name, organism, entry, metabolite, sequence, f"{float(counts[entry])}"])


def synthetic_repository(directory: Path) -> dict[str, Path]:
    """The synthetic data repository of the module docstring under ``directory`` (``fungal_BGCs/FBGC/*.gb``, ``fungal_BGCs/fungal_BGCs.xlsx``,
    ``LICENSE``) and its ``proteins.csv``; returns ``{"repo": ..., "proteins": ...}``."""
    repo = directory / "repo"
    (repo / "fungal_BGCs" / "FBGC").mkdir(parents=True)
    (repo / "LICENSE").write_text("MIT License (synthetic)\n", encoding="utf-8")
    write_genbank(
        repo / "fungal_BGCs" / "FBGC" / "FBGC00001.gb",
        "FBGC00001",
        400,
        [
            {"exons": [(0, 30), (40, 90)], "strand": -1, "translation": PA, "gene": "gliT", "label": "gliT", "product": "reductase", "protein_id": "AAW00001.1"},
            {"exons": [(100, 160)], "strand": 1, "translation": PB, "label": "gliF", "locus_tag": "L2"},
            {"exons": [(200, 300)], "strand": 1, "translation": PC, "gene": "gliZ", "protein_id": "AAW00003.1", "pseudogene": True},
        ],
        taxid=330879,
        organism="Aspergillus fumigatus",
    )
    write_genbank(
        repo / "fungal_BGCs" / "FBGC" / "FBGC00002.gb",
        "FBGC00002",
        300,
        [
            {"exons": [(10, 70)], "strand": 1, "translation": PC, "label": "a"},
            {"exons": [(90, 150)], "strand": -1, "translation": PD, "label": "b"},
        ],
    )
    write_genbank(
        repo / "fungal_BGCs" / "FBGC" / "FBGC00004.gb",
        "FBGC00004",
        300,
        [
            {"exons": [(10, 70)], "strand": 1, "translation": PQ, "label": "q"},
            {"exons": [(90, 150)], "strand": 1, "translation": PZ_STOP, "label": "stop"},
        ],
    )
    write_xlsx(
        repo / "fungal_BGCs" / "fungal_BGCs.xlsx",
        [
            ("FBGC00001", "gliotoxin", "Aspergillus fumigatus Af293", "15979823", "10.1016/x"),
            ("FBGC00002", "someotoxin B", "Fictomyces beta", "na", "10.1016/y"),
            ("FBGC00004", "stopomycin", "Fictomyces beta", "12345678", "10.1016/z"),
            ("FPROT00001", "single", "Otherus gamma", "87654321", "10.1016/w"),
        ],
    )
    proteins = directory / "proteins.csv"
    write_proteins_csv(
        proteins,
        [
            ("PROT000001", "reductase GliT", "Aspergillus fumigatus Af293", "FBGC00001", "gliotoxin A", PA),
            ("PROT000002", "P450 GliF", "Aspergillus fumigatus Af293", "FBGC00001", "gliotoxin A", PB),
            ("PROT000003", "regulator GliZ", "Aspergillus fumigatus Af293", "FBGC00001", "gliotoxin A", PC),
            ("PROT000004", "enzyme A", "Fictomyces beta", "FBGC00002", "someotoxin", PC),
            ("PROT000005", "enzyme B", "Fictomyces beta", "FBGC00002", "someotoxin", PD),
            ("PROT000006", "enzyme X", "Otherus gamma", "FBGC00003", "xmycin", PX),
            ("PROT000007", "enzyme Y", "Otherus gamma", "FBGC00003", "xmycin", PY),
            ("PROT000008", "enzyme Q", "Fictomyces beta", "FBGC00004", "stopomycin", PQ),
            ("PROT000009", "enzyme stop", "Fictomyces beta", "FBGC00004", "stopomycin", PZ_STOP),
            ("PROT000010", "single protein", "Otherus gamma", "FPROT00001", "single", PE),
        ],
    )
    return {"repo": repo, "proteins": proteins}


def data_pins_of(repo: Path) -> list[PinnedFile]:
    """Per-file pins of a (synthetic) repository: what ``funbgcex_data_<commit>.tsv`` holds for the real one."""
    pins = []
    for path in sorted(p for p in repo.rglob("*") if p.is_file()):
        data = path.read_bytes()
        pins.append(PinnedFile(path.relative_to(repo).as_posix(), "file://unused", len(data), hashlib.sha256(data).hexdigest()))
    return pins


def tar_of(repo: Path, target: Path, top: str = "funbgcex-data-0123456789abcdef") -> None:
    """The repository as the commit's source archive is shaped: ``tar.gz`` with one top directory."""
    with tarfile.open(target, "w:gz") as archive:
        for path in sorted(p for p in repo.rglob("*") if p.is_file()):
            archive.add(path, arcname=f"{top}/{path.relative_to(repo).as_posix()}")


def install_refhits(root: Path, mibig: dict[str, list[tuple[str, str]]], funbgcs_rows: list[tuple[str, str, str]], protein_source: str = "mibig_4.0_fasta") -> Path:
    """The installed ``refhits`` directory as far as the tables read it. ``mibig``: entry -> ``(protein id, sequence)``;
    ``funbgcs_rows``: ``(PROT id, entry, sequence)`` of the proteins the funbgcs database holds."""
    root.mkdir(parents=True, exist_ok=True)
    with (root / "mibig.faa").open("w") as faa, (root / "mibig.refs.tsv").open("w") as refs:
        for entry in sorted(mibig):
            for protein, sequence in mibig[entry]:
                ref_id = f"{entry}:{protein}"
                faa.write(f">{ref_id}\n{sequence}\n")
                meta = {"mibig_accession": entry, "source_details": {"protein_source": protein_source}}
                refs.write(f"{ref_id}\t{json.dumps(meta)}\n")
    with (root / "funbgcs.faa").open("w") as faa, (root / "funbgcs.refs.tsv").open("w") as refs:
        for prot, entry, sequence in funbgcs_rows:
            faa.write(f">{prot}\n{sequence}\n")
            refs.write(f"{prot}\t{json.dumps({'source_details': {'funbgcs_entry': entry}})}\n")
    for name in ("mibig.dmnd", "funbgcs.dmnd"):
        (root / name).write_bytes(b"dmnd")
    databases = {}
    for key in ("mibig", "funbgcs"):
        databases[key] = {
            "release": "x",
            "entries": 1,
            "fasta_sha256": hashlib.sha256((root / f"{key}.faa").read_bytes()).hexdigest(),
            "refs_sha256": hashlib.sha256((root / f"{key}.refs.tsv").read_bytes()).hexdigest(),
        }
    (root / "manifest.json").write_text(json.dumps({"builder_version": "4", "diamond_version": "2.2.8", "databases": databases}), encoding="utf-8")
    return root


def exact_match_search(database: Path, query: Path, parameters: Any, threads: int, limit: Any) -> list[dict[str, Any]]:
    """A stand-in for the DIAMOND PROCESS only: a hit (identity 100, both coverages 100) for every query and subject that are the same
    sequence. ``database`` is the prefix of ``<prefix>.faa`` in the stand-in refhits directory."""
    subjects: dict[str, list[str]] = {}
    for ref_id, sequence in _fasta(database.with_suffix(".faa")):
        subjects.setdefault(sequence, []).append(ref_id)
    hits = []
    for ref_id, sequence in _fasta(query):
        for subject in subjects.get(sequence, ()):
            hits.append({"qseqid": ref_id, "sseqid": subject, "pident": 100.0, "length": len(sequence), "qlen": len(sequence), "slen": len(sequence),
                         "qstart": 1, "qend": len(sequence), "sstart": 1, "send": len(sequence), "evalue": 0.0, "bitscore": 500.0, "qcovhsp": 100.0, "scovhsp": 100.0})
    hits.sort(key=lambda hit: (hit["qseqid"], hit["sseqid"]))
    return hits


def _fasta(path: Path) -> list[tuple[str, str]]:
    from funsuite_bgc_np.curated_bgc.crosswalk import iter_fasta

    return list(iter_fasta(path))


def refhits_for_the_synthetic_world(root: Path, repository: dict[str, Path]) -> Path:
    """``refhits`` for the synthetic repository and the fixture's MIBiG entries: BGC0003307 holds PA PB PC, BGC0000355 PD PE."""
    rows = funbgcs.read_proteins_csv(repository["proteins"])
    usable = []
    for row in rows:
        try:
            sequence_key(row.sequence)
        except NoUsableTranslation:  # an internal stop: refhits leaves the protein out
            continue
        usable.append((row.prot_id, row.entry, row.sequence))
    return install_refhits(
        root,
        {"BGC0003307": [("AAA1.1", PA), ("AAA2.1", PB), ("AAA3.1", PC)], "BGC0000355": [("BBB1.1", PD), ("BBB2.1", PE)]},
        usable,
    )


def kcb_for_the_synthetic_world(antismash_root: Path) -> Path:
    """A KnownClusterBlast 5.0 build (T625) for the synthetic MIBiG entries, in the real header format: BGC0003307's three genes lie in the REVERSE of the order ``refhits`` lists them (PC first by position)
    and carry locus tags where refhits has protein ids (so the genes are tied by sequence); BGC0000355 has no record."""
    directory = antismash_root / "knownclusterblast" / "5.0"
    directory.mkdir(parents=True)
    genes = [("PC", "SYN_0003", 11, 1000, "+", PC), ("PB", "SYN_0002", 1501, 2500, "-", PB), ("PA", "SYN_0001", 3001, 4000, "+", PA)]
    text = "".join(f">BGC0003307.1|c1|{a}-{b}|{strand}|{locus}|{name}|{locus}\n{sequence}\n" for name, locus, a, b, strand, sequence in genes)
    (directory / "proteins.fasta").write_text(text, encoding="utf-8")
    manifest = {
        "release_label": "5.0rc1 (pre-release)",
        "database_version": "5.0",
        "builder_version": "1",
        "files": {"proteins.fasta": {"size": len(text), "sha256": hashlib.sha256(text.encode()).hexdigest()}},
    }
    (directory / "funsuite_kcb_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return directory


def copy_fetch(urls: dict[str, Path]):
    """A ``fetch(url, target)`` that copies the file ``urls`` names for the URL (what a download returns: its size and sha256)."""

    def fetch(url: str, target: Path) -> tuple[int, str]:
        if url not in urls:
            raise RuntimeError(f"OFFLINE: {url} is not served")
        shutil.copyfile(urls[url], target)
        data = target.read_bytes()
        return len(data), hashlib.sha256(data).hexdigest()

    return fetch



# --------------------------------------------------------------------------------------------------------------------
# PubChem (T597): recorded answers replayed through the REAL client

#: Real PUG-REST answers, recorded by ``tests/fixtures/curated_bgc/record_pubchem.py`` (see its docstring for what each is for).
PUBCHEM_FIXTURES = Path(__file__).parent / "fixtures" / "curated_bgc" / "pubchem"
#: The answer PUG-REST gives to a name it does not know (the recorded 404 of ``prelucilactaene A``), served for every other name nobody recorded.
UNKNOWN_NAME = pubchem.PubchemRequest(pubchem.KIND_NAME, "prelucilactaene A")


class _Answer:
    """What ``urllib.request.urlopen`` returns: a context manager with ``status``, ``headers`` and ``read()``."""

    def __init__(self, status: int, body: str, day: str) -> None:
        self.status = status
        self.headers = email.message.Message()
        self.headers["Date"] = email.utils.format_datetime(datetime.fromisoformat(day).replace(hour=12, tzinfo=timezone.utc), usegmt=True)
        self._body = body.encode("utf-8")

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> _Answer:
        return self

    def __exit__(self, *exc: Any) -> None:
        return None


class RecordedPubchem:
    """A stand-in for the NETWORK only: ``urlopen`` of the PubChem client, answering from the recorded files. A name nobody recorded is
    answered like an unknown name (HTTP 404, the recorded fault); a CID nobody recorded is a failure of the test."""

    def __init__(self, directory: Path = PUBCHEM_FIXTURES, unknown_names_are_404: bool = True) -> None:
        self.cache = pubchem.PubchemCache(directory)
        self.unknown_names_are_404 = unknown_names_are_404
        self.requests: list[pubchem.PubchemRequest] = []

    @staticmethod
    def parse(url: str) -> pubchem.PubchemRequest:
        parts = url.split("/compound/", 1)[1].split("/")
        return pubchem.PubchemRequest(parts[0], urllib.parse.unquote(parts[1]))

    def __call__(self, http_request: Any, timeout: float | None = None) -> _Answer:
        request = self.parse(http_request.full_url)
        self.requests.append(request)
        recorded = self.cache.get(request)
        if recorded is None:
            if request.kind == pubchem.KIND_CID or not self.unknown_names_are_404:
                raise AssertionError(f"no recorded PubChem answer for {request.kind} {request.query!r}")
            recorded = self.cache.get(UNKNOWN_NAME)
            assert recorded is not None
        if recorded.http_status == 200:
            return _Answer(200, recorded.body, recorded.retrieved)
        raise urllib.error.HTTPError(http_request.full_url, recorded.http_status, "recorded", _Answer(recorded.http_status, recorded.body, recorded.retrieved).headers, io.BytesIO(recorded.body.encode("utf-8")))


def recorded_client(opener: RecordedPubchem | None = None) -> pubchem.PubchemClient:
    """The real :class:`~funsuite_bgc_np.curated_bgc.pubchem.PubchemClient` over :class:`RecordedPubchem`, with no waiting."""
    clock = iter(range(10**9))
    return pubchem.PubchemClient(opener=opener or RecordedPubchem(), sleep=lambda seconds: None, monotonic=lambda: float(next(clock)))


def mibig_entry(accession: str, compounds: list[dict[str, Any]], status: str = "active", fungal: bool = True) -> MibigEntry:
    """A synthetic MIBiG entry (only the fields the compound table reads)."""
    return MibigEntry.from_dict(
        {
            "accession": accession,
            "version": "1",
            "status": status,
            "taxon": {"name": "Aspergillus fumigatus Af293" if fungal else "Streptomyces sp.", "taxid": 330879, "taxid_current": 330879, "fungal": fungal},
            "compounds": compounds,
        }
    )


def funbgcs_cluster(fbgc_id: str, metabolite: str | None, representative: str | None = None) -> FunbgcsCluster:
    """A synthetic FunBGCs entry (only the names the compound table reads)."""
    return FunbgcsCluster.from_dict(
        {"fbgc_id": fbgc_id, "metabolite": metabolite, "representative_metabolite": representative, "position_basis": "proteins_csv_order"}
    )


# --------------------------------------------------------------------------------------------------------------------
# NCBI nuccore records of the retired entries (T609): synthetic records whose nucleotides really translate to the proteins

_CODON = {
    "A": "GCT", "R": "CGT", "N": "AAT", "D": "GAT", "C": "TGT", "Q": "CAA", "E": "GAA", "G": "GGT", "H": "CAT", "I": "ATT",
    "L": "CTT", "K": "AAA", "M": "ATG", "F": "TTT", "P": "CCT", "S": "TCT", "T": "ACT", "W": "TGG", "Y": "TAT", "V": "GTT",
}  # fmt: skip


def nuccore_text(accession: str, genes: list[tuple[str, str]], length: int | None = None, recorded: dict[str, str] | None = None) -> str:
    """The GenBank text NCBI would serve for ``accession`` (an accession.version): one CDS for each ``(protein_id, protein)``, back-translated
    with one codon per residue and a stop codon, so :func:`funsuite_bgc_np.ncbi_nuccore.locus_proteins` translates it to the protein again."""
    dna = ""
    features = []
    for protein_id, protein in genes:
        start = len(dna)
        dna += "".join(_CODON[residue] for residue in protein) + "TAA" + "AGC"
        features.append(
            SeqFeature(
                FeatureLocation(start, start + 3 * len(protein) + 3, strand=1),
                type="CDS",
                qualifiers={"protein_id": [protein_id], "locus_tag": [f"LT_{protein_id}"], "translation": [(recorded or {}).get(protein_id, protein)], "codon_start": ["1"], "product": [f"product of {protein_id}"]},
            )
        )
    if length is not None:
        dna = (dna + "A" * length)[:length]
    record = SeqRecord(Seq(dna), id=accession, name=accession.split(".")[0], description="synthetic", annotations={"molecule_type": "DNA"})
    record.features = features
    handle = io.StringIO()
    SeqIO.write(record, handle, "genbank")
    return handle.getvalue()


#: The locus of the fixture's retired entry BGC0001613 (``MF504019.1``, no coordinates): three genes: FBGC00004's PQ, FBGC00002's PD and FBGC00001's PA.
RETIRED_RECORDS: dict[str, list[tuple[str, str]]] = {"MF504019.1": [("RET1.1", PQ), ("RET2.1", PD), ("RET3.1", PA)]}


class FakeNuccoreClient:
    """The NCBI E-utilities client of the tests: serves :data:`RETIRED_RECORDS` by accession, answers 404 for any other and remembers the requests."""

    def __init__(self, records: dict[str, list[tuple[str, str]]] | None = None) -> None:
        self.records = RETIRED_RECORDS if records is None else records
        self.asked: list[tuple[str, int | None, int | None]] = []
        self.requests = 0

    def fetch(self, accession: str, start: int | None = None, stop: int | None = None) -> str:
        from funsuite_bgc_np.ncbi_nuccore import NuccoreError

        self.asked.append((accession, start, stop))
        self.requests += 1
        if accession not in self.records:
            raise NuccoreError(f"NCBI answered 404 to https://eutils.example/efetch?id={accession}&email=someone@example.org", 404)
        return nuccore_text(accession, self.records[accession])
