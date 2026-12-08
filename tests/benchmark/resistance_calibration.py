#!/usr/bin/env python
"""Calibrate the resistance submodule (T696, board decision 79; the T282 pattern; the twin of ``virulence_calibration.py``). A maintainer script, never run by a pipeline.

Six measurements, one command each; each writes (with ``--write-record``) the record the package reads and the tests check, under ``src/funsuite_bgc_np/resources/resistance/``.
The statistics, the rules and the layout are ``bgc_annotate/resistance_calibration.py`` (and T688's ``virulence_calibration.py``, imported); this script is the input and output.
``docs/benchmarks/resistance_calibration.md`` is the report; ``docs/bgc_annotate.md`` §33.12 the specification.

**The panel is proposed** (``resources/resistance/calibration_panel.yaml``, made by ``panel``): the PI owes the held-out list T441 and T619 share and may replace it. Genomes are downloaded
by pinned accession into ``--work`` (never into a checkout) by ``fetch``; then each genome is mined with **antiSMASH only** at the minimal profile and annotated by ``self_resistance`` alone
(``batch.sh`` of the run: ``funsuite bgc-mining <genome> --tools antismash --antismash-annotation-profile minimal --skip-bigscape --skip-mibig-blast --skip-corefinder`` and ``funsuite
bgc-annotate <sample> --annotators self_resistance``). **Every yield below is for that tool set** (one detector, antiSMASH 8.0.4 at ``--hmmdetection-strictness relaxed``, no f-BGM, FunBGCeX,
CASSIS, ICSBGC or CoreFinder): another detector set gives other BGC spans and other yields.

    PYTHONPATH=<worktree>/src FUNSUITE_BUSCO_LINEAGES_DIR=<lean install> FUNSUITE_TAXDUMP_DIR=<taxdump> FUNSUITE_CURATED_BGC_DIR=<curated_bgc> FUNSUITE_REFHITS_DIR=<refhits> \\
        FUNSUITE_MIBIG_BLAST_ENV=<env> python tests/benchmark/resistance_calibration.py m3 --work <dir> [--write-record]

``m1`` precision on the fungal decoy set: A, the marker-match half over the 427 Ascomycota MIBiG entries (no genome); B, the whole criterion on the entries whose strain is in the panel,
with the curated cluster as the BGC. ``m2`` recall on T693's documented pairs, with the stage at which the criterion fired. ``m3`` background yield per genome, by gene family, and the
rule variants. ``m4`` boundary sensitivity (from M3's rows). ``m5`` separation from the clinical markers of *A. fumigatus* A1163. ``m6`` the lineage-set choice. ``survey`` (read-only, writes no record) counts, for each candidate reference, the
candidate genes it has an entry for and the verdicts it can return (``resistance_reference_survey.py`` holds the rules; the report's section 7 the table). ``variants``, ``reduce`` and ``roles`` (read-only too) measure whether excluding a candidate that is the cluster's own enzyme would improve the candidates: ``variants`` counts four rule variants over the candidates and crosses them with the survey's verdicts, ``reduce`` cuts the kept BGC Mining reports to named clusters so BGC Annotate can be run on them, ``roles`` replays reconciliation on such a run with and without the reference hits of the genome's own strain or species (``resistance_candidate_variants.py`` holds the rules; the report's section 8 the tables).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Any

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

REPO = Path(__file__).resolve().parents[2]
RESOURCES = REPO / "src" / "funsuite_bgc_np" / "resources" / "resistance"
SCRIPT = "tests/benchmark/resistance_calibration.py"
PANEL_PATH = RESOURCES / "calibration_panel.yaml"

#: A curated cluster counts as found in an assembly when at least this share of its proteins has a near-identical copy in it (>= 95 % identity, both coverages >= 90 %).
LOCUS_MIN_FRACTION = 0.60
LOCUS_IDENTITY, LOCUS_COVERAGE = 95.0, 90.0
#: The Swiss-Prot Fungi proteins that stand for the clinical markers of A. fumigatus (measurement 5). The card's eight, then the other subunits of complex II; each is mapped onto A1163's proteome by DIAMOND.
CLINICAL_REFERENCES: tuple[dict[str, str], ...] = (
    {"marker": "Cyp51A", "accession": "Q4WNT5", "listed_by_card": "yes", "note": "sterol 14-alpha demethylase A (azole target; TR34/L98H, G54, M220)"},
    {"marker": "Cyp51B", "accession": "E9QY26", "listed_by_card": "yes", "note": "sterol 14-alpha demethylase B"},
    {"marker": "Hmg1", "accession": "Q4WHZ1", "listed_by_card": "yes", "note": "HMG-CoA reductase 1 (hmg1 mutations in azole resistance)"},
    {"marker": "Hmg2", "accession": "Q4WSY2", "listed_by_card": "yes", "note": "HMG-CoA reductase 2"},
    {"marker": "Fks1", "accession": "P38631", "listed_by_card": "yes", "note": "1,3-beta-glucan synthase catalytic subunit (echinocandin target); S. cerevisiae FKS1 is the Swiss-Prot Fungi reference, A. fumigatus has none reviewed"},
    {"marker": "SdhB", "accession": "P21801", "listed_by_card": "yes", "note": "succinate dehydrogenase iron-sulfur subunit (SDHI target); S. cerevisiae SDH2, no reviewed A. fumigatus entry"},
    {"marker": "beta-tubulin", "accession": "Q4WA70", "listed_by_card": "yes", "note": "tubulin beta chain, AFUA_7G00250 (benzimidazole target)"},
    {"marker": "cytochrome b", "accession": "P56630", "listed_by_card": "yes", "note": "mitochondrial cob (QoI target); a mitochondrial gene, not expected in a nuclear proteome"},
    {"marker": "SdhA", "accession": "Q00711", "listed_by_card": "no", "note": "complex II flavoprotein (added: the other SDH subunits are SDHI targets too); S. cerevisiae SDH1"},
    {"marker": "SdhC", "accession": "P33421", "listed_by_card": "no", "note": "complex II subunit (added); S. cerevisiae SDH3"},
    {"marker": "SdhD", "accession": "P37298", "listed_by_card": "no", "note": "complex II subunit (added); S. cerevisiae SDH4"},
)


def say(message: str) -> None:
    print(message, flush=True)


def today() -> str:
    return date.today().isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def read_fasta(path: Path) -> dict[str, str]:
    sequences: dict[str, list[str]] = {}
    current = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith(">"):
            current = line[1:].split()[0]
            sequences[current] = []
        elif current is not None:
            sequences[current].append(line.strip())
    return {name: "".join(parts) for name, parts in sequences.items()}


def write_fasta(sequences: Mapping[str, str], path: Path) -> Path:
    path.write_text("".join(f">{name}\n{sequence}\n" for name, sequence in sequences.items()), encoding="utf-8")
    return path


def dump_record(obj: Any, indent: int = 0, expand: int = 3) -> str:
    """Deterministic JSON: the top levels one entry a line, the rest compact."""
    pad = " " * (indent + 1)
    nested = (dict, list)
    if isinstance(obj, dict) and obj and expand > 0 and any(isinstance(v, nested) and v for v in obj.values()):
        items = [f"{pad}{json.dumps(k)}: {dump_record(v, indent + 1, expand - 1)}" for k, v in obj.items()]
        return "{\n" + ",\n".join(items) + "\n" + " " * indent + "}"
    if isinstance(obj, list) and obj and expand > 0 and any(isinstance(v, nested) and v for v in obj):
        items = [f"{pad}{dump_record(v, indent + 1, expand - 1)}" for v in obj]
        return "[\n" + ",\n".join(items) + "\n" + " " * indent + "]"
    return json.dumps(obj, separators=(", ", ": "), ensure_ascii=False)


def write_record(name: str, record: Mapping[str, Any]) -> Path:
    RESOURCES.mkdir(parents=True, exist_ok=True)
    path = RESOURCES / name
    path.write_text(dump_record(dict(record)) + "\n", encoding="utf-8")
    say(f"record written: {path} ({path.stat().st_size} bytes, sha256 {sha256_file(path)})")
    return path


# --------------------------------------------------------------------------- the package pieces (imported late: PYTHONPATH decides which checkout runs)


def package() -> dict[str, Any]:
    import funsuite_bgc_np
    from funsuite_bgc_np import busco_lineages as busco
    from funsuite_bgc_np.bgc_annotate import resistance_calibration as cal
    from funsuite_bgc_np.bgc_annotate import self_resistance as sr
    from funsuite_bgc_np.taxonomy import Taxonomy

    where = Path(funsuite_bgc_np.__file__).resolve()
    say(f"funsuite_bgc_np from {where}")
    return {"busco": busco, "cal": cal, "sr": sr, "Taxonomy": Taxonomy, "where": where}


def panel_bytes() -> bytes:
    return PANEL_PATH.read_bytes()


def panel_sha256() -> str:
    return hashlib.sha256(panel_bytes()).hexdigest()


def load_panel() -> list[dict[str, Any]]:
    return yaml.safe_load(PANEL_PATH.read_text(encoding="utf-8"))["genomes"]


def versions() -> dict[str, str]:
    import pyhmmer

    out = {"pyhmmer": str(pyhmmer.__version__), "hmmer": "3.4"}
    diamond = diamond_binary()
    if diamond:
        out["diamond"] = subprocess.run([diamond, "version"], capture_output=True, text=True, check=False).stdout.strip()
    return out


def diamond_binary() -> str | None:
    env = os.environ.get("FUNSUITE_MIBIG_BLAST_ENV")
    if not env:
        return None
    path = Path(env) / "bin" / "diamond"
    return str(path) if path.is_file() else None


COLUMNS = "qseqid sseqid pident length qlen slen qstart qend sstart send evalue bitscore qcovhsp scovhsp".split()


def blastp(db_fasta: Path, query_fasta: Path, work: Path, threads: int, options: Sequence[str]) -> list[dict[str, Any]]:
    """DIAMOND ``makedb`` + ``blastp`` through the MIBiG-search environment's binary (the one T270 and T688 use)."""
    binary = diamond_binary()
    if binary is None:
        raise SystemExit("FUNSUITE_MIBIG_BLAST_ENV is not set (or has no bin/diamond): the DIAMOND of funsuite-mibig-blast is the maintainer script's aligner")
    work.mkdir(parents=True, exist_ok=True)
    db = work / (db_fasta.stem + ".dmnd")
    for args in (["makedb", "--in", str(db_fasta), "--db", str(db), "--quiet"],):
        result = subprocess.run([binary, *args], capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise SystemExit(f"diamond {args[0]} failed: {result.stderr.strip()[-400:]}")
    out = work / f"{query_fasta.stem}_vs_{db_fasta.stem}.tsv"
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        result = subprocess.run(
            [binary, "blastp", "--db", str(db), "--query", str(query_fasta), "--out", str(out), "--outfmt", "6", *COLUMNS, *options, "--threads", str(threads), "--tmpdir", tmp, "--quiet"],
            capture_output=True, text=True, check=False,
        )
    if result.returncode != 0:
        raise SystemExit(f"diamond blastp failed: {result.stderr.strip()[-400:]}")
    rows = []
    for line in out.read_text(encoding="utf-8").splitlines():
        row = dict(zip(COLUMNS, line.split("\t"), strict=True))
        for key in ("pident", "evalue", "bitscore", "qcovhsp", "scovhsp"):
            row[key] = float(row[key])
        rows.append(row)
    return rows


# --------------------------------------------------------------------------- a mined and annotated genome


class Tree:
    """One panel genome as the pipeline left it: the consolidated BGCs, the annotator's kept hits and rows, and the assembly's own gene labels."""

    def __init__(self, work: Path, accession: str, pkg: dict[str, Any]):
        self.pkg, self.accession, self.work = pkg, accession, work
        sr, busco = pkg["sr"], pkg["busco"]
        self.root = work / "runs" / accession
        report_path = self.root / "c_step1_bgc_mining" / "bgc_mining.json"
        self.report = json.loads(report_path.read_text(encoding="utf-8"))
        raw = self.root / "z_work" / "d_step2_bgc_annotate" / "raw" / "self_resistance"
        chunks = sorted(p for p in raw.iterdir() if p.is_dir())
        if len(chunks) != 1:
            raise SystemExit(f"{raw}: expected one chunk of kept hits, found {len(chunks)}")
        self.raw_dir = chunks[0]
        self.entries, self.hits, self.search = sr.read_raw(self.raw_dir)
        self.dataset = self.search["dataset"]
        self.dataset_dir = busco.lineage_dir(self.dataset)
        self.lengths = busco.read_lengths_cutoff(self.dataset_dir)
        self.descriptions = busco.read_marker_descriptions(self.dataset_dir)
        self.bgcs: dict[str, dict[str, Any]] = {b["consolidated_id"]: b for b in self.report["bgcs"]}
        self.membership: dict[str, tuple[str, ...]] = {}
        member: dict[str, list[str]] = defaultdict(list)
        for bgc_id, bgc in self.bgcs.items():
            for gene in bgc["genes"]:
                member[gene["locus_tag"]].append(bgc_id)
        self.membership = {tag: tuple(ids) for tag, ids in member.items()}
        core: set[str] = set()
        for bgc in self.bgcs.values():
            for run in ((bgc.get("core") or {}).get("runs") or ()):
                core.update(run.get("genes") or ())
        self.core_genes = core
        self._labels: dict[str, dict[str, Any]] | None = None
        self._matches = sr.assigned_matches(self.hits, self.lengths)

    # ---- the assembly
    @property
    def gbff(self) -> Path:
        return self.work / "genomes" / self.accession / f"{self.accession}.gbff"

    def labels(self) -> dict[str, dict[str, Any]]:
        """``{locus tag: {product, gene, scaffold}}`` and the genome length, from the assembly's own GenBank file (cached): identity labels, never evidence."""
        cache = self.work / "cache" / f"{self.accession}.labels.json"
        if cache.is_file():
            self._labels = json.loads(cache.read_text(encoding="utf-8"))
        else:
            from Bio import SeqIO

            labels: dict[str, Any] = {"_genome_length_bp": 0, "_scaffolds": 0}
            for record in SeqIO.parse(str(self.gbff), "genbank"):
                labels["_genome_length_bp"] += len(record.seq)
                labels["_scaffolds"] += 1
                for feature in record.features:
                    if feature.type != "CDS":
                        continue
                    q = feature.qualifiers
                    tag = (q.get("locus_tag") or [None])[0]
                    if tag and tag not in labels:
                        labels[tag] = {"product": (q.get("product") or [None])[0], "gene": (q.get("gene") or [None])[0], "scaffold": record.id}
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps(labels), encoding="utf-8")
            self._labels = labels
        return self._labels

    @property
    def genome_length(self) -> int:
        return int(self.labels()["_genome_length_bp"])

    def sequences(self) -> dict[str, str]:
        """The proteome as the annotator read it (same rules), ``{locus tag: protein}``."""
        sr = self.pkg["sr"]
        wanted = {}
        for bgc in self.bgcs.values():
            for gene in bgc["genes"]:
                wanted[gene["locus_tag"]] = (bgc["scaffold"], int(gene["start"]), int(gene["end"]))
        read, _ = sr.read_proteome(self.root / "c_step1_bgc_mining" / "bgc_mining.gbk", wanted)
        return {entry.locus_tag: sequence for entry, sequence in read}

    # ---- the criterion
    def rule(self, **changes: Any):
        sr = self.pkg["sr"]
        base = sr.Rule.from_defaults()
        return sr.Rule(base.version, changes.get("min_outside_copies", base.min_outside_copies), changes.get("count_fragmented_matches", base.count_fragmented_matches))

    def matches(self, top_fraction: float | None = None) -> dict[str, Any]:
        """The one-marker-per-protein assignment; with ``top_fraction`` BUSCO's last filter too (a match under that share of its marker's best score is dropped)."""
        if top_fraction is None:
            return dict(self._matches)
        best: dict[str, float] = {}
        for hit, _cls in self._matches.values():
            best[hit.marker] = max(best.get(hit.marker, 0.0), hit.score)
        return {tag: (hit, cls) for tag, (hit, cls) in self._matches.items() if hit.score >= top_fraction * best[hit.marker] - 1e-9}

    def calls(self, rule=None, membership: Mapping[str, tuple[str, ...]] | None = None, top_fraction: float | None = None):
        sr = self.pkg["sr"]
        return sr.decide(self.entries, self.matches(top_fraction), self.membership if membership is None else membership, rule or self.rule())

    def candidate_tags(self, **kwargs: Any) -> set[str]:
        sr = self.pkg["sr"]
        return {call.gene.entry.locus_tag for call in self.calls(**kwargs) if call.feature_type == sr.CANDIDATE}

    def evidence_rows(self) -> list[dict[str, Any]]:
        """The annotator's own rows (``evidence/self_resistance.tsv``), qualifiers parsed."""
        import csv

        path = self.root / "d_step2_bgc_annotate" / "evidence" / "self_resistance.tsv"
        rows = []
        with path.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle, delimiter="\t"):
                row["qualifiers"] = json.loads(row["qualifiers"])
                rows.append(row)
        return rows

    def check_equal_to_annotator(self) -> None:
        """The script's re-decision from the kept hits equals the rows the annotator wrote (the consistency check every variant stands on)."""
        sr = self.pkg["sr"]
        mine = self.candidate_tags()
        theirs = {r["locus_tag"] for r in self.evidence_rows() if r["feature_type"] == sr.CANDIDATE}
        co_mine = {c.gene.entry.locus_tag for c in self.calls() if c.feature_type == sr.COLOCATION}
        co_theirs = {r["locus_tag"] for r in self.evidence_rows() if r["feature_type"] == sr.COLOCATION}
        if mine != theirs or co_mine != co_theirs:
            raise SystemExit(f"{self.accession}: the re-decision differs from the annotator's rows ({len(mine ^ theirs)} candidates, {len(co_mine ^ co_theirs)} co-locations)")


