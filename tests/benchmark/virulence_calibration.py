#!/usr/bin/env python
"""Calibrate the virulence submodule (T688, board decision 79; the T282 pattern). A maintainer script, never run by a pipeline.

Five measurements, one command each; every command writes (with ``--write-record``) the record the package reads and the tests check, under
``src/funsuite_bgc_np/resources/virulence/``. The rules, the statistics and the layout are ``bgc_annotate/virulence_calibration.py``; this script is the
input and output. ``docs/benchmarks/virulence_calibration.md`` is the report; ``docs/bgc_annotate.md`` §32.14 the specification.

    PYTHONPATH=<worktree>/src FUNSUITE_MIBIG_BLAST_ENV=~/miniforge3/envs/funsuite-mibig-blast \\
        FUNSUITE_TAXDUMP_DIR=<main checkout>/third_party/taxdump python tests/benchmark/virulence_calibration.py m1 \\
        --phibase-root <FUNSUITE_PHIBASE_DIR> --work <dir> [--write-record]

**m1, the PHI-base transfer floors** (no genome). The gold set is PHI-base's own Pezizomycotina proteins: a query on a host track (plant, animal) is
``positive`` when one of its interactions on that host kingdom shows a virulence phenotype and ``negative`` when they are all ``unaffected pathogenicity``
(a mutant that was tested and found not to matter). Each query is searched with the annotator's own DIAMOND options (``TOOL_DEFAULTS["phibase"]``, but
``--max-target-seqs 50``) against that track's partition, with the hold-out of spec §5 rule 5: every target that is the query itself or aligns to it at
>= 95 % identity is dropped, and the first 25 left are its hits (the >= 95 % hits to ANOTHER record are measured apart, as the ``near_identical`` relation).
Each hit's interactions on the track's host kingdom are the claims it carries, in a stratum of (track, phenotype class, relation of its pathogen to the query's:
same genus, another genus of Pezizomycotina, outside Pezizomycotina, near-identical); a query is *called* in a stratum at an identity floor when a hit of the
stratum reaches it, and the call is right when the query has the stratum's target label. The rule (``virulence_calibration.evaluate_stratum``) picks for every
stratum the E3 floor (and the E2 floor, which may not be looser) that calls the most queries correctly while the lower end of the precision's Wilson 95 %
interval stays at the level's target (E3 0.75, E2 0.85) and above the prevalence of the track, confirmed by a cluster bootstrap; a stratum no floor satisfies
has none (``null``: the level is never reached there). Coverage and bit score are measured (``tightening_at_e3``), not searched.

**m2, EffectorP 3.0 on held-out proteins** (no genome). Positives: Pezizomycotina proteins with an ``effector (plant avirulence determinant)`` interaction on a
plant host. Negatives: Pezizomycotina proteins whose plant-host interactions are all ``unaffected pathogenicity`` (those within 95 % identity of a positive are
dropped). EffectorP 3.0 is run as the annotator runs it (``effectorp.run_effectorp``, default mode, one process per chunk); the score is what it printed
(``effector_score``). Training overlap is declared per protein against EffectorP 3.0's own training and validation sets (``JanaSperschneider/EffectorP-3.0-Data``
at a pinned commit, plus the negative training sets shipped with the tool) by DIAMOND: ``identical_or_near`` (>= 95 % identity, >= 90 % coverage),
``homologous`` (>= 40 % identity, >= 60 % coverage) or ``none``. Reported: MCC, PR-AUC (average precision) and precision at fixed recall, never accuracy,
for all proteins, the held-out stratum (not identical or near), the unseen stratum, EffectorP's own validation proteins and, where UniProt records a
signal peptide, the secreted ones. The rule (``choose_classifier``) maps the held-out stratum to a level for ``classifier_calibration``.

**m3, FunVFPred on *A. fumigatus*** (run 2026-11-07). The gold set is PHI-base's *A. fumigatus* proteins with a mammalian-host phenotype (positive: a virulence phenotype; negative: all
tested negatives), built here (``--list-gold`` writes them as FASTA for ``funsuite funvfpred``). The scores, the per-protein training overlap with FunVFPred's 1,232 *Candida* proteins and
the run record are ``funsuite funvfpred --training-overlap all``'s own files. Reported: MCC, PR-AUC, ROC-AUC and the precision at fixed recall, never accuracy, for all proteins and by overlap
stratum; the rule of m2 (``choose_classifier``, cap E5) is applied to the proteins that are not identical or near to a training protein. **m4, the secretome recall penalty** and **m5, the false-positive load**
read the BGC Annotate tree of each benchmark genome annotated over every gene (``funsuite consolidate --every-gene``; ``docs/benchmarks/calibration_campaign.md`` section 2 makes them), through ``ResultsLayout``
and from the three files a user copies back, several trees in one command: each genome, then the pool by host context. The commands are in the docstring of each ``cmd_`` function.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

REPO_RESOURCES = Path(__file__).resolve().parents[2] / "src" / "funsuite_bgc_np" / "resources" / "virulence"
SCRIPT = "tests/benchmark/virulence_calibration.py"
#: EffectorP 3.0's training and test data (``JanaSperschneider/EffectorP-3.0-Data``, no licence stated: read here, never redistributed or committed).
EP3_DATA_REPO = "JanaSperschneider/EffectorP-3.0-Data"
EP3_DATA_COMMIT = "236d5db97f2e20cf59d77be4e5e3361a22a6ae3d"
EP3_TRAINING_FILES = (
    "TrainingData/EffectorsApoplastic_noHomology.fasta",
    "TrainingData/EffectorsCytoplasmic_noHomology.fasta",
)
EP3_VALIDATION_FILES = ("TestData/Effectors_Validation.fasta",)
#: The overlap strata of a protein against EffectorP's training data.
OVERLAP_NEAR = (95.0, 0.90)  # identity %, coverage of the shorter protein
OVERLAP_HOMOLOG = (40.0, 0.60)
UNIPROT_BATCH = 80


# --------------------------------------------------------------------------- shared input


def say(message: str) -> None:
    print(message, flush=True)


def now() -> str:
    return date.today().isoformat()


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


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def dump_record(obj: Any, indent: int = 0, expand: int = 3) -> str:
    """Deterministic JSON: the top levels one entry a line, the rest compact (the grid of a stratum is one line)."""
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
    REPO_RESOURCES.mkdir(parents=True, exist_ok=True)
    path = REPO_RESOURCES / name
    path.write_text(dump_record(dict(record)) + "\n", encoding="utf-8")
    say(f"record written: {path} ({path.stat().st_size} bytes, sha256 {sha256_of(path)})")
    return path


class PhiBase:
    """The installed PHI-base asset (``funsuite setup --tools phibase``), read-only: references by accession, the sequences and the manifest."""

    def __init__(self, root: Path):
        from funsuite_bgc_np import phibase_db as pdb

        self.root = root
        self.pdb = pdb
        self.manifest = json.loads((root / pdb.MANIFEST_FILE).read_text(encoding="utf-8"))
        self.refs: dict[str, dict[str, Any]] = {}
        with (root / pdb.REFS_FILE).open(encoding="utf-8") as handle:
            for line in handle:
                accession, payload = line.rstrip("\n").split("\t", 1)
                self.refs[accession] = json.loads(payload)

    def partition_fasta(self, track: str) -> Path:
        return self.root / self.pdb.database_files(track)["faa"]

    def partition_dmnd(self, track: str) -> Path:
        return self.root / self.pdb.database_files(track)["dmnd"]

    def sequences(self, track: str) -> dict[str, str]:
        return read_fasta(self.partition_fasta(track))

    def provenance(self) -> dict[str, Any]:
        built = self.manifest["built_files"]
        return {
            "database": "PHI-base",
            "release": self.manifest.get("release"),
            "release_tag": self.manifest.get("release_tag"),
            "builder_version": self.manifest.get("builder_version"),
            "diamond_version_built_with": self.manifest.get("diamond_version"),
            "references_sha256": built[self.pdb.REFS_FILE]["sha256"],
            "partitions": {
                track: {"proteins": self.manifest["partitions"][track]["proteins"], "fasta_sha256": built[self.pdb.database_files(track)["faa"]]["sha256"]}
                for track in ("plant", "animal")
            },
            "counts": {
                key: self.manifest["counts"][key]
                for key in ("csv_interactions", "csv_uniprot_accessions", "fasta_accessions", "interactions_pathogen_Pezizomycotina", "pezizomycotina_uniprot_accessions")
                if key in self.manifest.get("counts", {})
            },
            # T700 (builder version 2): the proteins the asset read through NCBI Protein, which are in the partitions above (absent for a builder-1 asset)
            **(
                {
                    "ncbi_protein": {
                        key: self.manifest["fetch_ncbi_protein"][key]
                        for key in ("proteins_indexed", "records_indexed", "pezizomycotina_records_indexed", "accessions_asked")
                    }
                }
                if "fetch_ncbi_protein" in self.manifest
                else {}
            ),
        }


def diamond(binary: str, args: Sequence[str], *, quiet: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run([binary, *args], capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise SystemExit(f"DIAMOND failed ({' '.join(args[:3])}...): {result.stderr.strip()[-400:]}")
    return result


COLUMNS = "qseqid sseqid pident length qlen slen qstart qend sstart send evalue bitscore qcovhsp scovhsp".split()


def blastp(binary: str, db: Path, query: Path, out: Path, threads: int, options: Sequence[str]) -> list[dict[str, Any]]:
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        diamond(
            binary,
            ["blastp", "--db", str(db), "--query", str(query), "--out", str(out), "--outfmt", "6", *COLUMNS, *options, "--threads", str(threads), "--tmpdir", tmp, "--compress", "0", "--quiet"],
        )
    rows = []
    for line in out.read_text(encoding="utf-8").splitlines():
        parts = line.split("\t")
        row = dict(zip(COLUMNS, parts, strict=True))
        for key in ("pident", "evalue", "bitscore", "qcovhsp", "scovhsp"):
            row[key] = float(row[key])
        rows.append(row)
    return rows


def diamond_version(binary: str) -> str:
    return diamond(binary, ["version"]).stdout.strip()


# --------------------------------------------------------------------------- measurement 1


class Context:
    """What measurements 1 and 1b share: the PHI-base asset, DIAMOND, the taxonomy and the annotator's own search options."""

    def __init__(self, args: argparse.Namespace):
        from funsuite_bgc_np import phibase_db as pdb
        from funsuite_bgc_np import refhits_db as refdb
        from funsuite_bgc_np.defaults import TOOL_DEFAULTS
        from funsuite_bgc_np.taxonomy import Taxonomy

        say(f"funsuite_bgc_np from {Path(sys.modules['funsuite_bgc_np'].__file__).resolve()}")
        args.work.mkdir(parents=True, exist_ok=True)
        self.args = args
        self.phi = PhiBase(args.phibase_root)
        self.binary = pdb.diamond_binary()
        self.version = diamond_version(self.binary)
        self.taxonomy = Taxonomy.open_installed()
        self.genus_cache: dict[Any, Any] = {}
        section = TOOL_DEFAULTS["phibase"]
        self.options = [
            f"--{section['sensitivity']}",
            "--evalue", format(float(section["evalue"]), "g"),
            "--max-target-seqs", str(args.search_targets),
            "--max-hsps", str(int(section["max_hsps"])),
            "--query-cover", str(int(section["query_cover"])),
            "--subject-cover", str(int(section["subject_cover"])),
        ]  # fmt: skip
        self.keep = int(section["max_target_seqs"])
        self.leak = refdb.BENCHMARK_NEIGHBOUR_MIN_PIDENT

    def genus_of(self, taxid: Any) -> Any:
        if taxid in (None, ""):
            return None
        if taxid not in self.genus_cache:
            node = self.taxonomy.genus(taxid)
            self.genus_cache[taxid] = None if node is None else node.taxid
        return self.genus_cache[taxid]


