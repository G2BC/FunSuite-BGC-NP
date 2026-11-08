"""T243: PARAS / PARASECT as a fourth A-domain predictor of Chemical Structure (``predictor_calls``), opt-in.

What is pinned here (the user's three answers of 2026-10-19, recorded in the card):

* **Opt-in.** Nothing asks PARAS unless the run does (``funsuite chemical-structure --paras``, ``chemical_structure.paras.enabled``, the launcher's
  box): ``required_tools_for_step("chemical_structure")`` lists it only then, and a predictor without a :class:`ParasRunner` writes the report it
  wrote before T243 (no ``paras`` key, no new field on any call).
* **The join.** One driver process per sample, whole proteins, joined to Chemical Structure's A domains by ``(locus_tag, domain_nr)`` with
  the coordinate check; a protein whose PARAS domains are not exactly Chemical Structure's gets no PARAS call and a ``paras`` warning,
  never a pairing by order.
* **The rank.** PARAS's call goes last in ``predictor_calls`` (after antiSMASH, the Stachelhaus-NN match and MASPR), so the
  first-drawable headline (D19) takes it only where no earlier call can be drawn; it is the headline of a domain nobody else
  called.
* **The vocabulary.** ``Pro`` against ``proline`` is no disagreement (one mapping, ``RaichuRunner.map_substrate``, over all 37
  names of the standard model); a real difference is one for ``assembly_alternatives``, and PARAS's top 5 enter it after the
  headline tool's, only while the combinations fit the cap (D19).
* **Gate G5** counts a call PARAS alone made.

The driver is a stand-in (nothing here needs ``funsuite setup``, a network or the ``funsuite-paras`` env); the real driver is
tested in ``test_paras.py`` and run live in the card's verification. The last section runs the guards against mutated copies
of the code, so each fails without the rule it guards.
"""

from __future__ import annotations

import importlib
import json
import re
import sys
import types
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from routing_testkit import nrps_line, with_evidence

from funsuite_bgc_np import setup_tools
from funsuite_bgc_np import structure_routing as routing
from funsuite_bgc_np.assembly_alternatives import DomainCalls, choose_options
from funsuite_bgc_np.consolidation.models import (
    ADomainFeature,
    ConsolidatedBGC,
    ConsolidatedSampleReport,
    GeneFeature,
    MobilomeContext,
    PredictorAlternative,
    PredictorCall,
    ChemicalStructureReport,
)
from funsuite_bgc_np.paras import PARAS_MODEL_KEYS, validate_domain
from funsuite_bgc_np.chemical_structure import (
    RAICHU_NRPS_UNKNOWN,
    SUBSTRATE_SOURCE_DOMAIN_CALL,
    SUBSTRATE_SOURCE_FIRST_DRAWABLE,
    AntiSmashHarvester,
    ParasRunner,
    RaichuRunner,
    ChemicalStructurePredictor,
)

A_ASSEMBLE, REVIEW = routing.A_ASSEMBLE, routing.REVIEW
METHOD = "upstream:paras@2.0.2-zenodo-18682178"

#: The 37 substrates of the standard PARAS model (``parasect/data/included_substrates/paras.txt`` of ``paras`` 2.0.2).
PARAS_STANDARD_SUBSTRATES = (
    "2,3-diaminopropionic acid", "2,3-dihydroxybenzoic acid", "2,4-diaminobutyric acid", "2-aminoadipic acid",
    "2-aminoisobutyric acid", "3,5-dihydroxyphenylglycine", "4-hydroxyphenylglycine", "4R-hydroxyproline", "D-alanine",
    "N5-acetyl-N5-hydroxyornithine", "N5-formyl-N5-hydroxyornithine", "N5-hydroxyornithine", "R-beta-hydroxytyrosine",
    "alanine", "anthranilic acid", "arginine", "asparagine", "aspartic acid", "beta-alanine", "cysteine", "glutamic acid",
    "glutamine", "glycine", "histidine", "homoserine", "isoleucine", "leucine", "lysine", "ornithine", "phenylalanine",
    "pipecolic acid", "proline", "serine", "threonine", "tryptophan", "tyrosine", "valine",
)  # fmt: skip
#: The one PARAS name RAIChU's ``metadata.txt`` does not list (T453): every other of the 37 is drawable.
NO_RAICHU_NAME = {"2-aminoisobutyric acid"}
#: antiSMASH's / MASPR's three-letter code of the PARAS names that have one (the spellings Chemical Structure meets for the same substrate).
THREE_LETTER = {
    "alanine": "Ala", "arginine": "Arg", "asparagine": "Asn", "aspartic acid": "Asp", "cysteine": "Cys",
    "glutamic acid": "Glu", "glutamine": "Gln", "glycine": "Gly", "histidine": "His", "isoleucine": "Ile",
    "leucine": "Leu", "lysine": "Lys", "ornithine": "Orn", "phenylalanine": "Phe", "pipecolic acid": "Pip",
    "proline": "Pro", "serine": "Ser", "threonine": "Thr", "tryptophan": "Trp", "tyrosine": "Tyr", "valine": "Val",
    "D-alanine": "D-Ala",
}  # fmt: skip

# Two A domains in one protein (their own sequences, as antiSMASH translates an aSDomain) and a second one-domain protein.
DOM1 = "MKLVDWEQRTSYPAHG" * 20  # 320 residues
DOM2 = "WQEDRTLKSPHYGMNC" * 20
DOM3 = "TYHGKLMNPQRSWDEV" * 20
PROTEIN_A = "M" + "G" * 99 + DOM1 + "S" * 200 + DOM2 + "E" * 80  # DOM1 at 101-420, DOM2 at 621-940
PROTEIN_B = "M" + "A" * 49 + DOM3 + "K" * 40  # DOM3 at 51-370


# ---------------------------------------------------------------------------------------------
# Stand-ins
# ---------------------------------------------------------------------------------------------


def paras_row(protein: str, nr: int, start0: int, end: int, *calls: tuple[str, float]) -> dict[str, Any]:
    """One A domain as the PARAS driver answers it (upstream's 0-based slice start)."""
    return {
        "protein": protein,
        "domain_nr": nr,
        "start": start0,
        "end": end,
        "sequence": "X" * (end - start0),
        "signature": "DVWHVSLIDK",
        "extended_signature": "S" * 34,
        "predictions": [{"substrate": s, "probability": p, "smiles": f"SMILES[{s}]"} for s, p in calls],
        "n_substrates": 37,
    }


TOP5_A1 = (("proline", 0.41), ("leucine", 0.2), ("valine", 0.15), ("serine", 0.09), ("alanine", 0.05), ("tyrosine", 0.04))
ROWS = {
    "GA": [paras_row("GA", 1, 90, 430, *TOP5_A1), paras_row("GA", 2, 615, 950, ("tryptophan", 0.88), ("phenylalanine", 0.07))],
    "GB": [paras_row("GB", 1, 45, 380, ("anthranilic acid", 0.92), ("tryptophan", 0.05))],
}


class FakeParasDriver:
    """The ``ParasDriver`` interface, answering from ``rows`` (validated as the real launcher validates them)."""

    def __init__(self, rows: dict[str, list[dict[str, Any]]] | None = None) -> None:
        self.rows = rows if rows is not None else ROWS
        self.batches: list[list[str]] = []
        self.runs = 0
        self.versions = {"paras": "2.0.2", "sklearn": "1.8.0"}
        self.time_limit = None

    def predict(self, proteins: Any, model: str = "paras", top_n: int | None = 5, profile_alignment: bool = False):
        self.runs += 1
        self.batches.append([name for name, _ in proteins.proteins])
        answer = [json.loads(json.dumps(row)) for name, _ in proteins.proteins for row in self.rows.get(name, [])]
        for row in answer:
            row["predictions"] = row["predictions"][:top_n]
        return [validate_domain(row) for row in answer], None if answer else "no adenylation domains found"


def runner(rows: dict[str, list[dict[str, Any]]] | None = None, model: str = "paras") -> tuple[ParasRunner, FakeParasDriver]:
    driver = FakeParasDriver(rows)
    return ParasRunner(model=model, driver=driver), driver


def a_domain(domain_id: str, locus_tag: str, sequence: str | None, *calls: tuple[str, str], **extra: Any) -> ADomainFeature:
    """An A domain with ``calls`` ((tool, substrate), in rank order); the first is the headline."""
    head = calls[0] if calls else None
    return ADomainFeature(
        domain_id=domain_id,
        locus_tag=locus_tag,
        domain_type="A",
        sequence=sequence,
        predicted_substrate=head[1] if head else None,
        tool=head[0] if head else "Stachelhaus-NN",
        method=None if head else "not_computed",
        predictor_calls=[PredictorCall(tool=t, substrate=s, rank=r) for r, (t, s) in enumerate(calls, start=1)],
        **extra,
    )


