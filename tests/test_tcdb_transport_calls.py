"""T539: which TCDB calls count as transport, and the identity waiver of the coverage floors (``bgc_annotate/tcdb_transport.py``, the data
``resources/tcdb/transport_calls.yaml``, the record ``resources/tcdb/transport_call_calibration.json`` and the maintainer script
``tests/benchmark/tcdb_transport_calls.py``).

The rule and the verdicts are pinned here on SYNTHETIC data (one case each, saying what it is); the maintainer's run, which needs the
installed TCDB, the pinned Swiss-Prot Fungi file and an Af293 tree, is not repeated. What the committed record says is tested as a record:
its layout, that the data is what the rule chooses on it, that it measured T538's gold set, and that ``TOOL_DEFAULTS["bgc_annotate"]`` holds
the waiver it chose.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from funsuite_bgc_np.bgc_annotate import tcdb, tcdb_calibration as cal, tcdb_transport as tt
from funsuite_bgc_np.defaults import TOOL_DEFAULTS

SCRIPT = Path(__file__).resolve().parent / "benchmark" / "tcdb_transport_calls.py"

RULES = """
format: '1'
method: funsuite-heuristic:tcdb-transport-calls
version: test
curation_status: proposed
transport_classes: ['1', '2', '3', '4', '5']
solute_subclasses: ['1.A', '1.B', '2.A', '3.A']
putative_classes: []
excluded:
  - {scope: family, id: 1.A.115, basis: false_calls, reason: an Ayr1 reductase, measured: {false_calls: 58}}
  - {scope: entry, id: '2.A.57.3.3|OXN28687', basis: false_calls, reason: a P450 fusion}
  - {scope: family, id: 3.A.5, basis: machinery_name, reason: the Sec61 machinery}
  - {scope: family, id: 2.A.127, basis: enzyme_named_entries, reason: phosphatases and LTA synthases}
