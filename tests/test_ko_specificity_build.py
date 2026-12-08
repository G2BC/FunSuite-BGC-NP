"""T493: the maintainer script that writes ``resources/kegg/ko_specificity.tsv`` (``build_ko_specificity.py``).

The script needs the network and nothing else reads what it reads, so these tests run it offline on a cache of KEGG-shaped
answers they write themselves (the script's own cache format: a body and headers per URL), and test its functions on lines
copied from KEGG's real answers of 2026-10-28 (the queries recorded in the table's header). The committed table is tested
against the reconciliation in ``test_annotation_reconcile.py``.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
from pathlib import Path

import pytest
import yaml

from funsuite_bgc_np.bgc_annotate import ko_evidence

REPO = Path(__file__).resolve().parents[1]
KEGG = REPO / "src" / "funsuite_bgc_np" / "resources" / "kegg"


@pytest.fixture(scope="module")
def build():
    spec = importlib.util.spec_from_file_location("build_ko_specificity_under_test", KEGG / "build_ko_specificity.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# KEGG's answers, shortened to the entries the checks name (the lines are KEGG's own).
LIST_KO = "\n".join(
    [
        "K00002\tAKR1A1, adh; alcohol dehydrogenase (NADP+) [EC:1.1.1.2]",
        "K00791\tmiaA, TRIT1, MOD5; tRNA dimethylallyltransferase [EC:2.5.1.75]",
        "K01113\tphoD; alkaline phosphatase D [EC:3.1.3.1]",
        "K01593\tDDC, TDC; aromatic-L-amino-acid/L-tryptophan decarboxylase [EC:4.1.1.28 4.1.1.105]",
        "K01915\tglnA, GLUL; glutamine synthetase [EC:6.3.1.2]",
        "K03688\tubiB, aarF; ubiquinone biosynthesis protein",
        "K07257\tspsF; spore coat polysaccharide biosynthesis protein SpsF",
        "K15390\tPSOA; pseurotin A synthetase, hybrid polyketide synthase / nonribosomal peptide synthetase",
        "K15391\tCPAA; cyclopiazonic acid synthetase, hybrid polyketide synthase / nonribosomal peptide synthetase",
        "K15394\tACE1; hybrid polyketide synthase / nonribosomal peptide synthetase ACE1",
        "K20981\tLOVB; lovastatin nonaketide synthase [EC:2.3.1.161]",
        "K21445\tCYP5081A1, HELB1; helvolic acid biosynthesis cytochrome P450 monooxygenase",
        "K22726\tCYP5081B1, HELB2; helvolic acid biosynthesis cytochrome P450 monooxygenase",
        "K22727\tCYP5081C1, HELB4; helvolic acid biosynthesis cytochrome P450 monooxygenase",
        "K22728\tCYP5081D1, HELB3; helvolic acid biosynthesis cytochrome P450 monooxygenase",
        "K22905\tnovA; novobiocin biosynthesis protein",
        "K23080\tmvaA; hydroxymethylglutaryl-CoA reductase [EC:1.1.1.34]",
    ]
)
BR08901 = "\n".join(
    [
        "+C\tBRITE hierarchy",
        "AMetabolism",
        "B  Global and overview maps",
        "C    01100  Metabolic pathways",
        "C    01110  Biosynthesis of secondary metabolites",
        "B  Carbohydrate metabolism",
        "C    00010  Glycolysis / Gluconeogenesis",
        "B  Amino acid metabolism",
        "C    00350  Tyrosine metabolism",
        "C    00250  Alanine, aspartate and glutamate metabolism",
        "B  Metabolism of terpenoids and polyketides",
        "C    00900  Terpenoid backbone biosynthesis",
        "C    00909  Sesquiterpenoid and triterpenoid biosynthesis",
        "B  Biosynthesis of other secondary metabolites",
        "C    00901  Indole alkaloid biosynthesis",
        "C    00997  Biosynthesis of various other secondary metabolites",
        "B  Chemical structure transformation maps",
        "C    01061  Biosynthesis of phenylpropanoids",
        "AHuman Diseases",
        "B  Cancer: overview",
        "C    05200  Pathways in cancer",
        "!",
    ]
)
LINK_KO_PATHWAY = "\n".join(
    [
        "path:map00010\tko:K00002",
        "path:ko00010\tko:K00002",
        "path:map01100\tko:K00002",
        "path:map00350\tko:K01593",
        "path:map00901\tko:K01593",
        "path:map01100\tko:K01593",
        "path:map00250\tko:K01915",
        "path:map00900\tko:K23080",
        "path:map01100\tko:K23080",
        "path:map00997\tko:K20981",
        "path:ko00997\tko:K20981",
        "path:map01100\tko:K20981",
        "path:map01110\tko:K20981",
        "path:map05200\tko:K01113",
        "path:map00909\tko:K00791",
    ]
)
BR_KO00002 = "\n".join(
    [
        "+C\tBRITE hierarchy",
        "A<b>Pathway modules</b>",
        "B  Biosynthesis of terpenoids and polyketides",
        "C    Terpenoid backbone biosynthesis",
        "D      M00095  C5 isoprenoid biosynthesis, mevalonate pathway [PATH:map00900 map01100 map01110]",
        "C    Macrolide biosynthesis",
        "D      M00774  Erythromycin biosynthesis [PATH:map00522]",
        "B  Biosynthesis of other secondary metabolites",
        "C    Biosynthesis of other fungal compounds",
        "D      M00893  Lovastatin biosynthesis, malonyl-CoA => lovastatin acid [PATH:map00997 map01100 map01110]",
        "B  Carbohydrate metabolism",
        "C    Central carbohydrate metabolism",
        "D      M00001  Glycolysis (Embden-Meyerhof pathway), glucose => pyruvate [PATH:map00010 map01100]",
        "!",
    ]
)
LINK_MODULE_KO = "\n".join(
    [
        "ko:K00002\tmd:M00001",
        "ko:K00002\tmd:M00893",
        "ko:K20981\tmd:M00893",
        "ko:K23080\tmd:M00095",
        "ko:K22905\tmd:M00774",
    ]
)
BR_KO01008 = "\n".join(
    [
        "+E\tPolyketide biosynthesis proteins",
        "!",
        "APolyketide synthase (PKS)",
        "B  PKS-NRPS hybrid",
        "C    Fungal",
        "D      K15390  PSOA; pseurotin A synthetase, hybrid polyketide synthase / nonribosomal peptide synthetase",
        "D      K15391  CPAA; cyclopiazonic acid synthetase, hybrid polyketide synthase / nonribosomal peptide synthetase",
        "D      K15394  ACE1; hybrid polyketide synthase / nonribosomal peptide synthetase ACE1",
        "B  Iterative type I PKS",
        "E        K20981  LOVB; lovastatin nonaketide synthase [EC:2.3.1.161]",
        "!",
    ]
)
INFO = (
    "kegg\tKEGG (Kyoto Encyclopedia of Genes and Genomes)\n\tpathway        587  2026/10/28\n\tbrite          205  2026/10/28\n"
    "\tmodule         583  2026/10/28\n\tko          28,550  2026/10/28\n"
)
RELEASE_NOTES = "<html><body><h1>KEGG Release 120.0, October 1, 2026</h1></body></html>"


def write_cache(build, directory: Path, **overrides: str) -> Path:
    """The script's own cache (a body and a headers file per URL) holding the answers above."""
    base = build._primary()
    answers = {
        "info/kegg": INFO,
        "list/ko": LIST_KO,
        "get/br:br08901": BR08901,
        "link/ko/pathway": LINK_KO_PATHWAY,
        "get/br:ko00002": BR_KO00002,
        "link/module/ko": LINK_MODULE_KO,
        "get/br:ko01008": BR_KO01008,
        **overrides,
    }
    directory.mkdir(parents=True, exist_ok=True)
    urls = {base.kegg_url(path): text for path, text in answers.items()}
    urls[base.RELEASE_NOTES] = RELEASE_NOTES
    for url, text in urls.items():
        name = hashlib.sha256(url.encode()).hexdigest()[:24]
        (directory / f"{name}.body").write_bytes(text.encode("utf-8"))
        (directory / f"{name}.headers.json").write_text(json.dumps({"date": "Wed, 28 Oct 2026 12:00:00 GMT"}), encoding="utf-8")
    return directory


