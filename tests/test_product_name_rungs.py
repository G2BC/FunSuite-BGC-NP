"""T476: predicted product names, policy P18 (``docs/bgc_annotate.md`` §29 and §6.2 P18; board decision 58 U3).

The tests build synthetic evidence rows (the shapes the annotators write) and reconcile them, so each rung of the ladder and each
cleaning rule is pinned on its own: N1 the ENZYME name of the consensus EC (against a synthetic ENZYME release), N2 the core
architecture, N3 a characterised reference's name, N4 the family that gave the class, N5 a corroborated KEGG ortholog definition, N6
an InterPro entry, N7 no name. A name never moves a role, a class, a level, a flag or a conflict, and no input product moves a name.
The three tables of ``resources/naming/`` are held to the QC they hold a cleaned name to."""

from __future__ import annotations

import dataclasses
import hashlib
import re
from pathlib import Path
from typing import Any

import pytest
import yaml
from test_annotation_reconcile import ALL_DONE as RECONCILE_DONE
from test_annotation_reconcile import BGC, done, integrity, key, merops_row, tc, tm
from test_ec_consensus import NOM, dbcan_family, egg_ec, egg_ko, hitec_ec, kofam_ko, ref_ec, tf_candidate
from test_ec_consensus import ev as ev_ec

from funsuite_bgc_np.bgc_annotate import naming, product_names
from funsuite_bgc_np.bgc_annotate import reconcile as rc
from funsuite_bgc_np.bgc_annotate.reconcile import BgcContext, GeneInput, reconcile
from funsuite_bgc_np.consolidation.models import (
    INFERENCE_PATTERN,
    NO_NAME_PRODUCT,
    AnnotationEvidence,
    GeneAnnotation,
)
from funsuite_bgc_np.defaults import TOOL_DEFAULTS

REPO = Path(__file__).resolve().parents[1]
RESOURCES = REPO / "src" / "funsuite_bgc_np" / "resources"
NAMING = RESOURCES / "naming"
RULES = product_names.load_rules()
CLEAN = RULES.name_rules
DONE = [*RECONCILE_DONE, done("cupp"), done("ec_predictor_hitec")]


@pytest.fixture(autouse=True)
def _defaults(monkeypatch):
    for name, value in (
        ("reconcile_merops_min_unit_coverage", 0.5),
        ("reconcile_class_from_capped_rows", False),
        ("reconcile_p7_family_level", True),
        ("reconcile_ignored_reference_databases", []),
        ("reconcile_ignored_annotators", []),
        ("reconcile_ignored_interproscan_members", []),
    ):
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], name, value)


def ev(annotator: str, feature_type: str, feature_id: str, gene: str = "G1", **kw: Any) -> AnnotationEvidence:
    return ev_ec(annotator, feature_type, feature_id, gene, **kw)


def pfam(accession: str, gene: str = "G1", start: int = 10, end: int = 200, **q: Any) -> AnnotationEvidence:
    return ev("interproscan_ingest", "domain", accession, gene, q_start=start, q_end=end, qualifiers={"member": "Pfam", **q})


def antismash(domain: str, gene: str = "G1") -> AnnotationEvidence:
    return ev("antismash_harvest", "antismash_nrps_pks_domain", domain, gene, heuristic=False)


def run(rows: list[AnnotationEvidence], *, length: int | None = None, genes: list[str] | None = None, res: rc.Resources | None = None, nomenclature=NOM, step_0: bool = False):
    genes = genes or list(dict.fromkeys(row.locus_tag for row in rows)) or ["G1"]
    by_key: dict[str, list[AnnotationEvidence]] = {}
    for row in rows:
        by_key.setdefault(str(row.seq_key), []).append(row)
    return reconcile(
        [GeneInput(tag, None, (BGC,), key(tag), None, None, None, length) for tag in genes],
        [BgcContext(BGC, tuple(genes), None)],
        by_key,
        {},
        DONE,
        bgc_searchers={"antismash_harvest", "context_ingest"},
        res=res,
        nomenclature=nomenclature,
        step_0=step_0,
    )


def gene_of(result, tag: str = "G1") -> GeneAnnotation:
    return next(gene for gene in result.genes if gene.locus_tag == tag)


def named(rows, **kw) -> tuple[str | None, str | None]:
    gene = gene_of(run(rows, **kw))
    return gene.predicted_product, (gene.predicted_product_source or "").removeprefix("funsuite:") or None


def resources_with(*, policies: str | None = None, class_map: str | None = None, tables: dict[str, str] | None = None) -> rc.Resources:
    return rc.parse_resources(
        policies if policies is not None else (RESOURCES / rc.POLICIES_FILE).read_text(),
        class_map if class_map is not None else (RESOURCES / rc.CLASS_MAP_FILE).read_text(),
        (RESOURCES / rc.KO_FILE).read_text(),
        (RESOURCES / "tf" / "te_domains.tsv").read_text(),
        (RESOURCES / "kegg" / "ko_specificity.tsv").read_text(),
        product_name_files=tables,
    )


def confirmed(*rows: AnnotationEvidence) -> list[AnnotationEvidence]:
    """The rows plus a competent catalytic-integrity label: the gene is checked, so no flag of T438 (an E1 no residue rule read) is set on it."""
    return [*rows, integrity("PF99999", "competent")]


def tcdb_row(family: str, tc_class: str = "2", tc_id: str | None = None) -> AnnotationEvidence:
    """A ``transporter_tc`` family row as T274 writes it, with the TC number of the hit it cites."""
    return ev(
        "tcdb",
        "transporter_tc",
        family,
        identity=0.5,
        q_coverage=0.9,
        t_coverage=0.9,
        qualifiers={"tc_level": "family", "tc_class": tc_class, "tc_family": family, "tc_id": tc_id or f"{family}.13.27"},
    )


def swissprot(
    name: str,
    *,
    identity: float = 0.95,
    coverage: float = 0.95,
    accession: str = "P12345",
    organism: str = "Aspergillus fumigatus (strain ATCC MYA-4609 / CBS 101355 / FGSC A1100 / Af293)",
    gene_names: tuple[str, ...] = (),
    entry_name: str = "TEST_ASPFU",
    database: str = "swissprot_fungi",
    e1: bool = True,
    activity: bool | None = None,
    gene: str = "G1",
    relation: str | None = None,
) -> AnnotationEvidence:
    """A Swiss-Prot Fungi ``ref_hit`` as T270/T445/T468 write it (``relation``: the ``taxon_relation`` of T437, with ``non_independent`` for R0-R2): an E1 candidate (experimental evidence of the function) by default, and a
    shown activity (``experimental_activity``) unless ``activity`` is false: a name transfers only from a shown activity."""
    return ev(
        "reference_homology",
        "ref_hit",
        f"{database}:{accession}",
        gene,
        level_hint="E1" if e1 else "E3",
        identity=identity,
        q_coverage=coverage,
        t_coverage=coverage,
        db_name=database,
        db_version="1",
        qualifiers={
            "database": "Swiss-Prot Fungi",
            "accession": accession,
            "name": name,
            "organism": organism,
            "e1_candidate": e1,
            "experimental": e1,
            "experimental_activity": e1 if activity is None else activity,
            "ec": [],
            "ec_transferable": [],
            "mibig_category": [],
            "mite_reaction": [],
            "source_details": {"gene_names": list(gene_names), "entry_name": entry_name},
            **({"taxon_relation": relation, "non_independent": relation in ("R0", "R1", "R2")} if relation else {}),
        },
    )


# ---------------------------------------------------------------------------------------------------------- the tables


