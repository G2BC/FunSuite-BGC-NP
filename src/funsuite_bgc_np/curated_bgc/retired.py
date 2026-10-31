"""The proteins of the retired fungal MIBiG entries, from NCBI, and their database (T609; board decision 68, D-C3).

MIBiG 5.0rc1 retires 125 fungal entries. No pinned protein set holds their proteins (MIBiG 4.0's FASTA holds none of them, and
``refhits`` indexes the active entries only), so the crosswalk of T596 could not reach them. This module translates their loci
with the route T491 built for the active entries MIBiG 4.0's FASTA does not cover, :func:`funsuite_bgc_np.ncbi_nuccore.locus_proteins`
(NCBI's E-utilities, at setup only, at most three requests a second), and keeps the answer in two places:

* ``resources/curated_bgc/mibig_5.0rc1_retired_fungi.tsv``: a content manifest in the pattern of ``refhits``' ``mibig_5.0rc1_fungi.tsv``
  (entry, version, loci, the record each locus was translated from, the proteins' count and sha256 and a ``note``), written by the
  maintainer script ``build_retired_pins.py`` and compared by every setup, which refuses any difference (a record NCBI re-annotated,
  a taxonomy that moved);
* ``<root>/cache/ncbi_nuccore/``: every record fetched and every permanent refusal NCBI gave, so a second setup asks NCBI nothing.

The proteins are written to ``mibig_retired.faa`` and indexed as ``mibig_retired.dmnd`` in the ``curated_bgc`` root, **never in
``refhits``' ``mibig`` database**: that one feeds BGC Annotate's donors and every retired entry is ``donor: false``. An entry whose
locus cannot be translated cleanly is kept with the reason in ``note`` (never dropped silently); an entry with several loci
("spread over multiple contigs") has the proteins of each.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any

from .. import ncbi_nuccore, refhits_db
from ..annotation_contract import NoUsableTranslation, normalize_translation, sequence_key
from ..taxonomy import Taxonomy
from . import mibig_entries as mibig_mod
from .records import STATUS_RETIRED

PINS_FILE = "mibig_5.0rc1_retired_fungi.tsv"
PIN_COLUMNS: tuple[str, ...] = ("entry", "entry_version", "loci", "record", "protein_source", "protein_count", "proteins_sha256", "note")
#: ``MibigEntry.protein_source`` of an entry translated here (the value T491 uses for the same route), and the pin's value for an entry with no protein.
SOURCE_NUCCORE = refhits_db.SOURCE_NUCCORE
SOURCE_NONE = "none"
FASTA_FILE = "mibig_retired.faa"
DMND_FILE = "mibig_retired.dmnd"
NUCCORE_CACHE_DIR = Path("cache") / "ncbi_nuccore"

Fetch = Callable[[str, "int | None", "int | None"], str]
Locus = tuple[str, int, int]


class RetiredContentMismatch(RuntimeError):
    """The retired entries a build made are not the ones the committed content manifest pins."""


def _redact(message: str) -> str:
    """``message`` without any URL: a request URL carries the ``email`` of the person who ran setup, which must reach neither the cache's refusal
    files nor the content manifest."""
    return re.sub(r"https?://\S+", "<NCBI request>", message)


def pins_path() -> Path:
    return Path(str(resources.files("funsuite_bgc_np") / "resources" / "curated_bgc" / PINS_FILE))


def pins_sha256() -> str:
    return hashlib.sha256(pins_path().read_bytes()).hexdigest()


def _loci_of(raw: Mapping[str, Any]) -> tuple[Locus, ...]:
    out = []
    for locus in raw.get("loci") or ():
        location = locus.get("location") or {}
        out.append((str(locus["accession"]), int(location.get("from", 0)), int(location.get("to", 0))))
    return tuple(out)


@dataclass(frozen=True)
class RetiredProteins:
    """What the NCBI route gave for one retired entry: its loci as MIBiG names them, the record each locus was translated from, the proteins
    ``(id, sequence)`` (id ``<entry>:<protein id>``, sorted) and the notes (what was left out and why, or why there is no protein)."""

    accession: str
    version: str
    loci: tuple[Locus, ...]
    records: tuple[str, ...]
    proteins: tuple[tuple[str, str], ...]
    notes: tuple[str, ...]

    @property
    def protein_source(self) -> str:
        return SOURCE_NUCCORE if self.proteins else SOURCE_NONE

    @property
    def protein_ids(self) -> tuple[str, ...]:
        return tuple(protein_id for protein_id, _ in self.proteins)

    @property
    def proteins_sha256(self) -> str:
        """The sha256 of the sequences sorted and joined by a newline, as ``refhits``' content manifest computes it."""
        return hashlib.sha256("\n".join(sorted(sequence for _, sequence in self.proteins)).encode("utf-8")).hexdigest()

    def row(self) -> dict[str, str]:
        return {
            "entry": self.accession,
            "entry_version": self.version,
            "loci": ";".join(f"{accession}:{start}-{end}" for accession, start, end in self.loci) or "-",
            "record": ";".join(self.records) or "-",
            "protein_source": self.protein_source,
            "protein_count": str(len(self.proteins)),
            "proteins_sha256": self.proteins_sha256,
            "note": " | ".join(self.notes).replace("\t", " ").replace("\n", " ") or "-",
        }


