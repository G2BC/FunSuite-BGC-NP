"""T693 (board decision 79): the curated fungal self-resistance target panel and its use by the ``self_resistance`` annotator.

``docs/bgc_annotate.md`` §33.8. The panel INTERPRETS a ``self_resistance_candidate`` (T692) and never detects, strengthens or creates one. Fast and small (AGENTS.md's rule): the
synthetic twenty-marker BUSCO dataset and the handful of 90-residue proteins of ``test_annotation_self_resistance``, a stand-in of ``interproscan_ingest`` that hands over
``domain`` rows, no network. The DOIs and PubMed ids are checked for SHAPE here; whether they resolve and whether each reference supports its case is the maintainer script's
check (``build_self_resistance_targets.py``), whose RECORD these tests read (the record carries the sha256 of the panel it checked, so an edit of the panel fails here until the
script is run again) and whose LOGIC they run against stubbed service answers.
"""

from __future__ import annotations

import copy
import dataclasses
import json
import re
import sys
import urllib.error
from pathlib import Path
from typing import Any

import pytest
import yaml

import self_resistance_testkit as kit
from test_annotation_runner import _run
from test_annotation_self_resistance import GENES, FakeTaxonomy, _gene_view, _matched_candidates, _roles, _rows, _tool_run, _tree

from funsuite_bgc_np import busco_lineages as busco
from funsuite_bgc_np import step_reports
from funsuite_bgc_np.annotation_contract import vocabulary
from funsuite_bgc_np.bgc_annotate import ANNOTATORS, Annotator, AnnotatorDescription
from funsuite_bgc_np.bgc_annotate import self_resistance as sr
from funsuite_bgc_np.bgc_annotate import self_resistance_panel as sp
from funsuite_bgc_np.resources.resistance import build_self_resistance_targets as builder

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_annotation_virulence_families import domain  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
RESOURCE_DIR = REPO_ROOT / "src" / "funsuite_bgc_np" / "resources" / "resistance"
PACK = REPO_ROOT / "tests" / "fixtures" / "snapshots"  # snapshots kept with the tests
SPEC = (REPO_ROOT / "docs" / "bgc_annotate.md").read_text(encoding="utf-8")
DICTIONARY = (REPO_ROOT / "docs" / "data_dictionary.md").read_text(encoding="utf-8")

# the synthetic genome of test_annotation_self_resistance: TST_0001 = marker 0 (a candidate: a further copy outside), TST_0002 = marker 1 (a co-location), TST_0003 = no marker
CANDIDATE_PROTEIN, COLOCATION_PROTEIN, UNRELATED_PROTEIN = GENES[0][3], GENES[1][3], GENES[2][3]


@pytest.fixture(scope="session")
def dataset_root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("busco_synthetic_t693")
    kit.write_dataset(root, kit.DATASET, kit.CLASS_TAXID)
    kit.write_dataset(root, kit.FALLBACK, kit.PHYLUM_TAXID)
    return root


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch, dataset_root: Path) -> FakeTaxonomy:
    monkeypatch.setenv("FUNSUITE_BUSCO_LINEAGES_DIR", str(dataset_root))
    taxonomy = FakeTaxonomy()
    monkeypatch.setattr(sr.Taxonomy, "open_installed", classmethod(lambda cls: taxonomy))
    return taxonomy


@pytest.fixture
def registry():
    saved = dict(ANNOTATORS)
    ANNOTATORS.clear()
    yield ANNOTATORS
    ANNOTATORS.clear()
    ANNOTATORS.update(saved)


class StandInInterproscan(Annotator):
    """A stand-in of ``interproscan_ingest`` (its id, in tests only): the ``domain`` rows of ``by_translation`` for each protein."""

    name = "interproscan_ingest"
    tool = "standin"
    by_translation: dict[str, list[dict[str, Any]]] = {}

    def describe(self, context):
        return AnnotatorDescription(tool_version="1.0", version_source="pinned", parameters={"rows": json.dumps(self.by_translation, sort_keys=True)})

    def annotate(self, proteins, workdir, context):
        return {p.seq_key: [copy.deepcopy(r) for r in self.by_translation.get(p.translation, [])] for p in proteins}


def cyp51() -> list[dict[str, Any]]:
    return [domain("PTHR24304", 5, 80, member="PANTHER", interpro="IPR050529"), domain("PF00067", 5, 80, interpro="IPR001128")]


def metap2() -> list[dict[str, Any]]:
    return [domain("PTHR45777", 5, 80, member="PANTHER", interpro="IPR002468")]


def impdh() -> list[dict[str, Any]]:
    return [domain("PTHR11911", 5, 80, member="PANTHER", interpro="IPR005990")]