class TestTheTables:
    def test_the_four_tables_are_data_and_reviewed(self):
        assert [t[0] for t in RULES.tables()] == [
            "naming/name_rules.yaml",
            "naming/core_architecture_names.yaml",
            "naming/family_name_templates.yaml",
            "naming/mibig_compound_stems.yaml",
            "naming/starship_component_names.yaml",
            "naming/superfamily_names.tsv",
            "naming/cdd_panther_names.tsv",
        ]
        # the four tables are reviewed; the Starship component names are decided; the two signed tables say reviewed because every row of theirs is signed
        assert {t[3] for t in RULES.tables()[:4]} == {"reviewed"} and RULES.tables()[4][3] == "decided"
        assert {t[3] for t in RULES.tables()[5:]} == {"reviewed"}
        assert CLEAN.curation_status == "reviewed" and RULES.compounds.database.startswith("MIBiG ")
        # the generic names of the classes are reviewed with them; the class map's own status (classes, identifiers, roles) is another key
        assert rc.load_resources().class_product_name_status == "reviewed"

    def test_the_class_map_says_whether_its_generic_names_are_reviewed(self):
        text = (RESOURCES / rc.CLASS_MAP_FILE).read_text(encoding="utf-8")
        key = "product_name_curation_status: reviewed\n"
        assert text.count(key) == 1
        # a class map without the key says nothing of a review: the names read as not reviewed
        assert resources_with(class_map=text.replace(key, "", 1)).class_product_name_status == "auto"
        with pytest.raises(rc.ReconciliationResourceError, match="product_name_curation_status is one of auto, reviewed"):
            resources_with(class_map=text.replace(key, "product_name_curation_status: signed\n", 1))
        # the report records the status beside the class map's own, and the note of the product names says both
        result = run([ipr("IPR000719", "Protein kinase domain", "Domain", 10, 200, pfam_id="PF00069")], length=300)
        entry = result.summary["resources"][rc.CLASS_MAP_FILE]
        assert (entry["curation_status"], entry["product_name_curation_status"]) == ("confirmed", "reviewed")  # the class map is signed off; the names were reviewed with the naming tables
        unreviewed = run([ipr("IPR000719", "Protein kinase domain", "Domain", 10, 200, pfam_id="PF00069")], length=300, res=resources_with(class_map=text.replace(key, "", 1)))
        assert unreviewed.summary["resources"][rc.CLASS_MAP_FILE]["product_name_curation_status"] == "auto"
        assert "the classes' generic names (the class map's product_name) are auto" in unreviewed.summary["product_names"]["note"]

    def test_the_policy_and_the_class_map_are_at_the_versions_that_carry_the_card(self):
        res = rc.load_resources()
        assert tuple(int(p) for p in res.versions["policies"].split(".")) >= (1, 19, 0)
        assert tuple(int(p) for p in res.versions["class_map"].split(".")) >= (1, 4, 0)
        policy = res.product_policy
        assert policy is not None and policy.method == "funsuite-heuristic:product-name" and policy.rule_version == "7"
        assert [rung for rung, _label in policy.rungs] == list(product_names.RUNGS)

    def test_every_name_a_table_writes_passes_the_qc_it_holds_a_cleaned_name_to(self):
        res = rc.load_resources()
        names = RULES.table_names(k.product_name for k in res.classes if k.product_name)
        assert len(names) > 60
        for name in names:
            assert CLEAN.qc(name) is None, (name, CLEAN.qc(name))

    def test_a_table_name_is_a_fixed_point_of_the_cleaning(self):
        res = rc.load_resources()
        for name in RULES.table_names(k.product_name for k in res.classes if k.product_name):
            cleaned = CLEAN.clean(name)
            assert cleaned.name == name, (name, cleaned)

    def test_every_class_has_a_product_name_or_says_why_not(self):
        text = (RESOURCES / rc.CLASS_MAP_FILE).read_text()
        classes = yaml.safe_load(text)["classes"]
        assert all("product_name" in entry for entry in classes)
        nulls = [entry["id"] for entry in classes if entry["product_name"] is None]
        # the classes that are named from a family, or not by their class
        assert {"transcription_factor", "carbohydrate_active_enzyme", "cazy_auxiliary_activity", "tcdb_transport_system"} <= set(nulls)
        without = text.replace('    product_name: "cytochrome P450"\n', "", 1)
        with pytest.raises(rc.ReconciliationResourceError, match="product_name is required"):
            resources_with(class_map=without)

    def test_the_tables_name_classes_of_the_class_map_and_tf_domains_of_the_list(self):
        res = rc.load_resources()
        ids = {k.id for k in res.classes}
        assert {c for r in RULES.architecture.rules for c in (*r.classes_all, *r.classes_none)} <= ids
        assert set(res.product_policy.scaffold_classes) <= ids
        listed = {line.split("\t")[0] for line in (RESOURCES / "tf" / "tf_domains.tsv").read_text().splitlines()[1:]}
        pfam_ids = {line.split("\t")[8] for line in (RESOURCES / "tf" / "tf_domains.tsv").read_text().splitlines()[1:] if len(line.split("\t")) > 8}
        for accession in RULES.templates.tf_dbd:
            assert accession in listed or accession.startswith("PF"), accession
        assert all(a for a in pfam_ids | listed)
        text = (NAMING / "core_architecture_names.yaml").read_text().replace("classes_all: [isocyanide_synthase]", "classes_all: [no_such_class]")
        with pytest.raises(rc.ReconciliationResourceError, match="no_such_class"):
            resources_with(tables={product_names.ARCHITECTURE_FILE: text})

    def test_a_table_that_breaks_its_rules_is_refused(self):
        for path, old, new, says in (
            (product_names.NAME_RULES_FILE, "method: funsuite-heuristic:product-name-cleaning", "method: funsuite-heuristic:other", "method must be"),
            (product_names.ARCHITECTURE_FILE, "  - id: nrps\n", "  - id: nr_pks\n", "listed once"),
            (product_names.TEMPLATES_FILE, '    "2.A.1": MFS transporter', '    "9.A.1": MFS transporter', "class 8 or 9"),
            (product_names.COMPOUND_STEMS_FILE, "  gliotoxin:", "  Gliotoxin:", "lower-case letters"),
        ):
            text = (RESOURCES / path).read_text()
            assert old in text, (path, old)
            with pytest.raises(rc.ReconciliationResourceError, match=says):
                resources_with(tables={path: text.replace(old, new, 1)})

    def test_a_policy_that_breaks_its_rules_is_refused(self):
        text = (RESOURCES / rc.POLICIES_FILE).read_text()
        for old, new, says in (
            ("    class_level: E3", "    class_level: E9", "class_level"),
            ("      max_inferences: product_max_inferences", "      max_inferences: nothing", "names no entry"),
            ("      - {id: N6_interpro_name, label: InterPro entry name}", "      - {id: N7_x, label: x}", "rungs"),
            ("    ko_flagged: refuse", "    ko_flagged: maybe", "ko_flagged"),
            ("{annotator: tcdb, feature_type: transporter_tc,", "{annotator: nobody, feature_type: transporter_tc,", "no annotator"),
        ):
            assert old in text, old
            with pytest.raises(rc.ReconciliationResourceError, match=says):
                resources_with(policies=text.replace(old, new, 1))

    def test_a_table_is_part_of_the_reconciliation_version_and_of_its_tool_run(self):
        res = rc.load_resources()
        values = rc.thresholds()
        text = (NAMING / "family_name_templates.yaml").read_text().replace('"3.A.1": ABC transporter', '"3.A.1": ABC transporter protein')
        other = resources_with(tables={product_names.TEMPLATES_FILE: text})
        assert rc.reconciliation_version(other, values).split("-")[0] != rc.reconciliation_version(res, values).split("-")[0]
        assert {d.name for d in rc.resource_databases(res)} >= {t[0] for t in RULES.tables()}
        for key_ in ("product_ref_min_identity_by_relation", "product_family_min_coverage", "product_max_inferences"):
            assert key_ in rc.THRESHOLD_KEYS

    def test_the_compound_stems_build_rule(self):
        from funsuite_bgc_np.resources.naming import build_compound_stems as build

        stems = build.stems_of(
            {
                "gliotoxin": {"BGC1"},
                "fumitremorgin B": {"BGC2"},
                "orsellinic acid": {"BGC3"},
                "(+)-asperlin": {"BGC4"},  # a locant: a systematic name
                "2,4-dihydroxy-5,6-dimethyl benzaldehyde": {"BGC5"},
                "choline": {"BGC6"},  # ordinary vocabulary
                "AF-toxin": {"BGC7"},
                "Antibiotic C": {"BGC8"},  # a designation, not a compound (T512)
            }
        )
        assert set(stems) == {"gliotoxin", "fumitremorgin", "orsellinic"}
        assert {"lovastatin", "gliotoxin", "aflatoxin"} <= RULES.compounds.stems and not {"choline", "biotin", "antibiotic"} & RULES.compounds.stems

    def test_the_widened_list_keeps_the_first_list_and_adds_the_intermediates_the_curated_tables_name(self):
        """T512: version 1.1.0 reads the curated tables (MIBiG 5.0rc1 fungal entries of every status, FunBGCs) and not only the active entries' ``mibig.refs.tsv``.
        T735: version 1.2.0 adds the first names of KEGG's secondary-metabolite-only compounds, which name the intermediates the curated tables do not; part B, version
        1.3.0, adds the names of NPAtlas v2024_03's fungal compounds and puts five words of ordinary protein vocabulary in ``GENERIC``."""
        stems = RULES.compounds.stems
        assert {"gliotoxin", "lovastatin", "aflatoxin", "xanthocillin", "fumagillin", "abscisic", "emodin"} <= stems  # the 404 of version 1.0.0
        assert {"fumitremorgin", "chanoclavine", "atrochrysone", "trichothecene", "echinulin", "aculeatusquinone"} <= stems  # FunBGCs, a pending entry, a pathway product
        assert len(stems) > 6000 and RULES.compounds.version == "1.3.1" and RULES.compounds.curation_status == "reviewed"  # 1.3.1: the status alone, the stems are those of 1.3.0
        assert "FunBGCs" in RULES.compounds.database and RULES.compounds.database.startswith("MIBiG ") and "KEGG COMPOUND (KEGG Release 120.0" in RULES.compounds.database
        assert RULES.compounds.database.endswith("and NPAtlas v2024_03 (Zenodo 10.5281/zenodo.8144459, CC BY 4.0)")
        for name in ("chanoclavine-I dehydrogenase", "fumitremorgin C synthase", "atrochrysone 6-O-methyltransferase"):
            assert CLEAN.pathway_reason(name, stems), name
        for name in ("antibiotic biosynthesis monooxygenase", "choline kinase", "biotin carboxylase", "farnesyl diphosphate synthase", "squalene monooxygenase"):
            assert CLEAN.pathway_reason(name, stems) is None, name  # ordinary vocabulary stays allowed
        # T735: the three intermediates no curated table names are stems now (KEGG COMPOUND: tryprostatin on map 00404, versiconal on 00254, fumagillol on 00998)
        assert {"tryprostatin", "versiconal", "fumagillol"} <= stems
        for name in ("versiconal hemiacetal acetate reductase", "tryprostatin B synthase", "fumagillol synthase"):
            assert CLEAN.pathway_reason(name, stems), name
        # the narrowing keeps the words of primary metabolism out: KEGG puts these compounds on a secondary map too, but also on a primary one, and the four generic words are excluded
        for name in ("serine/threonine-protein kinase", "pyruvate decarboxylase", "glucose-6-phosphate isomerase", "amino acid/polyamine transporter", "copper amine oxidase", "methylmalonyl-CoA mutase", "suppressor of hydroxyurea sensitivity protein"):
            assert CLEAN.pathway_reason(name, stems) is None, name
        # T735 part B: NPAtlas' fungal compounds name final products no curated table lists (stems that no earlier list had); the five words that are ordinary vocabulary are not stems
        assert {"amichalasine", "chilenopeptin", "aspersteroid", "penicillic"} <= stems
        for name in ("amichalasine biosynthesis protein", "chilenopeptin synthetase", "aspersteroid A hydroxylase"):
            assert CLEAN.pathway_reason(name, stems), name
        assert not {"peptide", "structure", "orotidine", "ceramide", "resorcinol"} & stems
        # the nine more words the user added to GENERIC (2026-11-20): protein-family homonyms of a fungal compound, primary metabolism, substrates that name degradation enzymes
        assert not set(NINE_MORE_GENERIC_WORDS) & stems
        for name in (
            "orotidine-5'-phosphate decarboxylase",  # the one harmful change of the batch measured before the word went to GENERIC: it must stay allowed
            "nonribosomal peptide synthetase",
            "glutaminyl-peptide cyclotransferase",
            "structure-specific endonuclease subunit SLX4",
            "ceramide glucosyltransferase",
            "resorcinol 4-hydroxylase",
            "Striatin Pro11",
            "striatin-interacting protein",
            "plastin-1",
            "Lap-Emerin-Man domain protein 2",
            "cerebroside-sulfatase",
            "tRNA(Phe) [7-(3-amino-3-carboxypropyl)wyosine(37)-O]-methyltransferase",
            "pyrrolysine--tRNA(Pyl) ligase",
            "naphthalene 1,2-dioxygenase",
            "styrene monooxygenase",
            "pyrogallol 1,2-oxygenase",
        ):
            assert CLEAN.pathway_reason(name, stems) is None, name

    def test_the_committed_list_records_the_tables_it_was_built_from(self):
        document = yaml.safe_load((NAMING / "mibig_compound_stems.yaml").read_text())
        source = document["source"]
        assert set(source["tables"]) == {"compounds.tsv", "mibig_entries.jsonl"}
        assert all(re.fullmatch(r"[0-9a-f]{64}", t["sha256"]) and t["bytes"] > 0 for t in source["tables"].values())
        assert set(source["by_source"]) == set(build_module().SOURCES)
        assert source["compound_names"] > len(document["stems"]) and all(source["by_source"][k]["names"] > 0 for k in source["by_source"])
        assert set(source["excluded_generic"]) == set(build_module().GENERIC) and not set(source["excluded_generic"]) & set(document["stems"])
        assert {"amino", "amine", "hydroxyurea", "methylmalonyl"} <= set(source["excluded_generic"])
        assert {"peptide", "structure", "orotidine", "ceramide", "resorcinol"} <= set(source["excluded_generic"])  # T735 part B
        assert set(NINE_MORE_GENERIC_WORDS) <= set(source["excluded_generic"])

    def test_the_nine_words_the_user_added_to_generic_give_no_stem(self):
        """T735 part B (2026-11-20, "ok. add them"): each is a compound's name in NPAtlas or KEGG and ordinary vocabulary of protein names, so the build writes no stem for it."""
        build = build_module()
        assert set(NINE_MORE_GENERIC_WORDS) <= set(build.GENERIC) and list(build.GENERIC) == sorted(build.GENERIC)
        assert build.stems_of({f"{word.capitalize()} A": {build.SOURCE_NPATLAS} for word in NINE_MORE_GENERIC_WORDS}) == {}
        assert set(build.stems_of({"Striatin A": {build.SOURCE_NPATLAS}, "Amichalasine A": {build.SOURCE_NPATLAS}})) == {"amichalasine"}

    def test_the_committed_list_records_the_kegg_answers_it_was_built_from(self):
        """T735: KEGG has no release to pin, so the list records the release line, the day and each answer's sha256, size and lines, as ``ko_specificity.tsv`` does."""
        kegg = yaml.safe_load((NAMING / "mibig_compound_stems.yaml").read_text())["source"]["kegg"]
        assert re.fullmatch(r"KEGG Release \d+\.\d+, [A-Z][a-z]+ \d{1,2}, \d{4}", kegg["release"]) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", kegg["read_on"])
        assert set(kegg["info_kegg"]) == {"compound", "pathway"} and "secondary-metabolite maps" in kegg["rule"]
        assert [q["url"] for q in kegg["queries"]] == [
            "https://rest.kegg.jp/info/kegg",
            "https://www.kegg.jp/kegg/docs/relnote.html",
            "https://rest.kegg.jp/get/br:br08901",
            "https://rest.kegg.jp/link/compound/pathway",
            "https://rest.kegg.jp/list/compound",
        ]
        assert all(re.fullmatch(r"[0-9a-f]{64}", q["sha256"]) and q["bytes"] > 0 and q["lines"] > 0 for q in kegg["queries"])
        counts = kegg["counts"]
        assert counts["secondary_metabolite_maps"] == 52 and counts["names"] == counts["compounds_on_secondary_maps_only"] < counts["compounds_on_a_map"] < counts["compounds_in_kegg"]
        assert yaml.safe_load((NAMING / "mibig_compound_stems.yaml").read_text())["source"]["by_source"][build_module().SOURCE_KEGG]["names"] == counts["names"]

    def test_the_committed_list_records_the_npatlas_download_it_was_built_from_and_its_licence_and_attribution(self):
        """T735 part B: NPAtlas v2024_03 is pinned by DOI, file name, size and sha256; the maintainer's licence statement (2026-11-20) and the papers the Zenodo record asks to cite are in the file."""
        build = build_module()
        text = (NAMING / "mibig_compound_stems.yaml").read_text()
        document = yaml.safe_load(text)
        npatlas = document["source"]["npatlas"]
        assert (npatlas["release"], npatlas["doi"], npatlas["file"], npatlas["bytes"]) == ("v2024_03", "10.5281/zenodo.8144459", "np_atlas_2024_03.tsv", 33_253_716)
        assert (npatlas["sha256"], npatlas["md5"]) == (build.NPATLAS_SHA256, build.NPATLAS_MD5) and re.fullmatch(r"[0-9a-f]{64}", npatlas["sha256"])
        assert npatlas["url"] == "https://zenodo.org/records/8144459/files/np_atlas_2024_03.tsv" and npatlas["lines"] == 36_396
        assert npatlas["licence"] == "CC BY 4.0" and "2026-11-20" in npatlas["licence_basis"] and "2024_09" in npatlas["licence_basis"] and "CC BY-NC 4.0" in npatlas["licence_basis"]
        assert "Fungus" in npatlas["rule"] and "compound_names" in npatlas["rule"]
        counts = npatlas["counts"]
        assert counts["names"] == document["source"]["by_source"][build.SOURCE_NPATLAS]["names"] and counts["fungal_compounds"] < counts["compounds"]
        assert [c.rsplit("doi:", 1)[-1] for c in npatlas["citations"]] == ["10.1093/nar/gkab941", "10.1021/acscentsci.9b00806"]
        header = text.split("version:", 1)[0]
        assert "CC BY 4.0" in header and "10.5281/zenodo.8144459" in header and "10.1093/nar/gkab941" in header and "is NOT used" in header
        assert "NPAtlas" in build.__doc__ and "CC BY-NC" in build.__doc__

    def test_no_name_a_table_writes_carries_a_compound_name(self):
        """A stem that is also a word of the tables' own names (the class map's, the family templates', the architecture names) would refuse the name P18 itself writes."""
        res = rc.load_resources()
        for name in RULES.table_names(k.product_name for k in res.classes if k.product_name):
            assert not CLEAN.pathway_reason(name, RULES.compounds.stems), name

    def test_the_names_come_from_the_compounds_the_fungal_entries_and_their_pathway_products(self):
        build = build_module()
        from funsuite_bgc_np.curated_bgc import CuratedCompound, MibigEntry

        compounds = [
            CuratedCompound(compound_key="a", name="fumitremorgin A"),
            CuratedCompound(compound_key="b", name="15-acetyldeoxynivalenol", synonyms=("15-ADON", "Dormin")),
        ]

        def entry(accession: str, status: str, fungal: bool, names: list[str], products: list[str]) -> MibigEntry:
            return MibigEntry.from_dict(
                {
                    "accession": accession,
                    "version": "1",
                    "status": status,
                    "taxon": {"name": "x", "taxid": 1, "taxid_current": 1, "fungal": fungal},
                    "compounds": [{"name": n, "synonyms": ["Chanoclavine II"] if n == "ergine" else []} for n in names],
                    "biosynthesis": {"paths": [{"products": [{"name": p} for p in products]}]},
                }
            )

        entries = [
            entry("BGC1", "pending", True, ["ergine", "Antibiotic C"], ["decarboxylated triketide monomer", ""]),
            entry("BGC2", "retired", True, ["melanin"], []),
            entry("BGC3", "active", False, ["streptomycin"], ["actinorhodin"]),  # not fungal: not read
        ]
        names = build.names_of(compounds, entries)
        assert names["fumitremorgin A"] == {build.SOURCE_COMPOUNDS} and names["Dormin"] == {build.SOURCE_COMPOUNDS}
        assert names["ergine"] == {build.SOURCE_ENTRY_COMPOUND} and names["Chanoclavine II"] == {build.SOURCE_ENTRY_COMPOUND}
        assert names["decarboxylated triketide monomer"] == {build.SOURCE_PATH_PRODUCT} and "streptomycin" not in names and "actinorhodin" not in names
        stems = build.stems_of(names)
        assert {"fumitremorgin", "dormin", "chanoclavine", "ergine", "melanin"} <= set(stems) and "antibiotic" not in stems
        accounts = build.accounts(names, stems)
        assert accounts[build.SOURCE_PATH_PRODUCT] == {"names": 1, "stems": 0, "stems_only_here": 0}  # a long descriptive name is no stem
        assert accounts[build.SOURCE_COMPOUNDS]["stems"] == 2 and accounts[build.SOURCE_ENTRY_COMPOUND]["stems_only_here"] == 3

    def test_the_kegg_names_are_the_first_name_of_the_compounds_that_sit_only_on_secondary_metabolite_maps(self, tmp_path, monkeypatch):
        """T735: R1's rule of the KO specificity table applied to compounds, first name only, the answers read from a cache (no request)."""
        build = build_module()
        names, record = build.kegg_answers(kegg_cache(tmp_path, build, monkeypatch))
        assert names == {
            "Versiconal": {build.SOURCE_KEGG},  # the aflatoxin map and an overview map: overview maps do not count
            "Tryprostatin B": {build.SOURCE_KEGG},  # the second name, "Zzzzsynonym", is a synonym and is not read
            "Fumagillol": {build.SOURCE_KEGG},
            "Amino acid": {build.SOURCE_KEGG},  # a name only: GENERIC refuses its stem
        }
        assert "Pyruvate" not in names and "Glutamate" not in names  # also on a primary map
        assert "Nothing" not in names  # on no map at all
        stems = build.stems_of(names)
        assert set(stems) == {"versiconal", "tryprostatin", "fumagillol"} and stems["tryprostatin"] == ["Tryprostatin B"]
        assert record["release"] == "KEGG Release 120.0, October 1, 2026" and record["read_on"] == "2026-11-11"
        assert record["info_kegg"] == {"compound": "19,689 entries, last update 2026/11/10", "pathway": "588 entries, last update 2026/11/09"}
        assert record["counts"] == {
            "compounds_in_kegg": 9,
            "compounds_on_a_map": 8,
            "secondary_metabolite_maps": 3,  # the shared map 00900 is none
            "overview_maps": 3,
            "compounds_on_secondary_maps_only": 4,
            "names": 4,
        }
        assert [q["url"].rsplit("/", 1)[-1] for q in record["queries"]] == ["kegg", "relnote.html", "br:br08901", "pathway", "compound"]
        listed = (tmp_path / "kegg-cache" / "answers" / "list_compound").read_bytes()
        last = record["queries"][-1]
        assert last["sha256"] == hashlib.sha256(listed).hexdigest() and last["bytes"] == len(listed) and last["lines"] == listed.count(b"\n")

    def test_the_kegg_build_stops_when_keggs_answers_no_longer_say_what_the_rule_rests_on(self, tmp_path, monkeypatch):
        build = build_module()
        with pytest.raises(SystemExit, match="no longer has the categories"):
            build.kegg_answers(kegg_cache(tmp_path / "a", build, monkeypatch, hierarchy=lambda text: text.replace("Biosynthesis of other secondary metabolites", "Something else")))
        with pytest.raises(SystemExit, match="does not place"):
            build.kegg_answers(kegg_cache(tmp_path / "b", build, monkeypatch, links=lambda text: text + "path:map09999\tcpd:C20507\n"))
        with pytest.raises(SystemExit, match="does not list"):
            build.kegg_answers(kegg_cache(tmp_path / "c", build, monkeypatch, links=lambda text: text + "path:map00254\tcpd:C99999\n"))
        with pytest.raises(SystemExit, match="no 'C#####"):
            build.kegg_answers(kegg_cache(tmp_path / "d", build, monkeypatch, compounds=lambda text: text + "not a compound line\n"))
        with pytest.raises(SystemExit, match="names no release"):
            build.kegg_answers(kegg_cache(tmp_path / "e", build, monkeypatch, notes=lambda text: "<html></html>"))

    def test_a_cache_that_lacks_an_answer_is_a_request_and_the_tests_make_none(self, tmp_path, monkeypatch):
        build = build_module()
        cache = kegg_cache(tmp_path, build, monkeypatch)
        next(cache.glob("*.body")).unlink()
        with pytest.raises(AssertionError, match="a unit test asked KEGG"):
            build.kegg_answers(cache)

    def test_the_npatlas_names_are_every_name_of_the_fungal_compounds_of_the_pinned_download(self, tmp_path, monkeypatch):
        """T735 part B: the ``compound_names`` cell split at ``;``, rows whose ``origin_type`` is Fungus only, the file checked against its pin (the test pins its own tiny file)."""
        build = build_module()
        path = npatlas_tsv(tmp_path, build, monkeypatch)
        names, record = build.npatlas_names(path)
        assert names == {
            name: {build.SOURCE_NPATLAS}
            for name in ("Amichalasine A", "Amichalasine B", "Peptide P1", "Orotidine", "Ceramide", "Resorcinol", "Structure II", "Tryprostatin B", "2,3-dihydroxy-5,6-dimethyl benzaldehyde")
        }  # a bacterium's Streptomycin is not read; a blank piece is not a name
        assert record["counts"] == {"compounds": 8, "fungal_compounds": 7, "names": 9}
        assert (record["release"], record["doi"], record["file"], record["licence"]) == ("v2024_03", "10.5281/zenodo.8144459", "np_atlas_2024_03.tsv", "CC BY 4.0")
        data = path.read_bytes()
        assert record["bytes"] == len(data) and record["lines"] == data.count(b"\n") == 9 and record["sha256"] == build.NPATLAS_SHA256 and record["md5"] == build.NPATLAS_MD5
        stems = build.stems_of(names)
        assert set(stems) == {"amichalasine", "tryprostatin"}, stems  # the five generic words and a systematic name give none
        assert stems["amichalasine"] == ["Amichalasine A", "Amichalasine B"]
        accounts = build.accounts(names, stems)
        assert accounts[build.SOURCE_NPATLAS] == {"names": 9, "stems": 2, "stems_only_here": 2} and accounts[build.SOURCE_KEGG]["names"] == 0

    def test_a_file_that_is_not_the_pinned_npatlas_download_stops_the_build(self, tmp_path, monkeypatch):
        build = build_module()
        path = npatlas_tsv(tmp_path, build, monkeypatch)
        other = tmp_path / "other.tsv"
        other.write_bytes(path.read_bytes().replace(b"Amichalasine A", b"Amichalasine Z"))  # the same size, other bytes
        with pytest.raises(SystemExit, match=r"is not NPAtlas v2024_03 \(np_atlas_2024_03.tsv\)"):
            build.npatlas_names(other)
        shorter = tmp_path / "shorter.tsv"
        shorter.write_bytes(path.read_bytes()[:-5])
        with pytest.raises(SystemExit, match="the pin is"):
            build.npatlas_names(shorter)
        with pytest.raises(SystemExit, match=r"is not a file: download https://zenodo.org/records/8144459/files/np_atlas_2024_03.tsv .*--npatlas-tsv"):
            build.npatlas_names(tmp_path / "missing.tsv")
        # a table that carries the pin but lacks the columns it is read through, or holds no fungal compound, is no usable NPAtlas file either
        for body, message in (("npaid\tcompound_names\nNPA1\tX\n", "has no column"), ("npaid\tcompound_names\torigin_type\nNPA1\tX\tBacterium\n", "no compound whose origin_type is 'Fungus'")):
            odd = tmp_path / "odd.tsv"
            odd.write_text(body, encoding="utf-8")
            monkeypatch.setattr(build, "NPATLAS_BYTES", odd.stat().st_size)
            monkeypatch.setattr(build, "NPATLAS_SHA256", hashlib.sha256(odd.read_bytes()).hexdigest())
            monkeypatch.setattr(build, "NPATLAS_MD5", hashlib.md5(odd.read_bytes()).hexdigest())
            with pytest.raises(SystemExit, match=message):
                build.npatlas_names(odd)

    def test_the_script_builds_the_list_from_an_installation_and_refuses_a_table_the_manifest_does_not_record(self, tmp_path, monkeypatch, capsys):
        build = build_module()
        root, outputs = fake_curated_root(tmp_path)
        target = tmp_path / "stems.yaml"
        target.write_text(yaml.safe_dump({"stems": {"gliotoxin": ["gliotoxin"], "lost": ["lost A"]}}), encoding="utf-8")
        monkeypatch.setattr(build, "OUTPUT", target)
        cache = kegg_cache(tmp_path, build, monkeypatch)
        npatlas = npatlas_tsv(tmp_path, build, monkeypatch)
        args = ["build_compound_stems.py", str(root), "--kegg-cache", str(cache), "--npatlas-tsv", str(npatlas)]

        assert build.main(args) == 0
        written = yaml.safe_load(target.read_text())
        assert sorted(written["stems"]) == ["amichalasine", "chanoclavine", "fumagillol", "fumitremorgin", "gliotoxin", "tryprostatin", "versiconal"] and written["version"] == build.VERSION == "1.3.1"
        assert written["stems"]["tryprostatin"] == ["Tryprostatin B"]  # KEGG and NPAtlas both name it: one name, two sources
        assert written["source"]["by_source"][build.SOURCE_NPATLAS] == {"names": 9, "stems": 2, "stems_only_here": 1} and written["source"]["compound_names"] == 15
        assert written["source"]["npatlas"]["sha256"] == build.NPATLAS_SHA256 and written["source"]["npatlas"]["counts"]["names"] == 9
        assert written["stems"]["versiconal"] == ["Versiconal"] and set(written["source"]["by_source"]) == set(build.SOURCES)
        assert written["source"]["kegg"]["release"] == "KEGG Release 120.0, October 1, 2026" and len(written["source"]["kegg"]["queries"]) == 5
        assert written["source"]["database"].endswith("and KEGG COMPOUND (KEGG Release 120.0, October 1, 2026, read 2026-11-11) and NPAtlas v2024_03 (Zenodo 10.5281/zenodo.8144459, CC BY 4.0)")
        assert {"peptide", "structure", "orotidine", "ceramide", "resorcinol"} <= set(written["source"]["excluded_generic"]) and not set(written["stems"]) & set(build.GENERIC)
        assert written["source"]["tables"]["compounds.tsv"]["sha256"] == outputs["compounds.tsv"]["sha256"]
        assert written["source"]["database"].startswith("MIBiG 5.0rc1 (pre-release) and FunBGCs") and written["source"]["funbgcs_data_commit"] == "8f01b43"
        out = capsys.readouterr().out
        assert "previous list: 2 stems; kept 1, added 6, lost ['lost']" in out  # a stem the new tables no longer give is said
        parsed = product_names.parse_compound_stems(target.read_text())
        assert parsed.stems == {"amichalasine", "chanoclavine", "fumagillol", "fumitremorgin", "gliotoxin", "tryprostatin", "versiconal"}  # the reader accepts what the script writes

        (root / "compounds.tsv").write_text((root / "compounds.tsv").read_text() + "x\n", encoding="utf-8")
        before = target.read_text()
        assert build.main(args) == 1  # not the file the manifest records: nothing is written
        assert "run funsuite setup --tools curated_bgc again" in capsys.readouterr().out and target.read_text() == before

    def test_the_build_stops_when_keggs_answers_no_longer_give_an_intermediate_the_card_cites(self, tmp_path, monkeypatch):
        build = build_module()
        root, _outputs = fake_curated_root(tmp_path)
        cache = kegg_cache(tmp_path, build, monkeypatch, compounds=lambda text: text.replace("Versiconal", "Notversiconal acetate reductase"))
        npatlas = npatlas_tsv(tmp_path, build, monkeypatch)
        monkeypatch.setattr(build, "OUTPUT", tmp_path / "stems.yaml")
        with pytest.raises(SystemExit, match=r"no longer give the stems the card T735 cites: \['versiconal'\]"):
            build.main(["build_compound_stems.py", str(root), "--kegg-cache", str(cache), "--npatlas-tsv", str(npatlas)])
        assert not (tmp_path / "stems.yaml").exists()

    def test_the_script_asks_for_the_npatlas_download_and_refuses_another_file(self, tmp_path, monkeypatch, capsys):
        """T735 part B: ``--npatlas-tsv`` is required like ``--kegg-cache`` (the script reads a pinned download; nothing is fetched), and the wrong file writes nothing."""
        build = build_module()
        root, _outputs = fake_curated_root(tmp_path)
        cache = kegg_cache(tmp_path, build, monkeypatch)
        monkeypatch.setattr(build, "OUTPUT", tmp_path / "stems.yaml")
        with pytest.raises(SystemExit) as stop:
            build.main(["build_compound_stems.py", str(root), "--kegg-cache", str(cache)])
        assert stop.value.code == 2 and "--npatlas-tsv" in capsys.readouterr().err
        wrong = tmp_path / "wrong.tsv"
        wrong.write_text("npaid\tcompound_names\torigin_type\nNPA1\tGliotoxin\tFungus\n", encoding="utf-8")
        with pytest.raises(SystemExit, match="is not NPAtlas v2024_03"):
            build.main(["build_compound_stems.py", str(root), "--kegg-cache", str(cache), "--npatlas-tsv", str(wrong)])
        assert not (tmp_path / "stems.yaml").exists()