def taxid_of(interaction: Mapping[str, Any]) -> Any:
    current = interaction.get("pathogen_taxid_current")
    return current if current not in (None, "") else interaction.get("pathogen_taxid")


def claims_of(ref: Mapping[str, Any], track: str) -> list[tuple[str, Mapping[str, Any]]]:
    """The (class, interaction) claims of a PHI-base reference on a host track: the interactions of that kingdom that make a virulence-relevant claim."""
    from funsuite_bgc_np.bgc_annotate import virulence_calibration as cal

    out = []
    for interaction in ref["interactions"]:
        if interaction.get("host_kingdom") != track:
            continue
        klass = cal.claim_class(interaction.get("phenotype"))
        if klass is not None:
            out.append((klass, interaction))
    return out


def gold_track(ctx: Context, track: str) -> dict[str, Any]:
    """Measurement 1's gold set of one host track, searched with the hold-out of spec §5 rule 5: the queries, their labels and clusters, and the strata (``(class, relation)`` -> ``Stratum``,
    target = the stratum's label) of their hits. Shared by m1 and m1b so that both read the same hits."""
    from funsuite_bgc_np.bgc_annotate import virulence_calibration as cal

    phi, leak, keep = ctx.phi, ctx.leak, ctx.keep
    sequences = phi.sequences(track)
    queries: dict[str, dict[str, Any]] = {}
    for accession in sequences:
        ref = phi.refs[accession]
        label = cal.gold_label(ref["interactions"], track)
        if label["label"] is None:
            continue
        genera = {ctx.genus_of(taxid_of(i)) for i in ref["interactions"] if i.get("pathogen_group") == cal.PEZIZOMYCOTINA}
        queries[accession] = {**label, "genera": genera - {None}}
    order = sorted(queries)
    index = {accession: i for i, accession in enumerate(order)}
    query_fasta = write_fasta({a: sequences[a] for a in order}, ctx.args.work / f"queries_{track}.faa")
    say(f"{track}: {len(order)} gold queries ({sum(q['label'] == 'positive' for q in queries.values())} positive)")
    hits = blastp(ctx.binary, phi.partition_dmnd(track), query_fasta, ctx.args.work / f"hits_{track}.tsv", ctx.args.threads, ctx.options)
    by_query: dict[str, list[dict[str, Any]]] = defaultdict(list)
    near_by_query: dict[str, list[dict[str, Any]]] = defaultdict(list)
    links: list[tuple[int, int]] = []
    dropped_self = dropped_near = 0
    for hit in hits:
        q, s = hit["qseqid"], hit["sseqid"]
        coverage = min(hit["qcovhsp"], hit["scovhsp"])
        if s in index and hit["pident"] >= cal.CLUSTER_IDENTITY and coverage >= cal.CLUSTER_COVERAGE and s != q:
            links.append((index[q], index[s]))
        if s == q:
            dropped_self += 1
            continue
        if hit["pident"] >= leak:
            dropped_near += 1  # out of the hold-out strata; measured apart as the near-identical stratum
            near_by_query[q].append(hit)
            continue
        if len(by_query[q]) < keep:
            by_query[q].append(hit)
    clusters = cal.cluster_labels(len(order), links)
    arrays: dict[tuple[str, str], dict[str, list[float]]] = defaultdict(lambda: {"query": [], "identity": [], "coverage": [], "bitscore": []})
    seen: set[tuple[str, str, str, str]] = set()
    for q, query_hits in [*by_query.items(), *near_by_query.items()]:
        for hit in query_hits:
            ref = phi.refs[hit["sseqid"]]
            near = hit["pident"] >= leak
            for klass, interaction in claims_of(ref, track):
                relation = "near_identical" if near else cal.relation_of(interaction.get("pathogen_group"), ctx.genus_of(taxid_of(interaction)), queries[q]["genera"])
                key = (q, hit["sseqid"], klass, relation)
                if key in seen:
                    continue
                seen.add(key)
                target = arrays[(klass, relation)]
                target["query"].append(index[q])
                target["identity"].append(hit["pident"] / 100.0)
                target["coverage"].append(min(hit["qcovhsp"], hit["scovhsp"]) / 100.0)
                target["bitscore"].append(hit["bitscore"])
    positive = np.array([queries[a]["label"] == "positive" for a in order])
    mammal = np.array([queries[a]["mammal"] for a in order])
    strata = {}
    for klass in cal.CLASSES:
        for relation in cal.RELATIONS:
            a = arrays.get((klass, relation)) or {"query": [], "identity": [], "coverage": [], "bitscore": []}
            strata[(klass, relation)] = cal.Stratum(
                track,
                klass,
                relation,
                np.array(a["query"], dtype=int),
                np.array(a["identity"], dtype=float),
                np.array(a["coverage"], dtype=float),
                np.array(a["bitscore"], dtype=float),
                ~positive if klass == "negative" else positive,
                clusters,
            )
    record = {
        "queries": len(order),
        "positive": int(positive.sum()),
        "negative": int((~positive).sum()),
        "strong_positive": int(sum(queries[a]["strong"] for a in order)),
        "mixed_labelled_positive": int(sum(queries[a]["mixed"] for a in order)),
        "mammalian_host": {
            "queries": int(mammal.sum()),
            "positive": int((mammal & positive).sum()),
            "negative": int((mammal & ~positive).sum()),
        },
        "prevalence_positive": round(float(positive.mean()), 4),
        "clusters": int(clusters.max()) + 1,
        "hits_searched": len(hits),
        "hits_dropped_self": dropped_self,
        "hits_at_or_above_hold_out_identity_measured_apart": dropped_near,
        "queries_with_a_remaining_hit": len(by_query),
    }
    say(f"{track}: {len(hits)} hits ({dropped_self} self, {dropped_near} >= {leak:g}% dropped), {int(clusters.max()) + 1} clusters, {len(by_query)} queries keep a hit")
    return {"order": order, "positive": positive, "mammal": mammal, "clusters": clusters, "strata": strata, "record": record}


def cmd_m1(args: argparse.Namespace) -> int:
    """``python tests/benchmark/virulence_calibration.py m1 --phibase-root R --work W [--write-record]`` (3 CPUs, about 2 minutes)."""
    from funsuite_bgc_np import __version__ as funsuite_version
    from funsuite_bgc_np.bgc_annotate import virulence_calibration as cal

    ctx = Context(args)
    phi, version, options, keep, leak, taxonomy = ctx.phi, ctx.version, ctx.options, ctx.keep, ctx.leak, ctx.taxonomy
    gold_record: dict[str, Any] = {}
    strata_data: dict[str, dict[str, Any]] = {}
    started = time.monotonic()
    for track in cal.TRACKS:
        gold = gold_track(ctx, track)
        gold_record[track] = gold["record"]
        for (klass, relation), stratum in gold["strata"].items():
            strata_data[cal.stratum_key(track, klass, relation)] = {"track": track, "class": klass, "relation": relation, "mammal": gold["mammal"], "stratum": stratum}

    # the rule over every stratum
    strata_out: list[dict[str, Any]] = []
    chosen: dict[str, Any] = {}
    for key, data in strata_data.items():
        stratum: cal.Stratum = data["stratum"]
        entry, decisions = cal.evaluate_stratum(stratum, resamples=args.resamples)
        mammalian = None
        if stratum.track == "animal" and decisions["e3"].floors is not None:
            called = stratum.called(decisions["e3"].floors)
            in_mammal = called & data["mammal"]
            mammalian = {"queries_called": int(in_mammal.sum()), "target_labelled": int((in_mammal & stratum.target).sum())}
        entry["mammalian_host_check"] = mammalian
        strata_out.append(entry)
        chosen.setdefault(stratum.track, {}).setdefault(stratum.klass, {})[stratum.relation] = {level: choice.record() for level, choice in decisions.items()}
        e3r, e2r = decisions["e3"].record(), decisions["e2"].record()
        say(f"{key:46s} prev {entry['prevalence']:.3f}  E3 {e3r['floors']} n={e3r['queries_called']} lb={e3r['bootstrap_lower']}  E2 {e2r['floors']}  [{e3r['reason'][:30]}] [{e2r['reason'][:30]}]")

    record = {
        "format": cal.RECORD_FORMAT,
        "method": cal.METHOD,
        "measurement": cal.M1,
        "title": "PHI-base transfer floors: identity, coverage and bit score at which a phi_hit earns E2 or E3, by host track, phenotype class and relation of the pathogens",
        "measured_on": now(),
        "script": SCRIPT,
        "funsuite_version": funsuite_version,
        "criterion": {
            "text": (
                "For every stratum (host track, phenotype class of the reference, relation of the reference's pathogen to the query's: same genus, another genus of "
                "Pezizomycotina, outside Pezizomycotina; plus the near-identical stratum, a hit at >= 95 % identity to ANOTHER record, which the hold-out removes from the "
                "first three) and level: among the identity floors of the grid (the coverage floor is the search's own 0.50 and there is no bit score floor, because a "
                "search of all three floors picks the point where noise passes the bar), those that call at least min_queries queries and whose precision (the share of "
                "the called queries that have the stratum's target label: a virulence phenotype for a strong or weak reference, a tested negative for a negative one) "
                "has a Wilson 95 % lower bound of at least max(target, prevalence of the track's gold set), take the one that calls the most queries correctly (the sets "
                "are nested, so the loosest floor that passes); it counts only if the cluster bootstrap (queries joined at >= 40 % identity and 60 % coverage) gives "
                "a lower bound that reaches the same bar, otherwise the next candidate is tried. E2's floors may not be looser than E3's; a tested negative has no E2. "
                "A stratum with no such point has floors null: the level is never reached there and the hit is E4. Coverage and bit score are measured, not "
                "searched: tightening_at_e3 keeps what either would add at the chosen identity."
            ),
            "e2_target": cal.target_e2(),
            "e3_target": cal.target_e3(),
            "min_queries": cal.MIN_QUERIES,
            "bar": "max(target, prevalence of the track's gold set) on the tracks prior_term_tracks lists, the target alone on the others",
            "prior_term_tracks": list(cal.prior_term_tracks()),
            "judgement_calls": "policies.P19.release_gate.judgement_calls (T716): the targets and the tracks the prior term binds on are data there, with their reasons",
            "bootstrap": {
                "resamples": args.resamples,
                "seed": cal.BOOTSTRAP_SEED,
                "cluster_identity_percent": cal.CLUSTER_IDENTITY,
                "cluster_coverage_percent": cal.CLUSTER_COVERAGE,
                "interval": "2.5th percentile",
                "candidates_tried_at_most": cal.MAX_CANDIDATES_TRIED,
            },
            "alternative_targets": list(cal.ALTERNATIVE_TARGETS),
        },
        "source": {
            "phibase": phi.provenance(),
            "diamond": {"version": version, "options": options, "kept_targets": keep, "hold_out": f"the query itself and every target at >= {leak:g} % identity are dropped before the first {keep} targets are kept (spec §5 rule 5)"},
            "taxonomy": taxonomy.provenance(),
            "queries": (
                "Pezizomycotina proteins of the track's partition with a virulence-relevant interaction on the track's host kingdom; references are every protein of the "
                "partition (also those of bacteria and oomycetes), as the annotator searches them"
            ),
            "limits": [
                "queries are Pezizomycotina only: for a query outside Pezizomycotina the strata are the nearest reading and are not measured",
                "a hit at >= 95 % identity to ANOTHER record is measured apart (the near_identical stratum: the replication of a phenotype between independent records of the same gene); a hit to the query's own record is not measurable, and a genome whose gene IS the reference gets the near_identical floors",
                "PHI-base is biased towards genes that were published with a phenotype: the prevalence of the positive class is high (see gold), and the bar includes it",
                "an unaffected-pathogenicity mutant is a tested negative for the conditions of one study; an effector deleted with no phenotype is a negative here",
            ],
        },
        "gold": {"tracks": gold_record},
        "grid": {
            "identity": list(cal.IDENTITY_GRID),
            "coverage": list(cal.COVERAGE_GRID),
            "bitscore": list(cal.BITSCORE_GRID),
            "order": "identity-major, then coverage, then bit score",
            "coverage_floor_note": "the smaller of the query and target coverages; the search keeps both >= 0.50",
        },
        "strata": strata_out,
        "chosen": chosen,
    }
    say(f"searched and measured in {time.monotonic() - started:.1f} s")
    problems = cal_problems_m1(record)
    if problems:
        say("PROBLEMS: " + "; ".join(problems))
        return 1
    if args.write_record:
        write_record(cal.RECORD_FILES[cal.M1], record)
    return 0


