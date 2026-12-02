"""BGC Annotate: the ``phibase`` annotator, virulence-phenotype homology transfer (T679, board decision 79; ``docs/bgc_annotate.md`` §32,
``docs/phibase.md``).

The annotator searches the scope's proteins against the host-track partitions of PHI-base 4.19 (the asset ``funsuite setup --tools phibase`` builds,
T678) and writes one ``phi_hit`` row per CLAIM of each hit: a phenotype class of the hit protein's interactions on the partition's host kingdom,
with a genus verdict. The unit tier runs no DIAMOND: the search is a stand-in that answers with canned DIAMOND tables (the real search is
``tests/test_annotation_phibase.py``'s integration test at the end, which needs the installed asset), the references are a hand-written
``phibase.refs.tsv`` of seven proteins in the exact shape T678 writes, the genome is a taxon of ``taxon_testkit``'s synthetic taxonomy, and the
proteins are eight synthetic sequences of 91 residues. Every number below is a consequence of the floors in ``TOOL_DEFAULTS["bgc_annotate"]["phibase"]``
(E2: identity >= 0.50 and both coverages >= 0.80; E3: identity >= 0.30 and both coverages >= 0.50).
"""

from __future__ import annotations

import csv
import hashlib
import json
import random
import re
from pathlib import Path
from typing import Any

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

import taxon_testkit
from funsuite_bgc_np import host_context as hc
from funsuite_bgc_np import phibase_db as pdb
from funsuite_bgc_np import step_reports
from funsuite_bgc_np.annotation_contract import sequence_key, vocabulary
from funsuite_bgc_np.bgc_annotate import ANNOTATORS, annotator_tools, default_annotator_names, load_scope, run_bgc_annotate
from funsuite_bgc_np.bgc_annotate import phibase as annotator
from funsuite_bgc_np.bgc_annotate import reconcile as rc
from funsuite_bgc_np.bgc_annotate import virulence_calibration as cal
from funsuite_bgc_np.bgc_annotate.phibase import (
    ANNOTATOR,
    PHENOTYPES,
    Phibase,
    PhibaseRules,
    PhibaseSearch,
    claim_code,
    classify_phenotype,
    level_hint,
    phi_rows,
    run_phibase,
    tracks_for,
)
from funsuite_bgc_np.cli import build_parser
from funsuite_bgc_np.consolidation.models import BgcAnnotateReport
from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS, TOOL_TIMEOUTS_MIN
from funsuite_bgc_np.refhits_db import DIAMOND_COLUMNS, parse_hits
from funsuite_bgc_np.reporting import TimeLimit
from test_annotation_reconcile import ALL_DONE, done, ev, run

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "src" / "funsuite_bgc_np"
SAMPLE = "SYN_001"


def fresh_limit() -> TimeLimit:
    """A ten-minute limit that starts now. A limit made when the module is imported starts at collection, so it
    ends ten minutes into the test session whatever the test does."""
    return TimeLimit.fixed("test", 600, "test")


RELEASE_TAG = "PHIbase_release_v4.19"

#: The genome: strain X1 of Fictomyces alpha (taxid 20, genus Fictomyces, taxid 17) in ``taxon_testkit``'s synthetic taxonomy.
GENOME = {"tax_id": "taxon:20"}
BETA, GAMMA, EPSILON, ALPHA, MYSTERY = 21, 43, 54, 19, 99999  # same genus; another order; same family, another genus; the genome's own species; not in the taxonomy

#: Query genes and the BGCs of the synthetic sample.
GENES = [f"SYN_{i:03d}" for i in range(1, 9)]
BGCS = {"BGC_A": GENES[:4], "BGC_B": GENES[4:]}


def _protein(number: int) -> str:
    rng = random.Random(679_000 + number)
    return "M" + "".join(rng.choices("ACDEFGHIKLMNPQRSTVWY", k=90))


PROTEINS = {tag: _protein(number) for number, tag in enumerate(GENES)}
KEYS = {tag: sequence_key(sequence) for tag, sequence in PROTEINS.items()}


def _interaction(record: int, phenotype: str | None, taxid: int, species: str, kingdom: str, host_class: str, *, group: str = "Pezizomycotina") -> dict[str, Any]:
    return {
        "disease": "infection",
        "doi": f"10.1000/syn.{record}",
        "evidence": "Gene deletion: full",
        "gene": "geneX",
        "host_class": host_class,
        "host_description": "a host",
        "host_kingdom": kingdom,
        "host_species": "Zea mays" if kingdom == "plant" else "Mus musculus",
        "host_taxid": 4577 if kingdom == "plant" else 10090,
        "pathogen_group": group,
        "pathogen_species": species,
        "pathogen_taxid": taxid,
        "pathogen_taxid_current": taxid,
        "phenotype": phenotype,
        "phi_id": f"PHI:{record * 10}",
        "pubmed_id": str(1_000_000 + record),
        "record_id": f"Record {record}",
    }


def _reference(accession: str, interactions: list[dict[str, Any]]) -> dict[str, Any]:
    kingdoms = {i["host_kingdom"] for i in interactions}
    return {
        "accession": accession,
        "gene_names": ["geneX"],
        "host_dual": kingdoms == {"plant", "animal"},
        "interactions": interactions,
        "length": 300,
        "partitions": ["all", *(k for k in ("plant", "animal") if k in kingdoms)],
        "pathogen_species": sorted({i["pathogen_species"] for i in interactions}),
        "pathogen_taxids": sorted({i["pathogen_taxid"] for i in interactions}),
        "sequence_origin": "phi-base_current.fas",
        "sequence_source": "phibase_fasta",
    }


LOP, EFF, RED, NEG, LETHAL = ("loss of pathogenicity", "effector (plant avirulence determinant)", "reduced virulence", "unaffected pathogenicity", "lethal")
REFERENCES = {
    # plant only, a pathogen of the genome's genus (Fictomyces beta): two loss-of-pathogenicity records, a reduced virulence, a tested negative
    "P00001": _reference(
        "P00001",
        [
            _interaction(13, LOP, BETA, "Fictomyces beta", "plant", "Liliopsida"),
            _interaction(10, LOP, BETA, "Fictomyces beta", "plant", "Liliopsida"),
            _interaction(11, RED, BETA, "Fictomyces beta", "plant", "Liliopsida"),
            _interaction(12, NEG, BETA, "Fictomyces beta", "plant", "Liliopsida"),
        ],
    ),
    # plant only, a pathogen of another order (Otherus gamma)
    "P00002": _reference("P00002", [_interaction(20, LOP, GAMMA, "Otherus gamma", "plant", "Magnoliopsida"), _interaction(21, EFF, GAMMA, "Otherus gamma", "plant", "Magnoliopsida")]),
    # a protein with a record on each kingdom (host_dual): in both partitions
    "P00003": _reference("P00003", [_interaction(30, RED, BETA, "Fictomyces beta", "animal", "Mammalia"), _interaction(31, EFF, BETA, "Fictomyces beta", "plant", "Liliopsida")]),
    # animal only: a loss of pathogenicity on a mammal and a lethal phenotype
    "P00004": _reference("P00004", [_interaction(40, LOP, BETA, "Fictomyces beta", "animal", "Mammalia"), _interaction(41, LETHAL, BETA, "Fictomyces beta", "animal", "Mammalia")]),
    # animal only, tested negative only, in another genus of the family
    "P00005": _reference("P00005", [_interaction(50, NEG, EPSILON, "Tertius epsilon", "animal", "Mammalia")]),
    # plant only, a pathogen the taxonomy does not know
    "P00006": _reference("P00006", [_interaction(60, LOP, MYSTERY, "Mystery fungus", "plant", "Liliopsida")]),
    # plant only, the genome's own species
    "P00007": _reference("P00007", [_interaction(70, EFF, ALPHA, "Fictomyces alpha", "plant", "Liliopsida")]),
}