#: The nine words B's footprint showed that are ordinary protein vocabulary, added to ``GENERIC`` on the user's word (2026-11-20).
NINE_MORE_GENERIC_WORDS = ("striatin", "plastin", "emerin", "cerebroside", "wyosine", "pyrrolysine", "naphthalene", "styrene", "pyrogallol")


def build_module():
    from funsuite_bgc_np.resources.naming import build_compound_stems

    return build_compound_stems


def fake_curated_root(tmp_path: Path) -> tuple[Path, dict[str, dict[str, str]]]:
    """A tiny ``curated_bgc`` installation (T512): two compounds of ``compounds.tsv``, one pending entry, and the manifest that records both tables."""
    import json

    from funsuite_bgc_np.curated_bgc import COMPOUND_COLUMNS, CuratedCompound

    root = tmp_path / "curated_bgc"
    root.mkdir()
    rows = [CuratedCompound(compound_key="gliotoxin", name="gliotoxin"), CuratedCompound(compound_key="fumitremorgin a", name="fumitremorgin A", sources=("funbgcs:FBGC00043",))]
    lines = ["\t".join(COMPOUND_COLUMNS), *("\t".join(row.to_row()[column] for column in COMPOUND_COLUMNS) for row in rows)]
    (root / "compounds.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    entry = {"accession": "BGC1", "version": "1", "status": "pending", "taxon": {"name": "x", "taxid": 1, "taxid_current": 1, "fungal": True}, "compounds": [{"name": "chanoclavine I"}]}
    (root / "mibig_entries.jsonl").write_text(json.dumps(entry) + "\n", encoding="utf-8")
    outputs = {n: {"sha256": hashlib.sha256((root / n).read_bytes()).hexdigest()} for n in ("compounds.tsv", "mibig_entries.jsonl")}
    manifest = {
        "builder_version": "4",
        "outputs": outputs,
        "sources": {"mibig": {"release": "5.0rc1 (pre-release)"}, "funbgcs": {"data_repo": {"repository": "ydmatsd/funbgcex-data", "commit": "8f01b43", "licence": "MIT"}}},
    }
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return root, outputs


def npatlas_tsv(tmp_path: Path, build: Any, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A tiny table in NPAtlas' layout (T735 part B) and a pin that names exactly its bytes: seven fungal compounds (one with two names, one with a blank piece, one
    systematic name, the five generic words) and a bacterium. No network."""
    columns = ["npaid", "compound_id", "compound_names", "compound_smiles", "origin_type", "genus"]
    rows = [
        ("NPA000001", "1", "Amichalasine A; Amichalasine B", "C", "Fungus", "Aspergillus"),
        ("NPA000002", "2", "Peptide P1", "C", "Fungus", "Penicillium"),
        ("NPA000003", "3", "Orotidine; ", "C", "Fungus", "Penicillium"),
        ("NPA000004", "4", "Ceramide;Resorcinol", "C", "Fungus", "Fusarium"),
        ("NPA000005", "5", "Structure II", "C", "Fungus", "Fusarium"),
        ("NPA000006", "6", "Tryprostatin B", "C", "Fungus", "Aspergillus"),
        ("NPA000007", "7", "2,3-dihydroxy-5,6-dimethyl benzaldehyde", "C", "Fungus", "Aspergillus"),
        ("NPA000008", "8", "Streptomycin", "C", "Bacterium", "Streptomyces"),
    ]
    path = tmp_path / "np_atlas_2024_03.tsv"
    path.write_bytes(("\n".join("\t".join(row) for row in (columns, *rows)) + "\n").encode("utf-8"))
    data = path.read_bytes()
    monkeypatch.setattr(build, "NPATLAS_BYTES", len(data))
    monkeypatch.setattr(build, "NPATLAS_SHA256", hashlib.sha256(data).hexdigest())
    monkeypatch.setattr(build, "NPATLAS_MD5", hashlib.md5(data).hexdigest())
    return path


def kegg_cache(tmp_path: Path, build: Any, monkeypatch: pytest.MonkeyPatch, *, hierarchy=None, links=None, compounds=None, notes=None) -> Path:
    """A build cache holding synthetic KEGG answers in the layout ``build_primary_metabolism_kos._get`` reads (T735), and a ``urlopen`` that fails: the tests make no request.

    The compounds: versiconal (the aflatoxin map and an overview map), tryprostatin B and fumagillol (one secondary map each), "Amino acid" (a secondary map; a generic stem),
    pyruvate and glutamate (a secondary map and a primary one), a compound on the shared map 00900 only, a compound on an overview map only, and one on no map."""
    import json
    import urllib.request

    def refuse(*_args, **_kwargs):
        raise AssertionError("a unit test asked KEGG")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    base = build._kegg()
    answers = {
        base.kegg_url("info/kegg"): "kegg\tKEGG (Kyoto Encyclopedia of Genes and Genomes)\n\tpathway        588  2026/11/09\n\tcompound    19,689  2026/11/10\n",
        base.RELEASE_NOTES: (notes or (lambda text: text))("<html><body><h3>Release 120.0, October 1, 2026</h3></body></html>"),
        base.kegg_url("get/br:br08901"): (hierarchy or (lambda text: text))(
            "+C\tMap number\n!\nAMetabolism\n"
            "B  Global and overview maps\nC    01100  Metabolic pathways\nC    01110  Biosynthesis of secondary metabolites\n"
            "B  Chemical structure transformation maps\nC    01007  Amino acid related enzymes\n"
            "B  Carbohydrate metabolism\nC    00010  Glycolysis / Gluconeogenesis\n"
            "B  Metabolism of terpenoids and polyketides\nC    00900  Terpenoid backbone biosynthesis\nC    00254  Aflatoxin biosynthesis\nC    00998  Fumagillin biosynthesis\n"
            "B  Biosynthesis of other secondary metabolites\nC    00404  Staurosporine biosynthesis\n"
        ),
        base.kegg_url("link/compound/pathway"): (links or (lambda text: text))(
            "path:map00254\tcpd:C20507\npath:map01100\tcpd:C20507\n"  # versiconal
            "path:map00404\tcpd:C20512\npath:map01110\tcpd:C20512\n"  # tryprostatin
            "path:map00998\tcpd:C22618\n"  # fumagillol
            "path:map00404\tcpd:C00001\n"  # amino acid
            "path:map00010\tcpd:C00022\npath:map00254\tcpd:C00022\n"  # pyruvate: a primary map as well
            "path:map00010\tcpd:C00025\npath:map00404\tcpd:C00025\n"  # glutamate
            "path:map00900\tcpd:C00448\n"  # the shared map is no secondary map
            "path:map01100\tcpd:C00099\n"  # an overview map only
            "path:ko00254\tcpd:C20507\n"  # a ko map line repeats a map
        ),
        base.kegg_url("list/compound"): (compounds or (lambda text: text))(
            "C00001\tAmino acid\nC00022\tPyruvate; Pyruvic acid\nC00025\tGlutamate; L-Glutamate\nC00099\tOverview only\nC00448\tFarnesyl diphosphate\n"
            "C20507\tVersiconal; Versiconal hemiacetal\nC20512\tTryprostatin B; Zzzzsynonym\nC22618\tFumagillol\nC99998\tNothing\n"
        ),
    }
    cache = tmp_path / "kegg-cache"
    kept = cache / "answers"
    kept.mkdir(parents=True, exist_ok=True)
    for url, text in answers.items():
        key_ = hashlib.sha256(url.encode()).hexdigest()[:24]
        (cache / f"{key_}.body").write_bytes(text.encode("utf-8"))
        (cache / f"{key_}.headers.json").write_text(json.dumps({"date": "Wed, 11 Nov 2026 20:38:37 GMT"}), encoding="utf-8")
        if url.endswith("list/compound"):
            (kept / "list_compound").write_bytes(text.encode("utf-8"))
    return cache



# ---------------------------------------------------------------------------------------------------------- cleaning


class TestTheCleaningRules:
    @pytest.mark.parametrize(
        "text, kw, expected",
        [
            # the Guidelines 2.A and 2.E: spelling, Greek letters, diacritics, lower case
            ("Sulphite reductase", {}, "sulfite reductase"),
            ("Haem peroxidase", {}, "heme peroxidase"),
            ("α-glucosidase", {}, "alpha-glucosidase"),
            ("Delta(24)-sterol reductase", {}, "Delta(24)-sterol reductase"),
            ("Protein spätzle 5", {}, "protein spatzle 5"),
            ("N-acyl-phosphatidylethanolamine-hydrolysing phospholipase D", {}, "N-acyl-phosphatidylethanolamine-hydrolyzing phospholipase D"),
            ("Acyl-CoA ligase", {}, "acyl-CoA ligase"),
            ("Two-component system histidine kinase", {}, "two-component system histidine kinase"),
            ("Smr domain-containing protein", {}, "Smr domain-containing protein"),  # a short acronym keeps its capital
            ("Transcription regulator precursor", {}, "transcription regulator"),
            ("Ferric/Cupric Reductase Transmembrane Component family protein", {}, "ferric/cupric reductase transmembrane component family protein"),
            ("FAD-dependent monooxygenase", {}, "FAD-dependent monooxygenase"),
            # symbols, locus tags, ORF names (the entry's own symbols, then patterns)
            ("Cytochrome P450 monooxygenase easK", {"symbols": ["easK"]}, "cytochrome P450 monooxygenase"),
            ("Acetyltransferase pyr8", {"symbols": ["pyr8"]}, "acetyltransferase"),
            ("Short-chain dehydrogenase/reductase AFUA_1G00990", {}, "short-chain dehydrogenase/reductase"),
            ("Putative amino acid/polyamine transporter MPH_07630_2", {}, "amino acid/polyamine transporter"),
            ("Smr domain-containing protein C11H11.03c", {}, "Smr domain-containing protein"),
            ("Esterase AN6793", {}, "esterase"),
            ("Nuclear pore complex protein Nup188", {}, "nuclear pore complex protein"),
            ("Serine/threonine-protein kinase SRPK3", {}, "serine/threonine-protein kinase"),
            ("ATP-dependent RNA helicase DDX19/DBP5", {}, "ATP-dependent RNA helicase"),
            ("Histone transcription regulator 3/CABIN1", {}, "histone transcription regulator 3/CABIN1"),
            ("Family of unknown function DUF6829", {}, "DUF6829"),
            ("Importin subunit alpha", {}, "importin subunit alpha"),
            ("Cytochrome P450 51", {}, "cytochrome P450 51"),
            ("DNA ligase IV", {}, "DNA ligase IV"),
            ("Cell cycle control protein CDC48", {"symbols": ["CDC48"]}, "cell cycle control protein"),
            # location, organism, hedging, homolog
            ("D-lactate dehydrogenase [cytochrome], mitochondrial", {}, "D-lactate dehydrogenase (cytochrome)"),
            ("Citrate synthase (peroxisomal)", {}, "citrate synthase"),
            ("Aspergillus nidulans esterase", {"organism": "Aspergillus nidulans (strain FGSC A4)"}, "esterase"),
            ("Putative esterase", {}, "esterase"),
            ("Probable lipase, putative", {}, "lipase"),
            ("Hsp12 homolog protein", {}, "Hsp12 protein"),
            # rewrites
            ("Zinc finger, C2H2-type", {}, "C2H2-type zinc finger"),
            ("Aldehyde dehydrogenase-like", {}, "aldehyde dehydrogenase-like protein"),
            ("Protein of unknown function DUF3435", {}, "DUF3435"),
        ],
    )
    def test_a_name_is_cleaned(self, text, kw, expected):
        cleaned = CLEAN.clean(text, **kw)
        assert cleaned.name == expected, cleaned

    @pytest.mark.parametrize(
        "text, kw, refusal",
        [
            ("Uncharacterized membrane protein", {}, "forbidden_first_word"),
            ("Uncharacterised oxidoreductase", {}, "forbidden_first_word"),  # American spelling first, then the block
            ("Protein RTA1", {"symbols": ["RTA1"]}, "generic_word"),
            ("Protein RTA1", {}, "generic_word"),  # the trailing symbol goes first, then nothing is left
            ("RAD51", {}, "bare_symbol"),
            ("phospholipid:diacylglycerol acyltransferase", {}, "forbidden_character"),
            ("Kinase; Hair keratin", {}, "forbidden_character"),
            ("Transporter (family", {}, "unbalanced_brackets"),
            ("Transporter, family 7", {}, "comma"),
            ("Conserved hypothetical protein", {}, "forbidden_phrase"),
            ("Protein involved in transport", {}, "forbidden_phrase"),
            ("Surface antigen precursor", {}, "forbidden_phrase"),
            ("Truncated esterase", {}, "forbidden_word"),
            ("ATP synthase subunit ATP1", {}, "dangling_last_word"),
            ("Enzyme EC 1.1.1.1", {}, "ec_number"),
            ("PF00067 domain protein", {}, "database_identifier"),
            ("Yeast amino acid transporter", {}, "forbidden_word"),
            ("large subunit ribosomal protein L4", {}, "forbidden_phrase"),
            ("Esterase 中", {}, "non_ascii"),
            ("", {}, "empty"),
            ("Putative", {}, "empty"),
        ],
    )
    def test_a_name_that_fails_the_qc_is_refused(self, text, kw, refusal):
        cleaned = CLEAN.clean(text, **kw)
        assert cleaned.name is None and cleaned.refusal == refusal, cleaned

    def test_an_enzyme_name_may_carry_a_colon(self):
        assert CLEAN.qc("phospholipid:diacylglycerol acyltransferase", enzyme=True) is None
        assert CLEAN.qc("phospholipid:diacylglycerol acyltransferase") == "forbidden_character"

    def test_a_partial_name_skips_the_checks_of_a_whole_name(self):
        assert CLEAN.clean("PAS", partial=True).name == "PAS" and CLEAN.clean("PAS").refusal == "bare_symbol"

    def test_the_pathway_test_reads_phrases_and_compound_names(self):
        stems = RULES.compounds.stems
        assert CLEAN.pathway_reason("gliotoxin biosynthesis protein", stems)
        assert "gliotoxin" in CLEAN.pathway_reason("gliotoxin methyltransferase", stems)
        assert "tryprostatin" in CLEAN.pathway_reason("tryprostatin B 6-hydroxylase", stems)  # neither MIBiG nor FunBGCs names tryprostatin itself (only spirotryprostatin, cyclotryprostatin): KEGG does (T735)
        assert CLEAN.pathway_reason("aflatoxin cluster protein", stems)
        assert CLEAN.pathway_reason("gliotoxin-induced protein", stems)  # a part of a hyphenated word counts
        assert CLEAN.family_reason("xanthocillin biosynthesis-associated", stems)
        assert CLEAN.pathway_reason("short-chain dehydrogenase/reductase", stems) is None
        assert CLEAN.symbol_reason("hydroxylase/desaturase AsaB-like") == "AsaB" and CLEAN.symbol_reason("Use1 family") == "Use1"
        assert CLEAN.symbol_reason("At2g23090-like") and CLEAN.symbol_reason("protein kinase") is None


# ---------------------------------------------------------------------------------------------------------- N1


class TestN1TheEnzymeName:
    def test_one_accepted_complete_ec_gives_enzymes_accepted_name(self):
        gene = gene_of(run([egg_ec("3.2.1.15"), hitec_ec("3.2.1.15")]))
        assert gene.ec == ["EC:3.2.1.15"]
        assert (gene.predicted_product, gene.predicted_product_source) == ("endo-polygalacturonase", "funsuite:N1_enzyme_name")
        assert gene.product == "endo-polygalacturonase" if gene.product_source != "input_annotation" else True
        assert gene.predicted_product_rule_version == "7"
        # the evidence the name rests on is the vote's rows, all of them among the gene's evidence ids
        assert set(gene.predicted_product_evidence_ids) == {s.evidence_id for v in gene.ec_votes if v.status == "accepted" for s in v.sources}
        assert set(gene.predicted_product_evidence_ids) <= set(gene.evidence_ids)

    def test_two_accepted_complete_ecs_give_bifunctional_in_ec_order(self):
        rows = [egg_ec("3.2.1.4"), hitec_ec("3.2.1.4"), egg_ec("1.1.1.1"), hitec_ec("1.1.1.1")]
        assert named(rows) == ("bifunctional alcohol dehydrogenase/cellulase", "N1_enzyme_name")

    def test_the_two_names_follow_the_order_of_the_domains_when_every_vote_has_a_position(self):
        def positioned(ec: str, start: int) -> list[AnnotationEvidence]:
            egg = ev("eggnog_mapper", "ec_number", f"EC:{ec}", qualifiers=egg_ec(ec).qualifiers, q_start=start, q_end=start + 50)
            return [egg, hitec_ec(ec)]

        rows = [*positioned("3.2.1.4", 10), *positioned("1.1.1.1", 300)]
        assert named(rows) == ("bifunctional cellulase/alcohol dehydrogenase", "N1_enzyme_name")

    def test_more_than_two_ecs_give_no_enzyme_name_and_the_ecs_stay(self):
        rows = [egg_ec(ec) for ec in ("3.2.1.4", "1.1.1.1", "3.2.1.15")] + [hitec_ec(ec) for ec in ("3.2.1.4", "1.1.1.1", "3.2.1.15")]
        gene = gene_of(run(rows))
        assert len(gene.ec) == 3 and gene.predicted_product is None

    def test_a_partial_ec_gives_no_enzyme_name_but_the_class_name(self):
        rows = [pfam("PF02458"), egg_ec("2.3.1.-"), hitec_ec("2.3.1.-")]
        gene = gene_of(run(rows))
        assert gene.ec == ["EC:2.3.1.-"]
        assert (gene.predicted_product, gene.predicted_product_source) == ("acyltransferase", "funsuite:N4_family_name")

    def test_a_preliminary_ec_is_named_by_its_own_enzyme_entry_never_by_its_sub_subclass_and_never_as_the_iubmb_s_t495(self):
        # 3.5.1.n3 is "created and used only in ENZYME and UniProtKB/Swiss-Prot" (an `n` serial): the name is the entry's own DE line, as UniProt
        # writes it. The sub-subclass name of enzclass.txt ("In linear amides") belongs to the PARTIAL EC 3.5.1.- and is never a product name.
        gene = gene_of(run([egg_ec("3.5.1.n3"), hitec_ec("3.5.1.n3")]))
        deformylase = "4-deoxy-4-formamido-L-arabinose-phosphoundecaprenol deformylase"
        assert gene.ec == ["EC:3.5.1.n3"] and (gene.predicted_product, gene.predicted_product_source) == (deformylase, "funsuite:N1_enzyme_name")
        assert NOM.accepted_name("3.5.1.n3") == deformylase and NOM.class_name("3.5.1.n3") == "In linear amides" != gene.predicted_product
        assert "iubmb" not in " ".join([gene.summary, *gene.predicted_product_inferences]).lower()
        partial = gene_of(run([egg_ec("3.5.1.-"), hitec_ec("3.5.1.-")]))
        assert partial.ec == ["EC:3.5.1.-"] and partial.predicted_product is None  # the class name goes in the vote, not in a product name

    def test_an_entry_still_marked_as_a_draft_by_enzyme_gives_no_enzyme_name_t751(self):
        # ExPASy's release of 04-Nov-2026 writes EC 1.2.8.2 as "TEMPLATE: aldehyde dehydrogenase (FAD-independent)": a drafting marker, not a name
        assert NOM.status("1.2.8.2").kind == "active" and NOM.accepted_name("1.2.8.2").startswith("TEMPLATE:")
        gene = gene_of(run([egg_ec("1.2.8.2"), hitec_ec("1.2.8.2")]))
        assert gene.ec == ["EC:1.2.8.2"] and gene.predicted_product_source != "funsuite:N1_enzyme_name"
        assert "TEMPLATE" not in (gene.predicted_product or "") and "TEMPLATE" not in gene.summary

    def test_one_family_alone_is_no_accepted_ec_and_gives_no_name(self):
        assert named([egg_ec("3.2.1.15")]) == (None, None)

    def test_a_compound_specific_enzyme_name_is_refused_outside_the_scaffold_rule(self):
        # 2.3.1.161 is "lovastatin nonaketide synthase": a name that carries a compound's name
        assert named([egg_ec("2.3.1.161"), hitec_ec("2.3.1.161")]) == (None, None)

    def test_a_scaffold_class_takes_an_enzyme_name_only_when_the_reference_family_supports_the_complete_ec(self, monkeypatch):
        base = [pfam("PF00109"), egg_ec("2.3.1.161"), hitec_ec("2.3.1.161")]
        # no reference: the EC is accepted (ORTH+ML) but a PKS gets the class's generic name
        gene = gene_of(run(base))
        assert gene.ec == ["EC:2.3.1.161"] and gene.predicted_product == "polyketide synthase" and gene.predicted_product_source == "funsuite:N4_family_name"
        # decision 56's four-digit identity makes a close reference propose the complete EC: the scaffold rule is then met
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "ec_depth_by_relation", {"R4": [[0.60, 4]]})
        gene = gene_of(run([*base, ref_ec(["2.3.1.161"], 0.8)]))
        assert "REF" in gene.ec_votes[0].families
        assert (gene.predicted_product, gene.predicted_product_source) == ("lovastatin nonaketide synthase", "funsuite:N1_enzyme_name")

    def test_a_class_that_contradicts_the_ec_leaves_no_enzyme_name(self):
        # a transcription-factor class is no enzyme family: every EC is vetoed (P17 veto a)
        rows = [tf_candidate(), egg_ec("3.2.1.15"), hitec_ec("3.2.1.15")]
        gene = gene_of(run(rows))
        assert gene.ec == [] and gene.predicted_product != "endo-polygalacturonase"

    def test_without_the_enzyme_release_the_votes_carry_no_name(self):
        gene = gene_of(run([egg_ec("3.2.1.15"), hitec_ec("3.2.1.15")], nomenclature=None))
        assert gene.predicted_product is None


# ---------------------------------------------------------------------------------------------------------- N2


class TestN2TheCoreArchitectureName:
    @pytest.mark.parametrize(
        "rows, expected",
        [
            ([pfam("PF00109")] + [antismash(d) for d in ("PKS_KS", "PKS_AT", "SAT", "PT")], "non-reducing polyketide synthase"),
            (
                [pfam("PF00109")] + [antismash(d) for d in ("PKS_KS", "PKS_AT", "PKS_DH", "PKS_KR", "PKS_ER", "kr_activity:active")],
                "highly reducing polyketide synthase",
            ),
            # no enoyl reductase domain: the reduction is partial as far as the protein's own domains show
            (
                [pfam("PF00109")] + [antismash(d) for d in ("PKS_KS", "PKS_AT", "PKS_DH", "PKS_KR", "kr_activity:active")],
                "partially reducing polyketide synthase",
            ),
            ([pfam("PF00109")] + [antismash(d) for d in ("PKS_KS", "PKS_AT", "PKS_DH", "PKS_KR", "MT", "kr_activity:active")], "partially reducing polyketide synthase"),
            ([pfam("PF00109"), pfam("PF00668")], "polyketide synthase-nonribosomal peptide synthetase"),
            ([pfam("PF00668")], "nonribosomal peptide synthetase"),
            ([pfam("PF00501"), pfam("PF00550", start=300, end=380)], "NRPS-like protein"),
            ([pfam("PF03936")], "terpene cyclase"),
            ([pfam("PF11991")], "dimethylallyl tryptophan synthase family prenyltransferase"),
            ([pfam("PF05141")], "isocyanide synthase"),
            ([pfam("PF00195")], "type III polyketide synthase"),
            ([pfam("PF01040")], "UbiA family prenyltransferase"),
        ],
    )
    def test_the_class_and_the_called_domains_give_the_name(self, rows, expected):
        assert named(rows) == (expected, "N2_core_architecture_name")

    def test_a_ketoreductase_antismash_reads_as_inactive_does_not_make_a_pks_highly_reducing(self):
        rows = [pfam("PF00109")] + [antismash(d) for d in ("PKS_KS", "PKS_AT", "PKS_DH", "PKS_KR", "kr_activity:inactive")]
        assert named(rows) == ("polyketide synthase", "N4_family_name")
        # ... nor partially reducing, and an enoyl reductase domain does not make up for it
        assert named([*rows, antismash("PKS_ER")]) == ("polyketide synthase", "N4_family_name")

    def test_a_reducing_pks_with_a_product_template_or_a_starter_unit_domain_is_not_named_by_its_reduction(self):
        reducing = [pfam("PF00109")] + [antismash(d) for d in ("PKS_KS", "PKS_AT", "PKS_DH", "PKS_KR", "kr_activity:active")]
        assert named([*reducing, antismash("PT")]) == ("non-reducing polyketide synthase", "N2_core_architecture_name")  # the rule of the PT domain comes first
        assert named([*reducing, antismash("SAT")]) == ("polyketide synthase", "N4_family_name")
        assert named([*reducing, antismash("PKS_ER"), antismash("SAT")]) == ("polyketide synthase", "N4_family_name")

    def test_a_hybrid_keeps_its_name_whatever_its_reducing_domains(self):
        reducing = [pfam("PF00109"), pfam("PF00668")] + [antismash(d) for d in ("PKS_KS", "PKS_AT", "PKS_DH", "PKS_KR", "kr_activity:active")]
        assert named(reducing) == ("polyketide synthase-nonribosomal peptide synthetase", "N2_core_architecture_name")

    def test_a_pks_with_no_called_architecture_gets_the_generic_class_name(self):
        assert named([pfam("PF00109")]) == ("polyketide synthase", "N4_family_name")

    def test_an_nrps_like_protein_that_has_a_condensation_domain_is_an_nrps(self):
        assert named([pfam("PF00501"), pfam("PF00550", start=300, end=380), pfam("PF00668", start=400, end=600)]) == (
            "nonribosomal peptide synthetase",
            "N2_core_architecture_name",
        )

    def test_a_class_below_e3_names_nothing(self):
        assert named([ev("interproscan_ingest", "domain", "PF00668", q_start=10, q_end=100, level_hint="E4", qualifiers={"member": "Pfam"})]) == (None, None)


# ---------------------------------------------------------------------------------------------------------- N3


class TestN3TheCharacterisedReferenceName:
    def test_a_confirmed_e1_reference_names_the_gene_with_the_symbol_removed(self):
        rows = confirmed(swissprot("Cytochrome P450 monooxygenase easK", identity=0.9, gene_names=("easK",), entry_name="EASK_ASPFU"))
        gene = gene_of(run(rows))
        assert gene.level == "E1"
        assert (gene.predicted_product, gene.predicted_product_source) == ("cytochrome P450 monooxygenase", "funsuite:N3_reference_name")
        assert gene.predicted_product_inferences == ["similar to AA sequence:UniProtKB:P12345"]
        assert len(gene.predicted_product_evidence_ids) == 1

    def test_the_identity_floor_of_the_taxon_relation_applies(self, monkeypatch):
        name = "Acetyltransferase pyr8"
        assert named(confirmed(swissprot(name, identity=0.85, gene_names=("pyr8",)))) == ("acetyltransferase", "N3_reference_name")
        assert named(confirmed(swissprot(name, identity=0.75, gene_names=("pyr8",)))) == (None, None)  # not_assessed takes the 0.80 row
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "product_ref_min_identity_by_relation", {"not_assessed": 0.70})
        assert named(confirmed(swissprot(name, identity=0.75, gene_names=("pyr8",)))) == ("acetyltransferase", "N3_reference_name")

    def test_the_row_s_own_taxon_relation_picks_the_floor_t437(self):
        """T437: the floors are decision 56's four-digit identities by the hit's relation (R0 and R1 0.80, R2 and R3 0.70; no row for R4 and R5)."""
        name = "Acetyltransferase pyr8"
        at = lambda relation, identity: named(confirmed(swissprot(name, identity=identity, gene_names=("pyr8",), relation=relation)))  # noqa: E731
        assert at("R2", 0.75) == ("acetyltransferase", "N3_reference_name") and at("R3", 0.75) == ("acetyltransferase", "N3_reference_name")
        assert at("R1", 0.75) == (None, None) and at("R0", 0.75) == (None, None)
        assert at("R1", 0.85) == ("acetyltransferase", "N3_reference_name")
        assert at("R4", 0.99) == (None, None) and at("R5", 0.99) == (None, None)
        assert at("not_assessed", 0.85) == ("acetyltransferase", "N3_reference_name")

    def test_a_same_species_donor_is_cited_as_such_in_the_inference_t437(self):
        """INSDC's own qualifier: ``similar to AA sequence (same species):UniProtKB:...`` for a donor flagged ``non_independent`` (R0-R2)."""
        cite = lambda relation: gene_of(run(confirmed(swissprot("Cytochrome P450 monooxygenase easK", identity=0.9, gene_names=("easK",), relation=relation)))).predicted_product_inferences  # noqa: E731
        assert cite("R2") == ["similar to AA sequence (same species):UniProtKB:P12345"]
        assert cite("R0") == ["similar to AA sequence (same species):UniProtKB:P12345"]
        assert cite("R3") == ["similar to AA sequence:UniProtKB:P12345"]
        assert cite(None) == ["similar to AA sequence:UniProtKB:P12345"]

    def test_a_relation_with_no_row_transfers_no_name(self, monkeypatch):
        monkeypatch.setattr("funsuite_bgc_np.bgc_annotate.ec_consensus.reference_relation", lambda row: "R4")
        assert named(confirmed(swissprot("Acetyltransferase pyr8", identity=0.99, gene_names=("pyr8",)))) == (None, None)

    def test_a_pathway_specific_name_transfers_only_from_the_genes_own_record(self):
        name = "Gliotoxin methyltransferase GliN"
        own = swissprot(name, identity=0.99, coverage=0.99, gene_names=("gliN",))
        assert named(confirmed(own)) == ("gliotoxin methyltransferase", "N3_reference_name")
        assert named(confirmed(swissprot(name, identity=0.90, coverage=0.99, gene_names=("gliN",)))) == (None, None)
        assert named(confirmed(swissprot(name, identity=0.99, coverage=0.90, gene_names=("gliN",)))) == (None, None)
        assert named(confirmed(swissprot("Gliotoxin biosynthesis protein GliK", identity=0.99, coverage=0.99, gene_names=("gliK",)))) == (
            "gliotoxin biosynthesis protein",
            "N3_reference_name",
        )  # the own record may carry a pathway-specific name; another reference may not
        assert named(confirmed(swissprot("Gliotoxin biosynthesis protein GliK", identity=0.9, gene_names=("gliK",)))) == (None, None)

    def test_an_e1_reference_that_shows_no_activity_gives_the_level_and_no_name(self):
        """T468 (decision 61): a phenotype, a pathway or a localisation experiment makes the reference an E1 reference; it names nothing."""
        rows = confirmed(swissprot("Cytochrome P450 monooxygenase easK", identity=0.9, gene_names=("easK",), activity=False))
        gene = gene_of(run(rows))
        assert gene.level == "E1" and gene.predicted_product_source != "funsuite:N3_reference_name"
        shown = confirmed(swissprot("Cytochrome P450 monooxygenase easK", identity=0.9, gene_names=("easK",)))
        assert named(shown) == ("cytochrome P450 monooxygenase", "N3_reference_name")

    def test_other_databases_and_unconfirmed_hits_are_never_transferred(self):
        assert named(confirmed(swissprot("Acetyltransferase pyr8", database="mibig", gene_names=("pyr8",)))) == (None, None)
        assert named(confirmed(swissprot("Acetyltransferase pyr8", e1=False, identity=0.95, gene_names=("pyr8",)))) == (None, None)

    def test_a_name_that_fails_the_qc_falls_through(self):
        assert named(confirmed(swissprot("Uncharacterized protein YLR046C", identity=0.99))) == (None, None)
        assert named(confirmed(swissprot("Protein RTA1", identity=0.99, gene_names=("RTA1",)))) == (None, None)

    def test_the_organism_of_the_reference_is_removed_from_its_name(self):
        rows = confirmed(swissprot("Aspergillus fumigatus esterase", identity=0.9, organism="Aspergillus fumigatus (strain Af293)"))
        assert named(rows) == ("esterase", "N3_reference_name")


# ---------------------------------------------------------------------------------------------------------- N4


class TestN4TheFamilyName:
    def test_a_tcdb_family_that_gave_the_class_names_the_gene(self):
        assert named([tc("2.A.1", level="family"), pfam("PF07690"), *tm()]) == ("MFS transporter", "N4_family_name")
        assert named([tc("2.A.3", level="family", tc_class="2"), *tm(n=2)]) == ("APC family transporter", "N4_family_name")
        assert named([tc("3.A.1", level="family", tc_class="3"), pfam("PF00664"), *tm(n=2)]) == ("ABC transporter", "N4_family_name")
        assert named([pfam("PF07690")]) == ("MFS transporter", "N4_family_name")  # the class's own name

    def test_a_tc_class_9_family_gives_no_name(self):
        assert named([tc("9.A.26", level="family", tc_class="9"), *tm(n=3)]) == (None, None)

    def test_a_tc_family_on_a_protein_with_no_transmembrane_segment_names_nothing(self):
        # P7: the TC family of a membrane class on a protein DeepTMHMM2 reads with no helix gives no transport class
        rows = [tc("2.A.3", level="family", tc_class="2"), ev("localization", "tm_topology", "DeepTMHMM2:OUTSIDE", q_start=1, q_end=100)]
        assert named(rows) == (None, None)

    def test_a_transcription_factor_is_named_after_its_dna_binding_domain(self):
        rows = [tf_candidate(), ev("transcription_factors", "tf_dbd_family", "IPR001138", qualifiers={})]
        assert named(rows) == ("Zn(II)2Cys6 transcription factor", "N4_family_name")
        rows = [tf_candidate(), ev("transcription_factors", "tf_dbd_family", "IPR004827", qualifiers={})]
        assert named(rows) == ("bZIP transcription factor", "N4_family_name")

    def test_a_transcription_factor_with_two_different_domains_or_none_is_not_named_here(self):
        two = [tf_candidate(), ev("transcription_factors", "tf_dbd_family", "IPR001138", qualifiers={}), ev("transcription_factors", "tf_dbd_family", "IPR004827", qualifiers={})]
        assert named(two) == (None, None)
        assert named([tf_candidate()]) == (None, None)
        conditional = [ev("transcription_factors", "tf_candidate", "conditional_only", level_hint="E4", qualifiers={})]
        assert named(conditional) == (None, None)

    def test_a_cazy_family_names_the_gene_and_two_catalytic_families_do_not(self):
        assert named([dbcan_family("GH28")]) == ("glycoside hydrolase family 28 protein", "N4_family_name")
        assert named([dbcan_family("GH5")]) == ("glycoside hydrolase family 5 protein", "N4_family_name")
        assert named([dbcan_family("AA3")]) == ("auxiliary activity family 3 protein", "N4_family_name")
        assert named([dbcan_family("GH28"), dbcan_family("GH5")]) == (None, None)

    def test_a_cazy_class_is_named_only_from_the_families_of_its_own_kind(self):
        # an AA family another annotator names does not make a glycoside hydrolase a "two families" gene
        rows = [dbcan_family("GH28"), dbcan_family("AA3"), ev("cupp", "cupp_group", "AA3:1.1", q_start=10, q_end=200, qualifiers={"family": "AA3"})]
        assert "AA3" in gene_of(run(rows)).summary  # dbCAN and CUPP name AA3 (P8's consensus) beside dbCAN's GH28
        assert named(rows) == ("glycoside hydrolase family 28 protein", "N4_family_name")

    def test_a_merops_family_names_a_peptidase_and_an_inhibitor_family_an_inhibitor(self):
        assert named([merops_row("S08", t_coverage=0.9)]) == ("S8 family peptidase", "N4_family_name")
        assert named([merops_row("I09", inhibitor=True, t_coverage=0.9)]) == ("I9 family peptidase inhibitor", "N4_family_name")
        assert named([merops_row("S33", homologue=True, t_coverage=0.9)]) == (None, None)  # T477: a non-peptidase homologue
        assert named([merops_row("S08", t_coverage=0.3)]) == (None, None)  # T340's floor

    def test_a_p450_is_named_cytochrome_p450_and_no_cyp_family_is_named(self):
        gene = gene_of(run([pfam("PF00067")]))
        assert (gene.predicted_product, gene.predicted_product_source) == ("cytochrome P450", "funsuite:N4_family_name")
        assert not re.search(r"\bCYP\d", gene.predicted_product)

    def test_a_class_at_e4_only_gives_no_name(self):
        assert named([ev("interproscan_ingest", "domain", "PF00067", q_start=10, q_end=100, level_hint="E4", qualifiers={"member": "Pfam"})]) == (None, None)

    def test_the_inferences_cite_the_family_row(self):
        gene = gene_of(run([tcdb_row("2.A.1"), pfam("PF07690"), *tm()]))
        assert gene.predicted_product_inferences == ["similar to AA sequence:TCDB:2.A.1.13.27"]


# ---------------------------------------------------------------------------------------------------------- N5


DEFINITION = "carbonic anhydrase [EC:4.2.1.1]"


class TestN5TheKoDefinition:
    def test_a_ko_both_annotators_give_names_the_gene_with_the_ec_brackets_removed(self):
        rows = [kofam_ko("K01673", ratio=1.5, ecs=["4.2.1.1"], definition=DEFINITION), egg_ko("K01673")]
        gene = gene_of(run(rows))
        assert (gene.predicted_product, gene.predicted_product_source) == ("carbonic anhydrase", "funsuite:N5_ko_definition")
        assert gene.predicted_product_inferences[0].startswith("profile:KOfam:K01673")

    def test_one_annotator_alone_does_not_name_the_gene(self):
        assert named([kofam_ko("K01673", ratio=1.5, ecs=["4.2.1.1"], definition=DEFINITION)]) == (None, None)
        assert named([egg_ko("K01673")]) == (None, None)
        assert named([kofam_ko("K01673", ratio=1.5, ecs=["4.2.1.1"], definition=DEFINITION), egg_ko("K00001")]) == (None, None)

    def test_a_ko_below_its_threshold_is_no_assignment(self):
        assert named([kofam_ko("K01673", ratio=0.7, ecs=["4.2.1.1"], definition=DEFINITION), egg_ko("K01673")]) == (None, None)

    def test_a_symbol_in_the_definition_is_removed(self):
        rows = [kofam_ko("K08857", ratio=2.0, definition="serine/threonine-protein kinase SRPK3"), egg_ko("K08857")]
        assert named(rows) == ("serine/threonine-protein kinase", "N5_ko_definition")

    def test_a_pathway_specific_definition_is_refused(self):
        rows = [kofam_ko("K20981", ratio=2.0, definition="lovastatin nonaketide synthase [EC:2.3.1.161]"), egg_ko("K20981")]
        assert named(rows) == (None, None)

    def test_a_specificity_flagged_ko_is_not_read(self):
        row = kofam_ko("K01673", ratio=1.5, ecs=["4.2.1.1"], definition=DEFINITION)
        flagged = ev("kofamscan", "kegg_ko", "K01673", qualifiers={**row.qualifiers, "ko_specificity": ["R3"]}, level_hint="E3", score=300.0, score_kind="bitscore")
        assert named([flagged, egg_ko("K01673")]) == (None, None)

    def test_a_definition_that_fails_the_qc_is_refused(self):
        rows = [kofam_ko("K00001", ratio=2.0, definition="uncharacterized protein"), egg_ko("K00001")]
        assert named(rows) == (None, None)


# ---------------------------------------------------------------------------------------------------------- N6


def ipr(accession: str, name: str, kind: str, start: int, end: int, *, pfam_id: str = "PF99999", gene: str = "G1") -> AnnotationEvidence:
    return ev(
        "interproscan_ingest",
        "domain",
        pfam_id,
        gene,
        q_start=start,
        q_end=end,
        qualifiers={"member": "Pfam", "interpro": accession, "interpro_description": name, "interpro_name": name, "interpro_type": kind},
    )


class TestN6TheInterproName:
    def test_a_family_that_covers_the_protein_names_it_a_family_protein(self):
        rows = [ipr("IPR900001", "Shikimate dehydrogenase", "Family", 10, 290)]
        assert named(rows, length=300) == ("shikimate dehydrogenase family protein", "N6_interpro_name")
        gene = gene_of(run(rows, length=300))
        assert gene.predicted_product_inferences == ["protein motif:Pfam:PF99999"]

    def test_a_family_that_covers_too_little_gives_way_to_the_domain_of_the_longest_coverage(self):
        rows = [
            ipr("IPR900001", "Shikimate dehydrogenase", "Family", 10, 100, pfam_id="PF90001"),
            ipr("IPR900002", "Protein kinase domain", "Domain", 120, 290, pfam_id="PF90002"),
            ipr("IPR900003", "GNAT domain", "Domain", 5, 60, pfam_id="PF90003"),
        ]
        assert named(rows, length=300) == ("protein kinase domain-containing protein", "N6_interpro_name")

    def test_a_family_tied_to_a_toxin_or_a_founding_member_is_replaced_by_the_domain_name(self):
        for family in ("Aflatoxin biosynthesis regulator", "Hri1 family", "Fusarinine C esterase SidJ"):
            rows = [ipr("IPR900001", family, "Family", 10, 290, pfam_id="PF90001"), ipr("IPR900002", "Esterase domain", "Domain", 20, 280, pfam_id="PF90002")]
            assert named(rows, length=300) == ("esterase domain-containing protein", "N6_interpro_name"), family
            # T778: with no domain the family takes the identifier form of the Guidelines (2.D), not "hypothetical protein"
            assert named(rows[:1], length=300) == ("PF90001 family protein", "N6c_signature_identifier"), family

    def test_a_homologous_superfamily_names_a_gene_only_through_a_signed_row(self):
        # the signed table names a superfamily: an entry the table does not list gives no name, a signed row gives its name, a signed `none` gives none
        assert named([ipr("IPR900001", "Armadillo-like helical", "Homologous_superfamily", 10, 290)], length=300) == (None, None)
        assert named([ipr("IPR001920", "Asp/Glu racemase", "Homologous_superfamily", 10, 290)], length=300) == ("Asp/Glu racemase family protein", "N6b_superfamily_name")
        assert named([ipr("IPR008964", "Invasin/intimin cell-adhesion fragments", "Homologous_superfamily", 10, 290)], length=300) == (None, None)
        # a superfamily the class map also names: the signed row names it (the class's name is read after every other rung, and says the same here)
        assert named([ipr("IPR011009", "Protein kinase-like domain superfamily", "Homologous_superfamily", 10, 290)], length=300) == ("protein kinase-like domain-containing protein", "N6b_superfamily_name")

    def test_without_the_protein_length_a_family_names_the_part_it_matches_and_never_the_whole(self):
        # T780: no length, no coverage: "family protein" (the whole protein) cannot be shown, "domain-containing protein" (the part) needs no length
        assert named([ipr("IPR900001", "Shikimate dehydrogenase", "Family", 10, 290)]) == ("shikimate dehydrogenase domain-containing protein", "N6_interpro_name")
        assert named([ipr("IPR900002", "GNAT domain", "Domain", 10, 100)]) == ("GNAT domain-containing protein", "N6_interpro_name")

    def test_an_unknown_function_entry_is_named_by_its_duf_or_by_its_identifier(self):
        assert named([ipr("IPR900001", "Protein of unknown function DUF3435", "Family", 10, 290)], length=300) == ("DUF3435 family protein", "N6_interpro_name")
        # nothing is left of "Domain of unknown function" once the phrase to avoid is taken out: the identifier of the signature names it (T778)
        assert named([ipr("IPR900001", "Domain of unknown function", "Domain", 10, 290)], length=300) == ("PF99999 domain-containing protein", "N6c_signature_identifier")

    def test_an_inverted_name_is_put_in_order_and_a_repeated_suffix_or_a_tied_name_is_not_a_stem(self):
        # T778: InterPro's "Head, qualifier" is put in order (the comma is avoided, 2.C; the organism is not part of a name, 2.E), never cleaned away
        assert named([ipr("IPR900001", "Rhodopsin domain, fungi", "Domain", 10, 290)], length=300) == ("rhodopsin domain-containing protein", "N6_interpro_name")
        # a name that already ends domain-containing is a Guidelines name and takes only "protein"
        assert named([ipr("IPR900001", "Multifunctional ankyrin repeat domain-containing protein", "Domain", 10, 290)], length=300) == (
            "multifunctional ankyrin repeat domain-containing protein", "N6_interpro_name",
        )
        # a family tied to a virus gives no name of its own, and a name that carries the words elsewhere is no stem: the identifier forms
        assert named([ipr("IPR900001", "Tobamovirus resistance", "Family", 10, 290)], length=300) == ("PF99999 family protein", "N6c_signature_identifier")
        assert named([ipr("IPR900001", "Alpha/beta hydrolase domain-containing protein 17C-like", "Domain", 10, 290)], length=300) == (
            "PF99999 domain-containing protein", "N6c_signature_identifier",
        )

    def test_an_ignored_member_is_not_read(self, monkeypatch):
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "reconcile_ignored_interproscan_members", ["Pfam"])
        assert named([ipr("IPR900002", "GNAT domain", "Domain", 10, 100)]) == (None, None)


