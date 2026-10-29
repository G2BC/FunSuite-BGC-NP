#!/usr/bin/env python
"""Calibrate the GPI proxy of reconciliation under DeepLoc 2.1's Fast model (T481, comparison row C06). A maintainer script.

The proxy (``funsuite-heuristic:gpi-proxy-deeploc-lipid-anchor``): a protein has a SignalP 6 Sec/SPI signal peptide and
DeepLoc 2.1 called the membrane type "Lipid anchor" for it. This script measures how well the second half agrees with what
Swiss-Prot knows, and writes the measurement reconciliation reads (``src/funsuite_bgc_np/resources/localization/
gpi_proxy_calibration.json``), whose PPV decides whether the proxy is used (``TOOL_DEFAULTS["bgc_annotate"]["gpi_proxy_min_ppv"]``).

**Reference set** (the pinned Swiss-Prot Fungi release the ``refhits`` setup downloads: ``refhits_db.SWISSPROT_FUNGI``, release
2026_03, ``uniprot_sprot_fungi.dat.gz`` checked against its pinned size and sha256; setup deletes the file once built, so the
script reads it from ``--swissprot`` and refuses another):

* **Positives, ``card``**: entries with a signal peptide (``FT SIGNAL``, any evidence) and an ``FT LIPID`` feature "GPI-anchor
  amidated ..." whose evidence includes ECO:0000269 (experimental), the card's definition. There are 7 of them in 2026_03.
* **Positives, ``extended``**: the same, plus entries with a signal peptide whose ``CC -!- SUBCELLULAR LOCATION`` names
  "GPI-anchor" with ECO:0000269 on that very term. Both sets are reported; the gate reads ``extended`` because seven positives
  cannot support an interval (decision recorded in the card's Outcome).
* **Negatives**: entries with a signal peptide whose SUBCELLULAR LOCATION says "Secreted" with ECO:0000269, no GPI-anchor or
  lipid-anchor mention anywhere (any evidence), no ``FT LIPID`` GPI feature, no ``FT TRANSMEM``, not a fragment. The pool is
  sampled with a fixed seed (``--negatives``), and the PPV of the pool's own prevalence weights each sampled negative by
  pool / sampled.

Every entry has a signal peptide by selection, so what is measured is DeepLoc's lipid-anchor call **among signal-peptide
proteins** (as the *R. edulis* comparison did, among SignalP-positives); SignalP itself is not run here.

**Caveat, stated in the record**: DeepLoc 2.1 was trained on UniProt sequences with experimental localisation evidence
(Ødum et al. 2024, Nucleic Acids Res. 52:W215, extracted from UniProt release 2022_10 as the paper says), so Swiss-Prot entries
integrated before then were probably in its training data and the numbers are optimistic. The record also gives the entries
integrated after October 2022 as their own stratum.

DeepLoc runs through FunSuite's own driver (``deeploc2.DeepLoc2Driver``: the user's licensed copy, offline, one process per
chunk) with a memory watchdog over this script's process tree. Nothing is downloaded, written into the copy or the checkout.

    PYTHONPATH=<worktree>/src FUNSUITE_DEEPLOC2_ENV=~/miniforge3/envs/funsuite-deeploc2 \\
        FUNSUITE_DEEPLOC2_DIR=<main checkout>/third_party/deeploc2 \\
        python tests/benchmark/gpi_proxy_calibration.py --swissprot uniprot_sprot_fungi.dat.gz --work <dir> [--write-record]
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import random
import re
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

#: The Swiss-Prot entries integrated after this month are outside DeepLoc 2.1's training data (UniProt release 2022_10, as the
#: paper says; UniProt's last 2022 release dates are not consulted: the stratum is by month).
TRAINING_CUTOFF = "2022-10"
EXPERIMENTAL = "ECO:0000269"
MONTHS = {m: i for i, m in enumerate(["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"], 1)}


@dataclass
class Entry:
    """The parts of one Swiss-Prot flat-file entry the reference set reads."""

    accession: str
    entry_name: str
    sequence: str
    fragment: bool
    integrated: str | None
    features: list[tuple[str, str, str]] = field(default_factory=list)  # (key, location, qualifier text)
    location_text: str = ""

    def has(self, key: str) -> bool:
        return any(feature[0] == key for feature in self.features)

    def gpi_features(self) -> list[tuple[str, str, str]]:
        return [f for f in self.features if f[0] == "LIPID" and "GPI-anchor" in f[2]]


def parse_entries(lines: Iterable[str]) -> Iterator[Entry]:
    """The entries of a UniProtKB flat file (stdlib only). ``//`` ends an entry."""
    block: list[str] = []
    for line in lines:
        if line.startswith("//"):
            if block:
                yield _entry(block)
            block = []
        else:
            block.append(line.rstrip("\n"))
    if block:
        yield _entry(block)


