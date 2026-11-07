"""The Starship components of a Gene Prediction sequence (T628, board decision 72, D1 to D3; ``docs/gene_prediction.md`` §4.10).

One record per locus of starfish's six gene families, the state of the gene that lies on it by one ordered rule (``remnant``, ``disrupted``, ``truncated``, ``intact``), a called lesion in
the gene's introns flagged by the intact-model gate (``lesion_in_intron``) and starfish always run by Gene Prediction. The unit tier runs no tool: the HMM scorer is a stand-in that answers
the coverage a test names (the real scorer is T570's, tested in ``test_family_choice.py``), the lesion sites are written by hand on the real window of the Af293 locus the lesion tests use,
and the Gene Prediction trees are made by ``finish_step`` on a synthetic sequence with the starfish chain stood in for (``tests/starfish_step0_testkit.py``).
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import pytest

from funsuite_bgc_np.consolidation.models import (
    GENE_PREDICTION_GENE_FLAGS,
    STARSHIP_COMPONENT_STATES,
    StarfishCaptain,
    StarshipComponent,
)
from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.gene_prediction.family_loci import Coverage
from funsuite_bgc_np.gene_prediction.gate import FLAG_LESION_IN_INTRON, LesionAlignment, LesionSite, apply_gate, introns_of, lesion_placements
from funsuite_bgc_np.gene_prediction.pfam_scan import DomainHit
from funsuite_bgc_np.gene_prediction.starfish_families import FamilyLocusRaw
from funsuite_bgc_np.gene_prediction.starship_components import ComponentModel, build_components, components_by_gene, coverage_floor, write_components_tsv
from funsuite_bgc_np.starship_format import COMPONENT_COLUMNS, lesions_cell, profiles_cell

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_gene_prediction_lesions import GENEML_MODEL, model, real_window  # noqa: E402

# With Gene Prediction CoreFinder always runs (T614): the BGC-Finder process is stood in for in the tests that run the step
pytestmark = pytest.mark.usefixtures("corefinder_stand_in")

FLOOR = TOOL_DEFAULTS["bgc_annotate"]["starship_min_domain_coverage"]


class FakeScorer:
    """The coverage of each protein by name (a protein not named has none: no included domain)."""

    def __init__(self, coverage: dict[str, float], profile: str = "DUF3435") -> None:
        self.coverage_of, self.profile = coverage, profile
        self.asked: list[tuple[list[str], list[str]]] = []

    def coverage(self, proteins, families):
        self.asked.append((sorted(proteins), list(families)))
        return {name: (Coverage(self.coverage_of[name], self.profile) if name in self.coverage_of else None) for name in proteins}


def gene(tag: str, start: int, end: int, strand: int = 1, *, segments=None, partial_3: bool = False) -> ComponentModel:
    return ComponentModel(tag, start, end, strand, tuple(segments or [(start, end)]), partial_3, "MKV" + tag)


def starfish_locus(family: str, name: str, start: int, end: int, strand: int = 1, profile: str = "prometheusFam") -> FamilyLocusRaw:
    return FamilyLocusRaw(family, name, "S1", start, end, strand, 100.0, profile, 1e-50, 140.0, "MKV")


def pfam_hit(accession: str, start: int, end: int, strand: int = 1, bitscore: float = 120.0, name: str = "DUF3435") -> DomainHit:
    return DomainHit(accession, name, None, strand, 1, start, end, "f+1_1", 1, 100, bitscore, 0.0, 1e-30, 1e-32)


FAMILY_OF = {"PF11917": "tyr", "PF12520": "duf3723", "PF01794": "fre"}


def captain(gene_id: str, family: str | None = "prometheusFam", origin: str = "existing", start: int = 1, end: int = 100) -> StarfishCaptain:
    return StarfishCaptain(
        gene_id=gene_id, contig="S1", start=start, end=end, strand=1, neighbourhood_id="s00001", neighbourhood_start=1, neighbourhood_end=4000, gene_origin=origin,
        captain_family=family, family_evalue=1e-30 if family else None, family_bitscore=100.0 if family else None, method="upstream:starfish@1.1.0",
    )


def build(kept, *, loci=(), hits=(), captains=(), lesions=(), assessed=True, coverage=None, starfish_answered=True, called=True):
    return build_components(
        contig="S1", kept=kept, starfish_loci=loci, starfish_answered=starfish_answered, starfish_method="upstream:starfish@1.1.0", captains=captains, captains_called=called,
        pfam_hits=hits, pfam_method="upstream:pyhmmer@0.11.0", lesions=lesions, lesions_assessed=assessed, scorer=FakeScorer(coverage or {}), family_of=FAMILY_OF,
    )


def lesion(start: int, end: int | None = None, signal: str = "frameshift", call: str = "LC001", strand: int = 1) -> LesionAlignment:
    end = start if end is None else end
    return LesionAlignment("miniprot", min(start, 1), end + 100, strand, (LesionSite(start, end, signal, call),))


# ---- where a called lesion lies on a gene

TWO_EXONS = gene("g1", 100, 900, segments=[(100, 400), (551, 900)])  # an intron at 401-550


class TestWhereALesionLies:
    def test_the_introns_of_a_model_are_the_gaps_between_its_segments(self):
        assert introns_of(TWO_EXONS) == [(401, 550)] and introns_of(gene("g", 1, 50)) == []

    def test_a_called_frameshift_or_stop_inside_an_intron_is_placed_there(self):
        found = lesion_placements(TWO_EXONS, [lesion(450, signal="frameshift", call="LC009"), lesion(480, 482, "internal_stop", "LC009")])
        assert [(p.call, p.signal, p.start, p.end, p.where, p.intron) for p in found] == [
            ("LC009", "frameshift", 450, 450, "intron", (401, 550)),
            ("LC009", "internal_stop", 480, 482, "intron", (401, 550)),
        ]

    def test_a_frameshift_that_shares_a_base_with_a_coding_segment_is_in_the_cds(self):
        (found,) = lesion_placements(TWO_EXONS, [lesion(300, 301)])
        assert found.where == "cds" and found.intron is None

    def test_a_stop_inside_a_coding_segment_is_in_the_cds_and_a_stop_the_aligned_proteins_own_intron_splits_is_not_placed(self):
        assert [p.where for p in lesion_placements(TWO_EXONS, [lesion(600, 602, "internal_stop")])] == ["cds"]
        # a site wider than a codon that is not inside an intron is read at its two ends, which are bases of the aligned protein's exons: no placement
        assert lesion_placements(TWO_EXONS, [lesion(390, 560, "internal_stop")]) == []

    def test_the_terminal_stop_codon_is_placed_when_a_called_stop_is_exactly_its_site(self):
        (found,) = lesion_placements(TWO_EXONS, [lesion(898, 900, "internal_stop")])
        assert found.where == "terminal_stop"
        assert lesion_placements(TWO_EXONS, [lesion(897, 899, "internal_stop")])[0].where == "cds"  # one base off: a stop inside the CDS, not its terminal codon

    def test_a_site_on_the_other_strand_or_outside_the_model_is_not_placed(self):
        assert lesion_placements(TWO_EXONS, [lesion(450, strand=-1), lesion(2000)]) == []

    def test_sites_flagged_by_several_alignments_are_one_placement_with_their_count(self):
        (found,) = lesion_placements(TWO_EXONS, [lesion(450), lesion(450), lesion(450)])
        assert found.alignments == 3


class TestTheGateFlagsALesionInAnIntron:
    """The real window of the Af293 locus the lesion tests use and its real gene model (two exons, an intron at 822-942); the lesion sites are written by hand."""

    def kept(self, lesions):
        sequence, *_ = real_window("lesion_intact")
        result = apply_gate([model(GENEML_MODEL, 1, len(sequence), "g")], sequence, lesions=lesions)
        assert len(result.kept) == 1 and result.rejected == ()
        return result

    def test_a_called_frameshift_in_the_intron_flags_the_gene_and_drops_nothing(self):
        assert GENEML_MODEL == [(63, 821), (943, 2418)]
        result = self.kept([LesionAlignment("miniprot", 40, 2500, 1, (LesionSite(880, 881, "frameshift", "LC004"),))])
        assert result.kept[0].flags == (FLAG_LESION_IN_INTRON,) and result.as_record()["lesion_in_intron"] == 1
        assert result.deferred_lesion_loci == ()  # a locus a kept model lies on is told once, on the model

    def test_a_called_stop_in_the_intron_flags_it_too_and_a_lesion_in_the_cds_does_not(self):
        assert self.kept([LesionAlignment("miniprot", 40, 2500, 1, (LesionSite(850, 852, "internal_stop", "LC004"),))]).kept[0].flags == (FLAG_LESION_IN_INTRON,)
        in_cds = self.kept([LesionAlignment("miniprot", 40, 2500, 1, (LesionSite(1500, 1500, "frameshift", "LC004"),))])
        assert FLAG_LESION_IN_INTRON not in in_cds.kept[0].flags and in_cds.as_record()["lesion_in_intron"] == 0

    def test_no_lesion_no_flag_and_the_flag_is_in_the_vocabulary_of_the_report(self):
        assert self.kept([]).kept[0].flags == ()
        assert "lesion_in_intron" in GENE_PREDICTION_GENE_FLAGS and FLAG_LESION_IN_INTRON == "lesion_in_intron"


# ---- the component of a family locus

class TestTheStateOfAComponent:
    def test_an_intact_gene_covers_the_family_profile_and_has_no_called_lesion(self):
        (component,) = build([gene("g1", 500, 3200)], hits=[pfam_hit("PF11917.14", 1200, 2800)], coverage={"g1": 1.0})
        assert (component.component_id, component.family, component.state, component.locus_tag, component.domain_coverage) == ("SC001", "tyr", "intact", "g1", 1.0)
        assert component.coverage_floor == FLOOR == coverage_floor() and component.lesions_assessed is True
        assert "covers 100% of the family profile DUF3435" in component.state_reasons[0] and component.lesions == []
        assert [(p.source, p.accession) for p in component.profiles] == [("pfam", "PF11917.14")]

    def test_a_called_lesion_in_an_intron_makes_the_gene_disrupted_whatever_its_coverage(self):
        (component,) = build([TWO_EXONS], hits=[pfam_hit("PF11917.14", 120, 880)], coverage={"g1": 0.97}, lesions=[lesion(480, 482, "internal_stop", "LC027")])
        assert component.state == "disrupted"
        (found,) = component.lesions
        assert (found.call, found.signal, found.start, found.end, found.where, found.intron_start, found.intron_end) == ("LC027", "internal_stop", 480, 482, "intron", 401, 550)
        assert "LC027" in component.state_reasons[0] and "intron 401-550" in component.state_reasons[0] and "g1" in component.state_reasons[0]

    def test_a_disrupted_gene_that_also_covers_too_little_says_so_and_stays_disrupted(self):
        (component,) = build([TWO_EXONS], hits=[pfam_hit("PF11917.14", 120, 880)], coverage={"g1": 0.3}, lesions=[lesion(450)])
        assert component.state == "disrupted" and any("below the floor 50%" in reason for reason in component.state_reasons)

    def test_a_gene_that_covers_too_little_of_the_profile_is_truncated(self):
        (component,) = build([gene("g1", 500, 3200)], hits=[pfam_hit("PF11917.14", 1200, 2800)], coverage={"g1": 0.4})
        assert component.state == "truncated" and "40% of the family profile DUF3435, below the floor 50%" in component.state_reasons[0]

    def test_coverage_at_the_floor_is_not_truncated(self):
        assert build([gene("g1", 500, 3200)], hits=[pfam_hit("PF11917.14", 1200, 2800)], coverage={"g1": FLOOR})[0].state == "intact"

    def test_a_gene_with_no_included_domain_of_the_family_is_truncated_with_no_coverage(self):
        (component,) = build([gene("g1", 500, 3200)], hits=[pfam_hit("PF11917.14", 1200, 2800)])
        assert component.state == "truncated" and component.domain_coverage is None and "no included domain" in component.state_reasons[0]

    def test_domain_hits_with_no_kept_gene_on_the_strand_are_a_remnant(self):
        (component,) = build([gene("g1", 500, 900, strand=-1)], hits=[pfam_hit("PF11917.14", 600, 800)], coverage={"g1": 1.0})  # the gene is on the other strand
        assert (component.state, component.locus_tag, component.gene_start, component.domain_coverage) == ("remnant", None, None, None)
        assert "no kept gene model overlaps the locus on its strand" in component.state_reasons[0]

    def test_a_run_without_lesion_calls_never_calls_a_gene_disrupted_and_says_so(self):
        (component,) = build([TWO_EXONS], hits=[pfam_hit("PF11917.14", 120, 880)], coverage={"g1": 1.0}, lesions=[lesion(450)], assessed=False)
        assert component.state == "intact" and component.lesions_assessed is False
        assert any("no protein-evidence lesion calls exist for this run" in reason for reason in component.state_reasons)

    def test_the_floor_is_the_one_number_of_bgc_annotate(self):
        (component,) = build_components(
            contig="S1", kept=[gene("g1", 500, 3200)], pfam_hits=[pfam_hit("PF11917.14", 1200, 2800)], scorer=FakeScorer({"g1": 0.6}), floor=0.7, family_of=FAMILY_OF
        )
        assert component.state == "truncated" and component.coverage_floor == 0.7  # a test may change it; the code reads TOOL_DEFAULTS["bgc_annotate"] once, here
        assert coverage_floor() == float(TOOL_DEFAULTS["bgc_annotate"]["starship_min_domain_coverage"])

    def test_the_states_are_the_four_words_of_the_rule(self):
        assert STARSHIP_COMPONENT_STATES == ("intact", "disrupted", "truncated", "remnant")


class TestTheLocusAndItsProfiles:
    def test_one_component_for_each_family_of_each_locus_numbered_by_position(self):
        kept = [gene("g1", 500, 3200), gene("g2", 9000, 9900), gene("g3", 12000, 12500, strand=-1)]
        components = build(
            kept,
            loci=[starfish_locus("tyr", "sf_tyr1", 600, 3100), starfish_locus("duf3723", "sf_duf1", 9100, 9800, profile="DUF3723")],
            hits=[pfam_hit("PF01794.26", 12100, 12400, strand=-1, name="Ferric_reduct")],
            coverage={"g1": 1.0, "g2": 0.9, "g3": 0.8},
        )
        assert [(c.component_id, c.family, c.locus_tag, c.state) for c in components] == [
            ("SC001", "tyr", "g1", "intact"),
            ("SC002", "duf3723", "g2", "intact"),
            ("SC003", "fre", "g3", "intact"),
        ]
        assert components_by_gene(components) == {"g1": [components[0]], "g2": [components[1]], "g3": [components[2]]}

    def test_a_locus_carries_starfishs_profile_and_the_pfam_entry_with_their_scores(self):
        (component,) = build(
            [gene("g1", 500, 3200)], loci=[starfish_locus("tyr", "sf_tyr1", 600, 3100)], hits=[pfam_hit("PF11917.14", 1200, 2800, bitscore=186.5), pfam_hit("PF11917.14", 900, 1100, bitscore=90.0)],
            coverage={"g1": 1.0},
        )
        starfish, pfam = component.profiles
        assert (starfish.source, starfish.name, starfish.bitscore, starfish.evalue, starfish.method) == ("starfish", "prometheusFam", 140.0, 1e-50, "upstream:starfish@1.1.0")
        assert (pfam.source, pfam.accession, pfam.bitscore, pfam.hits) == ("pfam", "PF11917.14", 186.5, 2)  # the best domain's score, both domains counted

    def test_a_locus_two_families_share_is_one_component_each_and_each_has_only_its_own_profiles(self):
        tyr, fre = build([gene("g1", 500, 3200)], hits=[pfam_hit("PF11917.14", 1200, 2800), pfam_hit("PF01794.26", 1500, 1600, name="Ferric_reduct")], coverage={"g1": 1.0})
        assert (tyr.family, fre.family, tyr.locus_id, fre.locus_id, tyr.locus_tag, fre.locus_tag) == ("tyr", "fre", "FL001", "FL001", "g1", "g1")
        assert [p.accession for p in tyr.profiles] == ["PF11917.14"] and [p.accession for p in fre.profiles] == ["PF01794.26"]

    def test_the_coverage_is_asked_once_for_each_family_and_only_for_genes_that_carry_a_locus(self):
        scorer = FakeScorer({"g1": 1.0, "g2": 0.9})
        build_components(
            contig="S1", kept=[gene("g1", 500, 3200), gene("g2", 9000, 9900), gene("g4", 20000, 20100)], pfam_hits=[pfam_hit("PF11917.14", 1200, 2800), pfam_hit("PF12520.15", 9100, 9700)],
            scorer=scorer, family_of=FAMILY_OF,
        )
        assert scorer.asked == [(["g1"], ["tyr"]), (["g2"], ["duf3723"])]  # g4 lies on no family locus: no search


class TestEveryCaptainIsNamed:
    def test_a_yr_locus_starfish_called_is_a_called_captain_with_step_1s_family(self):
        (component,) = build([gene("g1", 500, 3200)], loci=[starfish_locus("tyr", "sf_tyr1", 600, 3100)], captains=[captain("g1", "prometheusFam")], coverage={"g1": 1.0})
        assert (component.captain_call, component.captain_family, component.captain_bitscore, component.captain_evalue) == ("called", "prometheusFam", 100.0, 1e-30)

    def test_a_captain_with_no_family_hit_is_called_with_no_family(self):
        (component,) = build([gene("g1", 500, 3200)], loci=[starfish_locus("tyr", "sf_tyr1", 600, 3100)], captains=[captain("g1", None)], coverage={"g1": 1.0})
        assert component.captain_call == "called" and component.captain_family is None

    def test_two_captains_are_two_components_and_none_is_the_captain(self):
        components = build(
            [gene("g1", 500, 3200), gene("g2", 9000, 9900)], loci=[starfish_locus("tyr", "sf_tyr1", 600, 3100), starfish_locus("tyr", "sf_tyr2", 9100, 9800, profile="phoenixFam")],
            captains=[captain("g1", "prometheusFam"), captain("g2", "phoenixFam")], coverage={"g1": 1.0, "g2": 1.0},
        )
        assert [(c.locus_tag, c.captain_call, c.captain_family) for c in components] == [("g1", "called", "prometheusFam"), ("g2", "called", "phoenixFam")]

    def test_a_pfam_only_captain_family_gene_is_not_called_a_captain(self):
        (component,) = build([gene("g1", 500, 3200)], hits=[pfam_hit("PF11917.14", 1200, 2800)], captains=[], coverage={"g1": 1.0})
        assert component.captain_call == "not_called" and component.captain_family is None

    def test_a_yr_locus_at_a_site_no_gene_lies_on_is_a_remnant_captain_named_by_starfishs_own_protein(self):
        (component,) = build([], loci=[starfish_locus("tyr", "sf_tyr1", 600, 3100)], captains=[captain("sf_tyr1", "prometheusFam", origin="predicted", start=600, end=3100)])
        assert (component.state, component.captain_call, component.captain_family, component.locus_tag) == ("remnant", "called", "prometheusFam", None)

    def test_a_run_that_made_no_captain_calls_says_so_and_another_family_has_no_captain_call(self):
        yr, other = build([gene("g1", 500, 3200), gene("g2", 9000, 9900)], hits=[pfam_hit("PF11917.14", 1200, 2800), pfam_hit("PF12520.15", 9100, 9700)], starfish_answered=False, called=False, coverage={"g1": 1, "g2": 1})
        assert (yr.captain_call, other.captain_call) == ("starfish_not_run", "not_applicable")


class TestTheRecordIsChecked:
    def test_the_model_refuses_a_disrupted_component_with_no_lesion_and_a_remnant_with_a_gene(self):
        (good,) = build([gene("g1", 500, 3200)], hits=[pfam_hit("PF11917.14", 1200, 2800)], coverage={"g1": 1.0})
        data = good.model_dump()
        with pytest.raises(ValueError, match="lists the called lesion"):
            StarshipComponent.model_validate({**data, "state": "disrupted", "lesions": []})
        with pytest.raises(ValueError, match="a remnant has no gene"):
            StarshipComponent.model_validate({**data, "state": "remnant"})
        with pytest.raises(ValueError, match="only the YR family"):
            StarshipComponent.model_validate({**data, "family": "fre"})

    def test_the_tsv_has_one_row_a_component_in_the_stated_formats(self, tmp_path):
        components = build([TWO_EXONS], loci=[starfish_locus("tyr", "sf_tyr1", 110, 880)], hits=[pfam_hit("PF11917.14", 120, 880)], captains=[captain("g1")], coverage={"g1": 0.9},
                           lesions=[lesion(480, 482, "internal_stop", "LC027")])
        path = write_components_tsv(tmp_path / "evidence" / "starship_components.tsv", components)
        with open(path, encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle, delimiter="\t"))
        assert list(rows[0]) == list(COMPONENT_COLUMNS) and len(rows) == 1
        row = rows[0]
        assert (row["component_id"], row["family"], row["strand"], row["locus_tag"], row["state"], row["captain_call"], row["captain_family"]) == ("SC001", "tyr", "+", "g1", "disrupted", "called", "prometheusFam")
        assert row["lesions"] == "LC027:internal_stop:480-482:intron 401-550" and row["lesions_assessed"] == "true"
        assert row["profiles"].startswith("starfish:prometheusFam:140:1e-50|pfam:PF11917.14:120:") and "LC027" in row["state_reasons"]

    def test_the_cell_formats_are_pure(self):
        assert profiles_cell([{"source": "pfam", "name": "DUF3435", "accession": "PF11917.14", "bitscore": 186.5, "evalue": 5.68e-56}]) == "pfam:PF11917.14:186.5:5.68e-56"
        assert lesions_cell([{"call": None, "signal": "frameshift", "start": 5, "end": 6, "where": "cds"}]) == "none:frameshift:5-6:cds"


# ---- finish_step makes the components and records them


class TestFinishStepRecordsTheComponents:
    @pytest.fixture
    def step(self, tmp_path, monkeypatch):
        from test_starfish_step0 import StarfishStep0, loci_of

        monkeypatch.setattr(
            "funsuite_bgc_np.gene_prediction.starship_components.default_scorer", lambda families, with_starfish: FakeScorer({"SSB000001.1_g00010": 1.0, "SSB000001.1_g00020": 0.4}, "DUF3723")
        )
        return StarfishStep0(tmp_path, monkeypatch, found=loci_of)

    def test_every_family_locus_of_the_run_is_a_component_with_its_gene_or_none(self, step):
        report = step.report_model()
        by_family = {c.family: c for c in report.starship_components}
        assert [c.component_id for c in report.starship_components] == [f"SC{n:03d}" for n in range(1, len(report.starship_components) + 1)]
        yr = by_family["tyr"]
        assert (yr.locus_tag, yr.state, yr.captain_call, yr.captain_family, yr.domain_coverage) == ("SSB000001.1_g00010", "intact", "called", "prometheusFam", 1.0)
        duf = by_family["duf3723"]
        assert (duf.locus_tag, duf.state, duf.domain_coverage) == ("SSB000001.1_g00020", "truncated", 0.4)  # the stand-in scorer says 40% of the profile
        assert [p.source for p in duf.profiles] == ["starfish"] and duf.profiles[0].name == "DUF3723"
        # the NLR locus lies on the strand opposite to the second gene: no kept model overlaps it there, so it is a remnant
        nlr = by_family["nlr"]
        assert (nlr.state, nlr.locus_tag, nlr.gene_start) == ("remnant", None, None)
        assert report.starfish is not None and report.starfish.families["nlr"] == 1  # starfish found it, the step never made a gene of it

    def test_the_table_is_written_recorded_and_carried_by_the_summary(self, step):
        from funsuite_bgc_np.gene_prediction.report import gene_prediction_summary

        report = step.report_model()
        table = step.directory / "evidence" / "starship_components.tsv"
        assert table.is_file() and report.metadata["outputs"]["starship_components"]["file"] == "evidence/starship_components.tsv"
        with open(table, encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle, delimiter="\t"))
        assert [row["component_id"] for row in rows] == [c.component_id for c in report.starship_components]
        summary = gene_prediction_summary(report)
        assert summary.starship_components == report.starship_components and summary.starship_components_error is None

    def test_a_step_with_neither_starfish_nor_the_scan_writes_no_table_and_records_none(self, tmp_path):
        from funsuite_bgc_np.consolidation.models import GenePredictionReport
        from test_bgc_mining_from_gene_prediction import Step0

        plain = Step0(tmp_path / "plain")
        assert GenePredictionReport.model_validate_json(plain.report.read_text(encoding="utf-8")).starship_components is None
        assert not (plain.directory / "evidence" / "starship_components.tsv").exists()

    def test_components_that_cannot_be_measured_are_not_recorded_with_their_reason(self, tmp_path, monkeypatch):
        from test_starfish_step0 import StarfishStep0, loci_of

        def broken(families, with_starfish):
            raise ValueError("format not recognized by HMMER")

        monkeypatch.setattr("funsuite_bgc_np.gene_prediction.starship_components.default_scorer", broken)
        step = StarfishStep0(tmp_path, monkeypatch, found=loci_of)
        report = step.report_model()
        assert report.starship_components is None
        assert report.metadata["starship_components"]["state"] == "failed" and "format not recognized by HMMER" in report.metadata["starship_components"]["reason"]
        assert not (step.directory / "evidence" / "starship_components.tsv").exists()
        from funsuite_bgc_np.gene_prediction.report import gene_prediction_summary

        assert gene_prediction_summary(report).starship_components_error.startswith("the Starship components could not be built")


class TestAnOlderReportLoadsUnchanged:
    def test_a_step_0_report_written_before_t628_loads_and_records_no_components(self):
        import json

        from funsuite_bgc_np.consolidation.models import GenePredictionReport
        from funsuite_bgc_np.gene_prediction.report import gene_prediction_summary

        golden = json.loads((Path(__file__).resolve().parents[1] / "web" / "src" / "tests" / "genePrediction.report.json").read_text(encoding="utf-8"))
        older = {key: value for key, value in golden["complete"].items() if key != "starship_components"}  # the golden holds each report under its own key
        report = GenePredictionReport.model_validate(older)
        assert report.starship_components is None  # "not recorded", never []
        summary = gene_prediction_summary(report)
        assert summary.starship_components is None and summary.starship_components_error is None