def trees(work: Path, pkg: dict[str, Any], role: str | None = None) -> dict[str, Tree]:
    found: dict[str, Tree] = {}
    for entry in load_panel():
        if role and role not in entry["roles"]:
            continue
        accession = entry["accession"]
        if not (work / "runs" / accession / "d_step2_bgc_annotate" / "bgc_annotate.json").is_file():
            say(f"  (no annotated tree for {accession}: left out)")
            continue
        found[accession] = Tree(work, accession, pkg)
        found[accession].check_equal_to_annotator()
    return found


def record_header(pkg: dict[str, Any], measurement: str, criterion: Mapping[str, Any], source: str) -> dict[str, Any]:
    cal = pkg["cal"]
    return {
        "format": cal.RECORD_FORMAT,
        "method": cal.METHOD,
        "measurement": measurement,
        "measured_on": today(),
        "script": SCRIPT,
        "criterion": dict(criterion),
        "source": source,
        "panel_sha256": panel_sha256(),
        "tools": versions(),
    }


# --------------------------------------------------------------------------- the panel


def cmd_fetch(args: argparse.Namespace) -> int:
    """``fetch --work W``: download the panel's GenBank files by pinned accession, checked against NCBI's md5, into ``W/genomes/``."""
    import resistance_genomes as g

    root = args.work / "genomes"
    found = g.fetch_panel(root, args.accession or None)
    path = root / "fetch_manifest.json"
    merged = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    merged.update(found)
    path.write_text(json.dumps(merged, indent=1, sort_keys=True), encoding="utf-8")
    return 0


def cmd_panel(args: argparse.Namespace) -> int:
    """``panel --work W --write-record``: write ``resources/resistance/calibration_panel.yaml`` from the fetch manifest, the NCBI reports and the lineage the annotator picks for each genome."""
    import resistance_genomes as g

    pkg = package()
    busco, Taxonomy = pkg["busco"], pkg["Taxonomy"]
    fetched = json.loads((args.work / "genomes" / "fetch_manifest.json").read_text(encoding="utf-8"))
    taxonomy = Taxonomy.open_installed()
    pins = busco.load_pins()
    genomes = []
    for entry in g.PANEL:
        info = fetched[entry["accession"]]
        choice = busco.select_lineage_for_taxid(int(info["taxid"]), taxonomy, pins=pins)
        lineage = taxonomy.lineage(int(info["taxid"]))
        class_node = next((n for n in lineage.nodes if n.rank == "class"), None)
        pin = next(p for p in pins.lineages if p.name == choice.dataset)
        genomes.append(
            {
                "accession": entry["accession"],
                "assembly_name": info["assembly_name"],
                "species": info["organism"],
                "strain": info["strain"],
                "taxid": int(info["taxid"]),
                "class": class_node.name if class_node else None,
                "size_bp": int(info["total_length_bp"]),
                "contigs": int(info["contigs"]),
                "assembly_level": info["assembly_level"],
                "annotation": info["annotation"],
                "protein_coding_genes": info["protein_coding_genes"],
                "roles": entry["roles"],
                "why": entry["why"],
                "run_in_t696": (args.work / "runs" / entry["accession"] / "d_step2_bgc_annotate" / "bgc_annotate.json").is_file(),
                "busco_dataset": choice.dataset,
                "busco_status": choice.status,
                "busco_markers": pin.markers,
                "download": {
                    "url": info["ftp_directory"] + info["file"],
                    "bytes": info["file_bytes"],
                    "md5": info["md5"],
                    "sha256": info["sha256"],
                    "unpacked_sha256": info["gbff_sha256"],
                },
            }
        )
    taxonomy.close()
    document = {
        "resource": "resistance_calibration_panel",
        "version": "1.0.0",
        "curation_status": "proposed",
        # the day the panel was proposed: kept when the file exists (regenerating it to mark which genomes were run does not propose it again)
        "proposed_on": (yaml.safe_load(PANEL_PATH.read_text(encoding="utf-8")) or {}).get("proposed_on", today()) if PANEL_PATH.is_file() else today(),
        "note": (
            "PROPOSED: a panel is reviewed before a record that rests on it counts, and calibration_panel_review.yaml names the panel it reviewed by sha256 (a new panel "
            "needs a new review); a record that rests on it names its sha256. Rules of the choice: never Af293 (the project's regression fixture); at least one genome of each Pezizomycotina class whose BUSCO set the lean install carries; the documented producers of "
            "T693's panel where an annotated assembly exists; reference-quality assemblies with the assembly's own gene models (no Gene Prediction run); medium genomes."
        ),
        "not_annotated_producers": list(g.NOT_ANNOTATED),
        "genomes": genomes,
    }
    text = yaml.safe_dump(document, sort_keys=False, width=200, allow_unicode=True)
    if args.write_record:
        PANEL_PATH.parent.mkdir(parents=True, exist_ok=True)
        PANEL_PATH.write_text("# The genome panel of the resistance calibration (PROPOSED until calibration_panel_review.yaml names its sha256; see `note`). Made by "
                              "tests/benchmark/resistance_calibration.py panel; never edited by hand.\n" + text, encoding="utf-8")
        say(f"panel written: {PANEL_PATH} (sha256 {sha256_file(PANEL_PATH)})")
    else:
        print(text)
    return 0


# --------------------------------------------------------------------------- measurement 3 (the background) and 4 (the boundary)


def candidate_rows(tree: Tree, pkg: dict[str, Any]) -> list[dict[str, Any]]:
    """The candidate genes of a tree as the annotator wrote them (one entry per gene), with the family, the assembly's label and the boundary facts."""
    cal, sr = pkg["cal"], pkg["sr"]
    labels = tree.labels()
    out = []
    for row in tree.evidence_rows():
        if row["feature_type"] != sr.CANDIDATE:
            continue
        q = row["qualifiers"]
        tag = row["locus_tag"]
        description = q.get("orthodb_group_description")
        product = (labels.get(tag) or {}).get("product")
        fractions = [c["score_fraction_of_top"] for c in q["copies"] if c.get("score_fraction_of_top") is not None]
        contexts = q.get("contexts") or []
        out.append(
            {
                "genome": tree.accession,
                "locus_tag": tag,
                "bgc": row["bgc_ids"],
                "marker": q["busco_marker"],
                "marker_description": description,
                "product_label": product,
                "family": cal.family_of(description, product),
                "genome_copy_count": q["genome_copy_count"],
                "in_bgc_copy_count": q["in_bgc_copy_count"],
                "out_of_bgc_copy_count": q["out_of_bgc_copy_count"],
                "length_class": q["length_class"],
                "boundary_distance_bp": q.get("boundary_distance_bp"),
                "in_core_extent": (None if not contexts else any(c.get("in_core_extent") for c in contexts) if any(c.get("in_core_extent") is not None for c in contexts) else None),
                "lowest_copy_score_fraction": min(fractions) if fractions else None,
                "second_allele_score_fractions": sorted(round(c["score_fraction_of_top"], 4) for c in q["copies"] if c.get("role") == "outside_bgcs" and c.get("score_fraction_of_top") is not None),
            }
        )
    return out


VARIANTS: tuple[tuple[str, dict[str, Any], str], ...] = (
    ("current", {}, "T692's rule: one further counted copy outside every BGC, complete and very large matches count, BUSCO's 85 % filter is not applied"),
    ("min_outside_copies_2", {"rule": {"min_outside_copies": 2}}, "two further copies outside every BGC"),
    ("count_fragmented_matches", {"rule": {"count_fragmented_matches": True}}, "a fragmented match counts as a copy"),
    ("top_fraction_0.85", {"top_fraction": 0.85}, "BUSCO's own last filter applied: a match under 85 % of its marker's best score is dropped, from the in-BGC gene and the second allele alike"),
)


def variant_candidates(tree: Tree, spec: Mapping[str, Any]) -> set[str]:
    return tree.candidate_tags(rule=tree.rule(**(spec.get("rule") or {})), top_fraction=spec.get("top_fraction"))


def cmd_m3(args: argparse.Namespace) -> int:
    """``m3 --work W [--write-record]``: candidates per genome and per megabase across the panel, by gene family, and what the rule variants do to the count (no new search: the kept hits are re-read)."""
    pkg = package()
    cal = pkg["cal"]
    found = trees(args.work, pkg, "m3")
    per_genome, all_rows = [], []
    variant_totals: dict[str, dict[str, int]] = {name: {} for name, _, _ in VARIANTS}
    sr = pkg["sr"]
    for accession, tree in found.items():
        rows = candidate_rows(tree, pkg)
        all_rows.extend(rows)
        megabases = tree.genome_length / 1e6
        colocated = sum(1 for r in tree.evidence_rows() if r["feature_type"] == sr.COLOCATION)
        genes_in_bgcs = len(tree.membership)
        per_genome.append(
            {
                "accession": accession,
                "species": next(e["species"] for e in load_panel() if e["accession"] == accession),
                "class": next(e["class"] for e in load_panel() if e["accession"] == accession),
                "busco_dataset": tree.dataset,
                "genome_megabases": round(megabases, 3),
                "proteins_searched": tree.search["proteins_searched"],
                "bgcs": len(tree.bgcs),
                "antismash_regions": tree.report["metadata"]["total_raw_predictions"],
                "genes_in_bgcs": genes_in_bgcs,
                "marker_matches": len(tree._matches),
                "candidate_genes": len(rows),
                "candidate_markers": len({r["marker"] for r in rows}),
                "bgcs_with_a_candidate": len({b for r in rows for b in r["bgc"].split(",")}),
                "colocation_genes": colocated,
                "candidates_per_megabase": round(len(rows) / megabases, 3),
                "search_wall_time_s": tree.search["wall_time_s"],
                "search_peak_rss_mb": tree.search["peak_rss_mb"],
            }
        )
        for name, _, _ in VARIANTS:
            spec = next(s for n, s, _ in VARIANTS if n == name)
            variant_totals[name][accession] = len(variant_candidates(tree, spec))
    families = cal.distribution(r["family"] for r in all_rows)
    markers = Counter((r["marker"], r["marker_description"]) for r in all_rows)
    megabases_total = sum(g["genome_megabases"] for g in per_genome)
    pooled = {
        "genomes": len(per_genome),
        "genome_megabases": round(megabases_total, 3),
        "candidate_genes": len(all_rows),
        "candidates_per_megabase": round(len(all_rows) / megabases_total, 3) if megabases_total else None,
        "candidates_per_genome": {"median": median([g["candidate_genes"] for g in per_genome]), "min": min(g["candidate_genes"] for g in per_genome), "max": max(g["candidate_genes"] for g in per_genome)},
        "bgcs_with_a_candidate_share": round(sum(g["bgcs_with_a_candidate"] for g in per_genome) / max(1, sum(g["bgcs"] for g in per_genome)), 4),
    }
    record = {
        **record_header(
            pkg,
            cal.M3,
            {
                "rule": "T692's two-allele criterion as the annotator ran it (TOOL_DEFAULTS['self_resistance'])",
                "tool_set": "BGC Mining with antiSMASH 8.0.4 ONLY (minimal profile, --hmmdetection-strictness relaxed): no f-BGM, FunBGCeX, CASSIS, ICSBGC, CoreFinder, BiG-SCAPE or MIBiG search. The yield is for that tool set.",
                "bgc_span": "the consolidated BGC's envelope (the antiSMASH region), as BGC Annotate's scope reads it",
                "families": {"patterns": [list(p) for p in cal.FAMILY_PATTERNS], "texts": "the OrthoDB description of the candidate's BUSCO marker and the assembly's own product label (descriptions, not evidence)"},
                "dominance": {"review_families": list(cal.REVIEW_FAMILIES), "review_families_share_above": cal.DOMINANCE_SHARE},
            },
            "the panel genomes of resources/resistance/calibration_panel.yaml (role m3), mined and annotated by the pipeline",
        ),
        "pooled": pooled,
        "by_genome": per_genome,
        "families": families,
        "dominance": cal.dominance(families),
        "top_markers": [{"marker": m, "description": d, "candidates": n} for (m, d), n in markers.most_common(25)],
        "rule_variants": [
            {"name": name, "description": description, "candidates_by_genome": variant_totals[name], "candidates_total": sum(variant_totals[name].values())}
            for name, _spec, description in VARIANTS
        ],
        "candidates": all_rows,
    }
    say(json.dumps({k: record[k] for k in ("pooled", "families", "dominance")}, indent=1))
    say(json.dumps(record["rule_variants"], indent=1)[:1500])
    if args.write_record:
        write_record(cal.RECORD_FILES[cal.M3], record)
    return 0