def _entry(block: Sequence[str]) -> Entry:
    accession = ""
    entry_name = ""
    fragment = False
    integrated = None
    features: list[list[Any]] = []
    sequence: list[str] = []
    comments: list[str] = []
    for line in block:
        code, body = line[:2], line[5:]
        if code == "ID":
            entry_name = body.split()[0] if body.split() else ""
        elif code == "AC" and not accession:
            accession = body.split(";")[0].strip()
        elif code == "DT" and "integrated into UniProtKB/Swiss-Prot" in body:
            found = re.match(r"(\d{2})-([A-Z]{3})-(\d{4})", body)
            if found and found.group(2) in MONTHS:
                integrated = f"{found.group(3)}-{MONTHS[found.group(2)]:02d}"
        elif code == "DE" and "Flags:" in body and "Fragment" in body:
            fragment = True
        elif code == "FT":
            if line[5:6] != " ":
                parts = body.split(None, 1)
                features.append([parts[0], parts[1] if len(parts) > 1 else "", []])
            elif features:
                features[-1][2].append(line[21:].strip())
        elif code == "CC":
            comments.append(body)
        elif code == "  ":
            sequence.append("".join(body.split()))
    text = " ".join(comments)
    location = " ".join(re.findall(r"SUBCELLULAR LOCATION: (.*?)(?= -!- |$)", text))
    return Entry(
        accession=accession,
        entry_name=entry_name,
        sequence="".join(sequence),
        fragment=fragment,
        integrated=integrated,
        features=[(f[0], f[1], " ".join(f[2])) for f in features],
        location_text=location,
    )


def location_names_gpi_experimentally(text: str) -> bool:
    """Whether the SUBCELLULAR LOCATION text names "GPI-anchor" with ECO:0000269 on that term itself
    (``GPI-anchor {ECO:0000269|PubMed:...}``), not on a neighbouring term."""
    return any(EXPERIMENTAL in group for group in re.findall(r"GPI-anchor\s*\{([^}]*)\}", text))


def classify(entry: Entry) -> tuple[str | None, list[str]]:
    """``(role, reasons)`` of an entry for the reference set: ``positive_card``, ``positive_extended``, ``negative`` or ``None``
    (not eligible), with why. Every eligible entry has a signal peptide and is not a fragment."""
    if entry.fragment or not entry.sequence or not entry.has("SIGNAL"):
        return None, ["fragment, no sequence or no signal peptide"]
    gpi = entry.gpi_features()
    if any(EXPERIMENTAL in feature[2] for feature in gpi):
        return "positive_card", ["FT LIPID GPI-anchor with ECO:0000269"]
    if location_names_gpi_experimentally(entry.location_text):
        return "positive_extended", ["SUBCELLULAR LOCATION GPI-anchor with ECO:0000269"]
    if gpi or "GPI" in entry.location_text or "Lipid-anchor" in entry.location_text or "lipid-anchor" in entry.location_text:
        return None, ["a GPI or lipid anchor without experimental evidence: neither a positive nor a clean negative"]
    if entry.has("TRANSMEM"):
        return None, ["a transmembrane helix"]
    if re.search(r"Secreted\s*\{[^}]*" + EXPERIMENTAL, entry.location_text):
        return "negative", ["SUBCELLULAR LOCATION Secreted with ECO:0000269, no anchor"]
    return None, ["no experimental secretion"]


def build_reference_set(entries: Iterable[Entry], negatives: int, seed: int) -> dict[str, Any]:
    """The positives (``card`` and ``extended``) and the sampled negatives, with the pool's size."""
    positives_card: list[Entry] = []
    positives_extended: list[Entry] = []
    pool: list[Entry] = []
    for entry in entries:
        role, _ = classify(entry)
        if role == "positive_card":
            positives_card.append(entry)
        elif role == "positive_extended":
            positives_extended.append(entry)
        elif role == "negative":
            pool.append(entry)
    pool.sort(key=lambda e: e.accession)
    sampled = pool if negatives <= 0 or negatives >= len(pool) else random.Random(seed).sample(pool, negatives)
    sampled = sorted(sampled, key=lambda e: e.accession)
    return {
        "positives_card": sorted(positives_card, key=lambda e: e.accession),
        "positives_extended_only": sorted(positives_extended, key=lambda e: e.accession),
        "negative_pool": len(pool),
        "negatives": sampled,
    }