# ---------------------------------------------------------------------------------------------------------- the ladder


class TestTheLadder:
    def test_the_first_rung_that_names_the_gene_wins(self):
        base = [pfam("PF00067")]
        assert named(base) == ("cytochrome P450", "N4_family_name")
        assert named([*base, egg_ec("1.14.-.-"), hitec_ec("1.14.-.-")])[1] == "N4_family_name"  # a partial EC names no enzyme
        # a complete EC outranks the class name
        assert named([*base, egg_ec("1.14.14.1"), hitec_ec("1.14.14.1")]) == ("unspecific monooxygenase", "N1_enzyme_name")

    def test_n7_is_no_name_and_the_product_is_hypothetical_protein(self):
        gene = gene_of(run([ev("localization", "signal_peptide", "SignalP:SignalP-Sec-SPI", q_start=1, q_end=20)]))
        assert gene.predicted_product is None and gene.predicted_product_source is None
        assert (gene.product, gene.product_source) == (NO_NAME_PRODUCT, "none")

    def test_a_gene_no_annotator_searched_has_no_name(self):
        result = reconcile(
            [GeneInput("G1", None, (BGC,), key("G1"), None)], [BgcContext(BGC, ("G1",), None)], {}, {}, [], res=None, nomenclature=NOM
        )
        assert gene_of(result).predicted_product is None

    def test_the_name_is_independent_of_the_input_labels(self):
        rows = [pfam("PF08241"), egg_ec("3.2.1.15"), hitec_ec("3.2.1.15")]
        by_key: dict[str, list[AnnotationEvidence]] = {}
        for row in rows:
            by_key.setdefault(str(row.seq_key), []).append(row)
        seen = set()
        for product, symbol in ((None, None), ("hypothetical protein", None), ("putative MFS transporter", "mfsA"), ("polyketide synthase", "pksA")):
            result = reconcile(
                [GeneInput("G1", None, (BGC,), key("G1"), None, symbol, product)], [BgcContext(BGC, ("G1",), None)], by_key, {}, DONE, nomenclature=NOM
            )
            gene = gene_of(result)
            seen.add((gene.predicted_product, gene.predicted_product_source, tuple(gene.predicted_product_evidence_ids), gene.role, gene.level, gene.protein_class))
        assert len(seen) == 1

    def test_a_predicted_name_becomes_the_product_only_where_the_input_product_is_uninformative(self):
        rows = [pfam("PF08241")]
        by_key = {str(rows[0].seq_key): rows}
        kept = reconcile([GeneInput("G1", None, (BGC,), key("G1"), None, "metA", "putative methyltransferase")], [BgcContext(BGC, ("G1",), None)], by_key, {}, DONE, nomenclature=NOM)
        taken = reconcile([GeneInput("G1", None, (BGC,), key("G1"), None, None, "uncharacterized protein")], [BgcContext(BGC, ("G1",), None)], by_key, {}, DONE, nomenclature=NOM)
        assert (gene_of(kept).product, gene_of(kept).product_source, gene_of(kept).predicted_product) == ("putative methyltransferase", "input_annotation", "SAM-dependent methyltransferase")
        assert (gene_of(taken).product, gene_of(taken).product_source) == ("SAM-dependent methyltransferase", "funsuite:N4_family_name")

    def test_the_name_moves_no_role_class_level_flag_or_conflict(self, monkeypatch):
        rows = [pfam("PF00067"), egg_ec("1.14.14.1"), hitec_ec("1.14.14.1")]
        base = run(rows)
        monkeypatch.setattr(naming, "predict_product", lambda *a, **k: None)
        without = run(rows)
        skip = {"product", "product_source", "predicted_product", "predicted_product_source", "predicted_product_evidence_ids", "predicted_product_rule_version", "predicted_product_inferences"}
        strip = lambda result: [{k: v for k, v in g.model_dump().items() if k not in skip} for g in result.genes]  # noqa: E731
        assert strip(base) == strip(without)
        assert gene_of(base).predicted_product == "unspecific monooxygenase" and gene_of(without).predicted_product is None

    def test_a_run_is_deterministic(self):
        rows = [pfam("PF08241"), egg_ec("3.2.1.15"), hitec_ec("3.2.1.15")]
        assert [g.model_dump() for g in run(rows).genes] == [g.model_dump() for g in run(list(reversed(rows))).genes]