DOMAINS = {CANDIDATE_PROTEIN: cyp51(), COLOCATION_PROTEIN: metap2(), UNRELATED_PROTEIN: impdh()}


def panel_run(sample: Path, registry, domains: dict[str, list[dict[str, Any]]] | None = None, *, with_ips: bool = True):
    annotators: list[Annotator] = []
    if with_ips:
        annotators.append(type("StandInIps", (StandInInterproscan,), {"by_translation": DOMAINS if domains is None else domains})())
    annotators.append(sr.SelfResistance())
    for annotator in annotators:
        registry[annotator.name] = type(annotator)
    return _run(sample, annotators)


def qualifiers(sample: Path, locus_tag: str = "TST_0001") -> dict[str, Any]:
    (row,) = [r for r in _rows(sample) if r["locus_tag"] == locus_tag]
    return json.loads(row["qualifiers"])


def words_of(text: str) -> str:
    return re.sub(r"[^0-9a-z]+", "", text.casefold())


# --------------------------------------------------------------------------- the curated panel


class TestThePanel:
    def test_every_case_has_a_doi_a_pubmed_id_an_evidence_type_and_no_family_is_without_a_case(self):
        panel = sp.load_panel()
        assert panel.curation_status == "reviewed" and panel.version == "1.1.0" and len(panel.families) == 12
        assert sum(len(f.cases) for f in panel.families) == 15
        # the chlorflavonin case, read for the review: the cluster was found by a self-resistance-gene-directed strategy and the copy was not tested
        als = next(f for f in panel.families if f.id == "ALS")
        chlorflavonin = next(c for c in als.cases if c.compound == "chlorflavonin")
        assert (chlorflavonin.evidence_type, chlorflavonin.species, chlorflavonin.gene) == ("inferred_from_cluster_content", "Aspergillus candidus", "cfoL")
        assert {r.pmid for r in chlorflavonin.references} == {"36704842", "29108416"}
        # harzianic acid is a caveat of the same family and no case: the clustered copy the paper tested is inhibited by the compound
        (caveat,) = als.caveats
        assert "not by an insensitive copy" in caveat.text and [r.pmid for r in caveat.references] == ["34132537"]
        assert "harzianic acid" not in {c.compound for f in panel.families for c in f.cases}
        for family in panel.families:
            assert family.cases and family.interpro and all(sp.INTERPRO_PATTERN.match(a) for a in family.interpro)
            for case in family.cases:
                assert case.evidence_type in sp.EVIDENCE_TYPES and case.species and case.compound and case.references
                for reference in case.references:
                    assert sp.DOI_PATTERN.match(reference.doi) and sp.PMID_PATTERN.match(reference.pmid), (family.id, reference.doi)
                    assert reference.supports
                    assert reference.text_source in sp.TEXT_SOURCES and len(reference.must_mention) >= 2
        assert len({f.family for f in panel.families}) == 12
        # nothing is asserted about a count the review does not support: the types are recorded per case
        kinds = {case.evidence_type for family in panel.families for case in family.cases}
        assert kinds == {"experimental_self_resistance", "inferred_from_cluster_content"}  # target_only is allowed and no case of this version has it

    def test_the_families_are_the_documented_pairs_and_the_absences_are_listed_not_padded(self):
        panel = sp.load_panel()
        by_id = {f.id: f for f in panel.families}
        assert set(by_id) == {"IMPDH", "DHAD", "FKS1", "PROTEASOME_BETA", "CYP51", "RPL10", "ALS", "METAP2", "F1_ATPASE_BETA", "HMGCR", "LYSRS", "CYCLOPHILIN"}
        assert by_id["CYP51"].family == "CYP51/ERG11"
        compounds = {c.compound for f in panel.families for c in f.cases}
        assert {"mycophenolic acid", "aspterric acid", "fellutamide B", "restricticin", "lanomycin", "ligustrone A", "fumagillin", "lovastatin", "cladosporin"} <= compounds
        # the three targets the general literature lists and no fungal cluster documents are NOT here, and the panel says why
        listed = {entry["target"] for entry in panel.not_in_panel}
        assert {"beta-tubulin", "acetyl-CoA carboxylase", "prolyl-tRNA synthetase"} <= listed
        assert not any("tubulin" in f.family.lower() or "carboxylase" in f.family.lower() for f in panel.families)
        beta_tubulin = next(entry for entry in panel.not_in_panel if entry["target"] == "beta-tubulin")
        assert "no duplication and no cluster" in beta_tubulin["reason"] and "gets no target family" in beta_tubulin["reason"]

    def test_a_case_without_a_reference_or_with_a_bad_doi_or_pubmed_id_is_refused(self):
        raw = yaml.safe_load(sp.table_text())
        for edit, message in (
            (lambda r: r["families"][0]["cases"][0].update(references=[]), "no case without a reference"),
            (lambda r: r["families"][0]["cases"][0]["references"][0].update(pmid="not-a-pmid"), "PubMed id"),
            (lambda r: r["families"][0]["cases"][0]["references"][0].update(doi="10.1/x"), "DOI"),
            (lambda r: r["families"][0]["cases"][0].update(evidence_type="proven"), "evidence_type"),
            (lambda r: r["families"][0].update(cases=[]), "no family without a documented case"),
            (lambda r: r["families"][0]["cases"][0]["references"][0]["check"].update(must_mention=["one"]), "at least two terms"),
            (lambda r: r["families"][0]["cases"][0]["references"][0].pop("check"), "reference keys"),
            (lambda r: r["families"][0].update(interpro=[]), "InterPro accessions"),
            (lambda r: r["families"][1].update(id=r["families"][0]["id"]), "listed twice"),
            (lambda r: r.update(curation_status="signed"), "curation_status"),
        ):
            broken = copy.deepcopy(raw)
            edit(broken)
            with pytest.raises(sp.PanelError, match=message):
                sp.parse_panel(broken)

    def test_the_cyp51_cases_are_referenced_from_the_p450_housekeeping_table_not_copied(self):
        panel = sp.load_panel()
        family = next(f for f in panel.families if f.id == "CYP51")
        housekeeping = yaml.safe_load(sp.housekeeping_text())
        held = {e["accession"]: e for e in housekeeping["classes"]["CYP51"]["references"] if e["role"] == "bgc_self_resistance"}
        assert {c.housekeeping_accession for c in family.cases} == set(held) == {"A0A0L1JEW4", "P0DXU9", "P0DXV0"}
        for case in family.cases:
            entry = held[case.housekeeping_accession]
            assert case.species == entry["organism"] and case.gene == entry["genes"]  # read from the table at load time
            assert set(entry["pubmed"]) <= {r.pmid for r in case.references}
        # the panel's own text names no organism and no gene for them
        raw = yaml.safe_load(sp.table_text())
        cyp = next(item for item in raw["families"] if item["id"] == "CYP51")
        assert all("species" not in c and "gene" not in c for c in cyp["cases"]) and cyp["housekeeping"] == {"class": "CYP51", "role": "bgc_self_resistance"}
        assert family.ec == ("1.14.14.154",) == (housekeeping["classes"]["CYP51"]["ec"],)

    def test_a_housekeeping_link_that_does_not_hold_is_refused(self):
        raw = yaml.safe_load(sp.table_text())
        housekeeping = yaml.safe_load(sp.housekeeping_text())
        wrong_role = copy.deepcopy(housekeeping)
        next(e for e in wrong_role["classes"]["CYP51"]["references"] if e["accession"] == "P0DXV0")["role"] = "ergosterol"
        no_entry = copy.deepcopy(housekeeping)
        no_entry["classes"]["CYP51"]["references"] = [e for e in no_entry["classes"]["CYP51"]["references"] if e["accession"] != "P0DXV0"]
        other_paper = copy.deepcopy(housekeeping)
        next(e for e in other_paper["classes"]["CYP51"]["references"] if e["accession"] == "P0DXV0")["pubmed"] = ["1"]
        for table, message in ((wrong_role, "has role 'ergosterol'"), (no_entry, "holds no CYP51 entry P0DXV0"), (other_paper, "cites PubMed")):
            with pytest.raises(sp.PanelError, match=message):
                sp.parse_panel(copy.deepcopy(raw), housekeeping=table)
        named = copy.deepcopy(raw)
        next(i for i in named["families"] if i["id"] == "CYP51")["cases"][0]["species"] = "Aspergillus nomiae"
        with pytest.raises(sp.PanelError, match="names neither"):
            sp.parse_panel(named)

    def test_the_panel_agrees_with_the_packs_bibliography_where_it_lists_the_same_doi(self):
        import csv

        with (PACK / "resistance_bibliography.tsv").open(encoding="utf-8", newline="") as handle:
            pack = {row["doi"].lower(): row for row in csv.DictReader(handle, delimiter="\t")}
        shared = [r for r in sp.load_panel().all_references() if r.doi.lower() in pack]
        assert len(shared) >= 13
        for reference in shared:
            row = pack[reference.doi.lower()]
            assert words_of(row["resolved_title"]) == words_of(reference.title) and int(row["year"]) == reference.year, reference.doi