def cal_problems_m1(record: Mapping[str, Any]) -> list[str]:
    from funsuite_bgc_np.bgc_annotate import virulence_calibration as cal

    again = cal.rechoose_phibase(record)
    table = cal.floors_table_from_record(record)
    return [] if again == table else ["the rule does not reproduce the chosen floors from the record's own grid"]


# --------------------------------------------------------------------------- measurement 1b


PEZIZOMYCOTINA_TAXID = 147538


def realistic_negatives(ctx: Context, refhits: Path) -> dict[str, Any]:
    """The negatives of measurement 1b: reviewed Swiss-Prot Fungi proteins of Pezizomycotina (NCBI 147538) that are not PHI-base's. Leakage control, measurement 1's: a protein that is a PHI-base
    accession, or that DIAMOND aligns to ANY PHI-base protein (the whole set, both host tracks and the proteins of neither) at >= 95 % identity with the annotator's coverage floors, is that gene
    or a copy of it and is removed. The negatives are untested, not tested negatives: some are true virulence genes (the record says so). Clusters (>= 40 % identity and 60 % coverage, from a
    search of the negatives against themselves) are for the bootstrap."""
    from funsuite_bgc_np.bgc_annotate import virulence_calibration as cal

    manifest = json.loads((refhits / "manifest.json").read_text(encoding="utf-8"))
    database = manifest["databases"]["swissprot_fungi"]
    fasta = refhits / "swissprot_fungi.faa"
    fasta_sha = sha256_of(fasta)
    if fasta_sha != database["fasta_sha256"]:
        raise SystemExit(f"{fasta} is not the FASTA the refhits manifest records ({fasta_sha} against {database['fasta_sha256']}): run `funsuite setup --tools refhits`")
    taxonomy = ctx.taxonomy
    node = taxonomy.node(PEZIZOMYCOTINA_TAXID)
    if node is None or node.name != "Pezizomycotina":
        raise SystemExit("the installed NCBI Taxonomy does not name 147538 Pezizomycotina: not NCBI's")
    sequences = read_fasta(fasta)
    candidates: dict[str, dict[str, Any]] = {}
    entries = pezizomycotina = in_phibase = 0
    with (refhits / "swissprot_fungi.refs.tsv").open(encoding="utf-8") as handle:
        for line in handle:
            accession, payload = line.rstrip("\n").split("\t", 1)
            entries += 1
            data = json.loads(payload)
            lineage = taxonomy.lineage(data["taxon_id"]) if data.get("taxon_id") not in (None, "") else None
            if lineage is None or not any(n.taxid == PEZIZOMYCOTINA_TAXID for n in lineage.nodes):
                continue
            pezizomycotina += 1
            if accession in ctx.phi.refs:
                in_phibase += 1
                continue
            genus = lineage.genus
            species = lineage.species
            candidates[accession] = {"genus": None if genus is None else genus.taxid, "species": None if species is None else species.taxid}
    say(f"negatives: {entries} Swiss-Prot Fungi entries, {pezizomycotina} of Pezizomycotina, {in_phibase} are PHI-base accessions, {len(candidates)} candidates")
    candidate_fasta = write_fasta({a: sequences[a] for a in candidates}, ctx.args.work / "negative_candidates.faa")
    whole = blastp(ctx.binary, ctx.phi.partition_dmnd("all"), candidate_fasta, ctx.args.work / "hits_leakage.tsv", ctx.args.threads, ctx.options)
    copies = {h["qseqid"] for h in whole if h["pident"] >= ctx.leak}
    kept = sorted(a for a in candidates if a not in copies)
    say(f"negatives: {len(copies)} align to a PHI-base protein at >= {ctx.leak:g} % identity and are removed, {len(kept)} stay")
    fasta_path = write_fasta({a: sequences[a] for a in kept}, ctx.args.work / "negatives.faa")
    # clusters among the negatives, for the bootstrap
    index = {a: i for i, a in enumerate(kept)}
    db = ctx.args.work / "negatives"
    diamond(ctx.binary, ["makedb", "--in", str(fasta_path), "--db", str(db), "--threads", str(ctx.args.threads), "--quiet"])
    self_rows = blastp(ctx.binary, db.with_suffix(".dmnd"), fasta_path, ctx.args.work / "hits_negatives_self.tsv", ctx.args.threads, ctx.options)
    links = [
        (index[h["qseqid"]], index[h["sseqid"]])
        for h in self_rows
        if h["qseqid"] != h["sseqid"] and h["pident"] >= cal.CLUSTER_IDENTITY and min(h["qcovhsp"], h["scovhsp"]) >= cal.CLUSTER_COVERAGE
    ]
    clusters = cal.cluster_labels(len(kept), links)
    genera = {candidates[a]["genus"] for a in kept}
    record = {
        "database": "Swiss-Prot Fungi",
        "release": database["release"],
        "fasta_sha256": fasta_sha,
        "refs_sha256": database["refs_sha256"],
        "route": database.get("route"),
        "entries": entries,
        "pezizomycotina_entries": pezizomycotina,
        "removed_as_phibase_accessions": in_phibase,
        "candidates": len(candidates),
        "removed_as_phibase_copies": len(copies),
        "copy_rule": f"DIAMOND aligns the protein to any protein of the whole PHI-base set (both host tracks and the proteins of neither) at >= {ctx.leak:g} % identity with the annotator's coverage floors (--query-cover 50 --subject-cover 50)",
        "negatives": len(kept),
        "species": len({candidates[a]["species"] for a in kept}),
        "genera": len(genera - {None}),
        "genus_not_resolved": sum(1 for a in kept if candidates[a]["genus"] is None),
        "clusters": int(clusters.max()) + 1,
        "cluster_rule": f"connected components of the pairs aligned at >= {cal.CLUSTER_IDENTITY:g} % identity and {cal.CLUSTER_COVERAGE:g} % coverage in a search of the negatives against themselves",
    }
    say(f"negatives: {record['species']} species, {record['genera']} genera, {record['clusters']} clusters")
    return {"ids": kept, "info": candidates, "clusters": clusters, "fasta": fasta_path, "record": record}


def negative_strata(ctx: Context, negatives: Mapping[str, Any], track: str) -> dict[tuple[str, str], Any]:
    """The hits of the realistic negatives to a host track's partition as strata ``(class, relation)`` (``target`` all True: a negative is *called* when a hit of the stratum reaches the floor)."""
    from funsuite_bgc_np.bgc_annotate import virulence_calibration as cal

    ids, info = negatives["ids"], negatives["info"]
    index = {a: i for i, a in enumerate(ids)}
    hits = blastp(ctx.binary, ctx.phi.partition_dmnd(track), negatives["fasta"], ctx.args.work / f"hits_negatives_{track}.tsv", ctx.args.threads, ctx.options)
    by_query: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for hit in hits:
        if len(by_query[hit["qseqid"]]) < ctx.keep:
            by_query[hit["qseqid"]].append(hit)
    arrays: dict[tuple[str, str], dict[str, list[float]]] = defaultdict(lambda: {"query": [], "identity": [], "coverage": [], "bitscore": []})
    seen: set[tuple[str, str, str, str]] = set()
    for q, query_hits in by_query.items():
        genera = {info[q]["genus"]} - {None}
        for hit in query_hits:
            for klass, interaction in claims_of(ctx.phi.refs[hit["sseqid"]], track):
                relation = cal.relation_of(interaction.get("pathogen_group"), ctx.genus_of(taxid_of(interaction)), genera)
                key = (q, hit["sseqid"], klass, relation)
                if key in seen:
                    continue
                seen.add(key)
                target = arrays[(klass, relation)]
                target["query"].append(index[q])
                target["identity"].append(hit["pident"] / 100.0)
                target["coverage"].append(min(hit["qcovhsp"], hit["scovhsp"]) / 100.0)
                target["bitscore"].append(hit["bitscore"])
    say(f"{track}: {len(hits)} hits of the {len(ids)} realistic negatives, {len(by_query)} keep a hit")
    everyone = np.ones(len(ids), dtype=bool)
    strata = {}
    for klass in cal.CLASSES:
        for relation in cal.RELATIONS:
            a = arrays.get((klass, relation)) or {"query": [], "identity": [], "coverage": [], "bitscore": []}
            strata[(klass, relation)] = cal.Stratum(
                track,
                klass,
                relation,
                np.array(a["query"], dtype=int),
                np.array(a["identity"], dtype=float),
                np.array(a["coverage"], dtype=float),
                np.array(a["bitscore"], dtype=float),
                everyone,
                negatives["clusters"],
            )
    return strata


