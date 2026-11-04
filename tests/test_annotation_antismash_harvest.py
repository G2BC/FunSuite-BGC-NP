"""BGC Annotate: the antiSMASH harvest (T267; ``docs/bgc_annotate.md`` §4.1, §5, §7 and "The antiSMASH harvest").

The annotator ``antismash_harvest`` turns every module output of the BGC Mining antiSMASH run into evidence rows and
runs no tool. These tests read a trimmed real 13-toggle antiSMASH 8.0.4 JSON
(``tests/fixtures/annotation/antismash_harvest/``, README there) inside a synthetic results tree whose consolidated
BGCs hold its genes, and check: every module key of the fixture is mapped (coverage 100 %), the rows and their levels
follow spec §5 and P15, genome-wide results on other genes are counted and not ingested, the TFBS finder's hits are
counted and never a row (T370, decision 42: every PWM is bacterial), content the map does not know is kept as
``antismash_other``, a re-harvest adds nothing, and the workflow and web wiring.
"""

from __future__ import annotations

import copy
import csv
import json
from pathlib import Path
from typing import Any

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np import step_reports
from funsuite_bgc_np.annotation_contract import BGC_EVIDENCE_COLUMNS, GENE_EVIDENCE_COLUMNS, sequence_key, vocabulary
from funsuite_bgc_np.bgc_annotate import ANNOTATORS, annotators_for_bgc_mining, default_annotator_names, load_scope, run_bgc_annotate
from funsuite_bgc_np.bgc_annotate.antismash_harvest import (
    ANNOTATOR,
    HARVEST_VERSION,
    SNIPPET_CHARS,
    AntismashHarvest,
    harvest_map,
    parse_harvest_map,
)
from funsuite_bgc_np.consolidation.models import AnnotationEvidence, BgcAnnotateReport

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "annotation" / "antismash_harvest" / "NC_007199.1.json"
COMMON_SMK = REPO_ROOT / "workflow" / "rules" / "common.smk"
SAMPLE = "NC_007199.1"

#: The consolidated BGCs of the test tree: their genes and the antiSMASH regions the consolidated report links them to.
#: BGC_D holds two genes of regions 2 and 3 but no region (a FunBGCeX-only BGC): gene rows only.
BGCS: dict[str, tuple[list[str], list[str]]] = {
    "BGC_A": (["AFUA_6G00260", "AFUA_6G00290", "AFUA_6G00440", "AFUA_6G00460"], ["region001"]),
    "BGC_B": (["AFUA_6G09610", "AFUA_6G09770"], ["region004"]),
    "BGC_C": (["AFUA_6G13930", "AFUA_6G13950"], ["region006"]),
    "BGC_D": (["AFUA_6G03470", "AFUA_6G08460"], []),
}
#: The 22 modules antiSMASH 8.0.4 wrote with the 13 analysis toggles on a fungal record (all but the sideloader).
FIXTURE_MODULES = {
    "antismash.detection.cassis",
    "antismash.detection.cluster_hmmer",
    "antismash.detection.full_hmmer",
    "antismash.detection.genefunctions",
    "antismash.detection.hmm_detection",
    "antismash.detection.nrps_pks_domains",
    "antismash.detection.tigrfam",
    "antismash.modules.active_site_finder",
    "antismash.modules.cluster_compare",
    "antismash.modules.clusterblast",
    "antismash.modules.lanthipeptides",
    "antismash.modules.lassopeptides",
    "antismash.modules.nrps_pks",
    "antismash.modules.pfam2go",
    "antismash.modules.rrefinder",
    "antismash.modules.sactipeptides",
    "antismash.modules.smcog_trees",
    "antismash.modules.t2pks",
    "antismash.modules.terpene",
    "antismash.modules.tfbs_finder",
    "antismash.modules.thiopeptides",
    "antismash.modules.tta",
}
#: Every module antiSMASH 8.0.4 has (``antismash/detection`` and ``antismash/modules`` of the release, read in the
#: ``funsuite-antismash`` env on 2026-10-20): the fixture's and the sideloader, which FunSuite never runs.
ANTISMASH_804_MODULES = FIXTURE_MODULES | {"antismash.detection.sideloader"}
#: The module read and not ingested (T370, decision 42): antiSMASH 8.0.4's TFBS finder, whose PWMs are all bacterial.
TFBS = "antismash.modules.tfbs_finder"


def _fixture() -> dict[str, Any]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _translations(data: dict[str, Any]) -> dict[str, str]:
    return {
        f["qualifiers"]["locus_tag"][0]: f["qualifiers"]["translation"][0]
        for f in data["records"][0]["features"]
        if f["type"] == "CDS"
    }


