#!/usr/bin/env python
"""Calibrate the TCDB transporter floors on held-out fungal proteins (T538, the transporter part of T282). A maintainer script.

The ``tcdb`` annotator transfers a TC family from DIAMOND's best hit to a TCDB protein at identity >= ``tcdb_family_min_identity``,
query coverage >= ``tcdb_family_min_q_coverage`` and target coverage >= ``tcdb_family_min_t_coverage`` (spec ``docs/bgc_annotate.md``
§21), a TC subfamily at identity >= ``tcdb_subfamily_min_identity`` with both coverages >= ``tcdb_subfamily_min_coverage``. This script
measures what each setting of the three family floors does to proteins whose transporter status is known independently of FunSuite,
chooses the floors by a stated criterion and writes the measurement (``src/funsuite_bgc_np/resources/tcdb/floor_calibration.json``),
whose chosen point ``TOOL_DEFAULTS["bgc_annotate"]`` must equal (a unit test keeps both).

**Gold set** (the pinned Swiss-Prot Fungi release the ``refhits`` setup downloads, ``refhits_db.SWISSPROT_FUNGI``, release 2026_03,
``uniprot_sprot_fungi.dat.gz`` checked against its pinned size and sha256; setup deletes the file once built, so the script reads it
from ``--swissprot`` and refuses another; the pinned Gene Ontology release of ``go_db`` is read from ``--go-obo`` the same way). Every
entry is a reviewed fungal entry, not a fragment, of at least 50 residues.

* **Positives, ``tcdb_listed``**: an entry that carries a ``DR   TCDB`` cross-reference to a TC number of TCDB subclass 1.A (alpha-type
  channels), 1.B (beta-barrel porins), 2.A (porters) or 3.A (P-P-bond-hydrolysis-driven transporters): TCDB itself lists the protein as
  a component of a transport system. The TC family is the first three components of the TC number (``2.A.4``), the subfamily the first
  four. TCDB classes 1.C (pore-forming toxins), 1.F, 1.H, 1.I (the nuclear pore complex), 3.D (respiratory complexes), 4, 5, 8
  (accessory factors) and 9 (incompletely characterized) are no positives and, having a TCDB cross-reference, no negatives either.
* **Positives, ``go_experimental``**: an entry with no TCDB cross-reference and a GO molecular function below *transporter activity*
  (GO:0005215) or a GO biological process below *transmembrane transport* (GO:0055085) with an experimental evidence code (EXP, IDA, IMP,
  IGI, IEP, HDA, HMP, HGI, HEP). These proteins are not in TCDB, which is the situation of a protein from a new genome; they have no
  gold TC family.
* **Negatives**: an entry with an experimentally evidenced non-transport function (an EC number or a ``CATALYTIC ACTIVITY`` comment
  with ECO:0000269, or an experimentally evidenced GO function below catalytic activity GO:0003824, transcription regulator activity
  GO:0140110 or structural molecule activity GO:0005198) and no sign of transport anywhere: no TCDB cross-reference, no GO term at all
  (any evidence) below transporter activity, transmembrane transport, transport (GO:0006810) or establishment of localization
  (GO:0051234), no keyword naming transport, a channel, a symporter, an antiporter or a porin, no EC number of class 7
  (translocases), and no protein name that says transporter, permease, channel, carrier, exchanger, pump, efflux, influx, symporter,
  antiporter, uniporter, translocase, translocator, porin, importer or exporter.
* **Stratum, ``curated_similarity``** (the target clade only): a reviewed Pezizomycotina entry with no TCDB cross-reference and no
  experimentally evidenced non-transport function that has a keyword naming transport, a GO term below transporter activity or
  transmembrane transport (any evidence, not the transport of a protein or a nucleic acid) and a transmembrane helix: Swiss-Prot curated it
  as a transporter by similarity to characterized proteins. These entries are in no count of the gate (their labels are homology-based);
  they stand for the clade the BGC genes come from, which has only 62 experimentally evidenced or TCDB-listed positives, in the recall
  target of the rule.
* Other strata read from the entry: its clade (OC line: Pezizomycotina, Saccharomycotina, Taphrinomycotina, Basidiomycota, other), whether
  it has a transmembrane helix (``FT TRANSMEM``, mostly a prediction: a stand-in for the TM check of reconciliation's P7 / T522, never
  DeepTMHMM2) and, for the negatives, whether its FUNCTION says it is "part of the gene cluster" of a biosynthesis (the proteins a
  BGC is made of).

**Hold-out.** A gold protein is searched against the whole pinned TCDB (the benchmark copy is the same: no leakage protein of T264's
list is a TCDB protein, ``benchmark_excluded.tsv`` is empty) with the annotator's own DIAMOND options (``tcdb_db.search_options()``)
but ``--max-target-seqs 50``, and every target is dropped that is one of the query's own accessions (every ``AC`` of its entry) or
aligns to it at >= 95 % identity (``refhits_db.BENCHMARK_NEIGHBOUR_MIN_PIDENT``, the neighbour rule of spec §5 rule 5); the first 10
targets left, in DIAMOND's order, are the hits of the protein, and the best of them (the annotator's rule: highest bit score, then
lowest E-value, then TCDB id) decides. So a gold protein never finds itself or a near copy of itself, and what is measured is what a
protein from a new genome finds. Two other hold-outs are reported: the query's own accessions only, and >= 80 % identity.

**Measurement.** For every setting of a grid of the three family floors (identity, query coverage, target coverage) a protein is
*called* when its best hit reaches all three floors and the hit's TC class is one of the classes the class map counts as transport
(1 to 5 and 9; class 8, the accessory factors, gives no role); a positive that is called is a true positive, a negative that is called
a false positive. Sensitivity (recall), specificity and PPV carry Wilson 95 % intervals and, for the shortlist, cluster-bootstrap
intervals (the proteins joined into clusters at >= 40 % identity and 60 % coverage of both, one DIAMOND all-against-all, so a
family of 100 yeast paralogues is one unit, not 100). The TC family of a called ``tcdb_listed`` positive is *right* when it is one of the
families of its cross-references; the TC subfamily likewise.

**The rule** (``bgc_annotate/tcdb_calibration.py``, ``choose``): the PI's priority is not to miss a real transporter, so the floors are the
ones with the highest end-to-end precision (a TC family is called AND the protein has a transmembrane helix, over the experimentally
evidenced gold set) among those that call a TC family for at least 99 % of the known transporters of the target clade that have a
helix (the experimentally evidenced or TCDB-listed Pezizomycotina positives and the ``curated_similarity`` stratum); among the points
within 0.005 of that precision, the one with the highest recall, then the highest floors. The record keeps the whole grid, the choice for
other recall targets and the choice of the first draft of the rule (the pooled gold set alone), which a reader may prefer.

    PYTHONPATH=<worktree>/src FUNSUITE_MIBIG_BLAST_ENV=~/miniforge3/envs/funsuite-mibig-blast \\
        FUNSUITE_TCDB_DIR=<main checkout>/third_party/tcdb \\
        python tests/benchmark/tcdb_floor_calibration.py --swissprot uniprot_sprot_fungi.dat.gz --go-obo go-basic.obo \\
            --work <dir> [--af293-raw <chunk dirs>] [--write-record]
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

EXPERIMENTAL = "ECO:0000269"
#: GO evidence codes that stand for an experiment (the GO Consortium's "experimental evidence codes", less IPI and HTP, which say a
#: protein interacts or was seen in a high-throughput screen, not what it does).
EXPERIMENTAL_GO = frozenset({"EXP", "IDA", "IMP", "IGI", "IEP", "HDA", "HMP", "HGI", "HEP"})
#: TCDB subclasses whose members are transporters sensu stricto (spec of this card, "Positives, tcdb_listed").
TRANSPORTER_SUBCLASSES = ("1.A", "1.B", "2.A", "3.A")
#: The TCDB classes the class map counts as transport (``annotation_policies.yaml`` P7 ``membrane_tc_classes``).
MEMBRANE_CLASSES = ("1", "2", "3", "4", "5", "9")
GO_TRANSPORT_FUNCTION = "GO:0005215"  # transporter activity
GO_TRANSPORT_PROCESS = "GO:0055085"  # transmembrane transport
GO_TRANSPORT_ANY = ("GO:0005215", "GO:0055085", "GO:0006810", "GO:0051234")  # + transport, establishment of localization
GO_NON_TRANSPORT_FUNCTIONS = ("GO:0003824", "GO:0140110", "GO:0005198")  # catalytic, transcription regulator, structural molecule
#: A GO transport term below these is the movement of a protein or a nucleic acid, not a solute: no positive rests on it.
GO_MACROMOLECULE_TRANSPORT = ("GO:0015031", "GO:0006913")  # protein transport, nucleocytoplasmic transport
#: TCDB families whose name says the system moves, inserts or sorts proteins or RNA, or builds a complex that does: TCDB lists their
#: proteins as transport components (3.A.5 Sec61, 3.A.8 Tim/Tom, 3.A.20 the peroxisomal importer, 3.A.31 ESCRT-III ...), but they are
#: no solute transporters and a BGC has none of them as a transporter. They are a stratum of their own, not a positive of the gate.
MACHINERY_FAMILY_NAME = re.compile(
    r"Protein (Importer|Translocase|Insertion|Secretion)|Retrotranslocon|General Secretory|\bInsertion\b|Insertase|Biogenesis|"
    r"mRNA Export|Surface Retrieval|Required for Transport|Protease Complex|Bam Complex|Guided Entry|Pex11|Peroxisomal Protein Importer|"
    r"Nuclear Pore",
    re.IGNORECASE,
)
TRANSPORT_KEYWORD = re.compile(r"transport|channel|symport|antiport|porin", re.IGNORECASE)
TRANSPORT_NAME = re.compile(
    r"transporter|permease|channel|carrier|exchanger|\bpump\b|efflux|influx|symporter|antiporter|uniporter|translocase|"
    r"translocator|porin|importer|exporter",
    re.IGNORECASE,
)
MIN_LENGTH = 50
CLADES = ("Pezizomycotina", "Saccharomycotina", "Taphrinomycotina", "Basidiomycota")
#: The clade the BGC genes come from: the rule's recall target counts its known transporters.
TARGET_CLADE = "Pezizomycotina"
#: DIAMOND returns this many targets per query before the hold-out drops the query's own and its near copies; the first
#: ``KEEP_TARGETS`` that are left are the hits (the annotator keeps 10).
SEARCH_TARGETS = 50
KEEP_TARGETS = 10
#: The grid of the three family floors. The annotator's own point (0.25, 0.60, 0.40) is on it.
IDENTITY_GRID = (0.15, 0.20, 0.25, 0.30, 0.35, 0.40)
QUERY_COVERAGE_GRID = (0.20, 0.30, 0.40, 0.50, 0.60, 0.70)
TARGET_COVERAGE_GRID = (0.0, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80)
#: The hold-outs: the identity at or above which a target is dropped (``None``: the query's own accessions only).
HOLDOUTS: dict[str, float | None] = {"near95": 95.0, "own": None, "near80": 80.0}
PRIMARY_HOLDOUT = "near95"
#: The clustering of the gold proteins for the bootstrap.
CLUSTER_IDENTITY = 40
CLUSTER_COVERAGE = 60
BOOTSTRAP_RESAMPLES = 2000
BOOTSTRAP_SEED = 538
SUBFAMILY_IDENTITY = 0.40
SUBFAMILY_COVERAGE = 0.70
Z95 = 1.959963984540054


# --------------------------------------------------------------------------- Swiss-Prot entries


@dataclass
class Entry:
    """The parts of one Swiss-Prot flat-file entry the gold set reads."""

    accessions: list[str]
    entry_name: str
    sequence: str
    fragment: bool
    organism: str = ""
    lineage: str = ""
    taxid: str = ""
    keywords: list[str] = field(default_factory=list)
    go: list[tuple[str, str, str]] = field(default_factory=list)  # (GO id, aspect F/P/C, evidence code)
    tcdb: list[str] = field(default_factory=list)  # TC numbers of the DR TCDB lines
    transmem: int = 0
    ec: list[tuple[str, bool]] = field(default_factory=list)  # (EC number, experimental ECO:0000269 on it)
    name: str = ""
    function_text: str = ""
    catalytic_experimental: bool = False

    @property
    def accession(self) -> str:
        return self.accessions[0]

    @property
    def clade(self) -> str:
        for clade in CLADES:
            if clade in self.lineage:
                return clade
        return "other"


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
    accessions: list[str] = []
    entry_name = ""
    de: list[str] = []
    lineage: list[str] = []
    organism: list[str] = []
    taxid = ""
    keywords: list[str] = []
    go: list[tuple[str, str, str]] = []
    tcdb: list[str] = []
    transmem = 0
    sequence: list[str] = []
    comments: list[str] = []
    for line in block:
        code, body = line[:2], line[5:]
        if code == "ID":
            entry_name = body.split()[0] if body.split() else ""
        elif code == "AC":
            accessions += [a.strip() for a in body.split(";") if a.strip()]
        elif code == "DE":
            de.append(body.strip())
        elif code == "OS":
            organism.append(body.strip())
        elif code == "OC":
            lineage.append(body.strip())
        elif code == "OX":
            found = re.search(r"NCBI_TaxID=(\d+)", body)
            if found and not taxid:
                taxid = found.group(1)
        elif code == "KW":
            keywords += [k.strip() for k in body.rstrip(".").split(";") if k.strip()]
        elif code == "DR":
            parts = [p.strip() for p in body.rstrip(".").split(";")]
            if parts[0] == "GO" and len(parts) >= 4:
                go.append((parts[1], parts[2][:1], parts[3].split(":")[0]))
            elif parts[0] == "TCDB" and len(parts) >= 2:
                tcdb.append(parts[1])
        elif code == "FT" and line[5:6] != " " and body.split()[:1] == ["TRANSMEM"]:
            transmem += 1
        elif code == "CC":
            comments.append(body)
        elif code == "  ":
            sequence.append("".join(body.split()))
    description = " ".join(de)
    comment_text = " ".join(comments)
    blocks = [b for b in re.split(r"(?:^|\s)-!- ", comment_text) if b]
    function = " ".join(b[len("FUNCTION:") :].strip() for b in blocks if b.startswith("FUNCTION:"))
    catalytic = any(EXPERIMENTAL in b for b in blocks if b.startswith("CATALYTIC ACTIVITY:"))
    ec = [(number, bool(evidence and EXPERIMENTAL in evidence)) for number, evidence in re.findall(r"EC=([\d.n\-]+)\s*(\{[^}]*\})?", description)]
    name = re.sub(r"\{[^}]*\}", "", " ".join(re.findall(r"(?:Full|Short|Alt)Name: [^;]*|Full=[^;]*", description)))
    return Entry(
        accessions=accessions,
        entry_name=entry_name,
        sequence="".join(sequence),
        fragment="Fragment" in description,
        organism=" ".join(organism),
        lineage=" ".join(lineage),
        taxid=taxid,
        keywords=keywords,
        go=go,
        tcdb=tcdb,
        transmem=transmem,
        ec=ec,
        name=name or description,
        function_text=function,
        catalytic_experimental=catalytic,
    )


# --------------------------------------------------------------------------- the gold set


class GoIndex:
    """The descendants (``is_a`` and ``part_of``) of a few GO roots, from the pinned ``go-basic.obo``."""

    def __init__(self, obo_text: str) -> None:
        from funsuite_bgc_np.go_ontology import GoOntology

        self.ontology = GoOntology.from_text(obo_text)
        roots = {*GO_TRANSPORT_ANY, *GO_NON_TRANSPORT_FUNCTIONS, *GO_MACROMOLECULE_TRANSPORT}
        self._below: dict[str, frozenset[str]] = {
            root: frozenset(t for t in self.ontology.terms if t == root or root in self.ontology.ancestors(t)) for root in roots
        }

    def is_below(self, term: str, root: str) -> bool:
        primary = self.ontology.check(term).primary_id or term
        return primary in self._below[root]


def read_family_names(refs: Path) -> dict[str, str]:
    """TCDB's name of each family (``tc_family_name`` of the installed ``tcdb.refs.tsv``)."""
    names: dict[str, str] = {}
    with refs.open(encoding="utf-8") as handle:
        for line in handle:
            _id, _tab, payload = line.partition("\t")
            record = json.loads(payload)
            if record.get("tc_family_name"):
                names[str(record["tc_family"])] = str(record["tc_family_name"])
    return names