class TestTheRecordedValues:
    def test_every_inference_is_an_insdc_value_and_every_evidence_id_is_the_genes(self):
        scenarios = [
            confirmed(swissprot("Acetyltransferase pyr8", identity=0.9, gene_names=("pyr8",))),
            [kofam_ko("K01673", ratio=1.5, ecs=["4.2.1.1"], definition=DEFINITION), egg_ko("K01673")],
            [tcdb_row("2.A.1"), pfam("PF07690"), *tm()],
            [ipr("IPR900001", "Shikimate dehydrogenase", "Family", 10, 290)],
            [pfam("PF00109")] + [antismash(d) for d in ("PKS_KS", "PKS_AT", "SAT", "PT")],
        ]
        for rows in scenarios:
            gene = gene_of(run(rows, length=300))
            assert gene.predicted_product, rows
            assert gene.predicted_product_inferences and all(INFERENCE_PATTERN.match(i) for i in gene.predicted_product_inferences)
            assert set(gene.predicted_product_evidence_ids) <= set(gene.evidence_ids) | {r.evidence_id for r in rows}

    def test_at_most_the_configured_number_of_inferences_is_cited(self, monkeypatch):
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "product_max_inferences", 1)
        rows = [pfam("PF00109")] + [antismash(d) for d in ("PKS_KS", "PKS_AT", "SAT", "PT")]
        assert len(gene_of(run(rows)).predicted_product_inferences) == 1

    def test_a_name_never_carries_a_forbidden_part_whatever_rung_it_came_from(self):
        """Acceptance: no predicted name has an organism name, symbol, identifier or hedge word, and a compound's name only from N1
        under the scaffold rule or N3 at R0."""
        scenarios = [
            confirmed(swissprot("Putative cytochrome P450 monooxygenase easK AFUA_2G17980", identity=0.9, gene_names=("easK",))),
            confirmed(swissprot("Probable esterase AN6793", identity=0.9)),
            confirmed(swissprot("Haem peroxidase, mitochondrial", identity=0.9)),
            [kofam_ko("K08857", ratio=2.0, definition="putative serine/threonine-protein kinase SRPK3"), egg_ko("K08857")],
        ]
        for rows in scenarios:
            name = gene_of(run(rows)).predicted_product
            assert name, rows
            assert not re.search(r"\b(putative|probable|possible|predicted|homolog\w*|ortholog\w*|mitochondrial)\b", name, re.I), name
            assert not re.search(r"[A-Z]{2,}_?\d|\bEC\b|AFUA|\d+\.\d+\.\d+|haem", name), name
            assert not CLEAN.pathway_reason(name, RULES.compounds.stems), name


