"""BGC Annotate: structural neighbours with Baktfold, ProstT5 and Foldseek, an opt-in annotator (T287 split (b); ``docs/bgc_annotate.md`` §35; gate G4, the user's decision of 2026-11-12).

The rule that turns a protein's Foldseek hits and the units of their targets into a label is :mod:`funsuite_bgc_np.bgc_annotate.structure_label`; it is tested here on synthetic hits (each
case says what it is). The annotator runs through the real runner with Baktfold stood in (a function that writes the files Baktfold writes: the four hit tables, the 3Di confidences and
some of Baktfold's large files) and the label tables stood in (a dictionary of target units and unit names): no ProstT5, no Foldseek, no installed asset. The live run (a real Baktfold on one
Starship's proteins) and the replay over the study's kept tables are in the card's outcome, not here.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np import baktfold as bk
from funsuite_bgc_np import baktfold_labels as bl
from funsuite_bgc_np import step_reports
from funsuite_bgc_np.annotation_contract import sequence_key, vocabulary
from funsuite_bgc_np.bgc_annotate import (
    ANNOTATORS,
    annotator_tools,
    default_annotator_names,
    load_scope,
    opt_in_annotator_names,
    resolve_annotators,
    run_bgc_annotate,
    with_opt_in,
)
from funsuite_bgc_np.bgc_annotate import structure_label as sl
from funsuite_bgc_np.bgc_annotate import structure_search as ss
from funsuite_bgc_np.bgc_annotate.annotator import AnnotatorContext
from funsuite_bgc_np.bgc_annotate.runner import OPT_IN_NOT_REQUESTED_REASON, not_requested_reason
from funsuite_bgc_np.consolidation.models import BgcAnnotateReport
from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS
from funsuite_bgc_np.reporting import TimeLimit

SAMPLE = "SSB_TEST.1"
SETTINGS = sl.Settings.from_defaults(TOOL_DEFAULTS["structure_search"])


def fresh_limit() -> TimeLimit:
    """A ten-minute limit that starts now. A limit made when the module is imported starts at collection, so it
    ends ten minutes into the test session whatever the test does."""
    return TimeLimit.fixed("test", 600, "test")


# --------------------------------------------------------------------------------------------------------------------
# The rule (synthetic hits)


def hit(database: str = "afdbclusters", target: str = "AF-P1-F1-model_v6", bits: float = 300.0, identity: float = 0.30, evalue: float = 1e-10, q: tuple[int, int, int] = (1, 140, 150), t: tuple[int, int, int] = (1, 140, 150)) -> sl.Hit:
    return sl.Hit(database, SETTINGS.databases.index(database), target, bits, evalue, identity, q[0], q[1], q[2], t[0], t[1], t[2])


INFO = {
    "pf:PF00067": bl.UnitInfo("Cytochrome P450", "p450", "CL0001"),
    "pf:PF99999": bl.UnitInfo("Domain of unknown function", "DUF9999", ""),
    "ipf:IPR001128": bl.UnitInfo("Cytochrome P450", "", ""),
    "ipf:IPR000001": bl.UnitInfo("Domain of unknown function (DUF1234)", "", ""),
    "isf:IPR036396": bl.UnitInfo("Cytochrome P450 superfamily", "", ""),
    "isf:IPR036291": bl.UnitInfo("NAD(P)-binding domain superfamily", "", ""),
    "clan:CL0001": bl.UnitInfo("P-loop_NTPase", "", ""),
    "clan:CL0063": bl.UnitInfo("NAD_Rossmann", "", ""),
}


#: The InterPro entry type of each entry the stand-in unit table names (`inputs/entry.list` of the installed label tables)
ENTRY_TYPES = {"IPR001128": "Family", "IPR000001": "Domain", "IPR036396": "Homologous_superfamily", "IPR036291": "Homologous_superfamily"}


def with_units(h: sl.Hit, *units: sl.Unit) -> sl.Hit:
    return sl.with_units(h, frozenset(units), INFO)


P450 = (("pf", "PF00067"), ("clan", "CL0001"), ("ipf", "IPR001128"), ("isf", "IPR036396"), ("cath", "1.10.630.10"), ("ssf", "SSF48264"))


class TestThePickedLabel:
    def test_the_first_hit_that_passes_gives_the_informative_units_of_the_level(self):
        arranged = sl.arrange([with_units(hit(bits=500, target="T2"), *P450), with_units(hit(bits=400, target="T3"), ("pf", "PF0"))], SETTINGS)
        family, superfamily = sl.pick(arranged, "family", SETTINGS), sl.pick(arranged, "superfamily", SETTINGS)
        assert family is not None and superfamily is not None
        assert family.units == (("ipf", "IPR001128"), ("pf", "PF00067"))
        assert superfamily.units == (("cath", "1.10.630.10"), ("clan", "CL0001"), ("isf", "IPR036396"), ("ssf", "SSF48264"))
        assert family.hit.target == superfamily.hit.target == "T2"

    def test_the_two_levels_have_their_own_winning_hit(self):
        # the best hit has only a superfamily unit; the next has a family unit: each level takes the first hit that has a unit of its tags (the study measured the two levels apart)
        arranged = sl.arrange([with_units(hit(bits=500, target="A"), ("ssf", "SSF1")), with_units(hit(bits=300, target="B"), ("pf", "PF00067"))], SETTINGS)
        assert sl.pick(arranged, "superfamily", SETTINGS).hit.target == "A"  # type: ignore[union-attr]
        assert sl.pick(arranged, "family", SETTINGS).hit.target == "B"  # type: ignore[union-attr]

    def test_a_unit_that_says_the_family_is_unknown_is_not_informative(self):
        arranged = sl.arrange([with_units(hit(bits=500, target="A"), ("pf", "PF99999"), ("ipf", "IPR000001")), with_units(hit(bits=300, target="B"), ("ipf", "IPR001128"))], SETTINGS)
        assert sl.pick(arranged, "family", SETTINGS).hit.target == "B"  # type: ignore[union-attr]

    def test_a_hit_under_the_bit_floor_or_over_the_evalue_gives_nothing(self):
        assert sl.pick(sl.arrange([with_units(hit(bits=149.9), *P450)], SETTINGS), "family", SETTINGS) is None
        assert sl.pick(sl.arrange([with_units(hit(bits=300, evalue=2e-3), *P450)], SETTINGS), "family", SETTINGS) is None
        assert sl.pick(sl.arrange([with_units(hit(bits=150.0), *P450)], SETTINGS), "family", SETTINGS) is not None

    def test_the_query_coverage_decides_and_cath_is_judged_by_its_target_coverage(self):
        short_query = hit(q=(1, 40, 150))  # 40 of 150 residues: 0.27 under the 0.3 floor
        assert sl.pick(sl.arrange([with_units(short_query, *P450)], SETTINGS), "family", SETTINGS) is None
        # CATH is a domain database: the coverage of the target counts, not the query's
        domain = hit(database="cath", target="1abcA00", q=(1, 40, 150), t=(1, 140, 150))
        assert sl.pick(sl.arrange([with_units(domain, ("cath", "1.10.630.10"))], SETTINGS), "superfamily", SETTINGS) is not None
        thin = hit(database="cath", target="1abcA00", q=(1, 140, 150), t=(1, 40, 150))
        assert sl.pick(sl.arrange([with_units(thin, ("cath", "1.10.630.10"))], SETTINGS), "superfamily", SETTINGS) is None

    def test_the_identity_guard_filters_a_hit_before_the_best_is_picked(self):
        # identity 0.10 needs 250 bits: this one has 200, so it is skipped and the NEXT hit (lower bits, higher identity) wins
        weak = with_units(hit(bits=200, identity=0.10, target="REMOTE"), *P450)
        next_hit = with_units(hit(bits=180, identity=0.20, target="NEXT"), ("pf", "PF00067"))
        arranged = sl.arrange([weak, next_hit], SETTINGS)
        assert sl.pick(arranged, "family", SETTINGS).hit.target == "NEXT"  # type: ignore[union-attr]
        # at 250 bits the same remote hit passes; at identity 0.15 it passes whatever its bits
        assert sl.pick(sl.arrange([with_units(hit(bits=250, identity=0.10), *P450)], SETTINGS), "family", SETTINGS) is not None
        assert sl.pick(sl.arrange([with_units(hit(bits=150, identity=0.15), *P450)], SETTINGS), "family", SETTINGS) is not None
        assert sl.pick(sl.arrange([with_units(hit(bits=249.9, identity=0.149), *P450)], SETTINGS), "family", SETTINGS) is None

    def test_a_hit_of_any_identity_is_considered(self):
        for identity in (0.16, 0.5, 0.99, 1.0):
            assert sl.pick(sl.arrange([with_units(hit(identity=identity), *P450)], SETTINGS), "family", SETTINGS) is not None

    def test_ties_go_to_the_earlier_database_then_the_close_hit_then_the_target(self):
        a = with_units(hit(database="afdbclusters", target="Z", bits=300), ("pf", "PF00067"))
        b = with_units(hit(database="swissprot", target="Y", bits=300), ("ipf", "IPR001128"))
        assert sl.pick(sl.arrange([a, b], SETTINGS), "family", SETTINGS).hit.target == "Y"  # type: ignore[union-attr]
        close = with_units(hit(target="B", bits=300, identity=0.40), ("pf", "PF00067"))
        remote = with_units(hit(target="A", bits=300, identity=0.20), ("ipf", "IPR001128"))
        assert sl.pick(sl.arrange([remote, close], SETTINGS), "family", SETTINGS).hit.target == "B"  # type: ignore[union-attr]
        x, y = with_units(hit(target="X", bits=300), ("pf", "PF00067")), with_units(hit(target="W", bits=300), ("ipf", "IPR001128"))
        assert sl.pick(sl.arrange([x, y], SETTINGS), "family", SETTINGS).hit.target == "W"  # type: ignore[union-attr]

    def test_only_the_best_hundred_of_each_identity_regime_are_looked_at(self):
        close = [hit(target=f"C{n:03d}", bits=1000 - n, identity=0.5) for n in range(120)]
        remote = [hit(target=f"R{n:03d}", bits=900 - n, identity=0.2) for n in range(120)]
        kept = sl.trim([*remote, *close], SETTINGS)
        assert len(kept) == 200 and {h.target for h in kept if h.identity >= 0.3} == {f"C{n:03d}" for n in range(100)}
        assert {h.target for h in kept if h.identity < 0.3} == {f"R{n:03d}" for n in range(100)}

    def test_a_label_with_no_unit_of_the_level_is_none(self):
        assert sl.pick(sl.arrange([with_units(hit(), ("cath", "1.2.3.4"))], SETTINGS), "family", SETTINGS) is None
        assert sl.pick([], "superfamily", SETTINGS) is None

    def test_the_settings_are_the_defaults_the_calibration_record_holds(self):
        assert SETTINGS.databases == ("swissprot", "afdbclusters", "pdb", "cath")
        assert (SETTINGS.evalue, SETTINGS.min_bits, SETTINGS.min_coverage) == (1e-3, 150.0, 0.3)
        assert (SETTINGS.guard_identity, SETTINGS.guard_bits, SETTINGS.min_protein_length) == (0.15, 250.0, 100)
        assert "structure_search" in FIXED_SECTIONS


class TestTheDarkPool:
    def test_a_protein_an_informative_interproscan_domain_names_is_not_dark(self):
        named = [{"feature_type": "domain", "db_name": "Pfam", "feature_label": "Zinc knuckle", "qualifiers": {"member": "Pfam", "interpro_description": None}}]
        assert sl.names_a_protein(named)
        integrated = [{"feature_type": "domain", "qualifiers": {"member": "PANTHER", "interpro_description": "Kinase family"}, "feature_label": "PTHR1"}]
        assert sl.names_a_protein(integrated)

    def test_coils_mobidb_lite_and_a_duf_do_not_name_a_protein(self):
        rows = [
            {"feature_type": "domain", "feature_label": "Coil", "qualifiers": {"member": "COILS"}},
            {"feature_type": "domain", "feature_label": "Consensus disorder prediction", "qualifiers": {"member": "MobiDB-lite"}},
            {"feature_type": "domain", "feature_label": "Domain of unknown function DUF1234", "qualifiers": {"member": "Pfam", "interpro_description": "Domain of unknown function"}},
            {"feature_type": "domain", "feature_label": "Uncharacterized protein family", "qualifiers": {"member": "PANTHER"}},
            {"feature_type": "antismash_domain", "feature_label": "PKS_KS", "qualifiers": {}},
        ]
        assert not sl.names_a_protein(rows)
        assert not sl.names_a_protein([])


class TestTheNameACandidateGives:
    def test_family_units_are_tried_before_superfamily_units_and_an_interpro_entry_before_a_pfam_family(self):
        units = [("pf", "PF00067"), ("ipf", "IPR001128"), ("ipf", "IPR000002"), ("clan", "CL0001"), ("isf", "IPR036396")]
        assert sl.naming_candidates("family", units) == [("ipf", "IPR000002"), ("ipf", "IPR001128"), ("pf", "PF00067")]
        assert sl.naming_candidates("superfamily", units) == [("isf", "IPR036396"), ("clan", "CL0001")]

    def test_cath_and_supfam_units_and_a_clan_that_is_a_family_name_nothing(self):
        assert sl.naming_candidates("superfamily", [("cath", "1.2.3.4"), ("ssf", "SSF1"), ("clan", "PF06140")]) == []
        assert sl.naming_candidates("family", [("clan", "CL0001")]) == []


# --------------------------------------------------------------------------------------------------------------------
# The annotator, through the runner, with Baktfold and the label tables stood in

#: protein sequences: 150 aa (labelled by family and superfamily), 120 aa (labelled by a superfamily alone), 60 aa (under the floor), 130 aa (no hit)
SEQ = {
    "TST_0001": "M" + "ACDEFGHIKLMNPQRSTVWY" * 7 + "ACDEFGHIK",
    "TST_0002": "M" + "YWVTSRQPNMLKIHGFEDCA" * 6,
    "TST_0003": "M" + "ACDEFGHIKL" * 6,
    "TST_0004": "M" + "KLMNPQRSTV" * 12 + "ACDEFGHI",
}
assert len(SEQ["TST_0001"]) == 150 and len(SEQ["TST_0002"]) == 121 and len(SEQ["TST_0003"]) == 61 and len(SEQ["TST_0004"]) == 129

#: the units of the targets the stand-in hit tables name, and the names the stand-in unit table gives
TARGET_UNITS: dict[tuple[str, str], frozenset[sl.Unit]] = {
    ("afdbclusters", "AF-FAM-F1-model_v6"): frozenset(P450),
    ("afdbclusters", "AF-SUP-F1-model_v6"): frozenset({("isf", "IPR036291"), ("clan", "CL0063"), ("ssf", "SSF51735")}),
    ("cath", "1abcA00"): frozenset({("cath", "3.40.50.720")}),
}


#: the names the stand-in `baktfold.db` gives the targets (T785): the target of the family hit is a P450, the superfamily hit's has none
TARGET_NAMES: dict[tuple[str, str], str] = {("afdbclusters", "AF-FAM-F1-model_v6"): "Cytochrome P450 monooxygenase"}


def hit_line(query: str, target: str, bits: float, identity: float, q_end: int, q_length: int, t_end: int = 140, t_length: int = 150, evalue: float = 1e-10) -> str:
    return "\t".join(str(v) for v in (query, target, bits, identity, evalue, 1, q_end, q_length, 1, t_end, t_length))


class FakeBaktfold:
    """The stand-in for :func:`funsuite_bgc_np.baktfold.run_baktfold`: writes the files Baktfold writes (and some it writes that nothing reads) and counts its calls."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []
        self.threads: list[int | None] = []

    def __call__(self, proteins: Any, workdir: Path, limit: Any, *, threads: int | None = None, root: Any = None) -> Any:
        keys = [name for name, _ in proteins]
        self.calls.append(keys)
        self.threads.append(threads)
        workdir.mkdir(parents=True, exist_ok=True)
        (workdir / "compare" / "foldseek_db").mkdir(parents=True)
        (workdir / "compare" / "foldseek_db" / "huge").write_text("x" * 100, encoding="utf-8")
        # Foldseek's temporary directory holds a link to a directory it also holds (`temp_db/latest`): the live run of this annotator failed on it
        (workdir / "compare" / "temp_db" / "1234").mkdir(parents=True)
        (workdir / "compare" / "temp_db" / "1234" / "tmp").write_text("x", encoding="utf-8")
        (workdir / "compare" / "temp_db" / "latest").symlink_to("1234")
        (workdir / "predict").mkdir()
        (workdir / "predict" / "baktfold_prostT5_3di_all_probabilities.json").write_text("{}", encoding="utf-8")
        by_tag = {sequence_key(sequence): tag for tag, sequence in SEQ.items()}
        lines: dict[str, list[str]] = {name: [] for name in bk.HIT_FILES.values()}
        for key, sequence in proteins:
            tag = by_tag[key]
            if tag == "TST_0001":
                lines[bk.HIT_FILES["afdbclusters"]].append(hit_line(key, "AF-FAM-F1-model_v6", 420.0, 0.31, 140, len(sequence)))
                lines[bk.HIT_FILES["swissprot"]].append(hit_line(key, "AF-NOLABEL-F1-model_v6", 600.0, 0.5, 140, len(sequence)))  # a target the label tables do not know
            if tag == "TST_0002":
                lines[bk.HIT_FILES["afdbclusters"]].append(hit_line(key, "AF-SUP-F1-model_v6", 230.0, 0.22, 100, len(sequence)))
                lines[bk.HIT_FILES["pdb"]].append(hit_line(key, "9xyz-assembly1.cif.gz_A", 160.0, 0.10, 100, len(sequence)))  # under the identity guard
        for name, found in lines.items():
            (workdir / "compare" / name).write_text("".join(f"{line}\n" for line in found), encoding="utf-8")
        (workdir / "predict" / "baktfold_prostT5_3di_mean_probabilities.csv").write_text("".join(f"{key},{50 + index}.5\n" for index, key in enumerate(keys)), encoding="utf-8")
        (workdir / "predict" / "baktfold_3di.fasta").write_text("".join(f">{key}\nDDD\n" for key in keys), encoding="utf-8")
        return SimpleNamespace(
            queries=len(keys),
            residues=sum(len(sequence) for _, sequence in proteins),
            device="cpu",
            hits={},
            seconds={"proteins-predict": 1.5, "proteins-compare": 2.5, "total": 4.0},
            commands={"proteins-predict": ["baktfold", "proteins-predict", "--cpu"], "proteins-compare": ["baktfold", "proteins-compare"]},
            predict_dir=workdir / "predict",
            compare_dir=workdir / "compare",
            console_logs={},
        )