def median(values: Sequence[float]) -> float:
    ordered = sorted(values)
    n = len(ordered)
    return float(ordered[n // 2]) if n % 2 else (ordered[n // 2 - 1] + ordered[n // 2]) / 2


def cmd_m4(args: argparse.Namespace) -> int:
    """``m4 --work W [--write-record]``: the share of candidates near the BGC's boundary and the count without them, from the rows M3 reads (``boundary_distance_bp`` and ``in_core_extent`` of T692)."""
    pkg = package()
    cal = pkg["cal"]
    found = trees(args.work, pkg, "m3")
    rows = [r for tree in found.values() for r in candidate_rows(tree, pkg)]
    distances = [r["boundary_distance_bp"] for r in rows]
    known_core = [r for r in rows if r["in_core_extent"] is not None]
    in_core = [r for r in known_core if r["in_core_extent"]]
    per_genome = {a: cal.boundary_sensitivity([r["boundary_distance_bp"] for r in candidate_rows(t, pkg)]) for a, t in found.items()}
    all_colocations = []
    for tree in found.values():
        for row in tree.evidence_rows():
            if row["feature_type"] == pkg["sr"].COLOCATION:
                all_colocations.append(row["qualifiers"].get("boundary_distance_bp"))
    record = {
        **record_header(
            pkg,
            cal.M4,
            {"grid_bp": list(cal.BOUNDARY_GRID_BP), "distance": "bp from the gene to the nearer boundary of the span of the BGC that lists it (0: the gene touches or overruns it), T692's boundary_distance_bp"},
            "the candidate rows of the panel genomes (measurement 3's trees); no new search",
        ),
        "pooled": cal.boundary_sensitivity(distances),
        "by_genome": per_genome,
        "colocation_genes": cal.boundary_sensitivity(all_colocations),
        "core_extent": {
            "candidates_with_a_recorded_core": len(known_core),
            "inside_core_extent": len(in_core),
            "outside_core_extent": len(known_core) - len(in_core),
            "share_inside": None if not known_core else round(len(in_core) / len(known_core), 4),
            "note": "the core extent is the genes at least two detector types agree on, plus the backbone genes (T443 b); with antiSMASH alone it is the antiSMASH protocluster core and the genes antiSMASH's core rule names",
        },
        "median_boundary_distance_bp": median([d for d in distances if d is not None]) if any(d is not None for d in distances) else None,
    }
    say(json.dumps({k: record[k] for k in ("pooled", "core_extent", "median_boundary_distance_bp")}, indent=1))
    if args.write_record:
        write_record(cal.RECORD_FILES[cal.M4], record)
    return 0


# --------------------------------------------------------------------------- shared lookups: MIBiG's proteins, Swiss-Prot Fungi, the taxonomy


def refhits_root() -> Path:
    root = os.environ.get("FUNSUITE_REFHITS_DIR")
    if not root:
        raise SystemExit("FUNSUITE_REFHITS_DIR is not set (the installed refhits databases are the maintainer script's MIBiG and Swiss-Prot Fungi sources)")
    return Path(root)


def read_refs(name: str) -> dict[str, dict[str, Any]]:
    out = {}
    with (refhits_root() / f"{name}.refs.tsv").open(encoding="utf-8") as handle:
        for line in handle:
            key, payload = line.rstrip("\n").split("\t", 1)
            out[key] = json.loads(payload)
    return out


def mibig_entries_by_accession(refs: Mapping[str, Mapping[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    by: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for key, ref in refs.items():
        by[ref["mibig_accession"]].append({**ref, "reference_id": key})
    return by


ASCOMYCOTA = 4890


def is_ascomycota(taxonomy: Any, taxid: Any) -> bool:
    return ASCOMYCOTA in {n.taxid for n in taxonomy.lineage(int(taxid)).nodes}


def search_markers(pkg: dict[str, Any], sequences: Mapping[str, str], dataset: str, cpus: int) -> dict[str, Any]:
    """BUSCO's matches (one marker per protein, complete or very large or fragmented) of ``sequences`` against the installed ``dataset``: ``{id: (hit, length class)}``."""
    busco, sr = pkg["busco"], pkg["sr"]
    directory = busco.lineage_dir(dataset)
    hits, _ = sr.search_proteome(list(sequences.items()), directory, busco.read_scores_cutoff(directory), cpus=cpus)
    return sr.assigned_matches(hits, busco.read_lengths_cutoff(directory))


# --------------------------------------------------------------------------- measurement 1: precision on the fungal decoy set


def map_entries_to_genome(tree: Tree, entry_proteins: Mapping[str, str], work: Path, threads: int) -> dict[str, dict[str, Any]]:
    """The best near-identical copy (>= 95 % identity, both coverages >= 90 %) in ``tree``'s proteome of each protein in ``entry_proteins`` (``{reference id: sequence}``): ``{reference id: hit row}``."""
    directory = work / "m1" / tree.accession
    directory.mkdir(parents=True, exist_ok=True)
    proteome = write_fasta(tree.sequences(), directory / "proteome.faa")
    query = write_fasta(entry_proteins, directory / "entries.faa")
    rows = blastp(proteome, query, directory, threads, ["--sensitive", "--max-target-seqs", "5", "--max-hsps", "1", "--id", str(LOCUS_IDENTITY), "--query-cover", str(LOCUS_COVERAGE), "--subject-cover", str(LOCUS_COVERAGE)])
    best: dict[str, dict[str, Any]] = {}
    for row in rows:
        if row["qseqid"] not in best or row["bitscore"] > best[row["qseqid"]]["bitscore"]:
            best[row["qseqid"]] = row
    return best


def cmd_m1(args: argparse.Namespace) -> int:
    """``m1 --work W [--write-record]``: precision on the fungal decoy set. A: the marker-match half over the Ascomycota MIBiG entries (no genome). B: the whole criterion on the entries whose strain is in the panel, the curated cluster as the BGC."""
    pkg = package()
    cal, sr, busco, Taxonomy = pkg["cal"], pkg["sr"], pkg["busco"], pkg["Taxonomy"]
    taxonomy = Taxonomy.open_installed()
    pins = busco.load_pins()
    refs = read_refs("mibig")
    sequences = read_fasta(refhits_root() / "mibig.faa")
    by_entry = mibig_entries_by_accession(refs)
    asco = {acc: vs for acc, vs in by_entry.items() if is_ascomycota(taxonomy, vs[0]["taxon_id"]) and vs[0]["source_details"].get("mibig_status") == "active"}
    proteins_total = sum(len(v) for v in asco.values())
    labelled = {rid: v["mibig_category"] for vs in asco.values() for v in vs for rid in [v["reference_id"]] if v["mibig_category"]}

    # ---- A: the marker-match half, with the dataset of each entry's own lineage
    by_dataset: dict[str, dict[str, str]] = defaultdict(dict)
    entry_dataset: dict[str, str] = {}
    for acc, vs in asco.items():
        choice = busco.select_lineage_for_taxid(int(vs[0]["taxon_id"]), taxonomy, pins=pins)
        entry_dataset[acc] = choice.dataset
        for v in vs:
            by_dataset[choice.dataset][v["reference_id"]] = sequences[v["reference_id"]]
    flagged_a, fragmented, per_dataset = [], 0, {}
    for dataset, seqs in sorted(by_dataset.items()):
        started = time.monotonic()
        matches = search_markers(pkg, seqs, dataset, args.threads)
        per_dataset[dataset] = {"entries": sum(1 for d in entry_dataset.values() if d == dataset), "proteins": len(seqs), "marker_matches": len(matches), "seconds": round(time.monotonic() - started, 1)}
        for rid, (hit, cls) in matches.items():
            if cls == sr.FRAGMENTED:
                fragmented += 1
                continue
            flagged_a.append({"reference_id": rid, "mibig_accession": refs[rid]["mibig_accession"], "dataset": dataset, "marker": hit.marker, "length_class": cls, "categories": list(refs[rid]["mibig_category"])})
        say(f"  A: {dataset}: {len(seqs)} proteins, {len(matches)} marker matches ({per_dataset[dataset]['seconds']} s)")
    counts_a = cal.decoy_counts(flagged_a)
    labelled_hits = {r["reference_id"] for r in flagged_a if r["categories"]}
    biosynthetic_labelled = {rid for rid, cats in labelled.items() if set(cats) & set(cal.BIOSYNTHETIC_CATEGORIES)}

    # ---- B: the whole criterion on the entries whose species has a panel genome
    found = trees(args.work, pkg, "m1b")
    flagged_b, entries_b, variant_b = [], [], {name: {"flagged": 0, "errors": 0} for name, _, _ in VARIANTS}
    species_of = lambda taxid: (taxonomy.species(int(taxid)).taxid if taxonomy.species(int(taxid)) else None)  # noqa: E731
    for accession, tree in found.items():
        genome_taxid = next(e["taxid"] for e in load_panel() if e["accession"] == accession)
        genome_species = species_of(genome_taxid)
        candidates = {acc: vs for acc, vs in asco.items() if species_of(vs[0]["taxon_id"]) == genome_species}
        if not candidates:
            continue
        say(f"  B: {accession}: {len(candidates)} entries of the species")
        query = {v["reference_id"]: sequences[v["reference_id"]] for vs in candidates.values() for v in vs}
        mapped = map_entries_to_genome(tree, query, args.work, args.threads)
        curated_members: dict[str, dict[str, set[str]]] = {}
        for acc, vs in candidates.items():
            hit_ids = [v["reference_id"] for v in vs if v["reference_id"] in mapped]
            fraction = len(hit_ids) / len(vs)
            found_locus = fraction >= LOCUS_MIN_FRACTION
            row = {"genome": accession, "mibig_accession": acc, "compounds": vs[0]["source_details"].get("compounds", [])[:3], "organism": vs[0]["organism"], "proteins": len(vs), "mapped": len(hit_ids), "fraction": round(fraction, 3), "locus_found": found_locus}
            entries_b.append(row)
            if found_locus:
                curated_members[acc] = defaultdict(set)
                for rid in hit_ids:
                    curated_members[acc][mapped[rid]["sseqid"]].update(refs[rid]["mibig_category"])
        membership = {tag: list(ids) for tag, ids in tree.membership.items()}
        curated_tags: dict[str, set[str]] = defaultdict(set)
        entry_of: dict[str, list[str]] = defaultdict(list)
        for acc, genes in curated_members.items():
            for tag, cats in genes.items():
                membership.setdefault(tag, [])
                membership[tag] = [*membership[tag], f"curated:{acc}"]
                curated_tags[tag].update(cats)
                entry_of[tag].append(acc)
        frozen = {tag: tuple(ids) for tag, ids in membership.items()}
        for name, _, _ in VARIANTS:
            spec = next(s for n, s, _ in VARIANTS if n == name)
            tags = tree.candidate_tags(rule=tree.rule(**(spec.get("rule") or {})), membership=frozen, top_fraction=spec.get("top_fraction")) & set(curated_tags)
            variant_b[name]["flagged"] += len(tags)
            variant_b[name]["errors"] += sum(1 for t in tags if curated_tags[t] & set(cal.BIOSYNTHETIC_CATEGORIES))
            if name == "current":
                labels = tree.labels()
                for tag in sorted(tags):
                    call = next(c for c in tree.calls(membership=frozen) if c.gene.entry.locus_tag == tag and c.feature_type == sr.CANDIDATE)
                    flagged_b.append(
                        {
                            "genome": accession, "locus_tag": tag, "mibig_accessions": entry_of[tag], "categories": sorted(curated_tags[tag]), "marker": call.marker,
                            "marker_description": tree.descriptions.get(call.marker), "product_label": (labels.get(tag) or {}).get("product"),
                            "genome_copy_count": len(call.copies), "outside_copy_count": len(call.outside),
                        }
                    )
    counts_b = cal.decoy_counts(flagged_b)
    headline = {**counts_b, "source": "B: the whole criterion (marker match and a second allele outside every BGC) on curated clusters mapped into panel genomes"}
    taxonomy.close()
    record = {
        **record_header(
            pkg,
            cal.M1,
            {
                "decoy_set": "the active Ascomycota entries of MIBiG 5.0rc1 held by refhits (their proteins and curated gene-function categories)",
                "errors_by_construction": list(cal.BIOSYNTHETIC_CATEGORIES),
                "error_rate": "flagged genes curated as one of those, over flagged genes (a FLOOR: only a small share of genes carries a curated function); and over the flagged genes that carry one",
                "locus_found": f"at least {LOCUS_MIN_FRACTION:.0%} of an entry's proteins have a copy in the assembly at >= {LOCUS_IDENTITY:g} % identity and >= {LOCUS_COVERAGE:g} % coverage of both",
                "headline": "B (the whole criterion); A is the marker-match half, which needs no genome",
            },
            "MIBiG 5.0rc1 entries of refhits (mibig.faa, mibig.refs.tsv); the panel genomes with role m1b",
        ),
        "headline": {k: headline[k] for k in ("flagged", "errors", "curated_other", "curated_resistance", "uncurated", "curated", "error_rate_floor", "error_rate_among_curated", "uncurated_share", "source")},
        "headline_by_rule_variant": variant_b,
        "a_marker_match_half": {
            "entries": len(asco),
            "proteins": proteins_total,
            "proteins_with_a_curated_function": len(labelled),
            "proteins_curated_as_biosynthetic": len(biosynthetic_labelled),
            "datasets": per_dataset,
            "fragmented_matches_left_out": fragmented,
            **counts_a,
            "curated_biosynthetic_proteins_that_are_marker_matches": len(labelled_hits & biosynthetic_labelled),
            "note": "every marker match inside a BGC is a candidate IF the assembly holds a second allele; this is the largest set the criterion could flag from these entries",
        },
        "b_whole_criterion": {"entries_of_panel_species": len(entries_b), "entries_found_in_the_assembly": sum(1 for e in entries_b if e["locus_found"]), "entries": entries_b, **counts_b, "flagged_genes": flagged_b},
        "mibig_function_categories_of_ascomycota": dict(Counter(c for cats in labelled.values() for c in cats)),
        "statement": None,
    }
    record["statement"] = cal.error_statement(record)
    say(json.dumps({k: record[k] for k in ("headline", "headline_by_rule_variant", "statement")}, indent=1))
    say(json.dumps({k: v for k, v in record["a_marker_match_half"].items() if k != "datasets"}, indent=1))
    if args.write_record:
        write_record(cal.RECORD_FILES[cal.M1], record)
    return 0


# --------------------------------------------------------------------------- measurement 2: recall on the documented pairs

#: The panel's documented cases (15) as the panel records them. ``genome``: the panel accession of the producer (None: no annotated assembly, see ``resistance_genomes.NOT_ANNOTATED``); ``entries``: the curated MIBiG
#: entries that give the cluster's extent; ``target``: how the documented gene is told (``entry_protein``: a protein of the entry, mapped into the assembly; ``locus_tag``: the assembly's own tag;
#: ``reference``: a Swiss-Prot Fungi protein; ``family``: only the family is known, so the gene's identity is unverified); ``protein``: where a protein of the target can be had for the protein-level check.
CASES: tuple[dict[str, Any], ...] = (
    {"id": "IMPDH/mycophenolic acid", "family": "IMPDH", "compound": "mycophenolic acid", "gene": "mpaF", "species": "Penicillium brevicompactum", "genome": "GCF_028827555.1",
     "entries": ["BGC0000104", "BGC0002619"], "target": {"entry_protein": ["BGC0000104:ADY00133.1", "BGC0002619:AJG44383.1"]}, "evidence_type": "experimental_self_resistance"},
    {"id": "DHAD/aspterric acid", "family": "DHAD", "compound": "aspterric acid", "gene": "astD", "species": "Aspergillus terreus", "genome": "GCF_000149615.1",
     "entries": ["BGC0001475"], "target": {"entry_protein": ["BGC0001475:XP_001213593.1"]}, "evidence_type": "experimental_self_resistance"},
    {"id": "FKS1/echinocandin (sporiofungin)", "family": "FKS1", "compound": "echinocandin (sporiofungin)", "gene": "prfks1a", "species": "Pezicula radicicola", "genome": None,
     "entries": [], "target": {}, "taxon": "Pezicula radicicola", "evidence_type": "experimental_self_resistance"},
    {"id": "PROTEASOME_BETA/fellutamide B", "family": "PROTEASOME_BETA", "compound": "fellutamide B", "gene": "inpE", "species": "Aspergillus nidulans", "genome": "GCF_000011425.1",
     "entries": ["BGC0001399"], "target": {"entry_proteome_label": "proteasome", "entries": ["BGC0001399"]}, "evidence_type": "experimental_self_resistance"},
    {"id": "CYP51/restricticin (resB, A. nomiae)", "family": "CYP51", "compound": "restricticin", "gene": "rstn2", "species": "Aspergillus nomiae", "genome": "GCF_001204775.2",
     "entries": [], "target": {"reference": "A0A0L1JEW4"}, "evidence_type": "experimental_self_resistance"},
    {"id": "CYP51/lanomycin", "family": "CYP51", "compound": "lanomycin", "gene": "ORF1", "species": "Pyrenophora dematioidea", "genome": None,
     "entries": [], "target": {"reference": "P0DXV0"}, "taxon": "Pyrenophora dematioidea", "evidence_type": "experimental_self_resistance"},
    {"id": "CYP51/restricticin (resB, A. sclerotiorum)", "family": "CYP51", "compound": "restricticin", "gene": "resB", "species": "Aspergillus sclerotiorum", "genome": None,
     "entries": [], "target": {"reference": "P0DXU9"}, "taxon": "Aspergillus sclerotiorum", "evidence_type": "inferred_from_cluster_content"},
    {"id": "RPL10/ligustrone A", "family": "RPL10", "compound": "ligustrone A", "gene": "ligH", "species": "Penicillium paradoxum", "genome": "GCF_028828445.1",
     "entries": [], "target": {"family_regex": r"ribosomal protein L10|uL10|\bL10\b"}, "evidence_type": "inferred_from_cluster_content"},
    {"id": "ALS/pterrespiramide A", "family": "ALS", "compound": "pterrespiramide A", "gene": "ptsB", "species": "Aspergillus pseudoterreus", "genome": None,
     "entries": [], "target": {}, "taxon": "Aspergillus pseudoterreus", "evidence_type": "experimental_self_resistance"},
    {"id": "ALS/chlorflavonin", "family": "ALS", "compound": "chlorflavonin", "gene": "cfoL", "species": "Aspergillus candidus", "genome": None,
     "entries": [], "target": {}, "taxon": "Aspergillus candidus", "evidence_type": "inferred_from_cluster_content"},
    {"id": "METAP2/fumagillin", "family": "METAP2", "compound": "fumagillin", "gene": "fpaII (MetAP-2)", "species": "Aspergillus fumigatus", "genome": "GCA_000150145.1",
     "entries": ["BGC0001067"], "target": {"entry_protein": ["BGC0001067:EAL85125.1"]}, "evidence_type": "inferred_from_cluster_content"},
    {"id": "F1_ATPASE_BETA/citreoviridin", "family": "F1_ATPASE_BETA", "compound": "citreoviridin", "gene": "ATEG_09616", "species": "Aspergillus terreus", "genome": "GCF_000149615.1",
     "entries": ["BGC0001400"], "target": {"entry_protein": ["BGC0001400:EAU29807.1"]}, "evidence_type": "inferred_from_cluster_content"},
    {"id": "HMGCR/lovastatin", "family": "HMGCR", "compound": "lovastatin", "gene": "lvrA", "species": "Aspergillus terreus", "genome": "GCF_000149615.1",
     "entries": ["BGC0000088"], "target": {"entry_protein": ["BGC0000088:EAU29414.1"]}, "evidence_type": "inferred_from_cluster_content"},
    {"id": "LYSRS/cladosporin", "family": "LYSRS", "compound": "cladosporin", "gene": "(not named in the panel)", "species": "Cladosporium cladosporioides", "genome": "GCA_056320455.1",
     "entries": [], "target": {"family_regex": r"lysyl-tRNA|lysine--tRNA|\blysRS\b"}, "evidence_type": "inferred_from_cluster_content"},
    {"id": "CYCLOPHILIN/cyclosporin A", "family": "CYCLOPHILIN", "compound": "cyclosporin A", "gene": "(cluster cyclophilin)", "species": "Tolypocladium inflatum", "genome": None,
     "entries": [], "target": {}, "taxon": "Tolypocladium inflatum", "evidence_type": "inferred_from_cluster_content"},
)

NO_GENOME_REASONS = {
    "Pezicula radicicola": "the only assembly of the species has no gene annotation at NCBI (GCA_003008705.1)",
    "Pyrenophora dematioidea": "no assembly of the lanomycin producer is in the panel (its CYP51 sequence is checked at the protein level)",
    "Aspergillus sclerotiorum": "the assemblies of the species have no gene annotation at NCBI (GCA_025592505.1, GCA_000530345.1)",
    "Aspergillus pseudoterreus": "the only assembly of the species has no gene annotation at NCBI (GCA_002927005.1)",
    "Tolypocladium inflatum": "NRRL 8044's assembly (GCA_000421905.1) has no gene annotation at NCBI, so the cluster's cyclophilin copies cannot be counted",
    "Aspergillus candidus": "the chlorflavonin producer is not among the eleven genomes of the panel (the panel was chosen before this case was read)",
}


def counted_copies(tree: Tree, marker: str, membership: Mapping[str, tuple[str, ...]], rule: Any, top_fraction: float | None = None) -> tuple[list[str], list[str]]:
    """The counted copies of ``marker`` as ``decide`` counts them: (inside, outside) locus tags."""
    sr = tree.pkg["sr"]
    inside, outside = [], []
    for tag, (hit, cls) in tree.matches(top_fraction).items():
        if hit.marker != marker or (cls == sr.FRAGMENTED and not rule.count_fragmented_matches):
            continue
        (inside if membership.get(tag) else outside).append(tag)
    return inside, outside


def cmd_m2(args: argparse.Namespace) -> int:
    """``m2 --work W [--write-record]``: recall on T693's documented pairs, each on its producer's annotated assembly with the curated cluster as the extent, and the stage at which the criterion fired."""
    pkg = package()
    cal, sr, busco, Taxonomy = pkg["cal"], pkg["sr"], pkg["busco"], pkg["Taxonomy"]
    taxonomy = Taxonomy.open_installed()
    pins = busco.load_pins()
    refs = read_refs("mibig")
    mibig_seq = read_fasta(refhits_root() / "mibig.faa")
    by_entry = mibig_entries_by_accession(refs)
    sp_seq = read_fasta(refhits_root() / "swissprot_fungi.faa")
    found = trees(args.work, pkg, "m2")
    results = []
    for case in CASES:
        accession = case["genome"]
        tree = found.get(accession) if accession else None
        out: dict[str, Any] = {"case": case["id"], "family": case["family"], "compound": case["compound"], "species": case["species"], "gene": case["gene"], "evidence_type": case["evidence_type"], "genome": accession}
        protein_ids = list((case["target"].get("entry_protein") or [])) + ([f"swissprot:{case['target']['reference']}"] if case["target"].get("reference") else [])
        # ---- the protein-level check: does the documented protein itself match a conserved single-copy marker of its lineage?
        lineage_taxid = None
        if tree is not None:
            lineage_taxid = next(e["taxid"] for e in load_panel() if e["accession"] == accession)
        elif case.get("taxon"):
            match = taxonomy.find(case["taxon"])
            lineage_taxid = None if not match.matches else match.matches[0].taxid
        out["protein_level"] = None
        if protein_ids and lineage_taxid is not None:
            choice = busco.select_lineage_for_taxid(int(lineage_taxid), taxonomy, pins=pins)
            seqs = {pid: (sp_seq[pid.split(":", 1)[1]] if pid.startswith("swissprot:") else mibig_seq[pid]) for pid in protein_ids}
            matches = search_markers(pkg, seqs, choice.dataset, args.threads)
            out["protein_level"] = {
                "dataset": choice.dataset,
                "proteins": {pid: ({"marker": matches[pid][0].marker, "description": busco.read_marker_descriptions(busco.lineage_dir(choice.dataset)).get(matches[pid][0].marker), "bitscore": round(matches[pid][0].score, 1), "length_class": matches[pid][1]} if pid in matches else None) for pid in seqs},
            }
        if tree is None:
            out["stage"] = cal.NOT_MEASURABLE
            out["reason"] = NO_GENOME_REASONS.get(case["species"], "no annotated assembly in the panel")
            results.append(out)
            continue
        # ---- the genome: the curated cluster mapped in, the target told, the stage under every rule variant
        labels = tree.labels()
        entry_query = {v["reference_id"]: mibig_seq[v["reference_id"]] for acc in case["entries"] for v in by_entry[acc]}
        target_query = {pid: mibig_seq[pid] for pid in case["target"].get("entry_protein", [])}
        ref_query = {f"swissprot:{case['target']['reference']}": sp_seq[case["target"]["reference"]]} if case["target"].get("reference") else {}
        mapped = map_entries_to_genome(tree, {**entry_query, **target_query, **ref_query}, args.work, args.threads) if (entry_query or target_query or ref_query) else {}
        curated_tags: dict[str, set[str]] = {}
        entry_fraction = {}
        for acc in case["entries"]:
            hit_ids = [v["reference_id"] for v in by_entry[acc] if v["reference_id"] in mapped]
            entry_fraction[acc] = {"proteins": len(by_entry[acc]), "mapped": len(hit_ids)}
            if len(hit_ids) / len(by_entry[acc]) >= LOCUS_MIN_FRACTION:
                for rid in hit_ids:
                    curated_tags.setdefault(mapped[rid]["sseqid"], set()).add(acc)
        out["entries"] = entry_fraction
        locus_found = bool(curated_tags) or not case["entries"]
        target_tags: list[str] = []
        identity_unverified = False
        spec = case["target"]
        if spec.get("entry_protein"):
            target_tags = [mapped[pid]["sseqid"] for pid in spec["entry_protein"] if pid in mapped]
        elif spec.get("reference"):
            rid = f"swissprot:{spec['reference']}"
            if rid in mapped:
                target_tags = [mapped[rid]["sseqid"]]
        elif spec.get("entry_proteome_label"):
            target_tags = [t for t in curated_tags if re.search(spec["entry_proteome_label"], (labels.get(t) or {}).get("product") or "", re.I) or re.search(spec["entry_proteome_label"], tree.descriptions.get(tree._matches[t][0].marker, "") if t in tree._matches else "", re.I)]
        elif spec.get("family_regex"):
            identity_unverified = True
            membership_report = tree.membership
            for tag in sorted(membership_report):
                text = ((labels.get(tag) or {}).get("product") or "") + " | " + (tree.descriptions.get(tree._matches[tag][0].marker, "") if tag in tree._matches else "")
                if re.search(spec["family_regex"], text, re.I):
                    target_tags.append(tag)
        out["identity_unverified"] = identity_unverified
        out["target_tags"] = target_tags
        out["target_products"] = {t: (labels.get(t) or {}).get("product") for t in target_tags}
        stages: dict[str, dict[str, Any]] = {}
        for name, _, _ in VARIANTS:
            vspec = next(s for n, s, _ in VARIANTS if n == name)
            rule = tree.rule(**(vspec.get("rule") or {}))
            top = vspec.get("top_fraction")
            membership = {tag: tuple(ids) for tag, ids in tree.membership.items()}
            for tag, accs in curated_tags.items():
                membership[tag] = (*membership.get(tag, ()), *[f"curated:{a}" for a in accs])
            matches = tree.matches(top)
            per_target = []
            for tag in target_tags:
                in_bgc = bool(membership.get(tag))
                entry = matches.get(tag)
                marker = entry[0].marker if entry and not (entry[1] == sr.FRAGMENTED and not rule.count_fragmented_matches) else None
                inside, outside = counted_copies(tree, marker, membership, rule, top) if marker else ([], [])
                stage = cal.stage_of(genome=True, locus_found=locus_found, target_found=True, marker=marker is not None and in_bgc, outside_copies=len(outside), min_outside_copies=rule.min_outside_copies)
                if marker is not None and not in_bgc:
                    stage = cal.NOT_A_MARKER  # not in any BGC: the criterion is not asked of it; reported as the gene being outside every region
                per_target.append(
                    {"locus_tag": tag, "in_a_bgc": in_bgc, "marker": marker, "marker_description": tree.descriptions.get(marker) if marker else None, "bitscore": None if entry is None else round(entry[0].score, 1),
                     "length_class": None if entry is None else entry[1], "copies_inside": inside, "copies_outside": outside, "stage": stage}
                )
            if not target_tags:
                case_stage = cal.TARGET_NOT_FOUND if locus_found else cal.LOCUS_NOT_FOUND
            else:
                order = [cal.CANDIDATE, cal.COLOCATION_ONLY, cal.NOT_A_MARKER]
                case_stage = min((p["stage"] for p in per_target), key=lambda s: order.index(s) if s in order else 9)
            stages[name] = {"stage": case_stage, "targets": per_target}
        # the pipeline's own reading (antiSMASH regions only, no curated extent)
        pipeline = []
        for tag in target_tags:
            rows = [r for r in tree.evidence_rows() if r["locus_tag"] == tag]
            pipeline.append({"locus_tag": tag, "in_antismash_bgc": bool(tree.membership.get(tag)), "annotator_rows": [r["feature_type"] for r in rows]})
        out["stages"] = stages
        out["stage"] = stages["current"]["stage"]
        out["pipeline"] = pipeline
        results.append(out)
        say(f"  {case['id']}: {out['stage']} ({', '.join(target_tags) or 'no target'})")
    taxonomy.close()
    current = [r["stage"] for r in results]
    summary = cal.recall_summary(current)
    by_variant = {name: cal.recall_summary([(r["stages"][name]["stage"] if "stages" in r else r["stage"]) for r in results]) for name, _, _ in VARIANTS}
    pipeline_fired = sum(1 for r in results if r.get("pipeline") and any("self_resistance_candidate" in p["annotator_rows"] for p in r["pipeline"]))
    record = {
        **record_header(
            pkg,
            cal.M2,
            {
                "cases": "the documented cases of resources/resistance/self_resistance_targets.yaml",
                "extent": "the curated MIBiG entry mapped into the producer's assembly (>= 95 % identity, both coverages >= 90 %) merged with the antiSMASH regions; NO BGC prediction is needed for a case with an entry, so this measures the criterion and not the detectors",
                "stages": dict(cal.STAGES),
                "recall": "candidates over the cases the criterion was run on (stage not_a_marker_match, colocation_only or candidate); a case that could not be measured is no miss",
                "number_to_beat": cal.FUNARTS_STRICT_RECALL,
            },
            "T693's panel; MIBiG 5.0rc1 entries and Swiss-Prot Fungi of refhits; the panel genomes with role m2",
        ),
        "summary": summary,
        "summary_by_rule_variant": by_variant,
        "pipeline_candidates_among_targets": pipeline_fired,
        "cases": results,
    }
    say(json.dumps(summary, indent=1))
    if args.write_record:
        write_record(cal.RECORD_FILES[cal.M2], record)
    return 0


# --------------------------------------------------------------------------- measurement 5: separation from the clinical markers


def cmd_m5(args: argparse.Namespace) -> int:
    """``m5 --work W [--write-record]``: where the clinical markers of A. fumigatus (A1163, not Af293) lie in the pipeline's reading: in a BGC or not, a marker match or not, a candidate or not."""
    pkg = package()
    cal, sr = pkg["cal"], pkg["sr"]
    found = trees(args.work, pkg, "m5")
    (accession, tree), = found.items()
    sp_seq = read_fasta(refhits_root() / "swissprot_fungi.faa")
    sp_refs = read_refs("swissprot_fungi")
    labels = tree.labels()
    query = {c["accession"]: sp_seq[c["accession"]] for c in CLINICAL_REFERENCES}
    directory = args.work / "m5"
    proteome = write_fasta(tree.sequences(), directory.mkdir(parents=True, exist_ok=True) or directory / "proteome.faa")
    rows = blastp(proteome, write_fasta(query, directory / "refs.faa"), directory, args.threads, ["--sensitive", "--max-target-seqs", "5", "--max-hsps", "1", "--evalue", "1e-10"])
    best: dict[str, dict[str, Any]] = {}
    for row in rows:
        if row["qseqid"] not in best or row["bitscore"] > best[row["qseqid"]]["bitscore"]:
            best[row["qseqid"]] = row
    candidate_tags = tree.candidate_tags()
    colocated = {c.gene.entry.locus_tag for c in tree.calls() if c.feature_type == sr.COLOCATION}
    markers = []
    for ref in CLINICAL_REFERENCES:
        hit = best.get(ref["accession"])
        entry: dict[str, Any] = {"marker": ref["marker"], "reference": ref["accession"], "reference_name": (sp_refs.get(ref["accession"]) or {}).get("name"), "listed_by_card": ref["listed_by_card"], "note": ref["note"]}
        if hit is None:
            entry.update({"in_proteome": False, "status": "not_in_proteome", "explanation": "no protein of the assembly aligns to the reference (a mitochondrial gene is not in the nuclear annotation)" if ref["marker"] == "cytochrome b" else "no protein of the assembly aligns to the reference"})
        else:
            tag = hit["sseqid"]
            match = tree._matches.get(tag)
            in_bgc = bool(tree.membership.get(tag))
            status = "candidate" if tag in candidate_tags else "colocation" if tag in colocated else "marker_match_outside_bgcs" if match and not in_bgc else "in_bgc_no_marker" if in_bgc else "outside_bgcs_no_marker"
            entry.update(
                {
                    "in_proteome": True, "locus_tag": tag, "identity": round(hit["pident"], 1), "query_coverage": round(hit["qcovhsp"], 1), "subject_coverage": round(hit["scovhsp"], 1), "evalue": hit["evalue"],
                    "assembly_product_label": (labels.get(tag) or {}).get("product"), "in_antismash_bgc": in_bgc, "bgcs": list(tree.membership.get(tag, ())),
                    "busco_marker": match[0].marker if match else None, "busco_marker_description": tree.descriptions.get(match[0].marker) if match else None, "status": status,
                }
            )
        markers.append(entry)
    flagged = [m for m in markers if m["status"] == "candidate"]
    family_rows = []
    for row in candidate_rows(tree, pkg):
        if row["family"] in cal.REVIEW_FAMILIES or row["family"] in ("tubulin",):
            family_rows.append({k: row[k] for k in ("locus_tag", "bgc", "marker", "marker_description", "product_label", "family")})
    record = {
        **record_header(
            pkg,
            cal.M5,
            {"genome": accession, "markers": "Swiss-Prot Fungi proteins mapped onto the A1163 proteome by DIAMOND (best hit, e-value <= 1e-10); the card's eight markers plus the other complex II subunits", "overlap": "a clinical marker gene that the annotator flagged as a self_resistance_candidate"},
            "A. fumigatus A1163 (NOT Af293), mined with antiSMASH only and annotated by self_resistance alone; Swiss-Prot Fungi of refhits",
        ),
        "genome": accession,
        "candidate_genes": len(candidate_tags),
        "markers": markers,
        "overlap": {"markers_flagged_as_candidates": len(flagged), "markers_listed_by_card": sum(1 for m in markers if m["listed_by_card"] == "yes"), "flagged": [m["marker"] for m in flagged]},
        "colocated_markers": [m["marker"] for m in markers if m["status"] == "colocation"],
        "candidates_in_clinical_families": family_rows,
    }
    say(json.dumps({k: record[k] for k in ("overlap", "colocated_markers", "candidates_in_clinical_families")}, indent=1))
    for m in markers:
        say(f"  {m['marker']}: {m.get('status')} {m.get('locus_tag','')} {m.get('assembly_product_label') or ''} | {m.get('busco_marker_description')} | in bgc {m.get('in_antismash_bgc')}")
    if args.write_record:
        write_record(cal.RECORD_FILES[cal.M5], record)
    return 0


# --------------------------------------------------------------------------- measurement 6: the lineage-set choice

ASCOMYCOTA_SET = "ascomycota_odb12.2"


def cmd_m6(args: argparse.Namespace) -> int:
    """``m6 --work W [--write-record]``: the same test on each panel genome under ascomycota_odb12.2 instead of the class set (one more search per genome, kept in ``W/m6``), candidate counts and recall."""
    pkg = package()
    cal, sr, busco = pkg["cal"], pkg["sr"], pkg["busco"]
    found = {a: t for a, t in trees(args.work, pkg, "m6").items() if not args.genome or a in args.genome}
    directory = busco.lineage_dir(ASCOMYCOTA_SET)
    cutoffs, lengths = busco.read_scores_cutoff(directory), busco.read_lengths_cutoff(directory)
    descriptions = busco.read_marker_descriptions(directory)
    m2_path = RESOURCES / cal.RECORD_FILES[cal.M2]
    m2_cases = json.loads(m2_path.read_text(encoding="utf-8"))["cases"] if m2_path.is_file() else []
    per_genome, asco_candidates = [], {}
    for accession, tree in found.items():
        keep = args.work / "m6" / accession
        if not (keep / sr.HITS_FILE).is_file():
            started = time.monotonic()
            seqs = tree.sequences()
            hits, stats = sr.search_proteome(list(seqs.items()), directory, cutoffs, cpus=args.threads)
            sr.write_raw(keep, list(tree.entries.values()), hits, {**stats, "dataset": ASCOMYCOTA_SET})
            say(f"  {accession}: {ASCOMYCOTA_SET} searched in {time.monotonic() - started:.0f} s")
        entries, hits, stats = sr.read_raw(keep)
        matches = sr.assigned_matches(hits, lengths)
        calls = sr.decide(entries, matches, tree.membership, tree.rule())
        asco = {c.gene.entry.locus_tag: c for c in calls if c.feature_type == sr.CANDIDATE}
        cls_set = tree.candidate_tags()
        asco_candidates[accession] = set(asco)
        megabases = tree.genome_length / 1e6
        union = cls_set | set(asco)
        per_genome.append(
            {
                "accession": accession,
                "class_set": tree.dataset,
                "class_set_markers": len(busco.read_scores_cutoff(tree.dataset_dir)),
                "ascomycota_set_markers": len(cutoffs),
                "class_set_candidates": len(cls_set),
                "ascomycota_set_candidates": len(asco),
                "in_both": len(cls_set & set(asco)),
                "only_class_set": len(cls_set - set(asco)),
                "only_ascomycota_set": len(set(asco) - cls_set),
                "jaccard": round(len(cls_set & set(asco)) / len(union), 4) if union else None,
                "class_set_per_megabase": round(len(cls_set) / megabases, 3),
                "ascomycota_set_per_megabase": round(len(asco) / megabases, 3),
                "class_set_marker_matches": len(tree._matches),
                "ascomycota_set_marker_matches": len(matches),
                "ascomycota_search_seconds": stats.get("wall_time_s"),
                "candidate_examples_only_in_ascomycota_set": [{"locus_tag": t, "marker_description": descriptions.get(asco[t].marker)} for t in sorted(set(asco) - cls_set)[:5]],
            }
        )
    # recall: the documented targets that were candidates under each set
    recall = {"class_set": [], "ascomycota_set": []}
    for case in m2_cases:
        accession = case.get("genome")
        if accession not in found or not case.get("target_tags"):
            continue
        tree = found[accession]
        for tag in case["target_tags"]:
            recall["class_set"].append({"case": case["case"], "locus_tag": tag, "candidate": tag in tree.candidate_tags() or any(p["stage"] == "candidate" for p in case["stages"]["current"]["targets"] if p["locus_tag"] == tag)})
            recall["ascomycota_set"].append({"case": case["case"], "locus_tag": tag, "candidate": tag in asco_candidates[accession]})
    total_class = sum(g["class_set_candidates"] for g in per_genome)
    total_asco = sum(g["ascomycota_set_candidates"] for g in per_genome)
    record = {
        **record_header(
            pkg,
            cal.M6,
            {"sets": {"class": "the Pezizomycotina class set the annotator picks for the genome's lineage", "phylum": ASCOMYCOTA_SET}, "membership": "the antiSMASH-only BGCs of measurement 3's trees, unchanged", "recall": "the documented target genes of measurement 2 that are candidates under each set (BGC membership = the antiSMASH regions)"},
            "the panel genomes with role m6; one extra search per genome with ascomycota_odb12.2 (HMMER 3.4 via pyhmmer)",
        ),
        "pooled": {
            "genomes": len(per_genome),
            "class_set_candidates": total_class,
            "ascomycota_set_candidates": total_asco,
            "ratio_ascomycota_over_class": None if not total_class else round(total_asco / total_class, 3),
            "jaccard_mean": round(sum(g["jaccard"] for g in per_genome if g["jaccard"] is not None) / max(1, len([g for g in per_genome if g["jaccard"] is not None])), 4),
            "markers": {"class_sets": "3,424 to 4,064 (by class)", ASCOMYCOTA_SET: len(cutoffs)},
        },
        "by_genome": per_genome,
        "recall_of_documented_targets_under_antismash_regions": {name: {"candidates": sum(1 for r in rows if r["candidate"]), "targets": len(rows), "rows": rows} for name, rows in recall.items()},
    }
    say(json.dumps({"pooled": record["pooled"], "recall": {k: (v["candidates"], v["targets"]) for k, v in record["recall_of_documented_targets_under_antismash_regions"].items()}}, indent=1))
    if args.write_record:
        write_record(cal.RECORD_FILES[cal.M6], record)
    return 0


# --------------------------------------------------------------------------- the reference survey: which reference can say a flag is wrong or right


def need_directory(value: Path | str | None, default: Callable[[], Path], what: str, hint: str) -> Path:
    """An installed reference directory: the option, else the package's own asset root (``FUNSUITE_<TOOL>_DIR``, else ``third_party/<tool>`` of the checkout), which must exist."""
    path = Path(value) if value else default()
    if not path.is_dir():
        raise SystemExit(f"{what} is missing: {path} is not a directory ({hint}; or pass the directory)")
    return path


def survey_reference_entry(kind: str, entry: Mapping[str, Any]) -> tuple[list[Any], str | None]:
    """The taxon ids and the organism name an installed reference entry carries, to tell its species."""
    if kind == "phibase":
        return list(entry.get("pathogen_taxids") or []), next(iter(entry.get("pathogen_species") or []), None)
    return [entry.get("taxon_id")], entry.get("organism")


def survey_print(table: Mapping[str, Mapping[str, Any]], flagged_total: int, candidates_total: int) -> None:
    """The survey table: ``err`` and ``conf`` are the verdicts of the stated grade; ``+hyp`` and ``+mem`` the undetermined genes that lean to an error because the only step sentence is hedged or because
    the entry only says the enzyme is part of the cluster."""
    say(
        f"{'reference':46s} {'can return':20s} | all {candidates_total:<3d} {'entry':>5s} {'err':>4s} {'+hyp':>4s} {'+mem':>4s} {'conf':>4s} {'undet':>5s} {'homol':>5s} | flagged {flagged_total:<3d} {'entry':>5s} {'err':>4s} {'+hyp':>4s} {'+mem':>4s} {'conf':>4s} {'undet':>5s}"
    )
    for row in table.values():
        c, f = row["candidates"], row["flagged"]
        can = "+".join(v[:5] for v in row["can_return"]) or "none"
        if c is None:
            say(f"{row['title'][:46]:46s} {can:20s} | not computed: it returns no verdict (agreement of two of the pipeline's own rules)")
            continue
        say(
            f"{row['title'][:46]:46s} {can:20s} | {'':7s} {c['entries']:5d} {c['error']:4d} {c['hedged_error']:4d} {c['membership_only_error']:4d} {c['confirmation']:4d} {c['undetermined']:5d} {c['homologue_only']:5d} | "
            f"{'':11s} {f['entries']:5d} {f['error']:4d} {f['hedged_error']:4d} {f['membership_only_error']:4d} {f['confirmation']:4d} {f['undetermined']:5d}"
        )


def cmd_survey(args: argparse.Namespace) -> int:
    """``survey --work W [--json PATH]``: for each reference, how many candidate genes it has an entry for and which verdicts (error, confirmation, undetermined) it returns for them, over the 220 candidates and the 16 genes of measurement 1 (read-only; writes no record)."""
    import resistance_reference_survey as sv

    pkg = package()
    cal, Taxonomy = pkg["cal"], pkg["Taxonomy"]
    work = args.work.resolve()
    if not (work / "runs").is_dir():
        raise SystemExit(f"{work} holds no runs/: --work is the directory of the eleven-genome measurement (runs/<accession>/, genomes/, cache/); make it as the report's last section says")
    binary = diamond_binary()
    if binary is None:
        raise SystemExit("FUNSUITE_MIBIG_BLAST_ENV is not set (or has no bin/diamond): the DIAMOND of the funsuite-mibig-blast environment is the survey's only tool")
    from funsuite_bgc_np.phibase_db import phibase_root
    from funsuite_bgc_np.refhits_db import refhits_root as installed_refhits_root
    from funsuite_bgc_np.tcdb_db import tcdb_root

    refhits = need_directory(args.refhits_dir, installed_refhits_root, "the installed refhits databases", "run `funsuite setup --tools refhits`")
    phibase = need_directory(args.phibase_dir, phibase_root, "the installed PHI-base database", "run `funsuite setup --tools phibase`")
    tcdb = need_directory(args.tcdb_dir, tcdb_root, "the installed TCDB database", "run `funsuite setup --tools tcdb`")
    externals: dict[str, Path] = {}
    for item in args.external or []:
        name, _, location = item.partition("=")
        if not name or not location or not Path(location).is_file():
            raise SystemExit(f"--external NAME=PATH needs an existing FASTA file, got {item!r}")
        externals[name] = Path(location)
    if args.json is not None:
        target = args.json.resolve()
        if RESOURCES.resolve() in target.parents or work in target.parents:
            raise SystemExit(f"--json {target} is inside the package's resources or the kept work directory: the survey writes no record there")
    if args.scratch is not None and work in args.scratch.resolve().parents:
        raise SystemExit("--scratch is inside the kept work directory, which the survey only reads")

    panel = {entry["accession"]: entry for entry in load_panel()}
    found = trees(work, pkg, "m3")
    missing = sorted(a for a, e in panel.items() if "m3" in e["roles"] and a not in found)
    if missing:
        raise SystemExit(f"no annotated tree under {work}/runs for {', '.join(missing)}: the survey reads the kept eleven-genome runs and never starts one")
    record = cal.load_record(cal.M1)
    positives = cal.load_record(cal.M2)
    if record is None or positives is None:
        raise SystemExit("the records of measurements 1 and 2 are missing from the package: the survey needs the flagged genes and the documented pairs")

    taxonomy = Taxonomy.open_installed()

    def species_of(taxid: int) -> int | None:
        node = taxonomy.species(int(taxid))
        return None if node is None else int(node.taxid)

    if args.scratch is not None:
        args.scratch.mkdir(parents=True, exist_ok=True)
    scratch_context = tempfile.TemporaryDirectory(prefix="resistance_survey_", dir=args.scratch)
    try:
        scratch = Path(scratch_context.name)
        genes: dict[str, dict[str, Any]] = {}
        proteomes: dict[str, dict[str, str]] = {}
        context: dict[str, dict[str, Any]] = {}
        for accession, tree in found.items():
            proteomes[accession] = tree.sequences()
            species_taxid = species_of(panel[accession]["taxid"])
            context[accession] = {"species_taxid": species_taxid, "binomial": sv.binomial(panel[accession]["species"])}
            for row in candidate_rows(tree, pkg):
                tag = row["locus_tag"]
                if tag not in proteomes[accession]:
                    raise SystemExit(f"{accession}: the candidate {tag} has no protein in the proteome the annotator read")
                genes[f"{accession}|{tag}"] = {
                    "genome": accession, "locus_tag": tag, "marker": row["marker"], "marker_description": row["marker_description"], "product_label": row["product_label"],
                    "family": row["family"], "in_core_extent": row["in_core_extent"], "paralogue": [], "references": {},
                }
        flagged = [f"{g['genome']}|{g['locus_tag']}" for g in record["b_whole_criterion"]["flagged_genes"]]
        for key in genes:
            genes[key]["candidate"] = True
        # measurement 1 counts a curated cluster as a BGC, so a gene of a curated cluster outside every antiSMASH region can be flagged without being one of the 220 candidates: it is searched too
        outside = []
        for flagged_gene in record["b_whole_criterion"]["flagged_genes"]:
            key = f"{flagged_gene['genome']}|{flagged_gene['locus_tag']}"
            if key in genes:
                continue
            if flagged_gene["genome"] not in proteomes or flagged_gene["locus_tag"] not in proteomes[flagged_gene["genome"]]:
                raise SystemExit(f"the flagged gene {key} of measurement 1 has no protein in the kept run: the record and the work directory disagree")
            outside.append(key)
            genes[key] = {
                "genome": flagged_gene["genome"], "locus_tag": flagged_gene["locus_tag"], "marker": flagged_gene["marker"], "marker_description": flagged_gene["marker_description"],
                "product_label": flagged_gene["product_label"], "family": cal.family_of(flagged_gene["marker_description"], flagged_gene["product_label"]), "in_core_extent": None,
                "paralogue": [], "references": {}, "candidate": False,
            }
        say(f"{sum(1 for g in genes.values() if g['candidate'])} candidates in {len(found)} genomes; {len(flagged)} flagged genes of measurement 1, of which {len(outside)} are not candidates of the antiSMASH-only runs ({', '.join(outside) or 'none'})")

        # a candidate with a paralogue as close as an entry could not be told from it: the genome's own proteome is searched with the candidates only
        for accession, sequences in proteomes.items():
            tags = [g["locus_tag"] for g in genes.values() if g["genome"] == accession]
            fasta = write_fasta(sequences, scratch / f"proteome_{accession}.faa")
            hits = sv.group_by_query(blastp(fasta, write_fasta({t: sequences[t] for t in tags}, scratch / f"candidates_{accession}.faa"), scratch, args.threads, sv.PARALOGUE_OPTIONS))
            for tag in tags:
                genes[f"{accession}|{tag}"]["paralogue"] = sorted({r["sseqid"] for r in hits.get(tag, []) if r["sseqid"] != tag})
            for leftover in scratch.glob(f"proteome_{accession}.*"):
                leftover.unlink()
        say(f"candidates with a paralogue at >= {sv.SAME_GENE_IDENTITY:g} % identity and {sv.SAME_GENE_COVERAGE:g} % coverage: {sum(1 for g in genes.values() if g['paralogue'])}")

        queries = write_fasta({key: proteomes[g["genome"]][g["locus_tag"]] for key, g in genes.items()}, scratch / "candidates.faa")
        manifest = json.loads((refhits / "manifest.json").read_text(encoding="utf-8")) if (refhits / "manifest.json").is_file() else {}
        releases: dict[str, Any] = {}
        installed = {"mibig": refhits, "swissprot_fungi": refhits, "mite": refhits, "funbgcs": refhits, "phibase": phibase, "tcdb": tcdb}
        for name, directory in installed.items():
            fasta, refs_path = directory / f"{name}.faa", directory / f"{name}.refs.tsv"
            if not fasta.is_file():
                raise SystemExit(f"{fasta} is missing: run `funsuite setup --tools {'refhits' if directory == refhits else name}`")
            refs = sv.read_refs_table(refs_path)
            started = time.monotonic()
            hits = sv.group_by_query(blastp(fasta, queries, scratch, args.threads, sv.SEARCH_OPTIONS))
            say(f"  {name}: {sum(len(v) for v in hits.values())} hits for {len(hits)} candidates ({time.monotonic() - started:.1f} s)")
            if directory == refhits:
                releases[name] = (manifest.get("databases", {}).get(name, {}) or {}).get("release")
            else:
                own = json.loads((directory / "manifest.json").read_text(encoding="utf-8")) if (directory / "manifest.json").is_file() else {}
                releases[name] = own.get("release") or own.get("snapshot_date")
            for key, gene in genes.items():
                where = context[gene["genome"]]

                def species_ok(sseqid: str, _where: Mapping[str, Any] = where, _name: str = name, _refs: Mapping[str, Any] = refs) -> bool:
                    taxids, organism = survey_reference_entry(_name, _refs[sseqid])
                    return sv.same_species(taxids, organism, _where["species_taxid"], _where["binomial"], species_of)

                state = sv.entries_of(hits.get(key, []), species_ok, has_paralogue=bool(gene["paralogue"]))
                verdict = None
                if state["state"] == sv.ENTRY:
                    entry_rows = [refs[e] for e in state["entries"]]
                    if name == "mibig":
                        verdict = sv.mibig_verdict(c for e in entry_rows for c in e.get("mibig_category") or [])
                        state["compounds"] = sorted({c for e in entry_rows for c in (e.get("source_details") or {}).get("compounds", [])})
                    elif name == "swissprot_fungi":
                        verdict = sv.merge_verdicts([sv.swissprot_verdict(e, [gene["locus_tag"]]) for e in entry_rows])
                        state["names"] = [e.get("name") for e in entry_rows]
                        state["function"] = (entry_rows[0].get("function") or "")[:400]
                    elif name == "mite":
                        verdict = sv.merge_verdicts([sv.mite_verdict(e) for e in entry_rows])
                    else:
                        verdict = sv.Verdict(sv.UNDETERMINED, REFERENCE_NO_VERDICT[name])
                        if name == "phibase":
                            state["chemistry_phenotypes"] = sorted({p for e in entry_rows for p in sv.chemistry_phenotypes(e)})
                        elif name == "tcdb":
                            state["families"] = sorted({e.get("tc_family") or "" for e in entry_rows})
                        elif name == "funbgcs":
                            state["metabolites"] = sorted({(e.get("source_details") or {}).get("metabolite") or "" for e in entry_rows})
                state["verdict"] = None if verdict is None else verdict.as_dict()
                gene["references"][name] = state

        # the documented pairs: genes the literature shows (or only infers) to protect the producer, found among the candidates by locus tag
        pair_cases: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for case in positives["cases"]:
            for tag in sorted(set(case.get("target_tags") or [])):
                pair_cases[f"{case['genome']}|{tag}"].append(case)
        for key, gene in genes.items():
            cases = pair_cases.get(key)
            if cases:
                verdict = sv.merge_verdicts([sv.documented_pair_verdict(c["evidence_type"]) for c in cases])
                gene["references"]["documented_pairs"] = {"state": sv.ENTRY, "entries": [c["case"] for c in cases], "verdict": verdict.as_dict()}
            else:
                gene["references"]["documented_pairs"] = {"state": sv.NONE, "entries": [], "verdict": None}

        # the bacterial resistance databases (given by path): no sequence of another kingdom is the entry of a fungal gene, so they only show homologues
        names = [*installed, "documented_pairs"]
        for label, fasta_path in externals.items():
            hits = sv.group_by_query(blastp(fasta_path, queries, scratch, args.threads, sv.SEARCH_OPTIONS))
            for key, gene in genes.items():
                state = sv.entries_of(hits.get(key, []), lambda _s: False, has_paralogue=False)
                state["best_hit"] = None if not hits.get(key) else max(hits[key], key=lambda r: r["bitscore"])["sseqid"]
                state["verdict"] = None
                gene["references"][f"external:{label}"] = state
            names.append(f"external:{label}")
            say(f"  external {label}: {sum(len(v) for v in hits.values())} hits for {len(hits)} candidates")

        table = sv.survey_table(genes, flagged, names)
        table["orthogonal"] = {**sv.reference_meta("orthogonal"), "can_return": [], "candidates": None, "flagged": None}
        survey_print(table, len(flagged), sum(1 for g in genes.values() if g["candidate"]))
        report = {
            "format": "1",
            "measured_on": today(),
            "script": SCRIPT + " survey",
            "tools": versions(),
            "definitions": {
                "verdicts": list(sv.VERDICTS),
                "same_gene": {"identity_percent": sv.SAME_GENE_IDENTITY, "coverage_percent": sv.SAME_GENE_COVERAGE, "species": "same NCBI species (or the binomial of the organism name when the entry has no taxon id)", "no_paralogue_in_the_proteome": True},
                "homologue": {"evalue": sv.HOMOLOGUE_EVALUE, "coverage_percent": sv.HOMOLOGUE_COVERAGE},
            },
            "candidates": sum(1 for g in genes.values() if g["candidate"]),
            "flagged": len(flagged),
            "flagged_that_are_not_candidates": outside,
            "candidates_with_a_paralogue": sum(1 for g in genes.values() if g["paralogue"]),
            "reference_releases": releases,
            "references": table,
            "genes": [{k: v for k, v in {**g, "flagged": key in flagged}.items()} for key, g in genes.items()],
        }
        if args.json is not None:
            args.json.parent.mkdir(parents=True, exist_ok=True)
            args.json.write_text(json.dumps(report, indent=1, sort_keys=False, ensure_ascii=False) + "\n", encoding="utf-8")
            say(f"survey written: {args.json} ({args.json.stat().st_size} bytes)")
    finally:
        taxonomy.close()
        scratch_context.cleanup()
    return 0



# --------------------------------------------------------------------------- the rule variants: would excluding a cluster's own enzymes improve the candidates


def variant_print(title: str, tallies: Sequence[Mapping[str, Any]], flagged_candidates: int) -> None:
    """One table of variants: the genes each can decide, those it leaves, the flagged genes and the documented positives that stay, and the survey's classes it removes."""
    say(title)
    say(f"{'variant':20s} {'decided':>7s} {'undec.':>6s} {'excl.':>5s} {'left':>5s} {'flagged left':>12s} {'strict kept':>11s} {'documented kept':>15s} | removed: {'err':>4s} {'hyp':>4s} {'mem':>4s} {'conf':>4s} {'other':>5s} {'none':>5s}")
    for t in tallies:
        removed = t["removed_by_survey_class"]
        documented = t["documented"]
        strict = [k for k, v in documented.items() if v["strict"]]
        strict_kept = sum(1 for k in strict if k in t["documented_kept"])
        kept = len(t["documented_kept"])
        name = t["variant"] + (" +P" if t["plus_panel"] else "")
        say(
            f"{name:20s} {t['decided']:7d} {t['undecided']:6d} {t['excluded']:5d} {t['left']:5d} {len(t['flagged_left']):>6d}/{flagged_candidates:<5d} {strict_kept:>5d}/{len(strict):<5d} {kept:>9d}/{len(documented):<5d} | "
            f"{len(removed['stated_error']):>13d} {len(removed['hedged_error']) + len(removed['hedged_confirmation']):>4d} {len(removed['membership_only_error']):>4d} {len(removed['confirmation']):>4d} "
            f"{len(removed['other_entry']):>5d} {len(removed['no_entry']):>5d}"
        )


def cmd_variants(args: argparse.Namespace) -> int:
    """``variants --work W --survey S.json [--roles R.json] [--json PATH]``: what each rule variant that would exclude a cluster's own enzymes does to the 220 candidates, crossed with the survey's verdicts (read-only; writes no record and changes no rule)."""
    import resistance_candidate_variants as cv

    pkg = package()
    cal = pkg["cal"]
    work = args.work.resolve()
    if not (work / "runs").is_dir():
        raise SystemExit(f"{work} holds no runs/: --work is the directory of the eleven-genome measurement (runs/<accession>/, genomes/, cache/)")
    if not args.survey.is_file():
        raise SystemExit(f"{args.survey} is missing: make it with `{SCRIPT} survey --work {work} --json {args.survey}` (the variants cross the survey's verdicts)")
    if args.json is not None:
        target = args.json.resolve()
        if RESOURCES.resolve() in target.parents or work in target.parents:
            raise SystemExit(f"--json {target} is inside the package's resources or the kept work directory: the variants write no record there")
    survey = json.loads(args.survey.read_text(encoding="utf-8"))
    positives = cal.load_record(cal.M2)
    if positives is None:
        raise SystemExit("the record of measurement 2 is missing from the package: the variants need the documented pairs")
    candidates = [g for g in survey["genes"] if g.get("candidate", True)]
    keys = {f"{g['genome']}|{g['locus_tag']}" for g in candidates}
    documented = cv.documented_genes(positives, keys)

    detector: dict[str, dict[str, Any]] = {}
    panel: dict[str, str] = {}
    score_fraction: dict[str, float | None] = {}
    for genome in sorted({g["genome"] for g in candidates}):
        report = work / "runs" / genome / "c_step1_bgc_mining" / "bgc_mining.json"
        evidence = work / "runs" / genome / "d_step2_bgc_annotate" / "evidence" / "self_resistance.tsv"
        if not report.is_file() or not evidence.is_file():
            raise SystemExit(f"{genome}: the kept tree has no BGC Mining report or no self_resistance rows under {work}/runs/{genome}: the variants read the kept eleven-genome runs and never start one")
        for tag, labels in cv.detector_label_rows(json.loads(report.read_text(encoding="utf-8"))["bgcs"]).items():
            detector[f"{genome}|{tag}"] = labels
        with evidence.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle, delimiter="\t"):
                if row["feature_type"] == pkg["sr"].CANDIDATE:
                    qualifiers = json.loads(row["qualifiers"])
                    panel[f"{genome}|{row['locus_tag']}"] = qualifiers.get("target_panel_status")
                    own = [c.get("score_fraction_of_top") for c in qualifiers["copies"] if c.get("identical_to_row_gene")]
                    score_fraction[f"{genome}|{row['locus_tag']}"] = own[0] if own else None
    if set(panel) != keys:
        raise SystemExit(f"the survey and the kept rows disagree on the candidates ({len(set(panel) ^ keys)} genes differ): make the survey from the same --work")

    roles: dict[str, Any] = {}
    if args.roles is not None:
        roles_doc = json.loads(args.roles.read_text(encoding="utf-8"))
        roles = roles_doc["genes"]
    genes = []
    for g in candidates:
        key = f"{g['genome']}|{g['locus_tag']}"
        genes.append(
            {
                "genome": g["genome"], "locus_tag": g["locus_tag"], "flagged": bool(g.get("flagged")), "family": g.get("family"), "marker_description": g.get("marker_description"),
                "product_label": g.get("product_label"), "survey": cv.survey_class(g["references"].get("swissprot_fungi")),
                "documented": (documented.get(key) or {}).get("case"), "strict": bool((documented.get(key) or {}).get("strict")),
                "detector": detector.get(key), "in_bgc_score_fraction": score_fraction.get(key), "panel_status": (roles.get(key) or {}).get("panel_status", panel[key]), "annotation": roles.get(key),
            }
        )
    flagged_candidates = sum(1 for g in genes if g["flagged"])
    say(f"{len(genes)} candidates in {len({g['genome'] for g in genes})} genomes; {flagged_candidates} of the {survey['flagged']} flagged genes are candidates; {len(documented)} documented genes among them ({sum(1 for v in documented.values() if v['strict'])} strict recalls)")
    say(f"panel status of the kept rows: {dict(Counter(panel.values()))}")

    tier_a = [cv.tally(genes, v, plus_panel=p) for v in ("D", "D-core") for p in (False, True)]
    variant_print("Tier A: the kept trees, all candidates (D, D-core; +P is undecided where the panel was not read)", tier_a, flagged_candidates)
    tier_b: list[dict[str, Any]] = []
    scope = [g for g in genes if g["annotation"]]
    if scope:
        say(f"Tier B: {len(scope)} candidates of the annotated clusters ({', '.join(sorted({g['genome'] for g in scope}))})")
        tier_b = [cv.tally(scope, v, plus_panel=p) for v in cv.VARIANTS for p in (False, True)]
        variant_print("Tier B: the candidates of the annotated clusters (variants decided there)", tier_b, sum(1 for g in scope if g["flagged"]))
        say("Tier B: every candidate of the annotated clusters (graded as = section 7's class or the documented pair; role = final role; independent = the role without the genome's own references; basis = what gave the role)")
        say(f"{'gene':28s} {'graded as':22s} {'detector':26s} {'role':22s} {'basis':24s} {'independent':22s} {'class / EC':40s} panel")
        for g in sorted(scope, key=lambda g: (g["genome"], g["locus_tag"])):
            a = g["annotation"]
            labels = g["detector"]
            detector_text = "-" if labels is None else ("core" if labels["is_core"] else "/".join(labels["functions"]))
            say(
                f"{g['genome'] + '|' + g['locus_tag']:28s} {(g['documented'] and 'documented') or g['survey']:22s} {detector_text:26s} {a['role']:22s} {a.get('role_basis', ''):24s} "
                f"{str(a['role_independent']):22s} {(a['protein_class'] or '-') + ' ' + ','.join(a['ec']):40s} {g['panel_status']}"
            )
    report = {
        "format": "1",
        "measured_on": today(),
        "script": SCRIPT + " variants",
        "tools": versions() if diamond_binary() else {},
        "variants": {name: dict(spec) for name, spec in cv.VARIANTS.items()},
        "candidates": len(genes),
        "flagged_candidates": flagged_candidates,
        "documented": documented,
        "panel_status": dict(Counter(panel.values())),
        "tier_a": tier_a,
        "tier_b": tier_b,
        "genes": genes,
    }
    if args.json is not None:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(report, indent=1, sort_keys=False, ensure_ascii=False) + "\n", encoding="utf-8")
        say(f"variants written: {args.json} ({args.json.stat().st_size} bytes)")
    return 0


#: The clusters of the genes the reference survey graded or a documented pair names, by assembly (the BGC ids of the kept BGC Mining reports): what ``reduce`` keeps by default.
KNOWN_CLUSTERS: Mapping[str, Mapping[str, str]] = {
    "GCF_000011425.1": {"BGC_006_NC_066258.1": "aspercryptin", "BGC_016_NC_066258.1": "fellutamide B"},
    "GCA_000150145.1": {"BGC_012a_DS499599.1": "gliotoxin"},
    "GCF_000149615.1": {"BGC_002_NT_165939.1": "lovastatin"},
    "GCF_028827555.1": {"BGC_030_NW_026623206.1": "mycophenolic acid"},
    "GCF_000240135.3": {"BGC_001_NC_026474.1": "gramillin"},
}


def clone_tree(source: Path, target: Path) -> None:
    """Copy a directory tree; on a file system that clones (APFS) the copy shares the blocks and costs no space until a file is rewritten."""
    target.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform == "darwin":
        done = subprocess.run(["cp", "-c", "-R", str(source), str(target)], capture_output=True, text=True, check=False)
        if done.returncode == 0:
            return
    shutil.copytree(source, target, symlinks=True)


def cmd_reduce(args: argparse.Namespace) -> int:
    """``reduce --work W --out OUT [--cluster ASSEMBLY=BGC[,BGC...] | --all-bgcs]``: a copy of the kept BGC Mining reports that holds only the named clusters (default: the clusters of the genes the survey graded) or every BGC, so BGC Annotate can be run on a few dozen proteins (read-only on the kept runs)."""
    work = args.work.resolve()
    out = args.out.resolve()
    if out == work or work in out.parents or out in work.parents:
        raise SystemExit(f"--out {out} and the kept work directory {work} overlap: the cut-down copy is written elsewhere")
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"--out {out} is not empty: the cut-down copy is made in a new directory")
    wanted: dict[str, list[str]] = {}
    if args.all_bgcs:
        if args.cluster:
            raise SystemExit("--all-bgcs and --cluster exclude each other")
        for report_path in sorted((work / "runs").glob("*/c_step1_bgc_mining/bgc_mining.json")):
            wanted[report_path.parts[-3]] = [b["consolidated_id"] for b in json.loads(report_path.read_text(encoding="utf-8"))["bgcs"]]
        if not wanted:
            raise SystemExit(f"{work}/runs holds no BGC Mining report: --work is the directory of the eleven-genome measurement")
    for item in args.cluster or []:
        accession, _, bgcs = item.partition("=")
        if not accession or not bgcs:
            raise SystemExit(f"--cluster ASSEMBLY=BGC[,BGC...] needs both parts, got {item!r}")
        wanted[accession] = [b for b in bgcs.split(",") if b]
    if not wanted:
        wanted = {accession: list(bgcs) for accession, bgcs in KNOWN_CLUSTERS.items()}
    for accession, ids in wanted.items():
        run = work / "runs" / accession
        report_path = run / "c_step1_bgc_mining" / "bgc_mining.json"
        if not report_path.is_file():
            raise SystemExit(f"{report_path} is missing: the kept run of {accession} is not under {work}")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        present = {b["consolidated_id"] for b in report["bgcs"]}
        absent = sorted(set(ids) - present)
        if absent:
            raise SystemExit(f"{accession}: {', '.join(absent)} is not a BGC of the kept report")
        target = out / accession
        for part in ("a_input", "c_step1_bgc_mining"):
            if (run / part).is_dir():
                clone_tree(run / part, target / part)
        if (run / "results_manifest.json").is_file():
            shutil.copy2(run / "results_manifest.json", target / "results_manifest.json")
        kept = [b for b in report["bgcs"] if b["consolidated_id"] in set(ids)]
        report["bgcs"] = kept
        report["total_consolidated_bgcs"] = len(kept)
        written = target / "c_step1_bgc_mining" / "bgc_mining.json"
        written.unlink()
        written.write_text(json.dumps(report, ensure_ascii=False) + "\n", encoding="utf-8")
        genes = sum(len(b["genes"]) for b in kept)
        say(f"{accession}: {len(kept)} BGC(s) kept ({', '.join(ids)}), {genes} genes -> {target}")
    return 0


#: The annotators that read InterProScan's rows (or its run): left out of a replay, they show what the InterProScan run adds to a gene's role.
INTERPROSCAN_DEPENDENT: tuple[str, ...] = ("interproscan_ingest", "localization", "transcription_factors", "catalytic_integrity", "p450", "virulence_families", "self_resistance")


def tree_rows(tree: Path) -> tuple[Any, dict[str, Any], list[Any], dict[str, dict[str, Any]], dict[str, list[Any]]]:
    """A BGC Annotate tree as the runner left it (read-only): the scope, the report, the tool runs but reconciliation's, the gene rows by sequence key and the BGC rows by annotator."""
    from funsuite_bgc_np.bgc_annotate import runner
    from funsuite_bgc_np.consolidation.models import AnnotationEvidence, AnnotationToolRun

    csv.field_size_limit(1 << 30)
    scope = runner.load_scope(tree / "c_step1_bgc_mining" / "bgc_mining.json")
    report = json.loads((tree / "d_step2_bgc_annotate" / "bgc_annotate.json").read_text(encoding="utf-8"))
    runs = [AnnotationToolRun.model_validate(run) for run in report["tool_runs"] if run["annotator"] != "annotation_reconcile"]
    rows_by_key: dict[str, dict[str, Any]] = {}
    bgc_rows: dict[str, list[Any]] = {}
    for table in sorted((tree / "d_step2_bgc_annotate" / "evidence").glob("*.tsv")):
        is_bgc = table.name.endswith(".bgc.tsv")
        annotator = table.name.removesuffix(".bgc.tsv" if is_bgc else ".tsv")
        with table.open(encoding="utf-8", newline="") as handle:
            reader = csv.reader(handle, delimiter="\t")
            next(reader)
            parsed = [AnnotationEvidence.from_tsv_values(cells, bgc=is_bgc) for cells in reader]
        if is_bgc:
            bgc_rows[annotator] = parsed
        else:
            for row in parsed:
                rows_by_key.setdefault(str(row.seq_key), {}).setdefault(row.evidence_id, row)
    return scope, report, runs, rows_by_key, bgc_rows


def replay_genes(scope: Any, report: Mapping[str, Any], runs: Sequence[Any], rows_by_key: Mapping[str, Mapping[str, Any]], bgc_rows: Mapping[str, Sequence[Any]], *, drop_donor_hits: bool = False, drop_annotators: Sequence[str] = ()) -> dict[str, Any]:
    """The gene annotations (``{locus tag: GeneAnnotation}``) reconciliation gives the kept rows, with the rows it is told to leave out left out: the ``ref_hit`` rows flagged ``non_independent`` (a reference of the
    genome's own strain or species) and every row and tool run of the annotators in ``drop_annotators``. Nothing is written and no annotator runs."""
    from funsuite_bgc_np.bgc_annotate import runner
    from funsuite_bgc_np.bgc_annotate.funbgcs_entry_similarity import summary_derived, summary_floor_by_bgc
    from funsuite_bgc_np.bgc_annotate.mibig_entry_similarity import below_floor_by_bgc

    dropped = set(drop_annotators)
    kept_rows = {
        key: {i: r for i, r in rows.items() if r.annotator not in dropped and not (drop_donor_hits and r.feature_type == "ref_hit" and r.qualifiers.get("non_independent") is True)}
        for key, rows in rows_by_key.items()
    }
    kept_bgc = {annotator: rows for annotator, rows in bgc_rows.items() if annotator not in dropped}
    kept_runs = [run for run in runs if run.annotator not in dropped]
    reference = report["metadata"]["annotator_summaries"].get("reference_homology", {})
    funbgcs = reference.get("funbgcs_entry_similarity")
    reconciled = runner._reconcile(
        scope, kept_runs, kept_rows, kept_bgc, set(kept_bgc), lambda _message: None,
        below_floor_by_bgc(reference.get("mibig_entry_similarity")), summary_floor_by_bgc(funbgcs), summary_derived(funbgcs), report["metadata"].get("host_context", "unknown"),
    )
    if reconciled.result is None:
        raise SystemExit(f"reconciliation failed on the kept rows: {reconciled.warning}")
    return {gene.locus_tag: gene for gene in reconciled.result.genes}


def independence_not_assessed(rows: Mapping[str, Any]) -> bool:
    """The rule of ``level_independent``: a reference hit that can inform a level and has no recorded taxon relation may be a donor of the genome's own species, so the gene is not called independent."""
    from funsuite_bgc_np import taxon_relation as taxrel

    return any(r.feature_type == "ref_hit" and r.level_hint != "E4" and r.qualifiers.get("taxon_relation") not in taxrel.RELATIONS for r in rows.values())


def cmd_roles(args: argparse.Namespace) -> int:
    """``roles --reduced DIR [--interproscan-from DIR] [--json PATH]``: the final role of every gene of the annotated clusters, and the role it keeps without the reference hits of the genome's own strain or species and (where InterProScan ran) without InterProScan's rows (read-only: reconciliation is replayed on the kept rows; no annotator runs)."""
    import resistance_candidate_variants as cv

    pkg = package()
    from funsuite_bgc_np.bgc_annotate import runner

    reduced = args.reduced.resolve()
    if args.json is not None and (RESOURCES.resolve() in args.json.resolve().parents or reduced in args.json.resolve().parents):
        raise SystemExit(f"--json {args.json.resolve()} is inside the package's resources or the annotated trees: the roles write no record there")
    trees_found = sorted(p for p in reduced.iterdir() if (p / "d_step2_bgc_annotate" / "bgc_annotate.json").is_file()) if reduced.is_dir() else []
    if not trees_found:
        raise SystemExit(f"{reduced} holds no annotated tree (<assembly>/d_step2_bgc_annotate/bgc_annotate.json): make one with `{SCRIPT} reduce` and run `funsuite bgc-annotate` on each folder")
    classes = {c.id: c for c in runner.load_reconcile_resources().classes}
    from funsuite_bgc_np.bgc_annotate import self_resistance_panel as target_panel

    panel_index = target_panel.PanelIndex.of(target_panel.load_panel())
    out: dict[str, Any] = {}
    trees: dict[str, Any] = {}
    for tree in trees_found:
        genome = tree.name
        scope, report, runs, rows_by_key, bgc_rows = tree_rows(tree)
        status = {run.annotator: run.status for run in runs}
        say(f"{genome}: {len(scope.genes)} genes; annotators {', '.join(f'{a}={s}' for a, s in sorted(status.items()))}")
        everything = replay_genes(scope, report, runs, rows_by_key, bgc_rows)
        mismatched = sorted(g["locus_tag"] for g in report["genes"] if g["role"] != everything[g["locus_tag"]].role)
        if mismatched:
            raise SystemExit(f"{genome}: the replay differs from the report's role for {len(mismatched)} genes ({', '.join(mismatched[:5])}): the replay is not the run's reconciliation")
        without_ips = None
        companion = None if args.interproscan_from is None else args.interproscan_from.resolve() / genome
        if status.get("interproscan_ingest") != "done" and companion is not None and (companion / "d_step2_bgc_annotate" / "bgc_annotate.json").is_file():
            # the same proteins annotated with InterProScan in another run: its rows and tool runs join this tree's (reconciliation reads rows and tool runs only, so the union is what one run of both would give)
            _scope, _report, companion_runs, companion_rows, _bgc = tree_rows(companion)
            companion_status = {run.annotator: run.status for run in companion_runs}
            if companion_status.get("interproscan_ingest") == "done":
                added = [a for a in INTERPROSCAN_DEPENDENT if companion_status.get(a) == "done"]
                without_ips = everything
                rows_by_key = {key: dict(rows) for key, rows in rows_by_key.items()}
                for key, rows in companion_rows.items():
                    for evidence_id, row in rows.items():
                        if row.annotator in added:
                            rows_by_key.setdefault(key, {})[evidence_id] = row
                runs = [*runs, *[run for run in companion_runs if run.annotator in added]]
                status = {**status, **{a: companion_status[a] for a in added}}
                say(f"{genome}: the rows of {', '.join(added)} from {companion.parent.name}/{genome} are added (InterProScan ran there)")
                everything = replay_genes(scope, report, runs, rows_by_key, bgc_rows)
        independent = replay_genes(scope, report, runs, rows_by_key, bgc_rows, drop_donor_hits=True)
        ran_interproscan = status.get("interproscan_ingest") == "done"
        if ran_interproscan and without_ips is None:
            without_ips = replay_genes(scope, report, runs, rows_by_key, bgc_rows, drop_annotators=INTERPROSCAN_DEPENDENT)
        trees[genome] = {"annotators": status, "reconciliation_version": report.get("reconciliation_version"), "genes": len(scope.genes), "interproscan": ran_interproscan, "host_context": report["metadata"].get("host_context")}
        for tag, annotation in everything.items():
            rows = rows_by_key.get(str(scope.genes[tag].seq_key), {})
            donors = [r for r in rows.values() if r.feature_type == "ref_hit" and r.qualifiers.get("non_independent") is True]
            not_assessed = independence_not_assessed(rows) or "reference_homology" not in status
            protein_class = classes.get(annotation.protein_class or "")
            if ran_interproscan:
                domain_rows = [r.model_dump(mode="json") for r in rows.values() if r.annotator == target_panel.SOURCE_ANNOTATOR]
                matches = target_panel.protein_matches(panel_index, {target_panel.SOURCE_ANNOTATOR: {str(scope.genes[tag].seq_key): domain_rows}}, str(scope.genes[tag].seq_key))
                panel_status, panel_families = (target_panel.MATCHED if matches else target_panel.NO_MATCH), [m.family.id for m in matches]
            else:
                panel_status, panel_families = target_panel.NOT_READ, []
            out[f"{genome}|{tag}"] = {
                "panel_status": panel_status,
                "panel_families": panel_families,
                "role": annotation.role,
                "role_independent": None if not_assessed else independent[tag].role,
                "role_without_interproscan": None if without_ips is None else without_ips[tag].role,
                "level": annotation.level,
                "level_independent": annotation.level_independent,
                "protein_class": annotation.protein_class,
                "enzyme_class": None if protein_class is None else bool(protein_class.enzyme),
                "ec": list(annotation.ec),
                "characterized_references": [{"source": c.source, "accession": c.accession, "symbol": c.symbol, "identity": c.identity, "taxon_relation": c.taxon_relation} for c in annotation.characterized_references],
                "donor_hits": [{"annotator": r.annotator, "feature_id": r.feature_id, "label": r.feature_label, "identity": r.identity, "relation": r.qualifiers.get("taxon_relation"), "level_hint": r.level_hint} for r in donors],
                "conflicts": [c.policy for c in annotation.conflicts],
                "flags": [str(f.flag) if hasattr(f, "flag") else str(f) for f in annotation.flags],
                "tools_run": list(annotation.tools_run),
                "role_basis": cv.role_basis(annotation.summary),
                "summary": annotation.summary,
            }
    document = {"format": "1", "measured_on": today(), "script": SCRIPT + " roles", "funsuite_bgc_np": str(pkg["where"]), "trees": trees, "genes": out}
    counts = Counter(g["role"] for g in out.values())
    say(f"{len(out)} genes; roles {dict(counts.most_common())}")
    if args.json is not None:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(document, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        say(f"roles written: {args.json} ({args.json.stat().st_size} bytes)")
    return 0

#: What the references that cannot return a verdict say about an entry they hold for a gene.
REFERENCE_NO_VERDICT = {
    "funbgcs": "the entry states membership of a characterised cluster and a curated name, no role",
    "phibase": "the installed table gives a chemistry-target phenotype without naming the chemical",
    "tcdb": "the entry is a transporter family and its substrates, not a statement about this gene and a compound",
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--work", required=True, type=Path, help="the scratch directory (genomes/, runs/, cache/)")
    common.add_argument("--write-record", action="store_true", help="write the record under src/funsuite_bgc_np/resources/resistance/")
    common.add_argument("--threads", type=int, default=3)

    fetch = sub.add_parser("fetch", parents=[common], help=cmd_fetch.__doc__.splitlines()[0])
    fetch.add_argument("--accession", action="append")
    fetch.set_defaults(func=cmd_fetch)
    panel = sub.add_parser("panel", parents=[common], help=cmd_panel.__doc__.splitlines()[0])
    panel.set_defaults(func=cmd_panel)
    m6 = sub.add_parser("m6", parents=[common], help=cmd_m6.__doc__.splitlines()[0])
    m6.add_argument("--genome", action="append", help="restrict to this panel accession (repeatable); default every annotated genome of role m6")
    m6.set_defaults(func=cmd_m6)
    for name, func in (("m1", cmd_m1), ("m2", cmd_m2), ("m3", cmd_m3), ("m4", cmd_m4), ("m5", cmd_m5)):
        p = sub.add_parser(name, parents=[common], help=func.__doc__.splitlines()[0])
        p.set_defaults(func=func)
    survey = sub.add_parser("survey", parents=[common], help=cmd_survey.__doc__.splitlines()[0])
    survey.add_argument("--json", type=Path, help="write the survey (the table and one row per gene) to this file; never under the package's resources or the work directory")
    survey.add_argument("--refhits-dir", type=Path, help="the installed refhits databases (default: the package's asset root, $FUNSUITE_REFHITS_DIR else third_party/refhits)")
    survey.add_argument("--phibase-dir", type=Path, help="the installed PHI-base database (default: $FUNSUITE_PHIBASE_DIR else third_party/phibase)")
    survey.add_argument("--tcdb-dir", type=Path, help="the installed TCDB database (default: $FUNSUITE_TCDB_DIR else third_party/tcdb)")
    survey.add_argument("--external", action="append", metavar="NAME=FASTA", help="a protein FASTA from outside the installation (a resistance database), searched for homologues only; repeatable")
    survey.add_argument("--scratch", type=Path, help="where the searches' files go (a temporary directory by default, removed at the end; never inside the work directory)")
    survey.set_defaults(func=cmd_survey)
    variants = sub.add_parser("variants", parents=[common], help=cmd_variants.__doc__.splitlines()[0])
    variants.add_argument("--survey", required=True, type=Path, help="the survey's --json (the verdicts the variants are crossed with)")
    variants.add_argument("--roles", type=Path, help="the roles of an annotated subset of the clusters, from `roles --json` (Tier B); without it only the variants the kept trees decide are counted")
    variants.add_argument("--json", type=Path, help="write the tables and one row per candidate to this file; never under the package's resources or the work directory")
    variants.set_defaults(func=cmd_variants)
    reduce = sub.add_parser("reduce", parents=[common], help=cmd_reduce.__doc__.splitlines()[0])
    reduce.add_argument("--out", required=True, type=Path, help="a new directory for the cut-down copy (one folder per assembly, each a BGC Annotate input); never inside the work directory")
    reduce.add_argument("--cluster", action="append", metavar="ASSEMBLY=BGC[,BGC...]", help="the BGCs of an assembly to keep (repeatable); default: the clusters of KNOWN_CLUSTERS")
    reduce.add_argument("--all-bgcs", action="store_true", help="keep every BGC of every kept run (the copy of the whole panel: what annotating every BGC gene would take)")
    reduce.set_defaults(func=cmd_reduce)
    roles = sub.add_parser("roles", help=cmd_roles.__doc__.splitlines()[0])
    roles.add_argument("--reduced", required=True, type=Path, help="the folder `reduce --out` made, after `funsuite bgc-annotate` ran on each assembly folder in it")
    roles.add_argument("--interproscan-from", type=Path, help="a folder of annotated trees (<assembly>/...) of the same proteins where InterProScan ran: its rows and those of the annotators that read them join the matching tree here")
    roles.add_argument("--json", type=Path, help="write the roles (one row per gene) to this file; never under the package's resources or the annotated trees")
    roles.set_defaults(func=cmd_roles)

    args = parser.parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    os.environ.setdefault("PYTHONHASHSEED", "0")
    started = time.monotonic()
    code = main()
    say(f"finished in {time.monotonic() - started:.1f} s")
    sys.exit(code)
