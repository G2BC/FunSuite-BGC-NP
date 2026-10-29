"""T538: the calibration of the TCDB transporter floors (``tests/benchmark/tcdb_floor_calibration.py``, ``bgc_annotate/tcdb_calibration.py``
and the record ``resources/tcdb/floor_calibration.json``).

The maintainer script's gold-set rules, hold-out and statistics are pinned here on SYNTHETIC data (one entry per case, each saying what it is);
the DIAMOND search of the maintainer's run is not repeated (it needs the installed TCDB and the pinned Swiss-Prot file). What the committed
record says is tested as a record: its layout, its internal consistency, the choice the rule makes on its own grid, and that
``TOOL_DEFAULTS["bgc_annotate"]`` holds the floors it chose.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from funsuite_bgc_np.bgc_annotate import tcdb, tcdb_calibration as cal
from funsuite_bgc_np.defaults import TOOL_DEFAULTS

SCRIPT = Path(__file__).resolve().parent / "benchmark" / "tcdb_floor_calibration.py"

#: The floors in force before T538 (T274's identity and query coverage, T485's target coverage).
PRE_T538 = {"identity": 0.25, "q_coverage": 0.60, "t_coverage": 0.40}


@pytest.fixture(scope="module")
def script():
    spec = importlib.util.spec_from_file_location("tcdb_floor_calibration_script", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


OBO = """format-version: 1.2
data-version: releases/test

[Term]
id: GO:0003674
name: molecular_function
namespace: molecular_function

[Term]
id: GO:0008150
name: biological_process
namespace: biological_process

[Term]
id: GO:0005215
name: transporter activity
namespace: molecular_function
is_a: GO:0003674 ! molecular_function

[Term]
id: GO:0022857
name: transmembrane transporter activity
namespace: molecular_function
is_a: GO:0005215 ! transporter activity

[Term]
id: GO:0003824
name: catalytic activity
namespace: molecular_function
is_a: GO:0003674 ! molecular_function

[Term]
id: GO:0016491
name: oxidoreductase activity
namespace: molecular_function
is_a: GO:0003824 ! catalytic activity

[Term]
id: GO:0140110
name: transcription regulator activity
namespace: molecular_function
is_a: GO:0003674 ! molecular_function

[Term]
id: GO:0005198
name: structural molecule activity
namespace: molecular_function
is_a: GO:0003674 ! molecular_function

[Term]
id: GO:0051234
name: establishment of localization
namespace: biological_process
is_a: GO:0008150 ! biological_process

[Term]
id: GO:0006810
name: transport
namespace: biological_process
is_a: GO:0051234 ! establishment of localization

[Term]
id: GO:0055085
name: transmembrane transport
namespace: biological_process
is_a: GO:0006810 ! transport

[Term]
id: GO:0015031
name: protein transport
namespace: biological_process
is_a: GO:0006810 ! transport

[Term]
id: GO:0071806
name: protein transmembrane transport
namespace: biological_process
is_a: GO:0015031 ! protein transport
is_a: GO:0055085 ! transmembrane transport

