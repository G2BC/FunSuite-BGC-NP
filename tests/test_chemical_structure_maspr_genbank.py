"""T774: MASPR is asked about the gene's protein from the GenBank BGC Mining wrote, as PARAS is (T765), and a domain with no sequence of its own
joins only as the protein's one A domain.

The user's answer of 2026-11-10 to "Should MASPR read that GenBank too, as PARAS now does?": "yes". What is pinned here:

* **One source of proteins.** The antiSMASH harvest's translation first; for a gene the harvest holds none of (an A domain f-BGM or FunBGCeX
  named in a BGC antiSMASH did not predict) the gene's ``/translation`` in the GenBank, read through the SAME :class:`GenbankProteins` PARAS
  reads (one read of the file per sample), in :func:`~funsuite_bgc_np.chemical_structure.gene_proteins`.
* **The join of a domain with no sequence of its own** (f-BGM, FunBGCeX: no antiSMASH sub-sequence, so no window and no place in the
  protein) in a gene whose protein is the GenBank's: the whole-protein answer is accepted only when MASPR found exactly one A domain and Chemical
  Structure isolated exactly one. The call has ``join_method`` ``funsuite-heuristic:maspr-single-a-domain-join`` and its ``method`` stays
  ``upstream:maspr@<commit>``. Any other count joins nothing and the note gives both counts.
* **Nothing else moves.** A gene the harvest covers is joined as before (by position, then by window), a domain with a sub-sequence of its own
  too, and a call of such a gene carries no ``join_method``.

The MASPR driver is the same stand-in as ``test_chemical_structure.py``'s (the real driver loop over a stand-in for upstream's route
function); nothing here needs ``funsuite setup``, a network or the ``funsuite-maspr`` env. The last section runs the guards against mutated copies of
the code, so each fails without the rule it guards.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from routing_testkit import nrps_like, with_evidence
from test_chemical_structure import MASPR_SMILES, FakeMasprClient, _maspr_a_domain, _maspr_runner
from test_chemical_structure_paras import load_mutant, paras_row, runner as paras_runner, write_genbank

import funsuite_bgc_np.chemical_structure as cs
from funsuite_bgc_np.chemical_structure import (
    MASPR_TOOL,
    AntiSmashHarvester,
    ChemicalStructurePredictor,
    GenbankProteins,
    MasprRunner,
    RaichuRunner,
    predict_sample_with_maspr,
)
from funsuite_bgc_np.consolidation.models import (
    ADomainFeature,
    ChemicalStructureReport,
    ConsolidatedBGC,
    ConsolidatedSampleReport,
    GeneFeature,
    MobilomeContext,
    PredictorCall,
)

SINGLE_JOIN = "funsuite-heuristic:maspr-single-a-domain-join"
NO_SEQUENCE_NOTE = "no sequence: f-BGM wrote no translation for this domain"

#: The gene's whole protein (1,262 residues is not needed: only its identity matters to the stand-in driver) and a second one.
PROTEIN = "M" + "A" * 49 + "DWEQRTLKSPHYGMNC" * 20 + "K" * 40
OTHER_PROTEIN = "M" + "G" * 99 + "TYHGKLMNPQRSWDEV" * 20 + "E" * 80
SUB1, SUB2 = "LKSPHYGMNCDWEQRT" * 20, "SPHYGMNCDWEQRTLK" * 20  # antiSMASH-style sub-sequences of a harvest protein


def f_bgm_domain(domain_id: str, locus_tag: str = "GA") -> ADomainFeature:
    """An A domain as a BGC Mining domain entry (f-BGM, FunBGCeX) gives it: the gene's span, no sequence, no call."""
    return _maspr_a_domain(domain_id, locus_tag, None, metadata={"source": "f-BGM", "original_domain": "AMP-binding", "sequence_note": NO_SEQUENCE_NOTE})


def gene_bgc(*loci: str) -> ConsolidatedBGC:
    return ConsolidatedBGC(
        consolidated_id="BGC_042_scaffold_1",
        scaffold="scaffold_1",
        consensus_class="NRPS",
        consensus_tier="High",
        max_start=1,
        max_end=1263,
        genes=[GeneFeature(locus_tag=tag, start=1, end=1263, strand=1, is_core=True) for tag in (loci or ("GA",))],
        mobilome=MobilomeContext(),
    )


def genbank_of(tmp_path: Path, **kwargs: Any) -> GenbankProteins:
    return GenbankProteins(write_genbank(tmp_path / "bgc_mining.gbk", **{"protein": PROTEIN, **kwargs}))