# --------------------------------------------------------------------------- statistics


def scored(roles: Mapping[str, str], called: Mapping[str, bool], accessions: Iterable[str], weight: float) -> dict[str, Any]:
    """Counts and statistics over ``accessions`` (``roles``: ``positive`` / ``negative``; ``called``: lipid anchor called)."""
    from funsuite_bgc_np.bgc_annotate.gpi_proxy import confusion_statistics

    tp = fn = fp = tn = 0
    for accession in accessions:
        positive = roles[accession] == "positive"
        if positive and called[accession]:
            tp += 1
        elif positive:
            fn += 1
        elif called[accession]:
            fp += 1
        else:
            tn += 1
    return {"positives": tp + fn, "negatives": fp + tn, "tp": tp, "fn": fn, "fp": fp, "tn": tn, **confusion_statistics(tp, fn, fp, tn, negative_weight=weight)}


def prevalence_ppv(entry: Mapping[str, Any], prevalence: float) -> float | None:
    """The PPV of a set's sensitivity and specificity where ``prevalence`` of the proteins are GPI-anchored."""
    from funsuite_bgc_np.bgc_annotate.gpi_proxy import ppv_at_prevalence

    sensitivity, specificity = entry["sensitivity"]["estimate"], entry["specificity"]["estimate"]
    if sensitivity is None or specificity is None:
        return None
    value = ppv_at_prevalence(sensitivity, specificity, prevalence)
    return None if value is None else round(value, 4)


# --------------------------------------------------------------------------- the memory watchdog


class MemoryWatchdog(threading.Thread):
    """Kills the descendants of this process while their resident memory is over ``limit_bytes`` (``ps``; macOS and Linux)."""

    def __init__(self, limit_bytes: int, interval: float = 1.0, root_pid: int | None = None) -> None:
        super().__init__(daemon=True)
        self.limit_bytes = limit_bytes
        self.interval = interval
        self.root_pid = root_pid or os.getpid()
        self.peak = 0
        self.tripped = False
        self._stop_event = threading.Event()

    @staticmethod
    def descendants_rss(root_pid: int | None = None) -> tuple[int, list[int]]:
        """The resident bytes of the descendants of ``root_pid`` (default: this process; ``ps`` itself left out) and their pids."""
        root_pid = root_pid or os.getpid()
        out = subprocess.run(["ps", "-Ao", "pid=,ppid=,rss=,comm="], capture_output=True, text=True, check=False).stdout
        table: dict[int, tuple[int, int]] = {}
        for line in out.splitlines():
            parts = line.split(None, 3)
            if len(parts) == 4 and not parts[3].rstrip().endswith("/ps") and parts[3].strip() != "ps":
                table[int(parts[0])] = (int(parts[1]), int(parts[2]) * 1024)
        mine = {root_pid}
        grew = True
        while grew:
            grew = False
            for pid, (parent, _) in table.items():
                if parent in mine and pid not in mine:
                    mine.add(pid)
                    grew = True
        mine.discard(root_pid)
        return sum(table[pid][1] for pid in mine if pid in table), sorted(mine)

    def run(self) -> None:
        own_group = os.getpgrp()
        while not self._stop_event.wait(self.interval):
            total, pids = self.descendants_rss(self.root_pid)
            self.peak = max(self.peak, total)
            if total > self.limit_bytes:
                self.tripped = True
                for pid in pids:
                    try:
                        group = os.getpgid(pid)
                        # a descendant in a group of its own (the driver is a session leader) is killed with its group; one
                        # in this script's group is killed alone, never the group (it holds this script and its shell)
                        os.killpg(group, signal.SIGKILL) if group != own_group else os.kill(pid, signal.SIGKILL)
                    except (ProcessLookupError, PermissionError):
                        pass
                return

    def stop(self) -> None:
        self._stop_event.set()


# --------------------------------------------------------------------------- the run


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def check_pin(path: Path) -> dict[str, Any]:
    """The Swiss-Prot file must be the pinned one (``refhits_db.SWISSPROT_FUNGI``): size and sha256, else refused."""
    from funsuite_bgc_np import refhits_db

    pinned = refhits_db.SWISSPROT_FUNGI.files[0]
    size = path.stat().st_size
    digest = sha256_of(path)
    if size != pinned.size or digest != pinned.sha256:
        raise SystemExit(f"{path} is not the pinned {pinned.name} (size {size} vs {pinned.size}, sha256 {digest} vs {pinned.sha256})")
    return {"file": pinned.name, "release": refhits_db.SWISSPROT_FUNGI.release, "size": size, "sha256": digest, "url": pinned.url}