class TestTheCheckRecord:
    """The maintainer script wrote ``self_resistance_targets.verification.json`` after checking the panel against Crossref, PubMed, PubMed Central, InterPro, ENZYME and UniProt."""

    def test_the_record_is_of_this_panel_and_every_reference_of_it_checked_out(self):
        record = sp.load_verification()
        panel = sp.load_panel()
        assert record["panel_sha256"] == sp.table_sha256() == panel.sha256, "the panel was edited after the check: run build_self_resistance_targets.py --write again"
        assert record["panel_version"] == panel.version
        references = record["references"]
        assert set(references) == {r.doi for r in panel.all_references()}
        for reference in panel.all_references():
            checked = references[reference.doi]
            assert checked["pmid"] == reference.pmid and checked["pubmed"]["doi"].lower() == reference.doi.lower()
            assert words_of(checked["crossref"]["title"]) == words_of(reference.title) == words_of(checked["pubmed"]["title"])
            assert checked["crossref"]["year"] == reference.year and abs(checked["pubmed"]["year"] - reference.year) <= 1
            assert set(checked["terms"]) == set(reference.must_mention) and all(checked["terms"].values()), (reference.doi, checked["terms"])
            assert checked["text_source"] == reference.text_source and checked["text_characters"] > 500
            assert checked["searched"].startswith("PubMed title" if reference.text_source == "abstract" else "PubMed Central PMC")
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", record["checked_on"])

    def test_every_accession_and_ec_number_of_the_panel_was_checked_and_the_housekeeping_cases_were_read_in_uniprot(self):
        record, panel = sp.load_verification(), sp.load_panel()
        for family in panel.families:
            for accession in family.interpro:
                assert record["interpro"][accession]["name"] and record["interpro"][accession]["type"], accession
            for accession in family.pfam:
                assert record["interpro"][accession]["integrated"] in family.interpro, accession
            for ec in family.ec:
                assert record["ec"][ec]["status"] == "active" and record["ec"][ec]["accepted_name"], ec
            for case in family.cases:
                if case.housekeeping_accession:
                    checked = record["uniprot"][case.housekeeping_accession]
                    assert checked["function_says_self_resistant"] is True
                    if case.evidence_type == "experimental_self_resistance":
                        assert "ECO:0000269" in checked["evidence_codes"]

    def test_the_family_entries_are_family_type_in_interpro_so_a_match_says_belongs_to_the_family(self):
        record = sp.load_verification()
        domains = {accession for family in sp.load_panel().families for accession in family.interpro if record["interpro"][accession]["type"] != "family"}
        assert domains == {"IPR003440", "IPR026899"}  # the two FKS1 entries: glucan-synthase domains that only this family carries (GT48)