@pytest.fixture
def stand_in(monkeypatch: pytest.MonkeyPatch) -> FakeBaktfold:
    fake = FakeBaktfold()
    monkeypatch.setattr(bk, "run_baktfold", fake)
    monkeypatch.setattr(bk, "check_baktfold_health", lambda deep=False: {"ready": True, "errors": []})
    monkeypatch.setattr(bk, "installed_versions", lambda: {"baktfold": bk.BAKTFOLD_VERSION, "foldseek": bk.FOLDSEEK_VERSION})
    monkeypatch.setattr(bk, "read_manifest", lambda root: {"files_table_sha256": "a" * 64})
    monkeypatch.setattr(bl, "asset_problems", lambda root=None, deep=False: [])
    monkeypatch.setattr(
        bl,
        "read_manifest",
        lambda root: {"rule_version": bl.RULE_VERSION, "interpro_release": "110.0", "pfam_release": "38.2", "outputs": {bl.TARGET_UNITS_FILE: {"content_sha256": "b" * 64}, bl.UNITS_FILE: {"content_sha256": "c" * 64}}},
    )
    monkeypatch.setattr(ss, "load_labels", lambda targets: ({key: TARGET_UNITS.get(key, frozenset()) for key in targets}, INFO, ENTRY_TYPES))
    monkeypatch.setattr(ss, "load_target_names", lambda targets: {key: TARGET_NAMES[key] for key in targets if key in TARGET_NAMES})
    return fake