class TestTheAnswersParsed:
    def test_the_ko_list_the_links_and_the_hierarchies(self, build):
        definitions = build.parse_ko_list(LIST_KO)
        assert definitions["K20981"] == "LOVB; lovastatin nonaketide synthase [EC:2.3.1.161]" and len(definitions) == 17
        assert build.parse_pathway_links(LINK_KO_PATHWAY)["K20981"] == {"00997", "01100", "01110"}  # the path:ko lines repeat the maps
        assert build.parse_module_links(LINK_MODULE_KO)["K00002"] == {"M00001", "M00893"}
        modules = build.module_hierarchy(BR_KO00002)
        assert modules["M00893"] == ("Biosynthesis of other secondary metabolites", "Biosynthesis of other fungal compounds")
        assert modules["M00095"] == ("Biosynthesis of terpenoids and polyketides", "Terpenoid backbone biosynthesis")
        assert build.brite_members(BR_KO01008) == {"K15390", "K15391", "K15394", "K20981"}  # levels D and E alike

    def test_the_answers_that_break_the_format_stop_the_script(self, build):
        for parse, text in ((build.parse_ko_list, ""), (build.parse_ko_list, "K1\tx"), (build.parse_pathway_links, "x\ty"), (build.brite_members, "!")):
            with pytest.raises(SystemExit):
                parse(text)

    def test_the_gene_symbols_are_not_part_of_the_definition(self, build):
        assert build.definition_body("CYP5081A1, HELB1; helvolic acid biosynthesis cytochrome P450 monooxygenase") == "helvolic acid biosynthesis cytochrome P450 monooxygenase"
        assert build.definition_body("hybrid polyketide synthase; second part") == "hybrid polyketide synthase; second part"  # a space: no symbols
        assert build.definition_body("ubiquinone biosynthesis protein") == "ubiquinone biosynthesis protein"