def _stub(answers: dict[str, Any]):
    """A fetch that answers from ``answers`` by URL prefix; a value that is an Exception is raised."""

    def fetch(url: str) -> bytes:
        for prefix, value in answers.items():
            if url.startswith(prefix):
                if isinstance(value, Exception):
                    raise value
                return value if isinstance(value, bytes) else json.dumps(value).encode()
        raise AssertionError(f"unexpected request {url}")

    return fetch


def _reference_answers(reference: sp.Reference, *, abstract: str, title: str | None = None, pubmed_doi: str | None = None, year: int | None = None) -> dict[str, Any]:
    title = title or reference.title
    return {
        "https://api.crossref.org/works/": {"message": {"title": [title], "issued": {"date-parts": [[year or reference.year]]}}},
        "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi": {
            "result": {reference.pmid: {"title": title, "pubdate": f"{reference.year} Jan", "source": "J", "articleids": [{"idtype": "doi", "value": pubmed_doi or reference.doi}, {"idtype": "pmc", "value": "PMC1"}]}}
        },
        "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pubmed": f"<PubmedArticleSet><PubmedArticle><MedlineCitation><Article><ArticleTitle>{title}</ArticleTitle><Abstract><AbstractText>{abstract}</AbstractText></Abstract></Article></MedlineCitation></PubmedArticle></PubmedArticleSet>".encode(),
        "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc": f"<pmc-articleset><article><front>front</front><body>{abstract}</body></article></pmc-articleset>".encode(),
    }