def _tree(root: Path, flagged: tuple[str, ...] = ("TST_0001",)) -> Path:
    sample = root / SAMPLE
    (sample / "consolidated").mkdir(parents=True, exist_ok=True)
    features, where = [], {}
    for number, (tag, sequence) in enumerate(SEQ.items()):
        start = 300 * number
        where[tag] = (start + 1, start + 30)
        features.append(SeqFeature(FeatureLocation(start, start + 30, strand=1), type="CDS", qualifiers={"locus_tag": [tag], "translation": [sequence]}))
    record = SeqRecord(Seq("N" * 1500), id=SAMPLE, name=SAMPLE, description="test", features=features)
    record.annotations["molecule_type"] = "DNA"
    SeqIO.write([record], str(sample / step_reports.BGC_MINING_GENBANK), "genbank")
    genes = [
        {"locus_tag": tag, "start": where[tag][0], "end": where[tag][1], "strand": 1, "gene_prediction_flags": ["weak_gene_model"] if tag in flagged else []}
        for tag in SEQ
    ]
    report = {
        "sample_id": SAMPLE,
        "created_at": "2026-11-12T00:00:00Z",
        "bgcs": [
            {
                "consolidated_id": "BGC_001",
                "scaffold": SAMPLE,
                "consensus_class": "Other",
                "consensus_tier": "Low",
                "max_start": 1,
                "max_end": 1500,
                "genes": genes,
                "tool_predictions": [{"tool_name": "FunBGCeX", "original_id": "BGC1", "raw_class": "Other", "start": 1, "end": 2}],
                "mobilome": {},
            }
        ],
        "metadata": {"tool_runs": {}, "input_from_step": "gene_prediction"},
    }
    (sample / step_reports.BGC_MINING_REPORT).write_text(json.dumps(report), encoding="utf-8")
    return sample