def _tree(root: Path, data: dict[str, Any] | None = None, *, antismash: bool = True, translations: dict[str, str] | None = None) -> Path:
    """A results tree: ``antismash/NC_007199.1.json`` (the fixture, or ``data``) and the BGC Mining report and GenBank
    of :data:`BGCS`. The genes sit at synthetic coordinates (the harvest ties them by locus tag and sequence key, not by
    position) and carry the JSON's translations (``translations`` overrides some)."""
    data = data if data is not None else _fixture()
    sample = root / SAMPLE
    (sample / "consolidated").mkdir(parents=True, exist_ok=True)
    if antismash:
        (sample / "antismash").mkdir()
        (sample / "antismash" / f"{SAMPLE}.json").write_text(json.dumps(data), encoding="utf-8")
    proteins = {**_translations(data), **(translations or {})}
    where: dict[str, tuple[int, int]] = {}
    features = []
    for number, tag in enumerate(sorted({tag for tags, _ in BGCS.values() for tag in tags})):
        start = 100 * number
        where[tag] = (start + 1, start + 30)
        features.append(
            SeqFeature(FeatureLocation(start, start + 30, strand=1), type="CDS", qualifiers={"locus_tag": [tag], "translation": [proteins[tag]]})
        )
    record = SeqRecord(Seq("N" * (100 * len(where) + 50)), id=SAMPLE, name="NC_007199", description="test", features=features)
    record.annotations["molecule_type"] = "DNA"
    SeqIO.write([record], str(sample / step_reports.BGC_MINING_GENBANK), "genbank")
    report = {
        "sample_id": SAMPLE,
        "created_at": "2026-10-20T00:00:00Z",
        "bgcs": [
            {
                "consolidated_id": bgc_id,
                "scaffold": SAMPLE,
                "consensus_class": "NRPS",
                "consensus_tier": "Low",
                "max_start": min(where[tag][0] for tag in tags),
                "max_end": max(where[tag][1] for tag in tags),
                "genes": [{"locus_tag": tag, "start": where[tag][0], "end": where[tag][1], "strand": 1} for tag in tags],
                # the core extent (T443 part b): all the BGC's genes, one run. The label rule's query-coverage floor reads it (T503), so
                # the ratios of these tests are the envelope's
                "core": {
                    "method": "funsuite-heuristic:core-extent", "rule_version": "1:k2g2b1", "status": "defined",
                    "start": min(where[tag][0] for tag in tags), "end": max(where[tag][1] for tag in tags), "gene_count": len(tags),
                    "runs": [{"start": min(where[tag][0] for tag in tags), "end": max(where[tag][1] for tag in tags), "genes": list(tags)}],
                },
                "tool_predictions": [
                    {"tool_name": "antiSMASH_8", "original_id": region, "raw_class": "NRPS", "start": 1, "end": 2} for region in regions
                ]
                + [{"tool_name": "FunBGCeX", "original_id": "BGC1", "raw_class": "NRPS", "start": 1, "end": 2}],
                "mobilome": {},
            }
            for bgc_id, (tags, regions) in BGCS.items()
        ],
        "metadata": {"tool_runs": {"antiSMASH_8": {"predictions": 6, "notes": []}} if antismash else {}},
    }
    (sample / step_reports.BGC_MINING_REPORT).write_text(json.dumps(report), encoding="utf-8")
    return sample


def _run(sample: Path) -> BgcAnnotateReport:
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [AntismashHarvest()], cpus=2)