class TestTheScriptRefusesAnUnsupportedEntry:
    """The logic of ``build_self_resistance_targets.py`` against stubbed service answers (no network)."""

    @staticmethod
    def reference(source: str = "abstract") -> sp.Reference:
        return dataclasses.replace(next(r for r in sp.load_panel().all_references() if r.doi == "10.1186/1471-2180-11-202"), text_source=source)

    def test_a_reference_whose_text_has_every_term_passes(self):
        reference = self.reference()
        record, problems = builder.check_reference(reference, _stub(_reference_answers(reference, abstract=" ".join(reference.must_mention))), {})
        assert problems == [] and all(record["terms"].values()) and record["searched"] == "PubMed title and abstract"

    def test_a_reference_whose_text_lacks_a_term_is_refused_naming_the_term(self):
        reference = self.reference()
        record, problems = builder.check_reference(reference, _stub(_reference_answers(reference, abstract="mycophenolic acid and mpaF only")), {})
        assert len(problems) == 1 and "lacks" in problems[0] and "does not support its case" in problems[0] and "heterologous expression" in problems[0]
        assert record["terms"]["mpaF"] is True and record["terms"]["heterologous expression"] is False

    def test_a_doi_that_does_not_resolve_or_a_pubmed_id_of_another_paper_is_refused(self):
        reference = self.reference()
        not_found = urllib.error.HTTPError("u", 404, "nf", None, None)  # type: ignore[arg-type]
        _, problems = builder.check_reference(reference, _stub({"https://api.crossref.org/works/": not_found}), {})
        assert problems == [f"{reference.doi} (PubMed {reference.pmid}): the DOI does not resolve (Crossref HTTP 404)"]
        _, problems = builder.check_reference(reference, _stub(_reference_answers(reference, abstract=" ".join(reference.must_mention), pubmed_doi="10.1000/other")), {})
        assert any("PubMed says the DOI of this id is '10.1000/other'" in p for p in problems)
        _, problems = builder.check_reference(reference, _stub(_reference_answers(reference, abstract=" ".join(reference.must_mention), title="Another paper")), {})
        assert any("Crossref title differs" in p for p in problems) and any("PubMed title differs" in p for p in problems)
        _, problems = builder.check_reference(reference, _stub(_reference_answers(reference, abstract=" ".join(reference.must_mention), year=1999)), {})
        assert any("Crossref year is 1999" in p for p in problems)

    def test_a_full_text_reference_is_read_in_pubmed_central_and_one_without_a_text_fails(self):
        reference = next(r for r in sp.load_panel().all_references() if r.text_source == "full_text")
        answers = _reference_answers(reference, abstract=" ".join(reference.must_mention))
        record, problems = builder.check_reference(reference, _stub(answers), {})
        assert problems == [] and record["searched"] == "PubMed Central PMC1 (abstract and body)"
        no_pmc = copy.deepcopy(answers)
        no_pmc["https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"]["result"][reference.pmid]["articleids"] = [{"idtype": "doi", "value": reference.doi}]
        _, problems = builder.check_reference(reference, _stub(no_pmc), {})
        assert any("cannot be read" in p for p in problems)

    def test_the_term_search_ignores_case_dashes_and_spaces(self):
        assert builder.missing_terms("The  MPA‑cluster of Penicillium\nbrevicompactum", ["mpa-cluster", "penicillium brevicompactum"]) == []
        assert builder.missing_terms("nothing", ["x1", "y2"]) == ["x1", "y2"]


# --------------------------------------------------------------------------- matching a protein to a family


class TestMatching:
    def test_a_domain_row_of_a_listed_interpro_family_or_a_listed_pfam_assigns_the_family(self):
        panel = sp.load_panel()
        index = sp.PanelIndex.of(panel)
        rows = {"interproscan_ingest": {"k": cyp51() + [domain("PF14288", 1, 90, interpro="IPR026899")], "u": [domain("PF00067", 5, 80, interpro="IPR001128")], "pfam_only": [domain("PF02364", 1, 90)]}}
        assert [m.family.id for m in sp.protein_matches(index, rows, "k")] == ["FKS1", "CYP51"]  # the panel's order
        assert sp.protein_matches(index, rows, "u") == []  # the P450 domain alone is no CYP51: the family entry is what the panel lists
        (match,) = sp.protein_matches(index, rows, "pfam_only")
        assert match.family.id == "FKS1" and match.basis[0].kind == "pfam"
        assert sp.protein_matches(index, rows, "absent") == [] and sp.protein_matches(index, {}, "k") == []

    def test_a_row_of_another_feature_type_or_a_pfam_accession_on_a_non_pfam_member_is_not_read(self):
        index = sp.PanelIndex.of(sp.load_panel())
        row = domain("PF14288", 1, 90, member="PANTHER")  # the accession is only a Pfam's
        other = {**domain("PTHR24304", 1, 90, member="PANTHER", interpro="IPR050529"), "feature_type": "go_term"}
        assert sp.protein_matches(index, {"interproscan_ingest": {"k": [row, other]}}, "k") == []

    def test_the_words_are_a_configuration_documented_elsewhere_and_never_a_mode_of_action(self):
        for family in sp.load_panel().families:
            words = sp.documented_words(family)
            assert words.startswith("A configuration documented elsewhere") and "does not say that the product of this cluster acts on" in words
            for forbidden in ("mode of action", "target of this cluster", "resistance gene of this cluster", "confers resistance to this cluster"):
                assert forbidden not in words
        assert "R3" in sp.PANEL_CLAIM and "not computable" in sp.PANEL_CLAIM and "does not raise the candidate's level" in sp.PANEL_CLAIM