def _run(sample: Path, **options: Any) -> BgcAnnotateReport:
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    annotators = resolve_annotators(["structure_search"])
    return run_bgc_annotate(scope, sample / "bgc_annotate" / "bgc_annotate.json", annotators, cpus=2, annotator_options={"structure_search": options} if options else None)


def _rows(sample: Path) -> list[dict[str, str]]:
    lines = (sample / "bgc_annotate" / "evidence" / "structure_search.tsv").read_text(encoding="utf-8").splitlines()
    header = lines[0].split("\t")
    return [dict(zip(header, line.split("\t"), strict=True)) for line in lines[1:]]


class TestTheRegistryAndTheSwitches:
    def test_it_is_a_built_opt_in_annotator_after_interproscan_ingest(self):
        assert "structure_search" in ANNOTATORS and "structure_search" in opt_in_annotator_names()
        assert "structure_search" not in default_annotator_names()
        names = list(vocabulary().annotators)
        assert names.index("interproscan_ingest") < names.index("structure_search") < names.index("annotation_reconcile")
        assert ANNOTATORS["structure_search"].reads_rows == ("interproscan_ingest",)

    def test_asking_for_it_adds_it_to_the_defaults_once(self):
        asked = with_opt_in(None, ["structure_search"])
        assert asked is not None and asked.count("structure_search") == 1 and set(default_annotator_names()) < set(asked)

    def test_the_pre_flight_lists_baktfold_and_its_label_tables_only_when_it_is_asked_for(self):
        assert "baktfold" not in annotator_tools(None) and "baktfold_labels" not in annotator_tools(None)
        asked = annotator_tools(["structure_search"])
        assert asked == ["baktfold", "baktfold_labels"]

    def test_the_not_requested_reason_names_the_three_paths(self):
        reason = not_requested_reason("structure_search")
        assert reason == OPT_IN_NOT_REQUESTED_REASON.format(name="structure_search")
        assert "--structure_search" in reason  # the CLI flag is --structure-search: the opt-in template is the generic one
        assert ss.ANNOTATOR == "structure_search"

    def test_the_scope_is_refused_when_it_cannot_be_served(self):
        assert ss.scope_problem("all", None) is None
        assert ss.scope_problem("dark", None) is None  # the default list holds interproscan_ingest
        assert "interproscan_ingest" in (ss.scope_problem("dark", ["structure_search"]) or "")
        assert "not one of" in (ss.scope_problem("both", None) or "")

    def test_the_numbers_are_a_constant_of_the_code_and_not_an_option(self):
        assert "structure_search" in FIXED_SECTIONS
        assert ss.DEFAULT_SCOPE == "all" and ss.SCOPES == ("all", "dark")