def _table(sample: Path, bgc: bool = False) -> list[dict[str, str]]:
    path = sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR, bgc=bgc)
    csv.field_size_limit(10**8)
    with open(path, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def _summary(report: BgcAnnotateReport) -> dict[str, Any]:
    return report.metadata["annotator_summaries"][ANNOTATOR]


@pytest.fixture(scope="module")
def harvested(tmp_path_factory) -> tuple[Path, BgcAnnotateReport]:
    sample = _tree(tmp_path_factory.mktemp("harvest"))
    return sample, _run(sample)


# --------------------------------------------------------------------------- the map (card step 0-2)


class TestTheMap:
    def test_every_module_of_antismash_8_0_4_is_mapped_and_the_fixture_holds_the_13_toggle_set(self):
        assert set(harvest_map().modules) == ANTISMASH_804_MODULES
        assert set(_fixture()["records"][0]["modules"]) == FIXTURE_MODULES
        assert harvest_map().antismash_version == _fixture()["version"] == "8.0.4"

    def test_every_feature_type_the_vocabulary_gives_the_harvest_has_a_source_in_the_map(self):
        mapped = {
            part["feature_type"]
            for module in harvest_map().modules.values()
            for part in (module.get("parts") or {}).values()
            if not part["feature_type"].startswith("by ")
        }
        mapped |= {tool["feature_type"] for tool in harvest_map().genefunction_tools.values()}
        mapped |= {spec["feature_type"] for spec in harvest_map().cds_qualifiers.values() if spec.get("feature_type")}
        mapped |= {"antismash_other"}  # the fallback of every key the map does not know
        owned = {
            name
            for name, entry in vocabulary().feature_types.items()
            if any(e.annotator == ANNOTATOR for e in entry.emitters) and not entry.retired
        }
        # Declared by the vocabulary before the card that writes it (T677 + T689, 1.24.0): T690 adds `bacterial_amr_model_hit` to the map and DELETES this exemption
        declared_before_the_map = {"bacterial_amr_model_hit"}
        assert declared_before_the_map <= owned and not declared_before_the_map & mapped
        assert mapped == owned - declared_before_the_map
        # the one feature type of the harvest that is retired: no part of the map names it (T370)
        # (resistance_candidate, retired by T689, was never the harvest's: it had no annotator)
        assert {name for name, entry in vocabulary().feature_types.items() if entry.retired and any(e.annotator == ANNOTATOR for e in entry.emitters)} == {"antismash_tfbs"}
        assert "antismash_tfbs" not in mapped

    def test_the_levels_follow_spec_section_5_and_p15(self):
        hmap = harvest_map()
        # domain-level calls are E3
        for module, part in [
            ("antismash.detection.hmm_detection", "rule_profile_hit"),
            ("antismash.detection.nrps_pks_domains", "domain"),
            ("antismash.detection.cluster_hmmer", "pfam_hit"),
            ("antismash.detection.full_hmmer", "pfam_hit"),
            ("antismash.detection.tigrfam", "tigrfam_hit"),
            ("antismash.modules.terpene", "terpene_domain"),
        ]:
            assert hmap.part(module, part)[1] == "E3", (module, part)
        # bacterial-trained predictions are E4 (A-domain and AT specificity, KR stereochemistry, T2PKS, RRE, smCOG, Resfams)
        for module, part in [
            ("antismash.modules.nrps_pks", "domain_prediction"),
            ("antismash.modules.t2pks", "protocluster_prediction"),
            ("antismash.modules.rrefinder", "rre_hit"),
        ]:
            assert hmap.part(module, part)[1] == "E4", (module, part)
        assert hmap.genefunction_tools["smcogs"]["level_hint"] == hmap.genefunction_tools["resist"]["level_hint"] == "E4"
        # TTA is E5 and never a role (P15)
        assert hmap.part("antismash.modules.tta", "tta_codon") == ("antismash_tta", "E5")
        # TFBS is read and not ingested (T370, decision 42): no part, a reason that says the PWMs are bacterial
        tfbs = hmap.modules[TFBS]
        assert tfbs["status"] == "not_ingested" and "parts" not in tfbs and "bacterial" in tfbs["reason"]
        assert vocabulary().feature_types["antismash_tfbs"].retired == "T370"
        assert HARVEST_VERSION == "6" and hmap.map_version == "1.2.0"

    @pytest.mark.parametrize(
        ("mutate", "says"),
        [
            (lambda raw: raw["modules"]["antismash.modules.tta"]["parts"]["tta_codon"].update(feature_type="domain"), "does not emit"),
            (lambda raw: raw["modules"]["antismash.modules.tta"]["parts"]["tta_codon"].update(level_hint="T5"), "not one of E1-E5"),
            (lambda raw: raw["genefunction_tools"]["smcogs"].update(feature_type="ref_hit"), "does not emit"),
            (lambda raw: raw["modules"]["antismash.modules.tta"].update(status="maybe"), "status"),
            (lambda raw: raw["modules"]["antismash.modules.tta"]["parts"]["tta_codon"].update(feature_type="antismash_tfbs"), "T370 retired"),
            (lambda raw: raw["modules"][TFBS].pop("reason"), "states its reason"),
            (lambda raw: raw["modules"][TFBS].update(parts={"binding_site": {"feature_type": "antismash_other", "level_hint": "E5"}}), "maps no part"),
        ],
    )
    def test_a_broken_map_is_refused(self, mutate, says: str):
        import yaml
        from importlib import resources

        raw = yaml.safe_load(resources.files("funsuite_bgc_np.bgc_annotate").joinpath("antismash_module_map.yaml").read_text())
        mutate(raw)
        with pytest.raises(ValueError, match=says):
            parse_harvest_map(raw, "0" * 64)


@pytest.mark.integration
def test_every_pwm_of_the_installed_tfbs_finder_is_bacterial_as_the_map_says():
    """T370: the map's reason, against antiSMASH 8.0.4's own matrix file in the env ``FUNSUITE_ANTISMASH_ENV`` names (read,
    never imported: antiSMASH cannot be imported inside pytest). Its TFBS finder reads this one file (``PWM_PATH``,
    ``run_on_record`` passes no taxon); its 50 matrices carry 24 species strings, every one a bacterium's."""
    import os

    raw = os.environ.get("FUNSUITE_ANTISMASH_ENV")
    if not raw:
        pytest.skip("FUNSUITE_ANTISMASH_ENV is not set (a funsuite setup environment is needed)")
    prefix = Path(raw).expanduser()
    prefix = prefix.parent if prefix.name == "bin" else prefix
    files = sorted(prefix.glob("lib/python3*/site-packages/antismash/modules/tfbs_finder/data/PWMs.json"))
    if not files:
        pytest.skip(f"no antismash/modules/tfbs_finder/data/PWMs.json below {prefix}")
    species = {entry["species"] for entry in json.loads(files[0].read_text(encoding="utf-8")).values()}
    bacteria = ("Streptomyces", "Escherichia", "Pseudomonas", "Mycobacterium", "Caulobacter", "Geobacter", "Bacillus",
                "Streptococcus", "Corynebacterium", "Lactococcus", "Shewanella", "Vibrio", "Listeria", "Salmonella")
    assert len(json.loads(files[0].read_text(encoding="utf-8"))) == 50
    assert all(name.startswith(bacteria) for name in species), sorted(species)


# --------------------------------------------------------------------------- the harvest of the real fixture


class TestTheHarvest:
    def test_it_runs_no_tool_and_records_the_run(self, harvested):
        _sample, report = harvested
        assert report.status == "annotated"
        run = report.tool_runs[0]
        assert (run.annotator, run.tool, run.tool_version, run.version_source, run.status) == (ANNOTATOR, "antiSMASH", "8.0.4", "live", "done")
        assert run.command == [] and run.inputs == ["antismash/NC_007199.1.json"]
        assert (run.keys_searched, run.keys_with_rows) == (10, 10)
        databases = {database.name: (database.version, database.version_source) for database in run.databases}
        assert databases["Pfam-A"] == ("35.0", "live") and databases["MIBiG"] == ("4.0", "live")
        assert databases["TIGRFAMs"] == ("antismash-8.0.4", "pinned") and databases["Resfams"] == ("antismash-8.0.4", "pinned")
        assert report.bgc_annotate_warnings == []

    def test_every_key_of_the_json_is_mapped_coverage_100_percent(self, harvested):
        _sample, report = harvested
        summary = _summary(report)
        assert summary["coverage"] == {
            "module_keys": 22,
            "harvested": 21,
            "not_ingested": 1,
            "antismash_other": 0,
            "modules_kept_as_other": [],
            "modules_not_ingested": [TFBS],
            "percent": 100.0,
        }
        keys = summary["keys"]
        assert {name for name, entry in keys["modules"].items() if entry["status"] == "harvested"} == FIXTURE_MODULES - {TFBS}
        assert keys["modules"][TFBS]["status"] == "not_ingested" and keys["modules"][TFBS]["feature_types"] == []
        assert keys["modules"][TFBS]["reason"].startswith("every position weight matrix of antiSMASH 8.0.4's TFBS finder")
        assert keys["modules"]["antismash.detection.sideloader"]["status"] == "absent"
        allowed = {"harvested", "projection", "identity", "input", "step1", "run_metadata", "antismash_created_cds"}
        for section in ("cds_qualifiers", "feature_types", "record_keys", "top_level_keys"):
            assert {entry["status"] for entry in keys[section].values()} <= allowed, section
        assert keys["cds_qualifiers"]["gene_kind"]["status"] == "harvested"
        assert keys["cds_qualifiers"]["EC_number"]["status"] == "input"  # the input's own note: never read (decision 34)
        assert keys["cds_qualifiers"]["sec_met_domain"]["status"] == "projection"

    def test_the_rows_per_feature_type(self, harvested):
        _sample, report = harvested
        counts = {name: (entry["gene_rows"], entry["genes"], entry["bgc_rows"], entry["bgcs"]) for name, entry in _summary(report)["rows_by_feature_type"].items()}
        assert counts == EXPECTED_ROWS

    def test_the_tables_are_the_contract_and_lead_with_the_identity(self, harvested):
        sample, _report = harvested
        genes, bgcs = _table(sample), _table(sample, bgc=True)
        assert list(genes[0]) == list(GENE_EVIDENCE_COLUMNS) and list(bgcs[0]) == list(BGC_EVIDENCE_COLUMNS)
        tags = {tag for tags, _ in BGCS.values() for tag in tags}
        assert {row["locus_tag"] for row in genes} <= tags
        for row in genes + bgcs:
            # the active-site finder's residue checks are a rule on antiSMASH's output (T534): its own method and evidence class
            asf = row["feature_type"] == "integrity_status"
            assert row["method"] == ("upstream:antismash-asf@8.0.4" if asf else "upstream:antiSMASH@8.0.4")
            assert row["tool"] == "antiSMASH" and row["annotator"] == ANNOTATOR
            assert row["evidence_class"] == (
                "rule_based_inference" if asf else "genomic_context" if row["feature_type"] == "cassis_motif" else "imported_tool_output"
            )
        # a gene row's positions are on the protein, 1-based inclusive (antiSMASH's 0-based slice plus 1)
        kind = next(r for r in genes if r["locus_tag"] == "AFUA_6G00460" and r["feature_type"] == "antismash_terpene_domain")
        assert (kind["feature_id"], kind["q_start"], kind["q_end"]) == ("TS_Pyr4", "26", "246")
        # Pfam: one row per accession and position, the two hmmer sources merged; Pfam2GO on it
        pfam = [r for r in genes if r["locus_tag"] == "AFUA_6G00260" and r["feature_type"] == "antismash_pfam"]
        assert {r["feature_id"] for r in pfam} == {"PF02666", "PF12588"}
        assert all(json.loads(r["qualifiers"])["sources"] == ["clusterhmmer", "fullhmmer"] for r in pfam)
        assert all(r["db_name"] == "Pfam-A" and r["db_version"] == "35.0" for r in pfam)
        go = {r["feature_id"] for r in genes if r["locus_tag"] == "AFUA_6G00260" and r["feature_type"] == "antismash_go"}
        assert {"GO:0004609", "GO:0008654"} <= go

    def test_the_levels_of_the_rows(self, harvested):
        sample, _report = harvested
        genes, bgcs = _table(sample), _table(sample, bgc=True)
        by = {(r["feature_type"], r["feature_id"].split(":")[0]): r["level_hint"] for r in genes}
        assert by[("antismash_nrps_pks_domain", "AMP-binding")] == "E3"  # the domain call
        assert by[("antismash_nrps_pks_domain", "consensus")] == "E4"  # A-domain specificity (P15)
        assert by[("antismash_nrps_pks_domain", "kr_stereochem")] == "E4"
        assert by[("antismash_smcog", "SMCOG1019")] == "E4" and by[("antismash_gene_function", "ABC_efflux")] == "E4"
        assert by[("miner_core_call", "antiSMASH")] == "E3"
        kinds = {r["locus_tag"]: r["level_hint"] for r in genes if r["feature_type"] == "antismash_gene_kind"}
        assert kinds["AFUA_6G00460"] == "E3"  # biosynthetic: a rule-based core
        assert kinds["AFUA_6G00290"] == "E4"  # biosynthetic-additional from its smCOG only
        # the TFBS finder gives no row (T370)
        assert not [r for r in genes + bgcs if r["feature_type"] == "antismash_tfbs" or r["feature_id"].startswith(TFBS)]

    def test_the_tfbs_hits_are_counted_and_not_ingested(self, harvested):
        """T370 (decision 42): the fixture's nine TFBS hits (three in each of regions 1, 4 and 6, the three regions the
        test BGCs hold) were nine BGC rows before; now the summary counts them and says why, and no table holds one."""
        sample, report = harvested
        assert _summary(report)["modules"][TFBS] == {"gene_rows": 0, "outside_scope": 0, "bgc_rows": 0, "unlinked": 0, "not_ingested": 9}
        assert "antismash_tfbs" not in _summary(report)["rows_by_feature_type"]
        assert not any("tfbs" in w.message.lower() for w in report.bgc_annotate_warnings)

    def test_tfbs_hits_of_an_unknown_shape_are_a_warning_and_no_row(self, tmp_path):
        data = _fixture()
        data["records"][0]["modules"][TFBS]["hits_by_region"] = [{"name": "DasR"}]
        sample = _tree(tmp_path, data)
        report = _run(sample)
        assert _summary(report)["modules"][TFBS]["not_ingested"] == 0
        assert any("TFBS hits of an unknown shape" in w.message for w in report.bgc_annotate_warnings)
        assert not [r for r in _table(sample, bgc=True) if r["feature_type"] in ("antismash_tfbs", "antismash_other")]

    def test_genome_wide_results_on_other_genes_are_counted_not_ingested(self, harvested):
        sample, report = harvested
        modules = _summary(report)["modules"]
        assert modules["antismash.detection.full_hmmer"]["outside_scope"] > 0  # AFUA_6G00100 and AFUA_6G00110
        assert not {"AFUA_6G00100", "AFUA_6G00110"} & {r["locus_tag"] for r in _table(sample)}

    def test_region_results_reach_the_bgcs_the_consolidated_report_links_and_only_them(self, harvested):
        sample, _report = harvested
        bgcs = _table(sample, bgc=True)
        assert {r["bgc_id"] for r in bgcs} == {"BGC_A", "BGC_B", "BGC_C"}  # BGC_D holds no antiSMASH region
        kcb = [r for r in bgcs if r["feature_type"] == "mibig_similarity" and r["feature_id"].startswith("knownclusterblast:")]
        assert kcb and {json.loads(r["qualifiers"])["regions"][0] for r in kcb} <= {"region004", "region006"}
        cassis = [r for r in bgcs if r["feature_type"] == "cassis_motif"]
        assert {r["bgc_id"] for r in cassis} == {"BGC_A", "BGC_B", "BGC_C"}
        first = next(r for r in cassis if r["feature_id"] == "cassis:AFUA_6G00460")
        assert (first["q_start"], first["q_end"]) == ("75194", "124652")  # antiSMASH's [<75193:>124652], 1-based

    def test_a_knownclusterblast_row_carries_the_coverage_metrics_the_one_to_one_similarity_and_the_eligibility(self, harvested):
        """T479 (decisions 56, 58): beside antiSMASH's unchanged similarity and score, each KnownClusterBlast row says how big
        its reference is, how much of the BGC it paired and whether it may name the BGC. The pairs count for a BGC only on its
        own genes: BGC_B holds AFUA_6G09610 and AFUA_6G09770, so the sesterfisherol reference (2 genes, both hit by the
        region) pairs one gene of BGC_B."""
        sample, _report = harvested
        rows = {
            (r["bgc_id"], r["feature_id"]): json.loads(r["qualifiers"])
            for r in _table(sample, bgc=True)
            if r["feature_type"] == "mibig_similarity" and r["feature_id"].startswith("knownclusterblast:")
        }
        sester = rows[("BGC_B", "knownclusterblast:BGC0002162.3")]
        assert sester["similarity"] == 100 and sester["score"] == 8 and sester["hits"] == 2  # antiSMASH's own numbers stand
        assert (sester["ref_genes_total"], sester["ref_genes_hit"], sester["ref_genes_matched"]) == (2, 1, 1)
        assert (sester["query_genes_hit"], sester["query_genes_in_bgc"], sester["query_gene_coverage"]) == (1, 2, 0.5)
        assert (sester["similarity_one_to_one"], sester["overcount"], sester["pairs_outside_bgc"]) == (50, 0, 1)
        assert sester["label_eligible"] is False and sester["label_reason"] == "weak_small_reference"
        assert "reference_below_min_genes" in sester["label_failed"] and sester["known_cluster"] == "weak_similarity"
        assert sester["derived_by"]["eligibility"] == "funsuite-heuristic:mibig-label-eligibility"
        # T615: every ranked reference carries its collinearity too, over the BGC's own genes (one matched gene: no order to measure)
        assert sester["derived_by"]["collinearity"] == "funsuite-heuristic:curated-collinearity"
        assert sester["collinearity"]["method"] == "funsuite-heuristic:curated-collinearity" and sester["collinearity"]["pairs"] == 1
        assert sester["collinearity"]["kendall_tau"] is None and "at least" in sester["collinearity"]["reason"]
        assert sester["collinearity"]["query_span_genes"] == 1
        pyripyropene = rows[("BGC_C", "knownclusterblast:BGC0000129.3")]
        assert (pyripyropene["ref_genes_total"], pyripyropene["query_genes_hit"], pyripyropene["query_genes_in_bgc"]) == (9, 2, 2)
        assert pyripyropene["label_eligible"] is False  # 2 of 9 reference genes
        assert {key for key in pyripyropene if key.startswith("label_")} >= {"label_eligible", "label_reason", "label_failed", "label_flags"}
        compare = [
            json.loads(r["qualifiers"]) for r in _table(sample, bgc=True)
            if r["feature_type"] == "mibig_similarity" and r["feature_id"].startswith("clustercompare:")
        ]
        assert compare and not any("label_eligible" in q for q in compare)  # a ClusterCompare score is another number

    def test_the_report_validates_and_merges_into_the_dataset(self, harvested):
        sample, report = harvested
        BgcAnnotateReport.model_validate_json((sample / step_reports.BGC_ANNOTATE_REPORT).read_text(encoding="utf-8"))
        from funsuite_bgc_np.server.pipeline_runner import merge_step_reports

        data = json.loads((sample / step_reports.BGC_MINING_REPORT).read_text(encoding="utf-8"))
        merge_step_reports(data, sample, bgc_annotate_json_path=sample / step_reports.BGC_ANNOTATE_REPORT)
        for row in _table(sample) + _table(sample, bgc=True):
            AnnotationEvidence.create(**{k: v for k, v in _typed(row).items() if k != "evidence_id"})

    def test_a_re_harvest_of_an_unchanged_json_adds_nothing(self, tmp_path):
        sample = _tree(tmp_path)
        _run(sample)
        tables = [sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR, bgc=bgc) for bgc in (False, True)]
        before = [path.read_bytes() for path in tables]
        report = _run(sample)
        assert [path.read_bytes() for path in tables] == before
        cache = report.metadata["cache"][ANNOTATOR]
        assert cache["chunks_run"] == 0 and cache["proteins_searched_now"] == 0
        # the summary is made again from the JSON on every run, from the cache too
        assert _summary(report)["coverage"]["percent"] == 100.0