#: (query gene, partition, accession, identity %, query coverage %, subject coverage %, bit score)
HITS = [
    ("SYN_001", "plant", "P00001", 92.0, 95.0, 90.0, 400.0),
    ("SYN_001", "plant", "P00002", 45.0, 90.0, 85.0, 150.0),
    ("SYN_002", "plant", "P00003", 80.0, 98.0, 97.0, 300.0),
    ("SYN_002", "animal", "P00003", 80.0, 98.0, 97.0, 300.0),
    ("SYN_003", "animal", "P00004", 70.0, 90.0, 90.0, 250.0),
    ("SYN_003", "animal", "P00005", 60.0, 90.0, 90.0, 200.0),
    ("SYN_004", "plant", "P00006", 90.0, 95.0, 95.0, 300.0),
    ("SYN_005", "plant", "P00001", 25.0, 60.0, 55.0, 40.0),
    ("SYN_006", "plant", "P00007", 97.0, 99.0, 99.0, 500.0),
    ("SYN_008", "plant", "P00001", 55.0, 70.0, 60.0, 120.0),
]


def _diamond_line(tag: str, accession: str, identity: float, qcov: float, scov: float, bits: float) -> str:
    qlen = len(PROTEINS[tag])
    row = {
        "qseqid": KEYS[tag],
        "sseqid": accession,
        "pident": identity,
        "length": max(1, int(qlen * qcov / 100)),
        "qlen": qlen,
        "slen": 300,
        "qstart": 1,
        "qend": max(1, int(qlen * qcov / 100)),
        "sstart": 5,
        "send": 5 + max(1, int(qlen * qcov / 100)),
        "evalue": 1e-30,
        "bitscore": bits,
        "qcovhsp": qcov,
        "scovhsp": scov,
    }
    return "\t".join(str(row[column]) for column in DIAMOND_COLUMNS) + "\n"


def _write_assets(root: Path) -> None:
    """An installed asset root in the shape T678 builds (the manifest and the references; the search is a stand-in, so no FASTA or DIAMOND database)."""
    root.mkdir(parents=True, exist_ok=True)
    (root / pdb.REFS_FILE).write_text("".join(f"{acc}\t{json.dumps(meta, sort_keys=True)}\n" for acc, meta in REFERENCES.items()), encoding="utf-8")
    built = {
        name: {"sha256": hashlib.sha256(name.encode()).hexdigest(), "size": 1}
        for name in (pdb.REFS_FILE, *(f"{pdb.DATABASE_NAMES[p]}.faa" for p in pdb.PARTITIONS))
    }
    built[pdb.REFS_FILE]["sha256"] = hashlib.sha256((root / pdb.REFS_FILE).read_bytes()).hexdigest()
    manifest = {
        "builder_version": pdb.BUILDER_VERSION,
        "release": "4.19",
        "release_tag": RELEASE_TAG,
        "diamond_version": "2.2.8",
        "built_files": built,
        "partitions": {
            "plant": {"database": "phibase_plant", "proteins": sum(1 for r in REFERENCES.values() if "plant" in r["partitions"])},
            "animal": {"database": "phibase_animal", "proteins": sum(1 for r in REFERENCES.values() if "animal" in r["partitions"])},
        },
    }
    (root / pdb.MANIFEST_FILE).write_text(json.dumps(manifest), encoding="utf-8")


class FixtureSearch(PhibaseSearch):
    """A stand-in for DIAMOND: it answers a search with canned DIAMOND tables (the rows of the queries asked, partition by partition), keeps each table in
    the chunk's directory as the real search does and counts its calls (the partitions each call searched)."""

    root_dir: Path = Path(".")
    calls: list[tuple[str, ...]] = []

    def __init__(self, root: Path | None = None) -> None:
        super().__init__(root=type(self).root_dir)

    def version(self, limit: TimeLimit) -> str:
        return "2.2.8"

    def search(self, query: Path, workdir: Path, threads: int, limit: TimeLimit, tracks):
        keys = {line[1:].strip() for line in query.read_text(encoding="utf-8").splitlines() if line.startswith(">")}
        hits, commands, seconds = {}, [], {}
        for database in self.databases(tracks):
            lines = "".join(
                _diamond_line(tag, accession, identity, qcov, scov, bits)
                for tag, track, accession, identity, qcov, scov, bits in HITS
                if track == database.track and KEYS[tag] in keys
            )
            (workdir / f"diamond_{database.key}.tsv").write_text(lines, encoding="utf-8")
            hits[database.track] = parse_hits(lines)
            commands.append(annotator.display_command(database.dmnd.name, threads))
            seconds[database.track] = 0.01
        type(self).calls.append(tuple(tracks))
        return hits, commands, seconds


@pytest.fixture
def installed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """The synthetic asset root, the stand-in search and a synthetic NCBI taxonomy."""
    root = tmp_path / "assets"
    _write_assets(root)
    FixtureSearch.root_dir = root
    FixtureSearch.calls = []
    monkeypatch.setattr(Phibase, "search_class", FixtureSearch)
    monkeypatch.setenv("FUNSUITE_PHIBASE_DIR", str(root))
    taxon_testkit.install_for_unit_tests(monkeypatch, tmp_path / "taxonomy")
    return FixtureSearch