class TestTheRun:
    def test_a_labelled_protein_gets_a_structure_hit_row_at_e4_with_its_units_and_the_flag(self, tmp_path: Path, stand_in: FakeBaktfold):
        sample = _tree(tmp_path)
        report = _run(sample)
        assert report.status == "annotated"
        rows = _rows(sample)
        tags = {row["locus_tag"] for row in rows}
        assert tags == {"TST_0001", "TST_0002"}
        first = next(row for row in rows if row["locus_tag"] == "TST_0001")
        assert (first["feature_type"], first["evidence_class"], first["level_hint"], first["method"]) == ("structure_hit", "structural_similarity", "E4", "upstream:baktfold@0.4.0")
        assert (first["feature_id"], first["score_kind"], first["tool"], first["db_name"]) == ("afdbclusters:AF-FAM-F1-model_v6", "bitscore", "Baktfold", "baktfold_afdbclusters")
        qualifiers = json.loads(first["qualifiers"])
        assert qualifiers["label_levels"] == ["superfamily", "family"] and qualifiers["family_units"] == ["ipf:IPR001128", "pf:PF00067"]
        assert qualifiers["unit_kinds"] == {"ipf:IPR001128": "Family", "isf:IPR036396": "Homologous_superfamily"}
        assert qualifiers["superfamily_units"] == ["cath:1.10.630.10", "clan:CL0001", "isf:IPR036396", "ssf:SSF48264"]
        assert qualifiers["weak_gene_model"] is True and qualifiers["genes_weak_gene_model"] == ["TST_0001"]
        assert qualifiers["prostt5_mean_confidence"] is not None and qualifiers["unit_names"]["ipf:IPR001128"] == "Cytochrome P450"
        assert qualifiers["identity_guard"] == {"identity_floor": 0.15, "bits_floor": 250.0, "applies": False, "passed": True}
        assert qualifiers["label_rule"] == "funsuite-heuristic:structure-label"
        assert qualifiers["target_name"] == "Cytochrome P450 monooxygenase"  # T785: the target's name from Baktfold's database, for the review flag structure_te_like
        second = json.loads(next(row for row in rows if row["locus_tag"] == "TST_0002")["qualifiers"])
        assert second["label_levels"] == ["superfamily"] and second["family_units"] == [] and second["weak_gene_model"] is False  # the pdb hit under the guard never wins
        assert second["target_name"] is None  # the database has no name for this target: null, never a made-up one

    def test_proteins_are_searched_in_one_chunk_with_every_cpu_and_below_the_floor_never(self, tmp_path: Path, stand_in: FakeBaktfold):
        sample = _tree(tmp_path)
        _run(sample)
        assert len(stand_in.calls) == 1 and stand_in.threads == [2]
        searched = {sequence_key(SEQ[tag]) for tag in ("TST_0001", "TST_0002", "TST_0004")}
        assert set(stand_in.calls[0]) == searched
        assert sequence_key(SEQ["TST_0003"]) not in stand_in.calls[0]  # 61 aa: under the floor

    def test_the_summary_counts_what_was_and_was_not_searched_and_the_flag(self, tmp_path: Path, stand_in: FakeBaktfold):
        report = _run(_tree(tmp_path))
        summary = report.metadata["annotator_summaries"]["structure_search"]
        assert summary["scope"] == "all"
        assert summary["proteins"] == {"in_scope": 4, "searched": 3, "not_searched": {"below_length_floor": 1}, "min_length": 100}
        assert summary["genes"]["searched"] == 3 and summary["genes"]["not_searched"] == {"below_length_floor": 1}
        assert summary["labelled"] == {"proteins": 2, "genes": 2, "superfamily_proteins": 2, "family_proteins": 1, "by_database": {"afdbclusters": 2}}
        assert summary["weak_gene_model"]["searched_genes"] == {"weak_gene_model": 1, "not_weak_gene_model": 2, "not_recorded": 0}
        assert summary["weak_gene_model"]["labelled_genes"] == {"weak_gene_model": 1, "not_weak_gene_model": 1, "not_recorded": 0}
        assert summary["baktfold"]["proteins_searched_now"] == 3 and summary["baktfold"]["device"] == "cpu"
        run = next(r for r in report.tool_runs if r.annotator == "structure_search")
        assert run.status == "done" and run.tool == "Baktfold" and run.tool_version == "0.4.0"

    def test_only_the_files_that_are_read_again_are_kept(self, tmp_path: Path, stand_in: FakeBaktfold):
        sample = _tree(tmp_path)
        _run(sample)
        (chunk,) = [d for d in (sample / "bgc_annotate" / "raw" / "structure_search").iterdir() if d.is_dir()]
        kept = sorted(str(p.relative_to(chunk)) for p in chunk.rglob("*") if p.is_file())
        assert ss.RUN_RECORD in kept and "compare/foldseek_results_afdb_clusters.tsv" in kept and ss.CONFIDENCE_FILE in kept
        assert not any("foldseek_db" in name or "all_probabilities" in name or "temp_db" in name for name in kept)
        assert not (chunk / "compare" / "temp_db").exists() and not (chunk / "scratch").exists()

    def test_a_second_run_runs_no_tool_and_writes_the_same_rows(self, tmp_path: Path, stand_in: FakeBaktfold):
        sample = _tree(tmp_path)
        _run(sample)
        first = (sample / "bgc_annotate" / "evidence" / "structure_search.tsv").read_bytes()
        _run(sample)
        assert len(stand_in.calls) == 1
        assert (sample / "bgc_annotate" / "evidence" / "structure_search.tsv").read_bytes() == first

    def test_a_new_constant_or_label_table_or_flag_reads_the_kept_tables_again_and_runs_no_tool(self, tmp_path: Path, stand_in: FakeBaktfold, monkeypatch: pytest.MonkeyPatch):
        sample = _tree(tmp_path)
        _run(sample)
        before = {row["locus_tag"]: json.loads(row["qualifiers"]) for row in _rows(sample)}
        # a Gene Prediction flag that changed: TST_0002 is now weak
        _tree(tmp_path, flagged=("TST_0001", "TST_0002"))
        after_flag = _run(sample)
        assert len(stand_in.calls) == 1
        assert {row["locus_tag"]: json.loads(row["qualifiers"])["weak_gene_model"] for row in _rows(sample)} == {"TST_0001": True, "TST_0002": True}
        assert after_flag.metadata["cache"]["structure_search"]["chunks_reread"] == 1
        # a stricter bit floor changes which hit wins: AF-SUP (230 bits) no longer passes, the protein is unlabelled
        monkeypatch.setitem(TOOL_DEFAULTS["structure_search"], "min_bits", 300.0)
        _run(sample)
        assert len(stand_in.calls) == 1
        assert {row["locus_tag"] for row in _rows(sample)} == {"TST_0001"}
        assert before["TST_0001"]["weak_gene_model"] is True

    def test_the_label_tables_release_is_in_the_reading_not_in_the_tool_run(self, tmp_path: Path, stand_in: FakeBaktfold, monkeypatch: pytest.MonkeyPatch):
        sample = _tree(tmp_path)
        context = _context(sample)
        description = ss.StructureSearch().describe(context)
        assert description.reading_parameters["label_tables"]["target_units_sha256"] == "b" * 64
        assert "label_tables" not in json.dumps(description.parameters)
        assert description.parameters["device"] == "cpu"
        assert description.reading_parameters["rows_version"] == ss.ROWS_VERSION == "2"  # 2: the rows carry the target's name (T785): a cache of rows version 1 is read again, no tool runs
        assert description.reading_parameters["label_tables"]["target_names_source_sha256"] == bl.baktfold_db_pin().sha256  # the pinned baktfold.db the names are read from
        assert set(description.reading_parameters["settings"]) == set(TOOL_DEFAULTS["structure_search"]) - {"scope", "scopes", "min_protein_length"}

    def test_it_fails_loudly_when_baktfold_or_its_labels_are_not_installed(self, tmp_path: Path, stand_in: FakeBaktfold, monkeypatch: pytest.MonkeyPatch):
        sample = _tree(tmp_path)
        monkeypatch.setattr(bl, "asset_problems", lambda root=None, deep=False: ["The Baktfold label tables are not installed. Run 'funsuite setup --tools baktfold_labels'."])
        report = _run(sample)
        run = next(r for r in report.tool_runs if r.annotator == "structure_search")
        assert run.status == "failed" and "funsuite setup --tools baktfold_labels" in (run.reason or "")
        assert not stand_in.calls

    def test_reconciliation_gives_the_gene_a_class_and_a_name_and_never_a_role(self, tmp_path: Path, stand_in: FakeBaktfold):
        report = _run(_tree(tmp_path))
        genes = {gene.locus_tag: gene for gene in report.genes}
        family, superfamily, short, nohit = genes["TST_0001"], genes["TST_0002"], genes["TST_0003"], genes["TST_0004"]
        assert (family.role, family.level) == ("unknown_conserved", "E4")
        assert family.protein_class == "cytochrome_p450" and family.reaction_class is None and not family.ec
        assert (family.product, family.product_source) == ("cytochrome P450 domain-containing protein", "funsuite:N6d_structure_label_name")
        assert family.predicted_product_evidence_ids and not family.predicted_product_inferences
        assert (superfamily.role, superfamily.level, superfamily.protein_class) == ("unknown_conserved", "E4", None)
        assert (superfamily.product, superfamily.product_source) == ("NAD(P)-binding domain superfamily protein", "funsuite:N6d_structure_label_name")
        assert (short.role, short.level, short.product) == ("unknown", "E5", "hypothetical protein")
        assert (nohit.role, nohit.level, nohit.product) == ("unknown", "E5", "hypothetical protein")