def runner(answers: dict[str, Any], tmp_path: Path, k: int = 2) -> tuple[MasprRunner, FakeMasprClient]:
    return _maspr_runner(answers, tmp_path, k=k)


# ---------------------------------------------------------------------------------------------
# One source of proteins
# ---------------------------------------------------------------------------------------------


class TestTheSourceOfTheProtein:
    def test_the_antismash_harvests_protein_wins_and_the_genbank_is_not_read(self, tmp_path: Path) -> None:
        harvest = {"GA": [{"domain_id": "GA_A1", "locus_tag": "GA", "domain_type": "A", "sequence": SUB1, "protein": OTHER_PROTEIN}]}
        genbank = genbank_of(tmp_path)  # holds PROTEIN for GA: it must not be consulted
        found = cs.gene_proteins(gene_bgc(), {"GA"}, harvest, genbank)
        assert found.proteins == {"GA": OTHER_PROTEIN} and found.from_genbank == frozenset() and found.why_none == {}
        assert genbank._asked == set()  # the file was never opened

    def test_the_genbank_protein_is_used_when_the_harvest_holds_none(self, tmp_path: Path) -> None:
        genbank = genbank_of(tmp_path)
        found = cs.gene_proteins(gene_bgc("GA", "GB"), {"GA", "GB"}, {"GB": [{"protein": OTHER_PROTEIN, "domain_type": "A"}]}, genbank)
        assert found.proteins == {"GA": PROTEIN, "GB": OTHER_PROTEIN} and found.from_genbank == frozenset({"GA"})
        assert genbank._asked == {"GA"}  # only the gene the harvest lacks

    def test_no_protein_anywhere_keeps_the_genbanks_reason(self, tmp_path: Path) -> None:
        found = cs.gene_proteins(gene_bgc(), {"GA"}, {}, genbank_of(tmp_path, locus_tag="OTHER"))
        assert found.proteins == {} and "has no protein for it (it has no CDS with locus tag GA at that place)" in found.why_none["GA"]
        # no GenBank named: the harvest's proteins alone, and nothing said about the others
        assert cs.gene_proteins(gene_bgc(), {"GA"}, {}, GenbankProteins()) == cs.GeneProteins({}, frozenset(), {})
        assert cs.gene_proteins(gene_bgc(), {"GA"}, {}, None) == cs.GeneProteins({}, frozenset(), {})

    def test_paras_gets_the_same_proteins(self, tmp_path: Path) -> None:
        """PARAS and MASPR find a gene's protein in the one function, so they are asked about the same whole proteins."""
        paras, _driver = paras_runner()
        predictor = ChemicalStructurePredictor(paras=paras)
        predictor._gene_proteins = genbank_of(tmp_path)
        harvest = {"GB": [{"protein": OTHER_PROTEIN, "domain_type": "A"}]}
        bgc = gene_bgc("GA", "GB")
        expected = cs.gene_proteins(bgc, {"GA", "GB"}, harvest, predictor._gene_proteins).proteins
        assert predictor._paras_proteins(bgc, {"GA", "GB"}, harvest) == expected == {"GA": PROTEIN, "GB": OTHER_PROTEIN}


# ---------------------------------------------------------------------------------------------
# The join of a domain with no sequence of its own
# ---------------------------------------------------------------------------------------------