def _tree(root: Path, taxon: dict[str, str] | None = GENOME) -> Path:
    """A BGC Mining report and GenBank of the synthetic sample (synthetic coordinates; the annotator reads the proteins)."""
    sample = root / SAMPLE
    (sample / "consolidated").mkdir(parents=True, exist_ok=True)
    where = {tag: (100 * n + 1, 100 * n + 30) for n, tag in enumerate(GENES)}
    features = [
        SeqFeature(FeatureLocation(start - 1, end, strand=1), type="CDS", qualifiers={"locus_tag": [tag], "translation": [PROTEINS[tag]]})
        for tag, (start, end) in where.items()
    ]
    record = SeqRecord(Seq("N" * 900), id=SAMPLE, name=SAMPLE, description="test", features=features)
    record.annotations["molecule_type"] = "DNA"
    SeqIO.write([record], str(sample / step_reports.BGC_MINING_GENBANK), "genbank")
    report = {
        "sample_id": SAMPLE,
        "created_at": "2026-11-04T00:00:00Z",
        "bgcs": [
            {
                "consolidated_id": bgc_id,
                "scaffold": SAMPLE,
                "consensus_class": "NRPS",
                "consensus_tier": "Low",
                "max_start": min(where[tag][0] for tag in members),
                "max_end": max(where[tag][1] for tag in members),
                "genes": [{"locus_tag": tag, "start": where[tag][0], "end": where[tag][1], "strand": 1} for tag in members],
                "tool_predictions": [{"tool_name": "FunBGCeX", "original_id": "BGC1", "raw_class": "NRPS", "start": 1, "end": 2}],
                "mobilome": {},
            }
            for bgc_id, members in BGCS.items()
        ],
        "metadata": {"tool_runs": {}},
        **(taxon or {}),
    }
    (sample / step_reports.BGC_MINING_REPORT).write_text(json.dumps(report), encoding="utf-8")
    return sample


def _run(sample: Path, host: str = "unknown") -> BgcAnnotateReport:
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [Phibase()], cpus=2, host_context=host)


def _table(sample: Path) -> list[dict[str, Any]]:
    with open(sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR), encoding="utf-8", newline="") as handle:
        return [{**row, "qualifiers": json.loads(row["qualifiers"])} for row in csv.DictReader(handle, delimiter="\t")]


def _rows(sample: Path, tag: str) -> list[dict[str, Any]]:
    return [row for row in _table(sample) if row["locus_tag"] == tag]


def _claims(sample: Path, tag: str) -> list[tuple[str, str, str, str]]:
    """(partition's track, claim code, genus part of the feature id, level) of a gene's rows, sorted (the evidence table is in the contract's order, not the annotator's)."""
    return sorted((r["qualifiers"]["track"], r["qualifiers"]["phenotype_class"], r["feature_id"].rsplit(":", 1)[1], r["level_hint"]) for r in _rows(sample, tag))


def _row(sample: Path, tag: str, feature_id: str) -> dict[str, Any]:
    (found,) = [r for r in _rows(sample, tag) if r["feature_id"] == feature_id]
    return found


@pytest.fixture
def annotated(tmp_path: Path, installed):
    sample = _tree(tmp_path)
    return sample, _run(sample)


# --------------------------------------------------------------------------------------------------------------------
# The level hint and the phenotype table


