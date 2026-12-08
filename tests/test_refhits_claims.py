"""Swiss-Prot experimental evidence is read per claim, and E1 is split into the level (any experimentally evidenced claim) and
the function that transfers (only a shown activity).

Real data throughout: the sentences are UniProt's own (release 2026_03, CC BY 4.0), the entries of ``tests/fixtures/annotation/
claims/entries.dat.gz`` are whole, and the validation sample was drawn from the pinned fungal division file by
``tests/fixtures/annotation/claims/build_validation_sample.py``. The verb and pattern lists are approved
(``curation_status`` is ``approved``), on the two readings of the held-out draw that ``TestTheValidationSample`` pins.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import re
from collections import Counter
from pathlib import Path

import pytest

from funsuite_bgc_np import refhits_claims as rc
from funsuite_bgc_np import refhits_db as refdb
from funsuite_bgc_np.bgc_annotate import refhits

FIXTURE = Path(__file__).parent / "fixtures" / "annotation" / "claims"
PATTERNS = rc.load_patterns()


def _entries() -> dict[str, dict[str, list[str]]]:
    with gzip.open(FIXTURE / "entries.dat.gz", "rt", encoding="utf-8") as handle:
        return {entry["ID"][0].split()[0]: entry for entry in refdb._swissprot_entries(handle)}


ENTRIES = _entries()


def _summary(mnemonic: str) -> rc.ClaimSummary:
    return rc.summarize(rc.claims_of_entry(ENTRIES[mnemonic]))


def _tsv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


class TestThePatternsFile:
    def test_it_is_an_approved_versioned_file_the_build_records(self):
        text = rc.patterns_path().read_text(encoding="utf-8")
        assert PATTERNS.version == "1.1.0" and PATTERNS.sha256 == hashlib.sha256(text.encode("utf-8")).hexdigest()
        assert PATTERNS.curation_status == "approved"  # the verb and pattern lists were read on the two samples the header names
        assert "CURATION STATUS: `approved`" in text and "funsuite setup --tools refhits" in text
        assert not re.search(r"\bT\d{2,4}\b", text) and "the PI" not in text  # no project-internal reference in a shipped file
        assert refdb.claim_patterns_record()["sha256"] == PATTERNS.sha256

    def test_it_holds_the_five_categories_and_every_verb_with_its_four_forms(self):
        assert rc.CATEGORIES == ("activity", "activity_hedged", "pathway_membership", "phenotype", "localisation", "other")
        kinds = {kind for _verb, kind in PATTERNS.forms.values()}
        assert kinds == {"catalysis", "binding", "transport", "regulation"}
        assert PATTERNS.forms["catalyzes"] == ("catalyze", "catalysis") and PATTERNS.forms["effluxed"] == ("efflux", "transport")
        assert PATTERNS.exception_verbs <= set(PATTERNS.forms) and "catalyzes" in PATTERNS.exception_verbs

    @pytest.mark.parametrize(
        "old,new,says",
        [
            ("own_name_min_length: 3\n", "", "missing key"),
            ("curation_status: approved", "curation_status: maybe", "curation_status"),
            ("categories: [activity, activity_hedged,", "categories: [activity_hedged, activity,", "categories"),
            ("    catalyze: [catalyzes, catalyze, catalyzed, catalyzing]", "    catalyze: [catalyzes, catalyze, catalyzed]", "four lower-case forms"),
            ("membership_exception_verbs: [catalyzes,", "membership_exception_verbs: [catalyzess,", "no listed verb form"),
            ('  - id: part_of_cluster\n    regex: "', '  - id: part_of_cluster\n    regex: "(', "does not compile"),
            ("membership_before_phenotype: [part_of_cluster,", "membership_before_phenotype: [part_of_clusterr,", "no membership pattern has"),
            ('  - "no"  # quoted: an unquoted no is YAML\'s false', "  - no", "list of words"),
        ],
    )
    def test_a_file_that_is_wrong_is_refused(self, old, new, says):
        text = rc.patterns_path().read_text(encoding="utf-8")
        assert old in text
        with pytest.raises(rc.PatternsError, match=says):
            rc.compile_patterns(text.replace(old, new, 1))

    def test_an_unknown_key_is_refused(self):
        with pytest.raises(rc.PatternsError, match="unknown key"):
            rc.compile_patterns(rc.patterns_path().read_text(encoding="utf-8") + "\nextra: 1\n")


class TestTheEvidenceOfASentence:
    TEXT = (
        "3-dehydroshikimate dehydratase; part of the qa gene cluster that mediates the catabolism of quinic acid (QA) "
        "(PubMed:2525625, PubMed:6458044). Catalyzes the third reaction in the inducible quinic acid catabolic pathway "
        "(PubMed:149131). The qa cluster encodes 3 inducible enymes (Probable). {ECO:0000269|PubMed:149131, "
        "ECO:0000269|PubMed:2525625, ECO:0000269|PubMed:6458044, ECO:0000305|PubMed:123642}."
    )

    def _read(self, text):
        body, evidence = rc.parse_evidence(text)
        read = [rc.read_attribution(s, PATTERNS) for s in rc.split_sentences(body, PATTERNS)]
        cited = frozenset(i for _s, a in read for i in a.ids)
        inline = any(a.cites for _s, a in read)
        return evidence, [(sentence, rc.sentence_evidence(a, evidence, cited, inline)) for sentence, a in read]

    def test_a_sentence_has_the_codes_of_the_ids_it_cites_inline(self):
        evidence, read = self._read(self.TEXT)
        assert evidence.by_id["PubMed:123642"] == {"ECO:0000305"}
        (first, (codes1, basis1, _)), (second, (codes2, basis2, sources2)), (third, (codes3, basis3, _)) = read
        assert first.startswith("3-dehydroshikimate dehydratase; part of") and "(PubMed" not in first
        assert (codes1, basis1) == ({"ECO:0000269"}, "inline")
        assert (codes2, basis2, sources2) == ({"ECO:0000269"}, "inline", ("PubMed:149131",))
        assert (codes3, basis3) == ({"ECO:0000305"}, "probable")

    def test_by_similarity_and_probable_are_never_experimental(self):
        _evidence, read = self._read("Does X (By similarity). Does Y (Probable). {ECO:0000250|UniProtKB:P1, ECO:0000305}.")
        assert [(c, b) for _s, (c, b, _) in read] == [({"ECO:0000250"}, "by_similarity"), ({"ECO:0000305"}, "probable")]

    def test_a_cited_id_the_group_does_not_list_gives_no_evidence(self):
        _evidence, read = self._read("Does X (PubMed:1). {ECO:0000269|PubMed:2}.")
        assert read[0][1][:2] == (frozenset(), "inline")

    def test_a_sentence_that_cites_nothing_has_the_evidence_no_other_sentence_cites(self):
        text = "Does X (PubMed:1). Does Y. {ECO:0000269|PubMed:1, ECO:0000269|PubMed:2}."
        _evidence, read = self._read(text)
        assert read[1][1] == ({"ECO:0000269"}, "residual", ("PubMed:2",))
        text = "Does X (PubMed:1). Does Y. {ECO:0000269|PubMed:1}."
        assert self._read(text)[1][1][1] == (frozenset(), "unattributed", ())

    def test_a_comment_that_cites_nowhere_has_one_evidence_for_all_its_sentences(self):
        text = "Is involved in the catabolism of quinate. Allows its use. {ECO:0000255|HAMAP-Rule:MF_03136, ECO:0000269|PubMed:1554351}."
        _evidence, read = self._read(text)
        assert [(c, b) for _s, (c, b, _) in read] == [({"ECO:0000255", "ECO:0000269"}, "block")] * 2

    def test_the_flat_file_never_puts_a_group_in_the_middle_of_a_function_text(self):
        # the format this module rests on, checked on every entry of the fixture (and on the whole 2026_03 file for 33,253 comments)
        for entry in ENTRIES.values():
            for topic, text in rc.comment_blocks(entry["CC"]):
                if topic == "FUNCTION":
                    groups = list(rc._ECO_GROUP.finditer(text))
                    assert len(groups) <= 1 and (not groups or text.rstrip(". ").endswith("}"))

    def test_abbreviations_and_species_names_do_not_end_a_sentence(self):
        sentences = rc.split_sentences("Acts e.g. on X. In A. nidulans, afoF is the ortholog. It is 3.5 times faster.", PATTERNS)
        assert sentences == ["Acts e.g. on X.", "In A. nidulans, afoF is the ortholog.", "It is 3.5 times faster."]


#: Real UniProt sentences with the names of their entry and the category the patterns give: the table to read when the lists
#: are reviewed. Each comment says why.
CLASSIFIED = [
    # activity: the protein is the agent of a chemical transformation, binding or transport
    ("Catalyzes the third reaction in the inducible quinic acid catabolic pathway by converting dehydroshikimate to protocatechuate.", (), "activity", "implicit:catalysis"),
    ("Aromatic peroxidase that oxidizes aryl alcohols into the corresponding aldehydes.", (), "activity", "class_that:catalysis"),
    ("NRPS-like enzyme with an unusual domain architecture that converts back glycine betaine to choline.", (), "activity", "class_that:catalysis"),
    ("Intracellular dithiol gliotoxin oxidized by gliT is subsequently effluxed by gliA.", ("gliT",), "activity", "passive_own:catalysis"),
    ("MBL1 is able to convert BOA into 2-aminophenol (2-AP).", ("MBL1",), "activity", "own_name:catalysis"),
    ("Finally, the O-methyltransferase adaD performs the C9 O-methylation to complete the biosynthesis of TAN-1612.", ("adaD",), "activity", "own_nominal:catalysis"),
    ("The hydroxylation of C-16 by helB1 and subsequent acetylation by helD2 should occur before the helB3-mediated oxidation of C-21.", ("helB3",), "activity", "own_nominal:catalysis"),
    ("Mediates the deacylation of G-alpha proteins such as GPA1 in vivo, but has weak or no activity toward palmitoylated Ras proteins.", (), "activity", "implicit_nominal:catalysis"),
    ("Removes acidic, neutral and basic amino acids as well as proline from the C-terminal position at pH 2-5.", (), "activity", "implicit:catalysis"),
    ("Binds directly to the cyp51A and abcC/cdr1B/abcG1 promoters at a conserved 34 bp region.", (), "activity", "implicit:binding"),
    ("Transports calcium and manganese ions into the cell.", (), "activity", "implicit:transport"),
    ("Has peroxidase activity using thioredoxin or glutathione as a reducing power.", (), "activity", "has_activity:catalysis"),
    ("Within the pathway, gedA methylates the C-1 hydroxyl group of emodin to produce questin.", ("gedA",), "activity", "own_name:catalysis"),
    ("MSH6 binds and hydrolyzes ATP rapidly, whereas MSH2 catalyzes ATP at a substantially slower rate.", ("MSH2",), "activity", "own_name:catalysis"),
    ("Binds sumoylated proteins and may stabilize SUMO chains.", (), "activity", "implicit:binding"),  # the hedge is in another statement
    ("Dephosphorylates SIC1, a CDC28 inhibitor, and induces degradation of mitotic cyclins, likely by dephosphorylating CDH1.", (), "activity", "implicit:catalysis"),
    # membership wins, unless the protein is the subject of "catalyzes" (decision 56)
    ("3-dehydroshikimate dehydratase; part of the qa gene cluster that mediates the catabolism of quinic acid (QA).", (), "pathway_membership", "part_of_cluster"),
    ("Nonribosomal peptide synthetase; part of the gene cluster that mediates the biosynthesis of siderophores that play a critical role in virulence.", (), "pathway_membership", "part_of_cluster"),
    ("Involved in the metabolism of methylglyoxal.", (), "pathway_membership", "involved_in"),
    ("Binds to ubiquitinated cargo proteins and is required for the sorting of endocytic ubiquitinated cargos into multivesicular bodies.", (), "pathway_membership", "required_for_process"),
    ("Transcription factor that regulates the expression of the gene cluster that mediates the biosynthesis of ustiloxin B.", (), "pathway_membership", "part_of_cluster"),
    ("Catalyzes the oxidation of X and is involved in the biosynthesis of Y.", (), "activity", "implicit:catalysis"),
    # a hedge inside the activity clause
    ("May also catalyze the oxidation of X.", (), "activity_hedged", "implicit:catalysis"),
    ("The cytochrome P450 monooxygenase COX1 then likely catalyzes the oxidation at position 9.", ("COX1",), "activity_hedged", "own_name:catalysis"),
    ("The second step, the acylation of N(5)-hydroxy-L-ornithine is probably catalyzed by the N-acyltransferase ato1.", ("ato1",), "activity_hedged", "passive_own:catalysis"),
    # a regulator or a transporter needs a direct assay; a knockout phenotype is not enough
    ("Transcription factor that regulates gliotoxin production and contributes to virulence.", (), "phenotype", "virulence"),
    ("Negatively regulates pheromone-induced gene expression.", (), "other", "regulation_without_direct_assay:implicit:regulation"),
    ("Transcription factor that binds directly to the promoter of gliA.", (), "activity", "class_that:binding"),
    ("Major facilitator superfamily transporter that confers resistance to azoles such as itraconazole.", (), "phenotype", "confers_resistance"),
    ("Efflux pump that provides the dual role of gliotoxin export and self-protection.", (), "other", "no_activity_pattern"),
    # phenotype, localisation, other
    ("Required for virulence.", (), "phenotype", "virulence"),
    ("GliT is required for self-protection against gliotoxin.", ("gliT",), "phenotype", "required_for_phenotype"),
    ("Impairs the expression of the majority of genes in the gliotoxin cluster, as a deletion mutant shows.", (), "phenotype", "perturbation"),
    ("Translocates into the plant nucleus to modulate immunity via its ribonuclease activity.", (), "localisation", "localises_to"),
    ("Does not catalyze the reaction, and no activity is seen.", (), "other", "no_activity_pattern"),
    ("Catalyzes the oxidation of X, but does not oxidize Y.", (), "activity", "implicit:catalysis"),
    ("The cytochrome P450 monooxygenase gliC has been shown to catalyze the subsequent hydroxylation of the alpha-carbon of L-Phe.", ("gliK",), "other", "no_activity_pattern"),
    ("The first step in gliotoxin biosynthesis is the condensation of serine and phenylalanine by the NRPS gliP.", ("gliT",), "other", "no_activity_pattern"),
    ("The epoxide formed by penE is converted; PenF catalyzes the cationic rearrangement of the epoxide formed by penE into yaequinolone D.", ("penE",), "other", "no_activity_pattern"),
    ("Displays antimitogenic activity towards murine splenocytes and antiproliferative activity towards HepG2 hepatoma cells.", (), "other", "no_activity_pattern"),
    ("Fungal ice-nucleating protein (INpro) that catalyzes ice formation at high subzero temperature.", (), "activity", "class_that:catalysis"),  # a phase transition: arguable, said in the sample's notes
]


class TestWhatASentenceIs:
    @pytest.mark.parametrize("sentence,names,category,pattern", CLASSIFIED)
    def test_the_category_and_the_pattern_that_decided(self, sentence, names, category, pattern):
        assert rc.classify_sentence(sentence, names) == (category, pattern)

    def test_a_subject_form_that_names_another_protein_is_no_activity_of_this_one(self):
        # the cluster narrative of an entry names the steps of its neighbours: only its own name makes an agent
        sentence = "The cytochrome P450 monooxygenase gliC catalyzes the hydroxylation."
        assert rc.classify_sentence(sentence, ("gliK",))[0] == "other"
        assert rc.classify_sentence(sentence, ("gliC",)) == ("activity", "own_name:catalysis")

    def test_the_own_names_are_gene_names_and_the_last_word_of_a_name_that_reads_like_one(self):
        names = rc.own_names(ENTRIES["GLIT_ASPFU"], 3)
        assert "gliT" in names and "AFUA_6G09740" in names and "Thioredoxin reductase gliT" not in names
        assert "Cytochrome P450 monooxygenase" not in rc.own_names({"DE": ["RecName: Full=Cytochrome P450 monooxygenase;"], "GN": []}, 3)


class TestWhatAnEntryHolds:
    def test_an_experimental_activity_sentence_and_a_catalytic_activity_line_give_the_flag(self):
        s = _summary("3SHD_NEUCR")
        assert s.experimental and s.experimental_categories == ("activity", "pathway_membership")
        assert {c["section"] for c in s.activity_claims} == {"FUNCTION", "CATALYTIC ACTIVITY"} and s.activity_pubmed == ("149131",)

    def test_a_rhea_id_counts_only_from_an_experimental_catalytic_activity_line(self):
        assert _summary("3SHD_NEUCR").rhea_experimental == ("RHEA:24848", "RHEA:24849")
        text = "Reaction=a = b; Xref=Rhea:RHEA:1, ChEBI:CHEBI:1; EC=1.1.1.1; Evidence={ECO:0000255|HAMAP-Rule:MF_1};"
        (claim,) = rc.catalytic_claims(text, PATTERNS)
        assert not claim.experimental and claim.rhea == () and claim.ec == ("1.1.1.1",)
        (claim,) = rc.catalytic_claims("Reaction=a = b; Xref=Rhea:RHEA:1; EC=1.1.1.1;", PATTERNS)
        assert not claim.experimental and claim.basis == "no_evidence"

    def test_an_ec_number_alone_is_no_activity_claim(self):
        reference = refdb.swissprot_reference(ENTRIES["SCPY_MOLSC"])
        assert reference.meta["experimental"] is False and reference.meta["experimental_basis"] == []
        assert reference.meta["source_details"]["ec_with_experimental_evidence"] is True

    def test_cluster_membership_alone_is_a_qualifier_and_no_activity(self):
        for mnemonic, categories in (("GLIM_ASPFU", ("pathway_membership", "other")), ("MIRD_ASPFU", ("pathway_membership", "phenotype", "other"))):
            s = _summary(mnemonic)
            assert not s.experimental and s.experimental_categories == categories and s.activity_claims == ()

    def test_a_regulator_and_a_transporter_with_only_a_knockout_phenotype_are_not_experimental(self):
        for mnemonic in ("GLIZ_ASPFU", "GLIA_ASPFU", "CUFA_ASPFU"):
            s = _summary(mnemonic)
            assert not s.experimental and "phenotype" in s.experimental_categories and "activity" not in s.experimental_categories

    def test_a_hedged_activity_alone_is_not_experimental_either(self):
        s = _summary("ATO1_OMPOL")
        assert not s.experimental and "activity_hedged" in s.experimental_categories and "activity" not in s.experimental_categories

    def test_the_protein_s_own_steps_named_in_a_cluster_narrative_are_activity(self):
        gli_t = _summary("GLIT_ASPFU")
        assert gli_t.experimental and gli_t.activity_claims[0]["pattern"] == "passive_own:catalysis"
        helb3 = _summary("HELB3_ASPFU")
        assert helb3.experimental and helb3.activity_claims[0]["pattern"] == "own_nominal:catalysis"

    def test_a_claim_says_where_its_evidence_came_from(self):
        claims = rc.claims_of_entry(ENTRIES["PEPS_ASPPH"])
        (function,) = [c for c in claims if c.section == "FUNCTION"]
        assert (function.category, function.basis, function.eco, function.pubmed) == ("activity", "block", ("ECO:0000269",), ("7772020",))


class TestTheReferenceTable:
    def test_a_swiss_prot_reference_carries_the_claim_level_evidence(self):
        meta = refdb.swissprot_reference(ENTRIES["PEPS_ASPPH"]).meta
        assert meta["experimental"] is True and meta["experimental_basis"] == ["Swiss-Prot FUNCTION activity sentence with ECO:0000269"]
        assert meta["experimental_claims"] == ["activity"] and meta["activity_claims"][0]["text"].startswith("Removes acidic")
        assert meta["source_details"]["experimental_pubmed"] == ["7772020"]
        assert meta["source_details"]["claims"]["patterns_version"] == PATTERNS.version
        meta = refdb.swissprot_reference(ENTRIES["3SHD_NEUCR"]).meta
        assert "Swiss-Prot CATALYTIC ACTIVITY with ECO:0000269" in meta["experimental_basis"]
        assert "Swiss-Prot EC number with ECO:0000269" not in meta["experimental_basis"]  # an EC alone says nothing of an activity

    def test_the_other_sources_are_not_read_per_claim(self):
        assert {"experimental_claims", "activity_claims"} <= set(refdb.METADATA_KEYS)
        meta = refdb._meta(refdb.MIBIG, "x", experimental=True)
        assert meta["experimental_claims"] is None and meta["activity_claims"] is None

    def test_the_builder_version_is_not_older_than_the_one_that_reads_claims(self):
        assert int(refdb.BUILDER_VERSION) >= 2 and int(refhits.ROWS_VERSION) >= 2  # both are at 3 since the rows were split


class TestTheE1Candidate:
    """T468 (board decision 61): the level is any experimental evidence of the function, the function that transfers only a shown
    activity. The rules are ``TOOL_DEFAULTS["bgc_annotate"]``, applied to the metadata of the reference when its rows are read."""

    THRESHOLDS = {"e1_min_identity": 0.5, "e1_min_coverage": 0.8, "e3_min_identity": 0.3}
    RULES = refhits.EvidenceRules.from_defaults()

    def evidence(self, mnemonic):
        return refhits.reference_evidence(refdb.swissprot_reference(ENTRIES[mnemonic]).meta, self.RULES)

    def test_a_reference_with_a_membership_claim_only_is_an_e1_candidate_and_transfers_no_function(self):
        evidence = self.evidence("GLIM_ASPFU")
        assert evidence.experimental and not evidence.experimental_activity and evidence.ec_transferable == ()
        assert refhits.level_hint(1.0, 1.0, 1.0, evidence.experimental, self.THRESHOLDS) == "E1"
        assert evidence.function_withheld == "its Swiss-Prot entry has experimental evidence of membership of a pathway or gene cluster, not of an activity"
        assert "membership of a pathway or gene cluster and a phenotype, not of an activity" in self.evidence("CUFA_ASPFU").function_withheld
        # MirD's EC (7.-.-.-) has experimental evidence of its own on the description line only (no CATALYTIC ACTIVITY line): since T526 (the
        # user's answer "Only CATALYTIC ACTIVITY") it transfers nothing, and the reason names the EC tag beside the claims
        mird = self.evidence("MIRD_ASPFU")
        assert mird.experimental and not mird.experimental_activity and mird.ec_transferable == ()
        assert mird.function_withheld == "its Swiss-Prot entry has experimental evidence of membership of a pathway or gene cluster, a phenotype and an EC number of its name, not of an activity"
        # the T468 reading (an EC with experimental evidence of its own transfers) is one switch, no rebuild
        kept = refhits.EvidenceRules(self.RULES.e1_claim_categories, self.RULES.activity_claim_categories, self.RULES.activity_methods, True)
        old = refhits.reference_evidence(refdb.swissprot_reference(ENTRIES["MIRD_ASPFU"]).meta, kept)
        assert old.ec_transferable == ("7.-.-.-",) and old.function_withheld is None

    def test_every_category_of_claim_gives_the_level_and_only_an_activity_gives_the_function(self):
        for mnemonic in ("GLIZ_ASPFU", "GLIA_ASPFU", "CUFA_ASPFU", "ATO1_OMPOL", "GLIM_ASPFU"):  # a phenotype, a hedged activity, a pathway
            evidence = self.evidence(mnemonic)
            assert evidence.experimental and not evidence.experimental_activity and evidence.function_withheld, mnemonic
        for mnemonic in ("PEPS_ASPPH", "3SHD_NEUCR", "GLIT_ASPFU"):
            evidence = self.evidence(mnemonic)
            assert evidence.experimental and evidence.experimental_activity and evidence.function_withheld is None, mnemonic
        assert "a hedged statement of an activity" in self.evidence("ATO1_OMPOL").function_withheld

    def test_the_ec_numbers_transfer_with_a_shown_activity_or_with_evidence_of_their_own(self):
        shown = refdb.swissprot_reference(ENTRIES["3SHD_NEUCR"]).meta
        assert shown["ec"] and refhits.reference_evidence(shown, self.RULES).ec_transferable == tuple(shown["ec"])
        # an entry whose only evidence is the tag of its EC number: the level is E1, no activity is claimed and (T526) the EC transfers nothing
        alone = refdb.swissprot_reference(ENTRIES["SCPY_MOLSC"]).meta
        evidence = refhits.reference_evidence(alone, self.RULES)
        assert alone["ec_experimental"] and evidence.experimental and not evidence.experimental_activity
        assert evidence.ec_transferable == () and evidence.function_withheld == "its Swiss-Prot entry has experimental evidence of an EC number of its name, not of an activity"
        # ... unless ref_hit_ec_own_evidence_transfers is turned on
        kept = refhits.EvidenceRules(self.RULES.e1_claim_categories, self.RULES.activity_claim_categories, self.RULES.activity_methods, True)
        evidence = refhits.reference_evidence(alone, kept)
        assert evidence.ec_transferable == tuple(alone["ec_experimental"]) and evidence.function_withheld is None
        # an EC of a CATALYTIC ACTIVITY line with ECO:0000269 makes the entry an activity: all its ECs transfer under the default rules
        catalytic = refdb.swissprot_reference(ENTRIES["PEPS_ASPPH"]).meta
        assert catalytic["ec_experimental"] and refhits.reference_evidence(catalytic, self.RULES).ec_transferable == tuple(catalytic["ec"])
        # an EC that rests on similarity does not transfer from a reference whose experiments show no activity
        meta = {**refdb.swissprot_reference(ENTRIES["GLIM_ASPFU"]).meta, "ec": ["1.1.1.1"], "ec_experimental": []}
        evidence = refhits.reference_evidence(meta, self.RULES)
        assert evidence.experimental and evidence.ec_transferable == () and evidence.function_withheld

    def test_a_reference_with_no_experimental_evidence_is_no_e1_candidate_whatever_it_says(self):
        meta = {**refdb.swissprot_reference(ENTRIES["GLIM_ASPFU"]).meta, "experimental": False, "experimental_claims": [], "ec_experimental": []}
        evidence = refhits.reference_evidence(meta, self.RULES)
        assert (evidence.experimental, evidence.experimental_activity, evidence.function_withheld) == (False, False, None)
        assert refhits.level_hint(1.0, 1.0, 1.0, evidence.experimental, self.THRESHOLDS) == "E3"
        assert refhits.reference_evidence({"database": "Swiss-Prot Fungi", "ec": []}, self.RULES).experimental is False

    def test_mibig_a_knockout_alone_is_the_level_and_an_assay_or_an_expression_is_the_function(self):
        def mibig(*methods):
            return refdb._meta(
                refdb.MIBIG, "x", experimental=bool(methods), experimental_basis=[f"{refdb.MIBIG_EVIDENCE_PREFIX}{m}" for m in methods]
            )

        knock_out = refhits.reference_evidence(mibig("Knock-out"), self.RULES)
        assert knock_out.experimental and not knock_out.experimental_activity and knock_out.ec_transferable == ()
        assert knock_out.function_withheld == "its MIBiG gene function is recorded with Knock-out, not with Activity assay or Heterologous expression"
        both = refhits.reference_evidence(mibig("Knock-out", "Other in vivo study"), self.RULES)
        assert both.experimental and "Knock-out and Other in vivo study" in both.function_withheld
        for methods in (("Activity assay",), ("Heterologous expression", "Knock-out"), ("Other in vivo study", "Activity assay")):
            shown = refhits.reference_evidence(mibig(*methods), self.RULES)
            assert shown.experimental and shown.experimental_activity and shown.function_withheld is None
        none = refhits.reference_evidence(mibig(), self.RULES)
        assert (none.experimental, none.experimental_activity, none.function_withheld) == (False, False, None)

    def test_mite_is_read_as_before_and_funbgcs_never(self):
        mite = lambda flag: refhits.reference_evidence(refdb._meta(refdb.MITE, "m", experimental=flag), self.RULES)  # noqa: E731
        assert (mite(True).experimental, mite(True).experimental_activity) == (True, True) and mite(False).experimental is False
        funbgcs = refhits.reference_evidence(refdb._meta(refdb.FUNBGCS, "f", experimental=False), self.RULES)
        assert (funbgcs.experimental, funbgcs.experimental_activity, funbgcs.function_withheld) == (False, False, None)

    def test_the_rules_are_the_defaults_and_are_checked(self, monkeypatch):
        # T526 (the user's answer of 2026-10-29): a localisation or an "other" statement alone is no level; the four claims about the function are
        assert self.RULES.e1_claim_categories == {"activity", "activity_hedged", "pathway_membership", "phenotype"}
        assert self.RULES.e1_claim_categories == set(rc.CATEGORIES) - {rc.LOCALISATION, rc.OTHER} and self.RULES.activity_claim_categories == {"activity"}
        assert self.RULES.activity_methods == {"MIBiG": {"Activity assay", "Heterologous expression"}} and self.RULES.ec_own_evidence_transfers is False
        # every rule is in the reading key (so a change of one re-reads the cached tables and runs no search)
        assert refhits.reading_parameters()["evidence_rules"] == self.RULES.record() and self.RULES.record()["ec_own_evidence_transfers"] is False
        for claims in (["localisation"], ["other"], ["localisation", "other"]):
            meta = {**refdb.swissprot_reference(ENTRIES["GLIM_ASPFU"]).meta, "experimental_claims": claims, "ec_experimental": []}
            evidence = refhits.reference_evidence(meta, self.RULES)
            assert (evidence.experimental, evidence.experimental_activity, evidence.function_withheld) == (False, False, None), claims
        # the six categories of T468 are one line of TOOL_DEFAULTS, no rebuild: a localisation then gives the level again
        original = dict(refhits.TOOL_DEFAULTS["bgc_annotate"])
        monkeypatch.setitem(refhits.TOOL_DEFAULTS, "bgc_annotate", {**original, "ref_hit_e1_claim_categories": list(rc.CATEGORIES)})
        wide = refhits.EvidenceRules.from_defaults()
        meta = {**refdb.swissprot_reference(ENTRIES["GLIM_ASPFU"]).meta, "experimental_claims": ["localisation"], "ec_experimental": []}
        evidence = refhits.reference_evidence(meta, wide)
        assert evidence.experimental and evidence.function_withheld == "its Swiss-Prot entry has experimental evidence of its localisation, not of an activity"
        monkeypatch.setitem(refhits.TOOL_DEFAULTS, "bgc_annotate", {**original, "ref_hit_ec_own_evidence_transfers": "yes"})
        with pytest.raises(ValueError, match="true or false"):
            refhits.EvidenceRules.from_defaults()
        # narrowing the level (the maintainers' lever) takes the category out of the E1 candidates, and needs no rebuild
        monkeypatch.setitem(refhits.TOOL_DEFAULTS, "bgc_annotate", original)
        monkeypatch.setitem(refhits.TOOL_DEFAULTS, "bgc_annotate", {**original, "ref_hit_e1_claim_categories": ["activity", "activity_hedged", "other"]})
        narrow = refhits.EvidenceRules.from_defaults()
        assert refhits.reference_evidence(refdb.swissprot_reference(ENTRIES["GLIZ_ASPFU"]).meta, narrow).experimental is False
        for changed, message in (
            ({"ref_hit_e1_claim_categories": ["activity", "weather"]}, "no claim category"),
            ({"ref_hit_e1_claim_categories": ["activity"], "ref_hit_activity_claim_categories": ["activity", "phenotype"]}, "does not"),
        ):
            monkeypatch.setitem(refhits.TOOL_DEFAULTS, "bgc_annotate", {**original, **changed})
            with pytest.raises(ValueError, match=message):
                refhits.EvidenceRules.from_defaults()

    def test_the_manifest_says_which_patterns_read_the_claims_and_another_file_is_refused(self, tmp_path, monkeypatch):
        manifest = {"builder_version": refdb.BUILDER_VERSION, "databases": {refdb.SWISSPROT_FUNGI.key: {"claim_patterns": refdb.claim_patterns_record()}}}
        problems = refdb.manifest_problems(manifest, tmp_path)
        assert not any("claim patterns" in p for p in problems)
        manifest["databases"][refdb.SWISSPROT_FUNGI.key]["claim_patterns"]["sha256"] = "0" * 64
        assert any("other claim patterns" in p for p in refdb.manifest_problems(manifest, tmp_path))


class TestTheValidationSample:
    """The samples the lists were read on (the bar: an activity precision of 0.90 or more, read by two annotators). The
    275-sentence sample keeps one reading, the provisional one of whoever wrote the patterns; the held-out draw of 60 has
    both, and both pass the bar, which is what the approval of the patterns rests on."""

    SAMPLE = _tsv(FIXTURE / "validation_sample.tsv")
    BLIND = _tsv(FIXTURE / "validation_sample.blind.tsv")
    HELD_OUT = _tsv(FIXTURE / "heldout_activity_check.tsv")

    def test_it_is_a_stratified_draw_of_sentences_with_experimental_evidence(self):
        assert len(self.SAMPLE) == 275 and len({r["sample_id"] for r in self.SAMPLE}) == 275
        assert Counter(r["stratum"] for r in self.SAMPLE) == {
            "activity": 150, "activity_hedged": 20, "pathway_membership": 25, "phenotype": 25, "localisation": 10, "other_with_verb": 30, "other": 15,
        }
        assert all("ECO:0000269" in r["evidence_codes"].split(";") and r["section"] == "FUNCTION" for r in self.SAMPLE)

    def test_the_blind_copy_holds_the_sentences_and_no_category_and_no_label(self):
        assert [r["sentence"] for r in self.BLIND] == [r["sentence"] for r in self.SAMPLE]
        assert not {"stratum", "funsuite_category", "funsuite_pattern", "annotator1_label"} & set(self.BLIND[0])
        assert all(r["annotator2_label"] == "" and r["notes"] == "" for r in self.BLIND)

    def test_every_sentence_is_still_given_the_category_the_sample_recorded(self):
        # a change of the patterns changes these: regenerate the sample (the labels are carried over) and read what moved
        for row in self.SAMPLE:
            assert rc.classify_sentence(row["sentence"], tuple(n for n in row["own_names"].split("|") if n)) == (row["funsuite_category"], row["funsuite_pattern"]), row["sample_id"]

    def test_the_provisional_single_annotator_reading_passes_the_precision_bar(self):
        assert all(r["annotator1_label"] in rc.CATEGORIES for r in self.SAMPLE)
        called = [r for r in self.SAMPLE if r["funsuite_category"] == "activity"]
        right = [r for r in called if r["annotator1_label"] == "activity"]
        assert len(called) == 150 and len(right) / len(called) >= 0.90  # 149 of 150 (0.993) when it was made

    def test_the_held_out_draw_was_labelled_after_the_patterns_were_fixed(self):
        rows = self.HELD_OUT
        assert len(rows) == 60 and Counter(r["annotator1_label"] for r in rows) == {"activity": 57, "other": 3}
        assert all(r["category_when_drawn"] == "activity" for r in rows)
        # the patterns of the draw gave 57 of 60 (0.95); two of the three misses were then fixed (they say how), one is the
        # complex as the agent
        assert sum(1 for r in rows if r["category_now"] == "activity" and r["annotator1_label"] == "activity") == 57
        assert [r["heldout_id"] for r in rows if r["annotator1_label"] == "other" and r["category_now"] == "activity"] == ["H08"]

    def test_the_second_reading_of_the_held_out_draw_passes_the_bar_the_approval_rests_on(self):
        rows = self.HELD_OUT
        assert all(r["annotator2_label"] in rc.CATEGORIES for r in rows)
        # the sign-off asked for 54 or more of the 60 drawn sentences to be activities: the second reading finds 58
        assert Counter(r["annotator2_label"] for r in rows) == {"activity": 58, "other": 2}
        called = [r for r in rows if r["category_now"] == "activity"]
        for column in ("annotator1_label", "annotator2_label"):
            right = [r for r in called if r[column] == "activity"]
            assert len(called) == 58 and len(right) / len(called) >= 0.90, column  # 57 of 58 (0.983) on both readings
        # where the readings differ, and the two sentences both call no activity, each with the reader's note
        assert [r["heldout_id"] for r in rows if r["annotator1_label"] != r["annotator2_label"]] == ["H49"]
        assert [r["heldout_id"] for r in rows if r["annotator2_label"] == "other"] == ["H04", "H08"]
        assert all(r["annotator2_note"] for r in rows if r["annotator2_label"] == "other")


def test_a_new_card_of_the_decision_names_its_sources():
    # the fixture entries are the ones the module's text and the card quote
    assert set(ENTRIES) == {
        "3SHD_NEUCR", "GLIT_ASPFU", "GLIM_ASPFU", "HELB3_ASPFU", "GLIA_ASPFU", "CUFA_ASPFU", "MIRD_ASPFU", "SCPY_MOLSC", "PEPS_ASPPH", "ATR12_EMENI", "ATO1_OMPOL", "GLIZ_ASPFU",
    }