class TestADomainWithNoSequenceOfItsOwn:
    def test_the_one_a_domain_of_the_genbank_protein_takes_the_one_maspr_found(self, tmp_path: Path) -> None:
        mas, client = runner({PROTEIN: [["Val", "Leu", "Orn"]]}, tmp_path)
        (out,) = mas.predict(gene_bgc(), [f_bgm_domain("GA_A1")], antismash_data={}, genbank=genbank_of(tmp_path))
        assert (out.predicted_substrate, out.tool, out.method) == ("Val", MASPR_TOOL, mas.method_label)  # the method of the substrate stays upstream's
        assert out.method == f"upstream:maspr@{mas.version}"
        (call,) = out.predictor_calls
        assert (call.tool, call.method, call.substrate, call.rank, call.join_method) == (MASPR_TOOL, mas.method_label, "Val", 1, SINGLE_JOIN)
        assert out.metadata["maspr_query"] == "gene" and out.metadata["maspr_join_method"] == SINGLE_JOIN
        assert out.metadata["maspr_ranking"] == ["Val", "Leu"] and "maspr_note" not in out.metadata
        assert client.calls == [(PROTEIN, 2)] and client.batches == [[PROTEIN]]  # the GenBank's whole protein, in one driver process
        assert mas.joined_single_a_domain == {"GA_A1"} and mas.warnings == []
        # the contract: the field round-trips, and is left out of a call that did not need it
        assert PredictorCall.model_validate_json(call.model_dump_json()) == call and json.loads(call.model_dump_json())["join_method"] == SINGLE_JOIN

    def test_the_usual_join_of_a_harvested_gene_records_no_join_method(self, tmp_path: Path) -> None:
        """A gene the antiSMASH harvest covers is joined as before, a sequence-less domain of it included: nothing in the call changes."""
        harvest = {"GA": [{"domain_id": "GA_A1", "locus_tag": "GA", "domain_type": "A", "protein": PROTEIN}]}
        mas, client = runner({PROTEIN: [["Val", "Leu"]]}, tmp_path)
        (out,) = mas.predict(gene_bgc(), [f_bgm_domain("GA_A1")], antismash_data=harvest, genbank=genbank_of(tmp_path))
        assert out.predicted_substrate == "Val" and out.metadata["maspr_query"] == "gene"
        assert out.predictor_calls[-1].join_method is None and "join_method" not in json.loads(out.predictor_calls[-1].model_dump_json())
        assert "maspr_join_method" not in out.metadata and mas.joined_single_a_domain == set()
        assert client.calls == [(PROTEIN, 2)]

    @pytest.mark.parametrize(
        ("answer", "domains", "why"),
        [
            # MASPR found two A domains in a protein Chemical Structure has one unsequenced domain of: which one is it? Not guessed.
            ([["Val"], ["Leu"]], ["GA_A1"], "MASPR found 2 A-domain(s) in GA, Chemical Structure isolated 1"),
            # Chemical Structure has two unsequenced domains and MASPR found one
            ([["Val"]], ["GA_A1", "GA_A2"], "MASPR found 1 A-domain(s) in GA, Chemical Structure isolated 2"),
            # equal counts above one: never paired by order
            ([["Val"], ["Leu"]], ["GA_A1", "GA_A2"], "MASPR found 2 A-domain(s) in GA, Chemical Structure isolated 2"),
            ([["Val"], ["Leu"], ["Orn"]], ["GA_A1", "GA_A2", "GA_A3"], "MASPR found 3 A-domain(s) in GA, Chemical Structure isolated 3"),
            # MASPR found none
            ([], ["GA_A1"], "MASPR found 0 A-domain(s) in GA, Chemical Structure isolated 1"),
        ],
    )
    def test_any_other_count_joins_nothing_and_the_note_says_both_counts(
        self, tmp_path: Path, answer: list[list[str]], domains: list[str], why: str
    ) -> None:
        mas, _client = runner({PROTEIN: answer}, tmp_path)
        out = mas.predict(gene_bgc(), [f_bgm_domain(d) for d in domains], antismash_data={}, genbank=genbank_of(tmp_path))
        for dom in out:
            assert dom.predicted_substrate is None and not dom.predictor_calls and dom.tool != MASPR_TOOL
            assert why in dom.metadata["maspr_note"] and "never paired by order" in dom.metadata["maspr_note"]
            assert "no protein sequence" not in dom.metadata["maspr_note"]
        assert mas.joined_single_a_domain == set() and [w["domain_id"] for w in mas.warnings] == domains

    def test_upstreams_refusal_is_kept_verbatim(self, tmp_path: Path) -> None:
        mas, _client = runner({}, tmp_path)  # the stand-in answers "No A-domains found in the input sequence."
        (out,) = mas.predict(gene_bgc(), [f_bgm_domain("GA_A1")], antismash_data={}, genbank=genbank_of(tmp_path))
        assert out.metadata["maspr_note"] == "No A-domains found in the input sequence." and not out.predictor_calls

    def test_a_domain_with_a_sequence_of_its_own_keeps_todays_join_in_a_genbank_protein(self, tmp_path: Path) -> None:
        """A BGC Mining domain entry that does carry a sequence is placed in the protein like any other: the window retry works, and says nothing of the new rule."""
        protein = "M" + SUB1 + "K" * 300 + SUB2 + "W" * 300
        win1, win2 = protein[1 : 1 + len(SUB1) + 250], protein[1 + len(SUB1) + 300 : 1 + len(SUB1) + 300 + len(SUB2) + 250]
        mas, client = runner({protein: [["Val"]], win1: [["Leu"]], win2: [["Orn"]]}, tmp_path, k=1)
        domains = [_maspr_a_domain("GA_A1", "GA", SUB1), _maspr_a_domain("GA_A2", "GA", SUB2)]
        out = mas.predict(gene_bgc(), domains, antismash_data={}, genbank=genbank_of(tmp_path, protein=protein))
        assert [(d.predicted_substrate, d.metadata["maspr_query"]) for d in out] == [("Leu", "window"), ("Orn", "window")]
        assert all(d.predictor_calls[-1].join_method is None and "maspr_join_method" not in d.metadata for d in out)
        assert mas.joined_single_a_domain == set() and (protein, 1) in client.calls

    def test_the_plan_asks_the_genbank_protein_once_with_its_domain_count(self, tmp_path: Path) -> None:
        mas, _client = runner({}, tmp_path)
        bgc = gene_bgc()
        plan = mas._plan([(bgc, [f_bgm_domain("GA_A1")]), (bgc.model_copy(update={"consolidated_id": "BGC_COPY"}), [f_bgm_domain("GA_A1")])], {}, genbank_of(tmp_path))
        assert plan == [cs.MasprQuery(PROTEIN, 1, ())]  # a gene shared by overlapping BGCs is asked once; a sequence-less domain has no window