AS, NN, MASPR = "antiSMASH_NRPSPredictor", "Stachelhaus-NN", "MASPR"
PROTEINS = {"GA": PROTEIN_A, "GB": PROTEIN_B}


def ga_domains(*calls_per_domain: tuple[tuple[str, str], ...]) -> list[ADomainFeature]:
    first, second = (calls_per_domain + ((), ()))[:2]
    return [a_domain("GA_A1", "GA", DOM1, *first), a_domain("GA_A2", "GA", DOM2, *second)]


# ---------------------------------------------------------------------------------------------
# The join
# ---------------------------------------------------------------------------------------------


class TestTheJoin:
    def test_each_a_domain_gets_the_paras_domain_it_overlaps_with_upstreams_own_numbers(self) -> None:
        paras, driver = runner()
        out = paras.annotate("BGC_1", ga_domains(((AS, "Pro"),), ((AS, "Trp"),)), {"GA"}, PROTEINS)
        first, second = out
        call = first.predictor_calls[-1]
        assert (call.tool, call.method, call.substrate, call.confidence, call.rank, call.score_type) == (
            "PARAS", METHOD, "proline", 0.41, 2, "vote_fraction"
        )
        # decision 56 (T453): of the rest of upstream's top 5 (the sixth substrate is past --top-n 5) a call keeps the substrates with a
        # vote fraction of 0.05 or more, at most 3, as upstream ranked them; the whole top 5 stays in `metadata.paras_domain.ranked`
        assert [(a.substrate, a.confidence, a.rank) for a in call.alternatives] == [("leucine", 0.2, 2), ("valine", 0.15, 3), ("serine", 0.09, 4)]
        assert second.predictor_calls[-1].substrate == "tryptophan"
        # what upstream said about the domain, and where Chemical Structure's own domain lies in the protein (1-based inclusive)
        assert first.metadata["paras_domain"] == {
            "model": "paras", "protein": "GA", "domain_nr": 1, "domain_start": 91, "domain_end": 430,
            "chemical_structure_start": 101, "chemical_structure_end": 420, "signature": "DVWHVSLIDK", "extended_signature": "S" * 34,
            "substrate_smiles": "SMILES[proline]",
            "ranked": [
                {"substrate": s, "confidence": c, "rank": r}
                for r, (s, c) in enumerate((("proline", 0.41), ("leucine", 0.2), ("valine", 0.15), ("serine", 0.09), ("alanine", 0.05)), start=1)
            ],
        }  # fmt: skip
        # the headline is untouched: PARAS is one more call, not a new producer of the domain's substrate
        assert (first.predicted_substrate, first.tool) == ("Pro", AS)
        assert driver.runs == 1 and paras.called == {"GA_A1", "GA_A2"}

    def test_the_domains_are_numbered_by_where_they_lie_in_the_protein_not_by_list_order(self) -> None:
        paras, _ = runner()
        out = paras.annotate("BGC_1", list(reversed(ga_domains(((AS, "Pro"),), ((AS, "Trp"),)))), {"GA"}, PROTEINS)
        assert [(d.domain_id, d.predictor_calls[-1].substrate) for d in out] == [("GA_A2", "tryptophan"), ("GA_A1", "proline")]

    @pytest.mark.parametrize(
        ("rows", "why"),
        [
            ({"GA": ROWS["GA"][:1]}, "PARAS found 1 A domain(s) in GA, Chemical Structure isolated 2"),
            ({"GA": [*ROWS["GA"], paras_row("GA", 3, 960, 990, ("glycine", 0.5))]}, "PARAS found 3 A domain(s) in GA"),
            ({"GA": []}, "PARAS found 0 A domain(s) in GA"),
            # the counts agree and the first pair does not overlap: no pairing by order alone
            ({"GA": [paras_row("GA", 1, 450, 600, ("proline", 0.4)), ROWS["GA"][1]]}, "does not overlap Chemical Structure's A domain 1"),
        ],
    )
    def test_a_protein_whose_paras_domains_are_not_chemical_structures_gets_no_call_and_a_warning(self, rows: dict, why: str) -> None:
        paras, _ = runner(rows)
        out = paras.annotate("BGC_1", ga_domains(((AS, "Pro"),), ((AS, "Trp"),)), {"GA"}, PROTEINS)
        for dom in out:
            assert [c.tool for c in dom.predictor_calls] == [AS]  # no PARAS call on any domain of the protein
            assert why in dom.metadata["paras_note"]
        warnings = paras.take_warnings("BGC_1")
        assert [w["stage"] for w in warnings] == ["paras"] and why in warnings[0]["message"]
        assert paras.called == set() and paras.not_called == {"GA_A1", "GA_A2"}

    @pytest.mark.parametrize(
        ("sequence", "why"),
        [
            # T765: a domain with no sequence of its own is joined only when each count is exactly one (two A domains here)
            (None, "has no sequence of its own, so it cannot be placed in the protein of GA"),
            ("NOTINTHEPROTEIN", "has no sequence that lies exactly once"),
        ],
    )
    def test_a_domain_that_cannot_be_placed_in_the_protein_blocks_the_protein(self, sequence: str | None, why: str) -> None:
        paras, _ = runner()
        domains = [a_domain("GA_A1", "GA", sequence, (AS, "Pro")), a_domain("GA_A2", "GA", DOM2, (AS, "Trp"))]
        out = paras.annotate("BGC_1", domains, {"GA"}, PROTEINS)
        assert all(len(d.predictor_calls) == 1 and why in d.metadata["paras_note"] for d in out)

    def test_a_protein_with_no_sequence_is_not_asked(self) -> None:
        paras, driver = runner()
        out = paras.annotate("BGC_1", ga_domains(((AS, "Pro"),), ((AS, "Trp"),)), {"GA"}, {})
        assert driver.runs == 0
        assert all("no protein sequence for GA" in d.metadata["paras_note"] for d in out)

    def test_only_the_a_domains_of_the_proteins_the_route_allows_are_touched(self) -> None:
        paras, driver = runner()
        at = ADomainFeature(domain_id="GA_AT1", locus_tag="GA", domain_type="AT", tool=AS, predicted_substrate="mal")
        other = a_domain("GB_A1", "GB", DOM3, (AS, "Ala"))
        out = paras.annotate("BGC_1", [*ga_domains(((AS, "Pro"),), ((AS, "Trp"),)), at, other], {"GA"}, PROTEINS)
        assert out[2] is at and out[3] is other
        assert driver.batches == [["GA"]]

    def test_one_driver_process_per_sample_and_none_for_what_is_answered(self) -> None:
        paras, driver = runner()
        paras.prepare(PROTEINS)
        paras.annotate("BGC_1", ga_domains(((AS, "Pro"),), ((AS, "Trp"),)), {"GA"}, PROTEINS)
        paras.annotate("BGC_2", [a_domain("GB_A1", "GB", DOM3, (AS, "Ala"))], {"GB"}, PROTEINS)
        paras.prepare(PROTEINS)
        assert driver.runs == 1 and driver.batches == [["GA", "GB"]]

    def test_joining_twice_adds_the_call_once(self) -> None:
        paras, _ = runner()
        once = paras.annotate("BGC_1", ga_domains(((AS, "Pro"),), ((AS, "Trp"),)), {"GA"}, PROTEINS)
        twice = paras.annotate("BGC_1", once, {"GA"}, PROTEINS)
        assert [len(d.predictor_calls) for d in twice] == [2, 2]

    def test_a_warning_is_handed_out_once_per_bgc(self) -> None:
        paras, _ = runner({"GA": []})
        for _ in range(3):  # the route's gate G5 and the record read the same domains
            paras.annotate("BGC_1", ga_domains(((AS, "Pro"),), ((AS, "Trp"),)), {"GA"}, PROTEINS)
        assert len(paras.take_warnings("BGC_1")) == 1 and paras.take_warnings("BGC_1") == []

    def test_parasect_calls_are_labelled_parasect_with_their_own_number(self) -> None:
        paras, _ = runner(model="parasect")
        out = paras.annotate("BGC_1", [a_domain("GB_A1", "GB", DOM3, (AS, "Ala"))], {"GB"}, PROTEINS)
        call = out[0].predictor_calls[-1]
        assert (call.tool, call.method, call.score_type) == (
            "PARASECT", "upstream:parasect@2.0.2-zenodo-18682178", "interaction_probability"
        )

    def test_the_report_names_what_answered(self) -> None:
        paras, _ = runner()
        paras.annotate("BGC_1", ga_domains(((AS, "Pro"),), ((AS, "Trp"),)), {"GA"}, PROTEINS)
        meta = paras.report_metadata()
        assert {k: meta[k] for k in ("tool", "model", "method", "model_file", "score_kind", "top_n", "driver_runs")} == {
            "tool": "PARAS", "model": "paras", "method": METHOD, "model_file": "model.paras.gz",
            "score_kind": "vote_fraction", "top_n": 5, "driver_runs": 1,
        }  # fmt: skip
        assert meta["model_sha256"] == "07afc27ababce8bc37f6621ac59d9f4609f024080b36d81be92d10286fc38198"
        assert (meta["proteins_asked"], meta["domains_found"], meta["domains_joined"], meta["domains_not_joined"]) == (1, 2, 2, 0)
        assert "after every call the run already made" in meta["rank_rule"]  # the specificity runner's rank; the selection's order is substrate_selection's

    @pytest.mark.parametrize(("model", "top_n"), [("paras-bogus", 5), ("paras", 0)])
    def test_an_unknown_model_or_no_top_n_is_refused(self, model: str, top_n: int) -> None:
        with pytest.raises(ValueError):
            ParasRunner(model=model, top_n=top_n, driver=FakeParasDriver())


