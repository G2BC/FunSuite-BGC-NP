"""Trim a real characterized-reference installation, a real ``reference_homology`` run and the four pinned sources to
the fixture of the annotator (T270).

Usage (from the repository root, with the funsuite package importable)::

    python tests/fixtures/annotation/reference_homology/trim_refhits_fixture.py \
        <results>/<sample> <refhits asset root> <downloads dir> tests/fixtures/annotation/reference_homology

``<results>/<sample>`` holds the BGC Mining report, its GenBank and a ``funsuite bgc-annotate`` run with
``reference_homology`` (``bgc_annotate/raw/reference_homology/<chunk>/diamond_<db>.tsv``); the asset root is what
``funsuite setup --tools refhits`` built (``<db>.refs.tsv``); ``<downloads dir>`` holds the pinned source files
(``mibig_json_4.0.tar.gz``, ``mibig_gbk_4.0.tar.gz``, ``mibig_prot_seqs_4.0.fasta``, ``mite_data-1.32.zip``,
``uniprot_sprot_fungi.dat.gz``, ``proteins.csv``, ``LICENSE``), each checked against its pin.

The fixture keeps (README.md says why each one):

* ``proteins.fasta``: the proteins of :data:`KEEP`, named by locus tag, as the BGC Mining GenBank gives them;
* ``diamond_<db>.tsv``: DIAMOND's own rows for those proteins (queries named by sequence key), unchanged;
* ``refs/<db>.refs.tsv``: the installed metadata of every reference those rows name, unchanged;
* ``sources/``: a few records of each pinned source, unchanged, in the source's own layout (MIBiG: entries of the JSON
  archive, the GenBank records cut after their ORGANISM block, the FASTA records of those entries; MITE: entries, FASTA
  files and ``summary.csv`` rows in the release's directory layout; Swiss-Prot: whole flat-file entries; FunBGCs: rows of
  ``proteins.csv`` and the repository's ``LICENSE``).

The same input gives the same bytes (archives are written with fixed times and owners).
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import re
import sys
import tarfile
import zipfile
from pathlib import Path

from funsuite_bgc_np import refhits_db as refdb
from funsuite_bgc_np.bgc_annotate import load_scope

#: Nine BGC proteins of A. fumigatus Af293 chromosome 6 (README.md says what each one shows).
KEEP = (
    "AFUA_6G00330",
    "AFUA_6G00400",
    "AFUA_6G03520",
    "AFUA_6G08560",
    "AFUA_6G09630",
    "AFUA_6G09760",
    "AFUA_6G12080",
    "AFUA_6G13950",
    "AFUA_6G14030",
)
#: MIBiG entries: fumiquinazoline (fungal, functions with evidence), a bacterial entry whose function carries no
#: evidence, and a pending entry (left out by the parser).
MIBIG_ENTRIES = ("BGC0000355",)
#: MITE entries: AviG2 (bacterial, knock-out studies), PaAT-1 (fungal, inference only), the first fungal entry with an
#: experimental code, and a retired entry.
MITE_ENTRIES = ("MITE0000001", "MITE0000511")
#: Swiss-Prot entries: GliZ (FUNCTION with ECO:0000269), NRPS9 (no experimental evidence).
SWISSPROT_ENTRIES = ("Q4WMK0", "Q4WMK2")
#: FunBGCs rows: Pyr1 and Pyr2, PtsG, PaAT-2.
FUNBGCS_ROWS = ("PROT000001", "PROT000002", "PROT005780", "PROT003530")
MTIME = 1760000000  # fixed archive member time (2025-10-09)


def _check(path: Path, pinned: refdb.PinnedFile) -> Path:
    data = path.read_bytes()
    if len(data) != pinned.size or hashlib.sha256(data).hexdigest() != pinned.sha256:
        raise SystemExit(f"{path} is not the pinned {pinned.name}")
    return path


def _tar(members: list[tuple[str, bytes]], gz: bool) -> bytes:
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as tar:
        for name, data in members:
            info = tarfile.TarInfo(name)
            info.size, info.mtime, info.uid, info.gid, info.uname, info.gname, info.mode = len(data), MTIME, 0, 0, "", "", 0o644
            tar.addfile(info, io.BytesIO(data))
    data = raw.getvalue()
    return gzip.compress(data, mtime=0) if gz else data


def _zip(members: list[tuple[str, bytes]]) -> bytes:
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in members:
            info = zipfile.ZipInfo(name, date_time=(2025, 10, 9, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, data)
    return raw.getvalue()


def mibig_sources(downloads: Path, out: Path) -> None:
    pins = {p.name: p for p in refdb.MIBIG.files}
    entries: dict[str, bytes] = {}
    statuses: dict[str, str] = {}
    with tarfile.open(_check(downloads / "mibig_json_4.0.tar.gz", pins["mibig_json_4.0.tar.gz"]), "r:*") as archive:
        for member in archive:
            if member.isfile() and member.name.endswith(".json"):
                data = archive.extractfile(member).read()  # type: ignore[union-attr]
                entry = json.loads(data)
                entries[member.name] = data
                statuses[entry["accession"]] = entry["status"]
    by_accession = {json.loads(data)["accession"]: name for name, data in entries.items()}
    chosen = list(MIBIG_ENTRIES)
    # a bacterial active entry whose function list carries an empty evidence list (sorted: the first)
    for accession in sorted(by_accession):
        entry = json.loads(entries[by_accession[accession]])
        annotations = (entry.get("genes") or {}).get("annotations") or []
        if entry["status"] == "active" and any(f.get("evidence") == [] for a in annotations for f in a.get("functions") or []):
            chosen.append(accession)
            break
    chosen.append(min(a for a, s in statuses.items() if s == "pending"))
    (out / "mibig_json_4.0.tar.gz").write_bytes(_tar([(by_accession[a], entries[by_accession[a]]) for a in chosen], gz=False))
    gbk: list[tuple[str, bytes]] = []
    with tarfile.open(_check(downloads / "mibig_gbk_4.0.tar.gz", pins["mibig_gbk_4.0.tar.gz"]), "r:*") as archive:
        for member in archive:
            if member.isfile() and Path(member.name).stem in chosen:
                text = archive.extractfile(member).read().decode("utf-8")  # type: ignore[union-attr]
                match = re.search(r"\n  ORGANISM  [^\n]*\n(?: {12}[^\n]*\n)+", text)
                assert match is not None
                gbk.append((member.name, (text[: match.end()] + "//\n").encode("utf-8")))
    (out / "mibig_gbk_4.0.tar.gz").write_bytes(_tar(sorted(gbk), gz=True))
    records = []
    with _check(downloads / "mibig_prot_seqs_4.0.fasta", pins["mibig_prot_seqs_4.0.fasta"]).open(encoding="utf-8") as handle:
        keep = False
        for line in handle:
            if line.startswith(">"):
                keep = line[1:].split(".")[0] in chosen
            if keep:
                records.append(line)
    (out / "mibig_prot_seqs_4.0.fasta").write_text("".join(records), encoding="utf-8")


def mite_sources(downloads: Path, out: Path) -> None:
    path = _check(downloads / "mite_data-1.32.zip", refdb.MITE.files[0])
    members: list[tuple[str, bytes]] = []
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        summary_name = next(n for n in names if n.endswith("mite_data/metadata/summary.csv"))
        summary = list(csv.DictReader(io.TextIOWrapper(archive.open(summary_name), encoding="utf-8")))
        chosen = list(MITE_ENTRIES)
        chosen.append(next(r["accession"] for r in summary if r["kingdom"] == "Fungi" and r["status"] == "active" and r["accession"] not in chosen))
        chosen.append(next(r["accession"] for r in summary if r["status"] == "retired"))
        prefix = summary_name[: -len("mite_data/metadata/summary.csv")]
        for accession in chosen:
            for sub, suffix in (("data", ".json"), ("fasta", ".fasta")):
                name = f"{prefix}mite_data/{sub}/{accession}{suffix}"
                if name in names:
                    members.append((name, archive.read(name)))
        rows = [r for r in summary if r["accession"] in chosen]
        text = io.StringIO()
        writer = csv.DictWriter(text, fieldnames=list(summary[0].keys()), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        members.append((summary_name, text.getvalue().encode("utf-8")))
    (out / "mite_data-1.32.zip").write_bytes(_zip(sorted(members)))


def swissprot_sources(downloads: Path, out: Path) -> None:
    path = _check(downloads / "uniprot_sprot_fungi.dat.gz", refdb.SWISSPROT_FUNGI.files[0])
    chosen = list(SWISSPROT_ENTRIES)
    found: dict[str, str] = {}
    ec_only: str | None = None
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        for entry in refdb._swissprot_entries(handle):
            accession = entry["AC"][0].split(";")[0].strip()
            reference = refdb.swissprot_reference(entry)
            text = "".join(entry["_raw"]) + "//\n"
            basis = reference.meta["experimental_basis"] if reference else []
            if accession in chosen:
                found[accession] = text
            elif ec_only is None and basis and "Swiss-Prot FUNCTION with ECO:0000269" not in basis:
                ec_only, found[accession] = accession, text
    order = [*chosen, ec_only]
    data = "".join(found[a] for a in order if a)
    (out / "uniprot_sprot_fungi.dat.gz").write_bytes(gzip.compress(data.encode("utf-8"), mtime=0))


def funbgcs_sources(downloads: Path, out: Path) -> None:
    pins = {p.name: p for p in refdb.FUNBGCS.files}
    path = _check(downloads / "proteins.csv", pins["proteins.csv"])
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    kept = [lines[0]]
    stops = 0
    for line in lines[1:]:
        row = next(csv.reader([line]))
        if row[1] in FUNBGCS_ROWS or ("*" in row[6].rstrip("*") and stops < 1):
            stops += "*" in row[6].rstrip("*")
            kept.append(line)
    (out / "proteins.csv").write_text("".join(kept), encoding="utf-8")
    (out / "LICENSE").write_bytes(_check(downloads / "LICENSE", pins["LICENSE"]).read_bytes())


def run_part(sample: Path, root: Path, out: Path) -> None:
    scope = load_scope(sample / "consolidated" / "fungi_bgc_consolidated.json")
    by_tag = {tag: key for key, protein in scope.proteins.items() for tag in protein.locus_tags}
    keys = {by_tag[tag] for tag in KEEP}
    (out / "proteins.fasta").write_text("".join(f">{tag}\n{scope.proteins[by_tag[tag]].translation}\n" for tag in KEEP), encoding="utf-8")
    chunks = sorted((sample / "bgc_annotate" / "raw" / "reference_homology").iterdir())
    (out / "refs").mkdir(exist_ok=True)
    for source in refdb.SOURCES:
        lines = [
            line
            for chunk in chunks
            for line in (chunk / f"diamond_{source.key}.tsv").read_text(encoding="utf-8").splitlines(keepends=True)
            if line.split("\t")[0] in keys
        ]
        (out / f"diamond_{source.key}.tsv").write_text("".join(lines), encoding="utf-8")
        subjects = {line.split("\t")[1] for line in lines}
        refs = [
            line
            for line in (root / f"{source.key}.refs.tsv").read_text(encoding="utf-8").splitlines(keepends=True)
            if line.split("\t", 1)[0] in subjects
        ]
        (out / "refs" / f"{source.key}.refs.tsv").write_text("".join(refs), encoding="utf-8")


def main(argv: list[str]) -> None:
    sample, root, downloads, out = (Path(arg) for arg in argv)
    (out / "sources").mkdir(parents=True, exist_ok=True)
    run_part(sample, root, out)
    mibig_sources(downloads, out / "sources")
    mite_sources(downloads, out / "sources")
    swissprot_sources(downloads, out / "sources")
    funbgcs_sources(downloads, out / "sources")


if __name__ == "__main__":
    main(sys.argv[1:])