def _typed(row: dict[str, str]) -> dict[str, Any]:
    """A TSV row back as the model's fields (the empty cell is null)."""
    out: dict[str, Any] = {}
    for key, value in row.items():
        if value == "":
            out[key] = None if key not in ("bgc_ids", "qualifiers") else ([] if key == "bgc_ids" else {})
        elif key in ("q_start", "q_end"):
            out[key] = int(value)
        elif key in ("score", "evalue", "identity", "q_coverage", "t_coverage"):
            out[key] = float(value)
        elif key == "bgc_ids":
            out[key] = value.split(";")
        elif key == "qualifiers":
            out[key] = json.loads(value)
        else:
            out[key] = value
    return out


#: The rows of the fixture per feature type: (gene rows, genes, BGC rows, BGCs). The BGC rows: two ranked references per
#: region and search (ClusterBlast 3 x 2; KnownClusterBlast 2 + 2, region 1 has none; ClusterCompare 3 regions x 2 modes
#: x 2), the CASSIS predictions of the kept anchors, the NRPS/PKS candidate-cluster predictions (regions 4 and 6) and the
#: terpene products (GFPP, cyclic_polyketide_sesquiterpenoid). The three TFBS hits per region give no row (T370).
EXPECTED_ROWS: dict[str, tuple[int, int, int, int]] = {
    "antismash_active_site": (5, 2, 0, 0),
    "antismash_bgc_prediction": (0, 0, 5, 2),
    "antismash_clusterblast": (0, 0, 6, 3),
    "antismash_domain": (11, 5, 0, 0),
    "antismash_gene_function": (1, 1, 0, 0),
    "antismash_gene_kind": (8, 8, 0, 0),
    "antismash_go": (18, 7, 0, 0),
    "antismash_nrps_pks_domain": (32, 3, 0, 0),
    "antismash_pfam": (23, 8, 0, 0),
    "antismash_smcog": (6, 6, 0, 0),
    "antismash_terpene_domain": (3, 3, 0, 0),
    "antismash_tigrfam": (1, 1, 0, 0),
    "cassis_motif": (0, 0, 5, 3),
    "integrity_status": (4, 1, 0, 0),  # T534: the active-site finder's residue checks of AFUA_6G13930's KS, AT, DH and KR (the P450 checks are not ingested)
    "mibig_similarity": (0, 0, 16, 3),
    "miner_core_call": (5, 5, 0, 0),
}