# ---------------------------------------------------------------------------------------------
# T765: a domain with no sequence of its own, and the protein from the BGC Mining GenBank
# ---------------------------------------------------------------------------------------------

SINGLE_JOIN = "funsuite-heuristic:paras-single-a-domain-join"
NO_SEQUENCE_NOTE = "no sequence: f-BGM wrote no translation for this domain"


def f_bgm_domain(domain_id: str, locus_tag: str) -> ADomainFeature:
    """An A domain as a BGC Mining domain entry (f-BGM, FunBGCeX) gives it: the gene's span, no sequence, no call."""
    return a_domain(domain_id, locus_tag, None, metadata={"source": "f-BGM", "original_domain": "AMP-binding", "sequence_note": NO_SEQUENCE_NOTE})


class TestADomainWithNoSequenceOfItsOwn:
    """The user's answer of 2026-11-08 ("give PARAS the protein"): a domain whose source wrote no sequence has no place in the protein, so
    the usual join (``(locus_tag, domain_nr)`` and overlapping residues) cannot place it. It is joined only when the protein holds
    exactly one A domain both for PARAS and for Chemical Structure, and the call says how it was joined."""

    def test_the_one_a_domain_of_the_protein_takes_the_one_paras_found(self) -> None:
        paras, _ = runner()
        (out,) = paras.annotate("BGC_1", [f_bgm_domain("GB_A1", "GB")], {"GB"}, PROTEINS)
        call = out.predictor_calls[-1]
        assert (call.tool, call.method, call.substrate, call.confidence, call.join_method) == (
            "PARAS", METHOD, "anthranilic acid", 0.92, SINGLE_JOIN
        )  # fmt: skip
        # the call is upstream's; the join is FunSuite's, and says there was no Chemical Structure residue to check it against
        assert out.metadata["paras_domain"]["join_method"] == SINGLE_JOIN
        assert out.metadata["paras_domain"]["chemical_structure_start"] is None and out.metadata["paras_domain"]["chemical_structure_end"] is None
        assert (out.metadata["paras_domain"]["domain_start"], out.metadata["paras_domain"]["domain_end"]) == (46, 380)
        assert "paras_note" not in out.metadata
        # no other predictor called it: the call is its headline, as for any domain only PARAS calls
        assert (out.predicted_substrate, out.tool) == ("anthranilic acid", "PARAS")
        meta = paras.report_metadata()
        assert (meta["domains_joined"], meta["domains_not_joined"], meta["domains_joined_single_a_domain"]) == (1, 0, 1)
        assert paras.take_warnings("BGC_1") == []
        # the contract: the field round-trips, and is left out of a call that did not need it
        assert PredictorCall.model_validate_json(call.model_dump_json()) == call and json.loads(call.model_dump_json())["join_method"] == SINGLE_JOIN

    def test_the_usual_join_records_no_join_method(self) -> None:
        paras, _ = runner()
        out = paras.annotate("BGC_1", ga_domains(((AS, "Pro"),), ((AS, "Trp"),)), {"GA"}, PROTEINS)
        for dom in out:
            assert dom.predictor_calls[-1].join_method is None and "join_method" not in json.loads(dom.predictor_calls[-1].model_dump_json())
            assert "join_method" not in dom.metadata["paras_domain"]
        assert "domains_joined_single_a_domain" not in paras.report_metadata()

    @pytest.mark.parametrize(
        ("rows", "domains", "why"),
        [
            # PARAS found two A domains in a protein Chemical Structure has one unsequenced domain of: which one is it? Not guessed.
            ({"GA": ROWS["GA"]}, [f_bgm_domain("GA_A1", "GA")], "PARAS found 2 A domain(s) in it and Chemical Structure isolated 1"),
            # Chemical Structure has two, one of them unsequenced, and PARAS found one
            (
                {"GA": ROWS["GA"][:1]},
                [f_bgm_domain("GA_A1", "GA"), a_domain("GA_A2", "GA", DOM2, (AS, "Trp"))],
                "PARAS found 1 A domain(s) in it and Chemical Structure isolated 2",
            ),
            # two unsequenced domains and two PARAS domains: equal counts, but never paired by order
            ({"GA": ROWS["GA"]}, [f_bgm_domain("GA_A1", "GA"), f_bgm_domain("GA_A2", "GA")], "PARAS found 2 A domain(s) in it and Chemical Structure isolated 2"),
            # PARAS found none
            ({"GA": []}, [f_bgm_domain("GA_A1", "GA")], "PARAS found 0 A domain(s) in it and Chemical Structure isolated 1"),
        ],
    )
    def test_any_other_count_joins_nothing_and_the_note_says_the_counts(self, rows: dict, domains: list[ADomainFeature], why: str) -> None:
        paras, _ = runner(rows)
        out = paras.annotate("BGC_1", domains, {"GA"}, PROTEINS)
        for dom in out:
            assert not any(c.tool == "PARAS" for c in dom.predictor_calls)
            assert why in dom.metadata["paras_note"] and "no protein sequence" not in dom.metadata["paras_note"]
        (warning,) = paras.take_warnings("BGC_1")
        assert warning["stage"] == "paras" and why in warning["message"]
        assert paras.called == set() and paras.called_single_a_domain == set()

    def test_a_domain_with_a_sequence_is_still_placed_by_its_residues_beside_one_without(self) -> None:
        """Two domains, one placed and one not, are not the single-domain case: the placed one does not make the other joinable."""
        paras, _ = runner()
        out = paras.annotate("BGC_1", [a_domain("GA_A1", "GA", DOM1, (AS, "Pro")), f_bgm_domain("GA_A2", "GA")], {"GA"}, PROTEINS)
        assert all(not any(c.tool == "PARAS" for c in d.predictor_calls) for d in out)

    def test_a_protein_that_is_asked_once_serves_the_single_domain_join_too(self) -> None:
        paras, driver = runner()
        paras.prepare({"GB": PROTEIN_B})
        paras.annotate("BGC_1", [f_bgm_domain("GB_A1", "GB")], {"GB"}, {"GB": PROTEIN_B})
        assert driver.runs == 1 and driver.batches == [["GB"]]


def write_genbank(path: Path, *, locus_tag: str = "GA", start: int = 1, end: int = 1263, protein: str | None = PROTEIN_B, scaffold: str = "scaffold_1") -> Path:
    """A one-record GenBank with one CDS (1-based inclusive ``start`` .. ``end``) carrying ``protein`` as its ``/translation`` (``None``: none)."""
    from Bio import SeqIO
    from Bio.Seq import Seq
    from Bio.SeqFeature import FeatureLocation, SeqFeature
    from Bio.SeqRecord import SeqRecord

    record = SeqRecord(Seq("A" * 1300), id=scaffold, name=scaffold, description="synthetic")
    record.annotations["molecule_type"] = "DNA"
    qualifiers: dict[str, list[str]] = {"locus_tag": [locus_tag]}
    if protein is not None:
        qualifiers["translation"] = [protein]
    record.features.append(SeqFeature(FeatureLocation(start - 1, end, strand=1), type="CDS", qualifiers=qualifiers))
    SeqIO.write([record], str(path), "genbank")
    return path