class TestR3:
    @pytest.fixture
    def patterns(self, build):
        return build.Patterns((KEGG / "ko_specificity_patterns.yaml").read_text(encoding="utf-8"))

    @pytest.mark.parametrize(
        ("definition", "compound"),
        [
            ("CYP5081A1, HELB1; helvolic acid biosynthesis cytochrome P450 monooxygenase", "helvolic acid"),
            ("PSOF; pseurotin biosynthesis cytochrome P450", "pseurotin"),
            ("GLIK; gliotoxin/aspirochlorine biosynthesis protein", "gliotoxin/aspirochlorine"),
            ("novA; novobiocin biosynthesis protein", "novobiocin"),
            ("K23; extracellular factor (EF) 3-hydroxypalmitic acid methyl ester biosynthesis protein", "extracellular factor (EF) 3-hydroxypalmitic acid methyl ester"),
        ],
    )
    def test_a_definition_that_names_the_compound_one_pathway_makes(self, patterns, definition, compound):
        assert patterns.compound(definition) == compound

    @pytest.mark.parametrize(
        "definition",
        [
            "ubiB, aarF; ubiquinone biosynthesis protein",
            "spsF; spore coat polysaccharide biosynthesis protein SpsF",
            "rfbN, wbaN; O-antigen biosynthesis alpha-1,3-rhamnosyltransferase [EC:2.4.1.377]",
            "wbdB; O157-antigen biosynthesis protein",
            "flhF; flagellar biosynthesis protein FlhF",
            "tcpJ; toxin coregulated pilus biosynthesis protein J",
            "cobW; cobalamin biosynthesis protein CobW",
            "DPH3; diphthamide biosynthesis protein 3",
            "mnmC; tRNA 5-methylaminomethyl-2-thiouridine biosynthesis bifunctional protein",
            "K23448; MFS transporter, DHA1 family, staphyloferrin A biosynthesis protein",
            "K22711; LysR family transcriptional regulator, pyoluteorin biosynthesis regulator",
            "K22105; TetR/AcrR family transcriptional regulator, fatty acid biosynthesis regulator",
            "alcohol dehydrogenase (NADP+) [EC:1.1.1.2]",
            "K03; protein with no word before 'biosynthesis' at the start",
        ],
    )
    def test_the_cells_own_structures_cofactors_regulators_and_other_definitions_are_not_compounds(self, patterns, definition):
        assert patterns.compound(definition) is None

    def test_the_pattern_list_is_reviewed_and_every_exclusion_says_why(self, patterns):
        document = yaml.safe_load((KEGG / "ko_specificity_patterns.yaml").read_text(encoding="utf-8"))
        assert document["curation_status"] == "reviewed" and "decision_card" not in document
        assert document["not_compound_specific"] and all(entry["why"] and entry["regex"] for entry in document["not_compound_specific"])
        assert len(patterns.sha256) == 64

    def test_the_committed_table_records_the_pattern_list_it_was_built_from(self, patterns):
        # the table's header carries the patterns' version, status and checksum: a change to the list that is not written
        # into the table would leave the table claiming a provenance it does not have
        recorded = ko_evidence.load_specificity().header["r3_patterns"]
        assert recorded["file"] == "ko_specificity_patterns.yaml"
        assert (recorded["version"], recorded["curation_status"], recorded["sha256"]) == ("1", "reviewed", patterns.sha256)