class TestTheRule:
    def test_the_floors_are_the_measured_ones_in_the_defaults(self):
        """T688 measurement 1: the table is complete and ``tests/test_virulence_calibration.py`` keeps it equal to the record; here, its shape and a few of its values."""
        rules = PhibaseRules.from_defaults()
        assert rules.measurement["id"] == "1" and rules.measurement["measured_on"] == "2026-11-20"
        assert "measured by measurement 1 of the virulence calibration" in rules.record()["status"] and "T688" not in rules.record()["status"]
        # plant track, a homologue (T719 option B, the user's answer of 2026-11-05: measurement 1b decides the plant track too): no level is reliable, so every homologue is E4 and a candidate
        assert all(rules.floors_for("plant", klass, relation) == (None, None) for klass in ("strong", "weak") for relation in ("same_genus", "other_genus", "outside_pezizomycotina"))
        # a copy of the query in another record (1b cannot evaluate it, measurement 1 chose it): E2 and E3 for a strong phenotype at 0.95, E3 alone for a weak one
        assert rules.floors_for("plant", "strong", "near_identical")[0]["identity"] == 0.95
        assert rules.floors_for("plant", "weak", "near_identical") == (None, {"identity": 0.95, "coverage": 0.50, "bitscore": 0.0})
        # the animal track and every tested negative have no floor: the measurement found none that is reliable
        assert all(rules.floors_for("animal", klass, relation) == (None, None) for klass in ("strong", "weak", "negative") for relation in cal.RELATIONS)
        assert all(rules.floors_for("plant", "negative", relation) == (None, None) for relation in cal.RELATIONS)

    def test_a_table_that_breaks_its_own_rules_is_refused(self):
        rules = PhibaseRules.from_defaults()
        import copy

        looser = copy.deepcopy(dict(rules.floors))
        looser["plant"]["strong"]["near_identical"]["e2"] = {"identity": 0.90, "coverage": 0.50, "bitscore": 0.0}  # below E3's 0.95
        with pytest.raises(ValueError, match="looser"):
            PhibaseRules(looser, rules.measurement).check()
        negative_e2 = copy.deepcopy(dict(rules.floors))
        negative_e2["plant"]["negative"]["same_genus"] = {"e2": {"identity": 0.9, "coverage": 0.5, "bitscore": 0.0}, "e3": {"identity": 0.5, "coverage": 0.5, "bitscore": 0.0}}
        with pytest.raises(ValueError, match="never above E3"):
            PhibaseRules(negative_e2, rules.measurement).check()
        missing = copy.deepcopy(dict(rules.floors))
        del missing["animal"]["weak"]["other_genus"]
        with pytest.raises(ValueError, match="is missing"):
            PhibaseRules(missing, rules.measurement).check()

    def test_the_search_options_are_t270s_and_a_constant_of_the_code(self):
        assert annotator.search_options() == (
            "--ultra-sensitive", "--evalue", "1e-05", "--max-target-seqs", "25", "--max-hsps", "1", "--query-cover", "50", "--subject-cover", "50",
        )
        assert "phibase" in FIXED_SECTIONS and "phibase" in TOOL_TIMEOUTS_MIN

    @pytest.mark.parametrize(
        ("track", "phenotype", "same_genus", "group", "identity", "coverage", "bits", "expected"),
        [
            # plant track (T688 measurement 1 for the near-identical hits; T716's 1b decides the rest, T719 option B: every homologue is E4)
            ("plant", LOP, True, "Pezizomycotina", 0.97, 0.95, 400.0, "E2"),  # a copy of the query in another record: E2 for a strong phenotype
            ("plant", EFF, True, "Pezizomycotina", 0.95, 0.50, 0.0, "E2"),  # the floors are inclusive
            ("plant", LOP, True, "Pezizomycotina", 0.94, 0.95, 400.0, "E4"),  # under the near-identical identity: a homologue, E4 whatever its genus
            ("plant", LOP, True, "Pezizomycotina", 0.30, 0.50, 0.0, "E4"),  # measurement 1 alone would have said E3 from 0.30
            ("plant", LOP, True, "Pezizomycotina", 0.29, 0.99, 900.0, "E4"),
            ("plant", LOP, True, "Pezizomycotina", 0.92, 0.49, 900.0, "E4"),
            ("plant", LOP, False, "Pezizomycotina", 0.99, 0.99, 900.0, "E2"),  # a copy is a copy whatever the genus verdict
            ("plant", LOP, False, "Pezizomycotina", 0.50, 0.99, 900.0, "E4"),  # another genus: no floor
            ("plant", LOP, None, "Pezizomycotina", 0.50, 0.99, 900.0, "E4"),  # an unassessed genus is read as another genus
            ("plant", LOP, False, "Bacteria", 0.64, 0.99, 900.0, "E4"),  # outside Pezizomycotina: no floor
            ("plant", LOP, False, "Bacteria", 0.65, 0.99, 900.0, "E4"),
            ("plant", RED, True, "Pezizomycotina", 0.55, 0.99, 900.0, "E4"),
            ("plant", RED, False, "Pezizomycotina", 0.35, 0.60, 50.0, "E4"),
            ("plant", RED, True, "Pezizomycotina", 0.99, 0.99, 900.0, "E3"),  # a weak phenotype is E3 at most, and only for a copy: E2 has no floor there
            ("plant", RED, True, "Pezizomycotina", 0.94, 0.99, 900.0, "E4"),
            ("plant", NEG, True, "Pezizomycotina", 0.99, 0.99, 900.0, "E4"),  # a tested negative: the measurement found no reliable floor
            ("plant", LETHAL, True, "Pezizomycotina", 0.99, 0.99, 900.0, "E4"),  # not a virulence phenotype
            ("plant", None, True, "Pezizomycotina", 0.99, 0.99, 900.0, "E4"),
            # animal track: no floor at which any level is reliable
            ("animal", LOP, True, "Pezizomycotina", 0.99, 0.99, 900.0, "E4"),
            ("animal", RED, False, "Pezizomycotina", 0.60, 0.99, 900.0, "E4"),
        ],
    )
    def test_the_level_hint_by_track_phenotype_genus_and_alignment(self, track, phenotype, same_genus, group, identity, coverage, bits, expected):
        assert level_hint(classify_phenotype(phenotype), same_genus, group, track, identity, coverage, coverage, bits, PhibaseRules.from_defaults()) == expected

    def test_the_two_coverages_both_count_and_the_bit_score_floor_applies(self):
        rules = PhibaseRules.from_defaults()
        lop = classify_phenotype(LOP)
        assert level_hint(lop, True, "Pezizomycotina", "plant", 0.97, 0.95, 0.70, 100.0, rules) == "E2"
        assert level_hint(lop, True, "Pezizomycotina", "plant", 0.97, 0.45, 0.95, 100.0, rules) == "E4"  # the smaller coverage is under 0.50
        import copy

        floors = copy.deepcopy(dict(rules.floors))
        for level in ("e2", "e3"):
            floors["plant"]["strong"]["near_identical"][level] = {"identity": 0.95, "coverage": 0.80, "bitscore": 200.0}
        stricter = PhibaseRules(floors, rules.measurement)
        assert level_hint(lop, True, "Pezizomycotina", "plant", 0.97, 0.95, 0.95, 199.0, stricter) == "E4"
        assert level_hint(lop, True, "Pezizomycotina", "plant", 0.97, 0.95, 0.95, 201.0, stricter) == "E2"
        assert level_hint(lop, True, "Pezizomycotina", "plant", 0.97, 0.95, 0.79, 201.0, stricter) == "E4"

    def test_no_level_hint_is_ever_e1(self):
        rules = PhibaseRules.from_defaults()
        for phenotype in (*(p.term for p in PHENOTYPES), LETHAL, None):
            for same_genus in (True, False, None):
                for identity in (0.2, 0.3, 0.5, 0.9, 1.0):
                    for track in ("plant", "animal"):
                        assert level_hint(classify_phenotype(phenotype), same_genus, "Pezizomycotina", track, identity, 1.0, 1.0, 1e6, rules) != "E1"

    def test_the_phenotype_table_is_the_five_virulence_terms_of_phi_base(self):
        assert [(p.code, p.term, p.polarity, p.strong) for p in PHENOTYPES] == [
            ("loss_of_pathogenicity", "loss of pathogenicity", "positive", True),
            ("effector", "effector (plant avirulence determinant)", "positive", True),
            ("reduced_virulence", "reduced virulence", "positive", False),
            ("increased_virulence", "increased virulence (hypervirulence)", "positive", False),
            ("tested_negative", "unaffected pathogenicity", "negative", False),
        ]
        assert classify_phenotype("  Reduced   Virulence ").code == "reduced_virulence"  # case and spacing are not the release's information
        assert classify_phenotype("lethal") is None and classify_phenotype(None) is None
        assert claim_code("lethal") == "other_lethal" and claim_code("chemistry target: resistance to chemical") == "other_chemistry_target_resistance_to_chemical"
        assert claim_code(None) == "other_not_recorded"

    def test_tracks_and_the_reason_a_partition_was_not_searched_come_from_the_host_context_helpers(self):
        assert [tracks_for(h) for h in hc.HOST_CONTEXTS] == [("plant", "animal"), ("plant",), ("animal",), ("plant", "animal")]
        assert annotator.not_searched_reason("plant", "animal") == hc.host_gate_reason("plant", ("animal",), "an animal-host PHI-base reference")
        assert annotator.not_searched_reason("plant", "animal") == "host context is plant; an animal-host PHI-base reference does not occur in this input"
        assert annotator.not_searched_reason("animal", "plant") == "host context is animal; a plant-host PHI-base reference does not occur in this input"
        assert all(annotator.not_searched_reason(h, t) is None for h in ("both", "unknown") for t in hc.HOST_TRACKS)  # PHI-base is host-agnostic: unknown searches both


# --------------------------------------------------------------------------------------------------------------------
# The rows


