#!/usr/bin/env python
"""Make, from a GenBank annotation that antiSMASH refuses, the copy it accepts, and say exactly what the copy leaves out. A maintainer script, never run by a pipeline.

antiSMASH 8.0.4 stops at the first CDS feature of a record that breaks one of two rules (``common/secmet/record.py`` and ``features/cds_feature.py`` of antiSMASH):

* **two CDS features at one location** ("Multiple CDS features have the same location"): the key is the string of the location, so the features must share the exon structure and
  the strand, ambiguity marks included. NCBI's RefSeq annotation of some genomes writes each alternative transcript as a CDS feature of its own, with the same location, the same
  locus tag, the same product and the same translation and only the protein accession of the transcript's own protein, so a record has the location several times.
* **a /translation longer than the location allows** ("translation longer than location allows"): three times the translation's length is more than the location holds, and not
  exactly one end of the location is open (``<`` or ``>``). RefSeq writes such a CDS for a gene whose protein is not the translation of its coordinates, with the exception
  "reasons given in citation".

    python tests/benchmark/derive_antismash_input.py <input.gbff> <output.gbff>

**The rules of the copy, one each, decided on purpose.**

1. *A CDS feature whose translation is longer than its location allows is left out*, before the next rule is applied (antiSMASH checks the translation when it builds the feature
   and the location only when it adds it, so a CDS it would refuse for its translation never takes its location). The gene is lost from the copy: its locus tag has no CDS feature
   left, and the record says so (``reason`` ``translation_longer_than_location``). Nothing is repaired or shortened: a translation that does not fit its coordinates has no protein
   FunSuite could trust.
2. *Of several CDS features at one location the first in the file is kept* and the others are left out (``reason`` ``same_location``; the record names the kept feature). The first
   is the transcript NCBI lists first and the choice is stable: the same file gives the same copy. It does not change the proteome when the features share their translation, which the
   record checks for each left-out feature (``detail`` says ``same translation`` or ``TRANSLATION DIFFERS``, and the summary counts the second): a feature that kept the locus tag
   and the translation of its group loses only the protein accession of its transcript.
3. *Nothing else changes.* Every other line of the file is copied byte for byte (the file is read as text lines and the blocks of the left-out CDS features are not written; the
   records are not parsed and written again), so a record, a gene, an mRNA, a /protein_id of a kept feature and the sequence are what the file says. A CDS feature shorter than three
   bases is never a candidate (antiSMASH skips it).
4. *A file with nothing to leave out gets no copy*: antiSMASH reads it as it is.

Beside ``<output.gbff>`` it writes ``<output.gbff>.dropped.tsv`` (one line for every left-out feature: record, locus tag, protein id, location, reason, detail, and for a repeated
location the locus tag and protein id of the kept feature) and ``<output.gbff>.derivation.json`` (the sha256 of the input and of the output, their counts, the number of left-out
features by reason, the genes that have no CDS feature in the copy, and these rules). The same input gives the same bytes; a file is written whole or not at all.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from Bio import SeqIO
from Bio.SeqFeature import AfterPosition, BeforePosition, SeqFeature

REASON_SAME_LOCATION = "same_location"
REASON_TRANSLATION = "translation_longer_than_location"
DROPPED_COLUMNS = ("record", "locus_tag", "protein_id", "location", "reason", "detail", "kept_locus_tag", "kept_protein_id")
SAME_TRANSLATION = "same translation"
TRANSLATION_DIFFERS = "TRANSLATION DIFFERS"
#: What the record says of the rules (the text above, short), so that a record is read without this file.
RULES = (
    "A CDS feature whose /translation is longer than its location allows (antiSMASH's rule: three times the translation's length above the location's length, unless exactly one end is open) is left out first.",
    "Of several CDS features at one location (the string of the location, as antiSMASH keys it) the first in the file is kept and the others are left out; each says whether its translation is the kept feature's.",
    "Every other line is copied byte for byte; a CDS feature shorter than three bases is never a candidate; a file with nothing to leave out gets no copy.",
)


@dataclass(frozen=True)
class Dropped:
    """One CDS feature the copy leaves out."""

    record: str
    locus_tag: str
    protein_id: str
    location: str
    reason: str
    detail: str
    kept_locus_tag: str = ""
    kept_protein_id: str = ""

    def row(self) -> list[str]:
        return [getattr(self, column) for column in DROPPED_COLUMNS]


@dataclass
class Plan:
    """What a read of the file decides: the CDS features to leave out (record index -> ordinals among that record's CDS features) and the counts."""

    records: int = 0
    cds_features: int = 0
    drops: dict[int, set[int]] = field(default_factory=lambda: defaultdict(set))
    dropped: list[Dropped] = field(default_factory=list)
    #: The drops of each record in file order, to check the blocks of the text against (locus tag, ordinal).
    expected: dict[int, list[tuple[int, str]]] = field(default_factory=lambda: defaultdict(list))
    locations_shared: int = 0
    #: The locus tags of the CDS features the copy keeps.
    kept_tags: set[str] = field(default_factory=set)

    @property
    def needs_copy(self) -> bool:
        return bool(self.dropped)

    def count(self, reason: str) -> int:
        return sum(1 for item in self.dropped if item.reason == reason)

    @property
    def translation_differs(self) -> int:
        return sum(1 for item in self.dropped if item.detail == TRANSLATION_DIFFERS)


def _qualifier(feature: SeqFeature, name: str) -> str:
    values = feature.qualifiers.get(name) or [""]
    return str(values[0])


def has_ambiguous_ends(feature: SeqFeature) -> tuple[bool, bool]:
    """``(start, end)`` is open, as antiSMASH 8.0.4 reads the location (``common/secmet/locations.py``): on the forward strand the first part's start is ``<`` and the last part's
    end ``>``; on the reverse strand the first part's end is ``>`` and the last part's start ``<``. No other kind of position counts."""
    parts = feature.location.parts
    first, last = parts[0], parts[-1]
    if feature.location.strand == -1:
        return isinstance(first.end, AfterPosition), isinstance(last.start, BeforePosition)
    return isinstance(first.start, BeforePosition), isinstance(last.end, AfterPosition)


def translation_too_long(feature: SeqFeature) -> tuple[int, int] | None:
    """``(bases the translation needs, bases the location holds)`` when antiSMASH refuses the feature for it (``_is_valid_translation_length``), else ``None``: valid when it fits, or
    when exactly one end of the location is open."""
    translation = _qualifier(feature, "translation")
    if not translation:
        return None
    needed, held = len(translation) * 3, len(feature.location)
    if needed <= held:
        return None
    start_open, end_open = has_ambiguous_ends(feature)
    if start_open != end_open:
        return None
    return needed, held


def plan_drops(source: Path) -> Plan:
    """Read ``source`` once and decide which CDS features to leave out (rules 1 and 2). Streams the records: one is in memory at a time."""
    plan = Plan()
    for index, record in enumerate(SeqIO.parse(str(source), "genbank")):
        plan.records += 1
        kept: dict[str, tuple[SeqFeature, int]] = {}
        shared: set[str] = set()
        ordinal = -1
        for feature in record.features:
            if feature.type != "CDS":
                continue
            ordinal += 1
            plan.cds_features += 1
            if len(feature.location) < 3:
                continue
            tag, protein = _qualifier(feature, "locus_tag"), _qualifier(feature, "protein_id")
            long_by = translation_too_long(feature)
            if long_by is not None:
                exception = _qualifier(feature, "exception")
                detail = f"translation needs {long_by[0]} bases, location holds {long_by[1]}" + (f"; exception: {exception}" if exception else "")
                plan.dropped.append(Dropped(record.id, tag, protein, str(feature.location), REASON_TRANSLATION, detail))
                plan.drops[index].add(ordinal)
                plan.expected[index].append((ordinal, tag))
                continue
            key = str(feature.location)
            if key not in kept:
                kept[key] = (feature, ordinal)
                if tag:
                    plan.kept_tags.add(tag)
                continue
            first, _ = kept[key]
            shared.add(key)
            same = _qualifier(feature, "translation") == _qualifier(first, "translation")
            plan.dropped.append(
                Dropped(
                    record.id, tag, protein, key, REASON_SAME_LOCATION, SAME_TRANSLATION if same else TRANSLATION_DIFFERS,
                    _qualifier(first, "locus_tag"), _qualifier(first, "protein_id"),
                )
            )
            plan.drops[index].add(ordinal)
            plan.expected[index].append((ordinal, tag))
        plan.locations_shared += len(shared)
    return plan


def copy_without(source: Path, target: Path, plan: Plan) -> int:
    """Write ``target`` as ``source`` without the lines of the CDS features of ``plan`` and nothing else changed; return how many CDS blocks the text holds.

    The records and the features are counted in the text (a ``LOCUS`` line starts a record; in its feature table a line with a key at column 6 starts a feature and the lines
    that begin with 21 spaces continue it), and every block left out is checked against what was decided from the parsed record: the same position among the record's CDS
    features and the same locus tag, or the copy is refused."""
    record_index, ordinal, in_features, skipping = -1, -1, False, False
    cds_blocks = 0
    block: list[bytes] = []
    pending: dict[int, list[tuple[int, str]]] = {index: list(items) for index, items in plan.expected.items()}
    expected_tag = ""

    def finish_block(out: Any) -> None:
        nonlocal skipping, block
        if skipping:
            found = b"".join(block).decode("utf-8", "replace")
            marker = '/locus_tag="'
            tag = found.split(marker, 1)[1].split('"', 1)[0] if marker in found else ""
            if tag != expected_tag:
                raise RuntimeError(f"the CDS feature {ordinal} of record {record_index} has the locus tag {tag!r}, not {expected_tag!r}: the text and the parsed record disagree")
        block, skipping = [], False

    temporary = target.with_name(f".{target.name}.{os.getpid()}.tmp")
    try:
        with source.open("rb") as handle, temporary.open("wb") as out:
            for line in handle:
                if line.startswith(b"LOCUS"):
                    finish_block(out)
                    record_index, ordinal, in_features = record_index + 1, -1, False
                elif line.startswith(b"FEATURES"):
                    in_features = True
                elif in_features and (line.startswith((b"ORIGIN", b"CONTIG", b"//", b"BASE COUNT"))):
                    finish_block(out)
                    in_features = False
                elif in_features and line.startswith(b"     ") and not line.startswith(b"      ") and line.strip():
                    finish_block(out)
                    if line[5:21].strip() == b"CDS":
                        ordinal += 1
                        cds_blocks += 1
                        if ordinal in plan.drops.get(record_index, ()):
                            skipping = True
                            queue = pending[record_index]
                            asked, expected_tag = queue.pop(0)
                            if asked != ordinal:
                                raise RuntimeError(f"the CDS feature {ordinal} of record {record_index} is not the one the parsed record asked to leave out ({asked})")
                if skipping:
                    block.append(line)
                    continue
                out.write(line)
            finish_block(out)
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    if cds_blocks != plan.cds_features:
        target.unlink(missing_ok=True)
        raise RuntimeError(f"the text holds {cds_blocks} CDS feature(s) and the parsed records {plan.cds_features}: the file is not read the same way twice; no copy was kept")
    return cds_blocks


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def write_atomic(path: Path, text: str) -> None:
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        temporary.write_text(text, encoding="utf-8", newline="\n")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def dropped_text(plan: Plan) -> str:
    lines = ["\t".join(DROPPED_COLUMNS)]
    for item in plan.dropped:
        lines.append("\t".join(cell.replace("\t", " ").replace("\n", " ") for cell in item.row()))
    return "\n".join(lines) + "\n"


def genes_without_a_cds(plan: Plan) -> list[str]:
    """The locus tags the copy has no CDS feature for: those of a left-out feature that no kept feature carries (a gene of the translation rule, and a repeated location whose kept feature has another locus tag)."""
    return sorted({item.locus_tag for item in plan.dropped if item.locus_tag and item.locus_tag not in plan.kept_tags})


def derive(source: Path, target: Path) -> dict[str, Any] | None:
    """Make ``target`` from ``source`` and write its record; ``None`` (nothing written) when the file has nothing to leave out. Returns the record."""
    source, target = Path(source), Path(target)
    if target.resolve() == source.resolve():
        raise ValueError("the copy must be another file than the input")
    plan = plan_drops(source)
    if not plan.needs_copy:
        return None
    target.parent.mkdir(parents=True, exist_ok=True)
    copy_without(source, target, plan)
    dropped_file = target.with_name(target.name + ".dropped.tsv")
    write_atomic(dropped_file, dropped_text(plan))
    record = {
        "tool": "tests/benchmark/derive_antismash_input.py",
        "antismash": "8.0.4 (common/secmet/record.py, common/secmet/features/cds_feature.py, common/secmet/locations.py)",
        "input": {"file": source.name, "sha256": sha256_of(source), "bytes": source.stat().st_size, "records": plan.records, "cds_features": plan.cds_features},
        "output": {"file": target.name, "sha256": sha256_of(target), "bytes": target.stat().st_size, "cds_features": plan.cds_features - len(plan.dropped)},
        "dropped": {
            "total": len(plan.dropped),
            REASON_SAME_LOCATION: plan.count(REASON_SAME_LOCATION),
            REASON_TRANSLATION: plan.count(REASON_TRANSLATION),
            "locations_shared": plan.locations_shared,
            "kept_feature_translation_differs": plan.translation_differs,
            "genes_without_a_cds_feature": genes_without_a_cds(plan),
        },
        "dropped_record": {"file": dropped_file.name, "sha256": sha256_of(dropped_file)},
        "rules": list(RULES),
    }
    write_atomic(target.with_name(target.name + ".derivation.json"), json.dumps(record, indent=2, sort_keys=True) + "\n")
    return record


def summary_line(record: dict[str, Any]) -> str:
    dropped = record["dropped"]
    return (
        f"{dropped['total']} CDS feature(s) left out of {record['input']['cds_features']}: {dropped[REASON_SAME_LOCATION]} at a location another CDS feature already has "
        f"({dropped['locations_shared']} locations), {dropped[REASON_TRANSLATION]} with a translation longer than the location allows; "
        f"{len(dropped['genes_without_a_cds_feature'])} gene(s) have no CDS feature left; input sha256 {record['input']['sha256'][:12]}, output sha256 {record['output']['sha256'][:12]}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input", type=Path, help="the GenBank file antiSMASH refuses")
    parser.add_argument("output", type=Path, help="the copy to write (with .dropped.tsv and .derivation.json beside it)")
    args = parser.parse_args(argv)
    if not args.input.is_file():
        parser.error(f"{args.input} is not a file")
    record = derive(args.input, args.output)
    if record is None:
        print(f"nothing to leave out of {args.input.name}: antiSMASH reads it as it is, no copy was written")
        return 0
    print(summary_line(record))
    if record["dropped"]["kept_feature_translation_differs"]:
        print(f"WARNING: {record['dropped']['kept_feature_translation_differs']} left-out feature(s) have another translation than the feature kept at their location (see the TRANSLATION DIFFERS lines of the record)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