class TestAGeneWithNoProtein:
    @pytest.mark.parametrize(
        ("genbank", "why"),
        [
            (False, "fungi_bgc_consolidated.gbk could not be read (OSError: fungi_bgc_consolidated.gbk is not there)"),
            ({"locus_tag": "OTHER"}, "has no protein for it (it has no CDS with locus tag GA at that place)"),
            ({"start": 2, "end": 1263}, "has no protein for it (it has no CDS with locus tag GA at that place)"),  # another span: not this gene
            ({"scaffold": "scaffold_9"}, "has no protein for it (it has no CDS with locus tag GA at that place)"),  # another record
        ],
    )
    def test_a_gene_neither_source_holds_a_protein_of_says_why_and_is_not_asked(self, tmp_path: Path, genbank: Any, why: str) -> None:
        mas, client = runner({PROTEIN: [["Val"]]}, tmp_path)
        source = (
            GenbankProteins(tmp_path / "fungi_bgc_consolidated.gbk")
            if genbank is False
            else GenbankProteins(write_genbank(tmp_path / "x.gbk", **{"protein": PROTEIN, **genbank}))
        )
        (out,) = mas.predict(gene_bgc(), [f_bgm_domain("GA_A1")], antismash_data={}, genbank=source)
        assert client.calls == []  # there is nothing to ask MASPR about
        note = out.metadata["maspr_note"]
        assert note.startswith("no protein sequence for GA: the antiSMASH harvest holds none and ") and note.endswith(": MASPR was not asked about it")
        assert why in note and not out.predictor_calls

    def test_without_a_named_genbank_the_note_is_the_old_one(self, tmp_path: Path) -> None:
        mas, client = runner({PROTEIN: [["Val"]]}, tmp_path)
        for source in (None, GenbankProteins()):
            (out,) = mas.predict(gene_bgc(), [f_bgm_domain("GA_A1")], antismash_data={}, genbank=source)
            assert out.metadata["maspr_note"] == "no protein sequence for GA"
        assert client.calls == []


# ---------------------------------------------------------------------------------------------
# Chemical Structure: one read of the GenBank, MASPR and PARAS side by side
# ---------------------------------------------------------------------------------------------