# --------------------------------------------------------------------------- what the map does not know


class TestNothingIsDropped:
    def test_a_module_the_map_does_not_know_is_kept_as_antismash_other_with_a_warning(self, tmp_path):
        data = _fixture()
        data["records"][0]["modules"]["antismash.modules.future_analysis"] = {"record_id": SAMPLE, "results": ["x" * 5000]}
        sample = _tree(tmp_path, data)
        report = _run(sample)
        other = [r for r in _table(sample, bgc=True) if r["feature_type"] == "antismash_other"]
        assert {r["bgc_id"] for r in other} == set(BGCS)  # every consolidated BGC of the record
        qualifiers = json.loads(other[0]["qualifiers"])
        assert qualifiers["path"].endswith("modules[antismash.modules.future_analysis]") and len(qualifiers["snippet"]) == SNIPPET_CHARS
        assert {r["level_hint"] for r in other} == {"E5"}
        assert any("antismash.modules.future_analysis" in w.message for w in report.bgc_annotate_warnings)
        coverage = _summary(report)["coverage"]
        assert coverage["module_keys"] == 23 and coverage["antismash_other"] == 1 and coverage["percent"] == 100.0

    def test_a_genefunctions_tool_the_map_does_not_know_gives_gene_rows_of_antismash_other(self, tmp_path):
        data = _fixture()
        tools = data["records"][0]["modules"]["antismash.detection.genefunctions"]["tools"]
        tools["newtool"] = {"tool": "newtool", "best_hits": {"AFUA_6G00460": {"query_id": "AFUA_6G00460", "reference_id": "NEW1"}}}
        sample = _tree(tmp_path, data)
        report = _run(sample)
        other = [r for r in _table(sample) if r["feature_type"] == "antismash_other"]
        assert [r["locus_tag"] for r in other] == ["AFUA_6G00460"]
        assert any("genefunctions tool the harvest map does not know" in w.message for w in report.bgc_annotate_warnings)

    def test_the_bacterial_modules_are_read_when_they_emit(self, tmp_path):
        """No fungal run of the fixture's host emits RiPP, RRE, T2PKS or TTA output; their readers follow antiSMASH
        8.0.4's ``to_json`` (Prepeptide, RRE hits by CDS, T2PKS protocluster predictions, TTA codon starts)."""
        data = _fixture()
        modules = data["records"][0]["modules"]
        modules["antismash.modules.lanthipeptides"]["motifs"] = {
            "AFUA_6G00460": [{"core": "ITSISLCTPGCKTGALMGCNMKTATCNCSIHVSK", "leader": "MSTK", "peptide_class": "lanthipeptide", "score": 31.0, "locus_tag": "AFUA_6G00460"}]
        }
        modules["antismash.modules.rrefinder"]["hits_by_cds"] = {"AFUA_6G00290": [{"hit_id": "Lanthipeptide_RRE", "query_start": 10, "query_end": 80, "bitscore": 30.0, "evalue": 1e-5}]}
        modules["antismash.modules.t2pks"]["protocluster_predictions"] = {"1": {"starter_units": [["acetyl-CoA", 10.0, 1e-5]]}}
        start = 118486 + 6  # inside the first exon of AFUA_6G00460 ([118486:118698](-))
        modules["antismash.modules.tta"]["TTA codons"] = [{"start": start, "strand": -1}]
        sample = _tree(tmp_path, data)
        _run(sample)
        genes, bgcs = _table(sample), _table(sample, bgc=True)
        ripp = next(r for r in genes if r["feature_type"] == "antismash_ripp_precursor")
        assert ripp["locus_tag"] == "AFUA_6G00460" and ripp["level_hint"] == "E4"
        rre = next(r for r in genes if r["feature_type"] == "antismash_rre")
        assert (rre["locus_tag"], rre["q_start"], rre["q_end"], rre["level_hint"]) == ("AFUA_6G00290", "11", "80", "E4")
        tta = next(r for r in genes if r["feature_type"] == "antismash_tta")
        assert (tta["locus_tag"], tta["feature_id"], tta["level_hint"]) == ("AFUA_6G00460", f"TTA:{start + 1}", "E5")
        t2pks = next(r for r in bgcs if r["feature_type"] == "antismash_bgc_prediction" and r["feature_id"].startswith("t2pks:"))
        assert t2pks["bgc_id"] == "BGC_A" and t2pks["level_hint"] == "E4"