# ---------------------------------------------------------------------------------------------------------- mutants


def mutate(monkeypatch, old: str, new: str) -> None:
    """Load ``product_names`` with ``old`` replaced by ``new`` (once) as the module reconciliation calls: a mutant a test must catch."""
    import sys
    from types import ModuleType

    source = Path(product_names.__file__).read_text(encoding="utf-8")
    assert source.count(old) == 1, f"the mutant's text is not in product_names.py once: {old!r}"
    name = "funsuite_bgc_np.bgc_annotate._product_names_mutant"
    module = ModuleType(name)
    module.__package__ = "funsuite_bgc_np.bgc_annotate"
    module.__file__ = product_names.__file__
    monkeypatch.setitem(sys.modules, name, module)
    exec(compile(source.replace(old, new), product_names.__file__, "exec"), module.__dict__)
    import funsuite_bgc_np.bgc_annotate as package

    monkeypatch.setattr(package, "product_names", module)


SPECIFIC = rc.parse_resources(
    (RESOURCES / rc.POLICIES_FILE).read_text(),
    (RESOURCES / rc.CLASS_MAP_FILE).read_text(),
    (RESOURCES / rc.KO_FILE).read_text(),
    (RESOURCES / "tf" / "te_domains.tsv").read_text(),
    (RESOURCES / "kegg" / "ko_specificity.tsv").read_text().rstrip("\n") + "\nK99999\talcohol dehydrogenase of one pathway [EC:1.1.1.1]\t1\t0\t0\t0\n",
)