def run_deeploc(proteins: Sequence[tuple[str, str]], chunk: int, work: Path, watchdog: MemoryWatchdog, threads: int) -> dict[str, dict[str, Any]]:
    """DeepLoc 2.1 Fast through FunSuite's driver, ``chunk`` proteins a process; upstream's tables are kept under ``work``."""
    from funsuite_bgc_np.deeploc2 import DeepLoc2Driver, DeepLoc2Input, parse_results

    answers: dict[str, dict[str, Any]] = {}
    work.mkdir(parents=True, exist_ok=True)
    for index in range(0, len(proteins), chunk):
        part = list(proteins[index : index + chunk])
        path = work / f"chunk_{index // chunk:03d}.csv"
        request = DeepLoc2Input(proteins=part)
        if path.is_file():  # a rerun keeps the chunks already made
            table = path.read_text(encoding="utf-8")
        else:
            started = time.monotonic()
            driver = DeepLoc2Driver(threads=threads)
            table = driver.predict(request)
            path.write_text(table, encoding="utf-8")
            print(
                f"chunk {index // chunk + 1}/{(len(proteins) + chunk - 1) // chunk}: {len(part)} protein(s) in "
                f"{time.monotonic() - started:.0f} s, peak {watchdog.peak / 1e9:.2f} GB",
                flush=True,
            )
            versions = driver.answer.get("versions")
            (work / "versions.json").write_text(json.dumps(versions), encoding="utf-8")
        if watchdog.tripped:
            raise SystemExit("the memory watchdog killed DeepLoc: use a smaller --chunk")
        for record in parse_results(table, request):
            answers[record["protein"]] = record
    return answers


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--swissprot", required=True, type=Path, help="the pinned uniprot_sprot_fungi.dat.gz")
    parser.add_argument("--work", required=True, type=Path, help="a scratch directory (upstream's tables, the reference set, the result)")
    parser.add_argument("--negatives", type=int, default=300, help="negatives sampled from the pool (0: the whole pool)")
    parser.add_argument("--seed", type=int, default=481)
    parser.add_argument("--chunk", type=int, default=40, help="proteins per DeepLoc process")
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--max-gb", type=float, default=6.0, help="the watchdog kills DeepLoc above this resident memory (GiB)")
    parser.add_argument("--write-record", action="store_true", help="write the package resource reconciliation reads")
    args = parser.parse_args(argv)

    from funsuite_bgc_np import __version__ as funsuite_version
    from funsuite_bgc_np.bgc_annotate import gpi_proxy
    from funsuite_bgc_np.deeploc2 import DEEPLOC2_MODEL, DEEPLOC2_VERSION, FAST_MAX_RESIDUES, deeploc2_root
    from funsuite_bgc_np.defaults import TOOL_DEFAULTS
    from funsuite_bgc_np.licensed_tools import DEEPLOC2, manifest_sha256

    print(f"funsuite_bgc_np from {Path(sys.modules['funsuite_bgc_np'].__file__).resolve()}", flush=True)
    pin = check_pin(args.swissprot)
    with gzip.open(args.swissprot, "rt", encoding="utf-8") as handle:
        selection = build_reference_set(parse_entries(handle), args.negatives, args.seed)
    card, extended_only, negatives = selection["positives_card"], selection["positives_extended_only"], selection["negatives"]
    pool = selection["negative_pool"]
    weight = pool / len(negatives)
    members = [(e, "positive") for e in (*card, *extended_only)] + [(e, "negative") for e in negatives]
    roles = {e.accession: role for e, role in members}
    by_accession = {e.accession: e for e, _ in members}
    proteins = [(e.accession, e.sequence) for e, _ in members]
    print(f"reference set: {len(card)} card positives, {len(extended_only)} more extended positives, {len(negatives)} of {pool} negatives", flush=True)

    watchdog = MemoryWatchdog(int(args.max_gb * 1024**3))
    watchdog.start()
    try:
        answers = run_deeploc(proteins, args.chunk, args.work / "deeploc", watchdog, args.threads)
    finally:
        watchdog.stop()
    called = {accession: gpi_proxy.LIPID_ANCHOR in answers[accession]["membrane_types"] for accession in roles}

    card_accessions = {e.accession for e in card}
    card_set = [e.accession for e in card] + [e.accession for e in negatives]
    extended = [e.accession for e, _ in members]
    post = [a for a in extended if (by_accession[a].integrated or "0000-00") > TRAINING_CUTOFF]
    sets = {
        "card": scored(roles, called, card_set, weight),
        "extended": scored(roles, called, extended, weight),
        "extended_after_deeploc_training": scored(roles, called, post, weight),
    }
    for name, entry in sets.items():
        entry["definition"] = {
            "card": "positives: FT LIPID GPI-anchor with ECO:0000269 (the card's definition); negatives as below",
            "extended": "positives: the card's plus SUBCELLULAR LOCATION GPI-anchor with ECO:0000269; negatives as below",
            "extended_after_deeploc_training": f"the extended set restricted to entries integrated into Swiss-Prot after {TRAINING_CUTOFF}",
        }[name]
    for entry in sets.values():
        entry["ppv_at_prevalence"] = {f"{p:.0%}": prevalence_ppv(entry, p) for p in (0.05, 0.10, 0.15, 0.20)}
    errors = {
        "false_positives": [
            {"accession": a, "entry": by_accession[a].entry_name, "lipid_anchor_probability": answers[a]["membrane_type_probabilities"]["Lipid anchor"], "length": len(by_accession[a].sequence)}
            for a in sorted(roles)
            if roles[a] == "negative" and called[a]
        ],
        "false_negatives": [
            {"accession": a, "entry": by_accession[a].entry_name, "lipid_anchor_probability": answers[a]["membrane_type_probabilities"]["Lipid anchor"], "length": len(by_accession[a].sequence)}
            for a in sorted(roles)
            if roles[a] == "positive" and not called[a]
        ],
    }
    root = deeploc2_root()
    record = {
        "format": gpi_proxy.CALIBRATION_FORMAT,
        "method": gpi_proxy.GPI_PROXY_METHOD,
        "proxy": "SignalP 6 Sec/SPI signal peptide and DeepLoc 2.1 membrane type 'Lipid anchor' (measured here on proteins with an annotated signal peptide)",
        "measured_on": date.today().isoformat(),
        "script": "tests/benchmark/gpi_proxy_calibration.py",
        "funsuite_version": funsuite_version,
        "deeploc": {
            "tool": "DeepLoc 2.1",
            "version": DEEPLOC2_VERSION,
            "model": DEEPLOC2_MODEL,
            "package_manifest_sha256": manifest_sha256(DEEPLOC2.tool, root),
            "fast_max_residues": FAST_MAX_RESIDUES,
            "versions": json.loads((args.work / "deeploc" / "versions.json").read_text(encoding="utf-8")) if (args.work / "deeploc" / "versions.json").is_file() else None,
        },
        "reference": {
            "source": "Swiss-Prot Fungi",
            **pin,
            "negative_pool": pool,
            "negatives_sampled": len(negatives),
            "seed": args.seed,
            "negative_weight": round(weight, 6),
            "training_overlap": (
                "DeepLoc 2.1 was trained on UniProt sequences with experimental evidence (UniProt release 2022_10, Odum et al. 2024, "
                "Nucleic Acids Res. 52:W215); Swiss-Prot entries integrated before then were probably in its training data, so these "
                "numbers are optimistic. The stratum 'extended_after_deeploc_training' is the entries integrated after "
                f"{TRAINING_CUTOFF}."
            ),
        },
        "gate_set": "extended",
        "min_ppv_at_measurement": TOOL_DEFAULTS["bgc_annotate"]["gpi_proxy_min_ppv"],
        "sets": sets,
        "errors": errors,
        "positives": [{"accession": e.accession, "entry": e.entry_name, "set": "card" if e.accession in card_accessions else "extended"} for e, role in members if role == "positive"],
    }
    text = json.dumps(record, indent=2, sort_keys=True) + "\n"
    (args.work / "gpi_proxy_calibration.json").write_text(text, encoding="utf-8")
    print(json.dumps({name: {k: v for k, v in entry.items() if k in ("positives", "negatives", "tp", "fn", "fp", "tn", "sensitivity", "specificity", "ppv", "ppv_unweighted")} for name, entry in sets.items()}, indent=1))
    print(f"peak resident memory of the DeepLoc processes: {watchdog.peak / 1e9:.2f} GB")
    if args.write_record:
        target = Path(gpi_proxy.__file__).resolve().parents[1] / "resources" / Path(*gpi_proxy.CALIBRATION_FILE)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        print(f"wrote {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