class TestTheRows:
    def test_one_row_per_claim_with_the_cards_qualifiers(self, annotated):
        sample, report = annotated
        assert report.status == "annotated"
        # SYN_001 hits P00001 (same genus) and P00002 (another order): one row per phenotype claim of each hit
        assert _claims(sample, "SYN_001") == sorted(
            [
                ("plant", "loss_of_pathogenicity", "same_genus", "E4"),  # T719 option B: a homologue is E4 whatever the genus (no reliable floor below 0.95 identity)
                ("plant", "reduced_virulence", "same_genus", "E4"),
                ("plant", "tested_negative", "same_genus", "E4"),  # T688: a tested negative is E4 (no reliable floor), still a row with polarity negative
                ("plant", "loss_of_pathogenicity", "other_genus", "E4"),
                ("plant", "effector", "other_genus", "E4"),
            ]
        )
        first = _row(sample, "SYN_001", "phibase_plant:P00001:loss_of_pathogenicity:same_genus")
        q = first["qualifiers"]
        assert first["feature_type"] == "phi_hit" and first["annotator"] == ANNOTATOR and first["evidence_class"] == "sequence_similarity"
        assert first["tool"] == "DIAMOND (PHI-base plant-host partition)" and first["method"] == "upstream:diamond@2.2.8" and first["tool_version"] == "2.2.8"
        assert (first["db_name"], first["db_version"]) == ("phibase_plant", RELEASE_TAG)
        assert first["feature_id"] == "phibase_plant:P00001:loss_of_pathogenicity:same_genus"
        assert (float(first["identity"]), float(first["q_coverage"]), float(first["t_coverage"]), float(first["score"]), first["score_kind"]) == (0.92, 0.95, 0.9, 400.0, "bitscore")
        assert float(first["evalue"]) == 1e-30
        # the card's qualifiers
        assert (q["phi_base_id"], q["pathogen_species"], q["pathogen_taxid"], q["host_species"], q["host_kingdom"]) == ("PHI:100", "Fictomyces beta", BETA, "Zea mays", "plant")
        assert (q["phenotype"], q["pubmed"], q["same_genus"], q["host_dual"], q["tested_negative"], q["polarity"]) == (LOP, "1000010", True, False, False, "positive")
        assert q["accession"] == "P00001" and q["track"] == "plant" and q["partition"] == "phibase_plant" and q["rank"] == 1
        assert q["same_genus_method"] == "funsuite-heuristic:taxon-relation" and q["level_method"] == "funsuite-heuristic:phibase-level-hint"
        assert "not a function" in q["level_note"] and "Not E1" in q["level_note"]

    def test_the_interactions_of_one_claim_are_one_row_and_the_closest_is_its_representative(self, annotated):
        sample, _ = annotated
        lop = _row(sample, "SYN_001", "phibase_plant:P00001:loss_of_pathogenicity:same_genus")["qualifiers"]
        assert lop["n_interactions"] == 2 and [i["record_id"] for i in lop["interactions"]] == ["Record 10", "Record 13"]  # PHI-base's own order, not the file's
        assert lop["record_id"] == "Record 10" and lop["host_classes"] == ["Liliopsida"] and lop["pathogen_groups"] == ["Pezizomycotina"]
        assert all(i["phenotype"] == LOP and i["same_genus"] is True and i["taxon_relation"] == "R3" for i in lop["interactions"])
        # no row mixes phenotypes: the reduced virulence and the tested negative of the same protein are rows of their own
        assert {r["qualifiers"]["phenotype"] for r in _rows(sample, "SYN_001") if r["qualifiers"]["accession"] == "P00001"} == {LOP, RED, NEG}

    def test_a_tested_negative_is_evidence_against_never_a_positive_vote(self, annotated):
        sample, _ = annotated
        (negative,) = [r for r in _rows(sample, "SYN_001") if r["qualifiers"]["phenotype_class"] == "tested_negative"]
        q = negative["qualifiers"]
        assert (q["polarity"], q["tested_negative"], negative["level_hint"], q["virulence_phenotype"]) == ("negative", True, "E4", True)
        # the gene whose only hit is a tested negative in another genus (SYN_003 also has a positive claim; its P00005 row is the tested negative)
        (other,) = [r for r in _rows(sample, "SYN_003") if r["qualifiers"]["accession"] == "P00005"]
        assert (other["qualifiers"]["polarity"], other["level_hint"], other["qualifiers"]["same_genus"], other["feature_id"].endswith(":tested_negative:other_genus")) == ("negative", "E4", False, True)
        # a tested negative is E4 whatever the alignment, still recorded as evidence against
        assert sorted((r["qualifiers"]["polarity"], r["level_hint"]) for r in _rows(sample, "SYN_005")) == [("negative", "E4"), ("positive", "E4"), ("positive", "E4")]
        # positive claims are never tested negatives
        assert all(r["qualifiers"]["tested_negative"] is False for r in _rows(sample, "SYN_001") if r["qualifiers"]["polarity"] == "positive")

    def test_the_level_by_phenotype_genus_and_alignment_over_the_whole_sample(self, annotated):
        sample, _ = annotated
        by_gene = {tag: sorted({r["level_hint"] for r in _rows(sample, tag)}) for tag in GENES}
        assert by_gene == {
            "SYN_001": ["E4"],
            "SYN_002": ["E4"],  # plant: an effector of the genus, a homologue, E4; animal: the measurement found no floor on the animal track, E4
            "SYN_003": ["E4"],
            "SYN_004": ["E4"],
            "SYN_005": ["E4"],
            "SYN_006": ["E2"],  # a copy of the query in another record (identity 0.97): E2 for a strong phenotype whatever the genus
            "SYN_007": [],
            "SYN_008": ["E4"],
        }
        assert {r["level_hint"] for r in _table(sample)} <= {"E2", "E3", "E4"}, "no row is E1 at first release"
        # T719 option B: the cross-genus and the within-genus loss of pathogenicity are both E4 on the plant track (1b found no floor; only a copy is E2)
        assert ("plant", "loss_of_pathogenicity", "other_genus", "E4") in _claims(sample, "SYN_001")
        assert ("plant", "loss_of_pathogenicity", "same_genus", "E4") in _claims(sample, "SYN_001")
        # SYN_008: identity 0.55, query coverage 0.70, target coverage 0.60: both coverages are over the search's own 0.50, and a homologue is E4 all the same
        assert ("plant", "loss_of_pathogenicity", "same_genus", "E4") in _claims(sample, "SYN_008")
        # under the E3 identity floor, E4 whatever the phenotype
        assert {level for *_, level in _claims(sample, "SYN_005")} == {"E4"}

    def test_a_phenotype_that_is_no_virulence_phenotype_is_a_row_that_makes_no_claim(self, annotated):
        sample, _ = annotated
        (lethal,) = [r for r in _rows(sample, "SYN_003") if r["qualifiers"]["phenotype_class"] == "other_lethal"]
        q = lethal["qualifiers"]
        assert (lethal["level_hint"], q["polarity"], q["virulence_phenotype"], q["tested_negative"], q["phenotype"]) == ("E4", "none", False, False, "lethal")
        assert lethal["feature_id"] == "phibase_animal:P00004:other_lethal:same_genus"

    def test_a_protein_with_a_record_on_each_kingdom_is_in_both_partitions_and_each_reads_only_its_own(self, annotated):
        sample, _ = annotated
        rows = _rows(sample, "SYN_002")
        assert sorted((r["qualifiers"]["track"], r["qualifiers"]["phenotype_class"], r["level_hint"], r["qualifiers"]["host_class"]) for r in rows) == [
            ("animal", "reduced_virulence", "E4", "Mammalia"),  # T688: the animal track has no reliable floor
            ("plant", "effector", "E4", "Liliopsida"),
        ]
        assert all(r["qualifiers"]["host_dual"] is True and r["qualifiers"]["accession"] == "P00003" for r in rows)
        assert {r["tool"] for r in rows} == {"DIAMOND (PHI-base plant-host partition)", "DIAMOND (PHI-base animal-host partition)"}
        assert len({r["evidence_id"] for r in rows}) == 2

    def test_the_genus_verdict_is_the_pinned_taxonomys_and_never_a_guess(self, annotated):
        sample, _ = annotated
        (unresolved,) = _rows(sample, "SYN_004")
        q = unresolved["qualifiers"]
        assert (q["same_genus"], q["same_genus_basis"], q["taxon_relation"], unresolved["level_hint"]) == (None, "pathogen_taxon_unresolved", "not_assessed", "E4")
        assert unresolved["feature_id"].endswith(":genus_not_assessed")
        # the genome's own species: the same genus, flagged non_independent (decision 56), E2
        (own,) = _rows(sample, "SYN_006")
        assert (own["qualifiers"]["same_genus"], own["qualifiers"]["taxon_relation"], own["qualifiers"]["non_independent"], own["level_hint"]) == (True, "R2", True, "E2")
        # a pathogen of the same family and another genus is not the same genus
        (tertius,) = [r for r in _rows(sample, "SYN_003") if r["qualifiers"]["accession"] == "P00005"]
        assert (tertius["qualifiers"]["same_genus"], tertius["qualifiers"]["pathogen_genus"], tertius["qualifiers"]["taxon_relation"]) == (False, "Tertius", "R4")

    def test_a_genome_with_no_taxon_gives_no_genus_verdict_and_only_a_copy_is_e2(self, tmp_path, installed):
        sample = _tree(tmp_path, taxon=None)
        report = _run(sample)
        assert {r["qualifiers"]["same_genus"] for r in _table(sample)} == {None}
        assert {r["qualifiers"]["same_genus_basis"] for r in _table(sample)} == {"genome_taxon_not_recorded"}
        # E2 is a near-identical hit to another record (identity >= 0.95), which needs no genus verdict: SYN_006's P00007 and nothing else
        assert {(r["locus_tag"], r["qualifiers"]["accession"]) for r in _table(sample) if r["level_hint"] == "E2"} == {("SYN_006", "P00007")}
        assert report.metadata["annotator_summaries"][ANNOTATOR]["genes_with_e2"] == 1

    def test_a_subject_the_installation_does_not_hold_or_a_hit_with_no_interaction_on_its_partition_is_an_error(self):
        hit = parse_hits(_diamond_line("SYN_001", "P99999", 90.0, 90.0, 90.0, 100.0))
        with pytest.raises(ValueError, match="'P99999', which is not a reference of phibase_plant"):
            phi_rows({"plant": hit}, {}, _databases(("plant",)), "2.2.8", PhibaseRules.from_defaults())
        wrong = parse_hits(_diamond_line("SYN_001", "P00005", 90.0, 90.0, 90.0, 100.0))  # an animal-only protein in the plant partition
        with pytest.raises(ValueError, match="P00005 is in phibase_plant but records no interaction on a plant host"):
            phi_rows({"plant": wrong}, {"P00005": REFERENCES["P00005"]}, _databases(("plant",)), "2.2.8", PhibaseRules.from_defaults())