NO_SPECIFIC_ECS = dataclasses.replace(rc.load_resources(), product_specific_ecs=frozenset())


def scenarios() -> dict[str, tuple[str | None, str | None]]:
    """One answer for each behaviour a mutant below breaks."""
    pks_ec = [pfam("PF00109"), egg_ec("2.3.1.85"), hitec_ec("2.3.1.85")]  # serial EC 2.3.1.85, a name no PKS gets without a close reference
    return {
        "scaffold": named(pks_ec),
        "compound": named([egg_ec("2.3.1.161"), hitec_ec("2.3.1.161")], res=NO_SPECIFIC_ECS),  # the compound's name alone refuses it
        "floor": named(confirmed(swissprot("Acetyltransferase pyr8", identity=0.75, gene_names=("pyr8",)))),
        "own_record": named(confirmed(swissprot("Gliotoxin methyltransferase GliN", identity=0.9, coverage=0.99, gene_names=("gliN",)))),
        "agreement": named([kofam_ko("K01673", ratio=1.5, ecs=["4.2.1.1"], definition=DEFINITION)]),
        "family_coverage": named([ipr("IPR900001", "Shikimate dehydrogenase", "Family", 10, 100)], length=300),
        "class_level": named([ev("interproscan_ingest", "domain", "PF00067", q_start=10, q_end=100, level_hint="E4", qualifiers={"member": "Pfam"})]),
        "homologue": named([merops_row("I09", inhibitor=True, homologue=True, t_coverage=0.9)]),
        "cazy_own": named([dbcan_family("GH28"), dbcan_family("AA3"), ev("cupp", "cupp_group", "AA3:1.1", q_start=10, q_end=200, qualifiers={"family": "AA3"})]),
        "two_catalytic": named([dbcan_family("GH28"), dbcan_family("GH5")]),
        "specific_ec": named([egg_ec("1.1.1.1"), hitec_ec("1.1.1.1")], res=SPECIFIC),
        "limit": named([egg_ec(ec) for ec in ("3.2.1.4", "1.1.1.1", "3.2.1.15")] + [hitec_ec(ec) for ec in ("3.2.1.4", "1.1.1.1", "3.2.1.15")]),
    }