def select_retired_fungal(tar_path: Path, taxonomy: Taxonomy) -> list[dict[str, Any]]:
    """The JSON of the retired entries whose taxon has Fungi in its lineage in the pinned NCBI Taxonomy, sorted by accession (125 in the pinned
    archive): the scope of ``refhits``' MIBiG set, for the status ``refhits`` leaves out."""
    selected = []
    for raw in mibig_mod.iter_mibig_json(tar_path):
        if raw.get("status") == STATUS_RETIRED and mibig_mod.resolve_taxon(raw.get("taxonomy"), taxonomy).fungal:
            selected.append(raw)
    return sorted(selected, key=lambda raw: raw["accession"])


def translate_entry(raw: Mapping[str, Any], fetch: Fetch, pinned_records: Sequence[str] = ()) -> RetiredProteins:
    """The proteins of one entry's loci. A locus NCBI refuses permanently, a record that is not the one asked for or a locus with no usable CDS is a
    note, never an exception; a server that does not answer (:class:`~funsuite_bgc_np.ncbi_nuccore.NuccoreUnavailable`) is raised, because it says
    nothing about the entry. ``pinned_records`` (the content manifest's ``record`` of the entry) make a locus MIBiG names without a version ask for the
    exact version again, so the proteins do not move when NCBI publishes a newer one."""
    accession = raw["accession"]
    notes: list[str] = []
    records: list[str] = []
    proteins: dict[str, str] = {}
    left_out: dict[str, int] = {}
    to_add = (raw.get("genes") or {}).get("to_add") or ()
    if to_add:
        notes.append(f"genes.to_add lists {len(to_add)} gene(s) MIBiG's own record translated; the proteins here are the CDS of the NCBI record")
    for index, (locus_accession, start_, stop_) in enumerate(_loci_of(raw)):
        place = f"{locus_accession}:{start_}-{stop_}"
        try:
            start, stop = mibig_mod.locus_span(start_, stop_)
        except ValueError as exc:
            notes.append(f"locus {place}: {exc}")
            continue
        asked = locus_accession
        if "." not in asked and index < len(pinned_records) and pinned_records[index].partition(".")[0] == asked:
            asked = pinned_records[index]
        try:
            found = ncbi_nuccore.locus_proteins(fetch(asked, start, stop), asked, None if start is None or stop is None else stop - start + 1)
        except ncbi_nuccore.NuccoreUnavailable:
            raise
        except (ncbi_nuccore.NuccoreError, ValueError) as exc:
            reason = "NCBI served no GenBank record for the accession" if "is not a GenBank record" in str(exc) else _redact(str(exc))
            notes.append(f"locus {place}: {reason}")
            continue
        if not found.proteins and not found.left_out:
            notes.append(f"locus {place}: the NCBI record has no CDS feature inside the locus")
        records.append(found.record_id)
        for reason, count in found.left_out.items():
            left_out[reason] = left_out.get(reason, 0) + count
        for protein in found.proteins:
            try:
                sequence_key(protein.sequence)
            except NoUsableTranslation as exc:
                left_out[f"no usable sequence ({exc})"] = left_out.get(f"no usable sequence ({exc})", 0) + 1
                continue
            sequence = normalize_translation(protein.sequence)
            base = f"{accession}:{protein.protein_id or protein.gene_id}"
            name, count = base, 1
            while name in proteins and proteins[name] != sequence:
                count += 1
                name = f"{base}~{count}"
            proteins[name] = sequence
    if left_out:
        notes.append("left out: " + ", ".join(f"{count} CDS {reason}" for reason, count in sorted(left_out.items())))
    if not proteins and not notes:
        notes.append("the entry names no locus")
    if not proteins:
        notes.insert(0, "no protein")
    return RetiredProteins(accession, str(raw["version"]), _loci_of(raw), tuple(records), tuple(sorted(proteins.items())), tuple(notes))


def translate_all(raws: Sequence[Mapping[str, Any]], fetch: Fetch, pinned: Mapping[str, Sequence[str]] | None = None) -> list[RetiredProteins]:
    """:func:`translate_entry` for every entry, in the order given."""
    return [translate_entry(raw, fetch, (pinned or {}).get(raw["accession"], ())) for raw in raws]


# --------------------------------------------------------------------------------------------------------------------
# The content manifest


def pins_text(entries: Sequence[RetiredProteins]) -> str:
    rows = [dict(zip(PIN_COLUMNS, PIN_COLUMNS, strict=True))] + [e.row() for e in sorted(entries, key=lambda e: e.accession)]
    return "".join("\t".join(row[column] for column in PIN_COLUMNS) + "\n" for row in rows)


def read_pins(path: Path | None = None) -> list[dict[str, str]]:
    with Path(path or pins_path()).open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if tuple(reader.fieldnames or ()) != PIN_COLUMNS:
            raise ValueError(f"{Path(path or pins_path()).name} does not have the columns {', '.join(PIN_COLUMNS)}")
        return list(reader)