# --------------------------------------------------------------------------- inputs that are missing or disagree


class TestTheInput:
    def test_a_sample_whose_bgc_mining_ran_no_antismash_fails_saying_why(self, tmp_path):
        sample = _tree(tmp_path, antismash=False)
        report = _run(sample)
        run = report.tool_runs[0]
        assert report.status == "no_annotator_run" and run.status == "failed"
        assert "antiSMASH was not part of this sample's BGC Mining run" in run.reason
        assert not (sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).exists()

    def test_a_gene_with_another_translation_gets_no_row_and_a_warning(self, tmp_path):
        sample = _tree(tmp_path, translations={"AFUA_6G03470": "MKLPQRST"})
        report = _run(sample)
        assert "AFUA_6G03470" not in {r["locus_tag"] for r in _table(sample)}
        assert _summary(report)["genes_with_another_translation"] == ["AFUA_6G03470"]
        assert any("another translation" in w.message for w in report.bgc_annotate_warnings)

    def test_a_scope_change_runs_the_harvest_again(self, tmp_path):
        sample = _tree(tmp_path)
        first = _run(sample).metadata["cache"][ANNOTATOR]["cache_key"]
        report = json.loads((sample / step_reports.BGC_MINING_REPORT).read_text())
        report["bgcs"][0]["tool_predictions"] = []
        (sample / step_reports.BGC_MINING_REPORT).write_text(json.dumps(report))
        assert _run(sample).metadata["cache"][ANNOTATOR]["cache_key"] != first

    def test_a_change_of_a_core_extent_runs_the_harvest_again_and_moves_the_coverage_denominator(self, tmp_path):
        """T503: the KnownClusterBlast rows' query-coverage floor is read over the genes of the BGC's core extent, so the extent is part of the
        scope: a smaller core gives the same pairs a bigger share, and the rows say the basis they were judged on."""
        sample = _tree(tmp_path)
        first = _run(sample)
        key = first.metadata["cache"][ANNOTATOR]["cache_key"]
        before = {
            (r["bgc_id"], r["feature_id"]): json.loads(r["qualifiers"])
            for r in _table(sample, bgc=True)
            if r["feature_type"] == "mibig_similarity" and r["feature_id"].startswith("knownclusterblast:")
        }
        assert before and {q["query_coverage_basis"] for q in before.values()} == {"core"}
        report = json.loads((sample / step_reports.BGC_MINING_REPORT).read_text())
        bgc = next(b for b in report["bgcs"] if b["consolidated_id"] == "BGC_C")
        kept = bgc["core"]["runs"][0]["genes"][:1]
        bgc["core"].update(runs=[{**bgc["core"]["runs"][0], "genes": kept}], gene_count=1)
        (sample / step_reports.BGC_MINING_REPORT).write_text(json.dumps(report))
        second = _run(sample)
        assert second.metadata["cache"][ANNOTATOR]["cache_key"] != key
        after = {
            (r["bgc_id"], r["feature_id"]): json.loads(r["qualifiers"])
            for r in _table(sample, bgc=True)
            if r["feature_type"] == "mibig_similarity" and r["feature_id"].startswith("knownclusterblast:")
        }
        row = after[("BGC_C", "knownclusterblast:BGC0000129.3")]
        assert row["query_genes_in_core"] == 1 and row["query_genes_in_bgc"] == 2
        assert before[("BGC_C", "knownclusterblast:BGC0000129.3")]["query_genes_in_core"] == 2

    def test_a_bgc_whose_report_records_no_core_extent_is_not_judged_on_its_envelope(self, tmp_path):
        sample = _tree(tmp_path)
        report = json.loads((sample / step_reports.BGC_MINING_REPORT).read_text())
        for bgc in report["bgcs"]:
            bgc.pop("core")
        (sample / step_reports.BGC_MINING_REPORT).write_text(json.dumps(report))
        _run(sample)
        rows = [
            json.loads(r["qualifiers"])
            for r in _table(sample, bgc=True)
            if r["feature_type"] == "mibig_similarity" and r["feature_id"].startswith("knownclusterblast:")
        ]
        assert rows and all(q["label_eligible"] is None and q["label_reason"] == "not_assessable" for q in rows)
        assert all("core extent" in q["label_detail"] and q["known_cluster"] is None for q in rows)