def cmd_m1b(args: argparse.Namespace) -> int:
    """``python tests/benchmark/virulence_calibration.py m1b --phibase-root R --refhits-dir H --work W [--write-record]`` (3 CPUs, about 3 minutes): measurement 1's strata against realistic negatives."""
    from funsuite_bgc_np import __version__ as funsuite_version
    from funsuite_bgc_np.bgc_annotate import virulence_calibration as cal

    ctx = Context(args)
    record1 = cal.load_record(cal.M1)
    if record1 is None:
        raise SystemExit("measurement 1 has no record: run `m1 --write-record` first (1b reads its floors and records its sha256)")
    if record1["criterion"].get("e3_target") != cal.target_e3() or record1["criterion"].get("e2_target") != cal.target_e2():
        raise SystemExit("measurement 1's record was measured at other targets than the judgement calls say: run `m1 --write-record` again")
    started = time.monotonic()
    rate = args.rate if args.rate is not None else cal.realistic_rate()
    negatives = realistic_negatives(ctx, args.refhits_dir)
    n_neg = len(negatives["ids"])
    gold_record: dict[str, Any] = {}
    strata_out: list[dict[str, Any]] = []
    chosen: dict[str, Any] = {}
    load: dict[str, Any] = {}
    for track in cal.TRACKS:
        gold = gold_track(ctx, track)
        negs = negative_strata(ctx, negatives, track)
        positive = gold["positive"]
        gold_record[track] = {
            "positives": int(positive.sum()),
            "tested_negatives": int((~positive).sum()),
            "prevalence_positive": round(float(positive.mean()), 4),
            "clusters": gold["record"]["clusters"],
            "realistic_negatives": n_neg,
        }
        for klass in cal.CLASSES:
            for relation in cal.RELATIONS:
                if klass in cal.REALISTIC_CLASSES and relation in cal.REALISTIC_RELATIONS:
                    stratum = gold["strata"][(klass, relation)]
                    tested = {"negatives": int((~positive).sum()), "called": [int((stratum.called(cal.Floors(i, 0.5, 0.0)) & ~stratum.target).sum()) for i in cal.REALISTIC_IDENTITIES]}
                    realistic = cal.RealisticStratum(track, klass, relation, stratum, negs[(klass, relation)])
                    entry, decisions = cal.evaluate_realistic_stratum(realistic, rate=rate, resamples=args.resamples, gold_prevalence=float(positive.mean()), tested_negatives=tested)
                    chosen.setdefault(track, {}).setdefault(klass, {})[relation] = {level: choice.record() for level, choice in decisions.items()}
                    e3r = decisions["e3"].record()
                    say(f"{track}/{klass}/{relation:24s} E3 {e3r['floors']} [{e3r['reason'][:60]}]")
                else:
                    why = (
                        "a protein outside PHI-base is untested, not a tested negative: the label belongs to PHI-base alone"
                        if klass == "negative"
                        else f"a protein at >= {cal.NEAR_IDENTICAL_MIN * 100:g} % identity to a PHI-base protein is that gene, and the leakage control removes it from the negatives"
                    )
                    entry = {"track": track, "class": klass, "relation": relation, "evaluated": False, "reason": why}
                    chosen.setdefault(track, {}).setdefault(klass, {})[relation] = {level: cal.not_evaluated_choice(why) for level in ("e2", "e3")}
                strata_out.append(entry)
        table = cal.floors_table_from_record(record1)[track]
        load[track] = {
            "floors": "measurement 1's floors (what the pipeline reads at this release)",
            "negatives": n_neg,
            "reach_e3_or_better": cal.reach_share(negs, table, "e3", n_neg),
            "reach_e2": cal.reach_share(negs, table, "e2", n_neg),
        }
        load[track]["share_e3_or_better"] = round(load[track]["reach_e3_or_better"] / n_neg, 4)
        load[track]["share_e2"] = round(load[track]["reach_e2"] / n_neg, 4)
        say(f"{track}: of the {n_neg} realistic negatives {load[track]['reach_e3_or_better']} reach E3 or better and {load[track]['reach_e2']} E2 under measurement 1's floors")
    record = {
        "format": cal.RECORD_FORMAT,
        "method": cal.METHOD,
        "measurement": cal.M1B,
        "title": "PHI-base strata against realistic negatives: measurement 1's positives, negatives drawn from Swiss-Prot Fungi outside PHI-base, at a stated positive rate",
        "measured_on": now(),
        "script": SCRIPT,
        "funsuite_version": funsuite_version,
        "criterion": {
            "text": (
                "Measurement 1's rule over measurement 1's positives (the track's gold queries with a virulence phenotype) and realistic negatives (reviewed Swiss-Prot Fungi proteins of "
                "Pezizomycotina that are not PHI-base's, PHI-base's proteins and their >= 95 % neighbours removed), the negatives weighted so that the positives are `rate` of the proteins "
                "(each negative stands for n_pos (1 - rate) / (n_neg rate) negatives). For each stratum of the strong and weak classes against the three relations that are not copies and "
                "each level: among the identity floors (coverage 0.50 and no bit score floor), those that call at least min_queries queries in the set so drawn and whose lower bound of the "
                "precision reaches max(target, rate) take the one that calls the most positives (the loosest); it counts only if the cluster bootstrap (the positives' clusters and the "
                "negatives' clusters drawn each with replacement) gives a lower bound that reaches the same bar, otherwise the next candidate is tried. The lower bound is the Wilson 95 % lower "
                "bound of the share of positives called and the Wilson 95 % upper bound of the share of negatives called, put in Bayes' formula at the rate (each a 97.5 % one-sided bound, so "
                "the combination holds at 95 % or more: conservative, never an estimate). E2's floors may not be looser than E3's. Nothing is fitted: this is an evaluation set, and 1b chooses "
                "only what the rule of measurement 1 chooses on it. The tested-negative classes and the near-identical relation are not evaluated (see strata)."
            ),
            "rate": rate,
            "e2_target": cal.target_e2(),
            "e3_target": cal.target_e3(),
            "min_queries": cal.MIN_QUERIES,
            "bar": "max(target, rate)",
            "rates_of_the_alternatives": [*cal.REALISTIC_RATES, cal.GOLD_RATE],
            "alternative_targets": list(cal.ALTERNATIVE_TARGETS),
            "decides": list(cal.realistic_decides()),
            "judgement_calls": "policies.P19.release_gate.judgement_calls (T716): the rate, the targets and the tracks 1b decides are data there, with their reasons",
            "bootstrap": {"resamples": args.resamples, "seed": cal.REALISTIC_BOOTSTRAP_SEED, "interval": "2.5th percentile", "candidates_tried_at_most": cal.MAX_CANDIDATES_TRIED},
        },
        "inputs": {"measurement_1": {"record": f"resources/virulence/{cal.RECORD_FILES[cal.M1]}", "sha256": cal.record_sha256(cal.M1)}},
        "source": {
            "phibase": ctx.phi.provenance(),
            "diamond": {
                "version": ctx.version,
                "options": ctx.options,
                "kept_targets": ctx.keep,
                "hold_out": f"the gold queries as in measurement 1; the negatives are not PHI-base proteins, and those that align to one at >= {ctx.leak:g} % identity were removed before the search",
            },
            "taxonomy": ctx.taxonomy.provenance(),
            "negatives": negatives["record"],
            "limits": [
                "the negatives are untested, not tested negatives: some are true virulence genes, and many are orthologues of PHI-base genes in fungi that are not pathogens, so the precision is a lower bound",
                "the rate is stated, not measured (judgement_calls.realistic_evaluation); the record reports the choice at other rates",
                "the negatives are reviewed Swiss-Prot Fungi proteins of Pezizomycotina: well-studied model organisms and pathogens, not a random sample of a genome",
                "the strata for another clade than Pezizomycotina are the nearest reading and are not measured",
            ],
        },
        "gold": {"tracks": gold_record},
        "strata": strata_out,
        "chosen": chosen,
        "false_positive_load": load,
    }
    record["if_both_must_clear"] = cal.floors_clearing_both(record1, record)
    say(f"searched and measured in {time.monotonic() - started:.1f} s")
    problems = cal_problems_m1b(record)
    if problems:
        say("PROBLEMS: " + "; ".join(problems))
        return 1
    if args.write_record:
        write_record(cal.RECORD_FILES[cal.M1B], record)
    return 0


def cal_problems_m1b(record: Mapping[str, Any]) -> list[str]:
    from funsuite_bgc_np.bgc_annotate import virulence_calibration as cal

    problems = []
    if cal.rechoose_realistic(record) != cal.realistic_floors_table(record):
        problems.append("the rule does not reproduce the chosen floors from the record's own axis")
    return problems


# --------------------------------------------------------------------------- measurement 2


def fetch_ep3_data(work: Path) -> dict[str, Path]:
    """The training and validation FASTA of EffectorP 3.0 from the data repository at the pinned commit (scratch only: the repository states no licence)."""
    out: dict[str, Path] = {}
    for name in (*EP3_TRAINING_FILES, *EP3_VALIDATION_FILES):
        target = work / "ep3data" / Path(name).name
        if not target.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            url = f"https://raw.githubusercontent.com/{EP3_DATA_REPO}/{EP3_DATA_COMMIT}/{name}"
            with urllib.request.urlopen(url, timeout=60) as response:  # noqa: S310 - a pinned https URL on a maintainer's machine
                target.write_bytes(response.read())
        out[name] = target
    return out


def uniprot_signal_peptides(accessions: Sequence[str]) -> dict[str, bool]:
    """UniProt's ``Signal peptide`` feature for each accession it still knows (``True``: it records one). An accession UniProt no longer lists is absent."""
    found: dict[str, bool] = {}
    for start in range(0, len(accessions), UNIPROT_BATCH):
        batch = accessions[start : start + UNIPROT_BATCH]
        query = " OR ".join(f"accession:{a}" for a in batch)
        url = "https://rest.uniprot.org/uniprotkb/search?" + urllib.parse.urlencode({"query": query, "fields": "accession,ft_signal", "format": "tsv", "size": 500})
        with urllib.request.urlopen(url, timeout=120) as response:  # noqa: S310
            text = response.read().decode("utf-8")
        for line in text.splitlines()[1:]:
            cells = line.split("\t")
            if cells and cells[0]:
                found[cells[0]] = len(cells) > 1 and bool(cells[1].strip())
    return found


def overlap_class(hit: Mapping[str, Any] | None) -> str:
    if hit is None:
        return "none"
    coverage = min(hit["qcovhsp"], hit["scovhsp"]) / 100.0
    if hit["pident"] >= OVERLAP_NEAR[0] and coverage >= OVERLAP_NEAR[1]:
        return "identical_or_near"
    if hit["pident"] >= OVERLAP_HOMOLOG[0] and coverage >= OVERLAP_HOMOLOG[1]:
        return "homologous"
    return "none"


def best_hits(binary: str, subject: Mapping[str, str], queries: Mapping[str, str], work: Path, name: str, threads: int) -> dict[str, dict[str, Any]]:
    """The best DIAMOND hit (highest bit score) of each query against ``subject`` (a dict of sequences)."""
    faa = write_fasta(subject, work / f"{name}.faa")
    db = work / f"{name}.dmnd"
    diamond(binary, ["makedb", "--in", str(faa), "--db", str(db), "--quiet", "--threads", str(threads)])
    query = write_fasta(queries, work / f"{name}_queries.faa")
    rows = blastp(binary, db, query, work / f"{name}_hits.tsv", threads, ["--ultra-sensitive", "--evalue", "1e-3", "--max-target-seqs", "5", "--max-hsps", "1"])
    best: dict[str, dict[str, Any]] = {}
    for row in rows:
        if row["qseqid"] not in best or row["bitscore"] > best[row["qseqid"]]["bitscore"]:
            best[row["qseqid"]] = row
    return best