# --------------------------------------------------------------------------- the annotator


class TestTheAnnotator:
    def test_a_candidate_whose_protein_matches_cyp51_gains_the_family_and_its_references_at_the_same_e3_level(self, tmp_path: Path, world, registry):
        plain = _tree(tmp_path / "plain")
        _run(plain, [sr.SelfResistance()])
        (before,) = [r for r in _rows(plain) if r["feature_type"] == "self_resistance_candidate"]
        sample = _tree(tmp_path / "panel")
        panel_run(sample, registry)
        (after,) = [r for r in _rows(sample) if r["feature_type"] == "self_resistance_candidate"]
        # the level, the evidence class, the score and every field of the row are what they were: the panel adds qualifiers and nothing else
        for field in ("level_hint", "evidence_class", "feature_id", "score", "q_start", "q_end", "method", "tool", "locus_tag", "evalue"):
            assert after[field] == before[field], field
        assert after["level_hint"] == "E3"
        old, new = json.loads(before["qualifiers"]), json.loads(after["qualifiers"])
        assert {k: v for k, v in new.items() if k not in new_panel_keys(new)} == {k: v for k, v in old.items() if k not in new_panel_keys(old)}
        assert new["target_panel_status"] == "matched" and new["target_family"] == "CYP51/ERG11" and new["target_family_id"] == "CYP51" and new["target_family_matches"] == 1
        assert new["documented_compounds"] == ["restricticin", "lanomycin"] and new["evidence_type"] == "experimental_self_resistance"
        assert new["evidence_types"] == ["experimental_self_resistance", "inferred_from_cluster_content"]
        assert {r["doi"] for r in new["references"]} == {"10.1021/jacs.1c01516", "10.1021/acs.jafc.4c04244"} and {r["pmid"] for r in new["references"]} == {"33857369", "39105744"}
        assert any("Pyrenophora dematioidea" in s for s in new["documented_species"]) and any("Aspergillus nomiae" in s for s in new["documented_species"])
        cases = {(c["compound"], c["evidence_type"]) for c in new["documented_cases"]}
        assert cases == {("restricticin", "experimental_self_resistance"), ("lanomycin", "experimental_self_resistance"), ("restricticin", "inferred_from_cluster_content")}
        assert [b["accession"] for b in new["match_basis"]] == ["IPR050529"] and new["match_basis"][0]["kind"] == "interpro_family" and new["match_basis"][0]["signatures"] == ["PTHR24304"]
        assert new["documented_words"].startswith("A configuration documented elsewhere") and new["target_panel_claim"] == sp.PANEL_CLAIM
        assert new["target_panel_version"] == "1.1.0" and new["target_panel_sha256"] == sp.table_sha256()

    def test_a_panel_match_without_a_second_allele_produces_nothing(self, tmp_path: Path, world, registry):
        sample = _tree(tmp_path)
        panel_run(sample, registry)
        rows = {r["locus_tag"]: r for r in _rows(sample)}
        # TST_0002 matches MetAP2 and is a conserved single-copy gene inside the BGC with no second allele: a co-location, with no panel qualifier at all
        assert rows["TST_0002"]["feature_type"] == "bgc_colocation" and rows["TST_0002"]["level_hint"] == "E4"
        assert not [key for key in json.loads(rows["TST_0002"]["qualifiers"]) if key.startswith(("target_", "documented_"))]
        # TST_0003 matches IMPDH and is no BUSCO marker: no row for it, so no candidate is made from a panel match
        assert "TST_0003" not in rows and set(rows) == {"TST_0001", "TST_0002"}
        # remove the second allele of marker 0: the former candidate becomes a co-location and loses its panel qualifiers with the candidacy
        genes = tuple(g for g in GENES if g[0] != "TST_0005")
        lone = _tree(tmp_path / "lone", genes=genes)
        panel_run(lone, registry)
        row = next(r for r in _rows(lone) if r["locus_tag"] == "TST_0001")
        assert row["feature_type"] == "bgc_colocation" and not [k for k in json.loads(row["qualifiers"]) if k.startswith(("target_", "documented_"))]
        assert not [r for r in _rows(lone) if r["feature_type"] == "self_resistance_candidate"]

    def test_the_panel_changes_no_role_level_flag_or_conflict_of_any_gene(self, tmp_path: Path, world, registry, monkeypatch: pytest.MonkeyPatch):
        """The InterProScan stand-in's own rows inform the genes (a P450 class), so the comparison keeps them: the same run with the annotator's rows left out (it still ran), and with the
        panel's qualifiers left off the candidate rows, gives every gene the role, level, class, integrity, flags, conflicts and summary it has with them."""
        sample_a = _tree(tmp_path / "a")
        with_panel = panel_run(sample_a, registry)
        assert qualifiers(sample_a)["target_panel_status"] == "matched"
        ips = type("StandInIps", (StandInInterproscan,), {"by_translation": DOMAINS})()
        silent = type("Silent", (sr.SelfResistance,), {"_rows": lambda self, raw_dir, proteins, context, state: {p.seq_key: [] for p in proteins}})()
        registry[ips.name], registry[silent.name] = type(ips), type(silent)
        alone = _run(_tree(tmp_path / "b"), [ips, silent])
        monkeypatch.setattr(sp, "row_qualifiers", lambda *a, **k: {})
        sample_c = _tree(tmp_path / "c")
        bare = panel_run(sample_c, registry)
        assert "target_family" not in qualifiers(sample_c)
        # T826: a matched panel gives the role resistance_immunity (policy P6 candidate_role) and its sentence; with the panel's qualifiers left off the gene is what it is without the rows
        drop = ("role", "summary")
        assert _gene_view(with_panel, drop=drop) == _gene_view(alone, drop=drop) == _gene_view(bare, drop=drop)
        assert _gene_view(alone) == _gene_view(bare)
        assert _matched_candidates(with_panel) == {"TST_0001"} and _roles(with_panel)["TST_0001"] == "resistance_immunity" and _roles(alone)["TST_0001"] == "tailoring"
        assert [g for g in _gene_view(with_panel) if g["locus_tag"] == "TST_0001"][0]["protein_class"] == "cytochrome_p450"  # the class is the P450 domain's, not the panel's
        from funsuite_bgc_np.bgc_annotate import reconcile as rc

        assert "self_resistance_candidate" in rc.load_resources().policies["never_informs_level"]["feature_types"]

    def test_a_candidate_whose_protein_is_in_no_listed_family_says_no_match_and_one_run_without_interproscan_says_not_read(self, tmp_path: Path, world, registry):
        sample = _tree(tmp_path / "none")
        panel_run(sample, registry, {CANDIDATE_PROTEIN: [domain("PF00067", 5, 80, interpro="IPR001128")]})  # a P450 domain: no listed CYP51 family
        q = qualifiers(sample)
        assert q["target_panel_status"] == "no_match" and q["target_family_matches"] == 0 and "target_family" not in q
        sample = _tree(tmp_path / "unread")
        report = panel_run(sample, registry, with_ips=False)
        q = qualifiers(sample)
        assert q["target_panel_status"] == "not_read" and "did not finish" in q["target_panel_reason"] and "not a finding of no match" in q["target_panel_reason"]
        assert "target_family" not in q and _tool_run(report).status == "done"
        summary = report.metadata["annotator_summaries"]["self_resistance"]["target_panel"]
        assert summary["status"] == "not_read" and summary["candidates"] == 1 and summary["candidates_with_a_family"] == 0 and "not a finding of no match" in summary["reason"]

    def test_the_summary_counts_the_candidates_that_gained_a_family(self, tmp_path: Path, world, registry):
        sample = _tree(tmp_path)
        summary = panel_run(sample, registry).metadata["annotator_summaries"]["self_resistance"]["target_panel"]
        assert summary["status"] == "applied" and summary["version"] == "1.1.0" and summary["families"] == 12 and summary["curation_status"] == "reviewed"
        assert (summary["candidates"], summary["candidates_with_a_family"], summary["by_family"]) == (1, 1, {"CYP51/ERG11": 1}) and summary["claim"] == sp.PANEL_CLAIM

    def test_the_annotator_reads_interproscans_rows_optionally(self):
        assert sr.SelfResistance.reads_rows == ("interproscan_ingest",) and sr.SelfResistance.reads_runs == ()  # a list without InterProScan still runs
        assert sr.SelfResistance.required_tools == (busco.TOOL, "taxdump")  # no new tool: the panel is package data
        order = list(vocabulary().annotators)
        assert order.index("interproscan_ingest") < order.index("self_resistance")

    def test_a_step_0_input_and_a_sample_without_a_bgc_are_unchanged(self, tmp_path: Path, world, registry):
        sample = _tree(tmp_path / "step0", step_0=True)
        report = panel_run(sample, registry)
        assert report.metadata["annotator_summaries"]["self_resistance"]["status"] == "not_assessable"
        assert "target_panel" not in report.metadata["annotator_summaries"]["self_resistance"]


