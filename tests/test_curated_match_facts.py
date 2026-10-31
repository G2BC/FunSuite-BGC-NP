"""BGC Annotate: the curated facts behind a curated match (T601, board decision 68 D-C5; ``docs/bgc_annotate.md`` §31.9).

Tiny SYNTHETIC entries written the way the curated tables hold them (``tests/curated_match_testkit.py``; no installation, no tool, no network, each test far under a second): every
compound of a record is stored with its curated fields and none is a headline, the biosynthesis modules map their genes to the BGC through the match's pairs, the function of each
paired gene is stored as a fact about the REFERENCE gene, the sources carry their references, and what a record stores depends on its label (S1 and S2 all, S3 names and classes,
S4 nothing). A record written before the card loads unchanged.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from pydantic import ValidationError

import curated_match_testkit as kit
from funsuite_bgc_np.bgc_annotate import curated_match as cm
from funsuite_bgc_np.consolidation.models import CuratedMatch, CuratedMatchRecord
from funsuite_bgc_np.curated_bgc import CuratedCompound, MibigEntry

RULE = cm.MatchRule.from_defaults()
IK_A, IK_B = "AAAAAAAAAAAAAA-BBBBBBBBBB-N", "CCCCCCCCCCCCCC-DDDDDDDDDD-N"
DOI = "doi:10.1016/j.test.2005.05.046"


def _entry(accession: str = "BGC9000001", *, status: str = "active") -> MibigEntry:
    """A six-gene MIBiG entry with two compounds, a two-module NRPS (an A domain with two substrates and its evidence, a condensation, an epimerase), gene annotations with function
    evidence, a locus with evidence and references in several places."""
    base = kit.mibig_entry(accession, kit.SIX, status=status, compounds=("testoxin", "testoxin B"))
    data = base.to_dict()
    data["legacy_references"] = ["pubmed:111"]
    data["loci"] = [{"accession": "TEST0001.1", "start": 10, "end": 9000, "evidence": [{"method": "Knock-out studies", "references": [DOI]}]}]
    data["compounds"] = [
        {
            "name": "testoxin",
            "structure": "CCO",
            "formula": "C2H6O",
            "mass": 46.04,
            "database_ids": ["pubchem:1"],
            "classes": ["alkaloid"],
            "bioactivities": [{"name": {"activity": "cytotoxic"}, "observed": True, "references": ["pubmed:222"]}],
            "evidence": [{"method": "NMR", "references": ["pubmed:333"]}, {"method": "Mass spectrometry"}],
        },
        {"name": "testoxin B", "classes": ["alkaloid"], "evidence": [{"method": "X-ray"}]},
    ]
    data["biosynthesis"] = {
        "classes": [{"class": "NRPS", "subclass": "Type I"}],
        "modules": [
            {
                "name": "1",
                "type": "nrps-type1",
                "active": True,
                "genes": ["P1", "P9"],
                "a_domain": {
                    "gene": "P1",
                    "type": "adenylation",
                    "substrates": [{"name": "tryptophan", "structure": "N[C@@H](Cc1c[nH]c2ccccc12)C(=O)O", "proteinogenic": True}, {"name": "alanine", "proteinogenic": True}],
                    "evidence": [{"method": "Structure-based inference", "references": ["pubmed:20225828"]}, {"method": "ATP-PPi exchange assay"}],
                },
                "c_domain": {"gene": "P1", "type": "condensation", "subtype": "LCL"},
                "modification_domains": [{"gene": "P2", "type": "epimerase", "active": True}],
            }
        ],
        "paths": [{"steps": [], "products": ["testoxin"], "references": ["pubmed:444"]}],
    }
    data["gene_annotations"] = [
        {"id": "P1", "name": "tstA", "product": "nonribosomal peptide synthetase", "functions": [{"name": "Scaffold biosynthesis", "evidence": [{"method": "Knock-out"}, {"method": "Activity assay"}]}]},
        {"id": "P4", "name": "tstT", "product": "MFS transporter"},
        {"id": "P5", "name": "tstR", "product": "regulator", "functions": [{"name": "Regulation"}]},
    ]
    return MibigEntry.from_dict(data)


def _compounds(*, sources: tuple[str, ...] = ("mibig:BGC9000001",)) -> list[CuratedCompound]:
    return [
        CuratedCompound(
            compound_key="testoxin",
            name="testoxin",
            synonyms=("tox",),
            structure_source="mibig",
            smiles="CCO",
            inchikey=IK_A,
            formula="C2H6O",
            monoisotopic_mass=46.041865,
            sources=sources,
            database_ids=("pubchem:1",),
            structure_conflict=True,
            stereo_discrepancy=False,
        ),
        CuratedCompound(compound_key="testoxin b", name="testoxin B", structure_source="none", reason="no structure in any source", sources=sources),
    ]


def _world(with_funbgcs: bool = False) -> cm.ReferenceCatalog:
    mibig = [_entry()]
    funbgcs = [kit.funbgcs_cluster("FBGC90001", kit.SIX)] if with_funbgcs else []
    data = funbgcs[0].to_dict() if funbgcs else {}
    if funbgcs:
        data.update({"pmid": "15979823", "doi": "10.1016/j.test.2005.05.046"})
        funbgcs = [type(funbgcs[0]).from_dict(data)]
    return kit.catalog(
        mibig=mibig,
        funbgcs=funbgcs,
        crosswalk=[kit.crosswalk_row("FBGC90001", "BGC9000001")] if with_funbgcs else [],
        compounds=_compounds(sources=("mibig:BGC9000001", "funbgcs:FBGC90001") if with_funbgcs else ("mibig:BGC9000001",)),
    )


def _record(pairs: list[tuple[str, int, float]], *, with_funbgcs: bool = False, catalog: cm.ReferenceCatalog | None = None) -> CuratedMatchRecord:
    rows = [kit.mibig_row("BGC9000001", pairs, 6)]
    if with_funbgcs:
        rows.append(kit.funbgcs_row("FBGC90001", pairs, 6))
    return cm.decide_bgc(kit.bgc(), rows, catalog=catalog or _world(with_funbgcs), rule=RULE, relations=kit.FixedRelations())[0]


class TestAnS1RecordStoresEveryCompoundAndEveryFact:
    def setup_method(self) -> None:
        self.record = _record(kit.all_pairs(6), with_funbgcs=True)

    def test_the_label_and_the_level(self) -> None:
        assert self.record.label == "S1" and self.record.facts is not None
        assert self.record.facts.level == "full" and self.record.facts.method == "funsuite-heuristic:curated-facts" and self.record.detail == "full"

    def test_every_compound_is_a_record_with_its_curated_fields_and_none_is_a_headline(self) -> None:
        first, second = self.record.compounds
        assert (first.name, second.name) == ("testoxin", "testoxin B")  # both, in name order: no "major" compound
        assert (first.smiles, first.formula, first.inchikey, first.structure_source) == ("CCO", "C2H6O", IK_A, "mibig")
        assert first.mass == pytest.approx(46.041865) and first.synonyms == ["tox"] and first.database_ids == ["pubchem:1"]
        assert first.structure_conflict is True and first.stereo_discrepancy is None  # false is "not recorded as a discrepancy"
        assert first.classes == ["alkaloid"] and [(b.name, b.observed, b.references) for b in first.bioactivities] == [("cytotoxic", True, ["pubmed:222"])]
        assert [(e.method, e.references) for e in first.evidence] == [("NMR", ["pubmed:333"]), ("Mass spectrometry", [])]
        assert first.sources == ["funbgcs:FBGC90001", "mibig:BGC9000001"]
        assert (second.smiles, second.reason, second.structure_source) == (None, "no structure in any source", "none")  # no structure: the reason, never an invented SMILES
        assert [e.method for e in second.evidence] == ["X-ray"]

    def test_the_modules_map_each_gene_to_the_bgc_through_the_pairs_and_say_unpaired(self) -> None:
        biosynthesis = self.record.facts.biosynthesis
        assert biosynthesis is not None and biosynthesis.entry == "BGC9000001" and biosynthesis.classes == [{"class": "NRPS", "subclass": "Type I"}]
        (module,) = biosynthesis.modules
        assert (module.name, module.type, module.active) == ("1", "nrps-type1", True)
        assert [(g.gene, g.query_locus, g.mapped) for g in module.genes] == [("P1", "G1", True), ("P9", None, False)]  # P9 is no gene of the entry's proteins: unpaired
        assert module.genes[0].identity == pytest.approx(0.99)
        kinds = [(d.kind, d.type, d.subtype) for d in module.domains]
        assert kinds == [("a_domain", "adenylation", None), ("c_domain", "condensation", "LCL"), ("modification_domain", "epimerase", None)]
        a_domain = module.domains[0]
        assert a_domain.gene is not None and a_domain.gene.query_locus == "G1"
        assert [s["name"] for s in a_domain.substrates] == ["tryptophan", "alanine"] and a_domain.substrates[0]["smiles"].startswith("N[C@@H]")
        assert "smiles" not in a_domain.substrates[1]  # MIBiG records none: none is stored
        assert [e.method for e in a_domain.evidence] == ["Structure-based inference", "ATP-PPi exchange assay"]
        assert module.domains[2].gene.query_locus == "G2" and module.domains[2].active is True
        assert biosynthesis.paths[0]["references"] == ["pubmed:444"]

    def test_the_gene_functions_are_facts_about_the_reference_gene_one_per_pair(self) -> None:
        functions = self.record.facts.gene_functions
        mibig = [f for f in functions if f.source == "mibig"]
        assert [(f.gene.gene, f.gene.query_locus, f.name, f.product) for f in mibig] == [
            ("P1", "G1", "tstA", "nonribosomal peptide synthetase"),
            ("P4", "G4", "tstT", "MFS transporter"),
            ("P5", "G5", "tstR", "regulator"),
        ]
        assert mibig[0].functions == ["Scaffold biosynthesis"] and [e.method for e in mibig[0].evidence] == ["Knock-out", "Activity assay"]
        assert mibig[1].functions == [] and mibig[1].evidence == []
        assert {f.scope for f in functions} == {"reference_gene"}  # never a function of the BGC's gene (T605 decides the gene-level use)
        funbgcs = [f for f in functions if f.source == "funbgcs"]
        assert len(funbgcs) == 5, "the sixth gene has no curated name: nothing is stored for it"
        assert funbgcs[0].gene.gene == "PROT9000101" and funbgcs[0].gene.query_locus == "G1" and funbgcs[0].product == "polyketide synthase G1"

    def test_the_sources_carry_their_references_and_the_locus_evidence(self) -> None:
        mibig, funbgcs = self.record.facts.source_facts
        assert (mibig.source, mibig.accession, mibig.version, mibig.status, mibig.organism, mibig.taxid) == ("mibig", "BGC9000001", "1", "active", "Aspergillus testus", kit.GENOME_TAXID)
        assert mibig.url == "https://mibig.secondarymetabolites.org/repository/BGC9000001"
        assert mibig.references == sorted({"pubmed:111", "pubmed:222", "pubmed:333", "pubmed:444", "pubmed:20225828", DOI})
        (locus,) = mibig.locus_evidence
        assert (locus.accession, locus.start, locus.end, [(e.method, e.references) for e in locus.evidence]) == ("TEST0001.1", 10, 9000, [("Knock-out studies", [DOI])])
        assert (mibig.quality, mibig.completeness) == ("questionable", "unknown")
        assert (funbgcs.source, funbgcs.pmid, funbgcs.doi, funbgcs.references, funbgcs.url) == ("funbgcs", "15979823", "10.1016/j.test.2005.05.046", ["pubmed:15979823", DOI], None)

    def test_the_summary_carries_a_thin_copy_and_names_the_row_with_the_whole_record(self) -> None:
        summary = cm.summary_of([self.record], RULE, lookup=cm.lookup_of(searched=True, reason="", inputs={}), evidence_ids={self.record.record_id: "ev-1"})
        assert summary.best_evidence_id == "ev-1" and summary.best is not None
        assert summary.best.detail == "summary" and summary.best.facts is None
        assert [(c.name, c.inchikey) for c in summary.best.compounds] == [("testoxin", IK_A), ("testoxin B", None)]
        assert summary.best.compounds[0].smiles is None and summary.best.compounds[0].evidence == []
        assert self.record.detail == "full" and self.record.facts is not None  # the record itself is untouched
        assert len(json.dumps(summary.best.model_dump(mode="json"))) * 2 < len(json.dumps(self.record.model_dump(mode="json")))

    def test_the_row_round_trips_with_every_fact(self) -> None:
        row = cm.row_of(self.record, cm.listing_of([self.record], RULE), evidence_class="heuristic")
        again = CuratedMatchRecord.model_validate(json.loads(json.dumps(row["qualifiers"]["record"])))
        assert again == self.record
        assert "SMILES" not in row["feature_label"]

    def test_the_whole_record_is_compact(self) -> None:
        size = len(json.dumps(self.record.model_dump(mode="json"), separators=(",", ":")))
        assert size < 12_000, size  # a two-compound, one-module, eleven-gene record; no whole MIBiG JSON is copied


class TestWhatALabelStores:
    def test_s3_stores_names_and_classes_only(self) -> None:
        record = _record(kit.all_pairs(3))  # half of the genes, the backbone among them
        assert record.label == "S3"
        assert [(c.name, c.classes, c.structure_source) for c in record.compounds] == [("testoxin", ["alkaloid"], "not_stored"), ("testoxin B", ["alkaloid"], "not_stored")]
        assert all(c.smiles is None and c.inchikey is None and c.evidence == [] and c.bioactivities == [] and c.database_ids == [] for c in record.compounds)
        facts = record.facts
        assert facts is not None and facts.level == "names_classes" and facts.gene_functions == []
        assert facts.biosynthesis is not None and facts.biosynthesis.classes == [{"class": "NRPS", "subclass": "Type I"}] and facts.biosynthesis.modules == []
        assert facts.source_facts[0].references  # what is stored is still cited

    def test_s4_stores_no_compound_and_no_fact(self) -> None:
        record = _record([("G2", 2, 0.99), ("G3", 3, 0.99), ("G4", 4, 0.99)])  # no backbone gene paired
        assert record.label == "S4"
        assert record.compounds == [] and record.facts is None
        assert "retired_entry_corroborates" not in record.flags

    def test_an_s4_record_with_compounds_or_facts_is_refused(self) -> None:
        record = _record([("G2", 2, 0.99), ("G3", 3, 0.99), ("G4", 4, 0.99)])
        full = _record(kit.all_pairs(6))
        with pytest.raises(ValidationError, match="S4 record stores no compound"):
            CuratedMatchRecord.model_validate({**record.model_dump(mode="json"), "compounds": [c.model_dump(mode="json") for c in full.compounds]})
        with pytest.raises(ValidationError, match="S4 record stores no compound"):
            CuratedMatchRecord.model_validate({**record.model_dump(mode="json"), "facts": full.facts.model_dump(mode="json")})

    def test_a_partial_facts_object_is_refused(self) -> None:
        facts = _record(kit.all_pairs(6)).facts.model_dump(mode="json")
        with pytest.raises(ValidationError, match="gene functions"):
            type(_record(kit.all_pairs(6)).facts).model_validate({**facts, "level": "names_classes"})

    def test_a_retired_entry_never_decides_so_it_claims_and_stores_nothing(self) -> None:
        entry = _entry(status="retired").to_dict()
        entry["retirement_reasons"] = ["merged into BGC9000002"]
        catalog = kit.catalog(mibig=[MibigEntry.from_dict(entry)], compounds=_compounds())
        record = _record(kit.all_pairs(6), catalog=catalog)
        assert record.label == "S4" and record.facts is None and record.compounds == [] and record.source_records[0].decides is False
        assert "non_deciding_entry_listed" in record.flags


class TestOlderRecordsLoadUnchanged:
    def test_a_record_written_before_the_card_has_no_facts_and_loads(self) -> None:
        record = _record(kit.all_pairs(6)).model_dump(mode="json")
        old = {k: v for k, v in record.items() if k not in ("facts", "detail")}
        old["compounds"] = [{"key": c["key"], "name": c["name"], "inchikey": c["inchikey"], "structure_source": c["structure_source"], "sources": c["sources"]} for c in record["compounds"]]
        loaded = CuratedMatchRecord.model_validate(old)
        assert loaded.facts is None and loaded.detail == "full" and loaded.compounds[0].smiles is None

    def test_a_summary_written_before_the_card_has_no_row_to_name(self) -> None:
        summary = cm.summary_of([_record(kit.all_pairs(6))], RULE, lookup=cm.lookup_of(searched=True, reason="", inputs={})).model_dump(mode="json")
        summary.pop("best_evidence_id")
        assert CuratedMatch.model_validate(summary).best_evidence_id is None


class TestTheExports:
    def _report(self, *records: CuratedMatchRecord) -> Any:
        from types import SimpleNamespace

        rows = {f"ev{i}": SimpleNamespace(feature_type="curated_match", feature_id=f"curated_match:{r.record_id}", qualifiers={"record": r.model_dump(mode="json")}) for i, r in enumerate(records)}
        return SimpleNamespace(sample_id="S1", bgcs=[SimpleNamespace(bgc_id="BGC_001", context_rows=rows)])

    def test_one_row_per_bgc_record_and_compound_with_every_compound(self) -> None:
        from funsuite_bgc_np.bgc_annotate import export

        record = _record(kit.all_pairs(6), with_funbgcs=True)
        rows = export.curated_compound_rows(self._report(record))
        assert len(rows) == 2 and all(len(row) == len(export.CURATED_COMPOUND_COLUMNS) for row in rows)
        by_name = {dict(zip(export.CURATED_COMPOUND_COLUMNS, row, strict=True))["compound"]: dict(zip(export.CURATED_COMPOUND_COLUMNS, row, strict=True)) for row in rows}
        first = by_name["testoxin"]
        assert (first["sample_id"], first["bgc_id"], first["record_id"], first["label"], first["claim"]) == ("S1", "BGC_001", "BGC9000001+FBGC90001", "S1", "curated_compound_set")
        assert (first["smiles"], first["inchikey"], first["structure_conflict"], first["stereo_discrepancy"], first["classes"]) == ("CCO", IK_A, "true", "", "alkaloid")
        assert first["bioactivities"] == "cytotoxic=observed" and first["structure_evidence"] == "NMR;Mass spectrometry"
        assert DOI in first["references"].split(";") and "pubmed:15979823" in first["references"].split(";")
        assert by_name["testoxin B"]["smiles"] == "" and by_name["testoxin B"]["structure_source"] == "none"

    def test_s3_rows_carry_names_and_classes_only_and_s4_none(self) -> None:
        from funsuite_bgc_np.bgc_annotate import export

        s3 = _record(kit.all_pairs(3))
        s4 = _record([("G2", 2, 0.99), ("G3", 3, 0.99), ("G4", 4, 0.99)])
        rows = [dict(zip(export.CURATED_COMPOUND_COLUMNS, r, strict=True)) for r in export.curated_compound_rows(self._report(s3, s4))]
        assert [(r["label"], r["compound"], r["smiles"], r["structure_source"], r["classes"]) for r in rows] == [
            ("S3", "testoxin", "", "not_stored", "alkaloid"),
            ("S3", "testoxin B", "", "not_stored", "alkaloid"),
        ]

    def test_the_gff3_and_the_bgc_table_name_the_best_record_and_every_compound(self) -> None:
        from funsuite_bgc_np.consolidation.models import ANNOTATION_ROLES, BGC_CURATED_GFF3_FIELDS, EVIDENCE_LEVELS, BgcAnnotationSummary, bgc_annotation_export_facts

        record = _record(kit.all_pairs(6))
        match = cm.summary_of([record], RULE, lookup=cm.lookup_of(searched=True, reason="", inputs={}))
        summary = BgcAnnotationSummary.model_construct(
            role_counts=dict.fromkeys(ANNOTATION_ROLES, 0), level_counts=dict.fromkeys(EVIDENCE_LEVELS, 0), tailoring_profile={}, tf_families=[], tc_families=[], integrity_fraction=None, unknown_fraction=None,
            mibig_analogue=None, curated_match=match, method="funsuite-heuristic:annotation-reconcile",
        )  # fmt: skip
        facts = bgc_annotation_export_facts(summary)
        assert facts["annotation_curated_compounds"] == "testoxin;testoxin B"  # the summary's thin copy names them all
        assert [(name, facts[column]) for name, column in BGC_CURATED_GFF3_FIELDS] == [
            ("curated_match", "BGC9000001"),
            ("curated_match_label", "S1"),
            ("curated_compounds", "testoxin;testoxin B"),
        ]
        weak = cm.summary_of([_record([("G2", 2, 0.99), ("G3", 3, 0.99), ("G4", 4, 0.99)])], RULE, lookup=cm.lookup_of(searched=True, reason="", inputs={}))
        none = BgcAnnotationSummary.model_construct(**{**summary.__dict__, "curated_match": weak})
        assert "annotation_curated_compounds" not in bgc_annotation_export_facts(none)


FIELD_MUTANTS: list[tuple[str, str, str]] = [
    ("shape_compounds", 'if label in ("S1", "S2"):', 'if label in ("S1", "S2", "S3"):'),
    ("shape_compounds", 'if label == "S3":', 'if label == "S4":'),
    ("build_facts", 'if label not in ("S1", "S2", "S3"):', 'if label not in ("S1", "S2"):'),
    ("build_facts", 'full = label in ("S1", "S2")', "full = True"),
    ("biosynthesis_of", "if not full:", "if False:"),
    ("compound_of", "classes += [_text(c) for c in mine.classes]", "pass"),
]


class TestTheScenariosCatchEveryRuleOfTheRetrieval:
    @pytest.mark.parametrize(("name", "old", "new"), FIELD_MUTANTS, ids=[f"{i}-{n}" for i, (n, _, _) in enumerate(FIELD_MUTANTS)])
    def test_the_mutant_is_caught(self, monkeypatch: pytest.MonkeyPatch, name: str, old: str, new: str) -> None:
        import inspect
        import textwrap

        from funsuite_bgc_np.bgc_annotate import curated_match_facts as facts

        function = getattr(facts, name)
        source = textwrap.dedent(inspect.getsource(function))
        assert old in source, f"{name}: {old!r} is not in the source any more"
        namespace: dict[str, Any] = {}
        exec(compile(source.replace(old, new, 1), facts.__file__, "exec"), vars(facts), namespace)  # noqa: S102 - a test of the test
        monkeypatch.setattr(facts, name, namespace[name])
        if hasattr(cm, name):  # curated_match imported the function by name
            monkeypatch.setattr(cm, name, namespace[name])
        caught = False
        for check in (
            TestAnS1RecordStoresEveryCompoundAndEveryFact.test_every_compound_is_a_record_with_its_curated_fields_and_none_is_a_headline,
            TestAnS1RecordStoresEveryCompoundAndEveryFact.test_the_modules_map_each_gene_to_the_bgc_through_the_pairs_and_say_unpaired,
            TestWhatALabelStores.test_s3_stores_names_and_classes_only,
            TestWhatALabelStores.test_s4_stores_no_compound_and_no_fact,
        ):
            owner = TestAnS1RecordStoresEveryCompoundAndEveryFact() if "S1Record" in check.__qualname__ else TestWhatALabelStores()
            if hasattr(owner, "setup_method"):
                try:
                    owner.setup_method()
                except Exception:
                    caught = True
                    break
            try:
                check(owner)
            except (AssertionError, ValidationError, AttributeError, KeyError, IndexError, TypeError):
                caught = True
                break
        assert caught, f"no scenario noticed the mutant {name}: {old!r} -> {new!r}"