def pinned_records(pins: Sequence[Mapping[str, str]]) -> dict[str, list[str]]:
    """Entry -> the accession.version of each locus' record, as the content manifest records them."""
    return {row["entry"]: [] if row["record"] == "-" else row["record"].split(";") for row in pins}


def pin_differences(entries: Sequence[RetiredProteins], pins: Sequence[Mapping[str, str]]) -> list[str]:
    """How the entries a build made differ from the content manifest (empty: they are what it pins)."""
    built = {e.accession: e.row() for e in entries}
    pinned = {row["entry"]: dict(row) for row in pins}
    problems = [f"{a}: built, not in the content manifest" for a in sorted(set(built) - set(pinned))]
    problems += [f"{a}: in the content manifest, not built" for a in sorted(set(pinned) - set(built))]
    for accession in sorted(set(built) & set(pinned)):
        changed = [column for column in PIN_COLUMNS if built[accession][column] != pinned[accession].get(column)]
        if changed:
            problems.append(f"{accession}: {', '.join(changed)} differ{'s' if len(changed) == 1 else ''}")
    return problems


def check_pins(entries: Sequence[RetiredProteins], pins: Sequence[Mapping[str, str]]) -> None:
    differences = pin_differences(entries, pins)
    if differences:
        raise RetiredContentMismatch(
            f"the proteins of the retired fungal MIBiG entries are not the ones {PINS_FILE} pins ({len(differences)} entr(ies) differ, first: "
            f"{differences[0]}). NCBI may have re-annotated a record or the taxonomy moved; a maintainer re-pins with "
            "src/funsuite_bgc_np/resources/curated_bgc/build_retired_pins.py."
        )


# --------------------------------------------------------------------------------------------------------------------
# The NCBI cache and the database


def _file_stem(accession: str) -> str:
    """The cache file name of an accession as MIBiG wrote it: itself when it is a plain accession, else (``N/A``, a comma-separated list) a safe prefix and a hash."""
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", accession)
    if safe == accession and len(accession) <= 80:
        return accession
    return f"{safe[:60]}_{hashlib.sha256(accession.encode('utf-8')).hexdigest()[:10]}"


def cached_fetch(directory: Path, client: Callable[[], ncbi_nuccore.NuccoreClient] | None) -> Fetch:
    """``fetch(accession, start, stop)`` over ``directory``: a record already there is read from the file, otherwise ``client()`` fetches it and the
    text is kept; a permanent refusal (an HTTP status NCBI answered that is not retried, or an answer that is not a GenBank record) is kept too, so the same answer is given offline. ``client``
    ``None`` (an offline build) refuses a record the cache lacks."""
    directory.mkdir(parents=True, exist_ok=True)
    made: dict[str, ncbi_nuccore.NuccoreClient] = {}

    def fetch(accession: str, start: int | None, stop: int | None) -> str:
        stem = f"{_file_stem(accession)}_{start or 0}_{stop or 0}"
        text_path, error_path = directory / f"{stem}.gb", directory / f"{stem}.error.json"
        if text_path.is_file():
            return text_path.read_text(encoding="utf-8")
        if error_path.is_file():
            answer = json.loads(error_path.read_text(encoding="utf-8"))
            raise ncbi_nuccore.NuccoreError(answer["message"], answer["status"])
        if client is None:
            raise RuntimeError(
                f"the NCBI record {accession} ({start}..{stop}) is not in {directory} and this build may not use the network. "
                "Run 'funsuite setup --tools curated_bgc' with network access."
            )
        if "client" not in made:
            made["client"] = client()
        try:
            text = made["client"].fetch(accession, start, stop)
        except ncbi_nuccore.NuccoreUnavailable:
            raise
        except ncbi_nuccore.NuccoreError as exc:
            message = _redact(str(exc))
            error_path.write_text(json.dumps({"status": exc.status, "message": message}, sort_keys=True) + "\n", encoding="utf-8")
            raise ncbi_nuccore.NuccoreError(message, exc.status) from None
        text_path.write_text(text, encoding="utf-8")
        return text

    return fetch


def fasta_text(entries: Sequence[RetiredProteins]) -> str:
    """``mibig_retired.faa``: every protein of every entry, sorted by id, sequences on one line."""
    lines = []
    for protein_id, sequence in sorted(p for e in entries for p in e.proteins):
        lines += [f">{protein_id}", sequence]
    return "".join(line + "\n" for line in lines)


def summary(entries: Sequence[RetiredProteins]) -> dict[str, Any]:
    """The counts the manifest records."""
    with_proteins = [e for e in entries if e.proteins]
    return {
        "entries": len(entries),
        "entries_with_proteins": len(with_proteins),
        "entries_without_proteins": sorted(e.accession for e in entries if not e.proteins),
        "proteins": sum(len(e.proteins) for e in entries),
        "entries_with_several_loci": sum(1 for e in entries if len(e.loci) > 1),
        "entries_with_notes": sum(1 for e in entries if e.notes),
        "pins_sha256": pins_sha256(),
    }