def _rung(*rows: dict[str, Any], names: dict[str, str] | None = None) -> Any:
    """The name rung N6d gives a gene whose structure_hit rows carry ``rows`` (each: family_units, superfamily_units, unit_names, unit_kinds), by the real ladder resources."""
    from funsuite_bgc_np.bgc_annotate import product_names as pn
    from funsuite_bgc_np.bgc_annotate import reconcile as rc

    res = rc.load_resources()
    found = [
        rc.Row(evidence_id=f"{number:020d}", annotator="structure_search", tool="Baktfold", feature_type="structure_hit", feature_id=f"afdbclusters:T{number}", feature_label=None,
               evidence_class="structural_similarity", level_hint="E4", score=300.0 - number, qualifiers=row)
        for number, row in enumerate(rows)
    ]
    ctx = pn._Context(SimpleNamespace(rows=found), None, res, rc.thresholds(), res.product_names, res.product_policy, {row.evidence_id: row for row in found})
    return pn._structure_label_name(ctx)


class TestTheNameOfALabel:
    """Rung N6d of policy P18 with the real cleaning rules (`resources/naming/name_rules.yaml`)."""

    def test_a_family_unit_gives_a_domain_name_and_a_repeat_entry_its_repeat_form(self):
        domain = _rung({"family_units": ["ipf:IPR000008"], "unit_names": {"ipf:IPR000008": "C2 domain"}, "unit_kinds": {"ipf:IPR000008": "Domain"}})
        assert domain.name == "C2 domain-containing protein" and domain.source == "funsuite:N6d_structure_label_name" and not domain.inferences
        repeat = _rung({"family_units": ["ipf:IPR002110"], "unit_names": {"ipf:IPR002110": "Ankyrin repeat"}, "unit_kinds": {"ipf:IPR002110": "Repeat"}})
        assert repeat.name == "ankyrin repeat-containing protein"

    def test_a_family_entry_is_named_as_the_part_it_matches_and_a_founding_member_name_is_refused(self):
        family = _rung({"family_units": ["ipf:IPR001128"], "unit_names": {"ipf:IPR001128": "Cytochrome P450"}, "unit_kinds": {"ipf:IPR001128": "Family"}})
        assert family.name == "cytochrome P450 domain-containing protein"
        # C2H2 is a founding-member token to the test of a Family name; the same name on a Domain entry is InterPro's curated name (rung N6 does the same)
        names = {"ipf:IPR013087": "Zinc finger C2H2-type", "pf:PF00096": "Zinc finger, C2H2 type"}
        refused = _rung({"family_units": ["ipf:IPR013087", "pf:PF00096"], "unit_names": names, "unit_kinds": {"ipf:IPR013087": "Family"}})
        assert refused.name == "zinc finger C2H2 type domain-containing protein" or refused.name.endswith("domain-containing protein")
        assert _rung({"family_units": ["ipf:IPR013087"], "unit_names": {"ipf:IPR013087": "Zinc finger C2H2-type"}, "unit_kinds": {"ipf:IPR013087": "Family"}}) is None
        kept = _rung({"family_units": ["ipf:IPR013087"], "unit_names": {"ipf:IPR013087": "Zinc finger C2H2-type"}, "unit_kinds": {"ipf:IPR013087": "Domain"}})
        assert kept.name == "C2H2-type zinc finger domain-containing protein"

    def test_superfamily_units_alone_give_a_superfamily_name_and_cath_and_supfam_units_give_none(self):
        interpro = _rung({"superfamily_units": ["isf:IPR036291", "ssf:SSF51735"], "unit_names": {"isf:IPR036291": "NAD(P)-binding domain superfamily"}, "unit_kinds": {"isf:IPR036291": "Homologous_superfamily"}})
        assert interpro.name == "NAD(P)-binding domain superfamily protein"  # "superfamily" is not doubled
        clan = _rung({"superfamily_units": ["clan:CL0063", "cath:3.40.50.720"], "unit_names": {"clan:CL0063": "NAD_Rossmann"}})
        assert clan.name == "NAD rossmann superfamily protein"  # a Pfam clan's name is an identifier: its underscore is a blank (the ladder's case rule lowers the proper noun, as for any name)
        assert _rung({"superfamily_units": ["cath:3.40.50.720", "ssf:SSF51735"], "unit_names": {"cath:3.40.50.720": "Rossmann-like"}}) is None
        assert _rung({"superfamily_units": ["clan:PF06140"], "unit_names": {"clan:PF06140": "x"}}) is None  # a family with no clan is not a clan

    def test_the_family_level_is_tried_before_the_superfamily_level_and_the_interpro_entry_before_the_pfam_family(self):
        both = {
            "family_units": ["pf:PF00067", "ipf:IPR000008"],
            "superfamily_units": ["isf:IPR036291"],
            "unit_names": {"pf:PF00067": "Cytochrome P450", "ipf:IPR000008": "C2 domain", "isf:IPR036291": "NAD(P)-binding domain superfamily"},
            "unit_kinds": {"ipf:IPR000008": "Domain", "isf:IPR036291": "Homologous_superfamily"},
        }
        assert _rung(both).name == "C2 domain-containing protein"
        assert _rung({**both, "family_units": []}).name == "NAD(P)-binding domain superfamily protein"

    def test_a_name_specific_to_a_pathway_is_refused_and_no_row_gives_no_name(self):
        assert _rung({"family_units": ["ipf:IPR900001"], "unit_names": {"ipf:IPR900001": "Gliotoxin biosynthesis protein"}, "unit_kinds": {"ipf:IPR900001": "Domain"}}) is None
        assert _rung() is None