class TestChemicalStructureAsksMasprAboutTheGenbankProtein:
    @staticmethod
    def _sample(tmp_path: Path, genbank: bool | dict[str, Any] = True) -> Path:
        report = ConsolidatedSampleReport(sample_id="S", created_at="2026-11-10T00:00:00Z", bgcs=[gene_bgc()])
        path = tmp_path / "consolidated" / "fungi_bgc_consolidated.json"
        path.parent.mkdir(parents=True)
        path.write_text(report.model_dump_json(), encoding="utf-8")
        if genbank:
            write_genbank(path.with_suffix(".gbk"), **{"protein": PROTEIN, **(genbank if isinstance(genbank, dict) else {})})
        return path

    @pytest.fixture
    def f_bgm_line(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """An NRPS-like core (route A_PARTIAL) whose one A domain is f-BGM's, with no sequence; the antiSMASH harvest holds nothing."""
        with_evidence(monkeypatch, [nrps_like("GA")])
        monkeypatch.setattr(ChemicalStructurePredictor, "_specificity_domains", lambda self, *a, **k: [f_bgm_domain("GA_A1")])
        monkeypatch.setattr(AntiSmashHarvester, "harvest_domains", staticmethod(lambda *_args, **_kwargs: {}))
        monkeypatch.setattr(RaichuRunner, "predict_structure", lambda self, *a, **k: {"smiles": None, "details": {}})

    def _run(
        self, tmp_path: Path, answers: dict[str, Any], *, paras: Any = None, **sample: Any
    ) -> tuple[ChemicalStructureReport, FakeMasprClient, MasprRunner]:
        mas, client = _maspr_runner(answers, tmp_path / "maspr-root", k=2)
        out = tmp_path / "chemical_structure" / "chemical_structure.json"
        predictor = ChemicalStructurePredictor(maspr=mas, paras=paras)
        report = predictor.process_sample(self._sample(tmp_path, **sample), out, engine="maspr", skip_raichu=True, skip_bgc_map=True)
        return report, client, mas

    def test_maspr_is_asked_about_the_genbank_protein_and_the_call_says_how_it_was_joined(self, tmp_path: Path, f_bgm_line: None) -> None:
        report, client, mas = self._run(tmp_path, {PROTEIN: [["Val", "Leu"]]})
        assert client.calls == [(PROTEIN, 2)] and client.runs == 1  # one driver process, the protein of the GenBank
        (record,) = report.predictions
        (domain,) = record.a_domains
        assert (domain.predicted_substrate, domain.tool) == ("Val", MASPR_TOOL) and domain.method == mas.method_label
        assert domain.predictor_calls[-1].join_method == SINGLE_JOIN and domain.metadata["maspr_join_method"] == SINGLE_JOIN
        assert "maspr_note" not in domain.metadata and "chemical_structure_warnings" not in record.metadata
        assert report.metadata["maspr"]["domains_joined_single_a_domain"] == 1 and report.metadata["maspr"]["warnings"] == []
        written = json.loads((tmp_path / "chemical_structure" / "chemical_structure.json").read_text(encoding="utf-8"))
        ChemicalStructureReport.model_validate(written)  # the report loads back, join_method and all
        assert written["predictions"][0]["a_domains"][0]["predictor_calls"][-1]["join_method"] == SINGLE_JOIN
        assert written["metadata"]["maspr"]["domains_joined_single_a_domain"] == 1

    def test_two_a_domains_in_the_protein_join_nothing_and_the_warning_says_the_counts(self, tmp_path: Path, f_bgm_line: None) -> None:
        report, client, _ = self._run(tmp_path, {PROTEIN: [["Val"], ["Leu"]]})
        assert client.calls == [(PROTEIN, 2)]  # the protein was asked: the reason is not "no protein sequence"
        (record,) = report.predictions
        (domain,) = record.a_domains
        assert not domain.predictor_calls and domain.predicted_substrate is None
        assert "MASPR found 2 A-domain(s) in GA, Chemical Structure isolated 1" in domain.metadata["maspr_note"]
        assert "domains_joined_single_a_domain" not in report.metadata["maspr"]
        assert [w["domain_id"] for w in report.metadata["maspr"]["warnings"]] == ["GA_A1"]

    def test_a_gene_the_genbank_gives_no_protein_of_says_why_and_nothing_is_asked(self, tmp_path: Path, f_bgm_line: None) -> None:
        report, client, _ = self._run(tmp_path, {PROTEIN: [["Val"]]}, genbank={"locus_tag": "OTHER"})
        assert client.calls == []
        (record,) = report.predictions
        note = record.a_domains[0].metadata["maspr_note"]
        assert note.startswith("no protein sequence for GA: the antiSMASH harvest holds none and ") and "has no protein for it" in note

    def test_maspr_and_paras_share_one_read_of_the_genbank(self, tmp_path: Path, f_bgm_line: None, monkeypatch: pytest.MonkeyPatch) -> None:
        reads: list[set[str]] = []
        real = cs.read_gene_translations
        monkeypatch.setattr(cs, "read_gene_translations", lambda genbank, wanted: (reads.append(set(wanted)), real(genbank, wanted))[1])
        paras, driver = paras_runner({"GA": [paras_row("GA", 1, 45, 380, ("proline", 0.7))]})
        report, client, _ = self._run(tmp_path, {PROTEIN: [["Val", "Leu"]]}, paras=paras)
        assert reads == [{"GA"}]  # one pass over the file, for both predictors
        assert client.calls == [(PROTEIN, 2)] and driver.batches == [["GA"]] and paras._asked == {"GA": PROTEIN}  # the same whole protein
        (domain,) = report.predictions[0].a_domains
        assert {c.tool: c.join_method for c in domain.predictor_calls} == {MASPR_TOOL: SINGLE_JOIN, "PARAS": "funsuite-heuristic:paras-single-a-domain-join"}

    def test_the_genbank_is_not_opened_when_the_harvest_holds_every_protein(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        with_evidence(monkeypatch, [nrps_like("GA")])
        harvest = {"GA": [{"domain_id": "GA_A1", "locus_tag": "GA", "domain_type": "A", "sequence": SUB1, "protein": PROTEIN}]}
        monkeypatch.setattr(AntiSmashHarvester, "harvest_domains", staticmethod(lambda *_a, **_k: harvest))
        monkeypatch.setattr(ChemicalStructurePredictor, "_specificity_domains", lambda self, *a, **k: [_maspr_a_domain("GA_A1", "GA", SUB1)])
        monkeypatch.setattr(RaichuRunner, "predict_structure", lambda self, *a, **k: {"smiles": None, "details": {}})
        reads: list[Any] = []
        monkeypatch.setattr(cs, "read_gene_translations", lambda genbank, wanted: reads.append(genbank) or {})
        mas, client = _maspr_runner({PROTEIN: [["Val", "Leu"]]}, tmp_path / "maspr-root", k=2)
        report = ChemicalStructurePredictor(maspr=mas).process_sample(
            self._sample(tmp_path), tmp_path / "out" / "chemical_structure.json", engine="maspr", skip_raichu=True, skip_bgc_map=True
        )
        (domain,) = report.predictions[0].a_domains
        assert reads == [] and client.calls == [(PROTEIN, 2)] and domain.predicted_substrate == "Val"
        assert domain.predictor_calls[-1].join_method is None and "domains_joined_single_a_domain" not in report.metadata["maspr"]


class TestFunsuiteMaspr:
    """The standalone command reads the same GenBank and writes the join in the file ``--maspr-output`` reads back."""

    def test_the_standalone_command_joins_a_genbank_protein_and_the_file_round_trips_the_join(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(cs, "_maspr_loci_for", lambda bgc, sources: {"GA"})
        monkeypatch.setattr(AntiSmashHarvester, "harvest_domains", staticmethod(lambda *_a, **_k: {}))
        bgc = gene_bgc().model_copy(
            update={"genes": [GeneFeature(locus_tag="GA", start=1, end=1263, strand=1, is_core=True, domains=[{"domain": "AMP-binding", "start": 100, "end": 900, "source": "f-BGM"}])]}
        )
        report = ConsolidatedSampleReport(sample_id="S", created_at="2026-11-10T00:00:00Z", bgcs=[bgc])
        in_file = tmp_path / "sample" / "consolidated" / "fungi_bgc_consolidated.json"
        in_file.parent.mkdir(parents=True)
        in_file.write_text(report.model_dump_json(), encoding="utf-8")
        write_genbank(in_file.with_suffix(".gbk"), protein=PROTEIN)
        mas, client = _maspr_runner({PROTEIN: [["Val", "Leu"]]}, tmp_path / "maspr-root", k=2)
        out_json = tmp_path / "sample" / "chemical_structure" / "maspr_predictions.json"

        result = predict_sample_with_maspr(in_file, out_json, runner=mas)
        assert client.calls == [(PROTEIN, 2)] and result["uncalled"] == []
        (row,) = result["predictions"]
        assert (row["domain_id"], row["substrate"], row["maspr_query"], row["maspr_join_method"]) == ("GA_A1", "Val", "gene", SINGLE_JOIN)
        assert row["method"] == mas.method_label  # the substrate's method stays upstream's
        # ...and the file feeds Chemical Structure through --maspr-output with the join intact, on the call and in the domain's metadata
        with_evidence(monkeypatch, [nrps_like("GA")])
        pred = ChemicalStructurePredictor().predict_bgc(
            bgc, maspr_file=out_json, engine="ensemble", skip_raichu=True, skip_bgc_map=True
        )
        (domain,) = pred.a_domains
        assert domain.predicted_substrate == "Val" and domain.metadata["maspr_join_method"] == SINGLE_JOIN
        assert domain.predictor_calls[0].tool == MASPR_TOOL and domain.predictor_calls[0].join_method == SINGLE_JOIN

    def test_a_call_of_the_usual_join_writes_no_join_in_the_file(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(cs, "_maspr_loci_for", lambda bgc, sources: {"GA"})
        harvest = {"GA": [{"domain_id": "GA_A1", "locus_tag": "GA", "domain_type": "A", "start": 100, "end": 900, "sequence": None, "protein": PROTEIN}]}
        monkeypatch.setattr(AntiSmashHarvester, "harvest_domains", staticmethod(lambda *_a, **_k: harvest))
        report = ConsolidatedSampleReport(sample_id="S", created_at="2026-11-10T00:00:00Z", bgcs=[gene_bgc()])
        in_file = tmp_path / "sample" / "consolidated" / "fungi_bgc_consolidated.json"
        in_file.parent.mkdir(parents=True)
        in_file.write_text(report.model_dump_json(), encoding="utf-8")
        mas, _client = _maspr_runner({PROTEIN: [["Val", "Leu"]]}, tmp_path / "maspr-root", k=2)
        result = predict_sample_with_maspr(in_file, tmp_path / "sample" / "chemical_structure" / "maspr_predictions.json", runner=mas)
        (row,) = result["predictions"]
        assert row["substrate"] == "Val" and "maspr_join_method" not in row


# ---------------------------------------------------------------------------------------------
# Mutants: each guard fails on a copy of the code without the rule it guards
# ---------------------------------------------------------------------------------------------


def _predict_in(module: Any, tmp_path: Path, answers: dict[str, Any], domains: list[ADomainFeature], *, genbank: Any = "default", harvest: Any = None) -> list[ADomainFeature]:
    client = FakeMasprClient(answers)
    mas = module.MasprRunner(k=2, root=tmp_path, driver=client, smiles_table=MASPR_SMILES)
    source = module.GenbankProteins(write_genbank(tmp_path / "bgc_mining.gbk", protein=PROTEIN)) if genbank == "default" else genbank
    return mas.predict(gene_bgc(), domains, antismash_data=harvest if harvest is not None else {}, genbank=source)


def guard_single_a_domain_join(module: Any) -> None:
    """A sequence-less domain of a GenBank-protein gene joins only as the one A domain of a protein MASPR found one in, and says so."""
    import tempfile

    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        (out,) = _predict_in(module, tmp, {PROTEIN: [["Val", "Leu"]]}, [f_bgm_domain("GA_A1")])
        if out.predicted_substrate != "Val" or not out.predictor_calls:
            raise AssertionError("the one A domain of the protein got no MASPR call")
        if out.predictor_calls[-1].join_method != SINGLE_JOIN or out.metadata.get("maspr_join_method") != SINGLE_JOIN:
            raise AssertionError("the single-A-domain join is not recorded on the call and on the domain")
        if out.method != f"upstream:maspr@{module.MasprRunner(root=tmp, driver=FakeMasprClient({})).version}":
            raise AssertionError("the substrate's method is no longer upstream's")
        for answer, names in (
            ([["Val"], ["Leu"]], ["GA_A1"]),  # MASPR found two
            ([["Val"]], ["GA_A1", "GA_A2"]),  # Chemical Structure has two
            ([["Val"], ["Leu"]], ["GA_A1", "GA_A2"]),  # two and two, never by order
        ):
            outs = _predict_in(module, tmp, {PROTEIN: answer}, [f_bgm_domain(n) for n in names])
            if any(d.predicted_substrate for d in outs) or any(d.predictor_calls for d in outs):
                raise AssertionError("a domain with no sequence got a MASPR call although the protein holds more than one A domain")
            if any("found" not in d.metadata.get("maspr_note", "") for d in outs):
                raise AssertionError("the note does not say the counts")
        # a domain that HAS a sequence of its own is not that case: two of them, with the two A domains MASPR found, are joined by position as before
        protein = "M" + SUB1 + "K" * 300 + SUB2 + "W" * 300
        source = module.GenbankProteins(write_genbank(tmp / "two.gbk", protein=protein))
        outs = _predict_in(
            module, tmp, {protein: [["Val"], ["Leu"]]}, [_maspr_a_domain("GA_A1", "GA", SUB1), _maspr_a_domain("GA_A2", "GA", SUB2)], genbank=source
        )
        if [d.predicted_substrate for d in outs] != ["Val", "Leu"] or any(d.predictor_calls[-1].join_method for d in outs):
            raise AssertionError("a domain with a sequence of its own was treated as one without")


def guard_harvest_unchanged(module: Any) -> None:
    """A gene the antiSMASH harvest covers is joined as before: by position, with no join label."""
    import tempfile

    harvest = {"GA": [{"domain_id": "GA_A1", "locus_tag": "GA", "domain_type": "A", "protein": PROTEIN}]}
    with tempfile.TemporaryDirectory() as directory:
        (out,) = _predict_in(module, Path(directory), {PROTEIN: [["Val", "Leu"]]}, [f_bgm_domain("GA_A1")], harvest=harvest)
        if out.predicted_substrate != "Val" or out.predictor_calls[-1].join_method is not None or "maspr_join_method" in out.metadata:
            raise AssertionError("the join of a harvested gene changed")


def guard_genbank_protein(module: Any) -> None:
    """MASPR is asked about the GenBank's protein of a gene the harvest holds none of, and the harvest's when it has one."""
    import tempfile

    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        source = module.GenbankProteins(write_genbank(tmp / "bgc_mining.gbk", protein=PROTEIN))
        found = module.gene_proteins(gene_bgc(), {"GA"}, {}, source)
        if found.proteins != {"GA": PROTEIN} or "GA" not in found.from_genbank:
            raise AssertionError("the protein of a gene the harvest holds none of was not read from the GenBank")
        harvest = {"GA": [{"protein": OTHER_PROTEIN, "domain_type": "A"}]}
        if module.gene_proteins(gene_bgc(), {"GA"}, harvest, source).proteins != {"GA": OTHER_PROTEIN}:
            raise AssertionError("the harvest's protein did not win over the GenBank's")


def guard_reason(module: Any) -> None:
    """A gene with no protein in either place says why, with the GenBank's reason."""
    import tempfile

    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        (out,) = _predict_in(module, tmp, {}, [f_bgm_domain("GA_A1")], genbank=module.GenbankProteins(tmp / "missing.gbk"))
        if "is not there" not in out.metadata.get("maspr_note", ""):
            raise AssertionError("the note does not give the GenBank's reason")


def guard_chemical_structure_passes_the_genbank(module: Any) -> None:
    """``ChemicalStructurePredictor`` hands MASPR the GenBank it shares with PARAS."""
    import tempfile

    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        client = FakeMasprClient({PROTEIN: [["Val", "Leu"]]})
        mas = module.MasprRunner(k=2, root=tmp, driver=client, smiles_table=MASPR_SMILES)
        predictor = module.ChemicalStructurePredictor(maspr=mas)
        predictor._gene_proteins = module.GenbankProteins(write_genbank(tmp / "bgc_mining.gbk", protein=PROTEIN))
        (out,) = predictor._ask_maspr(gene_bgc(), [f_bgm_domain("GA_A1")], {"GA"}, {})
        if out.predicted_substrate != "Val":
            raise AssertionError("MASPR was not given the GenBank's protein")


def test_the_guards_pass_on_the_real_code() -> None:
    guard_single_a_domain_join(cs)
    guard_harvest_unchanged(cs)
    guard_genbank_protein(cs)
    guard_reason(cs)
    guard_chemical_structure_passes_the_genbank(cs)


@pytest.mark.parametrize(
    ("guard", "old", "new"),
    [
        # the join of a domain with no sequence: pairs by order (any count), accepts any count above one, never records the method
        (guard_single_a_domain_join, "if gene.from_genbank and not _own_sequence(dom):\n                        # T774", "if False:\n                        # T774"),
        (guard_single_a_domain_join, "                        if len(doms) == 1:\n                            calls[dom.domain_id] = (ranking, \"gene\")", "                        if True:\n                            calls[dom.domain_id] = (ranking, \"gene\")"),
        (guard_single_a_domain_join, "join_method=MASPR_SINGLE_A_DOMAIN_JOIN if dom.domain_id in single_a_domain else None,", "join_method=None,"),
        (guard_single_a_domain_join, "**({\"maspr_join_method\": MASPR_SINGLE_A_DOMAIN_JOIN} if dom.domain_id in single_a_domain else {}),", ""),
        (guard_single_a_domain_join, "def _own_sequence(dom: ADomainFeature) -> bool:", "def _own_sequence(dom: ADomainFeature) -> bool:\n    return False"),
        (guard_single_a_domain_join, "locus_tag in found.from_genbank,", "False,"),
        (guard_single_a_domain_join, 'MASPR_SINGLE_A_DOMAIN_JOIN = heuristic_method("maspr-single-a-domain-join")', 'MASPR_SINGLE_A_DOMAIN_JOIN = heuristic_method("paras-single-a-domain-join")'),
        # a harvested gene is joined as before: the rule must not reach it
        (guard_harvest_unchanged, "locus_tag in found.from_genbank,", "True,"),
        # the protein: never read from the GenBank, or preferred to the harvest's
        (guard_genbank_protein, "if not missing or genbank is None or genbank.genbank is None:", "if True:"),
        (guard_genbank_protein, "proteins = locus_proteins(loci, antismash_data)\n    missing = sorted(set(loci) - set(proteins))", "proteins = {}\n    missing = sorted(set(loci))"),
        # the reason
        (guard_reason, "                    elif gene.why_none:", "                    elif False:"),
        # Chemical Structure hands MASPR the shared GenBank
        (guard_chemical_structure_passes_the_genbank, "antismash_data=antismash_data, genbank=self._gene_proteins, **kwargs", "antismash_data=antismash_data, **kwargs"),
    ],
)
def test_each_guard_fails_on_a_mutant(guard: Callable[[Any], None], old: str, new: str) -> None:
    def mutate(source: str) -> str:
        assert source.count(old) == 1, f"the mutated text is not in chemical_structure: {old}"
        return source.replace(old, new)

    mutant = load_mutant("chemical_structure", mutate)
    with pytest.raises(AssertionError):
        guard(mutant)