def tc_family(tc_number: str) -> str:
    return ".".join(tc_number.split(".")[:3])


def tc_subfamily(tc_number: str) -> str:
    return ".".join(tc_number.split(".")[:4])


def tc_subclass(tc_number: str) -> str:
    return ".".join(tc_number.split(".")[:2])


def transport_signal(entry: Entry, go: GoIndex) -> str | None:
    """Why an entry is not a clean negative (``None``: it shows no sign of transport anywhere)."""
    if entry.tcdb:
        return "a TCDB cross-reference"
    if any(go.is_below(term, root) for term, _aspect, _evidence in entry.go for root in GO_TRANSPORT_ANY):
        return "a GO term below transport"
    if any(TRANSPORT_KEYWORD.search(keyword) for keyword in entry.keywords):
        return "a keyword naming transport"
    if any(number.startswith("7.") for number, _ in entry.ec):
        return "an EC number of class 7 (translocases)"
    if TRANSPORT_NAME.search(entry.name):
        return "a protein name that says transporter"
    return None


def experimental_non_transport_function(entry: Entry, go: GoIndex) -> str | None:
    """How an entry's non-transport function is evidenced (``None``: it is not)."""
    if any(experimental for _number, experimental in entry.ec):
        return "ec"
    if entry.catalytic_experimental:
        return "catalytic_activity_comment"
    for term, aspect, evidence in entry.go:
        if aspect == "F" and evidence in EXPERIMENTAL_GO and any(go.is_below(term, root) for root in GO_NON_TRANSPORT_FUNCTIONS):
            return "go_function"
    return None


