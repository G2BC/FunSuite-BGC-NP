"""T229: what a BGC offers in place of a structure, as two separate records: ``analog_hit`` and ``hint_smiles``.

``analog_hit`` is the closest characterised cluster **by name** (the MIBiG KnownClusterBlast top hit and FunBGCeX's
Similar BGC; no structure, decision D4). ``hint_smiles`` is antiSMASH's own core structure of the BGC's region, read from
its JSON (``modules["antismash.modules.nrps_pks"].region_predictions``), recorded with ``collinearity_assumed`` and never
used (decision D15). The fixtures are the trimmed real excerpts of ``tests/fixtures/routing/`` (README there): the real
``region_predictions`` of the demo ``NC_007199.1``, ``Rickiella_edulis`` ``RICKED_scaf_74`` and ``GCF_000585535.1``, and the
real ``mibig_top_hit`` / ``funbgcs_similar_bgc`` of 21 BGCs in ``routing_cases.json``. Nothing here runs a tool, needs
``funsuite setup`` or opens the network.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError
from routing_testkit import core, with_calls, with_evidence

from funsuite_bgc_np import routing_evidence
from funsuite_bgc_np.consolidation.models import (
    AnalogHit,
    ConsolidatedBGC,
    FunbgcsSimilarBgc,
    HintSmiles,
    ChemicalStructureReport,
    TierAStructurePrediction,
)
from funsuite_bgc_np.routing_evidence import (
    HINT_WITHHELD_CONSUMERS,
    RoutingEvidenceSources,
    harvest_core_evidence,
)
from funsuite_bgc_np.chemical_structure import ChemicalStructurePredictor, TractabilityGate
from funsuite_bgc_np.chemical_classification import ChemicalClassifier
from funsuite_bgc_np.bioactivity_properties import _records_from_report
from funsuite_bgc_np.structure_completeness import (
    CONSUMER_ADMET_AI,
    CONSUMER_BGC_MAP,
    CONSUMER_CLASSYFIRE,
    CONSUMER_DEEPPK,
    CONSUMER_MOLECULAR_WEIGHT,
    CONSUMER_NPCLASSIFIER,
)
from funsuite_bgc_np.structure_routing import analog_hits

FIXTURES = Path(__file__).parent / "fixtures" / "routing"
SRC = Path(__file__).resolve().parent.parent / "src" / "funsuite_bgc_np"
DEMO, GCF, RICK = "NC_007199.1", "GCF_000585535.1", "Rickiella_edulis"

#: The real ``region_predictions`` of the demo (``NC_007199.1.json`` of the fixtures): region number -> SMILES.
DEMO_REGION_4_SMILES = "NC(Cc1ccccc1)C(=O)NC(CO)C(=O)NC(CC1=CNc2c1cccc2)C(=O)O"
DEMO_REGION_5_SMILES = "NC(C)C(=O)NC([*])C(=O)NC(CC1=CNc2c1cccc2)C(=O)NC(C)C(=O)O"
DEMO_REGION_6_SMILES = "C([*])C(-O)"


def bgc_of(sample: str, prefix: str) -> ConsolidatedBGC:
    excerpt = json.loads((FIXTURES / sample / "consolidated_excerpt.json").read_text(encoding="utf-8"))
    (record,) = [b for b in excerpt["bgcs"] if b["consolidated_id"].startswith(prefix + "_")]
    return ConsolidatedBGC.model_validate(record)


def sources_of(sample: str, antismash: bool = True) -> RoutingEvidenceSources:
    return RoutingEvidenceSources(
        antismash_dir=FIXTURES / sample / "antismash" if antismash else None,
        funbgcex_dir=FIXTURES / sample / "funbgcex",
    )


def hints_of(sample: str, prefix: str, **kwargs: bool) -> list[HintSmiles]:
    harvest = harvest_core_evidence(bgc_of(sample, prefix), sources_of(sample, **kwargs))
    assert harvest.problems == [] and harvest.shared == []
    return harvest.hints


def real_case(sample: str, bgc: str) -> dict[str, Any]:
    cases = json.loads((FIXTURES / "routing_cases.json").read_text(encoding="utf-8"))
    (case,) = [c for c in cases if c["sample"] == sample and c["bgc"] == bgc]
    return case


def with_references(bgc: ConsolidatedBGC, sample: str, number: str) -> ConsolidatedBGC:
    """``bgc`` with the MIBiG top hit and the FunBGCs entry the real report holds for it (the excerpt leaves them out)."""
    case = real_case(sample, number)
    similar = case["funbgcs_similar_bgc"]
    return bgc.model_copy(
        update={
            "mibig_top_hit": case["mibig_top_hit"],
            "funbgcs_similar_bgc": FunbgcsSimilarBgc.model_validate(similar) if similar else None,
        }
    )


class TestHintSmilesFromTheAntismashJson:
    """antiSMASH's ``region_predictions``, keyed by the BGC's region, are the hint (decision D15)."""

    def test_the_hr_pks_region_is_a_wildcard_fragment(self) -> None:
        (hint,) = hints_of(DEMO, "BGC_009")  # region 6: the HR-PKS of the demo
        assert hint.smiles == DEMO_REGION_6_SMILES
        assert (hint.polymer, hint.region, hint.candidate_cluster) == ("(pk)", "region006", 8)
        assert hint.ordering == ["AFUA_6G13930"] and hint.docking_used is False
        flag = hint.structure_completeness
        assert flag is not None and (flag.status, flag.wildcard_atoms) == ("partial", 1)
        assert flag.method == "funsuite-heuristic:wildcard-atom" and flag.toolkit.startswith("pikachu-chem@")

    def test_the_nrps_region_with_every_substrate_called_is_whole(self) -> None:
        # region 4 holds two candidate clusters of the region (sc_number 4 and 5), identical: both are antiSMASH's entries
        hints = hints_of(DEMO, "BGC_007")
        assert [h.candidate_cluster for h in hints] == [4, 5]
        assert {h.smiles for h in hints} == {DEMO_REGION_4_SMILES}
        assert {h.polymer for h in hints} == {"(Phe - Ser) + (D-Trp)"}
        assert {tuple(h.ordering) for h in hints} == {("AFUA_6G09660", "AFUA_6G09610")}
        assert all(h.structure_completeness and h.structure_completeness.status == "complete" for h in hints)
        assert all(h.structure_completeness and h.structure_completeness.reason is None for h in hints)

    def test_a_region_with_an_uncalled_substrate_is_partial_and_keeps_the_gene_order(self) -> None:
        (hint,) = hints_of(DEMO, "BGC_008")  # region 5: BGC_008, 4 modules, one A domain without a call
        assert (hint.smiles, hint.region, hint.polymer) == (DEMO_REGION_5_SMILES, "region005", "(Ala) + (X - D-Trp - Ala)")
        assert hint.ordering == ["AFUA_6G12050", "AFUA_6G12080"]
        assert hint.structure_completeness is not None and hint.structure_completeness.wildcard_atoms == 1

    def test_the_prediction_of_the_bgcs_own_region_is_taken_not_another_of_the_record(self) -> None:
        # RICKED_scaf_74 has region 1 (a PKS: C(C)CC(=O)O) and region 2 (the siderophore NRPS BGC_027: four wildcards)
        (hint,) = hints_of(RICK, "BGC_027")
        assert hint.region == "region002" and hint.polymer == "(X - X - X - X)" and hint.ordering == ["RICKED_008325"]
        assert hint.structure_completeness is not None and hint.structure_completeness.wildcard_atoms == 4

    def test_a_single_unknown_residue_is_a_fragment_not_a_compound(self) -> None:
        (hint,) = hints_of(GCF, "BGC_052")
        assert hint.smiles == "NC([*])C(=O)O" and hint.structure_completeness is not None
        assert hint.structure_completeness.status == "partial"

    def test_every_hint_carries_the_collinearity_assumption_its_source_and_its_provenance(self) -> None:
        for sample, bgc in ((DEMO, "BGC_007"), (DEMO, "BGC_009"), (RICK, "BGC_027"), (GCF, "BGC_028")):
            for hint in hints_of(sample, bgc):
                assert hint.collinearity_assumed is True
                assert hint.source == "antismash.modules.nrps_pks.region_predictions"
                assert hint.method == "upstream:antiSMASH@8.0.4"  # the version the JSON writes

    def test_the_hint_says_which_consumers_never_get_it(self) -> None:
        (hint,) = hints_of(DEMO, "BGC_009")
        assert set(hint.withheld) == set(HINT_WITHHELD_CONSUMERS) == {
            CONSUMER_BGC_MAP, CONSUMER_NPCLASSIFIER, CONSUMER_CLASSYFIRE,
            CONSUMER_MOLECULAR_WEIGHT, CONSUMER_ADMET_AI, CONSUMER_DEEPPK,
        }
        assert all("hint_smiles" in reason and "no scorer or service" in reason for reason in hint.withheld.values())

    def test_a_region_antismash_made_no_prediction_for_has_no_hint(self) -> None:
        assert hints_of(DEMO, "BGC_001") == []  # a terpene region: no NRPS/PKS candidate cluster, no region_predictions[1]

    def test_without_the_json_there_is_no_hint_and_no_problem(self, tmp_path: Path) -> None:
        antismash = tmp_path / "antismash"
        shutil.copytree(FIXTURES / DEMO / "antismash", antismash)
        (antismash / "NC_007199.1.json").unlink()
        harvest = harvest_core_evidence(bgc_of(DEMO, "BGC_009"), RoutingEvidenceSources(antismash, FIXTURES / DEMO / "funbgcex"))
        assert harvest.hints == [] and harvest.problems == [] and harvest.shared == []
        assert [c.locus_tag for c in harvest.cores][:1] == ["AFUA_6G13930"]  # the cores are read from the GenBank all the same

    def test_a_bgc_without_an_antismash_region_has_no_hint(self) -> None:
        assert hints_of(DEMO, "BGC_009", antismash=False) == []

    def test_an_empty_prediction_is_not_a_hint(self, tmp_path: Path) -> None:
        # antiSMASH writes "" for a candidate cluster it could build nothing for (4 regions of the real samples)
        antismash = tmp_path / "antismash"
        shutil.copytree(FIXTURES / DEMO / "antismash", antismash)
        path = antismash / "NC_007199.1.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        predictions = data["records"][0]["modules"]["antismash.modules.nrps_pks"]["region_predictions"]
        predictions["6"][0]["smiles"] = ""
        path.write_text(json.dumps(data), encoding="utf-8")
        harvest = harvest_core_evidence(bgc_of(DEMO, "BGC_009"), RoutingEvidenceSources(antismash, None))
        assert harvest.hints == [] and harvest.shared == []

    def test_a_json_without_a_version_names_the_tool_version_unknown(self, tmp_path: Path) -> None:
        antismash = tmp_path / "antismash"
        shutil.copytree(FIXTURES / DEMO / "antismash", antismash)
        path = antismash / "NC_007199.1.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        del data["version"]
        path.write_text(json.dumps(data), encoding="utf-8")
        (hint,) = harvest_core_evidence(bgc_of(DEMO, "BGC_009"), RoutingEvidenceSources(antismash, None)).hints
        assert hint.method == "upstream:antiSMASH@unknown"

    def test_the_wildcard_is_counted_on_the_parsed_structure(self, monkeypatch: pytest.MonkeyPatch) -> None:
        seen: list[tuple[str, str]] = []
        real = routing_evidence.assess_structure

        def spy(smiles: str | None, *, toolkit: str, **kwargs: Any) -> Any:
            seen.append((smiles or "", toolkit))
            return real(smiles, toolkit=toolkit, **kwargs)

        monkeypatch.setattr(routing_evidence, "assess_structure", spy)
        hints_of(DEMO, "BGC_009")
        assert seen == [(DEMO_REGION_6_SMILES, "pikachu")]  # Chemical Structure's toolkit: funsuite-raichu has no RDKit
        for module in ("routing_evidence.py", "structure_routing.py"):
            source = (SRC / module).read_text(encoding="utf-8")
            assert not re.search(r"""['"]\*['"]\s+in\b|\.count\(\s*['"]\*['"]""", source), f"{module} must not search a string for '*'"

    def test_a_missing_pikachu_keeps_the_hint_and_is_said_once(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def missing(*args: Any, **kwargs: Any) -> Any:
            raise RuntimeError("The wildcard check of Chemical Structure needs PIKAChU")

        monkeypatch.setattr(routing_evidence, "assess_structure", missing)
        harvest = harvest_core_evidence(bgc_of(DEMO, "BGC_007"), sources_of(DEMO))  # two hints, one problem
        assert [h.structure_completeness for h in harvest.hints] == [None, None]
        (problem,) = harvest.shared
        assert "wildcard atoms" in problem.message and "PIKAChU" in problem.message


class TestAnUnreadableJsonIsSaidNotSilent:
    @staticmethod
    def _harvest(tmp_path: Path, content: str, prefix: str = "BGC_009") -> routing_evidence.CoreHarvest:
        antismash = tmp_path / "antismash"
        shutil.copytree(FIXTURES / DEMO / "antismash", antismash)
        (antismash / "NC_007199.1.json").write_text(content, encoding="utf-8")
        return harvest_core_evidence(bgc_of(DEMO, prefix), RoutingEvidenceSources(antismash, FIXTURES / DEMO / "funbgcex"))

    def test_a_cut_json_is_one_shared_problem_that_names_what_is_missing(self, tmp_path: Path) -> None:
        harvest = self._harvest(tmp_path, '{"records": [')
        (problem,) = harvest.shared
        assert problem.file == "NC_007199.1.json"
        assert "region predictions" in problem.message and "hint_smiles" in problem.message and "active-site checks" in problem.message
        assert harvest.hints == [] and harvest.cores  # the record is still written

    @pytest.mark.parametrize(
        "bad_entry",
        [
            {"sc_number": "6", "polymer": "(pk)", "docking_used": False, "smiles": "C", "ordering": []},
            {"sc_number": 6, "polymer": "(pk)", "docking_used": "no", "smiles": "C", "ordering": []},
            {"sc_number": 6, "polymer": "(pk)", "docking_used": False, "smiles": None, "ordering": []},
            {"sc_number": 6, "polymer": "(pk)", "docking_used": False, "smiles": "C", "ordering": "AFUA_6G13930"},
            "not-an-object",
        ],
    )
    def test_a_region_prediction_that_is_not_antismash_8s_layout_is_a_problem(self, tmp_path: Path, bad_entry: Any) -> None:
        data = json.loads((FIXTURES / DEMO / "antismash" / "NC_007199.1.json").read_text(encoding="utf-8"))
        data["records"][0]["modules"]["antismash.modules.nrps_pks"]["region_predictions"]["6"] = [bad_entry]
        harvest = self._harvest(tmp_path, json.dumps(data))
        assert [p.file for p in harvest.shared] == ["NC_007199.1.json"] and harvest.hints == []

    def test_a_region_key_that_is_not_a_number_is_a_problem(self, tmp_path: Path) -> None:
        data = json.loads((FIXTURES / DEMO / "antismash" / "NC_007199.1.json").read_text(encoding="utf-8"))
        data["records"][0]["modules"]["antismash.modules.nrps_pks"]["region_predictions"] = {"six": []}
        assert [p.file for p in self._harvest(tmp_path, json.dumps(data)).shared] == ["NC_007199.1.json"]

    def test_the_active_site_checks_and_the_hints_share_one_read(self) -> None:
        sources = sources_of(DEMO)
        table = sources.antismash_json()
        assert sources.antismash_json() is table  # read once for the sample
        assert table.checks and {key for key, _ in table.predictions} == {"NC_007199.1"}
        assert sorted(number for _, number in table.predictions) == [2, 3, 4, 5, 6]


class TestAnalogHit:
    """The closest characterised cluster by name: its two sources are told apart by the accession (decision D4)."""

    def test_the_mibig_top_hit_is_recorded_by_name_with_its_class_and_similarity(self) -> None:
        case = real_case(DEMO, "007")
        (hit,) = analog_hits(case["mibig_top_hit"], None)
        assert (hit.source, hit.accession, hit.cluster_type) == ("mibig_knownclusterblast", "BGC0002162.3", "terpene")
        assert hit.name.startswith("sesterfisherol/") and (hit.similarity, hit.scope) == (100, "cluster")
        assert hit.similarity_basis == "knownclusterblast_cluster_similarity"
        assert hit.structure is None and hit.method == "upstream:antiSMASH@8.0.4"

    def test_funbgcexs_similar_bgc_is_a_funbgcs_entry_with_its_own_similarity_basis(self) -> None:
        case = real_case(GCF, "019")  # no MIBiG hit; FunBGCeX's Similar BGC is FBGC00372 (SidA only)
        assert case["mibig_top_hit"] is None
        (hit,) = analog_hits(None, FunbgcsSimilarBgc.model_validate(case["funbgcs_similar_bgc"]))
        assert (hit.source, hit.accession, hit.similarity) == ("funbgcex_similar_bgc", "FBGC00372", 53.1)
        assert hit.name == "triacetylfusarinine C/hydroxyferricrocin" and hit.cluster_type is None
        assert hit.similarity_basis == "funbgcex_similarity_score" and hit.structure is None
        assert hit.method == "upstream:funbgcex@1.0.1"

    def test_both_sources_are_listed_when_a_bgc_has_both_mibig_first(self) -> None:
        case = real_case(GCF, "052")
        hits = analog_hits(case["mibig_top_hit"], FunbgcsSimilarBgc.model_validate(case["funbgcs_similar_bgc"]))
        assert [(h.source, h.accession, h.similarity) for h in hits] == [
            ("mibig_knownclusterblast", "BGC0002710.2", 25),
            ("funbgcex_similar_bgc", "FBGC00374", 52.5),
        ]

    @pytest.mark.parametrize(("sample", "number", "accession"), [(RICK, "027", "FBGC00372"), (DEMO, "003", "FBGC00189"), (RICK, "003", "FBGC00191")])
    def test_an_older_report_keeps_a_funbgcs_entry_in_mibig_top_hit_and_it_is_told_by_its_accession(
        self, sample: str, number: str, accession: str
    ) -> None:
        case = real_case(sample, number)
        assert case["funbgcs_similar_bgc"] is None and case["mibig_top_hit"]["accession"] == accession  # written before T134
        (hit,) = analog_hits(case["mibig_top_hit"], None)
        assert (hit.source, hit.accession) == ("funbgcex_similar_bgc", accession)
        assert hit.similarity_basis == "funbgcex_similarity_score" and hit.cluster_type is None
        assert hit.method == "upstream:funbgcex@1.0.1" and hit.structure is None

    def test_a_funbgcs_id_is_listed_once_the_dedicated_field_winning(self) -> None:
        entry = FunbgcsSimilarBgc(accession="FBGC00372", description="named in the field", similarity=50.0)
        old_style = {"accession": "FBGC00372", "description": "named in mibig_top_hit", "similarity": 49.0}
        (hit,) = analog_hits(old_style, entry)
        assert (hit.name, hit.similarity) == ("named in the field", 50.0)
        two = analog_hits(old_style, FunbgcsSimilarBgc(accession="FPROT00007", description="other", similarity=1.0))
        assert [h.accession for h in two] == ["FPROT00007", "FBGC00372"]

    def test_a_mibig_hit_that_may_not_name_the_bgc_is_never_an_analog_hit(self) -> None:
        """T479 (decisions 56, 58): the consolidation judges the BGC's top hit; an ineligible one (a reference of two genes,
        no core gene hit, ...) is evidence in BGC Mining's report and BGC Annotate, and no analog hit here."""
        case = real_case(GCF, "052")
        eligible = {**case["mibig_top_hit"], "label_eligible": True, "label_reason": "eligible"}
        (kept,) = analog_hits(eligible, None)
        assert (kept.accession, kept.label_eligible, kept.label_reason) == (case["mibig_top_hit"]["accession"], True, "eligible")
        (borderline,) = analog_hits({**eligible, "label_eligible": "borderline", "label_reason": "eligible_at_the_one_to_one_floor"}, None)
        assert borderline.label_eligible == "borderline" and borderline.label_reason == "eligible_at_the_one_to_one_floor"
        refused = {**case["mibig_top_hit"], "label_eligible": False, "label_reason": "weak_small_reference"}
        assert analog_hits(refused, None) == []
        # FunBGCeX's Similar BGC is another source and is not judged by this rule
        funbgcs = FunbgcsSimilarBgc(accession="FBGC00058", description="gliotoxin", similarity=0.8)
        (only,) = analog_hits(refused, funbgcs)
        assert only.source == "funbgcex_similar_bgc" and only.label_eligible is None

    def test_a_hit_that_records_no_eligibility_is_read_as_it_always_was(self) -> None:
        """A report written before T479 (or a hit the rule could not assess): nothing is inferred, the hit stays an analog hit."""
        case = real_case(GCF, "052")
        for label in (None, "absent"):
            hit = {k: v for k, v in case["mibig_top_hit"].items() if k != "label_eligible"}
            if label is None:
                hit["label_eligible"] = None
            (kept,) = analog_hits(hit, None)
            assert kept.label_eligible is None and kept.label_reason is None and kept.accession == hit["accession"]

    def test_a_bgc_with_neither_has_no_analog_hit(self) -> None:
        case = real_case(DEMO, "002")
        assert case["mibig_top_hit"] is None and case["funbgcs_similar_bgc"] is None
        assert analog_hits(None, None) == [] and analog_hits({}, None) == []
        assert analog_hits({"accession": ""}, None) == []

    def test_a_legacy_hit_without_a_similarity_has_no_basis(self) -> None:
        (hit,) = analog_hits({"accession": "BGC0000355", "description": "fumiquinazoline", "funsuite_synteny_score": 0.7}, None)
        assert (hit.similarity, hit.similarity_basis) == (None, None) and hit.source == "mibig_knownclusterblast"

    def test_no_analog_hit_ever_holds_a_structure(self) -> None:
        assert set(AnalogHit.model_fields) == {
            "source", "accession", "name", "cluster_type", "similarity", "similarity_basis", "scope", "structure", "method",
            "label_eligible", "label_reason",  # T479: the consolidation's verdict on a MIBiG hit, copied
        }
        with pytest.raises(ValidationError):
            AnalogHit(source="mibig_knownclusterblast", accession="BGC0000001.1", structure="CC(=O)O")  # type: ignore[arg-type]
        for sample, number in ((DEMO, "007"), (DEMO, "008"), (GCF, "052"), (GCF, "019"), (RICK, "027")):
            case = real_case(sample, number)
            similar = case["funbgcs_similar_bgc"]
            for hit in analog_hits(case["mibig_top_hit"], FunbgcsSimilarBgc.model_validate(similar) if similar else None):
                assert hit.model_dump()["structure"] is None

    def test_it_does_not_change_the_hit_it_reads(self) -> None:
        case = real_case(GCF, "052")
        before = json.dumps(case["mibig_top_hit"], sort_keys=True)
        analog_hits(case["mibig_top_hit"], None)
        assert json.dumps(case["mibig_top_hit"], sort_keys=True) == before


class TestTheRecordCarriesBothOnEveryRoute:
    """Whatever the gate decides, the record carries what it has; neither ever becomes a prediction."""

    @staticmethod
    def _predict(bgc: ConsolidatedBGC, sample: str = DEMO) -> TierAStructurePrediction:
        return ChemicalStructurePredictor().predict_bgc(
            bgc,
            antismash_dir=FIXTURES / sample / "antismash",
            routing_sources=sources_of(sample),
            skip_raichu=True,
            skip_bgc_map=True,
        )

    def test_a_bypassed_record_carries_the_hint_and_the_analog_hit(self) -> None:
        record = self._predict(with_references(bgc_of(DEMO, "BGC_009"), DEMO, "009"))
        assert record.tractability_tier == "Bypassed"
        assert [h.smiles for h in record.hint_smiles] == [DEMO_REGION_6_SMILES]
        assert [(a.accession, a.name) for a in record.analog_hit] == [("BGC0000129.3", "pyripyropene A")]
        assert record.predicted_structure_smiles is None and record.predicted_monomer_sequence == []

    def test_a_tier_a_record_carries_them_beside_its_own_structure_fields(self, monkeypatch: pytest.MonkeyPatch) -> None:
        with_calls(monkeypatch, "AFUA_6G12050", "AFUA_6G12080")  # the substrate calls of antiSMASH's JSON, not in the fixture
        record = self._predict(with_references(bgc_of(DEMO, "BGC_008"), DEMO, "008"))
        assert record.tractability_tier == "Tier A" and record.structure_route == "A_ASSEMBLE"
        assert [h.region for h in record.hint_smiles] == ["region005"]
        assert [a.accession for a in record.analog_hit] == ["BGC0000355.5"]
        # skip_raichu: no engine produced a structure, and the hint did not stand in for one
        assert record.predicted_structure_smiles is None and record.structure_completeness is None

    def test_a_ripp_record_carries_the_analog_hit_it_has(self, monkeypatch: pytest.MonkeyPatch) -> None:
        bgc = bgc_of(DEMO, "BGC_001").model_copy(update={"consensus_class": "RiPP"})
        bgc = with_references(bgc, DEMO, "003")  # the FunBGCs entry the older report of BGC_003 holds
        with_evidence(monkeypatch, [core("RIPP_PP_1", "FB:RiPP PP")])  # a RiPP is A_PARTIAL only with a precursor ORF (item 28)
        record = self._predict(bgc)
        assert record.status == TractabilityGate.STATUS_RIPP
        assert [a.accession for a in record.analog_hit] == ["FBGC00189"] and record.hint_smiles == []

    def test_a_bgc_with_neither_has_empty_lists(self) -> None:
        record = self._predict(bgc_of(DEMO, "BGC_001"))
        assert record.analog_hit == [] and record.hint_smiles == []

    def test_the_other_samples_records(self) -> None:
        siderophore = self._predict(with_references(bgc_of(RICK, "BGC_027"), RICK, "027"), RICK)
        assert [h.region for h in siderophore.hint_smiles] == ["region002"]
        assert [(a.source, a.accession) for a in siderophore.analog_hit] == [("funbgcex_similar_bgc", "FBGC00372")]
        both = self._predict(with_references(bgc_of(GCF, "BGC_052"), GCF, "052"), GCF)
        assert [a.source for a in both.analog_hit] == ["mibig_knownclusterblast", "funbgcex_similar_bgc"]

    def test_the_report_round_trips_and_an_unreadable_json_is_a_routing_evidence_warning(self, tmp_path: Path) -> None:
        antismash = tmp_path / "antismash"
        shutil.copytree(FIXTURES / DEMO / "antismash", antismash)
        (antismash / "NC_007199.1.json").write_text("not json", encoding="utf-8")
        predictor = ChemicalStructurePredictor()
        record = predictor.predict_bgc(
            bgc_of(DEMO, "BGC_009"), antismash_dir=antismash, routing_sources=RoutingEvidenceSources(antismash, None),
            skip_raichu=True, skip_bgc_map=True,
        )
        assert record.hint_smiles == []
        warnings = [w for w in record.metadata["chemical_structure_warnings"] if w["file"] == "NC_007199.1.json"]
        assert [w["stage"] for w in warnings] == ["routing-evidence"] and "hint_smiles" in warnings[0]["message"]
        assert [w["file"] for w in predictor.chemical_structure_warnings] == ["NC_007199.1.json"]  # once for the sample

        good = self._predict(with_references(bgc_of(DEMO, "BGC_007"), DEMO, "007"))
        report = ChemicalStructureReport(sample_id="s", created_at="now", predictions=[good])
        again = ChemicalStructureReport.model_validate_json(report.model_dump_json())
        assert again == report and len(again.predictions[0].hint_smiles) == 2


class TestOlderReportsLoad:
    def test_a_hint_with_a_missing_completeness_still_loads(self) -> None:
        hint = HintSmiles.model_validate(
            {"smiles": "C", "region": "region001", "candidate_cluster": 1, "method": "upstream:antiSMASH@8.0.4"}
        )
        assert hint.collinearity_assumed is True and hint.structure_completeness is None and hint.withheld == {}

    def test_collinearity_is_always_assumed(self) -> None:
        with pytest.raises(ValidationError):
            HintSmiles.model_validate(
                {"smiles": "C", "region": "region001", "candidate_cluster": 1, "method": "upstream:antiSMASH@8.0.4", "collinearity_assumed": False}
            )


class TestNeitherReachesAConsumer:
    """A hint is never scored and never shown as predicted; an analog hit never fills a structure field."""

    @staticmethod
    def _report_with_a_whole_hint() -> dict[str, Any]:
        (hint,) = hints_of(DEMO, "BGC_007")[:1]
        assert hint.smiles == DEMO_REGION_4_SMILES and hint.structure_completeness.status == "complete"  # type: ignore[union-attr]
        record = TierAStructurePrediction(
            bgc_id="BGC_007", consensus_class="NRPS", tractability_tier="Bypassed", status="Bypassed",
            hint_smiles=[hint], analog_hit=analog_hits(real_case(DEMO, "007")["mibig_top_hit"], None),
        )
        return json.loads(ChemicalStructureReport(sample_id="s", created_at="now", predictions=[record]).model_dump_json())

    def test_chemical_classification_and_bioactivity_properties_read_no_hint_and_no_analog_as_a_structure(self, tmp_path: Path) -> None:
        report = self._report_with_a_whole_hint()
        source = tmp_path / "chemical_structure.json"
        for records in (ChemicalClassifier._record_inputs(report, source), _records_from_report(report, source)):
            (record,) = records
            assert record["smiles"] is None and record.get("structure_completeness") is None
            assert DEMO_REGION_4_SMILES not in json.dumps(record, default=str)
            assert "sesterfisherol" not in json.dumps(record, default=str)  # the analog hit is no input either

    def test_bgc_map_is_not_queued_for_a_hint(self) -> None:
        predictor = ChemicalStructurePredictor()
        record = predictor.predict_bgc(
            bgc_of(DEMO, "BGC_007"), antismash_dir=FIXTURES / DEMO / "antismash", routing_sources=sources_of(DEMO),
            skip_raichu=True, skip_bgc_map=False, defer_bgc_map=True,
        )
        assert record.hint_smiles and record.bgc_map_match_score is None
        assert predictor._pending_map == [] and "withheld" not in record.metadata

    def test_only_the_harvest_and_the_models_name_a_hint(self) -> None:
        """No scorer, service, exporter or CLI module mentions ``hint_smiles``: it cannot reach one.

        T245 adds one reader, the web server's ``_embed_hint_svgs`` (``server/pipeline_runner.py``), which reads the drawing
        Chemical Structure recorded on each hint and embeds it for the hint block: it names the field once, in that function, and hands
        the hint to nothing else (Chemical Classification and Bioactivity & Properties read their inputs from the Chemical Structure report, ``test_chemical_classification_and_bioactivity_properties_...``).
        """
        named = sorted(
            path.relative_to(SRC).as_posix()
            for path in SRC.rglob("*.py")
            if re.search(r"hint_smiles|HintSmiles", path.read_text(encoding="utf-8"))
        )
        assert named == ["chemical_structure.py", "consolidation/models.py", "routing_evidence.py", "server/pipeline_runner.py"]
        server = (SRC / "server" / "pipeline_runner.py").read_text(encoding="utf-8")
        body = server[server.index("def _embed_hint_svgs(") : server.index("\ndef ", server.index("def _embed_hint_svgs(") + 1)]
        assert server.count('"hint_smiles"') == body.count('"hint_smiles"') == 1, "the server reads the hints in _embed_hint_svgs only"
        assert re.findall(r"hint\[\"(\w+)\"\]\s*=", body) == ["svg_content"], "it adds the drawing and changes nothing else"

    def test_chemical_structure_hands_the_hint_and_the_analog_hit_to_the_record_constructors_only(self) -> None:
        source = (SRC / "chemical_structure.py").read_text(encoding="utf-8")
        # the Bypassed, RiPP and Tier A records each take them; no engine call, scorer queue or SMILES variable does
        assert source.count("hint_smiles=evidence.hints,") == 3 and source.count("analog_hit=analog_hits(bgc.mibig_top_hit, bgc.funbgcs_similar_bgc),") == 3
        assert not re.search(r"predicted_smiles\s*=\s*[^\n]*(?:hints|analog)", source)
        assert not re.search(r"_queue_bgc_map\([^)]*(?:hints|analog)", source)

    def test_only_the_route_helper_reads_them_in_the_web(self) -> None:
        # T236: the Chemical Structure tab shows the analog hit (by name) and the hint (as text), through one helper that hands the components views
        web = Path(__file__).resolve().parent.parent / "web" / "src"
        readers = [
            path.relative_to(web).as_posix()
            for path in web.rglob("*")
            if path.suffix in {".ts", ".tsx"}
            and "tests" not in path.relative_to(web).parts
            and path.name != "bgc.ts"
            and re.search(r"hint_smiles|analog_hit", path.read_text(encoding="utf-8"))
        ]
        assert readers == ["utils/structureRoute.ts"]