def new_panel_keys(qualifiers_: dict[str, Any]) -> set[str]:
    return {key for key in qualifiers_ if key.startswith(("target_", "documented_")) or key in {"evidence_type", "evidence_types", "references", "match_basis", "caveats"}}


class TestTheCache:
    def test_a_new_interproscan_run_or_a_new_panel_is_read_again_from_the_kept_hits_and_runs_no_search(self, tmp_path: Path, world, registry, monkeypatch: pytest.MonkeyPatch):
        sample = _tree(tmp_path)
        searched: list[int] = []
        real = sr.search_proteome
        monkeypatch.setattr(sr, "search_proteome", lambda *a, **k: searched.append(1) or real(*a, **k))
        first = panel_run(sample, registry)
        assert searched == [1] and first.metadata["cache"]["self_resistance"]["chunks_run"] == 1
        assert qualifiers(sample)["target_family"] == "CYP51/ERG11"
        # the same inputs: served from the cache, nothing re-read
        again = panel_run(sample, registry)
        assert searched == [1] and again.metadata["cache"]["self_resistance"]["chunks_reused"] == 1 and again.metadata["cache"]["self_resistance"]["chunks_reread"] == 0
        # another InterProScan answer for the candidate (a different family): the hits are re-read, nothing is searched
        report = panel_run(sample, registry, {CANDIDATE_PROTEIN: impdh(), COLOCATION_PROTEIN: metap2(), UNRELATED_PROTEIN: impdh()})
        assert searched == [1] and report.metadata["cache"]["self_resistance"]["chunks_reread"] == 1
        assert qualifiers(sample)["target_family"] == "IMPDH"
        # InterProScan left out: the panel is not read, again with no search
        report = panel_run(sample, registry, with_ips=False)
        assert searched == [1] and report.metadata["cache"]["self_resistance"]["chunks_reread"] == 1 and qualifiers(sample)["target_panel_status"] == "not_read"
        # a new panel (another sha256): re-read, no search
        panel = sp.load_panel()
        monkeypatch.setattr(sp, "load_panel", lambda: type(panel)(panel.version, panel.curation_status, "f" * 64, panel.families, panel.not_in_panel))
        report = panel_run(sample, registry)
        assert searched == [1] and report.metadata["cache"]["self_resistance"]["chunks_reread"] == 1 and qualifiers(sample)["target_panel_sha256"] == "f" * 64

    def test_an_unrelated_protein_s_rows_do_not_touch_the_reading_key(self, tmp_path: Path, world, registry):
        sample = _tree(tmp_path)
        panel_run(sample, registry)
        other = {**DOMAINS, CANDIDATE_PROTEIN: [*cyp51(), domain("PF00001", 5, 80)]}  # one more row, of no family of the panel: the matched rows are what they were
        report = panel_run(sample, registry, other)
        assert report.metadata["cache"]["self_resistance"]["chunks_reused"] == 1 and report.metadata["cache"]["self_resistance"]["chunks_reread"] == 0