[Term]
id: GO:0006913
name: nucleocytoplasmic transport
namespace: biological_process
is_a: GO:0006810 ! transport
"""

FAMILY_NAMES = {
    "2.A.1": "The Major Facilitator Superfamily (MFS)",
    "3.A.1": "The ATP-binding Cassette (ABC) Superfamily",
    "3.A.20": "The Peroxisomal Protein Importer (PPI) Family",
    "1.C.24": "The Pediocin (Pediocin) Family",
}
SEQUENCE = "MKLLAVAVVAAAAGSLSAQQ" * 4


def entry(
    accession: str,
    *,
    name: str = "A test protein",
    tcdb: tuple[str, ...] = (),
    go: tuple[tuple[str, str, str], ...] = (),
    keywords: str = "",
    ec: str | None = None,
    ec_evidence: str = "ECO:0000269|PubMed:1",
    catalytic: str | None = None,
    transmem: int = 0,
    fragment: bool = False,
    sequence: str = SEQUENCE,
    lineage: str = "Eukaryota; Fungi; Dikarya; Ascomycota; Pezizomycotina; Eurotiomycetes;",
    function: str | None = None,
    second_accession: str | None = None,
) -> str:
    lines = [
        f"ID   {accession}_TEST      Reviewed;         {len(sequence)} AA.",
        f"AC   {accession};" + (f" {second_accession};" if second_accession else ""),
        "DE   RecName: Full=" + name + (f"; EC={ec} {{{ec_evidence}}}" if ec else "") + ";",
    ]
    if fragment:
        lines.append("DE   Flags: Fragment;")
    lines += ["OS   Aspergillus testus.", f"OC   {lineage}", "OX   NCBI_TaxID=1;"]
    if function:
        lines.append(f"CC   -!- FUNCTION: {function}")
    if catalytic:
        lines.append(f"CC   -!- CATALYTIC ACTIVITY: Reaction=A = B; {{{catalytic}}};")
    for tc in tcdb:
        lines.append(f"DR   TCDB; {tc}; the family.")
    for term, aspect, evidence in go:
        lines.append(f"DR   GO; {term}; {aspect}:something; {evidence}:XX.")
    if keywords:
        lines.append(f"KW   {keywords}.")
    for index in range(transmem):
        lines += [f"FT   TRANSMEM        {10 + 25 * index}..{30 + 25 * index}", '''FT                   /note="Helical"''']
    lines += [f"SQ   SEQUENCE   {len(sequence)} AA;  1000 MW;  0000000000000000 CRC64;", f"     {sequence}", "//"]
    return "\n".join(lines) + "\n"


def flat_file(*entries: str) -> list[str]:
    return "".join(entries).splitlines(keepends=True)


CASES = {
    "P_TCDB_MFS": entry("PA0001", tcdb=("2.A.1.2.37",), transmem=12),
    "P_TCDB_ABC_TWO": entry("PA0002", tcdb=("3.A.1.205.1", "9.A.1.1.1")),
    "P_MACHINERY": entry("PM0001", tcdb=("3.A.20.1.1",)),
    "P_GO_EXP": entry("PG0001", go=(("GO:0022857", "F", "IDA"),), transmem=6),
    "P_GO_EXP_PROCESS": entry("PG0002", go=(("GO:0055085", "P", "IMP"),)),
    "X_GO_IEA": entry("XG0001", go=(("GO:0022857", "F", "IEA"),), ec="1.1.1.1"),
    "X_GO_PROTEIN_TRANSPORT": entry("XG0002", go=(("GO:0071806", "P", "IDA"),)),
    "X_GO_IPI": entry("XG0003", go=(("GO:0022857", "F", "IPI"),)),
    "X_TCDB_TOXIN": entry("XT0001", tcdb=("1.C.24.1.1",), ec="3.1.1.1"),
    "N_EC": entry("NE0001", ec="1.1.1.1", transmem=1),
    "N_EC_INFERRED": entry("NE0002", ec="1.1.1.2", ec_evidence="ECO:0000250"),
    "N_CATALYTIC_COMMENT": entry("NC0001", catalytic="ECO:0000269|PubMed:2"),
    "N_GO_FUNCTION": entry("NF0001", go=(("GO:0016491", "F", "IDA"),)),
    "N_GO_REGULATOR": entry("NF0002", go=(("GO:0140110", "F", "IMP"),)),
    "N_GO_FUNCTION_IEA": entry("NF0003", go=(("GO:0016491", "F", "IEA"),)),
    "N_CLUSTER_ENZYME": entry("NK0001", ec="1.14.14.1", function="Cytochrome P450 monooxygenase; part of the gene cluster that mediates the biosynthesis of x."),
    "X_NEG_TRANSPORT_KW": entry("XK0001", ec="1.1.1.1", keywords="Transport"),
    "X_NEG_CHANNEL_KW": entry("XK0002", ec="1.1.1.1", keywords="Ion channel; Membrane"),
    "X_NEG_TRANSPORT_GO": entry("XK0003", ec="1.1.1.1", go=(("GO:0006810", "P", "IEA"),)),
    "X_NEG_NAME": entry("XK0004", ec="1.1.1.1", name="Putative amino acid permease"),
    "X_NEG_EC7": entry("XK0005", ec="7.2.2.10"),
    "X_NEG_TCDB_OTHER": entry("XK0006", ec="1.1.1.1", tcdb=("8.A.1.1.1",)),
    "X_FRAGMENT": entry("XF0001", ec="1.1.1.1", fragment=True),
    "X_SHORT": entry("XS0001", ec="1.1.1.1", sequence="MKLLA"),
    "X_NO_FUNCTION": entry("XN0001"),
    "C_CURATED": entry("PC0001", keywords="Membrane; Transport; Transmembrane", go=(("GO:0022857", "F", "IEA"),), transmem=12),
    "C_CURATED_PROCESS": entry("PC0002", keywords="Ion transport", go=(("GO:0055085", "P", "IEA"),), transmem=6),
    "X_CURATED_YEAST": entry("XC0001", keywords="Transport", go=(("GO:0022857", "F", "IEA"),), transmem=12, lineage="Eukaryota; Fungi; Dikarya; Ascomycota; Saccharomycotina;"),
    "X_CURATED_NO_HELIX": entry("XC0002", keywords="Transport", go=(("GO:0022857", "F", "IEA"),)),
    "X_CURATED_NO_KEYWORD": entry("XC0003", go=(("GO:0022857", "F", "IEA"),), transmem=12),
    "X_CURATED_PROTEIN_TRANSPORT": entry("XC0004", keywords="Protein transport", go=(("GO:0071806", "P", "IEA"),), transmem=3),
    "X_CURATED_ENZYME": entry("XC0005", keywords="Transport", go=(("GO:0022857", "F", "IEA"),), transmem=3, ec="1.1.1.1"),
}


@pytest.fixture(scope="module")
def gold(script):
    go = script.GoIndex(OBO)
    entries = list(script.parse_entries(flat_file(*CASES.values())))
    rows, left_out = script.build_gold(entries, go, FAMILY_NAMES)
    return {g.accession: g for g in rows}, left_out


class TestGoldSet:
    def test_each_case_lands_where_it_says(self, gold):
        proteins, _ = gold
        roles = {accession: protein.role for accession, protein in proteins.items()}
        assert roles == {
            "PA0001": "tcdb_listed",
            "PA0002": "tcdb_listed",
            "PM0001": "tcdb_machinery",
            "PG0001": "go_experimental",
            "PG0002": "go_experimental",
            "NE0001": "negative",
            "NC0001": "negative",
            "NF0001": "negative",
            "NF0002": "negative",
            "NK0001": "negative",
            "PC0001": "curated_similarity",
            "PC0002": "curated_similarity",
        }

    def test_the_cases_that_are_in_no_set_say_why(self, script, gold):
        _, left_out = gold
        assert left_out["a fragment or under 50 residues"] == 2  # the fragment and the 5-residue one
        assert left_out["a TCDB cross-reference outside 1.A, 1.B, 2.A and 3.A"] == 2  # a toxin of 1.C and an accessory factor of 8.A
        assert left_out["a keyword naming transport"] == 2
        assert left_out["a GO term below transport"] == 9  # four of the negatives' cases and the five curated-looking ones that fail a condition
        assert left_out["a protein name that says transporter"] == 1
        assert left_out["an EC number of class 7 (translocases)"] == 1
        assert left_out["no experimentally evidenced function"] >= 3  # inferred EC, IEA GO function, an entry with none

    def test_the_curated_stratum_needs_the_clade_the_keyword_the_helix_and_no_enzyme_evidence(self, gold):
        proteins, _ = gold
        assert {a for a, p in proteins.items() if p.role == "curated_similarity"} == {"PC0001", "PC0002"}
        for rejected in ("XC0001", "XC0002", "XC0003", "XC0004", "XC0005"):  # yeast, no helix, no keyword, protein transport, an experimental EC
            assert rejected not in proteins
        assert proteins["PC0001"].target and proteins["PC0002"].target  # Pezizomycotina with a helix
        assert not proteins["PC0001"].in_gate and not proteins["PC0001"].positive

    def test_a_transport_term_without_an_experiment_makes_no_positive_and_no_negative(self, gold):
        proteins, _ = gold
        assert "XG0001" not in proteins  # GO IEA transport, with an experimentally evidenced EC: not a clean negative either
        assert "XG0003" not in proteins  # IPI is no experiment for what a protein does
        assert "XG0002" not in proteins  # protein transport is no solute transport: and a transport GO term, so no negative

    def test_tcdb_families_and_subfamilies_are_the_first_three_and_four_components(self, gold):
        proteins, _ = gold
        abc = proteins["PA0002"]
        assert abc.families == {"3.A.1", "9.A"[:0] + "9.A.1"}
        assert abc.subfamilies == {"3.A.1.205", "9.A.1.1"}
        assert proteins["PA0001"].families == {"2.A.1"}

    def test_strata_are_read_from_the_entry(self, gold):
        proteins, _ = gold
        assert proteins["PA0001"].transmem == 12 and proteins["NE0001"].transmem == 1 and proteins["NF0001"].transmem == 0
        assert proteins["NK0001"].cluster_enzyme and not proteins["NE0001"].cluster_enzyme
        assert proteins["PA0001"].clade == "Pezizomycotina"

    def test_machinery_is_no_positive_of_the_gate(self, gold):
        proteins, _ = gold
        assert not proteins["PM0001"].positive and proteins["PA0001"].positive and proteins["PG0001"].positive
        assert not proteins["NE0001"].positive

    def test_the_clade_comes_from_the_lineage(self, script):
        for lineage, clade in (
            ("Eukaryota; Fungi; Dikarya; Ascomycota; Saccharomycotina;", "Saccharomycotina"),
            ("Eukaryota; Fungi; Dikarya; Basidiomycota;", "Basidiomycota"),
            ("Eukaryota; Fungi; Mucoromycota;", "other"),
        ):
            (parsed,) = script.parse_entries(flat_file(entry("PL0001", lineage=lineage)))
            assert parsed.clade == clade

    def test_every_accession_of_the_entry_is_one_of_its_own(self, script):
        (parsed,) = script.parse_entries(flat_file(entry("PA0001", second_accession="Q99999")))
        assert parsed.accessions == ["PA0001", "Q99999"]


def hit(query: str, target: str, pident: float, q: float, t: float, bits: float = 100.0, evalue: float = 1e-20) -> dict:
    return {"qseqid": query, "sseqid": target, "pident": pident, "qcovhsp": q * 100, "scovhsp": t * 100, "bitscore": bits, "evalue": evalue}


class TestHoldOutAndBestHit:
    def proteins(self, script):
        return {"Q1": script.GoldProtein("Q1", "Q1_TEST", "tcdb_listed", "Pezizomycotina", SEQUENCE, ["Q1", "Q1B"], ["2.A.1.2.37"], 12, False, "x")}

    def test_the_own_accession_and_the_near_copies_are_dropped(self, script):
        hits = [
            hit("Q1", "2.A.1.2.37|Q1", 100.0, 1, 1, 500),  # itself
            hit("Q1", "2.A.1.2.38|Q1B", 100.0, 1, 1, 499),  # another of its accessions
            hit("Q1", "2.A.1.2.39|R9", 96.0, 1, 1, 400),  # a near copy
            hit("Q1", "2.A.1.3.1|R8", 95.0, 1, 1, 300),  # exactly the cut: dropped (>=)
            hit("Q1", "2.A.1.4.1|R7", 94.9, 0.9, 0.9, 200),
        ]
        kept = script.holdout_hits(hits, self.proteins(script), 95.0)
        assert [h["sseqid"] for h in kept["Q1"]] == ["2.A.1.4.1|R7"]

    def test_the_own_hold_out_keeps_the_near_copies(self, script):
        hits = [hit("Q1", "2.A.1.2.37|Q1", 100.0, 1, 1, 500), hit("Q1", "2.A.1.2.39|R9", 99.0, 1, 1, 400)]
        assert [h["sseqid"] for h in script.holdout_hits(hits, self.proteins(script), None)["Q1"]] == ["2.A.1.2.39|R9"]

    def test_the_first_ten_targets_left_are_the_hits(self, script):
        hits = [hit("Q1", f"2.A.1.{i}.1|R{i}", 40.0, 1, 1, 200 - i) for i in range(1, 30)]
        assert len(script.holdout_hits(hits, self.proteins(script), 95.0)["Q1"]) == script.KEEP_TARGETS

    def test_the_best_hit_is_the_annotators_rule(self, script):
        hits = [
            hit("Q1", "2.A.1.9.1|Z", 30.0, 0.9, 0.9, bits=150, evalue=1e-30),
            hit("Q1", "2.A.1.1.1|B", 31.0, 0.8, 0.8, bits=150, evalue=1e-30),  # same score and E-value: the lower id wins
            hit("Q1", "3.A.1.1.1|C", 50.0, 0.99, 0.99, bits=140, evalue=1e-40),  # a lower bit score never wins on E-value
        ]
        best = script.best_hit(hits)
        assert best["tc"] == "2.A.1.1.1" and best["family"] == "2.A.1" and best["subfamily"] == "2.A.1.1" and best["tc_class"] == "2"
        assert best["identity"] == 0.31 and best["q_coverage"] == 0.8
        assert script.best_hit([]) is None


class TestCalledAndConfusion:
    def best(self, script, tc="2.A.4.5.5", identity=0.388, q=0.547, t=0.728):
        return script.best_hit([hit("Q", f"{tc}|A", identity * 100, q, t)])

    def test_the_card_case_misses_today_floors_and_passes_a_lower_query_floor(self, script):
        afua_6g00440 = self.best(script)  # the Af293 cation diffusion facilitator, 2.A.4
        assert not script.called(afua_6g00440, 0.25, 0.60, 0.40)
        assert script.called(afua_6g00440, 0.25, 0.50, 0.40)

    def test_a_floor_is_inclusive(self, script):
        assert script.called(self.best(script, identity=0.25, q=0.60, t=0.40), 0.25, 0.60, 0.40)
        assert not script.called(self.best(script, identity=0.2499, q=0.60, t=0.40), 0.25, 0.60, 0.40)

    def test_accessory_factors_are_no_transporter_call_and_no_hit_is_none(self, script):
        assert not script.called(self.best(script, tc="8.A.11.1.1", identity=0.9, q=1, t=1), 0.25, 0.6, 0.4)
        assert script.reaches(self.best(script, tc="8.A.11.1.1", identity=0.9, q=1, t=1), 0.25, 0.6, 0.4)  # the annotator writes the row
        assert not script.called(None, 0.0, 0.0, 0.0)
        for tc_class in ("1", "2", "3", "4", "5", "9"):
            assert script.called(self.best(script, tc=f"{tc_class}.A.1.1.1", identity=0.9, q=1, t=1), 0.25, 0.6, 0.4)

    def gold(self, script):
        def protein(accession, role, tm=0, tc=()):
            return script.GoldProtein(accession, accession, role, "Pezizomycotina", SEQUENCE, [accession], list(tc), tm, False, "x")

        return [
            protein("P1", "tcdb_listed", 12, ("2.A.1.2.3",)),
            protein("P2", "tcdb_listed", 0, ("2.A.1.2.3",)),
            protein("P3", "go_experimental", 6),
            protein("N1", "negative", 1),
            protein("N2", "negative", 0),
            protein("N3", "negative", 0),
            protein("C1", "curated_similarity", 8),  # a stratum: in no count of the gate, a target-clade transporter
        ]

    def test_the_counts_by_hand(self, script):
        best = {
            "P1": self.best(script, tc="2.A.1.2.9", identity=0.5, q=0.9, t=0.9),  # called, family right
            "P2": self.best(script, tc="3.A.1.1.1", identity=0.5, q=0.9, t=0.9),  # called, family wrong
            "P3": self.best(script, identity=0.3, q=0.4, t=0.9),  # missed on the query floor
            "N1": self.best(script, tc="2.A.57.3.3", identity=0.3, q=0.8, t=0.57),  # a false call, with a helix
            "N2": None,
            "N3": self.best(script, identity=0.3, q=0.8, t=0.1),  # below the target floor
        }
        gate = [g for g in self.gold(script) if g.in_gate]
        c = script.confusion(gate, best, (0.25, 0.60, 0.40))
        assert (c["tp"], c["fn"], c["fp"], c["tn"]) == (2, 1, 1, 2)
        assert (c["tp_tm"], c["fn_tm"], c["fp_tm"], c["tn_tm"]) == (1, 1, 1, 0)  # P1 (12 helices), P3 (6), N1 (1)
        assert (c["family_called"], c["family_right"]) == (2, 1)
        stats = script.statistics(c)
        assert stats["sensitivity"]["estimate"] == round(2 / 3, 6) and stats["ppv"]["estimate"] == round(2 / 3, 6)
        assert stats["ppv_with_tm"]["successes"] == 1 and stats["ppv_with_tm"]["n"] == 2

    def test_the_vectorised_grid_is_the_scalar_one(self, script):
        pytest.importorskip("numpy")
        proteins = self.gold(script)
        best = {
            "P1": self.best(script, tc="2.A.1.2.9", identity=0.5, q=0.9, t=0.9),
            "P2": self.best(script, tc="3.A.1.1.1", identity=0.26, q=0.61, t=0.41),
            "P3": self.best(script, identity=0.3, q=0.4, t=0.9),
            "N1": self.best(script, tc="2.A.57.3.3", identity=0.3, q=0.8, t=0.57),
            "N2": None,
            "N3": self.best(script, tc="8.A.1.1.1", identity=0.9, q=1, t=1),
            "C1": self.best(script, identity=0.3, q=0.5, t=0.5),
        }
        clusters = {p.accession: i for i, p in enumerate(proteins)}
        arrays = script.arrays_of(proteins, best, clusters)
        floors = script.grid_floors()
        counts = script.point_counts(script.stat_columns(arrays, arrays.call_matrix(floors)))
        gate = [g for g in proteins if g.in_gate]
        targets = [g for g in proteins if g.target]
        assert [g.accession for g in targets] == ["P1", "P3", "C1"]  # the target clade's transporters with a helix (P2 has none)
        for floor, vector in zip(floors, counts, strict=True):
            scalar = script.confusion(gate, best, floor)
            assert {k: vector[k] for k in ("tp", "fn", "fp", "tn", "tp_tm", "fn_tm", "fp_tm", "tn_tm")} == {
                k: scalar[k] for k in ("tp", "fn", "fp", "tn", "tp_tm", "fn_tm", "fp_tm", "tn_tm")
            }, floor
            hit = sum(1 for g in targets if script.called(best[g.accession], *floor))
            assert (vector["target_tp"], vector["target_fn"]) == (hit, len(targets) - hit), floor

    def test_a_curated_protein_is_in_no_count_of_the_gate(self, script):
        proteins = self.gold(script)
        curated = next(g for g in proteins if g.role == "curated_similarity")
        assert not curated.in_gate and not curated.positive and curated.target


class TestTheRule:
    @staticmethod
    def grid(rows):
        """``rows``: ``(floors, target_tp, target_fn, tp_tm, fp_tm)`` -> the record's points."""
        points = []
        for floors, target_tp, target_fn, tp_tm, fp_tm in rows:
            points.append(
                {
                    "floors": dict(zip(cal.FLOOR_KEYS, floors, strict=True)),
                    "counts": {
                        "tp": tp_tm, "fn": 0, "fp": fp_tm, "tn": 0, "tp_tm": tp_tm, "fn_tm": 0, "fp_tm": fp_tm, "tn_tm": 0,
                        "target_tp": target_tp, "target_fn": target_fn,
                    },
                }
            )
        return points

    def test_the_most_precise_point_among_those_that_reach_the_recall_target(self):
        points = self.grid(
            [
                ((0.25, 0.60, 0.40), 95, 5, 80, 20),  # the provisional point: recall 0.95, precision 0.80
                ((0.20, 0.40, 0.40), 99, 1, 80, 30),  # recall 0.99, precision 0.727
                ((0.20, 0.40, 0.30), 100, 0, 80, 40),  # recall 1.00, precision 0.667
                ((0.25, 0.60, 0.60), 90, 10, 80, 5),  # the most precise point, but it misses 10 % of the transporters
            ]
        )
        assert cal.choose_floors(points, 0.99) == {"identity": 0.20, "q_coverage": 0.40, "t_coverage": 0.40}
        assert cal.choose_floors(points, 0.95) == {"identity": 0.25, "q_coverage": 0.60, "t_coverage": 0.40}
        assert cal.choose_floors(points, 1.0) == {"identity": 0.20, "q_coverage": 0.40, "t_coverage": 0.30}

    def test_the_default_target_is_the_one_the_record_states(self):
        assert cal.TARGET_RECALL == 0.99 and cal.PRECISION_TIE == 0.005

    def test_a_tie_in_precision_goes_to_the_higher_recall(self):
        points = self.grid(
            [
                ((0.25, 0.50, 0.40), 99, 1, 80, 20),  # precision 0.800
                ((0.20, 0.40, 0.40), 100, 0, 800, 202),  # precision 0.798: within the 0.005 tie of 0.800, recall 1.0
                ((0.20, 0.30, 0.40), 100, 0, 800, 230),  # precision 0.777: out of the tie
            ]
        )
        assert cal.choose_floors(points, 0.99) == {"identity": 0.20, "q_coverage": 0.40, "t_coverage": 0.40}

    def test_equal_in_everything_goes_to_the_higher_floors(self):
        points = self.grid([((0.20, 0.40, 0.40), 100, 0, 80, 20), ((0.25, 0.50, 0.40), 100, 0, 80, 20)])
        assert cal.choose_floors(points, 0.99) == {"identity": 0.25, "q_coverage": 0.50, "t_coverage": 0.40}

    def test_no_point_reaching_the_target_is_refused(self):
        with pytest.raises(cal.CalibrationError, match="no point of the grid"):
            cal.choose_floors(self.grid([((0.25, 0.60, 0.40), 90, 10, 80, 20)]), 0.99)

    def test_the_numbers_the_rule_ranks_by(self):
        counts = {"tp_tm": 9, "fn_tm": 1, "fp_tm": 3, "tn_tm": 7, "tp": 0, "fn": 0, "fp": 0, "tn": 0, "target_tp": 98, "target_fn": 2}
        assert cal.end_to_end_sensitivity(counts) == 0.9 and cal.end_to_end_precision(counts) == 0.75 and cal.target_recall(counts) == 0.98
        assert cal.end_to_end_precision({**counts, "tp_tm": 0, "fp_tm": 0}) is None
        assert cal.target_recall({**counts, "target_tp": 0, "target_fn": 0}) is None

    def test_the_resampled_rule_is_the_rule(self, script):
        np = pytest.importorskip("numpy")
        rows = [
            ((0.25, 0.60, 0.40), 95, 5, 80, 20),
            ((0.20, 0.40, 0.40), 99, 1, 80, 30),
            ((0.20, 0.40, 0.30), 100, 0, 80, 40),
            ((0.25, 0.60, 0.60), 90, 10, 80, 5),
            ((0.25, 0.50, 0.40), 99, 1, 80, 30),
        ]
        floors = [r[0] for r in rows]
        boot = np.zeros((3, len(script.STAT_NAMES), len(rows)))
        for j, (_f, target_tp, target_fn, tp_tm, fp_tm) in enumerate(rows):
            for name, value in (("target_tp", target_tp), ("target_fn", target_fn), ("tp_tm", tp_tm), ("fp_tm", fp_tm)):
                boot[:, script.STAT_NAMES.index(name), j] = value
        for target in (0.99, 0.95, 1.0):
            chosen = script.choose_in_resamples(boot, floors, target)
            expected = cal.choose_floors(self.grid(rows), target)
            assert [floors[i] for i in chosen] == [tuple(expected[k] for k in cal.FLOOR_KEYS)] * 3
        assert list(script.choose_in_resamples(boot, floors, 1.01)) == [-1, -1, -1]  # no point reaches the target

    def test_the_first_draft_rule_is_kept_as_a_comparison(self, script):
        points = self.grid(
            [
                ((0.25, 0.60, 0.40), 95, 5, 80, 20),
                ((0.25, 0.50, 0.40), 95, 5, 88, 24),  # precision 0.786, within 0.02 of 0.80, sensitivity higher
                ((0.25, 0.40, 0.40), 95, 5, 92, 30),  # precision 0.754: out
            ]
        )
        for p in points:
            p["counts"]["fn_tm"] = 100 - p["counts"]["tp_tm"]
        chosen = script.pooled_gold_rule(points, {"identity": 0.25, "q_coverage": 0.60, "t_coverage": 0.40})
        assert chosen == {"identity": 0.25, "q_coverage": 0.50, "t_coverage": 0.40}