class TestTheFlags:
    @pytest.fixture
    def flags(self, build):
        patterns = build.Patterns((KEGG / "ko_specificity_patterns.yaml").read_text(encoding="utf-8"))
        definitions = build.parse_ko_list(LIST_KO)
        hierarchy = build._primary().map_hierarchy(BR08901)
        secondary, overview = build.secondary_metabolite_maps(hierarchy)
        maps = build.parse_pathway_links(LINK_KO_PATHWAY)
        modules = build.parse_module_links(LINK_MODULE_KO)
        secondary_modules = build.secondary_metabolite_modules(build.module_hierarchy(BR_KO00002))
        pks = build.brite_members(BR_KO01008)
        return {
            ko: build.flags_of(
                ko,
                definition,
                maps=maps,
                secondary_maps=secondary,
                overview_maps=overview,
                modules=modules,
                secondary_modules=secondary_modules,
                pks_members=pks,
                patterns=patterns,
            )
            for ko, definition in definitions.items()
        }

    def test_the_secondary_metabolite_and_overview_maps(self, build):
        secondary, overview = build.secondary_metabolite_maps(build._primary().map_hierarchy(BR08901))
        assert secondary == {"00909", "00901", "00997"}  # 00900 is shared with sterol and ubiquinone synthesis
        assert overview == {"01100", "01110", "01061"}

    def test_lovb_is_r1_r2_and_r4(self, flags):
        assert flags["K20981"] == ("R1", "R2", "R4")  # its maps are secondary-metabolite (the overview maps do not count), BRITE, M00893

    def test_the_hybrid_pks_nrps_are_r2_the_helvolic_acid_p450s_r3(self, flags):
        for ko in ("K15390", "K15391", "K15394"):
            assert flags[ko] == ("R2",), ko
        for ko in ("K21445", "K22726", "K22727", "K22728"):
            assert flags[ko] == ("R3",), ko

    def test_primary_metabolism_is_unflagged(self, flags):
        for ko in ("K00002", "K01593", "K01113", "K01915", "K03688", "K07257", "K23080"):
            assert flags[ko] == (), ko
        # K00002 is in the secondary module M00893 AND the primary M00001: R4 needs every module; K01593 has a primary map too
        # (tyrosine metabolism); K23080 is only in map00900 and module M00095, which are shared; K01113 is in a disease map

    def test_a_ko_with_only_secondary_maps_is_r1_and_a_ko_with_no_map_is_not(self, flags):
        assert flags["K00791"] == ("R1",)  # only map00909 here (the real KO also sits in the cytokinin map): a pure R1
        assert flags["K22905"] == ("R3", "R4")  # novobiocin: the definition and the module M00774
        assert flags["K15394"] == ("R2",)  # no map, no module