# --------------------------------------------------------------------------- wiring


class TestTheWiring:
    def test_it_is_built_default_and_needs_antismash_in_bgc_mining(self):
        assert ANNOTATORS[ANNOTATOR] is AntismashHarvest and ANNOTATOR in default_annotator_names()
        assert AntismashHarvest.required_tools == () and AntismashHarvest.reads_bgc_mining_tools == ("antismash",)
        assert ANNOTATOR in annotators_for_bgc_mining(["antismash"]) and ANNOTATOR not in annotators_for_bgc_mining(["funbgcex"])

    def test_common_smk_keeps_the_package_lists(self):
        from test_annotation_runner import _parse_common

        common = _parse_common({})
        assert common["BGC_ANNOTATE_ANNOTATORS"] == tuple(ANNOTATORS)
        assert list(common["BGC_ANNOTATE_DEFAULT_ANNOTATORS"]) == default_annotator_names()
        assert common["BGC_ANNOTATE_READS_BGC_MINING"] == {
            name: cls.reads_bgc_mining_tools for name, cls in ANNOTATORS.items() if cls.reads_bgc_mining_tools
        }
        for config in (
            {},
            {"tools": {"bgc_mining": ["funbgcex", "consolidate"]}},
            {"tools": {"bgc_mining": ["antismash", "fbgm", "consolidate"]}},
        ):
            mining = (config.get("tools") or {}).get("bgc_mining", ["antismash", "consolidate"])
            assert _parse_common(copy.deepcopy(config))["_bgc_annotate_annotators"]() == annotators_for_bgc_mining(mining)

    def test_listing_the_harvest_without_antismash_stops_the_parse(self):
        from test_annotation_runner import _parse_common, _WorkflowError

        with pytest.raises(_WorkflowError, match="antismash_harvest reads the output of antismash"):
            _parse_common({"tools": {"bgc_mining": ["funbgcex", "consolidate"], "bgc_annotate": ["antismash_harvest"]}})

    def test_the_rule_declares_the_antismash_output_it_reads(self):
        from types import SimpleNamespace

        from test_annotation_runner import _parse_common

        inputs = _parse_common({})["get_bgc_annotate_bgc_mining_inputs"]
        assert inputs(SimpleNamespace(sample="s1")) == ["results/s1/antismash"]
        none = _parse_common({"tools": {"bgc_mining": ["antismash"], "bgc_annotate": []}})["get_bgc_annotate_bgc_mining_inputs"]
        assert none(SimpleNamespace(sample="s1")) == []
        rule = (REPO_ROOT / "workflow" / "rules" / "bgc_annotate.smk").read_text(encoding="utf-8")
        assert "bgc_mining=get_bgc_annotate_bgc_mining_inputs," in rule

    def test_the_sequence_keys_of_the_fixture_are_its_translations(self):
        data = _fixture()
        assert all(sequence_key(translation) for translation in _translations(data).values())
