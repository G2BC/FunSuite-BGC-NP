"""T507 item 4: the EC prefix of the transport-system class (``tcdb_transport_system``, ``ec_prefixes: ["7."]``) and P17's class veto.

T474 found two of Af293's three class vetoes on proteins whose only class was ``tcdb_transport_system`` and whose EC was an oxidoreductase's: TCDB class 5
(transmembrane 1-electron carriers, cytochrome b561 and its relatives) named the class and its ``7.`` prefix (ENZYME's translocases) left them no room. T539 (the
user's decision of 2026-10-29) took classes 4 and 5, 1.C, 1.I and 3.D out of the class: only the solute subclasses 1.A, 1.B, 2.A and 3.A cast the transport vote, so
the class no longer names a redox carrier, and ENZYME's class 7 is what the EC of a protein of those subclasses is (the ATP-driven transporters: 7.2 inorganic
cations, 7.6 other compounds, 7.1 hydrons, 7.4 amino acids and peptides). The class map is therefore unchanged by the card; these tests pin the reasons so that a
change of either side (the data that lets a TCDB class vote, or the prefix) is a failing test and a decision. Synthetic rows, a synthetic ENZYME release with the
three translocase numbers used, nothing read from an installation."""

from __future__ import annotations

from pathlib import Path

import yaml
from enzyme_testkit import CLASSES, ENTRIES, entries_text
from test_annotation_reconcile import tc, tm
from test_ec_consensus import ALL_DONE, EXTRA_CLASSES, EXTRA_ENTRIES, done, egg_ec, ev, gene_of, hitec_ec, run, stamped, votes_of
from test_ec_consensus import _defaults  # noqa: F401  (the autouse fixture of the EC tests: the settings as the defaults set them)

from funsuite_bgc_np import ec_nomenclature as ecn

REPO = Path(__file__).resolve().parents[1]
RESOURCES = REPO / "src" / "funsuite_bgc_np" / "resources"
TRANSLOCASES = (
    ("7.2.2.10", ("P-type Ca(2+) transporter.",)),
    ("7.1.1.2", ("NADH:ubiquinone reductase (H(+)-translocating).",)),
    ("3.6.3.8", ("Transferred entry: 7.2.2.10.",)),  # ENZYME renumbered the P-type ATPases into class 7 in 2018
)
CLASS_7 = "7. -. -.-  Translocases.\n7. 2. -.-   Catalysing the translocation of inorganic cations.\n7. 2. 2.-    Linked to the hydrolysis of a nucleoside triphosphate.\n"
NOM7 = ecn.Nomenclature.from_text(
    entries_text(ENTRIES + EXTRA_ENTRIES + TRANSLOCASES),
    CLASSES.replace("2. -. -.-  Transferases.", EXTRA_CLASSES + "2. -. -.-  Transferases.", 1).replace("----------------------------------------------------------------------------\nCopyrighted", CLASS_7 + "\n----------------------------------------------------------------------------\nCopyrighted", 1),
)


#: The localization annotator ran: DeepTMHMM2's segments are read, so a TC family row is not capped for want of a topology (P7).
WITH_TOPOLOGY = [*ALL_DONE, done("localization", "DeepTMHMM2")]


def egg7(ec: str):
    """ORTH row checked against the release with the translocases (the helpers of the EC tests check against the smaller one)."""
    return ev("eggnog_mapper", "ec_number", f"EC:{ec}", "G1", qualifiers=stamped(f"EC:{ec}", {}, ("feature_id",), NOM7))


def hitec7(ec: str):
    return ev("ec_predictor_hitec", "ec_prediction", f"EC:{ec}", "G1", level_hint="E4", score=0.9, score_kind="probability", qualifiers=stamped(f"EC:{ec}", {"ec": ec}, ("feature_id",), NOM7))


def class_map() -> dict[str, dict]:
    return {c["id"]: c for c in yaml.safe_load((RESOURCES / "annotation_class_map.yaml").read_text())["classes"]}


def calls() -> dict:
    return yaml.safe_load((RESOURCES / "tcdb" / "transport_calls.yaml").read_text())


class TestThePrefixAndWhatCastsTheVote:
    def test_the_class_takes_the_translocase_ecs_and_the_data_lets_no_redox_carrier_vote(self):
        classes = class_map()
        assert classes["tcdb_transport_system"]["ec_prefixes"] == ["7."] and classes["tcdb_putative_transport_system"]["ec_prefixes"] == ["7."]
        data = calls()
        # the subclasses that cast the transport vote are the ones whose proteins are ATP-driven porters, channels and porins ...
        assert data["solute_subclasses"] == ["1.A", "1.B", "2.A", "3.A"]
        # ... and the oxidoreductase-linked ones (class 5's electron carriers, 3.D's respiratory complexes) and the group translocators never do
        assert {"5", "4", "3.D"} <= set(data["non_solute_subclasses"]) and data["putative_classes"] == []

    def test_the_pinned_release_numbers_the_atp_driven_transporters_in_class_7(self):
        assert NOM7.accepted_name("7.2.2.10") == "P-type Ca(2+) transporter"
        assert NOM7.normalise("3.6.3.8") == ("7.2.2.10", "transferred")  # an EC written with the pre-2018 number reaches the veto as a 7.


class TestTheClassVeto:
    def test_a_translocase_ec_on_a_transporter_of_the_voting_subclasses_is_kept(self):
        rows = [tc("3.A.4.1", level="subfamily", family="3.A.4", tc_class="3"), *tm(n=8), egg7("3.6.3.8"), hitec7("3.6.3.8")]
        gene = gene_of(run(rows, tool_runs=WITH_TOPOLOGY, nomenclature=NOM7))
        assert gene.protein_class == "tcdb_transport_system" and gene.ec == ["EC:7.2.2.10"] and gene.conflicts == []

    def test_an_oxidoreductase_ec_on_a_porter_is_still_vetoed(self):
        rows = [tc("2.A.21.1", level="subfamily", family="2.A.21", tc_class="2"), *tm(n=10), egg_ec("1.14.14.1"), hitec_ec("1.14.14.1")]
        gene = gene_of(run(rows, tool_runs=WITH_TOPOLOGY, nomenclature=NOM7))
        assert gene.protein_class == "tcdb_transport_system" and gene.ec == []
        vote = votes_of(gene)["EC:1.14.14.1"]
        assert vote.status == "rejected" and "transport system (TCDB family) (EC 7.)" in vote.reason and [c.policy for c in gene.conflicts] == ["P17"]

    def test_an_electron_carrier_of_tcdb_class_5_names_no_class_so_nothing_contradicts_its_oxidoreductase_ec(self):
        """T474's case: cytochrome b561-like (TCDB 5.B.1) with the EC of an oxidoreductase. Since T539 the row casts no transport vote."""
        rows = [tc("5.B.1.1", level="subfamily", family="5.B.1", tc_class="5"), *tm(n=6), egg_ec("1.14.14.1"), hitec_ec("1.14.14.1")]
        gene = gene_of(run(rows, tool_runs=WITH_TOPOLOGY, nomenclature=NOM7))
        assert gene.protein_class != "tcdb_transport_system" and gene.ec == ["EC:1.14.14.1"] and gene.conflicts == []