def experimental_transport(entry: Entry, go: GoIndex) -> bool:
    """Whether an entry has an experimentally evidenced GO term below transporter activity or transmembrane transport that is not
    the transport of a protein or a nucleic acid."""
    return any(
        evidence in EXPERIMENTAL_GO
        and ((aspect == "F" and go.is_below(term, GO_TRANSPORT_FUNCTION)) or (aspect == "P" and go.is_below(term, GO_TRANSPORT_PROCESS)))
        and not any(go.is_below(term, root) for root in GO_MACROMOLECULE_TRANSPORT)
        for term, aspect, evidence in entry.go
    )


def curated_transporter(entry: Entry, go: GoIndex) -> bool:
    """The target clade's reviewed entries Swiss-Prot curated as transporters without an experiment on them: a keyword that names
    transport, a GO term below transporter activity or transmembrane transport (any evidence, not the transport of a protein or a nucleic
    acid), a transmembrane helix, no experimentally evidenced non-transport function. Their labels rest on similarity to characterized
    proteins, so they are a stratum (the recall of the clade the BGC genes come from), never a positive of the gate."""
    return (
        entry.clade == TARGET_CLADE
        and entry.transmem >= 1
        and any(TRANSPORT_KEYWORD.search(keyword) for keyword in entry.keywords)
        and any(
            ((aspect == "F" and go.is_below(term, GO_TRANSPORT_FUNCTION)) or (aspect == "P" and go.is_below(term, GO_TRANSPORT_PROCESS)))
            and not any(go.is_below(term, root) for root in GO_MACROMOLECULE_TRANSPORT)
            for term, aspect, _evidence in entry.go
        )
        and experimental_non_transport_function(entry, go) is None
    )


def classify(entry: Entry, go: GoIndex, family_names: Mapping[str, str]) -> tuple[str | None, str]:
    """``(role, why)`` of an entry: ``tcdb_listed`` / ``go_experimental`` (the positives of the gate), ``negative``,
    ``curated_similarity`` and ``tcdb_machinery`` (strata, in no count of the gate), or ``None`` with the reason it is in no set."""
    if entry.fragment or len(entry.sequence) < MIN_LENGTH:
        return None, "a fragment or under 50 residues"
    listed = [n for n in entry.tcdb if tc_subclass(n) in TRANSPORTER_SUBCLASSES]
    if listed:
        solute = [n for n in listed if not MACHINERY_FAMILY_NAME.search(family_names.get(tc_family(n), ""))]
        if solute:
            return "tcdb_listed", "DR TCDB " + ", ".join(sorted({tc_subclass(n) for n in solute}))
        return "tcdb_machinery", "DR TCDB in a family of protein or RNA machinery"
    if entry.tcdb:
        return None, "a TCDB cross-reference outside 1.A, 1.B, 2.A and 3.A"
    if experimental_transport(entry, go):
        return "go_experimental", "an experimentally evidenced GO transport term"
    if curated_transporter(entry, go):
        return "curated_similarity", "a transport keyword and a GO transport term (any evidence) and a transmembrane helix"
    signal = transport_signal(entry, go)
    if signal is not None:
        return None, signal
    how = experimental_non_transport_function(entry, go)
    if how is None:
        return None, "no experimentally evidenced function"
    return "negative", how


@dataclass
class GoldProtein:
    accession: str
    entry_name: str
    role: str  # tcdb_listed | go_experimental | negative (the gate) | curated_similarity | tcdb_machinery (strata)
    clade: str
    sequence: str
    accessions: list[str]
    tc_numbers: list[str]
    transmem: int
    cluster_enzyme: bool
    why: str

    @property
    def in_gate(self) -> bool:
        """A protein of the gate's counts: ``curated_similarity`` and ``tcdb_machinery`` proteins are strata, in none of them."""
        return self.role in ("tcdb_listed", "go_experimental", "negative")

    @property
    def positive(self) -> bool:
        """A positive of the gate."""
        return self.role in ("tcdb_listed", "go_experimental")

    @property
    def target(self) -> bool:
        """A known transporter of the target clade that has a transmembrane helix: what the rule's recall target counts."""
        return self.role in ("tcdb_listed", "go_experimental", "curated_similarity") and self.clade == TARGET_CLADE and self.transmem >= 1

    @property
    def families(self) -> set[str]:
        return {tc_family(n) for n in self.tc_numbers}

    @property
    def subfamilies(self) -> set[str]:
        return {tc_subfamily(n) for n in self.tc_numbers}


def build_gold(entries: Iterable[Entry], go: GoIndex, family_names: Mapping[str, str]) -> tuple[list[GoldProtein], Counter[str]]:
    gold: list[GoldProtein] = []
    left_out: Counter[str] = Counter()
    for entry in entries:
        role, why = classify(entry, go, family_names)
        if role is None:
            left_out[why] += 1
            continue
        gold.append(
            GoldProtein(
                accession=entry.accession,
                entry_name=entry.entry_name,
                role=role,
                clade=entry.clade,
                sequence=entry.sequence,
                accessions=entry.accessions,
                tc_numbers=list(entry.tcdb),
                transmem=entry.transmem,
                cluster_enzyme=role == "negative" and "gene cluster" in entry.function_text,
                why=why,
            )
        )
    gold.sort(key=lambda g: g.accession)
    return gold, left_out


# --------------------------------------------------------------------------- the search and the hold-out


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def check_pins(swissprot: Path, obo: Path) -> dict[str, Any]:
    """The Swiss-Prot file and the GO file must be the pinned ones (size and sha256), else refused."""
    from funsuite_bgc_np import go_db, refhits_db

    pinned = refhits_db.SWISSPROT_FUNGI.files[0]
    out: dict[str, Any] = {}
    for label, path, pin, release, url, licence in (
        ("swissprot_fungi", swissprot, pinned, refhits_db.SWISSPROT_FUNGI.release, pinned.url, refhits_db.SWISSPROT_FUNGI.licence),
        ("gene_ontology", obo, go_db.ONTOLOGY, go_db.RELEASE, go_db.ONTOLOGY.url, go_db.LICENCE),
    ):
        size, digest = path.stat().st_size, sha256_of(path)
        if size != pin.size or digest != pin.sha256:
            raise SystemExit(f"{path} is not the pinned {pin.name} (size {size} vs {pin.size}, sha256 {digest} vs {pin.sha256})")
        out[label] = {"file": pin.name, "release": release, "size": size, "sha256": digest, "url": url, "licence": licence}
    return out