ONE_A_DOMAIN_IN_GA = {"GA": [paras_row("GA", 1, 45, 380, ("proline", 0.7))]}


class TestTheProteinFromTheBgcMiningGenbank:
    """The same answer, the protein: a gene the antiSMASH harvest holds none of (f-BGM named it in a BGC antiSMASH did not predict) has its
    ``/translation`` in the GenBank BGC Mining wrote beside its report, the one BGC Annotate reads, and PARAS is asked about that whole protein."""

    @staticmethod
    def _gene_bgc() -> ConsolidatedBGC:
        return ConsolidatedBGC(
            consolidated_id="BGC_042_scaffold_1",
            scaffold="scaffold_1",
            consensus_class="NRPS",
            consensus_tier="High",
            max_start=1,
            max_end=1263,
            genes=[GeneFeature(locus_tag="GA", start=1, end=1263, strand=1, is_core=True)],
            mobilome=MobilomeContext(),
        )

    def _sample(self, tmp_path: Path, genbank: bool | dict[str, Any] = True) -> Path:
        report = ConsolidatedSampleReport(sample_id="S", created_at="2026-11-08T00:00:00Z", bgcs=[self._gene_bgc()])
        path = tmp_path / "consolidated" / "fungi_bgc_consolidated.json"
        path.parent.mkdir(parents=True)
        path.write_text(report.model_dump_json(), encoding="utf-8")
        if genbank:
            write_genbank(path.with_suffix(".gbk"), **(genbank if isinstance(genbank, dict) else {}))
        return path

    @pytest.fixture
    def f_bgm_line(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """An NRPS-like core (route A_PARTIAL) whose one A domain is f-BGM's, with no sequence; the antiSMASH harvest holds nothing."""
        from routing_testkit import nrps_like

        with_evidence(monkeypatch, [nrps_like("GA")])
        monkeypatch.setattr(ChemicalStructurePredictor, "_specificity_domains", lambda self, *a, **k: [f_bgm_domain("GA_A1", "GA")])
        monkeypatch.setattr(AntiSmashHarvester, "harvest_domains", staticmethod(lambda *_args, **_kwargs: {}))

    def _run(self, tmp_path: Path, rows: dict, **sample: Any) -> tuple[ChemicalStructureReport, FakeParasDriver, ParasRunner]:
        paras, driver = runner(rows)
        out = tmp_path / "chemical_structure" / "chemical_structure.json"
        report = ChemicalStructurePredictor(paras=paras).process_sample(self._sample(tmp_path, **sample), out, skip_bgc_map=True)
        return report, driver, paras

    def test_paras_is_asked_about_the_genbank_protein_and_the_call_says_how_it_was_joined(self, tmp_path: Path, f_bgm_line: None) -> None:
        report, driver, paras = self._run(tmp_path, {"GA": [paras_row("GA", 1, 45, 380, ("proline", 0.7), ("serine", 0.1))]})
        assert driver.batches == [["GA"]] and driver.runs == 1  # one driver process, the protein of the GenBank
        assert paras._asked == {"GA": PROTEIN_B}
        (record,) = report.predictions
        (domain,) = record.a_domains
        assert (domain.predicted_substrate, domain.tool) == ("proline", "PARAS")
        assert domain.predictor_calls[-1].join_method == SINGLE_JOIN and domain.metadata["paras_domain"]["join_method"] == SINGLE_JOIN
        assert "paras_note" not in domain.metadata and "chemical_structure_warnings" not in record.metadata
        assert report.metadata["paras"]["domains_joined_single_a_domain"] == 1 and report.metadata["paras"]["domains_not_joined"] == 0
        written = json.loads((tmp_path / "chemical_structure" / "chemical_structure.json").read_text(encoding="utf-8"))
        ChemicalStructureReport.model_validate(written)  # the report loads back, join_method and all
        assert written["predictions"][0]["a_domains"][0]["predictor_calls"][-1]["join_method"] == SINGLE_JOIN

    def test_two_a_domains_in_the_protein_join_nothing_and_the_warning_says_the_counts(self, tmp_path: Path, f_bgm_line: None) -> None:
        report, driver, _ = self._run(tmp_path, {"GA": ROWS["GA"]})
        assert driver.batches == [["GA"]]  # the protein was asked: the reason is not "no protein sequence"
        (record,) = report.predictions
        (warning,) = record.metadata["chemical_structure_warnings"]
        assert warning["stage"] == "paras" and "PARAS found 2 A domain(s) in it and Chemical Structure isolated 1" in warning["message"]
        assert "no protein sequence" not in warning["message"] and not record.a_domains[0].predictor_calls

    @pytest.mark.parametrize(
        ("genbank", "why"),
        [
            (False, "fungi_bgc_consolidated.gbk could not be read (OSError: fungi_bgc_consolidated.gbk is not there)"),
            ({"locus_tag": "OTHER"}, "fungi_bgc_consolidated.gbk has no protein for it (it has no CDS with locus tag GA at that place)"),
            ({"start": 2, "end": 1263}, "has no protein for it (it has no CDS with locus tag GA at that place)"),  # another span: not this gene
            ({"scaffold": "scaffold_9"}, "has no protein for it (it has no CDS with locus tag GA at that place)"),  # another record
        ],
    )
    def test_a_gene_the_genbank_gives_no_protein_of_says_why_and_is_not_asked(
        self, tmp_path: Path, f_bgm_line: None, genbank: Any, why: str
    ) -> None:
        report, driver, _ = self._run(tmp_path, ONE_A_DOMAIN_IN_GA, genbank=genbank)
        assert driver.runs == 0  # nothing to ask PARAS about
        (record,) = report.predictions
        (warning,) = record.metadata["chemical_structure_warnings"]
        assert warning["message"].startswith("no protein sequence for GA: the antiSMASH harvest holds none and ")
        assert why in warning["message"] and warning["message"].endswith(": PARAS was not asked about it")
        assert record.a_domains[0].metadata["paras_note"] == warning["message"]

    def test_the_antismash_harvests_protein_is_used_when_it_has_one(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """The harvest is the protein's own source: the GenBank is not read for a gene the harvest holds a protein of."""
        with_evidence(monkeypatch, nrps_line("GA"))
        monkeypatch.setattr(ChemicalStructurePredictor, "_specificity_domains", lambda self, *a, **k: ga_domains())
        monkeypatch.setattr(AntiSmashHarvester, "harvest_domains", staticmethod(lambda *_args, **_kwargs: GA_HARVEST))
        monkeypatch.setattr(RaichuRunner, "predict_structure", lambda self, *a, **k: {"smiles": None, "details": {}})
        read: list[str] = []

        def reading(genbank: Any, wanted: Any) -> Any:
            read.append(str(genbank))
            return {}

        monkeypatch.setattr("funsuite_bgc_np.chemical_structure.read_gene_translations", reading)
        paras, driver = runner()
        out = tmp_path / "chemical_structure" / "chemical_structure.json"
        ChemicalStructurePredictor(paras=paras).process_sample(self._sample(tmp_path), out, skip_bgc_map=True)
        assert driver.batches == [["GA"]] and paras._asked == {"GA": PROTEIN_A} and read == []

    def test_the_genbank_is_read_once_for_all_the_genes(self, tmp_path: Path, f_bgm_line: None, monkeypatch: pytest.MonkeyPatch) -> None:
        import funsuite_bgc_np.chemical_structure as module

        calls: list[set[str]] = []
        real = module.read_gene_translations
        monkeypatch.setattr(module, "read_gene_translations", lambda genbank, wanted: (calls.append(set(wanted)), real(genbank, wanted))[1])
        self._run(tmp_path, ONE_A_DOMAIN_IN_GA)
        assert calls == [{"GA"}]  # one pass: the pre-pass loads it, the records read what it kept

    def test_without_a_named_genbank_nothing_is_read_and_the_note_is_the_old_one(self, f_bgm_line: None) -> None:
        paras, driver = runner()
        predictor = ChemicalStructurePredictor(paras=paras)
        record = predictor.predict_bgc(self._gene_bgc(), antismash_data={}, skip_bgc_map=True, defer_bgc_map=True)
        assert driver.runs == 0
        assert record.a_domains[0].metadata["paras_note"] == "no protein sequence for GA: PARAS was not asked about it"


class TestReadingAGenesTranslation:
    """``genome_io.read_gene_translations``: the one reader of a gene's protein from the GenBank BGC Mining writes (BGC Annotate's scope reads it too)."""

    def test_a_cds_is_found_by_locus_tag_record_and_span(self, tmp_path: Path) -> None:
        from funsuite_bgc_np.consolidation.genome_io import read_gene_translations

        gbk = write_genbank(tmp_path / "x.gbk", protein="MKV")
        assert read_gene_translations(gbk, {"GA": ("scaffold_1", 1, 1263)}) == {"GA": (None, "MKV", None)}
        # a record id without its version names the same scaffold; another span, record or tag does not
        assert "GA" in read_gene_translations(gbk, {"GA": ("scaffold_1.1", 1, 1263)})
        for wanted in ({"GA": ("scaffold_1", 2, 1263)}, {"GA": ("scaffold_2", 1, 1263)}, {"GB": ("scaffold_1", 1, 1263)}):
            assert read_gene_translations(gbk, wanted) == {}

    def test_a_cds_with_no_translation_is_derived_from_its_record_and_a_pseudogene_has_none(self, tmp_path: Path) -> None:
        from funsuite_bgc_np.consolidation.genome_io import read_gene_translations

        # the record is AAAA...: AAA = Lys; 1,263 nt are 421 codons
        derived = read_gene_translations(write_genbank(tmp_path / "x.gbk", protein=None), {"GA": ("scaffold_1", 1, 1263)})
        assert derived["GA"][1] == "K" * 421 and derived["GA"][2] is None

    def test_a_file_with_no_record_raises(self, tmp_path: Path) -> None:
        from funsuite_bgc_np.consolidation.genome_io import GenBankHoldsNoRecord, read_gene_translations

        empty = tmp_path / "empty.gbk"
        empty.write_text("", encoding="utf-8")
        with pytest.raises(GenBankHoldsNoRecord):
            read_gene_translations(empty, {"GA": ("scaffold_1", 1, 1263)})


# ---------------------------------------------------------------------------------------------
# The rank: after antiSMASH and MASPR, and the first-drawable headline
# ---------------------------------------------------------------------------------------------


class TestTheRank:
    @pytest.mark.parametrize(
        "calls",
        [
            ((MASPR, "Leu"), (AS, "Pro"), (NN, "Phe")),  # a --maspr-output file first, then antiSMASH and the matcher
            ((AS, "Pro"), (NN, "Phe")),  # the ensemble
            ((MASPR, "Leu"),),  # --engine maspr
            ((AS, "Pro"),),  # --engine antismash
        ],
    )
    def test_paras_is_ranked_after_every_call_the_run_already_made(self, calls: tuple) -> None:
        paras, _ = runner()
        dom = paras.annotate("BGC_1", [a_domain("GA_A1", "GA", DOM1, *calls), a_domain("GA_A2", "GA", DOM2)], {"GA"}, PROTEINS)[0]
        assert [(c.tool, c.rank) for c in dom.predictor_calls] == [
            *((tool, rank) for rank, (tool, _s) in enumerate(calls, start=1)),
            ("PARAS", len(calls) + 1),
        ]
        assert (dom.predicted_substrate, dom.tool) == (calls[0][1], calls[0][0])  # the headline is the first call's

    def test_a_domain_no_other_predictor_called_takes_paras_as_its_headline(self) -> None:
        paras, _ = runner()
        dom = paras.annotate("BGC_1", [a_domain("GB_A1", "GB", DOM3)], {"GB"}, PROTEINS)[0]
        assert [(c.tool, c.rank) for c in dom.predictor_calls] == [("PARAS", 1)]
        assert (dom.predicted_substrate, dom.tool, dom.method, dom.confidence) == ("anthranilic acid", "PARAS", METHOD, 0.92)
        assert dom.alternative_substrates == [{"substrate": "tryptophan", "confidence": 0.05, "rank": 2}]

    def test_the_headline_takes_paras_only_when_no_earlier_call_can_be_drawn(self) -> None:
        paras, _ = runner({"GB": [paras_row("GB", 1, 45, 380, ("proline", 0.6), ("leucine", 0.2))]})

        def headline(*calls: tuple[str, str]) -> tuple[str, dict[str, Any]]:
            dom = paras.annotate("B", [a_domain("GB_A1", "GB", DOM3, *calls)], {"GB"}, PROTEINS)[0]
            return RaichuRunner.resolve_substrate(dom, is_pks=False)

        # antiSMASH's top call is one RAIChU cannot draw and the matcher's is: the matcher's, never PARAS's
        drawn, provenance = headline((AS, "4clBza"), (NN, "Ala"))
        assert (drawn, provenance["substrate_tool"], provenance["selection_rank"]) == ("alanine", NN, 2)
        assert provenance["substrate_source"] == SUBSTRATE_SOURCE_FIRST_DRAWABLE
        # no earlier call can be drawn: PARAS's (rank 3)
        drawn, provenance = headline((AS, "4clBza"), (NN, "2clBza"))
        assert (drawn, provenance["substrate_tool"], provenance["selection_rank"]) == ("proline", "PARAS", 3)
        # a drawable top call: PARAS changes nothing
        drawn, provenance = headline((AS, "Leu"), (NN, "Phe"))
        assert (drawn, provenance["substrate_tool"], provenance["substrate_source"]) == ("leucine", AS, SUBSTRATE_SOURCE_DOMAIN_CALL)


# ---------------------------------------------------------------------------------------------
# Vocabulary and the alternative assemblies (T234, D19)
# ---------------------------------------------------------------------------------------------


def disagreeing(calls: list[PredictorCall], recorded: list[dict[str, Any]] | None = None, cap: int = 8) -> list:
    return choose_options(
        [DomainCalls("D1", "G", calls, recorded or [], None)], cap, RaichuRunner.map_substrate, RAICHU_NRPS_UNKNOWN
    )


class TestTheVocabulary:
    def test_the_standard_model_has_37_substrates_and_36_have_a_raichu_name(self) -> None:
        """T453: decision 56 makes PARAS first in the order, so its words must be drawable: the 22 that have a three-letter code and the
        14 whose full name is verbatim in RAIChU's ``metadata.txt``; PARAS's ``2-aminoisobutyric acid`` is in none."""
        assert len(PARAS_STANDARD_SUBSTRATES) == 37 == len(set(PARAS_STANDARD_SUBSTRATES))
        named = {name for name in PARAS_STANDARD_SUBSTRATES if RaichuRunner.map_substrate(name) is not None}
        assert named == set(PARAS_STANDARD_SUBSTRATES) - NO_RAICHU_NAME and len(named) == 36
        assert set(THREE_LETTER) < named

    @pytest.mark.parametrize("name", PARAS_STANDARD_SUBSTRATES)
    def test_a_paras_word_and_the_three_letter_code_of_the_same_substrate_are_no_disagreement(self, name: str) -> None:
        code = THREE_LETTER.get(name)
        if code is None and name in NO_RAICHU_NAME:
            # no RAIChU name and no three-letter code: told apart by spelling, drawn with the sentinel either way (one option)
            assert RaichuRunner.map_substrate(name) is None
            calls = [PredictorCall(tool=AS, substrate="4clBza", rank=1), PredictorCall(tool="PARAS", substrate=name, rank=2)]
            assert disagreeing(calls) == []
            return
        if code is None:
            # a RAIChU name and no three-letter code (T453): drawable, so against antiSMASH's undrawable 4clBza it is a real option
            assert RaichuRunner.map_substrate(name) is not None
            calls = [PredictorCall(tool=AS, substrate="4clBza", rank=1), PredictorCall(tool="PARAS", substrate=name, rank=2)]
            (domain,) = disagreeing(calls)
            assert [o.raichu_substrate for o in domain.options] == [RAICHU_NRPS_UNKNOWN, RaichuRunner.map_substrate(name)]
            return
        assert RaichuRunner.map_substrate(code) == RaichuRunner.map_substrate(name) is not None
        calls = [PredictorCall(tool=AS, substrate=code, rank=1), PredictorCall(tool="PARAS", substrate=name, rank=2)]
        assert disagreeing(calls) == []

    def test_a_real_difference_between_paras_and_masprs_call_is_one_for_the_alternatives(self) -> None:
        calls = [PredictorCall(tool=MASPR, substrate="Pro", rank=1), PredictorCall(tool="PARAS", substrate="leucine", rank=2)]
        (domain,) = disagreeing(calls)
        assert [(o.substrate, o.raichu_substrate, [p.tool for p in o.predictors]) for o in domain.options] == [
            ("Pro", "proline", [MASPR]), ("leucine", "leucine", ["PARAS"])
        ]

    def test_paras_top_k_follows_the_headline_tools_and_enters_only_while_it_fits_the_cap(self) -> None:
        paras_call = PredictorCall(
            tool="PARAS",
            substrate="leucine",
            rank=2,
            alternatives=[
                PredictorAlternative(substrate=s, confidence=c, rank=r)
                for r, (s, c) in enumerate((("valine", 0.2), ("Pro", 0.1), ("serine", 0.05), ("glycine", 0.01)), start=2)
            ],
        )
        calls = [PredictorCall(tool=AS, substrate="Pro", rank=1), paras_call]
        recorded = [{"substrate": "Tyr", "confidence": 1.0}]  # the headline tool's (antiSMASH's) own top-k comes first
        (domain,) = disagreeing(calls, recorded, cap=4)
        # Pro (the headline's, PARAS's "Pro" folded into it), leucine (PARAS's call), then the top-k while it fits 4:
        # antiSMASH's Tyr first, then PARAS's valine; serine and glycine would exceed the cap
        assert [o.substrate for o in domain.options] == ["Pro", "leucine", "Tyr", "valine"]
        assert domain.top_k_skipped == ["serine", "glycine"]

    def test_a_domain_whose_calls_record_no_alternatives_reads_the_headline_tools_top_k_only(self) -> None:
        calls = [PredictorCall(tool=AS, substrate="Pro", rank=1), PredictorCall(tool=NN, substrate="Leu", rank=2)]
        recorded = [{"substrate": "Tyr"}, {"substrate": "Phe"}]
        assert DomainCalls("D1", "G", calls, recorded).top_k() == recorded


# ---------------------------------------------------------------------------------------------
# The record: gate G5, the report, and a run without --paras
# ---------------------------------------------------------------------------------------------


#: The BGC Mining antiSMASH harvest of gene GA: its two A domains, each with the gene's parent CDS translation (``protein``), the
#: one place PARAS's protein is read from (T356: the consolidated gene carries no translation).
GA_HARVEST = {
    "GA": [
        {"domain_id": f"GA_A{n}", "locus_tag": "GA", "domain_type": "A", "sequence": dom, "protein": PROTEIN_A}
        for n, dom in ((1, DOM1), (2, DOM2))
    ]
}


def nrps_bgc() -> ConsolidatedBGC:
    return ConsolidatedBGC(
        consolidated_id="BGC_001_scaffold_1",
        scaffold="scaffold_1",
        consensus_class="NRPS",
        consensus_tier="High",
        max_start=1000,
        max_end=40000,
        genes=[GeneFeature(locus_tag="GA", start=1000, end=5000, strand=1, is_core=True)],
        mobilome=MobilomeContext(),
    )


@pytest.fixture
def uncalled_line(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """An NRPS line (gene GA, two A domains) that passes G1 to G4 and G6 and whose A domains no in-process predictor calls."""
    with_evidence(monkeypatch, nrps_line("GA"))
    monkeypatch.setattr(ChemicalStructurePredictor, "_specificity_domains", lambda self, *a, **k: ga_domains())
    drawn: list[str] = []

    def structure(self: Any, bgc: ConsolidatedBGC, domains: Any, **kwargs: Any) -> dict[str, Any]:
        drawn.extend(str(d.predicted_substrate) for d in domains)
        return {"smiles": None, "details": {"source_mode": "none"}}

    monkeypatch.setattr(RaichuRunner, "predict_structure", structure)
    return drawn


class TestTheRecord:
    def test_a_domain_only_paras_calls_passes_gate_g5(self, uncalled_line: list[str]) -> None:
        without = ChemicalStructurePredictor().predict_bgc(nrps_bgc(), antismash_data=GA_HARVEST, skip_bgc_map=True, defer_bgc_map=True)
        assert without.structure_route == REVIEW
        assert routing.A_DOMAIN_UNCALLED in [r.code for r in without.route_reasons]

        paras, _ = runner()
        predictor = ChemicalStructurePredictor(paras=paras)
        record = predictor.predict_bgc(nrps_bgc(), antismash_data=GA_HARVEST, skip_bgc_map=True, defer_bgc_map=True)
        assert record.structure_route == A_ASSEMBLE
        assert [(d.tool, d.predicted_substrate) for d in record.a_domains] == [("PARAS", "proline"), ("PARAS", "tryptophan")]
        assert uncalled_line == ["proline", "tryptophan"]  # RAIChU was given PARAS's calls (the first drawable, rank 1)
        assert record.metadata["tools_executed"][-2:] == ["PARAS", "RAIChU"]

    def test_the_paras_warning_reaches_the_record_and_the_report_once(self, uncalled_line: list[str]) -> None:
        paras, _ = runner({"GA": ROWS["GA"][:1]})
        predictor = ChemicalStructurePredictor(paras=paras)
        record = predictor.predict_bgc(nrps_bgc(), antismash_data=GA_HARVEST, skip_bgc_map=True, defer_bgc_map=True)
        assert record.structure_route == REVIEW  # nobody called the domains: G5 fails, as without PARAS
        assert [w["stage"] for w in record.metadata["chemical_structure_warnings"]] == ["paras"]
        assert [w["stage"] for w in predictor.chemical_structure_warnings] == ["paras"]

    def _sample(self, tmp_path: Path) -> Path:
        report = ConsolidatedSampleReport(sample_id="S", created_at="2026-10-19T00:00:00Z", bgcs=[nrps_bgc()])
        path = tmp_path / "consolidated" / "fungi_bgc_consolidated.json"
        path.parent.mkdir(parents=True)
        path.write_text(report.model_dump_json(), encoding="utf-8")
        return path

    def test_process_sample_asks_paras_once_and_records_what_answered(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, uncalled_line: list[str]
    ) -> None:
        monkeypatch.setattr(AntiSmashHarvester, "harvest_domains", staticmethod(lambda *_args, **_kwargs: GA_HARVEST))
        paras, driver = runner()
        out = tmp_path / "chemical_structure" / "chemical_structure.json"
        report = ChemicalStructurePredictor(paras=paras).process_sample(self._sample(tmp_path), out, skip_bgc_map=True)
        assert driver.batches == [["GA"]]
        assert report.metadata["paras"]["calls_recorded"] == 2 and report.metadata["paras"]["driver_runs"] == 1
        assert "PARAS (2.0.2)" in report.metadata["tools"]
        written = json.loads(out.read_text(encoding="utf-8"))
        assert [c["score_type"] for c in written["predictions"][0]["a_domains"][0]["predictor_calls"]] == ["vote_fraction"]
        assert all("score_kind" not in call for p in written["predictions"] for d in p["a_domains"] for call in d["predictor_calls"])
        ChemicalStructureReport.model_validate(written)  # the report loads back

    def test_without_paras_the_report_has_no_trace_of_it(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        with_evidence(monkeypatch, nrps_line("GA"))
        monkeypatch.setattr(
            ChemicalStructurePredictor, "_specificity_domains", lambda self, *a, **k: ga_domains(((AS, "Pro"),), ((AS, "Trp"),))
        )
        monkeypatch.setattr(RaichuRunner, "predict_structure", lambda self, *a, **k: {"smiles": None, "details": {}})
        out = tmp_path / "chemical_structure" / "chemical_structure.json"
        report = ChemicalStructurePredictor().process_sample(self._sample(tmp_path), out, skip_bgc_map=True)
        # T453: the selection rule's own record names PARAS (its order, its floor), so only what PARAS itself writes is looked for
        assert "paras" not in report.metadata and not any("PARAS" in tool for tool in report.metadata["tools"])
        assert not any(c.tool == "PARAS" for p in report.predictions for d in p.a_domains for c in d.predictor_calls)
        written = json.loads(out.read_text(encoding="utf-8"))
        # T452: the step's status lists the tool the run did not ask for as `not_requested` (Q9.4); that is the only place PARAS is named
        status = written.pop("step_status")
        assert [t["state"] for t in status["tools"] if t["tool"] == "paras"] == ["not_requested"]
        assert not re.search(r"\"paras\"|\"paras_requested\"|score_kind|\"alternatives\"", json.dumps(written, indent=2))


class TestTheContract:
    def test_a_call_without_the_new_fields_serialises_as_before(self) -> None:
        call = PredictorCall(tool=AS, substrate="Pro", confidence=1.0, rank=1)
        assert json.loads(call.model_dump_json()) == {"tool": AS, "method": None, "substrate": "Pro", "confidence": 1.0, "rank": 1}
        assert set(call.model_dump()) == {"tool", "method", "substrate", "confidence", "rank"}

    def test_an_older_call_loads_and_a_paras_call_round_trips(self) -> None:
        old = PredictorCall.model_validate({"tool": MASPR, "substrate": "Leu", "confidence": None, "rank": 1})
        assert (old.score_type, old.implausible_for_taxon, old.alternatives) == (None, None, [])
        new = PredictorCall(
            tool="PARAS", method=METHOD, substrate="proline", confidence=0.4, rank=2, score_type="vote_fraction",
            alternatives=[PredictorAlternative(substrate="leucine", confidence=0.2, rank=2)],
        )  # fmt: skip
        assert PredictorCall.model_validate_json(new.model_dump_json()) == new

    def test_a_t243_call_names_its_number_score_kind_and_is_read_into_score_type(self) -> None:
        """A report written between T243 and T453 holds ``score_kind``: it is ``score_type`` from T453 on, written once under the new name."""
        t243 = {"tool": "PARAS", "substrate": "proline", "confidence": 0.4, "rank": 2, "score_kind": "vote_fraction"}
        call = PredictorCall.model_validate(t243)
        assert call.score_type == "vote_fraction" and "score_kind" not in call.model_dump()
        assert json.loads(call.model_dump_json())["score_type"] == "vote_fraction"
        # an explicit score_type wins over a stale score_kind
        assert PredictorCall.model_validate({**t243, "score_type": "interaction_probability"}).score_type == "interaction_probability"


# ---------------------------------------------------------------------------------------------
# Opt-in: the CLI, the pre-flight and the Snakemake gate
# ---------------------------------------------------------------------------------------------


class TestOnByDefault:
    """PARAS is on by default since T453 (board decision 56): off only with ``--no-paras`` / ``paras.enabled: false`` / the launcher's box."""

    @pytest.mark.parametrize("engine", ["ensemble", "raichu", "maspr", "antismash"])
    def test_the_chemical_structure_preflight_lists_paras_only_when_asked(self, engine: str) -> None:
        assert "paras" not in setup_tools.required_tools_for_step("chemical_structure", engine=engine)
        assert "paras" in setup_tools.required_tools_for_step("chemical_structure", engine=engine, paras=True)

    @pytest.mark.parametrize(
        ("section", "expected"),
        [
            (None, (True, "paras")),
            ({}, (True, "paras")),
            ({"enabled": False}, (False, "paras")),
            ({"enabled": None}, (True, "paras")),
            ({"enabled": True}, (True, "paras")),
            ({"enabled": "true", "model": "parasect"}, (True, "parasect")),
            ({"enabled": "YES "}, (True, "paras")),
            ({"enabled": 1}, (True, "paras")),
            ({"enabled": " Off "}, (False, "paras")),
            ({"enabled": "0", "model": "paras-all-substrates"}, (False, "paras-all-substrates")),
        ],
    )
    def test_the_gate_and_the_strategy_read_the_same_switch(self, section: Any, expected: tuple[bool, str]) -> None:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "workflow" / "scripts"))
        from strategies.structure_strategies import PARAS_DEFAULT_MODEL, paras_cli_options

        config = {"chemical_structure": {"paras": section}} if section is not None else {}
        asked, model = setup_tools.chemical_structure_paras_from_config(config)
        assert (asked, model) == expected
        assert paras_cli_options(config.get("chemical_structure")) == (["--paras", "--paras-model", model] if asked else ["--no-paras"])
        from funsuite_bgc_np.paras import PARAS_DEFAULT_MODEL as package_default

        assert PARAS_DEFAULT_MODEL == package_default

    def test_the_workflow_knows_the_packages_models(self) -> None:
        common = (Path(__file__).resolve().parents[1] / "workflow" / "rules" / "common.smk").read_text(encoding="utf-8")
        assert f"PARAS_MODEL_KEYS = {tuple(PARAS_MODEL_KEYS)!r}".replace("'", '"') in common
        snakefile = (Path(__file__).resolve().parents[1] / "workflow" / "Snakefile").read_text(encoding="utf-8")
        assert "paras=chemical_structure_paras_from_config(config)[0]" in snakefile

    def _sample(self, tmp_path: Path) -> Path:
        sample = tmp_path / "s" / "consolidated"
        sample.mkdir(parents=True)
        (sample / "fungi_bgc_consolidated.json").write_text(
            ConsolidatedSampleReport(sample_id="s", created_at="2026-10-19T00:00:00Z", bgcs=[]).model_dump_json(),
            encoding="utf-8",
        )
        return tmp_path / "s"

    def _main(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *flags: str) -> tuple[list[str], dict[str, Any]]:
        from types import SimpleNamespace

        from funsuite_bgc_np.cli import main

        gated: list[str] = []
        made: dict[str, Any] = {}
        monkeypatch.setattr("funsuite_bgc_np.cli.ensure_tool_ready", lambda tool, **k: gated.append(tool))

        def predictor(**kwargs: Any) -> Any:
            made.update(kwargs)
            return SimpleNamespace(
                process_sample=lambda **k: SimpleNamespace(
                    total_bgcs=0, tier_a_eligible_count=0, tier_a_bypassed_count=0, predictions=[], route_counts=None, metadata={},
                    step_status=None,
                )
            )

        monkeypatch.setattr("funsuite_bgc_np.cli.ChemicalStructurePredictor", predictor)
        main(["chemical-structure", str(self._sample(tmp_path)), "--skip-bgc-map", "--log-dir", str(tmp_path / "logs"), *flags])
        return gated, made

    def test_the_cli_asks_paras_unless_told_not_to(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        gated, made = self._main(tmp_path, monkeypatch)
        assert "paras" in gated and isinstance(made["paras"], ParasRunner) and made["paras"].model == "paras"

    def test_no_paras_gates_nothing_and_asks_nothing(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        gated, made = self._main(tmp_path, monkeypatch, "--no-paras")
        assert "paras" not in gated and made["paras"] is None

    @pytest.mark.parametrize(("flags", "model"), [(["--paras"], "paras"), (["--paras", "--paras-model", "parasect"], "parasect")])
    def test_the_cli_gates_and_passes_paras_when_asked(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, flags: list[str], model: str
    ) -> None:
        gated, made = self._main(tmp_path, monkeypatch, *flags)
        assert "paras" in gated
        assert isinstance(made["paras"], ParasRunner) and made["paras"].model == model

    def test_a_model_without_paras_is_refused_before_anything_runs(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        with pytest.raises(SystemExit) as stop:
            self._main(tmp_path, monkeypatch, "--no-paras", "--paras-model", "parasect")
        assert stop.value.code == 2 and "cannot be combined with --no-paras" in capsys.readouterr().err

    def test_paras_and_no_paras_are_mutually_exclusive(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        with pytest.raises(SystemExit) as stop:
            self._main(tmp_path, monkeypatch, "--paras", "--no-paras")
        assert stop.value.code == 2

    def test_the_preflight_failure_names_the_setup_command(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """A missing PARAS stops `funsuite chemical-structure --paras` before any work, naming `funsuite setup --tools paras`."""
        from funsuite_bgc_np.cli import main

        monkeypatch.setenv("FUNSUITE_PARAS_DIR", str(tmp_path / "no-models"))
        monkeypatch.setenv("FUNSUITE_PARAS_ENV", str(tmp_path / "no-env"))
        monkeypatch.setattr("funsuite_bgc_np.cli.ChemicalStructurePredictor", lambda **k: pytest.fail("Chemical Structure must not start"))
        # the other Chemical Structure tools pass: only PARAS is checked for real, and it is missing
        real_gate = setup_tools.ensure_tool_ready
        monkeypatch.setattr(
            "funsuite_bgc_np.cli.ensure_tool_ready", lambda tool, **k: real_gate(tool, **k) if tool == "paras" else None
        )
        with pytest.raises(RuntimeError, match=r"funsuite setup --tools paras"):
            main(["chemical-structure", str(self._sample(tmp_path)), "--paras", "--skip-bgc-map", "--log-dir", str(tmp_path / "logs")])


# ---------------------------------------------------------------------------------------------
# Mutants: each guard fails on a copy of the code without the rule it guards
# ---------------------------------------------------------------------------------------------


def load_mutant(module_name: str, mutate: Callable[[str], str]) -> types.ModuleType:
    """The module's source with ``mutate`` applied, executed as a fresh module of the same package."""
    original = importlib.import_module(f"funsuite_bgc_np.{module_name}")
    source = Path(original.__file__).read_text(encoding="utf-8")
    mutated = mutate(source)
    assert mutated != source, "the mutation changed nothing"
    module = types.ModuleType(f"funsuite_bgc_np.{module_name}_t243_mutant")
    module.__package__ = "funsuite_bgc_np"
    module.__file__ = original.__file__
    sys.modules[module.__name__] = module
    exec(compile(mutated, original.__file__, "exec"), module.__dict__)  # noqa: S102 (our own source, mutated)
    return module


def guard_join(module: types.ModuleType) -> None:
    """A protein whose PARAS domains are not Chemical Structure's gets no call: another count, or a pair that does not overlap."""
    for rows in ({"GA": ROWS["GA"][:1] + [paras_row("GA", 2, 10, 40, ("glycine", 0.5))]},
                 {"GA": [paras_row("GA", 1, 450, 600, ("proline", 0.4)), ROWS["GA"][1]]},
                 {"GA": [*ROWS["GA"], paras_row("GA", 3, 960, 990, ("glycine", 0.5))]}):  # fmt: skip
        paras = module.ParasRunner(driver=FakeParasDriver(rows))
        try:
            out = paras.annotate("B", ga_domains(((AS, "Pro"),), ((AS, "Trp"),)), {"GA"}, PROTEINS)
        except ValueError as exc:  # zip(strict=True) of a mutant that pairs by order
            raise AssertionError(f"the join crashed instead of refusing: {exc}") from exc
        if any(len(d.predictor_calls) != 1 for d in out):
            raise AssertionError("a protein whose PARAS domains are not Chemical Structure's got a PARAS call")


def guard_single_a_domain_join(module: types.ModuleType) -> None:
    """T765: a domain with no sequence joins only when the protein holds exactly one A domain for PARAS and for Chemical Structure, and says so."""
    paras = module.ParasRunner(driver=FakeParasDriver())
    (dom,) = paras.annotate("B", [f_bgm_domain("GB_A1", "GB")], {"GB"}, PROTEINS)
    call = dom.predictor_calls[-1] if dom.predictor_calls else None
    if call is None or call.tool != "PARAS":
        raise AssertionError("the one A domain of the protein got no PARAS call")
    if call.join_method != SINGLE_JOIN or dom.metadata["paras_domain"].get("join_method") != SINGLE_JOIN:
        raise AssertionError("the single-A-domain join is not recorded on the call and on the domain")
    for rows, domains in (
        ({"GA": ROWS["GA"]}, [f_bgm_domain("GA_A1", "GA")]),  # PARAS found two
        ({"GA": ROWS["GA"][:1]}, [f_bgm_domain("GA_A1", "GA"), a_domain("GA_A2", "GA", DOM2, (AS, "Trp"))]),  # Chemical Structure has two
        ({"GA": ROWS["GA"]}, [f_bgm_domain("GA_A1", "GA"), f_bgm_domain("GA_A2", "GA")]),  # two and two, never by order
    ):
        try:
            out = module.ParasRunner(driver=FakeParasDriver(rows)).annotate("B", domains, {"GA"}, PROTEINS)
        except KeyError as exc:  # a mutant that joins part of the protein's domains
            raise AssertionError(f"the join crashed instead of refusing: {exc}") from exc
        if any(c.tool == "PARAS" for d in out for c in d.predictor_calls):
            raise AssertionError("a domain with no sequence got a PARAS call although the protein holds more than one A domain")


def guard_genbank_protein(module: types.ModuleType) -> None:
    """T765: PARAS is asked about the GenBank's protein of a gene the antiSMASH harvest holds none of, and about the harvest's when it has one."""
    import tempfile

    bgc = TestTheProteinFromTheBgcMiningGenbank._gene_bgc()
    with tempfile.TemporaryDirectory() as directory:
        predictor = module.ChemicalStructurePredictor(paras=module.ParasRunner(driver=FakeParasDriver()))
        predictor._gene_proteins = module.GenbankProteins(write_genbank(Path(directory) / "x.gbk"))
        if predictor._paras_proteins(bgc, {"GA"}, {}) != {"GA": PROTEIN_B}:
            raise AssertionError("the protein of a gene the harvest holds none of was not read from the GenBank")
        if predictor._paras_proteins(bgc, {"GA"}, GA_HARVEST) != {"GA": PROTEIN_A}:
            raise AssertionError("the harvest's protein did not win over the GenBank's")


def guard_rank(module: types.ModuleType) -> None:
    """PARAS's call goes after every call the run made."""
    paras = module.ParasRunner(driver=FakeParasDriver())
    dom = paras.annotate("B", ga_domains(((MASPR, "Leu"), (AS, "Pro"))), {"GA"}, PROTEINS)[0]
    if [(c.tool, c.rank) for c in dom.predictor_calls] != [(MASPR, 1), (AS, 2), ("PARAS", 3)]:
        raise AssertionError(f"PARAS is not ranked last: {[(c.tool, c.rank) for c in dom.predictor_calls]}")
    if dom.predicted_substrate != "Leu":
        raise AssertionError("PARAS took the headline of a domain another predictor called")


def guard_opt_in(module: types.ModuleType) -> None:
    for engine in ("ensemble", "maspr"):
        if "paras" in module.required_tools_for_step("chemical_structure", engine=engine):
            raise AssertionError(f"a run that did not ask for PARAS is gated on it ({engine})")
        if "paras" not in module.required_tools_for_step("chemical_structure", engine=engine, paras=True):
            raise AssertionError(f"a run that asked for PARAS is not gated on it ({engine})")


def test_the_guards_pass_on_the_real_code() -> None:
    from funsuite_bgc_np import chemical_structure

    guard_join(chemical_structure)
    guard_single_a_domain_join(chemical_structure)
    guard_genbank_protein(chemical_structure)
    guard_rank(chemical_structure)
    guard_opt_in(setup_tools)


@pytest.mark.parametrize(
    ("module_name", "guard", "old", "new"),
    [
        # the join: no count check (pairs by order), no overlap check, no domain-number check
        ("chemical_structure", guard_join, "        if len(rows) != len(places):", "        if False:"),
        ("chemical_structure", guard_join, 'if row["domain_nr"] != number or overlap <= 0:', 'if row["domain_nr"] != number:'),
        # T765: the single-A-domain join: any count, no condition on PARAS's count, no record of the method, no such join at all
        ("chemical_structure", guard_single_a_domain_join, "if len(doms) == 1 and len(rows) == 1:", "if len(doms) == 1:"),
        ("chemical_structure", guard_single_a_domain_join, "if len(doms) == 1 and len(rows) == 1:", "if len(rows) == 1:"),
        ("chemical_structure", guard_single_a_domain_join, "join_method=PARAS_SINGLE_A_DOMAIN_JOIN if place is None else None,", "join_method=None,"),
        ("chemical_structure", guard_single_a_domain_join, "**({\"join_method\": PARAS_SINGLE_A_DOMAIN_JOIN} if place is None else {}),", ""),
        ("chemical_structure", guard_single_a_domain_join, 'unsequenced = [dom for dom in doms if not (dom.sequence or "").strip()]', "unsequenced = []"),
        # T765: the protein from the GenBank: never read, or preferred to the harvest's
        ("chemical_structure", guard_genbank_protein, "if not missing or self._paras is None or self._gene_proteins.genbank is None:", "if True:"),
        ("chemical_structure", guard_genbank_protein, "proteins = locus_proteins(loci, antismash_data)\n        missing = sorted(set(loci) - set(proteins))", "proteins = {}\n        missing = sorted(set(loci))"),
        # the rank: PARAS first
        ("chemical_structure", guard_rank, "rank=max((c.rank for c in dom.predictor_calls), default=0) + 1,", "rank=1,"),
        ("chemical_structure", guard_rank, '"predictor_calls": [*dom.predictor_calls, call],', '"predictor_calls": [call, *dom.predictor_calls],'),
        # the headline: PARAS fills it although another predictor called the domain
        ("chemical_structure", guard_rank, "if not dom.predictor_calls and not _called_substrate(dom.predicted_substrate):", "if True:"),
        # the opt-in gate: PARAS always verified
        ("setup_tools", guard_opt_in, 'extra = ["paras"] if paras else []', 'extra = ["paras"]'),
    ],
)
def test_each_guard_fails_on_a_mutant(module_name: str, guard: Callable[[types.ModuleType], None], old: str, new: str) -> None:
    def mutate(source: str) -> str:
        assert source.count(old) == 1, f"the mutated text is not in {module_name}: {old}"
        return source.replace(old, new)

    mutant = load_mutant(module_name, mutate)
    with pytest.raises(AssertionError):
        guard(mutant)