def _context(sample: Path, **options: Any) -> AnnotatorContext:
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    return AnnotatorContext(
        sample_id=scope.sample_id,
        sample_dir=scope.sample_dir,
        consolidated_report=scope.consolidated_report,
        cpus=2,
        limit=fresh_limit(),
        log=lambda line: None,
        proteins=scope.proteins,
        bgcs=scope.bgcs,
        options=options,
        gene_prediction_flags={tag: gene.gene_prediction_flags for tag, gene in scope.genes.items()},
    )


def _domain(label: str, member: str = "Pfam", description: str | None = None) -> dict[str, Any]:
    return {"feature_type": "domain", "feature_label": label, "db_name": member, "qualifiers": {"member": member, "interpro_description": description}}


class TestTheScope:
    def test_all_searches_every_protein_of_the_floor_and_dark_only_the_unnamed_ones(self, tmp_path: Path):
        sample = _tree(tmp_path)
        scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
        key = {tag: sequence_key(SEQ[tag]) for tag in SEQ}
        rows = {"interproscan_ingest": {key["TST_0001"]: [_domain("Zinc knuckle")], key["TST_0002"]: [_domain("Domain of unknown function DUF1", description="Domain of unknown function")], key["TST_0004"]: []}}
        everything = ss.selection(scope.proteins, "all", rows, SETTINGS)
        assert everything == {key["TST_0001"]: None, key["TST_0002"]: None, key["TST_0003"]: ss.BELOW_FLOOR, key["TST_0004"]: None}
        dark = ss.selection(scope.proteins, "dark", rows, SETTINGS)
        assert dark == {key["TST_0001"]: ss.NOT_DARK, key["TST_0002"]: None, key["TST_0003"]: ss.BELOW_FLOOR, key["TST_0004"]: None}

    def test_dark_needs_the_interproscan_rows_of_the_same_run(self, tmp_path: Path):
        scope = load_scope(_tree(tmp_path) / step_reports.BGC_MINING_REPORT)
        with pytest.raises(ss.StructureSearchError, match="interproscan_ingest"):
            ss.selection(scope.proteins, "dark", {}, SETTINGS)

    def test_a_protein_is_cached_as_searched_or_not_and_searched_when_a_scope_includes_it(self, tmp_path: Path, stand_in: FakeBaktfold):
        sample = _tree(tmp_path)
        scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
        key = {tag: sequence_key(SEQ[tag]) for tag in SEQ}
        digests_all = ss.digests_of(ss.selection(scope.proteins, "all", {}, SETTINGS))
        digests_dark = ss.digests_of(ss.selection(scope.proteins, "dark", {"interproscan_ingest": {key["TST_0001"]: [_domain("Zinc knuckle")]}}, SETTINGS))
        assert digests_all[key["TST_0001"]] == "search" and digests_dark[key["TST_0001"]] == "skip"
        assert digests_all[key["TST_0003"]] == digests_dark[key["TST_0003"]] == "skip"
        assert digests_all[key["TST_0002"]] == digests_dark[key["TST_0002"]] == "search"  # searched under either scope: served under both


class TestTheFlag:
    def test_the_flag_of_the_genes_that_carry_a_protein(self):
        flags: dict[str, tuple[str, ...] | None] = {"a": ("weak_gene_model",), "b": (), "c": None}
        assert ss.weak_state(["a", "b"], flags) == (True, ["a"])
        assert ss.weak_state(["b"], flags) == (False, [])
        assert ss.weak_state(["c"], flags) == (None, [])
        assert ss.weak_state(["b", "c"], flags) == (False, [])
        assert ss.flags_digest({}, flags) == ss.flags_digest({}, {})  # the digest is over the genes of the scope only

    def test_a_genome_input_records_no_flag_and_the_row_says_so(self, tmp_path: Path, stand_in: FakeBaktfold):
        sample = _tree(tmp_path)
        report_path = sample / step_reports.BGC_MINING_REPORT
        data = json.loads(report_path.read_text(encoding="utf-8"))
        for gene in data["bgcs"][0]["genes"]:
            gene.pop("gene_prediction_flags")
        report_path.write_text(json.dumps(data), encoding="utf-8")
        _run(sample)
        assert {json.loads(row["qualifiers"])["weak_gene_model"] for row in _rows(sample)} == {None}
        summary = json.loads((sample / "bgc_annotate" / "bgc_annotate.json").read_text(encoding="utf-8"))["metadata"]["annotator_summaries"]["structure_search"]
        assert summary["weak_gene_model"]["searched_genes"]["not_recorded"] == 3


# ---------------------------------------------------------------------------------------------------------------------
# The three paths: the CLI, the Snakemake strategy and the web job record (no Baktfold, no run)