"""


@pytest.fixture(scope="module")
def rules():
    return tt.parse_rules(RULES)


@pytest.fixture(scope="module")
def script():
    spec = importlib.util.spec_from_file_location("tcdb_transport_calls_script", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def row(tc_id: str, *, accession: str = "P00001", **extra) -> dict:
    """The qualifiers of a ``transporter_tc`` row the annotator writes for a best hit to ``tc_id`` (TCDB's number of the system)."""
    parts = tc_id.split(".")
    return {
        "tc_id": tc_id,
        "accession": accession,
        "ref_id": f"{tc_id}|{accession}",
        "tc_class": parts[0],
        "tc_subclass": ".".join(parts[:2]),
        "tc_family": ".".join(parts[:3]),
        "tc_subclass_name": "a subclass",
        **extra,
    }


class TestTheVerdict:
    @pytest.mark.parametrize(
        "tc_id",
        ["2.A.1.3.68", "3.A.1.208.1", "3.A.3.5.1", "1.A.8.6.1", "1.B.1.1.1", "2.A.57.5.3"],
    )
    def test_a_solute_subclass_counts(self, rules, tc_id):
        verdict = rules.verdict(row(tc_id))
        assert (verdict.vote, verdict.basis, verdict.reason) == (True, tt.SOLUTE_SUBCLASS, None)

    @pytest.mark.parametrize(
        ("tc_id", "subclass"),
        [
            ("1.C.132.1.1", "1.C"),  # pore-forming toxins
            ("1.I.1.1.3", "1.I"),  # the nuclear pore
            ("3.D.1.1.1", "3.D"),  # the respiratory complexes
            ("4.C.1.1.7", "4.C"),  # group translocators
            ("5.B.1.5.4", "5.B"),  # transmembrane electron carriers
        ],
    )
    def test_the_other_subclasses_of_classes_1_to_5_give_no_vote(self, rules, tc_id, subclass):
        verdict = rules.verdict(row(tc_id))
        assert (verdict.vote, verdict.basis) == (False, tt.SUBCLASS_NOT_SOLUTE)
        assert f"TCDB subclass {subclass}" in verdict.reason and "names no solute transport system" in verdict.reason

    def test_an_accessory_factor_and_class_9_give_no_vote(self, rules):
        assert rules.verdict(row("8.A.5.1.6")).basis == tt.CLASS_NOT_TRANSPORT
        assert rules.verdict(row("9.B.142.1.1")).vote is False and rules.verdict(row("9.A.34.1.10")).basis == tt.CLASS_NOT_TRANSPORT

    def test_class_9_votes_again_when_the_data_lists_it_as_putative(self):
        putative = tt.parse_rules(RULES.replace("putative_classes: []", "putative_classes: ['9']"))
        assert (putative.verdict(row("9.B.142.1.1")).vote, putative.verdict(row("9.B.142.1.1")).basis) == (True, tt.PUTATIVE_CLASS)
        assert putative.verdict(row("8.A.5.1.6")).vote is False

    def test_a_listed_family_gives_no_vote_whatever_its_subfamily_and_entry(self, rules):
        verdict = rules.verdict(row("1.A.115.1.5"))
        assert (verdict.vote, verdict.basis) == (False, tt.EXCLUDED_FAMILY)
        assert "TCDB family 1.A.115 is on the list" in verdict.reason and "an Ayr1 reductase" in verdict.reason
        assert rules.verdict(row("3.A.5.2.1")).basis == tt.EXCLUDED_FAMILY and rules.verdict(row("2.A.127.1.8")).basis == tt.EXCLUDED_FAMILY

    def test_a_listed_entry_gives_no_vote_and_its_family_keeps_its_other_entries(self, rules):
        verdict = rules.verdict(row("2.A.57.3.3", accession="OXN28687"))
        assert (verdict.vote, verdict.basis) == (False, tt.EXCLUDED_ENTRY) and "a P450 fusion" in verdict.reason
        assert rules.verdict(row("2.A.57.3.3", accession="OTHER")).vote is True  # the same system, another protein
        assert rules.verdict(row("2.A.57.5.3", accession="Q12482")).vote is True  # the family's real transporters

    def test_a_row_without_the_newer_qualifiers_is_judged_from_what_it_has(self, rules):
        assert rules.verdict({"tc_class": "5", "tc_family": "5.B.1"}).basis == tt.SUBCLASS_NOT_SOLUTE
        assert rules.verdict({"tc_class": "2", "tc_family": "2.A.1"}).vote is True
        assert rules.verdict({"tc_id": "2.A.57.3.3", "accession": "OXN28687", "tc_class": "2"}).basis == tt.EXCLUDED_ENTRY
        assert rules.verdict({}).basis == tt.CLASS_NOT_TRANSPORT

    def test_the_qualifiers_reconciliation_adds_leave_the_evidence_alone(self, rules):
        original = row("5.B.1.5.4", tc_level="family")
        added = rules.qualifiers_for(original)
        assert added[tt.VOTE_QUALIFIER] is False and added[tt.BASIS_QUALIFIER] == tt.SUBCLASS_NOT_SOLUTE and added[tt.REASON_QUALIFIER]
        assert tt.VOTE_QUALIFIER not in original and {k: added[k] for k in original} == original
        voting = rules.qualifiers_for(row("2.A.1.3.68"))
        assert voting[tt.VOTE_QUALIFIER] is True and tt.REASON_QUALIFIER not in voting

    @pytest.mark.parametrize(
        ("prototype", "vote", "basis"),
        [
            ("2.A.1.2", True, tt.SOLUTE_SUBCLASS),
            ("3.A.1.201", True, tt.SOLUTE_SUBCLASS),
            ("2.A.57.3", True, tt.SOLUTE_SUBCLASS),  # a prototype never names an entry: the family's other entries are untouched
            ("4.C.1.1", False, tt.SUBCLASS_NOT_SOLUTE),
            ("1.I.1.1", False, tt.SUBCLASS_NOT_SOLUTE),
            ("3.D.1.6", False, tt.SUBCLASS_NOT_SOLUTE),
            ("5.B.2.2", False, tt.SUBCLASS_NOT_SOLUTE),
            ("1.A.115.1", False, tt.EXCLUDED_FAMILY),
            ("3.A.5.1", False, tt.EXCLUDED_FAMILY),
            ("8.A.11.1", False, tt.CLASS_NOT_TRANSPORT),
            ("9.B.313.1", False, tt.CLASS_NOT_TRANSPORT),
        ],
    )
    def test_a_conp_prototype_is_judged_by_the_same_data(self, rules, prototype, vote, basis):
        """The user's agreement of 2026-10-29: a ConTP call votes only through a nearest TC prototype the data counts as transport."""
        verdict = rules.prototype_verdict(prototype)
        assert (verdict.vote, verdict.basis) == (vote, basis)
        added = rules.prototype_qualifiers_for(prototype, {"status": "called", "tc_class": prototype.split(".")[0]})
        assert added[tt.VOTE_QUALIFIER] is vote and added[tt.BASIS_QUALIFIER] == basis and added["status"] == "called"
        assert (tt.REASON_QUALIFIER in added) is (not vote)

    def test_a_prototype_that_names_a_listed_entry_loses_the_vote(self, rules):
        """Entries are TCDB proteins: they apply to a prototype only when its id names one (``<TC number>|<accession>``)."""
        assert rules.prototype_verdict("2.A.57.3.3|OXN28687").basis == tt.EXCLUDED_ENTRY
        assert rules.prototype_verdict("2.A.57.3.3").vote is True

    def test_the_conp_vote_of_the_policies_reads_that_data_and_no_class_list_of_its_own(self):
        from funsuite_bgc_np.bgc_annotate import reconcile as rc

        votes = {vote["id"]: vote for vote in rc.load_resources().policy("P7")["transport_role"]["votes"]}
        for vote_id in ("tcdb", "contp"):
            assert votes[vote_id]["qualifier"][tt.VOTE_QUALIFIER] is True and "tc_classes" not in votes[vote_id] and "tc_classes_from" not in votes[vote_id], vote_id

    def test_every_basis_a_verdict_can_state_is_in_the_list(self):
        assert set(tt.BASES) == {tt.SOLUTE_SUBCLASS, tt.PUTATIVE_CLASS, tt.EXCLUDED_ENTRY, tt.EXCLUDED_FAMILY, tt.SUBCLASS_NOT_SOLUTE, tt.CLASS_NOT_TRANSPORT}


class TestTheDataLayout:
    @pytest.mark.parametrize(
        ("old", "new", "why"),
        [
            ("format: '1'", "format: '2'", "not format"),
            ("method: funsuite-heuristic:tcdb-transport-calls", "method: upstream:x", "method"),
            ("solute_subclasses: ['1.A', '1.B', '2.A', '3.A']", "solute_subclasses: ['6.A']", "not in a transport class"),
            ("putative_classes: []", "putative_classes: ['2']", "also a transport class"),
            ("transport_classes: ['1', '2', '3', '4', '5']", "transport_classes: []", "list of strings"),
            ("scope: family, id: 1.A.115", "scope: family, id: 1.A", "family number"),
            ("scope: family, id: 1.A.115", "scope: entry, id: 1.A.115", "entry"),
            ("scope: family, id: 1.A.115", "scope: family, id: '1.A.115|P1'", "family number"),
            ("scope: entry, id: '2.A.57.3.3|OXN28687'", "scope: entry, id: '2.A.57.3.3'", "entry"),
            ("scope: family, id: 1.A.115, basis: false_calls", "scope: family, id: 1.A.115, basis: guess", "basis"),
            ("scope: family, id: 1.A.115, basis: false_calls, reason: an Ayr1 reductase", "scope: family, id: 1.A.115, basis: false_calls, reason: ''", "reason"),
            ("scope: family, id: 3.A.5,", "scope: family, id: 1.A.115,", "repeated"),
            ("scope: family, id: 1.A.115", "scope: pathway, id: 1.A.115", "scope"),
        ],
    )
    def test_a_broken_layout_is_refused(self, old, new, why):
        assert old in RULES
        with pytest.raises(tt.TransportRulesError, match=why):
            tt.parse_rules(RULES.replace(old, new))

    def test_it_is_not_yaml(self):
        with pytest.raises(tt.TransportRulesError, match="not YAML"):
            tt.parse_rules("a: [unclosed")

    def test_the_sha256_is_of_the_bytes(self):
        import hashlib

        assert tt.parse_rules(RULES).sha256 == hashlib.sha256(RULES.encode()).hexdigest()


class TestTheRuleForTheList:
    @pytest.mark.parametrize(
        ("false", "real", "listed"),
        [(5, 0, True), (4, 0, False), (101, 7, True), (15, 5, True), (15, 6, False), (5, 1, True), (6, 2, True), (6, 3, False), (0, 0, False)],
    )
    def test_the_threshold_is_five_false_calls_and_three_in_four(self, false, real, listed):
        # 15 / 20 = 0.75 is listed, 15 / 21 is not; 5 / 6 and 6 / 8 are, 6 / 9 is not
        assert tt.unit_listed(false, real) is listed

    def unit(self, scope, id_, family, false, real, systems=1):
        return {"scope": scope, "id": id_, "family": family, "false": false, "real": real, "systems_with_false_calls": systems}

    def test_a_family_is_listed_when_its_false_calls_come_from_two_systems_and_else_its_entries_are(self):
        units = [
            self.unit("family", "1.A.115", "1.A.115", 58, 1, systems=4),
            self.unit("entry", "1.A.115.1.5|A", "1.A.115", 41, 0),
            self.unit("family", "2.A.57", "2.A.57", 101, 7, systems=1),  # one fusion entry in a family of real transporters
            self.unit("entry", "2.A.57.3.3|OXN28687", "2.A.57", 101, 0),
            self.unit("family", "2.A.108", "2.A.108", 17, 11, systems=2),  # 17 / 28 is under three in four
            self.unit("entry", "2.A.108.1.7|Q1P9T1", "2.A.108", 7, 1),
            self.unit("entry", "2.A.108.1.5|X", "2.A.108", 4, 0),  # under five false calls
        ]
        assert tt.choose_exclusions(units) == [("entry", "2.A.108.1.7|Q1P9T1"), ("entry", "2.A.57.3.3|OXN28687"), ("family", "1.A.115")]

    def test_a_family_listed_by_its_name_takes_its_entries_with_it(self):
        units = [self.unit("family", "3.A.16", "3.A.16", 15, 1, systems=5), self.unit("entry", "3.A.16.1.5|X", "3.A.16", 8, 0)]
        assert tt.choose_exclusions(units) == [("family", "3.A.16")]
        assert tt.choose_exclusions(units, machinery=["3.A.16"]) == []

    def test_a_looser_threshold_lists_more(self):
        units = [self.unit("entry", "2.A.6.6.5|P04035", "2.A.6", 3, 0)]
        assert tt.choose_exclusions(units) == [] and tt.choose_exclusions(units, min_false=3) == [("entry", "2.A.6.6.5|P04035")]
        assert tt.choose_exclusions([self.unit("entry", "1.A.1.1.1|X", "1.A.1", 6, 4)]) == []
        assert tt.choose_exclusions([self.unit("entry", "1.A.1.1.1|X", "1.A.1", 6, 4)], min_share=0.5) == [("entry", "1.A.1.1.1|X")]

    @pytest.mark.parametrize(
        ("name", "kind"),
        [
            ("phosphatase PAP2 family protein", "enzyme"),
            ("LTA synthase family protein", "enzyme"),
            ("NADPH-dependent 1-acyldihydroxyacetone phosphate reductase", "enzyme"),
            ("ABC transporter ATP-binding protein", "transport"),
            ("Equilibrative nucleoside transporter 1", "transport"),
            ("Plasma membrane ATPase", "transport"),
            ("aquaporin", "transport"),
            ("hypothetical protein", "other"),
            (None, "other"),
        ],
    )
    def test_how_a_tcdb_entry_name_reads(self, name, kind):
        assert tt.entry_name_kind(name) == kind

    @pytest.mark.parametrize(
        ("entries", "transport", "enzyme", "listed"),
        [(17, 0, 10, True), (17, 0, 8, False), (17, 3, 10, False), (10, 1, 5, True), (10, 2, 5, False), (4, 0, 4, False), (5, 0, 3, True)],
    )
    def test_a_family_of_enzyme_named_entries(self, entries, transport, enzyme, listed):
        assert tt.enzyme_named_family(entries, transport, enzyme) is listed


class TestTheWaiverRule:
    def points(self, *counts):
        return [tt.WaiverPoint(identity, true, false) for identity, true, false in counts]

    def test_it_takes_the_most_transporters_within_the_precision_tie(self):
        # no waiver 524 / 12 (0.9776); 0.30: 534 / 16 (0.9709, 0.0067 lower: out); 0.35: 529 / 14 (0.9742, 0.0034 lower: in); 0.40: 525 / 13
        points = self.points((None, 524, 12), (0.30, 534, 16), (0.35, 529, 14), (0.40, 525, 13))
        assert tt.choose_waiver(points) == 0.35

    def test_the_highest_identity_wins_a_tie_in_transporters(self):
        assert tt.choose_waiver(self.points((None, 500, 10), (0.4, 505, 10), (0.5, 505, 10), (0.6, 505, 10))) == 0.6

    def test_no_waiver_when_nothing_gains_or_everything_costs_precision(self):
        assert tt.choose_waiver(self.points((None, 500, 10), (0.4, 500, 10), (0.5, 500, 10))) is None
        assert tt.choose_waiver(self.points((None, 500, 10), (0.4, 510, 40), (0.5, 505, 30))) is None

    def test_the_tie_is_inclusive(self):
        base = (None, 1000, 0)  # precision 1.0
        assert tt.choose_waiver(self.points(base, (0.4, 1000, 5))) is None  # 1000 / 1005 = 0.995025: 0.004975 under, but no more transporters
        assert tt.choose_waiver(self.points(base, (0.4, 1100, 5))) == 0.4  # 1100 / 1105 = 0.99548
        assert tt.choose_waiver(self.points(base, (0.4, 1100, 6))) is None  # 1100 / 1106 = 0.994575: 0.005425 under


class TestTheMaintainerScript:
    """The gold-set free parts of ``tests/benchmark/tcdb_transport_calls.py`` on synthetic proteins."""

    FLOORS = (0.20, 0.40, 0.40)

    def hit(self, tc, ref="X", identity=0.5, q=0.9, t=0.9):
        parts = tc.split(".")
        return {"tc": tc, "family": ".".join(parts[:3]), "tc_class": parts[0], "ref_id": f"{tc}|{ref}", "identity": identity, "q_coverage": q, "t_coverage": t}

    def test_a_hit_reaches_the_floors_or_the_waiver(self, script):
        floors = self.FLOORS
        assert script.reaches(self.hit("2.A.1.3.68"), floors)
        low_t = self.hit("2.A.1.3.68", identity=0.709, q=0.803, t=0.346)  # Af293's AFUA_5G10140
        assert not script.reaches(low_t, floors) and script.reaches(low_t, floors, 0.35) and not script.reaches(low_t, floors, 0.8)
        assert not script.reaches(self.hit("2.A.1.3.68", identity=0.19, q=0.1, t=0.1), floors, 0.1)  # the identity floor is never waived
        only_t = ("t",)
        assert script.reaches(low_t, floors, 0.35, only_t) and not script.reaches(self.hit("x.A.1.1.1", identity=0.9, q=0.3, t=0.3), floors, 0.35, only_t)

    def test_a_vote_is_the_rules_verdict_on_the_best_hit(self, script, rules):
        assert script.vote_of(rules, self.hit("2.A.1.3.68")) and not script.vote_of(rules, self.hit("5.B.1.5.4")) and not script.vote_of(rules, None)
        assert not script.vote_of(rules, self.hit("2.A.57.3.3", ref="OXN28687")) and script.vote_of(rules, self.hit("2.A.57.3.3", ref="Q1"))

    def protein(self, accession, role, tm=1, clade="Pezizomycotina"):
        target = role in ("tcdb_listed", "go_experimental", "curated_similarity") and clade == "Pezizomycotina" and tm >= 1
        return SimpleNamespace(accession=accession, role=role, transmem=tm, target=target, in_gate=role in ("tcdb_listed", "go_experimental", "negative"), positive=role in ("tcdb_listed", "go_experimental"))

    def test_the_unit_table_counts_what_each_entry_and_family_calls(self, script, rules):
        proteins = [self.protein(f"N{i}", "negative") for i in range(6)] + [self.protein("T1", "tcdb_listed"), self.protein("C1", "curated_similarity"), self.protein("M1", "tcdb_machinery")]
        best = {f"N{i}": self.hit("2.A.57.3.3", ref="OXN28687") for i in range(5)}
        best["N5"] = self.hit("2.A.57.3.3", ref="OXN28687", identity=0.1)  # under the identity floor: no call
        best["T1"] = self.hit("2.A.57.5.3", ref="BTN1")
        best["C1"] = self.hit("2.A.57.5.3", ref="BTN1")
        best["M1"] = self.hit("2.A.57.5.3", ref="BTN1")
        units = {(u["scope"], u["id"]): u for u in script.unit_table(proteins, best, self.FLOORS, rules, {"2.A.57": "ENT"})}
        assert units[("entry", "2.A.57.3.3|OXN28687")]["false"] == 5 and units[("entry", "2.A.57.3.3|OXN28687")]["real"] == 0
        family = units[("family", "2.A.57")]
        assert (family["false"], family["real"], family["machinery"], family["name"], family["systems_with_false_calls"]) == (5, 2, 1, "ENT", 1)
        assert ("entry", "2.A.57.5.3|BTN1") not in units  # no false call: it cannot be listed

    def test_the_hits_of_a_class_outside_the_solute_subclasses_are_no_units(self, script, rules):
        proteins = [self.protein(f"N{i}", "negative") for i in range(6)]
        best = {f"N{i}": self.hit("5.B.1.5.4") for i in range(6)}
        assert script.unit_table(proteins, best, self.FLOORS, rules, {}) == []

    def test_the_cluster_bootstrap_resamples_whole_clusters(self, script):
        import numpy as np

        matrix = np.zeros((4, len(script.STATS), 1), dtype=np.int32)
        matrix[:2, 0, 0] = 1  # the two proteins of the first cluster count, the second cluster's do not
        boot = script.cluster_bootstrap(matrix, [0, 0, 1, 1], 50, 1)
        assert boot.shape == (50, len(script.STATS), 1) and set(boot[:, 0, 0]) <= {0.0, 2.0, 4.0} and len(set(boot[:, 0, 0])) >= 2  # 2 per draw of the first cluster

    def test_the_best_hit_names_its_protein(self, script):
        floor = SimpleNamespace(best_hit=lambda hits: {"tc": "2.A.1.1.1"} if hits else None)
        hits = [{"sseqid": "2.A.1.1.2|B", "bitscore": 50, "evalue": 1e-9}, {"sseqid": "2.A.1.1.1|A", "bitscore": 80, "evalue": 1e-20}]
        assert script.best_with_ref(floor, hits) == {"tc": "2.A.1.1.1", "ref_id": "2.A.1.1.1|A"} and script.best_with_ref(floor, []) is None

    def test_the_machinery_families_are_those_whose_name_says_so(self, script):
        floor = SimpleNamespace(MACHINERY_FAMILY_NAME=__import__("re").compile("Sec|Retrotranslocon"))
        names = {"3.A.5": "The General Secretory Pathway (Sec) Family", "3.A.16": "The ER Retrotranslocon", "2.A.1": "The MFS", "5.B.1": "NADPH Sec oxidase"}
        found = script.machinery_families(names, floor, ["1.A", "1.B", "2.A", "3.A"])
        assert [m["family"] for m in found] == ["3.A.16", "3.A.5"]


@pytest.fixture(scope="module")
def record():
    raw = tt.record_bytes()
    assert raw is not None, "resources/tcdb/transport_call_calibration.json is part of the package"
    return tt.parse_record(raw)


@pytest.fixture(scope="module")
def data():
    return tt.load_rules()


class TestTheCommittedRecord:
    def test_the_data_is_what_the_rule_chooses_on_the_record(self, record, data):
        assert tt.record_problems(record, data) == []

    def test_it_measured_the_gold_set_of_t538(self, record):
        floors = json.loads((Path(cal.__file__).resolve().parents[1] / "resources" / "tcdb" / "floor_calibration.json").read_text())
        assert record["gold"]["list_sha256"] == floors["gold"]["list_sha256"] and record["gold"]["holdout"] == floors["holdout"]["primary"]
        assert record["floors"]["chosen"] == floors["chosen"] == {k: TOOL_DEFAULTS["bgc_annotate"][v] for k, v in cal.TOOL_DEFAULT_KEYS.items()}
        assert record["floors"]["record_sha256"] == cal.load_record().sha256

    def test_the_waiver_in_the_defaults_is_the_one_the_rule_chooses(self, record):
        chosen = tt.choose_waiver(tt.waiver_points(record))
        assert record["waiver"]["chosen_identity"] == chosen
        section = TOOL_DEFAULTS["bgc_annotate"]
        assert section["tcdb_family_coverage_waiver"] is (chosen is not None)
        assert chosen is None or section["tcdb_family_coverage_waiver_min_identity"] == chosen
        assert tcdb.thresholds()["family_coverage_waiver_min_identity"] == chosen

    def test_the_waiver_grid_is_the_rules_grid_and_its_first_point_is_no_waiver(self, record):
        identities = [p["identity"] for p in record["waiver"]["grid"]]
        assert identities == [None, *tt.WAIVER_IDENTITY_GRID] and record["rule"]["waiver"]["grid"] == list(tt.WAIVER_IDENTITY_GRID)
        assert record["rule"]["waiver"]["precision_tie"] == tt.WAIVER_PRECISION_TIE

    def test_the_list_rule_in_the_record_is_the_modules(self, record):
        listing = record["rule"]["list"]
        assert (listing["min_false_calls"], listing["min_false_share"], listing["family_min_systems"]) == (
            tt.LIST_MIN_FALSE_CALLS,
            tt.LIST_MIN_FALSE_SHARE,
            tt.LIST_FAMILY_MIN_SYSTEMS,
        )
        enzyme = listing["enzyme_named"]
        assert (enzyme["min_share"], enzyme["max_transport_share"], enzyme["min_entries"]) == (
            tt.ENZYME_NAMED_MIN_SHARE,
            tt.ENZYME_NAMED_MAX_TRANSPORT_SHARE,
            tt.ENZYME_NAMED_MIN_ENTRIES,
        )

    def test_the_variants_are_counted_over_the_same_proteins(self, record):
        evaluation = record["evaluation"]
        for name in ("t538", "a_subclasses", "a_subclasses_class9", "a_and_list"):
            counts = evaluation[name]["counts"]
            assert counts["tp"] + counts["fn"] == record["gold"]["counts"]["positives"] and counts["fp"] + counts["tn"] == record["gold"]["counts"]["negatives"]
        # the decision is what T538 said it was: the false calls of the end-to-end call fall a great deal and its sensitivity a little
        assert evaluation["a_and_list"]["counts"]["fp_tm"] < evaluation["t538"]["counts"]["fp_tm"] / 5
        assert evaluation["a_and_list"]["ppv_with_tm"] > evaluation["t538"]["ppv_with_tm"] + 0.2
        assert evaluation["t538"]["sensitivity_with_tm"] - evaluation["a_and_list"]["sensitivity_with_tm"] < 0.03

    def test_the_cross_validation_says_the_list_generalises(self, record):
        cv = record["cross_validation"]["the_rule"]
        assert cv["without_the_list"]["fp_tm"] > 5 * cv["with_the_list"]["fp_tm"] and cv["with_the_list"]["ppv_with_tm"] > 0.95

    def test_every_entry_of_the_data_has_its_reason_and_its_measurement(self, data):
        assert data.curation_status == "reviewed" and data.exclusions  # every unit was read against its measurement
        for entry in data.exclusions:
            assert entry.reason and entry.measured and entry.basis in tt.BASES_LISTED
        bases = {entry.basis for entry in data.exclusions}
        assert bases == set(tt.BASES_LISTED)
        listed = {(e.scope, e.id) for e in data.exclusions}
        # the families and entries the card names
        assert {("family", "1.A.115"), ("family", "2.A.127")} <= listed
        assert any(e.scope == "entry" and e.id.startswith("2.A.57.3.3|") for e in data.exclusions)
        assert data.solute_subclasses == ("1.A", "1.B", "2.A", "3.A") and data.putative_classes == ()

    def test_the_decision_in_the_data_judges_the_rows_the_card_names(self, data):
        assert data.verdict({"tc_class": "5", "tc_family": "5.B.1"}).vote is False  # AFUA_2G01270, AFUA_5G10060
        assert data.verdict({"tc_class": "2", "tc_family": "2.A.127", "tc_id": "2.A.127.1.8"}).vote is False  # AFUA_2G17610
        assert data.verdict({"tc_class": "2", "tc_family": "2.A.1", "tc_id": "2.A.1.3.68"}).vote is True  # AFUA_5G10140
        assert data.verdict({"tc_class": "2", "tc_family": "2.A.4", "tc_id": "2.A.4.5.5"}).vote is True  # AFUA_6G00440

    def test_the_record_is_not_a_record_when_its_layout_is_wrong(self):
        with pytest.raises(tt.TransportRulesError, match="not JSON"):
            tt.parse_record("{")
        with pytest.raises(tt.TransportRulesError, match="not format"):
            tt.parse_record(json.dumps({"format": "0"}))
        with pytest.raises(tt.TransportRulesError, match="has no gold"):
            tt.parse_record(json.dumps({"format": tt.RECORD_FORMAT, "method": tt.METHOD}))