class TestTheBuild:
    def test_the_table_from_a_cache_is_what_the_reader_reads(self, build, tmp_path):
        cache = write_cache(build, tmp_path / "cache")
        header, rows = build.build(cache)
        text = build.render(header, rows)
        table = ko_evidence.parse_specificity(text)
        assert [ko for ko, _d, _f in rows] == list(table.flags)
        assert table.flags["K20981"] == ("R1", "R2", "R4") and table.flags["K21445"] == ("R3",)
        assert "K00002" not in table.flags
        assert header["read_on"] == "2026-10-28" and header["release"]["kegg"] == "KEGG Release 120.0, October 1, 2026"
        assert header["counts"]["kos_in_kegg"] == 17 and header["counts"]["kos_flagged"] == len(rows)
        assert header["curation_status"] == "reviewed"
        urls = [query["url"] for query in header["queries"]]
        assert urls[0] == "https://rest.kegg.jp/info/kegg" and len(urls) == 8
        for query in header["queries"]:
            assert re.fullmatch(r"[0-9a-f]{64}", query["sha256"])
        assert table.header["r3_patterns"]["sha256"] == build.Patterns((KEGG / "ko_specificity_patterns.yaml").read_text(encoding="utf-8")).sha256

    def test_the_same_answers_give_the_same_bytes(self, build, tmp_path):
        cache = write_cache(build, tmp_path / "cache")
        assert build.render(*build.build(cache)) == build.render(*build.build(cache))

    def test_the_check_option_compares_without_writing(self, build, tmp_path, monkeypatch, capsys):
        cache = write_cache(build, tmp_path / "cache")
        target = tmp_path / "ko_specificity.tsv"
        monkeypatch.setattr(build, "OUTPUT", target)
        assert build.main(["--cache", str(cache)]) == 0 and target.is_file()
        assert build.main(["--cache", str(cache), "--check"]) == 0
        target.write_text(target.read_text(encoding="utf-8") + "K99999\tx\t1\t0\t0\t0\n", encoding="utf-8")
        assert build.main(["--cache", str(cache), "--check"]) == 1
        assert "differs from today's answers" in capsys.readouterr().out

    def test_the_script_stops_when_kegg_no_longer_says_what_is_cited(self, build, tmp_path):
        weaker = LINK_KO_PATHWAY.replace("path:map00997\tko:K20981", "path:map00010\tko:K20981")  # LovB on a primary map: no R1
        with pytest.raises(SystemExit, match="K20981: the cited flags are"):
            build.build(write_cache(build, tmp_path / "a", **{"link/ko/pathway": weaker}))
        flagged = LINK_KO_PATHWAY + "\npath:map00997\tko:K01915"  # glutamine synthetase only in a secondary map and map00250: still primary
        build.build(write_cache(build, tmp_path / "b", **{"link/ko/pathway": flagged}))
        primary_in_pks = BR_KO01008 + "\nE        K01915  glnA\n"
        with pytest.raises(SystemExit, match="K01915 is primary metabolism"):
            build.build(write_cache(build, tmp_path / "c", **{"get/br:ko01008": primary_in_pks}))
        no_category = BR08901.replace("B  Biosynthesis of other secondary metabolites", "B  Something else")
        with pytest.raises(SystemExit, match="no longer has the categories"):
            build.build(write_cache(build, tmp_path / "d", **{"get/br:br08901": no_category}))
        unplaced = LINK_KO_PATHWAY + "\npath:map09999\tko:K00002"
        with pytest.raises(SystemExit, match="does not place"):
            build.build(write_cache(build, tmp_path / "e", **{"link/ko/pathway": unplaced}))

    def test_the_committed_table_is_what_the_reader_accepts_and_lists_only_flagged_kos(self):
        table = ko_evidence.load_specificity()
        assert len(table.flags) == table.header["counts"]["kos_flagged"] > 1000
        assert all(flags for flags in table.flags.values())