@pytest.mark.parametrize(
    "old, new, broken",
    [
        ("        if scaffold and not reference_supports:\n            return None", "        if False:\n            return None", "scaffold"),
        ("            if ctx.rules.name_rules.pathway_reason(vote.enzyme_name, stems):\n                return None", "            if False:\n                return None", "compound"),
        ("vote.ec.removeprefix(\"EC:\") in ctx.res.product_specific_ecs", "False", "specific_ec"),
        ("        if floor is None or (ref.identity or 0.0) < float(floor):", "        if floor is None:", "floor"),
        ("        if ctx.rules.name_rules.pathway_reason(cleaned.name, stems) and not own:", "        if ctx.rules.name_rules.pathway_reason(cleaned.name, stems) and False:", "own_record"),
        ("        if not agreeing:\n            continue", "        if False:\n            continue", "agreement"),
        ("        if cover is None or cover < minimum:\n            under_floor.append(entry)", "        if cover is None:\n            under_floor.append(entry)", "family_coverage"),
        ("    return {m.klass.id: m for m in self.call.class_matches if _rank(m.level) <= limit}", "    return {m.klass.id: m for m in self.call.class_matches}", "class_level"),
        ("        and r.qualifiers.get(\"non_peptidase_homologue\") is not True\n", "", "homologue"),
        ("    families = {f: r for f, r in families.items() if not own or f.startswith(tuple(own))}\n", "", "cazy_own"),
        ("    if len(chosen) != 1:\n        return None\n    family, found", "    if not chosen:\n        return None\n    family, found", "two_catalytic"),
        ("len(votes) > int(ctx.policy.setting(\"enzyme_max_ecs\", ctx.values))", "False", "limit"),
    ],
)
def test_a_mutant_of_the_rungs_is_caught(monkeypatch, old, new, broken):
    expected = scenarios()
    mutate(monkeypatch, old, new)
    assert scenarios()[broken] != expected[broken], broken
    others = {k for k, v in scenarios().items() if v != expected[k]}
    assert broken in others


class TestN1RefusesTheEcsOfPathwaySpecificOrthologs:
    def test_an_ec_the_definition_of_a_flagged_ko_lists_gives_no_enzyme_name(self):
        text = (RESOURCES / "kegg" / "ko_specificity.tsv").read_text()
        flagged = text.rstrip("\n") + "\nK99999\tpolygalacturonase of one pathway [EC:3.2.1.15]\t1\t0\t0\t0\n"
        res = resources_with()  # the package's own
        assert "3.2.1.15" not in res.product_specific_ecs
        other = rc.parse_resources(
            (RESOURCES / rc.POLICIES_FILE).read_text(), (RESOURCES / rc.CLASS_MAP_FILE).read_text(), (RESOURCES / rc.KO_FILE).read_text(),
            (RESOURCES / "tf" / "te_domains.tsv").read_text(), flagged,
        )
        assert "3.2.1.15" in other.product_specific_ecs
        rows = [egg_ec("3.2.1.15"), hitec_ec("3.2.1.15")]
        assert named(rows, res=res) == ("endo-polygalacturonase", "N1_enzyme_name")
        assert named(rows, res=other) == (None, None)

    def test_the_package_table_flags_the_ecs_of_the_af293_compound_enzymes(self):
        specific = rc.load_resources().product_specific_ecs
        assert {"1.3.1.100", "1.1.1.332", "1.14.14.118"} <= specific  # chanoclavine-I aldehyde reductase, dehydrogenase, tryprostatin B 6-hydroxylase