def _databases(tracks):
    """The partitions of an installation described in memory (``databases`` reads the manifest only)."""
    search = PhibaseSearch(root=Path("/nonexistent"))
    search._manifest = {
        "release": "4.19",
        "release_tag": RELEASE_TAG,
        "built_files": {name: {"sha256": "0" * 64} for name in (pdb.REFS_FILE, "phibase_plant.faa", "phibase_animal.faa")},
        "partitions": {"plant": {"proteins": 3}, "animal": {"proteins": 3}},
    }
    return search.databases(tracks)


# --------------------------------------------------------------------------------------------------------------------
# The host context, the tool runs and the cache


class TestTheHostContext:
    def test_the_host_context_chooses_the_partitions_and_the_one_not_searched_is_said(self, tmp_path, installed):
        searched: dict[str, tuple[str, ...]] = {}
        for host in ("plant", "animal", "both", "unknown"):
            installed.calls = []
            sample = _tree(tmp_path / host)
            report = _run(sample, host)
            searched[host] = tuple(sorted({row["qualifiers"]["track"] for row in _table(sample)}))
            summary = report.metadata["annotator_summaries"][ANNOTATOR]
            assert summary["host_context"] == host and summary["partitions_searched"] == list(tracks_for(host))
            runs = {r.tool: r for r in report.tool_runs if r.annotator == ANNOTATOR}
            assert set(runs) == {"DIAMOND (PHI-base plant-host partition)", "DIAMOND (PHI-base animal-host partition)"}
            for track in hc.HOST_TRACKS:
                run_ = runs[annotator.tool_name(track)]
                if track in tracks_for(host):
                    assert run_.status == "done" and run_.databases[0].version == RELEASE_TAG and run_.databases[0].name == f"phibase_{track}"
                    assert run_.tool_version == "2.2.8" and run_.keys_searched == 8
                else:
                    assert run_.status == "not_requested" and run_.reason == hc.host_gate_reason(host, (track,), annotator._TRACK_WORDS[track])
                    assert summary["partitions_not_searched"][track] == run_.reason
            assert installed.calls == [tracks_for(host)], "one call searches every partition of the host context"
        assert searched == {"plant": ("plant",), "animal": ("animal",), "both": ("animal", "plant"), "unknown": ("animal", "plant")}

    def test_both_and_unknown_write_the_same_bytes_and_share_one_cache(self, tmp_path, installed):
        both, unknown = _tree(tmp_path / "b"), _tree(tmp_path / "u")
        _run(both, "both")
        _run(unknown, "unknown")
        table = lambda s: (s / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes()  # noqa: E731
        assert table(both) == table(unknown)
        key = lambda s: json.loads((s / "bgc_annotate" / "cache" / ANNOTATOR / "manifest.json").read_text())["cache_key"]  # noqa: E731
        assert key(both) == key(unknown)
        # a re-run under the other host context of the same tree searches nothing; a narrower one is another search (other partitions)
        installed.calls = []
        _run(both, "unknown")
        assert installed.calls == []
        _run(both, "plant")
        assert installed.calls == [("plant",)]
        assert json.loads((both / "bgc_annotate" / "cache" / ANNOTATOR / "manifest.json").read_text())["cache_key"] != key(unknown)

    def test_the_host_context_reaches_the_annotator_through_its_options_only(self, tmp_path, installed):
        sample = _tree(tmp_path)
        scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
        seen: list[Any] = []

        class Spy(Phibase):
            def describe(self, context):
                seen.append(dict(context.options))
                return super().describe(context)

        run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [Spy()], cpus=2, host_context="animal")
        assert seen == [{"host_context": "animal"}]

    def test_the_summary_counts_genes_by_polarity_and_never_claims_e1(self, annotated):
        sample, report = annotated
        summary = report.metadata["annotator_summaries"][ANNOTATOR]
        assert summary["genes"] == 8 and summary["genes_with_hit"] == 7
        assert summary["genes_with_positive_claim"] == 7 and summary["genes_with_tested_negative"] == 4 and summary["genes_with_positive_and_negative"] == 4
        assert summary["genes_with_e2"] == 1 and summary["e1"].startswith("not claimed")
        assert summary["by_phenotype_class"]["other_lethal"] == {"gene_rows": 1, "genes": 1}
        assert summary["rows_without_virulence_phenotype"] == 1
        assert sum(summary["level_hints"].values()) == summary["rows"]["gene_rows"] == len(_table(sample))
        assert summary["databases"]["plant"]["release_tag"] == RELEASE_TAG and summary["thresholds"]["measurement"]["id"] == "1"
        assert summary["taxon_relation"]["genome_taxon"]["taxid"] == 20
        assert summary["diamond"]["proteins_searched_now"] == 8 and summary["diamond"]["options"] == list(annotator.search_options())