def cmd_m2(args: argparse.Namespace) -> int:
    """``FUNSUITE_EFFECTORP_ENV=<env> FUNSUITE_EFFECTORP_DIR=<files> python tests/benchmark/virulence_calibration.py m2 --phibase-root R --effectorp-repo E --work W
    [--write-record]``: EffectorP 3.0 on about 1,500 proteins (1 CPU a chunk, about 30 seconds a thousand proteins); ``--effectorp-repo`` is the
    ``EffectorP-3.0`` source tree (its ``TrainingData_*/NEGATIVE_TRAININGSET_*.fasta`` are the negative training sets)."""
    from funsuite_bgc_np import __version__ as funsuite_version
    from funsuite_bgc_np import effectorp as ep
    from funsuite_bgc_np import phibase_db as pdb
    from funsuite_bgc_np.bgc_annotate import virulence_calibration as cal
    from funsuite_bgc_np.reporting import TimeLimit

    say(f"funsuite_bgc_np from {Path(sys.modules['funsuite_bgc_np'].__file__).resolve()}")
    args.work.mkdir(parents=True, exist_ok=True)
    phi = PhiBase(args.phibase_root)
    binary = pdb.diamond_binary()
    sequences = phi.sequences("plant")

    positives: dict[str, str] = {}
    negatives: dict[str, str] = {}
    for accession, sequence in sequences.items():
        interactions = [
            i for i in phi.refs[accession]["interactions"] if i.get("host_kingdom") == "plant" and i.get("pathogen_group") == cal.PEZIZOMYCOTINA
        ]
        phenotypes = {i.get("phenotype") for i in interactions}
        if cal.EFFECTOR_PHENOTYPE in phenotypes:
            positives[accession] = sequence
        elif phenotypes and {cal.claim_class(p) for p in phenotypes} == {"negative"}:
            negatives[accession] = sequence
    say(f"gold: {len(positives)} effector positives, {len(negatives)} tested-negative candidates")

    # a negative that is a near copy of a positive is a label conflict
    conflicts = best_hits(binary, positives, negatives, args.work, "pos_vs_neg", args.threads)
    conflicted = {a for a, hit in conflicts.items() if hit["pident"] >= 95.0 and min(hit["qcovhsp"], hit["scovhsp"]) >= 90.0}
    for accession in conflicted:
        del negatives[accession]
    say(f"{len(conflicted)} negatives within 95% identity of a positive dropped; {len(negatives)} negatives left")

    proteins = {**positives, **negatives}
    labels = {a: a in positives for a in proteins}

    # EffectorP 3.0, as the annotator runs it (default mode), and in its fungal mode (-f) for the comparison T710 asks for
    names = sorted(proteins)

    def run_mode(fungal: bool) -> tuple[dict[str, float], dict[str, str], float, list[str] | None]:
        scores_: dict[str, float] = {}
        calls_: dict[str, str] = {}
        seconds_ = 0.0
        command_ = None
        for start in range(0, len(names), args.chunk):
            chunk = [(a, proteins[a]) for a in names[start : start + args.chunk]]
            folder = args.work / f"effectorp{'_fungal' if fungal else ''}_{start // args.chunk:03d}"
            run = ep.run_effectorp(chunk, folder, TimeLimit.start("effectorp", args.timeout_min), fungal_mode=fungal)
            seconds_ += run.seconds
            command_ = command_ or [str(c) for c in run.command]
            for call in run.calls:
                score = cal.effector_score(call.cytoplasmic, call.apoplastic, call.non_effector)
                if score is None:
                    raise SystemExit(f"EffectorP printed no probability for {call.identifier}")
                scores_[call.identifier] = score
                calls_[call.identifier] = call.prediction
            say(f"EffectorP{' -f' if fungal else ''} chunk {start // args.chunk}: {len(chunk)} proteins in {run.seconds:.1f} s")
        return scores_, calls_, seconds_, command_

    scores, calls, seconds, _command = run_mode(False)
    fungal_scores, _fungal_calls, fungal_seconds, _fungal_command = run_mode(True)

    # training overlap, declared per protein
    ep_repo: Path = args.effectorp_repo
    data = fetch_ep3_data(args.work)
    training_positive = {}
    for name in EP3_TRAINING_FILES:
        training_positive.update({f"{Path(name).stem}:{k}": v for k, v in read_fasta(data[name]).items()})
    training_negative: dict[str, str] = {}
    for fasta in sorted(ep_repo.glob("TrainingData_*/NEGATIVE_TRAININGSET_*.fasta")):
        for k, v in read_fasta(fasta).items():
            training_negative[f"{fasta.parent.name}/{fasta.stem}:{k}"] = v
    # identical sequences are one: keep one entry per distinct sequence
    distinct_negative = {}
    for k, v in training_negative.items():
        distinct_negative.setdefault(v, k)
    training_negative = {k: v for v, k in distinct_negative.items()}
    validation = {}
    for name in EP3_VALIDATION_FILES:
        validation.update({f"{Path(name).stem}:{k}": v for k, v in read_fasta(data[name]).items()})
    say(f"EffectorP 3.0 data: {len(training_positive)} training effectors, {len(training_negative)} distinct negative training proteins, {len(validation)} validation effectors")
    ov_pos = best_hits(binary, training_positive, proteins, args.work, "train_pos", args.threads)
    ov_neg = best_hits(binary, training_negative, proteins, args.work, "train_neg", args.threads)
    ov_val = best_hits(binary, validation, proteins, args.work, "validation", args.threads)

    secreted: dict[str, bool] = {}
    secretion_note = "UniProt signal-peptide feature (rest.uniprot.org, fields ft_signal) read on " + now()
    try:
        secreted = uniprot_signal_peptides(names)
    except Exception as exc:  # network is the maintainer's; recorded, never hidden
        secretion_note = f"not available: {exc}"
    say(f"UniProt signal peptide: {sum(secreted.values())} of {len(secreted)} known accessions record one")

    table = []
    for accession in names:
        stratum = overlap_class(ov_pos.get(accession))
        negative_stratum = overlap_class(ov_neg.get(accession))
        rank = {"identical_or_near": 2, "homologous": 1, "none": 0}
        worst = max((stratum, negative_stratum), key=lambda s: rank[s])
        table.append(
            {
                "accession": accession,
                "label": labels[accession],
                "score": scores[accession],
                "prediction": calls[accession],
                "overlap": worst,
                "overlap_with_training_effectors": stratum,
                "overlap_with_training_negatives": negative_stratum,
                "in_effectorp_validation_set": overlap_class(ov_val.get(accession)) == "identical_or_near",
                "signal_peptide_uniprot": secreted.get(accession),
            }
        )

    def evaluate(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        return cal.evaluate_scores({r["accession"]: r["score"] for r in rows}, {r["accession"]: r["label"] for r in rows}, threshold=0.5)

    strata = {
        "all": table,
        "held_out_not_identical_or_near": [r for r in table if r["overlap"] != "identical_or_near"],
        "unseen_no_homolog": [r for r in table if r["overlap"] == "none"],
        "identical_or_near_training": [r for r in table if r["overlap"] == "identical_or_near"],
        "effectorp_validation_set": [r for r in table if r["in_effectorp_validation_set"]],
        "secreted_uniprot_signal_peptide": [r for r in table if r["signal_peptide_uniprot"] is True],
        "held_out_and_secreted": [r for r in table if r["overlap"] != "identical_or_near" and r["signal_peptide_uniprot"] is True],
        "not_secreted_uniprot_signal_peptide": [r for r in table if r["signal_peptide_uniprot"] is False],
    }
    evaluation = {name: evaluate(rows) for name, rows in strata.items()}
    held = strata["held_out_not_identical_or_near"]
    choice = cal.choose_classifier([r["score"] for r in held], [r["label"] for r in held], cap="E4")
    # the same proteins and strata under -f (the cytoplasmic ensemble trained on fungal effectors only): which mode the plant track keeps
    fungal_rows = [{**r, "score": fungal_scores[r["accession"]]} for r in table]
    fungal_by_stratum = {name: [{**r, "score": fungal_scores[r["accession"]]} for r in rows] for name, rows in strata.items()}
    fungal_evaluation = {name: evaluate(rows) for name, rows in fungal_by_stratum.items() if name in ("all", "held_out_not_identical_or_near", "unseen_no_homolog", "identical_or_near_training", "held_out_and_secreted")}
    fungal_held = fungal_by_stratum["held_out_not_identical_or_near"]
    fungal_choice = cal.choose_classifier([r["score"] for r in fungal_held], [r["label"] for r in fungal_held], cap="E4")
    assert len(fungal_rows) == len(table)
    held_secreted = strata["held_out_and_secreted"]
    choice_secreted = cal.choose_classifier([r["score"] for r in held_secreted], [r["label"] for r in held_secreted], cap="E4")
    for name, result in evaluation.items():
        point = result.get("at_tool_threshold") or {}
        say(
            f"{name:36s} n={result['proteins']:5d} pos={result['positives']:4d} PR-AUC={result['pr_auc_average_precision']} (baseline {result['pr_auc_baseline']}) "
            f"MCC@0.5={point.get('mcc')} precision@0.5={point.get('precision')} recall@0.5={point.get('recall')}"
        )
    say(f"EffectorP ran for {seconds:.1f} s in total (-f: {fungal_seconds:.1f} s)")
    for name, result in fungal_evaluation.items():
        point = result.get("at_tool_threshold") or {}
        say(f"  -f {name:34s} n={result['proteins']:5d} pos={result['positives']:4d} PR-AUC={result['pr_auc_average_precision']} MCC@0.5={point.get('mcc')} precision@0.5={point.get('precision')} recall@0.5={point.get('recall')}")
    say(f"rule on -f: {fungal_choice.record()}")
    say(f"rule: {choice.record()}")
    say(f"rule on the secreted held-out stratum (information only): {choice_secreted.record()}")

    record = {
        "format": cal.RECORD_FORMAT,
        "method": cal.METHOD,
        "measurement": cal.M2,
        "title": "EffectorP 3.0 on held-out Pezizomycotina proteins: PHI-base effectors against tested negatives, with the training overlap declared per protein",
        "measured_on": now(),
        "script": SCRIPT,
        "funsuite_version": funsuite_version,
        "criterion": {
            "text": (
                "The classifier starts at its cap (E4). It rises to E3 from the lowest score at which, on the held-out stratum (proteins not identical or near to a "
                "training or negative-training protein of EffectorP 3.0), at least min_queries proteins are called and the lower end of the Wilson 95 % interval of "
                "the precision reaches max(e3_target, prevalence of the evaluation set); of the thresholds that pass, the one that calls the most true positives. "
                "Otherwise the cap stands. Reported, never used by the rule: MCC and precision at the tool's own threshold, PR-AUC, precision at fixed recall, and the "
                "precision projected to the prevalences listed (the evaluation set is far richer in positives than a proteome)."
            ),
            "e3_target": cal.target_e3(),
            "min_queries": cal.MIN_QUERIES,
            "cap": "E4",
            "raised_level": "E3",
            "projected_prevalences": list(cal.PROJECTED_PREVALENCES),
            "fixed_recalls": list(cal.FIXED_RECALLS),
            "tool_threshold": 0.5,
        },
        "source": {
            "effectorp": {
                "version": "3.0",
                "commit": ep.EFFECTORP_COMMIT,
                "mode": "default (not -f), as the effector_predict annotator runs it",
                "command": ["python", "EffectorP.py", "-i", "<proteins.faa>", "-o", "<table>"],  # the run's own command has the machine's paths
                "score": "max(P(cytoplasmic), P(apoplastic)) where EffectorP printed a class, else 1 - P(non-effector) (virulence_calibration.effector_score): nothing is computed that EffectorP did not print",
                "score_check": "verified on 250 of these proteins (176 of them under the call threshold) against EffectorP's own table printed at threshold 0.0 (a copy of EffectorP.py with EFFECTOR_THRESHOLD = 0.0, upstream's functions unchanged): the largest difference between the reconstructed and the printed score is 0.001, the rounding of its table",
            },
            "phibase": phi.provenance(),
            "training_data": {
                "positives": {"repo": EP3_DATA_REPO, "commit": EP3_DATA_COMMIT, "files": list(EP3_TRAINING_FILES), "sequences": len(training_positive), "note": "the repository states no licence: read in scratch, never redistributed"},
                "validation": {"files": list(EP3_VALIDATION_FILES), "sequences": len(validation)},
                "negatives": {"files": "TrainingData_*/NEGATIVE_TRAININGSET_*.fasta of the EffectorP-3.0 source tree", "distinct_sequences": len(training_negative)},
                "overlap_rule": {
                    "identical_or_near": f">= {OVERLAP_NEAR[0]:g} % identity and >= {OVERLAP_NEAR[1]:g} coverage",
                    "homologous": f">= {OVERLAP_HOMOLOG[0]:g} % identity and >= {OVERLAP_HOMOLOG[1]:g} coverage",
                    "diamond": "--ultra-sensitive --evalue 1e-3 --max-target-seqs 5 --max-hsps 1, best hit by bit score",
                },
                "species_held_out": "not established: the training headers do not record a species for every protein, so the overlap is declared by sequence, not by species",
            },
            "secretion": secretion_note,
            "limits": [
                "the negatives are tested mutants that showed no phenotype, not proven non-effectors: an effector with a redundant function is a negative here, which lowers the measured precision",
                "the negatives are not filtered to the secretome (EffectorP is meant for secretomes; the pipeline runs it on every protein), so the unfiltered regime is the one measured; the secreted stratum is reported apart",
                "PHI-base effectors are the same few hundred confirmed effectors EffectorP trained on: the identical_or_near stratum is inflated and is reported apart",
            ],
        },
        "gold": {
            "positives": len(positives),
            "negatives": len(negatives),
            "negatives_dropped_as_label_conflict": len(conflicted),
            "training_overlap_counts": {f"{k[0]}/{'positive' if k[1] else 'negative'}": v for k, v in sorted(Counter((r["overlap"], r["label"]) for r in table).items())},
            "signal_peptide_known": len(secreted),
        },
        "evaluation": evaluation,
        "classifier_choice": choice.record(),
        "classifier_choice_secreted_held_out_for_information": choice_secreted.record(),
        "fungal_mode": {
            "note": "EffectorP's -f: the cytoplasmic ensemble trained on fungal effectors only (T710 item 2). The annotator runs the default mode (TOOL_DEFAULTS['effectorp']['fungal_mode'] false); the rule applied to -f on the same proteins is below",
            "command": ["python", "EffectorP.py", "-i", "<proteins.faa>", "-o", "<table>", "-f"],
            "evaluation": fungal_evaluation,
            "classifier_choice": fungal_choice.record(),
        },
        "proteins": {
            "columns": ["accession", "label", "score", "prediction", "overlap", "overlap_with_training_effectors", "overlap_with_training_negatives", "in_effectorp_validation_set", "signal_peptide_uniprot"],
            "rows": [[r[c] for c in ("accession", "label", "score", "prediction", "overlap", "overlap_with_training_effectors", "overlap_with_training_negatives", "in_effectorp_validation_set", "signal_peptide_uniprot")] for r in table],
        },
    }
    if args.write_record:
        write_record(cal.RECORD_FILES[cal.M2], record)
    return 0


# --------------------------------------------------------------------------- measurement 3 to 5 (the harness)


def read_scores(path: Path) -> dict[str, float]:
    """A score table: ``accession<TAB>score`` per line (a header whose second cell is not a number is skipped)."""
    scores: dict[str, float] = {}
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.reader(handle, delimiter="\t"):
            if len(row) < 2:
                continue
            try:
                scores[row[0]] = float(row[1])
            except ValueError:
                continue
    return scores


def afumigatus_gold(phi: PhiBase, taxonomy: Any) -> tuple[dict[str, bool], dict[str, Any]]:
    """Measurement 3's gold set from PHI-base: *Aspergillus fumigatus* proteins (NCBI species 746128 and below) with a mammalian-host interaction: a positive when one shows
    a virulence phenotype, a tested negative when all are ``unaffected pathogenicity``."""
    from funsuite_bgc_np.bgc_annotate import virulence_calibration as cal

    species = 746128
    gold: dict[str, bool] = {}
    total_interactions = positive_interactions = 0
    for accession, ref in phi.refs.items():
        interactions = []
        for interaction in ref["interactions"]:
            taxid = interaction.get("pathogen_taxid_current") or interaction.get("pathogen_taxid")
            if taxid in (None, "") or interaction.get("host_class") != cal.MAMMAL_CLASS:
                continue
            lineage = taxonomy.lineage(taxid)
            if not _in_species(lineage, species):
                continue
            interactions.append(interaction)
        classes = [cal.claim_class(i.get("phenotype")) for i in interactions]
        classes = [c for c in classes if c is not None]
        if not classes:
            continue
        total_interactions += len(classes)
        positive_interactions += sum(c != "negative" for c in classes)
        gold[accession] = any(c != "negative" for c in classes)
    return gold, {
        "species_taxid": species,
        "proteins": len(gold),
        "positives": sum(gold.values()),
        "negatives": len(gold) - sum(gold.values()),
        "mammalian_host_interactions": total_interactions,
        "positive_interactions": positive_interactions,
    }


def _in_species(lineage: Any, species_taxid: int) -> bool:
    node = lineage.species
    return node is not None and node.taxid == species_taxid


#: The call the forest itself makes: ``Virulent`` when P(virulent) > P(non-virulent) (``funvfpred.parse_call``), i.e. strictly above 0.5. ``confusion`` calls ``score >= threshold`` with a tolerance of 1e-12, and a
#: 100-tree forest's probabilities are multiples of 0.01 (a tie, 0.50, is Non-Virulent), so the table is evaluated at 0.5 plus a millionth: the same call, as a number.
FUNVFPRED_CALL_THRESHOLD = 0.500001
FUNVFPRED_OVERLAP_COLUMNS = ("accession", "stratum", "identity_percent", "coverage_of_shorter", "training_protein", "training_label", "training_split")


def read_overlap_table(path: Path) -> dict[str, dict[str, Any]]:
    """``funsuite funvfpred --training-overlap``'s table: no header, ``accession<TAB>stratum`` first, then the best hit (identity, coverage, the training protein, its label and its part of the authors' split)."""
    table: dict[str, dict[str, Any]] = {}
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.reader(handle, delimiter="\t"):
            if len(row) < 2:
                continue
            cells = [*row, *([""] * (len(FUNVFPRED_OVERLAP_COLUMNS) - len(row)))]
            entry = dict(zip(FUNVFPRED_OVERLAP_COLUMNS, cells, strict=False))
            entry["identity_percent"] = float(entry["identity_percent"]) if entry["identity_percent"] != "" else None
            entry["coverage_of_shorter"] = float(entry["coverage_of_shorter"]) if entry["coverage_of_shorter"] != "" else None
            entry["training_label"] = int(entry["training_label"]) if entry["training_label"] != "" else None
            for key in ("training_protein", "training_split"):
                entry[key] = entry[key] or None
            table[row[0]] = entry
    return table


def funvfpred_run_source(path: Path) -> dict[str, Any]:
    """What the record keeps of ``funsuite funvfpred``'s own ``funvfpred.json``: the tool, the forest that answered (its sha256 and the authors' split it was fitted on), the options and the paper's own *A. fumigatus* result.
    The interpreter's path, the machine's, is left out."""
    run = json.loads(path.read_text(encoding="utf-8"))
    driver = {key: value for key, value in run["driver"].items() if key != "python"}
    return {
        "tool": run["tool"],
        "tool_version": run["tool_version"],
        "commit": run["commit"],
        "gui_commit": run["gui_commit"],
        "paper": run["paper"],
        "model": run["model"],
        "options": run["options"],
        "driver": driver,
        "wall_time_s": run["wall_time_s"],
        "training_clade": run["training_clade"],
        "trained_at_class_ratio": run["trained_at_class_ratio"],
        "paper_evaluation": run["paper_evaluation"],
        "run_record_sha256": sha256_of(path),
    }


def cmd_m3(args: argparse.Namespace) -> int:
    """``python tests/benchmark/virulence_calibration.py m3 --phibase-root R --scores funvfpred_scores.tsv --overlap funvfpred_training_overlap.tsv --run funvfpred.json [--write-record]``.

    ``--scores`` and ``--overlap`` are the tables ``funsuite funvfpred --fasta gold.faa --output D --training-overlap all`` writes (``--list-gold gold.faa`` writes the *A. fumigatus* proteins;
    the accession is the UniProt accession of a PHI-base protein), ``--run`` its ``funvfpred.json``. Without ``--scores`` only the gold set is built and counted. The evaluation is
    reported by training overlap (FunVFPred's authors' 1,232 *Candida* proteins) and the rule of measurement 2 (``choose_classifier``, cap E5) is applied to the proteins that are not identical or near to one."""
    from funsuite_bgc_np import __version__ as funsuite_version
    from funsuite_bgc_np.bgc_annotate import virulence_calibration as cal
    from funsuite_bgc_np.taxonomy import Taxonomy

    phi = PhiBase(args.phibase_root)
    taxonomy = Taxonomy.open_installed()
    gold, counts = afumigatus_gold(phi, taxonomy)
    say(f"gold: {counts}")
    if args.list_gold:
        sequences = phi.sequences("animal")
        args.list_gold.parent.mkdir(parents=True, exist_ok=True)
        write_fasta({a: sequences[a] for a in sorted(gold) if a in sequences}, args.list_gold)
        say(f"gold proteins written to {args.list_gold}")
    if not args.scores:
        return 0
    if args.write_record and not (args.overlap and args.run):
        raise SystemExit("--write-record needs --overlap (the training overlap is declared per protein) and --run (the funvfpred.json that names the forest)")
    scores = read_scores(args.scores)
    overlap = read_overlap_table(args.overlap) if args.overlap else {}
    shared = sorted(set(scores) & set(gold))
    if overlap:
        absent = [a for a in shared if a not in overlap]
        if absent:
            raise SystemExit(f"{len(absent)} scored gold protein(s) have no training-overlap entry ({absent[0]}...)")
    threshold = args.threshold if args.threshold is not None else FUNVFPRED_CALL_THRESHOLD
    table = [
        {
            "accession": a,
            "label": bool(gold[a]),
            "score": float(scores[a]),
            "prediction": "Virulent" if scores[a] > 0.5 + 1e-9 else "Non-Virulent",
            "overlap": overlap[a]["stratum"] if overlap else None,
            "identity_percent": overlap[a]["identity_percent"] if overlap else None,
            "coverage_of_shorter": overlap[a]["coverage_of_shorter"] if overlap else None,
            "training_protein": overlap[a]["training_protein"] if overlap else None,
            "training_label": overlap[a]["training_label"] if overlap else None,
            "training_split": overlap[a]["training_split"] if overlap else None,
        }
        for a in shared
    ]

    def evaluate(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        return cal.evaluate_scores({r["accession"]: r["score"] for r in rows}, {r["accession"]: r["label"] for r in rows}, threshold=threshold)

    if overlap:
        strata = {
            "all": table,
            "held_out_not_identical_or_near": [r for r in table if r["overlap"] != "identical_or_near"],
            "unseen_no_homolog": [r for r in table if r["overlap"] == "none"],
            "homologous_to_training": [r for r in table if r["overlap"] == "homologous"],
            "identical_or_near_training": [r for r in table if r["overlap"] == "identical_or_near"],
        }
    else:
        strata = {"all": table, "held_out_not_identical_or_near": table}
    evaluation = {name: evaluate(rows) for name, rows in strata.items()}
    auc = {name: (None if (value := cal.roc_auc([r["score"] for r in rows], [r["label"] for r in rows])) is None else round(value, 4)) for name, rows in strata.items()}
    held = strata["held_out_not_identical_or_near"]
    choice = cal.choose_classifier([r["score"] for r in held], [r["label"] for r in held], cap="E5")
    for name, result in evaluation.items():
        point = result.get("at_tool_threshold") or {}
        say(
            f"{name:32s} n={result['proteins']:4d} pos={result['positives']:4d} PR-AUC={result['pr_auc_average_precision']} (baseline {result['pr_auc_baseline']}) ROC-AUC={auc[name]} "
            f"MCC={point.get('mcc')} precision={point.get('precision')} recall={point.get('recall')} fpr={point.get('false_positive_rate')}"
        )
    say(f"rule: {choice.record()}")
    if not args.write_record:
        return 0
    run = funvfpred_run_source(args.run)
    record = {
        "format": cal.RECORD_FORMAT,
        "method": cal.METHOD,
        "measurement": cal.M3,
        "title": "FunVFPred on Aspergillus fumigatus: PHI-base proteins with a mammalian-host phenotype against tested negatives, with the training overlap declared per protein",
        "measured_on": now(),
        "script": SCRIPT,
        "funsuite_version": funsuite_version,
        "criterion": {
            "text": (
                "The classifier starts at its cap (E5). It rises to E3 from the lowest score at which, on the held-out stratum (proteins not identical or near to a protein of the authors' "
                "1,232-protein Candida set), at least min_queries proteins are called and the lower end of the Wilson 95 % interval of the precision reaches max(e3_target, prevalence "
                "of the evaluation set); of the thresholds that pass, the one that calls the most true positives. Otherwise the cap stands. Reported, never used by the rule: MCC and "
                "precision at the forest's own call, PR-AUC and ROC-AUC, precision at fixed recall, and the precision projected to the prevalences listed (the evaluation set is "
                "far richer in positives than a proteome)."
            ),
            "e3_target": cal.target_e3(),
            "min_queries": cal.MIN_QUERIES,
            "cap": "E5",
            "raised_level": "E3",
            "projected_prevalences": list(cal.PROJECTED_PREVALENCES),
            "fixed_recalls": list(cal.FIXED_RECALLS),
            "tool_threshold": 0.5,
            "call": "Virulent when P(virulent) > 0.5, strictly (the forest's own call: a tie of 50 trees in 100 is Non-Virulent), evaluated at 0.500001",
        },
        "source": {
            "funvfpred": run,
            "phibase": phi.provenance(),
            "scores": {"file": args.scores.name, "sha256": sha256_of(args.scores)},
            "overlap": {
                "file": args.overlap.name,
                "sha256": sha256_of(args.overlap),
                "scope": "all: the authors' 1,232 proteins (the 862 the forests were fitted on and the 370 they held out), the careful side for a calibration",
                "rule": {
                    "identical_or_near": f">= {OVERLAP_NEAR[0]:g} % identity and >= {OVERLAP_NEAR[1]:g} coverage of both proteins (the smaller of the two)",
                    "homologous": f">= {OVERLAP_HOMOLOG[0]:g} % identity and >= {OVERLAP_HOMOLOG[1]:g} coverage",
                    "diamond": "--ultra-sensitive --evalue 1e-3 --max-target-seqs 5 --max-hsps 1, best hit by bit score (funvfpred.training_overlap)",
                },
                "species_held_out": "not established: the training proteins are Candida (Saccharomycotina) and the query proteins Aspergillus, so the overlap is declared by sequence",
            },
            "limits": [
                "the negatives are tested mutants that showed no phenotype in a mammalian host, not proven non-virulence genes: a virulence factor with a redundant function is a negative here, which lowers the measured precision (the same limit as measurement 2)",
                "the gold set is 77 % positive, so a rule that always said positive scores 0.77: the bar includes it (max(0.75, prevalence)); the ROC-AUC does not depend on it",
                "the 206 proteins are one species and include paralogues, so the intervals are Wilson intervals on proteins, not on independent families (no cluster bootstrap, unlike measurement 1)",
                "the paper's own Aspergillus fumigatus evaluation (73 virulent and 73 non-virulent proteins, Table 5) is a different set and is not reproduced here; its numbers are in source.funvfpred.paper_evaluation",
                "the forest that scored is the one FunSuite retrains at setup (a run's own); the authors' unlicensed file was not scored",
                "the realistic-negative evaluation of measurement 1b was not run for this classifier: the cap stands on the gold set, and drawing the negatives from proteins outside PHI-base can only lower the precision",
            ],
        },
        "gold": {
            **counts,
            "definition": (
                "PHI-base 4.19 proteins of Aspergillus fumigatus (NCBI species 746128) with an interaction on a mammalian host (host class Mammalia): positive when one shows a virulence phenotype "
                "(loss of pathogenicity, reduced virulence, increased virulence), negative when all are unaffected pathogenicity; a protein with only a lethal or chemistry phenotype is not in the set"
            ),
            "unscored": len(set(gold) - set(scores)),
            "training_overlap_counts": {f"{k[0]}/{'positive' if k[1] else 'negative'}": v for k, v in sorted(Counter((r["overlap"], r["label"]) for r in table).items())},
        },
        "evaluation": evaluation,
        "roc_auc": auc,
        "classifier_choice": choice.record(),
        "proteins": {
            "columns": list(table[0]),
            "rows": [[r[c] for c in table[0]] for r in table],
        },
    }
    write_record(cal.RECORD_FILES[cal.M3], record)
    return 0


def read_table(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


#: What measurements 4 and 5 read of a BGC Annotate tree (the three files a user copies back from the host, in the folder layout of the tree they came from): the gene table, PHI-base's
#: evidence table and the report (the scope, the host context and the tool runs). ``ResultsLayout`` finds each in either layout of results.
TREE_FILES = ("fungi_bgc_annotated_genes.tsv", "phibase.tsv", "bgc_annotate.json")
#: The tools whose runs make a secretion class reachable: SignalP 6 (the signal peptide), DeepLoc 2.1 (the GPI-anchor proxy that the class ``classical`` needs) and a transmembrane
#: source, DeepTMHMM2 or Phobius (a protein is ``classical`` only when its topology was assessed: without one it is ``topology_not_assessed``).
SECRETION_TOOLS = ("SignalP", "DeepLoc")
TOPOLOGY_TOOLS = ("DeepTMHMM2", "Phobius")


@dataclass
class TreeReading:
    """One BGC Annotate tree as measurements 4 and 5 read it."""

    name: str
    host_context: str
    scope: dict[str, Any]
    genes: list[dict[str, str]]
    phibase: list[dict[str, str]]
    localization: dict[str, str]
    files: dict[str, str]
    code: dict[str, Any]

    @property
    def genome_length_bp(self) -> int | None:
        """The genome's length in bp as the consolidated report recorded it (``metadata.scope.every_gene.length_bp``), or ``None`` for a tree that records none."""
        record = self.scope.get("every_gene")
        return int(record["length_bp"]) if isinstance(record, dict) and record.get("length_bp") else None


def read_tree(tree: Path) -> TreeReading:
    """Read the gene table, PHI-base's evidence table and the report of ``tree`` through ``ResultsLayout`` (layout 1 or 2; a folder holding only these three files at their places is a tree).

    Refused, naming the file and what to run: a file that is missing, and a tree whose scope is the genes of the BGCs alone (``metadata.scope`` says no gene outside the BGCs was annotated:
    on such a tree a count per megabase would divide a few secondary-metabolism genes by the genome's length)."""
    from funsuite_bgc_np.bgc_annotate.virulence_calibration import CalibrationError
    from funsuite_bgc_np.results_layout import ResultsLayout
    from funsuite_bgc_np.step_reports import BGC_ANNOTATE_EXPORTS_DIR, BGC_ANNOTATE_REPORT, bgc_annotate_evidence_table

    layout = ResultsLayout(tree)
    paths = {
        "genes_table": layout.locate(BGC_ANNOTATE_EXPORTS_DIR / TREE_FILES[0]),
        "phibase_table": layout.locate(bgc_annotate_evidence_table("phibase")),
        "report": layout.locate(BGC_ANNOTATE_REPORT),
    }
    for label, path in paths.items():
        if not path.is_file():
            raise CalibrationError(
                f"{tree}: no {path.name} at {path.relative_to(tree) if path.is_relative_to(tree) else path} ({label.replace('_', ' ')}): copy the three files of the tree back from the host "
                f"({', '.join(TREE_FILES)}), each at its place in the tree"
            )
    report = json.loads(paths["report"].read_text(encoding="utf-8"))
    metadata = report.get("metadata") or {}
    scope = dict(metadata.get("scope") or {})
    if not isinstance(scope.get("genes_outside_bgcs"), int):
        raise CalibrationError(
            f"{tree}: BGC Annotate annotated the genes of the BGCs alone (metadata.scope records no genes outside them), so a PHI-base reference protein or a candidate per megabase of "
            "the genome cannot be counted on it: annotate every gene (funsuite consolidate --every-gene, then funsuite bgc-annotate; the campaign runner's --genome-wide does both)"
        )
    runs = {run["tool"]: run["status"] for run in report.get("tool_runs") or [] if run.get("annotator") == "localization"}
    return TreeReading(
        name=str(report.get("sample_id") or tree.name),
        host_context=str(metadata.get("host_context") or "not_recorded"),
        scope=scope,
        genes=read_table(paths["genes_table"]),
        phibase=read_table(paths["phibase_table"]),
        localization=runs,
        files={f"{label}_sha256": sha256_of(path) for label, path in paths.items()},
        code={key: metadata.get(key) for key in ("funsuite_commit", "funsuite_dirty")},
    )


def require_secretion_inputs(reading: TreeReading) -> None:
    """Measurement 4 counts the PHI-base reference proteins whose secretion class is not ``classical``: a tree where no gene could be ``classical`` would count every secreted protein as
    failing the gate, so it is refused (naming the tool that did not run) instead of giving a number that means nothing."""
    from funsuite_bgc_np.bgc_annotate.virulence_calibration import CalibrationError

    missing = [tool for tool in SECRETION_TOOLS if reading.localization.get(tool) != "done"]
    if not any(reading.localization.get(tool) == "done" for tool in TOPOLOGY_TOOLS):
        missing.append(" or ".join(TOPOLOGY_TOOLS))
    if missing:
        raise CalibrationError(
            f"{reading.name}: no gene of this tree could have the secretion class classical: {'; '.join(missing)} did not run in its localization annotator "
            f"(runs: {json.dumps(reading.localization, sort_keys=True)}). Install it (`funsuite setup`; SignalP 6 and DeepLoc 2.1 are the licensed copies of the host; DeepTMHMM2 is part of the "
            "InterProScan run unless --no-deeptmhmm2 was given, Phobius the licensed alternative) and annotate again"
        )
    if not any(row.get("secretion_class") == "classical" for row in reading.genes):
        raise CalibrationError(f"{reading.name}: not one gene of the tree has the secretion class classical, so the gate was never passable on it: the penalty would be 100 %")


def reference_rows(reading: TreeReading, min_identity: float, min_coverage: float) -> list[dict[str, Any]]:
    """The PHI-base reference proteins a genome holds, one row each: a gene with a ``phi_hit`` row of a virulence phenotype (positive polarity) at ``min_identity`` and ``min_coverage`` (the
    smaller of the two coverages) or more is the reference or a copy of it. ``effector`` is true when one of those rows is a claim of PHI-base's ``effector (plant avirulence determinant)``."""
    from funsuite_bgc_np.bgc_annotate import virulence_calibration as cal

    genes = {row["locus_tag"]: row for row in reading.genes}
    found: dict[str, dict[str, Any]] = {}
    for row in reading.phibase:
        if row["feature_type"] != "phi_hit" or not row["identity"] or not row["locus_tag"]:
            continue
        qualifiers = json.loads(row["qualifiers"] or "{}")
        if qualifiers.get("polarity") != "positive":
            continue
        if float(row["identity"]) >= min_identity and min(float(row["q_coverage"] or 0), float(row["t_coverage"] or 0)) >= min_coverage:
            entry = found.setdefault(
                row["locus_tag"],
                {
                    "gene": row["locus_tag"],
                    "secretion_class": genes.get(row["locus_tag"], {}).get("secretion_class") or None,
                    "reference_phenotype": qualifiers.get("phenotype"),
                    "effector": False,
                },
            )
            entry["effector"] = entry["effector"] or qualifiers.get("phenotype_class") == cal.EFFECTOR_CLAIM
    return list(found.values())


def by_host_context(readings: Sequence[TreeReading]) -> dict[str, list[TreeReading]]:
    """The trees grouped by the host context their report records: the PHI-base partitions searched, the classifiers that ran and so the associations depend on it, so trees of
    different contexts are never pooled."""
    groups: dict[str, list[TreeReading]] = {}
    for reading in readings:
        groups.setdefault(reading.host_context, []).append(reading)
    return dict(sorted(groups.items()))


def tree_source(reading: TreeReading) -> dict[str, Any]:
    """What the record says of a tree: its genome, host context, scope and the sha256 of the three files (no path: the record is public)."""
    return {
        "genome": reading.name,
        "host_context": reading.host_context,
        "scope": reading.scope,
        "localization_tool_runs": dict(sorted(reading.localization.items())),
        "code": reading.code,
        **reading.files,
    }


def cmd_m4(args: argparse.Namespace) -> int:
    """``python tests/benchmark/virulence_calibration.py m4 --tree <tree> [--tree <tree> ...] [--min-identity 0.95] [--min-coverage 0.9] [--write-record]`` on the BGC Annotate tree of
    each benchmark genome annotated over every gene (``funsuite consolidate --every-gene`` then ``funsuite bgc-annotate``; a Gene Prediction input or a run on a proteome has the same scope): the
    PHI-base reference proteins a genome holds are its genes with a ``phi_hit`` row of a virulence phenotype at the identity and coverage given (the gene is the reference or a copy of it); the
    penalty is the share of them whose secretion class is not one the gate raises for. **By stratum:** all reference proteins, the effector-labelled ones (the stratum the literature value, 8 to
    16 % of confirmed effectors failing signal-peptide prediction, Jones et al. 2021, is about) and the others; a stratum of fewer than 30 assessed proteins prints ``not assessed at this
    depth`` (the minimum-n rule). Each genome, then the pool of the genomes of a host context. A tree is read through ``ResultsLayout`` (either layout, or the three files a user copies back)
    and refused when no gene could be ``classical`` there (SignalP 6, DeepLoc 2.1 or a transmembrane source did not run)."""
    from funsuite_bgc_np import __version__ as funsuite_version
    from funsuite_bgc_np.bgc_annotate import virulence_calibration as cal

    readings = [read_tree(tree) for tree in args.tree]
    for reading in readings:
        require_secretion_inputs(reading)
    contexts: dict[str, Any] = {}
    for context, group in by_host_context(readings).items():
        rows = {reading.name: reference_rows(reading, args.min_identity, args.min_coverage) for reading in group}
        contexts[context] = {
            "genomes": {name: cal.secretome_by_stratum(found, passing_classes=args.passing_classes) for name, found in rows.items()},
            "pooled": cal.secretome_by_stratum([row for found in rows.values() for row in found], passing_classes=args.passing_classes),
        }
    result = {"host_contexts": contexts, "passing_classes": list(args.passing_classes), "literature_value": "0.08-0.16 (Jones et al. 2021, doi:10.1038/s41598-021-99363-0), of confirmed effectors: compare the effector_labelled stratum"}
    say(json.dumps(result, indent=1))
    if args.write_record:
        write_record(
            cal.RECORD_FILES[cal.M4],
            {
                "format": cal.RECORD_FORMAT,
                "method": cal.METHOD,
                "measurement": cal.M4,
                "title": "The secretome recall penalty: PHI-base reference proteins in the benchmark genomes that fail FunSuite's secretome gate",
                "measured_on": now(),
                "script": SCRIPT,
                "funsuite_version": funsuite_version,
                "criterion": {
                    "text": (
                        "share of the PHI-base reference proteins of the genome (phi_hit, positive polarity, identity and coverage at or above the floors) whose secretion class is not one the gate raises "
                        "for, by stratum (all, effector-labelled, others); a gene with no secretion class is not assessed; a stratum with fewer than the minimum assessed proteins is not assessed at this depth"
                    ),
                    "min_identity": args.min_identity,
                    "min_coverage": args.min_coverage,
                    "minimum_assessed": cal.MIN_QUERIES,
                    "strata": {
                        cal.STRATUM_ALL: "every PHI-base reference protein of the genome",
                        cal.STRATUM_EFFECTOR: "reference proteins with a positive claim of PHI-base's effector (plant avirulence determinant) phenotype: what the literature value is about",
                        cal.STRATUM_OTHER: "the other reference proteins (a mutant with reduced virulence or loss of pathogenicity whose protein is no effector)",
                    },
                },
                "source": {"trees": [tree_source(reading) for reading in readings]},
                "result": result,
            },
        )
    return 0


def cmd_m5(args: argparse.Namespace) -> int:
    """``python tests/benchmark/virulence_calibration.py m5 --tree <tree> [--tree <tree> ...] [--genome-length-bp N] [--write-record]`` on the same kind of tree as m4: the genes whose virulence
    block holds a ``supported`` or ``candidate`` association, per megabase of the genome, by association and level; each genome (the length is the one the consolidated report recorded, in
    the tree's scope, and ``--genome-length-bp`` overrides it for a single tree), then the pool of the genomes of a host context, which is the length-weighted rate. A gene two BGCs list is one
    gene. Trees of different host contexts are never pooled: the associations depend on the context."""
    from funsuite_bgc_np import __version__ as funsuite_version
    from funsuite_bgc_np.bgc_annotate import virulence_calibration as cal

    readings = [read_tree(tree) for tree in args.tree]
    if args.genome_length_bp is not None and len(readings) != 1:
        raise cal.CalibrationError("--genome-length-bp overrides the length of one tree: give one --tree, or let each tree's report say its own length")
    contexts: dict[str, Any] = {}
    for context, group in by_host_context(readings).items():
        genomes = {}
        for reading in group:
            length = args.genome_length_bp if args.genome_length_bp is not None else reading.genome_length_bp
            if length is None:
                raise cal.CalibrationError(f"{reading.name}: the tree's report records no genome length (metadata.scope.every_gene): give --genome-length-bp")
            distinct = list({row["locus_tag"]: row for row in reading.genes}.values())
            genomes[reading.name] = {**cal.candidates_per_megabase(distinct, length), "genome_length_bp": length, "gene_table_rows": len(reading.genes)}
        contexts[context] = {"genomes": genomes, "pooled": cal.pool_candidates(list(genomes.values()))}
    result = {"host_contexts": contexts}
    say(json.dumps(result, indent=1))
    if args.write_record:
        write_record(
            cal.RECORD_FILES[cal.M5],
            {
                "format": cal.RECORD_FORMAT,
                "method": cal.METHOD,
                "measurement": cal.M5,
                "title": "The false-positive load at the chosen thresholds, in candidates per megabase",
                "measured_on": now(),
                "script": SCRIPT,
                "funsuite_version": funsuite_version,
                "criterion": {
                    "text": "genes whose virulence block holds a supported or candidate association, per megabase of the genome, by host context (a gene two BGCs list counted once)",
                    "genome_length_source": "the consolidated report's metadata.every_gene.length_bp (the sequences of the input added), or --genome-length-bp",
                },
                "source": {"trees": [tree_source(reading) for reading in readings]},
                "result": result,
            },
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--write-record", action="store_true", help="write the record under src/funsuite_bgc_np/resources/virulence/")

    m1 = sub.add_parser("m1", parents=[common], help=cmd_m1.__doc__.splitlines()[0])
    m1.add_argument("--phibase-root", required=True, type=Path)
    m1.add_argument("--work", required=True, type=Path)
    m1.add_argument("--threads", type=int, default=3)
    m1.add_argument("--search-targets", type=int, default=50, help="DIAMOND's --max-target-seqs before the hold-out drops the query's own and near copies")
    m1.add_argument("--resamples", type=int, default=2000)
    m1.set_defaults(func=cmd_m1)

    m1b = sub.add_parser("m1b", parents=[common], help=cmd_m1b.__doc__.splitlines()[0])
    m1b.add_argument("--phibase-root", required=True, type=Path)
    m1b.add_argument("--refhits-dir", required=True, type=Path, help="the installed refhits databases (FUNSUITE_REFHITS_DIR): Swiss-Prot Fungi's FASTA and references")
    m1b.add_argument("--work", required=True, type=Path)
    m1b.add_argument("--threads", type=int, default=3)
    m1b.add_argument("--search-targets", type=int, default=50, help="DIAMOND's --max-target-seqs, as in m1")
    m1b.add_argument("--resamples", type=int, default=2000)
    m1b.add_argument("--rate", type=float, default=None, help="the positive rate the call is decided at (default: policies.P19.release_gate.judgement_calls.realistic_evaluation.positive_rate)")
    m1b.set_defaults(func=cmd_m1b)

    m2 = sub.add_parser("m2", parents=[common], help=cmd_m2.__doc__.splitlines()[0])
    m2.add_argument("--phibase-root", required=True, type=Path)
    m2.add_argument("--effectorp-repo", required=True, type=Path, help="the EffectorP-3.0 source tree (its negative training sets)")
    m2.add_argument("--work", required=True, type=Path)
    m2.add_argument("--threads", type=int, default=3)
    m2.add_argument("--chunk", type=int, default=800)
    m2.add_argument("--timeout-min", type=int, default=60)
    m2.set_defaults(func=cmd_m2)

    m3 = sub.add_parser("m3", parents=[common], help=cmd_m3.__doc__.splitlines()[0])
    m3.add_argument("--phibase-root", required=True, type=Path)
    m3.add_argument("--scores", type=Path)
    m3.add_argument("--overlap", type=Path, help="funsuite funvfpred --training-overlap all's funvfpred_training_overlap.tsv (no header)")
    m3.add_argument("--run", type=Path, help="the funvfpred.json that funsuite funvfpred writes (names the forest that scored)")
    m3.add_argument("--threshold", type=float, help="the call threshold of the report (default: the forest's own, strictly above 0.5)")
    m3.add_argument("--list-gold", type=Path, help="write the gold proteins as FASTA (what T683 is run on)")
    m3.set_defaults(func=cmd_m3)

    m4 = sub.add_parser("m4", parents=[common], help=cmd_m4.__doc__.splitlines()[0])
    m4.add_argument("--tree", required=True, action="append", type=Path, help="a BGC Annotate tree annotated over every gene (repeat for each genome and host context)")
    m4.add_argument("--min-identity", type=float, default=0.95)
    m4.add_argument("--min-coverage", type=float, default=0.90)
    m4.add_argument("--passing-classes", nargs="+", default=["classical"])
    m4.set_defaults(func=cmd_m4)

    m5 = sub.add_parser("m5", parents=[common], help=cmd_m5.__doc__.splitlines()[0])
    m5.add_argument("--tree", required=True, action="append", type=Path, help="a BGC Annotate tree annotated over every gene (repeat for each genome and host context)")
    m5.add_argument("--genome-length-bp", type=int, default=None, help="override the genome length the tree's report records (one --tree only)")
    m5.set_defaults(func=cmd_m5)

    args = parser.parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    os.environ.setdefault("PYTHONHASHSEED", "0")
    sys.exit(main())