@pytest.fixture(scope="module")
def record():
    data = cal.record_bytes()
    assert data is not None, "resources/tcdb/floor_calibration.json is missing: run tests/benchmark/tcdb_floor_calibration.py --write-record"
    return cal.parse_record(data)


class TestTheRecord:
    def test_the_defaults_are_the_floors_the_record_chose(self, record):
        section = TOOL_DEFAULTS["bgc_annotate"]
        for key, default in cal.TOOL_DEFAULT_KEYS.items():
            assert section[default] == record.chosen[key], default
        assert tcdb.thresholds()["family_min_identity"] == record.chosen["identity"]

    def test_the_record_replaces_the_provisional_floors_of_t274_and_t485(self, record):
        assert dict(record.provisional) == PRE_T538

    def test_the_rule_chooses_the_recorded_point_on_the_recorded_grid(self, record):
        assert cal.record_problems(record) == []

    def test_the_grid_is_complete_and_every_point_counts_the_same_proteins(self, record):
        grid = record.record["grid"]
        axes = grid["axes"]
        assert len(grid["points"]) == len(axes["identity"]) * len(axes["q_coverage"]) * len(axes["t_coverage"])
        seen = set()
        for point in grid["points"]:
            floors = tuple(point["floors"][k] for k in cal.FLOOR_KEYS)
            assert floors not in seen
            seen.add(floors)
            counts = point["counts"]
            assert counts["tp"] + counts["fn"] == record.positives
            assert counts["fp"] + counts["tn"] == record.negatives
            first = grid["points"][0]["counts"]
            assert counts["tp_tm"] + counts["fn_tm"] == first["tp_tm"] + first["fn_tm"]
            assert counts["target_tp"] + counts["target_fn"] == first["target_tp"] + first["target_fn"]
            assert counts["target_tp"] + counts["target_fn"] == record.record["gold"]["counts"]["target_clade_transporters_with_a_helix"]
        assert tuple(record.provisional[k] for k in cal.FLOOR_KEYS) in seen
        assert tuple(record.chosen[k] for k in cal.FLOOR_KEYS) in seen

    def test_a_looser_floor_never_calls_fewer_proteins(self, record):
        """Raising a floor can only remove calls: the counts are monotone along each axis (a check on the script's arithmetic)."""
        points = {tuple(p["floors"][k] for k in cal.FLOOR_KEYS): p["counts"] for p in record.record["grid"]["points"]}
        for floors, counts in points.items():
            for axis in range(3):
                stricter = [other for other in points if all(other[i] == floors[i] for i in range(3) if i != axis) and other[axis] > floors[axis]]
                for other in stricter:
                    assert points[other]["tp"] <= counts["tp"] and points[other]["fp"] <= counts["fp"], (floors, other)
                    assert points[other]["target_tp"] <= counts["target_tp"], (floors, other)

    def test_the_chosen_floors_keep_the_card_case(self, record):
        """The record watches AFUA_6G00440 (best hit 2.A.4.5.5 at identity 0.388, query coverage 0.547, target coverage 0.728)."""
        chosen = record.chosen
        assert 0.388 >= chosen["identity"] and 0.547 >= chosen["q_coverage"] and 0.728 >= chosen["t_coverage"]

    def test_the_record_states_its_caveats_its_rule_and_its_sources(self, record):
        body = record.record
        assert body["criterion"]["target_recall"] == cal.TARGET_RECALL and body["criterion"]["precision_tie"] == cal.PRECISION_TIE
        assert len(body["caveats"]) >= 4
        assert body["sources"]["swissprot_fungi"]["release"] == "2026_03" and len(body["sources"]["swissprot_fungi"]["sha256"]) == 64
        assert body["tcdb"]["snapshot_date"] and body["holdout"]["primary"] == "near95"
        assert body["bootstrap"]["resamples"] >= 1000 and body["bootstrap"]["clusters"] > 100

    def test_the_gold_counts_agree_with_the_listed_positives(self, record):
        gold = record.record["gold"]
        listed = gold["positives"]
        assert len(listed["tcdb_listed"]) + len(listed["go_experimental"]) == record.positives
        assert gold["counts"]["by_role"]["negative"] == record.negatives
        assert gold["counts"]["by_role"]["curated_similarity"] == len(listed["curated_similarity"])
        everyone = [a for accessions in listed.values() for a in accessions]
        assert len(everyone) == len(set(everyone))  # a protein is in one set only

    def test_a_record_that_breaks_its_layout_is_refused(self, record):
        body = json.loads(json.dumps(record.record))
        for mutate, message in (
            (lambda b: b.update(format="2"), "not format"),
            (lambda b: b.update(method="funsuite-heuristic:other"), "method"),
            (lambda b: b["chosen"].pop("q_coverage"), "chosen"),
            (lambda b: b["grid"].update(points=[]), "no grid"),
        ):
            broken = json.loads(json.dumps(body))
            mutate(broken)
            with pytest.raises(cal.CalibrationError, match=message):
                cal.parse_record(json.dumps(broken))
        edited = json.loads(json.dumps(body))
        edited["chosen"]["q_coverage"] = 0.90
        assert cal.record_problems(cal.parse_record(json.dumps(edited)))  # a hand-edited choice contradicts the grid
        edited = json.loads(json.dumps(body))
        edited["criterion"]["target_recall"] = 0.95
        assert cal.record_problems(cal.parse_record(json.dumps(edited)))  # so does a hand-edited target


class TestTheAnnotatorReadsTheDefaults:
    def test_the_family_row_follows_the_chosen_floors(self, record):
        limits = tcdb.thresholds()
        assert (limits["family_min_identity"], limits["family_min_q_coverage"], limits["family_min_t_coverage"]) == tuple(record.chosen[k] for k in cal.FLOOR_KEYS)
        assert tcdb.levels_reached(limits["family_min_identity"], limits["family_min_q_coverage"], limits["family_min_t_coverage"], limits) == ["family"]
        below = tcdb.levels_reached(limits["family_min_identity"], limits["family_min_q_coverage"] - 0.01, limits["family_min_t_coverage"], limits)
        assert below == []