class TestTheReadingKey:
    def test_a_new_floor_reads_the_kept_tables_again_and_runs_no_search(self, tmp_path, installed, monkeypatch):
        sample = _tree(tmp_path)
        _run(sample)
        assert installed.calls == [("plant", "animal")]
        manifest = lambda: json.loads((sample / "bgc_annotate" / "cache" / ANNOTATOR / "manifest.json").read_text())  # noqa: E731
        first = manifest()
        assert "reading_key" in first and set(first["reading_parameters"]) == {"rules", "phenotypes", "rows_version", "vocabulary_version", "refs_sha256", "taxon_relation"}
        assert "rules" not in first["parameters"] and set(first["parameters"]) == {"diamond_options", "partitions", "builder_version"}
        table = (sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes()
        assert ("plant", "loss_of_pathogenicity", "same_genus", "E4") in _claims(sample, "SYN_001")
        # the PI (or a later measurement) gives a strong phenotype in the genome's genus an E3 floor of 0.30, under SYN_001's 0.92
        import copy

        section = dict(TOOL_DEFAULTS["bgc_annotate"])
        floors = copy.deepcopy(section["phibase"]["floors"])
        floors["plant"]["strong"]["same_genus"]["e3"] = {"identity": 0.30, "coverage": 0.50, "bitscore": 0.0}
        monkeypatch.setitem(TOOL_DEFAULTS, "bgc_annotate", {**section, "phibase": {**section["phibase"], "floors": floors}})
        report = _run(sample)
        again = manifest()
        assert installed.calls == [("plant", "animal")], "DIAMOND ran again"
        assert again["cache_key"] == first["cache_key"] and again["reading_key"] != first["reading_key"]
        assert ("plant", "loss_of_pathogenicity", "same_genus", "E3") in _claims(sample, "SYN_001")
        cache = report.metadata["cache"][ANNOTATOR]
        assert (cache["chunks_reread"], cache["chunks_run"], cache["proteins_reread"]) == (1, 0, 8)
        # and back: the same floors give the same bytes
        monkeypatch.setitem(TOOL_DEFAULTS, "bgc_annotate", section)
        _run(sample)
        assert installed.calls == [("plant", "animal")] and (sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes() == table

    def test_another_genome_taxon_re_reads_and_a_missing_table_fails_the_re_read(self, tmp_path, installed):
        sample = _tree(tmp_path)
        _run(sample)
        report_path = sample / step_reports.BGC_MINING_REPORT
        data = json.loads(report_path.read_text())
        data["tax_id"] = "taxon:52"  # Secundus delta: not the genus of any pathogen here
        report_path.write_text(json.dumps(data), encoding="utf-8")
        _run(sample)
        assert installed.calls == [("plant", "animal")]
        assert {r["qualifiers"]["same_genus"] for r in _table(sample)} == {False, None}  # the verdict was re-read against the other genome
        assert {r["qualifiers"]["accession"] for r in _table(sample) if r["level_hint"] == "E2"} == {"P00007"}  # a copy is E2 whatever the genus
        raw = sample / "bgc_annotate" / "raw" / ANNOTATOR
        (chunk,) = list(raw.iterdir())
        (chunk / "diamond_phibase_animal.tsv").unlink()
        data["tax_id"] = "taxon:20"
        report_path.write_text(json.dumps(data), encoding="utf-8")
        failed = _run(sample)  # the re-read fails on the missing table: recorded, the chunk and its other table stay
        runs = [r for r in failed.tool_runs if r.annotator == ANNOTATOR]
        assert runs and all(r.status == "failed" for r in runs) and "diamond_phibase_animal.tsv" in json.dumps([r.model_dump(mode="json") for r in runs])
        assert (chunk / "diamond_phibase_plant.tsv").is_file()


# --------------------------------------------------------------------------------------------------------------------
# A virulence phenotype is not a function


class TestKeptApartFromFunction:
    def test_phi_hit_never_informs_a_level_and_the_registry_and_the_vocabulary_agree(self):
        res = rc.load_resources()
        assert "phi_hit" in res.policies["never_informs_level"]["feature_types"]
        assert ANNOTATOR in ANNOTATORS and ANNOTATOR in default_annotator_names() and ANNOTATOR not in vocabulary().unbuilt_annotators
        assert vocabulary().annotators[ANNOTATOR] == {"card": "T679", "default": True}
        assert Phibase.required_tools == ("phibase", "taxdump") and annotator_tools([ANNOTATOR]) == ["phibase", "taxdump"]

    def test_a_gene_keeps_its_role_level_class_ec_and_product_when_phi_hit_rows_are_added(self, annotated):
        """The rows the annotator really wrote (E2 and E4, positive and negative) are added to a gene that has a characterized-reference E1 hit with an EC: nothing
        of its functional annotation moves."""
        sample, _ = annotated
        phi = [
            ev(ANNOTATOR, "phi_hit", row["feature_id"], "G1", level_hint=row["level_hint"], qualifiers=row["qualifiers"], identity=float(row["identity"]))
            for row in [*_rows(sample, "SYN_001"), *_rows(sample, "SYN_006")]
        ]
        assert {r.level_hint for r in phi} == {"E2", "E4"}
        function = [
            ev(
                "reference_homology", "ref_hit", "swissprot_fungi:Q00001", "G1", level_hint="E1", identity=0.9, q_coverage=0.95, t_coverage=0.95,
                db_name="swissprot_fungi", db_version="1",
                qualifiers={"database": "swissprot_fungi", "name": "Cytochrome P450 monooxygenase", "e1_candidate": True, "experimental": True, "experimental_activity": True, "ec": ["1.14.14.1"],
                            "ec_transferable": ["1.14.14.1"], "mibig_category": [], "mite_reaction": []},
            )
        ]
        runs = [*ALL_DONE, done(ANNOTATOR)]
        without = run(function, tool_runs=runs).genes[0].model_dump(mode="json")
        with_phi = run([*function, *phi], tool_runs=runs).genes[0].model_dump(mode="json")
        for field in ("evidence_ids", "summary"):
            without.pop(field), with_phi.pop(field)
        # T686: the rows put the gene on the virulence axis, a property BESIDE the role (policy P19); nothing else of the gene moves
        # (the planted E2 row is `supported` under the default host: the shipped release gate is open for every host once T688's measurement 3 is recorded, 2026-11-07)
        assert with_phi.pop("virulence")["association"] == "supported" and without.pop("virulence")["association"] == "none"
        # T826 (P19 role_move): a gene whose association is `supported` takes the role virulence over the roles of the policy's list: the role is the one thing that moves
        # (here from other_cellular, P20 step 4d: the reference is no enzyme's); level, class, EC and product stay
        assert (without.pop("role"), with_phi.pop("role")) == ("other_cellular", "virulence")
        assert with_phi == without
        assert without["level"] == "E1"
        # and a gene with phi_hit rows alone has no function evidence: its level is E5 as a gene with no evidence has; T826 (P19 role_move): its `supported` association gives the role virulence, a role a gene
        # with no level can have (the rows inform no level)
        alone = run(phi, tool_runs=runs).genes[0]
        assert (alone.role, alone.level, alone.protein_class) == ("virulence", "E5", None) and alone.virulence.association == "supported"

    def test_no_function_reader_names_the_type(self):
        """No module that gives a protein class, a reaction class, an EC number, a reference-derived class or a product name reads ``phi_hit`` or the annotator."""
        for module in ("ec_consensus.py", "naming.py", "product_names.py", "reference_class.py", "syntenic_ortholog.py", "mibig_entry_similarity.py", "funbgcs_entry_similarity.py"):
            text = (SRC / "bgc_annotate" / module).read_text(encoding="utf-8")
            assert "phi_hit" not in text and "phibase" not in text.lower(), module
        for resource in (SRC / "resources" / "annotation_class_map.yaml", *(SRC / "resources" / "naming").glob("*.yaml")):
            assert "phi_hit" not in resource.read_text(encoding="utf-8"), resource.name
        # the annotator itself imports no EC, class, naming or reconciliation machinery
        imports = [line for line in (SRC / "bgc_annotate" / "phibase.py").read_text(encoding="utf-8").splitlines() if re.match(r"(from|import) ", line)]
        assert imports and not [line for line in imports if re.search(r"ec_nomenclature|ec_consensus|product_names|naming|reference_class|reconcile|syntenic|refhits_claims", line)]

    def test_reference_homology_still_does_not_search_phi_base(self):
        from funsuite_bgc_np import refhits_db

        assert [source.key for source in refhits_db.SOURCES] == ["mibig", "mite", "swissprot_fungi", "funbgcs"]


# --------------------------------------------------------------------------------------------------------------------
# The standalone command


class TestTheStandaloneCommand:
    def test_it_writes_one_line_per_claim_and_the_partitions_it_searched(self, tmp_path, installed):
        out = tmp_path / "out"
        proteins = [(KEYS[tag], PROTEINS[tag]) for tag in ("SYN_001", "SYN_002", "SYN_007")]
        record = run_phibase(proteins, out, 2, fresh_limit(), host_context="plant", identities={KEYS["SYN_001"]: (("SYN_001",), ("BGC_A",))}, sample_taxon=GENOME, search=installed())
        assert record["partitions_searched"] == ["plant"] and record["partitions_not_searched"]["animal"].startswith("host context is plant;")
        assert record["queries"] == 3 and record["queries_with_hit"] == 2 and record["rows"] == 6 and record["level_hints"] == {"E4": 6}
        assert record["genome_taxon"]["taxid"] == 20 and record["databases"][0]["release_tag"] == RELEASE_TAG
        assert installed.calls == [("plant",)]
        with open(out / "phibase.tsv", encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle, delimiter="\t"))
        assert len(rows) == 6 and rows[0]["locus_tags"] == "SYN_001" and rows[0]["bgc_ids"] == "BGC_A" and rows[0]["level_hint"] == "E4"
        assert rows[0]["polarity"] == "positive" and rows[0]["partition"] == "phibase_plant" and rows[0]["release"] == RELEASE_TAG
        assert (out / "raw" / "diamond_phibase_plant.tsv").is_file() and not (out / "raw" / "diamond_phibase_animal.tsv").exists()
        assert json.loads((out / "phibase.json").read_text(encoding="utf-8")) == record

    def test_a_search_with_no_genome_taxon_gives_no_genus_verdict(self, tmp_path, installed):
        record = run_phibase([(KEYS["SYN_001"], PROTEINS["SYN_001"])], tmp_path / "o", 1, fresh_limit(), host_context="unknown", search=installed())
        assert record["genome_taxon"] is None and "E2" not in record["level_hints"]

    def test_the_command_is_wired_like_the_other_standalone_searches(self):
        parser = build_parser()
        args = parser.parse_args(["phibase", "--fasta", "x.faa", "-o", "out", "--host-context", "animal", "--organism", "Fusarium graminearum", "--cpus", "2"])
        assert (args.host_context, args.organism, args.tax_id, args.cpus) == ("animal", "Fusarium graminearum", None, 2)
        assert args.timeout_min == TOOL_TIMEOUTS_MIN["phibase"]
        assert parser.parse_args(["phibase", "results/S1"]).host_context == "unknown"
        with pytest.raises(SystemExit):
            parser.parse_args(["phibase", "results/S1", "--host-context", "mars"])


# --------------------------------------------------------------------------------------------------------------------
# The real DIAMOND on the installed asset (integration tier: needs `funsuite setup --tools phibase` and DIAMOND)


@pytest.mark.integration
def test_the_installed_partitions_find_a_planted_protein_with_the_real_diamond(tmp_path):
    from funsuite_bgc_np.setup_tools import check_tool_health

    health = check_tool_health("phibase")
    if not health["ready"]:
        pytest.skip("PHI-base is not installed: " + "; ".join(health["errors"]))
    root = pdb.phibase_root()
    first = next(iter(SeqIO.parse(str(root / "phibase_plant.faa"), "fasta")))
    out = tmp_path / "out"
    record = run_phibase([(first.id, str(first.seq))], out, 2, fresh_limit(), host_context="plant")
    assert record["partitions_searched"] == ["plant"] and record["queries_with_hit"] == 1 and "E1" not in record["level_hints"]
    with open(out / "phibase.tsv", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    own = [r for r in rows if r["accession"] == first.id]
    assert own and all(float(r["identity"]) == 1.0 and r["rank"] == "1" and r["partition"] == "phibase_plant" for r in own)
    assert {r["level_hint"] for r in own} <= {"E3", "E4"}, "no genome was named, so no genus verdict and no E2"