def search_hits(proteins: Sequence[GoldProtein], work: Path, threads: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """DIAMOND of the gold proteins against the installed TCDB with the annotator's options but ``SEARCH_TARGETS`` targets; the
    table is kept in ``work`` and a rerun reads it."""
    from funsuite_bgc_np import tcdb_db as tdb
    from funsuite_bgc_np.refhits_db import blastp_command, parse_hits

    search = tdb.TcdbSearch()
    database = search.database()
    options = list(tdb.search_options())
    options[options.index("--max-target-seqs") + 1] = str(SEARCH_TARGETS)
    query = work / "gold.faa"
    query.write_text("".join(f">{p.accession}\n{p.sequence}\n" for p in proteins), encoding="utf-8")
    # the table is kept in ``work`` under the digest of the query it answers, so a rerun on another gold set never reads a stale one
    table = work / f"diamond_tcdb.{sha256_of(query)[:12]}.tsv"
    binary = tdb.diamond_binary()
    version = subprocess.run([binary, "version"], capture_output=True, text=True, check=True).stdout.strip()
    if not table.is_file():
        with tempfile.TemporaryDirectory(dir=work) as tmp:
            command = blastp_command(binary, database.dmnd, query, table, Path(tmp), threads, options)
            result = subprocess.run(command, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise SystemExit(f"DIAMOND failed (exit {result.returncode}): {result.stderr[-500:]}")
    hits = parse_hits(table.read_text(encoding="utf-8"))
    record = {
        "diamond_version": version,
        "options": options,
        "snapshot_date": database.snapshot,
        "fasta_sha256": database.fasta_sha256,
        "entries": database.entries,
        "annotator_options": list(tdb.search_options()),
    }
    return hits, record


def holdout_hits(hits: Sequence[Mapping[str, Any]], proteins: Mapping[str, GoldProtein], min_pident: float | None) -> dict[str, list[Mapping[str, Any]]]:
    """The hits of each query after the hold-out: targets whose accession is one of the query's own, or whose identity is at least
    ``min_pident``, are dropped; the first ``KEEP_TARGETS`` left, in DIAMOND's order, stay."""
    by_query: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for hit in hits:
        query = str(hit["qseqid"])
        accession = str(hit["sseqid"]).split("|", 1)[1]
        if accession in proteins[query].accessions:
            continue
        if min_pident is not None and float(hit["pident"]) >= min_pident:
            continue
        if len(by_query[query]) < KEEP_TARGETS:
            by_query[query].append(hit)
    return by_query


def best_hit(hits: Sequence[Mapping[str, Any]]) -> dict[str, Any] | None:
    """The annotator's best hit (``tcdb.BEST_HIT_RULE``), reduced to what the floors and the checks read."""
    if not hits:
        return None
    best = sorted(hits, key=lambda h: (-float(h["bitscore"]), float(h["evalue"]), str(h["sseqid"])))[0]
    tc = str(best["sseqid"]).split("|", 1)[0]
    return {
        "tc": tc,
        "family": tc_family(tc),
        "subfamily": tc_subfamily(tc),
        "tc_class": tc.split(".")[0],
        "identity": round(float(best["pident"]) / 100.0, 6),
        "q_coverage": round(float(best["qcovhsp"]) / 100.0, 6),
        "t_coverage": round(float(best["scovhsp"]) / 100.0, 6),
        "bitscore": float(best["bitscore"]),
        "evalue": float(best["evalue"]),
    }


# --------------------------------------------------------------------------- statistics


def wilson(successes: int, n: int) -> dict[str, float | int | None]:
    from funsuite_bgc_np.bgc_annotate.gpi_proxy import wilson_interval

    return wilson_interval(successes, n)


def rate(successes: int, n: int) -> float | None:
    return None if n == 0 else successes / n


def reaches(hit: Mapping[str, Any] | None, identity: float, q_coverage: float, t_coverage: float) -> bool:
    """Whether a best hit reaches the three family floors (the annotator then writes a TC family row, whatever the TC class)."""
    return (
        hit is not None
        and hit["identity"] >= identity - 1e-9
        and hit["q_coverage"] >= q_coverage - 1e-9
        and hit["t_coverage"] >= t_coverage - 1e-9
    )


def called(hit: Mapping[str, Any] | None, identity: float, q_coverage: float, t_coverage: float) -> bool:
    """Whether the protein is *called* a transporter: its best hit reaches the floors and is of a TC class the class map counts as
    transport (1 to 5 and 9; class 8, the accessory factors, gives no role)."""
    return hit is not None and hit["tc_class"] in MEMBRANE_CLASSES and reaches(hit, identity, q_coverage, t_coverage)


def confusion(proteins: Sequence[GoldProtein], hits: Mapping[str, Mapping[str, Any] | None], floors: tuple[float, float, float]) -> dict[str, int]:
    """Counts at one setting of the floors: tp, fn, fp, tn; the same of the proteins with a transmembrane helix (``*_tm``); and,
    among the called positives with a gold TC family, the proteins whose family is right and whose subfamily is right."""
    out = Counter(tp=0, fn=0, fp=0, tn=0, tp_tm=0, fn_tm=0, fp_tm=0, tn_tm=0, family_called=0, family_right=0)
    for protein in proteins:
        hit = hits.get(protein.accession)
        is_called = called(hit, *floors)
        key = ("tp" if is_called else "fn") if protein.positive else ("fp" if is_called else "tn")
        out[key] += 1
        if protein.transmem >= 1:
            out[key + "_tm"] += 1
        if protein.positive and is_called and protein.tc_numbers:
            out["family_called"] += 1
            out["family_right"] += hit["family"] in protein.families
    return dict(out)


def statistics(counts: Mapping[str, int]) -> dict[str, Any]:
    tp, fn, fp, tn = counts["tp"], counts["fn"], counts["fp"], counts["tn"]
    out: dict[str, Any] = {
        "sensitivity": wilson(tp, tp + fn),
        "specificity": wilson(tn, tn + fp),
        "ppv": wilson(tp, tp + fp),
    }
    tp_tm, fp_tm = counts["tp_tm"], counts["fp_tm"]
    out["ppv_with_tm"] = wilson(tp_tm, tp_tm + fp_tm)
    out["sensitivity_with_tm"] = wilson(tp_tm, tp_tm + counts["fn_tm"])
    out["family_right"] = wilson(counts["family_right"], counts["family_called"])
    return out


# --------------------------------------------------------------------------- the grid (numpy, over the gate's proteins)


def grid_floors() -> list[tuple[float, float, float]]:
    """The points of the grid, ``(identity, q_coverage, t_coverage)``, in the record's order."""
    return [(i, q, t) for i in IDENTITY_GRID for q in QUERY_COVERAGE_GRID for t in TARGET_COVERAGE_GRID]


@dataclass
class Arrays:
    """The gate's proteins as columns, for the vectorised grid."""

    accession: list[str]
    positive: Any
    in_gate: Any
    target: Any
    tm: Any
    identity: Any
    q_coverage: Any
    t_coverage: Any
    class_ok: Any
    cluster: Any

    def call_matrix(self, floors: Sequence[tuple[float, float, float]]) -> Any:
        """Boolean matrix (proteins x points): the protein is called at the point."""
        import numpy as np

        f = np.asarray(floors, dtype=float)
        eps = 1e-9
        return (
            self.class_ok[:, None]
            & (self.identity[:, None] >= f[None, :, 0] - eps)
            & (self.q_coverage[:, None] >= f[None, :, 1] - eps)
            & (self.t_coverage[:, None] >= f[None, :, 2] - eps)
        )


#: The counts of a point: the gate's confusion matrix, the same of its proteins with a transmembrane helix (``*_tm``), and the target clade's
#: known transporters with a helix that are called (``target_tp``) or not (``target_fn``).
STAT_NAMES = ("tp", "fn", "fp", "tn", "tp_tm", "fn_tm", "fp_tm", "tn_tm", "target_tp", "target_fn")


def arrays_of(proteins: Sequence[GoldProtein], best: Mapping[str, Mapping[str, Any] | None], clusters: Mapping[str, int]) -> Arrays:
    import numpy as np

    order = sorted(range(len(proteins)), key=lambda i: (clusters[proteins[i].accession], proteins[i].accession))
    rows = [proteins[i] for i in order]
    hit = [best.get(p.accession) for p in rows]
    return Arrays(
        accession=[p.accession for p in rows],
        positive=np.array([p.positive for p in rows]),
        in_gate=np.array([p.in_gate for p in rows]),
        target=np.array([p.target for p in rows]),
        tm=np.array([p.transmem >= 1 for p in rows]),
        identity=np.array([h["identity"] if h else 0.0 for h in hit]),
        q_coverage=np.array([h["q_coverage"] if h else 0.0 for h in hit]),
        t_coverage=np.array([h["t_coverage"] if h else 0.0 for h in hit]),
        class_ok=np.array([bool(h and h["tc_class"] in MEMBRANE_CLASSES) for h in hit]),
        cluster=np.array([clusters[p.accession] for p in rows]),
    )


def stat_columns(arrays: Arrays, calls: Any) -> dict[str, Any]:
    """The counts of each protein at each point (proteins x points, 0/1)."""
    pos, gate, tm, target = arrays.positive[:, None], arrays.in_gate[:, None], arrays.tm[:, None], arrays.target[:, None]
    return {
        "tp": calls & pos & gate,
        "fn": ~calls & pos & gate,
        "fp": calls & ~pos & gate,
        "tn": ~calls & ~pos & gate,
        "tp_tm": calls & pos & gate & tm,
        "fn_tm": ~calls & pos & gate & tm,
        "fp_tm": calls & ~pos & gate & tm,
        "tn_tm": ~calls & ~pos & gate & tm,
        "target_tp": calls & target,
        "target_fn": ~calls & target,
    }


def point_counts(columns: Mapping[str, Any]) -> list[dict[str, int]]:
    n = columns["tp"].shape[1]
    totals = {name: columns[name].sum(axis=0) for name in STAT_NAMES}
    return [{name: int(totals[name][j]) for name in STAT_NAMES} for j in range(n)]


# --------------------------------------------------------------------------- the clustering and the bootstrap


def cluster_gold(proteins: Sequence[GoldProtein], work: Path, threads: int) -> dict[str, int]:
    """Cluster ids of the gold proteins: single linkage over the pairs a DIAMOND all-against-all aligns at >= ``CLUSTER_IDENTITY`` %
    identity with >= ``CLUSTER_COVERAGE`` % of both (a family of paralogues is one unit of the bootstrap)."""
    from funsuite_bgc_np import tcdb_db as tdb

    faa, db = work / "gold.faa", work / "gold_db"
    table = work / f"gold_clusters.{sha256_of(faa)[:12]}.tsv"
    binary = tdb.diamond_binary()
    if not table.is_file():
        subprocess.run([binary, "makedb", "--in", str(faa), "--db", str(db), "--quiet", "--threads", str(threads)], check=True, capture_output=True)
        with tempfile.TemporaryDirectory(dir=work) as tmp:
            result = subprocess.run(
                [
                    binary, "blastp", "--db", str(db), "--query", str(faa), "--out", str(table), "--outfmt", "6", "qseqid", "sseqid", "pident",
                    "qcovhsp", "scovhsp", "--id", str(CLUSTER_IDENTITY), "--query-cover", str(CLUSTER_COVERAGE), "--subject-cover",
                    str(CLUSTER_COVERAGE), "--evalue", "1e-5", "--max-target-seqs", "0", "--threads", str(threads), "--tmpdir", tmp, "--quiet",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
        if result.returncode != 0:
            raise SystemExit(f"DIAMOND (clusters) failed: {result.stderr[-500:]}")
    parent = {p.accession: p.accession for p in proteins}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for line in table.read_text(encoding="utf-8").splitlines():
        a, b, *_ = line.split("\t")
        if a in parent and b in parent:
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[max(ra, rb)] = min(ra, rb)
    roots = sorted({find(p.accession) for p in proteins})
    index = {root: i for i, root in enumerate(roots)}
    return {p.accession: index[find(p.accession)] for p in proteins}


def cluster_sums(arrays: Arrays, columns: Mapping[str, Any]) -> tuple[Any, Any]:
    """Per-cluster sums of every confusion count at every point: an array (stats x clusters x points) and the cluster ids in its order.
    ``arrays`` is sorted by cluster."""
    import numpy as np

    ids, starts = np.unique(arrays.cluster, return_index=True)
    sums = np.stack([np.add.reduceat(columns[name].astype(np.int32), starts, axis=0) for name in STAT_NAMES])
    return sums, ids


def bootstrap(sums: Any, resamples: int, seed: int) -> Any:
    """Resample the clusters with replacement: an array (resamples x stats x points) of the summed counts."""
    import numpy as np

    n_clusters = sums.shape[1]
    rng = np.random.default_rng(seed)
    weights = rng.multinomial(n_clusters, [1.0 / n_clusters] * n_clusters, size=resamples).astype(np.float64)  # resamples x clusters
    return np.einsum("rc,scp->rsp", weights, sums.astype(np.float64))


def ratio(numerator: Any, denominator: Any) -> Any:
    import numpy as np

    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(denominator > 0, numerator / denominator, np.nan)


def choose_in_resamples(boot: Any, floors: Sequence[tuple[float, float, float]], recall_target: float) -> Any:
    """The rule of :func:`funsuite_bgc_np.bgc_annotate.tcdb_calibration.choose` on every resample at once: the index of the chosen point of
    each (the same arithmetic as the rule: among the points that reach the recall target, the highest precision; among those within the tie
    of it, the highest recall, then the highest floors); ``-1`` for a resample in which no point reaches the target."""
    import numpy as np

    from funsuite_bgc_np.bgc_annotate.tcdb_calibration import PRECISION_TIE

    t = {name: boot[:, i, :] for i, name in enumerate(STAT_NAMES)}
    recall = ratio(t["target_tp"], t["target_tp"] + t["target_fn"])
    prec = ratio(t["tp_tm"], t["tp_tm"] + t["fp_tm"])
    eligible = (recall >= recall_target - 1e-12) & ~np.isnan(prec)
    best = np.nanmax(np.where(eligible, prec, -np.inf), axis=1)[:, None]
    contenders = eligible & (prec >= best - PRECISION_TIE - 1e-12)
    rank = np.array([sorted(floors).index(f) for f in floors])  # lexicographic order of the floors, the last tie-break
    score = np.where(contenders, np.round(recall, 12) * 1e6 + rank / (len(floors) + 1), -np.inf)
    chosen = np.argmax(score, axis=1)
    return np.where(eligible.any(axis=1), chosen, -1)


def interval(values: Any) -> dict[str, float | None]:
    """The 2.5, 50 and 97.5 percentiles of a bootstrap distribution (NaN resamples left out)."""
    import numpy as np

    values = np.asarray(values, dtype=float)
    values = values[~np.isnan(values)]
    if values.size == 0:
        return {"low": None, "median": None, "high": None}
    low, median, high = np.percentile(values, [2.5, 50, 97.5])
    return {"low": round(float(low), 4), "median": round(float(median), 4), "high": round(float(high), 4)}


# --------------------------------------------------------------------------- the analysis

#: The floors in force when this card was written: the annotation pack's identity and query coverage (T274) and T485's target
#: coverage, "provisional until T282 calibrates it". The rule's reference point, and the point the record compares the choice to.
PROVISIONAL = (0.25, 0.60, 0.40)


def floors_dict(floors: Sequence[float]) -> dict[str, float]:
    return {"identity": floors[0], "q_coverage": floors[1], "t_coverage": floors[2]}


def summary_at(proteins: Sequence[GoldProtein], best: Mapping[str, Mapping[str, Any] | None], floors: tuple[float, float, float]) -> dict[str, Any]:
    counts = confusion(proteins, best, floors)
    return {"floors": floors_dict(floors), "counts": counts, **statistics(counts)}


def called_share(proteins: Sequence[GoldProtein], best: Mapping[str, Mapping[str, Any] | None], floors: tuple[float, float, float]) -> dict[str, Any]:
    """The share of ``proteins`` a TC family is called for, with its Wilson interval."""
    return wilson(sum(1 for g in proteins if called(best.get(g.accession), *floors)), len(proteins))


def strata_at(
    gate: Sequence[GoldProtein],
    curated: Sequence[GoldProtein],
    machinery: Sequence[GoldProtein],
    best: Mapping[str, Mapping[str, Any] | None],
    floors: tuple[float, float, float],
) -> dict[str, Any]:
    """The measurement at one point, by stratum: clades, the two kinds of positive, the hard negatives, the target clade's recall, the
    machinery proteins."""
    negatives = [g for g in gate if not g.positive]
    out: dict[str, Any] = {"all": summary_at(gate, best, floors)}
    for clade in (*CLADES, "other"):
        subset = [g for g in gate if g.clade == clade]
        if subset:
            out[f"clade_{clade}"] = summary_at(subset, best, floors)
    out["positives_tcdb_listed"] = summary_at([g for g in gate if g.role == "tcdb_listed"] + negatives, best, floors)
    out["positives_go_experimental"] = summary_at([g for g in gate if g.role == "go_experimental"] + negatives, best, floors)
    out["negatives_with_transmembrane_helix"] = summary_at([g for g in negatives if g.transmem >= 1], best, floors)
    out["negatives_gene_cluster_enzymes"] = summary_at([g for g in negatives if g.cluster_enzyme], best, floors)
    out["negatives_pezizomycotina"] = summary_at([g for g in negatives if g.clade == TARGET_CLADE], best, floors)
    targets = [g for g in (*gate, *curated) if g.target]
    out["target_clade_recall"] = {
        "known_transporters_with_a_helix": called_share(targets, best, floors),
        "of_which_gold_positives": called_share([g for g in targets if g.role != "curated_similarity"], best, floors),
        "of_which_curated_by_similarity": called_share([g for g in targets if g.role == "curated_similarity"], best, floors),
    }
    out["protein_machinery_called"] = called_share(list(machinery), best, floors)  # TCDB-listed, in no count of the gate
    return out


def false_calls_by_family(gate: Sequence[GoldProtein], best: Mapping[str, Mapping[str, Any] | None], floors: tuple[float, float, float], names: Mapping[str, str], top: int = 15) -> list[dict[str, Any]]:
    """The TCDB families the false calls (negatives called) come from, with the share they make of all false calls."""
    count: Counter[str] = Counter()
    for g in gate:
        hit = best.get(g.accession)
        if not g.positive and called(hit, *floors):
            count[hit["family"]] += 1  # type: ignore[index]
    total = sum(count.values())
    return [{"family": f, "name": names.get(f), "false_calls": n, "share": round(n / total, 4)} for f, n in count.most_common(top)]


def missed_proteins(proteins: Sequence[GoldProtein], best: Mapping[str, Mapping[str, Any] | None], floors: tuple[float, float, float]) -> dict[str, int]:
    """Why the proteins that should be called and are not are not: no hit at all, a hit of another class, or the floor(s) the best hit
    misses."""
    reasons: Counter[str] = Counter()
    for g in proteins:
        hit = best.get(g.accession)
        if called(hit, *floors):
            continue
        if hit is None:
            reasons["no hit"] += 1
        elif hit["tc_class"] not in MEMBRANE_CLASSES:
            reasons[f"best hit of TCDB class {hit['tc_class']}"] += 1
        else:
            missed = [k for k, v, f in (("identity", hit["identity"], floors[0]), ("query coverage", hit["q_coverage"], floors[1]), ("target coverage", hit["t_coverage"], floors[2])) if v < f - 1e-9]
            reasons["below " + " and ".join(missed)] += 1
    return dict(sorted(reasons.items(), key=lambda kv: -kv[1]))


def subfamily_table(gate: Sequence[GoldProtein], best: Mapping[str, Mapping[str, Any] | None], family_floors: tuple[float, float, float]) -> list[dict[str, Any]]:
    """For each pair of subfamily floors (identity, both coverages) among the proteins whose best hit reaches the family floors: how many
    TCDB-listed positives reach the subfamily and have its subfamily right, and how many negatives reach it."""
    rows = []
    listed = [g for g in gate if g.role == "tcdb_listed"]
    negatives = [g for g in gate if not g.positive]
    for identity in (0.30, 0.35, 0.40, 0.45, 0.50, 0.60):
        for coverage in (0.50, 0.60, 0.70, 0.80):
            def reaches(hit: Mapping[str, Any] | None, identity: float = identity, coverage: float = coverage) -> bool:
                return (
                    called(hit, *family_floors)
                    and hit["identity"] >= identity - 1e-9  # type: ignore[index]
                    and min(hit["q_coverage"], hit["t_coverage"]) >= coverage - 1e-9  # type: ignore[index]
                )

            reached = [g for g in listed if reaches(best.get(g.accession))]
            right = sum(best[g.accession]["subfamily"] in g.subfamilies for g in reached)  # type: ignore[index]
            rows.append(
                {
                    "identity": identity,
                    "coverage": coverage,
                    "positives_reached": len(reached),
                    "subfamily_right": wilson(right, len(reached)),
                    "negatives_reached": sum(1 for g in negatives if reaches(best.get(g.accession))),
                }
            )
    return rows


def af293_effect(tree: Path, floors_by_name: Mapping[str, tuple[float, float, float]], watch: Sequence[str]) -> dict[str, Any]:
    """What each setting of the floors does to the TCDB rows of a real BGC Annotate tree (Af293's, whose DIAMOND tables the annotator kept
    in ``bgc_annotate/raw/tcdb/<chunk>/``; give the tree as it was before the floors changed): the genes with a TC family row, and the
    genes that gain or lose it between the settings. The protein class, the role and the transmembrane count are the tree's own
    (``exports/fungi_bgc_annotated_genes.tsv``), for reading, not for deciding."""
    import csv

    from funsuite_bgc_np.refhits_db import parse_hits
    from funsuite_bgc_np.results_layout import ResultsLayout

    csv.field_size_limit(1 << 30)
    root = ResultsLayout(tree).step_folder("bgc_annotate")  # either layout: a fresh tree keeps the step in d_step2_bgc_annotate
    seq_loci: dict[str, set[str]] = defaultdict(set)
    for path in sorted((root / "evidence").glob("*.tsv")):
        if path.name.endswith(".bgc.tsv"):
            continue
        with path.open(encoding="utf-8") as handle:
            reader = csv.DictReader(handle, delimiter="\t")
            if "seq_key" not in (reader.fieldnames or ()):
                continue
            for row in reader:
                seq_loci[row["seq_key"]].add(row["locus_tag"])
    genes: dict[str, dict[str, str]] = {}
    with (root / "exports" / "fungi_bgc_annotated_genes.tsv").open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            genes[row["locus_tag"]] = row
    hits: list[dict[str, Any]] = []
    for table in sorted((root / "raw" / "tcdb").glob("*/diamond_tcdb.tsv")):
        hits += parse_hits(table.read_text(encoding="utf-8"))
    by_query: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for hit in hits:
        by_query[str(hit["qseqid"])].append(hit)
    best_by_seq = {key: best_hit(group) for key, group in by_query.items()}
    called_sets: dict[str, dict[str, dict[str, Any]]] = {}
    for name, floors in floors_by_name.items():
        found: dict[str, dict[str, Any]] = {}
        for key, hit in best_by_seq.items():
            if hit is not None and reaches(hit, *floors):  # the annotator writes a row whatever the class
                for locus in seq_loci.get(key, ()):
                    found[locus] = hit
        called_sets[name] = found

    def describe(locus: str, hit: Mapping[str, Any]) -> dict[str, Any]:
        gene = genes.get(locus, {})
        return {
            "locus_tag": locus,
            "best_hit": hit["tc"],
            "identity": hit["identity"],
            "q_coverage": hit["q_coverage"],
            "t_coverage": hit["t_coverage"],
            "tm_count": gene.get("tm_count") or None,
            "protein_class_before": gene.get("protein_class") or None,
            "role_before": gene.get("role") or None,
        }

    names = list(floors_by_name)
    out: dict[str, Any] = {
        "tree": "an Af293 (GCF_000002655.1) BGC Annotate tree, 1,066 BGC genes, read as it was before the floors changed: the DIAMOND tables the annotator kept "
        "and the gene table of its exports (`*_before`: the class and role the tree gave, for reading)",
        "genes_in_tree": len(genes),
        "proteins_with_a_hit": len(best_by_seq),
        "settings": {name: {"floors": floors_dict(floors_by_name[name]), "genes_with_a_family_row": len(called_sets[name])} for name in names},
        "changes": {},
        "watched": {},
    }
    for before, after in zip(names, names[1:], strict=False):
        gained = sorted(set(called_sets[after]) - set(called_sets[before]))
        lost = sorted(set(called_sets[before]) - set(called_sets[after]))
        out["changes"][f"{before}_to_{after}"] = {
            "gained": [describe(g, called_sets[after][g]) for g in gained],
            "lost": [describe(g, called_sets[before][g]) for g in lost],
        }
    for locus in watch:
        best_for = None
        for key, loci in seq_loci.items():
            if locus in loci:
                best_for = best_by_seq.get(key)
        out["watched"][locus] = {"best_hit": None if best_for is None else {k: best_for[k] for k in ("tc", "identity", "q_coverage", "t_coverage")}, "has_a_family_row": {name: locus in called_sets[name] for name in names}}
    return out


# --------------------------------------------------------------------------- the run

CRITERION_TEXT = (
    "Among the points of the grid that call a TC family for at least target_recall of the known transporters of the target clade "
    "(Pezizomycotina) that have a transmembrane helix, the one with the highest precision of the end-to-end call (a TC family is called "
    "AND the protein has a transmembrane helix: the check of P7 and of T522's transport rule) over the experimentally evidenced gold set; "
    "among the points within precision_tie of that precision, the one with the highest recall, then the highest floors."
)
CAVEATS = (
    "Transmembrane helices are Swiss-Prot's FT TRANSMEM features, mostly predictions: a stand-in for the TM check of reconciliation, "
    "never DeepTMHMM2's call.",
    "TCDB-listed positives are proteins TCDB itself classifies by their similarity to its other entries, so the TC family and subfamily "
    "they are 'right' about is partly circular (an upper bound); the negatives, never in TCDB, are the independent part of the measurement.",
    "The call here is TCDB's alone. In a run the class map puts the domain classes of enzymes before TCDB's and reconciliation's P7 and "
    "T522's rule weigh the call, so a false call here is not a false transport role: the false calls come mostly from TCDB families that hold "
    "enzymes or components of machinery (see false_calls_by_family), which no floor removes (card T539).",
    "The experimentally evidenced positives are yeast-heavy (Pezizomycotina, the clade of the BGC genes, are 62 of the 622): the target "
    "clade's recall therefore also counts the reviewed Pezizomycotina entries Swiss-Prot curated as transporters by similarity (a transport "
    "keyword, a GO transport term of any evidence and a transmembrane helix), whose labels are homology-based, not experimental.",
    "DIAMOND's hit list is the 50-target search with the hold-out applied after it, not a search of a database without the dropped "
    "targets; the two differ only in the tail of low-scoring targets.",
    "The pooled precision is a lower bound of the pipeline's: reconciliation's class map puts the domain classes of the enzymes before "
    "TCDB's, so most false calls are not transport roles.",
)


def tcdb_references() -> Path:
    from funsuite_bgc_np import tcdb_db as tdb

    return tdb.tcdb_root() / tdb.DATABASE_FILES["refs"]


def pooled_gold_rule(points: Sequence[Mapping[str, Any]], provisional: Mapping[str, float], tolerance: float = 0.02) -> dict[str, float]:
    """The rule of this study's first draft, kept as a comparison: the highest end-to-end sensitivity over the pooled gold set whose
    end-to-end precision is within ``tolerance`` of the provisional floors', among the points within 0.005 of it the most precise. It
    ignores the target clade, and it chooses a target-coverage floor of 0.60 that loses the Pezizomycotina transporters (see the record)."""
    from funsuite_bgc_np.bgc_annotate import tcdb_calibration as cal

    def at(point: Mapping[str, Any]) -> tuple[float, float, float]:
        return tuple(point["floors"][k] for k in cal.FLOOR_KEYS)  # type: ignore[return-value]

    reference = next(p for p in points if at(p) == tuple(provisional[k] for k in cal.FLOOR_KEYS))
    precision0 = cal.end_to_end_precision(reference["counts"])
    eligible = [p for p in points if (cal.end_to_end_precision(p["counts"]) or 0) >= (precision0 or 0) - tolerance - 1e-12]
    best = max(cal.end_to_end_sensitivity(p["counts"]) or 0 for p in eligible)
    contenders = [p for p in eligible if (cal.end_to_end_sensitivity(p["counts"]) or 0) >= best - 0.005 - 1e-12]
    chosen = max(contenders, key=lambda p: (round(cal.end_to_end_precision(p["counts"]) or 0, 12), at(p)))
    return dict(zip(cal.FLOOR_KEYS, at(chosen), strict=True))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--swissprot", required=True, type=Path, help="the pinned uniprot_sprot_fungi.dat.gz")
    parser.add_argument("--go-obo", required=True, type=Path, help="the pinned go-basic.obo")
    parser.add_argument("--work", required=True, type=Path, help="a scratch directory (the gold set, DIAMOND's tables)")
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--resamples", type=int, default=BOOTSTRAP_RESAMPLES)
    parser.add_argument("--af293-tree", type=Path, help="an Af293 results tree with bgc_annotate/raw/tcdb (read only): its effect is recorded")
    parser.add_argument("--watch", action="append", default=["AFUA_6G00440"], help="a locus tag whose TCDB hit the Af293 section lists")
    parser.add_argument("--write-record", action="store_true", help="write the package resource the tests read")
    args = parser.parse_args(argv)

    import numpy as np

    from funsuite_bgc_np import __version__ as funsuite_version
    from funsuite_bgc_np.bgc_annotate import tcdb_calibration as cal
    from funsuite_bgc_np.refhits_db import BENCHMARK_NEIGHBOUR_MIN_PIDENT

    print(f"funsuite_bgc_np from {Path(sys.modules['funsuite_bgc_np'].__file__).resolve()}", flush=True)
    args.work.mkdir(parents=True, exist_ok=True)
    pins = check_pins(args.swissprot, args.go_obo)
    names = read_family_names(tcdb_references())
    go = GoIndex(args.go_obo.read_text(encoding="utf-8"))
    with gzip.open(args.swissprot, "rt", encoding="utf-8") as handle:
        gold, left_out = build_gold(parse_entries(handle), go, names)
    gate = [g for g in gold if g.in_gate]
    curated = [g for g in gold if g.role == "curated_similarity"]
    machinery = [g for g in gold if g.role == "tcdb_machinery"]
    scored = [*gate, *curated]
    by_accession = {g.accession: g for g in gold}
    print(
        f"gold set: {sum(g.positive for g in gate)} positives, {sum(not g.positive for g in gate)} negatives; strata: {len(curated)} curated by "
        f"similarity, {len(machinery)} machinery; {sum(g.target for g in scored)} target-clade transporters with a helix",
        flush=True,
    )

    hits, search = search_hits(gold, args.work, args.threads)
    clusters = cluster_gold(gold, args.work, args.threads)
    best_by_holdout = {
        name: {g.accession: best_hit(holdout_hits(hits, by_accession, pident).get(g.accession, [])) for g in gold} for name, pident in HOLDOUTS.items()
    }
    best = best_by_holdout[PRIMARY_HOLDOUT]
    floors = grid_floors()
    provisional_index = floors.index(PROVISIONAL)

    def grid_of(subset: Sequence[GoldProtein], best_hits: Mapping[str, Mapping[str, Any] | None]) -> tuple[Arrays, Any, list[dict[str, int]]]:
        arrays = arrays_of(subset, best_hits, clusters)
        columns = stat_columns(arrays, arrays.call_matrix(floors))
        return arrays, columns, point_counts(columns)

    arrays, columns, counts = grid_of(scored, best)

    def point_record(floor: tuple[float, float, float], count: Mapping[str, int]) -> dict[str, Any]:
        tp, fn, fp, tn = count["tp"], count["fn"], count["fp"], count["tn"]
        sens_tm, prec_tm, recall = cal.end_to_end_sensitivity(count), cal.end_to_end_precision(count), cal.target_recall(count)
        return {
            "floors": floors_dict(floor),
            "counts": dict(count),
            "sensitivity": None if tp + fn == 0 else round(tp / (tp + fn), 4),
            "specificity": None if tn + fp == 0 else round(tn / (tn + fp), 4),
            "ppv": None if tp + fp == 0 else round(tp / (tp + fp), 4),
            "sensitivity_with_tm": None if sens_tm is None else round(sens_tm, 4),
            "ppv_with_tm": None if prec_tm is None else round(prec_tm, 4),
            "target_recall": None if recall is None else round(recall, 4),
        }

    points = [point_record(f, c) for f, c in zip(floors, counts, strict=True)]
    chosen_floors = cal.choose_floors(points, cal.TARGET_RECALL)
    chosen = (chosen_floors["identity"], chosen_floors["q_coverage"], chosen_floors["t_coverage"])
    chosen_index = floors.index(chosen)
    print(f"the rule chooses {chosen_floors} (the provisional point is {floors_dict(PROVISIONAL)})", flush=True)

    # the bootstrap over clusters
    sums, _ids = cluster_sums(arrays, columns)
    boot = bootstrap(sums, args.resamples, BOOTSTRAP_SEED)
    t = {name: boot[:, i, :] for i, name in enumerate(STAT_NAMES)}
    sens, spec, ppv = ratio(t["tp"], t["tp"] + t["fn"]), ratio(t["tn"], t["tn"] + t["fp"]), ratio(t["tp"], t["tp"] + t["fp"])
    sens_tm, ppv_tm = ratio(t["tp_tm"], t["tp_tm"] + t["fn_tm"]), ratio(t["tp_tm"], t["tp_tm"] + t["fp_tm"])
    recall = ratio(t["target_tp"], t["target_tp"] + t["target_fn"])

    def boot_at(index: int) -> dict[str, Any]:
        return {
            "sensitivity": interval(sens[:, index]),
            "specificity": interval(spec[:, index]),
            "ppv": interval(ppv[:, index]),
            "sensitivity_with_tm": interval(sens_tm[:, index]),
            "ppv_with_tm": interval(ppv_tm[:, index]),
            "target_recall": interval(recall[:, index]),
        }

    picked = choose_in_resamples(boot, floors, cal.TARGET_RECALL)
    reached = picked >= 0
    stability = {
        key: {format(v, "g"): round(float(np.mean([floors[i][axis] == v for i in picked[reached]])), 4) for v in sorted({f[axis] for f in floors})}
        for axis, key in enumerate(cal.FLOOR_KEYS)
    }
    bootstrap_record = {
        "unit": f"clusters of the proteins (single linkage at >= {CLUSTER_IDENTITY} % identity and >= {CLUSTER_COVERAGE} % coverage of both)",
        "clusters": int(sums.shape[1]),
        "resamples": args.resamples,
        "seed": BOOTSTRAP_SEED,
        "intervals_95": {"provisional": boot_at(provisional_index), "chosen": boot_at(chosen_index)},
        "difference_chosen_minus_provisional_95": {
            "target_recall": interval(recall[:, chosen_index] - recall[:, provisional_index]),
            "sensitivity_with_tm": interval(sens_tm[:, chosen_index] - sens_tm[:, provisional_index]),
            "ppv_with_tm": interval(ppv_tm[:, chosen_index] - ppv_tm[:, provisional_index]),
            "specificity": interval(spec[:, chosen_index] - spec[:, provisional_index]),
        },
        "the_rule_in_every_resample": {
            "share_reaching_the_recall_target_at_all": round(float(np.mean(reached)), 4),
            "share_choosing_the_chosen_point": round(float(np.mean(picked == chosen_index)), 4),
            "share_by_floor_value": stability,
        },
    }

    # robustness: other hold-outs, the rule's first draft, the recall target
    robustness: dict[str, Any] = {}
    for name in HOLDOUTS:
        _a, _c, hold_counts = grid_of(scored, best_by_holdout[name])
        hold_points = [point_record(f, c) for f, c in zip(floors, hold_counts, strict=True)]
        rule = cal.choose_floors(hold_points, cal.TARGET_RECALL)
        robustness[f"holdout_{name}"] = {
            "rule_chooses": rule,
            "this_study_chosen_point": hold_points[chosen_index],
            "provisional_point": hold_points[provisional_index],
        }
    pooled = pooled_gold_rule(points, floors_dict(PROVISIONAL))
    pooled_index = floors.index((pooled["identity"], pooled["q_coverage"], pooled["t_coverage"]))
    robustness["pooled_gold_only_rule"] = {
        "what": "the rule of the first draft (highest end-to-end sensitivity over the pooled gold set with the end-to-end precision within 0.02 of the "
        "provisional floors'): no target-clade recall",
        "chooses": pooled,
        "its_point": points[pooled_index],
        "this_study_chosen_point": points[chosen_index],
        "provisional_point": points[provisional_index],
    }
    frontier = []
    for target in (0.95, 0.96, 0.97, 0.98, 0.99, 0.995):
        try:
            rule = cal.choose_floors(points, target)
        except cal.CalibrationError:
            frontier.append({"target_recall_asked": target, "chosen": None})
            continue
        index = floors.index((rule["identity"], rule["q_coverage"], rule["t_coverage"]))
        frontier.append(
            {
                "target_recall_asked": target,
                "chosen": rule,
                **{k: points[index][k] for k in ("target_recall", "ppv_with_tm", "sensitivity_with_tm", "sensitivity", "specificity")},
            }
        )

    at_points = {"provisional": PROVISIONAL, "chosen": chosen, "pooled_gold_only_rule": (pooled["identity"], pooled["q_coverage"], pooled["t_coverage"])}
    targets = [g for g in scored if g.target]
    record: dict[str, Any] = {
        "format": cal.RECORD_FORMAT,
        "method": cal.METHOD,
        "measured_on": date.today().isoformat(),
        "script": "tests/benchmark/tcdb_floor_calibration.py",
        "funsuite_version": funsuite_version,
        "criterion": {
            "text": CRITERION_TEXT,
            "target_recall": cal.TARGET_RECALL,
            "precision_tie": cal.PRECISION_TIE,
            "target_clade": TARGET_CLADE,
            "reference_point": "provisional",
        },
        "provisional": floors_dict(PROVISIONAL),
        "chosen": chosen_floors,
        "unchanged": {
            "subfamily": "identity >= 0.40 with query and target coverage >= 0.70 (not changed by this study: the subfamily is right for "
            "about 99 % of the TCDB-listed proteins that reach it at every setting, so the floors it varies only the false calls of the negatives; see subfamily)",
            "substrate": "identity >= 0.60 with both coverages >= 0.80 (not measured: no gold set of the substrates of fungal transporters independent of TCDB)",
        },
        "tcdb": search,
        "sources": pins,
        "gold": {
            "definition": {
                "tcdb_listed": "a reviewed fungal entry with a DR TCDB cross-reference to a TC number of subclass 1.A, 1.B, 2.A or 3.A, in a family that is not "
                "protein or RNA machinery",
                "go_experimental": "no TCDB cross-reference, a GO term below transporter activity or transmembrane transport (not protein or nucleocytoplasmic "
                "transport) with an experimental evidence code",
                "negative": "an experimentally evidenced non-transport function and no sign of transport anywhere (see the script's docstring)",
                "curated_similarity": "a reviewed Pezizomycotina entry with a transport keyword, a GO transport term of any evidence and a transmembrane helix, no "
                "TCDB cross-reference and no experimentally evidenced non-transport function: a stratum, in no count of the gate",
                "tcdb_machinery": "DR TCDB only in families of protein or RNA machinery (a stratum, in no count of the gate)",
                "target": "a tcdb_listed, go_experimental or curated_similarity protein of the target clade with a transmembrane helix",
            },
            "counts": {
                "positives": sum(g.positive for g in gate),
                "negatives": sum(not g.positive for g in gate),
                "target_clade_transporters_with_a_helix": len(targets),
                "by_role": dict(sorted(Counter(g.role for g in gold).items())),
                "by_role_and_clade": {f"{role}/{clade}": n for (role, clade), n in sorted(Counter((g.role, g.clade) for g in gold).items())},
                "with_transmembrane_helix": {role: sum(1 for g in gold if g.role == role and g.transmem >= 1) for role in sorted({g.role for g in gold})},
                "negatives_gene_cluster_enzymes": sum(g.cluster_enzyme for g in gold),
                "entries_left_out_by_reason": dict(left_out.most_common()),
            },
            "list_sha256": hashlib.sha256("\n".join(f"{g.accession}\t{g.role}" for g in gold).encode("utf-8")).hexdigest(),
            "positives": {role: [g.accession for g in gold if g.role == role] for role in ("tcdb_listed", "go_experimental", "curated_similarity", "tcdb_machinery")},
        },
        "holdout": {
            "primary": PRIMARY_HOLDOUT,
            "rules": {
                "near95": f"targets dropped: the query's own accessions and every target aligned at >= {BENCHMARK_NEIGHBOUR_MIN_PIDENT:g} % identity",
                "own": "targets dropped: the query's own accessions",
                "near80": "targets dropped: the query's own accessions and every target aligned at >= 80 % identity",
            },
            "targets_searched": SEARCH_TARGETS,
            "targets_kept": KEEP_TARGETS,
        },
        "grid": {
            "axes": {"identity": list(IDENTITY_GRID), "q_coverage": list(QUERY_COVERAGE_GRID), "t_coverage": list(TARGET_COVERAGE_GRID)},
            "call": f"best hit reaches the three floors and is of a TC class in {list(MEMBRANE_CLASSES)}",
            "points": points,
        },
        "at": {name: strata_at(gate, curated, machinery, best, point) for name, point in at_points.items()},
        "bootstrap": bootstrap_record,
        "robustness": robustness,
        "frontier": frontier,
        "false_calls_by_family": {name: false_calls_by_family(gate, best, point, names) for name, point in at_points.items()},
        "missed": {
            name: {
                "gate_positives": missed_proteins([g for g in gate if g.positive], best, point),
                "target_clade_transporters": missed_proteins(targets, best, point),
            }
            for name, point in at_points.items()
        },
        "subfamily": subfamily_table(gate, best, chosen),
        "caveats": list(CAVEATS),
    }
    if args.af293_tree is not None:
        record["af293"] = af293_effect(args.af293_tree, {"provisional": PROVISIONAL, "chosen": chosen}, args.watch)
    problems = cal.record_problems(cal.parse_record(json.dumps(record)))
    if problems:
        raise SystemExit("the record contradicts its own rule: " + "; ".join(problems))
    text = json.dumps(record, indent=1, sort_keys=False) + "\n"
    (args.work / "floor_calibration.json").write_text(text, encoding="utf-8")
    summary = {name: {k: record["at"][name]["all"][k] for k in ("floors", "counts")} | {"target": record["at"][name]["target_clade_recall"]["known_transporters_with_a_helix"]} for name in at_points}
    print(json.dumps(summary, indent=1))
    print(json.dumps(bootstrap_record["difference_chosen_minus_provisional_95"], indent=1))
    if args.write_record:
        target = Path(cal.__file__).resolve().parents[1] / "resources" / Path(*cal.RECORD_FILE)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        print(f"wrote {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