class TestTheThreePaths:
    def test_the_cli_flag_and_the_scope_option(self, tmp_path: Path, stand_in: FakeBaktfold, monkeypatch: pytest.MonkeyPatch):
        from enzyme_testkit import install_for_unit_tests

        from funsuite_bgc_np.cli import build_parser, main

        args = build_parser().parse_args(["bgc-annotate", "x"])
        assert args.structure_search is False and args.structure_search_scope == "all"
        install_for_unit_tests(monkeypatch, tmp_path / "enzyme")  # the pre-flight also verifies the ENZYME release (T489)
        # the pre-flight (setup_tools holds its own references to the two health checks) finds both tools ready: no Baktfold is installed in a unit test
        monkeypatch.setattr("funsuite_bgc_np.setup_tools.check_baktfold_health", lambda deep=False: {"ready": True, "errors": []})
        monkeypatch.setattr("funsuite_bgc_np.setup_tools.check_baktfold_labels_health", lambda deep=False: {"ready": True, "errors": []})
        sample = _tree(tmp_path)
        assert main(["bgc-annotate", str(sample), "--annotators=", "--structure-search", "--cpus", "2", "--log-dir", str(tmp_path / "logs")]) in (0, None)
        report = json.loads((sample / step_reports.BGC_ANNOTATE_REPORT).read_text(encoding="utf-8"))
        assert report["metadata"]["annotators"] == ["structure_search"]
        assert report["metadata"]["annotator_summaries"]["structure_search"]["scope"] == "all"

    @pytest.mark.parametrize(
        ("argv", "says"),
        [
            (["--annotators=", "--structure-search-scope", "dark"], "not in this run"),
            (["--annotators=", "--structure-search", "--structure-search-scope", "dark"], "needs the annotator interproscan_ingest"),
            (["--annotators=context_ingest", "--structure-search-scope", "dark"], "not in this run"),
        ],
    )
    def test_the_cli_refuses_a_scope_without_what_it_needs(self, argv: list[str], says: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]):
        from funsuite_bgc_np.cli import main

        with pytest.raises(SystemExit) as stop:
            main(["bgc-annotate", str(_tree(tmp_path)), *argv, "--log-dir", str(tmp_path / "logs")])
        assert stop.value.code == 2 and says in capsys.readouterr().err

    def test_a_run_that_asks_for_it_verifies_the_assets_before_any_work(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        from funsuite_bgc_np.cli import main

        sample = _tree(tmp_path)
        monkeypatch.setenv("FUNSUITE_BAKTFOLD_DIR", str(tmp_path / "no-baktfold"))
        with pytest.raises(RuntimeError, match="failed pre-flight verification") as stop:
            main(["bgc-annotate", str(sample), "--annotators=", "--structure-search", "--log-dir", str(tmp_path / "logs")])
        assert "funsuite setup --tools baktfold" in str(stop.value)
        assert not (sample / step_reports.BGC_ANNOTATE_REPORT).exists()

    def test_the_strategy_passes_the_scope_only_when_it_is_not_the_default(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        import sys

        scripts = Path(__file__).resolve().parents[1] / "workflow" / "scripts"
        sys.path.insert(0, str(scripts))
        try:
            from strategies.annotation_strategies import EnsembleAnnotationStrategy
        finally:
            sys.path.pop(0)
        seen: list[list[str]] = []
        monkeypatch.setattr("strategies.annotation_strategies.run_step_command", lambda cmd, **kwargs: seen.append(list(cmd)))
        out = tmp_path / "s" / "bgc_annotate.json"
        names = ["interproscan_ingest", "structure_search"]
        EnsembleAnnotationStrategy().annotate(tmp_path / "c.json", out, names, config={"timeout_min": 5})
        EnsembleAnnotationStrategy().annotate(tmp_path / "c.json", out, names, config={"timeout_min": 5, "structure_search_scope": "dark"})
        EnsembleAnnotationStrategy().annotate(tmp_path / "c.json", out, ["interproscan_ingest"], config={"timeout_min": 5, "structure_search_scope": "dark"})
        assert "--structure-search-scope" not in seen[0] and seen[1][-2:] == ["--structure-search-scope", "dark"] and seen[1][:-2] == seen[0]
        assert "--structure-search-scope" not in seen[2]  # the annotator is not in the list: nothing to scope
        rule = (scripts.parents[1] / "workflow" / "rules" / "bgc_annotate.smk").read_text(encoding="utf-8")
        assert "structure_search_scope=lambda wildcards: _structure_search_scope()," in rule
        script = (scripts / "run_bgc_annotate.py").read_text(encoding="utf-8")
        assert 'structure_search_scope=str(_param(params, "structure_search_scope", "all"))' in script and '"--structure-search-scope"' in script

    def test_the_shipped_config_names_the_switch_off(self):
        import yaml

        config = yaml.safe_load((Path(__file__).resolve().parents[1] / "config" / "config.yaml").read_text(encoding="utf-8"))
        assert config["bgc_annotate"]["structure_search"] == {"enabled": False, "scope": "all"}

    def test_the_web_job_record_and_command(self):
        from funsuite_bgc_np.server import pipeline_runner

        options = {
            "mining_tools": ["antismash", "consolidate"],
            "cpus": 2,
            "skip_corefinder": True,
            "skip_bigscape": False,
            "skip_mibig_blast": False,
            "starfish_sketch_merge_bp": pipeline_runner.STARFISH_DEFAULT_SKETCH_MERGE_BP,
            "icsbgc_skip_cassis": False,
            "deeppk": False,
            "chamois": False,
        }
        off = pipeline_runner.job_parameters(**options)["bgc_annotate"]
        assert "structure_search" not in off["annotators"] and off["structure_search"] == {"requested": False}
        on = pipeline_runner.job_parameters(**options, structure_search=True, structure_search_scope="dark")["bgc_annotate"]
        assert "structure_search" in on["annotators"] and "interproscan_ingest" in on["annotators"]
        record = on["structure_search"]
        assert (record["requested"], record["scope"], record["version"], record["device"], record["database_release"]) == (True, "dark", bk.BAKTFOLD_VERSION, "cpu", bk.DATABASE_VERSION)
        assert record["settings"] == TOOL_DEFAULTS["structure_search"] and record["settings"] is not TOOL_DEFAULTS["structure_search"]
        assert set(record["label_tables"]) == {"interpro", "pfam", "rule_version"}
        command = pipeline_runner.bgc_annotate_command(Path("/py"), Path("/c.json"), Path("/s"), Path("/l"), 2, on["annotators"], structure_search_scope="dark")
        assert command[-2:] == ["--structure-search-scope", "dark"] and command[-3].startswith("--annotators=") and "structure_search" in command[-3].split(",")
        default = pipeline_runner.bgc_annotate_command(Path("/py"), Path("/c.json"), Path("/s"), Path("/l"), 2, on["annotators"])
        assert "--structure-search-scope" not in default and "structure_search" in default[-1].split(",")