# --------------------------------------------------------------------------- the rest of the system is unchanged, and the documentation says what was built


class TestScopeAndDocumentation:
    def test_the_p450_annotator_and_the_housekeeping_table_do_not_know_the_panel(self):
        p450 = (REPO_ROOT / "src/funsuite_bgc_np/bgc_annotate/p450.py").read_text(encoding="utf-8")
        assert "self_resistance_panel" not in p450 and "self_resistance_targets" not in p450
        assert "self_resistance_targets" not in sp.housekeeping_text()

    def test_no_module_of_the_package_imports_the_maintainer_script(self):
        importing = re.compile(r"^\s*(from|import)\s+[\w.]*build_self_resistance_targets", re.M)
        offenders = [p for p in (REPO_ROOT / "src").rglob("*.py") if importing.search(p.read_text(encoding="utf-8"))]
        assert offenders == []

    def test_the_spec_and_the_dictionary_describe_the_panel(self):
        section = SPEC[SPEC.index("### 33.8") :]
        for needle in (
            "self_resistance_targets.yaml",
            "experimental_self_resistance",
            "inferred_from_cluster_content",
            "target_only",
            "configuration documented elsewhere",
            "R3",
            "never creates a candidate",
            "build_self_resistance_targets.py",
            "predicted_target",
            "housekeeping.yaml",
            "reading key",
        ):
            assert needle in section, needle
        for qualifier in ("target_panel_status", "target_family", "documented_compounds", "documented_species", "evidence_type", "documented_cases", "target_matches", "target_panel_claim"):
            assert f"`{qualifier}`" in DICTIONARY, qualifier
        assert "not built" not in section[: section.index("### 33.9")]  # the panel is described as built

    def test_the_card_files_are_where_the_card_says(self):
        for name in ("self_resistance_targets.yaml", "build_self_resistance_targets.py", "self_resistance_targets.verification.json"):
            assert (RESOURCE_DIR / name).is_file(), name
        assert step_reports  # imported for the layout the stand-in tree uses
